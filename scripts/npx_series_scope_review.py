#!/usr/bin/env python3
"""Exact source-scope gate REVIEW for separate fund series filings.

Conservative current annual admission stays unchanged. This read-only exercise
identifies narrow future candidates only when all known same-cycle originals
are present, cover series sets are disjoint and each ballot has exact series
membership. No amendment selection, joint-manager attribution or rates.
"""
import argparse,collections,gzip,hashlib,json,pathlib,re,sqlite3,tarfile,xml.etree.ElementTree as ET
import npx_voting as v
from npx_held_row_review import get_header,raw_by_accession,MAX_RAW,MAX_TAR,MAX_TOTAL_RAW
from npx_manager_reference_review import proposed_manager_references

LEDGER_SHA='a757e05fda37863f9e53919f848c05004d0fdfd22d6426eab4957f075882bb60'
PERIOD='2026-06-30'
FUND_NOTICE='FUND NOTICE REPORT'; FUND_VOTING='FUND VOTING REPORT'
SERIES=re.compile(r'S\d{9}\Z'); CLASS=re.compile(r'C\d{9}\Z')
def sha(b):return hashlib.sha256(b).hexdigest()
def fs(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def canon(o):return json.dumps(o,sort_keys=True,separators=(',',':'),ensure_ascii=False)
def tag(x):return v.local(x.tag)
def kids(x,name):return [y for y in x if tag(y)==name]
def one_child(x,name):
    y=kids(x,name)
    if len(y)!=1:raise ValueError('missing/ambiguous '+name)
    return y[0]
def text1(x,name):
    ys=kids(x,name)
    if len(ys)!=1 or not ys[0].text or not ys[0].text.strip():raise ValueError('missing/ambiguous '+name)
    return ys[0].text.strip()
def optional(x,name):
    ys=kids(x,name)
    if len(ys)>1:raise ValueError('ambiguous '+name)
    return ys[0].text.strip() if ys and ys[0].text and ys[0].text.strip() else None

def series_scope(cover):
    """Exact header and series summary sets with no fuzzy series identity."""
    h=one_child(cover,'headerData');fd=one_child(cover,'formData')
    header=one_child(one_child(h,'seriesClass'),'reportSeriesClass');summary=one_child(fd,'seriesPage')
    scopes={}
    for e in kids(header,'rptSeriesClassInfo'):
        s=text1(e,'seriesId');all_c=optional(e,'includeAllClassesFlag');cs=[text1(c,'classId') for c in kids(e,'classInfo')]
        if not SERIES.fullmatch(s) or s in scopes or any(not CLASS.fullmatch(x) for x in cs) or len(cs)!=len(set(cs)) or all_c not in (None,'true','false','1','0') or (all_c in ('true','1') and cs) or (all_c not in ('true','1') and not cs):raise ValueError('invalid/ambiguous header series/class scope')
        scopes[s]={'include_all_classes':all_c in ('true','1'),'class_ids':sorted(cs)}
    items=kids(one_child(summary,'seriesDetails'),'seriesReports');ids=[]
    for e in items:
        s=text1(e,'idOfSeries');ids.append(s)
        if s not in scopes:raise ValueError('series summary outside header')
        scopes[s]['series_name']=text1(e,'nameOfSeries');scopes[s]['series_lei']=optional(e,'leiOfSeries')
    if not scopes or len(ids)!=len(set(ids)) or set(ids)!=set(scopes) or int(text1(summary,'seriesCount'))!=len(scopes):raise ValueError('series count/header/summary mismatch')
    return scopes

def base_roster_ok(rows):
    return len(rows)>1 and all(r['form']=='N-PX' and r['report_period']==PERIOD and r['parse_state'] in ('parsed','notice') and not r['source_error'] and not r['filer_has_amendment'] and not r['filer_has_unresolved'] and r['same_period_filing_count']==len(rows) and r['annual_proposals']==0 and r['disposition']==('notice_no_ballot' if r['parse_state']=='notice' else 'same_cycle_multiple_reports') for r in rows)

def scope_decision(filings,baseline_accessions=()):
    """Narrow future eligibility; a decision is not canonical admission."""
    reasons=[];seen=set();rows=0;notice_series=0;voting_series=0
    ids={x['accession'] for x in filings}
    if len(filings)<2 or len(ids)!=len(filings):reasons.append('incomplete_or_duplicate_roster')
    if ids & set(baseline_accessions):reasons.append('protected_baseline_accession')
    if len({x['cik'] for x in filings})!=1 or len({x['period'] for x in filings})!=1 or len({x['reporting_person'] for x in filings})!=1 or len({x['file_number'] for x in filings})!=1:reasons.append('cover_identity_mismatch')
    leis={x['reporting_lei'] for x in filings if x['reporting_lei']}
    if len(leis)>1:reasons.append('cover_lei_conflict')
    for a in filings:
        if a['form']!='N-PX' or a['period']!=PERIOD or a['report_type'] not in (FUND_NOTICE,FUND_VOTING) or a['amendment_type'] is not None or a['registrant_type']!='RMIC' or a['year_or_quarter']!='YEAR' or a['report_calendar_year']!='2026':reasons.append('not_original_annual_fund')
        if a['scope_error'] is not None or not a['cover_series']:reasons.append('unknown_cover_series_scope')
        s=set(a['cover_series']);overlap=s&seen
        if overlap:reasons.append('overlapping_report_series')
        seen|=s
        if a['report_type']==FUND_NOTICE:
            notice_series+=len(s)
            if a['ballots'] or a['source_vote_series']:reasons.append('notice_contains_ballot')
        elif a['report_type']==FUND_VOTING:
            voting_series+=len(s);rows+=a['ballots']
            if not a['ballots'] or a['missing_row_series'] or a['unknown_row_series'] or set(a['source_vote_series'])!=s:reasons.append('ballot_series_membership_incomplete')
            if a['duplicate_exact_series_ballot_rows']:reasons.append('duplicate_exact_series_ballot_rows')
        if (a['report_type']==FUND_VOTING and a['other_included_managers']!=0) or a['other_included_managers'] not in (None,0) or a['row_manager_references'] or a['unresolved_manager_references'] or a['manager_scope_inconsistent']:reasons.append('joint_or_unresolved_manager_scope')
        if a['confidential_treatment'] not in (None,'N') or a['notice_other_persons'] or a['explanatory_choice'] not in (None,'N'):reasons.append('confidential_explanatory_or_other_reporting_scope')
    if not rows:reasons.append('no_voting_rows')
    return {'eligible_for_future_review':not reasons,'reasons':sorted(set(reasons)),'candidate_rows':rows if not reasons else 0,'source_ballots':rows,'distinct_declared_series':len(seen),'notice_series':notice_series,'voting_series':voting_series,'canonical_admission':0}

def source_proof(raw,r,src):
    assert sha(raw)==r['source_raw_sha256']==src['sha256']
    assert (get_header(raw,'ACCESSION NUMBER'),get_header(raw,'CONFORMED SUBMISSION TYPE'),v.parse_date(get_header(raw,'FILED AS OF DATE')),v.parse_date(get_header(raw,'CONFORMED PERIOD OF REPORT')))==(r['accession'],r['form'],r['filing_date'],r['report_period'])
    docs=re.findall(rb'<XML>\s*(.*?)\s*</XML>',raw,re.S|re.I);assert len(docs)==len(re.findall(rb'<XML>',raw,re.I)) and docs and not any(re.search(rb'<!DOCTYPE|<!ENTITY',d,re.I) for d in docs)
    roots=[ET.fromstring(d) for d in docs];covers=[x for x in roots if tag(x)=='edgarSubmission'];assert len(covers)==1
    c=covers[0];h=one_child(c,'headerData');fi=one_child(h,'filerInfo');fd=one_child(c,'formData');cover=one_child(fd,'coverPage');report=one_child(cover,'reportInfo')
    cik=text1(one_child(one_child(fi,'filer'),'issuerCredentials'),'cik');type_=text1(report,'reportType');person=text1(one_child(cover,'reportingPerson'),'name');period=v.parse_date(text1(fi,'periodOfReport'))
    assert (cik,period,type_,text1(h,'submissionType'),v.one(c,'amendmentType'))==(r['reporting_investor_id'][4:],r['report_period'],r['report_type'],r['form'],r['amendment_type'])
    p,k,a,state,parsed=v.parse(raw);assert (p,k,a,state,len(parsed))==(r['report_period'],r['report_type'],r['amendment_type'],r['parse_state'],r['as_filed_proposals'])
    try:s=series_scope(c);scope_error=None
    except (ValueError,TypeError) as exc:s={};scope_error=str(exc)
    pts=[y for x in roots if tag(x)=='proxyVoteTable' for y in x if tag(y)=='proxyTable'];assert len(pts)==len(parsed),r['accession']
    missing=unknown=duplicate=0;groups=set();series_counts=collections.Counter();mrefs=set();ballot_sha=hashlib.sha256();series_keys=hashlib.sha256()
    for i,(node,row) in enumerate(zip(pts,parsed),1):
        assert v.proposal(node,i)==row
        f,meeting,categories,series,managers,splits=row
        if not series:missing+=1
        if set(series)-set(s):unknown+=1
        series_counts.update(series);nested=proposed_manager_references(node);mrefs.update(nested)
        # Exact economic row and explicit series tuple only; never use a fuzzy
        # company name, same meeting date or proposal description alone.
        key=canon([f,meeting,categories,series,nested,splits])
        if key in groups:duplicate+=1
        groups.add(key);ballot_sha.update((canon([i,f,meeting,categories,series,nested,splits])+'\n').encode());series_keys.update((canon([i,series])+'\n').encode())
    sm=kids(fd,'summaryPage');manager_count=None;serials=[];inconsistent=False
    if sm:
        assert len(sm)==1;val=optional(sm[0],'otherIncludedManagersCount');manager_count=int(val) if val is not None else None
        serials=v.values(sm[0],'serialNo');inconsistent=(manager_count is not None and manager_count!=len(serials)) or len(serials)!=len(set(serials))
    unknown_refs=sorted(mrefs-set(serials))
    ex=kids(cover,'explanatoryInformation');ex_choice=optional(ex[0],'explanatoryChoice') if len(ex)==1 else None
    return {'accession':r['accession'],'cik':cik,'period':period,'form':r['form'],'report_type':type_,'amendment_type':r['amendment_type'],'registrant_type':text1(fi,'registrantType'),'year_or_quarter':text1(cover,'yearOrQuarter'),'report_calendar_year':text1(cover,'reportCalendarYear'),'filing_date':r['filing_date'],'reporting_person':person,'file_number':text1(cover,'fileNumber'),'reporting_lei':optional(cover,'leiNumber'),'confidential_treatment':optional(report,'confidentialTreatment'),'explanatory_choice':ex_choice,'notice_other_persons':any(tag(e) in ('otherPersonName','otherPersons','otherPerson','otherReportingPerson','otherReportingPersons','otherManagers','otherManager') for e in c.iter()),'cover_series':s,'scope_error':scope_error,'source_vote_series':dict(sorted(series_counts.items())),'missing_row_series':missing,'unknown_row_series':unknown,'duplicate_exact_series_ballot_rows':duplicate,'ballots':len(pts),'other_included_managers':manager_count,'manager_serials':serials,'row_manager_references':sorted(mrefs),'unresolved_manager_references':unknown_refs,'manager_scope_inconsistent':inconsistent,'source_row_sha256':ballot_sha.hexdigest(),'source_series_ordinal_sha256':series_keys.hexdigest(),'source_url':src['source'],'source_raw_sha256':src['sha256'],'source_raw_bytes':len(raw),'source_asset_sha256':src['release_asset_sha256'],'current_annual_rows':0}

def run(archive,prior,ledger,baseline,asset_paths,receipt):
    if not __debug__:raise RuntimeError('assertions required')
    if receipt.exists():raise FileExistsError(receipt)
    b=archive.read_bytes();state=json.loads(gzip.decompress(b));old=json.loads(gzip.decompress(prior.read_bytes()));calendar=lambda s:{k:v for k,v in s.items() if v.get('form') in ('N-PX','N-PX/A') and v['filing_date'].startswith('2026')};assert calendar(state)==calendar(old) and len(calendar(state))==12271
    lr=json.loads(ledger.read_bytes());assert sha(json.dumps(lr,sort_keys=True,separators=(',',':')).encode())==LEDGER_SHA
    by=collections.defaultdict(list)
    for r in lr:by[r['reporting_investor_id']].append(r)
    assets={fs(x):x for x in asset_paths};assert len(assets)==len(asset_paths) and all(x.stat().st_size<=MAX_TAR for x in assets.values())
    db=sqlite3.connect('file:'+str(baseline.resolve())+'?mode=ro',uri=True)
    protected={x[0] for x in db.execute('SELECT accession FROM filings UNION SELECT accession FROM ingestion_errors')};assert db.execute('SELECT count(*) FROM filings').fetchone()[0]==107 and db.execute('SELECT count(*) FROM proposals').fetchone()[0]==619817 and db.execute('SELECT count(*) FROM vote_splits').fetchone()[0]==660390 and db.execute('SELECT count(*) FROM ingestion_errors').fetchone()[0]==3;db.close()
    sel=[]
    for cik,rs in sorted(by.items()):
        if not base_roster_ok(rs):continue
        if not all(r['accession'] in state and state[r['accession']]['release_asset_sha256'] in assets and state[r['accession']]['raw_bytes']<=MAX_RAW for r in rs):continue
        sel.append((cik,rs))
    assert sel;assert sum(state[r['accession']]['raw_bytes'] for _,rs in sel for r in rs)<=MAX_TOTAL_RAW
    proofs={}
    for h,path in assets.items():
        with tarfile.open(path,'r:') as t:
            for _,rs in sel:
                for r in rs:
                    a=r['accession'];src=state[a]
                    if src['release_asset_sha256']!=h:continue
                    assert (src['source'],src['sha256'],src['cik'],src['form'],src['filing_date'])==(r['source_url'],r['source_raw_sha256'],r['reporting_investor_id'][4:],r['form'],r['filing_date'])
                    proofs[a]=source_proof(raw_by_accession(t,src),r,src)
    groups=[]
    for cik,rs in sel:
        p=[proofs[r['accession']] for r in rs];decision=scope_decision(p,protected);exact_disjoint=all(x['cover_series'] and x['scope_error'] is None for x in p) and sum(len(x['cover_series']) for x in p)==len(set().union(*(set(x['cover_series']) for x in p)))
        groups.append({'cik':cik,'filer_name':rs[0]['filer_name'],'calendar_roster_accessions':sorted(x['accession'] for x in p),'exact_disjoint_cover_series':bool(exact_disjoint),'complete_known_cik_roster':True,'decision':decision,'filings':p})
    out={'scope':'Original-source series scope review and fail-closed proposed future eligibility only; no canonical database, row, annual gate or production modification.','main_archive_git':hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest(),'main_archive_sha256':sha(b),'main_archive_bytes':len(b),'calendar_archive_exact_unchanged':True,'overall_archive_records_before':len(old),'overall_archive_records_now':len(state),'ledger_sequence_sha256':LEDGER_SHA,'retained_assets':[{'sha256':h,'bytes':p.stat().st_size} for h,p in assets.items()],'baseline_protected_counts':{'filings':107,'proposals':619817,'splits':660390,'holds':3},'complete_review_groups':len(groups),'complete_review_accessions':len(proofs),'source_raw_bytes':sum(x['source_raw_bytes'] for x in proofs.values()),'source_ballots':sum(x['ballots'] for x in proofs.values()),'disjoint_source_cover_groups':sum(x['exact_disjoint_cover_series'] for x in groups),'future_eligible_review_groups':sum(x['decision']['eligible_for_future_review'] for x in groups),'future_review_candidate_rows':sum(x['decision']['candidate_rows'] for x in groups),'admitted_annual_rows':0,'groups':groups,'official_form_instructions':['https://www.sec.gov/files/formnpx.pdf#page=4','https://www.sec.gov/files/formnpx.pdf#page=6']}
    receipt.write_text(json.dumps(out,indent=2)+'\n');print(json.dumps({k:v for k,v in out.items() if k!='groups'},indent=2));
    for x in groups:print(x['cik'],x['filer_name'],x['decision'])
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--archive',type=pathlib.Path,required=True);p.add_argument('--prior',type=pathlib.Path,required=True);p.add_argument('--ledger',type=pathlib.Path,required=True);p.add_argument('--baseline',type=pathlib.Path,required=True);p.add_argument('--asset',action='append',type=pathlib.Path,required=True);p.add_argument('--receipt',type=pathlib.Path,required=True);a=p.parse_args();run(a.archive,a.prior,a.ledger,a.baseline,a.asset,a.receipt)
