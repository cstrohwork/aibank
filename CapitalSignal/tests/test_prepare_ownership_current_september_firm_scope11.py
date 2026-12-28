import unittest
from copy import deepcopy
from xml.etree import ElementTree as ET
import prepare_ownership_current_september_firm_scope11 as m

def role_tree():
    root=ET.fromstring(f'''<edgarSubmission xmlns="{m.NS[1:-1]}">
      <headerData><filerInfo><filer><credentials><cik>0000000001</cik></credentials></filer></filerInfo></headerData>
      <formData><summaryPage><otherIncludedManagersCount>1</otherIncludedManagersCount><otherManagers2Info>
      <otherManager2><sequenceNumber>1</sequenceNumber><otherManager><cik>0000000002</cik><name>Other Manager</name></otherManager></otherManager2>
      </otherManagers2Info></summaryPage></formData></edgarSubmission>''')
    return root,root.find(".//"+m.NS+"credentials"),root.find(".//"+m.NS+"summaryPage")

class RoleTest(unittest.TestCase):
    def test_distinct_manager_is_not_filer(self):
        root,cred,summary=role_tree()
        self.assertEqual(m.manager_ciks(root,cred,summary,"0000000001"),{"1":{"cik":"0000000002","name":"Other Manager"}})
    def test_incorrect_filer_rejected(self):
        root,cred,summary=role_tree()
        with self.assertRaisesRegex(ValueError,"exact_filer_cik"):m.manager_ciks(root,cred,summary,"0000000002")
    def test_unscoped_cik_rejected(self):
        root,cred,summary=role_tree();ET.SubElement(root,m.NS+"cik").text="0000000003"
        with self.assertRaisesRegex(ValueError,"unscoped_primary_cik"):m.manager_ciks(root,cred,summary,"0000000001")
    def test_duplicate_sequence_rejected(self):
        root,cred,summary=role_tree();group=summary.find(m.NS+"otherManagers2Info")
        group.append(deepcopy(group[0]));summary.find(m.NS+"otherIncludedManagersCount").text="2"
        with self.assertRaisesRegex(ValueError,"manager_sequence"):m.manager_ciks(root,cred,summary,"0000000001")
    def test_included_manager_count_rejected(self):
        root,cred,summary=role_tree();summary.find(m.NS+"otherIncludedManagersCount").text="2"
        with self.assertRaisesRegex(ValueError,"manager_record_count"):m.manager_ciks(root,cred,summary,"0000000001")
    def test_filer_cik_in_other_role_rejected(self):
        root,cred,summary=role_tree();summary.find(".//"+m.NS+"cik").text="0000000001"
        with self.assertRaisesRegex(ValueError,"manager_cik_conflict"):m.manager_ciks(root,cred,summary,"0000000001")
    def test_wrong_group_scope_rejected(self):
        root,cred,summary=role_tree();ET.SubElement(root,m.NS+"otherManagers2Info")
        with self.assertRaisesRegex(ValueError,"manager_group_scope"):m.manager_ciks(root,cred,summary,"0000000001")

class HandoffTest(unittest.TestCase):
    def setUp(self):
        self.row={"holds":[],"security_id_candidate":"cusip:037833100","class":"COM","quantity_unit":"SH",
                  "quantity":"10","value_usd":"100","put_call":"","other_managers":[]}
        self.catalog={"cusip:037833100":["security","cusip:037833100","AAPL",0,0,"AAPL"]}
    def test_common_share_candidate(self):
        self.assertEqual(m.disposition(self.row,self.catalog),[])
    def test_option_manager_generic_class_and_duplicates_held(self):
        self.row.update({"put_call":"PUT","other_managers":["1"],"class":"Stock","holds":["multiple_same_source_instrument_lines"]})
        self.assertEqual(set(m.disposition(self.row,self.catalog)),{"option_not_common_equity","included_manager_scope_requires_review",
           "not_explicit_common_share_class","multiple_same_source_instrument_lines"})
    def test_no_manufactured_quantity(self):
        self.row["quantity"]="NaN"
        self.assertIn("nonpositive_quantity_or_value",m.disposition(self.row,self.catalog))
    def test_snapshot_exact_and_amendment(self):
        n={"source":"source","holdings":[{"shares":1}]}
        s={**deepcopy(n),"source_filings":["source"],"amendment_review_required":False}
        m.verify_snapshot(n,s)
        s["amendment_review_required"]=True
        with self.assertRaisesRegex(ValueError,"selected_lineage_hold"):m.verify_snapshot(n,s)
        s["amendment_review_required"]=False;s["holdings"][0]["shares"]=2
        with self.assertRaisesRegex(ValueError,"selected_normalized_drift"):m.verify_snapshot(n,s)
    def test_prior_scope_missing_or_competing(self):
        x={a:dict(accession=a,cik=v[0],status="archived",form="13F-HR",filing_date="2026-11-16",
                  release_asset_sha256=m.SHARD,normalized_files=[f"history/normalized/13f/{a}.json.gz"]) for a,v in m.SCOPE.items()}
        self.assertEqual(m.scope_lineage(x),x)
        first=next(iter(x));x["amendment"]={**x[first],"form":"13F-HR/A"}
        with self.assertRaisesRegex(ValueError,"prior_ledger_competing_or_missing_scope"):m.scope_lineage(x)
        del x["amendment"];del x[first]
        with self.assertRaisesRegex(ValueError,"prior_ledger_competing_or_missing_scope"):m.scope_lineage(x)
    def test_no_effective_trade_or_canonical_dates(self):
        row={**self.row,"accession":"fixture","ordinal":1,"reporter_id_candidate":"cik:0000000001","issuer":"APPLE INC",
             "investment_discretion":"SOLE","portfolio_date":"2026-09-30","public_filing_date":"2026-11-16","accepted_at":"2026-11-16T12:00:00-05:00",
             "source_sha256":"raw","normalized_git_blob":"cache","normalized_ordinal_sha256":"ordinal","raw_source_ordinal_xml_sha256":"xml"}
        r=m.projection(row,{"source_uri":"source"},self.catalog)
        self.assertFalse(r["canonical_eligible"])
        for k in ("trade_date","effective_date","latest_position_specific_update"):self.assertIsNone(r[k])
        self.assertEqual(r["first_public_disclosure_candidate"],"2026-11-16")
        self.assertIn("latest_lineage",r["admission_status"])

if __name__=="__main__":unittest.main()
