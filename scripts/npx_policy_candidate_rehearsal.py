#!/usr/bin/env python3
"""Local-only, noncanonical N-PX policy overlay rehearsal.

Consumes the independently reviewed exact binding and freshly revalidates its
inputs. Replays every selected and historical original against restored raw
SQLite, then copies just these nine rosters into an isolated review database.
The existing annual views remain untouched. No canonical admissions, network
acquisition, release, deployment, or changes to source DBs.
"""
import argparse, collections, csv, gzip, json, pathlib, shutil, sqlite3, tarfile, tempfile, time
from contextlib import closing, ExitStack
import npx_voting as v
import npx_review_queue_binding as binding
from npx_cross_cycle_review import BASE, CURRENT, read_original, calendar, amendment_header
from npx_series_scope_review import source_proof
from npx_all_series_cross_cycle import review_one
from npx_series_sqlite_parity import TABLE_KEYS, MAX_DB, MAX_GZIP, fsha, canon, sha_rows, uri, compare_rows, direct_xml_parity
from npx_cross_cycle_sqlite import direct_xml

BOUND='1820de4d2880bc3f59fbc4d46957085df467f5eb5a962a4edbfe135f50f45095'
# No generic annual-view substitution; only a new candidate-specific view, with
# a positive ballot predicate and actual cover type, hashes and period.
POLICY_SQL="""
CREATE TABLE review_policy_entries(
 accession TEXT PRIMARY KEY REFERENCES filings(accession),
 cik TEXT NOT NULL, report_period TEXT NOT NULL, report_type TEXT NOT NULL,
 form TEXT NOT NULL, raw_sha256 TEXT NOT NULL, disposition TEXT NOT NULL,
 roster_sha256 TEXT NOT NULL, exact_entry TEXT NOT NULL,
 CHECK(disposition IN ('review_only','historical_hold'))
);
CREATE VIEW review_candidate_votes AS
SELECT v.*,e.roster_sha256,1 AS candidate_only
FROM as_filed_votes v JOIN review_policy_entries e USING(accession)
JOIN filings f USING(accession)
WHERE e.disposition='review_only' AND e.form='N-PX' AND v.form=e.form
AND e.report_period='2026-06-30' AND v.report_period=e.report_period
AND e.report_type='FUND VOTING REPORT' AND v.report_type=e.report_type
AND f.parse_state='parsed' AND f.amendment_type IS NULL
AND f.raw_sha256=e.raw_sha256 AND v.reporting_investor_id=e.cik;
CREATE VIEW review_candidate_participation AS
SELECT p.*,1 AS candidate_only FROM as_filed_vote_participation p
JOIN review_candidate_votes c USING(accession,ordinal);
CREATE VIEW review_candidate_opposition AS
SELECT o.*,1 AS candidate_only FROM as_filed_proposal_opposition o
JOIN review_candidate_votes c USING(accession,ordinal);
"""
def same_policy(old,fresh):
    """Only archive snapshot receipt metadata may vary; evidence and all queue fields exact."""
    assert fresh['latest_archive']['calendar_rows_exact'] and fresh['latest_archive']['catalogue_pins_exact']
    assert not fresh['latest_archive']['added'] and not fresh['latest_archive']['changed'] and not fresh['latest_archive']['removed']
    omit={'latest_archive','latest_archive_receipt_sha256'}
    binding.require_exact({k:v for k,v in old.items() if k not in omit},{k:v for k,v in fresh.items() if k not in omit})

def entry_row(g,e):
    return (e['accession'],e['cik'],e['report_period'],e['report_type'],e['form'],e['raw_sha256'],e['disposition'],g['roster_sha256'],canon(e))

def entries(bound):
    return {e['accession']:(g,e) for g in bound['groups'] for e in g['entries']}

def expected_ballot_keys(bound):
    return {(e['accession'],n) for _,e in entries(bound).values() if e['disposition']=='review_only' and e['report_type']=='FUND VOTING REPORT' for n in range(1,e['as_filed_proposals']+1)}

def validate_candidate(db,bound):
    """Fail closed on any added/removed/changed row, policy entry or roster."""
    es=entries(bound)
    assert db.execute('PRAGMA quick_check').fetchone()==('ok',) and db.execute('PRAGMA foreign_key_check').fetchone() is None
    assert db.execute('SELECT * FROM review_policy_entries ORDER BY accession').fetchall()==sorted(entry_row(g,e) for g,e in es.values())
    assert set(db.execute('SELECT accession FROM archive_inventory'))=={(a,) for a in es}
    counts=collections.Counter()
    for a,(g,e) in sorted(es.items()):
        assert e['canonical_admission'] is False and e['eligible_share_denominator'] is None and e['class_level_vote_allocation'] is None
        for table,order in TABLE_KEYS.items():
            cols=','.join(order) if table=='filings' else '*'
            rows=db.execute(f'SELECT {cols} FROM {table} WHERE accession=? ORDER BY '+','.join(order),(a,)).fetchall()
            assert sha_rows(rows)==e['raw_table_digests'][table],(a,table)
            counts[table]+=len(rows)
    for table,n in counts.items():assert db.execute('SELECT count(*) FROM '+table).fetchone()==(n,)
    for g in bound['groups']:
        roster=physical_roster(db,g['cik'])
        assert roster==g['complete_roster']
    keys=expected_ballot_keys(bound)
    actual=db.execute('SELECT accession,ordinal FROM review_candidate_votes ORDER BY accession,ordinal').fetchall()
    assert len(actual)==len(set(actual)) and set(actual)==keys and len(actual)==bound['current_rows']
    assert db.execute('SELECT count(*) FROM annual_votes').fetchone()==(0,)
    assert db.execute('SELECT count(*) FROM review_candidate_participation WHERE eligible_shares IS NOT NULL OR eligible_not_voted IS NOT NULL OR participation_rate IS NOT NULL OR eligible_non_vote_rate IS NOT NULL').fetchone()==(0,)
    assert db.execute('SELECT count(*) FROM review_candidate_participation').fetchone()==(len(keys),)
    assert db.execute('SELECT count(*) FROM review_candidate_opposition').fetchone()==(len(keys),)
    return dict(counts)

def physical_roster(db,cik):
    return [list(r) for r in db.execute("""SELECT i.accession,i.form,i.archive_status,f.report_period,f.parse_state,f.amendment_type,f.proposal_count,
      EXISTS(SELECT 1 FROM ingestion_errors e WHERE e.accession=i.accession)
      FROM archive_inventory i LEFT JOIN filings f USING(accession) WHERE filer_cik=? ORDER BY i.accession""",(cik[4:],))]

def readback_queries(db,bound,out):
    keys=expected_ballot_keys(bound);results={};expected=collections.defaultdict(set)
    # Independent expected query membership from original raw base tables, not policy views.
    for a,o,s,c in db.execute('SELECT p.accession,p.ordinal,p.security_id,i.filer_cik FROM proposals p JOIN archive_inventory i USING(accession)'):
        if (a,o) in keys:
            expected['security',s].add((a,o));expected['investor','cik:'+c].add((a,o))
    for a,o,t in db.execute('SELECT accession,ordinal,category FROM proposal_categories'):
        if (a,o) in keys:expected['topic',t].add((a,o))
    tests=[('security','cusip:67066G104'),('security','cusip:49271V100')]+sorted(k for k in expected if k[0]=='investor')
    topics=sorted((k for k in expected if k[0]=='topic'),key=lambda k:(-len(expected[k]),k))[:4];tests+=topics
    for mode,value in tests:
        sql={'security':'SELECT accession,ordinal,source_url FROM review_candidate_votes WHERE security_id=?','investor':'SELECT accession,ordinal,source_url FROM review_candidate_votes WHERE reporting_investor_id=?','topic':'SELECT v.accession,v.ordinal,v.source_url FROM review_candidate_votes v JOIN proposal_categories c USING(accession,ordinal) WHERE c.category=?'}[mode]
        start=time.monotonic();rows=db.execute(sql+' ORDER BY accession,ordinal',(value,)).fetchall();ms=1000*(time.monotonic()-start)
        assert len(rows)==len({(a,o) for a,o,_ in rows}) and {(a,o) for a,o,_ in rows}==expected[mode,value]
        assert all(u==entries(bound)[a][1]['source_url'] and u.startswith('https://www.sec.gov/Archives/edgar/data/') for a,o,u in rows)
        results[mode+':'+value]={'rows':len(rows),'local_ms':round(ms,3),'first':rows[0] if rows else None}
    sql="""SELECT v.accession,v.ordinal,v.security_id,v.reporting_investor_id,v.report_period,v.description,v.source_url,
      p.reconciliation_status,p.eligible_shares,p.eligible_non_vote_rate,o.against_proposal_rate,o.against_management_rate,o.management_alignment_rate
      FROM review_candidate_votes v JOIN review_candidate_participation p USING(accession,ordinal)
      JOIN review_candidate_opposition o USING(accession,ordinal) ORDER BY v.accession,v.ordinal"""
    start=time.monotonic();cur=db.execute(sql);rows=cur.fetchall();assert {(r[0],r[1]) for r in rows}==keys and len(rows)==len(keys)
    assert all(r[8] is None and r[9] is None for r in rows)
    with out.open('w',newline='') as f:
        writer=csv.writer(f);writer.writerow([c[0] for c in cur.description]);writer.writerows(rows)
    with out.open(newline='') as f:
        rd=csv.reader(f);header=next(rd);assert header[0:2]==['accession','ordinal'];export=[(r[0],int(r[1]),r[6]) for r in rd]
    assert len(export)==len(keys) and {(a,o) for a,o,_ in export}==keys and all(u==entries(bound)[a][1]['source_url'] for a,o,u in export)
    return {'queries':results,'csv_rows':len(rows),'csv_sha256':fsha(out),'csv_bytes':out.stat().st_size,'csv_local_ms':round(1000*(time.monotonic()-start),3),'reconciliation_status':dict(db.execute('SELECT reconciliation_status,count(*) FROM review_candidate_participation GROUP BY 1')),'opposition_nonnull':db.execute('SELECT count(against_proposal_rate),count(against_management_rate),count(management_alignment_rate) FROM review_candidate_opposition').fetchone(),'distinct_cusips':db.execute("SELECT count(DISTINCT security_id) FROM review_candidate_votes WHERE security_id LIKE 'cusip:%'").fetchone()[0]}

def build_candidate(bound_path,db_path,receipt_path,csv_path,**args):
    if not __debug__:raise RuntimeError('assertions required')
    assert not any(p.exists() for p in (db_path,receipt_path,csv_path))
    assert fsha(bound_path)==BOUND
    bound=binding.load(bound_path);fresh=binding.build(**args);same_policy(bound,fresh)
    # All source pins and complete current rosters revalidated above. Replay actual
    # raw partition bytes one at a time, in read-only immutable SQLite.
    state=calendar(json.loads(gzip.decompress(args['archive'].read_bytes())))
    ledger={r['accession']:r for r in binding.load(args['ledger_path'])}
    src_paths={fsha(p):p for p in args['source_assets']}
    sr=binding.load(args['validation']/'2026-12-28-npx-series-scope-review.json')
    cr=binding.load(args['validation']/'2026-12-28-npx-cross-cycle-all-series-review.json')
    initial=binding.load(args['validation']/'2026-12-28-npx-cross-cycle-initial-review.json')
    proofs={f['accession']:f for r in (sr,cr) for g in r['groups'] for f in g['filings'] if g['cik'] in {x['cik'] for x in bound['groups']}}
    old_proofs={f['accession']:f for g in initial['groups'] for f in g['filings']}
    meta={a['name']:a for a in binding.load(args['release_metadata'])['assets']}
    es=entries(bound);assert set(proofs)==set(es)
    assert shutil.disk_usage(db_path.parent).free>=MAX_DB+1_000_000_000
    partitions=[];total_xml=collections.Counter()
    with closing(v.open_db(str(db_path))) as candidate, ExitStack() as stack:
        candidate.executescript(POLICY_SQL)
        tars={h:stack.enter_context(tarfile.open(p,'r:')) for h,p in src_paths.items()}
        for pin in bound['raw_partition_pins']:
            n=pin['partition'];stem=f'npx-p{n:02d}';groups=[g for g in bound['groups'] if g['sql_partition']==n]
            assert groups
            paths={ext:next(d/(stem+ext) for d in args['raw_dirs'] if (d/(stem+ext)).is_file()) for ext in ('.json','.sqlite.gz')}
            manifest=binding.load(paths['.json'])
            assert fsha(paths['.json'])==pin['manifest_sha256']==meta[stem+'.json']['digest'].removeprefix('sha256:')
            assert fsha(paths['.sqlite.gz'])==pin['gzip_sha256']==meta[stem+'.sqlite.gz']['digest'].removeprefix('sha256:') and paths['.sqlite.gz'].stat().st_size==pin['gzip_bytes']<=MAX_GZIP
            record={'partition':n,'gzip_sha256':pin['gzip_sha256'],'database_sha256':pin['database_sha256'],'filings':[]}
            with tempfile.TemporaryDirectory(prefix=stem+'-',dir=db_path.parent) as tmp:
                rawpath=pathlib.Path(tmp)/'raw.sqlite';total=0
                with gzip.open(paths['.sqlite.gz'],'rb') as z,rawpath.open('wb') as out:
                    while chunk:=z.read(1024*1024):
                        total+=len(chunk);assert total<=MAX_DB;out.write(chunk)
                assert total==pin['database_bytes'] and fsha(rawpath)==pin['database_sha256']==manifest['database_sha256']
                with closing(sqlite3.connect(uri(rawpath),uri=True)) as db:
                    # Full files verified cryptographically; target rows replayed
                    # directly, no repeated full-shard canonical aggregation.
                    for g in groups:
                        assert physical_roster(db,g['cik'])==g['complete_roster']
                        for e in g['entries']:
                            a=e['accession'];f=proofs[a];s=state[a];raw=read_original(tars[e['source_asset_sha256']],s)
                            direct=source_proof(raw,ledger[a],s);header=amendment_header(raw);assert header==e['amendment_header']
                            if g['scope_mode']==binding.ALL:
                                direct['amendment_header']=header;assert direct==old_proofs[a];direct=review_one(raw,direct)
                            assert direct==f
                            with closing(v.open_db(':memory:')) as replay:
                                v.inventory(replay,[(a,s)]);assert v.ingest(replay,a,raw);counts,digests=compare_rows(db,replay,a)
                            assert digests==e['raw_table_digests'] and counts['proposals']==e['as_filed_proposals']
                            exact=(direct_xml(db,a,raw,f) if g['scope_mode']==binding.ALL else direct_xml_parity(db,a,raw,f));total_xml.update(exact)
                            assert db.execute('SELECT count(*) FROM annual_votes WHERE accession=?',(a,)).fetchone()==(0,)
                            with candidate:
                                for table,order in TABLE_KEYS.items():
                                    rows=db.execute(f'SELECT * FROM {table} WHERE accession=? ORDER BY '+','.join(order),(a,)).fetchall()
                                    if rows:candidate.executemany('INSERT INTO '+table+' VALUES ('+','.join('?' for _ in rows[0])+')',rows)
                                candidate.execute('INSERT INTO review_policy_entries VALUES (?,?,?,?,?,?,?,?,?)',entry_row(g,e))
                            record['filings'].append({'accession':a,'raw_sha256':e['raw_sha256'],'counts':counts,'direct_xml':exact,'candidate_only':e['disposition']=='review_only','canonical_annual_rows':0})
                            print('exact raw SQL and candidate copy',n,a,counts['proposals'],flush=True)
            partitions.append(record)
        candidate.commit()
    with closing(sqlite3.connect(uri(db_path),uri=True)) as db:
        counts=validate_candidate(db,bound);queries=readback_queries(db,bound,csv_path)
        # Negative readback on private in-memory copies, never on the candidate.
        negatives=[]
        for label,sql in [('amendment_reclassified',"UPDATE review_policy_entries SET disposition='review_only' WHERE disposition='historical_hold'"),('missing_notice',"DELETE FROM review_policy_entries WHERE report_type='FUND NOTICE REPORT'"),('tampered_source_pin',"UPDATE review_policy_entries SET raw_sha256='bad' WHERE accession=(SELECT min(accession) FROM review_policy_entries)"),('fake_eligibility',"UPDATE review_policy_entries SET exact_entry='{}' WHERE accession=(SELECT min(accession) FROM review_policy_entries)"),('changed_raw_ballot',"UPDATE proposals SET description='changed' WHERE rowid=(SELECT min(rowid) FROM proposals)")]:
            with closing(sqlite3.connect(':memory:')) as bad:
                db.backup(bad);bad.execute(sql)
                try:validate_candidate(bad,bound)
                except AssertionError:negatives.append(label)
                else:raise AssertionError('negative unexpectedly accepted '+label)
    assert fsha(args['baseline'])==BASE
    receipt={'scope':'Isolated nine-roster local review candidate; no canonical admission, release or full-market coverage. Exact source and restored raw SQL replay; independent read-only candidate reopen.','binding_sha256':BOUND,'latest_archive':fresh['latest_archive'],'baseline_sha256':BASE,'baseline_counts':fresh['baseline_counts'],'raw_partition_receipts':partitions,'exact_candidate_table_counts':counts,'direct_xml_counts':dict(total_xml),'candidate_only_proposals':bound['current_rows'],'historical_hold_proposals':bound['historical_held_rows'],'canonical_rows_added':0,'candidate_sqlite_sha256':fsha(db_path),'candidate_sqlite_bytes':db_path.stat().st_size,'readback':queries,'negative_rejections':negatives}
    receipt_path.write_text(json.dumps(receipt,indent=2)+'\n');print('rehearsal verified',bound['current_rows'],bound['historical_held_rows'],counts,queries['distinct_cusips'],flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('validation','archive','archive_receipt','prior_archive','prior_archive_receipt','ledger_path','gap_path','baseline','release_metadata','bound_path','db_path','receipt_path','csv_path'):p.add_argument('--'+n.replace('_','-'),type=pathlib.Path,required=True)
    p.add_argument('--raw-dir',dest='raw_dirs',type=pathlib.Path,action='append',required=True)
    p.add_argument('--source-asset',dest='source_assets',type=pathlib.Path,action='append',required=True)
    build_candidate(**vars(p.parse_args()))
