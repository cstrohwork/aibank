#!/usr/bin/env python3
"""Verify a local staging export against its independently reviewed audit digest."""

import argparse
from decimal import InvalidOperation
import json
from pathlib import Path

from materialize_ownership_d1 import stage_checksum_text, stage_files
from verify_ownership_d1_readback import MAX_PAGE_SIZE, audit_pages, read_audit


def verify_export(directory, pin, max_chunk_bytes=None):
    if max_chunk_bytes is not None and max_chunk_bytes < 1:
        raise ValueError("staging chunk byte budget must be positive")
    audit = read_audit(directory / "audit.json", pin)
    audit_pages(audit, MAX_PAGE_SIZE)
    expected = stage_files(audit, pin, max_chunk_bytes)
    actual_names = {path.name for path in directory.glob("stage*.sql")}
    if actual_names != expected.keys():
        raise ValueError("staging file set does not match the reviewed audit and chunk budget")
    for name, data in expected.items():
        if (directory / name).read_bytes() != data:
            raise ValueError(f"staging SQL differs from the reviewed audit: {name}")
    checksum_path = directory / "stage.sha256"
    if max_chunk_bytes is not None:
        if checksum_path.read_text(encoding="ascii") != stage_checksum_text(pin, expected):
            raise ValueError("staging checksum list differs from the verified export")
    elif checksum_path.exists():
        raise ValueError("single-file staging export has an unexpected checksum list")
    sizes = [len(data) for data in expected.values()]
    return {
        "release_id": "canonical-" + pin, "audit_sha256": pin,
        "rows": len(audit["rows"]), "files": list(expected),
        "sql_bytes": sum(sizes), "largest_file_bytes": max(sizes),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("audit_sha256")
    parser.add_argument("--max-chunk-bytes", type=int,
                        help="same chunk byte budget used to generate the numbered files")
    args = parser.parse_args()
    try:
        result = verify_export(args.directory, args.audit_sha256, args.max_chunk_bytes)
    except (OSError, KeyError, TypeError, ValueError, InvalidOperation) as error:
        parser.error(str(error))
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
