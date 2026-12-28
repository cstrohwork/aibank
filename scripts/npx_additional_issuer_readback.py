#!/usr/bin/env python3
"""Two additional exact CUSIP acceptance probes from the retained N-PX release.
No SEC requests, new release, writes to shared paths or canonical mappings.
All rows' exact source accession URL and SHA match independently retained
archive-state or isolated gap ledger; label variants remain as filed.
"""
import argparse,collections,gzip,hashlib,json,pathlib,re,subprocess,tempfile,time
import npx_range_index as ix
import npx_range_pack as p

if not __debug__:raise RuntimeError('Integrity assertions must be enabled for source readback')

INDEX_SHA='6d8afd854434b2449f12bb85ce6d950cf1d61718c37eab00448903a484646efc'
ARCHIVE_SHA='3b44cee3d7cec5b69fd08177bcf44e9dc09a26b6492cede93122ab95b0f0db62'
RELEASE='npx-serving-candidate-52160609707-1'
STEM='npx-range-proposals-security'
PERIOD='2026-06-30'

def sha(b):return hashlib.sha256(b).hexdigest()
def run(index_path,root_path,directory_path,archive_path,gap_path,release_path,output):
    index=pathlib.Path(index_path).read_bytes();assert sha(index)==INDEX_SHA
    idx=json.loads(index);route=next(r for r in idx['routes'] if (r['kind'],r['scope'])==('proposals','security'))
    assets={a['name']:a for a in route['assets']};meta=json.loads(pathlib.Path(release_path).read_text());assert meta['id']==499930384 and meta['tag_name']==RELEASE
    for n,a in assets.items():
        m=next(x for x in meta['assets'] if x['name']==n);assert (m['digest'],m['size'])==('sha256:'+a['sha256'],a['bytes'])
    r=pathlib.Path(root_path).read_bytes();d=pathlib.Path(directory_path).read_bytes();root=ix.root_open(r,assets[STEM+'.root.json']['sha256'])
    assert len(d)==root['index_bytes']==assets[STEM+'.directory.bin']['bytes'] and sha(d)==root['index_sha256']==assets[STEM+'.directory.bin']['sha256']
    assert root['reader_pins']==idx['reader_pins'] and root['source_commit']==idx['source_commit'] and root['archive_commit']==idx['archive_commit']
    assert p.sha(pathlib.Path(archive_path))==ARCHIVE_SHA
    with gzip.open(archive_path) as f:archive=json.load(f)
    gap_raw=pathlib.Path(gap_path).read_bytes();assert sha(gap_raw)=='4f56a33f5023b89ac862ac7e34635e215030694760485019dab75e3284edb59e'
    gap=json.loads(gap_raw)['captured'];assert len(gap)==39 and len(gap.keys()&archive.keys())==3
    for acc in gap.keys()&archive.keys():assert (gap[acc]['source'],gap[acc]['sha256'])==(archive[acc]['source'],archive[acc]['sha256'])
    output=pathlib.Path(output);output.mkdir(exist_ok=False);events=[]
    def save(n,off,data,origin=None):
        path=output/(n+f'.{off}.{len(data)}.range');path.write_bytes(data)
        events.append({'asset':n,'offset':off,'bytes':len(data),'sha256':sha(data),'origin':origin or 'verified retained directory'})
    def directory_read(kind,off,n):
        assert kind=='index' and 0<=off<off+n<=len(d) and n<=4_000_000
        b=d[off:off+n];save(STEM+'.directory.bin',off,b);return b
    def fetch(off,n):
        name=STEM+'.bin';a=assets[name];assert 0<=off<off+n<=a['bytes'] and n<=8_000_000
        with tempfile.TemporaryDirectory() as td:
            h=pathlib.Path(td)/'headers';b=pathlib.Path(td)/'body';t=time.monotonic()
            url='https://github.com/cstrohwork/aibank/releases/download/'+RELEASE+'/'+name
            subprocess.run(['curl','-fsSL','--max-time','60','--retry','1','--max-filesize','8000000','-H','Accept-Encoding: identity','-H',f'Range: bytes={off}-{off+n-1}','-D',str(h),'-o',str(b),url],check=True)
            head=h.read_text().strip().split('\n\n')[-1];assert re.search(r'^HTTP/\S+ 206\b',head,re.I) and re.search(fr'^content-range: bytes {off}-{off+n-1}/{a["bytes"]}\s*$',head,re.I|re.M)
            data=b.read_bytes();assert len(data)==n;save(name,off,data,'actual retained GitHub release 206');events[-1]['elapsed_seconds']=round(time.monotonic()-t,3);return data
    result=[]
    for key in ('cusip:037833100','cusip:78409V104'):
        g=ix.read_bucket(root,PERIOD,key,directory_read);assert g and g['count']>100
        pages=ix.group_pages(root,g,0,(g['count']+99)//100,directory_read)
        batches=[];batch=[];off=end=None
        for pg in pages:
            o,n=pg['offset'],pg['length']
            if batch and (o!=end or o+n-off>8_000_000):batches.append((off,end,batch));batch=[]
            if not batch:off=o
            end=o+n;batch.append(pg)
        if batch:batches.append((off,end,batch))
        ids=set();sources=set();labels=collections.Counter();sources_by_origin=collections.Counter();selected=[];rows=0;sequence=hashlib.sha256();first_page_sha=None
        for off,end,ps in batches:
            data=fetch(off,end-off)
            for pg in ps:
                start=pg['offset']-off;f=data[start:start+pg['length']];assert sha(f)==pg['sha256'];raw=gzip.decompress(f);assert len(raw)<=8_000_000 and sha(raw)==pg['raw_sha256']
                vals=json.loads(raw);assert len(vals)==pg['rows']
                if first_page_sha is None:first_page_sha=sha(raw)
                sequence.update(raw)
                for row in vals:
                    assert row['security_id']==key and row['report_period']==PERIOD
                    acc=row['accession'];ident=(acc,row['ordinal']);assert ident not in ids;ids.add(ident)
                    rec=archive.get(acc) or gap.get(acc);assert rec and rec['form'] in ('N-PX','N-PX/A') and rec['filing_date'].startswith('2026-')
                    assert (row['source_url'],row['source_raw_sha256'])==(rec['source'],rec['sha256']),(acc,row['source_raw_sha256'],rec['sha256'])
                    labels[row['issuer_name']]+=1;sources.add(acc);sources_by_origin['shared' if acc in archive else 'isolated']+=1;rows+=1
                    if len(selected)<3:selected.append({k:row[k] for k in ('accession','ordinal','issuer_name','security_id','source_url','source_raw_sha256')})
        assert rows==g['count']
        result.append({'security_id':key,'rows':rows,'distinct_accessions':len(sources),'verified_provenance_rows':sum(sources_by_origin.values()),'source_rows_by_archive':dict(sources_by_origin),'page_count':len(pages),'first_raw_page_sha256':first_page_sha,'uncompressed_frame_sequence_sha256':sequence.hexdigest(),'as_filed_labels':dict(labels),'sample_source_rows':selected})
        print(key,rows,len(sources),len(pages),flush=True)
    receipt={'scope':'Full exact CUSIP groups: all compressed/raw page hashes, exact scope/row count/unique accession-ordinal and archived source URL+SHA. No issuer consolidation, source-original row reparse or live coverage assertion.','release_id':meta['id'],'release_tag':RELEASE,'serving_index_sha256':INDEX_SHA,'directory_sha256':sha(d),'archive_state_sha256':ARCHIVE_SHA,'isolated_gap_ledger_sha256':sha(gap_raw),'report_period':PERIOD,'groups':result,'origin_ranges':events}
    (output/'additional-scope-proof.json').write_text(json.dumps(receipt,indent=2)+'\n');return receipt
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    for n in ('index_path','root_path','directory_path','archive_path','gap_path','release_path','output'):a.add_argument('--'+n.replace('_','-'),dest=n,required=True)
    run(**vars(a.parse_args()))
