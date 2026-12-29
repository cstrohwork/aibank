#!/usr/bin/env python3
"""Scope45: four current-selected September originals vs stale June legacy selections.
Exact retained archive source/selected and reciprocal market witness; no canonical writes.
"""
import argparse,collections,gzip,json,tarfile
from pathlib import Path
import prepare_ownership_current_pilot_source_scope44 as p44
h=p44.h;s,w,f,c40,c42=h.s,h.w,h.f,h.c40,h.c42
need=h.need
MAIN="f65decc29021e96d71a1fc53af4c0be88b0b824a"
REGISTRY="5b37b0b47f6cb1b73a4f21b6fa1cce26effc6721"
PARENT="b2a92cca108e23444a3f65443ea6cbde1504061e"
LEASE=[8185432919,8185433266]
LEDGER=("f650817a462b2d11e586777cf65c69926b2678dc","05383c48150459083e3512b64ad9348b3453319907f8de2e25337a74520fc82f")
ROSTER="dc3d09359757854126a13372fe0319be87bcb160c12c15ab3fed6f701ff04c51"
CENSUS="210e5c437823714f7bf13ed412d19841cb8fa3a57e0eb21fb2547bbb750bca9a"
SCOPE={"0000756913-26-000871":("0000756913","S000008338",39),"0001410368-26-120778":("0000778207","S000025014",13),"0001193125-26-475743":("0000729528","S000067190",18),"0001410368-26-120944":("0000778365","S000004846",609)}
HELPERS={**p44.HELPERS,"prepare_ownership_current_pilot_source_scope44.py":"bf9387b0cd3bbb8e21a716b8b88a05021945cc88"}
def lineage(q,census,holds,indexes):
    same=[r for r in census if r["series_id"]==q["series_id"]]
    target=[r for r in same if r["report_date"]==q["portfolio_date"]]
    newer=[r for r in same if r["report_date"]>q["portfolio_date"]]
    states={k:c40.prior_index(list(v.values()),q) for k,v in indexes.items()}
    why=[]
    if len(target)!=1 or target[0]["accession"]!=q["accession"] or target[0]["form"]!="NPORT-P":why.append("bounded_same_period_original_conflict")
    if newer:why.append("bounded_newer_source_period")
    if any(r["registrant_cik"]!=q["cik"] for r in same):why.append("bounded_cross_registrant_identity")
    if any(r["cik"]==q["cik"] for r in holds):why.append("bounded_unverified_context")
    if states["current"]["state"]!="already_selected_exact_accession" or states["incumbent"]["state"]!="older_selected_period" or states["incumbent"].get("report_date")!="2026-06-30":why.append("not_exact_selected_period_transition")
    return dict(accession=q["accession"],series_id=q["series_id"],registrant_cik=q["cik"],portfolio_date=q["portfolio_date"],bounded_matching_accessions=[r["accession"] for r in same],bounded_same_period_accessions=[r["accession"] for r in target],bounded_newer_period_accessions=[r["accession"] for r in newer],selected_indexes=states,source_lineage_screen_pass=not why,holds=why,scope="four exact legal registrants, retained NPORT-P/NPORT-P/A filed >=2026-10-31; not a global lineage determination")
def prior_comparator(inp,q,rec,ledger):
    a,fn=rec["accession"],rec["file"]
    need((a,fn)==(q["prior_accession"],q["prior_file"]) and Path(fn).name==fn,"prior_scope")
    b=(inp/"prior"/fn).read_bytes();n=(inp/"prior"/(a+".json.gz")).read_bytes()
    need(s.pin(b)==q["prior_selected_pin"] and s.pin(n)==q["prior_normalized_pin"],"prior_pins")
    z=s.load(b);need(z==s.load(gzip.decompress(n)),"prior_cache_normalized_disagreement")
    lr=ledger[a];keys=("accession","source","registrant_cik","series_id","fund_id","identity_basis","report_date","filing_date")
    need(all(z.get(k)==rec.get(k) for k in keys),"prior_index_identity")
    need((z["registrant_cik"],z["series_id"],z["report_date"])==(q["cik"],q["series_id"],"2026-06-30"),"prior_period_identity")
    need(lr["status"]=="archived" and lr["normalized_files"]==[f"history/normalized/funds/{a}.json.gz"] and (lr["cik"],lr["form"],lr["filing_date"],lr["source"])==(z["registrant_cik"],z["form"],z["filing_date"],z["source"]),"prior_ledger_identity")
    need(len(z["holdings"])==rec["holdings_count"]==z.get("reported_position_count",len(z["holdings"])),"prior_count")
    return {k:z.get(k) for k in keys}|dict(current_accession=q["accession"],prior_selected_rows=len(z["holdings"]),prior_selected_pin=s.pin(b),prior_normalized_pin=s.pin(n),prior_accepted_at=None,prior_raw_authenticated=False,prior_position_specific_dates=None,canonical_eligible=False,interpretation="prior selection comparator only, not trade or amendment lineage")
def prepare(inp,shard_dir=None):
    for fn,sha in HELPERS.items():need(w.git((Path(__file__).parent/fn).read_bytes())==sha,"helper_pin:"+fn)
    qs=h.c41.load_pinned_json(inp/"roster.json",ROSTER)
    need(len(qs)==len(SCOPE)==4 and {q["accession"]:(q["cik"],q["series_id"],q["selected_rows"]) for q in qs}==SCOPE and sum(q["reported_rows"] for q in qs)==679,"roster_scope")
    ledger=s.load(gzip.decompress(c40.pinned(inp/"latest-ledger.gz",LEDGER)));need(len(ledger)==197749 and sum(r["status"]=="archived" for r in ledger.values())==197579,"ledger_denominator")
    live=h.c41.load_pinned_json(inp/"live-market-manifest.json",h.LIVE);market=s.load(c40.pinned(inp/"market-manifest.json",c40.MARKET))
    need(live["report_period"]=="2026-09-30" and live["build_fingerprint"]==market["build_fingerprint"]==c42.GEN and live["source_revision"]==c42.INC,"market_pin")
    indexes={k:h.index_by_series(s.load(c40.pinned(inp/(k+"-selected-index.json"),h.INDEX_PINS[k]))["funds"]) for k in ("current","incumbent")}
    cs={q["cik"] for q in qs};expected={a for a,r in ledger.items() if r.get("cik") in cs and r.get("filing_date","")>="2026-10-31" and r.get("form","").startswith("NPORT-P")}
    pins=h.c41.load_pinned_json(inp/"lineage-roster.json",CENSUS);need(set(pins)==expected and len(expected)==146,"bounded_census")
    census=[];holds=[]
    for a in sorted(expected):
        r=ledger[a];need(r["status"]=="archived" and r["normalized_files"]==[f"history/normalized/funds/{a}.json.gz"],"context_ledger")
        b=(inp/"funds"/(a+".json.gz")).read_bytes();need(s.pin(b)==pins[a],"context_blob_pin")
        try:census.append(c40.normalized_metadata(b,r))
        except (ValueError,KeyError,TypeError) as e:holds.append(dict(accession=a,cik=r["cik"],form=r["form"],filing_date=r["filing_date"],reason=str(e),normalized_pin=s.pin(b)))
    need(len(census)+len(holds)==146,"context_conservation")
    lins={q["accession"]:lineage(q,census,holds,indexes) for q in qs}
    if shard_dir:
        for sha in sorted({q["release_asset_sha256"] for q in qs}):
            p=shard_dir/(sha+".tar");need(w.h(p.read_bytes())==sha,"shard_pin")
            with tarfile.open(p,"r") as t:
                counts=collections.Counter(x.name for x in t.getmembers())
                for q in qs:
                    if q["release_asset_sha256"]!=sha:continue
                    a=q["accession"];n=ledger[a]["raw_file"];need(counts[n]==1 and t.extractfile(n).read()==(inp/"raw"/(a+".txt.gz")).read_bytes(),"shard_exact_member")
    filings=[];rows=[];rejects=[];whole=[];priors=[];prior_holds=[]
    for q in qs:
        a=q["accession"];r=ledger[a];rec=indexes["current"][q["series_id"]];prior=indexes["incumbent"][q["series_id"]]
        try:
            z=prior_comparator(inp,q,prior,ledger);priors.append(z)
        except (ValueError,TypeError,KeyError,ArithmeticError) as e:prior_holds.append(dict(accession=a,prior_accession=q["prior_accession"],reason=str(e),canonical_eligible=False))
        try:
            m,rr,rej=h.materialize(q,r,(inp/"raw"/(a+".txt.gz")).read_bytes(),(inp/"funds"/(a+".json.gz")).read_bytes(),(inp/"current"/rec["file"]).read_bytes(),rec,lins[a])
            m["registrant_lei_literal_state"]=p44.lei_state(m.get("registrant_lei"));m["series_lei_literal_state"]=p44.lei_state(m.get("series_lei"));m["crosswalk_eligible"]=False
            filings.append(m);rows.extend(rr);rejects.extend(rej)
        except (ValueError,TypeError,KeyError,ArithmeticError) as e:whole.append(dict(accession=a,source_denominator=q["reported_rows"],reason=str(e),canonical_eligible=False))
    need(len(rows)+len(rejects)+sum(z["source_denominator"] for z in whole)==679 and len(priors)+len(prior_holds)==4,"source_denominator")
    return qs,live,census,holds,list(lins.values()),filings,rows,rejects,whole,priors,prior_holds
def classify(r,market,recip,prior_ok):
    """Never promote legacy selection drift as new September market positions."""
    if not r["preliminary_US_equity_source_review_candidate"]:return "source_scope_held"
    if not prior_ok:return "prior_selection_comparator_held"
    if recip and recip["reciprocal_state"]=="exact_reciprocal_existing_incumbent_market_row":return "legacy_selected_cache_stale_existing_market_duplicate"
    if recip and recip["reciprocal_state"]=="source_ordinal_absent_in_both_exact_literal_assets":return "strict_source_candidate_absent_both_market_assets_needs_canonical_review"
    return "market_source_or_reciprocal_conflict_held"
def v1_verify(inp,qs,rows):
    """Exact retained HTTP JSON bodies: release-pinned *pilot only*, not full D1 coverage."""
    base=inp/"v1";pins={}
    def read(name):
        b=(base/(name+".json")).read_bytes();pins[name]=s.pin(b);return s.load(b)
    cov=read("coverage");rid,period=cov["release_id"],cov["period"]
    need(isinstance(rid,str) and period=="2026-09-30","v1_coverage_release_period")
    by={x["ticker"]:x for x in cov["issuers"]}
    need(len(by)==len(cov["issuers"])==4 and set(by)==set(s.PILOTS.values()),"v1_pilot_coverage")
    for c,t in s.PILOTS.items():need(by[t]["security_id"]=="cusip:"+c,"v1_pilot_security")
    reporters={}
    for q in qs:
        series=q["series_id"];rid_lit="series:"+series;d=read("reporter-"+series)
        need((d["release_id"],d["period"],d["lane"],d["reporter_id"],d["next_cursor"])==(rid,period,"fund",rid_lit,None),"v1_reporter_release_scope")
        need(all(x["reporter_id"]==rid_lit for x in d["positions"]),"v1_reporter_rows")
        reporters[rid_lit]=d["positions"]
    rrows=[v for rr in reporters.values() for v in rr]
    trows=[];ticker_counts={}
    for c,t in s.PILOTS.items():
        d=read("ticker-"+t);need((d["release_id"],d["period"],d["lane"],d["ticker"],d["next_cursor"])==(rid,period,"fund",t,None),"v1_ticker_release_scope")
        need(len(d["positions"])==by[t]["counts"]["fund"]["position_rows"],"v1_ticker_count")
        ticker_counts[t]=len(d["positions"])
        for x in d["positions"]:
            if x["reporter_id"] in reporters:trows.append(dict(x,security_id="cusip:"+c))
    def keyed(rr):
        return collections.Counter(f.stable(x) for x in rr)
    need(keyed(rrows)==keyed(trows),"v1_reciprocal_pilot_reporter_rows")
    src=[r for r in rows if r["cusip_reported_literal"] in s.PILOTS]
    sourcekeys={(r["source_reporter_id"],r["accession"],r["ordinal"],"cusip:"+r["cusip_reported_literal"]) for r in src}
    observedkeys={(x["reporter_id"],x["accession"],x["source_row"],x["security_id"]) for x in rrows}
    return dict(release_id=rid,period=period,pinned_body_count=len(pins),pins=pins,coverage_firm_rows=sum(x["counts"]["firm"]["position_rows"] for x in by.values()),coverage_fund_rows=sum(x["counts"]["fund"]["position_rows"] for x in by.values()),ticker_fund_counts=ticker_counts,scoped_reporter_counts={k:len(v) for k,v in reporters.items()},scope_source_pilot_rows=len(src),scope_reciprocal_rows=len(rrows),source_pilot_keys_in_v1=len(sourcekeys&observedkeys),source_pilot_keys_not_in_v1=len(sourcekeys-observedkeys),v1_keys_not_in_source_scope=len(observedkeys-sourcekeys),limitations="four published pilot CUSIPs only; empty scoped reporters do not imply missing broader central holdings")
def build(inp,out,shard_dir=None):
    need(not out.exists(),"immutable_output_exists")
    qs,live,census,holds,lins,filings,rows,rejects,whole,priors,prior_holds=prepare(inp,shard_dir)
    strict=[r for r in rows if r["preliminary_US_equity_source_review_candidate"]]
    catalog,catmeta=c42.read_catalog(inp/"catalog.json.gz",live)
    d,extras,recips,assets,ms=h.actual_market_compare(inp,live,catalog,qs,rows,strict,filings)
    states={(r["accession"],r["ordinal"]):r for r in d};reciprocal={(r["accession"],r["ordinal"]):r for r in recips}
    priorok={r["current_accession"] for r in priors};hand=[]
    for r in rows:
        k=(r["accession"],r["ordinal"]);z=reciprocal.get(k);m=states[k]
        hand.append(dict(accession=k[0],ordinal=k[1],source_reporter_id=r["source_reporter_id"],source_security_id_candidate=r["security_id_candidate"],source_ordinal_sha256=r["source_ordinal_xml_sha256"],source_sha256=r["source_sha256"],prior_selected_comparator_verified=k[0] in priorok,portfolio_date=r["portfolio_date"],official_public_filing_date=r["public_filing_date"],acceptance=r["accepted_at"],knowledge_date=r["knowledge_date"],first_public_disclosure=None,latest_position_specific_update=None,effective_date=None,trade_date=None,position_event=None,selected_cache_transition_from="2026-06-30",selected_cache_transition_to="2026-09-30",market_reporter_state=m["market_state"],market_reciprocal_state=z["reciprocal_state"] if z else "held_source_scope",disposition=classify(r,m,z,k[0] in priorok),canonical_eligible=False))
    pilots=[r for r in rows if r["cusip_reported_literal"] in s.PILOTS]
    v1=v1_verify(inp,qs,rows)
    out.mkdir()
    outputs=dict(bounded_context=census,bounded_context_holds=holds,bounded_lineage=lins,filings=filings,position_witnesses=rows,ordinal_rejections=rejects,filing_rejections=whole,prior_selection_comparator=priors,prior_selection_holds=prior_holds,strict_source_review_candidates=strict,actual_market_reporter_comparator=d,actual_market_extra_reporter_rows=extras,actual_market_reciprocal=recips,actual_market_asset_pins=assets,disposition_ledger=hand)
    op={k:f.write_jsonl(out/(k+".jsonl.gz"),v) for k,v in outputs.items()}
    receipt=dict(schema="ownership-current-selected-rebase-scope45-v1",main=MAIN,registry=REGISTRY,parent=PARENT,lease=LEASE,helper_pins=HELPERS,roster_sha256=ROSTER,census_roster_sha256=CENSUS,ledger_pin=LEDGER,ledger_records=197749,ledger_archived=197579,index_pins={k:h.INDEX_PINS[k] for k in ("current","incumbent")},market_generation=live["build_fingerprint"],market_manifest_sha256=h.LIVE,catalog=catmeta,source_shards=sorted({q["release_asset_sha256"] for q in qs}),filings_scoped=4,filings_materialized=len(filings),source_denominator=679,positions_materialized=len(rows),ordinal_rejected=len(rejects),filing_rejected=len(whole),bounded_context_denominator=146,bounded_context_verified=len(census),bounded_context_holds=len(holds),bounded_lineage_pass=sum(r["source_lineage_screen_pass"] for r in lins),prior_selection_comparators=len(priors),prior_selection_rows=sum(r["prior_selected_rows"] for r in priors),prior_selection_holds=len(prior_holds),both_economic_tuples_verified=sum(r["source_economic_tuple_verified"] and r["current_selected_economic_tuple_verified"] for r in rows),both_identity_tuples_verified=sum(r["source_identity_tuple_verified"] and r["current_selected_identity_tuple_verified"] for r in rows),strict_source_review_rows=len(strict),source_hold_counts=dict(collections.Counter(r["primary_source_screen_hold"] for r in rows if r["primary_source_screen_hold"])),pilot_source_rows=len(pilots),pilot_counts_by_ticker={t:sum(r["cusip_reported_literal"]==c for r in pilots) for c,t in s.PILOTS.items()},disposition_counts=dict(collections.Counter(r["disposition"] for r in hand)),incumbent_market_comparison=ms,actual_v1_pilot_readback=v1,canonical_eligible_denominator=None,canonical_admitted=0,output_pins=op,limitations=["prior June source cache selection compared but prior raw not authenticated; no inferred cross-period trade/position event","same current selected index as prior bounded source; actual September market existing row comparison is distinct from stale legacy selection","strict EC/NS screen not canonical security identity, no full market denominator or production admission"])
    (out/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
    return receipt
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--input",type=Path,required=True);p.add_argument("--output",type=Path,required=True);p.add_argument("--shard-dir",type=Path)
    a=p.parse_args();print(json.dumps({k:v for k,v in build(a.input,a.output,a.shard_dir).items() if k!="output_pins"},sort_keys=True))
