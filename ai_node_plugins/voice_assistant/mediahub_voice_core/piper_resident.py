"""DEV resident CUDA Piper. Shared manager, explicit cold/warm budgets.
No automatic registration with the plugin loader yet.
"""
from contextlib import contextmanager
from threading import Lock, Timer, get_ident
from uuid import uuid4
import math
from windows_compute_node.hardware.resource_manager import ResourceUnavailable
from .piper_node_cuda import NodePiperCuda, IsolatedPiper
from .node_resources import GpuCleanupUnconfirmed
from .piper_tts import PiperError


class ResidentPiperCuda(NodePiperCuda):
    def __init__(self, base, spec, manager, *, device_id, budget_mib,
                 warm_mib, idle_seconds=60):
        super().__init__(base, spec, manager, device_id=device_id, budget_mib=budget_mib)
        if type(warm_mib) is not int or not 0 < warm_mib <= budget_mib:
            raise ValueError('invalid_warm_budget')
        if type(idle_seconds) not in (int, float) or not math.isfinite(idle_seconds) or not 0 < idle_seconds <= 86400:
            raise ValueError('invalid_idle_timeout')
        self.manager, self.cold_mib, self.warm_mib = manager, budget_mib, warm_mib
        self.idle_seconds = idle_seconds
        self.owner = 'mediahub.voice_assistant.piper.resident:' + uuid4().hex
        self.lock = Lock()
        self.session = self.lease = self.timer = None
        self.generation = 0
        self.registered = False
        self.closed = False
        self.cleanup_required = False

    def _cancel_timer(self):
        self.generation += 1
        if self.timer is not None:
            self.timer.cancel()
            self.timer = None

    def _schedule(self):
        self._cancel_timer()
        if self.session is not None:
            self.timer = Timer(self.idle_seconds, self._idle, args=(self.generation,))
            self.timer.daemon = True
            self.timer.start()

    def _release(self):
        if self.lease is not None:
            if self.manager.release(self.lease) is not True:
                raise GpuCleanupUnconfirmed('piper_reservation_release_unconfirmed')
            self.lease = None

    def _stop(self):
        self.cleanup_required = True
        self._cancel_timer()
        if self.session is not None:
            self.session.close()
        if self.child is not None and not self.stopped():
            self.child.close()
        if not self.stopped():
            raise GpuCleanupUnconfirmed('piper_process_exit_unconfirmed')
        self.session = None
        self.child = None
        self._release()
        self.cleanup_required = False

    def _evict(self):
        # Manager owns the eviction marker. Never wait for another admission.
        if not self.lock.acquire(blocking=False):
            return False
        try:
            self._stop()
            self.registered = False
            return True
        except Exception:
            return False
        finally:
            self.lock.release()

    def _unload_guarded(self):
        self._stop()
        if self.registered:
            self.manager.unregister_model(self.owner)
            self.registered = False

    def _idle(self, generation):
        with self.lock:
            if generation != self.generation or self.closed:
                return
            try:
                with self.manager.model_use(self.owner):
                    self._unload_guarded()
            except Exception:
                # Preserve state and retry later; never release an uncertain lease.
                self._schedule()

    @contextmanager
    def admission(self):
        if not self.lock.acquire(blocking=False):
            raise PiperError('piper_cuda_admission_busy')
        try:
            if self.closed or self.cleanup_required or self.lease is not None:
                raise GpuCleanupUnconfirmed('piper_cleanup_required')
            with self.manager.model_use(self.owner):
                self._cancel_timer()
                if self.session is not None and self.stopped():
                    self._unload_guarded()
                try:
                    self.lease = self.manager.acquire(self.owner, self.device_id,
                        self.warm_mib if self.session is not None else self.cold_mib)
                except ResourceUnavailable:
                    self._schedule()
                    yield False
                    return
                self._owner_thread = get_ident()
                try:
                    yield True
                    if self.session is not None:
                        if self.stopped():
                            raise PiperError('resident_process_not_running')
                        if not self.registered:
                            self.manager.register_model(self.owner, self.device_id, self._evict)
                            self.registered = True
                    self._release()
                    self._schedule()
                except BaseException:
                    self._unload_guarded()
                    raise
                finally:
                    self._owner_thread = None
        finally:
            self.lock.release()

    def _invoke(self, text, settings):
        if self._owner_thread != get_ident():
            raise PiperError('cuda_admission_required')
        if self.session is None:
            self.session = IsolatedPiper(self.base, self.spec, process_factory=self._start)
        return self.session.synthesize(text, settings)

    def unload(self):
        """Explicit sleep/voice-switch hook; caller must provision the next voice."""
        if not self.lock.acquire(blocking=False):
            raise PiperError('piper_cuda_admission_busy')
        try:
            with self.manager.model_use(self.owner):
                self._unload_guarded()
        finally:
            self.lock.release()

    def close(self):
        """Terminal shutdown/reload hook; no new work after successful close."""
        if not self.lock.acquire(blocking=False):
            raise PiperError('piper_cuda_admission_busy')
        try:
            with self.manager.model_use(self.owner):
                self._unload_guarded()
                self.closed = True
        finally:
            self.lock.release()
