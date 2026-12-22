import json
import gzip
import tempfile
import pathlib
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
from collect_filed_statements import PILOTS, parse_report, latest_filings, collect, cached_quarters
from sec_statement_index import discover

XML = """<FilingSummary><MyReports>
<Report><MenuCategory>Statements</MenuCategory><ShortName>Consolidated Statements of Income</ShortName><HtmlFileName>R2.htm</HtmlFileName><Role>income</Role></Report>
<Report><MenuCategory>Statements</MenuCategory><ShortName>Consolidated Balance Sheets</ShortName><HtmlFileName>R3.htm</HtmlFileName><Role>balance</Role></Report>
<Report><MenuCategory>Statements</MenuCategory><ShortName>Consolidated Statements of Cash Flows</ShortName><HtmlFileName>R4.htm</HtmlFileName><Role>cash</Role></Report>
<Report><MenuCategory>Notes</MenuCategory><ShortName>Consolidated Statements of Income</ShortName><HtmlFileName>R99.htm</HtmlFileName></Report>
</MyReports></FilingSummary>"""
HTML = """<html><table><tr><th colspan="3">USD in millions</th></tr>
<tr><th></th><th>2025</th><th>2024</th></tr>
<tr><td style="padding-left:12px">Custom issuer label</td><td>1,234</td><td>(45)</td></tr>
<tr><td>Other <script>unsafe()</script>income</td><td>—</td><td>0</td></tr>
</table></html>"""
SUB = {"cik": 320193, "filings": {"recent": {
    "form": ["10-Q", "10-K", "10-K", "8-K"],
    "accessionNumber": ["0000320193-25-000001", "0000320193-24-000002",
                        "0000320193-23-000003", "0000320193-25-000004"],
    "reportDate": ["2025-03-31", "2024-12-31", "2023-12-31", "2025-04-01"],
    "filingDate": ["2025-05-01", "2025-02-01", "2024-02-01", "2025-04-02"]}}}

class FakeClient:
    def __init__(self):
        self.urls = []
    def get(self, url):
        self.urls.append(url)
        if "/submissions/" in url:
            return json.dumps(SUB).encode()
        if url.endswith("FilingSummary.xml"):
            return XML.encode()
        return HTML.encode()

class FiledTests(unittest.TestCase):
    def test_required_pilot_identities(self):
        self.assertEqual({k: PILOTS[k] for k in ('NVDA', 'KDP', 'AAPL', 'SPGI')},
                         {'NVDA': '0001045810', 'KDP': '0001418135',
                          'AAPL': '0000320193', 'SPGI': '0000064040'})

    def test_statement_discovery(self):
        self.assertEqual(set(discover(XML)), {"income_statement", "balance_sheet", "cash_flow"})
    def test_original_cells(self):
        rows = parse_report(HTML)
        self.assertEqual(rows[0][0]["colspan"], 3)
        self.assertEqual(rows[2][0]["text"], "Custom issuer label")
        self.assertEqual(rows[2][0]["indent"], 12)
        self.assertEqual(rows[2][2]["text"], "(45)")
        self.assertNotIn("unsafe", rows[3][0]["text"])
        self.assertEqual(rows[3][1]["text"], "—")
    def test_invalid_table(self):
        with self.assertRaises(ValueError):
            parse_report("<html><p>No table</p></html>")
    def test_period_selection(self):
        periods = latest_filings(SUB)
        self.assertEqual(periods["annual"]["period_end"], "2024-12-31")
        self.assertEqual(periods["quarterly"]["form"], "10-Q")
    def test_collection_and_idempotence(self):
        client = FakeClient()
        result = collect(client, "AAPL", "0000320193")
        self.assertEqual(sum(len(p["statements"]) for p in result["periods"].values()), 6)
        self.assertEqual(len(client.urls), 9)
        self.assertTrue(result["periods"]["annual"]["statements"]["income_statement"]["source_url"].endswith("R2.htm"))
        client = FakeClient()
        again = collect(client, "AAPL", "0000320193", result)
        self.assertEqual(len(client.urls), 1)
        self.assertEqual(result["periods"], again["periods"])
    def test_identity_mismatch(self):
        with self.assertRaises(ValueError):
            collect(FakeClient(), "KDP", "0001418135")
    def test_expanded_quarterly_history_uses_catalog_units_and_periods(self):
        from ingest_sp1500_fundamentals import TAGS
        cik = "0000320193"
        def fact(metric, unit, value, start=None, **extra):
            item = {"tag": TAGS[metric][0], "taxonomy": "us-gaap",
                    "unit": unit, "val": value, "end": "2025-03-31",
                    "filed": "2025-05-01", "form": "10-Q",
                    "accn": "0000320193-25-000001"}
            if start:
                item["start"] = start
            item.update(extra)
            return item
        fields = {
            "current_assets": [fact("current_assets", "USD", 100),
                               fact("current_assets", "USD", 999, "2025-01-01")],
            "current_liabilities": [fact("current_liabilities", "USD", 50)],
            "eps_basic": [fact("eps_basic", "USD/shares", 2, "2025-01-01"),
                          fact("eps_basic", "USD", 999, "2025-01-01")],
            "weighted_average_diluted_shares": [
                fact("weighted_average_diluted_shares", "shares", 10, "2025-01-01"),
                fact("weighted_average_diluted_shares", "shares", 999)],
            "revenue": [fact("revenue", "USD", 25, "2025-01-01"),
                        fact("revenue", "USD", 999, "2024-10-01"),
                        fact("revenue", "USD", 999, "2025-01-01", filed="2999-01-01")],
            "cash_and_equivalents": [fact("cash_and_equivalents", "USD", 0)],
        }
        with tempfile.TemporaryDirectory() as tmp:
            base = pathlib.Path(tmp)
            (base / "companyfacts").mkdir()
            record = {"cik": cik, "source_url": "https://data.sec.gov/api/xbrl/companyfacts/CIK" + cik + ".json",
                      "retrieved_at": "2025-05-02T00:00:00+00:00", "fields": fields}
            (base / "companyfacts" / (cik + ".json.gz")).write_bytes(gzip.compress(json.dumps(record).encode()))
            with patch("collect_filed_statements.BASE", base / "filed_statements"):
                history = cached_quarters(cik)["history"]
            expected = {"current_assets": 100, "current_liabilities": 50, "eps_basic": 2,
                        "weighted_average_diluted_shares": 10, "revenue": 25, "cash_and_equivalents": 0}
            self.assertEqual({key: [point["val"] for point in points] for key, points in history.items()},
                             {key: [value] for key, value in expected.items()})
            self.assertTrue(all(points[0]["accn"] == "0000320193-25-000001" for points in history.values()))

    def test_incomplete_new_filing_preserves_complete_prior_then_recovers(self):
        prior = collect(FakeClient(), "AAPL", "0000320193")
        prior["periods"]["annual"]["accession"] = "0000320193-23-000003"
        prior["periods"]["annual"]["period_end"] = "2023-12-31"
        prior["periods"]["annual"]["filed"] = "2024-02-01"
        class MissingCash(FakeClient):
            def get(self, url):
                if url.endswith("R4.htm"):
                    raise OSError("temporary cash-flow source failure")
                return super().get(url)
        partial = collect(MissingCash(), "AAPL", "0000320193", prior)
        self.assertEqual(partial["periods"]["annual"], prior["periods"]["annual"])
        self.assertEqual(partial["requested_periods"]["annual"]["accession"],
                         "0000320193-24-000002")
        self.assertTrue(any(e.get("retained_accession") == "0000320193-23-000003"
                            for e in partial["errors"]))
        repaired = collect(FakeClient(), "AAPL", "0000320193", partial)
        self.assertEqual(repaired["periods"]["annual"]["accession"],
                         "0000320193-24-000002")
        self.assertEqual(len(repaired["periods"]["annual"]["statements"]), 3)
        self.assertFalse(repaired["errors"])

    def test_partial_source_retention(self):
        prior = collect(FakeClient(), "AAPL", "0000320193")
        class Missing(FakeClient):
            def get(self, url):
                if url.endswith("FilingSummary.xml"):
                    raise OSError("source unavailable")
                return super().get(url)
        prior["periods"]["annual"]["accession"] = "0000320193-23-000003"
        result = collect(Missing(), "AAPL", "0000320193", prior)
        self.assertEqual(result["periods"]["annual"], prior["periods"]["annual"])
        self.assertTrue(result["errors"])

if __name__ == "__main__":
    unittest.main()
