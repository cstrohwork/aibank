import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

HERE=Path(__file__).resolve()
if (HERE.parent/"stage_edinet_manual_contract_threshold.py").exists():
    sys.path.insert(0,str(HERE.parent))
    FIXTURE=HERE.parent/"facts.json"
else:
    sys.path.insert(0,str(HERE.parents[1]/"scripts"))
    FIXTURE=HERE.parents[1]/"CapitalSignal/data/international/staging/edinet-contract-threshold-facts-2026-12-24.json"
from stage_edinet_manual_contract_threshold import StageError,check,stage_facts
def row(p):return json.loads(p.read_text().splitlines()[0])
class ContractThresholdTest(unittest.TestCase):
    def setUp(self):
        self.f=json.loads(FIXTURE.read_text())
    def test_actual_fact_counts_and_semantics(self):
        with tempfile.TemporaryDirectory() as d:
            b=stage_facts(self.f,Path(d))[0]
            p=row(b/"positions.jsonl")
            self.assertEqual(p["reported_threshold_share_equivalent_count"],"967700")
            self.assertEqual(p["reported_statutory_direct_stock_count"],"0")
            self.assertEqual(p["reported_threshold_holding_pct"],"5.15")
            self.assertEqual(p["reported_issued_share_denominator"],"18805000")
            for k in ("shares","voting_rights","market_value","native_currency","portfolio_as_of_date","latest_position_specific_amendment_date","trade_date","reported_isin","reported_share_class","ultimate_parent_id"):
                self.assertIsNone(p[k])
            self.assertEqual(p["reported_filing_date"],"2026-04-21")
            self.assertEqual(p["reported_denominator_date"],"2026-04-15")
            self.assertIsNone(row(b/"source_documents.jsonl")["public_dissemination_date"])
            self.assertEqual(row(b/"source_documents.jsonl")["original_pdf_sha256"],"7596ed98b7c47ce749101730f3ed94437fa3b324e3f1d9ffdf437f113c3d2800")
            self.assertEqual(json.loads((b/"manifest.json").read_text())["counts"],{"entities":1,"positions":1,"quarantined":2,"securities":1,"source_documents":1})
    def test_fail_mixed_exposure_or_bad_dates(self):
        for k,v in [("direct_stock",1),("other_total",1),("potential_total",1),("reported_pct","99.00"),("holder_count",2),("filing_date","2026-04-01"),("contract_total",2),("pdf_sha256","0")]:
            with self.subTest(k=k):
                f=copy.deepcopy(self.f[0]);f[k]=v
                with self.assertRaises(StageError):check(f)
    def test_dupe_and_personal_fields_rejected(self):
        f=copy.deepcopy(self.f[0]);f["contact"]="private"
        with self.assertRaises(StageError):check(f)
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(StageError):stage_facts(self.f*2,Path(d))
    def test_identical_replay_and_checkpoint(self):
        with tempfile.TemporaryDirectory() as d:
            a=Path(d)/"one";c=Path(d)/"two"
            b=stage_facts(self.f,a)[0]
            self.assertEqual(b,stage_facts(self.f,a)[0])
            again=stage_facts(self.f,c)[0]
            self.assertEqual({p.name:p.read_bytes() for p in b.iterdir()},{p.name:p.read_bytes() for p in again.iterdir()})
if __name__=="__main__":unittest.main()
