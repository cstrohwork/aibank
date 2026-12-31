"""Generate a two-line shared-writer fix proposal from exact current source.
This module does not apply the patch, run workflow commands, or dispatch.
Only the existing SEC Pipeline Failure Recovery owner may review/apply it.
"""
import argparse, difflib, hashlib, json, re
from pathlib import Path

OLD_ARTIFACT="            CapitalSignal/data/history/archive_state.json.gz\n            CapitalSignal/data/history/status.json\n            CapitalSignal/data/history/raw/\n"
NEW_ARTIFACT=OLD_ARTIFACT.replace("            CapitalSignal/data/history/raw/\n","            CapitalSignal/data/history/catalogue/\n            CapitalSignal/data/history/raw/\n")
OLD_ADD="          git add CapitalSignal/data/history/archive_state.json.gz CapitalSignal/data/history/status.json CapitalSignal/data/history/normalized/\n"
NEW_ADD="          git add CapitalSignal/data/history/archive_state.json.gz CapitalSignal/data/history/status.json CapitalSignal/data/history/normalized/ CapitalSignal/data/history/catalogue/\n"
BASE_BLOB="c543d7589f3d6d3b3c4d7dfd5585aa7d4e27ad1e"
PATH="CapitalSignal/data/history/catalogue/"

def blob(raw):
    return hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()

def need(ok, reason):
    if not ok:raise ValueError(reason)

def propose(src):
    need(blob(src.encode())==BASE_BLOB,"shared workflow drift; obtain fresh review")
    need(src.count(OLD_ARTIFACT)==src.count(OLD_ADD)==1,"checkpoint anchor is not unique")
    need(PATH not in src,"catalogue path already present; do not duplicate")
    updated=src.replace(OLD_ARTIFACT,NEW_ARTIFACT,1).replace(OLD_ADD,NEW_ADD,1)
    need(updated.replace(NEW_ARTIFACT,OLD_ARTIFACT,1).replace(NEW_ADD,OLD_ADD,1)==src,"non-minimal patch")
    return updated

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path,required=True)
    p.add_argument("--patch",type=Path,required=True)
    a=p.parse_args()
    raw=a.source.read_bytes(); src=raw.decode()
    updated=propose(src)
    patch="".join(difflib.unified_diff(src.splitlines(True),updated.splitlines(True),
                                     "a/.github/workflows/sec-history.yml","b/.github/workflows/sec-history.yml"))
    with a.patch.open("x") as out:out.write(patch)
    print(json.dumps({"base_git_blob":blob(raw),"proposed_git_blob":blob(updated.encode()),
                      "patch_sha256":hashlib.sha256(patch.encode()).hexdigest(),
                      "shared_workflow_applied":False,"new_runner_dispatched":False,
                      "restore_behavior_changed":False,"artifact_inspected":False},sort_keys=True))
if __name__=="__main__":main()
