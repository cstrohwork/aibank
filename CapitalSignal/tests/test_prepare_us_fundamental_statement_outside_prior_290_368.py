import unittest
from unittest.mock import patch
import prepare_us_fundamental_statement_outside_prior_290_368 as m
class FinalCensusTests(unittest.TestCase):
    def test_tail_is_not_padded(self):
        batches=m.partitions(list(range(314)))
        self.assertEqual(len(batches),79)
        self.assertEqual(batches[-1],[312,313])
        self.assertEqual(sum(batches,[]),list(range(314)))
    def test_final_census(self):
        pool=[{"cik":str(i)} for i in range(1022)]
        prior=[x["cik"] for x in pool[:708]]
        result=m.complete_census(pool,prior,pool[708:])
        self.assertEqual(result["remaining_unscreened"],0)
        self.assertIsNone(result["approved_us_eligible_denominator"])
        for broken in (pool[708:-1], pool[709:]+pool[708:709], pool[708:-1]+pool[708:709]):
            with self.assertRaisesRegex(ValueError,"screened_pool_complete"):
                m.complete_census(pool,prior,broken)
    def test_duplicate_pool_rejected(self):
        pool=[{"cik":str(i)} for i in range(1021)]+[{"cik":"0"}]
        with self.assertRaisesRegex(ValueError,"pool_unique"):
            m.complete_census(pool,[],pool)
    def test_oversize_or_empty_scope(self):
        for scope in ([],list(range(315))):
            with self.assertRaisesRegex(ValueError,"bounded_scope"):
                m.partitions(scope)
