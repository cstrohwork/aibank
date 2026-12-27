import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
import zipfile
from xml.etree import ElementTree as ET

P = Path(__file__).resolve().parents[1]/"scripts/prepare_ownership_march_disposition_handoff.py"
SPEC = importlib.util.spec_from_file_location("handoff", P)
H = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(H)


def row(ordinal, security="cusip:EXAMPLE", holds=(), reporter="series:S000000001",
        currency="USD", unit="NS", qty="10", value="12", category="EC"):
    return {"accession": "0000000001-26-000001", "ordinal": ordinal, "security_id_candidate": security,
            "holds": list(holds), "reporter_id_candidate": reporter, "quantity_unit": unit,
            "currency": currency, "quantity": qty, "value_usd": value, "asset_category": category}


class TransferTests(unittest.TestCase):
    def test_whole_conflict_keeps_old_reasons_and_holds_clean_neighbors(self):
        rr = [row(1, holds=("cusip_isin_conflict",)), row(2, "cusip:OTHER"),
              row(3, None, ("unresolved_security_identifier",))]
        whole, _, effective = H.make_dispositions(rr)
        self.assertEqual(whole, [H.HOLD_CONFLICT])
        self.assertEqual(effective[1], (["cusip_isin_conflict"], ["cusip_isin_conflict", H.HOLD_CONFLICT]))
        self.assertEqual(effective[2], ([], [H.HOLD_CONFLICT]))
        self.assertEqual(effective[3], (["unresolved_security_identifier"], [ "unresolved_security_identifier", H.HOLD_CONFLICT]))

    def test_fallback_and_missing_series_not_identity(self):
        for reporter in (None, "cik:0000000001"):
            whole, _, effective = H.make_dispositions([row(1, reporter=reporter)])
            self.assertEqual(whole, [H.HOLD_SCOPE])
            self.assertEqual(effective[1], ([], [H.HOLD_SCOPE]))
        self.assertEqual(H.make_dispositions([row(1)], scope_held=True)[0], [H.HOLD_SCOPE])

    def test_repeated_key_with_distinct_currency_is_nonadditive(self):
        rr = [row(1), row(2, currency="EUR", qty="11"), row(3, unit="PA")]
        whole, groups, disposition = H.make_dispositions(rr)
        self.assertEqual(whole, [])
        group = next(iter(groups.values()))
        self.assertEqual([r["ordinal"] for r in group], [1, 2])
        c = H.classify_group(group)
        self.assertTrue(c["multiple_reported_currencies"])
        self.assertEqual(c["same_observed_tuple_repetitions"], 0)
        self.assertEqual(disposition[1][1], [H.REPEAT])
        self.assertEqual(disposition[2][1], [H.REPEAT])
        self.assertEqual(disposition[3][1], [])

    def test_exact_observed_tuples_still_held_not_deduped(self):
        rr = [row(1), row(2)]
        _, groups, disposition = H.make_dispositions(rr)
        self.assertEqual(H.classify_group(next(iter(groups.values())))["same_observed_tuple_repetitions"], 1)
        self.assertEqual(len(disposition), 2)
        self.assertTrue(all(x[1] == [H.REPEAT] for x in disposition.values()))

    def test_native_currency_conditional_keeps_literal_exchange_rate(self):
        n = ET.fromstring('<invstOrSec><currencyConditional curCd="EUR" exchangeRt="0.86516416"/></invstOrSec>')
        c = H.denomination(n)
        self.assertEqual(c["source_denomination_currency"], "EUR")
        self.assertEqual(c["source_exchange_rate_reported"], "0.86516416")
        self.assertEqual(c["source_denomination_basis"], "direct_currencyConditional_attributes")
        self.assertFalse(c["source_denomination_hold"])

    def test_direct_text_is_not_fx_and_nested_currency_ignored(self):
        n = ET.fromstring('<invstOrSec><curCd>USD</curCd><derivative><currencyConditional curCd="JPY" exchangeRt="150"/></derivative></invstOrSec>')
        c = H.denomination(n)
        self.assertEqual(c["source_denomination_currency"], "USD")
        self.assertIsNone(c["source_exchange_rate_reported"])
        n = ET.fromstring('<invstOrSec><derivative><curCd>JPY</curCd></derivative></invstOrSec>')
        self.assertIsNone(H.denomination(n)["source_denomination_currency"])

    def test_reported_not_applicable_is_not_invalid_and_never_usd(self):
        c = H.denomination(ET.fromstring("<x><curCd>N/A</curCd></x>"))
        self.assertFalse(c["source_denomination_hold"])
        self.assertIsNone(c["source_denomination_currency"])
        self.assertEqual(c["source_denomination_basis"], "direct_curCd_reported_not_applicable")
        self.assertEqual(c["direct_currency_texts"], ["N/A"])

    def test_currency_branch_conflict_or_invalid_rate_held_no_inference(self):
        for xml in ('<x><curCd>USD</curCd><currencyConditional curCd="CAD" exchangeRt="1.3"/></x>',
                    '<x><currencyConditional curCd="CAD" exchangeRt="0"/></x>',
                    '<x><currencyConditional curCd="CAD" exchangeRt="not_numeric"/></x>',
                    '<x><currencyConditional curCd="CAD"/></x>',
                    '<x><curCd>not currency</curCd></x>'):
            c = H.denomination(ET.fromstring(xml))
            self.assertTrue(c["source_denomination_hold"])
            self.assertIsNone(c["source_denomination_currency"])
            self.assertIn(H.CURRENCY_HOLD, H.make_dispositions([dict(row(1), **c)])[2][1][1])

    def test_unknown_security_not_grouped(self):
        rr = [row(1, None, ("unresolved_security_identifier",)), row(2, None, ("unresolved_security_identifier",))]
        self.assertFalse(H.group_rows(rr))

    def test_duplicate_ordinal_and_bad_accession_fail(self):
        with self.assertRaisesRegex(ValueError, "duplicate_ordinal"):
            H.keyed_rows([row(1), row(1, "cusip:OTHER")])
        with self.assertRaisesRegex(ValueError, "row_key"):
            H.keyed_rows([row(0)])
        with self.assertRaisesRegex(ValueError, "row_key"):
            H.keyed_rows([dict(row(1), accession="fake")])

    def test_reject_ledger_requires_exact_row_reasons(self):
        rr = [row(1, holds=("unresolved_security_identifier",)), row(2)]
        H.check_rejects(rr, [rr[0]])
        for rejects in ([], [row(1, holds=("wrong",))], [rr[0], rr[1]]):
            with self.assertRaisesRegex(ValueError, "reject_ledger_mismatch"):
                H.check_rejects(rr, rejects)

    def test_gzip_is_deterministic(self):
        with tempfile.TemporaryDirectory() as d:
            p, q = Path(d)/"a.gz", Path(d)/"b.gz"
            H.write_gzip(p, [row(1)])
            H.write_gzip(q, [row(1)])
            self.assertEqual(p.read_bytes(), q.read_bytes())

    def test_date_boundary_separate_from_public_day(self):
        self.assertEqual(H.local_day("2026-05-28T03:59:59+00:00"), "2026-05-27")
        self.assertEqual(H.local_day("2026-05-28T04:00:00+00:00"), "2026-05-28")
        with self.assertRaisesRegex(ValueError, "naive_acceptance"):
            H.local_day("2026-05-28T03:59:59")
        with self.assertRaises(ValueError):
            H.normalize_date("2026-04-31")

    def test_package_pin_and_manifest_coverage_detect_mutation(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"fixture.zip"
            def write(m, extra=False):
                with zipfile.ZipFile(p, "w") as z:
                    z.writestr("data", b"actual")
                    z.writestr("manifest", json.dumps(m))
                    if extra:
                        z.writestr("untracked", b"x")
                return H.digest(p.read_bytes())
            manifest = {"data": H.digest(b"actual")}
            pin = write(manifest)
            z, count = H.verify_zip(p, pin, "manifest")
            z.close()
            self.assertEqual(count, 1)
            with self.assertRaisesRegex(ValueError, "package_pin"):
                H.verify_zip(p, "f"*64, "manifest")
            pin = write(manifest, True)
            with self.assertRaisesRegex(ValueError, "package_manifest_coverage"):
                H.verify_zip(p, pin, "manifest")
            pin = write({"data": "e"*64})
            with self.assertRaisesRegex(ValueError, "package_member_pin"):
                H.verify_zip(p, pin, "manifest")

    def test_duplicate_json_keys_fail_closed(self):
        with self.assertRaisesRegex(ValueError, "duplicate_json_key"):
            H.parse(b'{"k":1,"k":2}')


if __name__ == "__main__":
    unittest.main()
