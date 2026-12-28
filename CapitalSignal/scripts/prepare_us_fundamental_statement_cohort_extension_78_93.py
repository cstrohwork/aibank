#!/usr/bin/env python3
"""Bounded committed-cache readback US statement extension; source candidates, no admission."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path

import prepare_us_fundamental_statement_handoff as w
import reconcile_us_fundamental_equity_scope as e
from prepare_us_fundamental_statement_cohort_extension import equity_screen, write_new

MAIN = "207b6ea655c704622a126c90be0d2cff185977b3"
PARENT = "79b6fc2b69cd001d95415df3a1eabe52b6dcb3cf"
SOURCE_TREES = {"companyfacts":e.SOURCE_TREE, "filed_statements":e.FILED_TREE}
PINS = {
    "prepare_us_fundamental_statement_cohort_extension_65_77.py":"827c0f033ac9ff53b531e196c7bdbff2c699ce26",
    "prepare_us_fundamental_statement_cohort_extension_53_64.py":"8ae78e848106c05573be0051fd7959ce2b5baef8",
    "prepare_us_fundamental_statement_cohort_extension_43_52.py":"0b9a53368fe25c1e9eec9c217e17dc80c37b6199",
    "prepare_us_fundamental_statement_cohort_extension_30_42.py":"f7be56ab908bea017c1e0bea412cc3b982906a26",
    "prepare_us_fundamental_statement_handoff.py":"523b39b17417b6c59855cd4f336c16f1841f0ffb",
    "prepare_us_fundamental_statement_cohort_extension.py":"c79842984b2e1390e15ab067291dbd626a2535b0",
    "prepare_us_fundamental_statement_cohort_extension_20_29.py":"e4d9499c0706d06c91ebfb26d2ea20f06560a711",
    "reconcile_us_fundamental_equity_scope.py":"73fe5e71a6bd423ef537c0ccb6cfd6133b7194b7",
}
PRIOR = {
    "2026-12-27-us-current-statement-admission-65-77-receipt.json":"0f7b199bb4932ef8a78260c69f78843a78b828ac31ae0012f06908e1c3cbca9b",
    "2026-12-27-us-current-statement-admission-53-64-receipt.json":"99958c7bd5415e9f47d6c3c7e0f1c7924e83cf504662a833b9239b2a3880b716",
    "2026-12-27-us-current-statement-admission-43-52-receipt.json":"f0c9c1639b52e8bef3dba0ba69d027ceee5c1f0999424dc4bc4497f567837ce5",
    "2026-12-27-us-current-statement-admission-30-42-receipt.json":"cdb99cb12bbe93a212b759ca6761c0b2a6196e70ab908ca64a4400b4a00a103e",
    "2026-12-27-us-current-statement-admission-20-29-receipt.json":"7248963d633907dde33aa2b4862881832ba0625b9fd2e329b5bb8c1229daf7a8",
    "2026-12-27-us-current-statement-admission-12-19-receipt.json":"8dfec2337801987f871662b6980bb9590918d5dd12f3ad09e1abac175dc5a27d",
    "2026-12-27-us-current-statement-admission-receipt.json":"3e80b7deef05d76ee4fe7a2dbf8493b7e22bd666cbe64d80e28fd847d265f210",
    "2026-12-27-us-current-statement-admission-05-11-receipt.json":"05decea5144bff81bcd1efc34e0fd1158b56547df9c6340e2a281a4994c07398",
}
SCOPE = tuple("0000829224 0000831259 0000855658 0000857005 0000858877 0000860730 0000861884 0000865752 0000866787 0000872589 0000874716 0000875045 0000875320 0000878927 0000882095 0000882184 0000882835 0000883241 0000885725 0000896878 0000898173 0000898293 0000900075 0000909832 0000916076 0000916365 0000920148 0000920760 0000922224 0000927653 0000935703 0000936340 0000936395 0000936468 0000940944 0000943452 0000943819 0000946581 0001000697 0001001250 0001002047 0001002910 0001004980 0001013871 0001014473 0001018724 0001018963 0001022079 0001022671 0001024478 0001031296 0001032208 0001034054 0001035002 0001035267 0001035983 0001037868 0001039684 0001041061 0001047862 0001048286 0001048695 0001048911 0001050915".split())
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
    require(len(population)==307 and len(set(SCOPE))==len(SCOPE)==64 and not population.intersection(SCOPE),"disjoint_issuer_denominator")
    require(len(FOREIGN_STAGED)==42 and not set(SCOPE).intersection(FOREIGN_STAGED),"international_scope_overlap")
    return population


from prepare_us_fundamental_statement_cohort_extension_30_42 import review_unit


def prepare(cache,pins,prior,out):
    verify_previous(prior)
    scripts=Path(__file__).resolve().parent
    require(all(w.pin(scripts/name)["git_blob"]==sha for name,sha in PINS.items()),"helper_pin")
    require({p["path"] for p in pins["companyfacts"]}=={c+".json.gz" for c in SCOPE}
            and len(pins["companyfacts"])==64 and not pins["filed_statements"],"source_manifest_scope")
    out.mkdir(parents=True,exist_ok=True)
    totals=Counter(); reasons=Counter();counts_period=Counter();refs=0;repaired=0;accessions=set();cohorts=[];screens=[];cursor=[]
    for i in range(16):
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
            cursor.append(review_unit(cik,issuer,f"2026-12-27-us-current-statement-admission-{78+i:02}.json",[x for x in screens if x["cik"]==cik]))
        p=out/f"2026-12-27-us-current-statement-admission-{78+i:02}.json"
        cohorts.append({**write_new(p,cohort),"ciks":list(members),"counts":cohort["disposition_counts"]})
    require(sum(totals.values())==5120 and len(screens)==128,"total_denominator")
    screen_counts=Counter(x["status"] for x in screens)
    require(len(cursor)==64 and len({x["cik"] for x in cursor})==64 and sum(x["candidate_source_refs"] for x in cursor)==refs
            and sum(sum(x["counts"].values()) for x in cursor)==5120,"review_cursor_conservation")
    r={"schema_version":1,"status":"private_nonproduction_source_witnessed_candidates_not_canonical",
       "source_main":MAIN,"parent_commit":PARENT,"as_of":e.AS_OF,"source_trees":SOURCE_TREES,
       "lease_comments":[8136757390,8136757685],"previous_receipt_pins":PRIOR,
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
       "denominator":{"new_issuers":64,"new_slots":5120,"new_views":128,"prior_statement_issuers":307,
                      "cumulative_statement_issuers":371,"cumulative_statement_slots":29680,
                      "prior_metric_issuers":460,"remaining_prior_metric_issuers_not_statement_screened":89,
                      "locally_retained_prior_metric_CIK_remaining_outside_current_scope":12,
                      "local_remaining_foreign_domicile_proxy_excluded":9,"local_remaining_non_domestic_or_missing_forms":3,
                      "prior_metric_CIK_without_local_copy":77,
                      "approved_us_eligible_denominator":None,"approved_global_denominator":None},
       "retained_cache_readback":{"source":"existing committed normalized Companyfacts only","verified_blob_sizes":64,"first_shape_error_count":0,"source_retrieval_requests_to_sec":0,"cache_replay_shape":"fields","source_tree_pinned":True},
       "limitations":["Domestic 10-K/Q-tagged USD proxy cache only; domicile, rights and original filings not independently authenticated.",
                      "Source candidate status does not imply canonical eligibility or admission. Full held ledger remains null.",
                      "Equity screen is nonadditive; no parent/common/consolidated substitution, residual-imputed components or dependent ratios promoted.",
                      "No estimate, price, holdings or production write. Statement slots nonadditive to #227 metrics."]}
    write_new(out/"2026-12-27-us-current-statement-admission-78-93-receipt.json",r)
    return r


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("cache","pins","prior","output"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();r=prepare(a.cache,json.loads(a.pins.read_bytes()),a.prior,a.output)
    print(json.dumps({k:r[k] for k in ("counts","equity_screen_status_counts","raw_input_exact_references","proxy_to_10k_repaired_rows","distinct_issuer_accessions")},sort_keys=True))

if __name__=="__main__":main()
