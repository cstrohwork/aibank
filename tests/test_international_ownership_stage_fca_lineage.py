import argparse
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "international_ownership_stage", ROOT / "scripts" / "international_ownership_stage.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader
SPEC.loader.exec_module(MODULE)


FCA_HTML = b"""<!doctype html><html><body>
<p>London Stock Exchange Group PLC</p><p>08 December 2026</p>
<h1>TR-1: Standard form for notification of major holdings</h1>
<p>1. Issuer Details</p><p>ISIN</p><p>GB00B0SWJX34</p>
<p>Issuer Name</p><p>LONDON STOCK EXCHANGE GROUP PLC</p>
<p>3. Details of person subject to the notification obligation</p>
<p>Name</p><p>BlackRock, Inc.</p>
<p>5. Date on which the threshold was crossed or reached</p><p>04-Dec-2026</p>
<p>6. Date on which Issuer notified</p><p>07-Dec-2026</p>
<p>Resulting situation on the date on which threshold was crossed or reached</p>
<p>5.050000</p><p>2.790000</p><p>7.840000</p><p>37577278</p>
<p>Class/Type of shares ISIN code(if possible)</p><p>GB00B0SWJX34</p>
<p>24138668</p><p>5.050000</p><p>Sub Total 8.A</p>
</body></html>"""


class FcaLineageTests(unittest.TestCase):
    def test_amendment_lineage_is_preserved_and_replay_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "tr1.html"
            output = root / "out"
            source.write_bytes(FCA_HTML)
            args = argparse.Namespace(
                input_html=str(source),
                output_root=str(output),
                source_url="https://data.fca.org.uk/artefacts/NSM/RNS/test.html",
                source_record_id="fca-test-2026-12-08",
                publication_date="2026-12-08",
                latest_amendment_date="2026-12-15",
                retrieved_at="2027-01-01T05:00:00Z",
            )
            first = MODULE.stage_fca_html(args)
            second = MODULE.stage_fca_html(args)
            manifest = json.loads((first / "manifest.json").read_text())
            document = json.loads((first / "source_documents.jsonl").read_text())
            position = json.loads((first / "positions.jsonl").read_text())

        self.assertEqual(first, second)
        self.assertEqual(manifest["source"], "fca_nsm_tr1")
        self.assertEqual(manifest["counts"]["positions"], 1)
        self.assertFalse(manifest["canonical_merge_performed"])
        self.assertEqual(document["portfolio_as_of_date"], "2026-12-04")
        self.assertEqual(document["original_public_filing_date"], "2026-12-08")
        self.assertEqual(document["latest_position_specific_amendment_date"], "2026-12-15")
        self.assertEqual(document["coverage_type"], "threshold_disclosure_not_full_portfolio")
        self.assertEqual(position["latest_position_specific_amendment_date"], "2026-12-15")
        self.assertEqual(position["aggregation_eligibility"], "direct_disclosure_only_no_parent_rollup")
        self.assertIsNone(position["trade_date"])
        self.assertIsNone(position["native_currency"])


if __name__ == "__main__":
    unittest.main()
