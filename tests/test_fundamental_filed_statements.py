import json
import pathlib
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
from collect_filed_statements import PILOTS, parse_report, latest_filings, collect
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
