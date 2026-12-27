#!/usr/bin/env python3
"""Prepare a bounded four-date retained NPORT original witness, never admission.

Requires the sealed preceding private checkpoint and three pre-existing retained
raw tar assets. March witnesses are reused nonadditively; no acquisition.
"""
import argparse
from collections import Counter, defaultdict
from decimal import Decimal
import gzip, hashlib, json, re, tarfile, tempfile
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET
import prepare_ownership_retained_four_date_checkpoint as prev
import prepare_ownership_retained_checkpoint_2217 as b
import prepare_ownership_retained_checkpoint_0822 as p82
from prepare_ownership_march_disposition_handoff import canonical

CIK="0000810902"
DATES=prev.DATES
PRIOR_MANIFEST="8248b0cc4b015ad2ebfaa9b9de5344d390099e84ee0e81c00cb85b967186cb48"
PRIOR_RECEIPT="3870f4a33bafba0608b50a011d766608a6deddb616498c7e9e76e98233b857fa"
SCOPE="70564cb16584a44d9228fdf74f11de72e2e95c9f6fa4a05d02751c3c7e64ab63"
CURRENT_MAIN="0faf51cb3f6098caf87f77cc4335f70e607d405d"
SHARDS={
"8a71cd466ae4f40e8a7a64078aa4be47d796459009e6243fc8074e8903d68cd5":"2025-12-31",
"47f2f9a4c311c61cc18bb3cd6941f556a3ee9b20d4e1819482346a51fc5a4c6a":"2026-06-30",
"41e415e710d35dbb45a9efc2da75ec2865ae3f8204725402ca52701617358297":"2026-09-30",
prev.SHARD:"2026-03-31"}
NULLS=("first_public_disclosure","latest_position_specific_update","effective_date","trade_date","position_event")
need=b.need

def jsonl(path):
    with gzip.open(path,"rt") as f:return [b.parse(line) for line in f]

def verify_prior(prior):
    mp=prior/"manifest.json"
    need(b.file_sha(mp)==PRIOR_MANIFEST,"prior_manifest_pin")
    manifest=b.parse(mp.read_bytes())
    need(len(manifest)==139,"prior_manifest_cardinality")
    for name,fp in manifest.items():
        p=prior/name
        need(p.is_file() and p.stat().st_size==fp["size"] and b.file_sha(p)==fp["sha256"],"prior_manifest_member:"+name)
    need(b.file_sha(prior/"stage/receipt.json")==PRIOR_RECEIPT,"prior_receipt_pin")
    for name in ("prepare_ownership_retained_four_date_checkpoint.py",*prev.DEP_PINS):
        need(b.file_sha(Path(__file__).with_name(name))==manifest["scripts/"+name]["sha256"],"dependency_pin:"+name)
    receipt=b.parse((prior/"stage/receipt.json").read_bytes())
    need(all(b.file_sha(prior/"stage"/n)==h for n,h in receipt["payload_sha256"].items()),"prior_payload_pin")
    return receipt

def scope_from_ledger(prior):
    inp=prior/"input"
    after=b.ledger(inp/"after.gz",prev.NEW)
    archived=sum(r["status"]=="archived" for r in after.values())
    scope={a:r for a,r in after.items() if r["cik"]==CIK and r["form"] in {"NPORT-P","NPORT-P/A"} and "2025-12-31"<=r["filing_date"]<="2026-12-27"}
    need(archived==191734 and len(scope)==28 and b.sha(json.dumps(sorted(scope),separators=(",",":")).encode())==SCOPE,"archive_scope_pin")
    need(Counter(r["release_asset_sha256"] for r in scope.values())=={s:7 for s in SHARDS},"shard_scope")
    sealed=b.parse((inp/"scope.json").read_bytes())
    need(all(r==sealed[a] and r["status"]=="archived" and r["form"]=="NPORT-P" and r["accession"]==a for a,r in scope.items()),"scope_lineage_or_record_changed")
    return scope

def check_rows(a,m,rr,cache):
    j=b.parse(gzip.decompress(cache))
    need(m["accession"]==a and m["registrant_id"]=="cik:"+CIK and m["family"]=="fund" and m["form"]=="NPORT-P","filing_scope")
    need(re.fullmatch(r"S\d{9}",m.get("series_id") or "") and m["reporter_id"]=="series:"+m["series_id"],"series_literal")
    need(m["amendment_number"] is None and m["amendment_type"] is None and not m["canonical_eligible"],"original_only")
    need(m["portfolio_date"]==j["report_date"] and m["public_filing_date"]==j["filing_date"] and m["series_id"]==j["series_id"],"filing_normalized_scope")
    need(b.git(cache)==m["normalized_git_blob"] and b.sha(cache)==m["normalized_sha256"],"filing_normalized_hash")
    need(len(rr)==len(j["holdings"])==m["source_position_count"],"ordinal_denominator")
    for i,(r,c) in enumerate(zip(rr,j["holdings"]),1):
        need(r["accession"]==a and r["ordinal"]==i and r["reporter_id_candidate"]==m["reporter_id"] and r["portfolio_date"]==m["portfolio_date"] and r["accepted_at"]==m["accepted_at"] and r["public_filing_date"]==m["public_filing_date"],"row_scope")
        need(r["source_sha256"]==m["source_sha256"] and r["normalized_git_blob"]==m["normalized_git_blob"] and r["normalized_ordinal_sha256"]==b.sha(canonical(c)) and re.fullmatch(r"[0-9a-f]{64}",r["raw_source_ordinal_xml_sha256"]),"row_fingerprint")
        need(not r["canonical_eligible"] and all(k in r and r[k] is None for k in NULLS),"no_inferred_dates_or_events")
        need(r["disposition"]==("held" if r["holds"] else "source_witness_candidate"),"row_hold_disposition")

def literal_key(row):
    # No CUSIP/ISIN coalescing across identifier namespaces, no fund-name join,
    # no lot netting. Preserve asset, unit, payoff and denomination dimensions.
    if not row.get("security_id_candidate"):return None
    return tuple(row.get(k) for k in ("security_id_candidate","asset_category","quantity_unit","payoff_profile","source_denomination_currency"))

def presence(census,filings,rows):
    series=defaultdict(dict)
    for a,m in sorted(census.items()):
        key=m["reporter_id_candidate"];d=m["portfolio_date"]
        need(d not in series[key],"competing_series_period")
        series[key][d]=a
    need(len(series)==7 and all(set(x)==set(DATES) for x in series.values()),"series_four_date_scope")
    result=[]
    for key,by_date in sorted(series.items()):
        obs=defaultdict(lambda:defaultdict(list))
        for date,a in by_date.items():
            for r in rows.get(a,[]):
                k=literal_key(r)
                if k is not None:
                    obs[k][date].append({z:r[z] for z in ("accession","ordinal","quantity","value_usd","holds","source_sha256","raw_source_ordinal_xml_sha256","normalized_ordinal_sha256")})
        for k,periods in sorted(obs.items(),key=lambda z:str(z[0])):
            dates=[]
            for d in DATES:
                a=by_date[d];rr=periods.get(d,[]);m=filings.get(a)
                # Missing original, contested whole filing or unresolved identifiers
                # are not absence evidence. Even a verified absence is not removal.
                if m is None:status="source_original_held_or_rejected"
                elif rr:status="reported_literal_present_held" if len(rr)>1 or any(x["holds"] for x in rr) else "reported_literal_present"
                elif m["whole_filing_holds"] or any(literal_key(r) is None for r in rows[a]):status="not_observed_identity_or_scope_incomplete"
                else:status="not_observed_in_this_retained_original"
                dates.append({"portfolio_date":d,"filing_accession":a,"disposition":status,"observations":rr})
            result.append({"reporter_id_candidate":key,"reported_literal_scope":list(k),"dates":dates,"canonical_eligible":False,"economic_or_trade_inference":None})
    return result

def build(prior,shards,out):
    verify_prior(prior);scope=scope_from_ledger(prior);inp=prior/"input"
    with patch.object(b,"ROOT",prev.ROOT):trees=b.lane_trees(inp)
    cache={};census={};fil={};rows={};groups=[];rejected=[];shard_pins={}
    for a,r in sorted(scope.items()):
        data,pin,m=prev.checked_cache(inp,trees,r)
        need(m["portfolio_date"]==SHARDS[r["release_asset_sha256"]],"cache_shard_portfolio")
        cache[a]=(data,pin);census[a]=m
    old={a for a,r in scope.items() if r["release_asset_sha256"]==prev.SHARD}
    prior_fil={x["accession"]:x for x in jsonl(prior/"stage/filings.jsonl.gz") if x["accession"] in old}
    prior_rows={}
    for p in sorted((prior/"stage").glob("rows-*.jsonl.gz")):
        rr=jsonl(p)
        if rr and rr[0]["accession"] in old:
            a=rr[0]["accession"];need(a not in prior_rows and all(r["accession"]==a for r in rr),"prior_partition");prior_rows[a]=rr
    need(set(prior_fil)==set(prior_rows)==old and len(old)==7,"prior_march_scope")
    for a in sorted(old):
        m,rr=prior_fil[a],prior_rows[a]
        need(m["source_sha256"]==scope[a]["sha256"] and m["shard_sha256"]==prev.SHARD,"prior_raw_pin")
        check_rows(a,m,rr,cache[a][0]);fil[a]=m;rows[a]=rr
    for sha,date in sorted(SHARDS.items()):
        if sha==prev.SHARD:continue
        p=shards/(sha+".tar");need(b.file_sha(p)==sha,"raw_shard_pin");shard_pins[sha]=p.stat().st_size
        with tarfile.open(p,"r:") as t,patch.multiple(b,SHARD=sha,originals=prev.strict_originals,apply_holds=p82.scoped_holds):
            counts=Counter(m.name for m in t.getmembers())
            for a,r in sorted(scope.items()):
                if r["release_asset_sha256"]!=sha:continue
                member=t.getmember(r["raw_file"]);need(member.isfile() and counts[member.name]==1 and member.size==r["archive_bytes"] and r["raw_bytes"]<=100_000_000,"raw_member_bounds")
                comp=t.extractfile(member).read();need(len(comp)==member.size,"compressed_length")
                raw=gzip.decompress(comp);data,pin=cache[a]
                need(len(raw)==r["raw_bytes"] and b.sha(raw)==r["sha256"],"raw_member_hash")
                try:
                    m,rr,gs=b.make_filing(r,raw,comp,data,pin)
                    need(m["portfolio_date"]==date and m["reporter_id"]==census[a]["reporter_id_candidate"],"source_series_period")
                    check_rows(a,m,rr,data)
                    # Reopen exact primary XML independently of row preparation.
                    root=prev.primary_xml(raw,"NPORT-P")
                    nodes=[n for n in root.iter() if prev.local(n) in {"invstorsec","investmentorsecurity"}]
                    need(len(nodes)==len(rr),"raw_readback_ordinals")
                    for row,node in zip(rr,nodes):
                        need(b.sha(ET.tostring(node,encoding="utf-8"))==row["raw_source_ordinal_xml_sha256"],"raw_ordinal_readback")
                        if row.get("value_usd") is not None:
                            v=prev.exactly(node,"valusd").text;need(Decimal(v)==Decimal(row["value_usd"]),"raw_value_readback")
                        if row.get("quantity") is not None:
                            q=prev.exactly(node,"balance").text;need(Decimal(q)==Decimal(row["quantity"]),"raw_quantity_readback")
                except (ValueError,ArithmeticError) as ex:
                    rejected.append({"accession":a,"reason":str(ex),"cache_position_count":census[a]["cache_position_count"],"source_sha256":r["sha256"],"normalized_git_blob":pin});continue
                fil[a]=m;rows[a]=rr;groups.extend(dict(g,accession=a) for g in gs)
    need(set(fil)|{x["accession"] for x in rejected}==set(scope) and len(fil)+len(rejected)==28,"filing_conservation")
    held=[];counts=Counter();reasons=Counter();periods=Counter()
    for i,a in enumerate(sorted(fil),1):
        m=fil[a];rr=rows[a];kind="prior_nonadditive" if a in old else "new_original"
        b.write_jsonl(out/f"rows-{i:02d}.jsonl.gz",rr)
        counts[kind+"_filings"]+=1
        for r in rr:
            counts[kind+"_ordinals"]+=1;counts[kind+"_"+r["disposition"]]+=1;periods[(m["portfolio_date"],r["disposition"])]+=1;reasons.update(r["holds"])
            if r["holds"]:held.append({k:r[k] for k in ("accession","ordinal","holds","source_sha256","normalized_git_blob","normalized_ordinal_sha256","raw_source_ordinal_xml_sha256")})
    need(sum(counts[k+"_ordinals"] for k in ("new_original","prior_nonadditive"))==sum(len(rr) for rr in rows.values()) and len(held)==sum(counts[k+"_held"] for k in ("new_original","prior_nonadditive")),"row_conservation")
    pres=presence(census,fil,rows);observed=[(x["accession"],x["ordinal"]) for p in pres for d in p["dates"] for x in d["observations"]]
    expected={(a,r["ordinal"]) for a,v in rows.items() for r in v if literal_key(r) is not None}
    need(len(observed)==len(set(observed)) and set(observed)==expected,"presence_ordinal_conservation")
    for name,items in (("filings",[dict(fil[a],source_materialization="prior_nonadditive" if a in old else "new_original") for a in sorted(fil)]),("cache-scope",[census[a] for a in sorted(census)]),("rejected-filings",rejected),("held-ordinals",held),("new-repeated-groups",groups),("four-date-fund-presence",pres)):
        b.write_jsonl(out/(name+".jsonl.gz"),items)
    receipt={"schema":"retained-fund-four-date-source-witness-v1","current_main":CURRENT_MAIN,"retained_source_revision":prev.SOURCE,"archive_ledger_pin":prev.NEW,"scope_sha256":SCOPE,"prior_manifest_sha256":PRIOR_MANIFEST,"prior_receipt_sha256":PRIOR_RECEIPT,"new_tar_sha256_and_bytes":shard_pins,"scope_filings":28,"new_claimed_originals":21,"prior_nonadditive_originals":7,"rejected_filings":len(rejected),"rejected_cache_ordinals":sum(x["cache_position_count"] for x in rejected),"counts":dict(counts),"hold_reason_occurrences":dict(reasons),"series_scope":7,"presence_literal_scopes":len(pres),"presence_ordinal_join":len(observed),"presence_slot_dispositions":dict(Counter(d["disposition"] for p in pres for d in p["dates"])),"periods":[{"date":d,"filings":sum(m["portfolio_date"]==d for m in fil.values()),"candidate":periods[d,"source_witness_candidate"],"held":periods[d,"held"]} for d in DATES],"canonical_admitted":0,"canonical_eligible":0,"payload_sha256":{p.name:b.file_sha(p) for p in sorted(out.iterdir())},"limitations":["Seven March original partitions are prior verified nonadditive witnesses. Other 21 original filings were previously cache-only in this cohort.","Retained source literal IDs are not master security/entity resolution. Presence is not position event, first public disclosure, latest position update, trade, or effective date. No inferred absence if identity is incomplete.","No amendment lineage or global completeness; exact retained original only."] }
    (out/"receipt.json").write_bytes(b.enc(receipt));return receipt

def prepare(prior,shards,out):
    need(not out.exists(),"immutable_output_exists");out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as t:
        stage=Path(t)/"stage";stage.mkdir();r=build(prior,shards,stage);stage.rename(out);return r

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("prior",type=Path);p.add_argument("shards",type=Path);p.add_argument("output",type=Path);a=p.parse_args();print(json.dumps(prepare(a.prior,a.shards,a.output),sort_keys=True,indent=2))
