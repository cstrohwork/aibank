"""Regression cases for instrument classification, without retained source dependencies."""
import sys
from pathlib import Path
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from prepare_ownership_firm_additive_scope57 import ACC, classify


def line(c='00370M103', side='', unit='SH', usd='10', leg=0):
    return dict(cusip_reported=c, put_call=side, quantity_unit=unit,
                value_usd=usd, accession=ACC[leg])


class InstrumentTests(unittest.TestCase):
    def test_call_and_ads(self):
        self.assertEqual(classify([line(),line(side='CALL')]),['retained_original','option'])

    def test_reversed(self):
        self.assertEqual(classify([line(side='CALL'),line()]),['option','retained_original'])

    def test_put(self):
        self.assertEqual(classify([line(side='PUT')]),['option'])

    def test_note(self):
        self.assertEqual(classify([line(unit='PRN')]),['non_share'])

    def test_zero(self):
        self.assertEqual(classify([line(usd='0')]),['nonpositive_value'])

    def test_duplicate(self):
        with self.assertRaisesRegex(ValueError,'ambiguous instrument'):
            classify([line(),line(usd='20')])

    def test_same_cusip_other_leg(self):
        with self.assertRaisesRegex(ValueError,'additive overlap'):
            classify([line(side='CALL'),line(leg=1)])

    def test_duplicate_amended(self):
        with self.assertRaisesRegex(ValueError,'additive overlap'):
            classify([line(),line(leg=1)])

    def test_disjoint(self):
        self.assertEqual(classify([line(),line('97717Y527',leg=1)]),['retained_original','new'])


if __name__=='__main__':
    unittest.main()
