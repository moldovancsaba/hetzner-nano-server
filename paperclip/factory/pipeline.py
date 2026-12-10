"""Idempotent source-to-quality-to-publication handoffs with explicit editorial scope."""
import json,re,time
import candidates,catalog,publishing,quality_gate,delivery_progress

def initialize(database):
 with database() as db:db.execute('CREATE TABLE IF NOT EXISTS pipeline_links(link_key TEXT PRIMARY KEY,kind TEXT,source_issue TEXT,target_issue TEXT,target_identifier TEXT,created_at REAL)')
def prefix(issue):return '[Factory test] ' if issue['title'].startswith('[Factory test]') else ''
def metadata(issue):
 lines=[]
 for name in ['Catalog provider','Publication name','Borough','Neighborhood','Format','Activity','Discovery borough','Discovery activity','Discovery campaign','Discovery format','Evidence followup root']:
  value=catalog.field(issue,name)
  if value:lines.append(name+': '+value)
 return '\n'.join(lines)
def after_research(issue,result,board,config,database):
 if not config.get('operational_workflows_enabled'):return
 initialize(database);agent=next(k for k,v in config['agents'].items() if v['role']=='quality')
 for entity in result.get('entities',[]):
  with database() as db:source=db.execute('SELECT source_url FROM entities WHERE id=?',(entity,)).fetchone();facts=[tuple(r) for r in db.execute('SELECT field,value,quote,source_id FROM facts WHERE entity_id=? ORDER BY field',(entity,))]
  if not source:continue
  key='quality-'+publishing.sha({'entity':entity,'facts':facts,'research_issue':issue['id']})
  body={'idempotencyKey':key,'title':prefix(issue)+'Verify source evidence: '+issue['title'].removeprefix('[Factory test] ')[:125],'projectId':issue['projectId'],'parentId':issue['id'],'status':'todo','assigneeAgentId':agent,'reviewPolicy':'human_only','description':'Factory workflow: source_quality\nDraft reference: '+entity+'\n'+metadata(issue)+'\n\nRe-fetch and verify retained quotes and physical identity. Approved contacts and complete editorial briefs can advance to publication review. Unknown facts stay unknown.'}
  if config.get('reliability_enabled'):
   from company_ops import queue_dispatch
   queue_dispatch(database,key,issue,body)
   continue
  child=board.call('/companies/'+config['company_id']+'/issues',body)
  with database() as db:db.execute('INSERT OR IGNORE INTO pipeline_links VALUES(?,?,?,?,?,?)',(key,'quality',issue['id'],child['id'],child['identifier'],time.time()))

 if result.get('entities') and quality_gate.enabled(config,issue):result.update(final_status='done',automatic_progress=True)

def advance(issue,entity,board,config,database,web=None,role='publication'):
 initialize(database);provider=catalog.field(issue,'Catalog provider');editorial=metadata(issue)

 with database() as db:
  row=db.execute('SELECT * FROM entities WHERE id=?',(entity,)).fetchone()
  if not row or row['brand']!='ClassScout' or row['status']!='ready_for_human_review':return None
  facts=[tuple(r) for r in db.execute('SELECT field,value,quote,source_id FROM facts WHERE entity_id=? ORDER BY field',(entity,))]
 delivery_progress.initialize(database)
 if delivery_progress.current(database,row):
  with database() as db:progress=db.execute('SELECT target_issue FROM delivery_progress WHERE entity_id=?',(entity,)).fetchone()
  target=board.call('/issues/'+progress['target_issue'])
  if target.get('companyId')!=config['company_id'] or target.get('projectId')!=issue['projectId']:raise ValueError('Linked native task scope changed; recovery held')
  delivery_progress.record(database,row,facts,target['id'],target['status'])
  return {**target,'already_linked':True}
 if not provider and not all(catalog.field(issue,k) for k in ['Publication name','Borough','Neighborhood','Format','Activity']):
  if not config.get('growth_mode',{}).get('enabled'):return None
  import growth
  from net import PublicWeb
  try:brief=growth.infer(issue,dict(row),database,web or PublicWeb(),config,role)
  except Exception:brief={}
  if not brief:return None
  issue={**issue,'description':(issue.get('description') or '')+'\n'+'\n'.join(k+': '+v for k,v in brief.items())};editorial=metadata(issue);provider=catalog.field(issue,'Catalog provider')
 kind='refresh_provider' if provider else 'prepare_listing';key='advance-'+publishing.sha({'kind':kind,'entity':entity,'metadata':editorial,'facts':facts,'verified_at':row['updated_at']})
 with database() as db:old=db.execute('SELECT target_issue,target_identifier FROM pipeline_links WHERE link_key=?',(key,)).fetchone()
 if old:
  target=board.call('/issues/'+old[0])
  delivery_progress.record(database,row,facts,old[0],target['status'])
  return {'id':old[0],'identifier':old[1],'already_linked':True}
 if provider:catalog.clean_id(provider)
 import growth
 note=None if provider else growth.brief_note(database,entity)
 sources=[row['source_url']]
 if not provider:
  with database() as db:report=db.execute('SELECT result_json FROM commissioning_checks WHERE entity_id=?',(entity,)).fetchone() if db.execute("SELECT 1 FROM sqlite_master WHERE name='commissioning_checks'").fetchone() else None
  if report:
   import evidence
   checked=json.loads(report[0])
   if checked.get('brief'):sources += [p['url'] for p in checked.get('focused_pages',[]) if evidence.host(p['url'])==evidence.host(row['source_url'])]
 description=('Factory workflow: refresh_provider\n' if provider else '')+'Draft reference: '+entity+'\n'+editorial+'\n\n'+'\n'.join(list(dict.fromkeys(sources))[:4])+('\n\n'+note if note else '')
 if not provider:
  # Reuse unresolved packets; expired unsubmitted packets are renewed by the scheduled coordinator.
  with database() as db:
   table=db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='publication_packets'").fetchone()
   packets=db.execute("SELECT issue_id,proof_json FROM publication_packets WHERE status IN ('prepared','awaiting_approval','publishing','uncertain','partial')").fetchall() if table else []
  for p in packets:
   proof=json.loads(p['proof_json']);sources=proof.get('sources',[])
   if any(s.get('url')==row['source_url'] for s in sources):
    normalized=proof.get('normalized',{});wanted={'title':catalog.field(issue,'Publication name'),'boroughRaw':catalog.field(issue,'Borough'),'neighborhoodRaw':catalog.field(issue,'Neighborhood'),'categoryHint':catalog.field(issue,'Format')}
    if any(publishing.norm(normalized.get(k))!=publishing.norm(v) for k,v in wanted.items()):raise ValueError('An unresolved publication uses this source with a different editorial brief; review it before creating another packet')
    if publishing.norm(catalog.field(issue,'Activity')) not in [publishing.norm(v) for v in normalized.get('activityTypesRaw',[])]:raise ValueError('An unresolved publication has a different activity brief; review the existing packet first')
    existing=board.call('/issues/'+p['issue_id'])
    if quality_gate.enabled(config,issue) and existing.get('status') in {'in_review','blocked'}:
     publisher=next(k for k,v in config['agents'].items() if v['role']=='publication')
     existing=board.call('/issues/'+p['issue_id'],{'status':'todo','assigneeAgentId':publisher,'assigneeUserId':None},'PATCH')
    with database() as db:db.execute('INSERT OR IGNORE INTO pipeline_links VALUES(?,?,?,?,?,?)',(key,'existing_publication',issue['id'],existing['id'],existing['identifier'],time.time()))
    return {'id':existing['id'],'identifier':existing['identifier']}
 publisher=next(k for k,v in config['agents'].items() if v['role']=='publication')
 child=board.call('/companies/'+config['company_id']+'/issues',{'idempotencyKey':key,'title':prefix(issue)+('Review contact refresh: ' if provider else 'Prepare listing: ')+row['name'][:125],'projectId':issue['projectId'],'parentId':issue['id'],'description':description,'status':'todo','assigneeAgentId':publisher,'reviewPolicy':'human_only'})
 with database() as db:db.execute('INSERT OR IGNORE INTO pipeline_links VALUES(?,?,?,?,?,?)',(key,kind,issue['id'],child['id'],child['identifier'],time.time()))
 delivery_progress.record(database,row,facts,child['id'],child.get('status','todo'))
 return child

def existing_listing(issue,brief,provider,board,config,database):
 """The catalog already holds this provider: send its pages to the existing-listing review instead of adding it twice."""
 initialize(database);entity=brief['Draft reference'];provider=catalog.clean_id(provider)
 publisher=next(k for k,v in config['agents'].items() if v['role']=='publication')
 key='existing-listing-'+publishing.sha({'provider':provider,'entity':entity})
 description='Factory workflow: refresh_provider\nDraft reference: '+entity+'\nCatalog provider: '+provider+'\n\n'+'\n'.join(brief['urls'][:4])
 child=board.call('/companies/'+config['company_id']+'/issues',{'idempotencyKey':key,'title':prefix(issue)+'Review contact refresh: '+brief['Publication name'][:125],'projectId':issue['projectId'],'parentId':issue['id'],'description':description,'status':'todo','assigneeAgentId':publisher,'reviewPolicy':'human_only'})
 with database() as db:
  db.execute('INSERT OR IGNORE INTO pipeline_links VALUES(?,?,?,?,?,?)',(key,'refresh_provider',issue['id'],child['id'],child['identifier'],time.time()))
  row=db.execute('SELECT * FROM entities WHERE id=?',(entity,)).fetchone();facts=[tuple(r) for r in db.execute('SELECT field,value,quote,source_id FROM facts WHERE entity_id=? ORDER BY field',(entity,))]
 delivery_progress.record(database,row,facts,child['id'],child.get('status','todo'))
 return {'stage':'existing_listing','entities':[],'markdown':'ClassScout already lists this provider, so nothing new is added. Its pages go to the existing-listing check: '+child['identifier']+'.','final_status':'done','automatic_progress':quality_gate.enabled(config,issue)}

def after_quality(issue,result,board,config,database,web=None):
 if not config.get('operational_workflows_enabled') or catalog.field(issue,'Factory workflow')!='source_quality':return
 status=result.get('review',{}).get('status')
 if status not in {'ready_for_human_review','needs_more_evidence'}:return
 if status=='ready_for_human_review':
  children=[advance(issue,e,board,config,database,web,'quality') for e in result.get('entities',[])];names=[c['identifier'] for c in children if c]
  if names:result['markdown']+='\n\nNext publication/content check: '+', '.join(names)+'. The configured quality policy authorizes eligible writes.'
 # A finished check waits for nobody. The draft and its outcome are in the factory ledger, which picks a failed draft up again
 # (evidence rechecks) and a passed one for publication. Left in review, these tasks only pile up on the board.
 if quality_gate.enabled(config,issue):result.update(final_status='done',automatic_progress=True)

def run_queue(issue,board,config,web,database,execution):
 import growth
 initialize(database)
 delivery_progress.reconcile(board,config,database)
 # The five candidates touched longest ago, stamped now: whatever happens to them below, they go to the back of the line.
 delivery_progress.remember_linked_entities(database)
 with database() as db:priority=candidates.take(db,'ready_for_human_review',4,where='AND e.id NOT IN (SELECT entity_id FROM delivery_known_links)')
 entities=[];seen=set()
 for row in priority:
  seen.add(row['id'])
  if not delivery_progress.current(database,row):entities.append(row)
 for _ in range(20):
  if len(entities)>=5:break
  with database() as db:pool=candidates.take(db,'ready_for_human_review',5-len(entities))
  fresh=[row for row in pool if row['id'] not in seen]
  if not fresh:break
  for row in fresh:
   seen.add(row['id'])
   if not delivery_progress.current(database,row):entities.append(row)
   if len(entities)>=5:break
 advanced=[];gaps=[]
 for row in entities[:5]:
  source=board.call('/issues/'+row['issue_id'])
  if '[Factory test]' in source.get('title','') and '[Factory test]' not in issue.get('title',''):continue
  if source['companyId']!=config['company_id'] or source.get('projectId')!=issue['projectId']:continue
  try:
   target=advance(source,row['id'],board,config,database,web)
   if target and not target.get('already_linked'):advanced.append(target['identifier'])
   elif target:continue
   else:
    import evidence
    followup=evidence.queue_focused_research(source,row['id'],board,config,database) if config.get('reliability_enabled') else None
    reason=growth.gap_reason(database,row['id']) or 'Source-backed publication name, borough, neighborhood, format and activity; or an exact existing catalog provider ID.'
    gaps.append({'draft':row['id'],'name':row['name'],'category':evidence.gap_kind(reason),'missing':reason,'focused_research_request':followup})
  except Exception as error:
   # One contradictory brief must not starve all later candidates in this bounded batch.
   gaps.append({'draft':row['id'],'name':row['name'],'category':'preparation_hold','missing':str(error)[:300]})
 catalog.save_report(database,issue,'publication_queue',{'advanced':advanced,'editorial_gaps':gaps})
 from worker import safe
 lines=['## Publication preparation queue','','Ready source drafts checked: '+str(min(5,len(entities)))+'.','Next review tasks: '+(', '.join(dict.fromkeys(advanced)) or 'none')+'.','']
 for gap in gaps:lines.append('- '+safe(gap['name'])+': '+gap['missing']+' Draft: `'+gap['draft']+'`.')
 lines+=['','Complete briefs advance to preparation; existing pending packets are reused. Timetables, child ages, per-class fees and media still pass the canonical ClassScout checks. No approval or publication was performed by this queue scan.']
 return {'stage':'publication_queue_review','entities':[],'markdown':'\n'.join(lines),'final_status':'done'}
