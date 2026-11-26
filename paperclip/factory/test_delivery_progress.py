import json,unittest,tempfile,pathlib,time
from unittest.mock import patch,Mock
import worker,delivery_progress as d,pipeline

class ProgressTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.patch=patch.object(worker,'STATE',pathlib.Path(self.tmp.name));self.patch.start();worker.initialize();d.initialize(worker.database)
 def tearDown(self):self.patch.stop();self.tmp.cleanup()
 def test_exact_facts_hold_replay_but_changed_facts_reopen(self):
  row={'id':'venue','name':'Club','source_url':'https://club.example','updated_at':'now'}
  d.record(worker.database,row,[],'native-task','done')
  self.assertTrue(d.current(worker.database,row))
  self.assertTrue(d.current(worker.database,{**row,'updated_at':'later'}))
  self.assertFalse(d.current(worker.database,{**row,'name':'Other'}))
  self.assertEqual(d.revision(row,[('name','Club','Club tennis','old-page-hash')]),d.revision(row,[('name','Club','Club tennis','new-page-hash')]))
 def test_program_backoff_is_revision_bound(self):
  row={'id':'venue','website':'https://venue.example','recurringPrograms':[{'id':'p'}]}
  self.assertTrue(d.program_due(worker.database,row));d.program_result(worker.database,row,'no_supported_change')
  self.assertFalse(d.program_due(worker.database,row))
  self.assertTrue(d.program_due(worker.database,{**row,'recurringPrograms':[{'id':'new'}]}))
 def test_terminal_search_reconciles_without_replay(self):
  import search_workflow
  search_workflow.initialize(worker.database)
  with worker.database() as db:
   db.execute("INSERT INTO search_jobs(issue_id,status,updated_at) VALUES('old','queued',0)")
  board=Mock();board.call.return_value={'id':'old','status':'done','companyId':'company'}
  result=d.search_recovery(board,{'company_id':'company'},worker.database)
  self.assertEqual(result[0]['state'],'native-terminal');self.assertEqual(board.call.call_count,1)
 def test_unstarted_search_wake_retains_policy_and_is_bounded(self):
  import search_workflow
  search_workflow.initialize(worker.database)
  with worker.database() as db:db.execute("INSERT INTO search_jobs(issue_id,status,updated_at) VALUES('old','queued',0)")
  issue={'id':'old','status':'todo','companyId':'company','assigneeAgentId':'search','executionPolicy':{'custom':'preserve'}}
  board=Mock();board.call.return_value=issue;config={'company_id':'company','agents':{'search':{'role':'search'}}}
  self.assertEqual(d.search_recovery(board,config,worker.database)[0]['state'],'wake-requested')
  self.assertEqual(board.call.call_args.args[1]['executionPolicy']['custom'],'preserve')
  board.reset_mock();self.assertEqual(d.search_recovery(board,config,worker.database),[]);self.assertEqual(board.call.call_count,1)
 def test_quality_recheck_reuses_same_fact_revision_without_new_handoff(self):
  row={'id':'venue','name':'Club','source_url':'https://club.example','updated_at':'now'}
  with worker.database() as db:db.execute('INSERT INTO entities VALUES(?,?,?,?,?,?,?)',('venue','ClassScout',row['source_url'],'Club','ready_for_human_review','research','now'))
  d.record(worker.database,row,[],'native-task','done')
  target={'id':'native-task','identifier':'NAR-1','companyId':'company','projectId':'project','status':'done'}
  board=Mock();board.call.return_value=target
  result=pipeline.advance({'id':'source','description':'','projectId':'project'},'venue',board,{'company_id':'company'},worker.database)
  self.assertTrue(result['already_linked']);board.call.assert_called_once_with('/issues/native-task')
 def test_historical_links_only_affect_priority(self):
  pipeline.initialize(worker.database)
  with worker.database() as db:
   db.execute('INSERT INTO runs(id,issue_id,status,result) VALUES(?,?,?,?)',('run','research','completed',json.dumps({'entities':['venue']})))
   db.execute('INSERT INTO pipeline_links VALUES(?,?,?,?,?,?)',('key','prepare_listing','research','target','NAR-1',time.time()))
  d.remember_linked_entities(worker.database)
  with worker.database() as db:self.assertEqual(db.execute('SELECT entity_id FROM delivery_known_links').fetchone()[0],'venue')
  self.assertFalse(d.current(worker.database,{'id':'venue','name':'Club','source_url':'https://club.example'}))
if __name__=='__main__':unittest.main()
