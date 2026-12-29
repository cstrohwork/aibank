"""Offline 13F only. Exact same-filing-day pair evidence, never admission.
Run with INPUT OUTPUT [--ledger archive_state.json.gz --parquet ownership-firm.parquet].
Both optional files together reverify the full population and absence checks.
"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal
import gzip
import json
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET

import prepare_ownership_current_september_firm_scope11 as strict
import prepare_ownership_march_raw_witness as raw

b = strict.b
need = b.need
SOURCE = '03f82e144ff10c358764a511f0d153c3a6beb17b'
PERIOD = '2026-09-30'
LEDGER = 'bbc1c358cb5a8eff1134f94fbdde7ec7e623db6f369dc60879d93d2b5202a40b'
PARQUET = '065f32b3bd0aced51b11addd890cd7b08afd7789a814f6b605270a7098ee6714'
SCREEN = '354cc5daf5f8dd1d32999b82f549985010a27e0c87ffa84a870e39f0092085b6'
NORMS = 'e54f1144fd745e678a431653190671b48d48fb2dfccfae1838cb0d6caf003ba9'
ROLES = '54a1063f7ff199fbf190708880b89f7e177966e3baf23dc727a81701035d35ff'


def universe(ledger, screen, cohort, parquet):
    import pyarrow.parquet as pq
    need(b.file_sha(ledger) == LEDGER and b.file_sha(parquet) == PARQUET, 'population_pin')
    groups = defaultdict(list)
    with gzip.open(ledger) as f:
        for e in json.load(f).values():
            if e.get('form', '').startswith('13F') and e['filing_date'] >= PERIOD:
                groups[e['cik']].append(e)
    pairs = {}
    for cik, entries in groups.items():
        t = [e for e in entries if e['filing_date'] > PERIOD and e.get('normalized_files')
             and e['form'] in ('13F-HR', '13F-HR/A')]
        if len(t) == 2 and t[0]['form'] != t[1]['form'] and t[0]['filing_date'] == t[1]['filing_date']:
            pairs[cik] = t
    need(pairs == screen and all(groups[k] == pairs[k] for k in cohort), 'lineage_screen')
    acc = {e['accession'] for k in cohort for e in pairs[k]}
    reporters = {'cik:' + k for k in cohort}
    src = pq.ParquetFile(parquet)
    need(src.metadata.num_rows == 3435920, 'comparator_count')
    import pyarrow.compute as pc
    import pyarrow as pa
    for batch in src.iter_batches(columns=['lane','report_period','accession','reporter_id']):
        lane, period, a, r = batch.columns
        need(all(c.null_count == 0 for c in batch.columns)
             and pc.all(pc.equal(lane,'firm')).as_py() and pc.all(pc.equal(period,PERIOD)).as_py(),
             'comparator_domain')
        need(not pc.any(pc.is_in(a,value_set=pa.array(sorted(acc)))).as_py()
             and not pc.any(pc.is_in(r,value_set=pa.array(sorted(reporters)))).as_py(), 'already_projected')


def read_filing(root, entry, data):
    a = entry['accession']
    compressed = (root/'raw'/(a+'.txt.gz')).read_bytes()
    need(len(compressed) == entry['archive_bytes'], 'compressed_length')
    body = gzip.decompress(compressed)
    strict.p50.check_header_filer(body, entry['cik'])
    m, nodes = raw.originals(body, entry)
    doc = b.parse(gzip.decompress(data))
    need(m['family'] == 'firm' and m['portfolio_date'] == PERIOD
         and m['reporter_id'] == 'cik:'+entry['cik']
         and len(nodes) == len(doc['holdings'])
         and m['amendment_type'] == doc.get('amendment_type',''), 'source_metadata')
    # A clock witness survives a structural rejection. No failed filing
    # contributes a row to the review candidates, even via its counterpart.
    m.update(normalized_git_blob=b.git(data), normalized_sha256=b.sha(data),
             compressed_member_sha256=b.sha(compressed), source_position_count=len(nodes),
             canonical_eligible=False)
    try:
        with patch.multiple(b, SHARD=entry['release_asset_sha256'],
                            originals=strict.strict_originals_scoped, apply_holds=strict.p82.scoped_holds):
            meta, rows, _ = b.make_filing(entry,body,compressed,data,b.git(data))
        return meta, rows, []
    except ValueError as err:
        reason = str(err)
        need(reason in {'cover_count_value','manager_scalar_cik','unresolved_other_manager_reference',
                        'strict_xml_reporttype_literal'}, 'unexpected_rejection:'+reason)
        m['structural_rejection'] = reason
        rows = [dict(accession=a,ordinal=i,raw_source_ordinal_xml_sha256=b.sha(ET.tostring(n,encoding='utf-8')),
                     normalized_ordinal_sha256=b.sha(b.canonical(h)),holds=[reason],canonical_eligible=False)
                for i,(n,h) in enumerate(zip(nodes,doc['holdings']),1)]
        return m, rows, [reason]


def order(old, new):
    need(old['form']=='13F-HR' and new['form']=='13F-HR/A'
         and old['reporter_id']==new['reporter_id'] and old['reporter_id'].startswith('cik:')
         and old['portfolio_date']==new['portfolio_date']==PERIOD
         and old['public_filing_date']==new['public_filing_date']
         and not old['amendment_number'] and new['amendment_number']=='1'
         and new['amendment_type'] in ('RESTATEMENT','NEW HOLDINGS'), 'pair_identity')
    x,y = (datetime.fromisoformat(m['accepted_at']) for m in (old,new))
    need(x.tzinfo and y.tzinfo and x<y and y.date().isoformat()<=new['public_filing_date'], 'acceptance_order')
    return int((y-x).total_seconds())


def event(left, right, kind, incomplete):
    lines = left+right
    if len(left)>1 or len(right)>1 or any(r['holds'] or not r.get('security_id_candidate') for r in lines):
        return 'hold_identity'
    if any(r.get('other_managers') or r['investment_discretion']!='SOLE' or r['quantity_unit']!='SH' or r['put_call']
           or Decimal(r['quantity'])<=0 or Decimal(r['value_usd'])<=0 or not r['class'] for r in lines):
        return 'hold_instrument_or_role'
    if not left or not right:
        if incomplete:
            return 'hold_incomplete_scope'
        if not left:
            return 'new'
        return 'retained_original' if kind=='NEW HOLDINGS' else 'removed'
    if kind=='NEW HOLDINGS':
        return 'hold_additive_overlap'
    p,q = left[0],right[0]
    if any(p[k]!=q[k] for k in ('issuer','class','investment_discretion','voting_authority_reported')):
        return 'hold_attributes'
    return 'unchanged' if all(Decimal(p[k])==Decimal(q[k]) for k in ('quantity','value_usd')) else 'amended'


def build(root, out, ledger=None, parquet=None):
    need(not out.exists(),'immutable_output')
    need(b.git(Path(strict.__file__).read_bytes())=='a2fe55ca0a12f39f5d06d6eef26ebca8fd8910e6','strict_parser_pin')
    need(b.file_sha(root/'screen.json')==SCREEN and b.file_sha(root/'roles.json')==ROLES,'screen_pin')
    screen = json.loads((root/'screen.json').read_bytes())
    roles = {x['accession'] for x in json.loads((root/'roles.json').read_bytes())['filings']}
    pins = {p.name:b.file_sha(p) for p in (root/'norm').glob('*.json.gz')}
    need(len(pins)==66 and b.sha(json.dumps(pins,sort_keys=True).encode())==NORMS,'normalized_pin')
    screened, cohort = [], {}
    for cik, entries in sorted(screen.items()):
        selected = []
        for e in sorted(entries,key=lambda x:x['form']):
            a = e['accession']
            data = (root/'norm'/(a+'.json.gz')).read_bytes()
            doc = b.parse(gzip.decompress(data))
            need(e['status']=='archived' and e['normalized_files']==['history/normalized/13f/'+a+'.json.gz']
                 and e['cik']==doc['manager_cik']==cik and all(doc[k]==e[k] for k in
                 ('accession','form','filing_date','source','cik')), 'normalized_identity')
            screened.append(dict(accession=a,cik=cik,period=doc['report_date'],normalized_blob=b.git(data),
                                 normalized_sha256=b.sha(data),count=len(doc['holdings'])))
            if doc['report_date']==PERIOD:
                selected.append((e,data))
        for item in screened[-2:]:
            item['scope']='pair' if len(selected)==2 else 'outside_same_period_pair'
        if len(selected)==2:
            cohort[cik]=selected
    need(len(cohort)==17 and bool(ledger)==bool(parquet),'cohort')
    if ledger:
        universe(ledger,screen,cohort,parquet)
    files, pairs, source, candidates, rejected = [], [], [], [], []
    for cik, entries in cohort.items():
        (p,left,h1),(q,right,h2) = [read_filing(root,e,data) for e,data in entries]
        files.extend([p,q])
        seconds = order(p,q)
        reasons = set(h1+h2)
        if {p['accession'],q['accession']} & roles:
            reasons.add('reviewed_manager_role')
        pairs.append(dict(reporter=p['reporter_id'],original=p['accession'],revision=q['accession'],
                          kind=q['amendment_type'],seconds_between_acceptances=seconds,
                          pair_holds=sorted(reasons),canonical_eligible=False))
        idx = defaultdict(lambda:[[],[]])
        for side,rows in enumerate([left,right]):
            for r in rows:
                idx[r.get('security_id_candidate')][side].append(r)
        for key,(before,after) in idx.items():
            status = 'hold_pair' if reasons else event(before,after,q['amendment_type'],None in idx)
            for r in before+after:
                original = r['accession']==p['accession']
                current = not original or status=='retained_original'
                valid = not status.startswith('hold_')
                record = dict(r,review_event=status,pair_holds=sorted(reasons),
                              disposition='held' if not valid else 'source_witness_candidate',
                              reporter_id_candidate=p['reporter_id'], portfolio_date=PERIOD,
                              accepted_at=(p if original else q)['accepted_at'],
                              source_url=(p if original else q)['source_uri'],
                              public_filing_date=p['public_filing_date'],
                              original_accession=p['accession'],revision_accession=q['accession'],
                              source_stage='original' if original else q['amendment_type'],
                              first_public_disclosure_candidate=p['public_filing_date'] if valid else None,
                              latest_position_update_candidate=q['public_filing_date']
                              if valid and ((not original and status in ('new','amended')) or status=='removed') else None,
                              effective_date=None,trade_date=None,canonical_eligible=False,
                              review_disposition=status if not valid else 'current_review' if current else 'prior_only')
                source.append(record)
                if valid and current:
                    candidates.append(record)
                elif not valid:
                    rejected.append(record)
    need(len(source)==sum(m['source_position_count'] for m in files)
         ==len({(r['accession'],r['ordinal']) for r in source}), 'ordinal_balance')
    def issuer(r):
        return r['security_id_candidate'],r['reporter_id_candidate'],r['accession'],r['ordinal']
    def reporter(r):
        s,k,a,i=issuer(r)
        return k,s,a,i
    by_security = sorted(candidates,key=issuer)
    by_reporter = sorted(candidates,key=reporter)
    need(sorted(by_reporter,key=issuer)==by_security,'reciprocal')
    out.mkdir()
    hashes={}
    for name,rows in [('screen',screened),('filings',files),('pairs',pairs),('source',source),
                      ('rejections',rejected),('by_security',by_security),('by_reporter',by_reporter)]:
        path=out/(name+'.jsonl.gz')
        path.write_bytes(gzip.compress(b''.join(raw.enc(r) for r in rows),mtime=0))
        hashes[path.name]=b.file_sha(path)
    receipt=dict(main=SOURCE,ledger_sha256=LEDGER,firm_parquet_sha256=PARQUET,screen_sha256=SCREEN,
                 normalized_digest=NORMS,role_digest=ROLES,period=PERIOD,domain='firm',
                 population_scan=bool(ledger),incumbent_pair_positions=0 if ledger else None,
                 screened=len(screened),pairs=len(pairs),filings=len(files),raw_ordinals=len(source),
                 structurally_rejected=Counter(m['structural_rejection'] for m in files if 'structural_rejection' in m),
                 pairs_on_hold=sum(bool(p['pair_holds']) for p in pairs),
                 dispositions=Counter(r['review_disposition'] for r in source),
                 candidates=Counter(r['review_event'] for r in candidates),
                 pilots={v:sum(issuer(r)[0]==k for r in candidates) for k,v in strict.PILOTS.items()},
                 rejected=len(rejected),review_rows=len(candidates),canonical_admissions=0,sha256=hashes)
    (out/'receipt.json').write_bytes(raw.enc(receipt))
    print(json.dumps(receipt,sort_keys=True))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for arg in ('root','out','--ledger','--parquet'):
        parser.add_argument(arg,type=Path)
    build(**vars(parser.parse_args()))
