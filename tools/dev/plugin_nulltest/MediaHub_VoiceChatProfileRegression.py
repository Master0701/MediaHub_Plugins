"""Independent local llama profile regressions; no real llama process or GPU."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace

sys.path.insert(0,sys.argv.pop(1))
sys.path.insert(0,sys.argv.pop(1))
import auto_server as a
import interaktions_voice_server as v
import plugin as p
from windows_compute_node.hardware.resource_manager import ResourceManager

GPU='GPU-60ad526d-9a75-2945-38e1-60c314a92786'

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.config=self.root/'plugin_runtimes/interaktions_ki/launch_config.json'
        self.config.parent.mkdir(parents=True)
        self.config.write_text(json.dumps({'schema':1,'approved':True,'profile':'cuda','context_tokens':4096}))
        for mode in ('cpu','cuda'):
            binary,model=a._paths(mode,self.root)
            binary.parent.mkdir(parents=True,exist_ok=True);binary.write_bytes(b'exe')
            model.parent.mkdir(parents=True,exist_ok=True);model.write_bytes(b'gguf')
        self.free=10000; self.manager=ResourceManager(lambda:{GPU:self.free})
        self.server=v.VoiceProfileServer();self.addCleanup(self.server.stop)
        self.processes=[];self.plans=[]
        def launch(plan,**kw):
            proc=Mock();proc.poll.return_value=None;proc.pid=100+len(self.processes)
            self.processes.append(proc);self.plans.append(plan);return {'process':proc}
        def stop(proc):proc.poll.return_value=0
        self.launch=self.patch(a,'launch_foreground',side_effect=launch)
        self.stop=self.patch(a,'stop_process',side_effect=stop)
        self.patch(a,'cuda_launch_environment',return_value=(GPU,{}))
        self.patch(a,'server_health',side_effect=lambda port:{'reachable': bool(self.server.proc is not None and self.server.proc.poll() is None and self.server.endpoint and int(self.server.endpoint.rsplit(':',1)[1])==port)})
        self.patch(v,'_local_port',return_value=51987)
        self.timer=self.patch(v.threading,'Timer')
        # Clean up before removing mocks.
        self.addCleanup(self.server.stop)
    def patch(self,obj,name,**kw):
        x=patch.object(obj,name,**kw);m=x.start();self.addCleanup(x.stop);return m
    def run_profile(self,mode='cpu',tokens=4096,idle=30):
        with self.server.session(self.root,self.manager,mode,tokens,idle) as s:
            s.ensure('http://127.0.0.1:8767');return s.voice_endpoint
    def test_select_independent(self):
        self.assertTrue(v.select_profile(self.root,self.manager,'auto',4096)['shared_standard'])
        self.assertFalse(v.select_profile(self.root,self.manager,'cuda',8192)['shared_standard'])
        self.assertEqual(v.select_profile(self.root,self.manager,'cpu',16384)['backend'],'cpu')
        self.launch.assert_not_called()
    def test_invalid_and_missing(self):
        for bad in (True,4096.0,32768):self.assertRaises(ValueError,v.select_profile,self.root,self.manager,'cpu',bad)
        self.assertRaises(RuntimeError,v.select_profile,self.root,None,'cuda',4096)
        a._paths('cpu',self.root)[0].unlink();self.assertRaises(RuntimeError,v.select_profile,self.root,self.manager,'cpu',4096)
    def test_approval(self):
        self.config.write_text(json.dumps({'schema':1,'approved':False,'profile':'cuda'}))
        self.assertRaises(RuntimeError,v.select_profile,self.root,self.manager,'cpu',4096)
    def test_cpu_plan(self):
        before=self.config.read_bytes();self.assertEqual(self.run_profile('cpu',8192),'http://127.0.0.1:51987')
        cmd=self.plans[0]['command'];self.assertEqual(cmd[cmd.index('--ctx-size')+1],'8192');self.assertEqual(cmd.count('--ctx-size'),1)
        self.assertEqual(cmd[cmd.index('--n-gpu-layers')+1],'0');self.assertEqual(self.config.read_bytes(),before)
        self.assertFalse(self.manager._models);self.assertEqual(self.timer.call_args.args[0],30)
    def test_cuda_plan_and_resource(self):
        self.run_profile('cuda',16384);cmd=self.plans[0]['command'];self.assertEqual(cmd[cmd.index('--ctx-size')+1],'16384')
        self.assertIn(v.OWNER,self.manager._models);self.assertFalse(self.manager.reservations());self.assertNotEqual(v.OWNER,a._GPU_OWNER)
    def test_warm_reuse(self):
        self.run_profile('cuda',8192);self.run_profile('cuda',8192,45)
        self.launch.assert_called_once();self.stop.assert_not_called();self.assertEqual(self.timer.call_args.args[0],45)
    def test_switch_and_timer_generation(self):
        self.run_profile('cuda',8192);g=self.server.generation
        self.run_profile('cpu',16384);self.assertEqual(self.launch.call_count,2);self.stop.assert_called_once_with(self.processes[0]);self.assertFalse(self.manager._models)
        self.server._expire(g);self.assertIs(self.server.proc,self.processes[1]);self.server._expire(self.server.generation);self.assertIsNone(self.server.proc)
    def test_gpu_expiry(self):
        self.run_profile('cuda',8192);self.server._expire(self.server.generation)
        self.assertIsNone(self.server.proc);self.assertFalse(self.manager._models)
    def test_gpu_eviction(self):
        self.run_profile('cuda',8192);self.free=100
        self.stop.side_effect=lambda proc:(setattr(proc.poll,'return_value',0),setattr(self,'free',10000))
        lease=self.manager.acquire('other',GPU,2000);self.manager.release(lease)
        self.assertIsNone(self.server.proc);self.assertFalse(self.manager._models)
    def test_active_guard_and_busy(self):
        with self.server.session(self.root,self.manager,'cuda',8192,30) as session:
            session.ensure('unused');self.free=100
            self.assertRaises(RuntimeError,self.manager.acquire,'other',GPU,2000)
            self.assertRaises(RuntimeError,self.run_profile,'cpu')
            self.assertIsNotNone(self.server.proc)
        self.free=10000
    def test_failed_transport_stops_owned(self):
        with self.assertRaisesRegex(ValueError,'transport'):
            with self.server.session(self.root,self.manager,'cuda',8192,30) as s:
                s.ensure('unused');raise ValueError('transport')
        self.assertIsNone(self.server.proc);self.assertFalse(self.manager._models);self.assertFalse(self.manager.reservations())
    def test_failed_stop_quarantine(self):
        try:
            with self.assertRaises(RuntimeError):
                with self.server.session(self.root,self.manager,'cuda',8192,30) as s:
                    s.ensure('unused');self.stop.side_effect=RuntimeError('stop uncertain');raise ValueError('transport')
            self.assertTrue(self.server.poisoned);self.assertIn(v.OWNER,self.manager._models);self.assertEqual(len(self.manager.reservations()),1)
            self.assertRaises(RuntimeError,self.run_profile,'cpu')
        finally:self.stop.side_effect=lambda proc:setattr(proc.poll,'return_value',0)
        self.server.stop();self.assertFalse(self.manager.reservations());self.assertFalse(self.manager._models)
    def test_failed_launch_cleanup(self):
        child=Mock();child.poll.return_value=None
        self.launch.side_effect=a.LaunchCleanupError(child)
        self.assertRaises(a.LaunchCleanupError,self.run_profile,'cuda',8192)
        self.assertTrue(self.server.poisoned);self.assertIs(self.server.proc,child);self.assertEqual(len(self.manager.reservations()),1)
        self.server.stop();self.assertFalse(self.manager.reservations())
    def test_occupied_port(self):
        with patch.object(a,'server_health',return_value={'reachable':True}):self.assertRaises(RuntimeError,self.run_profile,'cpu')
        self.launch.assert_not_called();self.assertIsNone(self.server.proc)
    def test_existing_standard_owner_kept_when_budget_fits(self):
        unload=Mock(return_value=True)
        with self.manager.model_use(a._GPU_OWNER):self.manager.register_model(a._GPU_OWNER,GPU,unload)
        self.run_profile('cuda',8192)
        unload.assert_not_called();self.assertIn(a._GPU_OWNER,self.manager._models);self.assertIn(v.OWNER,self.manager._models)
        self.server.stop();self.assertIn(a._GPU_OWNER,self.manager._models)
    def test_active_standard_owner_not_evicted(self):
        unload=Mock(return_value=True)
        with self.manager.model_use(a._GPU_OWNER):
            self.manager.register_model(a._GPU_OWNER,GPU,unload);self.free=100
            self.assertRaises(RuntimeError,self.run_profile,'cuda',8192)
            unload.assert_not_called();self.launch.assert_not_called()
        self.assertIn(a._GPU_OWNER,self.manager._models)
    def test_handler_routes_and_public_unchanged(self):
        h=p.create_handler({'plugin_path':self.root/'plugins'/'mediahub.interaktions_ki','resource_manager':self.manager})
        response=Mock();response.status=200;response.read.return_value=json.dumps({'choices':[{'message':{'role':'assistant','content':'Hallo'},'finish_reason':'stop'}]}).encode()
        req={'payload':{'prompt':'Hallo','local_voice_profile':['cpu',8192]}}
        # actual alternate session with fake HTTP; public payload cannot select it.
        with patch.object(p,'voice_server',self.server),patch.object(p.urllib.request,'urlopen') as http,patch.object(p,'_endpoint',return_value='http://127.0.0.1:8767'),patch.object(p,'ManagedCudaSession') as shared,patch.object(p,'backend_evidence',return_value={}):
            http.return_value.__enter__.return_value=response
            result=h(req,local_voice_profile=('cpu',8192),local_idle_seconds=30)
            self.assertTrue(result['backend_verified']);self.assertEqual(result['backend_used'],'cpu');self.assertEqual(http.call_args.args[0].full_url,'http://127.0.0.1:51987/v1/chat/completions');shared.assert_not_called()
            h(req,local_voice_profile=('cuda',4096),local_idle_seconds=30);self.assertEqual(http.call_args.args[0].full_url,'http://127.0.0.1:8767/v1/chat/completions')
            h(req);self.assertEqual(http.call_args.args[0].full_url,'http://127.0.0.1:8767/v1/chat/completions');self.assertEqual(self.launch.call_count,1)

if __name__=='__main__':unittest.main(verbosity=2)
