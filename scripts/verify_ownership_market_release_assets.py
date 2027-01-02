#!/usr/bin/env python3
"""Verify every retrieved release file against the pinned ownership build manifest."""
import argparse
from hashlib import file_digest, sha256
import json
from pathlib import Path
import re


def verify(manifest_path, pin, inventory_path, downloaded):
    contents = manifest_path.read_bytes()
    if sha256(contents).hexdigest() != pin:
        raise ValueError("ownership build manifest differs from its verification pin")
    manifest = json.loads(contents)
    expected = {"manifest.json": (len(contents), pin)}
    for name, descriptor in manifest["assets"].items():
        if name in expected or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]*", name):
            raise ValueError(f"invalid ownership asset name: {name}")
        size, digest = descriptor["bytes"], descriptor["sha256"]
        if type(size) is not int or size <= 0 or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError(f"invalid ownership asset descriptor: {name}")
        expected[name] = (size, digest)
    if len(expected) <= 1:
        raise ValueError("ownership release has no position assets")
    assets = json.loads(inventory_path.read_bytes())["assets"]
    inventory = {a["name"]: a["size"] for a in assets}
    if len(inventory) != len(assets) or inventory != {n: size for n, (size, _) in expected.items()}:
        raise ValueError("ownership release asset inventory differs from the verified build")
    paths = {p.name: p for p in downloaded.iterdir()}
    if paths.keys() != expected.keys():
        raise ValueError("downloaded ownership asset file set differs from the verified build")
    for name, (size, expected_sha) in sorted(expected.items()):
        path = paths[name]
        if path.is_symlink() or not path.is_file() or path.stat().st_size != size:
            raise ValueError(f"downloaded ownership asset type or size differs: {name}")
        with path.open("rb") as stream:
            actual_sha = file_digest(stream, "sha256").hexdigest()
        if actual_sha != expected_sha:
            raise ValueError(f"downloaded ownership asset digest differs: {name}")
    return {"tag": manifest["tag"], "manifest_sha256": pin, "verified_asset_files": len(expected),
            "verified_asset_bytes": sum(size for size, _ in expected.values())}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest_path", type=Path)
    parser.add_argument("manifest_sha256")
    parser.add_argument("inventory_path", type=Path)
    parser.add_argument("downloaded", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.manifest_path, args.manifest_sha256, args.inventory_path, args.downloaded),
                     sort_keys=True))


if __name__ == "__main__":
    main()
