import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from stage_nzsf_holdings import (StageError, GLOBAL_HEADER, NZ_HEADER, parse_tables, stage,
                                  money, quantity, sha256_bytes)
from fetch_nzsf_holdings import validate_index, SOURCE_PATHS

def fixture():
    g="Global Equities";n="NZ Equities"
    return [(g,2,["","New Zealand Superannuation Fund Equity Listing as at 30 June 2026"]),
            (g,4,["","direct exposure to listed companies, by country of risk; indirect exposure"]),
            (g,6,[""]+GLOBAL_HEADER),
            (g,7,["","New Zealand","Same Name Ltd","2","25.00","third party label"]),
            (g,8,["","","Total","","25",""]),
            (g,9,["","United States","Same Name Ltd","0.5","5.00","third party label"]),
            (g,10,["","","Total","","5",""]),
            (g,11,["","Grand Total","","","30",""]),
            (n,3,["","NZ Equities only - Percentage of issued holding"]),
            (n,5,[""]+NZ_HEADER),
            (n,6,["","New Zealand","Same Name Ltd","2","","25.00","0.002"]),
            (n,7,["","","Total","","","25",""])]
def descriptor():
    return {"portfolio_as_of_date":"2026-06-30","source_url":"https://www.nzsuperfund.nz"+SOURCE_PATHS["2026-06-30"],
            "original_workbook_sha256":sha256_bytes(b"fixture"),"original_workbook_bytes":7,
            "reported_index_upload_date":"2026-10-19","source_index_sha256":"a"*64,
            "retrieved_at":"2026-12-23T11:02:00+00:00","expected_global_rows":2,
            "expected_nz_subset_rows":1,"expected_global_total_nzd":"30.00"}

class NZSFTests(unittest.TestCase):
    def test_country_and_domestic_subset_reconcile_without_extra_rows(self):
        result=parse_tables(fixture(),"2026-06-30")
        self.assertEqual(len(result["global_rows"]),2)
        self.assertEqual(len(result["nz_subset_rows"]),1)
        self.assertEqual(result["nz_subset_rows"][0]["reported_ownership_pct"],"0.200")
        self.assertEqual(result["global_rows"][1]["shares"],"0.5")
        self.assertNotIn("third party label",json.dumps(result))
        self.assertEqual(result["global_grand_total"]["value_nzd"],"30.00")

    def test_mismatch_or_extra_table_row_fails_closed(self):
        for i,j,v in [(3,4,"26"),(7,4,"31"),(10,3,"3"),(10,6,"1.2"),(4,1,"New Zealand")]:
            r=copy.deepcopy(fixture());r[i][2][j]=v
            with self.subTest(index=i,col=j),self.assertRaises(StageError):
                parse_tables(r,"2026-06-30")
        with self.assertRaises(StageError): parse_tables(fixture(),"2025-12-31")
        r=fixture()+[("NZ Equities",8,["","","unexpected","1","","5","0.1"])]
        with self.assertRaises(StageError):parse_tables(r,"2026-06-30")

    def test_decimal_tails_not_inferred_integer_or_rounding_arbitrary(self):
        self.assertEqual(quantity("33741.699999999997"),"33741.7")
        self.assertEqual(quantity("0.5"),"0.5")
        self.assertEqual(str(money("27491563.079999998")),"27491563.08")
        for fn,x in [(quantity,"0"),(quantity,"1.333"),(money,"25.333"),(money,"NaN"),(quantity,"-1")]:
            with self.subTest(fn=fn.__name__,x=x),self.assertRaises(StageError):fn(x)

    @patch("stage_nzsf_holdings.read_xlsx_rows",side_effect=lambda _:fixture())
    @patch("stage_nzsf_holdings.check_workbook",return_value=(b"fixture","2026-10-16T01:06:58Z"))
    def test_stage_withholds_dups_and_all_canonical_links_preserves_dates(self,check,read):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);dest,receipt=stage(root/"x",root/"stage",descriptor())
            self.assertEqual(receipt["ambiguous_repeated_name_rows"],2)
            self.assertEqual(receipt["overlap_rows_added"],0)
            self.assertEqual(receipt["eligible_canonical_positions"],0)
            positions=[json.loads(x) for x in (dest/"positions.jsonl").read_text().splitlines()]
            self.assertEqual(len(positions),2)
            self.assertNotEqual(positions[0]["security_id"],positions[1]["security_id"])
            self.assertEqual(positions[0]["reported_holding_pct"],"0.200")
            self.assertIsNone(positions[1]["reported_holding_pct"])
            for row in positions:
                for k in ["trade_date","reported_isin","ultimate_parent_id","reported_share_class",
                          "original_public_filing_date","latest_position_specific_amendment_date","ownership_denominator_shares"]:
                    self.assertIsNone(row[k])
                self.assertEqual(row["native_currency"],"NZD")
            self.assertEqual(receipt,stage(root/"x",root/"stage",descriptor())[1])
            (dest/"positions.jsonl").write_text("{}\n")
            with self.assertRaises(StageError):stage(root/"x",root/"stage",descriptor())
            self.assertNotIn("third party label",(dest/"source.json").read_text())

    def test_index_source_and_date_guard(self):
        path=SOURCE_PATHS["2026-06-30"]
        raw=f'<a download href="{path}">Download Uploaded: 19 October 2026</a>'.encode()
        self.assertEqual(validate_index(raw,[descriptor()])[path],"2026-10-19")
        with self.assertRaises(StageError):validate_index(raw.replace(b"19 October",b"20 October"),[descriptor()])
        bad=descriptor();bad["source_url"]="https://example.com/a.xlsx"
        with self.assertRaises(StageError):validate_index(raw,[bad])
        with self.assertRaises(StageError):validate_index(raw+raw,[descriptor()])

if __name__=="__main__":unittest.main()
