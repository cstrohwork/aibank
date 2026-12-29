#!/usr/bin/env python3
"""Ownership scope42: disjoint current source witnesses, older selected-file
comparators, manifest-pinned incumbent catalog literal diagnostics. Offline only."""
import argparse
import gzip
import json
from collections import Counter
from pathlib import Path
import tarfile
from xml.etree import ElementTree as ET
import prepare_ownership_current_dec28_intake_scope39 as s
import prepare_ownership_march_raw_witness as w
import prepare_ownership_current_october_fund_handoff as f
import prepare_ownership_current_october_equity_scope40 as a40
import prepare_ownership_current_october_source_comparator_scope41 as a41

MAIN="fac5ffac5025a21bdac083eea3f9167921eb4c89"
REGISTRY="159ebd895dca16ed45eabd1815871ded9d853137"
PARENT="2707bde96418da2fe42cf685e2dd9cf97964bf27"
LEASE=[8181709447,8181709789]
INC=a41.INC
GEN=a41.GEN
CIKS={"0001924868","0001722388","0001761055","0001413594","0000892538","0001699360","0000930007"}
HELPERS=dict(a41.HELPERS,**{"prepare_ownership_current_october_source_comparator_scope41.py":"51741a10fe1eda7f61b4a95ace740474029e001f"})
PRIOR_SCOPE=set("0002000324-26-007770,0002066578-26-004602,0001410368-26-138662,0002066578-26-004598,0001410368-26-138658,0002000324-26-007746,0001410368-26-138660,0001410368-26-138514,0002066578-26-004596,0001410368-26-138504,0001410368-26-138493,0001410368-26-138670,0001410368-26-138065,0001410368-26-138664,0001410368-26-138061,0001410368-26-138517,0001410368-26-138481,0001410368-26-138486,0001410368-26-138054,0001410368-26-138029,0002066578-26-004597,0001410368-26-138515,0002000324-26-007740,0001410368-26-138510,0001410368-26-138632,0001410368-26-138019,0001410368-26-138485,0001410368-26-138513,0002000324-26-007767,0002000324-26-007737".split(","))
ROSTER="e189d07b4db76bad645cb0992571ef2e529ad8758d730299ae82cbfe8df30805"
CENSUS="00b5572b1ba429f62007f5515d6c1e71aff329c89f36387b93cf91895086e790"
PRIOR="4865070cb3953f21c64121f2acf212cf17a196bd208e0fdaeaa99e2ba4a385f1"
LIVE="e354fc4be60b6b23caf57255ca5792da886715b4116b015de1ac1977421881ad"
CATALOG_SHA="3b5b44e29b5984eddd4ca5124e3ea561ecfbaf96903fd338509665198a7e4a9d"
need=s.need

def read_catalog(path,manifest):
    b=path.read_bytes();d=manifest["assets"]["catalog.json.gz"]
    need(manifest["build_fingerprint"]==GEN and manifest["source_revision"]==INC,"catalog_generation")
    need(d["sha256"]==CATALOG_SHA==w.h(b) and d["bytes"]==len(b),"catalog_manifest_pin")
    rows=s.load(gzip.decompress(b))
    need(isinstance(rows,list) and len(rows)==d["rows"]==44355,"catalog_denominator")
    need(all(isinstance(r,list) and len(r)==6 and r[0] in ("reporter","security") and isinstance(r[1],str) and r[1] and isinstance(r[2],str) and type(r[3]) is int and type(r[4]) is int and min(r[3],r[4])>=0 for r in rows),"catalog_schema")
    index={(r[0],r[1]):r for r in rows}
    need(len(index)==len(rows),"catalog_duplicate_key")
    sums={k:{lane:sum(r[i] for r in rows if r[0]==k) for lane,i in (("firm",3),("fund",4))} for k in ("reporter","security")}
    need(all(v=={"firm":manifest["published"]["firm"]["position_rows"],"fund":manifest["published"]["fund"]["position_rows"]} for v in sums.values()),"catalog_manifest_reciprocal_count")
    need(sums["reporter"]=={"firm":3435920,"fund":607439},"catalog_incumbent_count")
    return index,dict(pin=s.pin(b),generation=GEN,source_revision=INC,report_period=manifest["report_period"],rows=len(rows),reporter_count=sum(r[0]=="reporter" for r in rows),security_count=sum(r[0]=="security" for r in rows),lane_count_reconciliation=sums)

def reporter_observation(q,catalog):
    key="series:"+q["series_id"];entry=catalog.get(("reporter",key))
    return dict(accession=q["accession"],series_id=q["series_id"],registrant_cik=q["cik"],source_reporter_id=key,source_portfolio_date=q["portfolio_date"],catalog_state="exact_reporter_literal_present" if entry else "exact_reporter_literal_absent_from_incumbent_catalog",catalog_reporter_literal=entry[1] if entry else None,catalog_reporter_label=entry[2] if entry else None,incumbent_catalog_fund_rows=entry[4] if entry else 0,incumbent_catalog_firm_rows=entry[3] if entry else 0,catalog_generation=GEN,canonical_eligible=False,canonical_entity_id=None,limitation="literal catalog presence/absence only; not alternate alias absence, canonical coverage or a hosted position row")

def security_observation(row,catalog):
    key="cusip:"+row["cusip_reported_literal"];entry=catalog.get(("security",key))
    return dict(accession=row["accession"],ordinal=row["ordinal"],source_reporter_id=row["source_reporter_id"],cusip_reported_literal=row["cusip_reported_literal"],source_issuer_label=row["issuer"],source_title=row["position_title"],source_isin=row["isin_reported"],catalog_generation=GEN,catalog_state="exact_security_literal_present" if entry else "exact_security_literal_absent_from_incumbent_catalog",catalog_security_literal=entry[1] if entry else None,catalog_issuer_label=entry[2] if entry else None,catalog_ticker_observation=entry[5] if entry else None,catalog_firm_rows=entry[3] if entry else 0,catalog_fund_rows=entry[4] if entry else 0,issuer_label_observation=("exact_text_match" if entry[2]==row["issuer"] else "different_text_not_identity_resolution") if entry else "no_catalog_literal",canonical_eligible=False,canonical_security_id=None,position_event=None,trade_date=None,limitation="literal CUSIP catalog lookup only; legacy label/ticker not verified identity")

def mark_context(lin,context_holds):
    lin["scope"]="seven registrants, retained NPORT-P/NPORT-P/A filed >=2026-10-31; not global lineage or canonical overlap proof"
    if any(h["cik"]==lin["registrant_cik"] for h in context_holds):
        lin["source_lineage_screen_pass"]=False
        lin["holds"].append("bounded_unassigned_or_unverified_context")
    return lin

def build(inp,out,shard=None):
    need(not out.exists(),"immutable_output_exists")
    for fn,h in HELPERS.items():need(w.git((Path(__file__).parent/fn).read_bytes())==h,"helper_pin:"+fn)
    qs=a41.load_pinned_json(inp/"roster.json",ROSTER);scope={q["accession"] for q in qs}
    need(len(qs)==len(scope)==40 and sum(q["reported_rows"] for q in qs)==7944 and sum(q["us_ec_ns_rows"] for q in qs)==1208 and {q["cik"] for q in qs}==CIKS,"scope_roster")
    need(not scope & (a40.SCOPE|s.SCOPE|PRIOR_SCOPE),"prior_scope_overlap")
    ledger=s.load(gzip.decompress(a40.pinned(inp/"current-ledger.gz",a40.LEDGER)))
    need(len(ledger)==197381 and sum(r.get("status")=="archived" for r in ledger.values())==197210,"ledger_denominator")
    market=s.load(a40.pinned(inp/"market-manifest.json",a40.MARKET))
    live=a41.load_pinned_json(inp/"live-market-manifest.json",LIVE)
    need(market["build_fingerprint"]==live["build_fingerprint"]==GEN and live["source_revision"]==INC,"incumbent_generation")
    indexes={k:s.load(a40.pinned(inp/(k+"-selected-index.json"),v))["funds"] for k,v in a40.INDEX_PINS.items()}
    need(all(len(x)==14317 for x in indexes.values()),"index_denominator")
    expected={a for a,r in ledger.items() if r.get("cik") in CIKS and r.get("filing_date","")>="2026-10-31" and r.get("form","").startswith("NPORT-P")}
    pins=a41.load_pinned_json(inp/"lineage-roster.json",CENSUS);need(len(expected)==len(pins)==324 and set(pins)==expected,"complete_bounded_census")
    census=[];context_holds=[]
    for a in sorted(expected):
        r=ledger[a];need(r["status"]=="archived" and r["normalized_files"]==[f"history/normalized/funds/{a}.json.gz"],"census_ledger_normalized")
        b=(inp/"funds"/(a+".json.gz")).read_bytes();need(s.pin(b)==pins[a],"census_blob_pin")
        try:census.append(a40.normalized_metadata(b,r))
        except (ValueError,KeyError,TypeError) as e:context_holds.append(dict(accession=a,cik=r["cik"],form=r["form"],filing_date=r["filing_date"],reason=str(e),normalized_pin=s.pin(b)))
    prior_pins=a41.load_pinned_json(inp/"prior-roster.json",PRIOR);need(set(prior_pins)==scope,"prior_roster_complete")
    lins={q["accession"]:a40.lineage(q,census,indexes) for q in qs}
    for lin in lins.values():mark_context(lin,context_holds)
    need(len(census)+len(context_holds)==324,"census_conservation")
    catalog,catmeta=read_catalog(inp/"catalog.json.gz",live)
    catalog_reports=[reporter_observation(q,catalog) for q in qs]
    if shard:
        need(w.h(shard.read_bytes())==s.SHARD,"shard_pin")
        with tarfile.open(shard,"r:") as t:
            counts=Counter(x.name for x in t.getmembers())
            for a in scope:
                name=ledger[a]["raw_file"];need(counts[name]==1,"shard_member_unique")
                need((inp/"raw"/(a+".txt.gz")).read_bytes()==t.extractfile(name).read(),"shard_member_exact")
    rows=[];filings=[];rejects=[];whole=[];prior_meta=[];prior_rejects=[];comparisons=[];prior_only=[]
    for q in qs:
        a=q["accession"];r=ledger[a];need((r["cik"],r["form"])==(q["cik"],q["form"]),"roster_ledger_identity")
        try:
            m,rr,rj=a41.materialize(q,r,(inp/"raw"/(a+".txt.gz")).read_bytes(),(inp/"funds"/(a+".json.gz")).read_bytes(),lins[a])
        except (ValueError,ArithmeticError,KeyError,TypeError,ET.ParseError) as e:
            whole.append(dict(accession=a,reported_rows=q["reported_rows"],reason=str(e),canonical_eligible=False));continue
        filings.append(m);rows+=rr;rejects+=rj
        candidates=[x for x in rr if x["preliminary_US_equity_source_review_candidate"]]
        try:
            pm,p=a41.exact_prior(q,lins[a],ledger,indexes,inp,prior_pins[a])
            cs,po=a41.literal_comparison(candidates,p,pm,{x["cusip_reported_literal"] for x in rr},not rj)
            prior_meta.append(pm);comparisons+=cs;prior_only+=po
        except (ValueError,ArithmeticError,KeyError,TypeError) as e:
            prior_rejects.append(dict(accession=a,reason=str(e),candidate_rows=len(candidates),canonical_eligible=False))
    den=sum(q["reported_rows"] for q in qs)
    need(len(rows)+len(rejects)+sum(x["reported_rows"] for x in whole)==den and len(filings)+len(whole)==40,"scope_conservation")
    need(len({(x["accession"],x["ordinal"]) for x in rows+rejects})==len(rows)+len(rejects),"scope_unique")
    candidates=[x for x in rows if x["preliminary_US_equity_source_review_candidate"]]
    need(len(comparisons)+sum(x["candidate_rows"] for x in prior_rejects)==len(candidates),"scope_comparison_conservation")
    catrows=[security_observation(r,catalog) for r in candidates]
    need(len(catrows)==len(candidates),"catalog_candidate_conservation")
    # All screened rows are demonstrably reciprocal in the private proposed source view, not a serving proof.
    d=[{k:r[k] for k in ("accession","ordinal","source_reporter_id","cusip_reported_literal","quantity","value_usd","portfolio_date","public_filing_date","accepted_at","canonical_eligible")} for r in candidates]
    issuer=sorted(d,key=lambda x:(x["cusip_reported_literal"],x["source_reporter_id"],x["accession"],x["ordinal"]))
    reporter=sorted(d,key=lambda x:(x["source_reporter_id"],x["cusip_reported_literal"],x["accession"],x["ordinal"]))
    need(sorted(issuer,key=lambda x:(x["accession"],x["ordinal"]))==sorted(reporter,key=lambda x:(x["accession"],x["ordinal"])),"reciprocal_conservation")
    out.mkdir()
    datasets={"filings":filings,"position_witnesses":rows,"ordinal_rejections":rejects,"filing_rejections":whole,"bounded_census":census,"bounded_lineage_vs_selected_index":list(lins.values()),"issuer_source_diagnostic":issuer,"reporter_source_diagnostic":reporter,"source_review_candidates":candidates,"prior_selected_meta":prior_meta,"prior_comparator_rejections":prior_rejects,"current_literal_comparisons":comparisons,"prior_only_literal_diagnostics":prior_only,"bounded_context_holds":context_holds,"incumbent_reporter_catalog_diagnostics":catalog_reports,"incumbent_security_catalog_diagnostics":catrows}
    output={k:s.output(out/(k+".jsonl.gz"),v) for k,v in datasets.items()}
    hold_counts=Counter(x["primary_source_screen_hold"] for x in rows if x["primary_source_screen_hold"])
    need(sum(hold_counts.values())+len(candidates)==len(rows),"hold_conservation")
    per={}
    for q in qs:
        a=q["accession"];rs=[x for x in rows if x["accession"]==a];cs=[x for x in comparisons if x["accession"]==a];per[a]={"reported":q["reported_rows"],"initial_us_ec_ns":q["us_ec_ns_rows"],"materialized":len(rs),"economic_verified":sum(x["source_economic_tuple_verified"] for x in rs),"preliminary_candidates":sum(x["preliminary_US_equity_source_review_candidate"] for x in rs),"hold_counts":dict(Counter(x["primary_source_screen_hold"] for x in rs if x["primary_source_screen_hold"])),"lineage_screen":lins[a]["source_lineage_screen_pass"],"comparator_status":dict(Counter(x["comparison_state"] for x in cs))}
    receipt=dict(schema="ownership-current-october-source-comparator-scope42-v1",main=MAIN,registry=REGISTRY,parent=PARENT,lease=LEASE,source_shard_sha256=s.SHARD,ledger_git=a40.LEDGER[0],ledger_sha256=a40.LEDGER[1],market_comparator_git=a40.MARKET[0],market_comparator_generation=GEN,market_comparator_source_revision=INC,live_manifest_sha256=LIVE,selected_index_pins=a40.INDEX_PINS,roster_sha256=ROSTER,census_roster_sha256=CENSUS,prior_roster_sha256=PRIOR,scope_filings=40,reported_rows=den,initial_US_EC_NS_rows=1208,materialized_rows=len(rows),economic_tuple_verified_rows=sum(x["source_economic_tuple_verified"] for x in rows),preliminary_US_equity_source_review_candidates=len(candidates),held_or_rejected=den-len(candidates),source_screen_hold_counts=dict(hold_counts),ordinal_rejections=len(rejects),filing_rejections=len(whole),bounded_census_records=len(census)+len(context_holds),bounded_census_verified=len(census),bounded_context_hold_count=len(context_holds),bounded_lineage_screen_pass_filings=sum(x["source_lineage_screen_pass"] for x in lins.values()),prior_exact_selected_cache_filings=len(prior_meta),prior_exact_selected_cache_rows=sum(x["prior_selected_rows"] for x in prior_meta),prior_comparator_reject_filings=len(prior_rejects),current_literal_comparison_states=dict(Counter(x["comparison_state"] for x in comparisons)),prior_only_literal_diagnostic_rows=len(prior_only),alias_observations=dict(Counter(x["alias_observation"] for x in comparisons if x["alias_observation"])),reciprocal_proposed_source_rows=len(d),per_accession=per,output_pins=output,helper_pins=HELPERS,incumbent_catalog=catmeta,reporter_catalog_states=dict(Counter(x["catalog_state"] for x in catalog_reports)),security_catalog_states=dict(Counter(x["catalog_state"] for x in catrows)),security_catalog_alias_states=dict(Counter(x["issuer_label_observation"] for x in catrows)),remaining_new_normalized_files_outside_scope=236,canonical_admitted=0,canonical_eligible_denominator=None,limitations=["US EC/NS is reported source classification, not canonical classification or identity","Current exact raw and normalized rows; prior selected cache tied to both revisions and retained normalized cache, not prior raw","Cache differences are literal source-comparator diagnostics only, not new/removed/changed ownership events or trade dates","No prior raw acceptance timestamp, prior country/payoff/title, canonical security/entity mapping, canonical overlap or QA inferred","Bounded seven-registrant census not global amendment completeness","Manifest-bound incumbent catalog exact literal presence/absence only; no alternate reporter-name or security-label identity inference, no canonical or hosted-row claim"])
    (out/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
    return receipt

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--input",type=Path,required=True);p.add_argument("--output",type=Path,required=True);p.add_argument("--shard",type=Path)
    a=p.parse_args();r=build(a.input,a.output,a.shard);print(json.dumps({k:v for k,v in r.items() if k not in ("per_accession","output_pins")},sort_keys=True))
