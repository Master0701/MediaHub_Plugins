"""Real Node ResourceManager, simulated Piper processes and GPU telemetry."""
from pathlib import Path
import sys
import unittest
from contextlib import contextmanager

if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('Pass Node repository path')
    sys.path.insert(0, str(Path(sys.argv.pop(1)).resolve()))
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from windows_compute_node.hardware.resource_manager import ResourceManager, ResourceUnavailable
from mediahub_voice_core.node_resources import NodeCudaAdmission, GpuCleanupUnconfirmed
from mediahub_voice_core.providers import Provider, ProviderUnavailable, VoiceProviders
from mediahub_voice_core.piper_tts import PcmAudio

A = 'GPU-11111111-1111-1111-1111-111111111111'
B = 'GPU-22222222-2222-2222-2222-222222222222'


class NodeResourceTests(unittest.TestCase):
    def setUp(self):
        self.free = {A: 4096, B: 4096}
        self.manager = ResourceManager(lambda: dict(self.free))
        self.stopped = True
        self.audio = PcmAudio(22050, b'\x00\x00')
        self.calls = []
        self.admit = NodeCudaAdmission(self.manager, device_id=A, budget_mib=1024,
                                       stopped=lambda: self.stopped)
        self.p = VoiceProviders(speech=Provider(lambda: True, lambda a: 'Hallo'),
            chat=Provider(lambda: True, lambda t: 'Antwort'),
            cpu=Provider(lambda: True, self.cpu), cuda=Provider(lambda: True, self.cuda),
            cuda_admission=self.admit, playback=Provider(lambda: True, lambda a: None))

    def cpu(self, *args):
        self.calls.append('cpu')
        return self.audio

    def cuda(self, *args):
        self.calls.append('cuda')
        self.assertEqual([(r.device_id, r.mib) for r in self.manager.reservations()], [(A, 1024)])
        return self.audio

    def test_shared_lease(self):
        self.assertIs(self.p.synthesize('Hallo'), self.audio)
        self.assertEqual(self.calls, ['cuda'])
        self.assertFalse(self.manager.reservations())

    def test_competing_gpu_jobs(self):
        def cuda(*args):
            with self.assertRaises(ResourceUnavailable):
                self.manager.acquire('other-ai', A, 3000)
            with self.manager.reserve('other-ai', B, 3000):
                self.assertEqual(len(self.manager.reservations()), 2)
            return self.audio
        self.p.cuda = Provider(lambda: True, cuda)
        self.p.synthesize('Hallo')
        self.assertFalse(self.manager.reservations())

    def test_denial_falls_back(self):
        with self.manager.reserve('whisper', A, 3000):
            self.p.synthesize('Hallo')
            self.assertEqual(self.calls, ['cpu'])
            self.assertEqual(len(self.manager.reservations()), 1)

    def test_no_fallback(self):
        self.p.cpu_fallback = False
        with self.manager.reserve('llama', A, 3000):
            with self.assertRaises(ProviderUnavailable):
                self.p.synthesize('Hallo')
        self.assertFalse(self.calls)

    def test_unknown_telemetry(self):
        self.free.pop(A)
        self.p.synthesize('Hallo')
        self.assertEqual(self.calls, ['cpu'])
        self.assertFalse(self.manager.reservations())

    def test_cpu_ignores_cuda_admission(self):
        self.p.backend = 'cpu'
        self.stopped = False
        self.p.synthesize('Hallo')
        self.assertEqual(self.calls, ['cpu'])
        self.assertFalse(self.manager.reservations())

    def test_failure_after_admission_no_fallback(self):
        def fail(*args):
            raise ResourceUnavailable('runtime_failure_not_admission')
        self.p.cuda = Provider(lambda: True, fail)
        with self.assertRaisesRegex(ResourceUnavailable, 'runtime_failure_not_admission'):
            self.p.synthesize('Hallo')
        self.assertFalse(self.calls)
        self.assertFalse(self.manager.reservations())

    def test_uncertain_exit_retains_lease_and_recovery(self):
        def cuda(*args):
            self.stopped = False
            return self.audio
        self.p.cuda = Provider(lambda: True, cuda)
        with self.assertRaises(GpuCleanupUnconfirmed):
            self.p.synthesize('Hallo')
        self.assertEqual(len(self.manager.reservations()), 1)
        with self.assertRaises(GpuCleanupUnconfirmed):
            self.p.synthesize('Hallo')
        with self.assertRaises(GpuCleanupUnconfirmed):
            self.admit.recover()
        self.assertEqual(len(self.manager.reservations()), 1)
        self.stopped = True
        self.admit.recover()
        self.assertFalse(self.manager.reservations())
        self.p.cuda = Provider(lambda: True, self.cuda)
        self.p.synthesize('Hallo')
        self.assertEqual(self.calls, ['cuda'])

    def test_unconfirmed_exit_before_start(self):
        self.stopped = False
        with self.assertRaises(GpuCleanupUnconfirmed):
            self.p.synthesize('Hallo')
        self.assertFalse(self.calls)
        self.assertFalse(self.manager.reservations())

    def test_reentrant_and_recovery_while_active(self):
        with self.admit() as granted:
            self.assertIs(granted, True)
            with self.assertRaisesRegex(RuntimeError, 'busy'):
                with self.admit():
                    self.fail('nested admission')
            with self.assertRaisesRegex(RuntimeError, 'busy'):
                self.admit.recover()
        self.assertFalse(self.manager.reservations())

    def test_existing_idle_model_eviction(self):
        self.free[A] = 900
        def unload():
            self.free[A] = 4096
            return True
        with self.manager.model_use('whisper'):
            self.manager.register_model('whisper', A, unload)
        self.p.synthesize('Hallo')
        self.assertEqual(self.calls, ['cuda'])
        self.assertFalse(self.manager.reservations())
        self.assertFalse(self.manager._models)

    def test_active_model_not_evicted(self):
        self.free[A] = 900
        with self.manager.model_use('llama'):
            self.manager.register_model('llama', A, lambda: self.fail('active model evicted'))
            self.p.synthesize('Hallo')
            self.assertEqual(self.calls, ['cpu'])
            self.manager.unregister_model('llama')

    def test_configuration(self):
        for device, budget in [('GPU name',1024),(A,0),(A,True),(A,1.5)]:
            with self.assertRaises(ValueError):
                NodeCudaAdmission(self.manager, device_id=device, budget_mib=budget, stopped=lambda: True)
        with self.assertRaises(TypeError):
            NodeCudaAdmission(None, device_id=A, budget_mib=1024, stopped=lambda: True)


if __name__ == '__main__':
    unittest.main(verbosity=2)
