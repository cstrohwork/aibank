"""Offline firm-only input regrouping. No admission, database or serving changes."""
import gzip
import hashlib
import json
import sys
from bisect import bisect_left
from collections import Counter, defaultdict
from contextlib import contextmanager
from itertools import accumulate
from pathlib import Path

SOURCE = 'b13957a52d20b5767001164c42058228647a97c1650ee4b8a4f31cf2f32b1059'


def need(condition, error):
    if not condition:
        raise ValueError(error)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def line(obj):
    return (json.dumps(obj, sort_keys=True, separators=(',', ':'))+'\n').encode()


def pinned(path, digest):
    data = path.read_bytes()
    need(sha(data) == digest, 'pin mismatch: '+path.name)
    return data


def split(weights, n):
    """Nearest cumulative target with nonempty unsplit reporter segments."""
    need(len(weights) >= n > 0 and all(type(x) is int and x > 0 for x in weights), 'weights')
    ends = [0, *accumulate(weights)]
    cuts = [0]
    for i in range(1, n):
        low, high = cuts[-1]+1, len(weights)-(n-i)
        k = bisect_left(ends, ends[-1]*i/n)
        candidates = [min(high, max(low, j)) for j in (k-1,k)]
        cuts.append(min(candidates, key=lambda j:abs(n*ends[j]-i*ends[-1])))
    return cuts+[len(weights)]


def page(counts, offset, limit):
    need(len(counts) == 3 and all(type(x) is int and x >= 0 for x in counts)
         and type(offset) is int and offset >= 0 and type(limit) is int and limit > 0, 'page')
    for i, count in enumerate(counts):
        take = min(limit, max(0, count-offset))
        if take:
            yield i, offset, take
            limit -= take
        offset = max(0, offset-count)
        if not limit:
            break


def groups(src, parts, roster):
    cursor = iter(roster)
    for i, part in enumerate(parts):
        path = src/part['file']
        plain = gzip.decompress(pinned(path, part['sha256_gz']))
        need(sha(plain) == part['sha256_plain'], 'source payload')
        pos = off = 0
        for _ in range(part['reporters']):
            reporter, idx, start, count, digest = next(cursor)
            need(idx == i and start == off, 'source offset')
            end = pos
            for _ in range(count):
                end = plain.index(b'\n', end)+1
            block = plain[pos:end]
            need(sha(block) == digest, 'reporter seal')
            yield reporter, count, digest, block
            pos = end
            off += count
        need(pos == len(plain) and off == part['rows'], 'source tail')
        del plain
    need(next(cursor, None) is None, 'roster tail')


@contextmanager
def stream(path):
    with path.open('xb') as raw:
        with gzip.GzipFile(filename='', fileobj=raw, mode='wb', mtime=0, compresslevel=2) as f:
            yield f


def build(src, out):
    prior = json.loads(pinned(src/'receipt.json', SOURCE))
    roster, securities = [[json.loads(x) for x in pinned(src/name, prior['routing'][name]).splitlines()]
                          for name in ('reporters.jsonl','securities.jsonl')]
    weights = [r[3] for r in roster]
    ends = split(weights, 3)
    blocks = groups(src, prior['parts'], roster)
    out.mkdir()
    routes = defaultdict(lambda: [0]*3)
    parts, revs = [], Counter()
    previous = ''
    with (out/'reporters.jsonl').open('xb') as rf:
        for i, (lo, hi) in enumerate(zip(ends, ends[1:])):
            mid = lo + split(weights[lo:hi], 2)[1]
            chunks = []
            total = clocked = 0
            whole = hashlib.sha256()
            for j, (a,b) in enumerate(((lo,mid),(mid,hi))):
                path = out/f'firm-{i}-{j}.jsonl.gz'
                h = hashlib.sha256()
                size, start = 0, total
                with stream(path) as target:
                    for _ in range(a,b):
                        reporter, count, digest, block = next(blocks)
                        need(reporter.startswith('cik:') and reporter > previous, 'CIK order')
                        previous = reporter
                        rf.write(line([reporter,i,total,count,digest]))
                        for raw in block.splitlines():
                            r = json.loads(raw)
                            need(len(r)==16 and r[2]==reporter and r[10]==prior['period'], 'domain')
                            routes[r[0]][i] += 1
                            revs[r[11]] += 1
                            clocked += r[12] is not None
                        whole.update(block)
                        h.update(block)
                        target.write(block)
                        size += len(block)
                        total += count
                need(size < 300_000_000, 'transport cap')
                chunks.append(dict(file=path.name, offset=start, rows=total-start,
                                   bytes_plain=size, sha256_plain=h.hexdigest(),
                                   bytes_gz=path.stat().st_size, sha256_gz=sha(path.read_bytes())))
            parts.append(dict(first=roster[lo][0], last=roster[hi-1][0], reporters=hi-lo,
                              rows=total, clocked=clocked, chunks=chunks, sha256_plain=whole.hexdigest()))
    need(next(blocks,None) is None and revs == prior['revisions'] and
         sum(p['clocked'] for p in parts)==98, 'coverage')
    need({k:sum(v) for k,v in routes.items()} == {k:sum(v) for k,v in securities}, 'issuer parity')
    with (out/'securities.jsonl').open('xb') as sf:
        for k,v in sorted(routes.items()):
            sf.write(line([k,v]))
    result = dict(prior, parts=parts, source_receipt=SOURCE, anchors={k:routes[k] for k in prior['anchors']},
                  routing={k:sha((out/k).read_bytes()) for k in prior['routing']})
    (out/'receipt.json').write_bytes(line(result))


if __name__ == '__main__':
    build(*map(Path, sys.argv[1:]))
