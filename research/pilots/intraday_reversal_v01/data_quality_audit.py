"""Post-replay diagnostic, no hypothesis or parameter changes."""
import intraday_reversal as m, numpy as np,json
b,meta=m.load_zip('kaggle_v706.zip');result={}
for start,stop,name in [(m.DEV_START,m.HOLD_START,'2022'),(m.HOLD_START,m.stamp('2024-01-01'),'2023'),(m.stamp('2024-01-01'),m.END,'2024'),(m.HOLD_START,m.END,'holdout_combined')]:
    slot=m.slots(b,start,stop);reasons={'left_endpoint_only_zero_volume':0,'right_endpoint_only_zero_volume':0,'both_endpoints_zero_volume':0,'other':0};hours={}
    for t,s in slot:
        hour=(t%86400)//3600; total,excluded=hours.get(hour,(0,0));hours[hour]=(total+1,excluded+(s is None))
        if s is not None:continue
        left=b.vol[b.idx(t-m.EXIT)]==0;right=b.vol[b.idx(t-60)]==0
        key='both_endpoints_zero_volume' if left and right else 'left_endpoint_only_zero_volume' if left else 'right_endpoint_only_zero_volume' if right else 'other';reasons[key]+=1
    i=(start-b.start)//60;j=(stop-b.start)//60;zeros=b.vol[i:j]==0
    ix=np.flatnonzero(np.diff(np.concatenate(([False],zeros,[False]))));runs=ix[1::2]-ix[::2]
    result[name]={'slots':len(slot),'excluded_reasons':reasons,'hour_utc_total_excluded':hours,'longest_zero_volume_run_minutes':int(runs.max()) if len(runs) else 0,'zero_volume_runs_>=60min':int((runs>=60).sum())}
print(json.dumps(result,indent=2))
