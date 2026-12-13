"""VA-007n private registered Voice test. Never changes the productive Node.
The original nulltest owns the process, dependency install and cleanup.
"""
import argparse
import hashlib
import http.client
import importlib.util
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import uuid
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlencode
from MediaHub_VoiceDevNulltest import plain, verify, digest, command, check_measurements, BENCHMARK_SHA

PINS = {'candidate': {'package': 'D:\\eigenes program\\cheti sicherungs datein\\MediaHub_Sprachbenchmark\\VA007m_Fix1_Paket_20261210_201132_368\\packages\\MediaHub_VoiceAssistant_v0.1.0-dev.mhaiplugin', 'sha256': '6a13f8cfa3c39685fe73aa532d73f6ab6bc68f65cb3c28ffbb19579f1e2e7695', 'public_install_blocked': True, 'archive_files': 35}, 'archives': {'piper': {'file': 'MediaHub_Voice_piper_CPython312_win_amd64_DEV_UNREVIEWED.zip', 'sha256': '2f2d8e12821743bba23096e4b02f3041f4934464a98601ff04a6064ec3ab2dd9', 'bytes': 68495285}, 'wake': {'file': 'MediaHub_Voice_wake_CPython312_win_amd64_DEV_UNREVIEWED.zip', 'sha256': '0a4e0ff535df5e843c359b00a1e47e4ca372daa566255c1183f2a2a3b92fafa1', 'bytes': 78414835}}, 'inputs': [{'key': 'piper/tts/jarvis-high/model.onnx', 'path_after': 'D:\\eigenes program\\cheti sicherungs datein\\MediaHub_Sprachbenchmark\\MHVA007i_20261209_160844_148\\voice_managed_models\\piper\\tts\\jarvis-high\\model.onnx', 'sha256': '48a2a52159cf285addde3a316da1633dcf8e10075468b45543945a3278ad2233'}, {'key': 'piper/tts/jarvis-high/config.json', 'path_after': 'D:\\eigenes program\\cheti sicherungs datein\\MediaHub_Sprachbenchmark\\MHVA007i_20261209_160844_148\\voice_managed_models\\piper\\tts\\jarvis-high\\config.json', 'sha256': '612000f3db0317bc9040a59be25a0e02df85e2fc79b880ae5bbbcc46ab967feb'}, {'key': 'piper/tts/jarvis-medium/model.onnx', 'path_after': 'D:\\eigenes program\\cheti sicherungs datein\\MediaHub_Sprachbenchmark\\MHVA007i_20261209_160844_148\\voice_managed_models\\piper\\tts\\jarvis-medium\\model.onnx', 'sha256': 'e85ba11fefe3e75f378838ae296d094ae19a957cf7301c02ae8397a833903a26'}, {'key': 'piper/tts/jarvis-medium/config.json', 'path_after': 'D:\\eigenes program\\cheti sicherungs datein\\MediaHub_Sprachbenchmark\\MHVA007i_20261209_160844_148\\voice_managed_models\\piper\\tts\\jarvis-medium\\config.json', 'sha256': '08aae63047b948527cd378ebbd2bddc108e8c2a094aad5b8545fade7bd81350b'}, {'key': 'wake/embedding_model.onnx', 'path_after': 'D:\\eigenes program\\cheti sicherungs datein\\MediaHub_Sprachbenchmark\\MHVA007i_20261209_160844_148\\voice_managed_models\\wake\\embedding_model.onnx', 'sha256': '70d164290c1d095d1d4ee149bc5e00543250a7316b59f31d056cff7bd3075c1f'}, {'key': 'wake/melspectrogram.onnx', 'path_after': 'D:\\eigenes program\\cheti sicherungs datein\\MediaHub_Sprachbenchmark\\MHVA007i_20261209_160844_148\\voice_managed_models\\wake\\melspectrogram.onnx', 'sha256': 'ba2b0e0f8b7b875369a2c89cb13360ff53bac436f2895cced9f479fa65eb176f'}, {'key': 'wake/hey_jarvis_v0.1.onnx', 'path_after': 'D:\\eigenes program\\cheti sicherungs datein\\MediaHub_Sprachbenchmark\\MHVA007i_20261209_160844_148\\voice_managed_models\\wake\\hey_jarvis_v0.1.onnx', 'sha256': '94a13cfe60075b132f6a472e7e462e8123ee70861bc3fb58434a73712ee0d2cb'}, {'key': 'nvidia_cublas_cu12-12.6.4.1-py3-none-win_amd64.whl', 'path_after': 'D:\\eigenes program\\cheti sicherungs datein\\MediaHub_Sprachbenchmark\\MHVA007i1_20261209_162719_159\\gpu_wheels\\nvidia_cublas_cu12-12.6.4.1-py3-none-win_amd64.whl', 'sha256': '9e4fa264f4d8a4eb0cdbd34beadc029f453b3bafae02401e999cf3d5a5af75f8'}, {'key': 'nvidia_cuda_runtime_cu12-12.6.77-py3-none-win_amd64.whl', 'path_after': 'D:\\eigenes program\\cheti sicherungs datein\\MediaHub_Sprachbenchmark\\MHVA007i1_20261209_162719_159\\gpu_wheels\\nvidia_cuda_runtime_cu12-12.6.77-py3-none-win_amd64.whl', 'sha256': '86c58044c824bf3c173c49a2dbc7a6c8b53cb4e4dca50068be0bf64e9dab3f7f'}, {'key': 'nvidia_cudnn_cu12-9.10.2.21-py3-none-win_amd64.whl', 'path_after': 'D:\\eigenes program\\cheti sicherungs datein\\MediaHub_Sprachbenchmark\\MHVA007i1_20261209_162719_159\\gpu_wheels\\nvidia_cudnn_cu12-9.10.2.21-py3-none-win_amd64.whl', 'sha256': 'c6288de7d63e6cf62988f0923f96dc339cea362decb1bf5b3141883392a7d65e'}, {'key': 'nvidia_cufft_cu12-11.3.0.4-py3-none-win_amd64.whl', 'path_after': 'D:\\eigenes program\\cheti sicherungs datein\\MediaHub_Sprachbenchmark\\MHVA007i1_20261209_162719_159\\gpu_wheels\\nvidia_cufft_cu12-11.3.0.4-py3-none-win_amd64.whl', 'sha256': '6048ebddfb90d09d2707efb1fd78d4e3a77cb3ae4dc60e19aab6be0ece2ae464'}, {'key': 'nvidia_curand_cu12-10.3.7.77-py3-none-win_amd64.whl', 'path_after': 'D:\\eigenes program\\cheti sicherungs datein\\MediaHub_Sprachbenchmark\\MHVA007i1_20261209_162719_159\\gpu_wheels\\nvidia_curand_cu12-10.3.7.77-py3-none-win_amd64.whl', 'sha256': '6d6d935ffba0f3d439b7cd968192ff068fafd9018dbf1b85b37261b13cfc9905'}, {'key': 'onnxruntime_gpu-1.20.0-cp312-cp312-win_amd64.whl', 'path_after': 'D:\\eigenes program\\cheti sicherungs datein\\MediaHub_Sprachbenchmark\\MHVA007i1_20261209_162719_159\\gpu_wheels\\onnxruntime_gpu-1.20.0-cp312-cp312-win_amd64.whl', 'sha256': '7b217354ce20911405b9599e73c9fbbfe63047a95289efe72f53e611cf1688af'}, {'key': 'nvidia_nvjitlink_cu12-12.6.85-py3-none-win_amd64.whl', 'path_after': 'D:\\eigenes program\\cheti sicherungs datein\\MediaHub_Sprachbenchmark\\MHVA007i1_Fix1_20261209_164546_889\\gpu_wheels\\nvidia_nvjitlink_cu12-12.6.85-py3-none-win_amd64.whl', 'sha256': 'e61120e52ed675747825cdd16febc6a0730537451d867ee58bee3853b1b13d1c'}]}
PLUGIN = 'mediahub.voice_assistant'
PORT = 8766
LIMIT = 2*1024*1024
PASS = 'PASS_PRIVATE_REGISTERED_DIALOG'

def require(ok, message):
    if not ok: raise ValueError(message)

def dump(path, doc):
    with Path(path).open('x',encoding='utf-8') as f: json.dump(doc,f,indent=2,ensure_ascii=False,default=str)

def load(path):
    return json.loads(plain(path).read_text(encoding='utf-8-sig'))

def paths(base, mode):
    base=plain(base); work=plain(base/'cheti sicherungs datein'); plugins=plain(base/'MediaHub-Plugins'); node=plain(base/'MediaHub-AI-Node'); tools=plain(base/'MediaHub-Tools')
    pkg=verify(Path(PINS['candidate']['package']),PINS['candidate']['sha256'])
    require(pkg.is_relative_to(work),'Voice candidate outside development directory')
    archives={k:verify(tools/'release/voice-runtime'/r['file'],r['sha256'],r['bytes']) for k,r in PINS['archives'].items()}
    models={r['key']:verify(Path(r['path_after']),r['sha256']) for r in PINS['inputs'] if not r['key'].endswith('.whl')}
    wheels={r['key']:verify(Path(r['path_after']),r['sha256']) for r in PINS['inputs'] if r['key'].endswith('.whl')} if mode in ('all','gpu') else None
    require(all(p.is_relative_to(work) for p in list(models.values())+list((wheels or {}).values())), 'DEV source outside work directory')
    sys.path.insert(0,str(node))
    from windows_compute_node.runtime_support import voice_models as m, voice_runtime as v
    require(set(models)=={m._key(r) for r in m.ASSETS},'model inventory mismatch')
    for r in m.ASSETS: verify(models[m._key(r)],r['sha256'],r['bytes'])
    if wheels: v._cuda_inputs(wheels,v.CUDA_ACK)
    spec=importlib.util.spec_from_file_location('va_license_gate',plain(plugins/'voice_release_gate.py'))
    gate=importlib.util.module_from_spec(spec);spec.loader.exec_module(gate)
    require(gate.audit_licenses(tools)==67,'central license inventory changed')
    return work,plugins,node,pkg,archives,models,wheels

def test_runtime(base, runtime, mode):
    work=plain(base/'cheti sicherungs datein');runtime=plain(runtime)
    require(runtime.is_relative_to(work) and runtime.name=='runtime' and runtime.parent.name==mode,'Not a VA-007n isolated runtime')
    require(runtime.parent.parent.name=='V' and runtime.parent.parent.parent.name.startswith('VA007n_'),'Not the dedicated nulltest tree')
    settings=load(runtime/'settings.json')
    backend='cuda' if mode=='gpu' else 'cpu'
    require(settings.get('node_name')=='Interaktions-KI-Nulltest-'+backend and settings.get('listen_host')=='127.0.0.1' and settings.get('listen_port')==PORT and settings.get('connection',{}).get('allow_remote_jobs') is False,'Unexpected isolated Node settings')
    return runtime

def console_yes(prompt):
    print(prompt+' (JA/NEIN)',flush=True)
    with open('CONIN$','r') as console: return console.readline().strip().casefold()=='ja'

def gpu_uuid():
    r=subprocess.run(['nvidia-smi','--query-gpu=uuid','--format=csv,noheader'],capture_output=True,text=True,check=True,timeout=10)
    choices=[x.strip() for x in r.stdout.splitlines() if re.fullmatch(r'GPU-[0-9a-fA-F-]{36}',x.strip())]
    mask=os.environ.get('CUDA_VISIBLE_DEVICES')
    if mask: choices=[x for x in choices if x==mask]
    require(len(choices)==1,'Exactly one available/selected NVIDIA GPU required for private Piper probe')
    return choices[0]

def prepare(args):
    runtime=test_runtime(args.base,args.runtime,args.mode)
    report=runtime.parent/'VA007n_Registration.json'
    ev={'status':'FAIL','mode':args.mode,'private_only':True,'public_installation':False,'release_ready':False,'tts_probes':{}}
    try:
        require(os.name=='nt','Windows only')
        with socket.socket() as sock:
            sock.settimeout(1); require(sock.connect_ex(('127.0.0.1',PORT))!=0,'Node still running')
        work,plugins,node,pkg,archives,models,wheels=paths(args.base,args.mode)
        require(shutil.disk_usage(runtime).free>=(12 if wheels else 4)*1024**3,'Insufficient space for fresh Voice runtime')
        from windows_compute_node.runtime_support import voice_models as m, voice_runtime as v, voice_lifecycle as life
        from windows_compute_node.plugins.installer import ComputePluginInstaller
        from windows_compute_node.runtime_support.voice_private_registration import verify_registration
        py=plain(runtime/'private_python'/life.PYTHON_FOLDER/'python.exe')
        inst=ComputePluginInstaller(plugin_root=runtime/'plugins')
        opt={'cuda_wheels':wheels,'cuda_ack':v.CUDA_ACK} if wheels else {}
        print('VA007n: Offline-Voice-Bundle im gestoppten Test-Node installieren.',flush=True)
        result=inst.prepare_voice_dev_bundle(pkg,runtime_root=runtime,managed_python=py,archives=archives,sources=models,approved=True,node_stopped=True,license_ack=m.ACK,**opt)
        require(result['production_ready'] is False and result['activation_ready'] is False,'Unexpected provisioning state')
        require(all(not row['reused'] for row in result['runtime']['profiles'].values()),'Voice runtime was not fresh')
        ev['runtime_profiles']=list(result['runtime']['profiles'])
        ev['bind']=inst.bind_voice_dev_bundle(runtime_root=runtime,managed_python=py,approved=True,node_stopped=True,license_ack=m.ACK)
        ev['registration']=inst.register_voice_private_candidate(pkg,package_sha256=PINS['candidate']['sha256'],runtime_root=runtime,managed_python=py,approved=True,node_stopped=True,license_ack=m.ACK)
        installed=runtime/'plugins'/PLUGIN
        verify_registration(installed)
        # A separate native TTS probe exercises the *registered package's* exact core.
        # Copy only small source files, never a venv or model.
        probe=runtime.parent/'VA007n_TTS';probe.mkdir()
        shutil.copytree(installed/'mediahub_voice_core',probe/'mediahub_voice_core')
        (probe/'tests').mkdir();bench=verify(plugins/'ai_node_plugins/voice_assistant/tests/piper_practice.py',BENCHMARK_SHA)
        shutil.copyfile(bench,probe/'tests/piper_practice.py')
        manifest={'voices':{}}
        for voice in ('jarvis-high','jarvis-medium'):
            a={Path(x['path']).name:x for x in m.ASSETS if x['kind']=='piper' and '/'+voice+'/' in x['path']}
            manifest['voices'][voice]={'voice_id':voice,'folder':str(runtime/life.MODELS/'piper/tts'/voice),'model_sha256':a['model.onnx']['sha256'],'config_sha256':a['config.json']['sha256'],'license_accepted':True,'license_id':'CC-BY-NC-SA-4.0'}
        mf=probe/'voices.json';dump(mf,manifest)
        backend='cuda' if wheels else 'cpu';device=gpu_uuid() if wheels else '-1'
        exe=runtime/life.RUNTIME/'piper'/('venv_cuda' if wheels else 'venv')/'Scripts/python.exe'
        for voice in manifest['voices']:
            name=voice+'_'+backend;dest=probe/name
            command([exe,'-I','-B',probe/'tests/piper_practice.py',mf,voice,backend,dest,device if wheels else 'none'],probe/(name+'.log'),device)
            ev['tts_probes'][name]=check_measurements(dest,backend)
        verify_registration(installed)
        ev['status']='PASS_PRIVATE_REGISTERED_OFFLINE'
    except Exception as exc:
        ev['error']=type(exc).__name__+': '+str(exc)[:1000]
        print('FEHLER: '+ev['error'],flush=True)
    finally: dump(report,ev)
    return int(ev['status']!='PASS_PRIVATE_REGISTERED_OFFLINE')

class ProfileForm(HTMLParser):
    def __init__(self): super().__init__(convert_charrefs=True); self.form=False;self.field=None;self.values={}
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='form': self.form=a.get('action')=='/voice-settings'
        if not self.form:return
        if tag=='input' and a.get('name'):self.values[a['name']]=a.get('value','')
        elif tag=='select':self.field=a.get('name')
        elif tag=='option' and self.field:
            if self.field not in self.values or 'selected' in a:self.values[self.field]=a.get('value','')
    def handle_endtag(self,tag):
        if tag=='form':self.form=False
        if tag=='select':self.field=None

def form_values(html):
    f=ProfileForm();f.feed(html);require('expected' in f.values,'Voice profile form missing');json.loads(f.values['expected']);return f.values

class LocalNode:
    def __init__(self,runtime):
        self.token=load(runtime/'security/api_token.json')['api_token'];require(isinstance(self.token,str) and len(self.token)>=32,'Local bridge token missing')
        self.identity=load(runtime/'node_identity.json')['node_id']
    def request(self,path,payload=None,form=False):
        require(path in ('/health','/plugins','/workers','/voice-settings','/voice-settings/live','/voice-settings/chat','/jobs') or re.fullmatch(r'/jobs/[A-Za-z0-9_-]+(?:/execute)?',path),'Invalid local endpoint')
        headers={'Authorization':'Bearer '+self.token,'Origin':'http://127.0.0.1:8766','Accept':'application/json, text/html'}
        data=None
        if payload is not None:
            headers['Content-Type']='application/x-www-form-urlencoded' if form else 'application/json'
            data=(urlencode(payload) if form else json.dumps(payload,ensure_ascii=False)).encode('utf-8')
        c=http.client.HTTPConnection('127.0.0.1',PORT,timeout=7200 if path.startswith('/jobs') else 180)
        try:
            c.request('GET' if payload is None else 'POST',path,body=data,headers=headers)
            r=c.getresponse();raw=r.read(LIMIT+1)
            require(len(raw)<=LIMIT,'Oversized Node response')
            # Never include raw HTTP response or token in failure reports.
            require(200<=r.status<300,'HTTP '+str(r.status)+' at '+path)
            if path=='/voice-settings':return raw.decode('utf-8')
            return json.loads(raw)
        finally:c.close()
    def check_identity(self):
        h=self.request('/health');require(h.get('status')=='ok' and h.get('node_id')==self.identity,'Wrong Node identity')
    def job(self,kind,payload,mode):
        self.check_identity();r=self.request('/jobs',{'job_type':kind,'payload':payload,'execution':{'mode':mode}});jid=r.get('id') or r.get('job_id')
        require(isinstance(jid,str) and re.fullmatch(r'[A-Za-z0-9_-]+',jid),'Bad job ID')
        f=self.request('/jobs/'+jid+'/execute',{})
        if f.get('status') not in ('completed','succeeded','success','done'): f=self.request('/jobs/'+jid)
        require(f.get('status') in ('completed','succeeded','success','done'),'Job did not complete: '+kind)
        return f['result']['output']


def turn(node, backend, voice, mode, evidence):
    expected=6 if mode=='manual' else 4
    question='Wie viel ist drei plus drei?' if mode=='manual' else 'Hey Jarvis, wie viel ist zwei plus zwei?'
    node.check_identity()
    form=form_values(node.request('/voice-settings'))
    changes={'enabled':'true','manual_allowed':'true','wake_allowed':'true','tts_enabled':'true','wake_word':'Hey Jarvis','speech_model':'medium','speech_backend':backend,'chat_backend':backend,'chat_context':'4096','piper_backend':'cpu','piper_cpu_fallback':'false','tts.voice_id':voice}
    require(set(changes)<=set(form),'Voice profile fields missing')
    form.update(changes);node.request('/voice-settings',form,form=True)
    actual=json.loads(form_values(node.request('/voice-settings'))['expected'])
    require(actual['speech_backend']==actual['chat_backend']==backend and actual['piper_backend']=='cpu' and actual['tts']['voice_id']==voice and actual['piper_cpu_fallback'] is False,'Profile not applied to saved preferences')
    evidence.update(mode=mode,voice=voice,requested_speech_chat_backend=backend,requested_piper_backend='cpu',status='FAIL')
    require(console_yes('Bereit? Nach JETZT SPRECHEN sagen: '+question),'Dialog declined')
    session=uuid.uuid4().hex;started=False
    try:
        r=node.request('/voice-settings/chat',{'action':'start','session':session,'mode':mode,'history':[]})
        require(r.get('accepted') is True,'Local voice start rejected');started=True
        print('JETZT SPRECHEN: '+question,flush=True)
        deadline=time.monotonic()+240;event=None;phases=set();last=None
        while time.monotonic()<deadline:
            live=node.request('/voice-settings/live');phases.add(live.get('phase','unknown'))
            last=node.request('/voice-settings/chat',{'action':'poll','session':session,'after':0})
            require(last.get('matched') is True,'Wrong chat session')
            if last.get('events'):
                event=last['events'][0];break
            if not last.get('running'):
                raise ValueError('Voice stopped before complete dialogue: '+str(last.get('last_result')))
            time.sleep(.25)
        require(event is not None,'Dialogue timed out')
        require(last.get('last_result')=='played','Completed playback not confirmed by plugin')
        from MediaHub_VoiceDialogNulltest import matches_question,matches_number
        require(matches_question(event['text'],3 if mode=='manual' else 2) and matches_number(event['answer'],expected),'Unexpected dialogue result')
        evidence.update(question_recognized=True,answer_correct=True,plugin_result='played',phases=sorted(phases),event_sequence=event['seq'])
    finally:
        if started:
            stopped=node.request('/voice-settings/chat',{'action':'stop','session':session,'after':0})
            require(stopped.get('matched') is True and stopped.get('running') is False,'Voice cleanup not confirmed')
            evidence['cleanup_confirmed']=True
    evidence['heard_correct']=console_yes('Antwort hoerbar und korrekt ('+str(expected)+')?')
    require(evidence['heard_correct'],'Audible result not confirmed')
    evidence['status']='PASS'


def dialog(args):
    runtime=test_runtime(args.base,args.runtime,args.mode);ev={'status':'FAIL','mode':args.mode,'release_ready':False,'private_only':True,'turns':[],'full_cuda_dialog':False}
    try:
        registration=load(runtime.parent/'VA007n_Registration.json');require(registration['status']=='PASS_PRIVATE_REGISTERED_OFFLINE','Missing registration proof')
        n=LocalNode(runtime);n.check_identity()
        rows=n.request('/plugins')['plugins'];match=[p for p in rows if p.get('plugin_id')==PLUGIN]
        require(len(match)==1 and match[0].get('loaded') is True,'Voice plugin not loaded in actual Node')
        ev['voice_loaded']=True;ev['candidate_sha256']=registration['registration']['package_sha256']
        workers=n.request('/workers')['workers'];require(any(w.get('worker_id')==PLUGIN+'.worker' or w.get('id')==PLUGIN+'.worker' for w in workers),'Voice worker not registered')
        ev['worker_registered']=True
        backend='cuda' if args.mode=='gpu' else 'cpu'
        # The existing Speech installer can fetch the medium model in its isolated test cache.
        # Warm up via the actual Node, and require a verified backend separately.
        out=n.job('speech_to_text',{'input':str(plain(args.audio)),'options':{'model':'medium','language':'en','reuse_model':True,'beam_size':1,'max_segments':8,'max_audio_seconds':30}},args.mode)
        t=out['transcription'];require(t.get('engine')=='faster_whisper' and t.get('execution',{}).get('backend')==backend and bool(t.get('text','').strip()),'Speech backend not verified')
        ev['speech_api_backend']=backend
        out=n.job('chat',{'prompt':'Antworte kurz: Was ist MediaHub?','max_tokens':64,'temperature':.2,'thinking':False},args.mode)
        require(out.get('backend_verified') is True and out.get('backend_used')==backend and bool(out.get('text','').strip()),'Chat backend not verified')
        ev['chat_api_backend']=backend
        for mode,voice in (('manual','jarvis-medium'),('wake','jarvis-high')):
            row={};ev['turns'].append(row);turn(n,backend,voice,mode,row)
        ev['status']=PASS
    except Exception as exc:
        ev['error']=type(exc).__name__+': '+str(exc)[:1000];print('FEHLER: '+ev['error'],flush=True)
    finally:dump(runtime.parent/'VA007n_Dialog.json',ev)
    return int(ev['status']!=PASS)


def report(args):
    root=plain(args.root,True);output=plain(args.output,True)
    require(output.parent==root.parent and output.name.startswith('VA007n_Praxistest_'),'Unsafe report destination')
    files={};statuses={}
    modes=('cpu','gpu') if args.mode=='all' else (args.mode,)
    for mode in modes:
        for name in ('Registration','Dialog'):
            p=root/'V'/mode/('VA007n_'+name+'.json')
            if p.is_file():
                b=plain(p).read_bytes();require(len(b)<LIMIT,'Oversized report');files[mode+'/'+p.name]=b;statuses[mode+'/'+name]=json.loads(b)['status']
    expected={mode+'/'+k:v for mode in modes for k,v in [('Registration','PASS_PRIVATE_REGISTERED_OFFLINE'),('Dialog',PASS)]}
    ok=args.exitcode==0 and statuses==expected
    status={'stage':'VA-007n','status':'PASS_PRIVATE_REGISTERED_TEST_SCOPE' if ok else 'FAIL_OR_INCOMPLETE','mode':args.mode,'nulltest_exit':args.exitcode,'evidence':statuses,'release_ready':False,'full_cuda_dialog':False,'online_installation_tested':False,'test_root':str(root)}
    files['Status.json']=json.dumps(status,indent=2).encode()
    manifest={'stage':'VA-007n','files':[{'name':n,'sha256':hashlib.sha256(b).hexdigest(),'bytes':len(b)} for n,b in sorted(files.items())]}
    with zipfile.ZipFile(output,'x',zipfile.ZIP_DEFLATED) as z:
        for n,b in files.items():z.writestr(n,b)
        z.writestr('Manifest.json',json.dumps(manifest,indent=2))
    print('Bericht: '+str(output),flush=True);return int(not ok)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=('preflight','prepare','dialog','report'));p.add_argument('--base',type=Path);p.add_argument('--runtime',type=Path);p.add_argument('--audio',type=Path);p.add_argument('--root',type=Path);p.add_argument('--output',type=Path);p.add_argument('--exitcode',type=int,default=1);p.add_argument('--mode',choices=('all','cpu','gpu'),required=True);a=p.parse_args()
    if a.action=='preflight':paths(a.base,a.mode);print('Gepruefte lokale Voice-Originale vorhanden.');raise SystemExit(0)
    raise SystemExit({'prepare':prepare,'dialog':dialog,'report':report}[a.action](a))
