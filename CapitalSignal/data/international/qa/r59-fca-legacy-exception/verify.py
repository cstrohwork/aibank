#!/usr/bin/env python3
"""Offline exception receipt for the one legacy #122 FCA notice; no stage or canonical write.

Fetch the named historical Git blobs and the retained health ZIP from
the exact commits/run in PINS; put them under --input-dir using the keys
below. The status, docs and fixture are historical *claims*, not a
replacement for an absent original source. No data-source requests.
"""
import argparse
import hashlib
import json
import re
import zipfile
from datetime import date
from pathlib import Path

MERGE = "67e55d3696dc418ea3becbccd5c1bc23c3e808d9"
HEAD = "7c912e418927d28ef122c5a8d57bd0effab0de33"
CORPUS = "0b5e993a77d9717ebf6a8e37b248270a8c3185d4"
FREEZE = "1cc7c297d544ec776ff438fc34e9f8943fefb843"
PINS = {
    "status.json": [MERGE, "CapitalSignal/data/international/staging/status.json", "4e09d60d6419f0e76799fec600545a95d50ed21c"],
    "staging.md": [HEAD, "CapitalSignal/INTERNATIONAL_OWNERSHIP_STAGING.md", "777c050d4f16d37dd71f6888386beee14e8f0cfe"],
    "adapter.py": [HEAD, "scripts/international_ownership_stage.py", "97df34645b5d25b61071cfe76ad7b0d9efe1cf1c"],
    "tests.py": [HEAD, "tests/test_international_ownership_stage.py", "4af030fbd657326e606ceba66a437b0f0de25ef4"],
    "legacy-inventory.json": [HEAD, "CapitalSignal/data/international/source-inventory.json", "b9ab6c19ad5f7ed53e0abd7c3aa5be682ad897b3"],
    "r58-receipt.json": [CORPUS, "CapitalSignal/data/international/qa/r58-fca-retained-corpus/receipt.json", "5237b6be9815b3b472eb4be14dcc7c0405fb2960"],
    "r58-pins.json": [CORPUS, "CapitalSignal/data/international/qa/r58-fca-retained-corpus/pins.json", "122bafbbc68db81b3e98a00d148310feaa267f52"],
    "freeze-inventory.json": [FREEZE, "CapitalSignal/data/international/source-inventory-freeze-candidate-20261223.json", "be46e23aeba530d75c2881a093c6fd086aa15d1a"],
}
RECORD = "e33a21d2-c685-47c2-b0ed-b21350a9d730"
SOURCE = "fca_nsm_tr1"
SOURCE_HASH = "720ca833b8386e2dd3510d2edf8e375911fb7c4545505e4ef3ac522c8eec6a49"
HEALTH_SHA256 = "891d4166e3519715d1e898c825196f75fc98e82cf282519646c7df518b92bab8"

def require(condition, message):
    if not condition:
        raise ValueError(message)

def blob_sha(data):
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()

def legacy_hold(source, record, sha):
    """Matching immutable content or the same source record remains held.
    This is an exception roster predicate, never a global admission rule.
    Unmatched records are not cleared by this function.
    """
    if source == SOURCE and (record == RECORD or sha == SOURCE_HASH):
        return "hold_prior_source_missing_original_bytes_and_date_alias"
    return "not_evaluated"

def verify(root):
    inputs = {}
    for name, (_, _, expected) in PINS.items():
        data = (root / name).read_bytes()
        require(blob_sha(data) == expected, f"Git object mismatch: {name}")
        inputs[name] = data.decode()
    s = json.loads(inputs["status.json"])
    d = s["latest_batch"]
    require(d["source"] == SOURCE and d["source_record_id"] == RECORD
            and d["source_sha256"] == SOURCE_HASH, "legacy identity mismatch")
    require(d["positions"] == d["entities"] == d["securities"] == 1
            and d["quarantined"] == 0, "historical count changed")
    require(d["portfolio_as_of_date"] == d["threshold_crossing_date"] == "2026-12-04",
            "expected legacy alias not found")
    require(d["public_document_date"] == "2026-12-08" and d["trade_date"] is None,
            "legacy timeline differs")
    require(s["canonical_merge"]["performed"] is False
            and s["canonical_merge"]["released"] is False, "unexpected canonical write")
    require(s["coverage"]["fca_tr1_records_staged"] == 1
            and s["coverage"]["fca_tr1_market_denominator"] is None, "legacy census changed")
    md = inputs["staging.md"]
    for token in [RECORD, SOURCE_HASH, "December 4 threshold date",
                  "December 7 issuer-notified date", "December 8 public document date",
                  "24,138,668 attached voting rights (5.05%)",
                  "37,577,278 total voting rights including instruments (7.84%)"]:
        require(token in md, "historical source claim missing from staging note")
    adapter = inputs["adapter.py"].split("def build_fca_bundle(", 1)[1].split("def stage_fca(",1)[0]
    require(adapter.count('"portfolio_as_of_date": parsed["portfolio_as_of_date"]') == 2
            and '"effective_or_transaction_date": parsed["portfolio_as_of_date"]' in adapter
            and 'securities, [], retrieved_at' in adapter, "adapter semantics changed")
    t = inputs["tests.py"]
    require('self.assertEqual(row["portfolio_as_of_date"], "2026-12-04")' in t
            and "GB00B0SWJX34" in t, "historical fixture missing")
    require(date.fromisoformat(d["threshold_crossing_date"]) <
            date.fromisoformat("2026-12-07") < date.fromisoformat(d["public_document_date"]),
            "historical reported dates out of order")
    r = json.loads(inputs["r58-receipt.json"])
    c = r["counts"]
    pins = json.loads(inputs["r58-pins.json"])
    require(len(pins) == c["artifact_zip_pins_verified"] == 37
            and len({i["artifact_id"] for i in pins}) == 37, "R58 artifact roster changed")
    require(sum(i["source_position_rows"] for i in pins) == c["source_positions"] == 213
            and sum(i["selected_documents"] for i in pins) == c["selected_records"] == 219,
            "R58 row or document scope changed")
    require(c["numeric_observations"] + c["censored_observations"] == c["quarantined_positions"] == 213
            and c["failed_records_without_stage_position"] == 6
            and c["canonical_eligible_rows"] == 0 and c["raw_html_bytes_verified"] == 0,
            "R58 semantics changed")
    require(r["legacy_status_witness"]["blob"] == PINS["status.json"][2]
            and r["legacy_status_witness"]["record_id"] == RECORD
            and "outside corpus" in r["legacy_status_witness"]["scope"], "R58 legacy scope conflict")
    f = json.loads(inputs["freeze-inventory.json"])
    route = next(x for x in f["sources"] if x["source_id"] == "gb_fca_tr1")
    metric = route["coverage_metrics"][0]
    require(metric["processed"] == 214 and "220 attempted" in metric["scope"]
            and metric["denominator"] is None and route["marketwide_ownership_denominator"] is None
            and route["license_state"] == "conditional", "inventory scope or licence changed")
    old_route = json.loads(inputs["legacy-inventory.json"])["jurisdictions"]["GB"]["sources"][0]
    require(old_route["adapter"] == "fca-tr1" and
            "terms" in old_route["license_status"], "legacy source conditions absent")
    health = (root/"health.zip").read_bytes()
    require(hashlib.sha256(health).hexdigest() == HEALTH_SHA256, "health archive digest mismatch")
    with zipfile.ZipFile(root/"health.zip") as z:
        require(z.testzip() is None and z.namelist() == ["worker-health.json"], "unexpected health archive")
        require(json.loads(z.read("worker-health.json"))["status"] == "passed", "health not passed")
    return {
        "schema": "international-source-exception-receipt-v1",
        "purpose": "Exclude one historically reported FCA TR-1 sample from the typed release cohort until original bytes, lineage and identity are proven",
        "source": SOURCE,
        "jurisdiction": "GB",
        "source_record_id": RECORD,
        "legacy_reported_source_sha256_not_reverified": SOURCE_HASH,
        "source_home": route["public_source_home"],
        "rights": {"state": route["license_state"], "terms_url": route["license_url"],
                   "acceptable_use_policy_url": route["acceptable_use_policy_url"],
                   "conditions": route["license_conditions"],
                   "raw_redistributed": False},
        "legacy_claim_only_not_a_position": {
            "status_as_of": s["as_of"],
            "positions": d["positions"], "entities": d["entities"], "securities": d["securities"],
            "quarantined": d["quarantined"],
            "misnamed_portfolio_date": d["portfolio_as_of_date"],
            "reported_issuer_name": "London Stock Exchange Group PLC",
            "reported_notifier_name": "BlackRock, Inc.",
            "issuer_isin_literal_in_historical_test_fixture_only": "GB00B0SWJX34",
            "reported_attached_voting_rights": "24138668",
            "reported_attached_voting_pct": "5.05",
            "reported_total_voting_rights_including_instruments": "37577278",
            "reported_total_voting_pct": "7.84",
            "fixture_is_original_source": False,
        },
        "typed_exception_metadata_not_released": {
            "record_class": "event_driven_threshold_rights_not_full_portfolio",
            "threshold_crossing_date": d["threshold_crossing_date"],
            "issuer_notified_date": "2026-12-07",
            "public_document_date": d["public_document_date"],
            "date_evidence_basis": "historical committed status and staging note; no raw reparse",
            "portfolio_as_of_date": None, "original_public_filing_date": None,
            "latest_position_specific_amendment_date": None, "trade_date": None,
            "retrieved_at": None, "native_currency": None, "shares": None,
            "market_value": None, "canonical_security_id": None, "canonical_holder_id": None,
            "parent_id": None, "ordinary_share_denominator": None,
            "beneficial_ownership": None, "market_denominator": None,
            "coverage_type": "threshold_disclosure_not_full_portfolio",
            "frequency": "event_driven",
            "aggregation_eligibility": "none",
            "disposition": legacy_hold(SOURCE, RECORD, SOURCE_HASH),
            "source_position_verified": False, "canonical_eligible": False,
        },
        "coverage_reconciliation": {
            "historical_inventory_selected": 220,
            "historical_inventory_claimed_staged": 214,
            "retained_pinned_selected": 219,
            "retained_stage_verified": 213,
            "retained_numeric": 198, "retained_censored": 15,
            "retained_stage_quarantined": 213, "retained_unresolved_selected": 6,
            "legacy_claim_outside_retained_pins": 1,
            "legacy_explicit_hold_not_stage_verified": 1,
            "canonical_eligible": 0, "new_source_gets": 0, "new_positions": 0,
            "marketwide_denominator": None,
            "note": "220 selected accounting = 213 retained staged + 6 unresolved + 1 legacy exception; do not claim 214 verified typed positions.",
        },
        "verified_inputs": {"git_blob_pins": PINS,
            "health_artifact": {"run_id": 51252745312, "artifact_id": 17630330972,
                "sha256": HEALTH_SHA256, "zip_crc": "pass", "members": ["worker-health.json"]},
            "source_raw_html_or_exact_legacy_stage_bundle_located": False,
            "artifact_listing_scope": "head health run only worker-health.json; head stage run 51252745353 no retained artifact, original smoke test reported as local; R58 independent corpus excluded the row",
            "historical_claim_documents_verified": True,
            "original_source_sha_verified": False},
        "next_action": "Keep original vintage intact; #75 hold identified source record irrespective reported hash variation; locate already-authorized original retained source bytes, independently verify exact SHA and reparse typed threshold semantics, resolve class and legal notifier lineage before any acceptance. Do not substitute test fixture or reacquire under release-first directive. No canonical write.",
        "deadlines": {"dec24_missed": True, "source_inventory": "2027-01-05", "integration": "2027-01-29", "owner": "2027-01-31"},
    }

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    receipt = verify(args.input_dir)
    args.output.write_text(json.dumps(receipt, indent=2, sort_keys=True)+"\n")

if __name__ == "__main__":
    main()
