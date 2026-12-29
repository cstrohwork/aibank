import hashlib,json,pathlib,sys,zipfile
p=pathlib.Path(sys.argv[1]);dest=pathlib.Path(sys.argv[2]);assert not dest.exists();dest.mkdir(parents=True)
with zipfile.ZipFile(p) as z:
 assert z.testzip() is None
 manifest=json.loads(z.read('member-manifest.json')); assert len(z.namelist())==len(manifest)+1 and set(z.namelist())==set(manifest)|{'member-manifest.json'}
 for n,r in manifest.items():
  name=pathlib.PurePosixPath(n);assert not name.is_absolute() and '..' not in name.parts
  b=z.read(n);assert len(b)==r['bytes'] and hashlib.sha256(b).hexdigest()==r['sha256']
  t=dest/n;t.parent.mkdir(parents=True,exist_ok=True);t.write_bytes(b)
with p.open('rb') as f:print(json.dumps({'sha256':hashlib.file_digest(f,'sha256').hexdigest(),'bytes':p.stat().st_size,'members':len(manifest)+1,'all_crc_and_sha256_pass':True}))
