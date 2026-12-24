#!/usr/bin/env python3
"""Private historical test only; see frozen design and original-source attribution.
No live account/trading functions. Requires Python and NumPy.
"""
import argparse,csv,hashlib,json,math,zipfile,datetime as dt
from dataclasses import dataclass
from pathlib import Path
import numpy as np

MINUTE=60; STEP=7200; ENTRY=60; EXIT=7260; SIGMA_MULT=2.0
COST_BPS=(0,15,35,65); PRIMARY=35; MIN_COVERAGE=.995
UTC=dt.timezone.utc

def stamp(s): return int(dt.datetime.fromisoformat(s).replace(tzinfo=UTC).timestamp())
def utc(t): return dt.datetime.fromtimestamp(int(t),UTC).isoformat()
DEV_START=stamp('2022-01-01'); HOLD_START=stamp('2023-01-01'); END=stamp('2025-01-01')
SOURCE_START=DEV_START-EXIT
EXPECTED_RAW_SHA='c3ea6522e69673da38baf88755644d546363e8a96ac60f9e7dafe003c890817f'

@dataclass
class Bars:
    start:int; stop:int; op:np.ndarray; close:np.ndarray; vol:np.ndarray; valid:np.ndarray
    @classmethod
    def empty(cls,start,stop):
        n=(stop-start)//60
        return cls(start,stop,*[np.full(n,np.nan) for _ in range(3)],np.zeros(n,dtype=bool))
    def idx(self,t):
        if t%60 or not self.start<=t<self.stop:return None
        return (t-self.start)//60
    def traded(self,t):
        i=self.idx(t)
        return i is not None and bool(self.valid[i]) and self.vol[i]>0
    def price(self,t):
        if not self.traded(t):raise ValueError('no observed traded minute at requested event')
        return float(self.op[self.idx(t)])

def sha256file(p):
    h=hashlib.sha256()
    with open(p,'rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()

def load_zip(path):
    bars=Bars.empty(SOURCE_START,END)
    duplicate=np.zeros(len(bars.valid),dtype=bool); seen=np.zeros(len(bars.valid),dtype=bool)
    raw_hash=hashlib.sha256(); rows=0; bad=0; duplicate_rows=0; global_reverse=0; last=None
    with zipfile.ZipFile(path) as z:
        files=[n for n in z.namelist() if n.endswith('.csv')]
        if len(files)!=1 or Path(files[0]).name!='btcusd_1-min_data.csv':raise ValueError('unexpected source CSV/schema')
        with z.open(files[0]) as f:
            raw=f.readline();raw_hash.update(raw)
            header=raw.decode('utf-8-sig').strip().split(',')
            if [x.strip().lower() for x in header]!=['timestamp','open','high','low','close','volume']:
                raise ValueError(f'unexpected header {header}')
            for raw in f:
                raw_hash.update(raw); rows+=1
                first=raw.split(b',',1)[0]
                ts=float(first); t=int(ts)
                if t!=ts or t%60:raise ValueError('noninteger or non-minute timestamp')
                if last is not None and t<last:global_reverse+=1
                last=t
                i=bars.idx(t)
                if i is None:continue
                if seen[i]:
                    duplicate[i]=True;duplicate_rows+=1;bars.valid[i]=False;continue
                seen[i]=True
                try:
                    _,o,h,l,c,v=map(float,raw.strip().split(b','))
                    good=all(math.isfinite(x) for x in (o,h,l,c,v)) and min(o,h,l,c)>0 and v>=0 and l<=min(o,c)<=max(o,c)<=h
                except (ValueError,TypeError):good=False
                if not good:bad+=1;continue
                bars.valid[i]=True;bars.op[i]=o;bars.close[i]=c;bars.vol[i]=v
    bars.valid[duplicate]=False
    raw_digest=raw_hash.hexdigest()
    if raw_digest!=EXPECTED_RAW_SHA:raise ValueError('pinned v706 CSV SHA mismatch: '+raw_digest)
    meta={'zip_sha256':sha256file(path),'csv_sha256':raw_digest,'csv_rows':rows,'global_out_of_order_rows':global_reverse,'duplicate_rows_in_window':duplicate_rows,'malformed_ohlcv_rows_in_window':bad}
    for a,b,name in [(DEV_START,HOLD_START,'calibration'),(HOLD_START,stamp('2024-01-01'),'holdout_2023'),(stamp('2024-01-01'),END,'holdout_2024'),(HOLD_START,END,'holdout_total')]:
        i,j=bars.idx(a),(b-bars.start)//60; vals=bars.valid[i:j]
        meta[name]={'expected_minutes':j-i,'valid_minutes':int(vals.sum()),'missing_or_invalid_minutes':int((~vals).sum()),'coverage':float(vals.mean()),'valid_zero_volume_minutes':int((vals & (bars.vol[i:j]==0)).sum())}
    return bars,meta

def slots(bars,start,stop):
    # Fixed, even-hour UTC signal times. Require nominal exit inside split.
    if start%STEP:raise ValueError('unaligned period')
    invalid=np.concatenate(([0],np.cumsum(~bars.valid,dtype=np.int64)))
    out=[]
    for t in range(start,stop-EXIT,STEP):
        i=bars.idx(t-EXIT);j=bars.idx(t-60)
        if i is None or j is None or not bars.traded(t-EXIT) or not bars.traded(t-60) or invalid[j+1]-invalid[i]>0:
            out.append((t,None));continue
        out.append((t,float(bars.close[j]/bars.close[i]-1)))
    return out

def coin(t,p):
    # Deterministic, slot-keyed precommitted randomization, independent of price.
    v=int.from_bytes(hashlib.sha256(f'971:{t}'.encode()).digest()[:8], 'big')/2**64
    return v<p

def trade_net(gross,cost_bps): return (1+gross)*(1-cost_bps/10000)**2-1

def execute(bars,choices,stop,selector):
    rows=[]; info={'scheduled_slots':len(choices),'missing_signal_slots':0,'signals':0,'entry_unavailable':0,'prior_delayed_exit_overlap':0,'delayed_exits':0,'unresolved_exits':0}
    last_exit=-1
    for t,s in choices:
        if s is None:info['missing_signal_slots']+=1;continue
        if not selector(t,s):continue
        info['signals']+=1
        entry=t+ENTRY; nominal=t+EXIT
        if entry<last_exit:info['prior_delayed_exit_overlap']+=1;continue
        if not bars.traded(entry):info['entry_unavailable']+=1;continue
        actual=nominal
        while actual<stop and not bars.traded(actual):actual+=60
        if actual>=stop:
            info['unresolved_exits']+=1;break
        if actual!=nominal:info['delayed_exits']+=1
        buy,sell=bars.price(entry),bars.price(actual)
        rows.append({'signal_time':t,'signal_return':s,'entry':entry,'nominal_exit':nominal,'exit':actual,'buy_open':buy,'sell_open':sell,'gross_return':sell/buy-1})
        last_exit=actual
    info['filled_roundtrips']=len(rows)
    return rows,info

def mark_dd(bars,rows,cost):
    wealth=peak=1.;dd=0.;missing=0; f=(1-cost/10000)**2
    for tr in rows:
        i,j=bars.idx(tr['entry']),bars.idx(tr['exit'])
        if i is None or j is None:raise ValueError('trade outside marked data')
        c=bars.close[i:j]; ok=bars.valid[i:j];missing+=int((~ok).sum())
        # Observed close-based liquidation-value proxy (both cost sides applied).
        path=wealth*f*c[ok]/tr['buy_open'];wealth*=1+trade_net(tr['gross_return'],cost)
        path=np.concatenate(([peak],path,[wealth])); high=np.maximum.accumulate(path)
        dd=min(dd,float(np.min(path/high-1)));peak=float(high[-1])
    return dd,missing

def summarize(bars,rows,start,stop,cost,mark=True):
    ret=np.asarray([trade_net(r['gross_return'],cost) for r in rows],dtype=float)
    if not len(ret):return {'roundtrips':0,'net_expectation_bps':None,'win_rate':None,'exposure':0.,'net_total_return':0.,'profit_factor':None,'marked_drawdown':0.,'missing_mark_minutes':0}
    plus=ret[ret>0];minus=ret[ret<0];gross=np.asarray([r['gross_return'] for r in rows]);w=np.concatenate(([1.],np.cumprod(1+ret)))
    be=(1-1/math.sqrt(1+float(gross.mean())))*10000
    md,missing=mark_dd(bars,rows,cost) if mark else (None,None)
    return {'roundtrips':len(rows),'gross_expectation_bps':float(gross.mean()*10000),'net_expectation_bps':float(ret.mean()*10000),'win_rate':float((ret>0).mean()),'mean_win_bps':float(plus.mean()*10000) if len(plus) else None,'mean_loss_bps':float(minus.mean()*10000) if len(minus) else None,'profit_factor':float(plus.sum()/(-minus.sum())) if len(minus) else None,'break_even_one_way_bps':be,'net_total_return':float(w[-1]-1),'exit_equity_drawdown':float(np.min(w/np.maximum.accumulate(w)-1)),'marked_drawdown':md,'missing_mark_minutes':missing,'exposure':sum(r['exit']-r['entry'] for r in rows)/(stop-start)}

def weekly_interval(rows,control,start,stop,cost=PRIMARY,draws=3000):
    n=math.ceil((stop-start)/(7*86400)); arrays=[]
    for items in (rows,control):
        sums=np.zeros(n); nums=np.zeros(n)
        for r in items:
            k=(r['entry']-start)//(7*86400);sums[k]+=trade_net(r['gross_return'],cost)*10000;nums[k]+=1
        arrays.append((sums,nums))
    idx=np.random.default_rng(971).integers(0,n,size=(draws,n))
    a=[]
    for s,num in arrays:
        cnt=num[idx].sum(axis=1); a.append(np.divide(s[idx].sum(axis=1),cnt,out=np.full(draws,np.nan),where=cnt>0))
    def pct(v):
        good=v[np.isfinite(v)]; return [float(x) for x in np.percentile(good,[2.5,97.5])] if len(good) else None
    return {'weeks':n,'draws':draws,'seed':971,'unit':'whole chronological 7-day UTC blocks, last partial block included; descriptive 95% percentile, not IID trades or forward guarantee','primary_net_mean_bps_interval':pct(a[0]),'paired_reversal_minus_random_net_mean_bps_interval':pct(a[0]-a[1]),'finite_primary_draws':int(np.isfinite(a[0]).sum()),'finite_diff_draws':int(np.isfinite(a[0]-a[1]).sum())}

def buyhold(bars,start,stop):
    a=start+ENTRY;b=stop-60
    while a<b and not bars.traded(a):a+=60
    while b>a and not bars.traded(b):b-=60
    if b<=a:return []
    o,c=bars.price(a),bars.price(b)
    return [{'entry':a,'exit':b,'buy_open':o,'sell_open':c,'gross_return':c/o-1}]

def main():
    p=argparse.ArgumentParser();p.add_argument('zip');p.add_argument('--trades');args=p.parse_args()
    bars,meta=load_zip(args.zip)
    dev=slots(bars,DEV_START,HOLD_START); hold=slots(bars,HOLD_START,END)
    past=[s for t,s in dev if s is not None];sigma=float(np.std(past,ddof=1)); limit=2*sigma
    if not sigma>0:raise ValueError('invalid calibrated sigma')
    train_count=sum(s<=-limit for s in past); p_random=train_count/len(past)
    decisions={'reversal':lambda t,s:s<=-limit,'mirror_positive_shock':lambda t,s:s>=limit,'random_train_frequency':lambda t,s:coin(t,p_random)}
    result={'research_only':True,'dataset':meta,'calibration':{'start':utc(DEV_START),'stop':utc(HOLD_START),'scheduled':len(dev),'valid_returns':len(past),'sigma':sigma,'sigma_multiple':2,'absolute_threshold':limit,'negative_signals':train_count,'random_frequency':p_random,'positive_signals':sum(s>=limit for s in past)},'holdout':{'start':utc(HOLD_START),'stop':utc(END)},'cost_assumption_bps_one_way':list(COST_BPS),'primary_cost_bps':PRIMARY,'strategies':{}}
    all_rows={}
    for name,sel in decisions.items():
        rows,counts=execute(bars,hold,END,sel);all_rows[name]=rows
        # No unresolved exits -> meaningful performance stats; otherwise diagnostic-only.
        result['strategies'][name]={'audit':counts,'costs':{str(c):summarize(bars,rows,HOLD_START,END,c) for c in COST_BPS},'entry_year_at_primary':{str(y):summarize(bars,[r for r in rows if stamp(f'{y}-01-01')<=r['entry']<stamp(f'{y+1}-01-01')],stamp(f'{y}-01-01'),stamp(f'{y+1}-01-01'),PRIMARY) for y in (2023,2024)}}
    bh=buyhold(bars,HOLD_START,END)
    result['buy_and_hold_context']={str(c):summarize(bars,bh,HOLD_START,END,c) for c in COST_BPS};result['cash_context']={'net_total_return':0,'interest':0,'exposure':0}
    result['uncertainty']=weekly_interval(all_rows['reversal'],all_rows['random_train_frequency'],HOLD_START,END)
    rr=result['strategies']['reversal'];ci=result['uncertainty'];data_gate=all(meta[k]['coverage']>=MIN_COVERAGE for k in ('calibration','holdout_2023','holdout_2024')) and all(result['strategies'][k]['audit']['unresolved_exits']==0 for k in decisions)
    mean=rr['costs'][str(PRIMARY)]['net_expectation_bps']; yrs=[r['net_expectation_bps'] for r in rr['entry_year_at_primary'].values()]
    qualified=data_gate and mean is not None and mean>0 and ci['primary_net_mean_bps_interval'] is not None and ci['primary_net_mean_bps_interval'][0]>0 and ci['paired_reversal_minus_random_net_mean_bps_interval'] is not None and ci['paired_reversal_minus_random_net_mean_bps_interval'][0]>0 and all(x is not None and x>=0 for x in yrs)
    result['gate']={'data_gate':data_gate,'paper_candidate_gate':qualified,'interpretation':'candidate only, never actual execution or true forward guarantee' if qualified else 'not validated: do not advance or parameter-mine on this holdout'}
    if args.trades:
        fields=['strategy','signal_utc','signal_return','entry_utc','nominal_exit_utc','exit_utc','buy_open','sell_open','gross_return','net_return_primary','wealth_primary']
        with open(args.trades,'w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
            for name,rows in all_rows.items():
                wealth=1.
                for r in rows:
                    net=trade_net(r['gross_return'],PRIMARY);wealth*=1+net
                    w.writerow({'strategy':name,'signal_utc':utc(r['signal_time']),'signal_return':r['signal_return'],'entry_utc':utc(r['entry']),'nominal_exit_utc':utc(r['nominal_exit']),'exit_utc':utc(r['exit']),'buy_open':r['buy_open'],'sell_open':r['sell_open'],'gross_return':r['gross_return'],'net_return_primary':net,'wealth_primary':wealth})
    print(json.dumps(result,indent=2,allow_nan=False))

if __name__=='__main__':main()
