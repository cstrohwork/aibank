#!/usr/bin/env python3
"""Private, bounded supplemental source-native identifier evidence; no database or network.
Consumes exact retained witness packages and archive shards; does not change SEC normalizer,
canonical keys, or the original hold. Outputs only a private ordinal-level supplement.
"""
import argparse, collections, gzip, hashlib, importlib.util, io, json, re, tarfile, tempfile, zipfile
from decimal import Decimal
from pathlib import Path

PINS = {
    "prior": "4cc8f577efef563b84e9fd8aea02683bca1d39a34b104b01058aef4cdd10fed1",
    "new": "4aeac1825d29c813e753d44f0172ed62e6937c16112fd88891ee6d569f351e9e",
}
LEDGER_SHA = "ea7a5e4824d2bd7caa1f3cbbe413f8b6c0da6195e532345c87bc056e7cb7ac4d"
LEDGER_GIT = "79b6c1437ba3578cc71103d4c84fe8e63418389b"
PARSER_SHA = "011008749784cb56b5491b001283cfc2ccec6275cb14b72a6c0581dc55ed1680"
OLDER = "0001566307-26-000015"
MARCH = "2026-03-31"
EXPECTED = 14257
def h(b): return hashlib.sha256(b).hexdigest()
def filehash(p):
    with p.open("rb") as f: return hashlib.file_digest(f,"sha256").hexdigest()
def git(b): return hashlib.sha1(f"blob {len(b)}\0".encode()+b).hexdigest()
def enc(x): return (json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False)+"\n").encode()
def req(test, reason):
    if not test: raise ValueError(reason)
def local(n): return n.tag.rsplit("}",1)[-1].lower()
def cins_valid(v):
    # CINS is a *distinct reported namespace*, with the CUSIP-family check digit.
    if not re.fullmatch(r"[A-Z][A-Z0-9]{7}[0-9]",v): return False
    total=0
    for i,c in enumerate(v[:8]):
        x=(int(c) if c.isdigit() else ord(c)-55)*(1+i%2)
        total+=x//10+x%10
    return (10-total%10)%10==int(v[-1])
def direct_ids(node):
    """Capture only direct position identifiers; never derivative/underlying children."""
    result=[]
    for container in node:
        if local(container)!="identifiers": continue
        for ident in container:
            kind=local(ident); attr=ident.get("value"); body=(ident.text or "").strip()
            desc=ident.get("otherDesc")
            value=(attr or body or "").strip()
            conflict=bool(attr and body and attr.strip()!=body)
            status="reported_unresolved"
            if conflict: status="attribute_text_conflict"
            elif not value: status="empty_identifier"
            elif kind=="other" and (desc or "").strip().upper()=="CINS":
                status="valid_reported_cins" if cins_valid(value) else "invalid_reported_cins"
            elif kind=="ticker" or (kind=="other" and (desc or "").strip().upper()=="TICKER"):
                status="local_ticker_unresolved"
            elif kind=="other": status="source_specific_namespace_unresolved"
            elif kind=="isin": status="prior_native_isin_hold"
            else: status="unrecognized_direct_namespace"
            result.append({"element":kind,"description":desc,"value_attribute":attr,
                "literal_text":body or None,"literal_value":value or None,"status":status})
    return result
def disposition(ids, old, raw_category):
    # Only a single, explicit, valid reported CINS, in an otherwise unheld common-equity
    # source line, may become an additional source-native witness. Not a canonical key.
    candidates=[x["literal_value"] for x in ids if x["status"]=="valid_reported_cins"]
    unresolved_reasons=set(old["holds"])-{"unresolved_security_identifier"}
    if (len(candidates)==1 and len(ids)==1 and not unresolved_reasons and raw_category=="EC"
        and old.get("quantity_unit")=="NS" and old.get("payoff_profile")=="Long"
        and old.get("reporter_id_candidate") and old.get("quantity") is not None
        and Decimal(old["quantity"])>0):
        return "cins_source_evidence_candidate_only",candidates[0]
    return "original_hold_retained",None
def collision_groups(records):
    """Literal equality does not establish equivalent instruments or holders.
    Preserve descriptor+element+literal and all reported source ordinals.
    The group is diagnostic only; internal identifiers are NOT globally unique.
    """
    groups=collections.defaultdict(dict)
    for r in records:
        for i in r["native_id_evidence"]:
            if not i["literal_value"]: continue
            k=(i["element"],i["description"] or "",i["literal_value"])
            groups[k][(r["accession"],r["ordinal"])]={
                "accession":r["accession"],"ordinal":r["ordinal"],
                "registrant_id":r["registrant_id"],"reporter_id_candidate":r["reporter_id_candidate"],
                "asset_category":r["asset_category"],"source_sha256":r["source_sha256"]}
    out=[];counts=collections.Counter()
    for (element,description,literal), members in sorted(groups.items()):
        vals=sorted(members.values(),key=lambda x:(x["accession"],x["ordinal"]))
        if len(vals)<2: continue
        regs={r["registrant_id"] for r in vals}
        reporters={r["reporter_id_candidate"] for r in vals}
        cats={r["asset_category"] for r in vals}
        flags=[]
        if len(regs)>1:flags.append("cross_registrant_literal")
        if len(reporters)>1:flags.append("cross_reporter_literal")
        if len(cats)>1:flags.append("cross_asset_category_literal")
        counts.update(flags)
        counts["repeated_literal_groups"]+=1
        out.append({"element":element,"description":description,"literal_value":literal,
            "members":vals,"flags":flags,"canonical_equivalence":None,"disposition":"hold_no_literal_only_dedup"})
    return out,{"distinct_nonempty_literal_groups":len(groups),**dict(counts)}
def verify_package(path, source):
    req(filehash(path)==PINS[source],"package_sha256")
    z=zipfile.ZipFile(path)
    req(z.testzip() is None,"package_crc")
    names=z.namelist(); req(len(set(names))==len(names),"package_duplicate_member")
    manifest_name="package-manifest.json" if source=="prior" else "PACKAGE_SHA256.json"
    manifest=json.loads(z.read(manifest_name))
    req(set(manifest)==set(names)-{manifest_name},"package_manifest_denominator")
    for name, digest in manifest.items():
        v=z.read(name)
        if isinstance(digest,dict): req(len(v)==digest["bytes"],"package_payload_bytes");digest=digest["sha256"]
        req(h(v)==digest,"package_payload_sha256")
    return z,len(manifest)
def rows(z,name):
    with gzip.GzipFile(fileobj=io.BytesIO(z.read(name))) as f:
        for line in f: yield json.loads(line)
def select(packages):
    out={}; all_ord=set(); selected_files=collections.Counter()
    for source,z in packages.items():
        files=["witness/rows.jsonl.gz"] if source=="prior" else [
            "output/batch-01/rows.jsonl.gz","output/batch-02/rows.jsonl.gz"]
        for name in files:
            for r in rows(z,name):
                if r["family"]!="fund" or r["portfolio_date"]!=MARCH: continue
                key=(r["accession"],r["ordinal"])
                req(key not in all_ord,"overlapping_prior_ordinals"); all_ord.add(key)
                if "unresolved_security_identifier" in r["holds"]:
                    out[key]=(source,r);selected_files[source]+=1
    req(len(out)==EXPECTED,"selected_denominator")
    return out,len(all_ord),selected_files
def raw_member(t, counts, r):
    member=t.getmember(r["raw_file"])
    req(counts[member.name]==1 and member.isfile() and member.size==r["archive_bytes"],"raw_member_pin")
    req(0<r["raw_bytes"]<=100_000_000,"raw_bound")
    with t.extractfile(member) as f: compressed=f.read(member.size+1)
    req(len(compressed)==member.size,"compressed_member_bytes")
    with gzip.GzipFile(fileobj=io.BytesIO(compressed)) as f: raw=f.read(r["raw_bytes"]+1)
    req(len(raw)==r["raw_bytes"] and h(raw)==r["sha256"],"raw_original_sha256")
    return raw,h(compressed)
def run(prior,new,shards,output):
    packages={}; manifest_counts={}
    for source,p in (("prior",prior),("new",new)):
        packages[source],manifest_counts[source]=verify_package(p,source)
    z=packages["new"]
    ledger_bytes=z.read("input/ledger.json.gz")
    req(h(ledger_bytes)==LEDGER_SHA and git(ledger_bytes)==LEDGER_GIT and packages["prior"].read("input/ledger.json.gz")==ledger_bytes,"ledger_pin")
    ledger=json.loads(gzip.decompress(ledger_bytes))
    parser=z.read("code/prepare_ownership_march_raw_witness.py");req(h(parser)==PARSER_SHA,"parser_pin")
    wanted,prior_ordinals,source_counts=select(packages)
    byfile=collections.defaultdict(dict)
    for (a,i),entry in wanted.items(): byfile[a][i]=entry
    all_accessions=set(byfile)|{OLDER}
    req(len(all_accessions)<=250,"filing_bound")
    pins={}
    for src,pkg in packages.items():
        member="input/pins.json" if src=="prior" else "output/cohort-pins.json"
        for p in json.loads(pkg.read(member))["records"]:
            a=Path(p["path"]).name.removesuffix(".json.gz");req(a not in pins,"duplicate_accession_pin");pins[a]=p
    result=[]; filings=[]; types=collections.Counter(); dispositions=collections.Counter(); category=collections.Counter(); held_reasons=collections.Counter(); older=None
    with tempfile.TemporaryDirectory() as temp:
        pp=Path(temp)/"parser.py";pp.write_bytes(parser)
        spec=importlib.util.spec_from_file_location("_pinned_parser",pp);w=importlib.util.module_from_spec(spec);spec.loader.exec_module(w)
        for pin in sorted({ledger[a]["release_asset_sha256"] for a in all_accessions}):
            path=shards/(pin+".tar");req(filehash(path)==pin,"archive_shard_sha")
            with tarfile.open(path,"r:") as t:
                counts=collections.Counter(m.name for m in t.getmembers())
                for a in sorted(all_accessions):
                    r=ledger[a]
                    if r["release_asset_sha256"]!=pin: continue
                    req(r["status"]=="archived" and r["accession"]==a,"ledger_scope")
                    raw,compressed_sha=raw_member(t,counts,r)
                    meta,pos=w.originals(raw,r)
                    if a==OLDER:
                        req(not r["normalized_files"],"missing_pointer_changed")
                        req(meta["portfolio_date"] not in w.DATES,"older_record_in_priority_scope")
                        older={"accession":a,"portfolio_date":meta["portfolio_date"],"public_filing_date":meta["public_filing_date"],"accepted_at":meta["accepted_at"],"source_position_count":len(pos),"raw_sha256":r["sha256"],"compressed_sha256":compressed_sha,"shard_sha256":pin,"disposition":"outside_four_date_priority_not_normalization_progress"}
                        continue
                    selected=byfile[a]; src=next(iter(selected.values()))[0];pkg=packages[src]
                    req(all(s==src for s,_ in selected.values()),"mixed_source_accession")
                    b=pkg.read("input/fund/"+a+".json.gz");req(git(b)==pins[a]["sha"],"normalized_git_blob")
                    d=json.loads(gzip.decompress(b),parse_float=Decimal)
                    req(d["accession"]==a and d["form"]==r["form"] and d["source"]==r["source"],"normalized_accession")
                    req(meta["portfolio_date"]==MARCH==d["report_date"] and d["filing_date"]==meta["public_filing_date"] and len(pos)==len(d["holdings"]),"raw_normalized_scope")
                    req(meta["reporter_id"] and d["registrant_cik"]==r["cik"] and str(d.get("series_id") or "")==str(meta["series_id"] or ""),"holder_scope")
                    for i,(_,old) in sorted(selected.items()):
                        req(1<=i<=len(pos),"ordinal_bounds")
                        req(old["accepted_at"]==meta["accepted_at"] and old["public_filing_date"]==meta["public_filing_date"] and old["reporter_id_candidate"]==meta["reporter_id"],"old_source_date_or_holder")
                        n=pos[i-1]
                        try:
                            item,holds=w.position(n,d["holdings"][i-1],"fund")
                        except (ValueError,ArithmeticError,OverflowError) as e:
                            # A malformed source row must remain held; no new ID candidate.
                            item={"security_id_candidate":None};holds=["unresolved_row:"+str(e)]
                        req(item.get("security_id_candidate")==old.get("security_id_candidate"),"prior_identity_drift")
                        req("unresolved_security_identifier" in holds,"raw_unresolved_reason_drift")
                        for k in ("issuer","cusip_reported","isin_reported","quantity","value_usd","quantity_unit","asset_category","currency","payoff_profile"):
                            req(item.get(k)==old.get(k),"prior_economic_field_drift:"+k)
                        ids=direct_ids(n); disp,cins=disposition(ids,old,w.direct(n,"assetcat"))
                        for ident in ids: types[(ident["element"],ident["description"] or "",ident["status"])]+=1
                        dispositions[disp]+=1; category[w.direct(n,"assetcat") or "unreported"]+=1
                        for reason in old["holds"]: held_reasons[reason]+=1
                        result.append({"accession":a,"ordinal":i,"portfolio_date":MARCH,
                            "public_filing_date":meta["public_filing_date"],"accepted_at":meta["accepted_at"],"knowledge_date":meta["knowledge_date"],
                            "reporter_id_candidate":meta["reporter_id"],"registrant_id":meta["registrant_id"],
                            "source_sha256":r["sha256"],"compressed_member_sha256":compressed_sha,"shard_sha256":pin,
                            "normalized_git_blob":pins[a]["sha"],"source_member":r["raw_file"],
                            "asset_category":w.direct(n,"assetcat") or None,"quantity_unit":old.get("quantity_unit"),
                            "currency":old.get("currency"),"native_id_evidence":ids,"source_cins_candidate":cins,
                            "original_holds":old["holds"],"disposition":disp,"canonical_eligible":False,
                            "first_public_disclosure":None,"latest_position_specific_update":None,"effective_date":None,"trade_date":None})
                    filings.append({"accession":a,"source_sha256":r["sha256"],"normalized_git_blob":pins[a]["sha"],"selected_rows":len(selected),"raw_position_count":len(pos)})
    req(len(result)==EXPECTED and len({(x["accession"],x["ordinal"]) for x in result})==EXPECTED and older is not None,"output_denominator")
    result.sort(key=lambda x:(x["accession"],x["ordinal"]));filings.sort(key=lambda x:x["accession"])
    collisions,collision_counts=collision_groups(result)
    payloads={"literal_collision_groups.json":enc(collisions),"supplement.jsonl.gz":gzip.compress(b"".join(enc(x) for x in result),mtime=0),"filings.json":enc(filings),"excluded_older.json":enc(older)}
    receipt={"status":"private_supplement_not_canonical","package_sha256":PINS,"package_payload_counts":manifest_counts,"ledger_sha256":LEDGER_SHA,"ledger_git_blob":LEDGER_GIT,"parser_sha256":PARSER_SHA,
        "normal_march_witness_ordinal_denominator":prior_ordinals,"prior_scope_hold_71_excluded":True,"selected_unresolved_rows":EXPECTED,"selected_by_package":dict(source_counts),"source_filings":len(filings),
        "direct_identifier_rows":sum(bool(x["native_id_evidence"]) for x in result),"no_direct_identifier_rows":sum(not x["native_id_evidence"] for x in result),
        "identifier_type_counts":[{"element":e,"description":d,"status":s,"count":v} for (e,d,s),v in sorted(types.items())],
        "category_counts":dict(category),"original_hold_reasons":dict(held_reasons),"dispositions":dict(dispositions),"literal_collision_counts":collision_counts,"canonical_admissions":0,"excluded_older_filing_count":1,"payloads":{k:h(v) for k,v in payloads.items()},
        "limitations":["supplement is not additional positions or accepted canonical rows","CINS candidate only if explicit and otherwise clean; internal/ticker/loan/trade/currency labels remain unresolved; no trade date inferred","portfolio vs actual acceptance vs official public date preserved; first/last position-specific disclosure unknown pending lineage"]}
    payloads["receipt.json"]=enc(receipt)
    if output.exists():
        req(set(p.name for p in output.iterdir())==set(payloads),"immutable_output_files")
        for k,v in payloads.items():req((output/k).read_bytes()==v,"immutable_output_replay")
    else:
        output.mkdir()
        for k,v in payloads.items():(output/k).write_bytes(v)
    for p in packages.values():p.close()
    return receipt
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("prior",type=Path);p.add_argument("new",type=Path);p.add_argument("shards",type=Path);p.add_argument("output",type=Path)
    a=p.parse_args();print(enc(run(a.prior,a.new,a.shards,a.output)).decode(),end="")
