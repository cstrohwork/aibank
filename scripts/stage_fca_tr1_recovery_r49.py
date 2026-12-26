#!/usr/bin/env python3
"""R49 controlled recovery of one prior failed FCA record after narrow parser fix.
Exactly one fresh public GET. Original raw checksum and all indexed facts must match.
No raw redistribution, no canonical writes, no inferred ownership."""
import argparse, datetime as dt, json, subprocess, tempfile
from pathlib import Path
import stage_fca_tr1_disjoint_r48 as previous
from international_ownership_stage import StageError, FCA_SOURCE, sha256_bytes

RID='a8ce6ece-8682-4626-9afc-e6ad60a6cdd6'
OLD_SHA='46b0c8c7b509b36d95728748909db0682f548ceea89c65a4a3635585f8fe82cf'
OLD_BYTES=74150
OLD_RECEIPT='4840fc84d903b46e8c643f52e07102b428197967:CapitalSignal/source-handoffs/fca_tr1_r48_receipt.json'
numeric=previous.numeric
def parse(raw,retrieved):
    if len(raw)!=OLD_BYTES or sha256_bytes(raw)!=OLD_SHA:
        raise StageError('prior HTTP source content changed; recovery disallowed')
    f=previous.parse(raw,RID,retrieved)
    f['recovery_prior_receipt']=OLD_RECEIPT
    f['recovery_prior_raw_sha256']=OLD_SHA
    f['recovery_prior_error']='duplicate identical standalone RNS publication day'
    return f

def acquire(out):
    out.mkdir(parents=True,exist_ok=True);cp=out/'receipt.json'
    if cp.exists():
        r=json.loads(cp.read_text())
        for e in r['staged']:
            f=json.loads(((out/'staged'/e['manifest_path']).parent/'source.json').read_text())
            assert f['recovery_prior_raw_sha256']==f['source_html_sha256']==OLD_SHA
            if previous.stage(f,out/'staged')!=e:raise StageError('checkpoint replay differs')
        return r
    if any(out.iterdir()):raise StageError('incomplete batch; inspect rather than overwrite')
    start=dt.datetime.now(dt.timezone.utc);staged=[];failed=[];raw=b'';status=''
    try:
        with tempfile.TemporaryDirectory() as td:
            rawpath=Path(td)/'source.html'
            p=subprocess.run(['curl','--silent','--show-error','--max-time','45','--max-filesize',str(numeric.MAX_BYTES),'--write-out','%{http_code}','--output',str(rawpath),numeric.ROOT+RID+'.html'],capture_output=True,text=True,timeout=55)
            status=p.stdout.strip();raw=rawpath.read_bytes() if rawpath.exists() else b''
            if p.returncode or status!='200':raise StageError('source request failed; no alternate route')
            f=parse(raw,dt.datetime.now(dt.timezone.utc).isoformat())
            staged.append(previous.stage(f,out/'staged'))
    except (StageError,ValueError,StopIteration,AssertionError,UnicodeError,subprocess.TimeoutExpired) as exc:
        failed.append(dict(record_id=RID,http_status=status,source_bytes=len(raw),source_sha256=sha256_bytes(raw),error=numeric.safe_failure(exc)))
    r=dict(source=FCA_SOURCE,scope='one prior failed Great Portland RNS public corporate TR-1; same source digest and 11 indexed facts required; recovery not a new distinct notice',prior_receipt=OLD_RECEIPT,prior_failed_raw_sha256=OLD_SHA,license_url=numeric.TERMS,acceptable_use_policy_url=numeric.AUP,public_source_home=numeric.HOME,selected_records=1,attempted_records=1,attempted_ids=[RID],new_distinct_attempted_records=0,started_at=start.isoformat(),completed_at=dt.datetime.now(dt.timezone.utc).isoformat(),source_response_bytes=len(raw),source_response_sha256=sha256_bytes(raw),same_source_raw_sha256=(sha256_bytes(raw)==OLD_SHA),staged=staged,failed=failed,source_position_rows=len(staged),indexed_factual_crosscheck_rows=len(staged),indexed_factual_crosscheck_fields=11*len(staged),prior_notice_exclusion_count=189,censored_current_observations=0,quarantine_rows=len(staged),selection_denominator=1,market_denominator=None,canonical_eligible_rows=0,canonical_merge_performed=False,raw_payload_redistributed=False)
    cp.write_bytes(numeric.encode(r));return r
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();r=acquire(a.output);print(json.dumps(r,sort_keys=True,indent=2))
    if not r['staged']:raise SystemExit('No validated source observations; diagnostic receipt retained')
