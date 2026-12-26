#!/usr/bin/env python3
"""One bounded exact-hash SPP PDF parser recovery only; no duplicate source rows."""
import argparse,json,time
from pathlib import Path
from stage_mnb_issuer_quarterly_scopes import SPP,urls,get,spp_text,pdf_text,sha,enc
PRIOR=Path(__file__).resolve().parents[1]/'CapitalSignal/source-handoffs/spp_q1_oam_r43_manual_indexed_receipt.json'
EXPECTED='4bab21a4443dba2ac229cb7b59ec0891dfb94b3db567087ebcc7068c9ac62abc'
def compare(raw,prior):
 if sha(raw)!=EXPECTED or len(raw)!=1472108:raise ValueError('new raw bytes not identical to quarantined prior transport')
 text=pdf_text(raw);p=spp_text(text)
 if spp_text(text)!=p:raise ValueError('parser replay mismatch')
 if not all(k in prior and v==prior[k] for k,v in p.items()):raise ValueError('raw parsed facts differ from manual source witness')
 return p
def run(root):
 root.mkdir(parents=True,exist_ok=True);out=root/'receipt.json'
 if out.exists():return json.loads(out.read_text())
 b=PRIOR.read_bytes();prior=json.loads(b)['source_fact_capsule']
 r=dict(source_record_id=SPP,source_requests=1,maximum_network_attempts=2,source_documents=0,incremental_source_observations=0,canonical_eligible=0,canonical_merge_performed=False,raw_payload_redistributed=False,manual_receipt_sha256=sha(b),prior_artifact_id=17891050933,prior_raw_sha256=EXPECTED,raw_parser_recovered=False)
 start=time.monotonic()
 try:
  raw,at=get(urls(SPP)[1]);r.update(raw_pdf_sha256=sha(raw),raw_pdf_bytes=len(raw),retrieved_at=at)
  p=compare(raw,prior)
  r.update(raw_parser_recovered=True,raw_text_parser_verified=True,verified_existing_source_rows=len(p['reported_rows']),verified_existing_joint_relationships=len(p['joint_voting_aggregate_observations']),raw_parsed_facts=p)
 except Exception as e:r.update(error=type(e).__name__+': '+str(e)[:150],raw_text_parser_verified=False)
 r['elapsed_seconds']=round(time.monotonic()-start,3);out.write_bytes(enc(r));return r
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args()
 r=run(a.output);print(json.dumps(r,sort_keys=True,indent=2));raise SystemExit(0 if r['raw_parser_recovered'] else 2)
