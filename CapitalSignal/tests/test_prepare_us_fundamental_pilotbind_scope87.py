import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_us_fundamental_pilotbind_scope87 as kit


def cell(text, width=1, height=1):
    return dict(text=text,colspan=width,rowspan=height)


class Pilot(unittest.TestCase):
    def setUp(self):
        self.ends = ["2025-12-31","2024-12-31"]
        self.rows = [
            [cell("Consolidated Statements of Income - USD ($) shares in Millions, $ in Millions",2,2),
             cell("12 Months Ended",4)],
            [cell("Dec. 31, 2025"),cell("Dec. 31, 2024",2),cell("Dec. 31, 2023")],
            [cell("Income Statement [Abstract]")],
            [cell(v) for v in ["Net sales","","$ 16,603","$ 15,351","","$ 14,814"]],
            [cell("Earnings per common share:")],
            [cell("U.S. Refreshment Beverages")],
            [cell("Income Statement [Abstract]")],
            [cell(v) for v in ["Net sales","","$ 10,439","$ 9,331","","$ 8,821"]]]

    def test_kdp_segment_and_spans(self):
        result = kit.cells(self.rows,"Net sales",self.ends)
        self.assertEqual([p["amount"] for p in result],[16603000000,15351000000])
        self.assertEqual(result[1]["columns"],[3,4])

    def test_segment_cannot_substitute(self):
        self.rows.pop(3)
        with self.assertRaises(ValueError):
            kit.cells(self.rows,"Net sales",self.ends)

    def test_ambiguous_column(self):
        self.rows[3][4] = cell("2")
        with self.assertRaises(ValueError):
            kit.cells(self.rows,"Net sales",self.ends)

    def test_wrong_dates_or_currency(self):
        with self.assertRaises(ValueError):
            kit.cells(self.rows,"Net sales",self.ends[::-1])
        self.rows[0][0] = cell("EUR in millions",2,2)
        with self.assertRaises(ValueError):
            kit.cells(self.rows,"Net sales",self.ends)

    def test_duration(self):
        kit.aligned(("2025-01-01","2025-12-31"),("2024-01-01","2024-12-31"))
        kit.aligned(("2025-01-27","2026-01-25"),("2024-01-29","2025-01-26"))
        for bad in ("2025-01-02","2024-12-25"):
            with self.assertRaises(ValueError):
                kit.aligned((bad,"2025-12-31"),("2024-01-01","2024-12-31"))

    def test_original_conflict(self):
        class Rows:
            def execute(self,sql,args):
                return [dict(accession=str(i),form="10-K",filed="2025-02-25",value=i,fiscal_period="FY")
                        for i in (1,2)]
        with self.assertRaisesRegex(ValueError,"10-K conflict"):
            kit.annual_facts(Rows(),"7","net_income","NetIncomeLoss",
                             ("2024-01-01","2024-12-31"),"1","2026-12-27",1)

    def test_reject_manifest_substitution(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp)/"current.json"
            p.write_bytes(b"{}")
            with self.assertRaisesRegex(ValueError,"manifest pin"):
                with kit.gate.sealed(None,p,kit.MANIFEST):
                    self.fail("untrusted input")

    @unittest.skipUnless(os.getenv("SCOPE87_MANIFEST") and os.getenv("SCOPE83_SELECTOR"),
                         "existing pilot and selector required")
    def test_sealed_pilot(self):
        receipt, proof = kit.build(Path(os.environ["SCOPE83_SELECTOR"]),Path(os.environ["SCOPE87_MANIFEST"]))
        self.assertEqual(receipt,(kit.ROOT/"validation/2026-12-30-us-pilotbind-scope87.json").read_bytes())
        d = json.loads(proof)
        self.assertEqual(len({tuple(r["key"]) for r in d["ledger"]}),608)
        nulls = {r["sha256"] for r in d["ledger"] if r["decision"]=="preserve_null"}
        self.assertEqual(len(nulls),296)
        for cik,(net,prior,sales,old) in {
                "0001045810":(120067,72880,215938,130497),
                "0001418135":(2079,1441,16603,15351)}.items():
            items = d["alternatives"][cik]["proposals"]
            self.assertTrue(all(x["parent_sha256"] in nulls for x in items))
            self.assertEqual([x["row"]["value"] for x in items],
                             [net*1000000,net/prior-1,net/sales,100*(net/sales-prior/old)])
            self.assertEqual(items[-1]["row"]["unit"],"percentage_points")
