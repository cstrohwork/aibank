#!/usr/bin/env python3
"""Source-free audit of exact BLF normalized envelopes. Never resolve identity,
merge share classes or weights, or interpret rank absence as zero/trade."""
from __future__ import annotations
import argparse, collections, hashlib, json, pathlib, re, unicodedata
from decimal import Decimal
def digest(b):
    return hashlib.sha256(b).hexdigest()
def normalize(v):
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC',v))
def grouped(rows, fn):
    g=collections.defaultdict(list)
    for r in rows:g[fn(r)].append(r)
    return dict(sorted(g.items()))
def summaries(groups,predicate):
    subset=[(k,v) for k,v in groups.items() if predicate(v)]
    ids={r['position_id'] for _,v in subset for r in v}
    return {'groups':len(subset),'unique_observation_ids':len(ids),'member_counts':sum(len(v) for _,v in subset),
            'members':[{'key':list(k),'positions':[r['position_id'] for r in v],'scope_count':len(set(r['portfolio_scope'] for r in v)),
             'holder_count':len(set(r['reported_holder_name'] for r in v)),'date_count':len(set(r['portfolio_as_of_date'] for r in v))} for k,v in subset]}
def audit(indexpath, root):
    idx=json.loads(indexpath.read_text())
    rows=[]; sources=[]; normalized_payloads=0
    for item in idx:
        p=root/item['local_file']; raw=p.read_bytes()
        assert (digest(raw),len(raw))==(item['sha256'],item['bytes'])
        envelope=json.loads(raw); files=envelope['staged_files_utf8_exact']; man=json.loads(files['manifest.json'])
        assert not envelope['canonical_merge_performed'] and envelope['canonical_eligible_rows']==0
        assert set(files)==set(man['files'])-{'source.pdf'}|{'manifest.json'}
        assert man['source_sha256']==envelope['raw_pdf_sha256'] and man['files']['source.pdf']['sha256']==envelope['raw_pdf_sha256']
        assert man['files']['source.pdf']['bytes']==envelope['raw_pdf_bytes']
        for k,v in files.items():
            if k=='manifest.json':continue
            h=man['files'][k]
            assert digest(v.encode())==h['sha256'] and len(v.encode())==h['bytes'] and len(v.splitlines())==h['rows']
            normalized_payloads+=1
        src=[json.loads(x) for x in files['source_documents.jsonl'].splitlines()]
        pos=[json.loads(x) for x in files['positions.jsonl'].splitlines()]
        hold=[json.loads(x) for x in files['quarantine.jsonl'].splitlines()]
        assert len(src)==1 and len(pos)==len(hold)==man['counts']['positions']
        assert len({r['position_id'] for r in pos})==len(pos) and {r['position_id'] for r in hold}=={r['position_id'] for r in pos}
        for r in pos:
            assert r['source_document_id']==src[0]['source_document_id']
            for f in ('reported_isin','reported_ticker','reported_share_class','original_public_filing_date','latest_position_specific_amendment_date','native_currency','shares','market_value','reported_holding_pct','trade_date','ultimate_parent_id'):
                assert r[f] is None
        gp=grouped(pos,lambda r:(r['portfolio_as_of_date'],r['reported_holder_name'],r['portfolio_scope']))
        for k,v in gp.items():
            assert sorted(r['source_rank'] for r in v)==list(range(1,11))
            assert len(set(normalize(r['reported_security_name']) for r in v))==10
            assert 0<sum(Decimal(r['reported_asset_class_weight_pct']) for r in v)<=100
        sources.append({**{k:item[k] for k in ('url','blob_sha','sha256','bytes')},'source_document_id':src[0]['source_document_id'],'source_record_id':src[0]['source_record_id'],'source_sha256':src[0]['source_sha256'],'manifest_sha256':digest(files['manifest.json'].encode()),'positions':len(pos),'portfolio_as_of_date':src[0]['portfolio_as_of_date'],'scopes':len(gp)})
        rows.extend(pos)
    assert len(rows)==len({r['position_id'] for r in rows})==480
    assert len(sources)==len({s['source_document_id'] for s in sources})==12
    def name(r):return normalize(r['reported_security_name'])
    h=grouped(rows,lambda r:(r['portfolio_as_of_date'],r['reported_holder_name'],name(r)))
    crossscope=summaries(h,lambda v:len({r['portfolio_scope'] for r in v})>1)
    dates=grouped(rows,lambda r:(r['portfolio_as_of_date'],name(r)))
    crossholder=summaries(dates,lambda v:len({r['reported_holder_name'] for r in v})>1)
    scope=grouped(rows,lambda r:(r['portfolio_as_of_date'],r['reported_holder_name'],r['portfolio_scope'],name(r)))
    samegrain=summaries(scope,lambda v:len(v)>1)
    temporal=grouped(rows,lambda r:(r['reported_holder_name'],r['portfolio_scope'],name(r)))
    multivintage=summaries(temporal,lambda v:len({r['portfolio_as_of_date'] for r in v})>1)
    counts=collections.Counter(r['portfolio_as_of_date'] for r in rows)
    assert sorted(counts.values())==[120,120,120,120]
    gs=grouped(rows,lambda r:(r['portfolio_as_of_date'],r['reported_holder_name'],r['portfolio_scope']))
    assert len(gs)==48 and all(len(v)==10 for v in gs.values())
    # A changed rank list or reported weight cannot prove shares or transactions;
    # retain only source-name candidate group membership.
    return {'schema_version':'international-source-overlap-audit-v1','run':'r35','as_of':'2026-12-24','source':'tw_blf_ranked_domestic_equity','source_requests':0,'source_observations':480,'quarantine_entries':480,'canonical_eligible':0,'canonical_merge_performed':False,'source_documents':12,'normalized_payload_digest_checks':normalized_payloads,'ranked_scope_tables':48,'portfolio_dates':dict(sorted(counts.items())),'marketwide_ownership_denominator':None,'grouping_basis':'NFKC whitespace compact reported name only; never canonical identity. Same-date across scopes/holders and temporal membership nonadditive. Groups overlap with each other. Missing ranks not zero or trades. Shares, asset value, class/ISIN/parent unavailable. PSPF separate not included. Original raw hashes retained per manifest; audit verified normalized bytes, not re-fetch.',
            'envelopes':sources,'same_holder_date_cross_scope_candidates':crossscope,'same_date_cross_holder_candidates':crossholder,'same_holder_date_scope_repeated_name_candidates':samegrain,'same_holder_scope_multi_date_candidates':multivintage}
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('index',type=pathlib.Path);a.add_argument('root',type=pathlib.Path);a.add_argument('output',type=pathlib.Path);args=a.parse_args()
    out=audit(args.index,args.root);args.output.write_text(json.dumps(out,sort_keys=True,ensure_ascii=False,indent=2)+'\n')
