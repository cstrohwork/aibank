#!/usr/bin/env python3
"""r46 bounded independently indexed FCA corporate TR-1 source-only acquisition; exact factual checks on available indexed fields."""
import argparse, datetime as dt, json, re, subprocess, tempfile, time
from pathlib import Path
from decimal import Decimal
import stage_fca_tr1_sample as numeric
import stage_fca_tr1_censored as censored
import stage_fca_tr1_disjoint_r45 as previous
from international_ownership_stage import StageError, FCA_SOURCE, sha256_bytes, valid_isin
PRIOR_IDS=previous.PRIOR_IDS+previous.IDS
INDEX={
  "9aebcf84-72c5-4dae-9798-2a215a796741": {
    "rns_number": "4212J",
    "reported_isin": "GB00B5ZN1N88",
    "reported_issuer_name": "SEGRO PUBLIC LIMITED COMPANY",
    "threshold_crossing_date": "2026-06-19",
    "issuer_notified_date": "2026-06-22",
    "source_document_publication_date": "2026-06-23",
    "section7_attached_pct": "10.020000",
    "section7_instrument_pct": "0.050000",
    "total_voting_pct": "10.070000",
    "total_voting_rights": "136544979"
  },
  "ba25de73-4715-4b0e-b965-350ef4ddf9e5": {
    "rns_number": "6656I",
    "reported_isin": "GB00B5ZN1N88",
    "reported_issuer_name": "SEGRO PUBLIC LIMITED COMPANY",
    "threshold_crossing_date": "2026-06-15",
    "issuer_notified_date": "2026-06-16",
    "source_document_publication_date": "2026-06-17",
    "section7_attached_pct": "9.910000",
    "section7_instrument_pct": "0.070000",
    "total_voting_pct": "9.980000",
    "total_voting_rights": "135333698"
  },
  "dea63a8a-c754-4905-9f4b-a5dd9a46305d": {
    "rns_number": "7493J",
    "reported_isin": "GB00B5ZN1N88",
    "reported_issuer_name": "SEGRO PUBLIC LIMITED COMPANY",
    "threshold_crossing_date": "2026-06-23",
    "issuer_notified_date": "2026-06-24",
    "source_document_publication_date": "2026-06-25",
    "section7_attached_pct": "9.960000",
    "section7_instrument_pct": "0.090000",
    "total_voting_pct": "10.050000",
    "total_voting_rights": "136234427"
  },
  "10e07065-5813-427c-9b27-901d56e3632a": {
    "rns_number": "3352X",
    "reported_isin": "GB00B5ZN1N88",
    "reported_issuer_name": "SEGRO PUBLIC LIMITED COMPANY",
    "threshold_crossing_date": "2026-03-17",
    "issuer_notified_date": "2026-03-18",
    "source_document_publication_date": "2026-03-19",
    "section7_attached_pct": "9.990000",
    "section7_instrument_pct": "0.340000",
    "total_voting_pct": "10.330000",
    "total_voting_rights": "140030532"
  },
  "329bfde7-2f57-4934-9101-2104114fe46d": {
    "rns_number": "7828P",
    "reported_isin": "GB00B5ZN1N88",
    "reported_issuer_name": "SEGRO PUBLIC LIMITED COMPANY",
    "threshold_crossing_date": "2026-01-19",
    "issuer_notified_date": "2026-01-20",
    "source_document_publication_date": "2026-01-21",
    "section7_attached_pct": "9.950000",
    "section7_instrument_pct": "0.310000",
    "total_voting_pct": "10.260000",
    "total_voting_rights": "139107761"
  },
  "d505450c-987b-49eb-aabe-e0607407ea2c": {
    "rns_number": "2720V",
    "reported_isin": "GB00B5ZN1N88",
    "reported_issuer_name": "SEGRO PUBLIC LIMITED COMPANY",
    "threshold_crossing_date": "2026-09-16",
    "issuer_notified_date": "2026-09-17",
    "source_document_publication_date": "2026-09-18",
    "section7_attached_pct": "9.430000",
    "section7_instrument_pct": "0.600000",
    "total_voting_pct": "10.030000",
    "total_voting_rights": "135948340"
  }
}
IDS=tuple(INDEX);assert len(set(PRIOR_IDS))==172 and len(IDS)==6 and not set(IDS)&set(PRIOR_IDS)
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
    r=dict(source=FCA_SOURCE,scope='six disjoint independently indexed public corporate TR-1 notices; indexed available fields (all with RNS and date evidence); 166 prior attempts excluded; not NSM census',license_url=numeric.TERMS,acceptable_use_policy_url=numeric.AUP,public_source_home=numeric.HOME,selected_records=len(IDS),attempted_records=len(attempted),attempted_ids=attempted,started_at=start.isoformat(),completed_at=dt.datetime.now(dt.timezone.utc).isoformat(),staged=staged,failed=failed,source_position_rows=len(staged),indexed_factual_crosscheck_rows=sum(f['independent_indexed_field_count']>0 for f in facts),indexed_factual_crosscheck_fields=sum(f['independent_indexed_field_count'] for f in facts),prior_notice_exclusion_count=len(PRIOR_IDS),censored_current_observations=sum(bool(f.get('current_censor_status')) for f in facts),quarantine_rows=len(staged),selection_denominator=len(IDS),market_denominator=None,canonical_eligible_rows=0,canonical_merge_performed=False,raw_payload_redistributed=False)
    cp.write_bytes(numeric.encode(r));return r
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();r=acquire(a.output);print(json.dumps(r,sort_keys=True,indent=2))
    if not r['staged']:raise SystemExit('No validated source observations; diagnostic receipt retained')
