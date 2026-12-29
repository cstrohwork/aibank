#!/usr/bin/env python3
"""Populate all archived report-period ownership data, without SEC downloads or ticker sampling."""
import argparse, collections, csv, datetime as dt, gzip, hashlib, json, os, pathlib, re, subprocess
from decimal import Decimal
import duckdb
from ownership_store import position_rows, fund_identity, revision_kind, revision_query
from build_identity_master import cik_id

ROOT=pathlib.Path("CapitalSignal/data/history/normalized")
SEC=r"https://www\.sec\.gov/Archives/edgar/data/[0-9]+/[A-Za-z0-9._/-]+"
ACC=re.compile(r"[0-9]{10}-[0-9]{2}-[0-9]{6}")
COLUMN_NAMES=["lane","security_id","issuer_name","reporter_id","reporter_name","shares","value_usd","accession","source_row","filing_date","source_url","report_period"]
TICKERS={"cusip:037833100":"AAPL","cusip:49271V100":"KDP","cusip:67066G104":"NVDA","cusip:78409V104":"SPGI"}

def jbytes(value):
    return json.dumps(value,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()

def digest(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def cv(value):
    if value is None:return r"\N"
    if isinstance(value,Decimal):return format(value,"f")
    return value

def fund_source_matches(source, registrant, accession):
    directory = f"https://www.sec.gov/Archives/edgar/data/{int(registrant[4:])}"
    compact = accession.replace("-", "")
    return source in (f"{directory}/{accession}.txt", f"{directory}/{compact}/primary_doc.xml")


def firm_source_matches(source, manager, accession):
    directory = f"https://www.sec.gov/Archives/edgar/data/{int(manager[4:])}/"
    if not isinstance(source, str) or not source.startswith(directory):
        return False
    locator = source[len(directory):]
    submission, separator, document = locator.partition("/")
    if not separator:
        return submission in (f"{accession}.txt", f"{accession}-index.htm", f"{accession}-index.html")
    # The accession prefix can identify a filing agent. The directory identifies
    # the manager, and the complete accession identifies the filed document.
    return submission == accession.replace("-", "") and bool(
        re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", document)
    )


def load_archive(work,period,cutoff):
    files=sorted(ROOT.glob("13f/*.json.gz"))+sorted(ROOT.glob("funds/*.json.gz"))
    tracked=subprocess.check_output(["git","ls-tree","-r","--name-only","HEAD","--",str(ROOT)]).decode().splitlines()
    if set(map(str,files)) != set(tracked):raise RuntimeError("archive checkout is not the pinned tree")
    if not files:raise RuntimeError("no normalized archives")
    if len({path.name for path in files}) != len(files):
        raise RuntimeError("duplicate accession paths in normalized archive")
    tables=["filings","entity_observations","firm_holdings","fund_holdings","market_fund_identity_context"]
    handles={n:(work/(n+".csv")).open("w",newline="",encoding="utf-8") for n in tables}
    writers={n:csv.writer(f) for n,f in handles.items()}
    def write(n,row):writers[n].writerow(map(cv,row))
    entities=set();funds=set(); securities=set(); selected=collections.Counter();outside=collections.Counter(); rejected=[];total=collections.Counter();seen=set()
    context = collections.Counter()
    identity_rejections = []
    rejected_revisions = []
    for path in files:
        identity_only = False
        identity_recorded = False
        selected_filing = False
        amendment_accession_conflict = False
        amendment_lane_conflict = False
        archive = source_digest = reporter = report = filed = source = revision = family = form = None
        expected="firm" if path.parent.name=="13f" else "fund"
        try:
            archive = path.read_bytes()
            raw = gzip.decompress(archive)
            if expected == "fund":
                source_digest = hashlib.sha256(raw).hexdigest()
            doc=json.loads(raw,parse_float=Decimal)
            if not isinstance(doc, dict):
                raise ValueError("normalized filing must be an object")
            accession=doc.get("accession");form=doc["form"]
            family="firm" if form in ("13F-HR","13F-HR/A") else "fund" if form in ("NPORT-P","NPORT-P/A") else None
            invalid_accession = (
                not isinstance(accession, str) or not ACC.fullmatch(accession)
                or path.name != accession + ".json.gz" or accession in seen
            )
            if form in ("13F-HR/A", "NPORT-P/A"):
                amendment_accession_conflict = invalid_accession
                amendment_lane_conflict = family != expected
            if invalid_accession:
                raise ValueError("invalid or duplicate accession")
            if family != expected:raise ValueError("form/archive mismatch")
            report=dt.date.fromisoformat(doc["report_date"]); filed=dt.date.fromisoformat(doc["filing_date"])
            if report!=period or filed>cutoff:
                outside[(expected,report.isoformat())]+=1
                if family!="fund" or filed>cutoff:
                    continue
                identity_only = True
            else:
                selected[family]+=1
                selected_filing = True
                revision = revision_kind(doc)
            reg=cik_id(doc.get("manager_cik" if family=="firm" else "registrant_cik"))
            if not reg:raise ValueError("invalid registrant")
            reporter=reg if family=="firm" else fund_identity(doc,reg)
            name=doc.get("manager_name" if family=="firm" else "fund_name")
            source=doc["source"]
            if family=="fund":
                if not fund_source_matches(source, reg, accession):
                    raise ValueError("fund source URL does not match registrant and accession")
                # Identity can be observable even when the period or holdings are not eligible.
                write("market_fund_identity_context", [accession, reporter, reg, report, filed,
                      doc.get("accepted_at") or None, source, source_digest])
                context["off_period" if identity_only else "selected_period"]+=1
                identity_recorded = True
            elif not firm_source_matches(source, reg, accession):
                raise ValueError("firm source URL does not match manager and accession")
            if identity_only:
                continue
            if not isinstance(name,str) or not name.strip():raise ValueError("missing public source or reporter")
            rows=list(position_rows(doc,family))
            if len(rows)!=len(doc["holdings"]) or any(row[-1] is None for row in rows):raise ValueError("source-row or USD value missing")
            # File-level validation occurs before any rows enter the bulk tables.
            seen.add(accession)
            entities.update((reporter,reg));securities.update(row[2] for row in rows if row[2])
            if family=="fund":funds.add(reporter)
            write("filings",[accession,reporter,reg,form,family,report.isoformat(),filed.isoformat(),doc.get("accepted_at") or None,revision,source,source_digest or hashlib.sha256(raw).hexdigest(),len(rows)])
            write("entity_observations",[reporter,accession,"13f_manager" if family=="firm" else "fund",name])
            if family=="fund":write("entity_observations",[reg,accession,"fund_registrant",doc.get("registrant_name")])
            for row in rows:write(family+"_holdings",row)
            total[family]+=len(rows)
        except (ValueError,KeyError,TypeError,ArithmeticError,UnicodeError,OSError,EOFError) as error:
            reason = type(error).__name__ + ": " + str(error)[:180]
            provenance_conflict = amendment_accession_conflict or amendment_lane_conflict
            unknown_firm_amendment_clock = (
                family == "firm" and form == "13F-HR/A" and filed is None and (report is None or report == period)
            )
            if provenance_conflict or selected_filing or unknown_firm_amendment_clock:
                if provenance_conflict or unknown_firm_amendment_clock:
                    revision = revision_kind(doc)
                if unknown_firm_amendment_clock and not provenance_conflict:
                    reporter = cik_id(doc.get("manager_cik"))
                    source = doc.get("source")
                claimed_date = doc.get("filing_date")
                rejection = {
                    "accession": path.name.removesuffix(".json.gz"),
                    "archive_path": str(path),
                    "archive_sha256": hashlib.sha256(archive).hexdigest(),
                    "normalized_sha256": source_digest or hashlib.sha256(raw).hexdigest(),
                    "family": family,
                    "reporter_id": reporter,
                    "form": form,
                    "revision": revision,
                    "report_date": report.isoformat() if report else None,
                    "filing_date": filed.isoformat() if filed else None,
                    "source_filing_date": claimed_date if isinstance(claimed_date, str) else None,
                    "accepted_at": None if provenance_conflict else doc.get("accepted_at"),
                    "source_url": source if isinstance(source, str) else None,
                    "reason": reason,
                }
                if provenance_conflict:
                    # A conflicting archive identity cannot establish scope or disclosure clocks.
                    rejection["accession_conflict"] = amendment_accession_conflict
                    rejection["archive_lane_conflict"] = amendment_lane_conflict
                    rejection["archive_family"] = expected
                    rejection["claimed_accession"] = accession if isinstance(accession, str) else None
                    for key, evidence_key in (("report_date", "source_report_date"),
                                              ("accepted_at", "source_accepted_at"),
                                              ("source", "claimed_source_url")):
                        value = doc.get(key)
                        rejection[evidence_key] = value if isinstance(value, str) else None
                rejected_revisions.append(rejection)
            if expected == "fund" and not identity_recorded and (filed is None or filed <= cutoff):
                identity_rejections.append({
                    "accession": path.name.removesuffix(".json.gz"),
                    "archive_path": str(path),
                    "archive_sha256": hashlib.sha256(archive).hexdigest() if archive is not None else None,
                    "normalized_sha256": source_digest,
                    "report_date": report.isoformat() if report else None,
                    "filing_date": filed.isoformat() if filed else None,
                    "reporter_id": reporter,
                    "reason": reason,
                })
            if identity_only:
                context["rejected_off_period"]+=1
            else:
                rejected.append({"archive":path.name,"lane":expected,"reason":reason})
        if (len(seen)+len(rejected))%2000==0 and len(seen):print("archive selections processed",len(seen),"quarantined",len(rejected),flush=True)
    for f in handles.values():f.close()
    for table,items in (("entities",entities),("funds",funds),("securities",securities)):
        with (work/(table+".csv")).open("w",newline="",encoding="utf-8") as f:csv.writer(f).writerows((x,) for x in sorted(items))
    if identity_rejections:
        # Keep rejected evidence in the private build workspace, even on an aborted build.
        (work / "fund-identity-rejections.json").write_bytes(jbytes(identity_rejections) + b"\n")
    if rejected_revisions:
        (work / "selected-revision-rejections.json").write_bytes(jbytes(rejected_revisions) + b"\n")
    if any(item.get("archive_lane_conflict") for item in rejected_revisions):
        raise RuntimeError("amendment form conflicts with the retained archive lane; see private rejection receipt")
    if any(item.get("accession_conflict") for item in rejected_revisions):
        raise RuntimeError("amendment accession conflicts with the retained path; see private rejection receipt")
    if any(not item["reporter_id"] for item in identity_rejections):
        raise RuntimeError("rejected fund identity context has unknown reporter scope; see private rejection receipt")
    if any(item["filing_date"] is None for item in rejected_revisions):
        raise RuntimeError("unverified filing clock for a possibly current firm amendment; see private rejection receipt")
    if any(not item["reporter_id"] for item in rejected_revisions):
        raise RuntimeError("rejected selected revision has unknown reporter scope; see private rejection receipt")
    if not selected["firm"] or not selected["fund"] or not total["firm"] or not total["fund"]:raise RuntimeError("archive scope missing a reporting lane")
    return {"archive_files":len(files),"period_selected":dict(selected),"source_rows":dict(total),"outside_period":{lane+":"+d:n for (lane,d),n in outside.items()},"quarantined_files":len(rejected),"loaded_filings":len(seen),"quarantine":rejected,"fund_identity_rejections":identity_rejections,
        "selected_revision_rejections":rejected_revisions,"fund_identity_context":{
        key:context[key] for key in ("selected_period","off_period","rejected_off_period")}}

def copy_sql(db,table,path):
    if path.stat().st_size:
        db.execute("COPY "+table+" FROM '"+str(path).replace("'","''")+"' (FORMAT CSV, HEADER false, NULLSTR '\\N')")

def materialize(db,work,receipt):
    # Use the reviewed canonical schema and revision logic. Bulk loading removes per-filing transaction overhead.
    db.execute("""CREATE TABLE market_fund_identity_context (
        accession VARCHAR PRIMARY KEY, reporter_id VARCHAR NOT NULL, registrant_id VARCHAR NOT NULL,
        report_date DATE NOT NULL, filing_date DATE NOT NULL, accepted_at VARCHAR,
        source_url VARCHAR NOT NULL, normalized_sha256 VARCHAR NOT NULL
    )""")
    db.execute("CREATE TABLE market_fund_identity_holds (reporter_id VARCHAR PRIMARY KEY)")
    db.execute("""CREATE TABLE market_selected_revision_holds (
        family VARCHAR, reporter_id VARCHAR, report_date DATE, PRIMARY KEY (family, reporter_id, report_date)
    )""")
    held_revisions = sorted({(r["family"], r["reporter_id"], r["report_date"])
                             for r in receipt["selected_revision_rejections"]})
    if held_revisions:
        db.executemany("INSERT INTO market_selected_revision_holds VALUES (?, ?, ?)", held_revisions)
    receipt["selected_revision_holds"] = {
        "rejected_filings": len(receipt["selected_revision_rejections"]),
        "reporter_periods": len(held_revisions),
    }
    context_marker = "/* market fund identity context */"
    hold_marker = "/* market fund identity holds */"
    rejected_revision_marker = "/* market selected revision holds */"
    revision_sql = revision_query()
    schema = pathlib.Path(__file__).with_name("ownership_store.sql").read_text()
    if schema.count(context_marker) != 1 or any(
        revision_sql.count(marker) != 1 for marker in (context_marker, hold_marker, rejected_revision_marker)
    ):
        raise RuntimeError("market identity or revision evidence is disconnected from revision selection")
    revision_sql = revision_sql.replace(
        hold_marker,
        "WHEN family = 'fund' AND reporter_id IN (SELECT reporter_id FROM market_fund_identity_holds) "
        "THEN 'unverified_fund_identity_context'",
    ).replace(
        rejected_revision_marker,
        "WHEN EXISTS (SELECT 1 FROM market_selected_revision_holds rejected "
        "WHERE rejected.family = chain.family AND rejected.reporter_id = chain.reporter_id "
        "AND rejected.report_date = chain.report_date) THEN 'unverified_selected_revision'",
    )
    schema = schema.replace("/* ownership revision query */", revision_sql).replace(
        context_marker,
        "UNION ALL SELECT accession, reporter_id, registrant_id FROM market_fund_identity_context",
    )
    schema=re.sub(r"CREATE INDEX IF NOT EXISTS .*?;","",schema)
    db.execute(schema)
    for table in ["entities","funds","securities","filings","entity_observations","firm_holdings","fund_holdings",
                  "market_fund_identity_context"]:
        copy_sql(db,table,work/(table+".csv"))
        (work/(table+".csv")).unlink()
    rejected_reporters = sorted({row["reporter_id"] for row in receipt["fund_identity_rejections"]})
    if rejected_reporters:
        db.executemany("INSERT INTO market_fund_identity_holds VALUES (?)", [(x,) for x in rejected_reporters])
    context = receipt["fund_identity_context"]
    context["rejected_reporters"] = len(rejected_reporters)
    if db.execute("SELECT count(*) FROM market_fund_identity_context").fetchone()[0] != (
        context["selected_period"] + context["off_period"]
    ):
        raise RuntimeError("fund identity context count mismatch")
    context["conflicted_reporters"] = db.execute(
        "SELECT count(*) FROM fund_reporter_registrant_conflicts"
    ).fetchone()[0]
    accepted=db.execute("SELECT count(*) FROM filings").fetchone()[0]
    if accepted!=receipt["loaded_filings"]:raise RuntimeError("filing count mismatch")
    for lane in ["firm","fund"]:
        count=db.execute(f"SELECT count(*) FROM {lane}_holdings").fetchone()[0]
        if count!=receipt["source_rows"][lane]:raise RuntimeError("position count mismatch "+lane)
        mismatch=db.execute(f"""SELECT count(*) FROM (SELECT f.accession FROM filings f LEFT JOIN {lane}_holdings h USING(accession)
            WHERE f.family=? GROUP BY f.accession,f.source_position_count HAVING count(h.source_row)<>f.source_position_count)""",[lane]).fetchone()[0]
        if mismatch:raise RuntimeError("per-filing row reconciliation failed")
    db.execute("CREATE TABLE revisions AS SELECT * FROM ownership_revision_status")
    for lane in ["firm","fund"]:
        eligible="h.quantity_unit = 'SH' AND h.option_side IS NULL" if lane=="firm" else "h.asset_category = 'EC' AND h.quantity_unit = 'NS'"
        role="13f_manager" if lane=="firm" else "fund"
        base=f"""SELECT '{lane}' AS lane,h.security_id,h.reported_issuer AS issuer_name,f.reporter_id,e.reported_name AS reporter_name,
             h.quantity,h.value_usd,h.accession,h.source_row,f.filing_date,f.source_url,f.report_date AS report_period,
             f.revision,{("upper(trim(h.reported_class))" if lane=="firm" else "NULL")} AS share_class,
             CASE WHEN r.status IS NULL THEN 'unresolved_revision' WHEN r.status <> 'effective' THEN r.status
             WHEN h.security_id IS NULL THEN 'unresolved_security_identifier'
             WHEN NOT coalesce(({eligible}),false) THEN 'ineligible_instrument'
             WHEN NOT coalesce(h.quantity>0 AND h.value_usd>=0,false) THEN 'ineligible_quantity_or_value'
             WHEN NOT coalesce(trim(e.reported_name) <> '' AND regexp_full_match(f.source_url,?),false) THEN 'unverified_provenance'
             ELSE 'published' END AS outcome
             FROM {lane}_holdings h JOIN filings f USING(accession) LEFT JOIN revisions r USING(accession)
             LEFT JOIN entity_observations e ON e.entity_id=f.reporter_id AND e.accession=h.accession AND e.role=?"""
        if lane=="firm":
            base=f"""SELECT * EXCLUDE(outcome),CASE WHEN outcome='published' AND count(DISTINCT accession) FILTER (WHERE outcome='published') OVER same_position>1
               AND bool_or(revision='add' AND outcome='published') OVER same_position THEN 'ambiguous_additive_overlap' ELSE outcome END outcome
               FROM ({base}) WINDOW same_position AS (PARTITION BY security_id,reporter_id,quantity,value_usd,share_class)"""
        db.execute(f"CREATE TABLE {lane}_classified AS "+base,[SEC,role])
        counts=dict(db.execute(f"SELECT outcome,count(*) FROM {lane}_classified GROUP BY outcome").fetchall())
        if sum(counts.values())!=receipt["source_rows"][lane] or counts.get("unresolved_revision",0):raise RuntimeError("outcome reconciliation mismatch "+lane)
        receipt["outcomes_"+lane]=counts
    db.execute("""CREATE TABLE market_positions AS
        SELECT lane,security_id,issuer_name,reporter_id,reporter_name,CAST(quantity AS VARCHAR) shares,CAST(value_usd AS VARCHAR) value_usd,
           accession,source_row,CAST(filing_date AS VARCHAR) filing_date,source_url,CAST(report_period AS VARCHAR) report_period
        FROM firm_classified WHERE outcome='published'
        UNION ALL SELECT lane,security_id,issuer_name,reporter_id,reporter_name,CAST(quantity AS VARCHAR),CAST(value_usd AS VARCHAR),
           accession,source_row,CAST(filing_date AS VARCHAR),source_url,CAST(report_period AS VARCHAR) FROM fund_classified WHERE outcome='published'""")
    receipt["published"]={l:{"position_rows":n,"security_count":s,"reporter_count":r,"filing_count":f} for l,n,s,r,f in db.execute("SELECT lane,count(*),count(DISTINCT security_id),count(DISTINCT reporter_id),count(DISTINCT accession) FROM market_positions GROUP BY lane").fetchall()}
    if any(receipt["published"][l]["position_rows"]!=receipt["outcomes_"+l]["published"] for l in ("firm","fund")):raise RuntimeError("published rows mismatch")
    # Prevent an incomplete generation from displacing the existing four-issuer pilot: all existing scopes must remain.
    observed=dict(db.execute("SELECT security_id,count(*) FROM market_positions GROUP BY security_id").fetchall())
    if any(not observed.get(s) for s in TICKERS):raise RuntimeError("pilot securities absent from full market cache")
    receipt["distinct_securities"]=len(observed)
    db.execute("CHECKPOINT")

def assets(db,out,receipt):
    descriptors={}
    def add(path,rows):
        descriptors[path.name]={"sha256":digest(path),"bytes":path.stat().st_size,"rows":rows}
        if path.stat().st_size>=100_000_000:raise RuntimeError("read asset exceeds 100MB")
    catalogs=[]
    for key,name,kind in [("security_id","issuer_name","security"),("reporter_id","reporter_name","reporter")]:
        items=db.execute(f"""SELECT {key},min({name}),count(*) FILTER (WHERE lane='firm'),count(*) FILTER (WHERE lane='fund')
             FROM market_positions GROUP BY {key} ORDER BY {key}""").fetchall()
        catalogs.extend([[kind,k,n,f,u,TICKERS.get(k)] for k,n,f,u in items])
    cpath=out/"catalog.json.gz"
    with cpath.open("wb") as raw,gzip.GzipFile(fileobj=raw,filename="",mode="wb",compresslevel=5,mtime=0) as f:f.write(jbytes(catalogs))
    add(cpath,len(catalogs))
    # Stream both index orientations. Same audited positions, separate firm/fund lanes.
    bucket="substr(sha256({key}),1,1)||CASE WHEN substr(sha256({key}),2,1) IN ('0','1','2','3') THEN '0' WHEN substr(sha256({key}),2,1) IN ('4','5','6','7') THEN '1' WHEN substr(sha256({key}),2,1) IN ('8','9','a','b') THEN '2' ELSE '3' END"
    count_expected=sum(v["position_rows"] for v in receipt["published"].values())
    for prefix,key in [("s","security_id"),("r","reporter_id")]:
        cur=db.execute(f"SELECT {bucket.format(key=key)} AS bucket,* FROM market_positions ORDER BY bucket,{key},lane,accession,source_row")
        live=None; raw=None; writer=None; n=0; total=0; path=None
        try:
            while batch:=cur.fetchmany(20000):
                for row in batch:
                    b=row[0]
                    if b!=live:
                        if writer:
                            writer.close();raw.close();add(path,n)
                        live=b;n=0;path=out/f"{prefix}-{b}.json.gz";raw=path.open("wb");writer=gzip.GzipFile(fileobj=raw,filename="",mode="wb",compresslevel=5,mtime=0)
                    writer.write(jbytes(row[1:])+b"\n");n+=1;total+=1
            if writer:writer.close();raw.close();add(path,n)
        finally:
            if writer and not writer.closed:writer.close()
            if raw and not raw.closed:raw.close()
        if total!=count_expected:raise RuntimeError("shard row reconciliation failed")
        print("published orientation",prefix,total,"positions",flush=True)
    # Durable relational read snapshot, partitioned by lane (not a private audit or raw archive).
    for lane in ["firm","fund"]:
        path=out/f"ownership-{lane}.parquet"
        db.execute(f"COPY (SELECT * FROM market_positions WHERE lane='{lane}' ORDER BY security_id,reporter_id,accession,source_row) TO '{path}' (FORMAT PARQUET,COMPRESSION ZSTD)")
        n=db.execute("SELECT count(*) FROM read_parquet(?)",[str(path)]).fetchone()[0]
        if n!=receipt["published"][lane]["position_rows"]:raise RuntimeError("Parquet row count mismatch")
        add(path,n)
    return descriptors

def main():
    p=argparse.ArgumentParser();p.add_argument("--period",required=True);p.add_argument("--workspace",type=pathlib.Path,required=True);p.add_argument("--output",type=pathlib.Path,required=True);a=p.parse_args()
    period=dt.date.fromisoformat(a.period);cutoff=dt.datetime.now(dt.timezone.utc).date()
    a.workspace.mkdir(parents=True,exist_ok=False);a.output.mkdir(parents=True,exist_ok=False)
    source=subprocess.check_output(["git","rev-parse","HEAD"]).decode().strip()
    tree=subprocess.check_output(["git","rev-parse","HEAD:"+str(ROOT)]).decode().strip()
    receipt=load_archive(a.workspace,period,cutoff);receipt.update(report_period=a.period,source_revision=source,source_tree=tree,as_of=cutoff.isoformat())
    print("OWNERSHIP_ARCHIVE_POPULATED",json.dumps({k:v for k,v in receipt.items() if k not in {"quarantine", "fund_identity_rejections", "selected_revision_rejections"}}),flush=True)
    db=duckdb.connect(str(a.workspace/"warehouse.duckdb"));db.execute("SET memory_limit='10GB'");db.execute("SET threads=4")
    materialize(db,a.workspace,receipt)
    print("OWNERSHIP_FULL_DATABASE_POPULATED",json.dumps({k:v for k,v in receipt.items() if k not in {"quarantine", "fund_identity_rejections", "selected_revision_rejections"}}),flush=True)
    descriptors=assets(db,a.output,receipt);db.close()
    # Reject silent scope regression instead of replacing a functioning release.
    if receipt["distinct_securities"]<1000 or min(v["reporter_count"] for v in receipt["published"].values())<100:raise RuntimeError("unexpectedly narrow current-period market scope")
    build_fingerprint=hashlib.sha256((tree+":"+hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest()).encode()).hexdigest()
    tag="ownership-market-"+period.strftime("%Y%m%d")+"-"+build_fingerprint[:16]
    manifest={k:v for k,v in receipt.items() if k not in {"quarantine", "fund_identity_rejections", "selected_revision_rejections"}}
    manifest.update(schema_version=1,tag=tag,build_fingerprint=build_fingerprint,columns=COLUMN_NAMES,assets=descriptors,scope="All eligible source-linked positions from the pinned normalized SEC archives for this reporting date; no ticker selection. Separate firm/fund lanes. Not an exhaustive beneficial ownership register.")
    (a.workspace/"archive-receipt.json").write_bytes(jbytes(receipt)+b"\n")
    (a.output/"manifest.json").write_bytes(jbytes(manifest)+b"\n")
    print("OWNERSHIP_MARKET_RELEASE",json.dumps(manifest),flush=True)

if __name__=="__main__":main()
