import sys, tempfile, unittest, gzip, json
from pathlib import Path
from xml.etree import ElementTree as ET
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_ownership_retained_checkpoint_2217 as m

def row(i,key="cusip:VALID",unit="NS",put="",currency="USD",holds=()):
    return {"ordinal":i,"security_id_candidate":key,"quantity_unit":unit,"put_call":put,
            "source_denomination_currency":currency,"holds":list(holds)}

class Checkpoint(unittest.TestCase):
    def test_whole_conflict_including_unrelated(self):
        rows=[row(1,holds=("cusip_isin_conflict",)),row(2,"cusip:OTHER")]
        whole,_=m.apply_holds(rows,"fund","series:S000000001","2026-03-31")
        self.assertEqual(whole,[m.CONFLICT]);self.assertTrue(all(m.CONFLICT in x["holds"] for x in rows))
        self.assertFalse(any(x["canonical_eligible"] for x in rows))
    def test_repeat_across_units_and_denominations(self):
        rows=[row(1),row(2,unit="PA",currency="EUR"),row(3,"cusip:OTHER")]
        _,group=m.apply_holds(rows,"fund","series:S000000001","2026-03-31")
        self.assertEqual(group[0]["ordinals"],[1,2])
        self.assertTrue(all(m.REPEAT in r["holds"] for r in rows[:2]))
        self.assertEqual(rows[2]["disposition"],"source_witness_candidate")
    def test_firm_option_scope_not_conflated(self):
        rows=[row(1),row(2,put="PUT"),row(3,put="CALL")]
        _,groups=m.apply_holds(rows,"firm","cik:0000000001","2026-03-31")
        self.assertFalse(groups);self.assertTrue(all(not r["holds"] for r in rows))
    def test_standalone_and_april(self):
        rows=[row(1)]
        whole,_=m.apply_holds(rows,"fund","fund:registrant:0000000001","2026-04-30")
        self.assertEqual(set(whole),{m.SCOPE,"outside_priority_portfolio"})
    def test_currency_attributes_preserved(self):
        p=ET.fromstring('<invstOrSec><currencyConditional curCd="EUR" exchangeRt="1.123"/></invstOrSec>')
        r=m.denomination(p);self.assertEqual(r["source_denomination_currency"],"EUR")
        self.assertEqual(r["source_exchange_rate_reported"],"1.123"); self.assertFalse(r["source_denomination_hold"])
        rows=[dict(row(1),source_denomination_hold=True)]
        m.apply_holds(rows,"fund","series:S000000001","2026-03-31")
        self.assertIn("ambiguous_or_invalid_source_denomination",rows[0]["holds"])
    def test_not_applicable_not_usd(self):
        r=m.denomination(ET.fromstring("<invstOrSec><curCd>N/A</curCd></invstOrSec>"))
        self.assertIsNone(r["source_denomination_currency"]);self.assertFalse(r["source_denomination_hold"])
    def test_previous_reasons_conserved(self):
        rows=[row(1,holds=("unresolved_security_identifier","cache_value_mismatch"))]
        m.apply_holds(rows,"fund","series:S000000001","2026-03-31")
        self.assertEqual(rows[0]["holds"],["cache_value_mismatch","unresolved_security_identifier"])
    def test_firm_scope_witness_does_not_release(self):
        rows=[dict(row(1),investment_discretion="SOLE",other_managers=[]),
              dict(row(2),investment_discretion="DFND",other_managers=["3"])]
        _,groups=m.apply_holds(rows,"firm","cik:0000000001","2026-03-31")
        self.assertEqual(groups[0]["scope_class"],"distinct_reported_scopes")
        self.assertEqual(groups[0]["reported_scope_rows"][1]["other_managers"],["3"])
        self.assertTrue(all(m.REPEAT in r["holds"] for r in rows))
        self.assertFalse(any(r["canonical_eligible"] for r in rows))
    def test_firm_voting_literals_not_imputed(self):
        p=ET.fromstring("<infoTable><votingAuthority><Sole>2</Sole><Shared>1</Shared></votingAuthority></infoTable>")
        self.assertEqual(m.voting_authority(p),[{"Sole":["2"],"Shared":["1"],"None":[]}])
        self.assertEqual(m.voting_authority(ET.fromstring("<infoTable/>")),[])
    def test_duplicate_json_keys(self):
        with self.assertRaisesRegex(ValueError,"duplicate_json_key"):m.parse(b'{"a":1,"a":2}')
    def test_tree_tamper_and_deterministic_gzip(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            e={"path":"a","sha":"0"*40,"mode":"100644","type":"blob"}
            pin=m.git(b"100644 a\0"+bytes(20),"tree")
            t={"sha":pin,"truncated":False,"tree":[e]}
            f=p/"tree"; f.write_text(json.dumps(t))
            self.assertEqual(m.verified_tree(f,pin)["a"],e)
            t["tree"][0]["sha"]="1"*40;f.write_text(json.dumps(t))
            with self.assertRaisesRegex(ValueError,"tree_content_pin"):m.verified_tree(f,pin)
            m.write_jsonl(p/"a.gz",[row(1)]);m.write_jsonl(p/"b.gz",[row(1)])
            self.assertEqual((p/"a.gz").read_bytes(),(p/"b.gz").read_bytes())

if __name__=="__main__":unittest.main()
