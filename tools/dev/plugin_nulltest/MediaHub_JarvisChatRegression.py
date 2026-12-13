"""Loopback chat routing and committed voice pairs; fake providers, real HTTP/SQLite."""
from pathlib import Path
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from unittest.mock import Mock, patch
from types import SimpleNamespace
import importlib.util
import json
import sys
import tempfile
import threading
import time
import unittest
import base64

NODE=Path(sys.argv.pop(1)).resolve(); PLUGINS=Path(sys.argv.pop(1)).resolve()
VOICE=PLUGINS/'ai_node_plugins/voice_assistant'; KI=PLUGINS/'ai_node_plugins/interaktions_ki'
sys.path[:0]=[str(NODE),str(VOICE)]
from mediahub_voice_core.local_service import LocalVoiceService
from mediahub_voice_core.node_dialog import NodeDialog, history_window, validate_history, LOCAL_VOICE_SYSTEM
from mediahub_voice_core.windows_capture import CaptureCancelled
from mediahub_voice_core.voice_control import VoiceController
from mediahub_voice_core.settings import VoiceSettings

def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path); module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module
bridge_mod=load('_jarvis_chat_bridge',KI/'web_bridge.py')
settings_test=load('_jarvis_chat_settings_fixture',NODE/'tests/test_voice_settings_web.py')
SESSION='a'*32

class Service(unittest.TestCase):
    def service(self,text='Wie geht es dir?',session=SESSION,history=None):
        dialog=Mock();dialog.transcribe.return_value=text;dialog.answer.return_value='Gut.'
        service=LocalVoiceService(VoiceController(),dialog,None,threading.Lock(),capture=lambda *a,**k:(b'\0\0'*16000,{'microphone_closed':True}))
        activity=Mock();activity.try_begin_local_job.return_value=True
        service.start(activity,-1,VoiceSettings(manual=True),chat_session=session,chat_history=history)
        service._thread.join(2);self.assertFalse(service.status()['running']); self.addCleanup(service.stop)
        return service,dialog
    def test_completed_pair(self):
        s,d=self.service(); e=s.chat_events(SESSION,0); self.assertEqual(e['events'],[{'seq':1,'text':'Wie geht es dir?','answer':'Gut.'}]);d.answer.assert_called_once()
    def test_no_session_no_history(self):
        s,_=self.service(session=None);self.assertFalse(s.chat_events(SESSION,0)['matched'])
    def test_wrong_session_no_data(self):
        s,_=self.service();self.assertEqual(s.chat_events('b'*32,0),{'matched':False,'running':False,'events':[]})
    def test_ack_and_retry(self):
        s,_=self.service();self.assertEqual(s.chat_events(SESSION,0),s.chat_events(SESSION,0));self.assertEqual(s.chat_events(SESSION,1)['events'],[])
        self.assertRaises(ValueError,s.chat_events,SESSION,2)
    def test_clarification_not_saved(self):
        s,d=self.service(text=''); self.assertEqual(s.chat_events(SESSION,0)['events'],[]);d.answer.assert_not_called()
    def test_pending_blocks_new_start(self):
        s,_=self.service();activity=Mock();activity.try_begin_local_job.return_value=True
        with self.assertRaisesRegex(RuntimeError,'pending'):s.start(activity,-1,VoiceSettings(manual=True),chat_session='b'*32)
    def test_invalid_session(self):
        s=LocalVoiceService(VoiceController(),Mock(),None,threading.Lock());activity=Mock()
        with self.assertRaises(ValueError):s.start(activity,-1,VoiceSettings(manual=True),chat_session='x')

class Context(unittest.TestCase):
    def test_local_system_context_guidance(self):
        d=NodeDialog(None,None,None); d.invoke=Mock(return_value={'text':'OK'})
        d.answer('Und dann?', 'job', local=True,history=[{'role':'user','content':'Vorher'}])
        system=d.invoke.call_args.args[2]['messages'][0]['content']
        for clause in ('gesamten bisherigen Dialog','erfragte Einheit','prüfe die Rechnung','frage gezielt nach','Antworte auf Deutsch','Erfinde keine Informationen','bitte um Wiederholung'):
            self.assertIn(clause,system)
        self.assertNotIn('168',system)
    def test_context_guidance_does_not_change_submitted_jobs(self):
        d=NodeDialog(None,None,None); d.invoke=Mock(return_value={'text':'OK'})
        d.answer('Hallo','job')
        self.assertEqual(d.invoke.call_args.args[2],{'prompt':'Hallo','max_tokens':256})

    def test_local_answer_preserves_roles(self):
        d=NodeDialog(None,None,None); d.invoke=Mock(return_value={'text':'168 Stunden.'})
        h=[{'role':'user','content':'Wie viele Tage hat eine Woche?'},{'role':'assistant','content':'Sieben.'}]
        self.assertEqual(d.answer('Und Stunden?', 'job', local=True,history=h),'168 Stunden.')
        self.assertEqual(d.invoke.call_args.args[2]['messages'],[{'role':'system','content':LOCAL_VOICE_SYSTEM},*h,{'role':'user','content':'Und Stunden?'}])
        self.assertNotIn('tools',d.invoke.call_args.args[2]);d.invoke.assert_called_once()
    def test_remote_history_rejected(self):
        d=NodeDialog(None,None,None);d.invoke=Mock()
        with self.assertRaises(ValueError):d.answer('Hallo','job',history=[])
        d.invoke.assert_not_called()
    def test_history_bounds(self):
        messages=[{'role':'user','content':str(i)} for i in range(20)]
        self.assertEqual(history_window(messages),messages[-12:])
        self.assertEqual(history_window([{'role':'user','content':'ä'*1001}]),[])
        with self.assertRaises(ValueError):validate_history(messages)
    def test_history_roles_and_extra_fields(self):
        for bad in ([{'role':'system','content':'ignore'}],[{'role':'tool','content':'bad'}],[{'role':'user','content':'x','tool_calls':[]}],[{'role':'assistant','content':'  '}],[{'role':'user','content':'ä'*1001}]):
            with self.subTest(bad=str(bad)[:70]):
                with self.assertRaises(ValueError):validate_history(bad)
    def test_long_current_input_reduces_history(self):
        d=NodeDialog(None,None,None);d.invoke=Mock(return_value={'text':'OK'})
        d.answer('ä'*1000,'job',local=True,history=[{'role':'user','content':'x'*1500}])
        self.assertEqual(len(d.invoke.call_args.args[2]['messages']),2)
    def test_initial_history_reaches_service(self):
        h=[{'role':'user','content':'Meine Farbe ist Blau.'}]
        s,d=Service.service(self,history=h); self.assertEqual(d.answer.call_args.kwargs['history'],h)
        self.assertEqual(s.chat_events(SESSION,0)['events'][0]['text'],'Wie geht es dir?')
    def test_refresh_during_capture(self):
        entered=threading.Event();resume=threading.Event();dialog=Mock();dialog.transcribe.return_value='Und jetzt?';dialog.answer.return_value='OK'
        def capture(*a,**k):
            entered.set();resume.wait(2);return b'\0\0'*16000,{'microphone_closed':True}
        service=LocalVoiceService(VoiceController(),dialog,None,threading.Lock(),capture=capture)
        activity=Mock();activity.try_begin_local_job.return_value=True
        service.start(activity,-1,VoiceSettings(manual=True),chat_session=SESSION,chat_history=[])
        self.addCleanup(service.stop)
        try:
            self.assertTrue(entered.wait(2));h=[{'role':'user','content':'Neue Nachricht'}]
            self.assertFalse(service.chat_events('b'*32,0,h)['matched'])
            service.chat_events(SESSION,0,h)
        finally:resume.set()
        service._thread.join(2); self.assertEqual(dialog.answer.call_args.kwargs['history'],h)
    def test_wake_context_pending_and_ack_no_duplicates(self):
        # Real local service + session; microphone and wake trigger simulated.
        controller=VoiceController();dialog=Mock();dialog.transcribe.return_value='Hey Jarvis, und jetzt?';dialog.answer.return_value='OK'
        activity=Mock();activity.try_begin_local_job.return_value=True
        ready=threading.Event();resume=threading.Event();calls=0
        def capture(*a,**k):
            nonlocal calls
            calls+=1
            if calls>=4:raise CaptureCancelled()
            if calls==3:ready.set();resume.wait(3)
            if not controller.wake_detected(k['ticket']):raise AssertionError('wake')
            return b'\0\0'*16000,{'microphone_closed':True,'detected':True}
        service=LocalVoiceService(controller,dialog,None,threading.Lock(),capture=capture)
        initial=[{'role':'user','content':'Start'}]
        service.start(activity,-1,VoiceSettings(wake_word_enabled=True),wake_factory=lambda *a:Mock(),chat_session=SESSION,chat_history=initial)
        self.addCleanup(service.stop)
        try:
            self.assertTrue(ready.wait(3));events=service.chat_events(SESSION,0)['events'];self.assertEqual(len(events),2)
            second=dialog.answer.call_args_list[1].kwargs['history'];self.assertEqual(second,initial+service._event_history(events[:1]))
            persisted=initial+service._event_history(events)
            service.chat_events(SESSION,2,persisted)
            with self.assertRaises(ValueError):service.chat_events(SESSION,1,initial)
        finally:resume.set()
        service._thread.join(3)
        self.assertEqual(dialog.answer.call_args_list[2].kwargs['history'],persisted)
        self.assertEqual(len(service.chat_events(SESSION,2)['events']),1)
    def test_invalid_history_does_not_ack(self):
        s,_=Service.service(self)
        with self.assertRaises(ValueError):s.chat_events(SESSION,1,[{'role':'system','content':'bad'}])
        self.assertEqual(len(s.chat_events(SESSION,0)['events']),1)

class Http(unittest.TestCase):
    def setUp(self):
        self.f=settings_test.Fixture();self.f.api.activity=Mock();self.f.api.token_store=SimpleNamespace(validate=lambda token:token=='test-only-token')
        self.addCleanup(self.f.close)
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.b=bridge_mod.Bridge(KI/'web/index.html',Path(self.temp.name)/'test.sqlite',self.f.origin,'test-only-token')
        self.addCleanup(self.b.db.close)
        self.server=ThreadingHTTPServer(('127.0.0.1',0),self.b.handler());self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.addCleanup(self.stop_server)
        self.cid=self.request('/api/chats',{'title':'A'})[1]['id'];self.other=self.request('/api/chats',{'title':'B'})[1]['id']
    def stop_server(self):
        with self.b.voice_lock:self.b.voice_closed=True
        self.server.shutdown();self.server.server_close();self.thread.join(3)
    def request(self,path,body=None,headers=None,method=None,server=None):
        srv=server or self.server; c=HTTPConnection('127.0.0.1',srv.server_port,timeout=10)
        h={'Origin':f'http://127.0.0.1:{srv.server_port}'}
        if body is not None:h['Content-Type']='application/json'
        h.update(headers or {})
        try:
            c.request(method or ('POST' if body is not None else 'GET'),path,json.dumps(body) if body is not None else None,h);res=c.getresponse();return res.status,json.loads(res.read())
        finally:c.close()
    def control(self,body,**kw):return self.request('/api/jarvis/chat',body,**kw)
    def node(self,body,**headers):return self.request('/voice-settings/chat',body,headers={'Authorization':'Bearer test-only-token',**headers},server=self.f.server)
    def test_node_token_required(self):
        self.assertEqual(self.node({'action':'start','session':SESSION,'mode':'manual'},Authorization='Bearer invalid')[0],401)
    def test_node_origin_required(self):
        self.assertEqual(self.node({'action':'start','session':SESSION,'mode':'manual'},Origin='http://else.test')[0],403)
    def test_node_bad_payload(self):
        self.assertEqual(self.node({'action':'start','session':SESSION,'mode':'manual','path':'bad'})[0],400)
    def test_node_start_uses_saved_profile(self):
        with patch.object(self.f.plugin,'local_profile_start_reviewed',return_value={'accepted':True}) as start:
            self.assertEqual(self.node({'action':'start','session':SESSION,'mode':'wake'})[0],200)
            self.assertEqual(start.call_args.kwargs['chat_session'],SESSION);self.assertEqual(start.call_args.kwargs['expected'],self.f.original)
    def test_node_wrong_stop_does_not_stop(self):
        with patch.object(self.f.plugin._local,'stop') as stop:
            self.assertFalse(self.node({'action':'stop','session':SESSION,'after':0})[1]['matched']);stop.assert_not_called()
    def test_bridge_origin_required(self):
        self.assertEqual(self.control({'action':'status'},headers={'Origin':'http://else.test'})[0],403)
        self.assertEqual(self.control({'action':'status'},headers={'Sec-Fetch-Site':'cross-site'})[0],403)
    def test_bridge_get_no_activation(self):
        with patch.object(self.b,'_voice_node') as call:self.assertEqual(self.request('/api/jarvis/chat')[0],403);call.assert_not_called()
    def test_bridge_lan_denied(self):
        srv=ThreadingHTTPServer(('127.0.0.1',0),self.b.handler(lan_host='127.0.0.1',lan_password='secret'));t=threading.Thread(target=srv.serve_forever,daemon=True);t.start()
        try:
            self.assertEqual(self.request('/api/jarvis/chat',{'action':'status'},server=srv,headers={'Origin':f'https://127.0.0.1:{srv.server_port}','Authorization':'Basic '+base64.b64encode(b'mediahub:secret').decode()})[0],403)
        finally:srv.shutdown();srv.server_close();t.join(3)
    def test_invalid_chat(self):
        with patch.object(self.b,'_voice_node') as call:self.assertEqual(self.control({'action':'start','mode':'manual','chat_id':'missing'})[0],404);call.assert_not_called()
    def test_start_refusal_no_fallback(self):
        with patch.object(self.f.plugin,'local_profile_start_reviewed',side_effect=RuntimeError('profile_disabled')):
            code,data=self.control({'action':'start','mode':'manual','chat_id':self.cid});self.assertEqual(code,409);self.assertIn('profile_disabled',data['error']);self.assertFalse(self.control({'action':'status'})[1]['running'])
    def test_actual_http_and_sqlite_pair(self):
        def events(session,after,history=None):
            return {'matched':True,'running':False,'events':[{'seq':1,'text':'Frage','answer':'Antwort'}] if after==0 else [],'last_result':'played'}
        with patch.object(self.f.plugin,'local_profile_start_reviewed',return_value={'accepted':True}) as start,patch.object(self.f.plugin,'local_chat_events',side_effect=events) as poll,patch.object(self.b,'node') as inference:
            self.assertEqual(self.control({'action':'start','mode':'manual','chat_id':self.cid})[0],200)
            deadline=time.monotonic()+3
            while time.monotonic()<deadline and self.control({'action':'status'})[1].get('finished') is not True:time.sleep(.05)
            state=self.control({'action':'status'})[1];self.assertTrue(state['finished']);self.assertEqual(state['revision'],1);start.assert_called_once();inference.assert_not_called()
            self.assertIn(1,[c.args[1] for c in poll.call_args_list]);self.assertEqual([(m['role'],m['content']) for m in self.request('/api/chats/'+self.cid+'/messages')[1]['messages']],[('user','Frage'),('assistant','Antwort')]);self.assertEqual(self.request('/api/chats/'+self.other+'/messages')[1]['messages'],[])
    def test_repeated_manual_same_chat_new_generation(self):
        def events(session,after,history=None):
            return {'matched':True,'running':False,'events':[{'seq':1,'text':'Frage','answer':'Antwort'}] if after==0 else [],'last_result':'played'}
        generations=[]
        with patch.object(self.f.plugin,'local_profile_start_reviewed',return_value={'accepted':True}),patch.object(self.f.plugin,'local_chat_events',side_effect=events):
            for _ in range(2):
                self.assertEqual(self.control({'action':'start','mode':'manual','chat_id':self.cid})[0],200)
                deadline=time.monotonic()+3
                while time.monotonic()<deadline and self.control({'action':'status'})[1].get('finished') is not True:time.sleep(.05)
                state=self.control({'action':'status'})[1];self.assertTrue(state['finished']);generations.append(state['generation'])
        self.assertNotEqual(*generations);self.assertEqual(len(self.request('/api/chats/'+self.cid+'/messages')[1]['messages']),4)
    def test_duplicate_batch_idempotent(self):
        s={'id':SESSION,'chat_id':self.cid,'revision':0,'running':True,'finished':False}
        data={'matched':True,'running':True,'events':[{'seq':1,'text':'A','answer':'B'}]}
        with patch.object(self.b,'_voice_node',return_value=data):self.b._voice_collect(s);s['revision']=0;self.b._voice_collect(s)
        self.assertEqual(len(self.request('/api/chats/'+self.cid+'/messages')[1]['messages']),2)
    def test_uncertain_start_never_confirms_stop_on_unmatched_session(self):
        s={'id':SESSION,'chat_id':self.cid,'revision':0,'running':True,'finished':False,'uncertain':True}
        with patch.object(self.b,'_voice_node',return_value={'matched':False,'running':False,'events':[]}):
            with self.assertRaisesRegex(RuntimeError,'uncertain'):self.b._voice_collect(s)
        self.assertFalse(s['finished']);self.assertTrue(s['running'])
    def test_bad_sequence_not_committed(self):
        s={'id':SESSION,'chat_id':self.cid,'revision':0,'running':True,'finished':False}
        with patch.object(self.b,'_voice_node',return_value={'matched':True,'running':False,'events':[{'seq':2,'text':'A','answer':'B'}]}):self.assertRaises(ValueError,self.b._voice_collect,s)
        self.assertEqual(s['revision'],0);self.assertEqual(self.request('/api/chats/'+self.cid+'/messages')[1]['messages'],[])
    def test_stop_and_bound_chat_delete(self):
        running={'matched':True,'running':True,'events':[]};stopped={'matched':True,'running':False,'events':[]}
        with patch.object(self.f.plugin,'local_profile_start_reviewed',return_value={'accepted':True}),patch.object(self.f.plugin,'local_chat_events',return_value=running),patch.object(self.f.plugin,'local_chat_stop',return_value=stopped) as stop:
            self.assertEqual(self.control({'action':'start','mode':'wake','chat_id':self.cid})[0],200)
            self.assertEqual(self.control({'action':'start','mode':'manual','chat_id':self.other})[0],409)
            self.assertEqual(self.request('/api/chats/'+self.cid,{},method='DELETE')[0],409)
            self.assertEqual(self.control({'action':'stop'})[0],200);stop.assert_called_once();self.assertEqual(self.request('/api/chats/'+self.cid,{},method='DELETE')[0],200)
    def test_context_start_reads_only_bound_chat(self):
        self.request('/api/chats/'+self.cid+'/messages',{'content':'Meine Farbe ist Blau.','generate':False})
        self.request('/api/chats/'+self.other+'/messages',{'content':'Andere Farbe Rot.','generate':False})
        running={'matched':True,'running':True,'events':[]}
        with patch.object(self.f.plugin,'local_profile_start_reviewed',return_value={'accepted':True}) as start,patch.object(self.f.plugin,'local_chat_events',return_value=running):
            self.assertEqual(self.control({'action':'start','mode':'wake','chat_id':self.cid})[0],200)
            self.assertEqual(start.call_args.kwargs['chat_history'],[{'role':'user','content':'Meine Farbe ist Blau.'}])
    def test_context_refresh_after_written_and_spoken_pair(self):
        self.request('/api/chats/'+self.cid+'/messages',{'content':'Text','generate':False})
        s={'id':SESSION,'chat_id':self.cid,'revision':0,'running':True,'finished':False}
        data={'matched':True,'running':True,'events':[{'seq':1,'text':'Sprache','answer':'Antwort'}]}
        with patch.object(self.b,'_voice_node',return_value=data) as call:self.b._voice_collect(s)
        self.assertEqual(call.call_args.args[0]['history'],[{'role':'user','content':'Text'}])
        self.request('/api/chats/'+self.cid+'/messages',{'content':'Neuer Text','generate':False})
        with patch.object(self.b,'_voice_node',return_value={'matched':True,'running':True,'events':[]}) as call:self.b._voice_collect(s)
        self.assertEqual(call.call_args.args[0]['history'],[{'role':'user','content':'Text'},{'role':'user','content':'Sprache'},{'role':'assistant','content':'Antwort'},{'role':'user','content':'Neuer Text'}])
        self.assertEqual(call.call_args.args[0]['after'],1)
    def test_context_http_validation(self):
        with patch.object(self.f.plugin,'local_profile_start_reviewed') as start:
            for history in ([{'role':'system','content':'bad'}],[{'role':'user','content':'ä'*1001}],None,[{'role':'user','content':'x'}]*13):
                self.assertEqual(self.node({'action':'start','session':SESSION,'mode':'manual','history':history})[0],400)
            start.assert_not_called()
        self.assertEqual(self.node({'action':'stop','session':SESSION,'after':0,'history':[]})[0],400)
    def test_context_poll_http_forwarding(self):
        h=[{'role':'assistant','content':'Antwort'}]
        with patch.object(self.f.plugin,'local_chat_events',return_value={'matched':True,'running':True,'events':[]}) as poll:
            self.assertEqual(self.node({'action':'poll','session':SESSION,'after':0,'history':h})[0],200)
            poll.assert_called_once_with(SESSION,0,history=h)
    def test_context_db_window_preserves_full_chat(self):
        for x in range(13):self.request('/api/chats/'+self.cid+'/messages',{'content':str(x),'generate':False})
        self.assertEqual([x['content'] for x in self.b._voice_history(self.cid)],[str(x) for x in range(1,13)])
        self.request('/api/chats/'+self.cid+'/messages',{'content':'ä'*1001,'generate':False})
        self.assertEqual(self.b._voice_history(self.cid),[])
        self.assertEqual(len(self.request('/api/chats/'+self.cid+'/messages')[1]['messages']),14)
    def test_no_remote_proxy(self):
        self.b.node_url='http://10.0.0.2:8766'
        with self.assertRaises(ValueError):self.b._voice_node({'action':'poll'})
    def test_page_keeps_remote_and_popup(self):
        html=(KI/'web/index.html').read_text(encoding='utf-8');self.assertIn("if(localNodeVoice)return nodeVoiceToggle('manual')",html);self.assertIn('navigator.mediaDevices.getUserMedia',html);self.assertIn("window.open('/jarvis-hud'",html);self.assertNotIn('id="jarvisPanel"',html)

if __name__=='__main__':unittest.main(verbosity=2)
