import unittest
from decimal import Decimal as D
from npx_held_conflict_triage import bucket
class TriageTest(unittest.TestCase):
    def test_distinct_exact_diagnostics(self):
        cases=[('0',['1083'],'zero_reported_positive_split'),('5000',['0'],'positive_reported_zero_split'),
               ('1574233.56',['1574211.0','22.560000000000002'],'sub_nano_absolute_difference'),
               ('30',['30','30'],'every_split_equals_reported_total'),('17',['1755'],'remaining_split_excess'),
               ('285018',['183747'],'remaining_split_shortfall')]
        for t,s,w in cases:self.assertEqual(bucket(D(t),[D(x) for x in s]),w)
    def test_fail_closed(self):
        for a,b in [(D('10'),[D('10')]),(D('10'),[]),(D('10'),[D('-1')])]:
            with self.assertRaises(ValueError):bucket(a,b)
if __name__=='__main__':unittest.main()
