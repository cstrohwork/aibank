#!/usr/bin/env python3
"""Offline overlap audit for eight immutable #75 source-stage ZIPs. No ownership sum."""
import argparse, json, hashlib, collections, zipfile
from pathlib import Path
PINS={"17746545327":{"sha":"b53329358a8ce69362a7da2bfcca019cb0000ccea4e0d7aebc2db3925845c98e","bytes":30519,"documents":{"K430441/2026:934471":{"manifest":"854dbbefb56022ec74a683eb374739f13f8fbb44210cb44c0af636dd7b0033e7","positions":66},"K430441/2026:934461":{"manifest":"2773e677596eb451d67ca9bfd859e9dd3ce248432ae1765a216b477532bca7ee","positions":2}}},"17749337488":{"sha":"8d881b8dc01b2046c3532319919cbefac725449795336133f062e01c24bac7b3","bytes":15422,"documents":{"K430441/2026:934472":{"manifest":"58a7510d3443953b771dfaacd384061adf1c0edd49c3dea91f00c47a0a2994a5","positions":2},"K430441/2026:934463":{"manifest":"f6eb9587f6e7ce2ce17ba9581d4af925913550765c90f55bca0dfa003fa5b1c0","positions":2}}},"17753193731":{"sha":"40a0a9d3eedd4128493186d44eeed9fa795a2a474c2deb89e5d6088d41e2d708","bytes":55487,"documents":{"K430441/2026:934466":{"manifest":"4929fa8bd306988e703ab0fa113e3b5cf38335b99e1cc18788229e04196d32ee","positions":118},"K430441/2026:934473":{"manifest":"195b733619989921cfd06d8722d0b536b4f4bafbc8a8d7e94f09de39360a573a","positions":56}}},"17761582069":{"sha":"d0922f0d5b4318937dba73de9a0257c90fcc0859efb8e11c86a677dac420d6ee","bytes":27922,"documents":{"K430441/2026:934462":{"manifest":"23b4089578496d35f946978f653fe4b692f3a951b534379c76a80ac10fd48369","positions":2},"K430441/2026:934465":{"manifest":"85e7d815f0b125c8db7c0b1982786d409b467f07135ab93b1b1623e83983a524","positions":56}}},"17766795101":{"sha":"ece2ef324294bfae66560d25fe7804109b96b574db33867231522ff4f18c080e","bytes":31362,"documents":{"K430441/2026:934460":{"manifest":"ada5ce6c1b4d06571cb2499afcd65b5c5847f0e75a3e8c880b156b922d6f0a7c","positions":2},"K430441/2026:934467":{"manifest":"58eeb76e56495f33df855ef950d162e94a33b58da78c8e6eedfe7b97a2fa485f","positions":46}}},"17768922398":{"sha":"a176cf2785efc0b57e3b8adcb15c9c37a5d402ab95f5bbf6d258a54d9e3d4a4b","bytes":20964,"documents":{"K430441/2026:934470":{"manifest":"f4fb09a8ae3594e6c2d550c87612f14d3d46878bd9ee059da737dee34154c317","positions":15},"K430441/2026:934476":{"manifest":"f6ac026d6d797c19dd340a69492d93549cead74d99490adae21bdf7e9ce6bb00","positions":6}}},"17774411862":{"sha":"92a651bf50cd8d9fe46dccaa0ccb6c50b01728dfe3e0cd54bb90a49531fd554f","bytes":32288,"documents":{"K430441/2026:934468":{"manifest":"8be45e3abaa674eb4888640015bb4cf8fefb69d4ac60716a2f4c2715c9402897","positions":64},"K430441/2026:934469":{"manifest":"28ad4001c5540988dd6f013b52c78014ea572d3b35de1b8840a9b6e07561c6d0","positions":5}}},"17778472626":{"sha":"b708119b8ee81986c2fa1067422744b7d12ca6e75fd894953125d161011c1151","bytes":39528,"documents":{"K430441/2026:934474":{"manifest":"c329b927368ab9dfe1422cd11c6aba2e167a2e9ba9d66a802a3555e9047ae09e","positions":28},"K430441/2026:934475":{"manifest":"fb77a3973a9b5e7d0abdf09047a0b71b21fbbb8ae1e861cd80e8631a290ebcad","positions":72}}}}
def sha(b):return hashlib.sha256(b).hexdigest()
def records(z,n):return [json.loads(l) for l in z.read(n).splitlines()]
def audit(root):
 allrows=[];docs=set();pids=set();sids=set();held=set();regmap={};classmap=collections.defaultdict(set);manager=set();arch=[];filechecks=0
 for aid,pin in PINS.items():
  path=root/(aid+'.zip')
  raw=path.read_bytes()
  if len(raw)!=pin['bytes'] or sha(raw)!=pin['sha']:raise ValueError('archive integrity '+aid)
  receipt=[]
  with zipfile.ZipFile(path) as z:
   if z.testzip() is not None:raise ValueError('ZIP CRC '+aid)
   names=[n for n in z.namelist() if n.endswith('/manifest.json')]
   if len(names)!=2:raise ValueError('manifest count '+aid)
   for n in names:
    prefix=n.rsplit('/',1)[0]+'/'
    m=json.loads(z.read(n))
    for k,e in m['files'].items():
     b=z.read(prefix+k)
     if len(b)!=e['bytes'] or sha(b)!=e['sha256'] or (e['rows'] is not None and len(b.splitlines())!=e['rows']):raise ValueError('payload integrity')
     filechecks+=1
    d=records(z,prefix+'source_documents.jsonl');rows=records(z,prefix+'positions.jsonl');qs=records(z,prefix+'quarantine.jsonl');ents=records(z,prefix+'entities.jsonl')
    if len(d)!=1 or len(rows)!=len(qs):raise ValueError('unexpected scope')
    key=d[0]['source_record_id'];expected=pin['documents'][key]
    if key in docs or sha(z.read(n))!=expected['manifest'] or len(rows)!=expected['positions']:raise ValueError('document or manifest mismatch')
    docs.add(key);receipt.append(dict(source_record_id=key,source_positions=len(rows),manifest_sha256=expected['manifest']))
    qids={q['position_id'] for q in qs}
    if len(qids)!=len(qs) or qids!={r['position_id'] for r in rows}:raise ValueError('quarantine scope mismatch')
    for e in ents:
     if e.get('entity_type')!='fund_portfolio_not_share_class':continue
     reg=e['reported_fund_registry_id'];regmap[e['entity_id']]=reg
     for c in e.get('reported_unit_share_classes',[]):
      if c.get('reported_isin'):
       classmap[c['reported_isin']].add((reg,c.get('reported_series')))
    for r in rows:
     if r['position_id'] in pids or r['source_record_id'] in sids:raise ValueError('duplicate source/position IDs')
     if any(r.get(k) is not None for k in ('shares','trade_date','ownership_percentage','market_value','ultimate_parent_id','original_public_filing_date','latest_position_specific_amendment_date')):raise ValueError('unsupported canonical or temporal claim')
     pids.add(r['position_id']);sids.add(r['source_record_id']);manager.add(r['reported_manager_id'])
    held|=qids;allrows.extend(rows)
  if {r['source_record_id'] for r in receipt}!=set(pin['documents']):raise ValueError('receipt scope')
  arch.append(dict(artifact_id=int(aid),artifact_sha256=pin['sha'],documents=sorted(receipt,key=lambda x:x['source_record_id'])))
 same=collections.defaultdict(list);within=collections.defaultdict(list);hist=collections.defaultdict(set);crossfund_class=[]
 for r in allrows:
  date=r['portfolio_as_of_date'];reg=regmap[r['holder_observation_id']];isin=r['reported_isin']
  if not date:continue
  same[(date,isin)].append((reg,r));within[(reg,date,isin)].append(r);hist[(reg,isin)].add(date)
  for dest,series in classmap[isin]:
   if reg!=dest:crossfund_class.append(dict(holder_registry=reg,reported_class_fund_registry=dest,reported_class_series=series,reported_isin=isin,source_date=date,position_id=r['position_id']))
 cross=[x for x in same.values() if len({y[0] for y in x})>1]
 dup=[x for x in within.values() if len(x)>1]
 out=dict(source_only=True,canonical_eligible=0,canonical_merge_performed=False,source_requests=0,archive_receipts=arch,source_documents=len(docs),source_positions=len(allrows),manifest_count=len(docs),payload_hash_size_row_checks=filechecks,quarantine_entries=len(held),distinct_position_ids=len(pids),distinct_source_record_ids=len(sids),reported_fund_registries=len(set(regmap.values())),reported_manager_observation_ids=len(manager),actual_date_counts=dict(collections.Counter(r['portfolio_as_of_date'] or 'undated' for r in allrows)),valuation_currency_counts=dict(collections.Counter(r['valuation_currency'] or 'unresolved' for r in allrows)),known_date_isin_groups=len(same),same_date_cross_fund_isin_groups=len(cross),same_date_cross_fund_source_lines=sum(map(len,cross)),same_date_cross_fund_mixed_valuation_currency_groups=sum(len({r['valuation_currency'] for _,r in x})>1 for x in cross),same_fund_date_isin_duplicate_groups=len(dup),same_fund_date_isin_duplicate_lines=sum(map(len,dup)),same_fund_isin_multiple_date_candidate_groups=sum(len(x)>1 for x in hist.values()),undated_excluded_from_overlap=sum(not r['portfolio_as_of_date'] for r in allrows),explicit_reported_class_isins=len([x for x,v in classmap.items() if v]),cross_fund_exact_class_isin_candidate_rows=sorted(crossfund_class,key=lambda x:(x['source_date'],x['position_id'],x['reported_class_fund_registry'])),limitations='Exact reported fund registry/date/ISIN observations only. Within-fund duplicate source lots and same-ISIN different funds held separately; cross-fund class candidates are NOT canonical identity or parent holdings. No valuation sum, no lookthrough, no trade dates; undated excluded.')
 return out
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('directory',type=Path);p.add_argument('output',type=Path);x=p.parse_args();r=audit(x.directory);x.output.write_text(json.dumps(r,ensure_ascii=False,indent=2,sort_keys=True)+'\n')
