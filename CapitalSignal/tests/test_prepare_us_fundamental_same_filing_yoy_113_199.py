import unittest
from pathlib import Path
from unittest.mock import patch
import prepare_us_fundamental_same_filing_yoy_113_199 as m
class FinalScopeTests(unittest.TestCase):
    def test_prior_overlap(self):
        def roster(n,k,offset):
            cs=[str(i) for i in range(offset,offset+n)];return {'cohorts':[{'path':str(i),'ciks':cs[i::k]} for i in range(k)]}
        with self.assertRaisesRegex(ValueError,'prior overlapping CIK'):
            m.verify_scope([roster(308,79,0),roster(356,90,1)],[])
        with self.assertRaisesRegex(ValueError,'overlapping prior/new CIK'):
            m.verify_scope([roster(308,79,0),roster(356,90,308)],[roster(45,12,100),{},{},{}])
    def test_source_cutoff_and_restore(self):
        prior=m.core.ASOF
        def stub(*args):
            self.assertEqual(m.core.ASOF,'2026-12-27');return {'as_of':m.core.ASOF,'rows':[{'as_of':m.core.ASOF}]}
        with patch.object(m.core,'cohort',stub):
            c=m.source_cohort(Path('.'),Path('.'),{'path':'x'},m.SOURCES[0])
        self.assertEqual(c['rows'][0]['as_of'],'2026-12-27');self.assertEqual(m.core.ASOF,prior)
    def test_cannot_relabel_date(self):
        with patch.object(m.core,'cohort',return_value={'as_of':'2026-12-28','rows':[{'as_of':'2026-12-28'}]}):
            with self.assertRaisesRegex(ValueError,'source cutoff consistency'):
                m.source_cohort(Path('.'),Path('.'),{'path':'x'},m.SOURCES[0])
        self.assertEqual(m.core.ASOF,'2026-12-28')
