import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from scripts import prepare_ownership_firm_units_scope71 as u


class UnitReview(unittest.TestCase):
    def setUp(self):
        self.line = ['cusip:000000001', '', 'cik:0000000001', '', '2.000000000000',
                     '3.000000000000', '', 1, '', '', '2026-09-30', 'original'] + [None]*4

    def test_pin(self):
        with TemporaryDirectory() as folder:
            f = Path(folder)/'source'
            f.write_bytes(b'changed')
            with self.assertRaises(ValueError):
                u.checked(f, '0'*64)

    def test_domain(self):
        self.line[2] = 'series:S01'
        with self.assertRaises(ValueError):
            u.price(self.line)

    def test_period(self):
        self.line[10] = '2026-06-30'
        with self.assertRaises(ValueError):
            u.price(self.line)

    def test_exact(self):
        self.assertEqual(u.price(self.line), 1500000000)
        self.assertEqual(u.amount('9007199254740993.000000000001'), 9007199254740993000000000001)

    def test_negative(self):
        with self.assertRaises(ValueError):
            u.amount('-1.000000000000')

    def test_peer_floor(self):
        self.assertIsNone(u.reference([100]*19))
        self.assertEqual(u.reference([100]*15+[102]+[104]*4), (100,16,20))
        self.assertIsNone(u.reference([100]*15+[103]*5))

    def test_missing(self):
        self.assertEqual(u.classify(100,None),'no_consensus')
        for index,why in [(5,'zero_value'),(4,'zero_quantity')]:
            self.line[index] = '0.000000000000'
            self.assertEqual(u.classify(u.price(self.line),None),why)

    def test_low(self):
        for n in [95,100,105]:
            self.assertEqual(u.classify(n,(100000,)), 'low_1000')
        for n in [94,106,100000]:
            self.assertEqual(u.classify(n,(100000,)), 'outside_bands')

    def test_high(self):
        for n in [95000,100000,105000]:
            self.assertEqual(u.classify(n,(100,)), 'high_1000')
        for n in [94999,105001,100]:
            self.assertEqual(u.classify(n,(100,)), 'outside_bands')

    def fixture(self):
        self.line[6:10] = ['agent-accession', 1, '2026-11-10', 'source']
        self.line[11] = 'add'
        return dict(form='13F-HR/A', amendment_type='NEW HOLDINGS',
                    manager_cik='0000000001', accession='agent-accession',
                    filing_date='2026-11-10', source='source', report_date='2026-09-30',
                    holdings=[dict(share_type='SH', put_call='', cusip='000000001',
                                   shares='2', value_usd=3)])

    def test_no_rescale(self):
        d = self.fixture()
        u.match(d, self.line)
        d['holdings'][0]['value_usd'] = 3000
        with self.assertRaises(ValueError):
            u.match(d, self.line)

    def test_revision(self):
        d = self.fixture()
        d['amendment_type'] = 'RESTATEMENT'
        with self.assertRaises(ValueError):
            u.match(d, self.line)

    def test_manager(self):
        d = self.fixture()
        d['manager_cik'] = '0000000002'
        with self.assertRaises(ValueError):
            u.match(d, self.line)

    def test_ordinal(self):
        d = self.fixture()
        self.line[7] = 0
        with self.assertRaises(ValueError):
            u.match(d, self.line)

    def test_option(self):
        d = self.fixture()
        d['holdings'][0]['put_call'] = 'Call'
        with self.assertRaises(ValueError):
            u.match(d, self.line)

    def test_normalized_pin(self):
        with TemporaryDirectory() as folder:
            with self.assertRaises(ValueError):
                u.load_normalized(Path(folder))
