"""Bind #646 metrics to #420 quarterly history and optionally an existing sealed snapshot.

No SQL creation, new selector, publication or admission. Nine-month rows are
raw evidence only. Quarterly matches also require independent source review.
"""
import argparse
import sys
from collections import Counter
from pathlib import Path
from types import ModuleType

import prepare_us_fundamental_posthold_scope68 as post
from prepare_us_fundamental_selector_scope67 import CATALOG, CUTOFF, FILED, fact, sealed
from prepare_us_fundamental_gated_scope82 import ROOT, PINS, check, encode, read, sha

PARENT = "a92c605d05d01a4d9de2319b1dd2925547250846"
MAIN = "8405c6cf26a62ae59c77ac30d4c74233f5a575a8"
REV = "02ce9275421d54382c22f581f611c98396fd75fc"
SELECTOR = "c0ddc15fd7e43bdcc7c4759a4d5d3a19cf6cd3e3225b9ed1faeb4d1ac0b00040"
INPUT = "validation/2026-12-30-us-gated-scope82.json"
PIN = "ec770ebc5e678fc52c3446b66b652a38774a06c9"


def load(path):
    raw = path.read_bytes()
    check(sha(raw) == SELECTOR and sha(Path(post.base.catalog.__file__).read_bytes()) == CATALOG,
          "selector or catalog")
    native = ModuleType("scope83_pinned_selector")
    native.__file__ = str(path)
    exec(compile(raw, str(path), "exec"), native.__dict__)
    check(set(native.FORMATS) == {"annual", "quarterly"}, "frequency change")
    return native


def identities(rows):
    result = Counter()
    for row in rows:
        obj = dict(row)
        value = obj.pop("value")
        check(type(value) in (int, float) and abs(value) < float("inf") and float(value) == value,
              "unsafe REAL")
        result[(sha(encode(obj)), value)] += 1
    check(all(n == 1 for n in result.values()), "duplicate fact")
    return result


def compare(db, cache, digest, expected):
    args = (cache["cik"],)
    sql = "SELECT name,companyfacts_url,retrieved_at,source_sha256 FROM issuer WHERE cik=?"
    check([tuple(v) for v in db.execute(sql, args)] == [(cache["entity_name"], cache["source_url"],
          cache["retrieved_at"], cache["source_sha256"])], "issuer mismatch")
    sql = "SELECT sha256 FROM source_file WHERE kind='companyfacts' AND cik=?"
    check([tuple(v) for v in db.execute(sql, args)] == [(digest,)], "source pin")
    check(identities(db.execute("SELECT * FROM fact WHERE cik=?", args)) == expected, "fact drift")


def resolve(native, source, point, asof):
    ambiguous = set()
    actual = native.history(source, point["cik"], point["metric"], "quarterly",
                            asof, 1, point["end_date"], ambiguous)
    if ambiguous:
        return "ambiguous_or_held"
    if not actual:
        return "not_selected"
    return "matched" if actual == [point] else "different_source_or_value"


def classify(m, d, points):
    check(sha(encode(m)) == d["output_sha256"] and not m["canonical_admitted"]
          and not m["canonical_eligible"], "row identity")
    if m["value"] is None:
        check(m["missing_reason"] and d["action"] != "no_new_veto", "missing hold")
        return "preserve_null"
    check(not d["blocked_operands"] and d["action"] == "no_new_veto"
          and not m["missing_reason"] and m["operand_ids"], "veto leak")
    legs = [points[k] for k in m["operand_ids"]]
    check(all(x["period_type"] == m["period_type"] for x in legs), "period mismatch")
    if m["period_type"] == "ytd":
        return "nine_month_raw_only"
    check(m["period_type"] == "quarterly", "frequency")
    return ("quarterly_match" if all(x["selection"] == {FILED:"matched", CUTOFF:"matched"}
                                     for x in legs) else "quarterly_hold")


def panel(native, db, cache_dir, issuer):
    cik = issuer["cik"]
    path = f"data/fundamentals/companyfacts/{cik}.json.gz"
    cache, digest = read(cache_dir / Path(path).name, PINS[path])
    check(cache["cik"] == cik and digest == issuer["cache_sha256"], "cache")
    source = post.Rows(cache)
    active = identities(p for group in source.rows.values() for p in group)
    if db is not None:
        compare(db, cache, digest, active)
    observations = {}
    for name, expected in issuer["input_sha256"].items():
        data, pin = read(ROOT / name, PINS[name])
        check(pin == expected and data["source"] == issuer["source"], "panel")
        for o in data["observations"]:
            oid = o["observation_id"]
            check(oid not in observations and o["cik"] == cik, "observation")
            observations[oid] = o
    keys = {k for m in issuer["metrics"] if m["value"] is not None for k in m["operand_ids"]}
    points = {}
    for key in sorted(keys):
        o = observations[key]
        point = fact(cache, o["role"], o["cache_tuple"])
        check(not o["missing_reason"] and point in source.rows[point["metric"]]
              and point["filed"] == FILED and point["accession"] == issuer["source"]["accession"]
              and point["start_date"] == o["period_start"] and point["end_date"] == o["period_end"],
              "unbound operand")
        selection = {}
        if o["period_type"] == "quarterly":
            for day in (FILED, CUTOFF):
                state = resolve(native, source, point, day)
                if db is not None:
                    check(resolve(native, db, point, day) == state, "SQL selector mismatch")
                selection[day] = state
        points[key] = dict(period_type=o["period_type"], fact_sha256=sha(encode(point)),
                           role=o["role"], selection=selection)
    decisions = []
    for m,d in zip(issuer["metrics"],issuer["decisions"],strict=True):
        decisions.append(dict(output_sha256=d["output_sha256"], operand_ids=m["operand_ids"],
                              status=classify(m,d,points)))
    return dict(cik=cik, source=issuer["source"], cache_sha256=digest,
                active_facts=len(active), numeric_operands=points, decisions=decisions)


def build(selector, cache_dir, manifest=None, trusted=None, revision=None):
    check((manifest is trusted is revision is None) or (manifest and trusted and revision),
          "incomplete seal")
    native = load(selector)
    batch, pin = read(ROOT / INPUT, PIN)
    with sealed(native, manifest, trusted) as (db, generation):
        if db is not None:
            check(generation["source_revision"] == revision, "generation mismatch")
        issuers = [panel(native, db, cache_dir, p) for p in batch["issuers"]]
    rows = [r for p in issuers for r in p["decisions"]]
    counts = Counter(r["status"] for r in rows)
    check(len({r["output_sha256"] for r in rows}) == len(rows) == 216 and
          counts["preserve_null"] == 113, "coverage")
    return dict(version="cs227-gateselect-83.1.0", parent=PARENT, main=MAIN, input_sha256=pin,
                selector_revision=REV, selector_sha256=SELECTOR, catalogue_sha256=CATALOG,
                counts=counts, issuers=issuers, generation=generation, canonical_admitted=False,
                sql_status="sealed_scope_match" if generation else "not_run",
                limits="Filing day and Dec23 cutoff only. Match means quarterly history selected every "
                       "exact operand. No nine-month selection, display, archive or release clearance.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--selector", required=True, type=Path)
    parser.add_argument("--cache", dest="cache_dir", required=True, type=Path)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--trusted")
    parser.add_argument("--revision")
    sys.stdout.buffer.write(encode(build(**vars(parser.parse_args()))))
