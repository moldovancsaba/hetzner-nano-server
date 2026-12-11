"""Tests for doorway.py: the shared model line behaves like OpenClaw's lock, only the one allowed request reaches
the model server with the shared context size, and busy, offline and departed-caller cases end the way the factory
expects. A local fake stands in for the model server; no real model is called."""
import json
import os
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import doorway as module

TOKEN = 'test-token-' + 'x' * 40
CHAT = {'model': module.MODEL, 'messages': [{'role': 'user', 'content': 'Hello'}], 'stream': False,
        'format': {'type': 'object'}, 'options': {'temperature': 0, 'num_predict': 64}}


class FakeModel(BaseHTTPRequestHandler):
    seen = []
    delay = 0

    def log_message(self, *args):
        pass

    def send(self, value):
        data = json.dumps(value).encode()
        self.send_response(200)
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.send({'models': [{'name': module.MODEL}]})

    def do_POST(self):
        FakeModel.seen.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
        time.sleep(FakeModel.delay)
        self.send({'model': module.MODEL, 'done': True, 'done_reason': 'stop', 'prompt_eval_count': 3,
                   'eval_count': 2, 'total_duration': 1, 'message': {'role': 'assistant', 'content': '{"a":1}'}})


def start(server):
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server


class LineTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.path = Path(self.directory.name) / '.worker.lock'
        self.line = module.Line(self.path, pid=111, alive=lambda pid: pid in (111, 222))

    def tearDown(self):
        self.directory.cleanup()

    def test_it_is_taken_exclusively_and_released_only_by_its_holder(self):
        self.assertTrue(self.line.take())
        self.assertEqual(self.path.read_text(), '111')
        other = module.Line(self.path, pid=222, alive=lambda pid: True)
        self.assertFalse(other.take())
        other.release()
        self.assertTrue(self.path.exists())
        self.line.release()
        self.assertFalse(self.path.exists())

    def test_a_dead_holder_is_stale_at_once_and_a_hung_one_after_an_hour(self):
        self.path.write_text('999')
        self.assertTrue(self.line.take())
        self.line.release()
        self.path.write_text('222')
        self.assertFalse(self.line.take())
        old = time.time() - module.STALE_LOCK_SECONDS - 5
        os.utime(self.path, (old, old))
        self.assertTrue(self.line.take())

    def test_a_lock_without_a_pid_yet_is_respected_for_a_minute(self):
        self.path.write_text('')
        self.assertFalse(self.line.take())
        old = time.time() - module.UNNAMED_LOCK_SECONDS - 5
        os.utime(self.path, (old, old))
        self.assertTrue(self.line.take())


class DoorwayTests(unittest.TestCase):
    def setUp(self):
        FakeModel.seen, FakeModel.delay = [], 0
        self.directory = tempfile.TemporaryDirectory()
        self.lock = Path(self.directory.name) / '.worker.lock'
        self.model = start(ThreadingHTTPServer(('127.0.0.1', 0), FakeModel))
        self.rows = []
        self.doorway = module.Doorway(TOKEN, module.Line(self.lock),
                                      ollama='http://127.0.0.1:%d' % self.model.server_port,
                                      line_wait=0.4, generate=3, poll=0.05, log=self.rows.append)
        self.server = start(module.serve(self.doorway, port=0))

    def tearDown(self):
        for server in (self.server, self.model):
            server.shutdown()
            server.server_close()
        self.directory.cleanup()

    def call(self, body=CHAT, token=TOKEN, path='/api/chat', timeout=10):
        data = None if body is None else (body if isinstance(body, bytes) else json.dumps(body).encode())
        request = urllib.request.Request('http://127.0.0.1:%d%s' % (self.server.server_port, path), data=data,
                                         headers={'Authorization': 'Bearer ' + token,
                                                  'Content-Type': 'application/json'})
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.status, json.load(response)
        except urllib.error.HTTPError as error:
            return error.code, json.load(error)

    def test_a_request_is_forwarded_with_the_shared_context_and_the_line_is_given_back(self):
        status, body = self.call()
        self.assertEqual(status, 200)
        self.assertEqual(body['message']['content'], '{"a":1}')
        self.assertNotIn('total_duration', body)
        self.assertEqual(FakeModel.seen[0]['options'], {'num_ctx': 32768, 'num_predict': 64, 'temperature': 0})
        self.assertEqual(FakeModel.seen[0]['keep_alive'], '2h')
        self.assertFalse(self.lock.exists())
        self.assertNotIn('Hello', json.dumps(self.rows))

    def test_a_wrong_token_reaches_nothing(self):
        self.assertEqual(self.call(token='y' * 50)[0], 401)
        self.assertEqual(self.call(body=None, token='', path='/health')[0], 401)
        self.assertEqual(FakeModel.seen, [])

    def test_only_the_one_kind_of_request_is_accepted(self):
        bad = [dict(CHAT, model='other'), dict(CHAT, stream=True), dict(CHAT, keep_alive=-1),
               dict(CHAT, options={'num_ctx': 100000}), dict(CHAT, options={'num_predict': 5000}),
               dict(CHAT, messages=[{'role': 'user', 'content': 'x', 'images': ['a']}]), b'not json']
        for body in bad:
            self.assertEqual(self.call(body)[0], 400)
        long = dict(CHAT, messages=[{'role': 'user', 'content': 'x' * (module.MAX_TEXT_CHARS + 1)}])
        self.assertEqual(self.call(long)[0], 413)
        self.assertEqual(self.call(path='/api/pull')[0], 404)
        self.assertEqual(self.call(body=None, path='/api/tags')[0], 404)
        self.assertEqual(FakeModel.seen, [])

    def test_a_busy_line_answers_mac_busy_and_leaves_the_other_holder_alone(self):
        self.lock.write_text(str(os.getppid()))
        status, body = self.call()
        self.assertEqual((status, body['error']['code']), (503, 'mac_busy'))
        self.assertEqual(self.lock.read_text(), str(os.getppid()))
        self.assertEqual(FakeModel.seen, [])

    def test_it_runs_as_soon_as_the_line_frees_up(self):
        self.lock.write_text(str(os.getppid()))
        threading.Timer(0.15, self.lock.unlink).start()
        self.assertEqual(self.call()[0], 200)

    def test_a_second_request_is_told_to_come_back(self):
        FakeModel.delay = 0.6
        first = threading.Thread(target=self.call)
        first.start()
        time.sleep(0.2)
        status, body = self.call()
        first.join()
        self.assertEqual((status, body['error']['code']), (429, 'mac_busy'))

    def test_a_stopped_model_server_is_mac_unavailable_and_frees_the_line(self):
        self.doorway.ollama = 'http://127.0.0.1:9'
        status, body = self.call()
        self.assertEqual((status, body['error']['code']), (502, 'mac_unavailable'))
        self.assertFalse(self.lock.exists())

    def test_a_caller_who_leaves_while_waiting_never_takes_the_line(self):
        self.doorway.line_wait = 3
        self.lock.write_text(str(os.getppid()))
        with self.assertRaises(OSError):
            self.call(timeout=0.3)
        time.sleep(0.4)
        self.lock.unlink()
        time.sleep(0.3)
        self.assertEqual(FakeModel.seen, [])
        self.assertFalse(self.lock.exists())

    def test_health_reports_the_line_and_the_model(self):
        self.assertEqual(self.call(body=None, path='/health')[1],
                         {'ok': True, 'line': 'free', 'model_installed': True})


if __name__ == '__main__':
    unittest.main()
