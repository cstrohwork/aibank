"""Read-only exact Git archive/catalogue delta; no SEC retrieval or candidate writes."""
import collections,datetime,gc,gzip,hashlib,io,json,re,time,urllib.error,urllib.request
ROOT='https://raw.githubusercontent.com/cstrohwork/aibank/'
H='CapitalSignal/data/history/'
PINS={
 'frozen':('8ffcad2f488153fa2b8068db7af43de501e5a5d4','abd7de2f0eec89c0aa0e2c03661dd61671cc7b6e',17499264),
 'prior':('b5b3aa8ced83c9ce55265667bd7908aca8b0feb9','51733eac96fa442756175b6a63d84fbba38dbec3',17890416),
 'current':('631e4833aa8ef942d1d7b9312b544c5d54bab296','d69cfdf2e4c63ad94fd71262de920aac6a64f178',17938766),
}
CAT={
 '2026Q1':('3d2b885cad982253163974c8dad1bcbdb10dd8a9',5586521),
 '2026Q2':('b7d7f01de253e43b231a51bfb59b2122afd7511e',5504888),
 '2026Q3':('73eacf256ae921977d798cf6f5b610474dfe0b73',4834632),
 '2026Q4':('463fc3bc0d311a6560155dd570dbe34d5202092e',2701882)
}
WITNESS='0001903883-26-000002'
WITNESS_CIK='0001903883'
WITNESS_SHA='b44bf754cb1027b45716942bbd381aab19a8845334e79ff81f4f4e4a861ab237'
ACC=re.compile(r'\d{10}-\d{2}-\d{6}\Z')
SHA=re.compile(r'[0-9a-f]{64}\Z')
FORMS={'N-PX','N-PX/A'}
def fail(s):raise ValueError(s)
def sha(b):return hashlib.sha256(b).hexdigest()
def jhash(x):return sha(json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode())
def git(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def download(ref,path,pin,size):
    if size>20_000_000:fail('compressed bound exceeded')
    for i in range(2):
        try:
            req=urllib.request.Request(ROOT+ref+'/'+H+path,headers={'User-Agent':'CapitalSignal-isolated-Git-archive-audit','Accept-Encoding':'identity'})
            with urllib.request.urlopen(req,timeout=30) as r:
                b=r.read(size+1)
            break
        except urllib.error.HTTPError as e:
            if i or e.code not in (429,500,502,503,504):raise
            time.sleep(2)
        except (TimeoutError,urllib.error.URLError):
            if i:raise
            time.sleep(2)
    if len(b)!=size or git(b)!=pin:fail('immutable Git archive mismatch '+path)
    with gzip.GzipFile(fileobj=io.BytesIO(b)) as g:raw=g.read(350_000_001)
    if len(raw)>350_000_000:fail('expanded bound exceeded')
    q=json.loads(raw)
    return q,{'path':path,'commit':ref,'git_blob':pin,'compressed_bytes':size,'sha256':sha(b),'uncompressed_bytes':len(raw)}
def is_target(x):return isinstance(x,dict) and x.get('form') in FORMS and str(x.get('filing_date','')).startswith('2026')
def ident(x):
    f=str(x.get('filing_date',''));d=datetime.date.fromisoformat(f);c=str(x.get('cik',''))
    if not c.isdigit() or len(c)>10:fail('invalid target CIK')
    return (c.zfill(10),x.get('form'),d.isoformat())
def rawkey(x):
    return (ident(x),x.get('sha256'),x.get('raw_bytes'),x.get('status'))
def pinned(x):
    return x.get('status')=='archived' and isinstance(x.get('sha256'),str) and bool(SHA.fullmatch(x['sha256'])) and type(x.get('raw_bytes')) is int and x['raw_bytes']>0
def counts(d):
    c=collections.Counter()
    for x in d.values():
        _,f,date=ident(x);q=(int(date[5:7])-1)//3+1;c[(q,f)]+=1
    return {f'Q{q}':{f:c[(q,f)] for f in sorted(FORMS)} for q in range(1,5)}
def summary(cat,arch):
    conflict=[a for a in cat.keys()&arch.keys() if ident(cat[a])!=ident(arch[a])]
    if conflict:fail('archive/catalogue identity conflict')
    union={**cat,**arch};valid={a:r for a,r in arch.items() if pinned(r)}
    missing=set(union)-set(valid)
    return {'known':len(union),'archive_metadata_targets':len(arch),'archived_source_pinned':len(valid),'catalogue_only':len(cat.keys()-arch.keys()),'archive_only':len(arch.keys()-cat.keys()),'not_source_pinned':len(missing),'known_by_quarter_and_form':counts(union),'archived_pinned_by_quarter_and_form':counts(valid),'known_accession_roster_sha256':jhash(sorted(union)),'archived_pinned_roster_sha256':jhash(sorted(valid)),'unarchived_or_unpinned_roster_sha256':jhash(sorted(missing))}
def public_pin(a,x):
    return {'accession':a,'cik':ident(x)[0],'form':ident(x)[1],'filing_date':ident(x)[2],'source_sha256':x.get('sha256'),'raw_bytes':x.get('raw_bytes'),'status':x.get('status')}
def diff(old,new):
    add=sorted(new.keys()-old.keys());removed=sorted(old.keys()-new.keys())
    changes=sorted(a for a in new.keys()&old.keys() if rawkey(old[a])!=rawkey(new[a]))
    meta=sorted(a for a in new.keys()&old.keys() if rawkey(old[a])==rawkey(new[a]) and old[a]!=new[a])
    return {'added':len(add),'removed':len(removed),'source_or_status_changed':len(changes),'metadata_only_changed':len(meta),'added_roster_sha256':jhash(add),'removed_roster_sha256':jhash(removed),'source_changed_roster_sha256':jhash(changes),'metadata_changed_roster_sha256':jhash(meta),'added_records':[public_pin(a,new[a]) for a in add[:100]],'removed_records':[public_pin(a,old[a]) for a in removed[:100]],'source_changes':[{'prior':public_pin(a,old[a]),'current':public_pin(a,new[a])} for a in changes[:100]],'metadata_only_accessions':meta[:100],'details_truncated':max(map(len,(add,removed,changes,meta)))>100}
def witness(cat,arch):
    allrows={**cat,**arch}
    roster={a:r for a,r in allrows.items() if ident(r)[0]==WITNESS_CIK}
    w=arch.get(WITNESS)
    return {'filer_roster':[public_pin(a,r) for a,r in sorted(roster.items())],'filer_roster_sha256':jhash(sorted(roster)),'exact_original_archived':bool(w and pinned(w) and w.get('sha256')==WITNESS_SHA and w.get('raw_bytes')==174047 and ident(w)==(WITNESS_CIK,'N-PX','2026-08-18'))}
def main():
    started=time.monotonic();receipt={'scope':'immutable shared Git archive/catalogue read-only; not live SEC completeness or SQL admission','utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'archive_inputs':{},'catalogue_inputs':{},'archive_summaries':{},'witness':{},'new_canonical_admission':False,'production_writes':False}
    # Q3 first; then every other calendar filing quarter.
    cat={}
    for part in ('2026Q3','2026Q1','2026Q2','2026Q4'):
        pin,size=CAT[part];rows,p=download(PINS['current'][0],'catalogue/'+part+'.json.gz',pin,size)
        if not isinstance(rows,list):fail('catalogue structure')
        p['all_rows']=len(rows);p['target_rows']=0;p['duplicate_target_rows']=0
        for x in rows:
            if not is_target(x):continue
            a=x.get('accession','')
            if not ACC.fullmatch(a):fail('invalid catalogue accession')
            ident(x);p['target_rows']+=1
            if a in cat:
                if ident(cat[a])!=ident(x) or cat[a].get('source')!=x.get('source'):fail('conflicting duplicate target catalogue accession')
                p['duplicate_target_rows']+=1;continue
            cat[a]=x
        receipt['catalogue_inputs'][part]=p;del rows;gc.collect()
    ar={}
    for label,(ref,pin,size) in PINS.items():
        rows,p=download(ref,'archive_state.json.gz',pin,size)
        if not isinstance(rows,dict):fail('archive state structure')
        p['all_records']=len(rows);target={}
        for a,x in rows.items():
            if not is_target(x):continue
            if not ACC.fullmatch(a) or x.get('accession')!=a:fail('archive accession key mismatch')
            ident(x);target[a]=x
        ar[label]=target;receipt['archive_inputs'][label]=p
        receipt['archive_summaries'][label]=summary(cat,target)
        receipt['witness'][label]=witness(cat,target)
        del rows;gc.collect()
    receipt['frozen_to_current']=diff(ar['frozen'],ar['current'])
    receipt['prior_to_current']=diff(ar['prior'],ar['current'])
    receipt['candidate_witness_gate']=(all(w['exact_original_archived'] for w in receipt['witness'].values()) and receipt['witness']['current']['filer_roster']==receipt['witness']['frozen']['filer_roster'] and len(receipt['witness']['current']['filer_roster'])==1 and ar['current'].get(WITNESS)==ar['frozen'].get(WITNESS))
    receipt['wall_seconds']=round(time.monotonic()-started,3)
    print('NPX_ARCHIVE_DELTA_RECEIPT '+json.dumps(receipt,sort_keys=True,separators=(',',':')))
if __name__=='__main__':main()
