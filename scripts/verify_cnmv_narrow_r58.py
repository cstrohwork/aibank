#!/usr/bin/env python3
"""Retained CNMV June narrow cohort: exact raw row, local registry/class/NAV and bounded overlap QA. No fetch, write or identity promotion."""
import argparse, collections as C, hashlib, io, json, re, zipfile
from decimal import Decimal as D
from pathlib import Path
from xml.etree import ElementTree as ET

PINS = {"S000006865-2026-06-30.json":"a56cc91ee8a7137c319e2ec7d7438382853ebac7","S000092001-2026-06-30.json":"86b16cca9174235bc96263247d89429f41c4e4fd","S000001268-2026-06-30.json":"805738aea6274441d725c58115d175c5e99f7b89","S000002595-2026-06-30.json":"ea5ef835e900e40af9ee0ae201f550ad8a4ca25b","S000012492-2026-06-30.json":"6b42365922522304d617894460bce579760535b1","S000020954-2026-06-30.json":"7fc03061c0089c3facd678eea05b6a65c0da0611","S000059561-2026-06-30.json":"856039b285cb5860fcc7f369d97bc9b4d4882edd"}
ART='58cb10aef36c8762b915209e07ce3641c4b6fb96e67976bd479204e1037657e6'
SOURCE='18ebb0f5e9d05f4adc5ee1064f6c242ba2b7e8d3079c67a1626c31ffd5d94070'
NARROW='15da84d3d1c0b06da7a469dec7b77cf9aea56b8088e0cb3c1373181191fca6f2'
def require(v,m):
    if not v: raise ValueError(m)
def sha(b): return hashlib.sha256(b).hexdigest()
def git(b): return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def norm(s): return re.sub(r'[^A-Z0-9]','',(s or '').upper())
def clean(s,c):
    s=re.sub(r'^(?:ACCIONES\s*\|\s*|AC\s*\.\s*)','',(s or '').strip(),flags=re.I)
    return norm(re.sub(r'\s*\('+c+r'\)\s*$','',s,flags=re.I) if c and re.fullmatch('[A-Z]{3}',c) else s)
def isin(s):
    if not re.fullmatch(r'[A-Z]{2}[A-Z0-9]{9}[0-9]',s or ''):return False
    digits=''.join(str(ord(x)-55) if x.isalpha() else x for x in s)
    return sum(sum(divmod(int(x)*(2 if i%2 else 1),10)) for i,x in enumerate(digits[::-1]))%10==0
def cusip(s):
    if not re.fullmatch(r'[0-9A-Z*@#]{8}[0-9]',s or '') or s=='000000000': return False
    return (10-sum(sum(divmod((int(x) if x.isdigit() else ord(x)-55 if x.isalpha() else {'*':36,'@':37,'#':38}[x])*(2 if i%2 else 1),10)) for i,x in enumerate(s[:8]))%10)%10==int(s[-1])
def rows(z,path): return map(json.loads,z.open(path))
def val(e,k): return (e.findtext(k) or '').strip()
def key(e,c): return (val(e,'Tipo'), val(e,'NumeroRegistro'), val(c,'NumeroCompartimento'))
def xml(z,prefix,suffix):
    root=ET.fromstring(z.read(prefix+suffix+'_202606.xml'))
    require(val(root,'FechaDatos')=='202606','raw date')
    for e in root.findall('Entidad'):
        for c in e.findall('Compartimento'): yield e,c
def counts(xs): return dict(sorted(C.Counter(xs).items()))
def pick(z,eligible):
    indexes = {}
    for kind in ('FOND','SOC'):
        reg={}; nav={}; cash=C.defaultdict(D); raw_count=C.Counter(); duplicate_raw=C.Counter()
        for e,c in xml(z,kind,'REGISTRO'):
            k=key(e,c); require(k not in reg,'duplicate raw registry key')
            child='Clase' if kind=='FOND' else 'Serie'
            classes=sorted((val(x,'Numero'+child),val(x,'Denominacion'+child),val(x,'ISIN')) for x in c.findall(child))
            reg[k]=(val(e,'Denominacion'),val(c,'DenominacionCompartimento'),val(e,'Gestora/TipoGestora'),val(e,'Gestora/NumeroRegistroGestora'),val(e,'Gestora/DenominacionGestora'),val(e,'Gestora/GrupoGestora/NumeroGrupoGestora'),val(e,'Gestora/GrupoGestora/DenominacionGrupoGestora'),classes)
        for e,c in xml(z,kind,'PATRIMDISVAR'):
            k=key(e,c);require(k not in nav,'duplicate raw NAV key')
            nav[k]=(val(e,'CodigoDivisaIIC'),val(c,'TotalPatrimonio'),val(c,'CarteraInterior'),val(c,'CarteraExterior'),val(c,'InversionesDudosas'))
        ordinal=0
        for e,c in xml(z,kind,'CART'):
            k=key(e,c);ordinal=0
            for r in c.findall('InversionesFinancieras'):
                ordinal+=1
                i=val(r,'CodigoISIN'); mv=val(r,'ValorMercado')
                if mv: cash[k]+=D(mv)
                if k in eligible: duplicate_raw[(k,i)]+=1
                if (kind+'CART_202606.xml',ordinal) in eligible.get(k,{}):
                    indexes[(k,kind+'CART_202606.xml',ordinal)]=(k,i,val(r,'DescripcionValor'),val(r,'Divisa'),mv,val(r,'DescripcionIF'),val(r,'ClaseIF'))
                raw_count[k]+=1
        yield reg,nav,cash,raw_count,duplicate_raw,indexes.copy()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('artifact',type=Path);p.add_argument('witness',type=Path);p.add_argument('output',type=Path);p.add_argument('--pointers',type=Path)
    a=p.parse_args()
    require(sha(a.artifact.read_bytes())==ART,'retained stage hash')
    W=C.defaultdict(list); names=C.defaultdict(set); funds={}; registrants={}
    for f,h in PINS.items():
        b=(a.witness/f).read_bytes(); require(git(b)==h,'witness pin '+f)
        d=json.loads(b); require(d['report_date']=='2026-06-30' and d['form']=='NPORT-P','witness date/form')
        funds[d['series_id']]=norm(d['fund_name']); registrants[d['series_id']]=norm(d['registrant_name'])
        mult=C.Counter(x['cusip'] for x in d['holdings'])
        for n,x in enumerate(d['holdings'],1):
            c=x['cusip']; name=norm(x['issuer'])
            if cusip(c) and mult[c]==1 and x['asset_category']=='EC' and x['balance_units']=='NS' and x['balance'] and D(x['balance'])>0 and name:
                names[c].add(name);W[(c,name)].append((d['series_id'],h,n,x.get('isin'),x.get('currency_code')))
    z=zipfile.ZipFile(a.artifact);pre=next(n.removesuffix('manifest.json') for n in z.namelist() if n.endswith('/manifest.json'))
    m=json.loads(z.read(pre+'manifest.json'))
    require(m['schema_version']=='international-ownership-stage-v1' and not m['canonical_merge_performed'],'stage contract')
    raw_bytes=z.read(pre+'source.zip'); require(sha(raw_bytes)==SOURCE,'raw zip hash')
    source=zipfile.ZipFile(io.BytesIO(raw_bytes))
    E={x['entity_observation_id']:x for x in rows(z,pre+'entities.jsonl')}
    S={x['security_id']:x for x in rows(z,pre+'securities.jsonl')}
    Q={x['position_id'] for x in rows(z,pre+'quarantine.jsonl')}
    selected=[]; by_k=C.defaultdict(dict)
    for r in rows(z,pre+'positions.jsonl'):
        i=r.get('reported_isin'); c=(i or '')[2:11]; n=clean(r.get('reported_instrument_name'),r.get('native_currency'))
        if r['reported_asset_category']!='Renta Variable Cotizada' or r['position_id'] in Q or not isin(i) or not i.startswith(('US','CA')) or not cusip(c) or not r['market_value'] or D(r['market_value'])<=0 or len(names[c])!=1 or (c,n) not in W:continue
        h=E[r['holder_observation_id']]
        if not h['reported_manager_observation_id'] or h['cash_reconciliation_status']!='within_one_eur':continue
        k=tuple(r['source_portfolio_key']); loc=(r['source_member'],r['source_row'])
        require(loc not in by_k[k],'duplicate selected pointer')
        by_k[k][loc]=r['position_id']; selected.append((r,h,k,loc,W[(c,n)]))
    ids=sorted(r['position_id'] for r,*_ in selected)
    require(len(ids)==len(set(ids))==871 and sha(('\n'.join(ids)+'\n').encode())==NARROW,'R55 cohort drift')
    reg={};nav={}; cash={};raw_count={};dups={}; idx={}
    for rg,nv,cs,ct,dp,ix in pick(source,by_k):
        reg.update(rg);nav.update(nv);cash.update(cs);raw_count.update(ct);dups.update(dp);idx.update(ix)
    holder_classes=C.defaultdict(set); manager_variants=C.defaultdict(set); nc=C.Counter(); portfolios=C.Counter(); fund_issuer=C.defaultdict(set); manager_issuer=C.defaultdict(set); out=[]; overlaps=C.Counter(); total=D(0); class_ids=set(); priority=C.Counter(); conflict_ids=[]
    # Include all raw registry class and manager observations in collision maps, not only selection.
    for k,rg in reg.items():
        for num,n,i in rg[7]:
            if i: holder_classes[i].add(k)
        if rg[3]:manager_variants[(rg[2],rg[3])].add((rg[4],rg[5],rg[6]))
    for r,h,k,loc,w in selected:
        i=r['reported_isin']; rg=reg[k]; nv=nav[k]; manager=E[h['reported_manager_observation_id']]; mk=(rg[2],rg[3])
        require(idx.get((k,*loc))==(k,i,r['reported_instrument_name'],r['native_currency'],r['market_value'],r['reported_asset_category'],r['reported_investment_class']),'raw position fields: '+str(loc))
        require(rg[:7]==tuple(str(h.get(x) or '') for x in ('reported_fund_name','reported_compartment_name','reported_cnmv_manager_type','reported_cnmv_manager_number','reported_manager_name','reported_financial_group_number','reported_financial_group_name')),'raw registry fields')
        classes=sorted((str(x['reported_class_or_series_number']),x['reported_class_or_series_name'],x['reported_class_or_series_isin']) for x in h['reported_share_classes_or_series'])
        require(classes==rg[7],'raw holder class/series')
        require((manager['reported_cnmv_manager_type'],manager['reported_cnmv_manager_number'],manager['reported_name'],manager.get('reported_financial_group_number') or '',manager.get('reported_financial_group_name') or '')==(rg[2],rg[3],rg[4],rg[5],rg[6]),'manager observation mismatch')
        require(nv==tuple(str(h.get(x) or '') for x in ('reported_nav_currency','reported_nav','reported_nav_interior','reported_nav_exterior','reported_nav_doubtful')),'raw NAV fields')
        residual=cash[k]-sum(D(v) for v in nv[2:] if v)
        require(nv[0]=='EUR' and abs(residual)<=1 and residual==D(h['cash_vs_nav_subcomponents_difference_eur']) and raw_count[k]==h['cash_rows'],'raw NAV reconciliation')
        require(r['market_value_currency']=='EUR' and r['portfolio_as_of_date']=='2026-06-30' and r['reported_manager_observation_id']==h['reported_manager_observation_id'],'value/date/manager')
        require(all(r.get(x) is None for x in ('shares','reported_quantity','reported_nominal_amount','reported_share_class','ownership_denominator_shares','pct_portfolio','effective_or_transaction_date','trade_date','original_public_filing_date','latest_position_specific_amendment_date','ultimate_parent_id')),'inferred fields')
        require(S[r['security_id']]['canonical_security_id'] is None and h['canonical_entity_id'] is None and manager['canonical_entity_id'] is None,'canonical promotion')
        require(dups[(k,i)]==1,'duplicate within raw compartment even outside narrow cohort')
        class_ids.update(cl[2] for cl in classes if cl[2]); scope={'037833100':'AAPL','67066G104':'NVDA','49271V100':'KDP','78409V104':'SPGI'}; priority[scope.get(i[2:11],'other')]+=1
        collision=any(len(holder_classes[cl[2]])>1 for cl in classes if cl[2])
        ambiguous_manager=len(manager_variants[mk])>1
        invalid_class=any(not isin(cl[2]) for cl in classes)
        fund_exact=any(norm(rg[0])==funds[s] for s,*_ in w)
        manager_exact=any(norm(rg[4])==registrants[s] for s,*_ in w)
        sec_isin=[v for _,_,_,v,_ in w if v]
        ccy=[v for *_,v in w if v]
        conflict=any(v!=i for v in sec_isin);ccy_conflict=any(v!=r['native_currency'] for v in ccy)
        overlaps.update({'any_exact_fund_name_to_witness':int(fund_exact),'any_exact_manager_name_to_witness_registrant':int(manager_exact),'source_holder_class_collision':int(collision),'source_manager_key_variant':int(ambiguous_manager),'holder_class_invalid':int(invalid_class),'nonblank_witness_isin':int(bool(sec_isin)),'conflicting_witness_isin':int(conflict),'nonblank_witness_currency':int(bool(ccy)),'conflicting_witness_currency':int(ccy_conflict),'multiple_witness_series':int(len(w)>1),'multiclass_or_series':int(len(classes)>1),'zero_class_or_series':int(not classes)})
        if ccy_conflict: conflict_ids.append({'position_id':r['position_id'],'source_native_currency':r['native_currency'],'witness_currency_codes':sorted(set(ccy))})
        nc[r['native_currency']]+=1;portfolios[k]+=1; fund_issuer[(k[:2],i)].add(k);manager_issuer[(mk,i)].add(k);total+=D(r['market_value'])
        out.append({'position_id':r['position_id'],'member':loc[0],'row':loc[1],'portfolio_key':k,'reported_isin':i,'embedded_cusip':i[2:11],'holder_class_count':len(classes),'same_period_witness_pointers':sorted((s,b,n) for s,b,n,*_ in w),'flags':[name for name,v in [('holder_class_collision',collision),('manager_variant',ambiguous_manager),('invalid_holder_class',invalid_class),('name_only_fund_overlap',fund_exact),('name_only_manager_overlap',manager_exact),('witness_isin_conflict',conflict),('witness_currency_conflict',ccy_conflict)] if v],'canonical_eligible':False})
    lines=''.join(json.dumps(x,sort_keys=True,separators=(',',':'))+'\n' for x in sorted(out,key=lambda x:x['position_id']))
    result={'source':'CNMV Spain June 2026; source-only narrow gate','artifact_id':17665750462,'run_id':51339081200,'artifact_sha256':ART,'raw_source_sha256':SOURCE,'manifest_sha256':sha(z.read(pre+'manifest.json')),'r55_narrow_id_sha256':NARROW,'source_exact_raw_fields_verified':len(ids),'source_local_portfolios':len(portfolios),'source_local_funds':len({k[:2] for k in portfolios}),'source_local_manager_keys':len({(reg[k][2],reg[k][3]) for k in portfolios}),'source_portfolio_type_rows':counts(k[0] for _,_,k,*_ in selected),'native_instrument_currency_rows':dict(sorted(nc.items())),'market_value_currency':'EUR','source_cohort_only_reported_market_value_eur':str(total),'fund_security_multiple_compartments_keys':sum(len(v)>1 for v in fund_issuer.values()),'manager_security_multiple_portfolios_keys':sum(len(v)>1 for v in manager_issuer.values()),'bounded_overlap_and_collision_rows':dict(sorted(overlaps.items())),'pointer_jsonl_sha256':sha(lines.encode()),'retained_witnesses':PINS,'dates':{'portfolio_as_of':'2026-06-30','public_observed_at':m['retrieved_at'],'initial_filing':None,'latest_position_amendment':None,'trade':None},'canonical_eligible':0,'new_source_GETs':0,'new_position_rows':0,'canonical_writes':0,'limits':'Exact raw registry/manager/class/NAV and raw equity position join verifies local scope, not canonical security-class or holder/parent authority. CNMV ISIN vs embedded CUSIP not exact reported SEC ISIN unless populated. SEC witness series holdings support instrument candidate only; bounded names cannot establish holder overlap or absence across other sources. Multiple compartments remain distinct; no fund/manager rollup, no replication by share class, no quantity/FX/filing/date inference. Cohort-only source value sum is QA, not coverage denominator or market exposure. All rows remain held for #53/#75 identity and overlap adjudication. CNMV attribution gratis notice and separate source link each use, before payment: https://www.cnmv.es/portal/utilidades/notalegal?lang=en.'}
    # FI R57 published receipt discloses only five identity-variant fund ISINs, not the full June universe.
    fi_visible={'SE0000493546','SE0000577967','SE0004951408','SE0010049197','SE0020180800'}
    result['source_holder_class_isins']={'distinct_count':len(class_ids),'country_prefix_counts':counts(i[:2] for i in class_ids),'FI_R57_visible_variant_fund_ISIN_count':len(fi_visible),'FI_R57_visible_exact_ISIN_matches':len(class_ids&fi_visible),'FI_R57_receipt_blob':'e82afa263bbed1ab4b0c3e190a14289114711bd3','comparison_limit':'Only the five FI conflict variant ISINs visible in the retained receipt; full FI June fund list not loaded. CNMV IDs here are class/series ISINs, FI identifiers are fund-reported ISINs; neither fund/manager equivalence nor absence of overlap follows.'}
    result['four_scope_candidate_counts']={x:priority[x] for x in ('AAPL','NVDA','KDP','SPGI')}
    require(sum(result['four_scope_candidate_counts'].values())==66,'R55 four-scope narrow drift')
    result['witness_currency_conflict_pointers']=sorted(conflict_ids,key=lambda x:x['position_id'])
    result['exact_main']='0eb1730a4a4ebca27e706abfc874458e1041309e'
    a.output.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    if a.pointers:a.pointers.write_text(lines)
if __name__=='__main__': main()
