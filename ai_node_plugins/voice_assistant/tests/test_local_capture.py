import unittest, struct
from unittest.mock import Mock
from mediahub_voice_core.capture import CaptureSettings, SpeechEnd, ContinuousCapture, FRAME
from mediahub_voice_core.utterance import TranscriptPolicy, CLARIFICATION
from mediahub_voice_core.voice_control import VoiceController, Phase
from mediahub_voice_core.settings import VoiceSettings, ProviderAvailability
from mediahub_voice_core.dialog import Dialog
from mediahub_voice_core.local_session import LocalSession
from mediahub_voice_core import windows_capture as win

quiet=struct.pack('<1600h',*([5]*1600))
loud=struct.pack('<1600h',*([1500,-1500]*800))

class Tests(unittest.TestCase):
    def test_wake_warmup_before_open(self):
        from unittest.mock import patch
        events=[]; gate=Mock(); ticket=object(); api=Mock()
        gate.feed.side_effect=lambda t,pcm: (events.append('score'),self.assertIs(t,ticket),self.assertEqual(pcm,bytes(2560)),False)[-1]
        def record(*args): events.append('open'); return b'pcm',{}
        with patch.object(win,'_record_continuous',side_effect=record):
            self.assertEqual(win.capture_microphone(0,allowed=lambda:True,notify=events.append,wake_gate=gate,ticket=ticket,api=api),(b'pcm',{}))
        self.assertEqual(events,['wake_preparing','score','wake_prepared','open'])
    def test_warmup_failure_never_opens(self):
        from unittest.mock import patch
        gate=Mock(); gate.feed.side_effect=RuntimeError('load failure'); api=Mock()
        with patch.object(win,'_record_continuous') as record:
            with self.assertRaisesRegex(RuntimeError,'load failure'):
                win.capture_microphone(0,allowed=lambda:True,wake_gate=gate,ticket=object(),api=api)
            record.assert_not_called(); self.assertFalse(api.mock_calls)
    def test_warmup_cancel_never_opens(self):
        from unittest.mock import patch
        gate=Mock(); live=[True]; api=Mock()
        def score(*args): live[0]=False; return False
        gate.feed.side_effect=score
        with patch.object(win,'_record_continuous') as record:
            with self.assertRaises(win.CaptureCancelled):
                win.capture_microphone(0,allowed=lambda:live[0],wake_gate=gate,ticket=object(),api=api)
            record.assert_not_called(); self.assertFalse(api.mock_calls)
    def test_warmup_activation_never_opens(self):
        from unittest.mock import patch
        gate=Mock(); gate.feed.return_value=True; api=Mock()
        with patch.object(win,'_record_continuous') as record:
            with self.assertRaisesRegex(RuntimeError,'unexpected activation'):
                win.capture_microphone(0,allowed=lambda:True,wake_gate=gate,ticket=object(),api=api)
            record.assert_not_called(); self.assertFalse(api.mock_calls)
    def test_bounds(self):
        for kw in ({'minimum_rms':True},{'minimum_rms':0},{'noise_multiplier':float('nan')},{'silence_frames':31},{'max_frames':221}):
            with self.assertRaises(ValueError): CaptureSettings(**kw)
    def test_manual_end(self):
        d=SpeechEnd(CaptureSettings(silence_frames=5))
        for _ in range(8): d.feed(quiet)
        for _ in range(7): d.feed(loud)
        for _ in range(5): event=d.feed(quiet)
        self.assertEqual(event,'done'); self.assertEqual(d.result(),loud*7+quiet*5)
    def test_manual_rejects_short_transient(self):
        d=SpeechEnd()
        for _ in range(8): d.feed(quiet)
        for _ in range(3): d.feed(loud)
        for _ in range(12): event=d.feed(quiet)
        self.assertIsNone(event); self.assertEqual(d.frames,[])
        for _ in range(6): d.feed(loud)
        for _ in range(12): event=d.feed(quiet)
        self.assertEqual(event,'done'); self.assertEqual(d.voiced,6)
    def test_manual_minimum_configurable(self):
        for bad in (2,11,True):
            with self.assertRaises(ValueError): CaptureSettings(minimum_voiced_frames=bad)
        d=SpeechEnd(CaptureSettings(minimum_voiced_frames=3))
        for _ in range(8): d.feed(quiet)
        for _ in range(3): d.feed(loud)
        for _ in range(12): event=d.feed(quiet)
        self.assertEqual(event,'done')
    def test_manual_pre_roll_preserves_quiet_onset(self):
        d=SpeechEnd()
        for _ in range(8): d.feed(quiet)
        weak=struct.pack('<1600h',*([70,-70]*800))
        for b in [quiet]*20+[weak]*8+[loud]*6+[quiet]*12: d.feed(b)
        self.assertIn(weak*8,d.result())
        self.assertEqual(d.pre_count,15)
        self.assertEqual(d.voiced,6)
        self.assertTrue(d.result().endswith(quiet*5))
    def test_manual_pre_roll_bounded_and_configurable(self):
        d=SpeechEnd(CaptureSettings(manual_pre_frames=10,manual_tail_frames=2))
        for _ in range(8): d.feed(quiet)
        for _ in range(60): d.feed(quiet)
        self.assertEqual(len(d.pre),10)
        for _ in range(6): d.feed(loud)
        for _ in range(12): d.feed(quiet)
        self.assertEqual(d.pre_count,10)
        self.assertEqual(d.result(),quiet*8+loud*6+quiet*2)
    def test_manual_padding_validation(self):
        for kw in ({'manual_pre_frames':4},{'manual_pre_frames':31},{'manual_tail_frames':-1},{'manual_tail_frames':11},{'manual_tail_frames':True}):
            with self.assertRaises(ValueError): CaptureSettings(**kw)
    def test_manual_no_speech(self):
        d=SpeechEnd()
        for _ in range(108): d.feed(quiet)
        with self.assertRaises(RuntimeError): d.result()
    def test_continuous_order(self):
        c=ContinuousCapture(); score=Mock(side_effect=[False]*39+[True]); blocks=[struct.pack('<1600h',*([200+i]*1600)) for i in range(36)]
        for _ in range(8): c.feed(quiet,score)
        for i,b in enumerate(blocks):
            if c.feed(b,score)=='wake': break
        self.assertEqual(i,31); self.assertEqual(c.frames,blocks[2:32]); self.assertEqual(c.pre_count,30)
        for b in blocks[32:]: c.feed(b,score)
        for _ in range(12): event=c.feed(quiet,score)
        self.assertEqual(event,'done'); self.assertEqual(c.result(),b''.join(blocks[2:])+quiet*3); self.assertEqual(score.call_count,40)
    def test_bounded_capture(self):
        c=ContinuousCapture(CaptureSettings(max_frames=50))
        for _ in range(8): c.feed(quiet,lambda _:False)
        c.feed(loud,lambda _:True)
        for _ in range(50): event=c.feed(loud,lambda _:self.fail('scored after trigger'))
        self.assertEqual(event,'done'); self.assertEqual(c.reason,'max_duration'); self.assertLessEqual(len(c.result()),80*FRAME)
        with self.assertRaises(RuntimeError): c.feed(loud,lambda _:False)
    def test_invalid_frame(self):
        for cls in (SpeechEnd,ContinuousCapture):
            d=cls(); args=() if cls is SpeechEnd else (lambda _:False,)
            with self.assertRaises(RuntimeError): d.feed(b'',*args)
    def test_prefix(self):
        p=TranscriptPolicy(wake_confirmed=True)
        self.assertEqual(p('Hey, Jarvis! Wie geht es dir?'),'Wie geht es dir?')
        self.assertEqual(p('Hey Javis, Wie viele Stunden?'),'Wie viele Stunden?')
        self.assertEqual(p('Hey Jervis, Wie viele Stunden?'),'Wie viele Stunden?')
        self.assertEqual(TranscriptPolicy()('Hey Jervis, Hallo'),'Hey Jervis, Hallo')
        self.assertIsNone(p('Hey Jervison Hallo'))
        for t in ('Hey Jarvis.','Hey Jarvison hi','Ich sage Hey Jarvis','Wie viele Tage?',''):
            self.assertIsNone(p(t))
    def test_fuzzy_confirmed_stock_prefix(self):
        p=TranscriptPolicy(wake_confirmed=True)
        for text in ('Hey, Davis, wie viele Stunden hat ein Tag?', 'HEY JERVIS: wie viele Stunden hat ein Tag?', 'Hey Javis - wie viele Stunden hat ein Tag?', 'Hey Jarviz! wie viele Stunden hat ein Tag?'):
            self.assertEqual(p(text),'wie viele Stunden hat ein Tag?')
        for text in ('Hey Davis!', 'Hey danke, wie viele Stunden?', 'Hey David, Test', 'Hey Jarvison, Test', 'Wie viele Stunden?', 'Ich sage Hey Davis, Test'):
            self.assertIsNone(p(text))
    def test_fuzzy_never_manual_or_custom(self):
        text='Hey, Davis, wie viele Stunden hat ein Tag?'
        self.assertEqual(TranscriptPolicy()(text),text)
        self.assertIsNone(TranscriptPolicy('Hallo Computer',True)(text))
        self.assertIsNone(TranscriptPolicy('Hallo Computer',True)('Hallo Computar, Test'))
    def test_fuzzy_wake_session(self):
        result,c,chat,synth=self.session('Hey, Davis, wie viele Stunden hat ein Tag?')
        self.assertEqual(result,'played'); chat.assert_called_once_with('wie viele Stunden hat ein Tag?')
    def test_manual_and_custom(self):
        p=TranscriptPolicy(); self.assertEqual(p('Hey Javis Hallo'),'Hey Javis Hallo'); self.assertEqual(p('Hey Jarvis, Hallo'),'Hallo')
        self.assertEqual(p('Wie viele Tage?'),'Wie viele Tage?'); self.assertIsNone(p('...'))
        p=TranscriptPolicy('Hallo Computer',True); self.assertEqual(p('Hallo Computer, Test'),'Test'); self.assertIsNone(p('Hey Jarvis, Test'))
    def test_no_authorization_no_open(self):
        api=Mock()
        with self.assertRaises(RuntimeError): win.capture_microphone(0,allowed=lambda:False,api=api)
        self.assertFalse(api.mock_calls)
    def session(self, text, wake=True, closed=True, tts=True):
        c=VoiceController(); c.set_availability(ProviderAvailability(True,True,True,True,True)); c.configure(VoiceSettings(manual=not wake,wake_word_enabled=wake,tts_enabled=tts))
        chat=Mock(return_value='Antwort'); synth=Mock(return_value=b'pcm'); gate=Mock()
        def play(_):
            self.assertFalse(d.capture_allowed(c.snapshot().ticket)); self.assertEqual(c.snapshot().ticket.phase,Phase.SPEAKING)
            if wake: gate.close.assert_called_once()
        d=Dialog(c,transcribe=lambda _:text,chat=chat,synthesize=synth,playback=play)
        def capture(device,**kw):
            self.assertTrue(kw['allowed']())
            if wake: self.assertTrue(c.wake_detected(kw['ticket'])); self.assertTrue(kw['allowed']())
            return b'audio',{'microphone_closed':closed,'detected':wake}
        local=LocalSession(d,capture=capture)
        result=local.turn(0,wake_factory=(lambda *_:gate) if wake else None)
        return result,c,chat,synth
    def test_wake_session(self):
        r,c,chat,synth=self.session('Hey Javis, Wie viele Tage?'); self.assertEqual(r,'played'); chat.assert_called_once_with('Wie viele Tage?'); self.assertEqual(c.snapshot().ticket.phase,Phase.ARMED)
    def test_clarify_without_chat(self):
        r,c,chat,synth=self.session('unbekannt'); self.assertEqual(r,'clarification_played'); chat.assert_not_called(); synth.assert_called_once_with(CLARIFICATION); self.assertEqual(c.snapshot().ticket.phase,Phase.ARMED)
    def test_empty_manual(self):
        r,c,chat,synth=self.session('',wake=False); self.assertEqual(r,'clarification_played'); chat.assert_not_called(); synth.assert_called_once_with(CLARIFICATION)
    def test_unconfirmed_closure(self):
        r,c,chat,synth=self.session('Hey Jarvis, Test',closed=False); self.assertEqual(r,'capture_unconfirmed'); chat.assert_not_called(); synth.assert_not_called(); self.assertEqual(c.snapshot().ticket.phase,Phase.ERROR)
    def test_no_tts(self):
        r,c,chat,synth=self.session('unknown',tts=False); self.assertEqual(r,'clarification_text_only'); chat.assert_not_called(); synth.assert_not_called(); self.assertEqual(c.snapshot().ticket.phase,Phase.ARMED)
    def test_cancel_during_transcription(self):
        c=VoiceController(); c.set_availability(ProviderAvailability(True,True,True,True,True)); c.configure(VoiceSettings(manual=True,tts_enabled=True))
        def cancel(_): c.suspend(); return ''
        chat=Mock(); synth=Mock(); d=Dialog(c,transcribe=cancel,chat=chat,synthesize=synth,playback=Mock()); self.assertEqual(d.run(c.snapshot().ticket,b'a',transcript_policy=TranscriptPolicy()),'cancelled'); chat.assert_not_called(); synth.assert_not_called()
    def test_stale_no_capture(self):
        c=VoiceController(); capture=Mock(); d=Dialog(c,transcribe=Mock(),chat=Mock(),synthesize=Mock(),playback=Mock()); self.assertEqual(LocalSession(d,capture=capture).turn(0),'stale'); capture.assert_not_called()

if __name__=='__main__': unittest.main()
