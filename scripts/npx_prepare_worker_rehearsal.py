#!/usr/bin/env python3
"""Prepare only a local, opt-in Worker fixture from exact reviewed inputs.
Never deploys, writes shared paths, retrieves identity credentials or modifies
an existing directory. Re-review is required if any pinned source changes.
"""
import argparse,hashlib,json,re
from pathlib import Path

def sha(b):return hashlib.sha256(b).hexdigest()
def git_blob(b):return hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()
PINS={
    'worker.mjs':('git','c8d92dafed9d74997cffae572f72a27a855eb76f'),
    'dashboard-template.mjs':('git','cfc3648b4411ef46b45c811090bfed2df46347c4'),
    'preview-candidate.mjs':('sha256','fba1bda12bca67344bd9467885bfe3a812a40f0c8151882fa939d3096a1af357'),
}
ROUTER_PINS={'hosted-preview-router.mjs':'b24c6b71a8b676b9d65c4ba2b0edcd75535a4e47','range-client.mjs':'d2240d6e7890552333ca72e2a03e7b9048ae4528','range-relay.mjs':'f092ca9d5e2665f7becfe69d9896884654933081'}
METHOD='  if(request.method!=="GET")return new Response("Method not allowed",{status:405,headers});\n'
GUARD='''  if (env.NPX_ADMIN_PREVIEW_ENABLED === "true" && isNpxPreviewPath(request)) {
    const route = makeNpxPreviewRouter({...PREVIEW_CANDIDATE, authorize: r =>
      authenticate(r.headers.get("Cf-Access-Jwt-Assertion"), env, fetcher)}, fetcher);
    const res = await route(request);
    if (res !== null) return res;
  }
'''
IMPORTS='''import {makeNpxPreviewRouter,isNpxPreviewPath} from "./hosted-preview-router.mjs";
import {PREVIEW_CANDIDATE} from "./preview-candidate.mjs";
'''
CONFIG='name = "npx-isolated-local-rehearsal"\nmain = "worker.mjs"\ncompatibility_date = "2026-11-24"\nworkers_dev = false\npreview_urls = false\n'
def prepare(worker,template,candidate,source,out,template_git_sha=None):
    pins=dict(PINS)
    # The sole dashboard writer may refresh the template. Use only an explicitly
    # independently read current Git blob; never silently refresh reviewed bytes.
    if template_git_sha is not None:
        if not re.fullmatch(r"[a-f0-9]{40}",template_git_sha):raise ValueError('invalid explicit template Git blob pin')
        pins['dashboard-template.mjs']=('git',template_git_sha)
    files={n:Path(f).read_bytes() for n,f in zip(pins,(worker,template,candidate))}
    for n,(kind,pin) in pins.items():
        if (git_blob(files[n]) if kind=='git' else sha(files[n]))!=pin:raise ValueError('source pin mismatch '+n)
    for n,pin in ROUTER_PINS.items():
        files[n]=(Path(source)/n).read_bytes()
        if git_blob(files[n])!=pin:raise ValueError('source pin mismatch '+n)
    s=files['worker.mjs'].decode()
    if s.count(METHOD)!=1 or 'NPX_ADMIN_PREVIEW_ENABLED' in s:raise ValueError('guard insertion mismatch')
    files['worker.mjs']=(IMPORTS+s.replace(METHOD,METHOD+GUARD)).encode()
    files['wrangler.toml']=CONFIG.encode()
    d=Path(out);d.mkdir(exist_ok=False)
    for n,b in files.items():
        with (d/n).open('xb') as f:f.write(b)
    return {'scope':'local fixture only, not a deploy or consent; flag defaults off','source_pins':{**pins,**{n:('git',pin) for n,pin in ROUTER_PINS.items()}},'fixture_files':{n:{'bytes':len(b),'sha256':sha(b)} for n,b in sorted(files.items())}}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('worker','template','candidate','source','out'):p.add_argument('--'+n,type=Path,required=True)
    p.add_argument('--template-git-sha',help='Explicit independently verified current dashboard-template Git blob; default retains original reviewed pin')
    print(json.dumps(prepare(**vars(p.parse_args())),indent=2))
