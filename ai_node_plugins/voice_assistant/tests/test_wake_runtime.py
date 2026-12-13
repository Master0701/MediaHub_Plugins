"""Private process protocol with real child processes and fake model inference."""
import base64
from dataclasses import asdict
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from mediahub_voice_core import wake_runtime as rt
from mediahub_voice_core.wake_runtime_runner import serve
from mediahub_voice_core.settings import VoiceSettings
from mediahub_voice_core.wake_word import WakeWordError, FRAME_BYTES
from mediahub_voice_core.voice_control import VoiceController


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.managed, self.python, self.models = rt.runtime_paths(self.root)
        self.models.mkdir(parents=True)
        hashes = {}
        for name in rt.STOCK_FILES:
            data = name.encode()
            (self.models/name).write_bytes(data)
            hashes[name] = hashlib.sha256(data).hexdigest()
        self.spec = rt.stock_model(self.models, hashes, license_accepted=True)

    def layout(self):
        self.managed.parent.mkdir(parents=True)
        self.managed.touch()
        self.python.parent.mkdir(parents=True)
        self.python.touch()
        (self.python.parent.parent/'pyvenv.cfg').write_text(
            f'home = {self.managed.parent}\ninclude-system-site-packages = false\n')

    def test_default_and_plan(self):
        self.assertEqual(VoiceSettings().wake_word,'Hey Jarvis')
        plan = rt.provisioning_plan(self.root)
        self.assertTrue(plan['requires_confirmation'])
        self.assertTrue(plan['requires_reviewed_hashes'])
        self.assertEqual(plan['package'],'openwakeword==0.6.0')
        self.assertEqual(plan['model_files'],list(rt.STOCK_FILES))
        self.assertFalse(self.python.exists())

    def test_layout_and_status(self):
        self.assertEqual(rt.check_layout(self.root),'managed_python_missing')
        self.managed.parent.mkdir(parents=True)
        self.managed.touch()
        self.assertEqual(rt.check_layout(self.root),'voice_venv_missing')
        self.python.parent.mkdir(parents=True)
        self.python.touch()
        self.assertEqual(rt.check_layout(self.root),'voice_venv_not_isolated')
        (self.python.parent.parent/'pyvenv.cfg').write_text(f'home = {self.managed.parent}\ninclude-system-site-packages = false\n')
        s = rt.status(self.root)
        self.assertEqual(s['reason'],'runtime_files_present_unverified')
        self.assertFalse(s['worker_available'])
        self.assertFalse(s['inference_verified'])

    def test_wrong_venv(self):
        self.layout()
        cfg = self.python.parent.parent/'pyvenv.cfg'
        cfg.write_text(f'home = {self.managed.parent}\ninclude-system-site-packages = true\n')
        self.assertEqual(rt.check_layout(self.root),'voice_venv_not_isolated')
        cfg.write_text(f'home = {self.root}\ninclude-system-site-packages = false\n')
        self.assertEqual(rt.check_layout(self.root),'voice_venv_not_isolated')

    def test_verified_assets(self):
        self.assertEqual(len(self.spec.verify()),3)
        with self.assertRaises(WakeWordError): rt.stock_model(self.models,{})
        from dataclasses import replace
        with self.assertRaisesRegex(WakeWordError,'license_not_accepted'):
            replace(self.spec,license_accepted=False).verify()
        self.spec.embedding.path.write_bytes(b'changed')
        with self.assertRaisesRegex(WakeWordError,'hash_mismatch'):
            self.spec.verify()

    def test_no_start_without_runtime_or_model(self):
        with patch.object(rt,'_Process') as proc:
            with self.assertRaisesRegex(WakeWordError,'runtime_unavailable'):
                rt.IsolatedWakeWordScorer(self.root,self.spec)
            self.layout()
            self.spec.classifier.path.unlink()
            with self.assertRaises(WakeWordError): rt.IsolatedWakeWordScorer(self.root,self.spec)
            proc.assert_not_called()

    def test_cpu_env(self):
        with patch.dict(rt.os.environ,{'PYTHONPATH':'foreign','PYTHONHOME':'foreign','VIRTUAL_ENV':'foreign','CUDA_VISIBLE_DEVICES':'0','PIP_INDEX_URL':'foreign'}):
            env = rt._environment()
            self.assertEqual(env['CUDA_VISIBLE_DEVICES'],'-1')
            for key in ('PYTHONPATH','PYTHONHOME','VIRTUAL_ENV','PIP_INDEX_URL'):
                self.assertNotIn(key,env)

    def model_payload(self):
        d=asdict(self.spec)
        for name in ('classifier','embedding','melspectrogram'):
            d[name]['path']=str(d[name]['path'])
        return d

    def test_runner_reuses_model(self):
        calls=[]
        class Scorer:
            def score(self, pcm): calls.append(len(pcm)); return .4
            def close(self): calls.append('closed')
        def factory(spec): calls.append('load'); return Scorer()
        rows=[{'id':1,'op':'load','model':self.model_payload()}]
        rows += [{'id':n,'op':'score','pcm':base64.b64encode(bytes(FRAME_BYTES)).decode()} for n in (2,3)]
        result=io.BytesIO()
        serve(io.BytesIO(b''.join(json.dumps(row).encode()+b'\n' for row in rows)),result,factory)
        self.assertEqual(calls,['load',FRAME_BYTES,FRAME_BYTES,'closed'])
        self.assertEqual([x.get('score') for x in map(json.loads,result.getvalue().splitlines())],[None,.4,.4])

    def test_runner_rejects_bad_order(self):
        result=io.BytesIO()
        serve(io.BytesIO(b'{"id":2,"op":"score"}\n'),result,lambda _:self.fail('loaded'))
        self.assertEqual(result.getvalue(),b'')

    def test_runner_rejects_unlicensed(self):
        data=self.model_payload(); data['license_accepted']=False
        result=io.BytesIO()
        serve(io.BytesIO(json.dumps({'id':1,'op':'load','model':data}).encode()+b'\n'),result,lambda _:self.fail('loaded'))
        self.assertEqual(result.getvalue(),b'')

    def child(self, code):
        child=rt._Process([sys.executable,'-I','-u','-c',code])
        self.addCleanup(child.close)
        return child

    def test_real_child_reuse_and_close(self):
        child=self.child('import sys,json\nfor line in sys.stdin:\n d=json.loads(line);print(json.dumps({"id":d["id"],"ok":True,"score":0.4}),flush=True)')
        pid=child._process.pid
        for i in range(1,4): self.assertEqual(child.request({'id':i},3)['score'],.4)
        self.assertEqual(child._process.pid,pid)
        child.close(); self.assertIsNotNone(child._process.poll());child.close()
        with self.assertRaises(WakeWordError): child.request({'id':4},1)

    def test_real_child_timeout(self):
        child=self.child('import time;time.sleep(30)')
        with self.assertRaises(WakeWordError): child.request({'id':1},.15)
        self.assertIsNotNone(child._process.poll())

    def test_real_child_bad_response(self):
        child=self.child('import sys;sys.stdin.readline();print(\'{"id":9,"ok":true}\',flush=True)')
        with self.assertRaises(WakeWordError): child.request({'id':1},3)
        self.assertIsNotNone(child._process.poll())

    def test_probe_closes_and_not_recognition(self):
        with patch.object(rt,'IsolatedWakeWordScorer') as factory:
            scorer=factory.return_value;scorer.score.return_value=.01
            result=rt.probe_model(self.root,self.spec)
            self.assertTrue(result['inference_verified']);self.assertFalse(result['recognition_verified'])
            self.assertEqual(scorer.score.call_count,20);scorer.close.assert_called_once()
            scorer.score.side_effect=WakeWordError('test')
            with self.assertRaises(WakeWordError):rt.probe_model(self.root,self.spec)
            self.assertEqual(scorer.close.call_count,2)

    def test_gate_lazy(self):
        ctrl=VoiceController()
        with patch.object(rt,'IsolatedWakeWordScorer') as factory:
            gate=rt.isolated_gate(ctrl,self.root,self.spec)
            self.assertFalse(gate.feed(ctrl.snapshot().ticket,bytes(FRAME_BYTES)))
            gate.close();factory.assert_not_called()

    def test_runner_reset_between_sessions(self):
        calls=[]
        class Scorer:
            def score(self, pcm): calls.append('score'); return .1
            def reset(self): calls.append('reset')
            def close(self): calls.append('close')
        rows=[{'id':1,'op':'load','model':self.model_payload()}, {'id':2,'op':'score','pcm':base64.b64encode(bytes(FRAME_BYTES)).decode()}, {'id':3,'op':'reset'}, {'id':4,'op':'score','pcm':base64.b64encode(bytes(FRAME_BYTES)).decode()}]
        result=io.BytesIO()
        serve(io.BytesIO(b''.join(json.dumps(row).encode()+b'\n' for row in rows)),result,lambda _:Scorer())
        self.assertEqual(calls,['score','reset','score','close'])
        self.assertEqual(len(result.getvalue().splitlines()),4)
    def test_resident_lease_reuse_and_reset(self):
        from unittest.mock import Mock
        with patch.object(rt,'IsolatedWakeWordScorer') as factory:
            worker=factory.return_value; worker.score.return_value=.1
            resident=rt.ResidentWakeFactory(self.root,self.spec)
            first=resident._acquire(self.spec)
            first.score(bytes(FRAME_BYTES)); first.close()
            worker.close.assert_not_called(); worker.reset.assert_not_called()
            second=resident._acquire(self.spec); worker.reset.assert_called_once()
            with self.assertRaises(WakeWordError): first.score(bytes(FRAME_BYTES))
            with self.assertRaises(WakeWordError): resident._acquire(self.spec)
            second.score(bytes(FRAME_BYTES)); second.close(); resident.close(); resident.close()
            factory.assert_called_once(); worker.close.assert_called_once()
            with self.assertRaises(WakeWordError): resident._acquire(self.spec)
    def test_resident_reset_failure_blocks_lease(self):
        with patch.object(rt,'IsolatedWakeWordScorer') as factory:
            worker=factory.return_value
            resident=rt.ResidentWakeFactory(self.root,self.spec)
            resident._acquire(self.spec).close()
            worker.reset.side_effect=WakeWordError('reset failed')
            with self.assertRaises(WakeWordError): resident._acquire(self.spec)
            self.assertIsNone(resident._active); resident.close(); worker.close.assert_called_once()
    def test_resident_uncertain_close_retains_worker(self):
        from mediahub_voice_core.wake_word import WakeCleanupError
        with patch.object(rt,'IsolatedWakeWordScorer') as factory:
            resident=rt.ResidentWakeFactory(self.root,self.spec); resident._acquire(self.spec).close()
            worker=factory.return_value; worker.close.side_effect=WakeCleanupError('uncertain')
            with self.assertRaises(WakeCleanupError): resident.close()
            self.assertIs(resident._scorer,worker)
            with self.assertRaises(WakeWordError): resident._acquire(self.spec)
            worker.close.side_effect=None; resident.close(); self.assertIsNone(resident._scorer)

if __name__=='__main__': unittest.main(verbosity=2)
