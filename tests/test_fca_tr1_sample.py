import sys,unittest,tempfile,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_fca_tr1_sample as s

ID=s.IDS[0];NOW='2026-12-23T16:05:00Z'
def fixture():
    return b'''<html><body><p>RNS Number : 1234G</p><p>Example Issuer</p><p>08 December 2026</p>
<h1>TR-1: Standard form for notification of major holdings</h1>
<p>1. Issuer Details</p><p>ISIN</p><p>GB00B0SWJX34</p><p>Issuer Name</p><p>Example Issuer</p>
<p>3. Details of person subject to the notification obligation</p><p>Name</p><p>BlackRock, Inc.</p>
<p>5. Date on which the threshold was crossed or reached</p><p>04-Dec-2026</p>
<p>6. Date on which Issuer notified</p><p>07-Dec-2026</p>
<table><tr><td>Resulting situation on the date on which threshold was crossed or reached</td><td>5.05</td><td>2.79</td><td>7.84</td><td>37577278</td></tr></table>
<p>Class/Type of shares ISIN code(if possible)</p>
<table><tr><td>GB00B0SWJX34</td><td></td><td>24138668</td><td></td><td>5.05</td></tr>
<tr><td>Sub Total 8.A</td><td>24138668</td><td>5.05%</td></tr>
<tr><td>Sub Total 8.B1</td><td></td><td>10333722</td><td>2.15%</td></tr>
<tr><td>Sub Total 8.B2</td><td></td><td>3104888</td><td>0.64%</td></tr></table>
<p>PRIVATE_CONTACT_FIXTURE do not distribute</p></body></html>'''
class TestFcaSample(unittest.TestCase):
    def test_dates_and_independent_table(self):
        f=s.parsed_facts(fixture(),ID,NOW)
        self.assertEqual(f['threshold_crossing_date'],'2026-12-04')
        self.assertEqual(f['source_document_publication_date'],'2026-12-08')
        self.assertEqual(f['issuer_notified_date'],'2026-12-07')
        for k in ('portfolio_as_of_date','original_public_filing_date','latest_position_specific_amendment_date','trade_date','direct_voting_rights'):
            self.assertIsNone(f[k])
        self.assertEqual(f['indirect_voting_rights'],'24138668')
        self.assertEqual(f['rights_component_minus_total'],'0')
        self.assertNotIn('PRIVATE_CONTACT_FIXTURE',json.dumps(f))
    def test_rns_header_date_with_narrative_and_rejects_other_dates(self):
        # Date in header is explicitly separate from the issuer's narrative.
        date=b'<p>08 December 2026</p>'
        narrative=b'<p>Issuer received the notification on 07 December 2026.</p><p>Notification of major holdings</p>'
        actual=s.parsed_facts(fixture().replace(date,date+narrative),ID,NOW)
        self.assertEqual(actual['source_document_publication_date'],'2026-12-08')
        duplicate=s.parsed_facts(fixture().replace(date,date+date),ID,NOW)
        self.assertEqual(duplicate["source_document_publication_date"],"2026-12-08")
        for invalid in (
            fixture().replace(date,narrative),
            fixture().replace(date,date+b'<p>09 December 2026</p>'),
            fixture().replace(date,date+date+date),
            fixture().replace(date,date+date+b"<p><span>09</span><span> December </span><span>2026</span></p>"),
            fixture().replace(date,b"<p>31 November 2026</p>"*2),
            fixture().replace(b'<p>RNS Number : 1234G</p>',b''),
            fixture().replace(b'<p>RNS Number : 1234G</p>',b'<p>RNS Number : 1234G</p><p>RNS Number : 9999H</p>'),
            fixture().replace(date,b'<p>31 November 2026</p>'),
            fixture().replace(date,b'').replace(b'<p>RNS Number : 1234G</p>',date+b'<p>RNS Number : 1234G</p>'),
        ):
            with self.assertRaises(s.StageError):
                s.parsed_facts(invalid,ID,NOW)
    def test_date_failure_diagnostic_contains_counts_not_header_prose(self):
        date=b'<p>08 December 2026</p>'
        for altered,diagnostic in (
            (fixture().replace(date,b'<p>PRIVATE_HEADER_MARKER</p>'),
             'standalone=0, distinct_valid_days=0, split_candidates=0'),
            (fixture().replace(date,b'<p><span>08</span><span> December </span><span>2026</span></p>'),
             'standalone=0, distinct_valid_days=0, split_candidates=1'),
            (fixture().replace(date,date+date+date),
             'standalone=3, distinct_valid_days=1, split_candidates=0'),
            (fixture().replace(date,date+b'<p>09 December 2026</p>'),
             'standalone=2, distinct_valid_days=2, split_candidates=0'),
        ):
            with self.assertRaises(s.StageError) as caught:
                s.parsed_facts(altered,ID,NOW)
            self.assertIn(diagnostic,str(caught.exception))
            self.assertNotIn('PRIVATE_HEADER_MARKER',str(caught.exception))
    def test_different_totals_preserved_and_mismatch_fails_closed(self):
        f=s.parsed_facts(fixture().replace(b'37577278',b'37577279'),ID,NOW)
        self.assertEqual(f['rights_component_minus_total'],'-1')
        self.assertIn('reported_total_rights_vs_component_residual_preserved',f['quarantine_reasons'])
        for bad in (fixture().replace(b'GB00B0SWJX34',b'JE00BJXN4P16',1),
                    fixture().replace(b'BlackRock, Inc.',b'Personal holder'),
                    fixture().replace(b'24138668</td><td>5.05%',b'24138669</td><td>5.05%')):
            with self.assertRaises(s.StageError):s.parsed_facts(bad,ID,NOW)
    def test_indexed_facts_mismatch_and_disjoint_selection(self):
        self.assertEqual(len(s.IDS),6)
        self.assertEqual(len(set(s.PRIOR_IDS)),97)
        self.assertFalse(set(s.IDS)&set(s.PRIOR_IDS))
        f=dict(zip(('rns_number','reported_isin','threshold_crossing_date','issuer_notified_date','source_document_publication_date','total_voting_rights','total_voting_pct'),s.INDEXED_EXPECTED[ID]))
        f['record_id']=ID
        f.update(dict(zip(('reported_issuer_name','reported_notifier_name'),s.INDEXED_NAMES[ID])))
        f.update(s.INDEXED_COMPONENTS[ID])
        self.assertTrue(s.validate_indexed_facts(f))
        f['section7_attached_pct']='999'
        with self.assertRaises(s.StageError):s.validate_indexed_facts(f)
        f.update(s.INDEXED_COMPONENTS[ID])
        f['source_document_publication_date']='2026-12-02'
        with self.assertRaises(s.StageError):s.validate_indexed_facts(f)
    def test_receipt_error_redaction(self):
        for e in (s.StageError("unsupported disclosed date: PRIVATE_HEADER_MARKER"), ValueError("PRIVATE_HEADER_MARKER")):
            self.assertNotIn('PRIVATE_HEADER_MARKER',s.safe_failure(e))
        diagnostic='missing or ambiguous standalone RNS publication date (header_tokens=3, standalone=0, distinct_valid_days=0, split_candidates=1)'
        self.assertEqual(s.safe_failure(s.StageError(diagnostic)),diagnostic)
    def test_replay_and_redacted_only(self):
        with tempfile.TemporaryDirectory() as td:
            o=Path(td);f=s.parsed_facts(fixture(),ID,NOW)
            r=s.stage(f,o);self.assertEqual(r,s.stage(f,o));b=(o/r['manifest_path']).parent
            self.assertEqual(r['counts']['quarantined'],1);self.assertFalse(list(o.rglob('*.html')))
            pos=json.loads((b/'positions.jsonl').read_text())
            self.assertIsNone(pos['shares']);self.assertIsNone(pos['ultimate_parent_id'])
            self.assertIsNone(pos['portfolio_as_of_date'])
            self.assertNotIn('PRIVATE_CONTACT_FIXTURE',(b/'source.json').read_text())
            (b/'positions.jsonl').write_text('tampered')
            with self.assertRaises(s.StageError):s.stage(f,o)
if __name__=='__main__':unittest.main()
