import unittest
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from npx_direction_alias_review import candidate_one_year

class Source1yrTest(unittest.TestCase):
    def test_exact_abbreviated_sources(self):
        # Actual Tikvah 2026-06-30 original, source ordinals 5 and 10.
        for text,total in [
            ("To indicate, on an advisory basis, the preferred frequency of stockholder advisory votes on the compensation of the Company's named executive officers.","1354620"),
            ("A proposal to approve, on an advisory basis, the frequency (i.e., every one, two or three years) of future advisory votes to approve the compensation of the Company's named executive officers.","865338"),
        ]:
            self.assertEqual(candidate_one_year(text,total,[{"howVoted":"1yr","sharesVoted":total}]),"ONE_YEAR")

    def test_reject_missing_context_or_bad_quantities(self):
        for desc,total,detail in [
            ("Elect Director for 1yr term","1",[{"howVoted":"1yr","sharesVoted":"1"}]),
            ("Say on Pay Frequency","0",[{"howVoted":"1yr","sharesVoted":"0"}]),
            ("Say on Pay Frequency","2",[{"howVoted":"1yr","sharesVoted":"1"}]),
            ("Say on Pay Frequency","2",[{"howVoted":"1yr","sharesVoted":"1"},{"howVoted":"FOR","sharesVoted":"1"}]),
            ("Say on Pay Frequency","1",[{"howVoted":"1","sharesVoted":"1"}]),
        ]:
            self.assertIsNone(candidate_one_year(desc,total,detail))
if __name__=="__main__":unittest.main()
