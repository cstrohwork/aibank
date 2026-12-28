import unittest,tempfile,json
from pathlib import Path
import prepare_us_fundamental_statement_outside_prior_125_144 as m

def raw(cik,forms):
    return {"cik":cik,"source_url":f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json",
          "fields":{"r":[{"form":f} for f in forms]}}

class ScopeTest(unittest.TestCase):
    def status(self,cik,name,forms):
        return m.classify_issuer(raw(cik,forms),cik,"T",{(cik,"T"):name})[0]
    def test_foreign_listing_name_even_if_domestic_form(self):
        self.assertEqual(self.status("0000000001","LyondellBasell Industries N.V.",["10-K","10-Q"]),"held_listed_legal_name_domicile_review")
    def test_explicit_unresolved_domicile(self):
        self.assertEqual(self.status("0001408710","Fabrinet",["10-K","10-Q"]),"held_unresolved_domicile")
    def test_missing_and_mixed_forms_remain_held(self):
        self.assertEqual(self.status("0000000001","Test Inc",["10-Q"]),"held_missing_domestic_annual_or_interim_form")
        self.assertEqual(self.status("0000000001","Test Inc",["10-K","10-Q","20-F"]),"held_foreign_or_mixed_filing_forms")
    def test_domestic_name_candidate_only(self):
        self.assertEqual(self.status("0000000001","Test Inc",["10-K","10-Q"]),"domestic_form_candidate")
    def test_missing_listing_held_by_error(self):
        with self.assertRaisesRegex(ValueError,"listing_scope"):m.classify_issuer(raw("0000000001",["10-K","10-Q"]),"0000000001","T",{})
    def test_scope_edit_fails(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"scope.json";p.write_text(json.dumps({"offset":0}))
            with self.assertRaisesRegex(ValueError,"scope_pin"):m.scope_input(p)
