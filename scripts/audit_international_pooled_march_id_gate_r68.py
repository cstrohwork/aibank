#!/usr/bin/env python3
"""Independent noncanonical check: pooled retained NPORT source identifier literals.

Use only owner-private already retained disposition artifacts. Never publish
literal identifiers/positions, query external sources, or write a database.
A cross-observation mismatch is a review gate, not a finding of legal identity.
"""
import argparse
from collections import Counter, defaultdict
from decimal import Decimal
import gzip
import hashlib
import json
from pathlib import Path
import re
from zipfile import ZipFile

PINS = (
    "6ea460105208720a632d9f0b3f27049a9b9725ddbfe7a47077a61bec682fb1c3",
    "2cc63e73e4df57446d7cb5397c67dbc75d2e48de34ee920d2a62346439ff13d5",
)
ISSUERS = {"NVDA":"67066G104","KDP":"49271V100","AAPL":"037833100","SPGI":"78409V104"}
PORTFOLIO = "2026-03-31"


def hashstream(f):
    digest = hashlib.sha256()
    n = 0
    for block in iter(lambda:f.read(1024*1024), b""):
        n += len(block)
        digest.update(block)
    return digest.hexdigest(), n


def digest_items(items):
    return hashlib.sha256(("\n".join(sorted(items))+"\n").encode()).hexdigest()


def valid_cusip(s):
    if not isinstance(s,str) or s=="000000000" or not re.fullmatch(r"[A-Z0-9*@#]{8}[0-9]",s):
        return False
    def digit(c):
        return ord(c)-55 if c.isalpha() else {"*":36,"@":37,"#":38}.get(c,int(c) if c.isdigit() else 0)
    n = 0
    for i,c in enumerate(s[:8]):
        x = digit(c)*(2 if i%2 else 1)
        n += x//10+x%10
    return (n+int(s[8]))%10==0


def valid_isin(s):
    if not isinstance(s,str) or not re.fullmatch(r"[A-Z]{2}[A-Z0-9]{9}[0-9]",s):
        return False
    digits = "".join(str(ord(x)-55) if x.isalpha() else x for x in s)
    return sum((int(c)*2)//10+(int(c)*2)%10 if i%2 else int(c)
               for i,c in enumerate(reversed(digits)))%10==0


def records(z,name):
    with z.open(name) as outer, gzip.GzipFile(fileobj=outer) as f:
        for line in f:
            yield json.loads(line)


def verify_zip(p,index):
    with p.open("rb") as f:
        sha,n=hashstream(f)
    assert sha==PINS[index], "outer retained package pin mismatch"
    z=ZipFile(p)
    assert z.testzip() is None
    assert len(z.namelist())==len(set(z.namelist()))
    manifest=json.loads(z.read("PACKAGE-MANIFEST.json"))
    assert set(z.namelist())==set(manifest)|{"PACKAGE-MANIFEST.json"}
    for name,pin in manifest.items():
        with z.open(name) as f:
            actual,sz=hashstream(f)
        assert actual==pin["sha256"] and sz==pin["bytes"],"retained member mismatch"
    return z,{"sha256":sha,"bytes":n,"members_checked":len(manifest),"crc_verified":True}


def collect(p,index):
    z,proof=verify_zip(p,index)
    with z:
        filings={f["accession"]:f for f in records(z,"stage/filings.jsonl.gz")}
        expected={a:f for a,f in filings.items() if f["family"]=="fund" and f["form"]=="NPORT-P" and f["portfolio_date"]==PORTFOLIO}
        paths=sorted(n for n in z.namelist() if re.fullmatch(
            r"stage/march\d+-row-dispositions\.jsonl\.gz" if index==0 else r"stage/rows-\d+\.jsonl\.gz",n))
        seen=set(); held=set(); count=Counter(); source=Counter(); pair_rows=[]; source_ids=set()
        for path in paths:
            for r in records(z,path):
                acc=r["accession"]
                assert acc in filings
                if acc not in expected: continue
                key=(acc,r["ordinal"])
                assert key not in seen
                seen.add(key)
                f=expected[acc]
                assert r["source_sha256"]==f["source_sha256"]
                assert r["normalized_git_blob"]==f["normalized_git_blob"]
                assert r["portfolio_date"]==PORTFOLIO and r["family"]=="fund"
                assert r["canonical_eligible"] is False
                assert all(r[k] is None for k in ("trade_date","effective_date","first_public_disclosure","latest_position_specific_update"))
                count[acc]+=1
                disp=r["disposition"]
                assert disp in ("source_witness_candidate","held")
                is_held=disp=="held"
                reasons=r["transfer_reasons"] if index==0 else r["holds"]
                assert bool(reasons)==is_held
                if is_held: held.add(key)
                source["held" if is_held else "candidate"]+=1
                c=r.get("cusip_reported")
                literals={i for i in r.get("all_reported_isins",[]) if valid_isin(i)}
                if valid_isin(r.get("isin_reported")):
                    # No inferred ISIN accepted unless it is also in the literal list.
                    assert r["isin_reported"] in literals
                ec=(r["asset_category"]=="EC" and r["quantity_unit"]=="NS" and
                    Decimal(r["quantity"])>0 and Decimal(r["value_usd"])>=0)
                if ec: source["positive_equity_grain_held" if is_held else "positive_equity_grain_candidate"]+=1
                # A checksum-valid all-zero placeholder is not a security identifier.
                if c=="000000000":
                    source["zero_cusip_sentinel_rows"]+=1
                    if ec:
                        suffix="held" if is_held else "candidate"
                        source["zero_cusip_sentinel_positive_ec_ns_"+suffix]+=1
                        if any(i[:2] in ("US","CA") and i[2:11]!=c for i in literals):
                            source["zero_cusip_sentinel_apparent_us_ca_mismatch_"+suffix]+=1
                if not valid_cusip(c) or not literals: continue
                source["valid_pair_rows_all_grains"]+=1
                if ec: source["valid_pair_rows_positive_equity"]+=1
                for i in literals:
                    pair_rows.append((c,i,is_held,ec,index,key,r["source_sha256"],r["normalized_ordinal_sha256"]))
        hold_ledger={(r["accession"],r["ordinal"]) for r in records(z,"stage/held-ordinals.jsonl.gz") if r["accession"] in expected}
        assert hold_ledger == held
        assert set(expected)==set(count)
        for a,f in expected.items():
            assert count[a]==f.get("position_count",f.get("source_position_count"))
        proof.update({"filings":len(expected),"rows":len(seen),"held_ledger_rows":len(held),
                      "ordinal_count":sum(count.values()),"counts":dict(source)})
        assert (proof["filings"],proof["rows"],proof["held_ledger_rows"])==((618,182419,26473) if index==0 else (292,76637,10161))
        return proof,set(expected),pair_rows


def conflicting(rows):
    ci,ic=defaultdict(set),defaultdict(set)
    for c,i,*_ in rows:
        ci[c].add(i);ic[i].add(c)
    return {c for c,v in ci.items() if len(v)>1},{i for i,v in ic.items() if len(v)>1}


def report(rows):
    old=[r for r in rows if r[4]==0]
    new=[r for r in rows if r[4]==1]
    result={}
    for name,scope in (("all_literal_rows",rows),("positive_ec_ns_literal_rows", [r for r in rows if r[3]]),
                         ("unheld_positive_ec_ns_literal_rows",[r for r in rows if r[3] and not r[2]])):
        a=[r for r in scope if r[4]==0];b=[r for r in scope if r[4]==1]
        ca,ia=conflicting(a);cb,ib=conflicting(b);cp,ip=conflicting(scope)
        veto_ca=cp-ca;veto_ia=ip-ia
        affected=[r for r in scope if r[0] in cp or r[1] in ip]
        new_cross=[r for r in affected if r[4]==0 and (r[0] in veto_ca or r[1] in veto_ia)]
        count=lambda rr:len({r[5] for r in rr})
        candidates=[r for r in affected if r[3] and not r[2]]
        # Distinct literals across filings, including contradictions in held
        # rows, cannot certify an economic identity. This count is a review queue.
        strong=[r for r in scope if r[1][:2] in ("US","CA") and r[1][2:11]!=r[0]]
        result[name]={
            "distinct_literal_pairs":len({r[:2] for r in scope}),
            "source_rows":count(scope),"prior_cusip_multiple_isins":len(ca),
            "prior_isin_multiple_cusips":len(ia),"new_cusip_multiple_isins":len(cb),
            "new_isin_multiple_cusips":len(ib),"pooled_cusip_multiple_isins":len(cp),
            "pooled_isin_multiple_cusips":len(ip),
            "newly_ambiguous_prior_cusip_groups":len(veto_ca & {r[0] for r in a}),
            "newly_ambiguous_prior_isin_groups":len(veto_ia & {r[1] for r in a}),
            "pooled_ambiguous_source_rows":count(affected),
            "pooled_ambiguous_unheld_positive_ec_ns_rows":count(candidates),
            "prior_rows_in_newly_ambiguous_groups":count(new_cross),
            "prior_unheld_positive_ec_ns_rows_in_newly_ambiguous_groups":count([r for r in new_cross if r[3] and not r[2]]),
            "valid_US_CA_embedded_CUSIP_mismatch_source_rows":count(strong),
            "valid_US_CA_embedded_CUSIP_mismatch_unheld_positive_ec_ns_rows":count([r for r in strong if r[3] and not r[2]]),
            "ambiguous_exact_source_pointer_digest":digest_items({f"{r[5][0]}|{r[5][1]}|{r[6]}|{r[7]}|{r[0]}|{r[1]}" for r in affected}),
            "smoke":{sym:{"literal_rows":count([r for r in scope if r[0]==cusip]),
                          "cusip_maps_multiple_valid_isins":cusip in cp,
                          "any_related_isin_maps_multiple_valid_cusips":any(r[0]==cusip and r[1] in ip for r in scope)}
                    for sym,cusip in ISSUERS.items()},
        }
    return result


def self_check():
    assert all(valid_cusip(x) for x in ISSUERS.values())
    assert not valid_cusip("000000000")
    assert all(valid_isin(x) for x in ("US0378331005","US67066G1040","US49271V1008","US78409V1044"))
    assert not valid_cusip("037833101") and not valid_isin("US0378331000") and not valid_isin(None)
    assert conflicting([("c","i"),("c","j"),("d","i")])==({"c"},{"i"})


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("prior",type=Path);ap.add_argument("increment",type=Path)
    ap.add_argument("output",type=Path);a=ap.parse_args()
    self_check()
    p,pa,pr=collect(a.prior,0);n,na,nr=collect(a.increment,1)
    assert not pa&na
    result={"schema":"international_pooled_march_identifier_gate_r68_v2","portfolio_date":PORTFOLIO,
            "artifact_proofs":[p,n],"distinct_march_originals":len(pa|na),"distinct_march_ordinals":p["rows"]+n["rows"],
            "held_ordinals":p["held_ledger_rows"]+n["held_ledger_rows"],
            "source_only_narrow_witness_rows":p["counts"]["candidate"]+n["counts"]["candidate"],
            "identifier_review":report(pr+nr),"canonical_eligible":0,"canonical_writes":0,"upstream_gets":0,
            "scope":"Exact literals, source dispositions and checksum-addressed retained pointers only. All-zero CUSIP placeholders explicitly excluded from valid pair evidence, source literals and dispositions unchanged. A multi-mapping is review evidence, not a proven class or economic conflict. Held row can veto a corroboration, never grant it. No source identifiers, raw rows, economic positions, name-based legal identity, share/parent/beneficial or date inference exposed. Separate source dates, reported denomination/rate and USD valuation unchanged."}
    a.output.write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
    print(json.dumps(result,sort_keys=True))
if __name__=="__main__": main()
