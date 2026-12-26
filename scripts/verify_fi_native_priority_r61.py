#!/usr/bin/env python3
"""Offline, source-only FI Dec25/Mar26/Jun26 native identity review, derived from R60 exact verifier; no SEC witnesses or canonical writes."""
import argparse,collections as C,hashlib as H,io,json,re,zipfile
from decimal import Decimal as D
from pathlib import Path
from xml.etree import ElementTree as ET

PINS={
  '2025-12-31':(17675623414,51364122693,'ec2da38ed6fedb76c3fdcb75690c2e852fffb248d3df82d6599ab364ab2b02c2','fb0bf0cbf8888d26c3b058ae4167bc5ca58abf3cad13042a1b0557d77f021f26','2cddbbe5bb1e845ba03ba47503fec64d055acbad71977fbcbb944895eced6378',706,112193,39515),
  '2026-03-31':(17680581748,51375168159,'e66502e7b2782dfe38c6fa80e405cd26ff554c2e5c44c6c4b9a9ca5a95895cf2','f27c3a3e23035b1619770da5be4cc66760e8c5634f0a49e8bf45a0a4cce472ee','a796ad88ba7fcd7b6d89acd65a144f2a1ca0f7d102f34689ebf260d8f8f110dc',711,116720,40381),
  '2026-06-30':(17685804446,51388883251,'3210d0f15efbbf99ea114dc5410515469d265a2075218f42e12e81924bd9d1e5','0737772b0a319cc3396b4665c805398e93a97c22ec93fc7f5e8d16ae477ea4d5','9cae0a74489f846f29bb7069fd951c758234b179f70436f029d096dd2901f4d9',727,122262,42078),
}
SOURCE='se_fi_ucits_quarterly'; NS={'x':'http://schemas.fi.se/publika/vardepappersfonder/20200331'}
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
def read_member(raw,n,date):
    b=raw.read(n);rt=ET.fromstring(b)
    assert literal(rt.find('x:Rapportinformation',NS),'Kvartalsslut')==date
    f=rt.find('x:Fondinformation',NS);g=rt.find('x:Bolagsinformation',NS)
    identity=(literal(f,'Fond_institutnummer'),literal(f,'Fond_ISIN-kod'),literal(f,'Fond_namn'),literal(g,'Fondbolag_institutnummer'),literal(g,'Fondbolag_LEI-kod'),literal(g,'Fondbolag_namn'))
    amounts=tuple(num(literal(f,k)) for k in ('Fondförmögenhet','Likvida_medel','Övriga_tillgångar_och_skulder'))
    ir=f.findall('x:FinansiellaInstrument/x:FinansielltInstrument',NS)
    # Share-class fee metadata exists in some reports; never map it to holdings.
    multiple=len(f.findall('.//x:MedAndelsklasser',NS))>0
    return identity,amounts,ir,multiple,sha(b)
def audit(path,out,date):
    ARTIFACT,RUN,ZIP_PIN,MANIFEST_PIN,SOURCE_PIN,MEMBER_COUNT,ROW_COUNT,HOLD_COUNT=PINS[date]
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
    assert doc['source_sha256']==SOURCE_PIN and doc['portfolio_as_of_date']==date and doc['original_public_filing_date'] is None and doc['latest_position_specific_amendment_date'] is None
    raw=zipfile.ZipFile(io.BytesIO(z.read(base+'source.zip')));assert raw.testzip() is None
    members=[n for n in raw.namelist() if n.endswith('.xml')]
    assert len(members)==len(set(members))==doc['fund_file_denominator']==MEMBER_COUNT
    E=list(rows(z,base+'entities.jsonl'));entity={r['entity_observation_id']:r for r in E};assert len(E)==len(entity)
    held={r['position_id'] for r in rows(z,base+'quarantine.jsonl')}; assert len(held)==m['counts']['quarantined']==HOLD_COUNT
    fund_number=C.Counter();fund_isin=C.defaultdict(set);mgr_num=C.defaultdict(set);mgr_lei=C.defaultdict(set)
    pairs=C.Counter();security_type=C.defaultdict(set);security_names=C.defaultdict(set);identity_by_member={};nav_by_member={};share_meta=set();raw_count=0;raw_cross_funds=C.defaultdict(set)
    for n in members:
        ident,amounts,ir,multiple,srcsha=read_member(raw,n,date)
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
                pairs[(fi,isin)]+=1;raw_cross_funds[(mi,lei,isin)].add(fi)
                security_type[isin].add((literal(r,'Tillgångsslag_enligt_LVF_5_kap'),literal(r,'Valuta'),literal(r,'Landkod_Emittent')))
                security_names[isin].add(literal(r,'Instrumentnamn'))
    assert raw_count==doc['source_instrument_row_denominator']==m['counts']['positions']==ROW_COUNT
    observed_ids=set();observed_rows=set();stats=C.Counter();targets=C.defaultdict(C.Counter);candidates_fund=set();candidates_security=set();candidates_mgr=set();cross_funds=C.defaultdict(set);currencies=C.Counter();country=C.Counter();candidate_id_hash=H.sha256();index_hash=H.sha256();samples={};member=None;nav_checked=set();metadata_count=0;strict_count=0;strict_targets=C.Counter();candidate_fund_meta={};candidate_fund_rows=C.Counter()
    # Existing immutable files remain untouched; index is a disposable pointer-only derivative.
    with out.open('w',encoding='utf-8') as f:
        for p in rows(z,base+'positions.jsonl'):
            n,row,pid=p['source_member'],p['source_row'],p['position_id']
            assert pid not in observed_ids and (n,row) not in observed_rows
            observed_ids.add(pid);observed_rows.add((n,row));stats['all']+=1
            if member!=n:
                ident,amounts,ir,multiple,srcsha=read_member(raw,n,date);member=n
            fi,fisin,fn,mi,lei,name=ident
            assert p['source_member_sha256']==srcsha and p['source_document_id']==doc['source_document_id'] and p['portfolio_as_of_date']==date and 1<=row<=len(ir)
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
            candidate_fund_meta[fi]=ident;candidate_fund_rows[fi]+=1
            strict=len(raw_cross_funds[(mi,lei,isin)])==1
            if strict:
                strict_count+=1
                if t:strict_targets[t]+=1
            # Source pointer only, not raw data or identity mapping. Replay from original immutable artifact.
            ptr={'artifact_id':ARTIFACT,'source_document_id':p['source_document_id'],'source_member_sha256':srcsha,'source_row':row,'position_id':pid,'portfolio_as_of_date':date,'reported_fund_id':fi,'reported_fund_isin':fisin,'reported_manager_id':mi,'reported_manager_lei':lei,'reported_security_isin':isin,'market_value_currency':'SEK','native_currency':p['native_currency'],'quantity_basis':'source_instrument_count_not_verified_shares','canonical_eligible':False,'no_other_raw_fund_same_reported_manager_security':strict}
            line=j(ptr)+'\n'; f.write(line);index_hash.update(line.encode());candidate_id_hash.update((pid+'\n').encode())
            if t:samples.setdefault(t,ptr)
    assert len(observed_ids)==len(observed_rows)==raw_count and held<=observed_ids
    assert sum(v for k,v in stats.items() if k!='all')==raw_count
    result={'schema':'FI-native-identity-source-only-r61','artifact_id':ARTIFACT,'workflow_run_id':RUN,'artifact_sha256':ZIP_PIN,'artifact_bytes':len(b),'manifest_sha256':MANIFEST_PIN,'source_zip_sha256':SOURCE_PIN,'payload_checks':len(m['files']),'source_members':len(members),'source_rows':raw_count,'raw_literal_field_checks':metadata_count,'source_dates':{'portfolio_as_of_date':date,'archive_observed_at':doc['public_observed_at'],'archive_version_timestamp_text':doc['archive_latest_report_timestamp_text'],'initial_public_filing_date':None,'latest_position_specific_amendment_date':None,'trade_date':None},'denominator_basis':doc['denominator_basis'],'license':doc['license_status'],'license_url':doc['license_url'],'attribution':doc['attribution'],'exclusive_dispositions':dict(stats),'candidate_fund_count':len(candidates_fund),'candidate_manager_count':len(candidates_mgr),'candidate_security_count':len(candidates_security),'strict_no_other_raw_fund_same_manager_security_rows':strict_count,'strict_four_issuer_counts':dict(strict_targets),'candidate_fund_identity_local_only':{k:{'reported_identity':list(v),'candidate_rows':candidate_fund_rows[k]} for k,v in candidate_fund_meta.items()},'candidate_multifund_manager_security_groups':sum(len(v)>1 for v in cross_funds.values()),'candidate_multifund_manager_security_rows':sum(len(v) for v in cross_funds.values() if len(v)>1),'security_name_literal_variant_isins':sum(len(security_names[k])>1 for k in candidates_security),'source_fund_member_multiclass_fee_metadata_count':len(share_meta),'candidate_currency_counts':dict(currencies),'candidate_country_counts':dict(country),'four_issuer_literal_isin_counts':{k:dict(v) for k,v in targets.items()},'four_issuer_pointer_examples':samples,'pointer_index_sha256':index_hash.hexdigest(),'pointer_index_bytes':out.stat().st_size,'candidate_ordered_id_sha256':candidate_id_hash.hexdigest(),'canonical_eligible':0,'new_source_requests':0,'new_source_rows':0,'canonical_writes':0,'scope':'source-native report-local checks only; no SEC witnesses, no confirmed security class, ordinary shares, holder canonical ID, parent, beneficial ownership, full market denominator, or rollup; all records held from canonical acceptance. Cross-fund manager/security groups not additive.'}
    return result
def validate_result(r,date):
    aid,run,zpin,mpin,spin,nmembers,nrows,nhold=PINS[date]
    assert (r['artifact_id'],r['workflow_run_id'],r['artifact_sha256'],r['manifest_sha256'],r['source_zip_sha256'],r['source_members'],r['source_rows'])==(aid,run,zpin,mpin,spin,nmembers,nrows)
    ds=r['source_dates'];assert ds['portfolio_as_of_date']==date
    assert all(ds[k] is None for k in ('initial_public_filing_date','latest_position_specific_amendment_date','trade_date'))
    c=r['exclusive_dispositions']
    assert c['all']==nrows and c['existing_stage_hold']==nhold and sum(v for k,v in c.items() if k!='all')==nrows
    assert r['payload_checks']==6 and r['raw_literal_field_checks']==nrows*(len(FIELDS)+len(NUMS))
    assert 0<=r['strict_no_other_raw_fund_same_manager_security_rows']<=c['source_native_ID_candidate']
    assert r['canonical_eligible']==r['canonical_writes']==r['new_source_requests']==r['new_source_rows']==0

def combine(dirs):
    byfund=C.defaultdict(dict);vintages=[]
    for date,folder in sorted(dirs.items()):
        r=json.loads((folder/'receipt.json').read_text());validate_result(r,date)
        ids=set();n=strict=0;h=H.sha256();size=0
        with (folder/'pointers.jsonl').open('rb') as f:
            for ln in f:
                h.update(ln);size+=len(ln);p=json.loads(ln);n+=1
                assert p['portfolio_as_of_date']==date and p['artifact_id']==PINS[date][0] and p['canonical_eligible'] is False and p['position_id'] not in ids
                assert valid_isin(p['reported_fund_isin']) and valid_isin(p['reported_security_isin']) and valid_lei(p['reported_manager_lei'])
                strict+=p['no_other_raw_fund_same_reported_manager_security'];ids.add(p['position_id'])
        assert (h.hexdigest(),size,n,strict)==(r['pointer_index_sha256'],r['pointer_index_bytes'],r['exclusive_dispositions']['source_native_ID_candidate'],r['strict_no_other_raw_fund_same_manager_security_rows'])
        # Local identity ledger is only used for consistency checks; do not export fund-name data.
        local=json.loads((folder/'fund_identity_local_only.json').read_text())
        assert len(local)==r['candidate_fund_count'] and sum(v['candidate_rows'] for v in local.values())==n
        for fi,v in local.items():
            byfund[fi][date]=v
        vintages.append(r)
    variants={}
    for fi,dd in byfund.items():
        if len({tuple(v['reported_identity']) for v in dd.values()})>1:
            variants[fi]={'distinct_literal_report_identities':len({tuple(v['reported_identity']) for v in dd.values()}),'rows_by_observed_date':{d:v['candidate_rows'] for d,v in sorted(dd.items())}}
    return {'schema':'FI-native-priority-source-only-r61','date':'2026-12-26','r60_verifier_commit':'967642755d380a91624f95bb6ca8ba3c36dff720','r60_verifier_blob':'17a2cfb62c2e08133726912b432ea7a19da9b865','r57_archive_pin_receipt_commit':'e82afa263bbed1ab4b0c3e190a14289114711bd3','r57_archive_pin_receipt_blob':'68b4a419fc58f13ad144009e0582286e5ab0b384','candidate_source_fund_numbers_union':len(byfund),'candidate_fund_identity_variant_groups':variants,'candidate_fund_identity_variant_group_count':len(variants),'candidate_rows_in_cross_date_literal_variant_groups':sum(sum(v['rows_by_observed_date'].values()) for v in variants.values()),'marketwide_denominator':None,'canonical_eligible':0,'canonical_writes':0,'new_source_requests':0,'new_source_rows':0,'nonadditivity':'All rows are source observations per separate portfolio vintage. No cross-date aggregation/flow, manager or firm rollup, canonical acceptance, or beneficial owner inference. A strict row lacks another fund under the same literal manager number+LEI+instrument ISIN in the retained raw quarter only; not proof of full manager or cross-source scope. Cross-date fund identity variants may be legitimate changes; hold for dated identity review. No absence inference from a missing source fund or security. Candidate pointer index local only; reconstruct from prior exact retained archive. No raw export.','vintages':vintages}

def main():
    ap=argparse.ArgumentParser();ap.add_argument('date',choices=[*PINS,'combine']);ap.add_argument('artifact',type=Path);ap.add_argument('out',type=Path);args=ap.parse_args()
    if args.date=='combine':
        dirs={d:args.artifact/folder for d,folder in [('2025-12-31','out-dec'),('2026-03-31','out-mar'),('2026-06-30','out-june')]}
        args.out.write_text(json.dumps(combine(dirs),sort_keys=True,indent=2,ensure_ascii=False)+'\n')
        return
    args.out.mkdir(parents=True,exist_ok=True)
    r=audit(args.artifact,args.out/'pointers.jsonl',args.date)
    validate_result(r,args.date)
    local=r.pop('candidate_fund_identity_local_only');(args.out/'fund_identity_local_only.json').write_text(json.dumps(local,sort_keys=True,indent=2,ensure_ascii=False)+'\n')
    (args.out/'receipt.json').write_text(json.dumps(r,sort_keys=True,indent=2,ensure_ascii=False)+'\n')
    print(json.dumps({k:v for k,v in r.items() if k not in ('four_issuer_pointer_examples','candidate_country_counts','candidate_currency_counts')},indent=2))
if __name__=='__main__':main()
