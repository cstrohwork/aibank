#!/usr/bin/env python3
"""#227 cache-only comparison review ledger, not a calculation or admission engine.

Same exact annual concept/context with different values across retained filing
observations is a review witness, not proof of a bad filing or scope change.
Do not publish a flagged comparison until #84 reconciles original filings and
scope. Generator values and coverage are unchanged; every candidate remains
unadmitted. No fetching, database, or serving writes.
"""
import argparse
import collections
import datetime as dt
import gzip
import hashlib
import json
import math
from pathlib import Path

import verify_fundamentals_normalized_batch as verify


def canonical(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"), allow_nan=False)


def identity(x):
    return hashlib.sha256(canonical(x).encode()).hexdigest()


def key(metric, fact, normalized=False):
    start, end = ("start_date", "end_date") if normalized else ("start", "end")
    return (metric, fact["taxonomy"], fact["tag"], fact["unit"],
            fact.get(start), fact.get(end))


def annual_witnesses(raw, as_of):
    """Retain exact FY 10-K context groups having >1 distinct observed value."""
    groups = collections.defaultdict(set)
    for metric, facts in raw["fields"].items():
        for fact in facts:
            if (fact.get("taxonomy") != "us-gaap" or
                    fact.get("form") not in ("10-K", "10-K/A") or
                    fact.get("fp") != "FY" or fact.get("unit") not in ("USD", "USD/shares")):
                continue
            if not fact.get("start") or not fact.get("end") or not fact.get("filed") or not fact.get("accn"):
                continue
            if fact["filed"] > as_of:
                continue
            days = (dt.date.fromisoformat(fact["end"]) - dt.date.fromisoformat(fact["start"])).days + 1
            if not 350 <= days <= 380:
                continue
            value = fact["val"]
            if isinstance(value, bool) or not isinstance(value, (float, int)) or not math.isfinite(value):
                raise ValueError("nonfinite/invalid retained fact value")
            groups[key(metric, fact)].add((fact["filed"], fact["accn"], fact["form"], value))
    return {k: [{"filed": f, "accession": a, "form": form, "value": val}
                for f, a, form, val in sorted(values)]
            for k, values in sorted(groups.items())
            if len({i[-1] for i in values}) > 1}


def review(artifact_path, cache, scripts):
    # Existing verifier checks hashes, exact retained source tuples, evidence
    # arithmetic and status totals; this extra ledger never redefines metrics.
    check = verify.validate(artifact_path, cache, scripts)
    artifact = json.loads(artifact_path.read_bytes())
    witnesses = {}
    flags = []
    issuer_counts = {}
    used = set()
    for cik in sorted(artifact["issuers"]):
        raw_path = cache / "companyfacts" / (cik + ".json.gz")
        raw = json.loads(gzip.decompress(raw_path.read_bytes()))
        if raw["cik"] != cik or artifact["source_pins"][cik]["companyfacts"] != verify.pin(raw_path):
            raise ValueError("wrong issuer/source")
        conflicts = annual_witnesses(raw, artifact["as_of"])
        ids = {}
        for k, values in conflicts.items():
            witness = {"cik": cik, "exact_context": list(k), "observations": values}
            ident = identity(witness)
            witnesses[ident] = witness
            ids[k] = ident
        held = 0
        for row in artifact["rows"]:
            if row["cik"] != cik or row["status"] != "available" or row["calculation"] == "actual":
                continue
            matches = set()
            for eid in row["input_ids"]:
                ev = artifact["evidence"][eid]
                if ev["kind"] != "normalized_observation":
                    continue
                for p in ev["payload"]["inputs"]:
                    k = key(p["metric"], p, normalized=True)
                    if k in ids:
                        # Only exact context AND exact selected source tuple.
                        selected = {"filed": p["filed"], "accession": p["accession"],
                                    "form": p["form"], "value": p["value"]}
                        if selected not in conflicts[k]:
                            # A quarterly/comparative filing can repeat the annual
                            # context; record its selected evidence too, rather than
                            # claiming the selected filing was one of the 10-Ks.
                            selected = dict(selected, not_one_of_retained_fy_observations=True)
                        matches.add((ids[k], eid, canonical(selected)))
            if matches:
                held += 1
                used.update(i[0] for i in matches)
                flags.append({
                    "slot": [cik, row["period_type"], row["period_end"], row["metric"],
                             row["calculation"], row["as_of"], row["formula_version"]],
                    "review_status": "hold_pending_original_filing_vintage_scope_reconciliation",
                    "matches": [{"witness_id": w, "normalized_evidence_id": e,
                                 "selected_input": json.loads(s)} for w,e,s in sorted(matches)]})
        issuer_counts[cik] = {
            "distinct_conflicting_annual_exact_contexts": len(conflicts),
            "comparison_slots_flagged": held,
            "cache_reported_upstream_sha256_unverified": raw.get("source_sha256")}
    keys = [tuple(r["slot"]) for r in flags]
    if len(keys) != len(set(keys)):
        raise ValueError("duplicate review hold")
    return {
        "schema_version": 1,
        "status": "candidate_comparison_review_only_no_admission",
        "artifact": check["artifact"], "as_of": artifact["as_of"],
        "source_revision": artifact["source_revision"],
        "available_calculation_candidates": check["available"],
        "generator_explicit_holds": check["held"],
        "additional_comparison_review_holds_subset_of_available": len(flags),
        "available_not_flagged_by_this_narrow_check": check["available"] - len(flags),
        "issuer_counts": issuer_counts,
        "review_holds": flags,
        "referenced_witnesses": {i: witnesses[i] for i in sorted(used)},
        "limitations": [
            "Only retained US-GAAP USD and USD/shares FY 10-K/10-K/A duration contexts 350–380 days; exact metric/taxonomy/tag/unit/start/end.",
            "Different retained values do not establish error, vintage validity, restatement reason, source rights or business comparability.",
            "Not-flagged comparisons and actuals remain computational candidates pending original-source, scope, rights and admission checks. No canonical status change."
        ]
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("artifact", type=Path, nargs="+")
    ap.add_argument("--cache", required=True, type=Path)
    ap.add_argument("--scripts", required=True, type=Path)
    args = ap.parse_args()
    print(canonical([review(p, args.cache, args.scripts) for p in args.artifact]))
