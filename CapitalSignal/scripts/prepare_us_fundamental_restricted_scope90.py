"""Detached native review inputs and a disjoint #227 decision ledger for #84.

Only exact metric keys may be used. Native views are a separate statement
review surface, never a fallback. No acquisition, SQL, serving or admission.
"""
import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import sys

import prepare_us_fundamental_currentgate_scope89 as prior
from prepare_us_fundamental_pilotbind_scope87 import check, encode, sha

PIN = "db749e02c2c4dfa7148daa5ee844a1c8190329c519ffada829fcccb763f679c7"
PARENT = "0e2266a313a581151aa02e80035701475d309361"
VERSION = "cs227-restricted-90.1.0"


def load_pack(root):
    data = (root/"receipt.json").read_bytes()
    check(sha(data)==PIN,"previous receipt")
    meta = json.loads(data)
    blobs = {k:(root/k).read_bytes() for k in meta["files"]}
    prior.six.verify(root,dict(blobs,**{"receipt.json":data}))
    check({k:sha(b) for k,b in blobs.items()}==meta["files"],"previous payload")
    return meta,blobs


def decisions(metrics, exclusions, operands):
    index = {}
    used = set()
    for name,rows in (("metrics",metrics),("exclusions",exclusions)):
        for slot,row in enumerate(rows):
            if name=="metrics":
                key = prior.pilot.key(row)
                check(row["status"]=="available" and row["value"] is not None and
                      row["currency"]=="USD" and row["input_ids"],"metric")
                used.update(row["input_ids"])
            else:
                key = tuple(row["key"])
                check(row["value"] is None and row["reason"] and row["status"]!="available",
                      "held numeric")
            check(len(key)==len(prior.pilot.FIELDS) and key not in index,"decision key")
            index[key] = dict(key=key,layer=name,slot=slot,sha256=sha(encode(row)),
                              value=row["value"],status=row["status"],reason=row.get("reason"))
    check(len(metrics)==298 and len(exclusions)==310 and used==operands.keys()
          and len(used)==189,"decision coverage")
    return [index[k] for k in sorted(index)]


def locate(root,path):
    for part in path:
        root = root[part]
    return root


def history_slots(h):
    for table,rows in h["statements"].items():
        for name,values in rows.items():
            yield ("statements",table,name),values
    for name,values in h["derived"].items():
        yield ("derived",name),values


def remap(h):
    """Keep shared references once and prove each surviving cell still resolves identically."""
    original = h["sources"]
    used = set()
    cells = []
    total = 0
    for _,values in history_slots(h):
        check(len(values)==len(h["periods"]),"period axis")
        total += len(values)
        for cell in values:
            if cell is None:
                continue
            check(len(cell)==5 and cell[4] and all(type(i) is int and 0<=i<len(original)
                  for i in cell[4]),"source index")
            used.update(cell[4])
            cells.append(cell)
    ordered = sorted(used)
    h["sources"] = [original[i] for i in ordered]
    positions = {old:new for new,old in enumerate(ordered)}
    for cell in cells:
        refs = [original[i] for i in cell[4]]
        cell[4] = [positions[i] for i in cell[4]]
        check(refs==[h["sources"][i] for i in cell[4]],"reference drift")
    return dict(history_slots=total,history_retained=len(cells),sources_before=len(original),
                sources_retained=len(used))


def coverage(v):
    n = v["normalized"]
    rows = [r for items in n["statements"].values() for r in items]
    check(len(rows)==n["coverage"]["catalog_metrics"]==40 and all(
          (r["status"]=="available")==(r["observation"] is not None) for r in rows),"coverage")
    return sum(r["observation"] is not None for r in rows)


def suppress(v,cik,freq,guards):
    h,n,s = v["statement_history"],v["normalized"],v["summary"]
    end = n["period_end"]
    check(end==s["period_end"] and end in h["periods"] and s["cik"]==n["cik"]==cik and
          s["frequency"]==n["period_type"]==freq and len(set(h["periods"]))==8,"view")
    check(all(x is None for layer in (v["multiples"],s) for x in layer["multiples"].values()),
          "market fallback")
    before = coverage(v)
    check(before==n["coverage"]["available"] and n["coverage"]==s["statement_coverage"],"before")
    reasons,blocked = {},[]
    controls = []
    for item in guards["history"]:
        key,path = item["key"],item["path"]
        if key[:2]!=[cik,freq]:
            continue
        cell = locate(h,path)
        check(key[2:]==[h["periods"][path[-1]],path[-2]] and tuple(key) not in reasons and
              cell and sha(encode(cell))==item["cell_sha256"] and
              [h["sources"][i] for i in cell[4]]==item["refs"],"held history")
        reasons[tuple(key)] = item["reason"]
        blocked.append({tuple(r) for r in item["refs"]})
        locate(h,path[:-1])[path[-1]] = None
        controls.append(dict(key=key,path=["statement_history"]+path,value=None,
                             reason=item["reason"],source_sha256=item["cell_sha256"]))
    for key,path,pin in guards["aliases"]:
        if key[:2]!=[cik,freq]:
            continue
        target = locate(v,path[:-1])
        check(key[2]==end and tuple(key) in reasons and target[path[-1]] and
              sha(encode(target[path[-1]]))==pin,"alias drift")
        if path[0]=="normalized":
            check(target["metric"]==key[3] and path[-1]=="observation","normalized alias")
            target["status"] = "unavailable"
        else:
            check(path[0]=="summary" and path[-1]==key[3],"summary alias")
        target[path[-1]] = None
        controls.append(dict(key=key,path=path,value=None,reason=reasons[tuple(key)],source_sha256=pin))

    def safe(name,period,refs):
        check((cik,freq,period,name) not in reasons,"held name still visible")
        available = {tuple(r) for r in refs}
        check(not any(group<=available for group in blocked),"held dependencies still visible")

    counts = remap(h)
    for path,values in history_slots(h):
        for i,cell in enumerate(values):
            if cell is not None:
                safe(path[-1],h["periods"][i],[h["sources"][j] for j in cell[4]])
    for slot in ("observations","facts","derived"):
        for name,item in s[slot].items():
            if item is not None:
                refs = [item] if slot=="facts" else item["inputs"]
                safe(name,end,map(prior.cells.compact,refs))
    for rows in n["statements"].values():
        for row in rows:
            item = row["observation"]
            if item is not None:
                safe(row["metric"],end,map(prior.cells.compact,item["inputs"]))
    after = coverage(v)
    n["coverage"]["available"] = after
    s["statement_coverage"] = dict(n["coverage"])
    counts.update(normalized_before=before,normalized_retained=after,history_held=len(reasons),
                  aliases=len(controls)-len(reasons),normalized_slots=40)
    return controls,counts


def build(manifest,projection,root):
    meta,blobs = load_pack(root)
    check(sha(manifest.read_bytes())==meta["generation"]["manifest_sha256"]==
          prior.pilot.MANIFEST,"manifest")
    docs,index = prior.cells.projection(projection,manifest)
    check(meta["projection"]==prior.cells.PROJECTION and all(
          index["generation"][k]==meta["generation"][k] for k in ("source_revision","sha256")),
          "generation")
    guards = json.loads(blobs["native_holds.json"])
    files = {k:blobs[k] for k in ("metrics.json","exclusions.json","operands.json")}
    ledger = decisions(*(json.loads(v) for v in files.values()))
    files["decisions.json"] = encode(ledger)
    controls,originals,views = [],[],[]
    totals = Counter()
    for issuer in index["issuers"]:
        cik = issuer["cik"]
        source = docs[cik]
        data = {}
        for freq,raw in source["views"].items():
            for i,table in enumerate(raw["filed"]):
                originals.append(dict(issuer_file=issuer["file"],path=["views",freq,"filed",i],
                                      sha256=sha(encode(table)),**{k:table[k] for k in
                                      ("cik","accession","filed","form","period_end","statement","source_url")}))
            view = {k:deepcopy(raw[k]) for k in ("normalized","summary","statement_history","multiples")}
            nulls,counts = suppress(view,cik,freq,guards)
            totals.update(counts)
            controls.extend(nulls)
            views.append(dict(cik=cik,frequency=freq,period_end=view["summary"]["period_end"],
                              history_end=view["statement_history"]["periods"][0],**counts))
            data[freq] = view
        files[cik+".json"] = encode(dict(version=VERSION,cik=cik,as_of=index["as_of"],
                                       source_sha256=issuer["sha256"],views=data))
    check(len(controls)==50 and totals["history_held"]==30 and totals["aliases"]==20
          and len(originals)==24 and len(views)==8,"inventory")
    files["holds.json"] = encode(controls)
    files["filed_pointers.json"] = encode(originals)
    files["receipt.json"] = encode(dict(version=VERSION,parent=PARENT,prior=PIN,
          projection=meta["projection"],generation=meta["generation"],views=views,totals=totals,
          filed_pointers=len(originals),cutoff=meta["cutoff"],projection_as_of=index["as_of"],
          denominator=len(ledger),metrics=meta["metrics"],operands=meta["operands"],
          exclusions=meta["exclusions"],fields=prior.pilot.FIELDS,approved=False,admitted=0,
          limits="Exact decisions only. No native, filed, older-period or market fallback. "
                 "Detached actuals for review only. No forward or live serving coverage.",
          files={k:sha(v) for k,v in files.items()}))
    return files


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    for name in ("manifest","projection","prior"):
        parser.add_argument("--"+name,type=Path,required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--out",type=Path)
    group.add_argument("--verify",type=Path)
    args = parser.parse_args()
    pack = build(args.manifest,args.projection,args.prior)
    if args.out:
        args.out.mkdir(mode=0o700)
        for name,payload in pack.items():
            with (args.out/name).open("xb") as handle:
                handle.write(payload)
    prior.six.verify(args.verify or args.out,pack)
    sys.stdout.buffer.write(pack["receipt.json"])
