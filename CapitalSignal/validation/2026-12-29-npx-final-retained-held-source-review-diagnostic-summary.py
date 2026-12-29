"""Read-only classification of already independently verified literal share mismatches."""
import collections,decimal,json,pathlib,sqlite3
from decimal import Decimal as D
root=pathlib.Path('run29')
results=[];tot=collections.Counter()
for p in sorted(root.glob('c[0-9]*/independent.json')):
 i=json.load(p.open());db=p.parent/'review.sqlite'
 r=json.load((p.parent/'review.json').open())
 co=collections.Counter();directions=collections.Counter();witness={}
 conn=sqlite3.connect('file:'+str(db)+'?mode=ro&immutable=1',uri=True)
 # Avoid binary float SUM; source shares are decimal text.
 for a,o,parent,raw in conn.execute("SELECT accession,source_ordinal,shares_voted_as_filed,raw_fields FROM review_rows WHERE metric_diagnostic='numeric_mismatch' ORDER BY accession,source_ordinal"):
  a_s=D(parent);split=list(conn.execute('SELECT raw_fields FROM review_splits WHERE accession=? AND source_ordinal=? ORDER BY split_ordinal',(a,o)))
  splits=[json.loads(s[0]) for s in split]
  b_s=sum((D(s['sharesVoted']) for s in splits if s.get('sharesVoted') not in (None,'')),D(0))
  assert a_s!=b_s
  # These are source discrepancy families only. Do not infer non-votes or eligibility.
  if a_s>0 and b_s==0:k='positive_parent_zero_split_sum'
  elif a_s==0 and b_s>0:k='zero_parent_positive_split_sum'
  elif a_s>b_s:k='parent_greater_than_split_sum'
  else:k='split_sum_greater_than_parent'
  co[k]+=1
  for s in splits:directions[str(s.get('howVoted'))]+=1
  if k not in witness:witness[k]={'accession':a,'source_ordinal':o,'parent':str(a_s),'split_sum':str(b_s),'raw_split_fields':splits}
 conn.close()
 assert sum(co.values())==i['exact_matches'].get('mismatches',0)
 tot.update(co)
 results.append({'accession':r['exact_held_accession'],'source_url':r['records'][0]['source_url'],'source_sha256':r['records'][0]['source_sha256'],'sqlite_sha256':i['sqlite_sha256'],'conflict_types':dict(co),'raw_split_directions_on_conflict_rows':dict(directions),'first_witness_by_type':witness})
out={'scope':'Source-literal numeric discrepancy triage of independently verified held review SQL only; no eligibility, abstain/not-voted inference, canonical normalization or admission.','cohort_count':len(results),'conflict_counts':dict(tot),'rows':results}
(root/'diagnostic-summary.json').write_text(json.dumps(out,indent=2)+'\n')
print(out['cohort_count'],out['conflict_counts'])
