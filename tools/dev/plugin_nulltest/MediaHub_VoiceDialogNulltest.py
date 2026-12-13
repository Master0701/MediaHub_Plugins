"""VA-007j.2b: private package-core dialog against the existing isolated CPU Node.
No public Voice install/activation, no cloud, no runtime downloads by this adapter.
The existing Node installer may download Speech/Chat tools as in the original nulltest.
"""
import argparse
import hashlib
import http.client
import json
import os
import re
import sys
import tempfile
import time
import zipfile
from pathlib import Path
from MediaHub_VoiceDevNulltest import plain, verify, digest, tree_check

COMPLETE = {'completed', 'succeeded', 'success', 'done'}
PORT = 8766
LIMIT = 16 * 1024 * 1024


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def request(path, method='GET', payload=None):
    # No proxies, redirects, TLS exceptions or remote hosts. Only this test's Node.
    require(path == '/health' or re.fullmatch(r'/jobs(?:/[A-Za-z0-9_-]+(?:/execute)?)?', path), 'unexpected endpoint')
    conn = http.client.HTTPConnection('127.0.0.1', PORT, timeout=600)
    try:
        body = None if payload is None else json.dumps(payload, ensure_ascii=False).encode('utf-8')
        conn.request(method, path, body=body, headers={'Content-Type':'application/json; charset=utf-8','Accept':'application/json'})
        reply = conn.getresponse()
        require(200 <= reply.status < 300, 'Node HTTP '+str(reply.status)+' at '+path)
        raw = reply.read(LIMIT+1)
        require(len(raw) <= LIMIT, 'oversized Node response')
        obj = json.loads(raw)
        require(isinstance(obj,dict), 'invalid Node response')
        return obj
    finally:
        conn.close()


def job(kind, payload, call=request):
    require(kind in ('speech_to_text','chat'), 'unexpected job type')
    start = time.perf_counter()
    r = call('/jobs','POST',{'job_type':kind,'payload':payload,'execution':{'mode':'cpu'}})
    jid = r.get('job_id') or r.get('id')
    require(isinstance(jid,str) and re.fullmatch(r'[A-Za-z0-9_-]+',jid), 'invalid job id')
    final = call('/jobs/'+jid+'/execute','POST')
    if final.get('status') not in COMPLETE:
        final = call('/jobs/'+jid)
    require(final.get('status') in COMPLETE,'Node job not completed: '+kind)
    result=final.get('result')
    require(isinstance(result,dict) and isinstance(result.get('output'),dict),'worker output missing')
    return result['output'], {'job_id':jid,'seconds':round(time.perf_counter()-start,3)}


def speech_result(out):
    t=out.get('transcription')
    require(isinstance(t,dict) and t.get('engine')=='faster_whisper','faster-whisper not verified')
    back=(t.get('execution') or {}).get('backend') or (out.get('execution') or {}).get('backend')
    require(back=='cpu','Speech backend not CPU')
    text=t.get('text')
    require(isinstance(text,str) and text.strip(),'empty transcription')
    return text


def chat_result(out):
    require(out.get('backend_verified') is True and out.get('backend_used')=='cpu','Chat backend not verified CPU')
    require(not out.get('tool_calls'),'unexpected tool call in arithmetic dialogue')
    text=out.get('text')
    require(isinstance(text,str) and 0<len(text.strip())<=1000,'invalid chat response')
    return text


def matches_number(text, n):
    # Not a semantic proof: a user also has to confirm hearing the correct answer.
    return bool(re.search(r'(?<!\w)(?:'+{4:'4|vier',6:'6|sechs'}[n]+r')(?!\w)',text.casefold()))


def matches_question(text,n):
    words={2:'2|zwei',3:'3|drei'}[n]
    return bool(re.search(r'(?<!\w)(?:'+words+r')(?!\w)\s*(?:plus|\+)\s*(?<!\w)(?:'+words+r')(?!\w)',text.casefold()))


def verify_core(voice):
    status=json.loads(plain(voice/'report/Status.json').read_text(encoding='utf-8'))
    require(status.get('status')=='PASS_PRIVATE_DEV_PACKAGE_TTS_ONLY' and status.get('mode')=='cpu' and status.get('release_ready') is False and status.get('public_installation') is False,'CPU private bundle evidence missing')
    require(set(status.get('results',{}))=={'jarvis-high_cpu','jarvis-medium_cpu'},'both CPU voices not tested')
    info=status['candidate'];pkg=verify(Path(info['package']),info['sha256'])
    require(pkg.is_relative_to(voice/'candidate/packages') and info.get('public_install_blocked') is True,'candidate path or gate invalid')
    core=plain(voice/'package_source');runtime=plain(voice/'runtime')
    require(not (runtime/'voice_managed_active.json').exists(),'public activation marker must not exist')
    with zipfile.ZipFile(pkg) as z:
        prefix='mediahub.voice_assistant/mediahub_voice_core/'
        members={n[len(prefix):]:n for n in z.namelist() if n.startswith(prefix)}
        local={p.name for p in (core/'mediahub_voice_core').iterdir()}
        require(set(members)==local and all(re.fullmatch(r'[A-Za-z0-9_]+\.py',n) for n in members),'package core inventory changed')
        for name,member in members.items():
            verify(core/'mediahub_voice_core'/name,hashlib.sha256(z.read(member)).hexdigest())
    tree_check(runtime)
    return core,runtime,info['sha256']


def confirm(prompt):
    print(prompt+' (JA/NEIN)',flush=True)
    # Child PowerShell pipes stdout to the original nulltest log. Read from console,
    # not from a redirected pipe; on missing interactive console fail explicitly.
    with open('CONIN$','r') as console:
        return console.readline().strip().casefold()=='ja'


def run(args, evidence):
    require(os.name=='nt','Windows interactive test only')
    voice=plain(args.voice_root);nr=plain(args.node_runtime)
    require(voice.parent in nr.parents and voice.name=='Voice_DEV' and nr.name=='runtime','not same isolated nulltest')
    settings=json.loads(plain(nr/'settings.json').read_text(encoding='utf-8-sig'))
    require(settings.get('node_name')=='Interaktions-KI-Nulltest-cpu' and settings.get('listen_host')=='127.0.0.1' and settings.get('listen_port')==PORT and settings.get('connection',{}).get('allow_remote_jobs') is False,'not the isolated CPU test Node')
    require(request('/health').get('status')=='ok','Node not ready')
    core, runtime, pkg_hash=verify_core(voice)
    evidence['package_sha256']=pkg_hash
    sys.path.insert(0,str(core))
    from mediahub_voice_core import provisioning, wake_runtime, piper_runtime
    from mediahub_voice_core.settings import VoiceSettings, ProviderAvailability
    from mediahub_voice_core.voice_control import VoiceController
    from mediahub_voice_core.local_session import LocalSession
    from mediahub_voice_core.dialog import Dialog
    from mediahub_voice_core.windows_capture import winmm, mic_devices, capture_microphone
    from mediahub_voice_core.piper_tts import PcmAudio
    from mediahub_voice_core.providers import windows_playback
    from mediahub_voice_core.node_dialog import LOCAL_VOICE_SYSTEM
    for a in provisioning.ASSETS:
        verify(runtime/'voice_managed_models'/a['kind']/a['path'],a['sha256'],a['bytes'])
    require(len(provisioning.ASSETS)==7,'model inventory changed')
    pb=runtime/'voice_managed_runtime/piper'; wb=runtime/'voice_managed_runtime/wake'
    require(piper_runtime.check_layout(pb)==wake_runtime.check_layout(wb)=='runtime_files_present_unverified','runtime layout invalid')
    wake_hashes={a['path']:a['sha256'] for a in provisioning.ASSETS if a['kind']=='wake'}
    ws=wake_runtime.stock_model(wake_runtime.runtime_paths(wb)[2],wake_hashes,license_accepted=True);ws.verify()
    devices=mic_devices(winmm());require(bool(devices),'no microphone')
    require(args.device==-1 or any(d['id']==args.device for d in devices),'microphone ID not available')
    print('Mikrofon: Windows-Standard (-1) oder gewaehlte ID: '+str(args.device),flush=True)
    for mode,voice_id,number,expected in [('manual','jarvis-medium',3,6),('wake','jarvis-high',2,4)]:
        row={'mode':mode,'voice':voice_id,'expected':expected,'status':'FAIL','events':[]};evidence['turns'].append(row)
        prompt='Wie viel ist drei plus drei?' if mode=='manual' else 'Hey Jarvis, wie viel ist zwei plus zwei?'
        require(confirm('Bereit fuer '+mode+'? Bei JETZT SPRECHEN sagen: '+prompt),'microphone turn declined')
        hashes={Path(a['path']).name:a['sha256'] for a in provisioning.ASSETS if a['kind']=='piper' and '/'+voice_id+'/' in a['path']}
        spec=piper_runtime.stock_voice(pb,voice_id,hashes,license_accepted=True)
        controller=VoiceController();controller.set_availability(ProviderAvailability(True,True,True,True,True))
        controller.configure(VoiceSettings(manual=mode=='manual',wake_word_enabled=mode=='wake',tts_enabled=True,wake_threshold=0.5))
        piper=None; factory=None
        def notify(event):
            row['events'].append(event)
            if event=='ready':print('JETZT SPRECHEN! '+prompt,flush=True)
            elif event=='wake':print('Hey Jarvis erkannt. Satz beenden und still bleiben.',flush=True)
        def capture(*a,**kw):
            raw,ev=capture_microphone(*a,**kw)
            row['capture']={k:v for k,v in ev.items() if k!='device'}
            return raw,ev
        def transcribe(raw):
            # The existing API accepts a local file path. Only a temporary WAV,
            # not a report attachment. Node test job metadata may retain text/path.
            with tempfile.TemporaryDirectory(prefix='mh_voice_dialog_',dir=nr) as tmp:
                path=Path(tmp)/'utterance.wav';path.write_bytes(PcmAudio(16000,raw).wav_bytes())
                out,ev=job('speech_to_text',{'input':str(path),'options':{'model':'tiny','language':'de','reuse_model':True,'beam_size':1,'max_segments':8,'max_audio_seconds':30}})
                text=speech_result(out)
            row['speech']={**ev,'backend':'cpu','engine':'faster_whisper'}
            print('Echte CPU-Transkription erhalten.',flush=True)
            return text
        def chat(text):
            require(matches_question(text,number),'transcription did not contain expected arithmetic question')
            out,ev=job('chat',{'messages':[{'role':'system','content':LOCAL_VOICE_SYSTEM},{'role':'user','content':text}], 'max_tokens':64,'temperature':0.2,'thinking':False})
            answer=chat_result(out);require(matches_number(answer,expected),'expected answer missing')
            row['chat']={**ev,'backend':'cpu','backend_verified':True,'expected_number_present':True}
            print('Echte CPU-Chatantwort erhalten; Sprachausgabe folgt.',flush=True)
            return answer
        def synth(text):
            require('chat' in row,'clarification is not a successful dialogue')
            start=time.perf_counter();audio=piper.synthesize(text)
            row['tts']={'backend':'cpu','seconds':round(time.perf_counter()-start,3),'audio_seconds':audio.seconds,'bytes':len(audio.pcm)}
            return audio
        def play(audio):
            require(row.get('capture',{}).get('microphone_closed') is True,'microphone not confirmed closed')
            windows_playback(audio);row['playback_completed']=True
        def observed(stage,fn):
            def call(*a,**kw):
                try:return fn(*a,**kw)
                except Exception as exc:
                    row['failed_stage']=stage
                    row['failure_reason']=type(exc).__name__+': '+str(exc)[:300]
                    raise
            return call
        try:
            piper=piper_runtime.IsolatedPiper(pb,spec)
            factory=wake_runtime.ResidentWakeFactory(wb,ws) if mode=='wake' else None
            dialog=Dialog(controller,transcribe=observed('stt',transcribe),chat=observed('chat',chat),synthesize=observed('tts',synth),playback=observed('playback',play))
            result=LocalSession(dialog,capture=capture).turn(args.device,wake_factory=factory,notify=notify)
            row['result']=result
            require(result=='played' and row.get('playback_completed') is True and 'chat' in row and 'speech' in row,'dialog did not complete')
            require(mode!='wake' or row['capture'].get('detected') is True,'wake not proven')
            row['heard_correct']=confirm('War die Antwort hoerbar und korrekt ('+str(expected)+')?')
            require(row['heard_correct'],'user did not confirm correct playback')
        finally:
            controller.configure(VoiceSettings())
            try:
                if factory:factory.close()
            finally:
                if piper:piper.close()
        row['cleanup_confirmed']=True;row['status']='PASS'
    evidence['status']='PASS_PRIVATE_CPU_DIALOG_API_BRIDGE_ONLY'


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--voice-root',required=True,type=Path);parser.add_argument('--node-runtime',required=True,type=Path)
    parser.add_argument('--report',required=True,type=Path);parser.add_argument('--device',type=int,default=-1)
    a=parser.parse_args();report=plain(a.report,True)
    require(not report.exists() and report.parent==plain(a.node_runtime).parent,'fresh report required next to isolated Node runtime')
    ev={'stage':'VA-007j.2b','status':'FAIL','release_ready':False,'public_voice_install':False,'voice_registered_in_node':False,'transport':'loopback_node_jobs','turns':[]}
    try: run(a,ev)
    except (Exception,KeyboardInterrupt) as exc:
        ev['error']=type(exc).__name__+': '+str(exc)[:500];print('FEHLER: '+ev['error'],flush=True)
    data=json.dumps(ev,ensure_ascii=False,indent=2).encode('utf-8')
    with report.open('xb') as f:f.write(data)
    archive=report.parent/'VA007j2b_Dialog_Praxistest.zip'
    manifest={'stage':'VA-007j.2b','files':[{'name':report.name,'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()}]}
    with zipfile.ZipFile(archive,'x',zipfile.ZIP_DEFLATED) as z:
        z.writestr(report.name,data);z.writestr('Manifest.json',json.dumps(manifest,indent=2))
    print('Dialogbericht: '+str(archive),flush=True)
    return int(ev['status']!='PASS_PRIVATE_CPU_DIALOG_API_BRIDGE_ONLY')

if __name__=='__main__':raise SystemExit(main())
