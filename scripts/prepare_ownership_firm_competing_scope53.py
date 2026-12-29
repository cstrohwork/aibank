"""Read-only 13F competing-original evidence. No canonical selection or promotion."""
import argparse
import re
from xml.etree import ElementTree as ET
from itertools import combinations
from collections import Counter, defaultdict
from datetime import date, datetime
import gzip
import json
from pathlib import Path
import prepare_ownership_firm_overlap_scope51 as native
import prepare_ownership_firm_hold_delta_scope52 as pins

need, PERIOD, b = pins.need, pins.PERIOD, native.b
MAIN = '048ad1c9fc942f9a6fac6eaba83e81246ca565ed'
LEDGER = 'c6e9559d0ed926d7f7f928b91fd47bf20f8fedac67ac809e663e8140806d45c2'
SCREEN = '9a0ef0c2432cb0e8902b0209ddc0bfd465d3dc82f05af0404708b46400af480f'
PROJECTION = 'cc6bb7fe63b35e40a01471980d487abed7591574f8f9946738f180a9797d0815'
NORMALIZED = '9db992135b0158c772e8a91343fca5290cef9032b5deedcce48692f3bbd37de3'
PRIOR = '0001286534'


def population(ledger, parquet, screen, projected):
    import pyarrow.parquet as pq
    need(b.file_sha(ledger)==LEDGER and b.file_sha(parquet)==native.LATEST,'release_pins')
    t = pq.read_table(parquet, columns=['reporter_id','source_row'])
    counts = t.group_by('reporter_id').aggregate([('source_row','count')]).to_pylist()
    sizes = {p['reporter_id'][4:]:p['source_row_count'] for p in counts}
    need(len(t)==3436018 and len(sizes)==8761,'population')
    groups = defaultdict(list)
    with gzip.open(ledger) as f:
        for e in json.load(f).values():
            k = e.get('cik')
            if (k!=PRIOR and 0<sizes.get(k,0)<=410 and e.get('form','').startswith('13F')
                    and e['filing_date']>=PERIOD):
                groups[k].append(e)
    need(screen=={k:v for k,v in groups.items() if sum(
        x['form']=='13F-HR' and bool(x['normalized_files']) for x in v)>1},'ledger_scope')
    rows = pq.read_table(parquet,filters=[('reporter_id','in',['cik:'+k for k in screen])])
    need(sorted(rows.to_pylist(),key=pins.identify)==projected,'market_scope')


def asof(events, cutoff, resolve):
    day = date.fromisoformat(cutoff)
    visible = []
    for acc, filed, stamp, kind in events:
        public = date.fromisoformat(filed)
        instant = datetime.fromisoformat(stamp) if stamp else None
        need(instant is None or (instant.utcoffset() is not None and instant.date()<=public),'clock')
        if public<=day:
            visible.append((acc,filed,instant.timestamp() if instant else None,kind))
    need(len({x[0] for x in visible})==len(visible),'duplicate_accession')
    return resolve(visible)


def compare(left, right):
    """Only pair unique, valid identifiers. Never infer replacements across originals."""
    groups = defaultdict(lambda:[[],[]])
    for side, rows in enumerate((left,right)):
        for row in rows:
            groups[row['security_id_candidate']][side].append(row)
    for sid,(l,r) in sorted(groups.items(),key=lambda x:x[0] or ''):
        if not sid or max(len(l),len(r))>1:
            kind = 'unresolved_or_multiple'
        elif not l or not r:
            kind = 'left_only' if l else 'right_only'
        else:
            kind = native.compare(l[0],r[0])
            if kind=='equal_reported_tuple' and l[0]['native_xml_sha256']!=r[0]['native_xml_sha256']:
                kind = 'equal_tuple_distinct_xml'
        yield dict(security_id=sid, left=left[0]['accession'], right=right[0]['accession'],
                   left_rows=[x['ordinal'] for x in l], right_rows=[x['ordinal'] for x in r],
                   comparison=kind, supersession=None)


def select(root,screen,cutoff):
    selected, census, hashes = {}, [], {}
    for k, entries in screen.items():
        current = []
        for e in entries:
            a = e['accession']
            info = dict(reporter_id='cik:'+k,accession=a,form=e['form'],filing_date=e['filing_date'])
            census.append(info)
            if not e['normalized_files']:
                info.update(result='missing_pointer')
                continue
            need(e['normalized_files']==['history/normalized/13f/'+a+'.json.gz'] and
                 a not in hashes and e['cik']==k,'source_path')
            data = (root/'norm'/(a+'.json.gz')).read_bytes()
            hashes[a] = pins.sha(data)
            d = json.loads(gzip.decompress(data))
            need(d['manager_cik']==k and all(d[key]==e[key] for key in
                 ('accession','source','filing_date','form')),'source_metadata')
            info.update(normalized_sha256=hashes[a],blob=b.git(data),portfolio=d['report_date'])
            if d['report_date']!=PERIOD:
                info.update(result='other_portfolio')
            elif d['filing_date']>cutoff:
                info.update(result='later_filing')
            else:
                info.update(result='single_original_or_related')
                current.append((e,d,info))
        if sum(e['form']=='13F-HR' for e,d,i in current)>1:
            selected[k]=current
            for e,d,i in current:
                i.update(result='competing_chain')
    need(pins.sha(json.dumps(hashes,sort_keys=True).encode())==NORMALIZED,'normalized_hashes')
    return selected,census


def extract(root,e,d):
    """Retain conflicting days separately. Inspect native structure even if strict join failed."""
    raw = native.raw
    a = e['accession']
    member = (root/'raw'/(a+'.txt.gz')).read_bytes()
    body = gzip.decompress(member)
    need(len(member)==e['archive_bytes'] and e['status']=='archived','member')
    header = body.split(b'<DOCUMENT>',1)[0]
    def field(label):
        return raw.iso(raw.one(re.findall(rb'^'+label+rb':[ \t]*(\d{8})\s*$',header,re.M),'header').decode())
    filed = field(b'FILED AS OF DATE')
    evidence = dict(e,filing_date=filed)
    m,nodes = raw.originals(body,evidence)
    native.prior.strict.p50.check_header_filer(body,e['cik'])
    holds = []
    if filed!=e['filing_date']:
        holds.append('official_ledger_date_conflict')
    if m['accepted_at'][:10]>filed:
        holds.append('acceptance_after_filed_as_of')
    try:
        native.prior.strict.strict_originals_scoped(body,evidence)
    except ValueError as ex:
        need(str(ex) in {'cover_count_value','unresolved_other_manager_reference'},'structural')
        holds.append(str(ex))
    xml = [ET.fromstring(x) for x in re.findall(rb'<XML>\s*(.*?)\s*</XML>',body,re.S)]
    primary = raw.one([x for x in xml if raw.local(x)=='edgarsubmission'],'primary')
    def scalar(name):
        return raw.nested(primary,name,False)
    need(m['portfolio_date']==PERIOD and m['family']=='firm' and m['amendment_type']==d['amendment_type']
         and scalar('reporttype')=='13F HOLDINGS REPORT' and scalar('otherincludedmanagerscount')=='0'
         and scalar('isconfidentialomitted')=='false','filing_scope')
    m.pop('public_filing_date')
    m.update(header_filed_as_of=filed,header_change=field(b'DATE AS OF CHANGE'),
             header_effective=field(b'EFFECTIVENESS DATE'),ledger_filing_date=e['filing_date'],
             knowledge_date=None if holds else filed,form_number=scalar('form13ffilenumber'),
             normalized_sha256=b.file_sha(root/'norm'/(a+'.json.gz')),member_sha256=pins.sha(member),
             cover_count=int(scalar('tableentrytotal')),cover_value=int(scalar('tablevaluetotal')),
             source_rows=len(nodes),canonical_eligible=False,holds=holds)
    rows=[]
    for j,(node,h) in enumerate(zip(nodes,d['holdings'],strict=True),1):
        r,issues=raw.position(node,h,'firm')
        need(set(issues)<={'unresolved_security_identifier'},'ordinal_mismatch')
        r.update(accession=a,ordinal=j,reporter_id=m['reporter_id'],portfolio_date=PERIOD,
                 source_url=e['source'],ledger_filing_date=e['filing_date'],accepted_at=m['accepted_at'],
                 header_filed_as_of=filed,source_sha256=e['sha256'],form=m['form'],
                 native_xml_sha256=pins.sha(ET.tostring(node,encoding='utf-8')),
                 normalized_ordinal_sha256=pins.sha(b.canonical(h)),issues=issues,filing_holds=holds,
                 first_public_disclosure=None,latest_position_specific_update=None,
                 effective_date=None,trade_date=None,canonical_eligible=False,projected=False)
        rows.append(r)
    m['table_value']=sum(int(r['value_usd']) for r in rows)
    need((m['table_value']==m['cover_value'] and len(rows)==m['cover_count'])==
         ('cover_count_value' not in holds),'cover_check')
    m['ordered_xml_digest']=pins.sha(''.join(r['native_xml_sha256'] for r in rows).encode())
    return m,rows


def witnesses(files,rows):
    """Locator for manual review only. Prove exact earlier table and same ordinal."""
    peers=defaultdict(list)
    for m in files:
        peers[m['reporter_id'],m['portfolio_date'],m['form_number'],m['ordered_xml_digest']].append(m)
    index={(r['accession'],r['ordinal']):r for r in rows}
    need(len(index)==len(rows),'ordinal_collision')
    for pair in peers.values():
        if not any(m['projected_rows'] for m in pair):
            continue
        need(len(pair)==2,'nonunique_peer')
        old,new=sorted(pair,key=lambda m:m['accepted_at'])
        need(old['accepted_at']<new['accepted_at'] and old['form']=='13F-HR'
             and old['projected_rows']==0 and old['source_rows']==new['source_rows'],'peer_order')
        for i in range(1,new['source_rows']+1):
            x,y=index[old['accession'],i],index[new['accession'],i]
            need(x['native_xml_sha256']==y['native_xml_sha256'],'peer_xml')
            if y['projected']:
                need(native.compare(x,y)=='equal_reported_tuple','peer_economics')
                yield dict(reporter_id=y['reporter_id'],security_id=y['security_id_candidate'],
                           accession=y['accession'],source_row=i,earlier_accession=x['accession'],
                           earlier_source_row=i,earlier_filed_as_of=x['header_filed_as_of'],
                           earlier_acceptance=x['accepted_at'],earlier_holds=old['holds'],
                           projected_holds=new['holds'],ordinal_xml_sha256=y['native_xml_sha256'],
                           canonical_eligible=False,disposition='competing_originals')


def build(root,out,ledger=None,parquet=None):
    need(not out.exists() and bool(ledger)==bool(parquet),'immutable_or_missing_input')
    need(b.file_sha(root/'population.json')==SCREEN and b.file_sha(root/'projection.json')==PROJECTION,'batch')
    manifest = json.loads(pins.pinned(root,'manifest.json'))
    roles = {x['accession'] for x in json.loads(pins.pinned(root,'roles.json'))['filings']}
    cutoff = manifest['as_of']
    resolve = pins.reference(root,'reconcile_us_snapshot.py','resolve')
    revision = pins.reference(root,'ownership_store.py','revision_kind')
    screen = json.loads((root/'population.json').read_text())
    projected = json.loads((root/'projection.json').read_text())
    if ledger:
        population(ledger,parquet,screen,projected)
    selected,census = select(root,screen,cutoff)
    market = pins.unique([p for p in projected if p['reporter_id'][4:] in selected])
    files,rows,windows,comparisons = [],[],[],[]
    matched = set()
    for k, entries in selected.items():
        events, enriched, chain = [],[],[]
        for e,d,i in entries:
            m, positions = extract(root,e,d)
            a = m['accession']
            need(m['normalized_sha256']==i['normalized_sha256'] and a not in roles and
                 m['reporter_id']=='cik:'+k and m['ledger_filing_date']==d['filing_date'],'source_or_role')
            kind = revision(d)
            events.append((a,d['filing_date'],d.get('accepted_at'),kind))
            enriched.append((a,m['ledger_filing_date'],m['accepted_at'],kind))
            m.update(revision=kind,disposition='competing_originals',projected_rows=0)
            for r in positions:
                key = (a,r['ordinal'])
                if key in market:
                    pins.compare(market[key],r)
                    need(key not in matched,'duplicate_ordinal')
                    matched.add(key)
                    r['projected']=True
                    m['projected_rows']+=1
                r.update(disposition='competing_originals',revision=kind)
            files.append(m)
            rows.extend(positions)
            chain.append((m,positions))
        for day in sorted({ev[1] for ev in events}|{cutoff}):
            original = asof(events,day,resolve)
            native_state = asof(enriched,day,resolve)
            windows.append(dict(reporter_id='cik:'+k,cutoff=day,normalized=original,
                                ledger_day_plus_acceptance=native_state,canonical_eligible=False))
        need(set(original.values())=={'competing_originals'} and native_state==original,'resolver_disagreement')
        chain.sort(key=lambda pair:pair[0]['accepted_at'])
        for (m,left),(n,right) in combinations(chain,2):
            need(m['accepted_at']<n['accepted_at'],'ambiguous_pair')
            comparisons.extend(compare(left,right))
    need(matched==set(market) and len(matched)==410,'scope_drift')
    peers=list(witnesses(files,rows))
    need(set(pins.unique(peers))==matched,'peer_scope')
    out.mkdir()
    outputs = dict(peers=peers,census=census,filings=files,rejections=rows,windows=windows,comparisons=comparisons)
    for axis in ['reporter_id','security_id']:
        outputs[axis]=sorted(market.values(),key=lambda p:(p[axis],pins.identify(p)))
    digests = {}
    for name,data in outputs.items():
        path = out/(name+'.json')
        path.write_text(json.dumps(data,sort_keys=True)+'\n')
        digests[path.name]=b.file_sha(path)
    receipt = dict(source=MAIN,market=manifest['tag'],ledger=LEDGER,parquet=native.LATEST,
                   population_scan=bool(ledger),screen_reporters=len(screen),screen_rows=len(projected),
                   census=Counter(x['result'] for x in census),reporters=len(selected),filings=len(files),
                   accepted=0,rejected=len(rows),projected=len(market),outside_projection=len(rows)-len(market),
                   pilots={t:sum(r['security_id']=='cusip:'+s for r in market.values()) for t,s in pins.PILOTS.items()},
                   comparisons=Counter(x['comparison'] for x in comparisons),sha256=digests)
    (out/'receipt.json').write_text(json.dumps(receipt,sort_keys=True,indent=2)+'\n')


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ['input','output','--ledger','--parquet']:
        p.add_argument(name,type=Path)
    args=p.parse_args()
    build(args.input,args.output,args.ledger,args.parquet)
