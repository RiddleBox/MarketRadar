from __future__ import annotations
import argparse, datetime as dt, hashlib, io, json, pathlib, re, sys, urllib.request, zipfile
from collections import Counter, defaultdict
MANIFEST='https://api.fda.gov/download.json'
ALLOWED='https://download.open.fda.gov/drug/shortages/'
DATEFIELDS=('initial_posting_date','change_date','update_date')
MATERIAL=('generic_name','proprietary_name','company_name','package_ndc','dosage_form','strength','presentation','availability','status','shortage_reason','related_info','resolved_note','discontinued_date')
def now(): return dt.datetime.now(dt.timezone.utc).isoformat()
def sha(b): return hashlib.sha256(b).hexdigest()
def canonical(obj): return json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode('utf-8')
def nh(obj): return sha(canonical(obj))
def norm(value): return ' '.join(str(value or '').split()).casefold()
def parse(d):
    if not d or not str(d).strip(): return None
    for fmt in ('%m/%d/%Y','%Y-%m-%d'):
        try: return dt.datetime.strptime(str(d).strip(),fmt).date()
        except ValueError: pass
    raise ValueError(f'unparseable source date: {d!r}')
def write(p,obj):
    p.write_bytes(json.dumps(obj,ensure_ascii=False,indent=2,sort_keys=True).encode()+b'\n')
def get(url,p,log):
    start=now()
    req=urllib.request.Request(url,headers={'User-Agent':'MarketRadar prospective research pilot/1.0','Accept':'*/*'})
    try:
        with urllib.request.urlopen(req,timeout=30) as resp:
            body=resp.read(12_000_001)
            if len(body)>12_000_000: raise ValueError('download exceeds pilot 12MB cap')
            end=now()
            actual_url=resp.geturl()
            if not(actual_url==MANIFEST or actual_url.startswith(ALLOWED)):
                raise ValueError(f'redirect outside allowed official source: {actual_url}')
            p.write_bytes(body)
            rec={'requested_url':url,'final_url':actual_url,'request_start_utc':start,'read_completed_utc':end,'http_status':resp.status,'headers':dict(resp.headers),'bytes':len(body),'sha256':sha(body),'local_file':p.name}
            log.append(rec); return body,rec
    except Exception as e:
        log.append({'requested_url':url,'request_start_utc':start,'failed_at_utc':now(),'error':repr(e)}); raise
def build_records(rows,obs,lo,hi):
    selected={}; bad=[]; cov=defaultdict(list)
    for row_index,(partition_name,row) in enumerate(rows):
        parsed={}; errs=[]
        for name in DATEFIELDS:
            try: parsed[name]=parse(row.get(name))
            except ValueError as e: errs.append(str(e))
            if parsed.get(name): cov[name].append(parsed[name])
        row_hash=nh(row)
        ref={'partition':partition_name,'global_row_index':row_index}
        if errs:
            bad.append({'ref':ref,'raw_row_sha256':row_hash,'errors':errs})
        matched={k:v.isoformat() for k,v in parsed.items() if v and lo<=v<=hi}
        if not matched: continue
        brand=norm(row.get('generic_name')); company=norm(row.get('company_name'))
        ndc=norm(row.get('package_ndc'))
        fk=nh([brand,norm(row.get('dosage_form'))])[:20]
        if not brand: fk='unknown-'+row_hash[:20]
        key=[brand,company,ndc]
        if not ndc or not company or not brand:
            key += [norm(row.get('dosage_form')),row.get('strength'),norm(row.get('presentation'))]
        pid=nh(key)[:32]
        if row_hash in selected:
            selected[row_hash]['source_refs'].append(ref)
            continue
        selected[row_hash]={'raw_row_sha256':row_hash,'source_refs':[ref],'source_dates_in_window':matched,'first_observed_utc':obs,'historical_first_seen':None,'family_id':fk,'presentation_identity':pid,'material_state_hash':nh({k:row.get(k) for k in MATERIAL}),'record':row}
    coverage={k:{'valid_count':len(cov[k]),'min':min(cov[k]).isoformat() if cov[k] else None,'max':max(cov[k]).isoformat() if cov[k] else None} for k in DATEFIELDS}
    return list(selected.values()),bad,coverage
def run(args):
    out=pathlib.Path(args.out)
    out.mkdir(parents=True,exist_ok=False)
    print('capture_dir',out)
    log=[]; result={'protocol':'FDA-DS-v1','window_start':args.start,'window_end':args.end,'started_utc':now(),'classification':'unavailable','errors':[]}
    try:
        lo=dt.date.fromisoformat(args.start); hi=dt.date.fromisoformat(args.end)
        if hi-lo!=dt.timedelta(days=6):raise ValueError('fixed seven-date window required')
        m,rm=get(MANIFEST,out/'manifest-before.json',log); mj=json.loads(m)['results']['drug']['shortages']
        parts=mj['partitions']
        if not len(parts) or len(parts)>10:raise ValueError('no partition or above bounded pilot cap')
        counts=[]; rows=[]
        for idx,part in enumerate(parts):
            url=part['file']
            if not url.startswith(ALLOWED) or not url.endswith('.json.zip'):raise ValueError('unexpected partition url')
            filename=f'raw-{idx+1:02d}.json.zip'
            b,rb=get(url,out/filename,log)
            with zipfile.ZipFile(io.BytesIO(b)) as z:
                if z.testzip():raise ValueError('CRC bad')
                entries=[i for i in z.infolist() if not i.is_dir()]
                if len(entries)!=1 or not entries[0].filename.endswith('.json') or entries[0].file_size>50_000_000:raise ValueError('unexpected JSON shard')
                data=json.loads(z.read(entries[0]))
            recs=data['results']
            if len(recs)!=int(part['records']):raise ValueError(f'manifest record count mismatch {len(recs)} vs {part["records"]}')
            rows.extend((filename,r) for r in recs)
            counts.append({'name':filename,'records':len(recs),'manifest_records':part['records'],'record_first_observed_utc':rb['read_completed_utc'],'source_json_meta':data.get('meta',{})})
        m2,rm2=get(MANIFEST,out/'manifest-after.json',log)
        if json.loads(m2)['results']['drug']['shortages']!=mj:raise ValueError('source changed during capture')
        if len(rows)!=int(mj['total_records']):raise ValueError('manifest total mismatch')
        # One-partition pilot uses actual one response completion time; future shards have a conservative complete-collection visibility timestamp.
        obs=max(p['record_first_observed_utc'] for p in counts)
        selected,bad,coverage=build_records(rows,obs,lo,hi)
        families=defaultdict(list)
        for r in selected:families[r['family_id']].append({k:r[k] for k in ('raw_row_sha256','presentation_identity','material_state_hash')})
        counts_status=Counter(norm(r['record'].get('status')) for r in selected)
        counts_avail=Counter(norm(r['record'].get('availability')) for r in selected)
        counts_update=Counter(norm(r['record'].get('update_type')) for r in selected)
        lag=dt.date.fromisoformat(mj['export_date'])<hi
        result.update({'manifest_entry':mj,'shards':counts,'cohort_first_observed_utc':obs,'capture_record_count':len(rows),'matched_unique_rows':len(selected),'matched_source_row_count':sum(len(r['source_refs']) for r in selected),'matched_family_count':len(families),'matched_presentation_id_count':len({r['presentation_identity'] for r in selected}),'unparseable_date_rows':len(bad),'date_field_coverage':coverage,'manifest_export_lags_window_end':lag,'status_counts':dict(counts_status),'availability_counts':dict(counts_avail),'update_type_counts':dict(counts_update),'classification':'date_parse_incomplete' if bad else 'publisher_export_lag' if lag else 'complete_snapshot_matching_rule_not_complete_event_history'})
        write(out/'selected.json',selected); write(out/'family-index.json',families); write(out/'bad-dates.json',bad)
    except Exception as e:
        result['errors'].append(repr(e)); print('FAILED',repr(e),file=sys.stderr)
    finally:
        result.update({'requests':log,'finished_utc':now()});write(out/'receipt.json',result)
    print(json.dumps({k:v for k,v in result.items() if k not in ('requests','shards','manifest_entry')},indent=2))
    if result['classification']=='unavailable':return 2
    return 0
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--start',required=True);p.add_argument('--end',required=True);p.add_argument('--out',required=True);sys.exit(run(p.parse_args()))

