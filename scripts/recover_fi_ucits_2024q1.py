#!/usr/bin/env python3
"""Offline recovery of the exact reviewed FI 2024Q1 failure artifact. No GET."""
import argparse,hashlib,json,zipfile
from pathlib import Path
from fetch_fi_ucits_vintage import select_link,check_license,sha,document,INDEX,LICENSE
from stage_fi_ucits import reviewed_mixed_members_2024q1,run
def recover(capture,output):
    raw=capture/'source.zip'; f=json.loads((capture/'failure.json').read_text())
    index=(capture/'index.html').read_bytes(); lic=(capture/'license.html').read_bytes()
    assert sha((capture/'failure.json').read_bytes())=='e0d0a719a667e9d0275915b0c8e0b0e0b048fef6cbf8d0704a80e2efdab1ec96'
    assert f['state']=='rejected_source_no_rows_verified' and f['verified_position_observations']==0
    assert f['source_sha256']==sha(raw.read_bytes())=='c9e4dc15464b65ed8a1b1f831eb959d99d563e1997657fd6dcd5cfc9c55e33bf' and f['source_bytes']==raw.stat().st_size==6416719
    assert sha(index)==f['source_index_sha256']=='d08dd3d85ca200873022a7027957f4fa720aac32eb57c03b114e211effdfecae'
    assert sha(lic)==f['license_sha256']=='bfb6ac507a8881ac11088299c6ced4fa33872d9c2aa0b48f6213f654af7da499'
    check_license(lic);u,t,date=select_link(index,'2024Q1')
    assert (u,t,date)==(f['source_url'],f['archive_latest_report_timestamp_text'],f['portfolio_as_of_date'])
    with zipfile.ZipFile(raw) as z:
        assert z.testzip() is None
        _,c=reviewed_mixed_members_2024q1(z)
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
    r['prior_failed_capture_artifact_id']=17915896161
    keep('receipt.json',(json.dumps(r,indent=2,sort_keys=True,ensure_ascii=False)+'\n').encode())
    return r
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('capture',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    print(json.dumps(recover(a.capture,a.output),ensure_ascii=False))
