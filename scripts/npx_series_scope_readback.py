#!/usr/bin/env python3
"""Independent source ordinal and cover-series readback of the proposed review.
No project parser or canonical database writes; in-memory evidence only.
"""
import argparse,collections,gzip,hashlib,json,pathlib,re,sqlite3,tarfile,xml.etree.ElementTree as ET

def sha(x):return hashlib.sha256(x).hexdigest()
def filehash(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def tag(x):return x.tag.rsplit('}',1)[-1]
def values(x,n):return [y.text.strip() for y in x.iter() if tag(y)==n and y.text and y.text.strip()]
def canon(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False)
def run(receipt,archive,assets,out):
    if not __debug__:raise RuntimeError('assertions required')
    if out.exists():raise FileExistsError(out)
    review=json.loads(receipt.read_bytes()); assert filehash(archive)==review['main_archive_sha256']
    state=json.loads(gzip.decompress(archive.read_bytes()));pins={filehash(x):x for x in assets}
    assert set(pins)=={x['sha256'] for x in review['retained_assets']}
    db=sqlite3.connect(':memory:')
    db.executescript('CREATE TABLE filings(accession TEXT PRIMARY KEY,cik TEXT,notice INTEGER,eligible INTEGER,expected INTEGER,admitted INTEGER CHECK(admitted=0)); CREATE TABLE rows(accession TEXT,ordinal INTEGER,series TEXT,admitted INTEGER CHECK(admitted=0),PRIMARY KEY(accession,ordinal));')
    all_proofs={f['accession']:(g,f) for g in review['groups'] for f in g['filings']}
    assert len(all_proofs)==review['complete_review_accessions']
    for pin,path in pins.items():
        with tarfile.open(path,'r:') as t:
            for a,(g,f) in all_proofs.items():
                if f['source_asset_sha256']!=pin:continue
                s=state[a]; assert s['sha256']==f['source_raw_sha256'] and s['release_asset_sha256']==pin and s['source']==f['source_url']
                members=[m for m in t.getmembers() if m.name.endswith(s['raw_file'])]
                assert len(members)==1 and members[0].isfile() and members[0].size==s['archive_bytes']
                with t.extractfile(members[0]) as z:
                    with gzip.GzipFile(fileobj=z) as gz:raw=gz.read(s['raw_bytes']+1)
                assert len(raw)==s['raw_bytes']==f['source_raw_bytes'] and sha(raw)==s['sha256']
                header=raw.split(b'</SEC-HEADER>',1)[0]; assert re.search(rb'(?m)^ACCESSION NUMBER:\s*'+a.encode()+rb'\s*$',header)
                nodes=re.findall(rb'<XML>\s*(.*?)\s*</XML>',raw,re.S|re.I);assert len(nodes)==len(re.findall(rb'<XML>',raw,re.I)) and not any(re.search(rb'<!DOCTYPE|<!ENTITY',n,re.I) for n in nodes)
                roots=[ET.fromstring(n) for n in nodes];cover,=[x for x in roots if tag(x)=='edgarSubmission']
                assert values(cover,'reportType')==[f['report_type']] and values(cover,'cik')==[f['cik']]
                declared=set(values(cover,'seriesId'));summary=set(values(cover,'idOfSeries'))
                if f['scope_error'] is None:assert declared==summary==set(f['cover_series'])
                ballot=[y for x in roots if tag(x)=='proxyVoteTable' for y in x if tag(y)=='proxyTable'];assert len(ballot)==f['ballots']
                eligible=int(g['decision']['eligible_for_future_review']);notice=int(f['report_type']=='FUND NOTICE REPORT')
                assert f['current_annual_rows']==0 and g['decision']['canonical_admission']==0
                rowhash=hashlib.sha256();series_count=collections.Counter()
                db.execute('INSERT INTO filings VALUES(?,?,?,?,?,0)',(a,g['cik'],notice,eligible,len(ballot)))
                for i,b in enumerate(ballot,1):
                    series=sorted(set(values(b,'voteSeries')));series_count.update(series)
                    rowhash.update((canon([i,series])+'\n').encode())
                    if eligible:assert series and set(series)<=declared
                    db.execute('INSERT INTO rows VALUES(?,?,?,0)',(a,i,canon(series)))
                assert dict(series_count)==f['source_vote_series'] and rowhash.hexdigest()==f['source_series_ordinal_sha256']
                if eligible:
                    assert f['report_type'] in ('FUND NOTICE REPORT','FUND VOTING REPORT') and declared and declared==summary
                    assert (not ballot and not series_count) if notice else (bool(ballot) and set(series_count)==declared and values(cover,'otherIncludedManagersCount')==['0'])
    result=dict(review_sha256=filehash(receipt),source_filings=db.execute('SELECT count(*) FROM filings').fetchone()[0],source_rows=db.execute('SELECT count(*) FROM rows').fetchone()[0],candidate_groups=db.execute('SELECT count(DISTINCT cik) FROM filings WHERE eligible=1').fetchone()[0],candidate_rows=db.execute('SELECT count(*) FROM rows JOIN filings USING(accession) WHERE eligible=1').fetchone()[0],admitted_rows=db.execute('SELECT sum(admitted) FROM rows').fetchone()[0],integrity=db.execute('PRAGMA integrity_check').fetchone()[0])
    assert (result['source_filings'],result['source_rows'],result['candidate_groups'],result['candidate_rows'],result['admitted_rows'],result['integrity'])==(review['complete_review_accessions'],review['source_ballots'],review['future_eligible_review_groups'],review['future_review_candidate_rows'],0,'ok')
    assert not db.execute('SELECT accession FROM filings WHERE expected != (SELECT count(*) FROM rows WHERE rows.accession=filings.accession)').fetchall()
    for g in review['groups']:
        if g['decision']['eligible_for_future_review']:
            seen=set()
            for f in g['filings']:
                assert not seen.intersection(f['cover_series']);seen.update(f['cover_series'])
    try:db.execute('UPDATE rows SET admitted=1');raise AssertionError('admission accepted')
    except sqlite3.IntegrityError:result['admission_constraint_rejected']=True
    result['scope']='Independent raw XML series and ordinal evidence, SQLite memory-only, no production or canonical admission; not independent release review.'
    out.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--receipt',type=pathlib.Path,required=True);p.add_argument('--archive',type=pathlib.Path,required=True);p.add_argument('--asset',type=pathlib.Path,action='append',required=True);p.add_argument('--out',type=pathlib.Path,required=True);a=p.parse_args();run(a.receipt,a.archive,a.asset,a.out)
