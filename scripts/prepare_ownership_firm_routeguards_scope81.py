"""Offline expected-content gates for the September firm candidate only.

Supply pinned manifest, 68/transport, 69/out, 70/out, 78/out, 79/final, 80/out
and an unused private directory. Caller must independently authenticate any
physical export and its immutable release binding. No deployment or SQL.
"""
from collections import Counter, defaultdict
from decimal import Decimal
from hashlib import sha1, sha256
from pathlib import Path
import gzip
import json
import sys

MARKET = 'c0811b54fd6a4d4cfc21101471d85b411d124897'
PINS = ['fc7b70f48ad0342b1be63dec0684ebf1ca4fac889b98e704b929695d912ba2b5',
        'ddf593c5dcdeb688406d88ea581c6f14fd7b29621cf36cad7783989ebc9bd202',
        '4f497797007479777c24cc8762c9754081a0f622dfbfb49c423fcf3ed430f6ab',
        '312337fd7a1f08f3684e7d730dabc488eadc325c0497f1c1fbd76e2da092fe41']
NEGATIVE = ['692b931010a0ecf077f920caa08de4fc4a24538ac6b3e8919c3502da800db608',
            'b7a77a658209a6dae489b7df81b85115c22dffa97a94b32354ef765b6ef6235a']
AXES = ('security_id','reporter_id')
PERIOD = '2026-09-30'
TAG = 'ownership-market-20260930-d38c34652f2280ab'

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


def digest(r):
    require(len(r)==11 and r[10]==PERIOD and r[2].startswith('cik:') and
            r[0].startswith('cusip:') and type(r[7]) is int and r[7]>0 and
            isinstance(r[4],str) and isinstance(r[5],str),'firm projection')
    return sha256(line(r)).digest()


def seal(hashes):
    return sha256(b''.join(sorted(hashes))).hexdigest()


def preflight(bundle, receipt_pin, generation, axis, identity, records):
    """Verify one COMPLETE 11-column route. Never infer clearance or return rows."""
    receipt = json.loads(read(bundle/'receipt.json',receipt_pin))
    require(receipt['domain']=='firm' and receipt['generation']==generation==TAG and
            receipt['period']==PERIOD and axis in AXES,'binding')
    path = axis+'.json'
    control = json.loads(read(bundle/path,receipt['files'][path])).get(identity)
    require(control and control['before_paging'],'unknown route')
    hashes = []
    for row in records:
        require(row[AXES.index(axis)*2]==identity,'mixed route')
        hashes.append(digest(row))
    require(len(hashes)==control['rows'] and seal(hashes)==control['sha256'],'route mismatch')
    return control


def source_controls(gates, russell, residual, baseline, first, last):
    index = {}
    for a,j,reporter,security,pin,reasons,rp,sp,direction in rows(gates,baseline,'holds.jsonl'):
        require((a,j) not in index and reasons,'prior collision')
        index[a,j] = [reporter,security,pin,sorted(reasons),rp,sp,direction]
    require(len(index)==baseline['distinct_keys']==130152,'prior coverage')
    increments = []
    for group,meta,legacy in [(russell,first,True),(residual,last,False)]:
        seen = set()
        added = 0
        for x in rows(group,meta,'keys.jsonl'):
            key = (meta['accession'] if legacy else x['accession'],x['ordinal'])
            require(key not in seen,'duplicate ordinal')
            seen.add(key)
            if legacy:
                reporter,security = meta['reporter_id'],x['security_id']
                prior = x['prior_reasons']
                review = set(prior)
                if x['class_review']:
                    review.add('class_review')
                if Decimal(x['attribution']['vote_difference']):
                    review.add('vote_quantity_mismatch')
            else:
                reporter,security = x['reporter'],x['security']
                prior,review = x['prior'],set(x['review'])
                require(set(prior)<=review,'lost reason')
            sp,rp = x['pages']
            old = index.get(key)
            if old:
                require(old[:6]==[reporter,security,x['sha256'],sorted(prior),rp,sp],'prior drift')
                old[3] = sorted(review)
            else:
                require(not prior,'unknown prior')
                if review:
                    index[key] = [reporter,security,x['sha256'],sorted(review),rp,sp,None]
                    added += 1
        require(len(seen)==meta['candidate'],'cohort coverage')
        increments.append(added)
    require(increments==[905,37],'increment drift')
    return index


def negatives(excluded, upstream, groups, transport):
    absent = {}
    def add(a,j,layer,reason):
        require((a,j) not in absent,'negative collision')
        absent[a,j] = [layer,reason]
    for folder,pin,layer in zip([excluded,upstream],NEGATIVE,['market','pre_market']):
        for a,j,reason in map(json.loads,read(folder/'holds.jsonl',pin).splitlines()):
            add(a,j,layer,reason)
    require(Counter(r[1] for r in absent.values() if r[0]=='market')==transport['exclusions'],
            'exclusion census')
    for folder,meta in groups:
        for row in rows(folder,meta,'outside.jsonl'):
            if 'accession' in meta:
                row = [meta['accession']]+row
            add(*row[:2],'outside_source_slice',row[2])
    return absent


def build(manifest,root,excluded,upstream,gates,russell,residual,out):
    raw = manifest.read_bytes()
    require(sha1(b'blob %d\0'%len(raw)+raw).hexdigest()==MARKET,'market manifest')
    market = json.loads(raw)
    info,base,first,last = [json.loads(read(p/'receipt.json',pin)) for p,pin in
                             zip((root,gates,russell,residual),PINS)]
    asset = market['assets']['ownership-firm.parquet']
    require(market['tag']==base['generation']==first['generation']==last['generation']==TAG
            and info['domain']==base['domain']=='firm' and info['period']==market['report_period']==PERIOD
            and asset['sha256']==info['source']==base['source'] and asset['rows']==info['market_rows'],
            'source generation')
    prior = json.loads(read(gates/'routes.json',base['files']['routes.json']))
    rules = source_controls(gates,russell,residual,base,first,last)
    absent = negatives(excluded,upstream,[(gates,base),(russell,first),(residual,last)],info)
    require(not rules.keys() & absent.keys(),'positive and negative')
    routes = {}
    hashes = defaultdict(list)
    direct = Counter()
    exposure = Counter()
    reason_counts = defaultdict(Counter)
    first_hit = {}
    ledger = bytearray()
    revisions = Counter()
    for _,raw in source(root,info):
        r = json.loads(raw.decode())
        key = (r[6],r[7])
        require(key not in absent,'excluded source reappeared')
        hit = rules.pop(key,None)
        if hit:
            require(hit[:3]==[r[2],r[0],sha256(raw).hexdigest()],'source key drift')
            ledger.extend(line([*key,*hit]))
        revisions[r[11]] += 1
        fingerprint = digest(r[:11])
        exposed = r[2] in prior['reporter_id']
        for i,k in enumerate((r[0],r[2])):
            if hit:
                require(list(divmod(len(hashes[k]),137))==hit[5-i],'prior page drift')
                first_hit.setdefault(k,len(hashes[k]))
                reason_counts[k].update(hit[3])
                direct[k] += 1
            if exposed:
                exposure[k] += 1
            hashes[k].append(fingerprint)
    require(not rules and revisions==info['revisions'] and
            sum(revisions.values())+sum(info['exclusions'].values())==asset['rows'],'coverage')
    for axis,name in zip(AXES,['securities.jsonl','reporters.jsonl']):
        table = {}
        expected = read(root/name,info['routing'][name])
        for row in map(json.loads,expected.splitlines()):
            k = row[0]
            n = sum(row[1]) if axis==AXES[0] else row[3]
            items = hashes.pop(k)
            require(len(items)==n and k not in table,'route size')
            old = prior[axis].get(k,{})
            require(old.get('rows',n)==n and old.get('reasons',{}).get('reporter_exposure',0)==exposure[k],
                    'lost exposure')
            for reason,count in old.get('reasons',{}).items():
                require(reason=='reporter_exposure' or reason_counts[k][reason]==count,'lost prior')
            table[k] = dict(rows=n,sha256=seal(items),direct=direct[k],reasons=reason_counts[k],
                            scope68_first_hit=first_hit.get(k),reporter_exposure=exposure[k],
                            before_paging=True,status='hold' if direct[k] or exposure[k] else 'unassessed')
        require(prior[axis].keys()<=table.keys(),'missing route')
        routes[axis] = table
    require(not hashes,'unrouted')
    stats = {}
    for axis,table in routes.items():
        stats[axis] = dict(routes=len(table),affected=sum(x['status']=='hold' for x in table.values()),
            with_direct=sum(bool(direct[k]) for k in table),direct=sum(direct[k] for k in table),
            first_137_miss=sum(first_hit.get(k,-1)>=137 for k in table),
            dependencies=sum(exposure[k] for k in table),rows=sum(x['rows'] for x in table.values()),
            reasons=sum((reason_counts[k] for k in table),Counter()))
    for k in ('direct','dependencies','rows','reasons'):
        require(stats[AXES[0]][k]==stats[AXES[1]][k],'reciprocal census')
    files = {axis+'.json':line(table) for axis,table in routes.items()}
    files['holds.jsonl'] = ledger
    files['negative.jsonl'] = b''.join(line([*k,*v]) for k,v in sorted(absent.items()))
    report = dict(domain='firm',generation=TAG,market_blob=MARKET,period=PERIOD,
        source=info['source'],pins=PINS,negative_pins=NEGATIVE,fields=info['fields'][:11],
        market_rows=asset['rows'],revisions=revisions,axes=stats,negative=Counter(x[0] for x in absent.values()),
        anchors={k:routes[AXES[0]]['cusip:'+k] for k in ('037833100','67066G104','49271V100','78409V104')},
        admitted=0,approved=False,files={k:sha256(v).hexdigest() for k,v in files.items()})
    out.mkdir(mode=0o700)
    for name,data in files.items():
        (out/name).write_bytes(data)
    (out/'receipt.json').write_bytes(line(report))
    print(sha256(line(report)).hexdigest())


if __name__=='__main__':
    build(*map(Path,sys.argv[1:]))
