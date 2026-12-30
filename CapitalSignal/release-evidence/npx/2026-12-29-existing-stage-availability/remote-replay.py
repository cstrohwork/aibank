"""Verify independently fetched immutable files before host admission, read only except disposable SQLite copies."""
import argparse, base64, gzip, hashlib, json
from pathlib import Path
def sha(data):return hashlib.sha256(data).hexdigest()
def git(data):return hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()
def run(root,pins):
    assert __debug__
    p=json.loads(pins.read_bytes())
    raw=(root/'artifact-manifest.json').read_bytes()
    assert git(raw)==p['manifestGit']=='758486d7b5179bce81c74329aa83dc5205c09173'
    manifest=json.loads(raw);parts={x['name']:x for x in p['parts']}
    assert len(parts)==17
    products={}
    for name,x in manifest.items():
        chunk=[]
        for s in x['parts']:
            b=(root/s['path']).read_bytes();pin=parts[s['path']]
            assert len(b)==s['bytes']==pin['bytes'] and sha(b)==s['sha256']==pin['sha256'] and git(b)==pin['git_blob']
            chunk.append(b)
        z=b''.join(chunk);assert len(z)==x['gzip_bytes'] and sha(z)==x['gzip_sha256']
        body=gzip.decompress(z)
        assert len(body)==x['raw_bytes'] and sha(body)==x['raw_sha256']
        products[name]={'raw_bytes':len(body),'raw_sha256':sha(body),'gzip_bytes':len(z),'gzip_sha256':sha(z),'parts':len(chunk)}
        if name.endswith('.sqlite'):
            (root/name).write_bytes(body)
        else: module=body
    assert sha(module)=='4c51c1953f2704f1d8e4b8931742e84f8731f747d901b4ecf0ac4e8d8d967444'
    prefix=b'export const PREVIEW_CANDIDATE=Object.freeze(';assert module.startswith(prefix) and module.strip().endswith(b');')
    data=json.loads(module[len(prefix):].strip()[:-2])
    assert data['releaseTag']=='npx-serving-slice-20261228-1'
    index=(root/'serving-index.json').read_bytes()
    assert git(index)==p['indexGit']=='2f2bf90c5f3979f9f5fb9e8c14f115ef105239ad'
    assert sha(index)=='174d77d9dced5bb678b6e21375e8babae67131710c6e844994ca959d907a1827'
    idx=json.loads(index);expected=[{'name':'serving-index.json','bytes':len(index),'sha256':sha(index)}]
    for route in idx['routes']:expected.extend(route['assets'])
    expected.extend(idx['search']['assets'])
    ref={x['name']:(x['bytes'],x['sha256']) for x in expected}
    got={x['name']:(x['bytes'],x['sha256']) for x in data['assets']}
    assert len(ref)==len(got)==45 and ref==got and set(data['embeddedSlice'])==set(ref)
    size=0
    for name,(n,h) in got.items():
        b=base64.b64decode(data['embeddedSlice'][name],validate=True)
        assert len(b)==n and sha(b)==h
        if name=='serving-index.json':assert b==index
        size+=n
    assert size==952047
    sz=(root/'source-original-member.gz').read_bytes()
    enc=base64.b64encode(sz)
    # Source file is stored as base64 text; Git object hash of source text was
    # recorded by the connector, while the independently decoded compressed
    # and raw original digests are checked here and in the DOM/SQL replay.
    source=gzip.decompress(sz)
    assert len(source)==174047 and sha(source)=='b44bf754cb1027b45716942bbd381aab19a8845334e79ff81f4f4e4a861ab237'
    return {'pinned_commit':p['commit'],'manifest_blob':p['manifestGit'],'parts_verified':len(parts),'products':products,'original_gzip_sha256':sha(sz),'original_raw_sha256':sha(source),'original_raw_bytes':len(source),'index_git':git(index),'index_sha256':sha(index),'embedded_assets_exact':len(got),'embedded_total_bytes':size,'module_static_original_file_count':len(data['staticText']),'scope':idx['release_scope'],'no_hosted_admission':True}
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('root',type=Path);parser.add_argument('pins',type=Path);parser.add_argument('receipt',type=Path)
    a=parser.parse_args();a.receipt.write_text(json.dumps(run(a.root,a.pins),indent=2)+'\n')
