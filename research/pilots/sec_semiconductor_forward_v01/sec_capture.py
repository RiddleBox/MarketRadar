"""Bounded public SEC submissions capture -- no credentials/no orders.
Capture exactly the predeclared 7 CIKs for fixed window, review all candidate forms.
"""
import argparse, pathlib, json, re, datetime as dt, hashlib, urllib.request, urllib.error, time
from zoneinfo import ZoneInfo
ET=ZoneInfo('America/New_York')
POOL=[
 {'cik':1045810,'name':'NVIDIA','role':'Accelerated-computing system/chip design; accelerator demand node'},
 {'cik':1046179,'name':'TSMC','role':'Contract wafer fabrication and advanced packaging capacity'},
 {'cik':723125,'name':'Micron Technology','role':'DRAM and HBM memory production'},
 {'cik':1047127,'name':'Amkor Technology','role':'External semiconductor assembly and test, including advanced packaging'},
 {'cik':937966,'name':'ASML','role':'Lithography equipment'},
 {'cik':6951,'name':'Applied Materials','role':'Semiconductor material engineering and fabrication equipment'},
 {'cik':1101302,'name':'Entegris','role':'Process materials and contamination control'}]
ALLOWED={'8-K','6-K','10-Q','10-K','20-F','40-F'}
LO=dt.date(2026,12,17); HI=dt.date(2026,12,23)
UA='MarketRadar public EDGAR research pilot (OpenAI Dot assistant)'
def now():return dt.datetime.now(dt.timezone.utc).isoformat()
def sha(b):return hashlib.sha256(b).hexdigest()
def save(path,obj):
 path.write_text(json.dumps(obj,indent=2,ensure_ascii=False,sort_keys=True)+'\n',encoding='utf-8')
def get(url,path,receipt,limit=25_000_000):
 if not(url.startswith('https://data.sec.gov/submissions/') or url.startswith('https://www.sec.gov/Archives/edgar/data/')):raise ValueError('unsupported URL')
 time.sleep(1.1)
 begin=now();req=urllib.request.Request(url,headers={'User-Agent':UA,'Accept':'*/*','Accept-Encoding':'identity'})
 try:
  with urllib.request.urlopen(req,timeout=18) as r:
   actual=r.geturl()
   if not(actual.startswith('https://data.sec.gov/submissions/') or actual.startswith('https://www.sec.gov/Archives/edgar/data/')):raise ValueError('unexpected redirect')
   buf=r.read(limit+1);end=now()
   if len(buf)>limit:raise ValueError('size exceeds bounded byte cap')
   row={'url':url,'actual_url':actual,'started_utc':begin,'first_observed_utc':end,'status':r.status,'headers':dict(r.headers),'bytes':len(buf),'sha256':sha(buf),'saved_file':str(path.name)}
   path.write_bytes(buf);receipt.append(row);return buf,row
 except Exception as e:
  row={'url':url,'started_utc':begin,'failed_utc':now(),'error':repr(e)}
  if isinstance(e,urllib.error.HTTPError):row['status']=e.code
  receipt.append(row);raise
def window(d):
 return LO.isoformat()<=d<=HI.isoformat()
def filing_rows(j,record):
 c=j['filings']['recent']; n=len(c['accessionNumber'])
 fields=('accessionNumber','filingDate','reportDate','acceptanceDateTime','form','primaryDocument','items','size')
 for f in fields:
  if len(c[f])!=n:raise ValueError(f'array length mismatch {f}')
 rows=[];invalid_accept=0;all_file_dates=[];all_accept_days=[]
 for i in range(n):
  q={k:c[k][i] for k in fields}
  fd=q['filingDate'];all_file_dates.append(fd)
  t=q['acceptanceDateTime'];ad=None
  try:
   a=dt.datetime.fromisoformat(t.replace('Z','+00:00'))
   if a.tzinfo is None:raise ValueError('no timezone')
   ad=a.astimezone(ET).date().isoformat();all_accept_days.append(ad)
  except (ValueError,AttributeError):invalid_accept+=1
  # Acceptance OR filing date intersect, so boundary records are never silently dropped.
  if not(window(fd) or (ad and window(ad))):continue
  q.update({'acceptance_local_ET_date':ad,'acceptance_in_window':bool(ad and window(ad)),'filing_date_in_window':window(fd),
      'first_index_observed_utc':record['first_observed_utc'],'historical_first_seen':None,'index_sha256':record['sha256']})
  if ad is None:q['status']='ELIGIBILITY_UNKNOWN_ACCEPTANCE'
  elif not window(ad):q['status']='BOUNDARY_ACCEPTANCE_OUTSIDE_WINDOW'
  elif q['form'].replace('/A','') not in ALLOWED:q['status']='EXCLUDED_FORM_TYPE'
  else:q['status']='BODY_REVIEW_REQUIRED'
  rows.append(q)
 # Coverage means recent archive reaches earlier than window. Empty inside does not prove no issuer IR disclosures.
 return rows,{'recent_rows':n,'earliest_filing_date':min(all_file_dates,default=None),'latest_filing_date':max(all_file_dates,default=None),
 'earliest_acceptance_et_date':min(all_accept_days,default=None),'latest_acceptance_et_date':max(all_accept_days,default=None),
 'missing_or_invalid_acceptance_all_recent':invalid_accept,'older_than_window':bool(all_file_dates and min(all_file_dates)<LO.isoformat() and all_accept_days and min(all_accept_days)<LO.isoformat()),
 'additional_archives':j['filings'].get('files',[])}
def main():
 p=argparse.ArgumentParser();p.add_argument('--out',required=True);p.add_argument('--max-body-requests',type=int,default=35);args=p.parse_args()
 path=pathlib.Path(args.out);path.mkdir(parents=True,exist_ok=False)
 captures=[];issuers=[];rows_all=[]
 start=now()
 # all seven queried; blocked IDs not substituted
 for entry in POOL:
  cik=entry['cik'];u=f'https://data.sec.gov/submissions/CIK{cik:010d}.json'
  rec=dict(entry)
  try:
   b,q=get(u,path/f'CIK{cik:010d}.json',captures,limit=4_000_000);s=json.loads(b)
   if int(s['cik'])!=cik:raise ValueError('CIK mismatch')
   rows,cov=filing_rows(s,q)
   rec.update({'actual_sec_name':s['name'],'coverage':cov,'observed_utc':q['first_observed_utc'],'index_sha256':q['sha256'],'window_rows':len(rows),'coverage_state':'recent_archive_reaches_before_window' if cov['older_than_window'] and not cov['missing_or_invalid_acceptance_all_recent'] else 'partial_or_boundary_unknown'})
   for x in rows:x.update({'cik':cik,'issuer':entry['name']})
   rows_all.extend(rows)
  except Exception as e:
   rec.update({'coverage_state':'unavailable','error':repr(e),'window_rows':None})
  issuers.append(rec)
 # exact accession dedup within same filer; cross-filer same exhibit tracked as related, not dropped
 seen=set();used=0
 for f in sorted(rows_all,key=lambda q:(q['cik'],q['accessionNumber'])):
  if f['status']!='BODY_REVIEW_REQUIRED':continue
  key=(f['cik'],f['accessionNumber'])
  if key in seen:f['status']='DUPLICATE_ACCESSION_FOR_CIK';continue
  seen.add(key)
  if used>=args.max_body_requests:f['status']='BODY_NOT_FETCHED_LIMIT';continue
  if not re.fullmatch(r'\d{10}-\d{2}-\d{6}',key[1]):f['status']='INVALID_ACCESSION';continue
  used+=1;acc=key[1];cik=key[0];u=f'https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace("-","")}/{acc}.txt'
  try:
   body,b=get(u,path/f'{cik}-{acc}.txt',captures)
   # Complete raw signed filing text and exhibits. A textual or abbreviated index is not accepted as full filing.
   text=body.decode('utf-8',errors='replace')
   if '<DOCUMENT>' not in text.upper() or acc not in text[:20000]:raise ValueError('not recognized complete SEC submission text')
   f.update({'status':'BODY_CAPTURED_PENDING_MANUAL_REVIEW','complete_submission_url':u,'body_sha256':b['sha256'],'body_first_observed_utc':b['first_observed_utc'],'body_file':b['saved_file'],'body_bytes':len(body)})
  except Exception as e:f.update({'status':'BODY_UNAVAILABLE','body_error':repr(e),'complete_submission_url':u})
 save(path/'receipt.json',{'intake':'SEC-CHAIN-v1','window_ET':[str(LO),str(HI)],'started_utc':start,'finished_utc':now(),'requests':captures,'issuers':issuers,'filing_rows':rows_all})
 print(json.dumps({'issuers':[{k:r.get(k) for k in ('name','cik','coverage_state','window_rows','error')} for r in issuers],'window_rows':len(rows_all),'forms':{x:sum(r['form']==x for r in rows_all) for x in sorted({r['form'] for r in rows_all})},'body_status_counts':{x:sum(r['status']==x for r in rows_all) for x in sorted({r['status'] for r in rows_all})}},indent=2))
if __name__=='__main__':main()

