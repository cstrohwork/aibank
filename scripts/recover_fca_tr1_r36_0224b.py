#!/usr/bin/env python3
"""Only failed r36 record; one bounded recovery GET after independent witness
correction; require byte-identical prior SHA/length; never refetch successes."""
import argparse,datetime as dt,json,subprocess,tempfile,hashlib
from pathlib import Path
from decimal import Decimal
import stage_fca_tr1_disjoint_r36 as p
from international_ownership_stage import StageError,sha256_bytes
RECORD='be71868b-5e41-40cf-af81-92967a8ad464'
RAW_SHA='1e0803bd846e653c891b8c5ccd00003fbe10d75678fa9e11f024f526074bdc9e'
RAW_BYTES=39086
PRIOR_ARTIFACT=17785503299
PRIOR_RECEIPT_SHA='d3d87b99df8774684cc2e9662073c62f24c750c3b5575aa4215c6b8407bcac38'
PRIOR_ARTIFACT_SHA='fd6a277e2cb6de945d6bddc6e8cc1aa28204796cfecc76d3c08d36ea0f4333ed'
p.INDEX[RECORD].update(threshold_crossing_date='2026-10-20',issuer_notified_date='2026-10-22')
PREV_KEYS=('previous_notification_attached_pct','previous_notification_instrument_pct','previous_notification_total_pct')
PREV=('0.844554','6.173484','7.018038')
def check(f):
    if f['record_id']!=RECORD or f['source_html_sha256']!=RAW_SHA or f['source_html_bytes']!=RAW_BYTES:raise StageError('raw identity mismatch')
    if any(Decimal(f[k])!=Decimal(x) for k,x in zip(PREV_KEYS,PREV)) or f['previous_notification_date'] is not None:raise StageError('prior factual witness mismatch')
    return p.check(f)
def parse(raw,retrieved):
    if len(raw)!=RAW_BYTES or sha256_bytes(raw)!=RAW_SHA:raise StageError('recovery raw identity differs; hold')
    f=p.parse(raw,RECORD,retrieved)
    t=p.numeric.Tables();t.feed(raw.decode('utf-8','strict'));row=p.numeric.exactly(t.rows,'Position of')
    if len(row)!=5 or row[-1].strip():raise StageError('previous notification table shape mismatch')
    f.update({k:p.numeric.serialized(p.numeric.num(v)) for k,v in zip(PREV_KEYS,row[1:4])})
    f.update(previous_notification_date=None,previous_notification_total_rights=None,prior_notification_basis='printed_source_previous_comparison_point_not_dated_position',independent_indexed_previous_field_count=3)
    check(f);return f
def stage(f,root):
    check(f)
    return p.stage(f,root)
def acquire(out):
    out.mkdir(parents=True,exist_ok=True);cp=out/'receipt.json'
    if cp.exists():
        r=json.loads(cp.read_text())
        if r['staged']:
            b=(out/'staged'/r['staged']['manifest_path']).parent
            if stage(json.loads((b/'source.json').read_text()),out/'staged')!=r['staged']:raise StageError('immutable replay mismatch')
        return r
    if any(out.iterdir()):raise StageError('incomplete prior recovery; do not overwrite')
    r=dict(source='fca_nsm_tr1',source_record_id=RECORD,prior_artifact_id=PRIOR_ARTIFACT,prior_receipt_sha256=PRIOR_RECEIPT_SHA,prior_artifact_sha256=PRIOR_ARTIFACT_SHA,
       prior_original_raw_sha256=RAW_SHA,prior_original_raw_bytes=RAW_BYTES,root_cause='initial indexed witness conflated notification 22 Oct with crossing 20 Oct; source failed closed',
       recovery_source_requests=1,other_five_sources_reacquired=0,raw_source_recovered_exact=False,canonical_eligible_rows=0,canonical_merge_performed=False,raw_payload_redistributed=False,staged=None)
    with tempfile.TemporaryDirectory() as td:
        path=Path(td)/'source.html'
        c=subprocess.run(['curl','--silent','--show-error','--max-time','45','--max-filesize',str(p.numeric.MAX_BYTES),'--write-out','%{http_code}','--output',str(path),p.numeric.ROOT+RECORD+'.html'],capture_output=True,text=True,timeout=55)
        raw=path.read_bytes() if path.exists() else b''
        r.update(http_status=c.stdout.strip(),raw_source_bytes=len(raw),raw_source_sha256=sha256_bytes(raw),retrieved_at=dt.datetime.now(dt.timezone.utc).isoformat())
        if c.returncode or c.stdout.strip()!='200':r['error']='source request rejected; no alternate'
        else:
            try:
                f=parse(raw,r['retrieved_at']);r['raw_source_recovered_exact']=True;r['staged']=stage(f,out/'staged');r['indexed_factual_crosscheck_fields']=f['independent_indexed_field_count']+f['independent_indexed_previous_field_count']
            except (StageError,ValueError,UnicodeError,StopIteration,AssertionError) as e:r['error']=p.numeric.safe_failure(e)
    r['source_position_rows']=int(r['staged'] is not None);r['quarantine_rows']=r['source_position_rows']
    cp.write_bytes(p.numeric.encode(r));return r
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('output',type=Path);x=a.parse_args();r=acquire(x.output);print(json.dumps(r,sort_keys=True,indent=2))
    if not r['staged']:raise SystemExit('No validated recovery; diagnostic retained')
