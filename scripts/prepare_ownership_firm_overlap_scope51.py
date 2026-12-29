"""Offline #75 firm-only NEW HOLDINGS quarantine. Never merges source positions."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal
import gzip
import json
from pathlib import Path
import re
from xml.etree import ElementTree as ET

import prepare_ownership_firm_order_scope50 as base

prior, b, need, PERIOD = base.prior, base.b, base.need, base.PERIOD
raw = prior.raw
MAIN = '43c737d47b0748dedf802dccf5557e22d250623c'
LATEST = '62c2ca2b4d48ff81fef176790933c56368db4db2dcb8619f1909de70f077409c'
SCREEN = 'bd120a65050fff8258c10e3ccc76244c989074c98798bb7e832678507ba00b92'
CURRENT = '4f05e83a6bccc6213346467742f89eb55fa26ef27b7a4ab7bd0e9a8b1a452c3d'
RAW = 'f4bfc87733b6c8bdb059e7c6fec4d2d0d144ebf8a62d4223409871bd26a07bb6'
NORM = 'f15d121c9eb1fedda1ca142f020c5abbd35502af6cd677cb6fd1beeab250a5d4'
EXTERNAL = 'cik:0001439805'


DEPENDENCIES = {
    'prepare_ownership_current_october_fund_handoff.py',
    'prepare_ownership_current_september_firm_scope11.py',
    'prepare_ownership_firm_order_scope50.py',
    'prepare_ownership_firm_same_day_scope49.py',
    'prepare_ownership_march_disposition_handoff.py',
    'prepare_ownership_march_raw_witness.py',
    'prepare_ownership_retained_checkpoint_0500.py',
    'prepare_ownership_retained_checkpoint_0822.py',
    'prepare_ownership_retained_checkpoint_2217.py',
    'prepare_ownership_retained_four_date_checkpoint.py',
    'prepare_ownership_retained_partners_four_date_amendments.py',
}


def population(ledger, parquet, predecessor, groups, current):
    import pyarrow.parquet as pq
    need(b.file_sha(ledger)==base.LEDGER and b.file_sha(parquet)==LATEST
         and b.file_sha(predecessor)==prior.PARQUET,'population_pin')
    with gzip.open(ledger) as f:
        scoped = defaultdict(list)
        for e in json.load(f).values():
            if e.get('cik') in groups and e['form'].startswith('13F') and e['filing_date']>=PERIOD:
                scoped[e['cik']].append(e)
    need(scoped==groups,'source_scope')
    check_parquet(pq,parquet,3436018,groups,current)
    check_parquet(pq,predecessor,3435920,groups,current)


def check_parquet(pq,parquet,count,groups,current):
    t = pq.read_table(parquet,columns=['reporter_id','accession','source_row'])
    need(len(t)==count,'population')
    pairs = t.group_by(['reporter_id','accession']).aggregate([('source_row','count')])
    multi = [k for k,n in Counter(pairs['reporter_id'].to_pylist()).items() if n>1]
    t = pq.read_table(parquet,filters=[('reporter_id','in',multi)])
    acc = defaultdict(set)
    subset = []
    for p in t.to_pylist():
        r = p['reporter_id']
        acc[r,p['security_id']].add(p['accession'])
        if r[4:] in groups:
            subset.append(p)
    counts = Counter(r for (r,s),a in acc.items() if len(a)>1)
    need(counts.pop(EXTERNAL)==301 and sum(counts.values())==203
         and set(counts)=={'cik:'+k for k in groups},'overlap_population')
    need(sorted(subset,key=lambda p:(p['accession'],p['source_row']))==current,'parquet_replay')


def filing(root,e):
    a = e['accession']
    data = (root/'norm'/(a+'.json.gz')).read_bytes()
    doc = b.parse(gzip.decompress(data))
    need(e['status']=='archived' and e['normalized_files']==['history/normalized/13f/'+a+'.json.gz']
         and e['cik']==doc['manager_cik'] and all(e[k]==doc[k] for k in
         ('form','source','cik','filing_date','accession')) and doc['report_date']==PERIOD,'identity')
    strict, checked, reasons = prior.read_filing(root,e,data)
    member = (root/'raw'/(a+'.txt.gz')).read_bytes()
    body = gzip.decompress(member)
    m,nodes = raw.originals(body,e)
    primary = raw.one([n for n in map(ET.fromstring,re.findall(rb'<XML>\s*(.*?)\s*</XML>',body,re.S))
                       if raw.local(n)=='edgarsubmission'],'primary')
    def field(k):
        return raw.nested(primary,k,False)
    header = body.split(b'<DOCUMENT>',1)[0]
    effective = raw.one(re.findall(rb'^EFFECTIVENESS DATE:[ \t]*(\d{8})\s*$',header,re.M),'effectiveness')
    m.update(header_effectiveness_date=raw.iso(effective.decode()),cover_count=int(field('tableentrytotal')),
             cover_value=field('tablevaluetotal'),report_type=field('reporttype'),
             included_count=int(field('otherincludedmanagerscount')),confidential=raw.nested(primary,'isconfidentialomitted') or None,
             normalized_sha256=b.sha(data),normalized_blob=b.git(data),member_sha256=b.sha(member),
             source_rows=len(nodes),canonical_eligible=False)
    included = [dict(sequence=raw.direct(node,'sequencenumber',False),
                     cik=raw.nested(node,'cik',False),name=raw.nested(node,'name',False))
                for node in primary.iter() if raw.local(node)=='othermanager2']
    m['included_managers'] = included
    need(m['report_type']=='13F HOLDINGS REPORT' and len(included)==m['included_count']
         and len(checked)==len(nodes),'reporting_scope')
    if included:
        reasons.append('included_manager_attribution_review')
    if m['confidential']!='false':
        reasons.append('confidential_omission_flag_unknown_or_true')
    rows = []
    for i,(node,h,x) in enumerate(zip(nodes,doc['holdings'],checked,strict=True),1):
        r,issues = raw.position(node,h,'firm')
        need(x['ordinal']==i and x['accession']==a and set(issues)<=set(x['holds'])
             and set(issues)<={'unresolved_security_identifier'},'source_conflict')
        r.update(accession=a,ordinal=i,reporter_id=m['reporter_id'],portfolio_date=PERIOD,
                 source_url=e['source'],ledger_filing_date=e['filing_date'],accepted_at=m['accepted_at'],
                 filing_date=m['public_filing_date'],source_sha256=e['sha256'],form=m['form'],
                 native_xml_sha256=b.sha(ET.tostring(node,encoding='utf-8')),
                 normalized_ordinal_sha256=b.sha(b.canonical(h)),strict_holds=sorted(x['holds']),
                 first_public_disclosure=None,latest_position_specific_update=None,
                 effective_date=None,trade_date=None,canonical_eligible=False,projected=False)
        rows.append(r)
    total = sum(Decimal(r['value_usd']) for r in rows)
    if len(rows)!=m['cover_count'] or total!=Decimal(m['cover_value']):
        reasons.append('cover_count_value')
    m.update(table_value=str(total),holds=sorted(set(reasons+strict.get('whole_filing_holds',[]))))
    return m,rows


def compare(old,new):
    """Retain every ordinal. Only compare unique like-for-like records."""
    need(old['reporter_id']==new['reporter_id'] and old['accession']!=new['accession']
         and old['security_id_candidate'] and old['security_id_candidate']==new['security_id_candidate'],
         'invalid_comparison')
    same = all(old[k]==new[k] for k in ('quantity','value_usd'))
    if any(old[k]!=new[k] for k in ('quantity_unit','class','issuer','investment_discretion','other_managers')):
        return 'identity_or_role_differs'
    if old['put_call']!=new['put_call']:
        return 'option_marker_differs'
    return 'equal_reported_tuple' if same else 'different_economics'


def pair(chain):
    (m,left),(n,right) = chain
    need(m['form']=='13F-HR' and n['form']=='13F-HR/A' and n['amendment_type']=='NEW HOLDINGS'
         and n['amendment_number']=='1' and m['reporter_id']==n['reporter_id']
         and m['public_filing_date']<n['public_filing_date']
         and datetime.fromisoformat(m['accepted_at'])<datetime.fromisoformat(n['accepted_at']),'not_add_chain')
    reasons = sorted({'additive_scope_unresolved',*m['holds'],*n['holds']})
    groups = defaultdict(lambda:[[],[]])
    for side,rows in enumerate([left,right]):
        for r in rows:
            r.update(chain_holds=reasons,source_role=['original','new_holdings'][side])
            sid = r['security_id_candidate']
            if sid:
                groups[sid][side].append(r)
            else:
                need(not r['projected'],'unresolved_projection')
                r['comparison']='unresolved_identifier'
    comparisons = []
    for sid,(x,y) in sorted(groups.items()):
        if not x or not y:
            status = 'original_only' if x else 'add_only'
        elif len(x)==len(y)==1:
            status = compare(x[0],y[0])
        else:
            status = 'multiple_lines'
        overlap = all(any(r['projected'] for r in side) for side in (x,y))
        for r in x+y:
            r.update(comparison=status,projected_overlap=overlap)
            # An equal CUSIP/value/quantity can still cross an option boundary.
            opposite = x if r['accession']==n['accession'] else y
            r['option_conflict_ordinals'] = [q['ordinal'] for q in opposite
                if q['put_call']!=r['put_call'] and all(q[k]==r[k] for k in
                    ('quantity_unit','class','issuer','quantity','value_usd','investment_discretion','other_managers'))]
        comparisons.append(dict(reporter_id=m['reporter_id'],security_id=sid,comparison=status,
            original=m['accession'],addition=n['accession'],projected_overlap=overlap,
            original_ordinals=[r['ordinal'] for r in x],addition_ordinals=[r['ordinal'] for r in y],
            projected_original=[r['ordinal'] for r in x if r['projected']],
            projected_addition=[r['ordinal'] for r in y if r['projected']]))
    return dict(cik=m['reporter_id'][4:],ordered_accessions=[m['accession'],n['accession']],holds=reasons,
                comparison=Counter(c['comparison'] for c in comparisons),
                projected_overlap_groups=sum(c['projected_overlap'] for c in comparisons)),comparisons


def build(root,out,ledger=None,parquet=None,predecessor=None):
    deps = {p.name:b.file_sha(p) for p in Path(__file__).parent.glob('prepare_ownership_*.py')
            if p.name in DEPENDENCIES}
    need(b.sha(json.dumps(deps,sort_keys=True).encode())==
         '95792513f2c6caf78181d8ac4b09b5dc9e7dee28b6b7d86fbc4cd297c9f6b180','dependency_pin')
    need(not out.exists() and bool(ledger)==bool(parquet)==bool(predecessor),'immutable_or_incomplete')
    need(b.file_sha(root/'screen.json')==SCREEN and b.file_sha(root/'projected.jsonl')==CURRENT
         and b.file_sha(root/'roles.json')==prior.ROLES,'input_pin')
    for folder,digest in [('norm',NORM),('raw',RAW)]:
        pins = {p.name:b.file_sha(p) for p in (root/folder).glob('*.gz')}
        need(b.sha(json.dumps(pins,sort_keys=True).encode())==digest,'member_pin')
    groups = json.loads((root/'screen.json').read_bytes())
    current = [json.loads(l) for l in (root/'projected.jsonl').read_bytes().splitlines()]
    if ledger:
        population(ledger,parquet,predecessor,groups,current)
    roles = {r['accession'] for r in json.loads((root/'roles.json').read_bytes())['filings']}
    files,chains,source,events,projected = [],[],[],[],[]
    for cik,entries in sorted(groups.items()):
        chain = sorted([filing(root,e) for e in entries],key=lambda x:x[0]['public_filing_date'])
        for m,rows in chain:
            need(m['reporter_id']=='cik:'+cik and m['accession'] not in roles,'scope')
            files.append(m)
            source.extend(rows)
        local = {(r['accession'],r['ordinal']):r for _,rows in chain for r in rows}
        for p in current:
            if p['reporter_id']=='cik:'+cik:
                r = local[p['accession'],p['source_row']]
                base.match(p,r)
                need(not r['projected'],'duplicate_key')
                r['projected']=True
                projected.append(r)
        summary,comparisons = pair(chain)
        chains.append(summary)
        events.extend(comparisons)
    need(len(projected)==len(current)==515 and sum(c['projected_overlap'] for c in events)==203
         and len(source)==len({(r['accession'],r['ordinal']) for r in source})==2307,'balance')
    def key(r):
        return r['security_id_candidate'],r['reporter_id'],r['accession'],r['ordinal']
    out.mkdir()
    hashes = {}
    for name,rows in [('filings',files),('chains',chains),('comparisons',events),('rejections',source),
                      ('held_by_security',sorted(projected,key=key)),
                      ('held_by_reporter',sorted(projected,key=lambda r:(r['reporter_id'],key(r))))]:
        p = out/(name+'.jsonl.gz')
        p.write_bytes(gzip.compress(b''.join(raw.enc(r) for r in rows),mtime=0))
        hashes[p.name]=b.file_sha(p)
    receipt = dict(domain='firm',period=PERIOD,main=MAIN,ledger=base.LEDGER,parquet=LATEST,predecessor=prior.PARQUET,
                   projected_digest=CURRENT,screen_digest=SCREEN,normalized_digest=NORM,raw_digest=RAW,
                   roles=prior.ROLES,population_scan=bool(ledger),chains=len(chains),filings=len(files),
                   rejected=len(source),projected_held=len(projected),accepted=0,canonical_admissions=0,
                   overlap_groups=sum(c['projected_overlap'] for c in events),
                   overlap_rows=sum(r['projected_overlap'] for r in projected),
                   projected_option_conflicts=sum(bool(r['option_conflict_ordinals']) for r in projected),
                   sha256=hashes)
    (out/'receipt.json').write_bytes(raw.enc(receipt))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for arg in ('root','out','--ledger','--parquet','--predecessor'):
        parser.add_argument(arg,type=Path)
    build(**vars(parser.parse_args()))
