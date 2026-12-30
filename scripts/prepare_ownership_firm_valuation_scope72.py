"""Offline firm-only USD dependency gate for #75. No serving, approval or mutation.

build SCOPE68 SCOPE71_OUT NEW_DIR
check DIR TRUSTED_RECEIPT_SHA256 AXIS KEY < pages.jsonl
Each line is [Scope65 result dictionaries, more, derived_usd, usd_rank].
For an affected route both derived slots must be null on EVERY page.
Source USD stays literal. Never interpret absence of a flag as approval.
"""
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import gzip
import json
import sys

BASE = 'fc7b70f48ad0342b1be63dec0684ebf1ca4fac889b98e704b929695d912ba2b5'
ORACLE = 'b746d54224f635b5444ddcbf31f785286e6629915e4f56afe9411cbac9bb59d3'
SCREEN = '6f40415495a5a6acb149cfcb1a66ddc0886376065e1dd328fc572562a0bcb057'
DATE = '2026-09-30'
WIDTH = 137
AXES = ('security_id', 'reporter_id')
ANCHORS = ('037833100', '49271V100', '67066G104', '78409V104')


def need(ok, why):
    if not ok:
        raise ValueError(why)


def line(obj):
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True, allow_nan=False,
                       separators=(',', ':')) + '\n').encode()


def read(path, pin):
    data = path.read_bytes()
    need(sha256(data).hexdigest() == pin, path.name)
    return data


def page_hash(axis, key, offset, last):
    return sha256(line(['scope65/v1', ['firm', DATE, axis, key], WIDTH, offset, last]))


class Route:
    def __init__(self, axis, key, frames):
        self.axis, self.key, self.frames = axis, key, frames
        self.h = page_hash(axis, key, 0, None)
        self.n = self.direct = self.exposed = 0
        self.parts = [0, 0, 0]
        self.pages = []

    def add(self, i, r, payload, flagged, affected):
        p, j = divmod(self.n, WIDTH)
        if not j:
            self.pages.append([0, 0])
        self.parts[i] += 1
        self.direct += flagged
        self.exposed += affected
        self.pages[p][0] += flagged
        self.pages[p][1] += affected
        self.h.update(payload)
        self.n += 1
        size, edge, pin = self.frames[p]
        if j + 1 == size:
            other = r[2] if self.axis == 'security_id' else r[0]
            need([other, r[6], r[7]] == edge and self.h.hexdigest() == pin, 'page drift')
            self.h = page_hash(self.axis, self.key, self.n, edge)

    def finish(self):
        need(self.n == sum(f[0] for f in self.frames), 'route count')
        status = ('empty' if not self.n else 'direct_hold' if self.direct else
                  'reporter_dependency' if self.exposed else 'unassessed')
        return dict(status=status, rows=self.n, ranges=self.parts, direct=self.direct,
                    reporter_exposure=self.exposed, per_page=self.pages,
                    frames=self.frames if self.exposed else [])


def source(root, info):
    for i, part in enumerate(info['parts']):
        digest, n = sha256(), 0
        for chunk in part['chunks']:
            raw = gzip.decompress(read(root/chunk['file'], chunk['sha256_gz']))
            need(sha256(raw).hexdigest() == chunk['sha256_plain'] and
                 chunk['offset'] == n, 'chunk')
            digest.update(raw)
            for row in raw.splitlines(keepends=True):
                yield i, row
                n += 1
            need(n == chunk['offset'] + chunk['rows'], 'count')
        need(n == part['rows'] and digest.hexdigest() == part['sha256_plain'], 'range')


def flags(root, screen, held):
    meta = json.loads(read(screen/'receipt.json', SCREEN))
    need(meta['scope68'] == BASE, 'wrong generation')
    partial = {tuple(r[6:8]): r for r in
               map(json.loads, read(root/'hold.jsonl', meta['partial_hold']).splitlines())}
    pending, excluded, reporters = {}, {}, set()
    data = read(screen/'exceptions.jsonl', meta['files']['exceptions.jsonl'])
    for item in map(json.loads, data.splitlines()):
        r = item['source']
        k = tuple(r[6:8])
        need(k not in pending and k not in excluded, 'duplicate exception')
        if item['lane'] == 'partial_hold':
            need(held.get(k) == 'partial_add_portfolio' and partial.get(k) == r, 'prior hold')
            excluded[k] = item['reason']
        else:
            need(k not in held, 'double subtraction')
            reporters.add(r[2])
            pending[k] = item
    need(len(excluded) == 77 and len(pending) == 128934, 'screen denominator')
    return pending, excluded, reporters


def build(root, screen, dest):
    t = root/'transport'
    info = json.loads(read(t/'receipt.json', BASE))
    plan = json.loads(read(t/'oracle.json', ORACLE))
    held = {(a, n): why for a, n, why in plan['holds']}
    pending, excluded, reporters = flags(root, screen, held)
    routes = {axis: {k: Route(axis, k, frames) for k, frames in plan['pages'][axis].items()}
              for axis in AXES}
    stats, revisions, accession = Counter(), Counter(), defaultdict(Counter)
    hits = []
    for i, raw in source(t, info):
        r = json.loads(raw.decode())
        key = (r[6], r[7])
        need(len(r) == 16 and r[10] == DATE and key not in held, 'source scope')
        item = pending.pop(key, None)
        affected = r[2] in reporters
        if item:
            need(item['lane'] == 'range'+str(i) and line(item['source']) == raw, 'flag drift')
            hits.append([*key, r[2], r[0], i, item['reason'], sha256(raw).hexdigest()])
            revisions[r[11]] += 1
        if affected:
            accession[(r[2], r[6], r[11], r[8])][item['reason'] if item else 'other'] += 1
        stats['direct' if item else 'same_reporter' if affected else 'other'] += 1
        projected = line(r[:11] + [None] + r[12:15])
        routes['security_id'][r[0]].add(i, r, projected, bool(item), affected)
        routes['reporter_id'][r[2]].add(i, r, projected, bool(item), affected)
    need(not pending and sum(stats.values()) + len(held) == info['market_rows'], 'incomplete')
    result = {a: {k: route.finish() for k, route in rs.items()} for a, rs in routes.items()}
    for name, axis in [('securities.jsonl', AXES[0]), ('reporters.jsonl', AXES[1])]:
        data = read(t/name, info['routing'][name])
        for k, *v in map(json.loads, data.splitlines()):
            expected = v[0] if axis == AXES[0] else [v[2] if i == v[0] else 0 for i in range(3)]
            need(result[axis][k]['ranges'] == expected, 'routing mismatch')
    summary = {}
    for a, rs in result.items():
        need(sum(r['direct'] for r in rs.values()) == len(hits), 'reciprocity')
        affected = [r for r in rs.values() if r['reporter_exposure']]
        summary[a] = dict(status=Counter(r['status'] for r in rs.values()),
                          affected_rows=sum(r['rows'] for r in affected),
                          pages=sum(len(r['frames']) for r in affected),
                          no_direct_on_page=sum(not d for r in affected for d, _ in r['per_page']),
                          no_exposure_on_page=sum(not e for r in affected for _, e in r['per_page']),
                          first_page_misses=sum(not r['per_page'][0][0] and bool(r['direct'])
                                                for r in affected))
    files = {'routes.json': line(result), 'keys.jsonl': b''.join(map(line, hits)),
             'prior.jsonl': b''.join(line([*k, v]) for k, v in sorted(excluded.items())),
             'accessions.jsonl': b''.join(line([*k, v]) for k, v in sorted(accession.items()))}
    receipt = dict(domain='firm', period=DATE, scope68=BASE, oracle=ORACLE, scope71=SCREEN,
                   group=info['target_review_group'], fields=plan['fields'], rows=stats,
                   held=len(held), prior_flags=len(excluded), direct_revisions=revisions,
                   accession_count=len(accession), routes=summary, admitted=0, removed=0,
                   production_approved=False, anchors={k: {x: v for x, v in
                   result['security_id']['cusip:'+k].items() if x not in ('frames','per_page')}
                   for k in ANCHORS}, files={k: sha256(v).hexdigest() for k, v in files.items()})
    dest.mkdir(mode=0o700)
    for name, data in files.items():
        (dest/name).write_bytes(data)
    (dest/'receipt.json').write_bytes(line(receipt))
    print(sha256(line(receipt)).hexdigest())


def verify(axis, key, fields, route, pages):
    need(axis in AXES and route['status'] in ('direct_hold', 'reporter_dependency')
         and route['frames'], 'no affected scope')
    frames = route['frames']
    offset, last = 0, None
    for p, page in enumerate(pages):
        need(p < len(frames) and type(page) is list and len(page) == 4, 'page')
        rows, more, amount, rank = page
        need(amount is None and rank is None, 'derived USD leaked')
        size, edge, pin = frames[p]
        need(type(rows) is list and len(rows) == size and more is (p+1 < len(frames)), 'paging')
        h = page_hash(axis, key, offset, last)
        for row in rows:
            need(type(row) is dict and row.keys() == set(fields) and row[axis] == key, 'fields')
            h.update(line([row[f] for f in fields]))
        need(h.hexdigest() == pin, 'source changed')
        offset += size
        last = edge
    need(offset == route['rows'], 'truncated')


def unique(pairs):
    need(len(dict(pairs)) == len(pairs), 'duplicate field')
    return dict(pairs)


if __name__ == '__main__':
    if sys.argv[1] == 'build':
        build(*map(Path, sys.argv[2:]))
    else:
        _, mode, directory, pin, axis, key = sys.argv
        path = Path(directory)
        meta = json.loads(read(path/'receipt.json', pin))
        need(mode == 'check' and meta['scope68'] == BASE and meta['scope71'] == SCREEN
             and meta['oracle'] == ORACLE, 'pin')
        index = json.loads(read(path/'routes.json', meta['files']['routes.json']))
        verify(axis, key, meta['fields'], index[axis][key],
               (json.loads(s, object_pairs_hook=unique) for s in sys.stdin))
        print('Offline scope content only. No release approval.')
