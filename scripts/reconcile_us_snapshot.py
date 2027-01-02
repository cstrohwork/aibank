"""Audit one domain against its accession archive without changing active data."""
from collections import Counter, defaultdict
from contextlib import closing
from datetime import date, datetime
from decimal import Decimal
import gzip
import hashlib
from itertools import groupby
import json
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory
from zlib import error as ZlibError
from zoneinfo import ZoneInfo


SEC_FILING_ZONE = ZoneInfo('America/New_York')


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


EAGLE_ACCESSION = '0000850027-26-000030'
EAGLE_ORDINALS = (4, 6, 15, 25)


def content_id(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def load_quarantine(path, pin, root, generation, current, metadata, *,
                    candidate_pin, review_pin, archive_pins):
    """Verify an independently pinned whole-accession ledger for this candidate."""
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != pin:
        raise ValueError('quarantine ledger digest mismatch')
    ledger = json.loads(raw)
    if not isinstance(ledger, dict) or type(ledger.get('schema_version')) is not int or ledger['schema_version'] != 1:
        raise ValueError('invalid quarantine ledger')
    fields = ('domain', 'tag', 'period', 'source_sha256')
    if tuple(ledger.get(key) for key in fields) != generation:
        raise ValueError('quarantine ledger generation mismatch')
    if ledger.get('candidate_sha256') != candidate_pin or ledger.get('review_evidence_sha256') != review_pin:
        raise ValueError('quarantine ledger candidate or review evidence mismatch')
    filings = ledger.get('filings')
    if not isinstance(filings, list) or not filings:
        raise ValueError('quarantine ledger requires at least one filing')

    exclusions = {}
    for entry in filings:
        if not isinstance(entry, dict):
            raise ValueError('invalid quarantine filing')
        accession = entry.get('accession')
        reason = entry.get('reason')
        if (not isinstance(accession, str) or not re.fullmatch(r'[0-9]{10}-[0-9]{2}-[0-9]{6}', accession)
                or accession in exclusions or reason not in (
                    'unit_unresolved', 'source_clock_unresolved', 'identity_unresolved', 'revision_unresolved')):
            raise ValueError('invalid or duplicate quarantine filing')
        count = entry.get('published_rows')
        if (accession not in metadata or accession not in current
                or type(count) is not int or count < 1 or current[accession][3] != count):
            raise ValueError('quarantine filing or published row count differs from candidate')
        archive = (root / (accession + '.json.gz')).read_bytes()
        archive_pin = hashlib.sha256(archive).hexdigest()
        if archive_pin != entry.get('archive_sha256') or archive_pin != archive_pins.get(accession + '.json.gz'):
            raise ValueError('quarantine filing archive digest mismatch')
        exclusions[accession] = reason
    return exclusions


def load_batch_scope(path, pin, evidence, generation, as_of, candidate_pin, current, archive_pins, rejected):
    # Independently reviewed pins must represent the entire current archive input.
    """Bind a positive accession selection to a reviewed, single-domain candidate."""
    from index_us_ownership_snapshot import PILOTS

    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != pin:
        raise ValueError('batch scope digest mismatch')
    ledger = json.loads(raw)
    fields = ('domain', 'tag', 'period', 'source_sha256')
    if (not isinstance(ledger, dict) or type(ledger.get('schema_version')) is not int
            or ledger['schema_version'] != 1 or tuple(ledger.get(key) for key in fields) != generation
            or ledger.get('as_of') != as_of or ledger.get('candidate_sha256') != candidate_pin):
        raise ValueError('batch scope generation, horizon or candidate mismatch')
    inventory_pin = content_id(archive_pins)
    rejected_pin = content_id(rejected)
    if (ledger.get('archive_inventory_sha256') != inventory_pin
            or ledger.get('rejected_sources_sha256') != rejected_pin):
        raise ValueError('batch scope archive inventory or rejection census mismatch')
    with evidence.open('rb') as stream:
        evidence_pin = hashlib.file_digest(stream, 'sha256').hexdigest()
    if ledger.get('review_evidence_sha256') != evidence_pin:
        raise ValueError('batch scope review evidence mismatch')
    filings, pilots = ledger.get('filings'), ledger.get('pilot_counts')
    if (not isinstance(filings, list) or not filings or not isinstance(pilots, dict)
            or pilots.keys() != PILOTS.keys() or any(type(n) is not int or n < 0 for n in pilots.values())):
        raise ValueError('batch scope requires filings and counts for each pilot')
    selected = {}
    for item in filings:
        if not isinstance(item, dict):
            raise ValueError('invalid batch filing')
        accession, count = item.get('accession'), item.get('published_rows')
        if (not isinstance(accession, str) or accession not in current or accession in selected
                or type(count) is not int or count < 1 or count != current[accession][3]):
            raise ValueError('batch scope accession or physical count mismatch')
        archive_pin = archive_pins.get(accession + '.json.gz')
        if not archive_pin or item.get('archive_sha256') != archive_pin:
            raise ValueError('batch scope normalized archive mismatch')
        selected[accession] = count
    return {'sha256': pin, 'review_evidence_sha256': evidence_pin,
            'archive_inventory_sha256': inventory_pin, 'rejected_sources_sha256': rejected_pin,
            'accessions': selected, 'pilot_counts': pilots}


def apply_batch_scope(scope, current, states, reasons, counts, chains, eagle_rows):
    selected = scope['accessions'].keys()
    if (selected & reasons.keys()) or (eagle_rows and EAGLE_ACCESSION in selected):
        raise ValueError('batch scope includes held positions')
    verified = set()
    for chain in chains:
        effective = {accession for accession, *_ in chain if states.get(accession) == 'effective'}
        if effective & selected:
            if not effective <= selected:
                raise ValueError('batch scope splits an effective filing chain')
            verified.update(effective)
    if verified != selected:
        raise ValueError('batch scope lacks effective filing lineage')
    outside = current.keys() - reasons.keys() - selected
    separate = sum(current[a][3] for a in outside)
    if EAGLE_ACCESSION in outside:
        separate -= counts['eagle_only_rows']
    counts['outside_batch_only_rows'] = separate
    counts['total_disjoint_rows'] += separate
    for accession in outside:
        reasons[accession].add('outside_reviewed_batch')


def firm_role_holds(root, current, archive_pins):
    review = Path(__file__).with_name('us_snapshot_roles.json').read_bytes()
    pin = hashlib.sha256(review).hexdigest()
    if pin != '54a1063f7ff199fbf190708880b89f7e177966e3baf23dc727a81701035d35ff':
        raise ValueError('changed review')
    accessions = set()
    for item in json.loads(review)['filings']:
        accession = item['accession']
        name = accession + '.json.gz'
        raw = (root / name).read_bytes()
        observed = hashlib.sha256(raw).hexdigest()
        if (observed != item['normalized_archive_sha256'] or observed != archive_pins.get(name)
                or len(json.loads(gzip.decompress(raw))['holdings']) != item['source_rows']):
            raise ValueError('changed role inputs')
        accessions.add(accession)
    if sum(current[a][3] for a in accessions if a in current) != 7496:
        raise ValueError('role count drift')
    return accessions & current.keys(), pin


def hold_dependent_additions(chains, current, states, reasons):
    """An incomplete effective chain cannot support a later additive filing."""
    for chain in chains:
        complete = False
        for accession, _day, _stamp, kind in sorted(
            chain, key=lambda item: (item[1], item[2] if item[2] is not None else -1, item[0])
        ):
            present = accession in current and accession not in reasons and states.get(accession) == 'effective'
            if kind in ('original', 'replace'):
                complete = present
            elif kind == 'add':
                if not complete and accession in current and states.get(accession) == 'effective':
                    reasons[accession].add('incomplete_additive_baseline')
                complete = complete and present
            else:
                complete = False


def exclusion_plan(current, states, metadata, roles, quarantine, eagle_rows, chains,
                   position_gaps=(), context_mismatches=None):
    reasons = defaultdict(set)
    for accession in roles:
        reasons[accession].add('manager_role')
    for accession, row in current.items():
        state = states.get(accession, 'unmatched')
        if state != 'effective':
            reasons[accession].add(state)
        if accession in metadata and row[:3] != metadata[accession][:3]:
            reasons[accession].add('metadata_conflict')
    for accession in position_gaps:
        if accession in current:
            reasons[accession].add('source_position_mismatch')
    for accession, mismatch in (context_mismatches or {}).items():
        if accession in current:
            reasons[accession].update(mismatch)
    prior = reasons.keys() - quarantine.keys()
    overlap = reasons.keys() & quarantine.keys()
    ledger_only = quarantine.keys() - reasons.keys()
    counts = {
        'prior_whole_only_rows': sum(current[a][3] for a in prior),
        'ledger_whole_only_rows': sum(current[a][3] for a in ledger_only),
        'prior_ledger_overlap_rows': sum(current[a][3] for a in overlap),
    }
    for accession, reason in quarantine.items():
        reasons[accession].add(reason)
    held_before_chains = set(reasons)
    hold_dependent_additions(chains, current, states, reasons)
    counts['dependency_only_rows'] = sum(current[a][3] for a in reasons.keys() - held_before_chains)
    counts['eagle_whole_overlap_rows'] = eagle_rows if EAGLE_ACCESSION in reasons else 0
    counts['eagle_only_rows'] = eagle_rows - counts['eagle_whole_overlap_rows']
    counts['total_disjoint_rows'] = sum(counts.values()) - counts['eagle_whole_overlap_rows']
    return reasons, counts


def verify_review(read, source_uri, reasons, eagle_rows, removed, published_rows, scope=None):
    from index_us_ownership_snapshot import COLUMNS, PILOTS

    if read.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
        raise ValueError('successor integrity')
    n = read.execute('SELECT count(*) FROM positions').fetchone()[0]
    if removed != published_rows - n:
        raise ValueError('physical exclusion count differs from the expected union')
    if read.execute(
        """SELECT 1 FROM positions p LEFT JOIN filing_revision r USING(accession)
           WHERE r.disposition IS NOT 'effective' LIMIT 1"""
    ).fetchone():
        raise ValueError('unresolved position')
    if any(read.execute('SELECT 1 FROM positions WHERE accession=? LIMIT 1', (a,)).fetchone() for a in reasons):
        raise ValueError('held accession survived physical staging')
    if eagle_rows and read.execute(
        'SELECT 1 FROM positions WHERE accession=? AND source_row IN (4,6,15,25) LIMIT 1', (EAGLE_ACCESSION,)
    ).fetchone():
        raise ValueError('held Eagle source row survived physical staging')

    read.execute('ATTACH DATABASE ? AS incumbent', (source_uri,))
    if read.execute('SELECT count(*) FROM incumbent.positions').fetchone()[0] != published_rows:
        raise ValueError('incumbent position count drift')
    differences = ' OR '.join(f'p.{key} IS NOT s.{key}' for key in COLUMNS[1:])
    if read.execute(
        'SELECT 1 FROM main.positions p LEFT JOIN incumbent.positions s USING(accession,source_row) '
        f'WHERE s.accession IS NULL OR {differences} LIMIT 1'
    ).fetchone():
        raise ValueError('retained position differs from incumbent')

    checks = {}
    if scope is not None:
        selected = dict(read.execute('SELECT accession, count(*) FROM positions GROUP BY accession'))
        if selected != scope['accessions']:
            raise ValueError('batch scope does not equal physical readback')
        # A bounded batch can have sparse anchor coverage. Probe each retained row.
        for row in read.execute('SELECT * FROM positions INDEXED BY by_reporter'):
            inverse = read.execute(
                'SELECT * FROM positions INDEXED BY by_security WHERE security_id=? '
                'AND reporter_id=? AND accession=? AND source_row=?', (row[0], row[2], row[6], row[7])
            ).fetchone()
            if inverse != row:
                raise ValueError('batch reciprocal mismatch')
    for ticker, key in PILOTS.items():
        rows = read.execute(
            'SELECT * FROM positions INDEXED BY by_security WHERE security_id=?', ('cusip:' + key,)
        ).fetchall()
        if scope is None and not rows:
            raise ValueError('missing pilot')
        if scope is not None and len(rows) != scope['pilot_counts'][ticker]:
            raise ValueError('batch pilot coverage mismatch')
        for row in rows:
            inverse = read.execute(
                'SELECT * FROM positions INDEXED BY by_reporter WHERE reporter_id=? AND security_id=? '
                'AND accession=? AND source_row=?', (row[2], row[0], row[6], row[7])
            ).fetchone()
            if inverse != row:
                raise ValueError('reciprocal mismatch')
        checks[ticker] = len(rows)
    return n, checks


def stage(db, folder, root, lane, current, states, metadata, result, *,
          candidate_pin, archive_pins, chains, quarantine=None, retained=None, scope=None):
    source = Path(db.execute("SELECT file FROM pragma_database_list WHERE name='main'").fetchone()[0])
    source_uri = source.resolve().as_uri() + '?mode=ro'
    out = folder / 'review.sqlite'
    if out.exists():
        raise FileExistsError(out)
    roles, role_pin = firm_role_holds(root, current, archive_pins) if lane == 'firm' else (set(), None)
    eagle_rows = len(EAGLE_ORDINALS) if lane == 'fund' else 0
    quarantine = quarantine or {}
    reasons, counts = exclusion_plan(
        current, states, metadata, roles, quarantine, eagle_rows, chains,
        position_gaps=result.get('archive_census', {}).get('position_gap_accessions', ()),
        context_mismatches=result.get('archive_census', {}).get('position_context_mismatches'),
    )
    if scope is not None:
        apply_batch_scope(scope, current, states, reasons, counts, chains, eagle_rows)
    binding = {
        'schema_version': 1,
        'generation': db.execute('SELECT domain,tag,period,source_sha256 FROM generation').fetchone(),
        'candidate_sha256': candidate_pin,
        'role_sha256': role_pin,
        'archive_inventory_sha256': content_id(archive_pins),
        'archive_census_sha256': content_id(result.get('archive_census')),
        'revision_sha256': content_id([states, metadata, sorted(sorted(chain) for chain in chains)]),
        'quarantine': result.get('quarantine'),
        'eagle_ordinals': [EAGLE_ACCESSION, EAGLE_ORDINALS] if eagle_rows else None,
    }
    if retained is not None:
        binding['retained_parent'] = retained
    if scope is not None:
        binding['batch_scope'] = scope
    review_id = lane + '-review-' + content_id(binding)
    with TemporaryDirectory(dir=folder) as work:
        pending = Path(work) / 'review.sqlite'
        with closing(sqlite3.connect(pending)) as dest:
            db.backup(dest)
            dest.execute('PRAGMA secure_delete=ON')
            changed = 0
            if eagle_rows:
                changed = dest.execute(
                    'DELETE FROM positions WHERE accession=? AND source_row IN (4,6,15,25)', (EAGLE_ACCESSION,)
                ).rowcount
                if changed != eagle_rows:
                    raise ValueError('Eagle source drift')
            for accession in sorted(reasons):
                changed += dest.execute('DELETE FROM positions WHERE accession=?', (accession,)).rowcount
            if changed != counts['total_disjoint_rows']:
                raise ValueError('delete count differs from the expected union')

            dest.execute('CREATE TABLE filing_revision(accession TEXT PRIMARY KEY, revision TEXT, '
                         'disposition TEXT) WITHOUT ROWID')
            dest.executemany('INSERT INTO filing_revision VALUES(?,?,?)', (
                (a, metadata[a][3], quarantine.get(a) or (min(reasons[a]) if a in reasons else states[a]))
                for a in sorted(current) if a in metadata
            ))
            dest.execute('CREATE TABLE filing_exclusion_reason(accession TEXT, reason TEXT, '
                         'PRIMARY KEY(accession,reason)) WITHOUT ROWID')
            dest.executemany('INSERT INTO filing_exclusion_reason VALUES(?,?)',
                             ((a, reason) for a in sorted(reasons) for reason in sorted(reasons[a])))
            dest.execute('ALTER TABLE generation ADD COLUMN review_id TEXT')
            dest.execute('UPDATE generation SET review_id=?', (review_id,))
            if retained is not None:
                dest.execute('UPDATE generation SET tag=?', (retained['target_generation'][1],))
            dest.commit()
            dest.execute('VACUUM')
        with closing(sqlite3.connect(pending.resolve().as_uri() + '?mode=ro', uri=True)) as read:
            n, checks = verify_review(read, source_uri, reasons, eagle_rows, changed, result['published_rows'], scope)
            generation = read.execute('SELECT domain,tag,period,source_sha256,review_id FROM generation').fetchall()
            expected = retained['target_generation'] if retained is not None else binding['generation']
            if generation != [(*expected, review_id)]:
                raise ValueError('successor generation mismatch')
        with source.open('rb') as stream:
            if hashlib.file_digest(stream, 'sha256').hexdigest() != candidate_pin:
                raise ValueError('incumbent bytes changed during staging')
        with pending.open('rb') as stream:
            file_pin = hashlib.file_digest(stream, 'sha256').hexdigest()
        out.hardlink_to(pending)
    result.update(review_id=review_id, review_inputs=binding, review_rows=n, excluded_rows=changed,
                  exclusion_counts=counts, reciprocal=checks, review_sha256=file_pin)


def filing_locator_matches(source, registrant, accession, lane):
    # The accession prefix can be the filing agent. The SEC directory must be the legal CIK.
    directory = f"https://www.sec.gov/Archives/edgar/data/{int(registrant[4:])}/"
    if not isinstance(source, str) or not source.startswith(directory):
        return False
    compact = accession.replace('-', '')
    relative = source[len(directory):]
    if lane == 'fund':
        return relative in (f'{accession}.txt', f'{compact}/primary_doc.xml')
    if relative in (f'{accession}.txt', f'{accession}-index.htm', f'{accession}-index.html'):
        return True
    return bool(re.fullmatch(re.escape(compact) + r'/[A-Za-z0-9_][A-Za-z0-9_.-]*', relative))


def exact_decimal(value):
    number = Decimal(value)
    if not number.is_finite():
        raise ValueError('non-finite position amount')
    if not number:
        return '0'
    whole, _, fraction = format(number, 'f').partition('.')
    fraction = fraction.rstrip('0')
    return whole + '.' + fraction if fraction else whole


def position_signature(rows):
    digest = hashlib.sha256()
    count = 0
    for ordinal, security, issuer, quantity, value in rows:
        normalized = (ordinal, security, issuer, exact_decimal(quantity), exact_decimal(value))
        digest.update(json.dumps(normalized, separators=(',', ':')).encode())
        digest.update(b'\n')
        count += 1
    return count, digest.hexdigest()


def screened_position_signature(doc, lane, position_rows):
    def eligible():
        for row in position_rows(doc, lane):
            _, ordinal, security, issuer, *_ = row
            if lane == 'firm':
                quantity, unit, option, value = row[5:]
                instrument = unit == 'SH' and option is None
            else:
                category, quantity, unit, _, value = row[6:]
                instrument = category == 'EC' and unit == 'NS'
            if security and instrument and quantity is not None and quantity > 0 and value is not None and value >= 0:
                yield ordinal, security, issuer, quantity, value

    return position_signature(eligible())


def reconcile_position_signatures(db, expected, states, metadata):
    observed = {}
    context_mismatches = defaultdict(set)

    def position_values(accession, lines):
        reporter_name, report_period = metadata[accession][4:]
        for row in lines:
            if row[6] != reporter_name:
                context_mismatches[accession].add('reporter_display_mismatch')
            if row[7] != report_period:
                context_mismatches[accession].add('position_period_mismatch')
            yield row[1:6]

    rows = db.execute('SELECT accession, source_row, security_id, issuer_name, shares, value_usd, '
                      'reporter_name, report_period FROM positions ORDER BY accession, source_row')
    for accession, lines in groupby(rows, key=lambda row: row[0]):
        if states.get(accession) == 'effective':
            try:
                observed[accession] = position_signature(position_values(accession, lines))
            except (ArithmeticError, TypeError, ValueError):
                observed[accession] = None
    empty = position_signature(())
    checks = []
    for accession, source_pin in sorted(expected.items()):
        if states[accession] == 'effective':
            actual = observed.get(accession, empty)
            checks.append((accession, source_pin, actual))
    gaps = [accession for accession, source_pin, actual in checks if actual != source_pin]
    return checks, gaps, {accession: sorted(reasons) for accession, reasons in context_mismatches.items()}


def rejected_registrant_hints(doc, accession, lane, cik_id):
    """Use declarations and accession-matched SEC paths only to scope a hold."""
    registrants = set()
    declared = cik_id(doc.get('manager_cik' if lane == 'firm' else 'registrant_cik'))
    if declared:
        registrants.add(declared)
    source = doc.get('source')
    if isinstance(source, str):
        match = re.match(r'https://www\.sec\.gov/Archives/edgar/data/([0-9]{1,10})/', source)
        if match:
            locator_cik = cik_id(match[1])
            if locator_cik and filing_locator_matches(source, locator_cik, accession, lane):
                registrants.add(locator_cik)
    return registrants


def rejected_fund_hints(doc, accession, cik_id):
    registrants = rejected_registrant_hints(doc, accession, 'fund', cik_id)
    series = doc.get('series_id')
    if isinstance(series, str) and re.fullmatch(r'S[0-9]{9}', series) and series != 'S000000000':
        return registrants, 'series:' + series
    return registrants, None


def quarantine_fund_hints(registrants, series, context):
    if not registrants:
        return set(context)
    series_registrants = {item[1] for item in context.get(series, ())}
    if len(registrants) == 1 and registrants == series_registrants:
        return {series}
    # Missing or disputed series evidence can implicate a registrant's other chains.
    affected = {reporter for reporter, items in context.items()
                if registrants.intersection(item[1] for item in items)}
    if series in context:
        affected.add(series)
    return affected


def read_archive(root, lane, period, cutoff):
    from ownership_store import fund_identity, position_rows, revision_kind, cik_id

    firm = lane == 'firm'
    forms = ('13F-HR', '13F-HR/A') if firm else ('NPORT-P', 'NPORT-P/A')
    paths = sorted(root.glob('*.json.gz'))
    if not paths:
        raise ValueError('empty archive')
    chains, context = defaultdict(list), defaultdict(list)
    metadata, archive_pins, expected_positions = {}, {}, {}
    errors, coverage = Counter(), Counter()
    rejected, rejected_context, rejected_revisions = [], set(), set()
    rejected_fund, rejected_firm, opaque_rejections = [], [], []

    for path in paths:
        doc = accession = reporter = registrant = report = day = source = None
        valid_accession = False
        try:
            raw = path.read_bytes()
            archive_pins[path.name] = hashlib.sha256(raw).hexdigest()
            doc = json.loads(gzip.decompress(raw), parse_float=Decimal)
            accession = doc['accession']
            if (not isinstance(accession, str) or not re.fullmatch(r'[0-9]{10}-[0-9]{2}-[0-9]{6}', accession)
                    or path.name != accession + '.json.gz' or doc['form'] not in forms):
                raise ValueError('invalid accession or archive family')
            valid_accession = True
            source = doc.get('source')
            day = date.fromisoformat(doc['filing_date'])
            if day > cutoff:
                coverage['after_as_of'] += 1
                continue
            report = date.fromisoformat(doc['report_date'])
            if report > day:
                raise ValueError('portfolio date follows filing date')
            if firm and report != period:
                coverage['off_period'] += 1
                continue
            registrant = cik_id(doc.get('manager_cik' if firm else 'registrant_cik'))
            if not registrant:
                raise ValueError('invalid registrant')
            reporter = registrant if firm else fund_identity(doc, registrant)
            if not filing_locator_matches(source, registrant, accession, lane):
                raise ValueError('source locator does not match the SEC legal CIK and accession')
            if report != period:
                coverage['off_period'] += 1
                context[reporter].append((accession, registrant, day.isoformat()))
                continue
            accepted = None
            if doc.get('accepted_at'):
                parsed = datetime.fromisoformat(doc['accepted_at'])
                if parsed.utcoffset() is None:
                    raise ValueError('SEC acceptance timestamp has no timezone')
                accepted_day = parsed.astimezone(SEC_FILING_ZONE).date()
                if not report <= accepted_day <= min(day, cutoff):
                    raise ValueError('SEC acceptance date conflicts with portfolio, filing or cutoff')
                accepted = parsed.timestamp()
            kind = revision_kind(doc)
            name = doc.get('manager_name' if firm else 'fund_name')
            if not isinstance(name, str) or not name.strip():
                raise ValueError('missing reporter name')
            expected_positions[accession] = screened_position_signature(doc, lane, position_rows)
            metadata[accession] = (reporter, day.isoformat(), source, kind, name, report.isoformat())
            chains[reporter].append((accession, day.isoformat(), accepted, kind))
            coverage['selected'] += 1
            if not firm:
                context[reporter].append((accession, registrant, day.isoformat()))
        except (KeyError, ValueError, TypeError, ArithmeticError, OSError, EOFError, ZlibError) as exc:
            if valid_accession and day is None:
                # A bad filing date does not erase a separately valid portfolio period.
                try:
                    report = date.fromisoformat(doc.get('report_date'))
                except (TypeError, ValueError):
                    pass
            if not valid_accession:
                opaque_rejections.append(len(rejected))
            if valid_accession and firm and report in (None, period):
                hints = rejected_registrant_hints(doc, accession, 'firm', cik_id)
                rejected_firm.append((len(rejected), hints))
            elif valid_accession and not firm:
                hold = rejected_revisions if report in (None, period) else rejected_context
                registrants, series = rejected_fund_hints(doc, accession, cik_id)
                rejected_fund.append((len(rejected), hold, registrants, series, reporter))
            errors[type(exc).__name__] += 1
            rejected.append({
                'archive': path.name, 'accession': accession if isinstance(accession, str) else None,
                'reporter_id': reporter, 'registrant_id': registrant, 'source_url': source if isinstance(source, str) else None,
                'portfolio': report.isoformat() if report else None, 'filed': day.isoformat() if day else None,
                'error': type(exc).__name__ + ': ' + str(exc)[:160],
            })

    for index, hold, registrants, series, reporter in rejected_fund:
        affected = quarantine_fund_hints(registrants, series, context)
        if reporter is not None:
            affected.add(reporter)
        hold.update(affected)
        rejected[index]['quarantine_scope'] = {
            'registrant_hints': sorted(registrants),
            'series_hint': series,
            'affected_reporter_ids': sorted(affected),
            'unscoped': not registrants,
        }

    for index, hints in rejected_firm:
        affected = hints & chains.keys() if hints else set(chains)
        rejected_revisions.update(affected)
        rejected[index]['quarantine_scope'] = {
            'registrant_hints': sorted(hints),
            'affected_reporter_ids': sorted(affected),
            'unscoped': not hints,
        }

    if opaque_rejections:
        # Bytes and envelopes rejected before identity binding cannot clear any current chain.
        affected = sorted(chains)
        rejected_revisions.update(affected)
        for index in opaque_rejections:
            rejected[index]['quarantine_scope'] = {
                'registrant_hints': [],
                'affected_reporter_ids': affected,
                'unscoped': True,
                'reason': 'invalid_archive_envelope',
            }

    conflicts = {reporter: sorted(items) for reporter, items in context.items()
                 if len({item[1] for item in items}) > 1}
    states = {}
    for reporter, chain in chains.items():
        held = None
        if reporter in conflicts:
            held = 'registrant_conflict'
        elif reporter in rejected_revisions:
            held = 'unverified_revision_source'
        elif reporter in rejected_context:
            held = 'unverified_fund_identity_context'
        states.update((accession, held or state) for accession, state in resolve(chain).items())
    review = {
        'as_of': cutoff.isoformat(),
        'archive_files': len(paths),
        'coverage': dict(coverage),
        'errors': dict(errors),
        'rejected': rejected,
        'fund_identity_conflicts': conflicts,
        'rejected_context_reporters': sorted(rejected_context),
        'rejected_revision_reporters': sorted(rejected_revisions),
    }
    return archive_pins, states, metadata, list(chains.values()), review, expected_positions


def manifest_at(path, pin):
    raw = path.read_bytes()
    if pin is not None and hashlib.sha256(raw).hexdigest() != pin:
        raise ValueError('manifest digest mismatch')
    return json.loads(raw)


def generation_for(lane, manifest):
    asset = manifest['assets'][f'ownership-{lane}.parquet']
    return lane, manifest['tag'], manifest['report_period'], asset['sha256']


def retained_scope(lane, prior_path, prior_pin, current_path, current_pin, candidate_pin):
    from index_us_ownership_snapshot import COLUMNS

    if not all(re.fullmatch(r'[0-9a-f]{64}', pin or '') for pin in (prior_pin, current_pin, candidate_pin)):
        raise ValueError('retained reuse requires independently pinned manifests and candidate bytes')
    prior, current = manifest_at(prior_path, prior_pin), manifest_at(current_path, current_pin)
    source, target = generation_for(lane, prior), generation_for(lane, current)
    asset = f'ownership-{lane}.parquet'
    if (prior['columns'] != COLUMNS or current['columns'] != COLUMNS
            or prior['assets'][asset] != current['assets'][asset]
            or prior['published'][lane] != current['published'][lane]
            or source[2:] != target[2:]):
        raise ValueError('retained Parquet descriptor or scope changed')
    if source[1] == target[1] or date.fromisoformat(prior['as_of']) >= date.fromisoformat(current['as_of']):
        raise ValueError('retained reuse requires a newer and distinct manifest horizon')
    return current, {
        'input_generation': source,
        'target_generation': target,
        'input_manifest_sha256': prior_pin,
        'target_manifest_sha256': current_pin,
        'input_as_of': prior['as_of'],
        'target_as_of': current['as_of'],
        'candidate_sha256': candidate_pin,
    }


def audit(lane, root, *, quarantine_path=None, quarantine_pin=None, quarantine_review=None,
          source_folder=None, folder=None, manifest=None, retained=None, batch=None):
    if batch is not None and not all(batch):
        raise ValueError('batch scope requires the ledger, its digest and independent review evidence')
    if any(value is not None for value in (quarantine_path, quarantine_pin, quarantine_review)) and not all(
        value is not None for value in (quarantine_path, quarantine_pin, quarantine_review)
    ):
        raise ValueError('quarantine ledger, digest and review evidence must be provided together')
    if lane not in ('firm', 'fund'):
        raise ValueError('unknown domain')
    source_folder = source_folder or Path(lane)
    folder = folder or source_folder
    if manifest is None:
        manifest = manifest_at(Path('CapitalSignal/data/ownership_market/manifest.json'), None)
    receipt = json.loads((source_folder / 'receipt.json').read_text())
    path = source_folder / (lane + '.sqlite')
    if retained is not None and any(path.with_name(path.name + suffix).exists() for suffix in ('-wal', '-journal')):
        raise ValueError('retained candidate must be finalized')
    with path.open('rb') as src:
        candidate_pin = hashlib.file_digest(src, 'sha256').hexdigest()
    if candidate_pin != receipt['sha256'] or (retained is not None and candidate_pin != retained['candidate_sha256']):
        raise ValueError('artifact digest')

    target = generation_for(lane, manifest)
    expected_input = target if retained is None else retained['input_generation']
    if retained is not None and (retained['target_generation'] != target or retained['target_as_of'] != manifest['as_of']):
        raise ValueError('target manifest does not match the retained audit scope')
    with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)) as db:
        if db.execute('SELECT * FROM generation').fetchall() != [expected_input]:
            raise ValueError('generation mismatch')
        return audit_positions(db, folder, root, manifest, target, candidate_pin, retained,
                               quarantine_path, quarantine_pin, quarantine_review, batch)


def audit_positions(db, folder, root, manifest, generation, candidate_pin, retained,
                    quarantine_path, quarantine_pin, quarantine_review, batch):
    lane, tag, period, _ = generation
    if db.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
        raise ValueError('integrity')
    current = {}
    for acc,reporter,day,url,n in db.execute('SELECT accession,reporter_id,filing_date,source_url,count(*) FROM positions GROUP BY 1,2,3,4'):
        if acc in current:
            raise ValueError('multiple filing identities')
        current[acc] = (reporter,day,url,n)
    archive_pins, states, metadata, chains, source_review, expected_positions = read_archive(
        root, lane, date.fromisoformat(period), date.fromisoformat(manifest['as_of'])
    )
    source_review['candidate_accessions_without_metadata'] = sorted(current.keys() - metadata.keys())
    source_review['effective_accessions_without_candidate_positions'] = sorted(
        accession for accession, state in states.items() if state == 'effective' and accession not in current
    )
    signatures, gap_accessions, context_mismatches = reconcile_position_signatures(
        db, expected_positions, states, metadata
    )
    source_review['effective_position_signatures'] = signatures
    source_review['position_gap_accessions'] = gap_accessions
    source_review['position_context_mismatches'] = context_mismatches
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
    result = dict(domain=lane, tag=tag, period=period, archive_files=source_review['archive_files'],
                  exceptions=source_review['errors'], archive_census=source_review,
                  revision_status=dict(Counter(states.values())), amendment_filings=dict(amendments),
                  published_rows=count, published_rows_requiring_review=dict(held),
                  effective_accessions_without_published_positions=len(
                      source_review['effective_accessions_without_candidate_positions']
                  ),
                  production_approved=False)
    quarantine = None
    if quarantine_path is not None:
        with quarantine_review.open('rb') as stream:
            review_pin = hashlib.file_digest(stream, 'sha256').hexdigest()
        quarantine = load_quarantine(
            quarantine_path, quarantine_pin, root, generation, current, metadata,
            candidate_pin=candidate_pin, review_pin=review_pin, archive_pins=archive_pins,
        )
        result['quarantine'] = {
            'ledger_sha256': quarantine_pin,
            'review_evidence_sha256': review_pin,
            'accessions': len(quarantine),
            'published_rows': sum(current[accession][3] for accession in quarantine),
        }
    scope = None
    if batch is not None:
        scope = load_batch_scope(*batch, generation, manifest['as_of'], candidate_pin, current,
                                 archive_pins, source_review['rejected'])
    stage(db, folder, root, lane, current, states, metadata, result, candidate_pin=candidate_pin,
          archive_pins=archive_pins, chains=chains, quarantine=quarantine, retained=retained, scope=scope)
    (folder / 'audit.json').write_text(json.dumps(result, sort_keys=True) + '\n')
    return result


def audit_retained(lane, root, source_folder, output, prior_manifest, prior_pin,
                   current_manifest, current_pin, candidate_pin, **audit_options):
    if output.exists():
        raise FileExistsError(output)
    manifest, retained = retained_scope(lane, prior_manifest, prior_pin, current_manifest, current_pin, candidate_pin)
    with TemporaryDirectory(dir=output.parent) as work:
        staged = Path(work)
        result = audit(lane, root, source_folder=source_folder, folder=staged,
                       manifest=manifest, retained=retained, **audit_options)
        output.mkdir()
        review, receipt = output / 'review.sqlite', output / 'audit.json'
        linked = []
        try:
            for target in (review, receipt):
                target.hardlink_to(staged / target.name)
                linked.append(target)
        except OSError:
            for target in linked:
                target.unlink()
            output.rmdir()
            raise
    return result



if __name__ == '__main__':
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('lane', choices=('firm', 'fund'))
    parser.add_argument('archive', type=Path)
    parser.add_argument('--quarantine-ledger', type=Path)
    parser.add_argument('--quarantine-sha256')
    parser.add_argument('--quarantine-review', type=Path)
    parser.add_argument('--retained-folder', type=Path)
    parser.add_argument('--retained-manifest', type=Path)
    parser.add_argument('--retained-manifest-sha256')
    parser.add_argument('--current-manifest-sha256')
    parser.add_argument('--retained-candidate-sha256')
    parser.add_argument('--output-folder', type=Path)
    parser.add_argument('--batch-scope', type=Path)
    parser.add_argument('--batch-scope-sha256')
    parser.add_argument('--batch-review', type=Path)
    args = parser.parse_args()
    batch = (args.batch_scope, args.batch_scope_sha256, args.batch_review)
    if any(batch) and not all(batch):
        parser.error('batch scope requires its ledger, digest and independent review evidence')
    audit_options = dict(quarantine_path=args.quarantine_ledger, quarantine_pin=args.quarantine_sha256,
                         quarantine_review=args.quarantine_review, batch=batch if any(batch) else None)
    retained_args = (args.retained_folder, args.output_folder, args.retained_manifest,
                     args.retained_manifest_sha256, args.current_manifest_sha256, args.retained_candidate_sha256)
    if any(value is not None for value in retained_args):
        if not all(value is not None for value in retained_args):
            parser.error('retained audit requires both folders, the retained manifest, and three SHA-256 pins')
        result = audit_retained(
            args.lane, args.archive, args.retained_folder, args.output_folder, args.retained_manifest,
            args.retained_manifest_sha256, Path('CapitalSignal/data/ownership_market/manifest.json'),
            args.current_manifest_sha256, args.retained_candidate_sha256, **audit_options,
        )
    else:
        result = audit(args.lane, args.archive, **audit_options)
    print(json.dumps({key: value for key, value in result.items() if key != 'archive_census'}, sort_keys=True),
          flush=True)
