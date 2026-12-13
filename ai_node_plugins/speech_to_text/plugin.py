"""MediaHub Speech-to-Text Compute plugin."""

from __future__ import annotations

import importlib.util
import sys
import threading
from pathlib import Path
from typing import Any


def _load_local_module(
    module_name: str,
    filename: str,
):
    module_path = (
        Path(__file__).resolve().parent
        / filename
    )

    spec = importlib.util.spec_from_file_location(
        module_name,
        module_path,
    )

    if (
        spec is None
        or spec.loader is None
    ):
        raise RuntimeError(
            f"Lokales Speech-Modul "
            f"{filename} kann nicht geladen werden."
        )

    module = importlib.util.module_from_spec(
        spec
    )

    spec.loader.exec_module(module)

    return module


_runtime = _load_local_module(
    "mediahub_speech_runtime",
    "runtime.py",
)

_runtime_bridge = _load_local_module(
    "mediahub_speech_runtime_bridge",
    "runtime_bridge.py",
)

inspect_cuda_runtime = (
    _runtime.inspect_cuda_runtime
)
inspect_runtime = _runtime.inspect_runtime
install_cuda_dependencies = (
    _runtime.install_cuda_dependencies
)
install_dependencies = (
    _runtime.install_dependencies
)
venv_python = _runtime.venv_python

run_transcription = (
    _runtime_bridge.run_transcription
)

_PLUGIN_DIR = Path(__file__).resolve().parent

_EXECUTION_FILE = (
    _PLUGIN_DIR / "execution.py"
)

_SPEC = importlib.util.spec_from_file_location(
    "mediahub_speech_execution",
    _EXECUTION_FILE,
)

if (
    _SPEC is None
    or _SPEC.loader is None
):
    raise RuntimeError(
        "Speech execution module "
        "kann nicht geladen werden."
    )

_EXECUTION_MODULE = (
    importlib.util.module_from_spec(
        _SPEC
    )
)

sys.modules[
    _SPEC.name
] = _EXECUTION_MODULE

_SPEC.loader.exec_module(
    _EXECUTION_MODULE
)

choose_backend = (
    _EXECUTION_MODULE.choose_backend
)


_ENGINE_FILE = (
    _PLUGIN_DIR / "engine.py"
)

_ENGINE_SPEC = (
    importlib.util.spec_from_file_location(
        "mediahub_speech_engine",
        _ENGINE_FILE,
    )
)

if (
    _ENGINE_SPEC is None
    or _ENGINE_SPEC.loader is None
):
    raise RuntimeError(
        "Speech engine module "
        "kann nicht geladen werden."
    )

_ENGINE_MODULE = (
    importlib.util.module_from_spec(
        _ENGINE_SPEC
    )
)

sys.modules[
    _ENGINE_SPEC.name
] = _ENGINE_MODULE

_ENGINE_SPEC.loader.exec_module(
    _ENGINE_MODULE
)

transcribe = _ENGINE_MODULE.transcribe


def _capabilities(
    context: dict[str, Any],
) -> dict[str, Any]:
    provider = context.get(
        "capabilities_provider"
    )

    if callable(provider):
        value = provider()

        if isinstance(value, dict):
            return value

    value = context.get(
        "capabilities"
    )

    if isinstance(value, dict):
        return value

    return {}


def create_handler(
    context: dict[str, Any],
):
    resource_manager = context.get("resource_manager")
    stream_lock = threading.Lock()
    stream = None
    stream_key = None
    closed = False
    sleeping = False

    def handler(
        request: dict[str, Any], *, local_idle_seconds=None,
    ) -> dict[str, Any]:
        # Trusted in-process keyword, never read from a dispatched payload.
        if local_idle_seconds is not None and (type(local_idle_seconds) is not int or not 10 <= local_idle_seconds <= 3600):
            raise ValueError('invalid local speech idle_seconds')
        nonlocal stream, stream_key
        execution = request.get(
            "execution"
        )

        selected = choose_backend(
            execution=execution,
            capabilities=_capabilities(
                context
            ),
        )

        payload = dict(
            request.get("payload")
            or {}
        )

        input_path = payload.get(
            "input"
        )

        if not input_path:
            raise ValueError(
                "Speech-Job benoetigt "
                "payload.input."
            )

        options = dict(
            payload.get(
                "options"
            )
            or {}
        )

        runtime_status = inspect_runtime()

        if not runtime_status.get("ready"):
            raise RuntimeError(
                "Speech-to-Text-Runtime ist nicht bereit. "
                "Bitte zuerst den bestaetigten "
                "Installationsablauf ausfuehren; "
                "Analyseauftraege installieren keine Software. "
                f"Status: {runtime_status}"
            )

        backend = str(
            selected.get(
                "backend",
                "cpu",
            )
        ).strip().lower()

        if backend == "cuda":
            if context.get("resource_manager") is not None:
                selected = dict(selected)
                selected["cuda_gpu_uuid"] = _runtime_bridge.resolve_cuda_uuid(
                    selected.get("accelerator") or {}
                )
            cuda_status = inspect_cuda_runtime()

            if not cuda_status.get("ready"):
                raise RuntimeError(
                    "Speech-to-Text-CUDA-Runtime ist nicht bereit. "
                    "CUDA-Abhaengigkeiten muessen vor dem Auftrag "
                    "bestaetigt installiert werden. "
                    f"Status: {cuda_status}"
                )

        runtime_python = venv_python()

        runner_path = (
            Path(__file__).resolve().parent
            / "runtime_runner.py"
        )

        # Serialize both modes so a cached model cannot compete with
        # a separate media transcription in this handler.
        with stream_lock:
            if closed or sleeping:
                raise RuntimeError("Speech handler is shut down or sleeping.")
            if options.get("reuse_model") is True:
                key = (str(runtime_python), str(runner_path))
                if stream is None or stream_key != key:
                    if stream is not None:
                        stream.close()
                    stream = _runtime_bridge.ManagedSpeechStream(
                        runtime_python, runner_path, idle_seconds=60,
                        resource_manager=resource_manager,
                    )
                    stream_key = key
                if local_idle_seconds is None:
                    result = stream.transcribe(input_path, selected, options)
                else:
                    result = stream.transcribe(input_path, selected, options, idle_seconds=local_idle_seconds)
            else:
                if stream is not None:
                    stream.release()
                with _runtime_bridge.gpu_reservation(
                    resource_manager, "mediahub.speech_to_text:oneshot",
                    selected, options,
                ):
                    result = run_transcription(
                        runtime_python=runtime_python,
                        runner_path=runner_path,
                        input_path=input_path,
                        execution=selected,
                        options=options,
                    )

        return {
            "status": "completed",
            "engine": result[
                "engine"
            ],
            "execution": selected,
            "transcription": result,
            "input": input_path,
        }

    def voice_profile_check(backend):
        # Trusted in-process capability probe; never load a model or install.
        if backend not in ('auto', 'cpu', 'cuda'):
            raise ValueError('invalid_voice_speech_backend')
        mode = 'gpu' if backend == 'cuda' else backend
        if not inspect_runtime().get('ready'):
            raise RuntimeError('voice_speech_runtime_missing')
        selected = choose_backend(execution={'mode': mode}, capabilities=_capabilities(context))
        if selected['backend'] == 'cuda':
            if resource_manager is None or not inspect_cuda_runtime().get('ready'):
                raise RuntimeError('voice_speech_cuda_not_ready')
        return {'backend': selected['backend'], 'inference_verified': False}

    def shutdown():
        nonlocal closed
        with stream_lock:
            closed = True
            if stream is not None:
                stream.close()

    def sleep():
        nonlocal sleeping
        with stream_lock:
            sleeping = True
            if stream is not None:
                stream.release()

    def wake():
        nonlocal sleeping
        with stream_lock:
            if not closed:
                sleeping = False

    handler.shutdown = shutdown
    handler.sleep = sleep
    handler.wake = wake
    handler.voice_profile_check = voice_profile_check
    return handler


def register(
    context: dict[str, Any],
    handler=None,
) -> None:
    workers = context["workers"]
    if handler is None:
        handler = create_handler(context)

    workers.register(
        worker_id=(
            "mediahub.speech_to_text.worker"
        ),
        name=(
            "MediaHub Speech-to-Text Worker"
        ),
        job_types=[
            "speech_to_text"
        ],
        handler=handler,
        metadata={
            "plugin_id": context[
                "plugin_id"
            ],
            "plugin_version": context[
                "plugin_version"
            ],
            "execution_modes": [
                "auto",
                "cpu",
                "gpu"
            ],
            "engine": {
                "engine": "faster_whisper",
                "available": bool(
                    inspect_runtime().get(
                        "ready",
                        False,
                    )
                ),
            },
        },
    )


class MediaHubSpeechToTextPlugin:
    """Shared MediaHub AI-/Compute-Node Speech-to-Text plugin."""

    def register(
        self,
        context: dict[str, Any],
    ) -> None:
        self.shutdown()
        self._handler = create_handler(context)
        try:
            register(context, self._handler)
        except Exception:
            self.shutdown()
            raise

    def shutdown(self):
        handler = getattr(self, "_handler", None)
        if handler is not None:
            handler.shutdown()

    def sleep(self):
        handler = getattr(self, "_handler", None)
        if handler is not None:
            handler.sleep()

    def wake(self):
        handler = getattr(self, "_handler", None)
        if handler is not None:
            handler.wake()
