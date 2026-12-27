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

MAIN = "d7e16fa8e13a0a46ea3e2a97d0b81fb2ea458910"
PARENT = "0379bde9947ec1198b5a53d51f727e6ba787ba5b"
SOURCE_TREES = {"companyfacts":e.SOURCE_TREE, "filed_statements":e.FILED_TREE}
PINS = {
    "prepare_us_fundamental_statement_handoff.py":"523b39b17417b6c59855cd4f336c16f1841f0ffb",
    "prepare_us_fundamental_statement_cohort_extension.py":"c79842984b2e1390e15ab067291dbd626a2535b0",
    "prepare_us_fundamental_statement_cohort_extension_20_29.py":"e4d9499c0706d06c91ebfb26d2ea20f06560a711",
    "reconcile_us_fundamental_equity_scope.py":"73fe5e71a6bd423ef537c0ccb6cfd6133b7194b7",
}
PRIOR = {
    "2026-12-27-us-current-statement-admission-20-29-receipt.json":"7248963d633907dde33aa2b4862881832ba0625b9fd2e329b5bb8c1229daf7a8",
    "2026-12-27-us-current-statement-admission-12-19-receipt.json":"8dfec2337801987f871662b6980bb9590918d5dd12f3ad09e1abac175dc5a27d",
    "2026-12-27-us-current-statement-admission-receipt.json":"3e80b7deef05d76ee4fe7a2dbf8493b7e22bd666cbe64d80e28fd847d265f210",
    "2026-12-27-us-current-statement-admission-05-11-receipt.json":"05decea5144bff81bcd1efc34e0fd1158b56547df9c6340e2a281a4994c07398",
}
SCOPE = tuple("0000003570 0000004127 0000009389 0000011544 0000016058 0000017843 0000031791 0000051434 0000052988 0000059527 0000060086 0000072331 0000093556 0000728535 0000790051 0000879101 0000914475 0000929008 0001037038 0001069157 0001091667 0001261333 0001267238 0001274494 0001324948 0001402436 0001478242 0001561550 0001584509 0001601046 0001633978 0001637459 0001650164 0001658566 0001664703 0001666700 0001668397 0001682852 0001687229 0001690820 0001692819 0001701605 0001713445 0001751008 0001792580 0001792789 0001811074 0001835632 0001841666 0001996810 0002023554 0002058873".split())
FOREIGN_STAGED = frozenset("0000217410 0000313216 0000313807 0000353278 0000715153 0000717826 0000718940 0000756894 0000835403 0000889132 0000901832 0000924613 0001000184 0001033767 0001046179 0001089113 0001121404 0001140625 0001306965 0001395064 0001612042 0001639920 0001648416 0000002809 0000016868 0000311337 0000313838 0000811809 0000863064 0000879764 0000917851 0000937966 0001000275 0001009001 0001017413 0001067491 0001094517 0001114448 0001131399 0001577552 0001737806 0001973239".split())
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
    require(len(population)==115 and len(set(SCOPE))==len(SCOPE)==52 and not population.intersection(SCOPE),"disjoint_issuer_denominator")
    require(len(FOREIGN_STAGED)==42 and not set(SCOPE).intersection(FOREIGN_STAGED),"international_scope_overlap")
    return population


def review_unit(cik,issuer,cohort_name,screen_rows):
    """A compact independent review work unit, not a reviewer disposition."""
    pin = issuer["source_pins"]["companyfacts"]
    counts=Counter(); anchors=0; refs=0; accessions=set()
    for period,pv in issuer["periods"].items():
        require(period in {"annual","quarterly"},"review_view_scope")
        counts.update(d["disposition"] for d in pv["dispositions"])
        anchors+=sum(1 for v in pv["fiscal_anchor_witnesses"].values() if v.get("input") is not None)
        for t in pv["view"]["statements"].values():
            for cell in t:
                if cell["observation"] is not None:
                    inputs=cell["observation"]["inputs"];refs+=len(inputs)
                    accessions.update(x["accession"] for x in inputs)
    require(sum(counts.values())==80 and len(screen_rows)==2,"review_slot_denominator")
    require(set(issuer["periods"])=={"annual","quarterly"},"review_period_denominator")
    return {"cik":cik,"cohort":cohort_name,"raw_source_pin":pin,
            "issuer_view_sha256":w.digest(issuer),"counts":dict(counts),
            "candidate_source_refs":refs,"fiscal_anchor_refs":anchors,
            "distinct_candidate_accessions":len(accessions),
            "equity_screen_status":{x["period_type"]:x["status"] for x in screen_rows},
            "independent_review":"pending","canonical_admitted":0}


def prepare(cache,pins,prior,out):
    verify_previous(prior)
    scripts=Path(__file__).resolve().parent
    require(all(w.pin(scripts/name)["git_blob"]==sha for name,sha in PINS.items()),"helper_pin")
    require({p["path"] for p in pins["companyfacts"]}=={c+".json.gz" for c in SCOPE}
            and len(pins["companyfacts"])==52 and not pins["filed_statements"],"source_manifest_scope")
    out.mkdir(parents=True,exist_ok=True)
    totals=Counter(); reasons=Counter();counts_period=Counter();refs=0;repaired=0;accessions=set();cohorts=[];screens=[];cursor=[]
    for i in range(13):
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
            cursor.append(review_unit(cik,issuer,f"2026-12-27-us-current-statement-admission-{30+i:02}.json",[x for x in screens if x["cik"]==cik]))
        p=out/f"2026-12-27-us-current-statement-admission-{30+i:02}.json"
        cohorts.append({**write_new(p,cohort),"ciks":list(members),"counts":cohort["disposition_counts"]})
    require(sum(totals.values())==4160 and len(screens)==104,"total_denominator")
    screen_counts=Counter(x["status"] for x in screens)
    require(len(cursor)==52 and len({x["cik"] for x in cursor})==52 and sum(x["candidate_source_refs"] for x in cursor)==refs
            and sum(sum(x["counts"].values()) for x in cursor)==4160,"review_cursor_conservation")
    r={"schema_version":1,"status":"private_nonproduction_source_witnessed_candidates_not_canonical",
       "source_main":MAIN,"parent_commit":PARENT,"as_of":e.AS_OF,"source_trees":SOURCE_TREES,
       "lease_comments":[8131962655,8131962928],"previous_receipt_pins":PRIOR,
       "helper_git_pins":PINS,"expected_source_tree_pins":pins,"cohorts":cohorts,
       "counts":dict(totals),"period_counts":[{"period":p,"status":s,"rows":n} for (p,s),n in sorted(counts_period.items())],
       "hold_reasons":dict(reasons),"raw_input_exact_references":refs,"distinct_issuer_accessions":len(accessions),
       "proxy_to_10k_repaired_rows":repaired,"structural_rejects":0,"canonical_admitted":0,
       "review_cursor":{"purpose":"bounded per-issuer independent source-readback planning, not approval",
                        "source_bytes":sum(x["raw_source_pin"]["bytes"] for x in cursor),
                        "issuer_count":len(cursor),"fiscal_anchor_refs":sum(x["fiscal_anchor_refs"] for x in cursor),
                        "units":cursor},
       "international_exclusion":{"retained_staged_ciks":42,"intersection":sorted(set(SCOPE)&FOREIGN_STAGED)},
       "equity_screen_status_counts":dict(screen_counts),"equity_scope_screen":sorted(screens,key=lambda r:(r["cik"],r["period_type"])),
       "denominator":{"new_issuers":52,"new_slots":4160,"new_views":104,"prior_statement_issuers":115,
                      "cumulative_statement_issuers":167,"cumulative_statement_slots":13360,
                      "prior_metric_issuers":460,"remaining_prior_metric_issuers_not_statement_screened":293,
                      "locally_retained_prior_metric_CIK_remaining_outside_current_scope":12,
                      "local_remaining_foreign_domicile_proxy_excluded":9,"local_remaining_non_domestic_or_missing_forms":3,
                      "prior_metric_CIK_without_local_copy":281,
                      "approved_us_eligible_denominator":None,"approved_global_denominator":None},
       "limitations":["Domestic 10-K/Q-tagged USD proxy cache only; domicile, rights and original filings not independently authenticated.",
                      "Source candidate status does not imply canonical eligibility or admission. Full held ledger remains null.",
                      "Equity screen is nonadditive; no parent/common/consolidated substitution, residual-imputed components or dependent ratios promoted.",
                      "No estimate, price, holdings or production write. Statement slots nonadditive to #227 metrics."]}
    write_new(out/"2026-12-27-us-current-statement-admission-30-42-receipt.json",r)
    return r


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("cache","pins","prior","output"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();r=prepare(a.cache,json.loads(a.pins.read_bytes()),a.prior,a.output)
    print(json.dumps({k:r[k] for k in ("counts","equity_screen_status_counts","raw_input_exact_references","proxy_to_10k_repaired_rows","distinct_issuer_accessions")},sort_keys=True))

if __name__=="__main__":main()
