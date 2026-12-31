"""Independently match actual literal unresolved rows to existing as-filed SQL.
No mapping is installed; a narrow review-only frequency alias is simulated
against exact positive quantities and literal say-on-pay frequency proposals.
"""
import collections,gzip,hashlib,io,json,pathlib,sqlite3,sys,tarfile,xml.etree.ElementTree as ET
from decimal import Decimal
from verify_retained_atom_roster import need,sha,packed
keys=('0001135428-26-000244','0001908904-26-000006')
def extract(raw):
 def tag(s):return s.rsplit('}',1)[-1]
 def plain(n):return {tag(c.tag):(c.text or '').strip() for c in n if not list(c)}
 output=[];source_ordinal=0
 for section in raw.split(b'<XML>')[1:]:
  xml=section.split(b'</XML>',1)[0].strip();need(b'<!DOCTYPE' not in xml.upper() and b'<!ENTITY' not in xml.upper(),'unsafe xml')
  root=ET.fromstring(xml)
  if tag(root.tag)!='proxyVoteTable':continue
  for node in root:
   if tag(node.tag)!='proxyTable':continue
   source_ordinal+=1;d=plain(node);splits=[plain(v) for v in node.iter() if tag(v.tag)=='voteRecord']
   output.append({'source_ordinal':source_ordinal,'raw_fields':d,'splits':splits})
 return output
def run(p,parser):
 rs=json.loads((p/'rows.json').read_text());results=[]
 for k in keys:
  r=rs[k];tar=p/'retained'/r['release_asset_url'].split('/')[-1]
  with tarfile.open(tar,'r:') as t:raw=gzip.decompress(t.extractfile(r['raw_file']).read())
  need(len(raw)==r['raw_bytes'] and sha(raw)==r['sha256'],'source pin')
  original=extract(raw)
  db=parser.open_db(':memory:');parser.inventory(db,[(k,r)]);parser.ingest(db,k,raw)
  sql=db.execute("""SELECT p.ordinal,p.raw_fields,s.split_ordinal,s.raw_fields,m.status,m.reported_voted,m.trusted_voted
  FROM vote_split_classifications c JOIN vote_splits s USING(accession,ordinal,split_ordinal)
  JOIN proposals p USING(accession,ordinal) JOIN proposal_vote_metrics m USING(accession,ordinal)
  WHERE c.classification='UNRESOLVED' ORDER BY p.ordinal,s.split_ordinal""").fetchall()
  for ordinal,fields,i,sfields,status,parent,trusted in sql:
   f=json.loads(fields);sf=json.loads(sfields)
   matches=[x for x in original if x['raw_fields']==f and len(x['splits'])>=i and x['splits'][i-1]==sf]
   need(len(matches)==1,'literal row not uniquely matched')
   src=matches[0];need(status=='unresolved_direction' and trusted is None,'unexpected SQL status')
   literal=sf['howVoted'];qty=Decimal(sf['sharesVoted']);total=Decimal(f['sharesVoted'])
   need(qty==total and qty>0,'positive reconciled exact quantities required')
   base=parser.vote_metrics(f['sharesVoted'],f.get('sharesOnLoan'),src['splits']);need(base['status']==status,'base replay')
   proposed=None
   if literal.upper()=='3 YEAR':
    desc=f['voteDescription'].lower()
    need('frequency' in desc and ('compensation' in desc or 'pay' in desc),'frequency context missing')
    new=[dict(s,howVoted='THREE YEARS') if j==i else s for j,s in enumerate(src['splits'],1)]
    m=parser.vote_metrics(f['sharesVoted'],f.get('sharesOnLoan'),new)
    need(m['status']=='reconciled' and m['trusted_voted']==parent and m['split_classifications'][i-1][0]=='THREE_YEARS','prospective frequency classification failed')
    proposed={'review_only_alias':'THREE_YEARS','prospective_status':m['status'],'prospective_trusted_voted':m['trusted_voted'],'proposal_opposition_applicable':False,'annual_admission':False}
   elif literal.upper()=='DO NOT VOTE':
    need(base['split_classifications'][i-1][0]=='UNRESOLVED','unsupported non-vote direction accepted')
   else:raise ValueError('unknown literal')
   results.append({'accession':k,'source_url':r['source'],'source_sha256':r['sha256'],'source_ordinal':src['source_ordinal'],'sql_ordinal':ordinal,'split_ordinal':i,'literal_direction':literal,'literal_parent_reported_voted':f['sharesVoted'],'literal_split_reported_voted':sf['sharesVoted'],'literal_management_alignment':sf.get('managementRecommendation'),'proposal_description':f['voteDescription'],'direct_fields_sha256':sha(packed(src)),'existing_sql_status':status,'existing_trusted_voted':trusted,'prospective_review_only':proposed,'eligible_shares':None,'eligible_non_voted':None,'annual_admission':False})
  need(db.execute("SELECT count(*) FROM vote_eligibility").fetchone()[0]==0,'inferred eligibility')
  db.close()
 need(collections.Counter(r['literal_direction'].upper() for r in results)=={'DO NOT VOTE':9,'3 YEAR':2},'receipt coverage differs')
 return {'scope':'source-bound review-only; no code/SQL mutation/admission','rows':results,'rows_sha256':sha(packed(results)),'production_writes':False,'annual_admission':False}
if __name__=='__main__':
 p=pathlib.Path(sys.argv[1]);sys.path.insert(0,sys.argv[2]);import npx_voting
 x=run(p,npx_voting);(p/'evidence'/'unresolved-direction-replay.json').write_text(json.dumps(x,indent=2,sort_keys=True)+'\n');print(json.dumps(x,indent=2))
