"""Revision-bound queue progress and conservative retry state."""
import json,time
import publishing


def initialize(database):
 with database() as db:
  db.execute('CREATE TABLE IF NOT EXISTS delivery_progress(entity_id TEXT PRIMARY KEY,revision TEXT,target_issue TEXT,status TEXT,checked_at REAL)')
  db.execute('CREATE TABLE IF NOT EXISTS program_retry(provider_id TEXT PRIMARY KEY,baseline TEXT,outcome TEXT,next_at REAL)')
  db.execute('CREATE TABLE IF NOT EXISTS search_queue_wakes(issue_id TEXT PRIMARY KEY,woken_at REAL)')


def revision(row,facts):
 return publishing.sha({'source':row['source_url'],'name':row['name'],'facts':sorted(set(tuple(f[:3]) for f in facts))})


def record(database,row,facts,target,status):
 initialize(database)
 with database() as db:db.execute('INSERT INTO delivery_progress VALUES(?,?,?,?,?) ON CONFLICT(entity_id) DO UPDATE SET revision=excluded.revision,target_issue=excluded.target_issue,status=excluded.status,checked_at=excluded.checked_at',(row['id'],revision(row,facts),target,status,time.time()))


def reconcile(board,config,database):
 initialize(database)
 with database() as db:rows=[dict(r) for r in db.execute('SELECT * FROM delivery_progress WHERE checked_at<? ORDER BY checked_at LIMIT 2',(time.time()-3600,))]
 for row in rows:
  target=board.call('/issues/'+row['target_issue'])
  if target.get('companyId')!=config['company_id']:continue
  with database() as db:db.execute('UPDATE delivery_progress SET status=?,checked_at=? WHERE entity_id=?',(target['status'],time.time(),row['entity_id']))


def current(database,row):
 with database() as db:
  old=db.execute('SELECT * FROM delivery_progress WHERE entity_id=?',(row['id'],)).fetchone()
  facts=[tuple(r) for r in db.execute('SELECT field,value,quote,source_id FROM facts WHERE entity_id=? ORDER BY field',(row['id'],))]
 if not old:return False
 semantic=revision(row,facts)
 legacy=publishing.sha({'source':row['source_url'],'name':row['name'],'facts':facts})
 if old['revision']==legacy and old['revision']!=semantic:
  with database() as db:db.execute('UPDATE delivery_progress SET revision=? WHERE entity_id=? AND revision=?',(semantic,row['id'],legacy))
 return old['revision'] in {semantic,legacy}



def remember_linked_entities(database):
 """Known handoffs affect priority, never completion or write eligibility."""
 with database() as db:
  db.execute('CREATE TABLE IF NOT EXISTS delivery_known_links(entity_id TEXT PRIMARY KEY)')
  db.execute("""INSERT OR IGNORE INTO delivery_known_links(entity_id)
   SELECT DISTINCT j.value FROM pipeline_links p JOIN runs r ON r.issue_id=p.source_issue
   JOIN json_each(CASE WHEN json_valid(r.result) THEN r.result ELSE '{}' END,'$.entities') j
   WHERE p.kind IN ('prepare_listing','refresh_provider','existing_publication') AND j.type='text'""")

def program_baseline(row):
 return publishing.sha({k:row.get(k) for k in ('id','website','recurringPrograms','ownerManagedAt','claimStatus')})


def program_result(database,row,outcome):
 initialize(database)
 delay={'no_supported_change':3*86400,'source_unavailable':21600}.get(outcome,86400)
 with database() as db:db.execute('INSERT INTO program_retry VALUES(?,?,?,?) ON CONFLICT(provider_id) DO UPDATE SET baseline=excluded.baseline,outcome=excluded.outcome,next_at=excluded.next_at',(row['id'],program_baseline(row),outcome,time.time()+delay))


def program_due(database,row):
 initialize(database)
 with database() as db:old=db.execute('SELECT baseline,next_at FROM program_retry WHERE provider_id=?',(row['id'],)).fetchone()
 return not old or old['baseline']!=program_baseline(row) or old['next_at']<=time.time()


def search_recovery(board,config,database):
 """Reconcile stale queue entries and wake one existing unstarted native task."""
 initialize(database)
 with database() as db:rows=[dict(r) for r in db.execute("SELECT * FROM search_jobs WHERE status='queued' AND updated_at<? ORDER BY updated_at LIMIT 5",(time.time()-3600,))]
 result=[]
 for row in rows:
  issue=board.call('/issues/'+row['issue_id'])
  if issue.get('companyId')!=config['company_id']:continue
  if issue['status'] in {'done','cancelled'}:
   with database() as db:db.execute("UPDATE search_jobs SET status='cancelled',error=?,updated_at=? WHERE issue_id=?",('Native task already terminal; retained without search replay',time.time(),row['issue_id']))
   result.append({'issue':row['issue_id'],'state':'native-terminal'});continue
  if issue['status'] in {'blocked','in_review'}:
   with database() as db:db.execute("UPDATE search_jobs SET status='needs_attention',error=?,updated_at=? WHERE issue_id=?",('Native review hold retained; no automatic search execution',time.time(),row['issue_id']))
   result.append({'issue':row['issue_id'],'state':'native-review-hold'});continue
  if issue['status'] not in {'todo','backlog'}:continue
  if config.get('agents',{}).get(issue.get('assigneeAgentId'),{}).get('role')!='search':continue
  with database() as db:old=db.execute('SELECT woken_at FROM search_queue_wakes WHERE issue_id=?',(row['issue_id'],)).fetchone()
  if old and old[0]>time.time()-3600:continue
  policy=dict(issue.get('executionPolicy') or {})
  policy['monitor']={'nextCheckAt':__import__('datetime').datetime.fromtimestamp(time.time()+60,__import__('datetime').timezone.utc).isoformat(),'serviceName':'factory-search-queue','notes':'Resume existing queued search through normal budget and execution gates.'}
  board.call('/issues/'+row['issue_id'],{'executionPolicy':policy},'PATCH')
  with database() as db:db.execute('INSERT INTO search_queue_wakes VALUES(?,?) ON CONFLICT(issue_id) DO UPDATE SET woken_at=excluded.woken_at',(row['issue_id'],time.time()))
  result.append({'issue':row['issue_id'],'state':'wake-requested'});break
 return result
