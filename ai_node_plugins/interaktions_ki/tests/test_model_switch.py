import json
import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
from model_switch import activate_pending, ModelRollbackError
from node_install_adapter import MODEL_FILES, LEGACY_MODEL

class SwitchTests(unittest.TestCase):
    def test_success_and_failure(self):
        for success, recovery in ((True, True), (False, True), (False, False)):
            with self.subTest(success=success), tempfile.TemporaryDirectory() as tmp:
                base = Path(tmp) / 'plugin_runtimes/interaktions_ki'
                base.mkdir(parents=True)
                new = 'qwen3_8b_q4_k_m'
                def config(mid):
                    return dict(schema=1, approved=True, profile='cpu', model_id=mid, model_file=MODEL_FILES[mid])
                for mid in (LEGACY_MODEL, new):
                    path = base / 'models' / mid / MODEL_FILES[mid]
                    path.parent.mkdir(parents=True)
                    path.write_bytes(b'GGUF')
                active = base / 'launch_config.json'
                active.write_text(json.dumps(config(LEGACY_MODEL)))
                pending = base / 'pending_model.json'
                pending.write_text(json.dumps(config(new)))
                calls = []
                def verify(candidate):
                    self.assertEqual(json.loads(active.read_text()), candidate)
                    calls.append(candidate["model_id"])
                    return recovery if candidate["model_id"] == LEGACY_MODEL else success
                kwargs = dict(stop=lambda: None, verify=verify, maintenance=nullcontext())
                if success:
                    self.assertTrue(activate_pending(tmp, **kwargs)['model_load_verified'])
                else:
                    with self.assertRaises(RuntimeError if recovery else ModelRollbackError):
                        activate_pending(tmp, **kwargs)
                self.assertEqual(calls, [new] if success else [new, LEGACY_MODEL])
                self.assertEqual(json.loads(active.read_text())['model_id'], new if success else LEGACY_MODEL)
                self.assertEqual(pending.exists(), not success)
                self.assertTrue((base / 'models' / LEGACY_MODEL / MODEL_FILES[LEGACY_MODEL]).exists())
