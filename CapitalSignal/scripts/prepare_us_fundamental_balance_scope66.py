"""Offline #227 comparative balance sheets, including continued tables and cash-only exclusions."""
import argparse
import gzip
import json
import tarfile
from collections import Counter
from decimal import Decimal
from pathlib import Path

import prepare_us_fundamental_q3_scope62 as q
import prepare_us_fundamental_instant_scope57 as instant

import prepare_us_fundamental_liquidity_scope65 as prior

o, sem, need = q.o, q.sem, q.need

VERSION = "cs227-balance-66.1.0"
PREFIX = "2026-12-29-us-balance-scope66-"
SHARD = "86ff3d411be74aefaefbdec1e2a00e2a9bf1cc867e85be8d4be8221a9748a7ab"
CLOSE, CURRENT = prior.CLOSE, "2026-09-30"
CA, CL, CASH = prior.CA, prior.CL, prior.CASH
NCI = "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"
CATALOG = dict(prior.CATALOG, equity_scope="Use consolidated equity including NCI for 894158 only. "
               "Never use as parent book value.", cash_scope="Displayed Cash alone is supplemental "
               "evidence only. Never substitute for CashAndCashEquivalentsAtCarryingValue.")
TABLES = {'0000749647': {'accession': '0001493152-26-051203',
                'cache': {'bytes': 34451,
                          'git_blob': '6fe0e2841d83562d4c95e131aad338e3098d9081',
                          'sha256': '057c53ceb832627d7d134c1af31016c12cc49214fa29c451982b9a8dbcc71b3b'},
                'caption': 'BALANCE SHEETS',
                'continuation': '5dd71fbf6da24a764a86e521d2341ac7fcf5f2aef09656ff6b5c21faf9f3108c',
                'labels': {'assets': 'Total assets',
                           'cash_and_equivalents': 'Cash and cash equivalents',
                           'current_assets': 'Total current assets',
                           'current_liabilities': 'Total current liabilities',
                           'equity': 'Total stockholders’ equity',
                           'liabilities': 'Total liabilities'},
                'member': 'd7c32e9e06764219e46502b0dde4ac7fb6ca9c1bb045a58a04fe3b4de28bb8b8',
                'namespace': 'http://fasb.org/us-gaap/2026',
                'raw_sha': 'cf153e35ba89195046083b3e8d49d321aa3ec416ffc1388185009dedc22e1d89',
                'sha': 'd473006c161d4cc7b39b0f3fc9984d9cdc4ae2e041f013ae9ad8291bae59e0b3',
                'size': 6442393},
 '0000894158': {'accession': '0001104659-26-125918',
                'cache': {'bytes': 36407,
                          'git_blob': 'a9b51487cbdd42017a7a464006846a8d74f0d75c',
                          'sha256': 'c16f1594ef472b038913fb988362505e6708247ae146325268d414b889f72460'},
                'caption': 'Condensed Consolidated Balance Sheets',
                'labels': {'assets': 'Total Assets',
                           'cash_and_equivalents': 'Cash and cash equivalents',
                           'current_assets': 'Total Current Assets',
                           'current_liabilities': 'Total Current Liabilities',
                           'equity': 'Total Stockholders’ Equity',
                           'liabilities': 'Total Liabilities'},
                'member': '988e0a4d439b31106e42e9eeaa721dc3203ed0da1861e3eb7931829819640a68',
                'namespace': 'http://fasb.org/us-gaap/2026',
                'raw_sha': '850683c2d72c2c6558f4f8770a9a91e81db7c2e5dbc421af4b67391735720c47',
                'sha': 'e402a35403e1bfad2ef8be625c17e383a46312f170058a75e75f254f1df7b533',
                'size': 8199778},
 '0001410098': {'accession': '0001410098-26-000067',
                'cache': {'bytes': 49526,
                          'git_blob': '0286e2e1fd8701bcf9dfc6d10ef2ec55782dabf4',
                          'sha256': 'dbf127dd091656453a579801ff6afd6c2cad783faa047ac9ed3ebd4551137378'},
                'caption': 'CONDENSED CONSOLIDATED BALANCE SHEETS',
                'labels': {'assets': 'TOTAL ASSETS',
                           'cash_and_equivalents': 'Cash and cash equivalents',
                           'current_assets': 'Total current assets',
                           'current_liabilities': 'Total current liabilities',
                           'equity': 'TOTAL STOCKHOLDERS’ EQUITY',
                           'liabilities': 'TOTAL LIABILITIES'},
                'member': '55def26c3c59c4c6a2e5d7c1396d0b9b34ea1c695c00d60ed93fd89559946221',
                'namespace': 'http://fasb.org/us-gaap/2026',
                'raw_sha': '2b5b422c0da61be8659cbd14fef91c127809c8b855f371258c72521572695a66',
                'sha': '94c7d9a59630ba7e70b00b5c46a08c2471be574523679ee802fc67db0e1839c1',
                'size': 8364849},
 '0001645469': {'accession': '0001437749-26-036384',
                'cache': {'bytes': 14424,
                          'git_blob': '845eb3f0eb48bad4c774d3edb906cf9c364920c1',
                          'sha256': '91aa88e138ea18949a92775d617b092f71ac807ee0fdf1bf225adb29266571dc'},
                'caption': 'Balance Sheets',
                'labels': {'assets': 'Total assets',
                           'cash_and_equivalents': 'Cash and cash equivalents',
                           'current_assets': 'Total current assets',
                           'current_liabilities': 'Total current liabilities',
                           'equity': 'Total stockholders’ equity',
                           'liabilities': 'Total liabilities'},
                'member': '98be552778f64c9e7f569a44af2626e5f40b96500a03ec0a8863d7e199a30e6d',
                'namespace': 'http://fasb.org/us-gaap/2026',
                'raw_sha': 'f3fd88582ce0f82c907ba4a8fb7f4fbca0ac7f0914727227ee59577f894d9daa',
                'sha': '3f11ee5209be63e8e4d98d7f3661b01b9de236c11be5c54ac4644864753b4926',
                'size': 6003692},
 '0001799011': {'accession': '0001437749-26-036390',
                'cache': {'bytes': 12758,
                          'git_blob': '6eec2d6f9cdee4823ab2b2135e85474454fa355b',
                          'sha256': 'b3e9d994a779cf8c4340bd297d368ac61c506a68f781ef88040974b9c6eb2121'},
                'caption': 'CONDENSED CONSOLIDATED BALANCE SHEETS',
                'labels': {'assets': 'Total assets',
                           'cash_only': 'Cash',
                           'current_assets': 'Total current assets',
                           'current_liabilities': 'Total current liabilities',
                           'equity': 'Total Stockholders’ Equity (Deficit)',
                           'liabilities': 'Total liabilities'},
                'member': '98a59e4bc1b0d5293913bf1b548efbc4bbf14e00186307d4559e90220455b20e',
                'namespace': 'http://fasb.org/us-gaap/2026',
                'raw_sha': 'cc8fc971af904a555cbacd377cff16d77ea218b8a87a817cbf2c867fdc0cf0ca',
                'sha': 'e3c0d25c338a970e7b127b00359687e82db67117bd80e206ecff23aa248d9dc8',
                'size': 8006146},
 '0001831868': {'accession': '0001437749-26-036392',
                'cache': {'bytes': 12056,
                          'git_blob': 'd43bb972cc52dacd920efcb1a68b3ca7eea5b3ff',
                          'sha256': 'aa3be0b4e9d7dd75151b8470849675651bf94253303b37dde209b9d7a08c642e'},
                'caption': 'Condensed Consolidated Balance Sheets',
                'labels': {'assets': 'Total assets',
                           'cash_only': 'Cash',
                           'current_assets': 'Total current assets',
                           'current_liabilities': 'Total current liabilities',
                           'equity': 'Total stockholders’ equity',
                           'liabilities': 'Total liabilities'},
                'member': '2a1f1822d740b1a81bb535e693dddf4c8c04c731399b690c7956174ba7e36a8b',
                'namespace': 'http://fasb.org/us-gaap/2026',
                'raw_sha': 'eadbbd44e0a3208e0ed25e24674f0919dce138259315c5f7508da7172efad79a',
                'sha': '55d7a4835ee6ddb68d64d54848d9984b1abae79c4f8c6ac72c15d0adb98e44a5',
                'size': 5922644},
 '0001994702': {'accession': '0001193125-26-457043',
                'cache': {'bytes': 6687,
                          'git_blob': 'b331844df52b034126899957e9bb6c965cc66fa0',
                          'sha256': 'b5cb716e3a65ceb79307f59aaa4b53293447eea30d88ee181a0ebfa7b798fff4'},
                'caption': 'Con densed Balance Sheets',
                'labels': {'assets': 'Total assets',
                           'cash_and_equivalents': 'Cash and cash equivalents',
                           'current_assets': 'Total current assets',
                           'current_liabilities': 'Total current liabilities',
                           'equity': 'Total stockholders’ equity',
                           'liabilities': 'Total liabilities'},
                'member': 'ace0f7b21252f403c1004fa703b6fe69f6290c5e822c3cd552b05c8bd92bee3a',
                'namespace': 'http://fasb.org/us-gaap/2026',
                'raw_sha': 'a9f3240a69c39cfab238bebc1f9e9eb1fd9414447a6b2b57da1157147588fb0c',
                'sha': '101363e1544eab3880cc386410012f1028d18d00b0726fd39b28514fae6f4a91',
                'size': 15279690}}


def dates(cik):
    need(cik in TABLES, "issuer")
    return CURRENT, CLOSE


def concept(cik, role):
    if role == "equity" and cik == "0000894158":
        return NCI
    return instant.FIELDS[role][0]


def cash_only(cik, role):
    return role == CASH and "cash_only" in TABLES[cik]["labels"]


def select(cache, cik, role, date):
    tag = concept(cik, role)
    accession = TABLES[cik]["accession"]
    need(cache["cik"] == cik and date in dates(cik), "identity")
    hits = [r for r in cache["fields"].get(role, []) if r["accn"] == accession and r["end"] == date]
    if cash_only(cik, role):
        need(not hits, "cash_mapping_changed")
        return None
    need(len(hits) == 1, "missing_or_duplicate")
    r = hits[0]
    need((r.get("start"), r["form"], r["filed"], r["fy"], r["fp"], r["tag"], r["unit"], r["taxonomy"])
         == (None, "10-Q", q.FILED, 2026, "Q3", tag, "USD", "us-gaap"), "instant_tuple")
    need(Decimal(str(r["val"])).is_finite(), "value")
    return r


def placement(root, table, n, spec, role):
    label = spec["labels"][role]
    if spec["accession"] == TABLES["0000894158"]["accession"]:
        # Blank spacer elements put this caption outside the normal sibling window.
        caption = spec["caption"]
        headings = [v for v in table.xpath("preceding::*")[-180:] if sem.text(v) == caption]
        need(headings, "caption")
        result = sem.exact_placement(root, n, dict(spec, caption=None), label)
        result.update(statement_caption=caption, caption_sha256=instant.serialized(headings[-1]))
        return result
    return sem.exact_placement(root, n, spec, label)


def reason_for(cik, role, occurrences, r):
    if cash_only(cik, role):
        need(r is None and occurrences, "cash_only")
        return "cash_only_no_cached_cash_equivalents_tuple"
    return prior.conflict(occurrences, r)


def observe(root, idx, cache, cik, role, date):
    r = select(cache, cik, role, date)
    spec = TABLES[cik]
    placements, occurrences = [], []
    namespace = spec["namespace"]
    if role in ("liabilities", "equity", CL) and "continuation" in spec:
        spec = dict(spec, sha=spec["continuation"])
    expected = "Cash" if r is None else r["tag"]
    label_key = "cash_only" if r is None else role
    for (ns, tag, when), nodes in idx.items():
        if tag != expected or when != date:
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
                placements.append(placement(root, table, n, spec, label_key))
    need(len(placements) == 1, "balance_sheet_placement")
    reason = reason_for(cik, role, occurrences, r)
    body = dict(cik=cik, role=role, period_type="instant", period_start=None, period_end=date,
                comparative=date == CLOSE, currency="USD", cache_tuple=r, placement=placements[0],
                original_fact_witness=dict(taxonomy_namespace=namespace, tag=expected, occurrences=occurrences),
                status="held" if reason else "source_exact_for_review", missing_reason=reason, canonical_eligible=False)
    return dict(observation_id=o.sha(body), **body)


def metrics(cik, observations):
    index, held = {}, {}
    for obs in observations:
        item = dict(obs)
        need(item.pop("observation_id") == o.sha(item) and item["cik"] == cik, "identity")
        role, date = key = item["role"], item["period_end"]
        need(key not in index and role in instant.FIELDS and item["comparative"] == (date == CLOSE), "key")
        spec = TABLES[cik]
        table_sha = spec.get("continuation", spec["sha"]) if role in ("liabilities", CL, "equity") else spec["sha"]
        label_key = "cash_only" if cash_only(cik, role) else role
        display = item["placement"]
        need(display["table_serialized_sha256"] == table_sha and display["statement_caption"] == spec["caption"]
             and display["row_label"] == spec["labels"][label_key], "display")
        need(item["currency"] == "USD" and item["period_start"] is None and item["period_type"] == "instant"
             and item["canonical_eligible"] is False, "basis")
        raw = item["cache_tuple"]
        r = select(dict(cik=cik, fields={role: [] if raw is None else [raw]}), cik, role, date)
        w = item["original_fact_witness"]
        need(w["tag"] == ("Cash" if r is None else concept(cik, role)) and
             w["taxonomy_namespace"] == TABLES[cik]["namespace"], "concept")
        need(item["placement"]["displayed_fact_id"] in {x["fact_id"] for x in w["occurrences"]}, "witness")
        reason = reason_for(cik, role, item["original_fact_witness"]["occurrences"], r)
        need(item["missing_reason"] == reason and
             item["status"] == ("held" if reason else "source_exact_for_review"), "held")
        if reason:
            held[key] = reason
        index[key] = (obs["observation_id"], None if r is None else Decimal(str(r["val"])))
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
                         source_accession=TABLES[cik]["accession"], source_filing_date=q.FILED,
                         source_type="actual_source_derived_nonproduction", formula_version=VERSION,
                         formula=CATALOG[op], operand_ids=list(ids),
                         independent_review="pending", canonical_eligible=False, canonical_admitted=False))

    wc = []
    for date in dates(cik):
        def amount(role):
            return index[role, date][1]
        need(amount("assets") == amount("liabilities") + amount("equity"), "unbalanced")
        need(0 <= amount(CA) <= amount("assets") and
             (amount(CASH) is None or 0 <= amount(CASH) <= amount(CA)) and
             0 <= amount(CL) <= amount("liabilities"), "subtotal")
        for name, role, unit in (("current_ratio", CA, "ratio"), ("cash_to_current_liabilities", CASH, "ratio"),
                                 ("working_capital", CA, "USD")):
            emit(name, [(role, date), (CL, date)], name, unit)
        wc.extend([(CA, date), (CL, date)])
    emit("working_capital_change_since_fy", wc, "working_capital_change_since_fy", "USD")
    emit("working_capital_growth_since_fy", wc, "wc_growth", "ratio")
    for role in instant.FIELDS:
        name = "equity_including_nci" if concept(cik, role) == NCI else role
        emit(name+"_growth_since_fy", [(role, date) for date in dates(cik)], "growth", "ratio")
    return rows


def panel(cik, inp, tar):
    spec = TABLES[cik]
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
    need(meta["filing_report_period"] == CURRENT, "report_period")
    idx = instant.index(root, cik)
    obs = [observe(root, idx, cache, cik, role, date) for date in dates(cik) for role in instant.FIELDS]
    return dict(schema_version=1, version=VERSION, cik=cik, catalog=CATALOG, source=meta,
                archive_member_pin=o.pin(member), archive_shard_sha256=SHARD, cache_pin=spec["cache"],
                cache_source=cache["source_url"], cache_source_sha256=cache["source_sha256"],
                observations=obs, metrics=metrics(cik, obs), canonical_admitted=0)


def build(inp, shards, out):
    need(not out.exists(), "immutable_output")
    path = shards/(SHARD+".tar")
    need(o.digest(path.read_bytes()) == SHARD, "shard_pin")
    with tarfile.open(path, "r:") as tar:
        panels = [panel(cik, inp, tar) for cik in TABLES]
    facts = [f for p in panels for f in p["observations"]]
    rows = [r for p in panels for r in p["metrics"]]
    need(len({f["observation_id"] for f in facts}) == len(facts) == 84, "facts")
    need(len({(r["cik"], r["metric"], r["period_end"]) for r in rows}) == len(rows) == 98, "metrics")
    out.mkdir()
    pins = [o.write(out/(PREFIX+p["cik"]+".json"), p) for p in panels]
    holds = Counter(r["missing_reason"] for r in rows if r["missing_reason"])
    return o.write(out/(PREFIX+"receipt.json"), dict(
        schema_version=1, version=VERSION, panels=pins, catalog=CATALOG,
        parent="8374bab1a7a6174620ee55e2635596aae9bdd9c2", lease=[8206024133, 8206024404, 8206024662],
        retained_asset="https://github.com/cstrohwork/aibank/releases/download/sec-history-raw-2026-11-12/sec-86ff3d411be74aefaefbdec1.tar",
        archive_shard_sha256=SHARD, cache_directory="CapitalSignal/data/fundamentals/companyfacts",
        observation_holds=sum(bool(f["missing_reason"]) for f in facts),
        original_occurrences=sum(len(f["original_fact_witness"]["occurrences"]) for f in facts),
        source_cache_commit="573da867b97132956f22ca124a991a2382958090", original_documents=len(panels),
        observation_slots=len(facts), original_verified=sum(not f["missing_reason"] for f in facts),
        metric_slots=len(rows), numeric=len(rows)-sum(holds.values()), held=sum(holds.values()),
        hold_reasons=holds, canonical_admitted=0, production_rows=0))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("input", "shards", "output"):
        parser.add_argument("--"+arg, type=Path, required=True)
    args = parser.parse_args()
    print(build(args.input, args.shards, args.output))
