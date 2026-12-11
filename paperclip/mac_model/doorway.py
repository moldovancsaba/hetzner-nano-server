#!/usr/bin/env python3
"""The one doorway from the Paperclip server to this Mac's local model.

Paperclip's research calls run here, not on the Chatbot API (owner rule 2026-11-28: that API answers chats only).
The Mac opens an SSH tunnel to the Paperclip server (ai.narimato.mac-model-tunnel.plist), so the server reaches this
loopback port and nothing else on the Mac. The doorway accepts one kind of request, a non-streaming chat on the one
model, with a bearer token and one at a time. It waits its turn in the Mac's single model line, OpenClaw's
.worker.lock, which OpenClaw's rules require of every model user. It logs no request or reply text.

Errors carry {"error":{"code":...}}. mac_busy and mac_unavailable mean "wait and retry"; the factory keeps the task
waiting on them. See README.md in this directory.
"""
import datetime
import hmac
import json
import os
import select
import signal
import socket
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HOST, PORT = '127.0.0.1', 11436
OLLAMA = 'http://127.0.0.1:11434'
MODEL = 'qwen2.5:7b'
NUM_CTX = 32768              # what the other users of this Mac's model ask for; another value reloads the model
KEEP_ALIVE = '2h'            # as OpenClaw asks
MAX_BODY_BYTES = 128 * 1024
MAX_TEXT_CHARS = 60000       # well inside the context, so the start of a prompt is never silently dropped
MAX_FORMAT_CHARS = 20000
MAX_REPLY_TOKENS = 1024
LINE_WAIT_SECONDS = 270      # a typical OpenClaw job holds the line for about 230 seconds
GENERATE_SECONDS = 150       # with the wait, inside the factory's 440-second limit per call
LINE_POLL_SECONDS = 2
STALE_LOCK_SECONDS = 3600    # these two limits are the ones in OpenClaw's worker.acquire()
UNNAMED_LOCK_SECONDS = 60
LOCK_PATH = '/Users/Shared/Projects/OpenClaw/.openclaw/workspace/.worker.lock'
TOKEN_PATH = '~/.config/narimato/mac-model-doorway.token'


def process_alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


class Line:
    """The Mac's single model line, with the semantics of OpenClaw's worker.acquire() and release()."""

    def __init__(self, path, pid=None, clock=time.time, alive=process_alive):
        self.path = str(path)
        self.pid = pid or os.getpid()
        self.clock = clock
        self.alive = alive

    def holder(self):
        try:
            text = Path(self.path).read_text().strip()
        except OSError:
            return None
        return int(text) if text.isdigit() else None

    def _blocked(self):
        """True while somebody rightfully holds the lock file; None when there is no file."""
        try:
            age = self.clock() - os.path.getmtime(self.path)
        except OSError:
            return None
        holder = self.holder()
        if holder is not None:
            return self.alive(holder) and age < STALE_LOCK_SECONDS
        return age < UNNAMED_LOCK_SECONDS

    def state(self):
        return 'busy' if self._blocked() else 'free'

    def take(self):
        for _ in range(2):
            try:
                descriptor = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
            except FileExistsError:
                blocked = self._blocked()
                if blocked:
                    return False
                if blocked is not None:      # stale: remove it and try the exclusive create once more
                    try:
                        os.remove(self.path)
                    except FileNotFoundError:
                        pass
                continue
            with os.fdopen(descriptor, 'w') as handle:
                handle.write(str(self.pid))
            return True
        return False

    def release(self):
        if self.holder() == self.pid:
            try:
                os.remove(self.path)
            except FileNotFoundError:
                pass


class Refused(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def upstream_request(raw):
    """Rebuild the request from the allowed parts only; nothing unknown reaches the model server."""
    def refuse(message):
        raise Refused(400, 'invalid_request', message)
    try:
        body = json.loads(raw)
    except ValueError:
        refuse('The body is not JSON')
    if not isinstance(body, dict) or set(body) - {'model', 'messages', 'stream', 'format', 'options'}:
        refuse('Unsupported fields')
    if body.get('model') != MODEL:
        refuse('Unsupported model')
    if body.get('stream') is not False:
        refuse('Only non-streaming requests are supported')
    messages = body.get('messages')
    if not isinstance(messages, list) or not 1 <= len(messages) <= 16:
        refuse('One to sixteen messages are required')
    for message in messages:
        if (not isinstance(message, dict) or set(message) != {'role', 'content'}
                or message['role'] not in ('system', 'user', 'assistant') or not isinstance(message['content'], str)):
            refuse('Each message needs only a role and text content')
    if sum(len(message['content']) for message in messages) > MAX_TEXT_CHARS:
        raise Refused(413, 'too_large', 'The text is longer than this doorway accepts')
    options = body.get('options', {})
    if not isinstance(options, dict) or set(options) - {'temperature', 'num_predict'}:
        refuse('Unsupported options')
    temperature = options.get('temperature', 0)
    reply_tokens = options.get('num_predict', MAX_REPLY_TOKENS)
    if isinstance(temperature, bool) or not isinstance(temperature, (int, float)) or not 0 <= temperature <= 1:
        refuse('Temperature must be between 0 and 1')
    if isinstance(reply_tokens, bool) or not isinstance(reply_tokens, int) or not 1 <= reply_tokens <= MAX_REPLY_TOKENS:
        refuse('Reply length is outside the allowed range')
    request = {'model': MODEL, 'messages': messages, 'stream': False, 'keep_alive': KEEP_ALIVE,
               'options': {'num_ctx': NUM_CTX, 'num_predict': reply_tokens, 'temperature': temperature}}
    form = body.get('format')
    if form is not None:
        if not (form == 'json' or isinstance(form, dict)) or len(json.dumps(form)) > MAX_FORMAT_CHARS:
            refuse('Unsupported reply format')
        request['format'] = form
    return request


class Doorway:
    def __init__(self, token, line, ollama=OLLAMA, line_wait=LINE_WAIT_SECONDS, generate=GENERATE_SECONDS,
                 poll=LINE_POLL_SECONDS, log=None):
        if len(token) < 32:
            raise ValueError('The doorway token must have at least 32 characters')
        self.token, self.line, self.ollama = token, line, ollama
        self.line_wait, self.generate, self.poll = line_wait, generate, poll
        self.one_at_a_time = threading.Lock()
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self.log = log or (lambda row: print(json.dumps(row), flush=True))

    def allowed(self, header):
        return hmac.compare_digest((header or '').encode(), ('Bearer ' + self.token).encode())

    def native(self, path, body=None, timeout=5):
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(self.ollama + path, data=data, headers={'Content-Type': 'application/json'})
        with self.opener.open(request, timeout=timeout) as response:
            return json.load(response)

    def health(self):
        try:
            names = [model.get('name') for model in self.native('/api/tags').get('models', [])]
        except (OSError, ValueError):
            names = []
        return {'ok': MODEL in names, 'line': self.line.state(), 'model_installed': MODEL in names}

    def chat(self, request, caller_gone):
        """Wait for the line, run one generation, give the line back. Returns (reply, seconds waited)."""
        if not self.one_at_a_time.acquire(blocking=False):
            raise Refused(429, 'mac_busy', 'Another request is already in the doorway')
        try:
            started = time.monotonic()
            while True:
                if caller_gone():
                    raise Refused(499, 'caller_gone', 'The caller left while waiting')
                if self.line.take():
                    break
                if time.monotonic() - started >= self.line_wait:
                    raise Refused(503, 'mac_busy', 'The Mac model line stayed busy')
                time.sleep(self.poll)
            waited = time.monotonic() - started
            try:
                reply = self.native('/api/chat', request, timeout=self.generate)
            except (OSError, ValueError, urllib.error.URLError):
                raise Refused(502, 'mac_unavailable', 'The Mac model did not answer') from None
            finally:
                self.line.release()
            message = reply.get('message') if isinstance(reply, dict) else None
            if not isinstance(message, dict) or not isinstance(message.get('content'), str) or not reply.get('done'):
                raise Refused(502, 'mac_unavailable', 'The Mac model sent an incomplete answer')
            result = {key: reply.get(key) for key in ('model', 'done', 'done_reason', 'prompt_eval_count', 'eval_count')}
            result['message'] = {'role': 'assistant', 'content': message['content']}
            return result, waited
        finally:
            self.one_at_a_time.release()


def make_handler(doorway):
    class Handler(BaseHTTPRequestHandler):
        timeout = 30
        server_version = 'mac-model-doorway'
        sys_version = ''

        def log_message(self, *args):
            pass

        def reply(self, status, value, started, **extra):
            doorway.log({'at': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),
                         'method': self.command, 'path': self.path if self.path in ('/health', '/api/chat') else 'other',
                         'status': status, 'took_s': round(time.monotonic() - started, 1), **extra})
            if status == 499:
                return
            data = json.dumps(value).encode()
            try:
                self.send_response(status)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Cache-Control', 'no-store')
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            except OSError:
                pass

        def caller_gone(self):
            try:
                readable = select.select([self.connection], [], [], 0)[0]
                return bool(readable) and self.connection.recv(1, socket.MSG_PEEK) == b''
            except OSError:
                return True

        def handle_one(self, work):
            started = time.monotonic()
            try:
                if not doorway.allowed(self.headers.get('Authorization')):
                    raise Refused(401, 'unauthorized', 'Unauthorized')
                value, extra = work()
                self.reply(200, value, started, **extra)
            except Refused as refused:
                self.reply(refused.status, {'error': {'code': refused.code, 'message': refused.message}}, started,
                           code=refused.code)
            except Exception as error:   # name the kind only; request text must never reach the log
                self.reply(500, {'error': {'code': 'doorway_error', 'message': 'The doorway failed'}}, started,
                           code=type(error).__name__)

        def do_GET(self):
            def work():
                if self.path != '/health':
                    raise Refused(404, 'not_found', 'Not found')
                return doorway.health(), {}
            self.handle_one(work)

        def do_POST(self):
            def work():
                if self.path != '/api/chat':
                    raise Refused(404, 'not_found', 'Not found')
                length = self.headers.get('Content-Length', '')
                if not length.isdigit():
                    raise Refused(411, 'invalid_request', 'A content length is required')
                if int(length) > MAX_BODY_BYTES:
                    raise Refused(413, 'too_large', 'The request is too large')
                request = upstream_request(self.rfile.read(int(length)))
                result, waited = doorway.chat(request, self.caller_gone)
                return result, {'waited_s': round(waited, 1), 'prompt_tokens': result.get('prompt_eval_count'),
                                'reply_tokens': result.get('eval_count')}
            self.handle_one(work)

    return Handler


def serve(doorway, host=HOST, port=PORT):
    server = ThreadingHTTPServer((host, port), make_handler(doorway))
    server.daemon_threads = True
    return server


def read_token(path):
    path = Path(os.path.expanduser(str(path)))
    if path.stat().st_mode & 0o077:
        raise SystemExit('The token file must be readable by its owner only')
    return path.read_text().strip()


def main():
    line = Line(os.environ.get('MODEL_LINE_LOCK', LOCK_PATH))
    if not os.path.isdir(os.path.dirname(line.path)):
        raise SystemExit('The directory of the model line lock is missing; refusing to run outside the line')
    doorway = Doorway(read_token(os.environ.get('MAC_MODEL_TOKEN_FILE', TOKEN_PATH)), line)
    server = serve(doorway)

    def stop(*_):
        line.release()
        sys.exit(0)
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    print(json.dumps({'at': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),
                      'event': 'listening', 'address': '%s:%d' % (HOST, PORT)}), flush=True)
    try:
        server.serve_forever()
    finally:
        line.release()


if __name__ == '__main__':
    main()
