"""Join 48 retained 13F originals to current firm keys. Offline review only.

Usage: script INPUT SCOPE68/transport SCOPE72/out NEW
INPUT contains pins.json, manifest.json and norm/*.json.gz.
"""
from collections import Counter, defaultdict
from decimal import Decimal
from hashlib import sha256, sha1
from pathlib import Path
import gzip
import json
import sys

if __package__:
    from .build_identity_master import cusip_valid
else:
    from build_identity_master import cusip_valid

BASE = 'fc7b70f48ad0342b1be63dec0684ebf1ca4fac889b98e704b929695d912ba2b5'
FLAGS = '69b9830f252c867b31bd25c3bf384390a3ff15e9c86c8d5a3b88958d8514a84c'
MARKET = '057c97d047df76640e163a929bfcfc3910500e4fba31c10f71eb492e5fdf035d'
PINS = '7b6ba89807be0fa85dd25913badf646a1386fe645c992f89c5df2c52a8c43629'
ANCHORS = ('037833100','49271V100','67066G104','78409V104')


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def line(obj):
    return (json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False)+'\n').encode()


def read(p, pin):
    b = p.read_bytes()
    need(sha256(b).hexdigest()==pin, p.name)
    return b


def validate(m, t):
    asset = m['assets']['ownership-firm.parquet']
    need(m['report_period']==t['period']=='2026-09-30' and t['domain']=='firm'
         and asset['sha256']==t['source'] and asset['rows']==t['market_rows']
         and m['outcomes_firm']['published']==asset['rows'], 'market drift')


def match(d,h,r):
    need((r[2],r[6],*r[8:12]) == ('cik:'+d['cik'],d['accession'],d['filing_date'],
         d['source'],d['report_date'],'original'), 'identity')
    need(cusip_valid(h['cusip']) and r[0]=='cusip:'+h['cusip'] and not h['put_call'] and h['share_type']=='SH'
         and Decimal(r[4])==Decimal(str(h['shares'])) and
         Decimal(r[5])==Decimal(str(h['value_usd'])), 'source mismatch')


def reason(h):
    if h['put_call'] or h['share_type']!='SH':
        return 'outside_share_instrument'
    if Decimal(str(h['shares']))<=0 or Decimal(str(h['value_usd']))<0:
        return 'nonpositive_shares_or_negative_value'
    if not cusip_valid(h['cusip']):
        return 'invalid_cusip'
    return 'unmatched_share_review'


def holds(h, group):
    tags = []
    if not h['class'].strip():
        tags.append('missing_class')
    if len(group)>1:
        tags.append('multiple_lines')
        for name in ('class','issuer'):
            if len({x[name].strip().upper() for x in group})>1:
                tags.append('different_'+name)
    return tags


def blocks(root, meta, ids):
    data = read(root/'reporters.jsonl',meta['routing']['reporters.jsonl'])
    chunk_name, lines = None, None
    for cik,i,off,n,pin in map(json.loads,data.splitlines()):
        if cik not in ids:
            continue
        block = []
        for ch in meta['parts'][i]['chunks']:
            start = ch['offset']
            lo, hi = max(0,off-start), min(ch['rows'],off+n-start)
            if hi<=lo:
                continue
            if chunk_name!=ch['file']:
                chunk_name = ch['file']
                b = gzip.decompress(read(root/chunk_name,ch['sha256_gz']))
                need(sha256(b).hexdigest()==ch['sha256_plain'], 'chunk')
                lines = b.splitlines(keepends=True)
                del b
            block.extend(lines[lo:hi])
        need(len(block)==n and sha256(b''.join(block)).hexdigest()==pin, 'block')
        yield cik,i,block


def build(inp,root,flags,out):
    market = json.loads(read(inp/'manifest.json',MARKET))
    meta = json.loads(read(root/'receipt.json',BASE))
    validate(market,meta)
    screen = json.loads(read(flags/'receipt.json',FLAGS))
    need(screen['scope68']==BASE,'screen')
    pins = json.loads(read(inp/'pins.json',PINS))
    def entries(name):
        return map(json.loads,read(flags/name,screen['files'][name]).splitlines())
    ids = {c:a for c,a,*_ in entries('accessions.jsonl') if a in pins}
    need(len(ids)==len(pins)==48,'population')
    pending = {(a,j):(c,s,i,flag,pin) for a,j,c,s,i,flag,pin in entries('keys.jsonl') if a in pins}
    need(len(pending)==51311,'flags')
    ledger, reverse, census, totals, anchors = [], [], {}, Counter(), defaultdict(Counter)
    conflicts = []
    for cik,i,block in blocks(root,meta,ids):
        a = ids[cik]
        b = (inp/'norm'/(a+'.json.gz')).read_bytes()
        need(sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()==pins[a], 'normalized blob')
        d = json.loads(gzip.decompress(b))
        need(d['form']=='13F-HR' and d['cik']==d['manager_cik'] and d['accession']==a
             and d['value_unit']=='USD' and d['report_date']==meta['period'] and a not in census,
             'original')
        rows, groups, stats = {}, defaultdict(list), Counter()
        for raw in block:
            r = json.loads(raw)
            j = r[7]
            need(r[6]==a and j not in rows and 1<=j<=len(d['holdings']), 'ordinal')
            h = d['holdings'][j-1]
            match(d,h,r)
            pin = sha256(raw).hexdigest()
            flag = pending.pop((a,j),None)
            if flag:
                need(flag==(cik,r[0],i,'low_1000',pin),'flag')
            rows[j] = (pin,bool(flag))
            groups[h['cusip']].append(h)
        for j,h in enumerate(d['holdings'],1):
            pin, flagged = rows.get(j,(None,False))
            status = ('flag' if flagged else 'other_candidate') if pin else reason(h)
            tags = holds(h,groups[h['cusip']]) if pin else []
            stats[status]+=1
            if pin:
                reverse.append(['cusip:'+h['cusip'],cik,a,j,pin])
                if h['cusip'] in ANCHORS:
                    anchors[h['cusip']][status]+=1
                stats.update(tags)
                if any(t.startswith('different_') for t in tags):
                    conflicts.append([a,j,cik,h['cusip'],h['issuer'],h['class'],tags,pin,flagged])
                if tags:
                    stats['held_subset']+=1
                    stats['flagged_held_subset']+=int(flagged)
            ledger.append([a,j,h['cusip'],h['issuer'],h['class'],h['share_type'],h['put_call'],
                           h['shares'],h['value_usd'],status,tags,pin])
        totals.update(stats)
        census[a] = dict(reporter=cik,source=d['source'],filing_date=d['filing_date'],
                         normalized_sha256=sha256(b).hexdigest(),git_blob=pins[a],counts=stats,
                         source_rows=len(d['holdings']),candidate=len(rows))
    need(not pending and len(census)==48 and len(reverse)==57011,'coverage')
    receipt = dict(market=MARKET,source_revision=market['source_revision'],tag=market['tag'],
                   domain='firm',period=meta['period'],scope68=BASE,scope72=FLAGS,pins=PINS,
                   filings=census,counts=totals,anchors=anchors,files={},admitted=0,
                   source_rows=len(ledger),candidate_rows=len(reverse),approved=False)
    out.mkdir()
    for name, rows in [('ledger',ledger),('reverse',sorted(reverse)),('conflicts',conflicts)]:
        p = out/(name+'.jsonl')
        payload = b''.join(map(line,rows))
        p.write_bytes(payload)
        receipt['files'][p.name]=sha256(payload).hexdigest()
        read(p,receipt['files'][p.name])
    (out/'receipt.json').write_bytes(line(receipt))


if __name__=='__main__':
    build(*map(Path,sys.argv[1:]))
