"""Offline source regression, called by the common nulltest; no real inference."""
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(sys.argv.pop(1)).resolve()))
import engine
import runtime_bridge as bridge

class Regression(unittest.TestCase):
    def test_cache(self):
        calls = []
        def factory(*args, **kwargs):
            calls.append((args, kwargs))
            return object()
        engine.clear_model_cache()
        try:
            a = engine._get_model(factory, 'small', 'cpu', 'int8', 4, True)
            self.assertIs(a, engine._get_model(factory, 'small', 'cpu', 'int8', 4, True))
            self.assertIsNot(a, engine._get_model(factory, 'medium', 'cpu', 'int8', 4, True))
            self.assertEqual(len(calls), 2)
            engine.clear_model_cache()
            self.assertIsNot(a, engine._get_model(factory, 'small', 'cpu', 'int8', 4, False))
            self.assertIsNone(engine._cached_model)
        finally:
            engine.clear_model_cache()

    def test_stream(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'mock.wav'
            path.touch()
            with bridge.SpeechStream(sys.executable, Path(engine.__file__).with_name('runtime_runner.py'), {'backend':'cpu'}) as s:
                pid = s._process.pid
                for word in ('Jarvis', 'MediaHub'):
                    self.assertEqual(s.transcribe(path, {'mock':True,'mock_text':word}, 10)['text'], word)
                    self.assertEqual(s._process.pid, pid)
                self.assertTrue(s.clear_model_cache(10)['cache_cleared'])
                with self.assertRaises(bridge.SpeechRuntimeBridgeError):
                    s.transcribe(path.with_name('missing.wav'), {'mock':True}, 10)
                self.assertEqual(s.transcribe(path, {'mock':True}, 10)['engine'], 'mock')
            self.assertIsNotNone(s._process.poll())

    def test_manager(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'mock.wav'; path.touch()
            m = bridge.ManagedSpeechStream(sys.executable, Path(engine.__file__).with_name('runtime_runner.py'), idle_seconds=1)
            try:
                m.transcribe(path, {'backend':'cpu'}, {'mock':True}, 10)
                p = m._stream._process
                m.transcribe(path, {'backend':'cpu'}, {'mock':True}, 10)
                self.assertIs(m._stream._process, p)
                m.transcribe(path, {'backend':'cuda'}, {'mock':True}, 10)
                self.assertIsNotNone(p.poll())
                p2 = m._stream._process
                deadline = time.monotonic()+8
                while p2.poll() is None and time.monotonic()<deadline:
                    time.sleep(.05)
                self.assertIsNotNone(p2.poll())
                m.transcribe(path, {'backend':'cpu'}, {'mock':True}, 10)
                p3 = m._stream._process
                m.release()
                self.assertIsNotNone(p3.poll())
            finally:
                m.close()
            with self.assertRaises(bridge.SpeechRuntimeBridgeError):
                m.transcribe(path, {'backend':'cpu'}, {'mock':True}, 10)

if __name__ == '__main__':
    unittest.main(verbosity=2)
