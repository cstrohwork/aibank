#!/usr/bin/env python3
"""Bounded follow-up of *unattempted* complete same-cycle original rosters.

Reuse one already-retained SEC archive tar (no network or new source intake),
strictly cap decompressed source bytes and apply the same previous narrow
series/class review-only gate, never annual admission. Largest ballot groups
first, atomic complete roster selection, explicit scope/raw/hold receipts.
"""
import argparse,collections,gzip,hashlib,json,pathlib,sqlite3,tarfile
from contextlib import closing
from npx_series_scope_review import base_roster_ok,source_proof,scope_decision,canon
from npx_cross_cycle_review import BASE,LEDGER,GAP,calendar,read_original,amendment_header
from npx_series_sqlite_parity import fsha,sha,uri
CAP_BYTES=60_000_000
CAP_FILE=15_000_000
CAP_ASSET=200_000_000
PRIOR='7409e17d231a9c7cf27a65e45c014c9eba9664c62ac1007854b45b60be31bd81'
def load(p):return json.loads(p.read_bytes())

def select(by,state,gap,asset,attempted,cap=CAP_BYTES):
    """Keep complete CIK rosters and all sources; never select partial groups."""
    possible=[];deferred=[]
    for cik,rs in sorted(by.items()):
        if cik in attempted or not base_roster_ok(rs):continue
        keys={r['accession'] for r in rs}; shared={a for a,r in state.items() if r['cik']==cik[4:]};isolated={a for a,r in gap.items() if r['cik']==cik[4:]}
        assert keys==shared|isolated and len(keys)==len(rs)
        if not all(a in state and state[a].get('release_asset_sha256')==asset and state[a]['status']=='archived' and state[a]['raw_bytes']<=CAP_FILE for a in keys):continue
        ballots=sum(r['as_filed_proposals'] for r in rs);raw=sum(state[a]['raw_bytes'] for a in keys)
        if not ballots:
            deferred.append({'cik':cik,'source_ballots':0,'raw_bytes':raw,'reason':'zero_ballot_roster'});continue
        possible.append((ballots,raw,cik,rs))
    used=0;selected=[]
    for ballots,raw,cik,rs in sorted(possible,key=lambda x:(-x[0],x[2])):
        if used+raw>cap:
            deferred.append({'cik':cik,'source_ballots':ballots,'raw_bytes':raw,'reason':'whole_roster_exceeds_remaining_budget'});continue
        selected.append((cik,rs));used+=raw
    return selected,deferred,used

def run(archive,archive_receipt,prior_archive,prior_review,ledger,gap,baseline,asset,output,additional_review=(),additional_review_sha=()):
    if not __debug__:raise RuntimeError('assertions required')
    assert not output.exists()
    proof=load(archive_receipt);blob=archive.read_bytes();assert fsha(archive)==proof['archive_sha256'] and proof['calendar_rows_exact'] and proof['catalogue_pins_exact']
    assert hashlib.sha1(f'blob {len(blob)}\0'.encode()+blob).hexdigest()==proof['archive_git']
    state_all=json.loads(gzip.decompress(blob));state=calendar(state_all);old=calendar(json.loads(gzip.decompress(prior_archive.read_bytes())))
    assert state==old and len(state)==12276
    assert fsha(prior_review)==PRIOR
    prior=load(prior_review);attempted={g['cik'] for g in prior['groups']}
    assert len(additional_review)==len(additional_review_sha)
    for path,pin in zip(additional_review,additional_review_sha):
        assert fsha(path)==pin
        p=load(path);assert p['ledger_sequence_sha256']==LEDGER and p['baseline_sha256']==BASE and p['admitted_annual_rows']==0
        attempted.update(g['cik'] for g in p['groups'])
        attempted.update(g['cik'] for g in p.get('unresolved_group_errors',[]))
    lr=load(ledger);assert sha(canon(lr).encode())==LEDGER and len(lr)==12306
    assert fsha(gap)==GAP;gap_state=load(gap)['captured']
    assert set(state)|set(gap_state)=={r['accession'] for r in lr}
    by=collections.defaultdict(list)
    for r in lr:by[r['reporting_investor_id']].append(r)
    assert fsha(baseline)==BASE
    with closing(sqlite3.connect(uri(baseline),uri=True)) as db:
        protected={r[0] for r in db.execute('SELECT accession FROM filings UNION SELECT accession FROM ingestion_errors')}
        counts={t:db.execute('SELECT count(*) FROM '+t).fetchone()[0] for t in ('filings','proposals','vote_splits','ingestion_errors')}
    assert counts=={'filings':107,'proposals':619817,'vote_splits':660390,'ingestion_errors':3}
    pin=fsha(asset);assert asset.stat().st_size<=CAP_ASSET
    selected,deferred,total=select(by,state,gap_state,pin,attempted);assert selected and total<=CAP_BYTES
    groups=[];errors=[]
    with tarfile.open(asset,'r:') as tar:
        for cik,rs in selected:
            fs=[];error=None
            for r in sorted(rs,key=lambda r:r['accession']):
                a=r['accession'];s=state[a]
                assert (s['sha256'],s['source'],s['cik'],s['form'],s['filing_date'])==(r['source_raw_sha256'],r['source_url'],cik[4:],r['form'],r['filing_date'])
                try:
                    raw=read_original(tar,s);f=source_proof(raw,r,s);header=amendment_header(raw)
                    assert header['is_amendment'] in (None,'N') and header['amendment_no'] is None and header['amendment_type'] is None
                    fs.append(f|{'amendment_header':header})
                except (ValueError,AssertionError,TypeError,KeyError) as exc:
                    error={'accession':a,'raw_sha256':s['sha256'],'source_url':s['source'],'error_type':type(exc).__name__,'error':str(exc)[:1000]};break
            if error:
                errors.append({'cik':cik,'complete_roster':sorted(r['accession'] for r in rs),'source_error':error,'disposition':'unresolved_hold_no_review_admission'});continue
            dec=scope_decision(fs,protected);covers=[set(f['cover_series']) for f in fs]
            groups.append({'cik':cik,'filer_name':rs[0]['filer_name'],'calendar_roster_accessions':sorted(f['accession'] for f in fs),'exact_disjoint_cover_series':all(covers) and all(f['scope_error'] is None for f in fs) and sum(map(len,covers))==len(set().union(*covers)),'complete_known_cik_roster':True,'decision':dec,'filings':fs})
            print(cik,rs[0]['filer_name'],dec,flush=True)
    assert len(groups)+len(errors)==len(selected)
    result={'scope':'Bounded follow-up original source series review; review only, zero annual admission or source acquisition. Existing prior cohorts excluded.','latest_archive':proof,'main_archive_sha256':fsha(archive),'prior_review_sha256':PRIOR,'ledger_sequence_sha256':LEDGER,'gap_receipt_sha256':GAP,'baseline_sha256':BASE,'baseline_protected_counts':counts,'retained_assets':[{'sha256':pin,'bytes':asset.stat().st_size}],'raw_byte_budget':CAP_BYTES,'selected_raw_bytes':total,'complete_review_groups':len(groups),'complete_review_accessions':sum(len(g['filings']) for g in groups),'source_ballots':sum(f['ballots'] for g in groups for f in g['filings']),'source_raw_bytes':sum(f['source_raw_bytes'] for g in groups for f in g['filings']),'future_eligible_review_groups':sum(g['decision']['eligible_for_future_review'] for g in groups),'future_review_candidate_rows':sum(g['decision']['candidate_rows'] for g in groups),'admitted_annual_rows':0,'groups':groups,'unresolved_group_errors':errors,'budget_or_zero_ballot_deferred':deferred}
    if additional_review_sha:result['prior_followup_pins']=list(additional_review_sha)
    output.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='groups'},indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('archive','archive_receipt','prior_archive','prior_review','ledger','gap','baseline','asset','output'):p.add_argument('--'+n.replace('_','-'),required=True,type=pathlib.Path)
    p.add_argument('--additional-review',action='append',type=pathlib.Path,default=[])
    p.add_argument('--additional-review-sha',action='append',default=[])
    run(**vars(p.parse_args()))
