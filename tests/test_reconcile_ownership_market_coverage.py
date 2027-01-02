import copy
from datetime import date
from hashlib import sha1
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from reconcile_ownership_market_coverage import reconcile


def git_tree(entries, *, directories=False):
    mode, kind = ("040000", "tree") if directories else ("100644", "blob")
    body = b"".join(
        mode.lstrip("0").encode() + b" " + name.encode() + b"\0" + bytes.fromhex(oid)
        for name, oid in sorted(entries.items())
    )
    digest = sha1(f"tree {len(body)}\0".encode() + body, usedforsecurity=False).hexdigest()
    return {
        "sha": digest,
        "truncated": False,
        "tree": [{"path": name, "mode": mode, "type": kind, "sha": oid}
                 for name, oid in reversed(sorted(entries.items()))],
    }


class CoverageTests(unittest.TestCase):
    def setUp(self):
        self.lanes = {lane: git_tree({
            f"0000000001-26-{index:06}.json.gz": "a" * 40 for index in indexes
        }) for lane, indexes in (("firm", (1, 2, 3)), ("fund", (4, 5, 6)))}
        self.root = self.root_for(self.lanes)
        self.manifest = {
            "schema_version": 1, "source_tree": self.root["sha"], "source_revision": "b" * 40,
            "tag": "fixture-release", "report_period": "2026-09-30", "as_of": "2026-12-23",
            "archive_files": 6, "period_selected": {"firm": 1, "fund": 1},
            "source_rows": {"firm": 5, "fund": 4},
            "outside_period": {"firm:2025-12-31": 1, "firm:2026-09-30": 1, "fund:2025-12-31": 1},
            "quarantined_files": 1, "loaded_filings": 2,
            "published": {"firm": {"filing_count": 1, "position_rows": 3},
                          "fund": {"filing_count": 1, "position_rows": 2}},
            "outcomes_firm": {"published": 3, "superseded": 2},
            "outcomes_fund": {"published": 2, "ineligible_instrument": 2},
        }
        self.prior = date(2025, 12, 31)

    @staticmethod
    def root_for(lanes):
        return git_tree({"13f": lanes["firm"]["sha"], "funds": lanes["fund"]["sha"]}, directories=True)

    def audit(self):
        return reconcile(self.manifest, self.root, self.lanes, iter([self.prior, self.prior]))

    def test_joins_archive_counts_and_keeps_late_filings_separate(self):
        result = self.audit()
        self.assertEqual(result["archive_counts"], {
            "firm": {"normalized_files": 3, "without_classified_date": 0},
            "fund": {"normalized_files": 3, "without_classified_date": 1},
        })
        rows = {(row["lane"], row["portfolio_date"]): row for row in result["coverage"]}
        self.assertEqual(len(rows), 4)
        firm = rows["firm", "2026-09-30"]
        self.assertEqual((firm["normalized_filings_classified"], firm["selected_for_release"],
                          firm["after_release_cutoff"], firm["published_filings"],
                          firm["published_position_rows"]), (2, 1, 1, 1, 3))
        for lane in ("firm", "fund"):
            historical = rows[lane, "2025-12-31"]
            self.assertEqual(historical["normalized_filings_classified"], 1)
            for field in ("selected_for_release", "published_filings", "published_position_rows", "after_release_cutoff"):
                self.assertIsNone(historical[field])

    def test_quarantine_after_portfolio_date_classification(self):
        self.manifest["period_selected"]["fund"] = 2
        result = self.audit()
        self.assertEqual(result["archive_counts"]["fund"]["without_classified_date"], 0)
        self.assertEqual(result["release_quarantined_files"], 1)

    def test_rejects_truncation_wrong_pin_content_change_and_duplicate(self):
        original = self.lanes["firm"]
        for mutation, error in (
            (lambda tree: tree.update(truncated=True), "truncated"),
            (lambda tree: tree.update(sha="d" * 40), "unpinned"),
            (lambda tree: tree["tree"][0].update(sha="d" * 40), "reproduce"),
            (lambda tree: tree["tree"].append(tree["tree"][0]), "duplicate"),
        ):
            with self.subTest(error=error):
                self.lanes["firm"] = copy.deepcopy(original)
                mutation(self.lanes["firm"])
                with self.assertRaisesRegex(ValueError, error):
                    self.audit()

    def test_rejects_same_accession_in_two_verified_lanes(self):
        self.lanes["fund"] = self.lanes["firm"]
        self.root = self.root_for(self.lanes)
        self.manifest["source_tree"] = self.root["sha"]
        with self.assertRaisesRegex(ValueError, "both firm and fund"):
            self.audit()

    def test_rejects_release_count_inconsistencies(self):
        original = self.manifest
        for fields, error in (
            ({"archive_files": 7}, "Git tree count"),
            ({"loaded_filings": 1}, "outside-period"),
            ({"period_selected": {"firm": 1, "fund": 0}}, "selected and loaded"),
            ({"outside_period": {"firm:2026-09-30": 3}}, "classified filings exceed"),
            ({"outcomes_firm": {"published": 2, "superseded": 3}}, "source rows"),
        ):
            with self.subTest(error=error):
                self.manifest = original | fields
                with self.assertRaisesRegex(ValueError, error):
                    self.audit()


if __name__ == "__main__":
    unittest.main()
