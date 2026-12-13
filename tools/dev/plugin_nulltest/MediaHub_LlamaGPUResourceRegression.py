"""DEV GPU coordination tests. No real GPU, server, download or tool execution.
Usage: python -B MediaHub_LlamaGPUResourceRegression.py NODE_ROOT INTERAKTIONS_ROOT
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import unittest
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

if len(sys.argv) != 3:
    raise SystemExit('Pass Node repository and Interaktions-KI plugin paths')
NODE, KI = (Path(arg).resolve() for arg in sys.argv[1:])
sys.path[:0] = [str(KI), str(NODE)]
from windows_compute_node.hardware.resource_manager import ResourceManager, ResourceUnavailable
import auto_server as server
import plugin as worker
import server_control

U = 'GPU-11111111-1111-1111-1111-111111111111'
V = 'GPU-22222222-2222-2222-2222-222222222222'
EP = 'http://127.0.0.1:8767'
OWNER = server._GPU_OWNER


class FakeProcess:
    pid = 1234

    def __init__(self):
        self.exited = False

    def poll(self):
        return 0 if self.exited else None


class Response:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, limit):
        return json.dumps({'choices': [{'message': {'content': 'Testantwort'},
                                       'finish_reason': 'stop'}]}).encode()


class Coordination(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.model = self.root / 'model.gguf'
        self.model.write_bytes(b'GGUF')
        self.free = {U: 6000, V: 6000}
        self.manager = ResourceManager(lambda: dict(self.free))
        self.proc = None
        self.launches = []
        self.stops = 0
        self.external = False
        self.stop_fails = False
        self.start_fails = False
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        for name in ('_owned_process', '_owned_mode', '_owned_log', '_owned_port', '_owned_gpu_uuid', '_managed_manager', '_quarantine_lease'):
            self.stack.enter_context(patch.object(server, name, None))
        self.stack.enter_context(patch.object(server, '_managed_poisoned', False))
        self.stack.enter_context(patch.object(server, 'cuda_launch_environment', return_value=(U, {'CUDA_VISIBLE_DEVICES': U})))
        self.stack.enter_context(patch.object(server, 'configured_mode', return_value='cuda'))
        self.stack.enter_context(patch.object(worker, 'configured_mode', return_value='cuda'))
        self.stack.enter_context(patch.object(worker, '_endpoint', return_value=EP))
        self.stack.enter_context(patch.object(worker, 'backend_evidence', return_value={}))
        self.stack.enter_context(patch.object(server, '_paths', return_value=(self.root / 'llama-server.exe', self.model)))
        self.stack.enter_context(patch.object(server, 'plan_launch', return_value={'command': ['llama-server.exe']}))
        self.stack.enter_context(patch.object(server, 'server_health', side_effect=lambda port: {'reachable': self.external or bool(self.proc and self.proc.poll() is None)}))
        self.stack.enter_context(patch.object(server, 'launch_foreground', side_effect=self.launch))
        self.stack.enter_context(patch.object(server, 'stop_process', side_effect=self.stop))
        self.addCleanup(self.finish)

    def finish(self):
        self.stop_fails = False
        server.stop_owned()

    def launch(self, plan, **kwargs):
        self.launches.append((list(plan['command']), kwargs, self.manager.reservations()))
        self.proc = FakeProcess()
        self.free[U] -= 2000
        if self.start_fails:
            raise server_control.LaunchCleanupError(self.proc)
        return {'process': self.proc}

    def stop(self, proc):
        if self.stop_fails:
            raise OSError('simulated stop failure')
        if not proc.exited:
            self.free[U] += 2000
            self.stops += 1
            proc.exited = True

    def call(self, *, transport=None, context=None):
        handler = worker.create_handler({'resource_manager': self.manager, **(context or {})})
        with patch.object(worker.urllib.request, 'urlopen', side_effect=transport or (lambda *a, **k: Response())):
            return handler({'payload': {'prompt': 'Hallo'}})

    def session(self):
        return server.ManagedCudaSession(self.manager, self.root)

    def test_cold_and_warm(self):
        cold = []
        self.call(transport=lambda *a, **k: cold.extend(self.manager.reservations()) or Response())
        self.assertEqual(len(self.launches), 1)
        command, kwargs, leases = self.launches[0]
        self.assertEqual(leases[0].mib, 1537)
        self.assertEqual(cold[0].mib, 1537)
        self.assertEqual(kwargs['environment']['CUDA_VISIBLE_DEVICES'], U)
        self.assertEqual(command[command.index('--ctx-size') + 1], '16384')
        self.assertEqual(command[command.index('--parallel') + 1], '1')
        self.assertFalse(self.manager.reservations())
        warm = []
        self.call(transport=lambda *a, **k: warm.extend(self.manager.reservations()) or Response())
        self.assertEqual(warm[0].mib, 1024)
        self.assertEqual(len(self.launches), 1)
        self.assertFalse(self.manager.reservations())

    def test_cold_denied_before_launch(self):
        self.free[U] = 1000
        with self.assertRaises(worker.OfflineLLMError):
            self.call()
        self.assertFalse(self.launches)
        self.assertFalse(self.manager.reservations())

    def test_warm_denied_preserves_model(self):
        self.call()
        self.free[U] = 1100
        with self.assertRaises(worker.OfflineLLMError):
            self.call()
        self.assertEqual(self.stops, 0)
        self.assertFalse(self.manager.reservations())

    def test_active_protected_then_idle_evicted(self):
        self.call()
        def transport(*a, **k):
            with self.assertRaises(ResourceUnavailable):
                self.manager.acquire('whisper', U, 4500)
            self.assertEqual(self.stops, 0)
            return Response()
        self.call(transport=transport)
        with self.manager.reserve('whisper', U, 4500):
            self.assertEqual(self.stops, 1)
            self.assertEqual(self.free[U], 6000)
        self.call()
        self.assertEqual(len(self.launches), 2)

    def test_other_gpu_and_sufficient_memory(self):
        self.call()
        with self.manager.reserve('whisper', V, 5000):
            self.assertEqual(self.stops, 0)
        with self.manager.reserve('whisper', U, 3000):
            self.assertEqual(self.stops, 0)

    def test_cold_load_evicts_idle_whisper(self):
        self.free[U] = 1200
        called = []
        def unload():
            called.append(True)
            self.free[U] = 6000
            return True
        with self.manager.model_use('whisper'):
            self.manager.register_model('whisper', U, unload)
        self.call()
        self.assertEqual(called, [True])

    def test_parallel_chat_denied(self):
        with self.session() as first:
            first.ensure(EP)
            result = []
            def other():
                try:
                    self.call()
                except worker.OfflineLLMError as exc:
                    result.append(str(exc))
            thread = threading.Thread(target=other)
            thread.start(); thread.join(2)
            self.assertFalse(thread.is_alive())
            self.assertIn('MEDIAHUB_GPU_BUSY', result[0])
            self.assertEqual(self.stops, 0)
        self.assertFalse(self.manager.reservations())

    def test_repeat_round_same_lease(self):
        with self.session() as session:
            session.ensure(EP)
            before = self.manager.reservations()
            session.ensure(EP)
            self.assertEqual(before, self.manager.reservations())
            self.assertEqual(len(self.launches), 1)

    def test_transport_timeout_stops_owned_process(self):
        def timeout(*a, **k):
            raise TimeoutError('simulated timeout')
        with self.assertRaises(worker.ModelTimeoutError):
            self.call(transport=timeout)
        self.assertEqual(self.stops, 1)
        self.assertFalse(self.manager.reservations())
        self.call()
        self.assertEqual(len(self.launches), 2)

    def test_failed_stop_keeps_lease_until_maintenance(self):
        self.stop_fails = True
        def timeout(*a, **k):
            raise TimeoutError('simulated timeout')
        with self.assertRaises(OSError):
            self.call(transport=timeout)
        self.assertTrue(server._managed_poisoned)
        self.assertEqual(len(self.manager.reservations()), 1)
        with self.assertRaises(worker.OfflineLLMError):
            self.call()
        self.stop_fails = False
        server.stop_owned()
        self.assertFalse(self.manager.reservations())
        self.assertFalse(server._managed_poisoned)
        self.call()

    def test_startup_cleanup_failure_keeps_lease(self):
        self.start_fails = True
        with self.assertRaises(worker.OfflineLLMError):
            self.call()
        self.assertTrue(server._managed_poisoned)
        self.assertEqual(len(self.manager.reservations()), 1)
        server.stop_owned()
        self.assertFalse(self.manager.reservations())
        self.assertEqual(self.stops, 1)

    def test_legacy_and_external_not_killed(self):
        self.external = True
        with self.assertRaises(worker.OfflineLLMError):
            self.call()
        self.assertFalse(self.launches)
        self.assertFalse(self.manager.reservations())
        self.assertEqual(self.stops, 0)
        with patch.object(worker, 'configured_mode', return_value=None), patch.object(server, 'configured_mode', return_value=None):
            self.assertEqual(self.call()['text'], 'Testantwort')
        self.assertEqual(self.stops, 0)

    def test_sleep_shutdown_and_profile_change(self):
        self.call()
        with patch.object(worker, 'configured_mode', return_value='cpu'), patch.object(server, 'configured_mode', return_value='cpu'):
            with self.assertRaises(worker.OfflineLLMError):
                self.call()
        plugin = worker.MediaHubInteraktionsKIPlugin()
        plugin.sleep()
        self.assertEqual(self.stops, 1)
        self.call()
        plugin.shutdown()
        self.assertEqual(self.stops, 2)
        self.assertFalse(self.manager.reservations())


class DevicePolicy(unittest.TestCase):
    def resolve(self, devices, env):
        with patch.dict(os.environ, env, clear=True), patch.object(server.shutil, 'which', return_value='nvidia-smi'), patch.object(server.subprocess, 'run', return_value=SimpleNamespace(stdout='\n'.join(devices))):
            return server.cuda_launch_environment()

    def test_one_gpu_and_explicit_choice(self):
        self.assertEqual(self.resolve([U], {})[0], U)
        self.assertEqual(self.resolve([U, V], {'MEDIAHUB_LLAMA_GPU_UUID': V})[1]['CUDA_VISIBLE_DEVICES'], V)

    def test_ambiguous_or_restricted_rejected(self):
        for devices, env in [([U, V], {}), ([U], {'CUDA_VISIBLE_DEVICES': '0'}), ([U, V], {'CUDA_VISIBLE_DEVICES': U, 'MEDIAHUB_LLAMA_GPU_UUID': V}), ([], {}), ([U, U], {}), (['invalid'], {})]:
            with self.subTest(devices=devices, env=env), self.assertRaises(RuntimeError):
                self.resolve(devices, env)
        self.assertEqual(self.resolve([U, V], {'CUDA_VISIBLE_DEVICES': U})[0], U)

    def test_budget_file_size(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'model.gguf'
            path.write_bytes(b'x' * (1048576 + 1))
            self.assertEqual(server.cuda_budget_mib(path, warm=False), 1538)
            self.assertEqual(server.cuda_budget_mib(path, warm=True), 1024)

    def test_launch_environment_forwarded(self):
        from unittest.mock import Mock
        proc = Mock(pid=1234)
        proc.poll.return_value = None
        popen = Mock(return_value=proc)
        env = {'CUDA_VISIBLE_DEVICES': U}
        result = server_control.launch_foreground({'requires_manual_confirmation': True, 'command': ['llama-server.exe', '--port', '8767']}, confirmed=True, popen=popen, environment=env, health=lambda p: {'reachable': bool(popen.called)})
        self.assertIs(result['process'], proc)
        self.assertEqual(popen.call_args.kwargs['env'], env)

    def test_launch_cleanup_error_carries_process(self):
        from unittest.mock import Mock
        proc = Mock(pid=1234)
        proc.poll.return_value = None
        with patch.object(server_control, 'stop_process', side_effect=OSError('stop failed')):
            with self.assertRaises(server_control.LaunchCleanupError) as cm:
                server_control.launch_foreground({'requires_manual_confirmation': True, 'command': ['llama-server.exe', '--port', '8767']}, confirmed=True, popen=Mock(return_value=proc), startup_seconds=0, health=lambda p: {'reachable': False})
        self.assertIs(cm.exception.process, proc)


if __name__ == '__main__':
    unittest.main(argv=[sys.argv[0]], verbosity=2)
