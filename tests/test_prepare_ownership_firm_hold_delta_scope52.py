from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import prepare_ownership_firm_hold_delta_scope52 as m


class Gates(unittest.TestCase):
    def setUp(self):
        self.row = dict(accession='x', ordinal=1, reporter_id='cik:1', portfolio_date=m.PERIOD,
                        source_url='src', security_id_candidate='cusip:123', issuer='Example',
                        ledger_filing_date='2026-11-13', quantity='1', value_usd='9007199254740993')
        self.p = dict(lane='firm', accession='x', source_row=1, reporter_id='cik:1',
                      report_period=m.PERIOD, source_url='src', security_id='cusip:123',
                      issuer_name='Example', filing_date='2026-11-13', shares='1.000',
                      value_usd='9007199254740993.000')

    def test_exact(self):
        m.compare(self.p, self.row)
        with self.assertRaises(ValueError):
            m.compare(dict(self.p, value_usd='9007199254740992'), self.row)

    def test_header_day_cannot_silently_replace_market_day(self):
        with self.assertRaises(ValueError):
            m.compare(dict(self.p, filing_date='2026-11-12'), self.row)

    def test_identity(self):
        for k in ('security_id','reporter_id','source_url','report_period','lane','accession'):
            with self.subTest(k=k), self.assertRaises(ValueError):
                m.compare(dict(self.p, **{k:'other'}), self.row)

    def test_ordinal(self):
        for i in (True, 0, -1, 1.0, 1):
            with self.assertRaises(ValueError):
                m.unique([self.p, dict(self.p, source_row=i)])

    def test_separate_accessions(self):
        self.assertEqual(len(m.unique([self.p,dict(self.p,accession='y')])), 2)

    def test_thrive(self):
        self.assertEqual(m.scenario('ambiguous_order','effective'),'preserve_hold_after_enrichment')
        self.assertEqual(m.scenario('ambiguous_order','superseded'),'already_blocked')

    def test_winslow(self):
        self.assertEqual(m.scenario('competing_originals','competing_originals'),'already_blocked')
        with self.assertRaises(ValueError):
            m.scenario('competing_originals','effective')

    def test_addition(self):
        self.assertEqual(m.scenario('effective','effective'),'incremental_hold')
        with self.assertRaises(ValueError):
            m.scenario('effective','unknown_revision')
