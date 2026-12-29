"""Accession-pinned source-only review of explicit GAMCO, Teton and Keeley series amendments.
Never grants admission or establishes verified security/series master identity.
"""
import collections,decimal,hashlib,json,pathlib,sqlite3,sys
P=pathlib.Path
PAIRS={
 ('0002000324-26-003529','0002000324-26-004339'):('0000909504',4627,{'S000001064','S000001065','S000001066','S000001067','S000063160'}),
 ('0002000324-26-003538','0002000324-26-004344'):('0000796229',4591,{'S000001085','S000001084','S000001081','S000001080'}),
 ('0002000324-26-003544','0002000324-26-004343'):('0001324203',2411,{'S000018569','S000026907','S000034099'})
}
def examine(a,b,x,y,old,new):
    cik,n,declared=PAIRS[a,b];notes=y['explanation']
    assert x['accession']==a and y['accession']==b and x['cik']==y['cik']==cik
    assert x['form']=='N-PX' and y['form']=='N-PX/A' and x['date']=='2026-08-19' and y['date']=='2026-09-01'
    assert x['report_period']==y['report_period']=='2026-06-30' and x['report_type']==y['report_type']=='FUND VOTING REPORT'
    assert y['amendment_fields']==['Y','1','RESTATEMENT'] and not x['amendment_fields']
    assert len(notes)==1 and f'Accession Number {a}' in notes[0] and 'July 1, 2025 through June 30, 2026' in notes[0] and 'does not amend, update or change any other items' in notes[0]
    import re
    assert set(re.findall(r'S[0-9]{9}',notes[0]))==declared
    for scope in (x,y):
        for field in ('declared_series','header_series','sgml_series'):
            assert len(scope[field])==len(declared) and set(scope[field])==declared
        assert scope['ledger_annual_rows']==0 and not scope['physical_sql_reopened'] and not scope['numeric_conflicts']
    assert len(old)==len(new)==n
    exact=0;diff=[];used=collections.Counter();no_split=0
    for i,(u,v) in enumerate(zip(old,new),1):
        assert u[0]==v[0]==i and json.loads(u[3])==[]
        tokens=json.loads(v[3]);assert len(tokens)==1 and tokens[0] in declared
        used[tokens[0]]+=1
        assert u[4]==v[4] and u[5]==v[5]
        if json.loads(v[4])==[]:
            assert decimal.Decimal(json.loads(v[2])['sharesVoted'])==0;no_split+=1
        if u[1]==v[1]:exact+=1
        else:
            left,right=json.loads(u[2]),json.loads(v[2]);right.pop('voteSeries')
            diff.append({'ordinal':i,'changed_direct_fields':{k:[left.get(k),right.get(k)] for k in left.keys()|right.keys() if left.get(k)!=right.get(k)},'old_payload_sha256':hashlib.sha256(u[1].encode()).hexdigest(),'new_payload_sha256':hashlib.sha256(v[1].encode()).hexdigest()})
    return {'original':a,'restatement':b,'source_exact_nonseries_rows':exact,'source_nonseries_discrepancies':diff,'as_filed_successor_rows':n,'source_series_counts':dict(used),'declared_but_no_ballot_series':sorted(declared-used.keys()),'zero_vote_no_split_rows':no_split,'eligible_denominator':'unknown','identity_status':'as-filed source literal only','review_status':'series_enrichment_source_only' if not diff else 'nonseries_discrepancy_hold_entire_restatement','annual_admissions':0,'canonical_admissions':0}
def run(p):
    with sqlite3.connect(p.resolve().as_uri()+'?mode=ro&immutable=1',uri=True) as d:
        def scope(a):return json.loads(d.execute('select evidence_json from scope where accession=?',(a,)).fetchone()[0])
        def rows(a):return d.execute('select ordinal,non_series_payload,raw_json,series_json,splits_json,topics_json from ballot where accession=? order by ordinal',(a,)).fetchall()
        return [examine(a,b,scope(a),scope(b),rows(a),rows(b)) for a,b in PAIRS]
if __name__=='__main__':print(json.dumps(run(P(sys.argv[1])),indent=2,sort_keys=True))
