#!/usr/bin/env python3
"""Read-only exact current archive, frozen original and baseline admission gate.
Uses retained shared bytes; never downloads, changes, or admits data.
"""
import argparse,gzip,hashlib,json,pathlib,sqlite3
ACC='0001903883-26-000002'; CIK='0001903883'
SOURCE='b44bf754cb1027b45716942bbd381aab19a8845334e79ff81f4f4e4a861ab237'
BASELINE='42728648cfe5532c9a1eb8d1e6bd02b4e450bd18ade684378487b3ca66929d46'
BASE_COUNTS={'filings':107,'proposals':619817,'vote_splits':660390,'ingestion_errors':3}
SLICE='72ed951502fa6a37c5644d20a346fd00842ea6aed8b1c0ccee7c08af87346980'
def file_hash(p,algorithm='sha256'):
    with p.open('rb') as f:return hashlib.file_digest(f,algorithm).hexdigest()
def git_hash(p):
    h=hashlib.sha1(f'blob {p.stat().st_size}\0'.encode())
    with p.open('rb') as f:
        while buf:=f.read(1048576):h.update(buf)
    return h.hexdigest()
def roster(path,expected):
    assert git_hash(path)==expected,'archive bytes do not match pinned git blob'
    with gzip.open(path,'rt') as f:d=json.load(f)
    n=len(d)
    rows={k:v for k,v in d.items() if v.get('form') in ('N-PX','N-PX/A') and v.get('filing_date','').startswith('2026')}
    return n,rows
def open_ro(p):return sqlite3.connect(p.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
def run(a):
    assert __debug__,'integrity assertions required'
    prior_count,prior=roster(a.prior,a.prior_git)
    current_count,current=roster(a.current,a.current_git)
    added=sorted(current.keys()-prior.keys());removed=sorted(prior.keys()-current.keys());changed=sorted(k for k in current.keys()&prior.keys() if current[k]!=prior[k])
    assert not added and not removed and not changed,'N-PX archive delta; targeted reconciliation required before reuse'
    roster_for_cik={k:v for k,v in current.items() if v.get('cik')==CIK}
    assert set(roster_for_cik)=={ACC}
    original=roster_for_cik[ACC]
    assert (original['form'],original['filing_date'],original['sha256'],original['status'])==('N-PX','2026-08-18',SOURCE,'archived')
    assert original['source']==f'https://www.sec.gov/Archives/edgar/data/{int(CIK)}/{ACC}.txt'
    assert file_hash(a.baseline)==BASELINE and file_hash(a.slice)==SLICE
    with open_ro(a.baseline) as b,open_ro(a.slice) as s:
        counts={t:b.execute('select count(*) from '+t).fetchone()[0] for t in BASE_COUNTS}
        assert counts==BASE_COUNTS
        baseline_roster=b.execute('select accession,form,raw_sha256 from archive_inventory where filer_cik=?',(CIK,)).fetchall()
        assert baseline_roster==[(ACC,'N-PX',SOURCE)]
        assert b.execute('select accession from archive_inventory where raw_sha256=?',(SOURCE,)).fetchall()==[(ACC,)]
        # Archive inventory already exists. It must not be falsely counted as a
        # new acquisition, and the accession must not already have parsed votes.
        overlaps={t:b.execute('select count(*) from '+t+' where accession=?',(ACC,)).fetchone()[0] for t in BASE_COUNTS}
        assert all(v==0 for v in overlaps.values())
        scounts={t:s.execute('select count(*) from '+t).fetchone()[0] for t in BASE_COUNTS}
        assert scounts=={'filings':1,'proposals':205,'vote_splits':205,'ingestion_errors':0}
        assert s.execute('select accession,raw_sha256 from filings').fetchall()==[(ACC,SOURCE)]
        assert s.execute('select count(distinct cusip) from proposals').fetchone()[0]==187
        assert s.execute('pragma integrity_check').fetchone()==('ok',) and not s.execute('pragma foreign_key_check').fetchall()
        holds=[x[0] for x in b.execute('select accession from ingestion_errors order by accession')]
    assert file_hash(a.baseline)==BASELINE and file_hash(a.slice)==SLICE
    return {'scope':'Current shared archival and baseline overlap gate; no new acquisition, canonical admission or hosted acceptance.',
            'prior_archive':{'git_blob':a.prior_git,'sha256':file_hash(a.prior),'all_records':prior_count,'calendar_npx':len(prior)},
            'current_archive':{'git_blob':a.current_git,'sha256':file_hash(a.current),'all_records':current_count,'calendar_npx':len(current),'bytes':a.current.stat().st_size},
            'net_all_records':current_count-prior_count,'calendar_npx_added':added,'calendar_npx_removed':removed,'calendar_npx_changed':changed,
            'exact_current_selected_cik_roster':[{'accession':ACC,'form':original['form'],'filing_date':original['filing_date'],'source_url':original['source'],'raw_sha256':SOURCE,'release_asset_sha256':original['release_asset_sha256']}],
            'baseline_sha256':BASELINE,'baseline_counts':counts,'retained_source_holds':holds,
            'baseline_archive_inventory_already_present':True,'baseline_parsed_accession_overlap':overlaps,'slice_counts':scounts,
            'slice_sha256':SLICE,'distinct_as_filed_cusips':187,'canonical_admission':False}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('prior','current','baseline','slice'):p.add_argument('--'+k,type=pathlib.Path,required=True)
    for k in ('prior-git','current-git'):p.add_argument('--'+k,required=True)
    print(json.dumps(run(p.parse_args()),indent=2))
