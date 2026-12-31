#!/usr/bin/env python3
"""No-network, no-provider, no-deploy assembly for Watch's existing build.

Every fixed source is already retained on the isolated #52 branch.  An explicitly
selected current dashboard template is the only rolling input.  This program
neither creates release authority nor writes to the incumbent source tree.
"""
from __future__ import annotations
import argparse, ast, gzip, hashlib, io, json, os, re, shutil, sqlite3, tempfile
from pathlib import Path

MANIFEST_SHA = "08831fa5251d69b408337174512e71800b7b956a2cdd808d9a8c8bc91186475f"
FIXED_WORKER = "c8d92dafed9d74997cffae572f72a27a855eb76f"
FIXED_TEST = "b6dbeae3e3f1704f210e9766da6a019a607346c7"
BASE_WORKFLOW = "1c730b9caeb1af23187454851e72c3708f346e2b"
ORIGINAL_BYTES = 1320456
READER_BYTES = 831488
CONTRACT = "83aaec4b006112c314afc7dbf1dffb08eb489c5f51fd20d5f602608ed13df0cd"
SCOPE_ACCESSION = "0001903883-26-000002"
INDEX_SHA = "174d77d9dced5bb678b6e21375e8babae67131710c6e844994ca959d907a1827"

class IntegrityError(ValueError): pass
def require(cond, msg):
    if not cond: raise IntegrityError(msg)
def sha(b): return hashlib.sha256(b).hexdigest()
def git(b): return hashlib.sha1(f"blob {len(b)}\0".encode()+b).hexdigest()
def exact_file(root: Path, relative: str, max_bytes: int) -> bytes:
    # Reject symlinks at every component of a relative path, including source
    # root. Source roots are local controlled checkouts, not remote URLs.
    r=Path(relative)
    require(not r.is_absolute() and r.parts and all(s not in (".","..") for s in r.parts),"invalid relative path")
    require(root.is_dir() and not root.is_symlink(),"source root invalid")
    p=root
    for x in r.parts:
        p=p/x
        require(not p.is_symlink(),"source symlink forbidden: "+relative)
    require(p.is_file() and 0<p.stat().st_size<=max_bytes,"source missing/oversized: "+relative)
    with p.open("rb") as f: b=f.read(max_bytes+1)
    require(0<len(b)<=max_bytes,"source size changed: "+relative)
    return b

def manifest(path: Path):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size<20000,"manifest missing/oversized")
    raw=path.read_bytes()
    require(sha(raw)==MANIFEST_SHA,"reviewed manifest SHA differs")
    m=json.loads(raw)
    require(m["candidate_binding_contract_sha256"]==CONTRACT and len(m["source_files"])==21,"fixed contract differs")
    return m

def exact_sources(root,m,*,repo_layout):
    result={}
    for e in m["source_files"]:
        key=e["source_path"] if repo_layout else e["name"]
        b=exact_file(root,key,e["bytes"])
        require(len(b)==e["bytes"] and git(b)==e["git_blob"] and sha(b)==e["sha256"],"fixed source drift: "+key)
        result[e["name"]]=b
    return result

def write_tree(output,files):
    output=Path(output)
    require(not output.exists() and not output.is_symlink(),"new disposable output required")
    require(output.parent.is_dir() and not output.parent.is_symlink(),"output parent invalid")
    work=Path(tempfile.mkdtemp(prefix=".witness-materialize-",dir=output.parent))
    try:
        for n,b in files.items():
            p=work/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
            require(p.read_bytes()==b,"write readback differs: "+n)
        require(not output.exists() and not output.is_symlink(),"output path occupied")
        os.rename(work,output)
    finally:
        if work.exists(): shutil.rmtree(work)

def stage(source, manifest_path, output):
    """Copy only explicitly pinned files, from an already retained checkout.
    No checkout, git remote, network, publication or commit is performed."""
    m=manifest(manifest_path)
    fixed=exact_sources(source,m,repo_layout=True)
    write_tree(output,fixed)
    return {"fixed_manifest_sha256":MANIFEST_SHA,"files":len(fixed),"bytes":sum(map(len,fixed.values())),
            "network":False,"shared_source_modified":False}

def ungzip(blob,expected_size,expected_sha):
    with gzip.GzipFile(fileobj=io.BytesIO(blob),mode="rb") as z: out=z.read(expected_size+1)
    require(len(out)==expected_size and sha(out)==expected_sha,"assembled payload differs")
    return out

def checked_dashboard(d,template_blob):
    require(re.fullmatch(r"[a-f0-9]{40}",template_blob) is not None,"explicit current template blob required")
    worker=exact_file(d,"worker.mjs",16000)
    tests=exact_file(d,"worker.test.mjs",60000)
    template=exact_file(d,"dashboard-template.mjs",500000)
    require(git(worker)==FIXED_WORKER and git(tests)==FIXED_TEST,"legacy Worker/test drift: review again")
    require(git(template)==template_blob,"current template Git blob mismatch")
    require(template.startswith(b"export default ") and b"<!DOCTYPE" in template.upper(),"unexpected template shape")
    return worker,tests,template

def receipt_sql(db):
    # No admission inference; the immutable local reader includes one reviewed
    # offline witness, not all archived filings or actual hosted records.
    rows={}
    with tempfile.TemporaryDirectory(prefix="npx-sql-proof-") as t:
        f=Path(t)/"reader.sqlite";f.write_bytes(db)
        conn=sqlite3.connect(f.as_uri()+"?mode=ro&immutable=1",uri=True)
        try:
            require(conn.execute("PRAGMA quick_check").fetchall()==[("ok",)],"reader integrity")
            for table,n in (("proposal",205),("category",205),("classification",410),("sources",1),
                            ("filing_disposition",1),("security_summary",187),("topic_summary",187),
                            ("investor_summary",1),("activism_signal",187),("entity_directory",189)):
                actual=conn.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
                require(actual==n,"reader rows drift: "+table);rows[table]=actual
            require(conn.execute("SELECT DISTINCT accession FROM proposal").fetchall()==[(SCOPE_ACCESSION,)],"accession drift")
        finally: conn.close()
    return rows

def assemble(dashboard, fixed_root, manifest_path, output, main_sha, template_blob):
    require(re.fullmatch(r"[a-f0-9]{40}",main_sha) is not None,"explicit current main SHA required")
    m=manifest(manifest_path);fixed=exact_sources(fixed_root,m,repo_layout=False)
    worker,tests,template=checked_dashboard(dashboard,template_blob)
    parts=[fixed[f"parts/npx-initial-release-candidate.mjs.gz.part{i:03d}"] for i in range(14)]
    original=ungzip(b"".join(parts),ORIGINAL_BYTES,m["original_candidate_sha256"])
    reader=ungzip(b"".join(fixed[f"parts/reader.sqlite.gz.part{i:03d}"] for i in range(2)),READER_BYTES,m["reader_sha256"])
    sql=receipt_sql(reader)
    # Parse only the one exact reviewed static JS payload, not arbitrary code.
    prefix=b"export const PREVIEW_CANDIDATE=Object.freeze("
    require(original.startswith(prefix) and original.rstrip().endswith(b");"),"candidate static format changed")
    from base64 import b64decode
    candidate=json.loads(original.rstrip()[len(prefix):-2])
    assets=candidate["assets"];emb=candidate["embeddedSlice"]
    require(len(assets)==45 and len(emb)==45 and len({a["name"] for a in assets})==45,"asset roster drift")
    for a in assets:
        raw=b64decode(emb[a["name"]],validate=True)
        require(len(raw)==a["bytes"] and sha(raw)==a["sha256"],"embedded asset drift "+a["name"])
    index=next(a for a in assets if a["name"]=="serving-index.json")
    require(index["bytes"]==9208 and index["sha256"]==INDEX_SHA,"index drift")
    overlay={n:fixed[n].decode("utf-8") for n in ("research.js","range-client.mjs")}
    wrap=('import {PREVIEW_CANDIDATE as original} from "./original-candidate.mjs";\n'
          'const overlay=Object.freeze('+json.dumps(overlay,separators=(",",":"),ensure_ascii=True)+');\n'
          'export const PREVIEW_CANDIDATE=Object.freeze({...original,staticText:Object.freeze({...original.staticText,...overlay})});\n').encode()
    require(sha(wrap)==m["wrapper_sha256"],"candidate wrapper drift")
    legacy=worker.decode("utf-8");anchor="  const researchPath = "
    block="""  if (env.NPX_ADMIN_PREVIEW_ENABLED === "true" && isNpxPreviewPath(request)) {
    const route = makeNpxPreviewRouter({...PREVIEW_CANDIDATE, authorize: r =>
      authenticate(r.headers.get("Cf-Access-Jwt-Assertion"), env, fetcher)}, fetcher);
    const res = await route(request);
    if (res !== null) return res;
  }
"""
    imports='import {makeNpxPreviewRouter,isNpxPreviewPath} from "./hosted-preview-router.mjs";\nimport {PREVIEW_CANDIDATE} from "./preview-candidate.mjs";\n'
    require(legacy.count(anchor)==1,"legacy route anchor drift")
    patched=imports+legacy.replace(anchor,block+anchor,1)
    # Read literal OLD/NEW from exact source, no execution of imported Python.
    constants={}
    for node in ast.parse(fixed["instrument_stage_response.py"]).body:
        if isinstance(node,ast.Assign) and len(node.targets)==1 and isinstance(node.targets[0],ast.Name) and node.targets[0].id in ("OLD","NEW"):
            constants[node.targets[0].id]=ast.literal_eval(node.value)
    old,new=constants["OLD"],constants["NEW"]
    require(patched.count(old)==1,"instrument anchor drift")
    instrumented=patched.replace(old,new,1)
    require(instrumented.replace(new,old,1).removeprefix(imports).replace(block,"",1)==legacy,"legacy code changed")
    target=instrumented.encode()
    require(sha(target)==m["worker_sha256"],"instrumented Worker drift")
    files={"worker.mjs":target,"current-worker.mjs":worker,"worker.test.mjs":tests,
           "dashboard-template.mjs":template,"original-candidate.mjs":original,"preview-candidate.mjs":wrap,
           "hosted-preview-router.mjs":fixed["hosted-preview-router.mjs"],"range-relay.mjs":fixed["range-relay.mjs"],
           "range-client.mjs":fixed["range-client.mjs"]}
    # Only build bytes, not auth configuration.  A separate existing Watch/QA
    # approval must provide the exact candidate-only bindings; default-off.
    receipt={"schema":"npx-watch-materialization-v1","main_sha_supplied":main_sha,
             "template_git_blob":git(template),"template_bytes":len(template),"template_sha256":sha(template),
             "fixed_manifest_sha256":MANIFEST_SHA,"candidate_binding_contract_sha256":CONTRACT,
             "fixed_file_count":len(fixed),"fixed_bytes":sum(map(len,fixed.values())),
             "asset_count":len(assets),"asset_bytes":sum(a["bytes"] for a in assets),"index_sha256":index["sha256"],
             "reader_sha256":sha(reader),"reader_quick_check":"ok","offline_reader_rows":sql,
             "accession":SCOPE_ACCESSION,"generated_files":{k:{"sha256":sha(v),"bytes":len(v)} for k,v in files.items()},
             "generated_binding_config":False,"provider_action":False,"hosted_acceptance":False,
             "authorization_verified":False,"canonical_admission":False,"network":False}
    files["build-receipt.json"]=(json.dumps(receipt,indent=2,sort_keys=True)+"\n").encode()
    write_tree(output,files)
    return receipt

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest="cmd",required=True)
    a=sub.add_parser("stage-retained");a.add_argument("--isolated-checkout",type=Path,required=True);a.add_argument("--manifest",type=Path,required=True);a.add_argument("--out",type=Path,required=True)
    a=sub.add_parser("assemble")
    for x in ("dashboard","fixed","manifest","out"):a.add_argument("--"+x,type=Path,required=True)
    a.add_argument("--main-sha",required=True);a.add_argument("--template-blob",required=True)
    args=p.parse_args()
    if args.cmd=="stage-retained":r=stage(args.isolated_checkout,args.manifest,args.out)
    else:r=assemble(args.dashboard,args.fixed,args.manifest,args.out,args.main_sha,args.template_blob)
    print(json.dumps(r,indent=2,sort_keys=True))
if __name__=="__main__":main()
