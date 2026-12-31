"""Read-only cross-filer literal evidence for held AST identifiers, not mappings.
Use only pinned retained release assets. No canonical/annual or eligibility admission."""
import collections,gzip,hashlib,json,pathlib,sys,tarfile,time,sqlite3
from verify_retained_atom_roster import need,sha,packed,read_asset
from stream_archive_pins import verify,select_json
from replay_direction_identity_holds import stream,node_data,plain
sys.path.insert(0,'/dev/shm/npx-r81/scripts')
from npx_voting import SubmissionScanner,cusip_id,valid_isin
base=pathlib.Path('/dev/shm'); out=base/'npx-r85/evidence'; old=base/'npx-r84/git-expanded/direction-identity-holds.json'
def read(p):return json.load(gzip.open(p,'rt') if str(p).endswith('.gz') else open(p))
def filehash(p):
 with open(p,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
t=time.monotonic()
need(filehash(old)=='3d3d77713268ad377f4242c99553a71c7248b7431da1e8f4c3b117501d5615e9','prior Git-read ledger pin')
prior=read(old); targets=collections.defaultdict(list)
for r in prior['rows']:
 if 'identifier_hold' in r:
  i=r['identifier_hold'];need(i['reported_cusip'] is None and r['security_id'] is None and not r['annual_admission'] and i['canonical_security_id'] is None,'prior hold changed')
  targets[i['reported_isin']].append(r)
need(len(targets)==24 and sum(map(len,targets.values()))==420,'held roster')
tokens={i[2:11]:i for i in targets};need(len(tokens)==24 and all(valid_isin(i) and cusip_id(c) for c,i in tokens.items()),'checksum roster')
p82=base/'npx-r82';p83=base/'npx-r83';a82=read(p82/'evidence/archive-only-audit.json.gz');r82=read(p82/'rows.json');r83=read(p83/'rows.json')
orig='0001438934-26-002621';amend='0001438934-26-002654'
rows={k:r82[k] for k,v in a82['raw_proofs'].items() if not v['cover']['notice_only_report_literal'] and r82[k]['cik']!='0000814679'}
rows[orig]=r83[orig];need(len(rows)==22,'peer roster')
expected={k:a82['bounded_parser'][k]['counts']['proposals'] for k in rows if k not in (orig,amend)}
expected.update({orig:79840,amend:135755})
arc=base/'npx-r81/archive_state.json.gz';pin=read(p83/'current.json')['pins']['archive_state.json.gz']
receipt=verify(arc,pin);actual,total=select_json(arc,set(rows));need(actual==rows,'current archive metadata')
assets={}
for p in (p82,p83):
 for a in read(p/'assets.json'):
  fp=p/'retained'/a['name']
  if fp.is_file():assets[a['browser_download_url']]=(a,fp)
groups=collections.defaultdict(list)
for r in rows.values():groups[r['release_asset_url']].append(r)
proofs={};observations=collections.defaultdict(list);probes=collections.defaultdict(list);counts={}
for url,rs in groups.items():
 a,fp=assets[url]
 proofs.update(read_asset(fp,a,rs))
 with tarfile.open(fp,'r:') as tar:
  for r in rs:
   k=r['accession'];proof=proofs[k];need(proof['raw_date_identity_and_cycle_match'] and proof['cover']['state']=='metadata_exact','header/cover mismatch '+k)
   def accept(o,node):
    d=plain(node);i=d.get('isin');c=d.get('cusip')
    keys=set()
    if i in targets:keys.add(i)
    if c in tokens:keys.add(tokens[c])
    if not keys and c not in ('67066G104','49271V100'):return
    v=node_data(node)
    item={'accession':k,'filer_cik':r['cik'],'filer_name':r['name'],'filed_date':r['filing_date'],'form':r['form'],'cycle':proof['reporting_cycle_literal'],'report_type':proof['cover']['report_type_literal'],'amendment_type':proof['cover']['fields']['amendment_type'],'source':r['source'],'raw_sha256':r['sha256'],'ordinal':o,'reported_isin':i,'reported_cusip':c,'reported_issuer':d.get('issuerName'),'meeting':d.get('meetingDate'),'content_sha256':v['content_sha256'],'annual_admission':False,'mapping':None}
    for key in sorted(keys):observations[key].append(item)
    if c in ('67066G104','49271V100'):probes[c].append(item)
   with gzip.GzipFile(fileobj=tar.extractfile(r['raw_file'])) as f:counts[k]=stream(f,r,SubmissionScanner,accept)
   need(counts[k]==expected[k],'source ordinal census '+k+': '+str(counts[k]))
 print('asset',a['name'],'sources',len(rs),'elapsed',round(time.monotonic()-t,2),flush=True)
def summarize(i):
 target=targets[i];names={r['fields']['issuerName'] for r in target};c=i[2:11];obs=observations[i]
 exact=[o for o in obs if o['reported_isin']==i and o['reported_cusip']==c and valid_isin(i) and cusip_id(c)]
 same=[o for o in exact if o['cycle']=='2026-06-30' and o['reported_issuer'] in names]
 conflicts=[o for o in obs if (o['reported_isin']==i and o['reported_cusip'] not in (None,'',c)) or (o['reported_cusip']==c and o['reported_isin'] not in (None,'',i))]
 same_filing=prior['literal_pair_roster']['0000814679-26-000098'][i].get(c,{}).get('count',0)
 return {'isin':i,'nested_token_not_mapping':c,'held_count':len(target),'held_ordinals':[r['ordinal'] for r in target],'held_reported_issuer_names':sorted(names),'ast_same_filing_explicit_pair_rows':same_filing,'peer_observations':len(obs),'peer_exact_pair_rows':len(exact),'peer_exact_pair_filer_ciks':sorted({o['filer_cik'] for o in exact}),'peer_exact_pair_same_cycle_exact_label_rows':len(same),'peer_exact_pair_same_cycle_exact_label_filer_ciks':sorted({o['filer_cik'] for o in same}),'peer_exact_pair_issuer_names':sorted({o['reported_issuer'] or '' for o in exact}),'peer_conflict_rows':len(conflicts),'peer_conflict_accessions':sorted({o['accession'] for o in conflicts}),'peer_cusip_only_rows':sum(o['reported_cusip']==c and not o['reported_isin'] for o in obs),'mapping':None,'annual_admission':False}
summary=[summarize(i) for i in sorted(targets)]
d={'scope':'retained cross-filer literal context only; matching check digits or names are not authority or canonical mapping; filer CIK is not proof of independent beneficial parent; originals/amendments not effective resolution','archive_pin':receipt,'archive_keys':total,'peer_count':len(rows),'distinct_reported_filer_ciks':len({r['cik'] for r in rows.values()}),'peer_source_proofs':proofs,'source_proposal_counts':counts,'total_peer_reported_proposal_rows':sum(counts.values()),'target_summary':summary,'identity_observations':dict(observations),'issuer_probe_counts':{c:len(v) for c,v in probes.items()},'issuer_probe_first_per_accession':{c:list({o['accession']:o for o in reversed(v)}.values()) for c,v in probes.items()},'prior_hold_ledger_sha256':filehash(old),'source_requests':0,'canonical_admissions':0,'calendar_close_accepted':False,'seconds':round(time.monotonic()-t,2)}
# A pinned per-row review index is unnecessary for the compact literal pair groups; retain all source ordinals and digests.
(out/'cross-filer-context.json').write_text(json.dumps(d,sort_keys=True,separators=(',',':'))+'\n')
m={k:v for k,v in d.items() if k not in ('peer_source_proofs','identity_observations','issuer_probe_first_per_accession','target_summary')}
m.update({'target_isins_with_exact_peer_pair':sum(s['peer_exact_pair_rows']>0 for s in summary),'held_rows_with_exact_peer_pair':sum(s['held_count'] for s in summary if s['peer_exact_pair_rows']>0),'target_isins_with_exact_peer_same_cycle_label':sum(s['peer_exact_pair_same_cycle_exact_label_rows']>0 for s in summary),'held_rows_with_exact_peer_same_cycle_label':sum(s['held_count'] for s in summary if s['peer_exact_pair_same_cycle_exact_label_rows']>0),'target_isins_with_peer_conflict':sum(s['peer_conflict_rows']>0 for s in summary),'held_rows_with_peer_conflict':sum(s['held_count'] for s in summary if s['peer_conflict_rows']>0),'target_isins_without_ast_pair_with_exact_peer_pair':sum(not s['ast_same_filing_explicit_pair_rows'] and s['peer_exact_pair_rows']>0 for s in summary),'held_rows_without_ast_pair_with_exact_peer_pair':sum(s['held_count'] for s in summary if not s['ast_same_filing_explicit_pair_rows'] and s['peer_exact_pair_rows']>0),'observation_count':sum(len(v) for v in observations.values()),'all_420_remain_held':True})
(out/'summary.json').write_text(json.dumps(m,indent=2,sort_keys=True)+'\n')
print(json.dumps(m,indent=2),flush=True)
