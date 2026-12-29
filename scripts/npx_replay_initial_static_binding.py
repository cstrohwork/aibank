#!/usr/bin/env python3
"""Independent reconstruction of the immutable existing slice module. Local QA only.

The original published/staged byte pin is mandatory. Only the exact two reviewed
source blobs may be overlaid, together, for a disposable host-test wrapper.
No new release asset, candidate, deployment, or access configuration is produced.
"""
import argparse,base64,hashlib,json,pathlib
MODULE='4c51c1953f2704f1d8e4b8931742e84f8731f747d901b4ecf0ac4e8d8d967444'
INDEX='174d77d9dced5bb678b6e21375e8babae67131710c6e844994ca959d907a1827'
ORIGINAL={'research.html':'73378a8dc5d6add11638af8432e40ad6bea6f77a',
          'research.js':'255b1f5873b61157ae5d6559bd5bf2f4bfa09c13',
          'research.css':'938770172e17cfd8b290ffa6cf3adc06cdce9264',
          'opposition.css':'de21231a814dd0bc16296f8b20c1e6ad75daa746',
          'range-client.mjs':'e7df06e0cd28997d865e1e257f5761fefefe939a'}
PATCH={'research.js':'7d593a9e8b3423a7294cfc8192891c62f603b08a',
       'range-client.mjs':'96a21beb29097e7704618fe2b5c6d6be043c0c3f'}
RELAY={'hosted-preview-router.mjs':'48b1530d9feb09a93cc556180093d2dbd99e4c17',
       'range-relay.mjs':'79fcd3241ce978bf03f8126ead8cce9dd863a519'}
def sha(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()
def desc(n,b):return {'name':n,'bytes':len(b),'sha256':sha(b)}
def js(o):return json.dumps(o,separators=(',',':'),ensure_ascii=True)
def read_pinned(path,pin):
    b=path.read_bytes()
    assert blob(b)==pin,(path,blob(b),pin)
    return b.decode('utf-8')
def reproduce(assets,original,static):
    if not __debug__:raise RuntimeError("Assertions required for exact replay")
    ip=(assets/'serving-index.json').read_bytes()
    assert sha(ip)==INDEX
    idx=json.loads(ip)
    assert idx['source_commit']=='2da90c74c596dacc09481d019dd32cb9615f2004'
    assert idx['archive_commit']=='8ffcad2f488153fa2b8068db7af43de501e5a5d4'
    assert idx['release_scope']['accession']=='0001903883-26-000002'
    assert idx['release_scope']['canonical_rows_released']==0
    assert idx['release_scope']['source_rows']==205
    listing=[a for route in idx['routes'] for a in route['assets']]+idx['search']['assets']+[desc('serving-index.json',ip)]
    assert len(listing)==len({a['name'] for a in listing})==45
    assert sum(a['bytes'] for a in listing)==952047
    embedded={}
    for a in listing:
        n=a['name'];assert pathlib.Path(n).name==n
        b=(assets/n).read_bytes();assert desc(n,b)==a,n
        embedded[n]=base64.b64encode(b).decode('ascii')
    original_text={n:read_pinned(original/n,pin) for n,pin in ORIGINAL.items()}
    old='Read-only preview. Coverage is verified on query;'
    assert original_text['research.html'].count(old)==1
    original_text['research.html']=original_text['research.html'].replace(old,'Read-only initial release candidate. One complete filing only; coverage is verified on query;')
    config={'releaseTag':'npx-serving-slice-20261228-1','assets':listing,'staticText':original_text,'embeddedSlice':embedded}
    raw=('export const PREVIEW_CANDIDATE=Object.freeze('+js(config)+');\n').encode()
    assert len(raw)==1320456 and sha(raw)==MODULE,(len(raw),sha(raw))
    for n,pin in {**ORIGINAL,**PATCH,**RELAY}.items():read_pinned(static/n,pin)
    overlay={n:read_pinned(static/n,pin) for n,pin in PATCH.items()}
    # This wrapper is deliberately test-only and retains the original module
    # as an independently hashable file. The underlying 45 assets are unchanged.
    wrapper=('import {PREVIEW_CANDIDATE as original} from "./original-candidate.mjs";\n'
             'const overlay=Object.freeze('+js(overlay)+');\n'
             'export const PREVIEW_CANDIDATE=Object.freeze({...original,staticText:Object.freeze({...original.staticText,...overlay})});\n').encode()
    receipt={'original_module_sha256':sha(raw),'original_module_bytes':len(raw),'index_sha256':sha(ip),
             'asset_count':len(listing),'asset_bytes':sum(a['bytes'] for a in listing),
             'original_static_git_blobs':ORIGINAL,'overlay_static_git_blobs':PATCH,'relay_git_blobs':RELAY,
             'test_wrapper_sha256':sha(wrapper),'embedded_assets_replaced':0,
             'hosted_acceptance':False,'canonical_admission':False,'deployment_authorized_by_this_test':False}
    return raw,wrapper,receipt
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('assets','original','static','out'):p.add_argument('--'+n,type=pathlib.Path,required=True)
    a=p.parse_args()
    raw,wrapper,receipt=reproduce(a.assets,a.original,a.static)
    a.out.mkdir(exist_ok=False,parents=True)
    (a.out/'original-candidate.mjs').write_bytes(raw)
    (a.out/'local-test-wrapper.mjs').write_bytes(wrapper)
    (a.out/'binding-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps(receipt,indent=2))
if __name__=='__main__':main()
