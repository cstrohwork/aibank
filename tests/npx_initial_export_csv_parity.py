"""Re-read DOM CSV files against physical SQLite; direct loopback export fixture."""
import argparse,csv,hashlib,io,json,sqlite3,sys
from pathlib import Path
from contextlib import closing
from npx_initial_export_browser import verify_csv
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from npx_governance_api import scoped_csv
def run(reader,out):
    with closing(sqlite3.connect(reader.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)) as db:
        db.row_factory=sqlite3.Row
        rows=[dict(r) for r in db.execute("SELECT * FROM proposal ORDER BY reporting_investor_id,report_type,security_id,meeting_date,accession,ordinal")]
        assert len(rows)==205
        files=[]
        for filename,expected,offset in (("page0.csv",rows[:100],0),("page100.csv",rows[100:200],100),("page200.csv",rows[200:],200),("full.csv",rows,None)):
            p=out/filename;n=verify_csv(p.read_text(),expected,offset)
            files.append({"file":filename,"rows":n,"bytes":p.stat().st_size,"sha256":hashlib.sha256(p.read_bytes()).hexdigest(),"exact_SQL_cells_checked":n*len(rows[0])})
        # Use the bounded slice only as a test fixture; do not pass it off as a
        # whole CIK partition or start a local/public production server.
        category=db.execute("SELECT category FROM category LIMIT 1").fetchone()[0]
        models={11:(reader,{"schema_version":2,"source_commit":"2da90c74c596dacc09481d019dd32cb9615f2004","archive_commit":"8ffcad2f488153fa2b8068db7af43de501e5a5d4","coverage":{"archive_inventory":1,"archived":1,"unarchived":0,"filings":1,"proposals":205,"annual_votes":205,"unattempted_archived":0,"held_error_accessions":0,"vote_metric_coverage":{"reconciled":205}}})}
        raw=scoped_csv(models,{"kind":"proposals","period":"2026-06-30","topic":category})
        direct=list(csv.DictReader(io.StringIO(raw.decode())))
        expected=db.execute("SELECT p.* FROM proposal p WHERE EXISTS (SELECT 1 FROM category c WHERE c.accession=p.accession AND c.ordinal=p.ordinal AND c.category=?) ORDER BY reporting_investor_id,report_type,security_id,meeting_date,accession,ordinal",(category,)).fetchall()
        assert len(direct)==len(expected)==205
        for r,e in zip(direct,expected):
            assert r["_topic_filter"]==category and r["_kind"]=="proposals" and r["_processing_coverage_complete"]=="False"
            for k in e.keys():assert r[k]==("" if e[k] is None else str(e[k])),(k,r[k],e[k])
        print(json.dumps({"scope":"Physical SQL vs actual DOM harness CSV, plus direct loopback API function with bounded test fixture only","files":files,"source_columns":len(rows[0]),"direct_topic":category,"direct_topic_rows":len(direct),"direct_topic_source_cells":len(direct)*len(rows[0]),"canonical_admission":False},indent=2))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--reader",type=Path,required=True);p.add_argument("--out",type=Path,required=True);run(**vars(p.parse_args()))
