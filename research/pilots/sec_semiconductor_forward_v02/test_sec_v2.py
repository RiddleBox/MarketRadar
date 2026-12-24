import unittest,datetime as dt,json,pathlib,hashlib,collections,importlib.util,sys
from unittest.mock import patch
import sec_capture_v2 as v2
HERE=pathlib.Path(__file__).parent
V1=HERE.parent/'market-radar-sec-chain-20261224'
spec=importlib.util.spec_from_file_location('frozen_v1',V1/'sec_capture.py')
v1=importlib.util.module_from_spec(spec);spec.loader.exec_module(v1)
RC=V1/'capture'/'receipt.json'
OBS={'first_observed_utc':'2026-12-31T14:00:00+00:00','sha256':'synthetic-not-an-actual-file'}
def d(x):return dt.date.fromisoformat(x)
W1=(d('2026-12-17'),d('2026-12-23'))
W2=(d('2026-12-24'),d('2026-12-30'))
def f(acc='0000006951-26-000001',filing='2026-12-24',accepted='2026-12-24T04:59:59Z',form='8-K',size=800):
 return {'accessionNumber':acc,'filingDate':filing,'reportDate':'2026-12-23','acceptanceDateTime':accepted,'form':form,'primaryDocument':'test.htm','items':'','size':size}
def js(rows):
 return {'filings':{'recent':{k:[x[k] for x in rows] for k in f()},'files':[]}}
def route_row(x):
 return {**x,'cik':6951,'status':'BODY_REVIEW_REQUIRED'}
class Tests(unittest.TestCase):
 def test_real_frozen_7_indexes_17_rows(self):
  r=json.loads(RC.read_text());self.assertEqual(v1.POOL,v2.POOL);self.assertEqual(v1.ALLOWED,v2.ALLOWED)
  good={x['saved_file']:x for x in r['requests'] if 'saved_file'in x}
  total=[]
  for q in v2.POOL:
   name=f"CIK{q['cik']:010d}.json";body=(RC.parent/name).read_bytes()
   self.assertEqual(hashlib.sha256(body).hexdigest(),good[name]['sha256'])
   j=json.loads(body);a,ca=v1.filing_rows(j,good[name]);b,cb=v2.filing_rows(j,good[name],*W1)
   self.assertEqual(ca,cb)
   for x in b:x['first_index_observed_utc']=x.pop('index_observed_this_capture_utc')
   self.assertEqual(a,b);total.extend(b)
  self.assertEqual(len(total),17);self.assertEqual(collections.Counter(x['status'] for x in total),{'EXCLUDED_FORM_TYPE':13,'BODY_REVIEW_REQUIRED':3,'BOUNDARY_ACCEPTANCE_OUTSIDE_WINDOW':1})
 def test_validation_explicit_dates(self):
  self.assertEqual(v2.validate_window('2026-12-24','2026-12-30',today_et=d('2026-12-31')),W2)
 def test_wrong_width_and_noncanonical(self):
  for lo,hi in [('2026-12-24','2026-12-29'),('2026-12-24','2026-12-31'),('20261224','2026-12-30'),('2026-12-30','2026-12-24')]:
   with self.assertRaises(ValueError):v2.validate_window(lo,hi,today_et=d('2027-01-02'))
 def test_current_or_future_ny_day_rejected(self):
  for today in ['2026-12-30','2026-12-29']:
   with self.assertRaises(ValueError):v2.validate_window('2026-12-24','2026-12-30',today_et=d(today))
 def test_boundary_midnight_et_and_adjacent_week(self):
  old=f();new=f(acc='0000006951-26-000002',accepted='2026-12-24T05:00:00Z')
  a,_=v2.filing_rows(js([old,new]),OBS,*W1);b,_=v2.filing_rows(js([old,new]),OBS,*W2)
  self.assertEqual([(x['accessionNumber'],x['status']) for x in a],[(old['accessionNumber'],'BODY_REVIEW_REQUIRED')])
  self.assertEqual([(x['accessionNumber'],x['status']) for x in b],[(old['accessionNumber'],'BOUNDARY_ACCEPTANCE_OUTSIDE_WINDOW'),(new['accessionNumber'],'BODY_REVIEW_REQUIRED')])
 def test_both_dates_outside_no_collection(self):
  old=f(filing='2026-12-10',accepted='2026-12-10T22:00:00Z')
  future=f(acc='0000006951-26-000003',filing='2027-01-04',accepted='2027-01-04T15:00:00Z')
  a,_=v2.filing_rows(js([old,future]),OBS,*W2);self.assertEqual(a,[])
 def test_report_date_never_changes_intake(self):
  old=f();old['reportDate']='2025-01-01'
  a,_=v2.filing_rows(js([old]),OBS,*W1);self.assertEqual(len(a),1)
  self.assertEqual(a[0]['historical_first_seen'],None);self.assertEqual(a[0]['index_observed_this_capture_utc'],OBS['first_observed_utc'])
 def test_dst_ny_not_fixed_utc_offset(self):
  # NY midnight Nov1 2026 at 04:00Z is still daylight time.
  x=f(filing='2026-11-01',accepted='2026-11-01T04:00:00Z')
  a,_=v2.filing_rows(js([x]),OBS,d('2026-11-01'),d('2026-11-07'))
  self.assertEqual(a[0]['acceptance_local_ET_date'],'2026-11-01')
 def test_missing_timezone_unknown(self):
  x=f(accepted='2026-12-24T05:00:00')
  rows,c=v2.filing_rows(js([x]),OBS,*W2)
  self.assertEqual(rows[0]['status'],'ELIGIBILITY_UNKNOWN_ACCEPTANCE');self.assertEqual(c['missing_or_invalid_acceptance_all_recent'],1)
 def test_form_scope_no_expansion(self):
  x=f(form='4',accepted='2026-12-24T05:00:00Z')
  a,_=v2.filing_rows(js([x]),OBS,*W2);self.assertEqual(a[0]['status'],'EXCLUDED_FORM_TYPE')
 def test_same_accession_duplicate_amendment_distinct(self):
  x=route_row(f());seen=set()
  self.assertEqual(v2.review_route(x,seen,{})[0],'BODY_REVIEW_REQUIRED')
  self.assertEqual(v2.review_route(x,seen,{})[0],'DUPLICATE_ACCESSION_FOR_CIK')
  self.assertEqual(v2.review_route(route_row(f(acc='0000006951-26-000002',form='8-K/A')),seen,{})[0],'BODY_REVIEW_REQUIRED')
 def test_prior_actual_three_bodies_verified_and_boundary_not_reused(self):
  m=v2.prior_body_map([RC]);self.assertEqual(len(m),3)
  self.assertNotIn((1046179,'0001046179-26-000878'),m)
  p=m[(723125,'0000723125-26-000042')]
  self.assertEqual(p['prior_body_first_observed_utc'],'2026-12-24T12:16:49.414215+00:00')
  self.assertEqual(p['prior_body_sha256'],'84ec7d6f1fa70dbad09d154f499eaeef55c58783d08d39a024c7039b12846c41')
  x={'cik':723125,'accessionNumber':'0000723125-26-000042','status':'BODY_REVIEW_REQUIRED','size':471549}
  state,ref=v2.review_route(x,set(),m)
  self.assertTrue(state.startswith('BODY_REUSED_FROM_VERIFIED_PRIOR'));self.assertEqual(ref['prior_body_first_observed_utc'],p['prior_body_first_observed_utc'])
  self.assertEqual(ref['prior_reuse_reason'],'PRIOR_BYTES_VERIFIED_CURRENT_BODY_NOT_REFETCHED')
 def test_current_size_different_needs_recheck(self):
  x=route_row(f());key=(x['cik'],x['accessionNumber'])
  state,meta=v2.review_route(x,set(),{key:{'prior_body_bytes':799,'prior_body_first_observed_utc':'2026-12-24T10:00:00+00:00'}})
  self.assertEqual(state,'BODY_REVIEW_REQUIRED');self.assertEqual(meta['prior_reuse_reason'],'DECLARED_SIZE_CHANGED_RECHECK_CURRENT_BODY')
 def test_boundary_does_not_trigger_prior_or_body(self):
  x={**route_row(f()),'status':'BOUNDARY_ACCEPTANCE_OUTSIDE_WINDOW'}
  self.assertEqual(v2.review_route(x,set(),{})[0],'BOUNDARY_ACCEPTANCE_OUTSIDE_WINDOW')
 def test_prior_tampered_hash_rejected(self):
  old=pathlib.Path.read_bytes
  def bad(p):
   b=old(p)
   if p.name=='723125-0000723125-26-000042.txt':return b+b'x'
   return b
  with patch.object(pathlib.Path,'read_bytes',bad):
   with self.assertRaises(ValueError):v2.prior_body_map([RC])
 def test_cli_missing_date_fails_before_network(self):
  with patch.object(sys,'argv',['sec_capture_v2.py','--out','not-created']),patch('urllib.request.urlopen',side_effect=AssertionError('network not allowed')):
   with self.assertRaises(SystemExit):v2.main()
 def test_existing_output_no_overwrite(self):
  with patch.object(sys,'argv',['sec_capture_v2.py','--start','2026-12-17','--end','2026-12-23','--out',str(HERE)]),patch('urllib.request.urlopen',side_effect=AssertionError('network not allowed')):
   with self.assertRaises(FileExistsError):v2.main()
if __name__=='__main__':unittest.main()

