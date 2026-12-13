"""VA-005c.1: one-shot CUDA admission using the *existing* Windows Node manager.

DEV-only composition helper. The caller must pass the shared manager instance,
resolved CUDA UUID and an explicit budget. Do not use for cached resident models.
The runtime owns process termination and must confirm it before release.
"""
from contextlib import contextmanager
import re
from threading import Lock
from uuid import uuid4

from windows_compute_node.hardware.resource_manager import ResourceManager, ResourceUnavailable


class GpuCleanupUnconfirmed(RuntimeError):
    """The GPU reservation must remain held until the owned runtime has stopped."""


class NodeCudaAdmission:
    def __init__(self, manager, *, device_id, budget_mib, stopped):
        if not isinstance(manager, ResourceManager):
            raise TypeError('shared_node_resource_manager_required')
        if not isinstance(device_id, str) or not re.fullmatch(
                r'GPU-[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}', device_id):
            raise ValueError('resolved_cuda_uuid_required')
        if type(budget_mib) is not int or budget_mib <= 0 or not callable(stopped):
            raise ValueError('invalid_cuda_admission_settings')
        self._manager = manager
        self._device_id = device_id
        self._budget_mib = budget_mib
        self._stopped = stopped
        self._owner = 'mediahub.voice_assistant.piper:' + uuid4().hex
        self._lock = Lock()
        self._lease = None

    def _confirmed_stopped(self):
        try:
            return self._stopped() is True
        except Exception:
            return False

    def _release_confirmed(self):
        if not self._confirmed_stopped():
            raise GpuCleanupUnconfirmed('piper_process_exit_unconfirmed')
        if self._lease is not None:
            if self._manager.release(self._lease) is not True:
                raise GpuCleanupUnconfirmed('piper_reservation_release_unconfirmed')
            self._lease = None

    @contextmanager
    def __call__(self):
        """Pass this callable to VoiceProviders.cuda_admission.

        Only *admission* denial yields False. Inference and cleanup failures
        propagate and cannot trigger automatic CPU fallback. A quarantined
        reservation is never silently dropped.
        """
        if not self._lock.acquire(blocking=False):
            raise RuntimeError('piper_cuda_admission_busy')
        try:
            if self._lease is not None or not self._confirmed_stopped():
                raise GpuCleanupUnconfirmed('piper_cleanup_required')
            try:
                self._lease = self._manager.acquire(self._owner, self._device_id,
                                                    self._budget_mib)
            except ResourceUnavailable:
                yield False
                return
            try:
                yield True
            finally:
                self._release_confirmed()
        finally:
            self._lock.release()

    def recover(self):
        """Explicit cleanup acknowledgement, never terminates another process."""
        if not self._lock.acquire(blocking=False):
            raise RuntimeError('piper_cuda_admission_busy')
        try:
            self._release_confirmed()
        finally:
            self._lock.release()
