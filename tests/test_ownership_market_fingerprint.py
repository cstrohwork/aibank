"""Release identity must track changes in the market build inputs."""

import hashlib
from pathlib import Path
from shutil import copyfile
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
try:
    import build_ownership_market as market
except ModuleNotFoundError as error:
    if error.name != "duckdb":
        raise
    raise unittest.SkipTest("DuckDB is required for the market archive builder") from error


class MarketFingerprintTests(unittest.TestCase):
    def test_every_dependency_change_invalidates_the_active_generation(self):
        with TemporaryDirectory() as tmp:
            scripts = Path(tmp)
            for name in market.MARKET_BUILD_INPUTS:
                copyfile(SCRIPTS / name, scripts / name)

            with patch.object(market, "__file__", str(scripts / "build_ownership_market.py")):
                tree = "0" * 40
                active = market.build_fingerprint(tree)
                legacy = hashlib.sha256(
                    (tree + ":" + market.digest(scripts / "build_ownership_market.py")).encode()
                ).hexdigest()
                for name in market.MARKET_BUILD_INPUTS:
                    with self.subTest(dependency=name):
                        path = scripts / name
                        previous = path.read_bytes()
                        path.write_bytes(previous + b"\n")
                        self.assertNotEqual(market.build_fingerprint(tree), active)
                        if name != "build_ownership_market.py":
                            # The old publisher would have skipped every helper-only change.
                            old = hashlib.sha256(
                                (tree + ":" + market.digest(scripts / "build_ownership_market.py")).encode()
                            ).hexdigest()
                            self.assertEqual(old, legacy)
                        path.write_bytes(previous)
                        self.assertEqual(market.build_fingerprint(tree), active)

    def test_archive_and_engine_changes_invalidate_the_active_generation(self):
        first_tree = "0" * 40
        current = market.build_fingerprint(first_tree)
        self.assertNotEqual(market.build_fingerprint("1" * 40), current)
        with patch.object(market.duckdb, "__version__", market.duckdb.__version__ + "-fixture"):
            self.assertNotEqual(market.build_fingerprint(first_tree), current)
        self.assertEqual(market.build_fingerprint(first_tree), current)

    def test_integrating_and_changing_fund_identity_changes_generation(self):
        with TemporaryDirectory() as tmp:
            scripts = Path(tmp)
            for name in market.MARKET_BUILD_INPUTS:
                copyfile(SCRIPTS / name, scripts / name)
            with patch.object(market, "__file__", str(scripts / "build_ownership_market.py")):
                tree = "0" * 40
                absent = market.build_fingerprint(tree)
                helper = scripts / "ownership_fund_lei.py"
                helper.write_bytes(b"# reviewed identity logic\n")
                first = market.build_fingerprint(tree)
                helper.write_bytes(b"# successor logic\n")
                second = market.build_fingerprint(tree)
                self.assertEqual(len({absent, first, second}), 3)
                helper.unlink()
                self.assertEqual(market.build_fingerprint(tree), absent)

    def test_publish_workflow_watches_and_uses_all_build_inputs(self):
        workflow = (SCRIPTS.parent / ".github/workflows/publish-ownership-market.yml").read_text()
        for name in market.MARKET_BUILD_INPUTS + market.MARKET_INTEGRATION_INPUTS:
            with self.subTest(dependency=name):
                self.assertIn(f"      - 'scripts/{name}'\n", workflow)
        self.assertIn("from build_ownership_market import build_fingerprint", workflow)
        self.assertIn("fingerprint=build_fingerprint(sys.argv[1])", workflow)


if __name__ == "__main__":
    unittest.main()
