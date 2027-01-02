#!/usr/bin/env python3
"""Offline exact artifact check of selected reported issuer identifiers.

Source-level look-through rows only. Never infer actual shares, trade dates,
economic owner, beneficial owner, native currency, or cross-pool change.
"""
import argparse, hashlib, json, zipfile
from pathlib import Path
PINNED={
 '17675857486':('d51ad6901c07525958e219e3cba65008361fbeb886da1161c46eee7ea14d5c79','2025-12-31',4923),
 '17687370931':('3d96e81b7915179c655af32d2bdea13b8ed04a819487afb128c619747f018f94','2026-03-31',4204),
 '17716485677':('a7d25f860fc33a3877a8ed9d56cbc0275c26db20382c0b066eb670f72443d7ea','2026-06-30',4871),
}
ISSUERS={'KDP':('US49271V1008','KEURIG DR PEPPER'),'AAPL':('US0378331005','APPLE INC'),'NVDA':('US67066G1040','NVIDIA')}
def sha(b):return hashlib.sha256(b).hexdigest()
def audit(folder):
 result=[];total=0;checks=0
 for id,(digest,date,count) in PINNED.items():
  path=folder/(id+'.zip');assert sha(path.read_bytes())==digest
  with zipfile.ZipFile(path) as z:
   assert z.testzip() is None
   mf=[n for n in z.namelist() if n.endswith('/manifest.json') and n.startswith('staged/')];assert len(mf)==1
   m=json.loads(z.read(mf[0]));prefix=mf[0].rsplit('/',1)[0]+'/'
   assert not m['canonical_merge_performed'] and m['counts']['positions']==m['counts']['quarantined']==count
   for name,meta in m['files'].items():
    data=z.read(prefix+name);assert sha(data)==meta['sha256'] and len(data)==meta['bytes']
    if meta['rows'] is not None:assert len(data.splitlines())==meta['rows']
    checks+=1
   positions=[json.loads(line) for line in z.read(prefix+'positions.jsonl').splitlines()]
   qs=[json.loads(line) for line in z.read(prefix+'quarantine.jsonl').splitlines()]
   holds={p['position_id'] for p in qs if p.get('position_id') is not None}
   assert all(p['portfolio_as_of_date']==date for p in positions)
   total+=len(positions)
   for ticker,(isin,stem) in ISSUERS.items():
    exact=[p for p in positions if p.get('reported_isin')==isin]
    name_only=[p for p in positions if stem in str(p.get('reported_issuer_name','')).upper() and p.get('reported_isin')!=isin]
    verified=[]
    for p in exact:
     assert stem in p['reported_issuer_name'].upper()
     assert p['position_id'] in holds and p['reported_isin_valid'] and p['shares'] is None and p['trade_date'] is None and p['original_public_filing_date'] is None and p['latest_position_specific_amendment_date'] is None
     verified.append({k:p.get(k) for k in ('source_document_id','position_id','source_group','source_row','source_sheet','reported_isin','reported_issuer_name','reported_pool_name','reported_quantity','quantity_basis','market_value','market_value_currency','pct_portfolio','native_currency','shares','trade_date','original_public_filing_date','latest_position_specific_amendment_date','reported_share_class','ultimate_parent_id','aggregation_eligibility')})
    result.append(dict(artifact_id=int(id),artifact_sha256=digest,manifest_sha256=sha(z.read(mf[0])),portfolio_as_of_date=date,source_selected_row_count=count,test_issuer=ticker,expected_reported_isin=isin,exact_identifier_and_name_matches=len(exact),name_only_candidates=len(name_only),reported_rows=verified,not_additive=True,canonical_identity_verified=False,canonical_eligible=0))
 return dict(schema='eapf-shared-issuer-source-coverage-r39-v1',source='Environment Agency Pension Fund published lookthrough',source_requests=0,artifacts=3,manifest_payload_hash_checks=checks,source_rows_reopened=total,checks=result,marketwide_denominator=None,canonical_eligible=0,canonical_merge_performed=False,limitation='Exact source level lookthrough observations only; different pool labels not additive, no shares or trade/change inference, no issuer/master/beneficial identity approval; missing observations unavailable not zero.')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('folder',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
 a.output.write_text(json.dumps(audit(a.folder),sort_keys=True,indent=2,ensure_ascii=False)+'\n')
