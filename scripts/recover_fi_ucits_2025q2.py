#!/usr/bin/env python3
"""Offline recovery of the exact reviewed FI 2025Q2 failure artifact. No GET."""
import argparse,hashlib,json,zipfile
from pathlib import Path
from fetch_fi_ucits_vintage import select_link,check_license,sha,document,INDEX,LICENSE
from stage_fi_ucits import REVIEWED_MIXED_2025Q2_SHA,reviewed_mixed_members,run
def recover(capture,output):
    raw=capture/'source.zip'; f=json.loads((capture/'failure.json').read_text())
    index=(capture/'index.html').read_bytes(); lic=(capture/'license.html').read_bytes()
    assert sha((capture/'failure.json').read_bytes())=='e91127709f6fabe6e1784e4d55fc80effb651062978eeced8c4bc4d7fac131f2'
    assert f['state']=='rejected_source_no_rows_verified' and f['verified_position_observations']==0
    assert f['source_sha256']==sha(raw.read_bytes())==REVIEWED_MIXED_2025Q2_SHA and f['source_bytes']==raw.stat().st_size==6298824
    assert sha(index)==f['source_index_sha256']=='9be0f61e375afa69aabf8e98ab978104d6b33ae417db7da989026eaa0f93d396'
    assert sha(lic)==f['license_sha256']=='7c09280633546541d3ec124fa1fc561c9c3d32bf7a42f9656fc41136cfc46ecb'
    check_license(lic);u,t,date=select_link(index,'2025Q2')
    assert (u,t,date)==(f['source_url'],f['archive_latest_report_timestamp_text'],f['portfolio_as_of_date'])
    with zipfile.ZipFile(raw) as z:
        assert z.testzip() is None
        _,c=reviewed_mixed_members(z)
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
    r['prior_failed_capture_artifact_id']=17902452887
    keep('receipt.json',(json.dumps(r,indent=2,sort_keys=True,ensure_ascii=False)+'\n').encode())
    return r
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('capture',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    print(json.dumps(recover(a.capture,a.output),ensure_ascii=False))
