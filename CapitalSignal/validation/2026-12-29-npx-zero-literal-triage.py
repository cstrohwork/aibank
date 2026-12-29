"""Read-only, exact exception-shape inventory from pinned source-review SQLite.
No admission, vote inference, quantity revision, or canonical writes."""
import argparse, collections, decimal, fractions, gzip, hashlib, json, pathlib, sqlite3
D=decimal.Decimal
F=fractions.Fraction
def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def canon(value):return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True)
def amount(v):
    if not v or v.upper() in {'N/A','NA','NONE'}:return None
    x=D(v)
    if not x.is_finite() or x<0:raise ValueError('invalid amount')
    return F(x)
def rational(v):return None if v is None else str(v)
def profile(parent,splits):
    total=amount(parent); amts=[amount(s.get('sharesVoted')) for s in splits]
    known=bool(amts) and all(a is not None for a in amts)
    split_total=sum(amts,F(0)) if known else None
    diff=split_total-total if split_total is not None and total is not None else None
    if diff is None:shape='unknown_arithmetic'
    elif diff==0:shape='exact_equal'
    elif total==0:shape='zero_parent_positive_splits'
    elif split_total==0:shape='positive_parent_zero_splits'
    elif diff>0:shape='positive_split_excess'
    else:shape='positive_parent_excess'
    labels=collections.Counter()
    for s,a in zip(splits,amts):
        label=' '.join((s.get('howVoted') or '').upper().split())
        labels[(label,'unknown' if a is None else 'zero' if a==0 else 'positive')]+=1
    return {'parent_exact':rational(total),'split_exact':rational(split_total),'split_minus_parent_exact':rational(diff),
            'arithmetic_shape':shape,'twice_parent':bool(total and split_total==2*total),
            'repeated_identical_split_fields':len({canon(s) for s in splits})!=len(splits),
            'labels':[[l,a,n] for (l,a),n in sorted(labels.items())]}
def open_ro(p):return sqlite3.connect(p.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=pathlib.Path,required=True);p.add_argument('--output',type=pathlib.Path,required=True);p.add_argument('--receipt',type=pathlib.Path,required=True);a=p.parse_args()
    if a.output.exists() or a.receipt.exists():raise FileExistsError('isolated new output only')
    if not __debug__:raise RuntimeError('checks required')
    root=a.root
    ledger=json.loads((root/'ledger.json').read_bytes())
    assert hashlib.sha256(canon(ledger).encode()).hexdigest()=='a757e05fda37863f9e53919f848c05004d0fdfd22d6426eab4957f075882bb60'
    held={r['accession']:r for r in ledger if r['source_error']};assert len(held)==419
    oldpath=root/'run24/archive_state.json.gz';newpath=root/'run26/archive_state.json.gz'
    def archive(path,pin):
        b=path.read_bytes();g=hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest();assert g==pin
        r=json.loads(gzip.decompress(b));return r,{'git':g,'sha256':hashlib.sha256(b).hexdigest(),'bytes':len(b),'broad_index_objects':len(r)}
    old,prior=archive(oldpath,'01cd24962a8a2e2d9a2c5275b5a310e8e02b1c43')
    new,current=archive(newpath,'9750f7219bbe6fa64de280a8888a71cec866ca30')
    def npx(state):return {k:v for k,v in state.items() if v['form'] in ('N-PX','N-PX/A') and v['filing_date'].startswith('2026-')}
    old_npx,new_npx=map(npx,(old,new));assert old_npx==new_npx and len(new_npx)==12280
    del old,new
    files=sorted(x for x in root.glob('**/review.sqlite') if x.parent.joinpath('review.json').exists() and 'rematerialized' not in x.parts)
    # Exact input set described by receipt (not all historic reviews are locally materialized).
    seen=set();pins=[];all_status=collections.Counter();shape_counts=collections.Counter();numeric_labels=collections.Counter();direction_labels=collections.Counter()
    with sqlite3.connect(a.output) as out:
        out.execute('PRAGMA foreign_keys=ON')
        out.executescript("""
        CREATE TABLE sources(accession TEXT PRIMARY KEY,cik TEXT NOT NULL,source_url TEXT NOT NULL,raw_sha256 TEXT NOT NULL,source_rows INTEGER NOT NULL,input_sha256 TEXT NOT NULL,admission INTEGER NOT NULL CHECK(admission=0));
        CREATE TABLE anomaly(accession TEXT NOT NULL REFERENCES sources(accession),ordinal INTEGER NOT NULL,cusip TEXT,issuer TEXT,parent_raw TEXT,split_raw_json TEXT NOT NULL,metric_status TEXT NOT NULL,row_error TEXT,arithmetic_shape TEXT NOT NULL,parent_exact TEXT,split_exact TEXT,split_minus_parent_exact TEXT,twice_parent INTEGER NOT NULL,repeated_identical_split_fields INTEGER NOT NULL,source_subtree_sha256 TEXT NOT NULL,admission INTEGER NOT NULL CHECK(admission=0),PRIMARY KEY(accession,ordinal));
        CREATE INDEX anomalies_by_shape ON anomaly(arithmetic_shape,accession,ordinal);
        CREATE INDEX anomalies_by_security ON anomaly(cusip,accession,ordinal);
        """)
        for file in files:
            rec=json.loads(file.with_name('review.json').read_bytes())
            ip=file.with_name('independent-v2.json') if file.with_name('independent-v2.json').exists() else file.with_name('independent.json')
            independent=json.loads(ip.read_bytes());digest=sha(file)
            assert digest==rec['sqlite_sha256']==independent['sqlite_sha256']
            assert file.stat().st_size==rec['sqlite_bytes']==independent['sqlite_bytes']
            assert rec['canonical_rows_added']==rec['annual_rows_added']==independent['canonical_rows_added']==independent['annual_rows_added']==0
            assert independent['integrity_and_foreign_keys']=='pass'
            src={r['accession']:r for r in rec['records']};assert len(src)==rec['selected_held_accessions'] and not (seen & src.keys())
            with open_ro(file) as db:
                db.row_factory=sqlite3.Row
                for r in db.execute('SELECT * FROM review_filings'):
                    k=r['accession'];x=src[k];h=held[k]
                    assert (r['source_url'],r['raw_sha256'],r['strict_error'],r['source_rows'],r['admission'])==(x['source_url'],x['source_sha256'],h['source_error'],x['source_rows'],0)
                    assert h['source_raw_sha256']==r['raw_sha256'] and h['source_url']==r['source_url']
                    if k in new_npx:assert new_npx[k]['sha256']==r['raw_sha256'] and new_npx[k]['source']==r['source_url']
                    seen.add(k);out.execute('INSERT INTO sources VALUES(?,?,?,?,?,?,0)',(k,r['cik'],r['source_url'],r['raw_sha256'],r['source_rows'],digest))
                for g,m,n in db.execute('SELECT row_gate,metric_diagnostic,count(*) FROM review_rows GROUP BY 1,2'):all_status[g,m]+=n
                for r in db.execute("SELECT * FROM review_rows WHERE metric_diagnostic IN ('numeric_mismatch','unresolved_direction') ORDER BY accession,source_ordinal"):
                    k,o=r['accession'],r['source_ordinal'];splits=[json.loads(s[0]) for s in db.execute('SELECT raw_fields FROM review_splits WHERE accession=? AND source_ordinal=? ORDER BY split_ordinal',(k,o))]
                    parent=r['shares_voted_as_filed'];assert json.loads(r['raw_fields']).get('sharesVoted')==parent
                    v=profile(parent,splits);metric=r['metric_diagnostic']
                    if metric=='numeric_mismatch':assert v['arithmetic_shape'] not in ('exact_equal','unknown_arithmetic') and r['row_error'];shape_counts[v['arithmetic_shape']]+=1;numeric_labels.update({(l,c):n for l,c,n in v['labels']})
                    else:assert v['arithmetic_shape']=='exact_equal';direction_labels.update({(l,c):n for l,c,n in v['labels']})
                    out.execute('INSERT INTO anomaly VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,0)',(k,o,r['cusip'],r['issuer_name'],parent,canon(splits),metric,r['row_error'],v['arithmetic_shape'],v['parent_exact'],v['split_exact'],v['split_minus_parent_exact'],v['twice_parent'],v['repeated_identical_split_fields'],r['source_subtree_sha256']))
            pins.append({'path':str(file.relative_to(root)),'sqlite_sha256':digest,'sqlite_bytes':file.stat().st_size,'review_receipt_sha256':sha(file.with_name('review.json')),'independent_receipt_sha256':sha(ip),'accessions':len(src)})
        assert len(seen)==sum(x['accessions'] for x in pins)
    def status(c):return [[*k,v] for k,v in sorted(c.items(),key=lambda item:(-item[1],item[0]))]
    with open_ro(a.output) as out:
        assert out.execute('PRAGMA integrity_check').fetchall()==[('ok',)] and not out.execute('PRAGMA foreign_key_check').fetchall()
        rows=out.execute('SELECT count(*) FROM anomaly').fetchone()[0]
        assert rows==sum(shape_counts.values())+sum(n for (g,m),n in all_status.items() if m=='unresolved_direction')
        details=dict(out.execute("SELECT arithmetic_shape,count(*) FROM anomaly GROUP BY 1"))
        quantities=list(out.execute("SELECT metric_status,twice_parent,repeated_identical_split_fields,count(*) FROM anomaly GROUP BY 1,2,3"))
        assert out.execute('SELECT count(*) FROM anomaly WHERE admission!=0').fetchone()==(0,)
        assert out.execute('SELECT count(*) FROM sources WHERE admission!=0').fetchone()==(0,)
        result={'scope':'diagnostic only; local pinned held subset, not newly reviewed or accepted; no voting/eligible/nonvoted inference','prior_archive':prior,'current_archive':current,'all_prior_shared_npx_objects_identical':len(new_npx),'new_npx':0,'known_union':len(set(new_npx)|{r['accession'] for r in ledger}), 'prior_reviewed_global':403,'local_review_sqlite_count':len(pins),'local_distinct_held_accessions':len(seen),'local_source_rows':sum(all_status.values()),'local_status_counts':status(all_status),'diagnostic_rows':rows,'exact_shapes':details,'numeric_mismatch_direction_labels':status(numeric_labels),'unresolved_direction_labels':status(direction_labels),'twice_parent_and_duplicate_looking_splits':quantities,'no_canonical_admission':True,'no_annual_admission':True,'no_production':True,'inputs':pins,'output_sqlite_sha256':sha(a.output),'output_sqlite_bytes':a.output.stat().st_size}
    a.receipt.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ('inputs','numeric_mismatch_direction_labels','unresolved_direction_labels')},indent=2))
if __name__=='__main__':main()
