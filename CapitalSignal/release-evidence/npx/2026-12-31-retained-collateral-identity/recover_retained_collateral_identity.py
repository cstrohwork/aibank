"""Exact retained collateral-member scan and narrow typed identity replay.
No SEC requests, no shared writes, no canonical mapping or annual admission."""
import collections,gzip,hashlib,io,json,pathlib,re,sys,tarfile,time
from verify_retained_atom_roster import need,sha,packed,decode,read_asset
from stream_archive_pins import verify,select_json
from replay_direction_identity_holds import stream,node_data,plain
sys.path.insert(0,'/dev/shm/npx-r81/scripts')
from npx_voting import SubmissionScanner,valid_isin,cusip_id
base=pathlib.Path('/dev/shm');out=base/'npx-r86/evidence'; start=time.monotonic()
def read(p):return json.load(gzip.open(p,'rt') if str(p).endswith('.gz') else open(p))
def hashfile(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
prior=base/'npx-r85/git-readback/cross-filer-context.json'
need(hashfile(prior)=='81a287cd3f6d3b8049deb8b8173c7ee6f31da0c52877af62f201601e510afb0b','prior exact Git proof')
p=read(prior); target={s['isin']:s for s in p['target_summary']};need(len(target)==24,'target roster')
missing={i for i,s in target.items() if s['peer_exact_pair_rows']==0};need(len(missing)==5,'missing target roster')
tokens={i[2:11]:i for i in target}
need(all(valid_isin(i) and cusip_id(c) for c,i in tokens.items()),'checksum')
pat=re.compile(b'|'.join(re.escape(t.encode()) for t in sorted(set(target)|set(tokens),key=lambda s:(-len(s),s))))
# Longer ISIN contains nested CUSIP; ONLY explicit typed XML can establish a pair.
# Screen for ISIN or token simply to select candidate raw files, never assert pairing.
arc=base/'npx-r81/archive_state.json.gz';pin=read(base/'npx-r83/current.json')['pins']['archive_state.json.gz'];ap=verify(arc,pin)
ps={p.name:p for d in ['r80','r82','r83','r81','r76'] for p in (base/('npx-'+d)/'retained').glob('*.tar')}
need(len(ps)<=45 and sum(x.stat().st_size for x in ps.values())<=2_900_000_000,'bounded retained assets')
metas={}
for d in ['npx-r80/evidence/retained-assets.json','npx-r82/assets.json','npx-r83/assets.json','npx-r81/asset.json']:
 v=read(base/d)
 for a in v if isinstance(v,list) else [v]:metas[a['name']]=a
# r76 only scan if previously provider-pinned asset metadata exists through other receipts.
used=set(read(base/'npx-r82/rows.json'))|set(read(base/'npx-r83/rows.json'))|{'0000814679-26-000086','0000814679-26-000098'}
ledger=read(base/'npx-r81/ledger.json')['current_full_ledger']; keys={k for k,v in ledger.items() if v['archive']}; need(len(keys)==12281,'pre-close archive roster'); del ledger
archive,archive_total=select_json(arc,keys); need(archive_total==202727,'archive universe count')
by=collections.defaultdict(list)
for k,r in archive.items():
 name=r.get('release_asset_url','').split('/')[-1]
 if name in ps and name in metas and r.get('form') in ('N-PX','N-PX/A') and r['filing_date'].startswith('2026') and k not in used and r['cik']!='0000814679':
  by[name].append(r)
del archive
need(sum(r['raw_bytes'] for rs in by.values() for r in rs)<1_800_000_000,'bounded raw screening')
assetproofs={};screens=[];rows={};fail=[]
for name,rs in sorted(by.items(),key=lambda x:(not any(r['filing_date'][5:7] in ('07','08','09') for r in x[1]),x[0])):
 a=metas[name];path=ps[name]
 try:
  digest=hashfile(path);need(path.stat().st_size==a['size'] and a['digest']=='sha256:'+digest,'provider asset mismatch')
  with tarfile.open(path,'r:') as t:
   ms=t.getmembers();lookup=collections.defaultdict(list)
   for m in ms:lookup[m.name].append(m)
   need(len(lookup['MANIFEST.json'])==1 and lookup['MANIFEST.json'][0].size<4_000_000,'manifest ambiguity/limit')
   mf=decode(t.extractfile(lookup['MANIFEST.json'][0]).read())
   manifest=collections.defaultdict(list)
   for m in mf:manifest[m['accession']].append(m)
   assetproofs[name]={'size':a['size'],'sha256':digest,'id':a['id'],'url':a['browser_download_url'],'manifest_sha256':sha(packed(mf)),'manifest_entries':len(mf),'screened':0}
   for r in sorted(rs,key=lambda r:(r['filing_date'][5:7] not in ('07','08','09'),r['accession'])):
    k=r['accession']
    try:
     need(r['release_asset_sha256']==digest and r['release_asset_url']==a['browser_download_url'],'source asset pin')
     need(manifest[k]==[{'accession':k,'member':r['raw_file'],'sha256':r['sha256'],'source':r['source']}],'manifest row mismatch')
     m=lookup[r['raw_file']];need(len(m)==1 and m[0].isfile() and m[0].size==r['archive_bytes'] and r['raw_bytes']<=150_000_000,'member mismatch')
     data=t.extractfile(m[0]).read();d=hashlib.sha256();n=0;tail=b'';hits=set()
     with gzip.GzipFile(fileobj=io.BytesIO(data)) as f:
      while b:=f.read(1_048_576):
       d.update(b);n+=len(b);need(n<=r['raw_bytes'],'exceeded size')
       b2=tail+b
       hits.update(m.group().decode() for m in pat.finditer(b2));tail=b2[-16:]
     need(n==r['raw_bytes'] and d.hexdigest()==r['sha256'],'raw SHA/size')
     h={'accession':k,'form':r['form'],'cik':r['cik'],'filed':r['filing_date'],'asset':name,'member':r['raw_file'],'raw_bytes':n,'raw_sha256':d.hexdigest(),'member_gzip_sha256':sha(data),'source':r['source'],'archive_row_sha256':sha(packed(r)),'literal_token_hits':sorted(hits)}
     screens.append(h);assetproofs[name]['screened']+=1;rows[k]=r
    except (ValueError,KeyError,OSError,tarfile.TarError,EOFError) as e:fail.append({'accession':k,'asset':name,'reason':str(e)})
 except (ValueError,KeyError,OSError,tarfile.TarError,EOFError) as e:fail.append({'asset':name,'reason':str(e)})
 print('screen',name,'done',len(screens),'failed',len(fail),'seconds',round(time.monotonic()-start,2),flush=True)
# Use exact typed full XML replay for bounded candidates. Choose sources with actual ISIN
# token (not only a nested token), Q3 first; two distinct additional filer CIKs per target,
# five previously missing ISINs get up to three distinct CIKs. Unknown actual source roles held.
selected=set();reasons=collections.defaultdict(list)
for i in sorted(target,key=lambda i:(i not in missing,i)):
 cand=[s for s in screens if i in s['literal_token_hits'] and s['cik']!='0001091439']
 cand.sort(key=lambda s:(s['filed'][5:7] not in ('07','08','09'),s['raw_bytes'],s['form']!='N-PX',s['accession']))
 ciks=set()
 for s in cand:
  if s['cik'] in ciks:continue
  if len(selected)>=45 and s['accession'] not in selected:continue
  if sum(rows[k]['raw_bytes'] for k in selected|{s['accession']})>450_000_000:continue
  selected.add(s['accession']);ciks.add(s['cik']);reasons[s['accession']].append(i)
  if len(ciks)>=(3 if i in missing else 2):break
groups=collections.defaultdict(list)
for k in selected:groups[rows[k]['release_asset_url'].split('/')[-1]].append(rows[k])
proof={};obs=collections.defaultdict(list);counts={};replay_fail=[]
for name,rs in sorted(groups.items()):
 path=ps[name]
 for r in sorted(rs,key=lambda r:r['accession']):
  k=r['accession']
  try:
   pr=read_asset(path,metas[name],[r])[k];need(pr['raw_date_identity_and_cycle_match'] and pr['cover']['state']=='metadata_exact','header/cover hold')
   local=collections.defaultdict(list)
   def accept(o,node):
    d=plain(node);i=d.get('isin');c=d.get('cusip');keys=set()
    if i in target:keys.add(i)
    if c in tokens:keys.add(tokens[c])
    if not keys:return
    v=node_data(node)
    item={'accession':k,'filer_cik':r['cik'],'filer_name':r['name'],'form':r['form'],'filed':r['filing_date'],'cycle':pr['reporting_cycle_literal'],'ordinal':o,'source':r['source'],'raw_sha256':r['sha256'],'reported_isin':i,'reported_cusip':c,'reported_issuer':d.get('issuerName'),'content_sha256':v['content_sha256'],'mapping':None,'annual_admission':False}
    for key in sorted(keys):local[key].append(item)
   with tarfile.open(path,'r:') as t,gzip.GzipFile(fileobj=t.extractfile(r['raw_file'])) as f:n=stream(f,r,SubmissionScanner,accept)
   need(n>0 and not pr['cover']['notice_only_report_literal'],'not voting source')
   counts[k]=n;proof[k]=pr
   for key,lst in local.items():obs[key].extend(lst)
  except (ValueError,KeyError,OSError,tarfile.TarError,EOFError) as e:replay_fail.append({'accession':k,'reason':str(e)})
 print('typed',name,'verified',len(proof),'seconds',round(time.monotonic()-start,2),flush=True)
summary=[]
for i,s in sorted(target.items()):
 c=i[2:11];o=obs[i];pairs=[x for x in o if x['reported_isin']==i and x['reported_cusip']==c];conf=[x for x in o if (x['reported_isin']==i and x['reported_cusip'] not in (None,'',c)) or (x['reported_cusip']==c and x['reported_isin'] not in (None,'',i))]
 newc=sorted({x['filer_cik'] for x in pairs});oldc=s['peer_exact_pair_filer_ciks']
 summary.append({'isin':i,'held_count':s['held_count'],'prior_peer_ciks':oldc,'new_peer_ciks':newc,'all_peer_ciks':sorted(set(oldc)|set(newc)),'new_pair_occurrences':len(pairs),'new_conflicts':len(conf),'same_default_cycle_pair_occurrences':sum(x['cycle']=='2026-06-30' for x in pairs),'new_pair_issuer_labels':sorted({x['reported_issuer'] or '' for x in pairs}),'source_accessions':sorted({x['accession'] for x in pairs}),'canonical_mapping':None,'annual_admission':False})
outdata={'scope':'bounded retained collateral screen: source bytes and literal token hits, followed by bounded typed proposal replay; no effective amendment adjudication, canonical mapping or annual admission; distinct CIKs not independent beneficial parents','archive_pin':ap,'prior_proof_sha256':hashfile(prior),'asset_proofs':assetproofs,'screens':screens,'screen_failures':fail,'selected_reasons':dict(reasons),'typed_proofs':proof,'typed_counts':counts,'typed_replay_failures':replay_fail,'summary':summary,'observations':dict(obs),'source_requests':0,'canonical_admissions':0,'annual_admissions':0,'all_420_held':True,'seconds':round(time.monotonic()-start,2)}
(out/'collateral-context.json').write_text(json.dumps(outdata,sort_keys=True,separators=(',',':'))+'\n')
receipt={'assets':len(assetproofs),'screened':len(screens),'screen_bytes':sum(s['raw_bytes'] for s in screens),'screen_errors':fail,'typed_selected':len(selected),'typed_verified':len(proof),'typed_proposals':sum(counts.values()),'typed_errors':replay_fail,'new_filer_pair_isins':sum(bool(s['new_peer_ciks']) for s in summary),'all_peer_pair_isins':sum(bool(s['all_peer_ciks']) for s in summary),'previously_missing_pair_isins_found':sum(s['isin'] in missing and bool(s['new_peer_ciks']) for s in summary),'previously_missing_held_rows_found':sum(s['held_count'] for s in summary if s['isin'] in missing and s['new_peer_ciks']),'held_rows_with_two_or_more_reported_ciks':sum(s['held_count'] for s in summary if len(s['all_peer_ciks'])>=2),'target_isins_with_two_or_more_reported_ciks':sum(len(s['all_peer_ciks'])>=2 for s in summary),'new_conflicts':sum(s['new_conflicts'] for s in summary),'new_pair_occurrences':sum(s['new_pair_occurrences'] for s in summary),'all_420_held':True,'source_requests':0,'canonical_admissions':0,'annual_admissions':0,'seconds':outdata['seconds']}
(out/'summary.json').write_text(json.dumps(receipt,indent=2,sort_keys=True)+'\n');print(json.dumps(receipt,indent=2),flush=True)
