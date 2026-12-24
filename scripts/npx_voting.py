#!/usr/bin/env python3
"""Independent, accession-immutable Form N-PX database. Read SEC archive, never change it."""
import argparse
from contextlib import contextmanager
import gzip
import io
import tarfile
import tempfile
from collections import Counter
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import time
import xml.etree.ElementTree as ET

FORMS = {"N-PX", "N-PX/A"}
SCHEMA = Path(__file__).with_suffix(".sql")
MAX_RAW = 1_000_000_000  # decompressed hard safety ceiling; not an in-memory allocation
CHUNK = 64 * 1024
MAX_HEADER = 2 * 1024 * 1024

def now():
    return datetime.now(timezone.utc).isoformat()

def local(tag):
    return tag.rsplit("}", 1)[-1]

def direct(node):
    return {local(c.tag): (c.text or "").strip() for c in node if not len(c)}

def values(node, name):
    return [(n.text or "").strip() for n in node.iter() if local(n.tag) == name and (n.text or "").strip()]

def one(node, name):
    found = set(values(node, name))
    if len(found) > 1:
        raise ValueError("ambiguous " + name)
    return next(iter(found), None)

def parse_date(value):
    if not value:
        return None
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%Y%m%d"):
        try:
            return datetime.strptime(value, fmt).date().isoformat()
        except ValueError:
            pass
    return None

def quantity(value):
    if not value or value.upper() in {"N/A","NA","NONE"}:
        return None
    try:
        d = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError("invalid reported shares") from exc
    if not d.is_finite() or d < 0:
        raise ValueError("invalid reported shares")
    return str(d)

def cusip_id(value):
    value = (value or "").upper()
    if not re.fullmatch(r"[0-9A-Z*@#]{9}", value) or value == "000000000":
        return None
    alphabet = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ*@#"
    s = 0
    for i,c in enumerate(value[:-1]):
        n = alphabet.index(c) * (1 + i%2)
        s += n//10 + n%10
    return "cusip:"+value if value[-1] == str((-s)%10) else None

def proposal(node, ordinal):
    d = direct(node)
    issuer = d.get("issuerName", "").strip()
    description = d.get("voteDescription", "").strip()
    meeting = parse_date(d.get("meetingDate"))
    if issuer.upper() in {"NONE", "0", "N/A", ""} and description.upper() in {"NONE", "0", "N/A", ""}:
        return None
    if not issuer or not description or not meeting:
        raise ValueError(f"proposal {ordinal} lacks issuer, description or valid date")
    splits = [direct(n) for n in node.iter() if local(n.tag) == "voteRecord"]
    total = quantity(d.get("sharesVoted"))
    amounts = [quantity(s.get("sharesVoted")) for s in splits]
    if total is not None and amounts and all(x is not None for x in amounts):
        summed = sum(map(Decimal, amounts))
        if summed != Decimal(total):
            raise ValueError(f"split shares do not reconcile with proposal shares (source row {ordinal}, reported {total}, split sum {summed})")
    return d, meeting, sorted(set(values(node, "categoryType"))), sorted(set(values(node, "voteSeries"))), sorted(set(values(node, "voteManager"))), splits


class SubmissionScanner:
    """Bounded SGML delimiter scanner; hashes decompressed original as it is read."""
    def __init__(self, source):
        self.source = source
        self.buf = b""
        self.digest = hashlib.sha256()
        self.size = 0

    def until(self, pattern, sink=None, required=True):
        # All wrappers here are fixed ASCII tokens shorter than 32 bytes.
        while True:
            match = pattern.search(self.buf)
            if match:
                if sink:
                    sink(self.buf[:match.start()])
                self.buf = self.buf[match.end():]
                return match.group().upper()
            if len(self.buf) > 32:
                if sink:
                    sink(self.buf[:-32])
                self.buf = self.buf[-32:]
            chunk = self.source.read(CHUNK)
            if not chunk:
                if required:
                    raise ValueError("unterminated SEC document wrapper")
                return None
            self.size += len(chunk)
            if self.size > MAX_RAW:
                raise ValueError("decompressed original exceeds streaming safety ceiling")
            self.digest.update(chunk)
            self.buf += chunk


def parse_stream(source, accept):
    """Spool one XML document at a time; keep at most one proposal tree in memory."""
    scan = SubmissionScanner(source)
    period = cover = None
    count = source_ordinal = 0
    opening = re.compile(rb"<SEC-HEADER>|<XML>", re.I)
    while (tag := scan.until(opening, required=False)) is not None:
        if tag == b"<SEC-HEADER>":
            if period is not None:
                raise ValueError("multiple SEC headers")
            header = bytearray()
            def header_sink(chunk):
                if len(header) + len(chunk) > MAX_HEADER:
                    raise ValueError("SEC header exceeds safety ceiling")
                header.extend(chunk)
            scan.until(re.compile(rb"</SEC-HEADER>", re.I), header_sink)
            periods = set(re.findall(rb"(?im)^\s*CONFORMED PERIOD OF REPORT:\s*([0-9]{8})\s*$", header))
            if len(periods) != 1:
                raise ValueError("ambiguous report period")
            period = parse_date(next(iter(periods)).decode())
            if not period:
                raise ValueError("invalid report period")
            continue
        with tempfile.TemporaryFile() as doc:
            tail = b""
            started = False
            def xml_sink(chunk):
                nonlocal tail, started
                if re.search(rb"<!DOCTYPE|<!ENTITY", tail + chunk, re.I):
                    raise ValueError("unsafe XML declaration")
                tail = (tail + chunk)[-16:]
                if not started:
                    chunk = chunk.lstrip()
                    started = bool(chunk)
                doc.write(chunk)
            scan.until(re.compile(rb"</XML>", re.I), xml_sink)
            document_size = doc.tell()
            doc.seek(0)
            stack = []
            kind = None
            for event, node in ET.iterparse(doc, events=("start", "end")):
                if event == "start":
                    stack.append(node)
                    if len(stack) == 1:
                        kind = local(node.tag)
                        if kind == "edgarSubmission" and document_size > MAX_HEADER:
                            raise ValueError("primary cover exceeds safety ceiling")
                    continue
                if len(stack) == 2 and kind != "edgarSubmission":
                    if kind == "proxyVoteTable" and local(node.tag) == "proxyTable":
                        source_ordinal += 1
                        row = proposal(node, source_ordinal)
                        if row is not None:
                            count += 1
                            accept(count, row)
                    # Remove parsed subtrees rather than retaining one element per proposal.
                    stack[0].remove(node)
                    node.clear()
                if len(stack) == 1 and kind == "edgarSubmission":
                    if cover is not None:
                        raise ValueError("multiple primary documents")
                    cover = (one(node, "periodOfReport"), one(node, "reportType"), one(node, "amendmentType"))
                stack.pop()
    if period is None:
        raise ValueError("SEC header absent")
    if cover is None:
        raise ValueError("primary N-PX XML absent")
    if parse_date(cover[0]) != period:
        raise ValueError("primary and SEC header period disagree")
    report_type = cover[1]
    if not report_type:
        raise ValueError("report type absent")
    notice = "NOTICE" in report_type.upper()
    if notice and count:
        raise ValueError("notice contains voting records; review")
    state = "parsed" if count else "notice" if notice else "review"
    return period, report_type, cover[2], state, count, scan.digest.hexdigest()


def parse(raw):
    # Compatibility helper for small fixture callers. Production ingestion does not retain rows.
    rows = []
    period, kind, amend, state, _, _ = parse_stream(io.BytesIO(raw), lambda ordinal, row: rows.append(row))
    return period, kind, amend, state, rows


@contextmanager
def original_stream(root, record):
    """Reuse checksummed shared archive shards without modifying the SEC worker."""
    import sec_history
    path = root / record["raw_file"]
    if path.exists():
        with gzip.open(path, "rb") as source:
            yield source
    else:
        payload = sec_history.release_bytes(record["release_asset_url"], record["release_asset_sha256"])
        with tarfile.open(fileobj=io.BytesIO(payload)) as archive:
            member = archive.extractfile(record["raw_file"])
            if member is None:
                raise ValueError("SEC submission missing from release shard")
            with member, gzip.GzipFile(fileobj=member, mode="rb") as source:
                yield source

def open_db(path):
    db=sqlite3.connect(path)
    db.executescript(SCHEMA.read_text())
    return db

def inventory(db, entries):
    with db:
        db.executemany("""INSERT INTO archive_inventory VALUES (?,?,?,?,?,?,?,?)
        ON CONFLICT(accession) DO UPDATE SET archive_status=excluded.archive_status,raw_sha256=excluded.raw_sha256""",
        [(a,r["cik"].zfill(10),r["name"],r["form"],r["filing_date"],r["source"],r["status"],r.get("sha256")) for a,r in entries])

def insert_proposal(db, accession, ordinal, row):
    d, meeting, categories, series, managers, splits = row
    key=(accession,ordinal)
    db.execute("INSERT INTO proposals VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(*key,
        d["issuerName"],d.get("cusip"),d.get("isin"),d.get("figi"),cusip_id(d.get("cusip")),meeting,
        d["voteDescription"],d.get("voteSource"),quantity(d.get("sharesVoted")),quantity(d.get("sharesOnLoan")),
        d.get("voteOtherInfo"),json.dumps(d,sort_keys=True)))
    for i,s in enumerate(splits,1):
        db.execute("INSERT INTO vote_splits VALUES (?,?,?,?,?,?,?)",(*key,i,
            (s.get("howVoted") or "").upper() or None,quantity(s.get("sharesVoted")),
            (s.get("managementRecommendation") or "").upper() or None,json.dumps(s,sort_keys=True)))
    for table, vals in (("proposal_categories",categories),("proposal_series",series),("proposal_managers",managers)):
        db.executemany("INSERT INTO "+table+" VALUES (?,?,?)",[(*key,v) for v in vals])

def ingest_stream(db, accession, source):
    expected = db.execute("SELECT raw_sha256 FROM archive_inventory WHERE accession=?", (accession,)).fetchone()
    if not expected or not expected[0]:
        raise ValueError("archive checksum absent")
    existing = db.execute("SELECT raw_sha256 FROM filings WHERE accession=?", (accession,)).fetchone()
    if existing:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
        if digest != expected[0] or digest != existing[0]:
            raise ValueError("immutable accession changed or archive checksum mismatch")
        return False
    # Stage every row in one SQLite transaction. An incomplete document, invalid row,
    # bad cover or wrong hash rolls back every record from this accession.
    with db:
        db.execute("INSERT INTO filings VALUES (?,?,?,?,?,?,?,?)",
                   (accession, "pending", "pending", None, expected[0], "review", 0, now()))
        period, kind, amend, state, count, digest = parse_stream(
            source, lambda ordinal, row: insert_proposal(db, accession, ordinal, row))
        if digest != expected[0]:
            raise ValueError("archive checksum mismatch")
        db.execute("UPDATE filings SET report_period=?,report_type=?,amendment_type=?,parse_state=?,proposal_count=? WHERE accession=?",
                   (period, kind, amend, state, count, accession))
        db.execute("DELETE FROM ingestion_errors WHERE accession=?", (accession,))
    return True


def ingest(db, accession, raw):
    return ingest_stream(db, accession, io.BytesIO(raw))

def manifest(db,source_commit):
    if db.execute("PRAGMA integrity_check").fetchone()[0]!="ok" or db.execute("PRAGMA foreign_key_check").fetchone():
        raise ValueError("database integrity failure")
    if db.execute("SELECT count(*) FROM filings f WHERE f.proposal_count!=(SELECT count(*) FROM proposals p WHERE p.accession=f.accession)").fetchone()[0]:
        raise ValueError("filing proposal counts disagree")
    result={"generated_at":now(),"source_commit":source_commit,"scope":"calendar 2026 archive inventory; reporting cycle and meeting year separate; candidate, not full coverage",
       "inventory_by_quarter":db.execute("""SELECT substr(filing_date,1,4)||'-Q'||((cast(substr(filing_date,6,2) AS integer)-1)/3+1),
            form,archive_status,count(*) FROM archive_inventory GROUP BY 1,2,3 ORDER BY 1,2,3""").fetchall()}
    for table in ("archive_inventory","filings","proposals","vote_splits","proposal_series","proposal_categories","annual_votes","ingestion_errors"):
        result[table]=db.execute("SELECT count(*) FROM "+table).fetchone()[0]
    result["error_detail"] = db.execute("SELECT accession,error,attempts FROM ingestion_errors ORDER BY accession").fetchall()
    result["filing_states"]=db.execute("SELECT parse_state,count(*) FROM filings GROUP BY 1").fetchall()
    result["coverage_by_reporting_year"]=db.execute("SELECT voting_year,report_type,count(*) FROM as_filed_votes GROUP BY 1,2").fetchall()
    result["issuer_probe"]={ticker:db.execute("SELECT count(*) FROM as_filed_votes WHERE security_id=?",("cusip:"+cusip,)).fetchone()[0] for ticker,cusip in {"NVDA":"67066G104","KDP":"49271V100"}.items()}
    return result

def main():
    import sec_history
    import gzip
    ap=argparse.ArgumentParser()
    ap.add_argument("--archive-root",type=Path,required=True)
    ap.add_argument("--db",type=Path,required=True)
    ap.add_argument("--manifest",type=Path,required=True)
    ap.add_argument("--source-commit",required=True)
    ap.add_argument("--limit",type=int,default=20)
    ap.add_argument("--seconds",type=int,default=540)
    ap.add_argument("--retry-errors-only",action="store_true")
    args=ap.parse_args()
    history=args.archive_root/"history"
    state=sec_history.load(history/"archive_state.json.gz",{})
    # The accession catalogue is the denominator; archive state also keeps failure/deferred records.
    candidates={}
    for path in sorted((history/"catalogue").glob("2026*.json.gz")):
        entries=sec_history.load(path,[])
        if not isinstance(entries,list):
            raise ValueError("unexpected catalogue structure")
        for r in entries:
            if r.get("form") in FORMS and r["filing_date"].startswith("2026"):
                candidates[r["accession"]]=dict(r,status="discovered")
    for a,r in state.items():
        if r.get("form") in FORMS and r.get("filing_date","").startswith("2026"):
            candidates[a]=dict(r)
    if not candidates:
        raise ValueError("no N-PX catalogue or archive inventory")
    args.db.parent.mkdir(parents=True,exist_ok=True)
    db=open_db(args.db)
    inventory(db,candidates.items())
    done={r[0] for r in db.execute("SELECT accession FROM filings")}
    failures={r[0]:r[1] for r in db.execute("SELECT accession,attempts FROM ingestion_errors")}
    queue=sorted(((a,r) for a,r in candidates.items() if r["status"]=="archived" and a not in done),
      key=lambda ar:(failures.get(ar[0],0),not ("2026-07-01"<=ar[1]["filing_date"]<="2026-09-30"),
                    ar[1].get("release_asset_url",""), ar[0]))
    if args.retry_errors_only:
        queue = [(a,r) for a,r in queue if a in failures]
    start=time.monotonic()
    for a,r in queue[:args.limit]:
        if time.monotonic()-start>args.seconds:break
        try:
            with original_stream(args.archive_root, r) as source:
                ingest_stream(db, a, source)
        except Exception as exc:
            with db:
                db.execute("""INSERT INTO ingestion_errors VALUES(?,?,?,1)
                ON CONFLICT(accession) DO UPDATE SET attempted_at=excluded.attempted_at,error=excluded.error,attempts=attempts+1""",(a,now(),str(exc)[:500]))
    report=manifest(db,args.source_commit)
    db.close()
    report["database_sha256"]=hashlib.file_digest(args.db.open("rb"),"sha256").hexdigest()
    args.manifest.write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report))
    if not report["proposals"]:
        raise SystemExit("No voting proposals loaded; inspect candidate error records")

if __name__=="__main__":
    main()

