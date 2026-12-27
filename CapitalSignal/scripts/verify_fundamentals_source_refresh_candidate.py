#!/usr/bin/env python3
"""Local #227 source-refresh verifier for the four retained anchor CIKs.

Partition the immutable candidate by calculation type. Unchanged strict verifier
and vintage gates validate Companyfacts-only slots; retained filed-table-derived
null slots and special market slots have separate exact source checks. Projection is temporary, never an admission artifact.
"""
import collections, copy, datetime as dt, gzip, hashlib, json, math, re, tempfile
from pathlib import Path
import verify_fundamentals_normalized_batch as vf
import verify_fundamentals_sparse_anchor_candidate as sparse
import prepare_fundamentals_cache_vintage_review as av
import prepare_fundamentals_interim_vintage_review as iv
import prepare_fundamentals_annual_actual_vintage_review as aa
from prepare_fundamentals_metric_batch import VALUATION

ANCHORS={"0000064040","0000320193","0001045810","0001418135"}
SHARE_TAGS={"EntityCommonStockSharesOutstanding","CommonStockSharesOutstanding"}
SHARE_BASIS="not_reconciled_to_price_share_class_or_split_history; no valuation inferred"
RETRO_BASIS=["retrospective_fiscal_close_original_eps_not_point_in_time"]
SPECIAL={"historical_fiscal_pe","point_in_time_valuation"}
need=vf.require

def enc(x):return (json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()
def digest(x):return hashlib.sha256(enc(x).rstrip(b"\n")).hexdigest()
def key(r):return tuple(r[k] for k in ("cik","period_type","period_end","metric","calculation","as_of","formula_version"))
def raw_fact(cik,name,f,url):
    return {"cik":cik,"metric":name,"taxonomy":f["taxonomy"],"tag":f["tag"],"unit":f["unit"],
      "start_date":f.get("start") or "","end_date":f["end"],"filed":f["filed"],"accession":f["accn"],
      "form":f["form"],"fiscal_year":f.get("fy"),"fiscal_period":f.get("fp"),"frame":f.get("frame") or "",
      "value":float(f["val"]),"source_url":url}
def dedup_facts(raw,name):
    out={}
    for f in raw["fields"].get(name,[]):
        if type(f.get("val")) not in (int,float) or not all(f.get(k) for k in ("taxonomy","tag","unit","end","filed","accn","form")):continue
        need(math.isfinite(f["val"]),"nonfinite raw value")
        p=raw_fact(raw["cik"],name,f,raw["source_url"])
        k=tuple(p[x] for x in ("cik","metric","taxonomy","tag","unit","start_date","end_date","filed","accession","form","frame","value"))
        out.setdefault(k,p)
    return list(out.values())
def filed_receipt(path,cik,asof):
    d=json.loads(path.read_bytes());need(d["cik"]==cik,"filed CIK")
    result=[]
    for period,p in sorted(d["periods"].items()):
        need(period in {"annual","quarterly"},"filed period type")
        need(p["form"] in ({"10-K","10-K/A"} if period=="annual" else {"10-Q","10-Q/A"}),"filed form")
        need(re.fullmatch(r"\d{10}-\d{2}-\d{6}",p["accession"]) and p["period_end"]<=p["filed"]<=asof,"filed chronology")
        prefix=f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{p['accession'].replace('-','')}/"
        for name,t in sorted(p["statements"].items()):
            need(t["source_url"].startswith(prefix) and isinstance(t["rows"],list) and t["rows"],"filed source/table")
            result.append({"period":period,"accession":p["accession"],"filed":p["filed"],"period_end":p["period_end"],"name":name,"source_url":t["source_url"],"rows":len(t["rows"]),"rows_sha256":digest(t["rows"])})
    return result

def filed_null_partition(doc, rows, cache):
    """Retained filed-table evidence is not a Companyfacts witness. No numeric
    slot may bypass the unchanged verifier; quarantine its existing null slots."""
    ev=doc["evidence"]
    ids={k for k,e in ev.items() if e["kind"]=="normalized_observation"
         and any(i.get("taxonomy")=="filed_table" or i.get("source_kind")=="original_filing_row"
                 for i in e["payload"]["inputs"])}
    need(len(ids)==1,"unexpected filed evidence scope")
    eid=next(iter(ids));p=ev[eid]["payload"]
    need(p["method"]=="filed_annual_cash_flow_row" and len(p["inputs"])==1,"filed evidence method")
    i=p["inputs"][0];c="0000064040"
    need(i["cik"]==c and i["metric"]==p["metric"]=="capital_expenditure" and i["taxonomy"]=="filed_table" and i["source_kind"]=="original_filing_row" and i["unit"]==p["unit"]=="USD","filed evidence identity")
    d=json.loads((cache/"filed_statements"/(c+".json")).read_bytes())["periods"]["annual"];t=d["statements"]["cash_flow"]
    need(i["accession"]==d["accession"] and i["form"]==d["form"]=="10-K" and i["filed"]==d["filed"] and i["end_date"]==p["end_date"]==d["period_end"] and i["source_url"]==t["source_url"],"filed evidence accession/date")
    h,dates=t["rows"][:2]
    need(h[0]["text"]=="Consolidated Statements of Cash Flows - USD ($) $ in Millions" and h[1]["text"]=="12 Months Ended" and dt.datetime.strptime(dates[0]["text"],"%b. %d, %Y").date().isoformat()==i["end_date"],"filed evidence column/scale")
    matches=[r for r in t["rows"][2:] if r and r[0]["text"]==i["tag"]=="Capital expenditures"]
    need(len(matches)==1 and len(matches[0])==4 and all(not cell["header"] and cell["rowspan"]==cell["colspan"]==1 for cell in matches[0]),"filed evidence row scope")
    literal=matches[0][1]["text"];need(re.fullmatch(r"\([0-9]+(?:,[0-9]{3})*\)",literal) and literal==i["reported_text"],"filed evidence reported text")
    reported=-int(literal[1:-1].replace(",",""))
    need(reported==i["reported_value"] and i["reported_scale"]==1000000 and i["sign_multiplier"]==-1 and i["value"]==p["value"]==-reported*1000000,"filed evidence sign/scale arithmetic")
    raw=json.loads(gzip.decompress((cache/"companyfacts"/(c+".json.gz")).read_bytes()))
    a=i["duration_basis"];need(a["source_url"]==raw["source_url"] and a["accession"]==i["accession"] and a["start_date"]==i["start_date"]==p["start_date"] and a["end_date"]==i["end_date"],"filed evidence duration")
    need(any(f["tag"]==a["tag"] and f.get("start")==a["start_date"] and f["end"]==a["end_date"] and f["accn"]==a["accession"] and f["filed"]==i["filed"] and f["unit"]=="USD" and f["form"]=="10-K" for f in raw["fields"]["revenue"]),"filed evidence exact duration witness")
    held=[r for r in rows if eid in r["input_ids"]];keep=[r for r in rows if eid not in r["input_ids"]]
    need(len(held)==18 and all(r["cik"]==c and r["metric"] in {"capital_expenditure","free_cash_flow","fcf_margin"} and r["period_type"] in {"annual","ttm"} and r["status"]!="available" and r["value"] is None for r in held),"filed evidence cannot bypass numeric verifier")
    need(all(not (r["calculation"]!="actual" and r["status"]=="available" and any(x["calculation"]=="actual" and x["cik"]==r["cik"] and x["metric"]==r["metric"] and x["period_type"]==r["period_type"] and x["period_end"]==r["period_end"] for x in held)) for r in keep),"filed dependent comparison")
    return keep,{"evidence_id":eid,"source_row_sha256":digest(matches[0]),"source_row_reported_value":reported,"normalized_value":i["value"],"held_slots":[{"slot":list(key(r)),"status":r["status"],"row_sha256":digest(r)} for r in held],"held_count":len(held),"canonical_eligible":False}

def partition(path,cache):
    d=json.loads(path.read_bytes());rows=d["rows"];ev=d["evidence"];asof=d["as_of"]
    need(set(d["issuers"])==set(d["source_pins"])==ANCHORS,"anchor scope")
    need(d["catalog"]["version"]=="cs227-actual-metric-batch-1.1.0","strict catalog")
    need(len(rows)==608 and len({key(r) for r in rows})==len(rows),"original slot denominator")
    need(all((r["value"] is not None)==(r["status"]=="available") for r in rows),"original null status")
    need(collections.Counter(r["status"] for r in rows)==d["coverage"]["status_counts"] and d["coverage"]["available"]==sum(r["status"]=="available" for r in rows) and d["coverage"]["metric_slots"]==len(rows) and d["coverage"]["withheld"]==len(rows)-d["coverage"]["available"] and d["coverage"]["estimate_rows"]==0,"original coverage")
    need(set(ev)=={i for r in rows for i in r["input_ids"]} and all(digest(e)==k for k,e in ev.items()),"original evidence conservation")
    mp=cache/"market_inputs.json";need(vf.pin(mp)==d["market_input_pin"],"market pin")
    obs=json.loads(mp.read_bytes())["observations"]
    special=[r for r in rows if r["calculation"] in SPECIAL];normal=[r for r in rows if r["calculation"] not in SPECIAL]
    need(len(special)==56 and len(normal)==552,"partition denominator")
    tables={};market_receipts={}
    for c in sorted(ANCHORS):
        rawpath=cache/"companyfacts"/(c+".json.gz");fp=cache/"filed_statements"/(c+".json")
        need(vf.pin(rawpath)==d["source_pins"][c]["companyfacts"] and vf.pin(fp)==d["source_pins"][c]["filed_statements"],"source pin")
        raw=json.loads(gzip.decompress(rawpath.read_bytes()));need(raw["cik"]==c and raw["source_url"]=="https://data.sec.gov/api/xbrl/companyfacts/CIK"+c+".json","raw issuer")
        tables[c]=filed_receipt(fp,c,asof);need(len(tables[c])==d["issuers"][c]["stored_filed_statements"],"filed table denominator")
        markets=[p for p in obs if p["cik"]==c and p["disclosed_date"]<=asof]
        need(len(markets)==1,"one exact reviewed historical fiscal close required");m=markets[0]
        need(m["currency"]=="USD" and m["price_basis"]=="issuer_reported_unadjusted_common_stock_close","market basis")
        need(0< m["close_price"] and 0<m["reported_diluted_eps"] and 0<=(dt.date.fromisoformat(m["fiscal_period_end"])-dt.date.fromisoformat(m["price_date"])).days<=4 and m["fiscal_period_end"]<m["eps_filed_date"]<=m["disclosed_date"]<=asof,"market chronology")
        for k in ("price","eps"):
            a=m[k+"_accession"];need(re.fullmatch(r"\d{10}-\d{2}-\d{6}",a) and m[k+"_source_url"].startswith(f"https://www.sec.gov/Archives/edgar/data/{int(c)}/{a.replace('-','')}/") and m[k+"_locator"],"market accession locator")
        pr=[r for r in special if r["cik"]==c and r["calculation"]=="historical_fiscal_pe"]
        pt=[r for r in special if r["cik"]==c and r["calculation"]=="point_in_time_valuation"]
        need(len(pr)==1 and len(pt)==len(VALUATION) and set(r["metric"] for r in pt)==set(VALUATION),"valuation denominator")
        p=pr[0];need(p["metric"]=="pe" and p["period_type"]=="annual" and p["currency"]=="USD" and len(p["input_ids"])==1,"historical PE row")
        e=ev[p["input_ids"][0]];need(e["kind"]=="reviewed_retrospective_market_input","market evidence kind")
        x=e["payload"];need(x["market"]==m and x["catalog_sha256"]==d["market_input_pin"]["sha256"],"market evidence bytes")
        facts=[f for f in dedup_facts(raw,"eps_diluted") if f["taxonomy"]=="us-gaap" and f["tag"]=="EarningsPerShareDiluted" and f["unit"]=="USD/shares" and f["form"]=="10-K" and f["accession"]==m["eps_accession"] and f["filed"]==m["eps_filed_date"] and f["end_date"]==m["fiscal_period_end"] and f["start_date"] and 330<=(dt.date.fromisoformat(f["end_date"])-dt.date.fromisoformat(f["start_date"])).days<=400]
        if len({(f["start_date"],f["value"]) for f in facts})==1 and facts[0]["value"]==m["reported_diluted_eps"]:
            f=x["eps_fact"];need(f in facts and p["status"]=="available" and p["basis"]==RETRO_BASIS and p["unit"]=="ratio" and p["start_date"]==f["start_date"] and p["period_end"]==p["end_date"]==m["fiscal_period_end"] and vf.near(p["value"],m["close_price"]/f["value"]),"historical PE arithmetic/source")
        else:need(p["value"] is None and p["status"]=="unavailable_missing_or_unreconciled_original_eps" and "eps_fact" not in x,"historical PE must hold")
        shares=[f for f in dedup_facts(raw,"shares_outstanding") if f["tag"] in SHARE_TAGS and f["start_date"]=="" and f["end_date"]==m["price_date"] and f["unit"]=="shares" and f["filed"]<=asof]
        for z in pt:
            need(z["period_type"]=="ttm" and z["currency"]=="USD" and z["value"] is None and z["status"]=="no_authorized_point_in_time_price_actual_shares_and_ev_basis" and len(z["input_ids"])==1,"point-in-time valuation must hold")
            ee=ev[z["input_ids"][0]];need(ee["kind"]=="actual_share_date_census","actual-share evidence kind");pp=ee["payload"]
            need(pp["price_date"]==m["price_date"] and pp["basis_status"]==SHARE_BASIS and pp["point_in_time_eligible_count"]==sum(f["filed"]<m["price_date"] for f in shares) and sorted(map(digest,pp["observations"]))==sorted(map(digest,shares)),"actual-share census")
        market_receipts[c]={"retrospective_pe":p["value"],"price_date":m["price_date"],"market_evidence_id":pr[0]["input_ids"][0],"shares_exact_date_observations":len(shares),"point_in_time_valuation_held":len(pt)}
    need(all(r["as_of"]==asof and r["formula_version"]==d["catalog"]["version"] for r in special),"special version")
    normal,filed_nulls=filed_null_partition(d,normal,cache)
    nd=copy.deepcopy(d);nd["rows"]=normal;nd["evidence"]={k:ev[k] for k in sorted({i for r in normal for i in r["input_ids"]})}
    for c in ANCHORS:nd["source_pins"][c]["filed_statements"]=None
    c=collections.Counter(r["status"] for r in normal);nd["coverage"].update(metric_slots=len(normal),available=c["available"],withheld=len(normal)-c["available"],status_counts=dict(c))
    need(set(nd["evidence"])|{i for r in special for i in r["input_ids"]}|{filed_nulls["evidence_id"]}==set(ev),"evidence partition conservation")
    need(len(normal)+len(special)+filed_nulls["held_count"]==len(rows),"slot partition conservation")
    return nd,{"original":vf.pin(path),"special_slots":len(special),"special_available":sum(r["status"]=="available" for r in special),"special_held":sum(r["status"]!="available" for r in special),"filed_tables":tables,"market":market_receipts,"filed_null_partition":filed_nulls}

def full_review(path,cache,scripts):
    before=path.read_bytes();nd,receipt=partition(path,cache)
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)/"strict-nonmarket-projection.json";p.write_bytes(enc(nd))
        check=vf.validate(p,cache,scripts);neg=sparse.negative_checks(p,cache,scripts)
        a=av.review(p,cache,scripts);j=iv.review(p,cache,scripts,a);k=aa.review(p,cache,scripts,a,j)
        need(enc(a)==enc(av.review(p,cache,scripts)) and enc(j)==enc(iv.review(p,cache,scripts,a)) and enc(k)==enc(aa.review(p,cache,scripts,a,j)),"vintage replay")
    need(path.read_bytes()==before,"original changed")
    receipt.update({"numeric_projection_verification":check,"negative_fixture_verification":neg,"annual_review":a,"interim_review":j,"annual_actual_review":k,"original_unchanged":True,"limits":"Retrospective market inputs checked against retained authorized cache (not an original-document/rights/point-in-time price review); no current multiple or canonical admission, no source-document authentication."})
    return receipt

def compare_source_refresh(old,new,cik):
    """Nonadditive comparison of 152 logical latest-metric slots, not a restatement verdict."""
    def map_slots(d):
        rows=[r for r in d["rows"] if r["cik"]==cik]
        m={(r["period_type"],r["metric"],r["calculation"]):r for r in rows}
        need(len(m)==len(rows)==152,"refresh logical slot denominator")
        need(all((r["value"] is not None)==(r["status"]=="available") and all(i in d["evidence"] for i in r["input_ids"]) for r in rows),"refresh source evidence/null")
        return m
    l,r=map_slots(old),map_slots(new);need(l.keys()==r.keys(),"refresh slot set")
    need(old["catalog"]["version"]==new["catalog"]["version"],"refresh formula version")
    need(old["source_pins"][cik]!=new["source_pins"][cik],"source unchanged, not a refresh")
    stats=collections.Counter();changed=[]
    for k,a in sorted(l.items()):
        b=r[k]
        if any(a[x]!=b[x] for x in ("period_end","start_date","end_date","currency","unit")):status="period_or_basis_changed_review"
        elif a["status"]!=b["status"]:status="availability_or_hold_reason_changed_review"
        elif a["value"]!=b["value"]:status="value_changed_review"
        elif a["input_ids"]!=b["input_ids"]:status="source_lineage_changed_review"
        else:status="same_slot_value_status_lineage"
        stats[status]+=1
        if status!="same_slot_value_status_lineage":
            changed.append({"slot":list(k),"classification":status,"old_row_sha256":digest(a),"new_row_sha256":digest(b),
                            "old_period":[a["start_date"],a["period_end"]],"new_period":[b["start_date"],b["period_end"]],
                            "old_status":a["status"],"new_status":b["status"],"old_value":a["value"],"new_value":b["value"]})
    return {"cik":cik,"old_as_of":old["as_of"],"new_as_of":new["as_of"],"old_source_pin":old["source_pins"][cik],
            "new_source_pin":new["source_pins"][cik],"old_slots":len(l),"new_slots":len(r),
            "old_available":sum(x["status"]=="available" for x in l.values()),"new_available":sum(x["status"]=="available" for x in r.values()),
            "classifications":dict(stats),"changed_slots":changed,
            "limits":"Local candidate replacement comparison only: neither a restatement determination nor new release coverage."}


if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("artifact",type=Path);p.add_argument("--cache",required=True,type=Path);p.add_argument("--scripts",required=True,type=Path)
    a=p.parse_args();print(enc(full_review(a.artifact,a.cache,a.scripts)).decode(),end="")
