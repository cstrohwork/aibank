from datetime import date
from decimal import Decimal
import gzip
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
import tarfile
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
try:
    import duckdb
    from materialize_ownership_archive_delta import exact_positions, snapshot_acceptance_coverage, stage
    from verify_ownership_snapshot import open_snapshot_reader
except ModuleNotFoundError as exc:
    if exc.name != "duckdb":
        raise
    raise unittest.SkipTest("DuckDB is required for the ownership archive loader") from exc


PORTFOLIO = "2026-03-31"
ACCESSION = "0000000123-26-000001"
CUSIP = "49271V100"
SOURCE = f"https://www.sec.gov/Archives/edgar/data/123/{ACCESSION}.txt"


def submission(form, xml, accession=ACCESSION):
    return (
        f"<ACCEPTANCE-DATETIME>20260527182519\nACCESSION NUMBER:\t{accession}\n"
        f"CONFORMED SUBMISSION TYPE:\t{form}\nCONFORMED PERIOD OF REPORT:\t20260331\n"
        f"FILED AS OF DATE:\t20260528\n<DOCUMENT>\n<TYPE>{form}\n<XML>{xml}</XML>\n</DOCUMENT>"
    ).encode()


def write_archive(root, raw, accession=ACCESSION):
    data = gzip.compress(raw, mtime=0)
    name = f"history/raw/{accession}.txt.gz"
    shard = root / "source.tar"
    with tarfile.open(shard, "w") as archive:
        member = tarfile.TarInfo(name)
        member.size = len(data)
        archive.addfile(member, BytesIO(data))
    pin = sha256(shard.read_bytes()).hexdigest()
    record = {"accession": accession, "cik": "0000000123", "name": "Test Advisor",
              "form": "13F-HR", "filing_date": "2026-05-27", "source": SOURCE.replace(ACCESSION, accession),
              "raw_file": name, "raw_bytes": len(raw), "archive_bytes": len(data),
              "status": "archived", "sha256": sha256(raw).hexdigest(),
              "release_asset_sha256": pin}
    return {accession: record}, {pin: shard}


class ArchiveDeltaMaterializationTests(unittest.TestCase):
    def test_fund_amounts_use_source_decimal_and_guard_line_alignment(self):
        exact = "681200617.72000001"
        raw = submission(
            "NPORT-P",
            f"<edgarSubmission><invstOrSec><cusip>{CUSIP}</cusip><balance>32.5</balance>"
            f"<units>NS</units><valUSD>{exact}</valUSD></invstOrSec></edgarSubmission>",
        )
        row = {"cusip": CUSIP, "balance": "32.5", "balance_units": "NS",
               "reported_value_usd": float(exact)}
        filing = {"form": "NPORT-P", "holdings": [row]}
        self.assertEqual(exact_positions(raw, filing, "fund"), (1, Decimal(exact), [1]))
        self.assertEqual(row["reported_value_usd"], exact)
        row["balance"] = "33"
        with self.assertRaisesRegex(ValueError, "quantity at ordinal 1"):
            exact_positions(raw, filing, "fund")

    def test_distinct_public_acceptance_dates_survive_snapshot_and_replay(self):
        cover = '<edgarSubmission><reportCalendarOrQuarter>03-31-2026</reportCalendarOrQuarter><filingManager><name>Test Advisor</name></filingManager></edgarSubmission>'
        table = f"""<DOCUMENT>
<TYPE>INFORMATION TABLE
<XML><informationTable><infoTable><nameOfIssuer>Example</nameOfIssuer><titleOfClass>COM</titleOfClass>
<cusip>{CUSIP}</cusip><value>383</value><shrsOrPrnAmt><sshPrnamt>7</sshPrnamt>
<sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt></infoTable></informationTable></XML>
</DOCUMENT>"""
        raw = submission("13F-HR", cover) + b"\n" + table.encode()
        with TemporaryDirectory() as path:
            root = Path(path)
            after, shards = write_archive(root, raw)
            first, second = root / "first", root / "second"
            receipt = stage({}, after, shards, "2025-12-31", {PORTFOLIO}, first)
            pin = receipt["snapshot_manifest_sha256"]
            self.assertEqual(receipt["inserted_by_family"], {"firm": 1})
            self.assertEqual(receipt["unchanged_on_replay"], {"firm": 1})
            proof = receipt["filing_evidence"][ACCESSION]
            self.assertEqual(proof["public_filing_date"], "2026-05-28")
            self.assertEqual(proof["ledger_filing_date"], "2026-05-27")
            self.assertEqual(proof["accepted_at"], "2026-05-27T18:25:19-04:00")
            self.assertEqual(receipt["snapshot_acceptance_coverage"], [
                {"portfolio_date": date.fromisoformat(PORTFOLIO), "family": "firm", "revision": "original",
                 "acceptance": "before_official_date", "filings": 1, "source_position_rows": 1},
            ])
            with open_snapshot_reader(first, pin) as db:
                actual = db.execute("SELECT filing_date,report_date,source_position_count FROM filings").fetchone()
                self.assertEqual(tuple(map(str, actual)), ("2026-05-28", PORTFOLIO, "1"))
            replay = stage({}, after, shards, "2025-12-31", {PORTFOLIO}, second, first, pin)
            self.assertEqual(replay["snapshot_manifest_sha256"], pin)
            self.assertEqual(replay["inserted_by_family"], {"firm": 0})
            self.assertEqual(replay["unchanged_on_replay"], {"firm": 1})
            self.assertEqual(replay["snapshot_acceptance_coverage"], receipt["snapshot_acceptance_coverage"])

    def test_acceptance_coverage_separates_lanes_and_counts_in_new_york(self):
        with duckdb.connect() as db:
            db.execute("SET TimeZone = 'UTC'")
            db.execute("""
                CREATE TABLE filings AS
                SELECT DATE '2026-09-30' AS report_date, DATE '2026-11-12' AS filing_date, *
                FROM (VALUES
                    ('firm', 'original', TIMESTAMPTZ '2026-11-12 01:00:00+00', 2),
                    ('fund', 'replace', TIMESTAMPTZ '2026-11-12 16:00:00+00', 3),
                    ('fund', 'replace', TIMESTAMPTZ '2026-11-13 16:00:00+00', 5),
                    ('firm', 'original', NULL, 7)
                ) AS v(family, revision, accepted_at, source_position_count)
            """)
            coverage = snapshot_acceptance_coverage(db)
        self.assertEqual(
            {(row["family"], row["revision"], row["acceptance"]): (row["filings"], row["source_position_rows"])
             for row in coverage},
            {("firm", "original", "before_official_date"): (1, 2),
             ("fund", "replace", "same_official_date"): (1, 3),
             ("fund", "replace", "after_official_date"): (1, 5),
             ("firm", "original", "missing"): (1, 7)},
        )

    def test_batch_limits_reject_before_publishing_partial_snapshot(self):
        cover = "<filing><reportCalendarOrQuarter>2026-03-31</reportCalendarOrQuarter></filing>"
        position = (f"<infoTable><nameOfIssuer>KDP</nameOfIssuer><titleOfClass>COM</titleOfClass>"
                    f"<cusip>{CUSIP}</cusip><value>383</value><shrsOrPrnAmt><sshPrnamt>7</sshPrnamt>"
                    "<sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt></infoTable>")
        table = f"\n<DOCUMENT>\n<TYPE>INFORMATION TABLE\n<XML><informationTable>{position}</informationTable></XML>\n</DOCUMENT>"
        second_accession = "0000000123-26-000002"
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            child = root / "second-filing"
            child.mkdir()
            a, sa = write_archive(root, submission("13F-HR", cover) + table.encode())
            b, sb = write_archive(child, submission("13F-HR", cover, second_accession) + table.encode(),
                                  second_accession)
            ledger, shards = {**a, **b}, {**sa, **sb}
            blocked = root / "blocked"
            for limits, message in [
                ({"max_filings": 1}, "selected filings exceed batch limit"),
                ({"max_position_rows": 1}, "source position rows exceed batch limit"),
            ]:
                with self.subTest(limits=limits):
                    with self.assertRaisesRegex(ValueError, message):
                        stage({}, ledger, shards, "2025-12-31", {PORTFOLIO}, blocked, **limits)
                    self.assertFalse(blocked.exists())
            accepted = stage({}, ledger, shards, "2025-12-31", {PORTFOLIO}, root / "accepted",
                             max_filings=2, max_position_rows=2)
            self.assertEqual(accepted["batch_bounds"], {"max_filings": 2, "max_position_rows": 2,
                                                         "selected_filings": 2, "source_position_rows": 2})

    def test_conflicting_primary_dates_hold_only_affected_filing(self):
        clean = "<filing><reportCalendarOrQuarter>2026-03-31</reportCalendarOrQuarter></filing>"
        conflict = clean.replace("</filing>", "<periodOfReport>2026-04-30</periodOfReport></filing>")
        second = "0000000123-26-000002"
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            child = root / "second-filing"
            child.mkdir()
            a, sa = write_archive(root, submission("13F-HR", conflict))
            good = submission("13F-HR", clean, second) + (
                f"\n<DOCUMENT>\n<TYPE>INFORMATION TABLE\n<XML><informationTable><infoTable>"
                f"<nameOfIssuer>KDP</nameOfIssuer><titleOfClass>COM</titleOfClass><cusip>{CUSIP}</cusip>"
                f"<value>383</value><shrsOrPrnAmt><sshPrnamt>7</sshPrnamt><sshPrnamtType>SH</sshPrnamtType>"
                f"</shrsOrPrnAmt></infoTable></informationTable></XML>\n</DOCUMENT>"
            ).encode()
            b, sb = write_archive(child, good, second)
            receipt = stage({}, {**a, **b}, {**sa, **sb}, "2025-12-31", {PORTFOLIO}, root / "verified",
                            max_filings=1, max_position_rows=1)
            self.assertEqual(receipt["unresolved_portfolio_dates"], {ACCESSION: "unresolved_portfolio_date"})
            self.assertEqual(set(receipt["filing_evidence"]), {second})

    def test_empty_selection_does_not_create_snapshot(self):
        with TemporaryDirectory() as path:
            output = Path(path) / "snapshot"
            with self.assertRaisesRegex(ValueError, "no selected priority filings"):
                stage({}, {}, {}, "2025-12-31", {PORTFOLIO}, output)
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
