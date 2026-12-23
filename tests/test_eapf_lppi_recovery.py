import json,pathlib,sys,tempfile,unittest,zipfile
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"scripts"))
import stage_eapf_lppi_recovery as s

def fixture():
    rows=[("Portfolio Holdings",1,[".",s.HOLDER,"."]),("Portfolio Holdings",2,s.PORT_HEADER),
          ("Portfolio Holdings",3,["Total:","","3.82512"]),
          ("Lookthrough Holdings",1,[".",s.HOLDER]),("Lookthrough Holdings",2,s.HEADER),
          ("Disclaimer",1,["Open Government Licence; LPPI; third party data sources"])]
    for j,g in enumerate(s.GROUPS):
        i=3+3*j
        rows.extend([("Lookthrough Holdings",i,[g]),
                     ("Lookthrough Holdings",i+1,["US0378331005","Apple","Asset","RESTRICTED_GICS","RESTRICTED_ICB","US","2","1","0.25"]),
                     ("Lookthrough Holdings",i+2,["Total "+g+":","","","","","","","1","0.25"])])
    rows.append(("Lookthrough Holdings",15,["Total:","","","","","","","4","1"]))
    return rows
class TestLppiRecovery(unittest.TestCase):
    def test_redacted_and_preserves_source_discrepancy(self):
        p,t,summ,res,diff=s.parse(fixture())
        self.assertEqual(len(p),4);self.assertEqual(diff,"0.17488")
        self.assertNotIn("RESTRICTED_GICS",json.dumps(p));self.assertNotIn("RESTRICTED_ICB",json.dumps(p))
    def test_rights_scope_and_added_columns_fail_closed(self):
        for mutation in ("rights","extra","summary_difference"):
            rows=fixture()
            if mutation=="rights": rows[5]=("Disclaimer",1,["Open Government Licence; Brunel Pension Partnership; GICS"])
            if mutation=="extra": rows[7]=(*rows[7][:2],rows[7][2]+["new data"])
            if mutation=="summary_difference": rows[2]=("Portfolio Holdings",3,["Total:","","3.74"])
            with self.assertRaises(s.StageError):s.parse(rows)
    def test_unpinned_workbook_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=pathlib.Path(tmp)/"fixture.xlsx"
            with zipfile.ZipFile(p,"w") as z:z.writestr("raw","fake")
            d={"bytes":p.stat().st_size,"sha256":s.sha256_bytes(p.read_bytes()),"retrieved_at":"2026-12-23T06:07:13+00:00",
               "portfolio_as_of_date":"2026-06-30","source_url":s.VINTAGE_URLS["2026-06-30"],"expected_lookthrough_rows":4871}
            with self.assertRaises(s.StageError): s.run(p,d,pathlib.Path(tmp)/"stage")
if __name__=="__main__":unittest.main()
