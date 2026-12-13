import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from mediahub_voice_core import provisioning as p
from mediahub_voice_core import wake_runtime as w

class PlanTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.base=Path(self.tmp.name)
        self.data=b'fixture'; self.spec=dict(kind='piper',path='tts/jarvis-high/model.onnx',source='https://example.invalid/model',sha256=hashlib.sha256(self.data).hexdigest(),bytes=len(self.data),declared_license='review_required',hash_origin='fixture')
    def layout(self,kind):
        root=self.base/'voice_reviewed_runtime'/kind
        managed,python,models=w.runtime_paths(root)
        managed.parent.mkdir(parents=True);managed.write_bytes(b'python')
        python.parent.mkdir(parents=True);python.write_bytes(b'python')
        (python.parent.parent/'pyvenv.cfg').write_text('home = '+str(managed.parent)+'\ninclude-system-site-packages = false\n')
        models.mkdir(parents=True);return models
    def metadata(self,python):
        kind='piper' if 'piper' in python.parts else 'wake'; name,version=p.PROFILES[kind]
        return {'python':[3,12,10],'packages':[{'name':name,'version':version}]}
    def test_pins(self):
        self.assertEqual(len(p.ASSETS),7);self.assertEqual(len({(x['kind'],x['path']) for x in p.ASSETS}),7)
        self.assertTrue(all(len(x['sha256'])==64 and x['bytes']>0 and x['source'].startswith('https://') for x in p.ASSETS))
    def test_missing_no_writes(self):
        a=p.inventory(self.base,metadata_probe=lambda _:self.fail('unexpected probe'));self.assertFalse(a['runtime_candidates']);self.assertFalse(a['all_model_hashes_match']);self.assertEqual(list(self.base.iterdir()),[])
    def test_separate_runtimes(self):
        self.layout('piper');self.layout('wake');a=p.inventory(self.base,metadata_probe=self.metadata)
        self.assertTrue(a['runtime_candidates']);self.assertNotEqual(a['profiles']['piper']['venv_python'],a['profiles']['wake']['venv_python'])
    def test_wrong_version(self):
        self.layout('piper');a=p.inventory(self.base,metadata_probe=lambda _: {'python':[3,12,10],'packages':[{'name':'piper-tts','version':'0'}]});self.assertEqual(a['profiles']['piper']['status'],'version_mismatch')
    def test_wrong_python(self):
        self.layout('piper');a=p.inventory(self.base,metadata_probe=lambda path:{**self.metadata(path),'python':[3,14,0]});self.assertEqual(a['profiles']['piper']['status'],'version_mismatch')
    def test_probe_failure(self):
        self.layout('piper');a=p.inventory(self.base,metadata_probe=lambda _: (_ for _ in ()).throw(OSError()));self.assertEqual(a['profiles']['piper']['status'],'metadata_unavailable')
    def test_model_match(self):
        path=self.layout('piper')/self.spec['path'];path.parent.mkdir(parents=True);path.write_bytes(self.data)
        with patch.object(p,'ASSETS',[self.spec]):a=p.inventory(self.base,metadata_probe=self.metadata)
        self.assertTrue(a['all_model_hashes_match']);self.assertEqual(a['assets'][0]['action'],'review_reuse')
    def test_bad_size(self):
        path=self.base/'file';path.write_bytes(b'x');self.assertEqual(p._asset(path,self.spec),'size_mismatch')
    def test_bad_hash(self):
        path=self.base/'file';path.write_bytes(b'xxxxxxx');self.assertEqual(p._asset(path,self.spec),'hash_mismatch')
    def test_link_candidate(self):
        self.layout('piper')
        with patch.object(p,'_linked',return_value=True):a=p.inventory(self.base,metadata_probe=self.metadata)
        self.assertEqual(a['profiles']['piper']['status'],'dev_link_candidate');self.assertFalse(a['installation_allowed'])
    def test_no_automatic_approval(self):
        self.layout('piper');self.layout('wake');a=p.inventory(self.base,metadata_probe=self.metadata)
        self.assertFalse(a['release_ready']);self.assertFalse(a['installation_allowed']);self.assertEqual(a['license_review'],'pending');self.assertFalse((self.base/'voice_assets.json').exists())
    def test_wrong_layout(self):
        self.layout('wake');root=self.base/'voice_reviewed_runtime/wake';_,python,_=w.runtime_paths(root);(python.parent.parent/'pyvenv.cfg').write_text('home = wrong\ninclude-system-site-packages = true\n');a=p.inventory(self.base,metadata_probe=lambda _:self.fail('unsafe probe'));self.assertEqual(a['profiles']['wake']['status'],'missing_or_invalid_layout')

if __name__=='__main__':unittest.main(verbosity=2)
