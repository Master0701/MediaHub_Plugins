import copy
import base64
import gzip
import importlib.util
import io
import json
from pathlib import Path
import sys
import re
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import tool_protocol as protocol
import plugin as worker
import web_bridge

TOOL = {"type": "function", "function": {"name": "get_test_temperature",
    "description": "Nur simulierte Testtemperatur, keine Geraete.",
    "parameters": {"type": "object", "properties": {
        "room": {"type": "string", "enum": ["Testzimmer"]}},
        "required": ["room"], "additionalProperties": False}}}
CALL = {"id": "call_test", "type": "function", "function": {
    "name": "get_test_temperature", "arguments": '{"room":"Testzimmer"}'}}
MESSAGE = {"role": "assistant", "content": None, "tool_calls": [CALL]}
BODY = {"model": "mediahub-interaktions-ki", "messages": [{"role": "user",
    "content": "Wie warm ist es im Testzimmer? Nutze das Testwerkzeug."}],
    "tools": [TOOL], "tool_choice": "required", "temperature": 0}


class ToolSubsetValidationTests(unittest.TestCase):
    def test_invalid_subset_rejected_before_backend(self):
        for subset in ([], ["unknown"], ["get_test_temperature", "get_test_temperature"],
                       [3], "get_test_temperature"):
            with self.subTest(subset=subset), self.assertRaises(ValueError):
                worker.create_handler({})({"payload": dict(BODY, mediahub_tool_subset=subset)})

    def test_forced_tool_cannot_be_removed(self):
        extra = copy.deepcopy(TOOL)
        extra["function"]["name"] = "second_tool"
        payload = dict(BODY, tools=[TOOL, extra],
                       tool_choice={"type": "function", "function": {"name": "second_tool"}},
                       mediahub_tool_subset=["get_test_temperature"])
        with self.assertRaises(ValueError):
            worker.create_handler({})({"payload": payload})

class ProtocolTests(unittest.TestCase):
    def test_valid(self):
        _, _, defs, choice, forced = protocol.options(BODY)
        self.assertEqual(protocol.response(MESSAGE, "tool_calls", defs, choice, forced), MESSAGE)

    def test_invalid_arguments(self):
        for args in ({}, {"room": 1}, {"room": "Bad"}, {"room": "Testzimmer", "extra": 1}):
            with self.subTest(args=args), self.assertRaises(ValueError):
                protocol.validate(args, TOOL["function"]["parameters"])

    def test_nested_types(self):
        schema = {"type": "array", "items": {"type": "object", "properties": {
            "n": {"type": "integer", "enum": [1, 2]}}, "required": ["n"]}}
        protocol.check_schema(schema)
        protocol.validate([{"n": 1}], schema)
        for value in ([{"n": True}], [{"n": 1.5}], [{"n": 3}]):
            with self.assertRaises(ValueError):
                protocol.validate(value, schema)

    def test_unsupported_schema_rejected(self):
        for schema in ({"$ref": "#/x"}, {"type": "string", "unsupportedKeyword": "a"}, {"type": 5}):
            with self.assertRaises(ValueError):
                protocol.check_schema(schema)

    def test_iobroker_schema_annotations_and_constraints(self):
        # ioBroker Admin maps MCP inputSchema directly into OpenAI function.parameters.
        schema = {"$schema": "https://json-schema.org/draft/2020-12/schema",
            "type": "object", "properties": {
                "id": {"type": "string", "pattern": r"^[a-z0-9_.-]+$", "minLength": 3},
                "value": {"type": ["number", "null"], "nullable": True},
                "tags": {"type": "array", "items": {"type": "string"}, "uniqueItems": True},
                "settings": {"type": "object", "additionalProperties": True}},
            "required": ["id"], "minProperties": 1}
        protocol.check_schema(schema)
        protocol.validate({"id": "test.0", "value": None, "tags": ["a", "b"]}, schema)
        for args in ({"id": "BAD SPACE"}, {"id": "test.0", "tags": ["a", "a"]}, {}):
            with self.subTest(args=args), self.assertRaises(ValueError):
                protocol.validate(args, schema)

    def test_local_schema_refs(self):
        schema = {"type": "object", "$defs": {"device": {
            "type": "string", "pattern": "^[a-z]+$"}},
            "properties": {"device": {"$ref": "#/$defs/device"}},
            "required": ["device"]}
        protocol.check_schema(schema)
        protocol.validate({"device": "lampe"}, schema)
        with self.assertRaises(ValueError):
            protocol.validate({"device": "123"}, schema)
        with self.assertRaises(ValueError):
            protocol.check_schema({"$ref": "https://example.invalid/schema"})

    def test_multiple_tool_calls_and_followup_round(self):
        second = copy.deepcopy(TOOL)
        second["function"]["name"] = "get_second_temperature"
        payload = dict(BODY, tools=[TOOL, second], parallel_tool_calls=True)
        _, _, defs, choice, forced = protocol.options(payload)
        calls = [copy.deepcopy(CALL), copy.deepcopy(CALL)]
        calls[1]["id"] = "call_second"
        calls[1]["function"]["name"] = "get_second_temperature"
        response = {"role": "assistant", "content": None, "tool_calls": calls}
        self.assertEqual(protocol.response(response, "tool_calls", defs, choice, forced), response)
        history = BODY["messages"] + [response] + [
            {"role": "tool", "tool_call_id": call["id"], "content": "21"} for call in calls]
        self.assertEqual(protocol.messages(history), history)
        with self.assertRaises(ValueError):
            protocol.response({"role": "assistant", "content": None, "tool_calls": calls + [calls[0]]},
                              "tool_calls", defs, choice, forced)

    def test_history_roundtrip_and_order(self):
        history = BODY["messages"] + [MESSAGE, {"role": "tool", "tool_call_id": "call_test", "content": "21.5"}]
        self.assertEqual(protocol.messages(history), history)
        for invalid in (history[:-1], history + [history[-1]], history[:2] + BODY["messages"] + history[2:]):
            with self.assertRaises(ValueError):
                protocol.messages(invalid)

    def test_non_json_numbers_and_duplicate_keys(self):
        for value in ('{"x":NaN}', '{"x":1e999}', '{"x":1,"x":2}'):
            with self.assertRaises(ValueError):
                protocol.loads(value)


class BridgeTests(unittest.TestCase):
    def test_auth_host_and_origin_guards(self):
        class Key:
            def enabled(self): return True
            def verify(self, value): return value == "test-only"
        handler_type = web_bridge.Bridge.handler(object(), lan_host="127.0.0.1", api_key=Key())
        from types import SimpleNamespace
        for headers, status in (({"Host": "wrong:8769"}, 403),
                ({"Host": "127.0.0.1:8769"}, 401),
                ({"Host": "127.0.0.1:8769", "Authorization": "Bearer wrong"}, 401),
                ({"Host": "127.0.0.1:8769", "Origin": "https://wrong", "Authorization": "Bearer test-only"}, 403),
                ({"Host": "127.0.0.1:8769", "Authorization": "Bearer test-only"}, 200)):
            handler = object.__new__(handler_type)
            handler.path = "/v1/models"
            handler.server = SimpleNamespace(server_port=8769)
            handler.headers = headers
            handler.reply = lambda code, body: code
            self.assertEqual(handler.route("GET"), status)

    def dispatch(self, body, output=None, failed=False):
        class Bridge:
            def __init__(self):
                self.jobs = []
            def node(self, path, method, data):
                if path == "/jobs":
                    self.jobs.append(data)
                    return {"id": "test"}
                return {"status": "failed" if failed else "completed", "result": {
                    "worker_id": "mediahub.interaktions_ki.worker", "output": output or {
                        "message": MESSAGE, "finish_reason": "tool_calls", "text": ""}}}
        bridge = Bridge()
        handler_type = web_bridge.Bridge.handler(bridge, lan_host="127.0.0.1")
        handler = object.__new__(handler_type)
        handler.reply = lambda status, value: (status, value)
        result = handler.dispatch("POST", "/v1/chat/completions", body)
        return result, bridge.jobs

    def test_explicit_subset_reaches_node_payload(self):
        body = dict(BODY, mediahub_tool_subset=["get_test_temperature"])
        (status, _), jobs = self.dispatch(body)
        self.assertEqual(status, 200)
        self.assertEqual(jobs[0]["payload"]["mediahub_tool_subset"], ["get_test_temperature"])

    def test_native_passthrough(self):
        (status, result), jobs = self.dispatch(BODY)
        self.assertEqual(status, 200)
        self.assertEqual(result["choices"][0]["message"], MESSAGE)
        self.assertEqual(jobs[0]["payload"]["tools"], [TOOL])
        self.assertEqual(jobs[0]["payload"]["messages"], BODY["messages"])
        self.assertIs(jobs[0]["payload"]["parallel_tool_calls"], True)

    def test_iobroker_multiple_calls_end_to_end(self):
        second = copy.deepcopy(TOOL)
        second["function"]["name"] = "get_second_temperature"
        calls = [copy.deepcopy(CALL), copy.deepcopy(CALL)]
        calls[1]["id"] = "call_second"
        calls[1]["function"]["name"] = "get_second_temperature"
        body = dict(BODY, tools=[TOOL, second], parallel_tool_calls=True)
        (status, result), jobs = self.dispatch(body, {"message": {
            "role": "assistant", "content": None, "tool_calls": calls},
            "finish_reason": "tool_calls"})
        self.assertEqual(status, 200)
        self.assertEqual(len(result["choices"][0]["message"]["tool_calls"]), 2)
        self.assertTrue(jobs[0]["payload"]["parallel_tool_calls"])

    def test_no_fallback(self):
        for output in ({"text": '{"action":"tool","name":"get_test_temperature","arguments":{"room":"Testzimmer"}}'},
                       {"message": {"role": "assistant", "content": "22 Grad"}, "finish_reason": "stop"}):
            (status, _), jobs = self.dispatch(BODY, output)
            self.assertEqual(status, 502)
            self.assertEqual(len(jobs), 1)
        self.assertEqual(self.dispatch(BODY, failed=True)[0][0], 502)

    def test_explicit_json_compat(self):
        (status, result), jobs = self.dispatch(dict(BODY, tool_calling_mode="json_compat"), {
            "text": '{"action":"tool","name":"get_test_temperature","arguments":{"room":"Testzimmer"}}', "finish_reason": "stop"})
        self.assertEqual(status, 200)
        self.assertEqual(result["choices"][0]["finish_reason"], "tool_calls")
        self.assertNotIn("tools", jobs[0]["payload"])
        self.assertIn('"action":"tool"', jobs[0]["payload"]["messages"][0]["content"])

    def test_history_preserved(self):
        history = BODY["messages"] + [MESSAGE, {"role": "tool", "tool_call_id": "call_test", "content": "21.5"}]
        (status, _), jobs = self.dispatch(dict(BODY, messages=history, tools=[], tool_choice="none"), {
            "message": {"role": "assistant", "content": "21,5 Grad"}, "finish_reason": "stop"})
        self.assertEqual(status, 200)
        self.assertEqual(jobs[0]["payload"]["messages"], history)

    def test_invalid_requests_do_not_create_job(self):
        for change in ({"parallel_tool_calls": "yes"}, {"tool_choice": "required", "tools": []},
                       {"tool_calling_mode": "fallback"}, {"tool_choice": {"type": "function", "function": {"name": "missing"}}}):
            (status, _), jobs = self.dispatch(dict(BODY, **change))
            self.assertEqual(status, 400)
            self.assertEqual(jobs, [])

    def test_invalid_backend_arguments(self):
        for args in ({"room": 3}, {"room": "Bad"}, {}):
            msg = copy.deepcopy(MESSAGE)
            msg["tool_calls"][0]["function"]["arguments"] = json.dumps(args)
            self.assertEqual(self.dispatch(BODY, {"message": msg, "finish_reason": "tool_calls"})[0][0], 502)

    def test_auto_answers_and_none_rejects_calls(self):
        answer = {"message": {"role": "assistant", "content": "Hallo"}, "finish_reason": "length"}
        (status, result), _ = self.dispatch(dict(BODY, tool_choice="auto"), answer)
        self.assertEqual(status, 200)
        self.assertEqual(result["choices"][0]["finish_reason"], "length")
        self.assertEqual(self.dispatch(dict(BODY, tool_choice="none"))[0][0], 502)

    def test_legacy_validates_enum_and_required(self):
        for text in ('{"action":"answer","content":"22 Grad"}',
                     '{"action":"tool","name":"get_test_temperature","arguments":{"room":"Bad"}}'):
            self.assertEqual(self.dispatch(dict(BODY, tool_calling_mode="json_compat"), {"text": text})[0][0], 502)


class WorkerTests(unittest.TestCase):
    def run_worker(self, payload, message=MESSAGE, reason="tool_calls"):
        raw = json.dumps({"choices": [{"message": message, "finish_reason": reason}]}).encode()
        captured = []
        class Response(io.BytesIO):
            status = 200
        def request(req, **kwargs):
            captured.append(json.loads(req.data))
            return Response(raw)
        with patch.object(worker, "ensure_running"), patch.object(worker, "backend_evidence", return_value={"backend_verified": True}), patch.object(worker.urllib.request, "urlopen", side_effect=request):
            result = worker.create_handler({})({"payload": payload})
        return result, captured[0]

    def test_german_policy_preserves_external_system_and_native_tools(self):
        body = dict(BODY, messages=[{"role": "system", "content": "Keep permissions."}, *BODY["messages"]])
        result, sent = self.run_worker(body)
        self.assertTrue(sent["messages"][0]["content"].startswith("Keep permissions."))
        self.assertIn("standardmaessig auf Deutsch", sent["messages"][0]["content"])
        self.assertEqual(sent["tools"], [TOOL])
        self.assertEqual(result["message"], MESSAGE)

    def test_provider_reasoning_not_forwarded(self):
        msg = {"role": "assistant", "content": "Hallo", "reasoning_content": "internal"}
        result, _ = self.run_worker({"messages": BODY["messages"]}, msg, "stop")
        self.assertEqual(result["message"], {"role": "assistant", "content": "Hallo"})

    def test_native_forwarding_and_null_content(self):
        original = copy.deepcopy(BODY)
        result, sent = self.run_worker(BODY)
        self.assertEqual(BODY, original)
        self.assertEqual(sent["tools"], [TOOL])
        self.assertEqual(sent["tool_choice"], "required")
        self.assertIs(sent["parallel_tool_calls"], True)
        self.assertEqual(sent["messages"][-1], BODY["messages"][0])
        self.assertEqual(result["message"], MESSAGE)
        self.assertEqual(result["finish_reason"], "tool_calls")
        self.assertEqual(result["text"], "")
        self.assertTrue(result["backend_verified"])

    def test_explicit_subset_reduces_only_model_catalog(self):
        extra = copy.deepcopy(TOOL)
        extra["function"]["name"] = "other"
        body = dict(BODY, tools=[TOOL, extra], mediahub_tool_subset=["get_test_temperature"])
        result, sent = self.run_worker(body)
        self.assertEqual(sent["tools"], [TOOL])
        self.assertEqual(result["message"], MESSAGE)
        self.assertEqual(len(body["tools"]), 2)

    def test_named_choice(self):
        other = copy.deepcopy(TOOL)
        other["function"]["name"] = "other"
        body = dict(BODY, tools=[TOOL, other], tool_choice={"type": "function", "function": {"name": "get_test_temperature"}})
        _, sent = self.run_worker(body)
        self.assertEqual(sent["tools"], [TOOL])
        self.assertEqual(sent["tool_choice"], "required")

    def test_history_without_current_tools(self):
        history = BODY["messages"] + [MESSAGE, {"role": "tool", "tool_call_id": "call_test", "content": "21.5"}]
        result, sent = self.run_worker({"messages": history, "tool_choice": "none"}, {"role": "assistant", "content": "21,5 Grad"}, "stop")
        self.assertEqual(sent["messages"][1:], history)
        self.assertEqual(result["text"], "21,5 Grad")

    def test_required_and_none_guards(self):
        with self.assertRaises(worker.OfflineLLMError):
            self.run_worker(BODY, {"role": "assistant", "content": "22 Grad"}, "stop")
        with self.assertRaises(worker.OfflineLLMError):
            self.run_worker(dict(BODY, tool_choice="none"))
        with self.assertRaises(worker.OfflineLLMError):
            self.run_worker(BODY, reason="length")

    def test_normal_chat_and_length(self):
        result, sent = self.run_worker({"prompt": "Hallo"}, {"content": "Hallo"}, "length")
        self.assertEqual(result["finish_reason"], "length")
        self.assertEqual(result["text"], "Hallo")
        self.assertNotIn("tools", sent)
        self.assertIn("/no_think", sent["messages"][-1]["content"])


class ProbeTests(unittest.TestCase):
    def test_common_nulltest_embeds_current_probe_before_cleanup(self):
        folder = ROOT.parents[1] / "tools/dev/plugin_nulltest"
        candidates = list(folder.glob("MediaHub_Gemeinsamer_Nulltest_v*.ps1"))
        self.assertTrue(candidates, "Kein versioniertes gemeinsames Nulltest-Skript gefunden")
        def version(path):
            match = re.search(r"_v(\d+)\.(\d+)\.(\d+)", path.name)
            return tuple(map(int, match.groups())) if match else (-1, -1, -1)
        current = max(candidates, key=version)
        self.assertNotEqual(version(current), (-1, -1, -1))
        text = current.read_text(encoding="utf-8-sig")
        def embedded(name):
            line = next(l for l in text.splitlines() if "Write-Embedded" in l and name in l)
            return gzip.decompress(base64.b64decode(re.findall(r"'([^']*)'", line)[-1]))
        probes = list(folder.glob("MediaHub_InteraktionsKI_NativeToolProbe_v*.py"))
        self.assertTrue(probes, "Keine versionierte Native-Tool-Probe gefunden")
        probe_file = max(probes, key=version)
        self.assertEqual(version(probe_file), version(current),
                         "Nulltest und Native-Tool-Probe haben unterschiedliche Versionen")
        self.assertEqual(embedded("native_tool_calling_probe.py"), probe_file.read_bytes())
        script = embedded("Interaktions_KI_CPU_CUDA.ps1").decode("utf-8-sig")
        self.assertLess(script.index("& python -B $toolProbe"), script.index("try { Stop-OwnNode }"))
        self.assertIn('Contains("ECHTES NATIVES TOOL-CALLING BESTANDEN:', text)

    def test_probe_checks_simulated_result(self):
        folder = ROOT.parents[1] / "tools/dev/plugin_nulltest"
        probes = list(folder.glob("MediaHub_InteraktionsKI_NativeToolProbe_v*.py"))
        self.assertTrue(probes, "Keine versionierte Native-Tool-Probe gefunden")
        def version(path):
            match = re.search(r"_v(\d+)\.(\d+)\.(\d+)", path.name)
            return tuple(map(int, match.groups())) if match else (-1, -1, -1)
        path = max(probes, key=version)
        spec = importlib.util.spec_from_file_location("native_probe_test", path)
        probe = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(probe)
        seen = []
        def complete(payload):
            seen.append(payload)
            if payload.get("tool_choice") == "required" or isinstance(payload.get("tool_choice"), dict):
                return {"message": MESSAGE, "finish_reason": "tool_calls"}
            return {"message": {"role": "assistant", "content": "21,5 Grad"}, "finish_reason": "stop"}
        probe.exercise(complete)
        self.assertEqual(len(seen), 7)
        self.assertEqual(json.loads(seen[1]["messages"][-1]["content"])["temperature_celsius"], 21.5)
        with self.assertRaises(RuntimeError):
            probe.exercise(lambda _: {"message": {"content": "22 Grad"}, "finish_reason": "stop"})


class DiagnosticsTests(unittest.TestCase):
    def setUp(self):
        import os
        self.env = patch.dict(os.environ, {"MEDIAHUB_TOOL_DIAGNOSTICS": "1"})
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_disabled_has_no_logs_or_request_metadata(self):
        for value in ("", "0", "true"):
            with patch.dict(worker.os.environ, {"MEDIAHUB_TOOL_DIAGNOSTICS": value}), \
                    patch.object(worker.logging.Logger, "info") as log:
                WorkerTests().run_worker(BODY)
                (_, _), jobs = BridgeTests().dispatch(BODY)
                self.assertNotIn("_mediahub_diag_request", jobs[0]["payload"])
                log.assert_not_called()

    def test_rejected_length_logged_before_validation(self):
        with self.assertLogs("mediahub.tool_diagnostics", level="INFO") as logs:
            with self.assertRaises(worker.OfflineLLMError):
                WorkerTests().run_worker(BODY, reason="length")
        events = [json.loads(r.getMessage()) for r in logs.records]
        raw = next(e for e in events if e["event"] == "model_response")
        self.assertEqual(raw["finish_reason"], "length")
        self.assertIs(raw["token_limit"], True)
        self.assertLess([e["event"] for e in events].index("model_response"),
                        [e["event"] for e in events].index("model_response_rejected"))

    def test_unknown_finish_and_redaction(self):
        secret = "private content / password / device arguments"
        for module in (worker, web_bridge):
            info = module._diag_response({"content": secret, "reasoning_content": secret,
                "tool_calls": [{"id": secret, "function": {"name": "read_state", "arguments": secret}}]}, secret)
            self.assertNotIn(secret, json.dumps(info))
            self.assertEqual(info["finish_reason"], "missing_or_unknown")
            self.assertEqual(info["token_limit"], "not_proven")
            self.assertTrue(info["visible_answer"])
            self.assertEqual(module._diag_response({}, None)["finish_reason"], "missing_or_unknown")

    def test_worker_correlation_not_forwarded_to_model(self):
        rid = "a" * 32
        with self.assertLogs("mediahub.tool_diagnostics", level="INFO") as logs:
            _, sent = WorkerTests().run_worker(dict(BODY, _mediahub_diag_request=rid))
        self.assertNotIn("_mediahub_diag_request", sent)
        self.assertTrue(all(json.loads(r.getMessage())["request_id"] == rid for r in logs.records))

    def test_logger_failure_does_not_change_worker(self):
        with patch.object(worker.logging.Logger, "info", side_effect=OSError("secret")):
            result, _ = WorkerTests().run_worker(BODY)
        self.assertEqual(result["message"], MESSAGE)

    def test_model_http_failure_is_redacted(self):
        import urllib.error
        failure = urllib.error.HTTPError("http://private/SECRET", 400, "SECRET", {}, io.BytesIO(b"SECRET"))
        with patch.object(worker, "ensure_running"), \
                patch.object(worker.urllib.request, "urlopen", side_effect=failure), \
                self.assertLogs("mediahub.tool_diagnostics", level="INFO") as logs:
            with self.assertRaises(worker.OfflineLLMError):
                worker.create_handler({})({"payload": BODY})
        text = " ".join(r.getMessage() for r in logs.records)
        self.assertNotIn("SECRET", text)
        events = [json.loads(r.getMessage()) for r in logs.records]
        error = next(e for e in events if e["event"] == "model_transport_error")
        self.assertEqual(error["http_status"], 400)

    def test_enabling_diagnostics_preserves_worker_result_and_model_request(self):
        with patch.dict(worker.os.environ, {"MEDIAHUB_TOOL_DIAGNOSTICS": "0"}):
            original = WorkerTests().run_worker(BODY)
        with self.assertLogs("mediahub.tool_diagnostics", level="INFO"):
            enabled = WorkerTests().run_worker(BODY)
        self.assertEqual(original, enabled)

    def test_bridge_chain_and_repeated_history(self):
        class FakeBridge:
            def node(self, path, method, data):
                if path == "/jobs":
                    self.payload = data["payload"]
                    return {"id": "job-test"}
                output = {"message": MESSAGE, "finish_reason": "tool_calls"}
                if self.payload.get("tool_choice") == "none":
                    output = {"message": {"role": "assistant", "content": "private result"}, "finish_reason": "stop"}
                return {"status": "completed", "result": {"worker_id": "mediahub.interaktions_ki.worker", "output": output}}
        fake = FakeBridge()
        cls = web_bridge.Bridge.handler(fake)
        def dispatch(body):
            handler = object.__new__(cls)
            def reply(code, value):
                handler._diagnostic_reply(code, value)
                return code, value
            handler.reply = reply
            return handler.dispatch("POST", "/v1/chat/completions", body)
        history = BODY["messages"] + [MESSAGE, {"role": "tool", "tool_call_id": "call_test", "content": "PRIVATE_RESULT"}]
        follow = dict(BODY, messages=history, tools=[], tool_choice="none")
        with self.assertLogs("mediahub.tool_diagnostics", level="INFO") as logs:
            self.assertEqual(dispatch(BODY)[0], 200)
            self.assertEqual(dispatch(follow)[0], 200)
            self.assertEqual(dispatch(follow)[0], 200)
        text = " ".join(r.getMessage() for r in logs.records)
        self.assertNotIn("PRIVATE_RESULT", text)
        self.assertNotIn('"room"', text)
        events = [json.loads(r.getMessage()) for r in logs.records]
        results = [e for e in events if e["event"].startswith("tool_result_")]
        self.assertEqual([e["event"] for e in results], ["tool_result_received", "tool_result_history_repeated"])
        first = next(e for e in events if e["event"] == "https_response")
        self.assertEqual(results[0]["origin_request_id"], first["request_id"])
        self.assertEqual(results[0]["call_id_sha256"], first["tool_calls"][0]["call_id_sha256"])
        self.assertFalse(results[0]["execution_proven"])

    def test_bridge_schema_failure_logged_without_body(self):
        cls = web_bridge.Bridge.handler(object())
        h = object.__new__(cls)
        h.reply = lambda code, value: (h._diagnostic_reply(code, value), code)[1]
        with self.assertLogs("mediahub.tool_diagnostics", level="INFO") as logs:
            self.assertEqual(h.dispatch("POST", "/v1/chat/completions", dict(BODY, tools="SECRET")), 400)
        text = " ".join(r.getMessage() for r in logs.records)
        self.assertNotIn("SECRET", text)
        self.assertIn("request_schema_or_options", text)




class GroundedReadTests(unittest.TestCase):
    def test_catalog_uses_actual_definitions_without_model(self):
        question = {"role": "user", "content": "Welche ioBroker-Werkzeuge stehen dir zur Verfügung? Nenne sie mir."}
        with patch.object(worker, "configured_mode", return_value=None), \
             patch.object(worker, "ensure_running") as startup:
            result = worker.create_handler({})({"payload": dict(BODY, messages=[question], tool_choice="auto")})
            startup.assert_not_called()
        self.assertIn("get_test_temperature", result["text"])
        self.assertFalse(result["backend_verified"])
        self.assertEqual(result["provider"], "request_tool_metadata")
        self.assertEqual(result["tool_calls"], [])

    def test_catalog_does_not_override_required_or_other_questions(self):
        message = {"role": "user", "content": "Welche ioBroker-Werkzeuge stehen dir zur Verfügung?"}
        self.assertIsNone(worker._grounded_reply([message], [TOOL], "required"))
        self.assertIsNone(worker._grounded_reply([message], [], "auto"))
        self.assertIsNone(worker._grounded_reply([dict(message, content="Lies meine Temperatur")], [TOOL], "auto"))

    def evidence(self, states):
        call = copy.deepcopy(CALL)
        call["function"]["name"] = "get_states"
        return [{"role": "assistant", "content": None, "tool_calls": [call]},
                {"role": "tool", "tool_call_id": call["id"], "content": json.dumps({"ok": True, "data": {"states": states}})}]

    def test_missing_is_not_null_or_existing(self):
        messages = self.evidence([{"id": "test.present", "value": False},
                                  {"id": "test.null", "value": None},
                                  {"id": "test.missing", "value": None, "exists": False}])
        kind, text = worker._grounded_reply(messages, [], "auto")
        self.assertEqual(kind, "tool_evidence")
        self.assertIn("2 lesbare und 1 nicht vorhandene", text)
        self.assertIn('"test.present": gespeicherter Wert false', text)
        self.assertIn('"test.null": gespeicherter Wert null', text)
        self.assertNotIn('"test.missing": gespeicherter Wert', text)

    def test_timestamps_ack_and_missing_metadata_are_grounded(self):
        messages = self.evidence([
            {"id": "test.present", "value": False, "ts": 1795887147752, "ack": True},
            {"id": "test.null", "value": None, "ts": 0, "lc": 0, "ack": False},
            {"id": "test.missing", "value": None, "exists": False, "ts": 123456789, "ack": True}])
        text = worker._grounded_reply(messages, [], "auto")[1]
        self.assertIn("2026-11-28T17:32:27.752+00:00", text)
        self.assertIn("1970-01-01T00:00:00.000+00:00", text)
        self.assertNotIn("123456789", text)
        self.assertIn("ack=true: bestaetigter Statuswert", text)
        self.assertIn("ack=false: nicht bestaetigter", text)
        self.assertIn("kein Nachweis einer erfolgreichen physischen Geraeteansteuerung", text)
        self.assertIn("lc: vom Werkzeug nicht geliefert", text)
        self.assertIn('"test.null": gespeicherter Wert null', text)

    def test_invalid_timestamps_are_not_guessed(self):
        for timestamp in (True, None, "1795887147752", 10**30):
            text = worker._grounded_reply(self.evidence([
                {"id": "test.present", "value": 1, "ts": timestamp}]), [], "auto")[1]
            self.assertNotIn("2026-", text)
            self.assertNotIn("(UTC)", text)

    def test_evidence_requires_matching_call_and_latest_turn(self):
        messages = self.evidence([{"id": "test.missing", "value": None, "exists": False}])
        messages[-1]["tool_call_id"] = "wrong"
        self.assertIsNone(worker._grounded_reply(messages, [], "auto"))
        messages = self.evidence([{"id": "test.missing", "value": None, "exists": False}])
        messages.append({"role": "user", "content": "Was ist 2 plus 2?"})
        self.assertIsNone(worker._grounded_reply(messages, [], "auto"))

    def test_successful_or_malformed_results_keep_existing_flow(self):
        self.assertEqual(worker._grounded_reply(self.evidence([{"id": "test.present", "value": 21.5}]), [], "auto")[0], "tool_evidence")
        self.assertIsNone(worker._grounded_reply(self.evidence([{"id": "test.missing", "exists": False}]), [], "auto"))
        messages = self.evidence([])
        messages[-1]["content"] = '{"ok":false,"error":"test"}'
        self.assertIsNone(worker._grounded_reply(messages, [], "auto"))


class CpuRepairTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(patch.stopall)
        patch.object(worker, "_cpu_uncertain", False).start()
        patch.object(worker, "_cpu_uncertain_process", None).start()
        patch.object(worker, "_cpu_uncertain_checkpoint", None).start()
        patch.object(worker, "configured_mode", return_value="cpu").start()

    def test_concurrent_handlers_reject_early_and_release_after_success(self):
        import threading
        from concurrent.futures import ThreadPoolExecutor
        entered, release = threading.Event(), threading.Event()
        def startup(*args, **kwargs):
            entered.set()
            if not release.wait(5):
                raise AssertionError("test synchronization timeout")
        class Response(io.BytesIO):
            status = 200
        raw = json.dumps({"choices": [{"message": MESSAGE, "finish_reason": "tool_calls"}]}).encode()
        with patch.object(worker, "ensure_running", side_effect=startup), \
             patch.object(worker, "backend_evidence", return_value={}), \
             patch.object(worker.urllib.request, "urlopen", side_effect=lambda *a, **k: Response(raw)) as transport:
            with ThreadPoolExecutor(max_workers=2) as pool:
                first = pool.submit(worker.create_handler({}), {"payload": BODY})
                try:
                    self.assertTrue(entered.wait(3))
                    with self.assertRaisesRegex(worker.InferenceBusyError, "MEDIAHUB_CPU_BUSY"):
                        worker.create_handler({})({"payload": BODY})
                    transport.assert_not_called()
                finally:
                    release.set()
                self.assertEqual(first.result(timeout=3)["message"], MESSAGE)
            self.assertEqual(worker.create_handler({})({"payload": BODY})["message"], MESSAGE)
            self.assertEqual(transport.call_count, 2)

    def test_validation_startup_and_http_errors_release_admission(self):
        with self.assertRaises(ValueError):
            worker.create_handler({})({"payload": dict(BODY, max_tokens=0)})
        with patch.object(worker, "ensure_running", side_effect=RuntimeError("test")):
            with self.assertRaises(worker.OfflineLLMError):
                worker.create_handler({})({"payload": BODY})
        failure = worker.urllib.error.HTTPError("http://local", 400, "test", {}, None)
        with patch.object(worker, "ensure_running"), patch.object(worker.urllib.request, "urlopen", side_effect=failure):
            with self.assertRaises(worker.OfflineLLMError):
                worker.create_handler({})({"payload": BODY})
        self.assertFalse(worker._cpu_uncertain)
        self.assertEqual(WorkerTests().run_worker(BODY)[0]["message"], MESSAGE)

    def test_timeout_quarantines_until_owned_process_exits_and_redacts(self):
        from unittest.mock import Mock
        proc = Mock()
        proc.poll.return_value = None
        with patch.dict(worker.os.environ, {"MEDIAHUB_TOOL_DIAGNOSTICS": "1"}), \
             patch.object(worker, "owned_cpu_process", return_value=proc), \
             patch.object(worker, "ensure_running"), \
             patch.object(worker.urllib.request, "urlopen", side_effect=worker.urllib.error.URLError(TimeoutError("SECRET"))) as transport, \
             self.assertLogs("mediahub.tool_diagnostics", level="INFO") as logs:
            with self.assertRaises(worker.OfflineLLMError):
                worker.create_handler({})({"payload": dict(BODY, max_tokens=77)})
            with self.assertRaises(worker.InferenceBusyError):
                worker.create_handler({})({"payload": BODY})
            self.assertEqual(transport.call_count, 1)
        events = [json.loads(r.getMessage()) for r in logs.records]
        self.assertNotIn("SECRET", str(events))
        event = next(e for e in events if e["event"] == "model_transport_error")
        self.assertEqual(event["exception_type"], "URLError")
        self.assertEqual(event["reason_type"], "TimeoutError")
        self.assertEqual(event["max_tokens"], 77)
        self.assertGreaterEqual(event["elapsed_ms"], 0)
        proc.poll.return_value = 0
        self.assertEqual(WorkerTests().run_worker(BODY)[0]["message"], MESSAGE)
        self.assertFalse(worker._cpu_uncertain)

    def test_delayed_release_recovers_live_server_and_next_tool_round(self):
        from unittest.mock import Mock
        proc = Mock()
        proc.poll.return_value = None
        checkpoint = (proc,)
        with patch.object(worker, "inference_checkpoint", return_value=checkpoint), \
             patch.object(worker, "inference_completion", return_value=None) as completion, \
             patch.object(worker, "ensure_running"), \
             patch.object(worker.urllib.request, "urlopen", side_effect=TimeoutError("SECRET")):
            with self.assertRaises(worker.ModelTimeoutError):
                worker.create_handler({})({"payload": BODY})
            with self.assertRaisesRegex(worker.InferenceBusyError, "MEDIAHUB_CPU_OUTCOME_UNKNOWN"):
                WorkerTests().run_worker(BODY)
            completion.return_value = "task_released"
            result, _ = WorkerTests().run_worker(BODY)
            self.assertEqual(result["message"], MESSAGE)
            self.assertFalse(worker._cpu_uncertain)
        # The next turn must preserve the actual tool result and call ID.
        follow = dict(BODY, messages=BODY["messages"] + [MESSAGE,
            {"role": "tool", "tool_call_id": "call_test", "content": "21.5"}])
        result, sent = WorkerTests().run_worker(follow)
        self.assertEqual(sent["messages"][-1]["role"], "tool")
        self.assertEqual(sent["messages"][-1]["tool_call_id"], "call_test")
        self.assertEqual(sent["messages"][-1]["content"], "21.5")

    def test_concurrent_recovery_is_serialized(self):
        import threading
        from concurrent.futures import ThreadPoolExecutor
        entered, release = threading.Event(), threading.Event()
        def proof(checkpoint):
            entered.set()
            if not release.wait(5):
                raise AssertionError("test synchronization timeout")
            return "task_released"
        worker._cpu_uncertain = True
        with patch.object(worker, "inference_completion", side_effect=proof):
            with ThreadPoolExecutor(max_workers=2) as pool:
                first = pool.submit(WorkerTests().run_worker, BODY)
                try:
                    self.assertTrue(entered.wait(3))
                    with self.assertRaisesRegex(worker.InferenceBusyError, "MEDIAHUB_CPU_BUSY"):
                        worker.create_handler({})({"payload": BODY})
                finally:
                    release.set()
                self.assertEqual(first.result(timeout=3)[0]["message"], MESSAGE)

    def test_timeout_with_diagnostics_disabled_has_no_log_or_secret(self):
        with patch.dict(worker.os.environ, {"MEDIAHUB_TOOL_DIAGNOSTICS": "0"}), \
             patch.object(worker, "ensure_running"), \
             patch.object(worker.urllib.request, "urlopen", side_effect=TimeoutError("SECRET")), \
             patch.object(worker.logging.Logger, "info") as log:
            with self.assertRaisesRegex(worker.ModelTimeoutError, "^MEDIAHUB_MODEL_TIMEOUT$"):
                worker.create_handler({})({"payload": BODY})
            log.assert_not_called()

    def test_owned_log_requires_unique_matching_task_release(self):
        import auto_server
        import tempfile
        from unittest.mock import Mock
        launch = "slot launch_slot_: id  0 | task 42 | processing task, is_child = 0\n"
        release = "slot release: id  0 | task 42 | stop processing: n_tokens = 99\n"
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "llama.log"
            proc = Mock()
            proc.poll.return_value = None
            with patch.object(auto_server, "_owned_process", proc), \
                 patch.object(auto_server, "_owned_mode", "cpu"), \
                 patch.object(auto_server, "_owned_log", str(log)):
                for tail, expected in (("", None), (launch, None),
                    (release, None), (launch + release.replace("42", "43"), None),
                    (launch + release.rstrip(), None), (launch + release, "task_released"),
                    (launch + release + launch.replace("42", "43"), None)):
                    with self.subTest(tail=tail):
                        log.write_text("startup\n")
                        checkpoint = auto_server.inference_checkpoint()
                        with log.open("a") as f:
                            f.write(tail)
                        self.assertEqual(auto_server.inference_completion(checkpoint), expected)
                log.write_text("startup\n")
                checkpoint = auto_server.inference_checkpoint()
                log.write_text("changed\n" + launch + release)
                self.assertIsNone(auto_server.inference_completion(checkpoint))
                log.unlink()
                self.assertIsNone(auto_server.inference_completion(checkpoint))
                proc.poll.return_value = 0
                self.assertEqual(auto_server.inference_completion(checkpoint), "process_exited")
        self.assertIsNone(auto_server.inference_completion(None))

    def test_bridge_distinguishes_model_timeout_unknown_cpu_and_backend_error(self):
        for error, expected, code in (
            ("ModelTimeoutError: MEDIAHUB_MODEL_TIMEOUT", 504, "MEDIAHUB_MODEL_TIMEOUT"),
            ("InferenceBusyError: MEDIAHUB_CPU_OUTCOME_UNKNOWN", 503, "MEDIAHUB_CPU_OUTCOME_UNKNOWN"),
            ("OfflineLLMError: MEDIAHUB_BACKEND_TRANSPORT_ERROR", 502, None)):
            class FakeBridge:
                def node(self, path, *args):
                    return {"id": "test"} if path == "/jobs" else {"status": "failed", "error": error}
            h = object.__new__(web_bridge.Bridge.handler(FakeBridge()))
            h.reply = lambda status, body: (status, body)
            status, body = h.dispatch("POST", "/v1/chat/completions", BODY)
            self.assertEqual(status, expected)
            self.assertEqual(body["error"].get("code"), code)

    def test_cpu_permanent_timeout_budget_and_cuda_keeps_default(self):
        raw = json.dumps({"choices": [{"message": MESSAGE, "finish_reason": "tool_calls"}]}).encode()
        class Response(io.BytesIO):
            status = 200
        for mode, flag, expected in (("cpu", "1", 210), ("cpu", "0", 210),
                                     ("cpu", "true", 210), ("cuda", "1", 120)):
            with self.subTest(mode=mode, flag=flag), \
                 patch.dict(worker.os.environ, {"MEDIAHUB_CPU_TEST_PROFILE": flag}), \
                 patch.object(worker, "configured_mode", return_value=mode), \
                 patch.object(worker, "ensure_running"), \
                 patch.object(worker, "backend_evidence", return_value={}), \
                 patch.object(worker.urllib.request, "urlopen", return_value=Response(raw)) as request:
                worker.create_handler({})({"payload": BODY})
                self.assertEqual(request.call_args.kwargs["timeout"], expected)

    def test_bridge_test_budget_covers_start_plus_model(self):
        bridge = object.__new__(web_bridge.Bridge)
        bridge.node_url, bridge.token = "http://127.0.0.1:8766", "test"
        for flag, expected in (("1", 360), ("0", 180), ("true", 180)):
            with patch.dict(worker.os.environ, {"MEDIAHUB_CPU_TEST_PROFILE": flag}), \
                 patch.object(web_bridge.urllib.request, "urlopen", return_value=io.BytesIO(b'{}')) as request:
                bridge.node("/health")
                self.assertEqual(request.call_args.kwargs["timeout"], expected)
        self.assertGreater(360, 120 + 210)
        self.assertLess(120 + 2 * 210, 600)

    def test_cuda_does_not_use_cpu_admission(self):
        with patch.object(worker, "configured_mode", return_value="cuda"):
            worker._cpu_admission.acquire()
            try:
                self.assertEqual(WorkerTests().run_worker(BODY)[0]["message"], MESSAGE)
            finally:
                worker._cpu_admission.release()

    def test_incomplete_transport_blocks_unowned_cpu_until_restart(self):
        with patch.object(worker, "ensure_running"), \
             patch.object(worker, "owned_cpu_process", return_value=None), \
             patch.object(worker.urllib.request, "urlopen", side_effect=worker.http.client.IncompleteRead(b"SECRET")):
            with self.assertRaises(worker.OfflineLLMError):
                worker.create_handler({})({"payload": BODY})
        with self.assertRaises(worker.InferenceBusyError):
            WorkerTests().run_worker(BODY)

    def test_invalid_launch_configuration_preserves_worker_error(self):
        with patch.object(worker, "configured_mode", side_effect=RuntimeError("invalid config")):
            with self.assertRaisesRegex(worker.OfflineLLMError, "Automatischer llama-server-Start"):
                worker.create_handler({})({"payload": BODY})

    def test_actual_launch_plan_cpu_permanent_and_cuda_unchanged(self):
        import auto_server
        from unittest.mock import Mock
        for profile, flag, memory in (("cpu", "0", "0"), ("cpu", "1", "0"), ("cuda", "1", "0"),
                                      ("cpu", "0", "1"), ("cpu", "1", "1"), ("cuda", "1", "1")):
            with self.subTest(profile=profile, flag=flag, memory=memory), \
                 patch.dict(worker.os.environ, {"MEDIAHUB_CPU_TEST_PROFILE": flag, "MEDIAHUB_CPU_MEMORY_TEST_PROFILE": memory}), \
                 patch.object(auto_server, "configured_mode", return_value=profile), \
                 patch.object(auto_server, "_paths", return_value=(Path("llama-server.exe"), Path("model.gguf"))), \
                 patch.object(auto_server, "server_health", return_value={"reachable": False}), \
                 patch.object(auto_server, "_owned_process", None), \
                 patch.object(auto_server, "_owned_mode", None), \
                 patch.object(auto_server, "_owned_log", None), \
                 patch.object(auto_server, "plan_launch", return_value={"command": ["llama-server.exe", "--threads", "4"]}) as plan, \
                 patch.object(auto_server, "launch_foreground", return_value={"process": Mock()}) as launch:
                auto_server.ensure_running("http://127.0.0.1:8767", runtime_root=ROOT)
                command = launch.call_args.args[0]["command"]
                self.assertEqual(plan.call_args.kwargs["cpu_threads"], 4)
                self.assertEqual(plan.call_args.kwargs["gpu_layers"], 99 if profile == "cuda" else 0)
                self.assertEqual("--threads-batch" in command, profile == "cpu")
                self.assertEqual("--parallel" in command, profile == "cpu")
                self.assertEqual("-lv" in command, profile == "cuda")
                memory_enabled = profile == "cpu"
                self.assertEqual("--ctx-size" in command, memory_enabled)
                if memory_enabled:
                    self.assertEqual(command[command.index("--ctx-size") + 1], "16384")
                    self.assertEqual(command[command.index("--cache-ram") + 1], "0")
                    self.assertIn("--cache-prompt", command)
                    self.assertIn("--no-context-shift", command)
                else:
                    self.assertNotIn("--cache-ram", command)

    def test_bridge_transport_error_reply_keeps_request_correlation(self):
        from unittest.mock import Mock
        class FakeBridge:
            def node(self, *args):
                raise TimeoutError("SECRET")
        h = object.__new__(web_bridge.Bridge.handler(FakeBridge()))
        h.send_response, h.send_header, h.end_headers, h.wfile = Mock(), Mock(), Mock(), Mock()
        with patch.dict(worker.os.environ, {"MEDIAHUB_TOOL_DIAGNOSTICS": "1"}), \
             self.assertLogs("mediahub.tool_diagnostics", level="INFO") as logs:
            with self.assertRaises(TimeoutError):
                h.dispatch("POST", "/v1/chat/completions", BODY)
            h.reply(502, {"error": "transport failed"})
        events = [json.loads(r.getMessage()) for r in logs.records]
        self.assertEqual(events[-1]["event"], "https_write_complete")
        self.assertEqual(len({e["request_id"] for e in events}), 1)
        self.assertNotIn("SECRET", str(events))

    def test_cpu_permanent_profile_does_not_change_cuda_or_input(self):
        import auto_server
        command = ["llama-server", "--threads", "4", "--n-gpu-layers", "0"]
        for flag in ("", "0", "true", "1"):
            with patch.dict(worker.os.environ, {"MEDIAHUB_CPU_TEST_PROFILE": flag, "MEDIAHUB_CPU_MEMORY_TEST_PROFILE": "0"}):
                expected = command + ["--threads-batch", "8", "--parallel", "1", "--ctx-size", "16384", "--cache-ram", "0", "--cache-prompt", "--no-context-shift"]
                self.assertEqual(auto_server._cpu_test_command(command, "cpu"), expected)
                self.assertEqual(auto_server._cpu_test_command(command, "cuda"), command)
        self.assertNotIn("--parallel", command)

    def test_permanent_memory_profile_preserves_input(self):
        import auto_server
        command = ["llama-server", "--threads", "4", "--n-gpu-layers", "0"]
        original = command.copy()
        for memory in ("", "0", "true", "1"):
            with patch.dict(worker.os.environ, {"MEDIAHUB_CPU_TEST_PROFILE": "1", "MEDIAHUB_CPU_MEMORY_TEST_PROFILE": memory}):
                result = auto_server._cpu_test_command(command, "cpu")
                self.assertEqual(result[result.index("--ctx-size") + 1], "16384")
                self.assertEqual(auto_server._cpu_test_command(command, "cuda"), original)
                self.assertEqual(command, original)

    def test_bridge_busy_has_distinct_temporary_status(self):
        class FakeBridge:
            def node(self, path, *args):
                return {"id": "test"} if path == "/jobs" else {"status": "failed", "error": "InferenceBusyError: MEDIAHUB_CPU_BUSY"}
        h = object.__new__(web_bridge.Bridge.handler(FakeBridge()))
        h.reply = lambda code, body: (code, body)
        code, body = h.dispatch("POST", "/v1/chat/completions", BODY)
        self.assertEqual(code, 503)
        self.assertEqual(body["error"]["code"], "MEDIAHUB_CPU_BUSY")
        self.assertEqual(BridgeTests().dispatch(BODY, failed=True)[0][0], 502)

    def test_https_write_completion_failure_and_disabled_diagnostics(self):
        from unittest.mock import Mock
        for enabled in ("0", "1"):
            for fails in (False, True):
                with self.subTest(enabled=enabled, fails=fails):
                    h = object.__new__(web_bridge.Bridge.handler(object()))
                    h._diagnostic_id = "b" * 32
                    h.send_response = Mock()
                    h.send_header = Mock()
                    h.end_headers = Mock()
                    h.wfile = Mock()
                    if fails:
                        h.wfile.flush.side_effect = BrokenPipeError("SECRET")
                    with patch.dict(worker.os.environ, {"MEDIAHUB_TOOL_DIAGNOSTICS": enabled}), \
                         patch.object(web_bridge.logging.Logger, "info") as log:
                        if fails:
                            with self.assertRaises(BrokenPipeError):
                                h.reply(200, {"choices": [{"message": MESSAGE, "finish_reason": "tool_calls"}]})
                        else:
                            h.reply(200, {"choices": [{"message": MESSAGE, "finish_reason": "tool_calls"}]})
                        if enabled == "0":
                            log.assert_not_called()
                        else:
                            events = [json.loads(c.args[1]) for c in log.call_args_list]
                            self.assertNotIn("SECRET", str(events))
                            self.assertEqual(events[-1]["event"], "https_write_error" if fails else "https_write_complete")
                            if fails:
                                self.assertEqual(events[-1]["exception_type"], "BrokenPipeError")


if __name__ == "__main__":
    unittest.main()


class DynamicRoutingTests(unittest.TestCase):
    def tools(self):
        names = ["system_info", "list_hosts", "list_instances", "get_logs", "get_states",
                 "search_objects", "list_devices", "read_file", "get_script", "custom_plugin_tool"]
        return [{"type": "function", "function": {"name": n, "description": n,
                "parameters": {"type": "object", "properties": {}, "additionalProperties": False}}} for n in names]

    def test_groups_unknown_fallback_and_history_preserved(self):
        tools = self.tools()
        messages = [{"role": "user", "content": "Systemzustand"}]
        selected = worker._route_tools(messages, tools)
        self.assertLess(len(selected), len(tools))
        self.assertIn("system_info", [t["function"]["name"] for t in selected])
        self.assertEqual(worker._route_tools([{"role": "user", "content": "Unklare Aufgabe"}], tools), tools)
        selected = worker._route_tools([{"role": "user", "content": "custom_plugin_tool"}], tools)
        self.assertEqual([t["function"]["name"] for t in selected], ["custom_plugin_tool"])
        history = messages + [{"role": "assistant", "tool_calls": [{"function": {"name": "read_file"}}]}]
        self.assertIn("read_file", [t["function"]["name"] for t in worker._route_tools(history, tools)])
        self.assertEqual(len(tools), 10)

    def test_collision_and_small_catalog_unchanged(self):
        tools = self.tools()
        tools[0]["function"]["name"] = worker._ROUTE_TOOL
        self.assertEqual(worker._route_tools([{"role": "user", "content": "System"}], tools), tools)
        self.assertEqual(worker._route_tools(BODY["messages"], [TOOL]), [TOOL])

    def test_model_selection_and_bounded_expansion_with_same_budget(self):
        tools = self.tools()
        payload = {"messages": [{"role": "system", "content": "Keep all safety and confirmation rules."},
                                {"role": "user", "content": "Systemstatus"}], "tools": tools, "tool_choice": "auto"}
        original = copy.deepcopy(payload)
        route = {"role": "assistant", "content": None, "tool_calls": [{"id": "local1", "type": "function",
                  "function": {"name": worker._ROUTE_TOOL, "arguments": '{"names":["custom_plugin_tool"]}'}}]}
        real = {"role": "assistant", "content": None, "tool_calls": [{"id": "real1", "type": "function",
                 "function": {"name": "custom_plugin_tool", "arguments": '{}'}}]}
        sent = []
        class Response(io.BytesIO):
            status = 200
        def request(req, timeout):
            self.assertTrue(worker._cpu_admission.locked())
            sent.append((json.loads(req.data), timeout))
            message = route if len(sent) == 1 else real
            return Response(json.dumps({"choices": [{"message": message, "finish_reason": "tool_calls"}],
                                       "usage": {"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 12}}).encode())
        with patch.object(worker, "configured_mode", return_value="cpu"), patch.object(worker, "ensure_running"), \
             patch.object(worker, "backend_evidence", return_value={}), patch.object(worker.urllib.request, "urlopen", side_effect=request):
            result = worker.create_handler({})({"payload": payload})
        self.assertEqual(len(sent), 2)
        self.assertLess(len(sent[0][0]["tools"]), len(tools))
        self.assertEqual(sent[1][0]["tools"], tools)
        self.assertLessEqual(sent[1][1], sent[0][1])
        self.assertEqual(result["tool_calls"], real["tool_calls"])
        self.assertEqual(result["usage"]["prompt_tokens"], 20)
        self.assertEqual(payload, original)
        self.assertTrue(sent[0][0]["messages"][0]["content"].startswith(original["messages"][0]["content"]))
        self.assertFalse(worker._cpu_admission.locked())

    def test_unknown_schema_request_rejected_and_no_external_execution(self):
        schema = worker._routing_schema(self.tools())["function"]["parameters"]
        protocol.check_schema(schema)
        for names in (["not_authorized"], [], ["get_states", "get_states"]):
            with self.subTest(names=names), self.assertRaises(ValueError):
                protocol.validate({"names": names}, schema)

    def test_explicit_subset_required_none_and_named_preserved(self):
        tools = self.tools()
        fixture = WorkerTests()
        msg = {"role": "assistant", "content": "Kurzantwort"}
        for options in ({"tool_choice": "none"}, {"mediahub_tool_subset": ["system_info"], "tool_choice": "auto"}):
            with self.subTest(options=options):
                _, sent = fixture.run_worker(dict(messages=[{"role": "user", "content": "Systemstatus"}], tools=tools, **options), msg, "stop")
                self.assertNotIn(worker._ROUTE_TOOL, [t["function"]["name"] for t in sent["tools"]])
        call = {"role": "assistant", "content": None, "tool_calls": [{"id": "a", "type": "function", "function": {"name": "system_info", "arguments": "{}"}}]}
        for choice in ("required", {"type": "function", "function": {"name": "system_info"}}):
            _, sent = fixture.run_worker({"messages": [{"role": "user", "content": "Systemstatus"}], "tools": tools, "tool_choice": choice}, call)
            self.assertNotIn(worker._ROUTE_TOOL, [t["function"]["name"] for t in sent["tools"]])

    def test_expansion_timeout_retains_quarantine_and_never_retries(self):
        from unittest.mock import Mock
        route = {"role": "assistant", "tool_calls": [{"id": "local", "type": "function", "function": {
            "name": worker._ROUTE_TOOL, "arguments": '{"names":["read_file"]}'}}]}
        class Response(io.BytesIO):
            status = 200
        raw = json.dumps({"choices": [{"message": route, "finish_reason": "tool_calls"}]}).encode()
        proc = Mock(); proc.poll.return_value = None
        saved = (worker._cpu_uncertain, worker._cpu_uncertain_process, worker._cpu_uncertain_checkpoint)
        try:
            worker._cpu_uncertain = False
            with patch.object(worker, "configured_mode", return_value="cpu"), patch.object(worker, "ensure_running"), \
                 patch.object(worker, "owned_cpu_process", return_value=proc), \
                 patch.object(worker, "inference_checkpoint", return_value="specific-task"), \
                 patch.object(worker.urllib.request, "urlopen", side_effect=[Response(raw), TimeoutError()]) as transport:
                with self.assertRaises(worker.ModelTimeoutError):
                    worker.create_handler({})({"payload": {"messages": [{"role": "user", "content": "Systemstatus"}],
                                               "tools": self.tools(), "tool_choice": "auto"}})
                self.assertEqual(transport.call_count, 2)
                self.assertTrue(worker._cpu_uncertain)
                self.assertEqual(worker._cpu_uncertain_checkpoint, "specific-task")
        finally:
            worker._cpu_uncertain, worker._cpu_uncertain_process, worker._cpu_uncertain_checkpoint = saved

    def test_schema_routing_does_not_run_with_disabled_diagnostics_logging(self):
        with patch.dict(worker.os.environ, {"MEDIAHUB_TOOL_DIAGNOSTICS": "0"}), patch.object(worker.logging, "getLogger") as log:
            result, sent = WorkerTests().run_worker({"messages": [{"role": "user", "content": "Systemstatus"}],
                "tools": self.tools(), "tool_choice": "auto"}, {"role": "assistant", "content": "Keine belegte Aussage."}, "stop")
            self.assertEqual(result["text"], "Keine belegte Aussage.")
            self.assertIn(worker._ROUTE_TOOL, [t["function"]["name"] for t in sent["tools"]])
            log.assert_not_called()

    def test_bare_tool_json_requires_new_native_model_response(self):
        payload = {"messages": [{"role": "user", "content": "Systemstatus"}], "tools": self.tools(), "tool_choice": "auto"}
        bare = {"role": "assistant", "content": '{"name":"system_info","arguments":{}}'}
        native = {"role": "assistant", "content": None, "tool_calls": [{"id": "real-model-id", "type": "function", "function": {"name": "system_info", "arguments": "{}"}}]}
        class Response(io.BytesIO):
            status = 200
        def response(message, reason):
            return Response(json.dumps({"choices": [{"message": message, "finish_reason": reason}]}).encode())
        with patch.object(worker, "ensure_running"), patch.object(worker, "backend_evidence", return_value={}), \
             patch.object(worker.urllib.request, "urlopen", side_effect=[response(bare, "stop"), response(native, "tool_calls")]) as request:
            output = worker.create_handler({})({"payload": payload})
            self.assertEqual(output["message"], native)
            self.assertEqual(request.call_count, 2)
            self.assertLessEqual(request.call_args_list[1].kwargs["timeout"], request.call_args_list[0].kwargs["timeout"])
        with patch.object(worker, "ensure_running"), patch.object(worker.urllib.request, "urlopen", side_effect=[response(bare, "stop"), response(bare, "stop")]) as request:
            with self.assertRaisesRegex(worker.OfflineLLMError, "MEDIAHUB_NATIVE_TOOL_FORMAT"):
                worker.create_handler({})({"payload": payload})
            self.assertEqual(request.call_count, 2)

    def test_explicit_json_example_is_not_executed(self):
        bare = {"role": "assistant", "content": '{"name":"system_info","arguments":{}}'}
        output, sent = WorkerTests().run_worker({"messages": [{"role": "user", "content": "Zeige ein JSON-Beispiel fuer system_info"}],
                                              "tools": self.tools(), "tool_choice": "auto"}, bare, "stop")
        self.assertEqual(output["message"], bare)
        self.assertEqual(output["tool_calls"], [])


class IoBrokerCpuCudaSchemaRegressionTests(unittest.TestCase):
    # Exact system_info definition observed in the real Admin 8.3.15 request
    # on 2026-11-29. No arguments, messages, credentials or device data stored.
    TOOL = {"type": "function", "function": {
        "name": "system_info", "description": "Get system and js-controller information",
        "parameters": {"type": "object", "properties": {},
                       "$schema": "http://json-schema.org/draft-07/schema#"}}}

    def test_real_schema_preserved_through_bridge_and_both_workers(self):
        call = {"id": "schema-regression", "type": "function",
                "function": {"name": "system_info", "arguments": "{}"}}
        message = {"role": "assistant", "content": None, "tool_calls": [call]}
        body = dict(BODY, tools=[self.TOOL], tool_choice="auto")
        original = copy.deepcopy(body)
        for profile in ("cpu", "cuda"):
            with self.subTest(profile=profile), patch.object(worker, "configured_mode", return_value=profile):
                output, sent = WorkerTests().run_worker(body, message)
                (status, reply), jobs = BridgeTests().dispatch(body, output)
                self.assertEqual(status, 200)
                self.assertEqual(reply["choices"][0]["message"], message)
                self.assertEqual(jobs[0]["payload"]["tools"], [self.TOOL])
                self.assertEqual(sent["tools"], [self.TOOL])
        self.assertEqual(body, original)

    def test_annotation_support_does_not_disable_schema_validation(self):
        schema = self.TOOL["function"]["parameters"]
        protocol.check_schema(schema)
        protocol.validate({}, schema)
        for invalid in (dict(schema, unsupportedKeyword=True), dict(schema, **{"$schema": False})):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                protocol.check_schema(invalid)
        with self.assertRaises(ValueError):
            protocol.validate([], schema)
        bad = copy.deepcopy(self.TOOL)
        bad["function"]["parameters"]["unsupportedKeyword"] = True
        (status, _), jobs = BridgeTests().dispatch(dict(BODY, tools=[bad]))
        self.assertEqual(status, 400)
        self.assertEqual(jobs, [])

    def test_explicit_cpu_plan_and_cuda_optimizations_remain_intact(self):
        import auto_server
        cpu = ["llama-server", "--threads", "6", "--threads-batch=12", "--parallel", "2",
               "--ctx-size=8192", "--cache-ram", "256", "--no-cache-prompt", "--context-shift"]
        cuda = ["llama-server", "--n-gpu-layers", "99", "--flash-attn", "on", "--ctx-size", "32768"]
        self.assertEqual(auto_server._cpu_test_command(cpu, "cpu"), cpu)
        self.assertEqual(auto_server._cpu_test_command(cuda, "cuda"), cuda)
