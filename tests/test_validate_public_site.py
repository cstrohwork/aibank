import importlib.util
import hashlib
import json
from pathlib import Path
import tempfile
import unittest


MODULE_PATH = Path(__file__).parents[1] / "scripts" / "validate_public_site.py"
SPEC = importlib.util.spec_from_file_location("validate_public_site", MODULE_PATH)
validator = importlib.util.module_from_spec(SPEC)
assert SPEC.loader
SPEC.loader.exec_module(validator)


class PublicSiteValidatorTests(unittest.TestCase):
    def write(self, root: Path, name: str, content: str) -> None:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def make_required_json(self, root: Path) -> None:
        self.write(root, ".nojekyll", "")
        self.write(
            root,
            ".github/workflows/deploy-pages.yml",
            "contents: read\npages: write\nid-token: write\n"
            "actions/configure-pages@v5\nactions/upload-pages-artifact@v4\n"
            "actions/deploy-pages@v4\n",
        )
        self.write(root, "CapitalSignal/data/atlas/manifest.json", '{"lenses":{}}')
        self.write(root, "CapitalSignal/data/13f/index.json", '{"managers":[]}')
        self.write(root, "CapitalSignal/data/fundamentals/model_data.json", '{"companies":{}}')
        self.write(
            root, "CapitalSignal/data/history/status.json",
            json.dumps({
                "schema_version": 1, "status": "in_progress",
                "updated_at": "2026-11-29T00:00:00Z",
                "investor_filings": {"current_day": {}, "current_quarter": {}},
                "filing_quarter_tracker": {"quarters": []},
            }),
        )
        self.write(
            root, "CapitalSignal/spotlight/investors/manifest.json",
            json.dumps({
                "schema_version": 1, "cached_investor_count": 10,
                "generated_count": 9, "failed_active_count": 1, "changed_this_run": 2,
            }),
        )
        self.write(root, "CapitalSignal/data/fundamentals/status.json", '{}')
        self.write(root, "CapitalSignal/data/fundamentals/model_status.json", '{}')
        self.write(root, "CapitalSignal/skunkworks/catalog.json", '[]')

    def test_ownership_indexes_require_exact_pages_in_one_generation(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.make_required_json(root)
            for directory, ticker, lane, digest in (
                ("pages", "NVDA", "firm", "b" * 64), ("funds", "KDP", "fund", "b" * 64),
            ):
                prefix = f"CapitalSignal/ownership/data/{directory}/{ticker}"
                meta = {"ticker": ticker, "lane": lane, "candidate_sha256": digest,
                        "source_commit": "a" * 40, "report_date": "2026-09-30"}
                holding = {"accession": f"{ticker}-filing", "filed_at": "2026-10-06",
                           "source_url": f"https://www.sec.gov/{ticker}"}
                page = json.dumps({**meta, "page": 1, "first_rank": 1, "last_rank": 1, "positions": [holding]})
                count_field = "eligible_funds" if lane == "fund" else "eligible_managers"
                manifest = {**meta, count_field: 1, "page_size": 100, "pages": {"0001.json": {
                    "rows": 1, "sha256": hashlib.sha256(page.encode()).hexdigest(),
                }}}
                self.write(root, prefix + "/index.json", json.dumps(manifest))
                self.write(root, prefix + "/0001.json", page)
                if lane == "firm":
                    self.write(root, "CapitalSignal/ownership/data/NVDA.json", json.dumps({
                        "ticker": ticker, "period": meta["report_date"], "source_commit": meta["source_commit"],
                        "eligible_managers": 1, "positions": [holding],
                    }))
            report = validator.validate(root)
            self.assertEqual(report["ownership_pages"], 2)
            self.assertEqual(report["error_count"], 0)
            top = root / "CapitalSignal/ownership/data/NVDA.json"
            original = json.loads(top.read_text())
            top.write_text(json.dumps({**original, "positions": []}))
            report = validator.validate(root)
            self.assertTrue(any("disagrees with its ranked first page" in item for item in report["errors"]))
            top.write_text(json.dumps(original))
            self.write(root, "CapitalSignal/ownership/data/filing-context.json", json.dumps({
                "source_commit": "a" * 40,
                "filings": {ticker + "-filing": {
                    "accession": ticker + "-filing", "lane": lane, "report_date": "2026-09-30",
                    "filed_at": "2026-10-06", "source_url": f"https://www.sec.gov/{ticker}",
                } for ticker, lane in (("NVDA", "firm"), ("KDP", "fund"))},
            }))
            self.assertEqual(validator.validate(root)["error_count"], 0)
            context = root / "CapitalSignal/ownership/data/filing-context.json"
            corrupted = json.loads(context.read_text())
            corrupted["filings"]["KDP-filing"]["filed_at"] = "2026-10-07"
            context.write_text(json.dumps(corrupted))
            self.assertTrue(any("disagrees with first-page filing KDP-filing" in item
                                for item in validator.validate(root)["errors"]))
            context.unlink()
            kdp = root / "CapitalSignal/ownership/data/funds/KDP"
            manifest = json.loads((kdp / "index.json").read_text())
            kdp_page = kdp / "0001.json"
            original_page = kdp_page.read_text()
            bad_page = json.dumps({**json.loads(original_page), "first_rank": 2})
            kdp_page.write_text(bad_page)
            bad_rank_manifest = {**manifest, "pages": {"0001.json": {
                "rows": 1, "sha256": hashlib.sha256(bad_page.encode()).hexdigest(),
            }}}
            (kdp / "index.json").write_text(json.dumps(bad_rank_manifest))
            self.assertTrue(any("disagrees with its ownership page index" in item
                                for item in validator.validate(root)["errors"]))
            kdp_page.write_text(original_page)
            (kdp / "index.json").write_text(json.dumps({**manifest, "candidate_sha256": "c" * 64}))
            report = validator.validate(root)
            self.assertTrue(any("mix audited checkpoint generations" in item for item in report["errors"]))
            self.assertTrue(any("page index" in item for item in report["errors"]))
            (kdp / "0001.json").unlink()
            report = validator.validate(root)
            self.assertTrue(any("missing, unexpected or nonconsecutive" in item for item in report["errors"]))

    def test_validates_relative_css_and_external_references(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.make_required_json(root)
            self.write(root, "index.html", '<a href="CapitalSignal/"></a><a href="https://sec.gov/"></a>')
            self.write(root, "CapitalSignal/index.html", '<link href="site.css"><img src="asset.svg">')
            self.write(root, "CapitalSignal/site.css", 'body{background:url("asset.svg")}')
            self.write(root, "CapitalSignal/asset.svg", '<svg/>')
            report = validator.validate(root)
            self.assertEqual(report["error_count"], 0)
            self.assertEqual(report["local_references"], 4)

    def test_rejects_root_local_html_css_and_code_requests(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.make_required_json(root)
            self.write(
                root, "index.html",
                '<a href="/CapitalSignal/"></a><script>fetch("/CapitalSignal/data.json")</script>',
            )
            self.write(root, "CapitalSignal/index.html", '<link href="site.css">')
            self.write(root, "CapitalSignal/site.css", 'body{background:url("/CapitalSignal/a.svg")}')
            self.write(root, "CapitalSignal/a.svg", '<svg/>')
            report = validator.validate(root)
            self.assertEqual(report["root_local_references"], 2)
            self.assertEqual(report["root_code_requests"], 1)
            self.assertEqual(report["error_count"], 3)
            self.assertTrue(any("root-local code request" in item for item in report["errors"]))

    def test_reports_missing_local_link_and_invalid_json(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.make_required_json(root)
            self.write(root, "index.html", '<a href="missing/"></a>')
            self.write(root, "bad.json", '{')
            report = validator.validate(root)
            self.assertEqual(report["error_count"], 2)
            self.assertTrue(any("missing/" in item for item in report["errors"]))
            self.assertTrue(any("bad.json" in item for item in report["errors"]))

    def test_rejects_internal_fields_in_public_history_status(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.make_required_json(root)
            self.write(root, "index.html", "<title>ok</title>")
            self.write(
                root, "CapitalSignal/data/history/status.json",
                json.dumps({
                    "schema_version": 1, "investor_filings": {},
                    "filing_quarter_tracker": {}, "raw_storage_backend": "private",
                }),
            )
            report = validator.validate(root)
            self.assertTrue(any("internal worker fields" in error for error in report["errors"]))

    def test_rejects_internal_fields_in_public_profile_status(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.make_required_json(root)
            self.write(root, "index.html", "<title>ok</title>")
            self.write(
                root, "CapitalSignal/spotlight/investors/manifest.json",
                json.dumps({
                    "schema_version": 1, "cached_investor_count": 1,
                    "generated_count": 1, "failed_active_count": 0, "changed_this_run": 0,
                    "scope": "private",
                }),
            )
            report = validator.validate(root)
            self.assertTrue(any("worker fields" in error for error in report["errors"]))

    def test_checks_generated_manifest_targets(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.make_required_json(root)
            self.write(root, "index.html", '<title>ok</title>')
            self.write(
                root, "CapitalSignal/data/atlas/manifest.json",
                json.dumps({"lenses": {"managers": [{"file": "missing.json"}]}}),
            )
            report = validator.validate(root)
            self.assertEqual(report["error_count"], 1)
            self.assertIn("atlas manifest", report["errors"][0])

    def test_requires_empty_nojekyll_marker(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.make_required_json(root)
            self.write(root, "index.html", "<title>ok</title>")
            (root / ".nojekyll").unlink()
            report = validator.validate(root)
            self.assertFalse(report["nojekyll_ready"])
            self.assertEqual(report["error_count"], 1)
            self.assertIn(".nojekyll", report["errors"][0])

            self.write(root, ".nojekyll", "unexpected content")
            report = validator.validate(root)
            self.assertFalse(report["nojekyll_ready"])
            self.assertEqual(report["error_count"], 1)

    def test_requires_least_privilege_pages_workflow(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.make_required_json(root)
            self.write(root, "index.html", "<title>ok</title>")
            workflow = root / ".github/workflows/deploy-pages.yml"
            workflow.unlink()
            report = validator.validate(root)
            self.assertFalse(report["pages_workflow_ready"])
            self.assertEqual(report["error_count"], 1)

            self.write(
                root,
                ".github/workflows/deploy-pages.yml",
                "contents: write\npages: write\nid-token: write\n"
                "actions/configure-pages@v5\nactions/upload-pages-artifact@v4\n"
                "actions/deploy-pages@v4\n",
            )
            report = validator.validate(root)
            self.assertFalse(report["pages_workflow_ready"])
            self.assertEqual(report["error_count"], 1)


if __name__ == "__main__":
    unittest.main()
