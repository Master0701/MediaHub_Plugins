"""VA-007o: reviewed GUI entry, CUDA selection and fallback; no audio hardware."""
from dataclasses import replace, asdict
import importlib
import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock
from mediahub_voice_core import reviewed_assets as assets, piper_node_cuda, piper_lifecycle
from mediahub_voice_core.voice_profile import VoiceProfile
from windows_compute_node.hardware import gpu_telemetry
from windows_compute_node.hardware.resource_manager import ResourceManager
from windows_compute_node.runtime_support import voice_runtime

A='GPU-11111111-1111-1111-1111-111111111111'
B='GPU-22222222-2222-2222-2222-222222222222'

class SelectTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.base=Path(temp.name);self.piper=self.base/'piper';self.piper.mkdir()
        (self.piper/'cuda_runtime_receipt.json').touch()
        self.manager=ResourceManager(lambda: {A:4096,B:8192},reserve_mib=0)
        self.enterContext(patch.object(assets,'_managed',return_value=True))
        self.enterContext(patch.object(assets,'provider_base',return_value=self.piper))
        self.enterContext(patch.object(piper_node_cuda,'cuda_python',return_value=(self.base/'python.exe',self.piper/'venv_cuda/Scripts/python.exe')))
        self.layout=self.enterContext(patch.object(piper_node_cuda,'cuda_layout',return_value=True))
        self.health=self.enterContext(patch.object(voice_runtime,'verify_cuda'))
        self.telemetry=self.enterContext(patch.object(gpu_telemetry,'nvidia_free_memory',return_value={A:4096,B:8192}))
        self.enterContext(patch.dict(os.environ,{'CUDA_VISIBLE_DEVICES':''}))
    def select(self):return assets._cuda_options(self.base,self.manager)
    def test_select_detected_uuid(self):
        self.assertEqual(self.select(),{'device_id':B,'budget_mib':2048,'warm_mib':2048});self.health.assert_called_once()
    def test_respect_mask(self):
        with patch.dict(os.environ,{'CUDA_VISIBLE_DEVICES':A}):self.assertEqual(self.select()['device_id'],A)
        with patch.dict(os.environ,{'CUDA_VISIBLE_DEVICES':'-1'}):self.assertIsNone(self.select())
    def test_no_gpu(self):
        self.telemetry.return_value={'0':999999,B:False};self.assertIsNone(self.select())
    def test_no_cuda_install(self):
        (self.piper/'cuda_runtime_receipt.json').unlink();self.assertIsNone(self.select());self.health.assert_not_called()
    def test_corrupt_layout(self):
        self.layout.return_value=False
        with self.assertRaisesRegex(ValueError,'layout_invalid'):self.select()
    def test_corrupt_receipt(self):
        self.health.side_effect=ValueError('bad receipt')
        with self.assertRaisesRegex(ValueError,'bad receipt'):self.select()
    def test_not_shared_manager(self):self.assertIsNone(assets._cuda_options(self.base,object()))
    def test_legacy_not_used_for_cuda(self):
        with patch.object(assets,'_managed',return_value=False):self.assertIsNone(self.select())
    def test_resolver_strict_and_fallback(self):
        profile=VoiceProfile(enabled=True,piper_backend='cuda',piper_cpu_fallback=False)
        with patch.object(assets,'_managed_assets',return_value={'voices':{'jarvis-high':{'hashes':{},'license_accepted':True}}}),patch.object(assets.piper_runtime,'stock_voice'),patch.object(assets,'_cuda_options',return_value=None):
            with self.assertRaisesRegex(ValueError,'GPU-Zuordnung'):assets.resolve(self.base,profile,'manual',resource_manager=self.manager)
            self.assertNotIn('piper_cuda',assets.resolve(self.base,replace(profile,piper_cpu_fallback=True),'manual',resource_manager=self.manager))
        with patch.object(assets,'_managed_assets',return_value={'voices':{'jarvis-high':{'hashes':{},'license_accepted':True}}}),patch.object(assets.piper_runtime,'stock_voice'),patch.object(assets,'_cuda_options',return_value={'device_id':A,'budget_mib':2048,'warm_mib':2048}) as sel:
            self.assertEqual(assets.resolve(self.base,profile,'manual',resource_manager=self.manager)['piper_cuda']['device_id'],A)
            sel.assert_called_once_with(self.base.resolve(),self.manager)
    def test_cpu_bypasses_selection(self):
        with patch.object(assets,'_managed_assets',return_value={'voices':{'jarvis-high':{'hashes':{},'license_accepted':True}}}),patch.object(assets.piper_runtime,'stock_voice'),patch.object(assets,'_cuda_options') as sel:
            self.assertNotIn('piper_cuda',assets.resolve(self.base,VoiceProfile(enabled=True),'manual',resource_manager=self.manager));sel.assert_not_called()

class ReviewedEntryTests(unittest.TestCase):
    def test_ui_passes_shared_manager_and_options(self):
        path=Path(__file__).resolve().parents[1]/'plugin.py'
        spec=importlib.util.spec_from_file_location('va007o_test_plugin',path);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        p=module.MediaHubVoiceAssistantPlugin();p._state='ready';p._core_name='mediahub_voice_core';p._piper=Mock();manager=p._piper.manager
        profile=VoiceProfile(enabled=True,piper_backend='cuda',piper_cpu_fallback=False)
        opts={'piper_cuda':{'device_id':A,'budget_mib':2048,'warm_mib':2048},'voice_spec':Mock()}
        with patch.object(p,'_profile_module') as pm,patch.object(assets,'resolve',return_value=dict(opts)) as resolve,patch.object(p,'local_profile_start',return_value={'accepted':True}) as start:
            pm.return_value.load_profile.return_value=profile
            result=p.local_profile_start_reviewed(Path('unused'),'manual',expected=asdict(profile),activity=None)
            self.assertTrue(result['accepted']);self.assertIs(resolve.call_args.kwargs['resource_manager'],manager)
            self.assertEqual(start.call_args.kwargs['piper_cuda'],opts['piper_cuda'])
    def test_gui_labels_selected_vs_used(self):
        from windows_compute_node.tray.voice_settings_window import live_text
        base={'state':'ready','piper_requested_backend':'cuda'}
        self.assertIn('CUDA / zuletzt: noch nicht',live_text(base))
        self.assertIn('CUDA / zuletzt: CPU',live_text(dict(base,piper_last_backend='cpu')))
        self.assertIn('CUDA / zuletzt: CUDA',live_text(dict(base,piper_last_backend='cuda')))

if __name__=='__main__':unittest.main(verbosity=2)
