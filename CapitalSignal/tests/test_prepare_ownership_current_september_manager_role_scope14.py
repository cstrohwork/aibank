import unittest
import prepare_ownership_current_september_manager_role_scope14 as m
from xml.etree import ElementTree as ET

class RoleTest(unittest.TestCase):
    def test_exact_multi_reference(self):
        roles={x:{} for x in ("1","4","6")}
        self.assertEqual(m.tokens(["1,4,6"],roles),["1","4","6"])
        self.assertEqual(m.tokens(["6, 4,1"],roles),["6","4","1"])
        self.assertEqual(m.tokens([],roles),[])
    def test_duplicate_undeclared_and_malformed(self):
        for v in ("1,1","1,9","1,,4","01","1,4,"," 1","0","1;4"):
            with self.subTest(v=v),self.assertRaises(ValueError):m.tokens([v],{"1":{},"4":{}})
    def test_multiple_xpath_references_hold(self):
        with self.assertRaisesRegex(ValueError,"cardinality"):m.tokens(["1","4"],{"1":{},"4":{}})
    def test_combination_not_full_holdings(self):
        ns=m.NS
        xml=f'<edgarSubmission xmlns="{ns[1:-1]}"><headerData><submissionType>13F-HR</submissionType><filerInfo><periodOfReport>09-30-2026</periodOfReport><filer><credentials><cik>0001021944</cik></credentials></filer></filerInfo></headerData><formData><coverPage><reportCalendarOrQuarter>09-30-2026</reportCalendarOrQuarter><reportType>13F COMBINATION REPORT</reportType></coverPage></formData></edgarSubmission>'
        x=ET.fromstring(xml);m.combination_structure(x,"13F-HR","2026-09-30","0001021944")
        with self.assertRaises(ValueError):m.p.strict_structure(x,"13F-HR","2026-09-30","0001021944")
        with self.assertRaises(ValueError):m.combination_structure(ET.fromstring(xml.replace("COMBINATION","HOLDINGS")),"13F-HR","2026-09-30","0001021944")
