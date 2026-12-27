#!/usr/bin/env python3
"""Offline immutable witness of the exact 22:17 archive checkpoint, no admission."""
import argparse
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation
import gzip, hashlib, json, re, tarfile, tempfile
from pathlib import Path
from xml.etree import ElementTree as ET
from prepare_ownership_march_raw_witness import originals, position, DATES, norm, enc, child
from prepare_ownership_march_disposition_handoff import denomination, canonical

SOURCE = "da03f23650d0581b342ebf645d99c9ae546924d6"
ROOT = "388fe941697032abd508591ab8c831600b025ec8"
OLD = ("99d3ce88b74fba4684318ad5df735fd51ca873b0", "dcac0a4f7c8293b7fdb8bb90c3c84c7a10239a2db0f87b1fa1772f5d580113c0")
NEW = ("b31ec0db8e516b0d0b146f8f8467cb6f5a44c1a0", "3127851c79b373f4ec27d6975b020292fb02c73b71385b5875815210c00e9cec")
SHARD = "8a5e14524cde312a777793cbbebfc244865d0bf353a01b8e728701f37512fd90"
DELTA = "7efa043394b00809215e40d306fd0e9d0e45f001df64691d9f16e6dc53b59bf6"
COHORT = "72427cb1b67d144b05547cb512ea20f36043580222de92215ef84869576939c9"
FORMS = {"13F-HR","NPORT-P"}
REPEAT = "multiple_same_source_instrument_lines"
CONFLICT = "whole_filing_valid_cusip_isin_conflict"
SCOPE = "fund_series_identity_review"
HEX40 = re.compile("[0-9a-f]{40}")

def need(cond, message):
    if not cond: raise ValueError(message)

def sha(b):return hashlib.sha256(b).hexdigest()
def git(b, typ="blob"):
    return hashlib.sha1(f"{typ} {len(b)}\0".encode()+b).hexdigest()
def file_sha(p):
    with p.open("rb") as f: return hashlib.file_digest(f,"sha256").hexdigest()
def key_pin(keys):return sha("".join(k+"\n" for k in sorted(keys)).encode())
def no_duplicates(pairs):
    d={}
    for k,v in pairs:
        need(k not in d,"duplicate_json_key")
        d[k]=v
    return d
def parse(b,decimal=False):
    return json.loads(b,object_pairs_hook=no_duplicates,parse_float=Decimal if decimal else float)
def ledger(path,pins):
    b=path.read_bytes()
    need((git(b),sha(b))==pins,"ledger_pin")
    return parse(gzip.decompress(b))

def select(before,after):
    old={a for a,r in before.items() if r["status"]=="archived"}
    new={a for a,r in after.items() if r["status"]=="archived"}
    need(old<=new and (len(old),len(new))==(190816,191133),"archive_monotonicity")
    delta={a:after[a] for a in new-old}
    need(len(delta)==317 and key_pin(delta)==DELTA,"archive_delta_pin")
    need(all(a==r["accession"] and r["release_asset_sha256"]==SHARD for a,r in delta.items()),"archive_member_scope")
    selected={a:r for a,r in delta.items() if r["form"] in FORMS}
    need(key_pin(selected)==COHORT and Counter(r["form"] for r in selected.values())=={"NPORT-P":296,"13F-HR":3},"position_cohort_pin")
    for a,r in selected.items():
        lane="13f" if r["form"]=="13F-HR" else "funds"
        need(r["normalized_files"]==[f"history/normalized/{lane}/{a}.json.gz"],"normalized_pointer")
    return selected,delta

def verified_tree(path,pin):
    d=parse(path.read_bytes()); es=d["tree"]
    need(d["sha"]==pin and d["truncated"] is False,"source_tree_pin")
    need(len(es)==len({x["path"] for x in es}),"duplicate_tree_path")
    for e in es:
        need(re.fullmatch(r"[^/\x00]+",e["path"]) and HEX40.fullmatch(e["sha"]),"invalid_tree_entry")
        need((e["type"]=="tree" and e["mode"]=="040000") or (e["type"]=="blob" and e["mode"] in {"100644","100755","120000"}),"unsupported_tree_mode")
    b=b"".join(((("40000" if e["type"]=="tree" else e["mode"])+" "+e["path"]).encode()+b"\0"+bytes.fromhex(e["sha"])) for e in sorted(es,key=lambda e:e["path"]+("/" if e["type"]=="tree" else "")))
    need(git(b,"tree")==pin,"tree_content_pin")
    return {e["path"]:e for e in es}
def lane_trees(inp):
    pin=ROOT
    for name in ("CapitalSignal","data","history","normalized"):
        t=verified_tree(inp/f"tree-{pin}.json",pin)
        pin=t[name]["sha"]
    t=verified_tree(inp/f"tree-{pin}.json",pin)
    return {lane:verified_tree(inp/f"tree-{t[lane]['sha']}.json",t[lane]["sha"]) for lane in ("13f","funds")}

def firm_scope_evidence(rr):
    # Only reported discretion/class/manager-reference scope, not economic
    # uniqueness: distinct scope may be valid lots, and identical scope may
    # have separate positions. Do not sum or infer entity from manager number.
    def scope(r):
        return (r.get("class"),r.get("investment_discretion"),tuple(r.get("other_managers",[])))
    scopes=[scope(r) for r in rr]
    return {"scope_class":"distinct_reported_scopes" if len(set(scopes))==len(rr) else "repeated_reported_scope",
            "distinct_reported_scopes":len(set(scopes)),
            "reported_scope_rows":[{"ordinal":r["ordinal"],"class":r.get("class"),
                "investment_discretion":r.get("investment_discretion"),"other_managers":r.get("other_managers",[]),
                "voting_authority_reported":r.get("voting_authority_reported",[])} for r in rr]}

def voting_authority(node):
    # Direct 13F voting literals; no inference from share amount or option type.
    return [{k:[(e.text or "").strip() for e in child(x,k)] for k in ("Sole","Shared","None")}
            for x in child(node,"votingAuthority")]

def apply_holds(rows,family,scope,portfolio):
    whole=set()
    if any("cusip_isin_conflict" in r["holds"] for r in rows):whole.add(CONFLICT)
    if family=="fund" and not (scope or "").startswith("series:"):whole.add(SCOPE)
    if portfolio not in DATES:whole.add("outside_priority_portfolio")
    groups=defaultdict(list)
    for r in rows:
        key=r.get("security_id_candidate")
        if key:
            # Fund hold at security-level, even if source denomination/units differ.
            k=(key,) if family=="fund" else (key,r.get("quantity_unit"),r.get("put_call"))
            groups[k].append(r)
    repeated={r["ordinal"] for rr in groups.values() if len(rr)>1 for r in rr}
    for r in rows:
        h=set(r["holds"])|whole
        if r["ordinal"] in repeated:h.add(REPEAT)
        if r.get("source_denomination_hold"):h.add("ambiguous_or_invalid_source_denomination")
        r["holds"]=sorted(h)
        r["disposition"]="held" if h else "source_witness_candidate"
        r["canonical_eligible"]=False
    return sorted(whole), [{"security_id_candidate":k[0],"ordinals":[r["ordinal"] for r in rr],
                            "quantity_units":sorted({r.get("quantity_unit") or "" for r in rr}),
                            "denominations":sorted({r.get("source_denomination_currency") or "" for r in rr}),
                            "resolution":"held_nonadditive_not_economic_duplicate_proof",
                            **(firm_scope_evidence(rr) if family=="firm" else {})}
                           for k,rr in sorted(groups.items(),key=lambda x:str(x[0])) if len(rr)>1]

def make_filing(r,raw,compressed,b,pin):
    # Byte and cache identity mismatches are hard failures, not a partial pass.
    need(len(raw)==r["raw_bytes"] and sha(raw)==r["sha256"],"raw_member_hash")
    need(git(b)==pin,"normalized_blob_hash")
    d=parse(gzip.decompress(b),True); exact=parse(gzip.decompress(b))
    need(d["accession"]==r["accession"] and d["form"]==r["form"] and d["source"]==r["source"],"normalized_identity")
    meta,nodes=originals(raw,r)
    family=meta["family"]; count=len(d["holdings"])
    need(count==len(nodes),"source_ordinal_count")
    need((meta["portfolio_date"],meta["public_filing_date"])==(d["report_date"],d["filing_date"]),"normalized_dates")
    if family=="firm":
        need(d.get("manager_cik")==r["cik"] and d.get("manager_name")==meta["reporter_name"],"firm_scope")
    else:
        need(d.get("registrant_cik")==r["cik"] and norm(d.get("series_id"))==norm(meta["series_id"]),"fund_scope")
    rows=[]
    comp_sha, norm_sha=sha(compressed),sha(b)
    for i,(node,cache,cache_exact) in enumerate(zip(nodes,d["holdings"],exact["holdings"]),1):
        try:
            item,holds=position(node,cache,family)
        except (ValueError,InvalidOperation,OverflowError) as exc:
            # Preserve XML and normalized fingerprints + all source literal position attributes;
            # explicit hold instead of silently dropping a raw ordinal.
            item={"security_id_candidate":None,"source_xml_literal":ET.tostring(node,encoding="unicode")}
            holds=["unresolved_row:"+str(exc)]
        if family=="fund": item.update(denomination(node))
        else:
            item.update(source_denomination_currency=None,source_exchange_rate_reported=None,
                source_denomination_basis="not_reported_by_13f",source_denomination_hold=False,
                voting_authority_reported=voting_authority(node))
        item.update(accession=r["accession"],ordinal=i,family=family,form=r["form"],
            reporter_id_candidate=meta["reporter_id"],portfolio_date=meta["portfolio_date"],
            public_filing_date=meta["public_filing_date"],accepted_at=meta["accepted_at"],
            knowledge_date=meta["knowledge_date"],source_sha256=r["sha256"],
            normalized_git_blob=pin,normalized_sha256=norm_sha,normalized_ordinal_sha256=sha(canonical(cache_exact)),
            compressed_member_sha256=comp_sha,raw_shard_sha256=SHARD,
            raw_source_ordinal_xml_sha256=sha(ET.tostring(node,encoding="utf-8")),
            first_public_disclosure=None,latest_position_specific_update=None,effective_date=None,trade_date=None,
            position_event=None,holds=holds)
        rows.append(item)
    whole,groups=apply_holds(rows,family,meta["reporter_id"],meta["portfolio_date"])
    meta.update(normalized_git_blob=pin,normalized_sha256=norm_sha,compressed_member_sha256=comp_sha,
                source_position_count=count,whole_filing_holds=whole,canonical_eligible=False)
    return meta,rows,groups

def write_jsonl(path,rows):
    with path.open("wb") as f:
        with gzip.GzipFile(fileobj=f,filename="",mode="wb",mtime=0) as out:
            for r in rows:out.write(enc(r))

def build(inp,out):
    before=ledger(inp/"before.gz",OLD);after=ledger(inp/"after.gz",NEW)
    selected,delta=select(before,after);del before,after
    trees=lane_trees(inp)
    p=inp/(SHARD+".tar");need(file_sha(p)==SHARD,"raw_shard_hash")
    filings={}; groups=[];counts=Counter();periods=Counter();reasons=Counter(); row_counts={}; candidates=Counter(); held=Counter()
    dup_scopes=defaultdict(list)
    # First pass parses headers + all exact raw/cache rows into bounded partition files.
    # Later reconcile same-scope competing originals across partitions.
    with tarfile.open(p,"r:") as t:
        members=Counter(m.name for m in t.getmembers())
        for idx,(a,r) in enumerate(sorted(selected.items())):
            lane="13f" if r["form"]=="13F-HR" else "funds"
            f=a+".json.gz"; e=trees[lane][f]
            b=(inp/lane/f).read_bytes()
            need(len(b)==e["size"] and git(b)==e["sha"],"normalized_tree_blob")
            m=t.getmember(r["raw_file"]);need(m.isfile() and members[m.name]==1 and m.size==r["archive_bytes"] and r["raw_bytes"]<=100_000_000,"raw_member_bounds")
            comp=t.extractfile(m).read();need(len(comp)==m.size,"raw_compressed_length")
            raw=gzip.decompress(comp)
            meta,rows,gs=make_filing(r,raw,comp,b,e["sha"])
            filings[a]=meta
            if meta["reporter_id"]:dup_scopes[(meta["family"],meta["reporter_id"],meta["portfolio_date"])].append(a)
            groups.extend(dict(g,accession=a) for g in gs)
            row_counts[a]=len(rows)
            write_jsonl(out/(a+".jsonl.gz"),rows)
    competing={a for k,aa in dup_scopes.items() if len(aa)>1 for a in aa}
    all_rejects=[]
    # Group in immutable chunks of 40 filings, not new DB.
    accessions=sorted(filings)
    for n in range(0,len(accessions),40):
        chunk=[]
        for a in accessions[n:n+40]:
            meta=filings[a]; f=out/(a+".jsonl.gz")
            if a in competing:meta["whole_filing_holds"].append("competing_originals_within_checkpoint")
            group=(meta["portfolio_date"],meta["family"]);periods[group]+=1
            with gzip.open(f,"rt") as stream:
                for line in stream:
                    r=parse(line)
                    if a in competing:
                        r["holds"]=sorted(set(r["holds"])|{"competing_originals_within_checkpoint"});r["disposition"]="held"
                    if r["holds"]:
                        held[group]+=1;reasons.update(r["holds"])
                        all_rejects.append({k:r[k] for k in ("accession","ordinal","source_sha256","normalized_git_blob","normalized_ordinal_sha256","holds")})
                    else:candidates[group]+=1
                    counts["source_rows"]+=1
                    counts["valid_native_isin_recovery"]+=bool(r.get("isin_attribute_recovery"))
                    counts["currency_conditional_recovered"]+=bool(r.get("source_denomination_basis")=="direct_currencyConditional_attributes" and not r.get("currency"))
                    counts["currency_not_applicable"]+=bool(r.get("source_denomination_basis")=="direct_curCd_reported_not_applicable")
                    counts["cash_or_other_reported"]+=bool(r.get("asset_category") in {"STIV","OTH"})
                    chunk.append(r)
            f.unlink()
        write_jsonl(out/f"rows-{n//40+1:02d}.jsonl.gz",chunk)
    need(sum(row_counts.values())==counts["source_rows"]==sum(candidates.values())+sum(held.values()),"row_denominator")
    need(len(all_rejects)==sum(held.values()),"reject_denominator")
    for name,rows in [("filings.jsonl.gz",[filings[a] for a in accessions]),("held-ordinals.jsonl.gz",all_rejects),("repeated-source-groups.jsonl.gz",groups)]:
        write_jsonl(out/name,rows)
    receipt={"source_revision":SOURCE,"source_tree":ROOT,"source_ledger_pins":[OLD,NEW],"raw_shard_sha256":SHARD,
        "delta_keys_sha256":DELTA,"selected_keys_sha256":COHORT,"new_archive_accessions":len(delta),"position_originals":len(selected),
        "excluded_forms":dict(Counter(r["form"] for a,r in delta.items() if a not in selected)),
        "source_rows":counts["source_rows"],"candidate_rows":sum(candidates.values()),"held_rows":sum(held.values()),
        "canonical_admitted_rows":0,"scoped_remaining":0,"competing_originals":len(competing),"repeated_groups":len(groups),
        "whole_filing_holds":dict(Counter(x for f in filings.values() for x in f["whole_filing_holds"])),
        "partitions":[{"portfolio_date":k[0],"family":k[1],"filings":periods[k],"candidate_rows":candidates[k],"held_rows":held[k]} for k in sorted(periods)],
        "reason_occurrences":dict(reasons),"source_counts":dict(counts),
        "firm_repeated_scope_group_counts":dict(Counter(g["scope_class"] for g in groups if "scope_class" in g)),
        "firm_repeated_scope_row_counts":{k:sum(len(g["ordinals"]) for g in groups if g.get("scope_class")==k) for k in sorted({g["scope_class"] for g in groups if "scope_class" in g})},
        "payload_sha256":{x.name:file_sha(x) for x in sorted(out.iterdir())},
        "limitations":["Source-witness only; no canonical admission or resolved master identity.","No derivation of first disclosure, position-specific updates, effective/trade dates or position events without full lineage.","All repeated source instrument groups retained, never added or deduplicated.","No global coverage or acquisition-rate inference."]}
    (out/"receipt.json").write_bytes(enc(receipt))
    return receipt

def prepare(inp,out):
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        stage=Path(temp)/"stage";stage.mkdir();r=build(inp,stage)
        if out.exists():
            need(set(x.name for x in out.iterdir())==set(x.name for x in stage.iterdir()) and all(file_sha(x)==file_sha(out/x.name) for x in stage.iterdir()),"immutable_output_conflict")
        else:stage.rename(out)
    return r

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("input",type=Path);p.add_argument("output",type=Path)
    a=p.parse_args();print(json.dumps(prepare(a.input,a.output),sort_keys=True,indent=2))
