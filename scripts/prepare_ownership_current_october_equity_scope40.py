#!/usr/bin/env python3
"""Scope 40: immutable nonproduction October N-PORT source reconciliation.
Strict US common-equity *screen*, not canonical security classification or admission.
Only retained files and exact archived source members; no network/database access.
"""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import tarfile
from xml.etree import ElementTree as ET

import prepare_ownership_current_dec28_intake_scope39 as s
import prepare_ownership_march_raw_witness as w
import prepare_ownership_current_october_fund_handoff as f

MAIN="2c18727043947ab8f691fe74928a35b9514a97f7"
REGISTRY="d93f491fecbd9850c347535e5474f50ebcef4e36"
PARENT="62ad2407fc382c8dec751ec610eea5cd02af8550"
LEASE=[8179523968,8179524273]
LEDGER=("041483502f27589d177fced2dcc0d177727a933e","86f8e6b64331eeeb01750b7cb9211797fb611ab23af56bd1dc2b4e952a503f61")
INDEX_PINS={"current":("ee609275df012fc69c99b61056ada24631bce469","10c232ab3f475300e7e3624cfde588d05746a41bc1a37ca473fef502080bd7d1"),"incumbent":("dc36558d75a84c5a15df186ae4a42581d3da7ea0","8308da5cd991fc8a83ce48ad8502d172c67d6e6666eabbc0213c1f423c2fef30")}
MARKET=("8bda8de92ecc1ccb2b2c265b08a2a7a6144daaec","f3a3c6f558f858aa786d5543b295be522537dcb35e745648675b50ff6f914a49")
ROSTER="94cf4b65d52cdfbcf495339ebd3f5550de85bd5fb9f34aa23fe8977bb9c67de9"
CENSUS_PIN="58c15e452ca1b801a1310cfd32b709b6262345285d95980d81d163d31237be18"
CIKS={"0000892538","0001761055"}
SCOPE={f"0001410368-26-{i}" for i in (138498,138491,138479,138506,138033,138492,138511,138490,138482,138039,138046,138040,138059,138010,138480,138483,138497,138049)}
PERIOD="2026-10-31"
CUTOFF="2026-12-28"
HELPERS=dict(s.HELPERS, **{"prepare_ownership_current_dec28_intake_scope39.py":"d9c4935500f64245582c69b5c2a3e532692bb6d0"})
need=s.need

def pinned(path,expected):
    b=path.read_bytes()
    need((w.git(b),w.h(b))==expected, "pin:"+path.name)
    return b

def normalized_metadata(blob,r):
    no=s.load(gzip.decompress(blob))
    need((no["accession"],no["form"],no["source"],no["filing_date"],no["registrant_cik"])==(r["accession"],r["form"],r["source"],r["filing_date"],r["cik"]),"cache_ledger_metadata")
    need(no.get("series_id") and no["fund_id"]==no["series_id"] and w.iso(no["report_date"])==no["report_date"] and no["report_date"]<=no["filing_date"],"cache_series_period")
    n=len(no["holdings"])
    need(no["reported_position_count"]==n,"cache_denominator")
    return {k:no[k] for k in ("accession","form","filing_date","report_date","registrant_cik","series_id","fund_id","fund_name")}|{"reported_rows":n,"normalized_pin":s.pin(blob)}

def prior_index(index,q):
    """Exact selected-cache identity and date comparator, not the canonical position generation."""
    rows=[x for x in index if x.get("fund_id")==q["series_id"] or x.get("series_id")==q["series_id"]]
    if len(rows)!=1:
        return {"state":"held_index_cardinality","matches":len(rows)}
    r=rows[0]
    evidence={k:r.get(k) for k in ("fund_id","series_id","identity_basis","registrant_cik","report_date","filing_date","accession","holdings_count","file")}
    if (r.get("fund_id"),r.get("series_id"),r.get("registrant_cik"),r.get("identity_basis"))!=(q["series_id"],q["series_id"],q["cik"],"sec_series_id"):
        state="held_index_identity"
    elif not r.get("report_date") or r["report_date"]>q["portfolio_date"]:
        state="held_newer_or_unknown_selected_period"
    elif r["report_date"]==q["portfolio_date"]:
        state="already_selected_exact_accession" if r["accession"]==q["accession"] else "held_same_period_different_accession"
    else:
        state="older_selected_period"
    return {"state":state,**evidence}

def lineage(q,census,indexes):
    same=[r for r in census if r["series_id"]==q["series_id"]]
    target=[r for r in same if r["report_date"]==q["portfolio_date"]]
    newer=[r for r in same if r["report_date"]>q["portfolio_date"]]
    states={k:prior_index(v,q) for k,v in indexes.items()}
    reason=[]
    if len(target)!=1 or target[0]["accession"]!=q["accession"] or target[0]["form"]!="NPORT-P":
        reason.append("bounded_same_period_original_conflict")
    if newer:reason.append("bounded_newer_source_period")
    if any(x["registrant_cik"]!=q["cik"] for x in same):reason.append("bounded_cross_registrant_identity")
    if any(v["state"]!="older_selected_period" for v in states.values()):
        reason.append("selected_index_not_newer_replacement")
    return dict(accession=q["accession"],series_id=q["series_id"],registrant_cik=q["cik"],portfolio_date=q["portfolio_date"],bounded_matching_accessions=[x["accession"] for x in same],bounded_same_period_accessions=[x["accession"] for x in target],bounded_newer_period_accessions=[x["accession"] for x in newer],selected_indexes=states,source_lineage_screen_pass=not reason,holds=reason,scope="two registrants, retained NPORT-P/NPORT-P/A filed >= 2026-10-31; not global lineage or canonical overlap proof")

def row_holds(r,duplicate_count,lineage_ok):
    """Ordered, mutually exclusive primary rejection with explicit precedence.
    Physical direct position rows retained even when held.
    """
    if not r["source_economic_tuple_verified"]:return "raw_normalized_economic_tuple_hold"
    if r["investment_country"]!="US" or r["asset_category"]!="EC" or r["quantity_unit"]!="NS":return "outside_US_EC_NS"
    if r["payoff_profile"]!="Long":return "not_explicit_long"
    if r.get("reported_native_currency")!="USD":return "not_explicit_USD"
    qty=w.number(r["quantity"],True);val=w.number(r["value_usd"],True);pct=w.number(r.get("pct_nav_reported"),True)
    if val==0 and pct not in (None,0):return "zero_value_nonzero_pct"
    if qty is None or val is None or qty<=0 or val<=0:return "nonpositive_or_missing_quantity_value"
    if r["cusip_reported_literal"]=="000000000":return "sentinel_cusip"
    if not r["source_identity_tuple_verified"] or not w.cusip_valid(r["cusip_reported_literal"] or ""):return "literal_identity_or_cusip_hold"
    if r.get("isin_reported") and (not w.isin_valid(r["isin_reported"]) or not r["isin_reported"].startswith("US") or r["isin_reported"][2:11]!=r["cusip_reported_literal"]):return "US_CUSIP_ISIN_conflict"
    if duplicate_count!=1:return "duplicate_source_CUSIP_not_aggregated"
    if not lineage_ok:return "bounded_lineage_or_comparator_hold"
    return None

def materialize(q,r,comp,norm,lin):
    raw=gzip.decompress(comp)
    need(r["status"]=="archived" and r["release_asset_sha256"]==s.SHARD and r["sha256"]==q["source_sha256"]==w.h(raw) and len(raw)==r["raw_bytes"] and len(comp)==r["archive_bytes"]==q["archive_bytes"],"raw_member_pin")
    need(w.git(norm)==q["git_blob"] and r["normalized_files"]==[q["path"].removeprefix("CapitalSignal/data/")],"selected_normalized_pin")
    no=s.load(gzip.decompress(norm));nm=normalized_metadata(norm,r)
    need((nm["series_id"],nm["report_date"],nm["filing_date"],nm["reported_rows"],nm["form"])==(q["series_id"],PERIOD,CUTOFF,q["reported_rows"],"NPORT-P"),"selected_cache_roster")
    meta,nodes=w.originals(raw,r)
    need(meta["portfolio_date"]==PERIOD and meta["public_filing_date"]==CUTOFF and meta["knowledge_date"]==CUTOFF,"source_date_cutoff")
    need((no["registrant_cik"],no["series_id"],no["fund_id"],no["fund_name"],no["reported_position_count"],no["form"])==(r["cik"],q["series_id"],q["series_id"],meta["reporter_name"],q["reported_rows"],"NPORT-P"),"selected_cache_identity")
    nodes=s.strict_fund(raw,meta,nodes,r,q["reported_rows"])
    need(w.number(no["total_assets_reported"])==w.number(meta["total_assets_reported_usd"]),"fund_assets")
    c=Counter(w.direct(x,"cusip") for x in nodes)
    screen=sum(w.direct(x,"invcountry")=="US" and w.direct(x,"assetcat")=="EC" and w.direct(x,"units")=="NS" for x in nodes)
    need(screen==q["us_ec_ns_rows"],"source_screen_roster")
    meta.update(normalized_pin=s.pin(norm),compressed_member_pin=s.pin(comp),bounded_lineage=lin,canonical_eligible=False,initial_US_EC_NS_screen_rows=screen,source_reported_denominator=q["reported_rows"])
    rows=[];rejects=[]
    for i,(node,cache) in enumerate(zip(nodes,no["holdings"]),1):
        try:
            row=s.tuple_witness(node,cache,"fund")
            row.update(investment_country=w.direct(node,"invCountry"),source_cusip_occurrences_in_filing=c[row["cusip_reported_literal"]])
            why=row_holds(row,c[row["cusip_reported_literal"]],lin["source_lineage_screen_pass"])
        except (ValueError,ArithmeticError,KeyError,TypeError) as e:
            rejects.append(dict(accession=q["accession"],ordinal=i,reason=str(e),canonical_eligible=False,source_ordinal_xml_sha256=w.h(ET.tostring(node,encoding="utf-8")),normalized_ordinal_sha256=w.h(f.stable(cache))));continue
        row.update(accession=q["accession"],ordinal=i,source_reporter_id=meta["reporter_id"],source_registrant_id=meta["registrant_id"],family="fund",form="NPORT-P",portfolio_date=PERIOD,public_filing_date=meta["public_filing_date"],accepted_at=meta["accepted_at"],knowledge_date=meta["knowledge_date"],source_uri=r["source"],source_sha256=r["sha256"],normalized_git_blob=q["git_blob"],original_position_disclosure_observed=meta["public_filing_date"],first_public_disclosure=None,latest_position_specific_update=None,effective_date=None,trade_date=None,position_event=None,canonical_eligible=False,preliminary_US_equity_source_review_candidate=why is None,primary_source_screen_hold=why,canonical_admission_hold="canonical_security_entity_identity_generation_overlap_and_independent_QA_pending")
        rows.append(row)
    need(len(rows)+len(rejects)==q["reported_rows"],"ordinal_conservation")
    return meta,rows,rejects

def build(inp,out,shard=None):
    need(not out.exists(),"immutable_output_exists")
    for fn,h in HELPERS.items():need(w.git((Path(__file__).parent/fn).read_bytes())==h,"helper_pin:"+fn)
    rb=(inp/"roster.json").read_bytes();need(w.h(rb)==ROSTER,"roster_pin")
    qs=s.load(rb);need(len(qs)==18 and {q["accession"] for q in qs}==SCOPE and sum(q["reported_rows"] for q in qs)==14393 and sum(q["us_ec_ns_rows"] for q in qs)==7857,"scope_roster")
    ledger=s.load(gzip.decompress(pinned(inp/"current-ledger.gz",LEDGER)))
    need(len(ledger)==197381 and sum(r.get("status")=="archived" for r in ledger.values())==197210,"ledger_denominator")
    market=s.load(pinned(inp/"market-manifest.json",MARKET));need(market["build_fingerprint"].startswith("08d015f5ab479d2a"),"comparison_generation")
    indexes={k:s.load(pinned(inp/(k+"-selected-index.json"),v))["funds"] for k,v in INDEX_PINS.items()}
    need(all(len(x)==14317 for x in indexes.values()),"index_denominator")
    expected={a for a,r in ledger.items() if r.get("cik") in CIKS and r.get("filing_date","")>="2026-10-31" and r.get("form","").startswith("NPORT-P")}
    cr=(inp/"lineage-roster.json").read_bytes();need(w.h(cr)==CENSUS_PIN,"census_roster_pin")
    pins=s.load(cr);need(len(expected)==len(pins)==88 and set(pins)==expected,"complete_bounded_census")
    census=[]
    for a in sorted(expected):
        r=ledger[a];need(r["status"]=="archived" and r["normalized_files"]==[f"history/normalized/funds/{a}.json.gz"],"census_ledger_normalized")
        blob=(inp/"funds"/(a+".json.gz")).read_bytes();need(s.pin(blob)==pins[a],"census_blob_pin")
        census.append(normalized_metadata(blob,r))
    lins={q["accession"]:lineage(q,census,indexes) for q in qs}
    if shard is not None:
        need(w.h(shard.read_bytes())==s.SHARD,"shard_pin")
        with tarfile.open(shard,"r:") as t:
            counts=Counter(x.name for x in t.getmembers())
            for a in SCOPE:
                name=ledger[a]["raw_file"];need(counts[name]==1,"shard_member_unique")
                need((inp/"raw"/(a+".txt.gz")).read_bytes()==t.extractfile(name).read(),"shard_member_exact")
    rows=[];filings=[];rejects=[];whole=[]
    for q in qs:
        a=q["accession"];r=ledger[a];need((r["cik"],r["form"])==(q["cik"],q["form"]),"roster_ledger_identity")
        try:
            m,rr,rj=materialize(q,r,(inp/"raw"/(a+".txt.gz")).read_bytes(),(inp/"funds"/(a+".json.gz")).read_bytes(),lins[a])
        except (ValueError,ArithmeticError,KeyError,TypeError,ET.ParseError) as e:
            whole.append(dict(accession=a,reported_rows=q["reported_rows"],reason=str(e),canonical_eligible=False));continue
        filings.append(m);rows+=rr;rejects+=rj
    den=sum(q["reported_rows"] for q in qs)
    need(len(rows)+len(rejects)+sum(x["reported_rows"] for x in whole)==den and len(filings)+len(whole)==18,"scope_conservation")
    need(len({(x["accession"],x["ordinal"]) for x in rows+rejects})==len(rows)+len(rejects),"scope_unique")
    candidates=[x for x in rows if x["preliminary_US_equity_source_review_candidate"]]
    d=[{k:r[k] for k in ("accession","ordinal","source_reporter_id","cusip_reported_literal","quantity","value_usd","portfolio_date","public_filing_date","accepted_at","canonical_eligible")}|{"ticker_diagnostic":s.PILOTS[r["cusip_reported_literal"]]} for r in candidates if r["cusip_reported_literal"] in s.PILOTS]
    issuer=sorted(d,key=lambda x:(x["cusip_reported_literal"],x["source_reporter_id"],x["accession"],x["ordinal"]))
    reporter=sorted(d,key=lambda x:(x["source_reporter_id"],x["cusip_reported_literal"],x["accession"],x["ordinal"]))
    need(sorted(issuer,key=lambda x:(x["accession"],x["ordinal"]))==sorted(reporter,key=lambda x:(x["accession"],x["ordinal"])),"reciprocal_conservation")
    out.mkdir()
    datasets={"filings":filings,"position_witnesses":rows,"ordinal_rejections":rejects,"filing_rejections":whole,"bounded_census":census,"bounded_lineage_vs_selected_index":list(lins.values()),"issuer_pilot_diagnostic":issuer,"reporter_pilot_diagnostic":reporter,"source_review_candidates":candidates}
    output={k:s.output(out/(k+".jsonl.gz"),v) for k,v in datasets.items()}
    hold_counts=Counter(x["primary_source_screen_hold"] for x in rows if x["primary_source_screen_hold"])
    need(sum(hold_counts.values())+len(candidates)==len(rows),"hold_conservation")
    per={}
    for q in qs:
        a=q["accession"];rs=[x for x in rows if x["accession"]==a];per[a]={"reported":q["reported_rows"],"initial_us_ec_ns":q["us_ec_ns_rows"],"materialized":len(rs),"economic_verified":sum(x["source_economic_tuple_verified"] for x in rs),"preliminary_candidates":sum(x["preliminary_US_equity_source_review_candidate"] for x in rs),"hold_counts":dict(Counter(x["primary_source_screen_hold"] for x in rs if x["primary_source_screen_hold"])),"lineage_screen":lins[a]["source_lineage_screen_pass"]}
    receipt=dict(schema="ownership-current-october-equity-scope40-v1",main=MAIN,registry=REGISTRY,parent=PARENT,lease=LEASE,source_shard_sha256=s.SHARD,ledger_git=LEDGER[0],ledger_sha256=LEDGER[1],market_comparator_git=MARKET[0],market_comparator_generation=market["build_fingerprint"],selected_index_pins=INDEX_PINS,roster_sha256=ROSTER,census_roster_sha256=CENSUS_PIN,scope_filings=18,reported_rows=den,initial_US_EC_NS_rows=7857,materialized_rows=len(rows),economic_tuple_verified_rows=sum(x["source_economic_tuple_verified"] for x in rows),preliminary_US_equity_source_review_candidates=len(candidates),held_or_rejected=den-len(candidates),source_screen_hold_counts=dict(hold_counts),ordinal_rejections=len(rejects),filing_rejections=len(whole),bounded_census_records=len(census),bounded_lineage_screen_pass_filings=sum(x["source_lineage_screen_pass"] for x in lins.values()),pilot_diagnostic_counts=dict(Counter(x["ticker_diagnostic"] for x in d)),per_accession=per,output_pins=output,helper_pins=HELPERS,remaining_new_normalized_files_outside_scope=306,canonical_admitted=0,canonical_eligible_denominator=None,limitations=["US EC/NS is reported source classification, not canonical common stock/listing or security identity", "Both selected indexes are cached comparators, not production position rows; bounded census cannot establish global amendment completeness", "No position-specific first/latest dates, effective/trade dates, new/removed events inferred", "Original current series position witnesses need #75 canonical identity, generation reconciliation and separate QA"])
    (out/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
    return receipt

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--input",type=Path,required=True);p.add_argument("--output",type=Path,required=True);p.add_argument("--shard",type=Path)
    a=p.parse_args();print(json.dumps(build(a.input,a.output,a.shard),sort_keys=True))
