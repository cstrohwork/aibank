#!/usr/bin/env python3
"""Separate decimal oracle for actual noncanonical candidate readback.
Uses raw literal source fields whose XML and SQLite parity was already verified;
does not import or call production classification/metric functions.
"""
import argparse,collections,decimal,hashlib,json,math,pathlib,sqlite3
from contextlib import closing
from decimal import Decimal as D
CAST={'FOR','AGAINST','ABSTAIN','WITHHOLD','ONE_YEAR','TWO_YEARS','THREE_YEARS'}
FREQ={'ONE_YEAR','TWO_YEARS','THREE_YEARS'}
NAMES={'FOR':'FOR','AGAINST':'AGAINST','ABSTAIN':'ABSTAIN','WITHHOLD':'WITHHOLD',
       '1 YEAR':'ONE_YEAR','ONE YEAR':'ONE_YEAR','2 YEARS':'TWO_YEARS','TWO YEARS':'TWO_YEARS',
       '3 YEARS':'THREE_YEARS','THREE YEARS':'THREE_YEARS','NO VOTE':'NOT_VOTED','NOT VOTED':'NOT_VOTED','DID NOT VOTE':'NOT_VOTED'}
def amount(x):
    if not x or x.upper() in ('N/A','NA','NONE'):return None
    n=D(x);assert n.is_finite() and n>=0;return n

def oracle(parent,splits):
    voted=amount(parent.get('sharesVoted'));loaned=amount(parent.get('sharesOnLoan'));detail=[]
    for raw in splits:
        n=amount(raw.get('sharesVoted'));c=NAMES.get(' '.join(raw.get('howVoted','').upper().split()),'UNRESOLVED')
        if c=='NOT_VOTED' and n!=0:c='UNRESOLVED'
        detail.append((c,n,raw.get('managementRecommendation','').strip().upper()))
    complete=bool(detail) and all(n is not None for c,n,m in detail)
    summed=sum((n for c,n,m in detail),D(0)) if complete else None
    cast=sum((n for c,n,m in detail if n is not None and c in CAST),D(0))
    ambiguous=any(c=='UNRESOLVED' and n!=0 for c,n,m in detail)
    if voted is None:status='missing_reported_total'
    elif complete and summed!=voted:status='numeric_mismatch'
    elif voted==0 and (not detail or (complete and summed==0)):status='zero_voted'
    elif not complete:status='missing_vote_detail'
    elif ambiguous or cast!=voted:status='unresolved_direction'
    else:status='reconciled'
    trusted=voted if status in ('zero_voted','reconciled') else None
    explicit=any(c=='NOT_VOTED' for c,n,m in detail) if trusted is not None else None
    # Only reconciled positive cast shares. Frequency choice is not binary
    # proposal opposition; manager alignment is explicitly source-reported.
    rates=[None]*12
    if status=='reconciled' and voted>0:
        freq=any(c in FREQ for c,n,m in detail)
        against=sum((n for c,n,m in detail if c=='AGAINST'),D(0))
        ma=sum((n for c,n,m in detail if c in CAST and m=='AGAINST'),D(0))
        mf=sum((n for c,n,m in detail if c in CAST and m=='FOR'),D(0))
        mn=sum((n for c,n,m in detail if c in CAST and m=='NONE'),D(0))
        mu=sum((n for c,n,m in detail if c in CAST and m not in ('FOR','AGAINST','NONE')),D(0))
        rates=[voted,None if freq else voted,None if freq else against,ma,mf,ma+mf,mn,mu,None if freq else against/voted,ma/(ma+mf) if ma+mf else None,mf/(ma+mf) if ma+mf else None,(ma+mf)/voted]
    return status,trusted,explicit,loaned,[c for c,n,m in detail],rates

def fsha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def run(dbpath,receiptpath,output):
    assert not output.exists()
    r=json.loads(receiptpath.read_bytes());assert fsha(dbpath)==r['candidate_sqlite_sha256'] and r['canonical_rows_added']==0
    fields='reconciled_cast_shares,proposal_opposition_denominator,against_proposal_shares,against_management_shares,aligned_management_shares,management_alignment_denominator,no_recommendation_shares,unknown_management_shares,against_proposal_rate,against_management_rate,management_alignment_rate,management_alignment_coverage'
    counts=collections.Counter();directions=collections.Counter();rate_coverage=collections.Counter();split_count=0;comparisons=0
    with closing(sqlite3.connect(dbpath.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)) as db:
        splits=collections.defaultdict(list)
        for a,o,p,raw,c in db.execute('SELECT s.accession,s.ordinal,s.split_ordinal,s.raw_fields,c.classification FROM vote_splits s JOIN vote_split_classifications c USING(accession,ordinal,split_ordinal) ORDER BY s.accession,s.ordinal,s.split_ordinal'):
            splits[a,o].append((p,json.loads(raw),c))
        actual={(a,o):v for a,o,*v in db.execute('SELECT accession,ordinal,'+fields+' FROM review_candidate_opposition')}
        for a,o,raw,st,tr,ex,loan,eligible,nv,part,nonvote in db.execute('SELECT accession,ordinal,raw_fields,reconciliation_status,trusted_voted,explicit_no_vote,shares_loaned,eligible_shares,eligible_not_voted,participation_rate,eligible_non_vote_rate FROM review_candidate_participation'):
            ss=splits[a,o];assert [i for i,_,_ in ss]==list(range(1,len(ss)+1))
            status,trusted,explicit,loaned,classes,rates=oracle(json.loads(raw),[x for _,x,_ in ss])
            assert (status,trusted,explicit,loaned)==(st,amount(tr),ex,amount(loan)),(a,o,status,st,trusted,tr,explicit,ex)
            assert classes==[c for _,_,c in ss] and (eligible,nv,part,nonvote)==(None,)*4
            counts[status]+=1;directions.update(classes);split_count+=len(ss);comparisons+=8+len(ss)
            for field,x,y in zip(fields.split(','),rates,actual.pop((a,o))):
                assert (y is None if x is None else y is not None and math.isclose(float(x),y,rel_tol=1e-10,abs_tol=1e-10)),(a,o,field,str(x),y)
                if x is not None:rate_coverage[field]+=1
                comparisons+=1
        assert not actual and sum(counts.values())==r['candidate_only_proposals']
        assert db.execute('SELECT count(*) FROM annual_votes').fetchone()==(0,)
    result={'scope':'Independent Decimal oracle versus actual source-replayed local candidate SQL; no authority or canonical admission. All rates based on cast shares/source alignment only; no eligible denominators.','candidate_sqlite_sha256':fsha(dbpath),'candidate_receipt_sha256':fsha(receiptpath),'proposal_rows':sum(counts.values()),'split_rows':split_count,'field_comparisons':comparisons,'reconciliation_status':dict(counts),'classifications':dict(directions),'nonnull_opposition_fields':dict(rate_coverage),'eligible_denominators':0,'canonical_rows_added':0}
    output.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('dbpath','receiptpath','output'):p.add_argument('--'+n,type=pathlib.Path,required=True)
    if not __debug__:raise RuntimeError('assertions required')
    run(**vars(p.parse_args()))
