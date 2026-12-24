import json, pathlib, hashlib
from datetime import datetime, timedelta
p=pathlib.Path(__file__).parent
def read(n): return json.loads((p/n).read_text())
ts=datetime.fromisoformat
i,o,c,a=(read(x+'.json') for x in ('inputs','outcomes','cases','adjudication'))
assert set(c)==set(a)=={'MED','HPQ','PORT'} and not set(i)&set(o)
assert len(i)==6 and len(o)==5
assert len({v['shock'] for v in c.values()})==2
for k, v in c.items():
    assert len(set(v['evidence']))==2 and v['evidence']==v['arm_direct_evidence_ids']==v['arm_graph_evidence_ids']
    assert ts(v['horizon'])-ts(v['decision'])==timedelta(days=30)
    for e in v['evidence']:
        s=i[e]
        assert s['family']==k and ts(s['archive_use_after'])<=ts(v['decision'])
    for e in a[k]['outcome_sources']:
        s=o[e]
        assert s['family']==k and ts(v['decision'])<ts(s['archive_use_after'])<=ts(v['horizon'])
assert 'unresolved' in a['HPQ']['endpoint']
for s in [*i.values(),*o.values()]:
    assert s['historical_first_seen'] is None and s['first_observed_by_this_pilot_utc_day']=='2026-12-24'
    assert s['url'].startswith('https://') and ts(s['published_date']).date()<=ts(s['archive_use_after']).date()
print('PASS: 3 industry families; 2 shock clusters; 6 input records; 5 outcome records; 2 identical input IDs per arm/family; 30-day horizons; no post-cutoff inputs; no imputed historical first-seen; unresolved HPQ preserved.')
for path in sorted(p.glob('*.json')):
    print(hashlib.sha256(path.read_bytes()).hexdigest(),path.name)

