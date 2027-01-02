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


class ReviewedNativeLineTests(unittest.TestCase):
    """Quarantined bridge uses existing issuer identity and never changes facts."""
    def setUp(self):
        from security_fundamentals_db import connect
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = connect(pathlib.Path(self.tmp.name)/"fundamentals.sqlite")
        self.addCleanup(self.db.close)
        self.cik = "0001046179"
        self.acc = "0001628280-26-025362"
        self.db.execute("INSERT INTO issuer VALUES (?,?,?,?,?)",
                        (self.cik,"Fixture","https://data.sec.gov/example","2026-04-16","fixture"))
        self.db.commit()

    def batch(self):
        def row(metric, value, statement="income", **kwargs):
            root = "https://www.sec.gov/Archives/edgar/data/1046179/000162828026025362/"
            data = dict(cik=self.cik,accession=self.acc,form="20-F",filed="2026-04-16",
                        filing_period_end="2025-12-31",end_date="2025-12-31",
                        start_date="" if statement=="balance" else "2025-01-01",
                        source_type="reviewed_filed_table_row",scope="consolidated",
                        xbrl_taxonomy=None,xbrl_tag=None,requires_reviewed_line_bridge=True,
                        source_url=root+"source.htm",filing_index_url=root+self.acc+"-index.htm",
                        source_label=metric,source_page="F-1",accounting_standard="IFRS",
                        metric=metric,statement=statement,currency="TWD",unit="TWD",
                        fiscal_period="FY",observation_role="current",value=value,
                        source_display_value=str(value),source_scale=1,sign_transform="as_filed")
            data.update(kwargs)
            return data
        rows = [row("revenue",100),row("gross_profit",45),
                row("net_income_attributable_to_parent",18),row("net_income_consolidated",20),
                row("eps_basic",2,unit="TWD/shares"),
                row("operating_cash_flow",30,"cashflow"),
                row("capital_expenditure",10,"cashflow",source_display_value="-10",sign_transform="payment_positive"),
                row("assets",120,"balance")]
        return dict(schema_version=1,stage="reviewed_filed_line_candidate_not_production",
                    checkpoint=dict(cik=self.cik,accession=self.acc),qa=dict(row_count=len(rows)),rows=rows)

    def load(self, batch=None):
        from security_fundamentals_reviewed_lines import git_blob_sha,load_reviewed_batch
        raw=json.dumps(self.batch() if batch is None else batch).encode()
        return load_reviewed_batch(self.db,raw,git_blob_sha(raw))

    def view(self, asof="2026-04-16",currency="TWD"):
        from security_fundamentals_reviewed_lines import annual_reviewed_view
        return annual_reviewed_view(self.db,self.cik,"2025-12-31",asof,currency)

    def fact(self, metric, unit, filed, form="20-F"):
        self.db.execute("INSERT INTO fact VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (self.cik,metric,"ifrs-full","Fixture",unit,"2025-01-01","2025-12-31",
             filed,"0001628280-26-999999",form,2025,"FY","",999,"https://data.sec.gov/example"))
        self.db.commit()

    def test_native_scope_asof_and_replay(self):
        self.assertEqual(self.load()["added"],8)
        self.assertEqual(self.load()["added"],0)
        self.assertEqual(self.db.execute("SELECT count(*) FROM fact").fetchone()[0],0)
        self.assertEqual(self.view("2026-04-15")["status"],"unavailable")
        self.assertEqual(self.view(currency="USD")["status"],"unavailable")
        view=self.view()
        obs={r["metric"]:r for r in view["observations"]}
        self.assertEqual(obs["net_income"]["scope"],"parent_attributable")
        self.assertEqual(obs["net_income_consolidated"]["scope"],"including_noncontrolling")
        self.assertEqual(obs["eps_basic"]["scope"],"ordinary_share")
        self.assertEqual(obs["eps_basic"]["unit"],"TWD/shares")
        self.assertEqual(view["derived"]["gross_margin"]["value"],"0.45")
        self.assertEqual(view["derived"]["free_cash_flow"]["value"],"20")
        self.assertEqual(view["derived"]["free_cash_flow"]["unit"],"TWD")
        self.fact("revenue","USD","2026-04-16")
        self.assertEqual(self.view()["derived"]["gross_margin"]["value"],"0.45")
        self.fact("revenue","TWD","2026-04-16")
        self.assertNotIn("gross_margin",self.view()["derived"])
        self.fact("revenue","TWD","2026-05-01","20-F/A")
        self.assertEqual(self.view("2026-05-01")["status"],"newer_unreviewed_vintage")
        self.assertEqual(self.view()["status"],"reviewed_native_candidate_not_production")

    def test_null_instant_preserves_source_and_checks_raw_overlap(self):
        from security_fundamentals_reviewed_lines import git_blob_sha, validate
        for instant in (None, ""):
            batch = self.batch()
            batch["rows"][-1]["start_date"] = instant
            raw = json.dumps(batch).encode()
            rows = validate(raw, git_blob_sha(raw))
            self.assertEqual(rows[-1][6], "")
            self.assertEqual(json.loads(rows[-1][13])["start_date"], instant)
        batch = self.batch()
        batch["rows"][-1]["start_date"] = None
        self.assertEqual(self.load(batch)["added"], 8)
        self.assertEqual(self.load(batch)["added"], 0)
        self.assertEqual(self.db.execute("SELECT start_date FROM reviewed_filed_line "
                                         "WHERE metric='assets'").fetchone()[0], "")
        self.db.execute("INSERT INTO fact VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (self.cik,"assets","ifrs-full","Assets","TWD","","2025-12-31",
             "2026-04-16",self.acc,"20-F",2025,"FY","",120,"https://data.sec.gov/example"))
        self.db.commit()
        asset = next(x for x in self.view()["observations"] if x["metric"] == "assets")
        self.assertIsNone(asset["value"])
        self.assertEqual(asset["status"], "requires_xbrl_scope_review")
        self.assertIsNone(asset["source"]["start_date"])
        for index, invalid in ((-1, "2025-01-01"), (0, None), (0, "")):
            bad = self.batch()
            bad["rows"][index]["start_date"] = invalid
            raw = json.dumps(bad).encode()
            with self.assertRaises(ValueError):
                validate(raw, git_blob_sha(raw))

    def test_generic_raw_scope_and_cash_endpoint_overlap_is_held(self):
        batch = self.batch()
        from copy import deepcopy
        def extra(base, metric, value, statement, start):
            row = deepcopy(base)
            row.update(metric=metric, source_label=metric, value=value,
                       source_display_value=str(value), statement=statement,
                       start_date=start)
            return row
        batch["rows"].extend([
            extra(batch["rows"][-1], "equity_including_noncontrolling", 80, "balance", None),
            extra(batch["rows"][5], "cash_begin", 10, "cashflow", "2025-01-01"),
            extra(batch["rows"][5], "cash_end", 20, "cashflow", "2025-01-01"),
        ])
        batch["qa"]["row_count"] = len(batch["rows"])
        self.load(batch)
        def raw(metric, unit, start, end, filed="2026-04-16"):
            self.db.execute("INSERT INTO fact VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (self.cik,metric,"ifrs-full","Fixture",unit,start,end,filed,
                 self.acc,"20-F",2025,"FY","",999,"https://data.sec.gov/example"))
            self.db.commit()
        def observations():
            return {o["metric"]: o for o in self.view()["observations"]}
        raw("cash_and_equivalents", "USD", "", "2024-12-31")
        raw("cash_and_equivalents", "TWD", "", "2025-06-30")
        raw("cash_and_equivalents", "TWD", "", "2025-12-31", "2026-04-17")
        self.assertEqual(observations()["cash_begin"]["value"], "10")
        self.assertEqual(observations()["cash_end"]["value"], "20")
        raw("net_income", "TWD", "2025-01-01", "2025-12-31")
        raw("equity", "TWD", "", "2025-12-31")
        raw("cash_and_equivalents", "TWD", "", "2024-12-31")
        obs = observations()
        for metric in ("net_income", "net_income_consolidated",
                       "equity_including_noncontrolling", "cash_begin"):
            self.assertIsNone(obs[metric]["value"])
            self.assertEqual(obs[metric]["status"], "requires_xbrl_scope_review")
        self.assertEqual(obs["cash_end"]["value"], "20")
        raw("cash_and_equivalents", "TWD", "", "2025-12-31")
        obs = observations()
        self.assertIsNone(obs["cash_end"]["value"])
        self.assertEqual(obs["cash_end"]["candidate_value"], "20")
        self.assertEqual(obs["cash_end"]["scope"], "cashflow_statement_cash")
        self.assertEqual(obs["cash_end"]["status"], "requires_xbrl_scope_review")

    def test_pinned_submissions_blocks_unmapped_amendment(self):
        from security_fundamentals_reviewed_lines import git_blob_sha,load_submission_catalog
        self.load()
        self.assertEqual(self.view()["submissions_coverage"],"unverified")
        payload=dict(cik=int(self.cik),filings=dict(recent=dict(
            accessionNumber=[self.acc,"0001628280-26-999998"],
            form=["20-F","20-F/A"],filingDate=["2026-04-16","2026-05-20"],
            reportDate=["2025-12-31","2025-12-31"])))
        raw=json.dumps(payload).encode()
        with self.assertRaises(ValueError):
            load_submission_catalog(self.db,raw,"0"*40,"2026-05-21")
        with self.assertRaises(ValueError):
            load_submission_catalog(self.db,raw,git_blob_sha(raw),"2026-05-19")
        self.assertEqual(load_submission_catalog(self.db,raw,git_blob_sha(raw),"2026-05-21")["annual_notices"],2)
        load_submission_catalog(self.db,raw,git_blob_sha(raw),"2026-05-21")
        self.assertEqual(self.db.execute("SELECT count(*) FROM reviewed_filing_notice").fetchone()[0],2)
        self.assertEqual(self.view()["submissions_coverage"],"pinned_recent_window")
        self.assertEqual(self.view("2026-05-19")["status"],"reviewed_native_candidate_not_production")
        self.assertEqual(self.view("2026-05-20")["status"],"newer_unreviewed_vintage")
        self.assertEqual(self.db.execute("SELECT count(*) FROM fact").fetchone()[0],0)

    def test_cross_currency_new_vintage_does_not_leave_stale_view(self):
        self.load()
        new=self.batch()
        new["checkpoint"]["accession"]="0001628280-26-999998"
        for row in new["rows"]:
            row["accession"]=new["checkpoint"]["accession"]
            row["filed"]="2026-05-20"
            row["currency"]="EUR"
            row["unit"]=row["unit"].replace("TWD","EUR")
            for key in ("source_url","filing_index_url"):
                row[key]=row[key].replace("000162828026025362","000162828026999998").replace(self.acc,new["checkpoint"]["accession"])
        self.load(new)
        self.assertEqual(self.view()["status"],"reviewed_native_candidate_not_production")
        self.assertEqual(self.view("2026-05-20")["status"],"competing_reviewed_vintage")
        self.assertEqual(self.view("2026-05-20","EUR")["status"],"reviewed_native_candidate_not_production")

    def test_exact_sec_filing_index_aliases(self):
        from security_fundamentals_reviewed_lines import git_blob_sha, validate
        cik_root = "https://www.sec.gov/Archives/edgar/data/1046179/"
        direct = cik_root+self.acc+"-index.htm"
        nested = cik_root+self.acc.replace("-", "")+"/"+self.acc+"-index.htm"
        def check(url):
            batch = self.batch()
            for row in batch["rows"]:
                row["filing_index_url"] = url
            raw = json.dumps(batch).encode()
            return validate(raw, git_blob_sha(raw))
        check(nested+"l")
        check(direct+"l")
        for url in (direct, nested):
            with self.subTest(url=url):
                self.assertEqual(len(check(url)), 8)
        for url in (direct.replace("1046179", "1046180"),
                    direct.replace(self.acc, "0001628280-26-999999"),
                    direct.replace("www.sec.gov", "example.org"),
                    direct+"?other=1", nested.replace(self.acc+"-index.htm", "index.htm")):
            with self.subTest(url=url), self.assertRaisesRegex(ValueError, "source lineage mismatch"):
                check(url)

    def test_invalid_contract_and_immutable_vintage(self):
        from security_fundamentals_reviewed_lines import load_reviewed_batch
        raw=json.dumps(self.batch()).encode()
        with self.assertRaises(ValueError):
            load_reviewed_batch(self.db,raw,"0"*40)
        for field, value in (("unit","USD"),("xbrl_tag","Invented"),("value",999),
                             ("source_url","https://example.org"),("filed","2024-01-01")):
            batch=self.batch()
            batch["rows"][0][field]=value
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.load(batch)
        self.load()
        batch=self.batch()
        batch["rows"][0].update(value=101,source_display_value="101")
        with self.assertRaises(ValueError):
            self.load(batch)
        self.assertEqual(self.db.execute("SELECT count(*) FROM reviewed_filed_line").fetchone()[0],8)
        self.assertEqual(next(x for x in self.view()["observations"] if x["metric"]=="revenue")["value"],"100")


if __name__ == "__main__":
    unittest.main()
