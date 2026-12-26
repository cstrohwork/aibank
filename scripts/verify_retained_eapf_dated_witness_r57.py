"""Source-only EAPF exposure candidate QA. No network, writer or canonical merge.
Run verify.py <directory containing retained ZIPs and pinned SEC objects> <pins.json>.
"""
import collections as c
import decimal
import gzip
import hashlib
import json
import pathlib
import re
import sys
import zipfile
D=decimal.Decimal

def sha(b): return hashlib.sha256(b).hexdigest()
def gsha(b): return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def decimal(x):
    try: return D(str(x))
    except decimal.InvalidOperation: return None
def positive(x):
    n=decimal(x)
    return n is not None and n.is_finite() and n>0
def norm(x): return re.sub('[^A-Z0-9]','',str(x).upper())
def checkdigit(s, allowed):
    if len(s)!=12 or not re.fullmatch('[A-Z]{2}[0-9A-Z]{9}[0-9]',s) or s[:2] not in allowed:return False
    digits=''.join(str(int(x,36)) for x in s)
    return sum(sum(map(int,str(int(d)*(1+(i%2))))) for i,d in enumerate(reversed(digits)))%10==0
def lines(b): return [json.loads(x) for x in b.splitlines()]
def read_artifact(root,pin):
    b=(root/pin['name']).read_bytes()
    assert sha(b)==pin['sha256'],pin['name']
    with zipfile.ZipFile(root/pin['name']) as z:
        assert z.testzip() is None
        manifest=next(x for x in z.namelist() if x.endswith('/manifest.json'))
        prefix=manifest[:-len('manifest.json')]
        m=json.loads(z.read(manifest))
        assert m['canonical_merge_performed'] is False and m['schema_version']=='international-ownership-stage-v1'
        for name,meta in m['files'].items():
            bb=z.read(prefix+name)
            assert len(bb)==meta['bytes'] and sha(bb)==meta['sha256'],name
            if meta['rows'] is not None:assert len(bb.splitlines())==meta['rows']
        positions=lines(z.read(prefix+'positions.jsonl'))
        quarantine=lines(z.read(prefix+'quarantine.jsonl'))
        doc=lines(z.read(prefix+'source_documents.jsonl'))[0]
        facts=json.loads(z.read(prefix+'source.json'))
    assert doc['portfolio_as_of_date']==pin['date'] and doc['source_row_denominator']==len(positions)==pin['expected_positions']==len(facts['lookthrough_rows'])==len(quarantine)
    raw={x['row']:x for x in facts['lookthrough_rows']}
    assert len(raw)==len(positions)
    qids={x['position_id'] for x in quarantine}
    assert qids=={x['position_id'] for x in positions} and len(qids)==len(positions)
    fields={'reported_issuer_name':'reported_issuer_name','reported_security_name':'reported_security_name','reported_isin':'reported_identifier','reported_country':'reported_country','source_group':'group','reported_quantity':'quantity_raw','market_value':'market_value_gbp_raw','source_weight_fraction_raw':'weight_fraction_raw'}
    changes=[]
    for r in positions:
        assert r['portfolio_as_of_date']==pin['date'] and r['source_document_id']==doc['source_document_id'] and r['market_value_currency']=='GBP'
        assert all(r[k] is None for k in ('shares','native_currency','original_public_filing_date','latest_position_specific_amendment_date','trade_date','effective_or_transaction_date','ultimate_parent_id','reported_share_class','ownership_denominator_shares'))
        for k,v in fields.items():
            # Numeric values as exact Decimal, identifiers may be normalized/blank; raw field differences never ignored.
            a,b=r[k],raw[r['source_row']][v]
            if k in ('reported_quantity','market_value','source_weight_fraction_raw'):
                a,b=decimal(a),decimal(b)
            elif k=='reported_isin':
                a,b=(str(a or '').strip().upper(),str(b or '').strip().upper())
            if a!=b:changes.append((r['source_row'],k,a,b))
    assert not changes,changes[:10]
    return positions,doc,m,sha(json.dumps(facts,sort_keys=True,separators=(',',':')).encode()),len(fields)*len(positions)
def run(root,pins):
    witnesses=c.defaultdict(list);refs=[]
    for ref in pins['nport_files']:
        b=(root/pathlib.Path(ref['path']).name).read_bytes()
        assert gsha(b)==ref['sha'],ref
        x=json.loads(gzip.decompress(b) if ref['path'].endswith('.gz') else b)
        date=x['report_date'];filing=x.get('filing_date')
        assert date in ('2025-12-31','2026-03-31') and filing and filing>date and x['form'] in ('NPORT-P','NPORT-P/A') and x['source'].startswith('https://www.sec.gov/Archives/')
        assert len(x['holdings'])>0
        counts=c.Counter()
        for i,h in enumerate(x['holdings'],1):
            if h.get('asset_category')!='EC' or h.get('balance_units')!='NS' or not positive(h.get('balance')) or not positive(h.get('reported_value_usd')):continue
            cusip=h.get('cusip')
            if not cusip or not re.fullmatch('[A-Z0-9]{9}',cusip) or cusip in ('000000000','999999999'):continue
            if not norm(h.get('issuer')):continue
            counts['positive_ec_ns_identifier_rows']+=1
            witnesses[(date,cusip)].append({'path':ref['path'],'git_blob':ref['sha'],'holding_ordinal_1_based':i,'cusip':cusip,'witness_reported_isin':h.get('isin'),'witness_issuer':h.get('issuer'),'witness_form':x['form'],'witness_filing_date':filing,'witness_source':x['source'],'witness_series_id':x.get('series_id')})
        refs.append({**ref,'report_date':date,'filing_date':filing,'form':x['form'],'series_id':x.get('series_id'),'source':x['source'],'all_rows':len(x['holdings']),**counts})
    results=[]
    for p in pins['artifact_files']:
        rows,doc,m,stable_facts_h,field_checks=read_artifact(root,p)
        isin_frequency=c.Counter(r['reported_isin'] for r in rows if r['reported_isin'])
        funnel=c.Counter();matches=[];examples={}; same_date_diff=[]
        for r in rows:
            s=r['reported_isin'] or ''
            if r['source_group']!='Equities':
                funnel['not_equities']+=1;continue
            if not checkdigit(s,('US','CA')):
                funnel['non_US_CA_or_invalid_identifier']+=1;continue
            if isin_frequency[s]!=1:
                funnel['repeated_identifier_within_vintage']+=1;continue
            if not positive(r['reported_quantity']) or not positive(r['market_value']):
                funnel['nonpositive_quantity_or_value']+=1;continue
            keyed=witnesses[(p['date'],s[2:11])]
            if not keyed:
                funnel['no_same_date_cusip_witness_in_bounded_sample']+=1;continue
            # Different reported name or incompatible nonblank full ISIN is not suppressed.
            exact=[w for w in keyed if norm(w['witness_issuer'])==norm(r['reported_security_name']) and (not w['witness_reported_isin'] or w['witness_reported_isin']==s)]
            if len(exact)!=len(keyed):
                funnel['same_date_identifier_name_or_isin_conflict_held']+=1
                same_date_diff.append({'position_id':r['position_id'],'source_row':r['source_row'],'source_isin':s,'source_name':r['reported_security_name'],'witness_names':sorted({str(w['witness_issuer']) for w in keyed}),'witness_isins':sorted({str(w['witness_reported_isin']) for w in keyed})})
                continue
            assert exact
            distinct={w['path'] for w in exact}
            originals={w['path'] for w in exact if w['witness_form']=='NPORT-P'}
            tier='multiple_exact_original_filings' if len(originals)>=2 else 'single_exact_original_filing' if originals else 'amendment_only_exact_corroboration'
            funnel[tier]+=1
            match={'source_position_id':r['position_id'],'source_security_id':r['security_id'],'source_document_id':r['source_document_id'],'source_row':r['source_row'],'source_pool':r['reported_pool_name'],'source_reported_isin':s,'source_security_name':r['reported_security_name'],'source_reported_quantity':r['reported_quantity'],'source_gbp_value':r['market_value'],'witnesses':exact,'tier':tier,'canonical_eligible':False}
            matches.append(match)
            if s in ('US0378331005','US67066G1040','US78409V1044','US49271V1008'):
                examples[s]=tier
        results.append({'artifact':p,'manifest_pin':m['source_sha256'],'document':{'source_document_id':doc['source_document_id'],'source_url':doc['source_url'],'retrieved_at':doc['retrieved_at'],'source_row_denominator':doc['source_row_denominator'],'reported_pool_name':doc['reported_pool_name'],'source_hash':doc['source_sha256'],'original_workbook_sha256':doc['original_workbook_sha256'],'original_public_filing_date':None,'latest_position_specific_amendment_date':None,'attribution':doc['attribution'],'license_url':doc['license_url']},'all_fields_checked':field_checks,'source_facts_stable_json_sha256':stable_facts_h,'manifest_payload_checks':len(m['files']),'funnel':dict(funnel),'strict_candidates':len(matches),'four_issuer_scope':{s:examples.get(s) for s in ('US0378331005','US67066G1040','US78409V1044','US49271V1008')},'same_date_identifier_conflicts':same_date_diff,'candidate_rows':matches})
        assert sum(funnel.values())==len(rows)
    return {'schema':'eapf-retained-source-identity-corroboration-r57','main':pins['main'],'scope':'2025-12-31 and 2026-03-31 EAPF/Brunel quarterly lookthrough only. Actual witness portfolio date equal; witness filing dates separate, no PIT availability before filing. Strict full issuer/security name normalized uppercase alphanumeric, literal embedded US/CA CUSIP from checksum-valid source ISIN, positive source quantity and GBP value, unique identifier across entire vintage; positive EC/NS holdings with same CUSIP/name, no contradictory bounded witness name or nonblank ISIN. Witness filing identity belongs only to other fund, not EAPF. No verified source shares, beneficial or nominee holdings, share class, native currency, original or amendment/transaction dates, parent or rollup. No position-specific amendment inferred from NPORT-P/A. One same-date witness is only corroboration, not canonical class evidence; missing witness not zero holding. License OGL factual only; no third-party classification or raw workbook republished. No national denominator or September coverage. No new acquisition/positions, no canonical write. R54 Dec/Mar later comparison now supplemented by bounded same-period original filings, where found.', 'source_gets':0,'new_source_rows':0,'canonical_eligible':0,'canonical_merge_performed':False,'sec_refs':refs,'results':results}
if __name__=='__main__':
    print(json.dumps(run(pathlib.Path(sys.argv[1]),json.loads(pathlib.Path(sys.argv[2]).read_text())),sort_keys=True,separators=(',',':')))
