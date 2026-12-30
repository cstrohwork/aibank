"""Private firm-only transport for #75. No database or serving operations.

build SCOPE62_PROPOSAL SCOPE65_ORACLE SCOPE67_HOLD NEW_DIRECTORY
verify DIRECTORY SCOPE64_INPUT RECEIPT_SHA256 ORACLE_SHA256 EXPORT_SHA256
"""
from collections import Counter
from hashlib import sha256
from itertools import groupby
from pathlib import Path
import gzip
import json
import sys

if __package__:
    from . import prepare_ownership_firm_reciprocal_scope65 as logical
else:
    import prepare_ownership_firm_reciprocal_scope65 as logical

physical = logical.prior
seal = logical.seal
need = seal.require
BASE = physical.bulk.PIN
ORACLE = '6fb9b8362a979acfa2f17e357e7d24a355c9b449fe5ff931a34bc0b83da4d84e'
HOLD = '4df5a3062428139889a3102800c1df974f0da2026128505774e538453f7ca78e'
GROUP = '9b65ee0fdd38a97b7be2cf2ba3ffa51f1f22bd0aeae6a539ee47b15b9edefaf0'
REASON = 'partial_add_portfolio'
TOTALS = [1140519, 1142838, 1143055]


def read(path, digest):
    data = path.read_bytes()
    need(seal.digest(data) == digest, path.name)
    return data


def write(path, data):
    with path.open('xb') as f:
        f.write(data)
    return seal.digest(data)


def index(rows):
    pending = {}
    for row in rows:
        k = tuple(row[6:8])
        need(len(row) == 16 and k not in pending and row[11] == 'add'
             and row[10] == seal.PERIOD and row[12:] == [None]*4, 'hold scope')
        pending[k] = seal.line(row)
    return pending


def exclude(row, raw, pending, reporters):
    if row[2] in reporters:
        need(pending.pop(tuple(row[6:8]), None) == raw, 'partial reporter mismatch')
        return True
    return False


def transform(root, dest, part, pending, reporters):
    digest = sha256()
    chunks = []
    offset = 0
    for spec in part['chunks']:
        name = spec['file']
        data = gzip.decompress(read(root/name, spec['sha256_gz']))
        need(seal.digest(data) == spec['sha256_plain'], 'input chunk')
        plain = sha256()
        size = count = 0
        path = dest/name
        with path.open('xb') as f, gzip.GzipFile('', 'wb', 1, f, mtime=0) as out:
            for raw in data.splitlines(keepends=True):
                row = json.loads(raw)
                if exclude(row, raw, pending, reporters):
                    continue
                out.write(raw)
                plain.update(raw)
                digest.update(raw)
                size += len(raw)
                count += 1
                yield row, raw
        chunks.append(dict(file=name, rows=count, offset=offset, bytes_plain=size,
                           sha256_plain=plain.hexdigest(), bytes_gz=path.stat().st_size,
                           sha256_gz=seal.digest(path.read_bytes())))
        offset += count
    part.update(rows=offset, chunks=chunks, sha256_plain=digest.hexdigest())


def aggregate(rows, i, reporters, vectors, routes, stats, accessions):
    offset = 0
    for key, block in groupby(rows, lambda x:x[0][2]):
        digest = sha256()
        for n, (row, raw) in enumerate(block, 1):
            digest.update(raw)
            vectors.setdefault(row[0], [0,0,0])[i] += 1
            stats[row[11]] += 1
            stats['clocks'] += row[12] is not None
            accessions.add(row[6])
            item = logical.project(row)
            payload = seal.line(item)
            routes['security_id'][row[0]].add(item, payload)
            routes['reporter_id'][key].add(item, payload)
            yield row + ['review_only']
        reporters.append([key, i, offset, n, digest.hexdigest()])
        offset += n


def frames(i, rows):
    result = []
    after = None
    for number, page in enumerate(physical.pages(rows)):
        result.append(physical.frame(i, number, after, page))
        if page:
            after = physical.cursor(page[-1])
    return result


def reconcile(old, routes, touched):
    changes = {}
    for axis, scopes in routes.items():
        changes[axis] = 0
        for key, route in scopes.items():
            current = route.finish()
            previous = old[axis][key]
            delta = sum(f[0] for f in previous) - route.count
            need(delta == touched[axis][key], 'route delta')
            if delta:
                changes[axis] += 1
                old[axis][key] = current
            else:
                need(current == previous, 'unexpected page change')
    return changes


def build(root, oracle, hold, dest):
    info = json.loads(read(root/'receipt.json', BASE))
    plan = json.loads(read(oracle, ORACLE))
    need(plan['proposal'] == BASE and plan['source'] == info['source'], 'generation')
    held = list(map(json.loads, read(hold, HOLD).splitlines()))
    pending = index(held)
    touched = {'security_id': Counter(r[0] for r in held),
               'reporter_id': Counter(r[2] for r in held)}
    need(len(pending) == 215 and len(touched['reporter_id']) == 6, 'hold size')
    need(not pending.keys() & {(a,n) for a,n,_ in plan['holds']}, 'duplicate hold')
    plan['holds'] = sorted(plan['holds'] + [[a,n,REASON] for a,n in pending])
    routes = {a:{k:logical.Route(a,k) for k in keys} for a,keys in plan['pages'].items()}
    reporters, vectors, ranges = [], {}, []
    totals = Counter()
    dest.mkdir()
    for i, part in enumerate(info['parts']):
        before = len(reporters)
        stats, accessions = Counter(), set()
        rows = transform(root, dest, part, pending, touched['reporter_id'])
        pages = frames(i, aggregate(rows, i, reporters, vectors, routes, stats, accessions))
        need(part['rows'] == TOTALS[i] and stats['clocks'] == part['clocked'], 'range')
        part.update(first=reporters[before][0], last=reporters[-1][0],
                    reporters=len(reporters)-before)
        ranges.append(dict(counts=[part['rows'],len(accessions),stats['clocks']], pages=pages))
        totals.update(stats)
        print(i, ranges[-1]['counts'], flush=True)
    need(not pending and sum(r['counts'][1] for r in ranges) == 8731, 'accession coverage')
    changes = reconcile(plan['pages'], routes, touched)
    info['exclusions'][REASON] = len(held)
    info['revisions']['add'] -= len(held)
    need(totals == Counter(info['revisions'], clocks=98)
         and sum(totals[k] for k in info['revisions']) + len(plan['holds']) == info['market_rows'],
         'coverage')
    info.update(predecessor=BASE, predecessor_oracle=ORACLE, hold_sha256=HOLD,
                target_review_group=GROUP, changed_routes=changes,
                anchors={k:vectors[k] for k in info['anchors']},
                reporters=len(reporters), securities=len(vectors))
    for name, entries in [('reporters.jsonl', reporters), ('securities.jsonl', sorted(vectors.items()))]:
        info['routing'][name] = write(dest/name, b''.join(map(seal.line,entries)))
    pin = write(dest/'receipt.json', seal.line(info))
    totals['excluded'] = len(plan['holds'])
    plan.update(proposal=pin, counts=totals, exclusions=info['exclusions'])
    export = dict(proposal=pin, domain='firm', period=seal.PERIOD, source=info['source'],
                  admitted=0, exclusions=info['exclusions'], fields=info['fields']+['disposition'],
                  counts_sql=physical.COUNTS, first_sql=physical.SELECT+physical.ORDER,
                  next_sql=physical.SELECT+f'WHERE ({physical.KEY}) > (?,?,?,?) '+physical.ORDER,
                  ranges=ranges)
    print(pin, write(dest/'oracle.json', seal.line(plan)),
          write(dest/'export.json', seal.line(export)), flush=True)


def verify(root, inventory, receipt_pin, oracle_pin, export_pin):
    """Re-read all new bytes via existing accession and page contracts."""
    info = json.loads(read(root/'receipt.json', receipt_pin))
    plan = json.loads(read(root/'oracle.json', oracle_pin))
    export = json.loads(read(root/'export.json', export_pin))
    need(plan['proposal'] == export['proposal'] == receipt_pin and
         info['target_review_group'] == GROUP and info['predecessor'] == BASE and
         info['hold_sha256'] == HOLD and info['production_approved'] is False, 'wrong generation')
    leaves, holds = physical.inventory(inventory)
    for a, n, reason in plan['holds']:
        if reason == REASON:
            need((a,n) not in holds, 'hold collision')
            holds[a,n] = reason
            leaves.pop(a, None)
    need(len(leaves) == 8731 and len(holds) == 9606 and
         sorted([a,n,v] for (a,n),v in holds.items()) == plan['holds'], 'hold inventory')

    def entries(name):
        return map(json.loads, read(root/name, info['routing'][name]).splitlines())

    routing = {r[0]:r[1] for r in entries('reporters.jsonl')}
    vectors = dict(entries('securities.jsonl'))

    def stream():
        for i, part in enumerate(info['parts']):
            stats = Counter()
            rows = physical.audited(physical.source(root, part), leaves, holds, stats)
            after = None
            expected = export['ranges'][i]
            for n, (frame, block) in enumerate(zip(expected['pages'], physical.pages(rows), strict=True)):
                need(physical.frame(i, n, after, block) == frame, 'physical export')
                for row in block:
                    need(routing[row[2]] == i, 'route')
                    yield row[:-1], False
                if block:
                    after = physical.cursor(block[-1])
            counts = [stats[k] for k in ('positions','revisions','disclosures')]
            need(counts == expected['counts'] and counts[0] == TOTALS[i], 'table counts')
            print(i, counts, flush=True)

    actual, counts, stats = logical.collect(stream(), routing)
    need(not leaves and counts == vectors and stats + Counter(excluded=len(holds)) == plan['counts'],
         'reopened totals')
    for axis, scopes in plan['pages'].items():
        for key, expected in scopes.items():
            got = actual[axis].pop(key, None)
            if got is None:
                got = logical.Route(axis, key).finish()
            need(got == expected, 'logical export')
        need(not actual[axis], 'unexpected key')
    print('firm inputs only', stats)


if __name__ == '__main__':
    mode, *args = sys.argv[1:]
    if mode == 'build':
        build(*map(Path, args))
    elif mode == 'verify':
        verify(Path(args[0]), Path(args[1]), *args[2:])
    else:
        raise ValueError(mode)
