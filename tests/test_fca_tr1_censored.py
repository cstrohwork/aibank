import sys, json, tempfile, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_fca_tr1_censored as a

def fixture(record_id=a.IDS[0],split=False):
    rn,isin,td,nd,pd,issuer,previous=a.INDEXED[record_id]
    from datetime import date
    def source_date(x,fmt):return date.fromisoformat(x).strftime(fmt)
    c=a.CENSOR
    row=lambda *xs:'<tr>'+''.join('<td>'+x+'</td>' for x in xs)+'</tr>'
    before=''.join('<p>'+x+'</p>' for x in [
        'RNS Number : '+rn,issuer,source_date(pd,'%d %B %Y'),
        'TR-1: Standard form for notification of major holdings','ISIN',isin,
        'Issuer Name',issuer,'3. Details of person subject to the notification obligation',
        'Name','JPMorgan Chase &amp; Co.','5. Date on which the threshold was crossed or reached',
        source_date(td,'%d-%b-%Y'),'6. Date on which Issuer notified',source_date(nd,'%d-%b-%Y')])
    prev=row('Position of' if split else 'Position of previous notification (if applicable)',*previous,'')
    if split:prev+=row('previous notification (if applicable)','','','','')
    return ('<html><body>'+before+'<table>'+
        row('Resulting situation on the date on which threshold was crossed or reached',c,c,c,c)+prev+
        row('Class/Type of shares ISIN code(if possible)','Number direct','Number indirect','% direct','% indirect')+
        row(isin,'',c,'',c)+row('Sub Total 8.A',c,c)+
        row('Sub Total 8.B1','','','')+row('Sub Total 8.B2','','','')+'</table></body></html>').encode()

class CensoredTests(unittest.TestCase):
    def parse(self,b,record=a.IDS[0]):
        return a.parsed_facts(b,record,'2026-12-24T14:00:00+00:00')
    def test_censors_and_distinct_dates_and_replay(self):
        f=self.parse(fixture())
        self.assertTrue(all(f[k] is None for k in a.KEYS))
        self.assertEqual(f['current_censor_status']['total_voting_rights'],a.CENSOR)
        self.assertIn('direct_voting_rights',f['current_blank_fields'])
        self.assertEqual(f['previous_notification_instrument_pct'],'0.000000')
        self.assertEqual(f['threshold_crossing_date'],'2026-12-08')
        self.assertEqual(f['source_document_publication_date'],'2026-12-10')
        self.assertTrue(all(f[k] is None for k in ('portfolio_as_of_date','trade_date',
           'original_public_filing_date','latest_position_specific_amendment_date')))
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); one=a.stage(f,root); self.assertEqual(one,a.stage(f,root))
            bundle=(root/one['manifest_path']).parent
            p=json.loads((bundle/'positions.jsonl').read_text())
            self.assertIsNone(p['shares']);self.assertIsNone(p['native_currency'])
            self.assertIsNone(p['ultimate_parent_id']);self.assertIsNone(p['total_voting_pct'])
            self.assertEqual(p['previous_notification_instrument_pct'],'0.000000')
            self.assertIn('withheld',p['aggregation_eligibility'])
            self.assertEqual(p['current_censor_status'],f['current_censor_status'])
    def test_split_and_censor_validation(self):
        f=self.parse(fixture(a.IDS[1],split=True),a.IDS[1])
        self.assertEqual(f['previous_notification_total_pct'],'6.530466')
        for replacement in (b'0.000000',b'',b'less than 5%'):
            with self.assertRaises(a.StageError):self.parse(fixture().replace(a.CENSOR.encode(),replacement,1))
        f['total_voting_rights']='0'
        with self.assertRaises(a.StageError):a.validate_indexed_facts(f)
    def test_duplicate_class_or_prior_figures_rejected(self):
        b=fixture(); row=b'<tr><td>VGG59Y661097</td><td></td><td>Below minimum threshold</td><td></td><td>Below minimum threshold</td></tr>'
        with self.assertRaises(a.StageError):self.parse(b.replace(row,row+row))
        with self.assertRaises(a.StageError):self.parse(b.replace(b'5.064560',b'5.000000',1))
    def test_disjoint_notice_ids(self):
        self.assertEqual(len(set(a.PRIOR_IDS)),103)
        self.assertFalse(set(a.IDS)&set(a.PRIOR_IDS))
if __name__=='__main__':unittest.main()
