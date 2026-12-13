from dataclasses import replace
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from mediahub_voice_core import reviewed_assets as a, provisioning as p, wake_runtime as w
from mediahub_voice_core.voice_profile import VoiceProfile

class ManagedAssetTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.base=Path(temp.name).resolve();self.profile=VoiceProfile(enabled=True)
        self.marker=self.base/a.MANAGED_ACTIVE
        self.binding=self.base/'voice_managed_binding.json'
        self.receipt=self.base/'voice_managed_models/model_receipt.json'
        self.specs=[];rows={}
        for kind,name in [('piper',f'tts/{voice}/{file}') for voice in ('jarvis-high','jarvis-medium') for file in ('model.onnx','config.json')]+[('wake',name) for name in w.STOCK_FILES]:
            key=kind+'/'+name;data=key.encode();dest=self.base/'voice_managed_models'/key;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(data);h=hashlib.sha256(data).hexdigest();self.specs.append(dict(kind=kind,path=name,bytes=len(data),sha256=h));rows[key]=dict(bytes=len(data),sha256=h,created_by_installer=True)
        self.enterContext(patch.object(p,'ASSETS',self.specs))
        self.doc={'schema':1,'scope':a.MANAGED_SCOPE,'redistribution_approved':False,'assets':rows};self.write()
        self.binding.write_text(json.dumps({'schema':1,'scope':a.MANAGED_SCOPE,'owners':[a.MANAGED_OWNER]}))
    def write(self):self.receipt.write_text(json.dumps(self.doc))
    def select(self):self.marker.write_text(json.dumps({'schema':1,'scope':a.MANAGED_SCOPE,'owner':a.MANAGED_OWNER}))
    def test_unselected_legacy(self):
        self.assertEqual(a.provider_base(self.base,'piper'),self.base)
        (self.base/'voice_reviewed_runtime').mkdir();self.assertEqual(a.provider_base(self.base,'wake'),self.base/'voice_reviewed_runtime/wake')
    def test_selected_fixed_paths(self):
        self.select();base=a.provider_base(self.base,'piper');managed,python,models=w.runtime_paths(base)
        self.assertEqual(managed,self.base/'private_python'/w.MANAGED_PYTHON/'python.exe');self.assertEqual(python,self.base/'voice_managed_runtime/piper/venv/Scripts/python.exe');self.assertEqual(models,self.base/'voice_managed_models/piper')
    def test_manual_spec(self):
        self.select();opts=a.resolve(self.base,self.profile,'manual');self.assertEqual(Path(opts['voice_spec'].folder),self.base/'voice_managed_models/piper/tts/jarvis-high')
    def test_wake_spec(self):
        self.select();opts=a.resolve(self.base,self.profile,'wake');self.assertEqual(opts['wake_runtime_base'],self.base/'voice_managed_runtime/wake');self.assertEqual(opts['wake_model'].classifier.path,self.base/'voice_managed_models/wake'/w.STOCK_FILES[0])
    def test_medium_spec(self):
        self.select();profile=replace(self.profile,tts=replace(self.profile.tts,voice_id='jarvis-medium'));self.assertEqual(a.resolve(self.base,profile,'manual')['voice_spec'].voice_id,'jarvis-medium')
    def test_single_voice_and_no_wake(self):
        self.select();self.doc['assets']={k:v for k,v in self.doc['assets'].items() if '/jarvis-medium/' in k};self.write()
        profile=replace(self.profile,tts=replace(self.profile.tts,voice_id='jarvis-medium'))
        self.assertEqual(a.resolve(self.base,profile,'manual')['voice_spec'].voice_id,'jarvis-medium')
        with self.assertRaises(Exception):a.resolve(self.base,self.profile,'manual')
        with self.assertRaises(Exception):a.resolve(self.base,profile,'wake')
    def test_incomplete_group_rejected(self):
        self.select();self.doc['assets'].pop('piper/tts/jarvis-medium/config.json');self.write()
        with self.assertRaises(ValueError):a.resolve(self.base,self.profile,'manual')
    def test_bad_marker_no_fallback(self):
        self.marker.write_text('{}');(self.base/'voice_reviewed_runtime').mkdir()
        with self.assertRaises(ValueError):a.provider_base(self.base,'piper')
    def test_owner_required(self):
        self.select();self.binding.write_text(json.dumps({'schema':1,'scope':a.MANAGED_SCOPE,'owners':[]}))
        with self.assertRaises(ValueError):a.provider_base(self.base,'piper')
    def test_receipt_mismatch(self):
        self.select();next(iter(self.doc['assets'].values()))['sha256']='0'*64;self.write()
        with self.assertRaises(ValueError):a.resolve(self.base,self.profile,'manual')
    def test_model_tamper(self):
        self.select();(self.base/'voice_managed_models/piper/tts/jarvis-high/model.onnx').write_bytes(b'changed')
        with self.assertRaises(Exception):a.resolve(self.base,self.profile,'manual')
    def test_unbind_returns_legacy(self):
        self.select();self.marker.unlink();self.assertEqual(a.provider_base(self.base,'piper'),self.base)

if __name__=='__main__':unittest.main(verbosity=2)
