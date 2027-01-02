from datetime import date
import gzip
import hashlib
from importlib.util import find_spec
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts import index_us_ownership_snapshot, reconcile_us_snapshot
from scripts.reconcile_us_snapshot import (
    audit_retained, exclusion_plan, load_batch_scope, load_quarantine, read_archive,
    reconcile_position_signatures, resolve, stage,
)


class Amendments(unittest.TestCase):
    def test_replacement_and_add(self):
        rows=[('a','01',None,'original'),('b','02',None,'add'),('c','03',None,'replace'),('d','04',None,'add')]
        self.assertEqual(resolve(rows[::-1]),dict(a='superseded',b='superseded',c='effective',d='effective'))

    def test_holds(self):
        for kind,reason in [('add','missing_baseline'),('unknown','unknown_revision')]:
            self.assertEqual(resolve([('a','01',None,kind)]),{'a':reason})
        for kind,day,reason in [('replace','01','ambiguous_order'),('original','02','competing_originals')]:
            self.assertEqual(set(resolve([('a','01',None,'original'),('b',day,None,kind)]).values()),{reason})

    def test_same_day(self):
        self.assertEqual(resolve([('a','01',10,'replace'),('b','01',2,'original')]),dict(a='effective',b='superseded'))


class Quarantine(unittest.TestCase):
    held = '0000000002-26-000001'
    allowed = '0000000001-26-000001'
    eagle = reconcile_us_snapshot.EAGLE_ACCESSION

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / 'quarantine.json'
        self.period = '2026-09-30'
        self.review_pin = hashlib.sha256(b'Fixture reviewer receipt').hexdigest()
        self.source_pin = 'a' * 64
        self.archive_pins = {}
        for accession in (self.held, self.allowed, self.eagle):
            name = accession + '.json.gz'
            body = json.dumps({'accession': accession, 'report_date': self.period, 'holdings': [1, 2, 3, 4]})
            raw = gzip.compress(body.encode(), mtime=0)
            (self.root / name).write_bytes(raw)
            self.archive_pins[name] = hashlib.sha256(raw).hexdigest()

    def entry(self, accession):
        return dict(accession=accession, reason='unit_unresolved', published_rows=4,
                    archive_sha256=self.archive_pins[accession + '.json.gz'])

    def fixture(self, lane, *, additive=False, sparse=False):
        pilots = index_us_ownership_snapshot.PILOTS
        accessions = (self.held, self.allowed, self.eagle)
        generation = (lane, 'test-tag', self.period, self.source_pin)
        current = {}
        rows = []
        for index, accession in enumerate(accessions, 1):
            identity = 1 if additive and accession == self.eagle else index
            reporter = f'cik:{identity:010d}' if lane == 'firm' else f'series:S{identity:09d}'
            day, url = '2026-11-01', f'https://example.test/{accession}'
            current[accession] = (reporter, day, url, 4)
            ordinals = reconcile_us_snapshot.EAGLE_ORDINALS if accession == self.eagle else range(1, 5)
            rows.extend((lane, 'cusip:' + ('000000AA1' if sparse and accession == self.allowed
                                           and ticker == 'SPGI' else cusip),
                         ticker, reporter, 'Reporter', '1', '1', accession,
                         ordinal, day, url, self.period)
                        for (ticker, cusip), ordinal in zip(pilots.items(), ordinals, strict=True))
        manifest = dict(tag='test-tag', report_period=self.period,
                        published={lane: dict(position_rows=12, security_count=5 if sparse else 4,
                                             reporter_count=2 if additive else 3, filing_count=3)},
                        assets={f'ownership-{lane}.parquet': dict(rows=12, sha256=self.source_pin)})
        folder = self.root / lane
        index_us_ownership_snapshot.build(folder, lane, manifest, [rows])
        source = folder / (lane + '.sqlite')
        db = sqlite3.connect(source.resolve().as_uri() + '?mode=ro', uri=True)
        self.addCleanup(db.close)
        metadata = {a: (*row[:3], 'original') for a, row in current.items()}
        if additive:
            metadata[self.eagle] = (*metadata[self.eagle][:3], 'add')
        return db, generation, current, metadata, hashlib.sha256(source.read_bytes()).hexdigest()

    def ledger(self, generation, candidate_pin, *accessions):
        return dict(schema_version=1, **dict(zip(('domain', 'tag', 'period', 'source_sha256'), generation)),
                    candidate_sha256=candidate_pin, review_evidence_sha256=self.review_pin,
                    filings=[self.entry(a) for a in accessions])

    def load(self, fixture, ledger, pin=None):
        _, generation, current, metadata, candidate_pin = fixture
        raw = json.dumps(ledger).encode()
        self.path.write_bytes(raw)
        pin = hashlib.sha256(raw).hexdigest() if pin is None else pin
        holds = load_quarantine(self.path, pin, self.root, generation, current, metadata,
                                candidate_pin=candidate_pin, review_pin=self.review_pin,
                                archive_pins=self.archive_pins)
        return holds, pin

    def manifests(self, lane, generation):
        _, tag, period, source_pin = generation
        metrics = dict(position_rows=12, security_count=4,
                       reporter_count=3, filing_count=3)
        prior = dict(tag=tag, report_period=period, as_of='2026-12-28',
                     columns=index_us_ownership_snapshot.COLUMNS, published={lane: metrics},
                     assets={f'ownership-{lane}.parquet': dict(rows=12, bytes=123, sha256=source_pin)})
        current = dict(prior, tag='current-tag', as_of='2027-01-01')
        return prior, current

    def write_manifest(self, name, manifest):
        path = self.root / name
        raw = json.dumps(manifest).encode()
        path.write_bytes(raw)
        return path, hashlib.sha256(raw).hexdigest()

    def batch_files(self, generation, candidate_pin, accession, *, as_of='2027-01-01', spgi=1):
        evidence = self.root / 'independent-review.txt'
        evidence.write_bytes(b'Fixture reviewer receipt')
        batch = dict(self.ledger(generation, candidate_pin), as_of=as_of,
                     archive_inventory_sha256=reconcile_us_snapshot.content_id(self.archive_pins),
                     rejected_sources_sha256=reconcile_us_snapshot.content_id([]),
                     filings=[{key: value for key, value in self.entry(accession).items() if key != 'reason'}],
                     pilot_counts=dict(AAPL=1, KDP=1, NVDA=1, SPGI=spgi))
        return evidence, batch

    def test_bounded_fund_physically_excludes_others_and_measures_sparse_coverage(self):
        db, generation, current, metadata, pin = self.fixture('fund', sparse=True)
        evidence, selection = self.batch_files(generation, pin, self.allowed, spgi=0)
        ledger, ledger_pin = self.write_manifest('selection.json', selection)
        states = dict.fromkeys(current, 'effective')
        states[self.held] = 'ambiguous'
        chains = [[(a, current[a][1], None, 'original')] for a in current]
        output = self.root / 'scoped'
        output.mkdir()
        with patch.dict(sys.modules, {'index_us_ownership_snapshot': index_us_ownership_snapshot}):
            scope = load_batch_scope(ledger, ledger_pin, evidence, generation, '2027-01-01',
                                     pin, current, self.archive_pins, [])
            with self.assertRaisesRegex(ValueError, 'horizon'):
                load_batch_scope(ledger, ledger_pin, evidence, generation, '2027-01-02',
                                 pin, current, self.archive_pins, [])
            missing = {name: digest for name, digest in self.archive_pins.items()
                       if name != self.held + '.json.gz'}
            for pins, rejected in ((missing, []), (self.archive_pins, [{'archive': 'opaque.json.gz'}])):
                with self.subTest(pins=pins, rejected=rejected):
                    with self.assertRaisesRegex(ValueError, 'inventory or rejection'):
                        load_batch_scope(ledger, ledger_pin, evidence, generation, '2027-01-01',
                                         pin, current, pins, rejected)
            result = {'published_rows': 12}
            stage(db, output, self.root, 'fund', current, states, metadata, result,
                  candidate_pin=pin, archive_pins=self.archive_pins, chains=chains, scope=scope)
        self.assertEqual(result['review_rows'], 4)
        self.assertEqual(result['excluded_rows'], 8)
        self.assertEqual(result['reciprocal'], {'AAPL': 1, 'KDP': 1, 'NVDA': 1, 'SPGI': 0})
        self.assertEqual(result['review_inputs']['batch_scope']['sha256'], ledger_pin)
        self.assertEqual(index_us_ownership_snapshot.digest(self.root / 'fund' / 'fund.sqlite'), pin)
        child = sqlite3.connect(output / 'review.sqlite')
        self.addCleanup(child.close)
        self.assertEqual(child.execute('SELECT accession, count(*) FROM positions GROUP BY accession').fetchall(),
                         [(self.allowed, 4)])
        self.assertEqual(child.execute(
            'SELECT reason FROM filing_exclusion_reason WHERE accession=?', (self.eagle,)
        ).fetchone(), ('outside_reviewed_batch',))

    def test_bounded_scope_rejects_held_or_incomplete_effective_chain(self):
        current = {self.held: ('r', '2026-10-01', 'url', 4),
                   self.allowed: ('r', '2026-11-01', 'url', 4)}
        chain = [(self.held, '2026-10-01', None, 'original'), (self.allowed, '2026-11-01', None, 'add')]
        states = dict.fromkeys(current, 'effective')
        scope = {'accessions': {self.held: 4}}
        with self.assertRaisesRegex(ValueError, 'splits'):
            reconcile_us_snapshot.apply_batch_scope(scope, current, states, {}, {}, [chain], 0)
        with self.assertRaisesRegex(ValueError, 'held'):
            reconcile_us_snapshot.apply_batch_scope(scope, current, states, {self.held: {'identity_unresolved'}},
                                                     {}, [chain], 0)

    def test_retained_fund_reaudits_current_horizon_without_altering_parent(self):
        db, generation, current, metadata, pin = self.fixture('fund')
        prior_manifest, current_manifest = self.manifests('fund', generation)
        prior, prior_pin = self.write_manifest('prior.json', prior_manifest)
        target, target_pin = self.write_manifest('current.json', current_manifest)
        source, output = self.root / 'fund', self.root / 'current-fund'
        old_audit = source / 'audit.json'
        old_audit.write_text('prior evidence only')
        for accession in metadata:
            metadata[accession] += ('Reporter', self.period)
        states = dict.fromkeys(current, 'effective')
        states[self.held] = 'superseded'
        signatures = {
            accession: reconcile_us_snapshot.position_signature(db.execute(
                'SELECT source_row, security_id, issuer_name, shares, value_usd FROM positions '
                'WHERE accession=? ORDER BY source_row', (accession,)
            ))
            for accession in current
        }
        census = dict(errors={}, archive_files=3, as_of='2027-01-01', rejected=[])
        chains = [[(a, current[a][1], None, 'original')] for a in current]
        target_generation = ('fund', 'current-tag', self.period, generation[3])
        evidence, selection = self.batch_files(target_generation, pin, self.allowed)
        ledger, ledger_pin = self.write_manifest('retained-selection.json', selection)
        with patch.dict(sys.modules, {'index_us_ownership_snapshot': index_us_ownership_snapshot}), patch.object(
            reconcile_us_snapshot, 'read_archive',
            return_value=(self.archive_pins, states, metadata, chains, census, signatures),
        ) as read:
            result = audit_retained('fund', self.root, source, output, prior, prior_pin, target, target_pin, pin,
                                    batch=(ledger, ledger_pin, evidence))
        read.assert_called_once_with(self.root, 'fund', date(2026, 9, 30), date(2027, 1, 1))
        self.assertEqual(result['review_rows'], 4)
        self.assertEqual(result['excluded_rows'], 8)
        self.assertFalse(result['production_approved'])
        self.assertEqual(result['review_inputs']['retained_parent']['input_generation'], generation)
        self.assertEqual(result['review_inputs']['retained_parent']['target_manifest_sha256'], target_pin)
        self.assertEqual(result['review_inputs']['batch_scope']['accessions'], {self.allowed: 4})
        self.assertEqual(old_audit.read_text(), 'prior evidence only')
        self.assertEqual(index_us_ownership_snapshot.digest(source / 'fund.sqlite'), pin)
        with sqlite3.connect(output / 'review.sqlite') as child:
            self.assertEqual(child.execute('SELECT domain,tag FROM generation').fetchall(), [('fund', 'current-tag')])
            self.assertEqual(child.execute('SELECT DISTINCT accession FROM positions').fetchall(), [(self.allowed,)])
        self.assertEqual(json.loads((output / 'audit.json').read_text())['review_id'], result['review_id'])
        with self.assertRaises(FileExistsError):
            audit_retained('fund', self.root, source, output, prior, prior_pin, target, target_pin, pin)

    def test_retained_rejects_changed_asset_and_bad_pins(self):
        _, generation, _, _, pin = self.fixture('firm')
        prior_manifest, current_manifest = self.manifests('firm', generation)
        prior, prior_pin = self.write_manifest('prior.json', prior_manifest)
        target, target_pin = self.write_manifest('current.json', current_manifest)
        source, output = self.root / 'firm', self.root / 'current-firm'
        with patch.dict(sys.modules, {'index_us_ownership_snapshot': index_us_ownership_snapshot}):
            for pins, expected in (
                ((prior_pin, '0' * 64, pin), 'manifest digest'),
                ((prior_pin, target_pin, '0' * 64), 'artifact digest'),
            ):
                with self.subTest(expected=expected), self.assertRaisesRegex(ValueError, expected):
                    audit_retained('firm', self.root, source, output, prior, pins[0], target, pins[1], pins[2])
                self.assertFalse(output.exists())
            current_manifest['assets'] = {'ownership-firm.parquet': dict(rows=12, bytes=123, sha256='b' * 64)}
            target, target_pin = self.write_manifest('changed.json', current_manifest)
            with self.assertRaisesRegex(ValueError, 'Parquet descriptor'):
                audit_retained('firm', self.root, source, output, prior, prior_pin, target, target_pin, pin)
            self.assertFalse(output.exists())


    def test_quarantine_rejects_changed_pins_and_scope(self):
        fixture = self.fixture('fund')
        ledger = self.ledger(fixture[1], fixture[4], self.held)
        with self.assertRaisesRegex(ValueError, 'ledger digest'):
            self.load(fixture, ledger, 'incorrect')
        for key, value in (('domain', 'firm'), ('tag', 'old'), ('period', '2026-06-30'),
                           ('source_sha256', 'old'), ('candidate_sha256', 'old-ledger'),
                           ('review_evidence_sha256', 'unreviewed')):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, 'mismatch'):
                self.load(fixture, dict(ledger, **{key: value}))
        for entries, error in (
            ([dict(self.entry(self.held), published_rows=3)], 'row count'),
            ([dict(self.entry(self.held), accession='0000000003-26-000001')], 'row count'),
            ([dict(self.entry(self.held), archive_sha256='old')], 'archive digest'),
            ([self.entry(self.held), self.entry(self.held)], 'duplicate'),
        ):
            with self.subTest(error=error), self.assertRaisesRegex(ValueError, error):
                self.load(fixture, dict(ledger, filings=entries))
        raw = gzip.compress(b'new archive bytes', mtime=0)
        (self.root / (self.held + '.json.gz')).write_bytes(raw)
        entry = dict(self.entry(self.held), archive_sha256=hashlib.sha256(raw).hexdigest())
        with self.assertRaisesRegex(ValueError, 'archive digest'):
            self.load(fixture, dict(ledger, filings=[entry]))

    def run_stage(self, fixture, states, name, ledger, *, chains=(), archive_census=None):
        source, generation, current, metadata, candidate_pin = fixture
        folder = self.root / name
        folder.mkdir()
        holds, pin = self.load(fixture, ledger)
        proof = dict(tag='test-tag', published_rows=12,
                     quarantine=dict(ledger_sha256=pin, review_evidence_sha256=self.review_pin))
        if archive_census is not None:
            proof['archive_census'] = archive_census
        with patch.dict(sys.modules, {'index_us_ownership_snapshot': index_us_ownership_snapshot}):
            stage(source, folder, self.root, generation[0], current, states, metadata, proof,
                  candidate_pin=candidate_pin, archive_pins=self.archive_pins, chains=chains, quarantine=holds)
        child = sqlite3.connect(folder / 'review.sqlite')
        self.addCleanup(child.close)
        self.assertEqual(child.execute('SELECT review_id FROM generation').fetchone(), (proof['review_id'],))
        self.assertEqual(child.execute('SELECT accession,count(*) FROM positions GROUP BY accession').fetchall(),
                         [(self.allowed, 4)])
        self.assertEqual(source.execute('SELECT count(*) FROM positions').fetchone(), (12,))
        self.assertEqual(proof['review_rows'], 4)
        return child, proof

    def test_fund_union_preserves_eagle_overlap_and_ledger_identity(self):
        fixture = self.fixture('fund')
        states = dict.fromkeys(fixture[2], 'effective')
        states[self.held] = 'registrant_conflict'
        ledger = self.ledger(fixture[1], fixture[4], self.held, self.eagle)
        child, proof = self.run_stage(fixture, states, 'fund-review', ledger)
        self.assertEqual(proof['exclusion_counts'], dict(
            prior_whole_only_rows=0, ledger_whole_only_rows=4, prior_ledger_overlap_rows=4, dependency_only_rows=0,
            eagle_whole_overlap_rows=4, eagle_only_rows=0, total_disjoint_rows=8,
        ))
        self.assertEqual(child.execute('SELECT reason FROM filing_exclusion_reason WHERE accession=? ORDER BY reason',
                                       (self.held,)).fetchall(), [('registrant_conflict',), ('unit_unresolved',)])
        alternate = self.ledger(fixture[1], fixture[4], self.held)
        _, next_proof = self.run_stage(fixture, states, 'fund-alternate', alternate)
        self.assertEqual(next_proof['exclusion_counts']['eagle_only_rows'], 4)
        self.assertEqual(next_proof['exclusion_counts']['total_disjoint_rows'], 8)
        self.assertNotEqual(next_proof['review_id'], proof['review_id'])

    def test_fund_context_mismatch_is_physically_excluded(self):
        fixture = self.fixture('fund')
        db, _, current, metadata, _ = fixture
        states = dict.fromkeys(current, 'effective')
        for accession in current:
            name = 'Source fund name' if accession == self.held else 'Reporter'
            metadata[accession] += (name, self.period)
        expected = {
            accession: reconcile_us_snapshot.position_signature(db.execute(
                'SELECT source_row, security_id, issuer_name, shares, value_usd FROM positions '
                'WHERE accession=? ORDER BY source_row', (accession,)
            ))
            for accession in current
        }
        _, gaps, mismatches = reconcile_position_signatures(db, expected, states, metadata)
        self.assertEqual(gaps, [])
        self.assertEqual(mismatches, {self.held: ['reporter_display_mismatch']})
        ledger = self.ledger(fixture[1], fixture[4], self.eagle)
        child, proof = self.run_stage(fixture, states, 'fund-context', ledger,
                                      archive_census={'position_context_mismatches': mismatches})
        self.assertEqual(proof['exclusion_counts']['prior_whole_only_rows'], 4)
        self.assertEqual(child.execute('SELECT reason FROM filing_exclusion_reason WHERE accession=?',
                                       (self.held,)).fetchall(), [('reporter_display_mismatch',)])

    def test_firm_union_preserves_role_revision_and_metadata_reasons(self):
        fixture = self.fixture('firm')
        states = dict.fromkeys(fixture[2], 'effective')
        states[self.held] = 'ambiguous_order'
        meta = fixture[3][self.held]
        fixture[3][self.held] = (meta[0], '2026-11-02', *meta[2:])
        ledger = self.ledger(fixture[1], fixture[4], self.held, self.eagle)
        with patch.object(reconcile_us_snapshot, 'firm_role_holds', return_value=({self.held}, 'firm-role-pin')):
            child, proof = self.run_stage(fixture, states, 'firm-review', ledger)
        self.assertEqual(proof['exclusion_counts'], dict(
            prior_whole_only_rows=0, ledger_whole_only_rows=4, prior_ledger_overlap_rows=4, dependency_only_rows=0,
            eagle_whole_overlap_rows=0, eagle_only_rows=0, total_disjoint_rows=8,
        ))
        self.assertEqual(child.execute('SELECT reason FROM filing_exclusion_reason WHERE accession=? ORDER BY reason',
                                       (self.held,)).fetchall(),
                         [('ambiguous_order',), ('manager_role',), ('metadata_conflict',), ('unit_unresolved',)])


    def test_firm_stage_holds_addition_when_its_original_is_quarantined(self):
        fixture = self.fixture('firm', additive=True)
        chain = [(self.held, '2026-11-01', None, 'original'), (self.eagle, '2026-11-02', None, 'add')]
        states = {**resolve(chain), self.allowed: 'effective'}
        ledger = self.ledger(fixture[1], fixture[4], self.held)
        with patch.object(reconcile_us_snapshot, 'firm_role_holds', return_value=(set(), 'firm-role-pin')):
            child, proof = self.run_stage(fixture, states, 'firm-addition', ledger, chains=[chain])
        self.assertEqual(proof['exclusion_counts']['dependency_only_rows'], 4)
        self.assertEqual(proof['exclusion_counts']['total_disjoint_rows'], 8)
        self.assertEqual(child.execute('SELECT reason FROM filing_exclusion_reason WHERE accession=?',
                                       (self.eagle,)).fetchall(), [('incomplete_additive_baseline',)])

    def test_held_addition_breaks_later_dependencies_but_replacement_resets(self):
        def plan(kinds):
            chain = [(str(i), f'2026-11-{i + 1:02d}', None, kind) for i, kind in enumerate(kinds)]
            current = {a: ('cik:1', day, 'source', 1) for a, day, *_ in chain}
            metadata = {a: (*current[a][:3], kind) for a, _day, _stamp, kind in chain}
            return exclusion_plan(current, resolve(chain), metadata, set(),
                                  {'1': 'unit_unresolved'}, 0, [chain])

        reasons, counts = plan(['original', 'add', 'add', 'add'])
        self.assertEqual(reasons['2'], {'incomplete_additive_baseline'})
        self.assertEqual(reasons['3'], {'incomplete_additive_baseline'})
        self.assertEqual(counts['dependency_only_rows'], 2)
        self.assertNotIn('0', reasons)
        reasons, counts = plan(['original', 'add', 'add', 'replace', 'add'])
        self.assertNotIn('3', reasons)
        self.assertNotIn('4', reasons)
        self.assertEqual(counts['dependency_only_rows'], 0)


@unittest.skipUnless(find_spec('duckdb') is not None, 'DuckDB-backed source projection is exercised in PR health')
class SourceCensus(unittest.TestCase):
    period = date(2026, 9, 30)
    own = '0002020928'
    other = '0001750821'
    series = 'S000105688'

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        scripts = str(Path(__file__).resolve().parents[1] / 'scripts')
        self.enterContext(patch.object(sys, 'path', [scripts, *sys.path]))

    def write(self, number, *, lane='fund', registrant=own, series=series, report='2026-09-30',
              filed='2026-10-20', bad_locator=False, amendment=False, holdings=(), overrides=None):
        # The prefix identifies the agent, not the legal registrant.
        accession = f'0000910472-26-{number:06}'
        filename = '0000910472-26-999999' if bad_locator else accession
        source = f'https://www.sec.gov/Archives/edgar/data/{int(registrant)}/{filename}.txt'
        fields = dict(accession=accession, report_date=report, filing_date=filed, source=source, holdings=holdings)
        if lane == 'fund':
            fields.update(form='NPORT-P/A' if amendment else 'NPORT-P', registrant_cik=registrant,
                          series_id=series, fund_id=series, identity_basis='sec_series_id', fund_name='Fund')
        else:
            fields.update(form='13F-HR/A' if amendment else '13F-HR', manager_cik=registrant, manager_name='Firm',
                          amendment_type='RESTATEMENT' if amendment else None)
        fields.update(overrides or {})
        (self.root / (accession + '.json.gz')).write_bytes(gzip.compress(json.dumps(fields).encode(), mtime=0))
        return accession

    def scan(self, cutoff, lane='fund'):
        _pins, states, metadata, _chains, review, _expected = read_archive(
            self.root, lane, self.period, date.fromisoformat(cutoff)
        )
        return states, metadata, review

    def test_fund_context_keeps_observable_cross_period_conflict_without_lookahead(self):
        current = self.write(1)
        self.write(2, report='2026-06-30', filed='2026-08-29')
        later = self.write(3, registrant=self.other, report='2026-06-30', filed='2026-10-22')
        independent = self.write(4, series='S000000111')
        before, _, receipt = self.scan('2026-10-21')
        self.assertEqual(before, {current: 'effective', independent: 'effective'})
        self.assertEqual(receipt['coverage'], {'selected': 2, 'off_period': 1, 'after_as_of': 1})
        after, meta, receipt = self.scan('2026-10-22')
        self.assertEqual(after, {current: 'registrant_conflict', independent: 'effective'})
        self.assertNotIn(later, meta)
        self.assertEqual(receipt['fund_identity_conflicts']['series:' + self.series][-1],
                         (later, 'cik:' + self.other, '2026-10-22'))

    def test_wrong_locator_is_not_legal_identity_evidence(self):
        current = self.write(1)
        bad = self.write(2, registrant=self.other, report='2026-06-30', filed='2026-10-22', bad_locator=True)
        independent = self.write(3, series='S000000111')
        before, _, _receipt = self.scan('2026-10-21')
        self.assertEqual(before[current], 'effective')
        after, _, receipt = self.scan('2026-10-22')
        self.assertEqual(after, {current: 'unverified_fund_identity_context', independent: 'effective'})
        self.assertFalse(receipt['fund_identity_conflicts'])
        self.assertEqual(receipt['rejected'][0]['accession'], bad)
        self.assertEqual(receipt['rejected'][0]['reporter_id'], 'series:' + self.series)
        self.assertEqual(receipt['rejected'][0]['portfolio'], '2026-06-30')

    def test_wrong_current_amendment_locator_holds_only_its_reporter(self):
        for lane in ('firm', 'fund'):
            with self.subTest(lane=lane):
                original = self.write(1, lane=lane)
                rejected = self.write(2, lane=lane, filed='2026-10-22', bad_locator=True, amendment=True)
                independent = self.write(3, lane=lane, registrant=self.other, series='S000000111')
                states, meta, receipt = self.scan('2026-10-22', lane)
                self.assertEqual(states, {original: 'unverified_revision_source', independent: 'effective'})
                self.assertNotIn(rejected, meta)
                self.assertEqual(receipt['rejected'][0]['accession'], rejected)
                self.assertIn('source locator', receipt['rejected'][0]['error'])


    def test_rejected_firm_manager_uses_accession_matched_legal_cik_only(self):
        original = self.write(1, lane='firm')
        independent = self.write(2, lane='firm', registrant=self.other)
        agent = self.write(3, lane='firm', registrant='0000910472')
        rejected = self.write(4, lane='firm', filed='2026-10-22', amendment=True,
                              overrides={'manager_cik': None})
        earlier, _, _ = self.scan('2026-10-21', 'firm')
        self.assertTrue(all(state == 'effective' for state in earlier.values()))
        states, metadata, receipt = self.scan('2026-10-22', 'firm')
        self.assertEqual(states, {original: 'unverified_revision_source', independent: 'effective',
                                  agent: 'effective'})
        self.assertNotIn(rejected, metadata)
        record, = receipt['rejected']
        self.assertIsNone(record['reporter_id'])
        self.assertEqual(record['quarantine_scope']['registrant_hints'], ['cik:' + self.own])
        self.assertEqual(receipt['rejected_revision_reporters'], ['cik:' + self.own])
        self.write(4, lane='firm', filed='2026-10-22', amendment=True,
                   overrides={'accepted_at': '2026-10-22T15:25:00'})
        states, _, receipt = self.scan('2026-10-22', 'firm')
        self.assertEqual(states[original], 'unverified_revision_source')
        self.assertEqual(states[independent], 'effective')
        self.assertIn('no timezone', receipt['rejected'][0]['error'])

    def test_rejected_firm_clock_scopes_conflicting_ciks_and_opaque_sources(self):
        original = self.write(1, lane='firm')
        conflict = self.write(2, lane='firm', registrant=self.other)
        independent = self.write(3, lane='firm', registrant='0000910472')
        future = self.write(4, lane='firm', filed='2026-10-23', report='bad', amendment=True)
        prior = self.write(5, lane='firm', report='2026-06-30', filed='bad', amendment=True,
                           overrides={'manager_cik': None})
        ambiguous = self.write(6, lane='firm', filed='bad', amendment=True,
                               overrides={'manager_cik': self.other})
        states, metadata, receipt = self.scan('2026-10-22', 'firm')
        self.assertEqual(states, {original: 'unverified_revision_source', conflict: 'unverified_revision_source',
                                  independent: 'effective'})
        self.assertEqual(set(metadata), {original, conflict, independent})
        self.assertEqual(receipt['coverage']['after_as_of'], 1)
        self.assertNotIn(future, [entry['accession'] for entry in receipt['rejected']])
        rejected = {entry['accession']: entry for entry in receipt['rejected']}
        self.assertEqual(rejected[prior]['portfolio'], '2026-06-30')
        self.assertNotIn('quarantine_scope', rejected[prior])
        self.assertEqual(set(rejected[ambiguous]['quarantine_scope']['affected_reporter_ids']),
                         {'cik:' + self.own, 'cik:' + self.other})

        opaque = self.write(7, lane='firm', filed='bad', amendment=True, bad_locator=True,
                            overrides={'manager_cik': None})
        states, metadata, receipt = self.scan('2026-10-22', 'firm')
        self.assertEqual(set(states.values()), {'unverified_revision_source'})
        self.assertNotIn(opaque, metadata)
        rejected = {entry['accession']: entry for entry in receipt['rejected']}
        self.assertTrue(rejected[opaque]['quarantine_scope']['unscoped'])

    def test_opaque_archive_members_hold_each_selected_domain(self):
        for lane in ('firm', 'fund'):
            original = self.write(1, lane=lane)
            independent = self.write(2, lane=lane, registrant=self.other, series='S000000222')
            corrupt = self.write(3, lane=lane, filed='2026-10-22', amendment=True)
            corrupt_file = self.root / (corrupt + '.json.gz')
            valid_bytes = corrupt_file.read_bytes()
            invalid_deflate = bytes.fromhex('1f8b08000000000000ff07' + '00' * 8)
            for damaged in (b'not gzip', invalid_deflate, gzip.compress(b'invalid json'),
                            gzip.compress(json.dumps({'accession': corrupt, 'form': 'bad'}).encode())):
                with self.subTest(lane=lane, damaged=damaged[:10]):
                    corrupt_file.write_bytes(damaged)
                    states, metadata, receipt = self.scan('2026-10-22', lane)
                    self.assertEqual(states, {original: 'unverified_revision_source',
                                              independent: 'unverified_revision_source'})
                    self.assertNotIn(corrupt, metadata)
                    self.assertEqual(receipt['rejected'][0]['quarantine_scope']['reason'],
                                     'invalid_archive_envelope')
            corrupt_file.write_bytes(valid_bytes)
            misnamed_file = self.root / '0000910472-26-000009.json.gz'
            corrupt_file.rename(misnamed_file)
            states, _, receipt = self.scan('2026-10-22', lane)
            self.assertEqual(set(states.values()), {'unverified_revision_source'})
            self.assertEqual(receipt['rejected'][0]['archive'], misnamed_file.name)
            misnamed_file.unlink()

    def test_sec_acceptance_date_uses_eastern_date_and_holds_impossible_chronology(self):
        original = self.write(1, lane='firm')
        independent = self.write(2, lane='firm', registrant=self.other)
        replacement = self.write(3, lane='firm', filed='2026-10-22', amendment=True,
                                 overrides={'accepted_at': '2026-10-23T00:30:00Z'})
        states, _, _ = self.scan('2026-10-22', 'firm')
        self.assertEqual(states, {original: 'superseded', independent: 'effective', replacement: 'effective'})
        for bad in ('2026-10-23T05:00:00Z', '2026-09-29T19:00:00-04:00'):
            with self.subTest(bad=bad):
                self.write(3, lane='firm', filed='2026-10-22', amendment=True, overrides={'accepted_at': bad})
                states, _, receipt = self.scan('2026-10-22', 'firm')
                self.assertEqual(states, {original: 'unverified_revision_source', independent: 'effective'})
                self.assertIn('acceptance date conflicts', receipt['rejected'][0]['error'])

    def test_rejected_fund_identity_holds_affected_series_without_lookahead(self):
        original = self.write(1)
        same_registrant = self.write(2, series='S000000111')
        other_registrant = self.write(3, registrant=self.other, series='S000000222')
        accession = self.write(4, amendment=True, filed='2026-10-22')
        states, _, _ = self.scan('2026-10-22')
        self.assertEqual(states, {original: 'superseded', same_registrant: 'effective',
                                  other_registrant: 'effective', accession: 'effective'})
        for invalid in ({'identity_registrant_cik': self.other}, {'fund_id': 'S000000111'}):
            with self.subTest(invalid=invalid):
                self.write(4, amendment=True, filed='2026-10-22', overrides=invalid)
                earlier, _, _ = self.scan('2026-10-21')
                self.assertTrue(all(state == 'effective' for state in earlier.values()))
                states, metadata, receipt = self.scan('2026-10-22')
                self.assertEqual(states, {original: 'unverified_revision_source', same_registrant: 'effective',
                                          other_registrant: 'effective'})
                self.assertNotIn(accession, metadata)
                record, = receipt['rejected']
                self.assertIsNone(record['reporter_id'])
                self.assertTrue(record['source_url'].endswith('/' + accession + '.txt'))
                self.assertEqual(record['quarantine_scope'], {
                    'registrant_hints': ['cik:' + self.own],
                    'series_hint': 'series:' + self.series,
                    'affected_reporter_ids': ['series:' + self.series],
                    'unscoped': False,
                })

    def test_rejected_fund_chronology_without_series_holds_only_registrant_scope(self):
        original = self.write(1)
        sibling = self.write(2, series='S000000111')
        independent = self.write(3, registrant=self.other, series='S000000222')
        accession = self.write(4, amendment=True, filed='malformed',
                               overrides={'series_id': None, 'fund_id': None, 'registrant_cik': None})
        states, metadata, receipt = self.scan('2026-10-22')
        self.assertEqual(states, {original: 'unverified_revision_source', sibling: 'unverified_revision_source',
                                  independent: 'effective'})
        self.assertNotIn(accession, metadata)
        self.assertEqual(receipt['rejected'][0]['quarantine_scope']['registrant_hints'], ['cik:' + self.own])
        self.write(4, amendment=True, filed='malformed', bad_locator=True,
                   overrides={'series_id': None, 'fund_id': None, 'registrant_cik': None})
        states, _, receipt = self.scan('2026-10-22')
        self.assertEqual(set(states.values()), {'unverified_revision_source'})
        self.assertTrue(receipt['rejected'][0]['quarantine_scope']['unscoped'])

    def test_partial_and_equal_count_baseline_gaps_hold_dependent_additions(self):
        literal = dict(cusip='037833100', issuer='Apple', shares='15.0', share_type='SH', value_usd='100.25')
        original = self.write(1, lane='firm', holdings=[literal, dict(literal, put_call='CALL'), literal])
        add = self.write(2, lane='firm', filed='2026-10-21', amendment=True)
        _pins, _states, metadata, _chains, _review, expected = read_archive(
            self.root, 'firm', self.period, date(2026, 10, 22)
        )
        self.assertEqual(expected[original][0], 2)
        chain = [(original, '2026-10-20', None, 'original'), (add, '2026-10-21', None, 'add')]
        states = resolve(chain)
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.execute('CREATE TABLE positions(accession, source_row, security_id, issuer_name, shares, '
                   'value_usd, reporter_name, report_period)')

        def row(ordinal, *, value='100.250', name='Firm', period='2026-09-30'):
            return (original, ordinal, 'cusip:037833100', 'Apple', '15.000', value, name, period)

        scenarios = (
            ([row(1)], 'source_position_mismatch'),
            ([row(1), row(2)], 'source_position_mismatch'),
            ([row(1), row(3, value='100.26')], 'source_position_mismatch'),
            ([row(1), row(3, name='Another firm')], 'reporter_display_mismatch'),
            ([row(1), row(3, period='2026-06-30')], 'position_period_mismatch'),
            ([row(1), row(3)], None),
        )
        for rows, reason in scenarios:
            with self.subTest(rows=rows):
                db.execute('DELETE FROM positions')
                db.executemany('INSERT INTO positions VALUES(?,?,?,?,?,?,?,?)', rows)
                _checked, gaps, mismatches = reconcile_position_signatures(db, expected, states, metadata)
                signature_mismatch = reason == 'source_position_mismatch'
                self.assertEqual(gaps, [original] if signature_mismatch else [])
                self.assertEqual(mismatches, {original: [reason]} if reason and not signature_mismatch else {})
                current = {original: (*metadata[original][:3], len(rows)), add: (*metadata[add][:3], 1)}
                reasons, counts = exclusion_plan(current, states, metadata, set(), {}, 0, [chain], gaps, mismatches)
                self.assertEqual(counts['dependency_only_rows'], int(reason is not None))
                self.assertEqual(reasons.get(original), {reason} if reason else None)
                self.assertEqual(reasons.get(add), {'incomplete_additive_baseline'} if reason else None)
