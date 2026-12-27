#!/usr/bin/env python3
"""Recover one fail-closed DILA compound notice header from immutable batch23 caches."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from recover_amf_dila_batch21 import h,records,validate,replay,exact_stage

NAMES="first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth twentieth twentyfirst".split()
EXPECTED={
 "receipt.json":"852ec9effb3b4c105d82dc043db7b4b089e899cd496f3e3f4860a3b0d4c5043c",
 "amf-batch23-status.json":"c11c3fa35c2f192506c84c7b804a4cab78def8e74360c21abcefffa7304fb862",
 "budget.json":"b68ca6067b003b001060f116c41e470b7d9c871d2b4590f7586a0203b35d0b11",
 "index.json":"267ef03b865a780be50c91ed71e13e510579252c49618cc639da1afd238ce4c6"
}
FAIL_ID="647459_20260925"
FAIL_RAW="ae6629e391fa9b839365674e3fddc074b4753c858e920cf05f76b4b0ed4206e0"
def recover(src:Path,out:Path):
    assert not out.exists()
    out.mkdir(parents=True)
    for n,digest in EXPECTED.items(): assert h(src/n)==digest
    old=json.loads((src/"receipt.json").read_text())
    assert old["offset"]==235 and old["anchor"]["excluded_anchor_id"]=="648026_20260929"
    assert len(old["anchor"]["previous_ids"])==236
    assert hashlib.sha256(("\n".join(sorted(old["anchor"]["previous_ids"]))+"\n").encode()).hexdigest()=="01eb6e270f90af553283bd9317d6551e6ad10a8fa8701a62a3f28149c6878308"
    assert len(old["results"])==11 and not set(old["anchor"]["previous_ids"])&{x["source_record_id"] for x in old["results"]}
    assert h(src/"prior-index.json")==old["anchor"]["prior_index_sha256"]
    assert [h(src/(n+"-index.json")) for n in NAMES]==old["anchor"]["earlier_index_sha256"]
    bad=[x for x in old["results"] if x["status"]!="staged"]
    assert len(bad)==1 and bad[0]["source_record_id"]==FAIL_ID and bad[0]["error"]=="StageError: unrecognized AMF notice header"
    assert h(src/(FAIL_ID+"-"+FAIL_RAW+".pdf"))==FAIL_RAW
    assert json.loads((src/(FAIL_ID+".json")).read_text())["sha256"]==FAIL_RAW
    new=replay(src,out,235,NAMES)
    validate(out,new)
    assert new["anchor"]==old["anchor"] and new["index_sha256"]==old["index_sha256"]
    (out/"prior-receipt.json").write_bytes((src/"receipt.json").read_bytes())
    obs=contributors=qcount=whole=partial=0
    isins=set();unchanged=0
    for x,y in zip(old["results"],new["results"]):
        assert x["source_record_id"]==y["source_record_id"]
        rid=y["source_record_id"]
        b=out/"staged/amf_dila_threshold_notice"/y["sha256"]
        assert (src/(rid+".json")).read_bytes()==(out/(rid+".json")).read_bytes()
        name=rid+"-"+y["sha256"]+".pdf"
        assert (src/name).read_bytes()==(out/name).read_bytes()
        rows=records(b/"positions.jsonl");quarantines=records(b/"quarantine.jsonl")
        if rid==FAIL_ID:
            assert y["sha256"]==FAIL_RAW and y["notice_number"]=="226C1601" and y["notice_document_date"]=="2026-09-22"
            assert not rows and len(quarantines)==1
            q=quarantines[0]
            assert q["reason"]=="notice_amendment_lineage_requires_reconciliation"
            assert q["reported_notice_correction_reference_number"]=="226C1591"
            assert q["reported_notice_correction_reference_document_date"]=="2026-09-21"
            doc=json.loads((b/"source_documents.jsonl").read_text())
            assert doc["metadata_status"]=="NEW" and doc["metadata_linked_information_unit_id"] is None
            assert doc["original_public_filing_date"] is None and doc["latest_position_specific_amendment_date"] is None
            assert not records(b/"entities.jsonl") and not records(b/"securities.jsonl")
        else:
            assert x==y
            a=src/"staged/amf_dila_threshold_notice"/x["sha256"]
            assert h(a/"manifest.json")==x["manifest_sha256"]
            assert {z.name for z in a.iterdir()}=={z.name for z in b.iterdir()}
            assert all(z.read_bytes()==(b/z.name).read_bytes() for z in a.iterdir())
            unchanged+=1
        obs+=len(rows);contributors+=bool(rows);qcount+=len(quarantines)
        whole+=bool(quarantines and not rows);partial+=bool(quarantines and rows)
        for z in rows:
            isins.add(z["reported_isin"])
            assert z["aggregation_eligibility"].startswith("withheld_nonadditive")
            assert all(z[k] is None for k in ("shares","voting_rights","native_currency","market_value","reported_share_class","portfolio_as_of_date","original_public_filing_date","latest_position_specific_amendment_date","trade_date","ultimate_parent_id"))
    assert (obs,contributors,qcount,whole,partial,unchanged)==(8,8,3,3,0,10)
    with TemporaryDirectory() as tmp:
        target=Path(tmp)
        assert replay(out,target,235,NAMES)==new
        exact_stage(out,target)
    status={
        "prior_artifact_id":17782731181,"prior_artifact_sha256":"e60ef3faba723126dac6b69a4bb19d49c4167cf23ac2bc19f96f0b2d0d438f83",
        "prior_receipt_sha256":EXPECTED["receipt.json"],"source_index_sha256":new["index_sha256"],
        "stage_documents":11,"source_position_rows":obs,"contributing_documents":contributors,"issuer_isins":len(isins),
        "quarantine_records":qcount,"quarantined_documents":whole+partial,"wholly_held_documents":whole,"partially_held_documents":partial,
        "prior_manifests_byte_identical":10,"fresh_stage_77_files_byte_identical":True,
        "recovered_document_id":FAIL_ID,"recovered_document_raw_sha256":FAIL_RAW,
        "recovered_observations":0,"source_requests":0,"new_source_documents":0,"canonical_eligible":0,
        "canonical_merge_performed":False,"raw_vintage_unchanged":True,
        "source_failure_root_cause":"compound FS-DIV series suffix absent from previous header grammar; exact printed rectificatif reference requires correction lineage hold despite NEW metadata; no personal identity or position staged"
    }
    (out/"recovery-status.json").write_text(json.dumps(status,indent=2,sort_keys=True)+"\n")
    return status

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("prior",type=Path);p.add_argument("output",type=Path)
    a=p.parse_args();print(json.dumps(recover(a.prior,a.output),sort_keys=True))
