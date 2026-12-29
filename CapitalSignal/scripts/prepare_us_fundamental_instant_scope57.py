"""Offline instant-only companion to #592. Nothing admitted or priced."""
import argparse
import gzip
import json
import tarfile
from collections import defaultdict
from decimal import Decimal, localcontext
from pathlib import Path

import prepare_us_fundamental_fy_current_original_scope56 as fy

o, sem, need = fy.o, fy.sem, fy.need
P = "2026-12-29-us-instant-scope57-"
A = "0001090872"
C = "0000356037"
TABLE = {A: "546963d0d64d9c8676ebdb0edce9eb8bbd73e16d0a901a8ede902e4452f6a951",
         C: "2f78516c6b2851e31b8fdd02ab31d391a6921c9afc4bae56bfe1ed8e95c62b04"}
COVER = {A: "2026-12-10", C: "2026-12-16"}
FIELDS = {
    "assets": ("Assets", "Total assets"),
    "liabilities": ("Liabilities", "Total liabilities"),
    "equity": ("StockholdersEquity", None),
    "current_assets": ("AssetsCurrent", "Total current assets"),
    "current_liabilities": ("LiabilitiesCurrent", "Total current liabilities"),
    "cash_and_equivalents": ("CashAndCashEquivalentsAtCarryingValue", "Cash and cash equivalents"),
}
DEBT = {"displayed_short_term_debt": ("ShortTermBorrowings", "Short-term debt"),
        "displayed_long_term_debt": ("LongTermDebt", "Long-term debt")}
CATALOG = {
    "version": "cs227-instant-scope57-1.0.0",
    "source_type": "reported_actual",
    "yoy": "same 10-K displayed consecutive fiscal closes, current / prior - 1; positive prior, nonnegative current",
    "current_ratio": "current assets / positive current liabilities",
    "working_capital": "current assets less current liabilities; includes cash and current debt",
    "shares": "as filed only, not split-adjusted. DEI cover date separate from balance sheet. Rounded or hidden shares never exact units.",
    "debt": "A displayed debt lines only, not exhaustive EV debt. No inferred zero for missing components.",
    "availability": "retrospective comparatives available from official filing only, not historical as-of prices",
}
X = "{"+o.XBRLI+"}"
IX = "{"+o.IX+"}"
GAAP = "http://fasb.org/us-gaap/2026"
DEI = "http://xbrl.sec.gov/dei/2026"


def instant(c):
    entity = o.direct(c, X+"entity")
    period = o.direct(c, X+"period")
    ident = o.direct(entity, X+"identifier")
    need(ident.get("scheme") == "http://www.sec.gov/CIK", "scheme")
    need(len(c) == 2 and len(entity) == len(period) == 1, "not_plain_instant")
    return o.striptext(ident), o.day(o.striptext(o.direct(period, X+"instant")))


def serialized(node):
    return o.digest(o.etree.tostring(node, encoding="utf-8", with_tail=False))


def index(root, cik):
    contexts = o.id_map(root.iter(X+"context"))
    units = o.id_map(root.iter(X+"unit"))
    result = defaultdict(list)
    for n in root.iter(IX+"nonFraction"):
        context = contexts[n.get("contextRef")]
        if context.find(".//"+X+"segment") is not None or context.find(X+"scenario") is not None:
            continue
        if context.find(X+"period/"+X+"instant") is None:
            continue
        owner, date = instant(context)
        need(owner == cik, "entity")
        ns, tag = o.qname(n, n.get("name"))
        result[ns, tag, date].append((n, context, units[n.get("unitRef")]))
    return result


def numeric(n):
    if not len(n):
        return o.decimal_ix(n)[0]
    # Exact outer outstanding/inner issued overlap in Agilent's comparative column.
    need(n.get("id") == "f-215" and len(n) == 1 and n[0].get("id") == "f-216"
         and o.qname(n[0], n[0].get("name")) == (GAAP, "CommonStockSharesIssued")
         and not (n.text or "").strip() and not (n[0].tail or "").strip()
         and all(n.get(k) == n[0].get(k) for k in
                 ("contextRef", "unitRef", "format", "scale", "sign", "decimals")), "nested")
    return o.decimal_ix(n[0])[0]


def reconcile(cache, field, tag, date, meta, unit, taxonomy, value):
    hits = [x for x in cache["fields"].get(field, []) if
            (x.get("start"), x["tag"], x["end"], x["form"], x["accn"], x["filed"],
             x["unit"], x["taxonomy"]) ==
            (None, tag, date, "10-K", meta["accession"], meta["official_filing_date"], unit, taxonomy)]
    if field in DEBT:
        need(not any(x["tag"] == tag and x["accn"] == meta["accession"] and x["end"] == date
                     for values in cache["fields"].values() for x in values), "debt_absence")
    else:
        need(hits and {Decimal(str(x["val"])) for x in hits} == {value}, "normalized_tuple")
    return hits


def observe(idx, meta, cache, role, tag, label, date):
    cik = meta["cik"]
    cover = role == "cover_shares"
    shares = cover or role == "shares_outstanding"
    unit = "shares" if shares else "USD"
    taxonomy = "dei" if cover else "us-gaap"
    items = idx[DEI if cover else GAAP, tag, date]
    need(items, "missing_instant_"+role)
    values, witnesses, placements = set(), [], []
    for n, context, u in items:
        need(o.unit(u) == ((o.XBRLI, "shares") if shares else (o.ISO, "USD")), "unit")
        v = numeric(n)
        values.add(v)
        hidden = any(t.tag == IX+"hidden" for t in n.iterancestors())
        witnesses.append(dict(fact_id=n.get("id"), context_id=n.get("contextRef"),
                              unit_id=n.get("unitRef"), decimals=n.get("decimals"),
                              hidden=hidden, value=str(v), fact_sha256=serialized(n),
                              context_sha256=serialized(context), unit_sha256=serialized(u)))
        if cover:
            text = sem.text(n.getparent())
            need(not hidden and n.get("decimals") == "0" and "common stock" in text.lower()
                 and "outstanding" in text.lower(), "cover_statement")
            placements.append(dict(cover_text=text, displayed_fact_id=n.get("id")))
        elif shares and hidden:
            need(cik == C and date == "2026-09-30" and n.get("decimals") == "-3",
                 "unexpected_hidden")
            placements.append(dict(held="hidden_rounded_share_count", displayed_fact_id=None))
        else:
            table = next((t for t in n.iterancestors() if t.tag == sem.XHTML+"table"), None)
            if table is None or serialized(table) != TABLE[cik]:
                continue
            if shares:
                row = next(x for x in n.iterancestors() if x.tag == sem.XHTML+"tr")
                label = sem.text(row[0])
                need("issued and outstanding" in label and "Common stock" in label, "share_line")
            spec = dict(sha=TABLE[cik], caption="CONSOLIDATED BALANCE SHEETS" if cik == A else None)
            if cik == C:
                need(any(sem.text(h) == "CONSOLIDATED BALANCE SHEETS"
                         for h in table.itersiblings(preceding=True)), "balance_heading")
            placement = sem.exact_placement(n.getroottree().getroot(), n, spec, label)
            placement["statement_caption"] = "CONSOLIDATED BALANCE SHEETS"
            placements.append(placement)
    need(len(values) == len(placements) == 1, "conflicting_or_unplaced_"+role)
    value = values.pop()
    if shares:
        need(value > 0 and value == value.to_integral_value(), "share_count")
    hits = reconcile(cache, "shares_outstanding" if shares else role, tag, date,
                     meta, unit, taxonomy, value)
    held = shares and (any(w["hidden"] or w["decimals"] != "0" for w in witnesses))
    fact = dict(cik=cik, accession=meta["accession"], filed=meta["official_filing_date"],
                form="10-K", taxonomy=taxonomy, tag=tag, start_date=None, end_date=date,
                unit=unit, value=format(value, "f"))
    item = dict(role=role, source_fact=fact, value=fact["value"], occurrences=witnesses,
                placement=placements[0], cache_matches=hits, canonical_eligible=False,
                canonical_admitted=False, valuation_eligible=False,
                status="held_share_precision_or_visibility" if held else "source_exact_for_review")
    return dict(observation_id=o.sha(item), **item)


def calculate(name, a, b, meta, date, prior=None):
    for x, end in [(a, date), (b, prior or date)]:
        f = x["source_fact"]
        need((f["cik"], f["accession"], f["end_date"], f["unit"], x["status"]) ==
             (meta["cik"], meta["accession"], end, "USD", "source_exact_for_review"), "alignment")
    x, y = Decimal(a["value"]), Decimal(b["value"])
    reason = None
    with localcontext() as ctx:
        ctx.prec = 50
        if prior:
            need(a["role"] == b["role"] and name == a["role"]+"_yoy" and
                 (date, prior) == tuple(p[1] for p in fy.SOURCES[meta["cik"]]["periods"][:2]), "fy")
            if y <= 0 or x < 0:
                reason = "zero_prior" if not y else "sign_change" if x*y < 0 else "negative_basis"
            value = None if reason else x/y-1
        else:
            need((a["role"], b["role"]) == ("current_assets", "current_liabilities")
                 and name in ("current_ratio", "working_capital"), "liquidity")
            if name == "working_capital":
                value = x-y
            elif y > 0:
                value = x/y
            else:
                value, reason = None, "nonpositive_current_liabilities"
    return dict(cik=meta["cik"], metric=name, period_type="instant", period_start=None,
                period_end=date, prior_period=prior, currency="USD",
                unit="USD" if name == "working_capital" else "ratio",
                value=format(value, "f") if value is not None else None, missing_reason=reason,
                status="held" if reason else "source_exact_for_review",
                source_accession=meta["accession"], source_filing_date=meta["official_filing_date"],
                formula_version=CATALOG["version"], formula=CATALOG["yoy" if prior else name],
                operand_ids=[a["observation_id"], b["observation_id"]], independent_review="pending",
                canonical_eligible=False, canonical_admitted=False, valuation_eligible=False)


def check_identity(obs):
    need(Decimal(obs["assets"]["value"]) == Decimal(obs["liabilities"]["value"]) +
         Decimal(obs["equity"]["value"]), "unbalanced")


def panel(root, meta, cache):
    cik = meta["cik"]
    idx = index(root, cik)
    current, prior = fy.SOURCES[cik]["periods"][:2]
    need(fy.fiscal_pair(current, prior) and current[1] == meta["filing_report_period"]
         < COVER[cik] <= meta["acceptance_local_sec"][:10], "dates")
    fields = dict(FIELDS)
    fields["equity"] = ("StockholdersEquity", "Total stockholders' equity" if cik == A
                        else "Total shareholders’ equity")
    if cik == A:
        fields.update(DEBT)
    obs, facts, rows = {}, [], []
    for date in (current[1], prior[1]):
        d = obs[date] = {k: observe(idx, meta, cache, k, tag, label, date)
                         for k, (tag, label) in fields.items()}
        check_identity(d)
        facts.extend(d.values())
        facts.append(observe(idx, meta, cache, "shares_outstanding", "CommonStockSharesOutstanding", None, date))
        for k in ("working_capital", "current_ratio"):
            rows.append(calculate(k, d["current_assets"], d["current_liabilities"], meta, date))
    for k in fields:
        rows.append(calculate(k+"_yoy", obs[current[1]][k], obs[prior[1]][k], meta, current[1], prior[1]))
    cover = observe(idx, meta, cache, "cover_shares", "EntityCommonStockSharesOutstanding", None, COVER[cik])
    facts.append(cover)
    held = [dict(metric=k, value=None, status="held", missing_reason=reason, valuation_eligible=False,
                 source_accession=meta["accession"], source_filing_date=meta["official_filing_date"],
                 cover_observation_id=cover["observation_id"], shares_as_of=COVER[cik],
                 price_date=None, split_basis=None, canonical_admitted=False)
            for k, reason in [("market_cap", "no_authorized_aligned_price_class_and_split_evidence"),
                              ("enterprise_value", "market_cap_and_complete_debt_preferred_nci_bridge_unverified")]]
    excluded = [x for x in cache["fields"]["equity"] if x["accn"] == meta["accession"]
                and x["end"] in obs and x["tag"] != "StockholdersEquity"]
    rejected = []
    for x in excluded:
        nodes = idx[GAAP, x["tag"], x["end"]]
        need(len(nodes) == 1, "alternate_equity_context")
        n, context, unit = nodes[0]
        need(o.unit(unit) == (o.ISO, "USD") and numeric(n) == x["val"], "alternate_value")
        table = next(t for t in n.iterancestors() if t.tag == sem.XHTML+"table")
        d = obs[x["end"]]
        residual = Decimal(d["assets"]["value"]) - Decimal(d["liabilities"]["value"]) - x["val"]
        need(residual != 0 and serialized(table) != TABLE[cik], "alternate_equity_review")
        rejected.append(dict(cache_row=x, fact_id=n.get("id"), context_id=n.get("contextRef"),
                             context_sha256=serialized(context), fact_sha256=serialized(n),
                             table_sha256=serialized(table), residual_if_substituted_usd=format(residual, "f"),
                             status="excluded_for_balance_sheet_equity_only", canonical_admitted=False))
    return dict(schema_version=1, source=meta, source_facts=facts, derived_rows=rows,
                excluded_alternate_equity_cache_rows=rejected,
                exclusion_reason="not_displayed_total_stockholders_equity_do_not_coalesce",
                valuation_holds=held, catalog=CATALOG, canonical_admitted=0, independent_review="pending")


def build(inp, ledger, shards, out):
    need(not out.exists(), "immutable")
    lb = ledger.read_bytes()
    lp = sem.pin_match(lb, fy.LEDGER)
    records = json.loads(gzip.decompress(lb))
    path = shards/(fy.SHARD+".tar")
    need(o.digest(path.read_bytes()) == fy.SHARD, "shard")
    panels = {}
    with tarfile.open(path, "r:") as tar:
        for cik, s in fy.SOURCES.items():
            acc = s["accession"]
            r = records[acc]
            need((r["status"], r["cik"], r["release_asset_sha256"]) == ("archived", cik, fy.SHARD), "ledger")
            b = (inp/(acc+".txt.gz")).read_bytes()
            members = [m for m in tar.getmembers() if m.name == r["raw_file"]]
            need(o.digest(b) == s["member"] and len(members) == 1 and tar.extractfile(members[0]).read() == b, "member")
            cb = (inp/(cik+".json.gz")).read_bytes()
            cp = sem.pin_match(cb, s["cache"])
            cache = json.loads(gzip.decompress(cb))
            need(cache["cik"] == cik, "cache")
            root, meta = fy.parse_10k(gzip.decompress(b), r)
            panels[cik] = dict(panel(root, meta, cache), source_cache_pin=cp,
                               source_cache_retrieved_at=cache["retrieved_at"], archive_member_pin=o.pin(b),
                               archive_shard_sha256=fy.SHARD)
    facts = [x for p in panels.values() for x in p["source_facts"]]
    rows = [x for p in panels.values() for x in p["derived_rows"]]
    counts = dict(observations=len(facts), normalized_matches=sum(bool(x["cache_matches"]) for x in facts),
                  held_shares=sum(x["status"].startswith("held") for x in facts),
                  excluded_equity=sum(len(p["excluded_alternate_equity_cache_rows"]) for p in panels.values()),
                  numeric=sum(x["value"] is not None for x in rows),
                  valuation_holds=sum(len(p["valuation_holds"]) for p in panels.values()))
    need(counts == dict(observations=34, normalized_matches=30, held_shares=2, excluded_equity=2,
                        numeric=22, valuation_holds=4) and len(rows) == 22, "conservation")
    out.mkdir()
    pins = [o.write(out/(P+k+".json"), p) for k, p in panels.items()]
    return o.write(out/(P+"receipt.json"), dict(schema_version=1, catalog=CATALOG, counts=counts,
                   metric_denominator=26, panels=pins, ledger_pin=lp, source_cache_commit=fy.CACHE,
                   source_cache_tree=fy.TREE, main="03f82e144ff10c358764a511f0d153c3a6beb17b",
                   registry="b50f9692efee537a6f2e65bcea8cc77e52f795cb", lease=[8192107063,8192107496,8192108050],
                   parent="5693f9092dbbc9c46e14401a72bfee4231f2c19a", canonical_admitted=0,
                   production_rows=0, independent_review="pending", scope_remaining=0))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for arg in ("input", "ledger", "shards", "output"):
        parser.add_argument("--"+arg, type=Path, required=True)
    args = parser.parse_args()
    print(build(args.input, args.ledger, args.shards, args.output))
