"""Speech-to-Text engine abstraction."""

from __future__ import annotations

# MediaHub: local Windows assets; original Linux behaviour in helper.
import importlib.util as _mh_import_util
from pathlib import Path as _mh_Path
_mh_spec = _mh_import_util.spec_from_file_location("mediahub_plugin_local_support", _mh_Path(__file__).with_name("plugin_local_support.py"))
if _mh_spec is None or _mh_spec.loader is None:
    raise RuntimeError("Local plugin support missing")
_mh_local = _mh_import_util.module_from_spec(_mh_spec)
_mh_spec.loader.exec_module(_mh_local)

import importlib.util
import math
from numbers import Real
from pathlib import Path
from typing import Any


# Used only by the serial persistent runtime when explicitly requested.
_cached_model = None
_cached_key = None
_model_load_count = 0


def clear_model_cache() -> None:
    global _cached_model, _cached_key
    _cached_model = None
    _cached_key = None


def _get_model(factory, name, device, compute_type, cpu_threads, reuse, local_only=False):
    global _cached_model, _cached_key, _model_load_count
    key = (name, device, compute_type, cpu_threads)
    if reuse and _cached_model is not None and _cached_key == key:
        return _cached_model
    clear_model_cache()
    model = factory(name, device=device, compute_type=compute_type,
                    cpu_threads=cpu_threads, **({"local_files_only": True} if local_only else {}))
    _model_load_count += 1
    if reuse:
        _cached_model, _cached_key = model, key
    return model


class SpeechEngineError(RuntimeError):
    pass


def faster_whisper_available() -> bool:
    return (
        importlib.util.find_spec(
            "faster_whisper"
        )
        is not None
    )


def engine_status() -> dict[str, Any]:
    available = (
        faster_whisper_available()
    )

    return {
        "engine": "faster_whisper",
        "available": available,
    }


def transcribe(
    *,
    input_path: str | Path,
    execution: dict[str, Any],
    options: dict[str, Any] | None = None,
) -> dict[str, Any]:
    path = Path(input_path)

    if not path.is_file():
        raise SpeechEngineError(
            f"Eingabedatei nicht gefunden: "
            f"{path}"
        )

    options = dict(
        options or {}
    )

    if options.get(
        "mock",
        False,
    ):
        return _mock_transcribe(
            path=path,
            execution=execution,
            options=options,
        )

    if not faster_whisper_available():
        raise SpeechEngineError(
            "faster-whisper ist fuer dieses "
            "Speech-Plugin noch nicht "
            "installiert."
        )

    return _faster_whisper_transcribe(
        path=path,
        execution=execution,
        options=options,
    )


def _mock_transcribe(
    *,
    path: Path,
    execution: dict[str, Any],
    options: dict[str, Any],
) -> dict[str, Any]:
    text = str(
        options.get(
            "mock_text",
            "MediaHub Speech Mock",
        )
    )

    language = str(
        options.get(
            "language",
            "de",
        )
    )

    return {
        "engine": "mock",
        "text": text,
        "language": language,
        "segments": [
            {
                "start": 0.0,
                "end": 1.0,
                "text": text,
            }
        ],
        "execution": execution,
        "input": str(path),
    }


def _finite_metric(value, minimum=None, maximum=None):
    # Do not invent evidence when a backend omits or corrupts a metric.
    if isinstance(value, bool) or not isinstance(value, Real):
        return None
    try:
        value = float(value)
    except (OverflowError, ValueError, TypeError):
        return None
    if not math.isfinite(value) or (minimum is not None and value < minimum) or (maximum is not None and value > maximum):
        return None
    return value


def _segment_evidence(segment):
    evidence = {}
    for key, lo, hi in (('avg_logprob', None, 0), ('no_speech_prob', 0, 1), ('compression_ratio', 0, None)):
        value = _finite_metric(getattr(segment, key, None), lo, hi)
        if value is not None:
            evidence[key] = value
    words = getattr(segment, 'words', None)
    if isinstance(words, (list, tuple)):
        evidence['words'] = []
        for word in words:
            text = getattr(word, 'word', None)
            if not isinstance(text, str) or not text.strip():
                continue
            item = {'word': text}
            start = _finite_metric(getattr(word, 'start', None), 0)
            end = _finite_metric(getattr(word, 'end', None), 0)
            if start is not None and end is not None and end >= start:
                item.update(start=start, end=end)
            probability = _finite_metric(getattr(word, 'probability', None), 0, 1)
            if probability is not None:
                item['probability'] = probability
            evidence['words'].append(item)
    return evidence


def _faster_whisper_transcribe(
    *,
    path: Path,
    execution: dict[str, Any],
    options: dict[str, Any],
) -> dict[str, Any]:
    from faster_whisper import (
        WhisperModel,
    )

    backend = str(
        execution.get(
            "backend",
            "cpu",
        )
    )

    if backend == "cuda":
        device = "cuda"
        compute_type = str(
            options.get(
                "compute_type",
                "float16",
            )
        )

    elif backend == "cpu":
        device = "cpu"
        compute_type = str(
            options.get(
                "compute_type",
                "int8",
            )
        )

    else:
        raise SpeechEngineError(
            "Das aktuell installierte "
            "faster-whisper-Backend "
            f"unterstuetzt '{backend}' "
            "noch nicht direkt."
        )

    model_name = str(
        options.get(
            "model",
            "small",
        )
    )

    cpu_threads = int(
        execution.get(
            "cpu_threads",
            4,
        )
    )

    local_only = options.get("local_files_only", False)
    if type(local_only) is not bool:
        raise ValueError("invalid_local_files_only")
    loads_before = _model_load_count
    model = _get_model(
        _mh_local.whisper_model, model_name, device, compute_type, cpu_threads,
        options.get("reuse_model") is True, local_only,
    )

    model_cache = {
        "load_count": _model_load_count,
        "hit": _model_load_count == loads_before,
    }

    language = options.get(
        "language"
    )

    quality_evidence = options.get('quality_evidence', False)
    if type(quality_evidence) is not bool:
        raise SpeechEngineError('quality_evidence muss bool sein')
    # Do not alter the default transcribe invocation for other consumers.
    quality_options = {'word_timestamps': True} if quality_evidence else {}
    segments_iter, info = (
        model.transcribe(
            str(path),
            language=language,
            **quality_options,
            hotwords=options.get("hotwords"),
            initial_prompt=options.get("initial_prompt"),
            beam_size=int(
                options.get(
                    "beam_size",
                    5,
                )
            ),
            vad_filter=bool(
                options.get(
                    "vad_filter",
                    True,
                )
            ),
        )
    )

    max_segments_value = options.get(
        "max_segments"
    )
    max_audio_seconds_value = options.get(
        "max_audio_seconds"
    )

    max_segments = (
        int(max_segments_value)
        if max_segments_value is not None
        else None
    )
    max_audio_seconds = (
        float(max_audio_seconds_value)
        if max_audio_seconds_value is not None
        else None
    )

    if (
        max_segments is not None
        and max_segments <= 0
    ):
        max_segments = None

    if (
        max_audio_seconds is not None
        and max_audio_seconds <= 0
    ):
        max_audio_seconds = None

    segments = []
    text_parts = []
    truncated = False
    truncation_reason = None

    for segment in segments_iter:
        segment_start = float(
            segment.start
        )
        segment_end = float(
            segment.end
        )

        if (
            max_audio_seconds is not None
            and segment_start
            >= max_audio_seconds
        ):
            truncated = True
            truncation_reason = (
                "max_audio_seconds"
            )
            break

        text = str(
            segment.text
        ).strip()

        item = {"start": segment_start, "end": segment_end, "text": text}
        if quality_evidence:
            item.update(_segment_evidence(segment))
        segments.append(item)

        if text:
            text_parts.append(text)

        if (
            max_segments is not None
            and len(segments)
            >= max_segments
        ):
            truncated = True
            truncation_reason = (
                "max_segments"
            )
            break

    detected_language = getattr(
        info,
        "language",
        language,
    )

    probability = getattr(
        info,
        "language_probability",
        None,
    )

    return {
        "engine": "faster_whisper",
        "model": model_name,
        "model_cache": model_cache,
        "text": " ".join(
            text_parts
        ).strip(),
        "language": (
            detected_language
        ),
        "language_probability": (
            probability
        ),
        "segments": segments,
        "execution": execution,
        "input": str(path),
        "truncated": truncated,
        "truncation_reason": (
            truncation_reason
        ),
        "limits": {
            "max_segments": max_segments,
            "max_audio_seconds": (
                max_audio_seconds
            ),
        },
    }
