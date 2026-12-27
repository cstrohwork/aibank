"""Offline FCA retained factual-stage audit. No source acquisition, DB or row output.

Run with exact #158 R60 source inventory JSON, directory of 37 existing
GitHub artifact ZIPs named by ID, and output aggregate receipt.
Raw HTML was not redistributed; this proves preserved factual-stage integrity,
not an independent reparse of FCA raw HTML or legal identity.
"""
import argparse
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import zipfile

INVENTORY_SHA = "be46e23aeba530d75c2881a093c6fd086aa15d1a"
FIRST = (17682190386, "d33054aa1e0899f13f9b771b872cd873e8fdff3b5f938856f325663f20e08f1d", 6)
NULLS = ("portfolio_as_of_date", "original_public_filing_date",
         "latest_position_specific_amendment_date", "trade_date", "shares",
         "market_value", "native_currency", "ownership_denominator_shares",
         "reported_share_class", "ultimate_parent_id")
DATES = ("threshold_crossing_date", "issuer_notified_date", "source_document_publication_date")
RIGHTS = ("direct_voting_rights", "indirect_voting_rights", "attached_voting_rights",
          "instrument_b1_rights", "instrument_b2_rights", "total_voting_rights")
PCTS = ("direct_voting_pct", "indirect_voting_pct", "attached_voting_pct",
        "instrument_b1_pct", "instrument_b2_pct", "total_voting_pct",
        "section7_attached_pct", "section7_instrument_pct")

def digest(b):
    return sha256(b).hexdigest()

def require(ok, label):
    if not ok:
        raise ValueError(label)

def valid_isin(s):
    if len(s) != 12 or not s.isalnum() or not s.isascii():
        return False
    expanded = ''.join(str(ord(c)-55) if c.isalpha() else c for c in s)
    return sum(sum(map(int, str(int(c)*(1+i%2)))) for i,c in enumerate(reversed(expanded))) % 10 == 0

def audit(pins, root):
    stats = Counter()
    entries = []
    event = defaultdict(list)
    pub = defaultdict(list)
    pair = defaultdict(list)
    reasons = Counter()
    all_record_ids, position_ids, raw_hashes, document_ids = set(), set(), set(), set()
    bundle_pins = []
    for aid, pin, expected in pins:
        f = root / f"{aid}.zip"
        require(digest(f.read_bytes()) == pin, "outer archive pin")
        with zipfile.ZipFile(f) as z:
            require(z.testzip() is None, "archive CRC")
            names = z.namelist()
            require(len(names)==len(set(names)), "duplicate archive path")
            r = json.loads(z.read("receipt.json"))
            require(r["source_position_rows"] == r["quarantine_rows"] == len(r["staged"]) == expected,
                    "bounded denominator")
            require(r["canonical_eligible_rows"] == 0 and not r["canonical_merge_performed"]
                    and not r["raw_payload_redistributed"] and r["market_denominator"] is None,
                    "scope gate")
            seen = {"receipt.json"}
            for b in r["staged"]:
                path = "staged/" + b["manifest_path"]
                prefix = path.rsplit("/",1)[0]+"/"
                mb = z.read(path)
                require(digest(mb)==b["manifest_sha256"], "manifest digest")
                m = json.loads(mb)
                require(m["counts"]==b["counts"]==dict(entities=1,positions=1,quarantined=1,
                        securities=1,source_documents=1), "manifest count")
                require(not m["canonical_merge_performed"] and m["handoff_owner"]=="issue-75-centralized-ownership",
                        "manifest owner")
                require(set(m["files"]) == {"source.json","positions.jsonl","entities.jsonl",
                        "securities.jsonl","quarantine.jsonl","source_documents.jsonl"}, "payload set")
                seen.add(path)
                payload = {}
                for name,meta in m["files"].items():
                    data = z.read(prefix+name)
                    require(len(data)==meta["bytes"] and digest(data)==meta["sha256"], "payload pin")
                    if meta["rows"] is not None:
                        require(len(data.splitlines())==meta["rows"]==1,"payload row count")
                    payload[name] = json.loads(data)
                    seen.add(prefix+name)
                    stats["payload_checks"] += 1
                s,p,d,e,k,q = (payload[x] for x in ("source.json","positions.jsonl","source_documents.jsonl",
                                                    "entities.jsonl","securities.jsonl","quarantine.jsonl"))
                sid, pid, rid = d["source_document_id"],p["position_id"],s["record_id"]
                raw = s["source_html_sha256"]
                require(rid==b["record_id"]==d["source_record_id"], "record key")
                require(raw==b["raw_source_sha256"]==d["raw_source_sha256"], "raw pointer")
                require(m["source_sha256"]==b["source_payload_sha256"]==d["source_sha256"]==
                        m["files"]["source.json"]["sha256"]==prefix.split("/")[-2],"factual extract hash")
                require(rid not in all_record_ids and pid not in position_ids and sid not in document_ids,
                        "duplicate source or ordinal")
                all_record_ids.add(rid); position_ids.add(pid); document_ids.add(sid); raw_hashes.add(raw)
                require(all(x["source_document_id"]==sid for x in (p,e,k,q)) and q["position_id"]==pid,
                        "relational document keys")
                require(p["holder_observation_id"]==e["entity_observation_id"] and
                        p["reported_holder_name"]==e["reported_name"]==s["reported_notifier_name"],"holder key")
                isin=s["reported_isin"]
                require(isin==p["reported_isin"]==k["reported_isin"] and
                        p["security_id"]==k["security_id"]==q["security_id"]=="isin:"+isin,
                        "reported ISIN")
                stats["valid_reported_isin"]+=valid_isin(isin)
                require(p["reported_issuer_name"]==k["reported_issuer_name"]==s["reported_issuer_name"],"issuer")
                require(e["canonical_entity_id"] is None and e["ultimate_parent_id"] is None and
                        k["canonical_security_id"] is None, "identity hold")
                require(all(x in p and p[x] is None for x in NULLS), "unknown field promotion")
                require(all(s[x] is None and d[x] is None for x in NULLS[:3]),"document date promotion")
                require(q["disposition"]=="withhold_from_canonical_aggregation" and
                        q["reasons"]==s["quarantine_reasons"] and
                        p["aggregation_eligibility"].startswith("withheld"), "quarantine")
                reasons.update(q["reasons"])
                for field in (*DATES,*RIGHTS,*PCTS,"rights_component_minus_total",
                              "instrument_pct_component_minus_section7",
                              "section7_attached_plus_instrument_minus_total_pct"):
                    require(p[field]==s[field],"source literal mismatch: "+field)
                    stats["position_fact_checks"] += 1
                for field in DATES:
                    require(d[field]==s[field],"date mismatch")
                crossing, notified, publication = (date.fromisoformat(s[x]) for x in DATES)
                require(p["effective_date_basis"]=="reported_threshold_crossing_not_trade" and
                        p["effective_or_transaction_date"]==s["threshold_crossing_date"],"legacy event alias")
                stats["legacy_event_alias_requires_typed_projection"]+=1
                stats["chronology_exception"] += not crossing<=notified<=publication
                stats["publication_after_crossing"]+=publication>crossing
                stats["publication_after_notification"]+=publication>notified
                stats["missing_explicit_source_vintage_available_from"]+=p.get("source_vintage_available_from") is None
                require(p.get("source_vintage_available_from")==d.get("source_vintage_available_from"),
                        "availability mismatch")
                censored = p.get("current_censor_status")
                if censored:
                    require(p["total_voting_pct"] is None and p["total_voting_rights"] is None,
                            "censored current value promotion")
                    require(all(p[x] is None for x in censored),"censored component promotion")
                    stats["censored"]+=1
                    stats["censored_components"]+=len(censored)
                    for field in ("previous_notification_date","previous_notification_attached_pct",
                                  "previous_notification_instrument_pct","previous_notification_total_pct",
                                  "previous_notification_total_rights","current_censor_status","current_blank_fields"):
                        require(p[field]==s[field],"censored lineage literal")
                else:
                    require(p["total_voting_pct"] is not None and p["total_voting_rights"] is not None,
                            "numeric total absent")
                    stats["numeric"]+=1
                    pct = [p[x] for x in ("section7_attached_pct","section7_instrument_pct","total_voting_pct")]
                    if all(x is not None for x in pct):
                        stats["percentage_complete"]+=1
                        stats["percentage_nonzero_residual"]+=Decimal(pct[0])+Decimal(pct[1])!=Decimal(pct[2])
                    rr=[p[x] for x in ("attached_voting_rights","instrument_b1_rights","instrument_b2_rights","total_voting_rights")]
                    if all(x is not None for x in rr):
                        stats["rights_complete"]+=1
                        stats["rights_nonzero_residual"]+=sum(map(Decimal,rr[:3]))!=Decimal(rr[3])
                    else:
                        stats["rights_incomplete_not_zero"]+=1
                # Independently classify exact literal event groups; no legal identity,
                # no latest-wins, no amendment/trade inference, never sum.
                key=(s["reported_notifier_name"],isin)
                vector=tuple(str(p.get(x)) for x in (*RIGHTS,*PCTS))
                event[key+(crossing.isoformat(),)].append(vector)
                pub[key+(publication.isoformat(),)].append(crossing.isoformat())
                pair[key].append(crossing.isoformat())
                entries.append((rid,pid,sid,raw,b["manifest_sha256"]))
                stats["stage_rows"]+=1
            require(set(names)==seen,"unaccounted archive member")
            bundle_pins.append((aid,pin,expected))
    require(stats["stage_rows"]==213 and stats["numeric"]==198 and stats["censored"]==15,"R59 corrected denominator")
    return dict(schema="fca_retained_stage_release_gate_r77_v1",scope="redacted factual artifact QA only; raw HTML unavailable; no new source request, canonical admission, commercial rights, or production readback",
        artifacts=len(bundle_pins),archive_pins=bundle_pins,stat_counts=dict(stats),unique_record_ids=len(all_record_ids),
        distinct_raw_hash_pointers=len(raw_hashes),distinct_literal_notifier_isin_pairs=len(pair),
        repeated_literal_notifier_isin_pairs=sum(len(v)>1 for v in pair.values()),
        repeated_literal_notifier_isin_pair_rows=sum(len(v) for v in pair.values() if len(v)>1),
        repeated_same_crossing_groups=sum(len(v)>1 for v in event.values()),
        repeated_same_crossing_rows=sum(len(v) for v in event.values() if len(v)>1),
        competing_same_crossing_vectors=sum(len(set(v))>1 for v in event.values()),
        same_publication_multiple_crossings_groups=sum(len(set(v))>1 for v in pub.values()),
        quarantine_reasons=dict(sorted(reasons.items())),row_pointer_digest=digest(json.dumps(sorted(entries),separators=(",",":")).encode()),
        selected_total=220,legacy_non_stage_verified=1,unresolved=6,canonical_admitted=0,source_requests=0,
        next_gate="#75 typed event-only projection: do not expose legacy effective_or_transaction_date as trade; preserve distinct crossing, issuer notification and document publication, censor status, all holds; #53 resolve exact identity/class; #21 rights scope review")

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("inventory",type=Path); ap.add_argument("artifact_directory",type=Path); ap.add_argument("output",type=Path)
    a=ap.parse_args(); data=a.inventory.read_bytes()
    git_hash=__import__("hashlib").sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()
    require(git_hash==INVENTORY_SHA,"source inventory blob pin")
    inv=json.loads(data)
    row=next(x for x in inv["sources"] if x["source_id"]=="gb_fca_tr1")
    pins=[FIRST]+[(x["artifact_id"],x["artifact_sha256"],x["source_position_rows"]) for x in row["batch_receipts"]]
    result=audit(pins,a.artifact_directory)
    a.output.write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
    print(json.dumps({k:v for k,v in result.items() if k!="archive_pins"},sort_keys=True))
if __name__=="__main__":
    main()
