"""Private DEV Voice nulltest adapter. Never bypasses public installation gate.
A package and real offline runtime are rebuilt; TTS probes run from packaged core.
No live Node job, microphone capture, publishing or production activation here.
"""
import tempfile
import argparse, hashlib, importlib.util, json, os, re, shutil, stat, subprocess, sys, tarfile, traceback, wave, zipfile
from pathlib import Path
CPYTHON_SHA='5ac66ae49a2104efeba985c1dc1cb40987757ee81cc6c7f218d10b801f3276ed'
BENCHMARK_SHA='2d8de99eb60635ef1d27ab2dd0dc3656651cc6af533796c4e3655d6ffc72e26d'
def digest(p):
    with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()

def plain(p, missing=False):
    p=Path(p).absolute()
    for q in (*reversed(p.parents),p):
        try: s=q.lstat()
        except FileNotFoundError:
            if missing: continue
            raise
        if stat.S_ISLNK(s.st_mode) or getattr(s,'st_file_attributes',0)&0x400:
            raise ValueError('Linked path refused: '+str(q))
    return p

def verify(p,expected,size=None):
    p=plain(p)
    if not p.is_file() or (size is not None and p.stat().st_size!=size) or digest(p)!=expected:
        raise ValueError('File hash/size mismatch: '+str(p))
    return p

def extract_python(archive, target):
    # Exact pinned tarball, regular members only. No extraction via OS tar or links.
    target=plain(target,True)
    if target.exists(): raise ValueError('Target already exists')
    with tarfile.open(archive,'r:gz') as t:
        members=t.getmembers(); seen=set(); planned=[]; total=0
        for m in members:
            name=m.name.rstrip('/')
            parts=name.split('/')
            if not parts or parts[0]!='python' or any(not x or x in ('.','..') or any(c in x for c in '\\:<>"|?*') or x[-1] in ' .' or x.split('.')[0].upper() in {'CON','PRN','AUX','NUL',*(f'COM{i}' for i in range(1,10)),*(f'LPT{i}' for i in range(1,10))} for x in parts):
                raise ValueError('Unsafe CPython tar member: '+name)
            if not (m.isdir() or m.isfile()) or (len(parts)==1 and not m.isdir()): raise ValueError('Special CPython tar member: '+name)
            key='/'.join(parts[1:]).casefold()
            if key in seen: raise ValueError('Duplicate CPython tar member: '+name)
            seen.add(key); total+=m.size
            if total>2*1024**3 or len(seen)>100000: raise ValueError('CPython archive limit exceeded')
            planned.append((m,parts[1:]))
        if 'python.exe' not in seen: raise ValueError('CPython executable absent')
        target.mkdir(parents=True,exist_ok=False)
        for m,parts in planned:
            p=plain(target.joinpath(*parts),True)
            if m.isdir(): p.mkdir(parents=True,exist_ok=True)
            else:
                p.parent.mkdir(parents=True,exist_ok=True)
                with t.extractfile(m) as src,p.open('xb') as dst: shutil.copyfileobj(src,dst)
                if p.stat().st_size!=m.size: raise ValueError('Truncated CPython extraction')
    return {'members':len(planned),'uncompressed_bytes':total,'python':str(target/'python.exe')}

def launcher_check(folder):
    expected=(folder/'python.exe').resolve(strict=True)
    rows=[]
    for p in sorted(folder.glob('*.exe')):
        plain(p)
        if not zipfile.is_zipfile(p): continue  # Python redirectors not distlib wrappers
        with zipfile.ZipFile(p) as z:
            if '__main__.py' not in z.namelist(): raise ValueError('Unexpected executable ZIP: '+str(p))
            start=min(x.header_offset for x in z.infolist())
        with p.open('rb') as f: prefix=f.read(start)
        index=prefix.rfind(b'#!')
        if index<0: raise ValueError('Launcher shebang missing: '+str(p))
        raw=prefix[index+2:].decode('utf-8').strip()
        # Distlib writes either a bare absolute path, or quotes around a spaced path.
        target=raw[1:-1] if raw.startswith('"') and raw.endswith('"') else raw
        ok=Path(target).is_absolute() and Path(target).resolve()==expected
        rows.append({'file':p.name,'target':target,'sha256':digest(p),'verified':ok})
        if not ok: raise ValueError('Launcher points outside new runtime: '+str(p))
    if not any(r['file'].lower()=='pip.exe' for r in rows): raise ValueError('pip.exe launcher missing')
    return rows

def tree_check(root):
    count=0; size=0
    for folder,dirs,files in os.walk(root,followlinks=False,onerror=lambda e: (_ for _ in ()).throw(e)):
        for name in dirs+files:
            p=plain(Path(folder)/name); s=p.lstat()
            if stat.S_ISREG(s.st_mode): count+=1;size+=s.st_size
            elif not stat.S_ISDIR(s.st_mode): raise ValueError('Special file: '+str(p))
    return {'files':count,'bytes':size,'links':0}

def dump(path, obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2,default=str),encoding='utf-8')

def env_for(device):
    env={k:v for k,v in os.environ.items() if not k.upper().startswith(('PYTHON','PIP_')) and k.upper()!='VIRTUAL_ENV'}
    env.update(CUDA_VISIBLE_DEVICES=device,PYTHONDONTWRITEBYTECODE='1',PIP_CONFIG_FILE=os.devnull)
    return env

def gpu_select():
    smi=shutil.which('nvidia-smi')
    if not smi: raise ValueError('nvidia-smi fehlt; CUDA nicht getestet')
    r=subprocess.run([smi,'--query-gpu=uuid,name,memory.free','--format=csv,noheader,nounits'],capture_output=True,text=True,timeout=10,check=True)
    print(r.stdout,flush=True)
    choices=[x.split(',')[0].strip() for x in r.stdout.splitlines() if re.fullmatch(r'GPU-[0-9a-fA-F-]+',x.split(',')[0].strip())]
    mask=os.environ.get('CUDA_VISIBLE_DEVICES')
    if mask: choices=[x for x in choices if x==mask]
    if not choices: raise ValueError('Keine eindeutig freigegebene GPU')
    choice=input('GPU-UUID fuer exklusiven Voice-Test: ').strip()
    if choice not in choices: raise ValueError('GPU nicht freigegeben; kein CPU-Fallback')
    return choice

def command(args,log,device='-1',timeout=600):
    print('Test: '+log.name,flush=True)
    with log.open('xb') as f:
        r=subprocess.run([str(x) for x in args],stdout=f,stderr=subprocess.STDOUT,env=env_for(device),timeout=timeout,cwd=log.parent)
    if r.returncode: raise RuntimeError(f'{log.name}: exit {r.returncode}')

def check_measurements(folder, backend):
    data=json.loads((folder/'measurements.json').read_text(encoding='utf-8'))
    provider='CUDAExecutionProvider' if backend=='cuda' else 'CPUExecutionProvider'
    counts=data['executed_nodes_by_provider']
    if data['status']!='pass' or counts.get(provider,0)<=0 or len(data['jobs'])!=4:
        raise ValueError('Real inference evidence incomplete')
    if backend=='cpu' and counts.get('CUDAExecutionProvider',0): raise ValueError('Unexpected CUDA in CPU test')
    if len({r['file'] for r in data['jobs']})!=4 or not data.get('providers') or data['providers'][0]!=provider:
        raise ValueError('Provider or WAV inventory mismatch')
    for row in data['jobs']:
        name=row['file']
        if Path(name).name!=name: raise ValueError('Invalid WAV path')
        with wave.open(str(folder/name),'rb') as f:
            if f.getnframes()<=0 or f.getnchannels()!=1 or f.getsampwidth()!=2: raise ValueError('Invalid WAV')
    return {'status':'PASS','jobs':len(data['jobs']),'executed_nodes':counts}

def safe_root(root, repos):
    root=plain(root,True)
    if root.exists() or any(root==p or p in root.parents for p in repos):
        raise ValueError('Fresh external private test root required')
    return root

def main(args):
    node=plain(args.node); plugins=plain(args.plugins); tools=plain(args.tools)
    root=safe_root(args.output,(node,plugins,tools))
    root.mkdir(parents=True,exist_ok=False)
    report=root/'report';report.mkdir(); status={'status':'FAIL','stage':'VA-007j.2a','mode':args.mode,'public_installation':False,'release_ready':False,'node_api_tested':False,'microphone_tested':False,'full_dialog_tested':False,'results':{}}
    errors=[]
    scratch=None
    source_scratch=None
    try:
        if os.name!='nt': raise ValueError('Windows-only private DEV test')
        if args.private_ack!='JA': raise ValueError('Private acknowledgement required')
        gpu=args.mode in ('all','gpu')
        if gpu and args.cuda_ack!='JA': raise ValueError('CUDA acknowledgement required')
        if shutil.disk_usage(root).free < (10 if gpu else 4)*1024**3: raise ValueError('Not enough test disk space (10 GiB CUDA / 4 GiB CPU)')
        if shutil.disk_usage(Path(os.environ.get('TEMP',str(root)))).free < (4 if gpu else 1)*1024**3: raise ValueError('Not enough temporary disk space')
        spec=importlib.util.spec_from_file_location('va_license_gate',plain(plugins/'voice_release_gate.py'))
        gate=importlib.util.module_from_spec(spec);spec.loader.exec_module(gate)
        status['license_checks']=gate.audit_licenses(tools)
        if status['license_checks']!=67: raise ValueError('Unexpected central license inventory; review before test')
        archives=None; wheels=None; models=None; cpython=None
        if args.bootstrap_archive is not None and not args.runtime_online: raise ValueError('Bootstrap archive requires online mode')
        if args.runtime_online and args.inputs is not None: raise ValueError('Online mode refuses local DEV input JSON')
        if not args.runtime_online:
            if args.inputs is None: raise ValueError('Local DEV input JSON required')
            cfg=json.loads(plain(args.inputs).read_text(encoding='utf-8-sig'))
            cpython=verify(Path(cfg['cpython']),CPYTHON_SHA,41960587)
            models={k:plain(Path(v)) for k,v in cfg['models'].items()}
            archives={k:plain(Path(v)) for k,v in cfg['archives'].items()}
            wheels={k:plain(Path(v)) for k,v in cfg['cuda_wheels'].items()} if gpu else None
        bench=verify(plugins/'ai_node_plugins/voice_assistant/tests/piper_practice.py',BENCHMARK_SHA)
        uuid=gpu_select() if gpu else None
        # All native wheels pinned by installer; only explicit runtime-online may download.
        sys.path.insert(0,str(node))
        from windows_compute_node.plugins.installer import ComputePluginInstaller
        from windows_compute_node.runtime_support import voice_models as m, voice_runtime as v, voice_lifecycle as life
        # Check all inputs before extracting CPython or building a package.
        status['runtime_source']='explicit_local_dev'
        if args.runtime_online:
            import MediaHub_VoiceRuntimeInputs as inputs
            from windows_compute_node.runtime_support import voice_tool_download as downloader
            plan=inputs.runtime_plan(downloader,tools,args.mode)
            inputs.require_ready(plan)
            import MediaHub_VoiceSourceInputs as sources
            source_plan=sources.plan(downloader,m,tools)
            sources.require_ready(source_plan)
            if args.download_ack!='JA': raise ValueError('Explicit download confirmation required')
            for spec in plan['packages']:
                if spec['id']=='voice-piper-cuda-addon':
                    if spec['wheels']!=v.CUDA_WHEELS: raise ValueError('CUDA installer/catalog mismatch')
                else:
                    pin=v.ARCHIVES[{'voice-piper':'piper','voice-wake':'wake'}[spec['id']]]
                    if (pin['sha256'],pin['bytes'],pin['wheels'])!=(spec['package_sha256'],spec['package_bytes'],spec['wheels']):
                        raise ValueError('Installer/catalog mismatch; review package pins first')
            if shutil.disk_usage(root).free < (10 if gpu else 4)*1024**3 + source_plan['python']['max_bytes'] + 2*source_plan['model_bytes'] + plan['download_bytes'] + sum(w['bytes'] for p in plan['packages'] if p['id']=='voice-piper-cuda-addon' for w in p['wheels']):
                raise ValueError('Insufficient space for online runtime plus fresh installation')
            source_scratch=tempfile.TemporaryDirectory(prefix='voice_sources_',dir=root)
            if args.bootstrap_archive is not None:
                boot=plain(root.parent/'_VoiceBootstrap'/sources.PYTHON_NAME)
                if plain(args.bootstrap_archive)!=boot: raise ValueError('Bootstrap archive is outside this test run')
            cpython,models=sources.acquire(downloader,m,tools,Path(source_scratch.name),confirmed=True,python_archive=args.bootstrap_archive)
            dump(report/'SourceDownloadPlan.json',source_plan)
            status['python_source']='github_tools_verified';status['model_source']='original_sources_verified'
            if gpu: scratch=tempfile.TemporaryDirectory(prefix='cuda_wheels_',dir=root)
            archives,wheels=inputs.acquire(downloader,tools,args.mode,root/'downloads',Path(scratch.name) if scratch else None,confirmed=True)
            status['runtime_source']='github_tools_verified';status['full_online_nulltest']=False
            dump(report/'RuntimeDownloadPlan.json',plan)
        if set(models)!={m._key(a) for a in m.ASSETS}: raise ValueError('Wrong model set')
        for a in m.ASSETS: verify(models[m._key(a)],a['sha256'],a['bytes'])
        if set(archives)!=set(v.ARCHIVES): raise ValueError('Wrong archive set')
        for k,p in archives.items(): verify(p,v.ARCHIVES[k]['sha256'],v.ARCHIVES[k]['bytes'])
        if gpu: v._cuda_inputs(wheels,v.CUDA_ACK)
        candidate=root/'candidate'
        script=plain(plugins/'tools/dev/plugin_nulltest/MediaHub_VoicePackageRegression.py')
        command([sys.executable,'-B',script,node,plugins,'--build-candidate',candidate],report/'candidate_build.log')
        info=json.loads((candidate/'candidate.json').read_text(encoding='utf-8'))
        pkg=verify(Path(info['package']),info['sha256'])
        if pkg.parent!=(candidate/'packages').resolve() or info['public_install_blocked'] is not True: raise ValueError('Candidate proof invalid')
        status['candidate']=info
        inst=ComputePluginInstaller(plugin_root=root/'inspection_only')
        runtime=root/'runtime';runtime.mkdir()
        basepy=runtime/'private_python'/life.PYTHON_FOLDER/'python.exe'
        if args.runtime_online:
            sources.extract_python_zip(downloader,cpython,basepy.parent)
            from windows_compute_node.runtime_support.python_runtime import inspect_managed_python
            if not inspect_managed_python(basepy)['ready']: raise ValueError('Downloaded portable Python health check failed')
        else: extract_python(cpython,basepy.parent)
        options={'cuda_wheels':wheels,'cuda_ack':v.CUDA_ACK} if gpu else {}
        print('Original-Installer: privates Offline-Bundle ...',flush=True)
        result=inst.prepare_voice_dev_bundle(pkg,runtime_root=runtime,managed_python=basepy,archives=archives,sources=models,approved=True,node_stopped=True,license_ack=m.ACK,**options)
        if scratch is not None:
            scratch.cleanup();scratch=None
        if source_scratch is not None:
            source_scratch.cleanup();source_scratch=None
        dump(report/'LifecycleResult.json',result)
        if result['production_ready'] or result['activation_ready'] or not result['runtime']['ready'] or not result['models']['models_verified'] or (runtime/life.ACTIVE).exists():
            raise ValueError('Unexpected lifecycle state')
        expected={'piper','wake'}|({'piper_cuda'} if gpu else set())
        if set(result['runtime']['profiles'])!=expected or any(p['reused'] for p in result['runtime']['profiles'].values()): raise ValueError('Runtime not fresh or missing profile')
        doc=life._read(runtime)
        for name in (life.RUNTIME,life.MODELS):
            if doc['snapshots'][name] is None or life._snapshot(runtime/name)!=doc['snapshots'][name]: raise ValueError('Ownership mismatch')
        folders={'cpu':runtime/life.RUNTIME/'piper/venv/Scripts','wake':runtime/life.RUNTIME/'wake/venv/Scripts'}
        if gpu: folders['cuda']=runtime/life.RUNTIME/'piper/venv_cuda/Scripts'
        dump(report/'LauncherChecks.json',{k:launcher_check(p) for k,p in folders.items()})
        status['runtime_layout']=tree_check(runtime)
        # Extract only the allowlisted package members, already checked by the builder.
        core=root/'package_source';core.mkdir()
        with zipfile.ZipFile(pkg) as z:
            for name in z.namelist():
                parts=name.split('/')
                if parts[0]!='mediahub.voice_assistant' or len(parts)<2 or any(not p or p in ('.','..') or any(c in p for c in '\\:') for p in parts): raise ValueError('Unsafe package member')
                path=plain(core.joinpath(*parts[1:]),True);path.parent.mkdir(parents=True,exist_ok=True)
                with path.open('xb') as f: f.write(z.read(name))
        (core/'tests').mkdir(); shutil.copyfile(bench,core/'tests/piper_practice.py');verify(core/'tests/piper_practice.py',BENCHMARK_SHA)
        manifest={'voices':{}}
        for voice in ('jarvis-high','jarvis-medium'):
            a={Path(x['path']).name:x for x in m.ASSETS if x['kind']=='piper' and '/'+voice+'/' in x['path']}
            manifest['voices'][voice]={'voice_id':voice,'folder':str(runtime/life.MODELS/'piper/tts'/voice),'model_sha256':a['model.onnx']['sha256'],'config_sha256':a['config.json']['sha256'],'license_accepted':True,'license_id':'CC-BY-NC-SA-4.0'}
        mf=root/'voices.json';dump(mf,manifest)
        for backend in ('cpu','cuda') if args.mode=='all' else (('cuda',) if gpu else ('cpu',)):
            for voice in manifest['voices']:
                name=voice+'_'+backend; target=report/name
                command([folders[backend]/'python.exe','-I','-B',core/'tests/piper_practice.py',mf,voice,backend,target,uuid if backend=='cuda' else 'none'],report/(name+'.log'),uuid if backend=='cuda' else '-1')
                status['results'][name]=check_measurements(target,backend)
        status['status']='PASS_PRIVATE_DEV_PACKAGE_TTS_ONLY'
    except Exception as e:
        errors.append(str(e));print('FEHLER: '+str(e),flush=True);dump(report/'Traceback.json',traceback.format_exc())
    finally:
        if scratch is not None:
            try: scratch.cleanup()
            except Exception as e:
                errors.append('CUDA scratch cleanup failed: '+str(e));status['status']='FAIL'
        if source_scratch is not None:
            try: source_scratch.cleanup()
            except Exception as e:
                errors.append('Source scratch cleanup failed: '+str(e));status['status']='FAIL'
        status['errors']=len(errors);dump(report/'Status.json',status);dump(report/'Errors.json',errors)
        files=[p for p in sorted(report.rglob('*')) if p.is_file()]
        manifest={'stage':'VA-007j.2a','files':[{'name':p.relative_to(report).as_posix(),'sha256':digest(p),'bytes':p.stat().st_size} for p in files]}
        with zipfile.ZipFile(root/'VA007j2a_Voice_Nulltest.zip','x',zipfile.ZIP_DEFLATED) as z:
            for p in files: z.write(p,p.relative_to(report).as_posix())
            z.writestr('Manifest.json',json.dumps(manifest,indent=2))
        print('Bericht: '+str(root/'VA007j2a_Voice_Nulltest.zip'),flush=True)
    return int(bool(errors))

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for name in ('node','plugins','tools','output'): parser.add_argument('--'+name,required=True,type=Path)
    parser.add_argument('--inputs',type=Path)
    parser.add_argument('--bootstrap-archive',type=Path)
    parser.add_argument('--mode',choices=('all','cpu','gpu'),required=True)
    parser.add_argument('--private-ack',required=True);parser.add_argument('--cuda-ack',default='')
    parser.add_argument('--runtime-online',action='store_true');parser.add_argument('--download-ack',default='')
    raise SystemExit(main(parser.parse_args()))
