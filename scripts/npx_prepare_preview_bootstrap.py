#!/usr/bin/env python3
"""Reproducible optional nonproduction preview build from exact accepted release
pins. No downloads, deployments, account changes, auth cache, row data or writes
to shared paths. Release metadata bytes must be obtained/read back separately.
"""
import argparse,base64,gzip,hashlib,json,re
from pathlib import Path

PREFIX="/* Nonproduction, opt-in authenticated preview candidate. No deployment or route activation. */\nexport const PREVIEW_CANDIDATE=Object.freeze("
SUFFIX=");\n"
def sha(b):return hashlib.sha256(b).hexdigest()
def req(ok,msg):
    if not ok:raise ValueError(msg)

def build(candidate,receipt,source,out):
    raw=Path(candidate).read_bytes();proof=json.loads(Path(receipt).read_text())
    req(len(raw)==proof["bundle_bytes"] and sha(raw)==proof["bundle_sha256"],"exact gated candidate module required")
    text=raw.decode("utf-8")
    req(text.startswith(PREFIX) and text.endswith(SUFFIX),"unexpected immutable candidate module")
    cfg=json.loads(text[len(PREFIX):-len(SUFFIX)])
    req(set(cfg)=={"releaseTag","assets","staticText"} and cfg["releaseTag"]==proof["release_tag"],"mixed or modified candidate")
    pins={a["name"]:a for a in cfg["assets"]}
    req(len(pins)==len(cfg["assets"])==45 and all(re.fullmatch(r"[0-9a-f]{64}",a["sha256"]) for a in pins.values()),"exact existing serving roster")
    names=sorted(n for n in pins if n in {"serving-index.json","npx-search.bin"} or n.endswith(".root.json"))
    req(len(names)==17,"complete index, 14 route roots and two search assets required")
    embedded={};rows=[]
    for n in names:
        a=pins[n];p=Path(source)/n;size=a["bytes"]
        req(0<size<=(1_500_000 if n=="npx-search.bin" else 256001) and p.stat().st_size==size,"metadata size mismatch "+n)
        b=p.read_bytes()
        req(sha(b)==a["sha256"],"metadata SHA mismatch "+n)
        embedded[n]=base64.b64encode(b).decode("ascii")
        rows.append({"name":n,"bytes":size,"sha256":sha(b)})
    req(sum(a["bytes"] for a in rows)<=2_500_000,"bootstrap size limit")
    cfg["bootstrap"]=embedded
    module=(PREFIX+json.dumps(cfg,ensure_ascii=True,separators=(",",":"))+SUFFIX).encode()
    packed=gzip.compress(module,mtime=0)
    # This is an estimate for the generated module alone, not a Wrangler
    # upload, full Worker bundle measurement or deployed CPU budget.
    req(len(packed)<=2_000_000,"bootstrap compressed-module budget exceeded")
    with Path(out).open("xb") as f:f.write(module)
    return {"scope":"Nonproduction deterministic optional metadata bootstrap, no deployment or auth authority","source_bundle_sha256":sha(raw),"source_bundle_bytes":len(raw),"release_tag":cfg["releaseTag"],"serving_index_sha256":pins["serving-index.json"]["sha256"],"embedded_assets":rows,"embedded_raw_bytes":sum(a["bytes"] for a in rows),"generated_module_bytes":len(module),"generated_module_sha256":sha(module),"generated_module_gzip_bytes_estimate":len(packed),"gzip_note":"Generated module alone; full Worker upload/CPU and hosted performance must be independently validated"}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("candidate","receipt","source","out"):p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args();print(json.dumps(build(a.candidate,a.receipt,a.source,a.out),indent=2))
