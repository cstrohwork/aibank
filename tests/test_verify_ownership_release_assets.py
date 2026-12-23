from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from verify_ownership_release_assets import expected_assets, verify_directory, verify_inventory


class OwnershipReleaseAssetsTests(unittest.TestCase):
    def setUp(self):
        self.files = {name: name.encode() for name in
                      ("catalog.json.gz", "s-00.json.gz", "r-00.json.gz",
                       "ownership-firm.parquet", "ownership-fund.parquet")}
        self.manifest = json.dumps({
            "schema_version": 1,
            "assets": {name: {"bytes": len(data), "sha256": sha256(data).hexdigest()}
                       for name, data in self.files.items()},
        }).encode()
        self.files["manifest.json"] = self.manifest
        self.expected = expected_assets(self.manifest)
        records = [dict(name=name, size=size, digest=digest, state="uploaded")
                   for name, (size, digest) in self.expected.items()]
        self.pages = [records[:3], records[3:]]

    def test_reconciles_all_pages_and_manifest_bytes(self):
        verify_inventory(self.pages, self.expected)
        self.assertEqual(self.expected["manifest.json"][1], "sha256:" + sha256(self.manifest).hexdigest())

    def test_rejects_missing_digest_same_size_wrong_digest_and_incomplete_upload(self):
        for fields in ({"digest": None}, {"digest": "sha256:" + "a" * 64}, {"state": "starter"}):
            with self.subTest(fields=fields), self.assertRaisesRegex(ValueError, "stored asset differs"):
                verify_inventory([[{**self.pages[0][0], **fields}, *self.pages[0][1:]], self.pages[1]],
                                 self.expected)

    def test_rejects_missing_extra_or_duplicate_inventory(self):
        with self.assertRaisesRegex(ValueError, "inventory is incomplete"):
            verify_inventory(self.pages[:1], self.expected)
        for record in (self.pages[0][0], {**self.pages[0][0], "name": "private-audit.json"}):
            with self.subTest(record=record), self.assertRaisesRegex(ValueError, "unexpected or duplicate"):
                verify_inventory([*self.pages, [record]], self.expected)

    def test_directory_excludes_unlisted_files_and_same_size_corruption(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            for name, data in self.files.items():
                (root / name).write_bytes(data)
            verify_directory(root, self.expected)
            extra = root / "private-audit.json"
            extra.write_bytes(b"private")
            with self.assertRaisesRegex(ValueError, "unlisted assets"):
                verify_directory(root, self.expected)
            extra.unlink()
            p = root / "s-00.json.gz"
            p.write_bytes(b"x" * p.stat().st_size)
            with self.assertRaisesRegex(ValueError, "local asset digest differs"):
                verify_directory(root, self.expected)


if __name__ == "__main__":
    unittest.main()
