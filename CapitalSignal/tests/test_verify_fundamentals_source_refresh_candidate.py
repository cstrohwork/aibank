"""Actual anchor fixture mutation harness; explicitly invoke with artifact/cache."""
import argparse,copy,json,tempfile,unittest
from pathlib import Path
import verify_fundamentals_source_refresh_candidate as v

def exercise(artifact,cache):
    base=json.loads(artifact.read_bytes());original=artifact.read_bytes()
    def row(d,calc):return next(r for r in d["rows"] if r["calculation"]==calc)
    def mutate_evidence(d,calc,change):
        r=row(d,calc);old=r["input_ids"][0];e=d["evidence"].pop(old);change(e["payload"]);new=v.digest(e);d["evidence"][new]=e
        for x in d["rows"]:x["input_ids"]=[new if i==old else i for i in x["input_ids"]]
    cases=[]
    def add(name,fn):
        d=copy.deepcopy(base);fn(d);cases.append((name,d))
    add("wrong filed pin",lambda d:d["source_pins"]["0001045810"]["filed_statements"].update(sha256="0"*64))
    add("PE value",lambda d:row(d,"historical_fiscal_pe").update(value=999))
    add("market wrong date with coherent rehash",lambda d:mutate_evidence(d,"historical_fiscal_pe",lambda e:e["market"].update(price_date="2020-01-01")))
    add("EPS wrong source accession with coherent rehash",lambda d:mutate_evidence(d,"historical_fiscal_pe",lambda e:e["eps_fact"].update(accession="0000000000-00-000000")))
    add("share-date wrong with coherent rehash",lambda d:mutate_evidence(d,"point_in_time_valuation",lambda e:e.update(price_date="2020-01-01")))
    add("false exact-share eligibility with coherent rehash",lambda d:mutate_evidence(d,"point_in_time_valuation",lambda e:e.update(point_in_time_eligible_count=999)))
    add("valuation status null as zero",lambda d:row(d,"point_in_time_valuation").update(value=0))
    add("wrong growth scope",lambda d:row(d,"point_in_time_valuation").update(metric="wrong_metric"))
    add("dropped original slot",lambda d:d["rows"].pop())
    add("wrong filed count",lambda d:d["issuers"]["0001045810"].update(stored_filed_statements=99))
    d=copy.deepcopy(base);eid=next(k for k,e in d["evidence"].items() if e["kind"]=="normalized_observation" and any(i.get("taxonomy")=="filed_table" for i in e["payload"]["inputs"]))
    e=d["evidence"].pop(eid);e["payload"]["inputs"][0]["reported_text"]="(196)";new=v.digest(e);d["evidence"][new]=e
    for r in d["rows"]:r["input_ids"]=[new if k==eid else k for k in r["input_ids"]]
    cases.append(("filed reported value changed with coherent rehash",d))
    d=copy.deepcopy(base);r=next(r for r in d["rows"] if eid in r["input_ids"]);r.update(status="available",value=195000000)
    d["coverage"]["status_counts"]={k:sum(r["status"]==k for r in d["rows"]) for k in set(r["status"] for r in d["rows"])};d["coverage"]["available"]+=1;d["coverage"]["withheld"]-=1
    cases.append(("filed held slot promoted with coherent denominator",d))
    v.partition(artifact,cache)
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)/"bad.json"
        results=[]
        for name,d in cases:
            p.write_bytes(v.enc(d))
            try:v.partition(p,cache)
            except ValueError as ex:results.append({"mutation":name,"rejected":str(ex)})
            else:raise AssertionError(name+" falsely accepted")
    assert artifact.read_bytes()==original
    return results

class Unit(unittest.TestCase):
    def test_raw_fact_preserves_date_and_unit(self):
        f={"taxonomy":"us-gaap","tag":"CommonStockSharesOutstanding","unit":"shares","end":"2026-01-01","filed":"2026-02-01","accn":"0000000000-26-000001","form":"10-K","val":12}
        r=v.raw_fact("0000000001","shares_outstanding",f,"source")
        self.assertEqual((r["start_date"],r["end_date"],r["filed"],r["value"],r["unit"]),("","2026-01-01","2026-02-01",12.0,"shares"))
    def test_identical_payload_hash(self):
        self.assertEqual(v.digest({"b":2,"a":1}),v.digest({"a":1,"b":2}))

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("artifact",type=Path);p.add_argument("--cache",type=Path,required=True);a=p.parse_args()
    print(json.dumps(exercise(a.artifact,a.cache),indent=2,sort_keys=True))
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(Unit);result=unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():raise SystemExit(1)
