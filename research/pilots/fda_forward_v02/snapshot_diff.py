"""FDA Drug Shortages full-snapshot differ. Research intake only.
Run init on a verified captured baseline, then advance on a later verified capture.
The same unchanged snapshot can NEVER produce new candidate events.
"""
from __future__ import annotations
import argparse, copy, datetime as dt, hashlib, json, pathlib, re, unicodedata, zipfile
from collections import Counter, defaultdict
from fda_capture import MATERIAL, DATEFIELDS, parse, nh
VERSION='FDA-DS-ledger-v2'
def tstamp(s):
    x=dt.datetime.fromisoformat(s)
    if x.tzinfo is None: raise ValueError('offset required')
    return x
def dump(path,obj):
    path=pathlib.Path(path)
    if path.exists():raise FileExistsError(f'preserve prior artifact: {path}')
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_name(path.name+'.tmp')
    if temp.exists():raise FileExistsError(temp)
    temp.write_text(json.dumps(obj,indent=2,sort_keys=True,ensure_ascii=False)+'\n',encoding='utf-8')
    temp.rename(path)
def load(path):return json.loads(pathlib.Path(path).read_text(encoding='utf-8'))
def canonical_value(v):
    if v is None:return ''
    if isinstance(v,str):return ' '.join(unicodedata.normalize('NFKC',v).casefold().split())
    if isinstance(v,list):return sorted((canonical_value(x) for x in v),key=lambda x:json.dumps(x,sort_keys=True))
    if isinstance(v,dict):return {k:canonical_value(y) for k,y in sorted(v.items())}
    return v
def identity(row):
    gen=canonical_value(row.get('generic_name')); company=canonical_value(row.get('company_name')); ndc=canonical_value(row.get('package_ndc'))
    valid=bool(gen and company and re.fullmatch(r'[0-9]+-[0-9]+-[0-9]+',ndc))
    if valid:key=[gen,company,ndc]
    else:key=['uncertain',gen,company,ndc,canonical_value(row.get('dosage_form')),canonical_value(row.get('strength')),canonical_value(row.get('presentation'))]
    return nh(key),key,valid
def material_hash(row):return nh({k:canonical_value(row.get(k)) for k in MATERIAL})
def raw_hash(row):return nh(row)
def normalized_date_fields(row):
    x={}
    for f in DATEFIELDS:
        v=parse(row.get(f))
        if v:x[f]=v.isoformat()
    return x
def load_capture(path):
    p=pathlib.Path(path); r=load(p/'receipt.json')
    if r['classification']!='complete_snapshot_matching_rule_not_complete_event_history':raise ValueError('capture not complete: '+r['classification'])
    for q in r['requests']:
        body=(p/q['local_file']).read_bytes()
        if hashlib.sha256(body).hexdigest()!=q['sha256'] or len(body)!=q['bytes']:raise ValueError('source hash/size mismatch: '+q['local_file'])
    a=load(p/'manifest-before.json')['results']['drug']['shortages']
    b=load(p/'manifest-after.json')['results']['drug']['shortages']
    if a!=b or a!=r['manifest_entry']:raise ValueError('inconsistent manifest')
    rows=[]
    for s in r['shards']:
        f=p/s['name']
        with zipfile.ZipFile(f) as z:
            if z.testzip():raise ValueError('CRC mismatch')
            members=[n for n in z.namelist() if not n.endswith('/')]
            if len(members)!=1:raise ValueError('partition must contain one JSON')
            rs=json.loads(z.read(members[0]))['results']
        if len(rs)!=s['records']:raise ValueError('partition record count mismatch')
        rows.extend(rs)
    if len(rows)!=a['total_records']:raise ValueError('total count mismatch')
    obs=r['cohort_first_observed_utc']; tstamp(obs)
    return {'classification':r['classification'],'observed_at_utc':obs,'export_date':a['export_date'],'window_start':r['window_start'],'window_end':r['window_end'],'snapshot_id':nh([q['sha256'] for q in r['requests'] if q['local_file'].endswith('.zip')]),'rows':rows}
def group(rows):
    groups={}
    for row in rows:
        i,key,certain=identity(row)
        b=groups.setdefault(i,{'identity_fields':key,'certain_identity':certain,'raw_versions':{},'materials':{},'source_dates':set(),'raw_count':0})
        b['raw_count']+=1
        h=raw_hash(row); m=material_hash(row); dates=normalized_date_fields(row)
        b['raw_versions'][h]={'material_hash':m,'source_dates':dates,'update_type':row.get('update_type')}
        b['materials'][m]={k:canonical_value(row.get(k)) for k in MATERIAL}
        b['source_dates'].update(dates.values())
    for b in groups.values():
        b['ambiguous']=not b['certain_identity'] or len(b['materials'])!=1
        b['source_dates']=sorted(b['source_dates']);b['material_fingerprint']=nh(sorted(b['materials']))
    return groups
def validate_snapshot(s):
    if s['classification']!='complete_snapshot_matching_rule_not_complete_event_history':raise ValueError('not complete')
    tstamp(s['observed_at_utc']); lo=dt.date.fromisoformat(s['window_start']);hi=dt.date.fromisoformat(s['window_end'])
    if hi-lo!=dt.timedelta(days=6):raise ValueError('date window must be seven inclusive days')
    if dt.date.fromisoformat(s['export_date'])<hi:raise ValueError('export lag: no diff from incomplete coverage')
    if not isinstance(s['rows'],list):raise ValueError('missing rows')
    return lo,hi
def update_version(entry,b,obs):
    for h,features in b['raw_versions'].items():
        entry['raw_version_history'].setdefault(h,{'first_seen_utc':obs,'material_hash':features['material_hash'],'source_dates':features['source_dates']})
    for h,features in b['materials'].items():
        entry['material_version_history'].setdefault(h,{'first_seen_utc':obs,'fields':features})
def current(entry,b,obs):
    entry.update({'present':True,'last_seen_utc':obs,'current_raw_hashes':sorted(b['raw_versions']),'current_material_hashes':sorted(b['materials']),'current_fingerprint':b['material_fingerprint'],'ambiguous':b['ambiguous'],'identity_fields':b['identity_fields'],'source_dates':b['source_dates']})
    update_version(entry,b,obs)
def new_entry(b,obs,baseline):
    z={'identity_first_seen_utc':obs,'raw_version_history':{},'material_version_history':{},'pending':None,'baseline_existing':baseline}
    current(z,b,obs);return z
def snapshot_ref(s):
    return {k:s[k] for k in ('observed_at_utc','snapshot_id','export_date','window_start','window_end')}
def init(s):
    validate_snapshot(s);g=group(s['rows']);obs=s['observed_at_utc']
    ledger={'version':VERSION,'origin':snapshot_ref(s),'last_snapshot':snapshot_ref(s),'identities':{i:new_entry(b,obs,True) for i,b in g.items()},'released_event_ids':[]}
    return ledger,{'mode':'initial_baseline_no_recount','input_rows':len(s['rows']),'identities':len(g),'ambiguous_identities':sum(x['ambiguous'] for x in g.values()),'intake_candidate_count':0,'events':[]}
def poll(old,s):
    lo,hi=validate_snapshot(s);g=group(s['rows']);obs=s['observed_at_utc']
    if old['version']!=VERSION:raise ValueError('ledger version mismatch')
    if tstamp(obs)<=tstamp(old['last_snapshot']['observed_at_utc']):raise ValueError('cannot replay or backdate snapshot')
    if s['export_date']<old['last_snapshot']['export_date']:raise ValueError('publisher export rolled backwards')
    if s['window_end']<old['last_snapshot']['window_end']:raise ValueError('window rolled backwards')
    ledger=copy.deepcopy(old);prev=ledger['identities'];events=[];released=set(ledger['released_event_ids']);candidates=[]
    def ev(i,kind,**kwargs):
        item={'identity_id':i,'kind':kind,'observed_at_utc':obs,**kwargs}; events.append(item);return item
    def release(pending,kind):
        eid=pending['event_id']
        if eid in released:return
        released.add(eid)
        q={**pending,'candidate_class':kind,'released_at_utc':obs,'meaning':'intake review only; not proven new supply shock, independent outcome, or trade'}
        candidates.append(q)
    def enqueue(i,entry,b,change_type,previous_fingerprint):
        dates=b['source_dates']
        e={'identity_id':i,'transition_kind':change_type,'first_observed_utc':obs,'source_date_candidates':dates,
           'material_fingerprint':b['material_fingerprint'],'prior_material_fingerprint':previous_fingerprint,
           'current_raw_hashes':sorted(b['raw_versions']),'event_id':nh([i,obs,change_type,previous_fingerprint,b['material_fingerprint']]),
           'historical_first_seen':None}
        if not dates:ev(i,'missing_source_dates_unknown',event_id=e['event_id']);return
        d=dt.date.fromisoformat(max(dates)); e['latest_source_date']=d.isoformat()
        if d>hi:
            entry['pending']=e;ev(i,'pending_future_date',event_id=e['event_id'],latest_source_date=d.isoformat());return
        release(e,'LATE_DISCOVERY' if d<lo else 'CURRENT_WINDOW')
    for i,b in g.items():
        if i not in prev:
            z=new_entry(b,obs,False);prev[i]=z
            if b['ambiguous']:ev(i,'ambiguous_new_identity_quarantined');continue
            ev(i,'new_identity');enqueue(i,z,b,'new_identity',None);continue
        z=prev[i]; oldfp=z['current_fingerprint']; oldraw=set(z['current_raw_hashes']); oldamb=z['ambiguous']; was_present=z['present'];pending=z['pending']
        changed=oldfp!=b['material_fingerprint']; newraw=set(b['raw_versions'])!=oldraw
        current(z,b,obs)
        if changed and pending:
            ev(i,'pending_superseded',event_id=pending['event_id']);z['pending']=None
        if b['ambiguous'] or oldamb:
            if changed or b['ambiguous']!=oldamb or not was_present:
                ev(i,'ambiguous_or_clarified_identity_quarantined',was_ambiguous=oldamb,is_ambiguous=b['ambiguous'])
            if z['pending']:
                ev(i,'pending_canceled_unknown_identity',event_id=z['pending']['event_id']);z['pending']=None
            continue
        if not was_present:ev(i,'reappeared_changed' if changed else 'reappeared_unchanged')
        if changed:
            ev(i,'material_state_changed',previous_fingerprint=oldfp,new_fingerprint=b['material_fingerprint'])
            enqueue(i,z,b,'material_state_changed',oldfp)
        elif newraw:
            ev(i,'metadata_or_reverified_only_no_signal')
        if z['pending'] and dt.date.fromisoformat(z['pending']['latest_source_date'])<=hi:
            pp=z['pending'];z['pending']=None
            release(pp,'LATE_DISCOVERY' if dt.date.fromisoformat(pp['latest_source_date'])<lo else 'CURRENT_WINDOW')
    for i,z in prev.items():
        if i not in g and z['present']:
            z['present']=False;z['missing_since_utc']=obs
            ev(i,'disappeared_unknown',last_seen_utc=z['last_seen_utc'])
            if z['pending']:
                ev(i,'pending_canceled_missing',event_id=z['pending']['event_id']);z['pending']=None
    ledger['last_snapshot']=snapshot_ref(s); ledger['released_event_ids']=sorted(released)
    return ledger,{'mode':'incremental','observed_at_utc':obs,'input_rows':len(s['rows']),'present_identities':len(g),'retained_identities':len(prev),'event_counts':dict(Counter(x['kind'] for x in events)),'intake_candidate_counts':dict(Counter(x['candidate_class'] for x in candidates)),'intake_candidate_count':len(candidates),'candidates':candidates,'events':events}
def main():
    ap=argparse.ArgumentParser();sub=ap.add_subparsers(dest='cmd',required=True)
    for name in ('init','advance'):
        x=sub.add_parser(name);x.add_argument('--capture',required=True);x.add_argument('--ledger-out',required=True);x.add_argument('--report-out',required=True)
        if name=='advance':x.add_argument('--ledger-in',required=True)
    a=ap.parse_args();s=load_capture(a.capture)
    if pathlib.Path(a.ledger_out).exists() or pathlib.Path(a.report_out).exists():raise FileExistsError('no overwrite of old ledger/report')
    z,r=init(s) if a.cmd=='init' else poll(load(a.ledger_in),s)
    dump(a.ledger_out,z);dump(a.report_out,r)
    print(json.dumps({k:v for k,v in r.items() if k not in ('events','candidates')},indent=2))
if __name__=='__main__':main()

