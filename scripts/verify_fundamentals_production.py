#!/usr/bin/env python3
"""Read-only production static projection acceptance probe; no SEC requests or writes."""
import argparse
import gzip
import hashlib
import io
import json
import math
import pathlib
import re
import time
from urllib.request import Request, urlopen

# The existing public site redirects www to the apex host. Start at the
# canonical HTTPS origin and retain the exact-URL/no-redirect gate.
BASE = 'https://ainvestmentbank.ai/CapitalSignal/'
PILOTS = {'NVDA': '0001045810', 'AAPL': '0000320193',
          'KDP': '0001418135', 'SPGI': '0000064040'}
STATEMENTS = {'income_statement', 'balance_sheet', 'cash_flow'}
MAX_MANIFEST = 16 * 1024 * 1024
MAX_BUNDLE = 4 * 1024 * 1024

def require(condition, message):
    if not condition:
        raise ValueError(message)

def digest(body):
    return hashlib.sha256(body).hexdigest()

MANIFEST_TRANSPORT_KEYS = ('transport_schema_version', 'transport_status',
                           'transport_publication_status')
ENTRY_TRANSPORT_KEYS = ('transport_file', 'transport_bytes', 'transport_sha256',
                        'transport_encoding')


def transport_mode(manifest):
    if not any(key in manifest for key in MANIFEST_TRANSPORT_KEYS):
        return 'raw'
    require(type(manifest.get('transport_schema_version')) is int and
            manifest['transport_schema_version'] == 1 and
            manifest.get('transport_status') == 'verified_gzip' and
            manifest.get('transport_publication_status') == 'approved',
            'unsupported or unapproved transport manifest')
    return 'gzip'


def bundle_filename(entry, mode):
    require(isinstance(entry.get('cik'), str) and
            re.fullmatch(r'[0-9]{10}', entry['cik']) and
            isinstance(entry.get('sha256'), str) and
            re.fullmatch(r'[a-f0-9]{64}', entry['sha256']) and
            entry.get('file') == entry['cik'] + '-' + entry['sha256'] + '.json' and
            type(entry.get('bytes')) is int and 1 <= entry['bytes'] <= MAX_BUNDLE,
            'invalid immutable raw bundle reference')
    if mode == 'raw':
        require(not any(key in entry for key in ENTRY_TRANSPORT_KEYS),
                'unexpected transport metadata on raw entry')
        return entry['file']
    require(mode == 'gzip' and entry.get('transport_file') == entry['file'] + '.gz' and
            entry.get('transport_encoding') == 'gzip' and
            isinstance(entry.get('transport_sha256'), str) and
            re.fullmatch(r'[a-f0-9]{64}', entry['transport_sha256']) and
            type(entry.get('transport_bytes')) is int and
            1 <= entry['transport_bytes'] <= MAX_BUNDLE,
            'invalid immutable gzip bundle reference')
    return entry['transport_file']


def require_raw_gzip_headers(headers):
    mime = headers.get('content-type', '').split(';', 1)[0].strip().lower()
    require(mime in ('application/gzip', 'application/x-gzip') and
            not headers.get('content-encoding'),
            'raw gzip HTTP MIME and no Content-Encoding required')


def decode_bundle(entry, manifest, body, headers=None):
    mode = transport_mode(manifest)
    bundle_filename(entry, mode)
    if mode == 'gzip':
        require_raw_gzip_headers(headers or {})
        require(len(body) == entry['transport_bytes'] and
                digest(body) == entry['transport_sha256'],
                'compressed byte or digest mismatch')
        # Read no more than declared raw length + 1, including on hostile input.
        # GzipFile verifies the gzip checksum/trailer when EOF is reached.
        with gzip.GzipFile(fileobj=io.BytesIO(body), mode='rb') as stream:
            body = stream.read(entry['bytes'] + 1)
    require(len(body) == entry['bytes'] and digest(body) == entry['sha256'],
            'raw byte or digest mismatch')
    return body


def fetch(path, cap, *, raw_gzip=False):
    url = BASE + path
    request = Request(url, headers={'User-Agent': 'CapitalSignal production readback',
                                    'Cache-Control': 'no-cache',
                                    'Accept-Encoding': 'identity'})
    start = time.perf_counter()
    with urlopen(request, timeout=12) as response:
        require(response.status == 200, f'HTTP {response.status}: {url}')
        require(response.geturl() == url, f'unexpected redirect: {response.geturl()}')
        headers = {k.lower(): v for k, v in response.headers.items()}
        if raw_gzip:
            require_raw_gzip_headers(headers)
        body = response.read(cap + 1)
    require(len(body) <= cap, f'oversize response: {url}')
    elapsed = (time.perf_counter() - start) * 1000
    return (body, elapsed, headers) if raw_gzip else (body, elapsed)

def check_bundle(entry, manifest, body):
    cik = entry['cik']
    require(len(body) == entry['bytes'] and digest(body) == entry['sha256'],
            f'byte or digest mismatch: {cik}')
    bundle = json.loads(body)
    require(bundle['generation'] == manifest['generation'] and
            bundle['as_of'] == manifest['as_of'] and
            bundle['issuer']['cik'] == cik and
            bundle['issuer']['ticker'] == entry['ticker'], f'identity mismatch: {cik}')
    evidence = {}
    for frequency in ('annual', 'quarterly'):
        view = bundle['views'][frequency]
        norm = view['normalized']
        require(norm['cik'] == cik and norm['period_type'] == frequency and
                norm['coverage'] == entry['coverage'][frequency] and
                set(norm['statements']) == STATEMENTS, f'normalized mismatch: {cik}/{frequency}')
        available = 0
        for rows in norm['statements'].values():
            for row in rows:
                obs = row['observation']
                if obs is None:
                    require(row['status'] == 'unavailable', 'missing observation status')
                    continue
                require(row['status'] == 'available' and obs['unit'] and obs['inputs'] and
                        isinstance(obs['value'], (int, float)) and math.isfinite(obs['value']),
                        'invalid normalized observation')
                require(all(x.get('accession') and x.get('source_url') and x.get('filed')
                            for x in obs['inputs']), 'missing normalized lineage')
                available += 1
        require(available == norm['coverage']['available'] > 0 and
                sum(len(rows) for rows in norm['statements'].values()) ==
                norm['coverage']['catalog_metrics'], 'normalized denominator mismatch')
        filed = view['filed']
        require(len(filed) == 3 and {x['statement'] for x in filed} == STATEMENTS,
                f'filed tables incomplete: {cik}/{frequency}')
        for row in filed:
            accession = row['accession'].replace('-', '')
            prefix = f'https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession}/'
            require(row['cik'] == cik and row['source_url'].startswith(prefix) and
                    row['rows'] and row['period_end'] and row['filed'],
                    'invalid filed report provenance')
        require(view['summary']['cik'] == cik and bool(view['history']) and
                bool(view['cash_flow_history']), 'missing summary/history')
        evidence[frequency] = {'coverage': norm['coverage'], 'filed_reports': 3,
                               'normalized_period': norm['period_end'],
                               'filed_periods': sorted({x['period_end'] for x in filed})}
    multiple = bundle['historical_fiscal_multiples']
    market = multiple['inputs']['market']
    require(multiple['basis'] == 'retrospective_fiscal_year_end_not_point_in_time_or_current'
            and market['price_date'] and market['price_source_url'] and market['eps_source_url']
            and market['weighted_average_diluted_shares'] > 0
            and math.isclose(multiple['multiples']['pe'],
                             market['close_price'] / market['reported_diluted_eps'], rel_tol=1e-10),
            'historical P/E mismatch')
    require(multiple['multiples']['ev_ebitda'] is None and
            multiple['multiples']['ev_revenue'] is None, 'unexpected historical EV multiples')
    return evidence

def probe(expected_bytes, reader=fetch):
    expected = json.loads(expected_bytes)
    live, manifest_ms = reader('data/fundamentals/read_projection/manifest.json', MAX_MANIFEST)
    require(live == expected_bytes, 'production manifest does not match pinned repository bytes')
    manifest = json.loads(live)
    entries = manifest['issuers']
    require(manifest['schema_version'] == 1 and
            len(entries) == manifest['selected_issuer_count'] and
            len({x['cik'] for x in entries}) == len(entries), 'manifest count mismatch')
    require(manifest['generation']['sha256'] == expected['generation']['sha256'],
            'generation mismatch')
    available = {f: sum(x['coverage'][f]['available'] for x in entries)
                 for f in ('annual', 'quarterly')}
    denominator = {f: sum(x['coverage'][f]['catalog_metrics'] for x in entries)
                   for f in ('annual', 'quarterly')}
    mode = transport_mode(manifest)
    for entry in entries:
        bundle_filename(entry, mode)
    pilot_entries = {x['ticker']: x for x in entries if x['ticker'] in PILOTS}
    require({k: v['cik'] for k, v in pilot_entries.items()} == PILOTS, 'pilot coverage missing')
    evidence, samples = {}, []
    for ticker, entry in sorted(pilot_entries.items()):
        path = 'data/fundamentals/read_projection/' + bundle_filename(entry, mode)
        for _ in range(3):
            if mode == 'gzip':
                packed, elapsed, headers = reader(path, entry['transport_bytes'], raw_gzip=True)
                body = decode_bundle(entry, manifest, packed, headers)
            else:
                packed, elapsed = reader(path, entry['bytes'])
                body = decode_bundle(entry, manifest, packed)
            evidence[ticker] = check_bundle(entry, manifest, body)
            samples.append(elapsed)
    # Confirm the published workspace actually references this read projection.
    page, page_ms = reader('fundamentals/', 2 * 1024 * 1024)
    workspace, workspace_ms = reader('fundamentals/workspace.js', 2 * 1024 * 1024)
    require(b'workspace.js' in page and b'read_projection/' in workspace,
            'production workspace wiring not found')
    samples.sort()
    return {'generation': manifest['generation'], 'manifest_sha256': digest(live),
            'issuer_count': len(entries), 'transport_mode': mode, 'available_metric_slots': available,
            'catalog_metric_slots': denominator, 'pilot_evidence': evidence,
            'manifest_http_ms': manifest_ms, 'page_http_ms': page_ms,
            'workspace_http_ms': workspace_ms, 'bundle_http_samples': len(samples),
            'bundle_http_p50_ms': samples[math.ceil(.5 * len(samples)) - 1],
            'bundle_http_p95_ms': samples[math.ceil(.95 * len(samples)) - 1],
            'scope': 'live static HTTP transport and exact pinned data readback; not browser interaction, dynamic API latency or full financial statement coverage'}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('expected_manifest', type=pathlib.Path)
    args = parser.parse_args()
    expected = args.expected_manifest.read_bytes()
    require(len(expected) <= MAX_MANIFEST, 'oversize expected manifest')
    # One bounded retry permits deployment propagation or a transient network
    # error; stale or inconsistent data is never reported as successful.
    for attempt in range(2):
        try:
            print('FUNDAMENTALS_PRODUCTION_READBACK ' + json.dumps(probe(expected)), flush=True)
            return
        except Exception as exc:
            print(f'production readback attempt {attempt + 1}: {type(exc).__name__}: {exc}', flush=True)
            if attempt:
                raise
            time.sleep(10)

if __name__ == '__main__':
    main()
