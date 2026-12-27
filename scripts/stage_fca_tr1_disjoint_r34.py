#!/usr/bin/env python3
"""Disjoint r34 selection: four independently indexed, two previously discovered
unattempted IDs. One bounded GET per record; factual held observations only."""
import argparse, datetime as dt, json, re, subprocess, tempfile, time
from pathlib import Path
from decimal import Decimal
import stage_fca_tr1_sample as numeric
import stage_fca_tr1_censored as censored
from international_ownership_stage import StageError, FCA_SOURCE, sha256_bytes, valid_isin
PRIOR_IDS=censored.PRIOR_IDS+censored.IDS
PENDING=("7da26843-c192-4536-9f9a-1e943ffb437a","4d0b7ab2-84c7-4c31-8d43-1ce50bc24199")
INDEXED={
"4463b071-2618-4b15-989b-4c04a18cdfd3":("1413A","JE00BF50RG45","YELLOW CAKE PLC","2026-10-20","2026-10-22","2026-10-23","0.980663","4.919727","5.900390","14827394"),
"62ad341a-274b-4d5d-83c8-6519facbfd24":("9617Y","GB00B67KBV28","CENTRAL ASIA METALS PLC","2026-10-12","2026-10-14","2026-10-14","4.347990","0.660984","5.008974","8901495"),
"27dee290-c03b-496f-beb4-2110d6e66795":("0231B","GB0004657408","MITIE GROUP PLC","2026-10-21","2026-10-23","2026-10-29","1.681755","5.448124","7.129879","92809033"),
"dfed0865-3bf1-444a-ba04-d601c9753e42":("2964A","GB00BNLPYF73","SPIRE HEALTHCARE GROUP PLC","2026-10-21","2026-10-23","2026-10-23","0.901099","4.444900","5.345999","21531521")}
IDS=tuple(INDEXED)+PENDING
assert len(set(PRIOR_IDS))==106 and len(set(IDS))==6 and not set(IDS)&set(PRIOR_IDS)
FIELDS=('rns_number','reported_isin','reported_issuer_name','threshold_crossing_date','issuer_notified_date','source_document_publication_date','section7_attached_pct','section7_instrument_pct','total_voting_pct','total_voting_rights')
CENSORS={'below minimum threshold','below 5%'}
CORPS={'BlackRock, Inc.','JPMorgan Chase & Co.'}
def check(f):
    rid=f['record_id']
    if rid not in IDS:raise StageError('unselected record')
    if f['reported_notifier_name'] not in CORPS or not valid_isin(f['reported_isin']):raise StageError('unselected corporate notifier or invalid ISIN')
    if not f['threshold_crossing_date']<=f['issuer_notified_date']<=f['source_document_publication_date']<=f['retrieved_at'][:10]:raise StageError('source date chronology error')
    if rid in INDEXED:
        expected=INDEXED[rid]; actual=tuple(f[k] for k in FIELDS)
        if actual[:6]!=expected[:6] or any(actual[i] is None or Decimal(actual[i])!=Decimal(expected[i]) for i in range(6,10)) or f['reported_notifier_name']!='JPMorgan Chase & Co.':raise StageError('public search-index factual cross-check mismatch')
        if f.get('independent_indexed_field_count')!=11:raise StageError('index evidence count mismatch')
    elif f.get('independent_indexed_field_count')!=0:raise StageError('index evidence count mismatch')
    if f.get('current_censor_status'):
        if any(f.get(k) is not None for k in censored.KEYS):raise StageError('censored current facts must remain null')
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
    f['independent_indexed_field_count']=11 if rid in INDEXED else 0
    f['source_crosscheck_basis']='indexed_identity_dates_and_aggregate_plus_original_tables' if rid in INDEXED else 'previous_candidate_id_exact_original_source_only'
    if rid in PENDING:f['quarantine_reasons'].append('independent_indexed_facts_not_available')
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
    r=dict(source=FCA_SOURCE,scope='four disjoint independently indexed public corporate TR-1 records plus two previously discovered unattempted IDs; source-only pending records labeled; 106 prior attempts excluded; not NSM census',license_url=numeric.TERMS,acceptable_use_policy_url=numeric.AUP,public_source_home=numeric.HOME,selected_records=len(IDS),attempted_records=len(attempted),attempted_ids=attempted,started_at=start.isoformat(),completed_at=dt.datetime.now(dt.timezone.utc).isoformat(),staged=staged,failed=failed,source_position_rows=len(staged),indexed_factual_crosscheck_rows=sum(f['independent_indexed_field_count']>0 for f in facts),indexed_factual_crosscheck_fields=sum(f['independent_indexed_field_count'] for f in facts),prior_notice_exclusion_count=len(PRIOR_IDS),censored_current_observations=sum(bool(f.get('current_censor_status')) for f in facts),quarantine_rows=len(staged),selection_denominator=len(IDS),market_denominator=None,canonical_eligible_rows=0,canonical_merge_performed=False,raw_payload_redistributed=False)
    cp.write_bytes(numeric.encode(r));return r
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();r=acquire(a.output);print(json.dumps(r,sort_keys=True,indent=2))
    if not r['staged']:raise SystemExit('No validated source observations; diagnostic receipt retained')
