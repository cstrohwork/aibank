#!/usr/bin/env python3
"""r35 disjoint six official indexed public corporate TR-1 notices. Source-only held observations; header and available numerical fields independently checked."""
import argparse, datetime as dt, json, re, subprocess, tempfile, time
from pathlib import Path
from decimal import Decimal
import stage_fca_tr1_sample as numeric
import stage_fca_tr1_censored as censored
import stage_fca_tr1_disjoint_r34 as previous
from international_ownership_stage import StageError, FCA_SOURCE, sha256_bytes, valid_isin
PRIOR_IDS=previous.PRIOR_IDS+previous.IDS
HEADERS={
"1b1e64c5-8e12-42ce-aee8-4c99550902b6":("0101Q","GB0001859296","VISTRY GROUP PLC","2026-08-06","2026-08-10","2026-08-10"),
"cce0c07b-93ad-4e1c-ad20-5dc5e82cc7e2":("2568U","GB00BSB7BS06","PINEWOOD TECHNOLOGIES GROUP PLC","2026-09-08","2026-09-10","2026-09-10"),
"77c9fdf9-26d2-4bb9-afd2-206fc3e8b2d2":("6200W","GB00BNLPYF73","SPIRE HEALTHCARE GROUP PLC","2026-09-23","2026-09-25","2026-09-28"),
"77419e48-cde1-44ef-bb3e-864a248dfef6":("8039O","GB0001859296","VISTRY GROUP PLC","2026-07-29","2026-07-31","2026-07-31"),
"694a28c4-6601-41ff-bf82-debd6890df94":("8894L","GB0001859296","VISTRY GROUP PLC","2026-07-07","2026-07-09","2026-07-10"),
"273b9003-fe23-490d-877f-579d4bf3a52c":("5375W","GB00BYZN9041","FUTURE PLC","2026-09-23","2026-09-25","2026-09-28")}
NUMERIC={
"1b1e64c5-8e12-42ce-aee8-4c99550902b6":("0.956375","4.134584","5.090959","16178399"),
"cce0c07b-93ad-4e1c-ad20-5dc5e82cc7e2":("4.380407","2.093750","6.474157","7451751")}
CENSORED_ID="77c9fdf9-26d2-4bb9-afd2-206fc3e8b2d2"
IDS=tuple(HEADERS)
assert len(set(PRIOR_IDS))==112 and len(set(IDS))==6 and not set(IDS)&set(PRIOR_IDS)
FIELDS=('rns_number','reported_isin','reported_issuer_name','threshold_crossing_date','issuer_notified_date','source_document_publication_date')
NUM_FIELDS=('section7_attached_pct','section7_instrument_pct','total_voting_pct','total_voting_rights')
CENSORS={'below minimum threshold','below 5%'}
CORPS={'BlackRock, Inc.','JPMorgan Chase & Co.'}
def check(f):
    rid=f['record_id']
    if rid not in IDS:raise StageError('unselected record')
    if f['reported_notifier_name']!='JPMorgan Chase & Co.' or not valid_isin(f['reported_isin']):raise StageError('unselected corporate notifier or invalid ISIN')
    if not f['threshold_crossing_date']<=f['issuer_notified_date']<=f['source_document_publication_date']<=f['retrieved_at'][:10]:raise StageError('source date chronology error')
    if tuple(f[k] for k in FIELDS)!=HEADERS[rid]:raise StageError('public search-index factual cross-check mismatch')
    expected=7
    if rid in NUMERIC:
        if any(f[k] is None or Decimal(f[k])!=Decimal(v) for k,v in zip(NUM_FIELDS,NUMERIC[rid])):raise StageError('public search-index factual cross-check mismatch')
        expected+=4
    if rid==CENSORED_ID:
        if any(f.get(k) is not None or f.get('current_censor_status',{}).get(k,'').casefold()!='below minimum threshold' for k in NUM_FIELDS):raise StageError('indexed source censor mismatch')
        if any(f.get(k) is None or Decimal(f[k])!=Decimal(v) for k,v in zip(('previous_notification_attached_pct','previous_notification_instrument_pct','previous_notification_total_pct'),('2.566614','2.469379','5.035993'))):raise StageError('indexed prior source amounts mismatch')
        expected+=7
    if f.get('independent_indexed_field_count')!=expected:raise StageError('index evidence count mismatch')
    if f.get('current_censor_status') and any(f.get(k) is not None for k in censored.KEYS):raise StageError('censored current facts must remain null')
    return True
def censored_facts(raw,rid,retrieved,table,total):
    rn,isin,issuer,notifier,threshold,notification,publication=censored.parse_header(raw)
    a=numeric.exactly(table.rows,'Sub Total 8.A')
    ch=numeric.exactly(table.rows,'Class/Type of shares ISIN')
    rows=[r for r in table.rows[table.rows.index(ch)+1:table.rows.index(a)] if r and r[0]]
    if len(total)!=5 or len(a)!=3 or len(rows)!=1 or len(rows[0])!=5 or rows[0][0]!=isin:raise StageError('ambiguous censored table')
    vals=total[1:]+rows[0][1:]+a[1:]
    for k in ('1','2'):
        b=numeric.exactly(table.rows,'Sub Total 8.B'+k)
        nonempty=[v.strip() for v in b[1:] if v.strip()]
        if len(nonempty) not in (0,2):raise StageError('ambiguous instrument subtotal')
        vals+=nonempty if nonempty else ['','']
    if len(vals)!=len(censored.KEYS) or any(x and x.casefold() not in CENSORS for x in vals) or any(x.casefold() not in CENSORS for x in total[1:]):raise StageError('mixed or unrecognized censor cells')
    prev=numeric.exactly(table.rows,'Position of')
    if len(prev)!=5 or prev[-1].strip():raise StageError('ambiguous prior notification')
    prior=[]
    prior_labels={}
    for k,v in zip(('previous_notification_attached_pct','previous_notification_instrument_pct','previous_notification_total_pct'),prev[1:4]):
        if v.casefold() in CENSORS or v=='N/A':prior.append(None);prior_labels[k]=v
        else:prior.append(numeric.serialized(numeric.num(v)))
    f=dict(record_id=rid,source_url=numeric.ROOT+rid+'.html',source_html_sha256=sha256_bytes(raw),source_html_bytes=len(raw),retrieved_at=retrieved,rns_number=rn,reported_issuer_name=issuer,reported_notifier_name=notifier,reported_isin=isin,threshold_crossing_date=threshold,issuer_notified_date=notification,source_document_publication_date=publication,original_public_filing_date=None,latest_position_specific_amendment_date=None,portfolio_as_of_date=None,trade_date=None,previous_notification_attached_pct=prior[0],previous_notification_instrument_pct=prior[1],previous_notification_total_pct=prior[2],previous_notification_total_rights=None,previous_notification_date=None,previous_notification_censor_status=prior_labels,current_censor_status={k:v for k,v in zip(censored.KEYS,vals) if v},current_blank_fields=[k for k,v in zip(censored.KEYS,vals) if not v],rights_component_sum=None,rights_component_minus_total=None,instrument_pct_component_minus_section7=None,section7_attached_plus_instrument_minus_total_pct=None,quarantine_reasons=['current_values_below_threshold_censored_not_zero','threshold_rights_not_verified_ordinary_shares','original_and_amendment_lineage_unverified','corporate_notifier_not_verified_ultimate_parent','previous_notification_date_unverified'])
    f.update({k:None for k in censored.KEYS})
    return f
def parse(raw,rid,retrieved):
    if rid not in IDS or not 0<len(raw)<=numeric.MAX_BYTES or b'<html' not in raw[:4096].lower():raise StageError('source shape or budget')
    table=numeric.Tables();table.feed(raw.decode('utf-8','strict'))
    total=numeric.exactly(table.rows,'Resulting situation on the date')
    if any(x.casefold() in CENSORS for x in total[1:]):f=censored_facts(raw,rid,retrieved,table,total)
    else:f=numeric.parsed_facts(raw,rid,retrieved)
    f['independent_indexed_field_count']=7+(4 if rid in NUMERIC else 7 if rid==CENSORED_ID else 0)
    f['source_crosscheck_basis']='indexed_header_notifier_and_available_aggregate_or_censor_plus_original_tables' if rid in NUMERIC or rid==CENSORED_ID else 'indexed_header_notifier_and_dates_original_only_aggregate'
    if rid not in NUMERIC and rid!=CENSORED_ID:f['quarantine_reasons'].append('independent_indexed_aggregate_not_available')
    check(f)
    return f
def stage(f,out):
    check(f)
    return (censored.stage if f.get('current_censor_status') else numeric.stage)(f,out)
def acquire(out):
    out.mkdir(parents=True,exist_ok=True);cp=out/'receipt.json'
    if cp.exists():
        r=json.loads(cp.read_text())
        for e in r['staged']:
            f=json.loads(((out/'staged'/e['manifest_path']).parent/'source.json').read_text())
            if stage(f,out/'staged')!=e:raise StageError('checkpoint replay differs')
        return r
    if any(out.iterdir()):raise StageError('incomplete batch; inspect rather than overwrite')
    staged=[];failed=[];attempted=[];start=dt.datetime.now(dt.timezone.utc)
    for rid in IDS:
        attempted.append(rid)
        with tempfile.TemporaryDirectory() as td:
            rawpath=Path(td)/'source.html'
            p=subprocess.run(['curl','--silent','--show-error','--max-time','45','--max-filesize',str(numeric.MAX_BYTES),'--write-out','%{http_code}','--output',str(rawpath),numeric.ROOT+rid+'.html'],capture_output=True,text=True,timeout=55)
            status=p.stdout.strip();raw=rawpath.read_bytes() if rawpath.exists() else b''
            if p.returncode or status!='200':
                failed.append(dict(record_id=rid,http_status=status,error='source request failed; no alternate route',response_bytes=len(raw)))
                if status in ('403','429') or p.returncode:break
                continue
            try:
                f=parse(raw,rid,dt.datetime.now(dt.timezone.utc).isoformat());e=stage(f,out/'staged');staged.append(e)
            except (StageError,ValueError,StopIteration,AssertionError,UnicodeError) as e:
                failed.append(dict(record_id=rid,http_status=status,error=numeric.safe_failure(e),source_sha256=sha256_bytes(raw),source_bytes=len(raw)))
        time.sleep(1)
    facts=[json.loads(((out/'staged'/e['manifest_path']).parent/'source.json').read_text()) for e in staged]
    r=dict(source=FCA_SOURCE,scope='six disjoint independently indexed public corporate TR-1 notices; three indexed numerical or censor checks; three indexed headers and source-only aggregates; 112 prior attempts excluded; not NSM census',license_url=numeric.TERMS,acceptable_use_policy_url=numeric.AUP,public_source_home=numeric.HOME,selected_records=len(IDS),attempted_records=len(attempted),attempted_ids=attempted,started_at=start.isoformat(),completed_at=dt.datetime.now(dt.timezone.utc).isoformat(),staged=staged,failed=failed,source_position_rows=len(staged),indexed_factual_crosscheck_rows=sum(f['independent_indexed_field_count']>0 for f in facts),indexed_factual_crosscheck_fields=sum(f['independent_indexed_field_count'] for f in facts),prior_notice_exclusion_count=len(PRIOR_IDS),censored_current_observations=sum(bool(f.get('current_censor_status')) for f in facts),quarantine_rows=len(staged),selection_denominator=len(IDS),market_denominator=None,canonical_eligible_rows=0,canonical_merge_performed=False,raw_payload_redistributed=False)
    cp.write_bytes(numeric.encode(r));return r
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();r=acquire(a.output);print(json.dumps(r,sort_keys=True,indent=2))
    if not r['staged']:raise SystemExit('No validated source observations; diagnostic receipt retained')
