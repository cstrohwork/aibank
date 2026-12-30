"""Offline #227 liquidity handoff. Same retained inputs as scope62, instant contexts only."""
import argparse
import gzip
import json
import tarfile
from collections import Counter
from decimal import Decimal
from pathlib import Path

import prepare_us_fundamental_q3_scope62 as q
import prepare_us_fundamental_instant_scope57 as instant

o, sem, need = q.o, q.sem, q.need
VERSION = "cs227-liquidity-65.1.0"
PREFIX = "2026-12-29-us-liquidity-scope65-"
CLOSE = "2025-12-31"
CA, CL, CASH = "current_assets", "current_liabilities", "cash_and_equivalents"
CATALOG = {
    "basis": "As presented together in Q3 2026 10-Q. Prior FY close comparative available at filing date. "
             "No annualization, QoQ or YoY inference. No prices, EV or forward inputs.",
    "current_ratio": "Current assets / positive current liabilities.",
    "cash_to_current_liabilities": "Cash and equivalents alone / positive current liabilities.",
    "working_capital": "Current assets minus current liabilities, including cash and current debt.",
    "working_capital_change_since_fy": "Q3 working capital minus prior FY close working capital.",
    "wc_growth": "Q3 working capital / prior FY close working capital - 1. Hold nonpositive base or sign change.",
    "growth": "Q3 instant / prior FY close - 1. Hold zero or negative base and sign changes.",
}
TABLES = {'0000008063': {'caption': 'Consolidated Condensed Balance Sheets',
                'labels': {'assets': 'Total Assets',
                           'cash_and_equivalents': 'Cash and Cash Equivalents',
                           'current_assets': 'Total Current Assets',
                           'current_liabilities': 'Total Current Liabilities',
                           'equity': 'Total Shareholders’ Equity',
                           'liabilities': 'Total Liabilities'},
                'sha': '55ad5f56cec8a707dcdd1c07b0e3f167ea4186c2c0e82c9f87edd8f88daee435'},
 '0001034760': {'caption': 'CONDENSED CONSOLIDATED BALANCE SHEETS',
                'labels': {'assets': 'Total assets',
                           'cash_and_equivalents': 'Cash and cash equivalents',
                           'current_assets': 'Total current assets',
                           'current_liabilities': 'Total current liabilities',
                           'equity': 'Total stockholders’ equity',
                           'liabilities': 'Total liabilities'},
                'sha': '5952f85ebe0e280477eb4a4d3a1573b31b4aadfa4f5f22f4c7179ab5afbcf975'},
 '0001041024': {'caption': 'UNAUDITED CONDENSED CONSOLIDATED BALANCE SHEETS',
                'labels': {'assets': 'Total Assets',
                           'cash_and_equivalents': 'Cash and Cash Equivalents',
                           'current_assets': 'Total Current Assets',
                           'current_liabilities': 'Total Current Liabilities',
                           'equity': 'Total Stockholders’ Equity',
                           'liabilities': 'Total Liabilities'},
                'sha': '92355341f514fc7a224a75d62a0d4a06cce7e03bfbfae49ed794ab689602f9b2'},
 '0001706946': {'caption': 'Condensed Consolidated Balance Sheets',
                'labels': {'assets': 'Total assets',
                           'cash_and_equivalents': 'Cash and cash equivalents',
                           'current_assets': 'Total current assets',
                           'current_liabilities': 'Total current liabilities',
                           'equity': 'Total stockholders’ equity',
                           'liabilities': 'Total liabilities'},
                'sha': '53b735c1a32ea0f7a2368da721acd4e6f95f8ce694ed29380f8b1b708b33cd69'},
 '0001769628': {'caption': 'CONDENSED CONSOLIDATED BALANCE SHEETS',
                'labels': {'assets': 'Total assets',
                           'cash_and_equivalents': 'Cash and cash equivalents',
                           'current_assets': 'Total current assets',
                           'current_liabilities': 'Total current liabilities',
                           'equity': "Total stockholders' equity",
                           'liabilities': 'Total liabilities'},
                'sha': '28d9d780ed7c620678aeedab67bba5d2b6324878f2c4662e057450f7f6730395'},
 '0001899287': {'caption': 'C ONDENSED C ONSOLIDATED B ALANCE S HEETS',
                'labels': {'assets': 'Total assets',
                           'cash_and_equivalents': 'Cash and cash equivalents',
                           'current_assets': 'Total current assets',
                           'current_liabilities': 'Total current liabilities',
                           'equity': 'Total stockholders’ equity',
                           'liabilities': 'Total liabilities'},
                'sha': 'cd5dfa264f867294ba5d0d3fc94960edc7c781cb890f0ea3a7eb9a2f38752d98'}}


def dates(cik):
    return q.interval(cik, "quarterly", False)[1], CLOSE


def select(cache, cik, role, date):
    tag = instant.FIELDS[role][0]
    accession = q.SOURCES[cik]["accession"]
    need(cache["cik"] == cik and date in dates(cik), "identity")
    hits = [r for r in cache["fields"][role] if r["accn"] == accession and r["end"] == date]
    need(len(hits) == 1, "missing_or_duplicate")
    r = hits[0]
    need((r.get("start"), r["form"], r["filed"], r["fy"], r["fp"], r["tag"], r["unit"], r["taxonomy"])
         == (None, "10-Q", q.FILED, 2026, "Q3", tag, "USD", "us-gaap"), "instant_tuple")
    need(Decimal(str(r["val"])).is_finite(), "value")
    return r


def conflict(occurrences, r):
    need(occurrences, "missing_original")
    if {Decimal(x["numeric_value"]) for x in occurrences} != {Decimal(str(r["val"]))}:
        return "original_cache_conflict"
    return None


def observe(root, idx, cache, cik, role, date):
    r = select(cache, cik, role, date)
    spec = TABLES[cik]
    placements, occurrences = [], []
    namespace = "http://fasb.org/us-gaap/" + ("2025" if cik == "0001034760" else "2026")
    for (ns, tag, when), nodes in idx.items():
        if tag != r["tag"] or when != date:
            continue
        need(ns == namespace, "taxonomy")
        for n, context, unit in nodes:
            need(o.unit(unit) == (o.ISO, "USD"), "currency")
            value, lex, fmt, scale, sign, decimals = o.decimal_ix(n)
            fid = n.get("id")
            need(fid and len(root.xpath("//*[@id=$id]", id=fid)) == 1, "fact_id")
            occurrences.append(dict(fact_id=fid, context_id=n.get("contextRef"), unit_id=n.get("unitRef"),
                                    numeric_value=str(value), source_lexical=lex, format=fmt, scale=scale,
                                    sign=sign, decimals=decimals, fact_sha256=instant.serialized(n),
                                    context_sha256=instant.serialized(context), unit_sha256=instant.serialized(unit)))
            table = next(n.iterancestors(sem.XHTML+"table"), None)
            if table is not None and instant.serialized(table) == spec["sha"]:
                placements.append(sem.exact_placement(root, n, spec, spec["labels"][role]))
    need(len(placements) == 1, "balance_sheet_placement")
    reason = conflict(occurrences, r)
    body = dict(cik=cik, role=role, period_type="instant", period_start=None, period_end=date,
                comparative=date == CLOSE, currency="USD", cache_tuple=r, placement=placements[0],
                original_fact_witness=dict(taxonomy_namespace=namespace, occurrences=occurrences),
                status="held" if reason else "source_exact_for_review", missing_reason=reason, canonical_eligible=False)
    return dict(observation_id=o.sha(body), **body)


def metrics(cik, observations):
    index, held = {}, {}
    for obs in observations:
        item = dict(obs)
        need(item.pop("observation_id") == o.sha(item) and item["cik"] == cik, "identity")
        role, date = key = item["role"], item["period_end"]
        need(key not in index and role in instant.FIELDS and item["comparative"] == (date == CLOSE), "key")
        r = select(dict(cik=cik, fields={role: [item["cache_tuple"]]}), cik, role, date)
        reason = conflict(item["original_fact_witness"]["occurrences"], r)
        need(item["missing_reason"] == reason and
             item["status"] == ("held" if reason else "source_exact_for_review"), "held")
        if reason:
            held[key] = reason
        index[key] = (obs["observation_id"], Decimal(str(r["val"])))
    need(len(index) == 12, "denominator")
    rows = []

    def emit(name, keys, op, unit):
        ids, values = zip(*(index[key] for key in keys))
        reason = next((held[key] for key in keys if key in held), None)
        if reason:
            value = None
        elif op == "working_capital":
            value = values[0] - values[1]
        elif op == "working_capital_change_since_fy":
            value = (values[0] - values[1]) - (values[2] - values[3])
        elif op == "wc_growth":
            value, reason = q.y.ratio(values[0]-values[1], values[2]-values[3], growth=True)
        else:
            value, reason = q.y.ratio(*values, growth=op == "growth")
        rows.append(dict(cik=cik, metric=name, period_type="instant", period_start=None,
                         period_end=keys[0][1], comparison_end=CLOSE if keys[0][1] != keys[-1][1] else None,
                         currency="USD", unit=unit, value=None if reason else str(value), missing_reason=reason,
                         status="held" if reason else "source_exact_for_review",
                         source_accession=q.SOURCES[cik]["accession"], source_filing_date=q.FILED,
                         source_type="actual_source_derived_nonproduction", formula_version=VERSION,
                         formula=CATALOG[op], operand_ids=list(ids),
                         independent_review="pending", canonical_eligible=False, canonical_admitted=False))

    wc = []
    for date in dates(cik):
        def amount(role):
            return index[role, date][1]
        need(amount("assets") == amount("liabilities") + amount("equity"), "unbalanced")
        need(0 <= amount(CASH) <= amount(CA) <= amount("assets") and
             0 <= amount(CL) <= amount("liabilities"), "subtotal")
        for name, role, unit in (("current_ratio", CA, "ratio"), ("cash_to_current_liabilities", CASH, "ratio"),
                                 ("working_capital", CA, "USD")):
            emit(name, [(role, date), (CL, date)], name, unit)
        wc.extend([(CA, date), (CL, date)])
    emit("working_capital_change_since_fy", wc, "working_capital_change_since_fy", "USD")
    emit("working_capital_growth_since_fy", wc, "wc_growth", "ratio")
    for role in instant.FIELDS:
        emit(role+"_growth_since_fy", [(role, date) for date in dates(cik)], "growth", "ratio")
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
    idx = instant.index(root, cik)
    obs = [observe(root, idx, cache, cik, role, date) for date in dates(cik) for role in instant.FIELDS]
    return dict(schema_version=1, version=VERSION, cik=cik, catalog=CATALOG, source=meta,
                archive_member_pin=o.pin(member), archive_shard_sha256=q.SHARD, cache_pin=spec["cache"],
                cache_source=cache["source_url"], cache_source_sha256=cache["source_sha256"],
                observations=obs, metrics=metrics(cik, obs), canonical_admitted=0)


def build(inp, shards, out):
    need(not out.exists(), "immutable_output")
    path = shards/(q.SHARD+".tar")
    need(o.digest(path.read_bytes()) == q.SHARD, "shard_pin")
    with tarfile.open(path, "r:") as tar:
        panels = [panel(cik, inp, tar) for cik in q.SOURCES]
    facts = [f for p in panels for f in p["observations"]]
    rows = [r for p in panels for r in p["metrics"]]
    need(len({f["observation_id"] for f in facts}) == len(facts) == 72, "facts")
    need(len({(r["cik"], r["metric"], r["period_end"]) for r in rows}) == len(rows) == 84, "metrics")
    out.mkdir()
    pins = [o.write(out/(PREFIX+p["cik"]+".json"), p) for p in panels]
    holds = Counter(r["missing_reason"] for r in rows if r["missing_reason"])
    return o.write(out/(PREFIX+"receipt.json"), dict(
        schema_version=1, version=VERSION, panels=pins, catalog=CATALOG,
        parent="ac5727d422b7e17daa64d0acd62af55c59eef624", lease=[8204635937, 8204636341, 8204636693],
        retained_asset="https://github.com/cstrohwork/aibank/releases/download/sec-history-raw-2026-11-13/sec-8e403f57947d9987cee7889d.tar",
        archive_shard_sha256=q.SHARD, cache_directory="CapitalSignal/data/fundamentals/companyfacts",
        observation_holds=sum(bool(f["missing_reason"]) for f in facts),
        original_occurrences=sum(len(f["original_fact_witness"]["occurrences"]) for f in facts),
        source_cache_commit="6c40d51e24b29d96de471a62d6a1ca163bc15e65", original_documents=len(panels),
        observation_slots=len(facts), original_verified=sum(not f["missing_reason"] for f in facts),
        metric_slots=len(rows), numeric=len(rows)-sum(holds.values()), held=sum(holds.values()),
        hold_reasons=holds, canonical_admitted=0, production_rows=0))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("input", "shards", "output"):
        parser.add_argument("--"+arg, type=Path, required=True)
    args = parser.parse_args()
    print(build(args.input, args.shards, args.output))
