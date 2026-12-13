import sys, time, unittest, threading, struct, importlib
from pathlib import Path
from unittest.mock import Mock, patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
if __name__ == "__main__" and len(sys.argv) > 1:
    sys.path.insert(0,sys.argv.pop(1))
from windows_compute_node.service.node_lifecycle import WindowsNodeActivityController
from windows_compute_node.workers.registry import WorkerRegistry
from mediahub_voice_core.local_service import LocalVoiceService
from mediahub_voice_core.settings import VoiceSettings
from mediahub_voice_core.voice_control import VoiceController, Phase
from mediahub_voice_core.windows_capture import CaptureCancelled, WakeIdleTimeout, CaptureCleanupError
from mediahub_voice_core.piper_tts import PcmAudio
from plugin import MediaHubVoiceAssistantPlugin, PLUGIN_ID

RAW=struct.pack('<1600h',*([200]*1600))

def until(fn):
    end=time.monotonic()+3
    while time.monotonic()<end:
        if fn(): return
        time.sleep(.005)
    raise AssertionError('condition timeout')

class Tests(unittest.TestCase):
    def setup_service(self,capture,playback=None):
        activity=WindowsNodeActivityController(); activity.wake()
        c=VoiceController(); nd=Mock(); nd.transcribe.return_value='Hey Jarvis, Test'; nd.answer.return_value='Antwort'
        piper=Mock(); piper.synthesize.return_value=PcmAudio(16000,RAW)
        service=LocalVoiceService(c,nd,piper,threading.Lock(),capture=capture,playback=playback or Mock())
        self.addCleanup(service.stop,3)
        return activity,c,nd,piper,service
    def start(self,s,a,wake=False):
        s.start(a,0,VoiceSettings(manual=not wake,wake_word_enabled=wake,tts_enabled=True),wake_factory=(lambda *_:Mock()) if wake else None)
    def test_local_diagnostic_failure_and_reset(self):
        capture=Mock(side_effect=RuntimeError('microphone queue exhausted'))
        a,c,nd,p,s=self.setup_service(capture); self.start(s,a)
        until(lambda:not s.status()['running'])
        self.assertEqual(s.status()['last_result'],'failed')
        self.assertEqual(s.diagnostic_error(),'RuntimeError: microphone queue exhausted')
        self.assertNotIn('diagnostic_error',s.status()); self.assertNotIn('microphone queue',str(s.status()))
        s.stop(); capture.side_effect=None; capture.return_value=(RAW,{'microphone_closed':True})
        self.start(s,a); until(lambda:not s.status()['running']); self.assertIsNone(s.diagnostic_error()); self.assertEqual(s.status()['turns'],1)
    def test_idle_admission_never_wakes(self):
        a=WindowsNodeActivityController(); self.assertFalse(a.try_begin_local_job()); self.assertTrue(a.status()['sleeping']); a.wake()
        self.assertTrue(a.try_begin_local_job()); self.assertFalse(a.sleep()); a.end_job(); self.assertTrue(a.sleep())
    def test_maintenance_and_closing(self):
        a=WindowsNodeActivityController(); a.wake()
        with a.maintenance(): self.assertFalse(a.try_begin_local_job())
        a.close_and_drain(); self.assertFalse(a.try_begin_local_job())
    def test_nonblocking_against_sleep_lock(self):
        a=WindowsNodeActivityController(); a.wake(); result=[]
        with a._lock:
            t=threading.Thread(target=lambda:result.append(a.try_begin_local_job())); t.start(); t.join(1); self.assertFalse(t.is_alive())
        self.assertEqual(result,[False])
    def test_manual_single_turn(self):
        def capture(_,**kw): return RAW,{'microphone_closed':True}
        a,c,nd,p,s=self.setup_service(capture); self.start(s,a); until(lambda:not s.status()['running']); self.assertEqual(s.status()['turns'],1); nd.answer.assert_called_once(); self.assertEqual(a.status()['active_jobs'],0); self.assertEqual(c.snapshot().ticket.phase,Phase.OFF)
    def test_idle_then_wake_then_stop(self):
        calls=[]; entered=threading.Event()
        def capture(_,**kw):
            calls.append(1)
            if len(calls)==1: raise WakeIdleTimeout()
            if len(calls)==2:
                self.assertTrue(c.wake_detected(kw['ticket'])); return RAW,{'microphone_closed':True,'detected':True}
            entered.set()
            while kw['allowed'](): time.sleep(.005)
            raise CaptureCancelled()
        a,c,nd,p,s=self.setup_service(capture); self.start(s,a,True); self.assertTrue(entered.wait(3)); self.assertEqual(a.status()['active_jobs'],0); self.assertEqual(s.status()['turns'],1); s.stop(3); nd.answer.assert_called_once(); self.assertFalse(s.status()['running'])
    def test_sleep_stops_idle(self):
        started=threading.Event()
        def capture(_,**kw):
            started.set()
            while kw['allowed'](): time.sleep(.005)
            raise CaptureCancelled()
        a,c,nd,p,s=self.setup_service(capture); a.sleep_callback=s.stop; self.start(s,a,True); self.assertTrue(started.wait(2)); self.assertTrue(a.sleep()); self.assertFalse(s.status()['running']); nd.transcribe.assert_not_called(); a.wake(); self.assertFalse(s.status()['running'])
    def test_processing_protected_and_no_capture_during_playback(self):
        seen=[]; started=threading.Event(); release=threading.Event()
        def capture(_,**kw): seen.append('capture'); return RAW,{'microphone_closed':True}
        def playback(_):
            seen.append('play'); started.set(); release.wait(2)
        a,c,nd,p,s=self.setup_service(capture,playback); self.addCleanup(release.set); self.start(s,a); self.assertTrue(started.wait(2)); self.assertEqual(a.status()['active_jobs'],1); self.assertFalse(a.sleep()); self.assertEqual(c.snapshot().ticket.phase,Phase.SPEAKING); self.assertEqual(seen,['capture','play']); release.set(); until(lambda:not s.status()['running']); self.assertEqual(a.status()['active_jobs'],0)
    def test_denied_no_inference(self):
        def capture(_,**kw): a.sleep(); return RAW,{'microphone_closed':True}
        a,c,nd,p,s=self.setup_service(capture); self.start(s,a); until(lambda:not s.status()['running']); self.assertEqual(s.status()['last_result'],'admission_denied'); nd.transcribe.assert_not_called()
    def test_provider_loss(self):
        a,c,nd,p,s=self.setup_service(lambda _,**kw:(RAW,{'microphone_closed':True})); nd.worker.side_effect=RuntimeError('lost'); self.start(s,a); until(lambda:not s.status()['running']); self.assertEqual(s.status()['last_result'],'failed'); nd.transcribe.assert_not_called(); self.assertEqual(a.status()['active_jobs'],0)
    def test_cleanup_uncertain_blocks_stop(self):
        a,c,nd,p,s=self.setup_service(lambda _,**kw:(_ for _ in ()).throw(CaptureCleanupError())); self._cleanups.pop(); self.start(s,a); until(lambda:not s.status()['running']); self.assertTrue(s.status()['cleanup_uncertain']); self.assertRaises(RuntimeError,s.stop,1); nd.transcribe.assert_not_called()
    def test_wake_cleanup_uncertain_blocks_stop(self):
        from mediahub_voice_core.wake_word import WakeCleanupError
        a,c,nd,p,s=self.setup_service(lambda _,**kw:(_ for _ in ()).throw(WakeCleanupError())); self._cleanups.pop(); self.start(s,a,True); until(lambda:not s.status()['running']); self.assertTrue(s.status()['cleanup_uncertain']); self.assertRaises(RuntimeError,s.stop,1); nd.transcribe.assert_not_called()
    def test_gate_retains_uncertain_worker(self):
        from mediahub_voice_core.wake_word import WakeWordGate, WakeCleanupError
        gate=WakeWordGate(VoiceController(),Mock()); worker=Mock(); worker.close.side_effect=[RuntimeError('not closed'),None]; gate._scorer=worker
        self.assertRaises(WakeCleanupError,gate.close); self.assertIs(gate._scorer,worker); gate.close(); self.assertIsNone(gate._scorer)
    def test_plugin_sleep_stops_active_manual_capture(self):
        p=MediaHubVoiceAssistantPlugin(); p.register({'plugin_id':PLUGIN_ID,'plugin_version':'0.1.0','workers':WorkerRegistry()}); self.addCleanup(p.shutdown)
        a=WindowsNodeActivityController(sleep_callback=p.sleep,wake_callback=p.wake); a.wake(); p.configure_dialog(enabled=True)
        settings=importlib.import_module(p._core_name+'.settings').VoiceSettings(manual=True)
        cancelled=importlib.import_module(p._core_name+'.windows_capture').CaptureCancelled; entered=threading.Event()
        def capture(_,**kw):
            entered.set()
            while kw['allowed'](): time.sleep(.005)
            raise cancelled()
        p._local.capture=capture
        with patch.object(p._dialog,'worker'), patch('sys.platform','win32'):
            p.start_local(activity=a,settings=settings); self.assertTrue(entered.wait(2)); self.assertTrue(a.sleep()); self.assertFalse(p._local.status()['running']); a.wake(); self.assertFalse(p._local.status()['running'])
    def test_invalid_activation_modes(self):
        a,c,nd,p,s=self.setup_service(Mock()); self.assertRaises(ValueError,s.start,a,0,VoiceSettings()); self.assertFalse(s.status()['running'])
    def test_plugin_lifecycle_no_implicit_start(self):
        p=MediaHubVoiceAssistantPlugin(); p.register({'plugin_id':PLUGIN_ID,'plugin_version':'0.1.0','workers':WorkerRegistry()}); self.addCleanup(p.shutdown)
        a=WindowsNodeActivityController(); a.wake(); settings=importlib.import_module(p._core_name+'.settings').VoiceSettings(manual=True)
        self.assertRaises(RuntimeError,p.start_local,activity=a,settings=settings); self.assertEqual(a.status()['active_jobs'],0)
        p.sleep(); p.wake(); self.assertFalse(p._local.status()['running']); self.assertEqual(p.handle({'job_type':'voice_assistant_status','payload':{}})['phase'],'off')
    def test_plugin_public_job_cannot_enable(self):
        p=MediaHubVoiceAssistantPlugin(); p.register({'plugin_id':PLUGIN_ID,'plugin_version':'0.1.0','workers':WorkerRegistry()}); self.addCleanup(p.shutdown)
        with self.assertRaises(ValueError): p.handle({'job_type':'voice_assistant_status','payload':{'manual':True}})
        self.assertFalse(p._local.status()['running'])
    def test_plugin_explicit_local_start_and_stop(self):
        p=MediaHubVoiceAssistantPlugin(); p.register({'plugin_id':PLUGIN_ID,'plugin_version':'0.1.0','workers':WorkerRegistry()}); self.addCleanup(p.shutdown)
        a=WindowsNodeActivityController(); a.wake(); p.configure_dialog(enabled=True)
        settings=importlib.import_module(p._core_name+'.settings').VoiceSettings(manual=True)
        with patch.object(p._dialog,'worker'), patch.object(p._local,'start') as start, patch('sys.platform','win32'):
            p.start_local(activity=a,settings=settings); start.assert_called_once(); self.assertEqual(a.status()['active_jobs'],0)
        p.stop_local(); self.assertFalse(p._local.status()['running'])

    def test_explicit_separate_wake_runtime(self):
        p=MediaHubVoiceAssistantPlugin(); p.register({'plugin_id':PLUGIN_ID,'plugin_version':'0.1.0','workers':WorkerRegistry()}); self.addCleanup(p.shutdown)
        a=WindowsNodeActivityController(); a.wake(); p.configure_dialog(enabled=True)
        cfg=importlib.import_module(p._core_name+'.settings'); rt=importlib.import_module(p._core_name+'.wake_runtime')
        base=Path.cwd().resolve()/'separate_wake'; spec=rt.stock_model(base,dict.fromkeys(rt.STOCK_FILES,'0'*64),license_accepted=True)
        with patch.object(p._dialog,'worker'), patch.object(type(spec),'verify'), patch.object(rt,'check_layout',return_value='runtime_files_present_unverified') as check, patch.object(rt,'ResidentWakeFactory') as gate, patch.object(p._local,'start') as start, patch('sys.platform','win32'):
            p.start_local(activity=a,settings=cfg.VoiceSettings(wake_word_enabled=True),wake_model=spec,wake_runtime_base=base)
            check.assert_called_once_with(base); gate.assert_called_once_with(base,spec); self.assertIs(start.call_args.kwargs['wake_factory'],gate.return_value); self.assertIs(start.call_args.kwargs['wake_close'],gate.return_value.close)
        self.assertEqual(a.status()['active_jobs'],0)
    def test_manual_rejects_wake_runtime_override(self):
        p=MediaHubVoiceAssistantPlugin(); p.register({'plugin_id':PLUGIN_ID,'plugin_version':'0.1.0','workers':WorkerRegistry()}); self.addCleanup(p.shutdown)
        a=WindowsNodeActivityController(); a.wake(); p.configure_dialog(enabled=True)
        cfg=importlib.import_module(p._core_name+'.settings')
        with patch.object(p._dialog,'worker'), patch('sys.platform','win32'):
            with self.assertRaisesRegex(ValueError,'wake_model_requires_wake_mode'):
                p.start_local(activity=a,settings=cfg.VoiceSettings(manual=True),wake_runtime_base=Path.cwd())
        self.assertEqual(a.status()['active_jobs'],0)
    def test_missing_separate_wake_runtime_refused(self):
        p=MediaHubVoiceAssistantPlugin(); p.register({'plugin_id':PLUGIN_ID,'plugin_version':'0.1.0','workers':WorkerRegistry()}); self.addCleanup(p.shutdown)
        a=WindowsNodeActivityController(); a.wake(); p.configure_dialog(enabled=True)
        cfg=importlib.import_module(p._core_name+'.settings'); rt=importlib.import_module(p._core_name+'.wake_runtime')
        base=Path.cwd().resolve()/'missing_wake'; spec=rt.stock_model(base,dict.fromkeys(rt.STOCK_FILES,'0'*64),license_accepted=True)
        with patch.object(p._dialog,'worker'), patch.object(type(spec),'verify'), patch.object(rt,'check_layout',return_value='voice_venv_missing'), patch.object(p._local,'start') as start, patch('sys.platform','win32'):
            with self.assertRaisesRegex(RuntimeError,'wake_runtime_unavailable'):
                p.start_local(activity=a,settings=cfg.VoiceSettings(wake_word_enabled=True),wake_model=spec,wake_runtime_base=base)
            start.assert_not_called()
        self.assertEqual(a.status()['active_jobs'],0)

    def test_resident_cleanup_after_capture_failure(self):
        a,c,nd,p,s=self.setup_service(Mock(side_effect=RuntimeError('test capture failure')))
        close=Mock(); s.start(a,0,VoiceSettings(wake_word_enabled=True),wake_factory=lambda *_:Mock(),wake_close=close)
        until(lambda:not s.status()['running']); close.assert_called_once(); self.assertEqual(s.status()['last_result'],'failed')
    def test_resident_cleanup_after_idle_stop(self):
        entered=threading.Event()
        def capture(_,**kw):
            entered.set()
            while kw['allowed'](): time.sleep(.005)
            raise CaptureCancelled('stopped')
        a,c,nd,p,s=self.setup_service(capture); close=Mock()
        s.start(a,0,VoiceSettings(wake_word_enabled=True),wake_factory=lambda *_:Mock(),wake_close=close)
        self.assertTrue(entered.wait(2)); s.stop(); close.assert_called_once(); self.assertFalse(s.status()['running'])
    def test_resident_cleanup_failure_blocks_stop(self):
        a,c,nd,p,s=self.setup_service(Mock(side_effect=RuntimeError('capture failure')))
        close=Mock(side_effect=RuntimeError('close failed'))
        s.start(a,0,VoiceSettings(wake_word_enabled=True),wake_factory=lambda *_:Mock(),wake_close=close)
        until(lambda:not s.status()['running']); self.assertTrue(s.status()['cleanup_uncertain'])
        with self.assertRaisesRegex(RuntimeError,'cleanup_uncertain'): s.stop()
        # Test fixture only; production never clears an uncertain release.
        s._fault=False

if __name__=='__main__': unittest.main(verbosity=2)
