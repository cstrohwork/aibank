"""Offline September 13F order evidence. No canonical writes or releases."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal
import gzip
import json
import re
from xml.etree import ElementTree as ET
from pathlib import Path

import prepare_ownership_firm_same_day_scope49 as prior

b, need, PERIOD = prior.b, prior.need, prior.PERIOD
MAIN = '9fc8d71bc489ed27369e9370f82ba0c884c91739'
LEDGER = '155b6357383df8cda1531c5d98666291afcb582cbe6df4ae9ec5f9c16cbae78c'
SCREEN = 'd66b790d2e8458e33241c9df0788186e7692e3e5359df58dea3c9a753198e8f2'
NORM = '4e8208afda36cb0bc916cd7f2167e85f53f8d2fd762458def5d31c39a7935118'
CURRENT = '1cfa3cf45702a572edafb2b767e82a0ae9bc5cf6eb0310bad29e23f066cd712b'


def day_collision(entries):
    counts = Counter(e['filing_date'] for e in entries if e['form'] in ('13F-HR','13F-HR/A'))
    return any(e['form']=='13F-HR/A' and counts[e['filing_date']]>1 for e in entries)


def population(ledger, parquet, screen):
    import pyarrow.parquet as pq
    need(b.file_sha(ledger)==LEDGER and b.file_sha(parquet)==prior.PARQUET, 'population_pins')
    with gzip.open(ledger) as f:
        groups = defaultdict(list)
        for e in json.load(f).values():
            if e.get('form','').startswith('13F') and e['filing_date']>=PERIOD:
                groups[e['cik']].append(e)
    counts = pq.read_table(parquet,columns=['reporter_id','source_row']).group_by(
        'reporter_id').aggregate([('source_row','count')]).to_pylist()
    sizes = {r['reporter_id'][4:]:r['source_row_count'] for r in counts}
    need(sum(sizes.values())==3435920 and screen=={
        k:v for k,v in groups.items() if 0<sizes.get(k,0)<=180 and day_collision(v)},'screen_scope')
    projected = pq.read_table(parquet,filters=[('reporter_id','in',['cik:'+k for k in screen])])
    rows = sorted(projected.to_pylist(),key=lambda r:(r['accession'],r['source_row']))
    need(len(rows)==len({(r['accession'],r['source_row']) for r in rows})
         and all(r['lane']=='firm' and r['report_period']==PERIOD for r in rows),'domain')
    return b''.join(prior.raw.enc(r) for r in rows)


def sequence(files):
    instants = [datetime.fromisoformat(m['accepted_at']) for m in files]
    need(all(x.tzinfo and x.date().isoformat()<=m['public_filing_date']
             for x,m in zip(instants,files)), 'invalid_acceptance')
    need(len({m['accession'] for m in files})==len(files)
         and len({m['reporter_id'] for m in files})==1
         and all(m['portfolio_date']==PERIOD and m['reporter_id'].startswith('cik:') for m in files),
         'invalid_chain')
    holds = []
    if any(x>=y for x,y in zip(instants,instants[1:])):
        holds.append('acceptance_collision_or_inversion')
    if sum(m['form']=='13F-HR' for m in files)!=1 or files[0]['form']!='13F-HR':
        holds.append('baseline_conflict')
    if any(m['form']!='13F-HR/A' or m['amendment_number']!=str(i) or m['amendment_type']!='RESTATEMENT'
           for i,m in enumerate(files[1:],1)):
        holds.append('nonsequential_or_nonreplacement')
    return holds


def witness(root, e, data):
    """Extract conflicting assertions for quarantine only. Never fix a source in place."""
    a = e['accession']
    compressed = (root/'raw'/(a+'.txt.gz')).read_bytes()
    body = gzip.decompress(compressed)
    need(len(compressed)==e['archive_bytes'] and b.sha(body)==e['sha256'],'original_pin')
    prior.strict.p50.check_header_filer(body,e['cik'])
    raw = prior.raw
    header = body.split(b'<DOCUMENT>',1)[0]
    def date(label):
        value = raw.one(re.findall(rb'^'+label+rb':[ \t]*(\d{8})\s*$',header,re.M),'header_date')
        return raw.iso(value.decode())
    filed = date(b'FILED AS OF DATE')
    # Keep the ledger untouched. The raw inspector needs the native filing date.
    m,nodes = raw.originals(body,dict(e,filing_date=filed))
    doc = b.parse(gzip.decompress(data))
    need(m['portfolio_date']==PERIOD and m['family']=='firm'
         and m['amendment_type']==doc['amendment_type'] and len(nodes)==len(doc['holdings']),'native_metadata')
    reasons = []
    try:
        _,_,reasons = prior.read_filing(root,e,data)
    except ValueError as err:
        need(str(err)=='official_ledger_date_conflict' and filed!=e['filing_date'],'unexpected_parser_failure')
        reasons = [str(err)]
    xml = re.findall(rb'<XML>\s*(.*?)\s*</XML>',body,re.S)
    primary = raw.one([n for n in map(ET.fromstring,xml) if raw.local(n)=='edgarsubmission'],'primary')
    def scalar(name):
        return raw.nested(primary,name,False)
    managers = [raw.direct(n,'name',False) for group in primary.iter()
                if raw.local(group)=='othermanagersinfo' for n in raw.child(group,'othermanager')]
    rows = []
    for j,(node,h) in enumerate(zip(nodes,doc['holdings']),1):
        row,issues = raw.position(node,h,'firm')
        need(not issues and row['security_id_candidate'],'ordinal_source_conflict')
        rows.append(dict(row,accession=a,ordinal=j,reporter_id=m['reporter_id'],
                         portfolio_date=PERIOD,accepted_at=m['accepted_at'],header_filed_as_of=filed,
                         ledger_filing_date=e['filing_date'],source_url=e['source'],
                         native_xml_sha256=b.sha(ET.tostring(node,encoding='utf-8')),
                         normalized_ordinal_sha256=b.sha(b.canonical(h)),
                         first_public_disclosure=None,latest_position_specific_update=None,
                         effective_date=None,trade_date=None,canonical_eligible=False))
    total = sum(Decimal(r['value_usd']) for r in rows)
    if total!=Decimal(scalar('tablevaluetotal')) or len(rows)!=int(scalar('tableentrytotal')):
        reasons.append('cover_count_value')
    if managers or scalar('reporttype')!='13F HOLDINGS REPORT':
        reasons.append('reporting_manager_scope')
    if datetime.fromisoformat(m['accepted_at']).date().isoformat()>filed:
        reasons.append('acceptance_after_filed_as_of')
    m['header_filed_as_of'] = m.pop('public_filing_date')
    m.update(header_effectiveness_date=date(b'EFFECTIVENESS DATE'),header_change_date=date(b'DATE AS OF CHANGE'),
             ledger_filing_date=e['filing_date'],report_type=scalar('reporttype'),
             other_manager_names_only=managers,normalized_sha256=b.sha(data),normalized_blob=b.git(data),
             compressed_sha256=b.sha(compressed),cover_value=scalar('tablevaluetotal'),
             table_value=str(total),cover_count=int(scalar('tableentrytotal')),source_rows=len(rows),
             reasons=sorted(set(reasons)),canonical_eligible=False)
    return m,rows


def transition(left,right):
    """Compare exact instruments, never infer a mapping from equal dollars."""
    def index(rows):
        d = {r['security_id_candidate']:r for r in rows}
        need(len(d)==len(rows) and None not in d,'ambiguous_security')
        return d
    old,new = index(left),index(right)
    totals = Counter(Decimal(r['value_usd']) for r in left)
    same_values = totals==Counter(Decimal(r['value_usd']) for r in right)
    evidence = []
    for k in sorted(old.keys()|new.keys()):
        x,y = old.get(k),new.get(k)
        event = 'added' if not x else 'removed' if not y else (
            'attribute_change' if any(x[f]!=y[f] for f in ('class','issuer','quantity_unit','put_call'))
            else 'unchanged' if all(Decimal(x[f])==Decimal(y[f]) for f in ('quantity','value_usd'))
            else 'changed')
        evidence.append(dict(security_id=k,prior_accession=left[0]['accession'],
                             next_accession=right[0]['accession'],prior_ordinal=x and x['ordinal'],
                             next_ordinal=y and y['ordinal'],comparison=event,canonical_eligible=False))
    return dict(prior=left[0]['accession'],following=right[0]['accession'],
                equal_value_multiset=same_values,comparison=Counter(r['comparison'] for r in evidence)),evidence


def match(p,r):
    need(p['lane']=='firm' and p['report_period']==r['portfolio_date']==PERIOD
         and p['reporter_id']==r['reporter_id'] and p['accession']==r['accession']
         and p['source_row']==r['ordinal'] and p['security_id']==r['security_id_candidate']
         and p['source_url']==r['source_url'] and p['filing_date']==r['ledger_filing_date']
         and p['issuer_name']==r['issuer'] and Decimal(p['shares'])==Decimal(r['quantity'])
         and Decimal(p['value_usd'])==Decimal(r['value_usd']),'incumbent_source_mismatch')


def build(root,out,ledger=None,parquet=None):
    need(not out.exists() and bool(ledger)==bool(parquet),'immutable_or_incomplete')
    need(b.file_sha(root/'screen.json')==SCREEN and b.file_sha(root/'roles.json')==prior.ROLES
         and b.file_sha(root/'projected.jsonl')==CURRENT,'input_pin')
    originals = {p.name:b.file_sha(p) for p in (root/'raw').glob('*.gz')}
    need(b.sha(json.dumps(originals,sort_keys=True).encode())=='f10d102a33d0d92786f21bfcbf9ae6d1de94896cd06a13472a3bb6af926c17cd',
         'member_pin')
    need(b.git(Path(prior.__file__).read_bytes())=='a324c8a916dcd3a4c593291ab1e11eeb058cd06c'
         and b.git(Path(prior.strict.__file__).read_bytes())=='a2fe55ca0a12f39f5d06d6eef26ebca8fd8910e6',
         'parser_pin')
    groups = json.loads((root/'screen.json').read_bytes())
    roles = {r['accession'] for r in json.loads((root/'roles.json').read_bytes())['filings']}
    pins = {p.name:b.file_sha(p) for p in (root/'norm').glob('*.json.gz')}
    need(b.sha(json.dumps(pins,sort_keys=True).encode())==NORM,'norm_pin')
    if ledger:
        need(b.sha(population(ledger,parquet,groups))==CURRENT,'population_replay')
    current = [json.loads(l) for l in (root/'projected.jsonl').read_bytes().splitlines()]
    screen,files,chains,source,events,projected = [],[],[],[],[],[]
    for cik,entries in sorted(groups.items()):
        selected = []
        missing = 0
        for e in entries:
            a = e['accession']
            row = dict(cik=cik,accession=a,period=None,scope='missing_normalization')
            screen.append(row)
            if not e['normalized_files']:
                missing += 1
                continue
            data = (root/'norm'/(a+'.json.gz')).read_bytes()
            d = b.parse(gzip.decompress(data))
            need(e['normalized_files']==['history/normalized/13f/'+a+'.json.gz'] and
                 e['cik']==d['manager_cik']==cik and all(d[k]==e[k] for k in
                 ('accession','form','filing_date','source','cik')),'identity')
            row.update(period=d['report_date'],normalized_blob=b.git(data),normalized_sha256=b.sha(data),
                       scope='outside_period' if d['report_date']!=PERIOD else 'no_normalized_collision')
            if d['report_date']==PERIOD:
                need(not d.get('accepted_at'),'changed_normalized_clock')
                selected.append((e,data,row))
        if not day_collision([e for e,_,_ in selected]):
            continue
        chain = []
        for e,data,s in selected:
            s['scope']='review'
            chain.append(witness(root,e,data))
        chain.sort(key=lambda pair:datetime.fromisoformat(pair[0]['accepted_at']))
        meta = [m for m,_ in chain]
        files.extend(meta)
        # Ledger date is what the staging resolver used. Date conflicts remain blocking.
        holds = set(sequence([dict(m,public_filing_date=m['ledger_filing_date']) for m in meta]))
        holds.update(x for m in meta for x in m['reasons'])
        if missing:
            holds.add('incomplete_archive')
        if any(m['accession'] in roles for m in meta):
            holds.add('prior_role_hold')
        transitions = []
        for (_,left),(_,right) in zip(chain,chain[1:]):
            summary,detail = transition(left,right)
            transitions.append(summary)
            events.extend(detail)
            if summary['equal_value_multiset'] and summary['comparison']['removed']:
                holds.add('unchanged_value_multiset_with_security_turnover')
        need(holds,'unexpected_clear_chain')
        local = {(r['accession'],r['ordinal']):r for _,rows in chain for r in rows}
        projected_here = [p for p in current if p['reporter_id']=='cik:'+cik]
        for p in projected_here:
            r = local[p['accession'],p['source_row']]
            match(p,r)
            projected.append(r)
            r['projected']=True
        for r in local.values():
            r.setdefault('projected',False)
            r['chain_holds']=sorted(holds)
            source.append(r)
        chains.append(dict(cik=cik,ordered_accessions=[m['accession'] for m in meta],
                           projected=Counter(p['accession'] for p in projected_here),
                           holds=sorted(holds),comparisons=transitions,canonical_eligible=False))
    need(len(source)==sum(m['source_rows'] for m in files)==786 and len(projected)==262,'balance')
    def key(r):
        return r['security_id_candidate'],r['reporter_id'],r['accession'],r['ordinal']
    out.mkdir()
    hashes = {}
    for name,rows in [('screen',screen),('filings',files),('chains',chains),('comparisons',events),
                      ('rejections',source),('held_by_security',sorted(projected,key=key)),
                      ('held_by_reporter',sorted(projected,key=lambda r:(r['reporter_id'],key(r))))]:
        p = out/(name+'.jsonl.gz')
        p.write_bytes(gzip.compress(b''.join(prior.raw.enc(r) for r in rows),mtime=0))
        hashes[p.name]=b.file_sha(p)
    receipt = dict(domain='firm',period=PERIOD,main=MAIN,ledger=LEDGER,parquet=prior.PARQUET,
                   projected_digest=CURRENT,screen_digest=SCREEN,normalized_digest=NORM,roles=prior.ROLES,
                   population_scan=bool(ledger),screened_reporters=len(groups),screened_positions=len(current),
                   coverage=Counter(r['scope'] for r in screen),chains=len(chains),rejected=len(source),
                   projected_held=len(projected),accepted=0,canonical_admissions=0,sha256=hashes)
    (out/'receipt.json').write_bytes(prior.raw.enc(receipt))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for arg in ('root','out','--ledger','--parquet'):
        parser.add_argument(arg,type=Path)
    build(**vars(parser.parse_args()))
