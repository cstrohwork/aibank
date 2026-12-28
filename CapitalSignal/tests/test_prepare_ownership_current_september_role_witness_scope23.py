import gzip,json,os,unittest
from pathlib import Path
from collections import Counter
import prepare_ownership_current_september_role_witness_scope23 as m
class Scope23Tests(unittest.TestCase):
    def test_namespace_risk_and_count_mismatch(self):
        raw=b"""CONFORMED PERIOD OF REPORT: 20260930
<DOCUMENT>
<TYPE>13F-HR
<XML><edgarSubmission xmlns="http://www.sec.gov/edgar/thirteenffiler"><formData><coverPage><reportType>13F HOLDINGS REPORT</reportType></coverPage><summaryPage><otherIncludedManagersCount>0</otherIncludedManagersCount><tableEntryTotal>1</tableEntryTotal></summaryPage></formData></edgarSubmission></XML>
</DOCUMENT>
<DOCUMENT>
<TYPE>INFORMATION TABLE
<XML><n1:informationTable xmlns:n1="http://www.sec.gov/edgar/document/thirteenf/informationtable"><n1:infoTable><n1:otherManager>0</n1:otherManager></n1:infoTable></n1:informationTable></XML>
</DOCUMENT>"""
        d=m.screen_raw(raw)
        self.assertEqual((d["screen"],d["namespaced_manager_elements"],d["bare_regex_matches"]),("role_risk",1,0))
        self.assertEqual(m.screen_raw(raw.replace(b'<n1:otherManager>0</n1:otherManager>',b''))["screen"],"clear_screen_only")
        self.assertEqual(m.screen_raw(raw.replace(b'<tableEntryTotal>1',b'<tableEntryTotal>0'))["screen"],"reported_count_mismatch")
        self.assertEqual(m.screen_raw(raw.replace(b'20260930',b'20260630'))["screen"],"other_or_missing_period")
    def test_exact_roster_partition(self):
        self.assertEqual((len(m.SCOPE),sum(x[1] for x in m.SCOPE.values()),len(m.REJECTS)),(5,2009,12))
        self.assertFalse(set(m.SCOPE)&set(m.REJECTS))
        prior=set().union(*(set(k.SCOPE)|set(getattr(k,"REJECTED_RAW",{})) for k in m.MODS))
        self.assertFalse((set(m.SCOPE)|set(m.REJECTS))&prior)
        self.assertEqual(sum(n for _,n,_,_,_ in m.REJECTS.values()),3054)
        self.assertEqual([n-z for _,n,z,_,_ in m.REJECTS.values() if n!=z],[1,-1,1,-1])
    def test_actual_receipts(self):
        root=Path(os.environ.get("CS_SCOPE23_DIR",str(Path(__file__).resolve().parents[1]/"out")))
        if not (root/"receipt.json").exists():self.skipTest("actual output directory not supplied")
        j=json.loads((root/"receipt.json").read_bytes())
        def data(name):
            p=root/(name+".jsonl.gz")
            self.assertEqual(m.b.file_sha(p),j["output_pins"][name]["sha256"])
            return [json.loads(x) for x in gzip.decompress(p.read_bytes()).splitlines()]
        screen=data("namespace_screen");r=data("raw_prescreen_rejections")
        self.assertEqual(len({x["accession"] for x in screen}),220)
        self.assertEqual(Counter(x["screen"] for x in screen),j["screen_counts"])
        self.assertEqual(len(r),12)
        self.assertTrue(all(not x["canonical_eligible"] for x in screen+r))
        rows=data("source_rows");ev=data("source_role_evidence");q=data("tuple_rejections")
        self.assertEqual(len(rows)+sum(x["reported_table_rows_excluded"] for x in q),2009)
        self.assertEqual(len(rows),len(ev))
        self.assertEqual((len(rows),len(q),j["source_tuple_rejects"]),(1627,2,2))
        self.assertEqual(j["namespaced_bare_regex_missed_filings"],12)
        self.assertEqual(j["namespaced_bare_regex_missed_elements"],3401)
        by={x["accession"]:x["rejected_ordinals"][0] for x in q}
        self.assertEqual((by["0001102256-26-000005"]["raw_cusip"],by["0001102256-26-000005"]["normalized_cusip"]),("47233w109","47233W109"))
        self.assertEqual((by["0001956244-26-000006"]["raw_class"],by["0001956244-26-000006"]["normalized_class"]),("COM NEW ","COM NEW"))
        self.assertTrue(all(not x["canonical_eligible"] and all(x[k] is None for k in ("first_public_disclosure","latest_position_specific_update","effective_date","trade_date","position_event")) for x in rows))
        self.assertTrue(all(x["role_gate_status"]=="hold_zero_reference_not_valid_sequence" for x in ev))
        self.assertEqual(j["canonical_admitted"],0)
