"""Run directly with the extracted firm111 directory."""
from collections import Counter
from datetime import datetime
from decimal import Decimal
import gzip
from pathlib import Path
import re
import sys
import unittest
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import firm_attribution_scope111 as app

ROOT = None


class Attribution(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if ROOT is None:
            raise unittest.SkipTest("run with the restricted firm111 evidence")
        cls.packet = app.build(ROOT)
        cls.rows = cls.packet["attribution"]
        cls.reports = cls.packet["filings"]

    def test_ordinal_coverage(self):
        self.assertEqual(app.sha(app.encode(self.packet)),
                         "218edd766844e87725413b799d1020394d016549b05e56e620764d500d4e46c0")
        self.assertEqual(len(self.rows), 1002)
        self.assertEqual(len({(r["accession"], r["source_row"]) for r in self.rows}), 1002)
        self.assertEqual(self.packet["missing_periods"], ["2026-03-31"])
        self.assertEqual(len(self.packet["exceptions"]), 97)
        self.assertEqual(Counter(k for r in self.rows for k in r["line_holds"]),
                         {"included_manager_reference": 19, "reported_zero_value": 77,
                          "voting_authority_mismatch": 4, "unresolved_security_identifier": 1})
        bad, = [r for r in self.rows if r["security_id"] is None]
        self.assertEqual((bad["accession"][-3:], bad["source_row"], bad["tuple_sha256"]), ("013", 90, None))

    def test_no_partial_grant_or_rollup(self):
        self.assertFalse(self.packet["admitted"] or self.packet["production"] or self.packet["exportable"])
        references = Counter()
        for r in self.rows:
            self.assertEqual(r["reporter_id"], app.OWNER)
            self.assertEqual(r["status"], "original")
            self.assertFalse(r["admitted"])
            f = self.reports[r["accession"]]
            self.assertEqual(r["report_holds"], ["included_manager_nonstandalone"]
                             if f["managers"] else ["unit_scale_review"])
            x = r["attribution"]
            if x["discretion"] == "OTR":
                self.assertEqual(app.sha(app.encode(x["included_manager_id"])),
                                 "fb84db1308df0cbd5fc9af663c1cc36a504fed9606089959449a7815ac4dbef0")
                self.assertEqual(f["managers"][x["sequence"]]["manager_id"], x["included_manager_id"])
                references[f["portfolio_date"]] += 1
            else:
                self.assertIsNone(x["sequence"])
                self.assertIsNone(x["included_manager_id"])
        self.assertEqual(references, {"2025-09-30": 5, "2025-12-31": 10, "2026-06-30": 4})

    def test_vote_exceptions_from_originals(self):
        excess = {}
        for a, f in self.reports.items():
            raw = gzip.decompress((ROOT/"raw"/(a+".txt.gz")).read_bytes())
            table = ET.fromstring(raw.rsplit(b"<XML>", 1)[1].split(b"</XML>")[0].strip())
            group = [x for x in self.rows if x["accession"] == a]
            self.assertEqual(app.sha(app.encode(group)), f["ordinal_sha256"])
            for j, (xml, row) in enumerate(zip(table, group, strict=True), 1):
                votes = [x.text.strip() for x in xml.find("{*}votingAuthority")]
                shares = Decimal(xml.findtext(".//{*}sshPrnamt"))
                self.assertEqual(votes, row["as_filed"]["votes"])
                delta = sum(map(Decimal, votes))-shares
                self.assertEqual(delta, Decimal(row["attribution"]["votes_minus_shares"]))
                self.assertEqual(bool(delta), "voting_authority_mismatch" in row["line_holds"])
                if delta:
                    self.assertEqual(f["portfolio_date"], "2026-06-30")
                    self.assertEqual(Decimal(votes[0]), shares)
                    self.assertEqual(Decimal(votes[1]), delta)
                    excess[j] = delta
        self.assertEqual(sorted(excess), [82, 86, 93, 112])
        self.assertEqual(app.sha(app.encode({j: str(v) for j, v in excess.items()})),
                         "65df68b55d73a7c85c28cfd80903b166b14a3e13a4bd6b5cda092137e844420e")

    def test_no_acceptance_leakage(self):
        crossing = set()
        for a, f in self.reports.items():
            for key in ("first_public_filed_on", "latest_public_update_on", "position_effective_date", "trade_date"):
                self.assertIsNone(f[key])
            raw = gzip.decompress((ROOT/"raw"/(a+".txt.gz")).read_bytes()).decode()
            accepted = datetime.fromisoformat(f["sec_accepted_at"])
            self.assertIn("<ACCEPTANCE-DATETIME>"+accepted.strftime("%Y%m%d%H%M%S"), raw)
            day = f["official_filing_date"]
            self.assertEqual(re.search(r"FILED AS OF DATE:\s*(\d+)", raw)[1], day.replace("-", ""))
            if f["cross_day"]:
                self.assertLess(accepted.date().isoformat(), day)
                crossing.add(a[-3:])
        self.assertEqual(crossing, {"009", "013"})

    def test_veto_bad_manager_map(self):
        sample = next(x["as_filed"] for x in self.rows if x["as_filed"]["other_manager"])
        with self.assertRaisesRegex(ValueError, "unresolved manager"):
            app.attribution(sample, {})
        with self.assertRaisesRegex(ValueError, "unresolved discretion"):
            app.attribution(dict(sample, other_manager=None), {})
        with self.assertRaisesRegex(ValueError, "vote literal"):
            app.attribution(dict(sample, discretion="SOLE", other_manager=None, votes=[]), {})


if __name__ == "__main__":
    ROOT = Path(sys.argv.pop(1))
    unittest.main(verbosity=2)
