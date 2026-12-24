import pathlib,hashlib,json,zipfile,datetime as dt
from collections import Counter
from fda_capture import build_records,nh
p=pathlib.Path(__file__).parent;c=p/'capture'
r=json.loads((c/'receipt.json').read_text())
for q in r['requests']:
    b=(c/q['local_file']).read_bytes()
    assert hashlib.sha256(b).hexdigest()==q['sha256'] and len(b)==q['bytes']
manifest0=json.loads((c/'manifest-before.json').read_bytes())['results']['drug']['shortages']
manifest1=json.loads((c/'manifest-after.json').read_bytes())['results']['drug']['shortages']
assert manifest0==manifest1==r['manifest_entry']
rows=[]
for shard in r['shards']:
    with zipfile.ZipFile(c/shard['name']) as z:
        assert z.testzip() is None
        rs=json.loads(z.read(z.namelist()[0]))['results']
        assert len(rs)==shard['records']
        rows.extend((shard['name'],row) for row in rs)
assert len(rows)==manifest0['total_records']==1608
observed=r['cohort_first_observed_utc']
again,bad,cov=build_records(rows,observed,dt.date(2026,12,17),dt.date(2026,12,23))
old=json.loads((c/'selected.json').read_text())
assert again==old and not bad and cov==r['date_field_coverage']
assert len(old)==71 and len({x['family_id'] for x in old})==31
assert sum(x['record']['update_type'].casefold()=='reverified' for x in old)==48
index=json.loads((p/'packet-index.json').read_text())
assert len(index)==31 and sum(x['matched_rows'] for x in index)==71
assert sum(x['all_same_family_context_rows'] for x in index)==584
assert len(set(x['family_id'] for x in index))==31
allhash={nh(x[1]) for x in rows}
assert all((json.loads((p/i['file']).read_text())['verified_independent_target'] is None) for i in index)
for i in index:
    pkt=json.loads((p/i['file']).read_text())
    for rec in pkt['records']:
        assert rec['raw_row_sha256'] in allhash
        assert rec['first_observed_utc']==observed and rec['historical_first_seen'] is None
        assert 'contact_info' not in rec
g=Counter(x['intake_gate'] for x in index)
assert g['NO_NEW_VERSION_SIGNAL_REVERIFIED_ONLY']==20
print('PASS: original response hashes; complete zip counts; manifest invariant; exact cohort reproduced; 31 unique family packets, 71 trigger rows, 584 context rows; 48 reverified; 20 reverified-only families; no invented independent target.')
print(g)

