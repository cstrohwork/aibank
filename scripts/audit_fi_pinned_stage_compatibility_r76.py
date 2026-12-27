#!/usr/bin/env python3
"""Cross-PR actual retained FI stage replay against #469 pinned acceptance guard."""
import argparse, hashlib,json,os,shutil,tempfile,time
from pathlib import Path
from zipfile import ZipFile
PINS={"artifact":"e66502e7b2782dfe38c6fa80e405cd26ff554c2e5c44c6c4b9a9ca5a95895cf2","manifest":"f27c3a3e23035b1619770da5be4cc66760e8c5634f0a49e8bf45a0a4cce472ee","fi_code_git":"ddb155a7bc73eedf5a662902ff0d9875c450c83e","guard_code_git":"c024371747bea66929445ad72147be07dd44729c"}
def sha(b):return hashlib.sha256(b).hexdigest()
def filehash(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def gitblob(path):
    b=Path(path).read_bytes();return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def main():
    p=argparse.ArgumentParser();p.add_argument("artifact",type=Path);p.add_argument("receipt",type=Path);a=p.parse_args()
    import stage_fi_ucits as fi
    import international_ownership_stage as guard
    assert gitblob(fi.__file__)==PINS["fi_code_git"] and gitblob(guard.__file__)==PINS["guard_code_git"]
    assert filehash(a.artifact)==PINS["artifact"]
    start=time.monotonic()
    with tempfile.TemporaryDirectory(prefix="fi-pinned-replay-") as tmp:
        root=Path(tmp);d=root/"stage";d.mkdir()
        with ZipFile(a.artifact) as z:
            desc=json.loads(z.read("capture/descriptor.json"))
            assert sha(z.read("capture/license.html"))==desc["license_sha256"]
            base=next(n.rsplit("/",1)[0] for n in z.namelist() if n.endswith("/entities.jsonl"))
            for name in ("manifest.json","source.zip","source_documents.jsonl","entities.jsonl","securities.jsonl","positions.jsonl","quarantine.jsonl"):
                with z.open(base+"/"+name) as src,(d/name).open("wb") as dst:shutil.copyfileobj(src,dst)
        manifest=d/"manifest.json";original_manifest=manifest.read_bytes();assert sha(original_manifest)==PINS["manifest"]
        m=json.loads(original_manifest);initial={n:filehash(d/n) for n in m["files"]}
        assert all(initial[n]==v["sha256"] for n,v in m["files"].items())
        raw,doc,positions,entities,securities,quarantines,summary=fi.parse(d/"source.zip",desc)
        assert len(positions)==116720 and len(quarantines)==40381
        args=(d,fi.SOURCE,raw,".zip",doc,positions,entities,securities,quarantines)
        # Actual independent source parser output, complete same-byte exact vintage pin.
        guard.verify_existing_vintage(*args,expected_manifest_sha256=PINS["manifest"])
        tests={}
        def reject(label,fn):
            try:fn()
            except guard.StageError as e:tests[label]=str(e)
            else:raise AssertionError("unexpected acceptance: "+label)
        reject("wrong_external_pin",lambda:guard.verify_existing_vintage(*args,expected_manifest_sha256="0"*64))
        # Same-length literal mutation in one raw position JSONL record, no manifest update.
        target=d/"positions.jsonl"
        with target.open("r+b") as f:
            first=f.readline();assert b'"shares": null' in first
            changed=first.replace(b'"shares": null',b'"shares": 1234',1);assert len(changed)==len(first)
            f.seek(0);f.write(changed)
        try:
            reject("same_length_position_mutation",lambda:guard.verify_existing_vintage(*args,expected_manifest_sha256=PINS["manifest"]))
            # The tampered payload and matching recomputed manifest digest still cannot override external pin.
            mm=json.loads(original_manifest);mm["files"]["positions.jsonl"]["sha256"]=filehash(target)
            manifest.write_text(json.dumps(mm,sort_keys=True,indent=2)+"\n")
            reject("jointly_rehashed_position_manifest_pin",lambda:guard.verify_existing_vintage(*args,expected_manifest_sha256=PINS["manifest"]))
            reject("jointly_rehashed_position_manifest_unpinned_parse",lambda:guard.verify_existing_vintage(*args))
        finally:
            with target.open("r+b") as f:f.write(first)
            manifest.write_bytes(original_manifest)
        # First actual retrieval preserved; altered source portfolio metadata rejected.
        changed_doc=dict(doc);changed_doc["portfolio_as_of_date"]="2026-06-30"
        reject("replayed_wrong_portfolio",lambda:guard.verify_existing_vintage(d,fi.SOURCE,raw,".zip",changed_doc,positions,entities,securities,quarantines,expected_manifest_sha256=PINS["manifest"]))
        # Original immutable stage is byte-identical (all six payloads + manifest).
        assert sha(manifest.read_bytes())==PINS["manifest"] and all(filehash(d/n)==h for n,h in initial.items())
        result={"schema":"fi_cross_pr_pinned_stage_acceptance_r76","pins":PINS,"source_parser_commit":"fe45b82ca838528ee9eb2818d580b64b51073062","guard_commit":"b97426fae92ee40ce99171fa36b8f8c3e90b5352","source_artifact_id":17680581748,"portfolio_as_of_date":doc["portfolio_as_of_date"],"exact_source_stage_counts":m["counts"],"positive_actual_full_replay":True,"negative_rejections":tests,"payloads_original_restored":len(initial)+1,"marketwide_denominator":None,"new_source_gets":0,"new_source_rows":0,"canonical_writes":0,"canonical_admitted":0,"scope":"Read-only actual parser and #469 external-pin compatibility gate for one retained March FI artifact. Mutations affect only disposable local copies; no new source acquisition or canonical loader approval. Native legal/security master, shares and production unverified."}
    a.receipt.write_text(json.dumps(result,sort_keys=True,indent=2)+"\n");print(json.dumps(result,sort_keys=True));print(f"elapsed={time.monotonic()-start:.3f}s")
if __name__=="__main__":main()
