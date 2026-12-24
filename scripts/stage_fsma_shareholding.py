#!/usr/bin/env python3
"""Belgian FSMA public threshold-snapshot adapter; #20 stage only, never merge."""
from __future__ import annotations

import argparse
import json
import re
import subprocess
from decimal import Decimal
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlparse

from international_ownership_stage import (
    StageError, finalized_bundle, iso_timestamp, parse_human_date,
    sha256_bytes, stable_id,
)

SOURCE = "fsma_shareholding_structure"
FREQUENCY = "daily overview of still-valid threshold notifications; publication lag"
REVISION = "fsma-notification-temporal-v2"
TERMS = "https://www.fsma.be/en/disclaimer-copyright"
INDEX = "https://www.fsma.be/en/shareholding"
PREFIX = "/sites/default/files/issuers/files/"
NOTIFICATION = re.compile(r"^Notification of (\d{2}/\d{2}/\d{4})\s+Denominator on (\d{2}/\d{2}/\d{4})\s*:\s*([\d.]+)\s*$")
AMOUNT = re.compile(r"^(.*?)\s{2,}([\d.]+)\s+([\d,]+)%\s*$")
GROUP = re.compile(r"^(\d+)\s+(.+)$")
NOISE = re.compile(r"^\d+\s*/\s*\d+$")


def source_number(url: str) -> str:
    p = urlparse(url)
    if p.scheme != "https" or p.netloc != "www.fsma.be" or p.query or p.fragment:
        raise StageError("unexpected FSMA document origin")
    m = re.fullmatch(re.escape(PREFIX) + r"(\d{10})_en\.pdf", p.path)
    if not m:
        raise StageError("unexpected FSMA issuer document link")
    return m[1]


def integer(value: str) -> int:
    if not re.fullmatch(r"\d{1,3}(?:\.\d{3})*|\d+", value):
        raise StageError("invalid disclosed voting-right count")
    return int(value.replace(".", ""))


def parse_snapshot(text: str, source_id: str, registry_number: str):
    # pdftotext -layout preserves column spacing; form feeds separate pages.
    lines = text.replace("\f", "\n").splitlines()
    overview = next((i for i, x in enumerate(lines) if re.fullmatch(r"Overview of \d{2}/\d{2}/\d{4}", x.strip())), None)
    if overview is None or "resulting from the notifications filed with the FSMA" not in text:
        raise StageError("not a recognized FSMA snapshot")
    issuer = next((x.strip() for x in reversed(lines[:overview]) if x.strip()), None)
    snapshot = parse_human_date(lines[overview].strip().removeprefix("Overview of "))
    current = next((x.strip().removeprefix("Current denominator:").strip() for x in lines[overview:] if x.strip().startswith("Current denominator:")), None)
    if not issuer or not current:
        raise StageError("missing issuer or snapshot denominator")
    current = integer(current)
    security_id = stable_id("reported-issuer", SOURCE, registry_number)
    security = {"security_id": security_id, "reported_issuer_name": issuer,
                "reported_issuer_registry_number": registry_number,
                "reported_issuer_registry_number_basis": "FSMA issuer PDF filename; not ISIN",
                "reported_isin": None, "reported_share_class": None,
                "canonical_security_id": None, "source_document_id": source_id,
                "resolution_status": "issuer_only_share_class_unresolved"}
    starts = [(i, NOTIFICATION.fullmatch(x.strip())) for i, x in enumerate(lines) if x.strip().startswith("Notification of ")]
    if not starts:
        # The regulator sometimes prints a one-page overview with no notification
        # blocks at all. Classify only the exact header/denominator/page-marker
        # layout; any other nonempty content remains an unrecognized document.
        tail = [line.strip() for line in lines[overview + 1:] if line.strip()]
        if (len(tail) != 2 or not tail[0].startswith("Current denominator:")
                or re.fullmatch(r"1\s*/\s*1", tail[1]) is None):
            raise StageError("unrecognized notification header")
        return [], [], [security], [{
            "reason": "no_printed_notification_blocks",
            "source_document_id": source_id,
            "scope": "single-page FSMA overview only",
            "limitation": "no printed notification blocks; not evidence of zero ownership or zero reportable holdings"
        }], {"snapshot_overview_date": snapshot, "snapshot_current_denominator": current,
             "issuer_name": issuer, "notification_count": 0, "notification_checks": [],
             "snapshot_content_status": "empty_printed_overview_held_not_zero_ownership"}
    if any(m is None for _, m in starts):
        raise StageError("unrecognized notification header")
    positions, entities, quarantines, aggregate_checks = [], {}, [], []
    for ordinal, (start, match) in enumerate(starts, 1):
        end = starts[ordinal][0] if ordinal < len(starts) else len(lines)
        as_of = parse_human_date(match[1])
        denominator_date = parse_human_date(match[2])
        denominator = integer(match[3])
        if as_of > snapshot or denominator_date > snapshot or not denominator:
            raise StageError("impossible notification chronology or denominator")
        notification = stable_id("notification-observation", source_id, ordinal)
        section, group = "attached_voting_rights", None
        components, totals, name_only = [], {}, []
        for i in range(start + 1, end):
            raw, line = lines[i], lines[i].strip()
            if not line or NOISE.fullmatch(line) or line == "Voting rights" or line.startswith("Holder(s) of"):
                continue
            if line == "Equivalent financial instruments":
                section, group = "equivalent_financial_instruments", None
                continue
            if line == "exercising the equivalent financial instruments" or line.startswith("SUBTOTAL"):
                continue
            amount = AMOUNT.fullmatch(raw.strip())
            if amount:
                name, qty, pct = amount.groups()
                qty, pct = integer(qty), Decimal(pct.replace(",", "."))
                if name.startswith("TOTAL") or name == "GRAND TOTAL":
                    key = "grand" if name == "GRAND TOTAL" else section
                    if key in totals:
                        raise StageError("duplicate section total")
                    totals[key] = (qty, pct)
                    continue
                numbered = GROUP.fullmatch(name)
                if numbered:
                    group, name = numbered[1], numbered[2]
                if group is None:
                    raise StageError("quantified component without reported notification group")
                components.append({"source_line": i + 1, "name": name, "quantity": qty,
                                   "pct": pct, "section": section, "group": group,
                                   "ambiguous_name": False})
                continue
            numbered = GROUP.fullmatch(line)
            if numbered:
                group = numbered[1]
            elif components and components[-1]["section"] == section and components[-1]["group"] == group and i == components[-1]["source_line"]:
                # A consecutive name-only line could be a wrapped name OR another
                # unquantified controlled undertaking. Never infer either.
                components[-1]["ambiguous_name"] = True
            name_only.append({"source_line": i + 1, "reported_group_ordinal": group,
                              "section": section, "raw_name_line": line})
        sums = {s: sum(c["quantity"] for c in components if c["section"] == s)
                for s in ("attached_voting_rights", "equivalent_financial_instruments")}
        required = ["attached_voting_rights"] + (["equivalent_financial_instruments", "grand"] if sums["equivalent_financial_instruments"] or "equivalent_financial_instruments" in totals else [])
        expected = dict(sums, grand=sum(sums.values()))
        ok = all(k in totals and totals[k][0] == expected[k] for k in required)
        # Validate source-reported percentages to rounding tolerance independently.
        ok = ok and all(abs(Decimal(v[0]) * 100 / denominator - v[1]) <= Decimal("0.01") for v in totals.values())
        ok = ok and all(abs(Decimal(c["quantity"]) * 100 / denominator - c["pct"]) <= Decimal("0.01") for c in components)
        aggregate_checks.append({"notification_ordinal": ordinal, "notification_date": as_of,
                                 "component_count": len(components), "reported_totals": {k: [v[0], str(v[1])] for k, v in totals.items()},
                                 "component_sums": sums, "passed": ok})
        if not ok:
            quarantines.append({"reason": "notification_total_or_percentage_mismatch",
                                "source_document_id": source_id, "notification_ordinal": ordinal,
                                "source_lines": [start + 1, end], "aggregate_check": aggregate_checks[-1]})
            continue
        for c in components:
            if c["ambiguous_name"] or re.search(r"(?i)\b(?:natuurlijke? personen|natural persons|individuals)\b", c["name"]):
                quarantines.append({"reason": "possible_wrapped_name_or_unquantified_holder" if c["ambiguous_name"] else "unidentified_collective_holder",
                                    "source_document_id": source_id, "notification_ordinal": ordinal,
                                    "source_line": c["source_line"], "reported_group_ordinal": c["group"],
                                    "reported_name_fragment": c["name"], "reported_voting_rights": c["quantity"],
                                    "reported_voting_rights_pct": str(c["pct"]), "component_type": c["section"]})
                continue
            entity_id = stable_id("reported-holder", source_id, notification, c["group"], c["name"])
            entities[entity_id] = {"entity_id": entity_id, "reported_name": c["name"],
                                   "entity_type": "person_or_legal_entity_unknown",
                                   "canonical_entity_id": None, "resolution_status": "unresolved_no_parent_inference",
                                   "source_document_id": source_id}
            positions.append({
                "position_id": stable_id("position", source_id, c["source_line"]),
                "source_document_id": source_id, "source_record_id": f"layout-line:{c['source_line']}",
                "source_line": c["source_line"], "notification_group_id": notification,
                "reported_joint_group_ordinal": c["group"], "holder_observation_id": entity_id,
                "reported_holder_name": c["name"], "ultimate_parent_id": None,
                "parent_rollup_status": "unknown_not_inferred", "security_id": security_id,
                "reported_issuer_name": issuer, "reported_isin": None, "reported_share_class": None,
                "portfolio_as_of_date": None, "portfolio_as_of_date_basis": None,
                "reported_notification_date": as_of,
                "reported_notification_date_basis": "FSMA printed notification date; actual portfolio/effective date unknown",
                "source": SOURCE, "frequency": FREQUENCY,
                "original_public_filing_date": None, "latest_position_specific_amendment_date": None,
                "snapshot_overview_date": snapshot, "trade_date": None, "shares": None,
                "voting_rights": str(c["quantity"]) if c["section"] == "attached_voting_rights" else None,
                "equivalent_instrument_voting_rights": str(c["quantity"]) if c["section"] != "attached_voting_rights" else None,
                "reported_voting_rights_pct": str(c["pct"]), "voting_rights_denominator": str(denominator),
                "voting_rights_denominator_date": denominator_date, "market_value": None,
                "native_currency": None, "native_currency_basis": "not_reported",
                "coverage_type": "threshold_disclosure_not_full_portfolio",
                "aggregation_eligibility": "withheld_pending_identity_and_share_class_reconciliation",
                "confidence": "reported_unreconciled_component",
            })
        # Non-quantified names may be controlling entities, members of a joint
        # notification, or line fragments. Preserve evidence without positions.
        if name_only:
            quarantines.append({"reason": "unquantified_holder_or_layout_fragment",
                                "source_document_id": source_id, "notification_ordinal": ordinal,
                                "observations": name_only})
    return positions, list(entities.values()), [security], quarantines, {
        "snapshot_overview_date": snapshot, "snapshot_current_denominator": current,
        "issuer_name": issuer, "notification_count": len(starts),
        "notification_checks": aggregate_checks,
    }


def stage(pdf: Path, output: Path, url: str, retrieved_at: str):
    registry_number = source_number(url)
    raw = pdf.read_bytes()
    if len(raw) > 16 * 1024 * 1024 or not raw.startswith(b"%PDF-"):
        raise StageError("invalid/budget-exceeding PDF")
    retrieved = iso_timestamp(retrieved_at, field="retrieved_at")
    digest = sha256_bytes(raw)
    source_id = stable_id("source", SOURCE, url, digest)
    txt = subprocess.run(["pdftotext", "-layout", str(pdf), "-"], capture_output=True,
                         check=True, timeout=30).stdout.decode("utf-8")
    rows, entities, securities, quarantines, meta = parse_snapshot(txt, source_id, registry_number)
    # Existing bounded downloader stores capture seconds rounded down.  An end-of-second
    # availability bound is conservative and avoids admitting bytes before observation.
    available = (datetime.fromisoformat(retrieved) + timedelta(seconds=1)).isoformat()
    temporal = {"source_interpretation_revision": REVISION, "public_observed_at": retrieved,
                "source_vintage_available_from": available,
                "source_vintage_availability_basis": "conservative end of captured UTC second; not first public date"}
    for row in rows:
        row.update(temporal)
    doc = {"source_document_id": source_id, "source": SOURCE, "jurisdiction": "BE",
           "source_url": url, "source_sha256": digest, "source_record_id": registry_number,
           "license_status": "CC BY 4.0; source information freely available and must be identified",
           "license_url": TERMS, "attribution": "Source: Financial Services and Markets Authority (FSMA), Belgium",
           "retrieved_at": retrieved, "portfolio_as_of_date": None,
           "original_public_filing_date": None, "latest_position_specific_amendment_date": None,
           "frequency": FREQUENCY,
           "coverage_type": "threshold_disclosure_not_full_portfolio",
           "limitations": ["Overview omits filings below lowest threshold and historical superseded notifications.",
                           "Voting rights are not shares; no security class or beneficial-owner inference.",
                           "Notification date is not actual portfolio/as-of, position-level effective, first public or trade date."], **meta, **temporal}
    return finalized_bundle(output, SOURCE, raw, ".pdf", doc, rows, entities, securities, quarantines, retrieved)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("pdf", type=Path); p.add_argument("output", type=Path)
    p.add_argument("--url", required=True); p.add_argument("--retrieved-at", required=True)
    args = p.parse_args()
    print(stage(args.pdf, args.output, args.url, args.retrieved_at))


if __name__ == "__main__":
    main()
