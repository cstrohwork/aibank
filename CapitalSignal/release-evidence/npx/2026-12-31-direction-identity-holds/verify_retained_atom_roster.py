"""Verify retained literal SEC header dates against exact pre-close source/roster.
Read-only. No SEC network, canonical admission, or calendar closure. The local
manifest must be independently bound to the reviewed Git tree by the caller.
"""
import argparse, collections, datetime as dt, gzip, hashlib, io, json, pathlib, re, tarfile, xml.etree.ElementTree as ET
ARCH='archive_state.json.gz'
HEND=b'</SEC-HEADER>'
FORMS={'N-PX','N-PX/A'}
LABELS=['ACCESSION NUMBER','CONFORMED SUBMISSION TYPE','FILED AS OF DATE','CENTRAL INDEX KEY','CONFORMED PERIOD OF REPORT']
def need(ok,msg):
    if not ok: raise ValueError(msg)
def packed(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode()
def sha(x):return hashlib.sha256(x).hexdigest()
def git(x):return hashlib.sha1(b'blob '+str(len(x)).encode()+b'\0'+x).hexdigest()
def unique(pairs):
    out={}
    for k,v in pairs:
        need(k not in out,'duplicate JSON key');out[k]=v
    return out
def decode(x):return json.loads(x,object_pairs_hook=unique)
def load_small(path,limit):
    with path.open('rb') as f:b=f.read(limit+1)
    need(len(b)<=limit,'bounded metadata file')
    return decode(b)
def read_archive(path,manifest):
    pin=manifest['pins'][ARCH]
    n=pin['compressed_bytes']
    need(type(n) is int and 0<n<=24_000_000,'archive size pin')
    with path.open('rb') as f:b=f.read(n+1)
    need(len(b)==n and git(b)==pin['git_blob'] and sha(b)==pin['sha256'],'archive pin mismatch')
    with gzip.GzipFile(fileobj=io.BytesIO(b)) as f:r=f.read(350_000_001)
    need(len(r)<=350_000_000,'expanded archive limit')
    result=decode(r)
    need(isinstance(result,dict),'archive mapping')
    return result
def date8(s):
    try:
        need(bool(re.fullmatch(r'\d{8}',s)),'literal date')
        return dt.datetime.strptime(s,'%Y%m%d').date().isoformat()
    except (ValueError,TypeError):return None
def cover_summary(prefix,row,header_period):
    """Exactly the first submission XML document, not proxy-table rows."""
    result={'state':'held','reasons':[]}
    try:
        d=prefix.split(b'<DOCUMENT>',1)[1].split(b'</DOCUMENT>',1)
        need(len(d)==2,'bounded first document not complete')
        doc=d[0];typ=re.findall(rb'(?m)^<TYPE>([^\r\n]+)',doc)
        need(typ==[row['form'].encode()],'first document type mismatch')
        xml=doc.split(b'<XML>',1)[1].split(b'</XML>',1)
        need(len(xml)==2,'cover XML absent')
        xml=xml[0].strip()
        need(b'<!DOCTYPE' not in xml.upper() and b'<!ENTITY' not in xml.upper(),'unsupported XML declaration')
        root=ET.fromstring(xml)
        def tag(e):return e.tag.rsplit('}',1)[-1]
        def vals(path):
            cur=[root]
            for part in path.split('/'):cur=[c for e in cur for c in e if tag(c)==part]
            return [(e.text or '').strip() for e in cur]
        need(tag(root)=='edgarSubmission','unexpected cover root')
        paths={'submission_type':'headerData/submissionType','cik':'headerData/filerInfo/filer/issuerCredentials/cik',
               'registrant_type':'headerData/filerInfo/registrantType','period_of_report':'headerData/filerInfo/periodOfReport',
               'report_calendar_year':'formData/coverPage/reportCalendarYear',
               'report_type':'formData/coverPage/reportInfo/reportType',
               'is_amendment':'formData/coverPage/amendmentInfo/isAmendment',
               'amendment_no':'formData/coverPage/amendmentInfo/amendmentNo',
               'amendment_type':'formData/coverPage/amendmentInfo/amendmentType'}
        fields={k:vals(v) for k,v in paths.items()}
        def one(k):return fields[k][0] if len(fields[k])==1 else None
        date=None
        try:
            val=one('period_of_report'); parsed=dt.datetime.strptime(val,'%m/%d/%Y')
            if parsed.strftime('%m/%d/%Y')==val:date=parsed.date().isoformat()
        except (TypeError,ValueError):pass
        reasons=[]
        if one('submission_type')!=row['form'] or one('cik')!=row['cik']:reasons.append('cover_identity_disagreement')
        if date is None or date!=header_period:reasons.append('cover_header_period_disagreement_or_unknown')
        if one('report_type') is None:reasons.append('cover_report_type_unknown')
        if row['form']=='N-PX/A' and (one('is_amendment')!='Y' or not one('amendment_no') or not one('amendment_type')):reasons.append('amendment_cover_incomplete')
        result={'state':'metadata_exact' if not reasons else 'held','cover_xml_sha256':sha(xml),
                'fields':fields,'period_literal':date,'reasons':reasons,
                'default_june30_2026_period_literal':date=='2026-06-30',
                'report_type_literal':one('report_type'),
                'notice_only_report_literal':('NOTICE REPORT' in one('report_type')) if one('report_type') else None}
    except (ValueError,IndexError,ET.ParseError) as exc:result['reasons']=[str(exc)]
    return result
def raw_header(gz,row):
    need(len(gz)==row['archive_bytes'],'exact archived gzip length')
    n=row['raw_bytes'];need(type(n) is int and 0<n<=150_000_000,'raw size bound')
    digest=hashlib.sha256();head=bytearray();total=0
    with gzip.GzipFile(fileobj=io.BytesIO(gz)) as f:
        while True:
            b=f.read(1_048_576)
            if not b:break
            total+=len(b);need(total<=n,'raw exceeds exact pin')
            digest.update(b)
            if len(head)<2_000_000:head.extend(b[:2_000_000-len(head)])
    need(total==n and digest.hexdigest()==row['sha256'],'raw digest/size mismatch')
    need(HEND in head and head[:head.index(HEND)].count(b'<SEC-HEADER>')==1,'bounded literal header unclear')
    h=bytes(head[:head.index(HEND)])
    fields={label:[v.decode('ascii') for v in re.findall(rb'(?mi)^[ \t]*'+label.encode()+rb':[ \t]*([^\r\n]+?)[ \t]*\r?$',h)] for label in LABELS}
    ac=[x.decode('ascii') for x in re.findall(rb'<ACCEPTANCE-DATETIME>(\d{14})',h)]
    reasons=[]
    for label,value in (('ACCESSION NUMBER',row['accession']),('CONFORMED SUBMISSION TYPE',row['form']),('CENTRAL INDEX KEY',row['cik'])):
        if fields[label]!=[value]:reasons.append('literal_'+label.lower().replace(' ','_')+'_conflict')
    dates=fields['FILED AS OF DATE']
    filed=date8(dates[0]) if len(dates)==1 else None
    if filed is None:reasons.append('literal_filed_date_unproven')
    elif filed!=row['filing_date']:reasons.append('literal_filed_date_conflicts_archive')
    cycles=fields['CONFORMED PERIOD OF REPORT']
    cycle=date8(cycles[0]) if len(cycles)==1 else None
    if cycle is None:reasons.append('literal_reporting_cycle_unproven')
    return {'member_gzip_sha256':sha(gz),'raw_sha256':digest.hexdigest(),'raw_bytes':total,
            'header':fields,'literal_filed_date':filed,'reporting_cycle_literal':cycle,
            'acceptance_datetime_literal':ac,'raw_date_identity_and_cycle_match':not reasons,
            'cover':cover_summary(bytes(head),row,cycle),
            'reasons':reasons,'canonical_admission':False}
def read_asset(path,asset,rows):
    n=asset['size'];need(type(n) is int and 0<n<=200_000_000,'asset size bound')
    need(path.is_file() and path.stat().st_size==n,'asset missing or length mismatch')
    with path.open('rb') as f:digest=hashlib.file_digest(f,'sha256').hexdigest()
    need(asset['digest']=='sha256:'+digest,'provider digest mismatch')
    need(all(r['release_asset_sha256']==digest and r['release_asset_url']==asset['browser_download_url'] for r in rows),'archive asset identity mismatch')
    expected={r['raw_file']:r for r in rows}
    need(len(expected)==len(rows),'duplicate raw member request')
    with tarfile.open(path,'r:') as t:
        matches=collections.defaultdict(list)
        for m in t:
            if m.name in expected or m.name=='MANIFEST.json':matches[m.name].append(m)
        need(set(matches)==set(expected)|{'MANIFEST.json'} and all(len(v)==1 and v[0].isfile() for v in matches.values()),'missing/ambiguous tar members')
        man=matches['MANIFEST.json'][0];need(0<man.size<=4_000_000,'manifest limit')
        mf=decode(t.extractfile(man).read())
        need(isinstance(mf,list),'manifest structure')
        result={}
        for member,row in expected.items():
            r=[m for m in mf if m.get('accession')==row['accession']]
            target={'accession':row['accession'],'member':member,'sha256':row['sha256'],'source':row['source']}
            need(r==[target],'exact manifest identity')
            m=matches[member][0];need(m.size==row['archive_bytes'] and 0<m.size<=12_000_000,'member size mismatch')
            item=raw_header(t.extractfile(m).read(),row)
            item.update(manifest_record=target,tar_sha256=digest,tar_bytes=n,asset_id=asset['id'],archive_row_sha256=sha(packed(row)),
                        archive_filing_date=row['filing_date'],raw_file=member,source=row['source'])
            result[row['accession']]=item
    return result
def audit(manifest,boundary,archive_path,assets,retained):
    need(boundary['main_commit']==manifest['main_commit'] and boundary['input_manifest_sha256']==sha(packed(manifest)),'same-commit boundary binding')
    roster=boundary['review_roster'];need(boundary['review_roster_sha256']==sha(packed(roster)),'boundary roster hash')
    archive=read_archive(archive_path,manifest); groups=collections.defaultdict(list)
    for a,e in sorted(roster.items()):
        row=archive.get(a)
        need(row is not None and row.get('accession')==a and row.get('form') in FORMS and row.get('discovery_source')=='sec_latest_filings_atom','legacy raw roster identity')
        need(any(o['path']==ARCH and o['metadata_sha256']==sha(packed(row)) for o in e['observations']),'boundary exact archive row binding')
        groups[row['release_asset_url']].append(row)
    del archive
    need(len(assets)<=32 and sum(x['size'] for x in assets)<=1_350_000_000,'bounded aggregate assets')
    by_url={a['browser_download_url']:a for a in assets}
    need(len(by_url)==len(assets) and set(by_url)==set(groups),'exact asset roster')
    verified={};failed={}
    for url,rs in groups.items():
        a=by_url[url]
        name=a['name'];need(re.fullmatch(r'sec-[0-9a-f]{24}\.tar',name) and url.endswith('/'+name),'retained asset path')
        need(sorted(a['accessions'])==sorted(r['accession'] for r in rs),'exact selected accession roster')
        try:verified.update(read_asset(retained/name,a,rs))
        except (ValueError,KeyError,OSError,tarfile.TarError,EOFError) as exc:
            for r in rs:failed[r['accession']]={'reason':str(exc),'asset':url}
    return {'schema':'npx-retained-atom-literal-header-audit-v1','main_commit':manifest['main_commit'],
            'manifest_sha256':sha(packed(manifest)),'boundary_roster_sha256':sha(packed(roster)),
            'known_roster_count':len(roster),'unique_asset_count':len(assets),'provider_asset_bytes':sum(a['size'] for a in assets),
            'verified_count':len(verified),'literal_date_identity_cycle_match_count':sum(r['raw_date_identity_and_cycle_match'] for r in verified.values()),
            'raw_verified_bytes':sum(r['raw_bytes'] for r in verified.values()),'forms':dict(collections.Counter(r['header']['CONFORMED SUBMISSION TYPE'][0] if len(r['header']['CONFORMED SUBMISSION TYPE'])==1 else 'unknown' for r in verified.values())),
            'cycles':dict(collections.Counter(str(r['reporting_cycle_literal']) for r in verified.values())),
            'cover_metadata_exact_count':sum(r['cover']['state']=='metadata_exact' for r in verified.values()),
            'cover_report_types':dict(collections.Counter(str(r['cover'].get('report_type_literal')) for r in verified.values())),
            'cover_default_period_literal_count':sum(r['cover'].get('default_june30_2026_period_literal') is True for r in verified.values()),
            'cover_notice_literal_count':sum(r['cover'].get('notice_only_report_literal') is True for r in verified.values()),
            'literal_filing_date_years':dict(collections.Counter((r['literal_filed_date'] or 'unknown')[:4] for r in verified.values())),
            'reasons':dict(collections.Counter(v for r in verified.values() for v in r['reasons'])),
            'verified':verified,'failed':failed,'verified_roster_sha256':sha(packed(verified)),
            'archive_tree_binding_locally_verified':False,'calendar_close_accepted':False,'canonical_admissions':0,'sec_requests':0}
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('manifest','boundary','archive','assets','retained','output'):parser.add_argument('--'+name,type=pathlib.Path,required=True)
    a=parser.parse_args()
    out=audit(load_small(a.manifest,100_000),load_small(a.boundary,2_000_000),a.archive,load_small(a.assets,500_000),a.retained)
    with a.output.open('xb') as f:f.write(packed(out)+b'\n')
    print({k:v for k,v in out.items() if k not in ('verified','failed')})
    print('failed',out['failed'])
if __name__=='__main__':main()
