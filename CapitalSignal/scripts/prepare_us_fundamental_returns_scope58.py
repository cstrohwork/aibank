"""Cache-only #227 cross-statement handoff. Capture parameters, never execute SQL."""
import argparse
import ast
import gzip
import hashlib
import math
import json
import tempfile
from collections import Counter
from decimal import Decimal, localcontext
from pathlib import Path
from types import SimpleNamespace

import prepare_us_fundamental_instant_scope57 as bs

fy, o, need = bs.fy, bs.o, bs.need
P = "2026-12-29-us-returns-scope58-"
PARENT = "bb3f4ac956a0a11b743ea7011666ea7e39f68c29"
PRODUCERS = {
    "9fc8d71bc489ed27369e9370f82ba0c884c91739": "9695026ab1c2b0fc12e259d93bd4f21c33508e2d",
    "6fa4fa6405a6ffefe6b027f1f71441bc44b76523": "fe9193ca50595f4d92bb308643b7f9b614dc6ecb",
}
RECEIPTS = {fy.P: "21f557cd0a2660b03757bc373c54ea804dcf4fdea1c410651b167d73c494e5f8",
            bs.P: "408084d331bd60f3a134ecbb6cbdbd6a0b5f0267c5c9b8f47a7deb11b1266a57"}
COLUMNS = ("cik metric taxonomy tag unit start_date end_date filed accession form "
           "fiscal_year fiscal_period frame value source_url").split()
RETURNS = {"return_on_average_assets": ("net_income", "assets"),
           "return_on_average_stockholders_equity": ("net_income", "equity"),
           "asset_turnover": ("revenue", "assets"),
           "operating_cash_flow_to_average_assets": ("operating_cash_flow", "assets")}
CATALOG = dict(version="cs227-returns-1.0.0", operands=RETURNS,
               returns="Signed annual flow / arithmetic mean of strictly positive opening and closing balances",
               changes="10000 * (current signed annual margin - prior signed annual margin), revenue > 0",
               precision="Decimal 34 significant digits, half even; no annualization",
               scope="One 10-K vintage per issuer, consolidated, retrospective at official filing date. No point-in-time backfill.",
               share_basis="As filed only. No price, class or split match. No valuation or forward inference.")


class Capture:
    """Fresh-cache parameter sink only. No database, no row acceptance test."""
    def __init__(self):
        self.rows = Counter()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, sql, args):
        if sql.startswith("SELECT kind,sha256"):
            return []
        if sql.startswith("INSERT OR IGNORE INTO fact VALUES"):
            need(len(args) == len(COLUMNS), "arity")
            self.rows[args] += 1
        return SimpleNamespace(rowcount=0, fetchone=lambda: None)


def capture(path, pin, cache):
    raw = path.read_bytes()
    need(o.pin(raw)["git_blob"] == pin, "unrecognized_producer")
    need(o.digest(raw) in {
        "e1c9be80a0562f1683fdc5345f03a0e97c8364effd3b42b3415b9595e525ef76",
        "9b4f8d4a8a78e230b1cd7e4ae8af32339e5f1bb274ea6bc96197956d3e5989c5",
    }, "producer_sha256")
    # Isolate the two exact function bodies. Do not import CLI or serving dependencies.
    tree = ast.parse(raw)
    schema, = [ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
               and getattr(n.targets[0], "id", None) == "SCHEMA"]
    tree.body = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in ("read", "ingest")]
    need(len(tree.body) == 2, "producer_functions")
    scope = dict(gzip=gzip, json=json, hashlib=hashlib, math=math, SCHEMA=schema)
    exec(compile(tree, str(path), "exec"), scope)
    ddl = scope["SCHEMA"].split("CREATE TABLE IF NOT EXISTS fact (")[1].split("PRIMARY KEY")[0]
    need([s.split()[0] for s in ddl.split(",") if s.strip()] == COLUMNS, "schema_drift")
    sink = Capture()
    scope["ingest"](sink, cache)
    return sink.rows


def project(cik, field, p, captured):
    t = (cik, field, p["taxonomy"], p["tag"], p["unit"], p.get("start") or "",
         p["end"], p["filed"], p["accn"], p["form"], p.get("fy"), p.get("fp"),
         p.get("frame") or "", p["val"], f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json")
    need(captured[t] == 1, "missing_or_duplicate_tuple")
    need(Decimal.from_float(float(p["val"])) == Decimal(str(p["val"])), "lossy_real")
    return dict(zip(COLUMNS, t))


def split_facts(meta, duration, instant, captured):
    mapped, blocked, seen = [], [], set()
    for x in duration["source_facts"] + instant["source_facts"]:
        f, key = x["source_fact"], x["observation_id"]
        need(key not in seen and key == o.sha({k: v for k, v in x.items() if k != "observation_id"}),
             "duplicate_or_mutated")
        seen.add(key)
        need((f["cik"], f["accession"], f["filed"], f["form"]) ==
             (meta["cik"], meta["accession"], meta["official_filing_date"], "10-K"), "vintage")
        hits = x["cache_matches"]
        item = dict(observation_id=key, role=x["role"], canonical_admitted=False)
        if not hits:
            blocked.append(dict(item, fact=None, reason="original_only_no_normalized_tuple", source_fact=f))
            continue
        field = x.get("cache_field") or ("shares_outstanding" if x["role"] == "cover_shares" else x["role"])
        need(len(hits) == 1, "ambiguous")
        row = project(meta["cik"], field, hits[0], captured)
        need(all(row[k] == (f[k] or "") for k in
                 ("taxonomy", "tag", "unit", "start_date", "end_date", "filed", "accession", "form"))
             and Decimal(str(row["value"])) == Decimal(f["value"]), "source_mismatch")
        if x["status"] != "source_exact_for_review":
            blocked.append(dict(item, fact=None, reason=x["status"], excluded_tuple=row))
        else:
            mapped.append(dict(item, fact=row))
    for x in instant["excluded_alternate_equity_cache_rows"]:
        row = project(meta["cik"], "equity", x["cache_row"], captured)
        blocked.append(dict(fact=None, excluded_tuple=row, reason=x["status"], fact_id=x["fact_id"],
                            residual_usd=x["residual_if_substituted_usd"], canonical_admitted=False))
    need(len({o.sha(x["fact"]) for x in mapped}) == len(mapped), "duplicate_map")
    return mapped, blocked


def ratio(flow, opening, closing):
    if opening is None:
        return None, "opening_close_absent_from_same_filing_panel"
    if min(opening, closing) <= 0:
        return None, "nonpositive_balance"
    return flow * 2 / (opening + closing), None


def change(n, sales, old_n, old_sales):
    if min(sales, old_sales) <= 0:
        return None, "nonpositive_revenue"
    return (n / sales - old_n / old_sales) * 10000, None


def metrics(meta, mapped, periods):
    current, prior = periods
    need(fy.fiscal_pair(current, prior) and current[1] == meta["filing_report_period"], "period")
    idx = {}
    for x in mapped:
        t = x["fact"]
        key = x["role"], t["start_date"], t["end_date"]
        need(key not in idx, "nonunique_role")
        idx[key] = x

    def get(role, start, end):
        x = idx.get((role, start, end))
        if x:
            t = x["fact"]
            need((t["cik"], t["accession"], t["filed"], t["unit"]) ==
                 (meta["cik"], meta["accession"], meta["official_filing_date"], "USD"), "cross_scope")
        return x

    def number(x):
        return Decimal(str(x["fact"]["value"])) if x else None

    rows = []

    def emit(name, period, unit, inputs, result, opening_date=None):
        value, reason = result
        rows.append(dict(cik=meta["cik"], metric=name, period_start=period[0], period_end=period[1],
                         period_type="annual", opening_date=opening_date,
                         prior_period=list(prior) if unit == "bps" else None,
                         operand_ids=[x["observation_id"] if x else None for x in inputs],
                         value=str(value) if value is not None else None, missing_reason=reason,
                         status="held" if reason else "source_exact_for_review",
                         currency="USD", unit=unit, source_type="reported_actual_derived",
                         source_accession=meta["accession"], source_filing_date=meta["official_filing_date"],
                         formula_version=CATALOG["version"], canonical_admitted=False,
                         independent_review="pending", valuation_eligible=False))

    with localcontext() as ctx:
        ctx.prec = 34
        ctx.rounding = "ROUND_HALF_EVEN"
        for period in periods:
            opening = (fy.dt.date.fromisoformat(period[0]) - fy.dt.timedelta(days=1)).isoformat()
            for name, (flow, stock) in RETURNS.items():
                inputs = [get(flow, *period), get(stock, "", opening), get(stock, "", period[1])]
                need(inputs[0] and inputs[2], "missing_required")
                emit(name, period, "times" if name == "asset_turnover" else "ratio", inputs,
                     ratio(*map(number, inputs)), opening)
        for role in ("net_income", "operating_income", "operating_cash_flow"):
            inputs = [get(k, *p) for p in periods for k in (role, "revenue")]
            need(all(inputs), "missing_margin")
            emit(role+"_margin_change", current, "bps", inputs, change(*map(number, inputs)))
    return rows


def authenticate(args, folder):
    fy.build(args.input, args.ledger, folder/"duration", args.shards)
    bs.build(args.input, args.ledger, args.shards, folder/"instant")
    panels = {}
    for prefix, sub in zip((fy.P, bs.P), ("duration", "instant")):
        path = folder/sub/(prefix+"receipt.json")
        need(o.digest(path.read_bytes()) == RECEIPTS[prefix], "receipt_drift")
        for pin in json.loads(path.read_bytes())["panels"]:
            b = (folder/sub/pin["path"]).read_bytes()
            need(dict(path=pin["path"], **o.pin(b)) == pin, "panel_pin")
            panels[pin["path"]] = json.loads(b)
    return panels


def build(args):
    need(not args.output.exists(), "immutable")
    with tempfile.TemporaryDirectory() as tmp:
        panels = authenticate(args, Path(tmp))
    batch, count = {}, Counter()
    for cik, s in fy.SOURCES.items():
        a, b = [panels[p+cik+".json"] for p in (fy.P, bs.P)]
        need(all(a[k] == b[k] for k in ("source", "source_cache_pin", "archive_member_pin")), "lineage")
        cache = args.input/(cik+".json.gz")
        bs.sem.pin_match(cache.read_bytes(), s["cache"])
        main, candidate = [capture(p, pin, cache) for p, pin in
                           zip((args.main, args.candidate), PRODUCERS.values())]
        need(main == candidate, "producer_divergence")
        mapped, held = split_facts(a["source"], a, b, main)
        rows = metrics(a["source"], mapped, s["periods"][:2])
        count.update(mapped=len(mapped), blocked=len(held), numeric=sum(x["value"] is not None for x in rows),
                     nulls=sum(x["value"] is None for x in rows))
        batch[cik] = dict(schema_version=1, source=a["source"], source_cache_pin=a["source_cache_pin"],
                          archive_member_pin=a["archive_member_pin"], fact_candidates=mapped,
                          blocked=held, derived_rows=rows, canonical_admitted=0, independent_review="pending")
    need(count == dict(mapped=55, blocked=11, numeric=14, nulls=8), "denominator")
    args.output.mkdir()
    pins = [o.write(args.output/(P+cik+".json"), v) for cik, v in batch.items()]
    return o.write(args.output/(P+"receipt.json"), dict(schema_version=1, panels=pins,
        counts=dict(count), metric_denominator=22, observation_denominator=64, alternate_equity_denominator=2,
        source_cache_commit=fy.CACHE, source_cache_tree=fy.TREE, ledger=fy.LEDGER, shard_sha256=fy.SHARD,
        parent=PARENT, registry="ccdc94bfb8ba42554e366690545735d62c8fe03a", lease=[8193835935,8193836392,8193836950],
        producer_git_blobs=PRODUCERS, authenticated_receipts_sha256=RECEIPTS, catalog=CATALOG,
        fact_columns=COLUMNS, validation="parameter equality only, no SQL execution or admission",
        canonical_admitted=0, production_rows=0, independent_review="pending", scope_remaining=0))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for name in ("input", "ledger", "shards", "main", "candidate", "output"):
        parser.add_argument("--"+name, type=Path, required=True)
    print(build(parser.parse_args()))
