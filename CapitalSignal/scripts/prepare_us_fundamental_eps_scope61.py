"""Offline #227 handoff to #84. Run with --input and --shards from #591, --output NEW_DIR."""
import argparse
import gzip
import json
import re
import tarfile
from decimal import Decimal, localcontext
from pathlib import Path

import prepare_us_fundamental_ytd_scope60 as y

q = y.q
o = q.orig
need = o.need
VERSION = "cs227-eps-61.1.0"
PREFIX = "2026-12-29-us-eps-scope61-"
PARENT_RECEIPT = "64c4ad8fdf31ad79673f46856b4342ff2938b8c4ade67c6fbbd9763b37afe1a2"
BASIC, DILUTED = "eps_basic", "eps_diluted"
SGA, REV = "selling_general_administrative", "revenue"
ROLES = {
    BASIC: ("EarningsPerShareBasic", "USD/shares", "Basic", "Basic earnings per share"),
    DILUTED: ("EarningsPerShareDiluted", "USD/shares", "Diluted", "Diluted earnings per share"),
    SGA: ("SellingGeneralAndAdministrativeExpense", "USD",
          "Selling, general and administrative expenses", "Selling, general and administrative expenses"),
    REV: ("Revenues", "USD", q.KMX[REV][1], q.PAYX[REV][1]),
}
CATALOG = {
    "growth": "Current / prior - 1 on same 10-Q, same role and duration class. "
              "Reported EPS as presented including comparatives. No separate split adjustment or share inference.",
    "expense_ratio": "Reported SG&A expense / consolidated Revenues for matching period, positive revenue.",
    "change_bps": "10000 * (current expense ratio - prior expense ratio). Positive means higher expense share.",
    "basis": "As filed 2026-12-22 only. No sum of EPS, share proxy, price, forecast or subsequent-vintage assertion.",
}


def check_unit(u, expected):
    if expected == "USD":
        need(o.unit(u) == (o.ISO, "USD"), "currency")
        return
    ns = "{"+o.XBRLI+"}"
    need(expected == "USD/shares" and len(u) == 1, "per_share_unit")
    div = o.direct(u, ns+"divide")
    need(len(div) == 2, "divide_arity")
    for part, wanted in (("unitNumerator", (o.ISO, "USD")), ("unitDenominator", (o.XBRLI, "shares"))):
        side = o.direct(div, ns+part)
        need(len(side) == 1, "single_measure")
        measure = o.direct(side, ns+"measure")
        need(len(measure) == 0 and o.qname(measure, o.striptext(measure)) == wanted, part)


def bounds(cik, kind, i):
    need(cik in q.SOURCES and kind in ("quarterly", "ytd") and i in (0, 1), "period_key")
    return q.PERIODS[i] if kind == "quarterly" else y.periods(cik)[("now", "then")[i]][:2]


def select(cache, cik, role, kind, i):
    s = q.SOURCES[cik]
    keys = ("start", "end", "accn", "fy", "fp", "filed", "form", "taxonomy", "tag", "unit")
    wanted = (*bounds(cik, kind, i), s["accession"], 2027, s["fiscal_quarter"],
              "2026-12-22", "10-Q", "us-gaap", *ROLES[role][:2])
    hits = [r for r in cache["fields"][role] if tuple(r.get(k) for k in keys) == wanted]
    need(cache["cik"] == cik and len(hits) == 1, "unique_fiscal_tuple")
    need(Decimal(str(hits[0]["val"])).is_finite(), "nonfinite")
    return hits[0]


def observe(root, cache, cik, role, kind, i):
    r = select(cache, cik, role, kind, i)
    spec = q.TABLES["kmx" if cik == y.KMX else "payx"]
    label = ROLES[role][2 if cik == y.KMX else 3]
    contexts = o.id_map(root.iter("{"+o.XBRLI+"}context"))
    units = o.id_map(root.iter("{"+o.XBRLI+"}unit"))
    occurrences, displayed = [], []
    for node in root.iter("{"+o.IX+"}nonFraction"):
        ns, name = o.qname(node, node.get("name"))
        if name != r["tag"] or not re.fullmatch(r"https?://fasb.org/us-gaap/[0-9]{4}", ns):
            continue
        ctx = contexts[node.get("contextRef")]
        if any(el.tag.endswith(("}segment", "}scenario")) for el in ctx.iter()):
            continue
        if o.context(ctx) != (cik, r["start"], r["end"]):
            continue
        check_unit(units[node.get("unitRef")], r["unit"])
        value = o.decimal_ix(node)[0]
        need(value == Decimal(str(r["val"])), "original_cache_disagreement")
        fid = node.get("id")
        need(fid and len(root.xpath("//*[@id=$id]", id=fid)) == 1, "original_id")
        occurrences.append(dict(fact_id=fid, context=node.get("contextRef"), unit_ref=node.get("unitRef"),
                                value=str(value), decimals=node.get("decimals"), namespace=ns))
        table = next(node.iterancestors(q.sem.XHTML+"table"), None)
        if table is not None and o.digest(o.etree.tostring(table, encoding="utf-8", with_tail=False)) == spec["sha"]:
            displayed.append(q.sem.exact_placement(root, node, spec, label))
    need(len(displayed) == 1, "unique_statement_location")
    item = dict(cik=cik, role=role, period_type=kind, comparative=bool(i), cache_tuple=r,
                placement=displayed[0], occurrences=occurrences, status="source_exact_for_review",
                canonical_eligible=False, canonical_admitted=False)
    return dict(observation_id=o.sha(item), **item)


def compute(op, amounts):
    with localcontext() as ctx:
        ctx.prec = 50
        if op == "change_bps":
            cur, a = y.ratio(*amounts[:2])
            prior, b = y.ratio(*amounts[2:])
            return (None, a or b) if a or b else ((cur-prior)*10000, None)
        need(op in ("growth", "expense_ratio"), "operation")
        return y.ratio(*amounts, growth=op == "growth")


def metrics(cik, observations):
    index = {}
    for obs in observations:
        body = dict(obs)
        need(body.pop("observation_id") == o.sha(body) and obs["cik"] == cik, "identity")
        key = obs["role"], obs["period_type"], int(obs["comparative"])
        r = obs["cache_tuple"]
        select(dict(cik=cik, fields={key[0]: [r]}), cik, *key)
        need(key not in index and obs["status"] == "source_exact_for_review", "duplicate_or_held")
        index[key] = obs
    need(len(index) == 16, "fact_denominator")
    rows = []
    for kind in ("quarterly", "ytd"):
        def emit(name, op, i, keys):
            facts = [index[role, kind, j] for role, j in keys]
            result, reason = compute(op, [Decimal(str(f["cache_tuple"]["val"])) for f in facts])
            start, end = bounds(cik, kind, i)
            rows.append(dict(cik=cik, metric=name, period_type=kind, period_start=start, period_end=end,
                             currency="USD", unit="bps" if op == "change_bps" else "ratio",
                             value=None if reason else str(result), missing_reason=reason,
                             status="held" if reason else "source_exact_for_review",
                             source_accession=q.SOURCES[cik]["accession"], source_filing_date="2026-12-22",
                             source_type="actual_source_derived_nonproduction", formula_version=VERSION,
                             formula=CATALOG[op], operand_ids=[f["observation_id"] for f in facts],
                             independent_review="pending", canonical_eligible=False, canonical_admitted=False))
        for role in (BASIC, DILUTED, SGA):
            emit(role+"_yoy", "growth", 0, [(role, 0), (role, 1)])
        for i in (0, 1):
            emit(SGA+"_to_revenue", "expense_ratio", i, [(SGA, i), (REV, i)])
        emit(SGA+"_to_revenue_yoy_bps", "change_bps", 0, [(SGA, 0), (REV, 0), (SGA, 1), (REV, 1)])
    return rows


def panel(cik, inp, shards, parent):
    s = q.SOURCES[cik]
    meta = parent["source"]
    path = shards/(s["shard"]+".tar")
    need(o.digest(path.read_bytes()) == s["shard"] == parent["archive_shard_sha256"], "shard")
    name = "history/raw/2026/"+cik+"/"+s["accession"]+".txt.gz"
    with tarfile.open(path, "r:") as t:
        members = [m for m in t.getmembers() if m.name == name]
        need(len(members) == 1 and members[0].isfile(), "original_member")
        member = t.extractfile(members[0]).read()
    need(o.pin(member) == parent["archive_member_pin"] and o.digest(member) == s["member"], "member_pin")
    root, actual = o.parse_archive(gzip.decompress(member), dict(meta, sha256=meta["raw_sha256"],
                                                               filing_date="2026-12-22"))
    need(actual == meta and meta["cik"] == cik and meta["accession"] == s["accession"]
         and meta["filing_report_period"] == "2026-11-30", "source_header")
    raw = (inp/(cik+".json.gz")).read_bytes()
    cp = q.pin_match(raw, s["cache"])
    cache = json.loads(gzip.decompress(raw))
    obs = [observe(root, cache, cik, role, kind, i)
           for role in ROLES for kind in ("quarterly", "ytd") for i in (0, 1)]
    return dict(schema_version=1, version=VERSION, cik=cik, catalog=CATALOG, source=meta,
                archive_member_pin=o.pin(member), archive_shard_sha256=s["shard"], cache_pin=cp,
                cache_source=cache["source_url"], cache_source_sha256=cache["source_sha256"],
                observations=obs, metrics=metrics(cik, obs), canonical_admitted=0)


def build(inp, shards, out):
    need(not out.exists(), "immutable_output")
    base = Path(__file__).resolve().parents[1]/"validation"
    raw = (base/(y.PREFIX+"receipt.json")).read_bytes()
    need(o.digest(raw) == PARENT_RECEIPT, "parent_receipt")
    panels = []
    for p in json.loads(raw)["panels"]:
        data = (base/p["path"]).read_bytes()
        need(o.digest(data) == p["sha256"], "parent_panel")
        parent = json.loads(data)
        panels.append(panel(parent["cik"], inp, shards, parent))
    rows = [r for p in panels for r in p["metrics"]]
    need(len(rows) == len({(r["cik"], r["metric"], r["period_start"]) for r in rows}) == 24, "slots")
    out.mkdir()
    pins = [o.write(out/(PREFIX+p["cik"]+".json"), p) for p in panels]
    return o.write(out/(PREFIX+"receipt.json"), dict(
        schema_version=1, version=VERSION, panels=pins, catalog=CATALOG,
        parent="fdc7e9b35b1606d719620c0a60a8c2aeca427874", parent_receipt_sha256=PARENT_RECEIPT,
        lease=[8198770043, 8198770347, 8198770634], source_cache_commit=q.CACHE, source_cache_tree=q.TREE,
        original_documents=2, original_verified=sum(len(p["observations"]) for p in panels),
        reused_revenue_controls=8, metric_slots=len(rows), numeric=sum(r["value"] is not None for r in rows),
        held=sum(r["value"] is None for r in rows), canonical_admitted=0, production_rows=0))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("input", "shards", "output"):
        parser.add_argument("--"+arg, type=Path, required=True)
    args = parser.parse_args()
    print(build(args.input, args.shards, args.output))
