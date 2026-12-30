"""Offline exact row decisions for #84. Never authorize by shared operand."""
import argparse
import sys
from collections import Counter
from pathlib import Path

import prepare_us_fundamental_gateselect_scope83 as prior
from prepare_us_fundamental_gated_scope82 import ROOT, PINS, check, encode, read, sha, index

PARENT = "a38c4fbd7c59e165fb12eefd87f4aa70f02bd5a1"
MAIN = "b3c3bb6b09bcdce003aedab6328430e01670c909"
GATE = "validation/2026-12-30-us-gateselect-scope83.json"
PIN = "259d38e2bb46464a17362c5bb39beeb2115d171e"
DAYS = (prior.FILED, prior.CUTOFF)
MARGINS = {"gross_margin","operating_margin","net_margin"}


def identity(m):
    return (m["cik"],m["source_accession"],m["source_filing_date"],m["period_type"],
            m["period_start"],m["period_end"],m["metric"])


def authorize_review(m, record):
    """Only a pinned exact quarterly review match. Never production clearance."""
    check(list(identity(m)) == record["key"] and sha(encode(m)) == record["output_sha256"],
          "row mismatch")
    return record["decision"] == "quarterly_review" and m["value"] is not None


def verify_review_set(payload, receipt, trusted):
    """Check an exact private quarterly subset, independently pinned and order-free."""
    import json
    check(sha(receipt)==trusted, "untrusted receipt")
    rows = [r for p in json.loads(receipt)["issuers"] for r in p["rows"]]
    check(len(index(rows,"output_sha256"))==216, "invalid receipt")
    required = {tuple(r["key"]):r for r in rows if r["decision"]=="quarterly_review"}
    check(len(required)==55, "review denominator")
    for m in payload:
        k=identity(m)
        check(k in required and authorize_review(m,required.pop(k)), "unexpected row")
    check(not required, "missing rows")


def views(native, source, cik, ends):
    result = {}
    for day in DAYS:
        for end in sorted(ends):
            view = native.normalized_statements(source,cik,"quarterly",day,end)
            summary = native.metrics(source,cik,"quarterly",day,end,normalized_view=view)
            rows = index(view["statements"]["income_statement"],"metric")
            result[day,end] = ({k:v["observation"] for k,v in rows.items()},summary["derived"])
    return result


def matches(point, obs):
    return bool(obs and obs["method"]=="reported" and obs["inputs"]==[point]
                and all(obs[k]==point[k] for k in ("start_date","end_date","value","unit")))


def assess(m, gate, facts, scans, survivors):
    digest = sha(encode(m))
    check(digest==gate["output_sha256"] and m["operand_ids"]==gate["operand_ids"]
          and not m["canonical_eligible"] and not m["canonical_admitted"],"decision lineage")
    held = m["value"] is None
    quarter = m["period_type"]=="quarterly"
    check(gate["status"]==("preserve_null" if held else
          "quarterly_match" if quarter else "nine_month_raw_only"),"parent gate")
    margin = quarter and m["metric"] in MARGINS
    decision = "preserve_null" if held else "quarterly_review" if quarter else "nine_month_hold"
    evidence = {}
    for day in DAYS if quarter else ():
        calc = scans[day,m["period_end"]][1][m["metric"]] if margin else None
        if held:
            if margin:
                evidence[day] = "native_value_veto" if calc is not None else "unavailable"
            continue
        points = [facts[k] for k in m["operand_ids"]]
        ok = all(matches(p,scans[day,p["end_date"]][0].get(p["metric"])) for p in points)
        if margin:
            ok = ok and bool(calc and calc["inputs"]==points and calc["unit"]==m["unit"]
                             and calc["period_end"]==m["period_end"]
                             and calc["start_date"]==m["period_start"]
                             and calc["value"]==float(m["value"]))
        evidence[day] = "match" if ok else "normalized_mismatch"
        if not ok:
            decision = "normalized_hold"
    return dict(key=list(identity(m)),output_sha256=digest,decision=decision,
                parent_reason=m["missing_reason"],evidence=evidence,
                shared_held_operand=held and bool(survivors.intersection(m["operand_ids"])))


def panel(native,cache_dir,issuer,gate):
    cik = issuer["cik"]
    path = f"data/fundamentals/companyfacts/{cik}.json.gz"
    cache,pin = read(cache_dir/Path(path).name,PINS[path])
    check(pin==gate["cache_sha256"]==issuer["cache_sha256"] and
          gate["source"]==issuer["source"] and cache["cik"]==cik,"issuer")
    facts,ends = {},set()
    for path,expected in issuer["input_sha256"].items():
        data,h = read(ROOT/path,PINS[path])
        check(h==expected and data["source"]==issuer["source"],"panel")
        for o in data["observations"]:
            if o["period_type"]!="quarterly":
                continue
            ends.add(o["period_end"])
            k = o["observation_id"]
            if k in gate["numeric_operands"]:
                p = prior.fact(cache,o["role"],o["cache_tuple"])
                check(k not in facts and sha(encode(p))==gate["numeric_operands"][k]["fact_sha256"],
                      "fact pin")
                facts[k]=p
    check(len(ends)==2,"periods")
    scans=views(native,prior.post.Rows(cache),cik,ends)
    by_hash=index(gate["decisions"],"output_sha256")
    survivors=set(gate["numeric_operands"])
    rows=[assess(m,by_hash.pop(sha(encode(m))),facts,scans,survivors) for m in issuer["metrics"]]
    check(not by_hash and len({tuple(r["key"]) for r in rows})==len(rows)==36,"coverage")
    return dict(cik=cik,cache_sha256=pin,rows=rows)


def build(selector,cache_dir):
    native=prior.load(selector)
    batch,pin=read(ROOT/prior.INPUT,prior.PIN)
    gate,h=read(ROOT/GATE,PIN)
    check(gate["input_sha256"]==pin and gate["selector_sha256"]==prior.SELECTOR,"inputs")
    control=index(gate["issuers"],"cik")
    issuers=[panel(native,cache_dir,p,control.pop(p["cik"])) for p in batch["issuers"]]
    rows=[r for p in issuers for r in p["rows"]]
    check(not control and len(index(rows,"output_sha256"))==216,"denominator")
    return dict(version="cs227-rowgate-84.1.0",parent=PARENT,main=MAIN,input_sha256=pin,
                gate_sha256=h,selector_revision=prior.REV,selector_sha256=prior.SELECTOR,
                counts=Counter(r["decision"] for r in rows),issuers=issuers,
                shared_nulls=sum(r["shared_held_operand"] for r in rows),
                native_margin_vetoes=sum("native_value_veto" in r["evidence"].values() for r in rows),
                approved=False,admitted=0,sql_status="not_run",
                limits="Cache-only. Native margin comparison uses binary64. Keep derived-row vetoes "
                       "even when all source inputs exist. No permission to suppress standalone statements.")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--selector",type=Path,required=True)
    parser.add_argument("--cache",type=Path,required=True)
    args=parser.parse_args()
    sys.stdout.buffer.write(encode(build(args.selector,args.cache)))
