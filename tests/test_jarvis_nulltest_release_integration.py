"""Offline release integration checks for the Jarvis V2 common nulltest.

These validate the real artifact and wiring, not Windows execution or inference.
"""
import base64
import gzip
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import build_plugins as build
import release_plugins as release
import voice_release_gate as gate

SOURCE = ROOT / "tools/dev/plugin_nulltest"
MODELS = ("qwen3_1_7b_q8_0", "qwen3_4b_q4_k_m", "qwen3_8b_q4_k_m", "qwen3_14b_q4_k_m")


def payloads(script):
    return {
        name: gzip.decompress(base64.b64decode(encoded, validate=True))
        for name, encoded in re.findall(
            r"Write-Embedded \(Join-Path \$internal '([^']+)'\) '([^']+)'",
            script.read_text(encoding="utf-8-sig"),
        )
    }


class JarvisNulltestReleaseTests(unittest.TestCase):
    def setUp(self):
        self.version, self.script = build.select_plugin_nulltest_source()
        self.version_text = ".".join(map(str, self.version))
        self.embedded = payloads(self.script)

    def test_latest_regular_script_and_launcher(self):
        self.assertGreaterEqual(self.version, (1, 0, 31))
        wrapper = (SOURCE / "MediaHub_ReleaseOnlineNulltest.ps1").read_text(encoding="utf-8-sig")
        self.assertIn(self.script.name, wrapper)
        for name in MODELS:
            for source in (self.script.read_text(encoding="utf-8-sig"), wrapper):
                self.assertIn(name, source)
        self.assertIn("'auto'", wrapper)
        self.assertIn("$SwitchModel", wrapper)

    def test_other_embedded_tests_unchanged(self):
        previous = payloads(SOURCE / "MediaHub_Gemeinsamer_Nulltest_v1.0.30.ps1")
        self.assertEqual(set(previous), set(self.embedded))
        for name in previous:
            if name not in ("Interaktions_KI_CPU_CUDA.ps1", "MediaHub_VoiceReleaseNulltest.py"):
                self.assertEqual(previous[name], self.embedded[name], name)

    def test_model_wiring_and_evidence(self):
        child = self.embedded["Interaktions_KI_CPU_CUDA.ps1"].decode()
        for name in MODELS:
            self.assertIn(name, child)
        for required in ("'X-Interaktions-KI-Model'=$Model", "profile_selected -eq $backend",
                         "workerOutput.model_used -eq $Expected", "Assert-ModelRemovalBlocked $Model",
                         "model_load_verified -eq $true", "Assert-ModelInventory $SwitchModel $Model"):
            self.assertIn(required, child)
        self.assertLess(child.index("Invoke-VerifiedChat $SwitchModel"), child.index("$removed=Request"))
        self.assertLess(child.index("$removed=Request"), child.index("Assert-ModelInventory $SwitchModel $Model"))

    def test_voice_embedded_sync_and_header(self):
        voice = self.embedded["MediaHub_VoiceReleaseNulltest.py"]
        self.assertEqual(voice.replace(b"\r\n", b"\n"),
                         (SOURCE / "MediaHub_VoiceReleaseNulltest.py").read_bytes().replace(b"\r\n", b"\n"))
        self.assertIn(b"'X-Interaktions-KI-Model':a.model", voice)
        self.assertIn(b"ki_plan.get('model_id')==a.model", voice)
        for name, data in self.embedded.items():
            if name.endswith(".py"):
                compile(data, name, "exec")

    def test_regular_nulltest_uses_release_assets_not_git_source(self):
        source = self.script.read_text(encoding="utf-8-sig")
        self.assertIn("requires_checkout=$false", source)
        self.assertIn("requires_installed_python=$false", source)
        self.assertIn("Get-LocalVerifiedAsset", source)
        self.assertIn("Get-VerifiedAsset", source)
        self.assertIn("/releases/download/", source)
        self.assertIn("MediaHub-Compute-Node_v0.2.4_Windows_x64.zip", source)
        for text in [source, *(data.decode("utf-8-sig") for data in self.embedded.values())]:
            text = text.replace("No Git checkout may be used as test root", "Test root must be isolated")
            self.assertNotRegex(text, r"(?im)\bgit(?:\.exe)?\s+(?:clone|fetch|pull|checkout)\s")
            self.assertNotRegex(text, r"(?i)codeload\.github\.com|github\.com/[^/\s]+/[^/\s]+/archive/")

    def test_actual_release_builder_and_verifier(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            with patch.object(build, "RELEASE_DIR", out), patch.object(release, "RELEASE_DIR", out), patch.object(release, "load_build_helpers", return_value=build):
                release.build_plugin_nulltest_release_asset()
                release.verify_plugin_nulltest_release_asset()
                path = out / f"MediaHub_Plugin_Nulltest_v{self.version_text}.zip"
                gate.check_nulltest_archive(path)
                with zipfile.ZipFile(path) as archive:
                    self.assertEqual(set(archive.namelist()), {self.script.name, "README.md", "RELEASE_NOTES.md"})
                    self.assertIsNone(archive.testzip())
                first = path.read_bytes()
                release.build_plugin_nulltest_release_asset()
                self.assertEqual(first, path.read_bytes())
                # Reject damaged checksum without rebuilding or invoking a release.
                path.with_name(path.name + ".sha256").write_text("bad", encoding="utf-8")
                with self.assertRaises(RuntimeError):
                    release.verify_plugin_nulltest_release_asset()


if __name__ == "__main__":
    unittest.main(verbosity=2)
