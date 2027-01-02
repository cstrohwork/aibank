from contextlib import closing
import gzip
from hashlib import sha256
from http.client import HTTPConnection
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from unittest import TestCase

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from read_ownership_sqlite import SQLiteOwnership, read_sqlite_page
from serve_ownership_shadow import make_server
from stage_ownership_sqlite_disclosure import row_digest, stage_disclosure
from switch_ownership_checkpoint import disclosure_verification, switch_checkpoint


class SQLiteDisclosureStageTests(TestCase):
    accession = "0000000799-26-000789"
    period = "2026-09-30"

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.archive = self.root / "archive"
        self.archive.mkdir()
        self.evidence = self.root / "disclosure.json"
        self.review = self.root / "independent-review.json"
        self.review.write_text('{"review":"test receipt"}')
        self.target = self.root / "reviewed-disclosure.sqlite"

    def fixture(self, domain):
        reporter = "series:S000000123" if domain == "fund" else "cik:0000000123"
        review_id = domain + "-review-" + "a" * 64
        source = self.root / (domain + ".sqlite")
        url = f"https://www.sec.gov/Archives/edgar/data/123/{self.accession}.txt"
        rows = [
            ("cusip:49271V100", "Issuer", reporter, "Reporter", "15.000", "100.25",
             self.accession, ordinal, "2026-10-29", url, self.period)
            for ordinal in (1, 2)
        ]
        with closing(sqlite3.connect(source)) as db, db:
            db.executescript("""
                CREATE TABLE generation(domain TEXT, tag TEXT, period TEXT, source_sha256 TEXT, review_id TEXT);
                CREATE TABLE positions(security_id TEXT, issuer_name TEXT, reporter_id TEXT, reporter_name TEXT,
                    shares TEXT, value_usd TEXT, accession TEXT, source_row INTEGER,
                    filing_date TEXT, source_url TEXT, report_period TEXT);
                CREATE UNIQUE INDEX source_key ON positions(accession,source_row);
                CREATE INDEX by_security ON positions(security_id,reporter_id,accession,source_row);
                CREATE INDEX by_reporter ON positions(reporter_id,security_id,accession,source_row);
            """)
            db.execute("INSERT INTO generation VALUES(?,?,?,?,?)", (domain, "market", self.period, "b"*64, review_id))
            db.executemany("INSERT INTO positions VALUES(?,?,?,?,?,?,?,?,?,?,?)", rows)
        pin = sha256(source.read_bytes()).hexdigest()
        holding = {"cusip": "49271V100", "issuer": "Issuer"}
        if domain == "fund":
            holding.update(balance="15.00", reported_value_usd="100.250", currency_code="CAD")
        else:
            holding.update(shares="15.00", value_usd="100.250")
        document = {
            "accession": self.accession, "report_date": self.period, "source": url, "filing_date": "2026-10-29",
            "form": "NPORT-P" if domain == "fund" else "13F-HR",
            "holdings": [holding, holding], "accepted_at": None,
        }
        if domain == "fund":
            document.update(registrant_cik="0000000123", series_id="S000000123", fund_id="S000000123",
                            identity_basis="sec_series_id")
        else:
            document["manager_cik"] = "0000000123"
        raw = gzip.compress(json.dumps(document).encode(), mtime=0)
        (self.archive / (self.accession + ".json.gz")).write_bytes(raw)
        record = {"accession": self.accession, "source_row": 1, "position_sha256": row_digest(rows[0]),
                  "normalized_archive_sha256": sha256(raw).hexdigest(), "raw_filing_sha256": "c"*64,
                  "first_public_filed_on": "2026-10-16", "latest_public_update_on": "2026-10-29",
                  "sec_accepted_at": "2026-10-28T20:24:20-04:00"}
        if domain == "fund":
            record["native_currency"] = "CAD"
        ledger = {"schema_version": 1, "domain": domain, "source_sha256": pin, "source_review_id": review_id,
                  "review_evidence_sha256": sha256(self.review.read_bytes()).hexdigest(),
                  "as_of": "2026-11-02", "rows": [record]}
        return source, pin, ledger, reporter

    def stage(self, source, pin, ledger, domain, *, raw_archive_root=None):
        data = json.dumps(ledger).encode()
        self.evidence.write_bytes(data)
        return stage_disclosure(source, self.target, self.archive, self.evidence,
                                sha256(data).hexdigest(), self.review, domain, pin,
                                raw_archive_root=raw_archive_root)

    def raw_fixture(self, domain):
        source, pin, ledger, _ = self.fixture(domain)
        root = self.root / (domain + "-raw")
        member = root / "2026" / "0000000123" / (self.accession + ".txt.gz")
        member.parent.mkdir(parents=True)
        if domain == "fund":
            form = "NPORT-P"
            raw_holding = (
                "<invstOrSec><curCd>CAD</curCd><cusip>49271V100</cusip><assetCat>EC</assetCat>"
                "<units>NS</units><balance>15.00</balance><valUSD>100.25</valUSD></invstOrSec>"
            )
            xml = f"""<edgarSubmission xmlns="http://www.sec.gov/edgar/nport">
  <headerData><submissionType>{form}</submissionType></headerData>
  <formData><genInfo><regCik>0000000123</regCik><repPdDate>{self.period}</repPdDate>
    <seriesId>S000000123</seriesId>
  </genInfo><invstOrSecs>{raw_holding * 2}</invstOrSecs></formData>
</edgarSubmission>"""
        else:
            form = "13F-HR"
            xml = f"""<edgarSubmission xmlns="http://www.sec.gov/edgar/thirteenffiler">
  <headerData><submissionType>{form}</submissionType>
    <filerInfo><filer><credentials><cik>0000000123</cik></credentials></filer></filerInfo>
  </headerData>
  <formData><coverPage><reportCalendarOrQuarter>09-30-2026</reportCalendarOrQuarter></coverPage></formData>
</edgarSubmission>"""
        raw = f"""<SEC-DOCUMENT>{self.accession}.txt
<SEC-HEADER>{self.accession}.hdr.sgml
<ACCEPTANCE-DATETIME>20261028202420
ACCESSION NUMBER: {self.accession}
CONFORMED SUBMISSION TYPE: {form}
PUBLIC DOCUMENT COUNT: 1
FILED AS OF DATE: 20261029
    CENTRAL INDEX KEY: 0000000123
</SEC-HEADER>
<DOCUMENT>
<TYPE>{form}
<TEXT>
<XML>
{xml}
</XML>
</TEXT>
</DOCUMENT>
</SEC-DOCUMENT>
""".encode()
        member.write_bytes(gzip.compress(raw, mtime=0))
        first, = ledger["rows"]
        first.update(raw_filing_sha256=sha256(raw).hexdigest(),
                     first_public_filed_on="2026-10-16", latest_public_update_on="2026-10-16")
        with closing(sqlite3.connect(source)) as db:
            row = db.execute("SELECT * FROM positions WHERE source_row=2").fetchone()
        ledger["rows"].append(dict(first, source_row=2, position_sha256=row_digest(row),
                                   first_public_filed_on="2026-10-29", latest_public_update_on="2026-10-29"))
        return source, pin, ledger, root, member, raw

    def test_cached_sec_verification_matches_both_domains_and_every_retained_clock(self):
        for domain in ("fund", "firm"):
            with self.subTest(domain=domain):
                self.target = self.root / (domain + "-strict.sqlite")
                source, pin, ledger, root, _, _ = self.raw_fixture(domain)
                result = self.stage(source, pin, ledger, domain, raw_archive_root=root)
                self.assertTrue(result["raw_archive_verified"])
                self.assertFalse(result["position_lineage_verified"])
                self.assertEqual((result["positions"], result["disclosure_rows"]), (2, 2))
                with closing(sqlite3.connect(self.target)) as db:
                    rows = db.execute("""SELECT first_public_filed_on, latest_public_update_on, sec_accepted_at
                                         FROM position_disclosure ORDER BY source_row""").fetchall()
                    proof = db.execute("""SELECT raw_archive_verified, position_lineage_verified
                                          FROM disclosure_stage""").fetchone()
                self.assertEqual(proof, (1, 0))
                self.assertEqual(rows, [("2026-10-16", "2026-10-16", "2026-10-29T00:24:20Z"),
                                        ("2026-10-29", "2026-10-29", "2026-10-29T00:24:20Z")])
                self.assertEqual(sha256(source.read_bytes()).hexdigest(), pin)
                active = self.root / (domain + "-active")
                active.symlink_to(source)
                with self.assertRaisesRegex(ValueError, "unverified position lineage"):
                    switch_checkpoint(active, self.target, pin, result["sha256"], sqlite_domain=domain)
                self.assertEqual(active.readlink(), source)

    def test_cached_sec_verification_requires_every_row_and_all_disclosure_clocks(self):
        source, pin, ledger, root, _, _ = self.raw_fixture("fund")
        first, second = ledger["rows"]
        cases = (
            ([first], "every retained position"),
            ([first, dict(second, latest_public_update_on=None)], "complete disclosure clocks"),
            ([first, dict(second, latest_public_update_on="2026-11-01")], "later than its effective SEC filing"),
            ([first, dict(second, first_public_filed_on="2026-10-30", latest_public_update_on="2026-10-30")],
             "later than its effective SEC filing"),
            ([first, dict(second, sec_accepted_at="2026-10-28T20:25:20-04:00")], "differs from the SEC submission"),
            ([dict(first, raw_filing_sha256="0" * 64), second], "raw submission checksum differs"),
        )
        for rows, reason in cases:
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                self.stage(source, pin, dict(ledger, rows=rows), "fund", raw_archive_root=root)
            self.assertFalse(self.target.exists())

    def test_cached_sec_verification_rejects_conflicting_raw_metadata_even_when_repinned(self):
        source, pin, ledger, root, member, raw = self.raw_fixture("fund")
        cases = (
            (raw.replace(b"S000000123", b"S000000456"), "SEC series"),
            (raw.replace(b"<ACCEPTANCE-DATETIME>", b"<ACCEPTANCE-DATETIME>20261028202420\n<ACCEPTANCE-DATETIME>"),
             "one acceptance timestamp"),
            (raw.replace(b"<repPdDate>2026-09-30", b"<repPdDate>2026-06-30"), "reporting period differs"),
            (raw.replace(b"FILED AS OF DATE: 20261029", b"FILED AS OF DATE: 20261030"), "header metadata differs"),
            (raw + b"unexpected trailing text", "submission envelope"),
            (raw.replace(b"<curCd>CAD</curCd>", b"<curCd>ZZZ</curCd>", 1), "native currency differs"),
            (raw.replace(b"<balance>15.00</balance>", b"<balance>16.00</balance>", 1), "native currency differs"),
        )
        for original, reason in cases:
            with self.subTest(reason=reason):
                member.write_bytes(gzip.compress(original, mtime=0))
                rows = [dict(entry, raw_filing_sha256=sha256(original).hexdigest()) for entry in ledger["rows"]]
                with self.assertRaisesRegex(ValueError, reason):
                    self.stage(source, pin, dict(ledger, rows=rows), "fund", raw_archive_root=root)
                self.assertFalse(self.target.exists())

    def test_13f_claimed_cik_must_be_the_unique_reporting_filer(self):
        source, pin, ledger, root, member, raw = self.raw_fixture("firm")
        cik = b"<cik>0000000123</cik>"
        cases = (
            raw.replace(cik, b"<cik>0000000456</cik>").replace(
                b"</coverPage>", b"<otherManagers><cik>0000000123</cik></otherManagers></coverPage>"
            ),
            raw.replace(cik, cik + cik),
        )
        for changed in cases:
            with self.subTest(raw_sha=sha256(changed).hexdigest()):
                member.write_bytes(gzip.compress(changed, mtime=0))
                rows = [dict(entry, raw_filing_sha256=sha256(changed).hexdigest()) for entry in ledger["rows"]]
                with self.assertRaisesRegex(ValueError, "13F reporting filer credentials differ"):
                    self.stage(source, pin, dict(ledger, rows=rows), "firm", raw_archive_root=root)
                self.assertFalse(self.target.exists())

    def test_fund_disclosure_is_an_immutable_successor_with_real_reader_inverse(self):
        source, pin, ledger, reporter = self.fixture("fund")
        result = self.stage(source, pin, ledger, "fund")
        self.assertEqual(result["positions"], 2)
        self.assertEqual(result["disclosure_rows"], 1)
        self.assertEqual(self.target.stat().st_nlink, 1)
        self.assertEqual(sha256(source.read_bytes()).hexdigest(), pin)
        self.assertNotEqual(result["generation"], ledger["source_review_id"])
        active = self.root / "active"
        active.symlink_to(source)
        reader = SQLiteOwnership(active, "fund", {pin, result["sha256"]})
        self.assertEqual(reader.readiness()[2], 2)
        with self.assertRaisesRegex(ValueError, "unverified position lineage"):
            switch_checkpoint(active, self.target, pin, result["sha256"], sqlite_domain="fund")
        self.assertEqual(active.readlink(), source)
        # Simulate a pointer written by an earlier version without the gate.
        active.unlink()
        active.symlink_to(self.target)
        self.assertEqual(reader.readiness(), (result["sha256"], ("fund", result["generation"], self.period), 2))
        with reader.open() as (db, digest, _):
            issuer, cursor = read_sqlite_page(db, "fund", ("security_id", "cusip:49271V100"), self.period, 10, digest)
            positions, _ = read_sqlite_page(db, "fund", ("reporter_id", reporter), self.period, 10, digest)
        self.assertEqual(issuer, positions)
        self.assertIsNone(cursor)
        self.assertIsNone(positions[0]["native_currency"])
        self.assertIsNone(positions[0]["sec_accepted_at"])
        self.assertEqual(positions[0]["filing_date"], "2026-10-29")
        for position in positions:
            self.assertIsNone(position["position_first_public_filed_on"])
            self.assertIsNone(position["position_latest_public_update_on"])
        self.assertIsNone(positions[1]["native_currency"])
        switch_checkpoint(active, source, result["sha256"], pin, sqlite_domain="fund")
        self.assertEqual(reader.readiness()[0], pin)
        with reader.open() as (db, digest, _):
            inverse, _ = read_sqlite_page(db, "fund", ("reporter_id", reporter), self.period, 10, digest)
        self.assertTrue(all(row["position_first_public_filed_on"] is None for row in inverse))

    def test_switch_and_reader_allow_fully_verified_receipt(self):
        source, pin, ledger, root, _, _ = self.raw_fixture("fund")
        self.stage(source, pin, ledger, "fund", raw_archive_root=root)
        # This fixture represents a separate release review of the entire lineage.
        with closing(sqlite3.connect(self.target)) as db, db:
            db.execute("UPDATE disclosure_stage SET position_lineage_verified=1")
        approved = sha256(self.target.read_bytes()).hexdigest()
        active = self.root / "active"
        active.symlink_to(source)
        reader = SQLiteOwnership(active, "fund", {pin, approved})
        switch_checkpoint(active, self.target, pin, approved, sqlite_domain="fund")
        with reader.open() as (db, digest, _):
            positions, _ = read_sqlite_page(db, "fund", ("security_id", "cusip:49271V100"), self.period, 10, digest)
        self.assertEqual([row["position_first_public_filed_on"] for row in positions], ["2026-10-16", "2026-10-29"])
        self.assertEqual([row["position_latest_public_update_on"] for row in positions], ["2026-10-16", "2026-10-29"])
        self.assertTrue(all(row["sec_accepted_at"] == "2026-10-29T00:24:20Z" for row in positions))
        self.assertEqual([row["native_currency"] for row in positions], ["CAD", "CAD"])
        switch_checkpoint(active, source, approved, pin, sqlite_domain="fund")
        self.assertEqual(reader.readiness()[0], pin)

    def test_raw_receipt_requires_complete_keys_and_generation_binding(self):
        source, pin, ledger, root, _, _ = self.raw_fixture("fund")
        active = self.root / "active"
        active.symlink_to(source)
        cases = (
            ("DELETE FROM position_disclosure", "source keys"),
            ("UPDATE position_disclosure SET source_row=3 WHERE source_row=2", "source keys"),
            ("UPDATE disclosure_stage SET review_evidence_sha256=parent_sha256", "checkpoint generation"),
            ("UPDATE disclosure_stage SET as_of='invalid'", "canonical calendar dates"),
            ("ALTER TABLE position_disclosure DROP COLUMN raw_filing_sha256", "position disclosure schema"),
            ("UPDATE position_disclosure SET first_public_filed_on=NULL, latest_public_update_on=NULL,"
             " sec_accepted_at=NULL", "canonical SEC acceptance"),
            ("UPDATE position_disclosure SET raw_filing_sha256='bad'", "provenance must use SHA-256"),
            ("UPDATE position_disclosure SET latest_public_update_on='2026-10-30'", "outside the verified filing period"),
            ("UPDATE position_disclosure SET native_currency_raw_verified=0", "inconsistent native currency"),
        )
        for idx, (sql, reason) in enumerate(cases):
            with self.subTest(case=idx):
                self.target = self.root / f"raw-{idx}.sqlite"
                self.stage(source, pin, ledger, "fund", raw_archive_root=root)
                with closing(sqlite3.connect(self.target)) as db, db:
                    db.execute("UPDATE disclosure_stage SET position_lineage_verified=1")
                    db.execute(sql)
                self.assert_checkpoint_denied(active, source, pin, "fund", "series:S000000123", reason)

    def test_raw_receipt_requires_same_accession_metadata_in_both_domains(self):
        cases = (
            ("UPDATE position_disclosure SET raw_filing_sha256 = ? WHERE source_row=2", "0" * 64),
            ("UPDATE position_disclosure SET normalized_archive_sha256 = ? WHERE source_row=2", "1" * 64),
            ("UPDATE position_disclosure SET sec_accepted_at = ? WHERE source_row=2", "2026-10-29T00:24:21Z"),
            ("UPDATE positions SET filing_date = ? WHERE source_row=2", "2026-10-30"),
            ("UPDATE positions SET report_period = ? WHERE source_row=2", "2026-08-31"),
            ("UPDATE positions SET source_url = ? WHERE source_row=2", "https://www.sec.gov/different"),
        )
        for domain, reporter, other_reporter in (
            ("fund", "series:S000000123", "series:S000000999"),
            ("firm", "cik:0000000123", "cik:0000000999"),
        ):
            source, pin, ledger, root, _, _ = self.raw_fixture(domain)
            active = self.root / (domain + "-active")
            active.symlink_to(source)
            for idx, (sql, value) in enumerate((*cases, (
                "UPDATE positions SET reporter_id = ? WHERE source_row=2", other_reporter,
            ))):
                with self.subTest(domain=domain, sql=sql):
                    self.target = self.root / f"{domain}-mixed-source-{idx}.sqlite"
                    self.stage(source, pin, ledger, domain, raw_archive_root=root)
                    with closing(sqlite3.connect(self.target)) as db, db:
                        db.execute("UPDATE disclosure_stage SET position_lineage_verified=1")
                        db.execute(sql, (value,))
                    self.assert_checkpoint_denied(active, source, pin, domain, reporter, "accession metadata")

    def assert_checkpoint_denied(self, active, source, pin, domain, reporter, reason):
        candidate = sha256(self.target.read_bytes()).hexdigest()
        with self.assertRaisesRegex(ValueError, reason):
            switch_checkpoint(active, self.target, pin, candidate, sqlite_domain=domain)
        self.assertEqual(active.resolve(), source)
        active.unlink()
        active.symlink_to(self.target)
        with self.assertRaisesRegex(OSError, "checkpoint unavailable"):
            SQLiteOwnership(active, domain, {candidate}).readiness()
        with make_server(active, {candidate}, sqlite_domain=domain) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                for suffix in ("", ".csv"):
                    for scope in ("cusip=49271V100", "reporter=" + reporter):
                        with closing(HTTPConnection("127.0.0.1", server.server_port, timeout=3)) as client:
                            client.request("GET", f"/ownership/v1/positions{suffix}?lane={domain}&"
                                           f"period=2026-09-30&{scope}")
                            response = client.getresponse()
                            self.assertEqual(response.status, 503)
                            response.read()
            finally:
                server.shutdown()
                thread.join()
        switch_checkpoint(active, source, candidate, pin, sqlite_domain=domain)
        self.assertEqual(active.resolve(), source)
        self.assertEqual(sha256(source.read_bytes()).hexdigest(), pin)

    def test_receipt_stripped_successor_requires_exact_legacy_rollback_approval(self):
        source, pin, ledger, _ = self.fixture("fund")
        self.stage(source, pin, ledger, "fund")
        with closing(sqlite3.connect(self.target)) as db, db:
            db.execute("DROP TABLE disclosure_stage")
        legacy_pin = sha256(self.target.read_bytes()).hexdigest()
        active = self.root / "active"
        active.symlink_to(self.target)
        switch_checkpoint(active, source, legacy_pin, pin, sqlite_domain="fund")

        with self.assertRaisesRegex(ValueError, "unverified position lineage"):
            switch_checkpoint(active, self.target, pin, legacy_pin, sqlite_domain="fund")
        with self.assertRaisesRegex(ValueError, "exact SQLite destination digest"):
            switch_checkpoint(active, self.target, pin, legacy_pin, sqlite_domain="fund",
                              legacy_disclosure_sha256=pin)
        self.assertEqual(active.resolve(), source)
        switch_checkpoint(active, self.target, pin, legacy_pin, sqlite_domain="fund",
                          legacy_disclosure_sha256=legacy_pin)
        self.assertEqual(active.resolve(), self.target)

    def test_malformed_legacy_receipt_is_denied_even_with_approval(self):
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute("CREATE TABLE disclosure_stage(other TEXT)")
            for legacy_approved in (False, True):
                self.assertEqual(disclosure_verification(db, legacy_approved=legacy_approved), (False, False))
            db.execute("CREATE TABLE position_disclosure(source_row INTEGER)")
            self.assertEqual(disclosure_verification(db, legacy_approved=True), (False, False))
            db.execute("DROP TABLE disclosure_stage")
            db.execute("""CREATE TABLE disclosure_stage(
                raw_archive_verified INTEGER NOT NULL, position_lineage_verified INTEGER NOT NULL
            )""")
            db.execute("INSERT INTO disclosure_stage VALUES (1, 1)")
            self.assertEqual(disclosure_verification(db, legacy_approved=True), (False, False))

    def test_original_legacy_receipt_requires_approval_and_one_row(self):
        source, pin, ledger, _ = self.fixture("fund")
        self.stage(source, pin, ledger, "fund")
        with closing(sqlite3.connect(self.target)) as db:
            db.execute("ALTER TABLE disclosure_stage DROP COLUMN raw_archive_verified")
            db.execute("ALTER TABLE disclosure_stage DROP COLUMN position_lineage_verified")
            self.assertEqual(disclosure_verification(db), (False, False))
            self.assertEqual(disclosure_verification(db, legacy_approved=True), (False, True))
            db.execute("INSERT INTO disclosure_stage SELECT * FROM disclosure_stage")
            self.assertEqual(disclosure_verification(db, legacy_approved=True), (False, False))

    def test_fund_disclosure_runs_without_site_packages(self):
        run = subprocess.run(
            [sys.executable, "-E", "-S", "-m", "unittest",
             "test_stage_ownership_sqlite_disclosure.SQLiteDisclosureStageTests."
             "test_fund_disclosure_is_an_immutable_successor_with_real_reader_inverse"],
            cwd=Path(__file__).resolve().parent,
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)

    def test_stale_or_conflicting_evidence_leaves_no_successor(self):
        source, pin, ledger, _ = self.fixture("fund")
        entry, = ledger["rows"]
        cases = (
            (dict(ledger, domain="firm"), "different domain"),
            (dict(ledger, source_sha256="e"*64), "different domain"),
            (dict(ledger, review_evidence_sha256="e"*64), "review receipt differs"),
            (dict(ledger, source_review_id="fund-review-" + "e"*64), "reviewed generation"),
            (dict(ledger, rows=[dict(entry, source_row=2)]), "retained physical source row"),
            (dict(ledger, rows=[dict(entry, normalized_archive_sha256="e"*64)]), "retained physical source row"),
            (dict(ledger, rows=[dict(entry, latest_public_update_on="2026-10-15")]), "chronology"),
            (dict(ledger, rows=[dict(entry, sec_accepted_at="2026-10-29T00:24:20")]), "explicit time zone"),
            (dict(ledger, rows=[dict(entry, native_currency="USD")]), "native currency"),
            (dict(ledger, rows=[entry, entry]), "repeated position"),
        )
        for evidence, reason in cases:
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                self.stage(source, pin, evidence, "fund")
            self.assertFalse(self.target.exists())
        self.assertEqual(sha256(source.read_bytes()).hexdigest(), pin)

    def test_firm_has_separate_domain_and_does_not_accept_fund_currency(self):
        source, pin, ledger, _ = self.fixture("firm")
        entry, = ledger["rows"]
        with self.assertRaisesRegex(ValueError, "native currency"):
            self.stage(source, pin, dict(ledger, rows=[dict(entry, native_currency="CAD")]), "firm")
        self.assertFalse(self.target.exists())
        result = self.stage(source, pin, ledger, "firm")
        self.assertEqual(result["domain"], "firm")
        self.assertEqual(result["disclosure_rows"], 1)


    def test_wrong_legal_reporter_fails_even_with_recomputed_physical_pins(self):
        for domain, wrong in (("fund", "series:S000000799"), ("firm", "cik:0000000799")):
            with self.subTest(domain=domain):
                source, _, ledger, _ = self.fixture(domain)
                with closing(sqlite3.connect(source)) as db, db:
                    db.execute("UPDATE positions SET reporter_id=?", (wrong,))
                    wrong_row = db.execute("SELECT * FROM positions WHERE source_row=1").fetchone()
                pin = sha256(source.read_bytes()).hexdigest()
                ledger["source_sha256"] = pin
                ledger["rows"][0]["position_sha256"] = row_digest(wrong_row)
                with self.assertRaisesRegex(ValueError, "legal reporter"):
                    self.stage(source, pin, ledger, domain)
                self.assertFalse(self.target.exists())
