import hashlib,json,pathlib,sys,zipfile
p=pathlib.Path(sys.argv[1]);dest=pathlib.Path(sys.argv[2]);assert not dest.exists();dest.mkdir(parents=True)
with zipfile.ZipFile(p) as z:
 m=json.loads(z.read('member-manifest.json'));assert len(z.namelist())==len(set(z.namelist())) and set(z.namelist())==set(m)|{'member-manifest.json'} and z.testzip() is None
 for n,v in m.items():
  assert not n.startswith('/') and '..' not in pathlib.Path(n).parts and z.getinfo(n).file_size==v['bytes'];b=z.read(n);assert hashlib.sha256(b).hexdigest()==v['sha256'];q=dest/n;q.parent.mkdir(parents=True,exist_ok=True);q.write_bytes(b)
with p.open('rb') as f:print(json.dumps({'sha256':hashlib.file_digest(f,'sha256').hexdigest(),'bytes':p.stat().st_size,'members':len(m)+1,'all_crc_and_sha256_pass':True}))
