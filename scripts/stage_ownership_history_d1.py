#!/usr/bin/env python3
"""Prepare immutable provenance for an audited historical D1 release without enabling it."""

import argparse
from datetime import date, timedelta
from hashlib import sha256
import json

from materialize_ownership_d1 import publish_stage, sql_literal, stage_chunks
from ownership_store import knowledge_date_sql
from query_ownership_position_history import UTC_EPOCH, position_history
from verify_ownership_d1_readback import POSITION_COLUMNS, audit_pages, read_audit, verify_audit_coverage
from verify_ownership_snapshot import open_snapshot_reader


def quoted(value):
    if value is None:
        return "NULL"
    return sql_literal(value.isoformat() if isinstance(value, date) else value)


def evidence_digest(fields):
    canonical = [value.isoformat() if isinstance(value, date) else value for value in fields]
    return sha256(json.dumps(canonical, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


SOURCE_DATE_COLUMNS = (
    "accepted_at", "knowledge_date", "source_revision", "normalized_sha256",
    "initial_public_filing_date", "initial_public_filing_accession", "last_position_update_filing_date",
)


def history_rows(db, audit, cutoff):
    period = date.fromisoformat(audit["period"])
    filings = {accession: (accepted, revision, digest, filed, source, knowledge)
               for accession, accepted, revision, digest, filed, source, knowledge in db.execute(f"""
        SELECT f.accession, epoch_us(f.accepted_at), revision, normalized_sha256, filing_date, source_url,
               {knowledge_date_sql('f.')}
        FROM filings f
        WHERE report_date=? AND f.accession IN (SELECT unnest(?))
    """, [period, list(audit["accepted_at_epoch_us"])]).fetchall()}
    instants = {accession: filing[0] for accession, filing in filings.items()}
    if instants != audit["accepted_at_epoch_us"]:
        raise ValueError("staged acceptance instants differ from pinned source")
    histories = {}
    for position in audit["rows"]:
        lane, security, reporter, _, _, shares, value, accession, ordinal, filed_text, url = position
        accepted, revision, digest, filed, source, knowledge = filings[accession]
        if (knowledge is None or knowledge > cutoff or filed.isoformat() != filed_text or url != source
                or digest != audit["filings"][accession]):
            raise ValueError(f"staged publication evidence differs for {accession}")
        key = lane, reporter, security
        if key not in histories:
            histories[key] = position_history(db, *key, period, known_through=cutoff)["latest"]
        event = histories[key]
        if event is None or not any(
                row["accession"] == accession and row["source_row"] == ordinal
                and row["shares"] == shares and row["value_usd"] == value for row in event["positions"]):
            raise ValueError(f"staged position does not match pinned history for {accession}/{ordinal}")
        accepted_at = UTC_EPOCH + timedelta(microseconds=accepted)
        yield position, (accepted_at.isoformat(), knowledge, revision, digest,
                         event["initial_public_filing_date"], event["initial_public_filing_accession"],
                         event["last_position_update_filing_date"])


def stage(snapshot, audit_path, audit_pin, output, *, view, max_rows, max_chunk_bytes):
    audit = read_audit(audit_path, audit_pin)
    if not 0 < len(audit["rows"]) <= max_rows or max_chunk_bytes < 1:
        raise ValueError("historical sidecar exceeds the declared batch budget")
    audit_pages(audit, 250)
    verify_audit_coverage(audit)
    if "known_through" not in audit or view not in {"knowledge_as_of", "latest_restated"}:
        raise ValueError("history sidecar requires a knowledge-date D1 audit and a supported view")
    cutoff = date.fromisoformat(audit["known_through"])
    release = "canonical-" + audit_pin
    release_sql = quoted(release)
    metadata = evidence_digest((release, audit["period"], view, cutoff, audit["manifest_sha256"], audit_pin))
    pinned = (
        f"release_id={release_sql} AND audit_sha256={quoted(audit_pin)}"
        f" AND source_database_sha256={quoted(audit['manifest_sha256'])} AND status='staged'"
        f" AND report_period={quoted(audit['period'])}"
    )
    staged = f"EXISTS (SELECT 1 FROM ownership_releases WHERE {pinned})"

    def statements(db):
        values = ",".join(map(quoted, (release, view, cutoff, 0)))
        # A NULL in the required digest aborts invalid or conflicting replay.
        yield ("INSERT INTO ownership_history_releases SELECT " + values
               + f",CASE WHEN {staged} THEN {quoted(metadata)} ELSE NULL END "
               + "ON CONFLICT(release_id) DO UPDATE SET metadata_sha256=NULL "
               + "WHERE enabled<>0 OR view_name<>excluded.view_name OR cutoff_date<>excluded.cutoff_date "
               + "OR metadata_sha256<>excluded.metadata_sha256;")
        disabled = (f"EXISTS (SELECT 1 FROM ownership_history_releases WHERE release_id={release_sql}"
                    f" AND view_name={quoted(view)} AND cutoff_date={quoted(cutoff)} AND enabled=0"
                    f" AND metadata_sha256={quoted(metadata)})")
        for position, dates in history_rows(db, audit, cutoff):
            lane, accession, ordinal = position[0], position[7], position[8]
            values = ",".join(map(quoted, (release, lane, accession, ordinal, *dates)))
            matches = " AND ".join(f"{column} IS {quoted(value)}"
                                   for column, value in zip(POSITION_COLUMNS, position))
            present = (f"EXISTS (SELECT 1 FROM ownership_positions WHERE release_id={release_sql}"
                       f" AND {matches})")
            row_hash = evidence_digest((metadata, *position, *dates))
            differs = " OR ".join(f"{column} IS NOT excluded.{column}"
                                  for column in (*SOURCE_DATE_COLUMNS, "position_evidence_sha256"))
            yield ("INSERT INTO ownership_history_source_dates SELECT " + values
                   + f",CASE WHEN {staged} AND {disabled} AND {present} THEN {quoted(row_hash)} ELSE NULL END "
                   + "ON CONFLICT(release_id,lane,accession,source_row) DO UPDATE SET position_evidence_sha256=NULL "
                   + f"WHERE {differs};")

    with open_snapshot_reader(snapshot, audit["manifest_sha256"]) as db:
        if view == "latest_restated" and (
            cutoff.isoformat() != audit["release_date"] or db.execute(f"""
                SELECT EXISTS (SELECT 1 FROM filings f WHERE report_date=?
                      AND ({knowledge_date_sql('f.')} > ? OR accepted_at IS NULL))
            """, [date.fromisoformat(audit["period"]), cutoff]).fetchone()[0]
        ):
            raise ValueError("latest-restated requires the latest complete knowledge day at the snapshot pin")
        files = {f"history-{i:08d}.sql": chunk
                 for i, chunk in enumerate(stage_chunks(statements(db), max_chunk_bytes), start=1)}
    receipt = {"release_id": release, "view": view, "source_cutoff_date": cutoff.isoformat(),
               "source_database_sha256": audit["manifest_sha256"], "audit_sha256": audit_pin,
               "metadata_sha256": metadata,
               "source_rows": len(audit["rows"]), "enabled": False,
               "files": {name: sha256(content).hexdigest() for name, content in files.items()}}
    files["history-audit.json"] = (json.dumps(receipt, sort_keys=True, indent=2) + "\n").encode()
    publish_stage(output, files)
    return receipt


def main():
    from pathlib import Path

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("audit", type=Path)
    parser.add_argument("audit_sha256")
    parser.add_argument("output", type=Path)
    parser.add_argument("--view", required=True, choices=("knowledge_as_of", "latest_restated"))
    parser.add_argument("--max-rows", required=True, type=int)
    parser.add_argument("--max-chunk-bytes", required=True, type=int)
    args = parser.parse_args()
    receipt = stage(args.snapshot, args.audit, args.audit_sha256, args.output, view=args.view,
                    max_rows=args.max_rows, max_chunk_bytes=args.max_chunk_bytes)
    print(json.dumps(receipt, sort_keys=True))


if __name__ == "__main__":
    main()
