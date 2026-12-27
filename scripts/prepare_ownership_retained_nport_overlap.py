#!/usr/bin/env python3
"""Bounded private N-PORT amendment source comparison; no admission, network, or DB.

Reopen the nine exact source scopes in the retained 0822 witness. Use the old
archive solely for the prior retained amendments. All observations remain held
until #75 makes a separate canonical decision.
"""
import argparse
import gzip
import hashlib
import json
import re
import tarfile
import tempfile
import zipfile
from collections import Counter
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET

import prepare_ownership_retained_checkpoint_2217 as base
import prepare_ownership_retained_checkpoint_0500 as p50
import prepare_ownership_retained_checkpoint_0822 as p82
from prepare_ownership_march_raw_witness import local, child, texts, one

PACKET_SHA = "9bf72b4aa690c55d2bbb57073c8dfa25ea256e25bdec27194f1a542b4b985795"
AMENDMENT_SHARD = "a6fd45e4c1d12035f58d35d3254f04e2baa9f1cde84992c0174826a3f7ad0570"
DEPS = {**p82.DEP_PINS,
        "prepare_ownership_retained_checkpoint_0822.py": "d157331493ff2f37fd8e30c4ac81802d36246120f4a16d1a698ca176972be8d8"}
PERIOD = "2026-03-31"
EXPECTED_ORIGINALS = 9
EXPECTED_ORIGINAL_ROWS = 2965
EXPECTED_AMENDMENT_ROWS = 2965
PAIR_HOLD = "source_linked_nport_amendment_pending_owner_disposition"
need = base.need

def read_rows(path):
    with gzip.open(path, "rt") as f:
        return [base.parse(line) for line in f]

def unpack(packet, root):
    need(base.file_sha(packet) == PACKET_SHA, "packet_pin")
    with zipfile.ZipFile(packet) as z:
        names = [i.filename for i in z.infolist()]
        need(len(names) == len(set(names)) and z.testzip() is None, "packet_zip")
        manifest = base.parse(z.read("manifest.json"))
        need(set(manifest) == set(names) - {"manifest.json"}, "packet_manifest_set")
        for name, pin in manifest.items():
            b = z.read(name)
            need(len(b) == pin["size"] and base.sha(b) == pin["sha256"], "packet_payload_pin")
            rel = Path(name)
            need(not rel.is_absolute() and ".." not in rel.parts, "unsafe_packet_path")
            if rel.parts[0] in {"retained", "stage0822"}:
                out = root / rel
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(b)

def strict_dates(raw, r):
    h = raw.split(b"<DOCUMENT>", 1)[0]
    def item(label, fmt):
        values = re.findall(rb"^" + re.escape(label) + rb"[ \t]*(.*?)\r?$", h, re.M)
        need(len(values) == 1 and re.fullmatch(fmt, values[0]) is not None, "strict_header_literal")
        return values[0].decode("ascii")
    need(item(b"ACCESSION NUMBER:", rb"\d{10}-\d{2}-\d{6}") == r["accession"], "accession")
    need(item(b"CONFORMED SUBMISSION TYPE:", rb"NPORT-P(?:/A)?") == r["form"], "form")
    day = datetime.strptime(item(b"CONFORMED PERIOD OF REPORT:", rb"\d{8}"), "%Y%m%d").date().isoformat()
    filed = datetime.strptime(item(b"FILED AS OF DATE:", rb"\d{8}"), "%Y%m%d").date().isoformat()
    at = datetime.strptime(item(b"<ACCEPTANCE-DATETIME>", rb"\d{14}"), "%Y%m%d%H%M%S")
    need(day == PERIOD and filed == r["filing_date"] and day <= filed and day <= at.date().isoformat(), "date_chronology")
    p50.check_header_filer(raw, r["cik"])
    return day, filed, at

def checked_originals(raw, r):
    day, filed, at = strict_dates(raw, r)
    meta, nodes = p82.source_originals(raw, r)
    need((meta["family"], meta["portfolio_date"], meta["public_filing_date"], datetime.fromisoformat(meta["accepted_at"]).replace(tzinfo=None)) == ("fund", day, filed, at), "date_readback")
    return meta, nodes

def primary_link(raw, form, expected):
    """Direct primary header accessionNumber only; never credentials or exhibits."""
    roots = []
    for m in re.finditer(rb"<DOCUMENT>(.*?)</DOCUMENT>", raw, re.S | re.I):
        block = m.group(1)
        kind = re.search(rb"<TYPE>\s*([^\r\n<]+)", block, re.I)
        if kind and kind.group(1).decode("ascii").strip().upper() == form:
            xml = re.search(rb"<XML>\s*(.*?)\s*</XML>", block, re.I | re.S)
            need(xml is not None, "primary_xml")
            roots.append(ET.fromstring(xml.group(1)))
    root = one(roots, "primary")
    header = one(child(root, "headerData"), "headerData")
    need(texts(child(header, "submissionType")) == [form], "primary_form_type")
    need(texts(child(header, "isConfidential")) == ["false"], "primary_public_scope")
    refs = texts(child(header, "accessionNumber"))
    need(refs == ([] if expected is None else [expected]), "explicit_amendment_target")
    fd = one(child(root, "formData"), "formData")
    container = one(child(fd, "invstOrSecs"), "invstOrSecs")
    need(all(local(n) in {"invstorsec", "investmentorsecurity"} for n in container), "position_container")
    # This verifies the complete *reported XML roster*, not complete economic holdings;
    # no inference of undisclosed holdings, trades, or legal ownership.
    return {"direct_prior_accession": expected, "public_report": True,
            "position_container_sha256": base.sha(ET.tostring(container, encoding="utf-8")),
            "position_container_count": len(container)}

def read_member(t, r):
    members = [m for m in t.getmembers() if m.name == r["raw_file"]]
    need(len(members)==1 and members[0].isfile() and members[0].size == r["archive_bytes"] and 0 < r["raw_bytes"] <= 100_000_000, "raw_member_bounds")
    b = t.extractfile(members[0]).read()
    raw = gzip.decompress(b)
    need(len(raw) == r["raw_bytes"] and base.sha(raw) == r["sha256"], "raw_member_pin")
    return b, raw

def materialize(t, r, root, tree, expected):
    z, raw = read_member(t, r)
    b, pin = p82.checked_cache(root, r, tree)
    link = primary_link(raw, r["form"], expected)
    with patch.multiple(base, SHARD=r["release_asset_sha256"], originals=checked_originals, apply_holds=p82.scoped_holds):
        meta, rows, _ = base.make_filing(r, raw, z, b, pin)
    need(len(rows) == link["position_container_count"], "position_container_count")
    return meta | link, rows

def pointer(r):
    return {k:r[k] for k in ("accession","ordinal","source_sha256","normalized_git_blob","normalized_ordinal_sha256","raw_source_ordinal_xml_sha256")}

def exact_position_vector(rows):
    return [r["raw_source_ordinal_xml_sha256"] for r in rows]

def comparable(row):
    # Source-record unchanged is distinct from resolved economic identity.
    # Only narrow positive ordinary-equity reported positions can supply
    # a pair-local date observation; all release decisions stay held.
    from decimal import Decimal, InvalidOperation
    try:
        return (not row.get("holds") and row.get("asset_category")=="EC" and row.get("quantity_unit")=="NS"
                and Decimal(row["quantity"])>0 and Decimal(row["value_usd"])>0 and bool(row.get("security_id_candidate")))
    except (KeyError, TypeError, InvalidOperation):
        return False

def compare(meta_a, a, meta_b, b):
    need(meta_a["reporter_id"] == meta_b["reporter_id"] and meta_a["registrant_id"] == meta_b["registrant_id"] and meta_a["series_id"] == meta_b["series_id"] and meta_a["portfolio_date"] == meta_b["portfolio_date"] == PERIOD, "pair_scope")
    need(meta_a["form"]=="NPORT-P" and meta_b["form"]=="NPORT-P/A" and meta_b["direct_prior_accession"]==meta_a["accession"], "pair_explicit_reference")
    need(datetime.fromisoformat(meta_a["accepted_at"]) < datetime.fromisoformat(meta_b["accepted_at"]) and meta_a["public_filing_date"] < meta_b["public_filing_date"], "pair_date_order")
    # Only classify an unchanged complete ordered source-position roster. A
    # changed/reordered roster is explicitly held, never zip-matched or
    # presumed to contain adds/removals. No derivative or repeated line merges.
    identical = (len(a)==len(b) and meta_a["position_container_sha256"]==meta_b["position_container_sha256"] and exact_position_vector(a)==exact_position_vector(b))
    if not identical:
        return [{"event":"held","reason":"changed_or_reordered_position_roster_requires_identity_review",
                 "before":[pointer(r) for r in a],"after":[pointer(r) for r in b],
                 "canonical_eligible":False,"first_public_disclosure":None,"latest_position_specific_update":None,
                 "trade_date":None,"effective_date":None}]
    result = []
    for x,y in zip(a,b):
        need(x["ordinal"]==y["ordinal"], "unchanged_ordinal")
        narrow=comparable(x) and comparable(y)
        result.append({"event":"unchanged_reported_source_ordinal","before":[pointer(x)],"after":[pointer(y)],
                       "source_relative_only":True,"portfolio_date":PERIOD,
                       "original_public_filing_date":meta_a["public_filing_date"],"amendment_public_filing_date":meta_b["public_filing_date"],
                       "original_accepted_at":meta_a["accepted_at"],"amendment_accepted_at":meta_b["accepted_at"],
                       "pair_first_observed_public_date":meta_a["public_filing_date"] if narrow else None,
                       "pair_latest_observed_position_update":meta_a["public_filing_date"] if narrow else None,
                       "narrow_source_comparison":narrow,"canonical_eligible":False,
                       "first_public_disclosure":None,"latest_position_specific_update":None,"trade_date":None,"effective_date":None})
    return result

def build(root, orig_tar, amend_tar, out):
    scope = read_rows(root/"stage0822/prior-scope-overlap.jsonl.gz")
    need(len(scope)==EXPECTED_ORIGINALS, "scope_count")
    need(all(len(x["prior_cache_vintages"])==1 and x["prior_cache_vintages"][0]["form"]=="NPORT-P/A" for x in scope), "amendment_scope")
    aa={x["accession"] for x in scope}
    bb={x["prior_cache_vintages"][0]["accession"] for x in scope}
    need(len(aa)==len(bb)==9 and aa.isdisjoint(bb), "unique_pair_scope")
    inp=root/"retained"
    before_all=base.ledger(inp/"before.gz",p82.OLD)
    before={k:before_all[k] for k in bb}
    del before_all
    after_all=base.ledger(inp/"after.gz",p82.NEW)
    after={k:after_all[k] for k in aa}
    need(all(after_all[k]==before[k] for k in bb), "unchanged_amendment_archive_pins")
    del after_all
    tree=p82.fund_tree(inp)
    prior_receipt=base.parse((root/"stage0822/receipt.json").read_bytes())
    for n,h in prior_receipt["payload_sha256"].items():
        need(base.file_sha(root/"stage0822"/n)==h,"prior_stage_pin")
    prior_filing={r["accession"]:r for r in read_rows(root/"stage0822/filings.jsonl.gz") if r["accession"] in aa}
    prior_rows={}
    for pp in sorted((root/"stage0822").glob("rows-*.jsonl.gz")):
        rr=read_rows(pp)
        if rr and rr[0]["accession"] in aa: prior_rows[rr[0]["accession"]]=rr
    need(set(prior_rows)==set(prior_filing)==aa,"prior_stage_scope")
    need(base.file_sha(orig_tar)==p82.SHARD and base.file_sha(amend_tar)==AMENDMENT_SHARD,"raw_shard_pin")
    counts=Counter(); filings=[]; observations=[]; rows=[]; holds=[]
    with tarfile.open(orig_tar) as ot, tarfile.open(amend_tar) as at:
        for s in sorted(scope,key=lambda x:x["accession"]):
            old=s["accession"]; new=s["prior_cache_vintages"][0]["accession"]
            prior_cache=s["prior_cache_vintages"][0]
            ra,rb=after[old],before[new]
            need(ra["form"]=="NPORT-P" and rb["form"]=="NPORT-P/A" and ra["cik"]==rb["cik"]==p82.CIK and ra["release_asset_sha256"]==p82.SHARD and rb["release_asset_sha256"]==AMENDMENT_SHARD,"pair_archive_scope")
            a,ar=materialize(ot,ra,inp,tree,None)
            b,br=materialize(at,rb,inp,tree,old)
            need(a["series_id"]==b["series_id"]==s["series_id"] and b["normalized_git_blob"]==prior_cache["normalized_git_blob"] and b["normalized_sha256"]==prior_cache["normalized_sha256"] and b["source_position_count"]==prior_cache["normalized_position_count"],"prior_cache_readback")
            pa=prior_filing[old]
            for k in ("source_sha256","compressed_member_sha256","normalized_git_blob","normalized_sha256","portfolio_date","public_filing_date","accepted_at","series_id","source_position_count"):
                need(a[k]==pa[k],"prior_original_filing_readback")
            need(len(ar)==len(prior_rows[old]),"prior_original_count")
            for x,y in zip(ar,prior_rows[old]):
                # Exact previous source row reproduction, except the separately
                # applied cross-vintage hold and disposition.
                need(x|{"holds":sorted(set(x["holds"])|{p82.OVERLAP}),"disposition":"held"}==y,"prior_original_row_readback")
            events=compare(a,ar,b,br)
            # Do not replace existing holds; retain all original source holds
            # plus the explicit owner-review release hold on BOTH vintages.
            for m,rr in ((a,ar),(b,br)):
                m["whole_filing_holds"]=sorted(set(m["whole_filing_holds"])|{PAIR_HOLD})
                filings.append(m)
                for x in rr:
                    x["intrinsic_source_holds"]=list(x["holds"])
                    if m["form"]=="NPORT-P": x["holds"]=sorted(set(x["holds"])|{p82.OVERLAP})
                    x["holds"]=sorted(set(x["holds"])|{PAIR_HOLD})
                    x["disposition"]="held"
                    holds.append(pointer(x)|{"holds":x["holds"]})
                    rows.append(x)
            observations.extend(events)
            counts["pairs"]+=1
            counts["original_rows"]+=len(ar)
            counts["amendment_rows"]+=len(br)
            counts["exact_unchanged_rosters"]+=all(e["event"]=="unchanged_reported_source_ordinal" for e in events)
            counts["unchanged_reported_ordinals"]+=sum(e["event"]=="unchanged_reported_source_ordinal" for e in events)
            counts["narrow_pair_date_observations"]+=sum(e.get("narrow_source_comparison",False) for e in events)
            counts["held_changed_rosters"]+=any(e["event"]=="held" for e in events)
    need(counts["original_rows"]==EXPECTED_ORIGINAL_ROWS and counts["amendment_rows"]==EXPECTED_AMENDMENT_ROWS,"scoped_position_denominator")
    ptrs=Counter((p["accession"],p["ordinal"]) for e in observations for p in e["before"]+e["after"])
    need(ptrs==Counter((r["accession"],r["ordinal"]) for r in rows) and all(n==1 for n in ptrs.values()),"exact_event_pointer_conservation")
    need(len(holds)==len(rows) and len(filings)==18,"held_denominator")
    for name,rs in (("filings",filings),("paired-source-ordinals",observations),("positions",rows),("hold-ledger",holds)):
        base.write_jsonl(out/(name+".jsonl.gz"),rs)
    receipt={"schema":"retained-nport-amendment-source-overlap-v1","packet_sha256":PACKET_SHA,
             "original_raw_shard_sha256":p82.SHARD,"amendment_raw_shard_sha256":AMENDMENT_SHARD,
             "prior_receipt_sha256":base.file_sha(root/"stage0822/receipt.json"),"scope_keys_sha256":base.key_pin(aa|bb),
             "counts":dict(counts),"source_positions_total":len(rows),"newly_materialized_amendment_rows":counts["amendment_rows"],
             "held_positions":len(holds),"canonical_candidate_rows":0,"canonical_admitted_rows":0,
             "scoped_remaining_unmaterialized":0,"first_public_disclosure_derived":0,"trade_or_effective_date_derived":0,
             "portfolio_date":PERIOD,"limitations":["Only these nine explicit SEC original-to-amendment references and scoped reported positions; no market denominator.",
             "No inference from SEC accession order, issuer name, source ID aliases, or missing rows. An identical reported roster does not resolve security identity or beneficial ownership.",
             "Pair-local observed public date/update only for narrowly comparable records, not complete position history. All holds remain for #75."],
             "payload_sha256":{p.name:base.file_sha(p) for p in sorted(out.iterdir())}}
    (out/"receipt.json").write_bytes(base.enc(receipt))
    return receipt

def prepare(packet, orig_tar, amend_tar, out):
    for name,pin in DEPS.items():
        need(base.file_sha(Path(__file__).with_name(name))==pin,"dependency_pin")
    need(not out.exists(),"immutable_output_exists")
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as d:
        tmp=Path(d)
        root=tmp/"input"; root.mkdir()
        stage=tmp/"stage"; stage.mkdir()
        unpack(packet,root)
        receipt=build(root,orig_tar,amend_tar,stage)
        stage.rename(out)
        return receipt

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("packet","original_tar","amendment_tar","output"):p.add_argument(n,type=Path)
    args=p.parse_args()
    print(json.dumps(prepare(args.packet,args.original_tar,args.amendment_tar,args.output),indent=2,sort_keys=True))
