"""Bounded recovery, official-source freshness and support knowledge. Racket Land and Sportolok discovery lives in engine_ops."""
import datetime,json,re,sys,time,urllib.parse
import catalog,evidence,issue_pages,publishing,search_workflow
from search_budget import Budget


def initialize(database):
 catalog.initialize(database);search_workflow.initialize(database)
 with database() as db:db.executescript('''
 CREATE TABLE IF NOT EXISTS company_blockers(issue_id TEXT PRIMARY KEY,category TEXT,action TEXT,signature TEXT,attempts INTEGER,next_at REAL,last_progress REAL,continuation_id TEXT);
 CREATE TABLE IF NOT EXISTS handoff_receipt_checks(request_key TEXT PRIMARY KEY,target_issue TEXT,expected_hash TEXT,actual_hash TEXT,outcome TEXT,checked_at REAL);
 CREATE TABLE IF NOT EXISTS handoff_receipt_history(request_key TEXT,target_issue TEXT,expected_hash TEXT,actual_hash TEXT,outcome TEXT,checked_at REAL,PRIMARY KEY(request_key,target_issue,actual_hash));
 INSERT OR IGNORE INTO handoff_receipt_history SELECT * FROM handoff_receipt_checks;
 CREATE TABLE IF NOT EXISTS company_dispatch(request_key TEXT PRIMARY KEY,source_issue TEXT,input_hash TEXT,payload_json TEXT,status TEXT,target_issue TEXT,attempts INTEGER,next_at REAL);
 CREATE TABLE IF NOT EXISTS blocker_sources(issue_id TEXT PRIMARY KEY,source_hash TEXT,checked_at REAL);
 CREATE TABLE IF NOT EXISTS freshness_checks(provider_id TEXT PRIMARY KEY,checked_at REAL,source_hash TEXT,result_json TEXT);
 CREATE TABLE IF NOT EXISTS support_knowledge(provider_id TEXT,topic TEXT,status TEXT,answer_json TEXT,verified_at REAL,expires_at REAL,PRIMARY KEY(provider_id,topic));
 ''')

def role(config,name):return next(k for k,v in config['agents'].items() if v['role']==name)
def project(config,name):return next(k for k,v in config['projects'].items() if v==name)
def listed(config,issue):return issue.get('companyId')==config['company_id'] and not issue.get('title','').startswith('[Factory test]')

def issue_rows(board,config,statuses):
 # Finished tasks are most of the board and only grow; listing them all takes the database minutes. Name the states acted on.
 query='&'+urllib.parse.urlencode({'status':statuses})
 return [v for v in issue_pages.fetch(lambda path:board.call(path+query),config['company_id']) if listed(config,v)]

def classify(message):
 message=message.casefold()
 for pattern,category,action in [
  (r'(?:uncertain|unresolved|partial) (?:engine )?(?:write|submission|correction|publication|receipt|outcome)|(?:write|submission|receipt).*(?:uncertain|unresolved|partial)','write_verification','Reconcile the saved receipt with private and public records. Never resend an uncertain write.'),
  (r'no source-supported fields|no source-backed draft','source_extraction','Recheck the official page and quoted extraction; do not infer missing facts or repeat the unchanged source.'),
  (r'unambiguous_contacts','contact_conflict','Verify one branch-specific contact set; equivalent formatting is compared canonically.'),
  (r'price|fee|tuition','program_price','Find one official program page with an unambiguous stated fee and unit.'),
  (r'\b(?:age|ages|schedule|duration|timetable)\b','program_schedule','Find the specific program age range, weekday, start time and duration on an official page.'),
  (r'\b(?:identity|street|address|name)\b','branch_identity','Find an official location page naming this provider and exact physical branch.'),
  (r'image|media','official_image','Find an eligible image on the official program page.'),
  (r'403|robots|fetch|source|unavailable','source_access','Use an accessible official source; preserve robots and access restrictions.'),
  (r'delivery|handoff','handoff','Resume the saved evidence handoff without repeating a search.'),
 ]:
  if re.search(pattern,message):return category,action
 return 'input_review','Review the exact held requirement and correct the brief. No facts may be inferred.'

def unresolved(database,issue):
 with database() as db:
  for table in ['publication_packets','refresh_packets','program_packets','engine_packets','slg_packets']:
   if db.execute('SELECT 1 FROM sqlite_master WHERE name=?',(table,)).fetchone():
    if db.execute('SELECT 1 FROM '+table+" WHERE issue_id=? AND status IN ('prepared','awaiting_approval','publishing','applying','submitting','uncertain','partial','published','applied','verified_hidden')",(issue['id'],)).fetchone():return True
 return False

def reliability(issue,board,config,web,database):
 initialize(database)
 from portfolio import recover_legacy
 legacy=recover_legacy(board,config,database);dispatched=dispatch_pending(board,config,database);tasks=issue_rows(board,config,'blocked');actions=[]
 for task in [t for t in tasks if t['status']=='blocked'][:30]:
  with database() as db:
   run=db.execute('SELECT error,result FROM runs WHERE issue_id=? ORDER BY started_at DESC LIMIT 1',(task['id'],)).fetchone()
   old=db.execute('SELECT * FROM company_blockers WHERE issue_id=?',(task['id'],)).fetchone()
  message=(run['error'] or json.loads(run['result'] or '{}').get('summary','')) if run else ''
  category,action=classify(message);signature=publishing.sha({'brief':task.get('description'),'category':category})
  if old and old['signature']==signature:continue
  # A changed brief may earn a fresh attempt; a repeated unchanged blocker does not.
  attempts=old['attempts'] if old else 0;next_at=time.time()+[86400,2*86400,7*86400][min(attempts,2)]
  with database() as db:db.execute('INSERT INTO company_blockers VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(issue_id) DO UPDATE SET category=excluded.category,action=excluded.action,signature=excluded.signature,next_at=excluded.next_at',(task['id'],category,action,signature,attempts,next_at,time.time(),None))
  board.call('/issues/'+task['id']+'/comments',{'body':'Recovery check: '+category.replace('_',' ')+'.\n\nRequired evidence/action: '+action+'\n\nRecheck after: '+search_workflow.local_time(next_at)+'. The unchanged brief is not automatically rerun. Saved source changes or a corrected brief are required. At most three changed-evidence recovery attempts per held task; unresolved writes require receipt reconciliation.'})
  actions.append(task.get('identifier'))
 # Publish continuation reconciliation is read-only except closing the superseded original.
 with database() as db:jobs=[dict(r) for r in db.execute("SELECT * FROM search_jobs WHERE status='completed' AND parent_publication<>''")]
 closed=[]
 for job in jobs:
  result=json.loads(job['outcome_json']);cid=result.get('continuation_id')
  if not cid:continue
  parent=next((t for t in tasks if t['id']==job['parent_publication']),None)
  if not parent or parent['status']!='blocked':continue
  # A finished continuation is not in the blocked list; read that one task.
  try:child=board.call('/issues/'+cid)
  except RuntimeError:continue
  if not listed(config,child) or child.get('status')!='done':continue
  # Do not mistake a manual close for a verified publication result.
  with database() as db:verified=db.execute("SELECT 1 FROM runs WHERE issue_id=? AND status='completed' AND json_extract(result,'$.stage') IN ('published','publication_published','refresh_applied','refresh_no_change')",(cid,)).fetchone()
  if verified:
   board.call('/issues/'+parent['id']+'/comments',{'body':'Completed through verified continuation '+child['identifier']+'. Original evidence and run history retained.'})
   board.call('/issues/'+parent['id'],{'status':'done'},'PATCH');closed.append(parent.get('identifier'))
 replaced=retire_repeats(tasks,board,config,database);retired={r['id'] for r in replaced}
 rechecks=recheck_blocked([t for t in tasks if t['id'] not in retired],board,config,web,database)
 report={'saved_drafts_recovered':legacy,'dispatched':dispatched,'source_rechecks':rechecks,'blockers_documented':actions,'original_tasks_reconciled':closed,'older_repeats_closed':replaced,'unchanged_blind_retries':False}
 return finish(issue,database,'reliability_round',report,'Recovery policies checked. Actionable blockers: '+str(len(actions))+'. No unchanged blind replay was requested.')

def subject(config,task):
 """What a blocked task is about, for the kinds that are repeated on purpose; None for every other task."""
 workflow=catalog.field(task,'Factory workflow');brand=config['projects'].get(task.get('projectId'))
 if workflow=='refresh_provider' and brand=='ClassScout':value=catalog.field(task,'Catalog provider')
 elif not workflow and brand=='ClassScout' and catalog.field(task,'Draft reference'):value=catalog.field(task,'Publication name').casefold()
 else:return None
 return (task['projectId'],workflow,value) if value else None

def awaited(database,task):
 """Something still points at this task: an open packet, a search that resumes it, or a queued successor."""
 if unresolved(database,task):return True
 with database() as db:
  for table,column,states in [('search_jobs','parent_publication',"'queued','running','delivery_pending'"),('company_dispatch','source_issue',"'queued'"),('autonomous_recovery','source_issue',"'queued','creating','delivered'"),('packet_renewals','source_issue',"'queued','creating'")]:
   if db.execute('SELECT 1 FROM sqlite_master WHERE name=?',(table,)).fetchone() and db.execute('SELECT 1 FROM '+table+' WHERE '+column+'=? AND status IN ('+states+')',(task['id'],)).fetchone():return True
 return False

def retire_repeats(tasks,board,config,database,limit=10):
 """A periodic repeat of a held check is useful, but only its newest task needs to stay open."""
 groups={};closed=[];tried=0
 for task in tasks:
  # Paperclip lets an agent close a held task only while an agent owns it, not after it went to the reviewer.
  key=subject(config,task) if task['status']=='blocked' and task.get('assigneeAgentId') else None
  if key:groups.setdefault(key,[]).append(task)
 for group in groups.values():
  group.sort(key=lambda t:(t.get('createdAt') or '',t['id']));newest=group[-1]
  for task in group[:-1]:
   if tried>=limit:return closed
   if awaited(database,task):continue
   tried+=1
   try:
    # The list may be minutes old: both tasks must still be held, unchanged and without a run.
    fresh=board.call('/issues/'+task['id']);kept=board.call('/issues/'+newest['id'])
    if any(not listed(config,x) or x.get('status')!='blocked' or not x.get('assigneeAgentId') or x.get('executionRunId') or x.get('checkoutRunId') or subject(config,x)!=subject(config,newest) for x in (fresh,kept)):continue
    board.call('/issues/'+task['id'],{'status':'cancelled'},'PATCH')
    closed.append({'id':task['id'],'task':task.get('identifier'),'kept':newest.get('identifier')})
   except (RuntimeError,OSError) as error:print('Older repeat not closed: '+str(task.get('identifier'))+': '+str(error)[:200],file=sys.stderr,flush=True)
 return closed

def recheck_blocked(tasks,board,config,web,database):
 results=[]
 with database() as db:
  checked={r['issue_id']:r['checked_at'] for r in db.execute('SELECT issue_id,checked_at FROM blocker_sources')}
  due={r['issue_id']:r['next_at'] for r in db.execute('SELECT issue_id,next_at FROM company_blockers')}
 for task in sorted([t for t in tasks if t['status']=='blocked'],key=lambda t:(checked.get(t['id'],0),due.get(t['id'],0))):
  if len(results)>=2:break
  with database() as db:
   policy=db.execute('SELECT * FROM company_blockers WHERE issue_id=?',(task['id'],)).fetchone()
   baseline=db.execute('SELECT * FROM blocker_sources WHERE issue_id=?',(task['id'],)).fetchone()
  if not policy or policy['category']=='write_verification' or unresolved(database,task):continue
  if time.time()<policy['next_at'] or policy['attempts']>=3:continue
  urls=re.findall(r'https://[^\s<>\]\)"`]+',task.get('description') or '')
  if not urls:continue
  try:
   pages=evidence.crawl(urls[0].rstrip('.,;'),web,maximum=3)
   if not pages:raise ValueError('No current official source')
   source_hash=publishing.sha(sorted((p['url'],p['sha256'],json.dumps(p.get('structured',[]),sort_keys=True),json.dumps(p.get('metadata',{}),sort_keys=True)) for p in pages));changed=bool(baseline and source_hash!=baseline['source_hash'])
   if changed:
    # Only source-backed factory work is eligible; untouched policy/receipt holds stay blocked.
    workflow=catalog.field(task,'Factory workflow')
    if catalog.field(task,'Draft reference') and catalog.field(task,'Publication name'):agent=role(config,'publication')
    elif workflow in {'source_research','source_quality'}:agent=role(config,'research' if workflow=='source_research' else 'quality')
    elif workflow=='engine_candidate' and config['projects'].get(task.get('projectId')) in {'Racket Land','Sportolok'}:agent=role(config,'support')
    else:agent=None
    if agent:
     child=board.call('/companies/'+config['company_id']+'/issues',{'idempotencyKey':'changed-evidence-'+task['id']+'-'+source_hash,'title':'Recover changed evidence: '+task['title'][:110],'projectId':task['projectId'],'description':(task.get('description') or '')+'\nRecovery of: '+task['id'],'status':'todo','assigneeAgentId':agent,'reviewPolicy':'anyone'})
     with database() as db:db.execute('UPDATE company_blockers SET attempts=attempts+1,last_progress=?,continuation_id=? WHERE issue_id=?',(time.time(),child['id'],task['id']))
   with database() as db:
    db.execute('INSERT INTO blocker_sources VALUES(?,?,?) ON CONFLICT(issue_id) DO UPDATE SET source_hash=excluded.source_hash,checked_at=excluded.checked_at',(task['id'],source_hash,time.time()))
    attempts=policy['attempts']+int(changed)
    db.execute('UPDATE company_blockers SET next_at=? WHERE issue_id=?',(time.time()+[86400,2*86400,7*86400][min(attempts,2)],task['id']))
   results.append({'task':task.get('identifier'),'source_changed':changed,'baseline_recorded':not baseline})
  except Exception as error:
   with database() as db:db.execute('UPDATE company_blockers SET next_at=? WHERE issue_id=?',(time.time()+86400,task['id']))
   results.append({'task':task.get('identifier'),'status':'source_unavailable','category':type(error).__name__})
 return results

def freshness(issue,board,config,web,database,client=None):
 initialize(database);client=client or catalog.Catalog();now=time.time()
 with database() as db:
  rows=[dict(r) for r in db.execute('SELECT c.* FROM catalog_checks c LEFT JOIN freshness_checks f ON c.provider_id=f.provider_id WHERE f.checked_at IS NULL OR f.checked_at<? ORDER BY coalesce(f.checked_at,0),c.checked_at LIMIT 3',(now-86400,))]
 results=[]
 for stored in rows:
  id=stored['provider_id']
  try:
   row=client.get(id)
   if row['owner_managed']:
    result={'provider_id':id,'status':'owner_managed'}
    with database() as db:db.execute('INSERT INTO freshness_checks VALUES(?,?,?,?) ON CONFLICT(provider_id) DO UPDATE SET checked_at=excluded.checked_at,result_json=excluded.result_json',(id,now,'',json.dumps(result)))
    results.append(result);continue
   program_urls=[]
   with database() as db:
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='publication_packets'").fetchone():
     for packet in db.execute("SELECT proof_json FROM publication_packets WHERE status='published'"):
      proof=json.loads(packet[0]);normalized=proof.get('normalized',{})
      if publishing.norm(normalized.get('title'))==publishing.norm(row['name']) and evidence.address_matches(row.get('address'),normalized.get('addressRaw','')):program_urls.extend(v['url'] for v in proof.get('sources',[]) if evidence.host(v['url'])==evidence.host(row['website']))
   pages=evidence.crawl(row['website'],web,extra=list(dict.fromkeys(program_urls))[:3],maximum=4)
   if not pages:raise ValueError('No accessible official pages')
   signature=publishing.sha(sorted((p['url'],p['sha256']) for p in pages))
   with database() as db:prior=db.execute('SELECT * FROM freshness_checks WHERE provider_id=?',(id,)).fetchone()
   changed=bool(prior and prior['source_hash'] and prior['source_hash']!=signature)
   result={'provider_id':id,'status':'changed' if changed else 'baseline_recorded' if not prior else 'unchanged','sources':[{'url':p['url'],'sha256':p['sha256']} for p in pages],'checked_at':now}
   if changed:
    # Existing refresh adapter safely updates contacts and supported descriptions. Program changes remain explicit review findings.
    child=board.call('/companies/'+config['company_id']+'/issues',{'idempotencyKey':'freshness-'+id+'-'+signature,'title':'Recheck changed official content: '+row['name'][:100],'projectId':project(config,'ClassScout'),'status':'todo','assigneeAgentId':role(config,'research'),'reviewPolicy':'anyone','description':'Factory workflow: source_research\nCatalog provider: '+id+'\nFreshness source hash: '+signature+'\n\n'+pages[0]['url']+'\n\nCheck exact branch and current contacts/content. Program prices and schedules require their canonical program contract; never overwrite them via contact fields.'})
    result['task']=child['identifier']
   with database() as db:db.execute('INSERT INTO freshness_checks VALUES(?,?,?,?) ON CONFLICT(provider_id) DO UPDATE SET checked_at=excluded.checked_at,source_hash=excluded.source_hash,result_json=excluded.result_json',(id,now,signature,json.dumps(result)))
  except Exception as error:
   result={'provider_id':id,'status':'source_unavailable','error_category':type(error).__name__}
   with database() as db:
    previous=db.execute('SELECT source_hash FROM freshness_checks WHERE provider_id=?',(id,)).fetchone()
    db.execute('INSERT INTO freshness_checks VALUES(?,?,?,?) ON CONFLICT(provider_id) DO UPDATE SET checked_at=excluded.checked_at,result_json=excluded.result_json',(id,now,previous[0] if previous else '',json.dumps(result)))
  results.append(result)
 # Scan dated published evidence for expired camps without silently deleting public data.
 expired=[]
 with database() as db:
  if db.execute("SELECT 1 FROM sqlite_master WHERE name='publication_packets'").fetchone():
   for p in db.execute("SELECT issue_id,proof_json FROM publication_packets WHERE status='published'"):
    proof=json.loads(p['proof_json']);ends=[v['endDate'] for v in proof.get('schedules',[]) if v.get('endDate')]
    if ends and max(ends)<datetime.datetime.now(datetime.timezone.utc).date().isoformat():expired.append(p['issue_id'])
 report={'checked':results,'expired_camp_issues':expired,'program_price_schedule_updates':'Held for program-specific canonical revalidation; not written through contact patches.'}
 return finish(issue,database,'freshness_round',report,'Official-source freshness check completed for '+str(len(results))+' providers. Changed evidence uses the existing independent research, quality and update gates.')

def knowledge(issue,board,config,web,database,client=None):
 import support
 initialize(database);client=client or catalog.Catalog();now=time.time()
 with database() as db:rows=[dict(r) for r in db.execute('SELECT c.provider_id FROM catalog_checks c LEFT JOIN (SELECT provider_id,max(verified_at) AS verified_at FROM support_knowledge GROUP BY provider_id) k ON c.provider_id=k.provider_id WHERE k.verified_at IS NULL OR k.verified_at<? ORDER BY coalesce(k.verified_at,0),c.checked_at DESC LIMIT 3',(now-86400,))]
 ready=0;missing=0
 for r in rows:
  id=r['provider_id']
  try:
   row=client.get(id);page,facts,branch=evidence.branch_page(row,row['website'],[],web)
   for topic,question in [('contact','What is the phone and email?'),('address','Where is the address?'),('website','What is the official website?')]:
    response=support.answer(question,row,page,facts);response.update(provider_name=row['name'],source_url=page['url'],source_sha256=page['sha256'],delivered_to_customer=False)
    status='missing_evidence' if response['needs_human'] else 'ready';ready+=status=='ready';missing+=status!='ready'
    with database() as db:db.execute('INSERT INTO support_knowledge VALUES(?,?,?,?,?,?) ON CONFLICT(provider_id,topic) DO UPDATE SET status=excluded.status,answer_json=excluded.answer_json,verified_at=excluded.verified_at,expires_at=excluded.expires_at',(id,topic,status,json.dumps(response),now,now+86400))
  except Exception:
   # Do not let an old answer remain usable after failed revalidation.
   with database() as db:db.execute("UPDATE support_knowledge SET status='source_unavailable',expires_at=? WHERE provider_id=?",(now,id));db.execute('INSERT INTO support_knowledge VALUES(?,?,?,?,?,?) ON CONFLICT(provider_id,topic) DO UPDATE SET verified_at=excluded.verified_at,expires_at=excluded.expires_at', (id,'source','source_unavailable','{}',now,now+86400))
   missing+=1
 with database() as db:unanswered=sum(bool(json.loads(r[0]).get('needs_human')) for r in db.execute("SELECT result_json FROM workflow_reports WHERE kind='support_answer'"))
 report={'unanswered_support_cases':unanswered,'providers_checked':len(rows),'ready_answers':ready,'missing_evidence':missing,'customer_messages_sent':0,'expires_after_hours':24}
 return finish(issue,database,'knowledge_round',report,'Support knowledge refreshed: '+str(ready)+' source-grounded reusable answers; '+str(missing)+' gaps. No customer reply was sent.')

def finish(issue,database,kind,report,text):
 catalog.save_report(database,issue,kind,report)
 return {'stage':kind+'_completed','entities':[],'final_status':'done','automatic_progress':True,'markdown':'## Company operations\n\n'+text,'report':report}

def run(issue,board,config,web,database,execution):
 kind=catalog.field(issue,'Factory workflow');brand=config['projects'].get(issue.get('projectId'))
 if not config.get('reliability_enabled'):raise ValueError('Company improvements are disabled')
 if kind in {'freshness_round','knowledge_round'} and brand!='ClassScout':raise ValueError('ClassScout source workflows require the ClassScout project')
 return {'reliability_round':reliability,'freshness_round':freshness,'knowledge_round':knowledge}[kind](issue,board,config,web,database)


def queue_dispatch(database,key,source,body):
 initialize(database)
 signature=publishing.sha({'description':source.get('description'),'title':source['title'],'project':source['projectId']})
 body={k:v for k,v in body.items() if k!='parentId'}
 with database() as db:db.execute('INSERT OR IGNORE INTO company_dispatch VALUES(?,?,?,?,?,?,?,?)',(key,source['id'],signature,json.dumps(body),'queued',None,0,0))
 return key

def dispatch_pending(board,config,database,limit=3):
 reconcile_focused_receipts(board,config,database)
 results=[]
 with database() as db:requests=[dict(r) for r in db.execute("SELECT * FROM company_dispatch WHERE status='queued' AND next_at<=? ORDER BY next_at,rowid LIMIT ?",(time.time(),min(10,max(1,int(limit)))))]
 for request in requests:
  try:
   source=board.call('/issues/'+request['source_issue']);body=json.loads(request['payload_json']);current=publishing.sha({'description':source.get('description'),'title':source['title'],'project':source['projectId']})
   if current!=request['input_hash'] or source.get('companyId')!=config['company_id'] or config['projects'].get(source.get('projectId')) not in {'ClassScout','Racket Land','Sportolok'} or source.get('status')=='cancelled' or unresolved(database,source):
    with database() as db:db.execute("UPDATE company_dispatch SET status='cancelled' WHERE request_key=?",(request['request_key'],))
    continue
   if body.get('assigneeAgentId') not in {k for k,v in config['agents'].items() if v['role'] in {'publication','search','quality','support','research'}} or body.get('projectId')!=source['projectId'] or body.get('status')!='todo' or 'parentId' in body:raise ValueError('Invalid company dispatch request')
   if config['agents'].get(body.get('assigneeAgentId'),{}).get('role')=='research' and (catalog.field(body,'Factory workflow')!='source_research' or config['projects'].get(source['projectId'])!='ClassScout'):raise ValueError('Unsupported focused research request')
   if config['agents'].get(body.get('assigneeAgentId'),{}).get('role')=='support' and (catalog.field(body,'Factory workflow')!='engine_candidate' or config['projects'].get(source['projectId']) not in {'Racket Land','Sportolok'}):raise ValueError('Unsupported engine coordination request')
   body.setdefault('idempotencyKey',request['request_key'])
   child=board.call('/companies/'+config['company_id']+'/issues',body)
   with database() as db:
    db.execute("UPDATE company_dispatch SET status='delivered',target_issue=? WHERE request_key=?",(child['id'],request['request_key']))
    # Update the source search receipt with the actual continuation reference.
    for job in db.execute("SELECT issue_id,outcome_json FROM search_jobs WHERE parent_publication=?",(source['id'],)).fetchall():
     outcome=json.loads(job['outcome_json'])
     if outcome.get('continuation_request')==request['request_key']:
      outcome.update(continuation_id=child['id'],publication_resumed=child['identifier']);db.execute('UPDATE search_jobs SET outcome_json=? WHERE issue_id=?',(json.dumps(outcome),job['issue_id']))
   results.append(child['identifier'])
  except Exception:
   attempts=request['attempts']+1
   with database() as db:db.execute('UPDATE company_dispatch SET attempts=?,next_at=?,status=? WHERE request_key=?',(attempts,time.time()+[60,300,900][min(attempts-1,2)],'needs_attention' if attempts>=3 else 'queued',request['request_key']))
 return results


def reconcile_focused_receipts(board,config,database):
 """Repair old title-dedup collisions only for read-only focused research; retain the incorrect receipt as evidence."""
 initialize(database)
 with database() as db:rows=[dict(r) for r in db.execute("SELECT * FROM company_dispatch WHERE request_key LIKE 'focused-evidence-%' AND status='delivered' AND next_at<=? ORDER BY next_at,rowid LIMIT 4",(time.time(),))]
 for row in rows:
  try:
   body=json.loads(row['payload_json']);target=board.call('/issues/'+row['target_issue']);expected=publishing.sha({'project':body['projectId'],'description':body['description']});actual=publishing.sha({'project':target.get('projectId'),'description':target.get('description')})
   outcome='matched' if expected==actual and target.get('companyId')==config['company_id'] else 'mismatch'
   with database() as db:
    values=(row['request_key'],row['target_issue'],expected,actual,outcome,time.time())
    db.execute('INSERT OR IGNORE INTO handoff_receipt_history VALUES(?,?,?,?,?,?)',values)
    db.execute('INSERT OR REPLACE INTO handoff_receipt_checks VALUES(?,?,?,?,?,?)',values)
   if outcome=='matched':
    with database() as db:db.execute('UPDATE company_dispatch SET next_at=? WHERE request_key=?',(time.time()+86400,row['request_key']))
    continue
   source=board.call('/issues/'+row['source_issue']);signature=publishing.sha({'description':source.get('description'),'title':source['title'],'project':source['projectId']})
   # A different root identifies the native title collision; an owner edit inside the correct task stays held.
   safe=(source.get('companyId')==config['company_id'] and source.get('projectId')==body['projectId'] and source.get('status')!='cancelled' and signature==row['input_hash'] and not unresolved(database,source) and target.get('companyId')==config['company_id'] and catalog.field(target,'Evidence followup root')!=catalog.field(body,'Evidence followup root') and catalog.field(body,'Factory workflow')=='source_research' and not body['idempotencyKey'].endswith('-intent-v2'))
   if safe:
    body['idempotencyKey']=row['request_key']+'-intent-v2';body['allowDuplicate']=True
    with database() as db:db.execute("UPDATE company_dispatch SET payload_json=?,status='queued',target_issue=NULL,attempts=0,next_at=0 WHERE request_key=?",(json.dumps(body),row['request_key']))
   else:
    with database() as db:db.execute("UPDATE company_dispatch SET status='needs_attention' WHERE request_key=?",(row['request_key'],))
  except Exception:
   attempts=row['attempts']+1
   with database() as db:db.execute('UPDATE company_dispatch SET attempts=?,next_at=?,status=? WHERE request_key=?',(attempts,time.time()+300,'needs_attention' if attempts>=3 else 'delivered',row['request_key']))
