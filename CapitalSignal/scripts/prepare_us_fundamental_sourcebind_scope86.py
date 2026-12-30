"""Reparse the retained originals behind #651. No network, SQL or approval.

Provide the unmodified private Scope85 pack and either the pinned retained
TAR or its six content-verified members. Never extract arbitrary TAR paths.
"""
import argparse
from decimal import Decimal
from hashlib import sha1, sha256
from pathlib import Path
import gzip
import json
import re
import sys
import tarfile

from lxml import etree as et

PARENT = "bcc3b28d8599bff89179a57f9c024ea369363745"
PIN = "a63370e64da928fa2012b4bd113cae8eea19fbb604a74d5c141ae2b0de042976"
SHARD = "8e403f57947d9987cee7889d103adf2abfcf2c611dba4cb837278d97aa408331"
X = "{http://www.xbrl.org/2003/instance}"
IX = "{http://www.xbrl.org/2013/inlineXBRL}"
USD = "{http://www.xbrl.org/2003/iso4217}USD"
TRANS = "{http://www.xbrl.org/inlineXBRL/transformation/"
FORMS = {TRANS+"2020-02-12}num-dot-decimal", TRANS+"2015-02-26}numdotdecimal"}
EPS = {"EarningsPerShareBasic","EarningsPerShareDiluted"}


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(data):
    return sha256(data).hexdigest()


def encode(obj):
    return (json.dumps(obj,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()


def pack_at(path):
    receipt = (path/"receipt.json").read_bytes()
    check(sha(receipt)==PIN, "pack receipt")
    result = {}
    for name, info in json.loads(receipt)["files"].items():
        b = (path/name).read_bytes()
        check(len(b)==info["bytes"] and sha(b)==info["sha256"], "payload drift")
        result[name[:-5]] = json.loads(b)
    return result


def members(sources, shard, directory):
    names = {f"history/raw/2026/{cik}/{p['source']['accession']}.txt.gz":cik
             for cik,p in sources.items()}
    check(len(names)==6 and (shard is None) != (directory is None), "source mode")
    if directory is not None:
        return {cik:(directory/Path(name).name).read_bytes() for name,cik in names.items()}
    data = {}
    with shard.open("rb") as f:
        check(sha(f.read())==SHARD,"archive pin")
        f.seek(0)
        with tarfile.open(fileobj=f,mode="r:") as t:
            for m in t:
                if m.name not in names:
                    continue
                cik = names[m.name]
                check(m.isfile() and cik not in data and
                      m.size==sources[cik]["archive_member_pin"]["bytes"],"member identity")
                data[cik] = t.extractfile(m).read()
    check(data.keys()==sources.keys(),"missing originals")
    return data


def parse(data, ref):
    pin, s = ref["archive_member_pin"], ref["source"]
    check(ref["archive_shard_sha256"]==SHARD and len(data)==pin["bytes"] and
          sha(data)==pin["sha256"] and sha1(b"blob %d\0"%len(data)+data).hexdigest()==pin["git_blob"],
          "member pin")
    raw = gzip.decompress(data)
    check(len(raw)==s["raw_bytes"] and sha(raw)==s["raw_sha256"],"submission")
    header, *docs = raw.split(b"<DOCUMENT>\n")
    check(sha(header)==s["header_sha256"] and len(docs)==s["submission_documents"],"header")
    fields = {"ACCESSION NUMBER:":s["accession"], "CENTRAL INDEX KEY:":s["cik"],
              "CONFORMED SUBMISSION TYPE:":"10-Q",
              "CONFORMED PERIOD OF REPORT:":s["filing_report_period"].replace("-",""),
              "FILED AS OF DATE:":s["official_filing_date"].replace("-",""),
              "<ACCEPTANCE-DATETIME>":re.sub("[^0-9]","",s["acceptance_local_sec"])}
    for key, expected in fields.items():
        found = re.findall(r"^\s*"+re.escape(key)+r"[ \t]*(\S+)",header.decode("ascii"),re.M)
        check(found==[expected], "SEC "+key)
    prefix = ("<TYPE>10-Q\n<SEQUENCE>1\n<FILENAME>"+s["primary_filename"]+"\n").encode()
    check(docs[0].startswith(prefix) and s["form"]=="10-Q", "primary identity")
    primary = docs[0].split(b"<XBRL>",1)[1].split(b"</XBRL>",1)[0].strip()
    check(len(primary)==s["primary_document_bytes"] and sha(primary)==s["primary_document_sha256"],
          "primary bytes")
    root = et.fromstring(primary,et.XMLParser(resolve_entities=False,no_network=True,recover=False))
    check(not root.getroottree().docinfo.doctype, "DTD")
    return root


def expanded(n, name):
    prefix, local = name.split(":")
    return "{"+n.nsmap[prefix]+"}"+local


def amount(n):
    if len(n):
        child = n[0]
        def attrs(e):
            return {k:v for k,v in e.attrib.items() if k not in ("name","id")}
        check(len(n)==1 and child.tag==n.tag and not len(child) and attrs(child)==attrs(n)
              and not (n.text or "").strip() and not (child.tail or "").strip()
              and {e.get("name") for e in (n,child)}=={"us-gaap:"+tag for tag in EPS}
              and n.nsmap["us-gaap"]==child.nsmap["us-gaap"],"EPS nesting")
        n = child
    fmt = n.get("format")
    check(fmt is None or expanded(n,fmt) in FORMS, "transform")
    text = (n.text or "").strip()
    check(re.fullmatch(r"(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]+)?",text)
          and (fmt or "," not in text) and n.get("sign") in (None,"-"),"lexical amount")
    return Decimal(text.replace(",","")).scaleb(int(n.get("scale","0"))) * (-1 if n.get("sign") else 1)


def unit_ok(unit, expected):
    check(unit.tag==X+"unit","unit tag")
    tags = [e.tag for e in unit.iterdescendants()]
    measures = [expanded(e,e.text.strip()) for e in unit.iter(X+"measure")]
    if expected=="USD":
        return tags==[X+"measure"] and measures==[USD]
    structure = ["divide","unitNumerator","measure","unitDenominator","measure"]
    return expected=="USD/shares" and tags==[X+t for t in structure] and measures==[USD,X+"shares"]


def matches(ctx, cik, t):
    if ctx.tag!=X+"context" or any(e.tag in (X+"segment",X+"scenario") for e in ctx.iter()):
        return False
    entity = ctx.find(X+"entity/"+X+"identifier")
    return (entity is not None and entity.text==cik and entity.get("scheme")=="http://www.sec.gov/CIK"
            and ctx.findtext(X+"period/"+X+"startDate")==t["start"]
            and ctx.findtext(X+"period/"+X+"endDate")==t["end"])


def digest(n):
    return sha(et.tostring(n,encoding="utf-8",with_tail=False))


def verify(root, ids, facts, item, s):
    o = item["observation"]
    t, loc = o["cache_tuple"],o["placement"]
    check(o["cik"]==s["cik"] and o["period_type"]=="quarterly"
          and t["accn"]==o["source_accession"]==s["accession"]
          and t["filed"]==o["source_filing_date"]==s["official_filing_date"]
          and t["start"]==o["period_start"] and t["end"]==o["period_end"],"identity")
    occurrences = o.get("original_fact_witness",o)["occurrences"]
    expected = {x["fact_id"]:x for x in occurrences}
    check(len(expected)==len(occurrences)>0,"duplicate occurrence")
    seen = {}
    for n in facts.get(t["taxonomy"]+":"+t["tag"],[]):
        ctx = ids[n.get("contextRef")]
        if not matches(ctx,s["cik"],t):
            continue
        fid = n.get("id")
        check(fid in expected and fid not in seen and ids[fid] is n,"unexpected occurrence")
        w = expected[fid]
        unit = ids[n.get("unitRef")]
        ns = n.nsmap[t["taxonomy"]]
        check(ns==w.get("taxonomy_namespace",w.get("namespace")) and
              re.fullmatch(r"https?://fasb.org/us-gaap/[0-9]{4}",ns)
              and n.get("contextRef")==w.get("context_id",w.get("context"))
              and n.get("unitRef")==w.get("unit_id",w.get("unit_ref"))
              and n.get("decimals")==w["decimals"] and unit_ok(unit,t["unit"]), "fact attributes")
        value = amount(n)
        check(value==Decimal(str(t["val"]))==Decimal(w.get("numeric_value",w.get("value"))),
              "conflicting numeric value")
        fingerprints = {k:digest(v) for k,v in (("fact",n),("context",ctx),("unit",unit))}
        for k,h in fingerprints.items():
            field = k+"_element_serialized_sha256"
            if field in w:
                check(w[field]==h,"element drift")
        seen[fid] = fingerprints
    check(seen.keys()==expected.keys(),"missing occurrence")
    displayed = loc["displayed_fact_id"]
    node = ids[displayed]
    check(sha(encode(expected[displayed]))==item["displayed_sha256"] and
          not any(e.tag==IX+"hidden" for e in node.iterancestors()),"displayed occurrence")
    table = next(node.iterancestors("{http://www.w3.org/1999/xhtml}table"))
    row = next(node.iterancestors("{http://www.w3.org/1999/xhtml}tr"))
    check(root.getroottree().getpath(table)==loc["table_locator"] and
          digest(table)==loc["table_serialized_sha256"] and
          digest(row)==loc["row_serialized_sha256"],"statement placement")
    return dict(facts=seen, displayed=displayed, placement=loc, raw_sha256=s["raw_sha256"],
                accession=s["accession"],cik=s["cik"],value=str(t["val"]),unit=t["unit"])


def build(pack, shard=None, directory=None):
    p = pack_at(pack)
    blobs = members(p["sources"],shard,directory)
    evidence, counts = {}, {}
    for cik,ref in p["sources"].items():
        root = parse(blobs[cik],ref)
        ids, facts = {}, {}
        for n in root.iter():
            if n.get("id"):
                check(n.get("id") not in ids,"duplicate ID")
                ids[n.get("id")] = n
            if n.tag==IX+"nonFraction":
                facts.setdefault(n.get("name"),[]).append(n)
        selected = {k:v for k,v in p["operands"].items() if v["observation"]["cik"]==cik}
        for k,item in selected.items():
            check(k==item["observation"]["observation_id"],"operand identity")
            evidence[k] = verify(root,ids,facts,item,ref["source"])
        counts[cik] = dict(observations=len(selected),occurrences=sum(len(evidence[k]["facts"]) for k in selected))
    bindings = {}
    excluded = {r["output_sha256"] for r in p["exclusions"]}
    for m in p["metrics"]:
        key = sha(encode(m))
        check(key not in excluded and key not in bindings and m["operand_ids"]
              and all(evidence[k]["accession"]==m["source_accession"] and
                      evidence[k]["cik"]==m["cik"] for k in m["operand_ids"]), "metric binding")
        bindings[key] = [sha(encode(evidence[k])) for k in m["operand_ids"]]
    refs = sum(map(len,bindings.values()))
    check((len(bindings),len(excluded),len(evidence),refs)==(55,161,50,130)
          and set(evidence)=={k for m in p["metrics"] for k in m["operand_ids"]},"coverage")
    proof = encode(dict(evidence=evidence,bindings=bindings))
    receipt = dict(version="cs227-sourcebind-86.1.0",parent=PARENT,pack_sha256=PIN,
                   retained_shard_sha256=SHARD,source_mode="full_shard" if shard else "pinned_members",
                   sources=counts,displayed=len(evidence),occurrences=sum(v["occurrences"] for v in counts.values()),
                   denominator=216,excluded=len(excluded),source_linked=len(bindings),references=refs,
                   proof_sha256=sha(proof),admitted=0,approved=False,sql_status="not_run",
                   limits="Original reparse for #651 only. Preserve all exclusions. Independent review pending.")
    return encode(receipt),proof


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--pack",type=Path,required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--shard",type=Path)
    mode.add_argument("--directory",type=Path)
    parser.add_argument("--proof",type=Path,required=True)
    args = parser.parse_args()
    receipt, proof = build(args.pack,args.shard,args.directory)
    with args.proof.open("xb") as f:
        f.write(proof)
    sys.stdout.buffer.write(receipt)
