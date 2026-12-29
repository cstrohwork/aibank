#!/usr/bin/env python3
"""New #227 exact retained-US QoQ and aligned margin review slots; no acquisition/admission."""
import argparse,collections,importlib,json
from pathlib import Path
# Existing #570 helper scripts are pinned by Git blob. For inherited helpers
# absent from a shallow branch checkout, retrieve exact public bytes from
# https://api.github.com/repos/cstrohwork/aibank/git/blobs/<sha>,
# decode base64, verify the Git blob SHA and put them on PYTHONPATH.
import prepare_us_fundamental_russell_review_cursor_355_563 as cursor
import prepare_us_fundamental_ttm_bridge_290_309 as ttm
core=cursor.yoy
ASOF="2026-12-28"
VERSION="cs227-us-qoq-aligned-margin-scope45-1.0.0"
PARENT="1b86a9c760a74d962b6cba6c0447b324f252adb1"
MAIN="4cb03c8bf494a69fd7f3796221686abc0185f71a"
REGISTRY="76649776d1066404952dc6d748e50995eaa5b272"
RECEIPT_SHA="6af71fc23b5c227be72734b8c89fd1209c44dd706810d3bd1c5cccf9ac437de8"
RECEIPT_BLOB="d0991c00d55379e80dc320c3de2fdb233d50f94d"
LEASE=[8178313467,8178313807,8178314164,8178317879,8178318196,8178318481]
PREFIX="2026-12-29-us-qoq-margins-scope45-"
SCOPE=("0000039020","0000046129","0000924822","0001057379","0001349436","0001421517","0001530979","0001579733","0001598665","0001625278","0000318300","0000715579","0000706698","0000928658","0001315257","0001826470","0001015383","0001163370","0000071829","0001000623","0001327688","0001614178","0001743725","0001853145","0001538379","0001682745","0001701758","0000895447","0000069488","0001490281","0000076267","0001325618")
QOQ=("revenue","gross_profit","operating_income","net_income","operating_cash_flow","capital_expenditure","depreciation_amortization","eps_diluted")
MARGINS=("gross_profit","operating_income","net_income")
HELPERS={**cursor.HELPERS,"prepare_us_fundamental_russell_review_cursor_355_563.py":"095a097db4645426021d5584fae2dbbe73fa2495"}
CATALOG={"version":VERSION,"qoq":"direct reported discrete issuer fiscal quarter / immediately preceding original-vintage cached discrete fiscal quarter - 1; same USD concept, adjacent intervals, comparable length, revenue anchors for identical periods and filings, no conflicting retained vintage; Q1 uses only explicitly reported Q4 within authenticated prior FY filing, never FY less 9M inference",
"margin":"direct reported gross profit, operating income or consolidated NetIncomeLoss / direct same-filing same-period positive revenues; annual or discrete quarter; negative earnings margin allowed, not a growth rate",
"gate":"All amounts in native USD. Existing #570 YoY/TTM immutable. EPS held absent split basis; no estimates/valuation. Numeric cache-calculation review candidates are not original-filing authentication, SQL admission or production; held rows remain null."}
class Hold(Exception): pass
def check(ok,reason):
    if not ok:raise Hold(reason)
def compatible_length(a,b):
    return 66<=core.duration(a)<=111 and 66<=core.duration(b)<=111 and abs(core.duration(a)-core.duration(b))<=7
def adjacent(a,b):
    return compatible_length(a,b) and core.day(b["end"])+ttm.DAY==core.day(a["start"])
def no_conflict(facts,ref,observe,why):
    for f in facts:
        if ttm.valid_fact(f,ASOF) and ttm.same_concept(ref,f) and (f["start"],f["end"])==(ref["start"],ref["end"]) and f["val"]!=ref["val"]:
            observe(f);raise Hold(why+"_vintage_conflict")
def unique_original(facts,observe,why):
    ff=list(facts)
    for f in ff:observe(f)
    check(bool(ff),why+"_missing")
    check(len({(f["start"],f["end"],f["val"],f["accn"],f["filed"],f["form"],f["fy"],f["fp"]) for f in ff})==1,why+"_ambiguous")
    return min(ff,key=lambda f:str(f.get("frame") or ""))
def direct(period,m,raw,cik,observe):
    fact,why=ttm.direct(period,m,raw["fields"].get(m,[]),cik)
    check(why is None,why or "current_source_missing")
    observe(fact)
    check(m!="net_income" or fact["tag"]=="NetIncomeLoss","unsupported_earnings_scope")
    check(m!="capital_expenditure" or fact["tag"]=="PaymentsToAcquirePropertyPlantAndEquipment","unsupported_capex_concept")
    check(fact["form"] in ("10-K","10-Q"),"amended_current_filing_vintage_held")
    no_conflict(raw["fields"].get(m,[]),fact,observe,"current")
    return fact
def same_period(f,g):
    return (f["start"],f["end"])==(g["start"],g["end"])
def current_anchor(cik,u,raw,witness):
    q=direct(u["periods"]["quarterly"],"revenue",raw,cik,lambda f:witness("revenue",f))
    check(q["form"]=="10-Q" and q["fp"] in ("Q1","Q2","Q3") and 66<=core.duration(q)<=111,"current_discrete_fiscal_anchor")
    rev=raw["fields"].get("revenue",[])
    ff=[f for f in rev if ttm.valid_fact(f,ASOF) and ttm.same_concept(q,f) and adjacent(q,f) and core.day(f["filed"])<core.day(q["filed"])]
    if q["fp"]=="Q1":
        a=direct(u["periods"]["annual"],"revenue",raw,cik,lambda f:witness("revenue",f))
        check(a["form"]=="10-K" and a["fp"]=="FY" and a["fy"]+1==q["fy"] and core.day(a["end"])+ttm.DAY==core.day(q["start"]) and 350<=core.duration(a)<=380,"prior_annual_fiscal_anchor")
        # Require a discrete quarter literally present in this actual FY filing.
        ff=[f for f in ff if ttm.same_filing(f,a) and f["end"]==a["end"]]
    else:
        fp="Q"+str(int(q["fp"][-1])-1)
        ff=[f for f in ff if f["form"]=="10-Q" and f["fy"]==q["fy"] and f["fp"]==fp]
    p=unique_original(ff,lambda f:witness("revenue",f),"prior_adjacent_revenue_original")
    no_conflict(rev,p,lambda f:witness("revenue",f),"prior_revenue")
    return q,p
def growth(c,p):
    if p==0:raise Hold("zero_growth_base")
    if p<0:raise Hold("sign_change_growth_basis" if c>=0 else "negative_growth_basis")
    if c<0:raise Hold("sign_change_growth_basis")
    v=c/p-1;check(core.finite(v),"nonfinite_growth");return v
def ratio(n,d):
    check(d>0,"nonpositive_revenue_denominator")
    v=n/d;check(core.finite(v),"nonfinite_margin");return v
def row(cik,period,m,calculation,view):
    return dict(cik=cik,period_type=period,period_end=view["view"]["period_end"],metric=m,calculation=calculation,currency="USD",as_of=ASOF,formula_version=VERSION,value=None,status=None,unit=None,start_date=None,end_date=None,basis=None,method=None,input_ids=[],operand_roles={},canonical_admitted=False,canonical_eligible=False,original_filing_authentication="pending",review_status="not_independently_reviewed")
def candidate(r,value,current,ids,roles,basis,method):
    r.update(value=value,status="available",unit="ratio",start_date=current["start"],end_date=current["end"],input_ids=list(dict.fromkeys(ids)),operand_roles=roles,basis=basis,method=method)
    return r
def issuer(cik,u,raw):
    ev={};rows=[]; anchor_ids=[]
    def evidence(m,f):return ttm.source_evidence(ev,cik,m,f)
    def anchor(m,f):
        eid=evidence(m,f)
        if eid not in anchor_ids:anchor_ids.append(eid)
        return eid
    qv=u["periods"]["quarterly"]
    anchor_hold=None
    try:q,p=current_anchor(cik,u,raw,anchor)
    except Hold as e:anchor_hold=str(e)
    for m in QOQ:
        r=row(cik,"quarterly",m,"qoq",qv); ids=[]
        def observe(f):
            eid=evidence(m,f)
            if eid not in ids:ids.append(eid)
            return eid
        try:
            if m=="eps_diluted":raise Hold("eps_split_share_basis_not_established")
            if anchor_hold:raise Hold(anchor_hold)
            cur=direct(qv,m,raw,cik,observe)
            check(ttm.same_filing(cur,q) and same_period(cur,q),"quarter_metric_not_revenue_filing_period")
            prior=unique_original((f for f in raw["fields"].get(m,[]) if ttm.valid_fact(f,ASOF) and ttm.same_concept(cur,f) and ttm.same_filing(f,p) and same_period(f,p)),observe,"prior_adjacent_metric_original")
            no_conflict(raw["fields"].get(m,[]),prior,observe,"prior_metric")
            check(adjacent(cur,prior),"quarter_period_not_adjacent_or_comparable")
            if m=="capital_expenditure":check(min(cur["val"],prior["val"])>=0,"capex_sign_or_scope")
            c_id,p_id=observe(cur),observe(prior);q_id,p_rev_id=anchor("revenue",q),anchor("revenue",p)
            v=growth(cur["val"],prior["val"])
            candidate(r,v,cur,ids+anchor_ids,{"current_metric":c_id,"prior_metric":p_id,"current_revenue_anchor":q_id,"prior_revenue_anchor":p_rev_id},["direct_discrete_same_concept_currency","adjacent_fiscal_quarters_same_filing_anchors"],"reported_qoq_not_organic")
        except Hold as e:r.update(status=str(e),input_ids=list(dict.fromkeys(ids+anchor_ids)))
        rows.append(r)
    for period in ("annual","quarterly"):
        view=u["periods"][period]
        for m in MARGINS:
            r=row(cik,period,m,"margin",view);ids=[]
            def witness(k,f):
                eid=evidence(k,f)
                if eid not in ids:ids.append(eid)
                return eid
            try:
                rev=direct(view,"revenue",raw,cik,lambda f:witness("revenue",f))
                cur=direct(view,m,raw,cik,lambda f:witness(m,f))
                lo,hi=(350,380) if period=="annual" else (66,111)
                check(lo<=core.duration(rev)<=hi and ((period=="annual" and rev["form"]=="10-K" and rev["fp"]=="FY") or (period=="quarterly" and rev["form"]=="10-Q" and rev["fp"] in ("Q1","Q2","Q3"))),"margin_fiscal_anchor")
                check(ttm.same_filing(rev,cur) and same_period(rev,cur),"margin_filing_or_period_mismatch")
                v=ratio(cur["val"],rev["val"])
                candidate(r,v,cur,ids,{"numerator":witness(m,cur),"revenue_denominator":witness("revenue",rev)},["same_filing_same_period_native_USD","negative_numerator_valid" if cur["val"]<0 else "nonnegative_numerator"],"reported_margin")
            except Hold as e:r.update(status=str(e),input_ids=list(dict.fromkeys(ids)))
            rows.append(r)
    return rows,ev
def verify(cik,rows,ev,raw):
    facts={m:{core.key(f) for f in fs} for m,fs in raw["fields"].items()}
    for eid,item in ev.items():
        core.need(core.sha(item)==eid,"witness content hash")
        for i in item["payload"]["inputs"]:core.need(i["cik"]==cik and core.ikey(i) in facts[i["metric"]],"raw tuple mismatch")
    recomputed=0
    for r in rows:
        core.need(r["canonical_admitted"] is False and r["canonical_eligible"] is False and all(e in ev for e in r["input_ids"]),"row admission or evidence invariant")
        if r["status"]!="available":
            core.need(r["value"] is None and not r["operand_roles"],"held row/value invariant");continue
        roles={k:ev[v]["payload"] for k,v in r["operand_roles"].items()}
        core.need(all(v in r["input_ids"] for v in r["operand_roles"].values()),"operand role link")
        if r["calculation"]=="qoq":
            c,p,q,pr=(roles[k] for k in ("current_metric","prior_metric","current_revenue_anchor","prior_revenue_anchor"))
            core.need(c["metric"]==p["metric"]==r["metric"] and q["metric"]==pr["metric"]=="revenue","qoq metric roles")
            ci,pi,qi,pri=(z["inputs"][0] for z in (c,p,q,pr))
            core.need(all(ci[k]==qi[k] and pi[k]==pri[k] for k in ("accession","filed","start_date","end_date","fiscal_year","fiscal_period","form")),"qoq source anchors")
            cl=(core.day(ci["end_date"])-core.day(ci["start_date"])).days+1
            pl=(core.day(pi["end_date"])-core.day(pi["start_date"])).days+1
            core.need(core.day(pi["end_date"])+ttm.DAY==core.day(ci["start_date"]) and ci["tag"]==pi["tag"] and ci["unit"]==pi["unit"]=="USD" and 66<=cl<=111 and 66<=pl<=111 and abs(cl-pl)<=7,"qoq comparable source")
            core.need(ci["form"]=="10-Q" and pi["filed"]<ci["filed"] and ((ci["fiscal_period"]=="Q1" and pi["form"]=="10-K" and pi["fiscal_period"]=="FY" and pi["fiscal_year"]+1==ci["fiscal_year"]) or (ci["fiscal_period"] in ("Q2","Q3") and pi["form"]=="10-Q" and pi["fiscal_period"]=="Q"+str(int(ci["fiscal_period"][-1])-1) and pi["fiscal_year"]==ci["fiscal_year"])),"qoq fiscal form replay")
            core.need(p["value"]>0 and c["value"]>=0,"qoq sign replay")
            expected=c["value"]/p["value"]-1
        else:
            c,p=(roles[k] for k in ("numerator","revenue_denominator"))
            ci,pi=(z["inputs"][0] for z in (c,p))
            core.need(c["metric"]==r["metric"] and p["metric"]=="revenue" and all(ci[k]==pi[k] for k in ("accession","filed","start_date","end_date","fiscal_year","fiscal_period","form","unit")),"margin aligned source")
            core.need(p["value"]>0,"margin denominator replay")
            expected=c["value"]/p["value"]
        core.need(expected==r["value"] and core.finite(expected) and r["end_date"]==r["period_end"],"numeric replay")
        recomputed+=1
    return len(ev),recomputed
def build(statements,cache,previous,out):
    for name,sha in HELPERS.items():
        mod=importlib.import_module(name[:-3]);core.need(core.pin(Path(mod.__file__))["git_blob"]==sha,"helper drift:"+name)
    pp=core.pin(previous/(cursor.PREFIX+"receipt.json"));core.need(pp["sha256"]==RECEIPT_SHA and pp["git_blob"]==RECEIPT_BLOB,"prior receipt drift")
    rec=json.loads((previous/(cursor.PREFIX+"receipt.json")).read_bytes())
    core.need(tuple(x["cik"] for x in rec["review_prioritization"]["candidate_order"][16:48])==SCOPE,"rank scope drift")
    units,desc,source_pins,prior_pins,_=cursor.read_scope(statements)
    core.need(rec["source_receipt_pins"]==source_pins and rec["prior_metric_receipt_pins"]==prior_pins,"source receipt lineage")
    ui={x["cik"]:x for x in units};roster={x["cik"]:x for x in rec["issuer_review_roster"]};panels={x["path"]:x for x in rec["cohorts"]}
    core.need(not out.exists(),"immutable output exists");out.mkdir()
    status=collections.Counter();by=collections.Counter();holds=collections.Counter();recomputed=refs=0;outputs=[];issuers_with=set()
    for i in range(0,len(SCOPE),4):
        results=[];evidence={};sources={}
        for cik in SCOPE[i:i+4]:
            unit=ui[cik];u,raw,src=cursor.prior.authenticated_unit(statements,cache,unit,desc[unit["cohort"]])
            core.need(src==roster[cik]["source"],"exact prior source record")
            d=panels[roster[cik]["panel"]];p=previous/d["path"];core.need(core.pin(p)=={k:d[k] for k in ("bytes","sha256","git_blob")},"prior panel drift")
            orig=json.loads(p.read_bytes());core.need(orig["source_units"][cik]==src,"prior panel source")
            core.need(all(x["calculation"] not in ("qoq","margin") for x in orig["rows"] if x["cik"]==cik),"existing slot overlap")
            rr,es=issuer(cik,u,raw);n,k=verify(cik,rr,es,raw);refs+=n;recomputed+=k
            core.need(len(rr)==14 and len({(r["period_type"],r["calculation"],r["metric"]) for r in rr})==14,"per issuer denominator")
            for r in rr:
                status[r["status"]]+=1;by[r["period_type"]+":"+r["calculation"]+":"+r["metric"]+":"+r["status"]]+=1
                if r["status"]=="available":issuers_with.add(cik)
                else:holds[r["status"]]+=1
            results+=rr;evidence.update(es);sources[cik]={**src,"prior_panel":d["path"],"prior_panel_pin":core.pin(p),"name":raw["entity_name"]}
        name=PREFIX+f"{i//4+1:02d}.json";coverage=dict(slots=len(results),status_counts=dict(collections.Counter(r["status"] for r in results)),canonical_admitted=0)
        outputs.append({**core.write(out/name,dict(schema_version=1,status="candidate_for_independent_review_not_production",as_of=ASOF,source_revision=cursor.SOURCE,catalog=CATALOG,rows=results,evidence=evidence,source_units=sources,coverage=coverage)),"ciks":list(sources),"coverage":coverage})
    core.need(sum(status.values())==448 and recomputed==status["available"],"global denominator/replay")
    return core.write(out/(PREFIX+"receipt.json"),dict(schema_version=1,catalog=CATALOG,as_of=ASOF,preparation_date="2026-12-29",parent=PARENT,source_main=MAIN,registry=REGISTRY,source_revision=cursor.SOURCE,companyfacts_tree=cursor.COMPANYFACTS_TREE,filed_statements_tree=cursor.FILED_STATEMENTS_TREE,lease_comments=LEASE,prior_receipt_pin=pp,helper_git_pins=HELPERS,helper_blob_reproduction="If inherited helper absent from checkout, exact public Git blobs API by SHA; decode base64 and verify Git blob SHA, use PYTHONPATH; never substitute latest",source_receipt_pins=source_pins,scope_ciks=list(SCOPE),scope_ranks=[17,48],candidate_issuer_denominator=32,approved_us_denominator=None,metric_slot_denominator=448,status_counts=dict(status),metric_status_counts=dict(by),held_reasons=dict(holds),issuers_with_any_candidate=len(issuers_with),exact_raw_evidence_tuples=refs,recomputed_available_rows=recomputed,original_filing_authentications=0,structural_rejects=0,canonical_admitted=0,estimate_rows=0,valuation_rows=0,remaining_ranked_nonoverlap_ciks=159,cohorts=outputs))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("statements","cache","previous","output"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();print(build(a.statements,a.cache,a.previous,a.output))
