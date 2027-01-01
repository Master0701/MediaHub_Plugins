"""Opt-in, local-only llama-server lifecycle for the Windows Compute Node."""
from __future__ import annotations

import atexit
import json
import os
import re
import shutil
import subprocess
import threading
from contextlib import ExitStack
from pathlib import Path
from urllib.parse import urlsplit

try:
    from .node_install_adapter import MODEL_FILES, LEGACY_MODEL
    from .runtime_manager import plan_launch
    from .server_control import server_health, launch_foreground, stop_process, LaunchCleanupError
except ImportError:
    from node_install_adapter import MODEL_FILES, LEGACY_MODEL
    from runtime_manager import plan_launch
    from server_control import server_health, launch_foreground, stop_process, LaunchCleanupError

_lock = threading.Lock()
_owned_process = None
_owned_mode = None
_owned_log = None
_owned_port = None
_owned_gpu_uuid = None
_owned_context_tokens = None
_owned_model = None
_managed_manager = None
_managed_poisoned = False
_quarantine_lease = None
_gpu_admission = threading.Lock()
_idle_timer = None
_idle_generation = 0
_GPU_OWNER = "mediahub.interaktions_ki.llama"
_GPU_UUID = re.compile(r"GPU-[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}\Z")


def _installed_runtime() -> Path:
    # .../runtime/plugins/mediahub.interaktions_ki/auto_server.py
    return Path(__file__).resolve().parents[2]


def _paths(mode: str, runtime_root: Path | None = None) -> tuple[Path, Path]:
    root = Path(runtime_root or os.environ.get('MEDIAHUB_COMPUTE_RUNTIME') or _installed_runtime())
    base = root / 'plugin_runtimes' / 'interaktions_ki'
    binary = base / ('llama_cuda' if mode == 'cuda' else 'llama_cpu') / 'llama-server.exe'
    model_id = configured_model(root)
    model = base / 'models' / model_id / MODEL_FILES[model_id]
    return binary, model


def configured_model(runtime_root: Path | None = None) -> str:
    root = Path(runtime_root or os.environ.get('MEDIAHUB_COMPUTE_RUNTIME') or _installed_runtime())
    path = root / 'plugin_runtimes' / 'interaktions_ki' / 'launch_config.json'
    if not path.is_file():
        return LEGACY_MODEL
    config = json.loads(path.read_text(encoding='utf-8-sig'))
    if config.get('schema') != 1 or config.get('approved') is not True:
        raise RuntimeError('Ungueltige Modellkonfiguration')
    model_id = config.get('model_id', LEGACY_MODEL)
    if not isinstance(model_id, str) or model_id not in MODEL_FILES:
        raise RuntimeError('Unbekanntes konfiguriertes KI-Modell')
    if config.get('model_file', MODEL_FILES[model_id]) != MODEL_FILES[model_id]:
        raise RuntimeError('Konfigurierte GGUF-Datei stimmt nicht mit Modell-ID ueberein')
    return model_id


def configured_mode(runtime_root: Path | None = None) -> str | None:
    """Read the same approved profile used for launch; never contact the server."""
    root = Path(runtime_root or os.environ.get('MEDIAHUB_COMPUTE_RUNTIME') or _installed_runtime())
    config_file = root / 'plugin_runtimes' / 'interaktions_ki' / 'launch_config.json'
    if config_file.is_file():
        config = json.loads(config_file.read_text(encoding='utf-8-sig'))
        if config.get('schema') != 1 or config.get('approved') is not True or config.get('profile') not in ('cpu', 'cuda'):
            raise RuntimeError('Ungueltige bestaetigte llama-Konfiguration')
        mode = config['profile']
    elif os.environ.get('MEDIAHUB_LLAMA_AUTOSTART') == '1':
        mode = os.environ.get('MEDIAHUB_LLAMA_MODE', 'cuda').lower()
    else:
        return
    return mode


def configured_context_tokens(runtime_root: Path) -> int:
    """Optional local approved managed-CUDA profile; not a job parameter."""
    path = Path(runtime_root) / 'plugin_runtimes' / 'interaktions_ki' / 'launch_config.json'
    if not path.is_file():
        return 16384
    config = json.loads(path.read_text(encoding='utf-8-sig'))
    value = config.get('context_tokens', 16384)
    if (type(value) is not int or value not in (4096, 8192, 16384)
            or config.get('schema') != 1 or config.get('approved') is not True
            or config.get('profile') != 'cuda'):
        raise ValueError('Invalid approved CUDA context profile')
    return value


def owned_cpu_process():
    with _lock:
        return _owned_process if _owned_mode == 'cpu' else None


def inference_checkpoint():
    """Capture an owned-process log boundary BEFORE submitting a CPU request.

    Only the serialized MediaHub access may submit to this managed endpoint.
    Unknown log formats, rotation, multiple tasks and missing ownership fail closed.
    No health request, inference, process action or log contents leave this helper.
    """
    with _lock:
        if _owned_mode != 'cpu' or _owned_process is None or _owned_log is None:
            return None
        try:
            if _owned_process.poll() is not None:
                return None
            path = Path(_owned_log)
            stat = path.stat()
            # Include a bounded prefix hash to detect truncation/replacement.
            with path.open('rb') as stream:
                prefix = stream.read(min(stat.st_size, 4096))
            return (_owned_process, path, stat.st_dev, stat.st_ino,
                    stat.st_size, prefix)
        except OSError:
            return None


def inference_completion(checkpoint):
    """Return evidence only for the single task after the captured boundary."""
    if checkpoint is None:
        return None
    proc, path, device, inode, offset, prefix = checkpoint
    if proc.poll() is not None:
        return 'process_exited'
    with _lock:
        if proc is not _owned_process or _owned_mode != 'cpu' or str(path) != str(_owned_log):
            return None
        try:
            with path.open('rb') as stream:
                stat = os.fstat(stream.fileno())
                if (stat.st_dev, stat.st_ino) != (device, inode) or stat.st_size < offset:
                    return None
                if stream.read(len(prefix)) != prefix or stat.st_size - offset > 1024 * 1024:
                    return None
                stream.seek(offset)
                raw = stream.read(1024 * 1024 + 1)
            # Never accept an incomplete last log record.
            text = raw[:raw.rfind(b'\n') + 1].decode('utf-8', errors='replace')
        except OSError:
            return None
    launches = list(re.finditer(r'slot\s+launch_slot_.*?id\s+(\d+)\s*\|\s*task\s+(\d+)\s*\|\s*processing task', text))
    if len(launches) != 1:
        return None
    launch = launches[0]
    slot, task = launch.groups()
    release = re.search(r'slot\s+release.*?id\s+' + slot + r'\s*\|\s*task\s+' + task
                        + r'\s*\|\s*stop processing:', text[launch.end():])
    return 'task_released' if release else None


def _cpu_test_command(command, mode):
    """Use the verified CPU profile by default; leave CUDA untouched.

    The launch planner's other arguments remain intact. Explicit values for
    these options in the approved launch plan take precedence.
    """
    if mode != 'cpu':
        return command
    command = list(command)
    configured = set()
    options_with_value = ('--threads-batch', '--parallel', '--ctx-size', '--cache-ram')
    for arg in command:
        for option in options_with_value:
            if arg == option or arg.startswith(option + '='):
                configured.add(option)
        if arg in ('--cache-prompt', '--no-cache-prompt', '--no-context-shift', '--context-shift'):
            configured.add(arg)
    for option, value in (('--threads-batch', '8'), ('--parallel', '1'),
                          ('--ctx-size', '16384'), ('--cache-ram', '0')):
        if option not in configured:
            command.extend((option, value))
    if '--cache-prompt' not in configured and '--no-cache-prompt' not in configured:
        command.append('--cache-prompt')
    if '--no-context-shift' not in configured and '--context-shift' not in configured:
        command.append('--no-context-shift')
    return command


def ensure_running(endpoint: str, runtime_root: Path | None = None, *,
                   gpu_uuid: str | None = None, environment: dict[str, str] | None = None) -> None:
    """Start only a confirmed local installation or explicit legacy opt-in."""
    root = Path(runtime_root or os.environ.get('MEDIAHUB_COMPUTE_RUNTIME') or _installed_runtime())
    mode = configured_mode(root)
    if mode is None:
        with _lock:
            if gpu_uuid is not None or _managed_manager is not None:
                raise RuntimeError('Managed llama profile changed; node maintenance required')
        return
    parsed = urlsplit(endpoint)
    if parsed.scheme != 'http' or parsed.hostname not in ('127.0.0.1', 'localhost', '::1') or not parsed.port:
        raise RuntimeError('Autostart ist ausschliesslich fuer lokalen Loopback erlaubt')
    global _owned_process, _owned_mode, _owned_log, _owned_port, _owned_gpu_uuid, _owned_context_tokens
    global _owned_model
    context_tokens = configured_context_tokens(root) if gpu_uuid is not None else None
    binary, model = _paths(mode, root)
    with _lock:
        if gpu_uuid is None and _managed_manager is not None:
            raise RuntimeError('Managed llama-server cannot be accessed through legacy path')
        if gpu_uuid is not None and mode != 'cuda':
            raise RuntimeError('Approved CUDA profile changed')
        if server_health(parsed.port).get('reachable'):
            if not (_owned_process is not None and _owned_process.poll() is None
                    and _owned_mode == mode and _owned_port == parsed.port
                    and _owned_model == model):
                raise RuntimeError('Fremder llama-server oder anderes Modell aktiv; Node-Neustart erforderlich')
            if gpu_uuid is not None and not (_owned_process is not None
                    and _owned_process.poll() is None and _owned_mode == 'cuda'
                    and _owned_port == parsed.port and _owned_gpu_uuid == gpu_uuid):
                raise RuntimeError('Unowned llama-server cannot be GPU-managed')
            if gpu_uuid is not None and _owned_context_tokens is not None and _owned_context_tokens != context_tokens:
                raise RuntimeError('Managed CUDA context changed; stop via node maintenance first')
            return
        if _owned_process is not None and _owned_process.poll() is None:
            raise RuntimeError('Eigener llama-server laeuft, antwortet aber nicht')
        if mode not in ('cpu', 'cuda'):
            raise ValueError('MEDIAHUB_LLAMA_MODE muss cpu oder cuda sein')
        plan = plan_launch(binary_path=str(binary), model_path=str(model),
                           mode='gpu' if mode == 'cuda' else 'cpu',
                           gpu_layers=99 if mode == 'cuda' else 0,
                           cpu_threads=4, port=parsed.port,
                           **({"devices": ["CUDA0"]} if gpu_uuid is not None else {}))
        # Neuere llama.cpp-Builds zeigen GPU-Offload nicht immer mit Log-Level 3.
        # Debug-Log-Level nur fuer CUDA aktivieren, um echte Offload-Meldungen zu erhalten.
        if mode == 'cuda':
            plan['command'] = [*plan['command'], '-lv', '4']
        plan['command'] = _cpu_test_command(plan['command'], mode)
        if gpu_uuid is not None:
            # Bound KV cache and concurrent slots for the initial admission policy.
            plan['command'].extend(('--ctx-size', str(context_tokens), '--parallel', '1'))
        log_path = str(root / 'logs' / ('llama-' + mode + '.log'))
        kwargs = {'environment': environment} if environment is not None else {}
        try:
            result = launch_foreground(plan, confirmed=True, startup_seconds=120, log_path=log_path, **kwargs)
        except LaunchCleanupError as exc:
            _owned_process = exc.process
            _owned_mode, _owned_log, _owned_port, _owned_gpu_uuid = mode, log_path, parsed.port, gpu_uuid
            _owned_context_tokens = context_tokens
            _owned_model = model
            raise
        _owned_process = result['process']
        _owned_mode = mode
        _owned_log = log_path
        _owned_port = parsed.port
        _owned_gpu_uuid = gpu_uuid
        _owned_context_tokens = context_tokens
        _owned_model = model


def backend_evidence(endpoint: str) -> dict:
    """Report only verified execution; never infer CUDA from the request."""
    parsed = urlsplit(endpoint)
    with _lock:
        if (_owned_process is None or _owned_process.poll() is not None
                or parsed.hostname not in ('127.0.0.1', 'localhost', '::1')):
            return {'backend_used': None, 'backend_verified': False,
                    'reason': 'external_or_unowned_server'}
        mode, path, pid = _owned_mode, _owned_log, _owned_process.pid
        model_id = _owned_model.parent.name if _owned_model else None
    return {**process_backend_evidence(mode, path, pid), 'model_used': model_id}


def process_backend_evidence(mode, path, pid):
    """Evidence for an explicitly owned process, independent of global slot."""
    if mode == 'cpu':
        return {'backend_used': 'cpu', 'backend_verified': True,
                'evidence': 'owned_llama_process_cpu_mode_gpu_layers_0'}
    if mode != 'cuda' or not path:
        return {'backend_used': None, 'backend_verified': False,
                'reason': 'unknown_launch_mode'}
    try:
        with Path(path).open('rb') as log_file:
            head = log_file.read(262144)
            log_file.seek(0, 2)
            end = log_file.tell()
            log_file.seek(max(0, end - 131072))
            tail = log_file.read(131072)
        content = (head + b'\n' + tail).decode('utf-8', errors='replace')
    except OSError:
        content = ''
    # Nur tatsaechlich ausgelagerte GPU-Schichten zaehlen, niemals die
    # angeforderte Einstellung --n-gpu-layers 99 oder die Chat-Geschwindigkeit.
    patterns = (
        r'offloaded\s+(\d+)\s*/\s*(\d+)\s+layers\s+to\s+GPU',
        r'offloaded\s+(\d+)\s+layers\s+to\s+GPU',
        r'offloading\s+(\d+)\s+repeating\s+layers\s+to\s+GPU',
    )
    for pattern in patterns:
        match = re.search(pattern, content, re.I)
        if match and int(match.group(1)) > 0:
            return {'backend_used': 'cuda', 'backend_verified': True,
                    'gpu_layers_offloaded': int(match.group(1)),
                    'evidence': 'llama_cpp_startup_log_offloaded_layers'}

    # Fallback: nvidia-smi belegt die Nutzung nur, wenn GENAU der von diesem
    # Worker gestartete PID als CUDA-Compute-Prozess mit >0 MiB erscheint.
    # Bei WDDM/N/A oder fehlendem nvidia-smi bewusst NICHT als PASS werten.
    executable = shutil.which('nvidia-smi')
    if executable:
        try:
            completed = subprocess.run(
                [executable, '--query-compute-apps=pid,used_gpu_memory',
                 '--format=csv,noheader,nounits'],
                capture_output=True, text=True, timeout=8, check=False,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
            )
            if completed.returncode == 0:
                for line in completed.stdout.splitlines():
                    fields = [field.strip() for field in line.split(',')]
                    if len(fields) < 2 or fields[0] != str(pid):
                        continue
                    memory = re.search(r'^\d+', fields[1])
                    if memory and int(memory.group()) > 0:
                        return {'backend_used': 'cuda', 'backend_verified': True,
                                'gpu_memory_mib': int(memory.group()),
                                'evidence': 'nvidia_smi_owned_process_gpu_memory'}
        except (OSError, subprocess.TimeoutExpired):
            pass
    return {'backend_used': None, 'backend_verified': False,
            'reason': 'cuda_offload_not_confirmed_in_llama_log_or_nvidia_smi'}


def _cancel_idle_locked():
    global _idle_timer, _idle_generation
    _idle_generation += 1
    if _idle_timer is not None:
        _idle_timer.cancel()
        _idle_timer = None


def _expire_voice_idle(generation, manager):
    # Same lock order as an inference/maintenance request. No active server
    # can be stopped; stale callbacks cannot affect a newer process or turn.
    global _managed_manager, _managed_poisoned
    with _gpu_admission:
        with _lock:
            if generation != _idle_generation or _managed_manager is not manager or _managed_poisoned:
                return
        try:
            with manager.model_use(_GPU_OWNER):
                with _lock:
                    if generation != _idle_generation or _managed_manager is not manager or _managed_poisoned:
                        return
                    try:
                        _stop_locked()
                        manager.unregister_model(_GPU_OWNER)
                        _managed_manager = None
                    except Exception:
                        _managed_poisoned = True
        except RuntimeError:
            # Manager is evicting this owner. Its callback owns cleanup.
            return


def _schedule_voice_idle_locked(manager, seconds):
    global _idle_timer
    _cancel_idle_locked()
    if seconds is not None:
        _idle_timer = threading.Timer(seconds, _expire_voice_idle, args=(_idle_generation, manager))
        _idle_timer.daemon = True
        _idle_timer.start()


def _stop_locked() -> None:
    global _owned_process, _owned_mode, _owned_log, _owned_port, _owned_gpu_uuid, _managed_poisoned, _owned_context_tokens
    _cancel_idle_locked()
    if _owned_process is not None:
        stop_process(_owned_process)
        if _owned_process.poll() is None:
            raise RuntimeError('llama-server stop not confirmed')
    _owned_process = _owned_mode = _owned_log = _owned_port = _owned_gpu_uuid = None
    global _owned_model
    _owned_context_tokens = None
    _owned_model = None
    _managed_poisoned = False


def _evict_managed() -> bool:
    # Manager calls outside its lock, with owner marked as evicting.
    global _managed_manager, _managed_poisoned
    with _lock:
        if _managed_poisoned:
            return False
        try:
            _stop_locked()
        except Exception:
            _managed_poisoned = True
            return False
        _managed_manager = None
    return True


def stop_owned() -> None:
    global _managed_manager, _quarantine_lease
    # Node lifecycle excludes new jobs during maintenance. The admission
    # lock also protects callers outside the dispatcher.
    with _gpu_admission:
        with _lock:
            manager = _managed_manager
        with ExitStack() as stack:
            if manager is not None:
                stack.enter_context(manager.model_use(_GPU_OWNER))
            with _lock:
                _stop_locked()
                if manager is not None:
                    manager.unregister_model(_GPU_OWNER)
                    if _quarantine_lease is not None:
                        manager.release(_quarantine_lease)
                        _quarantine_lease = None
                _managed_manager = None


def cuda_launch_environment() -> tuple[str, dict[str, str]]:
    """Choose one actual NVIDIA UUID, never expand inherited visibility."""
    executable = shutil.which('nvidia-smi')
    if not executable:
        raise RuntimeError('NVIDIA-SMI unavailable')
    result = subprocess.run([executable, '--query-gpu=uuid', '--format=csv,noheader,nounits'],
                            capture_output=True, text=True, timeout=5, check=True,
                            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    devices = [line.strip() for line in result.stdout.splitlines() if line.strip()]
    if not devices or len(set(devices)) != len(devices) or any(not _GPU_UUID.fullmatch(u) for u in devices):
        raise RuntimeError('Invalid CUDA GPU identities')
    env = os.environ.copy()
    inherited = env.get('CUDA_VISIBLE_DEVICES')
    if inherited is not None:
        permitted = {v.strip() for v in inherited.split(',')}
        devices = [u for u in devices if u in permitted]
    explicit = env.get('MEDIAHUB_LLAMA_GPU_UUID')
    if explicit is not None:
        devices = [u for u in devices if u == explicit]
    if len(devices) != 1:
        raise RuntimeError('Managed CUDA needs one unambiguous permitted GPU UUID')
    env['CUDA_VISIBLE_DEVICES'] = devices[0]
    return devices[0], env


def cuda_budget_mib(model: Path, *, warm: bool) -> int:
    """Initial estimate, not measured VRAM: GGUF size plus bounded overhead."""
    if warm:
        return 1024
    size = model.stat().st_size
    if size <= 0:
        raise RuntimeError('Empty GGUF model')
    return (size + 1048575) // 1048576 + 1536


class ManagedCudaSession:
    """Lazy, single-inference lease including bounded internal tool retries."""
    def __init__(self, manager, runtime_root, *, idle_seconds=None):
        if idle_seconds is not None and (type(idle_seconds) is not int or not 10 <= idle_seconds <= 3600):
            raise ValueError('invalid local llama idle_seconds')
        self.idle_seconds = idle_seconds
        self.manager = manager
        self.root = runtime_root
        self.stack = ExitStack()
        self.ready = False
        self.endpoint = None
        self.lease = None

    def __enter__(self):
        return self

    def ensure(self, endpoint):
        global _managed_manager, _managed_poisoned
        if self.ready:
            with _lock:
                if endpoint != self.endpoint or _owned_process is None or _owned_process.poll() is not None:
                    raise RuntimeError('Managed llama-server exited during request')
            return
        if not _gpu_admission.acquire(blocking=False):
            raise RuntimeError('MEDIAHUB_GPU_BUSY')
        self.stack.callback(_gpu_admission.release)
        self.stack.enter_context(self.manager.model_use(_GPU_OWNER))
        parsed = urlsplit(endpoint)
        if parsed.scheme != 'http' or parsed.hostname not in ('127.0.0.1', 'localhost', '::1') or not parsed.port:
            raise RuntimeError('Managed CUDA requires local loopback')
        device, env = cuda_launch_environment()
        _, model = _paths('cuda', self.root)
        with _lock:
            if _managed_poisoned:
                raise RuntimeError('Previous llama-server stop uncertain; maintenance required')
            if _managed_manager is not None and _managed_manager is not self.manager:
                raise RuntimeError('Managed llama-server belongs to another resource manager')
            alive = _owned_process is not None and _owned_process.poll() is None
            if alive and (_owned_mode != 'cuda' or _owned_gpu_uuid != device
                          or _owned_port != urlsplit(endpoint).port or _managed_manager is not self.manager
                          or _owned_model != model):
                raise RuntimeError('Existing llama-server profile/device changed; stop via node maintenance first')
            warm = alive
            if not warm:
                if server_health(parsed.port).get('reachable'):
                    raise RuntimeError('Unowned llama-server cannot be GPU-managed')
                self.manager.unregister_model(_GPU_OWNER)
                _stop_locked()
                _managed_manager = None
        self.lease = self.manager.acquire(_GPU_OWNER, device, cuda_budget_mib(model, warm=warm))
        try:
            ensure_running(endpoint, runtime_root=self.root, gpu_uuid=device, environment=env)
        except LaunchCleanupError:
            # Unconfirmed child termination: track it, do not claim its memory
            # reclaimed, and block further access until explicit maintenance.
            with _lock:
                _managed_manager = self.manager
                _managed_poisoned = True
                self.manager.register_model(_GPU_OWNER, device, _evict_managed)
            raise
        with _lock:
            _managed_manager = self.manager
        self.manager.register_model(_GPU_OWNER, device, _evict_managed)
        self.endpoint = endpoint
        self.ready = True

    def __exit__(self, kind, value, tb):
        global _managed_manager, _managed_poisoned, _quarantine_lease
        try:
            if kind is None and self.ready:
                with _lock:
                    # Normal non-voice requests retain the existing unlimited policy.
                    if _managed_manager is self.manager and not _managed_poisoned:
                        _schedule_voice_idle_locked(self.manager, self.idle_seconds)
            if kind is not None and self.ready:
                # A failed HTTP exchange may leave an inference running. Stop
                # only our serialized, owned server before dropping protection.
                with _lock:
                    try:
                        _stop_locked()
                        self.manager.unregister_model(_GPU_OWNER)
                        _managed_manager = None
                    except Exception:
                        _managed_poisoned = True
                        raise
        finally:
            try:
                if self.lease is not None:
                    with _lock:
                        if _managed_poisoned and _managed_manager is self.manager:
                            _quarantine_lease = self.lease
                        else:
                            self.manager.release(self.lease)
            finally:
                self.stack.close()
        return False


atexit.register(stop_owned)
