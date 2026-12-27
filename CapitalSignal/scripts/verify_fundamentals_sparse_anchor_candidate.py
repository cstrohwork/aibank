#!/usr/bin/env python3
"""Run exact existing negative checks when the first issuer lacks FY anchors.

This changes only ordering in a temporary test fixture, never the original
artifact or metric, source, admission, or vintage gates.
"""
import argparse
import hashlib
import json
import tempfile
from pathlib import Path
import verify_fundamentals_normalized_batch as verifier

def fixture_order(doc):
    eligible=[cik for cik,issuer in doc["issuers"].items()
              if issuer["coverage"]["annual_anchor_start_by_end"]]
    if not eligible:
        raise ValueError("no nonempty fiscal-anchor fixture in cohort; mutation test unavailable")
    first=sorted(eligible)[0]
    issuers=doc["issuers"]
    result=dict(doc)
    result["issuers"]={first:issuers[first],**{k:v for k,v in issuers.items() if k!=first}}
    if result!=doc:
        raise ValueError("fixture content changed")
    return first,result

def negative_checks(path,cache,scripts):
    original=path.read_bytes()
    verification=verifier.validate(path,cache,scripts)
    first,fixture=fixture_order(json.loads(original))
    with tempfile.TemporaryDirectory() as td:
        candidate=Path(td)/"mutation-fixture.json"
        candidate.write_text(json.dumps(fixture,allow_nan=False))
        if json.loads(candidate.read_bytes())!=json.loads(original):
            raise ValueError("fixture content changed")
        count=verifier.negative_checks(candidate,cache,scripts)
    if path.read_bytes()!=original:
        raise ValueError("original artifact changed")
    if count!=5:
        raise ValueError("expected five strict v1.1 negative checks")
    return {"artifact":verification["artifact"],"fixture_first_cik":first,"negative_mutations_rejected":count,
            "original_sha256":hashlib.sha256(original).hexdigest(),"unchanged_original_bytes":True}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("artifact",type=Path);p.add_argument("--cache",required=True,type=Path);p.add_argument("--scripts",required=True,type=Path)
    a=p.parse_args();print(json.dumps(negative_checks(a.artifact,a.cache,a.scripts),sort_keys=True))
