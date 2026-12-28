#!/usr/bin/env python3
"""Build a disposable, fail-closed host integration bundle. Never deploys.
Pinned existing production Worker/template, candidate bytes, and explicit preview
switch; no auth, Worker configuration, route, DNS, visibility or billing edits.
"""
import argparse,hashlib,json,pathlib,shutil
def git(b):return hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()
def sha(b):return hashlib.sha256(b).hexdigest()
def run(current,candidate,static,out,expected_template):
    assert __debug__
    worker=(current/'worker.mjs').read_bytes();template=(current/'dashboard-template.mjs').read_bytes()
    assert git(worker)=='c8d92dafed9d74997cffae572f72a27a855eb76f' and git(template)==expected_template
    assert len(expected_template)==40 and all(c in '0123456789abcdef' for c in expected_template)
    c=candidate.read_bytes();assert sha(c)=='4c51c1953f2704f1d8e4b8931742e84f8731f747d901b4ecf0ac4e8d8d967444'
    marker=b'  const researchPath = '
    assert worker.count(marker)==1
    block=b'''  if (env.NPX_ADMIN_PREVIEW_ENABLED === "true" && isNpxPreviewPath(request)) {
    const route = makeNpxPreviewRouter({...PREVIEW_CANDIDATE, authorize: r =>
      authenticate(r.headers.get("Cf-Access-Jwt-Assertion"), env, fetcher)}, fetcher);
    const res = await route(request);
    if (res !== null) return res;
  }
'''
    prefix=b'import {makeNpxPreviewRouter,isNpxPreviewPath} from "./hosted-preview-router.mjs";\nimport {PREVIEW_CANDIDATE} from "./preview-candidate.mjs";\n'
    patched=prefix+worker.replace(marker,block+marker)
    assert patched.removeprefix(prefix).replace(block,b'')==worker
    out.mkdir(exist_ok=False,parents=True)
    (out/'worker.mjs').write_bytes(patched);(out/'dashboard-template.mjs').write_bytes(template);(out/'preview-candidate.mjs').write_bytes(c)
    for n in ('hosted-preview-router.mjs','range-relay.mjs','range-client.mjs'):shutil.copyfile(static/n,out/n)
    receipt={p.name:{'sha256':sha(p.read_bytes()),'git_blob':git(p.read_bytes()),'bytes':p.stat().st_size} for p in out.iterdir()}
    print(json.dumps({'scope':'Disposable host integration only; existing auth unchanged; preview disabled absent explicit existing authorized flag; no upload/deploy','base_worker':git(worker),'base_template':git(template),'files':receipt,'hosted_acceptance':False},indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('current','candidate','static','out'):p.add_argument('--'+n,type=pathlib.Path,required=True)
    p.add_argument('--expected-template',default='d0f39db224b1a94404213dc9784811e9022410f9')
    run(**vars(p.parse_args()))
