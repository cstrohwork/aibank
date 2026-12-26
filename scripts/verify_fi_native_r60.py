#!/usr/bin/env python3
"""Offline, source-only FI 2026Q3 identity review; no SEC witnesses or canonical writes."""
import argparse,collections as C,hashlib as H,io,json,re,zipfile
from decimal import Decimal as D
from pathlib import Path
from xml.etree import ElementTree as ET

ARTIFACT=17659563691; RUN=51326749574
ZIP_PIN='6d5dbbf91c18fbbf17290783d08d10ea8515f4ffd3c81f9fb7317809ae23f98d'
MANIFEST_PIN='81da9f9c84deb7be0c61cd053d954d005e7f483c98b4f465773e066a74b6a969'
SOURCE_PIN='5350bafc836980e10eb6f860658e2046b344fedb277467ac0e5a788ac07d53cf'
DATE='2026-09-30'; SOURCE='se_fi_ucits_quarterly'; NS={'x':'http://schemas.fi.se/publika/vardepappersfonder/20200331'}
TARGETS={'US0378331005':'AAPL','US67066G1040':'NVDA','US78409V1044':'SPGI','US49271V1008':'KDP'}
FIELDS={'Tillgångsslag_enligt_LVF_5_kap':'reported_asset_category','Instrumentnamn':'reported_instrument_name','ISIN-kod_instrument':'reported_isin','Landkod_Emittent':'reported_issuer_country','Valuta':'native_currency'}
NUMS={'Antal':'reported_quantity','Nominellt_belopp':'reported_nominal_amount','Kurs_som_använts_vid_värdering_av_instrumentet':'reported_valuation_price','Valutakurs_instrument':'reported_conversion_rate_to_sek','Marknadsvärde_instrument':'market_value','Andel_av_fondförmögenhet_instrument':'pct_portfolio'}
NULLS=('shares','original_public_filing_date','latest_position_specific_amendment_date','trade_date','effective_or_transaction_date','ownership_denominator_shares','ultimate_parent_id')
def sha(b):return H.sha256(b).hexdigest()
def j(o):return json.dumps(o,sort_keys=True,ensure_ascii=False,separators=(',',':'))
def valid_isin(s):
    if not s or not re.fullmatch('[A-Z]{2}[A-Z0-9]{9}[0-9]',s):return False
    v=''.join(str(ord(c)-55) if c.isalpha() else c for c in s)[::-1]
    return sum(sum(divmod(int(c)*(2 if k%2 else 1),10)) for k,c in enumerate(v))%10==0
def valid_lei(s):
    return bool(s and re.fullmatch('[A-Z0-9]{18}[0-9]{2}',s) and int(''.join(str(ord(c)-55) if c.isalpha() else c for c in s))%97==1)
def literal(root,k):
    assert root is not None
    v=root.findtext('x:'+k,namespaces=NS)
    return v.strip() if v and v.strip() else None
def num(s):return None if s is None else D(s)
def rows(z,n):
    with z.open(n) as f:
        for ln in f:yield json.loads(ln)
def one(z,s):
    m=[n for n in z.namelist() if n.endswith('/'+s)]
    assert len(m)==1
    return m[0]
def read_member(raw,n):
    b=raw.read(n);rt=ET.fromstring(b)
    assert literal(rt.find('x:Rapportinformation',NS),'Kvartalsslut')==DATE
    f=rt.find('x:Fondinformation',NS);g=rt.find('x:Bolagsinformation',NS)
    identity=(literal(f,'Fond_institutnummer'),literal(f,'Fond_ISIN-kod'),literal(f,'Fond_namn'),literal(g,'Fondbolag_institutnummer'),literal(g,'Fondbolag_LEI-kod'),literal(g,'Fondbolag_namn'))
    amounts=tuple(num(literal(f,k)) for k in ('Fondförmögenhet','Likvida_medel','Övriga_tillgångar_och_skulder'))
    ir=f.findall('x:FinansiellaInstrument/x:FinansielltInstrument',NS)
    # Share-class fee metadata exists in some reports; never map it to holdings.
    multiple=len(f.findall('.//x:MedAndelsklasser',NS))>0
    return identity,amounts,ir,multiple,sha(b)
def audit(path,out):
    b=path.read_bytes(); assert sha(b)==ZIP_PIN,'outer artifact pin mismatch'
    z=zipfile.ZipFile(io.BytesIO(b));assert z.testzip() is None
    mn=one(z,'manifest.json');mb=z.read(mn);assert sha(mb)==MANIFEST_PIN
    m=json.loads(mb);base=mn.rsplit('/',1)[0]+'/'
    assert m['schema_version']=='international-ownership-stage-v1' and m['canonical_merge_performed'] is False and m['source_sha256']==SOURCE_PIN
    for n,a in m['files'].items():
        with z.open(base+n) as f:
            h=H.sha256();size=lines=0
            while chunk:=f.read(2**20):h.update(chunk);size+=len(chunk);lines+=chunk.count(b'\n')
            assert (h.hexdigest(),size)==(a['sha256'],a['bytes']) and (a['rows'] is None or lines==a['rows']),n
    doc,=rows(z,base+'source_documents.jsonl')
    assert doc['source_sha256']==SOURCE_PIN and doc['portfolio_as_of_date']==DATE and doc['original_public_filing_date'] is None and doc['latest_position_specific_amendment_date'] is None
    raw=zipfile.ZipFile(io.BytesIO(z.read(base+'source.zip')));assert raw.testzip() is None
    members=[n for n in raw.namelist() if n.endswith('.xml')]
    assert len(members)==len(set(members))==doc['fund_file_denominator']==724
    E=list(rows(z,base+'entities.jsonl'));entity={r['entity_observation_id']:r for r in E};assert len(E)==len(entity)
    held={r['position_id'] for r in rows(z,base+'quarantine.jsonl')}; assert len(held)==m['counts']['quarantined']
    fund_number=C.Counter();fund_isin=C.defaultdict(set);mgr_num=C.defaultdict(set);mgr_lei=C.defaultdict(set)
    pairs=C.Counter();security_type=C.defaultdict(set);security_names=C.defaultdict(set);identity_by_member={};nav_by_member={};share_meta=set();raw_count=0
    for n in members:
        ident,amounts,ir,multiple,srcsha=read_member(raw,n)
        fi,fisin,fn,mi,lei,name=ident
        fund_number[fi]+=1;fund_isin[fisin].add(fi);mgr_num[mi].add((lei,name));mgr_lei[lei].add(mi)
        identity_by_member[n]=ident
        if multiple:share_meta.add(n)
        vals=[num(literal(r,'Marknadsvärde_instrument')) for r in ir]
        nav_by_member[n]=None if any(v is None for v in list(amounts)+vals) else amounts[0]-amounts[1]-amounts[2]-sum(vals)
        raw_count+=len(ir)
        for r in ir:
            isin=literal(r,'ISIN-kod_instrument')
            if valid_isin(isin):
                pairs[(fi,isin)]+=1
                security_type[isin].add((literal(r,'Tillgångsslag_enligt_LVF_5_kap'),literal(r,'Valuta'),literal(r,'Landkod_Emittent')))
                security_names[isin].add(literal(r,'Instrumentnamn'))
    assert raw_count==doc['source_instrument_row_denominator']==m['counts']['positions']==122224
    observed_ids=set();observed_rows=set();stats=C.Counter();targets=C.defaultdict(C.Counter);candidates_fund=set();candidates_security=set();candidates_mgr=set();cross_funds=C.defaultdict(set);currencies=C.Counter();country=C.Counter();candidate_id_hash=H.sha256();index_hash=H.sha256();samples={};member=None;nav_checked=set();metadata_count=0
    # Existing immutable files remain untouched; index is a disposable pointer-only derivative.
    with out.open('w',encoding='utf-8') as f:
        for p in rows(z,base+'positions.jsonl'):
            n,row,pid=p['source_member'],p['source_row'],p['position_id']
            assert pid not in observed_ids and (n,row) not in observed_rows
            observed_ids.add(pid);observed_rows.add((n,row));stats['all']+=1
            if member!=n:
                ident,amounts,ir,multiple,srcsha=read_member(raw,n);member=n
            fi,fisin,fn,mi,lei,name=ident
            assert p['source_member_sha256']==srcsha and p['source_document_id']==doc['source_document_id'] and p['portfolio_as_of_date']==DATE and 1<=row<=len(ir)
            assert p['holder_observation_id']=='fi-fund:'+fi and p['reported_holder_name']==fn and p['reported_manager_name']==name
            fund=entity[p['holder_observation_id']];mgr=entity[p['reported_manager_observation_id']]
            assert (fund['reported_fund_isin'],fund['source_member_sha256'],fund['reported_manager_observation_id'])==(fisin,srcsha,p['reported_manager_observation_id'])
            assert (mgr['reported_fi_institute_number'],mgr['reported_lei'],mgr['reported_name'])==(mi,lei,name)
            if n not in nav_checked:
                assert tuple(map(num,(fund['reported_fund_nav_sek'],fund['reported_cash_sek'],fund['reported_other_assets_liabilities_sek'])))==amounts
                assert num(fund['nav_residual_sek'])==nav_by_member[n]
                nav_checked.add(n)
            r=ir[row-1]
            for k,v in FIELDS.items():assert literal(r,k)==p[v],(n,row,v)
            for k,v in NUMS.items():assert num(literal(r,k))==num(p[v]),(n,row,v)
            metadata_count+=len(FIELDS)+len(NUMS)
            assert all(p[k] is None for k in NULLS) and p['market_value_currency']=='SEK'
            isin=p['reported_isin'];t=TARGETS.get(isin)
            if t:targets[t]['all']+=1
            # Exclusive source-only gate, in order. No comparison to any SEC cache.
            if pid in held:reason='existing_stage_hold'
            elif not (valid_isin(fisin) and fund_number[fi]==1 and len(fund_isin[fisin])==1):reason='fund_identity_unresolved'
            elif not (valid_lei(lei) and len(mgr_num[mi])==1 and len(mgr_lei[lei])==1):reason='manager_identity_unresolved'
            elif not valid_isin(isin):reason='instrument_isin_unresolved'
            elif pairs[(fi,isin)]!=1:reason='repeated_fund_instrument'
            elif len(security_type[isin])!=1:reason='security_type_currency_country_conflict'
            elif n in share_meta:reason='reported_multiclass_fee_metadata_hold'
            elif nav_by_member[n] is None or abs(nav_by_member[n])>2:reason='fund_nav_reconciliation_hold'
            elif not (p['reported_asset_category']=='ÖverlåtbartVärdepapper' and p['reported_quantity'] is not None and D(p['reported_quantity'])>0 and p['reported_nominal_amount'] is None and p['market_value'] is not None and D(p['market_value'])>0 and p['native_currency']):reason='not_positive_transferable_quantity_scope'
            else:reason='source_native_ID_candidate'
            stats[reason]+=1
            if t:targets[t][reason]+=1
            if reason!='source_native_ID_candidate':continue
            candidates_fund.add(fi);candidates_mgr.add((mi,lei));candidates_security.add(isin);cross_funds[(mi,lei,isin)].add(fi)
            currencies[p['native_currency']]+=1;country[p['reported_issuer_country']]+=1
            # Source pointer only, not raw data or identity mapping. Replay from original immutable artifact.
            ptr={'artifact_id':ARTIFACT,'source_document_id':p['source_document_id'],'source_member_sha256':srcsha,'source_row':row,'position_id':pid,'portfolio_as_of_date':DATE,'reported_fund_id':fi,'reported_fund_isin':fisin,'reported_manager_id':mi,'reported_manager_lei':lei,'reported_security_isin':isin,'market_value_currency':'SEK','native_currency':p['native_currency'],'quantity_basis':'source_instrument_count_not_verified_shares','canonical_eligible':False}
            line=j(ptr)+'\n'; f.write(line);index_hash.update(line.encode());candidate_id_hash.update((pid+'\n').encode())
            if t:samples.setdefault(t,ptr)
    assert len(observed_ids)==len(observed_rows)==raw_count and held<=observed_ids
    assert sum(v for k,v in stats.items() if k!='all')==raw_count
    result={'schema':'FI-native-identity-source-only-r60','artifact_id':ARTIFACT,'workflow_run_id':RUN,'artifact_sha256':ZIP_PIN,'artifact_bytes':len(b),'manifest_sha256':MANIFEST_PIN,'source_zip_sha256':SOURCE_PIN,'payload_checks':len(m['files']),'source_members':len(members),'source_rows':raw_count,'raw_literal_field_checks':metadata_count,'source_dates':{'portfolio_as_of_date':DATE,'archive_observed_at':doc['public_observed_at'],'archive_version_timestamp_text':doc['archive_latest_report_timestamp_text'],'initial_public_filing_date':None,'latest_position_specific_amendment_date':None,'trade_date':None},'denominator_basis':doc['denominator_basis'],'license':doc['license_status'],'license_url':doc['license_url'],'attribution':doc['attribution'],'exclusive_dispositions':dict(stats),'candidate_fund_count':len(candidates_fund),'candidate_manager_count':len(candidates_mgr),'candidate_security_count':len(candidates_security),'candidate_multifund_manager_security_groups':sum(len(v)>1 for v in cross_funds.values()),'candidate_multifund_manager_security_rows':sum(len(v) for v in cross_funds.values() if len(v)>1),'security_name_literal_variant_isins':sum(len(security_names[k])>1 for k in candidates_security),'source_fund_member_multiclass_fee_metadata_count':len(share_meta),'candidate_currency_counts':dict(currencies),'candidate_country_counts':dict(country),'four_issuer_literal_isin_counts':{k:dict(v) for k,v in targets.items()},'four_issuer_pointer_examples':samples,'pointer_index_sha256':index_hash.hexdigest(),'pointer_index_bytes':out.stat().st_size,'candidate_ordered_id_sha256':candidate_id_hash.hexdigest(),'canonical_eligible':0,'new_source_requests':0,'new_source_rows':0,'canonical_writes':0,'scope':'source-native report-local checks only; no SEC witnesses, no confirmed security class, ordinary shares, holder canonical ID, parent, beneficial ownership, full market denominator, or rollup; all records held from canonical acceptance. Cross-fund manager/security groups not additive.'}
    return result
def main():
    ap=argparse.ArgumentParser();ap.add_argument('artifact',type=Path);ap.add_argument('out',type=Path);args=ap.parse_args();args.out.mkdir(parents=True,exist_ok=True)
    r=audit(args.artifact,args.out/'pointers.jsonl')
    (args.out/'receipt.json').write_text(json.dumps(r,sort_keys=True,indent=2,ensure_ascii=False)+'\n')
    print(json.dumps({k:v for k,v in r.items() if k not in ('four_issuer_pointer_examples','candidate_country_counts','candidate_currency_counts')},indent=2))
if __name__=='__main__':main()
