#!/usr/bin/env python3
"""#227: current two-US-issuer consolidated statement row handoff. No writes or acquisition."""
import argparse, collections, datetime as dt, gzip, json, tarfile
from decimal import Decimal, localcontext
from pathlib import Path
import prepare_us_fundamental_retained_original_context_scope52 as orig
import prepare_us_fundamental_semantic_source_scope54 as sem

V="cs227-current-original-scope55-1.0.0"
P="2026-12-29-us-current-original-scope55-"
MAIN="8ed1a632647fb716d7d06f29bedcfcc38da2c7f2"
CACHE="bd10b4d7f3c49802578bc91b79818fafb7e97119"
TREE="b5457adbec3a48f4549bc3f2c39a6ebd20a67135"
REGISTRY="fe5e68155ce61141562960d9a04c763ba7bd11c5"
PARENT="996623e060f52c71510d774b7e38a3e43d38a683"
LEASE=[8190140682,8190141078,8190141417]
LEDGER=("83d62e986f16be912fdd83bace214cab2656d328","4c1f26f6d24d1eab944c910a616c1c27f982fd061e7a81d6e45fe936a1ba79db")
SOURCES={
 "0001170010":dict(accession="0001170010-26-000116",fiscal_quarter="Q3",fiscal_year=2027,cache=("0b2cf7e4c15cd1476f9f79dd5ec609c0114a0d12","0791b437a18c9dc4f68be7217af73d606593f5323d5e1ea561e93f23b00f8c67"),shard="15e2c41d2da1e0544266480124bb32647fb984cf3ccb903700dc86e54e69b479",member="9cbb68161f1e33c28135b1e721eb1544cb051534ca2e26d8ed33bce8aec2ed12"),
 "0000723531":dict(accession="0000723531-26-000013",fiscal_quarter="Q2",fiscal_year=2027,cache=("94204460d890d17024e0debcc835a931ba2b9210","6fb14330f50397c71bcc2bad90751f248842a6c777b15c563108c4bd2f226415"),shard="d92b576720355abac45c3cc92226a3ec5c7224f6a8c3af4ffc23d2d4b1344f92",member="e9477fdb5084b37876ca9fb3c55667d7a1621c929e53cfdf7528ddcc60617684")}
TABLES={
 "kmx":dict(sha="d14cba88f53d4e3a51571fd44f9b1c8166583872981b3fc758dd78872fea0ae6",caption="Consolidated Statements of Earnings"),
 "kmx_note":dict(sha="10af0fba8f4aed898279097d3348802fe78c2d5d7b67a0e27f73ce618f655538",caption="Disaggregation of Revenue"),
 "payx":dict(sha="b9b58658ca74b4d5c571d39fa0de00b8e6470a9b8d5d10dfa71cb6ba66e1b126",caption="CONSOLIDATED STATEMENTS OF INCOME AND COMPREHENSIVE INCOME (UNAUDITED)"),
 "payx_equity_current":dict(sha="dda2f6c992e6eba18da1d7ec279c21c46e8bad5caa78e5ff69f1505c3cc75ff3",caption="CONSOLIDATED STATEMENTS OF STOCKHOLDERS’ EQUITY (UNAUDITED)"),
 "payx_equity_prior":dict(sha="3228b03f3aa092efa16038e1a44a83b684d77d7b7d03e24909c81ffe9d6e2b59",caption=None)}
PERIODS=[("2026-09-01","2026-11-30"),("2025-09-01","2025-11-30")]
KMX={
 "revenue":("kmx","NET SALES AND OPERATING REVENUES","Revenues",["f-54","f-56"],"revenue"),
 "gross_profit":("kmx","GROSS PROFIT","GrossProfit",["f-94","f-96"],"gross_profit"),
 "net_income":("kmx","NET EARNINGS","NetIncomeLoss",["f-158","f-160"],"net_income"),
 "contract_revenue_diagnostic":("kmx_note","Total net sales and operating revenues","RevenueFromContractWithCustomerExcludingAssessedTax",["f-535","f-536"],"revenue")}
PAYX={
 "revenue":("payx","Total revenue","Revenues",["F_13a0f082-d66a-4a84-9e09-cc1cfa3c5c5d","F_13f3c9f9-cefc-4abf-ae3f-684634f64273"],"revenue"),
 "operating_income":("payx","Operating income","OperatingIncomeLoss",["F_1ebea4ec-4fd6-43c6-a71a-aad5816c0dfc","F_c30a5547-580b-4070-a671-ead4d43442ee"],"operating_income"),
 "contract_revenue_diagnostic":("payx","Total service revenue","RevenueFromContractWithCustomerExcludingAssessedTax",["F_e82ea23c-cd80-42d6-9dad-7bf52e25d2e1","F_c3e35ba6-db2a-4810-b4b8-8b5e76a464e1"],"revenue"),
 "net_income_displayed":("payx","Net income","NetIncomeLossAvailableToCommonStockholdersBasic",["F_d04e8626-4627-4267-bb51-8a79c30947fd","F_ae0132e6-f911-46c9-a282-7d5e2dcaef4a"],None),
 "net_income":(["payx_equity_current","payx_equity_prior"],"Net income","NetIncomeLoss",["F_bd128a98-b087-4668-a5be-e93285cf0039","F_445b490d-d83d-40c4-9007-a8035ad22bec"],"net_income")}
CATALOG={"version":V,"source_type":"reported_actual","growth":"current/prior-1; prior>0, current>=0; exact 91-day current and prior from same filing, not successive calendar quarters",
 "margin":"reported source numerator / displayed consolidated total revenue; revenue>0; same exact duration and original",
 "revenue":"Revenues displayed consolidated total selected explicitly; separate contract amount diagnostic. CarMax note rounded millions vs thousands; Paychex service revenue excludes other revenue; do not generalize numeric difference as a line item.",
 "net_income":"CarMax displayed NetIncomeLoss; Paychex displayed NetIncomeLossAvailableToCommonStockholdersBasic must reconcile exactly to separate same-period, same-accession NetIncomeLoss equity row and cache; no universal tag equivalence.",
 "missing":"No CarMax reported consolidated operating income row; no Paychex reported gross profit row. No inferred operating result, gross profit, price, estimates, consensus, TTM, or canonical admission."}
need=orig.need
def pin_match(b,p):return sem.pin_match(b,p)
def observation(root,m,cache,role,definition,i):
    tb,label,tag,ids,field=definition;tb=tb[i] if isinstance(tb,list) else tb
    start,end=PERIODS[i]; fid=ids[i]
    ns=root.xpath("//*[@id=$id]",id=fid);need(len(ns)==1 and ns[0].tag=="{"+orig.IX+"}nonFraction","unique_displayed_fact")
    n=ns[0];need(orig.qname(n,n.get("name"))[1]==tag,"expected_tag")
    need(orig.context(orig.id_map(root.iter("{"+orig.XBRLI+"}context"))[n.get("contextRef")])==(m["cik"],start,end),"expected_period")
    need(orig.unit(orig.id_map(root.iter("{"+orig.XBRLI+"}unit"))[n.get("unitRef")])==(orig.ISO,"USD"),"currency")
    placement=sem.exact_placement(root,n,TABLES[tb],label)
    if tb=="payx_equity_prior":
        table=next(z for z in n.iterancestors() if z.tag==sem.XHTML+"table")
        heading="For the three months ended November 30, 2025 Common stock Accumulated other comprehensive loss Shares Amount Additional paid-in capital Retained earnings"
        need(sem.text(table).startswith(heading),"equity_continuation_header")
        placement["continuation_table_heading"]=heading
    v=orig.decimal_ix(n)[0]
    f=dict(taxonomy="us-gaap",tag=tag,unit="USD",cik=m["cik"],start_date=start,end_date=end,value=str(v),accession=m["accession"],form=m["form"],filed=m["official_filing_date"])
    w=orig.fact_matches(root,f)
    need(w["status"]==sem.MATCH and fid in {z["fact_id"] for z in w["occurrences"]},"original_exact_fact")
    hits=[] if field is None else [x for x in cache["fields"].get(field,[]) if (x.get("taxonomy"),x.get("tag"),x.get("unit"),x.get("start"),x.get("end"),x.get("accn"),x.get("filed"),x.get("form"))==("us-gaap",tag,"USD",start,end,m["accession"],m["official_filing_date"],m["form"])]
    if field is not None:need(hits and {Decimal(str(x["val"])) for x in hits}=={v},"cache_exact_tuple")
    item=dict(role=role,source_fact=f,placement=placement,original_fact_witness=w,cache_field=field,cache_matches=hits,value=str(v),status="source_exact_for_review",canonical_eligible=False,canonical_admitted=False)
    return dict(observation_id=orig.sha(item),**item)
def calculation(metric,kind,cur,prior,rev,meta,start,end,missing=None):
    val=None;status="held_missing_reported_consolidated_role" if missing else "source_exact_for_review"
    inputs=([cur,prior] if kind=="yoy" else [cur,rev]) if not missing else []
    if not missing:
        need(all(x and x["status"]=="source_exact_for_review" and x["source_fact"]["unit"]=="USD" and x["source_fact"]["accession"]==meta["accession"] and x["source_fact"]["cik"]==meta["cik"] for x in inputs),"operand_scope")
        a,b=[Decimal(x["value"]) for x in inputs]
        need(a.is_finite() and b.is_finite(),"finite")
        s,e=cur["source_fact"]["start_date"],cur["source_fact"]["end_date"]
        need((s,e)==(start,end),"current_period")
        other=inputs[1]["source_fact"]
        if kind=="yoy":
            need(cur["role"]==prior["role"] and (s,e)==PERIODS[0] and (other["start_date"],other["end_date"])==PERIODS[1],"comparable_quarter")
        else:need((other["start_date"],other["end_date"])==(s,e) and rev["role"]=="revenue","margin_roles")
        with localcontext() as ctx:
            ctx.prec=50
            if b<=0 or (kind=="yoy" and a<0):status="held_nonpositive_or_sign_change_basis"
            else:val=a/b-(1 if kind=="yoy" else 0)
    return dict(cik=meta["cik"],metric=metric,period_type="quarterly",period_start=start,period_end=end,currency="USD",unit="ratio",value=str(val) if val is not None else None,status=status,missing_reason=missing,source_accession=meta["accession"],source_filing_date=meta["official_filing_date"],formula_version=V,formula=CATALOG["growth" if kind=="yoy" else "margin"],source_type="actual_source_derived_nonproduction",operand_ids=[x["observation_id"] for x in inputs],independent_review="pending",canonical_eligible=False,canonical_admitted=False)
def build(inp,ledger,out,shards):
    need(not out.exists(),"immutable_output")
    lp=pin_match(ledger.read_bytes(),LEDGER);l=json.loads(gzip.decompress(ledger.read_bytes()))
    need(len(l)==198133 and sum(x["status"]=="archived" for x in l.values())==197963,"ledger_denominator")
    need(all((dt.date.fromisoformat(e)-dt.date.fromisoformat(s)).days+1==91 for s,e in PERIODS),"91_day_period")
    out.mkdir();counts=collections.Counter();pins=[]
    for cik,s in SOURCES.items():
        a=s["accession"];r=l[a];need((r["cik"],r["form"],r["filing_date"],r["status"],r["release_asset_sha256"])==(cik,"10-Q","2026-12-22","archived",s["shard"]),"archive_scope")
        b=(inp/(a+".txt.gz")).read_bytes();need(orig.digest(b)==s["member"] and len(b)==r["archive_bytes"],"raw_member")
        path=shards/(s["shard"]+".tar");need(orig.digest(path.read_bytes())==s["shard"],"shard_pin")
        with tarfile.open(path,"r:") as t:
            members=[p for p in t.getmembers() if p.name==r["raw_file"]]
            need(len(members)==1 and t.extractfile(members[0]).read()==b,"member_source_equality")
        root,m=orig.parse_archive(gzip.decompress(b),r);need(m["filing_report_period"]==PERIODS[0][1],"report_period")
        cb=(inp/(cik+".json.gz")).read_bytes();cp=pin_match(cb,s["cache"]);cache=json.loads(gzip.decompress(cb));need(cache["cik"]==cik,"cache_cik")
        defs=KMX if cik=="0001170010" else PAYX
        obs={k:[observation(root,m,cache,k,v,i) for i in range(2)] for k,v in defs.items()}
        if cik=="0000723531":
            need(all(x["value"]==y["value"] and x["source_fact"]["start_date"]==y["source_fact"]["start_date"] and x["source_fact"]["end_date"]==y["source_fact"]["end_date"] and x["source_fact"]["accession"]==y["source_fact"]["accession"] for x,y in zip(obs["net_income"],obs["net_income_displayed"])),"display_to_equity_net_income")
        rows=[];diagnostics=[]
        for i,(start,end) in enumerate(PERIODS):
            v=obs["revenue"][i];d=obs["contract_revenue_diagnostic"][i]
            diagnostics.append(dict(period_start=start,period_end=end,total_id=v["observation_id"],contract_id=d["observation_id"],total_less_contract=str(Decimal(v["value"])-Decimal(d["value"])),interpretation="arithmetic only; exact statement total used, not alternate tag"))
        for role in ["revenue","gross_profit","operating_income","net_income"]:
            p=obs.get(role);missing=None if p else "no_reported_"+role+"_in_pinned_consolidated_statement"
            rows.append(calculation(role+"_yoy","yoy",p[0] if p else None,p[1] if p else None,None,m,*PERIODS[0],missing))
            if role!="revenue":
                for i,period in enumerate(PERIODS):rows.append(calculation(role+"_margin","margin",p[i] if p else None,None,obs["revenue"][i],m,*period,missing))
        fs=[x for v in obs.values() for x in v];need(len(rows)==10 and len({(z["metric"],z["period_end"]) for z in rows})==10,"metric_slots")
        counts["source_fact_denominator"]+=len(fs);counts["exact_source_facts"]+=len(fs);counts["exact_cache_facts"]+=sum(bool(z["cache_matches"]) for z in fs);counts["original_only_display_facts"]+=sum(not z["cache_matches"] for z in fs)
        counts["metric_denominator"]+=len(rows)
        for z in rows:counts[z["status"]]+=1
        pins.append(orig.write(out/(P+cik+".json"),dict(schema_version=1,source=m,source_cache_pin=cp,source_cache_retrieved_at=cache["retrieved_at"],archive_member_pin=orig.pin(b),archive_shard_sha256=s["shard"],fiscal_current={"year":s["fiscal_year"],"quarter":s["fiscal_quarter"]},source_facts=fs,derived_rows=rows,diagnostics=diagnostics,net_income_reconciliation=([dict(net_income_id=x["observation_id"],displayed_id=y["observation_id"]) for x,y in zip(obs["net_income"],obs["net_income_displayed"])] if "net_income_displayed" in obs else []),catalog=CATALOG,canonical_admitted=0,independent_review="pending")))
    need(counts["source_fact_denominator"]==18 and counts["metric_denominator"]==20 and counts["held_missing_reported_consolidated_role"]==6,"denominator")
    return orig.write(out/(P+"receipt.json"),dict(schema_version=1,version=V,main=MAIN,registry=REGISTRY,source_cache_commit=CACHE,source_cache_tree=TREE,parent=PARENT,lease=LEASE,ledger_pin=lp,source_documents=2,counts=dict(counts),panels=pins,canonical_admitted=0,production_rows=0,independent_review="pending",scope_remaining=0,broader_us_backlog="not measured by this two-issuer scoped receipt",catalog=CATALOG))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--input",type=Path,required=True);p.add_argument("--ledger",type=Path,required=True);p.add_argument("--output",type=Path,required=True);p.add_argument("--shards",type=Path,required=True)
    a=p.parse_args();print(json.dumps(build(a.input,a.ledger,a.output,a.shards),sort_keys=True))
