#!/usr/bin/env python3
"""Read daily disclosure lineage for one SEC reporter and security in a pinned snapshot."""

import argparse
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path

from build_identity_master import cusip_valid
from materialize_ownership_d1 import select_positions
from ownership_store import revision_query
from verify_ownership_snapshot import open_snapshot_reader


UTC_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


BLOCKED_OUTCOMES = {
    "missing_baseline", "ambiguous_revision", "unverified_provenance",
    "ineligible_quantity_or_value", "ambiguous_additive_overlap",
}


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


def additive_identity_change(db, original, amendment):
    """Find one changed identifier in otherwise matching additive schedules."""
    pair = db.execute("""
        WITH aligned AS (
            SELECT base.security_id AS old_id, extra.security_id AS new_id,
                   base.security_id IS DISTINCT FROM extra.security_id AS identity_changed,
                   base.source_row IS NOT NULL AND extra.source_row IS NOT NULL
                       AND (base.quantity, base.quantity_unit, base.option_side, base.value_usd)
                           IS NOT DISTINCT FROM
                           (extra.quantity, extra.quantity_unit, extra.option_side, extra.value_usd)
                       AND (base.security_id IS DISTINCT FROM extra.security_id
                            OR (base.reported_issuer, base.reported_class)
                               IS NOT DISTINCT FROM (extra.reported_issuer, extra.reported_class))
                       AS evidence_matches
            FROM (SELECT * FROM firm_holdings WHERE accession = ?) base
            FULL OUTER JOIN (SELECT * FROM firm_holdings WHERE accession = ?) extra USING (source_row)
        )
        SELECT min(old_id) FILTER (WHERE identity_changed), min(new_id) FILTER (WHERE identity_changed)
        FROM aligned
        HAVING count(*) > 1 AND bool_and(evidence_matches) AND count_if(identity_changed) = 1
    """, [original, amendment]).fetchone()
    return set(pair) if pair and all(pair) else set()


def position_history(db, lane, reporter_id, security_id, portfolio_date, *, filed_through=None):
    """Replay end-of-filing-date states for a single portfolio-date position scope."""
    if lane not in {"firm", "fund"}:
        raise ValueError("ownership lane must be firm or fund")
    if not security_id.startswith("cusip:") or not cusip_valid(security_id[6:]) or security_id == "cusip:000000000":
        raise ValueError("a canonical SEC CUSIP security ID is required")

    filings = db.execute("""
        SELECT accession, filing_date, epoch_us(accepted_at), revision, source_url, normalized_sha256
        FROM filings
        WHERE family = ? AND reporter_id = ? AND report_date = ?
              AND (? IS NULL OR filing_date <= ?)
        ORDER BY filing_date, accepted_at NULLS LAST, accession
    """, [lane, reporter_id, portfolio_date, filed_through, filed_through]).fetchall()
    starts_with_original = bool(filings) and filings[0][3] == "original"
    filings_by_date = {}
    for row in filings:
        filings_by_date.setdefault(row[1], []).append(row[0])
    by_accession = {row[0]: source_filing(row) for row in filings}
    revisions = revision_query(filed_through=True, family=lane)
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
              AND h.security_id = ? AND (? IS NULL OR f.filing_date <= ?)
    """, [lane, reporter_id, portfolio_date, security_id, filed_through, filed_through]).fetchall()}

    history = []
    identity_changes = {}
    first = last_update = previous = None
    uncertain = False
    for day, same_day in filings_by_date.items():
        positions, outcomes = select_positions(db, lane, portfolio_date, [security_id], 1000,
                                               filed_through=day, reporter_id=reporter_id)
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

        if sources and not starts_with_original:
            blocked.append("missing_original_filing")
        if len(same_day) > 1:
            blocked.append("same_day_states_collapsed")

        history.append({
            "filing_date": day,
            "status": status,
            "lineage_limits": blocked,
            "first_public_filing_date": first,
            "last_position_update_filing_date": last_update,
            "latest_source_filing_date": sources[0]["public_filing_date"] if len(sources) == 1 else None,
            "transaction_date": None,
            "positions": sources,
        })

    return {
        "lane": lane,
        "reporter_id": reporter_id,
        "security_id": security_id,
        "portfolio_date": portfolio_date,
        "filed_through": filed_through,
        "filings": list(by_accession.values()),
        "history": history,
        "latest": history[-1] if history else None,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("manifest_sha256")
    parser.add_argument("--lane", choices=("firm", "fund"), required=True)
    parser.add_argument("--reporter-id", required=True)
    parser.add_argument("--security-id", required=True)
    parser.add_argument("--portfolio-date", type=date.fromisoformat, required=True)
    parser.add_argument("--filed-through", type=date.fromisoformat)
    args = parser.parse_args()

    try:
        with open_snapshot_reader(args.snapshot, args.manifest_sha256) as db:
            result = position_history(db, args.lane, args.reporter_id, args.security_id, args.portfolio_date,
                                      filed_through=args.filed_through)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(result, default=lambda value: value.isoformat(), sort_keys=True))


if __name__ == "__main__":
    main()
