"""Synthetic regression fixtures only; actual source evidence is replayed separately."""
import copy
import sys
import tempfile
import unittest
from pathlib import Path
from decimal import Decimal
from lxml import etree

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_us_fundamental_semantic_source_scope54 as m

Q=m.PERIODS[0]
Y=m.PERIODS[2]
YOY="reported_consolidated_revenue_yoy"
MARGIN="reported_consolidated_net_income_margin"
PAY="reported_cfo_less_specified_capital_cash_payments"
FUND="reported_cfo_less_customer_card_funding_line_sensitivity"

def operand(name,key,value,period=Y):
    return dict(role=m.ROLE_KEYS[name][key],period_type=period[0],observation_id=key,
                source_fact=dict(unit="USD",start_date=period[1],end_date=period[2],
                                 accession="0000000000-26-000001",cik="0000000000",filed="2026-11-01"),
                value=str(value) if value is not None else None,
                status="source_exact_for_review" if value is not None else "held_original_context_ambiguity",
                canonical_eligible=False,canonical_admitted=False)

class TestSemanticSource(unittest.TestCase):
    def growth(self,current,prior):
        return m.derive(YOY,dict(current=operand(YOY,"current",current,Q),prior=operand(YOY,"prior",prior,m.PERIODS[1])),Q)
    def test_same_duration_revenue_growth(self):
        r=self.growth(110,100)
        self.assertEqual(Decimal(r["value"]),Decimal("0.1"))
        self.assertFalse(r["canonical_eligible"])
        self.assertFalse(r["valuation_eligible"])
    def test_growth_held_basis(self):
        for c,p in [(100,0),(100,-1),(-100,1)]:
            r=self.growth(c,p)
            self.assertIsNone(r["value"])
            self.assertEqual(r["status"],"held_nonpositive_or_sign_change_growth_basis")
        self.assertEqual(self.growth(None,100)["status"],"held_source_operand")
    def test_margin_negative_numerator_not_missing(self):
        r=m.derive(MARGIN,dict(net_income=operand(MARGIN,"net_income",-5),total_revenue=operand(MARGIN,"total_revenue",100)),Y)
        self.assertEqual(Decimal(r["value"]),Decimal("-0.05"))
        self.assertEqual(m.derive(MARGIN,dict(net_income=operand(MARGIN,"net_income",5),total_revenue=operand(MARGIN,"total_revenue",0)),Y)["status"],"held_nonpositive_revenue")
    def test_revenue_note_cannot_substitute(self):
        x=operand(MARGIN,"total_revenue",100);x["role"]="contract_with_customer_revenue_note_subset"
        with self.assertRaisesRegex(ValueError,"metric_operand_roles"):m.derive(MARGIN,dict(net_income=operand(MARGIN,"net_income",5),total_revenue=x),Y)
    def test_mismatch_guards(self):
        base=dict(current=operand(YOY,"current",110,Q),prior=operand(YOY,"prior",100,m.PERIODS[1]))
        for field,value,error in [("unit","EUR","metric_currency"),("start_date","2025-07-02","same_fiscal_duration_prior"),("accession","different","same_filing_vintage"),("filed","2025-11-01","same_filing_vintage")]:
            x=copy.deepcopy(base);x["prior"]["source_fact"][field]=value
            with self.assertRaisesRegex(ValueError,error):m.derive(YOY,x,Q)
        x=copy.deepcopy(base);x["current"]["period_type"]="nine_month_ytd"
        with self.assertRaisesRegex(ValueError,"metric_period_type"):m.derive(YOY,x,Q)
        x=copy.deepcopy(base);x["current"]["status"]="held_original_context_ambiguity"
        with self.assertRaisesRegex(ValueError,"metric_operand_status"):m.derive(YOY,x,Q)
    def test_signed_customer_funding(self):
        for funding,want in [(50,50),(-50,150)]:
            r=m.derive(FUND,dict(cfo=operand(FUND,"cfo",100),funding=operand(FUND,"funding",funding)),Y)
            self.assertEqual(Decimal(r["value"]),want)
            self.assertFalse(r["valuation_eligible"])
    def test_payments_positive_and_negative_residual(self):
        for ppe,want,stat in [(10,-5,"source_exact_for_review"),(-10,None,"held_payment_sign")]:
            r=m.derive(PAY,{k:operand(PAY,k,v) for k,v in dict(cfo=15,ppe=ppe,software=7,intangible=3).items()},Y)
            self.assertEqual(r["value"],str(want) if want is not None else None)
            self.assertEqual(r["status"],stat)
    def test_nonfinite_holds(self):
        self.assertEqual(self.growth("NaN",100)["status"],"held_nonfinite")
    def test_display_placement_and_exact_table(self):
        root=etree.fromstring(b'<html xmlns="http://www.w3.org/1999/xhtml"><body><p>Statement</p><!-- ignored --><table><tr><td>Actual label</td><td><b id="f">1</b></td></tr></table></body></html>')
        table=root.xpath('//*[local-name()="table"]')[0];node=root.xpath('//*[@id="f"]')[0]
        spec=dict(sha=m.original.digest(etree.tostring(table,encoding="utf-8",with_tail=False)),caption="Statement")
        self.assertEqual(m.exact_placement(root,node,spec,"Actual label")["displayed_fact_id"],"f")
        with self.assertRaisesRegex(ValueError,"displayed_statement_label"):m.exact_placement(root,node,spec,"Wrong label")
        with self.assertRaisesRegex(ValueError,"statement_caption"):m.exact_placement(root,node,dict(spec,caption="Wrong"),"Actual label")
        with self.assertRaisesRegex(ValueError,"displayed_statement_table_pin"):m.exact_placement(root,node,dict(spec,sha="wrong"),"Actual label")
    def test_immutable_existing_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError,"immutable_output_exists"):m.build(None,None,None,Path(tmp))

if __name__=="__main__":unittest.main()
