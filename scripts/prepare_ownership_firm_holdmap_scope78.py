"""Offline firm-only review map. No implied clearance for unmarked positions.

Inputs: Scope68/transport Scope72/out Scope74/out Scope76/review Scope77/out
        lead-actual-receipt.json two-normalized-files-dir new-output-dir
"""
from collections import Counter, defaultdict
from decimal import Decimal
from hashlib import sha1, sha256
from pathlib import Path
import gzip
import json
import sys

PINS = {
    'transport':'fc7b70f48ad0342b1be63dec0684ebf1ca4fac889b98e704b929695d912ba2b5',
    'value':'69b9830f252c867b31bd25c3bf384390a3ff15e9c86c8d5a3b88958d8514a84c',
    'revision':'289bef1f52859bcb2bda7f050b8fbd10e8d38899e24d362442d1755c0407b48b',
    'cover':'48bd96b3ea167cb5709b58850cf9c914dbc0db6a1260d07ecdec60d8437ee190',
    'instrument':'97d8ca8423c535ccc00155f0ed126cde28c2a3ec7f79fdb9fb323ea25cac1ede',
    'lead':'08edf5648af0aa45eb7c882ccf402e9df60747bfee4faec953f7892c7b225d8b'}
HRT = '0001475597-26-000249'
GWK = '0001082917-26-000006'
DATE = '2026-09-30'
AXES = ('security_id','reporter_id')
WIDTH = 137


def require(ok, why):
    if not ok:
        raise ValueError(why)


def line(obj):
    return (json.dumps(obj, sort_keys=True, separators=(',',':'), allow_nan=False)+'\n').encode()


def read(path, pin):
    data = path.read_bytes()
    require(sha256(data).hexdigest() == pin, path.name)
    return data


def rows(folder, receipt, name):
    return map(json.loads, read(folder/name, receipt['files'][name]).splitlines())


def source(root, info):
    for part, meta in enumerate(info['parts']):
        h, n = sha256(), 0
        for chunk in meta['chunks']:
            data = gzip.decompress(read(root/chunk['file'], chunk['sha256_gz']))
            require(sha256(data).hexdigest() == chunk['sha256_plain'] and
                    n == chunk['offset'], 'chunk')
            h.update(data)
            for raw in data.splitlines(keepends=True):
                yield part, raw
                n += 1
            require(n == chunk['offset']+chunk['rows'], 'chunk count')
        require(n == meta['rows'] and h.hexdigest() == meta['sha256_plain'], 'range')


def bind(index, key, security, digest, reason):
    entry = index.setdefault(key, [security, digest, set()])
    require(entry[:2] == [security, digest] and reason not in entry[2], 'hold collision')
    entry[2].add(reason)


def controls(value, revision, cover, instrument, meta, lead):
    index, positions, flags = {}, {}, {}
    for a,j,cik,sec,part,why,pin in rows(value,meta['value'],'keys.jsonl'):
        require(why in ('low_1000','high_1000'), 'valuation type')
        flags[a,j] = (cik,part,why)
        bind(index,(a,j),sec,pin,'valuation_flag')
    require(len(index) == 128934, 'valuation denominator')
    for item in rows(revision,meta['revision'],'keys.jsonl'):
        key = tuple(item['key'])
        require(item['valuation_flag'] == (key in index), 'revision overlap')
        for reason in ('cover_hold','lineage_hold'):
            if item[reason]:
                bind(index,key,item['security_id'],item['candidate_sha256'],reason)
    for a,j,cusip,pin,flag,tags in rows(cover,meta['cover'],'valuation_veto.jsonl'):
        require(flag == ((a,j) in index), 'cover overlap')
        bind(index,(a,j),'cusip:'+cusip,pin,'filing_value')
    new = {(x['accession'],x['ordinal']):x for x in lead['additional_instrument_review']}
    invalid = {(x['accession'],x['ordinal']):x['literal_cusip']
               for x in lead['invalid_source_keys_absent']}
    require(len(new) == 16 and len(invalid) == 1158, 'raw keys')
    absent = {}
    for x in rows(instrument,meta['instrument'],'ledger.jsonl'):
        key = (x['accession'],x['ordinal'])
        if x['disposition'] == 'invalid_cusip_outside_candidate':
            require(invalid.pop(key) == x['cusip'] and key not in index, 'outside')
            absent[key] = x['cusip']
            continue
        if x['evidence'] == 'normalized_only':
            r = new.pop(key)
            require(r['explicit_put_call_element_present'] is False and
                    [r['literal_cusip'],r['class'],r['issuer'],r['reported_shares'],
                     r['reported_value'],r['source_line_sha256']] ==
                    [x['cusip'],x['class_literal'],x['issuer'],x['shares'],
                     x['value'],x['source_line_sha256']], 'raw instrument')
        else:
            require(x['evidence']=='raw_confirmed' and x['xml_element_present'] is False,
                    'missing XML proof')
        positions[key] = x['positions']
        bind(index,key,x['security_id'],x['source_line_sha256'],'instrument_review')
    require(not new and not invalid and len(positions)==98, 'instrument coverage')
    return index, positions, absent, flags


def originals(folder, lead, absent):
    pending, rejected = {}, []
    for a in (HRT,GWK):
        ref = lead['original_source_reports'][a]
        data = (folder/(a+'.json.gz')).read_bytes()
        require(sha1(b'blob %d\0'%len(data)+data).hexdigest()==ref['normalized_git_blob'], 'blob')
        d = json.loads(gzip.decompress(data))
        require(d['cik']==ref['cik'] and d['accession']==ref['accession']==a
                and d['filing_date']==ref['filed_as_of'] and d['source']==ref['source']
                and d['report_date']==ref['portfolio_date']==DATE and d['form']==ref['form']=='13F-HR'
                and len(d['holdings'])==ref['matched_ordinals']==ref['cover_rows']==ref['table_rows']
                and sum(h['value_usd'] for h in d['holdings'])==ref['table_value_literal']
                and ref['cover_value_literal']==ref['table_value_literal']*(1000 if a==HRT else 1),
                'filing')
        for j,h in enumerate(d['holdings'],1):
            if (a,j) in absent:
                require(a==HRT and absent.pop((a,j))==h['cusip'], 'invalid identifier')
                rejected.append([a,j,'invalid_cusip',h])
            elif Decimal(h['shares'])==0:
                require(a==GWK and h['value_usd']==0, 'unexpected zero')
                rejected.append([a,j,'zero_shares',h])
            else:
                pending[a,j] = h
    require(not absent and Counter(a for a,j in pending)=={HRT:3540,GWK:1384}, 'original census')
    return pending,rejected


def exact(r, h, ref):
    require(r[0]=='cusip:'+h['cusip'] and r[2]=='cik:'+ref['cik']
            and r[8:12]==[ref['filed_as_of'],ref['source'],DATE,'original']
            and h['share_type']=='SH' and not h['put_call']
            and Decimal(r[4])==Decimal(h['shares']) and Decimal(r[5])==Decimal(str(h['value_usd'])),
            'original tuple')


def finish(route, control):
    require(route['n']==control['rows'] and route['direct']==control['direct'], 'route counts')
    pages = (route['n']+WIDTH-1)//WIDTH
    result = dict(rows=route['n'], pages=pages, reasons=dict(route['reasons']),
                  prior_status=control['status'], before_paging=True,
                  pages_with_hits={k:sorted(v) for k,v in route['hits'].items()})
    if control['reporter_exposure']:
        result['reasons']['reporter_exposure'] = control['reporter_exposure']
    return result


def build(root, value, revision, cover, instrument, proof, norm, out):
    folders = [root,value,revision,cover,instrument]
    meta = {k:json.loads(read(p/'receipt.json',PINS[k])) for k,p in zip(PINS,folders)}
    info = meta['transport']
    lead = json.loads(read(proof,PINS['lead']))
    require(info['domain']=='firm' and info['period']==DATE and
            meta['instrument']['source']==info['source'] and
            lead['scope77_receipt']==PINS['instrument'], 'generation')
    rules, positions, absent, flags = controls(value,revision,cover,instrument,meta,lead)
    pending,rejected = originals(norm,lead,absent)
    controls72 = json.loads(read(value/'routes.json',meta['value']['files']['routes.json']))
    routes = {axis:{k:dict(n=0,direct=0,reasons=Counter(),hits=defaultdict(set))
                    for k in rs} for axis,rs in controls72.items()}
    combos, sources, total = Counter(), Counter(), 0
    ledger, pairs = bytearray(), bytearray()
    for part,raw in source(root,info):
        r = json.loads(raw.decode())
        total += 1
        a,j = key = (r[6],r[7])
        item = rules.pop(key,None)
        reasons = item[2] if item else set()
        digest = sha256(raw).hexdigest() if item or a in (HRT,GWK) else None
        if item:
            require(item[:2]==[r[0],digest], 'key fingerprint')
        if a in (HRT,GWK):
            require(key in pending, 'duplicate or outside original')
            h = pending.pop(key)
            exact(r,h,lead['original_source_reports'][a])
            if a==HRT:
                reasons.add('filing_value')
                sources['hrt_direct' if 'valuation_flag' in reasons else 'hrt_increment'] += 1
            pairs.extend(line([a,j,digest,r,h,sorted(reasons)]))
        slots = {}
        for axis,k in (('security_id',r[0]),('reporter_id',r[2])):
            route = routes[axis][k]
            if reasons:
                page,slot = divmod(route['n'],WIDTH)
                slots[axis] = [page,slot]
                route['reasons'].update(reasons)
                route['direct'] += 'valuation_flag' in reasons
                for reason in reasons:
                    route['hits'][reason].add(page)
            route['n'] += 1
        if reasons:
            if 'instrument_review' in reasons:
                require(slots==positions.pop(key), 'reciprocal drift')
            flag = flags.pop(key,None)
            require(not flag or flag[:2]==(r[2],part), 'flag binding')
            combos['+'.join(sorted(reasons))] += 1
            ledger.extend(line([a,j,r[2],r[0],digest,sorted(reasons),
                                slots['reporter_id'],slots['security_id'],flag[2] if flag else None]))
    require(not flags and not rules and not pending and not positions and total==meta['instrument']['candidate']
            and sources=={'hrt_direct':2619,'hrt_increment':921}, 'incomplete')
    result, stats = {}, {}
    for axis,rs in routes.items():
        group = {k:finish(v,controls72[axis][k]) for k,v in rs.items()}
        result[axis] = {k:v for k,v in group.items() if v['reasons']}
        stats[axis] = {}
        for reason in ('valuation_flag','filing_value','instrument_review','lineage_hold','cover_hold'):
            affected = [v for v in group.values() if reason in v['reasons']]
            stats[axis][reason] = dict(routes=len(affected), keys=sum(v['reasons'][reason] for v in affected),
                first_page_misses=sum(0 not in v['pages_with_hits'][reason] for v in affected),
                pages_without_hit=sum(v['pages']-len(v['pages_with_hits'][reason]) for v in affected))
    require({k:v['keys'] for k,v in stats[AXES[0]].items()}==
            {k:v['keys'] for k,v in stats[AXES[1]].items()}, 'axis mismatch')
    files = {'holds.jsonl':ledger,'originals.jsonl':pairs,'outside.jsonl':b''.join(map(line,rejected)),
             'routes.json':line(result),'reports.json':line(lead['original_source_reports'])}
    receipt = dict(domain='firm',period=DATE,pins=PINS,generation=meta['instrument']['generation'],
                   source=info['source'],market_rows=info['market_rows'],candidate=total,
                   prior_holds=meta['value']['held'],combinations=combos,distinct_keys=sum(combos.values()),
                   original_matches=4924, outside=Counter(r[2] for r in rejected), hrt=sources,
                   width=WIDTH, axes=stats, anchors={k:result['security_id']['cusip:'+k]['reasons']
                   for k in ('037833100','49271V100','67066G104','78409V104')},
                   admitted=0,removed=0,approved=False,
                   files={k:sha256(v).hexdigest() for k,v in files.items()})
    out.mkdir(mode=0o700)
    for name,data in files.items():
        (out/name).write_bytes(data)
    (out/'receipt.json').write_bytes(line(receipt))
    print(sha256(line(receipt)).hexdigest())


if __name__=='__main__':
    build(*map(Path,sys.argv[1:]))
