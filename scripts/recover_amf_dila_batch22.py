#!/usr/bin/env python3
"""Exact same-raw interpretation recovery of DILA batch 22; source requests prohibited."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from recover_amf_dila_batch21 import h, records, validate, replay, exact_stage

NAMES="first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth twentieth".split()
EXPECTED={
    "receipt.json":"47db69aa7155611f80c591bfa1b44df976795965391e2d38c991a7294e2efbc2",
    "amf-batch22-status.json":"659e77e506a4e40342f9c28daab4499d677902804e0817ed344d22c279cd7507",
    "budget.json":"7f30d79c9edd19cafd1af3f6cceee69adb8e5fce24b8b6aa6560c127e1a3fe59",
    "index.json":"ffb9d479cb9c1c9a61031080349b79c53089bc36476adf654d67a5edaabea08f",
}
PINS={
    "648597_20261002":[("226C1654:1","NJJ Capital","FR0011992700","563762","563762","4.99","4.47","11278027","12598987","2022-05-04","2026-09-23"),
                        ("226C1654:2","NJJ Capital","FR0011992700","563762","1127524","4.99","8.57","11279527","13164249","2022-07-28","2026-09-23")],
    "648028_20260929":[("226C1640:2","J.P. Morgan Chase & Co.","FR0010417345","28639996","28639996","9.11","9.11","314388807","314388807","2026-09-23","2026-09-25")],
}
KEYS=("source_record_id","reported_holder_name","reported_isin","reported_threshold_share_equivalent_count","reported_threshold_voting_rights_total",
      "reported_capital_interest_pct","reported_voting_rights_pct","reported_capital_denominator","voting_rights_denominator","reported_threshold_position_date","declaration_received_date")

def recover(src:Path,out:Path):
    assert not out.exists(), "fresh immutable output required"
    out.mkdir(parents=True)
    for name,digest in EXPECTED.items():
        assert h(src/name)==digest, "pinned source payload mismatch"
    old=json.loads((src/"receipt.json").read_text())
    assert old["offset"]==224 and old["anchor"]["excluded_anchor_id"]=="650696_20261016"
    assert len(old["anchor"]["previous_ids"])==225
    assert not set(old["anchor"]["previous_ids"])&{x["source_record_id"] for x in old["results"]}
    assert hashlib.sha256(("\n".join(sorted(old["anchor"]["previous_ids"]))+"\n").encode()).hexdigest()=="0de5009f08d982d170ce360a58b324a5c29753aaa23d2839ae9f68188e93b5bf"
    assert [h(src/(n+"-index.json")) for n in NAMES]==old["anchor"]["earlier_index_sha256"]
    assert h(src/"prior-index.json")==old["anchor"]["prior_index_sha256"]
    validate(src,old)
    new=replay(src,out,224,NAMES)
    validate(out,new)
    assert new["anchor"]==old["anchor"] and new["index_sha256"]==old["index_sha256"]
    (out/"prior-receipt.json").write_bytes((src/"receipt.json").read_bytes())
    changed=[]
    obs=contributors=qcount=whole=partial=0
    isins=set()
    for x,y in zip(old["results"],new["results"]):
        rid=x["source_record_id"]
        assert {k:x[k] for k in x if k not in ("manifest_sha256","counts")}=={k:y[k] for k in y if k not in ("manifest_sha256","counts")}
        a=src/"staged/amf_dila_threshold_notice"/x["sha256"];b=out/"staged/amf_dila_threshold_notice"/y["sha256"]
        assert (a/"source.pdf").read_bytes()==(b/"source.pdf").read_bytes()
        for fn in (rid+".json",rid+"-"+x["sha256"]+".pdf"):
            assert (src/fn).read_bytes()==(out/fn).read_bytes()
        delta={z.name for z in a.iterdir() if z.read_bytes()!=(b/z.name).read_bytes()}
        rows=records(b/"positions.jsonl"); quarantines=records(b/"quarantine.jsonl")
        if rid in PINS:
            assert not records(a/"positions.jsonl")
            assert [tuple(z[k] for k in KEYS) for z in rows]==PINS[rid]
            assert delta=={"manifest.json","positions.jsonl","entities.jsonl","quarantine.jsonl","securities.jsonl"}
            assert len(quarantines)==1
            z=quarantines[0]
            if rid=="648597_20261002":
                assert [t["reported_position_specific_denominator_footnote"] for t in rows]==[2,3]
                assert [t["reported_crossing_direction"] for t in rows]==["baisse","hausse"]
                assert all(t["declaration_supplement_received_date"]=="2026-09-29" for t in rows)
                assert z["reason"]=="additional_dated_non_crossing_holding_outside_threshold_adapter"
                assert (z["reported_additional_position_dates"],z["reported_additional_threshold_share_equivalent_count"],
                        z["reported_additional_threshold_voting_rights_total"],z["reported_additional_capital_interest_pct"],
                        z["reported_additional_voting_rights_pct"],z["reported_additional_capital_denominator"],
                        z["reported_additional_voting_rights_denominator"],z["reported_denominator_footnote"])==(
                            ["2026-09-22"],"563762","1127524","4.80","7.86","11734619","14347354",4)
            else:
                assert rows[0]["reported_notice_printed_declaration_ordinal"]==3 and rows[0]["reported_crossing_direction"]=="baisse"
                assert "identity only" in rows[0]["reported_previous_addressed_quantity_held_basis"]
                assert z["reason"]=="denominator_percentage_mismatch" and z["declaration_ordinal"]==1
                assert (z["reported_threshold_share_equivalent_count"],z["reported_threshold_voting_rights_total"],z["reported_capital_interest_pct"],
                        z["reported_voting_rights_pct"],z["reported_capital_denominator"],z["reported_voting_rights_denominator"])==(
                            "36654171","36654171","11.02","11.02","314388807","314388807")
            changed.append(rid)
        else:
            assert not delta
            if rid=="650679_20261016":
                assert not rows and len(quarantines)==1 and quarantines[0]["reason"]=="index_pdf_isin_mismatch_or_invalid"
        obs+=len(rows); contributors+=bool(rows); qcount+=len(quarantines)
        whole+=bool(quarantines and not rows);partial+=bool(quarantines and rows)
        for z in rows:
            isins.add(z["reported_isin"])
            assert z["aggregation_eligibility"].startswith("withheld_nonadditive")
            assert all(z[k] is None for k in ("shares","voting_rights","native_currency","market_value","reported_share_class","portfolio_as_of_date","original_public_filing_date","latest_position_specific_amendment_date","trade_date","ultimate_parent_id"))
    assert set(changed)==set(PINS)
    assert (obs,contributors,qcount,whole,partial,len(isins))==(12,10,3,1,2,10)
    with TemporaryDirectory() as tmp:
        target=Path(tmp)
        assert replay(out,target,224,NAMES)==new
        exact_stage(out,target)
    status={
        "prior_artifact_id":17778018523,"prior_artifact_sha256":"06899e1a06efc7c44769277b7f300851c4b92e506d409dcca83205ab24ba96b5",
        "prior_receipt_sha256":EXPECTED["receipt.json"],"source_index_sha256":new["index_sha256"],
        "stage_documents":11,"source_position_rows":obs,"contributing_documents":contributors,"issuer_isins":len(isins),
        "quarantine_records":qcount,"quarantined_documents":whole+partial,"wholly_held_documents":whole,"partially_held_documents":partial,
        "prior_manifests_byte_identical":9,"fresh_stage_77_files_byte_identical":True,"reinterpreted_record_ids":sorted(changed),
        "recovered_observations":3,"source_requests":0,"new_source_documents":0,"canonical_eligible":0,
        "canonical_merge_performed":False,"raw_vintage_unchanged":True,
        "held_record_ids":{"650679_20261016":"index versus PDF ISIN discrepancy retained; never join personal holder",
            "648028_20260929":"printed ordinal 1 arithmetic mismatch, exact quantity retained; ordinal 3 separately supported",
            "648597_20261002":"later dated non-crossing snapshot not threshold observation; explicit 2026 supplementary receipt not public amendment"}
    }
    (out/"recovery-status.json").write_text(json.dumps(status,indent=2,sort_keys=True)+"\n")
    return status

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("prior",type=Path);p.add_argument("output",type=Path)
    a=p.parse_args();print(json.dumps(recover(a.prior,a.output),sort_keys=True))
