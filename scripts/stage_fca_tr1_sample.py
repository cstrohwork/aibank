#!/usr/bin/env python3
"""Bounded public TR-1 corporate-notification sample. Redacted factual source,
not a portfolio or beneficial share register. Source as-of and RNS publication
are not inferred transaction, initial filing or amendment dates.
"""
import argparse, datetime as dt, hashlib, json, re, subprocess, tempfile, time
from collections import Counter
from decimal import Decimal, InvalidOperation
from html.parser import HTMLParser
from pathlib import Path
from international_ownership_stage import (StageError, FCA_SOURCE, parse_fca_tr1_html, VisibleTextParser,
    valid_isin, sha256_bytes, stable_id, finalized_bundle, iso_timestamp, parse_human_date)
ROOT='https://data.fca.org.uk/artefacts/NSM/RNS/'
TERMS='https://data.fca.org.uk/artefacts/NSM_Terms_of_Use.pdf'
AUP='https://data.fca.org.uk/artefacts/NSM_General_AUP.pdf'
HOME='https://data.fca.org.uk/#/nsm/nationalstoragemechanism'
MAX_BYTES=2*1024*1024
IDS=(
    'a31d39a6-27fe-4f4f-8c32-6ad92d7b5d96',
    'c94ba3cf-5ed5-490b-91e2-6ecaba6af633',
    '8c7e4cf0-836a-4824-af8f-1fb354ab470f',
    '8f5b1a84-8d05-4abc-abbd-055ebf91b361',
    '0cc3d5ed-34b4-463a-b31a-7cd2955ecdd9',
    '5211dba3-e360-4fbe-b375-494b59df0a42',
)
PRIOR_IDS=(
    '72320500-fb74-45c6-85c4-2dbe785d6b06',
    'cb4039ab-efff-4b69-83f7-d6da9ada47eb',
    'dd330bf1-4667-49b8-9e3d-fff36ac31a05',
    '44a6f568-0df5-4e0a-94b3-14df9bd768df',
    'd27275fd-7e9b-45b8-9e6d-c72cf7e27019',
    '36afb905-dcd5-40f0-ab81-924fc4163ecd',
    '7984019c-c0a7-4d8d-ad0c-2aecd5404aef',
    'ca5a9a4d-1a65-4ed8-8172-57ef89af2592',
    'd69036c4-0d8b-4553-b51a-e0f4a3f7a7ff',
    '19f3406e-f6ff-4a76-bf06-2e9c2b45a2e2',
    'e6f98783-c82a-4b3a-b73c-3ced620bb320',
    '7344bb3d-165b-4193-8a38-8b2d847a1b36',
    'b9588d4f-c00f-4252-bae4-ec7405b4e2f1',
    '7a4dc5ac-97b0-47eb-af3b-ffa4b88cb8a1',
    'ed8a7a83-37ca-4e1b-9aff-006c1da35616',
    'b307cf81-8fe5-4730-b92c-d5aac32fc61d',
    '06966094-1b20-4527-8415-14488ddb1372',
    '02b6ebfd-b223-4917-b1dd-19387ae28277',
    'd53e24ee-aa6f-4d78-b647-3b6e0a844bf6',
    'e0e9b218-5ede-4f19-b3dc-cfe1aa7c79fa',
    'e0e5abb6-782b-45cd-8aa4-d34ab5ee4c0a',
    'bf5c20cd-6e31-4e72-888d-3dee8157272c',
    'b6e848d8-2cd7-4ee4-b4bd-7114b5fab83a',
    'f8f1cf44-38f2-42a1-8f64-a077992ae5ab',
    '0d96ab0c-830f-4b56-a85e-d52b6b640603',
    '9d2b6e34-9252-4b7c-9d63-125aafb9cf2f',
    'b7b8b5a1-6d68-4c0b-94f1-baeeb569f332',
    '573ccdd4-647d-4d12-b3c2-67e0ae862768',
    '02dbd382-e736-47b6-8dff-c20a224e76dd',
    'cfab4f73-2cec-4f08-ae11-760d8d7b4a45',
    'fffaad35-f93f-4784-88b7-3f21131f0178',
    'd23d5859-2750-4d9f-9358-cc17674f2454',
    'f60521bc-9014-4893-8236-87b720c9a57f',
    '9e91301f-6142-4c86-93ff-1762ba7e43e7',
    'da81960f-a5bc-430a-9ae7-d8180ac42c29',
    '8259eea2-5406-4aba-9b8c-b29b2ac2ef7f',
    'e33a21d2-c685-47c2-b0ed-b21350a9d730',
    '28be70f5-db48-46c4-a4f5-7fdc2c96359c',
    'd2f73db5-ca30-49ac-b748-1cc9e32dcae5',
    'a8e9cd41-44f3-4445-a346-2b2452f8b200',
    'dd4347c2-8d69-4baa-afd7-9ab8d7631368',
    'f0dc02ab-4794-45b3-8a06-53401ca12f70',
    'b322fb15-c9bc-4116-9c93-5a9efa9e154f',
    '3fc073d7-22fe-4fbe-886a-f213df49e086',
    '173cca06-a504-4655-bc48-a65772e56cd3',
    '9a0f569b-2121-48e7-908f-5efffdc00354',
    'c86b822b-4766-4836-8b82-0b8568cfc884',
    'f30a379f-2873-41b9-a41f-a368dfcad2cf',
    '50027bfd-ac46-4790-bf2d-870eaf4c5eb0',
    '843eba5b-2cf2-4295-9720-fc5aac58244e',
    'fa150298-26e4-419d-a424-0af5de3c6239',
    '6c4bbd19-97c2-477d-9d60-f85e2508ea09',
    '70cf00f0-021a-4cd4-838c-19321756a67d',
    '01ba5711-e82c-4690-9161-22528316b4ca',
    'd4fe7a2c-7829-49e4-8abd-5d044a65cbdf',
)
assert len(IDS)==len(set(IDS))==6 and len(PRIOR_IDS)==len(set(PRIOR_IDS))==55 and not set(IDS)&set(PRIOR_IDS)
# Independent public search-index cross-check (corporate source factual cells only).
# These expected source values must not substitute for parsing live HTML.
INDEXED_EXPECTED={
    'a31d39a6-27fe-4f4f-8c32-6ad92d7b5d96':('2922T', 'GB00B4WFW713', '2026-09-01', '2026-09-02', '2026-09-03', '212113767', '9.010000',),
    'c94ba3cf-5ed5-490b-91e2-6ecaba6af633':('5137U', 'GB0007099541', '2026-09-10', '2026-09-11', '2026-09-14', '191972759', '7.680000',),
    '8c7e4cf0-836a-4824-af8f-1fb354ab470f':('9554S', 'GB00B019KW72', '2026-08-28', '2026-08-31', '2026-09-01', '193712749', '8.730000',),
    '8f5b1a84-8d05-4abc-abbd-055ebf91b361':('3764V', 'GB00B019KW72', '2026-09-16', '2026-09-17', '2026-09-18', '187284232', '8.440000',),
    '0cc3d5ed-34b4-463a-b31a-7cd2955ecdd9':('2271W', 'GB00B019KW72', '2026-09-22', '2026-09-23', '2026-09-24', '192930170', '8.680000',),
    '5211dba3-e360-4fbe-b375-494b59df0a42':('5121U', 'GB0009697037', '2026-09-09', '2026-09-10', '2026-09-11', '27862041', '5.650000',),
}
assert set(INDEXED_EXPECTED)==set(IDS)
# Cross-check additional component cells only where independently indexed.
INDEXED_COMPONENTS={
    'a31d39a6-27fe-4f4f-8c32-6ad92d7b5d96':{"section7_attached_pct":"6.860000","section7_instrument_pct":"2.150000","instrument_b2_rights":"28599826","instrument_b2_pct":"1.210000"},
    'c94ba3cf-5ed5-490b-91e2-6ecaba6af633':{"section7_attached_pct":"4.710000","section7_instrument_pct":"2.970000","attached_voting_rights":"117487042","attached_voting_pct":"4.710000","instrument_b1_rights":"63299793","instrument_b1_pct":"2.530000","instrument_b2_rights":"11185924","instrument_b2_pct":"0.440000"},
    '8c7e4cf0-836a-4824-af8f-1fb354ab470f':{"section7_attached_pct":"4.960000","section7_instrument_pct":"3.770000","attached_voting_rights":"109951413","attached_voting_pct":"4.960000","instrument_b1_rights":"37803490","instrument_b1_pct":"1.700000","instrument_b2_rights":"45957846","instrument_b2_pct":"2.070000"},
    '8f5b1a84-8d05-4abc-abbd-055ebf91b361':{"section7_attached_pct":"5.090000","section7_instrument_pct":"3.350000","attached_voting_rights":"112773136","attached_voting_pct":"5.090000","instrument_b1_rights":"33737147","instrument_b1_pct":"1.510000","instrument_b2_rights":"40773949","instrument_b2_pct":"1.840000"},
    '0cc3d5ed-34b4-463a-b31a-7cd2955ecdd9':{"section7_attached_pct":"4.880000","section7_instrument_pct":"3.800000","attached_voting_rights":"108237753","attached_voting_pct":"4.880000","instrument_b1_rights":"39529448","instrument_b1_pct":"1.770000","instrument_b2_rights":"45162969","instrument_b2_pct":"2.030000"},
    '5211dba3-e360-4fbe-b375-494b59df0a42':{"section7_attached_pct":"4.870000","section7_instrument_pct":"0.780000","attached_voting_rights":"23991628","attached_voting_pct":"4.870000","instrument_b1_rights":"2812646","instrument_b1_pct":"0.570000","instrument_b2_rights":"1057767","instrument_b2_pct":"0.210000"},
}
assert set(INDEXED_COMPONENTS)==set(IDS)
class Tables(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True);self.rows=[];self.row=None;self.cell=None
    def handle_starttag(self,tag,attrs):
        if tag=='tr':self.row=[]
        if tag in ('td','th') and self.row is not None:self.cell=[]
    def handle_data(self,data):
        if self.cell is not None:self.cell.append(data)
    def handle_endtag(self,tag):
        if tag in ('td','th') and self.cell is not None:
            self.row.append(' '.join(' '.join(self.cell).split()));self.cell=None
        if tag=='tr' and self.row is not None:self.rows.append(self.row);self.row=None

def num(s):
    s=s.strip().replace(',','').rstrip('%').strip()
    if not s:return None
    try:
        d=Decimal(s)
        if not d.is_finite() or d<0: raise InvalidOperation
        return d
    except InvalidOperation:raise StageError('invalid finite positive voting figure')
def serialized(d):return None if d is None else format(d,'f')
def exactly(rows, prefix):
    matching=[r for r in rows if r and r[0].startswith(prefix)]
    if len(matching)!=1:raise StageError('missing or ambiguous table section '+prefix)
    return matching[0]
def parsed_facts(raw,record_id,retrieved):
    if not (0<len(raw)<=MAX_BYTES and b'<html' in raw[:4096].lower() and re.fullmatch(r'[0-9a-f-]{36}',record_id)):
        raise StageError('source shape or budget')
    p=parse_fca_tr1_html(raw)
    if p['notifier_name']!='BlackRock, Inc.':raise StageError('only selected corporate notifier allowed; no personal holder')
    if not valid_isin(p['isin']):raise StageError('invalid reported ISIN')
    t=Tables();t.feed(raw.decode('utf-8','strict'))
    total=exactly(t.rows,'Resulting situation on the date')
    a=exactly(t.rows,'Sub Total 8.A')
    if len(total)!=5 or len(a)!=3:raise StageError('unexpected aggregate column shape')
    attached,pct_a=map(num,a[1:])
    pct7a,pct7b,pct7,total_rights=map(num,total[1:])
    if None in (attached,pct_a,pct7a,pct7b,pct7,total_rights):raise StageError('missing reported aggregate field')
    class_row=[r for r in t.rows if r and r[0]==p['isin']]
    if len(class_row)!=1 or len(class_row[0])!=5:raise StageError('ambiguous share-class table')
    direct,indirect,pct_direct,pct_indirect=map(num,class_row[0][1:])
    if direct is None and indirect is None:raise StageError('no source voting-right quantity')
    if sum(x for x in (direct,indirect) if x is not None)!=attached:raise StageError('share-class quantities do not reconcile subtotal')
    if sum(x for x in (pct_direct,pct_indirect) if x is not None)!=pct_a:raise StageError('share-class pct does not reconcile subtotal')
    sub={}
    for k in ('1','2'):
        b=exactly(t.rows,'Sub Total 8.B'+k)
        # Blank spacer cells are not numeric, but zero may appear explicitly.
        if len(b)<3:raise StageError('bad financial instrument subtotal shape')
        v=[num(x) for x in b[1:] if x.strip()]
        if len(v)==0:sub[k]=(None,None)
        elif len(v)==2:sub[k]=tuple(v)
        else:raise StageError('ambiguous financial instrument subtotal')
    # Validate independent table extraction against common TR-1 parser.
    expect={'attached_voting_rights':attached,'attached_voting_pct':pct_a,'total_voting_pct':pct7,'total_voting_rights':total_rights}
    for k,value in expect.items():
        if Decimal(p[k])!=value:raise StageError('independent table discrepancy')
    if any(x is not None and x!=x.to_integral_value() for x in (attached,total_rights,direct,indirect,sub['1'][0],sub['2'][0])):
        raise StageError('noninteger voting rights')
    v=VisibleTextParser();v.feed(raw.decode()); rn=[x for x in v.values[:12] if x.startswith('RNS Number')]
    if len(rn)!=1:raise StageError('ambiguous public RNS identifier')
    document_date=p['document_publication_date']; threshold=p['portfolio_as_of_date']; notification=p['issuer_notified_date']
    if not threshold<=notification<=document_date<=retrieved[:10]:raise StageError('source date chronology error')
    # A blank field is unknown, not zero. Residuals only where all components known.
    rsum=attached+sub['1'][0]+sub['2'][0] if sub['1'][0] is not None and sub['2'][0] is not None else None
    psum=sub['1'][1]+sub['2'][1] if sub['1'][1] is not None and sub['2'][1] is not None else None
    flags=['threshold_rights_not_verified_ordinary_shares','original_and_amendment_lineage_unverified','corporate_notifier_not_verified_ultimate_parent']
    if rsum is None:flags.append('instrument_subtotal_missing_not_zero')
    elif rsum!=total_rights:flags.append('reported_total_rights_vs_component_residual_preserved')
    if psum is None:flags.append('instrument_pct_subtotal_missing_not_zero')
    elif abs(psum-pct7b)>Decimal('.02'):flags.append('reported_instruments_pct_residual_preserved')
    if abs(pct7a-pct_a)>Decimal('.02') or abs(pct7a+pct7b-pct7)>Decimal('.02'):flags.append('reported_total_pct_residual_preserved')
    return dict(record_id=record_id,source_url=ROOT+record_id+'.html',source_html_sha256=sha256_bytes(raw),source_html_bytes=len(raw),
                retrieved_at=retrieved,rns_number=rn[0].split(':',1)[1].strip(),reported_issuer_name=p['issuer_name'],
                reported_notifier_name=p['notifier_name'],reported_isin=p['isin'],threshold_crossing_date=threshold,
                issuer_notified_date=notification,source_document_publication_date=document_date,
                original_public_filing_date=None,latest_position_specific_amendment_date=None,portfolio_as_of_date=None,trade_date=None,
                direct_voting_rights=serialized(direct),indirect_voting_rights=serialized(indirect),
                direct_voting_pct=serialized(pct_direct),indirect_voting_pct=serialized(pct_indirect),
                attached_voting_rights=serialized(attached),attached_voting_pct=serialized(pct_a),
                section7_attached_pct=serialized(pct7a),section7_instrument_pct=serialized(pct7b),total_voting_pct=serialized(pct7),
                total_voting_rights=serialized(total_rights),instrument_b1_rights=serialized(sub['1'][0]),instrument_b1_pct=serialized(sub['1'][1]),
                instrument_b2_rights=serialized(sub['2'][0]),instrument_b2_pct=serialized(sub['2'][1]),
                rights_component_sum=serialized(rsum),rights_component_minus_total=serialized(rsum-total_rights if rsum is not None else None),
                instrument_pct_component_minus_section7=serialized(psum-pct7b if psum is not None else None),
                section7_attached_plus_instrument_minus_total_pct=serialized(pct7a+pct7b-pct7),quarantine_reasons=flags)
def encode(obj):return (json.dumps(obj,sort_keys=True,ensure_ascii=False)+'\n').encode()
def stage(f,output):
    f=dict(f); payload=encode(f); digest=sha256_bytes(payload)
    retrieved=iso_timestamp(f['retrieved_at'],field='retrieved_at')
    sid=stable_id('source',FCA_SOURCE,f['record_id'],f['source_html_sha256'],digest)
    entity=stable_id('entity-observation',FCA_SOURCE,f['reported_notifier_name'])
    sec='isin:'+f['reported_isin'];pid=stable_id('position',sid,sec,1)
    doc=dict(source_document_id=sid,source=FCA_SOURCE,jurisdiction='GB',source_url=f['source_url'],source_record_id=f['record_id'],
             source_sha256=digest,raw_source_sha256=f['source_html_sha256'],raw_source_bytes=f['source_html_bytes'],
             source_payload_kind='redacted_source_factual_extract',frequency='event_driven_threshold_disclosure',license_url=TERMS,
             acceptable_use_policy_url=AUP,license_status='public filed material lawful use including commercial subject to terms/AUP, no branding, public home link only',
             public_source_home=HOME,coverage_type='threshold_disclosure_not_full_portfolio',retrieved_at=retrieved,
             source_vintage_available_from=f['retrieved_at'],source_document_publication_date=f['source_document_publication_date'],original_public_filing_date=None,
             latest_position_specific_amendment_date=None,portfolio_as_of_date=None,threshold_crossing_date=f['threshold_crossing_date'],
             issuer_notified_date=f['issuer_notified_date'])
    position=dict(position_id=pid,source_document_id=sid,source=FCA_SOURCE,frequency=doc['frequency'],holder_observation_id=entity,
                  reported_holder_name=f['reported_notifier_name'],security_id=sec,reported_issuer_name=f['reported_issuer_name'],
                  reported_isin=f['reported_isin'],ultimate_parent_id=None,reported_share_class=None,parent_rollup_status='unknown_not_inferred',
                  portfolio_as_of_date=None,threshold_crossing_date=f['threshold_crossing_date'],effective_or_transaction_date=f['threshold_crossing_date'],
                  effective_date_basis='reported_threshold_crossing_not_trade',issuer_notified_date=f['issuer_notified_date'],
                  source_vintage_available_from=f['retrieved_at'],source_document_publication_date=f['source_document_publication_date'],original_public_filing_date=None,
                  latest_position_specific_amendment_date=None,trade_date=None,shares=None,native_currency=None,market_value=None,
                  ownership_denominator_shares=None,coverage_type=doc['coverage_type'],aggregation_eligibility='withheld_75_threshold_lineage_and_class_reconciliation')
    for k in ('direct_voting_rights','indirect_voting_rights','direct_voting_pct','indirect_voting_pct','attached_voting_rights','attached_voting_pct','total_voting_rights','total_voting_pct','instrument_b1_rights','instrument_b1_pct','instrument_b2_rights','instrument_b2_pct','rights_component_minus_total','section7_attached_pct','section7_instrument_pct','instrument_pct_component_minus_section7','section7_attached_plus_instrument_minus_total_pct'):position[k]=f[k]
    ents=[dict(entity_observation_id=entity,entity_type='reported_corporate_notifier',reported_name=f['reported_notifier_name'],canonical_entity_id=None,ultimate_parent_id=None,source_document_id=sid)]
    secs=[dict(security_id=sec,reported_isin=f['reported_isin'],reported_issuer_name=f['reported_issuer_name'],canonical_security_id=None,source_document_id=sid)]
    q=[dict(source_document_id=sid,position_id=pid,security_id=sec,reasons=f['quarantine_reasons'],disposition='withhold_from_canonical_aggregation')]
    bundle=finalized_bundle(output,FCA_SOURCE,payload,'.json',doc,[position],ents,secs,q,retrieved)
    m=json.loads((bundle/'manifest.json').read_text())
    expected={'source.json':payload,'source_documents.jsonl':encode(doc),'positions.jsonl':encode(position),'entities.jsonl':encode(ents[0]),'securities.jsonl':encode(secs[0]),'quarantine.jsonl':encode(q[0])}
    for n,raw in expected.items():
        if (bundle/n).read_bytes()!=raw or m['files'][n]['sha256']!=sha256_bytes(raw) or m['files'][n]['bytes']!=len(raw):raise StageError('immutable stage mismatch')
    return dict(record_id=f['record_id'],raw_source_sha256=f['source_html_sha256'],source_payload_sha256=digest,manifest_path=str((bundle/'manifest.json').relative_to(output)),manifest_sha256=sha256_bytes((bundle/'manifest.json').read_bytes()),counts=m['counts'])
def validate_indexed_facts(f):
    indexed=INDEXED_EXPECTED[f['record_id']]
    observed=tuple(f[k] for k in ('rns_number','reported_isin','threshold_crossing_date','issuer_notified_date','source_document_publication_date','total_voting_rights','total_voting_pct'))
    if observed[:6]!=indexed[:6] or Decimal(observed[6])!=Decimal(indexed[6]):
        raise StageError('public search-index factual cross-check mismatch')
    for k,v in INDEXED_COMPONENTS[f['record_id']].items():
        if f.get(k) is None or Decimal(f[k])!=Decimal(v):
            raise StageError('public search-index component cross-check mismatch')
    return True

def safe_failure(exc):
    """Never emit arbitrary HTML-derived date tokens, text or contact details."""
    message=str(exc)
    if re.fullmatch(r'missing or ambiguous standalone RNS publication date \(header_tokens=\d+, standalone=\d+, distinct_valid_days=\d+, split_candidates=\d+\)',message):
        return message
    if message in {'missing or ambiguous bounded RNS header','invalid standalone RNS publication date candidate','public search-index factual cross-check mismatch','public search-index component cross-check mismatch','source shape or budget','ambiguous share-class table','unexpected aggregate column shape','source date chronology error','ambiguous public RNS identifier','document is not a recognizable TR-1 HTML filing','TR-1 HTML issuer/share-class ISIN mismatch','TR-1 HTML requires exactly one identifiable share-class row'}:
        return message
    if message.startswith('unsupported disclosed date:'):
        return 'unparseable disclosed date (value withheld)'
    return 'source parse or validation rejected ('+type(exc).__name__+')'

def acquire(out):
    out.mkdir(parents=True,exist_ok=True)
    checkpoint=out/'receipt.json'
    if checkpoint.exists():
        r=json.loads(checkpoint.read_text())
        for e in r['staged']:
            b=(out/'staged'/e['manifest_path']).parent; f=json.loads((b/'source.json').read_text())
            validate_indexed_facts(f)
            if stage(f,out/'staged')!=e:raise StageError('checkpoint replay differs')
        return r
    if any(out.iterdir()):raise StageError('incomplete batch; inspect rather than overwrite')
    staged=[]; failed=[];attempts=0; started=dt.datetime.now(dt.timezone.utc)
    for record_id in IDS:
        attempts+=1
        with tempfile.TemporaryDirectory() as td:
            rawpath=Path(td)/'source.html'
            p=subprocess.run(['curl','--silent','--show-error','--max-time','45','--max-filesize',str(MAX_BYTES),'--write-out','%{http_code}','--output',str(rawpath),ROOT+record_id+'.html'],capture_output=True,text=True,timeout=55)
            status=p.stdout.strip();raw=rawpath.read_bytes() if rawpath.exists() else b''
            if p.returncode or status!='200':
                failed.append(dict(record_id=record_id,http_status=status,error='source request failed; no alternate route',response_bytes=len(raw)))
                if status in ('403','429') or p.returncode:break
                continue
            try:
                retrieved=dt.datetime.now(dt.timezone.utc).isoformat()
                f=parsed_facts(raw,record_id,retrieved)
                validate_indexed_facts(f)
                staged.append(stage(f,out/'staged'))
            except (StageError,ValueError,StopIteration,AssertionError,UnicodeError) as e:
                failed.append(dict(record_id=record_id,http_status=status,error=safe_failure(e),source_sha256=sha256_bytes(raw),source_bytes=len(raw)))
        time.sleep(1)
    r=dict(source=FCA_SOURCE,scope='six new predetermined public corporate TR-1 HTML notices from search discovery, excluding fifty-five prior attempted record IDs; not NSM census',
           license_url=TERMS,acceptable_use_policy_url=AUP,public_source_home=HOME,selected_records=len(IDS),attempted_records=attempts,
           started_at=started.isoformat(),completed_at=dt.datetime.now(dt.timezone.utc).isoformat(),staged=staged,failed=failed,
           source_position_rows=len(staged),indexed_factual_crosscheck_rows=len(staged),indexed_factual_crosscheck_fields=sum(7+len(INDEXED_COMPONENTS[e['record_id']]) for e in staged),prior_notice_exclusion_count=len(PRIOR_IDS),quarantine_rows=len(staged),selection_denominator=len(IDS),market_denominator=None,
           canonical_eligible_rows=0,canonical_merge_performed=False,raw_payload_redistributed=False)
    checkpoint.write_bytes(encode(r))
    return r
def main():
    p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();r=acquire(a.output);print(json.dumps(r,sort_keys=True,indent=2))
    if not r['staged']:raise SystemExit('No validated source observations; diagnostic receipt retained')
if __name__=='__main__':main()
