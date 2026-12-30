"""#227 read-only bridge parity handoff. No ingest, SQL creation or activation.

Default output is an expected inventory. To check an existing #84 snapshot,
supply the sealed manifest, its independently trusted SHA256 and source revision.
"""
import argparse
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

import prepare_us_fundamental_ttmincome_scope71 as t
from prepare_us_fundamental_q3bridge_scope70 import (
    CACHE, CUTOFF, FILED, VALIDATION, fact, fingerprint, history, post, require, sha,
)

PARENT = "affeb493cf988412e364f2e37249b0bd32478480"
PINS = {
    "2026-12-29-us-duration-scope69.json": t.q.BASE,
    "2026-12-30-us-q3bridge-scope70.json": "a6f995a705f085107d5d82edccd0adbab41241fee72d4dccc23cab85129eada0",
    "2026-12-30-us-ttmincome-scope71.json": "b485da7d5c233313e0322b2aa790176bfcfcfcd0151706ed69da99666313f8fa",
}
CASH_LEGS = ("nine_month", "h1", "control_nine_month", "control_h1")


def pinned(name):
    raw = (VALIDATION / name).read_bytes()
    require(sha(raw) == PINS[name], name)
    data = json.loads(raw)["issuers"]
    index = {i["cik"]: i for i in data}
    require(len(index) == len(data) == 6, "CIK denominator")
    return index


def identity(point):
    # SQL REAL can return 100.0 for JSON 100. Compare numeric values exactly,
    # without coercing source integers to floats or rounding per-share data.
    value = point["value"]
    require(type(value) in (int, float) and math.isfinite(value) and float(value) == value,
            "unsafe REAL conversion")
    return tuple(sorted(point.items()))


def active(cache):
    rows = [fact(cache, role, item) for role, items in cache["fields"].items() for item in items]
    index = {identity(r): r for r in rows}
    require(len(index) == len(rows), "duplicate source fact")
    return index


def compare_rows(index, rows):
    # Include competitors, unselected prior vintages, frames and source URLs.
    # A matching subset cannot prove that a null or a hold survived ingestion.
    require(Counter(identity(dict(r)) for r in rows) == Counter(index.keys()), "active fact drift")


def compare_sql(db, cache, digest, index):
    cik = cache["cik"]
    issuer = db.execute("SELECT name,companyfacts_url,retrieved_at,source_sha256 FROM issuer WHERE cik=?",
                        (cik,)).fetchall()
    require([tuple(r) for r in issuer] == [(cache["entity_name"], cache["source_url"],
            cache["retrieved_at"], cache["source_sha256"])], "issuer lineage")
    sources = db.execute("SELECT sha256 FROM source_file WHERE cik=? AND kind='companyfacts'", (cik,))
    require([tuple(r) for r in sources] == [(digest,)], "cache digest")
    compare_rows(index, db.execute("SELECT * FROM fact WHERE cik=?", (cik,)))


def view(native, source, cik, asof, end):
    v = native.normalized_statements(source, cik, "quarterly", asof, end)
    return v, native.metrics(source, cik, "quarterly", asof, end, normalized_view=v)


def controls(native, cache, db):
    cik = cache["cik"]
    source = post.Rows(cache)
    checks = []
    for asof in (FILED, CUTOFF):
        for year in (2025, 2026):
            end = t.boundary(cik, year)
            expected = view(native, source, cik, asof, end)
            if db is not None:
                require(view(native, db, cik, asof, end) == expected,
                        f"SQL normalized/metrics drift {cik} {asof} {end}")
            checks.append([asof, end, fingerprint(expected)])
    return checks


def dependencies(panels, index):
    """Resolve exact controls and originals. Group review work by accession, not row."""
    slots, facts, filings = [], {}, defaultdict(set)
    for panel in panels:
        obs = {o["observation_id"]: o for o in panel["observations"]}
        require(len(obs) == len(panel["observations"]), "duplicate observation")
        for m in panel["metrics"]:
            numeric = m["value"] is not None
            require(not m["canonical_admitted"] and not m["canonical_eligible"] and
                    numeric != bool(m["missing_reason"]), "metric disposition")
            refs = set()
            for oid in m["operand_ids"]:
                o = obs[oid]
                require(o["cik"] == panel["cik"] == m["cik"] and
                        (not numeric or o["value"] is not None), "operand hold")
                legs = o["legs"] if "legs" in o else {k: o.get(k) for k in CASH_LEGS}
                for point in filter(None, legs.values()):
                    key = identity(point)
                    require(key in index and point["cik"] == o["cik"] and point["metric"] == o["role"]
                            and point["unit"] == "USD" and point["filed"] <= FILED, "unresolved fact")
                    token = fingerprint(index[key])
                    facts[token] = point
                    refs.add(token)
            if numeric:
                require(refs and any(facts[k]["accession"] == m["source_accession"] for k in refs),
                        "missing source")
                for token in refs:
                    p = facts[token]
                    filings[p["accession"], p["filed"], p["form"]].add(len(slots))
            slots.append([m["period_type"], m["metric"], m["period_end"], m["missing_reason"], sorted(refs)])
    require(len({tuple(s[:3]) for s in slots}) == len(slots) == 45, "slot key")
    work = [dict(accession=a, filed=d, form=f, numeric_slots=sorted(ids),
                 basis="retained_original" if d == FILED else "normalized_only")
            for (a, d, f), ids in sorted(filings.items())]
    return slots, work, facts


def build(selector, shards, cache_dir=CACHE, manifest=None, trusted=None, revision=None):
    require((manifest is None and trusted is None and revision is None) or
            (manifest is not None and trusted and revision), "supply all seal pins")
    native = t.q.producer(selector)
    baseline, cash, income = map(pinned, PINS)
    require(baseline.keys() == cash.keys() == income.keys(), "CIK scope")
    batches = history.replay(cache_dir, shards)
    results, counts = [], Counter()
    with history.sealed(native, manifest, trusted) as (db, generation):
        if db is not None:
            require(generation["source_revision"] == revision, "untrusted source revision")
        for cik, record in baseline.items():
            cache, digest = native.read(cache_dir / (cik + ".json.gz"))
            require(cache["cik"] == cik and digest == record["cache_sha256"], "cache pin")
            index = active(cache)
            if db is not None:
                compare_sql(db, cache, digest, index)
            obs, conflicts, _, _ = history.evidence(cache, batches[cik], db)
            require(conflicts == record["conflicts"], "original conflict")
            panels = [t.q.panel(native, cache, obs, record), t.panel(native, cache, obs, record)]
            require(panels == [cash[cik], income[cik]], "bridge replay")
            slots, work, facts = dependencies(panels, index)
            checks = controls(native, cache, db)
            numeric = sum(s[3] is None for s in slots)
            counts.update(active_facts=len(index), distinct_bridge_facts=len(facts),
                          views=len(checks), numeric=numeric, held=len(slots)-numeric,
                          earlier_filings=sum(w["basis"] == "normalized_only" for w in work))
            results.append(dict(cik=cik, ticker=record["ticker"], cache_sha256=digest,
                                source_sha256=cache["source_sha256"], active_count=len(index),
                                active_sha256=fingerprint(sorted(map(fingerprint, index.values()))),
                                native_controls=checks, slots=slots, numeric_filing_dependencies=work))
    require(counts["active_facts"] == 18729 and counts["numeric"] == 141 and counts["held"] == 129
            and counts["views"] == 24, "denominator")
    return dict(version="cs227-bridgeparity-72.1.0", parent=PARENT, receipts=PINS,
                selector_commit=t.q.REV, selector_sha256=t.q.PIN, archive_sha256=t.income.SHARD,
                generation=generation, sql_status="matched_bounded_slice" if generation else "not_run",
                counts=counts, issuers=results, canonical_admitted=0, independent_review="pending",
                slot_fields=["period_type", "metric", "period_end", "missing_reason", "fact_sha256"],
                notes="Zero-based slot positions per issuer. Fact hashes use scope67 fact() and fingerprint(). "
                      "Held rows list available legs only. Numeric filing counts overlap. Earlier controls "
                      "need originals. No historical as-of, decoded transport, host or acceptance proof.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--selector", type=Path, required=True)
    p.add_argument("--shards", type=Path, required=True)
    p.add_argument("--cache", type=Path, default=CACHE)
    p.add_argument("--manifest", type=Path)
    p.add_argument("--manifest-sha256")
    p.add_argument("--source-revision")
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    receipt = build(a.selector, a.shards, a.cache, a.manifest, a.manifest_sha256, a.source_revision)
    with a.output.open("x") as out:
        json.dump(receipt, out, allow_nan=False, sort_keys=True, separators=(",", ":"))
        out.write("\n")
    print(sha(a.output.read_bytes()), receipt["counts"], receipt["sql_status"])
