"""Offline expectations for #777 readback. No network, database or approval output."""
import csv
import gzip
import io
import json
import re
from base64 import urlsafe_b64encode
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

ACCESSION = "0001172661-26-004864"
DENY = "0002085853-26-001226"
REPORTER = "cik:0000813933"
EXCLUDED = "cik:0000946626"
PERIOD = "2026-09-30"
FILED = "2026-11-05"
ACCEPTED = "2026-11-05T18:01:35Z"
PACKET = "bc43100cef844809357f064472a98a5dbad6f1057a2141c392b4cbc78f2983ad"
PROJECTION = "6883720ac46a1e0803ff95b72eb796457ef191c0f83469b0ddedf1b30427aed2"
COLUMNS = ("security_id issuer_name reporter_id reporter_name shares value_usd accession "
           "source_row filing_date source_url report_period").split()
API = ("security_id reported_issuer reporter_id reporter_name quantity value_usd accession "
       "source_row filing_date source_url report_date native_currency "
       "position_first_public_filed_on position_latest_public_update_on sec_accepted_at").split()


def require(cond, why):
    if not cond:
        raise ValueError(why)


def digest(data):
    return sha256(data).hexdigest()


def compact(obj):
    return json.dumps(obj, separators=(",", ":"), allow_nan=False).encode()


def pinned(path, pin):
    raw = Path(path).read_bytes()
    require(digest(raw) == pin, "input digest")
    return raw


def physical(rows):
    buf = io.StringIO(newline="")
    out = csv.writer(buf, lineterminator="\n")
    out.writerow(COLUMNS)
    out.writerows(sorted(rows, key=lambda r: r[7]))
    return buf.getvalue().encode()


def exported(rows):
    def cell(key, value):
        if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
            if key not in ("quantity", "value_usd") or not re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", value):
                return "'" + value
        return value
    buf = io.StringIO(newline="")
    out = csv.writer(buf, lineterminator="\r\n")
    out.writerow(API)
    for row in rows:
        out.writerow([cell(k, row[k]) for k in API])
    return buf.getvalue().encode()


def prepare(root, anchor, bridge, official, watch, packet=None):
    a = json.loads(pinned(anchor, "19bab2d655e81b9d6cdce44d56bb49623728032cccf43466defc1c2a14884fa3"))
    b = json.loads(pinned(bridge, "97120a477b7f7b549411f2c57521f0c3df3aa43d351895867772b07ca1f7b5e0"))
    # #75/8308467717 firm-only window JSON and #777/8308651002 firm bullet, each LF terminated.
    window = json.loads(pinned(official, b["windowPin"]))
    review = pinned(watch, "b4e09efe3e0af945ea0b42b1cadb7bbe05b255fe69d1788f6c7adc2b64582d8c").decode()
    require(window == [[ACCESSION, "13F-HR", FILED, PERIOD, "2026-11-05T18:01:35.000Z"]]
            and b["horizon"] == "2027-01-01" and a["parent"] == b["parent"], "revision")
    require(all(pin in review for pin in (PACKET, PROJECTION, b["official"], b["raw_sha256"],
                                         b["privatePin"], b["normalized"]["blob"])), "source review")
    path = Path(root) / "CapitalSignal/data/history/normalized/13f"
    records = {}
    for accession, pins in ((ACCESSION, b["normalized"]), (DENY, b["denied"])):
        raw = gzip.decompress(pinned(path / (accession + ".json.gz"), pins["packed"]))
        require(digest(raw) == pins["decoded"], "decoded")
        records[accession] = json.loads(raw)
    good, bad = records[ACCESSION], records[DENY]
    require(good["manager_cik"] == REPORTER[4:] and good["report_date"] == PERIOD
            and len(good["holdings"]) == 249 and bad["report_date"] == "2025-09-30"
            and bad["filing_date"] == "2026-10-19" and len(bad["holdings"]) == 137, "portfolio")
    expected, pre, inputs = [], [], []
    for position, key in zip(a["positions"], b["keys"], strict=True):
        row = position["tuple"]
        h = good["holdings"][row[7]-1]
        require(row[6] == ACCESSION and row[7] == key["source_row"] and row[2] == REPORTER
                and row[0] == "cusip:" + h["cusip"] and position["share_class"] == h["class"]
                and digest(compact(row)) == key["row_sha256"] == position["row_sha256"], "tuple")
        pre.append(dict(zip(API, row + [None]*4, strict=True)))
        expected.append(dict(zip(API, row + [None, FILED, FILED, ACCEPTED], strict=True)))
        inputs.append(dict(accession=ACCESSION, source_row=row[7], position_sha256=key["row_sha256"],
                           normalized_archive_sha256=b["normalized"]["packed"], raw_filing_sha256=b["raw_sha256"],
                           first_public_filed_on=FILED, latest_public_update_on=FILED,
                           sec_accepted_at=ACCEPTED, native_currency=None))
    projection = physical([x["tuple"] for x in a["positions"]])
    require(digest(projection) == PROJECTION and digest(exported(pre)) == a["exportPin"], "order or bytes")
    if packet is not None:
        with ZipFile(io.BytesIO(pinned(packet, PACKET))) as archive:
            require(archive.testzip() is None, "crc")
            members = {digest(archive.read(m)) for m in archive.infolist()}
            require({PROJECTION, b["official"], b["raw_sha256"], b["privatePin"]} <= members, "members")
    denied = []
    for j, (n, h) in enumerate(zip(b["negative"], bad["holdings"], strict=True), 1):
        require(h == n["reported"] and n["accession"] == DENY and n["source_row"] == j
                and n["reporter_id"] == EXCLUDED, "negative")
        denied.append({k: v for k, v in n.items() if k != "reported"})
    return projection, dict(domain="firm", parent=b["parent"], period=PERIOD, through=b["horizon"],
                            window=window, window_sha256=b["windowPin"], projection_sha256=PROJECTION,
                            source_review="https://github.com/cstrohwork/aibank/pull/777#issuecomment-8308651002",
                            zip_sha256=PACKET, zip_read_here=packet is not None, raw_replayed_here=False,
                            before=pre, after_expected=expected, disclosure_inputs=inputs,
                            denied=denied, denied_accessions=[DENY], approved=False, admitted=0)


def scopes(batch):
    ids = {x["security_id"] for x in batch["after_expected"] + batch["denied"]}
    return [("reporter_id", REPORTER), ("reporter_id", EXCLUDED)] + [
        ("security_id", security) for security in sorted(ids)]


def compare(batch, scope, pages, checkpoint, generation, *, before=False):
    """Compare retained JSON and CSV page pairs for one query. No network activity.

    Each pair contains a decoded JSON response and CSV bytes, digest and next
    cursor from the same pinned request. Other firms may occur in issuer reads.
    """
    require(scope in scopes(batch) and re.fullmatch("[0-9a-f]{64}", checkpoint)
            and bool(generation) and bool(pages), "scope")
    require((checkpoint == batch["parent"]) == before, "checkpoint phase")
    field, value = scope
    other = "security_id" if field == "reporter_id" else "reporter_id"
    selected = batch["before" if before else "after_expected"]
    wanted = [r for r in selected if r[field] == value]
    seen, previous = [], None
    for i, (doc, data, pin, cursor) in enumerate(pages):
        require(doc["lane"] == "firm" and doc["report_date"] == PERIOD
                and doc["database_sha256"] == checkpoint == pin
                and doc["generation"] == generation, "page identity")
        rows = doc["positions"]
        require(isinstance(rows, list) and len(rows) <= 250 and (rows or len(pages) == 1), "size")
        for row in rows:
            require(row["accession"] not in batch["denied_accessions"], "denied accession")
            require(set(row) == set(API) and row[field] == value and row["report_date"] == PERIOD
                    and re.fullmatch("cik:[0-9]{10}", row["reporter_id"])
                    and type(row["source_row"]) is int and row["source_row"] > 0, "route")
            require(row["reporter_id"] != EXCLUDED, "excluded reporter")
            key = (row[other], row["accession"], row["source_row"])
            require(previous is None or key > previous, "pagination order")
            previous = key
            if row["reporter_id"] == REPORTER or row["accession"] == ACCESSION:
                seen.append(row)
        require(exported(rows) == data, "CSV parity")
        token = None
        if i < len(pages)-1:
            require(bool(rows), "empty continuation")
            token = urlsafe_b64encode(compact(["firm", checkpoint, field, value, PERIOD, *previous])).decode().rstrip("=")
        require(doc["next"] == cursor == token, "cursor")
    require(seen == wanted, "bounded positions")
    return len(seen)
