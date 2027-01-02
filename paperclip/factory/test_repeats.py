"""Held checks are not repeated without a new method or page, and only the newest repeat stays open. Run: python3 -m unittest test_repeats"""
import copy
import json
import unittest
from unittest.mock import Mock, patch

import autonomy
import company_ops
import engine_ops
import test_operations
import venue_identity
import worker

CONFIG = {'company_id': 'company', 'reliability_enabled': True,
          'projects': {'cs': 'ClassScout', 'pa': 'Racket Land'},
          'agents': {'s': {'role': 'support'}, 'p': {'role': 'publication'}, 'r': {'role': 'research'}}}
VENUE_ERROR = 'Official source does not uniquely establish one venue'


class Base(unittest.TestCase):
    def setUp(self):
        self.h = test_operations.OperationalTests()
        self.h.setUp()
        autonomy.initialize(worker.database)

    def tearDown(self):
        self.h.tearDown()

    def run_record(self, issue, status, error, started):
        with worker.database() as db:
            db.execute('INSERT INTO runs VALUES(?,?,?,?,?,?,?,?,?)', (issue + '-run', issue, 's', 'support', status, None, error, started, started))


class SameMethodTests(Base):
    def condition(self, workflow, error, started):
        issue = {'id': 'x', 'description': 'Factory workflow: ' + workflow}
        self.run_record('x', 'blocked', error, started)
        return autonomy.condition(issue, worker.database)

    def test_a_venue_check_that_already_used_the_current_method_is_not_repeated(self):
        self.assertIsNone(self.condition('engine_candidate', VENUE_ERROR, '2027-01-01T10:00:00+00:00'))

    def test_a_venue_check_from_before_the_current_method_still_earns_one(self):
        self.assertEqual(self.condition('engine_candidate', VENUE_ERROR, '2026-10-28T12:00:00+00:00')['kind'], 'parser_contract')

    def test_a_newer_method_makes_old_holds_eligible_again(self):
        with patch.dict(autonomy.CONTRACT_SINCE, engine_candidate='2027-02-01T00:00:00+00:00'):
            self.assertEqual(self.condition('engine_candidate', VENUE_ERROR, '2027-01-01T10:00:00+00:00')['kind'], 'parser_contract')

    def test_research_keeps_its_one_recheck(self):
        self.assertEqual(self.condition('source_research', 'No source-supported fields passed validation', '2027-01-01T10:00:00+00:00')['kind'], 'parser_contract')


class BranchTests(Base):
    def staged(self, url, status):
        company_ops.queue_dispatch(worker.database, 'venue-branch-racketland-' + url, {'id': 'src', 'title': 't', 'projectId': 'pa'},
                                   {'description': 'Factory workflow: engine_candidate\nOfficial source URL: ' + url + '\nBranch depth: 1'})
        with worker.database() as db:
            db.execute("UPDATE company_dispatch SET status='delivered',target_issue=? WHERE request_key=?", ('child-' + url, 'venue-branch-racketland-' + url))
        if status:
            self.run_record('child-' + url, status, None, '2027-01-01T10:00:00+00:00')

    def test_a_section_mark_is_not_another_page(self):
        web = Mock()
        web.page.return_value = {'url': 'https://examplepadel.com/', 'sha256': 'h', 'links': ['/venues/one#', '/venues/one#top', '/venues/one', '/venues/two#map']}
        self.assertEqual(venue_identity.branch_links('https://examplepadel.com/', web)[0], ['https://examplepadel.com/venues/one', 'https://examplepadel.com/venues/two'])

    def test_only_a_held_check_of_the_same_page_and_client_stops_a_new_one(self):
        self.staged('https://v.example/a#top', 'blocked')
        self.staged('https://v.example/b', 'completed')
        self.staged('https://v.example/c', None)
        held = lambda url, slug='racketland': engine_ops.branch_held(worker.database, slug, url)
        self.assertTrue(held('https://v.example/a'))
        self.assertFalse(held('https://v.example/a', 'sportolok'))
        for url in ('https://v.example/b', 'https://v.example/c', 'https://v.example/d'):
            self.assertFalse(held(url), url)

    def test_the_latest_check_decides(self):
        self.staged('https://v.example/a', 'blocked')
        self.staged('https://v.example/a#top', 'completed')
        self.assertFalse(engine_ops.branch_held(worker.database, 'racketland', 'https://v.example/a'))


class RetireTests(Base):
    def setUp(self):
        super().setUp()
        self.issues = {}
        self.board = Mock()
        self.board.call.side_effect = self.call

    def call(self, path, body=None, method=None):
        issue = self.issues[path.split('/')[2]]
        if body:
            issue.update(body)
        return copy.deepcopy(issue)

    def add(self, name, day, body='Factory workflow: refresh_provider\nCatalog provider: prov-a', **change):
        self.issues[name] = {'id': name, 'identifier': name, 'title': name, 'companyId': 'company', 'projectId': 'cs', 'status': 'blocked', 'assigneeAgentId': 'p',
                             'description': body, 'createdAt': '2026-12-%02dT00:00:00Z' % day, **change}

    def retire(self, **kwargs):
        listed = copy.deepcopy(list(self.issues.values()))
        return [row['task'] for row in company_ops.retire_repeats(listed, self.board, CONFIG, worker.database, **kwargs)]

    def test_only_the_newest_held_check_of_a_provider_stays(self):
        self.add('new', 20), self.add('old', 1), self.add('mid', 10), self.add('other', 2, 'Factory workflow: refresh_provider\nCatalog provider: prov-b')
        self.assertEqual(self.retire(), ['old', 'mid'])
        self.assertEqual({k: v['status'] for k, v in self.issues.items()}, {'new': 'blocked', 'old': 'cancelled', 'mid': 'cancelled', 'other': 'blocked'})

    def test_listings_are_matched_by_name_and_other_work_never(self):
        for name, day in (('a', 1), ('b', 2)):
            self.add('listing-' + name, day, 'Draft reference: d%d\nPublication name: Silver Music' % day)
            self.add('venue-' + name, day, 'Factory workflow: engine_candidate\nOfficial source URL: https://v.example', projectId='pa')
            self.add('quality-' + name, day, 'Factory workflow: source_quality\nDraft reference: d\nPublication name: Silver Music')
        self.assertEqual(self.retire(), ['listing-a'])

    def test_a_task_something_still_waits_for_stays_open(self):
        self.add('old', 1), self.add('new', 2)
        with worker.database() as db:
            db.execute('CREATE TABLE IF NOT EXISTS refresh_packets(issue_id TEXT,status TEXT)')
            db.execute("INSERT INTO refresh_packets(issue_id,status) VALUES('old','awaiting_approval')")
        self.assertEqual(self.retire(), [])
        with worker.database() as db:
            db.execute('DELETE FROM refresh_packets')
        company_ops.queue_dispatch(worker.database, 'k', self.issues['old'], {})
        self.assertEqual(self.retire(), [])

    def test_a_task_or_successor_that_changed_since_the_list_is_left_alone(self):
        for name, change in (('old', {'status': 'todo'}), ('old', {'executionRunId': 'r'}), ('old', {'assigneeAgentId': None}), ('new', {'status': 'done'}), ('new', {'description': 'Factory workflow: refresh_provider\nCatalog provider: prov-z'})):
            self.add('old', 1), self.add('new', 2)
            listed = copy.deepcopy(list(self.issues.values()))
            self.issues[name].update(change)
            self.assertEqual(company_ops.retire_repeats(listed, self.board, CONFIG, worker.database), [], change)

    def test_a_refused_close_does_not_stop_the_round_and_the_round_is_bounded(self):
        for day in range(1, 8):
            self.add('t%d' % day, day)
        real = self.call
        self.board.call.side_effect = lambda path, body=None, method=None: (_ for _ in ()).throw(RuntimeError('Service returned HTTP 409: no')) if body and '/t1' in path else real(path, body, method)
        self.assertEqual(self.retire(limit=3), ['t2', 't3'])


if __name__ == '__main__':
    unittest.main()
