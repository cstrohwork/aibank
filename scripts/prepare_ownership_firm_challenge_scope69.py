"""Prepare private #75 firm-only read inputs. No connector, staging or admission.

build TRANSPORT DEST
check DEST TRUSTED_RECEIPT_SHA256 EXTERNAL_BINDING_JSON < responses.jsonl
Never derive the binding from the response. A match is a bounded content
comparison only, not evidence of provenance, authorization or rollback.
"""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import gzip
import json
import re
import sys

SOURCE = 'fc7b70f48ad0342b1be63dec0684ebf1ca4fac889b98e704b929695d912ba2b5'
ORACLE = 'b746d54224f635b5444ddcbf31f785286e6629915e4f56afe9411cbac9bb59d3'
COLD = 'f6339feb3fdb283b4be8b58587de6fc02ac9a54be26311276c6fc29ad8b4e51a'
BULK = '8634490172372a3d781060f5bad03e7ceb939f359d6bce599a82e3cc19ef7296'
WIDTH = 384


def need(ok, why):
    if not ok:
        raise ValueError(why)


def line(obj):
    return (json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False)+'\n').encode()


def digest(b):
    return sha256(b).hexdigest()


def pinned(path, pin):
    raw = path.read_bytes()
    need(digest(raw) == pin, path.name)
    return raw


def strict(raw):
    def unique(items):
        result = dict(items)
        need(len(items) == len(result), 'duplicate name')
        return result
    return json.loads(raw, object_pairs_hook=unique)


def collect(root, info, holds, batches):
    negative = {(a, n) for a, n, reason in holds}
    need(len(negative) == len(holds) == 9606 and
         Counter(h[2] for h in holds) == info['exclusions'], 'hold coverage')
    anchors = {s:[0]*3 for s in info['anchors']}
    revs = Counter()
    selected = {}
    targets = [[] for _ in range(batches)]
    clocked = 0
    counts = []
    for part, spec in enumerate(info['parts']):
        first = set()
        seen = 0
        for chunk in spec['chunks']:
            raw = gzip.decompress(pinned(root/chunk['file'], chunk['sha256_gz']))
            need(digest(raw) == chunk['sha256_plain'], 'chunk')
            for record in raw.splitlines():
                row = json.loads(record)
                s, a, n, rev = row[0], row[6], row[7], row[11]
                need((a,n) not in negative and row[10] == '2026-09-30', 'hold or period')
                seen += 1
                revs[rev] += 1
                slot = None
                if rev not in first:
                    first.add(rev)
                    slot = 0
                if s in anchors:
                    k = anchors[s][part]
                    anchors[s][part] += 1
                    if k < batches:
                        slot = k
                if row[12] is not None:
                    need(row[12] == row[8] and row[13] is None and row[14] and row[15]
                         and rev == 'original', 'clock semantics')
                    if slot is None:
                        slot = clocked % batches
                    clocked += 1
                else:
                    need(row[12:] == [None]*4, 'partial clock')
                if slot is not None:
                    need((a,n) not in selected, 'repeated control')
                    selected[a,n] = part
                    targets[slot].append((part,row))
        need(seen == spec['rows'], 'range')
        counts.append(seen)
    need(anchors == info['anchors'] and revs == info['revisions'] and clocked == 98
         and sum(counts)+len(holds) == info['market_rows'], 'population')
    return targets, dict(positions=counts, anchors=anchors, revisions=revs,
                         controls=len(selected), clocks=clocked)


def query(keys, part, batch):
    values = []
    for i, (a,n) in enumerate(keys):
        need(re.fullmatch(r'[0-9]{10}-[0-9]{2}-[0-9]{6}', a)
             and type(n) is int and 0 < n < 2**53, 'source key')
        values.append(f"({i},'{a}',{n})")
    marker = digest(line([COLD,part,batch,keys]))
    sql = f"""WITH probe(i,a,n) AS (VALUES {','.join(values)})
SELECT '{marker}' AS challenge,k.i,k.a,k.n,p.*,r.revision,
d.first_public_filed_on,d.latest_public_update_on,d.sec_accepted_at,d.raw_sha256,
r.disposition,d.accession AS disclosure_key,
s.source_row AS security_hit,b.source_row AS reporter_hit
FROM probe AS k
LEFT JOIN positions AS p INDEXED BY source_key ON (p.accession,p.source_row)=(k.a,k.n)
LEFT JOIN filing_revision AS r ON r.accession=p.accession
LEFT JOIN position_disclosure AS d ON (d.accession,d.source_row)=(k.a,k.n)
LEFT JOIN positions AS s INDEXED BY by_security
ON (s.security_id,s.reporter_id,s.accession,s.source_row)=(p.security_id,p.reporter_id,k.a,k.n)
LEFT JOIN positions AS b INDEXED BY by_reporter
ON (b.reporter_id,b.security_id,b.accession,b.source_row)=(p.reporter_id,p.security_id,k.a,k.n)
ORDER BY k.i"""
    need(len(sql.encode()) <= 99000, 'statement size')
    return marker, sql


def challenge(holds, controls, part, batch):
    keys = [[a,n] for a,n,_ in holds] + [r[6:8] for _,r in controls]
    marker, sql = query(keys, part, batch)
    local = {(r[6],r[7]):r for owner,r in controls if owner == part}
    need(local and len(set(map(tuple,keys))) == len(keys), 'controls')
    expected = []
    for i,(a,n) in enumerate(keys):
        row = local.get((a,n))
        payload = row + ['review_only', a if row[12] else None, n, n] if row else [None]*20
        expected.append([marker,i,a,n]+payload)
    return dict(part=part,batch=batch,sql=sql,sql_sha256=digest(sql.encode()),
                held=len(holds),positive=len(local),foreign=len(controls)-len(local),
                rows=len(keys),rows_sha256=digest(line(expected)))


def build(root, dest):
    info = strict(pinned(root/'receipt.json', SOURCE))
    holds = strict(pinned(root/'oracle.json', ORACLE))['holds']
    batches = (len(holds)+WIDTH-1)//WIDTH
    targets, stats = collect(root,info,holds,batches)
    plan = []
    for batch,controls in enumerate(targets):
        block = holds[batch*WIDTH:(batch+1)*WIDTH]
        for part in range(3):
            plan.append(challenge(block,controls,part,batch))
    data = {'queries.jsonl':b''.join(map(line,plan)),
            'holds.jsonl':b''.join(map(line,holds)),
            'controls.jsonl':b''.join(line(item) for group in targets for item in group)}
    receipt = dict(domain='firm',period=info['period'],source=info['source'],scope68=SOURCE,
                   oracle=ORACLE,cold_reference=COLD,bulk=BULK,admitted=0,observed_host=False,
                   exclusions=info['exclusions'],queries=len(plan),max_bytes=max(
                       len(q['sql'].encode()) for q in plan),population=stats,
                   checks={k:sum(q[k] for q in plan) for k in ('held','positive','foreign','rows')},
                   files={name:digest(raw) for name,raw in data.items()})
    dest.mkdir()
    for name,raw in data.items():
        (dest/name).write_bytes(raw)
    (dest/'receipt.json').write_bytes(line(receipt))
    print(digest(line(receipt)))


def binding(obj):
    need(set(obj) == {'domain','generation','ranges'} and obj['domain'] == 'firm'
         and type(obj['ranges']) is list and len(obj['ranges']) == 3, 'binding shape')
    ids = [obj['generation']]+obj['ranges']
    need(all(type(i) is str and i.strip() == i and i and i not in (COLD,BULK,SOURCE)
             for i in ids) and len(set(ids)) == 4, 'distinct external bindings')
    return obj


def compare(plan, trusted, stream):
    binding(trusted)
    for q,reply in zip(plan,stream,strict=True):
        sig = q['sql_sha256']
        need(digest(q['sql'].encode()) == sig, 'query')
        header = dict(before=trusted,after=trusted,part=q['part'],batch=q['batch'],
                      target=trusted['ranges'][q['part']],sql_sha256=sig,success=True)
        need(type(reply) is dict and 'results' in reply and
             line({k:v for k,v in reply.items() if k!='results'}) == line(header), 'envelope')
        rows = reply['results']
        need(type(rows) is list and len(rows) == q['rows'] and
             digest(line(rows)) == q['rows_sha256'], 'content')


def main(mode,*args):
    if mode == 'build':
        build(*map(Path,args))
    elif mode == 'check':
        path,pin,identity = args
        root = Path(path)
        receipt = strict(pinned(root/'receipt.json',pin))
        need(receipt['cold_reference'] == COLD and receipt['scope68'] == SOURCE, 'candidate')
        plan = pinned(root/'queries.jsonl',receipt['files']['queries.jsonl']).splitlines()
        need(len(plan) == receipt['queries'] == 78, 'incomplete plan')
        compare(map(strict,plan),strict(Path(identity).read_bytes()),map(strict,sys.stdin.buffer))
        print('bounded firm content match only')
    else:
        raise ValueError(mode)


if __name__ == '__main__':
    main(*sys.argv[1:])
