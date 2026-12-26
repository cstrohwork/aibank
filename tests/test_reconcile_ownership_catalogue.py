import unittest
from datetime import date
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from reconcile_ownership_catalogue import catalogue_entries, reconcile


def filing(accession, form="13F-HR", filed="2026-04-15", **fields):
    return {"accession": accession, "cik": "0000001111", "form": form,
            "filing_date": filed, **fields}


class OwnershipCatalogueTest(unittest.TestCase):
    def test_distinguishes_source_membership_archive_progress_and_pointers(self):
        originals = [filing("a"), filing("b"), filing("c", "NPORT-P/A"), filing("d"),
                     filing("f"), filing("older", filed="2025-12-30"), filing("other", "13F-NT")]
        entries = catalogue_entries([originals, [filing("a")]])
        ledger = {
            "a": filing("a", status="archived", filed="2026-04-16", normalized_files=["a.json.gz"]),
            "b": filing("b", status="archived", normalized_files=[]),
            "d": filing("d", status="archived", normalization_error="invalid XML"),
            "e": filing("e", "NPORT-P", status="archived", normalized_files=["e.json.gz"]),
            "f": filing("f", status="failed"),
        }
        result = reconcile(entries, ledger, date(2025, 12, 31), date(2026, 12, 23))
        self.assertEqual(
            {(r["form"], r["membership"], r["stage"]): r["accessions"] for r in result["counts"]},
            {("13F-HR", "catalogue", "archive_filing_date_conflict"): 1,
             ("13F-HR", "catalogue", "archived_without_normalized_pointer"): 1,
             ("13F-HR", "catalogue", "archived_normalization_error"): 1,
             ("13F-HR", "catalogue", "failed"): 1,
             ("NPORT-P/A", "catalogue", "no_ledger_entry"): 1,
             ("NPORT-P", "ledger_only", "archived_with_normalized_pointer"): 1},
        )
        self.assertEqual(result["catalogue_ledger_metadata_mismatches"],
                         [{"accession": "a", "fields": ["filing_date"], "catalogue_filing_date": "2026-04-15",
                           "ledger_filing_date": "2026-04-16"}])

    def test_rejects_conflicting_source_identity_and_archive_key(self):
        with self.assertRaisesRegex(ValueError, "conflicting catalogue identity"):
            catalogue_entries([[filing("a"), filing("a", "NPORT-P")]])
        with self.assertRaisesRegex(ValueError, "archive key differs"):
            reconcile({}, {"different": filing("a", status="archived")},
                      date(2026, 1, 1), date(2026, 12, 23))

    def test_conflicting_archive_identity_does_not_count_as_normalized(self):
        result = reconcile({"a": filing("a")},
                           {"a": filing("a", "NPORT-P", status="archived",
                                        normalized_files=["a.json.gz"])},
                           date(2026, 1, 1), date(2026, 12, 23))
        self.assertEqual(result["counts"][0]["stage"], "archive_identity_conflict")
        self.assertEqual(result["catalogue_ledger_metadata_mismatches"],
                         [{"accession": "a", "fields": ["form"]}])

    def test_filing_date_conflicts_enter_window_from_either_source_without_month_credit(self):
        days = {"left": ("2026-03-31", "2026-04-01"), "right": ("2026-06-30", "2026-07-01"),
                "outside": ("2026-01-01", "2026-02-02")}
        catalogue = {key: filing(key, filed=dates[0]) for key, dates in days.items()}
        ledger = {key: filing(key, filed=dates[1], status="archived", normalized_files=["p.json.gz"])
                  for key, dates in days.items()}
        result = reconcile(catalogue, ledger, date(2026, 4, 1), date(2026, 6, 30))
        self.assertEqual(result["counts"], [{"accessions": 2, "filing_month": None, "form": "13F-HR",
                                            "membership": "catalogue", "stage": "archive_filing_date_conflict"}])
        self.assertEqual([r["accession"] for r in result["catalogue_ledger_metadata_mismatches"]], ["left", "right"])


if __name__ == "__main__":
    unittest.main()
