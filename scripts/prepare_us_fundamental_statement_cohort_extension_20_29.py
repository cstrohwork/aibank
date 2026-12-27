#!/usr/bin/env python3
"""Bounded exact retained US statement extension; source candidates, no admission."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path

import prepare_us_fundamental_statement_handoff as w
import reconcile_us_fundamental_equity_scope as e
from prepare_us_fundamental_statement_cohort_extension import equity_screen, write_new

MAIN = "5e430fd3f442c5e1304f6c9ca4e16a5dc7eab10b"
PARENT = "cccc3f2bbf3042bb4cd90be6c81f6bc4fae93bd4"
SOURCE_TREES = {"companyfacts":e.SOURCE_TREE, "filed_statements":e.FILED_TREE}
PINS = {
    "prepare_us_fundamental_statement_handoff.py":"523b39b17417b6c59855cd4f336c16f1841f0ffb",
    "prepare_us_fundamental_statement_cohort_extension.py":"c79842984b2e1390e15ab067291dbd626a2535b0",
    "reconcile_us_fundamental_equity_scope.py":"73fe5e71a6bd423ef537c0ccb6cfd6133b7194b7",
}
PRIOR = {
    "2026-12-27-us-current-statement-admission-12-19-receipt.json":"8dfec2337801987f871662b6980bb9590918d5dd12f3ad09e1abac175dc5a27d",
    "2026-12-27-us-current-statement-admission-receipt.json":"3e80b7deef05d76ee4fe7a2dbf8493b7e22bd666cbe64d80e28fd847d265f210",
    "2026-12-27-us-current-statement-admission-05-11-receipt.json":"05decea5144bff81bcd1efc34e0fd1158b56547df9c6340e2a281a4994c07398",
}
SCOPE = tuple("0001050446 0001447669 0001967680 0001705696 0001792044 0001665918 0001754301 0001679788 0001402057 0001178670 0001096343 0000046619 0001622536 0001601712 0001711269 0000849399 0001336920 0001136869 0000352541 0001037976 0001086222 0000832101 0000016918 0000920522 0001111711 0001659166 0001100682 0001043277 0000091576 0000939767 0001126328 0001618673 0000895126 0000860731 0000898174 0000879169 0000877212 0001796209 0001070750 0001408198".split())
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
    require(len(population)==75 and len(set(SCOPE))==len(SCOPE)==40 and not population.intersection(SCOPE),"disjoint_issuer_denominator")
    return population


def prepare(cache,pins,prior,out):
    verify_previous(prior)
    scripts=Path(__file__).resolve().parent
    require(all(w.pin(scripts/name)["git_blob"]==sha for name,sha in PINS.items()),"helper_pin")
    require({p["path"] for p in pins["companyfacts"]}=={c+".json.gz" for c in SCOPE}
            and len(pins["companyfacts"])==40 and not pins["filed_statements"],"source_manifest_scope")
    out.mkdir(parents=True,exist_ok=True)
    totals=Counter(); reasons=Counter();counts_period=Counter();refs=0;repaired=0;accessions=set();cohorts=[];screens=[]
    for i in range(10):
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
        p=out/f"2026-12-27-us-current-statement-admission-{20+i:02}.json"
        cohorts.append({**write_new(p,cohort),"ciks":list(members),"counts":cohort["disposition_counts"]})
    require(sum(totals.values())==3200 and len(screens)==80,"total_denominator")
    screen_counts=Counter(x["status"] for x in screens)
    r={"schema_version":1,"status":"private_nonproduction_source_witnessed_candidates_not_canonical",
       "source_main":MAIN,"parent_commit":PARENT,"as_of":e.AS_OF,"source_trees":SOURCE_TREES,
       "lease_comments":[8130830292,8130830548],"previous_receipt_pins":PRIOR,
       "helper_git_pins":PINS,"expected_source_tree_pins":pins,"cohorts":cohorts,
       "counts":dict(totals),"period_counts":[{"period":p,"status":s,"rows":n} for (p,s),n in sorted(counts_period.items())],
       "hold_reasons":dict(reasons),"raw_input_exact_references":refs,"distinct_issuer_accessions":len(accessions),
       "proxy_to_10k_repaired_rows":repaired,"structural_rejects":0,"canonical_admitted":0,
       "equity_screen_status_counts":dict(screen_counts),"equity_scope_screen":sorted(screens,key=lambda r:(r["cik"],r["period_type"])),
       "denominator":{"new_issuers":40,"new_slots":3200,"new_views":80,"prior_statement_issuers":75,
                      "cumulative_statement_issuers":115,"cumulative_statement_slots":9200,
                      "prior_metric_issuers":460,"remaining_prior_metric_issuers_not_statement_screened":345,
                      "approved_us_eligible_denominator":None,"approved_global_denominator":None},
       "limitations":["Domestic 10-K/Q-tagged USD proxy cache only; domicile, rights and original filings not independently authenticated.",
                      "Source candidate status does not imply canonical eligibility or admission. Full held ledger remains null.",
                      "Equity screen is nonadditive; no parent/common/consolidated substitution, residual-imputed components or dependent ratios promoted.",
                      "No estimate, price, holdings or production write. Statement slots nonadditive to #227 metrics."]}
    write_new(out/"2026-12-27-us-current-statement-admission-20-29-receipt.json",r)
    return r


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("cache","pins","prior","output"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();r=prepare(a.cache,json.loads(a.pins.read_bytes()),a.prior,a.output)
    print(json.dumps({k:r[k] for k in ("counts","equity_screen_status_counts","raw_input_exact_references","proxy_to_10k_repaired_rows","distinct_issuer_accessions")},sort_keys=True))

if __name__=="__main__":main()
