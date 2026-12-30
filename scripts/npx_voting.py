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

def parse_meeting_date(value):
    """Normalize an unambiguous day-first slash date without changing report periods.

    SEC-source replay: accession 0002011081-26-000013, source row 37,
    14/10/2025, corroborated by issuer DEF 14A 0001193125-25-191749.
    Preserve the original string in raw_fields. Ambiguous slash dates still use
    the existing US convention; never infer a whole filing's date convention.
    """
    standard=parse_date(value)
    if standard is not None or not value:
        return standard
    match=re.fullmatch(r"([0-9]{1,2})/([0-9]{1,2})/([0-9]{4})",value)
    if not match or not (13<=int(match[1])<=31 and 1<=int(match[2])<=12):
        return None
    try:
        return datetime.strptime(value,"%d/%m/%Y").date().isoformat()
    except ValueError:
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

# Form N-PX Item 1(i)-(k) reports votes, not holdings/eligibility. Classification
# must never turn a discrepancy in those voted-share fields into a non-vote.
VOTE_DIRECTIONS = {
    "FOR":"FOR", "AGAINST":"AGAINST", "ABSTAIN":"ABSTAIN", "WITHHOLD":"WITHHOLD",
    "ONE YEAR":"ONE_YEAR", "1 YEAR":"ONE_YEAR",
    "TWO YEARS":"TWO_YEARS", "2 YEARS":"TWO_YEARS",
    "THREE YEARS":"THREE_YEARS", "3 YEARS":"THREE_YEARS",
    "NO VOTE":"NOT_VOTED", "NOT VOTED":"NOT_VOTED", "DID NOT VOTE":"NOT_VOTED",
}
CAST_DIRECTIONS = {"FOR","AGAINST","ABSTAIN","WITHHOLD","ONE_YEAR","TWO_YEARS","THREE_YEARS"}

def normalized_direction(value):
    # Only explicit vocabulary. NONE, blanks and TAKE NO ACTION are ambiguous.
    return VOTE_DIRECTIONS.get(" ".join((value or "").upper().split()), "UNRESOLVED")

def vote_metrics(total, loaned, splits):
    """Pure classification: preserve original quantities, never infer eligible shares."""
    total = quantity(total)
    loaned = quantity(loaned)
    detail = []
    splits = tuple(splits)
    amounts = [quantity(s.get("sharesVoted")) for s in splits]
    # Two additional explicit zero-vote literals are corroborated by complete
    # source rows with zero parent and every split exactly zero. "DO NOT VOTE"
    # alone can be an instruction rather than a result, so require those exact
    # quantities. These aliases never establish eligible/non-voted shares and
    # never classify a positive, missing, or mixed-quantity row as NOT_VOTED.
    zero_only = (total is not None and Decimal(total) == 0 and bool(amounts)
                 and all(a is not None and Decimal(a) == 0 for a in amounts))
    for s, amount in zip(splits, amounts):
        category = normalized_direction(s.get("howVoted"))
        if zero_only and " ".join((s.get("howVoted") or "").upper().split()) in {
                "DO NOT VOTE", "NO SHARES VOTED"}:
            category = "NOT_VOTED"
        if category == "NOT_VOTED" and (amount is None or Decimal(amount) != 0):
            # A positive/missing quantity in Item 1(k)'s voted-shares field
            # cannot be reinterpreted as a known non-voted share count.
            category = "UNRESOLVED"
        detail.append((category, amount))
    dtotal = Decimal(total) if total is not None else None
    complete = bool(detail) and all(x[1] is not None for x in detail)
    split_sum = sum((Decimal(x[1]) for x in detail), Decimal(0)) if complete else None
    classified = sum((Decimal(a) for c,a in detail if c in CAST_DIRECTIONS and a is not None), Decimal(0))
    explicit_no_vote = any(c == "NOT_VOTED" for c,a in detail)
    ambiguous = any(c == "UNRESOLVED" and (a is None or Decimal(a) != 0) for c,a in detail)
    if dtotal is None:
        status = "missing_reported_total"
    elif complete and split_sum != dtotal:
        status = "numeric_mismatch"
    elif dtotal == 0 and (not detail or (complete and split_sum == 0)):
        status = "zero_voted"
    elif not complete:
        status = "missing_vote_detail"
    elif ambiguous or classified != dtotal:
        status = "unresolved_direction"
    else:
        status = "reconciled"
    # On a conflict both the parent and split amounts are raw evidence only.
    # Do not represent the difference as a direction or eligible non-votes.
    trusted_voted = total if status in ("reconciled","zero_voted") else None
    unresolved = str(dtotal-classified) if status=="unresolved_direction" and dtotal is not None else None
    return {"status":status,"reported_voted":total,"reported_loaned":loaned,
            "split_sum":str(split_sum) if split_sum is not None else None,
            "classified_voted":str(classified) if status in ("reconciled","zero_voted","unresolved_direction") else None,
            "unresolved_direction_shares":unresolved,
            "trusted_voted":trusted_voted,"explicit_no_vote":int(explicit_no_vote),
            "split_classifications":detail}

def write_vote_metrics(db, accession, ordinal, total, loaned, splits):
    m=vote_metrics(total,loaned,splits)
    key=(accession,ordinal)
    db.execute("""INSERT INTO proposal_vote_metrics
      (accession,ordinal,status,reported_voted,reported_loaned,split_sum,classified_voted,
       unresolved_direction_shares,trusted_voted,explicit_no_vote)
      VALUES (?,?,?,?,?,?,?,?,?,?)""",
      (*key,*(m[k] for k in ("status","reported_voted","reported_loaned","split_sum","classified_voted",
                             "unresolved_direction_shares","trusted_voted","explicit_no_vote"))))
    db.executemany("INSERT INTO vote_split_classifications VALUES (?,?,?,?)",
                   [(*key,i,c) for i,(c,_) in enumerate(m["split_classifications"],1)])
    return m

def backfill_vote_metrics(db, limit=10000):
    """Bounded, resumable, derived-only migration of existing as-filed proposals."""
    if type(limit) is not int or not 1 <= limit <= 100000:
        raise ValueError("backfill limit must be 1..100000")
    rows=db.execute("""SELECT p.accession,p.ordinal,p.shares_voted,p.shares_loaned
      FROM proposals p LEFT JOIN proposal_vote_metrics m USING(accession,ordinal)
      WHERE m.accession IS NULL ORDER BY p.accession,p.ordinal LIMIT ?""",(limit,)).fetchall()
    with db:
        for accession,ordinal,total,loaned in rows:
            splits=[{"howVoted":r[0],"sharesVoted":r[1]} for r in db.execute(
                "SELECT how_voted,shares_voted FROM vote_splits WHERE accession=? AND ordinal=? ORDER BY split_ordinal",
                (accession,ordinal))]
            write_vote_metrics(db,accession,ordinal,total,loaned,splits)
    return len(rows)

def record_vote_eligibility(db, accession, ordinal, eligible_shares, record_date, source_url, source_sha256,
                            evidence_locator, source_kind, scope_verified=False):
    """Store independently verified same-proposal eligibility (excludes unrecalled loans).
    An operator must verify exact filer/series/manager/security/record-date scope.
    This API accepts no quarter-end holdings or inferred holdings denominator.
    """
    if scope_verified is not True or not source_url or not evidence_locator or not re.fullmatch(r"[0-9a-f]{64}",source_sha256 or ""):
        raise ValueError("verified exact-scope eligibility evidence required")
    if source_kind not in ("record_date_voting_entitlement","meeting_specific_voting_entitlement"):
        raise ValueError("exact voting entitlement source kind required; holdings are not eligibility")
    if not source_url.startswith("https://"):
        raise ValueError("verified source HTTPS URL required")
    if not record_date or parse_date(record_date) != record_date:
        raise ValueError("record date must be ISO date")
    row=db.execute("""SELECT p.meeting_date,m.trusted_voted FROM proposals p
      JOIN proposal_vote_metrics m USING(accession,ordinal) WHERE p.accession=? AND p.ordinal=?""",
      (accession,ordinal)).fetchone()
    if not row or not row[0] or record_date>row[0]:
        raise ValueError("matching proposal and record date required")
    eligible=quantity(eligible_shares)
    if eligible is None or row[1] is None or Decimal(eligible)<Decimal(row[1]):
        raise ValueError("eligible shares must be known, reconciled, and >= voted shares")
    unvoted=str(Decimal(eligible)-Decimal(row[1]))
    # Exact share values stored as text. Rate is presentation-only REAL.
    rate=float(Decimal(row[1])/Decimal(eligible)) if Decimal(eligible)>0 else None
    with db:
        db.execute("""INSERT INTO vote_eligibility
        (accession,ordinal,eligible_shares,record_date,source_url,source_sha256,evidence_locator,source_kind,eligible_not_voted,participation_rate)
        VALUES (?,?,?,?,?,?,?,?,?,?)""",(accession,ordinal,eligible,record_date,source_url,source_sha256,evidence_locator,source_kind,unvoted,rate))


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

def valid_isin(value):
    """ISO 6166 syntax/checksum only; this is not a security-master lookup."""
    value = (value or "").upper()
    if not re.fullmatch(r"[A-Z]{2}[A-Z0-9]{9}[0-9]", value):
        return False
    expanded = "".join(str(ord(c) - 55) if c.isalpha() else c for c in value)
    digits = [int(c) * (2 if i % 2 else 1) for i, c in enumerate(reversed(expanded))]
    return sum(n // 10 + n % 10 for n in digits) % 10 == 0


def identifier_pair_evidence(cusip, isin):
    """Diagnostic comparison of as-filed US/CA pair; never substitute an identifier.

    CGS documents CUSIP positions 3--11 in its ISINs. Restrict comparison to
    US/CA and a valid ISIN checksum. The nested CUSIP must also independently
    pass its checksum before a pair can be called consistent or discordant.
    Other ISIN jurisdictions, absent/invalid ISINs and CUSIP-only records
    are outside the comparison scope, not verified identities.
    """
    c, i = (cusip or "").upper(), (isin or "").upper()
    if not i.startswith(("US", "CA")) or not valid_isin(i):
        return "outside_comparison_scope", None
    nested = i[2:11]
    if not cusip_id(nested):
        return "embedded_cusip_checksum_invalid", nested
    if not cusip_id(c):
        return "reported_cusip_missing" if not c else "reported_cusip_invalid", nested
    return ("pair_consistent" if c == nested else "pair_discordant"), nested


def write_identifier_exception(db, accession, ordinal, cusip, isin):
    status, nested = identifier_pair_evidence(cusip, isin)
    if status not in ("outside_comparison_scope", "pair_consistent"):
        db.execute("""INSERT INTO proposal_identifier_exceptions
          (accession,ordinal,status,reported_cusip,reported_isin,isin_embedded_token)
          VALUES (?,?,?,?,?,?)""", (accession, ordinal, status, cusip, isin, nested))
    return status


def finish_identifier_check(db, accession, counts):
    fields = ("outside_comparison_scope", "pair_consistent", "pair_discordant",
              "reported_cusip_invalid", "reported_cusip_missing", "embedded_cusip_checksum_invalid")
    values = [counts.get(status, 0) for status in fields]
    n = db.execute("SELECT proposal_count FROM filings WHERE accession=?", (accession,)).fetchone()
    if n is None or sum(values) != n[0]:
        raise ValueError("identifier comparison coverage does not match filing")
    db.execute("INSERT INTO filing_identifier_checks VALUES (?,?,?,?,?,?,?,?)",
               (accession, sum(values), *values))


def backfill_identifier_check(db, accession, max_rows=500000):
    """Explicit bounded derived-only replay for one already retained filing."""
    if type(max_rows) is not int or not 1 <= max_rows <= 500000:
        raise ValueError("max_rows must be 1..500000")
    with db:
        filing = db.execute("SELECT proposal_count FROM filings WHERE accession=?", (accession,)).fetchone()
        if not filing or filing[0] > max_rows:
            raise ValueError("unknown or out-of-bound filing")
        if db.execute("SELECT 1 FROM filing_identifier_checks WHERE accession=?", (accession,)).fetchone():
            return False
        if db.execute("SELECT 1 FROM proposal_identifier_exceptions WHERE accession=?", (accession,)).fetchone():
            raise ValueError("partial identifier evidence; explicit review required")
        counts = Counter()
        for ordinal, cusip, isin in db.execute(
                "SELECT ordinal,cusip,isin FROM proposals WHERE accession=? ORDER BY ordinal", (accession,)):
            counts[write_identifier_exception(db, accession, ordinal, cusip, isin)] += 1
        finish_identifier_check(db, accession, counts)
    return True


def proposal(node, ordinal, reviewed_meeting=None):
    d = direct(node)
    issuer = d.get("issuerName", "").strip()
    description = d.get("voteDescription", "").strip()
    meeting = reviewed_meeting if reviewed_meeting is not None else parse_date(d.get("meetingDate"))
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


class ReviewedMeetingDates:
    """Exact accession-scoped source date policy; no heuristic global date switch."""
    def __init__(self, policy):
        self.policy=policy
        self.mode=policy["date_policy"]
        self.witnesses={w["ordinal"]:w for w in policy["witnesses"]}
        self.seen=set()
        self.digest=hashlib.sha256()
        self.patterns=Counter()
        self.dates=[]
        self.rows=0

    def normalize(self,node,ordinal):
        if self.rows>=self.policy["expected_proposals"]:
            raise ValueError("reviewed date row count exceeds exact source bound")
        d=direct(node); raw=d.get("meetingDate")
        m=re.fullmatch(r"([0-9]{1,2})/([0-9]{1,2})/([0-9]{4})",raw or "")
        if not m:
            raise ValueError("reviewed date policy requires exact slash-date source row")
        a,b=map(int,m.groups()[:2])
        pattern="day_first" if a>12 else "month_first" if b>12 else "ambiguous" if a!=b else "symmetric"
        self.patterns[pattern]+=1
        if self.mode=="homogeneous_day_first":
            if pattern=="month_first":
                raise ValueError("contradictory month-first source date")
            try: normalized=datetime.strptime(raw,"%d/%m/%Y").date().isoformat()
            except ValueError:raise ValueError("invalid reviewed day-first source date")
        elif self.mode=="explicit_mixed":
            normalized=parse_meeting_date(raw)
            if pattern in ("ambiguous","day_first") and ordinal not in self.witnesses:
                raise ValueError("mixed date source row lacks issuer evidence")
            if ordinal in self.witnesses:normalized=self.witnesses[ordinal]["normalized"]
        else:raise ValueError("unsupported reviewed date policy")
        if normalized is None or normalized not in (parse_date(raw),self._day(raw)):
            raise ValueError("reviewed date is not an exact interpretation of raw date")
        if ordinal in self.witnesses:
            w=self.witnesses[ordinal]
            if (w["issuer"],w["cusip"],w["raw"],w["normalized"])!=(d.get("issuerName"),d.get("cusip"),raw,normalized):
                raise ValueError("reviewed issuer-date witness mismatch")
            self.seen.add(ordinal)
        record=[ordinal,d.get("issuerName"),d.get("cusip"),raw,normalized]
        self.digest.update((json.dumps(record,ensure_ascii=False,separators=(",",":"))+"\n").encode())
        self.dates.append(normalized)
        self.rows+=1
        return normalized

    @staticmethod
    def _day(raw):
        try:return datetime.strptime(raw,"%d/%m/%Y").date().isoformat()
        except ValueError:return None

    def finish(self,period,accepted_count):
        p=self.policy
        if (self.rows!=p["expected_proposals"] or accepted_count!=self.rows or period!=p["report_period"]
            or self.seen!=set(self.witnesses) or dict(self.patterns)!=p["date_patterns"]
            or self.digest.hexdigest()!=p["date_vector_sha256"]):
            raise ValueError("reviewed complete date vector or source census mismatch")
        if self.mode=="homogeneous_day_first" and not self.patterns["day_first"]:
            raise ValueError("no unambiguous day-first source evidence")
        if not all(p["report_start"]<=d<=period for d in self.dates):
            raise ValueError("reviewed meeting date outside reporting cycle")


def parse_stream(source, accept, date_review=None, *, source_scope=None):
    """Spool one XML document at a time; keep at most one proposal tree in memory.

    Optional source_scope receives exact header, primary cover, and ballot nodes
    before they are cleared. This is a *separate* derived evidence sink; existing
    parser tuple, legacy immutable SQL rows, metrics and annual gate are unchanged.
    Callers must keep sink writes transactional until the returned raw hash matches
    the pinned original. Nodes are transient; a sink must not retain them.
    """
    scan = SubmissionScanner(source)
    period = cover = None
    count = source_ordinal = 0
    dates=ReviewedMeetingDates(date_review) if date_review is not None else None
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
            if source_scope is not None:
                source_scope.header(bytes(header))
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
                        row = proposal(node, source_ordinal, dates.normalize(node,source_ordinal) if dates else None)
                        if row is not None:
                            count += 1
                            accept(count, row)
                        if source_scope is not None:
                            source_scope.ballot(node, source_ordinal, count if row is not None else None, row)
                    # Remove parsed subtrees rather than retaining one element per proposal.
                    stack[0].remove(node)
                    node.clear()
                if len(stack) == 1 and kind == "edgarSubmission":
                    if cover is not None:
                        raise ValueError("multiple primary documents")
                    cover = (one(node, "periodOfReport"), one(node, "reportType"), one(node, "amendmentType"))
                    if source_scope is not None:
                        source_scope.cover(node)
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
    if dates:dates.finish(period,count)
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
    write_vote_metrics(db, accession, ordinal, d.get("sharesVoted"), d.get("sharesOnLoan"), splits)
    for table, vals in (("proposal_categories",categories),("proposal_series",series),("proposal_managers",managers)):
        db.executemany("INSERT INTO "+table+" VALUES (?,?,?)",[(*key,v) for v in vals])

def ingest_stream(db, accession, source, date_review=None):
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
        identity_counts = Counter()
        def accept(ordinal, row):
            insert_proposal(db, accession, ordinal, row)
            identity_counts[write_identifier_exception(
                db, accession, ordinal, row[0].get("cusip"), row[0].get("isin"))] += 1
        period, kind, amend, state, count, digest = parse_stream(source, accept, date_review)
        if digest != expected[0]:
            raise ValueError("archive checksum mismatch")
        db.execute("UPDATE filings SET report_period=?,report_type=?,amendment_type=?,parse_state=?,proposal_count=? WHERE accession=?",
                   (period, kind, amend, state, count, accession))
        finish_identifier_check(db, accession, identity_counts)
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
    result["vote_metric_coverage"] = dict(db.execute(
        "SELECT status,count(*) FROM proposal_vote_metrics GROUP BY status").fetchall())
    result["vote_metric_unclassified"] = db.execute(
        "SELECT count(*) FROM proposals p LEFT JOIN proposal_vote_metrics m USING(accession,ordinal) WHERE m.accession IS NULL").fetchone()[0]
    result["eligible_denominator_proposals"] = db.execute("SELECT count(*) FROM vote_eligibility").fetchone()[0]
    result["error_detail"] = db.execute("SELECT accession,error,attempts FROM ingestion_errors ORDER BY accession").fetchall()
    result["filing_states"]=db.execute("SELECT parse_state,count(*) FROM filings GROUP BY 1").fetchall()
    result["coverage_by_reporting_year"]=db.execute("SELECT voting_year,report_type,count(*) FROM as_filed_votes GROUP BY 1,2").fetchall()
    result["issuer_probe"]={ticker:db.execute("SELECT count(*) FROM as_filed_votes WHERE security_id=?",("cusip:"+cusip,)).fetchone()[0] for ticker,cusip in {"NVDA":"67066G104","KDP":"49271V100"}.items()}
    return result

def main():
    import sec_history
    import gzip
    ap=argparse.ArgumentParser()
    ap.add_argument("--archive-root",type=Path)
    ap.add_argument("--db",type=Path,required=True)
    ap.add_argument("--manifest",type=Path)
    ap.add_argument("--source-commit")
    ap.add_argument("--limit",type=int,default=20)
    ap.add_argument("--seconds",type=int,default=540)
    ap.add_argument("--retry-errors-only",action="store_true")
    ap.add_argument("--backfill-classifications-only", action="store_true",
                    help="derive metrics for existing candidate rows in bounded batches; no archive or new ingestion")
    args=ap.parse_args()
    if args.backfill_classifications_only:
        if not args.db.is_file():
            raise SystemExit("existing candidate database required")
        db=open_db(args.db)
        started=time.monotonic()
        count=0
        while count<args.limit and time.monotonic()-started<args.seconds:
            added=backfill_vote_metrics(db,min(10000,args.limit-count))
            count+=added
            if not added: break
        pending=db.execute("SELECT count(*) FROM proposals p LEFT JOIN proposal_vote_metrics m USING(accession,ordinal) WHERE m.accession IS NULL").fetchone()[0]
        db.close()
        print(json.dumps({"classified":count,"remaining":pending}))
        return
    if not args.archive_root or not args.manifest or not args.source_commit:
        ap.error("archive ingestion requires --archive-root, --manifest and --source-commit")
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
