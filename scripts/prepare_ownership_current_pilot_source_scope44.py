#!/usr/bin/env python3
"""Bounded current-US pilot original/source and existing market duplicate evidence.
No database, live queries, acquisition or canonical/admission writes.
"""
import argparse
from collections import Counter
import gzip,json,re,tarfile
from pathlib import Path
import prepare_ownership_current_selected_rebase_scope43 as h

s,w,f,c40,c42=h.s,h.w,h.f,h.c40,h.c42
need=h.need
MAIN="155d4b1022a2fc4b4b39d82c0a8ebaed4d237a99"
REGISTRY="caee79eaf09cbef761c8527d114f8ba9ad3b7eec"
PARENT="ab8195cb46a9098733a6ce6ef128f8ad51956460"
LEASE=[8183939441,8183939734]
SCOPE={"0001410368-26-120793":("0000063091","S000000696",71),"0000756913-26-000887":("0000756913","S000008289",130),"0000022370-26-000255":("0000022370","S000083460",39)}
ROSTER="7f9ee766b6c0dab18ecf445c6817ebc4e683dee2e438e1d676c8a106efb63749"
CENSUS="fea8fdbfd8d53d94fb72ab080dda76204d87916df6cfd8e1d8ccd98336c2ca38"
HELPERS={**h.HELPERS,"prepare_ownership_current_selected_rebase_scope43.py":"ae8638ab7ab36abdacce46531dd235aa6be7ec87"}
PILOTS=s.PILOTS
TARGET={("0001410368-26-120793",10,"037833100"),("0001410368-26-120793",44,"67066G104"),("0000756913-26-000887",56,"49271V100"),("0000022370-26-000255",8,"67066G104")}

def lei_state(x):
    """Crosswalk witness only. Literal placeholders or invalid values retained."""
    if x is None or x=="":return "unavailable"
    if not isinstance(x,str) or not re.fullmatch(r"[A-Z0-9]{18}[0-9]{2}",x):return "invalid_lei_format"
    if x=="0"*20:return "zero_placeholder_not_identity"
    n="".join(str(int(c,36)) if c.isalpha() else c for c in x)
    return "checksum_valid_literal_only" if int(n)%97==1 else "invalid_lei_checksum"

def lineage(q,census,holds,indexes):
    same=[x for x in census if x["series_id"]==q["series_id"]]
    target=[x for x in same if x["report_date"]==q["portfolio_date"]]
    newer=[x for x in same if x["report_date"]>q["portfolio_date"]]
    states={k:c40.prior_index(list(v.values()),q) for k,v in indexes.items()}
    reasons=[]
    if len(target)!=1 or target[0]["accession"]!=q["accession"] or target[0]["form"]!="NPORT-P":reasons.append("bounded_same_period_original_conflict")
    if newer:reasons.append("bounded_newer_source_period")
    if any(x["registrant_cik"]!=q["cik"] for x in same):reasons.append("bounded_cross_registrant")
    if any(x["cik"]==q["cik"] for x in holds):reasons.append("bounded_context_unverified")
    if any(x["state"]!="already_selected_exact_accession" for x in states.values()) or indexes["current"].get(q["series_id"])!=indexes["incumbent"].get(q["series_id"]):reasons.append("current_incumbent_exact_selection_not_equal")
    return dict(accession=q["accession"],series_id=q["series_id"],registrant_cik=q["cik"],portfolio_date=q["portfolio_date"],bounded_matching_accessions=[x["accession"] for x in same],bounded_same_period_accessions=[x["accession"] for x in target],bounded_newer_period_accessions=[x["accession"] for x in newer],selected_indexes=states,source_lineage_screen_pass=not reasons,holds=reasons,scope="three exact registrants, retained NPORT-P/NPORT-P/A filed >=2026-10-31; no global lineage or canonical identity")

def build(inp,out,shard_dir=None):
    need(not out.exists(),"immutable_output_exists")
    for fn,p in HELPERS.items():need(w.git((Path(__file__).parent/fn).read_bytes())==p,"helper_pin:"+fn)
    qs=h.c41.load_pinned_json(inp/"roster.json",ROSTER)
    need(len(qs)==len(SCOPE)==3 and {q["accession"]:(q["cik"],q["series_id"],q["selected_rows"]) for q in qs}==SCOPE and sum(q["reported_rows"] for q in qs)==240,"scope_roster")
    ledger=s.load(gzip.decompress(c40.pinned(inp/"current-ledger.gz",c40.LEDGER)))
    need(len(ledger)==197381 and sum(x["status"]=="archived" for x in ledger.values())==197210,"ledger_denominator")
    live=h.c41.load_pinned_json(inp/"live-market-manifest.json",h.LIVE)
    market=s.load(c40.pinned(inp/"market-manifest.json",c40.MARKET))
    need(live["report_period"]=="2026-09-30" and live["build_fingerprint"]==market["build_fingerprint"]==c42.GEN and live["source_revision"]==c42.INC,"incumbent_manifest")
    indexes={k:h.index_by_series(s.load(c40.pinned(inp/(k+"-selected-index.json"),h.INDEX_PINS[k]))["funds"]) for k in ("current","incumbent")}
    cs={q["cik"] for q in qs}
    expected={a for a,r in ledger.items() if r.get("cik") in cs and r.get("filing_date","")>="2026-10-31" and r.get("form","").startswith("NPORT-P")}
    pins=h.c41.load_pinned_json(inp/"lineage-roster.json",CENSUS)
    need(len(expected)==len(pins)==54 and set(pins)==expected,"bounded_context_denominator")
    census=[];holds=[]
    for a in sorted(expected):
        r=ledger[a];b=(inp/"funds"/(a+".json.gz")).read_bytes()
        need(r["status"]=="archived" and r["normalized_files"]==[f"history/normalized/funds/{a}.json.gz"] and s.pin(b)==pins[a],"context_pin")
        try:census.append(c40.normalized_metadata(b,r))
        except (ValueError,TypeError,KeyError) as e:holds.append(dict(cik=r["cik"],accession=a,reason=str(e),normalized_pin=s.pin(b)))
    need(len(census)+len(holds)==54,"context_conservation")
    lins={q["accession"]:lineage(q,census,holds,indexes) for q in qs}
    if shard_dir:
        for sha in sorted({q["release_asset_sha256"] for q in qs}):
            p=shard_dir/(sha+".tar")
            need(w.h(p.read_bytes())==sha,"shard_pin")
            with tarfile.open(p,"r:") as t:
                counts=Counter(x.name for x in t.getmembers())
                for q in qs:
                    if q["release_asset_sha256"]!=sha:continue
                    a=q["accession"];n=ledger[a]["raw_file"]
                    need(counts[n]==1 and t.extractfile(n).read()==(inp/"raw"/(a+".txt.gz")).read_bytes(),"shard_exact_member")
    filings=[];rows=[];rejects=[];whole=[]
    for q in qs:
        a=q["accession"];r=ledger[a];rec=indexes["current"][q["series_id"]]
        try:
            m,rr,rej=h.materialize(q,r,(inp/"raw"/(a+".txt.gz")).read_bytes(),(inp/"funds"/(a+".json.gz")).read_bytes(),(inp/"current"/rec["file"]).read_bytes(),rec,lins[a])
            m["registrant_lei_literal_state"]=lei_state(m.get("registrant_lei"));m["series_lei_literal_state"]=lei_state(m.get("series_lei"));m["crosswalk_eligible"]=False
            filings.append(m);rows.extend(rr);rejects.extend(rej)
        except (ValueError,TypeError,KeyError,ArithmeticError) as e:whole.append(dict(accession=a,source_denominator=q["reported_rows"],reason=str(e),canonical_eligible=False))
    need(len(rows)+len(rejects)+sum(z["source_denominator"] for z in whole)==240,"source_denominator")
    strict=[r for r in rows if r["preliminary_US_equity_source_review_candidate"]]
    pilots=[r for r in rows if r["cusip_reported_literal"] in PILOTS]
    eligible=[r for r in pilots if r["preliminary_US_equity_source_review_candidate"]]
    catalog,catmeta=c42.read_catalog(inp/"catalog.json.gz",live)
    # Only the target security subset gets exact reciprocal readback; all 240
    # source ordinals nevertheless receive reporter-side comparison.
    d,extras,recips,assets,ms=h.actual_market_compare(inp,live,catalog,qs,rows,eligible,filings)
    states={(r["accession"],r["ordinal"]):r for r in d}
    reciprocal={(r["accession"],r["ordinal"]):r for r in recips}
    pilotrows=[]
    for r in pilots:
        k=(r["accession"],r["ordinal"]);z=reciprocal.get(k)
        pilotrows.append(dict(ticker_diagnostic=PILOTS[r["cusip_reported_literal"]],accession=k[0],ordinal=k[1],source_reporter_id=r["source_reporter_id"],source_security_literal=r["security_id_candidate"],title=r["position_title"],source_currency=r["reported_native_currency"],reported_quantity=r["quantity"],reported_value_usd=r["value_usd"],portfolio_date=r["portfolio_date"],official_public_filing_date=r["public_filing_date"],accepted_at=r["accepted_at"],knowledge_date=r["knowledge_date"],source_uri=r["source_uri"],source_sha256=r["source_sha256"],raw_ordinal_sha256=r["source_ordinal_xml_sha256"],raw_normalized_ordinal_sha256=r["normalized_ordinal_sha256"],current_selected_ordinal_sha256=r["current_selected_ordinal_sha256"],source_hold=r["primary_source_screen_hold"],original_position_disclosure_observed=r["original_position_disclosure_observed"],first_public_disclosure=None,latest_position_specific_update=None,effective_date=None,trade_date=None,position_event=None,market_reporter_state=states[k]["market_state"],reciprocal_market_state=z["reciprocal_state"] if z else "held_source_gate_no_reciprocal",canonical_eligible=False,canonical_v1_state="not_verified_current_host",admission_disposition="existing_market_duplicate_not_new_market_addition" if z and z["reciprocal_state"]=="exact_reciprocal_existing_incumbent_market_row" else "held_for_source_or_reciprocal_review"))
    pi={(r["accession"],r["ordinal"],r["cusip_reported_literal"]) for r in pilots}
    # The four observed incumbent pilot source literals must exist as original
    # source rows; any added exact source pilot witnesses remain explicit.
    need(TARGET<=pi,"observed_market_pilot_source_missing")
    keys=("accession","ordinal","source_reporter_id","source_security_literal")
    byissuer=sorted(pilotrows,key=lambda r:(r["source_security_literal"] or "",r["source_reporter_id"],r["accession"],r["ordinal"]))
    byreporter=sorted(pilotrows,key=lambda r:(r["source_reporter_id"],r["source_security_literal"] or "",r["accession"],r["ordinal"]))
    need(sorted(tuple(r[k] or "" for k in keys) for r in byissuer)==sorted(tuple(r[k] or "" for k in keys) for r in byreporter),"private_reciprocal_conservation")
    out.mkdir()
    outputs={"bounded_context":census,"bounded_context_holds":holds,"bounded_lineage":list(lins.values()),"filings":filings,"position_witnesses":rows,"ordinal_rejections":rejects,"filing_rejections":whole,"strict_source_review_candidates":strict,"actual_market_reporter_comparator":d,"actual_market_extra_reporter_rows":extras,"actual_market_pilot_reciprocal":recips,"actual_market_asset_pins":assets,"pilot_issuer_handoff":byissuer,"pilot_reporter_handoff":byreporter}
    op={k:f.write_jsonl(out/(k+".jsonl.gz"),v) for k,v in outputs.items()}
    receipt=dict(schema="ownership-current-pilot-source-scope44-v1",main=MAIN,registry=REGISTRY,parent=PARENT,lease=LEASE,helper_pins=HELPERS,roster_sha256=ROSTER,census_roster_sha256=CENSUS,ledger_pin=c40.LEDGER,index_pins={k:h.INDEX_PINS[k] for k in indexes},market_generation=live["build_fingerprint"],market_manifest_sha256=h.LIVE,catalog=catmeta,source_shards=sorted({q["release_asset_sha256"] for q in qs}),filings_scoped=3,filings_materialized=len(filings),source_denominator=240,positions_materialized=len(rows),filing_rejected=len(whole),ordinal_rejected=len(rejects),bounded_context_denominator=54,bounded_context_verified=len(census),bounded_context_holds=len(holds),bounded_lineage_pass=sum(x["source_lineage_screen_pass"] for x in lins.values()),both_economic_tuples_verified=sum(r["source_economic_tuple_verified"] and r["current_selected_economic_tuple_verified"] for r in rows),both_identity_tuples_verified=sum(r["source_identity_tuple_verified"] and r["current_selected_identity_tuple_verified"] for r in rows),strict_source_review_rows=len(strict),source_hold_counts=dict(Counter(r["primary_source_screen_hold"] for r in rows if r["primary_source_screen_hold"])),pilot_source_rows=len(pilots),pilot_preliminary_rows=len(eligible),pilot_counts_by_ticker={t:sum(r["ticker_diagnostic"]==t for r in pilotrows) for t in PILOTS.values()},pilot_reciprocal_states=dict(Counter(r["reciprocal_market_state"] for r in pilotrows)),incumbent_market_comparison=ms,canonical_eligible_denominator=None,canonical_admitted=0,actual_current_v1_query_verified=False,legacy_market_not_canonical=True,output_pins=op,limitations=["three original source filings only, not full market or all vintages","strict US EC/NS source screen not canonical security identity; role-specific LEI diagnostics do not infer or repair identity","all four pilots scoped, absent literal is not globally absent","separate position-specific first/update/effective/trade unknown","pinned incumbent reporter and security assets replay, not current live v1 or production admission"])
    (out/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
    return receipt
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--input",type=Path,required=True);p.add_argument("--output",type=Path,required=True);p.add_argument("--shard-dir",type=Path)
    a=p.parse_args();r=build(a.input,a.output,a.shard_dir);print(json.dumps({k:v for k,v in r.items() if k!="output_pins"},sort_keys=True))
