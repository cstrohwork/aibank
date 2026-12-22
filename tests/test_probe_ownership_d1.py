from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from probe_ownership_d1 import FIELDS, SECURITIES, probe


class OwnershipProbeTests(unittest.TestCase):
    def setUp(self):
        self.period = "2026-09-30"
        self.rows = [
            ["firm", SECURITIES["KDP"], "cik:0000000001", "Manager", self.period,
             "5", "100.005", "0000000001-26-000001", ordinal, "2026-11-01",
             "https://www.sec.gov/Archives/edgar/data/1/manager.txt"]
            for ordinal in (2, 10)
        ] + [
            ["fund", SECURITIES["KDP"], "series:S000000001", "Fund", self.period,
             "5", "90", "0000000002-26-000001", 1, "2026-11-02",
             "https://www.sec.gov/Archives/edgar/data/2/fund.txt"],
        ]
        self.audit = {"period": self.period, "rows": self.rows}
        self.calls = []

    def fetch(self, route, fields):
        self.calls.append((route, dict(fields)))
        common = {"release_id": "active", "period": self.period}
        if route == "coverage":
            return {**common, "issuers": [
                {"ticker": ticker, "security_id": security, "firm": ticker == "KDP", "fund": ticker == "KDP"}
                for ticker, security in SECURITIES.items()
            ]}
        if route == "reporters":
            name, reporter, queries = {
                "firm": ("Manager", "cik:0000000001", {"manage"}),
                "fund": ("Fund", "series:S000000001", {"fun"}),
            }[fields["lane"]]
            self.assertIn(fields["q"], queries | {reporter})
            return {**common, "lane": fields["lane"], "truncated": False,
                    "reporters": [{"reporter_id": reporter, "reporter_name": name}]}
        selector = "ticker" if "ticker" in fields else "reporter_id"
        value, lane = fields[selector], fields["lane"]
        rows = [row for row in self.rows
                if row[0] == lane and (row[1] == SECURITIES[value] if selector == "ticker" else row[2] == value)]
        if "cursor" in fields:
            rows = rows[1:]
        page = rows[:fields.get("limit", 250)]
        positions = []
        for row in page:
            position = dict(zip(FIELDS, [row[2], row[3], *row[5:]]))
            if selector == "reporter_id":
                position["security_id"] = row[1]
            positions.append(position)
        cursor = f"active/{lane}/{value}/{page[-1][7]}:{page[-1][8]}" if len(rows) > len(page) else None
        return {**common, selector: value, "lane": lane, "positions": positions, "next_cursor": cursor}

    def test_reads_pinned_issuer_reporter_and_coverage_pages(self):
        result = probe(self.fetch, self.audit, "active", page_size=1)
        expected = {f"{lane}:{ticker}": 0 for ticker in SECURITIES for lane in ("firm", "fund")}
        expected.update({"firm:KDP": 2, "fund:KDP": 1})
        self.assertEqual(result["issuer_counts"], expected)
        self.assertEqual(result["reporter_counts"], {"firm:cik:0000000001": 2, "fund:series:S000000001": 1})
        self.assertTrue(result["coverage_verified"])
        self.assertEqual(result["reporter_search_checks"], {"firm": 2, "fund": 2})
        self.assertEqual(self.calls[0], self.calls[-1])
        self.assertTrue(all(fields["release_id"] == "active" for _, fields in self.calls))

    def test_verifies_counts_without_confusing_rows_filers_and_reporters(self):
        def fetch(route, fields):
            result = self.fetch(route, fields)
            if route == "coverage":
                self.assertEqual(fields["include_counts"], "1")
                for issuer in result["issuers"]:
                    count = issuer["ticker"] == "KDP"
                    issuer["counts"] = {
                        lane: {"position_rows": int(count) * (2 if lane == "firm" else 1),
                               "distinct_reporters": int(count), "distinct_filings": int(count)}
                        for lane in ("firm", "fund")
                    }
            return result

        self.assertTrue(probe(fetch, self.audit, "active", verify_counts=True)["coverage_verified"])

        def overcounts(route, fields):
            result = fetch(route, fields)
            if route == "coverage":
                next(i for i in result["issuers"] if i["ticker"] == "KDP")["counts"]["firm"]["distinct_reporters"] = 2
            return result

        with self.assertRaisesRegex(ValueError, "coverage differs"):
            probe(overcounts, self.audit, "active", verify_counts=True)

    def test_legacy_check_uses_only_existing_unpinned_issuer_queries(self):
        result = probe(self.fetch, self.audit, "active", issuer_only=True)
        self.assertFalse(result["coverage_verified"])
        self.assertEqual(result["reporter_counts"], {})
        self.assertEqual(result["reporter_search_checks"], {})
        self.assertEqual(self.calls, [("positions", {"ticker": "KDP", "lane": lane}) for lane in ("firm", "fund")])

    def test_rejects_search_results_from_wrong_lane_or_generation(self):
        def broken(route, fields):
            result = self.fetch(route, fields)
            if route == "reporters" and fields["lane"] == "fund":
                result.update(overrides)
            return result

        for overrides in ({"lane": "firm"}, {"release_id": "old"}, {"reporters": []}, {"truncated": True}):
            with self.subTest(overrides=overrides), self.assertRaisesRegex(ValueError, "fund reporter search differs"):
                probe(broken, self.audit, "active")

    def test_rejects_positions_in_an_issuer_lane_with_no_audited_rows(self):
        def fetch(route, fields):
            result = self.fetch(route, fields)
            if route == "positions" and fields.get("ticker") == "SPGI" and fields["lane"] == "fund":
                unexpected = self.fetch("positions", {**fields, "ticker": "KDP"})
                result["positions"] = unexpected["positions"]
            return result

        with self.assertRaisesRegex(ValueError, "fund SPGI: unexpected result size"):
            probe(fetch, self.audit, "active")

    def test_rejects_wrong_release_same_count_changes_and_bad_continuation(self):
        def broken(route, fields):
            result = self.fetch(route, fields)
            if route == "positions" and result["positions"]:
                if failure == "release":
                    result["release_id"] = "other"
                elif failure == "value":
                    result["positions"][0]["value_usd"] = "100.006"
                else:
                    result["next_cursor"] = result["next_cursor"].replace("active/", "other/", 1)
            return result
        for failure, message in (("release", "release differs"), ("value", "positions differ"),
                                 ("cursor", "invalid continuation")):
            with self.subTest(failure=failure), self.assertRaisesRegex(ValueError, message):
                probe(broken, self.audit, "active", page_size=1)
