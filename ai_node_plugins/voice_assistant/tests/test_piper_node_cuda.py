import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock

if __name__ == '__main__':
    sys.path.insert(0, str(Path(sys.argv.pop(1)).resolve()))
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from windows_compute_node.hardware.resource_manager import ResourceManager
from mediahub_voice_core import piper_node_cuda as c
from mediahub_voice_core.piper_tts import PiperError
from mediahub_voice_core.wake_runtime import runtime_paths

GPU = 'GPU-11111111-1111-1111-1111-111111111111'

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.manager = ResourceManager(lambda: {GPU: 4096})
        self.adapter = c.NodePiperCuda(self.base, None, self.manager, device_id=GPU,budget_mib=768)
    def provision(self):
        managed, python = c.cuda_python(self.base)
        managed.parent.mkdir(parents=True); managed.touch()
        python.parent.mkdir(parents=True); python.touch()
        (python.parent.parent/'pyvenv.cfg').write_text(f'home = {managed.parent}\ninclude-system-site-packages = false\n')
    def test_isolated_layout(self):
        self.assertFalse(c.cuda_layout(self.base)); self.provision()
        self.assertTrue(c.cuda_layout(self.base))
        self.assertNotEqual(c.cuda_python(self.base)[1], runtime_paths(self.base)[1])
    def test_mask(self):
        self.provision()
        with patch.dict(os.environ, {'CUDA_VISIBLE_DEVICES':'-1'}): self.assertFalse(self.adapter.ready())
        with patch.dict(os.environ, {'CUDA_VISIBLE_DEVICES':GPU}): self.assertTrue(self.adapter.ready())
    def test_no_direct_invoke(self):
        with self.assertRaisesRegex(PiperError,'admission_required'): self.adapter._invoke('Hallo',None)
    def test_admitted_session(self):
        fake = Mock(); fake.synthesize.return_value = 'audio'
        with patch.object(c,'IsolatedPiper',return_value=fake):
            with self.adapter.admission() as granted:
                self.assertTrue(granted); self.assertEqual(self.adapter._invoke('Hallo',None),'audio')
        fake.close.assert_called_once()
    def test_error_cleanup(self):
        fake=Mock(); fake.synthesize.side_effect=RuntimeError('test')
        with patch.object(c,'IsolatedPiper',return_value=fake), self.assertRaises(RuntimeError):
            with self.adapter.admission(): self.adapter._invoke('Hallo',None)
        fake.close.assert_called_once()
        with self.adapter.admission() as granted: self.assertTrue(granted)
    def test_denial(self):
        with self.manager.reserve('other',GPU,3500):
            with self.adapter.admission() as granted: self.assertFalse(granted)
    def test_process_mask(self):
        self.provision()
        class Child:
            def __init__(self, command, *, environment):
                self.command=command; self.environment=environment; self._process=Mock(); self._process.poll.return_value=0
        with patch.dict(os.environ, {'CUDA_VISIBLE_DEVICES':GPU}), patch.object(c,'_Process',Child):
            child=self.adapter._start(['audio.pcm'])
        self.assertEqual(child.environment['CUDA_VISIBLE_DEVICES'],GPU)
        self.assertIn('venv_cuda',child.command[0]); self.assertTrue(self.adapter.stopped())

if __name__ == '__main__': unittest.main()
