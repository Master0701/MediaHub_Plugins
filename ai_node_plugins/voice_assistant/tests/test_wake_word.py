"""Deterministic wake adapter and state integration; no real runtime/model/audio."""
from dataclasses import replace
import hashlib
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from mediahub_voice_core.settings import VoiceSettings, ProviderAvailability
from mediahub_voice_core.voice_control import Phase, VoiceController
from mediahub_voice_core.wake_word import (
    FRAME_BYTES, ModelAsset, WakeModel, WakeWordError, WakeWordGate,
    OpenWakeWordScorer, checked_score,
)

PCM = bytes(FRAME_BYTES)


class Scorer:
    def __init__(self):
        self.scores = iter([.1, .49, .5])
        self.calls = 0
        self.closed = 0

    def score(self, pcm):
        self.calls += 1
        return next(self.scores)

    def close(self):
        self.closed += 1


class WakeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        folder = Path(temp.name)
        def asset(name):
            path = folder / name
            data = name.encode()
            path.write_bytes(data)
            return ModelAsset(path, hashlib.sha256(data).hexdigest())
        self.spec = WakeModel('Hey Jarvis', asset('hey_jarvis_v0.1.onnx'),
                              asset('melspectrogram.onnx'), asset('embedding_model.onnx'),
                              'hey_jarvis_v0.1', 'CC-BY-NC-SA-4.0', True)
        self.controller = VoiceController()
        self.controller.set_availability(ProviderAvailability(True, True, True, True, True))
        self.created = []
        def factory(spec):
            scorer = Scorer()
            self.created.append(scorer)
            return scorer
        self.gate = WakeWordGate(self.controller, self.spec, factory)
        self.addCleanup(self.gate.close)

    def arm(self, **kw):
        settings = {'wake_word_enabled':True, 'wake_word':'Hey Jarvis', **kw}
        return self.controller.configure(VoiceSettings(**settings)).ticket

    def test_default_off_lazy(self):
        self.assertFalse(self.gate.feed(self.controller.snapshot().ticket, PCM))
        self.assertEqual(self.created, [])

    def test_threshold_and_once(self):
        ticket = self.arm()
        self.assertFalse(self.gate.feed(ticket, PCM))
        self.assertFalse(self.gate.feed(ticket, PCM))
        self.assertTrue(self.gate.feed(ticket, PCM))
        self.assertEqual(self.controller.snapshot().ticket.phase, Phase.LISTENING)
        self.assertFalse(self.gate.feed(ticket, PCM))
        self.assertEqual(len(self.created), 1)
        self.assertEqual(self.created[0].calls, 3)
        self.assertEqual(self.created[0].closed, 1)

    def test_new_threshold(self):
        ticket = self.arm(wake_threshold=.4)
        self.assertFalse(self.gate.feed(ticket, PCM))
        self.assertTrue(self.gate.feed(ticket, PCM))
        for value in (True, '0.5', float('nan'), float('inf'), 0, 1):
            with self.assertRaises(ValueError):
                VoiceSettings(wake_threshold=value)

    def test_stock_phrase_and_license(self):
        for kw in ({'phrase':'Jarvis'}, {'license_id':'MIT'}):
            with self.assertRaises(ValueError):
                replace(self.spec, **kw)
        ticket = self.arm(wake_word='Jarvis')
        with self.assertRaisesRegex(WakeWordError,'wake_phrase_model_mismatch'):
            self.gate.feed(ticket, PCM)
        self.assertEqual(self.created, [])
        self.assertEqual(self.controller.snapshot().ticket.phase, Phase.ERROR)

    def test_unaccepted_license(self):
        gate = WakeWordGate(self.controller, replace(self.spec, license_accepted=False),
                            lambda _: self.fail('Model loaded without acceptance'))
        self.addCleanup(gate.close)
        with self.assertRaisesRegex(WakeWordError,'model_license_not_accepted'):
            gate.feed(self.arm(), PCM)

    def test_missing_and_modified_models(self):
        self.spec.classifier.path.write_bytes(b'changed')
        with self.assertRaisesRegex(WakeWordError,'model_hash_mismatch'):
            self.gate.feed(self.arm(), PCM)
        self.assertFalse(self.created)
        self.spec.classifier.path.unlink()
        with self.assertRaisesRegex(WakeWordError,'model_missing'):
            self.spec.verify()

    def test_invalid_assets(self):
        for asset in (ModelAsset(Path('relative.onnx'),'0'*64),
                      replace(self.spec.classifier, sha256='wrong')):
            with self.assertRaises(WakeWordError):
                asset.verified_path()
        with self.assertRaisesRegex(WakeWordError,'duplicate_model_assets'):
            replace(self.spec, embedding=self.spec.melspectrogram).verify()

    def test_frame_validation(self):
        ticket = self.arm()
        for value in (b'', bytes(FRAME_BYTES-1), bytes(FRAME_BYTES+1), 'audio', bytearray(PCM)):
            with self.assertRaises(ValueError):
                self.gate.feed(ticket, value)
        self.assertFalse(self.created)

    def test_manual_bypasses_wake(self):
        ticket = self.arm(manual=True)
        self.assertEqual(ticket.phase, Phase.LISTENING)
        self.assertFalse(self.gate.feed(ticket, PCM))
        self.assertFalse(self.created)

    def test_disarm_rearms_clean(self):
        old = self.arm()
        self.gate.feed(old, PCM)
        self.gate.disarm()
        self.assertEqual(self.created[0].closed, 1)
        self.assertFalse(self.gate.feed(old, PCM))
        self.assertEqual(len(self.created), 1)
        new = self.arm()
        self.assertFalse(self.gate.feed(old, PCM))
        self.assertFalse(self.gate.feed(new, PCM))
        self.assertEqual(len(self.created), 2)
        self.assertEqual(self.created[1].calls, 1)

    def test_cancel_during_inference(self):
        old = self.arm()
        self.gate.feed(old, PCM)
        def cancel(_):
            self.controller.suspend()
            return .99
        self.created[0].score = cancel
        self.assertFalse(self.gate.feed(old, PCM))
        self.assertEqual(self.controller.snapshot().ticket.phase, Phase.SUSPENDED)
        self.assertEqual(self.created[0].closed, 1)

    def test_closed_and_stale(self):
        old = self.arm()
        self.gate.feed(old, PCM)
        self.controller.suspend()
        self.assertFalse(self.gate.feed(old, PCM))
        self.assertEqual(self.created[0].closed, 1)
        self.controller.resume()
        self.gate.close()
        self.assertFalse(self.gate.feed(self.controller.snapshot().ticket, PCM))
        self.assertEqual(len(self.created), 1)

    def test_invalid_score_fail_closed(self):
        for value in (True, '0.9', float('nan'), -1, 2):
            with self.assertRaises(WakeWordError):
                checked_score(value)
        ticket = self.arm()
        self.gate.feed(ticket, PCM)
        self.created[0].score = lambda _: float('nan')
        with self.assertRaisesRegex(WakeWordError,'invalid_model_score'):
            self.gate.feed(ticket, PCM)
        self.assertEqual(self.created[0].closed, 1)
        self.assertEqual(self.controller.snapshot().ticket.phase, Phase.ERROR)

    def test_missing_runtime_explicit(self):
        with patch('importlib.metadata.version',side_effect=ImportError):
            with self.assertRaisesRegex(WakeWordError,'wake_runtime_unavailable'):
                OpenWakeWordScorer(self.spec)
        with patch('importlib.metadata.version',return_value='0.5.0'):
            with self.assertRaisesRegex(WakeWordError,'unsupported_openwakeword_version'):
                OpenWakeWordScorer(self.spec)

    def test_custom_phrase_model(self):
        path = self.spec.classifier.path.with_name('my_jarvis.onnx')
        path.write_bytes(b'custom')
        spec = replace(self.spec, phrase='Jarvis', classifier=ModelAsset(path, hashlib.sha256(b'custom').hexdigest()),
                       score_key='my_jarvis', license_id='MIT')
        gate = WakeWordGate(self.controller, spec, lambda _: Scorer())
        self.addCleanup(gate.close)
        ticket = self.arm(wake_word='Jarvis')
        self.assertFalse(gate.feed(ticket, PCM))
        self.assertFalse(gate.feed(ticket, PCM))
        self.assertTrue(gate.feed(ticket, PCM))

    def test_no_scoring_during_dialog(self):
        armed = self.arm(tts_enabled=True)
        for _ in range(3):
            self.gate.feed(armed, PCM)
        self.controller.utterance_ready(self.controller.snapshot().ticket)
        self.controller.transcription_done(self.controller.snapshot().ticket, 'Frage')
        self.controller.chat_done(self.controller.snapshot().ticket, 'Antwort')
        self.assertEqual(self.controller.snapshot().ticket.phase, Phase.SPEAKING)
        self.assertFalse(self.gate.feed(self.controller.snapshot().ticket, PCM))
        self.assertFalse(self.gate.feed(armed, PCM))
        self.assertEqual(len(self.created), 1)

    def test_upstream_adapter_contract(self):
        calls = []
        class FakeModel:
            def __init__(self, **kwargs):
                calls.append(kwargs)
            def predict(self, frame):
                self.last_frame = frame
                return {'hey_jarvis_v0.1':.6, 'unrelated':.99}
        class FakeArray:
            def copy(self): return self
        fake_numpy = SimpleNamespace(frombuffer=lambda data, dtype: FakeArray())
        fake_module = SimpleNamespace(Model=FakeModel)
        with patch.dict(sys.modules, {'numpy':fake_numpy,'openwakeword':SimpleNamespace(),
                                      'openwakeword.model':fake_module}), \
             patch('importlib.metadata.version',return_value='0.6.0'):
            scorer = OpenWakeWordScorer(self.spec)
            self.assertEqual(calls, [{'wakeword_models':[str(self.spec.classifier.path.resolve())],
                              'inference_framework':'onnx','ncpu':1,
                              'melspec_model_path':str(self.spec.melspectrogram.path.resolve()),
                              'embedding_model_path':str(self.spec.embedding.path.resolve())}])
            self.assertEqual(scorer.score(PCM),.6)
            scorer._model.predict = lambda _: {'unrelated':.99}
            with self.assertRaisesRegex(WakeWordError,'expected_score_missing'):
                scorer.score(PCM)
            scorer.close()
            with self.assertRaisesRegex(WakeWordError,'wake_model_closed'):
                scorer.score(PCM)


if __name__ == '__main__':
    unittest.main(verbosity=2)
