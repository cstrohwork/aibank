"""Compare strict gate state across exact prior projected-context multiset, never effective pairing."""
import sqlite3,collections,json,hashlib,pathlib,sys
p=pathlib.Path(sys.argv[2])
with p.open('rb') as f:sha=hashlib.file_digest(f,'sha256').hexdigest()
assert sha=='995c0284a5ea1298a38eb9a689301f47d7471eb80102b22beba9860eefbeda93'
db=sqlite3.connect(pathlib.Path(sys.argv[1]).resolve().as_uri()+'?mode=ro&immutable=1',uri=True);db.execute('attach database ? as prior',(p.resolve().as_uri()+'?mode=ro&immutable=1',))
assert db.execute('select accession,ordinal,content_sha256 from ballot except select accession,ordinal,content_sha from prior.ballot').fetchone() is None
assert db.execute('select accession,ordinal,content_sha from prior.ballot except select accession,ordinal,content_sha256 from ballot').fetchone() is None
r=[]
for a,b in [('0001193125-26-372439','0001193125-26-376631'),('0001193125-26-372440','0001193125-26-376630')]:
 for metric in ['numeric_mismatch','unresolved_direction','zero_voted','reconciled']:
  by={}
  for k in (a,b):
   by[k]=collections.Counter((c.hex(),p.hex()) for c,p in db.execute('select p.context_sha,p.projection_sha from ballot b join prior.ballot p on p.accession=b.accession and p.ordinal=b.ordinal where b.accession=? and b.metric=?',(k,metric)))
  ac,bc=by[a],by[b];overlap=ac&bc;left=ac-bc;right=bc-ac
  q={'original':a,'amendment':b,'metric':metric,'original_rows':sum(ac.values()),'amendment_rows':sum(bc.values()),'exact_projected_context_multiset_overlap':sum(overlap.values()),'original_residual':sum(left.values()),'amendment_residual':sum(right.values())}
  if metric=='numeric_mismatch':
   for k,rs,side in [(a,left,'original'),(b,right,'amendment')]:
    q[side+'_residual_groups']=[[c,p,n] for (c,p),n in sorted(rs.items())]
  r.append(q)
pathlib.Path(sys.argv[3]).write_text(json.dumps({'prior_sqlite_sha256':sha,'rows':r,'admissions':0},sort_keys=True,indent=2)+'\n')
