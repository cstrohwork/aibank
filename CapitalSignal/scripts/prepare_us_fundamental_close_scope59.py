"""#227 retained instant operands and expected outcomes for #84. No serving code."""
import argparse
import json
from collections import Counter
from decimal import Decimal, localcontext
from pathlib import Path

import prepare_us_fundamental_returns_scope58 as parent

o, need, bs = parent.o, parent.need, parent.bs
P = "2026-12-29-us-close-scope59-"
PIN = "a818fbfe04b3221ed870b5e3bb196cd1c8dd6a0e07bc4e6b0f42c2478881d694"
SHARES = "shares_outstanding"
HELD = "held_share_precision_or_visibility"
INPUTS = {
    "stockholders_equity_per_close_share": ["equity"],
    "cash_and_equivalents_per_close_share": ["cash_and_equivalents"],
    "working_capital_per_close_share": ["current_assets", "current_liabilities"],
}
FIELDS = {SHARES, *(k for roles in INPUTS.values() for k in roles)}
CATALOG = dict(version="cs227-close-1.0.0", numerators=INPUTS,
               formula="First numerator less second if specified, divided by exact positive common shares outstanding at same fiscal close.",
               precision="Decimal 34 significant digits, half even. Retain numerator sign.",
               scope="As filed USD. Stockholders equity is not adjusted for preferred claims. No price, split adjustment, valuation or interperiod comparison.",
               vintage="Single 10-K as of official filing date. Cover shares apply only to their distinct date.",
               expectations="Exact-end after vintage and concept resolution. Preserve raw rows. Never substitute an older, cover, alternate or weighted-average row for a hold.")


def authenticated(folder, prefix, digest):
    raw = (folder/(prefix+"receipt.json")).read_bytes()
    need(o.digest(raw) == digest, "receipt")
    panels = {}
    for pin in json.loads(raw)["panels"]:
        data = (folder/pin["path"]).read_bytes()
        need(o.pin(data) == {k:v for k,v in pin.items() if k != "path"}, "panel")
        panel = json.loads(data)
        panels[panel["source"]["cik"]] = panel
    need(set(panels) == {bs.A, bs.C}, "issuers")
    return panels


def vector(meta, witness, fact, raw, alternate):
    """Use an authenticated original observation as the oracle, not the raw tag order."""
    role = witness["role"]
    field = SHARES if role == "cover_shares" else role
    end = fact["end_date"]
    need((fact["metric"], fact["accession"], fact["filed"], fact["cik"], fact["start_date"]) ==
         (field, meta["accession"], meta["official_filing_date"], meta["cik"], ""), "identity")
    need(fact["unit"] == ("shares" if field == SHARES else "USD"), "unit")
    candidates = [r for r in raw if r["metric"] == field and r["end_date"] == end]
    need(all(r["cik"] == meta["cik"] and not r["start_date"] and r["unit"] == fact["unit"]
             for r in candidates), "context")
    latest = max(r["filed"] for r in candidates)
    current = [r for r in candidates if r["filed"] == latest]
    need(Counter(map(o.sha, current)) == Counter(map(o.sha, [fact]+alternate)), "latest_set")
    need(not alternate or (field == "equity" and fact["tag"] == "StockholdersEquity"
         and all(x["accession"] == fact["accession"] and
                 x["tag"] == "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"
                 for x in alternate)), "alternate_role")
    reason = None
    if field == SHARES:
        cover = role == "cover_shares"
        need((fact["taxonomy"], fact["tag"]) == (("dei", "EntityCommonStockSharesOutstanding")
             if cover else ("us-gaap", "CommonStockSharesOutstanding")), "share_concept")
        need((end > meta["filing_report_period"]) == cover and end <= latest, "cover_date")
        evidence = witness["occurrences"]
        need(evidence and fact["value"] > 0, "shares")
        if any(x["hidden"] or x["decimals"] != "0" for x in evidence):
            reason = HELD
    need(witness["status"] == (reason or "source_exact_for_review"), "precision_disagreement")
    return dict(role=role, observation_id=witness["observation_id"], period_end=end, asof=latest,
                raw_preferred=fact, excluded_for_role=alternate,
                earlier_raw=sorted((r for r in candidates if r["filed"] < latest), key=o.stable),
                precision_evidence=witness["occurrences"] if field == SHARES else None,
                expected_value=None if reason else fact["value"], missing_reason=reason,
                expected_ambiguous=bool(reason), canonical_admitted=False)


def derive(meta, end, cases):
    rows = []
    for metric, roles in INPUTS.items():
        operands = [cases[k, end] for k in roles+[SHARES]]
        for role, case in zip(roles+[SHARES], operands):
            f = case["raw_preferred"]
            need((case["role"], f["cik"], f["end_date"], f["accession"], f["filed"]) ==
                 (role, meta["cik"], end, meta["accession"], meta["official_filing_date"]), "unaligned")
            need(case["expected_value"] == (None if case["missing_reason"] else f["value"]), "leak")
        reason = next((x["missing_reason"] for x in operands if x["missing_reason"]), None)
        result = None
        if not reason:
            with localcontext() as ctx:
                ctx.prec, ctx.rounding = 34, "ROUND_HALF_EVEN"
                first, *other, shares = [Decimal(str(x["expected_value"])) for x in operands]
                need(shares > 0, "nonpositive")
                result = str((first-sum(other))/shares)
        rows.append(dict(metric=metric, cik=meta["cik"], period_end=end, period_type="instant",
                         currency="USD", unit="USD/shares", value=result, missing_reason=reason,
                         status="held" if reason else "source_exact_for_review",
                         operand_ids=[x["observation_id"] for x in operands],
                         source_type="reported_actual_derived", source_accession=meta["accession"],
                         source_filing_date=meta["official_filing_date"], formula_version=CATALOG["version"],
                         share_basis="as_filed_fiscal_close", valuation_eligible=False,
                         independent_review="pending", canonical_admitted=False))
    return rows


def assemble(panel, instant, captured):
    meta = panel["source"]
    need(meta == instant["source"], "vintage")
    raw = [dict(zip(parent.COLUMNS, row)) for row in captured.elements() if row[1] in FIELDS]
    mapped = {x["observation_id"]: x["fact"] for x in panel["fact_candidates"]}
    mapped.update({x["observation_id"]: x["excluded_tuple"] for x in panel["blocked"]
                   if x["reason"] == HELD})
    cases = {}
    for w in instant["source_facts"]:
        if w["role"] not in FIELDS | {"cover_shares"}:
            continue
        f = mapped[w["observation_id"]]
        key = w["role"], f["end_date"]
        need(key not in cases, "duplicate_role")
        alt = [x["excluded_tuple"] for x in panel["blocked"] if
               x["reason"] == "excluded_for_balance_sheet_equity_only" and key == ("equity", x["excluded_tuple"]["end_date"])]
        cases[key] = vector(meta, w, f, raw, alt)
    ends = [p[1] for p in parent.fy.SOURCES[meta["cik"]]["periods"][:2]]
    need(len(cases) == 11 and sum(k[0] == "cover_shares" for k in cases) == 1, "coverage")
    return dict(schema_version=1, source=meta, source_cache_pin=panel["source_cache_pin"],
                archive_member_pin=panel["archive_member_pin"], instant_cases=list(cases.values()),
                derived_rows=[r for end in ends for r in derive(meta, end, cases)],
                canonical_admitted=0, independent_review="pending")


def build(args):
    need(not args.output.exists(), "immutable")
    folder = Path(__file__).resolve().parents[1]/"validation"
    prev = authenticated(folder, parent.P, PIN)
    instant = authenticated(folder, bs.P, parent.RECEIPTS[bs.P])
    batch = {}
    for cik, panel in prev.items():
        path = args.input/(cik+".json.gz")
        bs.sem.pin_match(path.read_bytes(), parent.fy.SOURCES[cik]["cache"])
        a, b = [parent.capture(p, pin, path) for p, pin in
                zip((args.main, args.candidate), parent.PRODUCERS.values())]
        need(a == b, "capture_drift")
        batch[cik] = assemble(panel, instant[cik], a)
    cases = [x for panel in batch.values() for x in panel["instant_cases"]]
    rows = [x for panel in batch.values() for x in panel["derived_rows"]]
    counts = dict(instant_cases=len(cases), held=sum(x["expected_ambiguous"] for x in cases),
                  older=sum(len(x["earlier_raw"]) for x in cases),
                  alternate=sum(len(x["excluded_for_role"]) for x in cases),
                  numeric=sum(r["value"] is not None for r in rows), nulls=sum(r["value"] is None for r in rows))
    need(counts == dict(instant_cases=22, held=2, older=44, alternate=2, numeric=6, nulls=6), str(counts))
    args.output.mkdir()
    pins = [o.write(args.output/(P+cik+".json"), v) for cik,v in batch.items()]
    return o.write(args.output/(P+"receipt.json"), dict(schema_version=1, panels=pins, counts=counts,
        metric_denominator=len(rows), raw_denominator=68, catalog=CATALOG,
        parent="054bb3daac98b31953b55be297b7fe0ef19a969e", main="43c737d47b0748dedf802dccf5557e22d250623c",
        registry="a3eac47b596fc0e1ce02fe2d4d13abfea18d7257", lease=[8195520882,8195521260,8195521662],
        receipt_sha256={parent.P:PIN, bs.P:parent.RECEIPTS[bs.P]}, source_cache_commit=parent.fy.CACHE,
        producer_git_blobs=parent.PRODUCERS, validation="Expected vectors only. No SQL or serving execution.",
        production_rows=0, canonical_admitted=0, independent_review="pending", scope_remaining=0))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for name in ("input", "main", "candidate", "output"):
        parser.add_argument("--"+name, type=Path, required=True)
    print(build(parser.parse_args()))
