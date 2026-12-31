"""Read-only N-PX date evidence inventory, including next-year fallback dates.

Retained exact Git objects only. A catalogue row is corroborating metadata, not
direct literal SEC proof by itself. Never drops identities, rewrites paths,
admits rows, or closes the calendar. An absent adjacent source is unknown.
"""
import argparse, collections, datetime as dt, gzip, hashlib, io, json, pathlib, re
FORMS={'N-PX','N-PX/A'}
ATOM='sec_latest_filings_atom'
PATS=tuple(['archive_state.json.gz']+[f'catalogue/2026Q{i}.json.gz' for i in range(1,5)])
ADJ='catalogue/2027Q1.json.gz'
MAX_COMP=24_000_000
MAX_RAW=350_000_000
def need(ok,msg):
    if not ok: raise ValueError(msg)
def packed(o):return json.dumps(o,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode()
def sha(b):return hashlib.sha256(b).hexdigest()
def git(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def unique(pairs):
    d={}
    for k,v in pairs:
        need(k not in d,'duplicate key')
        d[k]=v
    return d
def decode(b):return json.loads(b,object_pairs_hook=unique)
def date(s):
    need(isinstance(s,str),'date string required')
    d=dt.date.fromisoformat(s)
    need(d.isoformat()==s,'noncanonical date')
    return d
def state(r):
    if r.get('filing_date_provisional') is True:return 'provisional'
    if r.get('discovery_source')!=ATOM:return 'not_atom_tagged'
    if r.get('filing_date_provisional') is False and r.get('filing_date_source')=='atom_summary_filed':return 'literal_atom_metadata'
    return 'legacy_or_unproven_atom'
def identity(r):
    a=r.get('accession');c=str(r.get('cik'));f=r.get('form');d=r.get('filing_date')
    need(isinstance(a,str) and re.fullmatch(r'[0-9]{10}-[0-9]{2}-[0-9]{6}',a) and c.isascii() and c.isdecimal() and len(c)<=10 and int(c)>0 and f in FORMS,'bad N-PX identity')
    date(d)
    return a,c.zfill(10),f,d
def observe(path,r):
    a,c,f,d=identity(r)
    return {'path':path,'cik':c,'form':f,'filing_date':d,'date_evidence':state(r),
            'source':r.get('source'),'metadata_sha256':sha(packed(r)),
            'raw_file':r.get('raw_file'),'raw_sha256':r.get('sha256')}
def scan(inputs):
    records=collections.defaultdict(list)
    for path,obj in inputs.items():
        if path==PATS[0]:
            need(isinstance(obj,dict),'archive expected mapping')
            it=((key,row) for key,row in obj.items())
        else:
            need(isinstance(obj,list),'catalogue expected list')
            it=((None,row) for row in obj)
        for key,r in it:
            need(isinstance(r,dict),'source row expected object')
            if r.get('form') not in FORMS:continue
            a,c,f,d=identity(r)
            if key is not None:need(key==a,'archive key disagreement')
            # Do not filter solely on 2026 before examining adjacent/fallback.
            if date(d).year not in (2026,2027) and state(r) not in ('provisional','legacy_or_unproven_atom'):continue
            records[a].append(observe(path,r))
    review={}
    for a,rr in sorted(records.items()):
        kinds={x['date_evidence'] for x in rr}
        dates={x['filing_date'] for x in rr}
        ids={(x['cik'],x['form']) for x in rr}
        paths=[x['path'] for x in rr if x['path']!=PATS[0]]
        uncertain=bool(kinds & {'provisional','legacy_or_unproven_atom'})
        relevant=any(date(d).year in (2026,2027) for d in dates) or ADJ in paths
        cross=len(set(paths))>1
        conflict=len(dates)>1 or len(ids)>1
        if not relevant or not (uncertain or conflict or cross or len(paths)!=len(set(paths)) or ADJ in paths and any(date(d).year==2026 for d in dates)):continue
        reasons=[]
        if uncertain:reasons.append('date_provenance_requires_literal_review')
        if cross:reasons.append('multiple_catalogue_quarters_same_accession')
        if len(paths)!=len(set(paths)):reasons.append('duplicate_within_catalogue')
        if len(dates)>1:reasons.append('filing_date_conflict_hold')
        if len(ids)>1:reasons.append('identity_conflict_hold')
        if ADJ in paths and any(date(d).year==2026 for d in dates):reasons.append('calendar_2026_in_adjacent_source')
        if uncertain and any(date(d).year==2027 for d in dates):reasons.append('may_be_calendar_2026_even_with_2027_fallback')
        corroboration=any(x['path']!=PATS[0] and x['date_evidence']=='not_atom_tagged' for x in rr)
        review[a]={'observations':rr,'reasons':reasons,'non_atom_tagged_catalogue_metadata_present':corroboration,
                   'literal_raw_date_verified_by_this_tool':False,'canonical_admission':False}
    return review
def read_obj(cache,p):
    need(type(p['compressed_bytes']) is int and 0<p['compressed_bytes']<=MAX_COMP,'compressed size bound')
    need(re.fullmatch(r'[0-9a-f]{40}',p['git_blob']) and re.fullmatch(r'[0-9a-f]{64}',p['sha256']),'pin syntax')
    with (cache/(p['git_blob']+'.gz')).open('rb') as f:b=f.read(MAX_COMP+1)
    need(len(b)==p['compressed_bytes'] and git(b)==p['git_blob'] and sha(b)==p['sha256'],'source byte pin mismatch')
    with gzip.GzipFile(fileobj=io.BytesIO(b)) as f:raw=f.read(MAX_RAW+1)
    need(len(raw)<=MAX_RAW,'expanded bound')
    return decode(raw)
def review(manifest,cache):
    need(manifest.get('schema')=='npx-cutoff-input-v1' and re.fullmatch(r'[0-9a-f]{40}',manifest['main_commit']),'exact current manifest')
    pins=manifest['pins']
    need(set(pins) in (set(PATS),set(PATS)|{ADJ}),'all same-commit source pins required')
    # Stream one source at a time; scan does not retain unrelated rows.
    class Inputs:
        def items(self):
            for path in (*PATS,ADJ):
                if path in pins:yield path,read_obj(cache,pins[path])
    rows=scan(Inputs())
    return {'schema':'npx-filing-date-boundary-audit-v1','main_commit':manifest['main_commit'],
            'input_manifest_sha256':sha(packed(manifest)),'source_pins':pins,
            'adjacent_input':'verified_bytes_present' if ADJ in pins else 'not_supplied_unknown_not_zero',
            'review_count':len(rows),'with_non_atom_catalogue_metadata':sum(x['non_atom_tagged_catalogue_metadata_present'] for x in rows.values()),
            'reason_counts':dict(collections.Counter(r for x in rows.values() for r in x['reasons'])),
            'review_roster_sha256':sha(packed(rows)),'review_roster':rows,
            'tree_binding_verified_by_tool':False,'source_writes':0,'sec_requests':0,
            'canonical_admission':False,'calendar_close_accepted':False}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--manifest',type=pathlib.Path,required=True);p.add_argument('--cache',type=pathlib.Path,required=True);p.add_argument('--output',type=pathlib.Path,required=True)
    a=p.parse_args()
    with a.manifest.open('rb') as f:b=f.read(100001)
    need(len(b)<=100000,'manifest bound')
    out=review(decode(b),a.cache)
    with a.output.open('xb') as f:f.write(packed(out)+b'\n')
if __name__=='__main__':main()
