"""Offline AAPL bridge for #84. Neither a production selector nor an approval."""
from contextlib import closing
from datetime import datetime
from fractions import Fraction
import gzip
import json
import math
from pathlib import Path
import sqlite3
import sys
from time import perf_counter

sys.path.insert(0,str(Path(__file__).resolve().parent))
import us_aapl_q4_scope102 as q
from us_metric_dependencies_scope99 import check, line, read, sha

OLD = "85e53395e8bc501ed363e514440c13da546ccdde9e68c38ffc47d45fca7121cf"
NEW_FACTS = "ade6f81949e0f6ba938573c51b6864fb5043e397d5b1953f858e6ca600b444ce"
NEW_FILED = "9952320619a3eeb8734ff6e309497d1ed1753f1ec480ca207dbac8c225b47199"
REV = "5f7e0b3505391a0105afbad31c223b1f43df869f"
CONTROL = "6b5328913a1e633d7488492bd5f527f7f07092477cce747fa50ed361c34a7186"
FACT_PATH = "companyfacts/0000320193.json.gz"
FILE_PATH = "filed_statements/0000320193.json"


def extract(pack,policy):
    """Producer only. Minimize the two prior multi-issuer kits to this scope."""
    p = read(pack/"receipt.json",q.g.PACK)
    m = read(policy/"receipt.json",q.POLICY)
    check(p["generation"] == m["generation"],"pack generation")
    decisions = read(policy/"decisions.json",m["files"]["decisions.json"])
    reviews = read(policy/"review.json",m["files"]["review.json"])
    ops = read(pack/"operands.json",p["files"]["operands.json"])
    scope = [x for x in decisions if x["key"][:3] == [q.CIK,"quarterly",q.END]]
    controls = {str(x["slot"]):reviews[x["slot"]] for x in scope if x["slot"] is not None}
    inputs = {i:ops[i] for row in controls.values() for i in row["input_ids"]}
    check((len(scope),len(controls),len(inputs)) == (45,12,9),"scope")
    return line(dict(decisions=scope,controls=controls,inputs=inputs,generation=m["generation"]))


def cache_pair(root, fp, sp):
    raw = (root/FACT_PATH).read_bytes()
    check(sha(raw)==fp,"companyfacts bytes")
    facts = json.loads(gzip.decompress(raw))
    filed = read(root/FILE_PATH,sp)
    history = filed["quarterly_history"]
    check(history["source_sha256"] == fp and
          history["retrieved_at"] == facts["retrieved_at"],"history reference")
    return facts,filed


def compare_cache(old,new):
    # Preserve every observation, label, currency, URL and upstream SEC digest.
    # Only the validated compressed reference and two retrieval clocks may differ.
    def project(pair):
        facts,stmt = pair
        h = stmt["quarterly_history"]
        return line([{k:v for k,v in facts.items() if k!="retrieved_at"},
                     {k:v for k,v in stmt.items() if k not in ("retrieved_at","quarterly_history")},
                     {k:v for k,v in h.items() if k not in ("source_sha256","retrieved_at")}])
    check(project(old) == project(new),"cache content drift")
    for a,b in zip(old,new,strict=True):
        check(datetime.fromisoformat(a["retrieved_at"]) < datetime.fromisoformat(b["retrieved_at"]),
              "stale checkpoint")
    return sha(project(old))


def sql_statements(db,doc):
    refs = db.execute("SELECT kind,sha256 FROM source_file WHERE cik=? ORDER BY kind",(q.CIK,))
    check([tuple(r) for r in refs] == [("companyfacts",q.FACTS),("filed_statements",q.FILED)],
          "SQL source registry")
    matched = {}
    for row in db.execute("SELECT * FROM filed_statement WHERE cik=?",(q.CIK,)):
        period = doc["periods"][row["period_type"]]
        statement = period["statements"][row["statement"]]
        check(all(row[k]==period[k] for k in ("form","filed","accession","period_end")) and
              all(row[k]==statement[k] for k in ("title","source_url")) and
              line(json.loads(row["rows_json"])) == line(statement["rows"]), "SQL filed table")
        matched[row["period_type"]+"/"+row["statement"]] = sha(line(dict(row)))
    check(len(matched)==6,"missing SQL statement")
    return matched


NO_CELL = "six_month_sql_companyfacts_only"
GAP_INPUTS = {
    "capital_expenditure": ("capital_expenditure",),
    "depreciation_amortization": ("depreciation_amortization",),
    "operating_cash_flow": ("operating_cash_flow",),
    "free_cash_flow": ("operating_cash_flow","capital_expenditure"),
    "fcf_margin": ("operating_cash_flow","capital_expenditure"),
    "operating_income_plus_da_proxy": ("depreciation_amortization",),
}


def validate_links(proofs, evidence, facts):
    """Validate source identity, not just link counts. Zero is the first filed cell."""
    expected = {(metric,"qoq"):inputs for metric,inputs in GAP_INPUTS.items()}
    absent = {}
    zeros = total = missing = 0
    for proof in proofs:
        key = tuple(proof["key"][3:5])
        gaps = []
        for link in proof["links"]:
            total += 1
            cell = link["cell"]
            fact = facts[link["fact"]]
            check((link["reason"] is None)==(cell is not None),"reason/index mismatch")
            if cell is None:
                check(link["reason"]==NO_CELL and link["sign"]==-1 and
                      fact["accession"]=="0000320193-26-000013" and
                      fact["start_date"]=="2025-09-28" and fact["end_date"]=="2026-03-28",
                      "incorrect gap")
                gaps.append(fact["metric"])
                missing += 1
            else:
                check(type(cell) is int and 0<=cell<len(evidence) and
                      evidence[cell]["fact_sha256"]==link["fact"],"cell identity")
                zeros += cell==0
        if gaps:
            check(key not in absent,"duplicate gap")
            absent[key] = tuple(gaps)
    check(absent==expected and (total,zeros,missing)==(188,15,8),"unexpected gap population")
    return zeros,missing


def audit_row(row,operands,cells):
    """Reconcile actual economic amounts with exact fractions and retain fact-to-cell gaps."""
    flows,links = {},[]
    for oid in row["input_ids"]:
        obj = operands[oid]
        check(sha(line(obj)[:-1])==oid,"operand digest")
        v = obj["payload"]
        end = v["end_date"]
        metric = v["metric"]
        check(metric in q.FLOWS and (end,metric) not in flows, "operand collision")
        facts = v["inputs"]
        direct = end == "2026-06-27" and metric in q.INCOME
        check(len(facts)==(1 if direct else 2) and facts[0]["end_date"] == end,"flow span")
        value = 0
        for index,p in enumerate(facts):
            check(p["value"].is_integer() and p["unit"]=="USD" and p["metric"]==metric and
                  p["filed"] <= row["as_of"] and p["cik"]==q.CIK,"fact basis")
            key = sha(line(p))
            cell = cells.get(key)
            if cell is None:
                check(index==1 and metric in q.CASH and end=="2026-06-27" and
                      p["end_date"]=="2026-03-28" and p["accession"]=="0000320193-26-000013",
                      "unexplained missing filed cell")
            sign = -1 if index else 1
            value += sign*int(p["value"])
            links.append(dict(operand=oid,fact=key,sign=sign,accession=p["accession"],
                              filed=p["filed"],cell=cell,
                              reason=None if cell is not None else NO_CELL))
        check(v["value"]==value,"quarter amount")
        flows[end,metric] = Fraction(value)

    def amount(end):
        def get(name):
            return flows.pop((end,name))
        def fcf():
            return get("operating_cash_flow")-get("capital_expenditure")
        name = row["metric"]
        if name == "free_cash_flow":
            return fcf()
        if name == "operating_income_plus_da_proxy":
            return get("operating_income")+get("depreciation_amortization")
        if name.endswith("_margin"):
            numerator = fcf() if name=="fcf_margin" else get(
                {"net_margin":"net_income","operating_margin":"operating_income",
                 "gross_margin":"gross_profit"}[name])
            return numerator/get("revenue")
        return get(name)

    expected = amount("2026-09-26")
    calc = row["calculation"]
    margin = row["metric"].endswith("_margin")
    unit = "ratio" if margin else "USD"
    if calc != "actual":
        base = amount({"qoq":"2026-06-27","yoy":"2025-09-27"}[calc])
        if margin:
            expected,unit = (expected-base)*100,"percentage_points"
        else:
            check(expected>=0 and base>0,"growth sign")
            expected,unit = expected/base-1,"ratio"
    # This secondary rational check never substitutes for the exact file digests.
    check(not flows and row["unit"]==unit and math.isclose(float(expected),row["value"],
          rel_tol=0,abs_tol=1e-13),"arithmetic or unit")
    return dict(key=[row[k] for k in q.g.FIELDS],value=None,exportable=False,
                metric_sha256=sha(line(row)),links=links)


def replay(db_path,old_cache,current_cache,control_file):
    controls = read(control_file,CONTROL)
    old = cache_pair(old_cache,q.FACTS,q.FILED)
    new = cache_pair(current_cache,NEW_FACTS,NEW_FILED)
    semantic = compare_cache(old,new)
    rows,doc = q.sources(db_path,old_cache,controls["generation"])
    with closing(sqlite3.connect(db_path.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)) as db:
        db.row_factory = sqlite3.Row
        tables = sql_statements(db,doc)
    points = q.reconcile(rows)
    evidence = q.corroborate(points,doc)
    prior = {int(k):v for k,v in controls["controls"].items()}
    rebuilt = q.prepare(points,controls["decisions"],prior,controls["inputs"])
    rebuilt.update(facts={sha(line(p)):p for p in rows},statement_cells=evidence)
    pins = {k+".json":sha(line(v)) for k,v in rebuilt.items()}
    receipt = dict(scope="cs227-aapl-q4-residual-v1",generation=controls["generation"],
                   companyfacts=q.FACTS,filed=q.FILED,pack=q.g.PACK,policy=q.POLICY,
                   sql_cache_matches=len(rows),statement_cells=len(evidence),upstream_keys=45,
                   prior_controls=len(prior),derived_review_only=len(rebuilt["restricted"]),
                   unsupported=6,null_decisions=len(rebuilt["ledger"]),exportable=0,
                   approved=False,files=pins)
    check(sha(line(receipt))==OLD,"Scope102 replay mismatch")
    cells = {c["fact_sha256"]:i for i,c in enumerate(evidence)}
    proofs = []
    for item in rebuilt["ledger"]:
        d = item["upstream"]
        if item["candidate_index"] is not None:
            r = rebuilt["restricted"][item["candidate_index"]]["row"]
        elif d["slot"] is not None:
            r = prior[d["slot"]]
        else:
            check(d["key"][3] in q.HELD and d["reason"],"unsupported")
            continue
        proof = audit_row(r,rebuilt["operands"],cells)
        check(proof["key"]==d["key"],"decision order")
        proofs.append(proof)
    zeros,missing = validate_links(proofs,evidence,rebuilt["facts"])
    gaps = {x["fact"] for p in proofs for x in p["links"] if x["cell"] is None}
    check(len(proofs)==39 and len(gaps)==3,"lineage bounds")
    affected = sum(any(x["cell"] is None for x in p["links"]) for p in proofs)
    used_cells = {x["cell"] for p in proofs for x in p["links"] if x["cell"] is not None}
    public = dict(affected_rows=affected,used_cells=len(used_cells),
                  zero_index_links=zeros,missing_cell_links=missing,
                  scope="aapl-q4-sql-replay-103.2",checkpoint=REV,companyfacts=NEW_FACTS,
                  statements=NEW_FILED,semantic_sha256=semantic,control_sha256=CONTROL,
                  prior_receipt=OLD,sql=controls["generation"]["sha256"],sql_tables=len(tables),
                  matched_facts=len(rows),linked_cells=len(cells),six_month_cash_facts_no_cell=len(gaps),
                  review_arithmetic=len(proofs),new_admissions=0,denominator=45,unsupported=6,
                  exportable=0,approved=False,proof_sha256=sha(line(proofs)),tables_sha256=sha(line(tables)))
    # Use the original receipt filenames for exact join and replay checks.
    return {"proofs":proofs,"tables":tables,"receipt":public,
            "facts":rebuilt["facts"],"statement_cells":evidence,"ledger":rebuilt["ledger"]}


if __name__ == "__main__":
    start = perf_counter()
    if sys.argv[1]=="extract":
        data = extract(Path(sys.argv[2]),Path(sys.argv[3]))
        check(sha(data)==CONTROL,"control slice")
        with Path(sys.argv[4]).open("xb") as f:
            f.write(data)
    else:
        db,old,new,control,out = map(Path,sys.argv[1:])
        result = replay(db,old,new,control)
        out.mkdir(mode=0o700,exist_ok=False)
        for k,v in result.items():
            (out/(k+".json")).write_bytes(line(v))
    print(f"seconds={perf_counter()-start:.6f}")
