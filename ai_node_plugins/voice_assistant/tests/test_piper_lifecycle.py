import sys
from pathlib import Path
import unittest
from unittest.mock import patch, Mock
from contextlib import contextmanager
if __name__ == '__main__':
    sys.path.insert(0,str(Path(sys.argv.pop(1)).resolve()))
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from mediahub_voice_core import piper_lifecycle as m
from mediahub_voice_core.piper_tts import PiperModel, PcmAudio

class Tests(unittest.TestCase):
    def setUp(self):
        self.a=m.PiperLifecycle('.',None)
        self.high=PiperModel('jarvis-high',str(Path('/models/high').resolve()),'a'*64,'b'*64,True)
        self.medium=PiperModel('jarvis-medium',str(Path('/models/medium').resolve()),'a'*64,'b'*64,True)
        for target,kw in [('model_folder',dict(side_effect=lambda b,v:Path(self.high.folder if v=='jarvis-high' else self.medium.folder))),('IsolatedPiper',{}),('ResidentPiperCuda',{})]:
            p=patch.object(m,target,**kw); setattr(self,target,p.start()); self.addCleanup(p.stop)
        p=patch.object(PiperModel,'verify'); p.start(); self.addCleanup(p.stop)
        self.gpu=self.ResidentPiperCuda.return_value
        self.gpu.cleanup_required=False
        self.gpu.ready.return_value=True
        self.gpu.provider.return_value.call.return_value=PcmAudio(22050,b'\0\0')
        self.cpu=self.IsolatedPiper.return_value
        self.cpu.synthesize.return_value=PcmAudio(22050,b'\0\0')
        @contextmanager
        def admission(): yield True
        self.gpu.admission.side_effect=admission
    def config(self, spec=None, **kw):
        self.a.configure(spec or self.high, **kw)
    def cuda(self, **kw): self.config(device_id='gpu',budget_mib=768,warm_mib=128,**kw)
    def test_configured_settings_survive_sleep(self):
        cfg=m.TtsSettings(speed=.9,volume=.9,noise_factor=.5,rhythm_factor=.5)
        self.config(backend='cpu',tts_settings=cfg); self.a.synthesize('Hallo')
        self.cpu.synthesize.assert_called_with('Hallo',cfg)
        self.a.sleep(); self.a.wake(); self.a.synthesize('Hallo')
        self.cpu.synthesize.assert_called_with('Hallo',cfg)
    def test_cuda_settings_and_override(self):
        cfg=m.TtsSettings(noise_factor=.5,rhythm_factor=.5)
        self.cuda(tts_settings=cfg); self.a.synthesize('Hallo')
        self.gpu.provider.return_value.call.assert_called_with('Hallo',cfg)
        override=m.TtsSettings(noise_factor=0)
        self.a.synthesize('Hallo',override)
        self.gpu.provider.return_value.call.assert_called_with('Hallo',override)
    def test_invalid_settings_preserve_old(self):
        self.config(backend='cpu'); self.a.synthesize('Hallo')
        with self.assertRaises(m.PiperError): self.config(tts_settings=m.TtsSettings('jarvis-medium'))
        self.cpu.close.assert_not_called(); self.assertEqual(self.a.backend,'cpu')
    def test_default_unconfigured(self):
        with self.assertRaises(m.PiperError): self.a.synthesize('Hallo')
    def test_cpu_reuse(self):
        self.config(backend='cpu'); self.a.synthesize('Hallo'); self.a.synthesize('Hallo'); self.assertEqual(self.IsolatedPiper.call_count,1)
    def test_voice_switch(self):
        self.config(backend='cpu'); self.a.synthesize('Hallo'); self.config(self.medium,backend='cpu'); self.cpu.close.assert_called_once(); self.a.synthesize('Hallo'); self.assertEqual(self.IsolatedPiper.call_args.args[1],self.medium)
    def test_cuda_to_cpu(self):
        self.cuda(); self.a.synthesize('Hallo'); self.config(backend='cpu'); self.gpu.close.assert_called_once(); self.a.synthesize('Hallo'); self.cpu.synthesize.assert_called_once()
    def test_device_switch(self):
        self.cuda(); self.config(device_id='other',budget_mib=768,warm_mib=128); self.gpu.close.assert_called_once(); self.assertEqual(self.ResidentPiperCuda.call_args.kwargs['device_id'],'other')
    def test_sleep_wake(self):
        self.cuda(); self.a.sleep(); self.gpu.unload.assert_called_once(); self.gpu.provider.assert_not_called(); self.a.wake(); self.a.synthesize('Hallo'); self.gpu.provider.assert_called_once()
    def test_close(self):
        self.cuda(); self.a.close(); self.a.close(); self.gpu.close.assert_called_once(); self.a.wake(); self.assertEqual(self.a.state,'closed')
    def test_failed_switch(self):
        self.cuda(); self.gpu.close.side_effect=OSError('failed');
        with self.assertRaises(OSError): self.config(self.medium,backend='cpu')
        self.assertIs(self.a.cuda,self.gpu); self.assertIs(self.a.spec,self.high)
        with self.assertRaises(m.PiperError): self.a.synthesize('Hallo')
    def test_failed_sleep(self):
        self.cuda(); self.gpu.unload.side_effect=OSError('failed')
        with self.assertRaises(OSError): self.a.sleep()
        self.a.wake()
        with self.assertRaises(m.PiperError): self.a.synthesize('Hallo')
    def test_fallback(self):
        self.cuda(); self.gpu.ready.return_value=False; self.a.synthesize('Hallo'); self.cpu.synthesize.assert_called_once()
    def test_quarantine_no_fallback(self):
        self.cuda(); self.gpu.ready.return_value=False; self.gpu.cleanup_required=True
        with self.assertRaises(m.PiperError): self.a.synthesize('Hallo')
        self.IsolatedPiper.assert_not_called()
    def test_no_fallback_after_inference_failure(self):
        self.cuda(); self.gpu.provider.return_value.call.side_effect=RuntimeError('failed')
        with self.assertRaises(RuntimeError): self.a.synthesize('Hallo')
        self.IsolatedPiper.assert_not_called()

    def test_backend_evidence(self):
        self.cuda(); self.assertIsNone(self.a.last_backend)
        self.a.synthesize('Hallo'); self.assertEqual(self.a.last_backend,'cuda')
        self.gpu.ready.return_value=False; self.a.synthesize('Hallo'); self.assertEqual(self.a.last_backend,'cpu')
        self.a.sleep(); self.assertIsNone(self.a.last_backend)
    def test_failed_synthesis_not_reported_as_success(self):
        self.cuda(); self.a.synthesize('Hallo')
        self.gpu.provider.return_value.call.side_effect=RuntimeError('test')
        with self.assertRaises(RuntimeError): self.a.synthesize('Hallo')
        self.assertIsNone(self.a.last_backend)

if __name__=='__main__': unittest.main()
