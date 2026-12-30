"""Offline 9M cash margins and comparative-vintage exclusions for #84.

Use only the #607 and #609 displayed statement witnesses. The normalized
2025 control can veto a comparison, never replace the 2026 filing. This is
retrospective as of Nov 12, not a point-in-time series for valuation.
"""
import argparse
import gzip
import hashlib
import json
from collections import Counter
from datetime import date
from decimal import Context, Decimal, localcontext
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = "cs227-ytdcash-78.1.0"
PARENT = "b10ed802b1ea644e3e664f887b0996fbede21373"
CACHE = "bba8b7dce8bc2acaf2bb527e34d92f3b45ed3423"
PINS = {
    "data/fundamentals/companyfacts/0000008063.json.gz": "c99a0fd78200e18ce798dcbfa19bc09c5fe995e5",
    "data/fundamentals/companyfacts/0001034760.json.gz": "4d25f2f1911d06f046613070365277e86d4c532e",
    "data/fundamentals/companyfacts/0001041024.json.gz": "482a62352cbf18cf4f932a1bffdc00bce7befc54",
    "data/fundamentals/companyfacts/0001706946.json.gz": "06393d165200dd2615041ebb6e8bea34e9543f61",
    "data/fundamentals/companyfacts/0001769628.json.gz": "905630c50d0e3b54fb74b2398d254b59686cd075",
    "data/fundamentals/companyfacts/0001899287.json.gz": "dd5223e7e76a169402cf7b6257b6448aa3cde74a",
    "validation/2026-12-29-us-cash-scope63-0000008063.json": "cb9ae61b662c6e2d02586ce264705771995d2f80",
    "validation/2026-12-29-us-cash-scope63-0001034760.json": "cfb6f8f1462a86a85d4578a5f4c77ec957d8966d",
    "validation/2026-12-29-us-cash-scope63-0001041024.json": "bae498139251d7a9c8da421cfc042579e87e7c09",
    "validation/2026-12-29-us-cash-scope63-0001706946.json": "9dee1736695c8f3df0e4457834ab7880f7270c06",
    "validation/2026-12-29-us-cash-scope63-0001769628.json": "83b95d52f132730bdbd2ee2da12b6577eeafcfa3",
    "validation/2026-12-29-us-cash-scope63-0001899287.json": "38369b5f6cbb4888a714cbf823700ecf8d26c0c7",
    "validation/2026-12-29-us-q3-scope62-0000008063.json": "94d4cfbe9557ddd1f4ddf1fc1951ea51ba1fb562",
    "validation/2026-12-29-us-q3-scope62-0001034760.json": "c57697985c396d463b3cb19c606877ad5e76a47b",
    "validation/2026-12-29-us-q3-scope62-0001041024.json": "cd19c76515cd3daf891f475c59ff0af90486fe44",
    "validation/2026-12-29-us-q3-scope62-0001706946.json": "8f768b9c555cd7c8304e4c85e66c6da28dd19881",
    "validation/2026-12-29-us-q3-scope62-0001769628.json": "7ed4b8470f50f1c1c8b6adca5b165b306677a989",
    "validation/2026-12-29-us-q3-scope62-0001899287.json": "e4f1814f970a6e94b366b6a874ee2062b37b002e"
}
REV, CFO, PPE = "revenue", "operating_cash_flow", "capital_expenditure"
ROLES = (REV, "gross_profit", "operating_income", CFO, PPE,
         "investing_cash_flow", "financing_cash_flow")
METRICS = {"operating_cash_flow_margin": (CFO, REV),
           "cash_ppe_intensity": (PPE, REV),
           "cfo_less_cash_ppe_margin": (CFO, PPE, REV)}
CATALOG = dict(zip(METRICS, (
    "Signed operating cash flow / positive same-period revenue.",
    "Nonnegative cash PP&E purchases / positive same-period revenue.",
    "(Signed operating cash flow less nonnegative cash PP&E purchases) / positive same-period revenue.")))
CATALOG["bps"] = "10000 times current minus comparative ratio, equal days only. Signed changes permitted."


def require(condition, message):
    if not condition:
        raise ValueError(message)


def encode(data):
    return (json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    raw = (ROOT / path).read_bytes()
    require(hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest() == PINS[path], path)
    return json.loads(gzip.decompress(raw) if path.endswith(".gz") else raw), sha(raw)


def control(o, cache):
    if o["missing_reason"]:
        return None, o["missing_reason"]
    t = o["cache_tuple"]
    matches = [r for r in cache["fields"][o["role"]]
               if r.get("fy") == 2025 and r.get("fp") == "Q3"
               and all(r.get(k) == t[k] for k in ("start", "end", "taxonomy", "unit", "tag"))]
    if len(matches) != 1:
        return None, "missing_or_ambiguous_prior_vintage"
    old = matches[0]
    require(old["form"] == "10-Q" and old["end"] < old["filed"] < t["filed"]
            and old["accn"] and old["accn"] != t["accn"] and type(old["val"]) is int,
            "invalid control")
    return old, None if old["val"] == t["val"] else "prior_9m_changed_between_filings"


def verify(o, src, cache, prior):
    if o["cache_tuple"] is None:
        require(o["cik"] == src["cik"] and o["missing_reason"] and not o["canonical_eligible"]
                and not o["canonical_admitted"], "unexplained missing operand")
        return
    require(o["cik"] == src["cik"] == cache["cik"] and o["source_accession"] == src["accession"]
            and o["source_filing_date"] == src["official_filing_date"] == "2026-11-12"
            and o["period_start"] == ("2025-01-01" if prior else "2026-01-01")
            and not o["canonical_admitted"] and not o["canonical_eligible"], "identity")
    if o["missing_reason"]:
        return
    t = o["cache_tuple"]
    require(o["status"] == "source_exact_for_review" and cache["fields"][o["role"]].count(t) == 1
            and (t["accn"], t["filed"], t["form"], t["fy"], t["fp"], t["unit"], t["taxonomy"])
            == (src["accession"], src["official_filing_date"], "10-Q", 2026, "Q3", "USD", "us-gaap")
            and (t["start"], t["end"]) == (o["period_start"], o["period_end"])
            and type(t["val"]) is int, "cache tuple")
    w = o["original_fact_witness"]
    require(w["status"] == "retained_original_exact_fact_tuple_match"
            and not w["unsupported_same_key_occurrences"]
            and {Decimal(x["numeric_value"]) for x in w["occurrences"]} == {t["val"]}
            and o["placement"]["displayed_fact_id"] in {x["fact_id"] for x in w["occurrences"]
                                                        if not x["hidden"]}, "display witness")


def ratio(values):
    if values[-1] <= 0:
        return None, "nonpositive_revenue"
    return (Decimal(values[0]) - sum(values[1:-1])) / values[-1], None


def build_rows(obs, holds, src):
    rows = []
    for name, roles in METRICS.items():
        pair = []
        for prior in (False, True):
            points = [obs[k, prior] for k in roles]
            ids = [o["observation_id"] for o in points]
            reason = next((holds[i] for i in ids if holds[i]), None)
            value = None
            if not reason:
                value, reason = ratio([o["cache_tuple"]["val"] for o in points])
            pair.append((value, reason, ids))
        now, then = pair
        reason = now[1] or then[1]
        if not reason and obs[REV, False]["days"] != obs[REV, True]["days"]:
            reason = "unequal_duration"
        if not reason and any(obs[k, False]["cache_tuple"]["tag"] !=
                              obs[k, True]["cache_tuple"]["tag"] for k in roles):
            reason = "different_concept"
        pair.append((None if reason else (now[0] - then[0]) * 10000, reason, now[2] + then[2]))
        for index, (value, reason, ids) in enumerate(pair):
            r = obs[REV, index == 1]
            change = index == 2
            rows.append(dict(cik=src["cik"], metric=name + ("_yoy_bps" if change else ""),
                             period_start=r["period_start"], period_end=r["period_end"],
                             period_type="ytd", days=r["days"], currency="USD", unit="bps" if change else "ratio",
                             source_accession=src["accession"], source_filing_date=src["official_filing_date"],
                             formula_version=VERSION, formula=CATALOG[name] + (" " + CATALOG["bps"] if change else ""),
                             operand_ids=ids, value=None if reason else str(value), missing_reason=reason,
                             status="held" if reason else "source_exact_for_review",
                             source_type="actual_source_derived_nonproduction", independent_review="pending",
                             canonical_eligible=False, canonical_admitted=False))
    return rows


def panel(cik):
    income, ih = read(f"validation/2026-12-29-us-q3-scope62-{cik}.json")
    cash, ch = read(f"validation/2026-12-29-us-cash-scope63-{cik}.json")
    cache, digest = read(f"data/fundamentals/companyfacts/{cik}.json.gz")
    src = income["source"]
    require(src == cash["source"] and src["cik"] == cik and src["form"] == "10-Q"
            and income["cache_pin"]["sha256"] == cash["cache_pin"]["sha256"] == digest
            and income["archive_member_pin"] == cash["archive_member_pin"], "source mismatch")
    points = [(o, o["comparative"]) for o in income["observations"] if o["period_type"] == "ytd"]
    points += [(o, o["leg"] == "comparative") for o in cash["observations"]
               if o["leg"] in ("current", "comparative")]
    obs = {(o["role"], p): o for o, p in points}
    require(len(points) == 14 and set(obs) == {(k, p) for k in ROLES for p in (False, True)}, "coverage")
    controls, holds = {}, {}
    for o, prior in points:
        verify(o, src, cache, prior)
        end = ("2025-09-27" if cik == "0000008063" else "2025-09-30") if prior else src["filing_report_period"]
        require(o["period_end"] == end and o["days"] ==
                (date.fromisoformat(end) - date.fromisoformat(o["period_start"])).days + 1, "window")
        oid = o["observation_id"]
        require(oid not in holds, "duplicate operand")
        reason = o["missing_reason"]
        if prior:
            old, reason = control(o, cache)
            controls[oid] = dict(role=o["role"], normalized_control=old, missing_reason=reason,
                                 comparative=o["cache_tuple"])
        if not reason and o["role"] == PPE and o["cache_tuple"]["val"] < 0:
            reason = "negative_cash_ppe"
        holds[oid] = reason
    require(len({(v["normalized_control"]["accn"], v["normalized_control"]["filed"])
                 for v in controls.values() if v["normalized_control"]}) == 1, "mixed vintage")
    # Existing rows are referenced by hash, never re-emitted as new economics.
    review = []
    for m in income["metrics"] + cash["metrics"]:
        if m["period_type"] != "ytd":
            continue
        blocked = {i: holds[i] for i in m["operand_ids"] if holds[i]}
        status = "parent_held" if m["value"] is None else "exclude" if blocked else "no_new_veto"
        review.append(dict(row_sha256=sha(encode(m)), metric=m["metric"], period_end=m["period_end"],
                           disposition=status, blocked_operands=blocked, parent_reason=m["missing_reason"]))
    require(len(review) == len({r["row_sha256"] for r in review}) == 16, "parent coverage")
    return dict(cik=cik, source=src, cache_sha256=digest, income_sha256=ih, cash_sha256=ch,
                controls=controls, parent_screen=review, metrics=build_rows(obs, holds, src))


def build():
    with localcontext(Context(prec=50)):
        panels = [panel(Path(p).name[:10]) for p in PINS if p.endswith(".gz")]
    rows = [m for d in panels for m in d["metrics"]]
    require(len({(m["cik"], m["metric"], m["period_end"]) for m in rows}) == 54, "metric keys")
    return dict(version=VERSION, parent=PARENT, cache_revision=CACHE, pins=PINS, issuers=panels,
                catalog=CATALOG, as_of="2026-11-12", canonical_admitted=0, production_rows=0,
                limitations="Review only. CRWV PP&E includes capitalized internal-use software. "
                "2025 comparative from 2026 filing. Normalized controls do not authenticate prior originals. "
                "No market inputs, forecasts or ownership. Parent screen is a veto only.",
                metric_counts=Counter(m["missing_reason"] or "numeric" for m in rows),
                parent_counts=Counter(m["disposition"] for p in panels for m in p["parent_screen"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.parse_args().output.write_bytes(encode(build()))
