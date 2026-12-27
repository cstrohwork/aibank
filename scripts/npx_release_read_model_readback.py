#!/usr/bin/env python3
"""Independent nonproduction release acceptance of paired N-PX voting and reader assets.

One partition at a time; verify original public release bytes, SQLite and row parity.
No shared archive, production data, or live website writes. Missing assets are not zero.
"""
import argparse
import concurrent.futures
from contextlib import closing
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import tempfile
import time

from npx_checkpoint_readback import retrieve, sha, BASE_TABLES, COUNT_TABLES
from npx_governance_read_model import query, KEY

READER_TABLES=("proposal","category","classification","security_summary","investor_summary","topic_summary","sources")


def unpack(source,target,expected):
    with gzip.open(source,"rb") as src,target.open("wb") as dst:
        shutil.copyfileobj(src,dst,1024*1024)
    if sha(target)!=expected:
        raise ValueError("decompressed database SHA-256 mismatch")


def parity(db, left, right, label):
    # Materialize each expected projection once. Re-running the raw annual
    # correlated views inside both EXCEPTs can produce an unbounded planner path.
    db.execute("DROP TABLE IF EXISTS temp.npx_expected")
    db.execute("DROP TABLE IF EXISTS temp.npx_observed")
    db.execute("CREATE TEMP TABLE npx_expected AS "+right)
    db.execute("CREATE TEMP TABLE npx_observed AS "+left)
    expected="SELECT * FROM temp.npx_expected"
    observed="SELECT * FROM temp.npx_observed"
    if db.execute(observed+" EXCEPT "+expected+" LIMIT 1").fetchone() or db.execute(expected+" EXCEPT "+observed+" LIMIT 1").fetchone():
        raise ValueError("exact source/reader parity failure: "+label)
    db.execute("DROP TABLE temp.npx_expected")
    db.execute("DROP TABLE temp.npx_observed")
    print("verified parity: "+label,flush=True)


def inspect(raw,reader,baseline,mp,rm,number):
    """Independent SQLite assertions, including recomputed annual admission keys."""
    actual={}; preserved={}; readers={}
    uri=lambda p:p.resolve().as_uri()+"?mode=ro&immutable=1"
    # Explicitly close each connection and its parity TEMP store; sqlite3
    # connection context managers commit/rollback but do not close.
    with closing(sqlite3.connect(uri(reader),uri=True)) as db:
        db.execute("ATTACH DATABASE ? AS raw",(uri(raw),))
        db.execute("ATTACH DATABASE ? AS base",(uri(baseline),))
        for schema in ("main","raw"):
            assert db.execute(f"PRAGMA {schema}.quick_check").fetchone()==("ok",)
            assert db.execute(f"PRAGMA {schema}.foreign_key_check").fetchone() is None
        assert db.execute("SELECT count(*) FROM raw.archive_inventory WHERE CAST(filer_cik AS INTEGER)%64!=?",(number,)).fetchone()==(0,)
        # Manifest fingerprints must also match the real SQLite inventory, not
        # just the source-catalogue roster and row count. Source pins can then be
        # compared independently across the full generation.
        inventory=db.execute("SELECT * FROM raw.archive_inventory ORDER BY accession").fetchall()
        census=hashlib.sha256(json.dumps(inventory,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()
        assert census==mp["inventory_fingerprint"],"actual raw inventory differs from source roster pin"
        quarters=[list(v) for v in db.execute("""SELECT substr(filing_date,1,4)||'-Q'||((cast(substr(filing_date,6,2) AS integer)-1)/3+1),
             form,archive_status,count(*) FROM raw.archive_inventory GROUP BY 1,2,3 ORDER BY 1,2,3""")]
        assert quarters==mp["inventory_by_quarter"],"actual quarterly/form archive coverage mismatch"
        filing_states=[list(v) for v in db.execute("SELECT parse_state,count(*) FROM raw.filings GROUP BY 1")]
        assert filing_states==mp["filing_states"]
        report_cycles=[list(v) for v in db.execute("SELECT voting_year,report_type,count(*) FROM raw.as_filed_votes GROUP BY 1,2")]
        assert report_cycles==mp["coverage_by_reporting_year"]
        for table in COUNT_TABLES:
            actual[table]=db.execute(f"SELECT count(*) FROM raw.{table}").fetchone()[0]
            assert actual[table]==mp[table],(table,actual[table],mp[table])
        assert db.execute("SELECT count(*) FROM raw.archive_inventory WHERE archive_status='archived'").fetchone()==(mp["archived"],)
        assert dict(db.execute("SELECT status,count(*) FROM raw.proposal_vote_metrics GROUP BY status"))==mp["vote_metric_coverage"]
        assert [list(r) for r in db.execute("SELECT accession,error,attempts FROM raw.ingestion_errors ORDER BY accession")]==mp["error_detail"]
        assert db.execute("SELECT count(*) FROM raw.proposals p LEFT JOIN raw.proposal_vote_metrics m USING(accession,ordinal) WHERE m.accession IS NULL").fetchone()==(0,)
        for table in BASE_TABLES:
            src=f"SELECT * FROM base.{table} WHERE accession IN (SELECT accession FROM raw.archive_inventory)"
            preserved[table]=db.execute("SELECT count(*) FROM ("+src+")").fetchone()[0]
            assert preserved[table]==mp["baseline_preserved"][table],(table,preserved[table])
            assert db.execute(src+f" EXCEPT SELECT * FROM raw.{table} LIMIT 1").fetchone() is None,(table,"baseline")
        extra=("filing_disposition","entity_directory") if rm["schema_version"]>=2 else ()
        for table in READER_TABLES+extra:
            readers[table]=db.execute(f"SELECT count(*) FROM main.{table}").fetchone()[0]
            assert readers[table]==rm["rows"][table],(table,readers[table])
        # Recompute eligible filing keys without relying on the annual_votes view.
        # All known amendments/unparsed/review records or multiple records for a
        # filer/reporting cycle hold analytics; original source rows stay retained.
        independently_eligible="""WITH counts AS (
              SELECT i.filer_cik,f.report_period,count(*) n
              FROM raw.filings f JOIN raw.archive_inventory i USING(accession)
              GROUP BY i.filer_cik,f.report_period),
            bad AS (SELECT DISTINCT i.filer_cik FROM raw.archive_inventory i
              LEFT JOIN raw.filings f USING(accession)
              WHERE i.form='N-PX/A' OR f.accession IS NULL OR f.parse_state='review')
            SELECT p.accession,p.ordinal FROM raw.proposals p
            JOIN raw.filings f USING(accession) JOIN raw.archive_inventory i USING(accession)
            JOIN counts c ON c.filer_cik=i.filer_cik AND c.report_period=f.report_period
            LEFT JOIN bad b ON b.filer_cik=i.filer_cik
            WHERE i.form='N-PX' AND c.n=1 AND b.filer_cik IS NULL"""
        # CTE inside subquery, EXCEPT both directions (not merely equal counts).
        expected="SELECT accession,ordinal FROM ("+independently_eligible+")"
        parity(db,"SELECT accession,ordinal FROM main.proposal",expected,"annual admission identity")
        parity(db,"SELECT accession,ordinal FROM raw.annual_votes",expected,"raw annual gate")
        assert readers["proposal"]==actual["annual_votes"]
        # Direct raw joins, independent of the production reader materializer.
        # Verify exact source and participation fields for every admitted row.
        cols="p.accession,p.ordinal,'cik:'||i.filer_cik,i.filer_name,f.report_type,p.security_id,p.issuer_name,f.report_period,substr(f.report_period,1,4),p.meeting_date,i.filing_date,i.source_url,p.description,p.sponsor,m.status,m.trusted_voted,p.shares_voted,p.shares_loaned,e.eligible_shares,e.eligible_not_voted,e.participation_rate,CASE WHEN e.participation_rate IS NOT NULL THEN 1.0-e.participation_rate END,CASE WHEN m.status IN ('reconciled','zero_voted') THEN m.explicit_no_vote END,CASE WHEN e.accession IS NOT NULL THEN 'verified_exact_proposal' ELSE 'unavailable' END,f.raw_sha256"
        direct="SELECT "+cols+" FROM raw.proposals p JOIN raw.filings f USING(accession) JOIN raw.archive_inventory i USING(accession) JOIN raw.proposal_vote_metrics m USING(accession,ordinal) LEFT JOIN raw.vote_eligibility e USING(accession,ordinal) JOIN main.proposal v USING(accession,ordinal)"
        parity(db,"SELECT accession,ordinal,reporting_investor_id,filer_name,report_type,security_id,issuer_name,report_period,voting_year,meeting_date,filing_date,source_url,description,sponsor,reconciliation_status,exact_trusted_voted,shares_voted,shares_loaned,eligible_shares,eligible_not_voted,participation_rate,eligible_non_vote_rate,explicit_no_vote,eligibility_status,source_raw_sha256 FROM main.proposal",direct,"source and participation values")
        # Recompute the actual share-weighted opposition denominators from
        # source-certified directions and management alignment, not a risk score.
        nums="""WITH split AS (
          SELECT s.accession,s.ordinal,
            SUM(CASE WHEN c.classification IN ('ONE_YEAR','TWO_YEARS','THREE_YEARS') THEN 1 ELSE 0 END) freq,
            SUM(CASE WHEN c.classification='AGAINST' THEN CAST(s.shares_voted AS REAL) ELSE 0 END) proposal_against,
            SUM(CASE WHEN UPPER(TRIM(s.management_alignment))='AGAINST' AND c.classification IN ('FOR','AGAINST','ABSTAIN','WITHHOLD','ONE_YEAR','TWO_YEARS','THREE_YEARS') THEN CAST(s.shares_voted AS REAL) ELSE 0 END) mgmt_against,
            SUM(CASE WHEN UPPER(TRIM(s.management_alignment))='FOR' AND c.classification IN ('FOR','AGAINST','ABSTAIN','WITHHOLD','ONE_YEAR','TWO_YEARS','THREE_YEARS') THEN CAST(s.shares_voted AS REAL) ELSE 0 END) mgmt_for,
            SUM(CASE WHEN UPPER(TRIM(s.management_alignment))='NONE' AND c.classification IN ('FOR','AGAINST','ABSTAIN','WITHHOLD','ONE_YEAR','TWO_YEARS','THREE_YEARS') THEN CAST(s.shares_voted AS REAL) ELSE 0 END) no_rec,
            SUM(CASE WHEN COALESCE(UPPER(TRIM(s.management_alignment)),'') NOT IN ('FOR','AGAINST','NONE') AND c.classification IN ('FOR','AGAINST','ABSTAIN','WITHHOLD','ONE_YEAR','TWO_YEARS','THREE_YEARS') THEN CAST(s.shares_voted AS REAL) ELSE 0 END) unknown_rec
          FROM raw.vote_splits s JOIN raw.vote_split_classifications c USING(accession,ordinal,split_ordinal)
          JOIN main.proposal p USING(accession,ordinal)
          WHERE p.reconciliation_status='reconciled' AND CAST(p.exact_trusted_voted AS REAL)>0
          GROUP BY s.accession,s.ordinal
          HAVING count(*)=(SELECT count(*) FROM raw.vote_splits v WHERE v.accession=s.accession AND v.ordinal=s.ordinal)
        ), counts AS (
          SELECT p.accession,p.ordinal,CASE WHEN split.accession IS NOT NULL THEN CAST(p.exact_trusted_voted AS REAL) END cast_shares,
          CASE WHEN freq=0 THEN CAST(p.exact_trusted_voted AS REAL) END proposal_denom,
          CASE WHEN freq=0 THEN proposal_against END proposal_against,mgmt_against,mgmt_for,mgmt_against+mgmt_for mgmt_denom,no_rec,unknown_rec
          FROM main.proposal p LEFT JOIN split USING(accession,ordinal))
        SELECT accession,ordinal,ROUND(cast_shares,6),ROUND(proposal_denom,6),ROUND(proposal_against,6),
          ROUND(mgmt_against,6),ROUND(mgmt_for,6),ROUND(mgmt_denom,6),ROUND(no_rec,6),ROUND(unknown_rec,6),
          ROUND(proposal_against/NULLIF(proposal_denom,0),12),ROUND(mgmt_against/NULLIF(mgmt_denom,0),12),
          ROUND(mgmt_for/NULLIF(mgmt_denom,0),12),ROUND(mgmt_denom/NULLIF(cast_shares,0),12) FROM counts"""
        parity(db,"SELECT accession,ordinal,ROUND(reconciled_cast_shares,6),ROUND(proposal_opposition_denominator,6),ROUND(against_proposal_shares,6),ROUND(against_management_shares,6),ROUND(aligned_management_shares,6),ROUND(management_alignment_denominator,6),ROUND(no_recommendation_shares,6),ROUND(unknown_management_shares,6),ROUND(against_proposal_rate,12),ROUND(against_management_rate,12),ROUND(management_alignment_rate,12),ROUND(management_alignment_coverage,12) FROM main.proposal",nums,"source opposition arithmetic")
        parity(db,"SELECT accession,ordinal,category FROM main.category",
               "SELECT c.accession,c.ordinal,c.category FROM raw.proposal_categories c JOIN main.proposal p USING(accession,ordinal)","category")
        classcols=[r[1] for r in db.execute("PRAGMA main.table_info(classification)")]
        raw_class_cols={"accession","ordinal","classification","split_ordinal","as_filed_direction","as_filed_split_shares","classified_shares","evidence_kind"}
        parity(db,"SELECT "+",".join(classcols)+" FROM main.classification",
               "SELECT "+",".join(("c." if c in raw_class_cols else "p.")+c for c in classcols)+" FROM raw.as_filed_vote_classifications c JOIN main.proposal p USING(accession,ordinal)","classification evidence")
        parity(db,"SELECT accession,reporting_investor_id,filer_name,report_period,report_type,filing_date,source_url,raw_sha256 FROM main.sources",
               "SELECT DISTINCT p.accession,p.reporting_investor_id,p.filer_name,p.report_period,p.report_type,p.filing_date,p.source_url,f.raw_sha256 FROM main.proposal p JOIN raw.filings f USING(accession)","source links")
        # Recompute separately scoped summary counts/rates from verified proposal
        # detail. Source shares are exact text; numeric rates rounded for parity.
        metrics="count(*),count(reconciled_cast_shares),count(proposal_opposition_denominator),count(CASE WHEN management_alignment_denominator>0 THEN 1 END)"
        ratios=",ROUND(SUM(against_proposal_shares)/NULLIF(SUM(proposal_opposition_denominator),0),12),ROUND(SUM(against_management_shares)/NULLIF(SUM(management_alignment_denominator),0),12),ROUND(SUM(aligned_management_shares)/NULLIF(SUM(management_alignment_denominator),0),12),ROUND(SUM(management_alignment_denominator)/NULLIF(SUM(reconciled_cast_shares),0),12)"
        for table,columns,source,where in [
            ("security_summary",KEY+",security_id","main.proposal","WHERE security_id IS NOT NULL"),
            ("investor_summary",KEY,"main.proposal",""),
            ("topic_summary",KEY+",security_id,category","main.proposal JOIN main.category USING(accession,ordinal)","WHERE security_id IS NOT NULL")]:
            names=columns+",reported_proposals,reconciled_cast_proposals,applicable_proposals,management_covered_proposals"
            rates=",ROUND(against_proposal_rate,12),ROUND(against_management_rate,12),ROUND(management_alignment_rate,12),ROUND(management_alignment_coverage,12)"
            parity(db,f"SELECT {names}{rates} FROM main.{table}",f"SELECT {columns},{metrics}{ratios} FROM {source} {where} GROUP BY {columns}",table)
        if rm["schema_version"]>=2:
            cols="accession,reporting_investor_id,filer_name,form,filing_date,report_period,report_type,amendment_type,archive_status,parse_state,as_filed_proposals,source_error,attempts,source_url,source_raw_sha256"
            parity(db,"SELECT "+cols+" FROM main.filing_disposition",
                """SELECT i.accession,'cik:'||i.filer_cik,i.filer_name,i.form,i.filing_date,
                f.report_period,f.report_type,f.amendment_type,i.archive_status,f.parse_state,
                f.proposal_count,e.error,e.attempts,i.source_url,i.raw_sha256
                FROM raw.archive_inventory i LEFT JOIN raw.filings f USING(accession)
                LEFT JOIN raw.ingestion_errors e USING(accession)""","full calendar filing provenance")
            parity(db,"SELECT accession,annual_proposals FROM main.filing_disposition",
                  """SELECT d.accession,CASE WHEN d.parse_state IS NOT NULL
                  THEN (SELECT count(*) FROM main.proposal p WHERE p.accession=d.accession) END
                  FROM main.filing_disposition d""","per-filing annual count")
            parity(db,"SELECT accession,filer_has_amendment,filer_has_unresolved,same_period_filing_count FROM main.filing_disposition",
                  """SELECT i.accession, EXISTS(SELECT 1 FROM raw.archive_inventory x WHERE x.filer_cik=i.filer_cik AND x.form='N-PX/A'),
                  EXISTS(SELECT 1 FROM raw.archive_inventory x LEFT JOIN raw.filings f USING(accession) WHERE x.filer_cik=i.filer_cik AND (f.accession IS NULL OR f.parse_state='review')),
                  CASE WHEN z.report_period IS NOT NULL THEN (SELECT count(*) FROM raw.archive_inventory a JOIN raw.filings f USING(accession) WHERE a.filer_cik=i.filer_cik AND f.report_period=z.report_period) END
                  FROM raw.archive_inventory i LEFT JOIN raw.filings z USING(accession)""","independent amendment/identity flags")
            assert db.execute("""SELECT count(*) FROM main.filing_disposition WHERE disposition !=
                 CASE WHEN archive_status!='archived' THEN 'unarchived'
                      WHEN source_error IS NOT NULL THEN 'ingestion_held' WHEN parse_state IS NULL THEN 'unattempted'
                      WHEN parse_state='review' THEN 'cover_review' WHEN parse_state='notice' THEN 'notice_no_ballot'
                      WHEN filer_has_amendment THEN 'amendment_review' WHEN filer_has_unresolved THEN 'filer_unresolved'
                      WHEN same_period_filing_count!=1 THEN 'same_cycle_multiple_reports'
                      WHEN annual_proposals=as_filed_proposals THEN 'annual_admitted' ELSE 'annual_unresolved' END""").fetchone()==(0,)
            parity(db,"SELECT entity_type,entity_id,label FROM main.entity_directory",
                  """SELECT DISTINCT 'security',security_id,issuer_name FROM raw.proposals WHERE security_id IS NOT NULL AND issuer_name!=''
                  UNION SELECT DISTINCT 'investor','cik:'||filer_cik,filer_name FROM raw.archive_inventory WHERE filer_name!=''
                  UNION SELECT DISTINCT 'topic',category,category FROM raw.proposal_categories""","as-filed entity directory")
        assert db.execute("SELECT count(*) FROM main.activism_signal WHERE activism_risk_status!='not_scored' OR signal_status!=CASE WHEN against_management_shares>0 THEN 'historical_dissent_observed' WHEN management_alignment_denominator>0 THEN 'no_dissent_in_covered_votes' ELSE 'management_alignment_unavailable' END").fetchone()==(0,)
        elig=db.execute("SELECT count(*) FROM main.proposal WHERE eligible_shares IS NOT NULL").fetchone()[0]
        assert db.execute("SELECT count(*) FROM main.proposal WHERE eligible_shares IS NULL AND (participation_rate IS NOT NULL OR eligible_not_voted IS NOT NULL OR eligible_non_vote_rate IS NOT NULL)").fetchone()==(0,)
        probes={}
        for ticker,cusip in (("NVDA","67066G104"),("KDP","49271V100")):
            assert db.execute("SELECT count(*) FROM raw.as_filed_votes WHERE security_id=?",("cusip:"+cusip,)).fetchone()==(mp["issuer_probe"][ticker],)
            probes[ticker]=db.execute("SELECT count(*) FROM main.proposal WHERE security_id=? AND report_period='2026-06-30'",("cusip:"+cusip,)).fetchone()[0]
        assert db.execute("SELECT count(*) FROM main.sources WHERE source_url NOT LIKE 'https://www.sec.gov/Archives/edgar/data/%/'||accession||'.txt'").fetchone()==(0,)
    return {"raw_counts":actual,"baseline_exact":preserved,"reader_counts":readers,"source_eligible_proposals":elig,"annual_2026_issuer_probes":probes,
            "raw_inventory_fingerprint":census,"actual_quarter_form_coverage":quarters,
            "actual_filing_states":filing_states,"actual_reporting_year_report_type_counts":report_cycles}


def verify(assets,number,out,baseline,source_commit,archive_commit):
    rawstem=f"npx-p{number:02d}";readstem=f"npx-read-p{number:02d}"
    names=[rawstem+".json",rawstem+".sqlite.gz",readstem+".json",readstem+".sqlite.gz"]
    if not all(n in assets and assets[n].get("digest") for n in names):
        raise ValueError("incomplete published asset quartet")
    rawmeta,rawgzip,readmeta,readgzip=(assets[n] for n in names)
    rp=out/names[0];mp_digest=retrieve(rawmeta,rp);mp=json.loads(rp.read_text())
    vp=out/names[2];rm_digest=retrieve(readmeta,vp);rm=json.loads(vp.read_text())
    assert mp["partition"]==rm["partition"]==number and mp["partition_count"]==rm["partition_count"]==64
    assert (mp["source_commit"],mp["archive_commit"],mp["baseline_sha256"])==(rm["source_commit"],rm["archive_commit"],rm["baseline_sha256"])
    assert (mp["source_commit"],mp["archive_commit"])==(source_commit,archive_commit)
    assert rm["checkpoint_sha256"]==mp_digest and rm["source_database_sha256"]==mp["database_sha256"]
    assert mp["gzip_sha256"]==rawgzip["digest"].removeprefix("sha256:") and mp["gzip_bytes"]==rawgzip["size"]
    assert rm["gzip_sha256"]==readgzip["digest"].removeprefix("sha256:") and rm["gzip_bytes"]==readgzip["size"]
    for k,v in rm["coverage"].items():assert mp[k]==v,(k,"coverage")
    receipt=out/(readstem+".verified.json")
    if receipt.exists():
        old=json.loads(receipt.read_text())
        assert old["raw_manifest_sha256"]==mp_digest and old["reader_manifest_sha256"]==rm_digest
        return old
    start=time.monotonic()
    with tempfile.TemporaryDirectory(prefix=rawstem+"-",dir=out) as tmp:
        temp=Path(tmp);rawgz=temp/"raw.gz";readgz=temp/"reader.gz"
        retrieve(rawgzip,rawgz);retrieve(readgzip,readgz)
        raw=temp/"raw.sqlite";reader=temp/"reader.sqlite"
        unpack(rawgz,raw,mp["database_sha256"]);unpack(readgz,reader,rm["read_database_sha256"])
        result=inspect(raw,reader,baseline,mp,rm,number)
        latency={}
        for ticker,cusip in (("NVDA","67066G104"),("KDP","49271V100")):
            started=time.perf_counter()
            response=query({number:(reader,rm)},"proposals","2026-06-30","cusip:"+cusip,limit=20)
            assert response["total_observed_rows"]==result["annual_2026_issuer_probes"][ticker]
            assert response["partitions_available"]==1 and response["partitions_required"]==64
            latency[ticker]=round(1000*(time.perf_counter()-started),3)
        result.update({"partition":number,"raw_manifest_sha256":mp_digest,"reader_manifest_sha256":rm_digest,
          "raw_database_sha256":mp["database_sha256"],"reader_database_sha256":rm["read_database_sha256"],
          "raw_gzip_sha256":mp["gzip_sha256"],"reader_gzip_sha256":rm["gzip_sha256"],
          "archive_commit":mp["archive_commit"],"source_commit":mp["source_commit"],"baseline_sha256":mp["baseline_sha256"],
          "archived":mp["archived"],"unarchived":mp["unarchived"],"held_error_accessions":mp["held_error_accessions"],
          "query_ms_single_shard":latency,"verification_seconds":round(time.monotonic()-start,3)})
    receipt.write_text(json.dumps(result,indent=2)+"\n")
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--release-metadata",type=Path,required=True)
    p.add_argument("--baseline",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--workers",type=int,choices=(1,2),default=1)
    p.add_argument("--source-commit",required=True)
    p.add_argument("--archive-commit",required=True)
    args=p.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    assets={a["name"]:a for a in json.loads(args.release_metadata.read_text())["assets"]}
    baseline_sha=sha(args.baseline)
    assert baseline_sha=="42728648cfe5532c9a1eb8d1e6bd02b4e450bd18ade684378487b3ca66929d46"
    nums=[n for n in range(64) if all(assets.get(x,{}).get("digest") for x in (f"npx-p{n:02d}.json",f"npx-p{n:02d}.sqlite.gz",f"npx-read-p{n:02d}.json",f"npx-read-p{n:02d}.sqlite.gz"))]
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        results=[]
        for f in concurrent.futures.as_completed([pool.submit(verify,assets,n,args.out,args.baseline,args.source_commit,args.archive_commit) for n in nums]):
            r=f.result();assert r["baseline_sha256"]==baseline_sha
            results.append(r);print(json.dumps(r),flush=True)
    total={t:sum(r["reader_counts"].get(t,0) for r in results) for t in sorted({key for r in results for key in r["reader_counts"]})}
    rollup={"partitions":len(results),"partition_ids":sorted(r["partition"] for r in results),"reader_counts":total,
            "source_eligible_proposals":sum(r["source_eligible_proposals"] for r in results),"archive_count":sum(r["archived"] for r in results),
            "held_error_accessions":sum(r["held_error_accessions"] for r in results),"scope":"Independently read exact released raw and reader assets; incomplete until 64 partitions verified; not production."}
    (args.out/"reader-rollup.json").write_text(json.dumps(rollup,indent=2)+"\n");print(json.dumps(rollup),flush=True)

if __name__=="__main__":main()
