"""Tests for the factory's model step on the Mac mini: only the Mac doorway is an allowed endpoint, the request has the
shape the doorway accepts, and a busy or unreachable Mac makes the whole research task wait instead of rejecting its
source page. No network or model is used."""
import io
import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

import worker

REPLY = {'model': 'qwen2.5:7b', 'done': True, 'done_reason': 'stop', 'prompt_eval_count': 10, 'eval_count': 4,
         'message': {'role': 'assistant', 'content': '{"facts": []}'}}


def model():
    with patch.dict('os.environ', {'MAC_MODEL_TOKEN': 't' * 64}):
        return worker.Model('test')


class MacModelTests(unittest.TestCase):
    def test_the_chat_api_and_any_other_address_are_refused(self):
        for address in ('https://chatbotapi.haho.ai/v1', 'http://127.0.0.1:11434', 'http://example.org'):
            with patch.dict('os.environ', {'MAC_MODEL_TOKEN': 't' * 64, 'MAC_MODEL_URL': address}):
                with self.assertRaisesRegex(RuntimeError, 'Unapproved'):
                    worker.Model('test')

    def test_the_request_is_the_one_the_doorway_accepts(self):
        with patch.object(worker, 'request_json', return_value=REPLY) as send:
            value, metrics = model().call([{'role': 'user', 'content': 'x'}], {'type': 'object'}, 'key')
        url, body, headers = send.call_args.args[:3]
        self.assertEqual(url, 'http://127.0.0.1:11436/api/chat')
        self.assertEqual(set(body), {'model', 'messages', 'stream', 'format', 'options'})
        self.assertEqual((body['model'], body['stream'], body['options']),
                         ('qwen2.5:7b', False, {'temperature': 0, 'num_predict': 1024}))
        self.assertEqual(headers['X-Request-Purpose'], 'test')
        self.assertEqual(value, {'facts': []})
        self.assertEqual(metrics['usage'], {'prompt_tokens': 10, 'completion_tokens': 4})

    def test_a_cut_off_reply_is_reported_as_incomplete(self):
        with patch.object(worker, 'request_json', return_value=dict(REPLY, done_reason='length')):
            with self.assertRaises(worker.IncompleteOutput):
                model().call([], {}, 'key')

    def test_busy_offline_and_dropped_links_all_ask_the_task_to_wait(self):
        failures = [RuntimeError('Service returned HTTP 503: {"error": {"code": "mac_busy", "message": "x"}}'),
                    RuntimeError('Service returned HTTP 502: {"error": {"code": "mac_unavailable"}}'),
                    urllib.error.URLError(ConnectionRefusedError()), ConnectionResetError(), TimeoutError()]
        for failure in failures:
            with patch.object(worker, 'request_json', side_effect=failure):
                with self.assertRaises(worker.ModelUnavailable) as caught:
                    model().call([], {}, 'key')
            self.assertRegex(str(caught.exception), r'"code":"mac_(busy|unavailable)"')

    def test_a_refused_request_is_an_ordinary_failure_not_a_wait(self):
        failure = RuntimeError('Service returned HTTP 400: {"error": {"code": "invalid_request"}}')
        with patch.object(worker, 'request_json', side_effect=failure):
            with self.assertRaisesRegex(RuntimeError, 'Local inference failed') as caught:
                model().call([], {}, 'key')
        self.assertNotIsInstance(caught.exception, worker.ModelUnavailable)

    def test_research_does_not_turn_an_unreachable_mac_into_a_rejected_source(self):
        issue = {'title': 'x', 'description': 'https://example.org/ https://example.net/'}
        page = {'url': 'https://example.org/', 'title': 'T', 'text': 't', 'fetched_at': 0, 'sha256': 'a'}
        with patch.object(worker.WEB, 'page', return_value=page), patch.object(worker, 'Model'), \
                patch.object(worker, 'extract', side_effect=worker.ModelUnavailable('mac_unavailable')) as extract:
            with self.assertRaises(worker.ModelUnavailable):
                worker.research(issue, 'ClassScout', 'research', 'run', 'test')
        self.assertEqual(extract.call_count, 1)

    def test_a_wait_for_the_mac_lasts_a_day(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(worker, 'STATE', Path(directory)):
            worker.initialize()
            issue = {'id': 'issue', 'assigneeAgentId': 'agent'}
            message = 'Local model unavailable: {"code":"mac_unavailable"}'
            first = worker.model_wait_policy(issue, 'research', message)
            self.assertIn('Model wait 1/288', first['monitor']['notes'])
            for _ in range(287):
                self.assertIsNotNone(worker.model_wait_policy(issue, 'research', message))
            self.assertIsNone(worker.model_wait_policy(issue, 'research', message))


class StatedOnceTests(unittest.TestCase):
    def item(self, field, value):
        return {'field': field, 'value': value, 'quote': str(value)}

    def test_placeholders_are_dropped_and_white_space_is_joined(self):
        items, clashes = worker.stated_once([self.item('phone', 'Not provided'), self.item('email', None),
                                             self.item('price', 'N/A.'), self.item('address', '1 Main\n  Street')])
        self.assertEqual([(i['field'], i['value']) for i in items], [('address', '1 Main Street')])
        self.assertEqual(clashes, [])

    def test_two_different_values_for_one_field_are_ambiguous_except_activities(self):
        items, clashes = worker.stated_once([self.item('phone', '1234567'), self.item('phone', '7654321'),
                                             self.item('activities', 'Judo'), self.item('activities', 'Swimming'),
                                             self.item('name', 'A Club'), self.item('name', 'a  club')])
        self.assertEqual({i['field']: i['value'] for i in items}, {'activities': 'Judo', 'name': 'A Club'})
        self.assertEqual(clashes, ['phone'])

    def test_a_malformed_list_is_left_for_the_evidence_check_to_reject(self):
        for bad in (None, 'text', [1], [{'value': 'x'}]):
            self.assertEqual(worker.stated_once(bad), (bad, []))
        page = {'url': 'https://example.org/', 'title': 'T', 'text': 't'}
        model_ = type('M', (), {'call': lambda *a: ({'facts': 'oops'}, {})})()
        with self.assertRaisesRegex(ValueError, 'Invalid evidence output'):
            worker.extract(page, model_, 'run', 0)


if __name__ == '__main__':
    unittest.main()
