#!/usr/bin/env python3
"""Same-raw named FCPE and separate DWS crossings; permanently retain notice lineage conflict."""
import argparse,json,hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from recover_amf_dila_batch21 import h,records,validate,replay,exact_stage
NAMES="first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth twentieth twentyfirst twentysecond".split()
PIN={
"receipt.json":"6878cbb639edd18c7d05f20ef6ef93eedfe8cd10cae314231f607f0331e32258",
"amf-batch24-status.json":"c197fb41ce940586bb71f0d97de2fa5182fc848d8583658ac36460f5b7006b3d",
"budget.json":"4e401ae79e02de16acfb71a2e9142ffcbb2e73c85aae423072be142a2b2c6729",
"index.json":"d9cb1d2c3a93a81af6ef4844821c597e55bcab2229c8340987f5ea0a3f1b906a"}
def restore(src,out):
 assert not out.exists();out.mkdir(parents=True)
 for k,v in PIN.items(): assert h(src/k)==v
 old=json.loads((src/"receipt.json").read_text());validate(src,old)
 assert old["offset"]==246 and len(old["anchor"]["previous_ids"])==247 and old["anchor"]["excluded_anchor_id"]=="647450_20260925"
 assert len(old["results"])==11 and not set(old["anchor"]["previous_ids"])&{x["source_record_id"] for x in old["results"]}
 assert h(src/"prior-index.json")==old["anchor"]["prior_index_sha256"]
 assert [h(src/(n+"-index.json")) for n in NAMES]==old["anchor"]["earlier_index_sha256"]
 new=replay(src,out,246,NAMES);validate(out,new)
 assert {k:v for k,v in old.items() if k!="results"}=={k:v for k,v in new.items() if k!="results"}
 (out/"prior-receipt.json").write_bytes((src/"receipt.json").read_bytes())
 obs=contributors=qcount=whole=partial=unchanged=0;isins=set()
 for x,y in zip(old["results"],new["results"]):
  rid=x["source_record_id"];assert rid==y["source_record_id"] and x["sha256"]==y["sha256"]
  a=src/"staged/amf_dila_threshold_notice"/x["sha256"];b=out/"staged/amf_dila_threshold_notice"/y["sha256"]
  name=rid+"-"+x["sha256"]+".pdf"
  assert (src/(rid+".json")).read_bytes()==(out/(rid+".json")).read_bytes() and (src/name).read_bytes()==(out/name).read_bytes()
  rows=records(b/"positions.jsonl");oldrows=records(a/"positions.jsonl");q=records(b/"quarantine.jsonl")
  delta={z.name for z in a.iterdir() if z.read_bytes()!=(b/z.name).read_bytes()}
  if rid=="646733_20260921":
   assert x["sha256"]=="61244558589d6ac6ea449dbbdbe899490f393baea3f54b1232ec6bcf2706edcf"
   assert not oldrows and len(rows)==1 and not q
   r=rows[0]
   assert (r["reported_holder_name"],r["reported_notice_fund_scope_name"],r["reported_fund_type_as_printed"],r["reported_isin"],r["reported_threshold_share_equivalent_count"],r["reported_capital_interest_pct"],r["reported_voting_rights_pct"],r["reported_threshold_position_date"],r["declaration_received_date"])==("Vega Investment Solutions","Sequoia Plus","FCPE","FR0000124141","43055925","5.80","5.80","2026-09-15","2026-09-17")
   assert delta=={"manifest.json","positions.jsonl","securities.jsonl","quarantine.jsonl","entities.jsonl"}
  elif rid=="646726_20260921":
   assert x["sha256"]=="f73ea5f92620678140d7e6b578edace367f5523523ba4c6ba26049e6b6ac4761"
   assert len(oldrows)==1 and len(rows)==2 and len(q)==1
   assert [(r["reported_threshold_share_equivalent_count"],r["reported_capital_interest_pct"],r["reported_voting_rights_pct"],r["reported_threshold_position_date"],r["declaration_received_date"]) for r in rows]==[("2626474","5.24","4.67","2026-09-11","2026-09-17"),("1890115","3.77","3.36","2026-09-15","2026-09-18")]
   assert all(r["reported_holder_name"]=="DWS Investment GmbH" and r["reported_notice_footer_numbers"]==["226C1673"] and r["reported_notice_header_number"]=="226C1573" and r["reported_isin"]=="FR0004163111" for r in rows)
   assert oldrows[0]["position_id"]==rows[0]["position_id"] and rows[0]["position_id"]!=rows[1]["position_id"]
   assert q[0]["reason"]=="notice_header_footer_number_conflict_requires_lineage_review"
   assert delta=={"manifest.json","positions.jsonl","source_documents.jsonl","quarantine.jsonl","entities.jsonl"}
  else:
   assert x==y and not delta;unchanged+=1
  obs+=len(rows);contributors+=bool(rows);qcount+=len(q);whole+=bool(q and not rows);partial+=bool(q and rows);isins|={r["reported_isin"] for r in rows}
  for r in rows:
   assert r["aggregation_eligibility"].startswith("withheld_nonadditive") and all(r[k] is None for k in ("shares","voting_rights","native_currency","market_value","reported_share_class","portfolio_as_of_date","original_public_filing_date","latest_position_specific_amendment_date","trade_date","ultimate_parent_id"))
 assert (obs,contributors,qcount,whole,partial,unchanged)==(12,10,2,1,1,9)
 with TemporaryDirectory() as tmp:
  t=Path(tmp);assert replay(out,t,246,NAMES)==new;exact_stage(out,t)
 status={"prior_artifact_id":17786650794,"prior_artifact_sha256":"13a11caa040c0cbe06a7fcdc9ffbd3ed800169e04bbbb8cbe3677c1e26695660","prior_receipt_sha256":PIN["receipt.json"],"source_index_sha256":new["index_sha256"],"stage_documents":11,"source_position_rows":obs,"contributing_documents":contributors,"quarantine_records":qcount,"quarantined_documents":whole+partial,"wholly_held_documents":whole,"partially_held_documents":partial,"issuer_isins":len(isins),"prior_manifests_byte_identical":unchanged,"fresh_stage_77_files_byte_identical":True,"source_requests":0,"new_source_documents":0,"canonical_eligible":0,"canonical_merge_performed":False,"raw_vintage_unchanged":True,"recovered_observations":2,"recovered_document_ids":["646733_20260921","646726_20260921"],"remaining_notice_lineage_hold":"GENFIT 226C1573 header and 226C1673 footer preserved; AMF catalogue metadata QA only; separate dated threshold holdings and no collateral-as-shares inference.","metadata_identity_witnesses":["https://annuaire-entreprises.data.gouv.fr/entreprise/353690514","https://bdif.amf-france.org/fr/details/226C1573","https://bdif.amf-france.org/fr/details/226C1673"]}
 (out/"recovery-status.json").write_text(json.dumps(status,indent=2,sort_keys=True)+"\n")
 return status
if __name__=="__main__":
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("source",type=Path);p.add_argument("output",type=Path)
 a=p.parse_args();print(json.dumps(restore(a.source,a.output),sort_keys=True))
