#!/usr/bin/env python3
"""Materialize and query an independently verified N-PX CIK shard, read-only.

Nonproduction consumer: the original vote DB stays immutable. Each read DB keeps
the same CIK partition and annual amendment/reconciliation gate. No holdings joins
or issuer-wide vote claims. Aggregate REAL share opportunities are not owned shares.
"""
import argparse
from contextlib import ExitStack
import heapq
import itertools
import json
from pathlib import Path
import sqlite3
import time
from datetime import date
import npx_voting as npx

from npx_partitioned_candidate import PARTITIONS, partition, sha

SCHEMA_VERSION=1
MAX_LIMIT=1000
MAX_OFFSET=10000

AGG="""count(*) AS reported_proposals,
 count(reconciled_cast_shares) AS reconciled_cast_proposals,
 count(proposal_opposition_denominator) AS applicable_proposals,
 count(CASE WHEN management_alignment_denominator>0 THEN 1 END) AS management_covered_proposals,
 SUM(reconciled_cast_shares) AS reconciled_cast_shares,
 SUM(proposal_opposition_denominator) AS proposal_opposition_denominator,
 SUM(against_proposal_shares) AS against_proposal_shares,
 SUM(management_alignment_denominator) AS management_alignment_denominator,
 SUM(against_management_shares) AS against_management_shares,
 SUM(aligned_management_shares) AS aligned_management_shares,
 SUM(no_recommendation_shares) AS no_recommendation_shares,
 SUM(unknown_management_shares) AS unknown_management_shares,
 SUM(against_proposal_shares)/NULLIF(SUM(proposal_opposition_denominator),0) AS against_proposal_rate,
 SUM(against_management_shares)/NULLIF(SUM(management_alignment_denominator),0) AS against_management_rate,
 SUM(aligned_management_shares)/NULLIF(SUM(management_alignment_denominator),0) AS management_alignment_rate,
 SUM(management_alignment_denominator)/NULLIF(SUM(reconciled_cast_shares),0) AS management_alignment_coverage,
 MAX(meeting_date) AS latest_meeting_date, MAX(filing_date) AS latest_filing_date"""
KEY="report_period,voting_year,reporting_investor_id,filer_name,report_type"

def build(source, checkpoint_path, output):
    checkpoint=json.loads(Path(checkpoint_path).read_text())
    if checkpoint["partition_count"]!=PARTITIONS or not 0<=checkpoint["partition"]<PARTITIONS:
        raise ValueError("invalid partition manifest")
    if sha(source)!=checkpoint["database_sha256"]:
        raise ValueError("source database SHA-256 mismatch")
    out=Path(output)
    if out.exists() or out.with_suffix(".json").exists() or out.resolve()==Path(source).resolve():
        raise ValueError("output must be a new file")
    started=time.monotonic()
    db=sqlite3.connect(out.resolve().as_uri()+"?mode=rwc",uri=True)
    try:
        db.execute("ATTACH DATABASE ? AS src",(Path(source).resolve().as_uri()+"?mode=ro&immutable=1",))
        if db.execute("PRAGMA src.quick_check").fetchone()!=("ok",) or db.execute("PRAGMA src.foreign_key_check").fetchone():
            raise ValueError("source database integrity failure")
        # Catch changed, incomplete or inconsistent source checkpoint manifests.
        for table in ("archive_inventory","filings","proposals","vote_splits","annual_votes"):
            count=db.execute(f"SELECT count(*) FROM src.{table}").fetchone()[0]
            if count!=checkpoint[table]: raise ValueError("source count mismatch: "+table)
        if db.execute("SELECT count(*) FROM src.archive_inventory WHERE CAST(filer_cik AS INTEGER)%?!=?",(PARTITIONS,checkpoint["partition"])).fetchone()[0]:
            raise ValueError("source CIK partition isolation violation")
        if db.execute("SELECT count(*) FROM src.proposals p LEFT JOIN src.proposal_vote_metrics m USING(accession,ordinal) WHERE m.accession IS NULL").fetchone()[0]:
            raise ValueError("source classification migration incomplete")
        with db:
            db.execute("""CREATE TABLE proposal AS SELECT o.*,p.shares_voted,p.shares_loaned,p.eligible_shares,
                p.eligible_not_voted,p.participation_rate,p.eligible_non_vote_rate,p.explicit_no_vote,p.eligibility_status,
                f.raw_sha256 AS source_raw_sha256
                FROM src.annual_governance_proposal_opposition o JOIN src.as_filed_vote_participation p USING(accession,ordinal)
                JOIN src.filings f USING(accession)""")
            db.execute("CREATE UNIQUE INDEX proposal_key ON proposal(accession,ordinal)")
            db.execute("""CREATE INDEX proposal_security ON proposal
                  (report_period,security_id,reporting_investor_id,report_type,meeting_date,accession,ordinal)""")
            db.execute("""CREATE INDEX proposal_investor ON proposal
                  (report_period,reporting_investor_id,report_type,security_id,meeting_date,accession,ordinal)""")
            db.execute("""CREATE TABLE category AS SELECT c.accession,c.ordinal,c.category
                 FROM src.proposal_categories c JOIN main.proposal p USING(accession,ordinal)""")
            db.execute("CREATE UNIQUE INDEX category_key ON category(accession,ordinal,category)")
            db.execute("CREATE INDEX category_lookup ON category(category,accession,ordinal)")
            db.execute("""CREATE TABLE classification AS SELECT p.report_period,p.reporting_investor_id,p.filer_name,
                p.report_type,p.security_id,p.issuer_name,p.meeting_date,p.filing_date,p.source_url,p.source_raw_sha256,
                c.accession,c.ordinal,c.classification,c.split_ordinal,c.as_filed_direction,c.as_filed_split_shares,
                c.classified_shares,c.evidence_kind
                FROM src.as_filed_vote_classifications c JOIN main.proposal p USING(accession,ordinal)""")
            db.execute("""CREATE INDEX class_security ON classification
                (report_period,security_id,reporting_investor_id,report_type,accession,ordinal,split_ordinal)""")
            db.execute("""CREATE INDEX class_investor ON classification
                (report_period,reporting_investor_id,security_id,report_type,accession,ordinal,split_ordinal)""")
            db.execute(f"""CREATE TABLE security_summary AS SELECT {KEY},security_id,MIN(issuer_name) AS issuer_name,{AGG}
                 FROM proposal WHERE security_id IS NOT NULL GROUP BY {KEY},security_id""")
            db.execute(f"""CREATE TABLE investor_summary AS SELECT {KEY},{AGG}
                 FROM proposal GROUP BY {KEY}""")
            db.execute(f"""CREATE TABLE topic_summary AS SELECT {KEY},security_id,MIN(issuer_name) AS issuer_name,c.category,{AGG}
                 FROM proposal p JOIN category c USING(accession,ordinal)
                 WHERE security_id IS NOT NULL GROUP BY {KEY},security_id,c.category""")
            db.execute("""CREATE INDEX security_lookup ON security_summary
                (report_period,security_id,reporting_investor_id,report_type,filer_name)""")
            db.execute("""CREATE INDEX security_investor ON security_summary
                (report_period,reporting_investor_id,security_id,report_type,filer_name)""")
            db.execute("""CREATE INDEX investor_lookup ON investor_summary
                (report_period,reporting_investor_id,report_type,filer_name)""")
            db.execute("""CREATE INDEX topic_lookup ON topic_summary
                (report_period,category,security_id,reporting_investor_id,report_type,filer_name)""")
            db.execute("""CREATE INDEX topic_security ON topic_summary
                (report_period,security_id,reporting_investor_id,category,report_type,filer_name)""")
            db.execute("""CREATE VIEW activism_signal AS SELECT *,
               CASE WHEN against_management_shares>0 THEN 'historical_dissent_observed'
                 WHEN management_alignment_denominator>0 THEN 'no_dissent_in_covered_votes'
                 ELSE 'management_alignment_unavailable' END AS signal_status,
               'not_scored' AS activism_risk_status
               FROM security_summary""")
            db.execute("""CREATE TABLE sources AS SELECT DISTINCT p.accession,p.reporting_investor_id,p.filer_name,
               p.report_period,p.report_type,p.filing_date,p.source_url,f.raw_sha256
               FROM proposal p JOIN src.filings f USING(accession)""")
            db.execute("CREATE UNIQUE INDEX source_lookup ON sources(accession)")
        rows={table:db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
              for table in ("proposal","category","classification","security_summary","investor_summary","topic_summary","sources")}
        if rows["proposal"]!=checkpoint["annual_votes"]:
            raise ValueError("annual gate row preservation failed")
        # Independently compare aggregate outputs to source SQL views, with exact
        # integer counts and rounded presentation rates. Original shares stay exact text.
        for table,view,columns in [
            ("security_summary","annual_governance_opposition_by_investor_security",KEY+",security_id"),
            ("investor_summary","annual_governance_opposition_by_investor",KEY),
            ("topic_summary","annual_governance_opposition_by_topic",KEY+",security_id,category")]:
            names=columns+",reported_proposals,reconciled_cast_proposals,applicable_proposals,management_covered_proposals"
            rates=",ROUND(against_proposal_rate,12),ROUND(against_management_rate,12),ROUND(management_alignment_rate,12),ROUND(management_alignment_coverage,12)"
            ours=f"SELECT {names}{rates} FROM main.{table}"
            original=f"SELECT {names}{rates} FROM src.{view}"
            if db.execute(f"{ours} EXCEPT {original} LIMIT 1").fetchone() or db.execute(f"{original} EXCEPT {ours} LIMIT 1").fetchone():
                raise ValueError("aggregate source parity failed: "+table)
        db.execute("DETACH DATABASE src")
        if db.execute("PRAGMA integrity_check").fetchone()!=("ok",):
            raise ValueError("read model integrity failure")
        db.close()
        manifest={
            "schema_version":SCHEMA_VERSION,"partition":checkpoint["partition"],"partition_count":PARTITIONS,
            "archive_commit":checkpoint["archive_commit"],"source_commit":checkpoint["source_commit"],
            "baseline_sha256":checkpoint["baseline_sha256"],"checkpoint_sha256":sha(checkpoint_path),
            "source_database_sha256":checkpoint["database_sha256"],"read_database_sha256":sha(out),
            "rows":rows,"coverage":{k:checkpoint[k] for k in ("archive_inventory","archived","unarchived","filings","proposals","annual_votes","unattempted_archived","held_error_accessions","vote_metric_coverage")},
            "build_seconds":round(time.monotonic()-started,3),
            "scope":"Annual-gated source-backed reporting CIK partition; not market-wide or production"}
        out.with_suffix(".json").write_text(json.dumps(manifest,indent=2,allow_nan=False)+"\n")
        return manifest
    except BaseException:
        db.close()
        out.unlink(missing_ok=True)
        raise

TABLES={
    "security":("security_summary",["reporting_investor_id","report_type","filer_name","security_id"]),
    "investor":("investor_summary",["reporting_investor_id","report_type","filer_name"]),
    "topic":("topic_summary",["reporting_investor_id","report_type","filer_name","security_id","category"]),
    "proposals":("proposal",["reporting_investor_id","report_type","security_id","meeting_date","accession","ordinal"]),
    "activism":("activism_signal",["reporting_investor_id","report_type","filer_name","security_id"]),
    "classifications":("classification",["reporting_investor_id","report_type","security_id","accession","ordinal","evidence_kind","classification","split_ordinal"])
}
def validate_models(root):
    """Digest check all present artifacts once at read-session creation."""
    paths={}
    common=None
    for p in sorted(Path(root).glob("npx-read-p*.json")):
        d=json.loads(p.read_text())
        part=d["partition"]; db=p.with_suffix(".sqlite")
        if d["schema_version"]!=SCHEMA_VERSION or d["partition_count"]!=PARTITIONS or not 0<=part<PARTITIONS or part in paths:
            raise ValueError("inconsistent, duplicate or unsupported read manifest")
        if p.name!=f"npx-read-p{part:02d}.json" or not db.is_file() or sha(db)!=d["read_database_sha256"]:
            raise ValueError("read-model file name or digest mismatch")
        identity=(d["archive_commit"],d["source_commit"],d["baseline_sha256"])
        if common is None: common=identity
        if common!=identity: raise ValueError("read snapshots have mixed source or archive vintages")
        paths[part]=(db,d)
    if not paths: raise ValueError("no verified read models")
    return paths

def query(models, kind, period, security=None, investor=None, topic=None, limit=100, offset=0):
    if kind not in TABLES or not 1<=limit<=MAX_LIMIT or not 0<=offset<=MAX_OFFSET:
        raise ValueError("invalid query or pagination")
    if not (security or investor or topic):
        raise ValueError("explicit security, reporting investor or topic scope required")
    if kind=="investor" and (security or topic) or kind!="topic" and kind!="proposals" and topic:
        raise ValueError("filter incompatible with query type")
    try:
        if date.fromisoformat(period).isoformat()!=period: raise ValueError
    except (TypeError,ValueError): raise ValueError("ISO reporting period required")
    if security and (not security.startswith("cusip:") or npx.cusip_id(security[6:])!=security): raise ValueError("canonical checksum-valid security ID required")
    if investor and (not investor.startswith("cik:") or len(investor)!=14 or not investor[4:].isdigit()):
        raise ValueError("canonical reporting CIK required")
    parts=[partition(investor)] if investor else list(range(PARTITIONS))
    available={p:models[p] for p in parts if p in models}
    table,sort=TABLES[kind]
    predicates=["report_period=?"];args=[period]
    if security: predicates.append("security_id=?");args.append(security)
    if investor: predicates.append("reporting_investor_id=?");args.append(investor)
    if topic:
        predicates.append("EXISTS (SELECT 1 FROM category c WHERE c.accession=proposal.accession AND c.ordinal=proposal.ordinal AND c.category=?)" if kind=="proposals" else "category=?")
        args.append(topic)
    where=" AND ".join(predicates)
    numeric={"ordinal","split_ordinal"}
    order=", ".join("COALESCE("+c+",-1)" if c in numeric else "COALESCE("+c+",'')" for c in sort)
    key=lambda row:tuple(row[c] if row[c] is not None else (-1 if c in numeric else "") for c in sort)
    with ExitStack() as stack:
        streams=[]
        count=0
        for part,(path,meta) in available.items():
            db=sqlite3.connect(path.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)
            stack.callback(db.close)
            db.row_factory=sqlite3.Row
            count+=db.execute(f"SELECT count(*) FROM {table} WHERE {where}",args).fetchone()[0]
            streams.append(db.execute(f"SELECT * FROM {table} WHERE {where} ORDER BY {order} LIMIT ?",[*args,limit+offset]))
        merged=heapq.merge(*streams,key=key)
        try:
            rows=[dict(r) for r in itertools.islice(merged,offset,offset+limit)]
        finally:
            merged.close()
    cover={k:sum(d["coverage"][k] for _,d in available.values()) for k in ("archive_inventory","archived","unarchived","filings","proposals","annual_votes","unattempted_archived","held_error_accessions")}
    cover["annual_gate_excluded_proposals"]=cover["proposals"]-cover["annual_votes"]
    classes={}
    for _,d in available.values():
        for name,n in d["coverage"]["vote_metric_coverage"].items(): classes[name]=classes.get(name,0)+n
    cover["vote_metric_coverage"]=classes
    return {"schema_version":SCHEMA_VERSION,"kind":kind,"report_period":period,
            "security_id":security,"reporting_investor_id":investor,"topic":topic,
            "partitions_required":len(parts),"partitions_available":len(available),
            "coverage":cover,"processing_coverage_complete":len(available)==len(parts) and not cover["unarchived"] and not cover["unattempted_archived"] and not cover["held_error_accessions"],
            "scope":"Verified annual-gated CIK shards only; not issuer-wide holdings or all shareholder votes",
            "offset":offset,"limit":limit,"total_observed_rows":count,
            "next_offset":offset+limit if offset+limit<count and offset+limit<=MAX_OFFSET else None,
            "rows":rows}

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    sub=ap.add_subparsers(dest="action",required=True)
    b=sub.add_parser("build");b.add_argument("--source",type=Path,required=True);b.add_argument("--checkpoint",type=Path,required=True);b.add_argument("--out",type=Path,required=True)
    q=sub.add_parser("query");q.add_argument("--root",type=Path,required=True);q.add_argument("--kind",choices=TABLES,required=True);q.add_argument("--period",required=True);q.add_argument("--security");q.add_argument("--investor");q.add_argument("--topic");q.add_argument("--limit",type=int,default=100);q.add_argument("--offset",type=int,default=0);q.add_argument("--out",type=Path)
    args=ap.parse_args()
    if args.action=="build": result=build(args.source,args.checkpoint,args.out)
    else:
        result=query(validate_models(args.root),args.kind,args.period,args.security,args.investor,args.topic,args.limit,args.offset)
        if args.out:
            if args.out.exists(): raise ValueError("output exists")
            args.out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(json.dumps(result,indent=2,allow_nan=False))
if __name__=="__main__":main()
