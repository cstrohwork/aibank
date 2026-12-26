#!/usr/bin/env python3
"""Offline smoke against exact retained inputs. No requests or writes."""
import copy
import json
import sys
from pathlib import Path
from verify_edinet_retained_r59 import audit, audit_bundle, digest, read_inputs

def main(root):
    pins=read_inputs(root)
    original_digests=[digest(value) for value in pins]
    r=audit(*pins)
    assert len(r["rows"])==4 and r["held_positions"]==4 and r["canonical_eligible"]==0
    assert audit(*pins)==r
    tests=2
    for i,b in enumerate(pins):
        mut=list(pins)
        mut[i]=b[:-1]+bytes([b[-1]^1])
        try: audit(*mut)
        except ValueError as e: assert "external pin mismatch" in str(e); tests+=1
        else: raise AssertionError("tamper admitted")
    fs={f["document_id"]:f for f in json.loads(pins[1])+json.loads(pins[3])}
    env=json.loads(pins[4])
    bundle={k:v.encode() for k,v in env["files"].items()}
    # A rehashed payload still cannot be admitted as an ordinary position;
    # direct semantic check is independent of the externally pinned manifest.
    for field,value in (("shares","967700"),("portfolio_as_of_date","2026-04-15"),("trade_date","2026-04-15"),("reported_share_class","ordinary"),("reported_isin","JP0000000000")):
        b=copy.deepcopy(bundle)
        p=json.loads(b["positions.jsonl"])
        p[field]=value
        b["positions.jsonl"]=(json.dumps(p,sort_keys=True)+"\n").encode()
        m=json.loads(b["manifest.json"])
        m["files"]["positions.jsonl"].update(bytes=len(b["positions.jsonl"]),sha256=digest(b["positions.jsonl"]))
        b["manifest.json"]=json.dumps(m).encode()
        try: audit_bundle(b,digest(b["manifest.json"]),fs)
        except ValueError as e: assert "unsafe legacy field" in str(e);tests+=1
        else: raise AssertionError("unsafe injected semantic field")
    assert [digest(value) for value in read_inputs(root)]==original_digests
    tests+=1
    print(f"{tests} positive/replay/fail-closed/immutable-input tests passed")
if __name__=="__main__":
    main(Path(sys.argv[1]))
