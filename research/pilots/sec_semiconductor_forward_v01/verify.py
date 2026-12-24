import pathlib,json,hashlib,collections
from sec_capture import filing_rows,POOL
p=pathlib.Path(__file__).parent;c=p/'capture'
r=json.loads((c/'receipt.json').read_text());q=json.loads((c/'supplementary-receipt.json').read_text());w=json.loads((c/'relationship-context-receipt.json').read_text())
review=json.loads((p/'review-ledger.json').read_text())
good={x['saved_file']:x for x in r['requests']+q['requests']+w['requests'] if 'saved_file'in x}
for name,x in good.items():
 b=(c/name).read_bytes();assert len(b)==x['bytes'] and hashlib.sha256(b).hexdigest()==x['sha256']
assert len(r['issuers'])==7 and all(x['coverage_state']=='recent_archive_reaches_before_window' for x in r['issuers'])
entries=[]
for a in POOL:
 name=f"CIK{a['cik']:010d}.json";j=json.loads((c/name).read_bytes());assert int(j['cik'])==a['cik']
 rr,cov=filing_rows(j,good[name]);entries.extend([(a['cik'],x['accessionNumber'],x['status']) for x in rr])
assert len(entries)==17 and len({(x[0],x[1]) for x in entries})==17
counts=collections.Counter(x[2] for x in entries)
assert counts=={'EXCLUDED_FORM_TYPE':13,'BODY_REVIEW_REQUIRED':3,'BOUNDARY_ACCEPTANCE_OUTSIDE_WINDOW':1}
rows=review['all_window_or_boundary_rows'];assert len(rows)==17 and len({(x['cik'],x['accessionNumber']) for x in rows})==17 and not any(x['formal_forecast_registered'] for x in rows)
for x in rows:
 if x['final_status']=='EXCLUDED_FORM_TYPE':assert x['exclusion_reason']
 else:
  path=p/x['body_version']['raw_file'];assert len(path.read_bytes())==x['size'];assert x['accessionNumber'] in path.read_bytes()[:20000].decode('utf-8',errors='replace')
  assert x['body_version']['raw_sha256']==hashlib.sha256(path.read_bytes()).hexdigest()
  assert len(x['document_manifest'])>0
assert len(review['primary_reviewed_event_clusters'])==2 and review['formal_forecasts']==0
wolf=review['context_source_notes']['CTX-WOLF-8K'];assert wolf['scope'].startswith('outside-pool')
if wolf['raw_file']:
 assert hashlib.sha256((p/wolf['raw_file']).read_bytes()).hexdigest()==wolf['raw_sha256']
print('PASS: 7 official indexes; all raw captures SHA256/length verified; all 17 rows reconstructed (13 form-excluded, 3 primary full bodies, 1 preserved boundary); 2 primary event clusters; Wolfspeed out-of-pool context; no forecast.')

