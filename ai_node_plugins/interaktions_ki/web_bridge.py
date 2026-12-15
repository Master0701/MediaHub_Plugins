"""Local-only compatibility API for the original MediaHub KI chat page.

Run as a separate foreground process; does not change Compute Node or plugin runtime.
Requires an existing Compute Node API token via environment or CLI argument.
"""
import argparse
import base64
import hmac
import json
import logging
import hashlib
import re
import os
import sqlite3
import threading
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

# Load beside this installed bridge: the service uses spec_from_file_location
# after the plugin loader has removed its temporary sys.path entry.
import importlib.util
_protocol_spec = importlib.util.spec_from_file_location(
    "mediahub_interaktions_ki_tool_protocol", Path(__file__).with_name("tool_protocol.py"))
tool_protocol = importlib.util.module_from_spec(_protocol_spec)
_protocol_spec.loader.exec_module(tool_protocol)

import time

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


MAX_BODY = 1024 * 1024
JARVIS_PHASES = ('off','armed','listening','transcribing','thinking','preparing','speaking','blocked','error','suspended','closed','busy','unavailable')

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def jarvis_local_url(node_url):
    """Never proxy a caller-supplied target or forward credentials to a remote host."""
    try:
        u=urllib.parse.urlsplit(node_url)
        if (u.scheme=='http' and u.hostname in ('127.0.0.1','localhost') and u.port
                and u.username is None and u.password is None and u.path in ('','/')
                and not u.query and not u.fragment):
            return 'http://127.0.0.1:'+str(u.port)+'/voice-settings'
    except ValueError:
        pass
    return None

def jarvis_visual(node_url):
    url=jarvis_local_url(node_url)
    if url is None: return None
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),_NoRedirect())
    try:
        with opener.open(url+'/live',timeout=.65) as response:
            raw=response.read(4097)
        if len(raw)>4096: return None
        data=json.loads(raw)
        phase=data.get('phase'); level=data.get('level')
        if phase not in JARVIS_PHASES or type(level) is not int or not 0<=level<=100: return None
        return {'phase':phase,'level':level if phase=='speaking' else 0}
    except (OSError,ValueError,AttributeError):
        return None

class Bridge:
    def __init__(self, page, db, node_url, token):
        self.page = Path(page).read_bytes()
        hud = Path(page).with_name('jarvis.html')
        self.jarvis_page = hud.read_bytes() if hud.is_file() else None
        self.db = sqlite3.connect(str(db), check_same_thread=False)
        self.lock = threading.RLock()
        self.node_url = node_url.rstrip("/")
        self.token = token
        self.voice_lock=threading.RLock()
        self.voice_session=None
        self.voice_closed=False
        with self.lock:
            self.db.executescript("""
                CREATE TABLE IF NOT EXISTS chats(id TEXT PRIMARY KEY,title TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS messages(id TEXT PRIMARY KEY,chat_id TEXT NOT NULL,
                    role TEXT NOT NULL,content TEXT NOT NULL);
            """)
            self.db.commit()

    def _voice_node(self, data, timeout=8):
        url=jarvis_local_url(self.node_url)
        if url is None: raise ValueError('voice_requires_loopback_node')
        origin=url.rsplit('/',1)[0]
        req=urllib.request.Request(url+'/chat',data=json.dumps(data).encode(),method='POST',
            headers={'Content-Type':'application/json','Authorization':'Bearer '+self.token,'Origin':origin})
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),_NoRedirect())
        with opener.open(req,timeout=timeout) as response:
            raw=response.read(12*1024*1024+1)
        if len(raw)>12*1024*1024: raise ValueError('voice_response_too_large')
        result=json.loads(raw)
        if not isinstance(result,dict): raise ValueError('invalid_voice_response')
        return result

    def network_voice(self, data, timeout=360):
        url = jarvis_local_url(self.node_url)
        if url is None:
            raise ValueError('voice_requires_loopback_node')
        origin = url.rsplit('/', 1)[0]
        req = urllib.request.Request(url + '/network', data=json.dumps(data).encode(), method='POST',
            headers={'Content-Type':'application/json','Authorization':'Bearer '+self.token,'Origin':origin})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
        try:
            with opener.open(req, timeout=timeout) as response:
                raw = response.read(17*1024*1024+1)
        except urllib.error.HTTPError as exc:
            try:
                reason = json.loads(exc.read(4096)).get('error', 'Jarvis nicht verfügbar')
            except Exception:
                reason = 'Jarvis nicht verfügbar (HTTP %s)' % exc.code
            raise ValueError(str(reason)[:500]) from None
        if len(raw) > 17*1024*1024:
            raise ValueError('voice_response_too_large')
        result = json.loads(raw)
        if not isinstance(result, dict):
            raise ValueError('invalid_voice_response')
        return result

    def _voice_snapshot(self):
        s=self.voice_session
        if s is None: return {'running':False,'mode':'off','chat_id':None,'revision':0,'generation':None,'error':''}
        return {k:s[k] for k in ('running','mode','chat_id','revision','generation','error','finished','last_result')}

    def _voice_history(self, cid):
        # Same bounds as the local Node endpoint. Only this chat, in DB order.
        with self.lock:
            rows=self.db.execute('SELECT role,content FROM messages WHERE chat_id=? AND role IN (?,?) ORDER BY rowid DESC LIMIT 12',(cid,'user','assistant')).fetchall()
        messages=[]; used=0
        for role,content in rows:
            if not isinstance(content,str) or not content.strip(): break
            size=len(content.encode('utf-8'))
            if used+size>2000: break
            messages.append({'role':role,'content':content}); used+=size
        return list(reversed(messages))

    def _voice_collect(self, s, action='poll'):
        request={'action':action,'session':s['id'],'after':s['revision']}
        if action=='poll': request['history']=self._voice_history(s['chat_id'])
        data=self._voice_node(request,timeout=90 if action=='stop' else 8)
        if data.get('matched') is False:
            if s.get('uncertain'):
                raise RuntimeError('start_outcome_uncertain')
            s.update(running=False,finished=True,error='Sprachsitzung nicht mehr vorhanden.'); return
        if data.get('matched') is not True or type(data.get('running')) is not bool or not isinstance(data.get('events'),list) or len(data['events'])>64:
            raise ValueError('invalid_voice_session_response')
        s['uncertain']=False
        cursor=s['revision']; rows=[]
        for event in data['events']:
            if not isinstance(event,dict) or type(event.get('seq')) is not int or event['seq']!=cursor+1:
                raise ValueError('invalid_voice_sequence')
            text,answer=event.get('text'),event.get('answer')
            if not all(isinstance(x,str) and x.strip() and len(x)<=16000 for x in (text,answer)):
                raise ValueError('invalid_voice_turn')
            cursor+=1
            for role,content in (('user',text),('assistant',answer)):
                rows.append(('voice-'+s['id']+'-'+str(cursor)+'-'+role,s['chat_id'],role,content))
        with self.lock, self.db:
            if not self.db.execute('SELECT 1 FROM chats WHERE id=?',(s['chat_id'],)).fetchone():
                raise ValueError('bound_chat_missing')
            self.db.executemany('INSERT OR IGNORE INTO messages(id,chat_id,role,content) VALUES(?,?,?,?)',rows)
        # Do not acknowledge until the entire pair is durably stored.
        s.update(revision=cursor,running=data['running'],last_result=str(data.get('last_result',''))[:100],error='')
        # One more poll acknowledges the last completed batch after stop.
        if not data['running'] and not rows: s['finished']=True

    def _voice_loop(self, session):
        while True:
            with self.voice_lock:
                if self.voice_closed or self.voice_session is not session or session['finished']: return
                try: self._voice_collect(session)
                except Exception: session['error']=('Start unbestätigt; bei Bedarf lokal stoppen und Node neu starten.' if session.get('uncertain') else 'Sprachdienst nicht erreichbar; Chat-Zuordnung bleibt erhalten.')
            time.sleep(.5)

    def voice_control(self, body):
        with self.voice_lock:
            action=body.get('action')
            if self.voice_closed: return 503,{'error':'voice_bridge_closed'}
            if action=='status' and set(body)=={'action'}: return 200,self._voice_snapshot()
            if action=='start' and set(body)=={'action','mode','chat_id'} and body.get('mode') in ('manual','wake'):
                if self.voice_session is not None and not self.voice_session['finished']:
                    return 409,{'error':'Sprachbetrieb bereits aktiv oder Abschluss ausstehend.'}
                cid=body['chat_id']
                if not isinstance(cid,str): return 400,{'error':'invalid_chat_id'}
                with self.lock:
                    if not self.db.execute('SELECT 1 FROM chats WHERE id=?',(cid,)).fetchone(): return 404,{'error':'Chat nicht gefunden'}
                s={'id':uuid.uuid4().hex,'chat_id':cid,'mode':body['mode'],'running':True,'revision':0,'generation':uuid.uuid4().hex,'error':'','finished':False,'last_result':'starting','uncertain':False}
                self.voice_session=s
                try:
                    if self._voice_node({'action':'start','session':s['id'],'mode':s['mode'],'history':self._voice_history(cid)},timeout=90).get('accepted') is not True: raise ValueError('start_not_confirmed')
                except urllib.error.HTTPError as exc:
                    # Explicit refusal by Node. No retry or browser fallback.
                    if exc.code in (400,401,403,404,409,503):
                        try: reason=str(json.loads(exc.read(4096)).get('error','Start abgewiesen'))[:500]
                        except Exception: reason='Start abgewiesen'
                        s.update(running=False,finished=True,error=reason)
                        return 409,{'error':reason}
                    s['error']='Start nicht bestätigt.';s['uncertain']=True
                except Exception: s['error']='Start nicht bestätigt.';s['uncertain']=True
                threading.Thread(target=self._voice_loop,args=(s,),daemon=True,name='mediahub-chat-voice').start()
                return (200 if not s['error'] else 503),(self._voice_snapshot() if not s['error'] else {'error':s['error']})
            if action=='stop' and set(body)=={'action'}:
                s=self.voice_session
                if s and not s['finished']:
                    try:
                        self._voice_collect(s,'stop')
                        if s['running']: raise RuntimeError('stop_not_confirmed')
                        if not s['finished']: self._voice_collect(s)
                    except Exception:
                        s['error']='Stopp oder Chat-Abschluss nicht bestätigt.'
                        return 409,{'error':s['error']}
                return 200,self._voice_snapshot()
            return 400,{'error':'invalid_voice_control'}

    def close_voice(self):
        # Called while the Node API is still reachable, if possible.
        with self.voice_lock:
            try:
                s=self.voice_session
                if s and not s['finished']:
                    self._voice_collect(s,'stop')
                    if not s['finished']: self._voice_collect(s)
            finally: self.voice_closed=True

    def node(self, path, method="GET", data=None):
        headers = {"Authorization": "Bearer " + self.token}
        if data is not None:
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(self.node_url + path,
            data=json.dumps(data).encode("utf-8") if data is not None else None,
            headers=headers, method=method)
        with urllib.request.urlopen(req, timeout=360 if os.environ.get("MEDIAHUB_CPU_TEST_PROFILE") == "1" else 180) as resp:
            return json.load(resp)

    def handler(self, lan_host=None, lan_password=None, lan_credentials=None, api_key=None):
        bridge = self
        # Per-server bounded, expiring metadata; no chat text or tool result values.
        diagnostic_calls = {}
        diagnostic_lock = threading.RLock()
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                print("%s - %s" % (self.address_string(), fmt % args))
            def reply(self, code, value):
                self._diagnostic_reply(code, value)
                raw = json.dumps(value, ensure_ascii=False).encode("utf-8")
                rid = getattr(self, "_diagnostic_id", None) or getattr(self, "_diagnostic_failed_id", None)
                started = time.monotonic()
                try:
                    self._reply_started = True
                    self.send_response(code)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("X-Content-Type-Options", "nosniff")
                    self.send_header("Content-Length", str(len(raw)))
                    self.end_headers()
                    self.wfile.write(raw)
                    self.wfile.flush()
                except OSError as exc:
                    if rid:
                        _diag("https_write_error", rid, http_status=code,
                              exception_type=_diag_name(type(exc).__name__),
                              elapsed_ms=round((time.monotonic() - started) * 1000, 1))
                    raise
                if rid:
                    _diag("https_write_complete", rid, http_status=code,
                          elapsed_ms=round((time.monotonic() - started) * 1000, 1))
            def _diagnostic_reply(self, code, value):
                rid = getattr(self, "_diagnostic_id", None) or getattr(self, "_diagnostic_failed_id", None)
                if not rid or not _diag_enabled():
                    return
                if code != 200:
                    _diag("https_rejected", rid, http_status=code,
                          cause="request_schema_or_options" if code == 400 else "worker_or_bridge_failure")
                    return
                choices = value.get("choices", []) if isinstance(value, dict) else []
                if not choices:
                    return
                first = choices[0]
                info = _diag_response(first.get("message"), first.get("finish_reason"))
                _diag("https_response", rid, **info)
                with diagnostic_lock:
                    for call in info["tool_calls"]:
                        cid = call["call_id_sha256"]
                        if cid is not None and cid not in diagnostic_calls:
                            if len(diagnostic_calls) >= 1024:
                                del diagnostic_calls[next(iter(diagnostic_calls))]
                            diagnostic_calls[cid] = {"request": rid, "received": False, "time": time.monotonic()}

            def do_GET(self): self.route("GET")
            def do_POST(self): self.route("POST")
            def do_PATCH(self): self.route("PATCH")
            def do_DELETE(self): self.route("DELETE")
            def route(self, method):
                self._reply_started = False
                self._diagnostic_id = None
                self._diagnostic_failed_id = None
                host = self.headers.get("Host", "")
                valid_hosts = ("127.0.0.1:%d" % self.server.server_port,
                               "localhost:%d" % self.server.server_port)
                if lan_host:
                    valid_hosts = ("%s:%d" % (lan_host, self.server.server_port),)
                if host not in valid_hosts:
                    return self.reply(403, {"error": "Ungueltiger Host"})
                origin = self.headers.get("Origin")
                valid_origins = ("http://127.0.0.1:%d" % self.server.server_port,
                                 "http://localhost:%d" % self.server.server_port)
                if lan_host:
                    valid_origins = ("https://%s:%d" % (lan_host, self.server.server_port),)
                if origin and origin not in valid_origins:
                    return self.reply(403, {"error": "Ungueltiger Origin"})
                api_path = urllib.parse.urlsplit(self.path).path.startswith("/v1/")
                if api_path:
                    # API endpoints are LAN/HTTPS only; never expose on loopback HTTP.
                    if not lan_host:
                        return self.reply(404, {"error": "API nicht verfuegbar"})
                    if api_key is None or not api_key.enabled():
                        return self.reply(503, {"error": "Externe API deaktiviert"})
                    auth = self.headers.get("Authorization", "")
                    if not (auth.startswith("Bearer ") and api_key.verify(auth[7:])):
                        return self.reply(401, {"error": "Ungueltiger API-Schluessel"})
                elif lan_password is not None or lan_credentials is not None:
                    auth = self.headers.get("Authorization", "")
                    authorized = False
                    if auth.startswith("Basic "):
                        try:
                            decoded = base64.b64decode(auth[6:], validate=True).decode("utf-8")
                            username, separator, password = decoded.partition(":")
                            if separator:
                                if lan_credentials is not None:
                                    authorized = lan_credentials.verify(username, password)
                                elif lan_password is not None:
                                    authorized = hmac.compare_digest(username, "mediahub") and hmac.compare_digest(password, lan_password)
                        except (ValueError, UnicodeError):
                            authorized = False
                    if not authorized:
                        self.send_response(401)
                        self.send_header("WWW-Authenticate", 'Basic realm="MediaHub Interaktions-KI", charset="UTF-8"')
                        self.send_header("Cache-Control", "no-store")
                        self.send_header("Content-Length", "0")
                        self.end_headers()
                        return
                if method != "GET" and self.headers.get("Content-Type", "").split(";")[0] != "application/json":
                    return self.reply(415, {"error": "JSON erforderlich"})
                if self.path == "/" and method == "GET":
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Security-Policy", "default-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; object-src 'none'; frame-ancestors 'none'")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Content-Length", str(len(bridge.page)))
                    self.end_headers()
                    return self.wfile.write(bridge.page)
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if length < 0 or length > MAX_BODY:
                        return self.reply(413, {"error": "Nachricht zu gross"})
                    body = json.loads(self.rfile.read(length)) if length else {}
                    if not isinstance(body, dict):
                        return self.reply(400, {"error": "JSON-Objekt erforderlich"})
                    return self.dispatch(method, urllib.parse.urlsplit(self.path).path, body)
                except (ValueError, KeyError, sqlite3.Error) as e:
                    return self.reply(400, {"error": str(e)})
                except (urllib.error.URLError, TimeoutError, OSError) as e:
                    if self._reply_started:
                        raise
                    timed_out = isinstance(e, TimeoutError) or (
                        isinstance(e, urllib.error.URLError) and isinstance(e.reason, TimeoutError))
                    _diag("node_transport_error", getattr(self, "_diagnostic_id", None),
                          exception_type=_diag_name(type(e).__name__), timeout=timed_out)
                    return self.reply(504 if timed_out else 502, {"error": {
                        "message": "Compute-Node-Transport fehlgeschlagen",
                        "type": "node_timeout" if timed_out else "backend_transport_error",
                        "code": "MEDIAHUB_NODE_TIMEOUT" if timed_out else "MEDIAHUB_NODE_TRANSPORT_ERROR"}})
            def dispatch(self, method, path, body):
                if not (_diag_enabled() and method == "POST" and path == "/v1/chat/completions"):
                    return self._dispatch(method, path, body)
                self._diagnostic_failed_id = None
                self._diagnostic_id = uuid.uuid4().hex
                tools = body.get("tools", [])
                tools = tools if isinstance(tools, list) else []
                names = []
                for tool in tools[:128]:
                    fn = tool.get("function") if isinstance(tool, dict) else None
                    names.append(_diag_name(fn.get("name")) if isinstance(fn, dict) else "redacted")
                _diag("https_request", self._diagnostic_id, tool_count=len(tools), tool_names=names,
                      tool_choice=_diag_choice(body.get("tool_choice", "auto" if tools else "none")))
                messages = body.get("messages", [])
                messages = messages if isinstance(messages, list) else []
                with diagnostic_lock:
                    now = time.monotonic()
                    for key in list(diagnostic_calls):
                        if now - diagnostic_calls[key]["time"] > 1800:
                            del diagnostic_calls[key]
                    for message in messages[:160]:
                        if not isinstance(message, dict) or message.get("role") != "tool":
                            continue
                        cid = _diag_id(message.get("tool_call_id"))
                        known = diagnostic_calls.get(cid)
                        _diag("tool_result_history_unproven" if not known else
                              ("tool_result_history_repeated" if known["received"] else "tool_result_received"),
                              self._diagnostic_id, call_id_sha256=cid,
                              origin_request_id=known["request"] if known else None,
                              association="observed_call" if known else "unproven_history",
                              execution_proven=False)
                        if known:
                            known["received"] = True
                try:
                    return self._dispatch(method, path, body)
                except Exception as exc:
                    self._diagnostic_failed_id = self._diagnostic_id
                    _diag("bridge_error", self._diagnostic_id,
                          cause="transport" if isinstance(exc, (OSError, urllib.error.URLError)) else "request_or_bridge_error")
                    raise
                finally:
                    self._diagnostic_id = None

            def _dispatch(self, method, path, body):
                parts = [urllib.parse.unquote(x) for x in path.strip("/").split("/")]
                def network_allowed():
                    return bool(lan_host and (lan_password is not None or lan_credentials is not None)
                                and self.headers.get_all('Origin') == ['https://' + self.headers['Host']]
                                and self.headers.get('Sec-Fetch-Site') != 'cross-site')
                if path == '/api/jarvis/network':
                    if method != 'POST' or not network_allowed():
                        return self.reply(403, {'error':'authenticated_lan_origin_required'})
                    if body.get('action') not in ('profile', 'save', 'synthesize'):
                        return self.reply(400, {'error':'invalid_network_voice_action'})
                    return self.reply(200, bridge.network_voice(body))
                if path == '/api/jarvis/chat':
                    host=self.headers.get_all('Host') or []
                    origin=self.headers.get_all('Origin') or []
                    if (method!='POST' or lan_host or self.client_address[0] not in ('127.0.0.1','::1')
                            or len(host)!=1 or origin!=['http://'+host[0]]
                            or self.headers.get('Sec-Fetch-Site')=='cross-site'):
                        return self.reply(403,{'error':'local_origin_required'})
                    code,result=bridge.voice_control(body)
                    return self.reply(code,result)
                if path == '/jarvis-hud':
                    if (method != 'GET' or lan_host or self.client_address[0] not in ('127.0.0.1','::1')
                            or self.headers.get('Sec-Fetch-Site')=='cross-site' or bridge.jarvis_page is None):
                        return self.reply(404, {'error':'local_only'})
                    self.send_response(200)
                    self.send_header('Content-Type','text/html; charset=utf-8')
                    self.send_header('Content-Security-Policy',"default-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; object-src 'none'; frame-ancestors 'none'")
                    self.send_header('Cache-Control','no-store')
                    self.send_header('Content-Length',str(len(bridge.jarvis_page)))
                    self.end_headers()
                    return self.wfile.write(bridge.jarvis_page)
                if path in ("/api/jarvis/live", "/jarvis-settings"):
                    if (method != "GET" or lan_host or self.client_address[0] not in ('127.0.0.1','::1')
                            or self.headers.get('Sec-Fetch-Site')=='cross-site'):
                        return self.reply(404, {"error":"local_only"})
                    visual=jarvis_visual(bridge.node_url)
                    if visual is None:
                        return self.reply(503, {"error":"voice_plugin_unavailable"})
                    if path=="/api/jarvis/live":
                        return self.reply(200,visual)
                    self.send_response(303)
                    self.send_header('Location',jarvis_local_url(bridge.node_url))
                    self.send_header('Cache-Control','no-store')
                    self.send_header('Referrer-Policy','no-referrer')
                    self.send_header('Content-Length','0')
                    self.end_headers()
                    return
                if path == "/v1/models" and method == "GET":
                    return self.reply(200, {"object": "list", "data": [{
                        "id": "mediahub-interaktions-ki", "object": "model", "created": 0,
                        "owned_by": "mediahub"}]})
                if path == "/v1/chat/completions" and method == "POST":
                    messages = body.get("messages")
                    if not isinstance(messages, list) or not messages or len(messages) > 160:
                        return self.reply(400, {"error": {"message": "messages muss 1 bis 160 Eintraege enthalten", "type": "invalid_request_error"}})
                    if body.get("model") != "mediahub-interaktions-ki":
                        return self.reply(400, {"error": {"message": "Unbekanntes Modell", "type": "invalid_request_error"}})
                    if body.get("stream", False) is not False:
                        return self.reply(400, {"error": {"message": "Streaming noch nicht unterstuetzt", "type": "invalid_request_error"}})
                    try:
                        mode, tools, definitions, choice, forced = tool_protocol.options(body)
                        clean = tool_protocol.messages(messages)
                    except ValueError as exc:
                        return self.reply(400, {"error": {"message": str(exc), "type": "invalid_request_error"}})
                    if mode == "json_compat":
                        # Explicit legacy protocol only; never retry native failures here.
                        converted = []
                        pending = {}
                        for item in clean:
                            if item.get("tool_calls"):
                                for call in item["tool_calls"]:
                                    fn = call["function"]
                                    pending[call["id"]] = fn["name"]
                                    converted.append({"role": "assistant", "content":
                                        "Tool-Aufruf: " + fn["name"] + " " + fn["arguments"]})
                            elif item["role"] == "tool":
                                converted.append({"role": "user", "content": "Ergebnis des Tools "
                                    + pending.pop(item["tool_call_id"]) + ": " + item["content"]})
                            else:
                                converted.append(item)
                        clean = converted
                    using_tools = bool(definitions) and choice != "none"
                    if using_tools and mode == "json_compat":
                        catalog = [{"name": name, "description": fn.get("description", ""),
                                    "parameters": fn.get("parameters", {"type": "object"})}
                                   for name, fn in definitions.items()]
                        instructions = (
                            "Du bist ein Assistent mit optionalen Werkzeugen. Entscheide anhand der "
                            "Benutzerfrage, ob ein Werkzeug wirklich gebraucht wird. Antworte mit GENAU "
                            "einem JSON-Objekt, ohne Markdown. Fuer einen Werkzeugaufruf: "
                            '{"action":"tool","name":"EXAKTER_NAME","arguments":{...}}. '
                            'Fuer eine direkte Antwort: {"action":"answer","content":"Antworttext"}. '
                            "Erfinde keine Werkzeuge oder Argumente. Fuehre niemals selbst Aktionen aus. "
                            "Werkzeugliste: " + json.dumps(catalog, ensure_ascii=False)
                        )
                        if forced:
                            instructions += " Du MUSST das Werkzeug " + json.dumps(forced) + " waehlen."
                        elif choice == "required":
                            instructions += " Du MUSST eines der angebotenen Werkzeuge waehlen."
                        if clean[0]["role"] == "system":
                            clean[0]["content"] = instructions + "\n\n" + clean[0]["content"]
                        else:
                            clean.insert(0, {"role": "system", "content": instructions})
                    if len(clean) > 160:
                        return self.reply(400, {"error": {"message": "Zu viele Nachrichten nach JSON-Kompatibilitaetsumwandlung", "type": "invalid_request_error"}})
                    payload = {"messages": clean, "tool_calling_mode": mode}
                    if mode == "native":
                        payload.update(tools=tools, tool_choice=choice, parallel_tool_calls=body.get("parallel_tool_calls", True))
                    if "mediahub_tool_subset" in body:
                        payload["mediahub_tool_subset"] = body["mediahub_tool_subset"]
                    for field in ("max_tokens", "temperature"):
                        if field in body:
                            payload[field] = body[field]
                    if _diag_enabled() and getattr(self, "_diagnostic_id", None):
                        payload["_mediahub_diag_request"] = self._diagnostic_id
                    created = bridge.node("/jobs", "POST", {"job_type": "chat", "payload": payload, "execution": {}})
                    job_id = created.get("id") or created.get("job_id")
                    if not job_id:
                        return self.reply(502, {"error": {"message": "Compute Node lieferte keine Job-ID", "type": "server_error"}})
                    finished = bridge.node("/jobs/" + urllib.parse.quote(str(job_id), safe="") + "/execute", "POST", {})
                    if _diag_enabled():
                        status = finished.get("status")
                        _diag("node_job_result", getattr(self, "_diagnostic_id", None),
                              job_status=status if status in ("completed", "failed", "queued", "running", "cancelled") else "unknown")
                    if finished.get("status") != "completed":
                        if finished.get("error") == "ModelTimeoutError: MEDIAHUB_MODEL_TIMEOUT":
                            return self.reply(504, {"error": {"message": "Zeitlimit des KI-Modelltransports erreicht", "type": "model_timeout", "code": "MEDIAHUB_MODEL_TIMEOUT"}})
                        if finished.get("error") == "InferenceBusyError: MEDIAHUB_CPU_OUTCOME_UNKNOWN":
                            return self.reply(503, {"error": {"message": "Ende der vorherigen CPU-Inferenz noch nicht bestaetigt", "type": "server_busy", "code": "MEDIAHUB_CPU_OUTCOME_UNKNOWN"}})
                        if finished.get("error") == "InferenceBusyError: MEDIAHUB_CPU_BUSY":
                            return self.reply(503, {"error": {"message": "CPU-Inferenz voruebergehend belegt", "type": "server_busy", "code": "MEDIAHUB_CPU_BUSY"}})
                        return self.reply(502, {"error": {"message": "KI-Auftrag fehlgeschlagen", "type": "server_error"}})
                    result = finished.get("result") or {}
                    if result.get("worker_id") != "mediahub.interaktions_ki.worker":
                        return self.reply(502, {"error": {"message": "Falscher KI-Worker", "type": "server_error"}})
                    output = result.get("output") or {}
                    if mode == "native":
                        try:
                            finish_reason = output.get("finish_reason")
                            message = tool_protocol.response(output.get("message"), finish_reason,
                                                             definitions, choice, forced)
                        except ValueError as exc:
                            return self.reply(502, {"error": {"message": str(exc), "type": "server_error"}})
                    else:
                        answer = output.get("text")
                        if not isinstance(answer, str) or not answer.strip():
                            return self.reply(502, {"error": {"message": "Keine KI-Antwort", "type": "server_error"}})
                        message = {"role": "assistant", "content": answer}
                        finish_reason = output.get("finish_reason", "stop")
                        if using_tools:
                            import re
                            candidate = answer.strip()
                            if candidate.startswith("```"):
                                candidate = re.sub(r"^```(?:json)?\s*|\s*```$", "", candidate).strip()
                            try:
                                decision = tool_protocol.loads(candidate)
                            except (ValueError, TypeError):
                                decision = None
                            if isinstance(decision, dict) and decision.get("action") == "tool":
                                name = decision.get("name")
                                args = decision.get("arguments")
                                if not isinstance(name, str) or name not in definitions or not isinstance(args, dict) or (forced and name != forced):
                                    return self.reply(502, {"error": {"message": "KI lieferte ungueltigen Tool-Aufruf", "type": "server_error"}})
                                try:
                                    if finish_reason != "stop":
                                        raise ValueError("Unvollstaendige JSON-Werkzeugentscheidung")
                                    tool_protocol.validate(args, definitions[name].get("parameters", {"type": "object"}))
                                except ValueError as exc:
                                    return self.reply(502, {"error": {"message": str(exc), "type": "server_error"}})
                                message = {"role": "assistant", "content": None, "tool_calls": [{
                                    "id": "call_" + uuid.uuid4().hex, "type": "function",
                                    "function": {"name": name, "arguments": json.dumps(args, ensure_ascii=False)}
                                }]}
                                finish_reason = "tool_calls"
                            elif (forced or choice == "required"):
                                return self.reply(502, {"error": {"message": "KI hat keinen gueltigen verpflichtenden Tool-Aufruf erzeugt", "type": "server_error"}})
                            elif isinstance(decision, dict) and decision.get("action") == "answer" and isinstance(decision.get("content"), str):
                                message["content"] = decision["content"]
                            elif forced or choice == "required":
                                return self.reply(502, {"error": {"message": "KI hat keinen gueltigen verpflichtenden Tool-Aufruf erzeugt", "type": "server_error"}})
                            # For auto, a plain text answer is a valid direct response.
                    import time
                    return self.reply(200, {"id": "chatcmpl-" + uuid.uuid4().hex,
                        "object": "chat.completion", "created": int(time.time()),
                        "model": "mediahub-interaktions-ki",
                        "choices": [{"index": 0, "message": message, "finish_reason": finish_reason}],
                        "usage": output.get("usage") if isinstance(output.get("usage"), dict) else {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}})
                if path == "/api/external-api" and lan_host and api_key is not None:
                    if method == "GET":
                        return self.reply(200, {"model": "mediahub-interaktions-ki",
                            "base_url": "https://%s:%d/v1" % (lan_host, self.server.server_port),
                            "enabled": api_key.enabled()})
                    if method == "POST" and body.get("action") == "reveal":
                        return self.reply(200, {"api_key": api_key.get()})
                    if method == "POST" and body.get("action") == "rotate":
                        return self.reply(200, {"api_key": api_key.rotate(),
                            "message": "Alter API-Schluessel sofort ungueltig"})
                    if method == "POST" and body.get("action") == "enable" and type(body.get("enabled")) is bool:
                        return self.reply(200, {"enabled": api_key.set_enabled(body["enabled"])})
                    return self.reply(400, {"error": "Ungueltige Verwaltungsaktion"})
                if path == "/api/speech/transcribe" and method == "POST":
                    # Audio is accepted only through the authenticated same-origin chat bridge.
                    mode = body.get("mode", "gpu")
                    if mode not in ("cpu", "gpu"):
                        return self.reply(400, {"error": "Unbekannter Speech-Modus"})
                    model = body.get("model", "small" if mode == "cpu" else "medium")
                    hotwords = body.get("hotwords", "Jarvis, MediaHub, ioBroker, Python")
                    if not isinstance(hotwords, str) or len(hotwords) > 500:
                        return self.reply(400, {"error": "Ungueltige Wortvorgaben"})
                    reuse = body.get("reuse_model", True)
                    vad = body.get("vad_filter", True)
                    if not isinstance(reuse, bool) or not isinstance(vad, bool):
                        return self.reply(400, {"error": "Ungueltige Speech-Optionen"})
                    if not isinstance(model, str) or model not in ("tiny", "base", "small", "medium", "large-v3", "turbo", "large-v3-turbo"):
                        return self.reply(400, {"error": "Unbekanntes Sprachmodell"})
                    encoded = body.get("audio_base64")
                    if not isinstance(encoded, str) or len(encoded) > 950000:
                        return self.reply(413, {"error": "Audioaufnahme zu gross (maximal 20 Sekunden)"})
                    try:
                        audio = base64.b64decode(encoded, validate=True)
                    except (ValueError, base64.binascii.Error):
                        return self.reply(400, {"error": "Ungueltige Audiodaten"})
                    if not (44 <= len(audio) <= 700000 and audio[:4] == b"RIFF" and audio[8:12] == b"WAVE"):
                        return self.reply(400, {"error": "Nur kurze WAV-Aufnahmen werden akzeptiert"})
                    # WAV-PCM-Pruefung ohne das optionale Python-Modul wave.
                    # RIFF-Chunks koennen Zusatzfelder vor dem PCM-Datenblock enthalten.
                    offset = 12
                    fmt = None
                    data_size = None
                    while offset + 8 <= len(audio):
                        chunk_id = audio[offset:offset + 4]
                        chunk_size = int.from_bytes(audio[offset + 4:offset + 8], "little")
                        start = offset + 8
                        end = start + chunk_size
                        if end > len(audio):
                            return self.reply(400, {"error": "Beschaedigte WAV-Aufnahme"})
                        if chunk_id == b"fmt ":
                            if chunk_size < 16:
                                return self.reply(400, {"error": "Beschaedigte WAV-Formatdaten"})
                            fmt = audio[start:start + 16]
                        elif chunk_id == b"data":
                            data_size = chunk_size
                        offset = end + (chunk_size & 1)
                    if fmt is None or data_size is None:
                        return self.reply(400, {"error": "WAV-Format oder Audiodaten fehlen"})
                    audio_format = int.from_bytes(fmt[0:2], "little")
                    channels = int.from_bytes(fmt[2:4], "little")
                    sample_rate = int.from_bytes(fmt[4:8], "little")
                    byte_rate = int.from_bytes(fmt[8:12], "little")
                    block_align = int.from_bytes(fmt[12:14], "little")
                    bits_per_sample = int.from_bytes(fmt[14:16], "little")
                    if (audio_format != 1 or channels != 1 or sample_rate != 16000 or
                            bits_per_sample != 16 or block_align != 2 or byte_rate != 32000 or
                            data_size == 0 or data_size > 640000 or data_size % 2):
                        return self.reply(400, {"error": "Erwartet: PCM-WAV, 16 kHz, Mono, 16 Bit, maximal 20 Sekunden"})
                    if body.get('network_profile') is True:
                        if not network_allowed():
                            return self.reply(403, {'error':'authenticated_lan_origin_required'})
                        result = bridge.network_voice({'action':'transcribe','audio_wav_b64':encoded,
                            'reuse_model':reuse,'vad_filter':vad,'hotwords':hotwords.strip()})
                        return self.reply(200, result)
                    audio_path = None
                    try:
                        with tempfile.NamedTemporaryFile(prefix="mediahub_mic_", suffix=".wav", delete=False) as tmp:
                            audio_path = tmp.name
                            tmp.write(audio)
                        created = bridge.node("/jobs", "POST", {
                            "job_type": "speech_to_text",
                            "payload": {"input": audio_path, "options": {
                                "language": "de", "model": model,
                                "compute_type": "int8" if mode == "cpu" else "float16",
                                "reuse_model": reuse, "vad_filter": vad,
                                "hotwords": hotwords.strip() or None}},
                            "execution": {"mode": mode}})
                        job_id = created.get("id") or created.get("job_id")
                        if not job_id:
                            return self.reply(502, {"error": "Speech-Job ohne ID"})
                        finished = bridge.node("/jobs/" + urllib.parse.quote(str(job_id), safe="") + "/execute", "POST", {})
                        if finished.get("status") != "completed":
                            return self.reply(502, {"error": "Spracherkennung fehlgeschlagen: " + str(finished.get("error"))[:250]})
                        result = finished.get("result") or {}
                        if result.get("worker_id") != "mediahub.speech_to_text.worker":
                            return self.reply(502, {"error": "Unerwarteter Speech-Worker"})
                        output = result.get("output") or {}
                        transcription = output.get("transcription") or {}
                        recognized = transcription.get("text")
                        if not isinstance(recognized, str):
                            return self.reply(502, {"error": "Speech-Worker lieferte keinen Text"})
                        return self.reply(200, {"text": recognized.strip(), "language": transcription.get("language")})
                    finally:
                        if audio_path is not None:
                            try:
                                os.unlink(audio_path)
                            except OSError:
                                pass
                if path == "/api/status" and method == "GET":
                    try:
                        health = bridge.node("/health")
                        return self.reply(200, {"llama_server_reachable": health.get("status") == "ok",
                            "node_status": health.get("status")})
                    except Exception:
                        return self.reply(200, {"llama_server_reachable": False})
                if parts == ["api", "chats"]:
                    if method == "GET":
                        with bridge.lock:
                            rows = bridge.db.execute("SELECT id,title FROM chats ORDER BY rowid DESC").fetchall()
                        return self.reply(200, {"chats": [{"id": a, "title": b} for a,b in rows]})
                    if method == "POST":
                        cid = uuid.uuid4().hex
                        title = str(body.get("title", "Neuer Chat"))[:100]
                        with bridge.lock:
                            bridge.db.execute("INSERT INTO chats VALUES(?,?)", (cid,title))
                            bridge.db.commit()
                        return self.reply(201, {"id":cid,"title":title})
                if len(parts) >= 3 and parts[:2] == ["api", "chats"]:
                    cid = parts[2]
                    with bridge.lock:
                        exists = bridge.db.execute("SELECT 1 FROM chats WHERE id=?", (cid,)).fetchone()
                    if not exists:
                        return self.reply(404, {"error":"Chat nicht gefunden"})
                    if len(parts) == 3:
                        if method == "PATCH":
                            title = str(body.get("title","")).strip()[:100]
                            if not title: return self.reply(400, {"error":"Titel fehlt"})
                            with bridge.lock:
                                bridge.db.execute("UPDATE chats SET title=? WHERE id=?", (title,cid))
                                bridge.db.commit()
                            return self.reply(200, {"id":cid,"title":title})
                        if method == "DELETE":
                            with bridge.voice_lock, bridge.lock:
                                s=bridge.voice_session
                                if s and not s['finished'] and s['chat_id']==cid:
                                    return self.reply(409,{'error':'Sprachbetrieb dieses Chats zuerst stoppen.'})
                                bridge.db.execute("DELETE FROM messages WHERE chat_id=?", (cid,))
                                bridge.db.execute("DELETE FROM chats WHERE id=?", (cid,))
                                bridge.db.commit()
                            return self.reply(200, {"deleted":True})
                    if len(parts) == 4 and parts[3] == "attachments":
                        if method == "GET": return self.reply(200, {"attachments":[]})
                        return self.reply(501, {"error":"Dateianhaenge in dieser Stufe noch nicht angebunden"})
                    if len(parts) == 4 and parts[3] == "messages":
                        if method == "GET":
                            with bridge.lock:
                                rows = bridge.db.execute(
                                    "SELECT id,role,content FROM messages WHERE chat_id=? ORDER BY rowid", (cid,)).fetchall()
                            return self.reply(200, {"messages":[{"id":a,"role":b,"content":c,"attachments":[]} for a,b,c in rows]})
                        if method == "POST":
                            if body.get('network_profile') is True and not network_allowed():
                                return self.reply(403, {'error':'authenticated_lan_origin_required'})
                            content = str(body.get("content","")).strip()
                            if not content or len(content)>50000:
                                return self.reply(400, {"error":"Nachricht fehlt oder ist zu lang"})
                            if body.get("attachment_ids"):
                                return self.reply(501, {"error":"Dateianhaenge noch nicht unterstuetzt"})
                            with bridge.lock:
                                history = bridge.db.execute(
                                    "SELECT role,content FROM messages WHERE chat_id=? ORDER BY rowid DESC LIMIT 39", (cid,)).fetchall()
                                bridge.db.execute("INSERT INTO messages VALUES(?,?,?,?)",
                                    (uuid.uuid4().hex,cid,"user",content))
                                bridge.db.commit()
                            generated = False
                            answer = None
                            if body.get("generate", True):
                                messages = [{"role":r,"content":c} for r,c in reversed(history)]
                                messages.append({"role":"user","content":content})
                                if body.get('network_profile') is True:
                                    answer = bridge.network_voice({'action':'chat','messages':messages}).get('text')
                                else:
                                    created = bridge.node("/jobs","POST",{
                                        "job_type":"chat","payload":{"messages":messages},"execution":{}})
                                    job_id = created.get("id") or created.get("job_id")
                                    if not job_id: raise ValueError("Compute Node lieferte keine Job-ID")
                                    finished = bridge.node("/jobs/"+urllib.parse.quote(str(job_id),safe="")+"/execute","POST",{})
                                    if finished.get("status") != "completed":
                                        raise ValueError("KI-Auftrag fehlgeschlagen: "+str(finished.get("error")))
                                    result = finished.get("result") or {}
                                    output = result.get("output") or {}
                                    if result.get("worker_id") != "mediahub.interaktions_ki.worker":
                                        raise ValueError("Falscher Worker: "+str(result.get("worker_id")))
                                    answer = output.get("text")
                                if not isinstance(answer,str) or not answer.strip():
                                    raise ValueError("Keine KI-Antwort erhalten")
                                with bridge.lock:
                                    bridge.db.execute("INSERT INTO messages VALUES(?,?,?,?)",
                                        (uuid.uuid4().hex,cid,"assistant",answer))
                                    bridge.db.commit()
                                generated = True
                            response = {"generated":generated}
                            if body.get('network_profile') is True:
                                response['answer'] = answer
                            return self.reply(200, response)
                return self.reply(404, {"error":"API-Endpunkt nicht vorhanden"})
        return Handler

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--web",required=True)
    p.add_argument("--node-url",default="http://127.0.0.1:8766")
    p.add_argument("--port",type=int,default=8768)
    p.add_argument("--db",default=str(Path.home()/".mediahub"/"interaktions_ki_chats.sqlite3"))
    args=p.parse_args()
    parsed=urllib.parse.urlsplit(args.node_url)
    if parsed.scheme != "http" or parsed.hostname not in ("127.0.0.1","localhost") or parsed.username or parsed.password or parsed.query or parsed.fragment or parsed.path:
        p.error("--node-url muss eine lokale HTTP-Adresse ohne Pfad sein")
    token=os.environ.get("MEDIAHUB_NODE_API_TOKEN","")
    if not token: p.error("MEDIAHUB_NODE_API_TOKEN fehlt; Token niemals in Webseite oder Skript speichern")
    Path(args.db).parent.mkdir(parents=True,exist_ok=True)
    bridge=Bridge(args.web,args.db,args.node_url,token)
    server=ThreadingHTTPServer(("127.0.0.1",args.port),bridge.handler())
    print("Lokale Weboberflaeche: http://127.0.0.1:%d/" % args.port,flush=True)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally:
        server.server_close()
        try: bridge.close_voice()
        except Exception: logging.warning('Local voice shutdown not confirmed')

if __name__=="__main__": main()
