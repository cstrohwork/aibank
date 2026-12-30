#!/usr/bin/env python3
"""Accession-scoped N-PX manager/series fidelity overlay (schema v1).
Read immutable physical SQL and original SEC bytes; never mutate them or annual
admission. Preserve ordered literal XML references, not canonical manager IDs.
Exact path and complete-roster gates are separate from eligibility to publish.
"""
import argparse
import collections
import gzip
import hashlib
import json
import pathlib
import re
import sqlite3
import tarfile
import npx_voting as voting

P = pathlib.Path
SERIES = re.compile(r"S[0-9]{9}\Z")
SERIAL = re.compile(r"[1-9][0-9]*\Z")
COVER_NS = "http://www.sec.gov/edgar/npx"
BALLOT_NS = "http://www.sec.gov/edgar/document/npxproxy/informationtable"
PERIOD = "2026-06-30"
SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE filing_scope(accession TEXT PRIMARY KEY, cik TEXT NOT NULL, form TEXT NOT NULL,
 report_period TEXT NOT NULL, report_type TEXT NOT NULL, raw_sha256 TEXT NOT NULL,
 source_url TEXT NOT NULL, proposal_count INTEGER NOT NULL, cover_json TEXT NOT NULL,
 scope_reasons_json TEXT NOT NULL, admitted INTEGER NOT NULL CHECK(admitted=0));
CREATE INDEX filing_roster ON filing_scope(cik,report_period);
CREATE TABLE source_ballot(accession TEXT NOT NULL REFERENCES filing_scope(accession),
 ordinal INTEGER NOT NULL, source_ordinal INTEGER NOT NULL, row_sha256 TEXT NOT NULL,
 reasons_json TEXT NOT NULL, PRIMARY KEY(accession,ordinal), UNIQUE(accession,source_ordinal));
CREATE TABLE manager_declaration(accession TEXT NOT NULL REFERENCES filing_scope(accession),
 declaration_ordinal INTEGER NOT NULL, serial TEXT, fields_json TEXT NOT NULL,
 PRIMARY KEY(accession,declaration_ordinal));
CREATE INDEX declaration_serial ON manager_declaration(accession,serial);
CREATE TABLE manager_reference(accession TEXT NOT NULL, ordinal INTEGER NOT NULL,
 reference_ordinal INTEGER NOT NULL, xml_path TEXT NOT NULL, token TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('declared_in_this_accession','unresolved_source_reference','ambiguous_source_reference_association')),
 PRIMARY KEY(accession,ordinal,reference_ordinal),
 FOREIGN KEY(accession,ordinal) REFERENCES source_ballot(accession,ordinal));
CREATE INDEX reference_token ON manager_reference(accession,token);
CREATE TABLE series_declaration(accession TEXT NOT NULL REFERENCES filing_scope(accession),
 location TEXT NOT NULL CHECK(location IN ('header_xml','cover_xml','header_sgml')),
 declaration_ordinal INTEGER NOT NULL, series_id TEXT NOT NULL,
 PRIMARY KEY(accession,location,declaration_ordinal));
CREATE INDEX declared_series ON series_declaration(accession,series_id,location);
CREATE TABLE series_reference(accession TEXT NOT NULL, ordinal INTEGER NOT NULL,
 reference_ordinal INTEGER NOT NULL, series_id TEXT NOT NULL,
 PRIMARY KEY(accession,ordinal,reference_ordinal),
 FOREIGN KEY(accession,ordinal) REFERENCES source_ballot(accession,ordinal));
CREATE INDEX actual_series ON series_reference(series_id,accession,ordinal);
CREATE TABLE roster_gate(cik TEXT PRIMARY KEY, expected_accessions_json TEXT NOT NULL,
 decision_json TEXT NOT NULL, admitted INTEGER NOT NULL CHECK(admitted=0));
-- Distinct exact ballot/accession pairs; notice multiplicity cannot multiply ballots.
CREATE VIEW ballot_notice_overlap AS
 SELECT f.cik,f.report_period,b.accession,b.ordinal,b.series_id
 FROM series_reference b JOIN filing_scope f USING(accession)
 WHERE f.report_type='FUND VOTING REPORT'
 AND EXISTS(SELECT 1 FROM series_declaration d JOIN filing_scope n USING(accession)
 WHERE n.cik=f.cik AND n.report_period=f.report_period
 AND n.report_type='FUND NOTICE REPORT' AND d.location='cover_xml' AND d.series_id=b.series_id)
 GROUP BY f.cik,f.report_period,b.accession,b.ordinal,b.series_id;
"""


def require(condition, message):
    if not condition:
        raise ValueError(message)


def canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=True, separators=(",", ":"))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def file_sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def ro(path):
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)


def qname(ns, local):
    return f"{{{ns}}}{local}" if ns else local


def ns_of(node):
    return node.tag[1:].split("}", 1)[0] if node.tag.startswith("{") else ""


def exact_path(node, *parts):
    """Only direct elements of the root document namespace; no descendant guessing."""
    ns = ns_of(node)
    found = [node]
    for part in parts:
        found = [x for p in found for x in p if x.tag == qname(ns, part)]
    return found


def literal(node):
    return (node.text or "").strip()


def one_literal(node, *parts):
    xs = exact_path(node, *parts)
    return literal(xs[0]) if len(xs) == 1 and len(xs[0]) == 0 and literal(xs[0]) else None


def literals(node, *parts):
    return [literal(x) for x in exact_path(node, *parts)]


def source_manager_tokens(node):
    """Ordered path-addressed direct/nested tokens; preserve repeated tokens.
    Unsupported shapes are never silently treated as no manager reference."""
    reasons = set()
    if ns_of(node) not in (BALLOT_NS, ""):
        reasons.add("unexpected_ballot_namespace")
    direct_nodes = exact_path(node, "voteManager")
    nested = exact_path(node, "voteManager", "otherManagers", "otherManager")
    recognized = {id(x) for x in direct_nodes + nested}
    for x in node.iter():
        if voting.local(x.tag) in ("voteManager", "otherManager") and id(x) not in recognized:
            reasons.add("manager_element_outside_supported_path")
    result = []
    for mgr in direct_nodes:
        if literal(mgr):
            result.append(("voteManager", literal(mgr)))
            if len(mgr):
                reasons.add("mixed_direct_and_nested_manager")
        groups = exact_path(mgr, "otherManagers")
        if not literal(mgr) and not groups:
            reasons.add("empty_manager_reference")
        if any(x not in groups for x in mgr):
            reasons.add("unsupported_manager_child")
        for g in groups:
            members = exact_path(g, "otherManager")
            if not members or literal(g) or any(x not in members for x in g):
                reasons.add("unsupported_manager_group")
            for member in members:
                result.append(("voteManager/otherManagers/otherManager", literal(member)))
                if len(member) or not literal(member):
                    reasons.add("invalid_manager_reference_shape")
    if any(not SERIAL.fullmatch(t) for _, t in result):
        reasons.add("non_serial_manager_reference")
    if len({t for _, t in result}) != len(result):
        reasons.add("duplicate_literal_manager_reference")
    return result, sorted(reasons)


def source_series_tokens(node):
    actual = exact_path(node, "voteSeries")
    reasons = set()
    if any(voting.local(x.tag) == "voteSeries" and x not in actual for x in node.iter()):
        reasons.add("series_element_outside_supported_path")
    ts = [literal(n) for n in actual]
    if any(len(n) or not SERIES.fullmatch(literal(n)) for n in actual):
        reasons.add("invalid_series_reference")
    if len(set(ts)) != len(ts):
        reasons.add("duplicate_literal_series_reference")
    return ts, sorted(reasons)


def cover_evidence(node):
    header = ("headerData", "filerInfo")
    cover = ("formData", "coverPage")
    summary = ("formData", "summaryPage")
    series_header = ("headerData", "seriesClass", "reportSeriesClass", "rptSeriesClassInfo")
    series_cover = ("formData", "seriesPage")
    decl_nodes = exact_path(node, *summary, "otherManagers2", "investmentManagers")
    declarations = []
    reasons = set()
    if ns_of(node) not in (COVER_NS, ""):
        reasons.add("unexpected_cover_namespace")
    for x in decl_nodes:
        fields = [[voting.local(n.tag), literal(n)] for n in x if not len(n)]
        if any(len(n) or ns_of(n) != ns_of(node) for n in x):
            reasons.add("unsupported_manager_declaration_shape")
        declarations.append({"serial": one_literal(x, "serialNo"), "fields": fields})
    if any(voting.local(x.tag) == "investmentManagers" and x not in decl_nodes for x in node.iter()):
        reasons.add("manager_declaration_outside_supported_path")
    manager_count = one_literal(node, *summary, "otherIncludedManagersCount")
    serials = [x["serial"] for x in declarations]
    if manager_count is not None and (not manager_count.isdecimal() or int(manager_count) != len(serials)):
        reasons.add("manager_declaration_count_conflict")
    if manager_count is None and declarations:
        reasons.add("manager_declaration_count_missing")
    if any(t is None or not SERIAL.fullmatch(t) for t in serials) or len(set(serials)) != len(serials):
        reasons.add("invalid_or_duplicate_manager_serial")
    h = [one_literal(x, "seriesId") or "" for x in exact_path(node, *series_header)]
    c = literals(node, *series_cover, "seriesDetails", "seriesReports", "idOfSeries")
    cnt = one_literal(node, *series_cover, "seriesCount")
    if h or c or cnt is not None:
        if (not h or not c or set(h) != set(c) or len(h) != len(set(h))
                or len(c) != len(set(c)) or any(not SERIES.fullmatch(t) for t in h+c)
                or cnt != str(len(c))):
            reasons.add("header_cover_series_scope_conflict")
    result = {
        "cik": one_literal(node, *header, "filer", "issuerCredentials", "cik"),
        "submission_type": one_literal(node, "headerData", "submissionType"),
        "registrant_type": one_literal(node, *header, "registrantType"),
        "period": voting.parse_date(one_literal(node, *header, "periodOfReport")),
        "report_type": one_literal(node, *cover, "reportInfo", "reportType"),
        "file_number": one_literal(node, *cover, "fileNumber"),
        "reporting_person": one_literal(node, *cover, "reportingPerson", "name"),
        # Do not select a nested included manager or series LEI as the filer's LEI.
        "reporting_lei": one_literal(node, *cover, "leiNumber"),
        "amendment_fields": [one_literal(node, *cover, "amendmentInfo", name) for name in ("isAmendment", "amendmentNo", "amendmentType")],
        "year_or_quarter": one_literal(node, *cover, "yearOrQuarter"),
        "calendar_year": one_literal(node, *cover, "reportCalendarYear"),
        "explanation_flag": one_literal(node, *cover, "explanatoryInformation", "explanatoryChoice"),
        "confidential": one_literal(node, *cover, "reportInfo", "confidentialTreatment"),
        "manager_count": manager_count,
        "declarations": declarations,
        "header_series": h, "cover_series": c, "series_count": cnt,
        "reasons": sorted(reasons)
    }
    return result


class Capture:
    """Streaming hook; writes only the isolated overlay. No source node is retained."""
    def __init__(self, db, accession):
        self.db, self.a = db, accession
        self.cover_data = None
        self.header_data = None
        self.row_reasons = collections.Counter()
        self.source_rows = 0
        self.placeholders = 0
        self.refs = collections.Counter()
        self.series_counts = collections.Counter()

    def header(self, data):
        require(self.header_data is None, "duplicate header")
        self.header_data = {
            k: [x.decode("utf-8", errors="strict").strip() for x in re.findall(
                rb"(?im)^\s*" + k.encode() + rb":\s*([^\r\n]+)", data)]
            for k in ("ACCESSION NUMBER", "CONFORMED SUBMISSION TYPE", "CENTRAL INDEX KEY",
                      "CONFORMED PERIOD OF REPORT", "FILED AS OF DATE")}
        self.header_data["sgml_series"] = [x.decode("utf-8").strip() for x in re.findall(
            rb"<SERIES-ID>\s*([^\r\n<]+)", data)]

    def cover(self, node):
        require(self.cover_data is None, "duplicate cover")
        self.cover_data = cover_evidence(node)
        for pos, d in enumerate(self.cover_data["declarations"], 1):
            self.db.execute("INSERT INTO manager_declaration VALUES (?,?,?,?)",
                            (self.a, pos, d["serial"], canonical(d["fields"])))
        for location, vals in (("header_xml", self.cover_data["header_series"]),
                               ("cover_xml", self.cover_data["cover_series"])):
            self.db.executemany("INSERT INTO series_declaration VALUES (?,?,?,?)",
                                [(self.a, location, i, t) for i,t in enumerate(vals,1)])

    def ballot(self, node, source_ordinal, ordinal, row):
        require(self.cover_data is not None, "ballot before primary cover")
        require(source_ordinal == self.source_rows + 1, "source ordinal discontinuity")
        self.source_rows += 1
        refs, issues = source_manager_tokens(node)
        series, series_issues = source_series_tokens(node)
        reasons = set(issues + series_issues)
        if ordinal is None:
            self.placeholders += 1
            if refs or series or reasons:
                self.row_reasons["placeholder_contains_scope"] += 1
            return
        c = self.cover_data
        if c["report_type"] == "FUND VOTING REPORT":
            if not series:
                reasons.add("fund_ballot_missing_series")
            if set(series) - set(c["cover_series"]):
                reasons.add("ballot_series_not_declared_on_cover")
        serials = collections.Counter(d["serial"] for d in c["declarations"])
        rows = []
        for i, (path, token) in enumerate(refs, 1):
            if SERIAL.fullmatch(token) and serials[token] == 1:
                status = "declared_in_this_accession"
            elif serials[token] > 1:
                status = "ambiguous_source_reference_association"
                reasons.add("ambiguous_manager_reference")
            else:
                status = "unresolved_source_reference"
                reasons.add("unresolved_manager_reference")
            rows.append((self.a, ordinal, i, path, token, status))
            self.refs[status] += 1
        self.db.execute("INSERT INTO source_ballot VALUES (?,?,?,?,?)",
                        (self.a, ordinal, source_ordinal, sha(canonical(row).encode()),
                         canonical(sorted(reasons))))
        self.db.executemany("INSERT INTO manager_reference VALUES (?,?,?,?,?,?)", rows)
        self.db.executemany("INSERT INTO series_reference VALUES (?,?,?,?)",
                            [(self.a,ordinal,i,t) for i,t in enumerate(series,1)])
        self.series_counts.update(series)
        self.row_reasons.update(reasons)

    def finish(self, src, result):
        period, typ, amend, state, count, digest = result
        h, c = self.header_data, self.cover_data
        require(h and c and digest == src["sha256"], "source identity or digest missing")
        for k,val in {"ACCESSION NUMBER":self.a,"CONFORMED SUBMISSION TYPE":src["form"],
                      "CENTRAL INDEX KEY":src["cik"],"CONFORMED PERIOD OF REPORT":period.replace("-",""),
                      "FILED AS OF DATE":src["filing_date"].replace("-","")}.items():
            require(h[k] == [val], f"SEC header mismatch: {k}")
        require((c["cik"],c["submission_type"],c["period"],c["report_type"]) == (
            src["cik"],src["form"],period,typ), "primary source scope disagreement")
        require(c["amendment_fields"][-1] == amend, "amendment scope disagreement")
        sgml = h["sgml_series"]
        self.db.executemany("INSERT INTO series_declaration VALUES (?,?,?,?)",
                            [(self.a,"header_sgml",i,t) for i,t in enumerate(sgml,1)])
        reasons = set(c["reasons"]) | set(self.row_reasons)
        if c["cover_series"] or sgml:
            if set(sgml) != set(c["cover_series"]) or len(sgml) != len(set(sgml)):
                reasons.add("sgml_cover_series_scope_conflict")
        if "NOTICE" in typ and (count or self.series_counts or self.refs):
            reasons.add("notice_contains_ballot")
        if typ == "FUND VOTING REPORT" and set(c["cover_series"]) - set(self.series_counts):
            reasons.add("declared_voting_series_without_ballots")
        if not c["reporting_person"] or not c["file_number"]:
            reasons.add("missing_reporting_person_or_file_number")
        if typ.startswith("FUND") and (not c["cover_series"] or c["registrant_type"]!="RMIC" or c["year_or_quarter"]!="YEAR"):
            reasons.add("incomplete_fund_cover_scope")
        if typ.startswith("FUND") and not c["reporting_lei"]:
            reasons.add("missing_reporting_person_lei")
        if "VOTING" in typ and c["manager_count"] is None:
            reasons.add("voting_manager_declaration_count_missing")
        if c["declarations"] or self.refs or c["manager_count"] not in (None,"0"):
            reasons.add("included_or_referenced_manager_scope_requires_review")
        if c["explanation_flag"] != "N" or c["confidential"] not in (None,"N"):
            reasons.add("explanatory_or_confidential_scope")
        c["sgml_series"] = sgml
        c["actual_series_counts"] = dict(self.series_counts)
        c["row_reasons"] = dict(self.row_reasons)
        c["source_rows"] = self.source_rows
        c["placeholder_rows"] = self.placeholders
        c["reference_status_counts"] = dict(self.refs)
        self.db.execute("UPDATE filing_scope SET cover_json=?,scope_reasons_json=? WHERE accession=?",
                        (canonical(c),canonical(sorted(reasons)),self.a))
        return c, sorted(reasons)


def roster_gate(db, cik, expected):
    """Complete exact inventory intersection, then reporting-cycle-aware scope HOLD.
    Never return an admission signal; even clean scopes require independent QA."""
    rows = db.execute("SELECT accession,form,report_period,report_type,cover_json,scope_reasons_json,proposal_count FROM filing_scope WHERE cik=? ORDER BY accession",(cik,)).fetchall()
    expected = sorted(expected)
    reasons = set()
    if len(expected) != len(set(expected)) or [r[0] for r in rows] != expected:
        reasons.add("incomplete_or_duplicate_calendar_roster")
    pmap, orig, amendments = collections.defaultdict(list), set(), set()
    for a, form, period, typ, cj, rj, count in rows:
        pmap[period].append(a)
        if form == "N-PX/A":
            amendments.add(period)
        elif form == "N-PX":
            orig.add(period)
        else:
            reasons.add("unsupported_form")
        reasons.update(json.loads(rj))
    if amendments:
        reasons.add("amendment_scope_requires_review")
        if amendments - orig:
            reasons.add("amendment_cycle_original_not_in_calendar_roster")
    for period, accessions in pmap.items():
        in_cycle = [r for r in rows if r[2] == period]
        scope = collections.Counter()
        identities = set()
        for a,form,p,typ,cj,rj,count in in_cycle:
            c = json.loads(cj)
            identities.add((c["reporting_person"],c["file_number"],c["reporting_lei"]))
            scope.update(c["cover_series"])
        if len(identities) != 1:
            reasons.add("reporting_person_identity_conflict_within_cycle")
        if any(n>1 for n in scope.values()):
            reasons.add("overlapping_declared_series_within_cycle")
    overlaps = db.execute("SELECT report_period,accession,series_id,count(*) FROM ballot_notice_overlap WHERE cik=? GROUP BY 1,2,3 ORDER BY 1,2,3",(cik,)).fetchall()
    if overlaps:
        reasons.add("actual_ballot_series_overlaps_notice")
    return {"decision":"hold_scope" if reasons else "review_ready_only",
            "reasons":sorted(reasons),"reporting_cycle_rosters":dict(pmap),
            "amendment_periods_without_original":sorted(amendments-orig),
            "current_original_rows_without_current_amendment":sum(r[6] for r in rows if r[1]=="N-PX" and r[2]==PERIOD and PERIOD not in amendments),
            "actual_ballot_notice_overlap":[list(x) for x in overlaps],"annual_admission":0}


def check_physical_row(db, a, ordinal, row):
    d, meeting, cats, series, managers, splits = row
    sql = db.execute("SELECT meeting_date,raw_fields FROM proposals WHERE accession=? AND ordinal=?",(a,ordinal)).fetchone()
    require(sql is not None and sql[0] == meeting and json.loads(sql[1]) == d,"physical proposal mismatch")
    old = db.execute("SELECT split_ordinal,raw_fields FROM vote_splits WHERE accession=? AND ordinal=? ORDER BY split_ordinal",(a,ordinal)).fetchall()
    require([(i,json.loads(v)) for i,v in old] == list(enumerate(splits,1)),"physical split mismatch")
    for table,col,vals in (("proposal_categories","category",cats),("proposal_series","series_id",series),("proposal_managers","manager_reference",managers)):
        stored = [r[0] for r in db.execute(f"SELECT {col} FROM {table} WHERE accession=? AND ordinal=? ORDER BY {col}",(a,ordinal))]
        require(stored == vals,f"physical {table} mismatch")


def replay(db, physical, src, ledger, original):
    a = src["accession"]
    require(physical.execute("SELECT filer_cik,form,filing_date,source_url,raw_sha256 FROM archive_inventory WHERE accession=?",(a,)).fetchall() == [
        (src["cik"],src["form"],src["filing_date"],src["source"],src["sha256"])],"physical inventory mismatch")
    expected = physical.execute("SELECT report_period,report_type,amendment_type,parse_state,proposal_count,raw_sha256 FROM filings WHERE accession=?",(a,)).fetchone()
    require(expected == (ledger["report_period"],ledger["report_type"],ledger["amendment_type"],ledger["parse_state"],ledger["as_filed_proposals"],src["sha256"]),"physical filing mismatch")
    require(physical.execute("SELECT count(*) FROM annual_votes WHERE accession=?",(a,)).fetchone()[0] == ledger["annual_proposals"] == 0,"existing annual row or ledger drift; no replay under held lease")
    # All writes are rollback-safe, including a late malformed document or checksum.
    with db:
        db.execute("INSERT INTO filing_scope VALUES (?,?,?,?,?,?,?,?,?,?,0)",(
            a,src["cik"],src["form"],expected[0],expected[1],src["sha256"],src["source"],expected[4],"{}","[]"))
        capture = Capture(db,a)
        with gzip.open(original,"rb") as stream:
            result = voting.parse_stream(stream,lambda i,r:check_physical_row(physical,a,i,r),source_scope=capture)
        require(result == expected,"parser physical census mismatch")
        cov,reasons = capture.finish(src,result)
        require(db.execute("SELECT count(*) FROM source_ballot WHERE accession=?",(a,)).fetchone()[0] == expected[4],"overlay census mismatch")
    return cov,reasons


def build(root, previous, pins_path, output, receipt):
    require(not output.exists() and not receipt.exists(),"immutable overlay already exists")
    pins=json.loads(pins_path.read_text())
    manifest=previous/"source_manifest.json"
    require(file_sha(manifest)==pins["previous_source_manifest_sha256"],"previous source manifest drift")
    m=json.loads(manifest.read_text()); remote={x["name"]:x for x in pins["release"]["assets"]}
    ledger_path=root/"ledger.json"; archive_path=root/"run36/archive_state.json.gz"
    require(file_sha(ledger_path)==m["ledger_sha256"] and file_sha(archive_path)==pins["previous_archive_physical_sha256"],"retained frozen coverage drift")
    ledger_all=json.loads(ledger_path.read_text())
    archive=json.load(gzip.open(archive_path,"rt"))
    cases=m["records"]; ciks={r["source"]["cik"] for r in cases}
    require({r["source"]["accession"] for r in cases}=={l["accession"] for l in ledger_all if l["reporting_investor_id"][4:] in ciks},"incomplete frozen roster")
    require({r["source"]["accession"] for r in cases}=={a for a,s in archive.items() if s["cik"] in ciks and s["form"] in ("N-PX","N-PX/A") and s["filing_date"].startswith("2026")},"incomplete physical archive roster")
    dbs={}; census={}
    try:
        for x in m["partitions"]:
            part=x["partition"]; dp=root/x["relative_db_path"]
            for fa,p in [(x["manifest_asset"],dp.with_suffix(".json")),(x["gzip_asset"],dp.with_suffix(".sqlite.gz"))]:
                require(fa==remote[fa["name"]] and p.stat().st_size==fa["size"] and "sha256:"+file_sha(p)==fa["digest"],"remote checkpoint asset digest drift")
            require(file_sha(dp)==x["database_sha256"] and dp.stat().st_size==x["database_bytes"],"checkpoint SQLite digest drift")
            with gzip.open(dp.with_suffix(".sqlite.gz"),"rb") as f:
                require(hashlib.file_digest(f,"sha256").hexdigest()==x["database_sha256"],"checkpoint gzip payload mismatch")
            ph=dbs[part]=ro(dp)
            require(ph.execute("PRAGMA quick_check").fetchall()==[("ok",)] and not ph.execute("PRAGMA foreign_key_check").fetchall(),"physical integrity failed")
            inventory=ph.execute("SELECT accession,filer_cik,form,filing_date,source_url,raw_sha256 FROM archive_inventory").fetchall()
            expected={l["accession"]:l for l in ledger_all if int(l["reporting_investor_id"][4:])%64==part}
            require(len(inventory)==len(expected)==x["full_inventory_matched"],"partition inventory census mismatch")
            for a,c,form,fd,url,dig in inventory:
                l=expected[a]
                require((c,form,fd,url,dig)==(l["reporting_investor_id"][4:],l["form"],l["filing_date"],l["source_url"],l["source_raw_sha256"]),"partition inventory row mismatch")
            census[str(part)]={"inventory_rows":len(inventory),"sqlite_sha256":x["database_sha256"],"gzip_sha256":x["gzip_asset"]["digest"]}
        tars={p.name[4:-4]:p for p in root.rglob("sec-*.tar")}
        members={}
        for ar in m["assets"]:
            p=tars[ar["sha256"][:24]]
            require(file_sha(p)==ar["sha256"] and p.stat().st_size==ar["bytes"],"source TAR mismatch")
            with tarfile.open(p) as tar:
                mb=tar.extractfile("MANIFEST.json").read()
                require(sha(mb)==ar["manifest_sha256"],"source manifest mismatch")
                entries=json.loads(mb)
                for r in cases:
                    s=r["source"]
                    if s["release_asset_sha256"]!=ar["sha256"]:continue
                    a=s["accession"]
                    require([e for e in entries if e["accession"]==a]==[r["tar_manifest_entry"]],"source manifest accession mismatch")
                    gz=tar.extractfile(s["raw_file"]).read()
                    original=previous/"originals"/(a+".txt.gz")
                    require(len(gz)==r["gzip_bytes"] and sha(gz)==r["gzip_sha256"]==file_sha(original),"retained source GZIP mismatch")
                    members[a]=original
        require(set(members)=={r["source"]["accession"] for r in cases},"source originals incomplete")
        db=sqlite3.connect(output)
        try:
            db.executescript(SCHEMA)
            for rec in cases:
                s,l=rec["source"],rec["ledger"]
                require(s==archive[s["accession"]],"archive original metadata mismatch")
                replay(db,dbs[int(s["cik"])%64],s,l,members[s["accession"]])
            decisions={}
            with db:
                for c in sorted(ciks):
                    expected=[r["source"]["accession"] for r in cases if r["source"]["cik"]==c]
                    decisions[c]=roster_gate(db,c,expected)
                    db.execute("INSERT INTO roster_gate VALUES (?,?,?,0)",(c,canonical(sorted(expected)),canonical(decisions[c])))
            require(db.execute("PRAGMA integrity_check").fetchall()==[("ok",)] and not db.execute("PRAGMA foreign_key_check").fetchall(),"overlay SQL integrity failed")
            counts={t:db.execute("SELECT count(*) FROM "+t).fetchone()[0] for t in ("filing_scope","source_ballot","manager_declaration","manager_reference","series_declaration","series_reference","roster_gate","ballot_notice_overlap")}
            status=dict(db.execute("SELECT status,count(*) FROM manager_reference GROUP BY status"))
            refs=dict(db.execute("SELECT xml_path,count(*) FROM manager_reference GROUP BY xml_path"))
            omitted=db.execute("SELECT count(DISTINCT ordinal) FROM manager_reference WHERE accession='0001438934-26-002348' AND xml_path='voteManager/otherManagers/otherManager'").fetchone()[0]
        finally:
            db.close()
        result={"scope":"physical source scope correction overlay; no annual/canonical admission", "pins":pins, "source_manifest_sha256":file_sha(manifest),
                "partition_census":census,"source_tars":len(m["assets"]),"raw_bytes":sum(r["source"]["raw_bytes"] for r in cases),
                "counts":counts,"reference_status":status,"reference_paths":refs,"blackrock_nested_rows":omitted,"decisions":decisions,
                "sqlite_sha256":file_sha(output),"sqlite_bytes":output.stat().st_size,"annual_admission":0,"canonical_admission":0}
        receipt.write_text(json.dumps(result,indent=2)+"\n")
        print(json.dumps({k:v for k,v in result.items() if k!="pins"},indent=2))
    finally:
        for ph in dbs.values():ph.close()


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("root","previous","pins","output","receipt"):
        p.add_argument("--"+n,type=P,required=True)
    a=p.parse_args()
    build(a.root,a.previous,a.pins,a.output,a.receipt)
