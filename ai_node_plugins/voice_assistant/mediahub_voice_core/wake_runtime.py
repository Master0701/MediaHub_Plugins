"""CPU-only wake-word process boundary. No installs/downloads on use.

Only trusted local provisioning metadata is accepted. A runtime is dedicated to
Voice Assistant, never the Speech-to-Text venv or the frozen Node interpreter.
"""
from dataclasses import asdict
import base64
import json
import os
from pathlib import Path
from queue import Queue, Empty
import subprocess
import stat
from threading import RLock, Thread

from .wake_word import (ModelAsset, WakeModel, WakeWordError, WakeCleanupError, checked_score,
                        validate_frame, UPSTREAM_VERSION)

MANAGED_PYTHON = 'cpython-3.12.10-x64-astral-20250409'
STOCK_FILES = ('hey_jarvis_v0.1.onnx', 'melspectrogram.onnx', 'embedding_model.onnx')
RUNNER = Path(__file__).with_name('wake_runtime_runner.py').resolve()


def runtime_base():
    value = os.environ.get('MEDIAHUB_COMPUTE_RUNTIME')
    return Path(value).resolve() if value else Path.home() / '.mediahub' / 'compute_node'


def _plain_managed(path):
    path = Path(path).absolute()
    for item in [*reversed(path.parents), path]:
        try:
            info = item.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
            raise ValueError('linked_managed_voice_path')
    return path


def runtime_paths(base):
    base = Path(base).absolute()
    if base.parent.name == 'voice_managed_runtime' and base.name in ('piper','wake'):
        root = base.parent.parent
        return (root / 'private_python' / MANAGED_PYTHON / 'python.exe',
                _plain_managed(base / 'venv' / 'Scripts' / 'python.exe'),
                _plain_managed(root / 'voice_managed_models' / base.name))
    base = base.resolve()
    root = base / 'plugin_runtimes' / 'voice_assistant'
    return (base / 'private_python' / MANAGED_PYTHON / 'python.exe',
            root / 'venv' / 'Scripts' / 'python.exe', root / 'models')


def stock_model(folder, hashes, *, license_accepted=False):
    """Hashes must come from reviewed provisioning, not a public request."""
    if not isinstance(hashes, dict) or set(hashes) != set(STOCK_FILES):
        raise WakeWordError('model_hash_manifest_invalid')
    folder = Path(folder).resolve()
    assets = [ModelAsset(folder / name, hashes[name]) for name in STOCK_FILES]
    return WakeModel('Hey Jarvis', *assets, 'hey_jarvis_v0.1',
                     'CC-BY-NC-SA-4.0', license_accepted)


def _cfg(python):
    try:
        lines = (python.parent.parent / 'pyvenv.cfg').read_text(encoding='utf-8').splitlines()
        return dict((key.strip().lower(), value.strip()) for key, value in
                    (line.split('=', 1) for line in lines if '=' in line))
    except (OSError, ValueError):
        return {}


def check_layout(base):
    managed, python, models = runtime_paths(base)
    if not managed.is_file():
        return 'managed_python_missing'
    if not python.is_file():
        return 'voice_venv_missing'
    cfg = _cfg(python)
    home = cfg.get('home')
    if (not home or Path(home).resolve() != managed.parent.resolve()
            or cfg.get('include-system-site-packages', '').lower() != 'false'
            or python.resolve() == managed.resolve()):
        return 'voice_venv_not_isolated'
    return 'runtime_files_present_unverified'


def status(base):
    """Cheap read-only check. Never claim actual inference readiness."""
    return {'worker_available': False, 'reason': check_layout(base),
            'adapter_implemented': True, 'inference_verified': False,
            'runtime_version': UPSTREAM_VERSION, 'default_phrase': 'Hey Jarvis'}


def provisioning_plan(base):
    """Data for the future existing Plugin Manager; not executable commands."""
    managed, python, models = runtime_paths(base)
    return {'managed_python': str(managed), 'venv': str(python.parent.parent),
            'python_version': '3.12.10', 'package': 'openwakeword==0.6.0',
            'backend': 'onnx-cpu', 'model_directory': str(models),
            'model_files': list(STOCK_FILES), 'model_license': 'CC-BY-NC-SA-4.0',
            'requires_confirmation': True, 'requires_reviewed_hashes': True,
            'package_source': 'https://pypi.org/project/openwakeword/0.6.0/',
            'model_source': 'https://github.com/dscripka/openWakeWord/releases'}


def _environment():
    env = os.environ.copy()
    for key in list(env):
        if key.upper().startswith(('PYTHON', 'PIP_')) or key.upper() == 'VIRTUAL_ENV':
            env.pop(key)
    env['CUDA_VISIBLE_DEVICES'] = '-1'
    env['OMP_NUM_THREADS'] = '1'
    return env


class _Process:
    """Single owned child, one request at a time; bounded response and timeout."""
    def __init__(self, command, *, environment=None):
        self._lock = RLock()
        self._queue = Queue(maxsize=1)
        self._closed = False
        self._process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, env=_environment() if environment is None else environment, bufsize=0,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0) if os.name == 'nt' else 0)
        self._reader = Thread(target=self._read, daemon=True)
        self._reader.start()

    def _read(self):
        try:
            while True:
                line = self._process.stdout.readline(8193)
                if not line or len(line) > 8192 or not line.endswith(b'\n'):
                    self._queue.put(None, timeout=1)
                    return
                self._queue.put(line, timeout=1)
        except Exception:
            return

    def request(self, data, timeout):
        with self._lock:
            if self._closed or self._process.poll() is not None:
                raise WakeWordError('wake_child_closed')
            try:
                raw = json.dumps(data, allow_nan=False, separators=(',', ':')).encode() + b'\n'
                if len(raw) > 16384:
                    raise ValueError('oversized request')
                # Writing is included in the deadline, including an unresponsive child.
                written = Queue(maxsize=1)
                def write():
                    try:
                        view = memoryview(raw)
                        while view:
                            n = self._process.stdin.write(view)
                            if not n:
                                raise OSError('pipe closed')
                            view = view[n:]
                        written.put(True)
                    except Exception:
                        written.put(False)
                import time
                deadline = time.monotonic() + timeout
                Thread(target=write, daemon=True).start()
                if not written.get(timeout=timeout):
                    raise OSError('pipe closed')
                line = self._queue.get(timeout=max(0.001, deadline-time.monotonic()))
                if line is None:
                    raise ValueError('child closed')
                result = json.loads(line)
                if not isinstance(result, dict) or result.get('id') != data['id'] or result.get('ok') is not True:
                    raise ValueError('child response invalid')
                return result
            except (Empty, OSError, ValueError, TypeError, KeyError):
                self.close()
                raise WakeWordError('wake_child_failed_or_timeout') from None

    def close(self):
        with self._lock:
            if self._closed:
                return
            if self._process.poll() is None:
                self._process.terminate()
                try:
                    self._process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    self._process.kill()
                    self._process.wait(timeout=3)
            self._closed = True
            for pipe in (self._process.stdin, self._process.stdout):
                pipe.close()
            self._reader.join(timeout=2)


_uncertain_wake_workers = []


class IsolatedWakeWordScorer:
    """Factory compatible with WakeWordGate. Startup loads exactly one model."""
    def __init__(self, base, spec):
        if _uncertain_wake_workers:
            raise WakeCleanupError('wake_worker_cleanup_uncertain')
        spec.verify()
        if check_layout(base) != 'runtime_files_present_unverified':
            raise WakeWordError('wake_runtime_unavailable')
        managed, python, _ = runtime_paths(base)
        self._lock = RLock()
        self._sequence = 0
        self._child = _Process([str(python), '-I', '-B', '-u', str(RUNNER), str(managed.parent), str(python.parent.parent)])
        try:
            payload = asdict(spec)
            for key in ('classifier', 'melspectrogram', 'embedding'):
                payload[key]['path'] = str(payload[key]['path'])
            self._request('load', 45, model=payload)
        except BaseException:
            self.close()
            raise

    def _request(self, operation, timeout, **fields):
        self._sequence += 1
        return self._child.request({'id': self._sequence, 'op': operation, **fields}, timeout)

    def score(self, pcm):
        validate_frame(pcm)
        with self._lock:
            try:
                return checked_score(self._request('score', 5,
                    pcm=base64.b64encode(pcm).decode('ascii')).get('score'))
            except BaseException:
                self.close()
                raise

    def reset(self):
        with self._lock:
            try:
                self._request('reset', 5)
            except BaseException:
                self.close()
                raise

    def close(self):
        with self._lock:
            try:
                self._child.close()
            except Exception:
                if self not in _uncertain_wake_workers:
                    _uncertain_wake_workers.append(self)
                raise WakeCleanupError('wake_worker_cleanup_uncertain') from None
            if self in _uncertain_wake_workers:
                _uncertain_wake_workers.remove(self)


class _WakeLease:
    def __init__(self, owner):
        self._owner=owner
        self._closed=False

    def score(self, pcm):
        if self._closed or self._owner._active is not self:
            raise WakeWordError('wake_lease_closed')
        return self._owner._scorer.score(pcm)

    def close(self):
        if not self._closed:
            self._closed=True
            if self._owner._active is self:
                self._owner._active=None


class ResidentWakeFactory:
    """One CPU child per explicitly started local service. Single owner thread.
    A gate still owns only one ticket. Its close releases the lease, not the child.
    Before a new ticket scores anything, clear the previous audio/prediction state.
    The service must close this factory when it exits, even on failure/cancellation.
    """
    def __init__(self, base, spec):
        self._base=base
        self._spec=spec
        self._scorer=None
        self._active=None
        self._closed=False

    def _acquire(self, spec):
        if self._closed or self._active is not None or spec != self._spec:
            raise WakeWordError('wake_resident_unavailable')
        if self._scorer is None:
            self._scorer=IsolatedWakeWordScorer(self._base, spec)
        else:
            self._scorer.reset()
        lease=_WakeLease(self)
        self._active=lease
        return lease

    def __call__(self, controller, _settings):
        from .wake_word import WakeWordGate
        if self._closed:
            raise WakeWordError('wake_resident_closed')
        return WakeWordGate(controller,self._spec,self._acquire)

    def close(self):
        self._closed=True
        if self._active is not None:
            self._active.close()
        if self._scorer is not None:
            self._scorer.close()  # retain reference if closure is uncertain
            self._scorer=None


def isolated_gate(controller, base, spec):
    """Use from the trusted future capture adapter, never directly from API jobs."""
    from .wake_word import WakeWordGate
    return WakeWordGate(controller, spec, lambda model: IsolatedWakeWordScorer(base, model))


def probe_model(base, spec):
    """Explicit offline smoke probe; silence is not a recognition-quality test."""
    from .wake_word import FRAME_BYTES
    from time import perf_counter
    start = perf_counter()
    scorer = IsolatedWakeWordScorer(base, spec)
    try:
        load_seconds = perf_counter() - start
        start = perf_counter()
        scores = [scorer.score(bytes(FRAME_BYTES)) for _ in range(20)]
        return {'inference_verified': True, 'backend': 'onnx-cpu',
                'frames': len(scores), 'model_load_seconds': load_seconds,
                'mean_frame_seconds': (perf_counter()-start)/len(scores),
                'max_silence_score': max(scores), 'recognition_verified': False}
    finally:
        scorer.close()
