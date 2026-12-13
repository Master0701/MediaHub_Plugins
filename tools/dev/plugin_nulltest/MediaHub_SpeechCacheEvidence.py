"""Constructor counter evidence; fake factory, no model downloads or GPU."""
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(sys.argv.pop(1)).resolve()))
import engine

class CacheEvidence(unittest.TestCase):
    def setUp(self):
        engine.clear_model_cache()
        self.addCleanup(engine.clear_model_cache)
        self.loads = 0
        def factory(*args, **kwargs):
            self.loads += 1
            return types.SimpleNamespace(transcribe=lambda *a, **k: (
                [types.SimpleNamespace(start=0, end=1, text='test')],
                types.SimpleNamespace(language='de', language_probability=1.0)))
        self.factory = factory
        fake = types.SimpleNamespace(WhisperModel=factory)
        ctx = patch.dict(sys.modules, {'faster_whisper': fake})
        ctx.start(); self.addCleanup(ctx.stop)
        self.initial = engine._model_load_count

    def run_model(self, **kw):
        return engine._faster_whisper_transcribe(path=Path('test.wav'),
            execution={'backend':'cpu','cpu_threads':4},
            options={'model':'small','reuse_model':True,**kw})['model_cache']

    def test_constructor_and_cache_hit(self):
        self.assertEqual(self.run_model(), {'load_count':self.initial+1,'hit':False})
        self.assertEqual(self.run_model(), {'load_count':self.initial+1,'hit':True})
        self.assertEqual(self.run_model(model='medium'), {'load_count':self.initial+2,'hit':False})
        engine.clear_model_cache()
        self.assertEqual(self.run_model(), {'load_count':self.initial+3,'hit':False})
        self.assertEqual(self.loads, 3)

    def test_one_shot_and_failure(self):
        self.assertFalse(self.run_model(reuse_model=False)['hit'])
        self.assertFalse(self.run_model(reuse_model=False)['hit'])
        before = engine._model_load_count
        with patch.object(sys.modules['faster_whisper'], 'WhisperModel', side_effect=RuntimeError('load failure')):
            with self.assertRaises(RuntimeError): self.run_model()
        self.assertEqual(engine._model_load_count, before)
        self.assertFalse(self.run_model()['hit'])

    def quality_run(self, segment, enabled=True):
        calls = []
        def factory(*args, **kwargs):
            def transcribe(*a, **k):
                calls.append(k)
                return [segment], types.SimpleNamespace(language='de', language_probability=1.0)
            return types.SimpleNamespace(transcribe=transcribe)
        with patch.object(sys.modules['faster_whisper'], 'WhisperModel', factory):
            result = engine._faster_whisper_transcribe(path=Path('test.wav'), execution={'backend':'cpu'}, options={'quality_evidence':enabled})
        return result['segments'][0], calls[0]

    def test_quality_opt_in(self):
        seg = types.SimpleNamespace(start=0, end=2, text='Hallo', avg_logprob=-0.2,
            no_speech_prob=0.1, compression_ratio=1.2,
            words=[types.SimpleNamespace(word=' Hallo', start=0.1, end=0.6, probability=0.92)])
        data, kwargs = self.quality_run(seg)
        self.assertIs(kwargs['word_timestamps'], True)
        self.assertEqual(data, {'start':0.0, 'end':2.0, 'text':'Hallo', 'avg_logprob':-0.2,
            'no_speech_prob':0.1, 'compression_ratio':1.2,
            'words':[{'word':' Hallo', 'start':0.1, 'end':0.6, 'probability':0.92}]})

    def test_quality_default_shape(self):
        seg = types.SimpleNamespace(start=0, end=2, text='Hallo', avg_logprob=-0.2, words=[])
        data, kwargs = self.quality_run(seg, False)
        self.assertNotIn('word_timestamps', kwargs)
        self.assertEqual(data, {'start':0.0, 'end':2.0, 'text':'Hallo'})

    def test_quality_missing_values(self):
        data, _ = self.quality_run(types.SimpleNamespace(start=0, end=1, text='Hallo'))
        self.assertEqual(data, {'start':0.0, 'end':1.0, 'text':'Hallo'})

    def test_quality_invalid_metrics(self):
        seg = types.SimpleNamespace(start=0, end=1, text='Hallo', avg_logprob=float('nan'),
            no_speech_prob=2.0, compression_ratio=True, words=[
                types.SimpleNamespace(word=' Hallo', start=0.8, end=0.2, probability=float('inf')),
                types.SimpleNamespace(word='!', start=0.8, end=0.9, probability=0.0)])
        data, _ = self.quality_run(seg)
        self.assertEqual(data, {'start':0.0, 'end':1.0, 'text':'Hallo',
            'words':[{'word':' Hallo'},{'word':'!', 'start':0.8, 'end':0.9, 'probability':0.0}]})
        import json
        json.dumps(data, allow_nan=False)

    def test_quality_requires_bool(self):
        with self.assertRaises(engine.SpeechEngineError):
            self.quality_run(types.SimpleNamespace(start=0, end=1, text='Hallo'), 'true')

    def test_quality_real_scalar_types(self):
        from fractions import Fraction
        import json
        factories = [lambda x: Fraction(str(x))]
        # NumPy is present in the real Whisper runtime, not required in the
        # lightweight DEV regression interpreter.
        try:
            import numpy as np
        except ImportError:
            pass
        else:
            factories.extend([np.float32, np.float64])
        for scalar in factories:
            with self.subTest(scalar=scalar):
                seg = types.SimpleNamespace(start=0, end=2, text='Hallo',
                    avg_logprob=scalar(-0.25), no_speech_prob=scalar(0.125),
                    compression_ratio=scalar(1.25), words=[types.SimpleNamespace(
                        word=' Hallo', start=scalar(0.25), end=scalar(0.75), probability=scalar(0.875))])
                result, kwargs = self.quality_run(seg)
                self.assertIs(kwargs['word_timestamps'], True)
                self.assertEqual(result['words'], [{'word':' Hallo','start':0.25,'end':0.75,'probability':0.875}])
                self.assertEqual(result['avg_logprob'], -0.25)
                self.assertEqual(result['no_speech_prob'], 0.125)
                self.assertEqual(result['compression_ratio'], 1.25)
                self.assertTrue(all(type(result[k]) is float for k in ('avg_logprob','no_speech_prob','compression_ratio')))
                self.assertTrue(all(type(result['words'][0][k]) is float for k in ('start','end','probability')))
                json.dumps(result, allow_nan=False)

    def test_quality_rejects_nonreal_and_invalid_scalars(self):
        from fractions import Fraction
        invalid = [True, False, '0.5', None, complex(0.5, 0), [0.5], float('nan'),
                   float('inf'), -1, 2, Fraction(3, 2), 10**400]
        try:
            import numpy as np
        except ImportError:
            pass
        else:
            invalid.extend([np.bool_(True), np.array(0.5), np.array([0.5]),
                            np.complex64(0.5), np.float32('nan'), np.float64('inf'), np.float32(-0.1)])
        for value in invalid:
            with self.subTest(value=repr(value)):
                self.assertIsNone(engine._finite_metric(value, 0, 1))
        self.assertEqual(engine._finite_metric(0, 0, 1), 0.0)
        self.assertEqual(engine._finite_metric(1, 0, 1), 1.0)

if __name__ == '__main__': unittest.main(verbosity=2)
