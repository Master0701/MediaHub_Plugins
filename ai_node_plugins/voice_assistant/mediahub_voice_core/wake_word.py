"""Local wake-word adapter for an explicitly provisioned isolated Python runtime.

No network, microphone, installation or download at import time or during scoring.
Callers must supply trusted local model assets and a current ARMED ticket.
"""
from dataclasses import dataclass
import hashlib
import math
from pathlib import Path
from threading import RLock

from .voice_control import Phase

SAMPLE_RATE = 16000
FRAME_SAMPLES = 1280  # 80 ms, mono signed PCM16 little endian
FRAME_BYTES = FRAME_SAMPLES * 2
UPSTREAM_VERSION = '0.6.0'


class WakeWordError(RuntimeError):
    """Safe status reason, without paths, PCM or external exception contents."""


class WakeCleanupError(WakeWordError):
    """Owned wake worker closure not confirmed."""


@dataclass(frozen=True)
class ModelAsset:
    path: Path
    sha256: str

    def verified_path(self):
        path = Path(self.path)
        if not path.is_absolute() or path.suffix.lower() != '.onnx':
            raise WakeWordError('invalid_model_path')
        if (not isinstance(self.sha256, str) or len(self.sha256) != 64
                or any(c not in '0123456789abcdefABCDEF' for c in self.sha256)):
            raise WakeWordError('invalid_model_hash')
        try:
            if not path.is_file() or path.stat().st_size <= 0:
                raise WakeWordError('model_missing')
            with path.open('rb') as handle:
                actual = hashlib.file_digest(handle, 'sha256').hexdigest()
        except OSError:
            raise WakeWordError('model_unreadable') from None
        if actual.lower() != self.sha256.lower():
            raise WakeWordError('model_hash_mismatch')
        return path.resolve()


@dataclass(frozen=True)
class WakeModel:
    """Trusted provisioning metadata; not accepted from public job payloads."""
    phrase: str
    classifier: ModelAsset
    melspectrogram: ModelAsset
    embedding: ModelAsset
    score_key: str
    license_id: str
    license_accepted: bool = False

    def __post_init__(self):
        for name, limit in [('phrase', 64), ('score_key', 128), ('license_id', 128)]:
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip() or len(value) > limit:
                raise ValueError(f'Invalid {name}')
        if type(self.license_accepted) is not bool:
            raise TypeError('license_accepted must be bool')
        if any(not isinstance(a, ModelAsset) for a in
               (self.classifier, self.melspectrogram, self.embedding)):
            raise TypeError('Expected ModelAsset')
        if Path(self.classifier.path).name.casefold() == 'hey_jarvis_v0.1.onnx':
            if self.phrase.strip().casefold() != 'hey jarvis':
                raise ValueError('Stock Hey Jarvis model requires the matching phrase')
            if self.license_id != 'CC-BY-NC-SA-4.0':
                raise ValueError('Stock model requires its upstream license')

    def verify(self):
        if not self.license_accepted:
            raise WakeWordError('model_license_not_accepted')
        paths = tuple(a.verified_path() for a in
                      (self.classifier, self.melspectrogram, self.embedding))
        if len(set(paths)) != 3:
            raise WakeWordError('duplicate_model_assets')
        return paths


def validate_frame(pcm):
    if not isinstance(pcm, bytes) or len(pcm) != FRAME_BYTES:
        raise ValueError('Expected exactly 80 ms mono PCM16LE at 16000 Hz')


def checked_score(value):
    if isinstance(value, (bool, str, bytes)):
        raise WakeWordError('invalid_model_score')
    try:
        value = float(value)
    except (ValueError, TypeError, OverflowError):
        raise WakeWordError('invalid_model_score') from None
    if not math.isfinite(value) or not 0 <= value <= 1:
        raise WakeWordError('invalid_model_score')
    return value


class OpenWakeWordScorer:
    """Real library adapter; instantiate only inside the isolated runtime."""
    def __init__(self, spec):
        classifier, mel, embedding = spec.verify()
        try:
            from importlib.metadata import version
            if version('openwakeword') != UPSTREAM_VERSION:
                raise WakeWordError('unsupported_openwakeword_version')
            import numpy as np
            from openwakeword.model import Model
        except WakeWordError:
            raise
        except Exception:
            raise WakeWordError('wake_runtime_unavailable') from None
        try:
            self._model = Model(wakeword_models=[str(classifier)],
                                inference_framework='onnx', ncpu=1,
                                melspec_model_path=str(mel),
                                embedding_model_path=str(embedding))
        except Exception:
            raise WakeWordError('wake_model_load_failed') from None
        self._np = np
        self._score_key = spec.score_key

    def score(self, pcm):
        validate_frame(pcm)
        if self._model is None:
            raise WakeWordError('wake_model_closed')
        try:
            scores = self._model.predict(self._np.frombuffer(pcm, dtype='<i2').copy())
            if self._score_key not in scores:
                raise WakeWordError('expected_score_missing')
            return checked_score(scores[self._score_key])
        except WakeWordError:
            raise
        except Exception:
            raise WakeWordError('wake_inference_failed') from None

    def reset(self):
        if self._model is None:
            raise WakeWordError('wake_model_closed')
        try:
            self._model.reset()
        except Exception:
            raise WakeWordError('wake_reset_failed') from None

    def close(self):
        # Release our owned model instance. No external process or global cleanup.
        self._model = None


class WakeWordGate:
    """Ticket-gated scoring. No scoring while OFF, speaking, or processing.

    Caller must own the single audio stream and stop/disarm the gate on capture
    stop, suspend, reload or shutdown. Only the matching controller can accept a
    hit, even if a cancellation races an expensive score calculation.
    """
    def __init__(self, controller, model, factory=OpenWakeWordScorer):
        self._controller = controller
        self._spec = model
        self._factory = factory
        self._lock = RLock()
        self._ticket = None
        self._scorer = None
        self._closed = False
        self._disarmed_ticket = None

    def _active(self, ticket):
        snap = self._controller.snapshot()
        return (ticket == snap.ticket and snap.ticket.phase == Phase.ARMED
                and snap.settings.wake_word_enabled and not snap.missing)

    def _drop(self):
        old = self._scorer
        if old is not None:
            try:
                old.close()
            except Exception:
                raise WakeCleanupError('wake_worker_cleanup_uncertain') from None
        self._scorer = None
        self._ticket = None

    def feed(self, ticket, pcm):
        """One 80 ms frame. Return True only for an accepted activation."""
        validate_frame(pcm)
        with self._lock:
            if self._closed or ticket == self._disarmed_ticket:
                return False
            if not self._active(ticket):
                if self._ticket is not None and not self._active(self._ticket):
                    self._drop()
                return False
            settings = self._controller.snapshot().settings
            if settings.wake_word.strip().casefold() != self._spec.phrase.strip().casefold():
                self._drop()
                self._controller.fail(ticket)
                raise WakeWordError('wake_phrase_model_mismatch')
            try:
                if self._ticket != ticket:
                    self._drop()
                    # No download or implicit license acceptance; factory may fail.
                    self._spec.verify()
                    self._scorer = self._factory(self._spec)
                    self._ticket = ticket
                if not self._active(ticket):
                    self._drop()
                    return False
                score = checked_score(self._scorer.score(pcm))
                if not self._active(ticket):
                    self._drop()
                    return False
                if score >= settings.wake_threshold:
                    accepted = self._controller.wake_detected(ticket)
                    self._drop()
                    return accepted
                return False
            except Exception as exc:
                try:
                    self._drop()
                finally:
                    self._controller.fail(ticket)
                if isinstance(exc, WakeWordError):
                    raise
                raise WakeWordError('wake_provider_failed') from None

    def disarm(self):
        with self._lock:
            # Late frames of this capture session must not reopen the model.
            self._disarmed_ticket = self._controller.snapshot().ticket
            self._drop()

    def close(self):
        with self._lock:
            self._closed = True
            self._drop()
