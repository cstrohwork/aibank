#!/usr/bin/env python3
"""r51 bounded independently indexed FCA corporate TR-1 source-only acquisition; exact factual checks on available indexed fields."""
import argparse, datetime as dt, json, re, subprocess, tempfile, time
from pathlib import Path
from decimal import Decimal
import stage_fca_tr1_sample as numeric
import stage_fca_tr1_censored as censored
import stage_fca_tr1_disjoint_r50 as previous
from international_ownership_stage import StageError, FCA_SOURCE, sha256_bytes, valid_isin
PRIOR_IDS=previous.PRIOR_IDS+previous.IDS
INDEX={
  "424ed82c-e30d-4207-bffe-95512a6ffa4c": {
    "rns_number": "8374O",
    "reported_isin": "GB00B0SWJX34",
    "reported_issuer_name": "LONDON STOCK EXCHANGE GROUP PLC",
    "threshold_crossing_date": "2026-07-30",
    "issuer_notified_date": "2026-07-31",
    "source_document_publication_date": "2026-07-31",
    "section7_attached_pct": "5.210000",
    "section7_instrument_pct": "1.910000",
    "total_voting_pct": "7.120000",
    "total_voting_rights": "34867715"
  },
  "56eaac74-9207-42e2-a98c-cfea57add46e": {
    "rns_number": "1070N",
    "reported_isin": "GB0004657408",
    "reported_issuer_name": "MITIE GROUP PLC",
    "threshold_crossing_date": "2026-07-16",
    "issuer_notified_date": "2026-07-17",
    "source_document_publication_date": "2026-07-20",
    "section7_attached_pct": "4.980000",
    "section7_instrument_pct": "0.600000",
    "total_voting_pct": "5.580000",
    "total_voting_rights": "72793024"
  },
  "a7b13a5f-bca5-47e5-91f9-f2e2534fad1b": {
    "rns_number": "0446W",
    "reported_isin": "GB00BYN59130",
    "reported_issuer_name": "DOMINO'S PIZZA GROUP PLC",
    "threshold_crossing_date": "2026-09-22",
    "issuer_notified_date": "2026-09-23",
    "source_document_publication_date": "2026-09-24",
    "section7_attached_pct": "4.830000",
    "section7_instrument_pct": "1.750000",
    "total_voting_pct": "6.580000",
    "total_voting_rights": "25365413"
  },
  "15a162f9-1b29-4c58-b8c1-241e1e7c78c1": {
    "rns_number": "3137U",
    "reported_isin": "GB00BYN59130",
    "reported_issuer_name": "DOMINO'S PIZZA GROUP PLC",
    "threshold_crossing_date": "2026-09-09",
    "issuer_notified_date": "2026-09-10",
    "source_document_publication_date": "2026-09-11",
    "section7_attached_pct": "5.120000",
    "section7_instrument_pct": "1.500000",
    "total_voting_pct": "6.620000",
    "total_voting_rights": "25528014"
  },
  "04e4c0f9-67db-4a8b-9ced-f7cb30b99eca": {
    "rns_number": "7183T",
    "reported_isin": "GB00B019KW72",
    "reported_issuer_name": "J SAINSBURY PLC",
    "threshold_crossing_date": "2026-09-03",
    "issuer_notified_date": "2026-09-04",
    "source_document_publication_date": "2026-09-07",
    "section7_attached_pct": "5.000000",
    "section7_instrument_pct": "3.650000",
    "total_voting_pct": "8.650000",
    "total_voting_rights": "192103355"
  },
  "dca0220a-d31b-4ecc-a11b-1b368fb614ad": {
    "rns_number": "0406S",
    "reported_isin": "JE00BVSYJW51",
    "reported_issuer_name": "B&M EUROPEAN VALUE RETAIL PLC",
    "threshold_crossing_date": "2026-08-19",
    "issuer_notified_date": "2026-08-20",
    "source_document_publication_date": "2026-08-25",
    "section7_attached_pct": "9.940000",
    "section7_instrument_pct": "0.580000",
    "total_voting_pct": "10.520000",
    "total_voting_rights": "105800962"
  }
}
IDS=tuple(INDEX);assert len(set(PRIOR_IDS))==202 and len(IDS)==6 and not set(IDS)&set(PRIOR_IDS)
AGGREGATE_FIELDS=previous.AGGREGATE_FIELDS
NUM_FIELDS=AGGREGATE_FIELDS+('attached_voting_rights','attached_voting_pct','instrument_b2_rights','instrument_b2_pct','previous_notification_attached_pct','previous_notification_instrument_pct','previous_notification_total_pct')
INDEXED_CENSOR_IDS=set()
CENSORS={'below minimum threshold','below 5%','below reportable threshold'}
def check(f):
    rid=f['record_id']
    if rid not in IDS or f['reported_notifier_name']!='BlackRock, Inc.' or not valid_isin(f['reported_isin']):raise StageError('unselected corporate notifier or invalid ISIN')
    if not f['threshold_crossing_date']<=f['issuer_notified_date']<=f['source_document_publication_date']<=f['retrieved_at'][:10]:raise StageError('source date chronology error')
    for k,v in INDEX[rid].items():
        if f.get(k) is None or (Decimal(f[k])!=Decimal(v) if k in NUM_FIELDS else str(f[k]).casefold()!=v.casefold()):raise StageError('public search-index factual cross-check mismatch: '+k)
    if rid in INDEXED_CENSOR_IDS and not f.get('current_censor_status'):raise StageError('indexed current censor absent')
    if f.get('independent_indexed_field_count')!=len(INDEX[rid])+1+int(rid in INDEXED_CENSOR_IDS):raise StageError('index evidence count mismatch')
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
    f['independent_indexed_field_count']=len(INDEX[rid])+1+int(rid in INDEXED_CENSOR_IDS)
    f['source_crosscheck_basis']='indexed_notifier_available_facts_plus_original_tables'
    if not all(k in INDEX[rid] for k in AGGREGATE_FIELDS):f['quarantine_reasons'].append('independent_indexed_aggregate_not_available')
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
    r=dict(source=FCA_SOURCE,scope='six disjoint independently indexed public corporate TR-1 notices; indexed available fields (all with RNS and date evidence); 202 prior attempts excluded; not NSM census',license_url=numeric.TERMS,acceptable_use_policy_url=numeric.AUP,public_source_home=numeric.HOME,selected_records=len(IDS),attempted_records=len(attempted),attempted_ids=attempted,started_at=start.isoformat(),completed_at=dt.datetime.now(dt.timezone.utc).isoformat(),staged=staged,failed=failed,source_position_rows=len(staged),indexed_factual_crosscheck_rows=sum(f['independent_indexed_field_count']>0 for f in facts),indexed_factual_crosscheck_fields=sum(f['independent_indexed_field_count'] for f in facts),prior_notice_exclusion_count=len(PRIOR_IDS),censored_current_observations=sum(bool(f.get('current_censor_status')) for f in facts),quarantine_rows=len(staged),selection_denominator=len(IDS),market_denominator=None,canonical_eligible_rows=0,canonical_merge_performed=False,raw_payload_redistributed=False)
    cp.write_bytes(numeric.encode(r));return r
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();r=acquire(a.output);print(json.dumps(r,sort_keys=True,indent=2))
    if not r['staged']:raise SystemExit('No validated source observations; diagnostic receipt retained')
