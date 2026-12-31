#!/usr/bin/env python3
"""Resumable, all-form EDGAR catalogue and complete-submission archive.

Filing-date coverage starts 2025-09-30; holdings report dates are filtered
separately. Original accessions are immutable. Completion is measured, not assumed.
"""
import collections
import email.utils
import datetime as dt
import gzip
import hashlib
import io
import http.client
import html
import tarfile
import functools
import json
import os
import pathlib
import tempfile
import re
import time
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

ROOT = pathlib.Path(__file__).resolve().parents[1] / 'CapitalSignal' / 'data'
START = os.getenv('SEC_HISTORY_START', '2025-09-30')
PRIORITY = {'13F-HR', '13F-HR/A', 'NPORT-P', 'NPORT-P/A', 'N-PX', 'N-PX/A',
            'SC 13D', 'SC 13D/A', 'SC 13G', 'SC 13G/A', 'SCHEDULE 13D', 'SCHEDULE 13G'}
INVESTOR_FORMS = PRIORITY | {'13F-NT', '13F-NT/A', 'SCHEDULE 13D/A', 'SCHEDULE 13G/A'}
POSITION_FORMS = {'13F-HR', '13F-HR/A', 'NPORT-P', 'NPORT-P/A'}
LAST_REQUEST = 0.0
REQUEST_LOCK = threading.Lock()
NORMALIZER_VERSION = 2
LIVE_FEED_STATUS = {'status': 'not_checked', 'new_accessions': 0}
RUN_ARCHIVE_BUDGET_BYTES = 100_000_000
# Release assets include tar headers, padding and a manifest in addition to the
# compressed-original budget. The largest measured repository shard is
# 119,920,640 bytes; keep retrieval bounded while allowing that evidence back
# through the checksum-verified normalizer.
MAX_RELEASE_SHARD_BYTES = 125_000_000
BATCH_LIMIT_ERRORS = {
    'SEC submission exceeds remaining compressed archive budget',
    'SEC submission exceeded batch time budget',
}

class BatchBudgetExceeded(ValueError):
    """A resumable worker boundary, not a source failure."""


class ArchiveBudget:
    """Thread-safe compressed archive budget shared by download workers."""
    def __init__(self, limit):
        self.limit = limit
        self.used = 0
        self.lock = threading.Lock()

    def reserve(self, amount):
        with self.lock:
            if self.used + amount > self.limit:
                return False
            self.used += amount
            return True

    def release(self, amount):
        with self.lock:
            self.used = max(0, self.used - amount)


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(data, separators=(',', ':'), allow_nan=False).encode()
    payload = gzip.compress(raw, mtime=0) if path.suffix == '.gz' else raw
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as staged:
            temporary = pathlib.Path(staged.name)
            staged.write(payload)
            staged.flush()
            os.fsync(staged.fileno())
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)

def load(path, default=None):
    if not path.exists():
        return default
    raw = path.read_bytes()
    return json.loads(gzip.decompress(raw) if path.suffix == '.gz' else raw)

def retry_at(exc, now=None):
    """Persist timed cooldowns, including SEC Retry-After, across worker runs."""
    now = now or dt.datetime.now(dt.timezone.utc)
    code = getattr(exc, 'code', None)
    seconds = 1800 if code == 403 else 900 if code == 429 else 300
    value = (getattr(exc, 'headers', None) or {}).get('Retry-After')
    if value:
        try:
            seconds = max(seconds, float(value))
        except ValueError:
            try:
                when = email.utils.parsedate_to_datetime(value)
                seconds = max(seconds, (when - now).total_seconds())
            except (ValueError, TypeError, OverflowError):
                pass
    return (now + dt.timedelta(seconds=seconds)).isoformat()


def retry_due(value, now=None):
    if not value:
        return True
    try:
        when = dt.datetime.fromisoformat(value.replace('Z', '+00:00'))
        if when.tzinfo is None:
            when = when.replace(tzinfo=dt.timezone.utc)
        return when <= (now or dt.datetime.now(dt.timezone.utc))
    except (ValueError, TypeError):
        return False


def open_sec(request, deadline=None, stop_event=None):
    """Retry transient SEC and network failures; access blocks stop immediately.

    At most three requests, separated by 15/45 seconds or Retry-After.
    Longer requested pauses are left to the next scheduled worker.
    """
    global LAST_REQUEST
    for attempt in range(3):
        # Coordinate all worker request starts under one aggregate SEC rate limiter.
        with REQUEST_LOCK:
            if stop_event is not None and stop_event.is_set():
                raise BatchBudgetExceeded('SEC worker paused after another download reported an access failure')
            time.sleep(max(0, 0.4 - (time.monotonic() - LAST_REQUEST)))
            LAST_REQUEST = time.monotonic()
        try:
            return urllib.request.urlopen(request, timeout=60)
        except urllib.error.HTTPError as exc:
            if exc.code not in (500, 502, 503, 504) or attempt == 2:
                if stop_event is not None and exc.code in (403, 429, 500, 502, 503, 504):
                    stop_event.set()
                raise
            delay = (15, 45)[attempt]
            value = (exc.headers or {}).get('Retry-After')
            if value:
                try:
                    delay = max(delay, float(value))
                except ValueError:
                    try:
                        when = email.utils.parsedate_to_datetime(value)
                        delay = max(delay, (when - dt.datetime.now(dt.timezone.utc)).total_seconds())
                    except (ValueError, TypeError, OverflowError):
                        raise exc
            if delay > 120 or (deadline is not None and time.monotonic() + delay + 60 >= deadline):
                if stop_event is not None:
                    stop_event.set()
                raise
            print(json.dumps({'event': 'sec_503_retry', 'source': request.full_url,
                              'attempt': attempt + 2, 'pause_seconds': delay}), flush=True)
            exc.close()
            time.sleep(delay)
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            delay = (15, 45)[min(attempt, 1)]
            if attempt == 2 or (deadline is not None and time.monotonic() + delay + 60 >= deadline):
                if stop_event is not None:
                    stop_event.set()
                raise
            time.sleep(delay)

def fetch(url, limit=80_000_000):
    req = urllib.request.Request(url, headers={
        'User-Agent': os.getenv('SEC_USER_AGENT', 'CapitalSignal Research hello@ainvestmentbank.ai'),
        'Accept-Encoding': 'identity'})
    with open_sec(req) as resp:
        raw = resp.read(limit + 1)
    if len(raw) > limit:
        raise ValueError('Response exceeds configured byte limit; requires larger archive storage')
    return raw

def archive_submission(url, path, archive_limit, raw_limit=512_000_000, deadline=None, budget=None, stop_event=None):
    """Stream an original into atomic gzip staging with bounded disk and memory."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    reserved = 0
    committed = False
    try:
        req = urllib.request.Request(url, headers={
            'User-Agent': os.getenv('SEC_USER_AGENT', 'CapitalSignal Research hello@ainvestmentbank.ai'),
            'Accept-Encoding': 'identity'})
        digest, size, prefix = hashlib.sha256(), 0, b''
        with open_sec(req, deadline=deadline, stop_event=stop_event) as response:
            expected = response.headers.get('Content-Length')
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as staged:
                temporary = pathlib.Path(staged.name)
                with gzip.GzipFile(fileobj=staged, mode='wb', filename='', mtime=0) as packed:
                    while True:
                        if deadline is not None and time.monotonic() >= deadline:
                            raise BatchBudgetExceeded('SEC submission exceeded batch time budget')
                        chunk = response.read(64 * 1024)
                        if not chunk:
                            break
                        size += len(chunk)
                        if size > raw_limit:
                            raise ValueError('SEC submission exceeds streaming raw byte limit')
                        prefix = (prefix + chunk)[:1000]
                        digest.update(chunk)
                        packed.write(chunk)
                        current = staged.tell()
                        if current > archive_limit:
                            raise BatchBudgetExceeded('SEC submission exceeds remaining compressed archive budget')
                        if budget is not None:
                            growth = current - reserved
                            if growth and not budget.reserve(growth):
                                raise BatchBudgetExceeded('SEC submission exceeds remaining compressed archive budget')
                            reserved = current
                final_size = staged.tell()
                if final_size > archive_limit:
                    raise BatchBudgetExceeded('SEC submission exceeds remaining compressed archive budget')
                if budget is not None:
                    growth = final_size - reserved
                    if growth and not budget.reserve(growth):
                        raise BatchBudgetExceeded('SEC submission exceeds remaining compressed archive budget')
                    reserved = final_size
        if expected is not None and size != int(expected):
            raise ValueError('Incomplete SEC submission: Content-Length mismatch')
        if b'<SEC-DOCUMENT>' not in prefix.upper():
            raise ValueError('Response is not a complete SEC submission')
        result = dict(sha256=digest.hexdigest(), raw_bytes=size,
                      archive_bytes=temporary.stat().st_size)
        temporary.replace(path)
        committed = True
        return result
    finally:
        if not committed and budget is not None and reserved:
            budget.release(reserved)
        if temporary is not None:
            temporary.unlink(missing_ok=True)

def quarters(start, end):
    day = dt.date.fromisoformat(start)
    year, quarter = day.year, (day.month - 1) // 3 + 1
    while (year, quarter) <= (end.year, (end.month - 1) // 3 + 1):
        yield year, quarter
        year, quarter = (year + 1, 1) if quarter == 4 else (year, quarter + 1)

def parse_master(raw, start):
    result = {}
    for line in raw.decode('latin-1').splitlines():
        parts = line.split('|')
        if len(parts) != 5 or not parts[0].isdigit():
            continue
        cik, name, form, filed, filename = parts
        if filed < start:
            continue
        match = re.fullmatch(r'edgar/data/\d+/(\d{10}-\d{2}-\d{6})\.txt', filename)
        if not match:
            continue
        accession = match.group(1)
        result[accession] = {'cik': cik.zfill(10), 'name': name, 'form': form,
            'filing_date': filed, 'accession': accession,
            'source': 'https://www.sec.gov/Archives/' + filename}
    return sorted(result.values(), key=lambda x: (x['filing_date'], x['accession']))

def parse_current_feed(raw):
    """Parse SEC's Latest Filings Atom feed into accession-addressed catalogue rows."""
    root = ET.fromstring(raw)
    rows = []
    for entry in root.iter():
        if entry.tag.rsplit('}', 1)[-1].lower() != 'entry':
            continue
        values = {}
        for child in entry.iter():
            name = child.tag.rsplit('}', 1)[-1].lower()
            if name in ('id', 'title', 'updated', 'summary') and child.text:
                values.setdefault(name, child.text.strip())
        href = next((node.attrib.get('href', '') for node in entry.iter()
                     if node.tag.rsplit('}', 1)[-1].lower() == 'link'
                     and node.attrib.get('href')), '')
        match = re.search(r'/edgar/data/(\d+)/(\d{18})(?:/|[-.]|$)', href)
        accession_match = re.search(r'(\d{10}-\d{2}-\d{6})',
                                    values.get('id', '') + ' ' + href + ' ' + values.get('summary', ''))
        if not match or not accession_match:
            continue
        cik = match.group(1).zfill(10)
        accession = accession_match.group(1)
        form = next((node.attrib.get('term', '').strip() for node in entry.iter()
                     if node.tag.rsplit('}', 1)[-1].lower() == 'category'
                     and node.attrib.get('term')), '')
        if not form:
            form = values.get('title', '').split(' - ', 1)[0].strip()
        filed = values.get('updated', '')[:10]
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', filed):
            found = re.search(r'Filed:\s*(\d{4}-\d{2}-\d{2})',
                              values.get('summary', ''), re.I)
            filed = found.group(1) if found else ''
        filing_provenance = {}
        if form in ('N-PX', 'N-PX/A'):
            # The Atom update timestamp is not an independently established
            # literal filing date. Preserve existing discovery fallback rather
            # than dropping a valid source identity, and flag it provisional.
            summaries = [' '.join(n.itertext()) for n in entry.iter()
                         if n.tag.rsplit('}', 1)[-1].lower() == 'summary']
            summary = re.sub(r'<[^>]{0,1024}>', ' ', html.unescape(' '.join(summaries)))
            labels = re.findall(r'(?i)\bFiled\s*:', summary)
            dates = re.findall(r'(?i)\bFiled\s*:\s*(\d{4}-\d{2}-\d{2})(?![\d-])', summary)
            literal = None
            if labels and len(labels) == len(dates) and len(set(dates)) == 1:
                try:
                    candidate = dt.date.fromisoformat(dates[0])
                    if candidate.isoformat() == dates[0]:
                        literal = dates[0]
                except ValueError:
                    pass
            if literal is not None:
                filed = literal
            filing_provenance = {
                'filing_date_source': 'atom_summary_filed' if literal else 'atom_fallback_unverified',
                'filing_date_provisional': literal is None,
                'atom_updated': values.get('updated') or None,
            }
        if not filed or not form:
            continue
        rows.append({'cik': cik, 'name': values.get('title', ''),
            'form': form, 'filing_date': filed, 'accession': accession,
            'source': f'https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession}.txt',
            'discovery_source': 'sec_latest_filings_atom',
            'feed_observed_at': dt.datetime.now(dt.timezone.utc).isoformat(),
            **filing_provenance})
    return rows


def current_feed_rows(start, known_accessions):
    """Walk newest SEC feed pages until reaching an accession already catalogued."""
    discovered, seen = [], set()
    page_size = 100
    for offset in range(0, 1000, page_size):
        url = ('https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent'
               f'&owner=include&count={page_size}&start={offset}&output=atom')
        # A socket can time out after the HTTP connection succeeds, during
        # response.read(). Retry only this idempotent feed page; never treat a
        # partial response as a successful empty page.
        for attempt in range(3):
            try:
                page = parse_current_feed(fetch(url, limit=2_000_000))
                break
            except (TimeoutError, ConnectionError, http.client.IncompleteRead,
                    urllib.error.URLError) as exc:
                if attempt == 2:
                    raise
                delay = (2, 5)[attempt]
                print(json.dumps({'event': 'sec_live_feed_retry',
                    'offset': offset, 'attempt': attempt + 2,
                    'pause_seconds': delay, 'error': str(exc)}), flush=True)
                time.sleep(delay)
        if not page:
            break
        overlap = False
        for row in page:
            if row['accession'] in known_accessions or row['accession'] in seen:
                overlap = True
                continue
            seen.add(row['accession'])
            if row['filing_date'] >= start:
                discovered.append(row)
        if overlap or len(page) < page_size:
            break
    return discovered


def reconcile_npx_catalogue_quarters(history, rows, locations):
    """Resolve duplicate N-PX identities only with unique, consistent master proof.

    Persist original Atom evidence before cleanup. Never move archived originals.
    Conflicting/unconfirmed duplicates stay on disk but are held from the queue.
    """
    rejected, failures, removals, receipts = set(), [], collections.defaultdict(set), {}
    for accession, entries in locations.items():
        if len(entries) < 2:
            continue
        masters = [(path, row) for path, row in entries
                   if row.get('discovery_source') != 'sec_latest_filings_atom']
        valid = False
        if len(masters) == 1:
            master_path, authority = masters[0]
            try:
                filed = dt.date.fromisoformat(authority['filing_date'])
                key = f'{filed.year}Q{(filed.month - 1) // 3 + 1}.json.gz'
                valid = (filed.isoformat() == authority['filing_date']
                         and master_path.name == key
                         and all(row.get('cik') == authority.get('cik')
                                 and row.get('form') == authority.get('form')
                                 and (row is authority or
                                      (row.get('discovery_source') == 'sec_latest_filings_atom'
                                       and (row.get('filing_date_provisional') is not False
                                            or row.get('filing_date') == authority['filing_date'])))
                                 for _, row in entries))
            except (KeyError, TypeError, ValueError):
                valid = False
        if not valid:
            rejected.update(id(row) for _, row in entries)
            failures.append({'source': 'npx_adjacent_quarter_reconciliation',
                'accession': accession, 'error': 'duplicate held: no unique consistent master proof',
                'filing_dates': sorted({str(row.get('filing_date')) for _, row in entries})})
            continue
        evidence = [{'quarter_file': path.name, 'row': row} for path, row in entries]
        evidence.sort(key=lambda item: (item['quarter_file'],
                      json.dumps(item['row'], sort_keys=True, separators=(',', ':'))))
        digest = hashlib.sha256(json.dumps(evidence, sort_keys=True,
                     separators=(',', ':')).encode()).hexdigest()
        receipts[digest] = {'accession': accession, 'master': authority, 'evidence': evidence}
        for path, row in entries:
            if row is not authority:
                rejected.add(id(row))
                removals[path].add(accession)
    if receipts:
        receipt_path = history / 'catalogue' / 'reconciliation' / 'npx-adjacent.json.gz'
        try:
            previous = load(receipt_path, {})
            if not isinstance(previous, dict):
                raise ValueError('invalid N-PX reconciliation receipt')
            updated = dict(previous)
            updated.update(receipts)
            if updated != previous:
                save(receipt_path, updated)
            for path, accessions in sorted(removals.items()):
                retained = load(path, [])
                cleaned = [row for row in retained
                           if not (row.get('accession') in accessions
                                   and row.get('discovery_source') == 'sec_latest_filings_atom')]
                if cleaned != retained:
                    save(path, cleaned)
        except Exception as exc:
            # Unique master proof still prevents duplicate intake in this run.
            # Retry unfinished cleanup on the next existing run.
            failures.append({'source': 'npx_adjacent_quarter_reconciliation',
                             'error': 'receipt/cleanup failed: ' + str(exc)})
    if rejected:
        rows = [row for row in rows if id(row) not in rejected]
    return rows, failures


def catalogue(root, start, today):
    history = root / 'history'
    rows, failures = [], []
    quarter_sources = []
    for year, quarter in quarters(start, today):
        key = f'{year}Q{quarter}'
        path = history / 'catalogue' / (key + '.json.gz')
        meta_path = history / 'catalogue' / (key + '.meta.json')
        meta = load(meta_path, {})
        # Recheck historical indexes weekly for SEC post-acceptance corrections.
        fetched = meta.get('fetched_date', '1900-01-01')
        stale = (today - dt.date.fromisoformat(fetched)).days >= 7
        current = (year, quarter) == (today.year, (today.month - 1) // 3 + 1)
        if not path.exists() or stale or (current and fetched != today.isoformat()):
            url = f'https://www.sec.gov/Archives/edgar/full-index/{year}/QTR{quarter}/master.idx'
            try:
                entries = parse_master(fetch(url), start)
                if not entries:
                    raise ValueError('Empty filing catalogue')
                # The nightly master index can lag the Atom feed. Keep previously
                # observed feed-only accessions until the master confirms them;
                # never retain missing old master-only rows as official membership.
                # A master row wins on accession (including corrected metadata).
                master_accessions = {entry['accession'] for entry in entries}
                old_rows = load(path, [])
                target_forms = ('N-PX', 'N-PX/A')
                npx_candidates = {row['accession'] for row in entries + old_rows
                    if row.get('form') in target_forms and row.get('accession')}
                retained_feed, npx_atom_rows = {}, []
                # N-PX master overlap must pass the same receipt/hold gate as
                # cross-quarter overlap. Otherwise refresh discards the only
                # conflicting literal Atom date or source identity before review.
                for row in old_rows:
                    accession = row.get('accession')
                    if row.get('discovery_source') != 'sec_latest_filings_atom' or not accession:
                        continue
                    if accession in npx_candidates:
                        npx_atom_rows.append(row)
                    elif accession not in master_accessions:
                        retained_feed[accession] = row
                retained = list(retained_feed.values()) + npx_atom_rows
                save(path, sorted(entries + retained,
                    key=lambda row: (row['filing_date'], row['accession'])))
                save(meta_path, {'source': url, 'fetched_date': today.isoformat(),
                    'filings': len(entries),
                    'retained_feed_only_at_master_refresh': len({r['accession'] for r in retained
                        if r['accession'] not in master_accessions})})
            except Exception as exc:
                failures.append({'quarter': key, 'error': str(exc)})
        quarter_rows = load(path, [])
        rows.extend(quarter_rows)
        quarter_sources.append((path, quarter_rows))
    # Include observations with a different form when any observation of the
    # same accession is N-PX; a form mismatch must not disappear before the gate.
    npx_accessions = {row['accession'] for row in rows if row.get('form') in ('N-PX', 'N-PX/A')}
    npx_locations = collections.defaultdict(list)
    for path, quarter_rows in quarter_sources:
        for row in quarter_rows:
            if row['accession'] in npx_accessions:
                npx_locations[row['accession']].append((path, row))
    # The quarterly index is updated nightly. Poll SEC's current-filings feed on
    # every worker run so same-day accepted filings are not held until tomorrow.
    known_accessions = {row['accession'] for row in rows}
    rows, reconciliation_failures = reconcile_npx_catalogue_quarters(history, rows, npx_locations)
    failures.extend(reconciliation_failures)
    global LIVE_FEED_STATUS
    LIVE_FEED_STATUS = {'status': 'checking', 'new_accessions': 0}
    try:
        live_rows = current_feed_rows(start, known_accessions)
        LIVE_FEED_STATUS = {'status': 'ok', 'new_accessions': len(live_rows)}
        # Preserve literal SEC filing dates across processing-day quarter boundaries.
        live_by_quarter = collections.defaultdict(list)
        for row in live_rows:
            filed = dt.date.fromisoformat(row['filing_date'])
            if filed.isoformat() != row['filing_date']:
                raise ValueError('Noncanonical live filing date')
            key = f'{filed.year}Q{(filed.month - 1) // 3 + 1}'
            live_by_quarter[key].append(row)
        # The feed contract returns only previously unseen accessions. Reject
        # a violation before writing any quarter; it must not clear a hold.
        new_accessions = [row['accession'] for row in live_rows]
        if (len(set(new_accessions)) != len(new_accessions)
                or known_accessions.intersection(new_accessions)):
            raise ValueError('Unexpected duplicate live filing accession')
        # Preserve every retained observation, including held same-quarter
        # N-PX master/Atom conflicts. Keying old rows by accession here would
        # discard evidence and let a later run admit an unresolved identity.
        for key, additions in sorted(live_by_quarter.items()):
            quarter_path = history / 'catalogue' / (key + '.json.gz')
            retained = load(quarter_path, [])
            if {row['accession'] for row in retained}.intersection(
                    row['accession'] for row in additions):
                raise ValueError('Live filing overlaps retained quarter')
            save(quarter_path, sorted(retained + additions,
                key=lambda row: (row['filing_date'], row['accession'])))
        if live_rows:
            rows.extend(live_rows)
        print(json.dumps({'event': 'sec_latest_filings_feed',
            'new_accessions': len(live_rows),
            'feed_observed_at': dt.datetime.now(dt.timezone.utc).isoformat()}), flush=True)
    except Exception as exc:
        LIVE_FEED_STATUS = {'status': 'error', 'new_accessions': 0,
            'checked_at': dt.datetime.now(dt.timezone.utc).isoformat(), 'error': str(exc)}
        failures.append({'source': 'sec_latest_filings_atom', 'error': str(exc)})
    return rows, failures

def documents(raw):
    text = raw.decode('utf-8', errors='replace')
    for block in re.findall(r'<DOCUMENT>(.*?)</DOCUMENT>', text, flags=re.I | re.S):
        kind = re.search(r'<TYPE>\s*([^\r\n<]+)', block, re.I)
        xml = re.search(r'<XML>\s*(.*?)\s*</XML>', block, flags=re.I | re.S)
        if xml:
            yield kind.group(1).strip().upper() if kind else '', xml.group(1)

def field(node, name):
    for child in node.iter():
        if child.tag.rsplit('}', 1)[-1].lower() == name.lower():
            return (child.text or '').strip()
    return ''

def report_date(value):
    for fmt in ('%Y-%m-%d', '%m-%d-%Y', '%m/%d/%Y', '%Y%m%d'):
        try:
            return dt.datetime.strptime(value[:10], fmt).date().isoformat()
        except ValueError:
            pass
    raise ValueError('Invalid/missing report date: ' + value)

def normalize(row, raw, root, start):
    from refresh_13f import parse as parse_13f
    from refresh_funds import parse as parse_fund
    parsed = list(documents(raw))
    base = dict(row)
    paths = []
    if row['form'] in ('13F-HR', '13F-HR/A'):
        cover = next((ET.fromstring(xml) for kind, xml in parsed if kind in ('13F-HR', '13F-HR/A')), None)
        if cover is None:
            raise ValueError('13F cover XML missing')
        date = report_date(field(cover, 'reportCalendarOrQuarter') or field(cover, 'periodOfReport'))
        if date < start:
            return []
        holdings = []
        for kind, xml in parsed:
            holdings.extend(parse_13f(xml.encode()))
        if not holdings:
            raise ValueError('13F holdings XML missing')
        for h in holdings:
            # All requested filings are after the SEC dollar-unit change in 2023.
            h['value_usd'] = h['value_thousands']
        manager = next((n for n in cover.iter() if n.tag.rsplit('}', 1)[-1].lower() == 'filingmanager'), cover)
        base.update(manager_cik=row['cik'], manager_name=field(manager, 'name') or row['name'],
            report_date=date, holdings=holdings, value_unit='USD',
            legacy_value_thousands_field_contains='USD',
            amendment_type=field(cover, 'amendmentType').upper(),
            city=field(manager, 'city') or None, state_or_country=field(manager, 'stateOrCountry') or None)
        path = root / 'history' / 'normalized' / '13f' / (row['accession'] + '.json.gz')
        save(path, base)
        paths.append(str(path.relative_to(root)))
    elif row['form'] in ('NPORT-P', 'NPORT-P/A'):
        for kind, xml in parsed:
            if kind not in ('NPORT-P', 'NPORT-P/A'):
                continue
            # Filing-date discovery includes amendments for older report periods.
            # Exclude those before requiring supported holdings or a series ID;
            # zero-asset older filings are valid archived sources, not parse errors.
            document = ET.fromstring(xml)
            date = report_date(field(document, 'repPdDate') or
                               field(document, 'reportDate') or
                               field(document, 'reportingPeriod'))
            if date < start:
                continue
            fund = parse_fund(xml.encode(), row['source'])
            if not fund:
                raise ValueError('No supported N-PORT positions')
            # A standalone identity must match the catalogue registrant too.
            if fund.get('identity_registrant_cik', row['cik']) != row['cik']:
                raise ValueError('N-PORT identity does not match catalogue registrant')
            fund.update(registrant_cik=row['cik'], registrant_name=row['name'],
                accession=row['accession'], form=row['form'], filing_date=row['filing_date'], report_date=date)
            path = root / 'history' / 'normalized' / 'funds' / (row['accession'] + '.json.gz')
            save(path, fund)
            paths.append(str(path.relative_to(root)))
        if not paths:
            # A reporting period before the cutoff is an intentional exclusion.
            if not any(kind in ('NPORT-P', 'NPORT-P/A') for kind, xml in parsed):
                raise ValueError('N-PORT XML missing')
    return paths

def submission_rows(submission, reader, start):
    chunks=[submission.get("filings",{}).get("recent",{})]
    for item in submission.get("filings",{}).get("files",[]):
        if item.get("filingTo", "9999-12-31") >= start:
            chunks.append(json.loads(reader("https://data.sec.gov/submissions/"+item["name"])))
    rows={}
    for chunk in chunks:
        for i, accession in enumerate(chunk.get("accessionNumber", [])):
            rows[accession]={k: values[i] if i<len(values) else "" for k,values in chunk.items() if isinstance(values,list)}
    return list(rows.values())


@functools.lru_cache(maxsize=2)
def release_bytes(url, digest):
    raw=fetch(url,limit=MAX_RELEASE_SHARD_BYTES)
    if hashlib.sha256(raw).hexdigest()!=digest:
        raise ValueError("Release shard checksum mismatch")
    return raw

def read_original(root, record):
    path=root/record["raw_file"]
    if path.exists():
        raw=gzip.decompress(path.read_bytes())
    else:
        payload=release_bytes(record["release_asset_url"],record["release_asset_sha256"])
        with tarfile.open(fileobj=io.BytesIO(payload)) as archive:
            member=archive.extractfile(record["raw_file"])
            if member is None:raise ValueError("SEC submission missing from release shard")
            raw=gzip.decompress(member.read())
    if hashlib.sha256(raw).hexdigest()!=record["sha256"]:
        raise ValueError("Original SEC submission checksum mismatch")
    return raw


def investor_filing_period(rows, state, start, end):
    """Summarize captured investor forms by SEC filing date, without conflating discovery and ingestion."""
    records = [row for row in rows
        if row.get('form') in INVESTOR_FORMS
        and start <= row.get('filing_date', '') <= end]
    by_form = {}
    for form in sorted({row['form'] for row in records}):
        subset = [row for row in records if row['form'] == form]
        archived = [row for row in subset
            if state.get(row['accession'], {}).get('status') == 'archived']
        failed = sum(state.get(row['accession'], {}).get('status') == 'failed'
            for row in subset)
        deferred = sum(state.get(row['accession'], {}).get('status') == 'deferred'
            for row in subset)
        by_form[form] = {
            'discovered': len(subset),
            'archived': len(archived),
            'pending': sum(state.get(row['accession'], {}).get('status')
                not in ('archived', 'failed', 'deferred') for row in subset),
            'failed': failed,
            'deferred': deferred,
            'positions_parsed': sum(
                row['form'] in POSITION_FORMS
                and not state.get(row['accession'], {}).get('normalization_error')
                for row in archived),
        }
    archived = [row for row in records
        if state.get(row['accession'], {}).get('status') == 'archived']
    return {
        'discovered': len(records),
        'archived': len(archived),
        'pending': sum(state.get(row['accession'], {}).get('status')
            not in ('archived', 'failed', 'deferred') for row in records),
        'failed': sum(state.get(row['accession'], {}).get('status') == 'failed'
            for row in records),
        'deferred': sum(state.get(row['accession'], {}).get('status') == 'deferred'
            for row in records),
        'positions_parsed': sum(
            row['form'] in POSITION_FORMS
            and not state.get(row['accession'], {}).get('normalization_error')
            for row in archived),
        'normalization_errors': sum(
            row['form'] in POSITION_FORMS
            and bool(state.get(row['accession'], {}).get('normalization_error'))
            for row in archived),
        'by_form': by_form,
    }


def filing_quarter_tracker(rows, state, coverage_start, as_of):
    """Measure catalogue and archive progress by SEC filing-date quarter.

    Catalogue membership is discovery evidence only. Archived means the complete
    public submission was preserved; parsed counts apply only to position forms.
    """
    first = dt.date.fromisoformat(coverage_start)
    last = dt.date.fromisoformat(as_of)
    if first > last:
        raise ValueError('Quarter tracker coverage start is after as-of date')
    periods = []
    for year, quarter in reversed(list(quarters(coverage_start, last))):
        quarter_start = dt.date(year, 3 * (quarter - 1) + 1, 1)
        next_start = dt.date(year + 1, 1, 1) if quarter == 4 else dt.date(year, 3 * quarter + 1, 1)
        quarter_end = next_start - dt.timedelta(days=1)
        covered_start = max(first, quarter_start)
        covered_end = min(last, quarter_end)
        records = [row for row in rows
            if covered_start.isoformat() <= row.get('filing_date', '') <= covered_end.isoformat()]
        archived = [row for row in records
            if state.get(row['accession'], {}).get('status') == 'archived']
        failed = sum(state.get(row['accession'], {}).get('status') == 'failed'
            for row in records)
        deferred = sum(state.get(row['accession'], {}).get('status') == 'deferred'
            for row in records)
        waiting = sum(state.get(row['accession'], {}).get('status')
            not in ('archived', 'failed', 'deferred') for row in records)
        investor = investor_filing_period(
            rows, state, covered_start.isoformat(), covered_end.isoformat())
        if covered_start > quarter_start:
            window_status = 'partial_start_quarter'
        elif covered_end < quarter_end:
            window_status = 'partial_current_quarter'
        else:
            window_status = 'complete_calendar_quarter'
        periods.append({
            'quarter': f'{year}Q{quarter}',
            'calendar_start': quarter_start.isoformat(),
            'calendar_end': quarter_end.isoformat(),
            'covered_start': covered_start.isoformat(),
            'covered_end': covered_end.isoformat(),
            'window_status': window_status,
            'catalogued': len(records),
            'archived': len(archived),
            'remaining_not_archived': len(records) - len(archived),
            'waiting': waiting,
            'failed': failed,
            'deferred': deferred,
            'archive_coverage_pct': round(100 * len(archived) / len(records), 4) if records else None,
            'position_forms_parsed': sum(
                row['form'] in POSITION_FORMS
                and not state.get(row['accession'], {}).get('normalization_error')
                for row in archived),
            'normalization_errors': sum(
                row['form'] in POSITION_FORMS
                and bool(state.get(row['accession'], {}).get('normalization_error'))
                for row in archived),
            'investor_forms': {key: investor[key] for key in
                ('discovered', 'archived', 'pending', 'failed', 'deferred',
                 'positions_parsed', 'normalization_errors')},
        })
    return {
        'filing_date_timezone': 'America/New_York',
        'coverage_start': coverage_start,
        'as_of_date': as_of,
        'basis': ('All public EDGAR forms grouped by SEC filing date. Catalogue membership does not prove '
                  'document download; archived means the complete public submission was preserved.'),
        'quarters': periods,
    }


def investor_intake_window(row):
    """Discovery uses filing dates; normalize() verifies actual holdings dates."""
    filed = row.get('filing_date', '')
    if filed >= '2026-09-30':
        return '2026-09-30'
    if filed >= '2026-07-01':
        return '2026-06-30'
    if filed >= '2026-04-01':
        return '2026-03-31'
    if filed >= '2026-01-01':
        return '2025-12-31'
    if filed >= '2025-09-30':
        return '2025-09-30'
    return 'historical'


def select_download_queue(rows, state, available, limit):
    """Prioritize current holdings, then the active investor backfill window."""
    periods = ('2026-09-30', '2026-06-30', '2026-03-31', '2025-12-31', '2025-09-30', 'historical')
    outstanding = {
        period: sum(row['form'] in INVESTOR_FORMS
                    and investor_intake_window(row) == period
                    and state.get(row['accession'], {}).get('status') != 'archived'
                    for row in rows)
        for period in periods}
    active = next((period for period in periods if outstanding[period]), None)

    # Treat the current SEC filing-date quarter as the first completion target:
    # holdings forms are parsed first, then the rest of the quarter is archived.
    now = dt.datetime.now(dt.timezone.utc).astimezone(ZoneInfo('America/New_York')).date()
    quarter_month = ((now.month - 1) // 3) * 3 + 1
    current_quarter_start = dt.date(now.year, quarter_month, 1).isoformat()
    current_quarter_rows = [
        row for row in available if row['filing_date'] >= current_quarter_start
    ]

    # A due SEC/network failure can otherwise starve indefinitely. Keep one
    # recovery slot, then prioritize current-quarter investor filings and
    # the active investor backfill window before other forms.
    recovery = [row for row in available
                if state.get(row['accession'], {}).get('status') == 'failed'
                and state.get(row['accession'], {}).get('error') !=
                    'Response exceeds configured byte limit; requires larger archive storage']
    recovery_accessions = {row['accession'] for row in recovery}
    current_investor = [row for row in current_quarter_rows
                        if row['form'] in INVESTOR_FORMS
                        and row['accession'] not in recovery_accessions]
    current_other = [row for row in current_quarter_rows
                     if row['form'] not in INVESTOR_FORMS
                     and row['accession'] not in recovery_accessions]
    priority = [row for row in available if row['form'] in INVESTOR_FORMS
                and investor_intake_window(row) == active
                and row['filing_date'] < current_quarter_start
                and row['accession'] not in recovery_accessions]
    older_other = [row for row in available
                   if row['filing_date'] < current_quarter_start
                   and row['form'] not in INVESTOR_FORMS
                   and row['accession'] not in recovery_accessions]
    # Calendar-2026 N-PX is a year-end release dependency, not discretionary
    # historical backfill. Preserve current-quarter investor completeness and
    # any eligible rows in the current target window before promoting voting.
    current_target = priority if active == periods[0] else []
    older_priority = priority if active != periods[0] else []
    current_target_ids = {row['accession'] for row in current_target}
    current_investor_pending = any(
        row['form'] in INVESTOR_FORMS
        and row['filing_date'] >= current_quarter_start
        and state.get(row['accession'], {}).get('status') != 'archived'
        for row in rows)
    voting_priority = []
    if not current_investor_pending:
        voting_priority = [
            row for row in available
            if row['form'] in ('N-PX', 'N-PX/A')
            and '2026-01-01' <= row['filing_date'] <= '2026-12-31'
            and row['filing_date'] < current_quarter_start
            and state.get(row['accession'], {}).get('status') != 'archived'
            and row['accession'] not in recovery_accessions
            and row['accession'] not in current_target_ids]
    voting_ids = {row['accession'] for row in voting_priority}
    older_priority = [row for row in older_priority
                      if row['accession'] not in voting_ids]
    recovery_pick = recovery[:1]
    queue = (recovery_pick + current_investor + current_target
             + voting_priority + older_priority + current_other + older_other)
    queue = queue[:limit]

    current_quarter_outstanding = sum(
        state.get(row['accession'], {}).get('status') not in
        ('archived', 'failed', 'deferred')
        for row in rows if row['filing_date'] >= current_quarter_start)
    plan = {
        'active_target_report_date': active,
        'priority_order': list(periods),
        'outstanding_capture_by_intake_window': outstanding,
        'selection_basis': ('Current investor originals first; eligible current-target rows next; '
                            'calendar-2026 voting gaps after current-quarter investor capture; '
                            'remaining active investor backfill and other filings follow.'),
        'calendar_2026_npx_priority_queued': sum(row['accession'] in voting_ids for row in queue),
        'current_filing_quarter_start': current_quarter_start,
        'current_filing_quarter_outstanding': current_quarter_outstanding,
        'due_failure_recovery_queued': recovery_pick[0]['accession'] if recovery_pick else None,
        'failure_recovery_slots': len(recovery_pick),
        'current_errors_hold_older_investor_backfill': True}
    return queue, plan


def run(root=ROOT):
    start = START
    dt.date.fromisoformat(start)
    history = root / 'history'
    previous_run = load(history / 'status.json', {})
    if not retry_due(previous_run.get('next_retry_at')):
        print('SEC intake is cooling down until ' + previous_run['next_retry_at'])
        return
    today = dt.datetime.now(dt.timezone.utc).astimezone(ZoneInfo('America/New_York')).date()
    rows, index_errors = catalogue(root, start, today)
    state = load(history / 'archive_state.json.gz', {})
    # Older runs incorrectly treated worker capacity boundaries as source errors.
    # Retain their exact diagnostic history without enforcing an SEC cooldown.
    for record in state.values():
        # Repair the previous date-only, next-day hold for temporary SEC outages.
        legacy_retry = record.get('retry_after', '')
        if (record.get('status') == 'failed' and legacy_retry == (today + dt.timedelta(days=1)).isoformat()
                and any('HTTP Error ' + str(code) in record.get('error', '') for code in (500, 502, 503, 504))):
            record['prior_failure'] = {k: record[k] for k in ('error', 'retry_after') if k in record}
            checked = previous_run.get('checked_at') or dt.datetime.now(dt.timezone.utc).isoformat()
            record['retry_after'] = (dt.datetime.fromisoformat(checked.replace('Z', '+00:00')) + dt.timedelta(minutes=5)).isoformat()
        if record.get('status') == 'failed' and record.get('error') in BATCH_LIMIT_ERRORS:
            record['prior_failure'] = {k: record[k] for k in ('error', 'retry_after') if k in record}
            record['deferred_reason'] = record.pop('error')
            record['status'] = 'deferred'
            record.pop('retry_after', None)
    reparsed=0
    # Failed records must not permanently monopolize the first 30 slots.
    # Every attempt is dated so the next batch advances through the full queue.
    candidates = sorted(state.items(), key=lambda item: (item[1].get('normalization_attempted_at', ''), item[0]))
    for accession, record in candidates:
        if reparsed>=30:break
        if record.get('status')!='archived' or record.get('form') not in ('13F-HR','13F-HR/A','NPORT-P','NPORT-P/A'):continue
        if record.get('normalizer_version')==NORMALIZER_VERSION and not record.get('normalization_error'):continue
        record['normalization_attempted_at'] = dt.datetime.now(dt.timezone.utc).isoformat()
        try:
            if record.get('raw_bytes', 0) > 80_000_000:
                if record['form'] not in ('NPORT-P', 'NPORT-P/A'):
                    raise ValueError('Normalization deferred: original exceeds 80000000-byte parser memory limit')
                from stream_nport import normalize as normalize_stream
                record['normalized_files'] = normalize_stream(root, record, start)
            else:
                original=read_original(root,record)
                record['normalized_files']=normalize(record,original,root,start)
            record['normalizer_version']=NORMALIZER_VERSION
            record.pop('normalization_error',None)
        except Exception as exc:
            record['normalization_error']=str(exc)
        reparsed+=1
    def eligible(row):
        previous = state.get(row['accession'], {})
        if previous.get('status') == 'archived':
            return False
        # The old in-memory downloader rejected these before streaming existed.
        # Retry with the new capability; never override SEC access cooldowns.
        legacy_size = previous.get('error') == 'Response exceeds configured byte limit; requires larger archive storage'
        return legacy_size or retry_due(previous.get('retry_after'))
    available = [r for r in rows if eligible(r)]
    # Newest SEC filings outrank legacy retries; within the same filing date, new
    # rows precede failed/deferred rows. This keeps current intake from stalling.
    available.sort(key=lambda r: (
        -int(r['filing_date'].replace('-', '')),
        state.get(r['accession'], {}).get('status') in ('failed', 'deferred'),
        r['accession']))
    limit = int(os.getenv('SEC_HISTORY_BATCH', '120'))
    queue, investor_priority_plan = select_download_queue(rows, state, available, limit)
    downloaded = 0
    download_interruption = None
    batch_deferral = None
    # Git is the current durable backend. Pause before outgrowing it; never
    # silently discard sources or pretend millions of pending filings are loaded.
    storage_limit=int(os.getenv("SEC_HISTORY_STORAGE_BYTES","750000000"))
    stored_bytes=sum(x.get("archive_bytes",0) for x in state.values() if x.get("status")=="archived" and not x.get("release_asset_url"))
    storage_blocked=stored_bytes>=storage_limit
    bytes_saved = 0
    budget_seconds = max(30, min(1200, int(os.getenv('SEC_HISTORY_SECONDS', '1200'))))
    worker_count = max(1, min(4, int(os.getenv('SEC_HISTORY_WORKERS', '3'))))
    began = time.monotonic()
    shared_budget = ArchiveBudget(min(storage_limit - stored_bytes, RUN_ARCHIVE_BUDGET_BYTES))
    queue_iter = iter(queue)
    inflight = {}
    stop_submitting = storage_blocked
    stop_event = threading.Event()

    def download_one(row, path, archive_limit):
        for attempt in range(3):
            try:
                return archive_submission(row['source'], path, archive_limit,
                    deadline=began + budget_seconds, budget=shared_budget, stop_event=stop_event)
            except http.client.IncompleteRead:
                delay = (15, 45)[min(attempt, 1)]
                if attempt == 2 or time.monotonic() + delay + 60 >= began + budget_seconds:
                    raise
                time.sleep(delay)

    def submit_next(pool):
        if stop_submitting or stop_event.is_set() or time.monotonic() - began >= budget_seconds:
            return False
        try:
            next_row = next(queue_iter)
        except StopIteration:
            return False
        future = pool.submit(
            download_one,
            next_row,
            history / 'raw' / next_row['filing_date'][:4] / next_row['cik'] / (next_row['accession'] + '.txt.gz'),
            min(storage_limit - stored_bytes, RUN_ARCHIVE_BUDGET_BYTES))
        inflight[future] = next_row
        return True

    with ThreadPoolExecutor(max_workers=worker_count, thread_name_prefix='sec-archive') as pool:
        for _ in range(worker_count):
            if not submit_next(pool):
                break
        while inflight:
            future = next(as_completed(tuple(inflight)))
            row = inflight.pop(future)
            accession = row['accession']
            path = history / 'raw' / row['filing_date'][:4] / row['cik'] / (accession + '.txt.gz')
            try:
                metadata = future.result()
                stored_bytes += metadata['archive_bytes']
                bytes_saved += metadata['archive_bytes']
                record = dict(row, status='archived', raw_file=str(path.relative_to(root)), **metadata)
                try:
                    if row['form'] in ('13F-HR', '13F-HR/A', 'NPORT-P', 'NPORT-P/A'):
                        if metadata['raw_bytes'] > 80_000_000:
                            if row['form'] not in ('NPORT-P', 'NPORT-P/A'):
                                raise ValueError('Normalization deferred: original exceeds 80000000-byte parser memory limit')
                            from stream_nport import normalize as normalize_stream
                            record['normalized_files'] = normalize_stream(root, record, start)
                        else:
                            raw = gzip.decompress(path.read_bytes())
                            record['normalized_files'] = normalize(row, raw, root, start)
                    else:
                        record['normalized_files'] = []
                    record['normalizer_version'] = NORMALIZER_VERSION
                except Exception as exc:
                    record['normalization_error'] = str(exc)
                state[accession] = record
                downloaded += 1
                if downloaded % 10 == 0:
                    print(json.dumps({'event': 'archive_progress', 'downloaded_this_run': downloaded,
                        'batch_budget_seconds': budget_seconds, 'compressed_bytes_this_run': bytes_saved,
                        'parallel_workers': worker_count, 'last_accession': accession}), flush=True)
            except BatchBudgetExceeded as exc:
                state[accession] = dict(state.get(accession, {}))
                state[accession].update(row, status='deferred', deferred_reason=str(exc))
                state[accession].pop('error', None)
                state[accession].pop('retry_after', None)
                if batch_deferral is None:
                    batch_deferral = {'accession': accession, 'source': row['source'], 'reason': str(exc)}
                stop_submitting = True
            except Exception as exc:
                state[accession] = dict(row, status='failed', error=str(exc),
                    retry_after=retry_at(exc), attempts=state.get(accession, {}).get('attempts', 0) + 1)
                if (isinstance(exc, urllib.error.HTTPError) and exc.code in (403, 429, 500, 502, 503, 504)) or (isinstance(exc, urllib.error.URLError) and not isinstance(exc, urllib.error.HTTPError)) or isinstance(exc, (TimeoutError, ConnectionError, http.client.IncompleteRead)):
                    interruption = {'http_status': getattr(exc, 'code', None), 'accession': accession,
                        'source': row['source'], 'error': str(exc),
                        'retry_after': state[accession]['retry_after']}
                    # Parallel completions can arrive in any order. A shorter
                    # cooldown must never replace a peer's longer Retry-After.
                    if download_interruption is None or interruption['retry_after'] > download_interruption['retry_after']:
                        download_interruption = interruption
                    stop_submitting = True
                    stop_event.set()
            save(history / 'archive_state.json.gz', state)
            if not stop_submitting:
                submit_next(pool)
    save(history / 'archive_state.json.gz', state)
    counts = collections.Counter(r['form'] for r in rows)
    archived = [state[r['accession']] for r in rows if state.get(r['accession'], {}).get('status') == 'archived']
    checked_at = dt.datetime.now(dt.timezone.utc).isoformat()
    quarter_start_month = ((today.month - 1) // 3) * 3 + 1
    quarter_start = dt.date(today.year, quarter_start_month, 1).isoformat()
    investor_monitor = {
        'filing_date_timezone': 'America/New_York',
        'as_of_date': today.isoformat(),
        'current_quarter_start': quarter_start,
        'current_day': investor_filing_period(rows, state, today.isoformat(), today.isoformat()),
        'current_quarter': investor_filing_period(rows, state, quarter_start, today.isoformat()),
    }
    quarter_tracker = filing_quarter_tracker(rows, state, start, today.isoformat())
    failures = [s for s in state.values() if s.get('status') == 'failed']
    parse_errors = [s for s in archived if s.get('normalization_error')]
    previous_status = load(history / 'status.json', {})
    summary = {'start_filing_date': start, 'start_holdings_report_date': start,
        'checked_at': checked_at,
        'updated_at': checked_at,
        'investor_filings': investor_monitor,
        'filing_quarter_tracker': quarter_tracker,
        'investor_ingestion_priority': investor_priority_plan,
        'live_feed': LIVE_FEED_STATUS,
        'catalogued_filings': len(rows), 'forms': dict(counts), 'archived_filings': len(archived),
        'pending_filings': len(rows) - len(archived), 'downloaded_this_run': downloaded, 'parallel_workers': worker_count, 'batch_budget_seconds': budget_seconds,
        'index_errors': index_errors, 'download_failures': len(failures),
        'download_interruption': download_interruption, 'batch_deferral': batch_deferral,
        'next_retry_at': download_interruption.get('retry_after') if download_interruption else None,
        'deferred_filings': sum(s.get('status') == 'deferred' for s in state.values()),
        'normalization_failures': len(parse_errors),
        'archive_bytes': sum(x.get('archive_bytes',0) for x in archived), 'git_raw_bytes': stored_bytes, 'storage_limit_bytes': storage_limit,
        'storage_blocked': storage_blocked,
        'status': 'storage_blocked' if storage_blocked else 'complete' if rows and len(archived) == len(rows) and not index_errors and not failures and not parse_errors else 'in_progress',
        'scope': 'All public EDGAR form types by filing date; complete submissions include exhibits. Holdings are filtered separately by report date. Live SEC latest-filings feed is polled during each worker run; quarterly indexes reconcile history. No confidential/unpublished filings.'}
    material_change = bool(downloaded or reparsed or index_errors or failures or download_interruption
        or LIVE_FEED_STATUS.get('status') == 'error'
        or LIVE_FEED_STATUS.get('new_accessions', 0)
        or summary['investor_filings'] != previous_status.get('investor_filings')
        or summary['filing_quarter_tracker'] != previous_status.get('filing_quarter_tracker')
        or summary['catalogued_filings'] != previous_status.get('catalogued_filings')
        or summary['forms'] != previous_status.get('forms')
        or summary['normalization_failures'] != previous_status.get('normalization_failures')
        or summary['storage_blocked'] != previous_status.get('storage_blocked'))
    if not material_change and previous_status.get('updated_at'):
        summary['updated_at'] = previous_status['updated_at']
    save(history / 'status.json', summary)
    print(json.dumps(summary, indent=2))
    if index_errors or failures or parse_errors:
        print('WARNING: retained source and retry/error records require review')
    if download_interruption:
        raise SystemExit('SEC access interrupted: HTTP ' + str(download_interruption['http_status']) +
                         '; progress and retry evidence saved in history/status.json')
    if not rows or (not downloaded and failures and not batch_deferral):
        raise SystemExit('No forward progress; inspect SEC access and history status')

if __name__ == '__main__':
    run()

