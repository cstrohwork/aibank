#!/usr/bin/env python3
"""Independent raw-to-SQL readback of the isolated held-row review. No project parser import."""
import argparse,collections,datetime,decimal,gzip,hashlib,json,pathlib,re,sqlite3,tarfile,xml.etree.ElementTree as ET

def sha(b):return hashlib.sha256(b).hexdigest()
def fsha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def tag(x):return x.tag.rsplit('}',1)[-1]
def direct(x):return {tag(c):(c.text or '').strip() for c in x if not len(c)}
def values(x,key):return sorted({y.text.strip() for y in x.iter() if tag(y)==key and y.text and y.text.strip()})
def quantity(s):
    if not s or s.upper() in ('NONE','N/A','NA'):return None
    d=decimal.Decimal(s);assert d.is_finite() and d>=0;return d

def date_text(s):
    for fmt in ('%Y%m%d','%m/%d/%Y','%Y-%m-%d'):
        try:return datetime.datetime.strptime(s,fmt).date().isoformat()
        except (ValueError,TypeError):continue
    raise AssertionError('invalid identity date')
def strict_row_witness(fields,splits,ordinal):
    """Independently distinguish required-field rejection, placeholder and split conflict.

    A valid month-first parse is only the existing strict parser convention, not
    evidence resolving an ambiguous source date or permission to admit a row.
    """
    issuer=fields.get('issuerName','').strip();description=fields.get('voteDescription','').strip()
    placeholder=issuer.upper() in {'NONE','0','N/A',''} and description.upper() in {'NONE','0','N/A',''}
    try: date_text(fields.get('meetingDate'))
    except AssertionError: valid_date=False
    else:valid_date=True
    total=quantity(fields.get('sharesVoted'));amounts=[quantity(s.get('sharesVoted')) for s in splits]
    summed=sum(amounts,decimal.Decimal(0)) if amounts and all(x is not None for x in amounts) else None
    mismatch=total is not None and summed is not None and summed!=total
    if placeholder:return 'placeholder',None,None,mismatch,total,summed
    if not issuer or not description or not valid_date:
        return 'strict_row_rejected',f'proposal {ordinal} lacks issuer, description or valid date','field',mismatch,total,summed
    if mismatch:return 'strict_row_rejected',f'split shares do not reconcile with proposal shares (source row {ordinal}, reported {total}, split sum {summed})','numeric',mismatch,total,summed
    return 'strict_row_pass',None,None,mismatch,total,summed

def one_text(root,k):
    vals=values(root,k);assert len(vals)<=1
    return vals[0] if vals else None
def independently_check_identity(raw,roots,source,rec):
    headers=re.findall(rb'<SEC-HEADER>.*?</SEC-HEADER>',raw,re.S|re.I)
    assert len(headers)==1
    def field(k):
        key=k.encode().lower()+b':'
        vs={line.strip().split(b':',1)[1].strip() for line in headers[0].splitlines()
            if line.strip().lower().startswith(key)}
        assert len(vs)==1
        return vs.pop().decode().strip()
    c=[x for x in roots if tag(x)=='edgarSubmission'];assert len(c)==1
    cik=one_text(c[0],'cik');header=field('CENTRAL INDEX KEY')
    assert re.fullmatch('[0-9]{10}',header) and header==source['cik']==rec['cik']
    assert re.fullmatch('[0-9]{1,10}',cik) and 0<int(cik)==int(header)
    assert (field('ACCESSION NUMBER'),field('CONFORMED SUBMISSION TYPE'),date_text(field('FILED AS OF DATE')))==(rec['accession'],rec['form'],rec['filing_date'])
    assert one_text(c[0],'submissionType')==source['form']==rec['form']
    assert date_text(field('CONFORMED PERIOD OF REPORT'))==date_text(one_text(c[0],'periodOfReport'))==rec['source_report_period']
    assert one_text(c[0],'reportType')==rec['source_report_type'] and one_text(c[0],'amendmentType')==rec['amendment_type']
    witness={'sec_header_cik':header,'cover_cik_as_filed':cik,'archive_cik':source['cik'],'leading_zero_normalized':header!=cik}
    assert witness==rec['source_identity_witness']
    return witness
# Independent fixed pins, no import from writer or canonical parser.
# Two additional exact singletons use the already verified HC maximum (67,055,596 bytes).
EXACT_HELD_PINS={'0001206774-26-000412': ('0b3bbebbed1d6d327271c64e6f5511d8259642ff9fa4c04551c7d30d791c79b0', 39951319, 'ddef1b1b94109e095da9d97966795a25dc8e4fa1af393549a3e4cb011166cfaf'), '0001193125-26-373508': ('d1b516326f354ce40e8b5130f4a1ebc0756137d4488fe22ff280f4e8238948f9', 43958243, '2d56f121013de44f0ab16b4288952b10e4c6e7be18f2b6c0bcb4408f82f91763'), '0001344676-26-000010': ('a2ebba10ab6416c1a31b98d7dbf181907b08d0b31ed13803d80ef26ea9024888', 48094515, '47f2f9a4c311c61cc18bb3cd6941f556a3ee9b20d4e1819482346a51fc5a4c6a'), '0001104659-26-099014': ('9dc2a16f7c97db504390c5b1050e5713a4121ab304ca5bd6bfedf8eb3d0206cb', 26002449, 'a9a3525535bf6c0cffc98bbf53f9ce1c9bea61a6393970943b2531fa20262058'), '0001104659-26-102041': ('9c5c582c7d921a5bfc5eaee4baf9e05508ec8c51a102f2b09f1cae48830ae916', 25075444, '91dc4aecc805358c0ea0993c6111f3caece8d81ab14572f3920cc6f41df3f067'), '0001115418-26-000010': ('e414f7980ddf68e490fc3ebf1670f141c2e2ee46674673049afc9bf0c1562a84', 47112677, '016195bf11da34c98bcf9ebbe16d28741ddcbaefc4f13987cba7a99a4af3f4aa'), '0001193125-26-376108': ('98371fcdb81081bd28deba5b2f5ebd33b3d6a7af8406b89cf15b5e6e786753c5', 51109616, '1c779a733d4d5f34f030929ca55d373dded2b236e92ae011c8f3b423aec26130'), '0001398344-26-016196': ('a275b5d09cafa734a2589bbf537ff23ab0fb661e7fa92c3d178fc70bb0f905f9', 29735726, '1c779a733d4d5f34f030929ca55d373dded2b236e92ae011c8f3b423aec26130'), '0001193125-26-372439': ('4dd3ff353f4267aa057691b61a3bef67690e46d32d58978540bc621751a2ec15', 66898647, '2d56f121013de44f0ab16b4288952b10e4c6e7be18f2b6c0bcb4408f82f91763'), '0001193125-26-376365': ('7fde159727f817802fe9c0ec27a9ba21040e5760a0db1b4b2c3463ee8284cad6', 65226900, '1c779a733d4d5f34f030929ca55d373dded2b236e92ae011c8f3b423aec26130')}
def run(archive,receipt,db_path,asset_paths,output):
    if not __debug__:raise RuntimeError('assertions required')
    p=json.loads(receipt.read_bytes());archive_bytes=archive.read_bytes();assert sha(archive_bytes)==p['main_archive_sha256'];state=json.loads(gzip.decompress(archive_bytes));assert fsha(db_path)==p['sqlite_sha256'] and db_path.stat().st_size==p['sqlite_bytes']
    assets={fsha(x):x for x in asset_paths};assert set(assets)=={x['sha256'] for x in p['retained_asset_pins']}
    for x in p['retained_asset_pins']:assert assets[x['sha256']].stat().st_size==x['bytes']
    db=sqlite3.connect('file:'+str(db_path.resolve())+'?mode=ro',uri=True);db.row_factory=sqlite3.Row
    assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok' and not db.execute('PRAGMA foreign_key_check').fetchall()
    assert db.execute('SELECT count(*) FROM review_filings WHERE admission<>0').fetchone()[0]==0 and db.execute('SELECT count(*) FROM review_rows WHERE admission<>0').fetchone()[0]==0
    all_counts=collections.Counter();sample=[];source_sizes=0;identity_witnesses=[]
    for h,path in assets.items():
        with tarfile.open(path,'r:') as t:
            for rec in (x for x in p['records'] if x['asset_sha256']==h):
                a=rec['accession'];source=state[a];m=[x for x in t.getmembers() if x.name.endswith(source['raw_file'])];assert len(m)==1 and m[0].isfile() and m[0].size==source['archive_bytes']
                limit=p.get('stream_original_bound_bytes') or 15_000_000
                if p.get('exact_baseline_hc_only'):
                    assert p['selected_held_accessions']==len(p['records'])==1
                    assert (a,source['sha256'],source['raw_bytes'],h,limit)==('0001104659-26-102416','486e0ecb329c69777104adb3ee29671319138f53bb1fe15dc25623b816dbe086',67_055_596,'016195bf11da34c98bcf9ebbe16d28741ddcbaefc4f13987cba7a99a4af3f4aa',67_055_596)
                elif p.get('exact_held_accession') is not None:
                    assert p['selected_held_accessions']==len(p['records'])==1 and len(assets)==1
                    assert a==p['exact_held_accession'] and a in EXACT_HELD_PINS
                    assert (source['sha256'],source['raw_bytes'],h)==EXACT_HELD_PINS[a] and limit==source['raw_bytes']
                    assert 25_000_000<limit<=67_055_596
                else:assert 0<source['raw_bytes']<=limit<=25_000_000
                with t.extractfile(m[0]) as f,gzip.GzipFile(fileobj=f) as z:raw=z.read(limit+1)
                assert sha(raw)==source['sha256']==rec['source_sha256'] and len(raw)==source['raw_bytes']==rec['source_bytes'];source_sizes+=len(raw)
                docs=re.findall(rb'<XML>\s*(.*?)\s*</XML>',raw,re.S|re.I);assert all(not re.search(rb'<!DOCTYPE|<!ENTITY',d,re.I) for d in docs)
                roots=[ET.fromstring(d) for d in docs]
                if 'source_identity_witness' in rec:
                    iw=independently_check_identity(raw,roots,source,rec)
                    identity_witnesses.append({'accession':a,'source_sha256':rec['source_sha256'],**iw})
                    f=db.execute('SELECT cik,form,filing_date,source_url,raw_sha256,source_report_period,source_report_type,source_amendment_type FROM review_filings WHERE accession=?',(a,)).fetchone()
                    assert tuple(f)==(rec['cik'],rec['form'],rec['filing_date'],rec['source_url'],rec['source_sha256'],rec['source_report_period'],rec['source_report_type'],rec['amendment_type'])
                roots=[x for x in roots if tag(x)=='proxyVoteTable'];nodes=[x for root in roots for x in root if tag(x)=='proxyTable']
                stored=db.execute('SELECT * FROM review_rows WHERE accession=? ORDER BY source_ordinal',(a,)).fetchall();assert len(nodes)==len(stored)==rec['source_rows']
                local=collections.Counter();first=None
                for i,(node,row) in enumerate(zip(nodes,stored),1):
                    fields=direct(node);assert row['source_ordinal']==i and row['admission']==0 and fields==json.loads(row['raw_fields'])
                    assert (row['issuer_name'],row['cusip'],row['isin'],row['meeting_date_as_filed'],row['description'],row['shares_voted_as_filed'],row['shares_on_loan_as_filed'])==tuple(fields.get(k) for k in ('issuerName','cusip','isin','meetingDate','voteDescription','sharesVoted','sharesOnLoan'))
                    splits=[direct(x) for x in node.iter() if tag(x)=='voteRecord'];dbsplits=db.execute('SELECT split_ordinal,raw_fields FROM review_splits WHERE accession=? AND source_ordinal=? ORDER BY split_ordinal',(a,i)).fetchall();assert [tuple(x) for x in dbsplits]==[(j,json.dumps(s,sort_keys=True,separators=(',',':'),ensure_ascii=False)) for j,s in enumerate(splits,1)]
                    for table,col,expected in [('review_topics','topic',values(node,'categoryType')),('review_series','series',values(node,'voteSeries'))]:
                        got=[x[0] for x in db.execute(f'SELECT {col} FROM {table} WHERE accession=? AND source_ordinal=? ORDER BY {col}',(a,i))];assert got==expected;local[table]+=len(got)
                    managers=set()
                    for x in node:
                        if tag(x)!='voteManager':continue
                        if x.text and x.text.strip():managers.add(x.text.strip())
                        for group in x:
                            if tag(group)!='otherManagers':continue
                            for member in group:
                                if tag(member)=='otherManager' and member.text and member.text.strip():managers.add(member.text.strip())
                    assert [x[0] for x in db.execute('SELECT token FROM review_manager_tokens WHERE accession=? AND source_ordinal=? ORDER BY token',(a,i))]==sorted(managers);local['review_manager_tokens']+=len(managers)
                    gate,error,family,mismatch,total,summed=strict_row_witness(fields,splits,i)
                    # Numeric mismatch diagnostics are independent of field-gate priority.
                    assert mismatch==(row['metric_diagnostic']=='numeric_mismatch'),(a,i)
                    assert (gate,error)==(row['row_gate'],row['row_error']),(a,i)
                    local[gate]+=1
                    if mismatch:
                        local['mismatches']+=1
                        if not any(x['accession']==a for x in sample):
                            sample.append({'accession':a,'first_mismatch_source_ordinal':i,'reported_voted':str(total),'split_sum':str(summed)})
                    if error:
                        local[family+'_rejections']+=1
                        if first is None:first=error
                    local['review_rows']+=1;local['review_splits']+=len(splits);local['raw_direct_fields']+=len(fields);local['raw_split_fields']+=sum(map(len,splits))
                assert first==rec['strict_first_error']
                for gate in ('strict_row_pass','strict_row_rejected','placeholder'):
                    assert local[gate]==rec['counts'].get(gate,0)
                all_counts.update(local)
    for table,num in p['table_counts'].items():
        assert db.execute('SELECT count(*) FROM '+table).fetchone()[0]==num
        if table!='review_filings':assert all_counts[table]==num
    for gate in ('strict_row_pass','strict_row_rejected','placeholder'):
        assert all_counts[gate]==p['row_gate_counts'].get(gate,0)
    assert all_counts['numeric_rejections']==p['strict_error_family_counts'].get('split_mismatch',0)
    assert all_counts['field_rejections']==p['strict_error_family_counts'].get('other_strict_row_error',0)
    assert all_counts['mismatches']==p['metric_status_diagnostic_counts'].get('numeric_mismatch',0) and source_sizes==p['source_raw_total_bytes']
    db.close();out={'scope':'Independent direct XML to SQLite exact field/ordinal/split/topic/series/scoped-manager readback and required-field/placeholder checks and Decimal mismatch recomputation. No canonical admission.','sqlite_sha256':p['sqlite_sha256'],'sqlite_bytes':p['sqlite_bytes'],'raw_source_bytes':source_sizes,'filings':p['selected_held_accessions'],'exact_matches':dict(all_counts),'first_mismatches':sorted(sample,key=lambda x:x['accession']),'identity_witnesses':sorted(identity_witnesses,key=lambda x:x['accession']),'canonical_rows_added':0,'annual_rows_added':0,'integrity_and_foreign_keys':'pass'}
    output.write_text(json.dumps(out,indent=2)+'\n');print(json.dumps({k:v for k,v in out.items() if k!='first_mismatches'},indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--archive',required=True,type=pathlib.Path);p.add_argument('--receipt',required=True,type=pathlib.Path);p.add_argument('--db',required=True,type=pathlib.Path);p.add_argument('--asset',action='append',required=True,type=pathlib.Path);p.add_argument('--output',required=True,type=pathlib.Path);a=p.parse_args();run(a.archive,a.receipt,a.db,a.asset,a.output)
