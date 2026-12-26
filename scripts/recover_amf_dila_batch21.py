#!/usr/bin/env python3
"""Exact same-raw interpretation recovery for DILA batch 21 (no source calls)."""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import fetch_amf_dila_threshold as f

NAMES = "first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth".split()
EXPECTED = {
    "receipt.json": "62ac651f2d083575f52e816d2e2fa67658c918258cd1d05cce95e95c72c94033",
    "amf-batch21-status.json": "add22b1a5276a49ac8f57cae1487ab38203f5f98901f344075980f2554532a35",
    "budget.json": "6aabcde231719e6bdf42e3bd273294978dc3a59482d10acbd8ba94149fcfd9d1",
    "index.json": "d95d717ffea94df7b9088d4dd6213f03aee9c33bdb474be783e8f31b0fc87df8",
}
PINS = {
    "650718_20261016": ("226C1684", "BlackRock Inc.", "FR0010313833", "3712417", "4.88", "3.89", "76060831", "95375484", "2026-09-30", "2026-10-01"),
    "650707_20261016": ("226C1679", "J.P. Morgan Chase & Co.", "FR0010417345", "29212362", "9.29", "9.29", "314388807", "314388807", "2026-09-29", "2026-10-01"),
    "650696_20261016": ("226C1660", "The Goldman Sachs Group, Inc", "FR0013176526", "11766772", "4.79", "4.25", "245607624", "276893345", "2026-09-24", "2026-09-29"),
}
QUALIFIERS = {
    "650697_20261016": "reported_indirect_control_scope_basis",
    "650709_20261016": "reported_notice_client_fund_scope_basis",
}


def h(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def records(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def validate(src, receipt):
    assert len(receipt["results"]) == 11
    for result in receipt["results"]:
        assert result["status"] == "staged"
        raw = src / (result["source_record_id"] + "-" + result["sha256"] + ".pdf")
        dest = src / "staged/amf_dila_threshold_notice" / result["sha256"]
        assert h(raw) == result["sha256"] and h(dest / "manifest.json") == result["manifest_sha256"]
        assert raw.read_bytes() == (dest / "source.pdf").read_bytes()
        manifest = json.loads((dest / "manifest.json").read_text())
        assert manifest["counts"] == result["counts"]
        for name, entry in manifest["files"].items():
            payload = dest / name
            assert h(payload) == entry["sha256"] and payload.stat().st_size == entry["bytes"]
            if entry["rows"] is not None:
                assert len(payload.read_bytes().splitlines()) == entry["rows"]


def replay(src, dest, offset, names):
    for file in src.iterdir():
        if file.is_file():
            shutil.copy2(file, dest / file.name)
    with patch.object(f, "get", side_effect=AssertionError("source GET forbidden")):
        return f.batch(dest, offset=offset, limit=12, prior_index=dest / "prior-index.json",
                       earlier_indexes=tuple(dest / (n + "-index.json") for n in names))


def exact_stage(old, new):
    files = [x for x in (old / "staged").rglob("*") if x.is_file()]
    assert len(files) == 77
    assert {x.relative_to(old) for x in files} == {
        x.relative_to(new) for x in (new / "staged").rglob("*") if x.is_file()}
    assert all(x.read_bytes() == (new / x.relative_to(old)).read_bytes() for x in files)


def recover(src, previous, out, predecessor_out):
    assert not out.exists(), "use fresh output for immutable replay"
    out.mkdir(parents=True)
    for name, digest in EXPECTED.items():
        assert h(src / name) == digest, "pinned prior payload checksum mismatch"
    old = json.loads((src / "receipt.json").read_text())
    assert old["offset"] == 213 and old["anchor"]["excluded_anchor_id"] == "650749_20261016"
    assert len(old["anchor"]["previous_ids"]) == 214
    assert not {r["source_record_id"] for r in old["results"]} & set(old["anchor"]["previous_ids"])
    assert hashlib.sha256(("\n".join(sorted(old["anchor"]["previous_ids"])) + "\n").encode()).hexdigest() == "7bcaa44e06124a589c63e6de32b2462da012d4ff44adb67b601bff2a2bfa1b26"
    validate(src, old)
    prior = json.loads((previous / "receipt.json").read_text())
    assert h(previous / "index.json") == prior["index_sha256"] == "0b126ea97a8c858e440abc471b379e8abbc8b46755df663ae13f867a611bcaeb"
    validate(previous, prior)
    assert [h(src / (n + "-index.json")) for n in NAMES] == old["anchor"]["earlier_index_sha256"]
    assert set(prior["anchor"]["previous_ids"]) | {r["source_record_id"] for r in prior["results"]} == set(old["anchor"]["previous_ids"])
    # The same literal 'qu’il contrôle' correction also applies to two
    # earlier immutable BofA notices. Preserve the predecessor artifact
    # separately and package only this three-row qualifier restatement.
    assert h(previous/"receipt.json")=="20287f8d61b94464b81e8ba3c85d29b376a6f128be1d1c2a818e5869ed3e42c8"
    assert h(previous/"recovery-status.json")=="9fe72d7b86a377af123ed641df1283e02e7a27ad2474a32868d69fcd6b02a359"
    assert not predecessor_out.exists()
    predecessor_out.mkdir(parents=True)
    previous_new=replay(previous,predecessor_out,202,NAMES[:-1])
    validate(predecessor_out,previous_new)
    assert previous_new["anchor"]==prior["anchor"] and previous_new["index_sha256"]==prior["index_sha256"]
    predecessor_pins={"653198_20261103":["4754159","4196156"],"650751_20261016":["4344835"]}
    pred_changed=[]
    for x,y in zip(prior["results"],previous_new["results"]):
        rid=x["source_record_id"]
        assert {k:x[k] for k in x if k!="manifest_sha256"}=={k:y[k] for k in y if k!="manifest_sha256"}
        a=previous/"staged/amf_dila_threshold_notice"/x["sha256"]
        b=predecessor_out/"staged/amf_dila_threshold_notice"/y["sha256"]
        delta={z.name for z in a.iterdir() if z.read_bytes()!=(b/z.name).read_bytes()}
        if rid in predecessor_pins:
            old_rows=records(a/"positions.jsonl");new_rows=records(b/"positions.jsonl")
            assert [z["reported_threshold_share_equivalent_count"] for z in new_rows]==predecessor_pins[rid]
            assert all(z["reported_holder_name"]=="Bank of America Corporation" for z in new_rows)
            key="reported_indirect_control_scope_basis"
            assert all(key not in z for z in old_rows) and all(key in z for z in new_rows)
            assert [{k:v for k,v in z.items() if k!=key} for z in new_rows]==old_rows
            assert delta=={"manifest.json","positions.jsonl"}
            pred_changed.append(rid)
        else:
            assert not delta
    assert set(pred_changed)==set(predecessor_pins)
    with TemporaryDirectory() as tmp:
        target=Path(tmp)
        assert replay(predecessor_out,target,202,NAMES[:-1])==previous_new
        exact_stage(predecessor_out,target)
    (predecessor_out/"prior-interpreted-receipt.json").write_bytes((previous/"receipt.json").read_bytes())
    (predecessor_out/"prior-recovery-status.json").write_bytes((previous/"recovery-status.json").read_bytes())
    predecessor_status={
        "prior_artifact_id":17770350808,"prior_artifact_sha256":"cfe1b16a2951b429635f2e17f35f468e7a04d457090a74fab78e688408ec832f",
        "source_index_sha256":previous_new["index_sha256"],"stage_documents":11,"source_position_rows":9,
        "contributing_documents":8,"quarantine_records":3,"quarantined_documents":3,"wholly_held_documents":3,
        "partially_held_documents":0,"issuer_isins":7,"prior_manifests_byte_identical":9,
        "qualifier_only_records":sorted(pred_changed),"qualifier_only_rows":3,"recovered_observations":0,
        "source_requests":0,"new_source_documents":0,"canonical_eligible":0,"canonical_merge_performed":False,
        "raw_vintage_unchanged":True,"fresh_stage_77_files_byte_identical":True,
    }
    (predecessor_out/"scope-recovery-status.json").write_text(json.dumps(predecessor_status,indent=2,sort_keys=True)+"\n")

    new = replay(src, out, 213, NAMES)
    (out / "prior-receipt.json").write_bytes((src / "receipt.json").read_bytes())
    assert new["index_sha256"] == old["index_sha256"] and new["anchor"] == old["anchor"]
    validate(out, new)
    changed, unchanged = [], []
    obs = contributors = qcount = whole = partial = 0
    isins = set()
    for x, y in zip(old["results"], new["results"]):
        rid = x["source_record_id"]
        assert {k: x[k] for k in x if k not in ("manifest_sha256", "counts")} == {k: y[k] for k in y if k not in ("manifest_sha256", "counts")}
        a = src / "staged/amf_dila_threshold_notice" / x["sha256"]
        b = out / "staged/amf_dila_threshold_notice" / y["sha256"]
        assert (a / "source.pdf").read_bytes() == (b / "source.pdf").read_bytes()
        delta = {z.name for z in a.iterdir() if z.read_bytes() != (b / z.name).read_bytes()}
        rows, prior_rows, quarantines = records(b/"positions.jsonl"), records(a/"positions.jsonl"), records(b/"quarantine.jsonl")
        if rid in PINS:
            assert len(rows)==len(prior_rows)+1 and rows[:-1]==prior_rows and not quarantines
            z=rows[-1]
            n,name,isin,count,cp,vp,cap,vote,crossing,received=PINS[rid]
            assert z["source_record_id"].startswith(n+":")
            assert (z["reported_holder_name"],z["reported_isin"],z["reported_threshold_share_equivalent_count"],z["reported_threshold_voting_rights_total"],z["reported_capital_interest_pct"],z["reported_voting_rights_pct"],z["reported_capital_denominator"],z["voting_rights_denominator"],z["reported_threshold_position_date"],z["declaration_received_date"])==(name,isin,count,count,cp,vp,cap,vote,crossing,received)
            assert z["reported_crossing_direction"]=="baisse"
            assert delta==({"manifest.json","positions.jsonl","entities.jsonl","quarantine.jsonl","securities.jsonl"} if rid=="650696_20261016" else {"manifest.json","positions.jsonl","entities.jsonl","quarantine.jsonl"} if rid=="650718_20261016" else {"manifest.json","positions.jsonl","entities.jsonl"})
            if rid=="650718_20261016":
                assert "separate explicit receipt" in z["reported_repeated_client_fund_declarant_basis"]
                assert "not manager beneficial" in z["reported_notice_client_fund_scope_basis"]
            if rid=="650707_20261016":
                assert z["reported_notice_printed_declaration_ordinal"]==3 and z["source_declaration_ordinal"]==2
                assert "narrative intention not a holding" in z["reported_same_letter_declarant_basis"]
        elif rid in QUALIFIERS:
            assert len(rows)==len(prior_rows)==1 and not quarantines
            key=QUALIFIERS[rid]
            assert key not in prior_rows[0] and key in rows[0]
            assert {k:v for k,v in rows[0].items() if k!=key}==prior_rows[0]
            assert delta=={"manifest.json","positions.jsonl"}
        else:
            assert not delta
        (changed if delta else unchanged).append(rid)
        obs += len(rows); contributors += bool(rows); qcount += len(quarantines)
        whole += bool(quarantines and not rows); partial += bool(quarantines and rows)
        for z in rows:
            isins.add(z["reported_isin"])
            assert z["aggregation_eligibility"].startswith("withheld_nonadditive")
            assert all(z[k] is None for k in ("shares", "voting_rights", "native_currency", "market_value", "reported_share_class", "portfolio_as_of_date", "original_public_filing_date", "latest_position_specific_amendment_date", "trade_date", "ultimate_parent_id"))
    assert set(changed)==set(PINS)|set(QUALIFIERS) and len(unchanged)==6
    assert (obs,contributors,qcount,whole,partial,len(isins))==(13,11,0,0,0,10)
    with TemporaryDirectory() as tmp:
        target=Path(tmp)
        assert replay(out,target,213,NAMES)==new
        exact_stage(out,target)
    status={
        "prior_artifact_id":17774092995,"prior_artifact_sha256":"459313a3ac0f125ecdaf42d8d0af693bc74dcd86d6ab9c2c8a0093b6f3008a4e",
        "prior_receipt_sha256":EXPECTED["receipt.json"],"source_index_sha256":new["index_sha256"],
        "stage_documents":11,"source_position_rows":obs,"contributing_documents":contributors,"issuer_isins":len(isins),
        "quarantine_records":qcount,"quarantined_documents":whole+partial,"wholly_held_documents":whole,"partially_held_documents":partial,
        "prior_manifests_byte_identical":len(unchanged),"prior_batch_qualifier_only_records":sorted(pred_changed),"prior_batch_qualifier_only_rows":3,"prior_batch_corrected_77_files_byte_identical":True,"fresh_stage_77_files_byte_identical":True,
        "reinterpreted_record_ids":sorted(changed),"recovered_observations":3,"qualifier_only_records":sorted(QUALIFIERS),
        "source_requests":0,"new_source_documents":0,"canonical_eligible":0,"canonical_merge_performed":False,"raw_vintage_unchanged":True,
    }
    (out/"recovery-status.json").write_text(json.dumps(status,indent=2,sort_keys=True)+"\n")
    return status


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("prior",type=Path)
    p.add_argument("previous",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("predecessor_output",type=Path)
    a=p.parse_args()
    print(json.dumps(recover(a.prior,a.previous,a.output,a.predecessor_output),sort_keys=True))
