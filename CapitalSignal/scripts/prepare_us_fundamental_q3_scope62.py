"""Offline #227 Q3 2026 review packets. Inputs: pinned companyfacts/*.json.gz and retained scope53 shard."""
import argparse
import gzip
import json
import tarfile
from collections import Counter
from datetime import date
from decimal import Decimal, localcontext
from pathlib import Path

import prepare_us_fundamental_ytd_scope60 as y

o, sem, need = y.q.orig, y.q.sem, y.need
VERSION = "cs227-q3-62.1.0"
PREFIX = "2026-12-29-us-q3-scope62-"
SHARD = "8e403f57947d9987cee7889d103adf2abfcf2c611dba4cb837278d97aa408331"
MAIN = "b5aa034a0e43e9f62674398c3180caf6a04d72ae"
FILED = "2026-11-12"
REV, GP, OP = ROLES = ("revenue", "gross_profit", "operating_income")
KINDS = ("quarterly", "ytd")
CATALOG = {
    "growth": "Current / prior - 1. Same displayed role and equal duration in one filing. "
              "No growth across sign change or nonpositive base.",
    "margin": "Signed displayed profit / same-period consolidated revenue, positive denominator.",
    "change": "10000 * (current margin - prior margin), equal days only.",
    "basis": "As filed Q3 FY2026 vs FY2025. Issuer-specific reported revenue tags, no peer harmonization. "
             "No synthetic gross profit, market data or forecast inputs.",
}
SOURCES = {'0000008063': {'accession': '0001628280-26-073081',
                'cache': {'bytes': 53322,
                          'git_blob': 'c99a0fd78200e18ce798dcbfa19bc09c5fe995e5',
                          'sha256': '492e342b6c373133492b21bf9afa4f5b9f38b8e8faf3f3633c1e53ee394beb4b'},
                'caption': 'Consolidated Condensed Statements of Operations',
                'labels': ('Sales', 'Gross Profit', 'Income from Operations'),
                'member': '7e92a21897d0f6a4876175373ad5718a78c7042c3f298a6fa52004e68a994cd0',
                'raw_sha': '91cd9dd780eaaed562edac97d16bb0b8bf04f5ac86d5ed5d46fc1aeba6a6b4e1',
                'revenue_tag': 'RevenueFromContractWithCustomerExcludingAssessedTax',
                'sha': '03342a0202b3d324f006f72a62533d6f5a7d8195c169c5aa84b601d9b7037f1f',
                'size': 7432935},
 '0001034760': {'accession': '0001654954-26-009733',
                'cache': {'bytes': 52741,
                          'git_blob': '4d25f2f1911d06f046613070365277e86d4c532e',
                          'sha256': '3a7bcc812d5e289811b1bc91d1eeb43b1018b9e7fc3daf73d2359fb66c60a90d'},
                'caption': 'CONDENSED CONSOLIDATED STATEMENTS OF OPERATIONS',
                'labels': ('REVENUES', 'GROSS PROFIT', 'LOSS FROM OPERATIONS'),
                'member': '5070d8e378d7167ed78ac1608441bca8f551bdeb65166142dfce1b77f784858b',
                'raw_sha': '26c59c2ffcfc34b2458a82f14a1a8114fcf38180b55928eb8629219de2ce04cf',
                'revenue_tag': 'Revenues',
                'sha': '7f50f5e6c130c08976be50180c29a3e3371823b7660b13ed265bfd5fbac6d848',
                'size': 5263983},
 '0001041024': {'accession': '0001628280-26-073086',
                'cache': {'bytes': 47540,
                          'git_blob': '482a62352cbf18cf4f932a1bffdc00bce7befc54',
                          'sha256': '812a7f75e64fb602ca1933359a9a31791b4e66a6d61b08c10f4a48e2fb9ddb44'},
                'caption': 'UNAUDITED CONDENSED CONSOLIDATED STATEMENTS OF OPERATIONS',
                'labels': ('Net Sales', 'Gross Profit', 'Operating Loss'),
                'member': 'c689ba28b6758f0c8041532edf909bd00e330bcad168353ec029acb99c89b90a',
                'raw_sha': '5e7a022a2f1e8fce7a5b555ced775341af8c8f5a84b0e1598d2a39eb829f7ffb',
                'revenue_tag': 'RevenueFromContractWithCustomerIncludingAssessedTax',
                'sha': '2e8e6a240ce65381dcab4b5c750a87430bd7308a11f7e307f48491ad7de0ec92',
                'size': 11058600},
 '0001706946': {'accession': '0001706946-26-000135',
                'cache': {'bytes': 25607,
                          'git_blob': '06393d165200dd2615041ebb6e8bea34e9543f61',
                          'sha256': '8b8cf5ae2a96bfaea3dadbd9e8eef4db3bcf388ad6357b29744546dc74097611'},
                'caption': 'Condensed Consolidated Statements of Operations and Comprehensive Loss',
                'labels': ('Revenue', None, 'Operating loss'),
                'member': '5de8384320517f12c21b2d8af28eafbe1a6df54698881b1ce38a727036d145c7',
                'raw_sha': '9b499bcf4699b39a5827bb3e2682447b634c6dd81725c8f3cff2b91e37fe9f68',
                'revenue_tag': 'RevenueFromContractWithCustomerExcludingAssessedTax',
                'sha': '60cbd7fce1f6362b58599c8b0982aff15a8caba6f44f0e2a486ffdebef9218c5',
                'size': 6529541},
 '0001769628': {'accession': '0001769628-26-000465',
                'cache': {'bytes': 6128,
                          'git_blob': '905630c50d0e3b54fb74b2398d254b59686cd075',
                          'sha256': 'be8b6e31a85cbc520317e044b6f21536e9e7ede4dd492944c860ca88dfb87c3a'},
                'caption': 'CONDENSED CONSOLIDATED STATEMENTS OF OPERATIONS AND COMPREHENSIVE INCOME (LOSS)',
                'labels': ('Revenue', None, 'Operating income'),
                'member': 'bb26b3eec5ecc986e5de4b3d455d674de755719247bc0fa093dc1e829827c96f',
                'raw_sha': '2d17bafd44a6ce0db18fc692359e5ca2aa4ad664132c8c5659e3a6ab9203e946',
                'revenue_tag': 'RevenueFromContractWithCustomerExcludingAssessedTax',
                'sha': '97756bf00b9a2d86abf09763b42796029385ccc7d63ec3ede1d7aadf1ddcc604',
                'size': 13558216},
 '0001899287': {'accession': '0001899287-26-000071',
                'cache': {'bytes': 13047,
                          'git_blob': 'dd5223e7e76a169402cf7b6257b6448aa3cde74a',
                          'sha256': '6624a431179d744f5e589791dfa2cca9abe3722a1feca3804a51a694682c9d25'},
                'caption': 'C ONDENSED C ONSOLIDATED S TATEMENTS OF O PERATIONS',
                'labels': ('Revenue', 'Gross profit (loss)', 'Loss from operations'),
                'member': 'bf0d4b69feffdd864c608b0305c6917b527c719f3d7f621dc60678765b2528be',
                'raw_sha': '8eaba77eb023786e0522da657801ddad02d3f522a1e26fbc45dbd96920d42224',
                'revenue_tag': 'Revenues',
                'sha': '77ac6dc7d16f6da5040e7aa1153af6fe89b25755a46d8f11c4f4dea7bdcaf23c',
                'size': 5483465}}


def interval(cik, kind, prior):
    need(cik in SOURCES and kind in KINDS and prior in (False, True), "period")
    if cik == "0000008063":
        start, end = (("2025-06-29", "2025-09-27") if prior else ("2026-07-05", "2026-10-03"))
    else:
        start, end = (("2025-07-01", "2025-09-30") if prior else ("2026-07-01", "2026-09-30"))
    if kind == "ytd":
        start = end[:4]+"-01-01"
    return start, end, (date.fromisoformat(end)-date.fromisoformat(start)).days+1


def select(cache, cik, role, kind, prior):
    spec = SOURCES[cik]
    need(cache["cik"] == cik, "issuer")
    tag = {REV: spec["revenue_tag"], GP: "GrossProfit", OP: "OperatingIncomeLoss"}[role]
    keys = ("start", "end", "accn", "filed", "fy", "fp", "form", "unit", "taxonomy")
    expected = (*interval(cik, kind, prior)[:2], spec["accession"], FILED, 2026, "Q3", "10-Q", "USD", "us-gaap")
    hits = [r for r in cache["fields"].get(role, []) if tuple(r.get(k) for k in keys) == expected and r["tag"] == tag]
    if spec["labels"][ROLES.index(role)] is None:
        need(not hits and role == GP, "unexpected_gross_profit")
        return None
    need(len(hits) == 1 and Decimal(str(hits[0]["val"])).is_finite(), "unique_fiscal_tuple")
    return hits[0]


def observe(root, cache, cik, role, kind, prior):
    spec = SOURCES[cik]
    r = select(cache, cik, role, kind, prior)
    start, end, days = interval(cik, kind, prior)
    body = dict(cik=cik, role=role, period_type=kind, comparative=prior, period_start=start,
                period_end=end, days=days, cache_tuple=r, source_accession=spec["accession"],
                source_filing_date=FILED, canonical_eligible=False, canonical_admitted=False)
    if r is None:
        need(not root.xpath("//*[local-name()='nonFraction' and substring-after(@name, ':')='GrossProfit']"),
             "unexpected_gross_profit_source")
        body.update(status="held", missing_reason="gross_profit_not_reported_in_statement_or_cache")
    else:
        witness = o.fact_matches(root, dict(cik=cik, start_date=start, end_date=end, taxonomy="us-gaap",
                                            unit="USD", tag=r["tag"], value=str(r["val"])))
        need(witness["status"] == sem.MATCH, cik+role+witness["status"])
        placements = []
        for occurrence in witness["occurrences"]:
            nodes = root.xpath("//*[@id=$id]", id=occurrence["fact_id"])
            need(len(nodes) == 1, "unique_original_id")
            node = nodes[0]
            table = next(node.iterancestors(sem.XHTML+"table"), None)
            if table is not None and o.digest(o.etree.tostring(table, with_tail=False, encoding="utf-8")) == spec["sha"]:
                placements.append(sem.exact_placement(root, node, spec, spec["labels"][ROLES.index(role)]))
        need(len(placements) == 1, "unique_displayed_row")
        body.update(status="source_exact_for_review", missing_reason=None,
                    placement=placements[0], original_fact_witness=witness)
    return dict(observation_id=o.sha(body), **body)


def calculate(op, facts):
    need(op in ("growth", "margin", "change"), "operation")
    missing = next((f["missing_reason"] for f in facts if f["missing_reason"]), None)
    if missing:
        return None, missing
    if len({f["days"] for f in facts}) != 1:
        return None, "unequal_fiscal_duration_days"
    values = [Decimal(str(f["cache_tuple"]["val"])) for f in facts]
    with localcontext() as ctx:
        ctx.prec = 50
        if op == "change":
            cur, a = y.ratio(*values[:2])
            old, b = y.ratio(*values[2:])
            return (None, a or b) if a or b else ((cur-old)*10000, None)
        return y.ratio(*values, growth=op == "growth")


def metrics(cik, observations):
    index = {}
    for obs in observations:
        item = dict(obs)
        need(item.pop("observation_id") == o.sha(item) and item["cik"] == cik, "identity")
        role, kind, prior = key = item["role"], item["period_type"], item["comparative"]
        need(key not in index and role in ROLES, "duplicate_or_role")
        need(interval(cik, kind, prior) == (item["period_start"], item["period_end"], item["days"]), "duration")
        r = item["cache_tuple"]
        select({"cik": cik, "fields": {role: [r] if r else []}}, cik, *key)
        need((r is None) == bool(item["missing_reason"]), "missing_status")
        index[key] = obs
    need(len(index) == 12, "denominator")
    rows = []
    for kind in KINDS:
        def emit(name, op, keys):
            facts = [index[role, kind, prior] for role, prior in keys]
            value, reason = calculate(op, facts)
            first = facts[0]
            rows.append(dict(cik=cik, metric=name, period_type=kind, period_start=first["period_start"],
                             period_end=first["period_end"], currency="USD", unit="bps" if op == "change" else "ratio",
                             value=None if reason else str(value), missing_reason=reason,
                             status="held" if reason else "source_exact_for_review",
                             source_accession=SOURCES[cik]["accession"], source_filing_date=FILED,
                             source_type="actual_source_derived_nonproduction", formula_version=VERSION,
                             formula=CATALOG[op], operand_ids=[f["observation_id"] for f in facts],
                             independent_review="pending", canonical_eligible=False, canonical_admitted=False))
        for role in ROLES:
            emit(role+"_yoy", "growth", [(role, False), (role, True)])
        for role, name in ((GP, "gross_margin"), (OP, "operating_margin")):
            pair = [(r, prior) for prior in (False, True) for r in (role, REV)]
            emit(name, "margin", pair[:2])
            emit(name, "margin", pair[2:])
            emit(name+"_yoy_bps", "change", pair)
    return rows


def panel(cik, inp, tar):
    spec = SOURCES[cik]
    raw_cache = (inp/(cik+".json.gz")).read_bytes()
    need(o.pin(raw_cache) == spec["cache"], "cache_pin")
    cache = json.loads(gzip.decompress(raw_cache))
    path = "history/raw/2026/"+cik+"/"+spec["accession"]+".txt.gz"
    hits = [m for m in tar.getmembers() if m.name == path]
    need(len(hits) == 1 and hits[0].isfile(), "member")
    member = tar.extractfile(hits[0]).read()
    need(o.digest(member) == spec["member"], "member_pin")
    root, meta = o.parse_archive(gzip.decompress(member), dict(
        accession=spec["accession"], cik=cik, form="10-Q", filing_date=FILED,
        sha256=spec["raw_sha"], raw_bytes=spec["size"]))
    need(meta["filing_report_period"] == interval(cik, "quarterly", False)[1], "report_period")
    obs = [observe(root, cache, cik, role, kind, prior)
           for kind in KINDS for role in ROLES for prior in (False, True)]
    return dict(schema_version=1, version=VERSION, cik=cik, catalog=CATALOG, source=meta,
                archive_member_pin=o.pin(member), archive_shard_sha256=SHARD, cache_pin=spec["cache"],
                cache_source=cache["source_url"], cache_source_sha256=cache["source_sha256"],
                observations=obs, metrics=metrics(cik, obs), canonical_admitted=0)


def build(inp, shards, out):
    need(not out.exists(), "immutable_output")
    path = shards/(SHARD+".tar")
    need(o.digest(path.read_bytes()) == SHARD, "shard_pin")
    with tarfile.open(path, "r:") as tar:
        panels = [panel(cik, inp, tar) for cik in SOURCES]
    facts = [f for p in panels for f in p["observations"]]
    rows = [r for p in panels for r in p["metrics"]]
    need(len({f["observation_id"] for f in facts}) == len(facts) == 72, "facts")
    need(len({(r["cik"], r["metric"], r["period_start"]) for r in rows}) == len(rows) == 108, "metrics")
    out.mkdir()
    pins = [o.write(out/(PREFIX+p["cik"]+".json"), p) for p in panels]
    holds = Counter(r["missing_reason"] for r in rows if r["missing_reason"])
    return o.write(out/(PREFIX+"receipt.json"), dict(
        schema_version=1, version=VERSION, panels=pins, catalog=CATALOG,
        parent="06850461520d214d7e8bc13b37c1f1743396f103", lease=[8200326111, 8200326431, 8200326737],
        retained_asset="https://github.com/cstrohwork/aibank/releases/download/sec-history-raw-2026-11-13/sec-8e403f57947d9987cee7889d.tar",
        archive_shard_sha256=SHARD, cache_directory="CapitalSignal/data/fundamentals/companyfacts",
        observation_holds=sum(f["cache_tuple"] is None for f in facts),
        original_occurrences=sum(len(f["original_fact_witness"]["occurrences"]) for f in facts if f["cache_tuple"]),
        source_cache_commit=MAIN, source_cache_tree=y.q.TREE, original_documents=len(panels),
        observation_slots=len(facts), original_verified=sum(f["cache_tuple"] is not None for f in facts),
        metric_slots=len(rows), numeric=len(rows)-sum(holds.values()), held=sum(holds.values()),
        hold_reasons=holds, canonical_admitted=0, production_rows=0))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("input", "shards", "output"):
        parser.add_argument("--"+arg, type=Path, required=True)
    args = parser.parse_args()
    print(build(args.input, args.shards, args.output))
