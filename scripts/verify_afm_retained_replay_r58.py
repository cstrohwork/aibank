# Read-only local QA harness; use fresh isolated directory and exact pins in the R58 receipt.
import hashlib,json,os,pathlib,shutil,subprocess,time
root=pathlib.Path.cwd()
d=next((root/'afm_substantial_holdings_register').iterdir())
m=json.loads((d/'manifest.json').read_text())
expected='3dd8bfecf6497f088e9d445b26942836169023f01cd220f0edaacba8f3bd674b'
def sha(p):
    with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def hashes(p): return {x.name:sha(x) for x in p.iterdir() if x.is_file()}
def call(p, since='2026-01-01'):
    start=time.perf_counter()
    a=subprocess.run(['python',str(root/'stage.py'),'afm-csv',str(d/'source.csv'),str(p),
        '--source-url','https://www.afm.nl/export.aspx?format=csv&type=1331d46f-3fb6-4a36-b903-9584972675af',
        '--source-record-id','afm-full-export-51268510939','--since',since,
        '--retrieved-at','2026-12-26T18:54:00Z'],capture_output=True,text=True,timeout=100)
    return dict(rc=a.returncode,elapsed=round(time.perf_counter()-start,3),stderr=a.stderr.strip()[:250])
original=hashes(d)
assert sha(root/'source.zip')==expected
res={}
# exact retained unchanged replay, no new data writes
res['normal']=call(root)
assert res['normal']['rc']==0 and hashes(d)==original
# same source bytes, different selection boundary; original not reinterpreted
res['changed_selection']=call(root,'2026-03-01')
assert res['changed_selection']['rc']==2 and hashes(d)==original
# damaged copy with modified same-length position plus a matching modified manifest hash
scratch=root/'damaged'
dst=scratch/d.parent.name/d.name
dst.parent.mkdir(parents=True)
shutil.copytree(d,dst)
p=dst/'positions.jsonl'
with p.open('r+b') as f:
    line=f.readline()
    token=b'"confidence": "reported_unreconciled_component"'
    altered=line.replace(token,b'"confidence": "tampered_unreconciled_component"')
    assert len(altered)==len(line) and altered!=line
    f.seek(0); f.write(altered)
mm=json.loads((dst/'manifest.json').read_text())
mm['files']['positions.jsonl']['sha256']=sha(p)
(dst/'manifest.json').write_text(json.dumps(mm))
test_before=hashes(dst)
res['rehash_mutation']=call(scratch)
assert res['rehash_mutation']['rc']==2 and hashes(dst)==test_before and hashes(d)==original
# source manifest restored but file unavailable in isolated copy
shutil.copyfile(d/'manifest.json',dst/'manifest.json')
shutil.copyfile(d/'positions.jsonl',dst/'positions.jsonl')
(dst/'entities.jsonl').unlink()
test_before=hashes(dst)
res['missing_payload']=call(scratch)
assert res['missing_payload']['rc']==2 and hashes(dst)==test_before and hashes(d)==original
print(json.dumps({'artifact_sha256':expected,'source_sha256':m['source_sha256'],'manifest':original['manifest.json'],'source_counts':m['counts'],'checks':res,'original_unchanged':hashes(d)==original},indent=2))
