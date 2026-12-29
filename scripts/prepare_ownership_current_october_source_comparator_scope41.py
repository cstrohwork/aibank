#!/usr/bin/env python3
"""Scope41: current original N-PORT source witnesses and exact selected-cache
literal comparator. Offline only; no trade, canonical identity or admission inference."""
import argparse
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import tarfile
from xml.etree import ElementTree as ET
import prepare_ownership_current_dec28_intake_scope39 as s
import prepare_ownership_march_raw_witness as w
import prepare_ownership_current_october_fund_handoff as f
import prepare_ownership_current_october_equity_scope40 as a40

MAIN="fac5ffac5025a21bdac083eea3f9167921eb4c89"
REGISTRY="159ebd895dca16ed45eabd1815871ded9d853137"
PARENT="dcc4200bf965e24fd4d975e30eaf985019e7260c"
LEASE=[8181011998,8181012471]
INC="36c55cd914744ef39ea236e316a8118cbfaea16e"
GEN="08d015f5ab479d2a30f943bebc4ad0f2778ddc845d44b40b394d46398ced6771"
CIKS={"0000814507","0000892538","0000918848","0000930007","0001413594","0001699360","0001722388","0001761055"}
HELPERS=dict(a40.HELPERS,**{"prepare_ownership_current_october_equity_scope40.py":"5ea7a6bcd9038d99ab6d34ee06756b0b4e8f82f9"})
ROSTER="6a941385c39cc9568bf971fba59108e9dee9089d2c378b63fe94c24881b88ee2"
CENSUS="377e1c39c2c071ae62b32049d50b594bfba5297de1e96bead3451402262c9014"
PRIOR="fa7daba24ab9f541ef4bdbb84596b28c10b907ce14b6bb16496c374ebed6d162"
LIVE="e354fc4be60b6b23caf57255ca5792da886715b4116b015de1ac1977421881ad"
need=s.need

def materialize(q,r,comp,norm,lin):
    raw=gzip.decompress(comp)
    need(r["status"]=="archived" and r["release_asset_sha256"]==s.SHARD and r["sha256"]==q["source_sha256"]==w.h(raw) and len(raw)==r["raw_bytes"] and len(comp)==r["archive_bytes"]==q["archive_bytes"],"raw_member_pin")
    need(w.git(norm)==q["git_blob"] and r["normalized_files"]==[q["path"].removeprefix("CapitalSignal/data/")],"selected_normalized_pin")
    no=s.load(gzip.decompress(norm));nm=a40.normalized_metadata(norm,r)
    need((nm["series_id"],nm["report_date"],nm["filing_date"],nm["reported_rows"],nm["form"])==(q["series_id"],q["portfolio_date"],"2026-12-28",q["reported_rows"],"NPORT-P"),"selected_cache_roster")
    meta,nodes=w.originals(raw,r)
    need(meta["portfolio_date"]==q["portfolio_date"] and meta["public_filing_date"]=="2026-12-28" and meta["knowledge_date"]=="2026-12-28","source_date_cutoff")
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
            why=a40.row_holds(row,c[row["cusip_reported_literal"]],lin["source_lineage_screen_pass"])
        except (ValueError,ArithmeticError,KeyError,TypeError) as e:
            rejects.append(dict(accession=q["accession"],ordinal=i,reason=str(e),canonical_eligible=False,source_ordinal_xml_sha256=w.h(ET.tostring(node,encoding="utf-8")),normalized_ordinal_sha256=w.h(f.stable(cache))));continue
        row.update(accession=q["accession"],ordinal=i,source_reporter_id=meta["reporter_id"],source_registrant_id=meta["registrant_id"],family="fund",form="NPORT-P",portfolio_date=q["portfolio_date"],public_filing_date=meta["public_filing_date"],accepted_at=meta["accepted_at"],knowledge_date=meta["knowledge_date"],source_uri=r["source"],source_sha256=r["sha256"],normalized_git_blob=q["git_blob"],original_position_disclosure_observed=meta["public_filing_date"],first_public_disclosure=None,latest_position_specific_update=None,effective_date=None,trade_date=None,position_event=None,canonical_eligible=False,preliminary_US_equity_source_review_candidate=why is None,primary_source_screen_hold=why,canonical_admission_hold="canonical_security_entity_identity_generation_overlap_and_independent_QA_pending")
        rows.append(row)
    need(len(rows)+len(rejects)==q["reported_rows"],"ordinal_conservation")
    return meta,rows,rejects

def exact_prior(q,lin,ledger,indexes,inp,pin):
    """Selected bytes from the incumbent's source rev and current main, matched to
    retained normalized prior cache. No prior original raw-validation claim."""
    matches=[x for x in indexes["current"] if x.get("series_id")==q["series_id"]]
    need(len(matches)==1,"prior_current_index_cardinality")
    rec=matches[0]
    older=[x for x in indexes["incumbent"] if x.get("series_id")==q["series_id"]]
    need(len(older)==1 and rec==older[0],"prior_selected_index_record_mismatch")
    need(lin["source_lineage_screen_pass"],"prior_bounded_lineage_hold")
    a=rec["accession"];file=rec["file"]
    need((a,file)==(pin["prior_accession"],pin["file"]),"prior_roster_identity")
    need(Path(file).name==file and file.endswith(".json"),"prior_filename_scope")
    data={k:(inp/"prior"/k/file).read_bytes() for k in ("incumbent","current")}
    data["normalized"]=(inp/"prior"/"normalized"/(a+".json.gz")).read_bytes()
    need(all(s.pin(v)==pin[k] for k,v in data.items()),"prior_blob_pin")
    need(data["incumbent"]==data["current"],"prior_selected_cache_bytes_mismatch")
    selected=s.load(data["current"]);normal=s.load(gzip.decompress(data["normalized"]))
    need(selected==normal,"prior_selected_normalized_cache_mismatch")
    lr=ledger[a]
    need(lr["status"]=="archived" and lr["normalized_files"]==[f"history/normalized/funds/{a}.json.gz"],"prior_ledger_cache")
    keys=("accession","source","registrant_cik","series_id","fund_id","identity_basis","report_date","filing_date")
    need(all(selected.get(k)==rec.get(k) for k in keys),"prior_index_file_metadata")
    need((selected["accession"],selected["source"],selected["registrant_cik"],selected["form"],selected["filing_date"])==(a,lr["source"],lr["cik"],lr["form"],lr["filing_date"]),"prior_ledger_identity")
    need(selected["form"] in ("NPORT-P","NPORT-P/A") and selected["report_date"]<q["portfolio_date"] and selected["report_date"]<=selected["filing_date"],"prior_period")
    need(len(selected["holdings"])==rec["holdings_count"] and selected.get("reported_position_count",len(selected["holdings"]))==rec["holdings_count"],"prior_cache_denominator")
    meta={k:rec.get(k) for k in keys}|{"current_accession":q["accession"],"prior_form":selected["form"],"prior_source_revision":INC,"current_main_revision":MAIN,"prior_raw_verified":False,"prior_accepted_at":None,"prior_cache_pins":pin,"prior_selected_rows":len(selected["holdings"])}
    return meta,selected["holdings"]

def prior_hold(row):
    """A cache-only comparison gate. Prior country, payoff, title, and acceptance
    are not available in legacy normalized files and are never assumed."""
    c=row.get("cusip")
    if not isinstance(c,str) or not w.cusip_valid(c):return "prior_invalid_literal"
    if row.get("asset_category")!="EC" or row.get("balance_units")!="NS" or row.get("currency_code")!="USD":return "prior_incompatible_cache_class_units_currency"
    isin=row.get("isin")
    if isin and (not isinstance(isin,str) or not w.isin_valid(isin) or not isin.startswith("US") or isin[2:11]!=c):return "prior_cache_ISIN_conflict"
    try:
        qty=w.number(row.get("balance"),True);val=w.number(row.get("reported_value_usd"),True)
        if qty is None or val is None or qty<=0 or val<=0:return "prior_nonpositive_or_missing_economics"
    except (ValueError,ArithmeticError,TypeError):return "prior_invalid_numeric"
    return None

def literal_comparison(current,prior,meta,all_current_literals,absence_allowed):
    """For each screened current source row yield one observation; prior-only
    diagnostics limited to unique, compatible literal absent from all current raw rows.
    No event or trade date inference. No aliases used as join keys."""
    by=defaultdict(list)
    for i,r in enumerate(prior,1):by[r.get("cusip")].append((i,r))
    result=[];prior_only=[]
    for r in current:
        c=r["cusip_reported_literal"];matches=by[c]
        row={k:r[k] for k in ("accession","ordinal","source_reporter_id","cusip_reported_literal","issuer","position_title","isin_reported","quantity","value_usd","portfolio_date","accepted_at","public_filing_date","source_ordinal_xml_sha256")}
        row.update(prior_accession=meta["accession"],prior_portfolio_date=meta["report_date"],prior_filing_date=meta["filing_date"],prior_accepted_at=None,prior_match_count=len(matches),prior_ordinal=None,prior_issuer=None,prior_isin=None,prior_quantity=None,prior_value_usd=None,quantity_difference=None,value_usd_difference=None,alias_observation=None,prior_normalized_ordinal_sha256=None,canonical_eligible=False,position_event=None,effective_date=None,trade_date=None,first_public_disclosure=None,latest_position_specific_update=None,prior_raw_verified=False)
        if not matches:status="literal_not_present_in_prior_selected_cache"
        elif len(matches)>1:status="held_duplicate_prior_literal"
        else:
            i,x=matches[0];row.update(prior_ordinal=i,prior_issuer=x.get("issuer"),prior_isin=x.get("isin") or None,prior_normalized_ordinal_sha256=w.h(f.stable(x)))
            reason=prior_hold(x)
            if reason:status=reason
            elif row["prior_isin"] and row["isin_reported"] and row["prior_isin"]!=row["isin_reported"]:status="held_prior_current_ISIN_disagreement"
            else:
                q=w.number(x["balance"]);v=w.number(x["reported_value_usd"])
                row.update(prior_quantity=w.decstr(q),prior_value_usd=w.decstr(v),quantity_difference=w.decstr(w.number(row["quantity"])-q),value_usd_difference=w.decstr(w.number(row["value_usd"])-v),alias_observation="exact_issuer_text_match" if row["issuer"]==row["prior_issuer"] else "different_issuer_text_not_identity_resolution")
                status="literal_compatible_cache_comparison"
        row["comparison_state"]=status;result.append(row)
    if absence_allowed:
        for c,v in by.items():
            if len(v)!=1 or c in all_current_literals:continue
            i,r=v[0]
            if prior_hold(r):continue
            prior_only.append({"current_accession":meta["current_accession"],"prior_accession":meta["accession"],"prior_ordinal":i,"prior_portfolio_date":meta["report_date"],"prior_filing_date":meta["filing_date"],"cusip_reported_literal":c,"prior_issuer":r.get("issuer"),"prior_quantity":w.decstr(w.number(r["balance"])),"prior_value_usd":w.decstr(w.number(r["reported_value_usd"])),"prior_normalized_ordinal_sha256":w.h(f.stable(r)),"comparison_state":"prior_selected_literal_not_observed_in_current_direct_rows","canonical_eligible":False,"position_event":None,"effective_date":None,"trade_date":None,"first_public_disclosure":None,"latest_position_specific_update":None,"prior_raw_verified":False})
    need(len(result)==len(current),"comparison_conservation")
    return result,prior_only

def load_pinned_json(path,h):
    b=path.read_bytes();need(w.h(b)==h,"json_pin:"+path.name);return s.load(b)

def build(inp,out,shard=None):
    need(not out.exists(),"immutable_output_exists")
    for fn,h in HELPERS.items():need(w.git((Path(__file__).parent/fn).read_bytes())==h,"helper_pin:"+fn)
    qs=load_pinned_json(inp/"roster.json",ROSTER);scope={q["accession"] for q in qs}
    need(len(qs)==len(scope)==30 and sum(q["reported_rows"] for q in qs)==10751 and sum(q["us_ec_ns_rows"] for q in qs)==4425 and {q["cik"] for q in qs}==CIKS,"scope_roster")
    need(not scope & (a40.SCOPE|s.SCOPE),"prior_scope_overlap")
    ledger=s.load(gzip.decompress(a40.pinned(inp/"current-ledger.gz",a40.LEDGER)))
    need(len(ledger)==197381 and sum(r.get("status")=="archived" for r in ledger.values())==197210,"ledger_denominator")
    market=s.load(a40.pinned(inp/"market-manifest.json",a40.MARKET))
    live=load_pinned_json(inp/"live-market-manifest.json",LIVE)
    need(market["build_fingerprint"]==live["build_fingerprint"]==GEN and live["source_revision"]==INC,"incumbent_generation")
    indexes={k:s.load(a40.pinned(inp/(k+"-selected-index.json"),v))["funds"] for k,v in a40.INDEX_PINS.items()}
    need(all(len(x)==14317 for x in indexes.values()),"index_denominator")
    expected={a for a,r in ledger.items() if r.get("cik") in CIKS and r.get("filing_date","")>="2026-10-31" and r.get("form","").startswith("NPORT-P")}
    pins=load_pinned_json(inp/"lineage-roster.json",CENSUS);need(len(expected)==len(pins)==159 and set(pins)==expected,"complete_bounded_census")
    census=[]
    for a in sorted(expected):
        r=ledger[a];need(r["status"]=="archived" and r["normalized_files"]==[f"history/normalized/funds/{a}.json.gz"],"census_ledger_normalized")
        b=(inp/"funds"/(a+".json.gz")).read_bytes();need(s.pin(b)==pins[a],"census_blob_pin")
        census.append(a40.normalized_metadata(b,r))
    prior_pins=load_pinned_json(inp/"prior-roster.json",PRIOR);need(set(prior_pins)==scope,"prior_roster_complete")
    lins={q["accession"]:a40.lineage(q,census,indexes) for q in qs}
    for lin in lins.values():lin["scope"]="eight registrants, retained NPORT-P/NPORT-P/A filed >=2026-10-31; not global lineage or canonical overlap proof"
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
            m,rr,rj=materialize(q,r,(inp/"raw"/(a+".txt.gz")).read_bytes(),(inp/"funds"/(a+".json.gz")).read_bytes(),lins[a])
        except (ValueError,ArithmeticError,KeyError,TypeError,ET.ParseError) as e:
            whole.append(dict(accession=a,reported_rows=q["reported_rows"],reason=str(e),canonical_eligible=False));continue
        filings.append(m);rows+=rr;rejects+=rj
        candidates=[x for x in rr if x["preliminary_US_equity_source_review_candidate"]]
        try:
            pm,p=exact_prior(q,lins[a],ledger,indexes,inp,prior_pins[a])
            cs,po=literal_comparison(candidates,p,pm,{x["cusip_reported_literal"] for x in rr},not rj)
            prior_meta.append(pm);comparisons+=cs;prior_only+=po
        except (ValueError,ArithmeticError,KeyError,TypeError) as e:
            prior_rejects.append(dict(accession=a,reason=str(e),candidate_rows=len(candidates),canonical_eligible=False))
    den=sum(q["reported_rows"] for q in qs)
    need(len(rows)+len(rejects)+sum(x["reported_rows"] for x in whole)==den and len(filings)+len(whole)==30,"scope_conservation")
    need(len({(x["accession"],x["ordinal"]) for x in rows+rejects})==len(rows)+len(rejects),"scope_unique")
    candidates=[x for x in rows if x["preliminary_US_equity_source_review_candidate"]]
    need(len(comparisons)+sum(x["candidate_rows"] for x in prior_rejects)==len(candidates),"scope_comparison_conservation")
    # All screened rows are demonstrably reciprocal in the private proposed source view, not a serving proof.
    d=[{k:r[k] for k in ("accession","ordinal","source_reporter_id","cusip_reported_literal","quantity","value_usd","portfolio_date","public_filing_date","accepted_at","canonical_eligible")} for r in candidates]
    issuer=sorted(d,key=lambda x:(x["cusip_reported_literal"],x["source_reporter_id"],x["accession"],x["ordinal"]))
    reporter=sorted(d,key=lambda x:(x["source_reporter_id"],x["cusip_reported_literal"],x["accession"],x["ordinal"]))
    need(sorted(issuer,key=lambda x:(x["accession"],x["ordinal"]))==sorted(reporter,key=lambda x:(x["accession"],x["ordinal"])),"reciprocal_conservation")
    out.mkdir()
    datasets={"filings":filings,"position_witnesses":rows,"ordinal_rejections":rejects,"filing_rejections":whole,"bounded_census":census,"bounded_lineage_vs_selected_index":list(lins.values()),"issuer_source_diagnostic":issuer,"reporter_source_diagnostic":reporter,"source_review_candidates":candidates,"prior_selected_meta":prior_meta,"prior_comparator_rejections":prior_rejects,"current_literal_comparisons":comparisons,"prior_only_literal_diagnostics":prior_only}
    output={k:s.output(out/(k+".jsonl.gz"),v) for k,v in datasets.items()}
    hold_counts=Counter(x["primary_source_screen_hold"] for x in rows if x["primary_source_screen_hold"])
    need(sum(hold_counts.values())+len(candidates)==len(rows),"hold_conservation")
    per={}
    for q in qs:
        a=q["accession"];rs=[x for x in rows if x["accession"]==a];cs=[x for x in comparisons if x["accession"]==a];per[a]={"reported":q["reported_rows"],"initial_us_ec_ns":q["us_ec_ns_rows"],"materialized":len(rs),"economic_verified":sum(x["source_economic_tuple_verified"] for x in rs),"preliminary_candidates":sum(x["preliminary_US_equity_source_review_candidate"] for x in rs),"hold_counts":dict(Counter(x["primary_source_screen_hold"] for x in rs if x["primary_source_screen_hold"])),"lineage_screen":lins[a]["source_lineage_screen_pass"],"comparator_status":dict(Counter(x["comparison_state"] for x in cs))}
    receipt=dict(schema="ownership-current-october-source-comparator-scope41-v1",main=MAIN,registry=REGISTRY,parent=PARENT,lease=LEASE,source_shard_sha256=s.SHARD,ledger_git=a40.LEDGER[0],ledger_sha256=a40.LEDGER[1],market_comparator_git=a40.MARKET[0],market_comparator_generation=GEN,market_comparator_source_revision=INC,live_manifest_sha256=LIVE,selected_index_pins=a40.INDEX_PINS,roster_sha256=ROSTER,census_roster_sha256=CENSUS,prior_roster_sha256=PRIOR,scope_filings=30,reported_rows=den,initial_US_EC_NS_rows=4425,materialized_rows=len(rows),economic_tuple_verified_rows=sum(x["source_economic_tuple_verified"] for x in rows),preliminary_US_equity_source_review_candidates=len(candidates),held_or_rejected=den-len(candidates),source_screen_hold_counts=dict(hold_counts),ordinal_rejections=len(rejects),filing_rejections=len(whole),bounded_census_records=len(census),bounded_lineage_screen_pass_filings=sum(x["source_lineage_screen_pass"] for x in lins.values()),prior_exact_selected_cache_filings=len(prior_meta),prior_exact_selected_cache_rows=sum(x["prior_selected_rows"] for x in prior_meta),prior_comparator_reject_filings=len(prior_rejects),current_literal_comparison_states=dict(Counter(x["comparison_state"] for x in comparisons)),prior_only_literal_diagnostic_rows=len(prior_only),alias_observations=dict(Counter(x["alias_observation"] for x in comparisons if x["alias_observation"])),reciprocal_proposed_source_rows=len(d),per_accession=per,output_pins=output,helper_pins=HELPERS,remaining_new_normalized_files_outside_scope=276,canonical_admitted=0,canonical_eligible_denominator=None,limitations=["US EC/NS is reported source classification, not canonical classification or identity","Current exact raw and normalized rows; prior selected cache tied to both revisions and retained normalized cache, not prior raw","Cache differences are literal source-comparator diagnostics only, not new/removed/changed ownership events or trade dates","No prior raw acceptance timestamp, prior country/payoff/title, canonical security/entity mapping, canonical overlap or QA inferred","Bounded eight-registrant census not global amendment completeness"])
    (out/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
    return receipt

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--input",type=Path,required=True);p.add_argument("--output",type=Path,required=True);p.add_argument("--shard",type=Path)
    a=p.parse_args();r=build(a.input,a.output,a.shard);print(json.dumps({k:v for k,v in r.items() if k not in ("per_accession","output_pins")},sort_keys=True))
