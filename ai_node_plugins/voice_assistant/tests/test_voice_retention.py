"""Local idle policy regressions; no GPU or external inference."""
import sys, unittest, tempfile
from pathlib import Path
from unittest.mock import Mock, patch
root=Path(__file__).resolve().parents[2]
if __name__ == "__main__" and len(sys.argv) > 1:
    sys.path.insert(0,sys.argv.pop(1))
sys.path.insert(0,str(root/'speech_to_text'))
sys.path.insert(0,str(root/'interaktions_ki'))
import runtime_bridge as speech
import auto_server as llama
from windows_compute_node.hardware.resource_manager import ResourceManager

class SpeechTests(unittest.TestCase):
    def test_per_call_timer_and_normal_default(self):
        child=Mock(); child.transcribe.return_value={'engine':'faster_whisper'}
        with patch.object(speech,'SpeechStream',return_value=child),patch.object(speech.threading,'Timer') as timer:
            stream=speech.ManagedSpeechStream(Path('python'),Path('runner'),idle_seconds=60)
            self.addCleanup(stream.close)
            stream.transcribe('x',{'backend':'cpu'},idle_seconds=300)
            self.assertEqual(timer.call_args.args[0],300)
            generation=stream._generation
            stream.transcribe('x',{'backend':'cpu'})
            self.assertEqual(timer.call_args.args[0],60)
            stream._expire(generation); child.close.assert_not_called()
            stream._expire(stream._generation); child.close.assert_called_once()
    def test_invalid_before_launch(self):
        stream=speech.ManagedSpeechStream(Path('python'),Path('runner'))
        self.addCleanup(stream.close)
        with patch.object(speech,'SpeechStream') as child:
            for bad in (True,9,3601,'300'):
                with self.assertRaises(ValueError): stream.transcribe('x',{},idle_seconds=bad)
            child.assert_not_called()

class LlamaTests(unittest.TestCase):
    def setUp(self):
        self.manager=ResourceManager(lambda:{'gpu':10000})
        self.proc=Mock(); self.proc.poll.return_value=None
        self.timer=Mock()
        self.patches=patch.multiple(llama,_owned_process=self.proc,_owned_mode='cuda',_managed_manager=self.manager,_managed_poisoned=False,_quarantine_lease=None,_idle_generation=0,_idle_timer=None)
        self.patches.start(); self.addCleanup(self.patches.stop)
        self.addCleanup(llama._cancel_idle_locked)
        with self.manager.model_use(llama._GPU_OWNER): self.manager.register_model(llama._GPU_OWNER,'gpu',llama._evict_managed)
        self.stop=patch.object(llama,'stop_process',side_effect=lambda p:setattr(p.poll,'return_value',0)); self.mock_stop=self.stop.start(); self.addCleanup(self.stop.stop)
        self.t=patch.object(llama.threading,'Timer',return_value=self.timer); self.mock_timer=self.t.start(); self.addCleanup(self.t.stop)
    def schedule(self, seconds=300):
        session=llama.ManagedCudaSession(self.manager,None,idle_seconds=seconds); session.ready=True
        session.__exit__(None,None,None)
        return llama._idle_generation
    def test_expiry(self):
        g=self.schedule(); self.assertEqual(self.mock_timer.call_args.args[0],300)
        llama._expire_voice_idle(g,self.manager)
        self.mock_stop.assert_called_once_with(self.proc); self.assertFalse(self.manager._models); self.assertIsNone(llama._managed_manager)
    def test_stale_and_nonvoice(self):
        g=self.schedule(); newer=self.schedule(120)
        llama._expire_voice_idle(g,self.manager); self.mock_stop.assert_not_called()
        self.schedule(None); llama._expire_voice_idle(newer,self.manager); self.mock_stop.assert_not_called(); self.assertIsNone(llama._idle_timer)
    def test_eviction_before_expiry(self):
        g=self.schedule()
        self.assertTrue(llama._evict_managed()); llama._expire_voice_idle(g,self.manager); self.mock_stop.assert_called_once()
    def test_failed_stop_keeps_registration(self):
        g=self.schedule(); self.mock_stop.side_effect=RuntimeError('stop failed')
        llama._expire_voice_idle(g,self.manager)
        self.assertTrue(llama._managed_poisoned); self.assertIn(llama._GPU_OWNER,self.manager._models); self.assertIs(llama._owned_process,self.proc)
    def test_invalid(self):
        for bad in (True,9,3601,'300'):
            with self.assertRaises(ValueError): llama.ManagedCudaSession(self.manager,None,idle_seconds=bad)
    def test_sleep_cancels(self):
        g=self.schedule(); llama.stop_owned(); llama._expire_voice_idle(g,self.manager)
        self.mock_stop.assert_called_once(); self.assertFalse(self.manager._models); self.assertIsNone(llama._idle_timer)

if __name__=='__main__': unittest.main()
