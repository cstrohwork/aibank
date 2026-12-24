#!/usr/bin/env python3
"""Exact, bounded MNB MBH report lineage (June 2026) and one disjoint monthly snapshot.
Source-reported shareholders only, no share-class, parent, beneficial or trade inference.
Factual transformed payloads only; never distribute the original PDFs or portal HTML.
"""
from __future__ import annotations
import argparse, json, re, subprocess, tempfile, time
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch
import stage_mnb_mbh_monthly as monthly
from international_ownership_stage import finalized_bundle, stable_id, VisibleTextParser

SOURCE='mnb_mbh_quarterly_reported_shareholders'
ROOT=monthly.ROOT
HOME=monthly.HOME
REG=monthly.REG
ASOF='2026-06-30'
REPORTS={
 'K431438/2026':('934547','2026-08-27','Eredeti','K476067/2026'),
 'K476067/2026':('939428','2026-09-23','Módosított','K431438/2026'),
}
AUGUST={'K444618/2026':('936855','2026-08-31','2026-09-03','IR-2026-142')}
PRIOR_MONTHS={'K16194/2026','K490542/2026','K549980/2026','K598012/2026'}
EXPECTED_NAMES=(
 'Zenith Asset Management Zrt.', 'Corvinus BHG Vagyonkezelő Zrt.',
 'CEE Horizon Capital Zrt.', 'CEE Paramount Equity Zrt.',
 'Hungary Apex Investments Zrt.', 'Pinnacle Asset Group Zrt.',
 'MBH BANK MUNKAVÁLLALÓI RÉSZTULAJDONOSI PROGRAM SZERVEZET',
)
HEADING='Az 5%-nál nagyobb tulajdonosok felsorolása, bemutatása (2026.06.30.)'
NUM=r'(\d{1,3}(?:\s+\d{3})+)\s+(\d{1,3}[,.]\d{2})\s*%\s+(\d{1,3}[,.]\d{2})\s*%'
enc,sha=monthly.enc,monthly.sha

def urls(key):
    attachment=REPORTS[key][0] if key in REPORTS else AUGUST[key][0]
    return ROOT+'/kozzetetelek?viewid='+key,ROOT+'/downloadkozzetetel?did='+key+'&id='+attachment

def get(url):
    if url not in {u for k in (*REPORTS,*AUGUST) for u in urls(k)}:
        raise ValueError('unapproved URL')
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)/'raw'
        proc=subprocess.run(['curl','--silent','--show-error','--max-time','30','--max-filesize',str(8*1024*1024),'--retry','1','--retry-max-time','45','--retry-delay','2','--write-out','%{http_code}','--output',str(p),url],capture_output=True,text=True,timeout=80)
        if proc.returncode or proc.stdout.strip()!='200':
            raise ValueError('source HTTP failure: '+proc.stdout.strip())
        b=p.read_bytes()
        if not 0<len(b)<=8*1024*1024:raise ValueError('source size limit')
        return b,datetime.now(timezone.utc).isoformat()

def metadata(key,raw):
    attachment,pub,origin,related=REPORTS[key]
    s=raw.decode('utf-8','strict');p=VisibleTextParser();p.feed(s);flat=' '.join(p.values)
    if not all(v in flat for v in (key,'MBH Bank',REG,'hu-HU','első félévi eredményről',related)) or attachment not in s:
        raise ValueError('portal source identity/linked report mismatch')
    displays=re.findall(r'Publikálás dátuma\s*:\s*(\d{4}\.\d{2}\.\d{2}\.\s+\d{1,2}:\d{2}:\d{2})',flat)
    origins=re.findall(r'Dokumentum eredete\s*:\s*(Eredeti|Módosított)',flat)
    if len(displays)!=1 or origins!=[origin] or datetime.strptime(displays[0],'%Y.%m.%d. %H:%M:%S').date().isoformat()!=pub:
        raise ValueError('portal publication/origin mismatch')
    return displays[0]

def parse_table(txt):
    flat=' '.join(txt.split())
    if flat.count(HEADING)!=1:raise ValueError('June report table date/scope absent or ambiguous')
    table=flat.split(HEADING,1)[1].split('Társaság neve:',1)[0].split('Teljes munkaidőben',1)[0]
    if not all(x in table for x in ('Név','Részvény','darabszám','Tulajdoni','Szavazati')):
        raise ValueError('quantity/voting/ownership headers missing')
    # Two-line source header (layout extraction) and wrapped employee organisation:
    # locate each unique exact source legal name and three reported numerical cells.
    table=re.sub(r'MBH BANK MUNKAVÁLLALÓI\s+'+NUM+r'\s+RÉSZTULAJDONOSI PROGRAM SZERVEZET',
      r'MBH BANK MUNKAVÁLLALÓI RÉSZTULAJDONOSI PROGRAM SZERVEZET \1 \2% \3%',table)
    rows=[]
    for name in EXPECTED_NAMES:
        values=re.findall(re.escape(name)+r'\s+'+NUM,table,re.I)
        if len(values)!=1:raise ValueError('missing/ambiguous expected source legal holder row')
        count,own,vote=values[0]
        count=int(''.join(count.split()));own=own.replace(',','.');vote=vote.replace(',','.')
        if count<=0 or not (0<Decimal(own)<=100 and 0<Decimal(vote)<=100):raise ValueError('invalid source observation')
        # Preserve literal source holder names. Source names are expected case-insensitively only for wrapped uppercase labels.
        label=re.search(re.escape(name),table,re.I).group(0)
        rows.append({'reported_holder_name':label,'reported_shares':count,'reported_ownership_pct':own,'reported_voting_pct':vote})
    if len(re.findall(NUM,table))!=len(rows):raise ValueError('additional or malformed numeric rows')
    for k in ('reported_ownership_pct','reported_voting_pct'):
        if sum(Decimal(r[k]) for r in rows)>100:raise ValueError('named source percentages exceed total')
    return rows

def pdf_page(raw):
    if not raw.startswith(b'%PDF-'):raise ValueError('not PDF')
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)/'source.pdf';p.write_bytes(raw)
        # PDF page 46, printed page 45, identified on both exact official reports.
        out=subprocess.run(['pdftotext','-f','46','-l','46','-layout',str(p),'-'],capture_output=True,check=True,timeout=30).stdout.decode('utf-8')
    return out

def report(key,meta,raw,at):
    display=metadata(key,meta); rows=parse_table(pdf_page(raw));attachment,pub,origin,related=REPORTS[key]
    return dict(record_id=key,attachment_id=attachment,source_url=urls(key)[0],attachment_url=urls(key)[1],
       source_document_publication_date=pub,publication_display_local=display,publication_display_timezone=None,
       original_report_publication_date=REPORTS['K431438/2026'][1],origin=origin,related_document_id=related,
       portfolio_as_of_date=ASOF,reported_issuer_name=monthly.ISSUER,issuer_registry_id=REG,reported_rows=rows,
       reported_section='greater-than-5-percent named shareholder table (includes printed 5.00% row)',
       physical_pdf_page=46,printed_page=45,raw_metadata_bytes=len(meta),raw_metadata_sha256=sha(meta),
       raw_pdf_sha256=sha(raw),raw_pdf_bytes=len(raw),retrieved_at=at,source_vintage_available_from=at,
       source_payload_kind='transformed_redacted_factual_extract',original_public_filing_date=None,
       latest_position_specific_amendment_date=None,trade_date=None)

def stage(f,root):
    payload=enc(f);sid=stable_id('source',SOURCE,f['record_id'],f['raw_pdf_sha256'],f['raw_metadata_sha256'])
    doc=dict(source_document_id=sid,source=SOURCE,jurisdiction='HU',source_url=f['source_url'],
       source_record_id=f['record_id'],raw_source_sha256=f['raw_pdf_sha256'],raw_source_bytes=f['raw_pdf_bytes'],
       source_sha256=sha(payload),raw_metadata_sha256=f['raw_metadata_sha256'],raw_metadata_bytes=f['raw_metadata_bytes'],
       source_payload_kind=f['source_payload_kind'],source_cell_verification=f.get('source_cell_verification','exact_raw_pdf_layout'),attribution='MBH Bank issuer-reported quarterly shareholder table via Magyar Nemzeti Bank OAM; transformed facts',
       license_url=HOME,license_status='conditional factual extraction, attribution, accuracy, transformation disclosed, no framing; no raw report distribution',
       source_frequency='quarterly_financial_report',frequency='quarterly_financial_report',
       coverage_type='issuer_reported_named_large_shareholders_not_registrar_beneficial_or_full_census',
       source_row_denominator=7,source_named_rows=7,portfolio_as_of_date=f['portfolio_as_of_date'],
       source_document_publication_date=f['source_document_publication_date'],source_document_publication_display=f['publication_display_local'],
       source_document_publication_display_timezone=None,source_document_origin=f['origin'],
       original_report_publication_date=f['original_report_publication_date'],related_document_id=f['related_document_id'],
       original_public_filing_date=None,latest_position_specific_amendment_date=None,
       retrieved_at=f['retrieved_at'],source_vintage_available_from=f['source_vintage_available_from'])
    secid=stable_id('reported-issuer-equity-unresolved',monthly.SOURCE,REG)
    secs=[dict(security_id=secid,reported_issuer_name=monthly.ISSUER,reported_issuer_registry_id=REG,reported_isin=None,
       reported_share_class=None,canonical_security_id=None,source_document_id=sid,resolution_status='class_not_in_selected_source_table')]
    pos=[];ents=[];qs=[]
    for ordinal,r in enumerate(f['reported_rows'],1):
        eid=stable_id('source-reported-holder',sid,r['reported_holder_name']);pid=stable_id('position-observation',sid,eid,secid)
        ents.append(dict(entity_id=eid,reported_name=r['reported_holder_name'],source_document_id=sid,
            entity_type='issuer_reported_shareholder_legal_name_not_beneficial_owner',canonical_entity_id=None,ultimate_parent_id=None))
        pos.append(dict(position_id=pid,source_document_id=sid,source_record_id=f['record_id']+':'+str(ordinal),source=SOURCE,
            holder_observation_id=eid,reported_holder_name=r['reported_holder_name'],security_id=secid,reported_issuer_name=monthly.ISSUER,
            reported_isin=None,reported_share_class=None,ultimate_parent_id=None,parent_rollup_status='not_verified',
            ownership_percentage=r['reported_ownership_pct'],reported_voting_pct=r['reported_voting_pct'],ownership_denominator_shares=None,
            portfolio_as_of_date=f['portfolio_as_of_date'],source_document_publication_date=f['source_document_publication_date'],
            original_report_publication_date=f['original_report_publication_date'],original_public_filing_date=None,
            latest_position_specific_amendment_date=None,trade_date=None,source_vintage_available_from=f['source_vintage_available_from'],
            source_cell_verification=f.get('source_cell_verification','exact_raw_pdf_layout'),shares=r['reported_shares'],market_value=None,native_currency=None,frequency=doc['frequency'],coverage_type=doc['coverage_type'],
            aggregation_eligibility='withheld_issuer_reported_shares_identity_class_and_lineage_pending'))
        qs.append(dict(source_document_id=sid,position_id=pid,reason='reported_named_shareholder_not_beneficial_no_security_class_or_parent'))
    b=finalized_bundle(root,SOURCE,payload,'.json',doc,pos,ents,secs,qs,f['retrieved_at'])
    m=json.loads((b/'manifest.json').read_text())
    for n,r in {'source.json':payload,'source_documents.jsonl':enc(doc),'positions.jsonl':b''.join(enc(x) for x in pos),
        'entities.jsonl':b''.join(enc(x) for x in ents),'securities.jsonl':b''.join(enc(x) for x in secs),'quarantine.jsonl':b''.join(enc(x) for x in qs)}.items():
        if (b/n).read_bytes()!=r or m['files'][n]['sha256']!=sha(r):raise ValueError('immutable stage mismatch')
    return dict(record_id=f['record_id'],attachment_id=f['attachment_id'],source_url=f['source_url'],attachment_url=f['attachment_url'],
        bundle=str(b.relative_to(root)),manifest_sha256=sha((b/'manifest.json').read_bytes()),counts=m['counts'],
        portfolio_as_of_date=f['portfolio_as_of_date'],source_document_publication_date=f['source_document_publication_date'],
        origin=f['origin'],related_document_id=f['related_document_id'],raw_pdf_sha256=f['raw_pdf_sha256'],raw_pdf_bytes=f['raw_pdf_bytes'],
        raw_metadata_sha256=f['raw_metadata_sha256'],raw_metadata_bytes=f['raw_metadata_bytes'],retrieved_at=f['retrieved_at'])

def stage_replay(f,root):
    if f['record_id'] in AUGUST:
        return monthly.stage(f,root)
    if f['record_id'] not in REPORTS:raise ValueError('unknown source key')
    return stage(f,root)

def replay(root,r):
    with tempfile.TemporaryDirectory() as td:
        t=Path(td)
        for item in r['staged']:
            b=root/'staged'/item['bundle'];f=json.loads((b/'source.json').read_text());m=json.loads((b/'manifest.json').read_text())
            assert sha((b/'manifest.json').read_bytes())==item['manifest_sha256']
            assert stage_replay(f,t)==item
            for name,entry in m['files'].items():
                raw=(b/name).read_bytes();assert sha(raw)==entry['sha256'] and len(raw)==entry['bytes']
                if entry['rows'] is not None:assert len(raw.splitlines())==entry['rows']
            assert all(x.read_bytes()==(t/item['bundle']/x.name).read_bytes() for x in b.iterdir())
    return r

def batch(root):
    root.mkdir(parents=True,exist_ok=True);receipt=root/'receipt.json'
    if receipt.exists():return replay(root,json.loads(receipt.read_text()))
    assert not PRIOR_MONTHS.intersection(AUGUST)
    r=dict(source=SOURCE,selected_documents=3,source_requests=0,maximum_network_attempts=12,canonical_eligible=0,
       canonical_merge_performed=False,raw_payload_redistributed=False,market_denominator=None,staged=[],failed=[])
    start=time.monotonic()
    for key in (*REPORTS,*AUGUST):
        hashes={}
        try:
            a,b=urls(key);r['source_requests']+=1;meta,_=get(a);hashes.update(raw_metadata_sha256=sha(meta),raw_metadata_bytes=len(meta))
            if key in REPORTS:metadata(key,meta)
            else:
                with patch.object(monthly,'SAMPLES',AUGUST):monthly.metadata(key,meta)
            time.sleep(1)
            r['source_requests']+=1;raw,at=get(b);hashes.update(raw_pdf_sha256=sha(raw),raw_pdf_bytes=len(raw))
            if key in REPORTS:
                page=pdf_page(raw)
                # When grammar fails, retain only bounded exact factual lines from the selected named-holder table, never raw PDF or other page data.
                flat=' '.join(page.split())
                if HEADING in flat:
                    table=flat.split(HEADING,1)[1].split('Társaság neve:',1)[0].split('Teljes munkaidőben',1)[0]
                    if len(table)<=3000 and '@' not in table and 'http' not in table:
                        diagnostic=dict(record_id=key,source_pdf_sha256=sha(raw),source_pdf_bytes=len(raw),
                            source_metadata_sha256=sha(meta),source_metadata_bytes=len(meta),publication_display=metadata(key,meta),
                            retrieved_at=at,heading=HEADING,selected_table_factual_layout=table)
                        (root/(key.replace('/','_')+'_table_diagnostic.json')).write_bytes(enc(diagnostic))
                f=report(key,meta,raw,at);assert report(key,meta,raw,at)==f
            else:
                with patch.object(monthly,'SAMPLES',AUGUST):
                    f=monthly.parsed(key,meta,raw,at);assert monthly.parsed(key,meta,raw,at)==f
            r['staged'].append(stage_replay(f,root/'staged'))
        except Exception as e:
            r['failed'].append(dict(record_id=key,error=type(e).__name__+': '+str(e)[:100],**hashes))
        r['elapsed_seconds']=round(time.monotonic()-start,3)
        receipt.write_bytes(enc(r));time.sleep(1)
    by={v['record_id']:json.loads((root/'staged'/v['bundle']/'source.json').read_text()) for v in r['staged']}
    if set(REPORTS).issubset(by):
        x,y=[by[k]['reported_rows'] for k in REPORTS]
        r['document_lineage_review']={'original_record_id':'K431438/2026','modified_record_id':'K476067/2026',
           'same_reported_position_rows':x==y,'position_specific_amendment_date':None,
           'distinct_source_vintages':2,'same_position_observation_overlap_groups':7 if x==y else None,
           'not_additive':True}
    receipt.write_bytes(enc(r));replay(root,r);return r

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args()
    r=batch(a.output);print(json.dumps(r,indent=2));raise SystemExit(0 if len(r['staged'])==3 else 2)
