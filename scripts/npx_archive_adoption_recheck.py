#!/usr/bin/env python3
"""Reconcile newly shared calendar N-PX originals with already retained isolated
originals and the immutable candidate's exact filing dispositions. Read-only
shared sources. No SEC retrieval/candidate rebuild. A non-adopted change fails
closed and requires a targeted successor, not a claimed reconciliation.
"""
import argparse,collections,gzip,hashlib,json,pathlib,re,subprocess,tarfile,tempfile,time,xml.etree.ElementTree as ET
import npx_range_index as ix
if not __debug__:raise RuntimeError('integrity assertions must be enabled')
INDEX_SHA='6d8afd854434b2449f12bb85ce6d950cf1d61718c37eab00448903a484646efc'
GAP_SHA='4f56a33f5023b89ac862ac7e34635e215030694760485019dab75e3284edb59e'
STEM='npx-range-filings-investor'
RELEASE='npx-serving-candidate-52160609707-1'

def sha(b):return hashlib.sha256(b).hexdigest()
def git(b):return hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()
def relevant(x):return {k:v for k,v in x.items() if v.get('form') in ('N-PX','N-PX/A') and v.get('filing_date','').startswith('2026-')}
def checked_state(path,pin):
    b=pathlib.Path(path).read_bytes();assert git(b)==pin
    return json.loads(gzip.decompress(b)),{'git_blob':pin,'sha256':sha(b),'bytes':len(b)}
def run(previous,current,previous_pin,current_pin,main_commit,gap,originals,index,root,meta,out):
    a,ap=checked_state(previous,previous_pin);b,bp=checked_state(current,current_pin);old,new=relevant(a),relevant(b)
    added=sorted(new.keys()-old.keys());removed=sorted(old.keys()-new.keys());changed=sorted(k for k in old.keys()&new.keys() if old[k]!=new[k]);assert not removed and not changed and 0<len(added)<=10,(added,removed,changed)
    gap_bytes=pathlib.Path(gap).read_bytes();assert sha(gap_bytes)==GAP_SHA;g=json.loads(gap_bytes)['captured'];assert len(g)==39
    assert set(added)<=g.keys(),'new independent intake requires targeted candidate'
    for k in new.keys()&g.keys():assert (new[k]['source'],new[k]['sha256'])==(g[k]['source'],g[k]['sha256'])
    assert set(old)|set(g)==set(new)|set(g) and len(set(new)|set(g))==12306
    assert all(v['status']=='archived' for v in new.values())
    idx_bytes=pathlib.Path(index).read_bytes();assert sha(idx_bytes)==INDEX_SHA;idx=json.loads(idx_bytes)
    route=next(r for r in idx['routes'] if (r['kind'],r['scope'])==('filings','investor'));pins={x['name']:x for x in route['assets']};m=json.loads(pathlib.Path(meta).read_text());assert m['id']==499930384 and m['tag_name']==RELEASE
    for n,v in pins.items():
        x=next(x for x in m['assets'] if x['name']==n);assert (x['size'],x['digest'])==(v['bytes'],'sha256:'+v['sha256'])
    root_obj=ix.root_open(pathlib.Path(root).read_bytes(),pins[STEM+'.root.json']['sha256']);assert root_obj['reader_pins']==idx['reader_pins'] and root_obj['archive_commit']==idx['archive_commit']
    out=pathlib.Path(out);out.mkdir(exist_ok=False);requests=[];cache={}
    def read(kind,off,n):
        name=STEM+('.bin' if kind=='data' else '.directory.bin');p=pins[name];assert 0<=off<off+n<=p['bytes'] and n<=8_000_000
        key=(name,off,n)
        if key in cache:return cache[key]
        with tempfile.TemporaryDirectory() as td:
            h=pathlib.Path(td)/'headers';f=pathlib.Path(td)/'body';t=time.monotonic()
            subprocess.run(['curl','-fsSL','--max-time','60','--retry','1','--max-filesize','8000000','-H','Accept-Encoding: identity','-H',f'Range: bytes={off}-{off+n-1}','-D',str(h),'-o',str(f),'https://github.com/cstrohwork/aibank/releases/download/'+RELEASE+'/'+name],check=True)
            head=h.read_text().strip().split('\n\n')[-1];assert re.search(r'^HTTP/\S+ 206\b',head,re.I) and re.search(fr'^content-range: bytes {off}-{off+n-1}/{p["bytes"]}\s*$',head,re.I|re.M)
            data=f.read_bytes();assert len(data)==n;cache[key]=data;(out/(name+f'.{off}.{n}.range')).write_bytes(data);requests.append({'asset':name,'offset':off,'bytes':n,'sha256':sha(data),'elapsed_seconds':round(time.monotonic()-t,3)});return data
    results=[]
    with tarfile.open(originals,'r:') as t:
        for k in added:
            rec=new[k];prior=g[k];member=t.getmember(k+'.txt.gz');assert member.isfile() and member.size==prior['archive_bytes'];z=t.extractfile(member).read();assert sha(z)==prior['gzip_sha256'];raw=gzip.decompress(z);assert len(raw)==rec['raw_bytes'] and sha(raw)==rec['sha256']
            doc=re.search(rb'<XML>\s*(.*?)\s*</XML>',raw,re.S|re.I);assert doc
            xml=ET.fromstring(doc.group(1));get=lambda name:next((x.text for x in xml.iter() if x.tag.split('}')[-1]==name),None)
            period=get('periodOfReport');assert period and re.fullmatch(r'\d{2}/\d{2}/\d{4}',period);period=period[6:]+'-'+period[:2]+'-'+period[3:5]
            key='cik:'+rec['cik'];q=ix.query(root_obj,period,key,read,100,0);assert q['total_observed_rows']<=100
            rows=[x for x in q['rows'] if x['accession']==k];assert len(rows)==1;row=rows[0]
            assert (row['source_url'],row['source_raw_sha256'],row['report_period'],row['report_type'],row['form'],row['filing_date'])==(rec['source'],rec['sha256'],period,get('reportType'),rec['form'],rec['filing_date'])
            if row['report_type']=='INSTITUTIONAL MANAGER NOTICE REPORT':assert row['disposition']=='notice_no_ballot' and row['as_filed_proposals']==row['annual_proposals']==0
            results.append({'accession':k,'partition':int(rec['cik'])%64,'retained_original_raw_bytes':len(raw),'retained_original_source_sha256':sha(raw),'adopted_shared_archive_asset_sha256':rec['release_asset_sha256'],'source_notice_explanation':get('noticeExplanation'),'candidate_ledger_row':row})
    rec={'scope':'Actual shared archive bytes and existing isolated source originals matched to exact immutable serving filing rows. No new acquisition or candidate population.','main_commit':main_commit,'previous_snapshot':ap|{'records':len(a),'calendar_npx':len(old)},'current_snapshot':bp|{'records':len(b),'calendar_npx':len(new)},'added':added,'removed':removed,'changed':changed,'shared_archived':len(new),'isolated_remaining':len(g.keys()-new.keys()),'unique_candidate':len(new.keys()|g.keys()),'all_shared_isolated_overlap_exact':True,'candidate_change_required':False,'adoptions':results,'serving_index_sha256':INDEX_SHA,'origin_ranges':requests}
    (out/'adoption-proof.json').write_text(json.dumps(rec,indent=2)+'\n');print(json.dumps(rec,indent=2))
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    for n in ('previous','current','previous_pin','current_pin','main_commit','gap','originals','index','root','meta','out'):a.add_argument('--'+n.replace('_','-'),dest=n,required=True)
    run(**vars(a.parse_args()))
