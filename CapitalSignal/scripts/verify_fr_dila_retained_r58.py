#!/usr/bin/env python3
"""Offline release gate for retained DILA/AMF Open Licence threshold notices.
Usage: python verify_fr_dila_retained_r58.py ZIP_DIRECTORY > receipt.json
No regulator access, identities, or canonical writes. pdftotext is required.
"""
import collections
import datetime as dt
import hashlib
import json
import pathlib
import re
import subprocess
import sys
import unicodedata
import zipfile

PAIRS = [
    (33, "17895427603", "17896060232"),
    (34, "17896894414", "17900811303"),
    (35, "17900597136", "17902667727"),
    (36, "17903316377", "17905038970"),
    (37, "17906010613", "17908422782"),
    (38, "17908422850", "17911330251"),
    (39, "17910378658", "17912479648"),
    (40, "17913780512", "17916335935"),
]
HASH = {
"17895427603":"8bd8d953e61145ad1acc492ae9de7aee2d9d97768489ef943c35a511fd1b5919",
"17896060232":"80e938764ed0e7fcf0e5f91b90264cb448671f3aec297fbc59f4fb3ea858c1d0",
"17896894414":"01f9d21960aab89e727db3f52563a5db2c71eeef6722bfce3c3e047e8f8b56af",
"17900811303":"0c38799a11a591af0da6a1d24b0e8e7c8ddc3e3877a457e95ffe83c5a6a04be7",
"17900597136":"c6eaadeede07fa4a465bba5b036b85dde0a489a3d175c0976fa64f923a5506ac",
"17902667727":"8ad4c8d4462a68d3a038c3b10a2e2b7f288f3f5bd2c8dfe005ee87cbfc15f0d6",
"17903316377":"bc833b9c0218a463eaa2bc2f7fbe58760bd0c5ff2a4b571eabd8a0882ffaff1c",
"17905038970":"aeb561bd13cc17db38c89f385b563d4de07e6db8a36fea6f556a103baf10313d",
"17906010613":"6498c69f58d7463ce8ace769c20c8c30c030e678002f3f9e630c239acdf4cf56",
"17908422782":"803ac714f77cbdd5d2b2d697355976d67a35bb817ca9e7aa2b7cc950df40285a",
"17908422850":"ed352e57bec2a337e8d81fd85d2d71628056df5e1770633e694febb78f8a14b3",
"17911330251":"5e1818e9c7b86711153be8cd198327527e9b6f7c79cff39dfec6688e39686ec4",
"17910378658":"23a873ce96ab6fc1fef9412fa899d309a547f4d55e3d2c887002b54b1a8eac5c",
"17912479648":"1703e550177d3551e7e29486f16a8727fa073a4df77d8224f7ff9db9d7299fb9",
"17913780512":"ea62e49b32002c81ceb8741be7cd39af5fc4e90bfd04f0981f50ab95c642c8c0",
"17916335935":"213883e5fe071001541119f58f8c29519db8b21143a7bfb3f332caf411858c77",
}
NULL_POSITION = ("shares", "voting_rights", "native_currency", "market_value",
    "trade_date", "portfolio_as_of_date", "original_public_filing_date",
    "latest_position_specific_amendment_date", "ultimate_parent_id")
MONTHS = "janvier fevrier mars avril mai juin juillet aout septembre octobre novembre decembre".split()
NUMBERS = ("reported_threshold_share_equivalent_count",
    "reported_threshold_voting_rights_total", "reported_capital_denominator",
    "voting_rights_denominator", "reported_capital_interest_pct", "reported_voting_rights_pct")
def sha(b):
    return hashlib.sha256(b).hexdigest()
def need(x, label):
    if not x: raise ValueError(label)
def norm(s):
    return ''.join(c for c in unicodedata.normalize('NFKD', s.lower()) if not unicodedata.combining(c))
def literal_num(text, value):
    v = str(value)
    if not re.fullmatch(r'\d+(?:[.,]\d+)?', v): return False
    # Exact value; spaces are French thousands separators, not arbitrary digit concatenation.
    whole, sep, fraction = v.replace(',', '.').partition('.')
    groups = [whole[max(0,i-3):i] for i in range(len(whole),0,-3)][::-1]
    pattern = r'[\s.\u00a0\u202f]?'.join(groups)
    if sep: pattern += r'[,.]' + fraction
    if re.search(r'(?<!\d)'+pattern+r'(?!\d)', text): return True
    return False
def literal_date(text,value):
    d=dt.date.fromisoformat(value)
    p=rf'(?<!\d)0?{d.day}(?:er)?\s+{MONTHS[d.month-1]}\s+{d.year}(?!\d)'
    return bool(re.search(p,text) or re.search(rf'(?<!\d)0?{d.day}[/.-]0?{d.month}[/.-]{d.year}(?!\d)',text))
def open_archive(root, aid):
    p=root/(aid+'.zip')
    need(sha(p.read_bytes())==HASH[aid], "archive digest "+aid)
    z=zipfile.ZipFile(p)
    need(z.testzip() is None, "archive CRC "+aid)
    need(len(set(z.namelist()))==len(z.namelist()), "duplicate zip path "+aid)
    return z
def load(z, n):
    return json.loads(z.read(n))
def rows(z,n):
    return [json.loads(x) for x in z.read(n).splitlines() if x.strip()]
def scan(z, aid):
    receipt=load(z,'receipt.json')
    need(not receipt['canonical_merge_performed'],aid+' canonical write')
    raw_index=z.read('index.json')
    need(sha(raw_index)==receipt['index_sha256'],aid+' index digest')
    index=load(z,'index.json')
    need(index['total_count']==receipt['source_category_document_denominator']==1117,aid+" category denominator")
    index_by_id={r['uin_idt_uin']:r for r in index['results']}
    docs={}
    for rr in receipt['results']:
        rid=rr['source_record_id']; h=rr['sha256']
        need(rid not in docs and rid in index_by_id,aid+' duplicate/missing index id')
        raw_name=rid+'-'+h+'.pdf'
        raw=z.read(raw_name)
        need(sha(raw)==h and load(z,rid+'.json')['sha256']==h,aid+' raw mismatch')
        prefix='staged/amf_dila_threshold_notice/'+h+'/'
        m=load(z,prefix+'manifest.json')
        need(sha(z.read(prefix+'manifest.json'))==rr['manifest_sha256'],aid+' manifest digest')
        need(m['source_sha256']==h and m['counts']==rr['counts'] and m['canonical_merge_performed'] is False,aid+' manifest binding')
        need(z.read(prefix+'source.pdf')==raw,aid+' staged/raw mismatch')
        for fn, meta in m['files'].items():
            b=z.read(prefix+fn)
            need(len(b)==meta['bytes'] and sha(b)==meta['sha256'],aid+' file hash/size')
            if fn.endswith('.jsonl'): need(len(rows(z,prefix+fn))==meta['rows'],aid+' file row count')
        ps=rows(z,prefix+'positions.jsonl'); qs=rows(z,prefix+'quarantine.jsonl')
        sds=rows(z,prefix+'source_documents.jsonl'); ss=rows(z,prefix+'securities.jsonl'); es=rows(z,prefix+'entities.jsonl')
        need(m['counts']==dict(positions=len(ps),quarantined=len(qs),source_documents=len(sds),entities=len(es),securities=len(ss)),aid+' independent counts')
        need(len(sds)==1 and all(s['canonical_security_id'] is None for s in ss) and all(e['canonical_entity_id'] is None for e in es),aid+' identity scope')
        sd=sds[0]; idx=index_by_id[rid]
        need(sd['source_record_id']==rid and sd['source_sha256']==h and sd['source_index_sha256']==receipt['index_sha256'],aid+' source joins')
        need(sd['amf_technical_send_at']==idx['uin_dat_amf'] and sd['content_transmitted_at']==idx['informationdeposee_inf_dat_emt'] and sd['raw_market_dissemination_at']==idx['uin_dat_mar'],aid+' timestamp raw metadata')
        need(sd['market_dissemination_at'] is None and sd['original_public_filing_date'] is None and sd['latest_position_specific_amendment_date'] is None and sd['portfolio_as_of_date'] is None,aid+' no invented public/asof date')
        need(sd['coverage_type']=='threshold_disclosure_not_full_portfolio' and 'DILA' in sd['attribution'] and 'Open Licence' in sd['license_status'],aid+' scope/license')
        for p in ps:
            need(all(p[k] is None for k in NULL_POSITION),aid+' invented canonical/date/value')
            need(p['source_document_id']==sd['source_document_id'] and p['aggregation_eligibility'].startswith('withheld_nonadditive_') and p['coverage_type']==sd['coverage_type'],aid+' position provenance/scope')
            need(p['security_id'] in {s['security_id'] for s in ss} and p['holder_observation_id'] in {e['entity_id'] for e in es},aid+' source-only identity pointers')
        docs[rid]=(rr, raw, sd, ps, qs, prefix, m)
    need(len(docs)==11,aid+' bound expected 11')
    return docs
def verify(root):
    all_docs=set(); all_pos=set(); all_hashes=set(); counts=collections.Counter(); batches=[]; pointers=[]
    for batch,orig,eff in PAIRS:
        zo=open_archive(root,orig); ze=open_archive(root,eff)
        a,b=scan(zo,orig),scan(ze,eff)
        need(set(a)==set(b),eff+' same selected record ids')
        need(zo.read('index.json')==ze.read('index.json'),eff+' original index changed')
        new=collections.Counter()
        for rid,d in sorted(b.items()):
            rr,raw,sd,ps,qs,prefix,m=d
            need(a[rid][1]==raw and zo.read(rid+'.json')==ze.read(rid+'.json'),eff+' same immutable raw and metadata')
            need(rid not in all_docs and rr['sha256'] not in all_hashes,eff+' duplicate effective document')
            all_docs.add(rid); all_hashes.add(rr['sha256'])
            new['documents']+=1; new['positions']+=len(ps); new['quarantine_rows']+=len(qs)
            new['whole_held_documents']+=not ps and bool(qs)
            new['partial_held_documents']+=bool(ps) and bool(qs)
            new['original_positions']+=len(a[rid][3]); new['original_quarantine_rows']+=len(a[rid][4])
            new['restated_manifests']+=a[rid][0]['manifest_sha256']!=rr['manifest_sha256']
            txt=norm(subprocess.run(['pdftotext','-layout','-','-'],input=raw,capture_output=True,check=True).stdout.decode('utf8'))
            for p in ps:
                pos=p['position_id']; need(pos not in all_pos,eff+' duplicate position'); all_pos.add(pos)
                fail=[]
                for field in NUMBERS:
                    if p.get(field) is not None and not literal_num(txt,p[field]): fail.append(field)
                for field in ('reported_threshold_position_date','declaration_received_date','amf_notice_document_date'):
                    if p.get(field) and not literal_date(txt,p[field]): fail.append(field)
                isin=p.get('reported_isin')
                if not isin or isin not in txt.upper() or isin!=sd['reported_index_isin']: fail.append('reported_isin')
                holder=' '.join(re.findall(r'\w+',norm(p['reported_holder_name'])))
                plain=' '.join(re.findall(r'\w+',txt))
                if not holder or holder not in plain: fail.append('reported_holder_name')
                new['literal_verified_observations']+=not fail
                new['literal_review_hold_observations']+=bool(fail)
                pointers.append(dict(batch=batch,original_artifact_id=orig,effective_artifact_id=eff,
                    source_record_id=rid,source_sha256=rr['sha256'],manifest_sha256=rr['manifest_sha256'],
                    position_id=pos,source_declaration_ordinal=p['source_declaration_ordinal'],
                    source_document_id=sd['source_document_id'],holder_observation_id=p['holder_observation_id'],
                    security_id=p['security_id'],reported_isin=isin,
                    event_date=p['reported_threshold_position_date'],notification_received_date=p['declaration_received_date'],
                    amf_notice_document_date=p['amf_notice_document_date'],technical_send_at=sd['amf_technical_send_at'],
                    content_transmitted_at=sd['content_transmitted_at'],original_public_filing_date=None,
                    latest_position_specific_amendment_date=None,portfolio_as_of_date=None,trade_date=None,
                    coverage_type=p['coverage_type'],aggregation_eligibility=p['aggregation_eligibility'],
                    reported_threshold_share_equivalent_count=p['reported_threshold_share_equivalent_count'],
                    reported_threshold_voting_rights_total=p['reported_threshold_voting_rights_total'],
                    reported_capital_denominator=p['reported_capital_denominator'],
                    voting_rights_denominator=p['voting_rights_denominator'],
                    reported_capital_interest_pct=p['reported_capital_interest_pct'],
                    reported_voting_rights_pct=p['reported_voting_rights_pct'],
                    native_currency=None,canonical_eligible=False,
                    disposition='document_literal_verified_source_only' if not fail else 'held_independent_literal_review',
                    literal_review_fields=fail))
        counts.update(new)
        batches.append(dict(batch=batch,original_artifact_id=orig,original_zip_sha256=HASH[orig],effective_artifact_id=eff,effective_zip_sha256=HASH[eff],**new))
        zo.close();ze.close()
    need(len(all_docs)==88 and len(all_pos)==counts['positions'], 'bounded disjoint aggregate')
    return dict(schema='international-ownership-stage-v1/evidence-pointer-v1',source='amf_dila_threshold_notice',
        attribution='Direction de l’information légale et administrative (DILA), AMF notice via INFO-FINANCIERE',
        source_dataset_url='https://www.data.gouv.fr/datasets/info-financiere',
        license='DILA INFO-FINANCIERE Open Licence; third-party/privacy and correction duties; no raw PDFs or personal names in this receipt',
        coverage_denominator=1117,denominator_scope='technical transmission category documents in 2026, not unique market holdings',
        boundary='effective batches 33–40 only; batch 41 separately verified R54; 88/445 retained selected docs; no additional acquisition',
        verification_limit='Document-level literal text checks, not proof of correct declaration attribution, fully identified beneficial ownership, or canonical identity; all rows nonadditive and subject to #75 review.',
        canonical_eligible=0,canonical_merge_performed=False,totals=dict(counts),batches=batches,source_observation_pointers=pointers)
if __name__=='__main__':
    print(json.dumps(verify(pathlib.Path(sys.argv[1])),indent=2,ensure_ascii=False,sort_keys=True))
