#!/usr/bin/env python3
"""#227 retained-US TTM YoY and aligned TTM margins. No network/admission.
Current amount must match exact #570 candidate and raw tuple; prior amount is
a separately witnessed original fiscal bridge, not annual or 4Q substitution.
"""
import argparse, collections, importlib, json
from pathlib import Path
import prepare_us_fundamental_russell_review_cursor_355_563 as cursor
import prepare_us_fundamental_ttm_bridge_290_309 as ttm
core=cursor.yoy
ASOF="2026-12-28"
VERSION="cs227-us-ttm-yoy-aligned-margin-scope47-1.0.0"
PARENT="1b86a9c760a74d962b6cba6c0447b324f252adb1"
MAIN="fac5ffac5025a21bdac083eea3f9167921eb4c89"
REGISTRY="159ebd895dca16ed45eabd1815871ded9d853137"
RECEIPT_SHA="6af71fc23b5c227be72734b8c89fd1209c44dd706810d3bd1c5cccf9ac437de8"
RECEIPT_BLOB="d0991c00d55379e80dc320c3de2fdb233d50f94d"
LEASE=[8181269294,8181269600,8181269932]
PREFIX="2026-12-29-us-ttm-yoy-margins-scope47-"
SCOPE=tuple("0001625641,0001638826,0001643615,0001647639,0001708055,0001770787,0001811935,0001122904,0001611052,0000708821,0001035092,0001806837,0001124524,0001280263,0001459839,0001577526,0001588978,0001783183,0001831915,0002030781,0001549346,0000708781,0000074046,0001580560,0001834488,0000921557,0001018979,0001624322,0001828105,0000720858,0000913277,0001367644".split(","))
METRICS=ttm.METRICS+("ebitda",)
MARGINS=("gross_profit","operating_income","net_income","free_cash_flow")
HELPERS={**cursor.HELPERS,"prepare_us_fundamental_russell_review_cursor_355_563.py":"095a097db4645426021d5584fae2dbbe73fa2495"}
CATALOG={"version":VERSION,
"ttm_yoy":"current comparable additive TTM actual / adjacent previous-year TTM actual - 1. Both are FY + same-filing current YTD - same-filing comparative prior YTD with earlier original same-value YTD witness. Current must match #570 exact actual and source roles. Prior is separately derived from preceding original FY and original interim filing; no annual-only proxy.",
"ttm_margin":"same-period same-vintage native USD aligned TTM gross profit, operating income, consolidated NetIncomeLoss or free cash flow / positive TTM revenues. Negative numerator valid.",
"period":"original 10-K FY and 10-Q Q1/Q2/Q3 anchors only; full FY and TTM 350–380 days, same fiscal concepts, contiguous FY and adjacent TTM windows, comparable lengths (<=7 days), prior original YTD linked to current comparative; all additive operands aligned by exact fiscal dates and filing with revenue bridge. Conflict across any valid same-concept same-context retained source vintage held.",
"sign":"prior positive, current nonnegative for growth; explicit zero/negative/sign-change holds. Margin requires positive revenue; negative numerator allowed.",
"fcf":"same aligned operating cash flow minus positive-disclosed/nonnegative PP&E purchases; no alternate capex proxy or sign flip. EPS nonadditive and split/share basis not established; EBITDA definition not independently source-established; both held.",
"limits":"Cache arithmetic only, not original-filing authentication, independent QA, canonical or production admission. No price, consensus, estimates, source acquisition, or duplicate TTM actual rows."}

class Hold(Exception): pass
def check(ok,why):
    if not ok:raise Hold(why)
def period(f):return f["start"],f["end"]
def same_period(a,b):return period(a)==period(b)
def aligned(a,b):return same_period(a,b) and ttm.same_filing(a,b)
def original(f):
    return ttm.valid_fact(f,ASOF) and ((f["form"]=="10-K" and f["fp"]=="FY") or (f["form"]=="10-Q" and f["fp"] in ("Q1","Q2","Q3"))) and 0<=(core.day(f["filed"])-core.day(f["end"])).days<=180
def annual(f):return original(f) and f["form"]=="10-K" and 350<=core.duration(f)<=380
def quarter(f):return original(f) and f["form"]=="10-Q" and 66<=core.duration(f)<=111
def consecutive_fy(cur,prev):
    return annual(cur) and annual(prev) and ttm.same_concept(cur,prev) and prev["fy"]+1==cur["fy"] and core.day(prev["end"])+ttm.DAY==core.day(cur["start"]) and abs(core.duration(cur)-core.duration(prev))<=7 and prev["filed"]<cur["filed"]
def unique(fs,observe,why):
    ff=list(fs)
    for f in ff:observe(f)
    check(bool(ff),why+"_missing")
    check(len({(f["start"],f["end"],f["val"],f["accn"],f["filed"],f["form"],f["fy"],f["fp"],f["tag"],f["unit"]) for f in ff})==1,why+"_ambiguous")
    return min(ff,key=lambda f:str(f.get("frame") or ""))
def no_conflict(fs,ref,observe,why):
    conflicts=[f for f in fs if ttm.valid_fact(f,ASOF) and ttm.same_concept(f,ref) and same_period(f,ref) and f["val"]!=ref["val"]]
    for f in conflicts:observe(f)
    check(not conflicts,why+"_retained_vintage_conflict")
def supported(m,f):
    return (m!="net_income" or f["tag"]=="NetIncomeLoss") and (m!="capital_expenditure" or f["tag"]=="PaymentsToAcquirePropertyPlantAndEquipment")
def growth(c,p):
    check(core.finite(c) and core.finite(p),"nonfinite_growth_input")
    if p==0:raise Hold("zero_growth_base")
    if p<0:raise Hold("sign_change_growth_basis" if c>=0 else "negative_growth_basis")
    if c<0:raise Hold("sign_change_growth_basis")
    v=c/p-1;check(core.finite(v),"nonfinite_growth");return v
def margin(n,d):
    check(core.finite(n) and core.finite(d) and d>0,"nonpositive_or_nonfinite_revenue_denominator")
    v=n/d;check(core.finite(v),"nonfinite_margin");return v
def strict_bridge(m,af,fs,anchor,observe):
    observe(af)
    check(annual(af) and supported(m,af),"annual_original_or_metric_concept_hold")
    result,why=ttm.bridge(m,af,fs,anchor)
    if result:
        for f in result["operands"]:observe(f)
    check(why is None,why or "bridge_unavailable")
    ops=result["operands"]
    check(len(ops)==4 and all(original(ops[i]) for i in (0,1,3)) and ttm.same_filing(ops[1],ops[2]) and all(ttm.valid_fact(f,ASOF) and supported(m,f) and ttm.same_concept(ops[0],f) for f in ops),"nonoriginal_or_changed_concept_bridge")
    for f in ops:no_conflict(fs,f,observe,"bridge")
    check(350<=(core.day(result["end_date"])-core.day(result["start_date"])).days+1<=380,"bridge_duration")
    if m=="capital_expenditure":check(all(f["val"]>=0 for f in ops) and result["value"]>=0,"capex_sign_or_scope")
    return result
def same_bridge_structure(x,y):
    return (x["start_date"],x["end_date"])==(y["start_date"],y["end_date"]) and all(aligned(a,b) for a,b in zip(x["operands"],y["operands"],strict=True))
def same_measure(a,b):
    return aligned(a,b) and ttm.same_concept(a,b) and a["val"]==b["val"]
def adjacent_ttm(cur,prev):
    c0,c1,p0,p1=map(core.day,(cur["start_date"],cur["end_date"],prev["start_date"],prev["end_date"]))
    cl=(c1-c0).days+1;pl=(p1-p0).days+1
    return p1+ttm.DAY==c0 and 350<=cl<=380 and 350<=pl<=380 and abs(cl-pl)<=7 and 357<=(c1-p1).days<=373 and 357<=(c0-p0).days<=373
def row(cik,u,m,calc):
    return dict(cik=cik,period_type="ttm",period_end=u["periods"]["quarterly"]["view"]["period_end"],metric=m,calculation=calc,currency="USD",as_of=ASOF,formula_version=VERSION,value=None,status=None,unit=None,start_date=None,end_date=None,base_period_start=None,base_period_end=None,current_actual_value=None,prior_actual_value=None,revenue_denominator_value=None,basis=None,method=None,input_ids=[],operand_roles={},source_current_actual_refs={},canonical_admitted=False,canonical_eligible=False,original_filing_authentication="pending",review_status="not_independently_reviewed")

def issuer(cik,u,raw,orig):
    ev={};rows=[];af=u["periods"]["annual"];qf=u["periods"]["quarterly"];fields=raw["fields"]
    old={r["metric"]:r for r in orig["rows"] if r["cik"]==cik and r["period_type"]=="ttm" and r["calculation"]=="actual"}
    core.need(set(old)==set(ttm.METRICS),"existing actual TTM denominator")
    def evidence(m,f):return ttm.source_evidence(ev,cik,m,f)
    def observed(m,ids):
        def add(f):
            eid=evidence(m,f)
            if eid not in ids:ids.append(eid)
            return eid
        return add
    def direct(view,m,obs):
        f,reason=ttm.direct(view,m,fields.get(m,[]),cik)
        check(reason is None,reason or "direct_source_unavailable")
        obs(f);return f
    def exact_ref(m,bs,extra_ids=()):
        rr=old[m];check(rr["status"]=="available","current_ttm_actual_held:"+str(rr["status"]))
        check(rr["value"]==bs["value"] and rr["start_date"]==bs["start_date"] and rr["end_date"]==bs["end_date"] and rr["unit"]=="USD","current_ttm_actual_mismatch")
        # Current source operand roles are exact content-addressed original #570 tuples.
        ids=list(extra_ids) if extra_ids else [evidence(m,f) for f in bs["operands"]]
        core.need(all(i in rr["input_ids"] and i in orig["evidence"] and orig["evidence"][i]==ev[i] for i in ids),"current #570 operand witness mismatch")
        return {"row_sha256":core.sha(rr),"input_ids":rr["input_ids"],"current_value":rr["value"],"current_period":[rr["start_date"],rr["end_date"]]}
    def role(m,bs):return [evidence(m,f) for f in bs["operands"]]
    def anchor_data(prior_anchor=False):
        # Anchor evidence is accumulated even for held rows.
        ids=[];obs=observed("revenue",ids)
        try:
            a=direct(af,"revenue",obs);q=direct(qf,"revenue",obs)
            check(annual(a) and quarter(q) and ttm.same_concept(a,q),"current_revenue_original_anchors")
            an,why=ttm.anchors(a,q);check(why is None,why or "current_revenue_anchor_hold")
            no_conflict(fields["revenue"],q,obs,"current_revenue_quarter")
            cur=strict_bridge("revenue",a,fields["revenue"],an,obs)
            exact_ref("revenue",cur)
            if not prior_anchor:return (a,q,an,cur),ids,None
            pa=unique((f for f in fields["revenue"] if consecutive_fy(a,f)),obs,"prior_fy_revenue_original")
            # Prior interim discrete quarter must be in the exact original prior
            # YTD filing linked by the current bridge, not an arbitrary newer filing.
            py=cur["operands"][3]
            pq=unique((f for f in fields["revenue"] if quarter(f) and ttm.same_concept(q,f) and ttm.same_filing(py,f) and f["end"]==py["end"] and abs(core.duration(q)-core.duration(f))<=7),obs,"prior_quarter_revenue_original")
            no_conflict(fields["revenue"],pq,obs,"prior_revenue_quarter")
            pan,why=ttm.anchors(pa,pq);check(why is None,why or "prior_revenue_anchor_hold")
            prev=strict_bridge("revenue",pa,fields["revenue"],pan,obs)
            check(same_measure(cur["operands"][3],prev["operands"][1]) and adjacent_ttm(cur,prev),"unlinked_or_nonadjacent_revenue_ttm")
            return (pa,pq,pan,prev),ids,None
        except Hold as e:return None,ids,str(e)
    curA,curAnchorIds,curAnchorHold=anchor_data()
    preA,preAnchorIds,preAnchorHold=anchor_data(True)
    current={};previous={};cref={};cid={};pid={};chold={};phold={}
    for m in ttm.ADDITIVE:
        ids=list(curAnchorIds);obs=observed(m,ids);cid[m]=ids
        try:
            check(curAnchorHold is None,curAnchorHold or "current_revenue_anchor_hold")
            check(old[m]["status"]=="available","current_ttm_actual_held:"+str(old[m]["status"]))
            a,q,an,rev=curA
            if m=="revenue":bs=rev
            else:
                f=direct(af,m,obs);check(aligned(f,a),"current_fy_metric_revenue_filing_period")
                bs=strict_bridge(m,f,fields.get(m,[]),an,obs);check(same_bridge_structure(bs,rev),"current_ttm_metric_revenue_alignment")
            cref[m]=exact_ref(m,bs);current[m]=bs
        except Hold as e:chold[m]=str(e)
        ids=list(preAnchorIds);obs=observed(m,ids);pid[m]=ids
        try:
            check(m in current,chold.get(m,"current_bridge_held"))
            check(preAnchorHold is None,preAnchorHold or "prior_revenue_anchor_hold")
            pa,pq,pan,pr=preA
            if m=="revenue":bs=pr
            else:
                ca=current[m]["operands"][0]
                pf=unique((f for f in fields.get(m,[]) if annual(f) and ttm.same_concept(ca,f) and aligned(f,pa) and consecutive_fy(ca,f)),obs,"prior_fy_metric_original")
                bs=strict_bridge(m,pf,fields.get(m,[]),pan,obs);check(same_bridge_structure(bs,pr),"prior_ttm_metric_revenue_alignment")
            check(same_measure(current[m]["operands"][3],bs["operands"][1]) and adjacent_ttm(current[m],bs),"unlinked_or_nonadjacent_metric_ttm")
            previous[m]=bs
        except Hold as e:phold[m]=str(e)
    def fcf_pair(side,holds,ids):
        ids["free_cash_flow"]=list(dict.fromkeys(ids["operating_cash_flow"]+ids["capital_expenditure"]))
        try:
            check(all(m in side for m in ("operating_cash_flow","capital_expenditure")),"fcf_component_held")
            c,p=(side[m] for m in ("operating_cash_flow","capital_expenditure"))
            check(same_bridge_structure(c,p),"fcf_component_period_or_vintage_mismatch")
            v=c["value"]-p["value"];check(core.finite(v),"nonfinite_fcf")
            z={"value":v,"start_date":c["start_date"],"end_date":c["end_date"],"components":{"operating_cash_flow":c,"capital_expenditure":p}}
            if side is current:
                check(old["free_cash_flow"]["status"]=="available","current_ttm_actual_held:"+str(old["free_cash_flow"]["status"]))
                cref["free_cash_flow"]=exact_ref("free_cash_flow",z,[i for m,x in z["components"].items() for i in role(m,x)])
            side["free_cash_flow"]=z
        except Hold as e:holds["free_cash_flow"]=str(e)
    fcf_pair(current,chold,cid);fcf_pair(previous,phold,pid)
    def operand_roles(m,side,prefix):
        b=side[m]
        if m=="free_cash_flow":return {prefix+"_"+k:role(k,x) for k,x in b["components"].items()}
        return {prefix+"_"+m:role(m,b)}
    def anchor_roles(anchor,prefix):
        a,q,_,_=anchor
        return {prefix+"_revenue_fiscal_anchors":[evidence("revenue",a),evidence("revenue",q)]}
    def ordered_ids(roles,ids):return list(dict.fromkeys(ids+[i for z in roles.values() for i in z]))
    def refs(*ms):return {m:cref[m] for m in dict.fromkeys(ms) if m in cref}
    def available(r,roles,ids,n,d,v,calc,ms):
        r.update(value=v,unit="ratio",status="available",start_date=n["start_date"],end_date=n["end_date"],current_actual_value=n["value"],prior_actual_value=d["value"] if calc=="yoy" else None,revenue_denominator_value=d["value"] if calc=="margin" else None,base_period_start=d["start_date"] if calc=="yoy" else None,base_period_end=d["end_date"] if calc=="yoy" else None,basis=["original_native_USD_cache_bridge","exact_current_TTM_candidate","matched_fiscal_filing_period","no_retained_vintage_conflict"],method="double_reported_TTM_bridge_yoy" if calc=="yoy" else "aligned_reported_TTM_margin",input_ids=ordered_ids(roles,ids),operand_roles=roles,source_current_actual_refs=refs(*ms))
    for m in METRICS:
        r=row(cik,u,m,"yoy");ids=list(dict.fromkeys(cid.get(m,[])+pid.get(m,[])))
        try:
            if m=="eps_diluted":raise Hold("eps_nonadditive_split_share_basis_not_established")
            if m=="ebitda":raise Hold("ebitda_definition_not_source_established")
            check(m in current,chold.get(m,"current_bridge_held"));check(m in previous,phold.get(m,"prior_bridge_held"))
            n,d=current[m],previous[m];check(adjacent_ttm(n,d),"nonadjacent_ttm_periods")
            roles=operand_roles(m,current,"current")|operand_roles(m,previous,"prior")|operand_roles("revenue",current,"current")|operand_roles("revenue",previous,"prior")|anchor_roles(curA,"current")|anchor_roles(preA,"prior")
            available(r,roles,ids,n,d,growth(n["value"],d["value"]),"yoy",(m,"revenue") if m!="free_cash_flow" else (m,"revenue","operating_cash_flow","capital_expenditure"))
        except Hold as e:r.update(status=str(e),input_ids=ids,source_current_actual_refs=refs(m))
        rows.append(r)
    for m in MARGINS:
        r=row(cik,u,m,"margin");ids=list(dict.fromkeys(cid.get(m,[])+cid["revenue"]))
        try:
            check(m in current,chold.get(m,"current_bridge_held"));check("revenue" in current,chold.get("revenue","current_revenue_held"))
            n,d=current[m],current["revenue"];check((n["start_date"],n["end_date"])==(d["start_date"],d["end_date"]),"margin_ttm_period_mismatch")
            roles=operand_roles(m,current,"current")|operand_roles("revenue",current,"current")|anchor_roles(curA,"current")
            available(r,roles,ids,n,d,margin(n["value"],d["value"]),"margin",(m,"revenue") if m!="free_cash_flow" else (m,"revenue","operating_cash_flow","capital_expenditure"))
        except Hold as e:r.update(status=str(e),input_ids=ids,source_current_actual_refs=refs(m,"revenue"))
        rows.append(r)
    return rows,ev

def verify(cik,rows,ev,raw,orig):
    facts={m:{core.key(f) for f in fs} for m,fs in raw["fields"].items()}
    old={r["metric"]:r for r in orig["rows"] if r["cik"]==cik and r["period_type"]=="ttm" and r["calculation"]=="actual"}
    for eid,item in ev.items():
        core.need(core.sha(item)==eid,"raw witness content hash")
        for i in item["payload"]["inputs"]:core.need(i["cik"]==cik and core.ikey(i) in facts[i["metric"]],"raw tuple mismatch")
    def operand(eid,m):
        p=ev[eid]["payload"];i=p["inputs"][0]
        core.need(len(p["inputs"])==1 and p["metric"]==i["metric"]==m and p["unit"]==i["unit"]=="USD" and p["value"]==i["value"],"operand raw tuple roles")
        return dict(zip(core.FIELDS,core.ikey(i)))
    def replay_bridge(ids,m):
        core.need(len(ids)==4,"bridge operand count")
        a,c,p,o=ops=[operand(e,m) for e in ids]
        core.need(annual(a) and original(c) and original(o) and ttm.same_filing(c,p) and all(ttm.valid_fact(f,ASOF) and supported(m,f) and ttm.same_concept(a,f) for f in ops),"bridge replay original concept")
        core.need(c["form"]==o["form"]=="10-Q" and c["fy"]==a["fy"]+1 and o["fy"]==a["fy"] and c["fp"]==o["fp"] and a["filed"]<=c["filed"] and o["filed"]<=a["filed"] and same_period(p,o) and p["val"]==o["val"],"bridge original prior YTD witness")
        A,B,C,D,E=map(core.day,(a["start"],a["end"],c["start"],c["end"],p["end"]))
        lo,hi={"Q1":(66,111),"Q2":(155,199),"Q3":(245,290)}[c["fp"]]
        core.need(C==B+ttm.DAY and p["start"]==a["start"] and A<=E<B<C<=D and lo<=core.duration(c)<=hi and lo<=core.duration(p)<=hi and abs(core.duration(c)-core.duration(p))<=7 and 357<=(D-E).days<=373 and 357<=(C-A).days<=373 and 350<=(D-E).days<=380,"bridge replay fiscal continuity")
        for f in ops:no_conflict(raw["fields"][m],f,lambda _:None,"verify_bridge")
        v=a["val"]+c["val"]-p["val"]
        core.need(core.finite(v) and (m!="capital_expenditure" or (all(f["val"]>=0 for f in ops) and v>=0)),"bridge replay finite capex")
        return {"value":v,"start_date":(E+ttm.DAY).isoformat(),"end_date":D.isoformat(),"operands":ops}
    def get(roles,m,prefix):
        if m!="free_cash_flow":return replay_bridge(roles[prefix+"_"+m],m)
        c=replay_bridge(roles[prefix+"_operating_cash_flow"],"operating_cash_flow");p=replay_bridge(roles[prefix+"_capital_expenditure"],"capital_expenditure")
        core.need(same_bridge_structure(c,p),"FCF bridge replay matched role periods")
        return {"value":c["value"]-p["value"],"start_date":c["start_date"],"end_date":c["end_date"],"components":{"operating_cash_flow":c,"capital_expenditure":p}}
    count=0
    for r in rows:
        core.need(not r["canonical_eligible"] and not r["canonical_admitted"] and all(i in ev for i in r["input_ids"]),"evidence/admission invariant")
        for m,ref in r["source_current_actual_refs"].items():
            rr=old[m];core.need(rr["status"]=="available" and core.sha(rr)==ref["row_sha256"] and rr["input_ids"]==ref["input_ids"] and rr["value"]==ref["current_value"] and [rr["start_date"],rr["end_date"]]==ref["current_period"],"exact prior panel reference")
        if r["status"]!="available":
            core.need(r["value"] is None and not r["operand_roles"] and r["unit"] is None,"held invariant");continue
        rr=r["operand_roles"];m=r["metric"]
        core.need(all(len(v)==(2 if k.endswith("_fiscal_anchors") else 4) and all(i in r["input_ids"] for i in v) for k,v in rr.items()),"numeric role evidence links")
        c=get(rr,m,"current");rev=get(rr,"revenue","current")
        def fiscal_anchor(prefix,b):
            a,q=[operand(e,"revenue") for e in rr[prefix+"_revenue_fiscal_anchors"]]
            an,why=ttm.anchors(a,q)
            core.need(why is None and annual(a) and quarter(q) and same_measure(a,b["operands"][0]) and ttm.same_filing(q,b["operands"][1]) and q["end"]==b["end_date"],"explicit revenue fiscal anchor")
            no_conflict(raw["fields"]["revenue"],q,lambda _:None,"verify_revenue_quarter")
            if prefix=="current":
                core.need(all(e in old["revenue"]["input_ids"] and ev[e]==orig["evidence"][e] for e in rr[prefix+"_revenue_fiscal_anchors"]),"exact #570 fiscal anchor")
        fiscal_anchor("current",rev)
        def align(z,a):
            for x in z.get("components",{"metric":z}).values():core.need(same_bridge_structure(x,a),"metric/revenue aligned source role")
        align(c,rev)
        def old_exact(m,x):
            o=old[m];core.need(o["status"]=="available" and x["value"]==o["value"] and x["start_date"]==o["start_date"] and x["end_date"]==o["end_date"],"current actual replay")
            for k,zz in x.get("components",{m:x}).items():
                core.need(all(e in o["input_ids"] and ev[e]==orig["evidence"][e] for e in rr["current_"+k]),"current actual raw operand role")
        old_exact(m,c);old_exact("revenue",rev)
        if r["calculation"]=="yoy":
            p=get(rr,m,"prior");prevrev=get(rr,"revenue","prior");align(p,prevrev);fiscal_anchor("prior",prevrev)
            def link(x,y):
                for k,z in x.get("components",{"m":x}).items():
                    other=y.get("components",{"m":y})[k]
                    core.need(consecutive_fy(z["operands"][0],other["operands"][0]) and same_measure(z["operands"][3],other["operands"][1]),"double bridge linkage")
            link(c,p);link(rev,prevrev)
            core.need(adjacent_ttm(c,p) and adjacent_ttm(rev,prevrev) and r["base_period_start"]==p["start_date"] and r["base_period_end"]==p["end_date"] and p["value"]==r["prior_actual_value"] and p["value"]>0 and c["value"]>=0,"comparable positive base replay")
            expected=c["value"]/p["value"]-1
        else:
            core.need(r["calculation"]=="margin" and rev["value"]>0 and r["revenue_denominator_value"]==rev["value"],"margin denominator replay")
            expected=c["value"]/rev["value"]
        core.need(core.finite(expected) and expected==r["value"] and c["value"]==r["current_actual_value"] and c["start_date"]==r["start_date"] and c["end_date"]==r["period_end"]==r["end_date"],"numeric formula/period replay")
        count+=1
    return len(ev),count

def build(statements,cache,previous,out):
    for name,sha in HELPERS.items():
        mod=importlib.import_module(name[:-3]);core.need(core.pin(Path(mod.__file__))["git_blob"]==sha,"helper drift:"+name)
    pp=core.pin(previous/(cursor.PREFIX+"receipt.json"));core.need(pp["sha256"]==RECEIPT_SHA and pp["git_blob"]==RECEIPT_BLOB,"prior receipt drift")
    rec=json.loads((previous/(cursor.PREFIX+"receipt.json")).read_bytes())
    core.need(tuple(x["cik"] for x in rec["review_prioritization"]["candidate_order"][80:112])==SCOPE,"rank scope drift")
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
            d=panels[roster[cik]["panel"]];p=previous/d["path"];pin=core.pin(p);core.need(pin=={k:d[k] for k in ("bytes","sha256","git_blob")},"prior panel drift")
            orig=json.loads(p.read_bytes());core.need(orig["source_units"][cik]==src,"prior panel source")
            core.need(all(x["calculation"]=="actual" for x in orig["rows"] if x["cik"]==cik and x["period_type"]=="ttm"),"existing TTM slot overlap")
            rr,es=issuer(cik,u,raw,orig);n,k=verify(cik,rr,es,raw,orig);refs+=n;recomputed+=k
            core.need(len(rr)==14 and len({(r["period_type"],r["calculation"],r["metric"]) for r in rr})==14,"per issuer denominator")
            for r in rr:
                status[r["status"]]+=1;by[r["calculation"]+":"+r["metric"]+":"+r["status"]]+=1
                if r["status"]=="available":issuers_with.add(cik)
                else:holds[r["status"]]+=1
            results+=rr;evidence.update(es);sources[cik]={**src,"prior_panel":d["path"],"prior_panel_pin":pin,"name":raw["entity_name"]}
        name=PREFIX+f"{i//4+1:02d}.json";coverage=dict(slots=len(results),status_counts=dict(collections.Counter(r["status"] for r in results)),canonical_admitted=0)
        outputs.append({**core.write(out/name,dict(schema_version=1,status="candidate_for_independent_review_not_production",as_of=ASOF,source_revision=cursor.SOURCE,catalog=CATALOG,rows=results,evidence=evidence,source_units=sources,coverage=coverage)),"ciks":list(sources),"coverage":coverage})
    core.need(sum(status.values())==448 and recomputed==status["available"],"global denominator/replay")
    return core.write(out/(PREFIX+"receipt.json"),dict(schema_version=1,catalog=CATALOG,as_of=ASOF,preparation_date="2026-12-29",parent=PARENT,source_main=MAIN,registry=REGISTRY,source_revision=cursor.SOURCE,companyfacts_tree=cursor.COMPANYFACTS_TREE,filed_statements_tree=cursor.FILED_STATEMENTS_TREE,lease_comments=LEASE,prior_receipt_pin=pp,helper_git_pins=HELPERS,helper_blob_reproduction="If inherited helper absent from checkout, fetch exact public Git blob by SHA, decode base64 and verify Git blob SHA, use PYTHONPATH; never substitute latest.",source_receipt_pins=source_pins,scope_ciks=list(SCOPE),scope_ranks=[81,112],candidate_issuer_denominator=32,approved_us_denominator=None,metric_slot_denominator=448,status_counts=dict(status),metric_status_counts=dict(by),held_reasons=dict(holds),issuers_with_any_candidate=len(issuers_with),exact_raw_evidence_items=refs,recomputed_available_rows=recomputed,original_filing_authentications=0,structural_rejects=0,canonical_admitted=0,estimate_rows=0,valuation_rows=0,remaining_ranked_nonoverlap_ciks=95,cohorts=outputs))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("statements","cache","previous","output"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();print(build(a.statements,a.cache,a.previous,a.output))
