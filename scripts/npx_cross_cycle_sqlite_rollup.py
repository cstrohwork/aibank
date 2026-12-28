"""Combine completed cross-cycle and previously verified series review evidence.
A review queue, never a canonical selection list; no annual or hosted changes.
"""
import argparse,collections,gzip,json,pathlib
from npx_cross_cycle_review import CURRENT,LEDGER,calendar
from npx_series_sqlite_parity import fsha,sha,canon,TABLE_KEYS

def rollup(review_path,previous,archive,archive_receipt,ledger_path,receipts):
    review=json.loads(review_path.read_bytes());old=json.loads(previous.read_bytes());proof=json.loads(archive_receipt.read_bytes())
    assert proof['archive_sha256']==fsha(archive) and proof['calendar_rows_exact'] and proof['catalogue_pins_exact']
    state=calendar(json.loads(gzip.decompress(archive.read_bytes())));assert len(state)==12274
    ledger=json.loads(ledger_path.read_bytes());assert sha(canon(ledger).encode())==LEDGER;led={x['accession']:x for x in ledger}
    assert old['annual_rows_added']==review['annual_rows_added']==0
    expected={g['cik']:g for g in review['groups'] if g['decision']['future_review_eligible']}
    assert len(expected)==review['future_review_groups']
    results={};pins=[];parts=set()
    for pp in receipts:
        r=json.loads(pp.read_bytes());part=r['partition']
        assert part not in parts and r['annual_rows_added']==0 and r['review_sha256']==fsha(review_path) and r['latest_archive_sha256']==fsha(archive)
        parts.add(part);pins.append({k:r[k] for k in ['partition','manifest_sha256','gzip_sha256','database_sha256','gzip_bytes','database_bytes']}|{'receipt_sha256':fsha(pp)})
        assert sum(g['review_candidate_rows'] for g in r['groups'])==r['review_candidate_rows'] and sum(g['historical_rows_held'] for g in r['groups'])==r['historical_rows_held']
        for g in r['groups']:
            cik=g['cik'];assert cik in expected and cik not in results and int(cik[4:])%64==part
            wanted=expected[cik];assert g['review_candidate_rows']==wanted['decision']['candidate_rows'] and g['historical_rows_held']==wanted['decision']['historical_source_rows']
            fs={f['accession']:f for f in wanted['filings']};assert set(fs)=={f['accession'] for f in g['filings']} and len(fs)==len(g['filings'])
            for f in g['filings']:
                a=f['accession'];wf=fs[a];tc=f['table_counts'];lr=led[a]
                assert (f['source_url'],f['source_sha256'],f['period'],f['form'],tc['proposals'])==(wf['source_url'],wf['source_raw_sha256'],wf['period'],wf['form'],wf['ballots'])
                assert tc['proposals']==f['independent_xml_counts']['proposal_rows']==tc['proposal_vote_metrics']==sum(f['metric_statuses'].values())==lr['as_filed_proposals']
                assert tc['vote_splits']==tc['vote_split_classifications']==f['independent_xml_counts']['split_rows']
                assert tc['vote_eligibility']==tc['ingestion_errors']==f['annual_rows']==lr['annual_proposals']==0 and set(f['table_row_sha256'])==set(TABLE_KEYS)
                assert state[a]['sha256']==wf['source_raw_sha256'] and state[a]['source']==wf['source_url']
            results[cik]=g
    assert set(results)==set(expected) and parts=={int(c[4:])%64 for c in expected}
    previous_rows=old['review_allowlist'];old_keys={f['accession'] for f in previous_rows}; assert len(old_keys)==len(previous_rows)==old['candidate_filings_and_notices']
    for f in previous_rows:
        a=f['accession'];assert f['canonical_admission'] is False and f['report_period']==CURRENT
        assert state[a]['sha256']==f['raw_sha256'] and state[a]['source']==f['source_url']
        assert led[a]['annual_proposals']==0 and led[a]['as_filed_proposals']==f['as_filed_proposals']
    assert sum(f['as_filed_proposals'] for f in previous_rows)==old['candidate_proposal_rows']
    new=[];historical=[];statuses=collections.Counter();issuer=collections.Counter()
    for cik,g in results.items():
        assert cik not in {f['cik'] for f in previous_rows}
        for f in g['filings']:
            assert f['accession'] not in old_keys
            entry=dict(accession=f['accession'],cik=cik,report_period=f['period'],form=f['form'],source_url=f['source_url'],raw_sha256=f['source_sha256'],as_filed_proposals=f['table_counts']['proposals'],raw_table_digests=f['table_row_sha256'],canonical_admission=False)
            if f['period']==CURRENT:
                new.append(entry|{'review_status':'cross_cycle_current_original_source_and_sql_parity_verified_pending_independent_release_approval'})
                statuses.update(f['metric_statuses']);issuer.update(f['issuer_rows'])
            else:historical.append(entry|{'review_status':'historical_restatement_remains_held_no_selection'})
    current=sum(f['as_filed_proposals'] for f in new);assert current==review['future_review_rows']
    return {'scope':'Review queue only: not canonical admission, new coverage, or hosted release. No current eligibility or class allocation inferred.','latest_archive_sha256':fsha(archive),'prior_series_rollup_sha256':fsha(previous),'cross_cycle_review_sha256':fsha(review_path),'partition_receipts':pins,'cross_cycle_groups':len(results),'cross_cycle_current_rows':current,'cross_cycle_historical_rows_held':sum(x['as_filed_proposals'] for x in historical),'cross_cycle_current_metrics':dict(statuses),'cross_cycle_current_issuer_rows':dict(issuer),'cross_cycle_source_filing_count':len(new)+len(historical),'disjoint_prior_groups':old['candidate_groups'],'disjoint_prior_rows':old['candidate_proposal_rows'],'total_review_groups':len(results)+old['candidate_groups'],'total_current_review_rows':current+old['candidate_proposal_rows'],'annual_rows_added':0,'review_only_current_entries':[dict(f,review_basis='previous_disjoint_series_proof') for f in previous_rows]+new,'historical_held_entries':historical,'required_next_gate':'Independent Core QA approval of exact per-accession policy and candidate rebuild plus full source, coverage, performance, rollback and hosted acceptance; no gate changed here.'}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('review_path','previous','archive','archive_receipt','ledger_path','output'):p.add_argument('--'+n.replace('_','-'),type=pathlib.Path,required=True)
    p.add_argument('--receipt',dest='receipts',action='append',type=pathlib.Path,required=True)
    a=vars(p.parse_args());out=a.pop('output')
    if not __debug__:raise RuntimeError('assertions required')
    if out.exists():raise FileExistsError(out)
    result=rollup(**a);out.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ('review_only_current_entries','historical_held_entries')},indent=2))
