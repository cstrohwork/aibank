"""Build four private firm-only input streams, never a database or a release."""
from collections import Counter, defaultdict
from itertools import groupby
from pathlib import Path
import gzip
import hashlib
import json
import sys

if __package__:
    from . import prepare_ownership_firm_seal_scope59 as seal
else:
    import prepare_ownership_firm_seal_scope59 as seal

need = seal.require
MARKET = '62c2ca2b4d48ff81fef176790933c56368db4db2dcb8619f1909de70f077409c'
INDEX = '20b720f359671124213c3746331b82127e883e3d083d7c84ad7d294418f37f82'
PRIOR = '36a4e76ff35bd42843837abe75be4959e488f7e0009b3ebbbed46e1a7fe232bc'


def inventory(folder):
    seal.pin(folder/'accessions.jsonl', INDEX)
    seal.pin(folder/'prior.jsonl', PRIOR)
    held, new = seal.inputs(folder)
    leaves = defaultdict(list)
    excluded = list(map(json.loads, (folder/'prior.jsonl').read_bytes().splitlines()))
    for leaf in map(json.loads, (folder/'accessions.jsonl').read_bytes().splitlines()):
        leaves[leaf[1]].append(tuple(leaf))
    need(len(excluded) == 97 and len(leaves) == 8730, 'baseline')
    return leaves, held, {seal.key(row):row for row in new}, list(map(tuple, excluded))


def ranges(weights, parts=4):
    """Contiguous CIK ranges keep every revision of one reporter together."""
    need(len(weights) >= parts and min(weights.values()) > 0, 'empty range')
    mass = sum(weights.values())
    offset = part = 0
    for i, (reporter, n) in enumerate(sorted(weights.items())):
        if part < parts-1 and (offset*parts >= mass*(part+1)
                              or len(weights)-i == parts-part-1):
            part += 1
        yield reporter, part
        offset += n


def normalize(rows, held, clocks, revisions, rejects):
    for lane, *values in rows:
        row = tuple(values)
        need(lane == 'firm' and row[10] == seal.PERIOD and type(row[7]) is int, 'scope')
        k = seal.key(row)
        if k in held:
            h = held.pop(k)
            need(h['market_security'] == row[0], 'held security')
            rejects[h['disposition']] += 1
            continue
        clock = clocks.pop(k, None)
        item = row + (revisions[row[6]],) + (clock[12:] if clock else seal.NULLS)
        need(not clock or item == clock, 'clock key mismatch')
        yield item


def check_group(group, expected, quarantine):
    seal.compare(group, expected)
    if group[0][2] == quarantine[0][2]:
        need(group == quarantine, 'attribution hold must match whole reporter')
        return False
    return True


def batches(source):
    import duckdb
    query = ('SELECT lane,' + ','.join(seal.FIELDS[:11]) +
             ' FROM read_parquet(?) ORDER BY reporter_id, accession, source_row')
    result = duckdb.execute(query, [str(source)])
    while block := result.fetchmany(16384):
        yield from block


def plan(counts, start, size):
    """Return part, local offset and limit for one security in #617 order."""
    need(len(counts) == 4 and all(type(n) is int and n >= 0 for n in counts)
         and type(start) is int and type(size) is int and start >= 0 and size > 0, 'page')
    for i, n in enumerate(counts):
        take = min(max(n-start, 0), size)
        if take:
            yield i, start, take
            size -= take
        start = max(0, start-n)
        if not size:
            return


def build(folder, source, out):
    seal.pin(source, MARKET)
    leaves, held, clocks, quarantine = inventory(folder)
    weights = {r:sum(x[6] for x in ll) for r,ll in leaves.items() if r != quarantine[0][2]}
    route = dict(ranges(weights))
    revisions = {x[0]:x[3] for ll in leaves.values() for x in ll}
    rejects, revs = Counter(), Counter()
    rows = normalize(batches(source), held, clocks, revisions, rejects)
    out.mkdir()
    securities = defaultdict(lambda:[0]*4)
    parts = []
    groups = iter(groupby(rows, lambda x:x[2]))
    seen_hold = False
    with (out/'reporters.jsonl').open('xb') as roster:
        for i in range(4):
            target = out/f'firm-{i}.jsonl.gz'
            h = hashlib.sha256()
            total = size = proven = 0
            reporters = [r for r in route if route[r] == i]
            with target.open('xb') as raw, gzip.GzipFile(filename='', fileobj=raw, mode='wb',
                                                       mtime=0, compresslevel=2) as stream:
                for expected in reporters:
                    while True:
                        reporter, batch = next(groups)
                        items = list(batch)
                        if check_group(items, leaves.pop(reporter), quarantine):
                            break
                        seen_hold = True
                        rejects['attribution_review'] += len(items)
                    need(reporter == expected, 'reporter range')
                    items.sort(key=lambda x:(x[0],x[6],x[7]))
                    lines = []
                    for row in items:
                        securities[row[0]][i] += 1
                        revs[row[11]] += 1
                        proven += row[12] is not None
                        lines.append(seal.line(row))
                    payload = b''.join(lines)
                    stream.write(payload)
                    roster.write(seal.line([reporter,i,total,len(items),seal.digest(payload)]))
                    h.update(payload)
                    total += len(items)
                    size += len(payload)
            need(size < 300_000_000, 'serialized input budget exceeded')
            parts.append(dict(file=target.name, first=reporters[0], last=reporters[-1],
                              reporters=len(reporters), rows=total, clocked=proven,
                              bytes_plain=size, sha256_plain=h.hexdigest(),
                              bytes_gz=target.stat().st_size, sha256_gz=seal.digest(target.read_bytes())))
    need(next(groups,None) is None and seen_hold and not leaves and not held and not clocks, 'unmatched')
    need(sum(revs.values()) == 3426627 and sum(rejects.values()) == 9391
         and sum(p['clocked'] for p in parts) == 98, 'reconciliation')
    with (out/'securities.jsonl').open('xb') as f:
        for k,v in sorted(securities.items()):
            f.write(seal.line([k,v]))
    receipt = dict(domain='firm', period=seal.PERIOD, fields=seal.FIELDS, source=MARKET,
                   predecessor=seal.TARGET, admitted=0, production_approved=False,
                   market_rows=3436018, exclusions=dict(rejects), revisions=dict(revs),
                   parts=parts, securities=len(securities), reporters=len(route),
                   anchors={k:securities[k] for k in seal.ANCHORS},
                   routing={p.name:seal.digest(p.read_bytes()) for p in out.glob('*.jsonl')})
    (out/'receipt.json').write_bytes(seal.line(receipt))


if __name__ == '__main__':
    build(*map(Path,sys.argv[1:]))
