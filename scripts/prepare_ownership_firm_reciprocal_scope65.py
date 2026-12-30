"""Firm-only expected logical pages for #75. Offline content, never access approval.

build PARQUET SCOPE64_INPUT SCOPE62_PROPOSAL OUTPUT
check OUTPUT TRUSTED_SHA256 security_id|reporter_id KEY < pages.jsonl
Each input line is [array of reader dictionaries, boolean more]. Unknown keys fail.
"""
from collections import Counter
from hashlib import sha256
import gzip
import json
from pathlib import Path
import sys

if __package__:
    from . import prepare_ownership_firm_pages_scope64 as prior
else:
    import prepare_ownership_firm_pages_scope64 as prior

seal = prior.seal
need = seal.require
WIDTH = 137
FIELDS = ('security_id reported_issuer reporter_id reporter_name quantity value_usd accession '
          'source_row filing_date source_url report_date native_currency '
          'position_first_public_filed_on position_latest_public_update_on sec_accepted_at').split()


def project(row):
    need(len(row) == 16 and row[10] == seal.PERIOD and type(row[7]) is int and row[7] > 0,
         'firm source row')
    return tuple(row[:11]) + (None,) + tuple(row[12:15])


class Route:
    def __init__(self, axis, key):
        self.scope = ('firm', seal.PERIOD, axis, key)
        self.frames = []
        self.last = None
        self.count = 0
        self.reset()

    def reset(self):
        self.h = sha256(seal.line(['scope65/v1', self.scope, WIDTH, self.count, self.last]))
        self.size = 0

    def flush(self):
        self.frames.append([self.size, self.last, self.h.hexdigest()])
        self.reset()

    def add(self, row, raw):
        axis, key = self.scope[2:]
        i, j = (0, 2) if axis == 'security_id' else (2, 0)
        edge = [row[j], row[6], row[7]]
        need(row[i] == key and (self.last is None or self.last < edge), 'scope or order')
        self.h.update(raw)
        self.last = edge
        self.count += 1
        self.size += 1
        if self.size == WIDTH:
            self.flush()

    def finish(self):
        if self.size or not self.frames:
            self.flush()
        return self.frames


def compare(plan, axis, key, stream):
    expected = plan['pages'][axis][key]
    route = Route(axis, key)
    for n, (frame, data) in enumerate(zip(expected, stream, strict=True)):
        need(isinstance(data, list) and len(data) == 2, 'page envelope')
        records, more = data
        need(isinstance(records, list) and len(records) == frame[0]
             and more is (n + 1 < len(expected)), 'size or continuation')
        for obj in records:
            need(isinstance(obj, dict) and obj.keys() == set(FIELDS), 'reader schema')
            row = [obj[k] for k in FIELDS]
            route.add(row, seal.line(row))
        if not more:
            route.finish()
        need(seal.line(route.frames[n]) == seal.line(frame), f'page {n}')


def market(path, folder, expected, inventory):
    import pyarrow.parquet as pq
    seal.pin(path, expected)
    leaves, held = prior.inventory(folder)
    variance, new = seal.inputs(folder)
    old = {tuple(r[6:8]): tuple(r) for r in map(json.loads,(folder/'prior.jsonl').read_bytes().splitlines())}
    clocks = {seal.key(r): r for r in new}
    inventory.update(held)
    file = pq.ParquetFile(path)
    need(file.schema_arrow.names == ['lane'] + seal.FIELDS[:11], 'market schema')
    for batch in file.iter_batches(batch_size=32768):
        for lane, *row in zip(*(c.to_pylist() for c in batch.columns)):
            need(lane == 'firm' and row[10] == seal.PERIOD, 'market scope')
            k = tuple(row[6:8])
            if k in held:
                held.pop(k)
                if k in old:
                    need(old.pop(k)[:11] == tuple(row), 'attribution')
                else:
                    need(variance.pop(k)['market_security'] == row[0], 'variance')
                yield row, True
                continue
            a, reporter, filed, revision, *_ = leaves[k[0]]
            need((reporter, filed) == (row[2], row[8]), 'revision')
            full = tuple(row) + (revision,)
            if k in clocks:
                clock = clocks.pop(k)
                need(clock[:12] == full, 'clock')
                full = clock
            else:
                full += seal.NULLS
            yield full, False
    need(not (held or variance or old or clocks), 'missing source keys')
    seal.pin(path, expected)


def collect(rows, routes):
    by = {'security_id': {}, 'reporter_id': {}}
    stats = Counter()
    vectors = {}
    for row, excluded in rows:
        security, reporter = row[0], row[2]
        for axis, key in (('security_id',security), ('reporter_id',reporter)):
            if key not in by[axis]:
                by[axis][key] = Route(axis, key)
        if excluded:
            stats['excluded'] += 1
            continue
        part = routes[reporter]
        vectors.setdefault(security,[0,0,0])[part] += 1
        stats[row[11]] += 1
        stats['clocks'] += row[12] is not None
        item = project(row)
        raw = seal.line(item)
        by['security_id'][security].add(item, raw)
        by['reporter_id'][reporter].add(item, raw)
    return {a:{k:r.finish() for k,r in d.items()} for a,d in by.items()}, vectors, stats


def build(path, folder, root):
    seal.pin(root/'receipt.json', prior.bulk.PIN)
    info = json.loads((root/'receipt.json').read_bytes())
    for name, pin in info['routing'].items():
        seal.pin(root/name, pin)
    routes = {r[0]:r[1] for r in map(json.loads,(root/'reporters.jsonl').read_bytes().splitlines())}
    vectors = dict(map(json.loads,(root/'securities.jsonl').read_bytes().splitlines()))
    held = {}
    expected, counts, stats = collect(market(path, folder, info['source'], held), routes)
    need(counts == vectors and Counter(held.values()) == info['exclusions'], 'source coverage')
    need(stats == Counter(info['revisions'], clocks=98, excluded=len(held)), 'source totals')
    print('market', stats, flush=True)

    def proposal():
        for i, part in enumerate(info['parts']):
            for row in prior.source(root, part):
                need(routes[row[2]] == i and seal.key(row) not in held, 'routing or hold')
                yield row, False

    actual, counts, check = collect(proposal(), routes)
    need(counts == vectors and check == stats - Counter(excluded=len(held)), 'proposal totals')
    for axis, items in expected.items():
        for key, frames in items.items():
            if frames[0][0] == 0:
                need(key not in actual[axis], 'unexpected held route')
            else:
                need(actual[axis].pop(key) == frames, 'reader mismatch')
        need(not actual[axis], 'unexpected route')
    return dict(domain='firm', period=seal.PERIOD, source=info['source'], proposal=prior.bulk.PIN,
                width=WIDTH, fields=FIELDS, pages=expected, counts=stats, admitted=0,
                exclusions=info['exclusions'], holds=sorted([a,n,v] for (a,n),v in held.items()))


def main(mode, *args):
    if mode == 'build':
        path, folder, root, dest = map(Path,args)
        raw = seal.line(build(path,folder,root))
        with dest.open('xb') as f:
            f.write(raw)
        print(seal.digest(raw))
    elif mode == 'check':
        path, pin, axis, key = args
        raw = Path(path).read_bytes()
        need(seal.digest(raw) == pin, 'plan pin')
        compare(json.loads(raw), axis, key, map(json.loads, sys.stdin.buffer))
        print('matched content only')
    else:
        raise ValueError(mode)


if __name__ == '__main__':
    main(*sys.argv[1:])
