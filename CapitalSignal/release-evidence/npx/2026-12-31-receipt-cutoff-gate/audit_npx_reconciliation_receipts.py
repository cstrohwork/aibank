"""Read-only #466 retained receipt audit. Metadata is not SEC raw proof or admission."""
import argparse, collections, datetime as dt, gzip, hashlib, io, json, pathlib, re

ARCH='archive_state.json.gz'
PARTS={f'catalogue/2026Q{q}.json.gz' for q in range(1,5)}
ADJ='catalogue/2027Q1.json.gz'
RECEIPT='catalogue/reconciliation/npx-adjacent.json.gz'
FORMS={'N-PX','N-PX/A'}
ATOM='sec_latest_filings_atom'
def need(ok,msg):
    if not ok: raise ValueError(msg)
def packed(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode()
def sha(x):return hashlib.sha256(x).hexdigest()
def git(x):return hashlib.sha1(b'blob '+str(len(x)).encode()+b'\0'+x).hexdigest()
def hexstr(x,n):return isinstance(x,str) and bool(re.fullmatch('[0-9a-f]{%d}'%n,x))
def unique(pairs):
    out={}
    for k,v in pairs:
        need(k not in out,'duplicate JSON key');out[k]=v
    return out
def decode(x):return json.loads(x,object_pairs_hook=unique)
def load_pin(cache,pin):
    n=pin.get('compressed_bytes')
    need(type(n) is int and 0<n<=24_000_000 and hexstr(pin.get('git_blob'),40) and hexstr(pin.get('sha256'),64),'invalid blob pin')
    with (cache/(pin['git_blob']+'.gz')).open('rb') as f:b=f.read(n+1)
    need(len(b)==n and git(b)==pin['git_blob'] and sha(b)==pin['sha256'],'pin mismatch')
    with gzip.GzipFile(fileobj=io.BytesIO(b)) as f:r=f.read(350_000_001)
    need(len(r)<=350_000_000,'expanded limit')
    return decode(r)
def ident(r):
    a,c,f,d=r.get('accession'),str(r.get('cik','')),r.get('form'),r.get('filing_date')
    need(isinstance(a,str) and re.fullmatch(r'[0-9]{10}-[0-9]{2}-[0-9]{6}',a),'accession')
    need(c.isascii() and c.isdecimal() and 0<len(c)<=10 and int(c)>0,'CIK')
    need(isinstance(f,str) and f and isinstance(d,str),'form/date')
    day=dt.date.fromisoformat(d);need(day.isoformat()==d,'date')
    return a,c.zfill(10),f,d
def quarter(d):
    day=dt.date.fromisoformat(d);return f'{day.year}Q{(day.month-1)//3+1}.json.gz'
def validate_receipt(key,rec):
    need(isinstance(rec,dict) and set(rec)=={'accession','master','evidence'},'receipt structure')
    ev=rec['evidence'];need(isinstance(ev,list) and len(ev)>=2,'missing observations')
    for e in ev:
        need(isinstance(e,dict) and set(e)=={'quarter_file','row'} and isinstance(e['row'],dict)
             and re.fullmatch(r'\d{4}Q[1-4]\.json\.gz',e['quarter_file']),'bad evidence')
    need(ev==sorted(ev,key=lambda e:(e['quarter_file'],packed(e['row']))),'noncanonical order')
    need(sha(packed(ev))==key,'receipt digest mismatch')
    master=rec['master'];a,c,f,d=ident(master)
    need(a==rec['accession'],'receipt accession mismatch')
    masters=[e for e in ev if e['row'].get('discovery_source')!=ATOM]
    need(len(masters)==1 and masters[0]['row']==master and masters[0]['quarter_file']==quarter(d),'unique literal master missing')
    need(any(e['row'].get('form') in FORMS for e in ev),'not N-PX evidence')
    reasons=[]
    for e in ev:
        r=e['row'];aa,cc,ff,dd=ident(r)
        need(aa==a,'mixed accession')
        if (cc,ff)!=(c,f):reasons.append('historical_source_identity_conflict')
        if r.get('discovery_source')==ATOM and r.get('filing_date_provisional') is False and dd!=d:
            reasons.append('historical_literal_date_conflict')
        if r.get('discovery_source')==ATOM and r.get('filing_date_provisional') is not False:
            reasons.append('provisional_or_legacy_atom_requires_raw_date_review')
    if f not in FORMS: reasons.append('non_target_master_hold')
    return a,master,ev,reasons
def audit(manifest,binding,cache):
    commit=manifest.get('main_commit');pins=manifest.get('pins',{})
    need(manifest.get('schema')=='npx-cutoff-input-v1' and hexstr(commit,40),'source manifest')
    need(set(pins) in ({ARCH}|PARTS,{ARCH,ADJ}|PARTS),'exact calendar source set')
    need(binding.get('schema')=='npx-receipt-tree-binding-v1' and binding.get('main_commit')==commit
         and binding.get('path')==RECEIPT and hexstr(binding.get('catalogue_tree'),40),'same-commit receipt binding')
    state=binding.get('state');need(state in ('absent','present'),'explicit receipt tree state')
    need((state=='present')==('pin' in binding),'receipt state/pin mismatch')
    raw=load_pin(cache,binding['pin']) if state=='present' else {}
    need(isinstance(raw,dict),'receipt mapping expected')
    groups=collections.defaultdict(list)
    for k,r in raw.items():
        a,m,ev,reasons=validate_receipt(k,r);groups[a].append((k,m,ev,reasons))
    obs=collections.defaultdict(list)
    for path,pin in sorted(pins.items()):
        obj=load_pin(cache,pin)
        need(isinstance(obj,dict if path==ARCH else list),'source structure')
        for k,r in (obj.items() if path==ARCH else enumerate(obj)):
            need(isinstance(r,dict),'row structure')
            a=r.get('accession')
            if path==ARCH and k in groups:need(k==a,'archive key mismatch')
            if a not in groups:continue
            _,c,f,d=ident(r)
            obs[a].append({'path':path,'identity':[c,f,d],'metadata_sha256':sha(packed(r)),'row':r})
        del obj
    result={}
    for a,records in sorted(groups.items()):
        reasons=set();receipts=[];master_ids=set()
        current=obs[a]
        for k,m,ev,rs in records:
            reasons.update(rs);_,c,f,d=ident(m);master_ids.add((c,f,d))
            master_path='catalogue/'+quarter(d)
            matches=[row for row in current if row['path']==master_path and row['metadata_sha256']==sha(packed(m))]
            if len(matches)!=1:reasons.add('current_exact_master_missing_or_duplicate')
            if master_path not in pins:reasons.add('master_quarter_not_supplied_unknown')
            if any(r['identity']!=[c,f,d] for r in current):reasons.add('current_catalogue_or_archive_identity_date_conflict')
            if any(r['path']==ARCH and r['identity']!=[c,f,d] for r in current):reasons.add('retained_archive_raw_identity_date_review')
            if not current:reasons.add('receipt_only_unknown')
            receipts.append({'receipt_sha256':k,'master':m,'evidence':ev,'exact_current_master_count':len(matches)})
        if len(master_ids)>1:reasons.add('multiple_receipt_master_conflict')
        result[a]={'receipts':receipts,'current_observations':current,'reasons':sorted(reasons),
                   'metadata_only':True,'raw_literal_date_verified':False,'canonical_admission':False}
    return {'schema':'npx-receipt-audit-v1','main_commit':commit,'input_manifest_sha256':sha(packed(manifest)),
            'binding':binding,'tree_binding_verified_by_tool':False,
            'receipt_state':'verified_present_bytes' if state=='present' else 'absent_at_reviewed_tree_unknown_not_zero',
            'receipt_count':len(raw) if state=='present' else None,'review_accessions':result,
            'review_roster_sha256':sha(packed(result)),'reason_counts':dict(collections.Counter(v for row in result.values() for v in row['reasons'])),
            'adjacent_state':'present_verified_bytes' if ADJ in pins else 'unknown_not_zero',
            'metadata_only':True,'canonical_admissions':0,'denominator_additions':0,'calendar_close_accepted':False,
            'source_writes':0,'sec_requests':0}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ('manifest','binding','cache','output'):p.add_argument('--'+arg,type=pathlib.Path,required=True)
    a=p.parse_args()
    def small(path):
        with path.open('rb') as f:b=f.read(100_001)
        need(len(b)<=100_000,'manifest limit');return decode(b)
    result=audit(small(a.manifest),small(a.binding),a.cache)
    with a.output.open('xb') as f:f.write(packed(result)+b'\n')
if __name__=='__main__':main()
