"""Offline, retrospective TTM cash comparisons for #84. Never publish.

Use the pinned #609 current bridges only as inputs, and #627 revenue for
same-window margins. Prior amounts use later comparative controls, so these
are not historical point-in-time estimates or valuation inputs.
"""
import argparse
import gzip
import json
from collections import Counter
from datetime import date
from decimal import Context, Decimal, localcontext
from pathlib import Path

from prepare_us_fundamental_h1income_scope74 import ROOT, TICKERS, calculate, encode, require, sha

VERSION = "cs227-ttmcash-76.1.0"
PARENT = "789f089bf340caf35866a9203176d0d9994603b4"
CACHE = "c9002a69844007a3233235ab9616fae138084226"
INCOME = "b485da7d5c233313e0322b2aa790176bfcfcfcd0151706ed69da99666313f8fa"
CASH = {
    "0000008063": "b56ea1cb6b8432f5913aa07d3d20db547a337b536e49fbce4eef8941dbcc38dd",
    "0001034760": "25b1b2b7ca48b01335b9f2f660b11650a14a86de609460f60d8b8bedaa11e47d",
    "0001041024": "faf5636e902a3be51ed3d058a44f470ebd144e1e740bb7b7c193aa420fd4e2c0",
    "0001706946": "94373fab40c13f8a299cc9be77aa0a87a395eb4a6d5291a14e9056e19e470ec0",
    "0001769628": "28c17f12dbe1397fe5e7e89636a302bb2bfaa86c3c1909778251997d24132fef",
    "0001899287": "f4cf1ac330c1ae266a5a1128daccd5535ffbab9ca82a761efeaf25407aa7be27",
}
CFO, PPE, FCF = "operating_cash_flow", "capital_expenditure", "cfo_less_cash_ppe"
TAGS = {
    CFO: "NetCashProvidedByUsedInOperatingActivities",
    PPE: "PaymentsToAcquirePropertyPlantAndEquipment",
    "investing_cash_flow": "NetCashProvidedByUsedInInvestingActivities",
    "financing_cash_flow": "NetCashProvidedByUsedInFinancingActivities",
}
CATALOG = {
    "amount": "FY24 minus 9M24 plus 9M25. Match FY and YTD originals to later normalized comparatives, 365 days only.",
    "fcf": "Operating cash less nonnegative cash purchases of PP&E. Hold negative implied Q4 purchases.",
    "growth": "Current / prior TTM less one, positive base and no sign reversal.",
    "delta": "Current TTM minus prior TTM, signed USD.",
    "margin": "Signed cash metric / positive same-period TTM revenue.",
    "bps": "10000 times the difference between current and prior TTM margins.",
}


def read(name, digest):
    raw = (ROOT / "validation" / name).read_bytes()
    require(sha(raw) == digest, "receipt drift")
    return json.loads(raw)


def prior(role, legs, history, days):
    comp, control = legs["comparative"], legs["control"]
    for point in (comp, control):
        if point["missing_reason"]:
            return None, point["missing_reason"]
    ytd = comp["cache_tuple"]
    if ytd["val"] != control["cache_tuple"]["val"]:
        return None, "prior_ytd_vintage_disagreement"
    if days != 365:
        return None, "non_365_day_bridge"
    values = {}
    for fp, form in (("Q3", "10-Q"), ("FY", "10-K")):
        pair = history[fp]
        if len(pair) != 2 or sorted(r["fy"] for r in pair) != [2024, 2025]:
            return None, "missing_or_ambiguous_2024_vintage"
        old, later = sorted(pair, key=lambda r: r["fy"])
        if any((r["fp"], r["form"], r["tag"], r["taxonomy"], r["unit"]) !=
               (fp, form, TAGS[role], "us-gaap", "USD") or type(r["val"]) is not int
               or not r["accn"] for r in pair):
            return None, "historical_source_basis"
        match = legs["annual" if fp == "FY" else "control"]["cache_tuple"]
        if (not match or (later["accn"], later["filed"]) != (match["accn"], match["filed"])
                or old["accn"] == later["accn"]
                or not old["end"] < old["filed"] < later["filed"] < ytd["filed"]):
            return None, "historical_filing_mismatch"
        if old["val"] != later["val"]:
            return None, "changed_2024_"+fp+"_vintage"
        values[fp] = old["val"]
    fourth = values["FY"] - values["Q3"]
    if role == PPE and min(values["Q3"], fourth, ytd["val"]) < 0:
        return None, "negative_ppe_purchase_leg"
    return Decimal(fourth + ytd["val"]), None


def issuer(i):
    cik = i["cik"]
    cash = read(f"2026-12-29-us-cash-scope63-{cik}.json", CASH[cik])
    raw = (ROOT / "data/fundamentals/companyfacts" / (cik+".json.gz")).read_bytes()
    require(sha(raw) == i["cache_sha256"] == cash["cache_pin"]["sha256"], "cache drift")
    cache = json.loads(gzip.decompress(raw))
    src = i["source"]
    require(src == cash["source"] and src["cik"] == cash["cik"] == cache["cik"] == cik
            and i["ticker"] == TICKERS[cik] and cache["source_sha256"] == cash["cache_source_sha256"],
            "source identity")
    revenue = {int(r["period_end"][:4]): r for r in i["metrics"] if r["metric"] == "revenue"}
    current = {r["metric"]: r for r in cash["metrics"] if r["period_type"] == "ttm"}
    require(set(current) == set(TAGS) | {FCF} and set(revenue) == {2025, 2026}, "inputs")
    observations, rows, points = [], [], {}

    def bind(year, name, value, reason, evidence):
        require((value is None) == bool(reason), "null semantics")
        obj = dict(cik=cik, role=name, period_end=revenue[year]["period_end"],
                   value=None if reason else format(value, "f"), missing_reason=reason, evidence=evidence)
        key = sha(encode(obj))
        observations.append(dict(obj, observation_id=key))
        points[year, name] = value, reason, [key]

    for year, r in revenue.items():
        start, end = map(date.fromisoformat, (r["period_start"], r["period_end"]))
        require((end-start).days+1 == r["days"] and r["currency"] == r["unit"] == "USD"
                and r["source_accession"] == src["accession"] and not r["canonical_eligible"], "income")
        bind(year, "revenue", Decimal(r["value"]) if r["value"] is not None else None,
             r["missing_reason"], r["operand_ids"])
    require((date.fromisoformat(revenue[2026]["period_start"]) -
             date.fromisoformat(revenue[2025]["period_end"])).days == 1, "windows")
    for role, r in current.items():
        require(all(r[k] == revenue[2026][k] for k in
                    ("cik", "source_accession", "period_start", "period_end", "days", "currency", "unit"))
                and not r["canonical_eligible"], "cash period")
        bind(2026, role, Decimal(r["value"]) if r["value"] is not None else None,
             r["missing_reason"], r["operand_ids"])
        if role == FCF:
            continue
        legs = {o["leg"]: o for o in cash["observations"] if o["role"] == role}
        facts = cache["fields"][role]
        for o in legs.values():
            x = o["cache_tuple"]
            if not o["missing_reason"]:
                require(facts.count(x) == 1 and x["tag"] == TAGS[role] and x["unit"] == "USD"
                        and x["taxonomy"] == "us-gaap" and type(x["val"]) is int, "operand")
        ends = {"FY": "2024-12-31", "Q3": "2024-09-28" if i["ticker"] == "ATRO" else "2024-09-30"}
        history = {fp: [x for x in facts if x.get("start") == "2024-01-01" and x["end"] == end
                        and x["filed"] <= "2026-12-23"] for fp, end in ends.items()}
        value, reason = prior(role, legs, history, revenue[2025]["days"])
        bind(2025, role, value, reason, dict(history=history, scope63={
            k: legs[k]["observation_id"] for k in ("comparative", "control", "annual")}))
    a, b = points[2025, CFO], points[2025, PPE]
    reason = a[1] or b[1]
    bind(2025, FCF, None if reason else a[0]-b[0], reason, a[2]+b[2])

    def emit(year, name, op, *args):
        period = revenue[year]
        ids = [key for _, _, keys in args for key in keys]
        reason = next((reason for _, reason, _ in args if reason), None)
        value = None
        if not reason:
            require(period["days"] == 365, "duration")
            if op in ("amount", "fcf"):
                value = args[0][0]
            else:
                value, reason = calculate(op, args[0][0], args[1][0])
        require((value is None) == bool(reason), "metric null")
        rows.append(dict(cik=cik, metric=name, period_type="ttm", currency="USD",
                         period_start=period["period_start"], period_end=period["period_end"],
                         days=period["days"], unit={"growth":"ratio", "margin":"ratio", "bps":"bps"}.get(op, "USD"),
                         formula=CATALOG[op], formula_version=VERSION, operand_ids=ids,
                         source_accession=src["accession"], source_filing_date=src["official_filing_date"],
                         source_type="actual_source_derived_nonproduction",
                         value=None if reason else format(value, "f"), missing_reason=reason,
                         status="held" if reason else "normalized_bridge_for_review",
                         independent_review="pending", canonical_admitted=False, canonical_eligible=False))
        return value, reason, ids

    for role in (*TAGS, FCF):
        now, before = points[2026, role], points[2025, role]
        emit(2025, role, "fcf" if role == FCF else "amount", before)
        emit(2026, role+"_yoy_delta", "delta", now, before)
        emit(2026, role+"_yoy", "growth", now, before)
        if role in (CFO, PPE, FCF):
            name = role+"_to_revenue"
            ratios = [emit(y, name, "margin", points[y, role], points[y, "revenue"]) for y in (2026, 2025)]
            emit(2026, name+"_yoy_bps", "bps", *ratios)
    require(len({(r["metric"], r["period_end"]) for r in rows}) == len(rows) == 24, "slots")
    return dict(cik=cik, ticker=i["ticker"], source=src, cache_sha256=sha(raw),
                cache_source_sha256=cache["source_sha256"], observations=observations, metrics=rows)


def build():
    income = read("2026-12-30-us-ttmincome-scope71.json", INCOME)
    with localcontext(Context(prec=50)):
        issuers = [issuer(i) for i in income["issuers"]]
    require(sorted(i["cik"] for i in issuers) == sorted(CASH), "cohort")
    rows = [r for i in issuers for r in i["metrics"]]
    reasons = Counter(r["missing_reason"] for r in rows if r["missing_reason"])
    held = sum(reasons.values())
    return dict(version=VERSION, parent=PARENT, cache_revision=CACHE, as_of=income["as_of"],
                cash_sha256=CASH, income_sha256=INCOME, catalog=CATALOG, issuers=issuers,
                metric_counts=dict(slots=len(rows), numeric=len(rows)-held, held=held, reasons=reasons),
                independent_review="pending", production_rows=0, canonical_admitted=0,
                limitations="Retrospective. Evidence references #609 cash and #627 revenue observations. "
                            "Earlier originals, sealed SQL, deduplication and hosted parity pending. "
                            "No valuation or forward use. CRWV PPE includes internal-use software.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    target = parser.parse_args().output
    data = build()
    with target.open("xb") as f:
        f.write(encode(data))
    print(data["metric_counts"])
