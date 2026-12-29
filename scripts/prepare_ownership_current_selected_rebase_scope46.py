#!/usr/bin/env python3
"""Scope46: two remaining September selected originals; bounded reciprocal pilot, full reporter diagnostics.
Exact retained archive source/selected and reciprocal market witness; no canonical writes.
"""
import argparse,collections,gzip,json,tarfile
from pathlib import Path
import prepare_ownership_current_pilot_source_scope44 as p44
import prepare_ownership_current_selected_rebase_scope45 as p45
from xml.etree import ElementTree as ET
h=p44.h;s,w,f,c40,c42=h.s,h.w,h.f,h.c40,h.c42
need=h.need
MAIN="85bda084d7f6686c6408259079bf992c9b44638f"
REGISTRY="189773925e00d60dda7dcfa18a625daaefb8aec0"
PARENT="f563ad3a500e7eb9039654b309f428ff51382756"
LEASE=[8187013370,8187013787]
LEDGER=("f650817a462b2d11e586777cf65c69926b2678dc","05383c48150459083e3512b64ad9348b3453319907f8de2e25337a74520fc82f")
ROSTER="623c6b030727a3547f9502cd306e20ffc02b7ccd9a5536459284eb840443a673"
CENSUS="a44f2f8b21b108812b7b5d39de270e172ca36a5fe55955374e271bc859b8ddd9"
SCOPE={"0000777535-26-000155":("0000777535","S000005081",1727),"0001193125-26-473483":("0000773674","S000005969",151)}
SHARDS={"d616218581fbdecb0cfb2b9fd28528ec90c3abad2926fb151f94356905f09264","a09c54a5cf886a3fd6480cbff24cbc677bf4ffec5c5eb3312c7f201305c33c64"}
HELPERS={**p45.HELPERS,"prepare_ownership_current_selected_rebase_scope45.py":"0340db34f1c480e2f8c353c21415efdfdfe9103e"}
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
    return dict(accession=q["accession"],series_id=q["series_id"],registrant_cik=q["cik"],portfolio_date=q["portfolio_date"],bounded_matching_accessions=[r["accession"] for r in same],bounded_same_period_accessions=[r["accession"] for r in target],bounded_newer_period_accessions=[r["accession"] for r in newer],selected_indexes=states,source_lineage_screen_pass=not why,holds=why,scope="two exact legal registrants, retained NPORT-P/NPORT-P/A filed >=2026-10-31; not a global lineage determination")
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
def materialize(q,r,comp,norm,cur,rec,lin):
    raw=gzip.decompress(comp)
    need(r["status"]=="archived" and r["form"]==q["form"]=="NPORT-P" and r["release_asset_sha256"]==q["release_asset_sha256"] and r["release_asset_sha256"] in SHARDS and r["sha256"]==q["source_sha256"]==w.h(raw) and len(raw)==r["raw_bytes"] and len(comp)==r["archive_bytes"]==q["archive_bytes"] and s.pin(comp)==q["raw_pin"],"raw_member_pin")
    need(s.pin(norm)==q["normalized_pin"] and r["normalized_files"]==[f"history/normalized/funds/{q['accession']}.json.gz"],"normalized_pin")
    need(s.pin(cur)==q["current_pin"],"current_selected_pin")
    no=s.load(gzip.decompress(norm));nm=c40.normalized_metadata(norm,r);selected=s.load(cur)
    need((nm["series_id"],nm["report_date"],nm["filing_date"],nm["reported_rows"],nm["form"])==(q["series_id"],q["portfolio_date"],q["filing_date"],q["reported_rows"],"NPORT-P"),"normalized_roster")
    meta,nodes=w.originals(raw,r)
    need(meta["portfolio_date"]==q["portfolio_date"]=="2026-09-30" and meta["public_filing_date"]==q["filing_date"] and meta["knowledge_date"]<= "2026-12-29","source_date")
    need((no["registrant_cik"],no["series_id"],no["fund_id"],no["fund_name"],no["reported_position_count"],no["form"])==(r["cik"],q["series_id"],q["series_id"],meta["reporter_name"],q["reported_rows"],"NPORT-P"),"normalized_identity")
    nodes=s.strict_fund(raw,meta,nodes,r,q["reported_rows"])
    need(w.number(no["total_assets_reported"])==w.number(meta["total_assets_reported_usd"]),"archived_normalized_assets")
    cm=h.current_metadata(q,selected,rec,meta)
    need(len(nodes)==len(selected["holdings"])==q["selected_rows"],"three_way_ordinal_denominator")
    counts=collections.Counter(w.direct(n,"cusip") for n in nodes)
    screen=sum(w.direct(n,"invCountry")=="US" and w.direct(n,"assetCat")=="EC" and w.direct(n,"units")=="NS" for n in nodes)
    meta.update(normalized_pin=s.pin(norm),current_selected_pin=s.pin(cur),compressed_member_pin=s.pin(comp),current_selected_metadata=cm,selected_source_uri=cm["source"],archived_source_uri=r["source"],bounded_lineage=lin,canonical_eligible=False,initial_US_EC_NS_screen_rows=screen,source_reported_denominator=len(nodes))
    rows=[];rejects=[];sv=[]
    for i,(node,cache,current) in enumerate(zip(nodes,no["holdings"],selected["holdings"]),1):
        try:
            row=s.tuple_witness(node,cache,"fund"); new=s.tuple_witness(node,current,"fund")
            row.update(investment_country=w.direct(node,"invCountry"),source_cusip_occurrences_in_filing=counts[row["cusip_reported_literal"]])
            src=c40.row_holds(row,counts[row["cusip_reported_literal"]],lin["source_lineage_screen_pass"])
            sel=h.selected_row_gate(row,new)
        except (ValueError,ArithmeticError,KeyError,TypeError) as e:
            rejects.append(dict(accession=q["accession"],ordinal=i,reason=str(e),canonical_eligible=False,source_ordinal_xml_sha256=w.h(ET.tostring(node,encoding="utf-8")),normalized_ordinal_sha256=w.h(f.stable(cache)),current_selected_ordinal_sha256=w.h(f.stable(current))))
            continue
        why=src or sel
        row.update(accession=q["accession"],ordinal=i,source_reporter_id=meta["reporter_id"],source_registrant_id=meta["registrant_id"],family="fund",form="NPORT-P",portfolio_date=q["portfolio_date"],public_filing_date=meta["public_filing_date"],accepted_at=meta["accepted_at"],knowledge_date=meta["knowledge_date"],source_uri=r["source"],source_sha256=r["sha256"],normalized_git_blob=q["normalized_pin"]["git_blob"],current_selected_git_blob=q["current_pin"]["git_blob"],current_selected_ordinal_sha256=new["normalized_ordinal_sha256"],current_selected_source_tuple_issues=new["source_tuple_issues"],current_selected_economic_tuple_verified=new["source_economic_tuple_verified"],current_selected_identity_tuple_verified=new["source_identity_tuple_verified"],current_selected_float_projection=new["cache_float_projection"],current_selected_cusip_literal=new["cusip_normalized_literal"],current_selected_gate=sel,archived_normalized_source_gate=src,primary_source_screen_hold=why,preliminary_US_equity_source_review_candidate=why is None,original_position_disclosure_observed=meta["public_filing_date"],first_public_disclosure=None,latest_position_specific_update=None,effective_date=None,trade_date=None,position_event=None,canonical_eligible=False,admission_holds=["canonical_generation_identity_lineage_overlap_and_independent_review_pending"])
        rows.append(row)
    need(len(rows)+len(rejects)==len(nodes),"ordinal_conservation")
    return meta,rows,rejects

def prepare(inp,shard_dir=None):
    for fn,sha in HELPERS.items():need(w.git((Path(__file__).parent/fn).read_bytes())==sha,"helper_pin:"+fn)
    qs=h.c41.load_pinned_json(inp/"roster.json",ROSTER)
    need(len(qs)==len(SCOPE)==2 and {q["accession"]:(q["cik"],q["series_id"],q["selected_rows"]) for q in qs}==SCOPE and sum(q["reported_rows"] for q in qs)==1878,"roster_scope")
    ledger=s.load(gzip.decompress(c40.pinned(inp/"latest-ledger.gz",LEDGER)));need(len(ledger)==197749 and sum(r["status"]=="archived" for r in ledger.values())==197579,"ledger_denominator")
    live=h.c41.load_pinned_json(inp/"live-market-manifest.json",h.LIVE);market=s.load(c40.pinned(inp/"market-manifest.json",c40.MARKET))
    need(live["report_period"]=="2026-09-30" and live["build_fingerprint"]==market["build_fingerprint"]==c42.GEN and live["source_revision"]==c42.INC,"market_pin")
    indexes={k:h.index_by_series(s.load(c40.pinned(inp/(k+"-selected-index.json"),h.INDEX_PINS[k]))["funds"]) for k in ("current","incumbent")}
    cs={q["cik"] for q in qs};expected={a for a,r in ledger.items() if r.get("cik") in cs and r.get("filing_date","")>="2026-10-31" and r.get("form","").startswith("NPORT-P")}
    pins=h.c41.load_pinned_json(inp/"lineage-roster.json",CENSUS);need(set(pins)==expected and len(expected)==11,"bounded_census")
    census=[];holds=[]
    for a in sorted(expected):
        r=ledger[a];need(r["status"]=="archived" and r["normalized_files"]==[f"history/normalized/funds/{a}.json.gz"],"context_ledger")
        b=(inp/"funds"/(a+".json.gz")).read_bytes();need(s.pin(b)==pins[a],"context_blob_pin")
        try:census.append(c40.normalized_metadata(b,r))
        except (ValueError,KeyError,TypeError) as e:holds.append(dict(accession=a,cik=r["cik"],form=r["form"],filing_date=r["filing_date"],reason=str(e),normalized_pin=s.pin(b)))
    need(len(census)+len(holds)==11,"context_conservation")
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
            m,rr,rej=materialize(q,r,(inp/"raw"/(a+".txt.gz")).read_bytes(),(inp/"funds"/(a+".json.gz")).read_bytes(),(inp/"current"/rec["file"]).read_bytes(),rec,lins[a])
            m["registrant_lei_literal_state"]=p44.lei_state(m.get("registrant_lei"));m["series_lei_literal_state"]=p44.lei_state(m.get("series_lei"));m["crosswalk_eligible"]=False
            filings.append(m);rows.extend(rr);rejects.extend(rej)
        except (ValueError,TypeError,KeyError,ArithmeticError) as e:whole.append(dict(accession=a,source_denominator=q["reported_rows"],reason=str(e),canonical_eligible=False))
    need(len(rows)+len(rejects)+sum(z["source_denominator"] for z in whole)==1878 and len(priors)+len(prior_holds)==2,"source_denominator")
    return qs,live,census,holds,list(lins.values()),filings,rows,rejects,whole,priors,prior_holds
def literal_conflicts(rows):
    """Within-filing contradictory literal claims only; no entity or new CUSIP inferred."""
    g=collections.defaultdict(list)
    for r in rows:
        c=r["cusip_reported_literal"]
        if c and c!="000000000" and w.cusip_valid(c):
            g[(r["accession"],c)].append(r)
    out=[]
    for (a,c),rr in sorted(g.items()):
        labels={r["issuer"] for r in rr if r.get("issuer")}
        isins={r["isin_reported"] for r in rr if r.get("isin_reported")}
        if len(labels)>1 or len(isins)>1:
            need(all(not r["preliminary_US_equity_source_review_candidate"] for r in rr),"contradictory_literal_not_held")
            out.append(dict(accession=a,cusip_literal=c,issuer_labels=sorted(labels),isin_literals=sorted(isins),ordinals=[r["ordinal"] for r in rr],source_positions=[{k:r.get(k) for k in ("ordinal","issuer","isin_reported","asset_category","investment_country","quantity_unit","quantity","value_usd","source_ordinal_xml_sha256","primary_source_screen_hold")} for r in rr],canonical_eligible=False,interpretation="different literal claims; no proven separate issuer or remap"))
    return out
def identity_review(rows,market_states):
    """Persist literal identifier checks without inferring domicile/class or bypassing holds."""
    out=[]
    reasons={"US_CUSIP_ISIN_conflict","duplicate_source_CUSIP_not_aggregated","literal_identity_or_cusip_hold"}
    for r in rows:
        reason=r["primary_source_screen_hold"]
        if reason not in reasons:continue
        cusip,isin=r["cusip_reported_literal"],r.get("isin_reported")
        valid_cusip=bool(cusip and w.cusip_valid(cusip));valid_isin=bool(isin and w.isin_valid(isin))
        if reason=="US_CUSIP_ISIN_conflict":
            if not valid_isin:status="invalid_or_missing_ISIN"
            elif isin[:2]!="US":status="valid_non_US_ISIN_with_US_investment_country_literal_match" if valid_cusip and isin[2:11]==cusip else "valid_non_US_ISIN_with_US_investment_country_literal_differs"
            else:status="valid_US_ISIN_CUSIP_literal_differs"
        else:status=reason
        m=market_states[(r["accession"],r["ordinal"])]
        out.append(dict(accession=r["accession"],ordinal=r["ordinal"],source_reporter_id=r["source_reporter_id"],issuer_literal=r["issuer"],cusip_literal=cusip,isin_literal=isin,investment_country_literal=r["investment_country"],valid_cusip_checksum=valid_cusip,valid_isin_checksum=valid_isin,isin_country_prefix=isin[:2] if valid_isin else None,isin_nsin_literal_equals_cusip=bool(valid_isin and valid_cusip and isin[2:11]==cusip),original_hold_reason=reason,diagnostic_status=status,source_ordinal_xml_sha256=r["source_ordinal_xml_sha256"],value_usd=r["value_usd"],quantity=r["quantity"],market_reporter_state=m["market_state"],market_row_fingerprints=m["incumbent_market_row_fingerprints"],canonical_eligible=False,trade_date=None,interpretation="literal checks only; non-US ISIN with US investment country is not proof of false filing or a remap, source hold preserved"))
    return out

def classify(r,market,recip,prior_ok):
    """Reporter-only evidence is not a reciprocal match and cannot promote a source row."""
    if not r["preliminary_US_equity_source_review_candidate"]:return "source_scope_held"
    if not prior_ok:return "prior_selection_comparator_held"
    if recip and recip["reciprocal_state"]=="exact_reciprocal_existing_incumbent_market_row":return "legacy_selected_cache_stale_existing_market_duplicate"
    if recip and recip["reciprocal_state"]=="source_ordinal_absent_in_both_exact_literal_assets":return "strict_source_candidate_absent_both_market_assets_needs_canonical_review"
    if recip:return "market_source_or_reciprocal_conflict_held"
    if market["market_state"]=="exact_source_ordinal_economic_and_literal_match":return "strict_existing_reporter_only_reciprocal_not_checked"
    if market["market_state"]=="source_ordinal_not_in_incumbent_reporter_asset":return "strict_reporter_absent_security_reciprocal_not_checked"
    return "strict_reporter_conflict_security_reciprocal_not_checked"
V1_BODY_SHA256={'coverage': '1dd945db4d068cf0dc168288a481cb7bd26d95daef3c70b28ca97250308d9c0b', 'reporter-S000005081': 'e6391ac8d9e7205619b68b52326c0f35d471324d526296524067d4886a08083f', 'reporter-S000005969': '09664a7838f75f4436c002bc56eba3f64a13487c2a34788ccaee187ccee270aa', 'ticker-AAPL': 'ed3dc8cf4d8c203342713902445b9467dfaaa8e7e65578d79c4061ba187e697f', 'ticker-KDP': '4b4a83a704cce741137ec3b6240db2866841f38fd12223a732c7ce58388864cf', 'ticker-NVDA': '7c66c2fe0cba06c47c2521289dee26af93641d80cc8409fc061099e4a89aeed6', 'ticker-SPGI': 'ea18f0316776677989de8f72e31f5ebfbc4022d1c606452a74506d4901140d9e'}

def v1_verify(inp,qs,rows):
    """Exact retained HTTP JSON bodies: release-pinned *pilot only*, not full D1 coverage."""
    base=inp/"v1";pins={}
    def read(name):
        b=(base/(name+".json")).read_bytes();need(w.h(b)==V1_BODY_SHA256[name],"v1_body_pin");pins[name]=s.pin(b);return s.load(b)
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
    pilotrows=[r for r in rows if r["cusip_reported_literal"] in s.PILOTS]
    collisions=literal_conflicts(rows)
    d,extras,recips,assets,ms=h.actual_market_compare(inp,live,catalog,qs,rows,pilotrows,filings)
    states={(r["accession"],r["ordinal"]):r for r in d};reciprocal={(r["accession"],r["ordinal"]):r for r in recips}
    priorok={r["current_accession"] for r in priors};hand=[]
    exception_review=identity_review(rows,states)
    for r in rows:
        k=(r["accession"],r["ordinal"]);z=reciprocal.get(k);m=states[k]
        hand.append(dict(accession=k[0],ordinal=k[1],source_reporter_id=r["source_reporter_id"],source_security_id_candidate=r["security_id_candidate"],source_ordinal_sha256=r["source_ordinal_xml_sha256"],source_sha256=r["source_sha256"],prior_selected_comparator_verified=k[0] in priorok,portfolio_date=r["portfolio_date"],official_public_filing_date=r["public_filing_date"],acceptance=r["accepted_at"],knowledge_date=r["knowledge_date"],first_public_disclosure=None,latest_position_specific_update=None,effective_date=None,trade_date=None,position_event=None,selected_cache_transition_from="2026-06-30",selected_cache_transition_to="2026-09-30",market_reporter_state=m["market_state"],market_reciprocal_state=z["reciprocal_state"] if z else "not_checked_outside_pilot_CUSIPs",disposition=classify(r,m,z,k[0] in priorok),canonical_eligible=False))
    pilots=[r for r in rows if r["cusip_reported_literal"] in s.PILOTS]
    v1=v1_verify(inp,qs,rows)
    out.mkdir()
    outputs=dict(bounded_context=census,bounded_context_holds=holds,bounded_lineage=lins,filings=filings,position_witnesses=rows,ordinal_rejections=rejects,filing_rejections=whole,prior_selection_comparator=priors,prior_selection_holds=prior_holds,strict_source_review_candidates=strict,actual_market_reporter_comparator=d,actual_market_extra_reporter_rows=extras,actual_market_reciprocal=recips,actual_market_asset_pins=assets,literal_conflict_groups=collisions,identity_exception_review=exception_review,disposition_ledger=hand)
    op={k:f.write_jsonl(out/(k+".jsonl.gz"),v) for k,v in outputs.items()}
    receipt=dict(schema="ownership-current-selected-rebase-scope46-v1",main=MAIN,registry=REGISTRY,parent=PARENT,lease=LEASE,helper_pins=HELPERS,roster_sha256=ROSTER,census_roster_sha256=CENSUS,ledger_pin=LEDGER,ledger_records=197749,ledger_archived=197579,index_pins={k:h.INDEX_PINS[k] for k in ("current","incumbent")},market_generation=live["build_fingerprint"],market_manifest_sha256=h.LIVE,catalog=catmeta,source_shards=sorted({q["release_asset_sha256"] for q in qs}),filings_scoped=2,filings_materialized=len(filings),source_denominator=1878,positions_materialized=len(rows),ordinal_rejected=len(rejects),filing_rejected=len(whole),bounded_context_denominator=11,bounded_context_verified=len(census),bounded_context_holds=len(holds),bounded_lineage_pass=sum(r["source_lineage_screen_pass"] for r in lins),prior_selection_comparators=len(priors),prior_selection_rows=sum(r["prior_selected_rows"] for r in priors),prior_selection_holds=len(prior_holds),both_economic_tuples_verified=sum(r["source_economic_tuple_verified"] and r["current_selected_economic_tuple_verified"] for r in rows),both_identity_tuples_verified=sum(r["source_identity_tuple_verified"] and r["current_selected_identity_tuple_verified"] for r in rows),strict_source_review_rows=len(strict),source_hold_counts=dict(collections.Counter(r["primary_source_screen_hold"] for r in rows if r["primary_source_screen_hold"])),pilot_source_rows=len(pilots),pilot_counts_by_ticker={t:sum(r["cusip_reported_literal"]==c for r in pilots) for c,t in s.PILOTS.items()},disposition_counts=dict(collections.Counter(r["disposition"] for r in hand)),literal_conflict_groups=len(collisions),literal_conflict_rows=sum(len(g["ordinals"]) for g in collisions),identity_exception_review_rows=len(exception_review),identity_exception_diagnostics=dict(collections.Counter(x["diagnostic_status"] for x in exception_review)),identity_exception_reporter_states=dict(collections.Counter(x["market_reporter_state"] for x in exception_review)),incumbent_market_comparison=ms,actual_v1_pilot_readback=v1,canonical_eligible_denominator=None,canonical_admitted=0,output_pins=op,limitations=["prior June source cache selection compared but prior raw not authenticated; no inferred cross-period trade/position event","same current selected index as prior bounded source; actual September market existing row comparison is distinct from stale legacy selection","strict EC/NS screen not canonical security identity, no full market denominator or production admission","exact reporter asset for all materialized ordinals; security reciprocal only for actual pilot CUSIPs, every nonpilot explicitly not checked","literal conflict group is an observed label/ISIN discrepancy only; no remap and no identity promotion"])
    (out/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
    return receipt
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--input",type=Path,required=True);p.add_argument("--output",type=Path,required=True);p.add_argument("--shard-dir",type=Path)
    a=p.parse_args();print(json.dumps({k:v for k,v in build(a.input,a.output,a.shard_dir).items() if k!="output_pins"},sort_keys=True))
