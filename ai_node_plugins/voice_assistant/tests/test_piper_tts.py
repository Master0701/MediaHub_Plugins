import hashlib
import io
import json
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch, Mock

from mediahub_voice_core import piper_tts as t
from mediahub_voice_core import piper_runtime as r
from mediahub_voice_core import piper_runtime_runner as runner
from mediahub_voice_core.wake_runtime import runtime_paths, _Process


class PiperTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        managed, python, _ = runtime_paths(self.base)
        managed.parent.mkdir(parents=True)
        managed.touch()
        python.parent.mkdir(parents=True)
        python.touch()
        (python.parent.parent / 'pyvenv.cfg').write_text(
            f'home = {managed.parent}\ninclude-system-site-packages = false\n')
        self.folder = r.model_folder(self.base, t.DEFAULT_VOICE)
        self.folder.mkdir(parents=True)
        self.hashes = {}
        for name, data in [('model.onnx', b'model'), ('config.json', b'{}')]:
            (self.folder / name).write_bytes(data)
            self.hashes[name] = hashlib.sha256(data).hexdigest()
        self.spec = r.stock_voice(self.base, t.DEFAULT_VOICE, self.hashes, license_accepted=True)

    def test_defaults_and_plan(self):
        self.assertEqual(t.TtsSettings().voice_id, 'jarvis-high')
        plan = r.provisioning_plan(self.base)
        self.assertEqual(set(plan['voices']), {'jarvis-high', 'jarvis-medium'})
        self.assertEqual(plan['package'], 'piper-tts==1.9.0')
        self.assertTrue(plan['requires_confirmation'])
        self.assertFalse(r.status(self.base)['worker_available'])

    def test_settings_bounds(self):
        for kw in ({'speed':0}, {'speed':float('nan')}, {'volume':1.1}, {'volume':True}, {'voice_id':'other'}):
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                t.TtsSettings(**kw)
        self.assertEqual(t.TtsSettings('jarvis-medium', 2, 0).speed, 2)

    def test_text_validation(self):
        for text in ('', ' ', 'a'*1001, '\x00', '\ud800', 5):
            with self.subTest(text=repr(text)), self.assertRaises(ValueError):
                t.checked_text(text)
        self.assertEqual(t.checked_text('  Guten Morgen!  '), 'Guten Morgen!')

    def test_model_and_config_hashes(self):
        self.assertEqual(self.spec.verify(), (self.folder/'model.onnx', self.folder/'config.json'))
        (self.folder/'config.json').write_bytes(b'changed')
        with self.assertRaisesRegex(t.PiperError,'hash_mismatch'):
            self.spec.verify()

    def test_license_required(self):
        with self.assertRaisesRegex(t.PiperError,'license'):
            r.stock_voice(self.base, 'jarvis-high', self.hashes).verify()
        with self.assertRaises(t.PiperError):
            t.PiperModel('jarvis-high', str(self.folder), *self.hashes.values(), True, 'MIT').verify()

    def test_missing_asset(self):
        (self.folder/'model.onnx').unlink()
        with self.assertRaises(t.PiperError): self.spec.verify()

    def test_invalid_hash_manifest(self):
        with self.assertRaises(t.PiperError): r.stock_voice(self.base, 'jarvis-high', {})
        with self.assertRaises(ValueError): r.model_folder(self.base, '../other')

    def test_wav_without_wave_module(self):
        a = t.PcmAudio(22050, b'\x00\x01'*22050)
        self.assertEqual(a.seconds, 1)
        wav = a.wav_bytes()
        self.assertEqual(wav[:4], b'RIFF')
        self.assertEqual(struct.unpack_from('<I', wav, 24)[0], 22050)
        self.assertEqual(wav[44:], a.pcm)
        self.assertEqual(struct.unpack_from('<I', wav, 40)[0], len(a.pcm))

    def test_invalid_pcm(self):
        for rate, data in [(None,b'aa'), (44100,b'a'), (44100,b''), (90000,b'aa'), (True,b'aa')]:
            with self.assertRaises(t.PiperError): t.PcmAudio(rate,data)

    def test_piper_api_cpu_and_reuse(self):
        chunk = SimpleNamespace(sample_rate=22050,sample_channels=1,sample_width=2,audio_int16_bytes=b'\0\1')
        voice = Mock(); voice.synthesize.side_effect = lambda *a, **k: iter([chunk,chunk])
        load = Mock(return_value=voice); config = Mock(side_effect=lambda **kw: kw)
        module = SimpleNamespace(PiperVoice=SimpleNamespace(load=load),SynthesisConfig=config)
        with patch.dict(sys.modules, {'piper_tts':module}), patch('importlib.metadata.version',return_value=t.PIPER_VERSION):
            e = t.PiperEngine(self.spec)
            for _ in range(2):
                self.assertEqual(e.synthesize('Hallo', t.TtsSettings(speed=1.25,volume=.6)).pcm,b'\0\1'*2)
            load.assert_called_once_with(str(self.folder/'model.onnx'),config_path=str(self.folder/'config.json'),use_cuda=False)
            config.assert_called_with(volume=.6,length_scale=.8)
            self.assertEqual(voice.synthesize.call_count,2)
            with self.assertRaises(t.PiperError): e.synthesize('Hallo',t.TtsSettings('jarvis-medium'))
            e.close()
            with self.assertRaises(t.PiperError): e.synthesize('Hallo',t.TtsSettings())

    def test_variation_factors(self):
        voice = Mock(); voice.config = SimpleNamespace(noise_scale=.6, noise_w_scale=.8)
        voice.synthesize.return_value = [SimpleNamespace(sample_rate=22050,sample_channels=1,sample_width=2,audio_int16_bytes=b'aa')]
        cfg = Mock(side_effect=lambda **kw:kw)
        module = SimpleNamespace(PiperVoice=SimpleNamespace(load=lambda *a,**k:voice),SynthesisConfig=cfg)
        with patch.dict(sys.modules, {'piper_tts':module}), patch('importlib.metadata.version',return_value=t.PIPER_VERSION):
            engine=t.PiperEngine(self.spec)
            engine.synthesize('Hallo',t.TtsSettings(speed=.9,volume=.9,noise_factor=.5,rhythm_factor=.5))
            cfg.assert_called_with(volume=.9,length_scale=1/.9,noise_scale=.3,noise_w_scale=.4)
            engine.synthesize('Hallo',t.TtsSettings(noise_factor=0,rhythm_factor=0))
            cfg.assert_called_with(volume=1.,length_scale=1.,noise_scale=0.,noise_w_scale=0.)
    def test_variation_bounds(self):
        for name in ('noise_factor','rhythm_factor'):
            for v in (-.1,1.1,True,float('inf'),float('nan'),'0.5'):
                with self.assertRaises(ValueError): t.TtsSettings(**{name:v})

    def test_piper_bad_chunk_and_limit(self):
        voice = Mock(); module=SimpleNamespace(PiperVoice=SimpleNamespace(load=lambda *a,**k:voice),SynthesisConfig=lambda **k:k)
        with patch.dict(sys.modules,{'piper_tts':module}), patch('importlib.metadata.version',return_value=t.PIPER_VERSION):
            e=t.PiperEngine(self.spec)
            for channels, raw in [(2,b'aa'),(1,b'a'),(1,b'aa'*10)]:
                voice.synthesize.return_value=iter([SimpleNamespace(sample_rate=22050,sample_width=2,sample_channels=channels,audio_int16_bytes=raw)])
                with patch.object(t,'MAX_PCM',8),self.assertRaises(t.PiperError):e.synthesize('Hallo',t.TtsSettings())

    def test_version_mismatch(self):
        with patch('importlib.metadata.version',return_value='0.1'),self.assertRaisesRegex(t.PiperError,'version'):
            t.PiperEngine(self.spec)

    def test_no_launch_without_valid_runtime(self):
        _, python, _ = runtime_paths(self.base); python.unlink()
        start=Mock()
        with self.assertRaisesRegex(t.PiperError,'runtime_unavailable'):
            r.IsolatedPiper(self.base,self.spec,process_factory=start)
        start.assert_not_called()

    def test_runner_order_and_license(self):
        from dataclasses import asdict
        for req in [{'id':1,'op':'synthesize','text':'Hi','settings':{}},
                    {'id':2,'op':'load','model':asdict(self.spec)},
                    {'id':1,'op':'load','model':{**asdict(self.spec),'license_accepted':False}}]:
            f=Mock(); sink=io.BytesIO()
            runner.serve(io.BytesIO(json.dumps(req).encode()+b'\n'),sink,self.base/'out',f)
            f.assert_not_called();self.assertEqual(sink.getvalue(),b'')

    def _real_child_factory(self, *, mode='normal'):
        core = str(Path(r.__file__).resolve().parents[1])
        code = '''import sys, pathlib, time
sys.path.insert(0,sys.argv[1])
from mediahub_voice_core.piper_runtime_runner import serve
from mediahub_voice_core.piper_tts import PcmAudio
class Fake:
    def __init__(self,spec): self.n=0
    def synthesize(self,text,settings):
        self.n+=1
        if sys.argv[3]=='fail': raise RuntimeError('test')
        return PcmAudio(22050, bytes([self.n,0])*10)
    def close(self): pass
serve(sys.stdin.buffer,sys.stdout.buffer,pathlib.Path(sys.argv[2]),Fake)
'''
        def factory(command):
            return _Process([sys.executable,'-I','-u','-c',code,core,command[-1],mode])
        return factory

    def test_real_child_reuses_model_and_cleans_output(self):
        p=r.IsolatedPiper(self.base,self.spec,process_factory=self._real_child_factory())
        self.addCleanup(p.close)
        self.assertEqual(p.synthesize('Hallo').pcm,b'\x01\0'*10)
        self.assertEqual(p.synthesize('Guten Morgen').pcm,b'\x02\0'*10)
        self.assertFalse(p._output.exists())
        p.close();self.assertFalse(p._output.parent.exists())
        with self.assertRaises(t.PiperError):p.synthesize('Hallo')

    def test_real_child_failure_closes(self):
        p=r.IsolatedPiper(self.base,self.spec,process_factory=self._real_child_factory(mode='fail'))
        self.addCleanup(p.close)
        with self.assertRaisesRegex(t.PiperError,'synthesis_failed'):p.synthesize('Hallo')
        self.assertTrue(p._closed);self.assertFalse(p._output.parent.exists())

    def test_corrupt_output_rejected(self):
        fake=Mock();fake.request.side_effect=[{'ok':True},{'ok':True,'rate':22050,'bytes':4}]
        p=r.IsolatedPiper(self.base,self.spec,process_factory=lambda _:fake)
        self.addCleanup(p.close)
        with self.assertRaises(t.PiperError):p.synthesize('Hallo')
        fake.close.assert_called_once()

    def test_mismatch_refused_without_child_request(self):
        fake=Mock();p=r.IsolatedPiper(self.base,self.spec,process_factory=lambda _:fake)
        self.addCleanup(p.close)
        with self.assertRaises(t.PiperError):p.synthesize('Hallo',t.TtsSettings('jarvis-medium'))
        self.assertEqual(fake.request.call_count,1)

    def test_model_path_must_match_managed_voice(self):
        wrong=t.PiperModel('jarvis-medium',str(self.folder),self.hashes['model.onnx'],self.hashes['config.json'],True)
        with self.assertRaisesRegex(t.PiperError,'directory_mismatch'):r.IsolatedPiper(self.base,wrong)


if __name__=='__main__':unittest.main()
