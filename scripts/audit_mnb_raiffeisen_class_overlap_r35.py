"""Reopen nine exact source artifacts; separately match five evidenced fund classes.
No new original downloads, no holdings changes, no firm-level sums or temporal inference.
"""
import argparse,collections,json,zipfile
from pathlib import Path
import audit_mnb_raiffeisen_overlap_r34 as base
base.PINS['17782610961']={'sha':'f62de766ca38c737da9060a45e6fac9c0acf4e296fbb3e1c045df9c01b476d59','bytes':57823,'documents':{'K430441/2026:934464':{'manifest':'74e6030ed0540aab2d7006fbf117ebe324698bde0618874678bc4f4a91dbc456','positions':189}}}
# Previous base audit explicitly required two docs per archive; the new final archive contains one.
# Retain the old code and its original eight receipts; new audit verifies the ninth separately.
CLASSES={
'HU0000722889':{'registry':'1111-155','series':'Q','fund':'Raiffeisen Etalon Abszolút Hozamú Alap','source_evidence':[{'url':'https://kozzetetelek.mnb.hu/downloadkozzetetel?did=K200674%2F2026&id=908744#page=36','document_effective_date':'2026-04-16','fact':'Q series exact ISIN; one fund, multiple classes'},{'url':'https://kozzetetelek.mnb.hu/downloadkozzetetel?did=K89866%2F2024&id=789527#page=1','source_document_year':2024,'fact':'Q series exact ISIN under older derivative fund title; effective date unstated'}]},
'HU0000722871':{'registry':'1111-168','series':'Q','fund':'Raiffeisen Forte Származtatott Alap','source_evidence':[{'url':'https://kozzetetelek.mnb.hu/downloadkozzetetel?did=K430441%2F2026&id=934466#page=2','fact':'H1 registry and portfolio title Forte Abszolút Hozamú Alap'},{'url':'https://kozzetetelek.mnb.hu/downloadkozzetetel?did=K385120%2F2025&id=872861#page=1','reported_document_period_end':'2025-07-31','fact':'Forte Q series exact ISIN'}]},
'HU0000707880':{'registry':'1211-04','series':'C','fund':'Raiffeisen Ingatlan Alap','source_evidence':[{'url':'https://kozzetetelek.mnb.hu/downloadkozzetetel?did=K178076%2F2026&id=905534#page=1','document_date':'2026-04-01','fact':'C series exact ISIN'},{'url':'https://kozzetetelek.mnb.hu/downloadkozzetetel?did=K120576%2F2026&id=901248#page=1','fact':'MNB announcement lists C series ISIN'}]},
'HU0000718259':{'registry':'1111-46','series':'I','fund':'Raiffeisen Hazai Kötvény Alap','source_evidence':[{'url':'https://kozzetetelek.mnb.hu/downloadkozzetetel?did=K153762%2F2025&id=848486#page=13','document_effective_date':'2025-04-24','fact':'I series exact ISIN'},{'url':'https://kozzetetelek.mnb.hu/downloadkozzetetel?did=K200586%2F2026&id=908708#page=37','document_effective_date':'2026-04-16','fact':'Registry 1111-46; I series identifier on following page'}]},
'HU0000719208':{'registry':'1111-48','series':'R','fund':'Raiffeisen Közép-Kelet Európai Részvény Alap','source_evidence':[{'url':'https://kozzetetelek.mnb.hu/downloadkozzetetel?did=K116920%2F2026&id=900640#page=1','document_date':'2026-02-27','fact':'R series exact ISIN'},{'url':'https://kozzetetelek.mnb.hu/downloadkozzetetel?did=K64614%2F2026&id=897181#page=36','fact':'Fund registry 1111-48'}]}}
def audit(root):
 rows=[];docs=set();regs={};seen=set();all_ids=set();held=0;man=0;checks=0;ar=[]
 for aid,pin in base.PINS.items():
  p=root/(aid+'.zip');raw=p.read_bytes()
  if len(raw)!=pin['bytes'] or base.sha(raw)!=pin['sha']:raise ValueError('zip mismatch '+aid)
  names=[]
  with zipfile.ZipFile(p) as z:
   if z.testzip() is not None:raise ValueError('CRC')
   for n in z.namelist():
    if not n.endswith('/manifest.json'):continue
    prefix=n.rsplit('/',1)[0]+'/';m=json.loads(z.read(n));man+=1
    for k,e in m['files'].items():
     b=z.read(prefix+k)
     if len(b)!=e['bytes'] or base.sha(b)!=e['sha256'] or (e['rows'] is not None and len(b.splitlines())!=e['rows']):raise ValueError('payload')
     checks+=1
    d=base.records(z,prefix+'source_documents.jsonl')[0];src=d['source_record_id'];ex=pin['documents'][src]
    rr=base.records(z,prefix+'positions.jsonl');qq=base.records(z,prefix+'quarantine.jsonl')
    if src in docs or base.sha(z.read(n))!=ex['manifest'] or len(rr)!=ex['positions'] or len(qq)!=len(rr) or {x['position_id'] for x in qq}!={x['position_id'] for x in rr}:raise ValueError('scope')
    docs.add(src);names.append(src);held+=len(qq)
    for e in base.records(z,prefix+'entities.jsonl'):
     if e.get('entity_type')=='fund_portfolio_not_share_class':regs[e['entity_id']]={'registry':e['reported_fund_registry_id'],'name':e['reported_name'],'series':{c['reported_series'] for c in e['reported_unit_share_classes']}}
    for r in rr:
     if r['source_record_id'] in seen or r['position_id'] in all_ids or any(r.get(k) is not None for k in ('shares','trade_date','ownership_percentage','market_value','ultimate_parent_id','original_public_filing_date','latest_position_specific_amendment_date')): raise ValueError('duplicate or unsupported claim')
     seen.add(r['source_record_id']);all_ids.add(r['position_id']);rows.append(r)
  if set(names)!=set(pin['documents']):raise ValueError('doc set')
  ar.append({'artifact_id':int(aid),'sha256':pin['sha'],'source_records':sorted(names)})
 for isin,c in CLASSES.items():
  match=[e for e in regs.values() if e['registry']==c['registry']]
  if len(match)!=1 or c['series'] not in match[0]['series'] or c['fund']!=match[0]['name']:raise ValueError('target registry/class mismatch')
 cand=[];same=collections.defaultdict(list);within=collections.defaultdict(list)
 for r in rows:
  date=r['portfolio_as_of_date'];reg=regs[r['holder_observation_id']]['registry'];isin=r['reported_isin']
  if not date:continue
  same[(date,isin)].append(reg);within[reg,date,isin].append(r['position_id'])
  c=CLASSES.get(isin)
  if c and c['registry']!=reg:cand.append({'source_position_id':r['position_id'],'source_record_id':r['source_record_id'],'holder_registry':reg,'reported_as_of':date,'reported_isin':isin,'candidate_investee_fund_registry':c['registry'],'candidate_investee_class':c['series'],'semantic':'fund-unit candidate; exclude from common-share/parent sums, no lookthrough; identity and PIT admission held'})
 return dict(source_only=True,canonical_eligible=0,canonical_merge_performed=False,new_holdings_source_requests=0,source_documents=len(docs),source_positions=len(rows),quarantine_entries=held,manifest_count=man,payload_hash_checks=checks,actual_date_counts=dict(collections.Counter(r['portfolio_as_of_date'] or 'undated' for r in rows)),archives=ar,known_same_date_cross_fund_isin_groups=sum(len(set(g))>1 for g in same.values()),same_fund_date_isin_duplicate_groups=sum(len(g)>1 for g in within.values()),same_fund_date_isin_duplicate_lines=sum(len(g) for g in within.values() if len(g)>1),external_official_class_identity_witnesses=CLASSES,exact_isin_matched_cross_fund_candidate_rows=sorted(cand,key=lambda x:x['source_record_id']),candidate_rows_by_date=dict(collections.Counter(c['reported_as_of'] for c in cand)),candidate_rows_by_isin=dict(collections.Counter(c['reported_isin'] for c in cand)),limitations='Metadata from official indexed source documents, not raw-byte copies; effective/document dates explicitly separate. Match reported class ISIN/registry to original held source records, no inferred effective span or first public disclosure, no class/parent canonical adoption, no sum or lookthrough.')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('directory',type=Path);p.add_argument('output',type=Path);q=p.parse_args();r=audit(q.directory);q.output.write_text(json.dumps(r,ensure_ascii=False,indent=2,sort_keys=True)+'\n')
