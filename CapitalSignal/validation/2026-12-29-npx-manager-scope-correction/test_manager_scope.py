import unittest,xml.etree.ElementTree as ET
from manager_scope import review_cover,review_ballot,read_documents,COVER_NS,BALLOT_NS
def cover(count='1',defs='<investmentManagers><serialNo>1</serialNo><name>A</name></investmentManagers>'):
    return review_cover(ET.fromstring(f'<edgarSubmission xmlns="{COVER_NS}"><formData><summaryPage>{f"<otherIncludedManagersCount>{count}</otherIncludedManagersCount>" if count is not None else ""}<otherManagers2>{defs}</otherManagers2></summaryPage></formData></edgarSubmission>'))
def ballot(body,c=None):
    return review_ballot(ET.fromstring(f'<proxyTable xmlns="{BALLOT_NS}">{body}</proxyTable>'),cover() if c is None else c)
def nested(t):return f'<voteManager><otherManagers><otherManager>{t}</otherManager></otherManagers></voteManager>'
def statuses(x):return [v['status'] for v in x['references']]
class Tests(unittest.TestCase):
    def test_nested_unique(self):self.assertEqual(statuses(ballot(nested('1'))),['unique_accession_declaration_only'])
    def test_flat_unique(self):self.assertEqual(statuses(ballot('<voteManager>1</voteManager>')),['unique_accession_declaration_only'])
    def test_zero_declaration(self):self.assertEqual(statuses(ballot(nested('8'),cover('0',''))),['missing_accession_declaration'])
    def test_cross_accession(self):self.assertEqual(statuses(ballot(nested('1'),cover('0',''))),['missing_accession_declaration'])
    def test_count_conflict(self):self.assertEqual(statuses(ballot(nested('1'),cover('2'))),['cover_conflict'])
    def test_duplicate_definition(self):
        d='<investmentManagers><serialNo>1</serialNo><name>B</name></investmentManagers>'
        self.assertEqual(statuses(ballot(nested('1'),cover('2',d+d))),['ambiguous_sequence'])
    def test_missing_count(self):self.assertEqual(statuses(ballot(nested('1'),cover(None))),['cover_conflict'])
    def test_duplicate_refs(self):
        x=ballot('<voteManager><otherManagers><otherManager>1</otherManager><otherManager>1</otherManager></otherManagers></voteManager>')
        self.assertEqual(statuses(x),['ballot_conflict']*2);self.assertEqual(len(x['references']),2)
    def test_mixed(self):self.assertEqual(statuses(ballot('<voteManager>1<otherManagers><otherManager>1</otherManager></otherManagers></voteManager>')),['invalid_reference','ballot_conflict'])
    def test_malformed(self):
        for t in ['0','01','-1','1.0','1e0','', '1234567890']:self.assertEqual(statuses(ballot(nested(t))),['invalid_reference'])
    def test_wrong_path(self):self.assertEqual(statuses(ballot('<foo><otherManager>1</otherManager></foo>')),['invalid_reference'])
    def test_wrong_ns(self):self.assertEqual(statuses(ballot('<voteManager xmlns="urn:bad">1</voteManager>')),['invalid_reference'])
    def test_empty_group(self):self.assertIn('invalid_other_managers_container',ballot('<voteManager><otherManagers/></voteManager>')['problems'])
    def test_missing_manager_not_inferred(self):self.assertEqual(ballot('')['references'],[])
    def test_zero_admission(self):self.assertEqual(ballot(nested('1'))['annual_admissions'],0)
    def test_dtd(self):
        with self.assertRaises(ValueError):read_documents(b'<XML><!DOCTYPE d [<!ENTITY a "bad">]><d>&a;</d></XML>')
if __name__=='__main__':unittest.main(verbosity=2)
