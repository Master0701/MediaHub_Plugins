"""DEV local profile selection and lifecycle; no remote job registration."""
from threading import RLock
from .piper_tts import PiperModel, PiperError, TtsSettings, checked_text
from .piper_runtime import IsolatedPiper, model_folder
from .piper_resident import ResidentPiperCuda
from .providers import ProviderUnavailable
from pathlib import Path


class PiperLifecycle:
    def __init__(self, base, manager):
        self.base, self.manager = base, manager
        self.lock = RLock()
        self.cpu = self.cuda = self.spec = None
        self.state = 'ready'
        self.backend = 'auto'
        self.fallback = True
        self.failed = False
        self.settings = None
        self.last_backend = None

    def _clear(self):
        self.last_backend = None
        self.failed = True
        if self.cuda is not None:
            self.cuda.close()
            self.cuda = None
        if self.cpu is not None:
            self.cpu.close()
            self.cpu = None
        self.failed = False

    def configure(self, spec, *, backend='auto', cpu_fallback=True,
                  device_id=None, budget_mib=None, warm_mib=None, idle_seconds=60, tts_settings=None):
        with self.lock:
            if self.state != 'ready':
                raise PiperError('piper_not_ready')
            if backend not in ('auto', 'cpu', 'cuda') or type(cpu_fallback) is not bool:
                raise ValueError('invalid_backend_policy')
            if not isinstance(spec, PiperModel) or Path(spec.folder).resolve() != model_folder(self.base, spec.voice_id).resolve():
                raise PiperError('voice_directory_mismatch')
            spec.verify()
            if tts_settings is None:
                tts_settings = TtsSettings(voice_id=spec.voice_id)
            if not isinstance(tts_settings, TtsSettings) or tts_settings.voice_id != spec.voice_id:
                raise PiperError('voice_selection_mismatch')
            candidate = None
            if backend != 'cpu' and device_id is not None:
                candidate = ResidentPiperCuda(self.base, spec, self.manager,
                    device_id=device_id, budget_mib=budget_mib, warm_mib=warm_mib,
                    idle_seconds=idle_seconds)
            elif backend != 'cpu' and not cpu_fallback:
                raise ProviderUnavailable('cuda_not_configured')
            # Candidate has not started any process. Never replace an uncertain old session.
            self._clear()
            self.spec, self.cuda, self.backend, self.fallback = spec, candidate, backend, cpu_fallback
            self.settings = tts_settings

    def synthesize(self, text, settings=None):
        with self.lock:
            if self.state != 'ready' or self.failed or self.spec is None:
                raise PiperError('piper_not_ready')
            self.last_backend = None
            text = checked_text(text)
            settings = settings if settings is not None else self.settings
            if not isinstance(settings, TtsSettings) or settings.voice_id != self.spec.voice_id:
                raise PiperError('voice_selection_mismatch')
            if self.cuda is not None and self.cuda.cleanup_required:
                raise PiperError("piper_cleanup_required")
            if self.cuda is not None and self.cuda.ready():
                with self.cuda.admission() as granted:
                    if granted:
                        # CPU cache is not needed while CUDA is admitted.
                        if self.cpu is not None:
                            self.failed = True
                            self.cpu.close()
                            self.cpu = None
                            self.failed = False
                        audio = self.cuda.provider().call(text, settings)
                if granted:
                    # Only publish success after the shared admission context closed.
                    self.last_backend = 'cuda'
                    return audio
            if self.backend != 'cpu' and not self.fallback:
                raise ProviderUnavailable('cuda_not_admitted')
            if self.cpu is None:
                self.cpu = IsolatedPiper(self.base, self.spec)
            try:
                audio = self.cpu.synthesize(text, settings)
                self.last_backend = 'cpu'
                return audio
            except BaseException:
                self.failed = True
                self.cpu.close()
                self.cpu = None
                self.failed = False
                raise

    def sleep(self):
        with self.lock:
            if self.state == 'closed':
                return
            self.last_backend = None
            self.failed = True
            if self.cuda is not None:
                self.cuda.unload()
            if self.cpu is not None:
                self.cpu.close()
                self.cpu = None
            self.failed = False
            self.state = 'sleeping'

    def wake(self):
        with self.lock:
            if self.state == 'sleeping' and not self.failed:
                self.state = 'ready'

    def close(self):
        with self.lock:
            if self.state != 'closed':
                self._clear()
                self.state = 'closed'
