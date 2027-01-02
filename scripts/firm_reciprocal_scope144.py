"""Offline expectations for #777 readback. No network, database or approval output."""
import csv
from decimal import Decimal
import zlib
from xml.etree import ElementTree as ET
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



RAW_MEMBER = "raw-sec-submission.txt.gz"
PACKED = "4b110f8e5ff20e8950308041d77aa3d39cfc13844dc79b97806048951f2b676d"
HEAD = "d944dc581f9d93bd70c0bc8bf5d12a55406db66d"
PHYSICAL = "cbfd8d6c40669ee69259bb4462fd9fb5cefcb1a73505c41e4c473c303b55100a"
CHECKPOINT = "33e8d1b11763653cf2e93285789d4e8003c14821468f4a4d9112d18db2541a1e"
REVIEW = "firm-review-6a901689ceaeb3299f8ea899da0076b489acaee16a8bcb85745168d95b88583a"
DATABASE = "firm-raw-verified-review.sqlite"


def members(path, pin, names, source=False):
    with ZipFile(io.BytesIO(pinned(path, pin))) as archive:
        require(sorted(archive.namelist()) == sorted([*names, "MANIFEST.json"]), "named members")
        require(archive.testzip() is None, "zip crc")
        manifest = json.loads(archive.read("MANIFEST.json"))
        if source:
            require(manifest["authorized_for_stage_or_activation"] is False
                    and manifest["independent_review_approved"] is False
                    and manifest["run_code_head"] == HEAD
                    and manifest["scope"] == dict(accession=ACCESSION, domain="firm",
                        cutoff="2027-01-01", portfolio_date=PERIOD, reporter=REPORTER), "source scope")
            manifest = manifest["files"]
        files = {name: archive.read(name) for name in names}
        expected = {k: {"sha256": digest(v), "size_bytes" if source else "bytes": len(v)}
                    for k, v in files.items()}
        require(manifest == expected, "manifest")
        return files


def unpack_checked(data, packed, decoded):
    require(digest(data) == packed, "packed digest")
    require(data.startswith(b"\x1f\x8b"), "gzip required")
    try:
        raw = gzip.decompress(data)
    except (OSError, EOFError, zlib.error) as exc:
        raise ValueError("invalid gzip") from exc
    require(digest(raw) == decoded, "decoded digest")
    return raw


def verify_source(packet, projection, bridge, inputs, normalized):
    files = members(packet, PACKET, (RAW_MEMBER, "normalized-source.json.gz",
        "official-edgar-response.json", "official-edgar-window.json", "parent-position-projection.csv",
        "retained-parent-evidence.json", "source-witness.json", "strict-read-only-replay.json"), True)
    for name, pin in (("official-edgar-response", "official"), ("source-witness", "privatePin"),
                      ("official-edgar-window", "windowPin")):
        require(digest(files[name+".json"]) == bridge[pin], name)
    require(files["parent-position-projection.csv"] == projection, "physical projection")
    require(json.loads(files["retained-parent-evidence.json"])["sha256"] == bridge["parent"], "wide parent")
    replay = json.loads(files["strict-read-only-replay.json"])
    require(replay["candidate_only"] is True and replay["publishable_rows"] == 0
            and replay["physical_parent_sha256"] == bridge["parent"], "release boundary")
    norm = bridge["normalized"]
    require(json.loads(unpack_checked(files["normalized-source.json.gz"], norm["packed"],
                                      norm["decoded"])) == normalized, "normalized source")
    response = json.loads(files["official-edgar-response.json"])
    r = response["filings"]["recent"]
    require(str(response["cik"]).zfill(10) == REPORTER[4:] and not response["filings"]["files"]
            and len(r["form"]) == 136 and min(r["filingDate"]) < PERIOD, "index")
    window = [list(row) for row in zip(r["accessionNumber"], r["form"], r["filingDate"],
              r["reportDate"], r["acceptanceDateTime"], strict=True)
              if row[1].startswith("13F-") and PERIOD <= row[2] <= bridge["horizon"]]
    require(window == json.loads(files["official-edgar-window.json"]), "revision window")
    witness = json.loads(files["source-witness.json"])
    require(witness["release_authorized"] is False and witness["accession"] == ACCESSION
            and witness["receipt_source_pins"] == dict(candidate_sha256=bridge["parent"],
            normalized_sha256=norm["packed"], raw_sha256=bridge["raw_sha256"]), "witness")
    clocks = {x["source_row"]:x for x in witness["ordered_row_clocks"]}
    require(len(clocks) == len(witness["ordered_row_clocks"]) == len(inputs) == 249, "clock count")
    for row in inputs:
        n = row["source_row"]
        require(clocks[n] == dict(source_row=n, portfolio_date=PERIOD, sec_accepted_at=ACCEPTED,
                portfolio_vintage_first_public_filed_on=FILED, portfolio_vintage_latest_public_update_on=FILED,
                position_sha256=row["position_sha256"]), "witness clock")
    raw = unpack_checked(files[RAW_MEMBER], PACKED, bridge["raw_sha256"])
    require(len(raw) == 118758 and b"<ACCEPTANCE-DATETIME>20261105130135\n" in raw
            and raw.startswith(b"<SEC-DOCUMENT>"+ACCESSION.encode()+b".txt : 20261105"), "SEC header")
    cover, table = [ET.fromstring(x.strip()) for x in re.findall(rb"<XML>(.*?)</XML>", raw, re.S)]
    for tag, value in (("cik", REPORTER[4:]), ("isAmendment", "false"),
                       ("reportCalendarOrQuarter", "09-30-2026"), ("otherIncludedManagersCount", "0"),
                       ("tableEntryTotal", "249"), ("tableValueTotal", "3214849809")):
        require(cover.findtext(".//{*}"+tag) == value, "SEC cover")
    total = 0
    for line, h in zip(table.findall("{*}infoTable"), normalized["holdings"], strict=True):
        def field(name):
            return line.findtext(".//{*}"+name)
        require(field("nameOfIssuer") == h["issuer"] and field("titleOfClass") == h["class"]
                and field("cusip") == h["cusip"] and field("sshPrnamtType") == "SH"
                and field("investmentDiscretion") == "SOLE" and not field("putCall")
                and not field("otherManager") and Decimal(field("sshPrnamt")) == Decimal(str(h["shares"]))
                and int(field("value")) == h["value_usd"], "SEC ordinal")
        total += int(field("value"))
    require(total == 3214849809, "cover total")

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
        verify_source(packet, projection, b, inputs, good)
    denied = []
    for j, (n, h) in enumerate(zip(b["negative"], bad["holdings"], strict=True), 1):
        require(h == n["reported"] and n["accession"] == DENY and n["source_row"] == j
                and n["reporter_id"] == EXCLUDED, "negative")
        denied.append({k: v for k, v in n.items() if k != "reported"})
    return projection, dict(domain="firm", parent=b["parent"], period=PERIOD, through=b["horizon"],
                            window=window, window_sha256=b["windowPin"], projection_sha256=PROJECTION,
                            source_review="https://github.com/cstrohwork/aibank/pull/777#issuecomment-8308651002",
                            zip_sha256=PACKET, zip_read_here=packet is not None, raw_replayed_here=packet is not None,
                            before=pre, after_expected=expected, disclosure_inputs=inputs,
                            denied=denied, denied_accessions=[DENY], approved=False, admitted=0)


def scopes(batch):
    ids = {x["security_id"] for x in batch["after_expected"] + batch["denied"]}
    return [("reporter_id", REPORTER), ("reporter_id", EXCLUDED)] + [
        ("security_id", security) for security in sorted(ids)]


def compare(batch, scope, pages, checkpoint, generation, *, before=False, review=False):
    """Compare retained JSON and CSV page pairs for one query. No network activity.

    Each pair contains a decoded JSON response and CSV bytes, digest and next
    cursor from the same pinned request. Other firms may occur in issuer reads.
    """
    require(scope in scopes(batch) and re.fullmatch("[0-9a-f]{64}", checkpoint)
            and bool(generation) and bool(pages), "scope")
    require((checkpoint == batch["parent"]) == before, "checkpoint phase")
    field, value = scope
    other = "security_id" if field == "reporter_id" else "reporter_id"
    require((checkpoint == CHECKPOINT) == review, "review phase")
    selected = batch["before" if before else "after_expected"]
    if review:
        require(batch["zip_read_here"] and generation == REVIEW, "review pin")
        selected = [dict(row, sec_accepted_at=ACCEPTED) for row in batch["before"]]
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


def verify_review(path, batch):
    """Read the immutable, raw-verified but lineage-withheld slice only."""
    from contextlib import closing
    import sqlite3
    from tempfile import TemporaryDirectory

    files = members(path, PHYSICAL, (DATABASE, "physical-review-receipt.json",
                                    "source-review-evidence.json", "source-review-scope.json"))
    receipt = json.loads(files["physical-review-receipt.json"])
    ledger = json.loads(files["source-review-evidence.json"])
    scope = json.loads(files["source-review-scope.json"])
    require(scope["review_packet_sha256"] == PACKET and scope["release_authorized"] is False
            and scope["wide_parent_sha256"] == batch["parent"] and receipt["exact_stager"] == HEAD
            and receipt["generation"] == REVIEW and receipt["sha256"] == digest(files[DATABASE]) == CHECKPOINT
            and receipt["raw_archive_verified"] is True and receipt["position_lineage_verified"] is False
            and receipt["switch_denied"] is True and receipt["release_authorized"] is False
            and receipt["hosted"] is False, "review identity")
    require(receipt["evidence_sha256"] == digest(files["source-review-evidence.json"])
            and ledger["review_evidence_sha256"] == receipt["review_evidence_sha256"]
            == digest(files["source-review-scope.json"]), "receipt evidence")
    entries = sorted(batch["disclosure_inputs"], key=lambda x:x["source_row"])
    require([dict(x, native_currency=None) for x in ledger["rows"]] == entries, "physical witness")
    with TemporaryDirectory() as folder:
        # Restore only the pinned archive member. No schema creation or writable connection.
        replica = Path(folder) / DATABASE
        replica.write_bytes(files[DATABASE])
        replica.chmod(0o400)
        with closing(sqlite3.connect(replica.as_uri()+"?mode=ro&immutable=1", uri=True)) as db:
            db.execute("PRAGMA query_only=ON")
            require(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)], "integrity")
            require(db.execute("SELECT * FROM disclosure_stage").fetchall() == [
                (receipt["predecessor"], receipt["parent_sha256"], receipt["evidence_sha256"],
                 receipt["review_evidence_sha256"], batch["through"], 1, 0)], "lineage boundary")
            require(db.execute("SELECT count(*) FROM positions").fetchone() == (249,)
                    and not db.execute("SELECT 1 FROM positions WHERE accession=?", (DENY,)).fetchone(),
                    "whole accession")
            require(db.execute("SELECT * FROM position_disclosure ORDER BY source_row").fetchall() ==
                    [(ACCESSION, x["source_row"], FILED, FILED, ACCEPTED, None, 0, x["raw_filing_sha256"],
                      x["normalized_archive_sha256"]) for x in entries], "disclosure mismatch")
            counts, hashes = [], []
            for field, key in scopes(batch):
                other, idx = ("reporter_id", "by_security") if field == "security_id" else ("security_id", "by_reporter")
                sql = ("SELECT p.*,NULL,NULL,NULL,d.sec_accepted_at FROM positions AS p INDEXED BY "+idx+
                       " JOIN position_disclosure AS d USING(accession,source_row) WHERE p."+field+
                       "=? AND p.report_period=? ORDER BY p."+other+",p.accession,p.source_row")
                rows = [dict(zip(API,r,strict=True)) for r in db.execute(sql, (key,PERIOD))]
                pages = []
                for j in range(0, max(1,len(rows)), 17):
                    part = rows[j:j+17]
                    token = None
                    if j+17 < len(rows):
                        last = part[-1]
                        token = urlsafe_b64encode(compact(["firm", CHECKPOINT, field, key, PERIOD, last[other],
                                                         last["accession"], last["source_row"]])).decode().rstrip("=")
                    data = exported(part)
                    if key == REPORTER:
                        hashes.append(digest(data))
                    doc = dict(positions=part, lane="firm", report_date=PERIOD, database_sha256=CHECKPOINT,
                               generation=REVIEW, next=token)
                    pages.append((doc,data,CHECKPOINT,token))
                counts.append(compare(batch, (field,key), pages, CHECKPOINT, REVIEW, review=True))
        require(digest(replica.read_bytes()) == CHECKPOINT, "replica drift")
    require(hashes == receipt["local_candidate_view"]["csv_page_digests"] and len(hashes) == 15,
            "reporter pages")
    require(counts[:2] == [249,0] and sum(counts[2:]) == 249, "reciprocal")
    return dict(checkpoint=CHECKPOINT, generation=REVIEW, source_packet=PACKET, physical_packet=PHYSICAL,
                reporter_pages=hashes, scopes=len(counts), issuer_hits=sum(counts[2:]), reporter_hits=counts[0],
                wrong_year_hits=counts[1], raw_verified=True, position_lineage_verified=False,
                release_authorized=False, admitted=0, hosted=False)
