"""Cross-repository DEV integration; isolated test runtime, no GPU or downloads.
Usage: python -B MediaHub_SpeechNodeIntegration.py NODE_ROOT SPEECH_ROOT
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

if len(sys.argv) != 3:
    raise SystemExit('Pass Node repository and Speech plugin paths')
NODE, SPEECH = (Path(arg).resolve() for arg in sys.argv[1:])
sys.path.insert(0, str(NODE))
from windows_compute_node.service import api_server
from windows_compute_node.service.node_lifecycle import LifecycleUnavailable
from windows_compute_node.plugins.installer import PluginInstallError
from windows_compute_node.runtime_support import python_runtime

U = 'GPU-11111111-1111-1111-1111-111111111111'
V = 'GPU-22222222-2222-2222-2222-222222222222'
PID = 'mediahub.speech_to_text'
CAPS = {'accelerators': [
    {'id': uid, 'uuid': uid, 'name': name, 'kind': 'discrete_gpu',
     'backend_family': ['cuda'], 'available': True}
    for uid, name in [(U, 'Simulated GPU A'), (V, 'Simulated GPU B')]
]}


class SimulatedStream:
    def __init__(self, case, execution):
        self.case = case
        self.execution = dict(execution)
        self.dead = False
        self.resident = False
        self.device = execution.get('cuda_gpu_uuid')
        self._process = SimpleNamespace(poll=lambda: 0 if self.dead else None)
        case.streams.append(self)

    def transcribe(self, input_path, options, timeout):
        if self.dead:
            raise AssertionError('Use after stream close')
        c = self.case
        c.observed.append(tuple((r.device_id, r.mib) for r in c.api.resource_manager.reservations()))
        if self.device and not self.resident:
            c.free[self.device] -= 3000
            self.resident = True
        if c.block_speech:
            c.entered.set()
            if not c.release.wait(5):
                raise RuntimeError('Test synchronization timeout')
        if c.fail_speech:
            raise RuntimeError('Simulated inference failure')
        return {'engine': 'faster_whisper', 'text': 'Jarvis integration'}

    def close(self):
        if self.dead:
            return
        self.dead = True
        if self.resident:
            self.case.free[self.device] += 3000
            self.resident = False


class SpeechNodeIntegration(unittest.TestCase):
    def start_patch(self, patcher):
        value = patcher.start()
        self.addCleanup(patcher.stop)
        return value

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='mediahub_stt_integration_')
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        plugin = root / 'plugins' / PID
        plugin.mkdir(parents=True)
        for path in SPEECH.iterdir():
            if path.is_file() and (path.suffix == '.py' or path.name == 'plugin.json'):
                shutil.copyfile(path, plugin / path.name)
        # Only the manifest of the dependency is needed for loader checks.
        # Its executable is a test-only provider, not an installed runtime.
        dep = root / 'plugins' / 'mediahub.python_runtime'
        dep.mkdir()
        (dep / 'plugin.json').write_text(json.dumps({
            'id': 'mediahub.python_runtime', 'version': '0.1.3', 'type': 'provider',
            'entrypoint': 'probe', 'name': 'Test-only Python dependency',
        }), encoding='utf-8')
        (dep / 'probe.py').write_text('def register(context):\n    pass\n', encoding='utf-8')
        self.start_patch(patch.dict('os.environ', {'MEDIAHUB_COMPUTE_RUNTIME': str(root)}))
        self.start_patch(patch.object(python_runtime, 'inspect_managed_python', return_value={'ready': True}))
        self.free = {U: 8000, V: 8000}
        self.streams, self.observed = [], []
        self.fail_speech = self.block_speech = False
        self.entered, self.release = threading.Event(), threading.Event()
        self.start_patch(patch.object(api_server, 'nvidia_free_memory', side_effect=lambda: dict(self.free)))
        self.start_patch(patch.object(api_server, 'get_capabilities', return_value=CAPS))
        self.start_patch(patch.object(api_server, 'InteraktionsKIWebService'))
        self.api = api_server.ComputeNodeAPI(root)
        self.addCleanup(self.shutdown)
        self.bind_speech()

    def shutdown(self):
        self.release.set()
        errors = self.api.shutdown_plugins()
        self.assertEqual(errors, {})
        self.assert_clean()

    def bind_speech(self, real_child=False):
        loaded = [r for r in self.api.plugin_load_results if r.get('plugin_id') == PID]
        self.assertEqual(len(loaded), 1)
        self.assertTrue(loaded[0]['loaded'], repr(loaded))
        self.assertIs(self.api.plugin_loader.resource_manager, self.api.resource_manager)
        instance = self.api.plugin_loader.instances[PID]
        g = instance._handler.__globals__
        # Hardware/runtime boundary only. Keep real backend choice, loader,
        # handler, stream manager, dispatcher, resource and lifecycle logic.
        self.start_patch(patch.dict(g, {'inspect_runtime': lambda: {'ready': True},
                                       'inspect_cuda_runtime': lambda: {'ready': True},
                                       'venv_python': lambda: Path(sys.executable)}))
        self.start_patch(patch.object(g['_runtime_bridge'], 'resolve_cuda_uuid', side_effect=lambda a: a['uuid']))
        if not real_child:
            self.start_patch(patch.object(g['_runtime_bridge'], 'SpeechStream',
                side_effect=lambda py, runner, execution: SimulatedStream(self, execution)))
        return instance

    def assert_clean(self):
        self.assertFalse(self.api.resource_manager.reservations())
        self.assertFalse(self.api.resource_manager._models)
        self.assertEqual(self.api.activity.status()['active_jobs'], 0)
        self.assertEqual(self.free, {U: 8000, V: 8000})

    def speech_job(self, mode='gpu', device=U, **opts):
        execution = {'mode': mode, 'cpu_threads': 2}
        if mode == 'gpu':
            execution['accelerator'] = device
        options = {'model': 'medium', 'reuse_model': True, **opts}
        return self.api.jobs.create(job_type='speech_to_text', execution=execution,
            payload={'input': str(self.api.runtime_dir / 'fake.wav'), 'options': options})['job_id']

    def execute_speech(self, **kwargs):
        return self.api.dispatcher.execute(self.speech_job(**kwargs))

    def completed(self, result):
        self.assertEqual(result['status'], 'completed', repr(result))
        return result['result']['output']

    def competitor(self, mib, device=U, handler=None):
        self.api.workers.register(worker_id='simulated.other.worker', name='Test competitor',
            job_types=['test_competitor'], handler=handler or (lambda req: 'ok'),
            metadata={'gpu_reservation': {'device_id': device, 'mib': mib}})
        return self.api.dispatcher.execute(self.api.jobs.create(job_type='test_competitor')['job_id'])

    def test_idle_whisper_evicted_by_dispatched_competitor(self):
        self.completed(self.execute_speech())
        first = self.streams[0]
        def other(req):
            self.assertTrue(first.dead)
            self.assertEqual(self.free[U], 8000)
            self.assertEqual([(r.device_id, r.mib) for r in self.api.resource_manager.reservations()], [(U, 6000)])
            return 'ok'
        self.completed(self.competitor(6000, handler=other))
        self.assertFalse(self.api.resource_manager._models)
        self.completed(self.execute_speech())
        self.assertEqual(len(self.streams), 2)
        self.assertEqual(self.observed[-1], ((U, 4096),))

    def test_sufficient_memory_and_other_gpu_keep_model(self):
        self.completed(self.execute_speech())
        self.completed(self.competitor(2000))
        self.completed(self.competitor(7000, V))
        self.completed(self.execute_speech())
        self.assertEqual(len(self.streams), 1)
        self.assertFalse(self.streams[0].dead)
        self.assertEqual(self.observed, [((U, 4096),), ((U, 1024),)])
        self.assertFalse(self.api.resource_manager.reservations())

    def test_active_whisper_denies_competitor_and_maintenance(self):
        self.completed(self.execute_speech())
        self.block_speech = True
        results, errors = [], []
        job = self.speech_job()
        def run():
            try:
                results.append(self.api.dispatcher.execute(job))
            except BaseException as exc:
                errors.append(exc)
        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        try:
            self.assertTrue(self.entered.wait(5))
            self.assertEqual(self.api.activity.status()['active_jobs'], 1)
            rejected = self.competitor(6000, handler=lambda _: self.fail('Competitor ran'))
            self.assertEqual(rejected['status'], 'failed')
            self.assertIn('ResourceUnavailable', rejected['error'])
            self.assertFalse(self.streams[0].dead)
            self.assertFalse(self.api.activity.sleep())
            with self.assertRaises(PluginInstallError):
                self.api.reload_plugins()
            self.completed(self.competitor(7000, V))
        finally:
            self.release.set()
            thread.join(6)
        self.assertFalse(thread.is_alive())
        self.assertFalse(errors, repr(errors))
        self.completed(results[0])
        self.assertFalse(self.api.resource_manager.reservations())
        self.assertEqual(self.api.activity.status()['active_jobs'], 0)

    def test_inference_failure_cleans_resident_and_admission(self):
        self.completed(self.execute_speech())
        self.fail_speech = True
        failed = self.execute_speech()
        self.assertEqual(failed['status'], 'failed')
        self.assertIn('Simulated inference failure', failed['error'])
        self.assert_clean()
        self.fail_speech = False
        self.completed(self.execute_speech())
        self.assertEqual(self.observed[-1], ((U, 4096),))

    def test_cpu_switch_and_second_device(self):
        self.completed(self.execute_speech())
        self.completed(self.execute_speech(device=V))
        self.assertTrue(self.streams[0].dead)
        self.assertEqual(self.free[U], 8000)
        self.assertEqual(self.observed[-1], ((V, 4096),))
        result = self.completed(self.execute_speech(mode='cpu'))
        self.assertEqual(result['execution']['backend'], 'cpu')
        self.assertTrue(self.streams[1].dead)
        self.assertEqual(self.observed[-1], ())
        self.assert_clean()
        self.completed(self.execute_speech())
        self.assertTrue(self.streams[2].dead)

    def test_sleep_wake_releases_and_reloads(self):
        self.completed(self.execute_speech())
        self.assertTrue(self.api.activity.sleep())
        self.assertTrue(self.streams[0].dead)
        self.assert_clean()
        self.assertTrue(self.api.activity.status()['sleeping'])
        self.completed(self.execute_speech())
        self.assertFalse(self.api.activity.status()['sleeping'])
        self.assertEqual(self.observed[-1], ((U, 4096),))

    def test_reload_preserves_manager_retires_old_handler(self):
        self.completed(self.execute_speech())
        old = self.api.plugin_loader.instances[PID]
        manager, dispatcher = self.api.resource_manager, self.api.dispatcher
        queued = self.speech_job()
        self.api.reload_plugins()
        self.assert_clean()
        self.assertIs(manager, self.api.resource_manager)
        self.assertIs(dispatcher, self.api.dispatcher)
        new = self.bind_speech()
        self.assertIsNot(old, new)
        with self.assertRaisesRegex(RuntimeError, 'shut down or sleeping'):
            old._handler({'execution': {'mode': 'cpu'}, 'payload': {'input': 'fake.wav'}})
        self.completed(dispatcher.execute(queued))
        self.assertTrue(self.streams[0].dead)
        self.assertEqual(self.observed[-1], ((U, 4096),))

    def test_shutdown_releases_and_rejects_queued_work(self):
        self.completed(self.execute_speech())
        queued = self.speech_job()
        self.assertEqual(self.api.shutdown_plugins(), {})
        self.assert_clean()
        self.assertTrue(self.streams[0].dead)
        with self.assertRaises(LifecycleUnavailable):
            self.api.dispatcher.execute(queued)
        self.assertEqual(self.api.jobs.get(queued)['status'], 'queued')

    def test_real_mock_child_via_loader_and_dispatcher(self):
        self.api.reload_plugins()
        self.bind_speech(real_child=True)
        path = self.api.runtime_dir / 'fake.wav'
        path.write_bytes(b'mock-only')
        for _ in range(2):
            result = self.completed(self.execute_speech(mode='cpu', mock=True, mock_text='Jarvis'))
            self.assertEqual(result['transcription']['text'], 'Jarvis')
        self.assertTrue(self.api.activity.sleep())
        self.assert_clean()


if __name__ == '__main__':
    unittest.main(argv=[sys.argv[0]], verbosity=2)
