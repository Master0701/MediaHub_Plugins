"""MediaHub Offline LLM worker, phase 1: attach to an explicitly configured local llama-server."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
import http.client
import logging
import hashlib
import re
import os
import threading
import time
import urllib.error
import urllib.request
from typing import Any

# Der Compute-Node stellt den Plugin-Pfad nur waehrend des Ladens bereit.
# Daher Hilfsmodule jetzt laden, nicht erst beim ersten Chat-Auftrag.
from interaktions_voice_server import VoiceProfileSession, select_profile, voice_server
from auto_server import ensure_running, backend_evidence, stop_owned, configured_mode, configured_context_tokens, owned_cpu_process, inference_checkpoint, inference_completion, ManagedCudaSession
import tool_protocol
from model_switch import activate_pending
from contextlib import nullcontext
import uuid

# Opt-in metadata only. Never pass messages, arguments, headers or exceptions here.
def _diag_enabled():
    return os.environ.get("MEDIAHUB_TOOL_DIAGNOSTICS") == "1"


def _diag_id(value):
    if not isinstance(value, str) or not value:
        return None
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _diag_name(value):
    return value if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,128}", value) else "redacted"


def _diag_choice(value):
    if isinstance(value, str) and value in ("auto", "none", "required"):
        return value
    if isinstance(value, dict):
        fn = value.get("function")
        return {"named": _diag_name(fn.get("name")) if isinstance(fn, dict) else "redacted"}
    return "missing_or_invalid"


def _diag_response(message, reason):
    message = message if isinstance(message, dict) else {}
    calls = message.get("tool_calls")
    calls = calls if isinstance(calls, list) else []
    summaries = []
    for call in calls[:32]:
        call = call if isinstance(call, dict) else {}
        fn = call.get("function")
        summaries.append({"name": _diag_name(fn.get("name")) if isinstance(fn, dict) else "redacted",
                          "call_id_sha256": _diag_id(call.get("id"))})
    return {"finish_reason": reason if isinstance(reason, str) and reason in
            ("stop", "length", "tool_calls", "content_filter", "function_call") else "missing_or_unknown",
            "token_limit": True if reason == "length" else "not_proven",
            "visible_answer": isinstance(message.get("content"), str) and bool(message["content"].strip()),
            "tool_call_count": len(calls), "tool_calls": summaries}


def _diag(event, request_id, **metadata):
    if not _diag_enabled():
        return
    try:
        logging.getLogger("mediahub.tool_diagnostics").info(
            "%s", json.dumps({"event": event, "request_id": request_id, **metadata}, ensure_ascii=True))
    except Exception:
        # Diagnostics must never change inference or HTTP behavior.
        pass



class OfflineLLMError(RuntimeError):
    pass


class ModelTimeoutError(OfflineLLMError):
    pass


class InferenceBusyError(OfflineLLMError):
    pass


_CPU_BUSY = "MEDIAHUB_CPU_BUSY"
_cpu_admission = threading.Lock()
_cpu_uncertain = False
_cpu_uncertain_process = None
_cpu_uncertain_checkpoint = None


def _endpoint() -> str:
    import ipaddress
    from urllib.parse import urlsplit

    value = os.environ.get(
        "MEDIAHUB_LLAMA_SERVER_URL",
        "http://127.0.0.1:8767",
    ).rstrip("/")

    try:
        parsed = urlsplit(value)
        hostname = parsed.hostname
        port = parsed.port
    except ValueError as exc:
        raise OfflineLLMError("Ungueltige KI-Server-Adresse") from exc

    if (
        parsed.scheme != "http"
        or not hostname
        or not port
        or parsed.username
        or parsed.password
        or parsed.path
        or parsed.query
        or parsed.fragment
    ):
        raise OfflineLLMError("Ungueltige lokale KI-Server-Adresse")

    try:
        address = ipaddress.ip_address(hostname)
    except ValueError:
        allowed = (
            hostname.lower() == "localhost"
            or hostname.lower().endswith(".local")
            or hostname.lower().endswith(".lan")
            or (
                "." not in hostname
                and hostname.replace("-", "").isalnum()
            )
        )
    else:
        allowed = address.is_private or address.is_loopback

    if not allowed:
        raise OfflineLLMError(
            "Nur lokale oder private Heimnetz-Adressen erlaubt"
        )

    return value


def _messages(payload: dict[str, Any]) -> list[dict[str, Any]]:
    messages = payload.get("messages")
    if messages is None:
        prompt = payload.get("prompt")
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("payload.prompt oder payload.messages erforderlich")
        messages = [{"role": "user", "content": prompt}]
    return tool_protocol.messages(messages)


def _grounded_reply(messages, tools, choice):
    """Narrow factual replies; never infer device existence from model text."""
    if choice not in ("auto", "none") or not messages:
        return None
    last = messages[-1]
    if last["role"] == "user":
        question = " ".join(last["content"].lower().split())
        if tools and re.fullmatch(r"welche iobroker-werkzeuge stehen dir zur verf[üu]gung\?[ ]*(?:nenne sie mir\.?)?", question):
            names = [t["function"]["name"] for t in tools]
            return "tool_catalog", ("In dieser Anfrage angebotene ioBroker-Werkzeuge ("
                + str(len(names)) + "): " + ", ".join(names)
                + ". Ihre Auflistung fuehrt kein Werkzeug aus und bestaetigt keine Schreibberechtigung.")
    if last["role"] != "tool":
        return None
    # Require the actual preceding call, not an arbitrary old tool result.
    previous = messages[-2] if len(messages) > 1 else {}
    calls = previous.get("tool_calls", [])
    if len(calls) != 1 or calls[0].get("id") != last.get("tool_call_id") or calls[0].get("function", {}).get("name") != "get_states":
        return None
    try:
        value = json.loads(last["content"])
        states = value["data"]["states"] if value.get("ok") is True else None
    except (ValueError, KeyError, TypeError, AttributeError):
        return None
    if not isinstance(states, list) or not 1 <= len(states) <= 50:
        return None
    if not all(isinstance(v, dict) and isinstance(v.get("id"), str) and "value" in v for v in states):
        return None
    present = [v for v in states if v.get("exists") is not False]
    missing = [v["id"] for v in states if v.get("exists") is False]
    lines = [f"Das Werkzeug lieferte {len(present)} lesbare und {len(missing)} nicht vorhandene Zustaende."]
    for v in present:
        lines.append(json.dumps(v["id"], ensure_ascii=False) + ": gespeicherter Wert "
                     + json.dumps(v["value"], ensure_ascii=False, allow_nan=False))
        for field, label in (("ts", "Zeitstempel der Aktualisierung"), ("lc", "Letzte Wertaenderung")):
            if field not in v:
                lines.append(f"  {field}: vom Werkzeug nicht geliefert.")
                continue
            timestamp = v[field]
            if type(timestamp) is not int:
                lines.append(f"  {field}: ungueltiger Millisekunden-Zeitstempel; nicht umgerechnet.")
                continue
            try:
                date = datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=timestamp)
                lines.append(f"  {field}={timestamp}: {label} {date.isoformat(timespec='milliseconds')} (UTC).")
            except (OverflowError, ValueError):
                lines.append(f"  {field}: ausserhalb des darstellbaren Datumsbereichs.")
        if type(v.get("ack")) is bool:
            lines.append("  ack=" + str(v["ack"]).lower() + ": " +
                         ("bestaetigter Statuswert" if v["ack"] else "nicht bestaetigter Wert / Befehlsanforderung") +
                         "; kein Nachweis einer erfolgreichen physischen Geraeteansteuerung.")
        else:
            lines.append("  ack: vom Werkzeug nicht als boolescher Wert geliefert.")
    if missing:
        lines.append("Nicht vorhanden (kein gelesener Wert, kein Zeitstempel, kein ack belegt): " + json.dumps(missing, ensure_ascii=False))
    lines.append("Damit ist keine vollstaendige Bestandsliste belegt. Weitere IDs muessen zuerst mit search_objects ermittelt werden.")
    return "tool_evidence", "\n".join(lines)


# This local routing operation only exposes schemas already authorized by the caller.
# It never executes an ioBroker operation and never crosses the bridge.
_ROUTE_TOOL = "mediahub_load_tools"
_TOOL_GROUPS = (
    (r"system|systemstatus|host|instanz|instance|adapter|diagnos|protokoll|logs?",
     {"system_info", "list_hosts", "list_instances", "get_logs", "list_notifications", "list_adapters", "list_adapter_updates", "ping_host"}),
    (r"zustand|state|datenpunkt|wert|temperatur|sensor|status",
     {"get_states", "search_objects", "get_object"}),
    (r"geraet|gerät|device|raum|räume|zimmer|room|funktion|function",
     {"list_devices", "search_objects", "get_states", "list_rooms", "list_functions", "get_object"}),
    (r"(?<![a-z])(?:led|licht|lampe|beleuchtung|leuchte|schalt|einschalt|ausschalt|anmachen|ausmachen|mach(?:e)?\s+.+\s+(?:an|aus))(?![a-z])",
     {"search_objects", "get_object", "get_states", "list_devices", "set_state", "set_states"}),
    (r"histor|verlauf|statistik", {"history_query", "search_objects", "get_states"}),
    (r"skript|script|automat", {"list_scripts", "get_script", "search_objects", "get_states"}),
    (r"datei|file|ordner", {"read_file", "list_files", "file_exists"}),
)


def _route_tools(messages, tools):
    """Conservative initial selection; uncertain requests retain the full catalogue.

    Keep original order and schemas for prompt-cache stability. Later user turns
    are classified afresh; prior calls remain available for multi-step work.
    """
    if len(tools) < 8 or any(t["function"]["name"] == _ROUTE_TOOL for t in tools):
        return tools
    text = next((m["content"].lower() for m in reversed(messages) if m["role"] == "user"), "")
    names = {t["function"]["name"] for t in tools}
    selected = set()
    for pattern, group in _TOOL_GROUPS:
        if re.search(pattern, text):
            selected.update(group & names)
    selected.update(name for name in names if re.search(r"(?<![a-z0-9_])" + re.escape(name) + r"(?![a-z0-9_])", text))
    if not selected:
        return tools
    for item in messages:
        for call in item.get("tool_calls", []):
            name = call.get("function", {}).get("name")
            if name in names:
                selected.add(name)
    return [t for t in tools if t["function"]["name"] in selected]


def _routing_schema(tools):
    return {"type": "function", "function": {
        "name": _ROUTE_TOOL,
        "description": "Local schema lookup only, no device action. Load additional offered tools when the current schemas are insufficient. Call alone. All offered schemas become available.",
        "parameters": {"type": "object", "properties": {
            "names": {"type": "array", "items": {"type": "string", "enum": [t["function"]["name"] for t in tools]}, "minItems": 1, "uniqueItems": True}},
            "required": ["names"], "additionalProperties": False}}}


def create_handler(context: dict[str, Any]):
    def run(request: dict[str, Any], diagnostic_id=None, *, expanded=False, load_all=False, deadline=None, gpu_session=None) -> dict[str, Any]:
        if not isinstance(request, dict):
            raise ValueError("Job muss ein Objekt sein")
        payload = request.get("payload") or {}
        if not isinstance(payload, dict):
            raise ValueError("payload muss ein Objekt sein")
        mode, tools, definitions, choice, forced = tool_protocol.options(payload)
        # Optional, caller-selected tool reduction. Never guess which tools the
        # assistant might need; default remains the full validated catalogue.
        requested_subset = payload.get("mediahub_tool_subset")
        if requested_subset is not None:
            if (not isinstance(requested_subset, list) or not requested_subset
                    or len(requested_subset) > 128
                    or any(not isinstance(name, str) or name not in definitions
                           for name in requested_subset)
                    or len(set(requested_subset)) != len(requested_subset)):
                raise ValueError("mediahub_tool_subset muss eine eindeutige Liste vorhandener Werkzeuge sein")
            if forced and forced not in requested_subset:
                raise ValueError("Erzwungenes Werkzeug fehlt in mediahub_tool_subset")
            if mode != "native":
                raise ValueError("mediahub_tool_subset nur mit native Tool-Calling")
            selected = set(requested_subset)
            tools = [tool for tool in tools if tool["function"]["name"] in selected]
            definitions = {name: fn for name, fn in definitions.items() if name in selected}
        messages = _messages(payload)
        tool_context = bool(tools) or any(m.get("tool_calls") or m["role"] == "tool" for m in messages)
        native_tools = mode == "native" and (tool_context or "tool_choice" in payload)

        if not any(item["role"] == "system" for item in messages):
            messages.insert(0, {
                "role": "system",
                "content": (
                    "Du bist der lokale MediaHub-KI-Assistent. "
                    "Antworte standardmaessig auf Deutsch, "
                    "freundlich, klar und direkt. "
                    "MediaHub ist ein selbst entwickeltes "
                    "Medienverwaltungsprogramm. "
                    "Erfinde keine Informationen. "
                    "Wenn du etwas nicht weisst, sage es."
                ),
            })

        # Preserve caller permissions and tool schemas; language is a response policy.
        for item in messages:
            if item["role"] == "system":
                item["content"] += (
                    "\nAntworte dem Benutzer standardmaessig auf Deutsch, auch wenn "
                    "Werkzeugbeschreibungen oder Ergebnisse englisch sind. "
                    "Nur auf ausdruecklichen Benutzerwunsch eine andere Sprache verwenden. "
                    "Werkzeugnamen, IDs und Argumente unveraendert lassen. "
                    "Gib nur die fertige Antwort aus, keine internen Denkprozesse."
                )
                break

        thinking = payload.get("thinking", False)
        if not isinstance(thinking, bool):
            raise ValueError("payload.thinking muss boolesch sein")

        if not thinking and not (mode == "native" and tool_context):
            for item in reversed(messages):
                if item["role"] == "user":
                    if "/no_think" not in item["content"]:
                        item["content"] += "\n/no_think"
                    break
        max_tokens = int(payload.get("max_tokens", 1024))
        if not 1 <= max_tokens <= 2048:
            raise ValueError("max_tokens muss zwischen 1 und 2048 liegen")
        temperature = float(payload.get("temperature", 0.7))
        if not 0 <= temperature <= 2:
            raise ValueError("temperature muss zwischen 0 und 2 liegen")
        grounded = _grounded_reply(messages, tools, choice) if mode == "native" else None
        if grounded:
            kind, text = grounded
            _diag("grounded_response", diagnostic_id, source=kind, model_invoked=False)
            return {"status": "completed", "engine": "mediahub_grounded_reply", "text": text,
                    "message": {"role": "assistant", "content": text}, "tool_calls": [],
                    "finish_reason": "stop", "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
                    "provider": "request_tool_metadata" if kind == "tool_catalog" else "received_tool_result",
                    "backend_used": None, "backend_verified": False}
        routing = None
        if mode == "native" and choice == "auto" and requested_subset is None and not load_all:
            selected_tools = _route_tools(messages, tools)
            if len(selected_tools) < len(tools):
                routing = _routing_schema(tools)
                catalog = ", ".join(t["function"]["name"] for t in tools)
                tools = [*selected_tools, routing]
                definitions = {t["function"]["name"]: t["function"] for t in tools}
                # Append to system policy, never replace caller safety instructions.
                for item in messages:
                    if item["role"] == "system":
                        item["content"] += ("\nAvailable authorized tool names: " + catalog
                            + ". Only relevant schemas are loaded. If another is needed, call "
                            + _ROUTE_TOOL + " alone to load schemas; it performs no external action. "
                            "Never invent tool parameters or claim unavailable capabilities. "
                            "Answer briefly using evidence; do not repeat tool descriptions.")
                        break
                _diag("tool_routing", diagnostic_id, offered_count=len(payload.get("tools", [])),
                      selected_count=len(selected_tools), expansion=False)
        if mode == "native" and {"get_states", "search_objects"}.issubset(definitions):
            for item in messages:
                if item["role"] == "system":
                    item["content"] += ("\nDatenbelege: Erfinde niemals Zustands-IDs oder Werte. "
                        "Bei Fragen nach vorhandenen Datenpunkten zuerst search_objects verwenden, "
                        "danach nur gefundene IDs mit get_states lesen. exists=false bedeutet nicht vorhanden, "
                        "nicht einen vorhandenen Zustand mit Wert null. Benenne gespeicherte Werte als solche. "
                        "Geraeteeintraege und Aliase beweisen keine verschiedenen physischen Geraete. "
                        "Antworte kurz, ohne Werkzeugbeschreibungen zu wiederholen. "
                        "Werkzeuge ausschliesslich als native tool_calls aufrufen, nie als blossen JSON-Antworttext. "
                        "Ein beschriebenes Werkzeug wurde nicht ausgefuehrt.")
                    break
        body = {"messages": messages, "max_tokens": max_tokens, "temperature": temperature,
                "stream": False, "chat_template_kwargs": {"enable_thinking": thinking}}
        if native_tools:
            # b12125 accepts string choices; constrain a named choice to one tool.
            body.update(tools=[t for t in tools if not forced or t["function"]["name"] == forced],
                        tool_choice="required" if forced else choice, parallel_tool_calls=payload.get("parallel_tool_calls", True))
        data = json.dumps(body, allow_nan=False).encode("utf-8")
        endpoint = _endpoint()
        startup_started = time.monotonic()
        try:
            # plugin_path is <runtime>/plugins/<plugin-id>; no global env required.
            plugin_path = context.get("plugin_path")
            runtime_root = plugin_path.resolve().parent.parent if plugin_path else None
            if gpu_session is not None:
                gpu_session.ensure(endpoint)
                if isinstance(gpu_session, VoiceProfileSession):
                    endpoint = gpu_session.voice_endpoint
            else:
                ensure_running(endpoint, runtime_root=runtime_root)
        except Exception as exc:
            _diag("model_start_failed", diagnostic_id, cause="runtime_start")
            raise OfflineLLMError(f"Automatischer llama-server-Start fehlgeschlagen: {exc}") from exc
        if _diag_enabled():
            _diag("model_request", diagnostic_id, tool_count=len(body.get("tools", [])),
                  tool_names=[_diag_name(t["function"]["name"]) for t in body.get("tools", [])],
                  tool_choice=_diag_choice(body.get("tool_choice")), max_tokens=max_tokens, thinking=thinking,
                  startup_ms=round((time.monotonic() - startup_started) * 1000, 1),
                  request_bytes=len(data),
                  tools_bytes=len(json.dumps(body.get("tools", []), ensure_ascii=False).encode("utf-8")),
                  system_bytes=sum(len(json.dumps(m, ensure_ascii=False).encode("utf-8"))
                                   for m in messages if m["role"] == "system"),
                  conversation_bytes=sum(len(json.dumps(m, ensure_ascii=False).encode("utf-8"))
                                         for m in messages if m["role"] != "system"))
        req = urllib.request.Request(endpoint + "/v1/chat/completions", data=data, headers={"Content-Type": "application/json"}, method="POST")
        checkpoint = None if isinstance(gpu_session, VoiceProfileSession) else inference_checkpoint()
        transport_started = time.monotonic()
        if deadline is None:
            remaining = 210 if (gpu_session.mode if isinstance(gpu_session, VoiceProfileSession) else configured_mode(runtime_root)) == "cpu" else 120
            deadline = transport_started + remaining
        else:
            remaining = deadline - time.monotonic()
        if remaining <= 0:
            # Previous response completed: no active task to quarantine.
            raise ModelTimeoutError("MEDIAHUB_MODEL_TIMEOUT")
        try:
            with urllib.request.urlopen(req, timeout=remaining) as response:
                _diag("model_http_status", diagnostic_id, http_status=response.status,
                      elapsed_ms=round((time.monotonic() - transport_started) * 1000, 1))
                if response.status != 200:
                    raise OfflineLLMError(f"llama-server HTTP {response.status}")
                result = json.loads(response.read(4 * 1024 * 1024).decode("utf-8"))
                _diag("model_transport_complete", diagnostic_id,
                      elapsed_ms=round((time.monotonic() - transport_started) * 1000, 1))
        except (ValueError, UnicodeError):
            _diag("model_response_unreadable", diagnostic_id, cause="invalid_json_or_encoding")
            raise
        except (urllib.error.URLError, TimeoutError, OSError, http.client.HTTPException) as exc:
            _diag("model_transport_error", diagnostic_id,
                  http_status=exc.code if isinstance(exc, urllib.error.HTTPError) else None,
                  exception_type=_diag_name(type(exc).__name__),
                  reason_type=_diag_name(type(exc.reason).__name__) if isinstance(exc, urllib.error.URLError) else None,
                  elapsed_ms=round((time.monotonic() - transport_started) * 1000, 1),
                  max_tokens=max_tokens)
            timed_out = isinstance(exc, TimeoutError) or (
                isinstance(exc, urllib.error.URLError) and isinstance(exc.reason, TimeoutError))
            error = (ModelTimeoutError("MEDIAHUB_MODEL_TIMEOUT") if timed_out else
                     OfflineLLMError("MEDIAHUB_BACKEND_TRANSPORT_ERROR"))
            error.inference_checkpoint = checkpoint
            error.inference_may_be_active = not isinstance(exc, urllib.error.HTTPError)
            raise error from exc
        try:
            first = result["choices"][0]
            if _diag_enabled():
                _diag("model_response", diagnostic_id, **_diag_response(first.get("message"), first.get("finish_reason")))
            finish_reason = first.get("finish_reason", "stop")
            # A JSON description is NOT a native invocation. Ask the model to
            # correct the format once, never synthesize/execute a call from text.
            candidate = None
            raw_message = first.get("message", {})
            if native_tools and choice == "auto" and not raw_message.get("tool_calls"):
                try:
                    intent = tool_protocol.loads(raw_message.get("content") or "")
                    if (isinstance(intent, dict) and set(intent) == {"name", "arguments"}
                            and isinstance(intent["name"], str) and intent["name"] in definitions
                            and isinstance(intent["arguments"], dict)):
                        tool_protocol.validate(intent["arguments"], definitions[intent["name"]].get("parameters", {"type": "object"}))
                        candidate = intent["name"]
                except (ValueError, TypeError):
                    pass
            if candidate is not None:
                # Explicit requests for JSON/examples may legitimately quote a
                # tool. Do not turn those into an instruction to execute it.
                user_text = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "")
                if not re.search(r"json|beispiel|example|syntax|format|code", user_text, re.I):
                    if expanded:
                        raise OfflineLLMError("MEDIAHUB_NATIVE_TOOL_FORMAT: model returned tool JSON as text")
                    correction = dict(payload)
                    corrected_messages = _messages(payload)
                    corrected_messages.append({"role": "system", "content":
                        "Your previous response described a tool invocation as plain JSON. That did NOT execute any tool. "
                        "If a tool is needed, issue a real native tool_call using the tool-call format from the chat template, "
                        "never bare JSON in assistant content. Otherwise answer the user normally. "
                        "Keep all existing permissions and confirmation rules. Do not claim a tool result before receiving one."})
                    correction["messages"] = corrected_messages
                    _diag("native_format_correction", diagnostic_id, tool_name=_diag_name(candidate), attempt=1)
                    output = run(dict(request, payload=correction), diagnostic_id, expanded=True, deadline=deadline, gpu_session=gpu_session)
                    output["usage"] = {k: result.get("usage", {}).get(k, 0) + output.get("usage", {}).get(k, 0)
                                       for k in ("prompt_tokens", "completion_tokens", "total_tokens")}
                    return output
            message = tool_protocol.response(first["message"], finish_reason,
                                             definitions if native_tools else {},
                                             choice if native_tools else "none", forced if native_tools else None)
            message.setdefault("role", "assistant")
            answer = message.get("content") or ""
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            _diag("model_response_rejected", diagnostic_id, cause="response_schema_or_protocol")
            raise OfflineLLMError("Ungueltige llama-server-Antwort: " + str(exc)) from exc
        route_calls = [c for c in message.get("tool_calls", []) if c["function"]["name"] == _ROUTE_TOOL]
        if routing is not None and route_calls:
            if expanded:
                raise OfflineLLMError("MEDIAHUB_TOOL_ROUTING_LIMIT: bounded model correction exhausted")
            if len(message["tool_calls"]) != 1:
                raise OfflineLLMError("Schema lookup must be called alone; no external call executed")
            # Bound expansion to one extra model round, within the SAME transport
            # budget and admission lock. Restore the full caller-authorized set.
            expanded_payload = dict(payload)
            expanded_payload["messages"] = _messages(payload) + [message, {
                "role": "tool", "tool_call_id": route_calls[0]["id"],
                "content": "Authorized schemas loaded. Continue the original request. No external operation was executed."}]
            _diag("tool_routing", diagnostic_id, offered_count=len(payload.get("tools", [])),
                  selected_count=len(payload.get("tools", [])), expansion=True)
            output = run(dict(request, payload=expanded_payload), diagnostic_id,
                         expanded=True, load_all=True, deadline=deadline, gpu_session=gpu_session)
            # Usage includes both internal model rounds, not just the final one.
            output["usage"] = {k: result.get("usage", {}).get(k, 0) + output.get("usage", {}).get(k, 0)
                               for k in ("prompt_tokens", "completion_tokens", "total_tokens")}
            return output
        evidence = gpu_session.evidence() if isinstance(gpu_session, VoiceProfileSession) else backend_evidence(endpoint)
        return {"status": "completed", "engine": "llama.cpp", "text": answer,
                "message": message, "tool_calls": message.get("tool_calls", []),
                "finish_reason": finish_reason,
                "usage": result.get("usage", {}), "provider": "local_llama_server",
                **evidence}
    def admitted_run(request, diagnostic_id=None, *, local_idle_seconds=None, local_voice_profile=None):
        global _cpu_uncertain, _cpu_uncertain_process, _cpu_uncertain_checkpoint
        plugin_path = context.get("plugin_path")
        root = plugin_path.resolve().parent.parent if plugin_path else None
        try:
            profile = configured_mode(root)
        except Exception as exc:
            _diag("model_start_failed", diagnostic_id, cause="runtime_start")
            raise OfflineLLMError(f"Automatischer llama-server-Start fehlgeschlagen: {exc}") from exc
        manager = context.get("resource_manager")
        if local_voice_profile is not None:
            selected = voice_profile_check(*local_voice_profile)
            if not selected['shared_standard']:
                with voice_server.session(root, manager, selected['backend'], selected['context_tokens'],
                                          local_idle_seconds if local_idle_seconds is not None else 300) as session:
                    return run(request, diagnostic_id, gpu_session=session)
        if profile == "cuda" and manager is not None:
            policy = {} if local_idle_seconds is None else {"idle_seconds": local_idle_seconds}
            with ManagedCudaSession(manager, root, **policy) as session:
                return run(request, diagnostic_id, gpu_session=session)
        if profile != "cpu":
            return run(request, diagnostic_id)
        if not _cpu_admission.acquire(blocking=False):
            _diag("cpu_busy", diagnostic_id, cause="active_inference")
            raise InferenceBusyError(_CPU_BUSY)
        try:
            if _cpu_uncertain:
                evidence = ('process_exited' if _cpu_uncertain_process is not None
                            and _cpu_uncertain_process.poll() is not None else
                            inference_completion(_cpu_uncertain_checkpoint))
                if evidence not in ('process_exited', 'task_released'):
                    _diag("cpu_busy", diagnostic_id, cause="previous_transport_outcome_unknown")
                    raise InferenceBusyError("MEDIAHUB_CPU_OUTCOME_UNKNOWN")
                _diag("cpu_recovered", diagnostic_id, evidence=evidence)
                _cpu_uncertain = False
                _cpu_uncertain_process = None
                _cpu_uncertain_checkpoint = None
            try:
                return run(request, diagnostic_id)
            except OfflineLLMError as exc:
                if getattr(exc, "inference_may_be_active", False):
                    _cpu_uncertain = True
                    _cpu_uncertain_checkpoint = getattr(exc, "inference_checkpoint", None)
                    _cpu_uncertain_process = (_cpu_uncertain_checkpoint[0]
                                              if _cpu_uncertain_checkpoint is not None
                                              else owned_cpu_process())
                raise
        finally:
            _cpu_admission.release()

    def voice_profile_check(backend, context_tokens):
        plugin_path = context.get('plugin_path')
        root = plugin_path.resolve().parent.parent if plugin_path else None
        return select_profile(root, context.get('resource_manager'), backend, context_tokens)

    def handler(request, *, local_idle_seconds=None, local_voice_profile=None):
        # Profile is an in-process keyword, never taken from public JSON.
        if local_voice_profile is not None:
            voice_profile_check(*local_voice_profile)

        # In-process only. Never read a retention policy from remote JSON.
        if local_idle_seconds is not None and (type(local_idle_seconds) is not int or not 10 <= local_idle_seconds <= 3600):
            raise ValueError('invalid local llama idle_seconds')
        if not _diag_enabled():
            return admitted_run(request, local_idle_seconds=local_idle_seconds, local_voice_profile=local_voice_profile)
        payload = request.get("payload") if isinstance(request, dict) else None
        candidate = payload.get("_mediahub_diag_request") if isinstance(payload, dict) else None
        diagnostic_id = candidate if isinstance(candidate, str) and re.fullmatch(r"[0-9a-f]{32}", candidate) else uuid.uuid4().hex
        try:
            return admitted_run(request, diagnostic_id, local_idle_seconds=local_idle_seconds, local_voice_profile=local_voice_profile)
        except Exception as exc:
            _diag("worker_error", diagnostic_id, cause="worker_validation_error; see preceding events" if isinstance(exc, ValueError)
                  else "worker_failure; see preceding model events")
            raise
    def activate_model_under_maintenance():
        root = context["plugin_path"].resolve().parent.parent
        if not (root / "plugin_runtimes/interaktions_ki/pending_model.json").is_file():
            return None

        def stop():
            try:
                voice_server.stop()
            finally:
                stop_owned()

        def verify(config):
            result = admitted_run({"payload": {"messages": [
                {"role": "user", "content": "Antworte nur mit dem Wort Test."}],
                "temperature": 0.0, "max_tokens": 64, "thinking": False}})
            return (result.get("engine") == "llama.cpp"
                    and result.get("status") == "completed"
                    and result.get("backend_verified") is True
                    and result.get("backend_used") == config["profile"]
                    and result.get("model_used") == config.get("model_id", "qwen3_1_7b_q8_0")
                    and bool(result.get("text", "").strip()))

        return activate_pending(root, stop=stop, verify=verify, maintenance=nullcontext())

    handler.activate_model_under_maintenance = activate_model_under_maintenance
    handler.voice_profile_check = voice_profile_check
    return handler


def register(context: dict[str, Any]) -> None:
    context["workers"].register(
        worker_id="mediahub.interaktions_ki.worker",
        name="MediaHub Interaktions-KI Worker",
        job_types=["chat", "text_generation"],
        handler=create_handler(context),
        metadata={"plugin_id": context["plugin_id"], "plugin_version": context["plugin_version"], "engine": "llama.cpp", "phase": "external_local_server", "installation_managed": True},
    )


class MediaHubInteraktionsKIPlugin:
    def register(self, context: dict[str, Any]) -> None:
        register(context)

    def sleep(self) -> None:
        """Release only a llama process started by this plugin."""
        try:
            voice_server.stop()
        finally:
            stop_owned()

    def shutdown(self) -> None:
        """Stop only this plugin's owned llama process."""
        try:
            voice_server.stop()
        finally:
            stop_owned()
