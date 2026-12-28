#!/usr/bin/env python3
"""Roll up exact series SQL parity into a fail-closed review-only allowlist.
No canonical or serving mutations. A reviewed accession is NOT an admitted one.
"""
import argparse,collections,hashlib,json,pathlib

def sha(b):return hashlib.sha256(b).hexdigest()
def rollup(review_path,receipt_paths):
    if not __debug__:raise RuntimeError('assertions required')
    review_bytes=review_path.read_bytes();review=json.loads(review_bytes);pin=sha(review_bytes)
    expected={g['cik']:g for g in review['groups'] if g['decision']['eligible_for_future_review']};assert expected
    received={};totals=collections.Counter();states=collections.Counter();issuers=collections.Counter();xml_counts=collections.Counter();parts=set();receipts=[]
    allowlist=[]
    for path in receipt_paths:
        b=path.read_bytes();p=json.loads(b);n=p['partition']
        assert n not in parts and p['review_sha256']==pin and p['annual_rows_added']==0
        assert p['current_archive_sha256']==review['main_archive_sha256']
        parts.add(n);receipts.append({'partition':n,'receipt_sha256':sha(b),'raw_asset_sha256':p['gzip_sha256'],'raw_database_sha256':p['database_sha256'],'manifest_sha256':p['manifest_sha256'],'compressed_bytes':p['gzip_bytes'],'database_bytes':p['database_bytes']})
        local=collections.Counter()
        for g in p['groups']:
            cik=g['cik'];assert cik not in received and cik in expected and int(cik[4:])%64==n
            source=expected[cik];sourcefilings={f['accession']:f for f in source['filings']};assert set(sourcefilings)=={f['accession'] for f in g['filings']} and len(sourcefilings)==len(g['filings'])
            by_group=0
            for f in g['filings']:
                a=f['accession'];s=sourcefilings[a];t=f['table_counts']
                assert f['source_sha256']==s['source_raw_sha256'] and f['source_url']==s['source_url'] and t['proposals']==s['ballots'] and f['annual_rows']==t['vote_eligibility']==t['ingestion_errors']==0
                assert f['table_row_sha256'].keys()==t.keys() and t['filings']==t['archive_inventory']==1
                assert t['proposal_vote_metrics']==t['proposals'] and t['vote_split_classifications']==t['vote_splits']
                local.update(t);states.update(f['metric_statuses']);issuers.update(f['issuer_rows']);xml_counts.update(f['independent_xml_counts']);by_group+=t['proposals']
                allowlist.append({'accession':a,'cik':cik,'report_period':s['period'],'report_type':s['report_type'],'raw_sha256':f['source_sha256'],'source_url':f['source_url'],'cover_series':s['cover_series'],'source_series_ordinal_sha256':s['source_series_ordinal_sha256'],'as_filed_proposals':t['proposals'],'raw_table_digests':f['table_row_sha256'],'review_status':'source_and_sql_parity_verified_pending_independent_release_approval','canonical_admission':False})
            assert by_group==g['review_candidate_rows']==source['decision']['candidate_rows']
            received[cik]=by_group
        assert dict(local)==p['exact_table_counts'] and local['proposals']==p['review_candidate_rows'];totals.update(local)
    assert set(received)==set(expected),'incomplete eligible group coverage'
    assert totals['proposals']==review['future_review_candidate_rows']==sum(states.values())==xml_counts['proposal_rows']
    assert totals['vote_splits']==xml_counts['split_rows'] and len(allowlist)==totals['filings']
    return {'scope':'Complete narrow source-series review allowlist, exact immutable SQLite lineage, review only. NOT a changed canonical gate, release or hosted coverage.','source_review_sha256':pin,'archive_sha256':review['main_archive_sha256'],'partitions':sorted(parts),'partition_receipts':sorted(receipts,key=lambda x:x['partition']),'total_compressed_asset_bytes':sum(x['compressed_bytes'] for x in receipts),'total_decompressed_database_bytes':sum(x['database_bytes'] for x in receipts),'independent_xml_counts':dict(xml_counts),'candidate_groups':len(received),'candidate_filings_and_notices':len(allowlist),'candidate_ballot_filings':sum(x['as_filed_proposals']>0 for x in allowlist),'candidate_proposal_rows':totals['proposals'],'candidate_metric_statuses':dict(states),'candidate_issuer_proposal_rows':dict(issuers),'exact_table_counts':dict(totals),'annual_rows_added':0,'required_next_gate':'Independent release QA and explicit reviewed policy/admission authorization; revalidate complete current roster and source/row pins before any canonical change; reject amendments/new/conflicting scope.','review_allowlist':sorted(allowlist,key=lambda x:(x['cik'],x['accession']))}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--review',type=pathlib.Path,required=True);p.add_argument('--receipt',type=pathlib.Path,action='append',required=True);p.add_argument('--output',type=pathlib.Path,required=True);a=p.parse_args()
    if a.output.exists():raise FileExistsError(a.output)
    result=rollup(a.review,a.receipt);a.output.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('review_allowlist','partition_receipts')},indent=2))
