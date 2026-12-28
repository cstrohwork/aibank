#!/usr/bin/env python3
"""Independent standard-library literal repeat check for six held fund rosters.
Exact repetitions remain distinct as-filed ordinals, no dedup or admission.
"""
import argparse,collections,gzip,hashlib,json,pathlib,re,tarfile,xml.etree.ElementTree as ET
def sha(x):return hashlib.sha256(x).hexdigest()
def fs(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def tag(n):return n.tag.rsplit('}',1)[-1]
def text(n):return (n.text or '').strip()
def fields(n):return {tag(x):text(x) for x in n if not len(x)}
def vals(n,t):return sorted({text(x) for x in n.iter() if tag(x)==t and text(x)})
def key(n):return json.dumps([fields(n),vals(n,'categoryType'),vals(n,'voteSeries'),[fields(x) for x in n.iter() if tag(x)=='voteRecord']],sort_keys=True,separators=(',',':'),ensure_ascii=False)
def run(review,archive,asset,output):
    if not __debug__:raise RuntimeError('assertions required')
    assert not output.exists()
    r=json.loads(review.read_bytes());assert fs(archive)==r['main_archive_sha256'] and r['retained_assets']==[{'sha256':fs(asset),'bytes':asset.stat().st_size}]
    state=json.loads(gzip.decompress(archive.read_bytes()));results=[]
    with tarfile.open(asset,'r:') as t:
        for g in r['groups']:
            if g['decision']['reasons']!=['duplicate_exact_series_ballot_rows']:continue
            for f in g['filings']:
                a=f['accession'];s=state[a];assert s['sha256']==f['source_raw_sha256'] and s['release_asset_sha256']==r['retained_assets'][0]['sha256']
                m=[x for x in t.getmembers() if x.name.endswith(s['raw_file'])];assert len(m)==1 and m[0].isfile() and m[0].size==s['archive_bytes']
                with t.extractfile(m[0]) as z,gzip.GzipFile(fileobj=z) as gz:raw=gz.read(s['raw_bytes']+1)
                assert len(raw)==s['raw_bytes'] and sha(raw)==s['sha256']
                docs=re.findall(rb'<XML>\s*(.*?)\s*</XML>',raw,re.S|re.I);assert len(docs)==len(re.findall(rb'<XML>',raw,re.I)) and not any(re.search(rb'<!DOCTYPE|<!ENTITY',d,re.I) for d in docs)
                roots=[ET.fromstring(d) for d in docs];cover,=[x for x in roots if tag(x)=='edgarSubmission']
                assert vals(cover,'reportType')==[f['report_type']] and vals(cover,'cik')==[f['cik']]
                for field,xml in [('is_amendment','isAmendment'),('amendment_no','amendmentNo'),('amendment_type','amendmentType')]:
                    v=vals(cover,xml);assert v==([f['amendment_header'][field]] if f['amendment_header'][field] else [])
                ballots=[y for x in roots if tag(x)=='proxyVoteTable' for y in x if tag(y)=='proxyTable']
                assert len(ballots)==f['ballots']
                first={};repeated=[];freq=collections.Counter()
                for i,n in enumerate(ballots,1):
                    assert not vals(n,'voteManager') and not vals(n,'otherManager')
                    k=key(n);freq[k]+=1
                    if k in first:repeated.append([first[k],i,sha(k.encode())])
                    else:first[k]=i
                assert len(repeated)==f['duplicate_exact_series_ballot_rows'],(a,len(repeated),f['duplicate_exact_series_ballot_rows'])
                # All source ordinals remain; equal literal fields are not proof
                # of distinct economic ballot identity or a dedup instruction.
                results.append({'cik':g['cik'],'accession':a,'source_url':s['source'],'raw_sha256':s['sha256'],'source_ballots':len(ballots),'exact_repeat_ordinals':len(repeated),'distinct_literal_keys':len(first),'repeat_groups':sum(n>1 for n in freq.values()),'repeated_ordinal_pairs_sha256':sha(json.dumps(repeated,separators=(',',':')).encode()),'first_three_pairs':repeated[:3],'admitted_rows':0})
    out={'scope':'Independent literal XML repeat evidence; no removal, selection, source intake or canonical admission. Distinct literal keys are not distinct economic votes.','review_sha256':fs(review),'filings':results,'source_rows':sum(x['source_ballots'] for x in results),'repeat_ordinals':sum(x['exact_repeat_ordinals'] for x in results),'repeat_groups':sum(x['repeat_groups'] for x in results),'annual_rows_added':0}
    output.write_text(json.dumps(out,indent=2)+'\n');print(json.dumps({k:v for k,v in out.items() if k!='filings'},indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('review','archive','asset','output'):p.add_argument('--'+n,required=True,type=pathlib.Path)
    run(**vars(p.parse_args()))
