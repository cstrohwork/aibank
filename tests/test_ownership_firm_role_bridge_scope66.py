import gzip
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import prepare_ownership_firm_role_bridge_scope66 as bridge


class FirmRoleBridge(unittest.TestCase):
    def setUp(self):
        self.line = dict(cusip="49271V100", issuer="test", shares="1", value_usd=25,
                         share_type="SH", put_call="", **{"class": "COM"})
        self.acc = "0000000001-26-000001"
        self.key = (self.acc, 1)
        self.doc = dict(manager_cik="0000000002", cik="2", accession=self.acc, form="13F-HR",
                        holdings=[self.line], value_unit="USD", amendment_type="", report_date="2026-09-30")
        self.meta = dict(accession=self.acc, source_rows=1)

    def lines(self, holds):
        return list(bridge.reconcile(self.doc, self.meta, holds))

    def test_filing_agent_is_not_manager(self):
        row, = self.lines({self.key: "cusip:49271V100"})
        self.assertEqual(row["reporter_id"], "cik:0000000002")
        self.assertFalse(row["admitted"])

    def test_moved_hold(self):
        for holds in ({}, {self.key: "cusip:037833100"}, {(self.acc, 2): "cusip:49271V100"}):
            with self.assertRaises(ValueError):
                self.lines(holds)

    def test_instruments(self):
        for option, unit, reason in (("Call", "SH", "option_call"), ("Put", "SH", "option_put"),
                                     ("", "PRN", "principal")):
            self.line.update(put_call=option, share_type=unit)
            self.assertEqual(self.lines({})[0]["reason"], reason)
            with self.assertRaises(ValueError):
                self.lines({self.key: "cusip:49271V100"})

    def test_zero_shares_positive_value(self):
        self.line["shares"] = "0"
        row, = self.lines({})
        self.assertEqual((row["reason"], row["value_usd"]), ("zero_shares", 25))

    def test_original_only(self):
        for field, value in (("report_date", "2026-06-30"), ("form", "13F-HR/A"), ("cik", "1")):
            with self.assertRaises(ValueError):
                list(bridge.reconcile({**self.doc, field: value}, self.meta, {}))

    def test_invalid_identifier_and_amount(self):
        for changes in (dict(cusip="49271V101"), dict(shares="NaN"), dict(value_usd=-1)):
            with self.assertRaises(ValueError):
                bridge.classify({**self.line, **changes})

    def test_candidate_leaks_and_pins(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.gz"
            line = bridge.encode([None, None, "reporter", None, None, None, "acc"] + [None] * 9)
            raw = gzip.compress(line)
            path.write_bytes(raw)
            chunk = dict(file=path.name, rows=1, sha256_gz=bridge.digest(raw), sha256_plain=bridge.digest(line))
            proposal = dict(parts=[dict(chunks=[chunk])])
            def check(a, r):
                return bridge.check_candidate(path.parent, proposal, a, r)
            self.assertEqual(check(set(), set()), 1)
            for acc, reporter in (({"acc"}, set()), (set(), {"reporter"})):
                with self.assertRaisesRegex(ValueError, "held"):
                    check(acc, reporter)
            chunk["rows"] = 2
            with self.assertRaisesRegex(ValueError, "chunk drift"):
                check(set(), set())
            path.write_bytes(raw + b"x")
            with self.assertRaisesRegex(ValueError, "input moved"):
                check(set(), set())
