#!/usr/bin/env python3
"""Stage reviewed row-level disclosures on a finalized ownership SQLite checkpoint.

The private JSON ledger binds the domain, parent SHA-256 and review ID, observation
cutoff, and independent review receipt SHA-256. Each row binds the 11 SQLite
position columns in reader order (SHA-256 of compact ASCII JSON, without a
newline), the normalized gzip bytes, and the reviewed raw filing digest.
When a raw archive root is supplied, verify complete row coverage and match the
reviewed filing digests, identities and acceptances against cached SEC submissions.
Verified raw filing metadata does not establish position changes across revisions.
"""
import argparse
from contextlib import closing
from datetime import date, datetime, timezone
from decimal import Decimal
import gzip
from hashlib import file_digest, sha256
from itertools import groupby
import json
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory
from xml.etree import ElementTree
from zoneinfo import ZoneInfo
from zlib import error as ZlibError

from build_identity_master import cik_id
from ownership_fund_identity import fund_identity
from read_ownership_sqlite import ACCESSION
from sec_history import field, report_date
from verify_nport_source import NPORT, filing_reporter, submission_documents
from switch_ownership_checkpoint import disclosure_generation, file_version, pinned_checkpoint, verify_sqlite_path


SHA256 = re.compile(r"[a-f0-9]{64}")
EASTERN = ZoneInfo("America/New_York")
COLUMNS = (
    "security_id", "issuer_name", "reporter_id", "reporter_name", "shares",
    "value_usd", "accession", "source_row", "filing_date", "source_url", "report_period",
)
FORMS = {"firm": {"13F-HR", "13F-HR/A"}, "fund": {"NPORT-P", "NPORT-P/A"}}


def row_digest(row):
    return sha256(json.dumps(row, separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()


def iso_day(value):
    day = date.fromisoformat(value)
    if day.isoformat() != value:
        raise ValueError("disclosure dates must use ISO calendar days")
    return day


def utc_time(value):
    parsed = datetime.fromisoformat(value)
    if parsed.utcoffset() is None:
        raise ValueError("acceptance timestamp requires an explicit time zone")
    return parsed.astimezone(timezone.utc)


def read_ledger(path, pin, review_path):
    if not SHA256.fullmatch(pin):
        raise ValueError("a disclosure ledger SHA-256 pin is required")
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != pin:
        raise ValueError("disclosure ledger checksum differs")
    with review_path.open("rb") as stream:
        review_pin = file_digest(stream, "sha256").hexdigest()
    ledger = json.loads(raw)
    if (not isinstance(ledger, dict) or type(ledger.get("schema_version")) is not int
            or ledger["schema_version"] != 1 or ledger.get("review_evidence_sha256") != review_pin
            or not isinstance(ledger.get("rows"), list) or not ledger["rows"]):
        raise ValueError("disclosure ledger or independent review receipt differs")
    records = {}
    for entry in ledger["rows"]:
        accession = entry["accession"]
        ordinal = entry["source_row"]
        key = accession, ordinal
        if (not re.fullmatch(ACCESSION, accession) or type(ordinal) is not int or not 0 < ordinal < 2**63
                or key in records or not all(SHA256.fullmatch(entry[name]) for name in (
                    "position_sha256", "normalized_archive_sha256", "raw_filing_sha256",
                ))):
            raise ValueError("invalid or repeated position disclosure key or digest")
        records[key] = entry
    return ledger, records, review_pin


def raw_filing_evidence(root, doc, domain, legal_cik, filed, expected_pin):
    """Match the complete local SEC submission to its normalized filing identity."""
    accession = doc["accession"]
    path = root / str(filed.year) / legal_cik / (accession + ".txt.gz")
    with gzip.open(path, "rb") as stream:
        raw = stream.read(512_000_001)
    if len(raw) > 512_000_000 or sha256(raw).hexdigest() != expected_pin:
        raise ValueError(f"raw submission checksum differs or size exceeds the archive limit for {accession}")

    match = re.match(rb"<SEC-DOCUMENT>[^\r\n]*\r?\n<SEC-HEADER>[^\r\n]*\r?\n"
                     rb"(.*?)^</SEC-HEADER>[ \t]*\r?\n", raw, re.M | re.S)
    if match is None or re.search(
        rb"^[ \t]*</?(?:SEC-DOCUMENT|SEC-HEADER|DOCUMENT)(?:[ \t>])", match[1], re.M | re.I
    ):
        raise ValueError(f"invalid SEC submission header for {accession}")
    header = match[1]

    documents = list(submission_documents(raw[match.end():]))
    for label, value in (
        (b"ACCESSION NUMBER", accession),
        (b"CONFORMED SUBMISSION TYPE", doc["form"]),
        (b"FILED AS OF DATE", filed.strftime("%Y%m%d")),
        (b"PUBLIC DOCUMENT COUNT", str(len(documents))),
    ):
        matches = re.findall(rb"^[ \t]*" + label + rb":[ \t]*([^\r\n]*)", header, re.M)
        if [value_bytes.strip() for value_bytes in matches] != [value.encode("ascii")]:
            raise ValueError(f"SEC submission header metadata differs for {accession}")
    filers = re.findall(rb"^[ \t]*CENTRAL INDEX KEY:[ \t]*([0-9]{1,10})[ \t\r]*$", header, re.M)
    if legal_cik not in {value.decode().zfill(10) for value in filers}:
        raise ValueError(f"SEC submission legal CIK differs for {accession}")
    times = re.findall(rb"^[ \t]*<ACCEPTANCE-DATETIME>([^\r\n]*)", header, re.M)
    if len(times) != 1 or not re.fullmatch(rb"[0-9]{14}", times[0].strip()):
        raise ValueError(f"SEC submission must declare one acceptance timestamp for {accession}")
    local = datetime.strptime(times[0].strip().decode("ascii"), "%Y%m%d%H%M%S")
    accepted = local.replace(tzinfo=EASTERN)
    if accepted.utcoffset() != accepted.replace(fold=1).utcoffset():
        raise ValueError(f"SEC submission has an ambiguous or nonexistent Eastern timestamp for {accession}")
    if not iso_day(doc["report_date"]) <= accepted.date() <= filed:
        raise ValueError(f"SEC submission acceptance chronology differs for {accession}")

    domain_forms = {form.encode("ascii") for form in FORMS[domain]}
    primary = [(kind, payload) for kind, payload in documents if kind in domain_forms]
    if len(primary) != 1 or primary[0][0] != doc["form"].encode("ascii"):
        raise ValueError(f"SEC submission has no unique matching primary document for {accession}")
    xml = re.fullmatch(rb"[ \t\r\n]*<XML>(.*?)</XML>[ \t\r\n]*", primary[0][1], re.S)
    if xml is None or b"<!DOCTYPE" in xml[1]:
        raise ValueError(f"invalid SEC primary XML envelope for {accession}")
    submission = ElementTree.fromstring(xml[1].strip())
    raw_holdings = ()
    if domain == "fund":
        heading = submission.findall("n:headerData", NPORT)
        funds = submission.findall("n:formData/n:genInfo", NPORT)
        if (submission.tag != f"{{{NPORT['n']}}}edgarSubmission" or len(heading) != 1 or len(funds) != 1
                or heading[0].findtext("n:submissionType", namespaces=NPORT) != doc["form"]
                or (funds[0].findtext("n:regCik", namespaces=NPORT),
                    funds[0].findtext("n:repPdDate", namespaces=NPORT)) != (legal_cik, doc["report_date"])):
            raise ValueError(f"SEC N-PORT identity or reporting period differs for {accession}")
        filing_reporter(funds[0], doc, legal_cik)
        raw_holdings = submission.findall("n:formData/n:invstOrSecs/n:invstOrSec", NPORT)
        if len(raw_holdings) != len(doc["holdings"]):
            raise ValueError(f"SEC N-PORT holding count differs for {accession}")
    else:
        ns = {"f": "http://www.sec.gov/edgar/thirteenffiler"}
        credentials = submission.findall("f:headerData/f:filerInfo/f:filer/f:credentials/f:cik", ns)
        if (submission.tag != f"{{{ns['f']}}}edgarSubmission" or len(credentials) != 1
                or len(credentials[0]) or cik_id(credentials[0].text) != "cik:" + legal_cik):
            raise ValueError(f"SEC 13F reporting filer credentials differ for {accession}")
        period = field(submission, "reportCalendarOrQuarter") or field(submission, "periodOfReport")
        if (submission.tag.rsplit("}", 1)[-1] != "edgarSubmission"
                or field(submission, "submissionType") != doc["form"]
                or report_date(period) != doc["report_date"]):
            raise ValueError(f"SEC 13F form or reporting period differs for {accession}")
    return accepted.astimezone(timezone.utc), raw_holdings


def verify_raw_currency(holding, currency, position):
    values = []
    for tag in ("curCd", "cusip", "assetCat", "units", "balance", "valUSD"):
        nodes = holding.findall(f"n:{tag}", NPORT)
        if len(nodes) != 1 or len(nodes[0]) or not nodes[0].text:
            raise ValueError("native currency lacks unique SEC holding evidence")
        values.append(nodes[0].text.strip())
    cur, cusip, category, units, balance, value = values
    if ((cur, "cusip:" + cusip, category, units) != (currency, position[0], "EC", "NS")
            or Decimal(balance) != Decimal(position[4]) or Decimal(value) != Decimal(position[5])):
        raise ValueError("native currency differs from the retained SEC holding tuple")


def checked_rows(db, archive, domain, records, cutoff, raw_archive_root):
    expected_forms = FORMS[domain]
    for accession, items in groupby(sorted(records), key=lambda key: key[0]):
        packed = (archive / (accession + ".json.gz")).read_bytes()
        archive_pin = sha256(packed).hexdigest()
        doc = json.loads(gzip.decompress(packed))
        if doc["accession"] != accession or doc["form"] not in expected_forms:
            raise ValueError("normalized disclosure evidence has a different accession or domain")
        legal_cik = cik_id(doc.get("manager_cik" if domain == "firm" else "registrant_cik"))
        if not legal_cik:
            raise ValueError("normalized disclosure source has no valid legal reporting CIK")
        reporter = legal_cik if domain == "firm" else fund_identity(doc, legal_cik)
        portfolio = iso_day(doc["report_date"])
        raw_pin = None
        filing_acceptance = None
        raw_acceptance = None
        raw_holdings = ()
        if raw_archive_root is not None:
            filed = iso_day(doc["filing_date"])
            if not portfolio <= filed <= cutoff:
                raise ValueError("filing date is outside the candidate observation scope")
        for key in items:
            entry = records[key]
            _, ordinal = key
            row = db.execute(
                "SELECT " + ",".join(COLUMNS) + " FROM positions WHERE accession=? AND source_row=?", key
            ).fetchone()
            if (row is None or row_digest(row) != entry["position_sha256"]
                    or row[-1] != doc["report_date"] or archive_pin != entry["normalized_archive_sha256"]
                    or ordinal > len(doc["holdings"])):
                raise ValueError("disclosure does not bind a retained physical source row")
            if row[2] != reporter or row[9] != doc["source"]:
                raise ValueError("normalized legal reporter or source locator differs from the physical position")
            holding = doc["holdings"][ordinal - 1]
            value = holding.get("value_usd" if domain == "firm" else "reported_value_usd")
            if value is None and domain == "firm" and doc.get("legacy_value_thousands_field_contains") == "USD":
                value = holding.get("value_thousands")
            quantity = holding.get("shares" if domain == "firm" else "balance")
            if (row[0] != "cusip:" + str(holding.get("cusip") or "").strip().upper()
                    or row[1] != holding.get("issuer")
                    or Decimal(row[4]) != Decimal(str(quantity)) or Decimal(row[5]) != Decimal(str(value))):
                raise ValueError("normalized disclosure position differs from its physical source tuple")
            if raw_pin is not None and raw_pin != entry["raw_filing_sha256"]:
                raise ValueError("disclosures disagree on the raw filing digest")
            if raw_archive_root is not None and raw_pin is None:
                raw_acceptance, raw_holdings = raw_filing_evidence(
                    raw_archive_root, doc, domain, legal_cik.removeprefix("cik:"), filed,
                    entry["raw_filing_sha256"],
                )
            raw_pin = entry["raw_filing_sha256"]
            first = entry.get("first_public_filed_on")
            latest = entry.get("latest_public_update_on")
            first_day = iso_day(first) if first is not None else None
            latest_day = iso_day(latest) if latest is not None else None
            if (any(day is not None and not portfolio <= day <= cutoff for day in (first_day, latest_day))
                    or (first_day is not None and latest_day is not None and latest_day < first_day)):
                raise ValueError("position disclosure chronology is inconsistent")
            accepted = entry.get("sec_accepted_at")
            accepted_at = utc_time(accepted) if accepted is not None else None
            if raw_archive_root is not None:
                if first_day is None or latest_day is None or accepted_at is None:
                    raise ValueError("complete disclosure clocks are required for every retained position")
                if latest_day > filed:
                    raise ValueError("position disclosure is later than its effective SEC filing")
                if row[8] != filed.isoformat() or accepted_at != raw_acceptance:
                    raise ValueError("disclosure filing date or acceptance differs from the SEC submission")
            if accepted_at is not None:
                if not portfolio <= accepted_at.astimezone(EASTERN).date() <= cutoff:
                    raise ValueError("acceptance timestamp is outside the candidate observation scope")
                if filing_acceptance is not None and accepted_at != filing_acceptance:
                    raise ValueError("disclosures disagree on the accession acceptance timestamp")
                filing_acceptance = accepted_at
                if doc.get("accepted_at") and utc_time(doc["accepted_at"]) != accepted_at:
                    raise ValueError("reviewed acceptance conflicts with the normalized timestamp")
            currency = entry.get("native_currency")
            if currency is not None and (
                domain != "fund" or not re.fullmatch(r"[A-Z]{3}", currency)
                or holding.get("currency_code") != currency
            ):
                raise ValueError("native currency does not bind the normalized fund position")
            currency_verified = currency is not None and raw_archive_root is not None
            if currency_verified:
                verify_raw_currency(raw_holdings[ordinal - 1], currency, row)
            if first is None and latest is None and accepted_at is None and currency is None:
                raise ValueError("disclosure row contains no verified fields")
            yield (
                accession, ordinal, first, latest,
                accepted_at.isoformat().replace("+00:00", "Z") if accepted_at is not None else None,
                currency, currency_verified, entry["raw_filing_sha256"], archive_pin,
            )


def stage_disclosure(source, target, archive, evidence, evidence_pin, review, domain, source_pin,
                     *, raw_archive_root=None):
    if domain not in FORMS or not SHA256.fullmatch(source_pin):
        raise ValueError("a single domain and approved parent SHA-256 are required")
    if target.exists() or target.is_symlink():
        raise FileExistsError(target)
    source = source.resolve(strict=True)
    ledger, records, review_pin = read_ledger(evidence, evidence_pin, review)
    cutoff = iso_day(ledger["as_of"])
    raw_archive_verified = raw_archive_root is not None
    with pinned_checkpoint(source, domain) as (observed, version):
        if observed != source_pin or (ledger.get("domain"), ledger.get("source_sha256")) != (domain, source_pin):
            raise ValueError("disclosure ledger has a different domain or parent checkpoint")
        with closing(sqlite3.connect(source.as_uri() + "?mode=ro&immutable=1", uri=True)) as parent:
            parent.execute("PRAGMA trusted_schema=OFF")
            review_id, period = parent.execute("SELECT review_id, period FROM generation").fetchone()
            if (not isinstance(review_id, str) or not re.fullmatch(domain + r"-review-[a-f0-9]{64}", review_id)
                    or review_id != ledger.get("source_review_id") or iso_day(period) > cutoff):
                raise ValueError("disclosure ledger has a different reviewed generation or period")
            if parent.execute(
                "SELECT 1 FROM sqlite_schema WHERE name IN ('position_disclosure', 'disclosure_stage')"
            ).fetchone():
                raise ValueError("parent already carries a finalized disclosure ledger")
            count, = parent.execute("SELECT count(*) FROM positions INDEXED BY source_key").fetchone()
            if not count:
                raise ValueError("reviewed parent has no positions")
            if raw_archive_root is not None and len(records) != count:
                raise ValueError("raw verification requires disclosure evidence for every retained position")
            next_review = disclosure_generation(domain, (review_id, source_pin, evidence_pin, review_pin),
                                                raw=raw_archive_verified, as_of=cutoff.isoformat())
            with TemporaryDirectory(prefix=".ownership-disclosure-", dir=target.parent) as tmp:
                pending = Path(tmp) / "release.sqlite"
                with closing(sqlite3.connect(pending)) as child:
                    parent.backup(child)
                    child.execute("PRAGMA journal_mode=DELETE")
                    child.execute("""CREATE TABLE position_disclosure (
                        accession TEXT NOT NULL, source_row INTEGER NOT NULL,
                        first_public_filed_on TEXT, latest_public_update_on TEXT, sec_accepted_at TEXT,
                        native_currency TEXT,
                        native_currency_raw_verified INTEGER NOT NULL CHECK (native_currency_raw_verified IN (0, 1)),
                        raw_filing_sha256 TEXT NOT NULL, normalized_archive_sha256 TEXT NOT NULL,
                        PRIMARY KEY(accession, source_row)
                    ) STRICT, WITHOUT ROWID""")
                    child.executemany("INSERT INTO position_disclosure VALUES (?,?,?,?,?,?,?,?,?)",
                                      checked_rows(parent, archive, domain, records, cutoff, raw_archive_root))
                    child.execute("""CREATE TABLE disclosure_stage (
                        parent_review_id TEXT NOT NULL, parent_sha256 TEXT NOT NULL,
                        evidence_sha256 TEXT NOT NULL, review_evidence_sha256 TEXT NOT NULL, as_of TEXT NOT NULL,
                        raw_archive_verified INTEGER NOT NULL CHECK (raw_archive_verified IN (0, 1)),
                        position_lineage_verified INTEGER NOT NULL CHECK (position_lineage_verified IN (0, 1))
                    ) STRICT""")
                    child.execute("INSERT INTO disclosure_stage VALUES (?,?,?,?,?,?,?)",
                                  (review_id, source_pin, evidence_pin, review_pin, cutoff.isoformat(),
                                   raw_archive_verified, False))
                    child.execute("UPDATE generation SET review_id=?", (next_review,))
                    child.commit()
                    if (child.execute("PRAGMA integrity_check").fetchall() != [("ok",)]
                            or child.execute("SELECT count(*) FROM positions INDEXED BY source_key").fetchone() != (count,)
                            or child.execute("SELECT count(*) FROM position_disclosure").fetchone() != (len(records),)):
                        raise ValueError("disclosure successor failed physical count or integrity verification")
                pending.chmod(0o600)
                verify_sqlite_path(source, version)
                with pinned_checkpoint(pending, domain) as (final_pin, _):
                    target.hardlink_to(pending)
    verify_sqlite_path(target, file_version(target.lstat()))
    return dict(domain=domain, generation=next_review, predecessor=review_id, positions=count,
                disclosure_rows=len(records), sha256=final_pin, parent_sha256=source_pin,
                evidence_sha256=evidence_pin, review_evidence_sha256=review_pin,
                raw_archive_verified=raw_archive_verified, position_lineage_verified=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "target", "archive", "evidence", "review"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--domain", required=True, choices=FORMS)
    parser.add_argument("--source-sha256", required=True)
    parser.add_argument("--evidence-sha256", required=True)
    parser.add_argument("--raw-archive-root", type=Path,
                        help="verify every retained row using cached SEC complete submissions")
    args = parser.parse_args()
    try:
        result = stage_disclosure(args.source, args.target, args.archive, args.evidence,
                                  args.evidence_sha256, args.review, args.domain, args.source_sha256,
                                  raw_archive_root=args.raw_archive_root)
    except (OSError, EOFError, sqlite3.Error, ArithmeticError, KeyError, TypeError, ValueError,
            ElementTree.ParseError, ZlibError) as error:
        parser.error(str(error))
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
