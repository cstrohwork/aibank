#!/usr/bin/env python3
"""Private witness handoff for the exact 05:00 UTC retained archive delta.

Reuses the previously reviewed immutable checkpoint implementation. Does not
write to a canonical store, infer a transaction date, or perform any retrieval.
"""
import argparse
from collections import defaultdict
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import re
from unittest.mock import patch

import prepare_ownership_retained_checkpoint_2217 as prior
from prepare_ownership_march_raw_witness import cusip_valid, isin_valid

SOURCE = "b849893865a5c65f31a80a29553f1c96555e1617"
ROOT = "6f4c14e7ed02c9d87f453e92cc85553b05851c73"
OLD = ("b31ec0db8e516b0d0b146f8f8467cb6f5a44c1a0",
       "3127851c79b373f4ec27d6975b020292fb02c73b71385b5875815210c00e9cec")
NEW = ("d85732a18a3885072e98ec6e712a673345d91cc9",
       "2a61c7de84d51672b2796a448244799a3ff1d267840392b0734f47c9b08fc7f0")
SHARD = "8a670ae6a8a18e22cfdfa72f9e3f4ab3948df4d72c7dc839b9745388312a766a"
DELTA = "aa6aa2936702e9c9982b4ea4750d3cde690001970980405e1f80e4340ef7d458"
COUNT = 67
DEP_PINS = {
    "prepare_ownership_retained_checkpoint_2217.py": "02d91b42f63010e530a93c7b4c63acf267a1bdfe18a911d89bab9f51a5aea4e3",
    "prepare_ownership_march_raw_witness.py": "011008749784cb56b5491b001283cfc2ccec6275cb14b72a6c0581dc55ed1680",
    "prepare_ownership_march_disposition_handoff.py": "c822b7d12dfdea64ac49a62f8054ffdc885f90feaa03477e9cf1e331e1678572",
}
ALIAS_HOLD = "same_filing_cross_namespace_literal_overlap"
_originals = prior.originals
_prior_holds = prior.apply_holds

def select(before, after):
    old = {a for a,r in before.items() if r["status"] == "archived"}
    new = {a for a,r in after.items() if r["status"] == "archived"}
    prior.need(old <= new and (len(old),len(new)) == (191133,191200), "archive_monotonicity")
    delta = {a:after[a] for a in new-old}
    prior.need(len(delta)==COUNT and prior.key_pin(delta)==DELTA, "exact_new_cohort")
    for a,r in delta.items():
        prior.need(r["accession"]==a and r["form"]=="NPORT-P" and
                   r["release_asset_sha256"]==SHARD and
                   r["normalized_files"]==[f"history/normalized/funds/{a}.json.gz"],
                   "exact_new_original")
    return delta,delta

def check_header_filer(raw, cik):
    # Require exactly one scoped FILER block and CIK. Accession prefix and
    # other header/series roles are not a substitute for the actual filer.
    h=raw.split(b"<DOCUMENT>",1)[0]
    blocks=re.split(rb"^FILER:[ \t]*\r?$", h, flags=re.M)
    prior.need(len(blocks)==2,"header_filer_scope")
    # FILER is the last section in these 67 originals; reject unexpected
    # additional CIKs rather than select an arbitrary match.
    values=re.findall(rb"^[ \t]*CENTRAL INDEX KEY:[ \t]*(\d+)",blocks[1],re.M)
    prior.need(values==[cik.encode("ascii")],"header_filer_cik")

def checked_originals(raw, r):
    check_header_filer(raw,r["cik"])
    meta,nodes=_originals(raw,r)
    prior.need(meta["family"]=="fund" and meta["portfolio_date"]=="2026-03-31","exact_portfolio")
    return meta,nodes

def literal_aliases(row):
    # Only valid, non-placeholder direct literals. No derived CUSIP embedded
    # in an ISIN, names, derivative-underlying identifiers or economic join.
    result=set()
    c=row.get("cusip_reported") or ""
    if cusip_valid(c): result.add("cusip:"+c)
    for i in row.get("all_reported_isins",[]):
        if isin_valid(i): result.add("isin:"+i)
    return result

def alias_groups(rows):
    # Connected components only within ONE actual source filing. A shared
    # reported literal is sufficient to conservatively HOLD, never to merge.
    parents={r["ordinal"]:r["ordinal"] for r in rows}
    by_ordinal={r["ordinal"]:r for r in rows}
    prior.need(len(parents)==len(rows),"duplicate_ordinal")
    def find(k):
        while parents[k]!=k:
            parents[k]=parents[parents[k]]
            k=parents[k]
        return k
    seen={}
    for r in rows:
        o=r["ordinal"]
        for ident in sorted(literal_aliases(r)):
            if ident in seen:
                x,y=find(o),find(seen[ident])
                parents[max(x,y)]=min(x,y)
            else: seen[ident]=o
    groups=defaultdict(list)
    for o in sorted(parents): groups[find(o)].append(by_ordinal[o])
    # Existing selected-ID repeat holds remain intact. Add only components
    # not representable as a single selected source key.
    return [g for g in groups.values() if len(g)>1 and
            len({r.get("security_id_candidate") for r in g})>1]

def scoped_holds(rows,family,scope,portfolio):
    whole,groups=_prior_holds(rows,family,scope,portfolio)
    for rr in alias_groups(rows):
        for row in rr:
            row["holds"]=sorted(set(row["holds"])|{ALIAS_HOLD})
            row["disposition"]="held"
        groups.append({"security_id_candidate":None,
                       "ordinals":[r["ordinal"] for r in rr],
                       "typed_literal_ids":sorted(set().union(*(literal_aliases(r) for r in rr))),
                       "selected_keys":sorted({r.get("security_id_candidate") or "" for r in rr}),
                       "resolution":"held_cross_namespace_not_economic_duplicate_proof"})
    return whole,groups

@contextmanager
def exact_context():
    for name,expected in DEP_PINS.items():
        p=Path(__file__).with_name(name)
        prior.need(hashlib.sha256(p.read_bytes()).hexdigest()==expected,"dependency_pin")
    with patch.multiple(prior, SOURCE=SOURCE, ROOT=ROOT, OLD=OLD, NEW=NEW,
                        SHARD=SHARD, DELTA=DELTA, COHORT=DELTA, select=select,
                        originals=checked_originals, apply_holds=scoped_holds):
        yield

def prepare(inp,out):
    with exact_context():
        return prior.prepare(inp,out)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("input",type=Path)
    p.add_argument("output",type=Path)
    args=p.parse_args()
    print(json.dumps(prepare(args.input,args.output),indent=2,sort_keys=True))
