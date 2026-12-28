#!/usr/bin/env python3
"""Read daily disclosure lineage for one SEC reporter and security in a pinned snapshot."""

import argparse
import csv
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import sys

from build_identity_master import cusip_valid
from materialize_ownership_d1 import additive_identity_change, select_positions
from ownership_store import knowledge_date_sql, revision_query
from read_ownership_shadow import csv_value
from verify_ownership_snapshot import open_snapshot_reader


UTC_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


BLOCKED_OUTCOMES = {
    "missing_baseline", "ambiguous_revision", "unverified_provenance",
    "ineligible_quantity_or_value", "ambiguous_additive_overlap",
    "multiple_same_source_instrument_lines", "unverified_share_class",
}

CSV_FIELDS = (
    "manifest_sha256", "lane", "reporter_id", "security_id", "portfolio_date", "view", "cutoff_date",
    "excluded_missing_acceptance", "event_filing_date", "knowledge_date", "status", "lineage_limits",
    "initial_public_filing_date", "initial_public_filing_accession", "first_public_filing_date",
    "last_position_update_filing_date", "latest_source_filing_date",
    "transaction_date", "source_accession", "source_row", "source_revision", "source_public_filing_date",
    "accepted_at", "shares", "value_usd", "source_url", "normalized_sha256", "event_filings",
)


def source_filing(row):
    accession, filed, accepted_us, revision, source, normalized_sha256 = row
    accepted = UTC_EPOCH + timedelta(microseconds=accepted_us) if accepted_us is not None else None
    return {
        "accession": accession,
        "public_filing_date": filed,
        "accepted_at": accepted,
        "revision": revision,
        "source_url": source,
        "normalized_sha256": normalized_sha256,
    }


def hold_incomplete_knowledge(event):
    return {**event,
            "status": "lineage_unresolved" if event["positions"] else "unresolved",
            "lineage_limits": [*event["lineage_limits"], "missing_acceptance_in_lineage"],
            "initial_public_filing_date": None,
            "initial_public_filing_accession": None,
            "first_public_filing_date": None,
            "last_position_update_filing_date": None}


def position_history(db, lane, reporter_id, security_id, portfolio_date, *, filed_through=None,
                     known_through=None):
    """Replay official filing days or conservative knowledge days for one position."""
    if lane not in {"firm", "fund"}:
        raise ValueError("ownership lane must be firm or fund")
    if not security_id.startswith("cusip:") or not cusip_valid(security_id[6:]) or security_id == "cusip:000000000":
        raise ValueError("a canonical SEC CUSIP security ID is required")

    if filed_through is not None and known_through is not None:
        raise ValueError("choose either filing date or knowledge date")
    knowledge = known_through is not None
    event_date = knowledge_date_sql("f.") if knowledge else "f.filing_date"
    cutoff = known_through if knowledge else filed_through
    filings = db.execute(f"""
        SELECT accession, filing_date, epoch_us(accepted_at), revision, source_url, normalized_sha256,
               {event_date} AS event_date
        FROM filings f
        WHERE family = ? AND reporter_id = ? AND report_date = ?
              AND (? IS NULL OR {event_date} <= ?)
        ORDER BY filing_date, accepted_at NULLS LAST, accession
    """, [lane, reporter_id, portfolio_date, cutoff, cutoff]).fetchall()
    undated_count = 0
    first_undated_filing = None
    if knowledge:
        undated_count, first_undated_filing = db.execute("""
            SELECT count(*), min(filing_date) FROM filings
            WHERE family = ? AND reporter_id = ? AND report_date = ?
                  AND filing_date <= ? AND accepted_at IS NULL
        """, [lane, reporter_id, portfolio_date, known_through]).fetchone()
    filings_by_date = {}
    for row in filings:
        filings_by_date.setdefault(row[6], []).append(row[0])
    by_accession = {row[0]: source_filing(row[:6]) for row in filings}
    revisions = revision_query(filed_through=not knowledge, known_through=knowledge, family=lane)
    # A shared CUSIP is insufficient when the disclosed instrument attributes differ.
    # Identifiers and currency are compared only within their lane.
    attributes = {
        "firm": "upper(trim(reported_class)), quantity_unit",
        "fund": "asset_category, quantity_unit, denomination_currency",
    }[lane]
    instruments = {(accession, ordinal): tuple(values)
                   for accession, ordinal, *values in db.execute(f"""
        SELECT h.accession, h.source_row, {attributes}
        FROM {lane}_holdings h
        JOIN filings f USING (accession)
        WHERE f.family = ? AND f.reporter_id = ? AND f.report_date = ?
              AND h.security_id = ? AND (? IS NULL OR {event_date} <= ?)
    """, [lane, reporter_id, portfolio_date, security_id, cutoff, cutoff]).fetchall()}

    history = []
    identity_changes = {}
    first = last_update = previous = None
    uncertain = False
    initial_source = initial_instrument = None
    initial_gap = False
    collapsed_earlier = False
    visible = set()
    for day, same_day in sorted(filings_by_date.items()):
        visible.update(same_day)
        starts_with_original = next(row[3] for row in filings if row[0] in visible) == "original"
        positions, outcomes = select_positions(db, lane, portfolio_date, [security_id], 1000,
                                               filed_through=None if knowledge else day,
                                               known_through=day if knowledge else None,
                                               reporter_id=reporter_id)
        filing_statuses = dict(db.execute(
            f"SELECT accession, status FROM ({revisions})",
            [day, portfolio_date, portfolio_date, reporter_id, reporter_id],
        ).fetchall())
        blocked = sorted({outcome for _, outcome, _ in outcomes if outcome in BLOCKED_OUTCOMES}
                         | (set(filing_statuses.values()) & {"missing_baseline", "ambiguous_revision"}))
        sources = []
        for row in positions:
            source = by_accession[row[6]]
            sources.append({
                **source, "source_row": row[7],
                "shares": format(row[4], "f"), "value_usd": format(row[5], "f"),
            })

        if lane == "firm" and len(sources) == 1 and not blocked:
            active = [a for a in by_accession if filing_statuses.get(a) == "effective"]
            baseline = next((a for a in reversed(active)
                             if by_accession[a]["revision"] in {"original", "replace"}), None)
            for a in active:
                if baseline is None or by_accession[a]["revision"] != "add":
                    continue
                key = baseline, a
                if key not in identity_changes:
                    identity_changes[key] = additive_identity_change(db, *key)
                if security_id in identity_changes[key]:
                    blocked.append("ambiguous_additive_identity_change")
                    break

        if blocked or len(sources) > 1:
            first = last_update = previous = None
            uncertain = True
            status = "unresolved"
            if len(sources) > 1:
                blocked.append("multiple_reported_lines")
        elif not sources:
            first = last_update = previous = None
            uncertain = False
            status = "no_position_in_effective_filing"
        else:
            row, = positions
            instrument = instruments[row[6], row[7]]
            amounts = row[4:6]
            if previous is not None and previous[2] != row[6]:
                if instrument != previous[0]:
                    blocked.append("instrument_identity_changed")
                elif any(not field for field in instrument):
                    blocked.append("instrument_identity_incomplete")
                if blocked:
                    first = last_update = None
                    uncertain = True
            if uncertain:
                status = "lineage_unresolved"
            elif previous is None:
                if starts_with_original:
                    first = row[8]
                    status = "first_disclosed"
                else:
                    status = "lineage_unresolved"
            elif amounts != previous[1]:
                last_update = row[8]
                status = "amounts_changed"
            else:
                status = "unchanged_amounts"
            previous = instrument, amounts, row[6]

        if collapsed_earlier:
            blocked.append("earlier_daily_states_collapsed")
        if len(same_day) > 1:
            blocked.append("same_knowledge_day_states_collapsed" if knowledge else "same_day_states_collapsed")
            collapsed_earlier = initial_gap = True
            if sources and status != "unresolved":
                first = last_update = None
                uncertain = True
                status = "lineage_unresolved"

        unresolved = status in {"unresolved", "lineage_unresolved"}
        if initial_source is None:
            # A prior unresolved state could already contain this position.
            if unresolved:
                initial_gap = True
            if status == "first_disclosed" and not initial_gap and all(instrument):
                initial_source, initial_instrument = sources[0], instrument
            elif sources:
                initial_gap = True
        elif len(sources) == 1 and not unresolved and instrument != initial_instrument:
            initial_gap = True
        initial = None if unresolved or initial_gap else initial_source

        if sources and not starts_with_original:
            blocked.append("missing_original_filing")
        official_dates = {by_accession[accession]["public_filing_date"] for accession in same_day}
        event = {
            "filing_date": next(iter(official_dates)) if len(official_dates) == 1 else None,
            "filing_accessions": same_day,
            "status": status,
            "lineage_limits": blocked,
            "initial_public_filing_date": initial["public_filing_date"] if initial else None,
            "initial_public_filing_accession": initial["accession"] if initial else None,
            "first_public_filing_date": first,
            "last_position_update_filing_date": last_update,
            "latest_source_filing_date": sources[0]["public_filing_date"] if len(sources) == 1 else None,
            "transaction_date": None,
            "positions": sources,
        }
        if knowledge:
            event["knowledge_date"] = day
            if first_undated_filing and first_undated_filing <= day:
                event = hold_incomplete_knowledge(event)
        history.append(event)

    result = {
        "lane": lane,
        "reporter_id": reporter_id,
        "security_id": security_id,
        "portfolio_date": portfolio_date,
        "filed_through": filed_through,
        "filings": list(by_accession.values()),
        "history": history,
        "latest": history[-1] if history else None,
    }
    if knowledge:
        result["known_through"] = known_through
        result["excluded_missing_acceptance"] = undated_count
        if history and first_undated_filing and history[-1]["knowledge_date"] < first_undated_filing:
            # Apply the cutoff warning even when no newer acceptance-verified event is visible.
            result["latest"] = hold_incomplete_knowledge(result["latest"])
    return result


def write_history_csv(result, manifest_sha256, output):
    """Write one row per source line, plus state rows for dates without a position."""
    writer = csv.DictWriter(output, fieldnames=CSV_FIELDS, lineterminator="\n")
    writer.writeheader()
    if "known_through" in result:
        view, cutoff = "knowledge_as_of", result["known_through"]
    elif result["filed_through"] is not None:
        view, cutoff = "filing_date_as_of", result["filed_through"]
    else:
        view, cutoff = "latest_restated", None
    context = {
        **{key: result[key] for key in ("lane", "reporter_id", "security_id", "portfolio_date")},
        "manifest_sha256": manifest_sha256, "view": view, "cutoff_date": cutoff,
        "excluded_missing_acceptance": result.get("excluded_missing_acceptance"),
    }
    by_accession = {filing["accession"]: filing for filing in result["filings"]}
    events = ([*result["history"][:-1], result["latest"]] if result["history"]
              else [{"status": "no_filing_evidence"}])
    for event in events:
        event_filings = [by_accession[accession] for accession in event.get("filing_accessions", [])]
        metadata = {
            **context,
            **{key: event.get(key) for key in ("knowledge_date", "status", "initial_public_filing_date",
                                               "initial_public_filing_accession", "first_public_filing_date",
                                               "last_position_update_filing_date", "latest_source_filing_date",
                                               "transaction_date")},
            "event_filing_date": event.get("filing_date"),
            "lineage_limits": json.dumps(event.get("lineage_limits", []), separators=(",", ":")),
            "event_filings": json.dumps(event_filings, default=lambda value: value.isoformat(),
                                        sort_keys=True, separators=(",", ":")),
        }
        for position in event.get("positions") or [{}]:
            row = {
                **metadata,
                **{key: position.get(key) for key in ("source_row", "accepted_at", "shares", "value_usd",
                                                       "source_url", "normalized_sha256")},
                "source_accession": position.get("accession"),
                "source_revision": position.get("revision"),
                "source_public_filing_date": position.get("public_filing_date"),
            }
            writer.writerow({key: csv_value(value.isoformat() if isinstance(value, date) else value)
                             for key, value in row.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("manifest_sha256")
    parser.add_argument("--lane", choices=("firm", "fund"), required=True)
    parser.add_argument("--reporter-id", required=True)
    parser.add_argument("--security-id", required=True)
    parser.add_argument("--portfolio-date", type=date.fromisoformat, required=True)
    parser.add_argument("--format", choices=("json", "csv"), default="json")
    cutoff = parser.add_mutually_exclusive_group()
    cutoff.add_argument("--filed-through", type=date.fromisoformat)
    cutoff.add_argument("--known-through", type=date.fromisoformat)
    args = parser.parse_args()

    try:
        with open_snapshot_reader(args.snapshot, args.manifest_sha256) as db:
            result = position_history(db, args.lane, args.reporter_id, args.security_id, args.portfolio_date,
                                      filed_through=args.filed_through, known_through=args.known_through)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    if args.format == "csv":
        write_history_csv(result, args.manifest_sha256, sys.stdout)
    else:
        print(json.dumps(result, default=lambda value: value.isoformat(), sort_keys=True))


if __name__ == "__main__":
    main()
