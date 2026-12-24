import datetime as dt,hashlib,json,pathlib
from snapshot_diff import identity,material_hash,raw_hash
p=pathlib.Path('market-radar-fda-v2-20261224')
original=pathlib.Path('market-radar-live-fda-20261224')
logs=json.loads((p/'enrichment-input.json').read_text())
now=dt.datetime.now(dt.timezone.utc).isoformat()
def h(x):return hashlib.sha256(x).hexdigest()
def save(path,obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,sort_keys=True,indent=2)+'\n',encoding='utf-8')
ids={x['family_id']:x for x in logs}
index=json.loads((original/'packet-index.json').read_text())
registry=[];out=p/'common-enriched-packets';out.mkdir(exist_ok=False)
for entry in sorted(index,key=lambda t:t['family_id']):
    f=entry['family_id'];pkt=json.loads((original/entry['file']).read_text())
    source=ids.get(f)
    accepted=source['accepted_primary_sources'] if source else []
    for src in accepted:
        src['review_frozen_utc']=now
        src['note_sha256']=h(json.dumps({k:v for k,v in src.items() if k!='note_sha256'},sort_keys=True,ensure_ascii=False,separators=(',',':')).encode())
    pkt['allowed_context']={'accepted_primary_source_notes':accepted,'bounded_search_summary':source['returned_reference_count'] if source else 0,'max_extra_primary_docs':2,'target_id':None,'evidence_freeze_utc':now}
    pkt['verified_independent_target']=None
    reason='NO_NEW_VERSION_SIGNAL' if not source else 'TARGET_MISSING'
    path=out/(f+'.json');save(path,pkt)
    registry.append({'family_id':f,'label':entry['label'],'intake_gate':entry['intake_gate'],'candidate_enrichment_checked':bool(source),'accepted_primary_source_count':len(accepted),'common_packet_file':str(path.relative_to(p)),'common_packet_sha256':h(path.read_bytes()),'eligibility_disposition_both_arms':'ABSTAIN','abstention_reason':reason,'coordinate_gate_only_not_independent_prediction':True,'registered_at_utc':now,'forecast_registered':False,'forecast_horizon_end_utc':None,'target_id':None})
for s in logs:
    s['raw_retrieval_limit']='Rendered official text and version reference only. Optional direct download of one DailyMed SPL XML (Topotecan setid b23b46f5-c276-47f5-8bbd-940680b3f579) timed out via HTTPS; no source bytes or fabricated content hash. Primary data snapshot FDA has complete unmodified bytes independently.'
save(p/'enrichment-log.json',logs)
save(p/'registration.json',{'mode':'intake gate coordinator only; no forecasts run; not A/B model results','actual_cohort_first_observed_utc':'2026-12-24T11:39:40.593144+00:00','register_freeze_utc':now,'entries':registry})
s=json.loads((original/'capture/selected.json').read_text())
idmap=[{'family_id':r['family_id'],'v1_presentation_identity':r['presentation_identity'],'v2_presentation_identity':identity(r['record'])[0],'v1_raw_row_sha256':r['raw_row_sha256'],'v2_raw_row_sha256':raw_hash(r['record']),'v2_normalized_material_sha256':material_hash(r['record'])} for r in s]
assert all(r['v1_raw_row_sha256']==r['v2_raw_row_sha256'] for r in idmap)
save(p/'v1-v2-trigger-identity-map.json',idmap)
assert len(registry)==31 and sum(x['candidate_enrichment_checked'] for x in registry)==11 and all(x['eligibility_disposition_both_arms']=='ABSTAIN' and not x['forecast_registered'] for x in registry)
print('register:',len(registry),'common evidence packets:',len(list(out.glob('*.json'))),'enriched:',sum(x['candidate_enrichment_checked'] for x in registry),'formal forecasts:',sum(x['forecast_registered'] for x in registry), 'saved',now)

