import hashlib
import gzip
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest


MODULE_PATH = Path(__file__).parents[1] / "scripts" / "sync_public_site.py"
SPEC = importlib.util.spec_from_file_location("sync_public_site", MODULE_PATH)
sync = importlib.util.module_from_spec(SPEC)
assert SPEC.loader
SPEC.loader.exec_module(sync)


class PublicSiteSyncTests(unittest.TestCase):
    def make_site(self, root: Path) -> None:
        for name in sync.REQUIRED_FILES:
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("<!doctype html><title>public</title>", encoding="utf-8")
        status = {
            "status": "in_progress", "updated_at": "2026-11-29T04:29:53Z",
            "catalogued_filings": 12, "archived_filings": 9, "pending_filings": 3,
            "download_failures": 0, "normalization_failures": 0,
            "live_feed": {"status": "ok", "new_accessions": 1, "private_detail": "omit"},
            "investor_filings": {
                "filing_date_timezone": "America/New_York", "as_of_date": "2026-11-29",
                "current_quarter_start": "2026-10-01",
                "current_day": {"discovered": 1, "archived": 1, "pending": 0, "failed": 0, "deferred": 0, "positions_parsed": 1, "normalization_errors": 0, "by_form": {}},
                "current_quarter": {"discovered": 2, "archived": 1, "pending": 1, "failed": 0, "deferred": 0, "positions_parsed": 1, "normalization_errors": 0, "by_form": {}},
            },
            "filing_quarter_tracker": {
                "filing_date_timezone": "America/New_York", "coverage_start": "2025-09-30",
                "as_of_date": "2026-11-29", "quarters": [],
            },
            "investor_ingestion_priority": {"private": True},
            "raw_storage_backend": "private storage details", "storage_limit_bytes": 123,
        }
        status_path = root / "CapitalSignal/data/history/status.json"
        status_path.parent.mkdir(parents=True, exist_ok=True)
        status_path.write_text(json.dumps(status), encoding="utf-8")
        checkpoint = {
            "cached_investor_count": 9470, "generated_count": 9470,
            "failed_active_count": 0, "changed_this_run": 12,
            "scope": "private worker scope",
            "validated_normalized_usd_profile_count": 9284,
        }
        checkpoint_path = root / "CapitalSignal/spotlight/investors/checkpoint.json"
        checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
        checkpoint_path.write_text(json.dumps(checkpoint), encoding="utf-8")

    def test_collects_reviewed_pages_and_browser_data_only(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.make_site(root)
            included = {
                "CapitalSignal/atlas/atlas.js": "console.log('public')",
                "CapitalSignal/ownership/data/NVDA.json": "{}",
                "CapitalSignal/ownership/data/reported-holdings.json": "{}",
                "CapitalSignal/ownership/data/pages/NVDA/index.json": "{}",
                "CapitalSignal/ownership/data/funds/KDP/0001.json": "{}",
                "CapitalSignal/ownership/data/changes/fund/AAPL/index.json": "{}",
                "CapitalSignal/ownership/data/denominators/KDP.json": "{}",
                "CapitalSignal/ownership/data/filing-context.json": "{}",
                "CapitalSignal/spotlight/investors/1/profile.json": "{}",
                "CapitalSignal/spotlight/funds/1/S1/versions/a.json": "{}",
                "CapitalSignal/data/atlas/manifest.json": "{}",
                "CapitalSignal/data/13f/index.json": "{}",
                "CapitalSignal/data/fundamentals/status.json": "{}",
                "CapitalSignal/data/fundamentals/model_companies/0001.json": "{}",
            }
            for name, content in included.items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, encoding="utf-8")
            excluded = {
                "CNAME": "www.ainvestmentbank.ai",
                "scripts/ingest.py": "private worker",
                "CapitalSignal/WORKER_BACKLOG.md": "internal",
                "CapitalSignal/data/history/status.json": "worker state",
                "CapitalSignal/data/fundamentals/companyfacts/secret.json": "raw cache",
                "CapitalSignal/spotlight/investors/1/debug.json": "internal",
                "CapitalSignal/ownership/data/pages/NVDA/worker.json": "{}",
                "CapitalSignal/ownership/data/funds/NVDA/snapshot.parquet": "private",
                "CapitalSignal/ownership/data/pages/OTHER/index.json": "{}",
                "CapitalSignal/ownership/data/changes/internal/KDP/index.json": "{}",
                "CapitalSignal/ownership/data/worker-audit.json": "{}",
                "CapitalSignal/ownership/data/reported-holdings-private.json": "{}",
                "CapitalSignal/ownership/data/reported-holdings.duckdb": "private",
                "CapitalSignal/ownership/data/pages/NVDA/staging.log.txt": "private",
            }
            for name, content in excluded.items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, encoding="utf-8")
            files = sync.collect(root)
            self.assertTrue(set(included).issubset(files))
            self.assertTrue(set(excluded).isdisjoint(files))

    def test_filed_statement_publication_is_limited_to_four_pilots(self):
        from pathlib import PurePosixPath
        base = PurePosixPath("CapitalSignal/data/fundamentals/filed_statements")
        for cik in ("0001045810", "0001418135", "0000320193", "0000064040"):
            with self.subTest(cik=cik):
                self.assertTrue(sync._is_public_json(base / (cik + ".json")))
        self.assertFalse(sync._is_public_json(base / "0000000001.json"))
        self.assertFalse(sync._is_public_json(base / "checkpoint.json"))

    def test_audit_rejects_high_confidence_secret(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "index.html"
            path.write_text("ghp_" + "A" * 36, encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "GitHub token"):
                sync.audit({"index.html": path})

    def test_stage_is_exact_and_hash_manifested(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "source"
            root.mkdir()
            self.make_site(root)
            files = sync.collect(root)
            destination = Path(temp) / "stage"
            stale = destination / "stale.txt"
            stale.parent.mkdir(parents=True)
            stale.write_text("remove me", encoding="utf-8")
            manifest = sync.stage(files, destination, root)
            self.assertFalse(stale.exists())
            self.assertEqual(
                manifest["file_count"],
                len(sync.REQUIRED_FILES) + len(sync.GENERATED_PUBLIC_FILES) + 2,
            )
            self.assertFalse(manifest["custom_domain_included"])
            self.assertEqual((destination / ".nojekyll").read_bytes(), b"")
            marker = next(x for x in manifest["files"] if x["path"] == ".nojekyll")
            self.assertEqual(marker["bytes"], 0)
            self.assertEqual(marker["sha256"], hashlib.sha256(b"").hexdigest())
            workflow_path = destination / ".github/workflows/deploy-pages.yml"
            workflow = workflow_path.read_text(encoding="utf-8")
            self.assertIn("pages: write", workflow)
            self.assertIn("id-token: write", workflow)
            self.assertIn("actions/upload-pages-artifact@v4", workflow)
            self.assertIn("actions/deploy-pages@v4", workflow)
            self.assertNotIn("CNAME", workflow)
            workflow_entry = next(
                x for x in manifest["files"]
                if x["path"] == ".github/workflows/deploy-pages.yml"
            )
            self.assertEqual(
                workflow_entry["sha256"],
                hashlib.sha256(workflow_path.read_bytes()).hexdigest(),
            )
            public_status = json.loads((destination / "CapitalSignal/data/history/status.json").read_text(encoding="utf-8"))
            self.assertEqual(public_status["schema_version"], 1)
            self.assertEqual(public_status["catalogued_filings"], 12)
            self.assertEqual(public_status["investor_filings"]["current_day"]["archived"], 1)
            self.assertEqual(public_status["live_feed"], {"status": "ok", "new_accessions": 1})
            self.assertNotIn("investor_ingestion_priority", public_status)
            self.assertNotIn("raw_storage_backend", public_status)
            self.assertNotIn("storage_limit_bytes", public_status)
            public_profiles = json.loads((destination / "CapitalSignal/spotlight/investors/manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(public_profiles["cached_investor_count"], 9470)
            self.assertEqual(public_profiles["generated_count"], 9470)
            self.assertEqual(public_profiles["failed_active_count"], 0)
            self.assertEqual(public_profiles["changed_this_run"], 12)
            self.assertNotIn("scope", public_profiles)
            self.assertNotIn("validated_normalized_usd_profile_count", public_profiles)
            written = json.loads(
                (destination / "public-site-inventory.json").read_text(encoding="utf-8")
            )
            self.assertEqual(written["files"], manifest["files"])

    def test_pages_artifact_limit_exceeds_publisher_cap(self):
        self.assertLess(sync.MAX_TOTAL_BYTES, sync.PAGES_ARTIFACT_MAX_BYTES)

    def test_stage_rewrites_root_local_html_links_for_project_pages(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "source"
            root.mkdir()
            self.make_site(root)
            page = root / "CapitalSignal" / "daily" / "2026-11-22" / "index.html"
            page.parent.mkdir(parents=True, exist_ok=True)
            page.write_text(
                '<a href="/">Home</a><a href="/CapitalSignal/weekly/?x=1#top">Weekly</a>'
                '<script src="//cdn.example.test/a.js"></script>'
                '<link rel="canonical" href="https://www.ainvestmentbank.ai/CapitalSignal/">',
                encoding="utf-8",
            )
            files = sync.collect(root)
            destination = Path(temp) / "stage"
            manifest = sync.stage(files, destination, root)
            rendered = (destination / page.relative_to(root)).read_text(encoding="utf-8")
            self.assertIn('href="../../../"', rendered)
            self.assertIn('href="../../weekly/?x=1#top"', rendered)
            self.assertIn('src="//cdn.example.test/a.js"', rendered)
            self.assertIn('href="https://www.ainvestmentbank.ai/CapitalSignal/"', rendered)
            self.assertEqual(manifest["portable_root_references_rewritten"], 2)
            entry = next(x for x in manifest["files"] if x["path"] == page.relative_to(root).as_posix())
            self.assertEqual(entry["sha256"], hashlib.sha256(rendered.encode()).hexdigest())


    def test_reviewed_compact_fundamentals_history_contract(self):
        history = {
            "schema_version": 1, "periods": ["2025-12-31"],
            "statements": {"income_statement": {"revenue": [[1, "USD", "2025-01-01", "reported", [0]]]},
                           "balance_sheet": {"assets": [None]}, "cash_flow": {}},
            "derived": {},
            "sources": [["0000000000-26-000001", "2026-02-01", "10-K", "us-gaap",
                         "Revenue", "2025-01-01", "2025-12-31", 1, "USD", None]],
            "scope": "fixture",
        }
        self.assertTrue(sync._compact_statement_history_valid(history))
        self.assertFalse(sync._compact_statement_history_valid({**history, "internal": "reject"}))
        history["statements"]["income_statement"]["revenue"][0][4] = [1]
        self.assertFalse(sync._compact_statement_history_valid(history))
        history["statements"]["income_statement"]["revenue"] = []
        self.assertFalse(sync._compact_statement_history_valid(history))

    def make_projection(self, root, *, compressed=True, approved=True, scope="fixture", cutoff_mutation=None):
        folder = root / sync.PROJECTION_DIR
        folder.mkdir(parents=True, exist_ok=True)
        cik = "0001045810"
        generation = {"sha256": "a" * 64, "cache_issuer_denominator": 1,
                      "source_revision": "b" * 40}
        as_of = "2026-12-26"
        views = {period: {"normalized": {"cik": cik, "period_type": period, "as_of": as_of},
                          "summary": {"cik": cik}, "filed": [], "history": {},
                          "cash_flow_history": {}, "multiples": {}}
                 for period in ("annual", "quarterly")}
        if cutoff_mutation is not None:
            frequency, mutation = cutoff_mutation
            if mutation == "missing":
                del views[frequency]["normalized"]["as_of"]
            else:
                views[frequency]["normalized"]["as_of"] = "2026-12-25"
        data = json.dumps({"schema_version": 1, "generation": generation, "as_of": as_of,
                           "issuer": {"cik": cik}, "views": views,
                           "historical_fiscal_multiples": {}, "scope": scope}).encode()
        digest = hashlib.sha256(data).hexdigest()
        name = f"{cik}-{digest}.json"
        row = {"cik": cik, "name": "fixture", "ticker": "NVDA", "file": name,
               "bytes": len(data), "sha256": digest}
        manifest = {"schema_version": 1, "generation": generation, "as_of": as_of,
                    "selected_issuer_count": 1, "issuers": [row]}
        if compressed:
            packed = gzip.compress(data, mtime=0)
            row.update(transport_file=name + ".gz", transport_bytes=len(packed),
                       transport_sha256=hashlib.sha256(packed).hexdigest(), transport_encoding="gzip")
            manifest.update(transport_schema_version=1, transport_status="verified_gzip")
            if approved:
                manifest["transport_publication_status"] = "approved"
            (folder / row["transport_file"]).write_bytes(packed)
            decoder = root / sync.PROJECTION_DECODER
            decoder.parent.mkdir(parents=True, exist_ok=True)
            decoder.write_text("export const fixture = true;", encoding="utf-8")
        else:
            (folder / name).write_bytes(data)
        (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        return folder, manifest, row, data

    def test_only_exact_decoder_and_pinned_approved_gzip_are_published(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "source"
            self.make_site(root)
            folder, manifest, row, data = self.make_projection(root)
            (folder / row["file"]).write_bytes(data)  # raw rollback/orphan, not public in gzip mode
            (folder / "private.json.gz").write_bytes(gzip.compress(b"private"))
            (folder / "experimental-transport-index.json").write_text("{}")
            arbitrary = root / "CapitalSignal/fundamentals/internal.mjs"
            arbitrary.write_text("private module")
            files = sync.collect(root)
            compressed = f"{sync.PROJECTION_DIR}/{row['transport_file']}"
            self.assertIn(sync.PROJECTION_DECODER, files)
            self.assertIn(compressed, files)
            self.assertNotIn(arbitrary.relative_to(root).as_posix(), files)
            self.assertNotIn(f"{sync.PROJECTION_DIR}/{row['file']}", files)
            self.assertNotIn(f"{sync.PROJECTION_DIR}/private.json.gz", files)
            self.assertNotIn(f"{sync.PROJECTION_DIR}/experimental-transport-index.json", files)
            sync.audit(files)
            destination = Path(temp) / "stage"
            record = sync.stage(files, destination, root)
            staged = (destination / compressed).read_bytes()
            self.assertEqual(gzip.decompress(staged), data)
            self.assertEqual(next(x for x in record["files"] if x["path"] == compressed)["sha256"],
                             hashlib.sha256(staged).hexdigest())
            # A retained raw generation can still be selected independently.
            self.make_projection(root, compressed=False)
            files = sync.collect(root)
            self.assertNotIn(compressed, files)
            self.assertIn(f"{sync.PROJECTION_DIR}/{row['file']}", files)

    def test_gzip_requires_explicit_promotion_and_decoder(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            folder, manifest, row, data = self.make_projection(root, approved=False)
            with self.assertRaisesRegex(RuntimeError, "Unapproved"):
                list(sync._reviewed_projection_paths(root))
            manifest["transport_publication_status"] = "approved"
            (folder / "manifest.json").write_text(json.dumps(manifest))
            (root / sync.PROJECTION_DECODER).unlink()
            with self.assertRaisesRegex(RuntimeError, "decoder missing"):
                list(sync._reviewed_projection_paths(root))

    def test_gzip_rejects_unsafe_reference_bad_bytes_and_inflation(self):
        for mutation in ("path", "packed_digest", "raw_digest", "missing", "oversize", "encoding", "budget", "decoded_budget", "secret", "invalid_stream"):
            with self.subTest(mutation=mutation), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                folder, manifest, row, data = self.make_projection(root,
                    scope=("ghp_" + "A" * 36 if mutation == "secret" else "fixture"))
                path = folder / row["transport_file"]
                if mutation == "path": row["transport_file"] = "../outside.gz"
                if mutation == "packed_digest": row["transport_sha256"] = "c" * 64
                if mutation == "raw_digest": row["bytes"] -= 1
                if mutation == "missing": path.unlink()
                if mutation == "oversize": row["transport_bytes"] = sync.PROJECTION_BUNDLE_BYTES + 1
                if mutation == "encoding": row["transport_encoding"] = "br"
                if mutation == "invalid_stream":
                    raw = b"not gzip"
                    path.write_bytes(raw)
                    row["transport_bytes"] = len(raw)
                    row["transport_sha256"] = hashlib.sha256(raw).hexdigest()
                (folder / "manifest.json").write_text(json.dumps(manifest))
                from unittest.mock import patch
                with patch.object(sync, "PROJECTION_BYTES", 1 if mutation == "budget" else sync.PROJECTION_BYTES), \
                     patch.object(sync, "PROJECTION_DECODE_BYTES", 1 if mutation == "decoded_budget" else sync.PROJECTION_DECODE_BYTES):
                    with self.assertRaises(RuntimeError):
                        list(sync._reviewed_projection_paths(root))

    def test_rehashed_projection_requires_matching_normalized_cutoff(self):
        for compressed in (False, True):
            for frequency in ("annual", "quarterly"):
                for mutation in ("missing", "wrong"):
                    with self.subTest(compressed=compressed, frequency=frequency, mutation=mutation), tempfile.TemporaryDirectory() as temp:
                        root = Path(temp)
                        self.make_projection(root, compressed=compressed,
                                             cutoff_mutation=(frequency, mutation))
                        with self.assertRaisesRegex(RuntimeError, "view contract mismatch"):
                            list(sync._reviewed_projection_paths(root))

    def test_manifest_cutoff_required(self):
        for compressed in (False, True):
            with self.subTest(compressed=compressed), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                folder, manifest, _, _ = self.make_projection(root, compressed=compressed)
                del manifest["as_of"]
                (folder / "manifest.json").write_text(json.dumps(manifest))
                with self.assertRaisesRegex(RuntimeError, "Invalid fundamentals projection manifest"):
                    list(sync._reviewed_projection_paths(root))

    def test_raw_rejects_partial_transport_fields(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            folder, manifest, row, _ = self.make_projection(root, compressed=False)
            row["transport_file"] = row["file"] + ".gz"
            (folder / "manifest.json").write_text(json.dumps(manifest))
            with self.assertRaisesRegex(RuntimeError, "Unexpected transport"):
                list(sync._reviewed_projection_paths(root))


if __name__ == "__main__":
    unittest.main()
