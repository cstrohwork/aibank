#!/usr/bin/env python3
"""Independently match newly adopted shared release originals to isolated source
and immutable serving filing-ledger rows; no archive write or acquisition."""
import argparse,gzip,hashlib,json,pathlib,re,tarfile,xml.etree.ElementTree as ET
from npx_archive_adoption_recheck import GAP_SHA as GAP,INDEX_SHA as INDEX
from npx_held_row_review import get_header
import npx_voting as v
def sha(b):return hashlib.sha256(b).hexdigest()
def fs(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def run(archive,adoption,gap,isolated,shared,output):
    if not __debug__:raise RuntimeError('assertions required')
    if output.exists():raise FileExistsError(output)
    d=json.loads(adoption.read_bytes());state=json.loads(gzip.decompress(archive.read_bytes()));g=json.loads(gap.read_bytes())['captured']
    assert fs(gap)==GAP and fs(archive)==d['current_snapshot']['sha256'] and d['serving_index_sha256']==INDEX and not d['candidate_change_required']
    assert set(d['added'])=={a['accession'] for a in d['adoptions']}
    pins={fs(p):p for p in shared};assert len(pins)==len(shared) and all(p.stat().st_size<70_000_000 for p in pins.values())
    results=[]
    with tarfile.open(isolated,'r:') as iso:
        for a in sorted(d['adoptions'],key=lambda x:x['accession']):
            k=a['accession'];src=state[k];old=g[k];r=a['candidate_ledger_row']
            assert src['status']=='archived' and src['release_asset_sha256']==a['adopted_shared_archive_asset_sha256'] and src['sha256']==old['sha256']==r['source_raw_sha256']
            with tarfile.open(pins[src['release_asset_sha256']],'r:') as t:
                ms=[x for x in t.getmembers() if x.name.endswith(src['raw_file'])];assert len(ms)==1 and ms[0].isfile() and ms[0].size==src['archive_bytes']
                shared_gz=t.extractfile(ms[0]).read()
            m=iso.getmember(k+'.txt.gz');assert m.isfile() and m.size==old['archive_bytes'];isolated_gz=iso.extractfile(m).read()
            assert sha(isolated_gz)==old['gzip_sha256']
            raw=gzip.decompress(shared_gz);assert len(raw)==src['raw_bytes']<=15_000_000 and raw==gzip.decompress(isolated_gz) and sha(raw)==src['sha256']
            assert (get_header(raw,'ACCESSION NUMBER'),get_header(raw,'CONFORMED SUBMISSION TYPE'),v.parse_date(get_header(raw,'FILED AS OF DATE')),v.parse_date(get_header(raw,'CONFORMED PERIOD OF REPORT')))==(k,r['form'],r['filing_date'],r['report_period'])
            period,typ,amend,status,rows=v.parse(raw)
            assert (period,typ,amend,status,len(rows))==(r['report_period'],r['report_type'],r['amendment_type'],r['parse_state'],r['as_filed_proposals'])
            c=ET.fromstring(re.findall(rb'<XML>\s*(.*?)\s*</XML>',raw,re.S|re.I)[0]);vals=[x.text.strip() for x in c.iter() if x.tag.rsplit('}',1)[-1]=='cik' and x.text];assert vals==[src['cik']]
            assert r['reporting_investor_id']=='cik:'+src['cik'] and r['source_url']==src['source']==old['source']
            results.append({'accession':k,'source_url':src['source'],'cik':src['cik'],'source_raw_sha256':sha(raw),'raw_bytes':len(raw),'shared_gzip_sha256':sha(shared_gz),'isolated_gzip_sha256':sha(isolated_gz),'gzip_bytes_exact':shared_gz==isolated_gz,'raw_bytes_exact':True,'report_period':period,'amendment_type':amend,'as_filed_rows':len(rows),'existing_annual_rows':r['annual_proposals'],'source_asset_sha256':src['release_asset_sha256']})
    out={'scope':'New shared archive tar bytes exactly match previously isolated raw submission and actual serving filing ledger (+3 adoption, no new population).','archive_sha256':fs(archive),'adoption_receipt_sha256':fs(adoption),'isolated_pack_sha256':fs(isolated),'shared_assets':[{'sha256':h,'bytes':p.stat().st_size} for h,p in pins.items()],'adopted_accessions':len(results),'source_ballots':sum(x['as_filed_rows'] for x in results),'new_annual_rows':0,'results':results}
    output.write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out,indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('archive','adoption','gap','isolated','output'):p.add_argument('--'+n,type=pathlib.Path,required=True)
    p.add_argument('--shared',type=pathlib.Path,action='append',required=True);run(**vars(p.parse_args()))
