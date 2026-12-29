"""Generate a non-admitting exact successor roster + governance metric witness.

No annual view, no eligible-denominator invention, no inference of management
alignment by comparing the proposal direction to a recommendation. The source
field is the reported alignment. Historical dissent is not a risk score.
"""
import collections,decimal,hashlib,json,pathlib,sqlite3,sys
P=pathlib.Path;D=decimal.Decimal
PAIR={'0001193125-26-375076':('0001193125-26-360952',32),'0001193125-26-375673':('0001193125-26-346144',35)}
def ro(p):return sqlite3.connect(p.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
def hashfile(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def canonical(v):return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=True)
def dec(v):return None if v is None else D(str(v))
def verify(run,db_paths):
 manifest=json.load((run/'source_manifest.json').open());review=json.load((run/'review.json').open());pins={x['partition']:x for x in manifest['partitions']};sqlite=run/'restatement-review.sqlite';assert hashfile(sqlite)==review['sqlite_sha256']
 ids=set();mode_totals={};row_hashes=[];probes=[];tot=collections.Counter()
 with ro(sqlite) as d:
  assert d.execute('pragma integrity_check').fetchall()==[('ok',)]
  for a,(old,part) in sorted(PAIR.items()):
   assert hashfile(db_paths[part])==pins[part]['database_sha256']
   deci=d.execute('select decision,admission from restatement_scope where predecessor=? and successor=?',(old,a)).fetchone();assert deci==('hold_for_restatement_scope',0)
   scope=json.loads(d.execute('select evidence_json from filing_scope where accession=?',(a,)).fetchone()[0]);rows=d.execute('select ordinal,raw_fields from ballot where accession=? order by ordinal',(a,)).fetchall();splits=collections.defaultdict(list)
   for i,k,v in d.execute('select ordinal,split_ordinal,raw_fields from vote_split where accession=? order by ordinal,split_ordinal',(a,)):splits[i].append(json.loads(v))
   with ro(db_paths[part]) as orig:
    q='select ordinal,security_id,source_url,sponsor,reconciliation_status,exact_trusted_voted,reconciled_cast_shares,proposal_opposition_denominator,against_proposal_shares,against_management_shares,aligned_management_shares,management_alignment_denominator,no_recommendation_shares,unknown_management_shares from as_filed_proposal_opposition where accession=? order by ordinal'
    phys=orig.execute(q,(a,)).fetchall();assert len(phys)==len(rows) and orig.execute('select count(*) from annual_votes where accession in (?,?)',(a,old)).fetchone()==(0,) and orig.execute('select count(*) from vote_eligibility where accession in (?,?)',(a,old)).fetchone()==(0,)
    lc=collections.Counter();local_ids=set()
    for (i,raw),v in zip(rows,phys):
     x=json.loads(raw);ss=splits[i];qv=dec(x['sharesVoted']);sid='cusip:'+x['cusip'];assert v[:4]==(i,sid,scope['source_url'],x.get('voteSource'));ids.add(sid);local_ids.add(sid)
     if qv==0:
      assert not ss and v[4]=='zero_voted' and dec(v[5])==0 and all(k is None for k in v[6:]);exact={'cast_shares':None,'proposal_opposition_denominator':None,'against_proposal':None,'management_alignment_denominator':None,'against_management':None,'aligned_management':None};lc['zero_voted']+=1
     else:
      assert v[4]=='reconciled' and len(ss)==1 and qv==dec(ss[0]['sharesVoted'])==dec(v[5])==dec(v[6]);direction=ss[0]['howVoted'];alignment=ss[0]['managementRecommendation'];assert direction in ('FOR','AGAINST','ONE YEAR','WITHHOLD','ABSTAIN') and alignment in ('FOR','AGAINST','NONE')
      frequency=direction=='ONE YEAR';opp=None if frequency else (qv if direction=='AGAINST' else D(0));om=qv if alignment=='AGAINST' else D(0);al=qv if alignment=='FOR' else D(0)
      align_denom=qv if alignment in ('FOR','AGAINST') else D(0);no_rec=qv if alignment=='NONE' else D(0)
      expected=(None if frequency else qv,opp,om,al,align_denom,no_rec,D(0));assert tuple(map(dec,v[7:]))==expected,(a,i,v,expected)
      exact={'cast_shares':str(qv),'proposal_opposition_denominator':None if frequency else str(qv),'against_proposal':None if opp is None else str(opp),'management_alignment_denominator':str(align_denom),'against_management':str(om),'aligned_management':str(al)}
      lc['reconciled']+=1;lc['no_recommendation']+=alignment=='NONE';lc['abstain']+=direction=='ABSTAIN';lc['withhold']+=direction=='WITHHOLD';lc['frequency_nonbinary']+=frequency;lc['management_dissent_proposals']+=om>0;lc['against_proposal_proposals']+=opp is not None and opp>0;lc['against_proposal_but_aligned_management']+=opp is not None and opp>0 and al>0;lc['for_proposal_but_against_management']+=direction=='FOR' and om>0
     r={'accession':a,'ordinal':i,'predecessor_accession':old,'report_period':scope['period'],'filing_date':scope['date'],'security_key_as_filed':sid,'source_url':scope['source_url'],'source_sha256':scope['source_sha256'],'source_sponsor':x.get('voteSource'),'reconciliation_status':v[4],'eligible_shares':None,'eligible_not_voted':None,'risk_score':None,'scope_only':True,'amendment_scope_hold':True,'annual_admission':0,'metrics':exact}
     row_hashes.append(hashlib.sha256(canonical(r).encode()).hexdigest());lc['rows']+=1
     if x['cusip'] in ('67066G104','49271V100'):probes.append(r)
    mode_totals[a]={'predecessor':old,'counts':dict(lc),'as_filed_cusip_keys':len(local_ids),'physical_partition':part,'source_url':scope['source_url']};tot.update(lc)
 assert tot['rows']==2067 and tot['reconciled']==2067 and tot['frequency_nonbinary']==9 and tot['no_recommendation']==3 and tot['abstain']==1 and tot['withhold']==7
 return {'scope':'Held successor roster as-filed metric replay; two pinned source/SQL scopes retained, neither restatement scope accepted; not annual admission or release. Literal CUSIP keys are not verified security master coverage','counts':dict(tot),'unique_as_filed_cusip_keys':len(ids),'exact_ordered_review_row_digest_chain':hashlib.sha256('\n'.join(row_hashes).encode()).hexdigest(),'successors':mode_totals,'NVDA_KDP_raw_source_probes':probes,'eligible_share_denominators_known':0,'annual_admissions':0,'canonical_admissions':0,'production':False}
if __name__=='__main__':
 run=P(sys.argv[1] if len(sys.argv)>1 else 'npx-run/run34');print(json.dumps(verify(run,{p:run/f'p{p:02}.sqlite' for p in (32,35)}),indent=2))
