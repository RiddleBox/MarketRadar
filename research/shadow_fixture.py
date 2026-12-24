"""Opt-in synthetic research interface probe; no real predictions, prices, fills, orders,
networks, schedulers or credentials. Tests actual pinned MarketRadar PIT/contract APIs.
The small adapter demonstrates a possible interface, not a production replacement.
"""
import json,sys,hashlib
from pathlib import Path
from datetime import datetime,timezone,timedelta
from dataclasses import replace
from copy import deepcopy
base=Path(__file__).resolve().parent
sys.path.insert(0, str(base / 'reference_src' if (base / 'reference_src').is_dir() else base.parent))
from research.pit import Evidence,freeze,next_bar,utc
from research.pipeline_research_contract import evaluate_reply
from core.schemas import Direction
def check(ok,name):
 if not ok:raise AssertionError(name)
 passed.append(name)
passed=[]
clock=datetime(2000,1,1,tzinfo=timezone.utc)  # invented UTC clock
def tm(n):return clock+timedelta(minutes=n)
def digest(value):return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
def normalize_claim(s):return ' '.join(s.split())
def evidence(origin,revision,minute,claim):
 return Evidence(origin,revision,'private-fixture-witness',tm(minute),tm(minute),claim)
r1=evidence('PRIVATE_SOURCE_LABEL_ANNOUNCEMENT_2099',1,1,'Synthetic demand increases for Process A.')
r2=evidence('PRIVATE_SOURCE_LABEL_OUTCOME_2099',1,2,'Synthetic qualified stock covers one buyer and cannot be substituted in the fixture.')
# These origin labels are deliberately inappropriate model-visible metadata.
def opaque_packet(snapshot):
 ordered=sorted(snapshot.rows,key=lambda r:digest(normalize_claim(r.claim)))
 mapping={f'E{i+1:03d}':(r.origin,r.revision) for i,r in enumerate(ordered)}
 packet=[dict(ref=key,text=r.claim) for key,r in zip(mapping,ordered)]
 return packet,mapping
def fixture_model(packet):
 """Only knows opaque evidence numbers and visible synthetic text; no actual model."""
 refs={r['ref'] for r in packet}
 a=next(r['ref'] for r in packet if 'Process A' in r['text'])
 b=next(r['ref'] for r in packet if 'qualified stock' in r['text'])
 second=[b]+[r['ref'] for r in packet if 'Independent fixture confirmation' in r['text']]
 assert {a,b}<=refs
 return {'candidates':[dict(instrument='SYNTHETIC-X',description='Synthetic buyer may face delayed delivery',
  direction='UNCERTAIN' if len(packet)==0 else 'BEARISH',chain=[
  dict(cause='process-a',effect='qualified-stock',relation='increases-demand',reasoning='Fixture connection only',confidence=.8,refs=[a]),
  dict(cause='qualified-stock',effect='synthetic-buyer-delay',relation='limits-availability',reasoning='Fixture connection only',confidence=.7,refs=second)
 ])]}
def resolve(snapshot,reply,mapping):
 """Strict transport adapter: unknown opaque tokens fail; no origin/date IDs from model."""
 try:
  obj=deepcopy(reply)
  for row in obj['candidates']:
   for hop in row['chain']:
    hop['refs']=[list(mapping[key]) for key in hop['refs']]
  return evaluate_reply(snapshot,json.dumps(obj))
 except (KeyError,TypeError,ValueError):
  return None
def run(rows,minute):
 snapshot=freeze(rows,tm(minute),'fixture-version')
 packet,mapping=opaque_packet(snapshot)
 reply=fixture_model(packet)
 outcome=resolve(snapshot,reply,mapping)
 assert outcome.status=='ready'
 return snapshot,packet,mapping,reply,outcome.candidates[0]

# Stable economic registration is NOT provided by the branch's snapshot version lineage.
# This fixture deliberately uses a fixed family and endpoint/time window. It does not
# claim real entity resolution or discover which sources are independent.
def hypothesis_key(*,family,endpoint,instrument,window):
 return digest([family,endpoint,instrument,window])
class ResearchRegistry:
 def __init__(self):self.entries={}
 def observe(self,candidate,issued_at,*,family,endpoint,window,semantic_reviewed,approved_material_delta=False):
  if issued_at.utcoffset() is None or utc(issued_at)<candidate.as_of:
   raise ValueError('issued_at precedes cutoff')
  # Explicit synthetic endpoint-to-instrument registry; no real security mapping.
  if not semantic_reviewed:return {'status':'unreviewed_chain_no_paper'}
  if candidate.chain[-1].effect!=endpoint or (endpoint,candidate.instrument)!=('synthetic-buyer-delay','SYNTHETIC-X'):
   return {'status':'unmapped_exposure_no_paper'}
  if candidate.direction is Direction.UNCERTAIN:
   return {'status':'direction_unknown_no_paper'}
  hid=hypothesis_key(family=family,endpoint=endpoint,instrument=candidate.instrument,window=window)
  materials=frozenset(digest(normalize_claim(r.claim)) for r in candidate.evidence)
  old=self.entries.get(hid)
  if old is None:
   entry={'hypothesis_id':hid,'version_id':candidate.lineage_id,'issued_at':utc(issued_at),'materials':materials,'revisions':0}
   self.entries[hid]=entry
   return {'status':'new_research_episode',**entry}
  if materials==old['materials']:
   return {'status':'repeat_not_new_episode','hypothesis_id':hid}
  if not approved_material_delta:
   return {'status':'changed_evidence_needs_semantic_review','hypothesis_id':hid}
  # A real material revision is appended to the same episode, not another fill.
  revised={**old,'version_id':candidate.lineage_id,'materials':materials,'revisions':old['revisions']+1}
  self.entries[hid]=revised
  return {'status':'revision_same_episode_no_new_fill','hypothesis_id':hid}
def simulated_quote_episode(reg_result,bars,latency=timedelta(),limit=None):
 """Fictional quote observation, not a broker order or promise of executable fills."""
 if reg_result['status']!='new_research_episode':
  return {'status':'no_new_paper_episode','reason':reg_result['status']}
 at=next_bar(reg_result['issued_at'],[(t,eligible) for t,eligible,_ in bars],latency)
 if at is None:return {'status':'pending_unknown_quote'}
 if limit is not None and at>limit:return {'status':'expired_without_eligible_quote'}
 quote=next(px for t,_,px in bars if t==at)
 if quote is None:return {'status':'pending_unknown_price'}
 return {'status':'fixture_quote_observed','at':at.isoformat(),'price_invented':quote}

s,packet,mapping,reply,c=run([r1,r2],4)
check(all('PRIVATE_SOURCE_LABEL' not in json.dumps(x) for x in packet),'opaque transport does not leak origin labels')
check(all('2099' not in json.dumps(x) for x in packet),'opaque transport does not leak answer-bearing dates')
check(len(mapping)==2 and all(set(x)=={'ref','text'} for x in packet),'model can cite opaque refs unlike old claim-only input')
check(all(isinstance(x,str) for x in s.blind_input()),'old blind_input actual branch returns text only')
check(len(c.chain)==2 and len(c.evidence)==2 and c.causal_support=='unreviewed','real contract validates shape, not causal correctness')
bad=deepcopy(reply);bad['candidates'][0]['chain'][0]['refs']=['E000']
check(resolve(s,bad,mapping) is None,'unknown token rejected')
bad=deepcopy(reply);bad['candidates'][0]['chain'][1]['cause']='unconnected'
check(resolve(s,bad,mapping).status=='failed','broken path rejected')
bad=deepcopy(reply);bad['candidates'][0]['chain'][1]['refs']=[]
check(resolve(s,bad,mapping).status=='failed','unsupported hop rejected')
check(len(resolve(s,{'candidates':[]},mapping).candidates)==0,'legitimate no signal remains empty')
s2,_,_,_,c2=run([r1,r2],5)
check(c2.lineage_id!=c.lineage_id,'observed bug-risk: later cutoff changes version lineage without new fact')
reg=ResearchRegistry()
kwargs=dict(family='fixture-incident-001',endpoint='synthetic-buyer-delay',window='fixed-window-1',semantic_reviewed=True)
check(reg.observe(c,tm(8),**{**kwargs,'semantic_reviewed':False})['status']=='unreviewed_chain_no_paper','ready contract alone cannot reach paper')
check(reg.observe(replace(c,instrument='UNRELATED'),tm(8),**kwargs)['status']=='unmapped_exposure_no_paper','unrelated exposure cannot reach paper')
check(reg.observe(replace(c,direction=Direction.UNCERTAIN),tm(8),**kwargs)['status']=='direction_unknown_no_paper','unknown direction abstains')
try:reg.observe(c,tm(3),**kwargs)
except ValueError as e:check('precedes cutoff' in str(e),'actual issuance must follow frozen cutoff')
else:raise AssertionError('backdated issuance')
first=reg.observe(c,tm(8),**kwargs)
check(first['status']=='new_research_episode','one synthetic reviewed hypothesis opens research episode')
repeated=reg.observe(c2,tm(9),**kwargs)
check(repeated['status']=='repeat_not_new_episode','same idea with later snapshot is not new opportunity')
r1_reformat=replace(r1,revision=2,published_at=tm(6),first_seen_at=tm(6),claim='   Synthetic demand  increases for Process A.  ')
_,_,_,_,c3=run([r1,r1_reformat,r2],7)
check(reg.observe(c3,tm(10),**kwargs)['status']=='repeat_not_new_episode','pure reformat/revision preserves hypothesis')
r3=evidence('NEW_FIXTURE_SOURCE',1,7,'Independent fixture confirmation of additional constrained stock.')
_,_,_,_,c4=run([r1,r2,r3],9)
check(reg.observe(c4,tm(11),**kwargs)['status']=='changed_evidence_needs_semantic_review','new bytes not automatically new substantive evidence')
rev=reg.observe(c4,tm(11),**kwargs,approved_material_delta=True)
check(rev['status']=='revision_same_episode_no_new_fill' and len(reg.entries)==1,'approved material revision does not duplicate episode')
bars=[(tm(5),True,80),(tm(8),True,85),(tm(9),False,90),(tm(10),True,100),(tm(11),True,110)]
paper=simulated_quote_episode(first,bars,latency=timedelta(minutes=1),limit=tm(15))
check(paper['status']=='fixture_quote_observed' and paper['at']==tm(10).isoformat() and paper['price_invented']==100,'quote strictly after actual issuance+latency; earlier cheap bars invalid')
check(simulated_quote_episode(repeated,bars)['status']=='no_new_paper_episode','repeat produces no quote episode')
check(simulated_quote_episode(rev,bars)['status']=='no_new_paper_episode','revision produces no quote episode')
check(simulated_quote_episode(first,[(tm(9),False,None)])['status']=='pending_unknown_quote','no tradable quote is unknown, not zero')
check(simulated_quote_episode(first,[(tm(10),True,None)])['status']=='pending_unknown_price','unknown price is not a fill')
check(simulated_quote_episode(first,bars,limit=tm(8))['status']=='expired_without_eligible_quote','window expired before possible quote')
print(json.dumps({'synthetic_only':True,'pass_count':len(passed),'checks':passed,'same_idea_new_lineage_observed':c.lineage_id!=c2.lineage_id,'stable_hypotheses':len(reg.entries),'material_revisions':next(iter(reg.entries.values()))['revisions'],'paper_quote_example':paper,'actual_predictions':0,'actual_returns':None,'actual_orders':0},ensure_ascii=False,indent=2))
