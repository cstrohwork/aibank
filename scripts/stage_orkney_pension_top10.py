#!/usr/bin/env python3
"""Council-published annual top-ten direct equity valuations; not full fund ownership."""
import argparse, datetime as dt, json, re, subprocess, tempfile
from decimal import Decimal
from pathlib import Path
from international_ownership_stage import StageError, finalized_bundle, iso_timestamp, sha256_bytes, stable_id

SOURCE='orkney_islands_council_pension_top10'
URL='https://www.orkney.gov.uk/uploads/documents/Council-and-democracy/Finance/OIC_Pension_Fund_Annual_Report_and_Accounts_-_2025-2026.pdf'
INDEX='https://www.orkney.gov.uk/council-and-democracy/finances/budgets-and-accounting'
POLICY='https://www.orkney.gov.uk/council-and-democracy/policies-and-strategy/policies'
LICENCE='https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/'
ATTRIBUTION='Contains public sector information from Orkney Islands Council, licensed under the Open Government Licence v3.0; transformed factual extract of the council management commentary only.'
FUND='Orkney Islands Council Pension Fund'
ASOF='2026-03-31'
MAX_BYTES=4*1024*1024
RECORD='annual-report-2025-2026-final-pdf-page-9'
# Independent original PDF visual verification; the parser must extract, not synthesize.
EXPECTED=[('NVIDIA','14.9'),('TSMC ADR','14.3'),('Alphabet Inc Class C','9.1'),('Amazon.com','7.9'),('Microsoft','7.9'),('Meta Platforms Inc','7.3'),('Tencent','7.0'),('Samsung Electronics','6.0'),('Martin Marietta Materials','6.0'),('Royalty Pharma','6.0')]
def encode(x):return (json.dumps(x,sort_keys=True,ensure_ascii=False)+'\n').encode()
def parse_text(cover,table):
    cover=' '.join(cover.split())
    if 'Annual Report and Accounts of the Orkney Islands Council Pension Fund 2025/2026' not in cover or 'Draft Annual Report' in cover:
        raise StageError('not final pinned report title')
    start='The top 10 direct equity holdings within the Fund at 31 March 2026 were:'
    end='Investment Performance'
    if table.count(start)!=1 or table.count(end)!=1:
        raise StageError('missing or ambiguous dated source table')
    middle=table.split(start,1)[1].split(end,1)[0]
    header,sep,rows=middle.partition('£m')
    if not sep or 'Company' not in header or 'Market' not in header or 'Value of' not in header or 'Holding' not in header:
        raise StageError('missing reported GBP million market valuation header')
    parsed=[]
    for l in rows.splitlines():
        l=l.strip()
        if not l:continue
        m=re.fullmatch(r'(.+?)\s{2,}(\d+\.\d)',l)
        if not m:raise StageError('unrecognized top ten source row')
        parsed.append((' '.join(m[1].split()),m[2]))
    if parsed!=EXPECTED:
        raise StageError('source table count, names or literal values differ from independent original PDF check')
    return parsed
def pdf_facts(raw,retrieved):
    if not 0<len(raw)<=MAX_BYTES or not raw.startswith(b'%PDF-'):raise StageError('original PDF shape/budget')
    with tempfile.TemporaryDirectory() as td:
        pdf=Path(td)/'report.pdf';pdf.write_bytes(raw)
        def text(p):
            v=subprocess.run(['pdftotext','-f',str(p),'-l',str(p),'-layout',str(pdf),'-'],capture_output=True,timeout=25,check=True)
            return v.stdout.decode('utf-8','strict')
        rows=parse_text(text(1),text(9))
    return dict(source_record_id=RECORD,source_url=URL,source_pdf_sha256=sha256_bytes(raw),source_pdf_bytes=len(raw),retrieved_at=retrieved,source_report='final annual report and accounts 2025/2026',source_pdf_page=9,holder_name=FUND,portfolio_as_of_date=ASOF,source_document_publication_date=None,original_public_filing_date=None,latest_position_specific_amendment_date=None,trade_date=None,coverage_type='reported_top_10_direct_equity_holdings_not_full_portfolio',valuation_currency='GBP',source_value_unit='GBP_millions_displayed_one_decimal',rows=[dict(source_row=i,reported_security_name=n,reported_market_value_gbp_millions=v) for i,(n,v) in enumerate(rows,1)])
def stage(f,out):
    if f['source_url']!=URL or f['source_record_id']!=RECORD or f['portfolio_as_of_date']!=ASOF or f['holder_name']!=FUND or f['valuation_currency']!='GBP' or f['source_pdf_page']!=9 or not re.fullmatch(r'[0-9a-f]{64}',f['source_pdf_sha256']):raise StageError('factual checkpoint source identity mismatch')
    if [(r['reported_security_name'],r['reported_market_value_gbp_millions']) for r in f['rows']]!=EXPECTED or [r['source_row'] for r in f['rows']]!=list(range(1,11)):raise StageError('factual checkpoint source rows mismatch')
    if any(f[k] is not None for k in ('source_document_publication_date','original_public_filing_date','latest_position_specific_amendment_date','trade_date')):raise StageError('unverified publication/filing/amendment/trade chronology')
    payload=encode(f);digest=sha256_bytes(payload)
    source_id=stable_id('source',SOURCE,RECORD,f['source_pdf_sha256'],digest)
    holder=stable_id('entity-observation',SOURCE,FUND)
    retrieved=iso_timestamp(f['retrieved_at'],field='retrieved_at')
    document=dict(source_document_id=source_id,source=SOURCE,jurisdiction='GB',source_url=URL,source_index_url=INDEX,source_record_id=RECORD,raw_source_sha256=f['source_pdf_sha256'],raw_source_bytes=f['source_pdf_bytes'],source_sha256=digest,source_payload_kind='attributed_redacted_factual_extract',raw_pdf_redistributed=False,source_pdf_page=9,source_vintage_available_from=f['retrieved_at'],retrieved_at=retrieved,license_url=LICENCE,source_license_policy_url=POLICY,attribution=ATTRIBUTION,license_status='permitted_council_owned_factual_extract_OGL_v3_no_third_party_content',frequency='annual',coverage_type=f['coverage_type'],portfolio_as_of_date=ASOF,source_document_publication_date=None,original_public_filing_date=None,latest_position_specific_amendment_date=None,source_row_denominator=10,market_denominator=None)
    entities=[dict(entity_observation_id=holder,reported_name=FUND,entity_type='reported_pension_fund',canonical_entity_id=None,ultimate_parent_id=None,source_document_id=source_id)]
    secs=[];pos=[];qs=[]
    for row in f['rows']:
        name=row['reported_security_name'];n=row['source_row'];value=row['reported_market_value_gbp_millions']
        sec=stable_id('security-observation',SOURCE,source_id,n,name)
        pid=stable_id('position',source_id,sec,n)
        secs.append(dict(security_id=sec,reported_security_name=name,reported_isin=None,canonical_security_id=None,reported_share_class_or_adr_name_only=name if 'Class C' in name or 'ADR' in name else None,source_document_id=source_id))
        pos.append(dict(position_id=pid,source_document_id=source_id,source=SOURCE,frequency='annual',holder_observation_id=holder,reported_holder_name=FUND,holder_scope='pension_fund_not_manager',security_id=sec,reported_security_name=name,reported_isin=None,source_row=n,portfolio_as_of_date=ASOF,source_document_publication_date=None,original_public_filing_date=None,latest_position_specific_amendment_date=None,trade_date=None,shares=None,native_currency=None,valuation_currency='GBP',reported_market_value_gbp_millions=value,reported_market_value_gbp=format(Decimal(value)*Decimal(1000000),'.0f'),reported_value_precision_gbp=100000,market_value=None,ultimate_parent_id=None,ownership_denominator_shares=None,ownership_percentage=None,source_vintage_available_from=f['retrieved_at'],coverage_type=f['coverage_type'],aggregation_eligibility='withheld_75_missing_security_identifier_and_partial_scope'))
        qs.append(dict(source_document_id=source_id,position_id=pid,security_id=sec,reasons=['name_only_security_class_unverified','rounded_reporting_currency_valuation_not_share_count','partial_top_ten_not_fund_or_manager_rollup','original_and_amendment_lineage_unverified'],disposition='withhold_from_canonical_aggregation'))
    bundle=finalized_bundle(out,SOURCE,payload,'.json',document,pos,entities,secs,qs,retrieved)
    manifest=json.loads((bundle/'manifest.json').read_text())
    expected={'source.json':payload,'source_documents.jsonl':encode(document),'positions.jsonl':b''.join(map(encode,pos)),'entities.jsonl':encode(entities[0]),'securities.jsonl':b''.join(map(encode,secs)),'quarantine.jsonl':b''.join(map(encode,qs))}
    for n,raw in expected.items():
        if (bundle/n).read_bytes()!=raw or manifest['files'][n]['sha256']!=sha256_bytes(raw) or manifest['files'][n]['bytes']!=len(raw):raise StageError('immutable stage mismatch')
    return dict(source_record_id=RECORD,manifest_path=str((bundle/'manifest.json').relative_to(out)),manifest_sha256=sha256_bytes((bundle/'manifest.json').read_bytes()),counts=manifest['counts'],raw_source_sha256=f['source_pdf_sha256'],raw_source_bytes=f['source_pdf_bytes'],source_payload_sha256=digest)
def acquire(out):
    out.mkdir(parents=True,exist_ok=True);checkpoint=out/'receipt.json'
    if checkpoint.exists():
        receipt=json.loads(checkpoint.read_text())
        if receipt['canonical_eligible_rows']!=0:raise StageError('bad checkpoint')
        b=(out/'staged'/receipt['staged']['manifest_path']).parent;f=json.loads((b/'source.json').read_text())
        if stage(f,out/'staged')!=receipt['staged']:raise StageError('offline stage mismatch')
        return receipt
    if any(out.iterdir()):raise StageError('incomplete stage; no overwrite')
    start=dt.datetime.now(dt.timezone.utc)
    with tempfile.TemporaryDirectory() as td:
        pdf=Path(td)/'original.pdf'
        p=subprocess.run(['curl','--silent','--show-error','--max-time','60','--max-filesize',str(MAX_BYTES),'--write-out','%{http_code}','--output',str(pdf),URL],timeout=70,capture_output=True,text=True)
        if p.returncode or p.stdout.strip()!='200':raise StageError('source request failed; no alternate route')
        f=pdf_facts(pdf.read_bytes(),dt.datetime.now(dt.timezone.utc).isoformat())
    staged=stage(f,out/'staged')
    receipt=dict(source=SOURCE,selected_documents=1,source_requests=1,maximum_network_attempts=1,staged=staged,source_row_denominator=10,source_position_rows=10,quarantine_rows=10,market_denominator=None,coverage_type=f['coverage_type'],source_document_publication_date=None,portfolio_as_of_date=ASOF,source_vintage_available_from=f['retrieved_at'],canonical_eligible_rows=0,canonical_merge_performed=False,raw_payload_redistributed=False,started_at=start.isoformat(),completed_at=dt.datetime.now(dt.timezone.utc).isoformat(),literal_source_fields_crosschecked=20,source_value_total_gbp_millions=format(sum(Decimal(x[1]) for x in EXPECTED),'f'))
    checkpoint.write_bytes(encode(receipt));return receipt
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('output',type=Path);args=parser.parse_args();print(json.dumps(acquire(args.output),indent=2))
