"""#227 offline US TTM income review. Only read existing #625 sources and #420 code."""
import argparse
import json
from collections import Counter
from datetime import date, timedelta
from decimal import Decimal, localcontext
from pathlib import Path

import prepare_us_fundamental_q3bridge_scope70 as q
from prepare_us_fundamental_q3bridge_scope70 import (
    CACHE, CUTOFF, FILED, VALIDATION, cash, fact, fingerprint, history, income, post, require, sha,
)

VERSION = "cs227-ttmincome-71.1.0"
PARENT = "870690c0d55572d4c18c52d1b5753ab82b20115b"
ROLES = ("revenue", "gross_profit", "operating_income", "net_income")
MARGINS = dict(zip(ROLES[1:], ("gross_margin", "operating_margin", "net_margin")))
CATALOG = {
    "bridge": "Prior FY + current 9M - comparative 9M. Identical USD concept, 365 days only. "
              "Require unchanged 2025 YTD across Q3 filings and unchanged 2024 legs for prior TTM.",
    "growth": "Current / prior TTM - 1. Positive base, no sign reversal.",
    "delta": "Current less prior TTM, signed USD.",
    "margin": "Signed trailing profit / positive trailing revenue for identical dates.",
    "bps": "10000 times current less prior trailing margin, before display rounding.",
}
DRIFT = "prior_9m_changed_between_filings"
RESTATED = "historical_fy_or_9m_changed_between_filings"


def boundary(cik, year):
    if year == 2024:
        return "2024-09-28" if cik == "0000008063" else "2024-09-30"
    require(year in (2025, 2026), "fiscal year")
    return income.interval(cik, "ytd", year == 2025)[1]


def window(cik, year):
    start = date.fromisoformat(boundary(cik, year-1)) + timedelta(days=1)
    end = date.fromisoformat(boundary(cik, year))
    return start.isoformat(), end.isoformat(), (end-start).days+1


def control(cache, role, tag, fy, fp, year):
    cik = cache["cik"]
    annual = fp == "FY"
    end = str(year)+"-12-31" if annual else boundary(cik, year)
    items = [r for r in cache["fields"][role] if
             (r.get("fy"), r.get("fp"), r.get("start"), r["end"], r["taxonomy"], r["unit"], r["tag"])
             == (fy, fp, str(year)+"-01-01", end, "us-gaap", "USD", tag)]
    if not items:
        return None
    require(len(items) == 1, "ambiguous control")
    item = items[0]
    require(item["form"] == ("10-K" if annual else "10-Q") and
            end < item["filed"] <= FILED and item["accn"] and type(item["val"]) is int,
            "control vintage or value")
    if fy == 2025:
        require((item["accn"], item["filed"]) == cash.TABLES[cik][fp], "wrong report")
    return fact(cache, role, item)


def evaluate(legs, prior, days, issue):
    names = ["nine25", "control25", "fy24", "nine24", "old_fy24", "old_nine24"] if prior else [
        "nine26", "nine25", "control25", "fy25"]
    selected = {k: legs.get(k) for k in names}
    issues = [issue] if issue else []
    if days != 365:
        issues.append("non_365_day_bridge")
    if any(x is None for x in selected.values()):
        issues.append("missing_same_concept_control")
    values = {k: Decimal(v["value"]) for k, v in selected.items() if v}
    for a, b, reason in [("nine25", "control25", DRIFT), ("fy24", "old_fy24", RESTATED),
                         ("nine24", "old_nine24", RESTATED)]:
        if a in values and b in values and values[a] != values[b] and reason not in issues:
            issues.append(reason)
    if issues:
        return None, issues, selected
    result = (values["fy24"] + values["nine25"] - values["nine24"] if prior else
              values["fy25"] + values["nine26"] - values["nine25"])
    return result, [], selected


def bridges(cache, role, obs):
    cik = cache["cik"]
    now, then = [obs[role, prior] for prior in (False, True)]
    legs = {}
    if now["cache_tuple"] and then["cache_tuple"]:
        tag = now["cache_tuple"]["tag"]
        for k, o in (("nine26", now), ("nine25", then)):
            point = fact(cache, role, o["cache_tuple"])
            require(point["tag"] == tag and point["unit"] == "USD" and point["filed"] == FILED
                    and point["accession"] == income.SOURCES[cik]["accession"], "original tuple")
            legs[k] = point
        for k, fy, fp, year in (
                ("control25", 2025, "Q3", 2025), ("fy25", 2025, "FY", 2025),
                ("nine24", 2025, "Q3", 2024), ("fy24", 2025, "FY", 2024),
                ("old_nine24", 2024, "Q3", 2024), ("old_fy24", 2024, "FY", 2024)):
            legs[k] = control(cache, role, tag, fy, fp, year)
    for year in (2026, 2025):
        prior = year == 2025
        anchors = [then] if prior else [now, then]
        issue = next((o["missing_reason"] for o in anchors if o["missing_reason"]), None)
        start, end, days = window(cik, year)
        value, issues, selected = evaluate(legs, prior, days, issue)
        body = dict(cik=cik, role=role, period_start=start, period_end=end, days=days,
                    legs=selected, original_ids=[o["observation_id"] for o in anchors],
                    value=None if issues else str(value), holds=issues)
        yield year, value, dict(observation_id=fingerprint(body), **body)


def panel(native, cache, observations, record):
    cik = cache["cik"]
    obs = {(o["role"], o["comparative"]): o for o in observations
           if o["role"] in ROLES and o["period_type"] == "ytd"}
    require(len(obs) == 8, "YTD denominator")
    inputs, rows, amounts, checks = [], [], {}, []

    def emit(name, year, op, value, reason, ids):
        start, end, days = window(cik, year)
        require((value is None) == bool(reason), "hold status")
        unit = {"growth": "ratio", "margin": "ratio", "bps": "bps"}.get(op, "USD")
        rows.append(dict(cik=cik, metric=name, period_type="ttm", period_start=start,
                         period_end=end, days=days, unit=unit, currency="USD", formula=CATALOG[op],
                         formula_version=VERSION, operand_ids=ids, missing_reason=reason,
                         value=None if reason else str(value), source_accession=income.SOURCES[cik]["accession"],
                         source_filing_date=FILED, source_type="actual_source_derived_nonproduction",
                         status="held" if reason else "normalized_bridge_for_review",
                         independent_review="pending", canonical_eligible=False, canonical_admitted=False))
        amounts[name, year] = value, reason, ids

    for role in ROLES:
        for year, value, item in bridges(cache, role, obs):
            inputs.append(item)
            emit(role, year, "bridge", value, next(iter(item["holds"]), None), [item["observation_id"]])

    def combine(name, op, left, right, year=2026):
        a, b = amounts[left], amounts[right]
        reason = a[1] or b[1]
        value = None
        if not reason:
            if op in ("growth", "margin"):
                value, reason = income.y.ratio(a[0], b[0], growth=op == "growth")
            else:
                with localcontext() as ctx:
                    ctx.prec = 50
                    value = (a[0] - b[0]) * (10000 if op == "bps" else 1)
        emit(name, year, op, value, reason, a[2]+b[2])

    for year in (2026, 2025):
        end = boundary(cik, year)
        controls = [native.metrics(post.Rows(cache), cik, "quarterly", t, end)["derived"]
                    for t in (FILED, CUTOFF)]
        for role in ("revenue", "operating_income", "net_income"):
            key = "ttm_" + role
            points = [d[key] for d in controls]
            values = [p["value"] if p else None for p in points]
            require(values[0] == values[1], "native vintage drift")
            if points[0]:
                require(dict(points[0], as_of=CUTOFF) == points[1] and
                        (points[0]["start_date"], points[0]["period_end"]) == window(cik, year)[:2]
                        and points[0]["unit"] == "USD", "native operand drift")
            value, reason, ids = amounts[role, year]
            if reason:
                status = "native_present_bridge_held" if points[0] else "both_unavailable"
            elif not points[0]:
                status = "cache_bridge_only"
            else:
                require(value == values[0], "native disagreement")
                status = "aligned"
            checks.append(dict(metric=key, period_end=end, status=status, native_value=values[0],
                               native_sha256=fingerprint(points), operand_ids=ids))
        for role, name in MARGINS.items():
            combine(name, "margin", (role, year), ("revenue", year), year)
    for role in ROLES:
        for op, suffix in (("delta", "_yoy_delta"), ("growth", "_yoy")):
            combine(role+suffix, op, (role, 2026), (role, 2025))
    for name in MARGINS.values():
        combine(name+"_yoy_bps", "bps", (name, 2026), (name, 2025))
    require(len({(r["metric"], r["period_end"]) for r in rows}) == len(rows) == 25, "row keys")
    return dict(cik=cik, ticker=record["ticker"], panels=record["panels"], source=record["source"],
                cache_sha256=record["cache_sha256"], observations=inputs, metrics=rows, checks=checks)


def build(selector, shards, cache_dir=CACHE):
    raw = (VALIDATION / "2026-12-29-us-duration-scope69.json").read_bytes()
    require(sha(raw) == q.BASE, "duration receipt")
    native = q.producer(selector)
    batches = history.replay(cache_dir, shards)
    issuers = []
    for r in json.loads(raw)["issuers"]:
        cache, digest = native.read(cache_dir / (r["cik"] + ".json.gz"))
        require(digest == r["cache_sha256"] and cache["cik"] == r["cik"], "cache pin")
        obs, conflicts, _, _ = history.evidence(cache, batches[r["cik"]], None)
        require(conflicts == r["conflicts"], "conflict lineage")
        q.selected(native, post.Rows(cache), r, CUTOFF)
        issuers.append(panel(native, cache, obs, r))
    counts = Counter(m["missing_reason"] or "numeric" for i in issuers for m in i["metrics"])
    checks = Counter(c["status"] for i in issuers for c in i["checks"])
    require(len(issuers) == 6 and counts.total() == 150 and checks.total() == 36
            and counts["numeric"] == 68 and checks["cache_bridge_only"] == 21, "denominator")
    return dict(version=VERSION, parent=PARENT, baseline_sha256=q.BASE, selector_commit=q.REV,
                selector_sha256=q.PIN, as_of=CUTOFF, archive_sha256=income.SHARD, catalog=CATALOG,
                limitations="2026 Q3 filing originals only. Earlier controls normalized only. Prior TTM is "
                            "comparative as of cutoff, not point-in-time. No substitution for native cells.",
                metric_counts=counts, native_checks=checks, issuers=issuers,
                canonical_admitted=0, production_rows=0, independent_review="pending")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selector", type=Path, required=True)
    parser.add_argument("--shards", type=Path, required=True)
    parser.add_argument("--cache", type=Path, default=CACHE)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = build(args.selector, args.shards, args.cache)
    with args.output.open("x") as out:
        json.dump(result, out, separators=(",", ":"), sort_keys=True, allow_nan=False)
        out.write("\n")
    print(sha(args.output.read_bytes()), result["metric_counts"], result["native_checks"])
