"""Independent readback using scaled integers, not producer Fraction or helper functions."""
import collections, decimal, gzip, hashlib, json, math, pathlib, sqlite3
BASE=pathlib.Path('npx-run');R=BASE/'run26'
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def ro(p):return sqlite3.connect(p.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
def integer_decimal(text):
    v=decimal.Decimal(text);t=v.as_tuple();assert v.is_finite() and not t.sign
    coeff=0
    for d in t.digits:coeff=10*coeff+d
    return coeff,t.exponent
def rational(n,exponent):
    if exponent>=0:return str(n*10**exponent)
    d=10**(-exponent);g=math.gcd(n,d);return str(n//g) if d//g==1 else f'{n//g}/{d//g}'
def source_amounts(raw,splits):
    cs=[integer_decimal(raw)]+[integer_decimal(s['sharesVoted']) for s in splits]
    e=min(x[1] for x in cs);parent,*amounts=[n*10**(exp-e) for n,exp in cs];sm=sum(amounts);difference=sm-parent
    if not difference:shape='exact_equal'
    elif not parent:shape='zero_parent_positive_splits'
    elif not sm:shape='positive_parent_zero_splits'
    elif difference>0:shape='positive_split_excess'
    else:shape='positive_parent_excess'
    return (shape,rational(parent,e),rational(sm,e),rational(difference,e),int(parent>0 and sm==2*parent),int(any(a==b for i,a in enumerate(splits) for b in splits[i+1:])))
def main():
    r=json.loads((R/'triage.json').read_text());out=R/'anomaly.sqlite';assert sha(out)==r['output_sqlite_sha256']
    counts=collections.Counter();serial=hashlib.sha256();filings=set();total=0
    with ro(out) as dst:
        assert dst.execute('PRAGMA integrity_check').fetchall()==[('ok',)] and not dst.execute('PRAGMA foreign_key_check').fetchall()
        for p in r['inputs']:
            f=BASE/p['path'];assert sha(f)==p['sqlite_sha256'];assert f.stat().st_size==p['sqlite_bytes']
            with ro(f) as db:
                for a,cik,url,raw,rows,admission in db.execute('SELECT accession,cik,source_url,raw_sha256,source_rows,admission FROM review_filings ORDER BY accession'):
                    assert a not in filings and admission==0;filings.add(a)
                    assert dst.execute('SELECT * FROM sources WHERE accession=?',(a,)).fetchone()==(a,cik,url,raw,rows,p['sqlite_sha256'],0)
                    actual=dst.execute('SELECT count(*) FROM anomaly WHERE accession=?',(a,)).fetchone()[0]
                    expect=db.execute("SELECT count(*) FROM review_rows WHERE accession=? AND metric_diagnostic IN ('numeric_mismatch','unresolved_direction')",(a,)).fetchone()[0]
                    assert actual==expect;total+=actual
                    for o,cusip,issuer,raw_parent,status,error,subtree in db.execute("SELECT source_ordinal,cusip,issuer_name,shares_voted_as_filed,metric_diagnostic,row_error,source_subtree_sha256 FROM review_rows WHERE accession=? AND metric_diagnostic IN ('numeric_mismatch','unresolved_direction') ORDER BY source_ordinal",(a,)):
                        sl=[json.loads(x[0]) for x in db.execute('SELECT raw_fields FROM review_splits WHERE accession=? AND source_ordinal=? ORDER BY split_ordinal',(a,o))]
                        d=dst.execute('SELECT * FROM anomaly WHERE accession=? AND ordinal=?',(a,o)).fetchone()
                        ar=source_amounts(raw_parent,sl)
                        assert d[:5]==(a,o,cusip,issuer,raw_parent) and json.loads(d[5])==sl and d[6:8]==(status,error) and d[8:14]==ar and d[14:]==(subtree,0)
                        assert (status=='numeric_mismatch')==(ar[0]!='exact_equal')
                        counts[ar[0]]+=1
                        serial.update(json.dumps(d,sort_keys=True,separators=(',',':')).encode()+b'\n')
        assert total==dst.execute('SELECT count(*) FROM anomaly').fetchone()[0]==r['diagnostic_rows']
        assert len(filings)==dst.execute('SELECT count(*) FROM sources').fetchone()[0]==r['local_distinct_held_accessions']
        assert dict(counts)==r['exact_shapes']
        assert dst.execute('SELECT count(*) FROM anomaly WHERE admission!=0').fetchone()==(0,)
    result={'method':'independent scaled-integer exact arithmetic, full anomaly-row and source-tuple comparison to pinned prior materialized SQLite, not producer import','source_sqlite':len(r['inputs']),'source_accessions':len(filings),'exact_diagnostic_rows':total,'exact_counts':counts,'ordered_rows_sha256':serial.hexdigest(),'output_sha256':sha(out),'integrity':'ok','admission':0}
    (R/'independent.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
