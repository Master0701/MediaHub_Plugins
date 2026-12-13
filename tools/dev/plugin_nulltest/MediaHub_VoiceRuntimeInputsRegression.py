"""Runtime download adapter regression. No network or real wheels."""
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

node=Path(sys.argv.pop(1)).resolve(strict=True)
folder=Path(sys.argv.pop(1)).resolve(strict=True)
sys.path[:0]=[str(folder),str(node)]
import MediaHub_VoiceRuntimeInputs as a
from windows_compute_node.runtime_support import voice_tool_download as v


def make_spec(id, data, wheels=()):
    name=id+'.zip'
    return {'id':id,'package_name':name,'package_bytes':len(data),
            'package_sha256':hashlib.sha256(data).hexdigest(),'rights_review':'APPROVED',
            'release_ready':True,'allow_download':True,'wheels':list(wheels),
            'planned_download_url':'https://github.com/Master0701/MediaHub_Tools/releases/download/mediahub-tools/'+name}


def cuda_fixture(*, content=b'wheel', extra=False, released=True):
    w={'filename':'fixture.whl','bytes':5,'sha256':hashlib.sha256(b'wheel').hexdigest()}
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w') as z:
        z.writestr('README.txt','fixture')
        z.writestr('wheel_manifest.json',json.dumps({'schema':1,'profile':'piper_cuda_addon','release_ready':released,'wheels':[w]}))
        z.writestr('wheels/fixture.whl',content)
        if extra:z.writestr('../escape','bad')
    data=out.getvalue();return make_spec('voice-piper-cuda-addon',data,[w]),data


class RuntimeInputsTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name);self.tools=self.root/'toolsrepo';self.cache=self.root/'cache';self.scratch=self.root/'scratch';self.scratch.mkdir()
        self.specs=[make_spec('voice-piper',b'cpu'),make_spec('voice-wake',b'wake')]
        spec,data=cuda_fixture();self.specs.append(spec);self.data={self.specs[0]['id']:b'cpu',self.specs[1]['id']:b'wake',spec['id']:data}
        p=patch.object(v,'PACKAGES',self.specs);p.start();self.addCleanup(p.stop)
        self.write_catalog()
    def write_catalog(self):
        for spec in self.specs:
            path=self.tools/'tools'/spec['id']/'tool.json';path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(spec),encoding='utf-8')
    def transfer(self,id,cache,confirmed=False):
        self.assertIs(confirmed,True);return v._transfer_verified(v._get(id),cache,lambda _:io.BytesIO(self.data[id]))
    def test_cpu_plan(self):
        plan=a.runtime_plan(v,self.tools,'cpu');self.assertEqual([x['id'] for x in plan['packages']],['voice-piper','voice-wake']);self.assertEqual(plan['download_bytes'],7);self.assertFalse(self.cache.exists())
    def test_gpu_plan(self):
        for mode in ('gpu','all'):self.assertEqual(len(a.runtime_plan(v,self.tools,mode)['packages']),3)
    def test_all_selected_must_be_approved_first(self):
        self.specs[2]['allow_download']=False;self.write_catalog()
        with patch.object(v,'download') as d:
            with self.assertRaisesRegex(ValueError,'blocked before network'):a.acquire(v,self.tools,'all',self.cache,self.scratch,confirmed=True)
            d.assert_not_called();self.assertFalse(self.cache.exists())
    def test_confirmation_first(self):
        with patch.object(v,'download') as d:
            with self.assertRaisesRegex(ValueError,'confirmation'):a.acquire(v,self.tools,'cpu',self.cache)
            d.assert_not_called();self.assertFalse(self.cache.exists())
    def test_mismatch_first(self):
        self.specs[0]['rights_review']='PENDING'
        with patch.object(v,'download') as d:
            with self.assertRaisesRegex(ValueError,'catalog mismatch'):a.acquire(v,self.tools,'cpu',self.cache,confirmed=True)
            d.assert_not_called();self.assertFalse(self.cache.exists())
    def test_cpu_acquire(self):
        with patch.object(v,'download',side_effect=self.transfer) as d:
            archives,wheels=a.acquire(v,self.tools,'cpu',self.cache,confirmed=True)
            self.assertEqual(d.call_count,2);self.assertEqual(archives['piper'].read_bytes(),b'cpu');self.assertEqual(archives['wake'].read_bytes(),b'wake');self.assertIsNone(wheels)
    def test_gpu_acquire(self):
        with patch.object(v,'download',side_effect=self.transfer) as d:
            archives,wheels=a.acquire(v,self.tools,'gpu',self.cache,self.scratch,confirmed=True)
            self.assertEqual(d.call_count,3);self.assertEqual(wheels['fixture.whl'].read_bytes(),b'wheel');self.assertEqual(set(archives),{'piper','wake'})
    def test_no_cuda_scratch(self):
        with patch.object(v,'download') as d:
            with self.assertRaisesRegex(ValueError,'scratch'):a.acquire(v,self.tools,'gpu',self.cache,confirmed=True)
            d.assert_not_called()
    def test_invalid_cuda_archive(self):
        for params in ({'content':b'wrong'},{'extra':True},{'released':False}):
            spec,data=cuda_fixture(**params);p=self.root/'addon.zip';p.write_bytes(data)
            with self.assertRaises(ValueError):a.extract_cuda(p,self.scratch,spec,v)
            self.assertEqual(list(self.scratch.iterdir()),[])
    def test_existing_scratch_refused(self):
        spec,data=cuda_fixture();p=self.root/'addon.zip';p.write_bytes(data);q=self.scratch/'fixture.whl';q.write_bytes(b'keep')
        with self.assertRaisesRegex(ValueError,'Fresh empty'):a.extract_cuda(p,self.scratch,spec,v)
        self.assertEqual(q.read_bytes(),b'keep')

if __name__=='__main__':unittest.main(verbosity=2)
