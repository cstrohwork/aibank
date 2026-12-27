"""Adversarial witness checks; fixtures never count as release data."""
import copy
import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import prepare_us_fundamental_statement_handoff as h
import security_fundamentals_db as sf

CIK = "0001045810"
URL = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{CIK}.json"
ASOF = "2026-12-27"


def point(metric="revenue", tag="RevenueFromContractWithCustomerExcludingAssessedTax", **kw):
    p = dict(cik=CIK, metric=metric, taxonomy="us-gaap", tag=tag, unit="USD",
             start_date="2026-07-01", end_date="2026-09-30", filed="2026-10-30",
             accession="0001045810-26-000101", form="10-Q",
             fiscal_year=2026, fiscal_period="Q3", frame="", value=100, source_url=URL)
    p.update(kw)
    return p


def sources(*points):
    fields = {}
    for i in points:
        raw = dict(taxonomy=i["taxonomy"], tag=i["tag"], unit=i["unit"],
                   start=i["start_date"], end=i["end_date"], filed=i["filed"],
                   accn=i["accession"], form=i["form"], fy=i["fiscal_year"],
                   fp=i["fiscal_period"], frame=i["frame"], val=i["value"])
        fields.setdefault(i["metric"], []).append(raw)
    return h.Sources({"cik": CIK, "source_url": URL, "fields": fields}, CIK, ASOF)


def obs(i):
    return dict(value=i["value"], unit=i["unit"], start_date=i["start_date"],
                end_date=i["end_date"], method="reported", inputs=[i])


class TestWitness(unittest.TestCase):
    def test_exact_direct_and_zero_negative(self):
        for value in (100, 0, -100):
            i = point(value=value)
            self.assertIsNone(h.direct_reason(sources(i), "revenue", obs(i), i["end_date"],
                                              "quarterly", i["start_date"]))

    def test_no_invented_facts_or_values(self):
        i = point()
        source = sources(i)
        for field, value in (("value", 101), ("accession", "0001045810-26-000102"),
                             ("filed", "2026-11-01"), ("frame", "CY2026Q3")):
            j = dict(i, **{field: value})
            self.assertEqual(h.direct_reason(source, "revenue", obs(j), j["end_date"],
                                             "quarterly"), "source_input_not_exactly_witnessed")
        o = obs(i)
        o["value"] = 99
        self.assertEqual(h.direct_reason(source, "revenue", o, i["end_date"], "quarterly"),
                         "direct_observation_mismatch")

    def test_future_and_bad_contexts(self):
        for i in (point(filed="2027-01-01"), point(filed="2026-09-29")):
            self.assertEqual(h.direct_reason(sources(i), "revenue", obs(i), i["end_date"],
                                             "quarterly"), "source_chronology_invalid")
        i = point(start_date="2026-06-30")
        self.assertEqual(h.direct_reason(sources(i), "revenue", obs(i), i["end_date"],
                                         "quarterly", "2026-07-01"), "duration_does_not_match_fiscal_anchor")
        i = point(form="10-K", fiscal_period="FY")
        self.assertEqual(h.direct_reason(sources(i), "revenue", obs(i), i["end_date"], "quarterly"),
                         "not_discrete_interim_10q")

    def test_annual_rolling_context_rejected(self):
        i = point(start_date="2025-10-01")
        self.assertEqual(h.direct_reason(sources(i), "revenue", obs(i), i["end_date"], "annual"),
                         "not_comparable_fiscal_year")
        i = dict(i, form="10-K", fiscal_period="FY")
        self.assertIsNone(h.direct_reason(sources(i), "revenue", obs(i), i["end_date"], "annual"))

    def test_same_day_conflict_and_wrong_scope(self):
        i = point()
        for j in (dict(i, value=110), dict(i, accession="0001045810-26-000102")):
            self.assertEqual(h.direct_reason(sources(i, j), "revenue", obs(i), i["end_date"],
                                             "quarterly"), "source_same_day_concept_conflict")
        j = point(metric="net_income", tag="ProfitLoss")
        self.assertEqual(h.direct_reason(sources(j), "net_income", obs(j), j["end_date"], "quarterly"),
                         "unsupported_source_concept_identity_or_unit")

    def test_native_unit_and_instant(self):
        a = point(metric="assets", tag="Assets", start_date="")
        self.assertIsNone(h.direct_reason(sources(a), "assets", obs(a), a["end_date"],
                                          "annual", "2025-10-01"))
        i = dict(a, start_date="2026-07-01")
        self.assertEqual(h.direct_reason(sources(i), "assets", obs(i), i["end_date"], "quarterly"),
                         "source_instant_duration_mismatch")
        i = dict(a, unit="EUR")
        self.assertEqual(h.direct_reason(sources(i), "assets", obs(i), i["end_date"], "quarterly"),
                         "unsupported_source_concept_identity_or_unit")

    def test_ytd_same_vintage_only_and_additive_math(self):
        a = point("operating_cash_flow", "NetCashProvidedByUsedInOperatingActivities",
                  start_date="2026-01-01", value=300)
        b = dict(a, end_date="2026-06-30", value=180)
        o = dict(value=120, unit="USD", start_date="2026-07-01", end_date=a["end_date"],
                 method="cumulative_difference", inputs=[a, b], mixed_filing_vintages=False)
        args = ("operating_cash_flow", o, a["end_date"], "2026-07-01")
        self.assertIsNone(h.difference_reason(sources(a, b), *args))
        o["value"] = 121
        self.assertEqual(h.difference_reason(sources(a, b), *args), "incompatible_ytd_operands")
        o["value"] = 120
        b["accession"] = "0001045810-26-000075"
        b["filed"] = "2026-07-31"
        o["mixed_filing_vintages"] = True
        self.assertEqual(h.difference_reason(sources(a, b), *args), "mixed_ytd_filing_vintages_review")

    def test_proxy_10k_resolution_disagreement_and_vintage(self):
        a = point("net_income", "NetIncomeLoss", start_date="2025-10-01",
                  form="10-K", fiscal_period="FY", value=100)
        proxy = dict(a, form="DEF 14A", fiscal_year=None, fiscal_period=None,
                     filed="2026-11-30", accession="0001045810-26-000102")
        o = obs(proxy)
        replacement, reason = h.corroborated_annual_net_income(
            sources(a, proxy), o, a["end_date"], a["start_date"])
        self.assertIsNone(reason)
        self.assertEqual(replacement["inputs"][0]["accession"], a["accession"])
        self.assertEqual(replacement["value"], 100)
        self.assertEqual(o["inputs"][0]["form"], "DEF 14A")
        bad = dict(a, value=99)
        self.assertEqual(h.corroborated_annual_net_income(
            sources(bad, proxy), o, a["end_date"], a["start_date"]),
            (None, "proxy_10k_value_disagreement"))
        self.assertEqual(h.corroborated_annual_net_income(
            sources(a, bad, proxy), o, a["end_date"], a["start_date"]),
            (None, "proxy_matching_10k_ambiguous"))
        self.assertEqual(h.corroborated_annual_net_income(
            sources(proxy), o, a["end_date"], a["start_date"]),
            (None, "proxy_without_matching_10k_period"))

    def test_held_rows_are_null_and_catalog_complete(self):
        i = point()
        v = {"cik": CIK, "period_type": "quarterly", "period_end": i["end_date"],
             "as_of": ASOF, "normalization_version": "3.0", "coverage": {"available": 2},
             "statements": {s: [{"metric": m, "status": "unavailable", "observation": None}
                                for m in names] for s, names in sf.NORMALIZED_CATALOG.items()}}
        v["statements"]["income_statement"][0] = {"metric": "revenue", "status": "available",
                                                   "observation": obs(i)}
        m = "cost_of_revenue"
        j = point(metric=m, tag="CostOfRevenue", start_date="2026-07-02")
        v["statements"]["income_statement"][1] = {"metric": m, "status": "available",
                                                   "observation": obs(j)}
        r = h.candidate_view(sources(i, j), v)
        self.assertEqual(r["counts"], {"candidate": 1, "review_hold": 1, "source_hold": 38})
        self.assertEqual(r["view"]["coverage"]["available"], 1)
        self.assertIsNone(r["view"]["statements"]["income_statement"][1]["observation"])
        self.assertEqual(r["dispositions"][1]["reason"], "duration_does_not_match_fiscal_anchor")
        self.assertEqual(r["dispositions"][1]["normalizer_observation_sha256"], h.digest(obs(j)))
        self.assertEqual(v["statements"]["income_statement"][1]["observation"], obs(j))


if __name__ == "__main__":
    unittest.main()
