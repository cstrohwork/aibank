#!/usr/bin/env python3
"""#227 scope46: retained actual annual 3-/5-year CAGR, separate 1-year aliases.
Nonproduction review slots; never authenticates primary filing or admits data.
"""
import argparse, collections, importlib, json
from pathlib import Path
import prepare_us_fundamental_russell_review_cursor_355_563 as cursor
import prepare_us_fundamental_ttm_bridge_290_309 as ttm

core=cursor.yoy
ASOF="2026-12-28"
VERSION="cs227-us-fiscal-cagr-scope46-1.0.0"
PARENT="1b86a9c760a74d962b6cba6c0447b324f252adb1"
MAIN="2c18727043947ab8f691fe74928a35b9514a97f7"
REGISTRY="d93f491fecbd9850c347535e5474f50ebcef4e36"
RECEIPT_SHA="6af71fc23b5c227be72734b8c89fd1209c44dd706810d3bd1c5cccf9ac437de8"
RECEIPT_BLOB="d0991c00d55379e80dc320c3de2fdb233d50f94d"
LEASE=[8179749711,8179750052,8179750340]
PREFIX="2026-12-29-us-cagr-scope46-"
SCOPE=("0000021175","0000070487","0000709337","0000737468","0000903651","0001005229","0001441683","0001519401","0001529274","0001617553","0001617640","0001683606","0001820144","0001835830","0001886428","0001708035","0000049754","0000807863","0001318008","0002083785","0001009829","0001421461","0000356171","0000714395","0000891166","0001476034","0000039311","0000750686","0000937098","0001422930","0001462056","0001573221")
METRICS=ttm.ADDITIVE+("free_cash_flow","eps_diluted","ebitda")
HELPERS={**cursor.HELPERS,"prepare_us_fundamental_russell_review_cursor_355_563.py":"095a097db4645426021d5584fae2dbbe73fa2495"}
CATALOG={"version":VERSION,
    "cagr_3y":"(latest full FY actual / FY actual three fiscal years earlier) ** (1/3) - 1",
    "cagr_5y":"(latest full FY actual / FY actual five fiscal years earlier) ** (1/5) - 1",
    "cagr_1y":"same mathematical formula as annual YoY; source-only alias to existing exact #570 FY YoY row, no duplicate numeric row; EPS held absent split basis; unavailable alias if no existing FY YoY row",
    "period":"each fiscal year must be directly reported original 10-K FY in retained cache, duration 350–380 days, contiguous annual boundaries, consecutive issuer fiscal years, adjacent length difference <=7 days, filed within 180 days of period end; same revenue measurement concept across chain, exact same filing/measurement period anchor for each metric, no conflicting eligible retained vintage for same metric/period",
    "sign":"positive growth base and intermediate amounts; negative, sign changes, zero base/intermediate explicitly held; terminal zero allowed (-100%); actual reported growth not organic",
    "fcf":"aligned reported net operating cash flow minus positive-disclosed/nonnegative PP&E purchases in same filing, fiscal period and native USD; no alternative capex concept or sign flip",
    "limits":"Consolidated NetIncomeLoss only, no alternate earnings/EBITDA proxy; EPS held without independently established split basis; no valuation, estimate or source-acquisition. Cache arithmetic candidates not original-filing authentication, independent QA, canonical or production admission."}

class Hold(Exception): pass
def check(ok,reason):
    if not ok:raise Hold(reason)
def annual(f):
    return ttm.valid_fact(f,ASOF) and f["form"]=="10-K" and f["fp"]=="FY" and 350<=core.duration(f)<=380 and 0<=(core.day(f["filed"])-core.day(f["end"])).days<=180
def adjacent(cur,prior):
    return annual(cur) and annual(prior) and core.compare_period(cur,prior,"annual") and core.day(prior["end"])+ttm.DAY==core.day(cur["start"]) and prior["fy"]+1==cur["fy"] and core.day(prior["filed"])<core.day(cur["filed"])
def same_period(a,b):
    return (a["start"],a["end"])==(b["start"],b["end"])
def unique(facts,observe,why):
    ff=list(facts)
    for f in ff:observe(f)
    check(bool(ff),why+"_missing")
    check(len({(f["start"],f["end"],f["val"],f["accn"],f["filed"],f["form"],f["fy"],f["fp"]) for f in ff})==1,why+"_ambiguous")
    return min(ff,key=lambda f:str(f.get("frame") or ""))
def no_conflict(facts,ref,observe,why):
    conflicts=[f for f in facts if ttm.valid_fact(f,ASOF) and ttm.same_concept(ref,f) and same_period(ref,f) and f["val"]!=ref["val"]]
    for f in conflicts:observe(f)
    check(not conflicts,why+"_vintage_conflict")
def direct(view,m,raw,cik,observe):
    f,reason=ttm.direct(view,m,raw["fields"].get(m,[]),cik)
    check(reason is None,reason or "current_source_missing")
    observe(f)
    check(annual(f),"current_not_original_full_fy")
    check(m!="net_income" or f["tag"]=="NetIncomeLoss","unsupported_earnings_scope")
    check(m!="capital_expenditure" or f["tag"]=="PaymentsToAcquirePropertyPlantAndEquipment","unsupported_capex_concept")
    no_conflict(raw["fields"].get(m,[]),f,observe,"current")
    return f
def fiscal_chain(cik,view,raw,n,observe):
    rev=raw["fields"].get("revenue",[])
    a=direct(view,"revenue",raw,cik,observe)
    chain=[a]
    for step in range(1,n+1):
        previous=unique((f for f in rev if annual(f) and ttm.same_concept(a,f) and adjacent(chain[-1],f)),observe,"prior_fy_revenue_"+str(step))
        no_conflict(rev,previous,observe,"prior_fy_revenue_"+str(step))
        chain.append(previous)
    return chain
def aligned_metric(cik,view,raw,m,chain,observe):
    cur=direct(view,m,raw,cik,observe)
    check(ttm.same_filing(cur,chain[0]) and same_period(cur,chain[0]),"current_metric_not_revenue_filing_period")
    fs=raw["fields"].get(m,[]); values=[cur]
    for i,anchor in enumerate(chain[1:],1):
        prior=unique((f for f in fs if annual(f) and ttm.same_concept(cur,f) and ttm.same_filing(f,anchor) and same_period(f,anchor)),observe,"prior_fy_metric_"+str(i))
        no_conflict(fs,prior,observe,"prior_fy_metric_"+str(i))
        check(adjacent(values[-1],prior),"metric_fiscal_chain_incompatible")
        values.append(prior)
    if m=="capital_expenditure":check(all(x["val"]>=0 for x in values),"capex_sign_or_scope")
    return values

def cagr(vals,n):
    check(len(vals)==n+1 and n in (3,5),"fiscal_chain_length")
    check(all(core.finite(v) for v in vals),"nonfinite_growth_input")
    p,c=vals[-1],vals[0]
    if p==0:raise Hold("zero_growth_base")
    if p<0:raise Hold("sign_change_growth_basis" if any(v>=0 for v in vals[:-1]) else "negative_growth_basis")
    if any(v<0 for v in vals[:-1]):raise Hold("sign_change_growth_basis")
    if any(v==0 for v in vals[1:-1]):raise Hold("zero_intermediate_growth_basis")
    ans=(c/p)**(1/n)-1
    check(core.finite(ans),"nonfinite_growth")
    return ans

def row(cik,view,m,n):
    end=view["view"]["period_end"]
    return dict(cik=cik,period_type="annual",period_end=end,metric=m,calculation=f"cagr_{n}y",horizon_years=n,currency="USD",as_of=ASOF,formula_version=VERSION,value=None,status=None,unit=None,start_date=None,end_date=None,base_period_start=None,base_period_end=None,basis=None,method=None,input_ids=[],operand_roles={},canonical_admitted=False,canonical_eligible=False,original_filing_authentication="pending",review_status="not_independently_reviewed")

def alias_rows(cik,orig,panel,pin):
    old={r["metric"]:r for r in orig["rows"] if r["cik"]==cik and r["period_type"]=="annual" and r["calculation"]=="yoy"}
    core.need(len(old)==8,"previous annual yoy slots")
    out=[]
    for metric in METRICS:
        prev=old.get(metric)
        state=("held_eps_split_share_basis_not_established" if metric=="eps_diluted" else "reference_existing_fy_yoy" if prev and prev["status"]=="available" else "held_existing_fy_yoy" if prev else "held_no_existing_fy_yoy_slot")
        out.append(dict(cik=cik,metric=metric,calculation="cagr_1y",status=state,value=None,existing_fy_yoy_status=prev["status"] if prev else None,source_panel=panel,source_panel_pin=pin,source_row_sha256=core.sha(prev) if prev else None,source_input_ids=prev["input_ids"] if prev else [],formula="one-year CAGR equals FY YoY; no duplicated numeric metric; reference source row only subject to its independent acceptance and basis",canonical_admitted=False))
    return out

def issuer(cik,u,raw):
    view=u["periods"]["annual"];ev={};rr=[]
    def evidence(m,f):return ttm.source_evidence(ev,cik,m,f)
    for n in (3,5):
        aids=[]
        def anchor_witness(f):
            eid=evidence("revenue",f)
            if eid not in aids:aids.append(eid)
            return eid
        try:
            chain=fiscal_chain(cik,view,raw,n,anchor_witness);anchor_hold=None
        except Hold as e:
            anchor_hold=str(e);chain=[]
        for m in METRICS:
            r=row(cik,view,m,n);ids=[]
            def witness(metric,f):
                eid=evidence(metric,f)
                if eid not in ids:ids.append(eid)
                return eid
            try:
                if m=="eps_diluted":raise Hold("eps_split_share_basis_not_established")
                if m=="ebitda":raise Hold("ebitda_definition_not_source_established")
                if anchor_hold:raise Hold(anchor_hold)
                if m=="free_cash_flow":
                    cfo=aligned_metric(cik,view,raw,"operating_cash_flow",chain,lambda f:witness("operating_cash_flow",f))
                    capex=aligned_metric(cik,view,raw,"capital_expenditure",chain,lambda f:witness("capital_expenditure",f))
                    check(all(ttm.same_filing(a,b) and same_period(a,b) for a,b in zip(cfo,capex)),"fcf_operand_period_filing_mismatch")
                    vals=[a["val"]-b["val"] for a,b in zip(cfo,capex)]
                    roles={"cfo_chain":[witness("operating_cash_flow",f) for f in cfo],"capex_chain":[witness("capital_expenditure",f) for f in capex]}
                    method="same_filing_cash_flow_minus_PPE_purchases_cagr"
                else:
                    facts=aligned_metric(cik,view,raw,m,chain,lambda f:witness(m,f))
                    vals=[f["val"] for f in facts]
                    roles={"metric_chain":[witness(m,f) for f in facts]}
                    method="reported_fiscal_growth_not_organic"
                v=cagr(vals,n);roles["revenue_chain"]=[anchor_witness(f) for f in chain]
                r.update(value=v,unit="ratio",status="available",start_date=chain[0]["start"],end_date=chain[0]["end"],base_period_start=chain[-1]["start"],base_period_end=chain[-1]["end"],basis=["continuous_comparable_original_fy_cache_chain","native_USD","no_retained_vintage_conflict"],method=method,operand_roles=roles)
            except Hold as e:r.update(status=str(e))
            r["input_ids"]=list(dict.fromkeys(aids+ids));rr.append(r)
    return rr,ev

def verify(cik,rows,ev,raw):
    facts={m:{core.key(f) for f in fs} for m,fs in raw["fields"].items()}
    for eid,item in ev.items():
        core.need(core.sha(item)==eid,"witness content hash")
        for i in item["payload"]["inputs"]:core.need(i["cik"]==cik and core.ikey(i) in facts[i["metric"]],"exact cached tuple")
    def exact(eid):
        p=ev[eid]["payload"];i=p["inputs"][0]
        core.need(len(p["inputs"])==1 and p["value"]==i["value"] and p["metric"]==i["metric"],"direct witness economics")
        return i
    def fact(i):return dict(zip(core.FIELDS,core.ikey(i)))
    n_available=0
    for r in rows:
        core.need(not r["canonical_admitted"] and not r["canonical_eligible"] and all(e in ev for e in r["input_ids"]),"candidate invariant")
        if r["status"]!="available":
            core.need(r["value"] is None and not r["operand_roles"],"held invariant");continue
        n=r["horizon_years"];roles=r["operand_roles"]
        core.need(all(len(ids)==n+1 and all(i in r["input_ids"] for i in ids) for ids in roles.values()),"chain witness links")
        chain=[exact(e) for e in roles["revenue_chain"]]
        core.need(all(i["metric"]=="revenue" for i in chain),"revenue anchor role")
        def chain_ok(rr):
            ff=[fact(i) for i in rr]
            return all(annual(f) and ttm.same_concept(ff[0],f) for f in ff) and all(adjacent(a,b) for a,b in zip(ff,ff[1:]))
        core.need(chain_ok(chain),"annual revenue chain replay")
        def aligned(ids,metric):
            ii=[exact(e) for e in ids]
            core.need(all(i["metric"]==metric and ttm.same_filing(fact(i),fact(a)) and same_period(fact(i),fact(a)) for i,a in zip(ii,chain)) and chain_ok(ii),"metric source aligned chain")
            for i in ii:no_conflict(raw["fields"][metric],fact(i),lambda _:None,"replay")
            return [i["value"] for i in ii]
        for i in chain:no_conflict(raw["fields"]["revenue"],fact(i),lambda _:None,"replay_revenue")
        if r["metric"]=="free_cash_flow":
            cfo=aligned(roles["cfo_chain"],"operating_cash_flow");capex=aligned(roles["capex_chain"],"capital_expenditure")
            core.need(all(v>=0 for v in capex) and all(exact(x)["tag"]=="PaymentsToAcquirePropertyPlantAndEquipment" for x in roles["capex_chain"]),"FCF capex definition")
            values=[a-b for a,b in zip(cfo,capex)]
        else:values=aligned(roles["metric_chain"],r["metric"])
        core.need(cagr(values,n)==r["value"] and chain[0]["end_date"]==r["period_end"]==r["end_date"] and chain[-1]["end_date"]==r["base_period_end"] and chain[0]["start_date"]==r["start_date"] and chain[-1]["start_date"]==r["base_period_start"],"CAGR exact formula/period replay")
        n_available+=1
    return len(ev),n_available

def build(statements,cache,previous,out):
    for name,sha in HELPERS.items():
        mod=importlib.import_module(name[:-3]);core.need(core.pin(Path(mod.__file__))["git_blob"]==sha,"helper drift:"+name)
    pp=core.pin(previous/(cursor.PREFIX+"receipt.json"));core.need(pp["sha256"]==RECEIPT_SHA and pp["git_blob"]==RECEIPT_BLOB,"prior receipt drift")
    rec=json.loads((previous/(cursor.PREFIX+"receipt.json")).read_bytes());core.need(tuple(x["cik"] for x in rec["review_prioritization"]["candidate_order"][48:80])==SCOPE,"rank scope drift")
    units,desc,source_pins,prior_pins,_=cursor.read_scope(statements);core.need(rec["source_receipt_pins"]==source_pins and rec["prior_metric_receipt_pins"]==prior_pins,"source receipt lineage")
    ui={x["cik"]:x for x in units};roster={x["cik"]:x for x in rec["issuer_review_roster"]};panels={x["path"]:x for x in rec["cohorts"]}
    core.need(not out.exists(),"immutable output exists");out.mkdir()
    status=collections.Counter();by=collections.Counter();aliases=collections.Counter();outputs=[];recomputed=refs=0;issuers_with=set()
    for i in range(0,len(SCOPE),4):
        results=[];alias=[];evidence={};sources={}
        for cik in SCOPE[i:i+4]:
            unit=ui[cik];u,raw,src=cursor.prior.authenticated_unit(statements,cache,unit,desc[unit["cohort"]]);core.need(src==roster[cik]["source"],"exact prior source record")
            d=panels[roster[cik]["panel"]];p=previous/d["path"];pin=core.pin(p);core.need(pin=={k:d[k] for k in ("bytes","sha256","git_blob")},"prior panel drift")
            orig=json.loads(p.read_bytes());core.need(orig["source_units"][cik]==src,"prior panel source")
            core.need(all(not x["calculation"].startswith("cagr") for x in orig["rows"] if x["cik"]==cik),"metric slot overlap")
            rr,ev=issuer(cik,u,raw);cnt,n=verify(cik,rr,ev,raw);refs+=cnt;recomputed+=n
            ar=alias_rows(cik,orig,d["path"],pin);aliases.update(x["status"] for x in ar)
            core.need(len(rr)==20 and len({(r["calculation"],r["metric"]) for r in rr})==20 and len(ar)==10,"per issuer denominator")
            for r in rr:
                status[r["status"]]+=1;by[r["calculation"]+":"+r["metric"]+":"+r["status"]]+=1
                if r["status"]=="available":issuers_with.add(cik)
            results+=rr;alias+=ar;evidence.update(ev);sources[cik]={**src,"prior_panel":d["path"],"prior_panel_pin":pin,"name":raw["entity_name"]}
        name=PREFIX+f"{i//4+1:02d}.json";coverage=dict(slots=len(results),status_counts=dict(collections.Counter(r["status"] for r in results)),one_year_aliases=len(alias),alias_status_counts=dict(collections.Counter(a["status"] for a in alias)),canonical_admitted=0)
        outputs.append({**core.write(out/name,dict(schema_version=1,status="candidate_for_independent_review_not_production",as_of=ASOF,source_revision=cursor.SOURCE,catalog=CATALOG,rows=results,one_year_aliases=alias,evidence=evidence,source_units=sources,coverage=coverage)),"ciks":list(sources),"coverage":coverage})
    core.need(sum(status.values())==640 and sum(aliases.values())==320 and recomputed==status["available"],"global denominator/replay")
    return core.write(out/(PREFIX+"receipt.json"),dict(schema_version=1,catalog=CATALOG,as_of=ASOF,preparation_date="2026-12-29",parent=PARENT,source_main=MAIN,registry=REGISTRY,source_revision=cursor.SOURCE,companyfacts_tree=cursor.COMPANYFACTS_TREE,filed_statements_tree=cursor.FILED_STATEMENTS_TREE,lease_comments=LEASE,prior_receipt_pin=pp,helper_git_pins=HELPERS,helper_blob_reproduction="If inherited helper absent from checkout, fetch exact public Git blob by SHA, decode base64 and verify blob SHA; never substitute latest",source_receipt_pins=source_pins,scope_ciks=list(SCOPE),scope_ranks=[49,80],candidate_issuer_denominator=32,approved_us_denominator=None,metric_slot_denominator=640,one_year_alias_denominator=320,one_year_alias_status_counts=dict(aliases),status_counts=dict(status),metric_status_counts=dict(by),issuers_with_any_candidate=len(issuers_with),exact_raw_evidence_items=refs,recomputed_available_rows=recomputed,original_filing_authentications=0,structural_rejects=0,canonical_admitted=0,estimate_rows=0,valuation_rows=0,remaining_ranked_nonoverlap_ciks=127,cohorts=outputs))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("statements","cache","previous","output"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();print(build(a.statements,a.cache,a.previous,a.output))
