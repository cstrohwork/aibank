#!/usr/bin/env python3
"""Offline, source-only comparison of MBH factual artifacts; no canonical IDs or positions.

Accept exact pinned ZIPs; validate all manifest files, hold duplicate/candidate
names, separate reporting dates, only review capital against same-date holdings.
"""
import argparse, hashlib, json, zipfile
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from collections import defaultdict
EXPECTED={
 'monthly':(17711092005,'620c20592bfdee2a0e472efde70cbcd1c2915cceedf9181902214622ba64d4f7'),
 'quarterly':(17785389053,'2db2ae8b0f3ed88c728834472cd4796cb8d83c3578c39c1d1166a3db7db72657'),
}
def sha(b):return hashlib.sha256(b).hexdigest()
def pct(n,d):return format((Decimal(n)*100/Decimal(d)).quantize(Decimal('.01'),rounding=ROUND_HALF_UP),'f')
def load_zip(path,expected):
    assert sha(path.read_bytes())==expected
    out=[];checks=0
    with zipfile.ZipFile(path) as z:
        assert z.testzip() is None
        for n in z.namelist():
            if not n.startswith('staged/') or not n.endswith('/manifest.json'):continue
            d=n.rsplit('/',1)[0]+'/'
            raw=z.read(n);m=json.loads(raw);assert not m['canonical_merge_performed']
            for f,x in m['files'].items():
                b=z.read(d+f);assert sha(b)==x['sha256'] and len(b)==x['bytes']
                if x['rows'] is not None:assert len(b.splitlines())==x['rows']
                checks+=1
            f=json.loads(z.read(d+'source.json'))
            out.append(dict(source=m['source'],record=f,manifest_sha256=sha(raw),positions=[json.loads(l) for l in z.read(d+'positions.jsonl').splitlines()]))
    return out,checks
def reconcile(monthly,quarterly,new,artifact_id,new_sha):
    m,c1=load_zip(monthly,EXPECTED['monthly'][1]);q,c2=load_zip(quarterly,EXPECTED['quarterly'][1]);r,c3=load_zip(new,new_sha)
    old=m+q;annual=[x for x in r if x['source']=='mnb_mbh_annual_issuer_ownership'];capital=[x for x in r if x['source']=='mnb_mbh_issuer_capital_denominator']
    pairs=[];alias=[];vintages=[];ratios=[]
    dec=next(x for x in m if x['record']['portfolio_as_of_date']=='2025-12-31')
    for a in annual:
        f=a['record'];rows=f['facts']['reported_rows'];assert f['actual_as_of_date']==dec['record']['portfolio_as_of_date']
        prior={x['reported_holder_name']:x for x in dec['record']['reported_rows']}
        for x in rows:
            name=x['reported_holder_name'];oldrow=prior.get(name)
            if oldrow:
                match=all(x[k]==oldrow[k] for k in ('reported_ownership_pct','reported_voting_pct'))
                pairs.append(dict(annual_record_id=f['record_id'],monthly_record_id=dec['record']['record_id'],date=f['actual_as_of_date'],reported_name=name,equal_printed_percent_tuple=match,shares_annual_only=x['reported_shares'],canonical_identity_verified=False,nonadditive=True))
            else:
                oldrow=prior.get('MBH Bank Munkavállalói Résztulajdonosi Program Szervezet')
                if name=='MBH Bank MRP Szervezet' and oldrow:
                    alias.append(dict(annual_record_id=f['record_id'],monthly_record_id=dec['record']['record_id'],source_label=name,candidate_label=oldrow['reported_holder_name'],date=f['actual_as_of_date'],equal_printed_percent_tuple=all(x[k]==oldrow[k] for k in ('reported_ownership_pct','reported_voting_pct')),canonical_identity_verified=False,nonadditive=True))
        ff=f['facts']['free_float_aggregate'];oldff=dec['record']['free_float_aggregate']
        vintages.append(dict(record_id=f['record_id'],source_publication_date=f['source_document_publication_date'],same_asof_monthly_free_float_percent_match=all(ff[k]==oldff[k] for k in ('reported_ownership_pct','reported_voting_pct')),publish_date_not_position_amendment=True))
    lineage=None
    if len(annual)==2:
        a,b=annual
        lineage=dict(record_ids=[a['record']['record_id'],b['record']['record_id']],same_pdf_sha256=a['record']['raw_pdf_sha256']==b['record']['raw_pdf_sha256'],same_reported_factual_extract=a['record']['facts']==b['record']['facts'],position_specific_amendment_date=None,not_additive=True)
    for c in capital:
        f=c['record'];v=f['facts'];asof=f['actual_as_of_date']
        for x in q:
            z=x['record']
            if z['portfolio_as_of_date']!=asof or not x['source'].startswith('mnb_mbh_quarterly'):continue
            n=v['reported_issued_shares'];gross=v['reported_total_voting_rights'];co=v['reported_company_treasury_shares'];subs=v['reported_subsidiary_treasury_shares']
            rows=z['reported_rows'];assert len(rows)==7
            for row in rows:
                val=row['reported_shares'];p=row['reported_ownership_pct'];w=row['reported_voting_pct']
                ratios.append(dict(capital_record_id=f['record_id'],quarterly_record_id=z['record_id'],date=asof,reported_name=row['reported_holder_name'],reported_shares=val,issued_shares_reference=n,printed_ownership_pct=p,recomputed_ownership_pct=pct(val,n),ownership_ratio_matches=pct(val,n)==p,printed_voting_pct=w,vote_using_issuer_only_treasury_exclusion=pct(val,gross-co),vote_using_all_treasury_exclusion=pct(val,gross-co-subs),both_candidate_vote_bases_match=pct(val,gross-co)==pct(val,gross-co-subs)==w,net_voting_basis_verified=None,canonical_security_class_verified=False,nonadditive=True))
    return dict(schema='mbh-source-version-overlap-r38-v1',artifacts=[{'artifact_id':EXPECTED['monthly'][0],'sha256':EXPECTED['monthly'][1]},{'artifact_id':EXPECTED['quarterly'][0],'sha256':EXPECTED['quarterly'][1]},{'artifact_id':artifact_id,'sha256':new_sha}],manifest_count=len(old+r),manifest_payload_hash_checks=c1+c2+c3,annual_version_lineage=lineage,annual_same_date_literal_reported_name_pairs=pairs,annual_same_date_employee_scheme_alias_candidates=alias,annual_free_float_same_date_reviews=vintages,june_capital_ratio_checks=ratios,capital_dates=[x['record']['actual_as_of_date'] for x in capital],same_date_only=True,marketwide_denominator=None,canonical_eligible=0,canonical_merge_performed=False,trade_date_inferred=False,limitations='No identity resolution, legal vs beneficial inference, actual net vote denominator, position-specific update or monthly backfill. Distinct report document vintages, not additive; annual nominal HUF is not market value.')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('monthly',type=Path);p.add_argument('quarterly',type=Path);p.add_argument('new',type=Path);p.add_argument('artifact_id',type=int);p.add_argument('new_sha');p.add_argument('output',type=Path);a=p.parse_args()
    x=reconcile(a.monthly,a.quarterly,a.new,a.artifact_id,a.new_sha)
    a.output.write_text(json.dumps(x,indent=2,sort_keys=True,ensure_ascii=False)+'\n')
