import argparse,importlib.util,zipfile,tarfile,gzip,io,json,hashlib,re,collections
from xml.etree import ElementTree as ET
from pathlib import Path
spec=importlib.util.spec_from_file_location('audit',Path(__file__).with_name('audit_international_pooled_march_scope_gate_r70.py'));a=importlib.util.module_from_spec(spec);spec.loader.exec_module(a)
ap=argparse.ArgumentParser();ap.add_argument('package',type=Path);ap.add_argument('output',type=Path);args=ap.parse_args();P=args.package
with P.open('rb') as f: assert hashlib.file_digest(f,'sha256').hexdigest()==a.PINS[3]
sha=lambda b:hashlib.sha256(b).hexdigest()
tag=lambda x:x.tag.rsplit('}',1)[-1].lower()
with zipfile.ZipFile(P) as z:
 fs={f['accession']:f for f in a.records(z,'stage/filings.jsonl.gz')}
 rows=collections.defaultdict(list)
 for n in z.namelist():
  if re.fullmatch(r'stage/rows-\d+\.jsonl\.gz',n):
   for r in a.records(z,n):
    if r['family']=='fund' and r['portfolio_date']=='2026-03-31':
     rows[r['accession']].append(r)
 conflicts=[r for rs in rows.values() for r in rs if a.valid_cusip(r['cusip_reported']) and any(a.valid_isin(i) and i[:2] in ('US','CA') and i[2:11]!=r['cusip_reported'] for i in r['all_reported_isins'])]
 print('literal valid embedded conflicts',len(conflicts),flush=True)
 raw=z.read('input/93b68adf5b9eda371d4345b4fab924f746db0123f65dbfc646d74c171527aa33.tar')
 assert sha(raw)=='93b68adf5b9eda371d4345b4fab924f746db0123f65dbfc646d74c171527aa33'
 counts=collections.Counter();keys=set();scopeacc=set()
 with tarfile.open(fileobj=io.BytesIO(raw)) as t:
  for r in conflicts:
   acc=r['accession'];f=fs[acc]
   b=t.extractfile(f['raw_member']).read();assert sha(b)==f['compressed_member_sha256'];xml=gzip.decompress(b);assert sha(xml)==f['source_sha256']
   docs=[m.group(1) for m in re.finditer(rb'<DOCUMENT>(.*?)</DOCUMENT>',xml,re.I|re.S) if re.search(rb'<TYPE>\s*NPORT-P\s*(?:[\r\n<])',m.group(1),re.I)]
   assert len(docs)==1
   root=ET.fromstring(re.search(rb'<XML>\s*(.*?)\s*</XML>',docs[0],re.I|re.S).group(1))
   pos=[x for x in root.iter() if tag(x)=='invstorsec'];assert len(pos)==f['source_position_count']
   x=pos[r['ordinal']-1];cs=[(q.text or '').strip().upper() for q in x if tag(q)=='cusip'];isn=[q for q in x if tag(q)=='isin']+[q for g in x if tag(g)=='identifiers' for q in g if tag(q)=='isin'];v={v.strip().upper() for q in isn for v in (q.text or '',q.attrib.get('value','')) if v.strip()}
   assert cs==[r['cusip_reported']] and v==set(r['all_reported_isins'])
   assert sha(ET.tostring(x,encoding='utf-8'))==r['raw_source_ordinal_xml_sha256']
   assert r['disposition']=='held' and 'cusip_isin_conflict' in r['holds']
   assert all(q['disposition']=='held' and 'whole_filing_valid_cusip_isin_conflict' in q['holds'] for q in rows[acc])
   counts['exact_raw_conflict_ordinals']+=1
   counts['raw_single_isin']+=len(v)==1
   keys.add(f"{acc}|{r['ordinal']}|{r['source_sha256']}")
   scopeacc.add(acc)
 counts['affected_whole_filing_scopes']=len(scopeacc)
 counts['whole_filing_held_ordinals']=sum(len(rows[x]) for x in scopeacc)
 assert counts['exact_raw_conflict_ordinals']==1 and counts['whole_filing_held_ordinals']==502
 result={'counts':dict(counts),'scope_pointer_digest':a.digest_items(keys),'source_raw_sha256':sha(raw),'canonical_writes':0}
 args.output.write_text(json.dumps(result,sort_keys=True,indent=2)+'\n')
 print(json.dumps(result),flush=True)
