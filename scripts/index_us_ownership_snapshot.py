"""Build one immutable, single-domain read candidate. Never activate production."""
import hashlib
import json
from pathlib import Path
import sqlite3
import re
import sys
import time

COLUMNS = "lane security_id issuer_name reporter_id reporter_name shares value_usd accession source_row filing_date source_url report_period".split()
PILOTS = dict(AAPL="037833100", KDP="49271V100", NVDA="67066G104", SPGI="78409V104")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def build(folder, lane, manifest, batches):
    if lane not in ("firm", "fund"):
        raise ValueError("unknown domain")
    expected = manifest["published"][lane]
    folder.mkdir(exist_ok=False)
    path = folder / (lane + ".sqlite")
    tmp = folder / "unverified.tmp"
    start = time.monotonic()
    db = sqlite3.connect(tmp)
    try:
        db.executescript("""
        PRAGMA temp_store=FILE;
        PRAGMA cache_size=-131072;
        CREATE TABLE positions (
          security_id TEXT NOT NULL, issuer_name TEXT, reporter_id TEXT NOT NULL,
          reporter_name TEXT NOT NULL, shares TEXT NOT NULL, value_usd TEXT NOT NULL,
          accession TEXT NOT NULL, source_row INTEGER NOT NULL, filing_date TEXT NOT NULL,
          source_url TEXT NOT NULL, report_period TEXT NOT NULL
        ) STRICT;
        CREATE TABLE generation(domain TEXT, tag TEXT, period TEXT, source_sha256 TEXT);
        """)
        asset = manifest["assets"]["ownership-"+lane+".parquet"]
        db.execute("INSERT INTO generation VALUES(?,?,?,?)",
                   (lane, manifest["tag"], manifest["report_period"], asset["sha256"]))
        def checked(batch):
            for row in batch:
                if row[0] != lane or row[-1] != manifest["report_period"]:
                    raise ValueError("wrong domain or period")
                pattern = r"cik:[0-9]{10}" if lane == "firm" else r"(?:series:S[0-9]{9}|fund:registrant:[0-9]{10}|fund:lei:[A-Z0-9]{20})"
                if not re.fullmatch(pattern, row[3]):
                    raise ValueError("wrong reporter type")
                yield row[1:]
        for batch in batches:
            db.executemany("INSERT INTO positions VALUES(?,?,?,?,?,?,?,?,?,?,?)", checked(batch))
        db.executescript("""
        CREATE UNIQUE INDEX source_key ON positions(accession,source_row);
        CREATE INDEX by_security ON positions(security_id, reporter_id, accession, source_row);
        CREATE INDEX by_reporter ON positions(reporter_id, security_id, accession, source_row);
        ANALYZE;
        """)
        db.commit()
    finally:
        db.close()
    db = sqlite3.connect(tmp.resolve().as_uri()+"?mode=ro", uri=True)
    try:
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("integrity")
        actual = {}
        for metric, col in [("position_rows","*"),("security_count","DISTINCT security_id"),
                            ("reporter_count","DISTINCT reporter_id"),("filing_count","DISTINCT accession")]:
            actual[metric] = db.execute("SELECT count("+col+") FROM positions").fetchone()[0]
        if actual != expected or actual["position_rows"] != asset["rows"] or not actual["position_rows"]:
            raise ValueError((actual, expected))
        pilots = {}
        for ticker, cusip in PILOTS.items():
            sid = "cusip:"+cusip
            rows = db.execute("SELECT * FROM positions INDEXED BY by_security WHERE security_id=?", (sid,)).fetchall()
            if not rows:
                raise ValueError("missing "+ticker)
            for row in rows:
                inverse = db.execute("""SELECT * FROM positions INDEXED BY by_reporter
                    WHERE reporter_id=? AND security_id=? AND accession=? AND source_row=?""",
                    (row[2], sid, row[6], row[7])).fetchone()
                if row != inverse:
                    raise ValueError("reciprocal mismatch")
            pilots[ticker] = len(rows)
    finally:
        db.close()
    tmp.rename(path)
    result = dict(domain=lane, tag=manifest["tag"], source_sha256=asset["sha256"],
                  status="candidate_only", counts=actual, reciprocal=pilots,
                  bytes=path.stat().st_size, sha256=digest(path), seconds=round(time.monotonic()-start, 3))
    (folder/"receipt.json").write_text(json.dumps(result, sort_keys=True)+"\n")
    print(json.dumps(result), flush=True)


def main(lane):
    import duckdb
    manifest = json.loads(Path("CapitalSignal/data/ownership_market/manifest.json").read_text())
    if lane not in ("firm","fund") or manifest["columns"] != COLUMNS:
        raise ValueError("source contract")
    src = Path("ownership-"+lane+".parquet")
    asset = manifest["assets"][src.name]
    if src.stat().st_size != asset["bytes"] or digest(src) != asset["sha256"]:
        raise ValueError("source integrity")
    cursor = duckdb.connect().execute("SELECT * FROM read_parquet(?)", [str(src)])
    if [c[0] for c in cursor.description] != COLUMNS:
        raise ValueError("Parquet schema")
    build(Path(lane), lane, manifest, iter(lambda: cursor.fetchmany(8192), []))


if __name__ == "__main__":
    main(sys.argv[1])
