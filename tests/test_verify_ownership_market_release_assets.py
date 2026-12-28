from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from verify_ownership_market_release_assets import verify


class VerifyOwnershipMarketReleaseTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.downloads = self.root / "downloads"
        self.downloads.mkdir()
        self.build = self.root / "build.json"
        self.inventory = self.root / "inventory.json"
        self.asset = self.downloads / "r-01.json.gz"
        self.asset.write_bytes(b"abc")
        self.candidate = {"tag": "candidate", "assets": {self.asset.name: {
            "bytes": 3, "sha256": sha256(b"abc").hexdigest()
        }}}
        self.build.write_text(json.dumps(self.candidate))
        self.manifest = self.downloads / "manifest.json"
        self.manifest.write_bytes(self.build.read_bytes())
        self.pin = sha256(self.build.read_bytes()).hexdigest()
        self.assets = [{"name": p.name, "size": p.stat().st_size} for p in self.downloads.iterdir()]
        self.write_inventory()

    def write_inventory(self):
        self.inventory.write_text(json.dumps({"assets": self.assets}))

    def verify(self):
        return verify(self.build, self.pin, self.inventory, self.downloads)

    def test_exact_downloaded_bytes_match_the_build(self):
        self.assertEqual(self.verify(), {"tag": "candidate", "manifest_sha256": self.pin,
                                        "verified_asset_files": 2, "verified_asset_bytes": 3 + self.build.stat().st_size})

    def test_same_size_substitution_and_stale_manifest_fail(self):
        self.asset.write_bytes(b"def")
        with self.assertRaisesRegex(ValueError, "asset digest differs: r-01.json.gz"):
            self.verify()
        self.asset.write_bytes(b"abc")
        self.manifest.write_bytes(self.build.read_bytes().replace(b"candidate", b"incorrect"))
        with self.assertRaisesRegex(ValueError, "asset digest differs: manifest.json"):
            self.verify()

    def test_omission_and_extra_asset_fail_even_when_inventory_matches(self):
        self.asset.unlink()
        with self.assertRaisesRegex(ValueError, "file set differs"):
            self.verify()
        self.asset.write_bytes(b"abc")
        (self.downloads / "extra.gz").write_bytes(b"abc")
        with self.assertRaisesRegex(ValueError, "file set differs"):
            self.verify()

    def test_duplicate_metadata_entries_and_changed_build_pin_fail(self):
        self.assets.append(self.assets[0])
        self.write_inventory()
        with self.assertRaisesRegex(ValueError, "asset inventory differs"):
            self.verify()
        self.assets.pop()
        self.write_inventory()
        self.build.write_bytes(self.build.read_bytes().replace(b"candidate", b"incorrect"))
        with self.assertRaisesRegex(ValueError, "verification pin"):
            self.verify()


if __name__ == "__main__":
    unittest.main()
