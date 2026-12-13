import sys
from pathlib import Path
import unittest
from unittest.mock import patch
from types import SimpleNamespace
sys.path.insert(0, str(Path(__file__).resolve().parent))
import piper_practice as p


class PracticeTests(unittest.TestCase):
    def test_explicit_backends(self):
        self.assertEqual(p.expected_provider('cuda'), 'CUDAExecutionProvider')
        with self.assertRaises(ValueError):
            p.expected_provider('auto')

    def test_cpu_provider(self):
        p.provider_check(['CPUExecutionProvider'], 'cpu')
        with self.assertRaises(p.PiperError):
            p.provider_check(['CPUExecutionProvider', 'CUDAExecutionProvider'], 'cpu')

    def test_gpu_fallback(self):
        with self.assertRaises(p.PiperError):
            p.provider_check(['CPUExecutionProvider'], 'cuda')
        p.provider_check(['CUDAExecutionProvider','CPUExecutionProvider'], 'cuda')

    def test_actual_execution_evidence(self):
        event = lambda provider: {'cat':'Node','args':{'provider':provider}}
        self.assertEqual(p.profile_counts([event('CUDAExecutionProvider'), event('CPUExecutionProvider')], 'cuda'),
                         {'CUDAExecutionProvider':1, 'CPUExecutionProvider':1})
        with self.assertRaises(p.PiperError):
            p.profile_counts([event('CPUExecutionProvider')], 'cuda')
        with self.assertRaises(p.PiperError):
            p.profile_counts([{'cat':'Session','args':{'provider':'CUDAExecutionProvider'}}], 'cuda')

    def test_cpu_evidence(self):
        with self.assertRaises(p.PiperError):
            p.profile_counts([{'cat':'Node','args':{'provider':'CUDAExecutionProvider'}}], 'cpu')

    def test_metrics(self):
        m = p.metrics(.5, 1, 4, 8)
        self.assertEqual(m['real_time_factor'], .125)
        self.assertEqual(m['cpu_percent_one_core'], 200)
        self.assertEqual(m['cpu_percent_machine'], 25)
        with self.assertRaises(ValueError):
            p.metrics(0, 0, 1, 8)

    def test_gpu_memory(self):
        with patch.object(p.subprocess, 'run', return_value=SimpleNamespace(stdout='1200, 6800, 8192\n')):
            self.assertEqual(p.gpu_memory('GPU-abc')['used_mib'], 1200)
        with patch.object(p.subprocess, 'run', return_value=SimpleNamespace(stdout='N/A, 6800, 8192')):
            self.assertIsNone(p.gpu_memory('GPU-abc'))
        self.assertIsNone(p.gpu_memory(None))

    def test_no_dll_changes_for_cpu(self):
        before = p.os.environ.get('PATH')
        with p.dll_paths('cpu'):
            self.assertEqual(p.os.environ.get('PATH'), before)
        self.assertEqual(p.os.environ.get('PATH'), before)


if __name__ == '__main__':
    unittest.main()
