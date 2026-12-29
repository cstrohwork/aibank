"""Separate DOM replay, physical SQLite witness and ASCII-space-only review.
No producer, strict guard, XML parser or narrow overlay imports.
"""
import collections,gzip,hashlib,json,pathlib,re,sqlite3,sys
from xml.dom import minidom,Node
P=pathlib.Path
A='0001193125-26-346144';B='0001193125-26-375673';N='http://www.sec.gov/edgar/document/npxproxy/informationtable'
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def h(b):return hashlib.sha256(b).hexdigest()
def j(v):return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=True)
def children(n):return [x for x in n.childNodes if x.nodeType==Node.ELEMENT_NODE]
def literal(n):return ''.join(x.data for x in n.childNodes if x.nodeType in (Node.TEXT_NODE,Node.CDATA_SECTION_NODE))
def trimmed(n):return literal(n).strip()
def kv(n):return {x.localName:trimmed(x) for x in children(n) if not children(x)}
def tag(n):return n.namespaceURI,n.localName
def attrs(n):return sorted((x.namespaceURI,x.localName,x.value) for x in n.attributes.values() if x.namespaceURI!='http://www.w3.org/2000/xmlns/')
def tree(n):return [tag(n),attrs(n),trimmed(n),[tree(x) for x in children(n)]]
def splits(n):return [kv(x) for x in n.getElementsByTagNameNS(N,'voteRecord')]
def ro(p):return sqlite3.connect(p.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
def collapse_space(s):
 out=[]
 for c in s:
  if c!=' ' or not out or out[-1]!=' ':out.append(c)
 return ''.join(out)
def parse(p,expected):
 z=p.read_bytes();raw=gzip.decompress(z);assert h(z)==expected['gzip_sha256'] and h(raw)==expected['raw_sha256']
 roots=[]
 for b in re.findall(rb'<XML>\s*(.*?)</XML>',raw,re.S|re.I):
  assert not re.search(rb'<!DOCTYPE|<!ENTITY',b,re.I);roots.append(minidom.parseString(b).documentElement)
 assert [x.localName for x in roots]==['edgarSubmission','proxyVoteTable']
 return roots[0],list(roots[1].getElementsByTagNameNS(N,'proxyTable'))
def run(prev,proofpath):
 d=json.loads(proofpath.read_text())
 for f,w in d['prior_artifact_pins'].items():assert sha(prev/f)==w
 assert sha(prev/'p35.sqlite')==d['physical_partition']['database_sha256']
 x,y=(parse(prev/'originals'/f'{a}.txt.gz',d['source_pins'][a]) for a in (A,B));assert len(x[1])==len(y[1])==1005
 deltas=[];counts=collections.Counter();managers=collections.Counter();digests=[]
 with ro(prev/'p35.sqlite') as ph,ro(prev/'restatement-review.sqlite') as side:
  arows,brows=[ph.execute('select ordinal,raw_fields from proposals where accession=? order by ordinal',(a,)).fetchall() for a in (A,B)]
  asplit,bsplit=[ph.execute('select ordinal,split_ordinal,raw_fields from vote_splits where accession=? order by ordinal,split_ordinal',(a,)).fetchall() for a in (A,B)]
  assert len(arows)==len(brows)==len(asplit)==len(bsplit)==1005
  for i,(a,b) in enumerate(zip(x[1],y[1]),1):
   # Pairwise compare full child tree at exact path, not arbitrary field name.
   aa=children(a);bb=children(b);add=[z for z in bb if tag(z) in [(N,'isin'),(N,'voteSource')]]
   assert len(add)==2 and {tag(z) for z in add}=={(N,'isin'),(N,'voteSource')} and not any(tag(z) in [(N,'isin'),(N,'voteSource')] for z in aa)
   bb=[z for z in bb if z not in add]
   assert tag(a)==tag(b)==(N,'proxyTable') and attrs(a)==attrs(b) and trimmed(a)==trimmed(b) and len(aa)==len(bb)
   for u,v in zip(aa,bb):
    assert tag(u)==tag(v) and attrs(u)==attrs(v)
    if tree(u)!=tree(v):
     assert tag(u)==(N,'voteDescription') and not children(u) and not children(v)
     old,new=literal(u),literal(v);assert old!=new and collapse_space(old)==new
     deltas.append({'ordinal':i,'original':old,'successor':new})
   assert arows[i-1][0]==brows[i-1][0]==i and json.loads(arows[i-1][1])==kv(a) and json.loads(brows[i-1][1])==kv(b)
   assert splits(a)==splits(b)==[json.loads(asplit[i-1][2])]==[json.loads(bsplit[i-1][2])] and asplit[i-1][:2]==bsplit[i-1][:2]==(i,1)
   counts[kv(b)['voteSource']]+=1;managers.update(s['managementRecommendation'] for s in splits(b))
   digests.append(h(j((arows[i-1],brows[i-1],asplit[i-1],bsplit[i-1])).encode()))
  assert deltas==d['exact_deltas'] and [v['ordinal'] for v in deltas]==[304,*range(899,911)] and counts=={'ISSUER':926,'SECURITY HOLDER':79}
  assert side.execute('select decision,admission from restatement_scope where successor=?',(B,)).fetchone()==('hold_for_restatement_scope',0)
  for a in (A,B):
   assert ph.execute('select count(*) from annual_votes where accession=?',(a,)).fetchone()==(0,)
   assert ph.execute('select count(*) from vote_eligibility where accession=?',(a,)).fetchone()==(0,)
   assert side.execute('select canonical_admissions,annual_admissions from filing_scope where accession=?',(a,)).fetchone()==(0,0)
  assert ph.execute('select count(distinct security_id) from proposals where accession=?',(B,)).fetchone()==(82,)
 assert d['annual_admissions']==d['canonical_admissions']==0 and d['legacy_hold_preserved'] and not d['production']
 return {'method':'Independent DOM exact-path child tree comparison + sequential ASCII space scanner; physical SQL original and successor full row replay (no overlay or producer import)','paired_proposals':1005,'paired_splits':1005,'changed_description_ordinals':len(deltas),'exact_non_added_payload_ordinals':1005-len(deltas),'non_whitespace_changes':0,'sponsors':dict(counts),'reported_management_alignment':dict(managers),'paired_sql_source_chain_sha256':h('\n'.join(digests).encode()),'proof_sha256':sha(proofpath),'literal_CUSIP_keys':82,'annual_admissions':0,'canonical_admissions':0,'eligible_denominators':0,'production_release':False}
if __name__=='__main__':print(json.dumps(run(P(sys.argv[1]),P(sys.argv[2])),indent=2))
