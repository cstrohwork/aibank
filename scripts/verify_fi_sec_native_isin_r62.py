#!/usr/bin/env python3
"""Reconcile existing March source-only FI pointers with position-native SEC ISIN witnesses.
No new acquisitions, canonical mappings, owner aggregation or inferred transactions."""
from collections import Counter,defaultdict
from decimal import Decimal
from pathlib import Path
import argparse,gzip,hashlib,json,re,zipfile

DATE='2026-03-31'
FI_PIN='f5488bc26f84fa1a5bf3922eaf7a472804f846e94970c8c20ac5271f534b320f'
SEC_PIN='4cc8f577efef563b84e9fd8aea02683bca1d39a34b104b01058aef4cdd10fed1'
def h(b):return hashlib.sha256(b).hexdigest()
def j(o):return (json.dumps(o,sort_keys=True,separators=(',',':'))+'\n').encode()
def isin_valid(s):
    if not re.fullmatch(r'[A-Z]{2}[A-Z0-9]{9}[0-9]',s or ''):return False
    digits=''.join(str(ord(c)-55) if c.isalpha() else c for c in s)
    return sum(sum(divmod(int(c)*(1+i%2),10)) for i,c in enumerate(reversed(digits)))%10==0
def cusip_valid(s):
    if not re.fullmatch(r'[0-9A-Z*@#]{8}[0-9]',s or '') or s=='000000000':return False
    v=lambda c:int(c) if c.isdigit() else ord(c)-55 if c.isalpha() else {'*':36,'@':37,'#':38}[c]
    return (10-sum(sum(divmod(v(c)*(1+i%2),10)) for i,c in enumerate(s[:8]))%10)%10==int(s[-1])
def economic_witness(r):
    return (not r.get('holds') and r.get('isin_attribute_recovery') is True and r.get('cached_isin') is None
            and r.get('quantity_unit')=='NS' and r.get('asset_category')=='EC'
            and r.get('payoff_profile')=='Long' and Decimal(r.get('quantity') or '0')>0
            and Decimal(r.get('value_usd') or '0')>0 and bool(r.get('currency')))
def classify(p,group,reverse):
    # Group includes held native ISIN records so identifier/type/currency contradictions are not hidden.
    if not group:return 'no_recovered_native_isin_witness',[]
    cs={r['cusip_reported'] for r in group if cusip_valid(r.get('cusip_reported'))}
    if any(len(r.get('all_reported_isins',[]))!=1 for r in group):return 'multiple_source_isins_hold',[]
    if len(cs)>1:return 'isin_multiple_valid_cusips_hold',[]
    if any(len(reverse[c])>1 for c in cs):return 'cusip_multiple_native_isins_hold',[]
    if any(r.get('asset_category')!='EC' or r.get('quantity_unit')!='NS' for r in group):return 'sec_category_or_unit_conflict_hold',[]
    if {r.get('currency') for r in group}!={p['native_currency']}:return 'native_currency_conflict_hold',[]
    eligible=[r for r in group if economic_witness(r)]
    if not eligible:return 'no_positive_long_raw_recovery_witness_hold',[]
    # Do not assert FI source count = verified shares; only SEC unit NS is documented.
    return 'same_date_native_isin_currency_equity_witness_only',eligible
def audit(fi_path,sec_path,sec_replay,out):
    fi=fi_path.read_bytes(); assert h(fi)==FI_PIN and len(fi)==12497190
    assert h(sec_path.read_bytes())==SEC_PIN
    z=zipfile.ZipFile(sec_path); assert z.testzip() is None
    manifest=json.loads(z.read('package-manifest.json'))
    for n,a in manifest.items():
        blob=z.read(n); assert len(blob)==a['bytes'] and h(blob)==a['sha256']
    assert set(z.namelist())==set(manifest)|{'package-manifest.json'}
    receipt=json.loads(z.read('witness/receipt.json'))
    assert receipt['canonical_admitted_rows']==0
    for n,d in receipt['payload_sha256'].items():assert h(z.read('witness/'+n))==d
    for name in ['receipt.json',*receipt['payload_sha256']]:
        assert (sec_replay/name).read_bytes()==z.read('witness/'+name),'raw replay mismatch '+name
    filings=json.loads(z.read('witness/filings.json'))
    datefund={a:f for a,f in filings.items() if f.get('family')=='fund' and f.get('portfolio_date')==DATE and not f['context_only']}
    assert len(datefund)==105
    ledger=json.loads(gzip.decompress(z.read('input/ledger.json.gz')))
    for a,f in datefund.items():
        l=ledger[a]
        assert f['source_sha256']==l['sha256'] and f['shard_sha256']==l['release_asset_sha256']
        assert f['raw_member']==l['raw_file'] and f['public_filing_date']==l['filing_date']
    sec_counts=Counter(); per_filing=defaultdict(set); all_native=defaultdict(list); recovered=defaultdict(list); reverse=defaultdict(set)
    for line in gzip.decompress(z.read('witness/rows.jsonl.gz')).splitlines():
        r=json.loads(line);a=r['accession']
        if a not in datefund:continue
        f=datefund[a]; i=r['ordinal']; assert i not in per_filing[a] and 1<=i<=f['source_position_count'];per_filing[a].add(i)
        for k in ('portfolio_date','public_filing_date','accepted_at','knowledge_date'):assert r[k]==f[k]
        assert r['reporter_id_candidate']==f['reporter_id'] and not r['context_only']
        assert all(r[k] is None for k in ('first_public_disclosure','latest_position_specific_update','effective_date','trade_date'))
        sec_counts['all_march_fund_rows']+=1
        if not r.get('holds'):sec_counts['source_witness_no_hold']+=1
        s=r.get('isin_reported'); c=r.get('cusip_reported')
        for v in r.get('all_reported_isins',[]):
            if isin_valid(v) and cusip_valid(c):reverse[c].add(v)
        if len(r.get('all_reported_isins',[]))>1:
            for v in r['all_reported_isins']:
                if isin_valid(v):all_native[v].append(r)
        if not isin_valid(s) or r.get('all_reported_isins')!=[s]:continue
        all_native[s].append(r)
        if r['isin_attribute_recovery']:
            assert r['cached_isin'] is None
            recovered[s].append(r); sec_counts['recovered_raw_native_isin_rows']+=1
            if not r['holds']:sec_counts['recovered_raw_native_no_hold']+=1
            if economic_witness(r):sec_counts['positive_long_ec_ns_with_recovery']+=1
    assert all(len(per_filing[a])==f['source_position_count'] for a,f in datefund.items())
    assert sec_counts['all_march_fund_rows']==31849 and sec_counts['recovered_raw_native_isin_rows']==30072 and sec_counts['recovered_raw_native_no_hold']==30036
    counts=Counter(); distinct=defaultdict(set); strict_counts=Counter(); touched=set(); witnesses=set(); fi_funds=set(); fi_managers=set(); allfi=set(); ordered=hashlib.sha256(); out_h=hashlib.sha256(); pairs=0; currencies=Counter()
    # Held fund variants identified by R61 are explicitly distinguished.
    variant_funds={'51519','51521','51522'}
    by_variant=Counter(); test_issuers=defaultdict(Counter); known={'US0378331005':'AAPL','US67066G1040':'NVDA','US78409V1044':'SPGI','US49271V1008':'KDP'}
    with out.open('wb') as f:
        for ln in fi.splitlines():
            p=json.loads(ln);pid=p['position_id'];s=p['reported_security_isin']
            assert pid not in allfi and p['portfolio_as_of_date']==DATE and p['artifact_id']==17680581748
            assert isin_valid(s) and p['quantity_basis']=='source_instrument_count_not_verified_shares' and p['market_value_currency']=='SEK' and p['canonical_eligible'] is False
            allfi.add(pid);ordered.update((pid+'\n').encode())
            if s in recovered:st,wi=classify(p,all_native[s],reverse)
            else:st,wi=classify(p,[],reverse)
            counts[st]+=1; distinct[st].add(s)
            if s in known:test_issuers[known[s]][st]+=1
            if p['no_other_raw_fund_same_reported_manager_security']:strict_counts[st]+=1
            if p['reported_fund_id'] in variant_funds:by_variant[st]+=1
            if wi:
                touched.add(s);fi_funds.add(p['reported_fund_id']);fi_managers.add(p['reported_manager_id']);currencies[p['native_currency']]+=1
            # Private scratch pointer only; compact digest in repo receipt. Never copy raw amounts.
            refs=sorted((r['accession'],r['ordinal'],datefund[r['accession']]['source_sha256']) for r in wi)
            witnesses.update((a,i) for a,i,_ in refs);pairs+=len(refs)
            line=j({'fi_position_id':pid,'fi_source_member_sha256':p['source_member_sha256'],'fi_source_row':p['source_row'],'disposition':st,'sec_source_ordinals':refs})
            f.write(line);out_h.update(line)
    assert len(allfi)==16990 and ordered.hexdigest()=='b54a08c1b3f4541071cb32a48e3d7465da990e083c947a74c7217a044eb63c61'
    assert sum(strict_counts.values())==2013 and sum(by_variant.values())==517
    for st in ('isin_multiple_valid_cusips_hold','cusip_multiple_native_isins_hold','multiple_source_isins_hold','no_positive_long_raw_recovery_witness_hold'):counts[st]+=0
    global_isin_multic=sum(len({r['cusip_reported'] for r in g if cusip_valid(r.get('cusip_reported'))})>1 for g in all_native.values())
    global_cusip_multis=sum(len(v)>1 for v in reverse.values())
    return {'schema':'FI-March-SEC-raw-native-ISIN-source-witness-r62','portfolio_date':DATE,'fi_source_attribution':'Finansinspektionen (FI), portfolio 2026-03-31; archive observed 2026-12-23','fi_artifact_id':17680581748,'fi_workflow_run':51375168159,'fi_artifact_sha256':'e66502e7b2782dfe38c6fa80e405cd26ff554c2e5c44c6c4b9a9ca5a95895cf2','fi_r61_commit':'208d86498a631d09533c63877c26e95f0e23bde2','fi_r61_pointer_input_sha256':FI_PIN,'fi_candidates':len(allfi),'sec_raw_replay_matches_package':True,'sec_package_manifest_checks':len(manifest),'sec_receipt_payload_checks':len(receipt['payload_sha256']),'sec_march_fund_filings':len(datefund),'sec_march_counts':dict(sec_counts),'sec_distinct_recovered_native_isins':len(recovered),'sec_native_isin_groups_multiple_valid_cusips':global_isin_multic,'sec_valid_cusip_groups_multiple_native_isins':global_cusip_multis,'test_issuer_candidate_dispositions':{k:dict(test_issuers[k]) for k in ('AAPL','NVDA','SPGI','KDP')},'fi_exclusive_dispositions':dict(counts),'fi_distinct_security_isins_by_disposition':{k:len(v) for k,v in distinct.items()},'fi_strict_subset_by_disposition':dict(strict_counts),'fi_cross_date_literal_variant_hold_subset':dict(by_variant),'fi_witness_currency_rows':dict(currencies),'fi_witness_funds':len(fi_funds),'fi_witness_managers':len(fi_managers),'fi_witness_security_isins':len(touched),'sec_distinct_witness_ordinals':len(witnesses),'nonadditive_pointer_pairs':pairs,'local_only_pointer_digest':out_h.hexdigest(),'local_only_pointer_bytes':out.stat().st_size,'canonical_eligible':0,'canonical_writes':0,'new_source_requests':0,'new_source_rows':0,'scope':'Same date security identification witness only, not canonical issuer/security/fund resolution. FI transferable count is not established shares; SEC EC NS Long shows source category and units, not proof of matching FI share basis. FI value SEK vs SEC USD; no value, holder, manager, class, parent or beneficial ownership summation. FI archive time separate from portfolio date; initial filing and latest position-specific amendment unknown. SEC public filing/acceptance preserved separate from portfolio and position-specific dates, which remain unknown. No trade dates. Any ordinary share classification, cross-date variants, cross-fund overlap, issuer/share-class reconciliation and master admission remain #75. Counts are bounded retained source coverage, not market denominator.'}
def main():
    a=argparse.ArgumentParser();a.add_argument('fi',type=Path);a.add_argument('sec',type=Path);a.add_argument('replay',type=Path);a.add_argument('pointer',type=Path);a.add_argument('receipt',type=Path);x=a.parse_args()
    result=audit(x.fi,x.sec,x.replay,x.pointer);x.receipt.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
if __name__=='__main__':main()
