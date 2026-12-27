"""Read-only, explicitly scoped N-PX governance and activism evidence export.

The annual amendment gate and reconciliation views are the only analytics source.
No joined ownership, implied eligible shares, fund roll-up, or issuer risk score.
"""
import argparse
import json
import sqlite3
from pathlib import Path

MAX_ROWS = 10000
VIEWS = {
    "security": "annual_governance_opposition_by_investor_security",
    "topics": "annual_governance_opposition_by_topic",
    "activism": "annual_activism_governance_signal",
    "proposals": "annual_governance_proposal_opposition",
}

def export(db, period, investors, securities):
    if not investors or not securities:
        raise ValueError("explicit reporting investors and security IDs required")
    db.row_factory = sqlite3.Row
    ip = ",".join("?" for _ in investors)
    sp = ",".join("?" for _ in securities)
    base = f"report_period=? AND reporting_investor_id IN ({ip})"
    args = [period, *investors]
    def query(sql, params):
        rows = db.execute(sql + " LIMIT ?", (*params, MAX_ROWS+1)).fetchall()
        if len(rows)>MAX_ROWS:
            raise ValueError("export exceeds bounded row limit; narrow scope")
        return [dict(r) for r in rows]
    result = {
        "schema_version": 1, "report_period": period,
        "scope": "Selected N-PX reporting investors; selected securities; not market-wide coverage",
        "reporting_investor_ids": sorted(investors), "security_ids": sorted(securities),
        "investors": query("SELECT * FROM annual_governance_opposition_by_investor WHERE "+base+
                           " ORDER BY reporting_investor_id,report_type", args),
    }
    for key, view in VIEWS.items():
        order = "reporting_investor_id,report_type,security_id"
        if key == "proposals": order += ",accession,ordinal"
        if key == "topics": order += ",category"
        result[key] = query(f"SELECT * FROM {view} WHERE {base} AND security_id IN ({sp}) ORDER BY {order}",
                            [*args, *securities])
    for r in result["proposals"]:
        r["categories"] = [row[0] for row in db.execute(
            "SELECT category FROM proposal_categories WHERE accession=? AND ordinal=? ORDER BY category",
            (r["accession"], r["ordinal"]))]
    result["sources"] = query(f"""SELECT DISTINCT v.accession,v.reporting_investor_id,v.filer_name,
         v.report_type,v.report_period,v.filing_date,v.source_url,f.raw_sha256
         FROM annual_votes v JOIN filings f USING(accession)
         WHERE v.report_period=? AND v.reporting_investor_id IN ({ip})
         ORDER BY v.accession""", args)
    return result

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db",type=Path,required=True)
    ap.add_argument("--period",required=True)
    ap.add_argument("--investor",action="append",required=True,help="canonical cik:0000000000 ID")
    ap.add_argument("--security",action="append",required=True,help="canonical cusip: ID")
    ap.add_argument("--out",type=Path,required=True)
    args=ap.parse_args()
    if args.db.resolve()==args.out.resolve():
        ap.error("output must not overwrite source database")
    with sqlite3.connect(args.db.resolve().as_uri()+"?mode=ro",uri=True) as db:
        result=export(db,args.period,args.investor,args.security)
    args.out.write_text(json.dumps(result,indent=2,ensure_ascii=False,allow_nan=False)+"\n")
if __name__=="__main__": main()
