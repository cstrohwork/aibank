#!/usr/bin/env python3
"""Compile-only packaging of the ONE retained #52 witness, current pinned R163.
Fetch immutable public Git source only; no SEC, auth input, provider calls or
new candidate. A bundle pin is not permission, stage or production admission.
"""
import argparse
import concurrent.futures
import hashlib
import importlib.util
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import urllib.request

MAIN="510c965f1eb1645c21118e05ef97cd28f3d52359"
TEMPLATE="004449ab040f3deca0e5771687708e6ab429831c"
FIXED="6c87216f31e92d475653878a08d98bcb4cd9e2f9"
COMPILER="7c2e942eab9a5f34768d2949bc35269d2ea8de52"
DIR="CapitalSignal/release-evidence/npx/"
FIXED_DIR=DIR+"2026-12-30-watch-build-materializer/"
SMOKE=DIR+"2026-12-30-wrangler-compile/compiled-smoke.mjs"
PIN="08831fa5251d69b408337174512e71800b7b956a2cdd808d9a8c8bc91186475f"
BUILD="2fe08a2d6b7baa0d8f4c7c300dc9fee01d568ed6e49ab595fb98a6b85b262168"
INDEX="174d77d9dced5bb678b6e21375e8babae67131710c6e844994ca959d907a1827"
CONTRACT="83aaec4b006112c314afc7dbf1dffb08eb489c5f51fd20d5f602608ed13df0cd"
MODULE="worker.mjs"
FILES={MODULE,"build-receipt.json","compile-receipt.json","candidate-module.json","artifact-manifest.json"}
DRY='''name = "aibank-dashboard"
main = "worker.mjs"
compatibility_date = "2026-11-24"
workers_dev = false
preview_urls = false
keep_vars = true
[version_metadata]
binding = "CF_VERSION_METADATA"
[vars]
CF_ACCESS_AUD = "synthetic-dry-run-only"
ADMIN_EMAIL_SHA256 = "synthetic-dry-run-only"
NPX_ADMIN_PREVIEW_ENABLED = "true"
'''

def need(x,why):
    if not x:raise ValueError(why)
def sha(b):return hashlib.sha256(b).hexdigest()
def git(b):return hashlib.sha1(f"blob {len(b)}\0".encode()+b).hexdigest()
def write(p,v):p.write_text(json.dumps(v,sort_keys=True,indent=2)+"\n")
def safe(p):return not PurePosixPath(p).is_absolute() and all(x not in ("",".","..") for x in p.split("/"))
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None
def fetch(ref,path,blob,max_bytes,exact_bytes=None):
    need(re.fullmatch(r"[0-9a-f]{40}",ref) and safe(path) and re.fullmatch(r"[0-9a-f]{40}",blob),"invalid Git source pin")
    url=f"https://raw.githubusercontent.com/cstrohwork/aibank/{ref}/{path}"
    # Public immutable raw Git bytes, never any provider/API/SEC endpoint.
    op=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    with op.open(urllib.request.Request(url,headers={"User-Agent":"CapitalSignal-NPX-compile-only","Accept-Encoding":"identity"}),timeout=20) as r:
        need(r.status==200 and r.geturl()==url,"Git read unavailable")
        b=r.read(max_bytes+1)
    need(0<len(b)<=max_bytes and git(b)==blob and (exact_bytes is None or len(b)==exact_bytes),"exact Git input drift: "+path)
    return b

def prepare(root):
    need(not root.exists(),"compile root must be new")
    root.mkdir();(root/"current").mkdir();(root/"retained").mkdir()
    m=fetch(FIXED,FIXED_DIR+"fixed-manifest.json","30f5a0904f7f4babba882b1d827ad3ec3e925c0b",20000)
    need(sha(m)==PIN,"materializer pin")
    (root/"fixed-manifest.json").write_bytes(m)
    materializer=fetch(FIXED,FIXED_DIR+"materialize_watch_witness.py","09d68623fd7af957f23775761087d560f16e4b59",25000)
    (root/"materialize_watch_witness.py").write_bytes(materializer)
    (root/"compiled-smoke.mjs").write_bytes(fetch(COMPILER,SMOKE,"fdd67964ce6c0a0f175bc826a20fbb03de687fb0",15000))
    rows=json.loads(m)["source_files"];need(len(rows)==21,"fixed input roster")
    def one(r):
        b=fetch(r["source_commit"],r["source_path"],r["git_blob"],200000,r["bytes"])
        need(sha(b)==r["sha256"] and safe(r["name"]),"fixed input SHA")
        p=root/"retained"/r["name"];p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
    # Only immutable Git downloads, bounded to 4, no archive reingestion.
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as e:list(e.map(one,rows))
    for name,pin in (("worker.mjs","c8d92dafed9d74997cffae572f72a27a855eb76f"),
                     ("worker.test.mjs","b6dbeae3e3f1704f210e9766da6a019a607346c7"),("dashboard-template.mjs",TEMPLATE)):
        (root/"current"/name).write_bytes(fetch(MAIN,"private-dashboard/"+name,pin,200000))
    spec=importlib.util.spec_from_file_location("materializer",root/"materialize_watch_witness.py")
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    mod.assemble(root/"current",root/"retained",root/"fixed-manifest.json",root/"source",MAIN,TEMPLATE)
    need(sha((root/"source"/"build-receipt.json").read_bytes())==BUILD,"actual compiled source build must match separately read-back local receipt")
    (root/"source"/"wrangler.dry-run.toml").write_text(DRY)
    print("NPX_R163_FIXED_BUILD "+BUILD,flush=True)

def smoke_receipt(path,root):
    r=subprocess.run(["node",str(root/"compiled-smoke.mjs"),str(path),str(root/"source")],
                     check=True,capture_output=True,text=True,timeout=35)
    prefix="NPX_COMPILED_RECEIPT "
    lines=[x[len(prefix):] for x in r.stdout.splitlines() if x.startswith(prefix)]
    need(len(lines)==1,"compiled smoke receipt missing")
    j=json.loads(lines[0]);b=path.read_bytes()
    need(j["bundle_bytes"]==len(b) and j["bundle_sha256"]==sha(b)
         and 0<len(b)<=4_000_000 and j["gzip_bytes"]<4_000_000
         and j["full_assets"]==45 and j["exact_range_responses"]==135 and j["range_bytes"]==952137
         and j["observations"]==233 and j["other_origin_requests"]==0
         and all(j[k] is False for k in ("hosted_acceptance","canonical_admission","provider_upload")),
         "compiled bytes/receipt failed")
    return j

def finalize(root,out,commit):
    need(re.fullmatch(r"[0-9a-f]{40}",commit) and not out.exists(),"exact build commit and new artifact path required")
    source=root/"source"
    files=[x for x in (root/"bundled").iterdir() if x.is_file() and x.suffix in (".js",".mjs")]
    need(len(files)==1,"exact one bundled JavaScript module required")
    out.mkdir()
    shutil.copyfile(files[0],out/MODULE)
    j=smoke_receipt(out/MODULE,root)
    write(out/"compile-receipt.json",j)
    shutil.copyfile(source/"build-receipt.json",out/"build-receipt.json")
    # Candidate-only record fits prior private module-plan schema. No invented
    # incumbent roster/ID, review receipt, authorization, or binding values.
    write(out/"candidate-module.json",{"source_commit":commit,"main_module":MODULE,
      "modules":[{"name":MODULE,"bytes":j["bundle_bytes"],"sha256":j["bundle_sha256"],"content_type":"application/javascript+module"}]})
    manifest={"schema":"npx-one-retained-witness-compiled-artifact-v1","source_commit":commit,
       "incumbent_main_source":MAIN,"incumbent_template_git_blob":TEMPLATE,"fixed_manifest_sha256":PIN,
       "index_sha256":INDEX,"candidate_binding_contract_sha256":CONTRACT,"compiled_with":"wrangler@4.177.0",
       "existing_witness_rows":205,"canonical_admitted_rows":0,"held_rows_admitted":0,
       "provider_upload":False,"hosted_acceptance":False,"scope_released":False,
       "files":{x.name:{"bytes":x.stat().st_size,"sha256":sha(x.read_bytes())} for x in sorted(out.iterdir())}}
    write(out/"artifact-manifest.json",manifest)
    print("NPX_R163_ARTIFACT_MANIFEST "+json.dumps(manifest,sort_keys=True))
    print("NPX_R163_MANIFEST_SHA256 "+sha((out/"artifact-manifest.json").read_bytes()))

def verify(root,out,commit):
    need(set(x.name for x in out.iterdir())==FILES and all(x.is_file() and not x.is_symlink() for x in out.iterdir()),"artifact file roster changed")
    m=json.loads((out/"artifact-manifest.json").read_bytes())
    need(m["source_commit"]==commit and m["incumbent_main_source"]==MAIN and m["incumbent_template_git_blob"]==TEMPLATE
        and m["index_sha256"]==INDEX and m["fixed_manifest_sha256"]==PIN and m["candidate_binding_contract_sha256"]==CONTRACT
        and set(m["files"])==FILES-{"artifact-manifest.json"} and m["existing_witness_rows"]==205
        and m["canonical_admitted_rows"]==m["held_rows_admitted"]==0
        and all(m[x] is False for x in ("provider_upload","hosted_acceptance","scope_released")),"artifact scope drift")
    for n,r in m["files"].items():
        b=(out/n).read_bytes()
        need(len(b)==r["bytes"] and sha(b)==r["sha256"],"retained byte mismatch "+n)
    need(sha((out/"build-receipt.json").read_bytes())==BUILD,"build receipt drift")
    c=json.loads((out/"candidate-module.json").read_bytes())
    need(c=={"source_commit":commit,"main_module":MODULE,"modules":[{"name":MODULE,
      "bytes":m["files"][MODULE]["bytes"],"sha256":m["files"][MODULE]["sha256"],
      "content_type":"application/javascript+module"}]},"module pin mismatch")
    actual=smoke_receipt(out/MODULE,root)
    previous=json.loads((out/"compile-receipt.json").read_bytes())
    need(actual==previous,"repeated compiled smoke receipt differs")
    print("NPX_R163_ARTIFACT_PHYSICAL_READBACK "+json.dumps({"files":len(FILES),"artifact_manifest_sha256":sha((out/"artifact-manifest.json").read_bytes()),
         "module_bytes":actual["bundle_bytes"],"module_sha256":actual["bundle_sha256"],"full_assets":45,
         "exact_ranges":135,"synthetic_observations":233,"actual_provider_read":False,"actual_production_acceptance":False},sort_keys=True))
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase",choices=("prepare","finalize","verify"));p.add_argument("root",type=Path)
    p.add_argument("--artifact",type=Path);p.add_argument("--source-commit")
    a=p.parse_args()
    if a.phase=="prepare":prepare(a.root)
    elif a.phase=="finalize":finalize(a.root,a.artifact,a.source_commit)
    else:verify(a.root,a.artifact,a.source_commit)
if __name__=="__main__":main()
