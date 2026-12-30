"""Offline H1 income from #607/#611 original witnesses and pinned US caches.

Comparatives reflect November 2026 disclosures, never a June point-in-time view.
Q2 facts are blocking controls, not substitute operands. No EPS differencing.
"""
import argparse
import gzip
import hashlib
import json
from collections import Counter
from datetime import date, timedelta
from decimal import Decimal, localcontext, Context
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = "cs227-h1income-74.1.0"
PARENT = "c5d7144abc14f6412ea2dd83e822eae7573c56f6"
CACHE_REVISION = "6fc28fc9a7ed81a6a580999c554a9971e6bd07b2"
TICKERS = {"0000008063":"ATRO","0001034760":"WYY","0001041024":"RMTI","0001706946":"SPCE","0001769628":"CRWV","0001899287":"AMPX"}
PINS = {
    "2026-12-29-us-earnings-scope64-0000008063.json": "a7465bc9f5d81d3f0c15bb4126a2546d90763cea91da54df80a90abbf0c41cde",
    "2026-12-29-us-earnings-scope64-0001034760.json": "dea645ea7d82bb6a1d79d6bb09d31a06c09c967c2274b6f281642f6c91fb7131",
    "2026-12-29-us-earnings-scope64-0001041024.json": "d2a6c07f4b5b61b0c88e1d2ae946ffa86d5e458c45544b581bc990286e03a289",
    "2026-12-29-us-earnings-scope64-0001706946.json": "c146b00b94dd09edbc028edd9cf160dd1d44c43272c7cd22f0eb04b6861188e0",
    "2026-12-29-us-earnings-scope64-0001769628.json": "fcc82529afbd1409a003a703a680e2b9f87afd7d897ebcc0c3bc9e4b000752be",
    "2026-12-29-us-earnings-scope64-0001899287.json": "873f157ce277d84bd4c431c145112744a84121e45cf46f53277bbf3d7f40ad5f",
    "2026-12-29-us-q3-scope62-0000008063.json": "64a26cc443f6a02ad0fdafe6b8c5ef260866a7ddcf255d46d305a4dc3fa7cdca",
    "2026-12-29-us-q3-scope62-0001034760.json": "c6fb7d324119ed45ac4899b91e06a7eb56b13d279f8d69b9c1a55ac8cf578176",
    "2026-12-29-us-q3-scope62-0001041024.json": "b60e3a999ed63fd0e7eda0a3355b55d4dc05a6f6f740315fe63693d8a9b47963",
    "2026-12-29-us-q3-scope62-0001706946.json": "2331c0017330e2d101af606e56ca708601264df3846a56a8479359ad8a45ddbf",
    "2026-12-29-us-q3-scope62-0001769628.json": "45e7e773a4225ca44288bcc3f587e3cbd7955ed6b665d5b13b8352c02e75bb93",
    "2026-12-29-us-q3-scope62-0001899287.json": "d06196efeac4a5469afe0acd8d7b770c1c4bdcf678f7d0ae349992812b95501d",
}
MARGINS = {"gross_profit": "gross_margin", "operating_income": "operating_margin",
           "net_income": "net_margin"}
ROLES = ("revenue", *MARGINS)
CATALOG = {
    "amount": "Signed fiscal 9M less discrete Q3 in one 10-Q. Require matching H1 Q2 controls.",
    "margin": "Signed H1 profit / positive H1 revenue in the same fiscal window.",
    "growth": "Current H1 / prior H1 minus one. Equal days, positive base, no sign reversal.",
    "delta": "Current less prior H1 in USD, equal days, including signed changes.",
    "bps": "10000 times current less prior H1 margin, equal days, before display rounding.",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def encode(obj):
    return (json.dumps(obj, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n").encode()


def panel(name):
    raw = (ROOT / "validation" / name).read_bytes()
    require(sha(raw) == PINS[name], name)
    return json.loads(raw)


def verify(o, cache, src):
    role = o["role"]
    require(role in ROLES and o["cik"] == src["cik"] == cache["cik"]
            and o["source_accession"] == src["accession"]
            and o["source_filing_date"] == src["official_filing_date"] == "2026-11-12"
            and not o["canonical_admitted"] and not o["canonical_eligible"], "source")
    if o["missing_reason"]:
        return
    r = o["cache_tuple"]
    require(o["status"] == "source_exact_for_review" and o["placement"]
            and cache["fields"][role].count(r) == 1
            and (r["accn"], r["filed"], r["start"], r["end"], r["fp"], r["fy"], r["form"])
            == (src["accession"], src["official_filing_date"], o["period_start"],
                src["filing_report_period"] if not o["comparative"] else o["period_end"],
                "Q3", 2026, "10-Q") and r["end"] == o["period_end"]
            and r["unit"] == "USD" and r["taxonomy"] == "us-gaap"
            and type(r["val"]) is int, "Q3 cache tuple")
    if role == "net_income":
        values = [Decimal(w["value"]) for w in o["occurrences"]]
    else:
        values = [Decimal(w["numeric_value"]) for w in o["original_fact_witness"]["occurrences"]]
    require(set(values) == {r["val"]}, "witness mismatch")


def bridge(y, q, cache, src):
    for o in (y, q):
        verify(o, cache, src)
    start = date.fromisoformat(y["period_start"])
    end = date.fromisoformat(q["period_start"]) - timedelta(days=1)
    role = y["role"]
    require(y["period_type"] == "ytd" and q["period_type"] == "quarterly"
            and y["period_end"] == q["period_end"] and role == q["role"]
            and y["comparative"] == q["comparative"] == (start.year == 2025)
            and start == date(2025 if y["comparative"] else 2026, 1, 1)
            and 175 <= (end-start).days <= 188, "fiscal interval")
    controls = [r for r in cache["fields"].get(role, [])
                if r.get("start") == str(start) and r["end"] == str(end)
                and r["filed"] <= "2026-12-23"]
    reason = y["missing_reason"] or q["missing_reason"]
    amount = tag = None
    if not reason:
        a, b = y["cache_tuple"], q["cache_tuple"]
        tag = a["tag"]
        amount = a["val"] - b["val"]
        years = list(range(start.year, 2027))
        if tag != b["tag"]:
            reason = "q3_concept_change"
        elif sorted(r["fy"] for r in controls) != years:
            reason = "missing_or_ambiguous_h1_control"
        elif any((r["form"], r["fp"], r["unit"], r["taxonomy"], r["tag"]) !=
                 ("10-Q", "Q2", "USD", "us-gaap", tag) or type(r["val"]) is not int
                 or not str(end) < r["filed"] < src["official_filing_date"]
                 or not r["accn"] or int(r["filed"][:4]) != r["fy"] for r in controls):
            reason = "h1_control_basis"
        elif len({r["val"] for r in controls}) > 1:
            reason = "h1_vintage_change"
        elif controls[0]["val"] != amount:
            reason = "h1_does_not_tie"
    obs = dict(cik=src["cik"], role=role, period_start=str(start), period_end=str(end),
               days=(end-start).days+1, tag=tag, unit="USD", normalized_controls=controls,
               control_deltas_usd=[amount-r["val"] for r in controls]
               if reason in ("h1_does_not_tie", "h1_vintage_change") else [],
               original_ids=[y["observation_id"], q["observation_id"]],
               value=None if reason else str(amount), missing_reason=reason)
    return dict(obs, observation_id=sha(encode(obs)))


def calculate(op, x, y):
    if op == "growth":
        if x*y < 0:
            return None, "sign_change"
        if y <= 0:
            return None, "negative_base" if y < 0 else "zero_base"
        return x/y - 1, None
    if op == "margin":
        return (x/y, None) if y > 0 else (None, "nonpositive_revenue")
    require(op in ("bps", "delta"), "formula")
    return (x-y) * (10000 if op == "bps" else 1), None


def metrics(src, observations):
    rows, amounts, windows = [], {}, {}

    def emit(year, name, op, value, reason, ids):
        start, end, days = windows[year]
        require((value is None) == bool(reason), "null semantics")
        amounts[year, name] = value, reason, ids
        rows.append(dict(cik=src["cik"], metric=name, period_type="ytd",
                         period_start=start, period_end=end, days=days,
                         value=None if reason else format(value, "f"), missing_reason=reason,
                         currency="USD", unit={"growth": "ratio", "margin": "ratio",
                                               "bps": "bps"}.get(op, "USD"),
                         formula=CATALOG[op], formula_version=VERSION, operand_ids=ids,
                         source_accession=src["accession"], source_filing_date=src["official_filing_date"],
                         source_type="actual_source_derived_nonproduction",
                         status="held" if reason else "normalized_only_for_review",
                         canonical_eligible=False, canonical_admitted=False, independent_review="pending"))

    def combine(year, name, op, left, right):
        x, why, ids = amounts[left]
        y, other, more = amounts[right]
        reason = why or other
        if not reason and left[0] != right[0] and windows[2026][2] != windows[2025][2]:
            reason = "unequal_fiscal_duration_days"
        value, reason = (None, reason) if reason else calculate(op, x, y)
        emit(year, name, op, value, reason, ids+more)

    for year in (2026, 2025):
        for role in ROLES:
            o = observations[year, role]
            window = o["period_start"], o["period_end"], o["days"]
            require(windows.setdefault(year, window) == window, "inconsistent period")
            value = None if o["missing_reason"] else Decimal(o["value"])
            emit(year, role, "amount", value, o["missing_reason"], [o["observation_id"]])
        for role, name in MARGINS.items():
            combine(year, name, "margin", (year, role), (year, "revenue"))
    for role in ROLES:
        a, b = (observations[y, role] for y in (2026, 2025))
        require(not (a["tag"] and b["tag"]) or a["tag"] == b["tag"], "YoY concept drift")
        for op, suffix in (("delta", "_yoy_delta"), ("growth", "_yoy")):
            combine(2026, role+suffix, op, (2026, role), (2025, role))
    for name in MARGINS.values():
        combine(2026, name+"_yoy_bps", "bps", (2026, name), (2025, name))
    require(len({(r["metric"], r["period_end"]) for r in rows}) == len(rows) == 25, "slots")
    return rows


def issuer(cik):
    files = [name for name in PINS if name.endswith(cik+".json")]
    a, b = map(panel, files)
    src = a["source"]
    raw = (ROOT / "data/fundamentals/companyfacts" / (cik+".json.gz")).read_bytes()
    require(sha(raw) == a["cache_pin"]["sha256"] == b["cache_pin"]["sha256"]
            and src == b["source"] and src["cik"] == cik, "source pins")
    cache = json.loads(gzip.decompress(raw))
    require(cache["source_sha256"] == a["cache_source_sha256"] == b["cache_source_sha256"], "raw pin")
    points = {(2025 if o["comparative"] else 2026, o["role"], o["period_type"]): o
              for o in a["observations"] + b["observations"] if o["role"] in ROLES}
    obs = {(y, r): bridge(points[y, r, "ytd"], points[y, r, "quarterly"], cache, src)
           for y in (2026, 2025) for r in ROLES}
    for fy in (2025, 2026):
        reports = {(c["accn"], c["filed"]) for o in obs.values()
                   for c in o["normalized_controls"] if c["fy"] == fy}
        require(len(reports) == 1, "mixed Q2 reports")
    return dict(cik=cik, ticker=TICKERS[cik], source=src, panels=files, cache_sha256=sha(raw),
                source_sha256=cache["source_sha256"], observations=list(obs.values()),
                metrics=metrics(src, obs))


def build():
    with localcontext(Context(prec=50)):
        issuers = [issuer(cik) for cik in TICKERS]
    rows = [r for i in issuers for r in i["metrics"]]
    reasons = Counter(r["missing_reason"] for r in rows if r["missing_reason"])
    return dict(version=VERSION, parent=PARENT, cache_revision=CACHE_REVISION, panel_sha256=PINS,
                as_of="2026-12-23", catalog=CATALOG, issuers=issuers, independent_review="pending",
                canonical_admitted=0, production_rows=0,
                metric_counts=dict(slots=len(rows), numeric=len(rows)-sum(reasons.values()),
                                   held=sum(reasons.values()), reasons=reasons),
                limitations="H1 as disclosed through Q3, not contemporaneous. Q2 controls normalized only. "
                            "Require original Q2 checks, independent QA and #84 parity before admission.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    out = parser.parse_args().output
    data = build()
    with out.open("xb") as f:
        f.write(encode(data))
    print(data["metric_counts"])
