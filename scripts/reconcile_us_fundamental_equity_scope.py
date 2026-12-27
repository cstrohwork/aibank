#!/usr/bin/env python3
"""Reconcile #504 parent vs consolidated equity with exact retained facts.

No canonical/producer/serving writes. A reported inclusive-equity concept is
distinct from confirmed balance-sheet equation closure. Never impute NCI or
temporary equity from residuals and never promote dependent ratios here.
"""
import argparse
from collections import Counter
from decimal import Decimal
import gzip
import hashlib
import json
from pathlib import Path
import re

VERSION = "us-equity-scope-witness-v1"
AS_OF = "2026-12-27"
MAIN = "e75ccae96985532092d62ce72e8b848a493cb62b"
PARENT = "999fb8c22678b6969d55cf97d9b06be8c7e4d5ee"
RECEIPT_NAME = "2026-12-27-us-current-statement-admission-05-11-receipt.json"
RECEIPT_SHA = "05decea5144bff81bcd1efc34e0fd1158b56547df9c6340e2a281a4994c07398"
SOURCE_TREE = "a74c7bc994a90bf4a6bd850b24d6b09c1adb0890"
FILED_TREE = "6eb2ec544db2e192e912e655873e32a76c2bf281"
CIKS = frozenset("0000765880 0000912593 0001552033 0000010456 0000062996 0001915657 0001743881 0001758730 0000067347 0001824920".split())
TOTAL = "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"
PARENT_TAG = "StockholdersEquity"
TAGS = {"assets": "Assets", "liabilities": "Liabilities", "equity": PARENT_TAG}
# Only explicit reporting concepts are eligible, not inferred residuals.
NCI_TAGS = frozenset(("MinorityInterest", "NoncontrollingInterestInConsolidatedEntity"))
MEZZ_TAGS = frozenset(("TemporaryEquityCarryingAmount", "TemporaryEquity",
                       "RedeemableNoncontrollingInterestEquityCarryingAmount",
                       "RedeemableNoncontrollingInterestEquityFairValue",
                       "TemporaryEquityCarryingAmountAttributableToParent"))
RATIO_NAMES = ("price_to_book", "return_on_equity", "debt_to_equity")


def require(ok, label):
    if not ok:
        raise ValueError(label)


def pin(p):
    b = p.read_bytes()
    return {"bytes":len(b),"sha256":hashlib.sha256(b).hexdigest(),
            "git_blob":hashlib.sha1(f"blob {len(b)}\0".encode()+b).hexdigest()}


def dec(x):
    require(type(x) in (int,float,Decimal), "non_numeric")
    d=Decimal(str(x)); require(d.is_finite(),"nonfinite")
    return d


def raw_input(cik, metric, f):
    return {"cik":cik,"metric":metric,"taxonomy":f["taxonomy"],"tag":f["tag"],
            "unit":f["unit"],"start_date":f.get("start") or "","end_date":f["end"],
            "filed":f["filed"],"accession":f["accn"],"form":f["form"],
            "fiscal_year":f.get("fy"),"fiscal_period":f.get("fp"),"frame":f.get("frame") or "",
            "value":f["val"],"source_url":f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"}


def context(i):
    return tuple(i[k] for k in ("cik","taxonomy","unit","start_date","end_date","filed","accession","form","fiscal_year","fiscal_period","frame","source_url"))


def check_input(i, cik, tag, end):
    require(i["cik"]==cik and i["tag"]==tag and i["taxonomy"]=="us-gaap"
            and i["unit"]=="USD" and i["start_date"]=="" and i["end_date"]==end
            and i["form"] in ("10-K","10-K/A","10-Q","10-Q/A")
            and re.fullmatch(r"\d{10}-\d{2}-\d{6}",i["accession"])
            and i["source_url"]==f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
            and end<=i["filed"]<=AS_OF, "wrong_source_context")
    dec(i["value"])


def exact_match(a,b):
    return (a.keys()==b.keys() and all(a[k]==b[k] for k in a if k!="value")
            and dec(a["value"])==dec(b["value"]))


def exact_prior(raw,cik,metric,obs,end):
    require(obs is not None and obs["method"]=="reported" and len(obs["inputs"])==1,
            "not_direct_instant")
    i=obs["inputs"][0];check_input(i,cik,TAGS[metric],end)
    require(i["metric"]==metric and obs["unit"]=="USD" and obs["start_date"]==""
            and obs["end_date"]==end and dec(obs["value"])==dec(i["value"]),"prior_observation_mismatch")
    hits=[raw_input(cik,metric,f) for f in raw["fields"][metric]
          if f.get("tag")==TAGS[metric] and f.get("accn")==i["accession"]
          and f.get("end")==end and not f.get("start") and f.get("unit")=="USD"]
    require(any(exact_match(i,x) for x in hits),"prior_input_not_exactly_witnessed")
    # Same accession/date/concept cannot conceal a competing value or context.
    require(all(exact_match(i,x) for x in hits),"prior_source_scope_conflict")
    return i


def select_total(raw,cik,source_ctx):
    """No older/other accession fallback, mixed currency or context guessing."""
    hits=[]
    for f in raw["fields"].get("equity",[]):
        if (f.get("tag")==TOTAL and f.get("accn")==source_ctx["accession"]
                and f.get("end")==source_ctx["end_date"] and not f.get("start")
                and f.get("unit")=="USD"):
            hits.append(raw_input(cik,"equity",f))
    if not hits:
        return None,"same_accession_inclusive_equity_missing"
    one=hits[0]
    if not all(exact_match(one,x) for x in hits):
        return None,"same_accession_inclusive_equity_conflict"
    try:check_input(one,cik,TOTAL,source_ctx["end_date"])
    except ValueError:return None,"invalid_total_source_context"
    if context(one)!=context(source_ctx):
        return None,"inclusive_equity_context_mismatch"
    # Do not break a same-day exact-grain value tie by choosing accession.
    for f in raw["fields"].get("equity",[]):
        if (f.get("tag")==TOTAL and f.get("taxonomy")=="us-gaap" and not f.get("start")
                and f.get("unit")=="USD" and f.get("end")==one["end_date"] and f.get("filed")==one["filed"]
                and (f.get("accn")!=one["accession"] or dec(f["val"])!=dec(one["value"]))):
            return None,"inclusive_equity_same_day_competing_vintage"
    return one,None


def components(raw,cik,ctx,tags,metric):
    # Preserve any exact direct source observation separately; never guess
    # additivity across temporary/preferred/NCI concepts. Ambiguities stay held.
    matches=[]
    for fs in raw["fields"].values():
        for f in fs:
            if f.get("tag") in tags and f.get("end")==ctx["end_date"] and f.get("accn")==ctx["accession"] and not f.get("start") and f.get("unit")=="USD":
                i=raw_input(cik,metric,f)
                if context(i)==context(ctx) and i not in matches:matches.append(i)
    return {"status":"direct_same_context_witnesses_review_required" if matches else "not_retained_in_scoped_cache",
            "observations":matches,"admitted_value":None}


def observation(i):
    return {"value":i["value"],"unit":"USD","start_date":"","end_date":i["end_date"],
            "method":"reported","inputs":[i]}


def reconcile(raw,cik,period,view):
    end=view["period_end"]; require(view["cik"]==cik and view["period_type"]==period and view["as_of"]==AS_OF,"view_identity")
    rows={r["metric"]:r["observation"] for r in view["statements"]["balance_sheet"]}
    a,l,p=(exact_prior(raw,cik,m,rows[m],end) for m in ("assets","liabilities","equity"))
    require(context(a)==context(l)==context(p),"mixed_prior_measurement_context")
    av,lv,pv=map(lambda x:dec(x["value"]),(a,l,p))
    residual=av-lv-pv;threshold=max(Decimal(1000),abs(av)*Decimal("0.001"))
    require(abs(residual)>threshold,"not_claimed_scope_exception")
    t,reason=select_total(raw,cik,p)
    inclusive=observation(t) if t is not None else None
    total_residual=av-lv-dec(t["value"]) if t is not None else None
    # Require exact arithmetic closure for the candidate, even if the screen
    # threshold was larger. A remaining difference cannot be deemed rounding.
    status="exact_same_accession_consolidated_equity_candidate" if total_residual==0 else "held_unreconciled_equity_scope"
    if t is not None and total_residual!=0:reason="unresolved_assets_liabilities_inclusive_equity_residual"
    candidate=inclusive if status.startswith("exact_") else None
    return {"cik":cik,"period_type":period,"period_end":end,"source_accession":p["accession"],
            "filing_date":p["filed"],"currency":"USD","assets":rows["assets"],"liabilities":rows["liabilities"],
            "reported_parent_equity":rows["equity"],"reported_parent_equity_scope":"parent_stockholders_equity_not_consolidated_or_common_equity",
            "reported_inclusive_equity_observation":inclusive,
            "reported_inclusive_scope":"stockholders_equity_including_noncontrolling_interest" if inclusive else None,
            "consolidated_equity_candidate":candidate,"candidate_status":status,"hold_reason":reason,
            "prior_parent_equation_residual_usd":str(residual),"screen_threshold_usd":str(threshold),
            "inclusive_equation_residual_usd":str(total_residual) if total_residual is not None else None,
            "nci_witnesses":components(raw,cik,p,NCI_TAGS,"noncontrolling_interest"),
            "temporary_equity_witnesses":components(raw,cik,p,MEZZ_TAGS,"temporary_equity"),
            "reported_nci_value":None,"reported_temporary_equity_value":None,
            "dependent_ratio_holds":{x:{"value":None,"status":"hold_basis_and_other_inputs_pending_independent_admission"} for x in RATIO_NAMES},
            "prior_row_unchanged":True,"canonical_admitted":0}


def prepare(cohort_dir, cache):
    rp=cohort_dir/RECEIPT_NAME
    require(pin(rp)["sha256"]==RECEIPT_SHA,"prior_receipt_pin")
    receipt=json.loads(rp.read_bytes())
    expected={x["path"]:{k:x[k] for k in ("bytes","sha256","git_blob")} for x in receipt["cohorts"]}
    sources={x["path"]:x for x in receipt["expected_source_tree_pins"]["companyfacts"]}
    require(receipt["source_trees"]=={"companyfacts":SOURCE_TREE,"filed_statements":FILED_TREE},"source_tree_pin")
    population=set(); complete=0; missing=0; screened=0; out=[]; source_pins={}; row_pins={}
    for path,ep in sorted(expected.items()):
        p=cohort_dir/Path(path).name;require(pin(p)==ep,"prior_cohort_pin")
        b=json.loads(p.read_bytes())
        for cik,issuer in sorted(b["issuers"].items()):
            require(cik not in population,"duplicate_prior_cik");population.add(cik)
            raw=None
            if cik in CIKS:
                rawpath=cache/"companyfacts"/(cik+".json.gz")
                sp=pin(rawpath); ep_source=sources[rawpath.name]
                require(sp["git_blob"]==ep_source["sha"] and sp["bytes"]==ep_source["size"]
                        and sp==issuer["source_pins"]["companyfacts"],"source_blob_pin")
                raw=json.loads(gzip.decompress(rawpath.read_bytes()))
                require(raw["cik"]==cik and raw["source_url"]==f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json","raw_issuer_identity")
                source_pins[cik]=sp
            for period,pv in sorted(issuer["periods"].items()):
                view=pv["view"]; v={r["metric"]:r["observation"] for r in view["statements"]["balance_sheet"]}
                if any(v[k] is None for k in TAGS):missing+=1;continue
                complete+=1;av,lv,pv=(dec(v[k]["value"]) for k in TAGS)
                res=av-lv-pv
                if abs(res)<=max(Decimal(1000),abs(av)*Decimal("0.001")):continue
                screened+=1
                require(cik in CIKS and raw is not None,"unexpected_scope_exception")
                out.append(reconcile(raw,cik,period,view))
                row_pins[cik+":"+period]=ep
    require(len(population)==27 and complete==49 and missing==5 and screened==20
            and {(r["cik"],r["period_type"]) for r in out}=={(c,p) for c in CIKS for p in ("annual","quarterly")},"exception_denominator")
    out.sort(key=lambda r:(r["cik"],r["period_type"]))
    counts=Counter(r["candidate_status"] for r in out)
    return {"schema_version":1,"formula_version":VERSION,"status":"scope_reconciliation_candidate_not_production",
            "as_of":AS_OF,"current_source_revision":MAIN,"source_trees":{"companyfacts":SOURCE_TREE,"filed_statements":FILED_TREE},
            "parent_commit":PARENT,"prior_receipt_pin":pin(rp),"prior_cohort_pins":expected,
            "source_pins":source_pins,"candidate_view_source_cohort_pins":row_pins,
            "source_scope":{"prior_issuers":27,"prior_views":54,"complete_A_L_E_views":complete,"missing_components_views":missing,
                            "within_screen_views":complete-screened,"claimed_exceptions":screened,"issuer_denominator":10},
            "disposition_counts":dict(counts),"source_direct_inclusive_witnesses":sum(r["reported_inclusive_equity_observation"] is not None for r in out),
            "source_direct_nci_witnesses":sum(len(r["nci_witnesses"]["observations"]) for r in out),
            "source_direct_temporary_equity_witnesses":sum(len(r["temporary_equity_witnesses"]["observations"]) for r in out),
            "dependent_ratio_slots_held":len(out)*len(RATIO_NAMES),"new_economic_slots":0,"canonical_admitted":0,
            "rows":out,"limitations":["Actual cache is extracted facts, not original filing authentication. All 20 retain parent-only equity and separately labeled inclusive direct observations; no replacement of prior rows.",
             "Exact equation closure is a candidate gate, not accounting materiality or admission. No inferred NCI/temporary equity amounts, P/B/ROE/debt-to-equity or market values.",
             "20 views are a nonadditive scope exception subset; do not add to #504 statement candidate or historical metric counts."]}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cohorts",type=Path,required=True);p.add_argument("--cache",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True);a=p.parse_args()
    v=prepare(a.cohorts,a.cache);b=(json.dumps(v,sort_keys=True,indent=2,allow_nan=False)+"\n").encode()
    if a.output.exists():require(a.output.read_bytes()==b,"immutable_output_conflict")
    else:a.output.write_bytes(b)
    print(json.dumps({"scope":v["source_scope"],"dispositions":v["disposition_counts"],"direct_total":v["source_direct_inclusive_witnesses"],"NCI":v["source_direct_nci_witnesses"],"temporary":v["source_direct_temporary_equity_witnesses"],"ratio_holds":v["dependent_ratio_slots_held"]},sort_keys=True))


if __name__=="__main__":main()
