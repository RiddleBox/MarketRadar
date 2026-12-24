"""Offline feasibility only. Python >=3.10, stdlib. No networking or order functions."""
import argparse, csv, hashlib, io, json, math, random, re, statistics as st, zipfile
from pathlib import Path

URL = "https://mba.tuck.dartmouth.edu/pages/Faculty/ken.french/ftp_202412/F-F_Research_Data_Factors_CSV.zip"
SHA = "fc9e41cc3b66c62fa8f565a01fb4c8c0d7962c777303c46b8ab7102190b98ea2"
COSTS = (0, 10, 50)
DEV, HOLDOUT = (192801, 200612), (200701, 202412)

def load(p):
    blob=Path(p).read_bytes()
    if hashlib.sha256(blob).hexdigest()!=SHA:
        raise ValueError("Different source vintage/zip: do not silently overwrite.")
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        with z.open("F-F_Research_Data_Factors.CSV") as src:
            rows=[]
            for line in csv.reader(io.TextIOWrapper(src,encoding="ascii")):
                if not line or not re.fullmatch(r"\d{6}",line[0].strip()): continue
                ym=int(line[0].strip()); excess=float(line[1])/100; cash=float(line[4])/100
                if excess<=-.99 or cash<=-.99 or len(line)!=5: raise ValueError("Missing value")
                rows.append((ym,excess+cash,cash))
    if len(rows)!=1182 or rows[0][0]!=192607 or rows[-1][0]!=202412:
        raise ValueError("Unexpected coverage")
    for (a,*_),(b,*_) in zip(rows,rows[1:]):
        expected=(a//100+1)*100+1 if a%100==12 else a+1
        if b!=expected:
            raise ValueError("Gap or duplicate month")
    return rows

def weights(rows,lag):
    """Primary lag=2: e.g. Nov 30 signal, Dec waiting, Jan holding return.
    lag=1 is an idealized sensitivity: excludes Jan return but boundary fill unverified."""
    if lag not in (1,2): raise ValueError("unregistered lag")
    levels=[]; px=1
    for _,r,_ in rows:
        px *= 1+r; levels.append(px)
    w=[]
    for t in range(len(rows)):
        end=t-lag
        if end<9: w.append(None); continue
        w.append(float(levels[end]>st.mean(levels[end-9:end+1]))) # equality cash
    return w

def path(rows,w,period,bps):
    """All legs start cash and end liquidated. Equity-leg turnover includes drift;
    fee model is proportional to target-vs-drift notional on pre-fee wealth."""
    ret=[]; turnovers=[]; exp=[]; old=0.
    for i,(ym,re_,rf) in enumerate(rows):
        if not period[0]<=ym<=period[1]: continue
        new=w[i]
        if new is None or not 0<=new<=1: raise ValueError("missing weight")
        turn=abs(new-old); gross=new*(1+re_)+(1-new)*(1+rf)
        factor=gross*(1-turn*bps/10000); old=new*(1+re_)/gross
        if ym==period[1]:
            factor*=1-old*bps/10000; turn+=old
        ret.append(factor-1); turnovers.append(turn); exp.append(new)
    return ret,turnovers,exp

def summary(path_data):
    ret,turn,exp=path_data; wealth=hi=1.; dd=0.
    for r in ret:
        wealth*=1+r; hi=max(hi,wealth); dd=min(dd,wealth/hi-1)
    return {"months":len(ret),"cagr_pct":100*(wealth**(12/len(ret))-1),
        "annualized_vol_pct":100*st.stdev(ret)*math.sqrt(12),"max_drawdown_pct":100*dd,
        "mean_net_month_pct":100*st.mean(ret),"positive_month_fraction":st.mean(x>0 for x in ret),
        "one_way_equity_turnover":sum(turn),"avg_exposure":st.mean(exp)}

def paired_block_month_diff(t,m):
    diff=[100*(a-b) for a,b in zip(t,m,strict=True)]
    n=len(diff); k=12; rnd=random.Random(971); means=[]
    for _ in range(3000):
        sample=[]
        while len(sample)<n:
            j=rnd.randrange(n); sample.extend(diff[(j+i)%n] for i in range(k))
        means.append(st.mean(sample[:n]))
    means.sort()
    return {"months":n,"mean_monthly_difference_pct_points":st.mean(diff),"descriptive_p025":means[74],"descriptive_p975":means[2924],"block_months":k,"draws":3000,"seed":971}

def run(rows):
    w={lag:weights(rows,lag) for lag in (1,2)}
    dev_exposure=st.mean(v for row,v in zip(rows,w[2]) if DEV[0]<=row[0]<=DEV[1])
    named={"trend_lag2_primary":w[2],"trend_lag1_boundary_sensitivity":w[1],"equity":[1.]*len(rows),
           "cash":[0.]*len(rows),"frozen_dev_equity_weight":[dev_exposure]*len(rows)}
    out={"zip_sha256":SHA,"url":URL,"dev_reference_equity_weight":dev_exposure,"segments":{}}
    for period in (DEV,HOLDOUT):
        key=f"{period[0]}-{period[1]}"; out["segments"][key]={}
        for bps in COSTS:
            results={name:path(rows,v,period,bps) for name,v in named.items()}
            combined={name:summary(p) for name,p in results.items()}
            if bps==10 and period==HOLDOUT:
                combined["paired_primary_minus_reference"]=paired_block_month_diff(results["trend_lag2_primary"][0],results["frozen_dev_equity_weight"][0])
            out["segments"][key][str(bps)]=combined
    return out

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file",help="Official Dec 2024 French archive ZIP; exact hash pinned")
    parser.add_argument("--paths",type=Path,help="Optional local CSV with holdout primary path and paired paths, 10bp")
    args=parser.parse_args(); rows=load(args.file); result=run(rows)
    if args.paths:
        ws=weights(rows,2); match=result["dev_reference_equity_weight"]
        idx=[i for i,row in enumerate(rows) if HOLDOUT[0]<=row[0]<=HOLDOUT[1]]
        named={"primary":ws,"equity":[1.]*len(rows),"reference":[match]*len(rows),"cash":[0.]*len(rows)}
        rr={k:path(rows,v,HOLDOUT,10)[0] for k,v in named.items()}
        wealth=dict.fromkeys(named,1.); previous=0.
        with args.paths.open("w",encoding="utf-8",newline="") as o:
            writer=csv.writer(o)
            writer.writerow(["month","signal_latest_month","primary_equity_weight","boundary_action","terminal_exit"]+
                            [f"{s}_{k}" for k in named for s in ("net_month_return","end_wealth")])
            for j,i in enumerate(idx):
                wt=ws[i]; action=("enter" if wt>previous else "exit" if wt<previous else "hold")
                row=[rows[i][0],rows[i-2][0],wt,action,int(j==len(idx)-1 and wt>0)]
                for k,rets in rr.items():
                    wealth[k]*=1+rets[j]; row.extend([rets[j],wealth[k]])
                writer.writerow(row); previous=wt
    print(json.dumps(result,indent=2))
