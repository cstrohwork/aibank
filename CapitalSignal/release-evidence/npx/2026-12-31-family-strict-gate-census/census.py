#!/usr/bin/env python3
"""Read-only full strict-row gate census of six already-archived sources.
No effective pairing, identity mapping, canonical/annual admissions or SEC calls."""
import collections,gzip,hashlib,io,json,pathlib,re,sqlite3,sys,tarfile,tempfile,time,xml.etree.ElementTree as ET
import npx_voting as parser
from replay import fetch,hashpath,tag,tree,raw_header,packed,sha,decode,need
P=pathlib.Path(__file__).parent
pin=decode((P/'pins.json').read_bytes())
FIELDS=('issuerName','meetingDate','voteDescription','sharesVoted','sharesOnLoan','cusip','isin','voteSource')
def classify(node,ordinal):
    t=tree(node);d=parser.direct(node);splits=[parser.direct(n) for n in node.iter() if tag(n)=='voteRecord']
    literal={k:[n for n in t[3] if n[0]==k] for k in FIELDS}
    literal['voteRecords']=[tree(n) for n in node.iter() if tag(n)=='voteRecord']
    gate='pass';error=None
    try:
        row=parser.proposal(node,ordinal)
        if row is None:gate='placeholder'
        else:
            parser.quantity(d.get('sharesOnLoan'))
            for s in splits:parser.quantity(s.get('sharesVoted'))
    except ValueError as e:gate='reject';error=str(e)
    metrics=None;metric_error=None
    try:metrics=parser.vote_metrics(d.get('sharesVoted'),d.get('sharesOnLoan'),splits)
    except ValueError as e:metric_error=str(e)
    identity,_=parser.identifier_pair_evidence(d.get('cusip'),d.get('isin'))
    return bytes.fromhex(sha(packed(t))),gate,error,metrics['status'] if metrics is not None else 'quantity_error',metric_error,identity,len(splits),packed(literal).decode(),packed(metrics).decode()
def strict_scan(gz,row):
    seen=0
    def accept(o,r):
        nonlocal seen
        seen=o;d=r[0]
        parser.quantity(d.get('sharesOnLoan'))
        for s in r[-1]:parser.quantity(s.get('sharesVoted'))
        parser.vote_metrics(d.get('sharesVoted'),d.get('sharesOnLoan'),r[-1])
    try:
        p,k,amend,state,n,digest=parser.parse_stream(gzip.GzipFile(fileobj=io.BytesIO(gz)),accept)
    except ValueError as e:return {'state':'rejected_transaction_if_ingested','accepted_callbacks_before_reject':seen,'error':str(e),'admission':False}
    need(digest==row['sha256'] and p=='2026-06-30' and n==seen,'strict stream hash/period/count')
    return {'state':state,'accepted_callbacks':n,'report_type':k,'amendment_type':amend,'raw_sha256':digest,'admission':False}
def scan(gz,row,db):
    proof=raw_header(gz,row);need(proof['raw_date_identity_and_cycle_match'] and proof['cover']['state']=='metadata_exact' and proof['reporting_cycle_literal']=='2026-06-30','literal source cover')
    s=parser.SubmissionScanner(gzip.GzipFile(fileobj=io.BytesIO(gz)));headers=covers=ordinal=0;batch=[]
    opening=re.compile(rb'<SEC-HEADER>|<XML>',re.I)
    while (marker:=s.until(opening,required=False)) is not None:
        if marker==b'<SEC-HEADER>':
            headers+=1;s.until(re.compile(rb'</SEC-HEADER>',re.I));continue
        with tempfile.TemporaryFile() as doc:
            tail=b'';started=False
            def sink(chunk):
                nonlocal tail,started
                need(not re.search(rb'<!DOCTYPE|<!ENTITY',tail+chunk,re.I),'unsafe XML')
                tail=(tail+chunk)[-16:]
                if not started:chunk=chunk.lstrip();started=bool(chunk)
                doc.write(chunk)
            s.until(re.compile(rb'</XML>',re.I),sink);doc.seek(0);stack=[];kind=None
            for ev,n in ET.iterparse(doc,events=('start','end')):
                if ev=='start':
                    stack.append(n)
                    if len(stack)==1:kind=tag(n);covers+=int(kind=='edgarSubmission')
                    continue
                if len(stack)==2 and kind=='proxyVoteTable':
                    if tag(n)=='proxyTable':
                        ordinal+=1;batch.append((row['accession'],ordinal,*classify(n,ordinal)))
                        if len(batch)==1000:
                            db.executemany('insert into ballot values(?,?,?,?,?,?,?,?,?,?,?)',batch);batch.clear()
                    stack[0].remove(n);n.clear()
                elif len(stack)==2 and kind!='edgarSubmission':stack[0].remove(n);n.clear()
                stack.pop()
    if batch:db.executemany('insert into ballot values(?,?,?,?,?,?,?,?,?,?,?)',batch)
    need(headers==covers==1 and s.size==row['raw_bytes'] and s.digest.hexdigest()==row['sha256'],'complete strict census source envelope')
    need(ordinal==pin['expected_counts'][row['accession']] and bool(proof['cover']['notice_only_report_literal'])==(ordinal==0),'exact notice/source ordinal count')
    strict=strict_scan(gz,row)
    rejected=db.execute("select count(*) from ballot where accession=? and gate='reject'",(row['accession'],)).fetchone()[0]
    need((strict['state']=='rejected_transaction_if_ingested')==(rejected>0),'full stream versus row census gate')
    return proof,ordinal,strict
def summarize(db):
    out={}
    for acc,n in db.execute('select accession,source_proposals from source order by accession'):
        r={'source_proposals':n,'split_records':db.execute('select coalesce(sum(split_n),0) from ballot where accession=?',(acc,)).fetchone()[0],'gate_counts':{},'metric_counts':{},'identifier_counts':{},'first_rejected_rows':[]}
        for col in ('gate','metric','identifier'):
            r[{'gate':'gate_counts','metric':'metric_counts','identifier':'identifier_counts'}[col]]=dict(db.execute('select '+col+',count(*) from ballot where accession=? group by '+col,(acc,)))
        r['first_rejected_rows']=[list(x) for x in db.execute("select ordinal,gate_error,metric,metric_error from ballot where accession=? and gate='reject' order by ordinal limit 20",(acc,))]
        h=hashlib.sha256();count=0
        for o,d,g,e,m,me,i,s,l,v in db.execute('select ordinal,content_sha256,gate,gate_error,metric,metric_error,identifier,split_n,literal,metrics from ballot where accession=? order by ordinal',(acc,)):
            count+=1;need(o==count,'source ordinal continuity')
            h.update(packed([o,d.hex(),g,e,m,me,i,s,sha(l.encode()),sha(v.encode())])+b'\n')
        need(count==n,'retained count')
        r['row_digest']=h.hexdigest();out[acc]=r
    return out
def build(work,out):
    start=time.monotonic();work.mkdir(parents=True);out.mkdir(parents=True)
    a=pin['archive'];ap=work/'archive.gz'
    fetch('https://raw.githubusercontent.com/cstrohwork/aibank/'+pin['current_main']+'/CapitalSignal/data/history/archive_state.json.gz',ap,a['bytes'],blob=a['git_blob'])
    with gzip.open(ap,'rb') as f:raw=f.read(350_000_001)
    need(len(raw)<=350_000_000,'archive bound');archive=decode(raw);del raw
    pins={s['accession']:s for s in pin['sources']};rows={k:archive[k] for k in pins}
    npx=[r for r in archive.values() if r.get('form') in ('N-PX','N-PX/A') and str(r.get('filing_date','')).startswith('2026')]
    quarter=collections.Counter((1+(int(r['filing_date'][5:7])-1)//3,r['form']) for r in npx)
    report={'scope':pin['scope'],'main':pin['current_main'],'archive':{'all_metadata':len(archive),'calendar':len(npx),'calendar_pinned':sum(r.get('status')=='archived' and bool(re.fullmatch('[0-9a-f]{64}',str(r.get('sha256')))) and type(r.get('raw_bytes')) is int and r['raw_bytes']>0 for r in npx),'sha256':hashpath(ap),'git_blob':a['git_blob'],'calendar_quarter_form':[[q,f,n] for (q,f),n in sorted(quarter.items())]},'sources':{},'assets':{},'errors':[],'sec_requests':0,'admission':False};del archive,npx
    db=sqlite3.connect(out/'review.sqlite')
    db.executescript('''pragma foreign_keys=on;
    create table source(accession text primary key,raw_sha256 text not null,source_proposals integer not null);
    create table ballot(accession text not null references source(accession),ordinal integer not null,content_sha256 blob not null check(length(content_sha256)=32),gate text not null,gate_error text,metric text not null,metric_error text,identifier text not null,split_n integer not null,literal text not null,metrics text not null,primary key(accession,ordinal)) without rowid;''')
    assets={s['asset'] for s in pins.values()};need(len(pins)==6 and len(assets)==3 and sum(pin['assets'][k]['size'] for k in assets)<=400_000_000,'source bounds')
    for name in sorted(assets):
        a=pin['assets'][name];path=work/name;fetch(a['url'],path,a['size'],digest=a['sha256'])
        with tarfile.open(path,'r:') as t:
            members=collections.defaultdict(list)
            for m in t.getmembers():members[m.name].append(m)
            need(len(members['MANIFEST.json'])==1 and members['MANIFEST.json'][0].size<=4_000_000,'manifest bound')
            mf=decode(t.extractfile(members['MANIFEST.json'][0]).read());need(isinstance(mf,list) and 0<len(mf)<=10000,'manifest type')
            report['assets'][name]={'sha256':hashpath(path),'bytes':path.stat().st_size,'manifest_sha256':sha(packed(mf)),'manifest_rows':len(mf),'id':a['id']}
            for k,s in sorted(pins.items()):
                if s['asset']!=name:continue
                r=rows[k];need(r['sha256']==s['raw_sha256'] and r['raw_bytes']==s['raw_bytes'] and r['cik']==s['cik'] and r['form']==s['form'] and r['filing_date']==s['filed'] and r['raw_file']==s['member'] and r['source']==s['source'] and r['release_asset_sha256']==a['sha256'] and r['release_asset_url']==a['url'],'current archive pin mismatch')
                need([x for x in mf if x.get('accession')==k]==[{'accession':k,'member':s['member'],'sha256':s['raw_sha256'],'source':s['source']}],'exact manifest member')
                m=members[s['member']];need(len(m)==1 and m[0].isfile() and m[0].size==r['archive_bytes'] and 0<m[0].size<=35_000_000,'member bound')
                with db:
                    db.execute('insert into source values(?,?,?)',(k,s['raw_sha256'],pin['expected_counts'][k]))
                    proof,n,strict=scan(t.extractfile(m[0]).read(),r,db)
                report['sources'][k]={'pin':s,'proof':proof,'strict_stream':strict}
                print('NPX_STRICT_SOURCE '+json.dumps({'accession':k,'ordinal':n,'strict':strict}),flush=True)
        path.unlink()
    need(db.execute('pragma integrity_check').fetchone()==('ok',) and not db.execute('pragma foreign_key_check').fetchall(),'native integrity/FK')
    report['result']=summarize(db);db.close();report['seconds']=round(time.monotonic()-start,3)
    need(sum(v['source_proposals'] for v in report['result'].values())==358141,'exact prior source count')
    (out/'report.json').write_bytes(packed(report)+b'\n')
    m={p.name:{'bytes':p.stat().st_size,'sha256':hashpath(p)} for p in sorted(out.iterdir())};(out/'manifest.json').write_bytes(packed(m)+b'\n')
    print('NPX_STRICT_SUMMARY '+json.dumps({'manifest':m,'archive':report['archive'],'result':report['result'],'seconds':report['seconds']},sort_keys=True),flush=True)
def verify(out):
    m=decode((out/'manifest.json').read_bytes())
    for n,p in m.items():need((out/n).stat().st_size==p['bytes'] and hashpath(out/n)==p['sha256'],'artifact checksum')
    r=decode((out/'report.json').read_bytes());db=sqlite3.connect((out/'review.sqlite').resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
    need(db.execute('pragma integrity_check').fetchone()==('ok',) and not db.execute('pragma foreign_key_check').fetchall(),'persisted integrity/FK')
    need(summarize(db)==r['result'] and sum(v['source_proposals'] for v in r['result'].values())==358141,'retained exact census')
    print('NPX_STRICT_PERSISTED '+json.dumps({'manifest':m,'counts':{k:{j:v[j] for j in ('source_proposals','split_records','gate_counts','metric_counts','identifier_counts','row_digest')} for k,v in r['result'].items()}},sort_keys=True),flush=True)
if __name__=='__main__':
    if sys.argv[1]=='build':build(pathlib.Path(sys.argv[2]),pathlib.Path(sys.argv[3]))
    else:verify(pathlib.Path(sys.argv[2]))
