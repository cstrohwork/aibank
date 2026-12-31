"""Private KDP comparative evidence only. Preserve every Scope99 denial."""
import gzip
import json
from pathlib import Path
import sys
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parent))
import us_metric_dependencies_scope99 as g

check, line, sha = g.check, g.line, g.sha
CACHE = "60703ec82bad9fa4e076bb8f0b2554c1b8448e348e7674b92fe4e2d961203184"
CIK = "0001418135"
END = "2026-09-30"
CUTOFF = "2026-12-27"
DENIAL = "comparative_ytd_outside_statement_policy"
LEVELS = ("revenue", "operating_income", "gross_profit")
MARGINS = {"operating_margin":"operating_income", "gross_margin":"gross_profit",
           "fcf_margin":"free_cash_flow"}
Q3 = "0001418135-26-000066"
PREVIOUS = "0001418135-25-000125"


def proof(cache, obj, fy):
    payload = obj["payload"]
    name = payload["metric"]
    current, prior = payload["current"], payload["prior"]
    check(name in LEVELS and cache["cik"] == CIK and obj["kind"] == "same_filing_comparative_ytd",
          "bridge identity")
    tag = current["tag"]
    facts = []

    def point(start, end, period, accession=None):
        matches = [r for r in cache["fields"][name] if r.get("start") == start and
                   r["end"] == end and r["tag"] == tag and end <= r["filed"] <= CUTOFF and
                   (accession is None or r["accn"] == accession)]
        check(len(matches) == 1, "missing or ambiguous vintage")
        r = matches[0]
        check(r["form"] == ("10-K" if period == "FY" else "10-Q") and
              r["taxonomy"] == "us-gaap" and r["unit"] == "USD" and r["fp"] == period and
              r["fy"] == int(end[:4]) + (accession == Q3 and end.startswith("2025")) and
              type(r["val"]) is int, "fiscal basis")
        p = dict(metric=name, cik=CIK, taxonomy=r["taxonomy"], tag=tag, unit=r["unit"],
                 source_url=cache["source_url"], accession=r["accn"], filed=r["filed"],
                 form=r["form"], fiscal_year=r["fy"], fiscal_period=period,
                 start_date=start, end_date=end, frame=r.get("frame",""), value=float(r["val"]))
        facts.append(p)
        return p

    now = point("2026-01-01", END, "Q3", Q3)
    then = point("2025-01-01", "2025-09-30", "Q3", Q3)
    original = point("2025-01-01", "2025-09-30", "Q3", PREVIOUS)
    annual = point("2025-01-01", "2025-12-31", "FY")
    check(line([current, prior]) == line([now, then]) and now["filed"] == then["filed"]
          == "2026-11-09", "same filing")
    check(original["filed"] < annual["filed"] < then["filed"] and
          then["value"] == original["value"], "comparative drift")
    check(fy["method"] == "reported" and fy["metric"] == name and fy["inputs"] == [annual]
          and fy["value"] == annual["value"], "annual source")

    def quarters(y, ids):
        intervals = [("01-01","03-31"), ("04-01","06-30"), ("07-01","09-30")]
        return sum(point(y+s, y+e, "Q"+str(j), a)["value"]
                   for j, ((s,e),a) in enumerate(zip(intervals, ids, strict=True),1))

    old = quarters("2025-", ["0001418135-25-000061", "0001418135-25-000103", PREVIOUS])
    new = quarters("2026-", ["0001418135-26-000026", "0001418135-26-000051", Q3])
    check((old, new) == (original["value"], now["value"]), "quarter control")
    q4 = annual["value"] - old
    value = annual["value"] + now["value"] - then["value"]
    check(value == q4 + new, "bridge")
    return dict(metric=name, value=value, implied_q4=q4, source_ids=[sha(line(x)) for x in facts],
                facts=facts, basis=[name, tag, "USD"], statement_id=None, exportable=False)


def build(pack, dep, source, out):
    raw = source.read_bytes()
    check(sha(raw) == CACHE, "cache")
    cache = json.loads(gzip.decompress(raw))
    a, b = g.read(pack/"receipt.json",g.PACK), g.read(dep/"receipt.json",g.RECEIPT)
    check(b["pack"] == g.PACK and b["policy"] == g.POLICY and b["approved"] is False and
          a["generation"] == b["generation"] and a["cutoff"] == b["cutoff"] == CUTOFF, "pins")

    def load(root, meta, name):
        return g.read(root/name, meta["files"][name])

    ops = load(pack, a, "operands.json")
    metrics = {sha(line(x)): x for x in load(pack, a, "metrics.json")}
    deps = load(dep, b, "dependencies.json")
    decisions = load(dep, b, "decisions.json")
    selected = [x for x in decisions if x["reason"] == DENIAL]
    check(len(decisions) == 608 and len(selected) == 6, "coverage")
    rows = {}
    for d in selected:
        r = metrics[d["prior_sha256"]]
        name = r["metric"]
        check(name not in rows and [r[k] for k in g.FIELDS] == d["key"] ==
              [CIK,"ttm",END,name,"actual",CUTOFF,"cs227-actual-metric-batch-1.1.0"] and
              (r["start_date"],r["end_date"],r["currency"],r["status"]) ==
              ("2025-10-01",END,"USD","available") and d["slot"] is None and
              d["value"] is None and not d["exportable"] and r["input_ids"] == d["operand_ids"],
              "held key")
        rows[name] = r
    check(set(rows) == set(LEVELS) | set(MARGINS), "metric set")
    bridges, levels = {}, {}
    for name in LEVELS:
        r = rows[name]
        annual, oid = r["input_ids"]
        fy = ops[annual]["payload"]
        p = proof(cache, ops[oid], fy)
        check(deps[annual]["statement_id"] and deps[annual]["amount_sha256"] == g.amount(fy)
              and deps[oid]["statement_id"] is None and deps[oid]["reason"] == DENIAL and
              deps[oid]["source_ids"] == p["source_ids"][:2] and p["metric"] == name and
              p["value"] == r["value"] and p["basis"] == r["basis"] and r["unit"] == "USD"
              and r["method"] == "fy_plus_current_ytd_minus_comparative_ytd", "level")
        bridges[oid] = p
        levels[name] = r
    fcf, = [r for r in load(dep,b,"review.json") if r["cik"] == CIK and r["period_type"] == "ttm"
            and r["period_end"] == END and r["metric"] == "free_cash_flow" and r["calculation"] == "actual"]
    check(fcf["start_date"] == "2025-10-01" and fcf["as_of"] == CUTOFF and
          g.calculate(fcf,deps,ops) == fcf["value"], "cash flow")
    levels["free_cash_flow"] = fcf
    revenue = levels["revenue"]
    check(revenue["value"] > 0, "margin denominator")
    for name, left in MARGINS.items():
        r, numerator = rows[name], levels[left]
        check(r["method"] == "divide" and r["unit"] == "ratio" and
              r["basis"] == [name,numerator["basis"],revenue["basis"]] and
              r["input_ids"] == numerator["input_ids"] + revenue["input_ids"] and
              r["value"] == numerator["value"]/revenue["value"], "margin")
    ledger = []
    for d in selected:
        ids = d["operand_ids"]
        statements = [deps[i]["statement_id"] for i in ids if i not in bridges]
        needed = [i for i in ids if i in bridges]
        check(needed and statements and all(statements), "unbound")
        ledger.append(dict(decision=d, required_statements=statements, required_bridges=needed,
                           evidence=[sha(line(bridges[i])) for i in needed], approved=False))
    files = {}
    out.mkdir(mode=0o700)
    for name,obj in (("bridges.json",bridges), ("ledger.json",ledger), ("restricted.json",rows)):
        buf = line(obj)
        (out/name).write_bytes(buf)
        files[name] = sha(buf)
    receipt = dict(schema="us-kdp-ytd-100.1", pack=g.PACK, policy=g.POLICY, dependencies=g.RECEIPT,
                   cache=CACHE, generation=b["generation"], cutoff=CUTOFF, files=files,
                   keys=len(decisions), held=b["denied"], evidence_rows=len(ledger),
                   distinct_facts=len({i for x in bridges.values() for i in x["source_ids"]}),
                   statement_dependencies=len({i for x in ledger for i in x["required_statements"]}),
                   comparative_pairs=len(bridges), approved=False, admitted=0)
    (out/"receipt.json").write_bytes(line(receipt))
    return receipt


if __name__ == "__main__":
    start = perf_counter()
    sys.stdout.buffer.write(line(build(*map(Path,sys.argv[1:]))))
    print("seconds", round(perf_counter()-start,6), file=sys.stderr)
