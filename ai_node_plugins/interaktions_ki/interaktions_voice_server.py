"""Local-only alternate llama profile; no public job or global config overrides.

One alternate slot per process. Matching standard managed CUDA profiles use
 the standard slot instead. Alternate CUDA uses the same Node resource manager.
"""
from __future__ import annotations

import atexit
import socket
import threading
from contextlib import ExitStack
from pathlib import Path

try:
    from . import auto_server as standard
except ImportError:
    import auto_server as standard

OWNER = 'mediahub.interaktions_ki.voice_profile'
CONTEXTS = (4096, 8192, 16384)


def select_profile(root, manager, backend, tokens):
    if backend not in ('auto', 'cpu', 'cuda') or type(tokens) is not int or tokens not in CONTEXTS:
        raise ValueError('invalid_voice_chat_profile')
    if root is None:
        raise RuntimeError('voice_chat_runtime_unknown')
    approved = standard.configured_mode(root)
    if approved not in ('cpu', 'cuda'):
        raise RuntimeError('voice_chat_autostart_not_approved')
    mode = approved if backend == 'auto' else backend
    if mode == 'cuda' and manager is None:
        raise RuntimeError('voice_chat_cuda_manager_missing')
    binary, model = standard._paths(mode, root)
    if not binary.is_file() or not model.is_file() or model.stat().st_size <= 0:
        raise RuntimeError('voice_chat_runtime_files_missing')
    shared = (mode == approved == 'cuda' and standard.configured_context_tokens(root) == tokens)
    return {'backend': mode, 'context_tokens': tokens, 'shared_standard': shared,
            'inference_verified': False}


def _local_port():
    # Never choose a preexisting server or a fixed LAN/HTTPS port. Launch
    # rechecks health and fails closed if the selected port was taken.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


class VoiceProfileServer:
    def __init__(self):
        self.gate = threading.Lock()
        self.lock = threading.RLock()
        self.proc = self.key = self.endpoint = self.log = None
        self.manager = self.device = self.timer = self.quarantine = None
        self.poisoned = False
        self.generation = 0

    def session(self, root, manager, mode, tokens, idle_seconds):
        return VoiceProfileSession(self, root, manager, mode, tokens, idle_seconds)

    def _cancel(self):
        self.generation += 1
        if self.timer is not None:
            self.timer.cancel()
            self.timer = None

    def _stop_locked(self, *, evicting=False):
        self._cancel()
        if self.proc is not None:
            try:
                standard.stop_process(self.proc)
                if self.proc.poll() is None:
                    raise RuntimeError('voice llama stop not confirmed')
            except Exception:
                self.poisoned = True
                raise
        if self.manager is not None and not evicting:
            self.manager.unregister_model(OWNER)
        if self.quarantine is not None:
            self.manager.release(self.quarantine)
        self.proc = self.key = self.endpoint = self.log = None
        self.manager = self.device = self.quarantine = None
        self.poisoned = False

    def _evict(self):
        with self.lock:
            if self.poisoned:
                return False
            try:
                self._stop_locked(evicting=True)
                return True
            except Exception:
                return False

    def _maintenance(self, generation=None):
        with self.gate:
            with self.lock:
                if generation is not None and (generation != self.generation or self.poisoned):
                    return
                manager = self.manager
            with ExitStack() as stack:
                if manager is not None:
                    try:
                        stack.enter_context(manager.model_use(OWNER))
                    except RuntimeError:
                        if generation is not None:
                            return  # eviction callback owns cleanup
                        raise
                with self.lock:
                    if generation is not None and generation != self.generation:
                        return
                    self._stop_locked()

    def stop(self):
        self._maintenance()

    def _expire(self, generation):
        self._maintenance(generation)

    def _schedule(self, seconds):
        self._cancel()
        self.timer = threading.Timer(seconds, self._expire, args=(self.generation,))
        self.timer.daemon = True
        self.timer.start()


class VoiceProfileSession:
    def __init__(self, server, root, manager, mode, tokens, idle_seconds):
        if mode not in ('cpu','cuda') or type(tokens) is not int or tokens not in CONTEXTS:
            raise ValueError('invalid_voice_chat_profile')
        if type(idle_seconds) is not int or not 10 <= idle_seconds <= 3600:
            raise ValueError('invalid local llama idle_seconds')
        if mode == 'cuda' and manager is None:
            raise RuntimeError('voice_chat_cuda_manager_missing')
        self.server, self.root, self.manager = server, Path(root).resolve(), manager
        self.mode, self.tokens, self.idle = mode, tokens, idle_seconds
        self.stack = ExitStack()
        self.lease = None
        self.ready = self.started = False
        self.voice_endpoint = None

    def __enter__(self):
        return self

    def ensure(self, _standard_endpoint):
        s = self.server
        if self.ready:
            with s.lock:
                if s.proc is None or s.proc.poll() is not None:
                    raise RuntimeError('voice llama exited during inference')
            return
        if not s.gate.acquire(blocking=False):
            raise RuntimeError('MEDIAHUB_VOICE_PROFILE_BUSY')
        self.stack.callback(s.gate.release)
        with s.lock:
            old_manager = s.manager
            if s.poisoned:
                raise RuntimeError('voice llama cleanup uncertain; maintenance required')
        if old_manager is not None and old_manager is not self.manager:
            raise RuntimeError('voice llama resource manager changed')
        if self.manager is not None:
            self.stack.enter_context(self.manager.model_use(OWNER))
        device, env = standard.cuda_launch_environment() if self.mode == 'cuda' else (None, None)
        binary, model = standard._paths(self.mode, self.root)
        key = (self.root, self.mode, self.tokens, device, model)
        with s.lock:
            warm = s.proc is not None and s.proc.poll() is None and s.key == key
            if warm and not standard.server_health(int(s.endpoint.rsplit(':',1)[1])).get('reachable'):
                raise RuntimeError('owned voice llama not healthy; maintenance required')
            if not warm:
                s._stop_locked()
        if self.mode == 'cuda':
            self.lease = self.manager.acquire(OWNER, device, standard.cuda_budget_mib(model, warm=warm))
        with s.lock:
            if not warm:
                port = _local_port()
                if standard.server_health(port).get('reachable'):
                    raise RuntimeError('voice llama port occupied')
                plan = standard.plan_launch(binary_path=str(binary), model_path=str(model),
                            mode='gpu' if self.mode == 'cuda' else 'cpu',
                            gpu_layers=99 if self.mode == 'cuda' else 0,
                            cpu_threads=4, port=port,
                            **({'devices':['CUDA0']} if self.mode == 'cuda' else {}))
                plan['command'].extend(('--ctx-size',str(self.tokens),'--parallel','1'))
                if self.mode == 'cuda':
                    plan['command'].extend(('-lv','4'))
                plan['command'] = standard._cpu_test_command(plan['command'],self.mode)
                s.key, s.endpoint = key, f'http://127.0.0.1:{port}'
                s.log = str(self.root/'logs'/('llama-voice-'+self.mode+'.log'))
                kwargs = {'environment':env} if env is not None else {}
                try:
                    result = standard.launch_foreground(plan, confirmed=True, startup_seconds=120, log_path=s.log, **kwargs)
                    s.proc = result['process']
                    self.started = True
                except standard.LaunchCleanupError as exc:
                    s.proc = exc.process
                    s.poisoned = True
                    if self.mode == 'cuda':
                        s.manager, s.device = self.manager, device
                        self.manager.register_model(OWNER, device, s._evict)
                    raise
                if self.mode == 'cuda':
                    s.manager, s.device = self.manager, device
                    self.manager.register_model(OWNER, device, s._evict)
            self.voice_endpoint = s.endpoint
            self.ready = True
            s._cancel()

    def evidence(self):
        s = self.server
        with s.lock:
            if not self.ready or s.proc is None or s.proc.poll() is not None:
                return {'backend_used':None,'backend_verified':False,'reason':'voice_server_not_owned'}
            return {**standard.process_backend_evidence(self.mode,s.log,s.proc.pid),
                    'model_used': s.key[-1].parent.name}

    def __exit__(self, kind, value, tb):
        s = self.server
        try:
            with s.lock:
                if kind is not None and (self.ready or self.started) and not s.poisoned:
                    s._stop_locked()
                elif kind is None and self.ready:
                    s._schedule(self.idle)
        finally:
            try:
                if self.lease is not None:
                    with s.lock:
                        if s.poisoned:
                            s.quarantine = self.lease
                        else:
                            self.manager.release(self.lease)
            finally:
                self.stack.close()
        return False


voice_server = VoiceProfileServer()
atexit.register(voice_server.stop)
