"""Private Scope63 comparison inputs. No host, database or release operations.

build proposal input fresh.json     Compile the pinned Scope62 and Scope59/61 sources.
bulk fresh.json SHA256 bulk          Check against actual Scope63 plain SQL inputs.
check fresh.json SHA256 RANGE        Compare an immutable trusted export on stdin.

check consumes JSONL: [positions count, revision count, disclosure count] then one
array per page of 17-column arrays (SQL in receipt). Include the terminal empty
page, even for a short last page. Bind parameters from each page's after field.
Independently bind each export to the intended immutable host generation before
and after reading. This comparator covers content only, never origin or approval.
"""
from collections import Counter
from itertools import groupby, islice
from pathlib import Path
import csv
import gzip
import json
import sys

if __package__:
    from . import prepare_ownership_firm_seal_scope59 as seal
    from . import prepare_ownership_firm_bulk_scope63 as bulk
else:
    import prepare_ownership_firm_seal_scope59 as seal
    import prepare_ownership_firm_bulk_scope63 as bulk

require = seal.require
INDEX = '20b720f359671124213c3746331b82127e883e3d083d7c84ad7d294418f37f82'
PRIOR = '36a4e76ff35bd42843837abe75be4959e488f7e0009b3ebbbed46e1a7fe232bc'
SQL_PIN = 'ccb51abb2d8503e87c47c5a4cdf6c358a8defd6cd0ed6ff95974436c2c944303'
LIMIT = 1000
COUNTS = """SELECT (SELECT count(*) FROM positions),
(SELECT count(*) FROM filing_revision),(SELECT count(*) FROM position_disclosure)"""
SELECT = """SELECT p.*,r.revision,d.first_public_filed_on,d.latest_public_update_on,
d.sec_accepted_at,d.raw_sha256,r.disposition
FROM positions AS p INDEXED BY by_reporter
LEFT JOIN filing_revision AS r ON r.accession=p.accession
LEFT JOIN position_disclosure AS d ON (d.accession,d.source_row)=(p.accession,p.source_row)
"""
KEY = 'p.reporter_id,p.security_id,p.accession,p.source_row'
ORDER = f'ORDER BY {KEY} LIMIT {LIMIT}'


def cursor(row):
    return [row[2], row[0], row[6], row[7]]


def pages(rows):
    rows = iter(rows)
    while True:
        page = list(islice(rows, LIMIT))
        yield page
        if not page:
            return


def frame(part, number, after, page):
    require(len(page) <= LIMIT, 'overflow')
    return dict(after=after, rows=len(page), sha256=seal.digest(
        seal.line(['firm/scope64/v1', part, number, after, page])))


def compare(plan, part, stream):
    require(type(part) is int and 0 <= part < len(plan), 'range')
    spec = plan[part]
    stream = iter(stream)
    require(seal.line(next(stream, None)) == seal.line(spec['counts']), 'table counts')
    after = None
    for number, (expected, page) in enumerate(zip(spec['pages'], stream, strict=True)):
        require(isinstance(page, list) and frame(part, number, after, page) == expected,
                f'range {part} page {number}')
        if page:
            after = cursor(page[-1])
    require(spec['pages'][-1]['rows'] == 0, 'missing terminal probe')


def inventory(folder):
    seal.pin(folder/'accessions.jsonl', INDEX)
    seal.pin(folder/'prior.jsonl', PRIOR)
    variance = 'firm-checkpoint-variance.tsv.gz'
    seal.pin(folder/variance, seal.PINS[variance])
    with gzip.open(folder/variance, 'rt') as f:
        holds = {(r['accession'], int(r['source_row'])): r['disposition']
                 for r in csv.DictReader(f, delimiter='\t')}
    leaves = {v[0]: tuple(v) for v in map(json.loads, (folder/'accessions.jsonl').read_bytes().splitlines())}
    prior = [tuple(json.loads(v)) for v in (folder/'prior.jsonl').read_bytes().splitlines()]
    for leaf in seal.leaves(prior):
        require(leaves.pop(leaf[0]) == leaf, 'attribution exclusion')
    for row in prior:
        holds[seal.key(row)] = 'attribution_review'
    require(len(leaves) == 8737 and len(holds) == 9391, 'inventory')
    return leaves, holds


def source(root, spec):
    for chunk in spec['chunks']:
        path = root/chunk['file']
        seal.pin(path, chunk['sha256_gz'])
        with gzip.open(path, 'rb') as f:
            for raw in f:
                yield tuple(json.loads(raw))


def audited(rows, leaves, holds, stats):
    last = None
    for reporter, group in groupby(rows, lambda row: row[2]):
        records = list(group)
        for leaf in seal.leaves(sorted(records, key=seal.key)):
            require(leaves.pop(leaf[0], None) == leaf, 'accession seal')
            stats['revisions'] += 1
            stats['disclosures'] += leaf[5]
        for row in records:
            key = cursor(row)
            require(seal.key(row) not in holds and (last is None or last < key), 'hold or order')
            last = key
            stats['positions'] += 1
            yield row + ('review_only',)


def build(root, folder):
    seal.pin(root/'receipt.json', bulk.PIN)
    info = json.loads((root/'receipt.json').read_bytes())
    leaves, holds = inventory(folder)
    require(Counter(holds.values()) == info['exclusions'], 'hold counts')
    plan = []
    for part, spec in enumerate(info['parts']):
        frames, stats, after = [], Counter(), None
        rows = audited(source(root, spec), leaves, holds, stats)
        for number, page in enumerate(pages(rows)):
            frames.append(frame(part, number, after, page))
            if page:
                after = cursor(page[-1])
        require(stats['positions'] == spec['rows'] and stats['disclosures'] == spec['clocked'],
                'range totals')
        plan.append(dict(counts=[stats[k] for k in ('positions','revisions','disclosures')],
                         pages=frames))
    require(not leaves and sum(p['counts'][0] for p in plan)+len(holds) == info['market_rows'],
            'coverage')
    return dict(proposal=bulk.PIN, inventory=INDEX, prior=PRIOR, bulk=SQL_PIN,
                domain='firm', source=info['source'], period=info['period'], admitted=0,
                exclusions=info['exclusions'], fields=info['fields']+['disposition'],
                counts_sql=COUNTS, first_sql=SELECT+ORDER,
                next_sql=SELECT+f'WHERE ({KEY}) > (?,?,?,?) '+ORDER, ranges=plan)


def from_sql(folder, spec):
    def read(name):
        return bulk.reopen(folder, name, spec['files'][name])
    rev = {a: (r, status) for a, r, status in read('filing_revision')}
    clocks = {(a, n): fields for a, n, *fields in read('position_disclosure')}
    yield [spec['positions'], len(rev), len(clocks)]

    def joined():
        for row in read('positions'):
            revision, disposition = rev[row[6]]
            yield row + [revision] + clocks.pop(tuple(row[6:8]), [None]*4) + [disposition]
        require(not clocks, 'unused disclosures')
    yield from pages(joined())


def main(mode, path, arg, target):
    path = Path(path)
    if mode == 'build':
        raw = seal.line(build(path, Path(arg)))
        with Path(target).open('xb') as f:
            f.write(raw)
        print(seal.digest(raw))
        return
    seal.pin(path, arg)
    plan = json.loads(path.read_bytes())['ranges']
    if mode == 'check':
        compare(plan, int(target), map(json.loads, sys.stdin.buffer))
    elif mode == 'bulk':
        root = Path(target)
        seal.pin(root/'receipt.json', SQL_PIN)
        specs = json.loads((root/'receipt.json').read_bytes())['ranges']
        require(len(specs) == len(plan), 'ranges')
        for i, spec in enumerate(specs):
            compare(plan, i, from_sql(root/str(i), spec))
            print(i, plan[i]['counts'], flush=True)
    else:
        raise ValueError('unknown operation')
    print('content comparison only, no admission')


if __name__ == '__main__':
    main(*sys.argv[1:])
