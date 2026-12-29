import collections,hashlib,json,pathlib,gzip,zipfile,sys
P=pathlib.Path;root=P('run29')
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def emit(p,o):p.write_text(json.dumps(o,indent=2)+'\n')
prior=json.load(open('run23/cumulative.json'))
orig=json.load(open(root/'originals-manifest.json'));targets={x['accession']:x for x in json.load(open(root/'targets.json'))}
source={x['accession']:x for x in orig['sources']}
seen=set();cohorts=[];total=collections.Counter();metrics=collections.Counter();periods=collections.Counter();forms=collections.Counter()
for p in sorted(root.glob('c[0-9]*/independent.json')):
 d=p.parent;r=json.load(open(d/'review.json'));i=json.load(open(p));a=r['exact_held_accession'];assert a in targets and a not in seen
 s=source[a];x=r['records'][0];assert r['selected_held_accessions']==i['filings']==1 and x['accession']==a
 assert s['raw_sha256']==x['source_sha256']==i['identity_witnesses'][0]['source_sha256'] and s['raw_bytes']==x['source_bytes']==i['raw_source_bytes']
 assert r['sqlite_sha256']==i['sqlite_sha256']==sha(d/'review.sqlite')
 assert r['sqlite_bytes']==i['sqlite_bytes']==(d/'review.sqlite').stat().st_size
 assert r['canonical_rows_added']==i['canonical_rows_added']==r['annual_rows_added']==i['annual_rows_added']==0
 assert r['integrity_and_foreign_keys']==i['integrity_and_foreign_keys']=='pass'
 assert r['readback_exact_all_ordered_source_rows'] is True
 assert r['main_archive_git']==orig['archive_git'] and r['main_archive_sha256']==orig['archive_sha256']
 for k in ('review_rows','review_splits','review_topics','review_series','review_manager_tokens'):
  assert r['table_counts'][k]==i['exact_matches'].get(k,0)
 counts={'rows':r['table_counts']['review_rows'],'splits':r['table_counts']['review_splits'],'conflicts':r['metric_status_diagnostic_counts'].get('numeric_mismatch',0),'field_rejections':r['strict_error_family_counts'].get('other_strict_row_error',0),'strict_pass':r['row_gate_counts'].get('strict_row_pass',0)}
 assert counts['conflicts']==i['exact_matches'].get('mismatches',0) and counts['field_rejections']==i['exact_matches'].get('field_rejections',0)
 seen.add(a);total.update(counts);metrics.update(r['metric_status_diagnostic_counts']);periods.update(r['verified_source_reporting_period_counts']);forms[x['form']]+=1
 cohorts.append({'cohort':d.name,'accession':a,'form':x['form'],'source':x['source_url'],'reporting_cycle':x['source_report_period'],'raw_sha256':s['raw_sha256'],'raw_bytes':s['raw_bytes'],'asset_sha256':s['retained_tar_sha256'],'review_sha256':sha(d/'review.json'),'independent_sha256':sha(p),'sqlite_sha256':r['sqlite_sha256'],'sqlite_bytes':r['sqlite_bytes'],'first_mismatches':i['first_mismatches'],'issuer_exact_cusip':r['select_issuer_exact_cusip_review_counts'],**counts})
assert seen<=set(prior['not_reviewed_accessions']) and len(prior['not_reviewed_accessions'])==16
rem=sorted(set(targets)-seen)
out={'scope':'Held-source review only; no new canonical or annual admissions and no hosted acceptance. Prior cohort totals not counted twice.','prior_cumulative_git':'a87adc37e2c9d7be3a564cb9482d563f6b90457a','prior_cumulative_sha256':sha(P('run23/cumulative.json')),'prior_holds':419,'prior_reviewed':403,'prior_shared_reviewed':402,'prior_isolated_reviewed':1,'main_commit':'c3838378a7292d0dc7cbce213b89cb015b2cbbbb','registry_git':'4f7505a4f1f00024fb367b9cb803d58314078b6c','archive_git':orig['archive_git'],'archive_sha256':orig['archive_sha256'],'archive_bytes':orig['archive_bytes'],'all_archive_records':orig['archive_total'],'shared_calendar_known':12280,'isolated_known':30,'known':12310,'candidate_accessions':12306,'late_reviewed_not_integrated':4,'loaded':11887,'as_filed_proposals':20762267,'annual_gated_all_cycle_proposals':8056120,'holds':419,'baseline':{'filings':107,'proposals':619817,'splits':660390,'source_holds':3},'frozen_release_slice':{'proposals':205,'cusips':187,'admitted':0},'retained_manifest_sha256':sha(root/'originals-manifest.json'),'new_distinct':len(seen),'new_counts':dict(total),'new_metrics':dict(metrics),'new_forms':dict(forms),'new_reporting_periods':dict(periods),'cumulative_reviewed':403+len(seen),'cumulative_shared_reviewed':402+len(seen),'cumulative_isolated_reviewed':1,'cumulative_unreviewed':len(rem),'cumulative_review_counts':{k:prior['cumulative_review_counts'].get(k,0)+total[k] for k in ('rows','splits','conflicts','field_rejections')},'not_reviewed_accessions':rem,'cohorts':cohorts,'canonical_rows_added':0,'annual_rows_added':0}
assert out['cumulative_reviewed']+out['cumulative_unreviewed']==419
emit(root/'cumulative-held-review.json',out)
print(json.dumps({k:out[k] for k in ('new_distinct','new_counts','cumulative_reviewed','cumulative_unreviewed','cumulative_review_counts')},indent=2),flush=True)
# Explicit cohort groups, one bounded ZIP per group with verified originals and SQL;
# never archive partial/failed outputs as successful.
if len(sys.argv)<2:sys.exit(0)
subset=[c for c in cohorts if c['cohort'] in sys.argv[1:]]
assert len(subset)==len(sys.argv)-1
part='-'.join(c['cohort'] for c in subset)
common=[root/'originals-manifest.json',root/'targets.json',root/'verify_targets.py',root/'run-exact.py',root/'checkpoint.py',root/'tests.log',P('run23/cumulative.json')]+list(sorted((root/'patched/scripts').glob('*.py')))+list(sorted((root/'patched/tests').glob('*.py')))
paths=common[:]
for c in subset:
 d=root/c['cohort'];paths.extend(d/n for n in ('review.json','independent.json','review.sqlite','review.log','independent.log'));paths.append(P(source[c['accession']]['portable_member']))
mp=root/f'capsule-manifest-{part}.json';manifest={str(p):{'bytes':p.stat().st_size,'sha256':sha(p)} for p in paths};assert len(manifest)==len(paths)
emit(mp,manifest)
path=root/f'CapitalSignal_NPX_Retained_Held_20261229_{part}.zip';assert not path.exists()
with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED,compresslevel=3) as z:
 for p in paths+[mp]:z.write(p,str(p))
with zipfile.ZipFile(path) as z:
 assert z.testzip() is None and set(z.namelist())==set(manifest)|{str(mp)}
 for n,m in manifest.items():
  with z.open(n) as f:h=hashlib.file_digest(f,'sha256').hexdigest()
  assert h==m['sha256'] and z.getinfo(n).file_size==m['bytes']
 for c in subset:
  s=source[c['accession']];h=hashlib.sha256();n=0
  with z.open(s['portable_member']) as f,gzip.GzipFile(fileobj=f) as g:
   while b:=g.read(1024*1024):h.update(b);n+=len(b)
  assert h.hexdigest()==s['raw_sha256'] and n==s['raw_bytes']
receipt={'filename':path.name,'bytes':path.stat().st_size,'sha256':sha(path),'entries':len(manifest)+1,'cohorts':[c['cohort'] for c in subset],'accessions':[c['accession'] for c in subset],'sqlite_sha256s':[c['sqlite_sha256'] for c in subset],'all_member_hashes_crc_pass':True,'raw_source_reverification_pass':True,'admission':0}
emit(root/f'capsule-receipt-{part}.json',receipt);print(receipt,flush=True)
