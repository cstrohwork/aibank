#!/usr/bin/env python3
"""Exact review of the one isolated (not shared archive) accession hold.
This never synthesizes shared archive metadata or promotes a held record.
"""
import argparse,collections,decimal,gzip,hashlib,json,pathlib,sqlite3,tarfile,xml.etree.ElementTree as ET
import npx_held_row_review as r
import npx_held_row_review_readback as independent
A='0001085146-26-000365'
ARCHIVE_GIT='1dee38a55f06795a8a6383547141d6b2a5516ffd'
ASSET='f3cd30eabcb063f8ba30984f950be0752c3ad596f8b899e4df0eaa61c439abd2'
RECEIPT='4f56a33f5023b89ac862ac7e34635e215030694760485019dab75e3284edb59e'
RAW='3deeed2888cb5818ae4200f6045a7aa3fe230baca3f602456c9499c6bd6cf20a'
GZIP='6400d691e123b57b3dfbb4a2775430eb5ccd07344b493f12b206991fff67f9ed'
def check_scope(shared,source,held):
    if A in shared:raise ValueError('already shared: do not duplicate isolated review')
    if (source['accession'],source['sha256'],source['gzip_sha256'],source['raw_bytes'],source['archive_bytes'])!=(A,RAW,GZIP,133183,9278):raise ValueError('isolated identity/byte pin')
    if (held['accession'],held['source_raw_sha256'],held['reporting_investor_id'],held['form'],held['source_url'],held['filing_date'])!=(A,RAW,'cik:'+source['cik'],source['form'],source['source'],source['filing_date']) or not held['source_error'] or held['parse_state'] is not None or held['annual_proposals'] is not None or held['as_filed_proposals'] is not None or held['report_period'] is not None:raise ValueError('ledger identity/hold')
def run(archive,ledger,tar,output,receipt):
    if not __debug__:raise RuntimeError('assertions required')
    if output.exists() or receipt.exists():raise FileExistsError('new private outputs required')
    b=archive.read_bytes();assert hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()==ARCHIVE_GIT
    shared=json.loads(gzip.decompress(b)); ledger_rows=json.loads(ledger.read_bytes());assert r.sha(json.dumps(ledger_rows,sort_keys=True,separators=(',',':')).encode())==r.LEDGER_SHA
    held=[x for x in ledger_rows if x['accession']==A];assert len(held)==1;held=held[0]
    assert tar.stat().st_size==256000 and r.pin_file(tar)==ASSET
    with tarfile.open(tar,'r:') as t:
        m=t.getmember('gap-receipt.json'); assert m.isfile() and m.size==24326
        gap=t.extractfile(m).read();assert r.sha(gap)==RECEIPT
        src=json.loads(gap)['captured'][A]
        check_scope(shared,src,held)
        m=t.getmember(A+'.txt.gz');assert m.isfile() and m.size==9278
        compressed=t.extractfile(m).read();assert r.sha(compressed)==GZIP
        raw=gzip.decompress(compressed);assert len(raw)==133183 and r.sha(raw)==RAW
    witness={};cover,nodes=r.source_rows(raw,src,witness);period,kind,amend=cover
    try:r.v.parse(raw)
    except ValueError as exc:assert str(exc)==held['source_error']
    else:raise AssertionError('source unexpectedly parsed')
    tmp=output.with_name(output.name+'.partial')
    if tmp.exists():raise FileExistsError('unaccepted partial sidecar')
    with sqlite3.connect(tmp) as db:
        db.executescript(r.SCHEMA)
        db.execute('INSERT INTO review_filings VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,0)',(A,src['cik'],src['name'],src['form'],src['filing_date'],src['source'],RAW,ASSET,period,kind,amend,held['source_error'],len(nodes)))
        for i,node in enumerate(nodes,1):
            f,splits,gate,err,metric=r.row_review(node,i)
            db.execute('INSERT INTO review_rows VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(A,i,f.get('issuerName'),f.get('cusip'),f.get('isin'),f.get('meetingDate'),f.get('voteDescription'),f.get('sharesVoted'),f.get('sharesOnLoan'),r.canon(f),gate,err,metric,r.sha(ET.tostring(node,encoding='utf-8')),0))
            db.executemany('INSERT INTO review_splits VALUES(?,?,?,?)',[(A,i,j,r.canon(s)) for j,s in enumerate(splits,1)])
            for tab,values in [('review_topics',sorted(set(r.v.values(node,'categoryType')))),('review_series',sorted(set(r.v.values(node,'voteSeries')))),('review_manager_tokens',r.proposed_manager_references(node))]:
                db.executemany('INSERT INTO '+tab+' VALUES(?,?,?)',[(A,i,x) for x in values])
        assert db.execute('PRAGMA integrity_check').fetchone()==('ok',) and not db.execute('PRAGMA foreign_key_check').fetchall()
    db.close()
    # Independently parse raw XML again, and reconstruct the source fields,
    # identity, direction split amounts, and all source row ordinals from SQL.
    import re
    roots=[ET.fromstring(b) for b in re.findall(rb'<XML>\s*(.*?)\s*</XML>',raw,re.S|re.I)]
    rec={'accession':A,'cik':src['cik'],'form':src['form'],'filing_date':src['filing_date'],'source_report_period':period,'source_report_type':kind,'amendment_type':amend,'source_identity_witness':witness}
    assert independent.independently_check_identity(raw,roots,src,rec)==witness
    rows=[n for root in roots if independent.tag(root)=='proxyVoteTable' for n in root if independent.tag(n)=='proxyTable']
    db=sqlite3.connect(tmp.resolve().as_uri()+'?mode=ro',uri=True);db.row_factory=sqlite3.Row
    assert tuple(db.execute('SELECT accession,cik,form,filing_date,source_url,raw_sha256,source_asset_sha256,source_report_period,source_report_type,source_amendment_type,strict_error,source_rows,admission FROM review_filings').fetchone())==(A,src['cik'],src['form'],src['filing_date'],src['source'],RAW,ASSET,period,kind,amend,held['source_error'],len(rows),0)
    stored=db.execute('SELECT * FROM review_rows ORDER BY source_ordinal').fetchall();assert len(stored)==len(rows)
    assert db.execute('SELECT count(*) FROM review_filings WHERE admission<>0').fetchone()[0]==0
    assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok' and not db.execute('PRAGMA foreign_key_check').fetchall()
    counts=collections.Counter(); conflicts=[]
    for i,(node,row) in enumerate(zip(rows,stored),1):
        f=independent.direct(node);splits=[independent.direct(x) for x in node.iter() if independent.tag(x)=='voteRecord']
        assert row['source_ordinal']==i and row['admission']==0 and f==json.loads(row['raw_fields'])
        assert tuple(row[k] for k in ('issuer_name','cusip','isin','meeting_date_as_filed','description','shares_voted_as_filed','shares_on_loan_as_filed'))==tuple(f.get(k) for k in ('issuerName','cusip','isin','meetingDate','voteDescription','sharesVoted','sharesOnLoan'))
        assert [tuple(x) for x in db.execute('SELECT split_ordinal,raw_fields FROM review_splits WHERE accession=? AND source_ordinal=? ORDER BY split_ordinal',(A,i))]==[(j,r.canon(s)) for j,s in enumerate(splits,1)]
        for table,col,tag in [('review_topics','topic','categoryType'),('review_series','series','voteSeries')]:
            got=[x[0] for x in db.execute(f'SELECT {col} FROM {table} WHERE accession=? AND source_ordinal=? ORDER BY {col}',(A,i))]
            assert got==independent.values(node,tag);counts[table]+=len(got)
        mgr=set()
        for x in node:
            if independent.tag(x)!='voteManager':continue
            if x.text and x.text.strip():mgr.add(x.text.strip())
            for g in x:
                if independent.tag(g)!='otherManagers':continue
                for m in g:
                    if independent.tag(m)=='otherManager' and m.text and m.text.strip():mgr.add(m.text.strip())
        got=[x[0] for x in db.execute('SELECT token FROM review_manager_tokens WHERE accession=? AND source_ordinal=? ORDER BY token',(A,i))]
        assert got==sorted(mgr);counts['review_manager_tokens']+=len(got)
        total=independent.quantity(f.get('sharesVoted'));amounts=[independent.quantity(s.get('sharesVoted')) for s in splits]
        mismatch=total is not None and bool(amounts) and all(x is not None for x in amounts) and sum(amounts,decimal.Decimal(0))!=total
        assert mismatch==(row['row_gate']=='strict_row_rejected')
        if mismatch:
            conflicts.append({'source_ordinal':i,'issuer':f.get('issuerName'),'cusip':f.get('cusip'),'reported':str(total),'split_sum':str(sum(amounts,decimal.Decimal(0))),'raw_splits':splits})
        counts['review_rows']+=1;counts['review_splits']+=len(splits);counts[row['row_gate']]+=1
    assert conflicts[0]['source_ordinal']==106 and conflicts[0]['reported']=='625.42392' and conflicts[0]['split_sum']=='625.4239'
    for t in ['review_rows','review_splits','review_topics','review_series','review_manager_tokens']:assert db.execute('SELECT count(*) FROM '+t).fetchone()[0]==counts[t]
    db.close();tmp.rename(output)
    out={'scope':'One previously captured isolated gap hold, not in shared archive. All rows remain review-only. Independent direct XML/SQL/Decimal replay.','accession':A,'source_url':src['source'],'source_sha256':RAW,'source_bytes':133183,'source_asset_sha256':ASSET,'gap_receipt_sha256':RECEIPT,'shared_archive_git':ARCHIVE_GIT,'shared_archive_contains_accession':False,'ledger_sha256':r.LEDGER_SHA,'source_identity':rec,'first_strict_error':held['source_error'],'counts':dict(counts),'quantity_conflicts':conflicts,'sqlite_sha256':r.pin_file(output),'sqlite_bytes':output.stat().st_size,'canonical_rows_added':0,'annual_rows_added':0,'integrity_and_foreign_keys':'pass'}
    receipt.write_text(json.dumps(out,indent=2)+'\n')
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('archive','ledger','tar','output','receipt'):p.add_argument('--'+name,type=pathlib.Path,required=True)
    run(**vars(p.parse_args()))
