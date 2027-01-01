"""Exact read-only residual source row ledger; no amendment pairing or inference."""
import json,sqlite3,zlib,collections,pathlib
r=json.loads(pathlib.Path('retained/report.json').read_bytes())
c=sqlite3.connect(pathlib.Path('retained/review.sqlite').resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
c.execute("attach database 'file:/dev/shm/npx-r92/retained/review.sqlite?mode=ro&immutable=1' as prior")
out=[]
for pair in r['result']['pairs']:
 a,b=pair['original'],pair['amendment'];res=[]
 for e in pair['residual_contexts']:
  k=bytes.fromhex(e['context_sha256']);sides={}
  for acc,side in [(a,'original'),(b,'amendment')]:
   groups=collections.defaultdict(list);ctx=None
   for ordinal,pj,full,vs,ii,f,q in c.execute('select n.ordinal,n.projection_sha,n.content_sha,n.vote_source,n.isin,o.fields,o.context from main.ballot n join prior.ballot o on o.accession=n.accession and o.ordinal=n.ordinal where n.accession=? and n.context_sha=?',(acc,k)):
    literal=json.loads(zlib.decompress(q));assert ctx is None or ctx==literal;ctx=literal
    groups[pj.hex()].append({'ordinal':ordinal,'content_sha256':full.hex(),'voteSource':json.loads(vs),'isin':json.loads(ii),'group_hashes':json.loads(zlib.decompress(f))})
   residue={p:n for p,n in e[side+'_only']}
   # Never choose a specific duplicate as effective unmatched; list every candidate ordinal for excess group.
   side_rows=[{'projection_sha256':p,'source_multiplicity':len(groups[p]),'excess_multiplicity':n,'candidate_ordinals':groups[p]} for p,n in sorted(residue.items())]
   assert all(x['source_multiplicity']>=x['excess_multiplicity'] for x in side_rows)
   sides[side]={'literal_context':ctx,'all_rows':sum(map(len,groups.values())),'residual_groups':side_rows}
  assert sides['original']['all_rows']==e['original_rows'] and sides['amendment']['all_rows']==e['amendment_rows']
  res.append({'context_sha256':k.hex(),'comparison':e,'sides':sides,'effective_pairing':False})
 assert sum(sum(x[1] for x in e['comparison']['original_only']) for e in res)==pair['original_rows_not_projected_overlap']
 assert sum(sum(x[1] for x in e['comparison']['amendment_only']) for e in res)==pair['amendment_rows_not_projected_overlap']
 out.append({'original':a,'amendment':b,'contexts':res,'effective_pairing':False})
print(json.dumps(out,sort_keys=True,separators=(',',':')))
