"""Small independent first-party API timestamp/price audit of six fixed UTC anchors.
No authentication, no orders, no credential use; no download if service refuses.
"""
import csv,datetime as dt,hashlib,json,math,pathlib,time,urllib.parse,urllib.request,zipfile
D=pathlib.Path(__file__).parent
anchors=[dt.datetime(y,m,15,2 if m==1 else 12,tzinfo=dt.timezone.utc) for y in (2022,2023,2024) for m in (1,7)]
planned={int(t.timestamp())+d for t in anchors for d in (-7260,-60,60,7260)}
source={}
with zipfile.ZipFile(D/'kaggle_v706.zip') as z,z.open('btcusd_1-min_data.csv') as b:
    for raw in b:
        try: t=int(float(raw.split(b',',1)[0]))
        except ValueError:continue
        if t in planned:
            vals=list(map(float,raw.split(b',')));source[t]=vals[1:]
checks=[];errors=[]
for t in anchors:
    base=int(t.timestamp());start=base-7260;end=base+7260
    url='https://www.bitstamp.net/api/v2/ohlc/btcusd/?'+urllib.parse.urlencode({'step':60,'start':start,'end':end,'limit':243})
    try:
        with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Private research historical OHLC verifier'}),timeout=35) as f:
            body=f.read(2_000_000);rows=json.loads(body)['data']['ohlc']
        by={int(v['timestamp']):[float(v[k]) for k in ('open','high','low','close','volume')] for v in rows}
        for d in (-7260,-60,60,7260):
            x=base+d; original=source.get(x);confirmed=by.get(x)
            match=original is not None and confirmed is not None and all(math.isclose(a,b,rel_tol=1e-9,abs_tol=1e-8) for a,b in zip(original,confirmed))
            checks.append({'time_utc':dt.datetime.fromtimestamp(x,dt.timezone.utc).isoformat(),'available_both':original is not None and confirmed is not None,'all_ohlcv_match':match,'price_ohlc_match':original is not None and confirmed is not None and all(math.isclose(a,b,rel_tol=1e-9,abs_tol=1e-8) for a,b in zip(original[:4],confirmed[:4])),'kaggle':original,'bitstamp':confirmed,'source_url':url})
    except Exception as e:
        errors.append({'anchor':t.isoformat(),'kind':type(e).__name__,'error':str(e)[:150]})
    time.sleep(1)
result={'checked_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'planned_records':len(planned),'source_records':len(source),'returned_checks':len(checks),'available_both':sum(x['available_both'] for x in checks),'exact_ohlc_matches':sum(x['price_ohlc_match'] for x in checks),'exact_ohlcv_matches':sum(x['all_ohlcv_match'] for x in checks),'errors':errors,'checks':checks}
(D/'bitstamp_anchor_audit.json').write_text(json.dumps(result,indent=2)+'\n');print({k:v for k,v in result.items() if k!='checks'})
