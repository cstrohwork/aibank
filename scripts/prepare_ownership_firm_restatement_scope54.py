"""Private firm-only, whole-pair review. Never write or open a database."""
import argparse
import gzip
import json
import re
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

import prepare_ownership_firm_same_day_scope49 as prior
import prepare_ownership_firm_hold_delta_scope52 as pins

need, b, PERIOD = pins.need, prior.b, prior.PERIOD
BASE = 'b5aa034a0e43e9f62674398c3180caf6a04d72ae'
LEDGER = '945fae26540e15b0a0bde31ab2b76c1a341db21d19e4540d990304f97a0e8d75'
TARGET = {'cik:0001024431': '028-26856', 'cik:0001599760': '028-16083'}
COLUMNS = 'lane security_id issuer_name reporter_id reporter_name shares value_usd accession source_row filing_date source_url report_period'.split()


def population(root, pairs, ledger, parquet, asset):
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    need(b.file_sha(ledger) == LEDGER and b.file_sha(parquet) == asset['sha256'], 'population_pin')
    screen = json.loads((root/'screen.json').read_bytes())
    groups = defaultdict(list)
    with gzip.open(ledger) as f:
        for e in json.load(f).values():
            if e.get('form', '').startswith('13F') and e['filing_date'] >= PERIOD:
                groups[e['cik']].append(e)
    selected = {}
    for cik, group in groups.items():
        t = [e for e in group if e['filing_date'] > PERIOD and e['normalized_files']
             and e['form'] in ('13F-HR', '13F-HR/A')]
        if len(t)==2 and t[0]['form']!=t[1]['form'] and t[0]['filing_date']==t[1]['filing_date']:
            selected[cik] = t
    reporters = {p['reporter'] for p in pairs}
    need(selected==screen and all(groups[r[4:]]==screen[r[4:]] for r in reporters),'lineage_drift')
    acc = pa.array([p[k] for p in pairs for k in ('original','revision')])
    ids = pa.array(sorted(reporters))
    src = pq.ParquetFile(parquet)
    need(src.schema_arrow.names==COLUMNS and src.metadata.num_rows==asset['rows']==3436018,'schema')
    for batch in src.iter_batches(columns=['lane','report_period','accession','reporter_id']):
        lane,period,a,r = batch.columns
        need(not any(c.null_count for c in batch.columns) and pc.all(pc.equal(lane,'firm')).as_py()
             and pc.all(pc.equal(period,PERIOD)).as_py(),'domain')
        need(not pc.any(pc.is_in(a,value_set=acc)).as_py()
             and not pc.any(pc.is_in(r,value_set=ids)).as_py(),'collision')
    return dict(ledger_firm_since_period=sum(map(len,groups.values())), market_rows=asset['rows'],
                pair_accession_or_reporter_hits=0)


def votes(row):
    groups = row['voting_authority_reported']
    need(len(groups)==1 and set(groups[0])=={'Sole','Shared','None'},'vote_fields')
    parts = groups[0]
    need(all(len(v)==1 and re.fullmatch('[0-9]+',v[0]) for v in parts.values()),'vote_value')
    return sum(int(v[0]) for v in parts.values())


def cover(root, m):
    a = m['accession']
    doc = json.load(gzip.open(root/'norm'/(a+'.json.gz')))
    text = gzip.decompress((root/'raw'/(a+'.txt.gz')).read_bytes()).decode()
    page = ET.fromstring(text.split('<XML>',1)[1].split('</XML>',1)[0].strip())
    def field(tag):
        node, = page.findall('.//{*}'+tag)
        return node.text.strip()
    need(field('reportType')=='13F HOLDINGS REPORT' and field('isConfidentialOmitted')=='false'
         and field('otherIncludedManagersCount')=='0' and not m['other_manager_roles']
         and not m['whole_filing_holds'] and field('form13FFileNumber')==TARGET[m['reporter_id']]
         and doc['manager_name']==m['reporter_name'] and not doc.get('accepted_at'),'scope')
    for name in ('FILED AS OF DATE','EFFECTIVENESS DATE'):
        day, = re.findall('^'+name+r':\s*(\d{8})\s*$',text,re.M)
        need(date.fromisoformat(day).isoformat()==m['public_filing_date'],'header_clock')
    return doc


def resolve_pair(p,q,resolve):
    events = [(x['accession'],x['public_filing_date'],datetime.fromisoformat(x['accepted_at']),kind)
              for x,kind in ((p,'original'),(q,'replace'))]
    prior.order(p,q)
    before = resolve([(a,d,None,k) for a,d,t,k in events])
    enriched = resolve([(a,d,t.timestamp(),k) for a,d,t,k in reversed(events)])
    need(set(before.values())=={'ambiguous_order'} and enriched==
         {p['accession']:'superseded',q['accession']:'effective'},'order')
    day = date.fromisoformat(q['public_filing_date'])
    def visible(cutoff):
        states = resolve([(a,d,t.timestamp(),k) for a,d,t,k in events if date.fromisoformat(d)<=cutoff])
        return sorted(a for a,state in states.items() if state=='effective')
    previous = visible(day-timedelta(days=1))
    current = visible(day)
    need(not previous and current==[q['accession']]==visible(date(2026,12,29)),'window')
    return dict(previous_effective=previous,filing_day_effective=current,normalized=before,native_order_only=enriched,previous_day=str(day-timedelta(days=1)),
                previous_day_keys=0,filing_day=day.isoformat(),canonical_eligible=False)


def project(row, meta, doc):
    h = doc['holdings'][row['ordinal']-1]
    need(row['family']=='firm' and row['portfolio_date']==PERIOD and not row['holds']
         and row['reporter_id_candidate']==meta['reporter_id'] and row['accession']==meta['accession']
         and row['security_id_candidate']=='cusip:'+h['cusip'] and row['class']==h['class']
         and h['issuer']==row['issuer'] and row['source_url']==meta['source_uri']
         and Decimal(h['shares'])==Decimal(row['quantity']) and Decimal(h['value_usd'])==Decimal(row['value_usd'])
         and doc['value_unit']=='USD' and row['public_filing_date']==meta['public_filing_date'],'tuple')
    return dict(zip(COLUMNS, ('firm',row['security_id_candidate'],row['issuer'],meta['reporter_id'],
        meta['reporter_name'],format(Decimal(row['quantity']),'.12f'),format(Decimal(row['value_usd']),'.12f'),
        row['accession'],row['ordinal'],row['public_filing_date'],row['source_url'],PERIOD),strict=True))


def gate(left,right):
    need(left and set(left)==set(right) and None not in left,'security_set')
    for sid,x in left.items():
        y = right[sid]
        need(prior.event([x],[y],'RESTATEMENT',False) in ('unchanged','amended')
             and x['quantity']==y['quantity'] and x['review_disposition']=='prior_only'
             and y['review_disposition']=='current_review','pair_semantics')
    return any(votes(r)!=Decimal(r['quantity']) for r in [*left.values(),*right.values()])


def build(root,out,ledger=None,parquet=None):
    need(not out.exists() and bool(ledger)==bool(parquet),'immutable_or_partial')
    need(b.git(Path(prior.__file__).read_bytes())=='a324c8a916dcd3a4c593291ab1e11eeb058cd06c','parser')
    need(b.git((root/'index_us_ownership_snapshot.py').read_bytes())=='cf1abfa73b91c6939bda8c0599150e59fce37df6','index')
    manifest = json.loads(pins.pinned(root,'manifest.json'))
    asset = manifest['assets']['ownership-firm.parquet']
    resolve = pins.reference(root,'reconcile_us_snapshot.py','resolve')
    revision = pins.reference(root,'ownership_store.py','revision_kind')
    with TemporaryDirectory() as temp:
        base = Path(temp)/'prior'
        prior.build(root,base)
        def read(name):
            with gzip.open(base/(name+'.jsonl.gz')) as f:
                return [json.loads(line) for line in f]
        pairs, source = read('pairs'), read('source')
        filings = {m['accession']:m for m in read('filings') if m['reporter_id'] in TARGET}
    scan = population(root,pairs,ledger,parquet,asset) if ledger else None
    grouped = defaultdict(list)
    for r in source:
        grouped[r['accession']].append(r)
    windows, traces, rejected, positions, census = [], [], [], [], []
    for pair in pairs:
        rid = pair['reporter']
        a,c = pair['original'],pair['revision']
        counts = Counter(r['review_disposition'] for r in grouped[a]+grouped[c])
        whole = set(counts)=={'prior_only','current_review'} and not pair['pair_holds']
        need(whole==(rid in TARGET),'whole_scope')
        census.append(dict(pair,source_dispositions=counts,selected=whole))
        if not whole:
            continue
        p,q = filings[a],filings[c]
        d,e = cover(root,p),cover(root,q)
        need((revision(d),revision(e))==('original','replace') and p['reporter_name']==q['reporter_name'],'identity')
        window = resolve_pair(p,q,resolve)
        left,right = [{r['security_id_candidate']:r for r in grouped[key]} for key in (a,c)]
        need(len(left)==len(grouped[a]) and len(right)==len(grouped[c]),'duplicate')
        held = gate(left,right)
        window.update(reporter_id=rid,form_number=TARGET[rid],hold='vote_share_mismatch' if held else None,
                      candidate_filing_day_keys=0 if held else len(right))
        windows.append(window)
        for sid,x in sorted(left.items()):
            y = right[sid]
            old,new = project(x,p,d),project(y,q,e)
            changed = old['value_usd']!=new['value_usd']
            need(y['review_event']==('amended' if changed else 'unchanged'),'event')
            trace = dict(original=old,revision=new,original_acceptance=p['accepted_at'],
                revision_acceptance=q['accepted_at'],security_class=y['class'],votes=votes(y),
                vote_breakdown=y['voting_authority_reported'],source_event='value_only' if changed else 'unchanged',
                original_xml=x['raw_source_ordinal_xml_sha256'],revision_xml=y['raw_source_ordinal_xml_sha256'],
                first_public_disclosure_candidate=None if held else p['public_filing_date'],
                latest_position_update_candidate=q['public_filing_date'] if changed and not held else None,
                filing_header_effectiveness=q['public_filing_date'],trade_date=None,effective_date=None,
                canonical_eligible=False,hold=window['hold'])
            traces.append(trace)
            if held:
                for leg in (old,new):
                    rejected.append(dict(leg,reason=window['hold'],vote_sum=votes(y)))
            else:
                positions.append(new)
    by_r = sorted(positions,key=lambda r:(r['reporter_id'],r['security_id']))
    by_s = sorted(positions,key=lambda r:(r['security_id'],r['reporter_id']))
    need(len(traces)==105 and len(rejected)==178 and len(positions)==16
         and pins.unique(by_s)==pins.unique(by_r) and len(filings)==4,'conservation')
    keys = [dict(accession=r['accession'],source_row=r['source_row'],
                 tuple_sha256=pins.sha(json.dumps(r,sort_keys=True).encode())) for r in by_r]
    out.mkdir()
    queries = []
    for window in windows:
        rid = window['reporter_id']
        days = [window['previous_day'],window['filing_day'],'2026-12-29']
        for cutoff in days:
            found = [r for r in by_r if r['reporter_id']==rid and r['filing_date']<=cutoff]
            need(len(found)==(0 if cutoff==days[0] else window['candidate_filing_day_keys']),'cutoff')
            for r in found:
                reciprocal = [s for s in by_s if s['security_id']==r['security_id']
                              and s['reporter_id']==rid and s['filing_date']<=cutoff]
                need(reciprocal==[r],'inverse')
            queries.append(dict(reporter_id=rid,cutoff=cutoff,source_keys=[pins.identify(r) for r in found]))
    hashes = {}
    for name,rows in dict(queries=queries,census=census,filings=filings,windows=windows,lineage=traces,
                          rejected=rejected,by_reporter=by_r,by_security=by_s,rollback_keys=keys).items():
        path = out/(name+'.json')
        path.write_text(json.dumps(rows,sort_keys=True,separators=(',',':'))+'\n')
        hashes[path.name] = b.file_sha(path)
    receipt = dict(sha256=hashes,main=BASE,ledger_sha256=LEDGER,market=asset,domain='firm',
        scan=scan,screened_pairs=len(pairs),screened_rows=len(source),selected_source_rows=len(traces)*2,
        proposed_current=len(positions),prior_only=len(positions),held_source_rows=len(rejected),
        proposed_pilots={k:sum(r['security_id']=='cusip:'+v for r in positions) for k,v in pins.PILOTS.items()},
        canonical_admissions=0)
    (out/'receipt.json').write_bytes(prior.raw.enc(receipt))


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    for key in ('root','out','--ledger','--parquet'):
        cli.add_argument(key,type=Path)
    build(**vars(cli.parse_args()))
