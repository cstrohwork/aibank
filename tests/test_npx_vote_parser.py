import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from npx_vote_parser import parse_votes

class VoteParserTests(unittest.TestCase):
    def test_split_vote(self):
        raw = b"""<XML><proxyVoteTable xmlns="urn:test"><proxyVote>
        <issuerName>Example</issuerName><cusip>123456789</cusip>
        <sharesVoted>100</sharesVoted><voteDescription>Election</voteDescription>
        <voteRecord><vote>FOR</vote><sharesVoted>60</sharesVoted></voteRecord>
        <voteRecord><vote>AGAINST</vote><sharesVoted>40</sharesVoted></voteRecord>
        </proxyVote></proxyVoteTable></XML>"""
        row, = parse_votes(raw, "0000000123-26-000001")
        self.assertEqual(row["cusip"], "123456789")
        self.assertEqual(row["shares_voted"], "100")
        self.assertEqual([r["sharesVoted"] for r in row["vote_records"]], ["60", "40"])
        self.assertEqual(row["proposal_ordinal"], 1)

    def test_empty_is_not_success(self):
        with self.assertRaises(ValueError):
            parse_votes(b"<XML><empty/></XML>", "0000000123-26-000001")

    def test_entity_rejected(self):
        with self.assertRaises(ValueError):
            parse_votes(b"<XML><!DOCTYPE x><x/></XML>", "0000000123-26-000001")

if __name__ == "__main__":
    unittest.main()
