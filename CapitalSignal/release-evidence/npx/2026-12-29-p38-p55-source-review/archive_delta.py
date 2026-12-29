"""Read-only archived accession coverage audit. Filing calendar is not reporting cycle."""
import collections, gzip, hashlib, json, pathlib, sys
P=pathlib.Path
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def canonical(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()
def load(p):return json.load(gzip.open(p,'rt'))
def calendar(a):return {k:v for k,v in a.items() if v['form'] in ('N-PX','N-PX/A') and v['filing_date'].startswith('2026-')}
def audit(previous,current,ledger):
    old,new=load(previous),load(current); a,b=calendar(old),calendar(new)
    l=json.load(ledger.open()); idx={x['accession']:x for x in l}
    assert len(idx)==len(l)
    assert all(k==v['accession'] for k,v in b.items())
    shared=set(b)&set(idx); only_archive=set(b)-set(idx); isolated=set(idx)-set(b)
    mismatches=[]
    for k in sorted(shared):
        x,y=b[k],idx[k]
        if (x['sha256'],x['source'],x['form'],x['filing_date'],x['cik'])!=(y['source_raw_sha256'],y['source_url'],y['form'],y['filing_date'],y['reporting_investor_id'].removeprefix('cik:')):
            mismatches.append(k)
    r={'current':{'sha256':sha(current),'git_blob':hashlib.sha1(f'blob {current.stat().st_size}\0'.encode()+current.read_bytes()).hexdigest(),'bytes':current.stat().st_size,'broad_objects':len(new)},'previous':{'sha256':sha(previous),'broad_objects':len(old)},'broad_delta':{'added':len(new.keys()-old.keys()),'removed':len(old.keys()-new.keys()),'changed':sum(new[k]!=old[k] for k in new.keys()&old.keys()),'new_forms':dict(collections.Counter(new[k]['form'] for k in new.keys()-old.keys()))},'calendar_2026':{'objects':len(b),'new':sorted(b.keys()-a.keys()),'removed':sorted(a.keys()-b.keys()),'changed':sorted(k for k in a.keys()&b.keys() if a[k]!=b[k]),'canonical_sha256':hashlib.sha256(canonical(b)).hexdigest(),'form_counts':dict(collections.Counter(x['form'] for x in b.values())),'quarter_form_counts':dict(collections.Counter(f"Q{(int(x['filing_date'][5:7])-1)//3+1} {x['form']}" for x in b.values()))},'frozen_ledger':{'sha256':sha(ledger),'accessions':len(idx),'shared':len(shared),'archive_only_held':[{k:b[a][k] for k in ('accession','cik','form','filing_date','sha256','source','status')} for a in sorted(only_archive)],'ledger_only_isolated_not_shared_archive':len(isolated),'ledger_only_dispositions':dict(collections.Counter(idx[k]['disposition'] for k in isolated)),'identity_mismatches':mismatches,'known_union':len(set(idx)|set(b))},'admissions':0,'year_end_final_cutoff_verified':False}
    return r
if __name__=='__main__':
    r=audit(*map(P,sys.argv[1:4]));print(json.dumps(r,indent=2,sort_keys=True))
