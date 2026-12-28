#!/usr/bin/env python3
"""Read-only original-source amendment/manager-lineage review.
Candidate correction helper for nested otherManager references. No change to
existing parser output, immutable database generations, or annual admission.
"""
import argparse,gzip,hashlib,json,pathlib,re,tarfile,xml.etree.ElementTree as ET
import npx_voting as v

ACCESSIONS=('0001710785-26-000005','0001710785-26-000007')
FILER='cik:0001710785'
LEDGER_SHA='a757e05fda37863f9e53919f848c05004d0fdfd22d6426eab4957f075882bb60'
ARCHIVE_GIT='2dad121e5f3ad0c252db1fdd50edcf9908cf4e4f'
SEC_INSTRUCTIONS='https://www.sec.gov/files/formnpx.pdf#page=3'
def sha(b):return hashlib.sha256(b).hexdigest()
def local(node):return v.local(node.tag)
def children(node,name):return [x for x in node if local(x)==name]

def proposed_manager_references(node):
    """Extract source-scoped tokens only, not globally resolved manager IDs.
    Preserve existing text-form values, plus explicit otherManager descendants
    on the documented direct source path; do not infer from summary or reuse
    a reference across filings. Do not identify an entity from a sequence ID.
    """
    refs=set()
    for manager in children(node,'voteManager'):
        if manager.text and manager.text.strip():refs.add(manager.text.strip())
        for group in children(manager,'otherManagers'):
            for member in children(group,'otherManager'):
                if member.text and member.text.strip():refs.add(member.text.strip())
    return sorted(refs)

def raw_original(record,assets):
    path=assets/(record['release_asset_sha256']+'.tar');assert path.stat().st_size<=20_000_000
    with path.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==record['release_asset_sha256']
    with tarfile.open(path,'r:') as t:
        ms=[x for x in t.getmembers() if x.name.endswith(record['raw_file'])];assert len(ms)==1 and ms[0].isfile()
        z=t.extractfile(ms[0]).read();assert len(z)==record['archive_bytes']
    raw=gzip.decompress(z);assert len(raw)==record['raw_bytes'] and sha(raw)==record['sha256'];return raw,path.stat().st_size

def review_source(raw,ledger):
    assert sha(raw)==ledger['source_raw_sha256']
    docs=re.findall(rb'<XML>\s*(.*?)\s*</XML>',raw,re.I|re.S)
    assert all(not re.search(rb'<!DOCTYPE|<!ENTITY',x,re.I) for x in docs)
    roots=[ET.fromstring(x) for x in docs];covers=[x for x in roots if local(x)=='edgarSubmission'];assert len(covers)==1
    cover=covers[0];get=lambda name:v.one(cover,name)
    report=next(x for x in cover.iter() if local(x)=='coverPage');person=children(report,'reportingPerson');assert len(person)==1
    identity={'cik':get('cik'),'reporting_person':v.one(person[0],'name'),'report_type':get('reportType'),'period':v.parse_date(get('periodOfReport')),'year_or_quarter':get('yearOrQuarter'),'report_calendar_year':get('reportCalendarYear'),'file_number':get('fileNumber'),'crd':get('reportingCrdNumber'),'lei':get('leiNumber'),'other_included_managers_count':get('otherIncludedManagersCount'),'confidential_treatment':get('confidentialTreatment')}
    assert (identity['cik'],identity['period'],identity['report_type'],get('submissionType'),get('amendmentType'))==(ledger['reporting_investor_id'][4:],ledger['report_period'],ledger['report_type'],ledger['form'],ledger['amendment_type'])
    pts=[x for root in roots if local(root)=='proxyVoteTable' for x in children(root,'proxyTable')];assert len(pts)==ledger['as_filed_proposals']==1
    period,kind,amend,state,parsed=v.parse(raw);assert (period,kind,amend,state,len(parsed))==(ledger['report_period'],ledger['report_type'],ledger['amendment_type'],ledger['parse_state'],ledger['as_filed_proposals'])
    row=parsed[0];p=pts[0];assert v.proposal(p,1)==row
    return {'identity':identity,'submission_type':get('submissionType'),'is_amendment':get('isAmendment'),'amendment_number':get('amendmentNo'),'amendment_type':get('amendmentType'),'source_row_ordinal':1,'proposal_fields':row[0],'meeting_date':row[1],'categories':row[2],'series':row[3],'current_parser_manager_refs':row[4],'source_scoped_manager_refs':proposed_manager_references(p),'vote_splits':row[5]}

def run(archive,ledger,assets,output):
    if not __debug__:raise RuntimeError('integrity assertions required')
    b=archive.read_bytes();assert hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()==ARCHIVE_GIT;state=json.loads(gzip.decompress(b))
    rows=json.loads(ledger.read_bytes());assert sha(json.dumps(rows,sort_keys=True,separators=(',',':')).encode())==LEDGER_SHA
    rs=[x for x in rows if x['reporting_investor_id']==FILER];assert {r['accession'] for r in rs}==set(ACCESSIONS) and len(rs)==2
    out=[]
    for accession in ACCESSIONS:
        rec=state[accession];r=next(x for x in rs if x['accession']==accession)
        assert r['filer_has_amendment']==1 and r['filer_has_unresolved']==0 and r['same_period_filing_count']==2 and r['disposition']=='amendment_review' and r['annual_proposals']==0
        assert (rec['source'],rec['sha256'],rec['form'],rec['filing_date'])==(r['source_url'],r['source_raw_sha256'],r['form'],r['filing_date'])
        raw,size=raw_original(rec,assets);proof=review_source(raw,r)
        out.append({'ledger':r,'source_sha256':sha(raw),'source_bytes':len(raw),'archive_member':rec['raw_file'],'archive_member_bytes':rec['archive_bytes'],'archive_asset_url':rec['release_asset_url'],'archive_asset_sha256':rec['release_asset_sha256'],'archive_asset_bytes':size,'cover_and_ballot':proof})
    a,c=[x['cover_and_ballot'] for x in out];assert a['identity']==c['identity'] and a['identity']['other_included_managers_count']=='0'
    assert (a['submission_type'],a['is_amendment'],a['amendment_number'],a['amendment_type'])==('N-PX',None,None,None)
    assert (c['submission_type'],c['is_amendment'],c['amendment_number'],c['amendment_type'])==('N-PX/A','Y','1','RESTATEMENT')
    assert all(a[k]==c[k] for k in ('source_row_ordinal','proposal_fields','meeting_date','categories','series','vote_splits'))
    assert a['current_parser_manager_refs']==c['current_parser_manager_refs']==[] and a['source_scoped_manager_refs']==['8'] and c['source_scoped_manager_refs']==[]
    result={'scope':'One exact same-period restatement original pair; candidate lineage correction only. Retain both original and restatement, unresolved original manager reference, zero annual admission; no existing database mutation.','official_instruction':SEC_INSTRUCTIONS,'archive_git':ARCHIVE_GIT,'filing_ledger_sequence_sha256':LEDGER_SHA,'results':out,'as_filed_rows_preserved':2,'annual_rows_preserved':0,'identified_difference':'Original nested otherManager reference 8, absent in restatement; cover says zero other included managers. Existing parser discards nested token. Do not assign 8 to any manager.','suggested_correction':'Future source-backed lineage review should retain explicit scoped nested token and validate against that accession cover; never join unresolved reference to another filing. No restatement admission or source supersession applied.','no_admission':True}
    output.write_text(json.dumps(result,indent=2)+'\n');print('exact same-period pair, original nested reference 8, restatement none, both annual-held')
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    for n in ('archive','ledger','assets','output'):a.add_argument('--'+n,required=True,type=pathlib.Path)
    run(**vars(a.parse_args()))
