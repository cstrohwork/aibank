import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import prepare_ownership_firm_competing_scope53 as s


class Competing(unittest.TestCase):
    def setUp(self):
        self.events=[('a','2026-11-12','2026-11-12T16:00:00-05:00','original'),
                     ('b','2026-11-13','2026-11-12T18:00:00-05:00','original')]
        self.a=dict(accession='a',ordinal=1,reporter_id='cik:0000000001',security_id_candidate='cusip:037833100',
                    quantity='10',value_usd='30',quantity_unit='SH',issuer='EXAMPLE',investment_discretion='SOLE',
                    other_managers=[],put_call='',native_xml_sha256='x',**{'class':'COM'})
        self.b=dict(self.a,accession='b')

    def test_filing_cutoff_before_resolve(self):
        self.assertEqual([x[0] for x in s.asof(self.events,'2026-11-12',list)],['a'])
        self.assertEqual(len(s.asof(self.events,'2026-11-13',list)),2)
        self.assertFalse(s.asof(self.events,'2026-11-11',list))

    def test_repeated_accession(self):
        with self.assertRaisesRegex(ValueError,'duplicate_accession'):
            s.asof(self.events*2,'2026-11-13',list)

    def test_bad_clock(self):
        for stamp in ('2026-11-14T01:00:00-05:00','2026-11-13T09:00:00'):
            with self.assertRaisesRegex(ValueError,'clock'):
                s.asof([('a','2026-11-13',stamp,'original')],'2026-11-13',list)

    def test_no_supersession(self):
        item,=s.compare([self.a],[self.b])
        self.assertEqual(item['comparison'],'equal_reported_tuple')
        self.assertIsNone(item['supersession'])

    def test_voting_or_xml_change(self):
        item,=s.compare([self.a],[dict(self.b,native_xml_sha256='y')])
        self.assertEqual(item['comparison'],'equal_tuple_distinct_xml')

    def test_multiple(self):
        item,=s.compare([self.a,dict(self.a,ordinal=2)],[self.b])
        self.assertEqual(item['comparison'],'unresolved_or_multiple')
        self.assertEqual(item['left_rows'],[1,2])

    def test_option_and_class(self):
        for edits,result in [({'put_call':'CALL'},'option_marker_differs'),
                             ({'class':'CL A'},'identity_or_role_differs'),
                             ({'quantity':'11'},'different_economics')]:
            item,=s.compare([self.a],[dict(self.b,**edits)])
            self.assertEqual(item['comparison'],result)

    def test_immutable(self):
        with tempfile.TemporaryDirectory() as path:
            with self.assertRaisesRegex(ValueError,'immutable'):
                s.build(Path(path),Path(path))

    def test_reject_ambiguous_copy(self):
        f=dict(reporter_id='cik:0000000001',portfolio_date=s.PERIOD,form_number='028-1',
               ordered_xml_digest='x',projected_rows=1)
        with self.assertRaisesRegex(ValueError,'nonunique_peer'):
            list(s.witnesses([f,f,f],[]))

    def test_no_match_on_different_ordinal_xml(self):
        f=dict(reporter_id='cik:0000000001',portfolio_date=s.PERIOD,form_number='028-1',
               ordered_xml_digest='x',projected_rows=0,source_rows=1,form='13F-HR',
               accession='a',accepted_at='2026-11-10')
        g=dict(f,projected_rows=1,accession='b',accepted_at='2026-11-11')
        with self.assertRaisesRegex(ValueError,'peer_xml'):
            list(s.witnesses([f,g],[self.a,dict(self.b,native_xml_sha256='y')]))
