"""Exact retained slice + current incumbent rebase for local-only Wrangler dry run."""
import pathlib, json, hashlib, gzip, urllib.request, sys, importlib.util
P=pathlib.Path
def sha(b):return hashlib.sha256(b).hexdigest()
def git(b):return hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()
def raw(ref,path,pin,cap=200000):
    url=f'https://raw.githubusercontent.com/cstrohwork/aibank/{ref}/{path}'
    with urllib.request.urlopen(url,timeout=15) as r:
        b=r.read(cap+1)
    assert len(b)<=cap and git(b)==pin,(path,len(b),git(b))
    return b
def main(pins,out,local=None):
    assert __debug__
    out.mkdir()
    ps=json.loads(pins.read_text())
    for f in ps['files']:
        n=P(f['path']).name
        dest=out/('current-worker.mjs' if n=='worker.mjs' else n)
        b=raw(f['ref'],f['path'],f['sha']) if local is None else (local/'inputs'/n).read_bytes()
        assert git(b)==f['sha']
        dest.write_bytes(b)
    root='CapitalSignal/validation/npx-initial-20261228/'
    parts=[]
    for part in ps['parts']:
        b=raw(ps['immutable_commit'],root+part['name'],part['git_blob'],65000) if local is None else (local/'parts'/part['name']).read_bytes()
        assert len(b)==part['bytes'] and git(b)==part['git_blob'] and sha(b)==part['sha256']
        parts.append(b)
    orig=gzip.decompress(b''.join(parts))
    assert len(orig)==1320456 and sha(orig)=='4c51c1953f2704f1d8e4b8931742e84f8731f747d901b4ecf0ac4e8d8d967444'
    (out/'original-candidate.mjs').write_bytes(orig)
    chunks=[]
    for part in ps['reader_parts']:
        b=raw(ps['immutable_commit'],root+part['name'],part['git_blob'],65000) if local is None else (local/'parts'/part['name']).read_bytes()
        assert len(b)==part['bytes'] and git(b)==part['git_blob'] and sha(b)==part['sha256']
        chunks.append(b)
    reader=gzip.decompress(b''.join(chunks))
    assert len(reader)==831488 and sha(reader)=='d641989b8581a8b2f8400688ee4518236a9138f960a501c60179593eba6fa204'
    (out/'reader.sqlite').write_bytes(reader)

    overlay={n:(out/n).read_text() for n in ('research.js','range-client.mjs')}
    wrapper=('import {PREVIEW_CANDIDATE as original} from "./original-candidate.mjs";\n'
             'const overlay=Object.freeze('+json.dumps(overlay,separators=(',',':'),ensure_ascii=True)+');\n'
             'export const PREVIEW_CANDIDATE=Object.freeze({...original,staticText:Object.freeze({...original.staticText,...overlay})});\n').encode()
    assert sha(wrapper)=='42990ffdf64c107f918b0458dcf7d0827e6879b8e7859aae716f146ad097d6eb'
    (out/'preview-candidate.mjs').write_bytes(wrapper)
    worker=(out/'current-worker.mjs').read_text()
    marker='  const researchPath = '
    block="""  if (env.NPX_ADMIN_PREVIEW_ENABLED === "true" && isNpxPreviewPath(request)) {
    const route = makeNpxPreviewRouter({...PREVIEW_CANDIDATE, authorize: r =>
      authenticate(r.headers.get("Cf-Access-Jwt-Assertion"), env, fetcher)}, fetcher);
    const res = await route(request);
    if (res !== null) return res;
  }
"""
    prefix='import {makeNpxPreviewRouter,isNpxPreviewPath} from "./hosted-preview-router.mjs";\nimport {PREVIEW_CANDIDATE} from "./preview-candidate.mjs";\n'
    assert worker.count(marker)==1
    patched=prefix+worker.replace(marker,block+marker,1)
    assert sha(patched.encode())=='689507e110f44e466be9ae04e279819ffb7a746612c2367c4cefc6dac3b51a7b'
    spec=importlib.util.spec_from_file_location('instrument',out/'instrument_stage_response.py')
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    w=mod.instrument(patched)
    assert w.replace(mod.NEW,mod.OLD,1).removeprefix(prefix).replace(block,'',1)==worker
    assert sha(w.encode())=='856fb5d89738caa585cb9b6864c841543325ac6534e037209cf03ef2f8a3fdbb'
    (out/'worker.mjs').write_text(w)
    # Not a deployable auth configuration. No provider auth values or secrets;
    # both synthetic strings are explicit and cannot authenticate real users.
    (out/'wrangler.dry-run.toml').write_text("""name = "aibank-dashboard"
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
""")
    print('NPX_PREPARE_RECEIPT '+json.dumps({'inputs':{x.name:{'bytes':x.stat().st_size,'sha256':sha(x.read_bytes())} for x in sorted(out.iterdir()) if x.is_file()},'part_count':len(parts),'no_deploy':True}))
if __name__=='__main__':main(P(sys.argv[1]),P(sys.argv[2]),P(sys.argv[3]) if len(sys.argv)>3 else None)
