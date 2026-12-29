"""Audit one domain against its accession archive without changing active data."""
from collections import Counter, defaultdict
from datetime import date, datetime
import gzip
import hashlib
import json
from pathlib import Path
import sqlite3
import sys


def resolve(chain):
    # Records are accession, official filing day, acceptance timestamp, revision.
    # Do not invent a same-day sequence from accession numbers.
    days = defaultdict(list)
    for accession, day, stamp, kind in chain:
        days[day].append((stamp, accession, kind))
    states = {}
    active = set()
    blocked = None
    for day in sorted(days):
        batch = days[day]
        if len(batch) > 1 and (any(not x[0] for x in batch) or len({x[0] for x in batch}) != len(batch)):
            blocked = 'ambiguous_order'
        for stamp, accession, kind in sorted(batch, key=lambda x: (x[0] if x[0] is not None else -1, x[1])):
            if kind == 'unknown':
                blocked = 'unknown_revision'
            if kind == 'original' and states:
                blocked = 'competing_originals'
            if kind in ('replace','original'):
                for prior in active:
                    states[prior] = 'superseded'
                active.clear()
            if kind == 'add' and not active:
                blocked = 'missing_baseline'
            active.add(accession)
            states[accession] = 'effective'
    return {a: blocked or s for a,s in states.items()}


def audit(lane, root):
    from ownership_store import fund_identity, revision_kind, cik_id
    firm = lane == 'firm'
    assert lane in ('firm','fund')
    folder = Path(lane)
    receipt = json.loads((folder/'receipt.json').read_text())
    path = folder/(lane+'.sqlite')
    with path.open('rb') as src:
        if hashlib.file_digest(src,'sha256').hexdigest() != receipt['sha256']:
            raise ValueError('artifact digest')
    db = sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)
    domain, tag, period, digest = db.execute('SELECT * FROM generation').fetchone()
    manifest = json.loads(Path('CapitalSignal/data/ownership_market/manifest.json').read_text())
    if (domain, tag, period, digest) != (lane,manifest['tag'],manifest['report_period'],manifest['assets']['ownership-'+lane+'.parquet']['sha256']):
        raise ValueError('generation mismatch')
    if db.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
        raise ValueError('integrity')
    current = {}
    for acc,reporter,day,url,n in db.execute('SELECT accession,reporter_id,filing_date,source_url,count(*) FROM positions GROUP BY 1,2,3,4'):
        if acc in current:
            raise ValueError('multiple filing identities')
        current[acc] = (reporter,day,url,n)
    chains = defaultdict(list)
    registrants = defaultdict(set)
    errors = Counter()
    metadata = {}
    paths = sorted(root.glob('*.json.gz'))
    if not paths:
        raise ValueError('empty archive')
    for p in paths:
        try:
            doc = json.loads(gzip.decompress(p.read_bytes()))
            acc = doc['accession']
            if p.name != acc+'.json.gz' or doc['form'] not in (('13F-HR','13F-HR/A') if firm else ('NPORT-P','NPORT-P/A')):
                raise ValueError('invalid source')
            reg = cik_id(doc.get('manager_cik' if firm else 'registrant_cik'))
            if not reg:
                raise ValueError('invalid registrant')
            reporter = reg if firm else fund_identity(doc,reg)
            registrants[reporter].add(reg)
            if doc['report_date'] != period:
                continue
            day = date.fromisoformat(doc['filing_date']).isoformat()
            stamp = doc.get('accepted_at')
            if stamp:
                parsed = datetime.fromisoformat(stamp)
                stamp = parsed.timestamp() if parsed.tzinfo else None
            kind = revision_kind(doc)
            metadata[acc] = (reporter,day,doc['source'],kind)
            chains[reporter].append((acc,day,stamp,kind))
        except (KeyError,ValueError,TypeError,OSError,EOFError) as exc:
            errors[type(exc).__name__] += 1
    states = {}
    for key, chain in chains.items():
        for acc,state in resolve(chain).items():
            states[acc] = state if len(registrants[key]) == 1 else 'registrant_conflict'
    held = Counter()
    amendments = Counter()
    for acc,state in states.items():
        kind = metadata[acc][3]
        if kind != 'original':
            amendments[kind+'_'+state] += 1
    for acc,row in current.items():
        state = states.get(acc,'unmatched')
        if acc in metadata and row[:3] != metadata[acc][:3]:
            state = 'metadata_conflict'
        if state != 'effective':
            held[state] += row[3]
    count = sum(row[3] for row in current.values())
    if count != manifest['published'][lane]['position_rows'] or not states:
        raise ValueError('missing population')
    result = dict(domain=lane, tag=tag, period=period, archive_files=len(paths), exceptions=dict(errors),
                  revision_status=dict(Counter(states.values())), amendment_filings=dict(amendments),
                  published_rows=count, published_rows_requiring_review=dict(held),
                  effective_accessions_without_published_positions=sum(s=='effective' and a not in current for a,s in states.items()),
                  production_approved=False)
    print(json.dumps(result,sort_keys=True),flush=True)
    (folder/'audit.json').write_text(json.dumps(result,sort_keys=True)+'\n')
    db.close()


if __name__ == '__main__':
    audit(sys.argv[1],Path(sys.argv[2]))
