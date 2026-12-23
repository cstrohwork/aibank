import csv
import io
import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"scripts"))
import stage_nps_holdings as s


def csv_bytes(rows, encoding="utf-8-sig"):
    sink=io.StringIO(newline="")
    csv.writer(sink).writerows([s.HEADER,*rows])
    return sink.getvalue().encode(encoding)


class TestNPS(unittest.TestCase):
    def test_scale_and_distinct_percentages(self):
        raw=csv_bytes([["1","삼성전자","12,345","5.5","1.25"],["2","A class","0","0","-"]],"cp949")
        a,b=s.read_csv(raw)
        self.assertEqual(a["value_krw"],"1234500000000")
        self.assertEqual(a["asset_class_weight_pct"],"5.5")
        self.assertEqual(a["ownership_pct"],"1.25")
        self.assertIsNone(b["ownership_pct"])
        self.assertEqual(b["asset_class_weight_pct"],"0")

    def test_ambiguous_and_invalid_data(self):
        for row in (["2","A","10","0","0"],["1","B","-1","0","1"],["1","C","1","100.1","1"],
                    ["1","D","NaN","1","1"],["1","","1","1","1"]):
            with self.subTest(row=row), self.assertRaises(s.StageError):
                s.read_csv(csv_bytes([row]))
        with self.assertRaises(s.StageError):
            s.read_csv(b"<html>error</html>")

    def test_immutable_and_quarantine(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=pathlib.Path(tmp)
            raw=csv_bytes([["1","A","1","0.1","2"],["2","A","2","0.2","3"]])
            f=p/"3070507.csv"
            f.write_bytes(raw)
            d={"dataset_id":"3070507","source_sha256":s.sha256_bytes(raw),"source_bytes":len(raw),
               "portfolio_as_of_date":"2025-12-31","portal_registered_date":"2026-09-30",
               "portal_modified_date":"2026-09-30","original_public_filing_date":None,
               "related_scope_disclosure_date":"2026-08-11","related_scope_disclosure_url":"https://fund.nps.or.kr/filing",
               "retrieved_at":"2026-12-23T14:00:00Z","catalog_url":"https://www.data.go.kr/data/3070507/fileData.do",
               "download_url":"https://www.data.go.kr/cmm/cmm/fileDownload.do","expected_rows":2,
               "license_statement":"이용허락범위 제한 없음"}
            r=s.stage(f,p/"stage",d,{"a"})
            self.assertEqual(r,s.stage(f,p/"stage",d,{"a"}))
            self.assertEqual(r["canonical_eligible_rows"],0)
            self.assertEqual(r["quarantine_reasons"],{"same_name_across_source_scopes":2})
            b=(p/"stage"/r["manifest_path"]).parent
            positions=[json.loads(x) for x in (b/"positions.jsonl").read_text().splitlines()]
            for row in positions:
                self.assertIsNone(row["shares"])
                self.assertIsNone(row["trade_date"])
                self.assertIsNone(row["latest_position_specific_amendment_date"])
                self.assertIsNone(row["pct_portfolio"])
                self.assertEqual(row["market_value_currency"],"KRW")
                self.assertIsNone(row["native_currency"])
                self.assertIsNone(row["original_public_filing_date"])
                self.assertEqual(row["related_scope_disclosure_date"],"2026-08-11")
                self.assertEqual(row["portal_publication_date"],"2026-09-30")
                self.assertFalse(s.source_visible_at(row,"2026-08-11T23:59:59Z"))
                self.assertFalse(s.source_visible_at(row,"2026-09-29T23:59:59Z"))
                self.assertFalse(s.source_visible_at(row,"2026-09-30T23:59:59Z"))
                self.assertFalse(s.source_visible_at(row,"2026-12-23T13:59:59Z"))
                self.assertTrue(s.source_visible_at(row,"2026-12-23T14:00:00Z"))
                self.assertTrue(s.source_visible_at(row,"2026-12-24T00:00:00Z"))
            with self.assertRaises(s.StageError):s.stage(f,p/"stage",{**d,"original_public_filing_date":"2026-08-11"})
            with self.assertRaises(s.StageError):s.stage(f,p/"stage",{**d,"expected_rows":3})
            (b/"positions.jsonl").write_text("tampered")
            with self.assertRaises(s.StageError):s.stage(f,p/"stage",d,{"a"})


if __name__=="__main__":
    unittest.main()
