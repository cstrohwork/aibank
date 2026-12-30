"""Produce insert-only inputs from the sealed three-range firm proposal. No database access."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import gzip
import json
import re
import sys

PIN = '6444cc96db4d199ef5b29c05678c3c1225ee78aa1289d078a85ebc2b3a8cffe2'
LIMIT = 99000
WIDTH = {'positions': 11, 'filing_revision': 3, 'position_disclosure': 6}
UNSAFE = re.compile(r"[';\x00-\x1f]|--|/\*|\*/")
TOKEN = re.compile(rb"'([^']*)'|([0-9]+)|NULL|CAST\(X'([A-F0-9]+)' AS TEXT\)")


def check(ok, message):
    if not ok:
        raise ValueError(message)


def line(row):
    return (json.dumps(row, separators=(',', ':'), sort_keys=True) + '\n').encode()


def literal(value):
    if isinstance(value, str):
        if UNSAFE.search(value):
            check('\x00' not in value, 'NUL text')
            return "CAST(X'" + value.encode().hex().upper() + "' AS TEXT)"
        return "'" + value + "'"
    if value is None:
        return 'NULL'
    check(type(value) is int and 0 <= value < 2**63, 'unsafe numeric value')
    return str(value)


def batches(table, rows, limit=LIMIT):
    prefix = ('INSERT INTO ' + table + ' VALUES ').encode()
    start = len(prefix) + 2
    size, pending = start, []
    for row in rows:
        check(len(row) == WIDTH[table], 'column count')
        item = ('(' + ','.join(map(literal, row)) + ')').encode()
        check(start + len(item) <= limit, 'single row overflow')
        if size + len(item) + bool(pending) > limit:
            yield prefix + b','.join(pending) + b';\n'
            size, pending = start, []
        size += len(item) + bool(pending)
        pending.append(item)
    if pending:
        yield prefix + b','.join(pending) + b';\n'


def parse(table, statement):
    """Independent inverse grammar. Never evaluate SQL."""
    prefix = ('INSERT INTO ' + table + ' VALUES (').encode()
    check(statement.startswith(prefix) and statement.endswith(b');\n')
          and len(statement) <= LIMIT and statement.count(b';') == 1, 'framing')
    pos = len(prefix)
    while True:
        row = []
        for i in range(WIDTH[table]):
            match = TOKEN.match(statement, pos)
            check(match is not None, 'literal')
            raw, number, blob = match.groups()
            if raw is not None:
                value = raw.decode()
                check(not UNSAFE.search(value), 'unsafe text')
            elif number is not None:
                value = int(number)
            elif blob is not None:
                value = bytes.fromhex(blob.decode()).decode()
            else:
                value = None
            row.append(value)
            pos = match.end()
            if i + 1 < WIDTH[table]:
                check(statement[pos:pos+1] == b',', 'column')
                pos += 1
        yield row
        if pos == len(statement)-3:
            return
        check(statement[pos:pos+3] == b'),(', 'row boundary')
        pos += 3


def emit(folder, table, rows):
    path = folder / (table + '.sql.gz')
    digest, size, count, largest, casts = sha256(), 0, 0, 0, 0
    with path.open('xb') as f, gzip.GzipFile(filename='', mode='wb', fileobj=f,
                                               compresslevel=1, mtime=0) as out:
        for block in batches(table, rows):
            out.write(block)
            digest.update(block)
            size += len(block)
            count += 1
            largest = max(largest, len(block))
            casts += block.count(b"CAST(X'")
    return dict(bytes_plain=size, statements=count, largest=largest, casts=casts,
                sha256_plain=digest.hexdigest(), sha256_gz=sha256(path.read_bytes()).hexdigest())


def reopen(folder, table, receipt):
    path = folder / (table + '.sql.gz')
    check(sha256(path.read_bytes()).hexdigest() == receipt['sha256_gz'], 'gzip mismatch')
    digest = sha256()
    with gzip.open(path, 'rb') as source:
        for block in source:
            digest.update(block)
            yield from parse(table, block)
    check(digest.hexdigest() == receipt['sha256_plain'], 'SQL mismatch')


def recover(folder, files, part):
    def read(table):
        return reopen(folder, table, files[table])
    revisions, clocks = {}, {}
    for a, rev, status in read('filing_revision'):
        check(status == 'review_only' and a not in revisions, 'revision')
        revisions[a] = rev
    for a, n, *fields in read('position_disclosure'):
        check((a, n) not in clocks, 'clock')
        clocks[a, n] = fields
    check(len(clocks) == part['clocked'], 'disclosures')
    digest, seen, total = sha256(), set(), 0
    for row in read('positions'):
        a, n = row[6:8]
        seen.add(a)
        digest.update(line(row + [revisions[a]] + clocks.pop((a, n), [None]*4)))
        total += 1
    check(not clocks and seen == revisions.keys(), 'orphan')
    check(total == part['rows'] and digest.hexdigest() == part['sha256_plain'], 'inverse')
    return digest.hexdigest()


def convert(root, folder, part):
    folder.mkdir()
    revisions, clocks, mix = {}, [], Counter()

    def stream():
        last = None
        for chunk in part['chunks']:
            data = (root / chunk['file']).read_bytes()
            check(sha256(data).hexdigest() == chunk['sha256_gz'], 'chunk pin')
            plain = gzip.decompress(data)
            check(sha256(plain).hexdigest() == chunk['sha256_plain'], 'plain pin')
            for raw in plain.splitlines():
                row = json.loads(raw)
                reporter, a, n, rev = row[2], row[6], row[7], row[11]
                key = reporter, row[0], a, n
                check(len(row) == 16 and part['first'] <= reporter <= part['last']
                      and (last is None or key > last) and row[10] == '2026-09-30'
                      and a != '0001509550-26-000013', 'scope')
                last = key
                check(revisions.setdefault(a, rev) == rev, 'conflict')
                mix[rev] += 1
                if row[12] is not None:
                    check(row[14] and row[15], 'incomplete clock')
                    clocks.append([a, n] + row[12:])
                else:
                    check(row[12:] == [None]*4, 'partial clock')
                yield row[:11]

    files = {'positions': emit(folder, 'positions', stream())}
    files['filing_revision'] = emit(folder, 'filing_revision',
                                    ((a, rev, 'review_only') for a, rev in sorted(revisions.items())))
    files['position_disclosure'] = emit(folder, 'position_disclosure', clocks)
    return dict(files=files, recovered=recover(folder, files, part), revisions=mix,
                accessions=len(revisions), disclosure_rows=len(clocks),
                positions=sum(mix.values()), first=part['first'], last=part['last'])


def main(root, dest):
    raw = (root / 'receipt.json').read_bytes()
    check(sha256(raw).hexdigest() == PIN, 'wrong firm input')
    info = json.loads(raw)
    dest.mkdir()
    parts = [convert(root, dest / str(i), p) for i, p in enumerate(info['parts'])]
    check(sum((p['revisions'] for p in parts), Counter()) == info['revisions'], 'revision totals')
    receipt = {k: info[k] for k in ('source', 'domain', 'period', 'market_rows', 'exclusions',
                                    'anchors', 'admitted', 'production_approved')}
    receipt.update(input_sha256=PIN, ranges=parts)
    (dest / 'receipt.json').write_bytes(line(receipt))


if __name__ == '__main__':
    main(*map(Path, sys.argv[1:]))
