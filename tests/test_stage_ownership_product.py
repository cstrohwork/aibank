from datetime import date
import gzip
import hashlib
from pathlib import Path
import sys
import json
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

try:
    from compare_ownership_pilot import compare_ticker, verify_ranked_pages
    from audit_ownership_allocations import raw_allocations
    from ownership_store import candidate_digest, load_filing, open_store
    from stage_ownership_product import (
        allocation_groups, build_fund_payload, build_payload, stage, validate_checkpoint, write_ranked_pages,
    )
except ModuleNotFoundError as error:
    if error.name != "duckdb":
        raise
    raise unittest.SkipTest("DuckDB is required for the ownership shadow store") from error


class StagedOwnershipTests(unittest.TestCase):
    def test_carrying_allocations_requires_unchanged_raw_and_normalized_evidence(self):
        period = date(2026, 9, 30)
        accession = "0000000001-26-000001"
        group = {"accession": accession, "cusip": "49271V100", "manager_cik": "0000000001", "raw_sha256": "c" * 64}
        audit = {"source_commit": "b" * 40, "evidence_source_commit": "a" * 40, "database_sha256": "d" * 64}
        report = {"schema_version": 1, "source_commit": "a" * 40, "candidate_sha256": "e" * 64,
                  "report_date": period.isoformat(), "groups": [group]}
        raw = json.dumps(report).encode()
        digest = hashlib.sha256(raw).hexdigest()
        with self.assertRaisesRegex(ValueError, "differs from staged checkpoint"):
            allocation_groups(raw, digest, audit, period)
        archive = gzip.compress(json.dumps({accession: {"sha256": group["raw_sha256"]}}).encode())
        bad_archive = gzip.compress(json.dumps({accession: {"sha256": "f" * 64}}).encode())
        with patch("stage_ownership_product.subprocess.run") as ancestor, patch(
            "stage_ownership_product.subprocess.check_output"
        ) as git:
            ancestor.return_value.returncode = 0
            git.side_effect = [archive, "same", "same"]
            groups = allocation_groups(raw, digest, audit, period, carry_reviewed=True)
            self.assertEqual(groups[("49271V100", "0000000001")], group)
            git.side_effect = [archive, "one", "two"]
            with self.assertRaisesRegex(ValueError, "normalized source differs"):
                allocation_groups(raw, digest, audit, period, carry_reviewed=True)
            git.side_effect = [bad_archive]
            with self.assertRaisesRegex(ValueError, "raw source differs"):
                allocation_groups(raw, digest, audit, period, carry_reviewed=True)

    def test_ranked_fund_pages_keep_fund_identity_units_and_missing_quantity(self):
        with open_store(":memory:") as db, TemporaryDirectory() as temporary:
            db.execute("INSERT INTO entities VALUES ('cik:0001418135')")
            db.execute("INSERT INTO securities VALUES ('cusip:49271V100')")
            db.execute("""INSERT INTO issuer_observations VALUES (
                'cusip:49271V100', 'cik:0001418135', '2026-01-01', 'source', 'observed_mapping_only'
            )""")
            base = dict(cusip="49271V100", asset_category="EC", balance_units="NS", reported_value_usd="250.25",
                        currency_code="CAD", balance="N/A")
            for i, rows in ((1, [base]), (2, [base, {**base, "balance": "4"}]),
                            (3, [{**base, "asset_category": "DBT"}])):
                accession = f"0000000001-26-{i:06}"
                load_filing(db, dict(
                    accession=accession, form="NPORT-P", report_date="2026-09-30", filing_date="2026-10-22",
                    registrant_cik="1", series_id=f"S{i:09}", source=f"https://www.sec.gov/Archives/edgar/data/1/{accession}.txt",
                    holdings=rows,
                ), str(i))
            output = build_fund_payload(db, "KDP", date(2026, 9, 30), date(2026, 12, 9), "a" * 40)
            self.assertEqual(output["eligible_funds"], 1)
            self.assertEqual(output["coverage"]["multiple_lines_excluded"], 1)
            self.assertEqual(output["coverage"]["quantity_unavailable"], 1)
            fund = output["positions"][0]
            self.assertEqual(fund["fund_id"], "series:S000000001")
            self.assertEqual(fund["denomination_currency"], "CAD")
            self.assertIsNone(fund["shares"])
            self.assertNotIn("manager_cik", fund)
            target = Path(temporary) / "KDP"
            self.assertEqual(write_ranked_pages(target, output, 100, "b" * 64), 1)
            verify_ranked_pages(target, output, 100, "b" * 64)

    def test_ranked_export_has_complete_pages_and_rejects_a_position_change(self):
        payload = {
            "ticker": "KDP", "period": "2026-09-30", "source_commit": "a" * 40,
            "positions": [{"manager_cik": str(i), "value_usd": str(100 - i)} for i in range(5)],
            "eligible_managers": 5,
        }
        with TemporaryDirectory() as temporary:
            directory = Path(temporary) / "KDP"
            self.assertEqual(write_ranked_pages(directory, payload, 2, "b" * 64), 3)
            verify_ranked_pages(directory, payload, 2, "b" * 64)
            with self.assertRaisesRegex(ValueError, "different ownership checkpoint"):
                verify_ranked_pages(directory, payload, 2, "c" * 64)
            path = directory / "0003.json"
            page = json.loads(path.read_text())
            self.assertEqual((page["first_rank"], page["last_rank"]), (5, 5))
            page["positions"][0]["value_usd"] = "99"
            path.write_text(json.dumps(page))
            with self.assertRaisesRegex(ValueError, "ranked page checksum differs"):
                verify_ranked_pages(directory, payload, 2, "b" * 64)

    def test_raw_allocation_proof_rejects_repeated_manager_partitions(self):
        line = (
            "<infoTable><cusip>49271V100</cusip><sshPrnamt>2</sshPrnamt>"
            "<sshPrnamtType>SH</sshPrnamtType><value>5</value>"
            "<investmentDiscretion>DFND</investmentDiscretion><otherManager>{ids}</otherManager></infoTable>"
        )
        xml = line.format(ids="12,1") + line.format(ids="1,12")
        raw = ("<DOCUMENT>\n<TYPE>INFORMATION TABLE\n<XML><informationTable>" + xml
               + "</informationTable></XML>\n</DOCUMENT>").encode()
        with self.assertRaisesRegex(ValueError, "distinct allocation fields"):
            raw_allocations(raw, "49271V100")

    def test_pilot_parity_distinguishes_exact_aggregate_from_candidate_omission(self):
        with open_store(":memory:") as db:
            basic = dict(cusip="49271V100", shares="2", value_usd="5", share_type="SH")
            rows = []
            for number, count in ((1, 2), (2, 1)):
                accession = f"0000000001-26-{number:06}"
                source = f"https://www.sec.gov/Archives/edgar/data/{number}/{accession}.txt"
                load_filing(db, dict(
                    accession=accession, form="13F-HR", filing_date="2026-10-22",
                    report_date="2026-09-30", manager_cik=str(number), source=source,
                    holdings=[basic] * count + [{**basic, "put_call": "Put"}],
                ), str(number))
                rows.append(dict(
                    accession=accession, manager_cik=str(number).zfill(10), filed_at="2026-10-22",
                    period="2026-09-30", source_url=source, shares=str(2 * count), value_usd=str(5 * count),
                ))
            pilot = dict(ticker="KDP", cusip="49271V100", period="2026-09-30", positions=rows)
            candidate = dict(period="2026-09-30", positions=rows[1:])
            compared = compare_ticker(db, "KDP", pilot, candidate)["positions"]
            self.assertEqual([row["source_check"] for row in compared], ["matches_source", "matches_source"])
            self.assertEqual([row["candidate_treatment"] for row in compared],
                             ["multiple_effective_lines_excluded", "same_position"])
            pilot["positions"][0]["shares"] = "100"
            self.assertEqual(compare_ticker(db, "KDP", pilot, candidate)["positions"][0]["source_check"],
                             "pilot_provenance_or_totals_differ")

    def test_stage_binds_exact_database_and_reviewed_page(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            database, html, output = root / "candidate.duckdb", root / "index.html", root / "stage"
            with open_store(database) as db:
                load_filing(db, {
                    "accession": "0000000001-26-000001", "form": "13F-HR",
                    "filing_date": "2026-10-22", "report_date": "2026-09-30",
                    "manager_cik": "1", "manager_name": "Manager 1",
                    "source": "https://www.sec.gov/Archives/edgar/data/1/0000000001-26-000001.txt",
                    "holdings": [{"cusip": "49271V100", "shares": 200, "value_usd": 2500, "share_type": "SH"}],
                }, "digest")
            html.write_text("<html>Tampered</html>")
            audit = {
                "schema_version": 2, "verify_only": True, "quarter": "2026Q4", "source_commit": "a" * 40,
                "source_coverage": {"normalized_document_listed": 1},
                "results": {"reconciled": 1, "13f_rows": 1},
            }
            with open_store(database, read_only=True) as db:
                audit["database_sha256"] = candidate_digest(db)
                validate_checkpoint(db, audit)
                with self.assertRaisesRegex(ValueError, "complete, read-only audit"):
                    validate_checkpoint(db, {**audit, "schema_version": 1})
                with self.assertRaisesRegex(ValueError, "checksum differs from the reviewed page"):
                    stage(db, audit, html, output, date(2026, 9, 30), date(2026, 12, 9), 100,
                          page_sha256="a" * 64)
            self.assertFalse(output.exists())
            with open_store(database) as db:
                db.execute("UPDATE firm_holdings SET value_usd = 2501")
            with open_store(database, read_only=True) as db:
                with self.assertRaisesRegex(ValueError, "database checksum differs"):
                    validate_checkpoint(db, audit)

    def test_legacy_projection_excludes_multiple_lines_and_unverified_sources(self):
        with open_store(":memory:") as db:
            db.execute("INSERT INTO entities VALUES ('cik:0001418135')")
            db.execute("INSERT INTO securities VALUES ('cusip:49271V100')")
            db.execute("""INSERT INTO issuer_observations
                VALUES ('cusip:49271V100', 'cik:0001418135', '2026-01-01',
                        'source', 'observed_mapping_only')""")
            basic = {"cusip": "49271V100", "shares": "200", "value_usd": 2500, "share_type": "SH"}
            for number, holdings, host in [
                (1, [basic], "www.sec.gov"),
                (2, [basic, {**basic, "shares": "999"}], "www.sec.gov"),
                (3, [{**basic, "put_call": "PUT"}], "www.sec.gov"),
                (4, [basic], "example.com"),
                (5, [{**basic, "value_usd": 1500}], "www.sec.gov"),
            ]:
                accession = f"0000000001-26-{number:06}"
                load_filing(db, {
                    "accession": accession, "form": "13F-HR", "filing_date": "2026-10-22",
                    "report_date": "2026-09-30", "manager_cik": str(number),
                    "manager_name": f"Manager {number}", "holdings": holdings,
                    "source": f"https://www.sec.gov/Archives/edgar/data/{number}/{accession}.txt",
                }, str(number))
                if host != "www.sec.gov":
                    db.execute("UPDATE filings SET source_url = ? WHERE accession = ?",
                               [f"https://{host}/Archives/edgar/data/{number}/{accession}.txt", accession])
            payload = build_payload(db, "KDP", date(2026, 9, 30), date(2026, 12, 9), 1, "a" * 40)
            self.assertEqual(payload["eligible_managers"], 2)
            self.assertEqual(len(payload["positions"]), 1)
            self.assertEqual(payload["positions"][0]["manager_cik"], "0000000001")
            self.assertEqual(payload["positions"][0]["shares"], "200")
            self.assertIn("displayed subset", payload["note"])
            group = dict(
                manager_cik="0000000002", cusip="49271V100", accession="0000000001-26-000002",
                normalized_sha256="2",
                lines=[
                    dict(source_row=1, shares="200", value_usd="2500", discretion="DFND", other_manager_ids=[1]),
                    dict(source_row=2, shares="999", value_usd="2500", discretion="DFND", other_manager_ids=[2]),
                ],
            )
            groups = {("49271V100", "0000000002"): group}
            certified = build_payload(
                db, "KDP", date(2026, 9, 30), date(2026, 12, 9), 1, "a" * 40, groups=groups,
            )
            self.assertEqual(certified["eligible_managers"], 3)
            self.assertEqual(certified["positions"][0]["shares"], "1199")
            self.assertEqual(certified["positions"][0]["source_rows"], [1, 2])
            group["lines"][0]["shares"] = "201"
            with self.assertRaisesRegex(ValueError, "differs from effective positions"):
                build_payload(db, "KDP", date(2026, 9, 30), date(2026, 12, 9), 1, "a" * 40, groups=groups)
            with self.assertRaisesRegex(ValueError, "complete, read-only audit"):
                validate_checkpoint(db, {})
