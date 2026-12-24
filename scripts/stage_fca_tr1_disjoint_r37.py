#!/usr/bin/env python3
"""r37 bounded independently indexed FCA corporate TR-1 source-only acquisition; exact factual checks on available indexed fields."""
import argparse, datetime as dt, json, re, subprocess, tempfile, time
from pathlib import Path
from decimal import Decimal
import stage_fca_tr1_sample as numeric
import stage_fca_tr1_censored as censored
import stage_fca_tr1_disjoint_r36 as previous
from international_ownership_stage import StageError, FCA_SOURCE, sha256_bytes, valid_isin
PRIOR_IDS=previous.PRIOR_IDS+previous.IDS
# Source IDs and factual anchors independently read from the labelled sections, never a bare date snippet.
INDEX={
  "0cde748e-8d99-4fc1-a717-9a28f521e631": {
    "rns_number": "4096B",
    "reported_isin": "GB00B8VZXT93",
    "reported_issuer_name": "CREST NICHOLSON HOLDINGS PLC",
    "threshold_crossing_date": "2026-10-28",
    "issuer_notified_date": "2026-10-30",
    "source_document_publication_date": "2026-11-02",
    "section7_attached_pct": "2.035098",
    "section7_instrument_pct": "3.257728",
    "total_voting_pct": "5.292826",
    "total_voting_rights": "13606648"
  },
  "e44aed60-e430-4ec7-8d04-15743d016b6a": {
    "rns_number": "0035D",
    "reported_isin": "GB00BNLPYF73",
    "reported_issuer_name": "SPIRE HEALTHCARE GROUP PLC",
    "threshold_crossing_date": "2026-11-09",
    "issuer_notified_date": "2026-11-11",
    "source_document_publication_date": "2026-11-12",
    "previous_notification_attached_pct": "0.018820",
    "previous_notification_instrument_pct": "4.986821",
    "previous_notification_total_pct": "5.005641"
  },
  "b7340948-2951-4f96-9b42-081650497534": {
    "rns_number": "1603D",
    "reported_isin": "GB00BNLPYF73",
    "reported_issuer_name": "SPIRE HEALTHCARE GROUP PLC",
    "threshold_crossing_date": "2026-11-10",
    "issuer_notified_date": "2026-11-12",
    "source_document_publication_date": "2026-11-13",
    "section7_attached_pct": "2.152420",
    "section7_instrument_pct": "3.268954",
    "total_voting_pct": "5.421374",
    "total_voting_rights": "21835105"
  },
  "f02963b6-12b0-4d20-a365-d66524b97aa4": {
    "source_document_publication_date": "2026-12-08",
    "section7_attached_pct": "1.862673",
    "section7_instrument_pct": "5.029977",
    "total_voting_pct": "6.892650",
    "total_voting_rights": "21946531"
  },
  "b0cb6037-d443-4207-9781-0ffbfc0e2e41": {
    "rns_number": "8774E",
    "reported_isin": "GB0001859296",
    "reported_issuer_name": "VISTRY GROUP PLC",
    "threshold_crossing_date": "2026-11-24",
    "issuer_notified_date": "2026-11-26",
    "source_document_publication_date": "2026-11-26",
    "section7_attached_pct": "0.690743",
    "section7_instrument_pct": "4.310826",
    "total_voting_pct": "5.001569",
    "total_voting_rights": "15908154"
  },
  "c60cacea-9c6d-4acd-a234-90567ddbfce7": {
    "rns_number": "4797B",
    "reported_isin": "GB00B8VZXT93",
    "reported_issuer_name": "CREST NICHOLSON HOLDINGS PLC",
    "threshold_crossing_date": "2026-10-29",
    "issuer_notified_date": "2026-11-02",
    "source_document_publication_date": "2026-11-02",
    "previous_notification_attached_pct": "2.035098",
    "previous_notification_instrument_pct": "3.257728",
    "previous_notification_total_pct": "5.292826"
  },
  "a9425987-f1a9-47ef-bc49-1013db4fafab": {
    "rns_number": "1370E",
    "reported_isin": "GB00BG5KQW09",
    "reported_issuer_name": "CERES POWER HOLDINGS PLC",
    "threshold_crossing_date": "2026-11-18",
    "issuer_notified_date": "2026-11-20",
    "source_document_publication_date": "2026-11-20",
    "section7_attached_pct": "1.177153",
    "section7_instrument_pct": "6.938375",
    "total_voting_pct": "8.115528",
    "total_voting_rights": "17354742"
  },
  "89fe4509-5287-4543-9581-b56a8869ff31": {
    "rns_number": "6649D",
    "reported_isin": "GB00BG5KQW09",
    "reported_issuer_name": "CERES POWER HOLDINGS PLC",
    "threshold_crossing_date": "2026-11-13",
    "issuer_notified_date": "2026-11-17",
    "source_document_publication_date": "2026-11-18",
    "section7_attached_pct": "0.498231",
    "section7_instrument_pct": "6.587160",
    "total_voting_pct": "7.085391",
    "total_voting_rights": "15151833"
  }
}
IDS=tuple(INDEX);assert len(set(PRIOR_IDS))==124 and len(IDS)==8 and not set(IDS)&set(PRIOR_IDS)
EXPECTED_CENSORED={'e44aed60-e430-4ec7-8d04-15743d016b6a','c60cacea-9c6d-4acd-a234-90567ddbfce7'}
NUM_FIELDS=previous.NUM_FIELDS
CHECK_NUM_FIELDS=NUM_FIELDS+('previous_notification_attached_pct','previous_notification_instrument_pct','previous_notification_total_pct')
CENSORS={'below minimum threshold','below 5%','below reportable threshold'}
def check(f):
    rid=f['record_id']
    if rid not in IDS or f['reported_notifier_name']!='JPMorgan Chase & Co.' or not valid_isin(f['reported_isin']):raise StageError('unselected corporate notifier or invalid ISIN')
    if not f['threshold_crossing_date']<=f['issuer_notified_date']<=f['source_document_publication_date']<=f['retrieved_at'][:10]:raise StageError('source date chronology error')
    for k,v in INDEX[rid].items():
        if f.get(k) is None or (Decimal(f[k])!=Decimal(v) if k in CHECK_NUM_FIELDS else str(f[k]).casefold()!=v.casefold()):raise StageError('public search-index factual cross-check mismatch: '+k)
    if rid in EXPECTED_CENSORED and (any(f.get(k) is not None or f.get('current_censor_status',{}).get(k,'').casefold()!='below minimum threshold' for k in NUM_FIELDS)):raise StageError('independent censor label mismatch')
    if rid not in EXPECTED_CENSORED and f.get('current_censor_status'):raise StageError('unexpected censored source')
    if f.get('independent_indexed_field_count')!=len(INDEX[rid])+1+(4 if rid in EXPECTED_CENSORED else 0):raise StageError('index evidence count mismatch')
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
    f['independent_indexed_field_count']=len(INDEX[rid])+1+(4 if rid in EXPECTED_CENSORED else 0)
    f['source_crosscheck_basis']='indexed_notifier_available_facts_plus_original_tables'
    if not all(k in INDEX[rid] for k in NUM_FIELDS):f['quarantine_reasons'].append('independent_indexed_aggregate_not_available')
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
    r=dict(source=FCA_SOURCE,scope='eight disjoint independently indexed public corporate TR-1 notices; labelled crossing and notification dates checked separately; two selected censored originals; 124 prior attempts excluded; not NSM census',license_url=numeric.TERMS,acceptable_use_policy_url=numeric.AUP,public_source_home=numeric.HOME,selected_records=len(IDS),attempted_records=len(attempted),attempted_ids=attempted,started_at=start.isoformat(),completed_at=dt.datetime.now(dt.timezone.utc).isoformat(),staged=staged,failed=failed,source_position_rows=len(staged),indexed_factual_crosscheck_rows=sum(f['independent_indexed_field_count']>0 for f in facts),indexed_factual_crosscheck_fields=sum(f['independent_indexed_field_count'] for f in facts),prior_notice_exclusion_count=len(PRIOR_IDS),censored_current_observations=sum(bool(f.get('current_censor_status')) for f in facts),quarantine_rows=len(staged),selection_denominator=len(IDS),market_denominator=None,canonical_eligible_rows=0,canonical_merge_performed=False,raw_payload_redistributed=False)
    cp.write_bytes(numeric.encode(r));return r
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();r=acquire(a.output);print(json.dumps(r,sort_keys=True,indent=2))
    if not r['staged']:raise SystemExit('No validated source observations; diagnostic receipt retained')
