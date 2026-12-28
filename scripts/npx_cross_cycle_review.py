#!/usr/bin/env python3
"""Bounded original-source review of historical restatements on 2026 filer rosters.

No admission, amendment selection, source acquisition, canonical or production writes.
Only complete known calendar rosters with a single current June 30 original and
explicit earlier June 30 YEAR restatement(s) can be reviewed. Nonannual NEW PROXY
filings never qualify through this gate.
"""
import argparse,collections,gzip,hashlib,json,pathlib,re,sqlite3,tarfile,xml.etree.ElementTree as ET
from contextlib import closing
from npx_series_scope_review import source_proof,tag,kids,one_child,optional,canon,fs,sha
import npx_voting as v
BASE='42728648cfe5532c9a1eb8d1e6bd02b4e450bd18ade684378487b3ca66929d46'
LEDGER='a757e05fda37863f9e53919f848c05004d0fdfd22d6426eab4957f075882bb60'
GAP='4f56a33f5023b89ac862ac7e34635e215030694760485019dab75e3284edb59e'
MAX_RAW=25_000_000
MAX_TOTAL=125_000_000
MAX_TAR=200_000_000
MAX_ASSETS=260_000_000
CURRENT='2026-06-30'
HISTORICAL={'2024-06-30','2025-06-30'}
def calendar(state):return {k:r for k,r in state.items() if r.get('form') in ('N-PX','N-PX/A') and r['filing_date'].startswith('2026')}
def read_original(t,src):
    m=[m for m in t.getmembers() if m.name.endswith(src['raw_file'])]
    assert len(m)==1 and m[0].isfile() and m[0].size==src['archive_bytes']
    with t.extractfile(m[0]) as z:
        with gzip.GzipFile(fileobj=z) as gz:raw=gz.read(MAX_RAW+1)
    assert len(raw)==src['raw_bytes']<=MAX_RAW and sha(raw)==src['sha256'];return raw

def known_roster(rows):
    current=[r for r in rows if r['report_period']==CURRENT]
    older=[r for r in rows if r['report_period']!=CURRENT]
    return (len(current)==1 and bool(older) and current[0]['form']=='N-PX' and current[0]['report_type']=='FUND VOTING REPORT' and current[0]['as_filed_proposals']>0 and current[0]['same_period_filing_count']==1 and
            all(r['form']=='N-PX/A' and r['report_period'] in HISTORICAL and r['amendment_type']=='RESTATEMENT' for r in older) and len({r['report_period'] for r in older})==len(older) and
            all(r['parse_state']=='parsed' and r['as_filed_proposals']>0 and r['filer_has_amendment'] and not r['filer_has_unresolved'] and r['source_error'] is None and r['annual_proposals']==0 and r['disposition']=='amendment_review' and r['same_period_filing_count']==1 for r in rows))

def amendment_header(raw):
    docs=re.findall(rb'<XML>\s*(.*?)\s*</XML>',raw,re.S|re.I)
    assert docs and not any(re.search(rb'<!DOCTYPE|<!ENTITY',d,re.I) for d in docs)
    c=ET.fromstring(docs[0]);assert tag(c)=='edgarSubmission'
    cover=one_child(one_child(c,'formData'),'coverPage')
    # SEC form uses amendmentInfo under coverPage. Search exact unique tags, not explanation text.
    def single(n):
        vals=[(x.text or '').strip() for x in cover.iter() if tag(x)==n]
        if len(vals)>1:raise ValueError('ambiguous '+n)
        return vals[0] if vals else None
    return {'is_amendment':single('isAmendment'),'amendment_no':single('amendmentNo'),'amendment_type':single('amendmentType')}

def decision(filings,protected):
    reasons=[];original=[x for x in filings if x['form']=='N-PX'];older=[x for x in filings if x['form']=='N-PX/A']
    if len(original)!=1 or not older or len(filings)!=len(original)+len(older) or len({x['accession'] for x in filings})!=len(filings):
        return {'future_review_eligible':False,'reasons':['incomplete_roster'],'candidate_rows':0,'annual_rows_added':0}
    o=original[0]
    if {x['accession'] for x in filings}&protected:reasons.append('protected_baseline_accession')
    if any(x['cik']!=o['cik'] or x['file_number']!=o['file_number'] or x['reporting_person'].strip().casefold()!=o['reporting_person'].strip().casefold() or x['registrant_type']!='RMIC' or x['report_type']!='FUND VOTING REPORT' for x in filings):reasons.append('cover_identity_or_report_type_conflict')
    if len({x['reporting_lei'] for x in filings if x['reporting_lei']})>1:reasons.append('cover_lei_conflict')
    if o['period']!=CURRENT or o['year_or_quarter']!='YEAR' or o['report_calendar_year']!='2026' or o['amendment_header']['is_amendment'] not in (None,'N') or o['amendment_header']['amendment_no'] is not None or o['amendment_header']['amendment_type'] is not None:reasons.append('not_clean_current_annual_original')
    if len({x['period'] for x in older})!=len(older) or any(x['period'] not in HISTORICAL or x['year_or_quarter']!='YEAR' or x['report_calendar_year']!=x['period'][:4] or x['amendment_header']['is_amendment']!='Y' or not re.fullmatch('[1-9][0-9]*',x['amendment_header']['amendment_no'] or '') or x['amendment_header']['amendment_type']!='RESTATEMENT' or x['amendment_type']!='RESTATEMENT' for x in older):reasons.append('historical_amendment_period_or_type_unproven')
    # No inference that historic votes replace current votes. Current report scope
    # must stand alone; historical restatements remain held and unchanged.
    if o['scope_error'] or not o['cover_series'] or o['missing_row_series'] or o['unknown_row_series'] or set(o['source_vote_series'])!=set(o['cover_series']):reasons.append('current_series_scope_incomplete')
    if o['duplicate_exact_series_ballot_rows']:reasons.append('current_exact_duplicate_series_ballot')
    if o['other_included_managers']!=0 or o['row_manager_references'] or o['unresolved_manager_references'] or o['manager_scope_inconsistent']:reasons.append('current_joint_or_unresolved_manager_scope')
    if o['confidential_treatment'] not in (None,'N') or o['notice_other_persons'] or o['explanatory_choice'] not in (None,'N'):reasons.append('current_confidential_explanatory_other_scope')
    # Even an explicit historical period does not imply an amendment's own
    # complete scope: preserve it and require exact cover series for review.
    if any(x['scope_error'] or not x['cover_series'] for x in older):reasons.append('historical_cover_series_unproven')
    return {'future_review_eligible':not reasons,'reasons':sorted(set(reasons)),'candidate_rows':o['ballots'] if not reasons else 0,'current_source_rows':o['ballots'],'historical_source_rows':sum(x['ballots'] for x in older),'annual_rows_added':0}

def run(archive,prior,adoption,ledger,baseline,assets,output):
    if not __debug__:raise RuntimeError('assertions required')
    if output.exists():raise FileExistsError(output)
    a=json.loads(gzip.decompress(archive.read_bytes()));old=json.loads(gzip.decompress(prior.read_bytes()));new,prev=calendar(a),calendar(old);d=json.loads(adoption.read_bytes())
    assert d['current_snapshot']['sha256']==fs(archive) and d['previous_snapshot']['sha256']==fs(prior)
    assert set(new)-set(prev)==set(d['added']) and set(prev)<=set(new) and all(prev[k]==new[k] for k in prev) and len(new)==12274 and len(d['added'])==3 and d['candidate_change_required'] is False
    lr=json.loads(ledger.read_bytes());assert sha(json.dumps(lr,sort_keys=True,separators=(',',':')).encode())==LEDGER and len(lr)==12306
    by=collections.defaultdict(list)
    for r in lr:by[r['reporting_investor_id']].append(r)
    paths={fs(x):x for x in assets};assert len(paths)==len(assets) and sum(x.stat().st_size for x in paths.values())<=MAX_ASSETS and all(x.stat().st_size<=MAX_TAR for x in paths.values())
    assert fs(baseline)==BASE
    with closing(sqlite3.connect(baseline.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)) as b:
        protected={x[0] for x in b.execute('SELECT accession FROM filings UNION SELECT accession FROM ingestion_errors')}
        counts={t:b.execute('SELECT count(*) FROM '+t).fetchone()[0] for t in ('filings','proposals','vote_splits','ingestion_errors')}
        assert counts=={'filings':107,'proposals':619817,'vote_splits':660390,'ingestion_errors':3}
    selected=[]
    for cik,rs in sorted(by.items()):
        if not known_roster(rs):continue
        keys={r['accession'] for r in rs};assert {k for k,r in new.items() if r['cik']==cik[4:]}<=keys
        if not all(k in new and new[k]['release_asset_sha256'] in paths and new[k]['raw_bytes']<=MAX_RAW for k in keys):continue
        selected.append((cik,rs))
    assert selected and sum(new[r['accession']]['raw_bytes'] for _,rs in selected for r in rs)<=MAX_TOTAL
    proofs={}
    for pin,p in paths.items():
        with tarfile.open(p,'r:') as t:
            for _,rs in selected:
                for r in rs:
                    key=r['accession'];src=new[key]
                    if src['release_asset_sha256']!=pin:continue
                    assert (src['source'],src['sha256'],src['cik'],src['form'],src['filing_date'])==(r['source_url'],r['source_raw_sha256'],r['reporting_investor_id'][4:],r['form'],r['filing_date'])
                    raw=read_original(t,src);pr=source_proof(raw,r,src);pr['amendment_header']=amendment_header(raw);proofs[key]=pr
                    print('source exact',key,pr['period'],pr['ballots'],flush=True)
    groups=[]
    for cik,rs in selected:
        f=[proofs[r['accession']] for r in rs];dec=decision(f,protected)
        groups.append({'cik':cik,'name':rs[0]['filer_name'],'filings':f,'known_calendar_roster_exact':True,'decision':dec})
    out={'scope':'Complete bounded calendar rosters with actual historical restatement covers and 2026 original source replay. Review only, no annual rows added.','archive_sha256':fs(archive),'adoption_sha256':fs(adoption),'ledger_sequence_sha256':LEDGER,'baseline_sha256':BASE,'baseline_counts':counts,'archive_assets':[{'sha256':h,'bytes':p.stat().st_size} for h,p in paths.items()],'known_filer_rosters_reviewed':len(groups),'source_filings':len(proofs),'source_raw_bytes':sum(x['source_raw_bytes'] for x in proofs.values()),'source_ballots':sum(x['ballots'] for x in proofs.values()),'current_source_rows':sum(g['decision']['current_source_rows'] for g in groups),'historical_source_rows':sum(g['decision']['historical_source_rows'] for g in groups),'future_review_groups':sum(g['decision']['future_review_eligible'] for g in groups),'future_review_rows':sum(g['decision']['candidate_rows'] for g in groups),'annual_rows_added':0,'groups':groups}
    output.write_text(json.dumps(out,indent=2)+'\n');print(json.dumps({k:v for k,v in out.items() if k!='groups'},indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('archive','prior','adoption','ledger','baseline','output'):p.add_argument('--'+n,type=pathlib.Path,required=True)
    p.add_argument('--asset',dest='assets',type=pathlib.Path,action='append',required=True);run(**vars(p.parse_args()))
