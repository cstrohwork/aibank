"""Cache-only targeted 13D/G provenance scan; not holdings or campaign intelligence."""
import collections, datetime, gzip, hashlib, io,json,pathlib,re,sqlite3,tarfile,xml.etree.ElementTree as ET,sys
P=pathlib.Path; base=P('run40'); base.joinpath('originals').mkdir(exist_ok=True)
def sha(x): return hashlib.sha256(x).hexdigest()
def fsha(p):
 with open(p,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def tag(e):return e.tag.rsplit('}',1)[-1]
def nodes(e,n):return [x for x in e.iter() if tag(x).lower()==n.lower()]
def val(e,n):
 x=nodes(e,n); return (x[0].text or '').strip() if len(x)==1 else ''
def iso(s):
 for fmt in ('%m/%d/%Y','%Y-%m-%d','%Y%m%d'):
  try:return datetime.datetime.strptime(s,fmt).date().isoformat()
  except ValueError:pass
 return None
def sgml_field(b,name):
 m=re.search(rb'^'+re.escape(name.encode())+rb':\s*([^\r\n]+)',b,re.M); return m.group(1).strip().decode() if m else ''
def one_header_subject(b):
 subs=re.findall(rb'^SUBJECT COMPANY:\s*(.*?)(?=^FILED BY:|^SUBJECT COMPANY:|\Z)',b,re.M|re.S)
 if len(subs)!=1:return None
 s=subs[0]; c=re.findall(rb'CENTRAL INDEX KEY:\s*([0-9]{10})',s)
 return c[0].decode() if len(c)==1 else None
def parse(raw,r):
 head=raw.split(b'</SEC-HEADER>',1)[0]
 if sgml_field(head,'ACCESSION NUMBER')!=r['accession'] or sgml_field(head,'CONFORMED SUBMISSION TYPE')!=r['form'] or iso(sgml_field(head,'FILED AS OF DATE'))!=r['filing_date']:
  return [],'source_header_mismatch'
 subject=one_header_subject(head)
 if not subject:return [],'ambiguous_subject_header'
 docs=[]
 for m in re.findall(rb'<XML>\s*(.*?)\s*</XML>',raw,re.S):
  try:e=ET.fromstring(m.strip())
  except ET.ParseError:continue
  if tag(e)=='edgarSubmission' and val(e,'submissionType')==r['form']:docs.append(e)
 if len(docs)!=1:return [],'structured_submission_unavailable_or_ambiguous'
 h=nodes(docs[0],'coverPageHeader')
 if len(h)!=1:return [],'cover_header_ambiguous'
 h=h[0]; info=nodes(h,'issuerInfo')
 if len(info)!=1:return [],'issuer_info_ambiguous'
 info=info[0]; ck=val(info,'issuerCik'); nm=val(info,'issuerName'); cls=val(h,'securitiesClassTitle')
 cs=[(x.text or '').strip().upper() for x in info.iter() if tag(x).lower() in ('issuercusipnumber','issuercusip')]
 ev=iso(val(h,'eventDateRequiresFilingThisStatement') or val(h,'dateOfEvent'))
 if ck!=subject or not nm or not cls or not cs or not ev or ev>r['filing_date']:
  return [],'subject_class_event_or_date_invalid'
 # Multiple CUSIPs under one class title lack per-security assignment; hold all.
 if len(cs)!=1:return [],'multiple_cover_cusips_hold'
 return [{'cusip':cs[0],'subject_cik':ck,'subject_name':nm,'security_class':cls,'event_date':ev,'filing_date':r['filing_date'],'accession':r['accession'],'form':r['form'],'source_url':r['source'],'raw_sha256':r['sha256'],'asset_sha256':r['release_asset_sha256'],'member':r['raw_file']}],None
def main():
 src=sqlite3.connect('file:run39/identity-review.sqlite?mode=ro&immutable=1',uri=True)
 ids={x[0] for x in src.execute('select distinct cusip from source_security')}
 target=re.compile(rb'(?<![0-9A-Z])(?:'+b'|'.join(re.escape(x.encode()) for x in sorted(ids))+rb')(?![0-9A-Z])')
 index=json.load(open(base/'cache-index.json')); tars=[]; matched=[]; holds=[]; metrics=collections.Counter(); reasons=collections.Counter(); rows={}
 for name,rr in sorted(index['avail'].items()):
  candidates=[r for r in rr if r['form'].startswith('SCHEDULE 13')]
  if not candidates:continue
  paths=index['tar_paths'][name]; file=next((p for p in paths if pathlib.Path(p).exists()),None)
  expected={r['release_asset_sha256'] for r in candidates}
  assert file and len(expected)==1 and fsha(file)==next(iter(expected)),name
  asset={'asset_name':name,'asset_sha256':next(iter(expected)),'asset_bytes':P(file).stat().st_size,'source_url':candidates[0]['release_asset_url'],'archive_schedule_members':len(candidates),'scanned_members':0,'raw_hash_verified_members':0,'matched_cover_members':0}
  with tarfile.open(file) as t:
   members=collections.defaultdict(list)
   for m in t:members[m.name].append(m)
   for r in candidates:
    a=r['accession']; mem=members.get(r['raw_file'],[])
    metrics['planned']+=1
    if len(mem)!=1 or not mem[0].isfile() or mem[0].size!=r['archive_bytes']:
     holds.append({'accession':a,'asset':name,'reason':'member_missing_or_size_mismatch'});reasons['member_missing_or_size_mismatch']+=1;continue
    # explicit 8MB uncompressed bound from actual indexed max 7,123,557
    if r['raw_bytes']>8*1024*1024 or r['archive_bytes']>8*1024*1024:
     holds.append({'accession':a,'asset':name,'reason':'size_hold'});reasons['size_hold']+=1;continue
    compressed=t.extractfile(mem[0]).read()
    with gzip.GzipFile(fileobj=io.BytesIO(compressed)) as f:raw=f.read(8*1024*1024+1)
    metrics['read']+=1;asset['scanned_members']+=1
    if len(raw)!=r['raw_bytes'] or sha(raw)!=r['sha256']:
     holds.append({'accession':a,'asset':name,'reason':'raw_hash_mismatch'});reasons['raw_hash_mismatch']+=1;continue
    metrics['hash_verified']+=1;asset['raw_hash_verified_members']+=1
    # Scan all docs, not just literal text hits; exact structured cover required.
    # For speed exclude nonmatching unbroken tokens after full hash. Structured CUSIPs contain contiguous standard identifiers.
    found=set(x.decode() for x in target.findall(raw))
    if not found:continue
    metrics['literal_hits']+=1
    obs,reason=parse(raw,r)
    if reason:
     holds.append({'accession':a,'asset':name,'reason':reason,'target_tokens':sorted(found)});reasons[reason]+=1;continue
    obs=[x for x in obs if x['cusip'] in ids]
    if not obs:
     metrics['non_cover_literal_hit']+=1
     continue
    metrics['cover_member_matches']+=1;asset['matched_cover_members']+=1
    assert a not in rows
    rows[a]=dict(r,local_member=f'originals/{a}.txt.gz',compressed_sha256=sha(compressed))
    (base/'originals'/f'{a}.txt.gz').write_bytes(compressed)
    matched.extend(obs)
  tars.append(asset)
  print(name,asset['archive_schedule_members'],asset['matched_cover_members'],flush=True)
 # excluded 13D/G raw only as evidence, no beneficial ownership quantities or results
 result={'metrics':dict(metrics),'holds_by_reason':dict(reasons),'assets':tars,'cover_observations':matched,'target_token_holds':holds,'source_members':rows}
 (base/'scan.json').write_text(json.dumps(result,indent=2)+'\n')
 print('TOTAL',dict(metrics),'holds',dict(reasons),'distinct',len({r['cusip'] for r in matched}),flush=True)
if __name__=='__main__':main()
