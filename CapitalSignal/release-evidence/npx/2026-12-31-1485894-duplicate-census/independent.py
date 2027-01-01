import pathlib,sqlite3,hashlib,zipfile,json,zlib,collections
p=pathlib.Path('retained');prev=pathlib.Path('/dev/shm/npx-r92/retained/review.sqlite')
def packed(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode()
def sha(x):return hashlib.sha256(x).hexdigest()
def fh(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
assert fh(prev)=='f81e4f4076aac2c1a95bf624137a6a323296a88bd285476c42352a773c15d32a'
with zipfile.ZipFile('retained.zip') as z:
 assert sorted(z.namelist())==['manifest.json','report.json','review.sqlite'] and z.testzip() is None
 z.extractall(p)
m=json.loads((p/'manifest.json').read_bytes())
for n,v in m.items():
 assert (p/n).stat().st_size==v['bytes'] and fh(p/n)==v['sha256']
r=json.loads((p/'report.json').read_bytes());c=sqlite3.connect((p/'review.sqlite').resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
assert c.execute('pragma integrity_check').fetchone()==('ok',) and not c.execute('pragma foreign_key_check').fetchall()
c.execute("attach database 'file:"+str(prev)+"?mode=ro&immutable=1' as prior")
assert c.execute('select count(*) from ballot').fetchone()==(358141,) and c.execute('select count(*) from source').fetchone()==(4,)
assert c.execute('select count(*) from prior.ballot').fetchone()==(358141,)
pairs=[('0001193125-26-372439','0001193125-26-376631'),('0001193125-26-372440','0001193125-26-376630')]
data={};sources={};all_rows=0
for acc in sorted(a for pair in pairs for a in pair):
 priorrow=c.execute('select raw_sha256,source_proposals from prior.source where accession=?',(acc,)).fetchone()
 newrow=c.execute('select raw_sha256,proposals from main.source where accession=?',(acc,)).fetchone()
 assert priorrow==newrow
 raw_count=0;counts=collections.Counter();counter=collections.Counter();h=hashlib.sha256()
 for ordinal,d,k,pj,order,vs,ii,prior_d,prior_k,fg,prior_context in c.execute('select n.ordinal,n.content_sha,n.context_sha,n.projection_sha,n.direct_order,n.vote_source,n.isin,o.content_sha256,o.context_sha,o.fields,o.context from main.ballot n left join prior.ballot o on o.accession=n.accession and o.ordinal=n.ordinal where n.accession=? order by n.ordinal',(acc,)):
  assert ordinal==raw_count+1 and d==prior_d and k==prior_k and sha(zlib.decompress(prior_context))==k.hex()
  groups=json.loads(zlib.decompress(fg));direct=json.loads(order);source=json.loads(vs);isin=json.loads(ii)
  assert groups['@direct_order']==sha(packed(direct))
  assert direct.count('voteSource')==len(source) and direct.count('isin')==len(isin) and len(source)<=1 and len(isin)<=1
  for name,subtree in [('voteSource',source),('isin',isin)]:
   assert groups.get(name)==(sha(packed(subtree)) if subtree else None)
   assert all(v[0]==name for v in subtree)
  unchanged={key:value for key,value in groups.items() if key not in ('isin','voteSource','@direct_order')}
  old_order=[key for key in direct if key not in ('isin','voteSource')]
  assert sha(packed([unchanged,old_order]))==pj.hex()
  counter[k,pj]+=1;counts[vs]+=1;raw_count+=1
  h.update(packed([ordinal,d.hex(),k.hex(),pj.hex(),order,vs,ii])+b'\n')
 assert raw_count==priorrow[1] and r['result']['sources'][acc]=={'rows':raw_count,'vote_source_literal_subtrees':dict(counts),'row_vector_sha256':h.hexdigest()}
 data[acc]=counter;sources[acc]={'rows':raw_count,'literal_source':dict(counts),'row_vector_sha256':h.hexdigest()};all_rows+=raw_count
assert all_rows==358141
checks=[]
for a,b in pairs:
 x,y=data[a],data[b]
 lx=collections.Counter();ly=collections.Counter()
 for (k,pj),n in x.items():lx[k]+=n
 for (k,pj),n in y.items():ly[k]+=n
 common=lx.keys()&ly.keys();unique={k for k in common if lx[k]==ly[k]==1};amb=common-unique
 overlap=x&y
 overlaps=collections.Counter()
 for (k,pj),n in overlap.items():overlaps[k]+=n
 u_sum=sum(overlaps[k] for k in unique);d_sum=sum(overlaps[k] for k in amb)
 out={'original':a,'amendment':b,'unique_contexts':len(unique),'unique_context_projection_overlap':u_sum,'ambiguous_shared_contexts':len(amb),'ambiguous_original_rows':sum(lx[k] for k in amb),'ambiguous_amended_rows':sum(ly[k] for k in amb),'ambiguous_projection_multiset_overlap':d_sum,'ambiguous_equal_multisets':sum(overlaps[k]==lx[k]==ly[k] for k in amb),'ambiguous_unequal_multisets':sum(not(overlaps[k]==lx[k]==ly[k]) for k in amb),'one_sided_original_rows':sum(lx[k] for k in lx.keys()-ly.keys()),'one_sided_amendment_rows':sum(ly[k] for k in ly.keys()-lx.keys()),'original_rows_not_projected_overlap':sum((x-y).values()),'amendment_rows_not_projected_overlap':sum((y-x).values()),'effective_admission':False}
 expected=next(rp for rp in r['result']['pairs'] if (rp['original'],rp['amendment'])==(a,b))
 for k,v in out.items():assert expected[k]==v,(k,v,expected[k])
 # Reconstruct exact residual and all group vector independently.
 lxmap=collections.defaultdict(dict);lymap=collections.defaultdict(dict)
 for (k,pj),n in x.items():lxmap[k][pj]=n
 for (k,pj),n in y.items():lymap[k][pj]=n
 h=hashlib.sha256();res=[]
 for k in sorted(lx.keys()|ly.keys()):
  l=lxmap.get(k,{});rr=lymap.get(k,{})
  h.update(packed([k.hex(),[[j.hex(),n] for j,n in sorted(l.items())],[[j.hex(),n] for j,n in sorted(rr.items())]])+b'\n')
  if l!=rr:
   d=collections.Counter(l)-collections.Counter(rr);e=collections.Counter(rr)-collections.Counter(l)
   res.append({'context_sha256':k.hex(),'original_rows':lx[k],'amendment_rows':ly[k],'overlap':overlaps[k],'original_only':[[j.hex(),n] for j,n in sorted(d.items())],'amendment_only':[[j.hex(),n] for j,n in sorted(e.items())]})
 assert h.hexdigest()==expected['projection_group_vector_sha256'] and res==expected['residual_contexts']
 checks.append({**out,'projection_group_vector_sha256':h.hexdigest(),'residual_contexts':res})
out={'zip_sha256':fh(pathlib.Path('retained.zip')),'zip_bytes':pathlib.Path('retained.zip').stat().st_size,'manifest_sha256':fh(p/'manifest.json'),'manifest':m,'prior_sqlite_sha256':fh(prev),'matched_exact_prior_ordinals_full_content_context_literal_group_hashes':all_rows,'sources':sources,'pairs':checks,'archive':r['archive'],'assets':r['assets'],'source_proofs':r['sources'],'seconds':r['seconds'],'admission':False}
print(json.dumps(out))
