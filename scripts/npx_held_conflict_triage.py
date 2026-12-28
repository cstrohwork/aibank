#!/usr/bin/env python3
"""Read-only diagnostic on independently witnessed held rows, not correction."""
import argparse,collections,decimal,hashlib,json,pathlib,sqlite3
from contextlib import closing
D=decimal.Decimal
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def bucket(total,amounts):
    if not amounts or any(x<0 or not x.is_finite() for x in [total,*amounts]):
        raise ValueError('invalid amounts')
    summed=sum(amounts,D(0))
    if summed==total:raise ValueError('not a mismatch')
    if total==0 and summed>0:return 'zero_reported_positive_split'
    if total>0 and summed==0:return 'positive_reported_zero_split'
    if abs(summed-total)<=D('0.000000001'):return 'sub_nano_absolute_difference'
    if len(amounts)>1 and all(x==total for x in amounts):return 'every_split_equals_reported_total'
    return 'remaining_split_shortfall' if summed<total else 'remaining_split_excess'
def run(db_path,review,readback,output):
    if not __debug__:raise RuntimeError('assertions required')
    if output.exists():raise FileExistsError(output)
    r=json.loads(review.read_bytes());w=json.loads(readback.read_bytes())
    assert sha(db_path)==r['sqlite_sha256']==w['sqlite_sha256']
    assert r['canonical_rows_added']==r['annual_rows_added']==w['canonical_rows_added']==w['annual_rows_added']==0
    assert r['row_gate_counts']['strict_row_rejected']==w['exact_matches']['mismatches']
    all_counts=collections.Counter();direction_counts=collections.defaultdict(collections.Counter);rows=[]
    with closing(sqlite3.connect(db_path.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)) as db:
        assert db.execute('PRAGMA quick_check').fetchone()==('ok',)
        assert db.execute('SELECT count(*) FROM review_rows WHERE admission<>0').fetchone()==(0,)
        for a,o,t in db.execute("SELECT accession,source_ordinal,shares_voted_as_filed FROM review_rows WHERE row_gate='strict_row_rejected' ORDER BY accession,source_ordinal"):
            splits=[json.loads(x[0]) for x in db.execute('SELECT raw_fields FROM review_splits WHERE accession=? AND source_ordinal=? ORDER BY split_ordinal',(a,o))]
            total=D(t);amounts=[D(x['sharesVoted']) for x in splits];summed=sum(amounts,D(0))
            kind=bucket(total,amounts);all_counts[kind]+=1
            directions=' | '.join(sorted(set(x.get('howVoted','').strip().upper() for x in splits)))
            direction_counts[kind][directions]+=1
            rows.append({'accession':a,'source_ordinal':o,'reported_as_filed':t,'split_records_as_filed':splits,
                         'exact_split_sum':str(summed),'exact_difference':str(summed-total),'diagnostic':kind,'admission':0})
    assert len(rows)==w['exact_matches']['mismatches']
    result={'scope':'Exact Decimal conflict triage, no inferred correction, non-voted amount, eligibility or reclassification.',
            'review_sha256':sha(review),'independent_readback_sha256':sha(readback),'sqlite_sha256':sha(db_path),
            'counts':dict(all_counts),'direction_sets':{k:dict(v) for k,v in direction_counts.items()},
            'canonical_rows_added':0,'annual_rows_added':0,'conflicts':rows}
    output.write_text(json.dumps(result,indent=2)+'\n')
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('db_path','review','readback','output'):p.add_argument('--'+n.replace('_','-'),type=pathlib.Path,required=True)
    run(**vars(p.parse_args()))
