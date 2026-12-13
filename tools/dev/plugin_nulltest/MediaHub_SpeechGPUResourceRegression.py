"""DEV cross-repository regression: no GPU, model downloads or installs needed.
Usage: python -B MediaHub_SpeechGPUResourceRegression.py NODE_ROOT SPEECH_ROOT
"""
from __future__ import annotations

import importlib.util
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

if len(sys.argv) != 3:
    raise SystemExit("Pass Node repository and Speech plugin paths")
node_root, speech_root = map(Path, sys.argv[1:])
sys.path.insert(0, str(node_root.resolve()))
from windows_compute_node.hardware.resource_manager import ResourceManager, ResourceUnavailable

spec = importlib.util.spec_from_file_location("speech_gpu_regression_plugin", speech_root / "plugin.py")
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)
b = p._runtime_bridge
U = "GPU-60ad526d-9a75-2945-38e1-60c314a92786"
V = "GPU-00000000-0000-0000-0000-000000000001"
EXEC = {"backend": "cuda", "cuda_gpu_uuid": U, "cpu_threads": 4}
CPU = {"backend": "cpu", "cpu_threads": 4}
OPT = {"model": "medium", "reuse_model": True}


class FakeStream:
    def __init__(self, case, execution):
        self.case = case
        self.execution = execution
        self.dead = False
        self.loaded = False
        self._process = SimpleNamespace(poll=lambda: 0 if self.dead else None)
        case.created.append(self)

    def transcribe(self, input_path, options, timeout):
        case = self.case
        case.budgets.append(tuple((r.device_id, r.mib) for r in case.manager.reservations()))
        if self.execution["backend"] == "cuda" and not options.get("mock") and not self.loaded:
            self.loaded = True
            case.free[self.execution["cuda_gpu_uuid"]] -= 3000
        if case.on_transcribe:
            case.on_transcribe()
        if case.fail_runtime:
            raise RuntimeError("simulated runtime error")
        return {"engine": "mock" if options.get("mock") else "faster_whisper", "text": "test"}

    def close(self):
        if not self.dead:
            if self.loaded:
                self.case.free[self.execution["cuda_gpu_uuid"]] += 3000
            self.dead = True


class SpeechResources(unittest.TestCase):
    def setUp(self):
        self.free = {U: 8000, V: 8000}
        self.manager = ResourceManager(lambda: dict(self.free))
        self.created, self.budgets = [], []
        self.fail_runtime = False
        self.on_transcribe = None
        self.patch = patch.object(b, "SpeechStream", side_effect=lambda a, c, e: FakeStream(self, e))
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.stream = b.ManagedSpeechStream("python", "runner", idle_seconds=60, resource_manager=self.manager)
        self.addCleanup(self.stream.close)

    def run_speech(self, options=None, execution=None):
        return self.stream.transcribe("file.wav", EXEC if execution is None else execution,
                                      OPT if options is None else options)

    def test_cold_and_warm(self):
        self.run_speech()
        self.free[U] = 1800  # enough for workspace, not a second model
        self.run_speech()
        self.assertEqual(self.budgets, [((U, 4096),), ((U, 1024),)])
        self.assertEqual(len(self.created), 1)
        self.assertFalse(self.manager.reservations())

    def test_cold_denied_before_launch(self):
        self.free[U] = 1000
        with self.assertRaises(ResourceUnavailable):
            self.run_speech()
        self.assertFalse(self.created)
        self.assertFalse(self.manager.reservations())

    def test_warm_denied_preserves_model(self):
        self.run_speech()
        self.free[U] = 1100
        with self.assertRaises(ResourceUnavailable):
            self.run_speech()
        self.assertFalse(self.created[0].dead)
        self.assertIsNotNone(self.stream._timer)
        self.assertEqual(len(self.budgets), 1)
        self.assertFalse(self.manager.reservations())

    def test_model_change_releases_before_admission(self):
        self.run_speech()
        self.free[U] = 1000
        self.run_speech({"model": "small"})
        self.assertTrue(self.created[0].dead)
        self.assertEqual(self.budgets[-1], ((U, 2560),))
        self.assertEqual(len(self.created), 2)

    def test_device_change(self):
        self.run_speech()
        self.run_speech(execution={**EXEC, "cuda_gpu_uuid": V})
        self.assertTrue(self.created[0].dead)
        self.assertEqual(self.budgets[-1], ((V, 4096),))

    def test_idle_and_reload_cold(self):
        self.run_speech()
        self.stream._expire(self.stream._generation)
        self.assertTrue(self.created[0].dead)
        self.assertFalse(self.manager._models)
        self.run_speech()
        self.assertEqual(self.budgets[-1], ((U, 4096),))

    def test_eviction_under_pressure_and_reload(self):
        self.run_speech()
        with self.manager.reserve("other", U, 6000):
            self.assertTrue(self.created[0].dead)
            self.assertFalse(self.manager._models)
        self.run_speech()
        self.assertEqual(len(self.created), 2)
        self.assertEqual(self.budgets[-1], ((U, 4096),))

    def test_active_model_protected(self):
        entered, finish = threading.Event(), threading.Event()
        errors = []
        def block():
            entered.set()
            if not finish.wait(3):
                raise RuntimeError("test timeout")
        def job():
            try:
                self.run_speech()
            except Exception as exc:
                errors.append(exc)
        self.on_transcribe = block
        thread = threading.Thread(target=job, daemon=True)
        thread.start()
        try:
            self.assertTrue(entered.wait(2))
            with self.assertRaises(ResourceUnavailable):
                with self.manager.reserve("other", U, 6000):
                    self.fail("active model was evicted")
            self.assertFalse(self.created[0].dead)
        finally:
            finish.set()
            thread.join(3)
        self.assertFalse(thread.is_alive())
        self.assertFalse(errors)
        self.assertFalse(self.manager.reservations())

    def test_error_cleanup(self):
        self.fail_runtime = True
        with self.assertRaisesRegex(RuntimeError, "simulated"):
            self.run_speech()
        self.assertTrue(self.created[0].dead)
        self.assertFalse(self.manager.reservations())
        self.assertFalse(self.manager._models)
        self.fail_runtime = False
        self.run_speech()
        self.assertEqual(self.budgets[-1], ((U, 4096),))

    def test_release_close(self):
        self.run_speech()
        self.stream.release()
        self.assertFalse(self.manager._models)
        self.run_speech()
        self.stream.close()
        self.assertFalse(self.manager._models)
        with self.assertRaisesRegex(b.SpeechRuntimeBridgeError, "closed"):
            self.run_speech()

    def test_cpu_and_mock_no_lease(self):
        self.free[U] = 0
        self.run_speech(execution=CPU)
        self.run_speech({"mock": True})
        self.assertEqual(self.budgets, [(), ()])
        self.assertFalse(self.manager._models)

    def test_cpu_switch_clears_gpu(self):
        self.run_speech()
        self.run_speech(execution=CPU)
        self.assertTrue(self.created[0].dead)
        self.assertFalse(self.manager._models)
        self.assertEqual(self.budgets[-1], ())

    def test_legacy_without_manager(self):
        with patch.object(b, "gpu_budget_mib", side_effect=AssertionError("unexpected GPU policy")):
            legacy = b.ManagedSpeechStream("python", "runner")
            try:
                legacy.transcribe("file.wav", EXEC, {"model": "custom"})
                legacy.transcribe("file.wav", EXEC, {"model": "custom"})
                self.assertEqual(len(self.created), 1)
                self.assertEqual(self.budgets, [(), ()])
            finally:
                legacy.close()

    def test_unknown_budget_does_not_evict_own_model(self):
        self.run_speech()
        with self.assertRaisesRegex(b.SpeechRuntimeBridgeError, "No GPU admission budget"):
            self.run_speech({"model": "custom"})
        self.assertFalse(self.created[0].dead)
        self.assertIsNotNone(self.stream._timer)
        self.assertFalse(self.manager.reservations())

    def test_one_shot_handler(self):
        def run(**kwargs):
            self.budgets.append(tuple((r.device_id, r.mib) for r in self.manager.reservations()))
            return {"engine": "faster_whisper", "text": "test"}
        handler = p.create_handler({"resource_manager": self.manager})
        self.addCleanup(handler.shutdown)
        selected = {"backend": "cuda", "accelerator": {"name": "RTX"}, "cpu_threads": 4}
        request = {"payload": {"input": "file.wav", "options": {"model": "small"}}}
        with patch.object(p, "choose_backend", return_value=selected), \
             patch.object(p, "inspect_runtime", return_value={"ready": True}), \
             patch.object(p, "inspect_cuda_runtime", return_value={"ready": True}), \
             patch.object(p, "venv_python", return_value=Path(sys.executable)), \
             patch.object(b, "resolve_cuda_uuid", return_value=U), \
             patch.object(p, "run_transcription", side_effect=run) as invoke:
            self.assertEqual(handler(request)["status"], "completed")
            self.assertEqual(self.budgets[-1], ((U, 2560),))
            self.free[U] = 0
            with self.assertRaises(ResourceUnavailable):
                handler(request)
            self.assertEqual(invoke.call_count, 1)
        self.assertFalse(self.manager.reservations())

    def test_persistent_handler_lifecycle(self):
        handler = p.create_handler({"resource_manager": self.manager})
        self.addCleanup(handler.shutdown)
        selected = {"backend": "cuda", "accelerator": {"name": "RTX"}, "cpu_threads": 4}
        request = {"payload": {"input": "file.wav", "options": OPT}}
        with patch.object(p, "choose_backend", return_value=selected), \
             patch.object(p, "inspect_runtime", return_value={"ready": True}), \
             patch.object(p, "inspect_cuda_runtime", return_value={"ready": True}), \
             patch.object(p, "venv_python", return_value=Path(sys.executable)), \
             patch.object(b, "resolve_cuda_uuid", return_value=U):
            handler(request)
            handler(request)
            self.assertEqual(self.budgets, [((U, 4096),), ((U, 1024),)])
            handler.sleep()
            self.assertTrue(self.created[0].dead)
            self.assertFalse(self.manager._models)
            with self.assertRaisesRegex(RuntimeError, "sleeping"):
                handler(request)
            handler.wake()
            handler(request)
            self.assertEqual(self.budgets[-1], ((U, 4096),))
            handler.shutdown()
            self.assertTrue(self.created[-1].dead)
            self.assertFalse(self.manager._models)
        self.assertFalse(self.manager.reservations())

    def test_stale_idle_timer_cannot_release_new_job(self):
        self.run_speech()
        old = self.stream._generation
        self.run_speech()
        self.stream._expire(old)
        self.assertFalse(self.created[0].dead)
        self.assertTrue(self.manager._models)

    def test_one_shot_exception_releases_lease(self):
        with self.assertRaisesRegex(RuntimeError, "failed"):
            with b.gpu_reservation(self.manager, "oneshot", EXEC, OPT):
                raise RuntimeError("failed")
        self.assertFalse(self.manager.reservations())

    def test_budget_policy(self):
        self.assertEqual(b.gpu_budget_mib({"model": "medium", "gpu_memory_mib": 1}), 4096)
        self.assertEqual(b.gpu_budget_mib({"model": "medium", "compute_type": "float32"}), 8192)
        self.assertEqual(b.gpu_budget_mib({"model": "medium", "beam_size": 7}, warm=True), 1536)
        with self.assertRaises(b.SpeechRuntimeBridgeError):
            b.gpu_budget_mib({"model": "medium", "beam_size": 21})


class RealMockProcess(unittest.TestCase):
    def test_mock_cpu_child(self):
        with tempfile.TemporaryDirectory() as directory:
            audio = Path(directory) / "fake.wav"
            audio.write_bytes(b"mock-only")
            manager = ResourceManager(lambda: {})
            stream = b.ManagedSpeechStream(sys.executable, speech_root / "runtime_runner.py", resource_manager=manager)
            try:
                for _ in range(2):
                    result = stream.transcribe(audio, CPU, {"mock": True, "mock_text": "Jarvis"}, timeout=10)
                    self.assertEqual(result["text"], "Jarvis")
                self.assertFalse(manager.reservations())
            finally:
                stream.close()


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]], verbosity=2)
