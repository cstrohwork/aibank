#!/usr/bin/env python3
"""Zero source GET recovery from exact authorized factual cells of artifact 17884798854."""
from __future__ import annotations
import argparse,json,tempfile,shutil
from pathlib import Path
from stage_nzsf_r41 import parse_tables,stage_from_capture,sha256_bytes,StageError
ORIGINAL_ARTIFACT=17884798854
ORIGINAL_RECEIPT_SHA='f66a3cf21a1d2b18d7fec0c3f30f51066cebed43c0ba31ff4a2a382bc3683dc5'
CELL_CAPTURE_SHA='4e9120c70a1a26eb1267f99178a40c01cc54b01342efa6536d002b40edc5429a'
WORKBOOK_SHA='40abf42a78c4a5678267119176541597f57e40112d98a9ed5d63b06e0e9a9d03'
def write(path,obj):path.write_text(json.dumps(obj,ensure_ascii=False,sort_keys=True,indent=2)+'\n')
def run(original,out):
    out.mkdir(parents=True,exist_ok=True)
    p=original/'receipt.json';c=original/'redacted_table_capture.json'
    rb,cb=p.read_bytes(),c.read_bytes()
    if sha256_bytes(rb)!=ORIGINAL_RECEIPT_SHA or sha256_bytes(cb)!=CELL_CAPTURE_SHA:
        raise StageError('source checkpoint digest changed')
    receipt=json.loads(rb);capture=json.loads(cb);d=capture['descriptor'];cells=capture['cells']
    if receipt['status']!='failure' or receipt['error']!='missing equity sheets' or receipt['source_requests']!=3:
        raise StageError('wrong acquisition receipt')
    term,index,workbook=receipt['requests']
    if any(x['http_status']!=200 or x['bytes']<=0 for x in receipt['requests']):
        raise StageError('source acquisition unverified')
    assert d['original_workbook_sha256']==WORKBOOK_SHA==workbook['sha256']
    assert d['source_license_sha256']==term['sha256'] and d['source_index_sha256']==index['sha256']
    assert d['original_workbook_bytes']==workbook['bytes'] and d['retrieved_at']==workbook['retrieved_at']
    assert d['portfolio_as_of_date']=='2025-06-30' and d['reported_index_upload_date']=='2025-10-22'
    assert all(s in ('Global Equities','NZ Equities') for s,_,_ in cells)
    assert all(len(v)==6 and (not v[5] or i==6 and v[5]=='GICSIndustry Descr') for s,i,v in cells if s=='Global Equities')
    assert all(len(v)==7 for s,i,v in cells if s=='NZ Equities')
    t=parse_tables(cells,d['portfolio_as_of_date'])
    assert len(t['global_rows'])==1138 and len(t['nz_subset_rows'])==50
    assert t['global_grand_total']['value_nzd']=='45217523476.76' and t['global_grand_total']['raw_value']=='45217523476.760101'
    assert t['nz_subset_total']['value_nzd']=='3154566199.79'
    missing=[x for x in t['nz_subset_rows'] if x['reported_ownership_pct'] is None]
    assert len(missing)==1 and missing[0]['reported_name']=='Xero Ltd' and missing[0]['row']==55
    d=dict(d,expected_global_rows=1138,expected_nz_subset_rows=50,expected_global_total_nzd='45217523476.76',
           source_factual_cell_capture_sha256=CELL_CAPTURE_SHA,source_capture_artifact_id=ORIGINAL_ARTIFACT)
    shutil.copyfile(c,out/c.name);shutil.copyfile(p,out/'original_receipt.json');write(out/'descriptor.json',d)
    _,r=stage_from_capture(cells,capture['workbook_metadata_modified_at'],out/'staged',d)
    with tempfile.TemporaryDirectory() as td:
        root=Path(td);_,r2=stage_from_capture(cells,capture['workbook_metadata_modified_at'],root,d)
        assert r==r2
        files=[x for x in (out/'staged').rglob('*') if x.is_file()]
        assert len(files)==7 and all(x.read_bytes()==(root/x.relative_to(out/'staged')).read_bytes() for x in files)
        _,r3=stage_from_capture(cells,capture['workbook_metadata_modified_at'],out/'staged',d);assert r==r3
    final={**receipt,'status':'verified_source_factual_stage_only','source_requests':3,'recovery_source_requests':0,
        'source_documents':1,'position_observations':1138,'canonical_eligible':0,'original_artifact_id':ORIGINAL_ARTIFACT,
        'original_receipt_sha256':ORIGINAL_RECEIPT_SHA,'redacted_table_capture_sha256':CELL_CAPTURE_SHA,
        'source_manifest_checks':6,'fresh_offline_replay_files':7,'result':r,'source_denominator_scope':'1138 actual direct-equity source rows in selected workbook',
        'blank_nz_ownership_pct_rows':1,'explicit_nz_ownership_pct_rows':49,'native_currency':None,'valuation_currency':'NZD',
        'issuer_test_missing_is_unavailable_not_zero':True,'recoveries':['list source row iterator before capture/parse','grand total binary floating noise only, retained exact original raw','blank Xero ownership fraction remains null, no denominator inferred']}
    final.pop('error');final.pop('error_type');write(out/'receipt.json',final)
    print(json.dumps(final,sort_keys=True,ensure_ascii=False))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('original',type=Path);p.add_argument('output',type=Path);a=p.parse_args();run(a.original,a.output)
