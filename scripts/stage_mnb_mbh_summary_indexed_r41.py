#!/usr/bin/env python3
"""Offline indexed official-source witness, separate from failed raw parser.
No network/API access. All rows manual-verified source-only and quarantined.
"""
import argparse, json, tempfile
from pathlib import Path
import recover_mnb_mbh_summary_r41 as r
from international_ownership_stage import finalized_bundle, stable_id
base=r.base
SOURCE='mnb_mbh_indexed_issuer_summary_direct_shareholders'
def validate(f):
    # Fail closed for any different source, facts, date, or acquired bytes.
    assert f['record_id']==r.KEY and f['attachment_id']=='944231'
    assert f['raw_pdf_sha256']==f['previous_raw_pdf_sha256']==r.PDF_SHA and f['raw_pdf_bytes']==r.PDF_BYTES
    assert f['raw_metadata_sha256']==r.PREVIOUS_METADATA_SHA
    assert f['raw_text_parser_verified'] is False and f['raw_acquisition_receipt']['staged']==[]
    assert f['raw_acquisition_receipt']['failed'][0]['raw_pdf_sha256']==r.PDF_SHA
    assert f['raw_acquisition_receipt']['failed'][0]['raw_metadata_sha256']==r.PREVIOUS_METADATA_SHA
    assert f['portfolio_as_of_date']==r.prev.ASOF and f['source_document_publication_date']=='2026-10-30'
    assert f['reported_issuer_lei']==r.prev.LEI and f['issuer_registry_id']==base.REG
    assert [x['reported_holder_name'] for x in f['reported_rows']]==list(r.prev.NAMES)
    assert tuple((x['reported_shares'],x['reported_ownership_pct'],x['reported_voting_pct']) for x in f['reported_rows'])==r.prev.WITNESS
    assert tuple((x['reported_indirect_actor'],x['reported_indirect_influence_pct'],x['reported_direct_holder']) for x in f['indirect_entity_relationships'])==r.prev.RELATIONS
    assert all(x['nonadditive'] and x['canonical_parent_id'] is None for x in f['indirect_entity_relationships'])
    assert [{k:v for k,v in x.items() if k!='reported_shares'} for x in f['reported_rows']]==f['prior_monthly']['reported_rows']
    assert f['prior_monthly']['portfolio_as_of_date']==f['portfolio_as_of_date'] and f['prior_monthly']['raw_pdf_sha256']==r.OLD_MONTHLY_PDF_SHA
    assert f['incremental_distinct_holder_asof_groups']==0
    assert all(f[k] is None for k in ('original_public_filing_date','latest_position_specific_amendment_date','trade_date','native_currency'))
def stage(f,root):
    validate(f);payload=base.enc(f);sid=stable_id('source',SOURCE,f['record_id'],f['raw_pdf_sha256'],f['raw_metadata_sha256'])
    doc=dict(source_document_id=sid,source=SOURCE,jurisdiction='HU',source_url=f['source_url'],source_record_id=f['record_id'],source_sha256=base.sha(payload),raw_source_sha256=f['raw_pdf_sha256'],raw_source_bytes=f['raw_pdf_bytes'],raw_metadata_sha256=f['raw_metadata_sha256'],raw_metadata_bytes=f['raw_metadata_bytes'],source_payload_kind=f['source_payload_kind'],source_validation_method=f['source_validation_method'],raw_text_parser_verified=False,raw_acquisition_artifact_id=f['raw_acquisition_artifact_id'],
      attribution='MBH Bank issuer summary via MNB OAM; accurate transformed manual facts, no raw PDF or natural-person details',license_url=base.HOME,license_status='conditional attributed accurate factual extraction; transformations disclosed; no framing or third-party raw material',frequency='issuer_debt_final_terms_summary_asof_snapshot',coverage_type=f['threshold_scope'],source_document_publication_date=f['source_document_publication_date'],portfolio_as_of_date=f['portfolio_as_of_date'],original_public_filing_date=None,latest_position_specific_amendment_date=None,retrieved_at=f['retrieved_at'],source_vintage_available_from=f['source_vintage_available_from'],source_named_rows=7,source_row_denominator=7,reported_indirect_entity_relationships=f['indirect_entity_relationships'],natural_person_rows_excluded=True,incremental_distinct_holder_asof_groups=0)
    secid=stable_id('reported-issuer-equity-unresolved',SOURCE,f['issuer_registry_id'])
    sec=dict(security_id=secid,reported_issuer_name=f['reported_issuer_name'],reported_issuer_registry_id=f['issuer_registry_id'],reported_issuer_lei=f['reported_issuer_lei'],identifier_observation_basis='official indexed source, raw parser unverified',reported_isin=None,reported_share_class=f['reported_share_class'],canonical_security_id=None,source_document_id=sid,resolution_status='literal ordinary class; raw parser unverified; bond ISIN forbidden')
    es=[];ps=[];qs=[]
    for i,x in enumerate(f['reported_rows'],1):
        eid=stable_id('source-reported-holder',sid,x['reported_holder_name']);pid=stable_id('position-observation',sid,eid,secid)
        es.append(dict(entity_id=eid,reported_name=x['reported_holder_name'],source_document_id=sid,entity_type='issuer_reported_direct_legal_holder_not_beneficial',canonical_entity_id=None,ultimate_parent_id=None))
        ps.append(dict(position_id=pid,source_document_id=sid,source_record_id=f['record_id']+':'+str(i),source=SOURCE,holder_observation_id=eid,reported_holder_name=x['reported_holder_name'],security_id=secid,reported_issuer_name=f['reported_issuer_name'],reported_issuer_lei=f['reported_issuer_lei'],reported_isin=None,reported_share_class=f['reported_share_class'],ultimate_parent_id=None,parent_rollup_status='not_verified',shares=x['reported_shares'],ownership_percentage=x['reported_ownership_pct'],reported_voting_pct=x['reported_voting_pct'],ownership_denominator_shares=None,portfolio_as_of_date=f['portfolio_as_of_date'],original_public_filing_date=None,latest_position_specific_amendment_date=None,trade_date=None,source_document_publication_date=f['source_document_publication_date'],source_vintage_available_from=f['source_vintage_available_from'],market_value=None,native_currency=None,frequency=doc['frequency'],coverage_type=doc['coverage_type'],raw_text_parser_verified=False,aggregation_eligibility='withheld_indexed_fact_only_same_asof_overlap_not_beneficial'))
        qs.append(dict(source_document_id=sid,position_id=pid,reason='raw_text_parser_unverified_and_same_date_direct_holder_class_overlap_not_beneficial'))
    for x in f['indirect_entity_relationships']:qs.append(dict(source_document_id=sid,reason='indirect_influence_not_direct_or_verified_parent_nonadditive',reported_indirect_actor=x['reported_indirect_actor'],reported_direct_holder=x['reported_direct_holder']))
    b=finalized_bundle(root,SOURCE,payload,'.json',doc,ps,es,[sec],qs,f['retrieved_at'])
    m=json.loads((b/'manifest.json').read_text())
    for name,v in m['files'].items():
        x=(b/name).read_bytes();assert base.sha(x)==v['sha256'] and len(x)==v['bytes'];assert v['rows'] is None or len(x.splitlines())==v['rows']
    return dict(bundle=str(b.relative_to(root)),manifest_sha256=base.sha((b/'manifest.json').read_bytes()),counts=m['counts'])
def batch(witness,root):
    f=json.loads(witness.read_text());root.mkdir(parents=True,exist_ok=True);x=stage(f,root/'staged')
    with tempfile.TemporaryDirectory() as td:
        t=Path(td);assert x==stage(f,t)
        b=root/'staged'/x['bundle'];assert all(n.read_bytes()==(t/x['bundle']/n.name).read_bytes() for n in b.iterdir())
    rec=dict(**x,source_requests=0,source_documents=1,position_observations=7,quarantine_entries=10,indirect_relationship_candidates=3,incremental_distinct_holder_asof_groups=0,canonical_eligible=0,raw_text_parser_verified=False,raw_payload_redistributed=False,source_validation_method=f['source_validation_method'],raw_acquisition_artifact_id=f['raw_acquisition_artifact_id'],raw_pdf_sha256=f['raw_pdf_sha256'],witness_file_sha256=base.sha(witness.read_bytes()),portfolio_as_of_date=f['portfolio_as_of_date'],source_document_publication_date=f['source_document_publication_date'])
    (root/'receipt.json').write_bytes(base.enc(rec));return rec
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('witness',type=Path);p.add_argument('output',type=Path);a=p.parse_args();print(json.dumps(batch(a.witness,a.output)))
