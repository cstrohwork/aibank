#!/usr/bin/env python3
"""Offline, six disjoint March N-PORT source-explicit predecessor pairs.

Uses immutable 0612 original disposition and 0822 prior-window cache evidence.
All vintages remain held; source-occurrence dates are not canonical dates.
No network, database, or admission writes. Reuses the existing raw reader.
"""
import argparse
import gzip
import json
import tarfile
import tempfile
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

import prepare_ownership_retained_nport_overlap as pair
import prepare_ownership_retained_checkpoint_0822 as p82

base = pair.base
need = base.need
ORIGINAL_PACKET = "ba9ad870bd3c104efbae282e122d0f59f2cbb01d22539b9498012ba31cc800e6"
ORIGINAL_SHARD = "93b68adf5b9eda371d4345b4fab924f746db0123f65dbfc646d74c171527aa33"
DEPS = pair.DEPS | {"prepare_ownership_retained_nport_overlap.py":
                    "e5954aeca35958e142796ff7a55094113ac52abc8d4cc4a61c3ac9e40ac8bed5"}
PREFIX = "0002071691-26-"
PAIRS = {PREFIX+str(a).zfill(6): PREFIX+str(b).zfill(6) for a,b in
         [(11445,14711),(11455,14691),(11450,14708),(11441,14696),(11459,14690),(11464,14698)]}
HOLD = "explicit_nport_predecessor_pair_pending_owner_disposition"
DATES = ("2025-12-31","2026-03-31","2026-06-30","2026-09-30")

def unpack_original(packet, root):
    need(base.file_sha(packet)==ORIGINAL_PACKET, "original_packet_pin")
    with zipfile.ZipFile(packet) as z:
        names=[i.filename for i in z.infolist()]
        need(len(names)==len(set(names)) and z.testzip() is None,"original_zip_integrity")
        manifest=base.parse(z.read("manifest.json"))
        need(set(manifest)==set(names)-{"manifest.json"},"original_manifest_set")
        for name,sha in manifest.items():
            path=Path(name)
            need(not path.is_absolute() and ".." not in path.parts,"unsafe_original_member")
            data=z.read(name)
            need(base.sha(data)==sha,"original_payload_pin")
            if path.parts[0]=="stage" or name=="input/"+ORIGINAL_SHARD+".tar":
                dest=root/path
                dest.parent.mkdir(parents=True,exist_ok=True)
                dest.write_bytes(data)
        return len(manifest)

def select_pairs(census, prior_overlap):
    # Derive actual same series/date original + prior amendment pairs from
    # exact pinned cache census; the newer nine-pair cohort is disjoint.
    grouped=defaultdict(list)
    for x in census:
        k=(x.get("cache_series_id"),x.get("cache_report_date"))
        if all(k): grouped[k].append(x)
    out=[]
    for (series,date),v in sorted(grouped.items()):
        orig=[x for x in v if x.get("form")=="NPORT-P"]
        amend=[x for x in v if x.get("form")=="NPORT-P/A"]
        if date==pair.PERIOD and orig and amend:
            need(len(v)==2 and len(orig)==len(amend)==1,"ambiguous_scoped_vintage")
            out.append((orig[0],amend[0]))
    need({a["accession"]:b["accession"] for a,b in out}==PAIRS,"exact_pair_lease")
    other={x["accession"] for x in prior_overlap}
    other.update(v["accession"] for x in prior_overlap for v in x["prior_cache_vintages"])
    need((set(PAIRS)|set(PAIRS.values())).isdisjoint(other),"overlapping_prior_lease")
    return sorted(out,key=lambda x:x[0]["accession"])

def keep_original(meta, rows, old_meta, old_rows):
    """Preserve every previously held ordinal; never weaken the old disposition."""
    need(len(rows)==len(old_rows),"prior_original_count")
    excluded={"holds","disposition"}
    for x,y in zip(rows,old_rows):
        need({k:v for k,v in x.items() if k not in excluded}==
             {k:v for k,v in y.items() if k not in excluded},"prior_original_row_changed")
        x["prior_0612_holds"]=list(y["holds"])
        x["holds"]=sorted(set(x["holds"])|set(y["holds"]))
        x["disposition"]="held" if x["holds"] else "source_witness_candidate"
    for k,v in old_meta.items():
        if k!="whole_filing_holds":
            need(meta.get(k)==v,"prior_original_filing_changed")
    meta["whole_filing_holds"]=sorted(set(meta["whole_filing_holds"])|set(old_meta["whole_filing_holds"]))

def build(root, prior, amend_tar, output, original_members):
    scope=select_pairs(pair.read_rows(root/"stage0822/prior-scope-census.jsonl.gz"),
                       pair.read_rows(root/"stage0822/prior-scope-overlap.jsonl.gz"))
    aa=set(PAIRS); bb=set(PAIRS.values())
    inp=root/"retained"
    ledger=base.ledger(inp/"before.gz",p82.OLD)
    records={k:ledger[k] for k in aa|bb}
    del ledger
    tree=p82.fund_tree(inp)
    pstage=prior/"stage"
    original_tar=prior/"input"/(ORIGINAL_SHARD+".tar")
    need(base.file_sha(original_tar)==ORIGINAL_SHARD and
         base.file_sha(amend_tar)==pair.AMENDMENT_SHARD,"shard_pin")
    old_filing={x["accession"]:x for x in pair.read_rows(pstage/"filings.jsonl.gz") if x["accession"] in aa}
    old_rows=defaultdict(list)
    for p in sorted(pstage.glob("rows-*.jsonl.gz")):
        for x in pair.read_rows(p):
            if x["accession"] in aa: old_rows[x["accession"]].append(x)
    need(set(old_filing)==set(old_rows)==aa,"original_checkpoint_scope")
    counters=Counter()
    rows=[]; filings=[]; holds=[]; events=[]; links=[]
    with tarfile.open(original_tar) as ot, tarfile.open(amend_tar) as bt:
        for ca,cb in scope:
            a,b=ca["accession"],cb["accession"]
            ra,rb=records[a],records[b]
            need(ra["form"]=="NPORT-P" and rb["form"]=="NPORT-P/A" and
                 ra["cik"]==rb["cik"]==p82.CIK and
                 ra["release_asset_sha256"]==ORIGINAL_SHARD and
                 rb["release_asset_sha256"]==pair.AMENDMENT_SHARD,"exact_archive_scope")
            ma,ar=pair.materialize(ot,ra,inp,tree,None)
            mb,br=pair.materialize(bt,rb,inp,tree,a)
            for m,c in ((ma,ca),(mb,cb)):
                need(m["series_id"]==c["cache_series_id"] and
                     m["source_position_count"]==c["normalized_position_count"] and
                     m["normalized_git_blob"]==c["normalized_git_blob"] and
                     m["normalized_sha256"]==c["normalized_sha256"] and
                     m["source_sha256"]==c["source_sha256"],"cache_census_exact_match")
            keep_original(ma,ar,old_filing[a],old_rows[a])
            ev=pair.compare(ma,ar,mb,br)
            counters["unchanged_rosters"]+=all(e["event"]=="unchanged_reported_source_ordinal" for e in ev)
            counters["changed_or_reordered_rosters"]+=any(e["event"]=="held" for e in ev)
            counters["unchanged_ordinals"]+=sum(e["event"]=="unchanged_reported_source_ordinal" for e in ev)
            counters["pair_local_date_observations"]+=sum(e.get("narrow_source_comparison",False) for e in ev)
            counters["original_positions"]+=len(ar)
            counters["amendment_positions"]+=len(br)
            counters["intrinsic_original_holds"]+=sum(bool(x["holds"]) for x in ar)
            counters["intrinsic_amendment_holds"]+=sum(bool(x["holds"]) for x in br)
            links.append({"original_accession":a,"amendment_accession":b,
                          "explicit_primary_header_reference":mb["direct_prior_accession"],
                          "portfolio_date":ma["portfolio_date"],"series_id":ma["series_id"],
                          "original_source_sha256":ma["source_sha256"],"amendment_source_sha256":mb["source_sha256"],
                          "original_public_filing_date":ma["public_filing_date"],"amendment_public_filing_date":mb["public_filing_date"],
                          "original_accepted_at":ma["accepted_at"],"amendment_accepted_at":mb["accepted_at"],
                          "original_roster_sha256":ma["position_container_sha256"],"amendment_roster_sha256":mb["position_container_sha256"],
                          "canonical_eligible":False,"owner_review_required":True})
            for m,rr in ((ma,ar),(mb,br)):
                m["whole_filing_holds"]=sorted(set(m["whole_filing_holds"])|{HOLD})
                filings.append(m)
                for r in rr:
                    r["intrinsic_source_holds"]=list(r["holds"])
                    r["holds"]=sorted(set(r["holds"])|{HOLD})
                    r["disposition"]="held"
                    rows.append(r)
                    holds.append(pair.pointer(r)|{"holds":r["holds"]})
            events.extend(ev)
    rowkeys=Counter((r["accession"],r["ordinal"]) for r in rows)
    eventkeys=Counter((p["accession"],p["ordinal"]) for e in events for p in e["before"]+e["after"])
    need(rowkeys==eventkeys and all(v==1 for v in rowkeys.values()),"event_pointer_conservation")
    need(len(rows)==len(holds)==318 and len(filings)==12 and len(links)==6,"scoped_denominator")
    need(counters["original_positions"]==counters["amendment_positions"]==159,"source_roster_denominator")
    for name,records in (("filings",filings),("positions",rows),("hold-ledger",holds),
                         ("paired-source-ordinals",events),("explicit-predecessor-links",links)):
        base.write_jsonl(output/(name+".jsonl.gz"),records)
    result={"schema":"retained-nport-prior-six-explicit-pairs-v1","0612_packet_sha256":ORIGINAL_PACKET,
            "0822_packet_sha256":pair.PACKET_SHA,"original_shard_sha256":ORIGINAL_SHARD,
            "amendment_shard_sha256":pair.AMENDMENT_SHARD,"original_manifest_payloads":original_members,
            "source_revision":p82.SOURCE,"prior_ledger_pins":p82.OLD,
            "scope_keys_sha256":base.key_pin(aa|bb),"source_vintage_count":12,
            "prior_original_rows_nonadditive":159,"amendment_source_rows_new_to_this_lane":159,
            "source_positions_total":len(rows),"held_positions":len(holds),
            "canonical_eligible":0,"canonical_admitted":0,"unmaterialized_claimed_vintages":0,
            "four_date_scope":[{"portfolio_date":d,"source_vintages":12 if d==pair.PERIOD else 0,
                                "held_positions":318 if d==pair.PERIOD else 0} for d in DATES],
            "counts":dict(counters),"limitations":["Six source-linked pairs only, original rows already in 0612.",
            "All source positions and links held, no canonical, beneficial, security master or economic identity admission.",
            "Pair-local comparison is not first-ever disclosure or last canonical position update. No trade/effective date inferred.",
            "Two unresolved prior-window cache scopes and outside-window lineage remain open; full four-date denominator unknown."],
            "payload_sha256":{p.name:base.file_sha(p) for p in sorted(output.iterdir())}}
    (output/"receipt.json").write_bytes(base.enc(result))
    return result

def prepare(original_packet, prior_cache_packet, amend_tar, out):
    for name,sha in DEPS.items():
        need(base.file_sha(Path(__file__).with_name(name))==sha,"dependency_pin")
    need(not out.exists(),"immutable_output_exists")
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        root=Path(temp)/"cache"; root.mkdir()
        prior=Path(temp)/"prior"; prior.mkdir()
        stage=Path(temp)/"stage"; stage.mkdir()
        num=unpack_original(original_packet,prior)
        pair.unpack(prior_cache_packet,root)
        receipt=build(root,prior,amend_tar,stage,num)
        stage.rename(out)
    return receipt

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("original_packet","prior_cache_packet","amend_tar","output"):
        p.add_argument(n,type=Path)
    a=p.parse_args()
    print(json.dumps(prepare(a.original_packet,a.prior_cache_packet,a.amend_tar,a.output),sort_keys=True,indent=2))
