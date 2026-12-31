"""Exact shared candidate's Atom parsing across the calendar boundary; no live SEC requests."""
import datetime as dt
import pathlib
import tempfile
import unittest
from unittest import mock
from xml.sax.saxutils import escape
import sec_history as history

def feed(form='N-PX', filed='2026-12-31', update='2027-01-02T01:11:00Z', summary=None, nested=False):
    if summary is None:
        summary=f'Filed: {filed}' if filed is not None else 'no literal filed label'
    markup=summary if nested else escape(summary)
    return f'''<feed xmlns="http://www.w3.org/2005/Atom"><entry>
      <id>urn:tag:accession=0000000003-26-000002</id>
      <title>{form} - FIXTURE ONLY</title>
      <updated>{update}</updated>
      <category term="{form}"/>
      <link href="https://www.sec.gov/Archives/edgar/data/3/000000000326000002/fixture-index.htm"/>
      <summary>{markup}</summary></entry></feed>'''.encode()

class NpxAtomFilingDate(unittest.TestCase):
    def row(self,*a,**kw):
        rows=history.parse_current_feed(feed(*a,**kw))
        self.assertEqual(len(rows),1)
        return rows[0]

    def test_explicit_filed_over_updated_original_and_amendment(self):
        for form in ('N-PX','N-PX/A'):
            r=self.row(form)
            self.assertEqual(r['form'],form)
            self.assertEqual(r['filing_date'],'2026-12-31')
            self.assertEqual(r['filing_date_source'],'atom_summary_filed')
            self.assertFalse(r['filing_date_provisional'])
            self.assertEqual(r['atom_updated'],'2027-01-02T01:11:00Z')

    def test_reverse_boundary_literal_new_year_never_backdated(self):
        r=self.row(filed='2027-01-01',update='2026-12-31T23:59:00Z')
        self.assertEqual(r['filing_date'],'2027-01-01')
        self.assertFalse(r['filing_date_provisional'])

    def test_html_escaped_and_nested(self):
        for nested in (True,False):
            r=self.row(summary='<b>Filed:</b> 2026-12-31',nested=nested)
            self.assertEqual(r['filing_date'],'2026-12-31')
            self.assertFalse(r['filing_date_provisional'])

    def test_missing_invalid_or_conflicting_literal_keeps_identity_provisional(self):
        for summary in ('no filing label','Filed: 2026-02-30','Filed: 2026-12-31 Filed: 2027-01-01','Filed: 2026-12-31 Filed: unknown'):
            r=self.row(summary=summary)
            self.assertEqual(r['accession'],'0000000003-26-000002')
            self.assertEqual(r['filing_date'],'2027-01-02')
            self.assertEqual(r['filing_date_source'],'atom_fallback_unverified')
            self.assertTrue(r['filing_date_provisional'])

    def test_unrelated_form_preserves_existing_behavior_and_schema(self):
        r=self.row('NPORT-P')
        self.assertEqual(r['filing_date'],'2027-01-02')
        self.assertNotIn('filing_date_provisional',r)
        self.assertNotIn('atom_updated',r)

    def test_real_parser_to_catalogue_quarter_and_existing_byte_replay(self):
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d); date=dt.date(2027,1,2)
            q4=root/'history/catalogue/2026Q4.json.gz'
            q1=root/'history/catalogue/2027Q1.json.gz'
            for path in (q4,q1):
                history.save(path,[])
                history.save(path.with_name(path.name.replace('.json.gz','.meta.json')),
                             {'fetched_date':'2027-01-02','filings':0})
            with mock.patch.object(history,'fetch',return_value=feed('N-PX/A')) as f:
                rows,errors=history.catalogue(root,'2026-10-01',date)
                self.assertEqual(errors,[])
                self.assertEqual(f.call_count,1)
                self.assertEqual(len(rows),1)
                self.assertEqual(history.load(q4,[]),rows)
                self.assertEqual(history.load(q1,[]),[])
                before=(q4.read_bytes(),q1.read_bytes())
                again,errors=history.catalogue(root,'2026-10-01',date)
                self.assertEqual(errors,[])
                self.assertEqual(again,rows)
                self.assertEqual(before,(q4.read_bytes(),q1.read_bytes()))
                self.assertEqual(f.call_count,2)
if __name__=='__main__': unittest.main()
