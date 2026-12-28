import unittest,xml.etree.ElementTree as ET
from npx_held_row_review_readback import independently_check_identity
class IdentityReadbackTest(unittest.TestCase):
    def test_exact_header_and_cover_representation(self):
        raw=(b'<SEC-HEADER>\nCENTRAL INDEX KEY: 0000850027\nACCESSION NUMBER: 0000850027-26-000020\n'
             b'CONFORMED SUBMISSION TYPE: N-PX\nFILED AS OF DATE: 20260820\nCONFORMED PERIOD OF REPORT: 20260820\n</SEC-HEADER>')
        def cover(cik='000850027',period='08/20/2026'):
            return [ET.fromstring(f'<edgarSubmission><cik>{cik}</cik><submissionType>N-PX</submissionType><periodOfReport>{period}</periodOfReport><reportType>FUND VOTING REPORT</reportType></edgarSubmission>')]
        source={'cik':'0000850027','form':'N-PX'}
        witness={'sec_header_cik':'0000850027','cover_cik_as_filed':'000850027','archive_cik':'0000850027','leading_zero_normalized':True}
        rec={'cik':'0000850027','form':'N-PX','accession':'0000850027-26-000020','filing_date':'2026-08-20','source_report_period':'2026-08-20',
             'source_report_type':'FUND VOTING REPORT','amendment_type':None,'source_identity_witness':witness}
        self.assertEqual(independently_check_identity(raw,cover(),source,rec),witness)
        for changed in (cover('000850028'),cover('00000850027'),cover('000850027','06/30/2026')):
            with self.assertRaises(AssertionError):independently_check_identity(raw,changed,source,rec)
        with self.assertRaises(AssertionError):independently_check_identity(raw.replace(b'0000850027\n',b'0000850028\n'),cover(),source,rec)
if __name__=='__main__':unittest.main()
