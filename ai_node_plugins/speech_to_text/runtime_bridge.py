"""Bridge to the isolated Speech runtime."""

from __future__ import annotations

import json
import queue
import re
import shutil
import threading
import os
import subprocess
import sys
from contextlib import nullcontext
from pathlib import Path
from typing import Any
from uuid import uuid4


class SpeechRuntimeBridgeError(
    RuntimeError
):
    pass



def _runtime_site_packages(
    runtime_python: Path,
) -> Path:
    """Return site-packages of managed Python."""

    # Windows venv python is <venv>/Scripts/python.exe.
    # site-packages is at <venv>/Lib/site-packages, not Scripts/Lib.
    venv_root = runtime_python.parent
    if venv_root.name.lower() == "scripts":
        venv_root = venv_root.parent
    return venv_root / "Lib" / "site-packages"


def _cuda_runtime_directories(
    runtime_python: Path,
) -> list[Path]:
    """Return private NVIDIA DLL directories."""

    site = _runtime_site_packages(
        runtime_python
    )

    return [
        site
        / "nvidia"
        / "cublas"
        / "bin",

        site
        / "nvidia"
        / "cudnn"
        / "bin",

        site
        / "nvidia"
        / "cuda_runtime"
        / "bin",
    ]


def resolve_cuda_uuid(accelerator):
    """Resolve by explicit UUID or unique exact name, never CIM index."""
    executable = shutil.which("nvidia-smi")
    if not executable:
        raise SpeechRuntimeBridgeError("NVIDIA-SMI unavailable")
    result = subprocess.run(
        [executable, "--query-gpu=uuid,name", "--format=csv,noheader,nounits"],
        capture_output=True, text=True, timeout=5, check=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    rows = []
    for line in result.stdout.splitlines():
        uuid, sep, name = line.partition(",")
        uuid = uuid.strip()
        if not sep or not re.fullmatch(r"GPU-[0-9a-fA-F-]{36}", uuid):
            raise SpeechRuntimeBridgeError("Invalid GPU identity")
        rows.append((uuid, name.strip().casefold()))
    explicit = accelerator.get("uuid") or accelerator.get("gpu_uuid")
    if not explicit and str(accelerator.get("id", "")).startswith("GPU-"):
        explicit = accelerator["id"]
    name = str(accelerator.get("name") or "").strip().casefold()
    matches = [u for u, n in rows if (u == explicit if explicit else n == name)]
    if len(matches) != 1:
        raise SpeechRuntimeBridgeError("CUDA GPU identity missing or ambiguous")
    return matches[0]


def _subprocess_environment(
    *,
    runtime_python: Path,
    execution: dict[str, Any],
) -> dict[str, str]:
    """Build environment for Speech runtime."""

    environment = os.environ.copy()

    # Der isolierte Speech-Prozess muss auf Windows
    # unabhängig von der System-Codepage UTF-8 für
    # stdout/stderr verwenden. Die Bridge dekodiert
    # die JSON-Antwort ebenfalls ausdrücklich als UTF-8.
    environment["PYTHONIOENCODING"] = "utf-8"
    environment["PYTHONUTF8"] = "1"

    backend = str(
        execution.get(
            "backend",
            "cpu",
        )
    ).strip().lower()

    if backend != "cuda":
        return environment

    gpu_uuid = execution.get("cuda_gpu_uuid")
    if gpu_uuid is not None:
        if not isinstance(gpu_uuid, str) or not re.fullmatch(r"GPU-[0-9a-fA-F-]{36}", gpu_uuid):
            raise SpeechRuntimeBridgeError("Invalid CUDA GPU UUID")
        inherited = environment.get("CUDA_VISIBLE_DEVICES")
        if inherited is not None and gpu_uuid not in [v.strip() for v in inherited.split(",")]:
            raise SpeechRuntimeBridgeError("Selected GPU not permitted by inherited CUDA visibility")
        environment["CUDA_VISIBLE_DEVICES"] = gpu_uuid

    directories = [
        directory
        for directory
        in _cuda_runtime_directories(
            runtime_python
        )
        if directory.is_dir()
    ]

    if not directories:
        return environment

    prefix = os.pathsep.join(
        str(directory)
        for directory in directories
    )

    old_path = environment.get(
        "PATH",
        "",
    )

    environment["PATH"] = (
        prefix
        if not old_path
        else prefix
        + os.pathsep
        + old_path
    )

    return environment


# Initial admission policy, not measured VRAM usage. The live provider
# subtracts pending allocations and the node's own safety margin.
_GPU_COLD_MIB = {
    "tiny": 1024, "tiny.en": 1024,
    "base": 1536, "base.en": 1536,
    "small": 2560, "small.en": 2560,
    "medium": 4096, "medium.en": 4096,
    "large": 6144, "large-v1": 6144, "large-v2": 6144,
    "large-v3": 6144, "turbo": 6144, "large-v3-turbo": 6144,
    "distil-large-v2": 5120, "distil-large-v3": 5120,
    "distil-large-v3.5": 5120, "distil-medium.en": 3072,
    "distil-small.en": 2048,
}


def gpu_budget_mib(options, *, warm=False):
    """Trusted policy; never take a VRAM budget directly from a job."""
    name = str(options.get("model", "small"))
    compute = str(options.get("compute_type", "float16"))
    if name not in _GPU_COLD_MIB:
        raise SpeechRuntimeBridgeError(
            f"No GPU admission budget for Whisper model {name!r}")
    if compute not in {"float16", "float32", "int8", "int8_float16",
                       "int8_float32", "default", "auto", "bfloat16",
                       "int8_bfloat16"}:
        raise SpeechRuntimeBridgeError("Unknown Whisper GPU compute type")
    # Conservative default for types potentially using FP32 weights.
    factor = 2 if compute in {"float32", "int8_float32", "default", "auto"} else 1
    beam = int(options.get("beam_size", 5))
    if not 1 <= beam <= 20:
        raise SpeechRuntimeBridgeError("Managed GPU beam_size must be 1..20")
    return factor * ((1024 if warm else _GPU_COLD_MIB[name])
                     + 256 * max(0, beam - 5))


def gpu_reservation(manager, owner, execution, options, *, warm=False):
    if (manager is None or execution.get("backend") != "cuda"
            or options.get("mock")):
        return nullcontext()
    device = execution.get("cuda_gpu_uuid")
    if not isinstance(device, str) or not re.fullmatch(r"GPU-[0-9a-fA-F-]{36}", device):
        raise SpeechRuntimeBridgeError("Managed CUDA requires a GPU UUID")
    return manager.reserve(owner, device, gpu_budget_mib(options, warm=warm))


def run_transcription(
    *,
    runtime_python: str | Path,
    runner_path: str | Path,
    input_path: str | Path,
    execution: dict[str, Any],
    options: dict[str, Any] | None = None,
    timeout: int = 3600,
) -> dict[str, Any]:

    runtime_python = Path(
        runtime_python
    )

    runner_path = Path(
        runner_path
    )

    if not runtime_python.is_file():
        raise SpeechRuntimeBridgeError(
            "Runtime-Python nicht gefunden: "
            f"{runtime_python}"
        )

    if not runner_path.is_file():
        raise SpeechRuntimeBridgeError(
            "Runtime-Runner nicht gefunden: "
            f"{runner_path}"
        )

    request = {
        "input_path": str(
            input_path
        ),
        "execution": dict(
            execution
        ),
        "options": dict(
            options or {}
        ),
    }

    completed = subprocess.run(
        [
            str(runtime_python),
            str(runner_path),
        ],
        input=json.dumps(
            request,
            ensure_ascii=False,
        ),
        text=True,
        encoding="utf-8",
        capture_output=True,
        timeout=timeout,
        check=False,
        env=_subprocess_environment(
            runtime_python=runtime_python,
            execution=execution,
        ),
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )

    stdout = (
        completed.stdout or ""
    ).strip()

    if not stdout:
        raise SpeechRuntimeBridgeError(
            "Speech-Runtime lieferte "
            "keine JSON-Antwort. "
            f"stderr={completed.stderr!r}"
        )

    try:
        response = json.loads(
            stdout
        )
    except json.JSONDecodeError as exc:
        raise SpeechRuntimeBridgeError(
            "Ungueltige JSON-Antwort "
            "der Speech-Runtime."
        ) from exc

    if not response.get("ok"):
        error = dict(
            response.get("error")
            or {}
        )

        raise SpeechRuntimeBridgeError(
            "Speech-Runtime-Fehler: "
            f"{error.get('type', 'Error')}: "
            f"{error.get('message', '')}"
        )

    if completed.returncode != 0:
        raise SpeechRuntimeBridgeError(
            "Speech-Runtime endete mit "
            f"Code {completed.returncode}."
        )

    result = response.get(
        "result"
    )

    if not isinstance(
        result,
        dict,
    ):
        raise SpeechRuntimeBridgeError(
            "Speech-Runtime lieferte "
            "kein Ergebnisobjekt."
        )

    return result



class SpeechStream:
    """Explicitly owned, sequential runtime session; close after use."""

    def __init__(self, runtime_python, runner_path, execution):
        self.execution = dict(execution)
        self._lock = threading.Lock()
        self._responses = queue.Queue()
        self._process = subprocess.Popen(
            [str(runtime_python), str(runner_path), "--stream"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
            env=_subprocess_environment(runtime_python=Path(runtime_python),
                                        execution=self.execution),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        try:
            for line in self._process.stdout:
                self._responses.put(line)
        finally:
            self._responses.put(None)

    def transcribe(self, input_path, options=None, timeout=3600):
        return self._request({"input_path": str(input_path),
                              "execution": self.execution,
                              "options": dict(options or {})}, timeout)

    def clear_model_cache(self, timeout=30):
        return self._request({"action": "clear_model_cache"}, timeout)

    def _request(self, request, timeout):
        with self._lock:
            try:
                if self._process.poll() is not None:
                    raise SpeechRuntimeBridgeError("Speech stream stopped")
                self._process.stdin.write(json.dumps(request, ensure_ascii=False) + "\n")
                self._process.stdin.flush()
                line = self._responses.get(timeout=timeout)
                if line is None:
                    raise SpeechRuntimeBridgeError("Speech stream closed")
                response = json.loads(line)
                if not isinstance(response, dict):
                    raise ValueError("Invalid response")
            except Exception as exc:
                self._close()
                raise SpeechRuntimeBridgeError("Speech stream transport failed: " + str(exc)) from exc
            if not response.get("ok"):
                raise SpeechRuntimeBridgeError(str(response.get("error")))
            result = response.get("result")
            if not isinstance(result, dict):
                self._close()
                raise SpeechRuntimeBridgeError("Invalid result")
            return result

    def _close(self):
        p = self._process
        if p.poll() is None:
            p.kill()
        p.wait(timeout=10)
        p.stdin.close()
        p.stdout.close()

    def close(self):
        with self._lock:
            self._close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


class ManagedSpeechStream:
    """One lazy session; idle expiry closes the process, not just its model."""

    def __init__(self, runtime_python, runner_path, idle_seconds=60,
                 resource_manager=None):
        import math
        self._idle = float(idle_seconds)
        if not math.isfinite(self._idle) or self._idle <= 0:
            raise ValueError("idle_seconds must be finite and positive")
        self._default_idle = self._idle
        self._python = runtime_python
        self._runner = runner_path
        self._lock = threading.Lock()
        self._stream = None
        self._execution = None
        self._timer = None
        self._generation = 0
        self._closed = False
        self._manager = resource_manager
        # Unique per session manager, including across plugin reloads.
        self._owner = "mediahub.speech_to_text:" + uuid4().hex
        self._registered = False
        self._model_key = None

    def _model_guard(self):
        if self._manager is None:
            return nullcontext()
        return self._manager.model_use(self._owner)

    def _cancel_timer(self):
        self._generation += 1
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def _release(self, *, evicted=False):
        self._cancel_timer()
        self._model_key = None
        if self._stream is not None:
            # Keep the reference/registration if closing fails; do not
            # claim the VRAM has been released before process exit.
            self._stream.close()
            self._stream = None
            self._execution = None
        if self._registered:
            if not evicted:
                entered = False
                try:
                    with self._model_guard():
                        entered = True
                        self._manager.unregister_model(self._owner)
                except RuntimeError:
                    if entered:
                        raise
                    # The manager has already marked this owner for
                    # eviction. Its callback will remove the registration.
                    # No inference can begin until that callback returns.
            self._registered = False

    def _evict(self):
        # Manager invokes this outside its lock, with the owner marked
        # evicting. Never acquire the plugin's outer handler lock here.
        with self._lock:
            self._release(evicted=True)
            return True

    def _expire(self, generation):
        with self._lock:
            if generation == self._generation:
                self._release()

    def _schedule_idle(self):
        if self._stream is not None:
            self._timer = threading.Timer(self._idle, self._expire,
                                          args=(self._generation,))
            self._timer.daemon = True
            self._timer.start()

    def transcribe(self, input_path, execution, options=None, timeout=3600, *, idle_seconds=None):
        if idle_seconds is not None and (type(idle_seconds) is not int or not 10 <= idle_seconds <= 3600):
            raise ValueError('invalid local speech idle_seconds')
        with self._lock, self._model_guard():
            if self._closed:
                raise SpeechRuntimeBridgeError("Managed speech session closed")
            self._idle = self._default_idle if idle_seconds is None else idle_seconds
            self._cancel_timer()
            execution = dict(execution)
            options = dict(options or {})
            options["reuse_model"] = True
            managed_gpu = (self._manager is not None
                           and execution.get("backend") == "cuda"
                           and not options.get("mock"))
            try:
                if managed_gpu:
                    gpu_budget_mib(options)  # Validate before discarding a cached model.
                model_key = (str(options.get("model", "small")),
                             str(options.get("compute_type", "float16")),
                             int(execution.get("cpu_threads", 4))) if managed_gpu else None
                if self._stream is not None and (
                        self._execution != execution
                        or (managed_gpu and self._stream._process.poll() is not None)
                        or (managed_gpu and self._model_key != model_key)
                        or (not managed_gpu and self._registered)):
                    self._release()
                warm = (managed_gpu and self._stream is not None
                        and self._registered and self._model_key == model_key)
                # On denial leave an existing warm model alone and renew
                # its idle timer. No subprocess request is made.
                with gpu_reservation(self._manager, self._owner,
                                     execution, options, warm=warm):
                    try:
                        if self._stream is None:
                            if managed_gpu:
                                self._manager.register_model(
                                    self._owner, execution["cuda_gpu_uuid"], self._evict)
                                self._registered = True
                            self._stream = SpeechStream(self._python, self._runner, execution)
                            self._execution = execution
                        result = self._stream.transcribe(input_path, options, timeout)
                        if managed_gpu:
                            if result.get("engine") != "faster_whisper":
                                raise SpeechRuntimeBridgeError("Unexpected managed Speech engine")
                            self._model_key = model_key
                        return result
                    except Exception:
                        self._release()
                        raise
            finally:
                self._schedule_idle()

    def release(self):
        """Release resources now; a later request may start a new process."""
        with self._lock:
            self._release()

    def close(self):
        """Permanently close this manager."""
        with self._lock:
            self._closed = True
            self._release()


def current_python() -> Path:
    """Only for tests/mock execution."""
    return Path(sys.executable)
