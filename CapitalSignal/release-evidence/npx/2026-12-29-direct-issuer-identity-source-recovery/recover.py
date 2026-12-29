"""Targeted legacy singular issuerCusip recovery, not archive re-acquisition."""
import scan,json,gzip,hashlib,pathlib,shutil,collections,sqlite3
P=pathlib.Path;root=P('run40')
s=json.load(open(root/'scan.json'));(root/'scan-first.json').write_text(json.dumps({k:s[k] for k in ('metrics','holds_by_reason','target_token_holds')},indent=2)+'\n')
index=json.load(open(root/'cache-index.json'));d=sqlite3.connect('file:run39/identity-review.sqlite?mode=ro&immutable=1',uri=True)
ids={x[0] for x in d.execute('select distinct cusip from source_security')}
left=[];fixed=[];reasons=collections.Counter()
by_asset={x['asset_name']:x for x in s['assets']}
for h in s['target_token_holds']:
 a=h['accession'];n=h['asset'];r=next(x for x in index['avail'][n] if x['accession']==a)
 f=root/'held-originals'/(a+'.txt.gz');b=f.read_bytes();raw=gzip.decompress(b)
 assert len(raw)==r['raw_bytes'] and scan.sha(raw)==r['sha256'] and len(b)==r['archive_bytes']
 obs,why=scan.parse(raw,r)
 if why:
  left.append(dict(h,reason=why));reasons[why]+=1;continue
 obs=[x for x in obs if x['cusip'] in ids]
 if not obs:
  s['metrics']['non_cover_literal_hit']+=1;continue
 assert len(obs)==1
 shutil.copyfile(f,root/'originals'/f.name)
 s['source_members'][a]=dict(r,local_member='originals/'+f.name,compressed_sha256=scan.sha(b))
 s['cover_observations'].extend(obs);fixed.extend(obs);by_asset[n]['matched_cover_members']+=1
s['metrics']['cover_member_matches']+=len(fixed);s['target_token_holds']=left;s['holds_by_reason']=dict(reasons)
s['targeted_schema_recovery']={'legacy_singleton_cover_cusip_members':len(fixed),'accessions':[x['accession'] for x in fixed],'remaining_multi_cusip_hold':len(left)}
(root/'scan.json').write_text(json.dumps(s,indent=2)+'\n')
print(json.dumps(s['targeted_schema_recovery'],indent=2))
