"""Independent readback of retained review-only context; no mapping or admission."""
import collections,gzip,hashlib,json,pathlib,re,sys,urllib.parse
def require(ok,msg):
 if not ok:raise ValueError(msg)
def check(path):
 raw=path.read_bytes(); d=json.loads(raw)
 require(d['canonical_admissions']==d['source_requests']==0 and not d['calendar_close_accepted'],'admission flag')
 require(d['peer_count']==len(d['peer_source_proofs'])==len(d['source_proposal_counts'])==22,'source population')
 require(sum(d['source_proposal_counts'].values())==221655,'source counts')
 roster=d['target_summary']; require(len(roster)==24 and sum(s['held_count'] for s in roster)==420,'hold population')
 allheld=[o for x in roster for o in x['held_ordinals']];require(len(set(allheld))==420,'duplicate hold ordinal')
 counts=collections.Counter(); exact_filers=set(); exact_original=set();exact_amendment=set(); no_ast=set(); peer_members=set()
 for proof in d['peer_source_proofs'].values():
  require(proof['raw_date_identity_and_cycle_match'] and proof['cover']['state']=='metadata_exact' and not proof['cover']['notice_only_report_literal'],'source proof')
  peer_members.add(proof['tar_sha256'])
 for s in roster:
  require(s['mapping'] is None and s['annual_admission'] is False,'summary mapping')
  i=s['isin'];c=s['nested_token_not_mapping'];n=s['held_count']
  require(i[2:11]==c and len(s['held_ordinals'])==n,'target literal')
  obs=d['identity_observations'].get(i,[])
  require(len(obs)==s['peer_observations'] and len({(o['accession'],o['ordinal']) for o in obs})==len(obs),'duplicate observations')
  for o in obs:
   p=d['peer_source_proofs'][o['accession']]
   url=urllib.parse.urlsplit(o['source'])
   require(url.scheme=='https' and url.netloc=='www.sec.gov' and url.path==f"/Archives/edgar/data/{int(o['filer_cik'])}/{o['accession']}.txt",'source URL lineage')
   require(o['source']==p['source'] and o['raw_sha256']==p['raw_sha256'] and o['filer_cik']==p['header']['CENTRAL INDEX KEY'][0] and o['cycle']==p['reporting_cycle_literal'] and o['form']==p['header']['CONFORMED SUBMISSION TYPE'][0],'literal source lineage')
   require(0<o['ordinal']<=d['source_proposal_counts'][o['accession']] and re.fullmatch('[0-9a-f]{64}',o['content_sha256']) and not o['annual_admission'] and o['mapping'] is None,'observation hold')
  x=[o for o in obs if o['reported_isin']==i and o['reported_cusip']==c]
  conflicted=[o for o in obs if (o['reported_isin']==i and o['reported_cusip'] not in ('',None,c)) or (o['reported_cusip']==c and o['reported_isin'] not in ('',None,i))]
  require(len(x)==s['peer_exact_pair_rows'] and len(conflicted)==s['peer_conflict_rows'] and sorted(set(o['filer_cik'] for o in x))==s['peer_exact_pair_filer_ciks'],'pair count')
  if x:
   counts['isins_with_pair']+=1;counts['held_rows_with_pair']+=n;exact_filers.update(o['filer_cik'] for o in x);exact_original.update(o['accession'] for o in x if o['form']=='N-PX');exact_amendment.update(o['accession'] for o in x if o['form']=='N-PX/A')
   require(all(o['cycle']=='2026-06-30' for o in x),'unexpected cycle')
   if not s['ast_same_filing_explicit_pair_rows']:no_ast.add(i);counts['new_peer_context_held_rows']+=n
  if x and any(o['reported_issuer'].casefold() in {v.casefold() for v in s['held_reported_issuer_names']} for o in x):
   counts['casefold_exact_label_isins']+=1;counts['casefold_exact_label_held_rows']+=n
  counts['conflict_rows']+=len(conflicted)
  counts['observations']+=len(obs)
  counts['literal_pair_observations']+=len(x)
  counts['missing_peer_pair_held_rows']+=n if not x else 0
 for c,obs in d['issuer_probe_first_per_accession'].items():
  require(len(obs)==len({o['accession'] for o in obs}),'probe duplicates')
  for o in obs:
   p=d['peer_source_proofs'][o['accession']];require(o['reported_cusip']==c and o['raw_sha256']==p['raw_sha256'] and o['source']==p['source'] and not o['annual_admission'] and o['mapping'] is None,'probe source')
 require(counts['isins_with_pair']==19 and counts['held_rows_with_pair']==344 and counts['new_peer_context_held_rows']==249 and counts['observations']==1140 and counts['conflict_rows']==0,'expected literal counts')
 return {'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),'source_asset_count':len(peer_members),'counts':dict(counts),'peer_form_original_accessions':sorted(exact_original),'peer_form_amendment_accessions':sorted(exact_amendment),'all_pair_filer_ciks':sorted(exact_filers),'new_peer_context_isins':len(no_ast),'all_420_still_held':True,'issuer_probe_source_link_checks':sum(map(len,d['issuer_probe_first_per_accession'].values()))}
if __name__=='__main__':print(json.dumps(check(pathlib.Path(sys.argv[1])),indent=2,sort_keys=True))
