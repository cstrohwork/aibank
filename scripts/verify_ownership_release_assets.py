"""Verify ownership publish assets against the manifest and persisted GitHub digests."""

import argparse
from hashlib import file_digest, sha256
import json
from pathlib import Path
import re


ASSET_NAME = re.compile(r"(?:catalog\.json\.gz|[sr]-[0-9a-f][0-3]\.json\.gz|ownership-(?:firm|fund)\.parquet)")
SHA256 = re.compile(r"[0-9a-f]{64}")
REQUIRED = {"catalog.json.gz", "ownership-firm.parquet", "ownership-fund.parquet"}


def expected_assets(manifest_bytes):
    manifest = json.loads(manifest_bytes)
    assets = manifest["assets"]
    if manifest["schema_version"] != 1 or not isinstance(assets, dict) or not REQUIRED <= assets.keys():
        raise ValueError("invalid ownership release manifest")
    expected = {"manifest.json": (len(manifest_bytes), "sha256:" + sha256(manifest_bytes).hexdigest())}
    for name, descriptor in assets.items():
        size, digest = descriptor["bytes"], descriptor["sha256"]
        if (not ASSET_NAME.fullmatch(name) or type(size) is not int or size < 1
                or not SHA256.fullmatch(digest)):
            raise ValueError(f"invalid public asset descriptor: {name}")
        expected[name] = (size, "sha256:" + digest)
    return expected


def verify_directory(directory, expected):
    if {path.name for path in directory.iterdir()} != expected.keys():
        raise ValueError("publish directory contains missing or unlisted assets")
    for name, (size, digest) in expected.items():
        path = directory / name
        if path.is_symlink() or not path.is_file() or path.stat().st_size != size:
            raise ValueError(f"local asset size or type differs: {name}")
        with path.open("rb") as stream:
            if "sha256:" + file_digest(stream, "sha256").hexdigest() != digest:
                raise ValueError(f"local asset digest differs: {name}")


def verify_inventory(pages, expected):
    if not isinstance(pages, list) or not pages or any(not isinstance(page, list) for page in pages):
        raise ValueError("expected paginated GitHub release asset inventory")
    received = set()
    for page in pages:
        for asset in page:
            name = asset["name"]
            if name in received or name not in expected:
                raise ValueError(f"unexpected or duplicate stored asset: {name}")
            if asset["state"] != "uploaded" or (asset["size"], asset.get("digest")) != expected[name]:
                raise ValueError(f"stored asset differs from reviewed size, digest or upload state: {name}")
            received.add(name)
    if received != expected.keys():
        raise ValueError("stored asset inventory is incomplete")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--directory", type=Path, help="verify local directory before upload")
    mode.add_argument("--inventory", type=Path, help="verify REST asset pages after upload")
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    try:
        expected = expected_assets(args.manifest.read_bytes())
        if args.directory is not None:
            verify_directory(args.directory, expected)
        else:
            verify_inventory(json.loads(args.inventory.read_bytes()), expected)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))
    print(json.dumps({"verified_assets": len(expected), "verified_bytes": sum(n for n, _ in expected.values())}))


if __name__ == "__main__":
    main()
