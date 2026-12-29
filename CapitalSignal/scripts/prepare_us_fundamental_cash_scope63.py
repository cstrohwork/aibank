"""Offline #227 cash statement extension. Use the same retained originals and cache paths as scope62."""
import argparse
import gzip
import json
import tarfile
from collections import Counter
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import prepare_us_fundamental_q3_scope62 as q

o, sem, need = q.o, q.sem, q.need
VERSION = "cs227-cash-63.1.0"
PREFIX = "2026-12-29-us-cash-scope63-"
CFO, PPE, FCF = q.y.CFO, q.y.PPE, q.y.FCF
TAGS = {CFO: q.y.TAGS[CFO], PPE: q.y.TAGS[PPE],
        "investing_cash_flow": "NetCashProvidedByUsedInInvestingActivities",
        "financing_cash_flow": "NetCashProvidedByUsedInFinancingActivities"}
LEGS = ("current", "comparative", "annual", "control")
CATALOG = {
    "growth": "9M current / same-filing prior 9M - 1, equal days, positive base and no sign change.",
    "fcf": "Signed operating cash flow less nonnegative PaymentsToAcquirePropertyPlantAndEquipment. "
           "CRWV includes capitalized internal-use software. No substitution of productive asset purchases.",
    "ttm": "FY2025 + current 9M - comparative 9M, separately for each component. Require a 365-day "
           "window and exact comparative equality to the prior Q3 vintage. No tolerance for rounding drift.",
    "limits": "Current and comparative checked against displayed cash statements. Conflicts held. FY and control are normalized "
              "cache only pending original review. No market inputs, valuation or forecasts.",
}
TABLES = {'0000008063': {'FY': ('0000008063-26-000021', '2026-02-26'),
                'Q3': ('0000008063-25-000086', '2025-11-06'),
                'caption': 'Consolidated Condensed Statements of Cash Flows',
                'labels': {'NetCashProvidedByUsedInFinancingActivities': 'Net Cash Used by Financing Activities',
                           'NetCashProvidedByUsedInInvestingActivities': 'Net Cash Used by Investing Activities',
                           'NetCashProvidedByUsedInOperatingActivities': 'Net Cash Provided by Operating Activities'},
                'sha': 'ef60229865708f3574e09e53695a279853cf008b52f4a779c7f35c4420e6e43d'},
 '0001034760': {'FY': ('0001654954-26-002749', '2026-03-25'),
                'Q3': ('0001654954-25-012988', '2025-11-13'),
                'caption': 'CONDENSED CONSOLIDATED STATEMENTS OF CASH FLOWS',
                'labels': {'NetCashProvidedByUsedInFinancingActivities': 'Net cash used in financing activities',
                           'NetCashProvidedByUsedInInvestingActivities': 'Net cash used in investing activities',
                           'NetCashProvidedByUsedInOperatingActivities': 'Net cash (used in) provided by operating '
                                                                         'activities',
                           'PaymentsToAcquirePropertyPlantAndEquipment': 'Purchases of property and equipment'},
                'sha': 'c363a5723cd9f8b3d0cf325e12668cc9ecbbb2e0a51a9790d13ed1e2e529c8bd'},
 '0001041024': {'FY': ('0001628280-26-021186', '2026-03-26'),
                'Q3': ('0001628280-25-051290', '2025-11-12'),
                'caption': 'UNAUDITED CONDENSED CONSOLIDATED STATEMENTS OF CASH FLOWS',
                'labels': {'NetCashProvidedByUsedInFinancingActivities': 'Net Cash (Used In) Provided By Financing '
                                                                         'Activities',
                           'NetCashProvidedByUsedInInvestingActivities': 'Net Cash Provided By (Used In) Investing '
                                                                         'Activities',
                           'NetCashProvidedByUsedInOperatingActivities': 'Net Cash Provided By (Used In) Operating '
                                                                         'Activities'},
                'sha': 'a067c12658f2a475762ff66db21fddff73596a73f69bb954228fb10192d75c02'},
 '0001706946': {'FY': ('0001706946-26-000019', '2026-03-30'),
                'Q3': ('0001706946-25-000150', '2025-11-13'),
                'caption': 'Condensed Consolidated Statements of Cash Flows',
                'labels': {'NetCashProvidedByUsedInFinancingActivities': 'Net cash provided by financing activities',
                           'NetCashProvidedByUsedInInvestingActivities': 'Net cash provided by investing activities',
                           'NetCashProvidedByUsedInOperatingActivities': 'Net cash used in operating activities',
                           'PaymentsToAcquirePropertyPlantAndEquipment': 'Capital expenditures'},
                'sha': '2929b79603ecd4b2d97bad3b38b868815e834261684dbce37be1df2333449700'},
 '0001769628': {'FY': ('0001769628-26-000104', '2026-03-02'),
                'Q3': ('0001769628-25-000062', '2025-11-13'),
                'caption': 'CONDENSED CONSOLIDATED STATEMENTS OF CASH FLOWS',
                'labels': {'NetCashProvidedByUsedInFinancingActivities': 'Net cash provided by financing activities',
                           'NetCashProvidedByUsedInInvestingActivities': 'Net cash used in investing activities',
                           'NetCashProvidedByUsedInOperatingActivities': 'Net cash provided by operating activities',
                           'PaymentsToAcquirePropertyPlantAndEquipment': 'Purchases of property and equipment, including '
                                                                         'capitalized internal-use software'},
                'sha': '0835c9745e36279a5262bbde91cfbcd316977d32d331e731f28d46a09985886e'},
 '0001899287': {'FY': ('0001899287-26-000015', '2026-03-06'),
                'Q3': ('0001628280-25-050308', '2025-11-06'),
                'caption': 'C ONDENSED C ONSOLIDATED S TATEMENTS OF C ASH F LOWS',
                'labels': {'NetCashProvidedByUsedInFinancingActivities': 'Net cash provided by financing activities',
                           'NetCashProvidedByUsedInInvestingActivities': 'Net cash used in investing activities',
                           'NetCashProvidedByUsedInOperatingActivities': 'Net cash used in operating activities',
                           'PaymentsToAcquirePropertyPlantAndEquipment': 'Purchase of property, plant and equipment'},
                'sha': 'c5ca3cd587d381e326aae801ee3e45003f4772981460cf2681f906aceeef4801'}}


def interval(cik, leg):
    need(leg in LEGS, "leg")
    if leg == "annual":
        return "2025-01-01", "2025-12-31", 365
    return q.interval(cik, "ytd", leg != "current")


def select(cache, cik, role, leg):
    need(cache["cik"] == cik, "issuer")
    original = leg in LEGS[:2]
    fp = "FY" if leg == "annual" else "Q3"
    acc, filed = (q.SOURCES[cik]["accession"], q.FILED) if original else TABLES[cik][fp]
    keys = ("start", "end", "accn", "filed", "fy", "fp", "form", "unit", "taxonomy", "tag")
    target = (*interval(cik, leg)[:2], acc, filed, 2026 if original else 2025, fp,
              "10-K" if fp == "FY" else "10-Q", "USD", "us-gaap", TAGS[role])
    hits = [r for r in cache["fields"][role] if tuple(r.get(k) for k in keys) == target]
    if TAGS[role] not in TABLES[cik]["labels"]:
        need(role == PPE and not hits, "unmapped_cash_ppe")
        return None
    need(len(hits) == 1, "unique_cash_fact")
    v = Decimal(str(hits[0]["val"]))
    need(v.is_finite() and (role != PPE or v >= 0), "amount_or_sign")
    return hits[0]


def verify(root, cik, r):
    spec = TABLES[cik]
    witness = o.fact_matches(root, dict(cik=cik, start_date=r["start"], end_date=r["end"],
                             taxonomy="us-gaap", unit="USD", tag=r["tag"], value=str(r["val"])))
    conflict = witness["status"] == "held_original_exact_context_value_conflict"
    if conflict:
        need((cik, r["tag"], r["end"]) == ("0001041024", TAGS[CFO], "2026-09-30"), "new_conflict")
    else:
        need(witness["status"] == sem.MATCH, cik+r["tag"]+witness["status"])
    placements = []
    for hit in witness["occurrences"]:
        nodes = root.xpath("//*[@id=$id]", id=hit["fact_id"])
        need(len(nodes) == 1, "unique_fact_id")
        node = nodes[0]
        table = next(node.iterancestors(sem.XHTML+"table"), None)
        if table is not None and o.digest(o.etree.tostring(table, encoding="utf-8", with_tail=False)) == spec["sha"]:
            placements.append(sem.exact_placement(root, node, spec, spec["labels"][r["tag"]]))
    need(len(placements) == 1, "unique_cash_placement")
    result = dict(placement=placements[0], original_fact_witness=witness, status="source_exact_for_review")
    if conflict:
        result.update(status="held", missing_reason=witness["status"])
    return result


def observe(root, cache, cik, role, leg):
    r = select(cache, cik, role, leg)
    start, end, days = interval(cik, leg)
    body = dict(cik=cik, role=role, leg=leg, period_start=start, period_end=end, days=days,
                cache_tuple=r, canonical_eligible=False, canonical_admitted=False,
                status="normalized_only", missing_reason=None)
    if r is None:
        body.update(status="held", missing_reason="no_exact_cash_ppe_cache_tuple")
    else:
        body.update(source_accession=r["accn"], source_filing_date=r["filed"])
        if leg in LEGS[:2]:
            body.update(**verify(root, cik, r))
    return dict(observation_id=o.sha(body), **body)


def compute(op, inputs, days):
    reason = next((f["missing_reason"] for f in inputs if f["missing_reason"]), None)
    if reason:
        return None, reason
    vals = [Decimal(str(f["cache_tuple"]["val"])) for f in inputs]
    if op == "fcf":
        return vals[0]-vals[1], None
    if op == "growth":
        if inputs[0]["days"] != inputs[1]["days"]:
            return None, "unequal_fiscal_duration_days"
        if len(vals) == 4:
            vals = [vals[0]-vals[2], vals[1]-vals[3]]
        return q.y.ratio(*vals, growth=True)
    need(op == "ttm", "operation")
    if days != 365:
        return None, "non_365_day_bridge"
    parts = []
    for i in range(0, len(vals), 4):
        amount, reason = q.y.bridge(*vals[i:i+4])
        if reason:
            return None, reason
        if inputs[i]["role"] == PPE and amount < 0:
            return None, "negative_ttm_payment"
        parts.append(amount)
    return parts[0]-sum(parts[1:]), None


def metrics(cik, observations):
    idx = {}
    for f in observations:
        body = dict(f)
        need(body.pop("observation_id") == o.sha(body) and body["cik"] == cik, "identity")
        role, leg = key = f["role"], f["leg"]
        need(key not in idx and role in TAGS, "duplicate_or_role")
        need(interval(cik, leg) == (f["period_start"], f["period_end"], f["days"]), "period")
        r = f["cache_tuple"]
        select(dict(cik=cik, fields={role: [r] if r else []}), cik, role, leg)
        need((r is None) == (f["missing_reason"] == "no_exact_cash_ppe_cache_tuple"), "missing")
        if r and leg in LEGS[:2]:
            status = f["original_fact_witness"]["status"]
            need((None if status == sem.MATCH else status) == f["missing_reason"], "source_status")
        idx[key] = f
    need(len(idx) == 16, "denominator")
    rows = []

    def emit(role, op, legs):
        roles = [CFO, PPE] if role == FCF else [role]
        facts = [idx[k, leg] for k in roles for leg in legs]
        start, end, days = interval(cik, legs[0])
        if op == "ttm":
            first = date.fromisoformat(interval(cik, "comparative")[1])+timedelta(days=1)
            start, days = first.isoformat(), (date.fromisoformat(end)-first).days+1
        value, reason = compute(op, facts, days)
        rows.append(dict(cik=cik, metric=role+("_yoy" if op == "growth" else ""),
                         period_type="ttm" if op == "ttm" else "ytd", period_start=start,
                         period_end=end, days=days, currency="USD", unit="ratio" if op == "growth" else "USD",
                         value=None if reason else str(value), missing_reason=reason,
                         status="held" if reason else ("normalized_bridge_for_review" if op == "ttm"
                                                       else "source_exact_for_review"),
                         source_accession=q.SOURCES[cik]["accession"], source_filing_date=q.FILED,
                         source_type="actual_source_derived_nonproduction", formula_version=VERSION,
                         formula=CATALOG[op]+(" "+CATALOG["fcf"] if role == FCF and op != "fcf" else ""),
                         operand_ids=[f["observation_id"] for f in facts], independent_review="pending",
                         canonical_eligible=False, canonical_admitted=False))

    for leg in LEGS[:2]:
        emit(FCF, "fcf", [leg])
    for role in (*TAGS, FCF):
        emit(role, "growth", LEGS[:2])
        emit(role, "ttm", LEGS)
    return rows


def panel(cik, inp, tar):
    spec = q.SOURCES[cik]
    raw_cache = (inp/(cik+".json.gz")).read_bytes()
    need(o.pin(raw_cache) == spec["cache"], "cache_pin")
    cache = json.loads(gzip.decompress(raw_cache))
    path = "history/raw/2026/"+cik+"/"+spec["accession"]+".txt.gz"
    hits = [m for m in tar.getmembers() if m.name == path]
    need(len(hits) == 1 and hits[0].isfile(), "member")
    member = tar.extractfile(hits[0]).read()
    need(o.digest(member) == spec["member"], "member_pin")
    root, meta = o.parse_archive(gzip.decompress(member), dict(
        accession=spec["accession"], cik=cik, form="10-Q", filing_date=q.FILED,
        sha256=spec["raw_sha"], raw_bytes=spec["size"]))
    need(meta["filing_report_period"] == q.interval(cik, "quarterly", False)[1], "report_period")
    obs = [observe(root, cache, cik, role, leg) for role in TAGS for leg in LEGS]
    return dict(schema_version=1, version=VERSION, cik=cik, catalog=CATALOG, source=meta,
                archive_member_pin=o.pin(member), archive_shard_sha256=q.SHARD, cache_pin=spec["cache"],
                cache_source=cache["source_url"], cache_source_sha256=cache["source_sha256"],
                observations=obs, metrics=metrics(cik, obs), canonical_admitted=0)


def build(inp, shards, out):
    need(not out.exists(), "immutable_output")
    path = shards/(q.SHARD+".tar")
    need(o.digest(path.read_bytes()) == q.SHARD, "shard_pin")
    with tarfile.open(path, "r:") as tar:
        panels = [panel(cik, inp, tar) for cik in TABLES]
    facts = [f for p in panels for f in p["observations"]]
    rows = [r for p in panels for r in p["metrics"]]
    need(len({f["observation_id"] for f in facts}) == len(facts) == 96, "facts")
    need(len({(r["cik"], r["metric"], r["period_type"], r["period_start"]) for r in rows})
         == len(rows) == 72, "metrics")
    out.mkdir()
    pins = [o.write(out/(PREFIX+p["cik"]+".json"), p) for p in panels]
    holds = Counter(r["missing_reason"] for r in rows if r["missing_reason"])
    return o.write(out/(PREFIX+"receipt.json"), dict(
        schema_version=1, version=VERSION, panels=pins, catalog=CATALOG,
        parent="b744c8454db08ca9c93675d3f6eb282f05445b6e", lease=[8201832131,8201832438,8201832797],
        retained_asset="https://github.com/cstrohwork/aibank/releases/download/sec-history-raw-2026-11-13/sec-8e403f57947d9987cee7889d.tar",
        archive_shard_sha256=q.SHARD, cache_directory="CapitalSignal/data/fundamentals/companyfacts",
        source_cache_commit="629ad64fe87d96f67a703205ab415610575d4c6e", original_documents=len(panels),
        observation_slots=len(facts), observations=Counter(f["status"] for f in facts),
        original_occurrences=sum(len(f["original_fact_witness"]["occurrences"]) for f in facts if "placement" in f),
        metric_slots=len(rows), numeric=len(rows)-sum(holds.values()), held=sum(holds.values()),
        hold_reasons=holds, metrics=Counter(r["status"] for r in rows), canonical_admitted=0, production_rows=0))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("input", "shards", "output"):
        parser.add_argument("--"+arg, type=Path, required=True)
    args = parser.parse_args()
    print(build(args.input, args.shards, args.output))
