#!/usr/bin/env python3
"""Rebase six actual newly selected September N-PORT filings against the exact
retained raw archive, original normalized cache, new selected-cache and predecessor.
Private source review, never canonical or serving admission."""
import argparse
from collections import Counter
import gzip,json,tarfile
from pathlib import Path
from xml.etree import ElementTree as ET
import prepare_ownership_current_october_incumbent_catalog_scope42 as c42
import prepare_ownership_current_october_source_comparator_scope41 as c41
import prepare_ownership_current_october_equity_scope40 as c40
import prepare_ownership_current_dec28_intake_scope39 as s
import prepare_ownership_march_raw_witness as w
import prepare_ownership_current_october_fund_handoff as f
MAIN="c3838378a7292d0dc7cbce213b89cb015b2cbbbb"
PRE="f0cdd94e3e48e10d1ab40624491aaa88a5f6aea0"
REGISTRY="4f7505a4f1f00024fb367b9cb803d58314078b6c"
PARENT="7829e3c28cf45291ad507359af8869e5820e7da6"
LEASE=[8182384541,8182384877,8182528153,8182528538]
SCOPE={"0001410368-26-120777","0001193125-26-475742","0001410368-26-120936","0001410368-26-120937","0000777535-26-000154","0000756913-26-000870"}
SHARDS={"a9d58a5d596454a3f141a41cd9e979c7f3a59c590045826fa8fe3cb27bd6b722","d616218581fbdecb0cfb2b9fd28528ec90c3abad2926fb151f94356905f09264"}
INDEX_PINS={"current":("7f8c7248c3a218b9f3438bb7ff9eac9580106ee5","e87c1a2c2ff10a43ad75a5a5de917234b563de343b058a45bb96ef99e1e5d07d"),"predecessor":c40.INDEX_PINS["current"],"incumbent":c40.INDEX_PINS["incumbent"]}
HELPERS=dict(c42.HELPERS,**{"prepare_ownership_current_october_incumbent_catalog_scope42.py":"fd1450684d04613bc1845ddcdc77293235a8e0b9"})
ROSTER="7313fc397457b9f9b56da8686f093bdea2428ca30b9612235db57cf1f9c0f95f"
CENSUS="3a93bb4270b7fc502ba1adcc5e7ce19de1a276a865274bb9c1e2d199dcdbf6a0"
LIVE="e354fc4be60b6b23caf57255ca5792da886715b4116b015de1ac1977421881ad"
need=s.need

def index_by_series(rows):
    need(len(rows)==14317,"index_denominator")
    out={}
    for r in rows:
        k=r["fund_id"];need(k not in out,"duplicate_fund_id");out[k]=r
    return out
def verify_transition(indexes):
    cur,pre,inc=(indexes[k] for k in ("current","predecessor","incumbent"))
    need(cur.keys()==pre.keys(),"index_roster_changed")
    delta=[(k,cur[k],pre[k]) for k in sorted(cur) if cur[k]!=pre[k]]
    need(len(delta)==14 and sum(c["report_date"]=="2026-10-31" for _,c,_ in delta)==8,"selection_delta_denominator")
    sept={c["accession"] for _,c,p in delta if c["report_date"]=="2026-09-30"}
    need(sept==SCOPE and sum(c["holdings_count"] for _,c,p in delta if c["accession"] in SCOPE)==4009,"sept_selection_delta_scope")
    for k,c,p in delta:
        need(c["report_date"]>p["report_date"],"not_newer_selected_period")
        if c["accession"] in SCOPE:
            need(p==inc.get(k) and c["fund_id"]==c["series_id"]==p["fund_id"]==p["series_id"]==k and c["registrant_cik"]==p["registrant_cik"] and c["identity_basis"]==p["identity_basis"]=="sec_series_id","selected_series_transition_identity")
    return delta

def lineage(q,census,context_holds,indexes):
    same=[r for r in census if r["series_id"]==q["series_id"]]
    target=[r for r in same if r["report_date"]==q["portfolio_date"]]
    newer=[r for r in same if r["report_date"]>q["portfolio_date"]]
    states={k:c40.prior_index(list(v.values()),q) for k,v in indexes.items()}
    holds=[]
    if len(target)!=1 or target[0]["accession"]!=q["accession"] or target[0]["form"]!="NPORT-P":holds.append("bounded_same_period_original_conflict")
    if newer:holds.append("bounded_newer_source_period")
    if any(x["registrant_cik"]!=q["cik"] for x in same):holds.append("bounded_cross_registrant_identity")
    if any(h["cik"]==q["cik"] for h in context_holds):holds.append("bounded_unassigned_or_unverified_context")
    if states["current"]["state"]!="already_selected_exact_accession" or any(states[k]["state"]!="older_selected_period" for k in ("predecessor","incumbent")):holds.append("selected_index_transition_not_exact")
    return dict(accession=q["accession"],series_id=q["series_id"],registrant_cik=q["cik"],portfolio_date=q["portfolio_date"],bounded_matching_accessions=[r["accession"] for r in same],bounded_same_period_accessions=[r["accession"] for r in target],bounded_newer_period_accessions=[r["accession"] for r in newer],selected_indexes=states,source_lineage_screen_pass=not holds,holds=holds,scope="six exact registrants, all retained NPORT-P/NPORT-P/A filed >=2026-10-31; not global lineage or canonical proof")

def current_metadata(q,selected,rec,meta):
    keys=("accession","source","registrant_cik","series_id","fund_id","identity_basis","report_date","filing_date","fund_name","position_coverage")
    need(all(selected.get(k)==rec.get(k) for k in keys),"current_selected_index_file_metadata")
    need((selected["accession"],selected["registrant_cik"],selected["series_id"],selected["fund_id"],selected["report_date"],selected["filing_date"],selected["fund_name"])==(q["accession"],q["cik"],q["series_id"],q["series_id"],q["portfolio_date"],q["filing_date"],meta["reporter_name"]),"current_selected_source_identity")
    need(len(selected["holdings"])==selected["reported_position_count"]==rec["holdings_count"]==q["selected_rows"],"current_selected_denominator")
    need(w.number(selected["total_assets_reported"])==w.number(meta["total_assets_reported_usd"]),"current_selected_assets")
    # The exact newly retained selected file has the primary XML URL, unlike the
    # archived SGML blob URL. Treat both as observed provenance, not as equal bytes.
    return {k:selected.get(k) for k in keys+("retrieved_at","ingested_at","public_observed_at","public_observation_basis","reported_position_count")}

def selected_row_gate(row,selected):
    if not selected["source_economic_tuple_verified"]:return "current_selected_economic_tuple_hold"
    if not selected["source_identity_tuple_verified"]:return "current_selected_identity_tuple_hold"
    if any(row[k]!=selected[k] for k in ("cusip_reported_literal","isin_reported","quantity","value_usd","quantity_unit","issuer","asset_category","position_title","reported_native_currency","payoff_profile")):return "current_selected_raw_witness_conflict"
    return None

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
    cm=current_metadata(q,selected,rec,meta)
    need(len(nodes)==len(selected["holdings"])==q["selected_rows"],"three_way_ordinal_denominator")
    counts=Counter(w.direct(n,"cusip") for n in nodes)
    screen=sum(w.direct(n,"invCountry")=="US" and w.direct(n,"assetCat")=="EC" and w.direct(n,"units")=="NS" for n in nodes)
    meta.update(normalized_pin=s.pin(norm),current_selected_pin=s.pin(cur),compressed_member_pin=s.pin(comp),current_selected_metadata=cm,selected_source_uri=cm["source"],archived_source_uri=r["source"],bounded_lineage=lin,canonical_eligible=False,initial_US_EC_NS_screen_rows=screen,source_reported_denominator=len(nodes))
    rows=[];rejects=[];sv=[]
    for i,(node,cache,current) in enumerate(zip(nodes,no["holdings"],selected["holdings"]),1):
        try:
            row=s.tuple_witness(node,cache,"fund"); new=s.tuple_witness(node,current,"fund")
            row.update(investment_country=w.direct(node,"invCountry"),source_cusip_occurrences_in_filing=counts[row["cusip_reported_literal"]])
            src=c40.row_holds(row,counts[row["cusip_reported_literal"]],lin["source_lineage_screen_pass"])
            sel=selected_row_gate(row,new)
        except (ValueError,ArithmeticError,KeyError,TypeError) as e:
            rejects.append(dict(accession=q["accession"],ordinal=i,reason=str(e),canonical_eligible=False,source_ordinal_xml_sha256=w.h(ET.tostring(node,encoding="utf-8")),normalized_ordinal_sha256=w.h(f.stable(cache)),current_selected_ordinal_sha256=w.h(f.stable(current))))
            continue
        why=src or sel
        row.update(accession=q["accession"],ordinal=i,source_reporter_id=meta["reporter_id"],source_registrant_id=meta["registrant_id"],family="fund",form="NPORT-P",portfolio_date=q["portfolio_date"],public_filing_date=meta["public_filing_date"],accepted_at=meta["accepted_at"],knowledge_date=meta["knowledge_date"],source_uri=r["source"],source_sha256=r["sha256"],normalized_git_blob=q["normalized_pin"]["git_blob"],current_selected_git_blob=q["current_pin"]["git_blob"],current_selected_ordinal_sha256=new["normalized_ordinal_sha256"],current_selected_source_tuple_issues=new["source_tuple_issues"],current_selected_economic_tuple_verified=new["source_economic_tuple_verified"],current_selected_identity_tuple_verified=new["source_identity_tuple_verified"],current_selected_float_projection=new["cache_float_projection"],current_selected_cusip_literal=new["cusip_normalized_literal"],current_selected_gate=sel,archived_normalized_source_gate=src,primary_source_screen_hold=why,preliminary_US_equity_source_review_candidate=why is None,original_position_disclosure_observed=meta["public_filing_date"],first_public_disclosure=None,latest_position_specific_update=None,effective_date=None,trade_date=None,position_event=None,canonical_eligible=False,admission_holds=["canonical_generation_identity_lineage_overlap_and_independent_review_pending"])
        rows.append(row)
    need(len(rows)+len(rejects)==len(nodes),"ordinal_conservation")
    return meta,rows,rejects

def exact_prior(q,lin,ledger,indexes,inp):
    k=q["series_id"];rec=indexes["predecessor"][k];older=indexes["incumbent"][k]
    need(rec==older and lin["source_lineage_screen_pass"],"prior_selection_or_lineage_hold")
    a,fn=rec["accession"],rec["file"]
    need((a,fn)==(q["prior_accession"],q["prior_file"]) and Path(fn).name==fn and fn.endswith(".json"),"prior_roster_identity")
    data={x:(inp/"prior"/x/fn).read_bytes() for x in ("predecessor","incumbent")}
    data["normalized"]=(inp/"prior"/"normalized"/(a+".json.gz")).read_bytes()
    need(all(s.pin(v)==q["prior_"+x+"_pin"] for x,v in data.items()),"prior_file_pins")
    need(data["predecessor"]==data["incumbent"],"prior_cache_byte_disagreement")
    selected=s.load(data["predecessor"]);normal=s.load(gzip.decompress(data["normalized"]))
    need(selected==normal,"prior_normalized_cache_disagreement")
    lr=ledger[a]
    need(lr["status"]=="archived" and lr["normalized_files"]==[f"history/normalized/funds/{a}.json.gz"],"prior_ledger")
    keys=("accession","source","registrant_cik","series_id","fund_id","identity_basis","report_date","filing_date")
    need(all(selected.get(x)==rec.get(x) for x in keys),"prior_selection_metadata")
    need((selected["accession"],selected["source"],selected["registrant_cik"],selected["form"],selected["filing_date"])==(a,lr["source"],lr["cik"],lr["form"],lr["filing_date"]),"prior_ledger_identity")
    need(selected["form"] in ("NPORT-P","NPORT-P/A") and selected["report_date"]<q["portfolio_date"] and selected["report_date"]<=selected["filing_date"],"prior_period")
    need(len(selected["holdings"])==rec["holdings_count"] and selected.get("reported_position_count",len(selected["holdings"]))==rec["holdings_count"],"prior_denominator")
    m={x:rec.get(x) for x in keys}|dict(current_accession=q["accession"],prior_form=selected["form"],prior_source_revision=c42.INC,predecessor_revision=PRE,current_main_revision=MAIN,prior_raw_verified=False,prior_accepted_at=None,prior_cache_pins={x:s.pin(v) for x,v in data.items()},prior_selected_rows=len(selected["holdings"]))
    return m,selected["holdings"]

def bucket(key,prefix):
    h=w.h(key.encode("utf-8"));return prefix+"-"+h[0]+str(int(h[1],16)//4)+".json.gz"

def market_asset(path,manifest,kind,keys):
    """Validate exact retained manifest asset and route, parse only relevant keys."""
    b=path.read_bytes();d=manifest["assets"][path.name]
    need(len(b)==d["bytes"] and w.h(b)==d["sha256"],"incumbent_asset_pin:"+path.name)
    ix=3 if kind=="reporter" else 1;prefix="r" if kind=="reporter" else "s"
    selected=[];total=0
    for line in gzip.decompress(b).splitlines():
        if not line:continue
        r=s.load(line);total+=1
        need(isinstance(r,list) and len(r)==12 and r[0] in ("fund","firm") and isinstance(r[ix],str),"market_asset_schema")
        if r[ix] not in keys:continue
        need(bucket(r[ix],prefix)==path.name,"market_asset_route")
        need(type(r[8]) is int and r[8]>0 and r[11]==manifest["report_period"],"market_source_ordinal_period")
        selected.append(r)
    need(total==d["rows"],"incumbent_asset_denominator:"+path.name)
    return selected,dict(asset=path.name,kind=kind,bytes=len(b),sha256=w.h(b),manifest_rows=total,matched_key_rows=len(selected),retrieval_route="hosted_manifest_asset" if kind=="reporter" else "retained_release_asset",manifest_tag=manifest["tag"])

def source_market_state(row,matches,reporter_name):
    if not matches:return "source_ordinal_not_in_incumbent_reporter_asset",[]
    if len(matches)!=1:return "held_duplicate_incumbent_source_ordinal",["duplicate_source_ordinal"]
    m=matches[0];issues=[]
    for a,b,label in [(m[0],"fund","lane"),(m[1],row["security_id_candidate"],"security_literal"),(m[2],row["issuer"],"issuer_label"),(m[3],row["source_reporter_id"],"reporter_literal"),(m[4],reporter_name,"reporter_label"),(m[7],row["accession"],"accession"),(m[8],row["ordinal"],"ordinal"),(m[9],row["public_filing_date"],"public_filing_date"),(m[10],row["source_uri"],"archive_source_uri"),(m[11],row["portfolio_date"],"portfolio_date")]:
        if a!=b:issues.append(label)
    try:
        if w.number(m[5])!=w.number(row["quantity"],True):issues.append("shares")
        if w.number(m[6])!=w.number(row["value_usd"],True):issues.append("value_usd")
    except (ValueError,ArithmeticError,TypeError):issues.append("invalid_numeric")
    return ("source_ordinal_economic_or_literal_conflict" if issues else "exact_source_ordinal_economic_and_literal_match"),issues

def actual_market_compare(inp,live,catalog,qs,rows,candidates,filings):
    need(live["columns"]==["lane","security_id","issuer_name","reporter_id","reporter_name","shares","value_usd","accession","source_row","filing_date","source_url","report_period"],"market_columns")
    repkeys={"series:"+q["series_id"] for q in qs};seckeys={"cusip:"+r["cusip_reported_literal"] for r in candidates}
    groups={}
    for prefix,keys,kind in [("r",repkeys,"reporter"),("s",seckeys,"security")]:
        for k in keys:groups.setdefault((bucket(k,prefix),kind),set()).add(k)
    # Each asset is part of the immutable already published release. No live
    # query inferred from catalog counts; actual selected rows are retained.
    receipts=[];rr=[];sr=[]
    for (name,kind),keys in sorted(groups.items()):
        selected,pin=market_asset(inp/"market-assets"/name,live,kind,keys);receipts.append(pin)
        ix=3 if kind=="reporter" else 1
        for key in keys:
            entry=catalog.get((kind,key))
            for lane,col in (("firm",3),("fund",4)):
                count=sum(m[0]==lane and m[ix]==key for m in selected)
                need(count==(entry[col] if entry else 0),"market_catalog_asset_count:"+kind+":"+key+":"+lane)
        if kind=="reporter":rr+=selected
        else:sr+=selected
    repfund=[m for m in rr if m[0]=="fund"]
    byrep={}
    for m in repfund:byrep.setdefault((m[3],m[7],m[8]),[]).append(m)
    bysrc={(r["source_reporter_id"],r["accession"],r["ordinal"]):r for r in rows}
    need(len(bysrc)==len(rows),"market_source_key_duplicate")
    names={m["accession"]:m["reporter_name"] for m in filings}
    diagnostics=[];states={}
    for key,r in sorted(bysrc.items()):
        mm=byrep.get(key,[]);state,issues=source_market_state(r,mm,names[r["accession"]])
        states[key]=(state,mm)
        diagnostics.append(dict(accession=r["accession"],ordinal=r["ordinal"],source_reporter_id=r["source_reporter_id"],cusip_reported_literal=r["cusip_reported_literal"],source_security_id_candidate=r["security_id_candidate"],source_raw_ordinal_sha256=r["source_ordinal_xml_sha256"],source_review_candidate=r["preliminary_US_equity_source_review_candidate"],market_state=state,market_conflict_fields=issues,incumbent_source_ordinal_matches=len(mm),incumbent_market_row_fingerprints=[w.h(f.stable(m)) for m in mm],incumbent_market_rows=mm,canonical_eligible=False,position_event=None,trade_date=None,limitation="actual incumbent reporter asset, source ordinal comparison; not canonical/durable D1 or identity proof"))
    extras=[dict(incumbent_row=m,incumbent_row_sha256=w.h(f.stable(m)),state="incumbent_reporter_row_outside_exact_scoped_source_ordinals",canonical_eligible=False) for m in repfund if (m[3],m[7],m[8]) not in bysrc]
    # Full reporter vs security literal row multisets for each candidate source
    # ordinal. Distinguish no exact literal from duplicate/conflicting evidence.
    bysec={}
    for m in sr:
        if m[0]=="fund" and m[3] in repkeys:bysec.setdefault((m[1],m[3],m[7],m[8]),[]).append(m)
    reciprocal=[]
    for r in candidates:
        key=(r["source_reporter_id"],r["accession"],r["ordinal"]);sid="cusip:"+r["cusip_reported_literal"]
        rs,rm=states[key];sm=bysec.get((sid,*key),[])
        if len(rm)==len(sm)==1 and rm[0]==sm[0] and rs=="exact_source_ordinal_economic_and_literal_match":
            state="exact_reciprocal_existing_incumbent_market_row"
        elif not rm and not sm:state="source_ordinal_absent_in_both_exact_literal_assets"
        elif len(rm)==len(sm)==1 and rm[0]==sm[0]:state="reciprocal_same_market_row_but_source_conflict"
        else:state="reciprocal_ordinal_or_literal_conflict"
        reciprocal.append(dict(accession=r["accession"],ordinal=r["ordinal"],source_reporter_id=r["source_reporter_id"],source_security_literal=sid,reporter_market_state=rs,reciprocal_state=state,reporter_matches=len(rm),security_matches=len(sm),reporter_market_row_fingerprints=[w.h(f.stable(m)) for m in rm],security_market_row_fingerprints=[w.h(f.stable(m)) for m in sm],reporter_market_rows=rm,security_market_rows=sm,canonical_eligible=False,position_event=None,trade_date=None,limitation="exact current source row versus already published market comparator; do not duplicate, no canonical D1/admission inference"))
    need(len(diagnostics)==len(rows) and len(reciprocal)==len(candidates),"actual_market_conservation")
    return diagnostics,extras,reciprocal,receipts,dict(reporter_asset_count=sum(r["kind"]=="reporter" for r in receipts),security_asset_count=sum(r["kind"]=="security" for r in receipts),asset_bytes=sum(r["bytes"] for r in receipts),actual_incumbent_reporter_fund_rows=len(repfund),incumbent_reporter_rows_outside_scoped_source_ordinals=len(extras),source_ordinal_comparison_states=dict(Counter(r["market_state"] for r in diagnostics)),candidate_reciprocal_states=dict(Counter(r["reciprocal_state"] for r in reciprocal)),source_rows_compared=len(diagnostics),candidate_rows_compared=len(reciprocal),canonical_admitted=0)

def build(inp,out,shard_dir=None):
    need(not out.exists(),"immutable_output_exists")
    for fn,h in HELPERS.items():need(w.git((Path(__file__).parent/fn).read_bytes())==h,"helper_pin:"+fn)
    qs=c41.load_pinned_json(inp/"roster.json",ROSTER)
    need(len(qs)==6 and {q["accession"] for q in qs}==SCOPE and {q["release_asset_sha256"] for q in qs}==SHARDS and sum(q["selected_rows"] for q in qs)==4009,"roster_scope")
    ledger=s.load(gzip.decompress(c40.pinned(inp/"current-ledger.gz",c40.LEDGER)))
    need(len(ledger)==197381 and sum(r.get("status")=="archived" for r in ledger.values())==197210,"ledger_denominator")
    market=s.load(c40.pinned(inp/"market-manifest.json",c40.MARKET));live=c41.load_pinned_json(inp/"live-market-manifest.json",LIVE)
    need(market["build_fingerprint"]==live["build_fingerprint"]==c42.GEN and live["source_revision"]==c42.INC and live["report_period"]=="2026-09-30","incumbent_manifest")
    indexes={k:index_by_series(s.load(c40.pinned(inp/(k+"-selected-index.json"),v))["funds"]) for k,v in INDEX_PINS.items()}
    delta=verify_transition(indexes)
    ciks={q["cik"] for q in qs}
    expected={a for a,r in ledger.items() if r.get("cik") in ciks and r.get("filing_date","")>="2026-10-31" and r.get("form","").startswith("NPORT-P")}
    pins=c41.load_pinned_json(inp/"lineage-roster.json",CENSUS)
    need(len(ciks)==6 and len(expected)==len(pins)==156 and set(pins)==expected,"bounded_census")
    census=[];context_holds=[]
    for a in sorted(expected):
        r=ledger[a];need(r["status"]=="archived" and r["normalized_files"]==[f"history/normalized/funds/{a}.json.gz"],"context_ledger")
        b=(inp/"funds"/(a+".json.gz")).read_bytes();need(s.pin(b)==pins[a],"context_blob_pin")
        try:census.append(c40.normalized_metadata(b,r))
        except (ValueError,KeyError,TypeError) as e:context_holds.append(dict(accession=a,cik=r["cik"],form=r["form"],filing_date=r["filing_date"],reason=str(e),normalized_pin=s.pin(b)))
    need(len(census)+len(context_holds)==156,"context_conservation")
    lins={q["accession"]:lineage(q,census,context_holds,indexes) for q in qs}
    if shard_dir:
        for h in sorted(SHARDS):
            p=shard_dir/(h+".tar");need(w.h(p.read_bytes())==h,"shard_pin")
            with tarfile.open(p,"r:") as t:
                counts=Counter(x.name for x in t.getmembers())
                for q in qs:
                    if q["release_asset_sha256"]!=h:continue
                    a=q["accession"];name=ledger[a]["raw_file"];need(counts[name]==1,"shard_member_unique")
                    need((inp/"raw"/(a+".txt.gz")).read_bytes()==t.extractfile(name).read(),"shard_member_exact")
    catalog,catmeta=c42.read_catalog(inp/"catalog.json.gz",live)
    rows=[];rejects=[];whole=[];filings=[];prior_meta=[];prior_rejects=[];comparisons=[];prior_only=[]
    for q in qs:
        a=q["accession"];r=ledger[a];k=q["series_id"];rec=indexes["current"][k]
        need((r["cik"],r["form"],rec["accession"])==(q["cik"],q["form"],a),"roster_index_ledger")
        try:
            m,rr,rj=materialize(q,r,(inp/"raw"/(a+".txt.gz")).read_bytes(),(inp/"funds"/(a+".json.gz")).read_bytes(),(inp/"current"/rec["file"]).read_bytes(),rec,lins[a])
        except (ValueError,ArithmeticError,KeyError,TypeError,ET.ParseError) as e:
            whole.append(dict(accession=a,reported_rows=q["reported_rows"],selected_rows=q["selected_rows"],reason=str(e),canonical_eligible=False));continue
        filings.append(m);rows+=rr;rejects+=rj
        candidates=[x for x in rr if x["preliminary_US_equity_source_review_candidate"]]
        try:
            m,p=exact_prior(q,lins[a],ledger,indexes,inp)
            cs,po=c41.literal_comparison(candidates,p,m,{x["cusip_reported_literal"] for x in rr},not rj)
            prior_meta.append(m);comparisons+=cs;prior_only+=po
        except (ValueError,ArithmeticError,KeyError,TypeError) as e:prior_rejects.append(dict(accession=a,reason=str(e),candidate_rows=len(candidates),canonical_eligible=False))
    den=sum(q["reported_rows"] for q in qs)
    need(len(rows)+len(rejects)+sum(x["reported_rows"] for x in whole)==den and len(filings)+len(whole)==6,"ordinal_scope_conservation")
    need(len({(r["accession"],r["ordinal"]) for r in rows+rejects})==len(rows)+len(rejects),"ordinal_unique")
    candidates=[r for r in rows if r["preliminary_US_equity_source_review_candidate"]]
    need(len(comparisons)+sum(r["candidate_rows"] for r in prior_rejects)==len(candidates),"prior_comparator_conservation")
    catreport=[c42.reporter_observation(q,catalog) for q in qs];catsec=[c42.security_observation(r,catalog) for r in candidates]
    d=[{k:r[k] for k in ("accession","ordinal","source_reporter_id","cusip_reported_literal","quantity","value_usd","portfolio_date","public_filing_date","accepted_at","canonical_eligible")} for r in candidates]
    issuer=sorted(d,key=lambda r:(r["cusip_reported_literal"],r["source_reporter_id"],r["accession"],r["ordinal"]));reporter=sorted(d,key=lambda r:(r["source_reporter_id"],r["cusip_reported_literal"],r["accession"],r["ordinal"]))
    need(sorted(issuer,key=lambda r:(r["accession"],r["ordinal"]))==sorted(reporter,key=lambda r:(r["accession"],r["ordinal"])),"reciprocal_proposed_source_conservation")
    changed=[dict(fund_id=k,current=c,predecessor=p,scope="sept30_claimed" if c["accession"] in SCOPE else "oct31_deferred",canonical_eligible=False) for k,c,p in delta]
    holds=Counter(r["primary_source_screen_hold"] for r in rows if r["primary_source_screen_hold"])
    need(sum(holds.values())+len(candidates)==len(rows),"hold_conservation")
    market_rows,market_extra,market_reciprocal,market_asset_pins,market_evidence=actual_market_compare(inp,live,catalog,qs,rows,candidates,filings)
    out.mkdir()
    datasets=dict(incumbent_actual_source_ordinal_comparisons=market_rows,incumbent_extra_reporter_rows=market_extra,incumbent_actual_candidate_reciprocal=market_reciprocal,incumbent_market_asset_pins=market_asset_pins,selected_index_delta=changed,filings=filings,position_witnesses=rows,ordinal_rejections=rejects,filing_rejections=whole,bounded_census=census,bounded_context_holds=context_holds,bounded_lineage=list(lins.values()),prior_selected_meta=prior_meta,prior_comparator_rejections=prior_rejects,current_literal_comparisons=comparisons,prior_only_literal_diagnostics=prior_only,incumbent_reporter_catalog_diagnostics=catreport,incumbent_security_catalog_diagnostics=catsec,issuer_source_diagnostic=issuer,reporter_source_diagnostic=reporter,source_review_candidates=candidates)
    pinsout={k:s.output(out/(k+".jsonl.gz"),v) for k,v in datasets.items()}
    receipt=dict(schema="ownership-current-selected-rebase-scope43-v1",main=MAIN,predecessor=PRE,registry=REGISTRY,parent=PARENT,lease=LEASE,helper_pins=HELPERS,source_shards=sorted(SHARDS),ledger_pin=c40.LEDGER,index_pins=INDEX_PINS,roster_sha256=ROSTER,census_roster_sha256=CENSUS,live_manifest_sha256=LIVE,incumbent_catalog=catmeta,incumbent_actual_market_evidence=market_evidence,source_scope_filings=6,selected_index_record_denominator=14317,selected_index_delta_records=14,sept30_delta_records=6,oct31_deferred_records=8,selected_cache_rows=sum(q["selected_rows"] for q in qs),retained_normalized_rows=den,materialized_rows=len(rows),filing_rejects=len(whole),ordinal_rejects=len(rejects),initial_US_EC_NS_screen_rows=sum(m["initial_US_EC_NS_screen_rows"] for m in filings),archived_economic_tuple_verified_rows=sum(r["source_economic_tuple_verified"] for r in rows),selected_economic_tuple_verified_rows=sum(r["current_selected_economic_tuple_verified"] for r in rows),both_economic_tuple_verified_rows=sum(r["source_economic_tuple_verified"] and r["current_selected_economic_tuple_verified"] for r in rows),selected_identity_tuple_verified_rows=sum(r["current_selected_identity_tuple_verified"] for r in rows),current_selected_gate_counts=dict(Counter(r["current_selected_gate"] or "pass" for r in rows)),candidate_rows=len(candidates),held_or_rejected_rows=den-len(candidates),source_hold_counts=dict(holds),bounded_census_records=156,bounded_census_verified=len(census),bounded_context_holds=len(context_holds),bounded_lineage_screen_pass_filings=sum(v["source_lineage_screen_pass"] for v in lins.values()),prior_exact_selected_cache_filings=len(prior_meta),prior_exact_selected_cache_rows=sum(m["prior_selected_rows"] for m in prior_meta),prior_comparator_reject_filings=len(prior_rejects),current_literal_comparison_states=dict(Counter(r["comparison_state"] for r in comparisons)),prior_only_literal_diagnostics=len(prior_only),reporter_catalog_states=dict(Counter(r["catalog_state"] for r in catreport)),security_catalog_states=dict(Counter(r["catalog_state"] for r in catsec)),reciprocal_proposed_source_rows=len(d),canonical_admitted=0,canonical_eligible_denominator=None,output_pins=pinsout,limitations=["current selected cache source URL distinct from retained archive URL; raw archive independently verified, current selected cache compared ordinal-by-ordinal, not primary XML retrieval","source-only US EC/NS classification; no inferred ownership events, canonical identity, first/last position disclosure, effective or trade dates","prior selected cache exact comparison not prior original raw","bounded registrant census, not global amendment lineage","manifest-bound actual hosted reporter and retained security asset reciprocal comparisons are published market comparator only, not canonical D1 or identity resolution"])
    (out/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
    return receipt
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--input",type=Path,required=True);p.add_argument("--output",type=Path,required=True);p.add_argument("--shard-dir",type=Path)
    a=p.parse_args();r=build(a.input,a.output,a.shard_dir);print(json.dumps({k:v for k,v in r.items() if k!="output_pins"},sort_keys=True))
