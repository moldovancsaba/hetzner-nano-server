"""Tests for the New York publish rules: borough and neighborhood from the verified street address (never a guess, each
address looked up once), a page title cut to the website's own name, and a provider ClassScout already lists going to the
existing-listing check. No test reaches the network."""
import pathlib,tempfile,unittest
from unittest.mock import Mock,patch
import area,growth,pipeline,publishing,worker,test_publishing

VOCABULARY={'Brooklyn':['Carroll Gardens','Gowanus'],'Manhattan':['Chelsea','Tribeca'],'Bronx':['Riverdale']}

def result(**address):return [{'address':{'house_number':'94','county':'Kings County','postcode':'11231','neighbourhood':'Carroll Gardens',**address}}]

class AreaTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.state=patch.object(worker,'STATE',pathlib.Path(self.tmp.name));self.state.start();worker.initialize()
 def tearDown(self):self.state.stop();self.tmp.cleanup()

 def test_borough_follows_from_the_zip_code_or_the_named_borough(self):
  for address,borough in [('94 Luquer St, Brooklyn, NY 11231','Brooklyn'),('120 Warren Street New York, NY 10007','Manhattan'),('67-09 108th Street, Forest Hills, NY 11375','Queens'),
    ('1466 Manor Road, Staten Island, NY','Staten Island'),('1621 Crosby Avenue, Bronx NY','Bronx'),('10010 Queens Boulevard',None),('350 Fort Washington Avenue',None),('94 Luquer St',None)]:
   self.assertEqual(area.borough_of(address),borough,address)
  for address,away in [('137 Touraine Ave, Port Chester, NY 10573',True),('22 North Front St., New Paltz NY 12561',True),('94 Luquer St, Brooklyn, NY 11231',False),('94 Luquer St',False)]:
   self.assertEqual(area.outside(address),away,address)

 def test_street_drops_suite_and_floor_notes(self):
  self.assertEqual(area.street_of('353 W 48th St 2nd floor, New York, NY 10036'),('353','W 48th St'))
  self.assertEqual(area.street_of('245 8th Avenue #360 | New York | NY | 10011'),('245','8th Avenue'))
  self.assertEqual(area.street_of('218 W 72nd St. Suite 2\nNew York'),('218','W 72nd St'))
  self.assertIsNone(area.street_of('Bronx NY'))

 def test_only_the_same_building_in_the_same_borough_counts(self):
  found=lambda rows:area.match(rows[0],'94','Brooklyn',VOCABULARY['Brooklyn'])
  self.assertEqual(found(result()),'Carroll Gardens')
  self.assertIsNone(found(result(house_number='96')))
  self.assertIsNone(found(result(county='Queens County')))
  self.assertIsNone(found(result(postcode='10007')))
  self.assertIsNone(found(result(neighbourhood='Columbia Waterfront')))
  self.assertEqual(area.match(result(county='New York County',postcode='10011',neighbourhood='Chelsea District')[0],'94','Manhattan',VOCABULARY['Manhattan']),'Chelsea')

 def test_an_address_is_asked_once_and_a_failed_request_is_asked_again(self):
  address='94 Luquer St, Brooklyn, NY 11231';broken=Mock(side_effect=OSError('offline'));working=Mock(return_value=result())
  ask=lambda fetch:area.neighborhood_of(address,'Brooklyn',VOCABULARY['Brooklyn'],worker.database,fetch)
  self.assertIsNone(ask(broken))
  self.assertEqual((ask(working),ask(working)),('Carroll Gardens','Carroll Gardens'))
  working.assert_called_once_with('94 Luquer St, Brooklyn, NY 11231')
  self.assertEqual(area.recorded(worker.database)(address),'Carroll Gardens')
  self.assertIsNone(area.recorded(worker.database)('1 Other Street'))

 def test_an_address_that_names_its_own_neighborhood_needs_no_search(self):
  fetch=Mock()
  found=area.neighborhood_of('94 Luquer St, Carroll Gardens, NY 11231','Brooklyn',VOCABULARY['Brooklyn'],worker.database,fetch)
  self.assertEqual(found,'Carroll Gardens');fetch.assert_not_called()
  self.assertIsNone(area.town_of('94 Gowanus St, Brooklyn, NY 11231',VOCABULARY['Brooklyn']))

 def brief_for(self,address,text,locate,hint='Manhattan',name='Keylab'):
  issue={'description':'Discovery borough: '+hint+'\nDiscovery activity: Music\nDiscovery format: Classes'}
  facts=[{'field':f,'value':v,'quote':v,'url':'https://keylab.example/'} for f,v in [('name',name),('address',address)]]
  return growth.evaluate(issue,{'source_url':'https://keylab.example/'},facts,{'https://keylab.example/':{'text':text}},[],lambda:VOCABULARY,locate)

 def test_the_address_supplies_what_the_page_does_not_name(self):
  address='94 Luquer St, NY 11231';locate=Mock(return_value='Carroll Gardens')
  brief,gaps=self.brief_for(address,'Keylab Music classes. '+address,locate)
  self.assertEqual((brief.get('Borough'),brief.get('Neighborhood'),gaps),('Brooklyn','Carroll Gardens',[]))
  locate.assert_called_once_with(address,'Brooklyn')
  brief,gaps=self.brief_for(address,'Keylab Music classes in Gowanus. '+address,locate)
  self.assertEqual(brief['Neighborhood'],'Gowanus');locate.assert_called_once()

 def test_an_unfound_or_outside_address_still_holds_the_draft(self):
  brief,gaps=self.brief_for('94 Luquer St, NY 11231','Keylab Music classes. 94 Luquer St, NY 11231',Mock(return_value=None))
  self.assertEqual((brief,[f for f,_ in gaps]),({},['neighborhood']))
  locate=Mock();away='137 Touraine Ave, Port Chester, NY 10573'
  brief,gaps=self.brief_for(away,'Keylab Music classes in Manhattan and Tribeca. '+away,locate)
  self.assertEqual((brief,gaps[0][0]),({},'borough'));locate.assert_not_called()

 def test_the_publication_check_accepts_the_same_address_evidence(self):
  helper=test_publishing.PublishingTests();brief=helper.brief();page=helper.page();address='94 Luquer St, NY 11231'
  page['text']=page['text'].replace('94 Luquer St in Carroll Gardens, Brooklyn',address)
  facts=[{'field':'address','value':address,'quote':address}]
  normalized,_=publishing.normalize_sources(brief,[page],facts,lambda a:'Carroll Gardens')
  self.assertEqual((normalized['boroughRaw'],normalized['neighborhoodRaw']),('Brooklyn','Carroll Gardens'))
  with self.assertRaisesRegex(ValueError,'Neighborhood is not supported'):publishing.normalize_sources(brief,[page],facts)
  with self.assertRaisesRegex(ValueError,'Neighborhood is not supported'):publishing.normalize_sources(brief,[page],facts,lambda a:'Gowanus')
  with self.assertRaisesRegex(ValueError,'Borough is not supported'):publishing.normalize_sources({**brief,'Borough':'Queens'},[page],facts,lambda a:'Carroll Gardens')

 def test_the_catalogs_own_name_for_a_small_neighborhood_is_kept(self):
  expected={'title':'Keylab','categoryHint':'Classes','boroughRaw':'Manhattan','neighborhoodRaw':'Lincoln Square','addressRaw':'524 W 59th St'}
  def prepared(neighborhood,borough='Manhattan'):return {'gateResult':{'approved':True},'entityKind':'meetupGroup','resolvedDraft':{'draft':{'name':'Keylab','category':'Classes','borough':borough,'neighborhood':neighborhood,'address':'524 W 59th St'}}}
  listed=lambda borough:['Lincoln Square','Upper West Side']
  proof={'normalized':expected}
  with self.assertRaisesRegex(ValueError,'Only provider'):publishing.completed_body(prepared('Upper West Side'),proof,'issue',listed)
  self.assertEqual(proof['catalog_neighborhood'],'Upper West Side')
  for changed,names in [(prepared('Atlantis'),listed),(prepared('Upper West Side'),None),(prepared('Upper West Side',borough='Queens'),listed)]:
   with self.assertRaisesRegex(ValueError,'changed source-backed'):publishing.completed_body(changed,{'normalized':expected},'issue',names)

 def test_a_page_title_is_cut_only_to_the_websites_own_name(self):
  self.assertEqual(publishing.clean_name('Kids Classes | Keylab Music','https://www.keylabmusic.com/x'),'Keylab Music')
  self.assertEqual(publishing.clean_name('Home | Our Programs','https://keylab.org/'),'Home | Our Programs')
  self.assertEqual(publishing.clean_name('Keylab','https://keylab.org/'),'Keylab')

 def test_a_listed_provider_goes_to_the_existing_listing_check(self):
  entity='a'*32
  with worker.database() as db:
   db.execute('INSERT INTO entities VALUES(?,?,?,?,?,?,?)',(entity,'ClassScout','https://keylab.example/','Keylab','ready_for_human_review','research','2026-01-01'))
  board=Mock();board.call.return_value={'id':'refresh','identifier':'NAR-R','status':'todo'}
  config={'company_id':'company','agents':{'p':{'role':'publication'}},'projects':{'project':'ClassScout'},'automatic_quality_gate':{'enabled':True}}
  result=pipeline.existing_listing({'id':'issue','title':'Prepare listing','projectId':'project'},{'Draft reference':entity,'Publication name':'Keylab','urls':['https://keylab.example/']},'prov-keylab',board,config,worker.database)
  body=board.call.call_args.args[1]
  self.assertIn('Factory workflow: refresh_provider',body['description']);self.assertIn('Catalog provider: prov-keylab',body['description'])
  self.assertEqual((result['final_status'],result['automatic_progress']),('done',True));self.assertIn('NAR-R',result['markdown'])

if __name__=='__main__':unittest.main()
