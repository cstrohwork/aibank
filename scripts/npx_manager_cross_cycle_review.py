#!/usr/bin/env python3
"""Read-only, source-bound cross-cycle manager review; never annual admission.

Inputs: retained independently pinned raw SQLite shards and current archive,
strict source replay SQLite, known-calendar ledger, prior review CIK roster,
and cached archive tars. No SEC requests, DB writes or implicit eligibility.
The caller must verify the current archive pin and full calendar cutoff.
"""
import argparse
from collections import Counter
from contextlib import closing
from datetime import date, datetime
from decimal import Decimal
import gzip
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import tarfile
import xml.etree.ElementTree as ET

BASELINE = "42728648cfe5532c9a1eb8d1e6bd02b4e450bd18ade684378487b3ca66929d46"
CURRENT = "2026-06-30"
MODE = "single_reporting_manager_distinct_prior_annual_restatements"
REPORT = "INSTITUTIONAL MANAGER VOTING REPORT"
TABLES = ("archive_inventory","filings","proposals","vote_splits","proposal_categories",
          "proposal_series","proposal_managers","ingestion_errors","proposal_vote_metrics",
          "vote_split_classifications","vote_eligibility")
VIEWS = ("as_filed_votes","as_filed_vote_classifications","as_filed_vote_participation",
         "as_filed_proposal_opposition","as_filed_proposal_opposition_counts","annual_votes")

def require(condition, message):
    if not condition:
        raise ValueError(message)

def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def rowhash(rows):
    return hashlib.sha256(json.dumps(rows,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode()).hexdigest()

def local(tag):
    return tag.rsplit("}",1)[-1]

def direct(el):
    pairs=[(local(e.tag),(e.text or "").strip()) for e in el if not len(e)]
    require(len(dict(pairs))==len(pairs),"duplicate raw field")
    return dict(pairs)

def tags(el,name):
    return [(e.text or "").strip() for e in el.iter() if local(e.tag)==name and not len(e)]

def one(el,name):
    vals=tags(el,name)
    require(len(vals)==1 and vals[0]!="","missing/duplicate cover "+name)
    return vals[0]

def optional(el,name):
    vals=tags(el,name)
    require(len(vals)<=1,"duplicate cover "+name)
    return vals[0] if vals else None

def ro(p):
    return sqlite3.connect(p.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)

def rows(db,table,accessions):
    cols=[r[1] for r in db.execute('PRAGMA table_info("'+table+'")') if r[1]!="parsed_at"]
    require(cols and "accession" in cols,"missing accession-scoped schema "+table)
    sql='SELECT '+",".join('"'+c+'"' for c in cols)+' FROM "'+table+'" WHERE accession IN ('+",".join("?" for _ in accessions)+")"
    return cols, sorted(db.execute(sql,accessions).fetchall(),key=lambda r:json.dumps(r,ensure_ascii=True))

def source_scope(raw, accession, state, filing):
    require(hashlib.sha256(raw).hexdigest()==state["sha256"]==filing["raw_sha256"],"source digest mismatch")
    require(len(raw)==state["raw_bytes"],"source bytes")
    header=raw.split(b"<SEC-HEADER>",1)[1].split(b"</SEC-HEADER>",1)[0]
    for field,value in {"ACCESSION NUMBER":accession,"CONFORMED SUBMISSION TYPE":state["form"],
                        "CENTRAL INDEX KEY":state["cik"],"CONFORMED PERIOD OF REPORT":filing["report_period"].replace("-",""),
                        "FILED AS OF DATE":state["filing_date"].replace("-","")}.items():
        require(re.findall(rb"(?im)^\s*"+field.encode()+rb":\s*([^\r\n]+)",header)==[value.encode()],"SEC header "+field)
    documents=[ET.fromstring(m[1]) for m in re.finditer(rb"<XML>\s*(.*?)</XML>",raw,re.I|re.S)]
    require(len(documents)==2 and [local(x.tag) for x in documents]==["edgarSubmission","proxyVoteTable"],"unexpected document scope")
    cover,table=documents
    for field,value in {"submissionType":state["form"],"registrantType":"IM","liveTestFlag":"LIVE",
                        "cik":state["cik"],"yearOrQuarter":"YEAR","reportCalendarYear":filing["report_period"][:4],
                        "reportType":REPORT,"confidentialTreatment":"N","otherIncludedManagersCount":"0"}.items():
        require(one(cover,field)==value,"cover "+field)
    require(datetime.strptime(one(cover,"periodOfReport"),"%m/%d/%Y").date().isoformat()==filing["report_period"],"cover period")
    require(not tags(cover,"seriesId") and not tags(cover,"classId"),"unexpected series/class declaration")
    scopes={"accession":accession,"cik":state["cik"],"period":filing["report_period"],"form":state["form"],
            "report_type":REPORT,"manager_file_number":one(cover,"fileNumber"),
            "reporting_person":one(cover,"reportingPerson"),"other_included_managers":0,
            "is_amendment":optional(cover,"isAmendment"),"amendment_no":optional(cover,"amendmentNo"),
            "amendment_type":optional(cover,"amendmentType"),"source_raw_sha256":state["sha256"],
            "source_asset_sha256":state["release_asset_sha256"],"source_url":state["source"],
            "filing_date":state["filing_date"]}
    ballots=[n for n in table.iter() if local(n.tag)=="proxyTable"]
    require(len(ballots)==filing["proposal_count"] and bool(ballots),"source proposal count")
    return scopes, ballots

def future_review_scope(scopes):
    """Narrowly separate current single manager original from older restatements.
    An absent/unknown scope, same-cycle revision, manager identity change, or
    added roster entry requires hold. No implicit full filing coverage approval.
    """
    require(len(scopes)>=2,"missing cross-cycle roster")
    require(len({s["accession"] for s in scopes})==len(scopes),"duplicate accession")
    require(len({(s["cik"],s["manager_file_number"],s["reporting_person"]) for s in scopes})==1,"manager identity conflict")
    require(all(s["report_type"]==REPORT and s["other_included_managers"]==0 for s in scopes),"unsupported report/manager scope")
    current=[s for s in scopes if s["period"]==CURRENT]
    require(len(current)==1,"missing/multiple current cycle filings")
    x=current[0]
    require(x["form"]=="N-PX" and x["is_amendment"] in (None,"N") and x["amendment_no"] is None and x["amendment_type"] is None,"current is not unamended original")
    old=[s for s in scopes if s is not x]
    require(len({s["period"] for s in old})==len(old),"overlapping historical restatements")
    for s in old:
        d=date.fromisoformat(s["period"])
        require(d.month==6 and d.day==30 and s["period"]<CURRENT and s["form"]=="N-PX/A"
                and s["is_amendment"]=="Y" and s["amendment_type"]=="RESTATEMENT"
                and re.fullmatch("[1-9][0-9]*",s["amendment_no"] or ""),"historical scope not proven separate")
    return x["accession"]

def match_roster(expected, *observed):
    e=list(expected)
    require(len(e)==len(set(e)) and bool(e),"duplicate or empty expected roster")
    for o in observed:
        v=list(o)
        require(len(v)==len(set(v)) and set(v)==set(e),"complete CIK roster mismatch")

def compare_ballots(db, scopes, ballots):
    a=scopes["accession"]
    end=date.fromisoformat(scopes["period"])
    start=date(end.year-1,7,1)
    symbols=Counter()
    for ordinal,node in enumerate(ballots,1):
        p=direct(node)
        require(not tags(node,"voteSeries") and not tags(node,"voteManager"),"unexpected ballot scope")
        dt=datetime.strptime(p["meetingDate"],"%m/%d/%Y").date()
        require(start<=dt<=end,"meeting outside stated reporting cycle")
        r=db.execute("SELECT raw_fields,meeting_date,issuer_name,cusip,isin,figi,description,shares_voted,shares_loaned FROM proposals WHERE accession=? AND ordinal=?",(a,ordinal)).fetchall()
        require(len(r)==1,"missing/nonunique SQL ordinal")
        raw,mt,issuer,cusip,isin,figi,desc,voted,loaned=r[0]
        require(json.loads(raw)==p and (mt,issuer,cusip,isin,figi,desc)==(dt.isoformat(),p["issuerName"],p.get("cusip"),p.get("isin"),p.get("figi"),p["voteDescription"]),"proposal raw field mismatch")
        require(Decimal(voted)==Decimal(p["sharesVoted"]) and Decimal(loaned)==Decimal(p["sharesOnLoan"]),"proposal quantity mismatch")
        splits=[direct(n) for n in node.iter() if local(n.tag)=="voteRecord"]
        sql=db.execute("SELECT split_ordinal,raw_fields,how_voted,shares_voted,management_alignment FROM vote_splits WHERE accession=? AND ordinal=? ORDER BY split_ordinal",(a,ordinal)).fetchall()
        require(len(sql)==len(splits)==1,"unsupported split scope")
        total=Decimal(0)
        for i,(si,sr,how,amt,alignment) in enumerate(sql,1):
            s=splits[i-1]
            require(si==i and json.loads(sr)==s and how==(s["howVoted"].upper() or None) and Decimal(amt)==Decimal(s["sharesVoted"]) and alignment==((s.get("managementRecommendation") or "").upper() or None),"split field mismatch")
            total+=Decimal(amt)
        require(total==Decimal(voted),"numeric share conflict")
        cats=[r[0] for r in db.execute("SELECT category FROM proposal_categories WHERE accession=? AND ordinal=? ORDER BY category",(a,ordinal))]
        require(cats==sorted(set(tags(node,"categoryType"))),"category mismatch")
        if cusip in ("67066G104","49271V100"):symbols[cusip]+=1
    return dict(symbols)

def verify_shard(root,pin):
    n=pin["partition"];m=root/f"p{n:02d}.json";z=root/f"p{n:02d}.sqlite.gz";p=root/f"p{n:02d}.sqlite"
    for f,k in ((m,"raw_manifest_sha256"),(z,"raw_gzip_sha256"),(p,"raw_database_sha256")):
        require(digest(f)==pin[k],"retained partition digest mismatch "+str(f))
    mf=json.loads(m.read_bytes())
    require(mf["partition"]==n and mf["baseline_sha256"]==BASELINE and mf["source_commit"]==pin["source_commit"]
            and mf["archive_commit"]==pin["archive_commit"] and mf["database_sha256"]==pin["raw_database_sha256"]
            and mf["gzip_sha256"]==pin["raw_gzip_sha256"] and mf["gzip_bytes"]==z.stat().st_size
            and all(v==0 for v in mf["baseline_preserved"].values()),"partition manifest mismatch/protected baseline scope")
    # Independently bind actual decompression bytes, not merely a second file.
    with gzip.open(z,"rb") as f:
        require(hashlib.file_digest(f,"sha256").hexdigest()==digest(p),"decompression mismatch")
    with closing(ro(p)) as db:
        require(db.execute("PRAGMA quick_check").fetchall()==[("ok",)],"SQLite quick_check")
        require(not db.execute("PRAGMA foreign_key_check").fetchall(),"SQLite FK")
        actual={t:db.execute("SELECT count(*) FROM "+t).fetchone()[0] for t in pin["raw_counts"]}
        require(actual==pin["raw_counts"]=={t:mf[t] for t in actual},"partition counts mismatch")
        require(not db.execute("SELECT accession FROM archive_inventory WHERE CAST(filer_cik AS INTEGER)%64 != ?",(n,)).fetchone(),"partition CIK routing")
    return {"partition":n,"manifest_sha256":digest(m),"gzip_sha256":digest(z),"database_sha256":digest(p),
            "manifest_bytes":m.stat().st_size,"gzip_bytes":z.stat().st_size,"database_bytes":p.stat().st_size,"counts":actual,
            "baseline_preserved":mf["baseline_preserved"],"quick_check":"ok","foreign_key_violations":0}

def main(root, archive, ledger_file, strict_db, prior_pin_file, assets_root):
    require(digest(prior_pin_file)=="2da712d5dc81079a01cc5e444602b89ad3f8996623ebfe399e0e848ac2105daa","review input pins changed")
    require(digest(strict_db)=="5061021a9b50df1d45b5499cbe17433f0526e22a5354959cf2ff877e58279747","strict replay digest")
    require(digest(ledger_file)=="567612b9c9631405c2743431f6d16c04d7db617ab307e45349ca3856b4c49f27","ledger digest")
    pins=json.loads(prior_pin_file.read_bytes());v=pins["v2"]
    require(v["release_tag"]=="npx-partition-candidate-52145596191-1" and v["baseline_exact_rows"]["filings"]==107 and v["baseline_exact_rows"]["proposals"]==619817 and v["baseline_exact_rows"]["vote_splits"]==660390 and v["baseline_exact_rows"]["ingestion_errors"]==3,"prior receipt identity")
    require(digest(archive)=="86f8e6b64331eeeb01750b7cb9211797fb611ab23af56bd1dc2b4e952a503f61","archive snapshot changed; fresh census required")
    compare=pins["archive_compare"]
    require(compare["base_commit"]["sha"]=="2c18727043947ab8f691fe74928a35b9514a97f7" and compare["head"]=="fac5ffac5025a21bdac083eea3f9167921eb4c89" and compare["status"]=="ahead"
            and {f["filename"] for f in compare["files"]}=={"CapitalSignal/EXECUTIVE_PROJECT_REGISTRY.md","CapitalSignal/project-registry.json","CapitalSignal/workerdashboard/index.html","private-dashboard/dashboard-template.mjs"},"archive compare not frozen")
    allstate=json.loads(gzip.decompress(archive.read_bytes()))
    state={k:r for k,r in allstate.items() if r["form"] in {"N-PX","N-PX/A"} and r["filing_date"].startswith("2026-")}
    ledger=json.loads(ledger_file.read_bytes())
    require(len(state)==12280 and len(ledger)==12306 and len({r["accession"] for r in ledger})==12306,"known source denominator changed")
    priorciks={g["cik"] for q in pins["queue_groups"] for g in q["groups"]}
    require(len(priorciks)==18,"prior review roster")
    targets={"0001606477":13,"0000902584":56}
    require(not {"cik:"+x for x in targets}&priorciks and "0001903883" not in targets,"prior scope overlap")
    tars={p.name:p for p in assets_root.glob("**/*.tar")};tar_digests={}
    out=[];shards=[]
    with closing(ro(strict_db)) as strict:
        for cik,n in targets.items():
            pin=next(p for p in v["partitions"] if p["partition"]==n)
            shards.append(verify_shard(root,pin))
            with closing(ro(root/f"p{n:02d}.sqlite")) as db:
                expected=[r for r in ledger if r["reporting_investor_id"]=="cik:"+cik]
                ids=sorted(r["accession"] for r in expected)
                match_roster(ids,[k for k,r in state.items() if r["cik"]==cik],
                            [r[0] for r in db.execute("SELECT accession FROM archive_inventory WHERE filer_cik=?",(cik,))],
                            [r[0] for r in strict.execute("SELECT accession FROM archive_inventory WHERE filer_cik=?",(cik,))])
                require(all(r["disposition"]=="amendment_review" and r["annual_proposals"]==0 and r["source_error"] is None for r in expected),"unexpected prior disposition")
                counts={};hashes={}
                for t in TABLES+VIEWS:
                    a=rows(db,t,ids);b=rows(strict,t,ids)
                    require(a==b,"actual checkpoint versus strict replay mismatch "+t)
                    counts[t]=len(a[1]);hashes[t]=rowhash(a)
                require(counts["annual_votes"]==counts["ingestion_errors"]==counts["vote_eligibility"]==counts["proposal_managers"]==counts["proposal_series"]==0,"annual/identity unexpected")
                source=[]
                for r in expected:
                    k=r["accession"];x=state[k]
                    require((x["sha256"],x["source"],x["form"],x["filing_date"],x["status"])==(r["source_raw_sha256"],r["source_url"],r["form"],r["filing_date"],"archived"),"ledger source mismatch")
                    p=tars[x["release_asset_url"].rsplit("/",1)[-1]]
                    if p not in tar_digests:tar_digests[p]=digest(p)
                    require(tar_digests[p]==x["release_asset_sha256"],"archive tar digest")
                    with tarfile.open(p) as tf:raw=gzip.decompress(tf.extractfile(x["raw_file"]).read())
                    f={"report_period":r["report_period"],"raw_sha256":r["source_raw_sha256"],"proposal_count":r["as_filed_proposals"]}
                    scope,ballots=source_scope(raw,k,x,f)
                    scope["issuer_witnesses"]=compare_ballots(db,scope,ballots)
                    scope["proposals"]=len(ballots)
                    scope["metrics"]={s:c for s,c in db.execute("SELECT status,count(*) FROM proposal_vote_metrics WHERE accession=? GROUP BY status",(k,))}
                    scope["distinct_as_filed_security_ids"]=db.execute("SELECT count(distinct security_id) FROM proposals WHERE accession=?",(k,)).fetchone()[0]
                    scope["canonical_admission"]=False
                    source.append(scope)
                current=future_review_scope(source)
                for s in source:s["disposition"]="current_review_only" if s["accession"]==current else "prior_cycle_hold"
                out.append({"cik":"cik:"+cik,"mode":MODE,"partition":n,"complete_roster":ids,"current_original":current,
                            "counts":counts,"table_view_hashes":hashes,"source":source,"annual_admissions":0})
    require(len(out)==2 and sum(g["counts"]["proposals"] for g in out)==514,"scope changed")
    return {"scope":"Raw source + immutable released SQLite manager cross-cycle review only; no admission",
            "release_tag":v["release_tag"],"baseline":v["baseline_exact_rows"],"main":compare["head"],
            "archive_sha256":digest(archive),"archive_bytes":archive.stat().st_size,"calendar_shared":len(state),"calendar_known_union":12310,
            "shards":shards,"strict_source_replay_sha256":digest(strict_db),"prior_queue_git_blobs":[q["git"] for q in pins["queue_groups"]],
            "groups":out,"current_review_rows":sum(s["proposals"] for g in out for s in g["source"] if s["disposition"]=="current_review_only"),
            "prior_cycle_held_rows":sum(s["proposals"] for g in out for s in g["source"] if s["disposition"]=="prior_cycle_hold"),
            "eligible_share_denominator":None,"canonical_admission":False,"annual_rows_added":0}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("root","archive","ledger_file","strict_db","prior_pin_file","assets_root","output"):
        p.add_argument("--"+name.replace("_","-"),type=Path,required=True)
    args=vars(p.parse_args());output=args.pop("output")
    result=main(**args)
    with output.open("x") as f:json.dump(result,f,indent=2);f.write("\n")
    print("verified",result["current_review_rows"],result["prior_cycle_held_rows"],"annual addition",result["annual_rows_added"])
