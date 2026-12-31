"""Scope111. Private cache-only NKE reconciliation against #84, stacked on #701.

python3 CapitalSignal/scripts/us_nke_normalized_scope111.py INPUT_DIR NEW_OUTPUT
Use view.json from read_projection and inc.gz from its generation source_revision.
old.gz, new.gz, market.json and bridge.json are #701 inputs and exact output.
db.py = scripts/security_fundamentals_db.py and ingest_sp1500_fundamentals.py
are from MAIN. No database, acquisition, server, workflow or publication.
"""
import collections
import datetime
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys
import time
import types
from unittest.mock import patch

MAIN = "40dddb85c9d238368c3d58fb9a23d3e903df7f36"
PRIOR = "bd10b4d7f3c49802578bc91b79818fafb7e97119"
BRIDGE = "f6584d7762abb04c847d6cffb2cca37ced838023"
CIK = "0000320187"
ASOF = "2026-12-30"
PINS = {
    "view.json": "6ca66c28e517b84acd2870c79a9a243118591ecdfd99101d308ab519c897d8c4",
    "inc.gz": "b6cb7ce8d9070902feb97134b3415789b1993e4f9f520c6009fef2a1c3a4a8f5",
    "old.gz": "10bd164fa6affd07b771dab9917f6652125d05916442f10b7f76bad586d0f155",
    "new.gz": "9d55c946ce24aad53e4218adc6f9106f234d5f5209055833b91a9eea88e17876",
    "market.json": "d6158e0d23c55d8b1a419439085f667cd3c0436cc18ec2f04a17220e57f50854",
    "bridge.json": "eb7b695a254522378a09aac1f545ddbe8c11632b4e0434821a319fae89696197",
    "db.py": "e1c9be80a0562f1683fdc5345f03a0e97c8364effd3b42b3415b9595e525ef76",
    "ingest_sp1500_fundamentals.py": "f299ba4f15eb669c234f3d49491b7ebca2172b988c355edd5d32e118e1717979",
}
COLUMNS = ("cik metric taxonomy tag unit start_date end_date filed accession form "
           "fiscal_year fiscal_period frame value source_url").split()


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def encode(obj):
    return (json.dumps(obj, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n").encode()


def checked(root):
    inputs = {}
    for name, expected in PINS.items():
        raw = (root / name).read_bytes()
        require(digest(raw) == expected, "digest " + name)
        if name.endswith(".gz"):
            raw = gzip.decompress(raw)
        inputs[name] = raw if name.endswith(".py") else json.loads(raw)
    return inputs


def pinned_module(inputs, name):
    # Execute only verified bytes. Never resolve Python code from the input directory.
    module = types.ModuleType(name)
    module.__file__ = str(Path(__file__).resolve().with_name(name + ".py"))
    exec(compile(inputs[name + ".py"], module.__file__, "exec"), vars(module))
    return module


class Facts:
    """Read-only adapter for the pinned selector's exact fact reads. No SQL engine."""
    prefix = "SELECT * FROM fact WHERE cik=? AND metric=? AND unit=? AND filed<=? AND end_date<=?"
    order = " ORDER BY end_date DESC,filed DESC,accession DESC"
    parent = " AND taxonomy='us-gaap' AND tag='NetIncomeLoss'"
    cash = ("SELECT * FROM fact WHERE cik=? AND metric=? AND unit=? AND filed<=? "
            "AND end_date BETWEEN ? AND ? AND start_date<>? AND form IN (?, ?, ?, ?) "
            "ORDER BY filed DESC, accession DESC")
    split = ("SELECT * FROM fact WHERE cik=? AND metric IN (?,?,?) AND unit=? "
             "AND filed<=? AND end_date BETWEEN ? AND ? AND start_date<>? AND form IN (?,?,?,?)")

    def __init__(self, data):
        require(data["cik"] == CIK, "issuer")
        self.rows = collections.defaultdict(list)
        self.lookup = {}
        self.raw = {}
        self.by_id = {}
        keys = set()
        for metric, obs in data["fields"].items():
            for i, x in enumerate(obs, 1):
                ref = f"{metric}/{i}"
                row = (CIK, metric, x["taxonomy"], x["tag"], x["unit"], x.get("start") or "",
                       x["end"], x["filed"], x["accn"], x["form"], x.get("fy"), x.get("fp"),
                       x.get("frame") or "", x["val"], data["source_url"])
                pk = row[:10] + row[12:14]
                require(pk not in keys and math.isfinite(x["val"]) and x["end"] <= x["filed"] <= ASOF,
                        "duplicate or invalid " + ref)
                keys.add(pk)
                self.lookup[row] = ref
                self.raw[ref] = x
                self.by_id[ref] = dict(zip(COLUMNS, row, strict=True))
                self.rows[metric].append(self.by_id[ref])

    def ref(self, p):
        return self.lookup[tuple(p[k] for k in COLUMNS)]

    def execute(self, sql, args):
        require(args[0] == CIK, "issuer mismatch")
        metric = args[1]
        if sql in (self.cash, self.split):
            n = 4 if sql == self.split else 2
            unit, cutoff, lo, hi, excluded, *forms = args[n:]
            rows = [p for name in args[1:n] for p in self.rows.get(name, ())
                    if p["unit"] == unit and p["filed"] <= cutoff and lo <= p["end_date"] <= hi
                    and p["start_date"] != excluded and p["form"] in forms]
            if sql == self.split:
                return rows
            return sorted(rows, key=lambda p: (p["filed"], p["accession"]), reverse=True)
        net = metric == "net_income"
        exact = len(args) == 6
        require(len(args) in (5, 6) and sql == self.prefix + (" AND end_date=?" if exact else "")
                + (self.parent if net else "") + self.order, "unsupported read")
        _, _, unit, cutoff, end, *target = args
        rows = [p for p in self.rows.get(metric, ())
                if p["unit"] == unit and p["filed"] <= cutoff and p["end_date"] <= end
                and (not exact or p["end_date"] == target[0])
                and (not net or (p["taxonomy"], p["tag"]) == ("us-gaap", "NetIncomeLoss"))]
        return sorted(rows, key=lambda p: (p["end_date"], p["filed"], p["accession"]), reverse=True)


def delta(a, b):
    shared = a.lookup.keys() & b.lookup.keys()
    # Pair displaced frames on all 14 other columns. Account for them once.
    def unframed(index, other):
        diff = index.keys() - other.keys()
        result = {row[:12] + row[13:]: index[row] for row in diff}
        require(len(diff) == len(result), "nonunique frame match")
        return result

    removed = unframed(a.lookup, b.lookup)
    added = unframed(b.lookup, a.lookup)
    require(removed.keys() <= added.keys(), "withdrawn or corrected fact")
    replacements = {ref: added[k] for k, ref in removed.items()}
    return {"identical": len(shared), "frame_replacements": replacements,
            "new_observations": sorted(added[k] for k in added.keys() - removed.keys()),
            "prior_only": sorted(a.lookup[k] for k in a.lookup.keys() - shared),
            "next_only": sorted(b.lookup[k] for k in b.lookup.keys() - shared)}


def normalized(db, facts, freq, cutoff):
    # No NKE filed_statement object at MAIN or in the incumbent. Reproduce
    # the reported-duration anchor branch, including ambiguous anchor ends.
    require(CIK not in db.FILED_BALANCE_PILOTS, "filed fallback requires review")
    ends = set()
    for metric in ("revenue", "net_income", "operating_income", "operating_cash_flow"):
        ambiguous = set()
        last = db.history(facts, CIK, metric, freq, cutoff, 1, ambiguous=ambiguous)
        ends.update(ambiguous)
        ends.update(p["end_date"] for p in last)
    result = db.normalized_statements(facts, CIK, freq, cutoff, max(ends))
    result["period_selection_basis"] = "reported_duration_fact_period"
    return result


def flattened(view):
    rows = {(table, r["metric"]): r for table, group in view["statements"].items() for r in group}
    require(len(rows) == view["coverage"]["catalog_metrics"] == 40, "catalog")
    return rows


def compare(db, bundles, incumbent, freq):
    before, prior, after = bundles
    prev = normalized(db, before, freq, incumbent["as_of"])
    require(prev == incumbent["views"][freq]["normalized"] and not incumbent["views"][freq]["filed"],
            "incumbent divergence " + freq)
    expanded = normalized(db, prior, freq, incumbent["as_of"])
    latest = normalized(db, after, freq, ASOF)
    views = [prev, expanded, latest]
    tables = [flattened(view) for view in views]
    require(tables[0].keys() == tables[1].keys() == tables[2].keys(), "catalog drift")
    cells = []
    for table, metric in sorted(tables[0]):
        versions = []
        for facts, rows in zip(bundles, tables):
            ob = rows[table, metric]["observation"]
            versions.append({"input_ids": [facts.ref(p) for p in ob["inputs"]] if ob else [],
                             "review_value": ob["value"] if ob else None})
        reason = None
        if versions[-1]["review_value"] is None:
            ambiguous = set()
            db.history(after, CIK, metric, "instant" if metric in db.INSTANT else freq, ASOF,
                       period_end=latest["period_end"], ambiguous=ambiguous)
            reason = "ambiguous_context" if ambiguous else "no_eligible_period_observation"
        cells.append({"statement": table, "metric": metric, "inc": versions[0],
                      "old": versions[1], "new": versions[2], "reason": reason,
                      "value": None, "exportable": False})
    return {"snapshots": dict(zip(("inc", "old", "new"), views)), "cells": cells}


def bind_window(db, facts, key, choice):
    metric, start, end = key.split("/")
    ids = choice["candidates"] + choice["rejected"]
    observed = {facts.ref(p) for p in facts.rows[metric]
                if (p["start_date"], p["end_date"]) == (start, end)}
    require(len(ids) == len(observed) and set(ids) == observed, "window candidates")
    selected = choice["selected"]
    if not selected:
        return {"reason": choice["point"]["reason"], "matched": []}
    require(selected in choice["candidates"] and
            facts.raw[selected]["val"] == choice["point"]["value"], "selection")
    days = (datetime.date.fromisoformat(end) - datetime.date.fromisoformat(start)).days
    if 170 <= days <= 190:
        # H1 is a cumulative bridge operand only. Never report as a discrete quarter.
        require((start[5:], end[5:]) == ("06-01", "11-30"), "half-year boundary")
        require(not choice["rejected"] and len({facts.raw[i]["val"] for i in ids}) == 1,
                "half-year conflict")
        return {"reason": None, "matched": [selected], "basis": "cumulative_only"}
    freq = "annual" if days > 300 else "quarterly"
    ambiguous = set()
    points = db.history(facts, CIK, metric, freq, ASOF, 2, end, ambiguous)
    if end in ambiguous:
        return {"reason": "ambiguous_context", "matched": [], "conflict_ids": sorted(
            i for i in ids if facts.raw[i]["filed"] == facts.raw[selected]["filed"])}
    if freq == "quarterly" and metric in db.ADDITIVE_CASH_FLOW:
        cash = db.quarter_cash_flow(facts, CIK, metric, end, ASOF)
        points = cash["inputs"] if cash else []
    matched = [facts.ref(p) for p in points]
    return {"reason": None if matched == [selected] else "selector_difference",
            "matched": matched, "basis": freq}


def bind_metrics(db, facts, bridge, statements):
    choices = bridge["choices"]
    require(len(choices) == 93 and len(bridge["evidence"]) == 147, "window denominator")
    require({i for c in choices.values() for i in c["candidates"] + c["rejected"]}
            == set(bridge["evidence"]), "evidence coverage")
    for ref, obs in bridge["evidence"].items():
        require(facts.raw[ref] == obs, "evidence " + ref)
    windows = {k: bind_window(db, facts, k, v) for k, v in choices.items()}
    rows = []
    counts = collections.Counter()
    for m in bridge["metrics"]:
        freq, name = m["period_type"], m["metric"]
        ids = [choices[k]["selected"] for k in m["decision_refs"] if choices[k]["selected"]]
        require(ids == m["input_ids"] and not m["exportable"] and m["value"] is None,
                "metric inputs")
        blocked = {k: windows[k]["reason"] for k in m["decision_refs"] if windows[k]["reason"]}
        reason = m["reason"] or next(iter(blocked.values()), None)
        require(m["status"] == ("held" if m["reason"] else "source_review"), "source status")
        if not reason and freq != "ttm" and m["calculation"] == "actual" and name in bridge["tags"]:
            cell, = [c for c in statements[freq]["cells"] if c["metric"] == name]
            if (cell["new"]["input_ids"] != ids or cell["new"]["review_value"] != m["review_value"]
                    or statements[freq]["snapshots"]["new"]["period_end"] != m["period_end"]):
                reason = "statement_mismatch"
        status = "held" if reason else "source_review"
        rows.append({**m, "source_status": m["status"], "blocked_windows": blocked,
                     "status": status, "reason": reason,
                     "review_value": None if reason else m["review_value"]})
        counts[freq + "_" + status] += 1
    require(len(rows) == len({tuple(m["key"]) for m in rows}) == 128, "metric denominator")
    return {"windows": windows, "counts": dict(counts), "metrics": rows,
            "market": bridge["market"], "forward": bridge["forward"],
            "admission": "pending_independent_sql_and_release_review"}


def run(inputs, db):
    incumbent = inputs["view.json"]
    bridge = inputs["bridge.json"]
    caches = [inputs[s + ".gz"] for s in ("inc", "old", "new")]
    require(caches[0]["source_sha256"] == caches[1]["source_sha256"], "different source")
    bundles = [Facts(d) for d in caches]
    before, prior, after = bundles
    net = delta(before, after)
    # Archive candidates and successor rows stay side by side, never SQL instructions.
    changes = {"columns": COLUMNS,
               "prior": {k: before.by_id[k] for k in net["prior_only"]},
               "next": {k: after.by_id[k] for k in net["next_only"]}}
    statements = {freq: compare(db, bundles, incumbent, freq) for freq in ("annual", "quarterly")}
    return {"version": "cs227.nke.111.1", "cik": CIK, "as_of": ASOF, "pins": PINS,
            "main": MAIN, "prior": PRIOR, "bridge": BRIDGE, "generation": incumbent["generation"],
            "source_metadata": [{k: v for k, v in d.items() if k != "fields"} for d in caches],
            "fact_counts": [len(x.lookup) for x in bundles],
            "catalog_delta": delta(before, prior), "filing_delta": delta(prior, after),
            "net_delta": net, "fact_changes": changes, "normalized": statements,
            "snapshot_order": ["inc", "old", "new"],
            "ordinal_basis": "one-based per field within the named snapshot, bridge uses new",
            "normalization_scope": "duration anchors then explicit end, no filed NKE cache",
            "review_only": True,
            "binding": bind_metrics(db, after, bridge, statements),
            "approved": False, "admitted": False, "exportable": False}


def build(root):
    inputs = checked(root)
    ingest = pinned_module(inputs, "ingest_sp1500_fundamentals")
    with patch.dict(sys.modules, {ingest.__name__: ingest}):
        return run(inputs, pinned_module(inputs, "db"))


if __name__ == "__main__":
    t0 = time.perf_counter()
    payload = encode(build(Path(sys.argv[1])))
    with Path(sys.argv[2]).open("xb") as out:
        out.write(payload)
    print(digest(payload), len(payload), "bytes", round(time.perf_counter() - t0, 6), "seconds")
