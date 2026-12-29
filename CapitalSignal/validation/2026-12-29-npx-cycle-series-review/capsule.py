import hashlib,json,pathlib,zipfile
P=pathlib.Path;root=P('npx-run');run=root/'run30';out=run/'CapitalSignal_NPX_Cycle_Coverage_Series_Review_20261229.zip';assert not out.exists();paths=[root/n for n in ('root.json','directory.bin','pack.bin','ledger.json','run29/archive_state.json.gz')];
for v in json.load((run/'coverage.json').open())['cohorts']:
 if v['scope'] not in ('late_local_sql_reopened','prior_independent_pine_witness'):paths.append(root/v['receipt_path'])
paths+=list((run/'pins').glob('*.json'))+list((run/'originals').glob('*.gz'))
paths += [run/n for n in ('coverage.sqlite','coverage.json','independent.json','series-review.json','series_manifest.json','series-evidence.sqlite','series-evidence.json','series-identity.json','coverage_review.py','independent.py','extract_series.py','series_scope_review.py','series_evidence.py','series_identity.py','test_series_scope.py','tests.log','portable_readback.py','handoff.md')]
assert len(paths)==len(set(paths))
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
manifest={str(p):{'bytes':p.stat().st_size,'sha256':sha(p)} for p in paths}
with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED,compresslevel=3) as z:
 for p in paths:z.write(p,str(p))
 z.writestr('member-manifest.json',json.dumps(manifest,indent=2)+'\n')
print(out,out.stat().st_size,sha(out),len(paths)+1)
