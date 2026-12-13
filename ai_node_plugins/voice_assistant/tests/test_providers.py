import unittest
from contextlib import contextmanager
from mediahub_voice_core.providers import Provider, ProviderUnavailable, VoiceProviders
from mediahub_voice_core.piper_tts import PcmAudio, TtsSettings
from mediahub_voice_core.settings import VoiceSettings, ProviderAvailability
from mediahub_voice_core.voice_control import VoiceController


class ProviderTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.granted = True
        self.ready = True
        self.audio = PcmAudio(22050, b'\x00\x00')
        def output(name):
            def run(text, settings):
                self.calls.append((name, settings.voice_id))
                return self.audio
            return run
        self.p = VoiceProviders(speech=Provider(lambda: True, lambda a: 'Hallo'),
            chat=Provider(lambda: True, lambda t: 'Antwort'),
            cpu=Provider(lambda: True, output('cpu')),
            cuda=Provider(lambda: self.ready, output('cuda')),
            cuda_admission=self.admit,
            playback=Provider(lambda: True, lambda a: self.calls.append('play')),
            settings=TtsSettings(voice_id='jarvis-medium'))

    @contextmanager
    def admit(self):
        self.calls.append('reserve')
        try:
            yield self.granted
        finally:
            self.calls.append('release')

    def test_cuda(self):
        self.assertIs(self.p.synthesize('Hallo'), self.audio)
        self.assertEqual(self.calls, ['reserve', ('cuda','jarvis-medium'), 'release'])

    def test_denied_fallback(self):
        self.granted = False
        self.p.synthesize('Hallo')
        self.assertEqual(self.calls, ['reserve','release',('cpu','jarvis-medium')])

    def test_unavailable_fallback(self):
        self.ready = False
        self.p.synthesize('Hallo')
        self.assertEqual(self.calls, [('cpu','jarvis-medium')])

    def test_cpu(self):
        self.p.backend = 'cpu'
        self.p.synthesize('Hallo')
        self.assertEqual(self.calls, [('cpu','jarvis-medium')])

    def test_no_fallback(self):
        self.p.cpu_fallback = False
        self.granted = False
        with self.assertRaises(ProviderUnavailable):
            self.p.synthesize('Hallo')
        self.assertEqual(self.calls, ['reserve','release'])

    def test_failure_releases(self):
        def fail(*args):
            raise RuntimeError('failure')
        self.p.cuda = Provider(lambda: True, fail)
        with self.assertRaises(RuntimeError):
            self.p.synthesize('Hallo')
        self.assertEqual(self.calls, ['reserve','release'])

    def test_invalid_audio(self):
        self.p.cpu = Provider(lambda: True, lambda *a: b'invalid')
        self.p.backend = 'cpu'
        with self.assertRaises(ValueError):
            self.p.synthesize('Hallo')

    def test_dialog(self):
        c = VoiceController()
        c.set_availability(ProviderAvailability(True,True,True,True,True))
        c.configure(VoiceSettings(manual=True,tts_enabled=True))
        d = self.p.dialog(c)
        def play(audio):
            self.assertFalse(d.capture_allowed(c.snapshot().ticket))
            self.calls.append('play')
        self.p.playback = Provider(lambda: True, play)
        self.assertEqual(d.run(c.snapshot().ticket,b'audio'), 'played')
        self.assertTrue(d.capture_allowed(c.snapshot().ticket))
        self.assertEqual(self.calls[-1], 'play')

    def test_provider_not_ready(self):
        self.p.speech = Provider(lambda: False, lambda a: self.fail('called'))
        with self.assertRaises(ProviderUnavailable):
            self.p.transcribe(b'audio')
