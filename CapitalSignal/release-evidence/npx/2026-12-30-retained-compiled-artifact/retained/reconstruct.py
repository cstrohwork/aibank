#!/usr/bin/env python3
"""Reconstruct exact candidate bytes from checked-out retained public Git parts.
Offline only; no credentials, provider uploads, or deployment. Output must be a new file."""
import argparse, gzip, hashlib, json
from pathlib import Path
def sha(b): return hashlib.sha256(b).hexdigest()
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    a=p.parse_args()
    root=Path(__file__).resolve().parent
    m=json.loads((root/"retention-manifest.json").read_text())
    art=json.loads((root/"artifact-manifest.json").read_text())
    items=[]
    for i,part in enumerate(m["parts"]):
        assert part["name"]==f"worker.mjs.gz.part-{i:03}", "ordered part identity mismatch"
        b=(root/part["name"]).read_bytes()
        assert len(b)==part["bytes"] and sha(b)==part["sha256"], "part bytes mismatch"
        assert hashlib.sha1(f"blob {len(b)}\0".encode()+b).hexdigest()==part["git_sha"], "Git identity mismatch"
        items.append(b)
    packed=b"".join(items)
    assert len(packed)==m["gzip_bytes"] and sha(packed)==m["gzip_sha256"]
    module=gzip.decompress(packed)
    assert len(module)==m["module_bytes"] and sha(module)==m["module_sha256"]
    assert art["files"]["worker.mjs"]=={"bytes":len(module),"sha256":sha(module)}
    for name,meta in art["files"].items():
        if name=="worker.mjs": continue
        b=(root/name).read_bytes()
        assert len(b)==meta["bytes"] and sha(b)==meta["sha256"], name
    with a.output.open("xb") as out:
        out.write(module)
    print(json.dumps({"verified_parts":len(items),"module_bytes":len(module),"module_sha256":sha(module),"provider_upload":False,"hosted_acceptance":False}))
if __name__=="__main__": main()
