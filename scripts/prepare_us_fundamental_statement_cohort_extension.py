#!/usr/bin/env python3
"""Bounded exact retained US statement extension; source candidates, no admission."""
import argparse
from collections import Counter
from decimal import Decimal
import gzip
import json
from pathlib import Path

import prepare_us_fundamental_statement_handoff as w
import reconcile_us_fundamental_equity_scope as e

MAIN = "fa9bce579bc5e15fd5240086b0a9e7be8f27effa"
PARENT = "f4ec0b201c110d5d415adac83ae1d6ece5af22e3"
SOURCE_TREES = {"companyfacts":e.SOURCE_TREE, "filed_statements":e.FILED_TREE}
PINS = {
    "prepare_us_fundamental_statement_handoff.py":"523b39b17417b6c59855cd4f336c16f1841f0ffb",
    "reconcile_us_fundamental_equity_scope.py":"73fe5e71a6bd423ef537c0ccb6cfd6133b7194b7",
}
PRIOR = {
    "2026-12-27-us-current-statement-admission-receipt.json":"3e80b7deef05d76ee4fe7a2dbf8493b7e22bd666cbe64d80e28fd847d265f210",
    "2026-12-27-us-current-statement-admission-05-11-receipt.json":"05decea5144bff81bcd1efc34e0fd1158b56547df9c6340e2a281a4994c07398",
}
SCOPE = tuple("0001403161 0001652044 0001730168 0001551152 0001413329 0001744489 0001543151 0001535527 0001596532 0001571996 0001467858 0001510295 0001868275 0001585689 0001751788 0001539838 0001645590 0001559720 0001781335 0001783180 0001506307 0001674101 0001534701 0001739940 0001555280 0001932393 0001410636 0001699150 0001660134 0001403568 0001442145 0001524472".split())
require = e.require


def verify_previous(prior):
    population = set()
    for name,sha in PRIOR.items():
        p = prior/name
        require(w.pin(p)["sha256"] == sha,"prior_receipt_pin")
        r = json.loads(p.read_bytes())
        for c in r["cohorts"]:
            require(not population.intersection(c["ciks"]),"prior_issuer_overlap")
            population.update(c["ciks"])
    require(len(population)==43 and len(set(SCOPE))==len(SCOPE)==32 and not population.intersection(SCOPE),"disjoint_issuer_denominator")
    return population


def equity_screen(raw,cik,period,view):
    """Do not mutate candidate views; exact closure is separate source evidence."""
    obs = {r["metric"]:r["observation"] for r in view["statements"]["balance_sheet"]}
    out = {"cik":cik,"period_type":period,"period_end":view["period_end"],
           "canonical_admitted":0,"candidate_scope":"screen_only_not_approval"}
    if any(obs[k] is None for k in e.TAGS):
        out.update(status="incomplete_assets_liabilities_equity",residual_usd=None)
        return out
    a,l,p = (e.dec(obs[k]["value"]) for k in e.TAGS)
    residual=a-l-p;threshold=max(Decimal(1000),abs(a)*Decimal("0.001"))
    out.update(residual_usd=str(residual),threshold_usd=str(threshold),
               equity_tag=obs["equity"]["inputs"][0]["tag"])
    if abs(residual)<=threshold:
        out["status"]="within_screen_not_scope_approval"
        return out
    # Only parent-scope observations use the earlier exact inclusive rule. A
    # conflicting or inclusive prior context remains a specific hold.
    try:
        result=e.reconcile(raw,cik,period,view)
    except (ValueError,KeyError,TypeError,ArithmeticError) as exc:
        out.update(status="held_scope_or_source_context",hold_reason=str(exc),
                   consolidated_equity_candidate=None,
                   dependent_ratio_holds={k:{"value":None,"status":"hold_scope_and_basis"} for k in e.RATIO_NAMES})
    else:
        out.update(status=result["candidate_status"],equity_evidence=result)
    return out


def write_new(path,obj):
    b=w.canonical(obj)+b"\n"
    if path.exists():require(path.read_bytes()==b,"immutable_output_conflict")
    else:path.write_bytes(b)
    return {"path":path.name,**w.pin(path)}


def prepare(cache,pins,prior,out):
    verify_previous(prior)
    scripts=Path(__file__).resolve().parent
    require(all(w.pin(scripts/name)["git_blob"]==sha for name,sha in PINS.items()),"helper_pin")
    require({p["path"] for p in pins["companyfacts"]}=={c+".json.gz" for c in SCOPE}
            and len(pins["companyfacts"])==32 and not pins["filed_statements"],"source_manifest_scope")
    out.mkdir(parents=True,exist_ok=True)
    totals=Counter(); reasons=Counter();counts_period=Counter();refs=0;repaired=0;accessions=set();cohorts=[];screens=[]
    for i in range(8):
        members=SCOPE[i*4:i*4+4]
        cohort=w.prepare(cache,pins,members,e.AS_OF,MAIN)
        for cik,issuer in cohort["issuers"].items():
            raw=json.loads(gzip.decompress((cache/"companyfacts"/(cik+".json.gz")).read_bytes()))
            forms={x.get("form") for a in raw["fields"].values() for x in a}
            require({"10-K","10-Q"}<=forms and not forms.intersection({"20-F","20-F/A","40-F","40-F/A","6-K","6-K/A"}),"non_domestic_form_scope")
            for period,pv in issuer["periods"].items():
                view=pv["view"]; dispositions=pv["dispositions"]
                require(len(dispositions)==40,"slot_denominator")
                rows={r["metric"]:r["observation"] for t in view["statements"].values() for r in t}
                for d in dispositions:
                    state=d["disposition"];o=rows[d["metric"]]
                    totals[state]+=1;counts_period[(period,state)]+=1
                    require((o is not None)==(state=="candidate"),"candidate_null_contradiction")
                    if o is None:reasons[d["reason"]]+=1
                    else:
                        refs+=len(o["inputs"])
                        accessions.update((cik,x["accession"]) for x in o["inputs"])
                        repaired+=d["preparation_method"]=="exact_10k_witness_corroborates_later_proxy"
                screens.append(equity_screen(raw,cik,period,view))
        p=out/f"2026-12-27-us-current-statement-admission-{12+i:02}.json"
        cohorts.append({**write_new(p,cohort),"ciks":list(members),"counts":cohort["disposition_counts"]})
    require(sum(totals.values())==2560 and len(screens)==64,"total_denominator")
    screen_counts=Counter(x["status"] for x in screens)
    r={"schema_version":1,"status":"private_nonproduction_source_witnessed_candidates_not_canonical",
       "source_main":MAIN,"parent_commit":PARENT,"as_of":e.AS_OF,"source_trees":SOURCE_TREES,
       "lease_comments":[8129656073,8129656316],"previous_receipt_pins":PRIOR,
       "helper_git_pins":PINS,"expected_source_tree_pins":pins,"cohorts":cohorts,
       "counts":dict(totals),"period_counts":[{"period":p,"status":s,"rows":n} for (p,s),n in sorted(counts_period.items())],
       "hold_reasons":dict(reasons),"raw_input_exact_references":refs,"distinct_issuer_accessions":len(accessions),
       "proxy_to_10k_repaired_rows":repaired,"structural_rejects":0,"canonical_admitted":0,
       "equity_screen_status_counts":dict(screen_counts),"equity_scope_screen":sorted(screens,key=lambda r:(r["cik"],r["period_type"])),
       "denominator":{"new_issuers":32,"new_slots":2560,"new_views":64,"prior_statement_issuers":43,
                      "cumulative_statement_issuers":75,"cumulative_statement_slots":6000,
                      "prior_metric_issuers":460,"remaining_prior_metric_issuers_not_statement_screened":385,
                      "approved_us_eligible_denominator":None,"approved_global_denominator":None},
       "limitations":["Domestic 10-K/Q-tagged USD proxy cache only; domicile, rights and original filings not independently authenticated.",
                      "Source candidate status does not imply canonical eligibility or admission. Full held ledger remains null.",
                      "Equity screen is nonadditive; no parent/common/consolidated substitution, residual-imputed components or dependent ratios promoted.",
                      "No estimate, price, holdings or production write. Statement slots nonadditive to #227 metrics."]}
    write_new(out/"2026-12-27-us-current-statement-admission-12-19-receipt.json",r)
    return r


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("cache","pins","prior","output"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();r=prepare(a.cache,json.loads(a.pins.read_bytes()),a.prior,a.output)
    print(json.dumps({k:r[k] for k in ("counts","equity_screen_status_counts","raw_input_exact_references","proxy_to_10k_repaired_rows","distinct_issuer_accessions")},sort_keys=True))

if __name__=="__main__":main()
