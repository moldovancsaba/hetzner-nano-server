"""Tests for autonomy: planning and delivery of one successor task for a blocked task, with idempotent keys,
a three-successor lineage cap and eligibility limits; also company_ops dispatch batching and the
rotation order of blocked-source rechecks."""
import copy,json,os,time,unittest
from unittest.mock import Mock,patch
import autonomy,worker,company_ops,catalog
import test_operations
class InterruptedRunTests(unittest.TestCase):
 def setUp(self):
  self.h=test_operations.OperationalTests();self.h.setUp();autonomy.initialize(worker.database)
  self.config={'company_id':'company','agents':{'r':{'role':'research'}}}
  self.boot='2026-12-13T16:00:00+00:00'
  with worker.database() as db:db.execute('INSERT INTO runs VALUES(?,?,?,?,?,?,?,?,?)',('old-run','issue','r','research','running','{"saved":"receipt"}',None,'2026-12-01T00:00:00+00:00',None))
  self.native={'id':'old-run','companyId':'company','agentId':'r','issueId':'issue','status':'failed'}
  self.board=Mock();self.board.call.side_effect=lambda path,**kwargs:copy.deepcopy(self.native)
 def tearDown(self):self.h.tearDown()
 def reconcile(self):return autonomy.reconcile_interrupted_runs(self.board,self.config,worker.database,worker_started_at=self.boot)
 def row(self):
  with worker.database() as db:return dict(db.execute('SELECT * FROM runs WHERE id=?',('old-run',)).fetchone())
 def test_prior_worker_and_exact_terminal_native_run_settle_once(self):
  self.assertEqual(self.reconcile()['reconciled'],['old-run']);self.assertEqual(self.row()['status'],'failed')
  self.assertEqual(self.row()['result'],'{"saved":"receipt"}');self.assertEqual(self.reconcile()['reconciled'],[])
  with worker.database() as db:self.assertEqual(db.execute('SELECT count(*) FROM run_reconciliations').fetchone()[0],1)
 def test_this_workers_run_is_untouched_even_when_native_has_ended(self):
  with worker.database() as db:db.execute("UPDATE runs SET started_at='2026-12-13T16:01:00+00:00'")
  self.assertEqual(self.reconcile()['reconciled'],[]);self.board.call.assert_not_called();self.assertEqual(self.row()['status'],'running')
 def test_old_native_run_still_running_remains_unknown(self):
  self.native['status']='running';self.assertEqual(self.reconcile()['unchecked'],1);self.assertEqual(self.row()['status'],'running')
 def test_all_native_identities_must_match(self):
  for field in ['id','companyId','agentId','issueId']:
   with self.subTest(field=field):
    original=self.native[field];self.native[field]='different';self.assertEqual(self.reconcile()['reconciled'],[]);self.native[field]=original
  self.assertEqual(self.row()['status'],'running')
 def test_failed_native_lookup_never_proves_interruption(self):
  self.board.call.side_effect=RuntimeError('unavailable');self.assertEqual(self.reconcile()['unchecked'],1);self.assertEqual(self.row()['status'],'running')
 def test_missing_or_unaware_boot_time_is_not_guessed(self):
  with patch.dict(os.environ,{},clear=True):
   self.assertEqual(autonomy.reconcile_interrupted_runs(self.board,self.config,worker.database)['reconciled'],[])
  self.boot='2026-12-13T16:00:00';self.assertEqual(self.reconcile()['reconciled'],[]);self.board.call.assert_not_called()
 def test_saved_write_packet_stays_protected(self):
  with worker.database() as db:db.execute('CREATE TABLE engine_packets(issue_id TEXT,status TEXT)');db.execute("INSERT INTO engine_packets VALUES('issue','uncertain')")
  self.reconcile();self.assertTrue(autonomy.protected(worker.database,{'id':'issue'}))
  with worker.database() as db:self.assertEqual(db.execute('SELECT status FROM engine_packets').fetchone()[0],'uncertain')
 def test_a_completed_result_cannot_be_overwritten_during_reconciliation(self):
  def changed(path,**kwargs):
   with worker.database() as db:db.execute("UPDATE runs SET status='completed'")
   return self.native
  self.board.call.side_effect=changed;self.assertEqual(self.reconcile()['reconciled'],[]);self.assertEqual(self.row()['status'],'completed')
 def test_native_reads_have_a_small_explicit_timeout(self):
  self.reconcile();self.assertLessEqual(self.board.call.call_args.kwargs['timeout'],5)

class AutonomyTests(unittest.TestCase):
 def setUp(self):
  self.h=test_operations.OperationalTests();self.h.setUp();autonomy.initialize(worker.database)
  self.config={'company_id':'company','reliability_enabled':True,'projects':{'cs':'ClassScout','pa':'Racket Land','ops':'Factory Operations'},'agents':{'r':{'role':'research'},'q':{'role':'quality'},'s':{'role':'support'},'p':{'role':'publication'},'search':{'role':'search'}}}
  self.source={'id':'source','identifier':'NAR-S','title':'Evidence check','companyId':'company','projectId':'cs','description':'Factory workflow: source_research\nhttps://example.org','status':'blocked','reviewPolicy':'anyone','updatedAt':'2026-10-28T00:00:00Z'}
  self.issues={'source':copy.deepcopy(self.source)};self.creates=[];self.children={};self.fail_reply=False;self.fail_close=False
  self.board=Mock();self.board.call.side_effect=self.call
  self.run_record('source','blocked','No source-supported fields passed validation')
 def tearDown(self):self.h.tearDown()
 def run_record(self,id,status,error):
  with worker.database() as db:db.execute('INSERT INTO runs VALUES(?,?,?,?,?,?,?,?,?)',(id+'-run',id,'r','research',status,None,error,'2026-10-28T00:00:00Z','2026-10-28T00:00:01Z'))
 def call(self,path,body=None,method=None):
  if path.startswith('/companies/company/issues?') and body is None:return list(self.issues.values()) if 'offset=0' in path else []
  if path=='/companies/company/issues':
   key=body['idempotencyKey']
   if key not in self.children:
    child={**body,'id':'child-'+str(len(self.children)),'identifier':'NAR-C'+str(len(self.children)),'companyId':'company'};self.children[key]=child;self.issues[child['id']]=child;self.creates.append(copy.deepcopy(body))
   if self.fail_reply:self.fail_reply=False;raise TimeoutError('Lost task creation reply')
   return copy.deepcopy(self.children[key])
  if path.startswith('/heartbeat-runs/'):return {'companyId':'company','status':'cancelled'}
  if path.endswith('/comments'):return {'id':'comment'}
  if path.startswith('/issues/'):
   id=path.split('/')[2]
   if method=='PATCH':
    if self.fail_close:self.fail_close=False;raise TimeoutError('Close failed')
    self.issues[id].update(body)
   return copy.deepcopy(self.issues[id])
  raise ValueError(path)
 def plan(self):return autonomy.plan(list(self.issues.values()),self.board,self.config,worker.database)
 def test_stopped_publication_scheduler_recovers_without_replaying_listing_effects(self):
  self.issues['source']['description']='Factory workflow: publication_queue\nBounded existing draft scheduling'
  self.issues['source']['executionBlocker']={'runId':'native-run','runStatus':'failed','cause':'legacy_execution_requires_reconciliation'}
  with worker.database() as db:db.execute("UPDATE runs SET status='failed',error='Issue run ownership conflict' WHERE issue_id='source'")
  self.assertEqual(len(self.plan()['planned']),1)
  autonomy.deliver(self.board,self.config,worker.database)
  self.assertEqual(self.creates[0]['assigneeAgentId'],'p')
  self.assertIn('Factory workflow: publication_queue',self.creates[0]['description'])
  self.assertEqual(self.plan()['planned'],[])
 def test_publication_scheduler_with_saved_write_packet_never_earns_replay(self):
  self.issues['source']['description']='Factory workflow: publication_queue'
  self.issues['source']['executionBlocker']={'runId':'native-run','runStatus':'failed'}
  with worker.database() as db:
   db.execute("UPDATE runs SET status='failed' WHERE issue_id='source'")
   autonomy.publishing.initialize(db)
   db.execute("INSERT INTO publication_packets(packet_hash,issue_id,status) VALUES('packet','source','partial')")
  self.assertEqual(self.plan()['planned'],[])
  self.assertEqual(self.creates,[])
 def test_repeated_ticks_create_one_successor_and_handoff_history(self):
  for _ in range(3):self.plan();autonomy.deliver(self.board,self.config,worker.database)
  self.assertEqual(len(self.creates),1);self.assertEqual(self.issues['source']['status'],'blocked');self.assertNotIn('parentId',self.creates[0])
 def test_same_contract_does_not_retry_again_in_a_descendant(self):
  self.plan();autonomy.deliver(self.board,self.config,worker.database);child=self.issues['child-0'];child['status']='blocked';self.run_record(child['id'],'blocked','No source-supported fields passed validation')
  with worker.database() as db:db.execute('UPDATE autonomous_recovery SET created_at=0')
  self.assertEqual(self.plan()['planned'],[])
 def test_any_write_packet_prevents_automatic_successor(self):
  with worker.database() as db:db.execute('CREATE TABLE engine_packets(issue_id TEXT,status TEXT)');db.execute("INSERT INTO engine_packets VALUES('source','accepted')")
  self.assertEqual(self.plan()['planned'],[]);self.assertEqual(len(self.creates),0)
 def test_active_factory_execution_cannot_be_recovered(self):
  with worker.database() as db:db.execute("UPDATE runs SET status='running'")
  self.assertEqual(self.plan()['planned'],[])
 def test_live_native_execution_cannot_be_recovered(self):
  self.issues['source']['executionRunId']='native'
  original=self.board.call.side_effect
  self.board.call.side_effect=lambda p,*a: {'companyId':'company','status':'running'} if p.startswith('/heartbeat-runs/') else original(p,*a)
  self.assertEqual(self.plan()['planned'],[])
 def test_changed_brief_cancels_planned_recovery_before_creation(self):
  self.plan();self.issues['source']['description']+='\nChanged input';autonomy.deliver(self.board,self.config,worker.database);self.assertEqual(len(self.creates),0)
 def test_lost_task_creation_reply_reuses_exact_native_idempotency_key(self):
  self.plan();self.fail_reply=True;autonomy.deliver(self.board,self.config,worker.database)
  with worker.database() as db:db.execute('UPDATE autonomous_recovery SET next_at=0')
  autonomy.deliver(self.board,self.config,worker.database);self.assertEqual(len(self.creates),1);self.assertEqual(self.issues['source']['status'],'blocked')
 def test_handoff_keeps_native_blocked_history_unchanged(self):
  self.plan();self.fail_close=True;autonomy.deliver(self.board,self.config,worker.database)
  with worker.database() as db:db.execute('UPDATE autonomous_recovery SET next_at=0')
  autonomy.deliver(self.board,self.config,worker.database);self.assertEqual(len(self.creates),1);self.assertEqual(self.issues['source']['status'],'blocked')
  self.assertFalse(any(c.args[0].endswith('/comments') or len(c.args)>2 and c.args[2]=='PATCH' for c in self.board.call.call_args_list))
 def test_publication_workflows_are_not_eligible_for_stopped_run_recovery(self):
  for kind in ['prepare_listing','refresh_provider','program_update','racket_intake','sales_pipeline']:
   self.issues['source']['description']='Factory workflow: '+kind;self.assertEqual(self.plan()['planned'],[])
 def test_evidence_hold_with_stopped_blocker_does_not_become_transport_failure(self):
  self.issues['source']['description']='Factory workflow: source_quality';self.issues['source']['executionBlocker']={'runId':'native','runStatus':'failed'}
  self.assertEqual(self.plan()['planned'],[])
 def test_stopped_quality_run_can_get_safe_successor(self):
  self.issues['source']['description']='Factory workflow: source_quality';self.issues['source']['executionBlocker']={'runId':'native','runStatus':'failed','cause':'legacy_execution_requires_reconciliation'}
  with worker.database() as db:db.execute("UPDATE runs SET status='failed',error='Process exited before completing'")
  self.assertEqual(len(self.plan()['planned']),1)
 def test_stopped_coordinator_can_continue_without_replaying_business_writes(self):
  self.issues['source'].update(projectId='ops',description='Factory workflow: autonomous_coordination',executionBlocker={'runId':'native','runStatus':'failed','cause':'legacy_execution_requires_reconciliation'})
  with worker.database() as db:db.execute("UPDATE runs SET status='failed',error='Issue run ownership conflict'")
  self.assertEqual(len(self.plan()['planned']),1)
 def test_active_coordinator_cannot_be_recovered(self):
  self.issues['source'].update(projectId='ops',description='Factory workflow: autonomous_coordination',executionBlocker={'runId':'native','runStatus':'failed'})
  with worker.database() as db:db.execute("UPDATE runs SET status='running'")
  self.assertEqual(self.plan()['planned'],[])
 def test_three_successors_is_a_lineage_cap(self):
  for n in range(3):
   with worker.database() as db:db.execute('INSERT INTO autonomous_recovery VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(str(n),'source','old'+str(n),'c','i','{}','handed_off',None,0,0,0,None))
  self.assertEqual(self.plan()['planned'],[])
 def test_owner_changed_status_is_not_overwritten(self):
  self.plan();self.issues['source']['status']='done';autonomy.deliver(self.board,self.config,worker.database);self.assertEqual(self.issues['source']['status'],'done');self.assertEqual(self.creates,[])
 def test_cross_company_and_test_items_are_ignored(self):
  self.issues['source']['companyId']='other';self.assertEqual(self.plan()['planned'],[])
  self.issues['source']['companyId']='company';self.issues['source']['title']='[Factory test] Fixture';self.assertEqual(self.plan()['planned'],[])
 def test_poison_dispatch_does_not_starve_next_valid_request(self):
  src=self.issues['source'];bad={'projectId':'cs','status':'todo','assigneeAgentId':'missing'};good={'projectId':'cs','status':'todo','assigneeAgentId':'q','title':'Review','description':'Factory workflow: source_quality'}
  company_ops.queue_dispatch(worker.database,'bad',src,bad);company_ops.queue_dispatch(worker.database,'good',src,good)
  self.assertEqual(len(company_ops.dispatch_pending(self.board,self.config,worker.database,limit=10)),1)
  with worker.database() as db:r=db.execute("SELECT attempts,next_at FROM company_dispatch WHERE request_key='bad'").fetchone()
  self.assertEqual(r['attempts'],1);self.assertGreater(r['next_at'],time.time())
 def test_due_handoff_batch_is_bounded_and_has_stable_keys(self):
  for n in range(12):company_ops.queue_dispatch(worker.database,str(n),self.issues['source'],{'projectId':'cs','status':'todo','assigneeAgentId':'q','title':'Review','description':'Factory workflow: source_quality'})
  self.assertEqual(len(company_ops.dispatch_pending(self.board,self.config,worker.database,limit=100)),10);self.assertEqual(len({b['idempotencyKey'] for b in self.creates}),10)
 def test_failed_first_source_fetch_obeys_next_check_time(self):
  with worker.database() as db:db.execute('INSERT INTO company_blockers VALUES(?,?,?,?,?,?,?,?)',('source','branch_identity','check','sig',0,time.time()+86400,0,None))
  web=Mock();self.assertEqual(company_ops.recheck_blocked([self.source],self.board,self.config,web,worker.database),[]);web.page.assert_not_called()
 def test_native_coordinator_finishes_without_model_or_search(self):
  issue={'id':'tick','projectId':'ops','title':'Coordination','description':'Factory workflow: autonomous_coordination'}
  listings=[];answer=self.board.call
  def call(path,body=None,method=None):
   if path.startswith('/companies/company/issues?'):listings.append(path)
   return answer(path,body,method)
  with patch.object(self.board,'call',side_effect=call):result=autonomy.run(issue,self.board,self.config,Mock(),worker.database,{})
  self.assertEqual(result['final_status'],'done');self.assertEqual(len(self.creates),1)
  self.assertTrue(listings);self.assertTrue(all(p.endswith('&status=blocked%2Cin_review') for p in listings))

 def test_specific_branch_with_missing_facts_does_not_repeat_parser_expansion(self):
  self.issues['source'].update(projectId='pa',description='Factory workflow: engine_candidate\nBranch depth: 1')
  with worker.database() as db:db.execute("UPDATE runs SET error='Official source does not uniquely establish one venue'")
  self.assertEqual(self.plan()['planned'],[])
 def test_three_delivery_failures_stop_with_review_state(self):
  self.plan();original=self.board.call.side_effect
  self.board.call.side_effect=lambda p,*args: (_ for _ in ()).throw(TimeoutError()) if p=='/companies/company/issues' else original(p,*args)
  for _ in range(3):
   with worker.database() as db:db.execute('UPDATE autonomous_recovery SET next_at=0')
   autonomy.deliver(self.board,self.config,worker.database)
  with worker.database() as db:state=db.execute('SELECT status,attempts FROM autonomous_recovery').fetchone()
  self.assertEqual((state['status'],state['attempts']),('needs_attention',3))
 def test_recheck_rotation_uses_oldest_source_check(self):
  sources=[]
  for index in range(3):
   issue={**self.source,'id':'held'+str(index),'description':'Factory workflow: source_quality\nhttps://example.org'};sources.append(issue)
   with worker.database() as db:
    db.execute('INSERT INTO company_blockers VALUES(?,?,?,?,?,?,?,?)',(issue['id'],'branch_identity','check','sig',0,0,0,None))
    db.execute('INSERT INTO blocker_sources VALUES(?,?,?)',(issue['id'],'old',100-index))
  web=Mock();web.page.side_effect=TimeoutError()
  result=company_ops.recheck_blocked(sources,self.board,self.config,web,worker.database)
  self.assertEqual([x['task'] for x in result],['NAR-S','NAR-S'])
  with worker.database() as db:updated=[r['issue_id'] for r in db.execute('SELECT issue_id FROM company_blockers WHERE next_at>0')]
  self.assertEqual(set(updated),{'held2','held1'})
