#!/usr/bin/env python3
"""Read-only WSGI adapter for an isolated, checksum-pinned fundamentals generation.

No production server is provisioned here. The deployment must supply an approved
snapshot directory; generation changes require explicit process replacement.
"""
import datetime as dt
import json
import pathlib
import re
import sqlite3
from contextlib import closing
from urllib.parse import parse_qs

import security_fundamentals_db as sf
from ingest_sp1500_fundamentals import TAGS

MAX_QUERY = 1024
MAX_RESPONSE = 2 * 1024 * 1024
CIK = re.compile(r'[0-9]{10}\Z')
GENERATION = re.compile(r'fundamentals-([a-f0-9]{64})\.sqlite\Z')
ROUTES = {
    'coverage': set(), 'search': {'q', 'limit'},
    'filed': {'cik', 'frequency', 'asof', 'period_end'},
    'normalized': {'cik', 'frequency', 'asof', 'period_end'},
    'history': {'cik', 'metric', 'frequency', 'asof', 'limit'},
    'cash-flow-history': {'cik', 'metric', 'frequency', 'asof', 'limit'},
    'summary': {'cik', 'frequency', 'asof'},
    'multiples': {'cik', 'frequency', 'asof', 'price_date'},
}


def create_app(directory, manifest_name='current.json'):
    """Pin and validate a generation once, then open read-only per request."""
    directory = pathlib.Path(directory).resolve()
    if manifest_name != 'current.json' and not re.fullmatch(
            r'fundamentals-[a-f0-9]{64}\.sqlite\.json', manifest_name):
        raise ValueError('invalid manifest name')
    manifest = json.loads((directory / manifest_name).read_text())
    filename = manifest['database']
    match = GENERATION.fullmatch(filename)
    if not match or match.group(1) != manifest['sha256']:
        raise ValueError('invalid generation identity')
    if manifest['normalization_version'] != sf.NORMALIZATION_VERSION:
        raise ValueError('incompatible normalization version')
    path = directory / filename
    if path.resolve().parent != directory or not path.is_file():
        raise ValueError('snapshot missing or outside directory')
    if path.stat().st_size != manifest['bytes'] or sf.file_sha256(path) != manifest['sha256']:
        raise ValueError('snapshot checksum mismatch')
    uri = path.resolve().as_uri() + '?mode=ro&immutable=1'
    generation = {k: manifest[k] for k in
                  ('sha256', 'source_revision', 'published_at', 'normalization_version',
                   'cache_issuer_denominator', 'counts', 'scope')}

    def respond(start_response, status, payload):
        body = json.dumps(payload, separators=(',', ':'), allow_nan=False).encode('utf-8')
        if len(body) > MAX_RESPONSE:
            status = '413 Payload Too Large'
            body = b'{"error":"response exceeds configured limit"}'
        start_response(status, [('Content-Type', 'application/json; charset=utf-8'),
                                ('Content-Length', str(len(body))),
                                ('Cache-Control', 'no-store'),
                                ('X-Content-Type-Options', 'nosniff')])
        return [body]

    def app(environ, start_response):
        if environ.get('REQUEST_METHOD') != 'GET':
            return respond(start_response, '405 Method Not Allowed', {'error': 'GET required'})
        path_info = environ.get('PATH_INFO', '')
        if not path_info.startswith('/v1/fundamentals/'):
            return respond(start_response, '404 Not Found', {'error': 'unknown endpoint'})
        route = path_info[len('/v1/fundamentals/'):]
        if route not in ROUTES:
            return respond(start_response, '404 Not Found', {'error': 'unknown endpoint'})
        try:
            raw = environ.get('QUERY_STRING', '')
            if len(raw) > MAX_QUERY:
                raise ValueError('query too long')
            params = parse_qs(raw, keep_blank_values=True, strict_parsing=True, max_num_fields=8)
            if set(params) - ROUTES[route] or any(len(v) != 1 or not v[0] for v in params.values()):
                raise ValueError('unexpected, empty or repeated parameter')
            p = {k: v[0] for k, v in params.items()}
            if route == 'coverage':
                data = generation
            else:
                with closing(sqlite3.connect(uri, uri=True)) as db:
                    db.row_factory = sqlite3.Row
                    db.execute('PRAGMA query_only=ON')
                    if route == 'search':
                        data = sf.search(db, p.get('q', ''), int(p.get('limit', 20)))
                    else:
                        cik = p.get('cik', '')
                        if not CIK.fullmatch(cik):
                            raise ValueError('ten-digit CIK required')
                        asof = p.get('asof', dt.date.today().isoformat())
                        if dt.date.fromisoformat(asof).isoformat() != asof:
                            raise ValueError('ISO date required')
                        frequency = p.get('frequency', 'annual')
                        allowed = {'annual', 'quarterly', 'instant'} if route == 'history' else {'annual', 'quarterly'}
                        if frequency not in allowed:
                            raise ValueError('invalid frequency')
                        if not db.execute('SELECT 1 FROM issuer WHERE cik=?', (cik,)).fetchone():
                            return respond(start_response, '404 Not Found', {'error': 'issuer not covered'})
                        if route in ('filed', 'normalized'):
                            end = p.get('period_end')
                            if end and dt.date.fromisoformat(end).isoformat() != end:
                                raise ValueError('ISO date required')
                            reader = sf.statements if route == 'filed' else sf.normalized_statements
                            data = reader(db, cik, frequency, asof, end)
                        elif route == 'cash-flow-history':
                            data = sf.cash_flow_history(db, cik, p.get('metric', ''), frequency,
                                                        asof, int(p.get('limit', 8)))
                        elif route == 'history':
                            metric = p.get('metric', '')
                            if metric not in TAGS:
                                raise ValueError('unknown metric')
                            data = sf.history(db, cik, metric, frequency, asof, int(p.get('limit', 20)))
                        elif route == 'multiples' and 'price_date' in p:
                            if frequency != 'annual':
                                raise ValueError('historical fiscal multiples require annual frequency')
                            data = sf.historical_fiscal_multiples(db, cik, p['price_date'], asof)
                        else:
                            data = sf.metrics(db, cik, frequency, asof)
                            if route == 'multiples':
                                data = {k: data[k] for k in ('cik', 'frequency', 'as_of', 'multiples', 'multiples_status')}
            return respond(start_response, '200 OK', {'generation': generation, 'data': data})
        except (ValueError, OverflowError):
            return respond(start_response, '400 Bad Request', {'error': 'invalid query'})
        except (sqlite3.Error, OSError):
            return respond(start_response, '503 Service Unavailable', {'error': 'generation unavailable'})

    return app


if __name__ == '__main__':
    import argparse
    from wsgiref.simple_server import make_server
    parser = argparse.ArgumentParser(description='Local read-only fundamentals rehearsal')
    parser.add_argument('directory')
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--manifest', default='current.json')
    args = parser.parse_args()
    with make_server('127.0.0.1', args.port, create_app(args.directory, args.manifest)) as server:
        server.serve_forever()
