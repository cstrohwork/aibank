"""Candidate source-scoped manager extraction; canonical parser untouched."""
import pathlib,sys,unittest,xml.etree.ElementTree as ET
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
import npx_manager_reference_review as r
import npx_voting as v

class ManagerReferenceReviewTest(unittest.TestCase):
    def test_nested_exact_path_and_scope_no_inference(self):
        node=ET.fromstring('''<proxyTable xmlns="urn:source"><voteManager><otherManagers><otherManager>8</otherManager><otherManager>08</otherManager><otherManager>8</otherManager></otherManagers></voteManager><unrelated><otherManager>9</otherManager></unrelated></proxyTable>''')
        self.assertEqual(r.proposed_manager_references(node),['08','8'])
        self.assertEqual(v.values(node,'voteManager'),[])
        self.assertEqual(r.proposed_manager_references(ET.fromstring('<proxyTable/>')),[])
    def test_legacy_text_and_wrong_nested_path(self):
        node=ET.fromstring('<proxyTable><voteManager>LEGACY</voteManager><voteManager><wrong><otherManager>8</otherManager></wrong></voteManager><voteManager><otherManagers><otherManager> </otherManager></otherManagers></voteManager></proxyTable>')
        self.assertEqual(r.proposed_manager_references(node),['LEGACY'])
    def test_prior_exact_knott_fixture_preserves_reference_without_admission(self):
        p=pathlib.Path(__file__).parent/'fixtures/npx_reconciliation/knott-45.xml';node=ET.parse(p).getroot()
        self.assertEqual(v.proposal(node,45)[4],[])
        self.assertEqual(r.proposed_manager_references(node),['1'])
    def test_other_accession_isolation(self):
        original=ET.fromstring('<proxyTable><voteManager><otherManagers><otherManager>8</otherManager></otherManagers></voteManager></proxyTable>')
        restated=ET.fromstring('<proxyTable/>')
        self.assertEqual(r.proposed_manager_references(original),['8'])
        self.assertEqual(r.proposed_manager_references(restated),[])
        self.assertEqual(r.proposed_manager_references(original),['8'])

if __name__=='__main__':unittest.main()
