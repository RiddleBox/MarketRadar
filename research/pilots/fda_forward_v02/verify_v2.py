import json,pathlib,hashlib,collections,sys
from snapshot_diff import load_capture,poll,group,identity,raw_hash,material_hash
p=pathlib.Path(__file__).parent
old=pathlib.Path(sys.argv[1]) if len(sys.argv)>1 else p.parent/'market-radar-live-fda-20261224'
s=load_capture(old/'capture');g=group(s['rows']);refs=collections.defaultdict(list)
ledger=json.loads((p/'baseline-ledger.json').read_text())
for idx,row in enumerate(s['rows']):
 i=identity(row)[0];refs[i].append({'global_row_index':idx,'raw_hash':raw_hash(row),'material_hash':material_hash(row),'source_dates':{k:row.get(k) for k in ('initial_posting_date','change_date','update_date')},'source_update_type':row.get('update_type')})
cs=[]
for i,b in sorted(g.items()):
 if not b['ambiguous']:continue
 m=list(b['materials'].values());fields=[k for k in m[0] if any(x[k]!=m[0][k] for x in m[1:])]
 cs.append({'identity_id':i,'identity_fields':b['identity_fields'],'disposition':'PRESENT_CONFLICTING_STATES_QUARANTINED','why':'Same conservative identity has multiple material states. Preserve all; disappearance of one member row is not disappearance or recovery of the identity. Transitions into or out of ambiguity are quarantine, not automatic new signals.',
 'original_zip_sha256':'655122955cfe73c13f619928256e42621a8e4a2793336edd266e73020312f6b9','snapshot_id':s['snapshot_id'],'first_observed_utc':s['observed_at_utc'],'historical_first_seen':None,'material_state_hashes':sorted(b['materials']),'differing_fields':fields,'material_states':b['materials'],'raw_records':refs[i]})
assert len(s['rows'])==1608 and len(g)==len(ledger['identities'])==1582 and len(cs)==25
qf=p/'conflict-quarantine.json'
if '--write-conflicts' in sys.argv:qf.write_text(json.dumps(cs,ensure_ascii=False,indent=2,sort_keys=True)+'\n')
assert json.loads(qf.read_text())==cs
# SIMULATION only: same real rows replayed as later acquisition. Artificial dates are NOT saved.
s.update({'observed_at_utc':'2026-12-31T11:39:40.593144+00:00','export_date':'2026-12-31','window_start':'2026-12-24','window_end':'2026-12-30'})
n,r=poll(ledger,s);assert r['intake_candidate_count']==0 and not r['events']
reg=json.loads((p/'registration.json').read_text())['entries']
assert len(reg)==31 and len({z['family_id'] for z in reg})==31
assert collections.Counter(x['abstention_reason'] for x in reg)=={'NO_NEW_VERSION_SIGNAL':20,'TARGET_MISSING':11}
for v in reg:
 b=(p/v['common_packet_file']).read_bytes();assert hashlib.sha256(b).hexdigest()==v['common_packet_sha256']
 q=json.loads(b);assert len(q['allowed_context']['accepted_primary_source_notes'])==v['accepted_primary_source_count']<=2
 assert q['verified_independent_target'] is None and not v['forecast_registered'] and v['forecast_horizon_end_utc'] is None
assert len(json.loads((p/'v1-v2-trigger-identity-map.json').read_text()))==71
print('PASS: actual 1608 raw source rows validated; 1582 identities, 25 real conflicts with source row references; simulated same raw rows next week -> 0 events/0 candidates; 31 identical-packet coordinator entries (20 no new signal, 11 target missing), no forecasts.')

