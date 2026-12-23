import json,pathlib,sys,tempfile,unittest,zipfile
from unittest.mock import patch
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"scripts"))
import stage_eapf_brunel as s

def fixture():
    rows=[("Portfolio Holdings",1,[".",s.HOLDER,"."]),("Portfolio Holdings",2,s.PORT_HEADER),
          ("Portfolio Holdings",3,["Total:","","4"]),
          ("Lookthrough Holdings",1,[".",s.HOLDER]),("Lookthrough Holdings",2,s.HEADER),
          ("Disclaimer",1,["Open Government Licence; Brunel Pension Partnership; GICS"])]
    for j,g in enumerate(s.GROUPS):
        i=3+3*j
        rows.extend([("Lookthrough Holdings",i,[g]),
                     ("Lookthrough Holdings",i+1,["US0378331005","Apple","Asset","RESTRICTED_GICS","RESTRICTED_ICB","US","2","1","0.25"]),
                     ("Lookthrough Holdings",i+2,["Total "+g+":","","","","","","","1","0.25"])])
    rows.append(("Lookthrough Holdings",15,["Total:","","","","","","","4","1"]))
    return rows
class TestBrunel(unittest.TestCase):
    def test_redacted_facts_and_totals(self):
        pos,totals,summary,res,diff=s.parse(fixture())
        self.assertEqual(len(pos),4);self.assertEqual(diff,"0")
        self.assertNotIn("RESTRICTED_GICS",json.dumps(pos))
        self.assertNotIn("RESTRICTED_ICB",json.dumps(pos))
        bad=list(fixture());bad[-1]=("Lookthrough Holdings",15,["Total:","","","","","","","5","1"])
        with self.assertRaises(s.StageError):s.parse(bad)
    def test_sparse_summary_rows(self):
        rows=fixture()
        # Excel-style sparse group label, and styled trailing empty cells.
        rows[2:2]=[("Portfolio Holdings",3,["Equities"]),("Portfolio Holdings",4,["Equities","Fund","4","",""])]
        rows[4]=("Portfolio Holdings",5,["Total:","","4"])
        pos,tots,summaries,res,diff=s.parse(rows)
        self.assertEqual(len(summaries),3)
        self.assertIsNone(summaries[0]["market_value_gbp_raw"])
        rows[3]=("Portfolio Holdings",4,["Equities","Fund","4","unexpected-data"])
        with self.assertRaises(s.StageError):s.parse(rows)
    def test_immutable_source_scope(self):
        with tempfile.TemporaryDirectory() as td:
            t=pathlib.Path(td);p=t/"fixture.xlsx"
            with zipfile.ZipFile(p,"w") as z:z.writestr("raw","source")
            d={"bytes":p.stat().st_size,"sha256":s.sha256_bytes(p.read_bytes()),"retrieved_at":"2026-12-23T15:05:00Z",
               "portfolio_as_of_date":"2025-12-31","source_url":s.VINTAGE_URLS["2025-12-31"],"expected_lookthrough_rows":4}
            with patch.object(s,"read_xlsx_rows",return_value=fixture()):
                with self.assertRaises(s.StageError):
                    s.run(p,{**d,"portfolio_as_of_date":"2026-03-31"},t/"stage")
                q2={**d,"portfolio_as_of_date":"2026-03-31","source_url":s.VINTAGE_URLS["2026-03-31"]}
                later=s.run(p,q2,t/"stage")
                self.assertEqual(later["portfolio_as_of_date"],"2026-03-31")
                r=s.run(p,d,t/"stage")
                self.assertNotEqual(later["manifest_sha256"],r["manifest_sha256"])
                self.assertEqual(r,s.run(p,d,t/"stage"));self.assertEqual(r["canonical_eligible_rows"],0)
                b=(t/"stage"/r["manifest_path"]).parent
                self.assertFalse((b/"source.xlsx").exists())
                self.assertNotIn("RESTRICTED_GICS",(b/"source.json").read_text())
                for row in (b/"positions.jsonl").read_text().splitlines():
                    x=json.loads(row)
                    self.assertIsNone(x["shares"]);self.assertIsNone(x["native_currency"]);self.assertIsNone(x["trade_date"])
                    self.assertIsNone(x["ultimate_parent_id"]);self.assertIsNone(x["original_public_filing_date"])
                    self.assertEqual(x["market_value_currency"],"GBP")
                self.assertEqual(r["quarantine_reasons"]["repeated_identifier_across_or_within_group_hold"],4)
                (b/"positions.jsonl").write_text("changed")
                with self.assertRaises(s.StageError):s.run(p,d,t/"stage")
if __name__=="__main__":unittest.main()
