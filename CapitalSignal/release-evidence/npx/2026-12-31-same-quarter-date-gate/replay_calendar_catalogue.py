"""No-network exact calendar catalogue parity and cross-form accession review.

Requires locally retained physical source objects and externally verified commit
tree pins. Scratch catalogue mtimes deliberately simulated fresh, no source pull
or shared writes. Archive metadata inspected separately; no raw proof implied.
"""
import argparse, collections, datetime as dt, gzip, hashlib, importlib.util, json, pathlib, resource, shutil, tempfile, time

FORMS={'N-PX','N-PX/A'}
def sha(b):return hashlib.sha256(b).hexdigest()
def git(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def stable(r):return json.dumps(r,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode()
def require(b,m):
    if not b:raise ValueError(m)
def pin_read(cache,pin):
    require(0<pin['compressed_bytes']<=24_000_000,'pin size')
    path=cache/(pin['git_blob']+'.gz')
    b=path.read_bytes()
    require(len(b)==pin['compressed_bytes'] and git(b)==pin['git_blob'] and sha(b)==pin['sha256'],'pin mismatch')
    return b
def file_digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def main():
    p=argparse.ArgumentParser()
    for n in ['source','manifest','cache','ledger','output']:p.add_argument('--'+n,type=pathlib.Path,required=True)
    p.add_argument('--source-git',required=True)
    a=p.parse_args()
    manifest=json.loads(a.manifest.read_bytes());l=json.loads(a.ledger.read_bytes())
    require(l['current_manifest']==manifest,'ledger/manifest discrepancy')
    ll=l['current_full_ledger'];require(sha(stable(ll))==l['current_summary']['full_ledger_sha256'],'ledger digest')
    wanted=set(ll)
    require(git(a.source.read_bytes())==a.source_git,'source code pin')
    spec=importlib.util.spec_from_file_location('exact_sec_history',a.source)
    h=importlib.util.module_from_spec(spec);spec.loader.exec_module(h)
    def deny(*args,**kwargs):raise RuntimeError('network forbidden')
    h.fetch=deny;h.open_sec=deny;h.archive_submission=deny
    network_calls=[]
    def feed(start,known):
        network_calls.append({'known_accession_count':len(known),'known_accession_digest':sha(stable(sorted(known)))})
        return []
    h.current_feed_rows=feed
    cross=[]; archive=manifest['pins']['archive_state.json.gz']
    b=pin_read(a.cache,archive)
    with gzip.GzipFile(fileobj=__import__('io').BytesIO(b)) as f:raw=f.read(350_000_001)
    require(len(raw)<=350_000_000,'archive expansion bound')
    ar=json.loads(raw)
    for acc,r in ar.items():
        if acc in wanted and r.get('form') not in FORMS:
            cross.append({'source':'archive','accession':acc,'form':r.get('form'),'cik':r.get('cik'),'metadata_sha256':sha(stable(r))})
    archive_len=len(ar);del ar,raw,b
    with tempfile.TemporaryDirectory() as d:
        root=pathlib.Path(d);cat=root/'history/catalogue';cat.mkdir(parents=True)
        for q in (1,2,3,4):
            path=f'catalogue/2026Q{q}.json.gz';dest=cat/f'2026Q{q}.json.gz'
            dest.write_bytes(pin_read(a.cache,manifest['pins'][path]))
            h.save(cat/f'2026Q{q}.meta.json',{'fetched_date':'2026-12-31','fixture':'freshness only; retained bytes unchanged'})
        before={str(p.relative_to(root)):file_digest(p) for p in root.rglob('*') if p.is_file()}
        t=time.monotonic()
        rows,errors=h.catalogue(root,'2026-01-01',dt.date(2026,12,31))
        elapsed=time.monotonic()-t
        after={str(p.relative_to(root)):file_digest(p) for p in root.rglob('*') if p.is_file()}
        digest=hashlib.sha256();targets=collections.Counter()
        for r in rows:
            digest.update(stable(r)+b'\n')
            if r.get('form') in FORMS:targets[r['form']]+=1
            elif r.get('accession') in wanted:cross.append({'source':'catalogue','accession':r['accession'],'form':r.get('form'),'cik':r.get('cik'),'metadata_sha256':sha(stable(r))})
        receipt={'schema':'npx-calendar-catalogue-parity-v1','main_commit':manifest['main_commit'],'source_git':a.source_git,'ledger_sha256':sha(a.ledger.read_bytes()),
            'catalogue_rows':len(rows),'catalogue_row_order_digest':digest.hexdigest(),'npx_rows':dict(targets),'archive_metadata_rows':archive_len,
            'known_target_accessions':len(wanted),'cross_form_matching_known_accessions':cross,
            'catalogue_errors':errors,'scratch_files_unchanged':before==after,'scratch_file_count_before':len(before),'scratch_file_count_after':len(after),
            'stubbed_feed_calls':network_calls,'elapsed_seconds':round(elapsed,6),'peak_rss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            'sec_requests':0,'source_writes':0,'calendar_close_accepted':False,'canonical_admission':False,
            'scope':'Retained calendar 2026 catalogue only; synthetic freshness, feed stub, archived metadata not raw. Not full shared writer or actual final cutoff.'}
        require(not errors and before==after,'unexpected scratch changes/errors')
        with a.output.open('xb') as f:f.write(stable(receipt)+b'\n')
if __name__=='__main__':main()
