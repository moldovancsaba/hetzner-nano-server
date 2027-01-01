"""A finished task gets its final status first and moves to the reviewer only after its run ended. Run: python3 -m unittest test_finish_task"""
import unittest
from unittest.mock import patch

import worker

CONFIG = {'reviewer_user_id': 'owner'}


class FakeBoard:
    def __init__(self, runs=('succeeded',), **issue):
        self.runs, self.calls = list(runs), []
        self.issue = {'status': 'in_progress', 'assigneeAgentId': 'agent', 'assigneeUserId': None, **issue}

    def call(self, path, body=None, method=None):
        self.calls.append((path, body))
        if path.startswith('/heartbeat-runs/'):
            return {'status': self.runs.pop(0) if len(self.runs) > 1 else self.runs[0]}
        if body:
            self.issue.update(body)
        return dict(self.issue)

    def updates(self):
        return [body for _, body in self.calls if body]


class FinishTaskTests(unittest.TestCase):
    def finish(self, board, handoff):
        with patch('worker.threading.Thread') as thread:
            worker.finish_task(board, 'issue', handoff, 'run', 'agent', CONFIG)
        return thread

    def give_back(self, board, status='done'):
        with patch('worker.time.sleep'):
            return worker.return_to_reviewer(board, 'issue', 'run', 'agent', status, 'owner')

    def test_done_and_blocked_never_unassign_the_running_agent(self):
        for status in ('done', 'blocked'):
            board = FakeBoard()
            thread = self.finish(board, {'status': status})
            self.assertEqual(board.updates(), [{'status': status}])
            self.assertEqual(thread.call_args.kwargs['args'][1:], ('issue', 'run', 'agent', status, 'owner'))

    def test_in_review_keeps_naming_its_reviewer_in_the_same_update(self):
        board = FakeBoard()
        thread = self.finish(board, {'status': 'in_review'})
        self.assertEqual(board.updates(), [{'status': 'in_review', 'assigneeAgentId': None, 'assigneeUserId': 'owner'}])
        thread.assert_not_called()

    def test_an_unconfirmed_status_is_not_followed_by_a_return(self):
        board = FakeBoard()
        with patch.object(board, 'call', return_value={'status': 'in_progress'}):
            self.finish(board, {'status': 'done'}).assert_not_called()

    def test_the_return_waits_for_the_run_to_end(self):
        board = FakeBoard(runs=('running', 'running', 'succeeded'), status='done')
        self.assertTrue(self.give_back(board))
        self.assertEqual([path for path, _ in board.calls], ['/heartbeat-runs/run'] * 3 + ['/issues/issue'] * 2)
        self.assertEqual((board.issue['assigneeAgentId'], board.issue['assigneeUserId']), (None, 'owner'))

    def test_the_return_waits_until_the_ended_run_lets_go_of_the_task(self):
        board = FakeBoard(status='done', executionRunId='run')
        with patch('worker.time.sleep') as sleep:
            sleep.side_effect = lambda _: board.issue.update(executionRunId=None) if sleep.call_count == 3 else None
            self.assertTrue(worker.return_to_reviewer(board, 'issue', 'run', 'agent', 'done', 'owner'))
        self.assertEqual(sleep.call_count, 3)
        self.assertEqual(board.issue['assigneeUserId'], 'owner')

    def test_a_task_that_changed_or_runs_again_is_left_alone(self):
        for change in ({'status': 'todo'}, {'assigneeAgentId': 'other'}, {'executionRunId': 'next'}, {'checkoutRunId': 'next'}):
            board = FakeBoard(**{'status': 'done', **change})
            self.assertFalse(self.give_back(board))
            self.assertEqual(board.updates(), [], change)

    def test_a_run_that_never_ends_or_an_error_changes_nothing(self):
        board = FakeBoard(runs=('running',), status='done')
        self.assertFalse(self.give_back(board))
        self.assertEqual(board.updates(), [])
        with patch.object(board, 'call', side_effect=RuntimeError('Service returned HTTP 500: x')):
            self.assertFalse(self.give_back(board))


if __name__ == '__main__':
    unittest.main()
