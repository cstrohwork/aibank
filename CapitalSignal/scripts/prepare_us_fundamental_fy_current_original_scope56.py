#!/usr/bin/env python3
"""#227 actual current US FY comparable original packet; no serving/admission."""
import argparse, collections, datetime as dt, gzip, json, re, tarfile
from decimal import Decimal, localcontext
from pathlib import Path
import prepare_us_fundamental_retained_original_context_scope52 as o
import prepare_us_fundamental_semantic_source_scope54 as sem
V="cs227-fy-current-original-scope56-1.0.0"
P="2026-12-29-us-fy-current-original-scope56-"
MAIN="8ed1a632647fb716d7d06f29bedcfcc38da2c7f2"
REGISTRY="fe5e68155ce61141562960d9a04c763ba7bd11c5"
CACHE="bd10b4d7f3c49802578bc91b79818fafb7e97119"
TREE="b5457adbec3a48f4549bc3f2c39a6ebd20a67135"
PARENT="2adbedaa7239671836e7690482ea38ab2f751703"
LEASE=[8190451574,8190452605,8190452963]
LEDGER=("83d62e986f16be912fdd83bace214cab2656d328","4c1f26f6d24d1eab944c910a616c1c27f982fd061e7a81d6e45fe936a1ba79db")
SHARD="ac447111765019e3b11ed54016aa70c7a89a0d1d6ebd19d0912e0c2caa193de1"
SOURCES={
 "0001090872":dict(accession="0001090872-26-000108",cache=("b8230e2e0e7504ad13e288446f0385e4d9601fb6","0863393c5b3fece67263aff2ae912e83fddaba6fd7adba52cf2c597de67c8cfb"),member="beae6c7566ceb27aa6ee4ad2044c3a4f9800fdc84dd28d32d666f9d9b92e998e",periods=[("2025-11-01","2026-10-31"),("2024-11-01","2025-10-31"),("2023-11-01","2024-10-31")]),
 "0000356037":dict(accession="0001104659-26-139238",cache=("c407e6f2ff8da70dd95e5e21f0b7289e91056d8a","42808d00ef749b928c10ada25f1dfc38779a11df1e5e51b77cd69ec1b478d2a7"),member="4ae6a182497313683be7564ccd7eca9a382fd9bdd2230b70ffeb260769b06571",periods=[("2025-10-01","2026-09-30"),("2024-10-01","2025-09-30")])}
TABLES={
 "a_operations":dict(sha="972ca768b625174f611ea36ae38e889121648478b5e598367982e18ed13211b3",caption="CONSOLIDATED STATEMENTS OF OPERATIONS"),
 "a_cash":dict(sha="819adf9c17d9869ab94275c594f6afecd027ce40fce2291f36f624c6878192dd",caption="CONSOLIDATED STATEMENTS OF CASH FLOWS"),
 "c_operations":dict(sha="d9d27c7300cf591a6d6b852a0a22c174576c4ee192cc4275225ac3ec44cf5623",caption=None,heading="CONSOLIDATED STATEMENTS OF OPERATIONS",heading_path="/*/*[2]/*[83]/*[2]/*[4]"),
 "c_cash":dict(sha="1e5e49bf3f8e1ce56785b9f1de356ef60e20aad6c6f4b1d06ef5b64799612ffd",caption=None,heading="CONSOLIDATED STATEMENTS OF CASH FLOWS",heading_path="/*/*[2]/*[89]/*[2]/*[4]")}
def aid(n):return ["f-"+str(x) for x in range(n,n+3)]
A={
 "revenue":("a_operations","Total net revenue","RevenueFromContractWithCustomerExcludingAssessedTax",aid(62),"revenue"),
 "cost_of_revenue":("a_operations","Total costs","CostOfGoodsAndServicesSold",aid(71),None),
 "operating_income":("a_operations","Income from operations","OperatingIncomeLoss",aid(83),"operating_income"),
 "net_income":("a_operations","Net income","NetIncomeLoss",aid(101),"net_income"),
 "operating_cash_flow":("a_cash","Net cash provided by operating activities","NetCashProvidedByUsedInOperatingActivities",aid(269),"operating_cash_flow"),
 "ppe_payments":("a_cash","Payments to acquire property, plant and equipment","PaymentsToAcquirePropertyPlantAndEquipment",aid(272),"capital_expenditure")}
C={
 "revenue":("c_operations","Total sales","Revenues",["Tc_7OSahDCN_0a3g8Cx8OklOg_7_3","Tc_G-mPjzbB-kCUf7EhEt_k6w_7_6"],"revenue"),
 "gross_profit":("c_operations","Gross profit","GrossProfit",["Tc_5xOGtHW_g0GF9lac6i0BjA_14_3","Tc_8OZuPdgLd0ilYnzlkq1I-w_14_6"],"gross_profit"),
 "operating_income":("c_operations","Operating loss","OperatingIncomeLoss",["Tc_DfW7tKLJ3UStVbHssdjQ-w_21_3","Tc_QrvB2rmJ502vbFZRSguU-w_21_6"],"operating_income"),
 "net_income":("c_operations","Net loss","NetIncomeLoss",["Tc_FgfoSb_6x0Owrbo-NHfmCA_31_3","Tc_aqjyKqZmokWSylNSXSxIog_31_6"],"net_income"),
 "operating_cash_flow":("c_cash","Net cash provided by operating activities","NetCashProvidedByUsedInOperatingActivities",["Tc_TFs4B8Idl0ehIEkZN_756A_31_3","Tc_SquU20XWiEyFQbv02yK-Ow_31_6"],"operating_cash_flow"),
 "ppe_payments":("c_cash","Purchases of property, equipment and improvements","PaymentsToAcquirePropertyPlantAndEquipment",["Tc_vGQYIbgnBk6hjn0MCsigOQ_36_3","Tc_fEgapX4aLE2V910aFXfHCA_36_6"],"capital_expenditure")}
CATALOG={"version":V,"source_type":"reported_actual",
 "fy_yoy":"current / prior - 1, same original consecutive full fiscal years, positive prior and nonnegative current only. 365/366-day calendar years treated as matching FY, not annualized. Negative/zero/sign-change growth is held, never absolute-value growth.",
 "margin":"same original same fiscal year numerator divided by displayed total revenue, positive denominator, signed numerator permitted",
 "agilent_gross":"derived total net revenue less displayed total cost of products and services; exact original CostOfGoodsAndServicesSold is absent from normalized field, source-only candidate, not reported GrossProfit or canonical normalized acceptance",
 "csp_gross":"reported displayed GrossProfit; no substitution",
 "fcf":"reported cash from operations less reported positive-tag cash payments to acquire property/plant/equipment; defined CFO-less-PP&E proxy only, not unrestricted, distributable, unlevered or comprehensive FCF; no valuation eligibility",
 "missing":"hold negative/zero growth basis; never use diluted/weighted-average shares as actual shares. No market/forward/consensus/multiples or TTM/CAGR extrapolation."}
need=o.need
def parse_10k(raw,r):
    need(o.digest(raw)==r["sha256"] and len(raw)==r["raw_bytes"],"archive_raw_pin")
    h=raw.split(b"<DOCUMENT>",1)[0]
    acc=o.header_literal(h,"ACCESSION NUMBER:",rb"[0-9]{10}-[0-9]{2}-[0-9]{6}")
    form=o.header_literal(h,"CONFORMED SUBMISSION TYPE:",rb"10-K")
    filed=dt.datetime.strptime(o.header_literal(h,"FILED AS OF DATE:",rb"[0-9]{8}"),"%Y%m%d").date().isoformat()
    pe=dt.datetime.strptime(o.header_literal(h,"CONFORMED PERIOD OF REPORT:",rb"[0-9]{8}"),"%Y%m%d").date().isoformat()
    cik=o.header_literal(h,"CENTRAL INDEX KEY:",rb"[0-9]{10}")
    ac=re.findall(rb"(?m)^<ACCEPTANCE-DATETIME>([0-9]{14})\r?$",h);need(len(ac)==1,"header_acceptance")
    accepted=dt.datetime.strptime(ac[0].decode("ascii"),"%Y%m%d%H%M%S").isoformat()
    need((acc,cik,form,filed)==(r["accession"],r["cik"],r["form"],r["filing_date"]) and pe<=filed and accepted[:10]<=filed,"header_ledger_identity")
    ds=re.findall(rb"<DOCUMENT>\s*(.*?)</DOCUMENT>",raw,re.S)
    declared=int(o.header_literal(h,"PUBLIC DOCUMENT COUNT:",rb"[0-9]+"));need(len(ds)==declared,"submission_denominator")
    prim=[d for d in ds if re.search(rb"(?m)^<TYPE>10-K[ \t]*\r?$",d)];need(len(prim)==1,"one_primary_10k")
    d=prim[0];dh=d.split(b"<TEXT>",1)[0]
    name=o.header_literal(dh,"<FILENAME>",rb"[A-Za-z0-9_.-]+")
    need(re.search(rb"(?m)^<SEQUENCE>1\s*$",dh) is not None and d.count(b"<TEXT>")==1 and d.count(b"</TEXT>")==1,"primary_wrapper")
    t=d.split(b"<TEXT>",1)[1].split(b"</TEXT>",1)[0].strip()
    need(t.startswith(b"<XBRL>") and t.endswith(b"</XBRL>"),"ixbrl_wrapper")
    doc=t[len(b"<XBRL>"):-len(b"</XBRL>")].strip();need(b"<!DOCTYPE" not in doc.upper(),"no_doctype")
    root=o.etree.fromstring(doc,o.etree.XMLParser(resolve_entities=False,no_network=True,recover=False));need(root.tag==sem.XHTML+"html","root")
    return root,dict(cik=cik,accession=acc,form=form,official_filing_date=filed,acceptance_local_sec=accepted,acceptance_timezone_basis="SEC header local Eastern; not official filing date",filing_report_period=pe,header_sha256=o.digest(h),submission_documents=declared,primary_document_sha256=o.digest(doc),primary_document_bytes=len(doc),primary_filename=name,primary_locator_from_archived_filename=f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc.replace('-','')}/{name}",raw_sha256=o.digest(raw),raw_bytes=len(raw))
def observation(root,m,cache,role,definition,period,i):
    tb,label,tag,ids,field=definition;start,end=period;fid=ids[i]
    ns=root.xpath("//*[@id=$id]",id=fid);need(len(ns)==1 and ns[0].tag=="{"+o.IX+"}nonFraction","unique_displayed_fact")
    n=ns[0];need(o.qname(n,n.get("name"))[1]==tag,"tag")
    need(o.context(o.id_map(root.iter("{"+o.XBRLI+"}context"))[n.get("contextRef")])==(m["cik"],start,end),"period")
    need(o.unit(o.id_map(root.iter("{"+o.XBRLI+"}unit"))[n.get("unitRef")])==(o.ISO,"USD"),"unit")
    spec=TABLES[tb];placement=sem.exact_placement(root,n,spec,label)
    if "heading_path" in spec:
        h=root.getroottree().xpath(spec["heading_path"]);table=next(x for x in n.iterancestors() if x.tag==sem.XHTML+"table")
        need(len(h)==1 and sem.text(h[0])==spec["heading"] and h[0].getparent() is table.getparent() and h[0] in list(table.itersiblings(preceding=True)),"page_heading")
        placement.update(statement_caption=spec["heading"],heading_locator=spec["heading_path"],heading_serialized_sha256=o.digest(o.etree.tostring(h[0],encoding="utf-8",with_tail=False)))
    if role=="cost_of_revenue" and field is None:
        table=next(x for x in n.iterancestors() if x.tag==sem.XHTML+"table")
        labels=[sem.text(t[0]) for t in table.iter(sem.XHTML+"tr") if len(t)]
        need(all(k in labels for k in ["Cost of products","Cost of services and other","Total costs","Research and development"]) and labels.index("Total costs")==labels.index("Cost of services and other")+1 and labels.index("Total costs")<labels.index("Research and development"),"cost_of_goods_semantics")
    v=o.decimal_ix(n)[0];f=dict(taxonomy="us-gaap",tag=tag,unit="USD",cik=m["cik"],start_date=start,end_date=end,value=str(v),accession=m["accession"],form=m["form"],filed=m["official_filing_date"])
    w=o.fact_matches(root,f);need(w["status"]==sem.MATCH and fid in {z["fact_id"] for z in w["occurrences"]},"original_exact_fact")
    def matches(x):return (x.get("taxonomy"),x.get("tag"),x.get("unit"),x.get("start"),x.get("end"),x.get("accn"),x.get("filed"),x.get("form"))==("us-gaap",tag,"USD",start,end,m["accession"],m["official_filing_date"],m["form"])
    hits=[] if field is None else [x for x in cache["fields"].get(field,[]) if matches(x)]
    if field is not None:need(hits and {Decimal(str(x["val"])) for x in hits}=={v},"cache_exact_tuple")
    else:need(not any(matches(x) for x in cache["fields"]["cost_of_revenue"]),"source_only_absence")
    item=dict(role=role,source_fact=f,placement=placement,original_fact_witness=w,cache_field=field,cache_matches=hits,value=str(v),basis="direct_displayed_and_cache" if hits else "direct_displayed_original_only_normalized_tag_missing",status="source_exact_for_review",canonical_eligible=False,canonical_admitted=False)
    return dict(observation_id=o.sha(item),**item)
def fiscal_pair(current,prior):
    a,b=map(dt.date.fromisoformat,current);c,d=map(dt.date.fromisoformat,prior)
    return a==d+dt.timedelta(days=1) and a.month==c.month and a.day==c.day and b.month==d.month and b.day==d.day and b.year==d.year+1 and (b-a).days+1 in (365,366) and (d-c).days+1 in (365,366)
def same_source(x,m,period):
    f=x["source_fact"];return x["status"]=="source_exact_for_review" and (f["cik"],f["accession"],f["unit"],f["start_date"],f["end_date"])==(m["cik"],m["accession"],"USD",*period)
def derived_operand(role,inputs,meta,period):
    expected={"gross_profit":("revenue","cost_of_revenue"),"fcf":("operating_cash_flow","ppe_payments")}
    need(tuple(x["role"] for x in inputs)==expected[role] and all(same_source(x,meta,period) for x in inputs),"derived_operand_roles")
    a,b=[Decimal(x["value"]) for x in inputs];need(a.is_finite() and b.is_finite() and b>=0,"payment_or_cost_sign")
    with localcontext() as ctx:
        ctx.prec=50;v=a-b
    if role=="gross_profit":need(a>0,"revenue_positive")
    f=dict(cik=meta["cik"],accession=meta["accession"],filed=meta["official_filing_date"],unit="USD",start_date=period[0],end_date=period[1])
    item=dict(role=role,source_fact=f,value=str(v),status="source_exact_for_review",basis="derived_gross_from_reported_revenue_and_cost" if role=="gross_profit" else "defined_cfo_less_reported_ppe_payments",operand_ids=[x["observation_id"] for x in inputs],canonical_eligible=False,canonical_admitted=False)
    return dict(observation_id=o.sha(item),**item)
def metric(role,kind,a,b,m,period,prior=None):
    need(same_source(a,m,period) and a["role"]==role,"metric_current")
    x=Decimal(a["value"]);need(x.is_finite(),"finite")
    basis=a["basis"]
    ids=[a["observation_id"]];v=None;status="source_exact_for_review";reason=None
    if kind=="value":v=x;formula=CATALOG["fcf" if role=="fcf" else "agilent_gross"];unit="USD"
    else:
        need(b is not None,"denominator")
        pp=prior if kind=="yoy" else period
        need(same_source(b,m,pp) and b["role"]==(role if kind=="yoy" else "revenue"),"metric_denominator_role")
        if kind=="yoy":need(a["basis"]==b["basis"],"same_metric_basis")
        y=Decimal(b["value"]);need(y.is_finite(),"finite_denominator");ids.append(b["observation_id"])
        formula=CATALOG["fy_yoy" if kind=="yoy" else "margin"];unit="ratio"
        with localcontext() as ctx:
            ctx.prec=50
            if kind=="yoy":
                need(fiscal_pair(period,prior),"noncomparable_fy")
                if y<=0 or x<0:
                    status="held_negative_zero_or_sign_change_growth_basis"
                    if y==0:reason="zero_prior"
                    elif y<0 and x<0:reason="negative_current_and_prior"
                    elif y<0 and x>0:reason="sign_change_negative_to_positive"
                    elif y<0:reason="prior_negative_current_zero"
                    else:reason="sign_change_positive_to_negative"
                else:v=x/y-1
            elif y<=0:status="held_nonpositive_revenue";reason="nonpositive_revenue"
            else:v=x/y
    name=(("gross_profit_derived" if basis=="derived_gross_from_reported_revenue_and_cost" else "reported_gross_profit") if role=="gross_profit" else ("defined_cfo_less_ppe_payments" if role=="fcf" else role))+("" if kind=="value" else "_"+kind)
    return dict(cik=m["cik"],metric=name,period_type="annual",period_start=period[0],period_end=period[1],prior_period=prior,currency="USD",unit=unit,value=str(v) if v is not None else None,status=status,missing_reason=reason,source_accession=m["accession"],source_filing_date=m["official_filing_date"],formula_version=V,formula=formula,operand_ids=ids,source_basis=basis,independent_review="pending",canonical_eligible=False,canonical_admitted=False,valuation_eligible=False)
def build(inp,ledger,out,shards):
    need(not out.exists(),"immutable_output")
    lb=ledger.read_bytes();lp=sem.pin_match(lb,LEDGER);l=json.loads(gzip.decompress(lb));need(len(l)==198133 and sum(z["status"]=="archived" for z in l.values())==197963,"ledger_denominator")
    path=shards/(SHARD+".tar");need(o.digest(path.read_bytes())==SHARD,"shard_pin")
    out.mkdir();counts=collections.Counter();pins=[]
    with tarfile.open(path,"r:") as tar:
        members=tar.getmembers()
        for cik,s in SOURCES.items():
            a=s["accession"];r=l[a];need((r["cik"],r["form"],r["filing_date"],r["status"],r["release_asset_sha256"])==(cik,"10-K","2026-12-21","archived",SHARD),"archive_scope")
            b=(inp/(a+".txt.gz")).read_bytes();need(o.digest(b)==s["member"] and len(b)==r["archive_bytes"],"raw_member")
            ms=[m for m in members if m.name==r["raw_file"]];need(len(ms)==1 and tar.extractfile(ms[0]).read()==b,"member_parity")
            root,m=parse_10k(gzip.decompress(b),r);periods=s["periods"]
            need(m["filing_report_period"]==periods[0][1] and all(fiscal_pair(x,y) for x,y in zip(periods,periods[1:])),"fiscal_periods")
            cb=(inp/(cik+".json.gz")).read_bytes();cp=sem.pin_match(cb,s["cache"]);cache=json.loads(gzip.decompress(cb));need(cache["cik"]==cik,"cache_cik")
            defs=A if cik=="0001090872" else C
            obs={k:[observation(root,m,cache,k,v,p,i) for i,p in enumerate(periods)] for k,v in defs.items()}
            fs=[x for v in obs.values() for x in v];dvs=[]
            if "gross_profit" not in obs:
                obs["gross_profit"]=[derived_operand("gross_profit",[obs["revenue"][i],obs["cost_of_revenue"][i]],m,p) for i,p in enumerate(periods)];dvs.extend(obs["gross_profit"])
            obs["fcf"]=[derived_operand("fcf",[obs["operating_cash_flow"][i],obs["ppe_payments"][i]],m,p) for i,p in enumerate(periods)];dvs.extend(obs["fcf"])
            rows=[]
            for role in ("revenue","gross_profit","operating_income","net_income","operating_cash_flow","ppe_payments","fcf"):
                for i,(p,q) in enumerate(zip(periods,periods[1:])):rows.append(metric(role,"yoy",obs[role][i],obs[role][i+1],m,p,q))
            for role in ("gross_profit","operating_income","net_income","fcf"):
                for i,p in enumerate(periods):rows.append(metric(role,"margin",obs[role][i],obs["revenue"][i],m,p))
            for role in (["gross_profit","fcf"] if cik=="0001090872" else ["fcf"]):
                for i,p in enumerate(periods):rows.append(metric(role,"value",obs[role][i],None,m,p))
            need(len(rows)==(32 if cik=="0001090872" else 17) and len({(z["metric"],z["period_end"]) for z in rows})==len(rows),"metric_slot_denominator")
            counts["source_fact_denominator"]+=len(fs);counts["exact_source_facts"]+=len(fs);counts["exact_cache_facts"]+=sum(bool(x["cache_matches"]) for x in fs);counts["original_only_missing_normalized_tag"]+=sum(not x["cache_matches"] for x in fs);counts["derived_operand_count"]+=len(dvs);counts["metric_denominator"]+=len(rows)
            for x in rows:counts[x["status"]]+=1
            pins.append(o.write(out/(P+cik+".json"),dict(schema_version=1,source=m,archive_member_pin=o.pin(b),archive_shard_sha256=SHARD,source_cache_pin=cp,source_cache_retrieved_at=cache["retrieved_at"],fiscal_periods=[dict(start_date=p[0],end_date=p[1],days=(dt.date.fromisoformat(p[1])-dt.date.fromisoformat(p[0])).days+1) for p in periods],source_facts=fs,derived_operands=dvs,derived_rows=rows,catalog=CATALOG,canonical_admitted=0,independent_review="pending")))
    need(counts["source_fact_denominator"]==30 and counts["exact_cache_facts"]==27 and counts["derived_operand_count"]==8 and counts["metric_denominator"]==49 and counts["held_negative_zero_or_sign_change_growth_basis"]==2,"scope_conservation")
    return o.write(out/(P+"receipt.json"),dict(schema_version=1,version=V,main=MAIN,registry=REGISTRY,source_cache_commit=CACHE,source_cache_tree=TREE,parent=PARENT,lease=LEASE,ledger_pin=lp,source_documents=2,counts=dict(counts),panels=pins,canonical_admitted=0,production_rows=0,independent_review="pending",scope_remaining=0,broader_us_backlog="not measured in this two-issuer scope",catalog=CATALOG))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for arg in ("input","ledger","output","shards"):p.add_argument("--"+arg,type=Path,required=True)
    a=p.parse_args();print(json.dumps(build(a.input,a.ledger,a.output,a.shards),sort_keys=True))
