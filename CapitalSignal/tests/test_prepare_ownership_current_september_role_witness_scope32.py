import collections,gzip,json,os,tempfile,unittest
from pathlib import Path
import prepare_ownership_current_september_role_witness_scope32 as w

class Scope32(unittest.TestCase):
    def sample(self):
        x=dict(accession="0000000001-26-000001",cik="0000000001",screen="role_risk",reported_rows=2,source_sha256="abc")
        r=dict(accession=x["accession"],cik=x["cik"],form="13F-HR",filing_date="2026-11-16",status="archived",sha256="abc",
            release_asset_sha256=w.SHARD,normalized_files=["history/normalized/13f/"+x["accession"]+".json.gz"])
        return x,r
    def test_rebase_exact_and_no_dates(self):
        x,r=self.sample();v=w.rebase([x],{x["accession"]:r})[0]
        self.assertEqual(v["current_ledger_status"],"exact_unique_retained_current_ledger")
        self.assertFalse(v["canonical_eligible"])
        for k in ("first_public_disclosure","latest_position_specific_update","effective_date","trade_date"): self.assertIsNone(v[k])
    def test_competing_later_and_digest_mismatch(self):
        x,r=self.sample()
        for other in [dict(r,form="13F-HR/A",filing_date="2026-12-01"),dict(r,form="13F-NT",filing_date="2026-12-01")]:
            self.assertEqual(w.rebase([x],{x["accession"]:r,"another":other})[0]["current_ledger_status"],"hold_current_ledger_or_competing_accession")
        self.assertFalse(w.rebase([x],{x["accession"]:dict(r,sha256="bad")})[0]["current_ledger_exact"])
        self.assertFalse(w.rebase([x],{})[0]["current_ledger_exact"])
    def test_role_not_direct(self):
        d={"1":{"cik":"0000000002","name":"Other"}}
        for report,refs,reason in [(w.role.FULL,["1"],"hold_declared_reference_not_direct_attribution"),
            (w.role.FULL,[],"hold_unresolved_filing_manager_scope"),(w.role.PARTIAL,[],"hold_partial_report_scope"),
            (w.role.FULL,["0"],"hold_zero_reference_not_valid_sequence"),(w.role.FULL,["1, 1"],"hold_duplicate_reference"),
            (w.role.FULL,["2"],"hold_undeclared_reference")]:
            self.assertEqual(w.role.classify_role(source_verified=True,report_type=report,declarations=d,raw_literals=refs),reason)
    def test_inputs_immutable(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);self.assertRaisesRegex(ValueError,"immutable_output_exists",w.build,p,p,p)
    @unittest.skipUnless(os.getenv("CS_SCOPE32_DIR"),"actual bounded output not supplied")
    def test_actual_conservation(self):
        p=Path(os.environ["CS_SCOPE32_DIR"]);r=json.loads((p/"receipt.json").read_bytes())
        def rows(name):
            f=p/(name+".jsonl.gz");self.assertEqual(w.b.file_sha(f),r["output_pins"][name]["sha256"])
            return [json.loads(x) for x in gzip.decompress(f.read_bytes()).splitlines()]
        l=rows("current_ledger_reconciliation");v=rows("source_rows");e=rows("role_evidence");rej=rows("whole_filing_rejections");di=rows("rejected_raw_reference_diagnostics")
        self.assertEqual(len(l),210);self.assertTrue(all(x["current_ledger_status"]=="exact_unique_retained_current_ledger" for x in l))
        self.assertEqual(len(v)+len(di),29561);self.assertEqual(len(v),len(e))
        self.assertEqual(sum(x["rejected_rows"] for x in rej),len(di))
        self.assertEqual({(x["accession"],x["ordinal"]) for x in v},{(x["accession"],x["source_row"]) for x in e})
        self.assertTrue(all(x["role_gate_status"].startswith("hold_") and not x["canonical_eligible"] for x in e))
        self.assertTrue(all(not x["canonical_eligible"] and all(x[k] is None for k in ("first_public_disclosure","latest_position_specific_update","trade_date","effective_date","position_event")) for x in v))
        self.assertTrue(all(not x["source_verified"] and not x["canonical_eligible"] for x in di))
