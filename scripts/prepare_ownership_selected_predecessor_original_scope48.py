#!/usr/bin/env python3
"""#75 scope48: original source parity for stale selected July vs latest Oct funds.
Private, read-only inputs; literal cross-period observations never position events.
"""
import argparse,collections,gzip,json,hashlib,tarfile
from datetime import datetime
from pathlib import Path
from xml.etree import ElementTree as ET
from decimal import Decimal
import prepare_ownership_dec29_original_october_scope47 as previous
from prepare_ownership_dec29_original_october_scope47 import w,s,f,eq

MAIN="bd10b4d7f3c49802578bc91b79818fafb7e97119"
REGISTRY="91c802a4215e35ad7ae70f23bd135992a75288af"
PARENT="2b53f65f16b52c067bc2c43395fa2c465e62af19"
LEASE=[8189661012,8189661665]
LEDGER=previous.LEDGER
INDEX=previous.INDEX_PIN
OCT_PINS={
 "receipt.json":"223bf71622d87f52e3650b57307cb283c7213e3908d0c7a63e41e96120bc5d65",
 "roster.json":"03b38699a7675c61fc44d9505d3b03324320a0dbadaf6e2f35ddd59753daa360",
 "filings.jsonl.gz":"1b7aac6a4b9da6d272a6bb4a18220f9d39bef3e7d02807de523bd57459770337",
 "position_witnesses.jsonl.gz":"d9151d0ee3fe5222b4d98906616740c33f736f0fdb915e71f1a3d6b90a37a510"}
HELPERS=dict(previous.HELPERS,**{"prepare_ownership_dec29_original_october_scope47.py":"7adc5da0c6f407a7c3dfc32ef5e15898a75457d3"})
SHARDS={
 "23a0688235cff9c1e879035cfdee2658c1d3dcbe71848dd2e1d8484ccba943d4":(16,1435),
 "ce889a4efe61ccae68eedb40fa5d7212942d10a01d69a202c9cf2b33fdb78b30":(16,3206),
 "17496ca8e4c1a189c2ffa3732ecfdb10c5f7169acd46697b247f1ded68749185":(6,1765),
 "20cdb723df2020d3ba27adf618a4fbf96d8c949b40ca09f557187c7da4a779e7":(1,178)}
ROSTER_SHA="a2e8065b857965095c63c4b42e775f58a94866274744364130cdf89e47ccc595"
JULY="2026-07-31"
OCT="2026-10-31"
need=s.need
def rows_gz(b):return [s.load(x) for x in gzip.decompress(b).splitlines()]
def acceptance(meta,no):
    old=no.get("accepted_at")
    instant=datetime.fromisoformat(meta["accepted_at"])
    need(instant.tzinfo is not None and instant.utcoffset() is not None,"acceptance_timezone")
    day=instant.astimezone(w.NY).date().isoformat()
    need(meta["knowledge_date"]==max(day,meta["public_filing_date"]),"knowledge_cutoff")
    if old is None:return "source_acceptance_recovered_normalized_null",day
    try:v=datetime.fromisoformat(old)
    except (ValueError,TypeError):return "normalized_acceptance_conflict_held",day
    return ("normalized_acceptance_already_exact" if v.tzinfo is not None and v==instant else "normalized_acceptance_conflict_held"),day

def source_rows(q,r,rawb,normb,selb):
    a=q["accession"];x=q["index_entry"]
    need(r==q["archive_entry"] and r["status"]=="archived" and r["form"]=="NPORT-P" and r["release_asset_sha256"] in SHARDS,"archive_entry")
    need(s.pin(rawb)==q["raw_pin"] and s.pin(normb)==q["normalized_pin"] and s.pin(selb)==q["selected_pin"],"exact_member_pins")
    need(w.git(normb)==q["normalized_git_blob"] and w.git(selb)==q["selected_git_blob"],"exact_tree_pins")
    raw=gzip.decompress(rawb)
    need(len(rawb)==r["archive_bytes"] and len(raw)==r["raw_bytes"] and w.h(raw)==r["sha256"],"raw_ledger_checksum")
    need(r["normalized_files"]==[q["normalized_path"].removeprefix("CapitalSignal/data/")],"archive_normalized_pointer")
    no=s.load(gzip.decompress(normb));sel=s.load(selb)
    need(no==sel,"selected_normalized_document_conflict")
    # This pinned legacy selected schema predates reported_position_count and
    # accepted_at. Do not inject either field or treat index cache count as
    # filed count: require exact cache shape, then direct original XML scope.
    need(set(no)=={"accession","filing_date","form","fund_id","fund_name","holdings","identity_basis","registrant_cik","registrant_name","report_date","series_id","source","total_assets_reported"},"exact_legacy_selected_schema")
    need((no["accession"],no["form"],no["source"],no["series_id"],no["fund_id"],no["registrant_cik"],no["report_date"],len(no["holdings"]),no["filing_date"],no["identity_basis"])==(a,r["form"],r["source"],q["series_id"],q["series_id"],q["cik"],JULY,q["source_rows"],x["filing_date"],"sec_series_id"),"cache_metadata")
    need((x["accession"],x["registrant_cik"],x["series_id"],x["fund_name"],x["report_date"],x["holdings_count"],x["source"])==(a,q["cik"],q["series_id"],no["fund_name"],JULY,q["source_rows"],r["source"]),"selected_index_exact")
    meta,nodes=w.originals(raw,r)
    need((meta["portfolio_date"],meta["public_filing_date"],meta["series_id"],meta["registrant_id"],meta["reporter_id"],meta["reporter_name"])==(JULY,x["filing_date"],q["series_id"],"cik:"+q["cik"],"series:"+q["series_id"],no["fund_name"]),"original_identity_date")
    status,day=acceptance(meta,no)
    nodes=s.strict_fund(raw,meta,nodes,r,q["source_rows"])
    need(w.number(no["total_assets_reported"])==w.number(meta["total_assets_reported_usd"]),"fund_assets")
    meta.update(acceptance_status=status,accepted_local_date=day,normalized_accepted_at=no.get("accepted_at"),normalized_pin=q["normalized_pin"],selected_pin=q["selected_pin"],compressed_member_pin=q["raw_pin"],legacy_normalized_position_count_absent=True,legacy_normalized_acceptance_field_absent=True,source_reported_denominator=len(nodes),paired_october_accession=q["october_accession"],canonical_eligible=False,same_period_September_eligible=False,first_public_disclosure=None,latest_position_specific_update=None,effective_date=None,trade_date=None)
    cc=collections.Counter(w.direct(n,"cusip") for n in nodes)
    rows=[];reject=[]
    for i,(node,cache) in enumerate(zip(nodes,no["holdings"]),1):
        try:
            row=s.tuple_witness(node,cache,"fund")
            c=row["cusip_reported_literal"];row.update(investment_country=w.direct(node,"invCountry"),source_cusip_occurrences_in_filing=cc[c])
            hold=eq.row_holds(row,cc[c],status!="normalized_acceptance_conflict_held")
        except (ValueError,ArithmeticError,KeyError,TypeError) as e:
            reject.append(dict(accession=a,ordinal=i,reason=str(e),canonical_eligible=False,source_ordinal_xml_sha256=w.h(ET.tostring(node,encoding="utf-8")),normalized_ordinal_sha256=w.h(f.stable(cache))));continue
        row.update(accession=a,ordinal=i,source_reporter_id=meta["reporter_id"],source_registrant_id=meta["registrant_id"],family="fund",form="NPORT-P",portfolio_date=JULY,public_filing_date=meta["public_filing_date"],accepted_at=meta["accepted_at"],knowledge_date=meta["knowledge_date"],acceptance_status=status,source_uri=r["source"],source_sha256=r["sha256"],normalized_git_blob=q["normalized_git_blob"],selected_git_blob=q["selected_git_blob"],primary_source_screen_hold=hold,preliminary_US_equity_source_review_candidate=hold is None,first_public_disclosure=None,latest_position_specific_update=None,effective_date=None,trade_date=None,position_event=None,original_position_disclosure_observed=meta["public_filing_date"],canonical_eligible=False,same_period_September_eligible=False)
        rows.append(row)
    need(len(rows)+len(reject)==q["source_rows"],"ordinal_conservation")
    return meta,rows,reject

def eligible_literal(r):
    return (r["asset_category"]=="EC" and r["quantity_unit"]=="NS" and
        w.cusip_valid(r["cusip_reported_literal"] or "") and r["cusip_reported_literal"]!="000000000" and
        w.number(r["quantity"],True) is not None and w.number(r["quantity"],True)>0 and
        w.number(r["value_usd"],True) is not None and w.number(r["value_usd"],True)>0)
def signature(r):
    fields=("accession","ordinal","portfolio_date","public_filing_date","accepted_at","knowledge_date","source_reporter_id","source_registrant_id","cusip_reported_literal","isin_reported","all_reported_isins","issuer","position_title","issuer_lei","investment_country","asset_category","quantity_unit","payoff_profile","reported_native_currency","quantity","value_usd","pct_nav_reported","source_economic_tuple_verified","source_identity_tuple_verified","source_tuple_issues","source_ordinal_xml_sha256","normalized_ordinal_sha256","source_sha256","primary_source_screen_hold")
    return {k:r.get(k) for k in fields}
def compare_pair(old_meta,new_meta,old,new):
    need((old_meta["portfolio_date"],new_meta["portfolio_date"],old_meta["form"],new_meta["form"])==(JULY,OCT,"NPORT-P","NPORT-P"),"two_original_distinct_periods")
    need(old_meta["reporter_id"]==new_meta["reporter_id"] and old_meta["registrant_id"]==new_meta["registrant_id"],"series_registrant_scope")
    need(datetime.fromisoformat(old_meta["accepted_at"])<datetime.fromisoformat(new_meta["accepted_at"]) and old_meta["public_filing_date"]<new_meta["public_filing_date"],"ordered_source_dates")
    def keyed(rs,m):
        z=collections.defaultdict(list)
        for r in rs:
            need((r["accession"],r["portfolio_date"],r["source_reporter_id"],r["source_registrant_id"])==(m["accession"],m["portfolio_date"],m["reporter_id"],m["registrant_id"]),"row_pair_scope")
            if eligible_literal(r):z[r["cusip_reported_literal"]].append(r)
        return z
    x=keyed(old,old_meta);y=keyed(new,new_meta);out=[]
    for key in sorted(set(x)|set(y)):
        a=x.get(key,[]);b=y.get(key,[])
        status="common_literal_review";changes=[];reason=[]
        if len(a)>1 or len(b)>1:status="duplicate_literal_scope_held";reason.append("multiple_positions_same_literal")
        elif not a:status="october_only_literal_observation";reason.append("cross_period_presence_not_position_addition")
        elif not b:status="july_only_literal_observation";reason.append("cross_period_presence_not_position_removal")
        else:
            p,q=a[0],b[0]
            changes=[k for k in ("issuer","position_title","issuer_lei","isin_reported","all_reported_isins","reported_native_currency","investment_country","payoff_profile") if p.get(k)!=q.get(k)]
            if not all(z["source_identity_tuple_verified"] and z["source_economic_tuple_verified"] for z in (p,q)):
                reason.append("one_or_both_original_cache_tuple_held")
            if any(z.get("source_cusip_occurrences_in_filing")!=1 for z in (p,q)):reason.append("nonunique_literal_in_full_filing")
            if changes:reason.append("source_literal_attributes_changed_no_mapping_inference")
            if reason:status="common_literal_identity_or_scope_held"
        out.append(dict(series_id=old_meta["series_id"],registrant_id=old_meta["registrant_id"],source_cusip_literal=key,status=status,source_attribute_changes=changes,review_reasons=reason,july=[signature(r) for r in a],october=[signature(r) for r in b],canonical_eligible=False,position_event=None,first_public_disclosure=None,latest_position_specific_update=None,effective_date=None,trade_date=None,canonical_security_id=None,quantity_delta=None,value_delta=None))
    need(sum(len(r["july"]) for r in out)==sum(map(len,x.values())) and sum(len(r["october"]) for r in out)==sum(map(len,y.values())),"cross_period_literal_conservation")
    class_meta=dict(series_id=old_meta["series_id"],registrant_id=old_meta["registrant_id"],july_accession=old_meta["accession"],october_accession=new_meta["accession"],july_classes=old_meta["series_share_class_ids"],october_classes=new_meta["series_share_class_ids"],literal_classes_only_in_july=sorted(set(old_meta["series_share_class_ids"])-set(new_meta["series_share_class_ids"])),literal_classes_only_in_october=sorted(set(new_meta["series_share_class_ids"])-set(old_meta["series_share_class_ids"])),class_position_allocation=None,canonical_eligible=False)
    return out,class_meta

def build(inp,out,shards=None):
    need(not out.exists(),"immutable_output_exists")
    for fn,h in HELPERS.items():need(w.git((Path(__file__).parent/fn).read_bytes())==h,"helper_pin:"+fn)
    rb=(inp/"roster.json").read_bytes();need(w.h(rb)==ROSTER_SHA,"roster_pin")
    roster=s.load(rb)
    need(len(roster)==39==len({q["accession"] for q in roster})==len({q["october_accession"] for q in roster}) and sum(q["source_rows"] for q in roster)==6584 and sum(q["october_reported_rows"] for q in roster)==6632,"scope_denominator")
    ledger=s.load(gzip.decompress(previous.pinned(inp/"latest-ledger.gz",LEDGER)))
    need(len(ledger)==198133 and sum(r["status"]=="archived" for r in ledger.values())==197963,"ledger_denominator")
    indexes=s.load(previous.pinned(inp/"index.json",INDEX))["funds"];need(len(indexes)==14317,"selected_index_denominator")
    octb={k:(inp/"october"/k).read_bytes() for k in OCT_PINS}
    need(all(w.h(v)==OCT_PINS[k] for k,v in octb.items()),"prior_exact_pin")
    octrec=s.load(octb["receipt.json"]);need(octrec["positions_materialized"]==6726 and octrec["filings_materialized"]==40 and octrec["canonical_admitted"]==0,"prior_scope")
    octmeta={r["accession"]:r for r in rows_gz(octb["filings.jsonl.gz"])}
    octrows=collections.defaultdict(list)
    for r in rows_gz(octb["position_witnesses.jsonl.gz"]):octrows[r["accession"]].append(r)
    need(len(octmeta)==40 and sum(map(len,octrows.values()))==6726,"prior_materialization_conservation")
    groups=collections.defaultdict(list)
    for q in roster:
        x=[r for r in indexes if r.get("series_id")==q["series_id"] or r.get("fund_id")==q["series_id"]]
        need(len(x)==1 and x[0]==q["index_entry"],"exact_current_selected_index")
        a=q["october_accession"];m=octmeta[a];cmp=m["selected_index_comparator"]
        need(cmp["state"]=="older_selected_period" and cmp["accession"]==q["accession"] and cmp["report_date"]==JULY and cmp["holdings_count"]==q["source_rows"],"october_pinned_predecessor")
        need(m["source_reported_denominator"]==len(octrows[a])==q["october_reported_rows"],"paired_october_denominator")
        groups[q["archive_entry"]["release_asset_sha256"]].append(q)
    need({h:(len(rs),sum(q["source_rows"] for q in rs)) for h,rs in groups.items()}==SHARDS,"exact_shard_cohort")
    if shards:
        for h,rs in groups.items():
            p=shards/(h+".tar")
            with p.open("rb") as stream:need(hashlib.file_digest(stream,"sha256").hexdigest()==h,"retained_shard_hash")
            with tarfile.open(p,"r:") as t:
                members=collections.Counter(x.name for x in t.getmembers())
                for q in rs:
                    name=q["archive_entry"]["raw_file"]
                    need(members[name]==1 and t.getmember(name).isfile() and t.extractfile(name).read()==(inp/"raw"/(q["accession"]+".txt.gz")).read_bytes(),"retained_member_exact")
    ms=[];allrows=[];reject=[];whole=[];pairs=[];classes=[];paired_holds=[]
    for q in roster:
        a=q["accession"];o=q["october_accession"]
        try:m,rs,rj=source_rows(q,ledger[a],(inp/"raw"/(a+".txt.gz")).read_bytes(),(inp/"funds"/(a+".json.gz")).read_bytes(),(inp/"selected"/q["index_entry"]["file"]).read_bytes())
        except (ValueError,ArithmeticError,KeyError,TypeError,ET.ParseError) as e:
            whole.append(dict(accession=a,reported_rows=q["source_rows"],reason=str(e),canonical_eligible=False))
            paired_holds.append(dict(july_accession=a,october_accession=o,reason="whole_filing_rejected",canonical_eligible=False));continue
        ms.append(m);allrows.extend(rs);reject.extend(rj)
        if rj:
            paired_holds.append(dict(july_accession=a,october_accession=o,reason="prior_ordinals_rejected",canonical_eligible=False));continue
        try:pp,cc=compare_pair(m,octmeta[o],rs,octrows[o])
        except (ValueError,ArithmeticError,KeyError,TypeError) as e:
            paired_holds.append(dict(july_accession=a,october_accession=o,reason=str(e),canonical_eligible=False));continue
        pairs.extend(pp);classes.append(cc)
    need(len(ms)+len(whole)==39 and len(allrows)+len(reject)+sum(q["reported_rows"] for q in whole)==6584 and len(classes)+len(paired_holds)==39,"global_conservation")
    need(len({(r["accession"],r["ordinal"]) for r in allrows+reject})==len(allrows)+len(reject),"source_ordinal_unique")
    need(all(not r["canonical_eligible"] and all(r[k] is None for k in ("first_public_disclosure","latest_position_specific_update","effective_date","trade_date","position_event")) for r in allrows+pairs),"temporal_and_canonical_guard")
    strict=[r for r in allrows if r["preliminary_US_equity_source_review_candidate"]]
    issuer=[r for r in strict if r["cusip_reported_literal"] in s.PILOTS]
    # Two local orientations; each exact same accessions/ordinals, prior source only.
    issuer=sorted(issuer,key=lambda r:(r["cusip_reported_literal"],r["source_reporter_id"],r["accession"],r["ordinal"]))
    reporter=sorted(issuer,key=lambda r:(r["source_reporter_id"],r["cusip_reported_literal"],r["accession"],r["ordinal"]))
    need(sorted(issuer,key=lambda r:(r["accession"],r["ordinal"]))==sorted(reporter,key=lambda r:(r["accession"],r["ordinal"])),"reciprocal_conservation")
    exceptions=[r for r in pairs if r["status"]=="common_literal_identity_or_scope_held" or r["status"]=="duplicate_literal_scope_held"]
    source_name_changes=[r for r in exceptions if "issuer" in r["source_attribute_changes"]]
    name_same_isin=sum(len(r["july"])==len(r["october"])==1 and w.isin_valid(r["july"][0]["isin_reported"] or "") and r["july"][0]["isin_reported"]==r["october"][0]["isin_reported"] for r in source_name_changes)
    name_same_lei=sum(len(r["july"])==len(r["october"])==1 and bool(r["july"][0]["issuer_lei"]) and r["july"][0]["issuer_lei"]==r["october"][0]["issuer_lei"] for r in source_name_changes)
    name_same_valid_lei=sum(len(r["july"])==len(r["october"])==1 and w.lei_valid(r["july"][0]["issuer_lei"] or "") and r["july"][0]["issuer_lei"]==r["october"][0]["issuer_lei"] for r in source_name_changes)
    source_tuple_exceptions=[r for r in allrows if not r["source_identity_tuple_verified"] or not r["source_economic_tuple_verified"]]
    clock_matrix=collections.Counter((m["public_filing_date"],m["accepted_local_date"]) for m in ms)
    holds=collections.Counter(r["primary_source_screen_hold"] for r in allrows if r["primary_source_screen_hold"])
    need(len(strict)+sum(holds.values())==len(allrows),"review_screen_conservation")
    outputs={"filings":ms,"position_witnesses":allrows,"ordinal_rejections":reject,"filing_rejections":whole,"cross_period_literal_witnesses":pairs,"cross_period_identity_exceptions":exceptions,"source_name_change_witnesses":source_name_changes,"source_tuple_exceptions":source_tuple_exceptions,"series_class_rosters":classes,"pair_holds":paired_holds,"strict_source_review_candidates":strict,"issuer_pilot_diagnostic":issuer,"reporter_pilot_diagnostic":reporter}
    out.mkdir()
    pins={k:s.output(out/(k+".jsonl.gz"),v) for k,v in outputs.items()}
    receipt=dict(schema="ownership-selected-predecessor-original-scope48-v1",main=MAIN,registry=REGISTRY,parent=PARENT,lease=LEASE,ledger_pin=s.pin((inp/"latest-ledger.gz").read_bytes()),index_pin=s.pin((inp/"index.json").read_bytes()),roster_pin=s.pin(rb),prior_input_pins={k:s.pin(v) for k,v in octb.items()},source_shards=SHARDS,helper_pins=HELPERS,prior_filing_denominator=39,prior_filings_materialized=len(ms),prior_position_denominator=6584,prior_positions_materialized=len(allrows),ordinal_rejections=len(reject),filing_rejections=len(whole),reported_rows_in_filing_rejections=sum(q["reported_rows"] for q in whole),economic_tuples_verified=sum(r["source_economic_tuple_verified"] for r in allrows),identity_tuples_verified=sum(r["source_identity_tuple_verified"] for r in allrows),legacy_normalized_count_field_absent=sum(m["legacy_normalized_position_count_absent"] for m in ms),legacy_normalized_acceptance_field_absent=sum(m["legacy_normalized_acceptance_field_absent"] for m in ms),source_isin_recoveries=sum(r["isin_attribute_recovery"] for r in allrows),source_currency_recoveries=sum(bool(r.get("conditional_currency_recovered")) for r in allrows),source_tuple_exception_rows=len(source_tuple_exceptions),source_tuple_issue_counts=dict(collections.Counter(i for r in allrows for i in r["source_tuple_issues"])),official_day_acceptance_day_counts=[dict(official_day=k[0],acceptance_day=k[1],count=v) for k,v in sorted(clock_matrix.items())],acceptance_status_counts=dict(collections.Counter(m["acceptance_status"] for m in ms)),acceptance_local_date_counts=dict(collections.Counter(m["accepted_local_date"] for m in ms)),strict_review_rows=len(strict),prior_held_or_rejected=6584-len(strict),primary_hold_counts=dict(holds),october_paired_source_denominator=6632,october_unpaired_source_denominator=94,paired_series=len(classes),held_pairs=len(paired_holds),changed_class_rosters=sum(bool(r["literal_classes_only_in_july"] or r["literal_classes_only_in_october"]) for r in classes),literal_pair_status_counts=dict(collections.Counter(r["status"] for r in pairs)),literal_observation_counts=dict(july=sum(len(r["july"]) for r in pairs),october=sum(len(r["october"]) for r in pairs)),source_name_change_pairs=len(source_name_changes),source_name_change_same_valid_isin=name_same_isin,source_name_change_same_nonempty_lei=name_same_lei,source_name_change_same_valid_lei=name_same_valid_lei,source_name_change_same_invalid_lei=name_same_lei-name_same_valid_lei,distinct_name_change_cusips=len({r["source_cusip_literal"] for r in source_name_changes}),source_attribute_change_counts=dict(collections.Counter(k for r in pairs for k in r["source_attribute_changes"])),reciprocal_pilot_rows=len(issuer),pilot_counts=dict(collections.Counter(s.PILOTS[r["cusip_reported_literal"]] for r in issuer)),canonical_admitted=0,september_same_period_rows=0,approved_canonical_denominator=None,output_pins=pins,limitations=["Current selected July comparator only, not full historical acceptance; October original witnesses pinned from scope47, not re-extracted.","Cross-period valid positive EC/NS CUSIP literal observations are not canonical identity matches or position events; all derived dates and deltas null.","Both filings are different portfolio dates and original NPORT-P; preserve distinct class rosters and source dates; no alias, security, share-class or economic parent inference.","Preliminary US screen and pilot reciprocal are local only; global lineage and #75 admission and independent QA/host gates pending."])
    (out/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
    return receipt
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--input",type=Path,required=True);p.add_argument("--output",type=Path,required=True);p.add_argument("--shards",type=Path)
    a=p.parse_args();print(json.dumps(build(a.input,a.output,a.shards),sort_keys=True))
