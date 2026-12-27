from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
try:
    from materialize_ownership_d1 import materialize
    from ownership_store import export_snapshot, load_filing, open_store
    from stage_ownership_history_d1 import evidence_digest, stage
except ModuleNotFoundError as error:
    if error.name != "duckdb":
        raise
    raise unittest.SkipTest("DuckDB is required for historical ownership fixtures") from error


class HistorySidecarTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.period = date(2026, 3, 31)
        self.create_snapshot()

    def create_snapshot(self, *, extra_reporter=False):
        self.snapshot = self.root / ("expanded-snapshot" if extra_reporter else "snapshot")
        vintages = [
            ("2026-05-27", "2026-05-27T20:30:00.123456+00:00", "13F-HR", "0000000123", "000001", "64"),
            ("2026-08-05", "2026-08-05T13:02:00+00:00", "13F-HR/A", "0000000123", "000002", "72"),
        ]
        if extra_reporter:
            vintages.append(("2026-05-26", "2026-05-26T15:30:00+00:00", "13F-HR", "0000000124", "000001", "24"))
        filings = {}
        with open_store(":memory:") as db:
            for day, acceptance, form, cik, suffix, value in vintages:
                accession = cik + "-26-" + suffix
                document = {
                    "accession": accession, "form": form, "report_date": self.period.isoformat(),
                    "filing_date": day, "accepted_at": acceptance, "manager_cik": cik,
                    "manager_name": "History fixture", "amendment_type": "RESTATEMENT",
                    "source": f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession}.txt",
                    "holdings": [{"cusip": "49271V100", "class": "COM", "shares": value,
                                  "value_usd": "340", "share_type": "SH", "issuer": "KDP"}],
                }
                load_filing(db, document, sha256(accession.encode()).hexdigest())
                filings[accession] = {"family": "firm", "portfolio_date": self.period.isoformat(),
                                      "public_filing_date": day, "accepted_at": acceptance, "source": document["source"],
                                      "canonical_sha256": sha256(accession.encode()).hexdigest(),
                                      "source_sha256": "a" * 64, "shard_sha256": "b" * 64}
            db.execute("INSERT INTO entities VALUES ('cik:0001418135')")
            db.execute("""
                INSERT INTO issuer_observations VALUES
                    ('cusip:49271V100','cik:0001418135',DATE '2026-04-01','fixture','observed_mapping_only')
            """)
            export_snapshot(db, self.snapshot)
        self.source = sha256((self.snapshot / "manifest.json").read_bytes()).hexdigest()
        self.evidence = {
            "schema_version": 1, "snapshot_manifest_sha256": self.source, "base_manifest_sha256": None,
            "filing_evidence": filings, "unresolved_portfolio_dates": {},
            "unresolved_filing_chronology": {}, "unresolved_position_identity": {},
        }

    def receipt(self, name, evidence=None):
        encoded = json.dumps(self.evidence if evidence is None else evidence, sort_keys=True).encode()
        path = self.root / (name + ".json")
        path.write_bytes(encoded)
        return path, sha256(encoded).hexdigest()

    def disposition(self, audit_path, audit_pin, chain, view):
        audit = json.loads(audit_path.read_bytes())
        return {"schema_version": 1, "audit_sha256": audit_pin, "view": view,
                "archive_evidence_pins": [pin for _, pin in chain],
                "positions": [[row[0], row[7], row[8], "approved"] for row in audit["rows"]]}

    def history(self, folder, pin, output, *, view="knowledge_as_of", archive_evidence=None, lineage=()):
        if archive_evidence is None:
            archive_evidence = [self.receipt("archive")]
        path = folder / "audit.json"
        review = self.disposition(path, pin, archive_evidence, view)
        if lineage:
            review["lineage_positions"] = list(lineage)
        disposition = self.receipt("disposition", review)
        return stage(self.snapshot, path, pin, output, view=view, max_rows=1, max_chunk_bytes=80_000,
                     archive_evidence=archive_evidence, source_disposition=disposition)

    def create_stage(self, label, cutoff):
        output = self.root / label
        audit = materialize(self.snapshot, self.source, output, period=self.period,
                            release_date=cutoff, known_through=cutoff,
                            tickers=["KDP"], max_rows=10, max_chunk_bytes=80_000)
        return output, audit["audit_sha256"]

    def test_fund_predecessor_must_match_retained_filing_at_the_cutoff(self):
        original = "0000000123-26-000001"
        amendment = "0000000123-26-000002"
        other = "0000000123-26-000003"
        self.snapshot = self.root / "fund-snapshot"
        filings = {}
        with open_store(":memory:") as db:
            for accession, form, day, series, balance in (
                (original, "NPORT-P", "2026-05-27", "S000000123", "64"),
                (amendment, "NPORT-P/A", "2026-06-25", "S000000123", "72"),
                (other, "NPORT-P", "2026-05-26", "S000000124", None),
            ):
                accepted = day + "T19:02:00+00:00"
                source = f"https://www.sec.gov/Archives/edgar/data/123/{accession}.txt"
                digest = sha256(accession.encode()).hexdigest()
                load_filing(db, {
                    "accession": accession, "form": form, "report_date": self.period.isoformat(),
                    "filing_date": day, "accepted_at": accepted, "source": source,
                    "registrant_cik": "0000000123", "registrant_name": "Fixture registrant",
                    "series_id": series, "fund_name": "Fixture fund",
                    "holdings": [] if balance is None else [{
                        "cusip": "49271V100", "issuer": "KDP", "asset_category": "EC", "balance": balance,
                        "balance_units": "NS", "currency_code": "USD", "reported_value_usd": "340",
                    }],
                }, digest)
                filings[accession] = {"family": "fund", "form": form, "portfolio_date": self.period.isoformat(),
                                      "public_filing_date": day, "accepted_at": accepted, "source": source,
                                      "canonical_sha256": digest, "source_sha256": "a" * 64,
                                      "shard_sha256": "b" * 64}
            db.execute("INSERT INTO entities VALUES ('cik:0001418135')")
            db.execute("""
                INSERT INTO issuer_observations VALUES
                    ('cusip:49271V100','cik:0001418135',DATE '2026-04-01','fixture','observed_mapping_only')
            """)
            export_snapshot(db, self.snapshot)
        self.source = sha256((self.snapshot / "manifest.json").read_bytes()).hexdigest()
        self.evidence = {**self.evidence, "snapshot_manifest_sha256": self.source, "filing_evidence": filings}
        early, early_pin = self.create_stage("fund-early", date(2026, 5, 27))
        late, late_pin = self.create_stage("fund-late", date(2026, 6, 25))
        lineage = [["fund", original, 1, "approved"]]

        for label, predecessor, prior_changes in (
            ("another-series", other, {}),
            ("missing", "0000000123-26-000004", {}),
            ("self", amendment, {}),
            ("wrong-prior-time", original, {"accepted_at": "2026-05-27T19:03:00+00:00"}),
            ("wrong-prior-form", original, {"form": "NPORT-P/A"}),
        ):
            with self.subTest(label=label):
                records = {**filings, amendment: {**filings[amendment], "reported_predecessor_accession": predecessor},
                           original: {**filings[original], **prior_changes}}
                chain = [self.receipt(label, {**self.evidence, "filing_evidence": records})]
                blocked = self.root / label
                with self.assertRaisesRegex(ValueError, "reported N-PORT predecessor"):
                    self.history(late, late_pin, blocked, view="latest_restated", archive_evidence=chain, lineage=lineage)
                self.assertFalse(blocked.exists())

        filings[amendment]["reported_predecessor_accession"] = other
        self.assertEqual(self.history(early, early_pin, self.root / "as-of")["source_rows"], 1)
        filings[amendment]["reported_predecessor_accession"] = original
        self.assertEqual(self.history(late, late_pin, self.root / "latest", view="latest_restated",
                                      lineage=lineage)["source_rows"], 1)

    def test_disabled_replay_preserves_original_and_amended_dates(self):
        before, early = self.create_stage("before", date(2026, 5, 27))
        after, late = self.create_stage("after", date(2026, 8, 5))
        with sqlite3.connect(":memory:") as db:
            for schema in ("ownership_d1_pilot.sql", "ownership_d1_history.sql"):
                db.executescript((ROOT / "scripts" / schema).read_text())
            for folder, pin, view in [(before, early, "knowledge_as_of"), (after, late, "latest_restated")]:
                out = self.root / view
                lineage = [["firm", "0000000123-26-000001", 1, "approved"]] if folder == after else []
                receipt = self.history(folder, pin, out, view=view, lineage=lineage)
                self.assertFalse(receipt["enabled"])
                self.assertEqual(receipt["source_rows"], 1)
                self.assertEqual(receipt["archive_evidence_sha256"], evidence_digest(
                    [*receipt["archive_evidence_pins"], receipt["source_disposition_sha256"]]))
                self.assertEqual(receipt, self.history(folder, pin, out, view=view, lineage=lineage))
                for path in sorted(folder.glob("stage-*.sql")):
                    db.executescript(path.read_text())
                for path in sorted(out.glob("history-*.sql")):
                    db.executescript(path.read_text())
                    db.executescript(path.read_text())
                scope_rows = db.execute("""
                    SELECT lane,scope_type,scope_id,position_rows,scope_evidence_sha256
                    FROM ownership_history_scopes WHERE release_id=? ORDER BY lane,scope_type
                """, (receipt["release_id"],)).fetchall()
                expected = [("firm", "reporter", "cik:0000000123", 1),
                            ("firm", "security", "cusip:49271V100", 1),
                            ("fund", "security", "cusip:49271V100", 0)]
                self.assertEqual(scope_rows, [(*row, evidence_digest((receipt["metadata_sha256"], *row)))
                                              for row in expected])
            self.assertEqual(db.execute("SELECT SUM(enabled) FROM ownership_history_releases").fetchone(), (0,))
            rows = db.execute("""
                SELECT knowledge_date,initial_public_filing_date,last_position_update_filing_date,source_revision,accepted_at
                FROM ownership_history_source_dates ORDER BY knowledge_date
            """).fetchall()
            self.assertEqual(rows, [
                ("2026-05-27", "2026-05-27", None, "original", "2026-05-27T20:30:00.123456+00:00"),
                ("2026-08-05", "2026-05-27", "2026-08-05", "replace", "2026-08-05T13:02:00+00:00"),
            ])
            self.assertEqual(db.execute("SELECT COUNT(*) FROM ownership_releases WHERE status='active'").fetchone(),
                             (0,))

    def test_atomic_dated_transition_rejects_drift_and_overlap_and_preserves_current(self):
        folder, pin = self.create_stage("transition-source", date(2026, 8, 5))
        output = self.root / "transition"
        audit_path = folder / "audit.json"
        chain = [self.receipt("archive")]
        review = self.disposition(audit_path, pin, chain, "latest_restated")
        receipt = stage(self.snapshot, audit_path, pin, output, view="latest_restated",
                        max_rows=1, max_chunk_bytes=80_000, archive_evidence=chain,
                        source_disposition=self.receipt("disposition", review),
                        retain_active="sept-retained")
        key = receipt["release_id"]
        self.assertEqual(receipt["retained_active_release_id"], "sept-retained")
        commands = {}
        for operation in ("enable", "rollback"):
            name = f"transition-{operation}.sql"
            raw = (output / name).read_bytes()
            self.assertEqual(sha256(raw).hexdigest(), receipt["files"][name])
            commands[operation] = raw.decode()
        with sqlite3.connect(":memory:") as db:
            for schema in ("ownership_d1_pilot.sql", "ownership_d1_history.sql"):
                db.executescript((ROOT / "scripts" / schema).read_text())
            for path in [*sorted(folder.glob("stage-*.sql")), *sorted(output.glob("history-*.sql"))]:
                db.executescript(path.read_text())
            enable, rollback = commands["enable"], commands["rollback"]
            self.assertEqual(db.execute(enable).fetchall(), [])
            db.execute("INSERT INTO ownership_releases VALUES "
                       "('sept-retained','db','audit','2026-09-30','2026-12-27','active')")
            drifts = (
                "UPDATE ownership_positions SET shares='111' WHERE release_id=?",
                "UPDATE ownership_history_source_dates SET accepted_at='2026-08-06T12:00:00+00:00' WHERE release_id=?",
                "DELETE FROM ownership_history_source_dates WHERE release_id=?",
                "UPDATE ownership_history_scopes SET position_rows=2 WHERE release_id=? AND position_rows=1",
                "UPDATE ownership_history_releases SET cutoff_date='2026-08-06' WHERE release_id=?",
            )
            for sql in drifts:
                with self.subTest(sql=sql):
                    db.execute("SAVEPOINT drift")
                    db.execute(sql, [key])
                    self.assertEqual(db.execute(enable).fetchall(), [])
                    db.execute("ROLLBACK TO drift")
                    db.execute("RELEASE drift")
            db.execute("""INSERT INTO ownership_releases
                          SELECT 'other', source_database_sha256,audit_sha256,report_period,published_at,status
                          FROM ownership_releases WHERE release_id=?""", [key])
            db.execute("""INSERT INTO ownership_history_releases
                          SELECT 'other',view_name,cutoff_date,1,metadata_sha256,archive_evidence_sha256
                          FROM ownership_history_releases WHERE release_id=?""", [key])
            db.execute("""INSERT INTO ownership_history_scopes
                          SELECT 'other',lane,scope_type,scope_id,position_rows,scope_evidence_sha256
                          FROM ownership_history_scopes WHERE release_id=?""", [key])
            self.assertEqual(db.execute(enable).fetchall(), [])
            db.execute("UPDATE ownership_history_releases SET enabled=0 WHERE release_id='other'")
            self.assertEqual(db.execute(enable).fetchall(), [(key, 1)])
            self.assertEqual(db.execute(enable).fetchall(), [])
            self.assertEqual(db.execute(rollback).fetchall(), [(key, 0)])
            self.assertEqual(db.execute(rollback).fetchall(), [])
            self.assertEqual(db.execute("SELECT release_id FROM ownership_releases WHERE status='active'").fetchall(),
                             [("sept-retained",)])
            self.assertEqual(db.execute("SELECT COUNT(*) FROM ownership_positions WHERE release_id=?", [key]).fetchone(),
                             (1,))

    def test_unreviewed_or_unpinned_predecessor_keeps_derived_dates_unavailable(self):
        folder, pin = self.create_stage("restated", date(2026, 8, 5))
        original = "0000000123-26-000001"
        replacement = "0000000123-26-000002"
        approved = [["firm", original, 1, "approved"]]
        wrong_filing = {**self.evidence["filing_evidence"][original], "accepted_at": "2026-05-27T20:31:00+00:00"}
        wrong_archive = {**self.evidence, "filing_evidence": {**self.evidence["filing_evidence"], original: wrong_filing}}
        normal_chain = [self.receipt("normal-archive")]
        for name, lineage, chain in (
            ("missing", [], normal_chain),
            ("held", [["firm", original, 1, "held"]], normal_chain),
            ("wrong-ordinal", [["firm", original, 2, "approved"]], normal_chain),
            ("wrong-acceptance", approved, [self.receipt("mismatch", wrong_archive)]),
        ):
            with self.subTest(name=name), sqlite3.connect(":memory:") as db:
                output = self.root / name
                self.history(folder, pin, output, view="latest_restated", lineage=lineage, archive_evidence=chain)
                for schema in ("ownership_d1_pilot.sql", "ownership_d1_history.sql"):
                    db.executescript((ROOT / "scripts" / schema).read_text())
                for path in [*sorted(folder.glob("stage-*.sql")), *sorted(output.glob("history-*.sql"))]:
                    db.executescript(path.read_text())
                self.assertEqual(db.execute("""
                    SELECT accession, accepted_at, initial_public_filing_date, initial_public_filing_accession,
                           last_position_update_filing_date FROM ownership_history_source_dates
                """).fetchall(), [(replacement, "2026-08-05T13:02:00+00:00", None, None, None)])

    def test_stale_latest_and_mismatched_acceptance_leave_no_sidecar(self):
        early, pin = self.create_stage("early", date(2026, 5, 27))
        out = self.root / "sidecar"
        with self.assertRaisesRegex(ValueError, "latest complete knowledge day"):
            self.history(early, pin, out, view="latest_restated")
        audit = json.loads((early / "audit.json").read_bytes())
        key, = audit["accepted_at_epoch_us"]
        audit["accepted_at_epoch_us"][key] += 1
        changed = json.dumps(audit, sort_keys=True).encode()
        path = self.root / "changed.json"
        path.write_bytes(changed)
        chain = [self.receipt("archive")]
        pin = sha256(changed).hexdigest()
        disposition = self.receipt("changed-disposition", self.disposition(path, pin, chain, "knowledge_as_of"))
        with self.assertRaisesRegex(ValueError, "acceptance differs from original archive evidence"):
            stage(self.snapshot, path, pin, out, view="knowledge_as_of", max_rows=1, max_chunk_bytes=80_000,
                  archive_evidence=chain, source_disposition=disposition)
        self.assertFalse(out.exists())

    def test_source_holds_and_unreviewed_positions_block_before_staging(self):
        folder, pin = self.create_stage("review", date(2026, 8, 5))
        audit_path = folder / "audit.json"
        chain = [self.receipt("archive")]
        view = "latest_restated"
        approved = self.disposition(audit_path, pin, chain, view)
        lane, accession, ordinal, _ = approved["positions"][0]
        def row(status):
            return [lane, accession, ordinal, status]
        releases = [
            ("held", {"positions": [row("held")]}, "held source disposition"),
            ("missing", {"positions": []}, "unreviewed source positions"),
            ("duplicate", {"positions": [row("approved"), row("approved")]}, "unexpected or duplicate"),
            ("other-ordinal", {"positions": [[lane, accession, ordinal + 1, "approved"]]}, "unexpected or duplicate"),
            ("wrong-audit", {"audit_sha256": "a" * 64}, "does not match"),
            ("wrong-archive", {"archive_evidence_pins": ["a" * 64]}, "does not match"),
            ("wrong-view", {"view": "knowledge_as_of"}, "does not match"),
            ("source-only", {"positions": [row("source_witness")]}, "malformed source disposition"),
        ]
        for label, fields, message in releases:
            with self.subTest(label=label), self.assertRaisesRegex(ValueError, message):
                path = self.receipt(label, {**approved, **fields})
                stage(self.snapshot, audit_path, pin, self.root / "blocked", view=view, max_rows=1,
                      max_chunk_bytes=80_000, archive_evidence=chain, source_disposition=path)
        path, _ = self.receipt("valid-disposition", approved)
        with self.assertRaisesRegex(ValueError, "checksum differs"):
            stage(self.snapshot, audit_path, pin, self.root / "blocked", view=view, max_rows=1,
                  max_chunk_bytes=80_000, archive_evidence=chain, source_disposition=(path, "a" * 64))
        self.assertFalse((self.root / "blocked").exists())

    def test_sidecar_replay_rejects_drift_in_positions_evidence_and_release(self):
        folder, pin = self.create_stage("before", date(2026, 5, 27))
        output = self.root / "history"
        receipt = self.history(folder, pin, output)
        candidate = "".join(path.read_text() for path in sorted(output.glob("history-*.sql")))
        for change, preload in [
            ("UPDATE ownership_positions SET value_usd='341'", False),
            ("UPDATE ownership_positions SET source_url='other'", False),
            ("UPDATE ownership_releases SET audit_sha256='other'", False),
            ("UPDATE ownership_history_source_dates SET accepted_at='2026-05-27T20:31:00Z'", True),
            ("UPDATE ownership_history_releases SET cutoff_date='2026-05-28'", True),
            ("UPDATE ownership_history_releases SET archive_evidence_sha256='" + "d"*64 + "'", True),
            ("UPDATE ownership_history_releases SET enabled=1", True),
        ]:
            with self.subTest(change=change), sqlite3.connect(":memory:") as db:
                for schema in ("ownership_d1_pilot.sql", "ownership_d1_history.sql"):
                    db.executescript((ROOT / "scripts" / schema).read_text())
                for path in sorted(folder.glob("stage-*.sql")):
                    db.executescript(path.read_text())
                if preload:
                    db.executescript(candidate)
                db.execute(change)
                before = db.execute("SELECT * FROM ownership_history_source_dates").fetchall()
                with self.assertRaises(sqlite3.IntegrityError):
                    db.executescript(candidate)
                self.assertEqual(db.execute("SELECT * FROM ownership_history_source_dates").fetchall(), before)
                self.assertEqual(db.execute("SELECT release_id FROM ownership_releases").fetchone(),
                                 (receipt["release_id"],))

    def test_rehashed_audit_cannot_omit_an_eligible_reporter_or_substitute_its_name(self):
        self.create_snapshot(extra_reporter=True)
        for label, cutoff, view in (
            ("point", date(2026, 5, 27), "knowledge_as_of"),
            ("latest", date(2026, 8, 5), "latest_restated"),
        ):
            folder, _ = self.create_stage(label, cutoff)
            for mutation in ("omit", "name"):
                audit = json.loads((folder / "audit.json").read_bytes())
                self.assertEqual(audit["coverage"]["firm:KDP"], 2)
                if mutation == "omit":
                    removed = audit["rows"].pop()
                    del audit["filings"][removed[7]], audit["accepted_at_epoch_us"][removed[7]]
                    audit["coverage"]["firm:KDP"] = 1
                    audit["coverage_detail"]["firm:KDP"] = dict.fromkeys(
                        ("position_rows", "distinct_reporters", "distinct_filings"), 1)
                    outcomes = audit["scope_reconciliation"]["firm:KDP"]
                    outcomes["published"] -= 1
                    outcomes["normalized_rows"] -= 1
                else:
                    audit["rows"][0][3] = "Substituted reporter name"
                path = self.root / f"{label}-{mutation}.json"
                encoded = json.dumps(audit, sort_keys=True).encode()
                path.write_bytes(encoded)
                pin = sha256(encoded).hexdigest()
                chain = [self.receipt("archive")]
                disposition = self.receipt("changed-disposition", self.disposition(path, pin, chain, view))
                out = self.root / f"{label}-{mutation}"
                with self.subTest(view=view, mutation=mutation):
                    with self.assertRaisesRegex(ValueError, "complete pinned position selection"):
                        stage(self.snapshot, path, pin, out, view=view, max_rows=2, max_chunk_bytes=80_000,
                              archive_evidence=chain, source_disposition=disposition)
                    self.assertFalse(out.exists())

    def test_archive_holds_block_visible_cutoff_but_do_not_leak_later_events(self):
        early, early_pin = self.create_stage("early", date(2026, 5, 27))
        later, later_pin = self.create_stage("later", date(2026, 8, 5))
        amendment = {"portfolio_date": self.period.isoformat(), "public_filing_date": "2026-05-27",
                     "accepted_at": "2026-05-28T04:00:00Z"}
        receipt = self.receipt("held", {**self.evidence, "unresolved_position_identity": {"held": amendment}})
        allowed = self.history(early, early_pin, self.root / "allowed", archive_evidence=[receipt])
        self.assertEqual(allowed["archive_evidence_pins"], [receipt[1]])
        for view in ("knowledge_as_of", "latest_restated"):
            with self.subTest(view=view), self.assertRaisesRegex(ValueError, "archive hold blocks historical coverage"):
                self.history(later, later_pin, self.root / "blocked", view=view, archive_evidence=[receipt])
        self.assertFalse((self.root / "blocked").exists())
        self.history(later, later_pin, self.root / "other-period", view="latest_restated",
                     archive_evidence=[self.receipt("other", {**self.evidence, "unresolved_filing_chronology": {
                         "held": {**amendment, "portfolio_date": "2025-12-31"},
                     }})])

    def test_parent_receipts_pins_and_exact_filing_provenance_are_required(self):
        folder, pin = self.create_stage("positions", date(2026, 5, 27))
        base = {**self.evidence, "snapshot_manifest_sha256": "1" * 64}
        tip = {**self.evidence, "base_manifest_sha256": "1" * 64, "filing_evidence": {}}
        first, parent = self.receipt("tip", tip), self.receipt("parent", base)
        result = self.history(folder, pin, self.root / "full-chain", archive_evidence=[first, parent])
        self.assertEqual(result["archive_evidence_pins"], [first[1], parent[1]])
        blocked = self.root / "blocked"
        for chain, message in [
            ([], "complete pinned archive evidence"),
            ([first], "complete pinned archive evidence"),
            ([first, self.receipt("unknown", {**base, "unresolved_portfolio_dates": {"held": "unknown"}})],
             "no verified portfolio date"),
            ([first, self.receipt("undated", {**base, "unresolved_filing_chronology": {
                "held": {"portfolio_date": self.period.isoformat(), "public_filing_date": None, "accepted_at": None},
            }})], "archive hold blocks historical coverage"),
            ([(first[0], "f"*64), parent], "checksum differs"),
            ([parent], "does not match the snapshot chain"),
            ([first, self.receipt("no-filings", {**base, "filing_evidence": {}})],
             "lacks matching original archive evidence"),
        ]:
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                self.history(folder, pin, blocked, archive_evidence=chain)
        self.assertFalse(blocked.exists())

    def test_receipt_replay_cannot_replace_immutable_evidence_for_a_prior_filing(self):
        folder, pin = self.create_stage("receipt-replay", date(2026, 8, 5))
        original = "0000000123-26-000001"
        baseline = self.evidence["filing_evidence"]
        base = {**self.evidence, "snapshot_manifest_sha256": "1" * 64}
        tip = {**self.evidence, "base_manifest_sha256": "1" * 64}
        approved = [["firm", original, 1, "approved"]]
        for label, fields in (
            ("raw", {"source_sha256": "c" * 64}),
            ("shard", {"shard_sha256": "c" * 64}),
            ("canonical", {"canonical_sha256": "c" * 64}),
            ("predecessor", {"reported_predecessor_accession": "0000000123-26-000005"}),
            ("publication", {"public_filing_date": "2026-05-26"}),
            ("acceptance", {"accepted_at": "2026-05-27T20:30:00.123457+00:00"}),
        ):
            altered = {**baseline, original: {**baseline[original], **fields}}
            for side in ("tip", "base"):
                with self.subTest(label=label, side=side):
                    chain = [self.receipt("tip", {**tip, "filing_evidence": altered if side == "tip" else baseline}),
                             self.receipt("base", {**base, "filing_evidence": altered if side == "base" else baseline})]
                    blocked = self.root / f"blocked-{label}-{side}"
                    with self.assertRaisesRegex(ValueError, "conflicting immutable archive evidence"):
                        self.history(folder, pin, blocked, view="latest_restated", archive_evidence=chain, lineage=approved)
                    self.assertFalse(blocked.exists())

        replay = {**baseline, original: {**baseline[original], "accepted_at": "2026-05-27T16:30:00.123456-04:00",
                                        "reported_predecessor_accession": None}}
        chain = [self.receipt("tip", tip), self.receipt("base", {**base, "filing_evidence": replay})]
        staged = self.history(folder, pin, self.root / "identical-replay", view="latest_restated",
                              archive_evidence=chain, lineage=approved)
        self.assertEqual(staged["source_rows"], 1)


if __name__ == "__main__":
    unittest.main()
