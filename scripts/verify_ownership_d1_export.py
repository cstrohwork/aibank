#!/usr/bin/env python3
"""Verify a local staging export against its independently reviewed audit digest."""

import argparse
from contextlib import closing
from decimal import InvalidOperation
import json
from pathlib import Path
import sqlite3

from materialize_ownership_d1 import stage_checksum_text, stage_files
from verify_ownership_d1_readback import MAX_PAGE_SIZE, audit_pages, read_audit, verify_audit_coverage


def verify_export(directory, pin, max_chunk_bytes=None, *, measure_sqlite=False, retained_audits=()):
    if max_chunk_bytes is not None and max_chunk_bytes < 1:
        raise ValueError("staging chunk byte budget must be positive")
    audit = read_audit(directory / "audit.json", pin)
    audit_pages(audit, MAX_PAGE_SIZE)
    verify_audit_coverage(audit)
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
    receipt = {
        "release_id": "canonical-" + pin, "audit_sha256": pin,
        "rows": len(audit["rows"]), "files": list(expected),
        "sql_bytes": sum(sizes), "largest_file_bytes": max(sizes),
    }
    if measure_sqlite or retained_audits:
        receipt["local_sqlite"] = sqlite_footprint(expected, pin, retained_audits)
    return receipt


def sqlite_footprint(candidate, candidate_pin, retained_audits):
    scripts = Path(__file__).parent
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript((scripts / "ownership_d1_pilot.sql").read_text())
        seen = {candidate_pin}
        for path, pin in retained_audits:
            if pin in seen:
                raise ValueError("footprint inputs must identify distinct audited releases")
            seen.add(pin)
            audit = read_audit(Path(path), pin)
            audit_pages(audit, MAX_PAGE_SIZE)
            # Some historical audit files predate the canonical release header.
            audit.setdefault("manifest_sha256", pin)
            audit.setdefault("release_date", audit["period"])
            db.executescript(stage_files(audit, pin, None)["stage.sql"].decode("utf-8"))
        page_size = db.execute("PRAGMA page_size").fetchone()[0]
        before_pages = db.execute("PRAGMA page_count").fetchone()[0]
        before_rows = db.execute("SELECT count(*) FROM ownership_positions").fetchone()[0]
        db.executescript((scripts / "ownership_d1_page_indexes.sql").read_text())
        indexed_pages = db.execute("PRAGMA page_count").fetchone()[0]
        for data in candidate.values():
            db.executescript(data.decode("utf-8"))
        after_pages = db.execute("PRAGMA page_count").fetchone()[0]
        after_rows = db.execute("SELECT count(*) FROM ownership_positions").fetchone()[0]
        for data in candidate.values():
            db.executescript(data.decode("utf-8"))
        replay_pages = db.execute("PRAGMA page_count").fetchone()[0]
        replay_rows = db.execute("SELECT count(*) FROM ownership_positions").fetchone()[0]
        return {
            "page_size": page_size, "retained_rows": before_rows, "total_rows": after_rows,
            "retained_bytes": before_pages * page_size, "total_bytes": after_pages * page_size,
            "page_index_growth_bytes": (indexed_pages - before_pages) * page_size,
            "candidate_growth_bytes": (after_pages - indexed_pages) * page_size,
            "replay_added_rows": replay_rows - after_rows,
            "replay_growth_bytes": (replay_pages - after_pages) * page_size,
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("audit_sha256")
    parser.add_argument("--max-chunk-bytes", type=int,
                        help="same chunk byte budget used to generate the numbered files")
    parser.add_argument("--measure-sqlite", action="store_true", help="rehearse storage locally")
    parser.add_argument("--retained-audit", action="append", nargs=2, default=[], metavar=("FILE", "SHA256"),
                        help="include a retained audited generation in the local rehearsal; repeat as needed")
    args = parser.parse_args()
    try:
        result = verify_export(args.directory, args.audit_sha256, args.max_chunk_bytes,
                               measure_sqlite=args.measure_sqlite, retained_audits=args.retained_audit)
    except (OSError, KeyError, TypeError, ValueError, InvalidOperation, sqlite3.Error) as error:
        parser.error(str(error))
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
