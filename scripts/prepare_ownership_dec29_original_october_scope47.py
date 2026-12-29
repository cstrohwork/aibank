#!/usr/bin/env python3
"""#75 scope47. Latest-reported October NPORT original-source preparation, offline only.
Source positions and date/identity witnesses, not canonical or September admission.
"""
import argparse
import collections
import gzip
import json
import re
import tarfile
from datetime import datetime
from pathlib import Path
from xml.etree import ElementTree as ET
import prepare_ownership_march_raw_witness as w
import prepare_ownership_current_dec28_intake_scope39 as s
import prepare_ownership_current_october_fund_handoff as f
import prepare_ownership_current_october_equity_scope40 as eq

MAIN="672d60cf653ad2419c5bc50b629730705d2e4d82"
SOURCE="047875e628f99911ca04c5f5713f88df1738d7ac"
PREDECESSOR="85bda084d7f6686c6408259079bf992c9b44638f"
REGISTRY="91c802a4215e35ad7ae70f23bd135992a75288af"
PARENT="eb0592618ce188449520bcb65f4b16f09fb0740c"
LEASE=[8188754017,8188754460]
LEDGER=("83d62e986f16be912fdd83bace214cab2656d328","4c1f26f6d24d1eab944c910a616c1c27f982fd061e7a81d6e45fe936a1ba79db")
SHARD="60302e1e88d9f64afb00e9b30d16b7b19f33a35436ecc31bd9ace6e263ce829f"
ROSTER_PIN="03b38699a7675c61fc44d9505d3b03324320a0dbadaf6e2f35ddd59753daa360"
INDEX_PIN=("7f8c7248c3a218b9f3438bb7ff9eac9580106ee5","e87c1a2c2ff10a43ad75a5a5de917234b563de343b058a45bb96ef99e1e5d07d")
HELPERS={"prepare_ownership_march_raw_witness.py":"409f71b4b74059a6dd49e96700feffa69851b464","prepare_ownership_current_dec28_intake_scope39.py":"d9c4935500f64245582c69b5c2a3e532692bb6d0","prepare_ownership_current_october_fund_handoff.py":"013c918351273fbc8d64aea5d1570c3c5ca52065","prepare_ownership_current_october_equity_scope40.py":"5ea7a6bcd9038d99ab6d34ee06756b0b4e8f82f9"}
PERIOD="2026-10-31"
CUTOFF="2026-12-29"
SEPT="2026-09-30"
FILING_DEN=40
ROW_DEN=6726
need=s.need

def pinned(path,expected):
    b=path.read_bytes()
    need((w.git(b),w.h(b))==expected,"pin:"+path.name)
    return b

def date_witness(meta,no):
    """The formal public day and official acceptance instant may be different."""
    need(meta["portfolio_date"]==PERIOD==no["report_date"],"portfolio_not_October")
    need(meta["public_filing_date"]==CUTOFF==no["filing_date"],"official_public_day")
    dt=datetime.fromisoformat(meta["accepted_at"])
    need(dt.tzinfo is not None and dt.utcoffset() is not None,"acceptance_timezone")
    day=dt.astimezone(w.NY).date().isoformat()
    need(meta["knowledge_date"]==max(day,CUTOFF)==CUTOFF,"public_cutoff")
    old=no.get("accepted_at")
    if old is None:return "source_acceptance_recovered_normalized_null",day
    try:old_dt=datetime.fromisoformat(old)
    except (ValueError,TypeError):return "normalized_acceptance_conflict_held",day
    if old_dt.tzinfo is None or old_dt!=dt:return "normalized_acceptance_conflict_held",day
    return "normalized_acceptance_already_exact",day

def selected_comparator(indexes,meta):
    q=dict(series_id=meta["series_id"],cik=meta["registrant_id"].removeprefix("cik:"),portfolio_date=meta["portfolio_date"],accession=meta["accession"])
    x=eq.prior_index(indexes,q)
    # The selected cache is not a confirmed canonical release, and older selected is
    # not proof that no later-source amendment exists.
    x["comparator_scope"]="pinned_selected_index_not_production_or_full_lineage"
    return x

def lineage_screen(meta,cmp,cohort):
    rows=[x for x in cohort if x["series_id"]==meta["series_id"]]
    state=[]
    if len(rows)!=1:state.append("bounded_checkpoint_series_ambiguity")
    if cmp["state"]!="older_selected_period":state.append("selected_comparator_not_older_exact_identity")
    if meta["acceptance_status"]=="normalized_acceptance_conflict_held":state.append("acceptance_conflict")
    return state

def hold(row,occ,lineage):
    return eq.row_holds(row,occ,not lineage)

def materialize(q,ledger,rawb,normb,indexes,cohort):
    a=q["accession"];r=ledger[a]
    need(q["archive_entry"]==r and r["status"]=="archived" and r["release_asset_sha256"]==SHARD,"ledger_exact_entry")
    need(s.pin(rawb)==q["raw_pin"] and s.pin(normb)==q["normalized_pin"],"source_blob_pins")
    raw=gzip.decompress(rawb)
    need(len(rawb)==r["archive_bytes"] and len(raw)==r["raw_bytes"] and w.h(raw)==r["sha256"],"raw_member_pin")
    need(r["normalized_files"]==[q["normalized_path"].removeprefix("CapitalSignal/data/")],"ledger_normalized_pointer")
    no=s.load(gzip.decompress(normb))
    nm=eq.normalized_metadata(normb,r)
    need((no["identity_basis"],nm["series_id"],nm["registrant_cik"],nm["reported_rows"],nm["form"])==("sec_series_id",q["series_id"],q["cik"],q["source_rows"],"NPORT-P"),"normalized_identity_denominator")
    meta,nodes=w.originals(raw,r)
    status,accept_day=date_witness(meta,no)
    need((meta["series_id"],meta["registrant_id"],meta["reporter_id"],meta["reporter_name"])==(q["series_id"],"cik:"+q["cik"],"series:"+q["series_id"],no["fund_name"]),"original_reporter_scope")
    nodes=s.strict_fund(raw,meta,nodes,r,q["source_rows"])
    need(w.number(no["total_assets_reported"])==w.number(meta["total_assets_reported_usd"]),"fund_assets")
    meta.update(acceptance_status=status,accepted_local_date=accept_day,normalized_accepted_at=no.get("accepted_at"),normalized_pin=q["normalized_pin"],compressed_member_pin=q["raw_pin"],source_reported_denominator=q["source_rows"],same_period_September_eligible=False,canonical_eligible=False,first_public_disclosure=None,latest_position_specific_update=None,effective_date=None,trade_date=None)
    cmp=selected_comparator(indexes,meta)
    lin=lineage_screen(meta,cmp,cohort)
    meta.update(selected_index_comparator=cmp,bounded_lineage_holds=lin,bounded_lineage_screen_pass=not lin)
    counts=collections.Counter(w.direct(x,"cusip") for x in nodes)
    rows=[];rejects=[]
    for i,(node,cache) in enumerate(zip(nodes,no["holdings"]),1):
        try:
            row=s.tuple_witness(node,cache,"fund")
            cusip=row["cusip_reported_literal"]
            row.update(investment_country=w.direct(node,"invCountry"),source_cusip_occurrences_in_filing=counts[cusip])
            why=hold(row,counts[cusip],lin)
        except (ValueError,ArithmeticError,KeyError,TypeError) as e:
            rejects.append(dict(accession=a,ordinal=i,reason=str(e),canonical_eligible=False,source_ordinal_xml_sha256=w.h(ET.tostring(node,encoding="utf-8")),normalized_ordinal_sha256=w.h(f.stable(cache))))
            continue
        row.update(accession=a,ordinal=i,source_reporter_id=meta["reporter_id"],source_registrant_id=meta["registrant_id"],family="fund",form="NPORT-P",portfolio_date=PERIOD,public_filing_date=meta["public_filing_date"],accepted_at=meta["accepted_at"],acceptance_status=status,knowledge_date=meta["knowledge_date"],source_uri=r["source"],source_sha256=r["sha256"],normalized_git_blob=q["normalized_pin"]["git_blob"],original_position_disclosure_observed=meta["public_filing_date"],first_public_disclosure=None,latest_position_specific_update=None,effective_date=None,trade_date=None,position_event=None,canonical_eligible=False,same_period_September_eligible=False,preliminary_US_equity_source_review_candidate=why is None,primary_source_screen_hold=why,canonical_admission_hold="latest_reported_October_only_global_lineage_security_identity_and_independent_QA_pending")
        rows.append(row)
    need(len(rows)+len(rejects)==q["source_rows"],"source_ordinal_conservation")
    return meta,rows,rejects

def reciprocal(rows):
    """Exact local reciprocal diagnostics only; never a production query claim."""
    keys=("accession","ordinal","source_reporter_id","source_registrant_id","cusip_reported_literal","isin_reported","quantity","quantity_unit","value_usd","portfolio_date","public_filing_date","accepted_at","source_sha256","canonical_eligible")
    pilot=[{**{k:r[k] for k in keys},"ticker_diagnostic":s.PILOTS[r["cusip_reported_literal"]]} for r in rows if r["preliminary_US_equity_source_review_candidate"] and r["cusip_reported_literal"] in s.PILOTS]
    issuer=sorted(pilot,key=lambda x:(x["cusip_reported_literal"],x["source_reporter_id"],x["accession"],x["ordinal"]))
    fund=sorted(pilot,key=lambda x:(x["source_reporter_id"],x["cusip_reported_literal"],x["accession"],x["ordinal"]))
    need(len({(x["accession"],x["ordinal"]) for x in pilot})==len(pilot),"reciprocal_unique")
    need(sorted(issuer,key=lambda x:(x["accession"],x["ordinal"]))==sorted(fund,key=lambda x:(x["accession"],x["ordinal"])),"reciprocal_conservation")
    return issuer,fund

def build(inp,out,shard=None):
    need(not out.exists(),"immutable_output_exists")
    for fn,h in HELPERS.items():need(w.git((Path(__file__).parent/fn).read_bytes())==h,"helper_pin:"+fn)
    rb=(inp/"roster.json").read_bytes();need(w.h(rb)==ROSTER_PIN,"roster_pin")
    q=s.load(rb);need(len(q)==FILING_DEN==len({x["accession"] for x in q}) and sum(x["source_rows"] for x in q)==ROW_DEN,"scope_denominator")
    ledger=s.load(gzip.decompress(pinned(inp/"latest-ledger.gz",LEDGER)))
    need(len(ledger)==198133 and sum(r.get("status")=="archived" for r in ledger.values())==197963,"ledger_denominator")
    indexes=s.load(pinned(inp/"index.json",INDEX_PIN))["funds"]
    need(len(indexes)==14317,"selected_index_denominator")
    if shard is not None:
        need(w.h(shard.read_bytes())==SHARD,"shard_pin")
        with tarfile.open(shard,"r:") as t:
            ct=collections.Counter(m.name for m in t.getmembers())
            for entry in q:
                a=entry["accession"];r=ledger[a];name=r["raw_file"]
                need(ct[name]==1 and t.extractfile(name).read()==(inp/"raw"/(a+".txt.gz")).read_bytes(),"shard_member_exact")
    filings=[];rows=[];rejects=[];whole=[]
    for entry in q:
        a=entry["accession"]
        try:
            m,rs,rj=materialize(entry,ledger,(inp/"raw"/(a+".txt.gz")).read_bytes(),(inp/"funds"/(a+".json.gz")).read_bytes(),indexes,q)
        except (ValueError,ArithmeticError,KeyError,TypeError,ET.ParseError) as e:
            whole.append(dict(accession=a,reported_rows=entry["source_rows"],reason=str(e),canonical_eligible=False));continue
        filings.append(m);rows+=rs;rejects+=rj
    need(len(filings)+len(whole)==FILING_DEN and len(rows)+len(rejects)+sum(r["reported_rows"] for r in whole)==ROW_DEN,"global_source_conservation")
    need(len({(r["accession"],r["ordinal"]) for r in rows+rejects})==len(rows)+len(rejects),"global_source_unique")
    strict=[r for r in rows if r["preliminary_US_equity_source_review_candidate"]]
    holds=collections.Counter(r["primary_source_screen_hold"] for r in rows if r["primary_source_screen_hold"])
    need(len(strict)+sum(holds.values())==len(rows),"disposition_conservation")
    need(all(not r["canonical_eligible"] and not r["same_period_September_eligible"] and not any(r[k] is not None for k in ("first_public_disclosure","latest_position_specific_update","effective_date","trade_date","position_event")) for r in rows),"temporal_release_boundary")
    issuer,fund=reciprocal(rows)
    exceptions=[r for r in rows if not r["source_identity_tuple_verified"] or not r["source_economic_tuple_verified"] or r["primary_source_screen_hold"] in ("US_CUSIP_ISIN_conflict","duplicate_source_CUSIP_not_aggregated","literal_identity_or_cusip_hold")]
    recoveries=[r for r in rows if r.get("isin_attribute_recovery") or r.get("conditional_currency_recovered")]
    out.mkdir()
    datasets={"filings":filings,"position_witnesses":rows,"ordinal_rejections":rejects,"filing_rejections":whole,"strict_source_review_candidates":strict,"original_identifier_economic_exceptions":exceptions,"source_attribute_recoveries":recoveries,"issuer_pilot_diagnostic":issuer,"reporter_pilot_diagnostic":fund}
    pins={k:s.output(out/(k+".jsonl.gz"),v) for k,v in datasets.items()}
    by_ac={}
    for x in q:
        a=x["accession"];rs=[r for r in rows if r["accession"]==a];ms=[r for r in filings if r["accession"]==a]
        by_ac[a]=dict(reported=x["source_rows"],materialized=len(rs),economic_verified=sum(r["source_economic_tuple_verified"] for r in rs),identity_verified=sum(r["source_identity_tuple_verified"] for r in rs),strict_review=sum(r["preliminary_US_equity_source_review_candidate"] for r in rs),source_acceptance=ms[0]["accepted_at"] if ms else None)
    receipt=dict(schema="ownership-dec29-original-october-scope47-v1",main=MAIN,source_checkpoint=SOURCE,predecessor=PREDECESSOR,registry=REGISTRY,parent=PARENT,lease=LEASE,ledger_records=len(ledger),ledger_archived=197963,ledger_pin=s.pin((inp/"latest-ledger.gz").read_bytes()),selected_index_pin=s.pin((inp/"index.json").read_bytes()),roster_pin=s.pin(rb),shard_sha256=SHARD,helper_pins=HELPERS,filing_denominator=FILING_DEN,filings_materialized=len(filings),filing_rejections=len(whole),reported_position_denominator=ROW_DEN,positions_materialized=len(rows),ordinal_rejections=len(rejects),economic_tuples_verified=sum(r["source_economic_tuple_verified"] for r in rows),identity_tuples_verified=sum(r["source_identity_tuple_verified"] for r in rows),normalizer_float_projection_rows=sum(r["cache_float_projection"] for r in rows),strict_review_rows=len(strict),held_or_rejected=ROW_DEN-len(strict),primary_hold_counts=dict(holds),source_acceptance_status_counts=dict(collections.Counter(x["acceptance_status"] for x in filings)),accepted_local_date_counts=dict(collections.Counter(x["accepted_local_date"] for x in filings)),selected_index_comparator_counts=dict(collections.Counter(x["selected_index_comparator"]["state"] for x in filings)),bounded_lineage_pass_filings=sum(x["bounded_lineage_screen_pass"] for x in filings),isin_attributes_recovered=sum(bool(r.get("isin_attribute_recovery")) for r in rows),conditional_currency_recovered=sum(bool(r.get("conditional_currency_recovered")) for r in rows),attribute_recovery_rows=len(recoveries),identity_economic_exception_rows=len(exceptions),reciprocal_pilot_rows=len(issuer),pilot_counts_by_ticker=dict(collections.Counter(x["ticker_diagnostic"] for x in issuer)),canonical_admitted=0,september_same_period_rows=0,canonical_eligible_denominator=None,per_accession=by_ac,output_pins=pins,limitations=["Exact newly archived Dec29 source checkpoint only; neither full October lineage/coverage nor September admission. Selected fund index is not a production comparator.","US EC/NS, long, native USD and literal CUSIP/ISIN screen is not canonical identity or share-class validation. No fund parent, economic additivity, position-specific first/update/effective/trade dates inferred.","Acceptance datetime from original SEC header, public filing day independently preserved. Recovered source attributes not canonical admission.","Reciprocal outputs local source-only indexes; no host readback or production expansion."])
    (out/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
    return receipt

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--input",type=Path,required=True);p.add_argument("--output",type=Path,required=True);p.add_argument("--shard",type=Path);a=p.parse_args()
    print(json.dumps(build(a.input,a.output,a.shard),sort_keys=True))
