"""Independent durable review readback; deliberately rejects admission and source drift."""
import collections,hashlib,json,pathlib,re,sys,urllib.parse
def need(ok,msg):
 if not ok:raise ValueError(msg)
def readback(path):
 raw=path.read_bytes();d=json.loads(raw)
 need(d['canonical_admissions']==d['annual_admissions']==d['source_requests']==0 and d['all_420_held'],'admission/source-request flag')
 need(len(d['summary'])==24 and sum(x['held_count'] for x in d['summary'])==420,'held roster')
 screens={s['accession']:s for s in d['screens']};need(len(screens)==len(d['screens']),'duplicate screened accession')
 counts=collections.Counter();size=0
 for k,s in screens.items():
  a=d['asset_proofs'][s['asset']];counts[s['asset']]+=1;size+=s['raw_bytes']
  u=urllib.parse.urlsplit(s['source']);need(u.scheme=='https' and u.netloc=='www.sec.gov' and u.path==f"/Archives/edgar/data/{int(s['cik'])}/{k}.txt",'screen source URL')
  need(s['form'] in ('N-PX','N-PX/A') and s['filed'].startswith('2026') and 0<s['raw_bytes']<=150000000 and all(re.fullmatch('[0-9a-f]{64}',s[v]) for v in ['raw_sha256','member_gzip_sha256','archive_row_sha256']),'screen identity/size')
 need(all(counts[name]==a['screened'] for name,a in d['asset_proofs'].items()),'asset counts')
 need(set(d['typed_counts'])==set(d['typed_proofs']) and set(d['typed_proofs'])<=set(d['selected_reasons'])<=set(screens),'typed scope')
 for k,p in d['typed_proofs'].items():
  s=screens[k];a=d['asset_proofs'][s['asset']]
  need(p['raw_date_identity_and_cycle_match'] and p['cover']['state']=='metadata_exact' and not p['cover']['notice_only_report_literal'],'typed source proof')
  need(p['raw_sha256']==s['raw_sha256'] and p['member_gzip_sha256']==s['member_gzip_sha256'] and p['archive_row_sha256']==s['archive_row_sha256'] and p['source']==s['source'] and p['tar_sha256']==a['sha256'] and p['asset_id']==a['id'],'typed/source mismatch')
 ocount=0;pair_count=0;conflicts=0;new_missing_rows=0;two_rows=0;new_missing_isins=0;two_isins=0
 for s in d['summary']:
  i=s['isin'];c=i[2:11];obs=d['observations'].get(i,[])
  need(s['canonical_mapping'] is None and s['annual_admission'] is False,'summary admission')
  need(len({(o['accession'],o['ordinal']) for o in obs})==len(obs),'duplicate proposal ordinal')
  for o in obs:
   k=o['accession'];p=d['typed_proofs'][k];q=screens[k]
   need(o['mapping'] is None and o['annual_admission'] is False,'observation admission')
   need((o['reported_isin']==i or o['reported_cusip']==c) and 0<o['ordinal']<=d['typed_counts'][k] and re.fullmatch('[0-9a-f]{64}',o['content_sha256']),'typed observation field/ordinal')
   need(o['source']==q['source'] and o['raw_sha256']==q['raw_sha256'] and o['filer_cik']==q['cik'] and o['form']==q['form'] and o['filed']==q['filed'] and o['cycle']==p['reporting_cycle_literal'],'observation lineage')
  pairs=[o for o in obs if o['reported_isin']==i and o['reported_cusip']==c];conf=[o for o in obs if (o['reported_isin']==i and o['reported_cusip'] not in (None,'',c)) or (o['reported_cusip']==c and o['reported_isin'] not in (None,'',i))]
  newc=sorted({o['filer_cik'] for o in pairs});allc=sorted(set(s['prior_peer_ciks'])|set(newc))
  need(s['new_peer_ciks']==newc and s['all_peer_ciks']==allc and s['new_pair_occurrences']==len(pairs) and s['new_conflicts']==len(conf) and s['source_accessions']==sorted({o['accession'] for o in pairs}),'pair/CIK census')
  if not s['prior_peer_ciks'] and newc:new_missing_rows+=s['held_count'];new_missing_isins+=1
  if len(allc)>=2:two_rows+=s['held_count'];two_isins+=1
  pair_count+=len(pairs);conflicts+=len(conf);ocount+=len(obs)
 return {'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),'asset_count':len(counts),'screened':len(screens),'screened_bytes':size,'screen_failures':len(d['screen_failures']),'typed_sources':len(d['typed_counts']),'typed_proposals':sum(d['typed_counts'].values()),'typed_failures':len(d['typed_replay_failures']),'observations':ocount,'literal_pair_occurrences':pair_count,'conflicts':conflicts,'previously_missing_isins_with_new_pair':new_missing_isins,'previously_missing_held_rows_with_new_pair':new_missing_rows,'isins_with_two_or_more_reported_filer_ciks':two_isins,'held_rows_with_two_or_more_reported_filer_ciks':two_rows,'all_420_held':True}
if __name__=='__main__':print(json.dumps(readback(pathlib.Path(sys.argv[1])),indent=2,sort_keys=True))
