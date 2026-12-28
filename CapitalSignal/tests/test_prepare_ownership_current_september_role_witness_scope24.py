import collections,gzip,json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import prepare_ownership_current_september_role_witness_scope24 as m

class Scope24Tests(unittest.TestCase):
    def test_scope_is_disjoint_and_pin(self):
        self.assertEqual((len(m.SCOPE),m.REPORTED),(12,15089))
        prior=set().union(*(set(k.SCOPE)|set(getattr(k,"REJECTED_RAW",{})) for k in m.prev.MODS),set(m.prev.SCOPE),set(m.prev.REJECTS))
        self.assertFalse(set(m.SCOPE)&prior)
        self.assertEqual(len({x[0] for x in m.SCOPE.values()}),12)
        root=Path(__file__).resolve().parents[1]/"in"
        if (root/"namespace_screen.jsonl.gz").exists():
            selected=m.screen_scope(root/"namespace_screen.jsonl.gz")
            self.assertEqual(set(selected),set(m.SCOPE))
            with tempfile.TemporaryDirectory() as tmp:
                path=Path(tmp)/"screen.gz";path.write_bytes((root/"namespace_screen.jsonl.gz").read_bytes()+b"x")
                with self.assertRaisesRegex(ValueError,"prior_screen_pin"):m.screen_scope(path)

    def test_rejected_whole_filing_keeps_denominator(self):
        a=next(iter(m.SCOPE));cik,n,np,sp,_=m.SCOPE[a]
        row=m.rejection(a,{"sha256":"source"},b"comp",np,sp,n,ValueError("bad"),"strict_ordinal")
        self.assertEqual(row["reported_table_rows_excluded"],n)
        self.assertFalse(row["canonical_eligible"])
        self.assertEqual(row["reason"],"bad")

    def test_actual_source_readback(self):
        root=Path(os.environ.get("CS_SCOPE24_DIR",str(Path(__file__).resolve().parents[1]/"out")))
        if not (root/"receipt.json").exists():self.skipTest("actual supplied output unavailable")
        j=json.loads((root/"receipt.json").read_bytes())
        def data(k):
            p=root/(k+".jsonl.gz")
            self.assertEqual(m.b.file_sha(p),j["output_pins"][k]["sha256"])
            return [json.loads(x) for x in gzip.decompress(p.read_bytes()).splitlines()]
        rr=data("source_rows");ev=data("source_role_evidence");reject=data("whole_filing_rejections");h=data("held_ordinals")
        self.assertGreater(len(rr),0,"positive actual replay proves preceding source flag contract")
        self.assertEqual(len(rr),len(ev));self.assertEqual(len(rr),len(h))
        self.assertEqual(len(rr)+sum(x["reported_table_rows_excluded"] for x in reject),m.REPORTED)
        passed={x["accession"] for x in rr};rejected={x["accession"] for x in reject}
        self.assertEqual(passed|rejected,set(m.SCOPE));self.assertFalse(passed&rejected)
        self.assertTrue(all(x["role_gate_status"]=="clear_role_only" and not x["raw_manager_literals"] and not x["canonical_eligible"] for x in ev))
        self.assertTrue(all(x["source_raw_tuple_validated"] is True and not x["canonical_eligible"] and m.HOLD in x["admission_holds"] and
            all(x[k] is None for k in ("first_public_disclosure","latest_position_specific_update","position_event","trade_date","effective_date")) for x in rr))
        self.assertEqual(collections.Counter(x["accession"] for x in rr),{a:m.SCOPE[a][1] for a in passed})
        # Actual reciprocal query directions over each unchanged source ordinal; not a host check.
        key=lambda x:(x["accession"],x["source_row"])
        left=data("issuer_pilot_diagnostic");right=data("reporter_pilot_diagnostic")
        self.assertEqual(sorted(left,key=key),sorted(right,key=key))
        self.assertEqual(len({key(x) for x in left}),len(left))
        self.assertTrue(all(m.HOLD in x["admission_holds"] and not x["canonical_eligible"] for x in left))
        cover=[x for x in reject if x["reason"]=="cover_count_value"]
        for c in cover:
            self.assertEqual(c["cover_count"],c["source_table_count"])
            self.assertNotEqual(c["cover_minus_table_value_usd"],0)
        self.assertEqual(j["canonical_admitted"],0)
