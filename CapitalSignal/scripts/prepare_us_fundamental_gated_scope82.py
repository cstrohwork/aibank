"""Private-build input for #84. Apply overlapping comparative vetoes exactly once.

Run without arguments for deterministic JSON. Pass one JSON path to verify a
prepared payload against retained source rows. No production or network I/O.
"""
import os
import sys
from collections import Counter
from pathlib import Path

from prepare_us_fundamental_earnvintage_scope79 import ROOT, PINS, check, encode, read, sha

MAIN = "5b75f0a5ac81f48c775c95bd99edc966558e0ae8"
PARENT = "da11f8e30d4ee7e8cfb55a8f717604d8eb0a906b"
SCREENS = {
    "earnvintage-scope79": "9314e702b84789175caf4eb27c9cd2b6e282abb6",
    "opvintage-scope80": "1a88a0eb9a00f5d87e7c71695caf015c48915f52",
    "epsbasis-scope81": "ad9e09021a998f333fd8e92f838f43c95c59f008",
}


def index(rows, field):
    data = {r[field]: r for r in rows}
    check(len(data) == len(rows), "duplicate " + field)
    return data


def apply(metric, gate, basis):
    key = sha(encode(metric))
    check(key == gate["row_sha256"] and metric["operand_ids"] == gate["operand_ids"]
          and not metric["canonical_eligible"] and not metric["canonical_admitted"]
          and gate["parent_reason"] == metric["missing_reason"], "metric lineage")
    blocked = gate["blocked_operands"]
    check(blocked.keys() <= set(metric["operand_ids"]) and all(blocked.values()), "operands")
    old_null = metric["value"] is None
    action = "parent_held" if old_null else "exclude" if blocked else "no_new_veto"
    check(gate["disposition"] == action and old_null == bool(metric["missing_reason"]), "vintage")
    check((basis is not None) == metric["metric"].startswith("eps_diluted_"), "basis coverage")
    reason = metric["missing_reason"]
    if action == "exclude":
        reason = "+".join(sorted(set(blocked.values())))
    if basis is not None:
        check(basis["row_sha256"] == key and basis["period_type"] == metric["period_type"]
              and basis["metric"] == metric["metric"], "basis lineage")
        if basis["disposition"] == "additional_exclusion":
            check(action == "no_new_veto", "double exclusion")
            action, reason = "additional_exclusion", "changed_diluted_denominator"
        check(basis["disposition"] == action, "basis conflict")
    result = metric if not reason or old_null else dict(
        metric, status="held", missing_reason=reason, value=None)
    if basis is not None:
        check(basis["held_row"] == (result if reason else None), "basis payload")
    check((result["value"] is None) == (result["status"] == "held") == bool(reason),
          "status")
    return result, dict(parent_sha256=key, action=action, blocked_operands=blocked,
                        output_sha256=sha(encode(result)))


def assemble(cik, earnings, operating, basis):
    src = earnings["source"]
    path = f"data/fundamentals/companyfacts/{cik}.json.gz"
    directory = Path(os.environ.get("SCOPE82_CACHE", (ROOT / path).parent))
    cache, digest = read(directory / Path(path).name, PINS[path])
    check(cache["cik"] == cik == src["cik"] and all(
        p["source"] == src and p["cache_sha256"] == digest for p in (earnings, operating, basis)),
        "mixed source")
    extra = index(basis["rows"], "row_sha256")
    rows, ledger, inputs = [], [], {}
    for name, field, screen in (("q3-scope62","income_sha256",operating),
                                ("earnings-scope64","earnings_sha256",earnings)):
        path = f"validation/2026-12-29-us-{name}-{cik}.json"
        panel, pin = read(ROOT / path, PINS[path])
        check(panel["source"] == src and pin == screen[field] and
              len(panel["metrics"]) == 18, "input panel")
        inputs[path] = pin
        gates = index(screen["rows"], "row_sha256")
        for m in panel["metrics"]:
            key = sha(encode(m))
            check(m["cik"] == cik and m["source_accession"] == src["accession"]
                  and m["source_filing_date"] == src["official_filing_date"]
                  and m["currency"] == "USD" and key in gates, "unbound metric")
            result, decision = apply(m, gates.pop(key), extra.pop(key, None))
            rows.append(result)
            ledger.append(decision)
        check(not gates, "orphan gate")
    check(not extra and len({(r["metric"], r["period_start"], r["period_end"], r["period_type"])
                             for r in rows}) == 36, "coverage")
    return dict(cik=cik, source=src, input_sha256=inputs, cache_sha256=digest,
                metrics=rows, decisions=ledger)


def build():
    controls, pins = [], {}
    for name, pin in SCREENS.items():
        path = f"validation/2026-12-30-us-{name}.json"
        payload, pins[path] = read(ROOT / path, pin)
        controls.append(index(payload["issuers"], "cik"))
    check(len(controls[0]) == 6 and all(c.keys() == controls[0].keys() for c in controls),
          "issuer set")
    issuers = [assemble(cik, *(c[cik] for c in controls)) for cik in sorted(controls[0])]
    decisions = [d for p in issuers for d in p["decisions"]]
    counts = Counter(d["action"] for d in decisions)
    check(len(index(decisions, "parent_sha256")) == len(index(decisions, "output_sha256")) == 216
          and counts == dict(parent_held=76, exclude=35, additional_exclusion=2, no_new_veto=103),
          "decision set")
    return dict(version="cs227-gated-82.1.0", main=MAIN, parent=PARENT, controls_sha256=pins,
                issuers=issuers, counts=counts, slots=len(decisions), numeric=counts["no_new_veto"],
                held=len(decisions)-counts["no_new_veto"], canonical_admitted=False,
                independent_review="pending", production_rows=0,
                limits="Replace the #607/#611 review rows by parent hash in isolation. Never append. "
                       "No new veto is not clearance. Preserve all other gates including #639 cash. "
                       "Earlier originals unavailable. No inferred prices, split adjustment or estimates.")


def verify(data):
    check(data == encode(build()), "payload differs from exact controlled review set")


if __name__ == "__main__":
    if len(sys.argv) == 1:
        sys.stdout.buffer.write(encode(build()))
    else:
        check(len(sys.argv) == 2, "expected one payload")
        verify(Path(sys.argv[1]).read_bytes())
