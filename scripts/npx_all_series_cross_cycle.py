#!/usr/bin/env python3
"""Explicit all-series cover source mode for *single-original cross-cycle review*.
Never used to prove disjoint same-cycle originals, class allocation, current
holdings, voting eligibility, or automatic amendment admission.
"""
import argparse,collections,gzip,hashlib,json,pathlib,re,tarfile,xml.etree.ElementTree as ET
from npx_cross_cycle_review import read_original,decision,MAX_TAR,MAX_ASSETS
from npx_series_scope_review import tag,kids,one_child,text1,optional,SERIES,fs,canon

def all_series_scope(cover):
    h=one_child(one_child(one_child(cover,'headerData'),'seriesClass'),'reportSeriesClass')
    # Entire CIK scope asserted, NOT an explicit header list of series/classes.
    if optional(h,'rptIncludeAllSeriesFlag') not in ('true','1') or any(tag(c)!='rptIncludeAllSeriesFlag' for c in h):raise ValueError('not unambiguous all-series header')
    s=one_child(one_child(cover,'formData'),'seriesPage')
    ids={}
    for e in kids(one_child(s,'seriesDetails'),'seriesReports'):
        sid=text1(e,'idOfSeries')
        if not SERIES.fullmatch(sid) or sid in ids:raise ValueError('invalid/duplicate summary series')
        ids[sid]={'series_name':text1(e,'nameOfSeries'),'series_lei':optional(e,'leiOfSeries'),'class_ids':None,'class_allocation':'not_enumerated_by_source'}
    if not ids or int(text1(s,'seriesCount'))!=len(ids):raise ValueError('invalid summary count')
    return ids

def review_one(raw,prior):
    docs=re.findall(rb'<XML>\s*(.*?)\s*</XML>',raw,re.S|re.I);assert docs and len(docs)==len(re.findall(rb'<XML>',raw,re.I)) and not any(re.search(rb'<!DOCTYPE|<!ENTITY',d,re.I) for d in docs)
    roots=[ET.fromstring(d) for d in docs];c,=[x for x in roots if tag(x)=='edgarSubmission']
    s=all_series_scope(c);pts=[y for x in roots if tag(x)=='proxyVoteTable' for y in x if tag(y)=='proxyTable'];assert len(pts)==prior['ballots']
    counts=collections.Counter();missing=unknown=0;seq=hashlib.sha256()
    for n,p in enumerate(pts,1):
        ids=sorted({x.text.strip() for x in p.iter() if tag(x)=='voteSeries' and x.text and x.text.strip()})
        counts.update(ids);missing+=not ids;unknown+=bool(set(ids)-set(s));seq.update((canon([n,ids])+'\n').encode())
    # Independent XML ordinal reconstruction must equal original-source receipt.
    assert dict(sorted(counts.items()))==prior['source_vote_series'] and seq.hexdigest()==prior['source_series_ordinal_sha256']
    return dict(prior,scope_error=None,cover_series=s,missing_row_series=missing,unknown_row_series=unknown,review_scope_mode='all_series_header_plus_explicit_summary_and_ballot_series',original_explicit_list_scope_error=prior['scope_error'])

def run(archive,prior,assets,output):
    if not __debug__:raise RuntimeError('assertions required')
    if output.exists():raise FileExistsError(output)
    r=json.loads(prior.read_bytes());assert fs(archive)==r['archive_sha256'];state=json.loads(gzip.decompress(archive.read_bytes()));pins={fs(p):p for p in assets};assert set(pins)=={x['sha256'] for x in r['archive_assets']} and sum(p.stat().st_size for p in pins.values())<=MAX_ASSETS and max(p.stat().st_size for p in pins.values())<=MAX_TAR
    proofs={}
    for h,p in pins.items():
        with tarfile.open(p,'r:') as t:
            for g in r['groups']:
                for f in g['filings']:
                    if f['source_asset_sha256']!=h:continue
                    a=f['accession'];src=state[a];assert src['sha256']==f['source_raw_sha256'] and src['release_asset_sha256']==h
                    raw=read_original(t,src)
                    proof=review_one(raw,f);proofs[a]=proof
    out=[]
    for g in r['groups']:
        f=[proofs[x['accession']] for x in g['filings']]
        # Previous review recorded baseline roster checks; keep any protected
        # baseline denial, and recompute a narrower cross-cycle-only decision.
        protected={x['accession'] for x in f} if 'protected_baseline_accession' in g['decision']['reasons'] else set()
        d=decision(f,protected);out.append(dict(cik=g['cik'],name=g['name'],prior_reasons=g['decision']['reasons'],decision=d,filings=f))
    result={'scope':'All-series source flag alternate cover mode, only for single-current-original earlier-year restatement review; no class allocations or disjoint proof, no annual admissions.','source_receipt_sha256':fs(prior),'archive_sha256':fs(archive),'source_filings':len(proofs),'source_ballots':sum(x['ballots'] for x in proofs.values()),'current_original_rows':sum(g['decision']['current_source_rows'] for g in out),'historical_rows_held':sum(g['decision']['historical_source_rows'] for g in out),'future_review_groups':sum(g['decision']['future_review_eligible'] for g in out),'future_review_rows':sum(g['decision']['candidate_rows'] for g in out),'annual_rows_added':0,'groups':out}
    output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='groups'},indent=2))
    for g in out:print(g['cik'],g['decision'])
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('archive','prior','output'):p.add_argument('--'+n,type=pathlib.Path,required=True)
    p.add_argument('--asset',dest='assets',action='append',type=pathlib.Path,required=True);run(**vars(p.parse_args()))
