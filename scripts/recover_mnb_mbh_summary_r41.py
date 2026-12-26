#!/usr/bin/env python3
"""Exact previous failed MNB issuer-summary PDF recovery. No source lookalikes.

The previous parser assumed printed page numbers corresponded to physical
PDF page indices. Locate unique content boundaries across the pinned PDF
instead, then independently check every retained source tuple. No raw,
natural-person data, inferred position amendment, or canonical merge.
"""
from __future__ import annotations
import argparse, json, re, subprocess, tempfile, time, unicodedata
from pathlib import Path
import stage_mnb_mbh_lineage_r40 as prev
base=prev.base
KEY=prev.SUMMARY
PDF_SHA='97c9a190907c6805871b6c4e5a561b14523d09722b06419fb05137a4c6296a06'
PDF_BYTES=804767
PREVIOUS_METADATA_SHA='e6a729952bc75e278a87b342668ab31d69fd07f5ca3f4d5ded60a6246e4d009f'
ORIGINAL_PUB='2026-10-02'
OLD_ARTIFACT=17883306644
OLD_MONTHLY_ARTIFACT=17711092005
OLD_MONTHLY_PDF_SHA='80e95111f7d482e2178a910172a9858437411fbe7c64fe25b9fa9d25e8f39492'
DATE=r'2026\.\s*szeptember\s+30\s*[-‐‑–]\s*án\s*:'
DIRECT=r'Közvetlen\s+részvényesek\s+'+DATE
INDIRECT=r'Közvetett\s+befolyással\s+rendelkező\s+személyek\s+'+DATE
N=r'(?<!\d)(\d{1,3}(?:[ .]\d{3}){2}|\d{8})(?!\d)'
PCT=r'(\d{1,3},\d{2})'
TUPLE=N+r'\s+'+PCT+r'\s+'+PCT
NAME_PREFIX='MBH Bank Munkavállalói'

def norm(s):
    # Normalize rendering artifacts only, not any reported value.
    s=unicodedata.normalize('NFKC',s).replace('\u00ad','').replace('\u200b','')
    return ' '.join(s.split())

def parse_summary_text(s):
    flat=norm(s)
    direct_matches=list(re.finditer(DIRECT,flat))
    if len(direct_matches)!=1:
        raise ValueError('unique direct as-of heading missing')
    direct_head=direct_matches[0]
    before=flat[max(0,direct_head.start()-16000):direct_head.start()]
    # Issuer identity from the surrounding prospectus summary, not bond ISIN.
    if not re.search(r'MBH\s+Bank\s+Nyrt\s*\.',before):
        raise ValueError('issuer name anchor absent')
    if prev.LEI not in before:
        raise ValueError('issuer LEI anchor absent')
    if not re.search(r'A\s+Kibocsátó\s+főrészvényesei',before):
        raise ValueError('main shareholders section anchor absent')
    sub=flat[direct_head.end():]
    boundary=list(re.finditer(INDIRECT,sub))
    if len(boundary)!=1:
        raise ValueError('unique indirect as-of boundary absent')
    direct=sub[:boundary[0].start()].strip()
    ind=sub[boundary[0].end():]
    stop=re.search(r'A\s+Kibocsátó\s+tudomása\s+szerint',ind)
    if not stop:
        raise ValueError('indirect section terminator absent')
    ind=ind[:stop.start()]
    headers=['Részvényes neve','Törzsrészvény (db)','Tulajdoni arány','Szavazati jog']
    if not all(x in direct for x in headers):
        raise ValueError('direct column headings not established')
    # The six institutional names must occur in exact order once, followed
    # by the wrapped seventh employee scheme, with no unknown extra rows.
    labels=[*prev.NAMES[:-1],NAME_PREFIX]
    starts=[]
    for label in labels:
        matches=list(re.finditer(re.escape(label),direct))
        if len(matches)!=1:
            raise ValueError('direct holder occurrence absent or ambiguous')
        starts.append(matches[0])
    if [x.start() for x in starts]!=sorted(x.start() for x in starts):
        raise ValueError('direct holder source order mismatch')
    if len(re.findall(TUPLE,direct))!=7:
        raise ValueError('direct numeric tuple count mismatch')
    rows=[]
    for i,(heading,expected,name) in enumerate(zip(starts,prev.WITNESS,prev.NAMES)):
        segment=direct[heading.end():starts[i+1].start() if i<6 else len(direct)].strip()
        hits=list(re.finditer(TUPLE,segment))
        if len(hits)!=1:
            raise ValueError('direct row tuple absent/ambiguous')
        hit=hits[0]
        n,p,v=hit.groups()
        n=int(n.replace(' ','').replace('.',''))
        p=p.replace(',','.');v=v.replace(',','.')
        rest=norm(segment[:hit.start()]+' '+segment[hit.end():])
        if i<6 and rest:
            raise ValueError('unexpected content in direct institutional row')
        if i==6 and rest!='Résztulajdonosi Program Szervezet':
            raise ValueError('employee scheme continuation mismatch')
        if (n,p,v)!=expected:
            raise ValueError('independent direct source tuple mismatch')
        rows.append(dict(reported_holder_name=name,reported_shares=n,reported_ownership_pct=p,reported_voting_pct=v))
    relations=[]
    for actor,pct,holder in prev.RELATIONS:
        found=re.findall(re.escape(actor)+r'\s+'+PCT+r'\s*%\s+'+re.escape(holder),ind)
        if len(found)!=1 or found[0].replace(',','.')!=pct:
            raise ValueError('independent indirect entity link mismatch')
        relations.append(dict(reported_indirect_actor=actor,reported_indirect_influence_pct=pct,reported_direct_holder=holder,metric='reported_ownership_or_voting_influence_not_ultimate_parent_or_direct_shares',canonical_parent_id=None,nonadditive=True))
    return dict(reported_rows=rows,indirect_entity_relationships=relations,reported_issuer_lei=prev.LEI,reported_share_class='ordinary shares (törzsrészvény)',natural_person_rows_excluded=True,threshold_scope='issuer-disclosed direct and indirect >5% list, not complete register; printed 5.00% row retained')

def guard_pdf(raw):
    if not raw.startswith(b'%PDF-') or len(raw)!=PDF_BYTES or base.sha(raw)!=PDF_SHA:
        raise ValueError('previous failed raw PDF byte identity changed; no interpretation')
def extract(raw):
    guard_pdf(raw)
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)/'source.pdf';p.write_bytes(raw)
        outcomes=[];errors=[]
        for mode in ('-layout','-raw'):
            try:
                s=subprocess.run(['pdftotext',mode,str(p),'-'],capture_output=True,check=True,timeout=30).stdout.decode('utf-8','strict')
                outcomes.append((mode,parse_summary_text(s)))
            except (ValueError,subprocess.SubprocessError,UnicodeError) as e:
                # Do not persist raw contents, including natural persons.
                errors.append({'mode':mode,'error':type(e).__name__+': '+str(e)[:85] if isinstance(e,ValueError) else type(e).__name__})
        if not outcomes: raise ValueError('both content anchors rejected: '+json.dumps(errors,separators=(',',':')))
        if any(x[1]!=outcomes[0][1] for x in outcomes):
            raise ValueError('PDF extraction mode interpretation conflict')
        return outcomes[0][1], [x[0] for x in outcomes], errors

def facts(raw,metadata,at):
    local,pub,origin,_=prev.meta(KEY,metadata)
    if local!='2026.10.30. 14:30:42':
        raise ValueError('publication display differs from independent portal witness')
    result,modes,errors=extract(raw)
    return dict(**result,record_id=KEY,attachment_id='944231',source_url=base.urls(KEY)[0],attachment_url=base.urls(KEY)[1],issuer_registry_id=base.REG,reported_issuer_name=base.ISSUER,attachment_language='hu-HU',portfolio_as_of_date=prev.ASOF,publication_display_local=local,source_document_publication_date=pub,publication_display_timezone=None,document_origin=origin,raw_metadata_sha256=base.sha(metadata),raw_metadata_bytes=len(metadata),raw_pdf_sha256=base.sha(raw),raw_pdf_bytes=len(raw),retrieved_at=at,source_vintage_available_from=at,source_payload_kind='transformed_redacted_factual_extract',bond_instrument_not_assigned_to_equity_positions=True,original_public_filing_date=None,latest_position_specific_amendment_date=None,trade_date=None,
     recovery_of_failed_artifact_id=OLD_ARTIFACT,previous_failed_raw_pdf_sha256=PDF_SHA,previous_failed_metadata_sha256=PREVIOUS_METADATA_SHA,raw_pdf_identity_recovered=True,metadata_bytes_identical_to_previous=(base.sha(metadata)==PREVIOUS_METADATA_SHA),content_anchor_modes=modes,other_content_anchor_mode_diagnostics=errors,prior_same_asof_monthly_record='K490542/2026',prior_same_asof_monthly_artifact_id=OLD_MONTHLY_ARTIFACT,prior_monthly_raw_pdf_sha256=OLD_MONTHLY_PDF_SHA,prior_monthly_publication_date=ORIGINAL_PUB,possible_same_holder_asof_overlap_count=7,incremental_distinct_holder_asof_groups=0,overlap_scope='same disclosed names and ownership/vote percentages as monthly, separate quantity disclosure, not economic additivity',report_date_is_not_trade_date=True)

def replay(root,receipt):
    return prev.replay(root,receipt)

def batch(root):
    root.mkdir(parents=True,exist_ok=True);rp=root/'receipt.json'
    if rp.exists():return replay(root,json.loads(rp.read_text()))
    # Never re-request a successfully staged monthly package or other notice.
    base.SAMPLES={KEY:prev.SAMPLES[KEY]}
    r=dict(selected_documents=1,previous_failure_artifact_id=OLD_ARTIFACT,source_requests=0,maximum_network_attempts=4,canonical_eligible=0,canonical_merge_performed=False,market_denominator=None,raw_payload_redistributed=False,staged=[],failed=[])
    start=time.monotonic();hashes={}
    try:
        u,v=base.urls(KEY)
        r['source_requests']+=1;mt,_=base.get(u)
        hashes.update(raw_metadata_sha256=base.sha(mt),raw_metadata_bytes=len(mt))
        prev.meta(KEY,mt);time.sleep(1)
        r['source_requests']+=1;raw,at=base.get(v)
        hashes.update(raw_pdf_sha256=base.sha(raw),raw_pdf_bytes=len(raw));guard_pdf(raw)
        f=facts(raw,mt,at);assert facts(raw,mt,at)==f
        r['staged'].append(prev.stage_summary(f,root/'staged'))
    except Exception as e:
        r['failed'].append(dict(record_id=KEY,error=type(e).__name__+': '+str(e)[:350],**hashes))
    r['elapsed_seconds']=round(time.monotonic()-start,3);rp.write_bytes(base.enc(r))
    return replay(root,r)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args()
    r=batch(a.output);print(json.dumps(r));raise SystemExit(0 if not r['failed'] else 2)
