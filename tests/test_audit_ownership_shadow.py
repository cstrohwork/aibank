from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

try:
    from audit_ownership_shadow import inventory, next_batch
    from ownership_store import decimal_value, open_store
except ModuleNotFoundError as error:
    if error.name != "duckdb":
        raise
    raise unittest.SkipTest("DuckDB is required for the ownership shadow store") from error


class OwnershipAuditTests(unittest.TestCase):
    def test_inventory_distinguishes_checkpoint_gaps(self):
        def row(number, **fields):
            result = dict(accession=f"0000000001-26-{number:06}", filing_date="2026-10-02",
                          form="13F-HR", cik="0000000001")
            result.update(fields)
            return result

        with_path = row(1, status="archived", normalized_files=[
            "history/normalized/13f/0000000001-26-000001.json.gz",
        ])
        mismatched = row(2, status="archived", filing_date="2026-10-03")
        no_document = row(3, status="archived")
        bad_path = row(4, status="archived", normalized_files=["../wrong.json.gz"])
        out_of_range = row(5, filing_date="2026-09-30")
        archive = {record["accession"]: record for record in [
            with_path, mismatched, no_document, bad_path, out_of_range,
        ]}
        counts, candidates = inventory(
            [row(2), row(3), row(4), row(6)], archive, "2026-10-01", "2027-01-01",
        )
        self.assertEqual(dict(counts), {
            "discovered": 5, "in_catalogue": 4, "archive_state_only": 1,
            "metadata_conflict": 1, "no_normalized_document": 1,
            "normalized_path_conflict": 1, "normalized_document_listed": 1,
            "not_archived": 1,
        })
        self.assertEqual(candidates, [
            (with_path, "CapitalSignal/data/history/normalized/13f/0000000001-26-000001.json.gz")
        ])

    def test_fund_unavailable_balance_does_not_become_zero(self):
        self.assertIsNone(decimal_value("N/A", allow_unavailable=True))
        with self.assertRaises(ArithmeticError):
            decimal_value("N/A")

    def test_bounded_resume_excludes_existing_accessions(self):
        candidates = [({"accession": accession}, accession) for accession in ("a", "b", "c")]
        with open_store(":memory:") as db:
            db.execute("INSERT INTO entities VALUES ('cik:0000000001')")
            db.execute("""
                INSERT INTO filings VALUES ('b', 'cik:0000000001', 'cik:0000000001',
                    '13F-HR', 'firm', '2026-09-30', '2026-10-01', NULL, 'original',
                    'https://www.sec.gov/', 'hash', 0)
            """)
            self.assertEqual(next_batch(db, candidates, 1), (candidates[:1], 1, 1))
