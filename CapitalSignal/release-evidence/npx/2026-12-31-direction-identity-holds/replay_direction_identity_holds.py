"""Targeted exact-source replay of previously held nonstandard directions and missing
reported CUSIPs in the Advanced Series Trust 2026 restatement. No source/SQL
mutation, no security mapping, no effective amendment or annual admission."""
import argparse,collections,decimal,gzip,hashlib,json,pathlib,re,sqlite3,sys,tarfile,tempfile,time,xml.etree.ElementTree as ET
from verify_retained_atom_roster import need,sha,packed,read_asset
from stream_archive_pins import verify,select_json
from replay_large_restated_families import tag,plain,vals,tree
ORIGINAL='0000814679-26-000086'
AMENDMENT='0000814679-26-000098'
def ro(path):return sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)
def checksum(path):
 with path.open('rb') as fp:return hashlib.file_digest(fp,'sha256').hexdigest()
def key(fields,scope):
 # Context comparison deliberately excludes CUSIP only. An equal key is not an adjudicated security or proposal match.
 return sha(packed([[fields.get(k) for k in ('issuerName','isin','figi','meetingDate','voteDescription','voteSource')],scope]))
def node_data(n):
 d=plain(n);sp=[plain(x) for x in n.iter() if tag(x.tag)=='voteRecord']
 scope={'series':sorted(vals(n,'voteSeries')),'manager':sorted(vals(n,'voteManager'))}
 return {'fields':d,'splits':sp,'scope':scope,'context_sha256':key(d,scope),'content_sha256':sha(packed(tree(n)))}
def stream(source,record,scanner,accept):
 s=scanner(source);headers=covers=ordinal=0
 opening=re.compile(rb'<SEC-HEADER>|<XML>',re.I)
 while (marker:=s.until(opening,required=False)) is not None:
  if marker==b'<SEC-HEADER>':
   headers+=1;s.until(re.compile(rb'</SEC-HEADER>',re.I));continue
  with tempfile.TemporaryFile() as doc:
   tail=b'';started=False
   def sink(chunk):
    nonlocal tail,started
    need(not re.search(rb'<!DOCTYPE|<!ENTITY',tail+chunk,re.I),'unsupported XML declaration')
    tail=(tail+chunk)[-16:]
    if not started:chunk=chunk.lstrip();started=bool(chunk)
    doc.write(chunk)
   s.until(re.compile(rb'</XML>',re.I),sink);doc.seek(0)
   st=[];kind=None
   for ev,n in ET.iterparse(doc,events=('start','end')):
    if ev=='start':
     st.append(n)
     if len(st)==1:kind=tag(n.tag);covers+=int(kind=='edgarSubmission')
     continue
    if len(st)==2 and kind=='proxyVoteTable':
     if tag(n.tag)=='proxyTable':ordinal+=1;accept(ordinal,n)
     st[0].remove(n);n.clear()
    elif len(st)==2 and kind!='edgarSubmission':st[0].remove(n);n.clear()
    st.pop()
 need(headers==covers==1 and s.size==record['raw_bytes'] and s.digest.hexdigest()==record['sha256'],'raw pin or document envelope mismatch')
 return ordinal
def pair_table():
 return collections.defaultdict(lambda:collections.defaultdict(lambda:{'count':0,'first_ordinal':None,'first_content_sha256':None}))
def add_pair(table,ordinal,d,content_sha):
 i=d.get('isin');c=d.get('cusip') or '[ABSENT]'
 x=table[i][c];x['count']+=1
 if x['first_ordinal'] is None:x.update(first_ordinal=ordinal,first_content_sha256=content_sha)
def disposition(original,current):
 # Multiset candidates retained: never pair ambiguous context or infer a missing identifier.
 if len(original)==0:return 'no_original_literal_context'
 if len(original)!=1 or current!=1:return 'duplicate_literal_context_held'
 return 'one_original_one_restatement_context_review_only'
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--prior',type=pathlib.Path,required=True);ap.add_argument('--sql',type=pathlib.Path,required=True);ap.add_argument('--archive',type=pathlib.Path,required=True);ap.add_argument('--parser',type=pathlib.Path,required=True);ap.add_argument('--out',type=pathlib.Path,required=True);args=ap.parse_args()
 sys.path.insert(0,str(args.parser));import npx_voting as n
 p=args.prior;out=args.out;now=time.monotonic();r=json.loads((p/'rows.json').read_text());current=json.loads((p/'current.json').read_text())
 archive_pin=verify(args.archive,current['pins']['archive_state.json.gz'])
 source,archive_count=select_json(args.archive,{ORIGINAL,AMENDMENT});need(all(source[a]==r[a] for a in source),'archive literal metadata mismatch')
 assets={a['accessions'][0]:a for a in json.loads((p/'assets.json').read_text())}; proofs={}
 for a in (ORIGINAL,AMENDMENT):
  z=assets[a];proofs.update(read_asset(p/'retained'/z['name'],z,[r[a]]))
  need(proofs[a]['raw_date_identity_and_cycle_match'] and proofs[a]['cover']['state']=='metadata_exact','cover/header pin mismatch')
 need(proofs[AMENDMENT]['cover']['fields']['amendment_type']==['RESTATEMENT'] and proofs[AMENDMENT]['cover']['fields']['amendment_no']==['1'],'not expected restatement')
 sig=json.loads((p/'evidence'/'strict-amendments.json').read_text());pin=next(s for s in sig if s['accession']==AMENDMENT)
 db=ro(args.sql);need(checksum(args.sql)==pin['sqlite_sha256'] and db.execute('PRAGMA integrity_check').fetchone()[0]=='ok' and not db.execute('PRAGMA foreign_key_check').fetchall(),'strict SQL pin')
 q=lambda sql,pars=():db.execute(sql,pars).fetchall()
 need(q('select count(*) from annual_votes')==[(0,)] and q('select count(*) from vote_eligibility')==[(0,)],'unapproved annual/eligible rows')
 ids={o:{'status':status,'reported_cusip':c,'reported_isin':i,'nested_token':token} for o,status,c,i,token in q('select ordinal,status,reported_cusip,reported_isin,isin_embedded_token from proposal_identifier_exceptions')}
 dirs=collections.defaultdict(list)
 for o,s,lit,amount,mg,classification in q("select c.ordinal,c.split_ordinal,s.how_voted,s.shares_voted,s.management_alignment,c.classification from vote_split_classifications c join vote_splits s using(accession,ordinal,split_ordinal) where c.classification='UNRESOLVED'"):
  dirs[o].append({'split_ordinal':s,'literal_normalized':lit,'quantity':amount,'management_alignment':mg,'classification':classification})
 need(len(ids)==420 and len(dirs)==41 and not set(ids)&set(dirs),'unexpected held partition')
 targets=set(ids)|set(dirs); isins={i['reported_isin'] for i in ids.values()};need(len(isins)==24,'unexpected ISIN roster')
 contexts=collections.Counter();amend_pairs=pair_table();original_pairs=pair_table();outrows={};old_contexts=collections.defaultdict(list)
 def direct_amend(ordinal,node):
  d=plain(node)
  if ordinal in targets or d.get('isin') in isins:
   data=node_data(node)
   if d.get('isin') in isins:add_pair(amend_pairs,ordinal,d,data['content_sha256'])
   if ordinal in targets:
    raw,security,issuer=q('select raw_fields,security_id,issuer_name from proposals where accession=? and ordinal=?',(AMENDMENT,ordinal))[0]
    sqlsplits=[json.loads(x[0]) for x in q('select raw_fields from vote_splits where accession=? and ordinal=? order by split_ordinal',(AMENDMENT,ordinal))]
    need(json.loads(raw)==d and sqlsplits==data['splits'] and issuer==d['issuerName'],'XML/SQL raw row mismatch')
    status,reported,split_sum,classified,unresolved,trusted,explicit=q('select status,reported_voted,split_sum,classified_voted,unresolved_direction_shares,trusted_voted,explicit_no_vote from proposal_vote_metrics where accession=? and ordinal=?',(AMENDMENT,ordinal))[0]
    v={'ordinal':ordinal,'source_url':r[AMENDMENT]['source'],'raw_sha256':r[AMENDMENT]['sha256'],**data,'security_id':security,'metrics':{'status':status,'reported':reported,'split_sum':split_sum,'classified':classified,'unresolved':unresolved,'trusted':trusted,'explicit_no_vote':explicit},'annual_admission':False,'eligible_shares':None,'non_voted_shares':None}
    if ordinal in ids:
     x=ids[ordinal];need(x['status']=='reported_cusip_missing' and d.get('cusip') in (None,'') and d.get('isin')==x['reported_isin'] and security is None and n.valid_isin(x['reported_isin']) and n.cusip_id(x['nested_token']) and x['reported_isin'][2:11]==x['nested_token'],'identity hold mismatch')
     v['identifier_hold']=x
    if ordinal in dirs:
     need(status=='unresolved_direction' and trusted is None and explicit==0 and len(dirs[ordinal])==1,'direction hold mismatch')
     for x in dirs[ordinal]:
      sp=data['splits'][x['split_ordinal']-1]
      need(sp.get('howVoted','').upper()=='TAKENOACTION' and x['literal_normalized']=='TAKENOACTION' and sp.get('managementRecommendation')==x['management_alignment']=='NONE' and decimal.Decimal(sp['sharesVoted'])==decimal.Decimal(x['quantity'])>0 and decimal.Decimal(reported)==decimal.Decimal(x['quantity']),'positive unresolved literal mismatch')
     v['direction_holds']=dirs[ordinal]
    outrows[ordinal]=v
 def open_source(a,accept):
  z=assets[a]
  with tarfile.open(p/'retained'/z['name'],'r') as tar,gzip.GzipFile(fileobj=tar.extractfile(r[a]['raw_file'])) as f:
   return stream(f,r[a],n.SubmissionScanner,accept)
 num_new=open_source(AMENDMENT,direct_amend);need(set(outrows)==targets and num_new==187706,'incomplete amendment source scan')
 target_keys={v['context_sha256'] for v in outrows.values()}
 def compare(a,ordinal,node):
  d=plain(node);scope={'series':sorted(vals(node,'voteSeries')),'manager':sorted(vals(node,'voteManager'))}
  k=key(d,scope)
  if k in target_keys:
   if a==AMENDMENT:contexts[k]+=1
   else:
    w=node_data(node);need(len(old_contexts[k])<100,'ambiguous literal context safety bound')
    old_contexts[k].append({'ordinal':ordinal,**w})
  if a==ORIGINAL and d.get('isin') in isins:add_pair(original_pairs,ordinal,d,sha(packed(tree(node))))
 # Re-open exact amendment, count all duplicate context keys; no ordinal pairing by assumption.
 need(open_source(AMENDMENT,lambda o,x:compare(AMENDMENT,o,x))==num_new,'amendment context census')
 num_old=open_source(ORIGINAL,lambda o,x:compare(ORIGINAL,o,x));need(num_old==187702,'original census')
 for row in outrows.values():
  k=row['context_sha256'];old=old_contexts[k];row['original_context_count']=len(old);row['amendment_context_count']=contexts[k];row['context_disposition']=disposition(old,contexts[k])
  row['original_context_candidates']=old;row['exact_original_content_count']=sum(x['content_sha256']==row['content_sha256'] for x in old)
  row['original_source_url']=r[ORIGINAL]['source'];row['original_raw_sha256']=r[ORIGINAL]['sha256']
  if 'identifier_hold' in row:row['identifier_hold']['canonical_security_id']=None
 receipt={'scope':'source-only held row evidence; no alias, identifier substitution, effective restatement or admission','archive_pin':archive_pin,'archive_metadata_keys':archive_count,'raw_proofs':proofs,'strict_sql_sha256':pin['sqlite_sha256'],'strict_sql_bytes':args.sql.stat().st_size,'strict_annual_rows':0,'strict_eligibility_rows':0,'source_ordinals':{ORIGINAL:num_old,AMENDMENT:num_new},'rows':list(outrows.values()),'literal_pair_roster':{ORIGINAL:original_pairs,AMENDMENT:amend_pairs},'source_only_direction_count':len(dirs),'source_only_identifier_count':len(ids),'context_dispositions':dict(collections.Counter(v['context_disposition'] for v in outrows.values())),'exact_old_content_dispositions':dict(collections.Counter(str(v['exact_original_content_count']) for v in outrows.values())),'positive_unresolved_reported_proposal_share_opportunities':str(sum(decimal.Decimal(x[0]['quantity']) for x in dirs.values())),'canonical_admission':False,'production_writes':False,'seconds':round(time.monotonic()-now,2)}
 db.close();out.write_text(json.dumps(receipt,indent=2,sort_keys=True)+'\n')
 print(json.dumps({k:v for k,v in receipt.items() if k not in ('rows','literal_pair_roster','raw_proofs')},indent=2),flush=True)
if __name__=='__main__':main()
