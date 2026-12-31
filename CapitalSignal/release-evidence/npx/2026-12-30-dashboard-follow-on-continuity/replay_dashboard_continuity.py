#!/usr/bin/env python3
"""Reproduce the historical exact Watch source-overwrite failure locally only.

Inputs are locally obtained, immutable public source bytes. This script has no
network transport or deploy path. It invokes the prior independently reviewed
prepare.py with explicit local input directories and exact pins, then runs Node
against disposable source directories. It is not a new deployment gate or
authority to change the shared Worker/configuration.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import tomllib

CURRENT="e800c51539e02cdb0141bfeadeccb97b7dead2c3"
PRIOR="043c9ba64fb8004779bd8da8318b354a8888d681"
SOURCES={
    "worker.mjs":"c8d92dafed9d74997cffae572f72a27a855eb76f",
    "worker.test.mjs":"b6dbeae3e3f1704f210e9766da6a019a607346c7",
    "workflow":"1c730b9caeb1af23187454851e72c3708f346e2b",
    "current_template":"bf651a7fd9964dbffc700279497d44f525387098",
    "prior_template":"2085ca4c607ee3710f32ce9480001ef7fcc4e7ee",
}
PREPARE_SHA="4f97e0253466e700ca683e659e767382a39bb1c39c468ec93f118baf45114d09"
PINS_SHA="4873308d0e5113780b0e95ced6dc86ad94d130cb61dcda9143fc8796574db6bf"
EXPECTED_WORKER="856fb5d89738caa585cb9b6864c841543325ac6534e037209cf03ef2f8a3fdbb"

def sha(b):return hashlib.sha256(b).hexdigest()
def git(b):return hashlib.sha1(f"blob {len(b)}\0".encode()+b).hexdigest()
def need(cond,message):
    if not cond:raise ValueError(message)
def exact(path,pin,hashfn=git):
    b=path.read_bytes()
    need(hashfn(b)==pin,"input bytes differ: "+path.name)
    return b

def main(local):
    need(__debug__,"do not disable prior prepare assertions")
    prepare=local/"prepare.py";pins=local/"retained-pins.json"
    exact(prepare,PREPARE_SHA,sha);exact(pins,PINS_SHA,sha)
    worker=exact(local/"inputs/worker.mjs",SOURCES["worker.mjs"])
    exact(local/"inputs/worker.test.mjs",SOURCES["worker.test.mjs"])
    src=exact(local/"deploy-private-dashboard.yml",SOURCES["workflow"])
    current=exact(local/"inputs/dashboard-template.mjs",SOURCES["current_template"])
    prior=exact(local/"prior/dashboard-template.mjs",SOURCES["prior_template"])
    need(prior!=current,"expected actual rolling template change")
    y=src.decode("utf-8")
    need("branches: [main]" in y and "'private-dashboard/**'" in y and
         "sparse-checkout: private-dashboard" in y and
         'wrangler@4 versions deploy "$version@100%"' in y and
         'wrangler@4 versions upload --config wrangler.generated.toml' in y,
         "actual workflow contract changed; new review required")
    cfg=re.search(r"cat > wrangler.generated.toml <<'EOF'\n(.*?)\n\s*EOF\n",y,re.S)
    need(cfg is not None,"missing generated configuration")
    data=tomllib.loads(cfg.group(1))
    # Disclose keys/booleans only, never configuration values or access hashes.
    deployment={"trigger_main":True,"dashboard_sparse_checkout":True,
       "unconditional_100_percent_deploy":True,"entrypoint":data["main"],
       "keep_vars":data.get("keep_vars") is True,
       "workers_dev":data.get("workers_dev"),"preview_urls":data.get("preview_urls"),
       "explicit_npx_feature_flag":"NPX_ADMIN_PREVIEW_ENABLED" in data.get("vars",{}),
       "explicit_version_metadata_binding":data.get("version_metadata",{}).get("binding")=="CF_VERSION_METADATA"}
    need(deployment["entrypoint"]=="worker.mjs" and not deployment["explicit_npx_feature_flag"] and
         not deployment["explicit_version_metadata_binding"] and deployment["workers_dev"] is False and
         deployment["preview_urls"] is False,"workflow contract drift")
    need(b"NPX_ADMIN_PREVIEW_ENABLED" not in worker and b"makeNpxPreviewRouter" not in worker,"worker source drift")
    spec=importlib.util.spec_from_file_location("pinned_prepare",prepare)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    with tempfile.TemporaryDirectory(prefix="npx-continuity-") as tmp:
        tmp=Path(tmp)
        built={}
        for label,commit,template,tsha in (("prior",PRIOR,prior,SOURCES["prior_template"]),
                                           ("current",CURRENT,current,SOURCES["current_template"])):
            d=tmp/label;d.mkdir()
            shutil.copytree(local/"inputs",d/"inputs")
            shutil.copytree(local/"parts",d/"parts")
            (d/"inputs/dashboard-template.mjs").write_bytes(template)
            ps=json.loads(pins.read_bytes())
            for f in ps["files"]:
                if f["path"].startswith("private-dashboard/"):f["ref"]=commit
                if f["path"]=="private-dashboard/dashboard-template.mjs":f["sha"]=tsha
            pp=d/"pins.json";pp.write_text(json.dumps(ps))
            out=d/"output";mod.main(pp,out,d)
            need(sha((out/"worker.mjs").read_bytes())==EXPECTED_WORKER,"reviewed worker differs")
            need((out/"current-worker.mjs").read_bytes()==worker,"legacy worker differs")
            built[label]=out
        for name in ("worker.mjs","original-candidate.mjs","preview-candidate.mjs","hosted-preview-router.mjs","range-relay.mjs","range-client.mjs","reader.sqlite"):
            need((built["current"]/name).read_bytes()==(built["prior"]/name).read_bytes(),"overlay artifact changed: "+name)
        config=tmp/"config.json";config.write_text(json.dumps(deployment))
        replay=subprocess.run(["node",str(Path(__file__).with_suffix(".mjs")),str(built["prior"]),str(built["current"]),str(config)],
                              check=True,capture_output=True,text=True,timeout=45)
        result=json.loads(replay.stdout)
        result["workflow"]=deployment
        result["source_pins"]={"prior_main":PRIOR,"current_main":CURRENT,**SOURCES}
        result["artifact_hashes"]={x.name:sha(x.read_bytes()) for x in sorted(built["current"].iterdir()) if x.is_file()}
        return result

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("local",type=Path)
    p.add_argument("receipt",type=Path);a=p.parse_args()
    if a.receipt.exists():raise ValueError("use a new receipt file")
    result=main(a.local)
    with a.receipt.open("x") as f:json.dump(result,f,indent=2,sort_keys=True);f.write("\n")
