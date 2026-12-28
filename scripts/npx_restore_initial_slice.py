"""Restore exact staged artifacts; never deploy or overwrite."""
import gzip,hashlib,json,pathlib,sys
def sha(b):return hashlib.sha256(b).hexdigest()
def run(src,out):
 out.mkdir(exist_ok=False);m=json.loads((src/'artifact-manifest.json').read_bytes())
 for n,d in m.items():
  assert n in ('slice.sqlite','reader.sqlite','npx-initial-release-candidate.mjs')
  chunks=[]
  for p in d['parts']:
   assert pathlib.Path(p['path']).name==p['path'];b=(src/p['path']).read_bytes();assert len(b)==p['bytes'] and sha(b)==p['sha256'];chunks.append(b)
  packed=b''.join(chunks);assert len(packed)==d['gzip_bytes'] and sha(packed)==d['gzip_sha256']
  raw=gzip.decompress(packed);assert len(raw)==d['raw_bytes'] and sha(raw)==d['raw_sha256'];(out/n).write_bytes(raw)
if __name__=='__main__':run(*map(pathlib.Path,sys.argv[1:]))
