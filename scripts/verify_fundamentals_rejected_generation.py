#!/usr/bin/env python3
"""Verify the exact rejected full-cache gzip and SQL candidate in runner-local scratch.
No network, publication, or payload export; emit only scalar review evidence.
"""
import gzip, hashlib, io, json, os, pathlib, re, shutil, subprocess
from publish_fundamentals_database import package
root = pathlib.Path(os.environ['RUNNER_TEMP'])
review = root / 'fundamentals-rejected-review'
raw = root / 'fundamentals-production-projection' / 'manifest.json'
db = root / 'fundamentals-production-db'
retained = root / 'fundamentals-rejected-retention'
pin = os.environ['PIN']
raw_bytes = raw.read_bytes()
review_bytes = (review / 'manifest.json').read_bytes()
def strict_json(data):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError('duplicate JSON key')
            result[key] = value
        return result
    def invalid_constant(value):
        raise ValueError('non-finite JSON constant')
    return json.loads(data, object_pairs_hook=pairs, parse_constant=invalid_constant)
def same_json(left, right):
    def encoded(value):
        return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)
    return encoded(left) == encoded(right)
original, candidate = strict_json(raw_bytes), strict_json(review_bytes)
snapshot = strict_json((db / 'current.json').read_bytes())
digest = snapshot['sha256']
revision = subprocess.check_output(['git','rev-parse','HEAD'], text=True).strip()
def require(condition, message):
    if not condition:
        raise RuntimeError(message)
def sha(data):
    return hashlib.sha256(data).hexdigest()
require(re.fullmatch(r'[0-9a-f]{64}', pin), 'invalid source pin')
require(re.fullmatch(r'[0-9a-f]{64}', digest), 'invalid SQL digest')
require(type(candidate.get('transport_schema_version')) is int and
        candidate['transport_schema_version'] == 1 and
        candidate.get('transport_status') == 'verified_gzip' and
        'transport_publication_status' not in candidate,
        'not an unapproved verified review')
require(original['source_input_fingerprint'] == candidate['source_input_fingerprint'] == pin,
        'review and raw source fingerprint differ')
generation_fields = ('sha256', 'source_revision', 'published_at',
                     'normalization_version', 'cache_issuer_denominator', 'counts', 'scope')
require(same_json(original['generation'], candidate['generation']) and
        same_json(candidate['generation'], {k:snapshot[k] for k in generation_fields}) and
        snapshot['sha256'] == digest and snapshot['source_revision'] == revision,
        'review, raw and SQL generations differ')
rows = candidate['issuers']
count_fields = {'issuers', 'stored_facts', 'stored_statements',
                'stored_market_inputs', 'stored_archived_facts'}
require(type(snapshot['counts']) is dict and set(snapshot['counts']) == count_fields and
        all(type(v) is int and v >= 0 for v in snapshot['counts'].values()) and
        all(type(v) is int and v > 0 for v in
            (original['selected_issuer_count'], candidate['selected_issuer_count'],
             snapshot['cache_issuer_denominator'], snapshot['counts']['issuers'])) and
        len(rows) == len(original['issuers']) == original['selected_issuer_count'] ==
        candidate['selected_issuer_count'] == snapshot['cache_issuer_denominator'] ==
        snapshot['counts']['issuers'], 'review coverage differs')
transport_keys = {'transport_file','transport_bytes','transport_sha256','transport_encoding'}
# The retained manifest may add exactly the transport declaration
# and per-issuer transport fields, but may not rewrite raw metadata.
require(same_json({k:v for k,v in candidate.items()
         if k not in {'transport_schema_version','transport_status','issuers'}},
        {k:v for k,v in original.items() if k != 'issuers'}),
        'review manifest metadata differs')
require(same_json([{k:v for k,v in row.items() if k not in transport_keys} for row in rows],
        original['issuers']), 'raw issuer references differ')
expected = {'manifest.json'}
raw_expected = {'manifest.json'}
seen = set()
for row in rows:
    name = row['file'] + '.gz'
    require(row['transport_file'] == name and row['transport_encoding'] == 'gzip' and
            re.fullmatch(r'[0-9]{10}-[0-9a-f]{64}\.json\.gz', name) and
            row['file'] == row['cik'] + '-' + row['sha256'] + '.json' and
            row['cik'] not in seen, 'invalid or duplicate transport reference')
    seen.add(row['cik'])
    expected.add(name)
    raw_expected.add(row['file'])
    require(type(row['bytes']) is int and 0 < row['bytes'] <= 4*1024**2 and
            type(row['transport_bytes']) is int and
            0 < row['transport_bytes'] <= 4*1024**2, 'invalid bundle length')
    p = review / name
    source = raw.parent / row['file']
    require(p.is_file() and not p.is_symlink() and
            p.stat().st_size == row['transport_bytes'] and
            source.is_file() and not source.is_symlink() and
            source.stat().st_size == row['bytes'], 'transport or raw file differs')
    packed = p.read_bytes()
    require(len(packed) == row['transport_bytes'] and
            sha(packed) == row['transport_sha256'], 'transport readback differs')
    # Bounded independent inflation defeats a rehashed compressed
    # object that no longer reconstructs the pinned original bytes.
    with gzip.GzipFile(fileobj=io.BytesIO(packed), mode='rb') as stream:
        restored = stream.read(row['bytes'] + 1)
    raw_payload = source.read_bytes()
    require(len(restored) == row['bytes'] and sha(restored) == row['sha256'] and
            restored == raw_payload, 'inflated transport differs from pinned raw bundle')
require(len(expected) == len(rows)+1 and
        {p.name for p in review.iterdir()} == expected and
        {p.name for p in raw.parent.iterdir()} == raw_expected,
        'review or raw inventory differs')
review_total = sum(p.stat().st_size for p in review.iterdir())
require(review_total <= 600_000_000, 'review exceeds unchanged public budget')
# Previous SQL compressed size was ~687 MB. Bound local scratch to
# 1 GB. Full gzip and SQL payloads must not enter public artifacts.
budget = 1_000_000_000
require(shutil.disk_usage(root).free >= 2*budget, 'insufficient review staging disk')
retained.mkdir(exist_ok=False)
sql = retained / 'sql'
sql.mkdir()
sql_manifest = package(db, sql, pin)
require(same_json(sql_manifest['database'],
                  {k:v for k,v in snapshot.items() if k not in ('published_at','previous_database')}) and
        sql_manifest['source_input_fingerprint'] == pin,
        'offline SQL package differs')
receipt = {'publication_allowed':False,'payload_retention':'runner_local_only',
           'source_input_fingerprint':pin,
           'source_revision':revision,'generation':digest,'issuer_count':len(rows),
           'raw_manifest_sha256':sha(raw_bytes),
           'review_manifest_sha256':sha(review_bytes),'review_total_bytes':review_total,
           'sql_manifest_sha256':sha((sql/'database-manifest.json').read_bytes()),
           'sql_part_count':len(sql_manifest['parts']),
           'sql_compressed_bytes':sum(p['bytes'] for p in sql_manifest['parts'])}
scratch_bytes = review_total + sum(p.stat().st_size for p in retained.rglob('*') if p.is_file())
require(scratch_bytes <= budget, 'review scratch exceeds 1 GB cap; no upload')
receipt['scratch_bytes'] = scratch_bytes
# The only exported file contains explicitly constructed scalar
# digests/counts, not manifests, SQL, issuer rows or file inventories.
(retained / 'receipt.json').write_text(json.dumps(receipt,sort_keys=True)+'\n')
print('FUNDAMENTALS_REJECTED_REVIEW_RECEIPT '+json.dumps(receipt,sort_keys=True),flush=True)
with open(os.environ['GITHUB_OUTPUT'],'a') as f:
    print('ready=true',file=f)
