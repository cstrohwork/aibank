#!/usr/bin/env python3
"""Independent source-to-staging audit for reviewed FI quarterly archive bundles.

No network, no merge. Verify every immutable payload plus each distinct XML row,
dates, unlinked identifiers, native and valuation currencies and overlap holds.
Byte-identical XML aliases are counted once, not added to position observations.
"""
from pathlib import Path
import json,hashlib,zipfile,xml.etree.ElementTree as E
from decimal import Decimal
import sys,collections
root=Path(sys.argv[1]); receipt=json.loads((root/'receipt.json').read_text()); b=root/'staged'/Path(receipt['manifest_path']).parent
m=json.loads((b/'manifest.json').read_text()); counts=receipt['counts']; asof=receipt['portfolio_as_of_date']
assert not m['canonical_merge_performed'] and counts['canonical_equity_eligible_rows']==0
assert hashlib.sha256((b/'manifest.json').read_bytes()).hexdigest()==receipt['manifest_sha256']
for name,info in m['files'].items():
    p=b/name
    assert p.stat().st_size==info['bytes']
    with p.open('rb') as f: assert hashlib.file_digest(f,'sha256').hexdigest()==info['sha256']
    if info['rows'] is not None:
        with p.open('rb') as f: assert sum(1 for _ in f)==info['rows']
N='{http://schemas.fi.se/publika/vardepappersfonder/20200331}'
with zipfile.ZipFile(b/'source.zip') as z:
    assert z.testzip() is None
    rawrows={}; zero=[]; seen=set(); versions=collections.defaultdict(set)
    for member in z.infolist():
        if member.is_dir(): continue
        raw=z.read(member); sha=hashlib.sha256(raw).hexdigest()
        assert b'<!DOCTYPE' not in raw.upper() and b'<!ENTITY' not in raw.upper()
        if sha in seen: continue
        seen.add(sha)
        r=E.fromstring(raw); f=r.find(N+'Fondinformation'); man=r.find(N+'Bolagsinformation')
        assert r.find(N+'Rapportinformation').findtext(N+'Kvartalsslut')==asof
        rows=f.findall(N+'FinansiellaInstrument/'+N+'FinansielltInstrument')
        fund=f.findtext(N+'Fond_institutnummer');versions[fund].add(sha)
        if not rows and not f.findtext(N+'Fond_status'):
            zero.append((fund,f.findtext(N+'Fondförmögenhet'),f.findtext(N+'Likvida_medel'),f.findtext(N+'Övriga_tillgångar_och_skulder')))
        for i,row in enumerate(rows,1):
            rawrows[(sha,i)]=(fund,f.findtext(N+'Fond_namn'),man.findtext(N+'Fondbolag_namn'),row)
    assert len(seen)==counts['fund_files']
fieldmap={'reported_asset_category':'Tillgångsslag_enligt_LVF_5_kap','reported_instrument_name':'Instrumentnamn','reported_isin':'ISIN-kod_instrument','native_currency':'Valuta','reported_issuer_country':'Landkod_Emittent','reported_quantity':'Antal','reported_nominal_amount':'Nominellt_belopp','market_value':'Marknadsvärde_instrument','pct_portfolio':'Andel_av_fondförmögenhet_instrument','reported_valuation_price':'Kurs_som_använts_vid_värdering_av_instrumentet','reported_conversion_rate_to_sek':'Valutakurs_instrument'}
nums={'reported_quantity','reported_nominal_amount','market_value','pct_portfolio','reported_valuation_price','reported_conversion_rate_to_sek'}
qids={p['position_id']:p['reasons'] for p in map(json.loads,(b/'quarantine.jsonl').open())}
assert len(qids)==counts['quarantined_rows']
ids=set(); overlap=0
for p in map(json.loads,(b/'positions.jsonl').open()):
    fund,name,manager,row=rawrows.pop((p['source_member_sha256'],p['source_row']))
    assert (p['reported_fi_fund_number'],p['reported_holder_name'],p['reported_manager_name'])==(fund,name.strip(),manager.strip())
    for k,v in fieldmap.items():
        a=(row.findtext(N+v) or '').strip() or None
        assert (Decimal(a) if a is not None and k in nums else a)==(Decimal(p[k]) if p[k] is not None and k in nums else p[k]),(k,a,p[k])
    for k in ['effective_or_transaction_date','latest_position_specific_amendment_date','original_public_filing_date','ownership_denominator_shares','reported_holding_pct','reported_share_class','shares','trade_date','ultimate_parent_id']:
        assert p[k] is None
    assert p['portfolio_as_of_date']==asof and p['public_observed_at']==m['retrieved_at'] and p['market_value_currency']=='SEK'
    assert p['position_id'] not in ids;ids.add(p['position_id'])
    if len(versions[fund])>1:
        overlap+=1
        assert 'multiple_same_fund_report_occurrences_no_additive_rollup' in qids[p['position_id']]
assert not rawrows and len(ids)==counts['source_instrument_rows'] and set(qids)<=ids
assert overlap==counts.get('multiple_fund_report_version_rows',0)
entities=list(map(json.loads,(b/'entities.jsonl').open()))
for fund,nav,cash,other in zero:
    z=[e for e in entities if e.get('reported_fi_institute_number')==fund and e.get('reported_instrument_rows')==0]
    assert len(z)==1
    assert [Decimal(z[0][k]) for k in ('reported_fund_nav_sek','reported_cash_sek','reported_other_assets_liabilities_sek')]==list(map(Decimal,(nav,cash,other)))
print(json.dumps({'source_rows_verified':len(ids),'overlap_rows_verified':overlap,'quarantined_rows':len(qids),'manifest_payloads_verified':len(m['files']),'zero_instrument_funds':zero,'canonical_eligible':0,'portfolio_as_of_date':asof},ensure_ascii=False,sort_keys=True))
