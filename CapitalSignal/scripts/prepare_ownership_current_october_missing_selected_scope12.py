#!/usr/bin/env python3
"""Scope12: retained October N-PORT source-only review, no selected or canonical rows.

The current ledger could not be read; exact older ledger/context is explicitly
limited to that checkpoint. Current selected-tree absence is not derived from
a failed file response. No trade or position-change date is imputed.
"""
import argparse
from collections import Counter
import gzip
import hashlib
import io
import json
from pathlib import Path
from unittest.mock import patch

import prepare_ownership_october_fund_scoped_handoffs as p

h = p.h
require = p.require
MAIN = "40ee227f8a98aa79e2559ac81780eb24f9763228"
CURRENT_LEDGER = "2dad121e5f3ad0c252db1fdd50edcf9908cf4e4f"
CURRENT_NORMALIZED = "3428d63eac2aee9d1bfae438dc638e9039619a13"
LEDGER = "31bfcc1c19913fcd6839619cc688c030d2be7327"
LEDGER_SHA = "f92b574746e48b3f51d22360a5410d9d01fdcb03944431e1558a1ad6853c6b56"
OLD_NORMALIZED = "b18f716ed7f2dd5a663992f163269917eecee198"
SELECTED = "33602767e6cff40b7f8aff0de95536c9b1bde8e9"
SCOPE = {"0000861469-26-000061": ("0000861469", "S000009097", 472),
         "0000940400-26-051189": ("0001070287", "S000004644", 177),
         "0001410368-26-136492": ("0000861929", "S000001014", 509)}
PERIODS = {a: ("2026-10-30" if a == "0000940400-26-051189" else "2026-10-31") for a in SCOPE}
PINS_SHA = "17dd671b1afda0a0798fb9ed89f0067380a2c53788ac1def0cba32da5070c276"
HELPER = "649798cb7f473dd3d3b8a7fb6354ed2c620bd02a"


def portable_jsonl(path, rows):
    """Pin the portable gzip header (OS=255), not gzip.compress's OS default."""
    raw = b"".join(h.stable(r)+b"\n" for r in rows)
    buf = io.BytesIO()
    with gzip.GzipFile(filename="", fileobj=buf, mode="wb", mtime=0, compresslevel=9) as f:
        f.write(raw)
    b = buf.getvalue()
    require(b[9] == 255 and gzip.decompress(b) == raw, "portable_gzip")
    path.write_bytes(b)
    return {"rows": len(rows), **h.pin(b), "uncompressed_sha256": hashlib.sha256(raw).hexdigest()}


def review_pointers(rows):
    """Reciprocal source-only pointers, deliberately not candidate/query rows."""
    out = []
    for r in rows:
        require(r["candidate_status"] == "held" and "selected_current_snapshot_missing" in r["holds"],
                "no_selected_admission")
        require(all(r.get(k) is None for k in ("trade_date", "separately_sourced_effective_date",
                "first_public_disclosure_candidate", "latest_position_specific_update_candidate",
                "event_candidate")), "no_inferred_dates")
        if not (r.get("source_ready_before_selected_view") and
                r.get("source_reported_investment_country") == "US" and
                r.get("security_id_candidate") in h.PILOTS):
            continue
        out.append({**{k:r[k] for k in ("accession", "source_row", "reporter_id", "security_id_candidate",
                    "quantity", "value_usd", "portfolio_date", "public_filing_date", "accepted_at",
                    "source_url", "source_row_xml_sha256", "raw_submission_sha256", "normalized_row_sha256")},
                    "status":"source_only_review_pointer", "canonical_eligible":False,
                    "latest_ledger_verified":False, "first_public_disclosure":None,
                    "latest_position_specific_update":None, "effective_date":None, "trade_date":None})
    require(len({(r["accession"],r["source_row"]) for r in out})==len(out), "pointer_unique")
    return (sorted(out, key=lambda x:(x["security_id_candidate"],x["reporter_id"],x["accession"],x["source_row"])),
            sorted(out, key=lambda x:(x["reporter_id"],x["security_id_candidate"],x["accession"],x["source_row"])))


def prepare(root, shards, output):
    require(p.git(Path(p.__file__).read_bytes()) == HELPER, "scoped_helper_pin")
    b = (root/"pins.json").read_bytes()
    require(hashlib.sha256(b).hexdigest()==PINS_SHA, "context_pin_manifest")
    pins=json.loads(b)
    require({k:tuple(v) for k,v in pins["target"].items()}==SCOPE, "target_scope")
    require(len(pins["context"])==16, "context_denominator")
    nt=h.checked_tree(root/"normalized-funds-tree.json",OLD_NORMALIZED)
    ft=h.checked_tree(root/"funds-tree.json",SELECTED)
    for x in pins["context"]:
        a=x["accession"]
        require(x["path"]==f"CapitalSignal/data/history/normalized/funds/{a}.json.gz" and
                x["local"]==f"context/{a}.json.gz" and x["target"]==(a in SCOPE), "context_scope")
        q=(root/x["local"]).read_bytes()
        require(len(q)==x["bytes"] and p.git(q)==x["sha"]==nt[a+".json.gz"]["sha"],"context_exact_older_and_current_pin")
        if x["target"]:
            require((root/(a+".json.gz")).read_bytes()==q, "target_context_equal")
    require(all(v[1]+"-"+PERIODS[a]+".json" not in ft for a,v in SCOPE.items()),"selected_tree_absence")
    require(not output.exists() or not any(output.iterdir()), "output_must_be_empty")
    output.mkdir(parents=True,exist_ok=True)
    totals=Counter();reasons=Counter();receipts=[];rows=[];contexts=0
    for period in sorted(set(PERIODS.values())):
        scope={a:v for a,v in SCOPE.items() if PERIODS[a]==period}
        folder=output/period
        with patch.multiple(h, MAIN=MAIN, LEDGER_BLOB=LEDGER, LEDGER_SHA=LEDGER_SHA,
                            NORMALIZED_TREE=OLD_NORMALIZED,FUND_TREE=SELECTED,PERIOD=period,
                            write_jsonl=portable_jsonl), patch.multiple(p,SCOPE=scope):
            prior=p.prepare(root,shards,folder)
        contexts+=prior["context_filing_denominator"]
        totals.update(prior["totals"]);reasons.update(prior["hold_reasons_nonexclusive"])
        receipts.append({"period":period,"receipt":h.pin((folder/"receipt.json").read_bytes())})
        rows.extend(json.loads(line) for a in sorted(scope)
                    for line in gzip.decompress((folder/a/"source_rows.jsonl.gz").read_bytes()).splitlines())
    require(contexts==16 and totals["source_rows"]==1158 and
            totals["held"]==1158 and totals["candidates"]==0,"held_denominator")
    issuer,reporter=review_pointers(rows)
    require(sorted(map(h.stable,issuer))==sorted(map(h.stable,reporter)), "reciprocal_pointer_equality")
    result={"status":"private_source_only_missing_selected_current_ledger_unreadable",
            "main_revision":MAIN,"current_ledger_expected_git_blob":CURRENT_LEDGER,
            "current_ledger_read_verified":False,"older_ledger_verified":prior["ledger"],
            "older_normalized_tree":OLD_NORMALIZED,"current_normalized_tree":CURRENT_NORMALIZED,
            "current_normalized_context_pins":16,"current_selected_tree":SELECTED,
            "context_pin_manifest":h.pin(b),"scope":SCOPE,
            "period_source_receipts":receipts,
            "totals":dict(totals),"hold_reasons_nonexclusive":dict(reasons),
            "pilot_review_pointers":dict(Counter(h.PILOTS[r["security_id_candidate"]] for r in issuer)),
            "issuer_review":portable_jsonl(output/"issuer_source_only_review.jsonl.gz",issuer),
            "reporter_review":portable_jsonl(output/"reporter_source_only_review.jsonl.gz",reporter),
            "canonical_admitted":0,"approved_market_denominator":None,
            "limitations":["Current exact normalized object pins match older retained context; NOT a complete current amendment census.",
                           "No selected snapshots exist for these exact series/date paths. All source ordinals remain held.",
                           "Review pointers are not reciprocal production serving evidence or admission candidates."]}
    (output/"scope12-receipt.json").write_bytes(h.stable(result)+b"\n")
    return result


if __name__=="__main__":
    a=argparse.ArgumentParser(description=__doc__)
    for k in ("input","shards","output"):a.add_argument("--"+k,type=Path,required=True)
    v=a.parse_args()
    print(json.dumps(prepare(v.input,v.shards,v.output),sort_keys=True))
