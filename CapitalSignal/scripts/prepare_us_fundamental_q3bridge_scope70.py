"""Cache-only discrete US Q3 review rows for #84. No ingestion or serving.

Use --selector with #420 02ce9275 scripts/security_fundamentals_db.py and
--shards with the scope62 retained tar directory. See #623 for the six caches.
"""
import argparse
import json
from collections import Counter
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from types import ModuleType

import prepare_us_fundamental_duration_scope69 as history
from prepare_us_fundamental_duration_scope69 import (
    CACHE, CUTOFF, FILED, VALIDATION, cash, fact, fingerprint, income, post, require, sha,
)

VERSION = "cs227-q3bridge-70.1.0"
REV = "02ce9275421d54382c22f581f611c98396fd75fc"
PIN = "c0ddc15fd7e43bdcc7c4759a4d5d3a19cf6cd3e3225b9ed1faeb4d1ac0b00040"
PARENT = "81fb11b57259a6d2f23365ec57a1500db6d81830"
BASE = "d5f44faa0e1cb83d18d88dd28a0c5c2e3931d56dcf95d06a0443b705fff9e3e7"
CATALOG = {
    "quarter": "Signed 9M less H1, same fiscal start, concept, unit and issuer. Exact Q3 boundaries.",
    "fcf": cash.CATALOG["fcf"],
    "delta": "Current Q3 minus prior Q3 in USD, including signed changes.",
    "growth": "Current Q3 / prior Q3 - 1, equal days, positive base and no sign change.",
}
DRIFT = "comparative_9m_or_h1_differs_from_prior_vintage"
LIMIT = "H1 and prior-year controls are normalized only. Require original review before admission."


def producer(path):
    raw = path.read_bytes()
    require(sha(raw) == PIN and sha(Path(post.base.catalog.__file__).read_bytes()) ==
            post.base.CATALOG, "selector or catalog")
    native = ModuleType("q3_84")
    native.__file__ = str(path)
    exec(compile(raw, str(path), "exec"), native.__dict__)
    return native


def selected(native, source, record, asof):
    """Verify the old fingerprint after reversing ONLY the three expected suppressions."""
    cik = record["cik"]
    controls = {}
    delta = {(d["period_end"], d["metric"]): d for d in record["differences"]}
    gaps = []
    for prior in (False, True):
        _, end, _ = income.interval(cik, "quarterly", prior)
        v = native.normalized_statements(source, cik, "quarterly", asof, end)
        m = native.metrics(source, cik, "quarterly", asof, end, normalized_view=v)
        lines = history.observations_by_role(v)
        rows = controls[end] = {}
        for role in (*cash.TAGS, "revenue", "gross_profit", "operating_income", "net_income",
                     "eps_basic", "eps_diluted", *history.DERIVED):
            group = ("derived" if role in history.DERIVED else
                     "cash_flow" if role in cash.TAGS else "income_statement")
            point = m["derived"][role] if group == "derived" else lines[role]
            if role in m["observations"]:
                require(m["observations"][role] == point, "summary mismatch")
            status = "native_control" if group == "derived" else ("aligned_input" if point else "absent")
            d = delta.get((end, role))
            if (cik, role) in history.BLOCK and not prior:
                require(d and d["status"] == "conflict_exposed" and point is None and
                        m["facts"].get(role) is None, "hold leaked")
                point, status = d["selected"], history.CONFLICT
            elif d:
                require(point and point == d["selected"], "gap/vintage drift")
                if d["status"] == "older_vintage_only":
                    status = history.OLDER
                else:
                    require(d["status"] == "incumbent_gap", "unexpected difference")
                    gaps.append([end, role])
            if point and role.startswith("ttm_"):
                require(point["as_of"] == asof, "TTM vintage")
                point = dict(point, as_of=CUTOFF)
            rows[role] = (group, point, status)
    require(fingerprint(controls) == record["native_review_sha256"], "unrelated selection change")
    return gaps


def subtract(a, b, start, end):
    require(all(a[k] == b[k] for k in ("cik", "metric", "taxonomy", "tag", "unit", "start_date"))
            and a["taxonomy"] == "us-gaap" and a["tag"] == cash.TAGS[a["metric"]]
            and a["unit"] == "USD" and a["form"] == b["form"] == "10-Q"
            and a["end_date"] == end and b["filed"] < a["filed"] <= FILED
            and date.fromisoformat(b["end_date"]) + timedelta(days=1) == date.fromisoformat(start),
            "noncomparable legs")
    return Decimal(str(a["value"])) - Decimal(str(b["value"]))


def bridge(cache, by_leg, point, role, prior):
    cik = cache["cik"]
    start, end, _ = income.interval(cik, "quarterly", prior)
    nine = by_leg[role, "comparative" if prior else "current"]
    detail = dict(role=role, nine_month_id=nine["observation_id"], period_end=end,
                  period_start=start, currency="USD", unit="USD", canonical_admitted=False,
                  canonical_eligible=False)
    if nine["missing_reason"]:
        require(point is None, "held YTD reused")
        return None, nine["missing_reason"], detail
    a = fact(cache, role, nine["cache_tuple"])
    require(point and point["method"] == "cumulative_difference" and point["inputs"][0] == a
            and point["start_date"] == start and point["end_date"] == end, "native Q3")
    _, b = point["inputs"]
    require((b["fiscal_year"], b["fiscal_period"]) == (2026, "Q2"), "wrong H1 vintage")
    value = subtract(a, b, start, end)
    require(value == point["value"], "native amount")
    detail.update(h1=b, nine_month=a, h1_basis="normalized_only")
    if prior:
        old = fact(cache, role, by_leg[role, "control"]["cache_tuple"])
        hits = [fact(cache, role, i) for i in cache["fields"][role]
                if (i.get("fy"), i.get("fp"), i["tag"], i["taxonomy"], i["unit"], i["form"],
                    i.get("start"), i["end"]) == (2025, "Q2", b["tag"], "us-gaap", "USD", "10-Q",
                                                  b["start_date"], b["end_date"])]
        require(len(hits) == 1, "H1 control ambiguity")
        original = subtract(old, hits[0], start, end)
        detail.update(control_id=by_leg[role, "control"]["observation_id"], control_h1=hits[0], control_nine_month=old, control_q3=str(original))
        if old["value"] != a["value"] or hits[0]["value"] != b["value"]:
            return None, DRIFT, detail
    if role == cash.PPE and value < 0:
        return None, "negative_discrete_payment", detail
    return value, None, detail


def panel(native, cache, obs, record):
    cik = cache["cik"]
    source = post.Rows(cache)
    gaps = selected(native, source, record, CUTOFF)
    require(gaps == selected(native, source, record, FILED), "vintage mismatch")
    by_leg = {(o["role"], o["leg"]): o for o in obs if "leg" in o}
    inputs, metrics, quarters = [], [], {}
    for prior in (False, True):
        start, end, days = income.interval(cik, "quarterly", prior)
        v = native.normalized_statements(source, cik, "quarterly", CUTOFF, end)
        lines = history.observations_by_role(v)
        for role in cash.TAGS:
            value, reason, detail = bridge(cache, by_leg, lines[role], role, prior)
            detail.update(cik=cik, missing_reason=reason, value=None if reason else str(value))
            oid = fingerprint(detail)
            inputs.append(dict(observation_id=oid, **detail))
            quarters[role, prior] = (value, reason, [oid])
        a, b = (quarters[k, prior] for k in (cash.CFO, cash.PPE))
        reason = a[1] or b[1]
        value = None if reason else a[0] - b[0]
        if not reason:
            fcf = native.metrics(source, cik, "quarterly", CUTOFF, end,
                                 normalized_view=v)["derived"]["free_cash_flow"]
            require(fcf and fcf["value"] == value and fcf["inputs"] ==
                    lines[cash.CFO]["inputs"] + lines[cash.PPE]["inputs"], "FCF mismatch")
        quarters[cash.FCF, prior] = value, reason, a[2] + b[2]

    def emit(name, op, prior, amount, reason, ids):
        start, end, days = income.interval(cik, "quarterly", prior)
        require((amount is None) == bool(reason), "null reason")
        metrics.append(dict(cik=cik, metric=name, formula_version=VERSION, formula=CATALOG[op],
                            currency="USD", unit="ratio" if op == "growth" else "USD",
                            value=None if reason else str(amount), missing_reason=reason,
                            period_start=start, period_end=end, period_type="quarterly", days=days,
                            status="held" if reason else "normalized_only_for_review", operand_ids=ids,
                            source_type="actual_source_derived_nonproduction",
                            source_accession=income.SOURCES[cik]["accession"], source_filing_date=FILED,
                            independent_review="pending", canonical_admitted=False, canonical_eligible=False))

    for role in (*cash.TAGS, cash.FCF):
        for prior in (False, True):
            emit(role, "fcf" if role == cash.FCF else "quarter", prior, *quarters[role, prior])
        a, b = quarters[role, False], quarters[role, True]
        reason = a[1] or b[1]
        if income.interval(cik, "quarterly", False)[2] != income.interval(cik, "quarterly", True)[2]:
            reason = "unequal_quarter_days"
        ids = a[2] + b[2]
        emit(role + "_yoy_delta", "delta", False, None if reason else a[0]-b[0], reason, ids)
        growth, why = (None, reason) if reason else income.y.ratio(a[0], b[0], growth=True)
        emit(role + "_yoy", "growth", False, growth, why, ids)
    return dict(cik=cik, ticker=record["ticker"], cache_sha256=record["cache_sha256"],
                panels=record["panels"], source=record["source"], native_only_gaps=gaps,
                observations=inputs, metrics=metrics)


def build(selector, shards, cache_dir=CACHE):
    raw = (VALIDATION / "2026-12-29-us-duration-scope69.json").read_bytes()
    require(sha(raw) == BASE, "receipt")
    records = json.loads(raw)["issuers"]
    native = producer(selector)
    require({tuple(h["key"]) for r in records for h in r["conflicts"]} ==
            native._REVIEWED_DURATION_SCOPE_HOLDS, "duration exclusions")
    batches = history.replay(cache_dir, shards)
    issuers = []
    for r in records:
        cache, digest = native.read(cache_dir / (r["cik"] + ".json.gz"))
        require(digest == r["cache_sha256"] and cache["cik"] == r["cik"], "cache pin")
        obs, conflicts, _, _ = history.evidence(cache, batches[r["cik"]], None)
        require(conflicts == r["conflicts"], "conflict lineage")
        issuers.append(panel(native, cache, obs, r))
    counts = Counter(m["missing_reason"] or "numeric" for i in issuers for m in i["metrics"])
    require(len(issuers) == 6 and counts.total() == 120 and counts["numeric"] == 73 and counts[DRIFT] == 15 and
            sum(len(i["native_only_gaps"]) for i in issuers) == 16, "denominator")
    return dict(version=VERSION, parent=PARENT, baseline_sha256=BASE, selector_commit=REV,
                selector_sha256=PIN, as_of=CUTOFF, archive_sha256=json.loads(raw)["archive_sha256"],
                catalog=CATALOG, limitations=LIMIT, metric_counts=counts, issuers=issuers,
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
    print(sha(args.output.read_bytes()), result["metric_counts"])
