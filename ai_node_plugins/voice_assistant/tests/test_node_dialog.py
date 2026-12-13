import base64
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
if __name__ == "__main__" and len(sys.argv) > 1:
    sys.path.insert(0,sys.argv.pop(1))
from windows_compute_node.workers.registry import WorkerRegistry
from mediahub_voice_core.node_dialog import NodeDialog, transcription_quality
from mediahub_voice_core.piper_tts import PcmAudio
from plugin import MediaHubVoiceAssistantPlugin, PLUGIN_ID, DIALOG_JOB

class Tests(unittest.TestCase):
    def setUp(self):
        self.workers = WorkerRegistry()
        self.calls = []
        self.audio = PcmAudio(16000,b'\0\0'*160)
        self.wav = base64.b64encode(self.audio.wav_bytes()).decode()
        self.piper = SimpleNamespace(spec=True,failed=False,synthesize=lambda text:self.audio)
        self.dialog = NodeDialog(self.workers,None,self.piper)
        self.register('mediahub.interaktions_ki','chat',self.chat)
        self.register('mediahub.speech_to_text','speech_to_text',self.speech)
    def register(self, plugin,job,handler,**kw):
        self.workers.register(worker_id=plugin+'.worker',name=plugin,job_types=[job],handler=handler,metadata={'plugin_id':plugin},**kw)
    def chat(self, req):
        self.calls.append(req)
        return {'status':'completed','text':'Antwort'}
    def speech(self,req):
        self.calls.append(req)
        self.path=Path(req['payload']['input'])
        self.assertEqual(self.path.read_bytes(),self.audio.wav_bytes())
        return {'status':'completed','transcription':{'text':'Frage'}}
    def test_text(self):
        self.assertEqual(self.dialog.run({'text':'Frage'},'1')['answer'],'Antwort')
        self.assertEqual(len(self.calls),1)
    def test_audio_tts(self):
        result=self.dialog.run({'audio_wav_b64':self.wav,'tts':True},'1')
        self.assertEqual(result['audio_wav_b64'],self.wav)
        self.assertFalse(result['played'])
        self.assertFalse(self.path.exists())
        self.assertEqual([x['job_type'] for x in self.calls],['speech_to_text','chat'])
    def test_wrong_payload(self):
        for p in ({'input':'C:/secret'},{'text':'x','tts':1},{'text':'x','audio_wav_b64':self.wav},{'text':'x','tools':[]}):
            with self.assertRaises(ValueError): self.dialog.run(p,'1')
        self.assertFalse(self.calls)
    def test_bad_audio(self):
        with self.assertRaises(ValueError): self.dialog.run({'audio_wav_b64':'AAAA'},'1')
        self.assertFalse(self.calls)
    def test_missing_chat(self):
        self.workers.unregister('mediahub.interaktions_ki.worker')
        with self.assertRaises(RuntimeError): self.dialog.run({'audio_wav_b64':self.wav},'1')
        self.assertFalse(self.calls)
    def test_wrong_worker(self):
        self.workers.unregister('mediahub.interaktions_ki.worker')
        self.register('other','chat',self.chat)
        with self.assertRaises(RuntimeError): self.dialog.run({'text':'x'},'1')
        self.assertFalse(self.calls)
    def test_empty(self):
        self.register('mediahub.speech_to_text','speech_to_text',lambda r:{'status':'completed','transcription':{'text':''}})
        self.assertEqual(self.dialog.run({'audio_wav_b64':self.wav},'1')['answer'],'')
        self.assertFalse(self.calls)
    def test_no_tools(self):
        self.register('mediahub.interaktions_ki','chat',lambda r:{'status':'completed','text':'x','tool_calls':[{}]})
        with self.assertRaises(RuntimeError): self.dialog.run({'text':'x'},'1')
    def test_unconfigured_tts(self):
        self.piper.spec=None
        with self.assertRaises(RuntimeError): self.dialog.run({'text':'x','tts':True},'1')
        self.assertFalse(self.calls)
    def test_default_medium_and_local_model(self):
        self.dialog.run({'audio_wav_b64':self.wav},'1')
        self.assertEqual(self.calls[0]['payload']['options']['model'],'medium')
        self.dialog.speech_model='large-v3-turbo'; self.calls.clear()
        self.dialog.run({'audio_wav_b64':self.wav},'2')
        self.assertEqual(self.calls[0]['payload']['options']['model'],'large-v3-turbo')
    def test_local_configuration_and_reject_payload_override(self):
        p=MediaHubVoiceAssistantPlugin(); p.register({'plugin_id':PLUGIN_ID,'plugin_version':'0.1.0','workers':self.workers})
        self.addCleanup(p.shutdown)
        p.configure_dialog(enabled=True,speech_model='small')
        self.assertEqual(p._dialog.speech_model,'small')
        with self.assertRaises(ValueError): p.configure_dialog(enabled=True,speech_model='../bad')
        self.assertEqual(p._dialog.speech_model,'small')
        with self.assertRaises(ValueError): p.handle({'job_type':DIALOG_JOB,'job_id':'x','payload':{'text':'Frage','speech_model':'medium'}})
    def test_voice_defaults_and_overrides(self):
        from unittest.mock import Mock
        p=MediaHubVoiceAssistantPlugin(); p.register({'plugin_id':PLUGIN_ID,'plugin_version':'0.1.0','workers':self.workers})
        self.addCleanup(p.shutdown)
        p._piper=Mock(); spec=SimpleNamespace(voice_id='jarvis-high')
        p.configure_dialog(enabled=True,spec=spec)
        kw=p._piper.configure.call_args.kwargs
        self.assertEqual(kw['backend'],'cpu')
        self.assertEqual((kw['tts_settings'].speed,kw['tts_settings'].volume,kw['tts_settings'].noise_factor,kw['tts_settings'].rhythm_factor),(.9,.9,.5,.5))
        p.configure_dialog(enabled=True,spec=spec,backend='cuda',tts_settings='explicit')
        self.assertEqual(p._piper.configure.call_args.kwargs,{'backend':'cuda','tts_settings':'explicit'})
    def test_local_retention_keyword_only(self):
        seen=[]
        def speech(req, **kw):
            seen.append((req,kw)); return self.speech(req)
        def chat(req, **kw):
            seen.append((req,kw)); return self.chat(req)
        self.register('mediahub.speech_to_text','speech_to_text',speech)
        self.register('mediahub.interaktions_ki','chat',chat)
        self.dialog.transcribe(self.audio.wav_bytes(),'x',local=True)
        self.dialog.answer('Frage','x',local=True)
        self.assertEqual([kw for req,kw in seen],[{'local_idle_seconds':300}]*2)
        self.assertTrue(all('local_idle_seconds' not in req['payload'] for req,kw in seen))
        seen.clear(); self.dialog.run({'audio_wav_b64':self.wav},'x')
        self.assertEqual([kw for req,kw in seen],[{},{}])
    def test_local_prompt_and_public_prompt_separate(self):
        seen=[]
        self.register('mediahub.interaktions_ki','chat',lambda req,**kw:(seen.append(req['payload']) or {'status':'completed','text':'Antwort'}))
        self.dialog.answer('Die vier Minuten hat eine Stunde.','x',local=True)
        self.dialog.answer('Frage','x')
        p=seen[0]; self.assertEqual(p['temperature'],.2)
        self.assertEqual(p['messages'][1],{'role':'user','content':'Die vier Minuten hat eine Stunde.'})
        self.assertEqual(p['messages'][0]['role'],'system'); self.assertIn('frage kurz nach',p['messages'][0]['content'])
        self.assertNotIn('tools',p)
        self.assertEqual(seen[1],{'prompt':'Frage','max_tokens':256})
    def test_confidence_optional_and_conservative(self):
        for trans in ({'text':'Frage'},{'segments':[]},{'segments':[{'text':'Frage'}]},{'segments':[{'text':'Frage','avg_logprob':float('nan')}]},{'segments':[{'text':'Frage','avg_logprob':True}]}):
            self.assertEqual(transcription_quality(trans)['state'],'unavailable')
        self.assertEqual(transcription_quality({'segments':[{'text':'a','avg_logprob':-1.3},{'text':'b','avg_logprob':-0.4}]})['state'],'not_flagged')
        self.assertEqual(transcription_quality({'segments':[{'text':'a','avg_logprob':-1.3},{'text':'b','avg_logprob':-1.2}]})['state'],'low')
    def test_low_confidence_only_local(self):
        self.register('mediahub.speech_to_text','speech_to_text',lambda req,**kw:{'status':'completed','transcription':{'text':'Frage','segments':[{'text':'Frage','avg_logprob':-1.5}]}})
        self.assertEqual(self.dialog.transcribe(self.audio.wav_bytes(),'x',local=True),'')
        self.assertEqual(self.dialog.transcribe(self.audio.wav_bytes(),'x'),'Frage')
    def test_missing_confidence_keeps_text(self):
        self.register('mediahub.speech_to_text','speech_to_text',lambda req,**kw:{'status':'completed','transcription':{'text':'Frage'}})
        self.assertEqual(self.dialog.transcribe(self.audio.wav_bytes(),'x',local=True),'Frage')
    def test_quality_option_local_only(self):
        seen=[]
        self.register('mediahub.speech_to_text','speech_to_text',lambda req,**kw:(seen.append(req['payload']['options']) or {'status':'completed','transcription':{'text':'Frage'}}))
        self.dialog.transcribe(self.audio.wav_bytes(),'x',local=True)
        self.dialog.transcribe(self.audio.wav_bytes(),'x')
        self.assertIs(seen[0]['quality_evidence'],True)
        self.assertNotIn('quality_evidence',seen[1])

    def test_quality_combined_evidence(self):
        for extra in ({'no_speech_prob':0.9},{'compression_ratio':3.0}):
            seg={'text':'Frage','avg_logprob':-0.8,**extra}
            self.assertEqual(transcription_quality({'segments':[seg]})['state'],'low')
            seg['avg_logprob']=-0.2
            self.assertEqual(transcription_quality({'segments':[seg]})['state'],'not_flagged')
        self.assertEqual(transcription_quality({'segments':[{'text':'Frage','avg_logprob':-0.8,'no_speech_prob':0.9},{'text':'klar','avg_logprob':-0.2}]})['state'],'not_flagged')

    def test_word_quality_evidence_not_blanket_rejection(self):
        result=transcription_quality({'segments':[{'text':'Frage','avg_logprob':-0.2,'words':[{'word':'Frage','probability':0.2},{'word':'klar','probability':0.95},{'word':'unbekannt','probability':float('nan')}]}]})
        self.assertEqual(result['state'],'not_flagged')
        self.assertEqual((result['words_scored'],result['words_below_0_5'],result['word_probability_min']),(2,1,0.2))

    def test_local_retention_config_and_validation(self):
        p=MediaHubVoiceAssistantPlugin(); p.register({'plugin_id':PLUGIN_ID,'plugin_version':'0.1.0','workers':self.workers})
        self.addCleanup(p.shutdown)
        p.configure_dialog(enabled=True,speech_idle_seconds=120,chat_idle_seconds=600)
        self.assertEqual((p._dialog.speech_idle_seconds,p._dialog.chat_idle_seconds),(120,600))
        for bad in (True,9,3601,'300',float('nan')):
            with self.assertRaises(ValueError): p.configure_dialog(enabled=True,speech_idle_seconds=bad)
            with self.assertRaises(ValueError): p.configure_dialog(enabled=True,chat_idle_seconds=bad)
        self.assertEqual((p._dialog.speech_idle_seconds,p._dialog.chat_idle_seconds),(120,600))
        with self.assertRaises(ValueError): p.handle({'job_type':DIALOG_JOB,'job_id':'x','payload':{'text':'Frage','speech_idle_seconds':120}})
    def test_entrypoint_opt_in(self):
        p=MediaHubVoiceAssistantPlugin()
        p.register({'plugin_id':PLUGIN_ID,'plugin_version':'0.1.0','workers':self.workers})
        self.addCleanup(p.shutdown)
        req={'job_type':DIALOG_JOB,'job_id':'x','payload':{'text':'Frage'}}
        with self.assertRaises(RuntimeError): p.handle(req)
        p.configure_dialog(enabled=True)
        self.assertEqual(p.handle(req)['answer'],'Antwort')
        p.sleep()
        with self.assertRaises(RuntimeError): p.handle(req)
        p.wake()
        self.assertEqual(p.handle(req)['answer'],'Antwort')
        p.shutdown()
        with self.assertRaises(RuntimeError): p.handle(req)

if __name__=='__main__': unittest.main()
