#!/usr/bin/env python3
"""Source-free overlap candidates across exactly eight retained FCA trust reports.
Verify artifacts and manifest digests, no acquisition, no DB mutation, no
canonical resolution/aggregation. Input directory contains named artifact ZIPs."""
import argparse, collections, hashlib, json, pathlib, unicodedata, zipfile
INPUTS=json.loads('''[{"id":17746600371,"sha256":"28a2f88fb6f19368306c514ba97b58a2319e7772bd52afe61eee1ca6cfa17307","head_sha":"f2b3d52766445ebca63ded1535a6f23a03be90ee","run_id":51532351822,"manifest_sha256":"9c090f6dceefd9bae3a92f5473e922940ea1713038aa3cfec6012f2477c19e7f","positions":73},{"id":17749509569,"sha256":"ce85e8372f3ab651906245438a97bffe9b1f93f4169273695fa305d771aeaa84","head_sha":"b909037df22759bd80bcf72a2d2e1052a6919d10","run_id":51541882806,"manifest_sha256":"0d55d00c5ee81f4b2e7215a2a3172de44c02ad1befd6a2fff2cb21f96883749d","positions":70},{"id":17753663631,"sha256":"176b50b0f74957dcb3ee283d09285aa1ae8154c04c2c47efb53517b6016af03d","head_sha":"92de9e89db82f156dd983ace5893a06abea9147a","run_id":51551387673,"manifest_sha256":"b82c725d9a8dbecb260b4f516de5e8f90a68b67e8dc9abac6c5606e72e95fbe2","positions":61},{"id":17762755498,"sha256":"b340e07471c2c88ce4dc6e3968fb433613a2868808301e77fd846deed8dca07d","head_sha":"3923bafcff325fd0f807eb944878ab5a0e08df7d","run_id":51571609060,"manifest_sha256":"dd4ef7c8934dba17b6fa1afa3039f153b0d6a630031d04e05f6d2609c63a0949","positions":55},{"id":17769478874,"sha256":"1cc6e5068957fe710b96aeb95e045e2c457a9c665a4d05e9a8533b3a281eb12a","head_sha":"e75fb2fb2a8635bcd9c2130b7c7268b38e3ce7f7","run_id":51589990518,"manifest_sha256":"a6ab7f5a45f34fd0f109d1dc5fbd9194f720f2a115e507158df62778bb8ede64","positions":27},{"id":17774910527,"sha256":"156210c4c602a3bbe1ecee063270783476e40c28fad150fd842f0615ab42a924","head_sha":"f8f1916275cb50ac550b70a16ea5f3c0519c71ab","run_id":51601141393,"manifest_sha256":"3196e3c26f845d7d085a4ef4cc52defe3695692a2bbea63e4ee8458f15215eb1","positions":56},{"id":17778846332,"sha256":"919b8fb48ae9c2188295bbe15e429db4e4060b376ee79331bd4efa8f55212a68","head_sha":"35c3cc58e49e48c030b9672c86494d82cac56c53","run_id":51611563301,"manifest_sha256":"d00631d615c59c4d0a6516e22357e6419b6937c5adfa0b48d0bc88cef88b1522","positions":66},{"id":17782481657,"sha256":"3a577e9b15c6486c9daf33ed8a95442e13335b61defcc5193c7e4ebe554e60e6","head_sha":"650380f9e16db6b9d08187933f6489a1d9533dee","run_id":51619972592,"manifest_sha256":"bb6b549c68f046d6544795053056438fdb38dcb39fda952a4943de2115d11518","positions":70}]''')
def digest(x):return hashlib.sha256(x).hexdigest()
def norm(v):return ' '.join(unicodedata.normalize('NFKC',v or '').casefold().split())
def holder(p):return (p['reported_holder_name'],p.get('reported_portfolio_scope') or '')
def groups(rows,key):
    d=collections.defaultdict(list)
    for x in rows:d[key(x)].append(x)
    return d
def facts(p):
    return {k:p.get(k) for k in ('position_id','source_record_id','reported_holder_name','reported_portfolio_scope','portfolio_as_of_date','reported_security_name','reported_security_scope','reported_instrument_group','reported_security_label','reported_share_class','reported_isin','reported_ticker','reported_exchange_identifier','reported_same_manager_footnote','reported_valuation_currency','reported_value_gbp_thousands','reported_equity_exposure_gbp_thousands','reported_pct_investee_company','reported_pct_gross_assets','pct_portfolio','pct_net_assets','reported_pct_total_assets')}
def audit(root):
    rows=[];sources=[];manifest_checks=payload_checks=0
    for expected in INPUTS:
        path=root/(str(expected['id'])+'.zip');raw=path.read_bytes()
        assert digest(raw)==expected['sha256'],path
        with zipfile.ZipFile(path) as z:
            names=z.namelist();assert len(set(names))==len(names) and z.testzip() is None
            paths=[p for p in names if p.endswith('/manifest.json')];assert len(paths)==1
            mpath=paths[0];prefix=mpath.rsplit('/',1)[0]+'/'
            mb=z.read(mpath);assert digest(mb)==expected['manifest_sha256'];m=json.loads(mb);manifest_checks+=1
            for name,recd in m['files'].items():
                b=z.read(prefix+name);assert digest(b)==recd['sha256'] and len(b)==recd['bytes']
                if name.endswith('.jsonl') and 'rows' in recd:assert len(b.splitlines())==recd['rows']
                payload_checks+=1
            p=[json.loads(l) for l in z.read(prefix+'positions.jsonl').splitlines()]
            q=[json.loads(l) for l in z.read(prefix+'quarantine.jsonl').splitlines()]
            docs=[json.loads(l) for l in z.read(prefix+'source_documents.jsonl').splitlines()]
            assert len(docs)==1 and len(p)==len(q)==expected['positions']==m['counts']['positions']==m['counts']['quarantined']
            assert {x['position_id'] for x in p}=={x['position_id'] for x in q}
            assert all(x.get('aggregation_eligibility','').startswith('withheld') and x.get('ultimate_parent_id') is None and x.get('shares') is None and x.get('trade_date') is None and x.get('latest_position_specific_amendment_date') is None for x in p)
            sources.append(dict(expected,source_record_id=docs[0]['source_record_id'],source_document_publication_date=docs[0].get('source_document_publication_date'),portfolio_as_of_date=docs[0].get('portfolio_as_of_date'),source_payload_sha256=m['files']['source.json']['sha256'],reported_holder_scopes=sorted([list(y) for y in set(holder(x) for x in p)])))
            rows.extend(p)
    assert len(rows)==len({p['position_id'] for p in rows})==478
    same_scope={k:v for k,v in groups(rows,lambda x:(holder(x),x['portfolio_as_of_date'],norm(x['reported_security_name']))).items() if len(v)>1}
    same_date={k:v for k,v in groups(rows,lambda x:(x['portfolio_as_of_date'],norm(x['reported_security_name']))).items() if len({holder(x) for x in v})>1}
    cross={k:v for k,v in groups(rows,lambda x:norm(x['reported_security_name'])).items() if len({holder(x) for x in v})>1}
    same_manager=[facts(x) for x in rows if x.get('reported_same_manager_footnote') is True]
    alias=[facts(x) for x in rows if norm(x['reported_security_name']) in ('nb private equity partners','neuberger private equity partners (previously nb private equity partners)')]
    assert len(same_scope)==0 and len(same_date)==7 and len(cross)==50 and len(same_manager)==3 and len(alias)==2
    return dict(schema_version=1,source_only=True,canonical_merge_performed=False,source_gets=0,artifact_downloads=len(INPUTS),sources=sources,manifest_checks=manifest_checks,payload_checks=payload_checks,
        observation_count=len(rows),unique_position_ids=len(set(x['position_id'] for x in rows)),portfolio_scope_count=len(set(holder(x) for x in rows)),distinct_as_of_dates=len(set(x['portfolio_as_of_date'] for x in rows)),source_asof_counts=dict(sorted(collections.Counter(x['portfolio_as_of_date'] for x in rows).items())),
        source_publication_date_missing_count=sum(x.get('source_document_publication_date') is None for x in rows),reported_isin_count=sum(bool(x.get('reported_isin')) for x in rows),reported_ticker_count=sum(bool(x.get('reported_ticker')) for x in rows),
        reported_share_class_count=sum(bool(x.get('reported_share_class')) for x in rows),reported_native_currency_counts=dict(collections.Counter(x.get('native_currency') or 'unknown' for x in rows)),
        held_all=len(rows),canonical_eligible=0,same_scope_date_name_duplicate_groups=len(same_scope),
        cross_scope_same_date_name_groups=len(same_date),cross_scope_same_date_rows=sum(map(len,same_date.values())),
        cross_scope_name_groups=len(cross),cross_scope_name_rows=sum(map(len,cross.values())),cross_scope_different_date_name_groups=sum(len({x['portfolio_as_of_date'] for x in v})>1 for v in cross.values()),
        cross_scope_same_date_candidates=[dict(portfolio_date=k[0],normalized_name=k[1],rows=[facts(x) for x in v]) for k,v in sorted(same_date.items())],
        cross_scope_name_only_candidates=[dict(normalized_name=k,dates=sorted({x['portfolio_as_of_date'] for x in v}),rows=[{j:x.get(j) for j in ('position_id','source_record_id','reported_holder_name','reported_portfolio_scope','portfolio_as_of_date','reported_security_name','reported_security_scope','reported_instrument_group')} for x in v]) for k,v in sorted(cross.items())],
        explicit_previous_name_candidate=dict(candidates=alias,disposition='reported predecessor label candidate only; preserve two CT fund portfolio scopes and source positions; no inferred canonical issuer/security class'),
        reported_same_manager_footnote_observations=same_manager,
        guardrails=['name equality is only a candidate: no exact ISIN or class validation, no inferred parent or beneficial owner','same-date CT Growth and Income portfolio observations remain separate, not one position and not a parent holding','different source dates or scope weights/exposures never sum into current holdings','same manager footnote is a source fact, not legal control or parent mapping','fund of funds not holdings lookthrough; AJOT equity exposure not direct-equity valuation; bond rows not equity','all source bundle positions remain quarantined until #75 verified #53 identities and class/fund/parent/date reconciliation'])
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('artifacts',type=pathlib.Path);p.add_argument('output',type=pathlib.Path);a=p.parse_args()
    value=audit(a.artifacts);a.output.write_text(json.dumps(value,indent=2,sort_keys=True,ensure_ascii=False)+'\n')
