"""Reassemble verified Git blob pieces and independently read SQLite in read-only mode."""
import pathlib,hashlib,json,gzip,sys
from build_held_review_index import proof
root=pathlib.Path(sys.argv[1]);dest=pathlib.Path(sys.argv[2]);dest.mkdir(exist_ok=True)
m=json.loads((root/'chunk-manifest.json').read_text());pins=json.loads((root/'compression.json').read_text())
def exact(b,p):return len(b)==p.get('size',p.get('bytes')) and hashlib.sha256(b).hexdigest()==p['sha256']
for name,r in m.items():
 pieces=[]
 for x in r['parts']:
  b=(root/x['name']).read_bytes()
  if not exact(b,x):raise ValueError('part digest mismatch')
  pieces.append(b)
 z=b''.join(pieces)
 if not exact(z,r) or not exact(z,pins[name]):raise ValueError('compressed digest mismatch')
 plain=gzip.decompress(z);rawname=name.removesuffix('.gz')
 if not exact(plain,pins[rawname]):raise ValueError('uncompressed digest mismatch')
 (dest/rawname).write_bytes(plain)
r=json.loads((dest/'direction-identity-holds.json').read_text())
if len(r['rows'])!=461 or any(x['annual_admission'] or x['eligible_shares'] is not None or x['non_voted_shares'] is not None for x in r['rows']):raise ValueError('held row count or admission')
p=proof(dest/'held-review.sqlite')
if json.loads(json.dumps(p))!=json.loads((root/'held-review-readback.json').read_text()):raise ValueError('physical SQLite receipt mismatch')
print(json.dumps(p,indent=2))
