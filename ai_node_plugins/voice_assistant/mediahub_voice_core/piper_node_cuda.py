"""DEV one-shot Piper CUDA provider using the shared Node admission contract.

No resident GPU cache yet: the child is closed before releasing each lease.
Only trusted local provisioning supplies the model, UUID and budget.
"""
import os
from contextlib import contextmanager
from threading import get_ident
from pathlib import Path
from .wake_runtime import runtime_paths, _cfg, _environment, _Process, _plain_managed
from .piper_runtime import IsolatedPiper
from .piper_tts import PiperError
from .node_resources import NodeCudaAdmission
from .providers import Provider


def cuda_python(base):
    managed, cpu, _ = runtime_paths(base)
    return managed, cpu.parent.parent.with_name('venv_cuda') / 'Scripts' / 'python.exe'


def cuda_layout(base):
    managed, python = cuda_python(base)
    if Path(base).parent.name == 'voice_managed_runtime':
        try:
            _plain_managed(managed)
            _plain_managed(python)
            _plain_managed(python.parent.parent/'pyvenv.cfg')
            receipt = _plain_managed(Path(base)/'cuda_runtime_receipt.json')
            if not receipt.is_file():
                return False
        except (OSError,ValueError):
            return False
    cfg = _cfg(python)
    return (managed.is_file() and python.is_file() and bool(cfg.get('home'))
            and Path(cfg['home']).resolve() == managed.parent.resolve()
            and cfg.get('include-system-site-packages', '').lower() == 'false'
            and python.resolve() != managed.resolve())


class NodePiperCuda:
    def __init__(self, base, spec, manager, *, device_id, budget_mib):
        self.base, self.spec, self.device_id = base, spec, device_id
        self.child = None
        self._owner_thread = None
        self._admission = NodeCudaAdmission(manager, device_id=device_id,
                                           budget_mib=budget_mib, stopped=self.stopped)

    def stopped(self):
        if self.child is None:
            return True
        process = getattr(self.child, '_process', None)
        return process is not None and process.poll() is not None

    def ready(self):
        mask = os.environ.get('CUDA_VISIBLE_DEVICES')
        return cuda_layout(self.base) and (not mask or mask == self.device_id)

    def _start(self, command):
        if not self.ready() or not self.stopped():
            raise PiperError('cuda_runtime_not_ready')
        managed, python = cuda_python(self.base)
        env = _environment()
        env['CUDA_VISIBLE_DEVICES'] = self.device_id
        runner = Path(__file__).with_name('piper_cuda_runner.py').resolve()
        # Retain the process object even when initialization fails, so the
        # admission layer cannot accidentally release an unconfirmed lease.
        self.child = _Process.__new__(_Process)
        self.child.__init__([str(python), '-I', '-B', '-u', str(runner),
                            str(managed.parent), str(python.parent.parent), command[-1]],
                           environment=env)
        return self.child

    @contextmanager
    def admission(self):
        with self._admission() as granted:
            if granted:
                self._owner_thread = get_ident()
            try:
                yield granted
            finally:
                if granted:
                    self._owner_thread = None

    def _invoke(self, text, settings):
        # Called only by the admission-wrapped provider below.
        if self._owner_thread != get_ident():
            raise PiperError('cuda_admission_required')
        session = IsolatedPiper(self.base, self.spec, process_factory=self._start)
        try:
            return session.synthesize(text, settings)
        finally:
            session.close()

    def provider(self):
        return Provider(self.ready, self._invoke)

    def close(self):
        if self.child is not None and not self.stopped():
            self.child.close()
        self._admission.recover()
