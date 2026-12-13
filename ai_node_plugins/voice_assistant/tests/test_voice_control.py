import unittest
from concurrent.futures import ThreadPoolExecutor
from mediahub_voice_core.settings import ProviderAvailability, VoiceSettings
from mediahub_voice_core.voice_control import Phase, VoiceController


class VoiceTests(unittest.TestCase):
    def setUp(self):
        self.controller = VoiceController()
        self.ready = ProviderAvailability(True, True, True, True, True)

    def phase(self, phase):
        snap = self.controller.snapshot()
        self.assertEqual(snap.ticket.phase, phase)
        self.assertEqual(snap.capture_requested, phase in (Phase.ARMED, Phase.LISTENING))
        return snap.ticket

    def configure(self, **kw):
        self.controller.set_availability(self.ready)
        self.controller.configure(VoiceSettings(**kw))

    def utterance(self):
        self.assertTrue(self.controller.utterance_ready(self.phase(Phase.LISTENING)))
        return self.phase(Phase.TRANSCRIBING)

    def think(self):
        self.assertTrue(self.controller.transcription_done(self.utterance(), 'Hallo'))
        return self.phase(Phase.THINKING)

    def test_default_off(self):
        self.phase(Phase.OFF)
        self.controller.set_availability(self.ready)
        self.phase(Phase.OFF)

    def test_missing_providers(self):
        snap = self.controller.configure(VoiceSettings(manual=True))
        self.assertEqual(snap.missing, ('capture', 'speech_to_text', 'chat'))
        self.phase(Phase.BLOCKED)
        self.controller.set_availability(self.ready)
        self.phase(Phase.BLOCKED)
        self.controller.resume()
        self.phase(Phase.LISTENING)

    def test_manual_text_dialog(self):
        self.configure(manual=True)
        self.assertTrue(self.controller.chat_done(self.think(), 'Antwort'))
        self.phase(Phase.LISTENING)

    def test_wake_session(self):
        self.configure(wake_word_enabled=True)
        self.assertTrue(self.controller.wake_detected(self.phase(Phase.ARMED)))
        self.assertTrue(self.controller.chat_done(self.think(), 'Antwort'))
        self.phase(Phase.LISTENING)
        self.controller.end_session()
        self.phase(Phase.ARMED)

    def test_manual_without_wake_provider(self):
        self.controller.set_availability(ProviderAvailability(True, True, True))
        self.controller.configure(VoiceSettings(manual=True, wake_word_enabled=True))
        self.phase(Phase.LISTENING)
        self.controller.end_session()
        self.phase(Phase.BLOCKED)

    def test_tts_blocks_capture_until_playback(self):
        self.configure(manual=True, tts_enabled=True)
        self.assertTrue(self.controller.chat_done(self.think(), 'Antwort'))
        self.assertTrue(self.controller.playback_done(self.phase(Phase.SPEAKING)))
        self.phase(Phase.LISTENING)

    def test_tts_optional(self):
        self.controller.set_availability(ProviderAvailability(True, True, True))
        self.controller.configure(VoiceSettings(manual=True, tts_enabled=True))
        self.assertEqual(self.controller.snapshot().missing, ('text_to_speech',))
        self.phase(Phase.BLOCKED)
        self.controller.configure(VoiceSettings(manual=True))
        self.phase(Phase.LISTENING)

    def test_empty_transcript(self):
        self.configure(manual=True)
        self.assertTrue(self.controller.transcription_done(self.utterance(), '  '))
        self.phase(Phase.LISTENING)

    def test_stale_after_cancel(self):
        self.configure(manual=True)
        old = self.utterance()
        self.controller.end_session()
        self.phase(Phase.OFF)
        self.controller.configure(VoiceSettings(manual=True))
        current = self.utterance()
        self.assertFalse(self.controller.transcription_done(old, 'Stale'))
        self.assertEqual(self.phase(Phase.TRANSCRIBING), current)

    def test_duplicate_completion(self):
        self.configure(manual=True)
        ticket = self.utterance()
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(lambda _: self.controller.transcription_done(ticket, 'Hallo'), range(16)))
        self.assertEqual(sum(results), 1)
        self.phase(Phase.THINKING)

    def test_failure_requires_explicit_resume(self):
        self.configure(manual=True)
        ticket = self.think()
        self.assertTrue(self.controller.fail(ticket))
        self.phase(Phase.ERROR)
        self.assertFalse(self.controller.chat_done(ticket, 'Spaet'))
        self.controller.set_availability(self.ready)
        self.phase(Phase.ERROR)
        self.controller.resume()
        self.phase(Phase.LISTENING)

    def test_provider_loss_during_turn(self):
        self.configure(manual=True)
        ticket = self.think()
        self.controller.set_availability(ProviderAvailability(True, True, False))
        self.phase(Phase.BLOCKED)
        self.assertFalse(self.controller.chat_done(ticket, 'Spaet'))
        self.controller.set_availability(self.ready)
        self.phase(Phase.BLOCKED)

    def test_suspend_resume(self):
        self.configure(wake_word_enabled=True)
        self.controller.wake_detected(self.phase(Phase.ARMED))
        ticket = self.think()
        self.controller.suspend()
        self.phase(Phase.SUSPENDED)
        self.assertFalse(self.controller.chat_done(ticket, 'Spaet'))
        self.controller.resume()
        self.phase(Phase.ARMED)

    def test_close_terminal(self):
        self.configure(manual=True)
        ticket = self.utterance()
        self.controller.close()
        self.controller.resume()
        self.controller.configure(VoiceSettings(manual=True))
        self.assertFalse(self.controller.transcription_done(ticket, 'Spaet'))
        self.phase(Phase.CLOSED)

    def test_foreign_controller_ticket(self):
        self.configure(manual=True)
        other = VoiceController()
        other.set_availability(self.ready)
        other.configure(VoiceSettings(manual=True))
        self.assertFalse(other.utterance_ready(self.phase(Phase.LISTENING)))
        self.assertTrue(other.snapshot().capture_requested)

    def test_invalid_settings(self):
        with self.assertRaises(TypeError): VoiceSettings(manual='false')
        with self.assertRaises(ValueError): VoiceSettings(wake_word=' ')
        with self.assertRaises(TypeError): ProviderAvailability(capture='yes')


if __name__ == '__main__':
    unittest.main(verbosity=2)
