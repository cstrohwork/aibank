"""Q2 discrete income and Q3 sequential comparisons. Offline, review only.

November controls make this retrospective. A reconciled cache observation
still requires original Q1/Q2 review and independent release checks.
"""
import argparse
import gzip
import json
from collections import Counter
from datetime import date, timedelta
from decimal import Decimal, Context, localcontext
from pathlib import Path

import prepare_us_fundamental_h1income_scope74 as h

VERSION = "cs227-q2tie-75.1.0"
PARENT = "bd1778b5db0565aac300912627f6dfee87b6c496"
RECEIPT = "a3ad6fd816491b0120dff9a578c901b6274e8e459c1f960f7287625fe1a6feec"
CATALOG = {
    "amount": "Direct fiscal Q2 USD. Require Q1 + Q2 = H1 = 9M less Q3 and consistent vintages.",
    "margin": "Signed Q2 profit divided by positive Q2 revenue.",
    "growth": "Q3 divided by positive Q2 less one, no sign reversal. Equal days only.",
    "delta": "Q3 less Q2 USD, equal days only.",
    "bps": "10000 times Q3 margin less 10000 times Q2 margin, equal days only.",
}


def windows(i):
    q1_end = "2026-04-04" if i["ticker"] == "ATRO" else "2026-03-31"
    q2_end = "2026-07-04" if i["ticker"] == "ATRO" else "2026-06-30"
    q3_end = i["source"]["filing_report_period"]
    def after(day):
        return str(date.fromisoformat(day) + timedelta(days=1))
    return {"Q1": ("2026-01-01", q1_end), "Q2": (after(q1_end), q2_end),
            "Q3": (after(q2_end), q3_end)}


def days(period):
    start, end = map(date.fromisoformat, period)
    return (end-start).days + 1


def reports(cache, periods, source):
    result = {}
    for fp, (start, end) in periods.items():
        filings = {(r["accn"], r["filed"]) for r in cache["fields"]["revenue"]
                   if (r.get("start"), r["end"]) == (start, end) and r["fp"] == fp
                   and r["filed"] <= "2026-12-23" and r["form"] == "10-Q"}
        h.require(len(filings) == 1, "ambiguous filing")
        result[fp], = filings
    a, b, c = result.values()
    h.require(c == (source["accession"], source["official_filing_date"])
              and len({a[0], b[0], c[0]}) == 3 and all(v[0] for v in result.values())
              and periods["Q1"][1] < a[1] < periods["Q2"][1] < b[1] < periods["Q3"][1] < c[1],
              "report chronology")
    return result


def check_vintages(rows, fp, tag, filings):
    original = [r for r in rows if r["fp"] == fp]
    if len(original) != 1 or len({r["fp"] for r in rows}) != len(rows):
        return "missing_or_ambiguous_discrete_quarter"
    for r in rows:
        if (r["fp"] not in filings or r["fp"] < fp
                or (r["accn"], r["filed"]) != filings[r["fp"]]
                or (r["tag"], r["unit"], r["taxonomy"], r["form"], r["fy"]) !=
                (tag, "USD", "us-gaap", "10-Q", 2026) or type(r["val"]) is not int):
            return "quarter_source_or_basis"
        if r["val"] != original[0]["val"]:
            return "quarter_vintage_change"
    return None


def reconcile(o, y, q, cache, periods, filings):
    role = o["role"]
    h.require([y["observation_id"], q["observation_id"]] == o["original_ids"]
              and (o["period_start"], o["period_end"]) == (periods["Q1"][0], periods["Q2"][1])
              and (q["period_start"], q["period_end"]) == periods["Q3"], "parent window")
    controls = {fp: [r for r in cache["fields"].get(role, [])
                     if (r.get("start"), r["end"]) == periods[fp] and r["filed"] <= "2026-12-23"]
                for fp in ("Q1", "Q2")}
    reason = o["missing_reason"]
    diff = []
    q2 = q3 = None
    if not (y["missing_reason"] or q["missing_reason"]):
        bridge = y["cache_tuple"]["val"] - q["cache_tuple"]["val"]
        diff = [bridge-r["val"] for r in o["normalized_controls"]
                if r["tag"] == y["cache_tuple"]["tag"] and r["unit"] == "USD"]
    if not reason:
        for fp, rows in controls.items():
            reason = check_vintages(rows, fp, o["tag"], filings)
            if reason:
                break
    if not reason:
        first, second = [next(r["val"] for r in rows if r["fp"] == fp)
                         for fp, rows in controls.items()]
        if first + second != int(o["value"]) or diff != [0]:
            reason = "quarter_sum_or_h1_conflict"
        else:
            q2, q3 = second, q["cache_tuple"]["val"]
    payload = dict(cik=o["cik"], role=role, h1_id=o["observation_id"],
                   original_ids=o["original_ids"], controls=controls, unit="USD",
                   bridge_minus_matching_tag_h1_usd=diff, missing_reason=reason,
                   q2=q2, q3=q3)
    return dict(payload, observation_id=h.sha(h.encode(payload)))


def metrics(i, periods, filings, obs):
    rows = []
    unequal = days(periods["Q2"]) != days(periods["Q3"])

    def emit(name, op, roles):
        fp = "Q2" if op in ("amount", "margin") else "Q3"
        inputs = [obs[r] for r in roles]
        reason = next((v["missing_reason"] for v in inputs if v["missing_reason"]), None)
        if not reason and fp == "Q3" and unequal:
            reason = "unequal_fiscal_duration_days"
        value = None
        if not reason:
            x = Decimal(inputs[0]["q2"])
            if op == "amount":
                value = x
            elif op in ("growth", "delta"):
                value, reason = h.calculate(op, Decimal(inputs[0]["q3"]), x)
            else:
                value, reason = h.calculate("margin", x, Decimal(inputs[1]["q2"]))
                if not reason and op == "bps":
                    current, reason = h.calculate("margin", *(Decimal(v["q3"]) for v in inputs))
                    value = None if reason else h.calculate("bps", current, value)[0]
        h.require((value is None) == bool(reason), "null semantics")
        start, end = periods[fp]
        rows.append(dict(cik=i["cik"], metric=name, period_type="quarterly",
                         period_start=start, period_end=end, days=days(periods[fp]),
                         currency="USD", unit={"growth":"ratio", "margin":"ratio", "bps":"bps"}.get(op, "USD"),
                         formula=CATALOG[op], formula_version=VERSION, operand_ids=[v["observation_id"] for v in inputs],
                         source_accession=filings[fp][0], source_filing_date=filings[fp][1],
                         control_filing_date=filings["Q3"][1],
                         source_type="actual_source_derived_nonproduction",
                         value=None if reason else format(value, "f"), missing_reason=reason,
                         status="held" if reason else "normalized_only_for_review",
                         canonical_eligible=False, canonical_admitted=False, independent_review="pending"))

    for role in h.ROLES:
        emit(role, "amount", [role])
        emit(role+"_qoq_delta", "delta", [role])
        emit(role+"_qoq", "growth", [role])
    for role, margin in h.MARGINS.items():
        emit(margin, "margin", [role, "revenue"])
        emit(margin+"_qoq_bps", "bps", [role, "revenue"])
    h.require(len({r["metric"] for r in rows}) == len(rows) == 18, "denominator")
    return rows


def issuer(i):
    raw = (h.ROOT / "data/fundamentals/companyfacts" / (i["cik"]+".json.gz")).read_bytes()
    h.require(h.sha(raw) == i["cache_sha256"], "cache drift")
    cache = json.loads(gzip.decompress(raw))
    periods = windows(i)
    filings = reports(cache, periods, i["source"])
    points = {p["observation_id"]: p for name in i["panels"] for p in h.panel(name)["observations"]}
    obs = {o["role"]: reconcile(o, *(points[k] for k in o["original_ids"]), cache, periods, filings)
           for o in i["observations"] if o["period_start"] == "2026-01-01"}
    return dict(cik=i["cik"], ticker=i["ticker"], source=i["source"], cache_sha256=i["cache_sha256"],
                source_sha256=i["source_sha256"], periods=periods, filings=filings,
                observations=list(obs.values()), metrics=metrics(i, periods, filings, obs))


def build():
    baseline = h.build()
    h.require(h.sha(h.encode(baseline)) == RECEIPT, "scope74 drift")
    with localcontext(Context(prec=50)):
        issuers = [issuer(i) for i in baseline["issuers"]]
    rows = [r for i in issuers for r in i["metrics"]]
    reasons = Counter(r["missing_reason"] for r in rows if r["missing_reason"])
    return dict(version=VERSION, parent=PARENT, h1_sha256=RECEIPT, panel_sha256=h.PINS,
                as_of=baseline["as_of"], cache_revision=h.CACHE_REVISION, catalog=CATALOG,
                issuers=issuers, metric_counts=dict(slots=len(rows), numeric=len(rows)-sum(reasons.values()),
                                                   held=sum(reasons.values()), reasons=reasons),
                independent_review="pending", production_rows=0, canonical_admitted=0,
                limitations="Retrospective Q3 controls. No Q2 point-in-time use. Earlier originals, "
                            "independent checks and sealed/host parity required before admission.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    path = parser.parse_args().output
    data = build()
    with path.open("xb") as f:
        f.write(h.encode(data))
    print(data["metric_counts"])
