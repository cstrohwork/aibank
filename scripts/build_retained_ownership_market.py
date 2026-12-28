#!/usr/bin/env python3
"""Build a deletion-only ownership draft from an exact, published generation."""
import argparse
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

import duckdb

from build_ownership_market import assets, digest, read_firm_role_holds


def native_manifest(path, expected_sha):
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != expected_sha or not raw.endswith(b"\n"):
        raise ValueError("native predecessor manifest pin mismatch")
    return json.loads(raw), sha256(raw[:-1]).hexdigest()


def prepare_positions(db, predecessor, source_holds, prior):
    for lane in ("firm", "fund"):
        name = f"ownership-{lane}.parquet"
        asset = predecessor / name
        descriptor = prior["assets"][name]
        if asset.stat().st_size != descriptor["bytes"] or digest(asset) != descriptor["sha256"]:
            raise ValueError(f"predecessor position asset mismatch: {lane}")
        db.read_parquet(str(asset)).create_view(f"prior_{lane}")
        actual = db.execute(f"SELECT count(*) FROM prior_{lane}").fetchone()[0]
        if actual != prior["published"][lane]["position_rows"] or actual != descriptor["rows"]:
            raise ValueError(f"predecessor position count mismatch: {lane}")

    db.execute("CREATE TABLE held (accession VARCHAR PRIMARY KEY)")
    db.executemany("INSERT INTO held VALUES (?)", [(accession,) for accession in source_holds])
    affected = dict(db.execute("""
        SELECT accession,count(*) FROM prior_firm JOIN held USING (accession) GROUP BY accession
    """).fetchall())
    if not affected or any(count > source_holds[accession] for accession, count in affected.items()):
        raise ValueError("served role hold exceeds its source denominator or would remove no rows")
    if db.execute("SELECT EXISTS (SELECT 1 FROM prior_fund JOIN held USING (accession))").fetchone()[0]:
        raise ValueError("firm role hold overlaps fund positions")
    db.execute("""
        CREATE TABLE market_positions AS
        SELECT f.* FROM prior_firm f ANTI JOIN held USING (accession)
        UNION ALL SELECT * FROM prior_fund
    """)
    return affected


def build(predecessor, prior_pin, hold_manifest, hold_pin, candidate_pin, output):
    prior, worker_pin = native_manifest(predecessor / "manifest.json", prior_pin)
    period = date.fromisoformat(prior["report_period"])
    holds, _ = read_firm_role_holds(hold_manifest, hold_pin, period)
    source_holds = {accession: count for accession, (_, count) in holds.items()}
    total_source = sum(source_holds.values())
    if output.exists() or output.is_symlink():
        raise ValueError("candidate output already exists")

    with TemporaryDirectory(dir=output.parent, prefix=".ownership-retained-") as work:
        work = Path(work)
        candidate = work / "assets"
        candidate.mkdir()
        with duckdb.connect(str(work / "stage.duckdb")) as db:
            db.execute("SET memory_limit='1GB'")
            db.execute("SET threads=4")
            affected = prepare_positions(db, predecessor, source_holds, prior)
            removed = sum(affected.values())
            published = {
                lane: {"position_rows": n, "security_count": securities,
                       "reporter_count": reporters, "filing_count": filings}
                for lane, n, securities, reporters, filings in db.execute("""
                    SELECT lane,count(*),count(DISTINCT security_id),
                           count(DISTINCT reporter_id),count(DISTINCT accession)
                    FROM market_positions GROUP BY lane
                """).fetchall()
            }
            if (published["firm"]["position_rows"] != prior["published"]["firm"]["position_rows"] - removed
                    or published["fund"] != prior["published"]["fund"]):
                raise ValueError("retained firm or fund count mismatch")
            descriptors = assets(db, candidate, {"published": published})
            securities = db.execute("SELECT count(DISTINCT security_id) FROM market_positions").fetchone()[0]

        # The fund relation is retained in full. Keep the exact previously hosted encoding.
        fund = "ownership-fund.parquet"
        shutil.copyfile(predecessor / fund, candidate / fund)
        descriptors[fund] = prior["assets"][fund]
        fingerprint = sha256(f"bounded-retained-role-v1:{worker_pin}:{hold_pin}".encode()).hexdigest()
        outcomes = {**prior["outcomes_firm"], "published": published["firm"]["position_rows"],
                    "source_manager_role_hold": removed}
        if sum(outcomes.values()) != prior["source_rows"]["firm"]:
            raise ValueError("retained firm outcome reconciliation mismatch")
        correction = {
            "predecessor_tag": prior["tag"], "predecessor_manifest_sha256": worker_pin,
            "hold_manifest_sha256": hold_pin, "filings": len(source_holds),
            "source_rows_on_hold": total_source, "removed_served_rows": removed, "new_admitted_rows": 0,
        }
        manifest = {
            **prior, "tag": f"ownership-market-{period:%Y%m%d}-{fingerprint[:16]}",
            "build_fingerprint": fingerprint, "assets": descriptors, "published": published,
            "distinct_securities": securities, "retained_role_correction": correction,
            "scope": "Retained September reported positions with an explicit bounded source-role review hold; no new admissions.",
            "outcomes_firm": outcomes,
        }
        raw = (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode()
        if sha256(raw).hexdigest() != candidate_pin:
            raise ValueError("candidate bytes differ from the reviewed manifest pin")
        (candidate / "manifest.json").write_bytes(raw)
        candidate.rename(output)

    return {"candidate_tag": manifest["tag"], "candidate_manifest_sha256": candidate_pin,
            "native_predecessor_manifest_sha256": prior_pin, **correction,
            "removed_by_accession": affected,
            "unserved_by_accession": {a: n - affected.get(a, 0) for a, n in source_holds.items()
                                      if n != affected.get(a, 0)}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("predecessor", type=Path)
    parser.add_argument("native_predecessor_sha256")
    parser.add_argument("hold_manifest", type=Path)
    parser.add_argument("hold_sha256")
    parser.add_argument("candidate_sha256")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(build(args.predecessor, args.native_predecessor_sha256,
                           args.hold_manifest, args.hold_sha256, args.candidate_sha256,
                           args.output), sort_keys=True))


if __name__ == "__main__":
    main()
