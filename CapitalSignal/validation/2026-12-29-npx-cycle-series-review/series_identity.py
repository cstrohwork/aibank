"""Source-literal identifier diagnostics from exact evidence SQL, not security mapping."""
import collections,hashlib,json,pathlib,re,sqlite3
P=pathlib.Path;run=P(__file__).resolve().parent

def isin_valid(value):
    if not value or re.fullmatch(r'[A-Z]{2}[A-Z0-9]{9}[0-9]',value) is None:return False
    digits=''.join(str(int(c,36)) for c in value)
    total=0
    for i,c in enumerate(reversed(digits)):
        a=int(c)*(1+i%2);total+=a//10+a%10
    return total%10==0

def main():
    p=run/'series-evidence.sqlite';pin=json.loads((run/'series-evidence.json').read_bytes());assert hashlib.sha256(p.read_bytes()).hexdigest()==pin['sqlite_sha256'];c=sqlite3.connect(p.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
    count=collections.Counter();tokens=collections.defaultdict(set);prefix=collections.defaultdict(collections.Counter);raw_checked=0
    metrics={(a,o):m for a,o,m in c.execute('select accession,ordinal,status from evidence_proposal_vote_metrics')}; decisions=dict(c.execute('select accession,decision from scope'))
    for a,o,cusip,isin,security,raw in c.execute('select accession,ordinal,cusip,isin,security_id,raw_fields from evidence_proposals'):
        g=decisions[a];m=metrics[a,o]
        d=json.loads(raw);assert d.get('cusip')==cusip and d.get('isin')==isin;raw_checked+=1
        if security is not None:kind='existing_cusip_key';tokens[g,kind].add(security)
        elif isin_valid(isin):
            kind='missing_reported_cusip_valid_isin_literal' if not cusip else 'unkeyed_reported_cusip_valid_isin_literal';tokens[g,kind].add(isin);prefix[g][isin[:2]]+=1
        else:kind='no_existing_key_missing_or_invalid_isin_literal'
        count[g,kind,m]+=1
    assert raw_checked==69511 and sum(count.values())==raw_checked
    summary={'scope':'Literal checksum validation of exact source SQL, not identity verification or attribution; no new mapping or admission. Prefix is ISIN issuing jurisdiction, not issuer domicile.','raw_identifier_rows_compared':raw_checked,'breakdown_by_metric_status':[[*k,v] for k,v in sorted(count.items())],'distinct_literal_keys_within_each_scope':[[*k,len(v)] for k,v in sorted(tokens.items())],'valid_isin_prefix_counts_for_unkeyed_rows':{k:dict(v) for k,v in prefix.items()},'distinct_existing_cusip_keys_all_selected_scope':c.execute('select count(distinct security_id) from evidence_proposals').fetchone()[0],'source_eligibility_rows':c.execute('select count(*) from evidence_vote_eligibility').fetchone()[0],'new_admissions':0}
    (run/'series-identity.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps({k:v for k,v in summary.items() if k not in ('valid_isin_prefix_counts_for_unkeyed_rows',)},indent=2))
if __name__=='__main__':main()
