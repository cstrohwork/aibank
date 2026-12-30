"""Materialize #649 actuals for private review or verify an existing pack.

Run with --out NEW_DIRECTORY or --verify DIRECTORY. Supply the exact retained
cache and selector in both modes. Optional seal arguments are all-or-none.
No database creation, transport, market assumptions or release authorization.
"""
import argparse
from collections import Counter
from decimal import Decimal
import json
from pathlib import Path
import sys

import prepare_us_fundamental_rowgate_scope84 as gate
from prepare_us_fundamental_gated_scope82 import ROOT, PINS, check, encode, read, sha

PARENT = "fe10de7c6799397496349dc6f16e2c284d450196"
CACHE_REV = "72abd1e627f81935514eca341b21c466c1e8fd3c"
ROW_GATE = ROOT / "validation/2026-12-30-us-rowgate-scope84.json"
TRUSTED = "1b0cee821ef2fe005d3ddbfff4eda84a6967c2865b5405c5e3465ddf0b02c544"


def displayed(o, source):
    t = o["cache_tuple"]
    check(o["cik"] == source["cik"] and o["period_type"] == "quarterly"
          and not o["canonical_eligible"] and not o["canonical_admitted"]
          and not o["missing_reason"] and t["form"] == source["form"] == "10-Q"
          and t["accn"] == o["source_accession"] == source["accession"]
          and t["filed"] == o["source_filing_date"] == source["official_filing_date"]
          and t["start"] == o["period_start"] and t["end"] == o["period_end"],
          "observation lineage")
    placement = o["placement"]
    fact_id = placement["displayed_fact_id"]
    occurrences = o.get("original_fact_witness", o)["occurrences"]
    hits = [x for x in occurrences if x["fact_id"] == fact_id]
    check(fact_id and len(hits) == 1 and not hits[0].get("hidden")
          and placement["row_serialized_sha256"] and placement["table_serialized_sha256"],
          "display witness")
    x = hits[0]
    number = Decimal(str(x.get("numeric_value", x.get("value"))))
    check(number.is_finite() and number == Decimal(str(t["val"])), "display value")
    return sha(encode(x))


def witnesses(issuer, required):
    found, archives = {}, []
    for path, expected in issuer["input_sha256"].items():
        panel, pin = read(ROOT / path, PINS[path])
        check(pin == expected and panel["source"] == issuer["source"], "input panel")
        archives.append({k:panel[k] for k in ("archive_member_pin", "archive_shard_sha256")})
        for o in panel["observations"]:
            key = o["observation_id"]
            if key in required:
                check(key not in found, "ambiguous observation")
                found[key] = dict(panel=path, observation=o, panel_sha256=pin,
                                  displayed_sha256=displayed(o, issuer["source"]))
    check(found.keys() == required and len(archives) == 2 and archives[0] == archives[1],
          "missing observation or archive mismatch")
    return found, dict(source=issuer["source"], cache_sha256=issuer["cache_sha256"],
                       input_sha256=issuer["input_sha256"], **archives[0])


def partition(batch, raw):
    check(sha(raw) == TRUSTED, "row gate pin")
    decisions = gate.index([r for p in json.loads(raw)["issuers"] for r in p["rows"]],
                           "output_sha256")
    metrics, exclusions, operands, sources = [], [], {}, {}
    for p in batch["issuers"]:
        cik = p["cik"]
        check(cik == p["source"]["cik"] and cik not in sources, "issuer identity")
        required = set()
        for m in p["metrics"]:
            digest = sha(encode(m))
            check(digest in decisions and m["cik"] == cik, "unknown metric")
            record = decisions.pop(digest)
            if gate.authorize_review(m, record):
                check(m["period_type"] == "quarterly" and m["operand_ids"]
                      and not m["canonical_admitted"] and not m["canonical_eligible"],
                      "review eligibility")
                metrics.append(m)
                required.update(m["operand_ids"])
            else:
                check(record["decision"] in ("preserve_null", "nine_month_hold")
                      and (record["decision"] == "preserve_null") == (m["value"] is None)
                      and record["parent_reason"] == m["missing_reason"], "exclusion")
                exclusions.append(record)
        found, sources[cik] = witnesses(p, required)
        check(not operands.keys() & found.keys(), "cross-issuer collision")
        operands.update(found)
    gate.verify_review_set(metrics, raw, TRUSTED)
    check(not decisions and len(exclusions) == 161 and len(operands) == 50
          and len(sources) == 6, "partition")
    return dict(metrics=metrics, exclusions=exclusions, operands=operands, sources=sources)


def build(selector, cache, manifest=None, trusted=None, revision=None):
    raw = ROW_GATE.read_bytes()
    batch, pin = read(ROOT / gate.prior.INPUT, gate.prior.PIN)
    prior, parent_pin = read(ROOT / gate.GATE, gate.PIN)
    replay = gate.prior.build(selector, cache, manifest, trusted, revision)
    check(dict(replay, generation=None, sql_status="not_run") == prior
          and gate.build(selector, cache) == json.loads(raw), "replay mismatch")
    pack = partition(batch, raw)
    files = {k+".json":encode(v) for k,v in pack.items()}
    exclusions = pack["exclusions"]
    receipt = dict(version="cs227-reviewpack-85.1.0", parent=PARENT, cache_revision=CACHE_REV,
                   selector_revision=gate.prior.REV, selector_sha256=gate.prior.SELECTOR,
                   catalog_sha256=gate.prior.CATALOG, batch_sha256=pin, selector_gate_sha256=parent_pin,
                   row_gate_sha256=TRUSTED, generation=replay["generation"], sql_status=replay["sql_status"],
                   counts={k:len(v) for k,v in pack.items()}, denominator=len(exclusions)+len(pack["metrics"]),
                   operand_references=sum(len(m["operand_ids"]) for m in pack["metrics"]),
                   reasons=Counter(x["parent_reason"] or x["decision"] for x in exclusions),
                   excluded=Counter(x["decision"] for x in exclusions),
                   shared_nulls=sum(x["shared_held_operand"] for x in exclusions),
                   native_vetoes=sum("native_value_veto" in x["evidence"].values() for x in exclusions),
                   files={k:dict(sha256=sha(v), bytes=len(v)) for k,v in files.items()},
                   approved=False, admitted=0, independent_review="pending",
                   limits="Quarterly actuals only. Retained witnesses, no new archive verification. "
                          "Optional sealed match covers six issuers only. No transport or release clearance.")
    files["receipt.json"] = encode(receipt)
    return files


def verify(directory, expected):
    """Exact rederived bytes, never trust a digest supplied inside the pack."""
    check(directory.is_dir() and not directory.is_symlink() and
          {p.name for p in directory.iterdir()} == expected.keys(), "pack members")
    for name, data in expected.items():
        path = directory / name
        check(not path.is_symlink() and path.is_file() and path.stat().st_size == len(data)
              and path.read_bytes() == data, "pack drift " + name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path)
    mode.add_argument("--verify", type=Path)
    parser.add_argument("--selector", type=Path, required=True)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--trusted")
    parser.add_argument("--revision")
    args = parser.parse_args()
    data = build(args.selector, args.cache, args.manifest, args.trusted, args.revision)
    if args.out:
        args.out.mkdir(mode=0o700)
        for name, payload in data.items():
            with (args.out / name).open("xb") as handle:
                handle.write(payload)
    verify(args.verify or args.out, data)
    sys.stdout.buffer.write(data["receipt.json"])
