import hashlib,io,json,sys,tempfile,unittest,zipfile
from pathlib import Path
from unittest.mock import patch
node=Path(sys.argv.pop(1));folder=Path(sys.argv.pop(1));tools=Path(sys.argv.pop(1))
sys.path[:0]=[str(folder),str(node)]
import MediaHub_VoiceSourceInputs as a
from windows_compute_node.runtime_support import voice_tool_download as d,voice_models as m

class SourceTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
        self.tools=self.root/'toolsrepo';p=self.tools/'tools/python-runtime';p.mkdir(parents=True)
        (p/'tool.json').write_bytes((tools/'tools/python-runtime/tool.json').read_bytes())
        self.cat=self.tools/'tools/voice_models_catalog.json';self.doc=json.loads((tools/'tools/voice_models_catalog.json').read_text(encoding='utf-8-sig'));self.write()
    def write(self): self.cat.write_text(json.dumps(self.doc),encoding='utf-8')
    def approve(self):
        self.doc.update(deployable=True,release_ready=True)
        for p in self.doc['packages']:p.update(rights_review='APPROVED',allow_public_direct_download=True)
        self.write()
    def test_pins(self):
        p=a.plan(d,m,self.tools);self.assertEqual(len(p['models']),7);self.assertEqual(len(p['blocked']),5);self.assertEqual(p['python']['sha256'],a.PYTHON_SHA)
    def test_blocked_before_network(self):
        with patch.object(d,'_open') as op,patch.object(a,'open_model') as mo:
            with self.assertRaises(ValueError):a.acquire(d,m,self.tools,self.root,confirmed=True)
            op.assert_not_called();mo.assert_not_called()
    def test_wrong_model_pin(self):
        self.doc['packages'][0]['files'][0]['source']='https://example.com/model';self.write()
        with self.assertRaises(ValueError):a.plan(d,m,self.tools)
    def test_wrong_python_pin(self):
        p=self.tools/'tools/python-runtime/tool.json';doc=json.loads(p.read_text());doc['package_sha256']='0'*64;p.write_text(json.dumps(doc))
        with self.assertRaises(ValueError):a.plan(d,m,self.tools)
    def test_confirmation(self):
        self.approve()
        with patch.object(d,'_open') as op:
            with self.assertRaises(ValueError):a.acquire(d,m,self.tools,self.root)
            op.assert_not_called()
    def test_acquire_mapping(self):
        self.approve()
        with patch.object(a,'transfer',side_effect=lambda d,target,*args,**kw:target) as tr:
            py,models=a.acquire(d,m,self.tools,self.root,confirmed=True)
            self.assertEqual(py.name,a.PYTHON_NAME);self.assertEqual(set(models),{m._key(x) for x in m.ASSETS});self.assertEqual(tr.call_count,8)
    def test_bootstrap_archive_reuse(self):
        self.approve(); archive=self.root/a.PYTHON_NAME; archive.write_bytes(b'python fixture')
        sha=hashlib.sha256(archive.read_bytes()).hexdigest()
        p=self.tools/'tools/python-runtime/tool.json';meta=json.loads(p.read_text());meta['package_sha256']=sha;p.write_text(json.dumps(meta))
        with patch.object(a,'PYTHON_SHA',sha),patch.object(a,'transfer',side_effect=lambda d,target,*args,**kw:target) as tr:
            py,models=a.acquire(d,m,self.tools,self.root,confirmed=True,python_archive=archive)
            self.assertEqual(py,archive);self.assertEqual(len(models),7);self.assertEqual(tr.call_count,7)
    def test_bootstrap_archive_bad_hash(self):
        self.approve(); archive=self.root/a.PYTHON_NAME; archive.write_bytes(b'bad archive')
        with patch.object(a,'transfer') as tr:
            with self.assertRaises(ValueError):a.acquire(d,m,self.tools,self.root,confirmed=True,python_archive=archive)
            tr.assert_not_called()
    def test_transfer_cache(self):
        p=self.root/'cache'/'x';sha=hashlib.sha256(b'abc').hexdigest()
        self.assertEqual(a.transfer(d,p,'url',sha,3,lambda u:io.BytesIO(b'abc'),exact=3),p)
        self.assertEqual(a.transfer(d,p,'url',sha,3,lambda u:self.fail('network')),p)
        self.assertEqual(list(p.parent.iterdir()),[p])
    def test_bad_transfer(self):
        p=self.root/'x';sha=hashlib.sha256(b'abc').hexdigest()
        for b in (b'ab',b'abcd',b'xyz'):
            with self.assertRaises(ValueError):a.transfer(d,p,'url',sha,3,lambda u:io.BytesIO(b),exact=3)
            self.assertFalse(p.exists());self.assertEqual(list(self.root.glob('*.part')),[])
    def test_url(self):
        for u in ('https://huggingface.co/x','https://cas-bridge.xethub.hf.co/x','https://release-assets.githubusercontent.com/x'):self.assertTrue(a.allowed_model_url(u))
        for u in ('http://huggingface.co/x','https://huggingface.co.example.com/x','https://u@github.com/x'):self.assertFalse(a.allowed_model_url(u))
    def fixture(self,extra=None):
        p=self.root/'fixture.zip'
        with zipfile.ZipFile(p,'w') as z:
            for n in ('python.exe','python312.dll','Lib/venv/__init__.py'):z.writestr('portable/'+n,b'fixture')
            if extra:z.writestr(extra,b'bad')
        return p,hashlib.sha256(p.read_bytes()).hexdigest()
    def test_zip_extract(self):
        p,h=self.fixture();out=self.root/'out';self.assertEqual(a.extract_python_zip(d,p,out,expected_sha=h),out/'python.exe');self.assertTrue((out/'Lib/venv/__init__.py').is_file())
    def test_zip_traversal(self):
        p,h=self.fixture('../escape');out=self.root/'out'
        with self.assertRaises(ValueError):a.extract_python_zip(d,p,out,expected_sha=h)
        self.assertFalse(out.exists())
    def test_zip_hash(self):
        p,h=self.fixture();out=self.root/'out'
        with self.assertRaises(ValueError):a.extract_python_zip(d,p,out)
        self.assertFalse(out.exists())

if __name__=='__main__':unittest.main(verbosity=2)
