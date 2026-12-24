import hashlib,json,re,pathlib,datetime as dt,collections
from sec_capture import filing_rows,POOL
p=pathlib.Path(__file__).parent;c=p/'capture'
base=json.loads((c/'receipt.json').read_text())
sup=json.loads((c/'supplementary-receipt.json').read_text())
rel=json.loads((c/'relationship-context-receipt.json').read_text())
receipts=base['requests']+sup['requests']+rel['requests']
good={r['saved_file']:r for r in receipts if 'saved_file'in r}
def sha(b):return hashlib.sha256(b).hexdigest()
def save(path,obj):path.write_text(json.dumps(obj,sort_keys=True,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def sourcefile(name):
 r=good.get(name)
 if not r:return {'raw_file':None,'raw_sha256':None,'status':'rendered official page only, no raw hash claimed'}
 return {'raw_file':f'capture/{name}','raw_sha256':r['sha256'],'raw_first_observed_utc':r['first_observed_utc'],'raw_bytes':r['bytes']}
def docs(name):
 if name not in good:return []
 s=(c/name).read_bytes().decode('utf-8',errors='replace')
 out=[]
 for d in re.findall(r'<DOCUMENT>(.*?)</DOCUMENT>',s,re.S|re.I):
  def f(k):
   m=re.search(r'<'+k+r'>\s*([^\r\n<]+)',d,re.I)
   return m.group(1).strip() if m else None
  out.append({'type':f('TYPE'),'filename':f('FILENAME'),'description':f('DESCRIPTION'),'decoded_text_chars':len(d)})
 return out
facts={
 '0001046179-26-000884':{'event_id':'TSMC-NOV26-CAPITAL-DETAIL','disposition':'REVIEWED_PREVIOUS_APPROVAL_BREAKDOWN_NO_REGISTER','primary_url':'https://www.sec.gov/Archives/edgar/data/1046179/000104617926000884/tsm-monthend6kx20261223.htm',
 'source_date':'2026-12-23','economic_period':'November 2026','primary_facts':['November board-authorized amounts, USD millions: advanced-node equipment 19,442; mixed advanced packaging/mature/specialty capacity equipment 4,626; research/sustaining equipment 6,051; property/capitalized leases 10,807. Total rounded 40,926 million.','Issuer 2026-11-10 Board release already disclosed approximately 40,926.70 million for the same broad categories. December report may refine classification, not new aggregate appropriation.'],
 'hypothesis':'Approved capex could lead to orders/installations for equipment and facilities, but the new public detail is not proof of a new order or order date.',
 'competing_factors':'Mix of packaging, mature and specialty production unidentified; upgrade vs added capacity, earlier ordering, procurement lead times, order sharing, cancellation, cash spending schedule and supplier allocations not disclosed.',
 'target':'None: no named equipment seller or matching delivery milestone. Observe independent supplier order/shipments specifically tied to identified project where available; 30-day hypothesis remains unregistered.',
 'relation_evidence_ids':['CTX-TSM-20261110']},
 '0000723125-26-000044':{'event_id':'MU-FQ1-2027-DEMAND-CAPACITY','disposition':'REVIEWED_OPERATING_CONSTRAINT_TARGET_MISSING','primary_url':'https://www.sec.gov/Archives/edgar/data/723125/000072312526000044/mu-20261203.htm',
 'source_date':'2026-12-18','economic_period':'quarter ended 2026-12-03','primary_facts':['Management reports AI memory demand exceeding industry supply growth, causing allocation decisions; not a named customer shortfall.','Risk discussion explains HBM requires more wafer throughput and available cleanroom area than conventional DRAM for an equal quantity of bits on the same node. Capacity shift can also release DRAM volume if HBM demand weakens.','Multi-year volume commitments (take-or-pay) with customer deposits are disclosed; these establish aggregate commitments and financing context, not actual fulfilled customer orders or named HBM allocation. Remaining performance obligations are not guaranteed future revenue.','Issuer describes Singapore HBM packaging expansion expected to begin adding capacity early 2027 and Taiwan existing Tongluo fab shipments expected in mid-2027. These are plans, not verified output.'],
 'hypothesis':'Demand can transmit into shared DRAM wafer/cleanroom bottlenecks and specialized HBM stacking/packaging; same demand might increase resource pressure, or substitution/capex/ramp could buffer it.',
 'competing_factors':'Actual wafer per bit by product/stack, yield/ramp, alternative SK Hynix/Samsung supply, application-specific allocation, inventory, utilization and exact end customers are unknown. Contracts may be prepaid, delayed, or satisfied by existing capacity.',
 'target':'None: named historic NVIDIA memory relationship does not establish current SKU, booking, quantity or attribution. 30-day independent buyer delivery/production adjustment would require a verified named buyer+product exposure first; planned Singapore early 2027 has no exact 30-day independent observation schedule. Tongluo mid-2027 exceeds window.',
 'relation_evidence_ids':['CTX-NVDA-2025','CTX-MU-MARCY','CTX-WOLF-8K']},
 '0000723125-26-000042':{'event_id':'MU-FQ1-2027-DEMAND-CAPACITY','disposition':'REVIEWED_SAME_EVENT_AS_10Q_NOT_INDEPENDENT','primary_url':'https://www.sec.gov/Archives/edgar/data/723125/000072312526000042/a2027q1ex991-pressrelease.htm',
 'source_date':'2026-12-17','economic_period':'quarter ended 2026-12-03','primary_facts':['The earnings release attributes demand to AI and describes investments in US manufacturing including a new Marcy packaging facility. Same quarter as 10-Q, not two independent supply signals.','Issuer press release dated 12/17 on Marcy identifies the named cleanroom and material-development relationship with Wolfspeed; this is input context, not subsequent confirmation.'],
 'hypothesis':'Marcy investment could transmit from memory demand to access to existing cleanroom and specialized material R&D instead of immediate greenfield production.',
 'competing_factors':'Investment time, qualified process yield, equipment availability, permits, utility allocation and engineering development; lease/engineering payments are not volume purchases.',
 'target':'Wolfspeed is a named source-side counterpart, but planned 12/18 transaction closing predates intake; actual pilot targeted 2028 and site production 2031, outside fixed 30/90-day outcome window. Long-horizon research note only.',
 'relation_evidence_ids':['CTX-MU-MARCY','CTX-WOLF-8K','CTX-WOLF-PR']},
 '0001046179-26-000878':{'event_id':'TSMC-TEXAS2NM-BOUNDARY','disposition':'BOUNDARY_ONLY_DO_NOT_RECLASSIFY','primary_url':'https://www.sec.gov/Archives/edgar/data/1046179/000104617926000878/a20261217.htm','source_date':'2026-12-17','economic_period':'issuer release dated December 17; SEC acceptance 2026-12-16 local ET',
 'primary_facts':['Issuer says it plans a 2nm fab in Brazos County, Texas, estimated capex $22.6bn; states that land purchase steps and orders for tailored equipment and long-lead facility components had begun with multiple partners. The disclosure does not name those suppliers or quantities.'],
 'hypothesis':'Long-lead fab equipment and facility components may be the procurement bridge from demand to actual output.',
 'competing_factors':'Existing capacity, construction sequencing, permits, supplier identity/order allocation/delivery dates unavailable; announced estimate is not a purchase order value.',
 'target':'Boundary audit, excluded from accepted-date primary count. County permitting could track site progress but not demonstrate named equipment-provider order; no prediction.',
 'relation_evidence_ids':[]}
}
context={
'CTX-NVDA-2025':{'url':'https://www.sec.gov/Archives/edgar/data/1045810/000104581025000023/nvda-20250126.htm','source_date':'FY2025 Form 10-K, year ended 2025-01-26','fact':'NVIDIA identifies TSMC and Samsung as wafer foundries, Micron/SK Hynix/Samsung as memory suppliers, and CoWoS in packaging. Historical business relationship and alternatives, no proof of present edition specific contract volume.'},
'CTX-TSM-20261110':{'url':'https://pr.tsmc.com/english/news/3352','source_date':'2026-11-10','fact':'TSMC board disclosed USD 40,926.70 million total capital authorizations for long-run capacity and related investments before primary week. December aggregate is approximately the same.'},
'CTX-MU-MARCY':{'url':'https://investors.micron.com/news/press-release/2026/Micron-to-Invest-25-Billion-in-Marcy-New-York-for-its-First-U-S--Advanced-Packaging-Site-for-High-Bandwidth-Memory/default.aspx','source_date':'2026-12-17','fact':'Micron announced planned USD25bn Marcy site supporting HBM production from 2031, lower-volume pilot/R&D in Wolfspeed cleanroom by 2028 and joint R&D. No basis to infer short-term output.'},
'CTX-WOLF-8K':{'url':'https://www.sec.gov/Archives/edgar/data/895419/000119312526500457/d77365d8k.htm','index_url':'https://www.sec.gov/Archives/edgar/data/895419/000119312526500457/0001193125-26-500457-index.htm','source_date':'2026-12-17','accepted_local_ET':'2026-12-17 09:12:07','contract_date':'2026-12-16','fact':'Counterparty 8-K Item 8.01 reports JDA and two subleases. First engineering work targets advanced package thermal management using 300mm SiC. Facilities sublease provides access to about 40,000 sq ft excess cleanroom, land sublease approximately 23 acres. Utility/shared facility allocations and approvals matter. Initial engineering term five years; planned USD125m NRE, USD275m rent prepayment, and USD200m equity component are different kinds of commitment, not material sales volume. Closing/payment targeted Dec18 subject to conditions (already before our intake); Micron can terminate subleases on 60 days notice. No claim of actual production/delivery or completed settlement.',
 'scope':'outside-pool relationship context only; no added sampled issuer, no future outcome',
 **sourcefile('relationship-context-Wolfspeed-0001193125-26-500457.txt')},
'CTX-WOLF-PR':{'url':'https://investor.wolfspeed.com/news/news-details/2026/Micron-and-Wolfspeed-Announce-600-Million-Strategic-Collaboration/default.aspx','source_date':'2026-12-17','fact':'Same collaboration announced on both sides same date; close targeted Dec18; planned packaging samples/pilot 2028. Confirms disclosed relationship, not independent delayed outcome.'}
}
roles=[
['NVIDIA','https://www.sec.gov/Archives/edgar/data/1045810/000104581025000023/nvda-20250126.htm','accelerated compute/data-center demand; fabless design'],
['TSMC','https://investor.tsmc.com/sites/ir/annual-report/2025/2025%20TSMC%20Annual%20Report.E.pdf#page=53','wafer foundry; CoWoS advanced packaging service'],
['Micron','https://www.sec.gov/Archives/edgar/data/723125/000072312525000028/mu-20250828.htm','DRAM and high-bandwidth memory supplier'],
['Amkor','https://ir.amkor.com/static-files/6e055446-2ddc-49f7-8daf-aeee7906a0b0#page=4','outsourced packaging/test'],
['ASML','https://investor.asml.com/annual-reports/2025','EUV/DUV lithography equipment'],
['Applied Materials','https://www.sec.gov/Archives/edgar/data/6951/000162828025056742/amat-20251026.htm','materials engineering capital equipment'],
['Entegris','https://www.sec.gov/Archives/edgar/data/1101302/000110130226000012/entg-20251231.htm','fab chemicals/materials and purification/contamination control']]
now=dt.datetime.now(dt.timezone.utc).isoformat()
for k,v in context.items():
 v.update({'verified_on_utc_day':'2026-12-24','note_frozen_utc':now,'historical_first_seen':None,'note_access_basis':'Rendered official issuer/SEC primary source; exact text source bytes available only where raw_file populated. Note hash is not original document hash.'})
 if 'raw_file' not in v:v.update({'raw_file':None,'raw_sha256':None})
 v['note_sha256']=sha(json.dumps(v,sort_keys=True,ensure_ascii=False).encode())
rows=[]
explain={'4':'Ownership/insider change form; outside predeclared operating-disclosure form universe. No price inference.',
 'SCHEDULE 13G':'Beneficial ownership reporting; outside form universe.',
 'DEFA14A':'Proxy solicitation material; outside form universe.',
 'S-3ASR':'Securities registration shelf; outside form universe.'}
for f in base['filing_rows']:
 a=f['accessionNumber'];row=dict(f)
 row['historical_first_seen']=None
 if a in facts:
  d=facts[a];name=f"{f['cik']}-{a}.txt"
  row.update({'final_status':d['disposition'],'review':d,'original_capture_status':f['status'],'body_version':sourcefile(name),'document_manifest':docs(name)})
  row['formal_forecast_registered']=False
  row['review_scope']='Primary operating narrative, relevant earnings exhibit, and complete-submission attachment type inventory. Structured/XBRL duplicates, governance/certification exhibits, graphics not separately analyzed as new operating claims.'
 else:
  row.update({'final_status':'EXCLUDED_FORM_TYPE','exclusion_reason':explain.get(f['form'],'Outside predeclared form universe'),'formal_forecast_registered':False})
 rows.append(row)
save(p/'review-ledger.json',{'primary_cutoff_ET':['2026-12-17','2026-12-23'],'note_frozen_utc':now,'pool_role_sources':roles,'all_window_or_boundary_rows':rows,'context_source_notes':context,
 'primary_reviewed_event_clusters':['TSMC-NOV26-CAPITAL-DETAIL','MU-FQ1-2027-DEMAND-CAPACITY'],'counterparty_long_term_watch':'Micron-Wolfspeed disclosed contracted access/R&D/land, pilot 2028 and HBM production site 2031; no 30/90-day registered forecast.',
 'formal_forecasts':0})
print('write review ledger',len(rows),'contexts',len(context),'forecast 0')

