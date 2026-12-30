"""Offline Sep30 firm review exceptions for #75. Never correct or admit a value.

python scripts/prepare_ownership_firm_units_scope71.py SCOPE68 NORMALIZED NEW_DIRECTORY
"""
from collections import Counter, defaultdict
from decimal import Decimal
from hashlib import sha256
from itertools import groupby
from pathlib import Path
import gzip
import json
import sys

PIN = 'fc7b70f48ad0342b1be63dec0684ebf1ca4fac889b98e704b929695d912ba2b5'
ANCHORS = {'037833100':'AAPL', '49271V100':'KDP', '67066G104':'NVDA', '78409V104':'SPGI'}


def require(ok, why):
    if not ok:
        raise ValueError(why)


def checked(path, expected):
    data = path.read_bytes()
    require(sha256(data).hexdigest() == expected, path.name)
    return data


def encode(obj):
    return (json.dumps(obj, sort_keys=True, separators=(',', ':')) + '\n').encode()


def rows(root, receipt):
    for i, part in enumerate(receipt['parts']):
        for chunk in part['chunks']:
            raw = gzip.decompress(checked(root/'transport'/chunk['file'], chunk['sha256_gz']))
            require(sha256(raw).hexdigest() == chunk['sha256_plain'], 'stream')
            lines = raw.decode().splitlines()
            require(len(lines) == chunk['rows'], 'count')
            for line in lines:
                yield i, json.loads(line)


def amount(s):
    whole, tail = s.split('.')
    require(whole.isdigit() and tail.isdigit() and len(tail) == 12, 'amount')
    return int(whole + tail)


def price(r):
    require(len(r) == 16 and r[0].startswith('cusip:') and r[2].startswith('cik:')
            and r[10] == '2026-09-30' and r[11] in ('original','add','replace'), 'scope')
    shares, usd = amount(r[4]), amount(r[5])
    if not shares:
        return -1
    if not usd:
        return 0
    # Integer nanodollars per share, nearest half up. Keep tiny positives distinct.
    return max(1, (usd * 10**9 + shares//2) // shares)


def reference(prices):
    if len(prices) < 20:
        return None
    mid = sorted(prices)[(len(prices)-1)//2]
    support = sum(abs(x-mid)*50 <= mid for x in prices)
    if support*5 < 4*len(prices):
        return None
    return mid, support, len(prices)


def classify(p, ref):
    if p < 0:
        return 'zero_quantity'
    if p == 0:
        return 'zero_value'
    if ref is None:
        return 'no_consensus'
    mid = ref[0]
    if abs(1000*p-mid)*20 <= mid:
        return 'low_1000'
    if abs(p-1000*mid)*20 <= 1000*mid:
        return 'high_1000'
    return 'outside_bands'


SEAL = 'ff571cc61e9fb6baf484640b90c1337f8e06a256619173350ee9fa79cdc63504'


def load_normalized(folder):
    blobs = {p.name:p.read_bytes() for p in sorted(folder.glob('*.json.gz'))}
    seal = ''.join(f'{sha256(b).hexdigest()}  normalized/{name}\n' for name,b in blobs.items())
    require(sha256(seal.encode()).hexdigest() == SEAL, 'normalized seal')
    result = {}
    for name, data in blobs.items():
        d = json.loads(gzip.decompress(data))
        acc = d['accession']
        require(name == acc+'.json.gz' and d['value_unit'] == 'USD'
                and d['report_date'] == '2026-09-30' and d['manager_cik'] == d['cik'], 'metadata')
        result[acc] = d
    return result


def match(d, r):
    revision = {('13F-HR',''):'original', ('13F-HR/A','NEW HOLDINGS'):'add',
                ('13F-HR/A','RESTATEMENT'):'replace'}[d['form'],d['amendment_type']]
    require(1 <= r[7] <= len(d['holdings']), 'ordinal')
    h = d['holdings'][r[7]-1]
    require((r[6],r[2],r[8],r[9],r[10],r[11]) ==
            (d['accession'],'cik:'+d['manager_cik'],d['filing_date'],d['source'],
             d['report_date'],revision), 'lineage')
    require(h['share_type'] == 'SH' and not h['put_call'] and r[0] == 'cusip:'+h['cusip']
            and Decimal(r[4]) == Decimal(str(h['shares']))
            and Decimal(r[5]) == Decimal(str(h['value_usd'])), ('economic tuple',r[6:8]))


def build(root, normalized, dest):
    files = load_normalized(normalized)
    checks = defaultdict(Counter)

    receipt = json.loads(checked(root/'transport/receipt.json', PIN))
    held = [json.loads(x) for x in checked(root/'hold.jsonl', receipt['hold_sha256']).splitlines()]
    keys = {(r[6], r[7]) for r in held}
    require(len(keys) == len(held) == 215, 'partial holds')
    # One observation per CIK and CUSIP. Omit multi-line reporters for that
    # security. Grouped transport permits dropping per-reporter state immediately.
    pools = defaultdict(list)
    seen = set()
    for reporter, group in groupby(rows(root, receipt), lambda x:x[1][2]):
        require(reporter not in seen, 'reporter split')
        seen.add(reporter)
        local = {}
        for _, r in group:
            p = price(r)
            local[r[0]] = None if r[0] in local else p
        for sec, p in local.items():
            if p and p > 0:
                pools[sec, int(reporter[-1])%2].append(p)
    refs = {k:reference(v) for k,v in pools.items()}
    del pools
    dest.mkdir()
    counts = defaultdict(Counter)
    anchors = defaultdict(Counter)
    stats = defaultdict(Counter)
    hits = defaultdict(list)
    with (dest/'exceptions.jsonl').open('xb') as f:
        def check(i, r):
            key = r[6], r[7]
            require((key in keys) == (i < 0), 'held overlap')
            parity = 1-int(r[2][-1])%2
            ref = refs.get((r[0], parity))
            p = price(r)
            reason = classify(p, ref)
            lane = 'partial_hold' if i < 0 else 'range'+str(i)
            if r[6] in files:
                match(files[r[6]], r)
                checks[r[6]][reason] += 1
            counts[lane][reason] += 1
            acc = lane, r[6], r[2], r[11]
            stats[acc][reason] += 1
            if r[0][6:] in ANCHORS:
                anchors[lane+'/'+ANCHORS[r[0][6:]]][reason] += 1
            if reason in ('low_1000','high_1000'):
                hits[acc].append(r[7])
                f.write(encode(dict(lane=lane, reason=reason, source=r, nano_usd_per_share=p,
                                    peer_cik_parity=parity, peer_median=ref[0],
                                    peers_within_2pct=ref[1], peers=ref[2])))
        for i,r in rows(root, receipt):
            check(i,r)
        for r in held:
            check(-1,r)
    for i,part in enumerate(receipt['parts']):
        require(sum(counts['range'+str(i)].values()) == part['rows'], 'range size')
    with (dest/'accessions.jsonl').open('xb') as f:
        for acc,c in sorted(stats.items()):
            f.write(encode([*acc,dict(c),sorted(hits.get(acc,[]))]))
    require(set(files) == set(checks), 'incomplete normalized check')
    result = dict(normalized_seal=SEAL, normalized_checks=checks, scope68=PIN, partial_hold=receipt['hold_sha256'], fields=receipt['fields'],
                  counts=counts, anchors=anchors, admitted=0, changed=0,
                  files={p.name:sha256(p.read_bytes()).hexdigest() for p in sorted(dest.iterdir())})
    (dest/'receipt.json').write_bytes(encode(result))


if __name__ == '__main__':
    build(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
