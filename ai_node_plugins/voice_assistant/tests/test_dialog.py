import unittest
from mediahub_voice_core.dialog import Dialog
from mediahub_voice_core.settings import VoiceSettings, ProviderAvailability
from mediahub_voice_core.voice_control import VoiceController, Phase


class DialogTests(unittest.TestCase):
    def setUp(self):
        self.c = VoiceController()
        self.c.set_availability(ProviderAvailability(True, True, True, True, True))
        self.c.configure(VoiceSettings(manual=True, tts_enabled=True))
        self.calls = []
        self.d = Dialog(self.c, transcribe=lambda a: 'Hallo', chat=self.chat,
                        synthesize=lambda t: b'pcm', playback=self.play)

    def chat(self, text):
        self.calls.append(text)
        return 'Guten Tag'

    def play(self, sound):
        self.assertEqual(sound, b'pcm')
        self.assertFalse(self.d.capture_allowed(self.c.snapshot().ticket))
        self.assertEqual(self.c.snapshot().ticket.phase, Phase.SPEAKING)
        self.calls.append('played')

    def run_turn(self):
        return self.d.run(self.c.snapshot().ticket, b'audio')

    def test_roundtrip(self):
        self.assertEqual(self.run_turn(), 'played')
        self.assertEqual(self.calls, ['Hallo', 'played'])
        self.assertTrue(self.d.capture_allowed(self.c.snapshot().ticket))

    def test_stale(self):
        old = self.c.snapshot().ticket
        self.c.configure(VoiceSettings())
        self.assertEqual(self.d.run(old, b'audio'), 'stale')
        self.assertFalse(self.calls)

    def test_empty(self):
        self.d.transcribe = lambda a: ' '
        self.assertEqual(self.run_turn(), 'empty')
        self.assertFalse(self.calls)

    def test_suspend_during_transcription(self):
        def stop(a):
            self.c.suspend()
            return 'Hallo'
        self.d.transcribe = stop
        self.assertEqual(self.run_turn(), 'cancelled')
        self.assertFalse(self.calls)

    def test_suspend_during_synthesis(self):
        def stop(t):
            self.c.suspend()
            return b'pcm'
        self.d.synthesize = stop
        self.assertEqual(self.run_turn(), 'cancelled')
        self.assertEqual(self.calls, ['Hallo'])

    def test_playback_error(self):
        def fail(a):
            raise OSError('device')
        self.d.playback = fail
        self.assertEqual(self.run_turn(), 'failed')
        self.assertEqual(self.c.snapshot().ticket.phase, Phase.ERROR)
        self.assertFalse(self.d.capture_allowed(self.c.snapshot().ticket))

    def test_text_only(self):
        self.c.configure(VoiceSettings(manual=True))
        self.assertEqual(self.run_turn(), 'text_only')
        self.assertEqual(self.calls, ['Hallo'])

    def test_reentrant(self):
        def chat(t):
            self.assertEqual(self.run_turn(), 'busy')
            return 'Antwort'
        self.d.chat = chat
        self.assertEqual(self.run_turn(), 'played')

    def test_wake(self):
        self.c.configure(VoiceSettings(wake_word_enabled=True, tts_enabled=True))
        self.assertTrue(self.c.wake_detected(self.c.snapshot().ticket))
        self.assertEqual(self.run_turn(), 'played')
        self.c.end_session()
        self.assertEqual(self.c.snapshot().ticket.phase, Phase.ARMED)


if __name__ == '__main__':
    unittest.main()
