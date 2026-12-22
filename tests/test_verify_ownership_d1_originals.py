import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from verify_ownership_d1_originals import verify_originals
from plan_ownership_d1_transition import plan_verified_transitions


class VerifyOwnershipD1OriginalsTests(unittest.TestCase):
    def setUp(self):
        self.firm = {
            "accession": "0000000001-26-000001", "manager_cik": "0000000001", "report_date": "2026-09-30",
            "normalized_sha256": "a" * 64, "cover_sha256": "b" * 64, "table_sha256": "c" * 64,
            "verified_positions": [[1, "49271V100", "5", "100"]],
        }
        self.fund = {
            "accession": "0000000002-26-000001", "series_id": "S000000001", "report_date": "2026-09-30",
            "normalized_sha256": "d" * 64, "xml_sha256": "e" * 64,
            "verified_positions": [[2, "49271V100", "3.5000", "69.375"]],
        }
        self.audit = {
            "period": "2026-09-30", "coverage": {"firm:KDP": 1, "fund:KDP": 1},
            "filings": {doc["accession"]: doc["normalized_sha256"] for doc in (self.firm, self.fund)},
            "rows": [
                ["firm", "cusip:49271V100", "cik:0000000001", "Manager", "2026-09-30", "5", "100.00",
                 self.firm["accession"], 1, "2026-11-01",
                 "https://www.sec.gov/Archives/edgar/data/1/0000000001-26-000001.txt"],
                ["fund", "cusip:49271V100", "series:S000000001", "Fund", "2026-09-30", "3.5", "69.375000",
                 self.fund["accession"], 2, "2026-11-02",
                 "https://www.sec.gov/Archives/edgar/data/2/000000000226000001/primary_doc.xml"],
            ],
        }

    def verify(self):
        return verify_originals(self.audit, [self.firm, self.fund])

    def test_reconciles_both_lanes_with_exact_decimal_equality(self):
        self.assertEqual(self.verify(), {"verified_positions": 2, "by_lane": {"firm": 1, "fund": 1},
                                        "coverage": {"firm:KDP": 1, "fund:KDP": 1}})

    def test_requires_evidence_for_every_accession(self):
        with self.assertRaisesRegex(ValueError, "missing SEC XML receipt"):
            verify_originals(self.audit, [self.firm])
        with self.assertRaisesRegex(ValueError, "duplicate or unexpected"):
            verify_originals(self.audit, [self.firm, self.firm])

    def test_rejects_sec_links_that_do_not_identify_the_position_accession(self):
        base = "https://www.sec.gov/Archives/edgar/data/2/"
        for path in ("0000000002-26-000002.txt", "000000000226000002/primary_doc.xml", "primary_doc.xml"):
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, "SEC source URL does not match accession"):
                self.audit["rows"][1][10] = base + path
                self.verify()

    def test_transition_preserves_declared_scope_of_the_active_pilot(self):
        retained = Path(__file__).resolve().parents[1] / "ownership-pilot/expanded-20261219/audit.json"
        retained_pin = hashlib.sha256(retained.read_bytes()).hexdigest()
        with TemporaryDirectory() as directory:
            root = Path(directory)

            def write(name, data):
                path = root / name
                payload = json.dumps(data).encode()
                path.write_bytes(payload)
                return path, hashlib.sha256(payload).hexdigest()

            pins = [write("firm.json", self.firm), write("fund.json", self.fund)]
            self.audit.update(manifest_sha256="a" * 64, release_date="2026-12-22")
            readback = {
                "source_database_sha256": self.audit["manifest_sha256"], "verified_rows": 2,
                "retained_release_id": "expanded-20261219-89fa457013ac", "verified_retained_rows": 36,
                "retained_audit_sha256": "c" * 64, "retained_source_database_sha256": "d" * 64,
                "reviewed_retained_audit_sha256": retained_pin,
            }

            def plan(*reviewed):
                path, pin = write("audit.json", self.audit)
                readback.update(audit_sha256=pin, release_id="canonical-" + pin, coverage=self.audit["coverage"])
                return plan_verified_transitions(readback, path, pin, retained, retained_pin, pins,
                                                 reviewed_empty_scopes=reviewed)

            with self.assertRaisesRegex(ValueError, "candidate omits active ownership scopes: firm:AAPL"):
                plan()

            emptied = ("firm:AAPL", "firm:NVDA", "fund:AAPL", "fund:NVDA")
            self.audit["coverage"].update(dict.fromkeys(emptied, 0))
            with self.assertRaisesRegex(ValueError, "without review: firm:NVDA, fund:AAPL, fund:NVDA"):
                plan("firm:AAPL")
            coverage = plan(*emptied)["issuer_lane_coverage"]
            self.assertEqual(coverage["retained"], {"firm:AAPL": 6, "fund:AAPL": 8,
                                                   "firm:KDP": 1, "fund:KDP": 8,
                                                   "firm:NVDA": 5, "fund:NVDA": 8})
            self.assertEqual(coverage["candidate"], self.audit["coverage"])
            self.assertEqual(coverage["reviewed_empty_scopes"], list(emptied))

    def test_rejects_changed_value_or_identity_at_same_ordinal(self):
        self.fund["verified_positions"][0][3] = "69.376"
        with self.assertRaisesRegex(ValueError, "candidate position differs"):
            self.verify()
        self.fund["verified_positions"][0][3] = "69.375"
        self.fund["series_id"] = "S000000002"
        with self.assertRaisesRegex(ValueError, "candidate position differs"):
            self.verify()

    def test_rejects_a_receipt_from_a_different_archive_or_period(self):
        self.firm["normalized_sha256"] = "f" * 64
        with self.assertRaisesRegex(ValueError, "source pin differs"):
            self.verify()
        self.firm["normalized_sha256"] = "a" * 64
        self.firm["report_date"] = "2026-06-30"
        with self.assertRaisesRegex(ValueError, "another period"):
            self.verify()

    def test_matches_canonical_alternate_fund_reporter_without_inventing_a_series(self):
        self.fund.pop("series_id")
        self.fund["reporter_id"] = "fund:registrant:0000000002"
        self.audit["rows"][1][2] = self.fund["reporter_id"]
        self.assertEqual(self.verify()["verified_positions"], 2)
        self.fund["reporter_id"] = "fund:lei:5493000TUAHPA5P8NM98"
        with self.assertRaisesRegex(ValueError, "candidate position differs"):
            self.verify()
        self.fund["reporter_id"] = "cik:0000000002"
        with self.assertRaisesRegex(ValueError, "invalid SEC alternate fund receipt"):
            self.verify()

    def test_transition_cli_requires_matching_originals_and_both_reviewed_audits(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)

            def write(name, data):
                path = root / name
                payload = json.dumps(data).encode()
                path.write_bytes(payload)
                return str(path), hashlib.sha256(payload).hexdigest()

            self.audit["manifest_sha256"] = "a" * 64
            self.audit["release_date"] = "2026-12-20"
            audit_path, audit_pin = write("audit.json", self.audit)
            firm_pin = write("firm.json", self.firm)
            fund_pin = write("fund.json", self.fund)
            retained_path, retained_audit_pin = write("retained.json", dict(self.audit, rows=self.audit["rows"][:1]))
            readback = {
                "audit_sha256": audit_pin, "release_id": "canonical-" + audit_pin,
                "source_database_sha256": self.audit["manifest_sha256"],
                "verified_rows": 2, "coverage": self.audit["coverage"],
                "retained_release_id": "prior", "verified_retained_rows": 1,
                "retained_audit_sha256": "c" * 64, "retained_source_database_sha256": "d" * 64,
                "reviewed_retained_audit_sha256": retained_audit_pin,
            }
            planner = Path(__file__).resolve().parents[1] / "scripts/plan_ownership_d1_transition.py"

            def run(receipt, pins, retained_pin=retained_audit_pin):
                readback_path, _ = write("readback.json", receipt)
                command = [sys.executable, str(planner), readback_path, audit_path, audit_pin, retained_path, retained_pin]
                for path, digest in pins:
                    command.extend(("--receipt", path, digest))
                return subprocess.run(command, text=True, capture_output=True)

            result = run(readback, [firm_pin, fund_pin])
            self.assertEqual(result.returncode, 0, result.stderr)
            plan = json.loads(result.stdout)
            self.assertIn("activate", plan)
            self.assertIn("rollback", plan)
            self.assertEqual(plan["reviewed_retained_audit_sha256"], retained_audit_pin)
            self.assertEqual(plan["original_evidence"]["receipt_sha256"], {
                self.firm["accession"]: firm_pin[1], self.fund["accession"]: fund_pin[1],
            })

            bad_fund_pin = write("other-fund.json", {**self.fund, "verified_positions": [[2, "49271V100", "3.5", "70"]]})
            failures = [
                (readback, [], retained_audit_pin, "required: --receipt"),
                (readback, [firm_pin], retained_audit_pin, "missing SEC XML receipt"),
                (readback, [firm_pin, (fund_pin[0], "e" * 64)], retained_audit_pin, "checksum differs"),
                (readback, [firm_pin, bad_fund_pin], retained_audit_pin, "candidate position differs"),
                ({**readback, "coverage": {"firm:KDP": 2}}, [firm_pin, fund_pin], retained_audit_pin,
                 "does not match the reviewed candidate audit"),
                (readback, [firm_pin, fund_pin], "f" * 64, "does not match the reviewed retained audit"),
            ]
            for receipt, pins, retained_pin, error in failures:
                with self.subTest(error=error):
                    result = run(receipt, pins, retained_pin)
                    self.assertEqual(result.returncode, 2)
                    self.assertIn(error, result.stderr)
                    self.assertEqual(result.stdout, "")
