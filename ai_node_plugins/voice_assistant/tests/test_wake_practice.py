import hashlib
from pathlib import Path
import tempfile
import unittest
import wave
from unittest.mock import patch
import wake_word_practice as p


class PracticeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        models = p.runtime_paths(self.root)[2]
        models.mkdir(parents=True)
        self.manifest = {'license_accepted': True, 'license': 'CC-BY-NC-SA-4.0', 'assets': {}}
        for name in p.STOCK_FILES:
            data = name.encode()
            (models/name).write_bytes(data)
            self.manifest['assets'][name] = {'source': p.SOURCE+name, 'sha256': hashlib.sha256(data).hexdigest()}

    def wav(self, name, rate=16000, samples=1300):
        path = self.root/name
        with wave.open(str(path), 'wb') as w:
            w.setparams((1,2,rate,0,'NONE','not compressed'))
            w.writeframes(b'\x01\x00'*samples)
        return path

    def test_padding(self):
        frames = list(p.frames(self.wav('x.wav')))
        self.assertEqual(len(frames),2)
        self.assertEqual(len(frames[-1]),2560)
        self.assertEqual(frames[-1][-2:],b'\0\0')

    def test_wrong_rate(self):
        with self.assertRaises(ValueError):
            list(p.frames(self.wav('x.wav',8000)))

    def test_empty(self):
        with self.assertRaises(ValueError):
            list(p.frames(self.wav('x.wav',samples=0)))

    def test_metrics(self):
        result = p.evaluate([{'positive':True,'peak_score':0.7},{'positive':False,'peak_score':0.6}],0.5)
        self.assertEqual(result['hits'],1)
        self.assertEqual(result['false_activations'],1)
        self.assertFalse(result['synthetic_pass'])

    def test_license(self):
        self.manifest['license_accepted']=False
        with self.assertRaises(ValueError):
            p.load_spec(self.root,self.manifest)

    def test_upstream_hash(self):
        self.manifest['assets'][p.STOCK_FILES[0]]['upstream_sha256']='0'*64
        with self.assertRaises(ValueError):
            p.load_spec(self.root,self.manifest)

    def test_source(self):
        self.manifest['assets'][p.STOCK_FILES[0]]['source']='https://example.com'
        with self.assertRaises(ValueError):
            p.load_spec(self.root,self.manifest)

    def test_model_integrity(self):
        (p.runtime_paths(self.root)[2]/p.STOCK_FILES[0]).write_bytes(b'changed')
        with self.assertRaises(RuntimeError):
            p.load_spec(self.root,self.manifest)

    def test_single_process_and_cleanup(self):
        for name in p.FIXTURES:
            self.wav(name)
        class Scorer:
            closed = False
            def score(self, pcm): return 0.1
            def close(self): self.closed = True
        scorer = Scorer()
        calls = []
        def factory(*args):
            calls.append(args)
            return scorer
        with patch.object(p,'cpu_seconds',return_value=None):
            report = p.benchmark(self.root,self.root,self.manifest,factory)
        self.assertEqual(len(calls),1)
        self.assertTrue(scorer.closed)
        self.assertFalse(report['synthetic_pass_at_default'])
        self.assertEqual(len(report['fixtures']),7)

    def test_failure_closes(self):
        class Scorer:
            closed = False
            def score(self, pcm): raise RuntimeError('test')
            def close(self): self.closed=True
        scorer=Scorer()
        with self.assertRaises(RuntimeError):
            p.benchmark(self.root,self.root,self.manifest,lambda *a: scorer)
        self.assertTrue(scorer.closed)

if __name__ == '__main__': unittest.main()
