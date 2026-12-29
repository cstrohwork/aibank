#!/usr/bin/env python3
"""#75 private literal CUSIP witness overlay. No normalized archive or identity writes."""
import argparse, collections, gzip, json, tarfile
from pathlib import Path
from unittest.mock import patch

import prepare_ownership_current_september_mixed_tuple_scope35 as prev
old=prev.old
prior=prev.prior
b,s,role,p14,need=prev.b,prev.s,prev.role,prev.p14,prev.need
MAIN="2ca5223075aa25b92e9e94db554848f775f39694"
REGISTRY="5f82cb4ddc9e9e81c21ff36cb9223adb2062b7de"
PARENT="63d7cbfd80d4569bab0c605a6f5965aec3a4c703"
LEASE=[8174189418,8174189732]
LEDGER=prev.LEDGER
PREV_RECEIPT="971247db2ba519471d090be2c2c6cec78e6ae6766316febb69617e736d03c10f"
PREV_REJECTIONS="009099bf2aee234dd03a6efd5a373d198e44cb65394d177da96246b322fa728c"
HELPERS={**prev.HELPERS,"prepare_ownership_current_september_mixed_tuple_scope35.py":"21c2ddb570f8eed9352d066a75415064999c3de7"}
SCOPE35_SHA="58a227d6a46edcfa82a1e1ebe7f61106287ae9e8eed8442952b90a2285f0ea8e"
SCOPE={"0001352467-26-000007":("0001352467",278,52,"0f3fbbd1a420b6dd7f4b8f7e4bfd5d99ee9ee5f7","611aa0998c7939baa8eaea1be7f475acaa688c1c")}
HOLD="canonical_identity_and_overlap_not_verified"
CASE_HOLD="literal_cusip_case_identity_unadjudicated"

def rejections(inp):
    rp=inp/"prior-receipt.json";qp=inp/"prior-rejections.jsonl.gz"
    need(b.file_sha(rp)==PREV_RECEIPT,"prior_receipt_pin")
    r=b.parse(rp.read_bytes())
    need(b.file_sha(qp)==PREV_REJECTIONS==r["output_pins"]["whole_filing_rejections"]["sha256"],"prior_rejection_pin")
    q=old.old.load_rows(qp)
    need(len(q)==1 and sum(x["reported_table_rows_excluded"] for x in q)==278,"prior_reject_denominator")
    out={x["accession"]:x for x in q if x["accession"] in SCOPE}
    need(set(out)==set(SCOPE),"repair_scope")
    for a,x in out.items():
        c,n,k,np,sp=SCOPE[a]
        need(x["reason"]=="source_tuple_mismatch" and x["rejection_stage"]=="strict_ordinal" and
             x["reported_table_rows_excluded"]==n and x["normalized_git_blob"]==np==x["generation_normalized_blob"]
             and x["selected_git_blob"]==sp,"prior_scope")
        es=x["rejected_ordinals"]
        need(len(es)==len({e["ordinal"] for e in es})==k and all(e["reason"]=="source_security_class" and
             e["diagnostic_literal_difference"]=="ascii_cusip_case_only" for e in es),"case_only_prior")
    return out

repair=old.repair

def materialize(r,x,reject,raw,comp,norm,sel,gen):
    with patch.object(old,"SCOPE",SCOPE):
        m,rows,ev,fixes=old.materialize(r,x,reject,raw,comp,norm,sel,gen)
    from decimal import Decimal
    need(sum(Decimal(row["value_usd"]) for row in rows)==Decimal(m["reported_full_table_value_total"]),"source_cover_total")
    need(all(not row["canonical_eligible"] for row in rows),"admission_hold")
    return m,rows,ev,fixes

def prior_conservation(inp):
    p=inp/"scope35-receipt.json"
    need(b.file_sha(p)==SCOPE35_SHA,"scope35_receipt_pin")
    r=b.parse(p.read_bytes())
    need(r["remaining_clear_screen_whole_rejected_rows"]==278 and r["remaining_role_risk_whole_rejected_rows"]==1582 and r["canonical_admitted"]==0,"scope35_denominator")
    return r

ANCHORS={"037833100":"AAPL","67066G104":"NVDA","49271V100":"KDP","78409V104":"SPGI"}
def reciprocal_source_diagnostics(rows,filings):
    reporters={f["accession"]:f["reporter_id"] for f in filings}
    observations=[]
    for r in rows:
        c=r["cusip_reported"]
        if c in ANCHORS and not r["cusip_source_literal_repaired"]:
            observations.append(dict(accession=r["accession"],ordinal=r["ordinal"],reporter_id=reporters[r["accession"]],
                raw_cusip=c,ticker_diagnostic=ANCHORS[c],quantity=r["quantity"],quantity_unit=r["quantity_unit"],
                value_usd=r["value_usd"],source_sha256=r["source_sha256"],canonical_eligible=False,
                status="source_literal_lookup_only_not_canonical_identity"))
    by_issuer=sorted(observations,key=lambda x:(x["raw_cusip"],x["reporter_id"],x["ordinal"]))
    by_reporter=sorted(observations,key=lambda x:(x["reporter_id"],x["raw_cusip"],x["ordinal"]))
    need(sorted(by_issuer,key=lambda x:(x["accession"],x["ordinal"]))==sorted(by_reporter,key=lambda x:(x["accession"],x["ordinal"])),"reciprocal_source_lookup")
    return by_issuer,by_reporter

def build(inp,shard,out):
    need(not out.exists(),"immutable_output_exists")
    for f,h in HELPERS.items():need(b.git((Path(__file__).parent/f).read_bytes())==h,"helper_pin:"+f)
    rejected=rejections(inp)
    prev_receipt=prior_conservation(inp)
    need(b.file_sha(inp/"screen.jsonl.gz")==prior.SCREEN,"screen_pin")
    screen=[x for x in old.old.load_rows(inp/"screen.jsonl.gz") if x["accession"] in SCOPE]
    need(len(screen)==1 and all(x["screen"]=="clear_screen_only" for x in screen),"scope_screen")
    ledger=b.ledger(inp/"current-ledger.gz",LEDGER);lr=prior.rebase(screen,ledger)
    need(all(x["current_ledger_status"]=="exact_unique_retained_current_ledger" for x in lr),"current_ledger_lineage")
    need(b.file_sha(shard)==prior.SHARD,"source_shard")
    manifest=b.parse(s.exact(inp/"market-manifest.json",prior.prev.MARKET_MANIFEST))
    need(manifest["source_revision"]==prior.prev.GENERATION_SOURCE and manifest["build_fingerprint"].startswith(prior.prev.GENERATION),"incumbent_manifest")
    rows=[];evidence=[];fixes=[];filings=[]
    with tarfile.open(shard,"r:") as t:
        names=collections.Counter(x.name for x in t.getmembers())
        for x in sorted(screen,key=lambda x:x["accession"]):
            a,c=x["accession"],x["cik"];r=ledger[a]
            raw,comp=prior.raw_member(t,names,r,x)
            norm=(inp/"13f"/(a+".json.gz")).read_bytes()
            gen=(inp/"generation"/(a+".json.gz")).read_bytes()
            sel=(inp/"selected"/(c+"-"+s.PERIOD+".json")).read_bytes()
            meta,rr,ev,ff=materialize(r,x,rejected[a],raw,comp,norm,sel,gen)
            rows+=rr;evidence+=ev;fixes+=ff
            filings.append(dict(meta,source_literal_repairs=len(ff),normalized_pin=prior.pin(norm),selected_pin=prior.pin(sel),incumbent_pin=prior.pin(gen)))
    need(len(rows)==len(evidence)==278 and len(fixes)==52 and len({(r["accession"],r["ordinal"]) for r in rows})==278,"scope_conservation")
    issuer,reporter=reciprocal_source_diagnostics(rows,filings)
    out.mkdir()
    writer=prior.prev.q.prev.prev.portable_jsonl
    pins={k:writer(out/(k+".jsonl.gz"),v) for k,v in (("source_rows",rows),("role_evidence",evidence),("exact_cusip_repairs",fixes),("filing_witnesses",filings),("current_ledger_reconciliation",lr),("issuer_pilot_diagnostic",issuer),("reporter_pilot_diagnostic",reporter))}
    result=dict(schema="ownership-cusip-literal-scope36-v1",main=MAIN,registry=REGISTRY,parent=PARENT,lease=LEASE,
      prior_receipt_sha256=PREV_RECEIPT,prior_rejection_sha256=PREV_REJECTIONS,source_shard_sha256=prior.SHARD,
      ledger_git_blob=LEDGER[0],ledger_sha256=LEDGER[1],ledger_entries=len(ledger),
      incumbent_generation=prior.prev.GENERATION,incumbent_source=prior.prev.GENERATION_SOURCE,incumbent_manifest=prior.prev.MARKET_MANIFEST,
      scoped_originals=1,reported_rows=278,source_verified_rows=278,exact_literal_corrections=52,other_rows_unchanged=226,
      source_role_clear_only=278,scope35_receipt_sha256=SCOPE35_SHA,remaining_clear_screen_whole_rejected_rows=prev_receipt["remaining_clear_screen_whole_rejected_rows"]-len(rows),remaining_role_risk_whole_rejected_rows=1582,
      cumulative_bounded_reported_rows=51328,cumulative_source_witness_rows=49468+len(rows),source_value_usd=str(filings[0]["reported_full_table_value_total"]),
      reciprocal_source_diagnostic_rows=len(issuer),pilot_by_ticker=dict(collections.Counter(x["ticker_diagnostic"] for x in issuer)),whole_rejected_rows=0,canonical_admitted=0,canonical_eligible_denominator=None,first_latest_effective_trade_inferred=0,
      output_pins=pins,helper_pins=HELPERS,limitations=["literal source CUSIP restored, normalized archive untouched","no security identity inferred from case","retained current ledger not external filing completeness","not independent QA or release"])
    (out/"receipt.json").write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("input","shard","output"):p.add_argument("--"+k,required=True,type=Path)
    a=p.parse_args();print(json.dumps(build(a.input,a.shard,a.output),sort_keys=True))
