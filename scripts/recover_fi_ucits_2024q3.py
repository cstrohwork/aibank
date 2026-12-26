#!/usr/bin/env python3
"""Offline recovery of the exact reviewed FI 2024Q3 failure artifact. No GET."""
import argparse,hashlib,json,zipfile
from pathlib import Path
from fetch_fi_ucits_vintage import select_link,check_license,sha,document,INDEX,LICENSE
from stage_fi_ucits import reviewed_mixed_members_2024q3,run
def recover(capture,output):
    raw=capture/'source.zip'; f=json.loads((capture/'failure.json').read_text())
    index=(capture/'index.html').read_bytes(); lic=(capture/'license.html').read_bytes()
    assert sha((capture/'failure.json').read_bytes())=='1c9120d2e2849f3edfeadca0635b4a471bae2a62bd83bfd43977c2aa20c433d2'
    assert f['state']=='rejected_source_no_rows_verified' and f['verified_position_observations']==0
    assert f['source_sha256']==sha(raw.read_bytes())=='83d5e4a51325226661489d94498bc4b68891b5668039b04d1b167aede0b89cc7' and f['source_bytes']==raw.stat().st_size==6294418
    assert sha(index)==f['source_index_sha256']=='e28f67964bf456adb284d84fdba69b595738620cfa81b8d7914755ab140bf087'
    assert sha(lic)==f['license_sha256']=='6bb259ee849d7055fbb1f552d2a5ea219ec86ce04d222d661fd1756801bcd44e'
    check_license(lic);u,t,date=select_link(index,'2024Q3')
    assert (u,t,date)==(f['source_url'],f['archive_latest_report_timestamp_text'],f['portfolio_as_of_date'])
    with zipfile.ZipFile(raw) as z:
        assert z.testzip() is None
        _,c=reviewed_mixed_members_2024q3(z)
    d={k:f[k] for k in ['source_url','source_index_url','source_index_sha256','license_sha256','quarter','portfolio_as_of_date','retrieved_at','archive_latest_report_timestamp_text','source_sha256','source_bytes']}
    d.update(expected_fund_files=c['distinct_xml_payloads'],expected_instrument_rows=c['distinct_payload_instrument_rows'])
    output.mkdir(parents=True,exist_ok=True)
    def keep(name,content):
        p=output/name
        if p.exists():
            assert p.read_bytes()==content, name+' immutable mismatch'
        else:p.write_bytes(content)
    keep('descriptor.json', (json.dumps(d,indent=2,sort_keys=True)+'\n').encode())
    for name in ['index.html','license.html','failure.json']:
        keep(name,(capture/name).read_bytes())
    r=run(raw,d,output/'staged')
    r['recovery_source_requests']=0
    r['prior_failed_capture_artifact_id']=17910905667
    keep('receipt.json',(json.dumps(r,indent=2,sort_keys=True,ensure_ascii=False)+'\n').encode())
    return r
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('capture',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    print(json.dumps(recover(a.capture,a.output),ensure_ascii=False))
