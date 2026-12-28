import hashlib,json,tempfile,unittest
from pathlib import Path
import prepare_us_fundamental_statement_outside_prior_240_289 as m
from unittest.mock import patch

class ContinuationTest(unittest.TestCase):
    def test_scope_digest_fails_changed_offset(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"scope.json";path.write_text('{"offset":507}')
            with self.assertRaisesRegex(ValueError,"scope_pin"):m.scope_input(path)
    def test_exact_scope_roundtrip(self):
        j={"offset":508,"selection":[],"pool_count":1022}
        b=(json.dumps(j,sort_keys=True,separators=(",",":"))+"\n").encode()
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"scope.json";path.write_bytes(b)
            with patch.object(m,"SCOPE_PIN",hashlib.sha256(b).hexdigest()):
                self.assertEqual(m.scope_input(path),j)
    def test_legal_name_hold_not_overridden_by_form(self):
        c="0001513761";raw={"cik":c,"source_url":f"https://data.sec.gov/api/xbrl/companyfacts/CIK{c}.json","fields":{"x":[{"form":"10-K"},{"form":"10-Q"}]}}
        self.assertEqual(m.classify_issuer(raw,c,"NCLH",{(c,"NCLH"):"Norwegian Cruise Line Holdings Ltd."})[0],"held_listed_legal_name_domicile_review")
    def test_previous_receipt_tampering_fails(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/m.LAST_RECEIPT).write_text("{}")
            with self.assertRaisesRegex(ValueError,"previous_receipt_pin"):m.verified_scope(p,{})

    def test_cached_legal_name_disagrees_with_listed_alias(self):
        c="0001603923";raw={"cik":c,"source_url":f"https://data.sec.gov/api/xbrl/companyfacts/CIK{c}.json","entity_name":"Weatherford International plc","fields":{"x":[{"form":"10-K"},{"form":"10-Q"}]}}
        self.assertEqual(m.classify_issuer(raw,c,"WFRD",{(c,"WFRD"):"Weatherford International Corp"})[0],"held_companyfacts_legal_name_domicile_review")

    def test_non_numeric_proxy_cusip_requires_review(self):
        c="0001679049";raw={"cik":c,"source_url":f"https://data.sec.gov/api/xbrl/companyfacts/CIK{c}.json","entity_name":"International Seaways, Inc.","fields":{"x":[{"form":"10-K"},{"form":"10-Q"}]}}
        self.assertEqual(m.classify_issuer(raw,c,"INSW",{(c,"INSW"):"International Seaways, Inc."},"Y41053102")[0],"held_proxy_cusip_domicile_review")
    def test_unresolved_domicile_not_cleared_by_numeric_cusip(self):
        c="0001076930";raw={"cik":c,"source_url":f"https://data.sec.gov/api/xbrl/companyfacts/CIK{c}.json","entity_name":"NOVANTA INC.","fields":{"x":[{"form":"10-K"},{"form":"10-Q"}]}}
        self.assertEqual(m.classify_issuer(raw,c,"NOVT",{(c,"NOVT"):"NOVANTA INC"},"67000B104")[0],"held_unresolved_domicile")

    def test_exact_cwt_name_disagreement_held(self):
        c="0001035201"; raw={"cik":c,"source_url":f"https://data.sec.gov/api/xbrl/companyfacts/CIK{c}.json","entity_name":"CALIFORNIA WATER SERVICE GROUP","fields":{"x":[{"form":"10-K"},{"form":"10-Q"}]}}
        status,_,name=m.classify_issuer(raw,c,"CWT",{(c,"CWT"):"Watermark Utilities"},"130788102")
        self.assertEqual(status,"held_listed_cache_name_identity_review")
        self.assertEqual(name,"Watermark Utilities")
