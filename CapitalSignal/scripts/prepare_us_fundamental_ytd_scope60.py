"""#227 offline Dec22 YTD witnesses and review-only fiscal bridges for #84."""
import argparse
import gzip
import json
import tarfile
import sys
from decimal import Decimal, localcontext
from pathlib import Path

# Scopes 52 and 54 are shared under repository-root scripts.
sys.path.insert(1, str(Path(__file__).resolve().parents[2]/"scripts"))
import prepare_us_fundamental_current_original_scope55 as q
from prepare_us_fundamental_retained_original_context_scope52 import (
    digest, need, pin, sha, write, parse_archive, fact_matches, decimal_ix,
)

VERSION = "cs227-ytd-60.1.0"
PREFIX = "2026-12-29-us-ytd-scope60-"
KMX, PAYX = "0001170010", "0000723531"
REV, CFO, PPE = "revenue", "operating_cash_flow", "capital_expenditure"
FCF = "cfo_less_cash_ppe"
TAGS = {REV: "Revenues", CFO: "NetCashProvidedByUsedInOperatingActivities",
        PPE: "PaymentsToAcquirePropertyPlantAndEquipment"}
CASH = {
    KMX: dict(sha="56bafd345be43ee3e1715683e2a7b24427f315dddcb9820d6b430e3de8c643cb",
              caption="Consolidated Statements of Cash Flows"),
    PAYX: dict(sha="3a690148d16008970c2aca8420366a975cf2bb9f4b4d535f2f8cb337f5d60282",
               caption="CONSOLIDATED STATEMENTS OF CASH FLOWS (UNAUDITED)"),
}
DISPLAY = {
    KMX: {
        REV: (q.TABLES["kmx"], q.KMX[REV][1], "f-58", "f-60"),
        CFO: (CASH[KMX], "NET CASH PROVIDED BY OPERATING ACTIVITIES", "f-310", "f-311"),
        PPE: (CASH[KMX], "Capital expenditures", "f-312", "f-313"),
    },
    PAYX: {
        REV: (q.TABLES["payx"], "Total revenue", "F_d928c1c7-cbfa-4b20-9aa4-f18203a20515",
              "F_262c98e0-662c-470f-b09c-390f0d547c00"),
        CFO: (CASH[PAYX], "Net cash provided by operating activities",
              "F_e2654310-6294-4ce4-85fb-6690138d4f3f", "F_1a361481-e8b8-4095-a60a-4965004aa822"),
        PPE: (CASH[PAYX], "Purchases of property and equipment",
              "F_b854d61c-f763-4bed-909a-b4fca3fb64ce", "F_cb749247-fa24-475a-8f27-b59bd4065063"),
    },
}
CATALOG = {
    "yoy": "Same 10-Q current YTD / corresponding prior YTD - 1. No annualization.",
    FCF: "Operating cash flow less positive cash payments for PP&E only. No broader FCF claim.",
    "margin": "Signed numerator / same period consolidated Revenues, positive denominator.",
    "ttm": "FY26 + current FY27 YTD - comparative FY26 YTD. Prior FY26 10-Q is an equality control only.",
    "limits": "Original placement verified only for Dec22 YTD pair. Earlier 10-Q and 10-K normalized only. "
              "TTM candidates require original-role and restatement review. No price or forecast inputs.",
}


def periods(cik):
    s = q.SOURCES[cik]
    if cik == KMX:
        start, close = "-03-01", "2026-02-28"
        annual = ("0001170010-26-000021", "2026-04-15")
        control = ("0001170010-25-000131", "2025-12-23")
    else:
        start, close = "-06-01", "2026-05-31"
        annual = ("0001193125-26-307785", "2026-07-17")
        control = ("0001193125-25-328698", "2025-12-22")
    current = (s["accession"], "2026-12-22")
    fp = s["fiscal_quarter"]
    return {
        "now": ("2026"+start, "2026-11-30", *current, 2027, fp, "10-Q"),
        "then": ("2025"+start, "2025-11-30", *current, 2027, fp, "10-Q"),
        "annual": ("2025"+start, close, *annual, 2026, "FY", "10-K"),
        "control": ("2025"+start, "2025-11-30", *control, 2026, fp, "10-Q"),
    }


def select(cache, cik, role, leg):
    need(cache["cik"] == cik, "issuer")
    spec = periods(cik)[leg]
    keys = ("start", "end", "accn", "filed", "fy", "fp", "form", "taxonomy", "tag", "unit")
    hits = [r for r in cache["fields"][role] if tuple(r.get(k) for k in keys)
            == (*spec, "us-gaap", TAGS[role], "USD")]
    need(len(hits) == 1, "unique_pinned_fiscal_tuple")
    value = Decimal(str(hits[0]["val"]))
    need(value.is_finite() and (role != PPE or value >= 0), "invalid_value_or_payment_sign")
    return hits[0]


def witness(root, cik, role, leg, r):
    table, label, now, then = DISPLAY[cik][role]
    fid = now if leg == "now" else then
    nodes = root.xpath("//*[@id=$id]", id=fid)
    need(len(nodes) == 1, "unique_display_id")
    n = nodes[0]
    placement = q.sem.exact_placement(root, n, table, label)
    f = dict(cik=cik, taxonomy=r["taxonomy"], tag=r["tag"], unit=r["unit"],
             accession=r["accn"], filed=r["filed"], form=r["form"],
             start_date=r["start"], end_date=r["end"], value=str(r["val"]))
    w = fact_matches(root, f)
    need(w["status"] == q.sem.MATCH and fid in {x["fact_id"] for x in w["occurrences"]}
         and decimal_ix(n)[0] == Decimal(f["value"]), "display_cache_parity")
    return dict(placement=placement, original_fact_witness=w, source_fact=f)


def ratio(a, b, growth=False):
    if b == 0:
        return None, "zero_base"
    if growth and a*b < 0:
        return None, "sign_change"
    if b < 0:
        return None, "negative_base"
    with localcontext() as ctx:
        ctx.prec = 50
        return a/b - int(growth), None


def bridge(now, then, annual, control):
    if then != control:
        return None, "prior_ytd_vintage_disagreement"
    return annual + now - then, None


def metrics(cik, obs):
    rows = []
    amounts = {}
    for role in TAGS:
        for leg in periods(cik):
            o = obs[role, leg]
            amounts[role, leg] = Decimal(str(o["cache_tuple"]["val"])), None, [o["observation_id"]]

    def emit(name, leg, result, formula, unit="USD"):
        value, reason, ids = result
        start, end = (("2025-12-01", "2026-11-30") if leg == "ttm"
                      else periods(cik)[leg][:2])
        rows.append(dict(cik=cik, metric=name, period_type="ttm" if leg == "ttm" else "ytd",
                         period_start=start, period_end=end, currency="USD", unit=unit,
                         value=None if reason else str(value), missing_reason=reason,
                         status="held" if reason else ("normalized_bridge_for_review" if leg == "ttm"
                                                       else "source_exact_for_review"),
                         source_type="actual_source_derived_nonproduction",
                         source_accession=q.SOURCES[cik]["accession"], source_filing_date="2026-12-22",
                         formula_version=VERSION, formula=formula, operand_ids=ids,
                         independent_review="pending", canonical_eligible=False, canonical_admitted=False))

    def combine(a, b, fn):
        reason = a[1] or b[1]
        v, reason = (None, reason) if reason else fn(a[0], b[0])
        return v, reason, a[2]+b[2]

    for role in TAGS:
        parts = [amounts[role, k] for k in ("now", "then", "annual", "control")]
        v, reason = bridge(*(p[0] for p in parts))
        if role == PPE and not reason and parts[2][0] < parts[1][0]:
            v, reason = None, "negative_implied_ppe_tail"
        amounts[role, "ttm"] = v, reason, [p[2][0] for p in parts]
        emit(role, "ttm", amounts[role, "ttm"], CATALOG["ttm"])

    for k in ("now", "then", "ttm"):
        amounts[FCF, k] = combine(amounts[CFO, k], amounts[PPE, k], lambda a, b: (a-b, None))
        basis = CATALOG["ttm"]+" " if k == "ttm" else ""
        emit(FCF, k, amounts[FCF, k], basis+CATALOG[FCF])
        for role in (CFO, FCF):
            emit(role+"_margin", k, combine(amounts[role, k], amounts[REV, k], ratio),
                 basis+CATALOG["margin"], "ratio")
    for role in (*TAGS, FCF):
        emit(role+"_yoy", "now", combine(amounts[role, "now"], amounts[role, "then"],
                                         lambda a, b: ratio(a, b, True)), CATALOG["yoy"], "ratio")
    return rows


def panel(cik, inp, shards, ledger):
    s = q.SOURCES[cik]
    a = s["accession"]
    record = ledger[a]
    need((record["cik"], record["form"], record["filing_date"], record["status"],
          record["release_asset_sha256"]) == (cik, "10-Q", "2026-12-22", "archived", s["shard"]), "ledger")
    path = shards/(s["shard"]+".tar")
    need(digest(path.read_bytes()) == s["shard"], "shard")
    b = (inp/(a+".txt.gz")).read_bytes()
    need(digest(b) == s["member"] and len(b) == record["archive_bytes"], "member")
    with tarfile.open(path, "r:") as t:
        members = [x for x in t.getmembers() if x.name == record["raw_file"]]
        need(len(members) == 1 and t.extractfile(members[0]).read() == b, "archive_parity")
    root, meta = parse_archive(gzip.decompress(b), record)
    need(meta["filing_report_period"] == "2026-11-30", "report_date")
    raw = (inp/(cik+".json.gz")).read_bytes()
    cp = q.pin_match(raw, s["cache"])
    cache = json.loads(gzip.decompress(raw))
    obs = {}
    for role in TAGS:
        for leg in periods(cik):
            r = select(cache, cik, role, leg)
            item = dict(cik=cik, role=role, leg=leg, cache_tuple=r, canonical_eligible=False)
            if leg in ("now", "then"):
                item.update(witness(root, cik, role, leg, r), status="source_exact_for_review")
            else:
                item.update(status="normalized_only_original_review_pending")
            obs[role, leg] = dict(observation_id=sha(item), **item)
    return dict(schema_version=1, version=VERSION, cik=cik, catalog=CATALOG, source=meta,
                archive_member_pin=pin(b), archive_shard_sha256=s["shard"], cache_pin=cp,
                cache_source=cache["source_url"], cache_source_sha256=cache["source_sha256"],
                observations=list(obs.values()), metrics=metrics(cik, obs), canonical_admitted=0)


def build(inp, shards, ledger, out):
    need(not out.exists(), "immutable_output")
    raw = ledger.read_bytes()
    lp = q.pin_match(raw, q.LEDGER)
    records = json.loads(gzip.decompress(raw))
    panels = [panel(cik, inp, shards, records) for cik in (KMX, PAYX)]
    rows = [r for p in panels for r in p["metrics"]]
    need(len(rows) == 32, "metric_denominator")
    out.mkdir()
    pins = [write(out/(PREFIX+p["cik"]+".json"), p) for p in panels]
    return write(out/(PREFIX+"receipt.json"), dict(
        schema_version=1, version=VERSION, panels=pins, ledger_pin=lp, catalog=CATALOG,
        parent="8e0704cea774e59b67daab8b6e9abcab26774475", lease=[8197158314,8197158679,8197159053],
        source_cache_commit=q.CACHE, source_cache_tree=q.TREE, original_documents=2,
        normalized_tuples=24, original_verified=12, earlier_normalized_only=12,
        metric_slots=len(rows), numeric=sum(r["value"] is not None for r in rows),
        held=sum(r["value"] is None for r in rows), canonical_admitted=0, production_rows=0))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("input", "shards", "ledger", "output"):
        parser.add_argument("--"+key, required=True, type=Path)
    args = parser.parse_args()
    print(build(args.input, args.shards, args.ledger, args.output))
