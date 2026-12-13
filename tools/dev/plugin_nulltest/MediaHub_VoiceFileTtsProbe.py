"""Private file-only TTS proof, using the installed package core and the selected venv."""
import json, sys, os, hashlib
from pathlib import Path
from unittest.mock import patch
from collections import Counter
from contextlib import ExitStack

def run(request):
    p=Path(request); r=json.loads(p.read_text(encoding='utf-8')); root=p.parent
    core=Path(r['core']); sys.path.insert(0,str(core.parent))
    from mediahub_voice_core.piper_tts import PiperModel, PiperEngine, TtsSettings
    backend=r['backend']; target='CUDAExecutionProvider' if backend=='cuda' else 'CPUExecutionProvider'
    assert backend in ('cpu','cuda') and sys.version_info[:3]==(3,12,10) and sys.prefix!=sys.base_prefix
    from importlib.metadata import distributions
    names={str(d.metadata.get('Name','')).lower().replace('_','-') for d in distributions()}
    assert ('onnxruntime-gpu' in names and 'onnxruntime' not in names) if backend=='cuda' else ('onnxruntime' in names and 'onnxruntime-gpu' not in names)
    with ExitStack() as stack:
        if backend=='cuda':
            assert os.environ.get('CUDA_VISIBLE_DEVICES')==r['device'] and r['device'].startswith('GPU-')
            site=Path(sys.prefix)/'Lib'/'site-packages'
            dirs=sorted({str(x.parent) for x in site.rglob('*.dll') if x.relative_to(site).parts[0].lower().startswith('nvidia')})
            assert dirs, 'NVIDIA DLLs missing'
            os.environ['PATH']=os.pathsep.join(dirs+[os.environ.get('PATH','')])
            for d in dirs: stack.enter_context(os.add_dll_directory(d))
        import onnxruntime as ort
        assert ort.__version__=='1.20.0' and target in ort.get_available_providers()
        original=ort.InferenceSession; sessions=[]
        def create(*args,**kwargs):
            args=list(args); opts=args[1] if len(args)>1 else kwargs.get('sess_options')
            if opts is None: opts=ort.SessionOptions()
            opts.enable_profiling=True; opts.profile_file_prefix=str(root/'ort_profile')
            opts.intra_op_num_threads=4; opts.inter_op_num_threads=1
            if len(args)>1: args[1]=opts
            else: kwargs['sess_options']=opts
            s=original(*args,**kwargs); assert s.get_providers()[0]==target
            if backend=='cpu': assert 'CUDAExecutionProvider' not in s.get_providers()
            s.disable_fallback(); sessions.append(s); return s
        spec=PiperModel(**r['spec'])
        with patch.object(ort,'InferenceSession',create):
            engine=PiperEngine(spec,use_cuda=(backend=='cuda'))
            try:
                pcm=engine.synthesize(r['text'],TtsSettings(voice_id=spec.voice_id))
                assert len(sessions)==1
                providers=sessions[0].get_providers(); assert providers[0]==target
                trace=Path(sessions[0].end_profiling())
                counts=Counter(x.get('args',{}).get('provider') for x in json.loads(trace.read_text(encoding='utf-8')) if x.get('cat')=='Node' and x.get('args',{}).get('provider'))
                assert counts[target]>0 and (backend!='cpu' or not counts['CUDAExecutionProvider'])
                raw=pcm.wav_bytes(); assert any(pcm.pcm) and pcm.seconds>0.1
                with (root/'answer.wav').open('xb') as f: f.write(raw)
                report={'status':'PASS','backend':backend,'providers':providers,'executed_nodes':dict(counts),'sha256':hashlib.sha256(raw).hexdigest(),'sample_rate':pcm.rate,'audio_seconds':pcm.seconds,'voice':spec.voice_id}
                with (root/'tts.json').open('x',encoding='utf-8') as f: json.dump(report,f,indent=2)
            finally: engine.close()
if __name__=='__main__': run(sys.argv[1])
