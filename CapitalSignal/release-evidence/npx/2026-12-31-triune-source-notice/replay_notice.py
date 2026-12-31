"""One retained source-only N-PX notice; no canonical/production writes.
Replays exact pinned public original through unchanged branch parser, following
separate independent header/cover and manifest validation.
"""
import gzip,hashlib,io,json,pathlib,sqlite3,sys,tarfile,xml.etree.ElementTree as ET
P=pathlib.Path(__file__).resolve().parents[1]
sys.path[:0]=[str(P/'scripts'),str(P/'evidence'),'/dev/shm/npx-r80/evidence']
import npx_voting as n
from verify_retained_atom_roster import read_archive,read_asset,sha,packed,need
a='0002040393-26-000005'
def readback(db):
    db.row_factory=sqlite3.Row
    need(db.execute('PRAGMA integrity_check').fetchone()[0]=='ok','integrity')
    need(not db.execute('PRAGMA foreign_key_check').fetchall(),'foreign keys')
    inventory=[dict(r) for r in db.execute('SELECT * FROM archive_inventory')]
    filings=[dict(r) for r in db.execute('SELECT * FROM filings')]
    checks=[dict(r) for r in db.execute('SELECT * FROM filing_identifier_checks')]
    names=[r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type IN ('table','view') AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    counts={t:db.execute('SELECT count(*) FROM "'+t+'"').fetchone()[0] for t in names}
    need({k:v for k,v in counts.items() if v}=={'archive_inventory':1,'filings':1,'filing_identifier_checks':1},'unexpected vote or derived rows')
    need(filings[0]['parse_state']=='notice' and filings[0]['report_period']=='2026-06-30' and filings[0]['amendment_type'] is None,'literal notice')
    need(all(v==0 for k,v in checks[0].items() if k!='accession'),'identity comparison counts')
    return {'inventory':inventory,'filings':filings,'checks':checks,'all_table_and_view_counts':counts,'integrity':'ok','foreign_key_violations':0}
def main():
    m=json.loads((P/'current.json').read_text()); l=json.loads((P/'ledger.json').read_text())
    asset=json.loads((P/'asset.json').read_text()); archive=read_archive(P/'archive_state.json.gz',m); row=archive[a]
    need(l['changed_accession_count']==1 and l['changes'][a]['prior'] is None,'not new singleton')
    family=[k for k,v in l['current_full_ledger'].items() if any(r['cik']==row['cik'] for r in v['archive']+v['catalogue'])]
    need(family==[a],'CIK has other known filings')
    archive_family=[k for k,v in archive.items() if v.get('cik')==row['cik'] and v.get('form') in ('N-PX','N-PX/A')]
    need(archive_family==[a],'additional archive family')
    path=P/'retained'/asset['name']
    proof=read_asset(path,asset,[row])[a]
    need(proof['raw_date_identity_and_cycle_match'] and proof['cover']['state']=='metadata_exact' and proof['cover']['notice_only_report_literal'],'literal source mismatch')
    with tarfile.open(path,'r:') as t:
        raw=gzip.decompress(t.extractfile(row['raw_file']).read())
        manifest=json.load(t.extractfile('MANIFEST.json'))
    need(len(raw)==row['raw_bytes'] and sha(raw)==row['sha256'],'literal raw pin')
    need(raw.count(b'<DOCUMENT>')==1 and raw.count(b'<XML>')==1,'unexpected XML document')
    root=ET.fromstring(raw.split(b'<XML>',1)[1].split(b'</XML>',1)[0].strip())
    need(all(el.tag.rsplit('}',1)[-1] not in ('proxyVoteTable','proxyTable') for el in root.iter()),'ballot nodes present')
    out=P/'evidence'/'triune-source-only.sqlite'
    db=n.open_db(out); n.inventory(db,[(a,row)])
    need(n.ingest(db,a,raw) is True,'first ingestion failed')
    first=readback(db)
    need(n.ingest(db,a,raw) is False and first==readback(db),'non-idempotent ingestion')
    for mutation in (raw+b'\n',):
        try:n.ingest(db,a,mutation)
        except ValueError:pass
        else:raise ValueError('changed immutable accession accepted')
    need(first==readback(db),'immutable mutation altered rows')
    neg=n.open_db(':memory:'); n.inventory(neg,[(a,row)])
    try:n.ingest(neg,a,raw+b'\n')
    except ValueError:pass
    else:raise ValueError('checksum mismatch accepted')
    need(neg.execute('SELECT count(*) FROM filings').fetchone()[0]==0,'failure not rolled back')
    db.close();neg.close()
    with sqlite3.connect('file:'+str(out)+'?mode=ro',uri=True) as db: reopened=readback(db)
    need(reopened==first,'closed readback differs')
    data=out.read_bytes(); gz=gzip.compress(data,mtime=0)
    dest=out.with_suffix('.sqlite.gz');dest.write_bytes(gz)
    logical=sha(packed(first))
    result={'scope':'source-only incremental notice; not canonical, candidate or release', 'accession':a,'cik_family_calendar_2026':family,'archive_npx_family':archive_family,'source':proof,'source_archive_pin':m['pins']['archive_state.json.gz'],'catalogue_pins':{k:v for k,v in m['pins'].items() if k.startswith('catalogue/')},'archive_newly_observed':l['changes'][a],'prior_summary':l['prior_summary'],'current_summary':l['current_summary'],'calendar_close_accepted':False,'cutoff_utc':l['cutoff_utc'],'parser_sha256':sha((P/'scripts/npx_voting.py').read_bytes()),'schema_sha256':sha((P/'scripts/npx_voting.sql').read_bytes()),'tar_manifest_count':len(manifest),'sqlite_bytes':len(data),'sqlite_sha256':sha(data),'sqlite_gzip_bytes':len(gz),'sqlite_gzip_sha256':sha(gz),'logical_readback_sha256':logical,'readback':reopened,'negative_tests':{'reingestion_idempotent':True,'mutated_existing_original_rejected':True,'mutated_new_original_rolled_back':True},'annual_admission':False,'production_writes':False,'baseline_mutated':False,'eligible_and_non_voted':'unknown; no ballots in notice'}
    (P/'evidence'/'triune-source-only.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    print(json.dumps({'proof':proof,'counts':first['all_table_and_view_counts'],'digest':logical,'gzip_bytes':len(gz)},indent=2))
if __name__=='__main__':main()
