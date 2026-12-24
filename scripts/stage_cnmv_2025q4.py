#!/usr/bin/env python3
"""One bounded, authorized adjacent CNMV archive; source-only, checkpoint immutable.
No contact/login/retry of a successful fetch. Monthly metadata is not a position archive.
"""
from __future__ import annotations
import argparse, datetime, hashlib, json, pathlib, zipfile, collections, subprocess, time, random
from decimal import Decimal
from xml.etree import ElementTree as ET
import fetch_cnmv_vintage as f
import stage_cnmv_cis as s

MONTH='202512'
ASOF='2025-12-31'
INDEX='https://www.cnmv.es/portal/publicaciones/descarga-informacion-individual?ejercicio=2025'
PRIOR_FAILURE=dict(workflow_run_id=51560243514,job_id=159353395772,artifact_id=17758100928,artifact_sha256='89a8a300d7a248057a4d00d803cbc676cf922c8d1654672b295175d70ab6ca85',attempted_url='https://www.cnmv.es/portal/publicaciones/descarga-informacion-individual?ejercicio=2025&lang=en',curl_exit=28,successful_source_bytes=0,attempts=1)

def bounded_fetch(url,p,limit):
    assert not p.exists()
    res=subprocess.run(['curl','--fail','--silent','--show-error','--connect-timeout','20','--max-time','55','--max-filesize',str(limit),'--output',str(p),'--write-out','%{http_code}',url],capture_output=True,text=True)
    if res.returncode!=0:raise s.StageError('curl exit '+str(res.returncode)+' HTTP '+res.stdout[-3:]+' '+res.stderr[-200:])
    assert res.stdout=='200' and 0<p.stat().st_size<=limit
LEGAL=f.LEGAL
FULL={p+n+'_'+MONTH+'.xml' for p in ('FOND','SOC') for n in ('REGISTRO','CART','DERI','PATRIMDISVAR')}

def writej(p,obj):p.write_text(json.dumps(obj,ensure_ascii=False,sort_keys=True,indent=2)+'\n',encoding='utf-8')
def readj(p):return json.loads(p.read_text())
def inspect(path):
    with zipfile.ZipFile(path) as z:
        infos=z.infolist()
        if not 0<len(infos)<=40 or sum(x.file_size for x in infos)>150*1024*1024 or len({x.filename for x in infos})!=len(infos):
            raise s.StageError('archive budget or duplicate member')
        if any('/' in x.filename or '\\' in x.filename or '..' in x.filename or x.flag_bits&1 for x in infos) or z.testzip() is not None:
            raise s.StageError('unsafe archive or CRC failure')
        names={x.filename for x in infos}
        members=[dict(name=x.filename,bytes=x.file_size,compressed_bytes=x.compress_size,sha256=f.sha(z.read(x))) for x in infos]
        if FULL<=names:
            counts=f.census(path,MONTH)
            if sum(v['cash_rows']+v['derivative_commitment_rows'] for v in counts.values())>s.MAX_ROWS:raise s.StageError('row budget')
            return dict(grain='quarterly_cash_and_derivative_positions',members=members,expected_source_counts=counts)
        monthly={'FONDREGISTRO_'+MONTH+'.xml','FONDMENS_'+MONTH+'.xml'}
        xmls={n for n in names if n.lower().endswith('.xml')}
        if xmls==monthly:
            mr={}
            for n in sorted(xmls):
                b=z.read(n)
                if b'<!DOCTYPE' in b.upper() or b'<!ENTITY' in b.upper():raise s.StageError('unsafe XML')
                tree=ET.fromstring(b)
                if tree.findtext('FechaDatos')!=MONTH:raise s.StageError('wrong monthly metadata date')
                e=tree.findall('Entidad');k=[(v.findtext('Tipo'),v.findtext('NumeroRegistro'),c.findtext('NumeroCompartimento')) for v in e for c in v.findall('Compartimento')]
                if len(k)!=len(set(k)):raise s.StageError('ambiguous metadata portfolio keys')
                mr[n]=dict(source_entity_count=len(e),source_compartment_keys=len(k))
            return dict(grain='monthly_registry_nav_metadata_not_positions',members=members,metadata_counts=mr,source_position_denominator=None)
        raise s.StageError('unrecognized archive grain; inspect exact member inventory without inferring holdings')

def acquire(root):
    root.mkdir(parents=True,exist_ok=True); index=root/'index.html';legal=root/'license.html';source=root/'source.zip'; ledger=root/'requests.json'; desc=root/'descriptor.json'
    if desc.exists():
        d=readj(desc); log=readj(ledger)
        assert len(log)==3 and all(x['status']==200 for x in log)
        for p,ent,url in zip((index,legal,source),log,(INDEX,LEGAL,d['source_url'])):
            assert ent['url']==url and ent['bytes']==p.stat().st_size and ent['sha256']==f.sha(p.read_bytes())
        f.legal_gate(legal.read_bytes());assert f.index_urls(index.read_bytes(),'2025')['December']==d['source_url']
        assert d['report_month']==MONTH and d['portfolio_as_of_date']==ASOF and d['source_sha256']==f.sha(source.read_bytes()) and d['source_bytes']==source.stat().st_size
        assert inspect(source)==d['archive_inspection']
        return d
    if ledger.exists() or any(p.exists() for p in (index,legal,source)):raise s.StageError('partial checkpoint retained; no repeat GET')
    log=[]
    def get(url,p,limit):
        if len(log)>=3:raise s.StageError('request budget')
        ent=dict(url=url,status='attempted',cap_bytes=limit);log.append(ent);writej(ledger,log)
        bounded_fetch(url,p,limit)
        ent.update(status=200,bytes=p.stat().st_size,sha256=f.sha(p.read_bytes()));writej(ledger,log)
    time.sleep(2+random.random())
    get(INDEX,index,f.META_BUDGET)
    links=f.index_urls(index.read_bytes(),'2025')
    assert set(links)=={'January','February','March','April','May','June','July','August','September','October','November','December'}
    get(LEGAL,legal,f.META_BUDGET);f.legal_gate(legal.read_bytes())
    url=links['December'];get(url,source,f.ZIP_BUDGET)
    observed=datetime.datetime.now(datetime.timezone.utc)
    when=(observed.replace(microsecond=0)+datetime.timedelta(seconds=bool(observed.microsecond))).isoformat()
    # Persist exact source and metadata even if grain/census inspection fails.
    d=dict(report_month=MONTH,portfolio_as_of_date=ASOF,retrieved_at=when,source_vintage_available_from=when,captured_at_exact=observed.isoformat(),
           source_url=url,source_index_url=INDEX,source_index_sha256=log[0]['sha256'],license_sha256=log[1]['sha256'],
           source_sha256=log[2]['sha256'],source_bytes=log[2]['bytes'],catalogue_month_labels=list(links),
           catalogue_quarter_end_labels=[m for m in f.MONTHS.values() if m in links],source_requests=3,maximum_source_requests=3,prior_failed_attempt=PRIOR_FAILURE,cumulative_transport_attempt_budget=4)
    writej(root/'raw-checkpoint.json',d)
    d['archive_inspection']=inspect(source)
    if d['archive_inspection']['grain']=='quarterly_cash_and_derivative_positions':d['expected_source_counts']=d['archive_inspection']['expected_source_counts']
    writej(desc,d);return d

def independent_check(path,d,bundle):
    """Match each original XML instrument row to staged source key and factual fields."""
    nulls=('shares','trade_date','original_public_filing_date','latest_position_specific_amendment_date','ultimate_parent_id','ownership_denominator_shares')
    checks=collections.Counter(); expected={}
    with zipfile.ZipFile(path) as z:
        for prefix in ('FOND','SOC'):
            for suffix,tag in [('CART','InversionesFinancieras'),('DERI','OperativaDerivados')]:
                n=prefix+suffix+'_'+MONTH+'.xml'; raw=z.read(n);digest=f.sha(raw);rt=ET.fromstring(raw)
                for ent in rt.findall('Entidad'):
                    for c in ent.findall('Compartimento'):
                        k=(ent.findtext('Tipo'),ent.findtext('NumeroRegistro'),c.findtext('NumeroCompartimento'))
                        for i,v in enumerate(c.findall(tag),1):
                            if suffix=='CART':
                                val=(v.findtext('DescripcionValor'),(v.findtext('CodigoISIN') or '').strip() or None,v.findtext('DescripcionIF').strip(),v.findtext('ClaseIF').strip(),v.findtext('Divisa').strip(),Decimal(v.findtext('ValorMercado')),None)
                            else:val=(v.findtext('Instrumento'),None,v.findtext('Descripcion').strip(),None,None,None,Decimal(v.findtext('Importe')),v.findtext('Subyacente'),v.findtext('Objetivo'))
                            key=(n,k,i)
                            assert key not in expected
                            expected[key]=(digest,val)
    seen=set();ids=set()
    with (bundle/'positions.jsonl').open() as a:
        for line in a:
            p=json.loads(line);key=(p['source_member'],tuple(p['source_portfolio_key']),p['source_row'])
            assert key in expected and key not in seen and p['position_id'] not in ids
            digest,v=expected.pop(key);seen.add(key);ids.add(p['position_id'])
            assert p['source_member_sha256']==digest and p['portfolio_as_of_date']==ASOF and p['public_observed_at']==d['retrieved_at']
            assert all(p.get(k) is None for k in nulls)
            if key[0].startswith(('FONDCART','SOCCART')):
                actual=(p['reported_instrument_name'],p['reported_isin'],p['reported_asset_category'],p['reported_investment_class'],p['native_currency'],Decimal(p['market_value']),p['reported_nominal_amount'])
                assert actual==v and p['market_value_currency']=='EUR'
                checks['cash_rows_matched']+=1
            else:
                actual=(p['reported_instrument_name'],p['reported_isin'],p['reported_asset_category'],p.get('reported_investment_class'),p['native_currency'],p['market_value'],Decimal(p['reported_nominal_amount']),p['reported_underlying_description'],p['reported_derivative_purpose'])
                assert actual==v and p['reported_nominal_currency']=='EUR' and p['market_value_currency'] is None
                checks['derivative_rows_matched']+=1
    assert not expected
    return dict(checks,distinct_source_keys=len(seen),differences=0)

def run(root):
    cap=root/'capture';d=acquire(cap); path=cap/'source.zip'
    r=dict(source=s.SOURCE,source_capture=d,canonical_merge_performed=False,canonical_release_verified=False,source_requests=3,offline_replay_source_requests=0)
    if d['archive_inspection']['grain']!='quarterly_cash_and_derivative_positions':
        r.update(source_position_observations=0,position_denominator=None,source_grain_exclusion='monthly_registry_nav_metadata_not_positions',canonical_eligible_rows=0)
    else:
        out=root/'staged'; first=s.run(path,d,out)
        b=out/s.SOURCE/d['source_sha256']
        r.update(verified_receipt=first,independent_raw_reconciliation=independent_check(path,d,b),source_position_observations=first['stage_counts']['positions'],canonical_eligible_rows=0)
        assert r['independent_raw_reconciliation']['distinct_source_keys']==r['source_position_observations']
    writej(root/'receipt.json',r);return r

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('output',type=pathlib.Path);a=p.parse_args();print(json.dumps(run(a.output),ensure_ascii=False,sort_keys=True,indent=2))
