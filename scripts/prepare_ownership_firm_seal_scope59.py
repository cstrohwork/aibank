"""Private #75 integration inputs only. Never opens a writable database."""
import csv
import gzip
import hashlib
import heapq
import itertools
import json
import sqlite3
import sys
from collections import Counter
from contextlib import closing
from pathlib import Path

BASE = '960d5724d9bf79aff631fd828613221109f0b73ba1c17af46a9d1e69a2619545'
TARGET = '3f9e9ce23ffbdb075ffbbd40bf6c0fb3a0850ab3ce2992eb352a63f007e3f6b5'
MARKET = 'cc7f34de86f30fd11e882d313f02b27c636985246b207b40d759da3ff6c41d42'
PINS = {
    'firm-checkpoint-variance.tsv.gz': '7492c0227ceb4f2cf676f9d5474804dace625e695788c756bf050b6e9727a916',
    'firm-delta-tuple-ledger.json': 'b7ed37a209394575aa778e9a7d2c0ef238d9bd42455c2d5220d01974ed5e26d5',
    'firm-position-disclosure-98.jsonl': '7564b969c620823575045dad2b608180aa8a17cab174e01e3c3ea9a5dfe9710f',
}
FIELDS = ('security_id issuer_name reporter_id reporter_name shares value_usd accession '
          'source_row filing_date source_url report_period revision first_public_filed_on '
          'latest_public_update_on sec_accepted_at raw_sha256').split()
PERIOD = '2026-09-30'
ANCHORS = {'cusip:037833100':9599, 'cusip:49271V100':1393,
           'cusip:67066G104':9509, 'cusip:78409V104':3016}
NULLS = (None,) * 4


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def pin(path, expected):
    with path.open('rb') as f:
        require(hashlib.file_digest(f, 'sha256').hexdigest() == expected, path.name)


def line(obj):
    return (json.dumps(obj, ensure_ascii=False, separators=(',', ':'), sort_keys=True,
                       allow_nan=False) + '\n').encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def key(row):
    return row[6:8]


def inputs(folder):
    for name, expected in PINS.items():
        pin(folder / name, expected)
    variance, changes, evidence = [folder / name for name in PINS]
    with gzip.open(variance, 'rt') as f:
        held = {(r['accession'], int(r['source_row'])): r for r in csv.DictReader(f, delimiter='\t')}
    require(len(held) == 9294, 'held keys')
    clocks = {}
    for c in map(json.loads, evidence.read_bytes().splitlines()):
        k = c['accession'], c['source_row']
        require(c['domain'] == 'firm' and c['portfolio_date'] == PERIOD and k not in clocks,
                'clock domain or duplicate')
        clocks[k] = c
    new = []
    for action, a, n, _, r in json.loads(changes.read_bytes()):
        c = clocks.pop((a, n))
        require(action == 'added' and r['lane'] == 'firm' and (a, n) not in held, 'delta')
        require(all(c[x] == r[x] for x in ('security_id','reporter_id','filing_date'))
                and r['filing_date'] == c['position_first_public_filed_on'] == '2026-12-28'
                and c['position_latest_public_update_on'] is None, 'clock binding')
        r.update(accession=a, source_row=n)
        new.append(tuple(r[x] for x in FIELDS[:11]) + ('original', r['filing_date'], None,
                                                       c['sec_accepted_at'], c['raw_sha256']))
    require(not clocks and len(new) == 98, 'unpaired clocks')
    return held, sorted(new, key=key)


def retained(db, held, new):
    require(db.execute('select domain,period from generation').fetchall() == [('firm', PERIOD)],
            'domain')
    rev = {a:(v,s) for a,v,s in db.execute('select * from filing_revision')}
    require(all(r[6] not in rev for r in new), 'preexisting accession')
    drop = set()
    for k, h in held.items():
        state = h['disposition']
        if state == 'additive_chain_review_hold':
            drop.add(k)
            state = 'effective'
        require(rev[k[0]] == (h['revision'],state), 'revision conflict')
    require(len(drop) == 1126, 'hold denominator')
    blocked = {k[0] for k in held}
    db.execute('pragma mmap_size=1800000000')
    for row in db.execute('select * from positions indexed by source_key order by accession,source_row'):
        a = row[6]
        if a in blocked:
            k = key(row)
            require(k in drop and held[k]['market_security'] == row[0], 'unreviewed held line')
            drop.remove(k)
            continue
        require(rev[a][1] == 'effective', 'revision')
        yield row + (rev[a][0],) + NULLS
    require(not drop, 'missing held line')


def leaves(rows):
    previous = ''
    for a, group in itertools.groupby(rows, lambda r:r[6]):
        require(a > previous, 'accession order')
        previous = a
        h = hashlib.sha256(b'firm/13F/scope59/v1\n')
        count = last = size = proven = 0
        for r in group:
            require(len(r) == 16 and type(r[7]) is int and r[7] > last, 'source ordinal')
            require(r[10] == PERIOD and r[2].startswith('cik:'), 'domain or period')
            if not count:
                identity = r[2], r[8], r[11]
            require(identity == (r[2], r[8], r[11]), 'filing mismatch')
            if r[12:] != NULLS:
                require(r[12] == r[8] and r[13] is None and r[14] and r[15], 'unsupported clock')
                proven += 1
            last = r[7]
            count += 1
            raw = line(r)
            h.update(raw)
            size += len(raw)
        yield (a, *identity, count, proven, size, h.hexdigest())


def windows(records, limit=100000):
    batch = []
    total = 0
    for rec in records:
        require(0 < rec[4] <= limit, 'oversize accession')
        if total + rec[4] > limit:
            yield batch
            batch, total = [], 0
        batch.append(rec)
        total += rec[4]
    if batch:
        yield batch


def compare(rows, expected):
    """Consume ordered native export tuples for one complete window; no partial pass."""
    require(bool(expected), 'empty reference')
    for got, want in itertools.zip_longest(leaves(rows), expected):
        require(got == want, ('firm seal mismatch', (want or got)[0]))


def build(db, folder, out):
    held, new = inputs(folder)
    anchors = Counter()
    def stream():
        for r in heapq.merge(retained(db, held, new), new, key=key):
            if r[0] in ANCHORS:
                anchors[r[0]] += 1
            yield r
    records = list(leaves(stream()))
    require(anchors == ANCHORS and len(records) == 8738 and
            len({r[1] for r in records}) == 8730 and sum(r[4] for r in records) == 3426724
            and sum(r[5] for r in records) == 98, 'denominators')
    parts = []
    for w in windows(records):
        parts.append(dict(low=w[0][0], high=w[-1][0], filings=len(w), rows=sum(r[4] for r in w),
                          clocks=sum(r[5] for r in w), serialized_bytes=sum(r[6] for r in w),
                          sha256=digest(b''.join(map(line,w)))))
    inventory = b''.join(map(line,records))
    receipt = dict(scope='firm-only expected export, no activation', period=PERIOD,
                   target_reference=TARGET, artifact_member=BASE, market_manifest=MARKET,
                   input_sha256=PINS, fields=FIELDS, anchors=dict(anchors), windows=parts,
                   accessions_sha256=digest(inventory), revision_rows={
                       v:sum(r[4] for r in records if r[3]==v) for v in sorted({r[3] for r in records})},
                   held=dict(Counter(r['disposition'] for r in held.values())))
    out.mkdir()
    (out/'accessions.jsonl').write_bytes(inventory)
    (out/'receipt.json').write_bytes(line(receipt))
    print(digest(line(receipt)))


RECEIPT = '584ed54275b0905570bda4fe67ced90aea17ab320d80afe4696813c49ee2b4ee'


def reference(folder, window):
    pin(folder/'receipt.json', RECEIPT)
    meta = json.loads((folder/'receipt.json').read_bytes())
    data = (folder/'accessions.jsonl').read_bytes()
    require(digest(data) == meta['accessions_sha256'], 'inventory')
    records = [tuple(json.loads(s)) for s in data.splitlines()]
    if window == 'all':
        return records
    i = int(window)
    require(1 <= i <= len(meta['windows']), 'window number')
    w = meta['windows'][i-1]
    part = [r for r in records if w['low'] <= r[0] <= w['high']]
    require(digest(b''.join(map(line,part))) == w['sha256'], 'window digest')
    return part


def verify_export(rows, folder, window):
    records = reference(folder, window)
    compare(rows, records)
    return dict(window=window, filings=len(records), rows=sum(r[4] for r in records),
                receipt=RECEIPT, scope='ordered firm tuple match only')


if __name__ == '__main__':
    if sys.argv[1] == 'verify':
        _, _, folder, window = sys.argv
        print(json.dumps(verify_export((tuple(json.loads(s)) for s in sys.stdin.buffer),
                                      Path(folder), window)))
    else:
        src, folder, out = map(Path, sys.argv[1:])
        pin(src, BASE)
        with closing(sqlite3.connect(src.resolve().as_uri()+'?immutable=1&mode=ro', uri=True)) as db:
            build(db, folder, out)
