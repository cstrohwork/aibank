"""Independent derived coverage readback. No producer imports or writes to input DBs."""
import collections,gzip,hashlib,json,pathlib,sqlite3
P=pathlib.Path; root=P('npx-run'); run=root/'run30'; sha=lambda b:hashlib.sha256(b).hexdigest(); canon=lambda x:json.dumps(x,sort_keys=True,separators=(',',':'))
assert __debug__
# Decode the actual frozen serving ledger, including every compressed page and directory hash.
b=(root/'root.json').read_bytes(); assert sha(b)=='9c144dc9f56ca90c8d3e90124cea0d4ead66acf6a41899f73f877f4d85b993ed'; manifest=json.loads(b)
idx=(root/'directory.bin').read_bytes(); pack=(root/'pack.bin').read_bytes();assert sha(idx)==manifest['index_sha256'] and sha(pack)==manifest['pack_sha256']
ledger={}; dr=[];pr=[]
def frame(buf,desc,ranges):
    pos,n=desc['offset'],desc['length'];raw=buf[pos:pos+n];assert len(raw)==n and sha(raw)==desc['sha256'];z=gzip.decompress(raw);assert sha(z)==desc['raw_sha256'];ranges.append((pos,pos+n));return json.loads(z)
for d in manifest['buckets'].values():
    gs=frame(idx,d,dr);assert len(gs)==d['groups']
    for g in gs:
        n=0
        for p in g['pages']:
            rs=frame(pack,p,pr);assert len(rs)==p['rows'];n+=len(rs)
            for r in rs:
                assert r['accession'] not in ledger and (r['report_period'],r['reporting_investor_id'])==(g['period'],g['id']);ledger[r['accession']]=r
        assert n==g['count']
for ranges,end in [(dr,len(idx)),(pr,len(pack))]:
    e=0
    for a,b in sorted(ranges):assert a==e and b>a;e=b
    assert e==end
assert len(dr)==256 and len(pr)==11250 and len(ledger)==12306
assert sha(canon(sorted(ledger.values(),key=lambda x:x['accession'])).encode())=='a757e05fda37863f9e53919f848c05004d0fdfd22d6426eab4957f075882bb60'
archive_bytes=(root/'run29/archive_state.json.gz').read_bytes();assert sha(archive_bytes)=='86f8e6b64331eeeb01750b7cb9211797fb611ab23af56bd1dc2b4e952a503f61';archive={a:x for a,x in json.loads(gzip.decompress(archive_bytes)).items() if x['filing_date'].startswith('2026') and x['form'] in ['N-PX','N-PX/A']}
assert len(archive)==12280
holds={a for a,r in ledger.items() if r['source_error']};assert len(holds)==419
p=json.loads((run/'pins/prior.json').read_bytes());f=json.loads((run/'pins/final.json').read_bytes());expected={x['review_sha256']:x for x in p['cohorts']+f['cohorts']};assert len(expected)==66
receipt=json.loads((run/'coverage.json').read_bytes());inp={};counts=collections.Counter();cohorts=set()
for c in receipt['cohorts']:
    if c['scope'] in ('prior_independent_pine_witness','late_local_sql_reopened'):continue
    data=(root/c['receipt_path']).read_bytes();d=sha(data);assert d==c['sha256'] and d in expected and d not in cohorts;cohorts.add(d);x=json.loads(data)
    for v in x['records']:
        a=v['accession'];assert a in holds and a not in inp
        inp[a]=(v['cik'],v['source_report_period'],v['source_report_type'],v.get('amendment_type'),v['source_rows'],v['counts']['splits'],v['counts']['strict_row_rejected'],v['strict_first_error'],d,x['sqlite_sha256'],c['scope'],v['source_sha256'],v['source_url'],v['filing_date'],v['form'])
x=json.loads((run/'pins/pine.json').read_bytes())['prior_source'];a=x['accession'];d=x['old_review_sha256'];assert d in expected and d not in cohorts and a not in inp;cohorts.add(d);inp[a]=(x['cik'],x['source_report_period'],x['source_report_type'],x['amendment_type'],189,189,1,ledger[a]['source_error'],d,x['old_sql_sha256'],'prior_independent_pine_witness',x['source_sha256'],x['source_url'],x['filing_date'],x['form'])
assert set(inp)==holds and cohorts==set(expected)
late=json.loads((run/'pins/late.json').read_bytes());late={r['accession']:r for r in late['reports']};assert set(late)==archive.keys()-ledger.keys()
query='select * from filing_coverage order by accession';path=run/'coverage.sqlite';assert sha(path.read_bytes())==receipt['sqlite_sha256'];db=sqlite3.connect(path.resolve().as_uri()+'?mode=ro&immutable=1',uri=True);db.row_factory=sqlite3.Row
assert db.execute('pragma integrity_check').fetchall()[0][0]=='ok' and not db.execute('pragma foreign_key_check').fetchall()
rows={r['accession']:dict(r) for r in db.execute(query)};assert set(rows)==ledger.keys()|archive.keys() and len(rows)==12310
for a,r in rows.items():
    if a in ledger:
        l=ledger[a];assert (r['cik'],r['name'],r['filing_date'],r['form'],r['source_url'],r['raw_sha256'],r['disposition'],r['candidate_period'],r['as_filed'],r['annual_gated'],r['strict_error'],r['loaded'])==(l['reporting_investor_id'][4:],l['filer_name'],l['filing_date'],l['form'],l['source_url'],l['source_raw_sha256'],l['disposition'],l['report_period'],l['as_filed_proposals'],l['annual_proposals'],l['source_error'],int(l['parse_state'] is not None))
    if a in archive:
        v=archive[a];assert (r['cik'],r['filing_date'],r['form'],r['source_url'],r['raw_sha256'],r['source_population'])==(v['cik'],v['filing_date'],v['form'],v['source'],v['sha256'],'shared_archive')
    else: assert r['source_population']=='isolated_archive'
    if a in inp:
        actual=tuple(r[k] for k in ('cik','effective_period','report_type','amendment_type','review_rows','review_splits','strict_rejected','strict_error','review_evidence','review_sql_sha256','review_materialization','raw_sha256','source_url','filing_date','form'));assert actual==inp[a]
        assert r['as_filed'] is None and r['annual_gated'] is None and not r['loaded']
    elif a in late:
        v=late[a];assert (r['effective_period'],r['report_type'],r['review_rows'],r['review_splits'])==(v['period'],v['report_type'],v['proposals'],v['splits']) and r['as_filed'] is None and r['annual_gated'] is None and r['disposition']=='late_review_only' and not r['loaded']
    else:assert r['effective_period']==r['candidate_period'] and r['review_rows'] is None and r['review_evidence'] is None
    assert r['new_admission']==0
# Independently derive gate routes using frozen held cycle map; no gate change.
held_by_cik=collections.defaultdict(set); forms=collections.defaultdict(set);late_ciks=set()
for a,r in rows.items():
    forms[r['cik']].add(r['form'])
    if a in holds:held_by_cik[r['cik']].add(r['effective_period'])
    if a in late:late_ciks.add(r['cik'])
for a,r in rows.items():
    expected_route=None
    if r['disposition']=='filer_unresolved':
        periods=held_by_cik[r['cik']]
        if not periods or None in periods or r['effective_period'] is None:expected_route='unknown_or_incomplete_hold_scope'
        elif r['effective_period'] in periods:expected_route='same_period_source_hold'
        elif 'N-PX/A' in forms[r['cik']]:expected_route='other_period_hold_with_amendment'
        elif r['cik'] in late_ciks:expected_route='other_period_hold_with_late_review'
        else:expected_route='other_period_source_hold_review_only'
    assert r['review_route']==expected_route
    assert r['cycle']==('unknown' if r['effective_period'] is None else '2026_annual_cycle' if r['effective_period']=='2026-06-30' else 'prior_annual_cycle' if r['effective_period'] in ('2024-06-30','2025-06-30','2023-06-30','2022-06-30') else 'other_report_period' if not (r['effective_period'].endswith('-06-30') and r['effective_period']<'2026-06-30') else 'prior_annual_cycle')
    counts[r['cycle'],r['disposition']]+=1
assert len(rows)==sum(counts.values()) and sum(rows[a]['review_rows'] for a in holds)==4452732 and sum(rows[a]['review_splits'] for a in holds)==4713877 and sum(rows[a]['strict_rejected'] for a in holds)==100713
assert sum(r['as_filed'] or 0 for r in rows.values())==20762267 and sum(r['annual_gated'] or 0 for r in rows.values())==8056120
plans={}
for name,sql,params,index in [('filer','select accession from filing_coverage where cik=? and effective_period=?',('0001975417','2026-06-30'),'coverage_investor_period'),('cycle_gate','select accession from filing_coverage where cycle=? and disposition=?',('2026_annual_cycle','ingestion_held'),'coverage_cycle_gate'),('route','select accession from filing_coverage where review_route=?',('other_period_source_hold_review_only',),'coverage_recovery')]:
    plans[name]=[tuple(r) for r in db.execute('explain query plan '+sql,params)];assert any(index in r[-1] for r in plans[name])
# Test fail-closed schema without touching the checkpoint.
mem=sqlite3.connect(':memory:');db.backup(mem);mem.execute('pragma foreign_keys=on')
for q in ['update filing_coverage set new_admission=1 where accession=?','update filing_coverage set annual_gated=0 where accession=?','update filing_coverage set loaded=1 where accession=?','update filing_coverage set review_evidence=null where accession=?']:
    try:mem.execute(q,('0001085146-26-000365',));raise RuntimeError('unexpected fail-open constraint')
    except sqlite3.IntegrityError:mem.rollback()
result={'source_ledger_frames':len(pr),'directory_frames':len(dr),'old_candidate_entries_compared':len(ledger),'known_coverage_rows':len(rows),'held_receipt_source_rows_compared':len(inp),'late_source_rows_compared':len(late),'exact_cohort_receipt_pins':len(cohorts),'independent_scope_routes_compared':len(rows),'cycle_gate_groups':len(counts),'plans':plans,'negative_constraint_tests':4,'output_sha256':sha(path.read_bytes()),'output_bytes':path.stat().st_size,'integrity_fk':'pass','new_admissions':0}
(run/'independent.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
