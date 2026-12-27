#!/usr/bin/env python3
"""Three pre-discovered censored FCA TR-1 corporate notifications, held as
threshold-event observations only. Censor labels are never numeric zero."""
import datetime as dt, json, re
from pathlib import Path
from decimal import Decimal
from international_ownership_stage import (StageError, FCA_SOURCE, VisibleTextParser,
    valid_isin, sha256_bytes, stable_id, finalized_bundle, iso_timestamp,
    parse_human_date, _next_value)
from stage_fca_tr1_sample import (Tables, num, serialized, exactly, ROOT, TERMS, AUP, HOME,
    MAX_BYTES, IDS as LAST_IDS, PRIOR_IDS as EARLIER_IDS, safe_failure)
import argparse, subprocess, tempfile, time
PRIOR_IDS=EARLIER_IDS+LAST_IDS
IDS=("7673c493-9716-44a6-943c-aa3fec61b234",
     "d27211f4-c666-4ff0-8f53-4ca493f012dc",
     "ffc6c5ef-9e96-417a-bd08-088de017ba71")
assert len(set(PRIOR_IDS))==103 and len(set(IDS))==3 and not set(IDS)&set(PRIOR_IDS)
# Independently indexed public factual fields: RNS, exact ISIN, dates, issuer,
# prior reported notification percentages. These are not current percentages.
INDEXED={
 IDS[0]:("8312G","VGG59Y661097","2026-12-08","2026-12-10","2026-12-10",
   "Mayflower Acquisition Limited",("5.064560","0.000000","5.064560")),
 IDS[1]:("4053G","JE00BF50RG45","2026-12-03","2026-12-07","2026-12-08",
   "YELLOW CAKE PLC",("1.817243","4.713223","6.530466")),
 IDS[2]:("2147H","GB00B01QGK86","2026-12-10","2026-12-14","2026-12-14",
   "NCC GROUP PLC",("0.374876","4.661677","5.036553")),
}
CENSOR="Below minimum threshold"
KEYS=("section7_attached_pct","section7_instrument_pct","total_voting_pct","total_voting_rights",
      "direct_voting_rights","indirect_voting_rights","direct_voting_pct","indirect_voting_pct",
      "attached_voting_rights","attached_voting_pct","instrument_b1_rights","instrument_b1_pct",
      "instrument_b2_rights","instrument_b2_pct")
CENSORED_KEYS=(KEYS[0],KEYS[1],KEYS[2],KEYS[3],KEYS[5],KEYS[7],KEYS[8],KEYS[9])
def parse_header(source_bytes):
    parser = VisibleTextParser()
    parser.feed(source_bytes.decode("utf-8", "replace"))
    values = parser.values
    try:
        form_index = next(i for i, item in enumerate(values) if "TR-1:" in item and "major holdings" in item.lower())
    except StopIteration as exc:
        raise StageError("document is not a recognizable TR-1 HTML filing") from exc
    # RNS publication can precede an issuer narrative. Use a standalone date
    # in the RNS header, not the immediately preceding arbitrary text, a
    # form-completion date, threshold date, or date embedded in prose.
    rns_headers = [i for i, item in enumerate(values[:form_index])
                   if re.fullmatch(r"RNS Number\s*:\s*[A-Z0-9]+", item, re.IGNORECASE)]
    if len(rns_headers) != 1 or form_index - rns_headers[0] > 32:
        raise StageError("missing or ambiguous bounded RNS header")
    header = values[rns_headers[0] + 1:form_index]
    date_pattern = re.compile(
        r"\d{1,2} (?:January|February|March|April|May|June|July|August|September|October|November|December) \d{4}",
        re.IGNORECASE,
    )
    header_dates = [item for item in header if date_pattern.fullmatch(item)]
    if len(header_dates) != 1:
        # Record non-personal diagnostics only. A split candidate is not
        # accepted until underlying HTML block provenance is verified; do not
        # replay blindly or infer a date from a narrative. Counts separate
        # duplicate same-date fragments from conflicting or absent candidates.
        valid_days = set()
        for token in header_dates:
            try:
                valid_days.add(parse_human_date(token))
            except StageError:
                pass
        split_candidates = sum(
            bool(date_pattern.fullmatch(" ".join(header[j:j + n])))
            for n in (2, 3) for j in range(len(header) - n + 1)
        )
        raise StageError(
            "missing or ambiguous standalone RNS publication date "
            f"(header_tokens={len(header)}, standalone={len(header_dates)}, "
            f"distinct_valid_days={len(valid_days)}, split_candidates={split_candidates})"
        )
    try:
        publication_date = parse_human_date(header_dates[0])
    except StageError as exc:
        raise StageError("invalid standalone RNS publication date candidate") from exc
    isin, isin_index = _next_value(values, "ISIN", start=form_index)
    issuer, issuer_index = _next_value(values, "Issuer Name", start=isin_index)
    details_index = next(
        i for i in range(issuer_index, len(values))
        if values[i].startswith("3. Details of person subject")
    )
    notifier, _ = _next_value(values, "Name", start=details_index)
    threshold_label = next(
        i for i in range(details_index, len(values))
        if values[i].startswith("5. Date on which the threshold")
    )
    threshold_raw = values[threshold_label + 1]
    notified_label = next(
        i for i in range(threshold_label, len(values))
        if values[i].startswith("6. Date on which Issuer notified")
    )
    issuer_notified_raw = values[notified_label + 1]
    return (values[rns_headers[0]].split(":",1)[1].strip(),isin,issuer,notifier,
            parse_human_date(threshold_raw),parse_human_date(issuer_notified_raw),publication_date)

def parsed_facts(raw,record_id,retrieved):
    if not (0<len(raw)<=MAX_BYTES and b'<html' in raw[:4096].lower() and record_id in IDS):
        raise StageError('source shape or budget')
    rn,isin,issuer,notifier,threshold,notification,publication=parse_header(raw)
    if notifier!="JPMorgan Chase & Co." or not valid_isin(isin):
        raise StageError('unselected corporate notifier or invalid ISIN')
    if not threshold<=notification<=publication<=retrieved[:10]:
        raise StageError('source date chronology error')
    t=Tables();t.feed(raw.decode('utf-8','strict'))
    total=exactly(t.rows,'Resulting situation on the date')
    a=exactly(t.rows,'Sub Total 8.A')
    if len(total)!=5 or len(a)!=3:raise StageError('unexpected aggregate column shape')
    # Explicitly inspect every reported class between the section header and subtotal.
    class_header=exactly(t.rows,'Class/Type of shares ISIN')
    members=t.rows[t.rows.index(class_header)+1:t.rows.index(a)]
    class_rows=[r for r in members if r and r[0]]
    if len(class_rows)!=1 or len(class_rows[0])!=5 or class_rows[0][0]!=isin:
        raise StageError('ambiguous share-class table')
    # This narrow adapter accepts only the indexed fully-censored current shape.
    # Any numeric current value or extra class goes to diagnostic quarantine,
    # rather than being silently converted to zero/null or summed.
    fields=total[1:]+class_rows[0][1:]+a[1:]
    if fields!=[CENSOR]*4+['',CENSOR,'',CENSOR]+[CENSOR]*2:
        raise StageError('unexpected censored cell pattern')
    for k in ('1','2'):
        b=exactly(t.rows,'Sub Total 8.B'+k)
        if len(b)<3 or any(x.strip() for x in b[1:]):
            raise StageError('unexpected instrument subtotal')
    # Some RNS layouts split the previous-notification table label across
    # a continuation row, with no figures in that continuation.
    prev=exactly(t.rows,'Position of')
    if prev[0]=='Position of':
        i=t.rows.index(prev)
        if i+1>=len(t.rows) or t.rows[i+1][0]!='previous notification (if applicable)' or any(t.rows[i+1][1:]):
            raise StageError('unexpected split prior-notification row')
    elif prev[0]!='Position of previous notification (if applicable)':
        raise StageError('unexpected prior-notification label')
    if len(prev)!=5 or prev[-1].strip():
        raise StageError('unexpected prior-notification row')
    previous=tuple(serialized(num(x)) for x in prev[1:4])
    if any(x is None for x in previous):
        raise StageError('unexpected prior-notification row')
    # No previous-notification date was disclosed in table 7: numeric facts
    # remain explicitly referenced to previous notification, not dated current.
    flags=['current_values_below_minimum_threshold_censored_not_zero',
           'threshold_rights_not_verified_ordinary_shares',
           'original_and_amendment_lineage_unverified',
           'corporate_notifier_not_verified_ultimate_parent',
           'instrument_subtotal_missing_not_zero',
           'previous_notification_date_unverified']
    f=dict(record_id=record_id,source_url=ROOT+record_id+'.html',source_html_sha256=sha256_bytes(raw),
           source_html_bytes=len(raw),retrieved_at=retrieved,rns_number=rn,reported_issuer_name=issuer,
           reported_notifier_name=notifier,reported_isin=isin,threshold_crossing_date=threshold,
           issuer_notified_date=notification,source_document_publication_date=publication,
           original_public_filing_date=None,latest_position_specific_amendment_date=None,
           portfolio_as_of_date=None,trade_date=None,
           previous_notification_attached_pct=previous[0],
           previous_notification_instrument_pct=previous[1],
           previous_notification_total_pct=previous[2],
           previous_notification_total_rights=None,previous_notification_date=None,
           current_censor_status={k:CENSOR for k in CENSORED_KEYS},
           current_blank_fields=[k for k in KEYS if k not in CENSORED_KEYS],
           rights_component_sum=None,rights_component_minus_total=None,
           instrument_pct_component_minus_section7=None,
           section7_attached_plus_instrument_minus_total_pct=None,
           quarantine_reasons=flags)
    f.update({k:None for k in KEYS})
    validate_indexed_facts(f)
    return f

def validate_indexed_facts(f):
    expected=INDEXED[f['record_id']]
    observed=tuple(f[k] for k in ('rns_number','reported_isin','threshold_crossing_date',
       'issuer_notified_date','source_document_publication_date','reported_issuer_name'))
    if observed!=expected[:6] or f['reported_notifier_name']!="JPMorgan Chase & Co.":
        raise StageError('public search-index identity cross-check mismatch')
    prev=tuple(f[k] for k in ('previous_notification_attached_pct',
       'previous_notification_instrument_pct','previous_notification_total_pct'))
    if prev!=expected[6] or f['current_censor_status']!={k:CENSOR for k in CENSORED_KEYS}:
        raise StageError('public search-index component cross-check mismatch')
    if f['current_blank_fields']!=[k for k in KEYS if k not in CENSORED_KEYS] or any(f[k] is not None for k in KEYS):
        raise StageError('current censored values must be null, not zero')
    return True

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
    position.update({k:f[k] for k in ('current_censor_status','current_blank_fields',
        'previous_notification_attached_pct','previous_notification_instrument_pct',
        'previous_notification_total_pct','previous_notification_total_rights','previous_notification_date')})
    position['aggregation_eligibility']='withheld_75_censored_threshold_lineage_and_class_reconciliation'
    ents=[dict(entity_observation_id=entity,entity_type='reported_corporate_notifier',reported_name=f['reported_notifier_name'],canonical_entity_id=None,ultimate_parent_id=None,source_document_id=sid)]
    secs=[dict(security_id=sec,reported_isin=f['reported_isin'],reported_issuer_name=f['reported_issuer_name'],canonical_security_id=None,source_document_id=sid)]
    q=[dict(source_document_id=sid,position_id=pid,security_id=sec,reasons=f['quarantine_reasons'],disposition='withhold_from_canonical_aggregation')]
    bundle=finalized_bundle(output,FCA_SOURCE,payload,'.json',doc,[position],ents,secs,q,retrieved)
    m=json.loads((bundle/'manifest.json').read_text())
    expected={'source.json':payload,'source_documents.jsonl':encode(doc),'positions.jsonl':encode(position),'entities.jsonl':encode(ents[0]),'securities.jsonl':encode(secs[0]),'quarantine.jsonl':encode(q[0])}
    for n,raw in expected.items():
        if (bundle/n).read_bytes()!=raw or m['files'][n]['sha256']!=sha256_bytes(raw) or m['files'][n]['bytes']!=len(raw):raise StageError('immutable stage mismatch')
    return dict(record_id=f['record_id'],raw_source_sha256=f['source_html_sha256'],source_payload_sha256=digest,manifest_path=str((bundle/'manifest.json').relative_to(output)),manifest_sha256=sha256_bytes((bundle/'manifest.json').read_bytes()),counts=m['counts'])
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
    r=dict(source=FCA_SOURCE,scope='three newly attempted, previously discovered fully-censored public corporate TR-1 HTML notices; 103 prior attempted IDs excluded; not NSM census',
           license_url=TERMS,acceptable_use_policy_url=AUP,public_source_home=HOME,selected_records=len(IDS),attempted_records=attempts,
           started_at=started.isoformat(),completed_at=dt.datetime.now(dt.timezone.utc).isoformat(),staged=staged,failed=failed,
           source_position_rows=len(staged),indexed_factual_crosscheck_rows=len(staged),indexed_factual_crosscheck_fields=24*len(staged),prior_notice_exclusion_count=len(PRIOR_IDS),censored_current_observations=len(staged),quarantine_rows=len(staged),selection_denominator=len(IDS),market_denominator=None,
           canonical_eligible_rows=0,canonical_merge_performed=False,raw_payload_redistributed=False)
    checkpoint.write_bytes(encode(r))
    return r
def main():
    p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();r=acquire(a.output);print(json.dumps(r,sort_keys=True,indent=2))
    if not r['staged']:raise SystemExit('No validated source observations; diagnostic receipt retained')
if __name__=='__main__':main()
