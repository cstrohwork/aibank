import collections,gzip,json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import prepare_ownership_current_september_role_witness_scope29 as m

class Scope29Tests(unittest.TestCase):
    def test_scope_pin_disjoint(self):
        self.assertEqual((len(m.SCOPE),m.REPORTED),(32,15118))
        self.assertFalse(set(m.SCOPE)&m.prior_scope())
        self.assertEqual(len({v[0] for v in m.SCOPE.values()}),32)
        self.assertEqual(m.GENERATION_PINS,{a:v[2] for a,v in m.SCOPE.items()})

    def test_manifest_and_generation_mismatch_fail_closed(self):
        p=Path(__file__).resolve().parents[1]/"in"
        if not (p/"current-market-manifest.json").exists():self.skipTest("actual input unavailable")
        self.assertEqual(m.manifest(p)["source_revision"],m.GENERATION_SOURCE)
        with patch.object(m,"GENERATION_PINS",{**m.GENERATION_PINS,next(iter(m.SCOPE)):"0"*40}):
            with self.assertRaisesRegex(ValueError,"generation_source_blob_mismatch"):m.manifest(p)
        with tempfile.TemporaryDirectory() as td:
            d=Path(td)
            (d/"current-market-manifest.json").write_bytes((p/"current-market-manifest.json").read_bytes()+b" ")
            with self.assertRaises(ValueError):m.manifest(d)

    def test_actual_source_reciprocity_and_conservation(self):
        p=Path(os.environ.get("CS_SCOPE29_DIR",str(Path(__file__).resolve().parents[1]/"out")))
        if not (p/"receipt.json").exists():self.skipTest("actual output unavailable")
        x=json.loads((p/"receipt.json").read_bytes())
        def read(k):
            f=p/(k+".jsonl.gz")
            self.assertEqual(m.b.file_sha(f),x["output_pins"][k]["sha256"])
            return [json.loads(z) for z in gzip.decompress(f.read_bytes()).splitlines()]
        rr,ev,h,rej=[read(k) for k in ("source_rows","source_role_evidence","held_ordinals","whole_filing_rejections")]
        self.assertEqual((len(rr),len(ev),len(h),len(rej)),(14840,14840,14840,1))
        self.assertEqual(len(rr)+sum(z["reported_table_rows_excluded"] for z in rej),m.REPORTED)
        self.assertEqual({z["accession"] for z in rr}|{z["accession"] for z in rej},set(m.SCOPE))
        key=lambda z:(z["accession"],z["source_row"])
        self.assertEqual({(z["accession"],z["ordinal"]) for z in rr},{key(z) for z in ev})
        self.assertEqual({key(z) for z in ev},{key(z) for z in h})
        self.assertTrue(all(z["role_gate_status"]=="clear_role_only" and not z["raw_manager_literals"] and not z["canonical_eligible"] for z in ev))
        self.assertTrue(all(not z["canonical_eligible"] and m.HOLD in z["admission_holds"] and z["source_raw_tuple_validated"] is True and all(z[k] is None for k in ("first_public_disclosure","latest_position_specific_update","position_event","effective_date","trade_date")) for z in rr))
        l,r=read("issuer_pilot_diagnostic"),read("reporter_pilot_diagnostic")
        self.assertEqual(len(l),53);self.assertEqual(sorted(l,key=key),sorted(r,key=key))
        self.assertEqual(x["pilot_class_source_clear"],38)
        self.assertEqual(rej[0]["reported_table_rows_excluded"],278)
        self.assertEqual(len(rej[0]["rejected_ordinals"]),52)
        self.assertEqual((x["canonical_admitted"],x["current_ledger_verified"],x["current_market_host_row_readback"]),(0,False,False))

    def test_actual_screen_backlog(self):
        p=Path(os.environ.get("CS_SCOPE29_DIR",str(Path(__file__).resolve().parents[1]/"out")))
        if not (p/"receipt.json").exists():self.skipTest("actual output unavailable")
        a=list(map(json.loads,gzip.open(p/"raw_screen.jsonl.gz")))
        self.assertEqual(len(a),210)
        c=sorted((z for z in a if z["screen"]=="clear_screen_only"),key=lambda z:(-z["reported_rows"],z["accession"]))
        self.assertEqual((len(c),sum(z["reported_rows"] for z in c)),(182,21767))
        self.assertEqual(set(m.SCOPE),{z["accession"] for z in c[:32]})
        self.assertEqual((len(c[32:]),sum(z["reported_rows"] for z in c[32:])),(150,6649))
        self.assertTrue(all(not z["canonical_eligible"] for z in a))

if __name__=="__main__":unittest.main()
