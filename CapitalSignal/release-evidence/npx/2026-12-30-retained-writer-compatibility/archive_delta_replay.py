"""Read-only exact changed-archive proof; unchanged catalogue pins externally verified.
Uses existing calendar_cutoff_ledger functions. No network or writes except stdout.
"""
import argparse
import gzip
import io
import json
from pathlib import Path
from calendar_cutoff_ledger import (ARCH,MAX_EXPANDED,PARTS,digest,extract,git_blob,is_pin,read_json,sha,validate_manifest)

def read_archive(path,p):
    raw=path.read_bytes()
    if len(raw)!=p["compressed_bytes"] or git_blob(raw)!=p["git_blob"] or sha(raw)!=p["sha256"]:
        raise ValueError("exact archive bytes mismatch")
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as f:
        full=f.read(MAX_EXPANDED+1)
    if len(full)>MAX_EXPANDED:raise ValueError("archive expansion bound")
    obj=read_json(full)
    rows,stats=extract(ARCH,obj)
    exact={k:obj[k] for k in rows}
    return exact,stats,sum(is_pin(v[0]) for v in rows.values())

def main(a):
    old,new=[validate_manifest(read_json(Path(p).read_bytes())) for p in (a.old_manifest,a.new_manifest)]
    if old["main_commit"]==new["main_commit"] or old["pins"][ARCH]==new["pins"][ARCH]:
        raise ValueError("not a changed archive")
    if any(old["pins"][k]!=new["pins"][k] for k in PARTS):
        raise ValueError("catalogue changed: actual full reconciliation required")
    prev,ps,pp=read_archive(a.old_archive,old["pins"][ARCH])
    curr,cs,cp=read_archive(a.new_archive,new["pins"][ARCH])
    changes={k:{"old":prev.get(k),"new":curr.get(k)} for k in sorted(set(prev)|set(curr)) if prev.get(k)!=curr.get(k)}
    return {"schema":"npx-exact-changed-archive-target-replay-v1","old_main":old["main_commit"],"new_main":new["main_commit"],
            "old_archive":old["pins"][ARCH],"new_archive":new["pins"][ARCH],"unchanged_catalogue_pins":{k:new["pins"][k] for k in PARTS},
            "old_archive_statistics":ps,"new_archive_statistics":cs,"old_target_pin_count":pp,"new_target_pin_count":cp,
            "old_target_archive_exact_metadata_sha256":digest(prev),"new_target_archive_exact_metadata_sha256":digest(curr),
            "old_target_archive_roster_sha256":digest(sorted(prev)),"new_target_archive_roster_sha256":digest(sorted(curr)),
            "exact_complete_changed_npx_accession_count":len(changes),"exact_complete_changed_npx_accessions_sha256":digest(changes),"changes":changes,
            "catalogue_bytes_reused_by_prior_verified_exact_git_pin_not_reread":True,
            "whole_year_ledger_unchanged_if_prior_catalogue_pin_proof_valid":not changes,
            "calendar_close_accepted":False,"actual_sec_requests":0,"actual_shared_writes":0,"actual_canonical_admission":0}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("old_manifest","new_manifest","old_archive","new_archive"):
        p.add_argument("--"+name.replace("_","-"),required=True,type=Path)
    print(json.dumps(main(p.parse_args()),indent=2,sort_keys=True))
