#!/usr/bin/env python3
"""Bounded four-accession readback from pre-existing Dec29 archive. Never writes shared data."""
import argparse, gzip, hashlib, json, pathlib, re, sqlite3, sys, tarfile, xml.etree.ElementTree as ET
PARSER_SHA='94d886ab59adf45e7b6ef71b3a54b35ffe3d6898'
SCHEMA_SHA='6665e4cb68681fdc9f8b459fab81e2a173c9eb90'
ARCHIVE_SHA='09e6433a458098ec8e40213ed67d7b54b576e64eb60f8b6e65d1e11b99fc936f'
ASSET_SHA='a534ee2fe155e6627a6ea001821a52068aa727403cfc15c6dcdb459a1aaf2c74'
LEDGER_SHA='a757e05fda37863f9e53919f848c05004d0fdfd22d6426eab4957f075882bb60'
ACCESSIONS=tuple('0001135428-26-000'+x for x in ('240','242','244','246'))
CIK='0001593547'
def sha(b): return hashlib.sha256(b).hexdigest()
def blob(b): return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def local(t): return t.rsplit('}',1)[-1]
def val(node,tag): return [x.text.strip() for x in node.iter() if local(x.tag)==tag and x.text]
def single(node,tag):
    x=val(node,tag); assert len(x)==1,(tag,x);return x[0]
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('archive','asset','ledger','parser-dir','out'): p.add_argument('--'+name,type=pathlib.Path,required=True)
    a=p.parse_args()
    for path,digest in ((a.parser_dir/'npx_voting.py',PARSER_SHA),(a.parser_dir/'npx_voting.sql',SCHEMA_SHA)): assert blob(path.read_bytes())==digest
    assert sha(a.archive.read_bytes())==ARCHIVE_SHA and sha(a.asset.read_bytes())==ASSET_SHA and sha(json.dumps(json.loads(a.ledger.read_text()),sort_keys=True,separators=(',',':')).encode())==LEDGER_SHA
    sys.path.insert(0,str(a.parser_dir.resolve()))
    import npx_voting as parser
    assert not a.out.exists(), 'choose fresh output; no overwrite'
    a.out.mkdir(); rawdir=a.out/'originals';rawdir.mkdir()
    state=json.load(gzip.open(a.archive)); previous=json.loads(a.ledger.read_text())
    entries={k:r for k,r in state.items() if r.get('cik')==CIK and r.get('form') in ('N-PX','N-PX/A') and r.get('filing_date','').startswith('2026')}
    prior={r['accession']:r for r in previous if r['reporting_investor_id']=='cik:'+CIK}
    assert len(entries)==25 and len(prior)==21 and set(entries)-set(prior)==set(ACCESSIONS)
    assert len([r for r in prior.values() if r['parse_state']])==17 and sum(r['as_filed_proposals'] or 0 for r in prior.values())==65824
    assert all(r['annual_proposals'] in (0,None) for r in prior.values())
    assert sum(r['source_error'] is not None for r in prior.values())==4
    db=parser.open_db(a.out/'review.sqlite')
    parser.inventory(db,entries.items())
    db.executescript('''
    CREATE TABLE review_scope(accession TEXT PRIMARY KEY REFERENCES archive_inventory(accession), coverage_state TEXT NOT NULL CHECK(coverage_state='local_source_review_only'), annual_admission INTEGER NOT NULL CHECK(annual_admission=0), canonical_admission INTEGER NOT NULL CHECK(canonical_admission=0), source_json TEXT NOT NULL, compressed_sha256 TEXT NOT NULL);
    CREATE TABLE cover_review(accession TEXT PRIMARY KEY REFERENCES review_scope(accession), reporting_calendar_year INTEGER NOT NULL, year_or_quarter TEXT NOT NULL, source_type TEXT NOT NULL, filer_cik TEXT NOT NULL, notes TEXT, series_count INTEGER NOT NULL);
    CREATE TABLE cover_series_review(accession TEXT REFERENCES cover_review(accession),series_id TEXT NOT NULL,scope TEXT NOT NULL CHECK(scope IN ('header','series_page')),PRIMARY KEY(accession,series_id,scope));
    CREATE TABLE predecessor_receipt(accession TEXT PRIMARY KEY REFERENCES archive_inventory(accession),receipt_json TEXT NOT NULL);
    ''')
    db.executemany('INSERT INTO predecessor_receipt VALUES (?,?)',[(k,json.dumps(r,sort_keys=True)) for k,r in sorted(prior.items())]);db.commit()
    released=[]
    with tarfile.open(a.asset) as t:
        manifest=json.load(t.extractfile('MANIFEST.json'))
        for accession in ACCESSIONS:
            r=entries[accession]; assert r['release_asset_sha256']==ASSET_SHA and 0<r['raw_bytes']<1_000_000
            matches=[m for m in manifest if m['accession']==accession]
            assert matches==[dict(accession=accession,member=r['raw_file'],sha256=r['sha256'],source=r['source'])]
            members=[m for m in t.getmembers() if m.name==r['raw_file']]
            assert len(members)==1 and members[0].isfile() and members[0].size==r['archive_bytes']
            compressed=t.extractfile(members[0]).read(); raw=gzip.decompress(compressed)
            assert len(raw)==r['raw_bytes'] and sha(raw)==r['sha256']
            (rawdir/(accession+'.txt.gz')).write_bytes(compressed)
            assert parser.ingest(db,accession,raw)
            # Retain cover-only source identity for notices; not proof of voting entitlement.
            cover=[ET.fromstring(x.strip()) for x in re.findall(rb'<XML>(.*?)</XML>',raw,re.S)]
            cover=[x for x in cover if local(x.tag)=='edgarSubmission'];assert len(cover)==1;cover=cover[0]
            header=set(val(cover,'seriesId'));page=set(val(cover,'idOfSeries'));count=int(single(cover,'seriesCount'))
            assert len(page)==count and page<=header
            note=val(cover,'explanatoryNotes')
            with db:
                db.execute('INSERT INTO review_scope VALUES (?,?,?,?,?,?)',(accession,'local_source_review_only',0,0,json.dumps(r,sort_keys=True),sha(compressed)))
                db.execute('INSERT INTO cover_review VALUES (?,?,?,?,?,?,?)',(accession,int(single(cover,'reportCalendarYear')),single(cover,'yearOrQuarter'),single(cover,'submissionType'),single(cover,'cik'),note[0] if note else None,count))
                db.executemany('INSERT INTO cover_series_review VALUES (?,?,?)',[(accession,s,k) for k,ids in [('header',header),('series_page',page)] for s in sorted(ids)])
            released.append(dict(**matches[0],compressed_sha256=sha(compressed),raw_bytes=len(raw),archive_bytes=len(compressed)))
    assert db.execute('SELECT count(*) FROM annual_votes').fetchone()==(0,)
    assert db.execute('SELECT count(*) FROM vote_eligibility').fetchone()==(0,)
    assert db.execute('PRAGMA integrity_check').fetchone()==('ok',) and not db.execute('PRAGMA foreign_key_check').fetchall()
    db.close()
    (a.out/'member-manifest.json').write_text(json.dumps({'asset_sha256':ASSET_SHA,'asset_bytes':a.asset.stat().st_size,'archive_sha256':ARCHIVE_SHA,'ledger_sha256':LEDGER_SHA,'parser_blob':PARSER_SHA,'schema_blob':SCHEMA_SHA,'members':released},indent=2)+'\n')
if __name__=='__main__':main()
