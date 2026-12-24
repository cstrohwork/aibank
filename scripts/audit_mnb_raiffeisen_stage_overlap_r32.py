#!/usr/bin/env python3
"""Audit source-isolated Raiffeisen stage envelopes; no parent rollup/merge."""
import argparse, collections, hashlib, json, pathlib
EXPECTED = {"17746545327":"b53329358a8ce69362a7da2bfcca019cb0000ccea4e0d7aebc2db3925845c98e","17749337488":"8d881b8dc01b2046c3532319919cbefac725449795336133f062e01c24bac7b3","17753193731":"40a0a9d3eedd4128493186d44eeed9fa795a2a474c2deb89e5d6088d41e2d708","17761582069":"d0922f0d5b4318937dba73de9a0257c90fcc0859efb8e11c86a677dac420d6ee","17766795101":"ece2ef324294bfae66560d25fe7804109b96b574db33867231522ff4f18c080e","17768922398":"a176cf2785efc0b57e3b8adcb15c9c37a5d402ab95f5bbf6d258a54d9e3d4a4b"}
def sha(b): return hashlib.sha256(b).hexdigest()
def load(path): return [json.loads(l) for l in path.read_bytes().splitlines()]
def audit(root):
 pos=[]; holds=[]; docmap={}; entities={}; artifacts=[]; manifests=0; checks=0
 for iid,pin in sorted(EXPECTED.items()):
  archive=root/(iid+'.zip'); assert sha(archive.read_bytes())==pin,'archive digest mismatch'
  mpaths=sorted((root/iid).rglob('manifest.json'))
  assert len(mpaths)==2,'two immutable document bundles expected'
  rr=[]
  for m in mpaths:
   d=json.loads(m.read_bytes()); manifests+=1
   for name,entry in d['files'].items():
    raw=(m.parent/name).read_bytes()
    assert sha(raw)==entry['sha256'] and len(raw)==entry['bytes']
    if entry['rows'] is not None: assert len(raw.splitlines())==entry['rows']
    checks+=1
   docs=load(m.parent/'source_documents.jsonl'); assert len(docs)==1
   doc=docs[0]; sid=doc['source_document_id']; assert sid not in docmap
   docmap[sid]=doc
   for e in load(m.parent/'entities.jsonl'):
    assert e['source_document_id']==sid
    entities[(sid,e['entity_id'])]=e
   p=load(m.parent/'positions.jsonl'); q=load(m.parent/'quarantine.jsonl')
   assert len(p)==len(q) and {x['position_id'] for x in p}=={x['position_id'] for x in q}
   assert all(x['source_document_id']==sid for x in p+q)
   assert all(x['shares'] is None and x['trade_date'] is None and x['ultimate_parent_id'] is None and x['market_value'] is None and x['original_public_filing_date'] is None and x['latest_position_specific_amendment_date'] is None for x in p)
   pos.extend(p);holds.extend(q)
   rr.append({'source_record_id':doc['source_record_id'],'manifest_sha256':sha(m.read_bytes()),'source_positions':len(p)})
  artifacts.append({'artifact_id':int(iid),'artifact_sha256':pin,'documents':rr})
 assert len(docmap)==12 and len(pos)==len(holds)==373
 assert len({p['position_id'] for p in pos})==len({p['source_record_id'] for p in pos})==373
 dated=collections.defaultdict(list);same=collections.defaultdict(list);byfund=collections.defaultdict(set)
 funds=set(); manager_ids=set(); currencies=collections.Counter()
 for p in pos:
  e=entities[p['source_document_id'],p['holder_observation_id']]
  assert e['entity_type']=='fund_portfolio_not_share_class'
  assert e['canonical_entity_id'] is None and e['ultimate_parent_id'] is None
  fund=e['reported_fund_registry_id'];funds.add(fund)
  manager_ids.add(e['reported_manager_id'])
  currencies[p['valuation_currency'] or 'unresolved']+=1
  dt,isin=p['portfolio_as_of_date'],p['reported_isin']
  if dt is None: continue
  assert p['isin_checksum_valid']
  dated[dt,isin].append((fund,p['valuation_currency'],p['position_id']))
  same[dt,fund,isin].append(p['position_id'])
  byfund[fund,isin].add(dt)
 same_groups=[v for v in same.values() if len(v)>1]
 crosses=[v for v in dated.values() if len({x[0] for x in v})>1]
 assert len(funds)==12 and len(manager_ids)==1
 return dict(source_only=True,canonical_eligible=0,canonical_merge_performed=False,source_requests=0,archive_receipts=artifacts,manifest_count=manifests,payload_hash_size_row_checks=checks,source_documents=len(docmap),source_positions=len(pos),quarantine_entries=len(holds),distinct_position_ids=len({p['position_id'] for p in pos}),distinct_source_record_ids=len({p['source_record_id'] for p in pos}),reported_fund_registries=len(funds),reported_manager_observation_ids=len(manager_ids),actual_date_counts=dict(sorted(collections.Counter(p['portfolio_as_of_date'] or 'undated' for p in pos).items())),valuation_currency_counts=dict(sorted(currencies.items())),known_date_isin_groups=len(dated),same_fund_date_isin_duplicate_groups=len(same_groups),same_fund_date_isin_duplicate_lines=sum(len(x) for x in same_groups),same_date_cross_fund_isin_groups=len(crosses),same_date_cross_fund_source_lines=sum(len(x) for x in crosses),same_date_cross_fund_mixed_valuation_currency_groups=sum(len({x[1] for x in group})>1 for group in crosses),same_fund_isin_multiple_date_candidate_groups=sum(len(v)>1 for v in byfund.values()),undated_excluded_from_overlap=30,limitations='Exact reported ISIN/fund registry/date evidence only. Within-fund repeated rows held, cross-fund overlap distinct positions not duplicates or parent holdings. Mixed valuation denominations never summed. Multiple dates not trade observations; fund-of-fund lookthrough remains unverified. No raw PDF comparison or canonical identity/admission.')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('artifact_dir',type=pathlib.Path);a=p.parse_args()
 print(json.dumps(audit(a.artifact_dir),indent=2,sort_keys=True))
