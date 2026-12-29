"""Offline #227 Q3 earnings. Use pinned scope62 companyfacts and shard, fresh --output.
Run at PR root with PYTHONPATH=scripts for scope52 and scope54 imports.
"""
import argparse
from collections import Counter
from decimal import Decimal, localcontext
import gzip
import json
from pathlib import Path
import re
import tarfile

import prepare_us_fundamental_q3_scope62 as q
from prepare_us_fundamental_eps_scope61 import check_unit

o, need = q.o, q.need
VERSION = "cs227-earnings-64.1.0"
PREFIX = "2026-12-29-us-earnings-scope64-"
NI, BASIC, DIL = ROLES = ("net_income", "eps_basic", "eps_diluted")
TAGS = {NI: "NetIncomeLoss", BASIC: "EarningsPerShareBasic", DIL: "EarningsPerShareDiluted"}
LABELS = {
    "0000008063": ("Net Income (Loss)", "Basic 1", "Diluted 1"),
    "0001034760": ("NET LOSS", "EARNINGS PER SHARE, BASIC AND DILUTED", "DILUTED EARNINGS PER SHARE"),
    "0001041024": ("Net Loss",) + ("Basic and Diluted Net Loss per Share",)*2,
    "0001706946": ("Net loss", "Basic and diluted", "Basic and diluted"),
    "0001769628": ("Net loss", "Net loss per share attributable to common stockholders, basic",
                   "Net loss per share attributable to common stockholders, diluted"),
    "0001899287": ("Net loss", "Basic and diluted", "Basic and diluted"),
}
CATALOG = dict(q.CATALOG,
    basis="Reported US GAAP NetIncomeLoss (not common allocation), basic and diluted EPS as presented "
          "in the same 10-Q including comparative recasts. No separate split adjustment, no EPS summation, "
          "share inference, forecast or valuation. Net margin uses scope62 as-filed revenue.",
    delta="Signed current minus comparative in native units, equal duration. Valid through losses and sign changes.")
MISSING = "no_distinct_diluted_quarter_fact_in_cache_or_original"


def select(cache, cik, role, kind, prior):
    start, end, _ = q.interval(cik, kind, prior)
    unit = "USD" if role == NI else "USD/shares"
    fields = ("start", "end", "accn", "filed", "fy", "fp", "form", "taxonomy", "tag", "unit")
    key = (start, end, q.SOURCES[cik]["accession"], q.FILED, 2026, "Q3", "10-Q", "us-gaap", TAGS[role], unit)
    hits = [r for r in cache["fields"][role] if tuple(r.get(k) for k in fields) == key]
    need(cache["cik"] == cik, "issuer")
    if (cik, role, kind) == ("0001041024", DIL, "quarterly"):
        need(not hits, "revisit_diluted_gap")
        return None
    need(len(hits) == 1 and Decimal(str(hits[0]["val"])).is_finite(), "unique_fiscal_tuple")
    return hits[0]


def amount(node):
    # Dual-tagged EPS uses one displayed decimal. Never infer a second role from a row label.
    if not len(node):
        return o.decimal_ix(node)[0]
    child = node[0]
    need(len(node) == 1 and child.tag == node.tag and not len(child)
         and not (node.text or "").strip() and not (child.tail or "").strip(), "nested_shape")
    ns, tag = o.qname(node, node.get("name"))
    ns2, tag2 = o.qname(child, child.get("name"))
    need(ns == ns2 and {tag, tag2} == {TAGS[BASIC], TAGS[DIL]}, "nested_eps_pair")
    def attributes(n):
        return {k: v for k, v in n.attrib.items() if k not in ("name", "id")}
    need(attributes(node) == attributes(child), "nested_basis")
    return o.decimal_ix(child)[0]


def hold_reason(r, occurrences):
    if r is None:
        need(not occurrences, "unexpected_original")
        return MISSING
    need(occurrences, "no_original")
    if any(Decimal(v["value"]) != Decimal(str(r["val"])) for v in occurrences):
        return "original_cache_value_conflict"
    return None


def observe(root, cache, cik, role, kind, prior):
    spec = q.SOURCES[cik]
    r = select(cache, cik, role, kind, prior)
    start, end, days = q.interval(cik, kind, prior)
    contexts = o.id_map(root.iter("{"+o.XBRLI+"}context"))
    units = o.id_map(root.iter("{"+o.XBRLI+"}unit"))
    occurrences, placements = [], []
    for node in root.iter("{"+o.IX+"}nonFraction"):
        ns, name = o.qname(node, node.get("name"))
        if name != TAGS[role] or not re.fullmatch(r"https?://fasb.org/us-gaap/[0-9]{4}", ns):
            continue
        ctx = contexts[node.get("contextRef")]
        if any(el.tag.endswith(("}segment", "}scenario")) for el in ctx.iter()):
            continue
        if o.context(ctx) != (cik, start, end):
            continue
        need(r is not None, "unexpected_diluted_original")
        check_unit(units[node.get("unitRef")], r["unit"])
        val = amount(node)
        fid = node.get("id")
        need(fid and len(root.xpath("//*[@id=$id]", id=fid)) == 1, "original_id")
        occurrences.append(dict(fact_id=fid, context=node.get("contextRef"), unit_ref=node.get("unitRef"),
                                value=str(val), decimals=node.get("decimals"), namespace=ns,
                                nested_id=node[0].get("id") if len(node) else None))
        table = next(node.iterancestors(q.sem.XHTML+"table"), None)
        if table is not None and o.digest(o.etree.tostring(table, with_tail=False, encoding="utf-8")) == spec["sha"]:
            placements.append(q.sem.exact_placement(root, node, spec, LABELS[cik][ROLES.index(role)]))
    need(len(placements) == int(r is not None), "displayed_row")
    reason = hold_reason(r, occurrences)
    body = dict(cik=cik, role=role, period_type=kind, comparative=prior, period_start=start, period_end=end,
                days=days, source_accession=spec["accession"], source_filing_date=q.FILED,
                cache_tuple=r, placement=placements[0] if placements else None, occurrences=occurrences,
                status="held" if reason else "source_exact_for_review", missing_reason=reason,
                canonical_eligible=False, canonical_admitted=False)
    return dict(observation_id=o.sha(body), **body)


def calculate(op, facts):
    if op != "delta":
        return q.calculate(op, facts)
    a, b = facts
    if a["missing_reason"] or b["missing_reason"]:
        return None, a["missing_reason"] or b["missing_reason"]
    if a["days"] != b["days"]:
        return None, "unequal_fiscal_duration_days"
    with localcontext() as ctx:
        ctx.prec = 50
        return Decimal(str(a["cache_tuple"]["val"])) - Decimal(str(b["cache_tuple"]["val"])), None


def metrics(cik, obs):
    index = {}
    for f in obs:
        body = dict(f)
        need(body.pop("observation_id") == o.sha(body) and f["cik"] == cik, "identity")
        key = role, kind, prior = f["role"], f["period_type"], f["comparative"]
        need(key not in index and role in (*ROLES, q.REV), "role_or_duplicate")
        need(q.interval(cik, kind, prior) == (f["period_start"], f["period_end"], f["days"]), "interval")
        r = f["cache_tuple"]
        (q.select if role == q.REV else select)({"cik": cik, "fields": {role: [r] if r else []}}, cik, *key)
        expected = None if role == q.REV else hold_reason(r, f["occurrences"])
        need(f["missing_reason"] == expected, "missing_status")
        index[key] = f
    need(len(index) == 16, "denominator")
    rows = []
    for kind in q.KINDS:
        def emit(name, op, keys, unit="ratio"):
            facts = [index[role, kind, prior] for role, prior in keys]
            first = facts[0]
            value, reason = calculate(op, facts)
            rows.append(dict(cik=cik, metric=name, period_type=kind, period_start=first["period_start"],
                             period_end=first["period_end"], currency="USD", unit=unit,
                             value=None if reason else str(value), missing_reason=reason,
                             status="held" if reason else "source_exact_for_review",
                             source_accession=q.SOURCES[cik]["accession"], source_filing_date=q.FILED,
                             source_type="actual_source_derived_nonproduction", formula_version=VERSION,
                             formula=CATALOG[op], operand_ids=[f["observation_id"] for f in facts],
                             independent_review="pending", canonical_eligible=False, canonical_admitted=False))
        for role in ROLES:
            pair = [(role, False), (role, True)]
            emit(role+"_yoy", "growth", pair)
            emit(role+"_yoy_delta", "delta", pair, "USD" if role == NI else "USD/shares")
        pair = [(role, prior) for prior in (False, True) for role in (NI, q.REV)]
        emit("net_margin", "margin", pair[:2])
        emit("net_margin", "margin", pair[2:])
        emit("net_margin_yoy_bps", "change", pair, "bps")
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
    obs = [observe(root, cache, cik, role, kind, prior)
           for kind in q.KINDS for role in ROLES for prior in (False, True)]
    rev = [q.observe(root, cache, cik, q.REV, kind, prior)
           for kind in q.KINDS for prior in (False, True)]
    return dict(schema_version=1, version=VERSION, cik=cik, catalog=CATALOG, source=meta,
                archive_member_pin=o.pin(member), archive_shard_sha256=q.SHARD, cache_pin=spec["cache"],
                cache_source=cache["source_url"], cache_source_sha256=cache["source_sha256"],
                observations=obs, scope62_revenue_operand_ids=[f["observation_id"] for f in rev],
                metrics=metrics(cik, obs+rev), canonical_admitted=0)


def build(inp, shards, out):
    need(not out.exists(), "immutable_output")
    path = shards/(q.SHARD+".tar")
    need(o.digest(path.read_bytes()) == q.SHARD, "shard_pin")
    with tarfile.open(path, "r:") as tar:
        panels = [panel(cik, inp, tar) for cik in q.SOURCES]
    facts = [f for p in panels for f in p["observations"]]
    rows = [r for p in panels for r in p["metrics"]]
    need(len({f["observation_id"] for f in facts}) == len(facts) == 72, "facts")
    need(len({(r["cik"], r["metric"], r["period_start"]) for r in rows}) == len(rows) == 108, "metrics")
    out.mkdir()
    pins = [o.write(out/(PREFIX+p["cik"]+".json"), p) for p in panels]
    holds = Counter(r["missing_reason"] for r in rows if r["missing_reason"])
    return o.write(out/(PREFIX+"receipt.json"), dict(
        schema_version=1, version=VERSION, panels=pins, catalog=CATALOG,
        parent="60d79f7533a9f90aa767e8ee314ae20959a316c4", lease=[8203249425, 8203249780, 8203250129],
        retained_asset="https://github.com/cstrohwork/aibank/releases/download/sec-history-raw-2026-11-13/sec-8e403f57947d9987cee7889d.tar",
        archive_shard_sha256=q.SHARD, cache_directory="CapitalSignal/data/fundamentals/companyfacts",
        observation_holds=sum(f["missing_reason"] is not None for f in facts),
        original_occurrences=sum(len(f["occurrences"]) for f in facts),
        source_cache_commit="8f96fa2bf771252d623bc7384345a23be181b8bd", original_documents=len(panels),
        scope62_receipt_sha256="13f10963cccd5827c7ff8dd4ec38bd39e87434cf43a078b72f0936aa3e4b4f54",
        reused_revenue_operands=sum(len(p["scope62_revenue_operand_ids"]) for p in panels),
        observation_slots=len(facts), original_verified=sum(f["missing_reason"] is None for f in facts),
        metric_slots=len(rows), numeric=len(rows)-sum(holds.values()), held=sum(holds.values()),
        hold_reasons=holds, canonical_admitted=0, production_rows=0))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("input", "shards", "output"):
        parser.add_argument("--"+arg, type=Path, required=True)
    args = parser.parse_args()
    print(build(args.input, args.shards, args.output))
