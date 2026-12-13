import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import voice_release_gate as gate


class VoiceReleaseGateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def write(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def archive(self, name, entries):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(path, "w") as z:
            for key, value in entries.items():
                z.writestr(key, value)
        return path

    def test_dev_manifest_allowed(self):
        self.write("ai_node_plugins/voice_assistant/plugin.dev.json", {"id": gate.VOICE_ID})
        gate.check_source(self.root)

    def test_activated_manifest_blocked(self):
        self.write("ai_node_plugins/voice_assistant/plugin.json", {"id": gate.VOICE_ID})
        with self.assertRaises(RuntimeError):
            gate.check_source(self.root)

    def test_renamed_directory_blocked(self):
        self.write("ai_node_plugins/other/plugin.json", {"id": gate.VOICE_ID})
        with self.assertRaises(RuntimeError):
            gate.check_source(self.root)

    def test_other_plugin_allowed(self):
        self.write("ai_node_plugins/other/plugin.json", {"id": "mediahub.other"})
        gate.check_source(self.root)

    def test_old_package_blocked_by_id(self):
        p = self.archive("old.mhaiplugin", {"other/plugin.json": json.dumps({"id": gate.VOICE_ID})})
        with self.assertRaises(RuntimeError):
            gate.check_package(p)

    def test_voice_package_without_manifest_blocked(self):
        p = self.archive("MediaHub_Voice_Assistant_v0.1.0.mhaiplugin", {"file.txt": "x"})
        with self.assertRaises(RuntimeError):
            gate.check_package(p)

    def test_regular_voice_package_allowed(self):
        p = self.archive("MediaHub_VoiceAssistant_v0.1.0.mhaiplugin", {
            "mediahub.voice_assistant/plugin.json": json.dumps({"id": gate.VOICE_ID, "version": "0.1.0"})
        })
        gate.check_package(p)

    def test_other_package_allowed(self):
        p = self.archive("other.mhaiplugin", {"mediahub.other/plugin.json": '{"id":"mediahub.other"}'})
        gate.check_package(p)

    def test_corrupt_package_blocked(self):
        p = self.root / "broken.mhaiplugin"
        p.write_bytes(b"not a zip")
        with self.assertRaises(zipfile.BadZipFile):
            gate.check_package(p)

    def test_catalog_blocked(self):
        self.write("catalog/plugin_catalog.json", {"plugins": []})
        self.write("catalog/ai_plugin_catalog.json", {"plugins": [{"id": gate.VOICE_ID}]})
        with self.assertRaises(RuntimeError):
            gate.check_catalogs(self.root)

    def test_catalog_other_allowed(self):
        for name in ("plugin_catalog.json", "ai_plugin_catalog.json"):
            self.write("catalog/" + name, {"plugins": [{"id": "mediahub.other"}]})
        gate.check_catalogs(self.root)

    def test_source_archive_blocked(self):
        p = self.archive("source.zip", {"ai_node_plugins/voice_assistant/plugin.dev.json": "{}"})
        with self.assertRaises(RuntimeError):
            gate.check_source_archive(p)

    def test_source_archive_allowed(self):
        gate.check_source_archive(self.archive("source.zip", {"README.md": "text"}))

    def test_license_integrity(self):
        p = self.root / "LICENSE"
        p.write_bytes(b"original")
        with patch.object(gate, "LICENSE_HASHES", {"LICENSE": hashlib.sha256(b"original").hexdigest()}):
            self.assertEqual(gate.audit_licenses(self.root), 1)
            p.write_bytes(b"modified")
            with self.assertRaises(RuntimeError):
                gate.audit_licenses(self.root)

    def test_missing_license(self):
        with patch.object(gate, "LICENSE_HASHES", {"missing": "0" * 64}):
            with self.assertRaises(OSError):
                gate.audit_licenses(self.root)

    def test_dev_path(self):
        self.assertTrue(gate.is_voice_dev_path("ai_node_plugins\\voice_assistant\\plugin.dev.json"))
        self.assertFalse(gate.is_voice_dev_path("ai_node_plugins/other/plugin.json"))

    def test_all_artifacts_checked(self):
        self.archive("release/other.mhaiplugin", {"other/plugin.json": '{"id":"mediahub.other"}'})
        self.archive("release/renamed.mhaiplugin", {"other/plugin.json": json.dumps({"id": gate.VOICE_ID})})
        with self.assertRaises(RuntimeError):
            gate.check_artifacts(self.root)


    def test_regular_nulltest_any_version_allowed(self):
        path = self.archive("release/MediaHub_Plugin_Nulltest_v2.0.1.zip", {
            "MediaHub_Gemeinsamer_Nulltest_v2.0.1.ps1": "test", "README.md": "test", "RELEASE_NOTES.md": "test"})
        gate.check_nulltest_archive(path)
        gate.check_source(self.root)

    def test_dev_nulltest_source_allowed_but_not_publishable(self):
        self.write("tools/dev/plugin_nulltest/MediaHub_Gemeinsamer_Nulltest_v9.9.9_DEV.ps1", {})
        gate.check_source(self.root)
        with self.assertRaises(RuntimeError):
            gate.deny_private_nulltest("MediaHub_Gemeinsamer_Nulltest_v9.9.9_DEV.ps1")

    def test_incomplete_nulltest_release_asset_blocked(self):
        self.archive("release/MediaHub_Plugin_Nulltest_v1.0.36.zip", {"README.md": "test"})
        with self.assertRaises(RuntimeError):
            gate.check_artifacts(self.root)

    def test_mismatched_script_blocked(self):
        path = self.archive("release/MediaHub_Plugin_Nulltest_v1.0.29.zip", {
            "nested/MediaHub_Gemeinsamer_Nulltest_v1.0.999999.ps1": "test"})
        with self.assertRaises(RuntimeError):
            gate.check_nulltest_archive(path)

    def test_future_private_variant_blocked(self):
        with self.assertRaises(RuntimeError):
            gate.deny_private_nulltest("MediaHub_Gemeinsamer_Nulltest_v2.0.0_Test.ps1")

    def test_dev_script_in_source_zip_blocked(self):
        path = self.archive("source.zip", {"tools/dev/plugin_nulltest/MediaHub_Gemeinsamer_Nulltest_v1.0.999999_DEV.ps1": "test"})
        with self.assertRaises(RuntimeError):
            gate.check_source_archive(path)
