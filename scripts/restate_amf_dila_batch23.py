#!/usr/bin/env python3
"""Same-raw scope and statutory public-institution correction; no source requests."""
import argparse
import json
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from recover_amf_dila_batch21 import h,records,validate,replay,exact_stage

NAMES="first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth twentieth twentyfirst".split()
EXPECTED={
 "receipt.json":"6be0d8b191e97f6bb9cd7f9ea08d3927cc5430f314a80e42443307f8c7b18d76",
 "recovery-status.json":"85f9a736c648dfd2f68571d34feaea20e82057ac62242a3b3f801f69533c6f8e",
 "budget.json":"b68ca6067b003b001060f116c41e470b7d9c871d2b4590f7586a0203b35d0b11",
 "index.json":"267ef03b865a780be50c91ed71e13e510579252c49618cc639da1afd238ce4c6"
}
CDC="648023_20260929"; MERC="647450_20260925"
null_fields=("shares","voting_rights","native_currency","market_value","reported_share_class","portfolio_as_of_date","original_public_filing_date","latest_position_specific_amendment_date","trade_date","ultimate_parent_id")
def restore(src:Path,out:Path):
    assert not out.exists()
    out.mkdir(parents=True)
    for k,v in EXPECTED.items(): assert h(src/k)==v
    old=json.loads((src/"receipt.json").read_text())
    validate(src,old)
    assert old["offset"]==235 and len(old["anchor"]["previous_ids"])==236
    assert len(old["results"])==11 and not set(old["anchor"]["previous_ids"])&{x["source_record_id"] for x in old["results"]}
    assert h(src/"prior-index.json")==old["anchor"]["prior_index_sha256"]
    assert [h(src/(n+"-index.json")) for n in NAMES]==old["anchor"]["earlier_index_sha256"]
    new=replay(src,out,235,NAMES);validate(out,new)
    assert {k:v for k,v in old.items() if k!="results"}=={k:v for k,v in new.items() if k!="results"}
    (out/"superseded-r35-receipt.json").write_bytes((src/"receipt.json").read_bytes())
    obs=contributors=qcount=whole=partial=unchanged=0;isins=set()
    for x,y in zip(old["results"],new["results"]):
        rid=x["source_record_id"]
        assert rid==y["source_record_id"] and x["sha256"]==y["sha256"]
        a=src/"staged/amf_dila_threshold_notice"/x["sha256"]
        b=out/"staged/amf_dila_threshold_notice"/y["sha256"]
        assert (src/(rid+".json")).read_bytes()==(out/(rid+".json")).read_bytes()
        name=rid+"-"+x["sha256"]+".pdf"
        assert (src/name).read_bytes()==(out/name).read_bytes()
        old_rows=records(a/"positions.jsonl");rows=records(b/"positions.jsonl");q=records(b/"quarantine.jsonl")
        delta={z.name for z in a.iterdir() if z.read_bytes()!=(b/z.name).read_bytes()}
        if rid==CDC:
            assert x["sha256"]=="991e0c79e88e6d9f56591dbf7c8d07dd88a0b7697c559b57c2dfd190adcaacac"
            assert not old_rows and len(records(a/"quarantine.jsonl"))==1
            assert len(rows)==1 and not q
            r=rows[0]
            assert (r["reported_holder_name"],r["reported_isin"],r["reported_threshold_share_equivalent_count"],r["reported_threshold_voting_rights_total"],r["reported_capital_interest_pct"],r["reported_voting_rights_pct"],r["reported_capital_denominator"],r["voting_rights_denominator"],r["reported_threshold_position_date"],r["declaration_received_date"])==("Caisse des dépôts et consignations","FR001400PFU4","3439450","3439450","4.94","2.95","69589080","116641545","2026-09-21","2026-09-25")
            assert [z["reported_threshold_share_equivalent_count"] for z in r["reported_control_scope_components_nonadditive"]]==["0","1499945","1939505"]
            assert sum(int(z["reported_threshold_share_equivalent_count"]) for z in r["reported_control_scope_components_nonadditive"])==3439450
            assert len(records(b/"entities.jsonl"))==len(records(b/"securities.jsonl"))==1
            assert delta=={"manifest.json","positions.jsonl","entities.jsonl","securities.jsonl","quarantine.jsonl"}
        elif rid==MERC:
            assert x["sha256"]=="eefffb6ab9cb2c562d09a47b70f2a1d5d075e9b9537974b77519114e806b8970"
            assert len(rows)==len(old_rows)==1 and not q
            field="reported_notice_client_fund_scope_basis"
            assert field not in old_rows[0] and "not manager beneficial ownership" in rows[0][field]
            assert {k:v for k,v in rows[0].items() if k!=field}==old_rows[0]
            assert delta=={"manifest.json","positions.jsonl"}
        else:
            assert x==y and not delta
            unchanged+=1
        obs+=len(rows);contributors+=bool(rows);qcount+=len(q);whole+=bool(q and not rows);partial+=bool(q and rows)
        for z in rows:
            isins.add(z["reported_isin"])
            assert z["aggregation_eligibility"].startswith("withheld_nonadditive") and all(z[k] is None for k in null_fields)
    assert (obs,contributors,qcount,whole,partial,unchanged)==(9,9,2,2,0,9)
    with TemporaryDirectory() as tmp:
        target=Path(tmp);assert replay(out,target,235,NAMES)==new;exact_stage(out,target)
    status={"prior_artifact_id":17782955888,"prior_artifact_sha256":"67cad9b8fe95559e2c0a5500d4118261bb2b37d4995da44f4765f715f7a89bbf",
      "prior_receipt_sha256":EXPECTED["receipt.json"],"source_index_sha256":new["index_sha256"],"stage_documents":11,
      "source_position_rows":obs,"contributing_documents":contributors,"quarantine_records":qcount,"quarantined_documents":whole+partial,"wholly_held_documents":whole,"partially_held_documents":partial,"issuer_isins":len(isins),"prior_manifests_byte_identical":unchanged,"fresh_stage_77_files_byte_identical":True,
      "source_requests":0,"new_source_documents":0,"canonical_eligible":0,"canonical_merge_performed":False,"raw_vintage_unchanged":True,
      "recovered_document_id":CDC,"recovered_observations":1,"scope_only_restatement":MERC,
      "legal_identity_evidence_url":"https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000019300481",
      "scope_policy":"exact notice aggregate only; controlled entities are source table witnesses not separate holdings or parent rollup; MERCIALYS client/fund mandate is scope qualifier only"}
    (out/"recovery-status.json").write_text(json.dumps(status,indent=2,sort_keys=True)+"\n")
    return status
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("source",type=Path);p.add_argument("output",type=Path)
    a=p.parse_args();print(json.dumps(restore(a.source,a.output),sort_keys=True))
