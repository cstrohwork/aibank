#!/usr/bin/env python3
"""Private current September 13F new-holdings overlap / restatement inspection.

Raw amendment SGML and normalized cache are verified by pinned existing source
witnesses. Original normalized rows are exact retained objects, not raw original
witnesses. No canonical positions, admission, or position-disclosure date
resolution is implied. New-holdings overlaps always hold, even if equal.
"""
import argparse
from collections import Counter,defaultdict
import gzip,hashlib,json,tarfile
from pathlib import Path
from unittest.mock import patch

import prepare_ownership_current_september_firm_scope11 as s
from prepare_ownership_current_october_missing_selected_scope12 import portable_jsonl
import prepare_ownership_current_october_fund_handoff as h
b=s.b
need=b.need
MAIN="ccb4a15709ea69964526e54271a70a4b8347cbab"
LEDGER=s.LEDGER
CURRENT_LEDGER="2dad121e5f3ad0c252db1fdd50edcf9908cf4e4f"
SHARD=s.SHARD
PERIOD="2026-09-30"
FIRM_TREE="c1374732b3bb459a13a85fff27211a95f9975bd9"
SELECTED_TREE="f5ae78f796d2ea3025ec4b5b0107a53e2d17b264"
SCOPE={
 "0001599623":("0001420506-26-002477","0001420506-26-002888","RESTATEMENT",115,115,
    "bb41b811b831e40255bc9ecd91ab701300642661","75b6b6e1863191c3d847d88da54700f5537e0312","994e511592e4d8ea0110d8ef9a6e5ae0186c97c1"),
 "0001439805":("0001439805-26-000007","0001439805-26-000008","NEW HOLDINGS",305,308,
    "5edde9d59055701b4f95a5058f86c840338e823c","789992b4aab9c314a90bdf1b289fb8c6c97eec30","58dccf05451e6fdcfba49dba046732ebacfa3f34")}
HELPERS={"prepare_ownership_current_september_firm_scope11.py":"a2fe55ca0a12f39f5d06d6eef26ebca8fd8910e6",
 "prepare_ownership_retained_partners_four_date_amendments.py":"59b57df7aeff2c3a3a1713a601a7f53d871616a3",
 "prepare_ownership_retained_checkpoint_2217.py":"95b5df70098e25ba3f24d7f7992f679e18e83f96",
 "prepare_ownership_retained_checkpoint_0500.py":"380407ee4347bb2b68c326f8d276674e848bc9f6",
 "prepare_ownership_retained_checkpoint_0822.py":"36e5b4ec344b2bd63b2778294e880a194b9e43c9",
 "prepare_ownership_retained_four_date_checkpoint.py":"fab79535511b33d2939bfba5dee22699e76adb24",
 "prepare_ownership_march_raw_witness.py":"409f71b4b74059a6dd49e96700feffa69851b464",
 "prepare_ownership_current_october_missing_selected_scope12.py":"ddfca26338d97e7970d729c557fef37ba57767ad",
 "prepare_ownership_current_october_fund_handoff.py":"013c918351273fbc8d64aea5d1570c3c5ca52065",
 "prepare_ownership_october_fund_scoped_handoffs.py":"649798cb7f473dd3d3b8a7fb6354ed2c620bd02a"}

def literal_key(row):
    """Exact normalized literal, not full instrument/share-class/role identity."""
    return tuple(row.get(k) for k in ("cusip","class","share_type","put_call"))

def buckets(rows):
    m=defaultdict(list)
    for idx,r in enumerate(rows,1):m[literal_key(r)].append((idx,r))
    return m

def classify(before,after,kind):
    need(kind in ("RESTATEMENT","NEW HOLDINGS"),"amendment_kind")
    A,B=buckets(before),buckets(after)
    events=[]
    for key in sorted(set(A)|set(B),key=str):
        x,y=A.get(key,[]),B.get(key,[])
        if (not isinstance(key[0],str) or not key[0] or len(x)>1 or len(y)>1):
            state="ambiguous_literal_key"
        elif kind=="NEW HOLDINGS":
            state="additive_literal_overlap_hold" if x and y else ("original_literal_retained" if x else "new_literal_reported")
        elif x and y:
            state="unchanged_normalized_literal" if x[0][1]==y[0][1] else "changed_normalized_literal"
        else:
            state="original_literal_absent_from_restatement" if x else "new_literal_in_restatement"
        events.append({"literal_key":list(key),"original_ordinals":[i for i,_ in x],"amendment_ordinals":[i for i,_ in y],
                       "comparison_status":state,"canonical_eligible":False,"position_event":None,
                       "first_public_disclosure":None,"latest_position_specific_update":None,"effective_date":None,"trade_date":None,
                       "hold_reasons":["current_ledger_unverified","raw_original_not_retained_in_scope",
                                       "full_position_role_identity_unverified"]+(["additive_overlap_never_sum_or_replace"] if state=="additive_literal_overlap_hold" else [])})
    need(sorted(i for e in events for i in e["original_ordinals"])==list(range(1,len(before)+1)) and
         sorted(i for e in events for i in e["amendment_ordinals"])==list(range(1,len(after)+1)),"comparison_ordinal_conservation")
    return events

def selected_witness(before,after,selected,kind):
    need(selected["accession"]==after["accession"] and selected["source"]==after["source"] and
         selected["report_date"]==before["report_date"]==after["report_date"]==PERIOD and
         selected["amendment_review_required"] is False,"selected_scope")
    roster=[after["source"]] if kind=="RESTATEMENT" else [before["source"],after["source"]]
    expected=after["holdings"] if kind=="RESTATEMENT" else before["holdings"]+after["holdings"]
    need(selected["source_filings"]==roster and selected["holdings"]==expected,"selected_literal_ordinals")
    return len(expected)

def prepare(inp,shards,out):
    need(not out.exists(),"immutable_output_exists")
    for k,v in HELPERS.items():need(b.git((Path(__file__).parent/k).read_bytes())==v,"helper_pin:"+k)
    ledger=b.ledger(inp/"last-readable-ledger.gz",LEDGER)
    context={a:r for a,r in ledger.items() if r.get("cik") in SCOPE and r.get("form","").startswith("13F") and r.get("filing_date","")>=PERIOD}
    need(set(context)=={a for v in SCOPE.values() for a in v[:2]},"older_context_exact")
    shard=shards/(SHARD+".tar")
    need(b.file_sha(shard)==SHARD,"shard_pin")
    catalog_rows=b.parse(gzip.decompress(s.exact(inp/"catalog.json.gz",s.CATALOG)))
    catalog={x[1]:x for x in catalog_rows if x[0]=="security"}
    need(len(catalog)==sum(x[0]=="security" for x in catalog_rows) and all(catalog[k][-1]==v for k,v in h.PILOTS.items()),"catalog_pin_scope")
    s.exact(inp/"market-manifest.json",s.MARKET_MANIFEST)
    out.mkdir(parents=True)
    results=[];total=Counter();pilot=[];all_events=[];older=[];raw_rows=[]
    with tarfile.open(shard,"r:") as tar:
        member_counts=Counter(m.name for m in tar.getmembers())
        for cik,(oa,aa,kind,on,an,op,ap,sp) in sorted(SCOPE.items()):
            o,a=context[oa],context[aa]
            need(o["form"]=="13F-HR" and a["form"]=="13F-HR/A" and o["cik"]==a["cik"]==cik and o["filing_date"]<a["filing_date"] and
                 all(r["status"]=="archived" and r["normalized_files"]==[f"history/normalized/13f/{r['accession']}.json.gz"] for r in (o,a)),"older_ledger_scope")
            ob=s.exact(inp/"13f"/(oa+".json.gz"),op);ab=s.exact(inp/"13f"/(aa+".json.gz"),ap)
            old=b.parse(gzip.decompress(ob));new=b.parse(gzip.decompress(ab));sel=b.parse(s.exact(inp/"selected"/(cik+"-"+PERIOD+".json"),sp))
            need(old["accession"]==oa and new["accession"]==aa and old["cik"]==new["cik"]==cik and old["source"]==o["source"] and
                 old["filing_date"]==o["filing_date"] and len(old["holdings"])==on and len(new["holdings"])==an and
                 new["amendment_type"]==kind and not old["amendment_type"],"cache_lineage_scope")
            need(a["release_asset_sha256"]==SHARD and member_counts[a["raw_file"]]==1,"amendment_member_scope")
            m=tar.getmember(a["raw_file"]);need(m.isfile() and m.size==a["archive_bytes"] and a["raw_bytes"]<=100_000_000,"member_bounds")
            comp=tar.extractfile(m).read();raw=gzip.decompress(comp)
            with patch.multiple(b,SHARD=SHARD,originals=s.strict_originals_scoped,apply_holds=s.p82.scoped_holds):
                meta,rows,groups=b.make_filing(a,raw,comp,ab,ap)
            need(meta["amendment_type"]==kind and meta["amendment_number"]=="1" and len(rows)==an and
                 not meta["whole_filing_holds"] and all(r["disposition"]=="source_witness_candidate" for r in rows),"amendment_source_gate")
            selected_count=selected_witness(old,new,sel,kind)
            events=classify(old["holdings"],new["holdings"],kind)
            for e in events:
                e.update(reporter_id="cik:"+cik,portfolio_date=PERIOD,original_accession=oa,amendment_accession=aa,
                         original_cache_public_filing_date=old["filing_date"],original_accepted_at=None,
                         amendment_public_filing_date=meta["public_filing_date"],amendment_accepted_at=meta["accepted_at"],
                         original_raw_observed=False,current_lineage_verified=False)
                # No normalization of identifier/class when forming the literal key.
                sid="cusip:"+str(e["literal_key"][0])
                e["retained_catalog_security_key_observed"]=sid in catalog
                if sid in h.PILOTS:pilot.append(dict(e,pilot_ticker=h.PILOTS[sid]))
            for i,r in enumerate(old["holdings"],1):older.append({"accession":oa,"original_ordinal":i,"reporter_id":"cik:"+cik,
                    "portfolio_date":PERIOD,"normalized_cache_filing_date":old["filing_date"],"accepted_at":None,
                    "raw_source_witness":False,"original_raw_sha256_from_older_ledger_not_reverified":o["sha256"],
                    "normalized_git_blob":op,"normalized_ordinal_sha256":b.sha(b.canonical(r)),"literal":r,
                    "canonical_eligible":False,"first_public_disclosure":None,"latest_position_specific_update":None,
                    "effective_date":None,"trade_date":None})
            for r in rows:r.update(canonical_eligible=False,admission_status="held_current_lineage_and_raw_original_unverified")
            raw_rows.extend(rows);all_events.extend(events)
            c=Counter(e["comparison_status"] for e in events);total.update(c)
            total.update(original_normalized_rows=on,amendment_raw_rows=an,selected_rows=selected_count,
                         held_source_ordinals=on+an,source_row_rejects=0)
            (out/(aa+".raw.txt.gz")).write_bytes(comp)
            results.append({"cik":cik,"original_accession":oa,"amendment_accession":aa,"amendment_type":kind,
                            "original_cache_count":on,"amendment_raw_count":an,"selected_count":selected_count,
                            "original_normalized":h.pin(ob),"amendment_normalized":h.pin(ab),
                            "selected_snapshot":h.pin((inp/"selected"/(cik+"-"+PERIOD+".json")).read_bytes()),
                            "original_raw_available":False,"original_raw_sha256_older_ledger":o["sha256"],
                            "amendment_raw":h.pin(raw),"amendment_compressed":h.pin(comp),"raw_member":a["raw_file"],
                            "amendment_source_metadata":meta,"event_comparison_counts":dict(c),"canonical_admitted":0})
    need(total["original_normalized_rows"]==420 and total["amendment_raw_rows"]==423 and total["selected_rows"]==728 and
         total["held_source_ordinals"]==843,"actual_scope_denominator")
    need(len(older)==420 and len(raw_rows)==423,"source_output_conservation")
    issuer=sorted(pilot,key=lambda e:(e["pilot_ticker"],e["reporter_id"],str(e["literal_key"])))
    reporter=sorted(pilot,key=lambda e:(e["reporter_id"],e["pilot_ticker"],str(e["literal_key"])))
    need(sorted(map(h.stable,issuer))==sorted(map(h.stable,reporter)),"reciprocal_review_equality")
    pins={}
    for name,ls in (("original_cache_rows",older),("amendment_raw_rows",raw_rows),("literal_comparisons",all_events),
                    ("issuer_pilot_review",issuer),("reporter_pilot_review",reporter)):
        pins[name]=portable_jsonl(out/(name+".jsonl.gz"),ls)
    receipt={"status":"private_source_only_current_september_amendment_overlap_not_canonical","main":MAIN,
             "current_ledger_expected":CURRENT_LEDGER,"current_ledger_verified":False,"older_ledger":h.pin((inp/"last-readable-ledger.gz").read_bytes()),
             "current_normalized_firm_tree":FIRM_TREE,"current_selected_13f_tree":SELECTED_TREE,"scope":results,"totals":dict(total),
             "source_shard_sha256":SHARD,"source_shard_bytes":shard.stat().st_size,"helper_pins":HELPERS,"output_pins":pins,
             "pilot_comparison_groups":len(pilot),"pilot_source_ordinals":sum(len(e["original_ordinals"])+len(e["amendment_ordinals"]) for e in pilot),
             "canonical_admitted":0,"approved_market_denominator":None,
             "limitations":["The original cache lacks raw acceptance and full role fields; no first/latest position disclosure dates or event promotion.",
                           "NEW HOLDINGS additive overlap is a selected-snapshot ambiguity, not evidence of duplicate economic positions or removal. Keep both literal ordinals held.",
                           "RESTATEMENT normalized comparisons only; original raw and current ledger/role review mandatory before any release.",
                           "No effective/trade date inferred; reciprocal review pointers are nonproduction diagnostic only."]}
    (out/"receipt.json").write_bytes(h.stable(receipt)+b"\n")
    return receipt

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    for k in ("input","shards","output"):cli.add_argument("--"+k,type=Path,required=True)
    a=cli.parse_args();print(json.dumps(prepare(a.input,a.shards,a.output),sort_keys=True))
