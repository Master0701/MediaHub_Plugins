import sys
from pathlib import Path
import unittest
from unittest.mock import patch, Mock
if __name__ == '__main__':
    sys.path.insert(0,str(Path(sys.argv.pop(1)).resolve()))
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from windows_compute_node.hardware.resource_manager import ResourceManager, ResourceUnavailable
from mediahub_voice_core import piper_resident as r
GPU='GPU-11111111-1111-1111-1111-111111111111'

class Tests(unittest.TestCase):
    def setUp(self):
        self.free=4096
        self.manager=ResourceManager(lambda:{GPU:self.free},reserve_mib=0)
        self.a=r.ResidentPiperCuda('.',None,self.manager,device_id=GPU,budget_mib=768,warm_mib=128,idle_seconds=60)
        self.addCleanup(self.a.close)
        self.factory=Mock(side_effect=self.create)
        self.p=patch.object(r,'IsolatedPiper',self.factory); self.p.start(); self.addCleanup(self.p.stop)
    def create(self,*args,**kwargs):
        s=Mock(); child=Mock(); child._process.poll.return_value=None
        self.a.child=child
        def stop(): child._process.poll.return_value=0; self.free=4096
        s.close.side_effect=stop; child.close.side_effect=stop
        s.synthesize.return_value='audio'; return s
    def run_turn(self):
        with self.a.admission() as granted:
            self.assertTrue(granted); return self.a._invoke('Hallo',None)
    def test_reuse(self):
        self.run_turn(); self.run_turn(); self.assertEqual(self.factory.call_count,1); self.assertFalse(self.manager.reservations())
    def test_evict(self):
        self.run_turn(); self.free=100
        with self.manager.reserve('other',GPU,1000): self.assertIsNone(self.a.session)
        self.run_turn(); self.assertEqual(self.factory.call_count,2)
    def test_active(self):
        self.run_turn(); self.free=200
        with self.a.admission() as granted:
            self.assertTrue(granted)
            with self.assertRaises(ResourceUnavailable): self.manager.acquire('other',GPU,1000)
    def test_warm_denial(self):
        self.run_turn(); self.free=100
        with self.a.admission() as granted: self.assertFalse(granted)
        self.assertIsNotNone(self.a.session)
    def test_idle(self):
        self.run_turn(); self.a._idle(self.a.generation); self.assertIsNone(self.a.session)
    def test_stale_timer(self):
        self.run_turn(); old=self.a.generation; self.run_turn(); self.a._idle(old); self.assertIsNotNone(self.a.session)
    def test_unload(self):
        self.run_turn(); self.a.unload(); self.run_turn(); self.assertEqual(self.factory.call_count,2)
    def test_close(self):
        self.run_turn(); self.a.close()
        with self.assertRaises(r.GpuCleanupUnconfirmed):
            with self.a.admission(): pass
    def test_failure_cleanup(self):
        self.run_turn(); self.a.session.synthesize.side_effect=RuntimeError('test')
        with self.assertRaises(RuntimeError): self.run_turn()
        self.assertIsNone(self.a.session); self.assertFalse(self.manager.reservations())
    def test_uncertain_exit(self):
        self.run_turn(); s=self.a.session; old=s.close.side_effect
        s.synthesize.side_effect=RuntimeError('test'); s.close.side_effect=OSError('stop failed')
        try:
            with self.assertRaises(OSError): self.run_turn()
            self.assertEqual(len(self.manager.reservations()),1)
            with self.assertRaises(r.GpuCleanupUnconfirmed):
                with self.a.admission(): pass
        finally: s.close.side_effect=old; self.a.unload()
        self.assertFalse(self.manager.reservations())
    def test_idle_failure_quarantines(self):
        self.run_turn(); session=self.a.session; old=session.close.side_effect
        session.close.side_effect=OSError("stop failed")
        try:
            self.a._idle(self.a.generation)
            with self.assertRaises(r.GpuCleanupUnconfirmed):
                with self.a.admission(): pass
        finally: session.close.side_effect=old; self.a.unload()
    def test_no_direct(self):
        with self.assertRaises(r.PiperError): self.a._invoke('Hallo',None)

if __name__=='__main__': unittest.main()
