"""Local Piper model contract and bounded CPU synthesis. No network or playback."""
from dataclasses import dataclass
import hashlib
import math
from pathlib import Path
import struct
from threading import RLock

PIPER_VERSION = '1.9.0'
DEFAULT_VOICE = 'jarvis-high'
VOICE_LICENSE = 'CC-BY-NC-SA-4.0'
VOICE_SOURCES = {
    'jarvis-high': 'https://huggingface.co/ufozone/piper-de_DE-jarvis-high',
    'jarvis-medium': 'https://huggingface.co/ufozone/piper-de_DE-jarvis-medium',
}
MAX_TEXT = 1000
MAX_PCM = 12 * 1024 * 1024


class PiperError(RuntimeError):
    pass


@dataclass(frozen=True)
class TtsSettings:
    voice_id: str = DEFAULT_VOICE
    speed: float = 1.0
    volume: float = 1.0
    noise_factor: float = 1.0
    rhythm_factor: float = 1.0

    def __post_init__(self):
        if not isinstance(self.voice_id, str) or self.voice_id not in VOICE_SOURCES:
            raise ValueError('unknown_voice')
        for name, lo, hi in [('speed', 0.5, 2.0), ('volume', 0.0, 1.0), ('noise_factor', 0.0, 1.0), ('rhythm_factor', 0.0, 1.0)]:
            v = getattr(self, name)
            if type(v) not in (int, float) or not math.isfinite(v) or not lo <= v <= hi:
                raise ValueError('invalid_' + name)


def checked_text(text):
    if (not isinstance(text, str) or not text.strip() or len(text) > MAX_TEXT
            or any(ord(c) < 32 and c not in '\n\r\t' for c in text)):
        raise ValueError('invalid_tts_text')
    try:
        text.encode('utf-8', errors='strict')
    except UnicodeError:
        raise ValueError('invalid_tts_text') from None
    return text.strip()


def _verified(path, digest, max_bytes):
    if (not isinstance(digest, str) or len(digest) != 64
            or any(c not in '0123456789abcdefABCDEF' for c in digest)):
        raise PiperError('invalid_voice_hash')
    try:
        if not path.is_file() or not 0 < path.stat().st_size <= max_bytes:
            raise PiperError('voice_asset_missing_or_oversized')
        with path.open('rb') as f:
            actual = hashlib.file_digest(f, 'sha256').hexdigest()
    except OSError:
        raise PiperError('voice_asset_unreadable') from None
    if actual.lower() != digest.lower():
        raise PiperError('voice_asset_hash_mismatch')
    return path


@dataclass(frozen=True)
class PiperModel:
    voice_id: str
    folder: str
    model_sha256: str
    config_sha256: str
    license_accepted: bool = False
    license_id: str = VOICE_LICENSE

    def verify(self):
        if not isinstance(self.voice_id, str) or self.voice_id not in VOICE_SOURCES:
            raise PiperError('unknown_voice')
        if self.license_accepted is not True or self.license_id != VOICE_LICENSE:
            raise PiperError('voice_license_not_accepted')
        root = Path(self.folder)
        if not root.is_absolute():
            raise PiperError('voice_directory_not_absolute')
        root = root.resolve()
        model, config = root / 'model.onnx', root / 'config.json'
        if model.resolve().parent != root or config.resolve().parent != root:
            raise PiperError('voice_asset_outside_directory')
        return (_verified(model, self.model_sha256, 512 * 1024 * 1024),
                _verified(config, self.config_sha256, 1024 * 1024))


@dataclass(frozen=True)
class PcmAudio:
    rate: int
    pcm: bytes

    def __post_init__(self):
        if type(self.rate) is not int or not 8000 <= self.rate <= 48000:
            raise PiperError('invalid_sample_rate')
        if (type(self.pcm) is not bytes or not 0 < len(self.pcm) <= MAX_PCM
                or len(self.pcm) % 2):
            raise PiperError('invalid_pcm_audio')

    @property
    def seconds(self):
        return len(self.pcm) / (2 * self.rate)

    def wav_bytes(self):
        # No wave module needed in the frozen Node interpreter.
        n = len(self.pcm)
        return struct.pack('<4sI4s4sIHHIIHH4sI', b'RIFF', n + 36, b'WAVE',
                           b'fmt ', 16, 1, 1, self.rate, self.rate * 2, 2, 16,
                           b'data', n) + self.pcm


class PiperEngine:
    """Instantiate only in the isolated Voice Assistant Python child."""
    def __init__(self, spec, *, use_cuda=False):
        model, config = spec.verify()
        try:
            from importlib.metadata import version
            if version('piper-tts') != PIPER_VERSION:
                raise PiperError('piper_version_mismatch')
            from piper_tts import PiperVoice, SynthesisConfig
        except ImportError:
            raise PiperError('piper_runtime_missing') from None
        self._voice = PiperVoice.load(str(model), config_path=str(config), use_cuda=use_cuda)
        if use_cuda:
            session = self._voice.session
            if session.get_providers()[:1] != ['CUDAExecutionProvider']:
                raise PiperError('cuda_provider_not_active')
            session.disable_fallback()
        self._config = SynthesisConfig
        self._id = spec.voice_id
        self._lock = RLock()

    def synthesize(self, text, settings):
        text = checked_text(text)
        if not isinstance(settings, TtsSettings) or settings.voice_id != self._id:
            raise PiperError('voice_selection_mismatch')
        with self._lock:
            if self._voice is None:
                raise PiperError('piper_closed')
            params = dict(volume=settings.volume, length_scale=1 / settings.speed)
            if settings.noise_factor != 1.0:
                params['noise_scale'] = float(self._voice.config.noise_scale) * settings.noise_factor
            if settings.rhythm_factor != 1.0:
                params['noise_w_scale'] = float(self._voice.config.noise_w_scale) * settings.rhythm_factor
            cfg = self._config(**params)
            audio = bytearray()
            rate = None
            for chunk in self._voice.synthesize(text, syn_config=cfg):
                data = chunk.audio_int16_bytes
                if (chunk.sample_width != 2 or chunk.sample_channels != 1
                        or type(data) is not bytes or len(data) % 2
                        or (rate is not None and rate != chunk.sample_rate)):
                    raise PiperError('invalid_piper_chunk')
                rate = chunk.sample_rate
                if len(audio) + len(data) > MAX_PCM:
                    raise PiperError('tts_audio_limit')
                audio.extend(data)
            return PcmAudio(rate, bytes(audio))

    def close(self):
        with self._lock:
            self._voice = None
