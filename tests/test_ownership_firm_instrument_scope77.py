import unittest
from hashlib import sha256
from scripts.prepare_ownership_firm_instrument_scope77 import DATE, Route, line, match, screen


class InstrumentGate(unittest.TestCase):
    def setUp(self):
        self.row = ['cusip:037833100', 'X', 'cik:1', 'Y', '23.00', '0', 'a', 2,
                    '2026-11-12', 'src', DATE, 'original', None, None, None, None]
        self.x = dict(cusip='037833100', reporter_id='cik:1', shares='23', value=0,
                      source_line_sha256=None)
        self.filing = dict(filed='2026-11-12', source='src')

    def test_tokens(self):
        for cls, ok in [('CALL OPTION', True), ('Covered Call', True), ('CALLABLE', False),
                        ('put', True), ('output', False)]:
            self.assertEqual(screen({'class':cls,'put_call':'','share_type':'SH'}), ok)
        self.assertFalse(screen({'class':'CALL','put_call':'CALL','share_type':'SH'}))
        self.assertFalse(screen({'class':'PUT','put_call':'','share_type':'PRN'}))

    def test_unflagged_zero_literal(self):
        match(self.x, self.filing, self.row, 'h', None)
        self.assertFalse(self.x['valuation_flag'])
        self.assertEqual(self.x['disposition'], 'instrument_review')
        with self.assertRaises(ValueError):
            match(self.x, self.filing, self.row, 'h', None)

    def test_tuple_drift(self):
        for i, value in [(0,'cusip:67066G104'),(2,'cik:2'),(4,'24'),(5,'1'),
                         (8,'2026-11-13'),(9,'wrong'),(10,'2026-06-30'),(11,'restatement')]:
            r = self.row.copy()
            r[i] = value
            with self.assertRaises(ValueError):
                match(self.x.copy(), self.filing, r, 'h', None)

    def test_invalid_identity(self):
        self.row[0] = 'cusip:037833101'
        with self.assertRaises(ValueError):
            match(dict(self.x,cusip='037833101'), self.filing, self.row, 'h', None)

    def test_raw_valuation_overlap(self):
        self.x.update(raw_witness={'existing_valuation_flag': True}, source_line_sha256='h')
        for flag in (None, ['cik:1', self.row[0], 'stale']):
            with self.assertRaises(ValueError):
                match(self.x, self.filing, self.row, 'h', flag)
        match(self.x, self.filing, self.row, 'h', ['cik:1', self.row[0], 'h'])

    def test_full_route(self):
        k = self.row[0]
        payload = line(self.row[:11]+[None]*4)
        frames, edge = [], None
        for offset, n in [(0,137),(137,1)]:
            pin = sha256(line(['scope65/v1',['firm',DATE,'security_id',k],137,offset,edge])
                         + payload*n).hexdigest()
            edge = ['cik:1','a',2]
            frames.append([n,edge,pin])
        route = Route('security_id', k, dict(rows=138,ranges=[138,0,0],frames=frames))
        for i in range(137):
            route.add(0, self.row, False)
        with self.assertRaises(ValueError):
            route.finish()
        self.assertEqual(route.add(0,self.row,True), [1,0])
        self.assertEqual(route.finish()['hits'], [[],[[0,'a',2]]])
        self.assertEqual(route.finish()['before_paging'], 'hold_common_equity_use')

    def test_reject_frame_change(self):
        route = Route('security_id', self.row[0], {'frames':[[1,['cik:1','a',2],'bad']]})
        with self.assertRaises(ValueError):
            route.add(0, self.row, True)
