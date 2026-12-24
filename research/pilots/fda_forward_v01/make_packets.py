import json, pathlib, zipfile, collections
from fda_capture import nh, norm, MATERIAL, parse, build_records
P=pathlib.Path(__file__).parent
c=P/'capture'
r=json.loads((c/'receipt.json').read_text())
assert r['classification']=='complete_snapshot_matching_rule_not_complete_event_history'
raw=[]
for shard in r['shards']:
    with zipfile.ZipFile(c/shard['name']) as z:
        raw.extend((shard['name'],row) for row in json.loads(z.read(z.namelist()[0]))['results'])
selected=json.loads((c/'selected.json').read_text())
families={t['family_id'] for t in selected}
smap={t['raw_row_sha256']:t for t in selected}
by=collections.defaultdict(dict)
for idx,(partition,row) in enumerate(raw):
    rawhash=nh(row)
    fk=nh([norm(row.get('generic_name')),norm(row.get('dosage_form'))])[:20]
    if not norm(row.get('generic_name')):fk='unknown-'+rawhash[:20]
    if fk not in families:continue
    rec=by[fk].get(rawhash)
    if rec:
        rec['source_refs'].append({'partition':partition,'global_row_index':idx});continue
    rec={k:row.get(k) for k in (*MATERIAL,'update_type','initial_posting_date','update_date','change_date')}
    rec.update({'raw_row_sha256':rawhash,'material_state_hash':nh({k:row.get(k) for k in MATERIAL}),'source_refs':[{'partition':partition,'global_row_index':idx}],'cohort_trigger':rawhash in smap,
    'first_observed_utc':r['cohort_first_observed_utc'],'historical_first_seen':None,'source_dates_in_window':smap.get(rawhash,{}).get('source_dates_in_window',{})})
    by[fk][rawhash]=rec
def annotate(records):
    trigger=[x for x in records if x['cohort_trigger']]
    changed=[x for x in trigger if norm(x['update_type']) in {'new','revised'}]
    if not changed:return 'NO_NEW_VERSION_SIGNAL_REVERIFIED_ONLY','Reverified only in the initial snapshot; no prior material-state diff exists.'
    if any(norm(x['availability']).startswith(('unavailable','limited availability')) and norm(x['status'])=='current' for x in changed):
        return 'WATCH_CURRENT_RESTRICTION','Current availability constraint reported; no market signal, no evidence of net family shortfall or downstream customer.'
    if any(norm(x['status'])=='to be discontinued' for x in changed):
        return 'WATCH_ANNOUNCED_DISCONTINUATION','An announcement about future presentation availability, not proof of an executed stop or aggregate shortfall.'
    return 'WATCH_STATUS_UPDATE','New/revised FDA status; an available presentation or resolved status is not evidence of change relative to a prior snapshot.'
def save(p,obj):p.write_text(json.dumps(obj,ensure_ascii=False,indent=2,sort_keys=True)+'\n',encoding='utf-8')
out=P/'family-packets'
out.mkdir(exist_ok=False)
index=[]
for f,rows in sorted(by.items()):
    rs=list(sorted(rows.values(),key=lambda t:t['raw_row_sha256']))
    match=sum(t['cohort_trigger'] for t in rs)
    gate,reason=annotate(rs)
    pkt={
      'schema':'FDA-DS-forecast-packet-v1','family_id':f,'family_label':{'generic_name':rs[0]['generic_name'],'dosage_form':rs[0]['dosage_form']},
      'grouping_warning':'Same exact normalized generic/dosage form is only a cluster; not proof different routes, strengths, presentations or manufacturers are substitutable.',
      'collector_first_observed_utc':r['cohort_first_observed_utc'],'snapshot_source':'https://download.open.fda.gov/drug/shortages/drug-shortages-0001-of-0001.json.zip','snapshot_sha256':r['requests'][1]['sha256'],
      'upstream_source_limit':'FDA Drug Shortages collects manufacturer-reported availability; listing and current/resolved status are not measured demand/production or a named customer relationship. No population-level medical decision is supported.',
      'scope':'All rows for this normalized family in raw snapshot; only cohort_trigger rows matched 12/17–12/23. Context rows do not count as new events. No prior snapshot, so new/revised text is classification by source, not independently validated state change.',
      'intake_gate':gate,'gate_reason':reason,'matched_record_count':match,'full_family_unique_record_count':len(rs),
      'allowed_context':{},'verified_independent_target':None,'registration_rule':'Both arms use same packet hash. Without named independent operational target AND exposure evidence, PRIMARY forecast must abstain TARGET_MISSING. Conditional hypothesis may be recorded but not scored. No new signal: abstain NO_NEW_VERSION_SIGNAL. No outside browsing.',
      'records':rs}
    save(out/(f+'.json'),pkt)
    index.append({'family_id':f,'label':pkt['family_label'],'intake_gate':gate,'matched_rows':match,'all_same_family_context_rows':len(rs),'file':f'family-packets/{f}.json'})
save(P/'packet-index.json',index)
print('family packet counts:',dict(collections.Counter(x['intake_gate'] for x in index)))
print('matched rows:',sum(x['matched_rows'] for x in index),'all context rows:',sum(x['all_same_family_context_rows'] for x in index))

