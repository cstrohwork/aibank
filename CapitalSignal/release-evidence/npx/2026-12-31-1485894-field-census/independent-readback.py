import json,sqlite3,hashlib,collections,pathlib,zipfile,zlib
p=pathlib.Path('retained')
def sh(b):return hashlib.sha256(b).hexdigest()
def pack(o):return json.dumps(o,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
with zipfile.ZipFile('retained.zip') as z:
 assert sorted(z.namelist())==['manifest.json','report.json','review.sqlite']; assert z.testzip() is None
 z.extractall(p)
manifest=json.loads((p/'manifest.json').read_bytes())
for n,v in manifest.items():
 with (p/n).open('rb') as f: assert (p/n).stat().st_size==v['bytes'] and hashlib.file_digest(f,'sha256').hexdigest()==v['sha256']
r=json.loads((p/'report.json').read_bytes())
c=sqlite3.connect('file:retained/review.sqlite?mode=ro&immutable=1',uri=True)
assert c.execute('pragma integrity_check').fetchone()==('ok',) and not c.execute('pragma foreign_key_check').fetchall()
assert c.execute('select count(*) from source').fetchone()[0]==r['sql_counts']['sources']==6
assert c.execute('select count(*) from observation').fetchone()[0]==r['sql_counts']['observations']
assert c.execute('select count(*) from ballot').fetchone()[0]==r['sql_counts']['ballots']
assert c.execute('select count(*) from observation where canonical_mapping is not null or annual_admission<>0').fetchone()==(0,)
assert not c.execute("select 1 from observation o left join ballot b on b.accession=o.accession and b.ordinal=o.ordinal where b.accession is null or lower(hex(b.content_sha256))<>o.content_sha256 or b.series_json<>o.series_json or b.manager_json<>o.manager_json limit 1").fetchall()
c.execute("attach database 'file:/dev/shm/npx-r91/projected/review.sqlite?mode=ro&immutable=1' as prior")
assert c.execute("select count(*) from prior.ballot").fetchone()==(358141,)
assert c.execute("select count(*) from prior.ballot b left join main.ballot p on p.accession=b.accession and p.ordinal=b.ordinal where p.accession is null or p.content_sha256<>b.content_sha256 or p.projected_sha256<>b.projected_sha256 or p.series_json<>b.series_json or p.manager_json<>b.manager_json").fetchone()==(0,)
rows=c.execute("SELECT accession,ordinal,reported_isin,reported_cusip,issuer,disposition,content_sha256 FROM observation WHERE target='US63253R2013' ORDER BY accession,ordinal").fetchall()
expected=sorted([[o['accession'],o['ordinal'],o['reported_isin'],o['reported_cusip'],o['issuer'],o['disposition'],o['content_sha256']] for o in r['target_observations']],key=lambda x:(x[0],x[1]))
assert [list(x) for x in rows]==expected
results=[]
for expected in r['unique_context_field_comparison']:
 a,b=expected['original'],expected['amendment']
 data={}
 for acc in (a,b):
  t={}
  for key,oid,ctx,flds,sha in c.execute('select context_sha,ordinal,context,fields,content_sha256 from ballot where accession=? and context_sha is not null order by context_sha',(acc,)):
   t.setdefault(key,[]).append((oid,ctx,flds,sha))
  data[acc]=t
 x,y=data[a],data[b];both=x.keys()&y.keys();unique=sorted(k for k in both if len(x[k])==len(y[k])==1);amb=both-set(unique)
 counts=collections.Counter();patterns=collections.Counter();sem=collections.Counter();h=hashlib.sha256()
 for k in unique:
  lo,lc,lf,ld=x[k][0];ro,rc,rf,rd=y[k][0]
  literal=zlib.decompress(lc);assert literal==zlib.decompress(rc) and sh(literal)==k.hex()
  l=json.loads(zlib.decompress(lf));rr=json.loads(zlib.decompress(rf))
  delta=sorted(g for g in set(l)|set(rr) if l.get(g)!=rr.get(g))
  counts.update(delta);patterns[pack(delta).decode()]+=1;h.update(pack([lo,ro,k.hex(),ld.hex(),rd.hex(),delta])+b'\n')
  for k2,tg in [('direction_vector_equal','@split_howVoted_per_record'),('split_share_vector_equal','@split_sharesVoted_per_record'),('management_recommendation_vector_equal','@split_managementRecommendation_per_record'),('proposal_shares_group_equal','sharesVoted'),('loaned_shares_group_equal','sharesOnLoan')]:
   sem[k2]+=int(l.get(tg) is not None and l.get(tg)==rr.get(tg))
 vals={'unique_pairs':len(unique),'ambiguous_shared_keys':len(amb),'ambiguous_original_rows':sum(len(x[k]) for k in amb),'ambiguous_amendment_rows':sum(len(y[k]) for k in amb),'original_only_key_rows':sum(len(x[k]) for k in x.keys()-y.keys()),'amendment_only_key_rows':sum(len(y[k]) for k in y.keys()-x.keys()),'changed_group_counts':dict(counts),'changed_group_patterns':dict(patterns),'literal_vote_vector_equal_counts':dict(sem),'pair_vector_sha256':h.hexdigest()}
 for k,v in vals.items():assert expected[k]==v,(k,v,expected[k])
 results.append({'original':a,'amendment':b,**vals})
with pathlib.Path('retained.zip').open('rb') as f: zip_sha=hashlib.file_digest(f,'sha256').hexdigest()
# Keep detailed source records and vector counts, not entire 150MB artifact text.
out={'manifest':manifest,'manifest_sha256':sh((p/'manifest.json').read_bytes()),'zip_sha256':zip_sha,'sql_counts':r['sql_counts'],'archive':r['archive'],'assets':r['assets'],'sources':r['sources'],'target_rows_sha256':sh(pack(rows)),'target_row_count':len(rows),'errors':r['errors'],'seconds':r['seconds'],'unique_context_field_comparison':r['unique_context_field_comparison'],'independent_comparisons':results,'prior_exact_ordinal_content_projected_series_manager_match':358141,'filer_archive_roster':r['filer_archive_roster']}
print(json.dumps(out))
