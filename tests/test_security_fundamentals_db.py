"""Source-backed checks for the isolated security fundamentals read model."""
import gzip
import json
import pathlib
import sys
import tempfile
import time
import math
import re
import unittest
import shutil
import sqlite3

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import security_fundamentals_db as sf


class FundamentalsDatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = sf.connect(pathlib.Path(self.temp.name) / 'fundamentals.sqlite')
        self.addCleanup(self.db.close)



    def test_reviewed_instant_share_holds_preserve_vintage_and_cover_date(self):
        fields = ('cik', 'metric', 'taxonomy', 'tag', 'unit', 'start_date',
                  'end_date', 'filed', 'accession', 'form', 'value')
        cik, cutoff = '0000356037', '2026-12-21'
        accession = '0001104659-26-139238'
        self.db.execute('INSERT INTO issuer VALUES (?,?,?,?,?)',
                        (cik, 'fixture', 'fixture:source', cutoff, 'fixture'))

        def insert(point):
            names = ','.join(fields) + ',frame,source_url'
            self.db.execute('INSERT INTO fact (' + names + ') VALUES (' +
                            ','.join('?' for _ in range(len(fields) + 2)) + ')',
                            tuple(point[k] for k in fields) + ('', 'fixture:source'))

        holds = {k: v for k, v in sf._REVIEWED_INSTANT_SCOPE_HOLDS.items()
                 if v == 'reviewed_share_precision_or_visibility'}
        self.assertEqual(len(holds), 2)
        for key, reason in holds.items():
            point = dict(zip(fields, key))
            insert(point)
            self.assertEqual(sf.reviewed_instant_scope_hold(point), reason)
            self.assertIsNone(sf.reviewed_instant_scope_hold(
                dict(point, accession='fixture-corrected')))
            self.assertIsNone(sf.reviewed_instant_scope_hold(
                dict(point, value=point['value'] + 1)))
        # The FY25 value is repeated in four earlier filings; same numeric
        # value does not make an older accession the selected current vintage.
        prior = dict(zip(fields, next(k for k in holds if k[6] == '2025-09-30')))
        for filed, acc in (
                ('2025-12-16', '0000356037-25-000065'),
                ('2026-02-12', '0000356037-26-000008'),
                ('2026-05-07', '0000356037-26-000027'),
                ('2026-08-14', '0000356037-26-000045')):
            insert(dict(prior, filed=filed, accession=acc,
                        form='10-K' if filed == '2025-12-16' else '10-Q'))
        cover = dict(prior, taxonomy='dei', tag='EntityCommonStockSharesOutstanding',
                     end_date='2026-12-16', value=10178645)
        insert(cover)
        before = sf.history(self.db, cik, 'shares_outstanding', 'instant',
                            '2026-12-20', period_end='2025-09-30')
        self.assertEqual(before[0]['accession'], '0000356037-26-000045')
        for end in ('2025-09-30', '2026-09-30'):
            ambiguous = set()
            self.assertEqual(sf.history(self.db, cik, 'shares_outstanding',
                                        'instant', cutoff, period_end=end,
                                        ambiguous=ambiguous), [])
            self.assertEqual(ambiguous, {end})
            self.assertEqual(self.db.execute(
                'SELECT count(*) FROM fact WHERE cik=? AND end_date=? AND accession=?',
                (cik, end, accession)).fetchone()[0], 1)
        ambiguous = set()
        rows = sf.history(self.db, cik, 'shares_outstanding', 'instant', cutoff,
                          ambiguous=ambiguous)
        self.assertEqual([(p['end_date'], p['value']) for p in rows],
                         [('2026-12-16', 10178645)])
        self.assertEqual(ambiguous, {'2025-09-30', '2026-09-30'})
        self.assertEqual(self.db.execute('SELECT count(*) FROM fact').fetchone()[0], 7)
        corrected = dict(prior, filed='2026-12-22', accession='fixture-corrected',
                         value=9906001)
        insert(corrected)
        self.assertEqual(sf.history(self.db, cik, 'shares_outstanding', 'instant',
                                    '2026-12-22', period_end='2025-09-30')[0]['value'],
                         9906001)


    def test_reviewed_duration_conflicts_block_selected_and_derived_not_raw(self):
        fields = ('cik', 'metric', 'taxonomy', 'tag', 'unit', 'start_date',
                  'end_date', 'filed', 'accession', 'form', 'value')
        holds = [dict(zip(fields, k)) for k in sf._REVIEWED_DURATION_SCOPE_HOLDS]
        self.assertEqual(len(holds), 3)

        def insert(p):
            self.db.execute('INSERT OR IGNORE INTO issuer VALUES (?,?,?,?,?)',
                            (p['cik'], 'fixture', 'fixture:source', p['filed'], 'fixture'))
            self.db.execute('INSERT INTO fact (' + ','.join(fields) + ',frame,source_url) VALUES (' +
                            ','.join('?' for _ in range(len(fields) + 2)) + ')',
                            tuple(p[k] for k in fields) + ('', 'fixture:source'))

        for p in holds:
            self.assertTrue(sf.reviewed_duration_scope_hold(p))
            self.assertFalse(sf.reviewed_duration_scope_hold(dict(p, value=p['value'] + 1)))
            self.assertFalse(sf.reviewed_duration_scope_hold(dict(p, accession='fixture-other')))
            insert(p)

        end, cutoff = '2026-09-30', '2026-11-12'
        q = next(p for p in holds if p['start_date'] == '2026-07-01')
        for start, stop, filed in (
                ('2025-10-01', '2025-12-31', '2026-02-01'),
                ('2026-01-01', '2026-03-31', '2026-05-01'),
                ('2026-04-01', '2026-06-30', '2026-08-01')):
            insert(dict(q, start_date=start, end_date=stop, filed=filed,
                        accession='fixture-' + filed, value=100))
        insert(dict(q, filed='2026-11-11', accession='fixture-earlier', value=-3498000))
        insert(dict(q, metric='revenue', tag='RevenueFromContractWithCustomerExcludingAssessedTax',
                    value=40000000))
        cik = q['cik']
        self.assertEqual(sf.history(self.db, cik, 'net_income', 'quarterly',
                                    '2026-11-11', period_end=end)[0]['value'], -3498000)
        ambiguous = set()
        self.assertEqual(sf.history(self.db, cik, 'net_income', 'quarterly', cutoff,
                                    period_end=end, ambiguous=ambiguous), [])
        self.assertEqual(ambiguous, {end})
        self.assertIsNotNone(sf.trailing_four_quarters(self.db, cik, 'net_income', end, '2026-11-11'))
        m = sf.metrics(self.db, cik, 'quarterly', cutoff, end)
        self.assertIsNone(m['observations']['net_income'])
        self.assertIsNone(m['derived']['net_margin'])
        self.assertIsNone(m['derived']['ttm_net_income'])
        insert(dict(q, filed='2026-11-13', accession='fixture-corrected', value=-3497000))
        self.assertEqual(sf.history(self.db, cik, 'net_income', 'quarterly',
                                    '2026-11-13', period_end=end)[0]['value'], -3497000)
        self.assertIsNotNone(sf.trailing_four_quarters(self.db, cik, 'net_income', end, '2026-11-13'))

        c = next(p for p in holds if p['metric'] == 'operating_cash_flow')
        cik = c['cik']
        insert(dict(c, end_date='2026-06-30', filed='2026-08-12',
                    accession='fixture-h1', value=1913000))
        insert(dict(c, filed='2026-11-11', accession='fixture-earlier', value=390000))
        self.assertEqual(sf.quarter_cash_flow(self.db, cik, c['metric'], end,
                                             '2026-11-11')['value'], -1523000)
        self.assertIsNone(sf.quarter_cash_flow(self.db, cik, c['metric'], end, cutoff))
        insert(dict(c, metric='capital_expenditure', tag='PaymentsToAcquirePropertyPlantAndEquipment',
                    start_date='2026-07-01', value=100000))
        m = sf.metrics(self.db, cik, 'quarterly', cutoff, end)
        self.assertIsNone(m['observations']['operating_cash_flow'])
        self.assertIsNone(m['derived']['free_cash_flow'])
        # The same held 9M fact cannot be consumed as Q4's prior leg.
        insert(dict(c, end_date='2026-12-31', filed='2027-02-01',
                    accession='fixture-fy', form='10-K', value=500000))
        self.assertIsNone(sf.quarter_cash_flow(self.db, cik, c['metric'],
                                              '2026-12-31', '2027-02-01'))
        insert(dict(c, filed='2026-11-13', accession='fixture-corrected', value=400000))
        self.assertEqual(sf.quarter_cash_flow(self.db, cik, c['metric'], end,
                                             '2026-11-13')['value'], -1513000)
        self.assertEqual(sf.quarter_cash_flow(self.db, cik, c['metric'],
                                             '2026-12-31', '2027-02-01')['value'], 100000)
        for p in holds:
            self.assertEqual(self.db.execute(
                'SELECT count(*) FROM fact WHERE ' + ' AND '.join(k + '=?' for k in fields),
                tuple(p[k] for k in fields)).fetchone()[0], 1)

    def test_reviewed_instant_original_cache_conflicts_fail_closed(self):
        fields = ('cik', 'metric', 'taxonomy', 'tag', 'unit', 'start_date',
                  'end_date', 'filed', 'accession', 'form', 'value')
        holds = {k: v for k, v in sf._REVIEWED_INSTANT_SCOPE_HOLDS.items()
                 if v == 'reviewed_original_cache_conflict'}
        self.assertEqual(len(holds), 4)
        self.assertEqual(len({k[0] for k in holds}), 3)

        def insert(point):
            names = ','.join(fields) + ',frame,source_url'
            self.db.execute('INSERT INTO fact (' + names + ') VALUES (' +
                            ','.join('?' for _ in range(len(fields) + 2)) + ')',
                            tuple(point[k] for k in fields) + ('', 'fixture:source'))

        for key, reason in holds.items():
            p = dict(zip(fields, key))
            cik, metric, end, filed = (p[n] for n in
                                       ('cik', 'metric', 'end_date', 'filed'))
            with self.subTest(cik=cik, metric=metric, end=end):
                self.db.execute('DELETE FROM fact')
                self.db.execute('INSERT OR IGNORE INTO issuer VALUES (?,?,?,?,?)',
                                (cik, 'fixture', 'fixture:source', filed, 'fixture'))
                earlier = dict(p, filed='2026-11-11', accession='fixture-earlier',
                               value=p['value'] + 1)
                insert(earlier)
                insert(p)
                companion = ('current_liabilities', 'LiabilitiesCurrent', 'cash_ratio'
                             ) if metric == 'cash_and_equivalents' else (
                             'liabilities', 'Liabilities', 'liabilities_to_assets')
                insert(dict(p, metric=companion[0], tag=companion[1], value=1000000))
                self.assertEqual(sf.reviewed_instant_scope_hold(p), reason)
                self.assertIsNone(sf.reviewed_instant_scope_hold(
                    dict(p, accession='fixture-corrected')))
                self.assertIsNone(sf.reviewed_instant_scope_hold(
                    dict(p, value=p['value'] + 1)))
                self.assertEqual(sf.history(self.db, cik, metric, 'instant',
                                            '2026-11-11', period_end=end)[0]['value'],
                                 earlier['value'])
                ambiguous = set()
                self.assertEqual(sf.history(self.db, cik, metric, 'instant',
                                            filed, period_end=end,
                                            ambiguous=ambiguous), [])
                self.assertEqual(ambiguous, {end})
                view = sf.normalized_statements(self.db, cik, 'quarterly', filed, end)
                row = next(x for x in view['statements']['balance_sheet']
                           if x['metric'] == metric)
                self.assertEqual(row['status'], 'unavailable')
                self.assertIsNone(row['observation'])
                self.assertIsNone(sf.metrics(self.db, cik, 'quarterly', filed, end,
                                             normalized_view=view)['derived'][companion[2]])
                self.assertEqual(self.db.execute(
                    'SELECT count(*) FROM fact WHERE cik=? AND metric=?', (cik, metric)
                ).fetchone()[0], 2)
                corrected = dict(p, filed='2026-11-13', accession='fixture-corrected',
                                 value=p['value'] + 2)
                insert(corrected)
                self.assertEqual(sf.history(self.db, cik, metric, 'instant',
                                            '2026-11-13', period_end=end)[0]['value'],
                                 corrected['value'])

    def test_reviewed_annual_scope_holds_preserve_source_and_block_fallback(self):
        """Exact incumbent exceptions, as-of behavior and dependent nulls."""
        import datetime as dt
        fields = ('cik', 'metric', 'taxonomy', 'tag', 'unit', 'start_date',
                  'end_date', 'filed', 'accession', 'form', 'value')
        holds = sf._REVIEWED_ANNUAL_SCOPE_HOLDS
        self.assertEqual(len(holds), 15)
        self.assertEqual(sum(k[1] == 'net_income' for k in holds), 10)

        def insert(point):
            names = ','.join(fields) + ',frame,source_url'
            self.db.execute('INSERT INTO fact (' + names + ') VALUES (' +
                            ','.join('?' for _ in range(len(fields) + 2)) + ')',
                            tuple(point[k] for k in fields) + ('', 'fixture:source'))

        for key, reason in holds.items():
            p = dict(zip(fields, key))
            cik, metric, end, filed = (p[n] for n in
                                       ('cik', 'metric', 'end_date', 'filed'))
            with self.subTest(cik=cik, metric=metric, end=end):
                self.db.execute('DELETE FROM fact')
                self.db.execute('INSERT OR IGNORE INTO issuer VALUES (?,?,?,?,?)',
                                (cik, 'fixture', 'fixture:source', filed, 'fixture'))
                previous = (dt.date.fromisoformat(filed) - dt.timedelta(days=1)).isoformat()
                earlier = dict(p, filed=previous, accession='fixture-earlier',
                               form='10-K', value=p['value'] + 1)
                insert(earlier)
                insert(p)
                # Add matching period revenue or CFO so the dependent ratio/FCF
                # would be available if the held observation leaked through.
                other = dict(p, metric='revenue' if metric == 'net_income'
                             else 'operating_cash_flow',
                             tag='RevenueFromContractWithCustomerExcludingAssessedTax'
                             if metric == 'net_income'
                             else 'NetCashProvidedByUsedInOperatingActivities',
                             value=1000000000, form='10-K',
                             accession='fixture-other')
                insert(other)
                self.assertEqual(sf.reviewed_annual_scope_hold(p), reason)
                self.assertIsNone(sf.reviewed_annual_scope_hold(dict(p, value=p['value'] + 1)))
                self.assertIsNone(sf.reviewed_annual_scope_hold(dict(p, accession='unreviewed')))
                self.assertIsNone(sf.reviewed_annual_scope_hold(dict(p, cik='0001045810')))
                self.assertEqual(sf.history(self.db, cik, metric, 'annual', previous,
                                            period_end=end)[0]['value'], earlier['value'])
                ambiguous = set()
                self.assertEqual(sf.history(self.db, cik, metric, 'annual', filed,
                                            period_end=end, ambiguous=ambiguous), [])
                self.assertEqual(ambiguous, {end})
                view = sf.normalized_statements(self.db, cik, 'annual', filed, end)
                row = next(row for table in view['statements'].values()
                           for row in table if row['metric'] == metric)
                self.assertIsNone(row['observation'])
                self.assertEqual(row['status'], 'unavailable')
                summary = sf.metrics(self.db, cik, 'annual', filed, end)
                self.assertIsNone(summary['facts'][metric])
                self.assertIsNone(summary['observations'][metric])
                self.assertIsNone(summary['derived']['net_margin' if metric == 'net_income'
                                                     else 'free_cash_flow'])
                if metric == 'capital_expenditure':
                    history = sf.cash_flow_history(self.db, cik, metric, 'annual', filed)
                    self.assertIsNone(next(row for row in history
                                           if row['end_date'] == end)['observation'])
                self.assertEqual(self.db.execute('SELECT count(*) FROM fact').fetchone()[0], 3)
                self.assertEqual(self.db.execute(
                    'SELECT value FROM fact WHERE cik=? AND metric=? AND accession=?',
                    (cik, metric, p['accession'])).fetchone()[0], p['value'])

    def test_reviewed_annual_cash_flow_rows(self):
        import datetime as dt
        source = ROOT / 'CapitalSignal/data/fundamentals'
        expected = {
            '0001045810': (102718, -52228, -48474, None, 2843),
            '0000320193': (145097, -17280, -127446, 9041, 13423),
            '0001418135': (1991, -573, -999, 486, None),
            '0000064040': (5651, -704, -4930, 195, None),
        }
        names = ('operating_cash_flow','investing_cash_flow','financing_cash_flow',
                 'capital_expenditure','depreciation_amortization')
        for cik, amounts in expected.items():
            sf.ingest(self.db, source/'companyfacts'/(cik+'.json.gz'),
                      source/'filed_statements'/(cik+'.json'))
            report = next(r for r in sf.statements(self.db,cik,'annual')
                          if r['statement']=='cash_flow')
            end, filed, acc = report['period_end'], report['filed'], report['accession']
            values = sf.filed_annual_cash_observations(self.db,cik,end,filed)
            for metric, amount in zip(names, amounts):
                if amount is None:
                    self.assertNotIn(metric, values)
                else:
                    self.assertEqual(values[metric]['value'], amount*1000000, (cik,metric))
                    self.assertEqual(values[metric]['inputs'][0]['accession'],acc)
                    self.assertEqual(values[metric]['inputs'][0]['source_url'],report['source_url'])
            # Simulate missing extraction concepts without removing duration anchors.
            self.db.execute("DELETE FROM fact WHERE cik=? AND end_date=? AND metric IN "
                            "('investing_cash_flow','financing_cash_flow','capital_expenditure')",
                            (cik,end))
            view = sf.normalized_statements(self.db,cik,'annual',filed,end)
            normalized = {r['metric']:r['observation'] for r in view['statements']['cash_flow']}
            for metric in ('investing_cash_flow','financing_cash_flow'):
                self.assertEqual(normalized[metric]['method'],'filed_annual_cash_flow_row')
                self.assertEqual(normalized[metric]['value'],values[metric]['value'])
            if amounts[3] is not None:
                self.assertEqual(normalized['capital_expenditure']['value'],amounts[3]*1000000)
                history = sf.cash_flow_history(self.db,cik,'capital_expenditure','annual',filed,8)
                point = next(p for p in history if p['end_date']==end)
                self.assertEqual(point['observation'],normalized['capital_expenditure'])
            self.assertEqual(sf.filed_annual_cash_observations(self.db,cik,end,
                (dt.date.fromisoformat(filed)-dt.timedelta(days=1)).isoformat()),{})
            rows = report['rows']
            rows[0][1]['text'] = '9 Months Ended'
            self.db.execute("UPDATE filed_statement SET rows_json=? WHERE cik=? AND accession=? AND statement='cash_flow'",
                            (json.dumps(rows),cik,acc))
            self.assertEqual(sf.filed_annual_cash_observations(self.db,cik,end,filed),{})
        print('FUNDAMENTALS_ANNUAL_CASH_ROW_EVIDENCE '+json.dumps({
            'reviewed_annual_tables':4,'scope':'retained originals, not new acquisition'}),flush=True)

    def test_reviewed_annual_distribution_rows(self):
        source = ROOT / 'CapitalSignal/data/fundamentals'
        expected = {
            '0001045810': (974, None),
            '0000320193': (None, 86390),
            '0001418135': (1250, None),
            '0000064040': (1170, 5001),
        }
        for cik, amounts in expected.items():
            sf.ingest(self.db, source/'companyfacts'/(cik+'.json.gz'),
                      source/'filed_statements'/(cik+'.json'))
            report = next(r for r in sf.statements(self.db,cik,'annual')
                          if r['statement']=='cash_flow')
            end, filed, acc = report['period_end'], report['filed'], report['accession']
            rows = sf.filed_annual_cash_observations(self.db,cik,end,filed)
            self.db.execute("DELETE FROM fact WHERE cik=? AND end_date=? AND metric IN "
                            "('dividends_paid','share_repurchases')", (cik,end))
            view = sf.normalized_statements(self.db,cik,'annual',filed,end)
            normalized = {r['metric']:r['observation'] for r in view['statements']['cash_flow']}
            for metric, amount in zip(('dividends_paid','share_repurchases'),amounts):
                if amount is None:
                    self.assertNotIn(metric,rows)
                    self.assertIsNone(normalized[metric])
                    continue
                self.assertEqual(rows[metric]['value'],amount*1000000,(cik,metric))
                self.assertEqual(normalized[metric],rows[metric])
                item = rows[metric]['inputs'][0]
                self.assertEqual(item['source_url'],report['source_url'])
                self.assertEqual(item['accession'],acc)
                self.assertEqual(item['unit'],'USD')
                self.assertEqual(item['reported_value']*item['sign_multiplier']*1000000,
                                 amount*1000000)
                # Reversed sign must not be converted to an unconditional abs().
                mutated = json.loads(json.dumps(report['rows']))
                row = next(r for r in mutated if r and r[0]['text']==item['tag'])
                raw = row[1]['text'].strip()
                row[1]['text'] = raw[1:-1] if raw.startswith('(') else '('+raw+')'
                self.db.execute("UPDATE filed_statement SET rows_json=? WHERE cik=? "
                                "AND accession=? AND statement='cash_flow'",
                                (json.dumps(mutated),cik,acc))
                self.assertNotIn(metric,sf.filed_annual_cash_observations(self.db,cik,end,filed))
                self.db.execute("UPDATE filed_statement SET rows_json=? WHERE cik=? "
                                "AND accession=? AND statement='cash_flow'",
                                (json.dumps(report['rows']),cik,acc))
        print('FUNDAMENTALS_DISTRIBUTION_ROW_EVIDENCE '+json.dumps({
            'reviewed_rows':5,'issuer_denominator':4,
            'scope':'retained annual originals; not new acquisition'}),flush=True)

    def test_reviewed_income_rows_discrete_and_consolidated(self):
        import datetime as dt
        source = ROOT / 'CapitalSignal/data/fundamentals'
        expected = {
            '0001045810': {'annual': ('gross_profit',153463000000), 'quarterly': ('gross_profit',86676000000)},
            '0000320193': {'annual': ('cost_of_revenue',245232000000), 'quarterly': ('cost_of_revenue',54647000000)},
            '0001418135': {'annual': ('gross_profit',8999000000), 'quarterly': ('gross_profit',3525000000)},
            '0000064040': {'annual': ('selling_general_administrative',3417000000), 'quarterly': ('selling_general_administrative',660000000)},
        }
        actual_anchors = 0
        for cik, periods in expected.items():
            sf.ingest(self.db, source/'companyfacts'/(cik+'.json.gz'),
                      source/'filed_statements'/(cik+'.json'))
            for frequency,(metric,value) in periods.items():
                report = next(r for r in sf.statements(self.db,cik,frequency)
                              if r['statement']=='income_statement')
                end, filed, acc = report['period_end'], report['filed'], report['accession']
                observed = sf.filed_income_observations(self.db,cik,frequency,end,filed)
                if observed:
                    actual_anchors += 1
                    self.assertEqual(observed[metric]['value'],value)
                    self.assertEqual(observed[metric]['inputs'][0]['duration_basis']['accession'],acc)
                    self.db.execute('DELETE FROM fact WHERE cik=? AND metric=? AND end_date=?',
                                    (cik,metric,end))
                    normalized = sf.normalized_statements(self.db,cik,frequency,filed,end)
                    row = next(r for r in normalized['statements']['income_statement'] if r['metric']==metric)
                    self.assertEqual(row['observation']['method'],'filed_income_statement_row')
                    self.assertEqual(row['observation']['value'],value)
                    if cik=='0000064040' and frequency=='quarterly':
                        self.assertNotIn('income_tax_expense',observed)
                self.assertEqual(sf.filed_income_observations(self.db,cik,frequency,end,
                    (dt.date.fromisoformat(filed)-dt.timedelta(days=1)).isoformat()),{})
                rows = report['rows']
                rows[0][1]['text'] = '9 Months Ended'
                self.db.execute('UPDATE filed_statement SET rows_json=? WHERE cik=? AND accession=? AND statement=?',
                                (json.dumps(rows),cik,acc,'income_statement'))
                self.assertEqual(sf.filed_income_observations(self.db,cik,frequency,end,filed),{})
        print('FUNDAMENTALS_INCOME_ROW_EVIDENCE '+json.dumps({
            'actual_duration_anchored_tables':actual_anchors,'original_table_denominator':8,
            'scope':'retained filed tables, not new acquisition'}),flush=True)
        self.assertGreater(actual_anchors,0)

    def test_filed_per_share_and_weighted_share_units(self):
        source = ROOT / 'CapitalSignal/data/fundamentals'
        expected = {
            '0001045810': {'annual': (4.93, 4.90, 24514000000), 'quarterly': (2.71, 2.70, 24186000000)},
            '0000320193': {'annual': (9.01, 8.98, 14720306000), 'quarterly': (2.03, 2.02, 14714676000)},
            '0001418135': {'annual': (1.53, 1.53, 1362800000), 'quarterly': (0.60, 0.59, 1366100000)},
            '0000064040': {'annual': (14.67, 14.66, 305100000), 'quarterly': (4.25, 4.25, 291600000)},
        }
        names = ('eps_basic', 'eps_diluted', 'weighted_average_diluted_shares')
        units = ('USD/shares', 'USD/shares', 'shares')
        tested = 0
        for cik, frequencies in expected.items():
            sf.ingest(self.db, source/'companyfacts'/(cik+'.json.gz'),
                      source/'filed_statements'/(cik+'.json'))
            for frequency, amounts in frequencies.items():
                report = next(r for r in sf.statements(self.db, cik, frequency)
                              if r['statement'] == 'income_statement')
                end, filed, acc = report['period_end'], report['filed'], report['accession']
                observations = sf.filed_income_observations(self.db, cik, frequency, end, filed)
                if not observations:
                    # No duration anchor: do not synthesize one or report coverage.
                    continue
                tested += 1
                for metric, amount, unit in zip(names, amounts, units):
                    value = observations[metric]
                    self.assertEqual(value['value'], amount, (cik, frequency, metric))
                    self.assertEqual(value['unit'], unit)
                    self.assertEqual(value['inputs'][0]['accession'], acc)
                    self.assertEqual(value['inputs'][0]['source_url'], report['source_url'])
                    self.db.execute('DELETE FROM fact WHERE cik=? AND metric=? AND end_date=?',
                                    (cik, metric, end))
                view = sf.normalized_statements(self.db, cik, frequency, filed, end)
                normalized = {r['metric']: r['observation'] for r in view['statements']['income_statement']}
                for metric in names:
                    self.assertEqual(normalized[metric], observations[metric])
                # Missing section label must never turn actual shares into weighted shares.
                rows = report['rows']
                section = observations[names[2]]['inputs'][0]['reported_section']
                next(row for row in rows if row[0]['text'].strip().lower() == section)[0]['text'] = 'Actual shares outstanding:'
                self.db.execute('UPDATE filed_statement SET rows_json=? WHERE cik=? AND accession=? AND statement=?',
                                (json.dumps(rows), cik, acc, 'income_statement'))
                bad = sf.filed_income_observations(self.db, cik, frequency, end, filed)
                self.assertNotIn(names[2], bad)
                self.assertEqual(bad['eps_basic']['value'], amounts[0])
        self.assertGreater(tested, 0)
        print('FUNDAMENTALS_PER_SHARE_ROW_EVIDENCE '+json.dumps({
            'duration_anchored_tables': tested, 'original_table_denominator': 8,
            'scope': 'retained original tables; EPS and weighted shares, not current shares'}), flush=True)

    def test_real_pilot_filing_statements_and_replay(self):
        source = ROOT / 'CapitalSignal/data/fundamentals'
        # Pinned SEC caches and original filing tables, including the KDP test case.
        for cik in ('0001045810', '0000320193', '0001418135', '0000064040'):
            cache = source / 'companyfacts' / (cik + '.json.gz')
            statement = source / 'filed_statements' / (cik + '.json')
            if not cache.is_file() or not statement.is_file():
                self.fail(f'Pinned pilot source files unavailable: {cik}')
            first = sf.ingest(self.db, cache, statement)
            self.assertGreater(first['facts'], 0)
            self.assertEqual(first['statements'], 6)
            self.assertFalse(sf.ingest(self.db, cache, statement)['changed'])
            self.assertEqual(len(sf.statements(self.db, cik, 'annual')), 3)
            revenue = sf.history(self.db, cik, 'revenue')
            self.assertTrue(revenue)
            self.assertEqual(revenue[0]['unit'], 'USD')
            self.assertTrue(revenue[0]['accession'])
            self.assertIn('net_margin', sf.metrics(self.db, cik)['derived'])
            for frequency in ('annual', 'quarterly'):
                normalized = sf.normalized_statements(self.db, cik, frequency)
                self.assertEqual(set(normalized['statements']), set(sf.NORMALIZED_CATALOG))
                self.assertGreater(normalized['coverage']['available'], 0)
                self.assertEqual(normalized['coverage']['catalog_metrics'], sum(map(len, sf.NORMALIZED_CATALOG.values())))
                for table in normalized['statements'].values():
                    for row in table:
                        if row['status'] == 'available':
                            observation = row['observation']
                            self.assertEqual(observation['end_date'], normalized['period_end'])
                            self.assertTrue(all(p['accession'] and p['source_url'] for p in observation['inputs']))
        for ticker, cik in (('NVDA', '0001045810'), ('AAPL', '0000320193'),
                            ('KDP', '0001418135'), ('SPGI', '0000064040')):
            results = sf.search(self.db, ticker.lower())['results']
            self.assertEqual([r['cik'] for r in results], [cik])
            self.assertEqual(results[0]['ticker'], ticker)
            self.assertTrue(results[0]['ticker_observed_at'])
            self.assertEqual(sf.search(self.db, str(int(cik)))['results'][0]['cik'], cik)
        self.assertEqual(sf.search(self.db, '%')['results'], [])
        with self.assertRaises(ValueError):
            sf.search(self.db, '')
        with self.assertRaises(ValueError):
            sf.search(self.db, 'N', 101)
        self.assertEqual(self.db.execute('select count(*) from ticker_observation').fetchone()[0], 4)
        self.assertEqual(self.db.execute('select count(*) from issuer').fetchone()[0], 4)
        self.assertEqual(self.db.execute('select count(*) from filed_statement').fetchone()[0], 24)



    def test_filed_balance_sheet_pilot_layouts(self):
        source = ROOT / 'CapitalSignal/data/fundamentals'
        expected = {
            ('0001045810', 'annual'): (125605, 32163),
            ('0001045810', 'quarterly'): (221994, 54361),
            ('0000320193', 'annual'): (173857, 169915),
            ('0000320193', 'quarterly'): (149818, 149326),
            ('0001418135', 'annual'): (5266, 8290),
            ('0001418135', 'quarterly'): (9614, 18551),
            ('0000064040', 'annual'): (6296, 7637),
            ('0000064040', 'quarterly'): (6416, 8718),
        }
        for cik in sorted({key[0] for key in expected}):
            sf.ingest(self.db, source / 'companyfacts' / (cik + '.json.gz'),
                      source / 'filed_statements' / (cik + '.json'))
        for (cik, frequency), amounts in expected.items():
            report = next(r for r in sf.statements(self.db, cik, frequency)
                          if r['statement'] == 'balance_sheet')
            end, asof = report['period_end'], report['filed']
            values = sf.filed_balance_observations(self.db, cik, frequency, end, asof)
            for metric, amount in zip(('current_assets', 'current_liabilities'), amounts):
                self.assertEqual(values[metric]['value'], amount * 1000000, (cik, frequency, metric))
                self.assertEqual(values[metric]['inputs'][0]['source_url'], report['source_url'])
                self.assertEqual(values[metric]['inputs'][0]['taxonomy'], 'filed_table')
            # Simulate the old extraction catalog lacking these concepts.
            with self.db:
                self.db.execute("DELETE FROM fact WHERE cik=? AND end_date=? "
                                "AND metric IN ('current_assets','current_liabilities')", (cik, end))
            normalized = sf.normalized_statements(self.db, cik, frequency, asof, end)
            balance = {row['metric']: row['observation'] for row in normalized['statements']['balance_sheet']}
            self.assertEqual(balance['current_assets']['method'], 'filed_balance_sheet_row')
            self.assertEqual(balance['current_assets']['value'], amounts[0] * 1000000)
            self.assertEqual(balance['current_liabilities']['value'], amounts[1] * 1000000)
            before = (sf.dt.date.fromisoformat(asof) - sf.dt.timedelta(days=1)).isoformat()
            self.assertEqual(sf.filed_balance_observations(self.db, cik, frequency, end, before), {})
        cik = '0001045810'
        report = next(r for r in sf.statements(self.db, cik, 'quarterly') if r['statement'] == 'balance_sheet')
        end, asof = report['period_end'], report['filed']
        summary = sf.metrics(self.db, cik, 'quarterly', asof)
        self.assertIsNone(summary['facts']['current_assets'])
        self.assertAlmostEqual(summary['derived']['current_ratio']['value'], 221994 / 54361)
        rows = report['rows']
        rows[0][1]['text'], rows[0][2]['text'] = rows[0][2]['text'], rows[0][1]['text']
        with self.db:
            self.db.execute("UPDATE filed_statement SET rows_json=? WHERE cik=? AND accession=? AND statement='balance_sheet'",
                            (json.dumps(rows), cik, report['accession']))
        self.assertEqual(sf.filed_balance_observations(self.db, cik, 'quarterly', end, asof), {})

    def test_reviewed_spgi_original_filing_cash_flow_bridge(self):
        cik = '0000064040'
        source = ROOT / 'CapitalSignal/data/fundamentals'
        sf.ingest(self.db, source / 'companyfacts' / (cik + '.json.gz'),
                  source / 'filed_statements' / (cik + '.json'))
        expected = {'operating_cash_flow': 1556000000, 'investing_cash_flow': 73000000,
                    'financing_cash_flow': -3325000000}
        for metric, value in expected.items():
            result = sf.reviewed_spgi_cash_flow(self.db, cik, metric, '2026-09-30', '2026-10-28')
            self.assertIsNotNone(result, metric)
            self.assertEqual(result['value'], value)
            self.assertEqual(result['method'], 'reviewed_filed_scope_difference')
            self.assertEqual([p['scope'] for p in result['inputs']], ['continuing', 'discontinued', 'consolidated'])
            self.assertTrue(all(p['taxonomy'] == 'filed_table' and p['source_url'].startswith(
                'https://www.sec.gov/Archives/edgar/data/64040/') for p in result['inputs']))
            self.assertIsNone(sf.reviewed_spgi_cash_flow(self.db, cik, metric, '2026-09-30', '2026-10-27'))
        view = sf.normalized_statements(self.db, cik, 'quarterly', '2026-10-28', '2026-09-30')
        actual = {row['metric']: row['observation'] for row in view['statements']['cash_flow']}
        for metric, value in expected.items():
            self.assertEqual(actual[metric]['value'], value)
        # A later amendment invalidates this exact reviewed bridge.
        with self.db:
            self.db.execute("INSERT INTO filed_statement SELECT cik,period_type,statement,"
                "'0000064040-26-999999','10-Q/A',period_end,'2026-11-01',title,source_url,rows_json "
                "FROM filed_statement WHERE cik=? AND statement='cash_flow' AND period_end='2026-09-30'", (cik,))
        self.assertIsNone(sf.reviewed_spgi_cash_flow(self.db, cik, 'operating_cash_flow', '2026-09-30', '2026-11-01'))
        self.assertIsNotNone(sf.reviewed_spgi_cash_flow(self.db, cik, 'operating_cash_flow', '2026-09-30', '2026-10-28'))
        # A mutated cached row cannot be silently treated as reviewed.
        with self.db:
            self.db.execute("UPDATE filed_statement SET rows_json=replace(rows_json,'3,661','3,662') "
                            "WHERE cik=? AND accession='0000064040-26-000058' AND statement='cash_flow'", (cik,))
        self.assertIsNone(sf.reviewed_spgi_cash_flow(self.db, cik, 'operating_cash_flow', '2026-09-30', '2026-10-28'))

    def test_normalized_cache_only_period_selection(self):
        cik = '0000320193'
        source = ROOT / 'CapitalSignal/data/fundamentals'
        sf.ingest(self.db, source / 'companyfacts' / (cik + '.json.gz'))
        self.assertEqual(sf.statements(self.db, cik), [])
        for frequency in ('annual', 'quarterly'):
            for asof in ('2024-03-01', '2026-12-19'):
                result = sf.normalized_statements(self.db, cik, frequency, asof)
                self.assertEqual(result['period_selection_basis'], 'reported_duration_fact_period')
                self.assertLessEqual(result['period_end'], asof)
                self.assertGreater(result['coverage']['available'], 0)
                for table in result['statements'].values():
                    for row in table:
                        observation = row['observation']
                        if observation is not None:
                            self.assertEqual(observation['end_date'], result['period_end'])
                            self.assertTrue(all(p['filed'] <= asof and p['accession']
                                                for p in observation['inputs']))
                explicit = sf.normalized_statements(self.db, cik, frequency, asof,
                                                    result['period_end'])
                self.assertEqual(explicit['period_selection_basis'], 'explicit_period_end')
                self.assertEqual(explicit['statements'], result['statements'])
        missing = sf.normalized_statements(self.db, cik, 'annual', '1900-01-01')
        self.assertIsNone(missing['period_end'])
        self.assertEqual(missing['period_selection_basis'], 'unavailable')
        self.assertEqual(missing['coverage']['available'], 0)
        sf.ingest(self.db, source / 'companyfacts' / (cik + '.json.gz'),
                  source / 'filed_statements' / (cik + '.json'))
        combined = sf.normalized_statements(self.db, cik)
        filed_end = max(row['period_end'] for row in sf.statements(self.db, cik))
        self.assertGreaterEqual(combined['period_end'], filed_end)
        self.assertEqual(combined['period_selection_basis'],
                         'filed_statement_period' if combined['period_end'] == filed_end
                         else 'reported_duration_fact_period')


    def test_snapshot_publication_replay_and_failed_refresh(self):
        root = pathlib.Path(self.temp.name)
        source = root / 'source'
        for name in ('companyfacts', 'filed_statements'):
            (source / name).mkdir(parents=True)
        fixture = ROOT / 'CapitalSignal/data/fundamentals'
        cik = '0001045810'
        cache = source / 'companyfacts' / (cik + '.json.gz')
        filed = source / 'filed_statements' / (cik + '.json')
        shutil.copyfile(fixture / 'companyfacts' / cache.name, cache)
        shutil.copyfile(fixture / 'filed_statements' / filed.name, filed)
        dest = root / 'snapshots'
        first = sf.publish_snapshot(source, dest, 'fixture-1')
        self.assertTrue(first['published'])
        self.assertEqual(first['counts']['issuers'], 1)
        self.assertEqual(first['counts']['stored_statements'], 6)
        pointer = dest / 'current.json'
        initial = pointer.read_bytes()
        self.assertEqual(sf.file_sha256(dest / first['database']), first['sha256'])
        replay = sf.publish_snapshot(source, dest, 'fixture-1')
        self.assertFalse(replay['published'])
        self.assertEqual(replay['refresh']['changed'], 0)
        self.assertEqual(pointer.read_bytes(), initial)
        # A corrupt cache cannot replace the last good snapshot.
        original = cache.read_bytes()
        cache.write_bytes(b'corrupt gzip')
        with self.assertRaises(OSError):
            sf.publish_snapshot(source, dest, 'bad')
        self.assertEqual(pointer.read_bytes(), initial)
        cache.write_bytes(original)
        # Incrementally add a second real issuer, retaining the prior generation.
        second_cik = '0000320193'
        for kind, suffix in (('companyfacts', '.json.gz'), ('filed_statements', '.json')):
            name = second_cik + suffix
            shutil.copyfile(fixture / kind / name, source / kind / name)
        second = sf.publish_snapshot(source, dest, 'fixture-2')
        self.assertTrue(second['published'])
        self.assertEqual(second['refresh']['changed'], 1)
        self.assertEqual(second['counts']['issuers'], 2)
        self.assertEqual(second['previous_database'], first['database'])
        self.assertEqual(sf.file_sha256(dest / first['database']), first['sha256'])
        prior = sqlite3.connect((dest / first['database']).resolve().as_uri() + '?mode=ro', uri=True)
        try:
            self.assertEqual(prior.execute('SELECT count(*) FROM issuer').fetchone()[0], 1)
        finally:
            prior.close()
        current = pointer.read_bytes()
        cache.unlink()
        with self.assertRaisesRegex(ValueError, 'lost previously covered issuers'):
            sf.publish_snapshot(source, dest, 'incomplete')
        self.assertEqual(pointer.read_bytes(), current)


    def test_normalization_upgrade_preserves_generation_manifest(self):
        from unittest.mock import patch
        root = pathlib.Path(self.temp.name)
        source = root / 'contract-source'
        (source / 'companyfacts').mkdir(parents=True)
        cik = '0000320193'
        fixture = ROOT / 'CapitalSignal/data/fundamentals/companyfacts'
        shutil.copyfile(fixture / (cik + '.json.gz'),
                        source / 'companyfacts' / (cik + '.json.gz'))
        destination = root / 'contract-snapshots'
        first = sf.publish_snapshot(source, destination, 'pinned-revision-1')
        prior_path = destination / (first['database'] + '.json')
        prior_bytes = prior_path.read_bytes()
        prior_db = destination / first['database']
        self.assertFalse(sf.publish_snapshot(source, destination, 'unchanged-revision')['published'])
        with patch.object(sf, 'NORMALIZATION_VERSION', 'test-next-contract'):
            second = sf.publish_snapshot(source, destination, 'pinned-revision-2')
            self.assertTrue(second['published'])
            self.assertEqual(second['refresh']['changed'], 0)
            self.assertNotEqual(first['sha256'], second['sha256'])
            self.assertEqual(second['previous_database'], first['database'])
            self.assertEqual(prior_path.read_bytes(), prior_bytes)
            self.assertEqual(sf.file_sha256(prior_db), first['sha256'])
            with sqlite3.connect(destination / second['database']) as db:
                self.assertEqual(db.execute('SELECT normalization_version,source_revision '
                                            'FROM snapshot_contract').fetchone(),
                                 ('test-next-contract', 'pinned-revision-2'))
            self.assertFalse(sf.publish_snapshot(source, destination, 'unchanged-revision')['published'])
        self.assertEqual(json.loads(prior_bytes)['normalization_version'], sf.NORMALIZATION_VERSION)


    def test_original_filing_history_survives_incremental_refresh(self):
        # Synthetic subsequent filings exercise retention, not claimed SEC data.
        root = pathlib.Path(self.temp.name)
        source = root / 'filed-history-source'
        (source / 'companyfacts').mkdir(parents=True)
        (source / 'filed_statements').mkdir()
        cik = '0000320193'
        fixture = ROOT / 'CapitalSignal/data/fundamentals'
        cache = source / 'companyfacts' / (cik + '.json.gz')
        filed = source / 'filed_statements' / (cik + '.json')
        shutil.copyfile(fixture / 'companyfacts' / cache.name, cache)
        shutil.copyfile(fixture / 'filed_statements' / filed.name, filed)
        original = json.loads(filed.read_text())
        annual = original['periods']['annual']
        # Use a controlled earlier and later filing date, leaving table content
        # as a fixture. The first snapshot must remain independently readable.
        annual.update(accession='fixture-old', period_end='2024-12-31', filed='2025-02-01')
        filed.write_text(json.dumps(original))
        dest = root / 'filed-history-snapshots'
        first = sf.publish_snapshot(source, dest, 'old')
        annual.update(accession='fixture-new', period_end='2025-12-31', filed='2026-02-01')
        filed.write_text(json.dumps(original))
        second = sf.publish_snapshot(source, dest, 'new')
        self.assertEqual(second['counts']['stored_statements'], first['counts']['stored_statements'] + 3)
        self.assertFalse(sf.publish_snapshot(source, dest, 'new')['published'])
        # An amendment containing only one table cannot borrow two older
        # tables and pretend that the three came from the same filing.
        annual.update(accession='fixture-amended', filed='2026-03-01')
        name = next(iter(annual['statements']))
        annual['statements'] = {name: annual['statements'][name]}
        filed.write_text(json.dumps(original))
        third = sf.publish_snapshot(source, dest, 'amended')
        self.assertEqual(third['counts']['stored_statements'], second['counts']['stored_statements'] + 1)
        from security_fundamentals_api import create_app
        from urllib.parse import urlencode
        app = create_app(dest)
        def query(asof, period_end=None):
            status = []
            params = dict(cik=cik, frequency='annual', asof=asof)
            if period_end is not None:
                params['period_end'] = period_end
            body = b''.join(app({'REQUEST_METHOD': 'GET', 'PATH_INFO': '/v1/fundamentals/filed',
                                'QUERY_STRING': urlencode(params)}, lambda s, h: status.append(s)))
            self.assertEqual(status, ['200 OK'])
            return json.loads(body)['data']
        for asof, end, accession, count in (
                ('2025-03-01', None, 'fixture-old', 3),
                ('2026-02-15', None, 'fixture-new', 3),
                ('2026-03-02', None, 'fixture-amended', 1),
                ('2026-03-02', '2024-12-31', 'fixture-old', 3)):
            result = query(asof, end)
            self.assertEqual(len(result), count)
            self.assertEqual({row['accession'] for row in result}, {accession})
        self.assertEqual(query('2026-03-02', '2023-12-31'), [])
        self.assertEqual(query('2025-01-01'), [])
        self.assertEqual(sf.file_sha256(dest / first['database']), first['sha256'])
        self.assertEqual(sf.file_sha256(dest / second['database']), second['sha256'])


    def test_proxy_identity_refresh_publishes_without_fact_changes(self):
        root = pathlib.Path(self.temp.name)
        source = root / 'identity-source'
        (source / 'companyfacts').mkdir(parents=True)
        cik = '0001045810'
        name = cik + '.json.gz'
        shutil.copyfile(ROOT / 'CapitalSignal/data/fundamentals/companyfacts' / name,
                        source / 'companyfacts' / name)
        mapping = source / 'universe.json'
        def member(ticker, cik=cik):
            return {'ticker': ticker, 'cik': cik,
                    'mapping_status': 'unique_sec_ticker_match_current'}
        def write(rows):
            mapping.write_text(json.dumps({'retrieved_at': '2026-12-19T10:00:00+00:00',
                                           'as_of': '2026-12-18', 'securities': rows}))
        write([member('NVDA'), member('NVD-A'), member('ABSENT', '0000000001')])
        dest = root / 'identity-snapshots'
        first = sf.publish_snapshot(source, dest, 'mapping-1')
        self.assertEqual(first['refresh']['identity_changes'], 2)
        def query(manifest, ticker):
            db = sqlite3.connect((dest / manifest['database']).resolve().as_uri() + '?mode=ro', uri=True)
            db.row_factory = sqlite3.Row
            try:
                return sf.search(db, ticker)['results']
            finally:
                db.close()
        self.assertEqual(query(first, 'NVD-A')[0]['ticker'], 'NVD-A')
        self.assertEqual(query(first, 'NVDA')[0]['cik'], cik)
        self.assertEqual(query(first, 'ABSENT'), [])
        self.assertEqual(query(first, 'NVDA')[0]['ticker_source_ref'], sf.PROXY_TICKER_SOURCE)
        self.assertFalse(sf.publish_snapshot(source, dest, 'mapping-1')['published'])
        write([member('NVDA')])
        second = sf.publish_snapshot(source, dest, 'mapping-2')
        self.assertTrue(second['published'])
        self.assertEqual(second['refresh']['changed'], 0)
        self.assertGreater(second['refresh']['identity_changes'], 0)
        self.assertEqual(query(second, 'NVD-A'), [])
        self.assertEqual(query(first, 'NVD-A')[0]['cik'], cik)
        pointer = (dest / 'current.json').read_bytes()
        write([member('NVDA'), member('NVDA', '0000000001')])
        with self.assertRaisesRegex(ValueError, 'conflicting proxy'):
            sf.publish_snapshot(source, dest, 'conflict')
        self.assertEqual((dest / 'current.json').read_bytes(), pointer)
        mapping.unlink()
        with self.assertRaisesRegex(ValueError, 'lost prior proxy'):
            sf.publish_snapshot(source, dest, 'missing')
        self.assertEqual((dest / 'current.json').read_bytes(), pointer)


    def test_supplemental_identity_collision_and_snapshot_replay(self):
        root = pathlib.Path(self.temp.name)
        source = root / 'supplement-source'
        (source / 'companyfacts').mkdir(parents=True)
        nvda, aapl, kdp = '0001045810', '0000320193', '0001418135'
        for cik in (nvda, aapl, kdp):
            filename = cik + '.json.gz'
            shutil.copyfile(ROOT / 'CapitalSignal/data/fundamentals/companyfacts' / filename,
                            source / 'companyfacts' / filename)
        def member(ticker, cik):
            return {'ticker': ticker, 'cik': cik,
                    'mapping_status': 'unique_sec_ticker_match_current'}
        def write(path, rows, day):
            path.write_text(json.dumps({'retrieved_at': day + 'T10:00:00+00:00',
                                        'as_of': day, 'securities': rows}))
        proxy = source / 'universe.json'
        supplemental = source / 'large_megacap_outside_proxies.json'
        write(proxy, [member('NVDA', nvda), member('RESERVED', '0000000001')], '2026-12-19')
        rows = [member('AAPL', aapl), member('KDP', kdp), member('NVDA', kdp),
                member('RESERVED', aapl), member('OLD-NVDA', nvda)]
        write(supplemental, rows, '2026-11-15')
        dest = root / 'supplement-snapshots'
        first = sf.publish_snapshot(source, dest, 'supplement-1')
        self.assertEqual(first['refresh']['identity_changes'], 3)
        def query(manifest, ticker):
            db = sqlite3.connect((dest / manifest['database']).resolve().as_uri() + '?mode=ro', uri=True)
            db.row_factory = sqlite3.Row
            try:
                return sf.search(db, ticker)['results']
            finally:
                db.close()
        self.assertEqual(query(first, 'AAPL')[0]['ticker_source_ref'], sf.SUPPLEMENTAL_TICKER_SOURCE)
        self.assertEqual(query(first, 'KDP')[0]['cik'], kdp)
        self.assertEqual(query(first, 'NVDA')[0]['cik'], nvda)
        self.assertEqual(query(first, 'RESERVED'), [])
        self.assertEqual(query(first, 'OLD-NVDA'), [])
        self.assertFalse(sf.publish_snapshot(source, dest, 'supplement-1')['published'])
        write(proxy, [member('NVDA', nvda), member('AAPL', aapl)], '2026-12-20')
        second = sf.publish_snapshot(source, dest, 'supplement-2')
        self.assertTrue(second['published'])
        self.assertEqual(second['refresh']['changed'], 0)
        self.assertEqual(query(second, 'AAPL')[0]['ticker_source_ref'], sf.PROXY_TICKER_SOURCE)
        self.assertEqual(query(first, 'AAPL')[0]['ticker_source_ref'], sf.SUPPLEMENTAL_TICKER_SOURCE)
        pointer = (dest / 'current.json').read_bytes()
        write(supplemental, rows + [member('KDP', aapl)], '2026-11-15')
        with self.assertRaisesRegex(ValueError, 'conflicting supplemental'):
            sf.publish_snapshot(source, dest, 'conflict')
        self.assertEqual((dest / 'current.json').read_bytes(), pointer)
        supplemental.unlink()
        with self.assertRaisesRegex(ValueError, 'lost prior supplemental'):
            sf.publish_snapshot(source, dest, 'missing')
        self.assertEqual((dest / 'current.json').read_bytes(), pointer)

    def test_expanded_catalog_extraction_and_scope(self):
        from ingest_sp1500_fundamentals import extract, snapshot
        cik = '0000000001'
        def tag(value, start='2025-01-01', unit='USD'):
            point = {'end': '2025-12-31', 'filed': '2026-02-01', 'accn': 'annual',
                     'form': '10-K', 'val': value}
            if start:
                point['start'] = start
            return {'units': {unit: [point]}}
        facts = {'us-gaap': {
            'AssetsCurrent': tag(500, None),
            'NetCashProvidedByUsedInOperatingActivitiesContinuingOperations': tag(100),
            'CashProvidedByUsedInOperatingActivitiesDiscontinuedOperations': tag(-5),
            'WeightedAverageNumberOfDilutedSharesOutstanding': tag(12, unit='shares'),
            'EarningsPerShareBasic': tag(2, unit='USD/shares'),
        }}
        url = 'https://data.sec.gov/api/xbrl/companyfacts/CIK' + cik + '.json'
        record = extract({'cik': 1, 'entityName': 'Example Corp', 'facts': facts}, url)
        self.assertEqual(record['concept_catalog_version'], 3)
        self.assertEqual(record['fields']['operating_cash_flow'], [])
        latest = snapshot(record, '2026-03-01')
        self.assertEqual(latest['current_assets']['val'], 500)
        self.assertEqual(latest['eps_basic']['val'], 2)
        self.assertEqual(latest['weighted_average_diluted_shares']['val'], 12)
        cache = pathlib.Path(self.temp.name) / (cik + '.json.gz')
        with gzip.open(cache, 'wt') as handle:
            json.dump(record, handle)
        sf.ingest(self.db, cache)
        normalized = sf.normalized_statements(self.db, cik, 'annual', '2026-03-01', '2025-12-31')
        rows = {r['metric']: r for table in normalized['statements'].values() for r in table}
        self.assertIsNone(rows['operating_cash_flow']['observation'])
        self.assertEqual(rows['operating_cash_flow_continuing']['observation']['value'], 100)
        self.assertEqual(rows['operating_cash_flow_discontinued']['observation']['value'], -5)
        self.assertEqual(rows['weighted_average_diluted_shares']['observation']['unit'], 'shares')
        self.assertEqual(rows['current_assets']['observation']['value'], 500)
        self.assertEqual(rows['eps_basic']['observation']['unit'], 'USD/shares')
        self.assertIsNone(rows['liabilities']['observation'])

    def test_spgi_scope_transition_filing_amount_fixture(self):
        # Source-transcribed USD millions, representative taxonomy mapping;
        # this is not a live Companyfacts retrieval.
        # SEC: 0000064040-26-000045 and 0000064040-26-000058.
        from ingest_sp1500_fundamentals import extract, TAGS
        cik='0000064040'
        raw={}
        def add(metric, amount, later):
            end,filed,accn=('2026-09-30','2026-10-28','0000064040-26-000058') if later else (
                '2026-06-30','2026-07-28','0000064040-26-000045')
            raw[TAGS[metric][0]]={'units':{'USD':[{'start':'2026-01-01','end':end,
                'filed':filed,'accn':accn,'form':'10-Q','val':amount*1000000}]}}
        triples={'operating_cash_flow':(2476,3661,371),
                 'investing_cash_flow':(252,340,-15),
                 'financing_cash_flow':(-292,-3617,0)}
        for metric,(prior,continuing,discontinued) in triples.items():
            add(metric,prior,False)
            add(metric+'_continuing',continuing,True)
            add(metric+'_discontinued',discontinued,True)
        url='https://data.sec.gov/api/xbrl/companyfacts/CIK'+cik+'.json'
        path=pathlib.Path(self.temp.name)/(cik+'.json.gz')
        def refresh():
            with gzip.open(path,'wt') as handle:
                json.dump(extract({'cik':64040,'entityName':'S&P Global Inc.',
                                   'facts':{'us-gaap':raw}},url),handle)
            sf.ingest(self.db,path)
        refresh()
        def rows(asof='2026-10-28'):
            return {r['metric']:r['observation'] for r in sf.normalized_statements(
                self.db,cik,'quarterly',asof,'2026-09-30')['statements']['cash_flow']}
        for metric,(prior,continuing,discontinued) in triples.items():
            result=rows()[metric]
            self.assertEqual(result['value'],(continuing+discontinued-prior)*1000000)
            self.assertEqual(result['method'],'scope_aligned_cumulative_difference')
            self.assertEqual(result['start_date'],'2026-07-01')
            self.assertEqual([p['accession'] for p in result['inputs']],
                             ['0000064040-26-000058','0000064040-26-000058','0000064040-26-000045'])
            self.assertIsNone(rows()[metric+'_continuing'])
            self.assertIsNone(rows('2026-10-27')[metric])
        del raw[TAGS['operating_cash_flow_discontinued'][0]]
        raw[TAGS['investing_cash_flow_discontinued'][0]]['units']['USD'][0]['accn']='different'
        refresh()
        self.assertIsNone(rows()['operating_cash_flow'])
        self.assertIsNone(rows()['investing_cash_flow'])
        self.assertEqual(rows()['financing_cash_flow']['value'],-3325000000)

    def test_source_identity_finite_values_and_inserted_counts(self):
        cik = '0000000001'
        source = pathlib.Path(self.temp.name) / (cik + '.json.gz')
        url = 'https://data.sec.gov/api/xbrl/companyfacts/CIK' + cik + '.json'
        point = {'taxonomy': 'us-gaap', 'tag': 'Revenues', 'unit': 'USD',
                 'start': '2024-01-01', 'end': '2024-12-31', 'val': 100,
                 'filed': '2025-02-01', 'accn': 'a', 'form': '10-K'}
        record = {'cik': cik, 'entity_name': 'Example Corp',
                  'retrieved_at': '2026-01-01T00:00:00+00:00',
                  'source_url': url, 'fields': {'revenue': [point, dict(point)]}}
        def write():
            source.write_bytes(gzip.compress(json.dumps(record).encode(), mtime=0))
        write()
        first = sf.ingest(self.db, source)
        self.assertEqual(first['facts'], 1)
        self.assertEqual(self.db.execute('SELECT count(*) FROM fact').fetchone()[0], 1)
        self.assertFalse(sf.ingest(self.db, source)['changed'])
        digest = self.db.execute("SELECT sha256 FROM source_file WHERE kind='companyfacts'").fetchone()[0]
        record['source_url'] = url.replace('0000000001', '0000000002')
        write()
        with self.assertRaisesRegex(ValueError, 'Unverified companyfacts source'):
            sf.ingest(self.db, source)
        record['source_url'] = url
        for invalid in (float('nan'), float('inf'), -float('inf')):
            record['fields']['revenue'] = [dict(point, val=120), dict(point, val=invalid)]
            write()
            with self.assertRaisesRegex(ValueError, 'Nonfinite source fact'):
                sf.ingest(self.db, source)
            self.assertEqual(self.db.execute('SELECT value FROM fact').fetchone()[0], 100)
            self.assertEqual(self.db.execute('SELECT count(*) FROM fact_archive').fetchone()[0], 0)
            self.assertEqual(self.db.execute("SELECT sha256 FROM source_file WHERE kind='companyfacts'").fetchone()[0], digest)
        record['fields']['revenue'] = [dict(point, val=120)]
        write()
        recovered = sf.ingest(self.db, source)
        self.assertEqual(recovered['facts'], 1)
        self.assertEqual(recovered['archived_facts'], 1)
        self.assertEqual(self.db.execute('SELECT value FROM fact').fetchone()[0], 120)

    def test_history_rejects_conflicting_latest_filing_vintage(self):
        cik = '0000000001'
        source = pathlib.Path(self.temp.name) / (cik + '.json.gz')
        point = {'taxonomy': 'us-gaap', 'tag': 'Revenues', 'unit': 'USD',
                 'start': '2025-01-01', 'end': '2025-12-31', 'val': 100,
                 'filed': '2026-02-01', 'accn': 'original', 'form': '10-K'}
        previous = dict(point, start='2024-01-01', end='2024-12-31',
                        filed='2025-02-01', accn='previous', val=80)
        amended = dict(point, filed='2026-03-01', accn='correction', val=120,
                       form='10-K/A')
        record = {'cik': cik, 'entity_name': 'Example Corp',
                  'retrieved_at': '2026-03-02T00:00:00+00:00',
                  'source_url': 'https://data.sec.gov/api/xbrl/companyfacts/CIK' + cik + '.json',
                  'fields': {'revenue': []}}
        def load(points):
            record['fields']['revenue'] = points
            with gzip.open(source, 'wt') as handle:
                json.dump(record, handle)
            sf.ingest(self.db, source)
        for conflict in (dict(amended, val=121),
                         dict(amended, accn='competing-filing', val=121)):
            load([previous, point, amended, conflict])
            self.assertEqual(sf.history(self.db, cik, 'revenue',
                                        asof='2026-02-02')[0]['value'], 100)
            self.assertEqual([p['value'] for p in sf.history(
                self.db, cik, 'revenue', asof='2026-03-02')], [80])
            view = sf.normalized_statements(self.db, cik, 'annual', '2026-03-02')
            self.assertEqual(view['period_end'], point['end'])
            revenue = next(row for row in view['statements']['income_statement']
                           if row['metric'] == 'revenue')
            self.assertIsNone(revenue['observation'])
            self.assertIsNone(sf.metrics(self.db, cik, 'annual', '2026-03-02')
                              ['observations']['revenue'])
        # Same accession, same value, extra frame is a duplicate representation.
        load([previous, point, amended, dict(amended, frame='CY2025')])
        self.assertEqual(sf.history(self.db, cik, 'revenue',
                                    asof='2026-03-02')[0]['value'], 120)
        self.assertEqual(sf.metrics(self.db, cik, 'annual', '2026-03-02')
                         ['observations']['revenue']['value'], 120)

    def test_vintage_selection_and_transactional_refresh(self):
        source = pathlib.Path(self.temp.name) / '0000000001.json.gz'
        record = {'cik': '0000000001', 'entity_name': 'Example Corp',
                  'retrieved_at': '2026-01-01T00:00:00+00:00',
                  'source_url': 'https://data.sec.gov/api/xbrl/companyfacts/CIK0000000001.json',
                  'fields': {'revenue': [
                      {'taxonomy': 'us-gaap', 'tag': 'Revenues', 'unit': 'USD',
                       'start': '2024-01-01', 'end': '2024-12-31', 'val': 100,
                       'filed': '2025-02-01', 'accn': 'a', 'form': '10-K'},
                      {'taxonomy': 'us-gaap', 'tag': 'Revenues', 'unit': 'USD',
                       'start': '2024-01-01', 'end': '2024-12-31', 'val': 120,
                       'filed': '2025-05-01', 'accn': 'b', 'form': '10-K/A'}]}}
        def write():
            with gzip.open(source, 'wt') as handle:
                json.dump(record, handle)
        write()
        sf.ingest(self.db, source)
        self.assertEqual(sf.history(self.db, record['cik'], 'revenue', asof='2025-03-01')[0]['value'], 100)
        self.assertEqual(sf.history(self.db, record['cik'], 'revenue', asof='2025-06-01')[0]['value'], 120)
        self.assertEqual(sf.metrics(self.db, record['cik'])['multiples']['pe'], None)
        record['fields']['revenue'] = {'invalid': 'shape'}
        write()
        with self.assertRaises(ValueError):
            sf.ingest(self.db, source)
        # A failed refresh must leave the earlier complete issuer snapshot intact.
        self.assertEqual(sf.history(self.db, record['cik'], 'revenue', asof='2025-06-01')[0]['value'], 120)


    def test_removed_and_corrected_fact_archive(self):
        source = pathlib.Path(self.temp.name) / '0000000001.json.gz'
        cik = '0000000001'
        point = {'taxonomy': 'us-gaap', 'tag': 'Revenues', 'unit': 'USD',
                 'start': '2024-01-01', 'end': '2024-12-31', 'val': 100,
                 'filed': '2025-02-01', 'accn': 'a', 'form': '10-K'}
        unchanged = dict(point, start='2023-01-01', end='2023-12-31', val=90)
        withdrawn = dict(point, start='2022-01-01', end='2022-12-31', val=80)
        record = {'cik': cik, 'entity_name': 'Example Corp',
                  'retrieved_at': '2026-01-01T00:00:00+00:00',
                  'source_url': 'https://data.sec.gov/api/xbrl/companyfacts/CIK0000000001.json',
                  'fields': {'revenue': [point, unchanged, withdrawn]}}
        def write():
            source.write_bytes(gzip.compress(json.dumps(record).encode(), mtime=0))
            return sf.file_sha256(source)
        first_digest = write()
        self.assertEqual(sf.ingest(self.db, source)['archived_facts'], 0)
        record['retrieved_at'] = '2026-01-02T00:00:00+00:00'
        record['fields']['revenue'] = [dict(point, val=110), unchanged]
        write()
        self.assertEqual(sf.ingest(self.db, source)['archived_facts'], 2)
        archived = self.db.execute(
            'SELECT value,cache_sha256,cache_retrieved_at FROM fact_archive ORDER BY value').fetchall()
        self.assertEqual([tuple(r) for r in archived],
                         [(80, first_digest, '2026-01-01T00:00:00+00:00'),
                          (100, first_digest, '2026-01-01T00:00:00+00:00')])
        self.assertEqual([r['value'] for r in sf.history(self.db, cik, 'revenue')], [110, 90])
        self.assertFalse(sf.ingest(self.db, source)['changed'])
        record['fields']['revenue'] = {'invalid': 'shape'}
        write()
        with self.assertRaises(ValueError):
            sf.ingest(self.db, source)
        self.assertEqual(self.db.execute('SELECT count(*) FROM fact_archive').fetchone()[0], 2)
        self.assertEqual([r['value'] for r in sf.history(self.db, cik, 'revenue')], [110, 90])
        # Successful retry after transaction rollback must not leave a temp table.
        record['fields']['revenue'] = [unchanged]
        write()
        self.assertEqual(sf.ingest(self.db, source)['archived_facts'], 1)
        self.assertEqual(self.db.execute('SELECT count(*) FROM fact_archive').fetchone()[0], 3)
        self.assertEqual([r['value'] for r in sf.history(self.db, cik, 'revenue')], [90])

    def test_trailing_four_quarters_requires_contiguous_unambiguous_reported_facts(self):
        cik = '0000000001'
        self.db.execute("INSERT INTO issuer VALUES (?,?,?,?,?)",
                        (cik, 'TTM Example', 'https://data.sec.gov/', '2026-01-01', 'x'))
        periods = [('2024-10-01','2024-12-31','2025-02-01'),
                   ('2025-01-01','2025-03-31','2025-05-01'),
                   ('2025-04-01','2025-06-30','2025-08-01'),
                   ('2025-07-01','2025-09-30','2025-11-01')]
        def add(start, end, filed, accession, value, tag='Revenues'):
            self.db.execute('INSERT INTO fact VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                            (cik,'revenue','us-gaap',tag,'USD',start,end,filed,
                             accession,'10-Q',2025,'Q3','',value,'https://data.sec.gov/'))
        for i, (start,end,filed) in enumerate(periods, 1):
            add(start,end,filed,str(i),i*100)
        result = sf.trailing_four_quarters(self.db,cik,'revenue','2025-09-30','2025-11-01')
        self.assertEqual(result['value'],1000)
        self.assertEqual(result['start_date'],'2024-10-01')
        self.assertEqual(result['input_accessions'],['4','3','2','1'])
        self.assertEqual(sf.metrics(self.db,cik,'quarterly','2025-11-01')['derived']['ttm_revenue'],result)
        self.assertIsNone(sf.trailing_four_quarters(self.db,cik,'revenue','2025-09-30','2025-10-31'))
        add('2025-07-01','2025-09-30','2025-11-02','4a',410)
        self.assertEqual(sf.trailing_four_quarters(self.db,cik,'revenue','2025-09-30','2025-11-02')['value'],1010)
        add('2025-07-01','2025-09-30','2025-11-02','4a',420)
        self.assertIsNone(sf.trailing_four_quarters(self.db,cik,'revenue','2025-09-30','2025-11-02'))
        self.db.execute("DELETE FROM fact WHERE accession='3'")
        self.assertIsNone(sf.trailing_four_quarters(self.db,cik,'revenue','2025-09-30','2025-11-01'))

    def test_balance_liquidity_and_scoped_debt_measures(self):
        cik = '0000000001'
        self.db.execute("INSERT INTO issuer VALUES (?,?,?,?,?)",
                        (cik, 'Debt Example', 'https://data.sec.gov/', '2026-01-01', 'x'))
        def add(metric, tag, value, end='2025-12-31', filed='2026-02-01', accession='fy'):
            self.db.execute('INSERT INTO fact VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                            (cik,metric,'us-gaap',tag,'USD','',end,filed,
                             accession,'10-K',2025,'FY','',value,'https://data.sec.gov/'))
        self.db.execute('INSERT INTO fact VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                        (cik,'revenue','us-gaap','Revenues','USD','2025-01-01',
                         '2025-12-31','2026-02-01','fy','10-K',2025,'FY','',500,'https://data.sec.gov/'))
        for metric, tag, value in [
            ('assets','Assets',1000), ('liabilities','Liabilities',600),
            ('current_assets','AssetsCurrent',200), ('current_liabilities','LiabilitiesCurrent',100),
            ('cash_and_equivalents','CashAndCashEquivalentsAtCarryingValue',70),
            ('long_term_debt','LongTermDebtNoncurrent',300)]:
            add(metric,tag,value)
        add('current_long_term_debt','LongTermDebtCurrent',40,
            end='2024-12-31', filed='2025-02-01', accession='old')
        first = sf.metrics(self.db,cik,'annual','2026-02-01')['derived']
        self.assertAlmostEqual(first['cash_ratio']['value'],.7)
        self.assertAlmostEqual(first['liabilities_to_assets']['value'],.6)
        self.assertAlmostEqual(first['current_ratio']['value'],2)
        self.assertIsNone(first['reported_long_term_debt_total'])
        self.assertIsNone(first['reported_long_term_debt_less_cash'])
        add('current_long_term_debt','LongTermDebtCurrent',40)
        result = sf.metrics(self.db,cik,'annual','2026-02-01')['derived']
        self.assertEqual(result['reported_long_term_debt_total']['value'],340)
        net = result['reported_long_term_debt_less_cash']
        self.assertEqual(net['value'],270)
        self.assertEqual(net['period_end'],'2025-12-31')
        self.assertEqual(net['input_accessions'],['fy','fy','fy'])
        self.assertEqual(net['basis'],'reported_current_and_noncurrent_long_term_debt_only')
        add('current_liabilities','LiabilitiesCurrent',0,filed='2026-02-02',accession='later')
        after = sf.metrics(self.db,cik,'annual','2026-02-02')['derived']
        self.assertIsNone(after['cash_ratio'])
        self.assertIsNone(after['current_ratio'])

    def test_period_aligned_summary_and_derived_cash_flow(self):
        cik = '0000000001'
        path = pathlib.Path(self.temp.name) / (cik + '.json.gz')
        def point(tag, start, end, filed, value, accn):
            return dict(taxonomy='us-gaap', tag=tag, unit='USD', start=start,
                        end=end, filed=filed, val=value, accn=accn, form='10-Q')
        fields = {
            'revenue': [point('Revenues', '2025-04-01', '2025-06-30', '2025-08-01', 300, 'q2')],
            'net_income': [point('NetIncomeLoss', '2025-04-01', '2025-06-30', '2025-08-01', 30, 'q2')],
            'assets': [point('Assets', '', '2025-03-31', '2025-05-01', 500, 'q1')],
            'operating_cash_flow': [
                point('NetCashProvidedByUsedInOperatingActivities', '2025-01-01', '2025-03-31', '2025-05-01', 100, 'q1'),
                point('NetCashProvidedByUsedInOperatingActivities', '2025-01-01', '2025-06-30', '2025-08-01', 250, 'q2')],
            'capital_expenditure': [
                point('PaymentsToAcquirePropertyPlantAndEquipment', '2025-01-01', '2025-03-31', '2025-05-01', 20, 'q1'),
                point('PaymentsToAcquirePropertyPlantAndEquipment', '2025-01-01', '2025-06-30', '2025-08-01', 60, 'q2')],
        }
        record = dict(cik=cik, entity_name='Example Corp', retrieved_at='2025-08-02T00:00:00+00:00',
                      source_url='https://data.sec.gov/api/xbrl/companyfacts/CIK'+cik+'.json', fields=fields)
        with gzip.open(path, 'wt') as handle:
            json.dump(record, handle)
        sf.ingest(self.db, path)
        result = sf.metrics(self.db, cik, 'quarterly', '2025-08-02')
        self.assertEqual(result['period_end'], '2025-06-30')
        self.assertIsNone(result['facts']['assets'])
        self.assertIsNone(result['facts']['operating_cash_flow'])
        self.assertEqual(result['observations']['operating_cash_flow']['value'], 150)
        self.assertEqual(result['derived']['free_cash_flow']['value'], 110)
        self.assertEqual(result['derived']['free_cash_flow']['input_accessions'], ['q2', 'q1', 'q2', 'q1'])
        self.assertAlmostEqual(result['derived']['net_margin']['value'], .1)
        self.assertIsNone(result['derived']['current_ratio'])
        # Before Q2 is filed, the default view must remain on the latest
        # genuinely available quarter (Q1), not advance to the calendar date.
        before = sf.metrics(self.db, cik, 'quarterly', '2025-07-31')
        self.assertEqual(before['period_end'], '2025-03-31')
        self.assertEqual(before['derived']['free_cash_flow']['value'], 80)
        self.assertEqual(before['derived']['free_cash_flow']['input_accessions'], ['q1', 'q1'])
        self.assertIsNone(before['observations']['revenue'])
        # Historical summary stays aligned even after a newer quarter is filed.
        historical = sf.metrics(self.db, cik, 'quarterly', '2025-08-02', '2025-03-31')
        self.assertEqual(historical['period_end'], '2025-03-31')
        self.assertEqual(historical['period_selection_basis'], 'explicit_period_end')
        self.assertEqual(historical['derived']['free_cash_flow']['value'], 80)
        self.assertIsNone(historical['observations']['revenue'])
        self.assertEqual(historical['statement_coverage'], sf.normalized_statements(
            self.db, cik, 'quarterly', '2025-08-02', '2025-03-31')['coverage'])
        unavailable = sf.metrics(self.db, cik, 'quarterly', '2025-07-31', '2025-06-30')
        self.assertEqual(unavailable['statement_coverage']['available'], 0)
        self.assertTrue(all(x is None for x in unavailable['derived'].values()))
        with self.assertRaises(ValueError):
            sf.metrics(self.db, cik, 'quarterly', '2025-05-01', '2025-06-30')
        # An explicit request for the unfiled Q2 must not leak Q2 or fall
        # back to Q1 observations. Check the complete statement coverage.
        unfiled = sf.normalized_statements(self.db, cik, 'quarterly', '2025-07-31',
                                           period_end='2025-06-30')
        self.assertEqual(unfiled['period_end'], '2025-06-30')
        self.assertEqual(unfiled['coverage']['available'], 0)
        self.assertTrue(all(row['observation'] is None
                            for table in unfiled['statements'].values() for row in table))

    def test_net_income_scope_is_not_substituted(self):
        cik = '0000000001'
        cache = pathlib.Path(self.temp.name) / (cik + '.json.gz')
        def point(tag, start, end, filed, value, accn, form):
            return dict(taxonomy='us-gaap', tag=tag, unit='USD', start=start,
                        end=end, filed=filed, val=value, accn=accn, form=form)
        q2 = ('2025-04-01', '2025-06-30')
        q3 = ('2025-07-01', '2025-09-30')
        fy = ('2024-01-01', '2024-12-31')
        record = dict(cik=cik, entity_name='Scope Example', retrieved_at='2025-11-02T00:00:00+00:00',
                      source_url='https://data.sec.gov/api/xbrl/companyfacts/CIK'+cik+'.json',
                      fields={'revenue': [
                          point('Revenues', *q2, '2025-08-01', 300, 'q2', '10-Q'),
                          point('Revenues', *q3, '2025-11-01', 400, 'q3', '10-Q'),
                          point('Revenues', *fy, '2025-02-01', 1200, 'fy', '10-K')],
                          'net_income': [
                          point('NetIncomeLoss', *q2, '2025-08-01', 30, 'q2', '10-Q'),
                          point('ProfitLoss', *q2, '2025-08-01', 40, 'q2', '10-Q'),
                          point('ProfitLoss', *q2, '2025-09-01', 45, 'q2a', '10-Q/A'),
                          point('ProfitLoss', *q3, '2025-11-01', 50, 'q3', '10-Q'),
                          point('NetIncomeLoss', *fy, '2025-02-01', 100, 'fy', '10-K'),
                          point('ProfitLoss', *fy, '2025-03-01', 130, 'fya', '10-K/A')]})
        with gzip.open(cache, 'wt') as handle:
            json.dump(record, handle)
        sf.ingest(self.db, cache)
        self.assertEqual(self.db.execute("SELECT count(*) FROM fact WHERE metric='net_income'").fetchone()[0], 6)
        for frequency, expected in (('annual', 100), ('quarterly', 30)):
            history = sf.history(self.db, cik, 'net_income', frequency, '2025-11-02')
            self.assertEqual([r['value'] for r in history], [expected])
            self.assertEqual(history[0]['tag'], 'NetIncomeLoss')
        before = sf.metrics(self.db, cik, 'quarterly', '2025-10-01')
        self.assertEqual(before['observations']['net_income']['value'], 30)
        self.assertAlmostEqual(before['derived']['net_margin']['value'], .1)
        self.assertEqual(before['derived']['net_margin']['formula_version'], '1.1')
        after = sf.metrics(self.db, cik, 'quarterly', '2025-11-02')
        self.assertEqual(after['period_end'], q3[1])
        self.assertIsNone(after['observations']['net_income'])
        self.assertIsNone(after['derived']['net_margin'])
        self.assertEqual(after['net_income_scope'], 'parent_attributable_only')
        annual = sf.metrics(self.db, cik, 'annual', '2025-11-02')
        self.assertAlmostEqual(annual['derived']['net_margin']['value'], 100/1200)

    def test_stale_original_table_does_not_pin_normalized_period(self):
        cik = '0000000001'
        cache = pathlib.Path(self.temp.name) / (cik + '.json.gz')
        points = [
            dict(taxonomy='us-gaap', tag='Revenues', unit='USD',
                 start='2025-01-01', end='2025-03-31', val=100,
                 filed='2025-05-01', accn='q1', form='10-Q'),
            dict(taxonomy='us-gaap', tag='Revenues', unit='USD',
                 start='2025-04-01', end='2025-06-30', val=120,
                 filed='2025-08-01', accn='q2', form='10-Q'),
        ]
        with gzip.open(cache, 'wt') as handle:
            json.dump(dict(cik=cik, entity_name='Example Corp',
                           retrieved_at='2025-08-02T00:00:00+00:00',
                           source_url='https://data.sec.gov/api/xbrl/companyfacts/CIK'+cik+'.json',
                           fields={'revenue': points}), handle)
        sf.ingest(self.db, cache)
        with self.db:
            self.db.execute('INSERT INTO filed_statement VALUES (?,?,?,?,?,?,?,?,?,?)',
                            (cik, 'quarterly', 'income_statement', 'q1', '10-Q',
                             '2025-03-31', '2025-05-01', 'Income Statement',
                             'https://www.sec.gov/Archives/example', '[]'))
        before = sf.normalized_statements(self.db, cik, 'quarterly', '2025-07-31')
        self.assertEqual(before['period_end'], '2025-03-31')
        self.assertEqual(before['period_selection_basis'], 'filed_statement_period')
        after = sf.normalized_statements(self.db, cik, 'quarterly', '2025-08-02')
        self.assertEqual(after['period_end'], '2025-06-30')
        self.assertEqual(after['period_selection_basis'], 'reported_duration_fact_period')
        self.assertEqual(sf.metrics(self.db, cik, 'quarterly', '2025-08-02')
                         ['observations']['revenue']['value'], 120)
        self.assertEqual(sf.statements(self.db, cik, 'quarterly', '2025-08-02')
                         [0]['period_end'], '2025-03-31')
        explicit = sf.normalized_statements(self.db, cik, 'quarterly', '2025-08-02',
                                            period_end='2025-03-31')
        self.assertEqual(explicit['period_selection_basis'], 'explicit_period_end')
        self.assertEqual(explicit['period_end'], '2025-03-31')

    def test_exact_historical_period_beyond_history_limit(self):
        cik = '0000000001'
        path = pathlib.Path(self.temp.name) / (cik + '.json.gz')
        points = []
        # More than the history endpoint's maximum page of discrete quarters.
        for year in range(1995, 2026):
            for month, end_month, end_day in ((1, 3, 31), (4, 6, 30),
                                               (7, 9, 30), (10, 12, 31)):
                start = f'{year}-{month:02d}-01'
                end = f'{year}-{end_month:02d}-{end_day:02d}'
                filed = (sf.dt.date.fromisoformat(end) + sf.dt.timedelta(days=30)).isoformat()
                points.append({'taxonomy': 'us-gaap', 'tag': 'Revenues', 'unit': 'USD',
                               'start': start, 'end': end, 'filed': filed,
                               'accn': 'original-' + end, 'form': '10-Q', 'val': len(points)+1})
        first = points[0]
        revised = dict(first, filed='1995-08-01', accn='amended', form='10-Q/A', val=42)
        points.append(revised)
        record = {'cik': cik, 'entity_name': 'Example Corp',
                  'retrieved_at': '2026-02-01T00:00:00+00:00',
                  'source_url': 'https://data.sec.gov/api/xbrl/companyfacts/CIK' + cik + '.json',
                  'fields': {'revenue': points}}
        def refresh():
            with gzip.open(path, 'wt') as handle:
                json.dump(record, handle)
            sf.ingest(self.db, path)
        refresh()
        end = first['end']
        self.assertNotIn(end, [p['end_date'] for p in sf.history(
            self.db, cik, 'revenue', 'quarterly', '2026-02-01', 100)])
        for asof, expected, accession in (('1995-06-01', 1, first['accn']),
                                         ('2026-02-01', 42, 'amended')):
            result = sf.normalized_statements(self.db, cik, 'quarterly', asof, end)
            row = next(r for r in result['statements']['income_statement']
                       if r['metric'] == 'revenue')
            self.assertEqual(row['observation']['value'], expected)
            self.assertEqual(row['observation']['inputs'][0]['accession'], accession)
        with self.assertRaises(ValueError):
            sf.history(self.db, cik, 'revenue', 'quarterly', '1995-01-01', 2, period_end=end)
        # Two different start dates for the same end date remain ambiguous.
        points.append(dict(revised, start='1995-01-05', accn='different-duration'))
        refresh()
        result = sf.normalized_statements(self.db, cik, 'quarterly', '2026-02-01', end)
        row = next(r for r in result['statements']['income_statement'] if r['metric'] == 'revenue')
        self.assertIsNone(row['observation'])


    def test_cash_flow_ytd_derivation_and_point_in_time(self):
        cik = '0000000001'
        path = pathlib.Path(self.temp.name) / (cik + '.json.gz')
        def point(end, filed, value, accession, start='2025-01-01',
                  tag='NetCashProvidedByUsedInOperatingActivities'):
            return {'taxonomy': 'us-gaap', 'tag': tag, 'unit': 'USD',
                    'start': start, 'end': end, 'filed': filed,
                    'val': value, 'accn': accession, 'form': '10-Q'}
        points = [point('2025-03-31', '2025-05-01', 100, 'q1'),
                  point('2025-06-30', '2025-08-01', 250, 'q2'),
                  point('2025-03-31', '2025-09-01', 110, 'late')]
        record = {'cik': cik, 'entity_name': 'Example Corp',
                  'retrieved_at': '2026-01-01T00:00:00+00:00',
                  'source_url': 'https://data.sec.gov/api/xbrl/companyfacts/CIK0000000001.json',
                  'fields': {'operating_cash_flow': points}}
        def refresh():
            with gzip.open(path, 'wt') as handle:
                json.dump(record, handle)
            sf.ingest(self.db, path)
        refresh()
        self.assertIsNone(sf.quarter_cash_flow(self.db, cik, 'operating_cash_flow',
                                              '2025-06-30', '2025-07-31'))
        derived = sf.quarter_cash_flow(self.db, cik, 'operating_cash_flow',
                                       '2025-06-30', '2025-10-01')
        self.assertEqual(derived['value'], 150)
        self.assertEqual(derived['start_date'], '2025-04-01')
        self.assertEqual(derived['method'], 'cumulative_difference')
        self.assertEqual([p['accession'] for p in derived['inputs']], ['q2', 'q1'])
        self.assertTrue(derived['mixed_filing_vintages'])
        # A real cumulative observation is not itself a discrete quarter. Add
        # a reported income anchor for June to enumerate the fiscal quarter.
        record['fields']['revenue'] = [dict(point('2025-06-30', '2025-08-01', 500,
            'q2', '2025-04-01', 'RevenueFromContractWithCustomerExcludingAssessedTax'))]
        refresh()
        series = sf.cash_flow_history(self.db, cik, 'operating_cash_flow',
                                      'quarterly', '2025-10-01')
        self.assertEqual(series[0]['observation'], derived)
        self.assertEqual(series[0]['end_date'], '2025-06-30')
        self.assertEqual(series[1]['observation']['value'], 110)
        self.assertIsNone(sf.cash_flow_history(self.db, cik, 'capital_expenditure',
            'quarterly', '2025-10-01')[0]['observation'])
        self.assertEqual(sf.cash_flow_history(self.db, cik, 'operating_cash_flow',
            'quarterly', '2025-07-31')[0]['end_date'], '2025-03-31')
        with self.assertRaises(ValueError):
            sf.cash_flow_history(self.db, cik, 'operating_cash_flow', limit=21)
        # Restore the original fixture so the existing coverage assertion remains valid.
        del record['fields']['revenue']
        refresh()
        normalized = sf.normalized_statements(self.db, cik, 'quarterly',
                                               '2025-10-01', '2025-06-30')
        self.assertEqual(normalized['coverage']['available'], 1)
        points.append(point('2025-06-30', '2025-08-01', 145, 'q2', '2025-04-01'))
        refresh()
        direct = sf.quarter_cash_flow(self.db, cik, 'operating_cash_flow',
                                      '2025-06-30', '2025-10-01')
        self.assertEqual(direct['value'], 145)
        self.assertEqual(direct['method'], 'reported_discrete')
        # A later target-period YTD correction supersedes an older direct fact.
        points.append(point('2025-06-30', '2025-11-01', 280, 'q2-amended'))
        refresh()
        self.assertEqual(sf.quarter_cash_flow(self.db, cik, 'operating_cash_flow',
            '2025-06-30', '2025-10-01')['value'], 145)
        corrected = sf.quarter_cash_flow(self.db, cik, 'operating_cash_flow',
            '2025-06-30', '2025-11-02')
        self.assertEqual(corrected['value'], 170)
        self.assertEqual(corrected['method'], 'cumulative_difference')
        self.assertEqual([p['accession'] for p in corrected['inputs']], ['q2-amended', 'late'])
        # Same-day competing accessions have no reliable order in date-only facts.
        points.append(point('2025-06-30', '2025-11-01', 285, 'other'))
        refresh()
        self.assertIsNone(sf.quarter_cash_flow(self.db, cik, 'operating_cash_flow',
            '2025-06-30', '2025-11-02'))
        points.pop()
        # A newer cumulative tag without a compatible prior must stay unavailable.
        points.append(point('2025-06-30', '2025-12-01', 300, 'new-tag',
                            tag='IncompatibleTag'))
        refresh()
        self.assertIsNone(sf.quarter_cash_flow(self.db, cik, 'operating_cash_flow',
            '2025-06-30', '2025-12-02'))
        with self.assertRaises(ValueError):
            sf.quarter_cash_flow(self.db, cik, 'eps_diluted', '2025-06-30', '2025-10-01')



    def test_pilot_read_benchmark_and_filing_comparison(self):
        """Publish measured local read evidence; never treat a mismatch as reconciled."""
        source = ROOT / 'CapitalSignal/data/fundamentals'
        ciks = ('0001045810', '0000320193', '0001418135', '0000064040')
        for cik in ciks:
            sf.ingest(self.db, source / 'companyfacts' / (cik + '.json.gz'),
                      source / 'filed_statements' / (cik + '.json'))
        counts = {table: self.db.execute('SELECT count(*) FROM ' + table).fetchone()[0]
                  for table in ('issuer', 'fact', 'filed_statement')}
        self.assertEqual(counts['issuer'], len(ciks))
        self.assertEqual(counts['filed_statement'], len(ciks) * 6)
        self.assertEqual(self.db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
        checks = []
        labels = {
            'revenue': ('income_statement', {'revenue', 'revenues', 'net sales'}),
            'assets': ('balance_sheet', {'total assets'}),
            'operating_cash_flow': ('cash_flow', {'net cash provided by operating activities',
                'cash generated by operating activities', 'cash provided by operating activities'}),
        }
        for cik in ciks:
            for frequency in ('annual', 'quarterly'):
                tables = {t['statement']: t for t in sf.statements(self.db, cik, frequency)}
                for metric, (statement, names) in labels.items():
                    table = tables[statement]
                    rows = table['rows']
                    candidates = [r for r in rows if r and r[0]['text'].strip().lower() in names]
                    header = rows[0][0]['text']
                    scale = 1_000_000 if '$ in Millions' in header else 1 if 'USD ($)' in header else None
                    # Compare the first consolidated row only, never segment subtotals.
                    # Quarterly cash flow is usually YTD; compare like-for-like source facts.
                    expected = None
                    # The first header cell spans the label and optional footnote
                    # column. Do not skip blank financial-period cells, which
                    # could accidentally select the prior year's value.
                    value_column = rows[0][0].get('colspan', 1)
                    if candidates and len(candidates[0]) > value_column and scale:
                        raw = candidates[0][value_column]['text'].strip().replace('$', '').replace(',', '').strip()
                        if re.fullmatch(r'-?\d+(?:\.\d+)?', raw):
                            expected = float(raw) * scale
                        elif re.fullmatch(r'\(\d+(?:\.\d+)?\)', raw):
                            expected = -float(raw[1:-1]) * scale
                    split_scope = (metric == 'operating_cash_flow' and any(
                        r and r[0]['text'].strip().lower() ==
                        'cash provided by operating activities from continuing operations'
                        for r in rows) and any(
                        r and r[0]['text'].strip().lower().rstrip(':') == 'discontinued operations'
                        for r in rows))
                    if split_scope:
                        # An unqualified row in the discontinued section is not
                        # consolidated operating cash flow. Keep this case open.
                        expected = None
                    facts = [dict(p) for p in self.db.execute(
                        'SELECT * FROM fact WHERE cik=? AND metric=? AND accession=? '
                        'AND end_date=? AND unit=?', (cik, metric, table['accession'],
                                                      table['period_end'], 'USD'))]
                    if metric == 'assets':
                        facts = [p for p in facts if not p['start_date']]
                    else:
                        facts = [p for p in facts if p['start_date']]
                        def duration(p):
                            return (sf.dt.date.fromisoformat(p['end_date']) -
                                    sf.dt.date.fromisoformat(p['start_date'])).days
                        if frequency == 'annual':
                            facts = [p for p in facts if 330 <= duration(p) <= 400]
                        elif metric == 'revenue':
                            facts = [p for p in facts if 65 <= duration(p) <= 110]
                        else:
                            # Filing heading defines the duration, not the newest fact.
                            heading = ' '.join(c['text'] for c in rows[0])
                            match = re.search(r'(3|6|9) Months Ended', heading, re.I)
                            months = int(match.group(1)) if match else None
                            facts = [p for p in facts if months and
                                     abs(duration(p) - months * 30.4375) <= 18]
                    values = sorted({p['value'] for p in facts})
                    status = ('unavailable_split_operations_scope' if split_scope else
                              'unavailable_filed_cell' if expected is None else
                              'unavailable_matching_context' if not values else
                              'ambiguous_context' if len(values) != 1 else
                              'matched' if abs(values[0] - expected) <= scale / 2 else 'mismatch')
                    checks.append({'cik': cik, 'frequency': frequency, 'metric': metric,
                                   'accession': table['accession'], 'period_end': table['period_end'],
                                   'filed_value': expected, 'fact_values': values,
                                   'status': status, 'source_url': table['source_url']})
        self.assertEqual(len(checks), 24)
        # Source mismatches are reported as unresolved evidence, not silently ignored
        # or asserted to be full product reconciliation.
        self.assertTrue(any(c['status'] == 'matched' for c in checks))
        for metric in ('revenue', 'assets'):
            kdp = next(c for c in checks if c['cik'] == '0001418135' and
                       c['frequency'] == 'annual' and c['metric'] == metric)
            self.assertEqual(kdp['status'], 'matched')
        spgi = next(c for c in checks if c['cik'] == '0000064040' and
                    c['frequency'] == 'quarterly' and c['metric'] == 'operating_cash_flow')
        self.assertEqual(spgi['status'], 'unavailable_split_operations_scope')
        operations = {
            'issuer_cik_lookup': lambda cik: sf.search(self.db, cik),
            'issuer_ticker_lookup': lambda cik: sf.search(self.db, dict(zip(
                ciks, ('NVDA', 'AAPL', 'KDP', 'SPGI')))[cik]),
            'filed_statements': lambda cik: sf.statements(self.db, cik, 'quarterly'),
            'normalized_statements': lambda cik: sf.normalized_statements(self.db, cik, 'quarterly'),
            'metric_history': lambda cik: sf.history(self.db, cik, 'revenue'),
            'summary_and_unavailable_multiples': lambda cik: sf.metrics(self.db, cik),
        }
        timing = {}
        for name, query in operations.items():
            for cik in ciks:
                query(cik)
            samples = []
            for i in range(80):
                start = time.perf_counter_ns()
                result = query(ciks[i % len(ciks)])
                json.dumps(result, separators=(',', ':'))
                samples.append((time.perf_counter_ns() - start) / 1e6)
            samples.sort()
            timing[name] = {'samples': len(samples), 'p50_ms': samples[math.ceil(.5 * len(samples))-1],
                            'p95_ms': samples[math.ceil(.95 * len(samples))-1]}
        print('FUNDAMENTALS_PILOT_EVIDENCE ' + json.dumps({
            'counts': counts, 'pilot_issuer_denominator': len(ciks),
            'database_bytes': self.db.execute('PRAGMA page_count').fetchone()[0] *
                              self.db.execute('PRAGMA page_size').fetchone()[0],
            'reconciliation': checks, 'warm_local_query_and_json_ms': timing,
            'scope': 'isolated SQLite pilot; not HTTP or production latency',
        }, separators=(',', ':')), flush=True)



    def test_read_api_pins_generation_and_validates_queries(self):
        from security_fundamentals_api import create_app
        from urllib.parse import urlencode
        source = ROOT / 'CapitalSignal/data/fundamentals'
        root = pathlib.Path(self.temp.name)
        inputs = root / 'api-inputs'
        for kind in ('companyfacts', 'filed_statements'):
            (inputs / kind).mkdir(parents=True)
        pairs = [('NVDA', '0001045810'), ('AAPL', '0000320193'),
                 ('KDP', '0001418135'), ('SPGI', '0000064040')]
        for _, cik in pairs:
            for kind, suffix in (('companyfacts', '.json.gz'), ('filed_statements', '.json')):
                name = cik + suffix
                shutil.copyfile(source / kind / name, inputs / kind / name)
        shutil.copyfile(source / 'market_inputs.json', inputs / 'market_inputs.json')
        dest = root / 'api-snapshots'
        manifest = sf.publish_snapshot(inputs, dest, 'four-issuer-api-fixture')
        app = create_app(dest)
        def request(route, params=None, method='GET', raw=None):
            headers = {}
            def start(status, fields):
                headers.update(status=status, fields=dict(fields))
            body = b''.join(app({'REQUEST_METHOD': method,
                                 'PATH_INFO': '/v1/fundamentals/' + route,
                                 'QUERY_STRING': raw if raw is not None else urlencode(params or {})}, start))
            self.assertEqual(int(headers['fields']['Content-Length']), len(body))
            return headers['status'], json.loads(body)
        status, body = request('coverage')
        self.assertEqual(status, '200 OK')
        self.assertEqual(body['data']['cache_issuer_denominator'], 4)
        self.assertEqual(body['generation']['sha256'], manifest['sha256'])
        for ticker, cik in pairs:
            status, body = request('search', {'q': ticker})
            self.assertEqual(status, '200 OK')
            self.assertEqual(body['data']['results'][0]['cik'], cik)
            for frequency in ('annual', 'quarterly'):
                for route in ('filed', 'normalized', 'summary', 'multiples', 'history'):
                    params = {'cik': cik, 'frequency': frequency}
                    if route == 'history':
                        params['metric'] = 'revenue'
                    status, body = request(route, params)
                    self.assertEqual(status, '200 OK', (cik, route, frequency))
                    self.assertEqual(body['generation']['sha256'], manifest['sha256'])
                    if route == 'filed':
                        self.assertEqual(len(body['data']), 3)
                        self.assertTrue(all(t['source_url'].startswith('https://www.sec.gov/') for t in body['data']))
                    elif route == 'normalized':
                        self.assertGreater(body['data']['coverage']['available'], 0)
                    elif route == 'multiples':
                        self.assertIsNone(body['data']['multiples']['pe'])
        # Historical summary API uses the same explicit period and coverage
        # as the normalized view. Never return the latest available period
        # when the requested period has no eligible source observations.
        for _, cik in pairs:
            current = request('normalized', {'cik': cik, 'frequency': 'annual'})[1]['data']
            params = {'cik': cik, 'frequency': 'annual', 'period_end': current['period_end']}
            status, payload = request('summary', params)
            self.assertEqual(status, '200 OK')
            self.assertEqual(payload['data']['period_end'], current['period_end'])
            self.assertEqual(payload['data']['statement_coverage'], current['coverage'])
            self.assertEqual(payload['data']['period_selection_basis'], 'explicit_period_end')
            status, payload = request('summary', dict(params, period_end='1900-01-01'))
            self.assertEqual(status, '200 OK')
            self.assertEqual(payload['data']['period_end'], '1900-01-01')
            self.assertEqual(payload['data']['statement_coverage']['available'], 0)
            self.assertTrue(all(v is None for v in payload['data']['derived'].values()))
            for invalid in (dict(params, period_end='20260101'),
                            dict(params, asof='2000-01-01')):
                self.assertEqual(request('summary', invalid)[0], '400 Bad Request')
        # Exact source drilldown from the same pinned read generation. Verify
        # pagination, cutoff, retained report links, and cross-issuer isolation.
        for _, cik in pairs:
            report = request('filed', {'cik': cik, 'frequency': 'annual'})[1]['data'][0]
            params = {'cik': cik, 'accession': report['accession'], 'filed': report['filed'],
                      'asof': report['filed'], 'limit': 1}
            status, body = request('source', params)
            self.assertEqual(status, '200 OK')
            self.assertEqual(body['generation']['sha256'], manifest['sha256'])
            source_data = body['data']
            self.assertEqual(len(source_data['original_reports']), 3)
            self.assertTrue(source_data['source_index_url'].endswith(report['accession'] + '-index.htm'))
            self.assertTrue(all(r['accession'] == report['accession'] and
                                r['cik'] == cik and r['source_url'].startswith('https://www.sec.gov/')
                                for r in source_data['original_reports']))
            self.assertTrue(all('rows_json' not in r for r in source_data['original_reports']))
            if source_data['total_active_facts'] > 1:
                self.assertEqual(source_data['next_offset'], 1)
                page2 = request('source', dict(params, offset=1))[1]['data']
                self.assertNotEqual(source_data['facts'], page2['facts'])
                self.assertEqual(page2['total_active_facts'], source_data['total_active_facts'])
                self.assertEqual(request('source', params)[1]['data'], source_data)
            for fact in source_data['facts']:
                self.assertEqual((fact['cik'], fact['accession'], fact['filed']),
                                 (cik, report['accession'], report['filed']))
                filtered = request('source', dict(params, metric=fact['metric']))[1]['data']
                self.assertTrue(all(row['metric'] == fact['metric'] for row in filtered['facts']))
            other = next(c for _, c in pairs if c != cik)
            absent = request('source', dict(params, cik=other))[1]['data']
            self.assertEqual(absent['total_active_facts'], 0)
            self.assertEqual(absent['original_reports'], [])
            self.assertIsNone(absent['source_index_url'])
            for invalid in (dict(params, accession='not-an-accession'),
                            dict(params, asof='2000-01-01'), dict(params, limit=101),
                            dict(params, offset=-1), dict(params, offset=10001),
                            dict(params, metric='not-a-metric')):
                self.assertEqual(request('source', invalid)[0], '400 Bad Request')
        historical = {'cik': '0000320193', 'price_date': '2025-09-26', 'asof': '2026-01-08'}
        status, payload = request('multiples', historical)
        self.assertEqual(status, '200 OK')
        data = payload['data']
        self.assertEqual(manifest['counts']['stored_market_inputs'], 4)
        self.assertAlmostEqual(data['multiples']['pe'], 255.46 / 7.46)
        self.assertIsNone(data['multiples']['ev_revenue'])
        self.assertIsNone(data['multiples']['ev_ebitda'])
        self.assertEqual(data['inputs']['eps_fact']['accession'], '0000320193-25-000079')
        self.assertEqual(data['inputs']['market']['weighted_average_diluted_shares'], 15004697000)
        self.assertEqual(data['basis'], 'retrospective_fiscal_year_end_not_point_in_time_or_current')
        for params in (dict(historical, asof='2026-01-07'),
                       dict(historical, price_date='2025-09-25'),
                       dict(historical, cik='0001045810')):
            self.assertIsNone(request('multiples', params)[1]['data']['multiples']['pe'])
        self.assertEqual(request('multiples', dict(historical, frequency='quarterly'))[0], '400 Bad Request')
        self.assertEqual(request('multiples', dict(historical, price_date='bad'))[0], '400 Bad Request')
        self.assertFalse(sf.publish_snapshot(inputs, dest, 'four-issuer-api-fixture')['published'])
        print('FUNDAMENTALS_HISTORICAL_MULTIPLE_EVIDENCE ' + json.dumps(data, separators=(',', ':')), flush=True)
        nvda = {'cik': '0001045810', 'price_date': '2026-01-23', 'asof': '2026-05-12'}
        status, payload = request('multiples', nvda)
        self.assertEqual(status, '200 OK')
        nv = payload['data']
        self.assertAlmostEqual(nv['multiples']['pe'], 187.67 / 4.90)
        self.assertEqual(nv['inputs']['eps_fact']['accession'], '0001045810-26-000021')
        self.assertEqual(nv['inputs']['market']['weighted_average_diluted_shares'], 24514000000)
        self.assertIsNone(nv['multiples']['ev_revenue'])
        self.assertIsNone(nv['multiples']['ev_ebitda'])
        for params in (dict(nvda, asof='2026-05-11'), dict(nvda, cik='0001418135'),
                       dict(nvda, cik='0000064040'), dict(nvda, price_date='2026-01-22')):
            self.assertIsNone(request('multiples', params)[1]['data']['multiples']['pe'])
        print('FUNDAMENTALS_HISTORICAL_MULTIPLE_EVIDENCE ' + json.dumps(nv, separators=(',', ':')), flush=True)
        # Both calendar-year pilots use the original annual GAAP EPS,
        # not later restated, adjusted or continuing-operations EPS.
        for cik, cutoff, previous, price, eps, accession, shares in (
            ('0001418135', '2026-04-24', '2026-04-23', 28.01, 1.53,
             '0001418135-26-000016', 1362800000),
            ('0000064040', '2026-03-31', '2026-03-30', 522.59, 14.66,
             '0000064040-26-000013', 305100000),
        ):
            params = {'cik': cik, 'price_date': '2025-12-31', 'asof': cutoff}
            status, payload = request('multiples', params)
            self.assertEqual(status, '200 OK')
            value = payload['data']
            self.assertEqual(value['multiples_status'], 'historical_pe_available_ev_inputs_unavailable')
            self.assertAlmostEqual(value['multiples']['pe'], price / eps)
            self.assertEqual(value['inputs']['eps_fact']['accession'], accession)
            self.assertEqual(value['inputs']['market']['weighted_average_diluted_shares'], shares)
            self.assertEqual(value['inputs']['market']['close_price'], price)
            self.assertIsNone(value['multiples']['ev_revenue'])
            self.assertIsNone(value['multiples']['ev_ebitda'])
            self.assertIsNone(request('multiples', dict(params, asof=previous))[1]['data']['multiples']['pe'])
            self.assertIsNone(request('multiples', dict(params, price_date='2025-12-30'))[1]['data']['multiples']['pe'])
            print('FUNDAMENTALS_HISTORICAL_MULTIPLE_EVIDENCE ' + json.dumps(value, separators=(',', ':')), flush=True)
        self.assertEqual(request('search', raw='q=AAPL&q=NVDA')[0], '400 Bad Request')
        self.assertEqual(request('search', {'q': 'A', 'limit': 101})[0], '400 Bad Request')
        self.assertEqual(request('history', {'cik': pairs[0][1], 'metric': 'bogus'})[0], '400 Bad Request')
        self.assertEqual(request('filed', {'cik': '0000000000'})[0], '404 Not Found')
        self.assertEqual(request('coverage', method='POST')[0], '405 Method Not Allowed')
        self.assertEqual(request('unknown')[0], '404 Not Found')
        # A static website staging projection is derived from the same pinned
        # read model, not a second issuer database or a production publication.
        from security_fundamentals_projection import export_projection, HISTORY_LIMIT, EXTRA_HISTORY, DERIVED_HISTORY
        import hashlib
        staging = root / 'website-stage'
        fiscal_price_dates = {pairs[0][1]: '2026-01-23', pairs[1][1]: '2025-09-26',
                 pairs[2][1]: '2025-12-31', pairs[3][1]: '2025-12-31'}
        exported = export_projection(dest, staging, [c for _, c in pairs],
                                     '2026-12-19', fiscal_price_dates)
        self.assertEqual(exported['selected_issuer_count'], 4)
        self.assertEqual(exported['generation']['sha256'], manifest['sha256'])
        self.assertEqual(json.loads((staging / 'manifest.json').read_text()), exported)
        for entry in exported['issuers']:
            cik = entry['cik']
            raw = (staging / entry['file']).read_bytes()
            self.assertEqual(hashlib.sha256(raw).hexdigest(), entry['sha256'])
            self.assertEqual(len(raw), entry['bytes'])
            bundle = json.loads(raw)
            self.assertEqual(bundle['issuer']['cik'], cik)
            for frequency, view in bundle['views'].items():
                params = {'cik': cik, 'frequency': frequency, 'asof': '2026-12-19'}
                for route in ('filed', 'normalized', 'summary', 'multiples'):
                    self.assertEqual(view[route], request(route, params)[1]['data'])
                self.assertIsNone(view['multiples']['multiples']['pe'])
                def read(route, **params):
                    status, payload = request(route, params)
                    self.assertEqual(status, '200 OK')
                    return payload['data']
                history = view['statement_history']
                assert history['schema_version'] == 1
                dates = history['periods']
                assert len(dates) <= HISTORY_LIMIT and dates == sorted(set(dates), reverse=True)
                assert set(history['statements']) == set(sf.NORMALIZED_CATALOG)
                assert set(history['derived']) == {m for m in DERIVED_HISTORY
                                                   if frequency == 'quarterly' or not m.startswith('ttm_')}
                sources = history['sources']
                default_url = 'https://data.sec.gov/api/xbrl/companyfacts/CIK' + cik + '.json'
                assert all(len(src) == 10 and src[0] and src[1] and src[8] for src in sources)
                assert len({tuple(src) for src in sources}) == len(sources)
                def check_cell(cell, observation, calculated=False):
                    if observation is None:
                        assert cell is None
                        return
                    method = 'derived: ' + observation['formula'] if calculated else observation['method']
                    assert cell[:4] == [observation['value'], observation['unit'],
                                        observation['start_date'], method]
                    assert all(type(i) is int and 0 <= i < len(sources) for i in cell[4])
                    expected_refs = []
                    for source in observation['inputs']:
                        url = source.get('source_url')
                        expected_refs.append([source.get(k) for k in (
                            'accession', 'filed', 'form', 'taxonomy', 'tag', 'start_date',
                            'end_date', 'value', 'unit')] + [None if url == default_url else url])
                    assert [sources[i] for i in cell[4]] == expected_refs
                for group, catalog in sf.NORMALIZED_CATALOG.items():
                    actual = history['statements'][group]
                    assert set(actual) == set(catalog + EXTRA_HISTORY[group])
                    assert all(len(series) == len(dates) for series in actual.values())
                assert all(len(series) == len(dates) for series in history['derived'].values())
                extra = {}
                for group, names in EXTRA_HISTORY.items():
                    for metric in names:
                        extra[metric] = read('history', **dict(params, metric=metric, limit=100,
                                            frequency='instant' if metric in sf.INSTANT else frequency))
                for idx, end in enumerate(dates):
                    normalized = read('normalized', **dict(params, period_end=end))
                    summary = read('summary', **dict(params, period_end=end))
                    for group, rows in normalized['statements'].items():
                        for row in rows:
                            check_cell(history['statements'][group][row['metric']][idx], row['observation'])
                        for metric in EXTRA_HISTORY[group]:
                            points = [p for p in extra[metric] if p['end_date'] == end]
                            obs = None
                            if len(points) == 1:
                                p = points[0]
                                obs = {'value': p['value'], 'unit': p['unit'], 'start_date': p['start_date'],
                                       'method': 'reported', 'inputs': [p]}
                            check_cell(history['statements'][group][metric][idx], obs)
                    for metric, series in history['derived'].items():
                        check_cell(series[idx], summary['derived'].get(metric), True)
            self.assertGreater(bundle['historical_fiscal_multiples']['multiples']['pe'], 0)
        # Execute the actual workspace script against the four real staged
        # bundles using a dependency-free DOM/fetch harness (not a browser).
        import subprocess
        harness = r"""
const assert = require('node:assert/strict'), fs = require('node:fs'),
      vm = require('node:vm'), path = require('node:path');
const stage = process.argv[1], script = fs.readFileSync(process.argv[2], 'utf8');
const manifest = JSON.parse(fs.readFileSync(path.join(stage,'manifest.json')));
class E {
  constructor(tag){this.tag=tag;this.children=[];this.own='';this.style={};this.value='';this.attrs={};}
  set textContent(t){this.own=String(t);this.children=[]}
  get textContent(){return this.own+this.children.map(c=>c.textContent).join(' ')}
  append(...children){for(const c of children){c.parent=this;this.children.push(c)}}
  replaceChildren(){this.own='';this.children=[]}
  setAttribute(k,v){this.attrs[k]=v}
  addEventListener(k,v){this['on'+k]=v}
  get cells(){return this.children.filter(c=>['td','th'].includes(c.tag))}
  get rows(){return this.children.filter(c=>c.tag==='tr')}
  all(tag){return this.children.flatMap(c=>[...(c.tag===tag?[c]:[]),...c.all(tag)])}
  querySelector(tag){return this.all(tag)[0]||null}
  remove(){if(this.parent)this.parent.children=this.parent.children.filter(c=>c!==this)}
}
const ids=Object.fromEntries(['financialView','financialTabs','issuerTitle','issuerMeta','issuerSearch','issuerResults','generationBadge','projectionStatus','marketCoverage','publishedFacts','publishedIssuers','annualCoverage','quarterlyCoverage','searchStatus'].map(k=>[k,new E('div')]));
const securities=manifest.issuers.map(e=>({cik:e.cik,ticker:e.ticker,name:e.name}));
let failure='',legacyFailure='',indexFailure='';
const reply=(body,status=200)=>({status,ok:status===200,json:async()=>JSON.parse(body),arrayBuffer:async()=>{const b=Buffer.from(body);return b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength)}});
async function fetch(url){
  if(url.endsWith('/model_data.json'))return indexFailure==='absent'?reply('{}',404):reply(JSON.stringify({securities}));
  if(url.includes('/model_companies/')){const cik=url.split('/').at(-1).split('.')[0];if(legacyFailure==='absent')return reply('{}',404);return reply(JSON.stringify({cik:legacyFailure==='wrong-cik'?'0000000000':cik,retrieved_at:'fixture',history:{}}))}
  if(url.includes('/filed_statements/'))return reply('{}',404);
  if(url.includes('/read_projection/')){
    const name=url.split('/').at(-1);
    if(failure==='absent')return reply('{}',404);
    if(name==='manifest.json'&&failure==='invalid-index')return reply(JSON.stringify({...manifest,issuers:[manifest.issuers[0],...manifest.issuers.slice(0,-1)]}));
    let body=fs.readFileSync(path.join(stage,name));
    if(name!=='manifest.json'&&failure==='corrupt'){body=Buffer.from(body);body[0]^=1}
    return reply(body)
  }
  throw Error('unexpected fetch '+url)
}
const context={document:{getElementById:k=>ids[k],createElement:t=>new E(t)},fetch,
  crypto:require('node:crypto').webcrypto,TextDecoder,URL,console,Intl};
vm.runInNewContext(script,context);
const view=ids.financialView, find=(root,text)=>root.all('button').find(b=>b.textContent===text);
const click=(root,text)=>{const b=find(root,text);assert.ok(b,'missing '+text);return b.onclick()};
// WebCrypto digest completes on a worker thread, not on a guaranteed
// number of event-loop turns. Wait for actual readiness with a wall-clock bound.
const waitFor=async(predicate,description)=>{
  const deadline=Date.now()+5000;
  while(!predicate()){
    if(Date.now()>=deadline)throw Error("Timed out waiting for "+description+": "+ids.issuerMeta.textContent);
    await new Promise(r=>setTimeout(r,10));
  }
};
(async()=>{
  await waitFor(()=>view.textContent.includes('Database projection'),'initial verified projection');
  for(const e of manifest.issuers){
    const button=ids.issuerResults.all('button').find(b=>b.textContent.startsWith(e.ticker));
    assert.ok(button,'issuer search '+e.ticker);
    await button.onclick();
    click(ids.financialTabs,'Financial Summary');
    assert.match(view.textContent,/Database projection · as of/);
    assert.match(view.textContent,/Retrospective fiscal P\/E/);
    assert.match(view.textContent,/Validated dated price \/ share inputs required/);
    assert.ok(view.all('a').some(a=>a.href?.startsWith('https://www.sec.gov/')));
    for(const frequency of ['Annual','Quarterly']){
      click(view,frequency);
      assert.ok(view.all('h3').length>0);
      assert.match(view.textContent,/Period-aligned summary/);
      assert.match(view.textContent,/Historical performance/);
      for(const tab of ['Income Statement','Balance Sheet','Cash Flow']){
        click(ids.financialTabs,tab);
        click(view,'Normalized');
        assert.match(view.textContent,/catalog metrics across all statements/);
        assert.match(view.textContent,/Source \/ method/);
        assert.ok(view.all('table').length===1);
        assert.ok(find(view,'Export history CSV'));
        click(view,'As filed');
        assert.ok(view.all('table').length===1, e.ticker+' '+frequency+' '+tab+' '+view.textContent);
        assert.ok(view.all('a').some(a=>a.href?.startsWith('https://www.sec.gov/Archives/edgar/data/')));
        assert.ok(find(view,'Export CSV'));
      }
      click(ids.financialTabs,'Financial Summary');
    }
  }
  // A valid standalone projection remains usable even without a legacy model.
  for(const problem of ['absent','wrong-cik']){
    legacyFailure=problem;
    for(const b of ids.issuerResults.all('button')){
      await b.onclick();
      click(ids.financialTabs,'Financial Summary');
      assert.match(view.textContent,/Database projection · as of/);
      click(ids.financialTabs,'Balance Sheet');
      click(view,'As filed');
      assert.ok(view.all('a').some(a=>a.href?.startsWith('https://www.sec.gov/Archives/edgar/data/')));
      click(ids.financialTabs,'Estimates');
      assert.match(view.textContent,/requires unavailable issuer data/);
    }
  }
  failure='absent';
  await ids.issuerResults.all('button')[0].onclick();
  assert.match(ids.issuerMeta.textContent,/Issuer data unavailable/);
  legacyFailure='';
  click(ids.financialTabs,'Financial Summary');
  failure='corrupt';
  await ids.issuerResults.all('button')[0].onclick();
  assert.match(view.textContent,/checksum mismatch/);
  assert.match(view.textContent,/Showing legacy cached view/);
  assert.doesNotMatch(view.textContent,/Database projection · as of/);
  failure='absent';
  await ids.issuerResults.all('button')[0].onclick();
  assert.doesNotMatch(view.textContent,/Database projection · as of|checksum mismatch/);
  indexFailure='absent';legacyFailure='absent';failure='';
  for(const k of Object.keys(ids))ids[k]=new E('div');
  vm.runInNewContext(script,context);
  await waitFor(()=>ids.issuerMeta.textContent.includes('Search limited to 4 staged issuers')&&ids.financialView.textContent.includes('Database projection'),'standalone index and verified initial projection');
  assert.match(ids.issuerMeta.textContent,/Search limited to 4 staged issuers/);
  assert.equal(ids.issuerResults.all('button').length,4);
  for(const e of manifest.issuers){
    ids.issuerSearch.value=e.cik;ids.issuerSearch.oninput();
    const matches=ids.issuerResults.all('button');
    assert.equal(matches.length,1);
    assert.ok(matches[0].textContent.startsWith(e.ticker));
    await matches[0].onclick();
    assert.match(ids.financialView.textContent,/Database projection · as of/);
    assert.match(ids.issuerMeta.textContent,/Search limited to 4 staged issuers/);
  }
  failure='invalid-index';
  for(const k of Object.keys(ids))ids[k]=new E('div');
  vm.runInNewContext(script,context);
  await waitFor(()=>ids.issuerMeta.textContent.includes('Issuer index unavailable'),'invalid index rejection');
  assert.match(ids.issuerMeta.textContent,/Invalid projection issuer index/);
  assert.equal(ids.issuerResults.all('button').length,0);
  console.log('FUNDAMENTALS_WORKSPACE_EVIDENCE four issuers; two periods; three statements; normalized and filed; summary, source links, export controls, corrupt and absent fallback; standalone projection with missing or mismatched legacy model and missing legacy index; duplicate manifest rejected; DOM harness only');
})().catch(e=>{console.error(e);process.exitCode=1});
"""
        completed = subprocess.run(['node', '-e', harness, str(staging),
                                    str(ROOT / 'CapitalSignal/fundamentals/workspace.js')],
                                   capture_output=True, text=True, timeout=25)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        print(completed.stdout, flush=True)
        with self.assertRaises(FileExistsError):
            export_projection(dest, staging, [pairs[0][1]], '2026-12-19')
        bad_stage = root / 'bad-stage'
        with self.assertRaises(ValueError):
            export_projection(dest, bad_stage, ['0000000000'], '2026-12-19')
        self.assertFalse(bad_stage.exists())
        print('FUNDAMENTALS_PROJECTION_EVIDENCE ' + json.dumps({
            'issuer_count': len(exported['issuers']),
            'bundle_bytes': sum(e['bytes'] for e in exported['issuers']),
            'generation': exported['generation']['sha256'],
            'scope': 'local static staging only; no hosted URL or publication',
        }), flush=True)
        # Release staging must be reproducible from the CLI, including the
        # four explicit reviewed fiscal-price dates (never inferred from ticker).
        import sys
        cli_stage = root / 'website-cli-stage'
        command = [sys.executable, str(ROOT / 'scripts/security_fundamentals_projection.py'),
                   str(dest), str(cli_stage), '--asof', '2026-12-19',
                   '--manifest', manifest['database'] + '.json']
        for _, cik in pairs:
            command += ['--cik', cik, '--price-date', cik + '=' + fiscal_price_dates[cik]]
        run = subprocess.run(command, capture_output=True, text=True, timeout=25)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertEqual(json.loads(run.stdout), exported)
        self.assertEqual({p.name: p.read_bytes() for p in cli_stage.iterdir()},
                         {p.name: p.read_bytes() for p in staging.iterdir()})
        for invalid in ('0001045810=2026-01-23', '0000000000=2026-01-23',
                        '0001045810=20260123', 'not-a-mapping'):
            invalid_dest = root / 'invalid-cli-stage'
            invalid_command = command.copy()
            invalid_command[3] = str(invalid_dest)
            # For malformed-date testing use a distinct selected issuer with
            # no existing mapping; otherwise duplicate validation masks it.
            if invalid == '0001045810=20260123':
                pos = invalid_command.index('0001045810=2026-01-23')
                del invalid_command[pos-1:pos+1]
            run = subprocess.run(invalid_command + ['--price-date', invalid],
                                 capture_output=True, text=True, timeout=10)
            self.assertEqual(run.returncode, 2, run.stdout + run.stderr)
            self.assertFalse(invalid_dest.exists())
        print('FUNDAMENTALS_PROJECTION_CLI_EVIDENCE four reviewed dates; pinned manifest; byte-identical staging; invalid mappings rejected', flush=True)
        # A process pins its validated generation; it never reads a changed pointer
        # during a request. No writes to the snapshot are needed for API operation.
        (dest / 'current.json').write_text('{}')
        self.assertEqual(request('coverage')[1]['generation']['sha256'], manifest['sha256'])
        rollback_app = create_app(dest, manifest['database'] + '.json')
        self.assertTrue(callable(rollback_app))
        self.assertEqual(sf.file_sha256(dest / manifest['database']), manifest['sha256'])
        # Measured WSGI dispatch + JSON only; not a network or production SLA.
        timings = {}
        for route, args in [('search', {'q': 'NVDA'}),
                            ('filed', {'cik': pairs[0][1], 'frequency': 'quarterly'}),
                            ('normalized', {'cik': pairs[0][1], 'frequency': 'quarterly'}),
                            ('history', {'cik': pairs[0][1], 'metric': 'revenue'}),
                            ('multiples', {'cik': pairs[0][1]})]:
            samples = []
            for _ in range(20):
                start = time.perf_counter_ns()
                self.assertEqual(request(route, args)[0], '200 OK')
                samples.append((time.perf_counter_ns() - start) / 1e6)
            samples.sort()
            timings[route] = {'samples': len(samples), 'p50_ms': samples[9], 'p95_ms': samples[18]}
        print('FUNDAMENTALS_API_EVIDENCE ' + json.dumps({
            'scope': 'local WSGI dispatch and JSON encode/decode, not HTTP or production',
            'counts': manifest['counts'], 'bytes': manifest['bytes'], 'timing': timings,
        }, separators=(',', ':')), flush=True)


if __name__ == '__main__':
    unittest.main()
