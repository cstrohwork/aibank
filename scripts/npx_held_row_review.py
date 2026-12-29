#!/usr/bin/env python3
"""Bounded original-source review sidecar. Never writes a canonical N-PX database.

Every row from an existing held accession remains held, including rows that
pass the strict proposal gate. Preserve source ordinals, raw field strings,
source scoped topics/series/manager tokens and the exact strict errors. Never
infer non-voted or eligible shares or compute rates for this isolated sidecar.
"""
import argparse,collections,contextlib,gzip,hashlib,json,pathlib,re,sqlite3,tarfile,xml.etree.ElementTree as ET
import npx_voting as v
from npx_manager_reference_review import proposed_manager_references

MAX_RAW=15_000_000
MAX_TOTAL_RAW=60_000_000
MAX_TAR=200_000_000
MAX_TOTAL_TAR=260_000_000
ARCHIVE_GIT='2dad121e5f3ad0c252db1fdd50edcf9908cf4e4f'
LEDGER_SHA='a757e05fda37863f9e53919f848c05004d0fdfd22d6426eab4957f075882bb60'
SCHEMA='''PRAGMA foreign_keys=ON;
CREATE TABLE review_filings(accession TEXT PRIMARY KEY, cik TEXT NOT NULL, filer_name TEXT NOT NULL, form TEXT NOT NULL,
 filing_date TEXT NOT NULL, source_url TEXT NOT NULL, raw_sha256 TEXT NOT NULL, source_asset_sha256 TEXT NOT NULL,
 source_report_period TEXT NOT NULL, source_report_type TEXT NOT NULL, source_amendment_type TEXT,
 strict_error TEXT NOT NULL, source_rows INTEGER NOT NULL, admission INTEGER NOT NULL DEFAULT 0 CHECK(admission=0));
CREATE TABLE review_rows(accession TEXT NOT NULL REFERENCES review_filings(accession),source_ordinal INTEGER NOT NULL,
 issuer_name TEXT,cusip TEXT,isin TEXT,meeting_date_as_filed TEXT,description TEXT,shares_voted_as_filed TEXT,shares_on_loan_as_filed TEXT,
 raw_fields TEXT NOT NULL,row_gate TEXT NOT NULL CHECK(row_gate IN ('strict_row_pass','strict_row_rejected','placeholder')),row_error TEXT,
 metric_diagnostic TEXT,source_subtree_sha256 TEXT NOT NULL,admission INTEGER NOT NULL DEFAULT 0 CHECK(admission=0),
 PRIMARY KEY(accession,source_ordinal),CHECK((row_gate='strict_row_rejected')=(row_error IS NOT NULL)));
CREATE TABLE review_splits(accession TEXT NOT NULL,source_ordinal INTEGER NOT NULL,split_ordinal INTEGER NOT NULL,raw_fields TEXT NOT NULL,
 PRIMARY KEY(accession,source_ordinal,split_ordinal),FOREIGN KEY(accession,source_ordinal) REFERENCES review_rows(accession,source_ordinal));
CREATE TABLE review_topics(accession TEXT NOT NULL,source_ordinal INTEGER NOT NULL,topic TEXT NOT NULL,
 PRIMARY KEY(accession,source_ordinal,topic),FOREIGN KEY(accession,source_ordinal) REFERENCES review_rows(accession,source_ordinal));
CREATE TABLE review_series(accession TEXT NOT NULL,source_ordinal INTEGER NOT NULL,series TEXT NOT NULL,
 PRIMARY KEY(accession,source_ordinal,series),FOREIGN KEY(accession,source_ordinal) REFERENCES review_rows(accession,source_ordinal));
CREATE TABLE review_manager_tokens(accession TEXT NOT NULL,source_ordinal INTEGER NOT NULL,token TEXT NOT NULL,
 PRIMARY KEY(accession,source_ordinal,token),FOREIGN KEY(accession,source_ordinal) REFERENCES review_rows(accession,source_ordinal));
CREATE INDEX review_cusip ON review_rows(cusip,accession,source_ordinal);
CREATE INDEX review_cik_period ON review_filings(cik,source_report_period,accession);
CREATE INDEX review_topic ON review_topics(topic,accession,source_ordinal);
'''
def sha(b):return hashlib.sha256(b).hexdigest()
def canon(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False)
def tag(x):return v.local(x.tag)
def pin_file(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def get_header(raw,key):
    h=re.findall(rb'<SEC-HEADER>.*?</SEC-HEADER>',raw,re.S|re.I)
    if len(h)!=1:raise ValueError('missing or multiple SEC headers')
    values=set(re.findall(rb'(?mi)^\s*'+re.escape(key.encode())+rb':\s*([^\r\n]+?)\s*$',h[0]));
    if len(values)!=1:raise ValueError('missing or ambiguous header '+key)
    return next(iter(values)).decode().strip()

def validate_identity(raw,c,record,identity_receipt=None):
    if (get_header(raw,'ACCESSION NUMBER'),get_header(raw,'CONFORMED SUBMISSION TYPE'),v.parse_date(get_header(raw,'FILED AS OF DATE')))!=(record['accession'],record['form'],record['filing_date']):raise ValueError('source header identity mismatch')
    period=v.parse_date(get_header(raw,'CONFORMED PERIOD OF REPORT'))
    fields=(v.one(c,'submissionType'),v.one(c,'cik'),v.parse_date(v.one(c,'periodOfReport')),v.one(c,'reportType'),v.one(c,'amendmentType'))
    header_cik=get_header(raw,'CENTRAL INDEX KEY')
    cover_cik=fields[1]
    # Treat only unsigned, nonzero, <=10 digit CIK text as an identity.
    # Source-specific leading-zero representation is not a different filer;
    # require explicit SEC header and archive exact agreement first.
    if (not re.fullmatch(r'[0-9]{10}',record['cik']) or header_cik!=record['cik']
        or not cover_cik or not re.fullmatch(r'[0-9]{1,10}',cover_cik)
        or int(cover_cik)==0 or cover_cik.zfill(10)!=record['cik']
        or not period or fields[0]!=record['form'] or fields[2]!=period or not fields[3]):
        raise ValueError('source cover identity mismatch')
    if identity_receipt is not None:
        identity_receipt.update({'sec_header_cik':header_cik,'cover_cik_as_filed':cover_cik,
                                 'archive_cik':record['cik'],'leading_zero_normalized':cover_cik!=header_cik})

    return fields[2:]

def source_rows(raw,record,identity_receipt=None):
    """Reconstruct source-only cover and every XML proxy table, no admission."""
    if len(raw)>MAX_RAW or sha(raw)!=record['sha256']:raise ValueError('original size/hash mismatch')
    docs=re.findall(rb'<XML>\s*(.*?)\s*</XML>',raw,re.S|re.I)
    if len(docs)!=len(re.findall(rb'<XML>',raw,re.I)) or not docs or any(re.search(rb'<!DOCTYPE|<!ENTITY',d,re.I) for d in docs):raise ValueError('unsafe or incomplete XML')
    roots=[ET.fromstring(d) for d in docs];covers=[x for x in roots if tag(x)=='edgarSubmission']
    if len(covers)!=1:raise ValueError('missing or multiple cover')
    fields=validate_identity(raw,covers[0],record,identity_receipt)
    rows=[x for root in roots if tag(root)=='proxyVoteTable' for x in root if tag(x)=='proxyTable']
    if not rows or 'NOTICE' in fields[1].upper():raise ValueError('expected non-notice source ballots')
    return fields,rows

def row_review(node,ordinal):
    fields=v.direct(node);splits=[v.direct(x) for x in node.iter() if tag(x)=='voteRecord']
    error=metric=None
    try:
        val=v.proposal(node,ordinal)
        gate='placeholder' if val is None else 'strict_row_pass'
    except ValueError as e:
        gate='strict_row_rejected';error=str(e)
    # Classification diagnostic only. In particular numeric mismatches never
    # get trusted_voted; no participation/against/alignment rates stored here.
    try:
        metric=v.vote_metrics(fields.get('sharesVoted'),fields.get('sharesOnLoan'),splits)['status']
    except ValueError:metric='invalid_source_quantity'
    return fields,splits,gate,error,metric

def raw_by_accession(t,record):
    matches=[m for m in t.getmembers() if m.name.endswith(record['raw_file'])]
    if len(matches)!=1 or not matches[0].isfile() or matches[0].size!=record['archive_bytes']:raise ValueError('archive member mismatch')
    with t.extractfile(matches[0]) as f:
        with gzip.GzipFile(fileobj=f) as z:raw=z.read(MAX_RAW+1)
    if len(raw)!=record['raw_bytes'] or sha(raw)!=record['sha256']:raise ValueError('archive raw mismatch')
    return raw

def verified_prior_attempts(state,held,prior_review,prior_review_sha):
    """Prior hold cohort must be exact, distinct, source-backed and never admitted."""
    attempted=set()
    if (prior_review is None)!=(prior_review_sha is None):
        raise ValueError('prior review and exact SHA256 required together')
    if prior_review is not None:
        assert pin_file(prior_review)==prior_review_sha
        prior=json.loads(prior_review.read_bytes())
        assert prior['filing_ledger_sequence_sha256']==LEDGER_SHA
        assert prior['canonical_rows_added']==prior['annual_rows_added']==0
        attempted={r['accession'] for r in prior['records']}
        assert len(attempted)==prior['selected_held_accessions'] and attempted<=set(held)
        for r in prior['records']:
            src=state[r['accession']]
            assert src['sha256']==r['source_sha256']==held[r['accession']]['source_raw_sha256']
            assert src['source']==r['source_url']
    return attempted

def verified_prior_cohorts(state,held,prior_reviews,prior_review_shas):
    """Bind all prior cohorts; do not silently deduplicate overlap."""
    if len(prior_reviews)!=len(prior_review_shas):
        raise ValueError('each prior receipt requires exact SHA256')
    attempted=set()
    for path,pin in zip(prior_reviews,prior_review_shas):
        seen=verified_prior_attempts(state,held,path,pin)
        if attempted & seen:
            raise ValueError('overlapping prior cohorts')
        attempted.update(seen)
    return attempted

def bounded_original_selection(eligible,budget=MAX_TOTAL_RAW,max_original=MAX_RAW):
    """Q3 first, then smaller retained original within quarter priority.
    Select whole originals. Retain explicitly deferred identities and sizes.
    This is source-row review only, never partial canonical admission.
    """
    if not 0<budget<=MAX_TOTAL_RAW:raise ValueError('invalid raw budget')
    selected=[];deferred=[];used=0
    def key(pair):
        src,_=pair
        q=(int(src['filing_date'][5:7])-1)//3+1
        return (0 if q==3 else q,src['raw_bytes'],src['accession'])
    for src,r in sorted(eligible,key=key):
        n=src['raw_bytes']
        if n<=0 or n>max_original:raise ValueError('per-original budget invalid')
        if used+n>budget:
            deferred.append({'accession':src['accession'],'raw_bytes':n,'reason':'whole original exceeds remaining total raw budget'})
        else:
            selected.append((src,r));used+=n
    return selected,deferred

@contextlib.contextmanager
def original_review(t,src,r,identity,max_original,directory,stream,exact_held_accession=None):
    a=src['accession']
    if stream:
        from npx_held_stream_source import verified_original,document_stream
        with verified_original(t,src,max_original,directory,exact_held_accession) as spool:
            try:v.parse_stream(spool,lambda ordinal,row:None)
            except ValueError as e:assert str(e)==r['source_error'],(a,str(e),r['source_error'])
            else:raise AssertionError('held original now unexpectedly parsed')
            spool.seek(0)
            with document_stream(spool,validate_identity,src,identity) as review:yield review
    else:
        raw=raw_by_accession(t,src);cover,nodes=source_rows(raw,src,identity)
        try:v.parse(raw)
        except ValueError as e:assert str(e)==r['source_error'],(a,str(e),r['source_error'])
        else:raise AssertionError('held original now unexpectedly parsed')
        yield cover,nodes

def run(archive,ledger,asset_paths,output,receipt,archive_git=ARCHIVE_GIT,prior_review=None,prior_review_sha=None,additional_reviews=(),additional_review_shas=(),stream_max_original=None,baseline_hc_only=False,exact_held_accession=None):
    from npx_held_stream_source import MAX_STREAM_ORIGINAL,HC_ACCESSION,HC_RAW_BYTES,HC_ASSET_SHA,baseline_hc_source,EXACT_HELD_PINS,exact_held_source
    if exact_held_accession is not None:
        if baseline_hc_only or stream_max_original is not None or exact_held_accession not in EXACT_HELD_PINS:
            raise ValueError('specific exact held resource pin required, no override')
        stream_max_original=EXACT_HELD_PINS[exact_held_accession][1]
    if baseline_hc_only:
        if stream_max_original is not None:raise ValueError('HC exact bound must not be overridden')
        stream_max_original=HC_RAW_BYTES
    max_original=MAX_RAW if stream_max_original is None else stream_max_original
    if not baseline_hc_only and exact_held_accession is None and not MAX_RAW<=max_original<=MAX_STREAM_ORIGINAL:raise ValueError('invalid stream original bound')
    if not __debug__:raise RuntimeError('assertions required')
    if output.exists() or receipt.exists():raise FileExistsError('new isolated output required')
    b=archive.read_bytes();assert hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()==archive_git
    state=json.loads(gzip.decompress(b));ledger_rows=json.loads(ledger.read_bytes());assert sha(json.dumps(ledger_rows,sort_keys=True,separators=(',',':')).encode())==LEDGER_SHA
    held={r['accession']:r for r in ledger_rows if r['source_error']};assert len(held)==419
    if (prior_review is None)!=(prior_review_sha is None):
        raise ValueError('prior review and exact SHA256 required together')
    prior_reviews=([prior_review] if prior_review is not None else [])+list(additional_reviews)
    prior_review_shas=([prior_review_sha] if prior_review_sha is not None else [])+list(additional_review_shas)
    attempted=verified_prior_cohorts(state,held,prior_reviews,prior_review_shas)
    if sum(path.stat().st_size for path in asset_paths)>MAX_TOTAL_TAR:raise ValueError('total tar size cap')
    assets={}
    for path in asset_paths:
        if path.stat().st_size>MAX_TAR:raise ValueError('tar size cap')
        h=pin_file(path);assert h not in assets;assets[h]=path
    if baseline_hc_only and (set(assets)!={HC_ASSET_SHA} or HC_ACCESSION in attempted or not baseline_hc_source(state.get(HC_ACCESSION,{}))):
        raise ValueError('HC exact source/asset required and not previously reviewed')
    if exact_held_accession is not None:
        a=exact_held_accession
        if a not in held or a in attempted or not exact_held_source(state.get(a,{}),a) or set(assets)!={EXACT_HELD_PINS[a][2]}:
            raise ValueError('exact held source/asset required and not previously reviewed')
    eligible=[];skipped=[]
    for a,r in sorted(held.items()):
        if baseline_hc_only and a!=HC_ACCESSION:continue
        if exact_held_accession is not None and a!=exact_held_accession:continue
        if a in attempted:continue
        src=state.get(a)
        if not src or src.get('release_asset_sha256') not in assets:continue
        if src['raw_bytes']>max_original:skipped.append({'accession':a,'raw_bytes':src['raw_bytes'],'reason':'per-original review bound'});continue
        assert (src['sha256'],src['source'],src['cik'],src['form'],src['filing_date'])==(r['source_raw_sha256'],r['source_url'],r['reporting_investor_id'][4:],r['form'],r['filing_date'])
        assert r['parse_state'] is None and r['report_period'] is None and r['as_filed_proposals'] is None and r['annual_proposals'] is None
        eligible.append((src,r))
    if baseline_hc_only:
        assert len(eligible)==1 and baseline_hc_source(eligible[0][0])
    elif exact_held_accession is not None:
        assert len(eligible)==1 and exact_held_source(eligible[0][0],exact_held_accession) and eligible[0][0]['raw_bytes']<=MAX_TOTAL_RAW
    else:
        eligible,deferred=bounded_original_selection(eligible,max_original=max_original)
        skipped+=deferred
        assert eligible and sum(s['raw_bytes'] for s,_ in eligible)<=MAX_TOTAL_RAW
    tmp=output.with_name(output.name+'.partial');assert not tmp.exists();db=sqlite3.connect(tmp);db.executescript(SCHEMA)
    records=[]; totals=collections.Counter();metrics=collections.Counter();errors=collections.Counter();periods=collections.Counter()
    try:
        for source_hash,path in assets.items():
            with tarfile.open(path,'r:') as t:
                for src,r in (x for x in eligible if x[0]['release_asset_sha256']==source_hash):
                    a=src['accession'];identity={}
                    with original_review(t,src,r,identity,max_original,output.parent,stream_max_original is not None,exact_held_accession) as (cover,nodes):
                        period,kind,amend=cover;periods[period]+=1
                        db.execute('INSERT INTO review_filings VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,0)',(a,src['cik'],src['name'],src['form'],src['filing_date'],src['source'],src['sha256'],source_hash,period,kind,amend,r['source_error'],0))
                        counts=collections.Counter();source_digest=hashlib.sha256();first=None;nrows=0
                        for i,node in enumerate(nodes,1):
                            nrows=i
                            f,splits,gate,err,metric=row_review(node,i);counts[gate]+=1;metrics[str(metric)]+=1
                            if err is not None:
                                if first is None:first=err
                                errors['split_mismatch' if err.startswith('split shares do not reconcile') else 'other_strict_row_error']+=1
                            subtree=sha(ET.tostring(node,encoding='utf-8')) # serialized subtree, not raw byte slice
                            topics=sorted(set(v.values(node,'categoryType')));series=sorted(set(v.values(node,'voteSeries')));mgr=proposed_manager_references(node)
                            expected=(a,i,f.get('issuerName'),f.get('cusip'),f.get('isin'),f.get('meetingDate'),f.get('voteDescription'),f.get('sharesVoted'),f.get('sharesOnLoan'),canon(f),gate,err,metric,subtree,0)
                            db.execute('INSERT INTO review_rows VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',expected)
                            db.executemany('INSERT INTO review_splits VALUES(?,?,?,?)',[(a,i,j,canon(s)) for j,s in enumerate(splits,1)])
                            for table,vals in [('review_topics',topics),('review_series',series),('review_manager_tokens',mgr)]:db.executemany('INSERT INTO '+table+' VALUES(?,?,?)',[(a,i,x) for x in vals])
                            counts['splits']+=len(splits);counts['topics']+=len(topics);counts['series']+=len(series);counts['scoped_manager_tokens']+=len(mgr)
                            source_digest.update((canon([expected,splits,topics,series,mgr])+'\n').encode())
                        assert first==r['source_error'],(a,first,r['source_error'])
                        assert nrows>0 and counts['strict_row_pass']+counts['strict_row_rejected']+counts['placeholder']==nrows
                        db.execute('UPDATE review_filings SET source_rows=? WHERE accession=?',(nrows,a))
                        totals.update(counts);source_counts=dict(counts)
                        records.append({'accession':a,'cik':src['cik'],'filer_name':src['name'],'form':src['form'],'source_url':src['source'],'source_sha256':src['sha256'],'asset_sha256':source_hash,'source_bytes':src['raw_bytes'],'filing_date':src['filing_date'],'source_report_period':period,'source_report_type':kind,'source_identity_witness':identity,'amendment_type':amend,'strict_first_error':first,'source_rows':nrows,'counts':source_counts,'ordered_source_row_sha256':source_digest.hexdigest(),'admitted':0})
                        db.commit()
        assert len(records)==len(eligible)
        assert db.execute('PRAGMA integrity_check').fetchone()==('ok',) and not db.execute('PRAGMA foreign_key_check').fetchall()
        db.close();tmp.rename(output)
    except BaseException:
        db.close();tmp.unlink(missing_ok=True);raise
    # Independent SQLite readback: reconstruct each complete source-derived
    # ordered digest from persisted rows/splits/tags, check exact ordinals and
    # cover disposition, never rely on insert loop counts alone.
    readback=sqlite3.connect('file:'+str(output.resolve())+'?mode=ro',uri=True);readback.row_factory=sqlite3.Row
    assert readback.execute('PRAGMA integrity_check').fetchone()[0]=='ok' and not readback.execute('PRAGMA foreign_key_check').fetchall()
    for rec in records:
        a=rec['accession'];rs=readback.execute('SELECT * FROM review_rows WHERE accession=? ORDER BY source_ordinal',(a,)).fetchall();assert len(rs)==rec['source_rows'];digest=hashlib.sha256()
        for i,row in enumerate(rs,1):
            assert row['source_ordinal']==i and row['admission']==0
            splits=[json.loads(x[0]) for x in readback.execute('SELECT raw_fields FROM review_splits WHERE accession=? AND source_ordinal=? ORDER BY split_ordinal',(a,i))]
            related=[[x[0] for x in readback.execute(f'SELECT {col} FROM {table} WHERE accession=? AND source_ordinal=? ORDER BY {col}',(a,i))] for table,col in [('review_topics','topic'),('review_series','series'),('review_manager_tokens','token')]]
            digest.update((canon([list(row),splits,*related])+'\n').encode())
        assert digest.hexdigest()==rec['ordered_source_row_sha256']
        f=readback.execute('SELECT admission,strict_error,source_report_period,source_rows FROM review_filings WHERE accession=?',(a,)).fetchone();assert tuple(f)==(0,rec['strict_first_error'],rec['source_report_period'],rec['source_rows'])
    table_counts={table:readback.execute('SELECT count(*) FROM '+table).fetchone()[0] for table in ['review_filings','review_rows','review_splits','review_topics','review_series','review_manager_tokens']}
    assert table_counts['review_rows']==sum(rec['source_rows'] for rec in records)
    assert table_counts['review_splits']==totals['splits']
    assert readback.execute('SELECT sum(admission) FROM review_rows').fetchone()[0]==0
    query_examples={}
    for symbol,cusip in [('NVDA','67066G104'),('KDP','49271V100')]:
        query_examples[symbol]={'cusip':cusip,'held_source_rows':readback.execute('SELECT count(*) FROM review_rows WHERE cusip=?',(cusip,)).fetchone()[0],'strict_row_pass_only':readback.execute("SELECT count(*) FROM review_rows WHERE cusip=? AND row_gate='strict_row_pass'",(cusip,)).fetchone()[0], 'admitted':0}
    readback.close()
    result={'scope':'Isolated source-review SQLite only. All existing accession and row admission holds preserved. Not canonical as-filed or annual data.','main_archive_git':archive_git,'prior_review_sha256':prior_review_sha,'prior_review_sha256s':prior_review_shas,'stream_original_bound_bytes':stream_max_original,'exact_baseline_hc_only':baseline_hc_only,'exact_held_accession':exact_held_accession,'previously_reviewed_accessions':len(attempted),'combined_distinct_reviewed_accessions':len(attempted)+len(records),'still_unreviewed_accessions':419-len(attempted)-len(records),'main_archive_sha256':sha(b),'filing_ledger_sequence_sha256':LEDGER_SHA,'global_held_accessions_unchanged':419,'selected_held_accessions':len(records),'not_in_this_sidecar':419-len(records),'skipped_asset_bound':skipped,'retained_asset_pins':[{'sha256':h,'bytes':p.stat().st_size} for h,p in assets.items()],'source_raw_total_bytes':sum(r['source_bytes'] for r in records),'table_counts':table_counts,'row_gate_counts':dict(totals),'metric_status_diagnostic_counts':dict(metrics),'strict_error_family_counts':dict(errors),'verified_source_reporting_period_counts':dict(periods),'select_issuer_exact_cusip_review_counts':query_examples,'sqlite_bytes':output.stat().st_size,'sqlite_sha256':pin_file(output),'readback_exact_all_ordered_source_rows':True,'integrity_and_foreign_keys':'pass','canonical_rows_added':0,'annual_rows_added':0,'records':sorted(records,key=lambda x:x['accession'])}
    receipt.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='records'},indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--archive',required=True,type=pathlib.Path);p.add_argument('--ledger',required=True,type=pathlib.Path);p.add_argument('--asset',action='append',required=True,type=pathlib.Path);p.add_argument('--output',required=True,type=pathlib.Path);p.add_argument('--receipt',required=True,type=pathlib.Path);p.add_argument('--archive-git',default=ARCHIVE_GIT);p.add_argument('--prior-review',type=pathlib.Path);p.add_argument('--prior-review-sha');p.add_argument('--additional-review',action='append',type=pathlib.Path,default=[]);p.add_argument('--additional-review-sha',action='append',default=[]);p.add_argument('--stream-max-original-bytes',type=int);p.add_argument('--baseline-hc-only',action='store_true');p.add_argument('--exact-held-accession');a=p.parse_args();run(a.archive,a.ledger,a.asset,a.output,a.receipt,a.archive_git,a.prior_review,a.prior_review_sha,a.additional_review,a.additional_review_sha,a.stream_max_original_bytes,a.baseline_hc_only,a.exact_held_accession)
