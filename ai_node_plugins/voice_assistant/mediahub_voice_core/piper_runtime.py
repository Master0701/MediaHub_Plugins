"""Isolated Piper process; same managed Voice venv, independent of wake process."""
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import RLock
from .piper_tts import (PIPER_VERSION, DEFAULT_VOICE, VOICE_LICENSE, VOICE_SOURCES,
                        PiperModel, PiperError, PcmAudio, TtsSettings, MAX_PCM, checked_text)
from .wake_runtime import runtime_paths, check_layout, _Process

RUNNER = Path(__file__).with_name('piper_runtime_runner.py').resolve()


def model_folder(base, voice_id):
    if not isinstance(voice_id, str) or voice_id not in VOICE_SOURCES:
        raise ValueError('unknown_voice')
    return runtime_paths(base)[2] / 'tts' / voice_id


def stock_voice(base, voice_id, hashes, *, license_accepted=False):
    if not isinstance(hashes, dict) or set(hashes) != {'model.onnx', 'config.json'}:
        raise PiperError('voice_hash_manifest_invalid')
    return PiperModel(voice_id, str(model_folder(base, voice_id)), hashes['model.onnx'],
                      hashes['config.json'], license_accepted)


def provisioning_plan(base):
    managed, python, _ = runtime_paths(base)
    return {'managed_python': str(managed), 'venv': str(python.parent.parent),
            'package': 'piper-tts==' + PIPER_VERSION, 'backend': 'onnx-cpu',
            'package_source': 'https://pypi.org/project/piper-tts/1.9.0/',
            'package_license': 'GPL-3.0', 'default_voice': DEFAULT_VOICE,
            'voices': {key: {'source': source, 'directory': str(model_folder(base, key)),
                             'files': ['model.onnx', 'config.json'], 'license': VOICE_LICENSE}
                       for key, source in VOICE_SOURCES.items()},
            'requires_confirmation': True, 'requires_reviewed_hashes': True}


def status(base):
    return {'worker_available': False, 'reason': check_layout(base),
            'adapter_implemented': True, 'inference_verified': False,
            'default_voice': DEFAULT_VOICE, 'runtime_version': PIPER_VERSION}


class IsolatedPiper:
    """A session owns one model/process. No implicit voice change or fallback."""
    def __init__(self, base, spec, *, process_factory=_Process):
        if not isinstance(spec, PiperModel):
            raise TypeError('Expected PiperModel')
        if Path(spec.folder).resolve() != model_folder(base, spec.voice_id).resolve():
            raise PiperError('voice_directory_mismatch')
        spec.verify()
        if check_layout(base) != 'runtime_files_present_unverified':
            raise PiperError('piper_runtime_unavailable')
        managed, python, _ = runtime_paths(base)
        self._lock = RLock()
        self._temp = TemporaryDirectory(prefix='mh_piper_')
        self._output = Path(self._temp.name) / 'audio.pcm'
        self._process = None
        self._closed = False
        self._id = 0
        self._voice = spec.voice_id
        try:
            self._process = process_factory([str(python), '-I', '-B', '-u', str(RUNNER),
                str(managed.parent), str(python.parent.parent), str(self._output)])
            self._request('load', 60, model=asdict(spec))
        except Exception:
            self.close()
            raise PiperError('piper_load_failed') from None

    def _request(self, op, timeout, **fields):
        self._id += 1
        return self._process.request({'id': self._id, 'op': op, **fields}, timeout)

    def synthesize(self, text, settings=None):
        text = checked_text(text)
        if settings is None:
            settings = TtsSettings(voice_id=self._voice)
        if not isinstance(settings, TtsSettings) or settings.voice_id != self._voice:
            raise PiperError('voice_selection_mismatch')
        with self._lock:
            if self._closed:
                raise PiperError('piper_closed')
            try:
                if self._output.exists():
                    raise PiperError('stale_piper_output')
                reply = self._request('synthesize', 120, text=text, settings=asdict(settings))
                n = reply['bytes']
                if type(n) is not int or not 0 < n <= MAX_PCM or n % 2:
                    raise PiperError('invalid_pcm_length')
                if not self._output.is_file() or self._output.stat().st_size != n:
                    raise PiperError('invalid_pcm_file')
                with self._output.open('rb') as f:
                    pcm = f.read(MAX_PCM + 1)
                if len(pcm) != n:
                    raise PiperError('invalid_pcm_length')
                result = PcmAudio(reply['rate'], pcm)
                self._output.unlink()
                return result
            except Exception:
                self.close()
                raise PiperError('piper_synthesis_failed') from None

    def close(self):
        with self._lock:
            if self._closed:
                return
            if self._process is not None:
                self._process.close()  # confirm child exited before removing output
            self._temp.cleanup()
            self._closed = True
