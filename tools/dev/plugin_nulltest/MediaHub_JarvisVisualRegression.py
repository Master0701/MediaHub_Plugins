"""VA-006c.1b: actual local HTTP handlers + isolated voice envelope; no inference."""
from pathlib import Path
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from unittest.mock import Mock, patch
import base64
import importlib.util
import json
import math
import struct
import sys
import tempfile
import threading
import time
import unittest

NODE=Path(sys.argv.pop(1)).resolve()
PLUGINS=Path(sys.argv.pop(1)).resolve()
VOICE=PLUGINS/'ai_node_plugins/voice_assistant'
KI=PLUGINS/'ai_node_plugins/interaktions_ki'
sys.path[:0]=[str(NODE),str(VOICE)]
from mediahub_voice_core.local_service import LocalVoiceService
from mediahub_voice_core.piper_tts import PcmAudio
from windows_compute_node.service import voice_settings_web as web

def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);return mod

bridge_mod=load('_jarvis_visual_bridge',KI/'web_bridge.py')
settings_test=load('_jarvis_visual_settings_fixture',NODE/'tests/test_voice_settings_web.py')
PAGE=KI/'web/index.html'

class BrowserFixture:
    def __init__(self, *, lan=False, preview=False):
        self.node=settings_test.Fixture()
        self.temp=tempfile.TemporaryDirectory()
        folder=Path(self.temp.name)
        self.page=PAGE
        if preview:
            self.page=folder/'preview.html'
            s=PAGE.read_text(encoding='utf-8')
            hud=(PAGE.with_name('jarvis.html')).read_text(encoding='utf-8').replace('MediaHub · Separates Sprachfenster','SIMULIERTE VORSCHAU · kein echtes Audio',1)
            (folder/'jarvis.html').write_text(hud,encoding='utf-8')
            s=s.replace('id="mic" type="button"','id="mic" disabled type="button"',1).replace('id="wakeEnabled" type="checkbox"','id="wakeEnabled" disabled type="checkbox"',1).replace('id="generate" type="checkbox" checked','id="generate" type="checkbox" disabled',1)
            self.page.write_text(s,encoding='utf-8')
        self.bridge=bridge_mod.Bridge(self.page,folder/'chats.sqlite',self.node.origin,'isolated-test-token')
        handler=self.bridge.handler(lan_host='127.0.0.1' if lan else None,lan_password='preview-password' if lan else None)
        handler.log_message=lambda *args:None
        self.server=ThreadingHTTPServer(('127.0.0.1',0),handler)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.origin=f'http://127.0.0.1:{self.server.server_port}'
    def request(self,path,method='GET',headers=None,body=None):
        c=HTTPConnection('127.0.0.1',self.server.server_port,timeout=5)
        try:
            c.request(method,path,body=body,headers=headers or {})
            r=c.getresponse();return r.status,r.read().decode(),dict(r.getheaders())
        finally:c.close()
    def close(self):
        self.server.shutdown();self.server.server_close();self.thread.join(3)
        self.bridge.db.close();self.node.close();self.temp.cleanup()

class Tests(unittest.TestCase):
    def service(self,playback):
        return LocalVoiceService(Mock(),Mock(),Mock(),threading.Lock(),playback=playback)
    def test_idle_no_level(self):
        self.assertEqual(self.service(Mock()).playback_visual(),{'playing':False,'level':0})
    def test_real_pcm_level_and_cleanup(self):
        audio=PcmAudio(16000,struct.pack('<h',16000)*16000);seen=[]
        s=self.service(lambda sound:seen.append(s.playback_visual()))
        s._play_with_visual(audio)
        self.assertEqual(seen,[{'playing':True,'level':100}]);self.assertEqual(s.playback_visual(),{'playing':False,'level':0})
    def test_silence_inside_playback(self):
        audio=PcmAudio(16000,b'\0\0'*16000);seen=[]
        s=self.service(lambda sound:seen.append(s.playback_visual()));s._play_with_visual(audio)
        self.assertEqual(seen,[{'playing':True,'level':0}])
    def test_failure_cleanup(self):
        s=self.service(Mock(side_effect=RuntimeError('audio error')))
        with self.assertRaises(RuntimeError):s._play_with_visual(PcmAudio(16000,b'\0\0'*16000))
        self.assertFalse(s.playback_visual()['playing'])
    def test_time_varying_envelope(self):
        audio=PcmAudio(16000,b'\0\0'*8000+struct.pack('<h',16000)*8000);seen=[]
        def play(_):
            with patch('mediahub_voice_core.local_service.time.monotonic',return_value=10.05):seen.append(s.playback_visual()['level'])
            with patch('mediahub_voice_core.local_service.time.monotonic',return_value=10.6):seen.append(s.playback_visual()['level'])
        s=self.service(play)
        with patch('mediahub_voice_core.local_service.time.monotonic',return_value=10):s._play_with_visual(audio)
        self.assertEqual(seen,[0,100])
    def test_preparing_not_speaking(self):
        self.assertEqual(web.visual_status({'state':'ready','phase':'speaking','local':{'running':True}}),{'phase':'preparing','level':0})
    def test_real_playing_and_invalid_level(self):
        for value,expected in [(55,55),(True,0),(101,0),(float('nan'),0)]:
            self.assertEqual(web.visual_status({'state':'ready','local':{'running':True},'playback_visual':{'playing':True,'level':value}}),{'phase':'speaking','level':expected})
    def test_states(self):
        for phase in ('armed','listening','transcribing','thinking','blocked','error'):
            self.assertEqual(web.visual_status({'state':'ready','phase':phase,'local':{'running':True}}),{'phase':phase,'level':0})
        self.assertEqual(web.visual_status({'state':'sleeping'}),{'phase':'suspended','level':0})
        self.assertEqual(web.visual_status({'state':'ready','local':{'cleanup_uncertain':True}}),{'phase':'error','level':0})
    def test_url_no_remote(self):
        for u in ('http://10.0.0.2:8766','https://127.0.0.1:8766','http://user:pass@127.0.0.1:8766','http://127.0.0.1:8766/other','http://127.0.0.1:8766?x=1','http://localhost:bad'):
            self.assertIsNone(bridge_mod.jarvis_local_url(u))
        self.assertEqual(bridge_mod.jarvis_local_url('http://localhost:8766'),'http://127.0.0.1:8766/voice-settings')
    def fixture(self,**kw):
        f=BrowserFixture(**kw);self.addCleanup(f.close);return f
    def test_real_node_http_and_link(self):
        f=self.fixture();code,body,h=f.request('/api/jarvis/live');self.assertEqual(code,200);self.assertEqual(json.loads(body),{'phase':'off','level':0});self.assertEqual(h['Cache-Control'],'no-store')
        code,body,h=f.request('/jarvis-settings');self.assertEqual(code,303);self.assertEqual(h['Location'],f.node.origin+'/voice-settings')
        self.assertFalse(f.node.path.exists());self.assertFalse(f.node.plugin._local.status()['running'])
    def test_speaking_status_only(self):
        f=self.fixture()
        with patch.object(f.node.plugin,'local_live_status',return_value={'state':'ready','phase':'speaking','local':{'running':True},'playback_visual':{'playing':True,'level':63},'secret':'not exposed'}):
            code,body,h=f.request('/api/jarvis/live');self.assertEqual(code,200);self.assertEqual(json.loads(body),{'phase':'speaking','level':63})
    def test_cross_site_and_mutation_denied(self):
        f=self.fixture()
        self.assertEqual(f.request('/api/jarvis/live',headers={'Sec-Fetch-Site':'cross-site'})[0],404)
        self.assertEqual(f.request('/jarvis-settings',headers={'Origin':'http://evil.test'})[0],403)
        self.assertEqual(f.request('/jarvis-settings','POST',{'Content-Type':'application/json'},'{}')[0],404)
    def test_lan_auth_and_local_boundary(self):
        f=self.fixture(lan=True);self.assertEqual(f.request('/api/jarvis/live')[0],401)
        auth='Basic '+base64.b64encode(b'mediahub:preview-password').decode()
        self.assertEqual(f.request('/api/jarvis/live',headers={'Authorization':auth})[0],404)
        self.assertEqual(f.request('/jarvis-settings',headers={'Authorization':auth})[0],404)
        self.assertEqual(f.request('/',headers={'Authorization':auth})[0],200)
    def test_missing_plugin(self):
        f=self.fixture();f.node.api.plugin_loader.instances.clear();self.assertEqual(f.request('/api/jarvis/live')[0],503);self.assertEqual(f.request('/jarvis-settings')[0],503)
    def test_chat_page_and_chats_preserved(self):
        f=self.fixture();code,body,h=f.request('/');self.assertEqual(code,200)
        for token in ('jarvisOpen','jarvisSettings','externalApi','wakeEnabled','micMeterTrack','id="messages"','id="send"','id="attach"'):
            self.assertIn(token,body)
        self.assertNotIn('id="jarvisPanel"',body);self.assertNotIn('jarvisSpokes',body)
        self.assertIn("connect-src 'self'",h['Content-Security-Policy']);self.assertEqual(json.loads(f.request('/api/chats')[1]),{'chats':[]})
        self.assertEqual(f.request('/api/chats','POST',{'Content-Type':'application/json'},'{"title":"Test"}')[0],201)
        self.assertEqual(json.loads(f.request('/api/chats')[1])['chats'][0]['title'],'Test')
    def test_popup_separate_document(self):
        f=self.fixture();code,body,h=f.request('/jarvis-hud');self.assertEqual(code,200)
        self.assertIn('id="jarvisPanel"',body);self.assertIn('jarvisSpokes',body)
        self.assertNotIn('id="messages"',body);self.assertNotIn('getUserMedia',body)
        self.assertEqual(h['Cache-Control'],'no-store');self.assertIn("frame-ancestors 'none'",h['Content-Security-Policy'])
    def test_popup_local_only_and_read_only(self):
        f=self.fixture();self.assertEqual(f.request('/jarvis-hud',headers={'Sec-Fetch-Site':'cross-site'})[0],404)
        self.assertEqual(f.request('/jarvis-hud','POST',{'Content-Type':'application/json'},'{}')[0],404)
        lan=self.fixture(lan=True);auth='Basic '+base64.b64encode(b'mediahub:preview-password').decode()
        self.assertEqual(lan.request('/jarvis-hud')[0],401);self.assertEqual(lan.request('/jarvis-hud',headers={'Authorization':auth})[0],404)
    def test_popup_named_and_explicit_fallback(self):
        f=self.fixture();body=f.request('/')[1]
        self.assertIn("window.open('/jarvis-hud','MediaHubJarvisHUD'",body)
        self.assertIn("button.addEventListener('click',openHud)",body)
        self.assertIn("window.addEventListener('load',openHud",body);self.assertIn('hint.hidden=!!hud',body)
    def test_popup_state_transport_bounded(self):
        f=self.fixture();chat=f.request('/')[1];hud=f.request('/jarvis-hud')[1]
        for page in (chat,hud):self.assertIn("BroadcastChannel('mediahub-jarvis-visual-v1')",page)
        self.assertIn('channel.postMessage({phase,level})',chat)
        self.assertIn('performance.now()-chatLast<1000',hud)
        self.assertIn("['off','unavailable','closed'].includes(phase)",hud)
    def test_popup_preview_uses_simulation_label(self):
        f=self.fixture(preview=True);self.assertIn('SIMULIERTE VORSCHAU',f.request('/jarvis-hud')[1]);self.assertIn('id="mic" disabled',f.request('/')[1])
    def test_popup_animation_lifecycle(self):
        f=self.fixture();hud=f.request('/jarvis-hud')[1]
        for token in ('epoch=0','requestAnimationFrame(paint)','cancelAnimationFrame(frameTimer)','controller.abort()','visibilitychange',"canvas.getContext('2d')"):
            self.assertIn(token,hud)
    def test_popup_original_canvas_design_and_real_level(self):
        f=self.fixture();hud=f.request('/jarvis-hud')[1]
        for token in ('<canvas id="jarvisSpokes"','J.A.R.V.I.S.','i<72','createRadialGradient','level/100*2.5',"phase==='speaking'",'prefers-reduced-motion'):
            self.assertIn(token,hud)
    def test_redirect_not_followed(self):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(302);self.send_header('Location','http://127.0.0.1:1/');self.end_headers()
            def log_message(self,*args):pass
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler);t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
        try:self.assertIsNone(bridge_mod.jarvis_visual(f'http://127.0.0.1:{server.server_port}'))
        finally:server.shutdown();server.server_close();t.join(3)

def preview():
    import webbrowser
    f=BrowserFixture(preview=True);started=time.monotonic()
    def status():
        seconds=time.monotonic()-started;phase=('off','armed','listening','thinking','preparing','speaking','speaking','speaking','suspended')[int(seconds/2)%9]
        if phase=='suspended':return {'state':'sleeping'}
        return {'state':'ready','phase':'speaking' if phase=='preparing' else phase,'local':{'running':phase!='off'},'playback_visual':{'playing':phase=='speaking','level':round(50+45*math.sin(seconds*8)) if phase=='speaking' else 0}}
    try:
        with patch.object(f.node.plugin,'local_live_status',side_effect=status):
            print('SIMULIERTE VORSCHAU (kein Mikrofon, kein echtes Audio): '+f.origin,flush=True)
            webbrowser.open(f.origin);input('Zum Beenden der Vorschau ENTER druecken: ')
            print('Vorschau beendet. Keine produktiven Einstellungen geaendert.',flush=True)
    finally:f.close()

if __name__=='__main__':
    if '--preview' in sys.argv:preview()
    else:unittest.main(verbosity=2)
