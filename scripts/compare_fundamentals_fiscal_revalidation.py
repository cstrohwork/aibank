#!/usr/bin/env python3
"""#227 strict FY migration ledger. Read-only, no canonical admission.

Old artifacts are immutable; compare logical slots rather than adding generations.
For the pilot, the existing normalized verifier covers non-market rows in a
temporary projection; original filed-table byte pins and retained retrospective
market rows are separately checked. Neither proves original SEC source rights.
"""
import argparse
import collections
import copy
import gzip
import hashlib
import json
import math
from pathlib import Path
import tempfile
import verify_fundamentals_normalized_batch as v


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def compare(old, new):
    a, b = (json.loads(p.read_bytes()) for p in (old, new))
    require(a["catalog"]["version"].endswith("1.0.0") and
            b["catalog"]["version"].endswith("1.1.0"), "wrong migration versions")
    for k in ("source_revision","as_of","source_pins","market_input_pin","normalizer_pins"):
        require(a[k] == b[k], "not same source inputs: "+k)
    def slots(x):
        rows = x["rows"]
        out = {(r["cik"],r["period_type"],r["metric"],r["calculation"],r["as_of"]):r for r in rows}
        require(len(out)==len(rows),"duplicate logical slot")
        return out
    aa,bb=slots(a),slots(b)
    require(set(aa)==set(bb),"logical denominator changed")
    counts=collections.Counter(); deltas=[]
    for k in sorted(aa):
        x,y=aa[k],bb[k]
        xx,yy=({n:z for n,z in row.items() if n!="formula_version"} for row in (x,y))
        if xx==yy:
            counts["unchanged_except_formula_version"]+=1
            continue
        if x["status"]=="available" and y["status"]!="available": category="newly_held"
        elif x["status"]!="available" and y["status"]=="available": category="newly_available_review"
        elif x["status"]=="available" and y["status"]=="available": category="available_changed_review"
        else: category="held_reason_or_lineage_changed"
        counts[category]+=1
        deltas.append({"slot":k,"classification":category,"before":x,"after":y})
    return {"legacy":v.pin(old),"strict":v.pin(new),"same_source_revision":a["source_revision"],
            "slots":len(aa),"old_available":a["coverage"]["available"],"strict_available":b["coverage"]["available"],
            "classification":dict(counts),"changed_slots":deltas,
            "note":"Replacement candidate only; unchanged and changed slots are not additive or admitted."}


def validate_pilot(path, cache, scripts):
    batch=json.loads(path.read_bytes())
    require(batch["market_input_pin"]==v.pin(cache/"market_inputs.json"),"market catalog bytes")
    market=json.loads((cache/"market_inputs.json").read_bytes())
    raw={}; filed={}
    for cik,pins in batch["source_pins"].items():
        cf=cache/"companyfacts"/(cik+".json.gz")
        fs=cache/"filed_statements"/(cik+".json")
        require(pins["companyfacts"]==v.pin(cf),"companyfacts bytes")
        require(pins["filed_statements"]==v.pin(fs),"filed statement bytes")
        raw[cik]=json.loads(gzip.decompress(cf.read_bytes()))["fields"]
        filed[cik]=json.loads(fs.read_bytes())
    def check_raw(i):
        rows=raw[i["cik"]][i["metric"]]
        keys={"taxonomy":"taxonomy","tag":"tag","unit":"unit","start_date":"start","end_date":"end",
              "filed":"filed","accession":"accn","form":"form","fiscal_year":"fy","fiscal_period":"fp","frame":"frame","value":"val"}
        require(any(all((r.get(n) or "")==(i.get(k) or "") if k in ("start_date","frame","fiscal_period")
                        else r.get(n)==i.get(k) for k,n in keys.items()) for r in rows),"raw market/share tuple absent")
    ev=batch["evidence"]; counts=collections.Counter(); share_refs=0
    market_rows=[r for r in batch["rows"] if r["calculation"] in ("historical_fiscal_pe","point_in_time_valuation")]
    for r in market_rows:
        require(r["as_of"]==batch["as_of"] and r["formula_version"]==batch["catalog"]["version"] and r["currency"]=="USD","market row basis")
        require((r["value"] is None)==(r["status"]!="available"),"market status mismatch")
        counts[r["status"]]+=1
        for ident in r["input_ids"]:
            e=ev[ident];p=e["payload"]
            require(hashlib.sha256(json.dumps(e,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()==ident,"market evidence hash")
            if e["kind"]=="actual_share_date_census":
                require(r["calculation"]=="point_in_time_valuation" and r["value"] is None,"share census cannot be valuation")
                for i in p["observations"]:
                    check_raw(i);require(i["cik"]==r["cik"] and i["end_date"]==p["price_date"] and i["filed"]<=r["as_of"] and i["unit"]=="shares" and i["tag"] in ("EntityCommonStockSharesOutstanding","CommonStockSharesOutstanding"),"share lineage")
                    share_refs+=1
                require(p["point_in_time_eligible_count"]==sum(i["filed"]<p["price_date"] for i in p["observations"]),"share chronology")
            elif e["kind"]=="reviewed_retrospective_market_input":
                require(r["calculation"]=="historical_fiscal_pe","market evidence route")
                m=p["market"];i=p["eps_fact"];check_raw(i)
                require(p["catalog_sha256"]==batch["market_input_pin"]["sha256"] and m in market["observations"],"catalog provenance")
                require(m["cik"]==i["cik"]==r["cik"] and m["currency"]=="USD" and
                        m["price_basis"]=="issuer_reported_unadjusted_common_stock_close" and
                        m["price_date"]<=m["fiscal_period_end"]==i["end_date"]==r["period_end"] and
                        m["eps_filed_date"]==i["filed"]<=r["as_of"] and m["disclosed_date"]<=r["as_of"] and
                        m["eps_accession"]==i["accession"] and i["unit"]=="USD/shares" and
                        m["reported_diluted_eps"]==i["value"]>0 and m["close_price"]>0,"retrospective provenance")
                require(r["status"]=="available" and math.isclose(r["value"],m["close_price"]/i["value"],rel_tol=1e-12),"retrospective P/E arithmetic")
                require(r["basis"]==["retrospective_fiscal_close_original_eps_not_point_in_time"],"retrospective label")
            else:
                raise ValueError("unexpected market evidence")
        if r["calculation"]=="point_in_time_valuation":
            require(r["value"] is None and r["status"]=="no_authorized_point_in_time_price_actual_shares_and_ev_basis","point-in-time value unsupported")
        else:
            require(r["status"]=="available" and len(r["input_ids"])==1,"pilot historical P/E not proved")
    # A filed-table observation is intentionally held, not an eligible raw fact.
    # Verify the precise retained annual table row and keep that hold in the
    # original artifact. Strip just that reference from the verification view.
    filed_ids=set()
    for ident,e in ev.items():
        p=e["payload"]
        if e["kind"]!="normalized_observation" or not any(i.get("taxonomy")=="filed_table" for i in p["inputs"]):
            continue
        require(hashlib.sha256(json.dumps(e,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()==ident,"filed evidence hash")
        require(p["method"]=="filed_annual_cash_flow_row" and len(p["inputs"])==1,"unexpected filed evidence")
        i=p["inputs"][0];period=filed[i["cik"]]["periods"]["annual"];table=period["statements"]["cash_flow"]
        require(period["accession"]==i["accession"] and period["filed"]==i["filed"]<=batch["as_of"] and
                period["period_end"]==i["end_date"] and period["form"]==i["form"]=="10-K" and
                table["source_url"]==i["source_url"] and "$ in Millions" in table["rows"][0][0]["text"] and i["reported_scale"]==1000000,"filed table provenance")
        candidates=[row for row in table["rows"] if row[0]["text"]==i["tag"]]
        require(len(candidates)==1 and candidates[0][1]["text"]==i["reported_text"],"filed row literal")
        val=-int(i["reported_text"][1:-1].replace(",","")) if i["reported_text"].startswith("(") else int(i["reported_text"].replace(",",""))
        require(val==i["reported_value"] and i["sign_multiplier"]==-1 and
                p["value"]==i["value"]==val*i["reported_scale"]*i["sign_multiplier"],"filed arithmetic")
        basis=i["duration_basis"]
        require(any(f["accn"]==basis["accession"] and f.get("start")==basis["start_date"] and
                    f["end"]==basis["end_date"] and f["tag"]==basis["tag"] for f in raw[i["cik"]]["revenue"]),"filed duration anchor")
        require(all(r["status"]!="available" for r in batch["rows"] if ident in r["input_ids"]),"filed table hold released unexpectedly")
        filed_ids.add(ident)
    # Validate the non-market projection with the unchanged cache-only verifier.
    projection=copy.deepcopy(batch)
    projection["rows"]=[r for r in projection["rows"] if r not in market_rows]
    for r in projection["rows"]: r["input_ids"]=[i for i in r["input_ids"] if i not in filed_ids]
    for x in projection["source_pins"].values(): x["filed_statements"]=None
    used={i for r in projection["rows"] for i in r["input_ids"]}
    projection["evidence"]={i:ev[i] for i in used}
    statuses=collections.Counter(r["status"] for r in projection["rows"])
    projection["coverage"].update(metric_slots=len(projection["rows"]),available=statuses["available"],
                                  withheld=len(projection["rows"])-statuses["available"],status_counts=dict(statuses))
    require(len(projection["rows"])+len(market_rows)==batch["coverage"]["metric_slots"],"pilot total slots")
    require(statuses+counts==collections.Counter(batch["coverage"]["status_counts"]),"pilot total statuses")
    require(set(ev)=={i for r in batch["rows"] for i in r["input_ids"]},"pilot evidence reachability")
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)/"nonmarket.json";p.write_text(json.dumps(projection))
        receipt=v.validate(p,cache,scripts)
        receipt["negative_checks_passed"]=v.negative_checks(p,cache,scripts)
        receipt.pop("artifact")
    return {"artifact":v.pin(path),"nonmarket_verifier":receipt,"retrospective_pe_checked":counts["available"],
            "point_in_time_held":len(market_rows)-counts["available"],"share_reference_checks":share_refs,
            "filed_statement_byte_pins":len(raw),"held_filed_table_evidence_checked":len(filed_ids),"limitations":"Filed table bytes, not original-file semantic reconciliation; derived market P/E retrospective only; no point-in-time valuation or production admission."}

def pilot_negative_checks(path,cache,scripts):
    base=json.loads(path.read_bytes())
    cases=[]
    bad=copy.deepcopy(base);next(r for r in bad["rows"] if r["calculation"]=="historical_fiscal_pe")["value"]+=1
    cases.append(("retrospective P/E arithmetic",bad))
    bad=copy.deepcopy(base);r=next(r for r in bad["rows"] if r["calculation"]=="point_in_time_valuation")
    r["status"]="available";r["value"]=1
    cases.append(("share census cannot be valuation",bad))
    bad=copy.deepcopy(base);ident=next(k for k,e in bad["evidence"].items() if e["kind"]=="normalized_observation" and any(i.get("taxonomy")=="filed_table" for i in e["payload"]["inputs"]))
    r=next(r for r in bad["rows"] if ident in r["input_ids"]);r["status"]="available";r["value"]=195000000
    cases.append(("filed table hold released unexpectedly",bad))
    bad=copy.deepcopy(base);bad["market_input_pin"]["sha256"]="0"*64
    cases.append(("market catalog bytes",bad))
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)/"mutated.json"
        for expected,artifact in cases:
            p.write_text(json.dumps(artifact))
            try: validate_pilot(p,cache,scripts)
            except ValueError as e: require(expected in str(e),"unexpected mutation failure: "+str(e))
            else: raise ValueError("pilot mutation accepted: "+expected)
    return len(cases)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("old",type=Path);p.add_argument("new",type=Path)
    p.add_argument("--pilot-cache",type=Path);p.add_argument("--scripts",type=Path,default=Path("scripts"))
    a=p.parse_args()
    result=compare(a.old,a.new)
    if a.pilot_cache:
        result["pilot_checks"]=validate_pilot(a.new,a.pilot_cache,a.scripts)
        result["pilot_checks"]["pilot_negative_checks_passed"]=pilot_negative_checks(a.new,a.pilot_cache,a.scripts)
    print(json.dumps(result,sort_keys=True,allow_nan=False))
