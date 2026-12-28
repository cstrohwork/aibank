import collections,gzip,json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import prepare_ownership_current_september_role_witness_scope31 as m

class Scope31Tests(unittest.TestCase):
    def test_scope_pin_disjoint(self):
        self.assertEqual((len(m.SCOPE),m.REPORTED),(54,637))
        self.assertFalse(set(m.SCOPE)&m.prior_scope())
        self.assertEqual(len({v[0] for v in m.SCOPE.values()}),54)
        self.assertEqual(m.GENERATION_PINS,{a:v[2] for a,v in m.SCOPE.items()})
        self.assertEqual(m.STAGE_PINS,m.GENERATION_PINS)

    def test_manifest_and_generation_mismatch_fail_closed(self):
        p=Path(__file__).resolve().parents[1]/"in"
        if not (p/"current-market-manifest.json").exists():self.skipTest("actual input unavailable")
        self.assertEqual(m.manifest(p)["source_revision"],m.GENERATION_SOURCE)
        with patch.object(m,"GENERATION_PINS",{**m.GENERATION_PINS,next(iter(m.SCOPE)):"0"*40}):
            with self.assertRaisesRegex(ValueError,"generation_source_blob_mismatch"):m.manifest(p)
        with patch.object(m,"STAGE_PINS",{**m.STAGE_PINS,next(iter(m.SCOPE)):"0"*40}):
            with self.assertRaisesRegex(ValueError,"rebased_draft_source_blob_mismatch"):m.manifest(p)
        with tempfile.TemporaryDirectory() as td:
            d=Path(td)
            (d/"current-market-manifest.json").write_bytes((p/"current-market-manifest.json").read_bytes()+b" ")
            with self.assertRaises(ValueError):m.manifest(d)

    def test_actual_source_reciprocity_and_conservation(self):
        p=Path(os.environ.get("CS_SCOPE31_DIR",str(Path(__file__).resolve().parents[1]/"out")))
        if not (p/"receipt.json").exists():self.skipTest("actual output unavailable")
        x=json.loads((p/"receipt.json").read_bytes())
        def read(k):
            f=p/(k+".jsonl.gz")
            self.assertEqual(m.b.file_sha(f),x["output_pins"][k]["sha256"])
            return [json.loads(z) for z in gzip.decompress(f.read_bytes()).splitlines()]
        rr,ev,h,rej=[read(k) for k in ("source_rows","source_role_evidence","held_ordinals","whole_filing_rejections")]
        self.assertEqual((len(rr),len(ev),len(h),len(rej)),(637,637,637,0))
        self.assertEqual(len(rr)+sum(z["reported_table_rows_excluded"] for z in rej),m.REPORTED)
        self.assertEqual({z["accession"] for z in rr}|{z["accession"] for z in rej},set(m.SCOPE))
        key=lambda z:(z["accession"],z["source_row"])
        self.assertEqual({(z["accession"],z["ordinal"]) for z in rr},{key(z) for z in ev})
        self.assertEqual({key(z) for z in ev},{key(z) for z in h})
        self.assertTrue(all(z["role_gate_status"]=="clear_role_only" and not z["raw_manager_literals"] and not z["canonical_eligible"] for z in ev))
        self.assertTrue(all(not z["canonical_eligible"] and m.HOLD in z["admission_holds"] and z["source_raw_tuple_validated"] is True and all(z[k] is None for k in ("first_public_disclosure","latest_position_specific_update","position_event","effective_date","trade_date")) for z in rr))
        l,r=read("issuer_pilot_diagnostic"),read("reporter_pilot_diagnostic")
        self.assertEqual(len(l),12);self.assertEqual(sorted(l,key=key),sorted(r,key=key))
        self.assertEqual(x["pilot_class_source_clear"],12)
        self.assertEqual(sum(z["reported_table_rows_excluded"] for z in rej),0)
        self.assertEqual(sum(len(z["rejected_ordinals"]) for z in rej),0)
        self.assertEqual((x["canonical_admitted"],x["current_ledger_verified"],x["current_market_host_row_readback"],x["rebased_draft_cutover_verified"]),(0,False,False,False))

    def test_actual_screen_backlog(self):
        p=Path(os.environ.get("CS_SCOPE31_DIR",str(Path(__file__).resolve().parents[1]/"out")))
        if not (p/"receipt.json").exists():self.skipTest("actual output unavailable")
        inp=Path(__file__).resolve().parents[1]/"in"
        a,c=m.prior_screen(inp)
        self.assertEqual(m.b.file_sha(p/"scope_screen.jsonl.gz"),json.loads((p/"receipt.json").read_bytes())["output_pins"]["scope_screen"]["sha256"])
        self.assertEqual(len(a),210)
        c=sorted((z for z in a if z["screen"]=="clear_screen_only"),key=lambda z:(-z["reported_rows"],z["accession"]))
        self.assertEqual((len(c),sum(z["reported_rows"] for z in c)),(182,21767))
        self.assertEqual(set(m.SCOPE),{z["accession"] for z in c[128:]})
        self.assertEqual((len(c[182:]),sum(z["reported_rows"] for z in c[182:])),(0,0))
        self.assertTrue(all(not z["canonical_eligible"] for z in a))

    def test_prior_screen_tamper(self):
        inp=Path(__file__).resolve().parents[1]/"in"
        if not (inp/"prior-screen.jsonl.gz").exists():self.skipTest("actual input unavailable")
        with tempfile.TemporaryDirectory() as td:
            d=Path(td)
            (d/"prior-scope30-receipt.json").write_bytes((inp/"prior-scope30-receipt.json").read_bytes())
            (d/"prior-screen.jsonl.gz").write_bytes((inp/"prior-screen.jsonl.gz").read_bytes()+b" ")
            with self.assertRaisesRegex(ValueError,"prior_screen_pin"):m.prior_screen(d)
            (d/"prior-scope30-receipt.json").write_bytes(b"{}")
            with self.assertRaisesRegex(ValueError,"prior_receipt_pin"):m.prior_screen(d)

if __name__=="__main__":unittest.main()
