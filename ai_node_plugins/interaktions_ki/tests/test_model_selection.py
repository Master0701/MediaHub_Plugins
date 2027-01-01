import hashlib
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import auto_server
import node_install_adapter as adapter


class ModelSelectionTests(unittest.TestCase):
    def test_selected_model_is_installed_and_launched(self):
        for model_id, filename in adapter.MODEL_FILES.items():
            with self.subTest(model=model_id), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                packages = {}
                for key, name, data in (
                    ("runtime", "llama-server.exe", b"exe"),
                    ("model", filename, b"GGUF" + b"0" * 32),
                ):
                    archive = root / (key + ".zip")
                    with zipfile.ZipFile(archive, "w") as z:
                        z.writestr(name, data)
                    packages[key] = {"path": str(archive),
                                     "sha256": hashlib.sha256(archive.read_bytes()).hexdigest()}
                with patch.dict("os.environ", {"MEDIAHUB_COMPUTE_RUNTIME": str(root)}):
                    result = adapter.prepare_runtime({"id": "mediahub.interaktions_ki"}, ROOT,
                        approved=True, pinned_tools={"profile_selected": "cpu",
                        "model_id": model_id, "packages": packages})
                self.assertEqual(result["model_id"], model_id)
                self.assertEqual(auto_server.configured_model(root), model_id)
                _, model = auto_server._paths("cpu", root)
                self.assertEqual(model, Path(result["model"]))
                self.assertEqual(list(model.parent.parent.iterdir()), [model.parent])
                with patch.object(auto_server, "server_health", return_value={"reachable": True}):
                    with self.assertRaisesRegex(RuntimeError, "anderes Modell"):
                        auto_server.ensure_running("http://127.0.0.1:8767", root)

    def test_invalid_config_never_falls_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base = root / "plugin_runtimes/interaktions_ki"
            base.mkdir(parents=True)
            path = base / "launch_config.json"
            for value in ("../../other", "unknown", []):
                path.write_text(json.dumps({"schema": 1, "approved": True,
                                           "model_id": value, "profile": "cpu"}))
                with self.assertRaises(RuntimeError):
                    auto_server._paths("cpu", root)

    def test_wrong_gguf_rejected_before_install(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            packages = {}
            for key, name in (("runtime", "llama-server.exe"), ("model", "Qwen3-1.7B-Q8_0.gguf")):
                archive = root / (key + ".zip")
                with zipfile.ZipFile(archive, "w") as z:
                    z.writestr(name, b"GGUF" + b"0"*32)
                packages[key] = {"path": str(archive),
                                 "sha256": hashlib.sha256(archive.read_bytes()).hexdigest()}
            with patch.dict("os.environ", {"MEDIAHUB_COMPUTE_RUNTIME": str(root)}):
                with self.assertRaisesRegex(adapter.InteraktionsKIInstallError, "GGUF-Dateiname"):
                    adapter.prepare_runtime({"id":"mediahub.interaktions_ki"}, ROOT,
                        approved=True, pinned_tools={"profile_selected":"cpu",
                        "model_id":"qwen3_8b_q4_k_m", "packages":packages})
            self.assertFalse((root / "plugin_runtimes").exists())
