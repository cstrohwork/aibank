"""Narrow original/RESTATEMENT series-only lineage evidence; no canonical selection.

SEC Form N-PX instructions B.1 (https://www.sec.gov/files/formnpx.pdf#page=3)
distinguish full restatements from additional voting entries. This review
requires complete known two-accession roster and explicit source statement,
identical ordered non-series XML content, exact amended series scope. It never
assumes that all restatements replace an original or changes the annual view.
"""
import argparse,collections,gzip,hashlib,json,pathlib,re,sqlite3,tarfile,xml.etree.ElementTree as ET
from contextlib import closing
from npx_cross_cycle_review import BASE,LEDGER,CURRENT,calendar,read_original,amendment_header
from npx_series_scope_review import source_proof,tag,canon
from npx_manager_reference_review import proposed_manager_references
from npx_series_sqlite_parity import fsha,sha,uri,values
import npx_voting as v

def roster_ok(rs):
    if len(rs)!=2 or len({r['accession'] for r in rs})!=2:return False
    if {r['form'] for r in rs}!={'N-PX','N-PX/A'}:return False
    o,a=sorted(rs,key=lambda r:r['form'])
    return o['amendment_type'] is None and a['amendment_type']=='RESTATEMENT' and all(r['report_period']==CURRENT and r['parse_state']=='parsed' and r['as_filed_proposals']>0 and r['same_period_filing_count']==2 and r['filer_has_amendment'] and not r['filer_has_unresolved'] and r['source_error'] is None and r['annual_proposals']==0 and r['disposition']=='amendment_review' for r in rs)

def structural(node,omit_series=False):
    # All XML namespaces, attributes, leaf strings and nested data retained.
    # Ignore only whitespace outside meaningful text and direct leaf voteSeries
    # on the proxy row itself, never manager, category, split or other fields.
    return [node.tag,sorted(node.attrib.items()),(node.text or '').strip(),
            [[structural(c), (c.tail or '').strip()] for c in node if not (omit_series and tag(c)=='voteSeries' and len(c)==0 and not c.attrib and not (c.tail or '').strip())]]

def source(raw,ledger,record):
    p=source_proof(raw,ledger,record);p['amendment_header']=amendment_header(raw)
    docs=[ET.fromstring(x) for x in re.findall(rb'<XML>\s*(.*?)\s*</XML>',raw,re.S|re.I)]
    cover,=[e for e in docs if tag(e)=='edgarSubmission']
    from npx_series_scope_review import one_child,kids,optional
    c=one_child(one_child(cover,'formData'),'coverPage')
    times=re.findall(rb'<ACCEPTANCE-DATETIME>(\d{14})',raw);assert len(times)==1
    p['accepted_at_as_filed']=times[0].decode()
    p['crd']=optional(c,'reportingCrdNumber')
    p['conf_denied_expired']=None
    ai=kids(c,'amendmentInfo')
    if ai:p['conf_denied_expired']=optional(ai[0],'confDeniedExpired')
    notes=values(c,'explanatoryNotes');assert len(notes)<=1
    note=notes[0] if notes else ''
    p['note_sha256']=sha(note.encode());p['note_original_accessions']=sorted(set(re.findall(r'\b\d{10}-\d{2}-\d{6}\b',note)))
    p['note_series_ids']=sorted(set(re.findall(r'\bS\d{9}\b',note)))
    p['note_series_only_claim']=bool(re.search(r'to include only the following series',note,re.I) and re.search(r'does not amend, update or change any other items or disclosures',note,re.I))
    nodes=[y for x in docs if tag(x)=='proxyVoteTable' for y in x if tag(y)=='proxyTable'];assert len(nodes)==p['ballots']
    sequence=[];fields=[]
    for x in nodes:
        sequence.append(sha(canon(structural(x,True)).encode()))
        fields.append({**v.direct(x),'__series':values(x,'voteSeries'),'__managers':proposed_manager_references(x),'__splits':[v.direct(z) for z in x.iter() if tag(z)=='voteRecord']})
    p['non_series_ordinal_sha256']=sha(canon(sequence).encode())
    return p,sequence,fields

def decide(o,a,comparison,protected):
    reasons=[]
    if {o['accession'],a['accession']}&protected:reasons.append('protected_baseline')
    if any(o[k]!=a[k] for k in ('cik','file_number','reporting_person','registrant_type','report_type','reporting_lei','crd')):reasons.append('identity_or_report_type_conflict')
    if not (o['form']=='N-PX' and a['form']=='N-PX/A' and o['period']==a['period']==CURRENT and o['year_or_quarter']==a['year_or_quarter']=='YEAR' and o['report_calendar_year']==a['report_calendar_year']=='2026' and o['accepted_at_as_filed']<a['accepted_at_as_filed'] and o['amendment_type'] is None and o['amendment_header']=={'is_amendment':None,'amendment_no':None,'amendment_type':None} and a['amendment_type']=='RESTATEMENT' and a['amendment_header']=={'is_amendment':'Y','amendment_no':'1','amendment_type':'RESTATEMENT'}):reasons.append('not_exact_first_same_cycle_restatement')
    if a['registrant_type']!='RMIC' or a['report_type']!='FUND VOTING REPORT':reasons.append('not_series_fund_scope')
    if a['conf_denied_expired'] not in (None,'N') or any(f['confidential_treatment'] not in (None,'N') or f['other_included_managers']!=0 or f['row_manager_references'] or f['manager_scope_inconsistent'] or f['notice_other_persons'] for f in (o,a)):reasons.append('confidential_or_manager_scope_conflict')
    if o['scope_error'] or a['scope_error'] or not o['cover_series'] or o['cover_series']!=a['cover_series']:reasons.append('cover_series_scope_not_exact')
    if o['source_vote_series'] or o['missing_row_series']!=o['ballots'] or a['missing_row_series'] or a['unknown_row_series'] or set(a['source_vote_series'])!=set(a['cover_series']):reasons.append('not_complete_series_only_correction')
    if o['duplicate_exact_series_ballot_rows'] or a['duplicate_exact_series_ballot_rows']:reasons.append('exact_duplicate_ballot_literals')
    if a['note_original_accessions']!=[o['accession']] or not a['note_series_only_claim'] or set(a['note_series_ids'])!=set(a['cover_series']) or a['explanatory_choice']!='Y':reasons.append('explicit_original_and_series_note_unproven')
    if not comparison['non_series_ordinal_exact'] or not o['ballots']==a['ballots']:reasons.append('non_series_content_changed')
    return {'future_review_eligible':not reasons,'reasons':sorted(set(reasons)),'candidate_restatement_rows':a['ballots'] if not reasons else 0,'original_rows_preserved':o['ballots'],'restatement_rows_preserved':a['ballots'],'annual_rows_added':0}

def compare(o,os,of,a,ac,af):
    diff=collections.Counter()
    for left,right in zip(of,af):
        for k in left.keys()|right.keys():
            if left.get(k)!=right.get(k):diff[k]+=1
    return {'non_series_ordinal_exact':os==ac,'same_non_series_ordinals':sum(l==r for l,r in zip(os,ac)),'non_series_ordinal_changes':sum(l!=r for l,r in zip(os,ac))+abs(len(os)-len(ac)),'direct_changed_fields':dict(sorted(diff.items())),'original_rows':len(os),'restatement_rows':len(ac)}

def run(archive,adoption,gap,ledger_path,baseline,asset_paths,output):
    if not __debug__:raise RuntimeError('assertions required')
    if output.exists():raise FileExistsError(output)
    d=json.loads(adoption.read_bytes());assert d['current_snapshot']['sha256']==fsha(archive) and not d['candidate_change_required']
    shared=calendar(json.loads(gzip.decompress(archive.read_bytes())))
    from npx_archive_adoption_recheck import GAP_SHA
    assert fsha(gap)==GAP_SHA
    isolated=json.loads(gap.read_bytes())['captured'];assert len(set(shared)|set(isolated))==12306
    ledger=json.loads(ledger_path.read_bytes());assert sha(canon(ledger).encode())==LEDGER and {x['accession'] for x in ledger}==set(shared)|set(isolated)
    by=collections.defaultdict(list)
    for r in ledger:by[r['reporting_investor_id']].append(r)
    pins={fsha(x):x for x in asset_paths};assert len(pins)==len(asset_paths) and sum(x.stat().st_size for x in asset_paths)<=150_000_000 and max(x.stat().st_size for x in asset_paths)<=100_000_000
    assert fsha(baseline)==BASE
    with closing(sqlite3.connect(uri(baseline),uri=True)) as db:
        bc={t:db.execute('SELECT count(*) FROM '+t).fetchone()[0] for t in ('filings','proposals','vote_splits','ingestion_errors')}
        assert bc=={'filings':107,'proposals':619817,'vote_splits':660390,'ingestion_errors':3}
        protected={r[0] for r in db.execute('SELECT accession FROM filings UNION SELECT accession FROM ingestion_errors')}
    groups=[]
    for cik,rs in sorted(by.items()):
        if not roster_ok(rs) or not all(r['accession'] in shared and shared[r['accession']]['release_asset_sha256'] in pins for r in rs):continue
        assert {r['accession'] for r in rs}=={k for k,s in (isolated|shared).items() if s['cik']==cik[4:]}
        ps=[]
        for r in sorted(rs,key=lambda r:r['form']):
            s=shared[r['accession']]
            assert (s['source'],s['sha256'])==(r['source_url'],r['source_raw_sha256'])
            with tarfile.open(pins[s['release_asset_sha256']],'r:') as t:raw=read_original(t,s)
            ps.append(source(raw,r,s))
        (o,os,of),(a,ac,af)=ps;c=compare(o,os,of,a,ac,af)
        g={'cik':cik,'name':rs[0]['filer_name'],'original':o,'restatement':a,'comparison':c,'decision':decide(o,a,c,protected)}
        groups.append(g);print(cik,g['decision'],flush=True)
    assert groups
    result={'scope':'Original-source restatement lineage, review only; no selection, no annual admissions.','official_form_instructions':'https://www.sec.gov/files/formnpx.pdf#page=3','archive_sha256':fsha(archive),'adoption_sha256':fsha(adoption),'ledger_sha256':LEDGER,'baseline_sha256':BASE,'baseline_counts':bc,'archive_assets':[{'sha256':h,'bytes':p.stat().st_size} for h,p in pins.items()],'groups':groups,'source_filings':2*len(groups),'original_rows':sum(g['original']['ballots'] for g in groups),'restatement_rows':sum(g['restatement']['ballots'] for g in groups),'future_review_rows':sum(g['decision']['candidate_restatement_rows'] for g in groups),'annual_rows_added':0}
    output.write_text(json.dumps(result,indent=2)+'\n');print({k:v for k,v in result.items() if k!='groups'})
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('archive','adoption','gap','ledger_path','baseline','output'):p.add_argument('--'+n.replace('_','-'),type=pathlib.Path,required=True)
    p.add_argument('--asset',dest='asset_paths',action='append',type=pathlib.Path,required=True);run(**vars(p.parse_args()))
