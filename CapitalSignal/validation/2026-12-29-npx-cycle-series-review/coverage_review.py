"""Reconcile exact retained N-PX filing ledger and pinned hold-review receipts into
an isolated coverage/QA index. NOT a serving generation or annual gate change.
Counts of held source ordinals are never proposals admitted to the database.
"""
import argparse, collections, gzip, hashlib, json, pathlib, sqlite3
P=pathlib.Path
G='a757e05fda37863f9e53919f848c05004d0fdfd22d6426eab4957f075882bb60'
ARCHIVE_GIT='041483502f27589d177fced2dcc0d177727a933e'
ARCHIVE_SHA='86f8e6b64331eeeb01750b7cb9211797fb611ab23af56bd1dc2b4e952a503f61'
PINS={'prior.json':'a87adc37e2c9d7be3a564cb9482d563f6b90457a','final.json':'771a6fc034876c7cf3d4fc5470cbd11da83b71dd','pine.json':'06450114039e7e50557177866be9bceb7aed5112','late.json':'acaa836e19df5e0e9b898bc96b27f904b02437e1'}
def require(ok, reason):
    if not ok:raise ValueError(reason)
def sha(b):return hashlib.sha256(b).hexdigest()
def file_sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def git(b):return hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()
def canon(x):return json.dumps(x,sort_keys=True,separators=(',',':'))
def ro(p):return sqlite3.connect(p.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
def pinned_json(p, expected):
    b=p.read_bytes();require(git(b)==expected,'git pin: '+str(p));return json.loads(b)
def scope(period):
    if period is None:return 'unknown'
    if period=='2026-06-30':return '2026_annual_cycle'
    if period.endswith('-06-30') and period<'2026-06-30':return 'prior_annual_cycle'
    return 'other_report_period'
def route(record, siblings):
    if record['disposition']!='filer_unresolved':return None
    holds=[x for x in siblings if x['disposition']=='ingestion_held']
    period=record['effective_period']
    if not period or not holds or any(not x['effective_period'] for x in holds):return 'unknown_or_incomplete_hold_scope'
    if any(x['effective_period']==period for x in holds):return 'same_period_source_hold'
    if any(x['form']=='N-PX/A' for x in siblings):return 'other_period_hold_with_amendment'
    if any(x['disposition']=='late_review_only' for x in siblings):return 'other_period_hold_with_late_review'
    return 'other_period_source_hold_review_only'
def identity(r, l):
    require((r['accession'],r['cik'],r['form'],r['filing_date'],r['source_url'],r['source_sha256'])==(l['accession'],l['reporting_investor_id'][4:],l['form'],l['filing_date'],l['source_url'],l['source_raw_sha256']),'held source tuple')
def coverage(root, run, out):
    require(not out.exists(),'output already exists')
    pins={k:pinned_json(run/'pins'/k,v) for k,v in PINS.items()}; prev=pins['prior.json']; final=pins['final.json']
    require(final['prior_cumulative_sha256']==file_sha(run/'pins/prior.json'),'prior receipt mismatch')
    cohort_list=prev['cohorts']+final['cohorts'];expected={v['review_sha256']:v for v in cohort_list}
    require(len(expected)==len(cohort_list)==66,'cohort duplicates')
    ledger=json.loads((root/'ledger.json').read_bytes());require(sha(canon(ledger).encode())==G,'ledger pin')
    records={v['accession']:v for v in ledger};require(len(records)==len(ledger)==12306,'ledger uniqueness')
    held={a:r for a,r in records.items() if r['source_error']};require(len(held)==419,'held count')
    ab=(root/'run29/archive_state.json.gz').read_bytes();require(git(ab)==ARCHIVE_GIT and sha(ab)==ARCHIVE_SHA,'archive pin')
    broad=json.loads(gzip.decompress(ab)); require(len(broad)==197381,'archive broad index count')
    shared={a:v for a,v in broad.items() if v['form'] in ('N-PX','N-PX/A') and v['filing_date'].startswith('2026-')};del broad
    require(len(shared)==12280 and len(records.keys()-shared.keys())==30,'known archive scope')
    for a in records.keys()&shared.keys():
        l=records[a];v=shared[a];require((l['reporting_investor_id'],l['form'],l['filing_date'],l['source_url'],l['source_raw_sha256'])==('cik:'+v['cik'],v['form'],v['filing_date'],v['source'],v['sha256']),'retained shared source tuple')
    require(len(shared.keys()-records.keys())==4,'late source roster')
    receipt_files=sorted(set(root.glob('CapitalSignal/validation/*review.json'))|set(root.glob('**/review.json')))
    reviewed={};cohorts={};full_sql=[];totals=collections.Counter();file_diag={}
    for p in receipt_files:
        if 'rematerialized' in p.parts:continue
        b=p.read_bytes();j=json.loads(b); rs=j.get('records');
        if not isinstance(rs,list):continue
        d=sha(b);require(d in expected and d not in cohorts,'unexpected/duplicate review receipt')
        pin=expected[d];require(j['canonical_rows_added']==j['annual_rows_added']==0,'receipt admission')
        require(len(rs)==j['selected_held_accessions']==pin.get('accessions',1),'source cohort size')
        require(sum(i['source_rows'] for i in rs)==pin['rows'] and sum(i['counts']['splits'] for i in rs)==pin['splits'],'cohort counts')
        require(j['table_counts']['review_rows']==pin['rows'] and j['table_counts']['review_splits']==pin['splits'],'receipt counts')
        if 'sqlite_sha256' in pin:require(j['sqlite_sha256']==pin['sqlite_sha256'],'cohort SQL pin')
        for v in rs:
            a=v['accession'];require(a in held and a not in reviewed and v['admitted']==0,'unexpected/duplicate held accession')
            identity(v,held[a]);require(v['strict_first_error']==held[a]['source_error'],'strict error changed')
            w=v.get('source_identity_witness')
            if w is not None:require(w['sec_header_cik']==v['cik'] and w['archive_cik']==v['cik'],'source identity')
            require(v['source_report_period'] and v['source_report_type'],'source cycle/type missing')
            if a in shared:require(v['source_bytes']==shared[a]['raw_bytes'] and v['asset_sha256']==shared[a]['release_asset_sha256'],'source raw pin')
            reviewed[a]=(v,d,j['sqlite_sha256'],'prior_receipt_only')
        sql=p.with_name('review.sqlite'); ip=p.with_name('independent-v2.json') if p.with_name('independent-v2.json').exists() else p.with_name('independent.json')
        if sql.exists() and ip.exists():
            i=json.loads(ip.read_bytes());require(file_sha(sql)==j['sqlite_sha256']==i['sqlite_sha256'],'local SQL bytes')
            require(sql.stat().st_size==j['sqlite_bytes']==i['sqlite_bytes'],'local SQL size')
            require(i['canonical_rows_added']==i['annual_rows_added']==0 and i['integrity_and_foreign_keys']=='pass','local independent status')
            with ro(sql) as db:
                # Reopen real tables. Full integrity/foreign-key replay was already independently done; do not redo expensive raw/XML replay.
                counts=dict(db.execute('select accession,count(*) from review_rows group by accession'))
                splits=dict(db.execute('select accession,count(*) from review_splits group by accession'))
                fr={x[0]:x[1:] for x in db.execute('select accession,cik,raw_sha256,source_report_period,source_report_type,strict_error,source_rows,admission from review_filings')}
                di=collections.defaultdict(collections.Counter)
                for a,m,g,n in db.execute('select accession,metric_diagnostic,row_gate,count(*) from review_rows group by 1,2,3'):di[a][(m,g)]+=n
                require(set(fr)==set(counts)=={v['accession'] for v in rs},'SQL accession coverage')
                for v in rs:
                    a=v['accession'];require(fr[a]==(v['cik'],v['source_sha256'],v['source_report_period'],v['source_report_type'],v['strict_first_error'],v['source_rows'],0),'SQL filing mismatch')
                    require(counts[a]==v['source_rows'] and splits.get(a,0)==v['counts']['splits'],'SQL row/split count')
                    file_diag[a]=[[m,g,n] for (m,g),n in sorted(di[a].items(),key=str)];reviewed[a]=(v,d,j['sqlite_sha256'],'local_sql_reopened')
                require(db.execute('select count(*) from review_rows where admission!=0').fetchone()==(0,),'SQL row admission')
            full_sql.append({'source_path':str(sql.relative_to(root)),'sha256':j['sqlite_sha256'],'bytes':j['sqlite_bytes'],'accessions':len(rs),'rows':pin['rows'],'splits':pin['splits']})
        cohorts[d]={'receipt_path':str(p.relative_to(root)),'sha256':d,'sqlite_sha256':j['sqlite_sha256'],'accessions':len(rs),'scope': 'local_sql_reopened' if sql.exists() and ip.exists() else 'prior_receipt_only'}
    pine=pins['pine.json'];v=pine['prior_source'];a=v['accession'];d=v['old_review_sha256'];pin=expected[d];require(a in held and a not in reviewed and pin['isolated_gap_only'] and pin['rows']==v['source_rows']==189 and pin['splits']==189 and pin['conflicts']==len(v['literal_conflicts'])==1,'Pine independent earlier witness')
    identity(v,held[a]);require(pine['historical_source_still_held'] and pine['canonical_rows_added']==pine['annual_rows_added']==0,'Pine release hold')
    v={**v,'strict_first_error':held[a]['source_error'],'counts':{'splits':189,'strict_row_rejected':1,'strict_row_pass':188}}
    reviewed[a]=(v,d,v['old_sql_sha256'],'prior_independent_pine_witness');cohorts[d]={'receipt_path':'pins/pine.json (independent exact prior witness)','sha256':d,'sqlite_sha256':v['old_sql_sha256'],'accessions':1,'scope':'prior_independent_pine_witness'}
    require(set(reviewed)==set(held) and set(cohorts)==set(expected),'held coverage incomplete')
    require(sum(v['source_rows'] for v, *_ in reviewed.values())==4452732 and sum(v['counts']['splits'] for v,*_ in reviewed.values())==4713877,'held total counts')
    require(sum(v['counts']['strict_row_rejected'] for v,*_ in reviewed.values())==100621+92,'held strict rejections')
    late=pins['late.json'];require(late['new_annual_proposals']==late['new_canonical_admissions']==0,'late admission')
    late_sql=root/'run25/evidence/review.sqlite';require(file_sha(late_sql)==late['sql_sha256'] and late_sql.stat().st_size==late['sql_bytes'],'late SQL pin')
    with ro(late_sql) as db:
        require(db.execute('pragma integrity_check').fetchall()==[('ok',)] and not db.execute('pragma foreign_key_check').fetchall(),'late SQL checks')
        require(db.execute('select count(*) from proposals').fetchone()==(1398,),'late proposal count')
    late_map={v['accession']:v for v in late['reports']};require(set(late_map)==shared.keys()-records.keys(),'late exact membership')
    rows=[]
    for a,l in records.items():
        row={'accession':a,'cik':l['reporting_investor_id'][4:],'name':l['filer_name'],'filing_date':l['filing_date'],'form':l['form'],'source_url':l['source_url'],'raw_sha256':l['source_raw_sha256'],'source_population':'shared_archive' if a in shared else 'isolated_archive', 'disposition':l['disposition'],'loaded':int(l['parse_state'] is not None),'candidate_period':l['report_period'],'effective_period':l['report_period'],'report_type':l['report_type'],'amendment_type':l['amendment_type'],'as_filed':l['as_filed_proposals'],'annual_gated':l['annual_proposals'],'review_rows':None,'review_splits':None,'strict_rejected':None,'strict_error':l['source_error'],'review_evidence':None,'review_sql_sha256':None,'review_materialization':None,'identity_evidence':None,'diagnostics_json':None,'new_admission':0}
        if a in reviewed:
            v,d,s,q=reviewed[a];require(not row['loaded'] and row['as_filed'] is None and row['annual_gated'] is None,'held canonical overlap')
            row.update(effective_period=v['source_report_period'],report_type=v['source_report_type'],amendment_type=v.get('amendment_type'),review_rows=v['source_rows'],review_splits=v['counts']['splits'],strict_rejected=v['counts']['strict_row_rejected'],review_evidence=d,review_sql_sha256=s,review_materialization=q,identity_evidence='explicit_header_cover_archive_witness' if v.get('source_identity_witness') else 'source_tuple_only_in_prior_receipt',diagnostics_json=canon(file_diag[a]) if a in file_diag else None)
        rows.append(row)
    for a,v in late_map.items():
        x=shared[a];require((v['sha256'],v['source_url'],v['filing_date'],v['form'],v['raw_bytes'])==(x['sha256'],x['source'],x['filing_date'],x['form'],x['raw_bytes']),'late source tuple')
        rows.append({'accession':a,'cik':x['cik'],'name':'Advisors\' Inner Circle Fund III','filing_date':v['filing_date'],'form':v['form'],'source_url':v['source_url'],'raw_sha256':v['sha256'],'source_population':'shared_archive','disposition':'late_review_only','loaded':0,'candidate_period':None,'effective_period':v['period'],'report_type':v['report_type'],'amendment_type':None,'as_filed':None,'annual_gated':None,'review_rows':v['proposals'],'review_splits':v['splits'],'strict_rejected':None,'strict_error':None,'review_evidence':file_sha(run/'pins/late.json'),'review_sql_sha256':late['sql_sha256'],'review_materialization':'late_local_sql_reopened','identity_evidence':'prior_independent_late_xml_receipt','diagnostics_json':canon(v['metrics']),'new_admission':0})
    cohorts[file_sha(run/'pins/late.json')]={'receipt_path':'pins/late.json','sha256':file_sha(run/'pins/late.json'),'sqlite_sha256':late['sql_sha256'],'accessions':4,'scope':'late_local_sql_reopened'}
    by_cik=collections.defaultdict(list)
    for r in rows:by_cik[r['cik']].append(r)
    for r in rows:r.update(cycle=scope(r['effective_period']),review_route=route(r,by_cik[r['cik']]))
    require(len(rows)==12310 and sum(r['loaded'] for r in rows)==11887 and sum(r['as_filed'] or 0 for r in rows)==20762267 and sum(r['annual_gated'] or 0 for r in rows)==8056120,'frozen candidate changed')
    require(len(rows)==len({r['accession'] for r in rows}),'duplicates')
    with sqlite3.connect(out) as db:
        db.executescript('''PRAGMA foreign_keys=ON;
        CREATE TABLE evidence (receipt_sha256 TEXT PRIMARY KEY,receipt_path TEXT NOT NULL,sqlite_sha256 TEXT NOT NULL,accessions INTEGER NOT NULL,materialization TEXT NOT NULL);
        CREATE TABLE filing_coverage(accession TEXT PRIMARY KEY,cik TEXT NOT NULL,name TEXT NOT NULL,filing_date TEXT NOT NULL,form TEXT NOT NULL,source_url TEXT NOT NULL,raw_sha256 TEXT NOT NULL,source_population TEXT NOT NULL,disposition TEXT NOT NULL,loaded INT NOT NULL CHECK(loaded IN (0,1)),candidate_period TEXT,effective_period TEXT,report_type TEXT,amendment_type TEXT,as_filed INT,annual_gated INT,review_rows INT,review_splits INT,strict_rejected INT,strict_error TEXT,review_evidence TEXT REFERENCES evidence(receipt_sha256),review_sql_sha256 TEXT,review_materialization TEXT,identity_evidence TEXT,diagnostics_json TEXT,new_admission INT NOT NULL CHECK(new_admission=0),cycle TEXT NOT NULL,review_route TEXT,CHECK(loaded=1 OR (as_filed IS NULL AND annual_gated IS NULL)),CHECK(disposition NOT IN ('ingestion_held','late_review_only') OR (loaded=0 AND review_evidence IS NOT NULL)));
        CREATE INDEX coverage_investor_period ON filing_coverage(cik,effective_period,accession);
        CREATE INDEX coverage_cycle_gate ON filing_coverage(cycle,disposition,accession);
        CREATE INDEX coverage_recovery ON filing_coverage(review_route,cik,accession);
        CREATE VIEW coverage_by_cycle_gate AS SELECT cycle,disposition,count(*) AS accessions,sum(loaded) AS loaded_accessions,sum(as_filed) AS existing_as_filed_proposals,sum(annual_gated) AS existing_annual_gated_proposals,sum(review_rows) AS review_source_ordinals_not_admitted,sum(review_splits) AS review_source_splits_not_admitted,sum(strict_rejected) AS known_strict_rejections FROM filing_coverage GROUP BY cycle,disposition;
        CREATE VIEW unresolved_recovery_queue AS SELECT accession,cik,name,source_url,effective_period,as_filed AS existing_as_filed_proposals,review_route FROM filing_coverage WHERE review_route IS NOT NULL;
        ''')
        db.executemany('insert into evidence values(?,?,?,?,?)',[(d,v['receipt_path'],v['sqlite_sha256'],v['accessions'],v['scope']) for d,v in cohorts.items()])
        fields=list(rows[0]); db.executemany('insert into filing_coverage('+','.join(fields)+') values('+','.join('?' for _ in fields)+')',[[r[f] for f in fields] for r in rows])
    with ro(out) as db:
        require(db.execute('pragma integrity_check').fetchall()==[('ok',)] and not db.execute('pragma foreign_key_check').fetchall(),'output integrity')
        db.row_factory=sqlite3.Row
        summary={'scope':'Exact prior source-review receipts + existing candidate ledger; review-only metadata index. No admission, no production, no current final cutoff. SQL reopen subset explicitly distinguished.','known_calendar':len(rows),'shared_archive':len(shared),'isolated_only':30,'candidate_accessions':len(records),'held_accessions':len(reviewed),'held_filers':len({v[0]['cik'] for v in reviewed.values()}),'held_source_rows':4452732,'held_source_splits':4713877,'held_numeric_conflicts_prior_receipts':100621,'held_field_rejections_prior_receipts':92,'local_sql_pins':full_sql,'materialization_breakdown':[dict(r) for r in db.execute('select review_materialization,count(*) accessions,sum(review_rows) source_ordinals from filing_coverage where review_evidence is not null group by 1')],'held_identity_evidence_breakdown':[dict(r) for r in db.execute("select identity_evidence,count(*) accessions from filing_coverage where disposition='ingestion_held' group by 1")],'cycle_gate_breakdown':[dict(r) for r in db.execute('select * from coverage_by_cycle_gate order by cycle,disposition')],'recovery_route_breakdown':[dict(r) for r in db.execute('select review_route,cycle,count(*) accessions,sum(as_filed) existing_proposals from filing_coverage where review_route is not null group by 1,2 order by 1,2')],'other_cycle_queue':[dict(r) for r in db.execute("select * from unresolved_recovery_queue where review_route like 'other_period%' order by cik,accession")],'held_cycle_breakdown':[dict(r) for r in db.execute("select effective_period,form,report_type,count(*) accessions,sum(review_rows) source_ordinals from filing_coverage where disposition='ingestion_held' group by 1,2,3 order by 1,2,3")],'cohorts':list(cohorts.values()),'sqlite_sha256':file_sha(out),'sqlite_bytes':out.stat().st_size,'new_admissions':0,'calendar_cutoff_final':False,'integrity_fk':'pass'}
        return summary
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--root',type=P,required=True);a.add_argument('--run',type=P,required=True);a.add_argument('--output',type=P,required=True);a.add_argument('--receipt',type=P,required=True);x=a.parse_args();require(not x.receipt.exists(),'receipt already exists');s=coverage(x.root,x.run,x.output);x.receipt.write_text(json.dumps(s,indent=2)+'\n');print(json.dumps({k:v for k,v in s.items() if k not in ('cohorts','local_sql_pins')},indent=2))
