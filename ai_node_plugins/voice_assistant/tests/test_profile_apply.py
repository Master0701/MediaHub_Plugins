import importlib
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from dataclasses import asdict, replace
from types import SimpleNamespace
from unittest.mock import Mock, patch

VOICE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(VOICE))
if __name__ == "__main__" and len(sys.argv) > 1:
    sys.path.insert(0,sys.argv.pop(1))
from windows_compute_node.workers.registry import WorkerRegistry
from plugin import MediaHubVoiceAssistantPlugin, PLUGIN_ID, DIALOG_JOB


def load(name, file):
    spec=importlib.util.spec_from_file_location(name,file)
    m=importlib.util.module_from_spec(spec); sys.modules[name]=m
    sys.path.insert(0,str(file.parent))
    try: spec.loader.exec_module(m)
    finally: sys.path.pop(0)
    return m

SPEECH=load('_va_profile_speech',VOICE.parent/'speech_to_text/plugin.py')
CHAT=load('_va_profile_chat',VOICE.parent/'interaktions_ki/plugin.py')
ENGINE=load('_va_profile_engine',VOICE.parent/'speech_to_text/engine.py')

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'profile.json'; self.w=WorkerRegistry()
        self.speech=Mock(return_value={'status':'completed','transcription':{'text':'Frage'}})
        self.speech.voice_profile_check.return_value={'backend':'cpu','inference_verified':False}
        self.chat=Mock(return_value={'status':'completed','text':'Antwort'})
        self.chat.voice_profile_check.return_value={'backend':'cuda','context_tokens':4096,'inference_verified':False}
        for p,j,h in [('mediahub.speech_to_text','speech_to_text',self.speech),('mediahub.interaktions_ki','chat',self.chat)]:
            self.w.register(worker_id=p+'.worker',name=p,job_types=[j],handler=h,metadata={'plugin_id':p})
        self.p=MediaHubVoiceAssistantPlugin(); self.p.register({'plugin_id':PLUGIN_ID,'plugin_version':'0.1.0','workers':self.w});self.addCleanup(self.p.shutdown)
        self.module=importlib.import_module(self.p._core_name+'.voice_profile')
        self.profile=self.module.VoiceProfile(enabled=True,tts_enabled=False,speech_model='small',speech_backend='cpu',speech_idle_seconds=45,chat_idle_seconds=70)
        self.module.save_profile(self.path,self.profile)
    def apply(self,**kw): return self.p.local_profile_apply(self.path,expected=asdict(self.profile),**kw)
    def test_apply_no_activation(self):
        before=self.path.read_bytes(); result=self.apply();self.assertTrue(result['applied']); self.assertFalse(result['capture_started']);self.assertFalse(result['inference_verified']);self.assertEqual(before,self.path.read_bytes())
        self.assertFalse(self.p._local.status()['running']);self.assertFalse(self.p._dialog_enabled);self.speech.assert_not_called();self.chat.assert_not_called()
    def test_local_policy_and_public_unchanged(self):
        self.apply(); d=self.p._dialog;d.transcribe(b'raw','1',local=True);r=self.speech.call_args
        self.assertEqual(r.args[0]['execution'],{'mode':'cpu'});self.assertEqual(r.args[0]['payload']['options']['model'],'small');self.assertTrue(r.args[0]['payload']['options']['local_files_only']);self.assertEqual(r.kwargs['local_idle_seconds'],45)
        d.answer('Frage','2',local=True);self.assertEqual(self.chat.call_args.kwargs,{'local_idle_seconds':70,'local_voice_profile':('cuda',4096)})
        d.transcribe(b'raw','3');r=self.speech.call_args;self.assertEqual(r.args[0]['payload']['options']['model'],'medium');self.assertNotIn('local_files_only',r.args[0]['payload']['options']);self.assertEqual(r.kwargs,{})
        d.answer('Frage','4');self.assertEqual(self.chat.call_args.kwargs,{})
    def test_stale(self):
        self.apply();self.module.save_profile(self.path,replace(self.profile,speech_model='medium'));self.assertRaises(RuntimeError,self.apply);self.assertIsNone(self.p._dialog.local_profile)
    def test_disabled(self):
        self.profile=replace(self.profile,enabled=False);self.module.save_profile(self.path,self.profile);self.assertFalse(self.apply()['applied']);self.speech.voice_profile_check.assert_not_called()
    def test_missing_provider(self):
        self.w.unregister('mediahub.interaktions_ki.worker');self.assertRaises(RuntimeError,self.apply);self.assertIsNone(self.p._applied_profile)
    def test_chat_mismatch(self):
        self.chat.voice_profile_check.side_effect=RuntimeError('mismatch');self.assertRaises(RuntimeError,self.apply);self.assertIsNone(self.p._applied_profile)
    def test_public_dialog_busy(self):
        self.p.configure_dialog(enabled=True);self.assertRaises(RuntimeError,self.apply)
        self.p.configure_dialog(enabled=False);self.p._dialog_lock.acquire()
        try: self.assertRaises(RuntimeError,self.apply)
        finally:self.p._dialog_lock.release()
    def test_save_invalidates(self):
        self.apply();self.p.local_profile_save(self.path,asdict(replace(self.profile,speech_model='medium')),expected=asdict(self.profile));self.assertIsNone(self.p._applied_profile)
    def test_piper_settings(self):
        self.profile=replace(self.profile,tts_enabled=True);self.module.save_profile(self.path,self.profile);self.p._piper=Mock(); self.p._piper.cuda=None
        rt=importlib.import_module(self.p._core_name+'.wake_runtime')
        with patch.object(rt,'check_layout',return_value='runtime_files_present_unverified'):
            self.assertRaises(RuntimeError,self.apply)
            result=self.apply(voice_spec=SimpleNamespace(voice_id='jarvis-high'))
        self.assertEqual(result['piper'],'cpu_candidate');self.assertEqual(self.p._piper.configure.call_args.kwargs['tts_settings'],self.profile.tts);self.p._piper.synthesize.assert_not_called()
    def test_speech_selector(self):
        h=SPEECH.create_handler({'resource_manager':object(),'capabilities':{'accelerators':[{'kind':'gpu','backend_family':'cuda','available':True}]}})
        with patch.object(SPEECH,'inspect_runtime',return_value={'ready':True}),patch.object(SPEECH,'inspect_cuda_runtime',return_value={'ready':True}):
            self.assertEqual(h.voice_profile_check('cpu')['backend'],'cpu'); self.assertEqual(h.voice_profile_check('cuda')['backend'],'cuda')
        with patch.object(SPEECH,'inspect_runtime',return_value={'ready':False}):self.assertRaises(RuntimeError,h.voice_profile_check,'cpu')
    def test_chat_config(self):
        h=CHAT.create_handler({'plugin_path':Path(self.tmp.name)/'plugins'/'mediahub.interaktions_ki','resource_manager':object()})
        root=Path(self.tmp.name)
        for mode in ('cpu','cuda'):
            binary, model=CHAT.select_profile.__globals__['standard']._paths(mode,root)
            binary.parent.mkdir(parents=True,exist_ok=True);binary.write_bytes(b'exe')
            model.parent.mkdir(parents=True,exist_ok=True);model.write_bytes(b'gguf')
        standard=CHAT.select_profile.__globals__['standard']
        with patch.object(standard,'configured_mode',return_value='cuda'),patch.object(standard,'configured_context_tokens',return_value=4096):
            self.assertTrue(h.voice_profile_check('auto',4096)['shared_standard'])
            self.assertFalse(h.voice_profile_check('cpu',4096)['shared_standard'])
            self.assertFalse(h.voice_profile_check('cuda',8192)['shared_standard'])
            self.assertEqual(h.voice_profile_check('cuda',8192)['context_tokens'],8192)
        with patch.object(standard,'configured_mode',return_value='cpu'):
            self.assertEqual(h.voice_profile_check('cpu',4096)['backend'],'cpu')
    def test_local_only_fresh_load(self):
        ENGINE.clear_model_cache();self.addCleanup(ENGINE.clear_model_cache);factory=Mock()
        a=ENGINE._get_model(factory,'medium','cpu','int8',4,True,True);self.assertTrue(factory.call_args.kwargs['local_files_only']);self.assertIs(a,ENGINE._get_model(factory,'medium','cpu','int8',4,True));self.assertEqual(factory.call_count,1)
        ENGINE.clear_model_cache();ENGINE._get_model(factory,'medium','cpu','int8',4,True);self.assertNotIn('local_files_only',factory.call_args.kwargs)
    def test_sleep_invalidates(self):
        self.apply();self.p.sleep();self.assertIsNone(self.p._applied_profile);self.p.wake();self.assertFalse(self.p._local.status()['running'])
    def test_public_enable_remains_explicit(self):
        self.apply();self.assertRaises(RuntimeError,self.p.handle,{'job_type':DIALOG_JOB,'job_id':'x','payload':{'text':'Hallo'}})

    def activate(self, mode='manual', **kwargs):
        activity=kwargs.pop('activity',None) or Mock()
        activity.try_begin_local_job.return_value=True if not kwargs.pop('deny',False) else False
        self.activity=activity
        expected=kwargs.pop('expected',asdict(self.profile))
        with patch.object(sys,'platform','win32'), patch.object(self.p,'local_profile_devices',return_value=[{'id':7,'name':'Test Mic'}]):
            return self.p.local_profile_start(self.path,mode,expected=expected,activity=activity,**kwargs)

    def test_profile_manual_start(self):
        self.profile=replace(self.profile,microphone_name='Test Mic');self.module.save_profile(self.path,self.profile)
        with patch.object(self.p._local,'start') as start:
            r=self.activate();self.assertTrue(r['accepted']);self.assertFalse(r['capture_verified']);self.assertFalse(r['inference_verified'])
            args=start.call_args.args;self.assertEqual(args[1],7);self.assertTrue(args[2].manual);self.assertFalse(args[2].wake_word_enabled)
            self.assertEqual(start.call_args.kwargs['capture_settings'],self.profile.capture)
        self.assertEqual(self.p._dialog.local_profile,self.profile);self.assertFalse(self.p._dialog_enabled)
        self.assertRaises(RuntimeError,self.p.handle,{'job_type':DIALOG_JOB,'job_id':'x','payload':{'text':'Hallo'}})
        self.activity.end_job.assert_called_once();self.speech.assert_not_called();self.chat.assert_not_called()

    def test_profile_start_denied_lifecycle(self):
        with patch.object(self.p._local,'start') as start:
            self.assertRaisesRegex(RuntimeError,'not_awake',self.activate,deny=True);start.assert_not_called()
        self.activity.end_job.assert_not_called();self.assertIsNone(self.p._applied_profile)

    def test_profile_start_stale(self):
        with patch.object(self.p._local,'start') as start:
            self.assertRaisesRegex(RuntimeError,'profile_changed',self.activate,expected={});start.assert_not_called()
        self.activity.end_job.assert_called_once();self.speech.voice_profile_check.assert_not_called()

    def test_profile_start_disabled_and_disallowed(self):
        with patch.object(self.p._local,'start') as start:
            for profile in (replace(self.profile,enabled=False),replace(self.profile,manual_allowed=False)):
                self.profile=profile;self.module.save_profile(self.path,profile)
                self.assertRaisesRegex(ValueError,'activation_not_allowed',self.activate)
                self.activity.end_job.assert_called_once()
            start.assert_not_called()
        self.speech.voice_profile_check.assert_not_called()

    def test_profile_start_public_dialog_enabled(self):
        self.p.configure_dialog(enabled=True)
        with patch.object(self.p._local,'start') as start:
            self.assertRaisesRegex(RuntimeError,'idle_local_only',self.activate);start.assert_not_called()
        self.activity.end_job.assert_called_once();self.assertTrue(self.p._dialog_enabled)

    def test_profile_start_missing_microphone(self):
        self.profile=replace(self.profile,microphone_name='Missing');self.module.save_profile(self.path,self.profile)
        with patch.object(self.p._local,'start') as start:
            self.assertRaisesRegex(ValueError,'microphone_missing',self.activate);start.assert_not_called()
        self.speech.voice_profile_check.assert_not_called()

    def test_profile_start_provider_failure(self):
        self.chat.voice_profile_check.side_effect=RuntimeError('profile_unavailable')
        with patch.object(self.p._local,'start') as start:
            self.assertRaisesRegex(RuntimeError,'profile_unavailable',self.activate);start.assert_not_called()
        self.assertIsNone(self.p._dialog.local_profile);self.activity.end_job.assert_called_once()

    def test_profile_start_launch_failure(self):
        with patch.object(self.p._local,'start',side_effect=RuntimeError('start_failed')):
            self.assertRaisesRegex(RuntimeError,'start_failed',self.activate)
        self.assertIsNone(self.p._applied_profile);self.assertIsNone(self.p._dialog.local_profile);self.activity.end_job.assert_called_once()

    def test_profile_wake_requires_reviewed_model(self):
        with patch.object(self.p._local,'start') as start:
            self.assertRaisesRegex(ValueError,'reviewed_wake_model_required',self.activate,'wake');start.assert_not_called()
        self.speech.voice_profile_check.assert_not_called()

    def test_profile_wake_start(self):
        runtime=importlib.import_module(self.p._core_name+'.wake_runtime')
        model=runtime.stock_model(Path(self.tmp.name),{n:'0'*64 for n in runtime.STOCK_FILES},license_accepted=True)
        with patch.object(type(model),'verify'),patch.object(runtime,'check_layout',return_value='runtime_files_present_unverified'),patch.object(runtime,'ResidentWakeFactory') as factory,patch.object(self.p._local,'start') as start:
            r=self.activate('wake',wake_model=model,wake_runtime_base=Path(self.tmp.name));self.assertTrue(r['accepted'])
            self.assertTrue(start.call_args.args[2].wake_word_enabled);self.assertFalse(start.call_args.args[2].manual)
            self.assertIs(start.call_args.kwargs['wake_factory'],factory.return_value)
            self.assertIs(start.call_args.kwargs['wake_close'],factory.return_value.close)
        self.assertFalse(self.p._dialog_enabled);self.activity.end_job.assert_called_once()

    def test_profile_wake_wrong_phrase(self):
        runtime=importlib.import_module(self.p._core_name+'.wake_runtime')
        model=runtime.stock_model(Path(self.tmp.name),{n:'0'*64 for n in runtime.STOCK_FILES},license_accepted=True)
        self.profile=replace(self.profile,wake_word='Computer');self.module.save_profile(self.path,self.profile)
        with patch.object(self.p._local,'start') as start:
            self.assertRaisesRegex(ValueError,'wake_model_mismatch',self.activate,'wake',wake_model=model);start.assert_not_called()
        self.assertIsNone(self.p._applied_profile)

    def test_profile_running_refuses_start_and_save(self):
        with patch.object(self.p._local,'status',return_value={'running':True,'cleanup_uncertain':False}),patch.object(self.p._local,'start') as start:
            self.assertRaisesRegex(RuntimeError,'stop_voice_first',self.activate)
            self.assertRaisesRegex(RuntimeError,'vor dem Speichern',self.p.local_profile_save,self.path,asdict(self.profile),expected=asdict(self.profile));start.assert_not_called()
        self.activity.end_job.assert_called_once()

    def test_profile_cleanup_uncertain_refuses_start(self):
        with patch.object(self.p._local,'status',return_value={'running':False,'cleanup_uncertain':True}),patch.object(self.p._local,'start') as start:
            self.assertRaisesRegex(RuntimeError,'stop_voice_first',self.activate);start.assert_not_called()
        self.activity.end_job.assert_called_once()

if __name__=='__main__':unittest.main(verbosity=2)
