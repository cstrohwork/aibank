#!/usr/bin/env python3
"""Private October fund scope 03: current selected-view witnesses, not admission.

Runs the pinned existing per-filing materializer, with a disjoint fixed cohort.
All fund positions are conserved even when outside the US investment-country
scope; the US sprint subset is reported separately, never a market denominator.
"""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path

import prepare_ownership_october_fund_scoped_handoffs as predecessor

MAIN = "e75ccae96985532092d62ce72e8b848a493cb62b"
PREDECESSOR_BLOB = "649798cb7f473dd3d3b8a7fb6354ed2c620bd02a"
SCOPE = {
    "0001410368-26-136737": ("0000351601", "S000001585", 274),
    "0001410368-26-136735": ("0000351601", "S000015554", 1031),
    "0001410368-26-136730": ("0000351601", "S000001579", 148),
    "0001410368-26-136712": ("0000351601", "S000029198", 134),
    "0001099263-26-012368": ("0000313212", "S000001497", 142),
}
SELECTED_PINS = {
    "S000001585": "ec0fc610e24feae95c33d8509947f6c5730bafd5",
    "S000015554": "5c9291a78a465ae6b9e7ab285c45c588ad37edca",
    "S000001579": "dcb3c8c2575cec3eca269fded3e1e243497f8ad8",
    "S000029198": "9d01eecc8c69e3a6aedc073cda63d33eeeacfece",
    "S000001497": "f473210b2218bd391e11cff70da0641532741812",
}
h = predecessor.h
require = predecessor.require


def verify_scope(root):
    require(not (set(SCOPE) & (set(predecessor.SCOPE) | set(h.SCOPE))), "scope_overlap")
    require(len(SCOPE) == len(SELECTED_PINS) == 5 and
            sum(v[2] for v in SCOPE.values()) == 1729 and
            {v[1] for v in SCOPE.values()} == set(SELECTED_PINS), "scope_denominator")
    source = Path(predecessor.__file__).read_bytes()
    require(h.pin(source)["git_blob"] == PREDECESSOR_BLOB, "predecessor_pin")
    tree = h.checked_tree(root/"funds-tree.json", h.FUND_TREE)
    for sid, expected in sorted(SELECTED_PINS.items()):
        name = sid+"-"+h.PERIOD+".json"
        require(name in tree and tree[name]["sha"] == expected, "selected_tree_scope")
        h.exact_blob(root/name, tree[name])


def prepare(root, shards, output):
    verify_scope(root)
    old_scope, old_main = predecessor.SCOPE, h.MAIN
    try:
        predecessor.SCOPE, h.MAIN = SCOPE, MAIN
        receipt = predecessor.prepare(root, shards, output)
    finally:
        predecessor.SCOPE, h.MAIN = old_scope, old_main
    require(receipt["main_revision"] == MAIN and receipt["totals"]["source_rows"] == 1729
            and receipt["canonical_admitted"] == 0 and receipt["scope_filing_denominator"] == 5,
            "receipt_scope")
    by_country = Counter()
    by_filing = {}
    for a in sorted(SCOPE):
        with gzip.open(output/a/"source_rows.jsonl.gz", "rt") as f:
            rows = [json.loads(line) for line in f]
        counts = Counter((r.get("source_reported_investment_country") or "missing",
                          r["candidate_status"]) for r in rows)
        by_country.update(counts)
        by_filing[a] = [
            {"reported_investment_country": c, "status": s, "rows": n}
            for (c,s),n in sorted(counts.items())
        ]
        require(sum(counts.values()) == SCOPE[a][2], "country_ordinal_conservation")
    require(sum(by_country.values()) == 1729 and
            by_country[("US","source_witnessed_admission_candidate")] ==
            receipt["totals"]["us_reported_investment_country_candidates"], "country_candidate_conservation")
    scope_receipt = {"scope_version":"03", "main_revision":MAIN, "predecessor_blob":PREDECESSOR_BLOB,
                     "selected_snapshot_pins":SELECTED_PINS, "stage_receipt":h.pin((output/"receipt.json").read_bytes()),
                     "source_ordinal_denominator":1729, "canonical_admitted":0,
                     "country_basis":"source reported investment country; not security domicile or market coverage",
                     "country_status_counts":[{"reported_investment_country":c,"status":s,"rows":n}
                                              for (c,s),n in sorted(by_country.items())],
                     "filing_country_status_counts":by_filing}
    (output/"scope_receipt.json").write_bytes(h.stable(scope_receipt)+b"\n")
    return receipt


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("input","shards","output"):
        p.add_argument("--"+k, type=Path, required=True)
    a = p.parse_args()
    r = prepare(a.input,a.shards,a.output)
    print(json.dumps(r["totals"],sort_keys=True))


if __name__ == "__main__":
    main()
