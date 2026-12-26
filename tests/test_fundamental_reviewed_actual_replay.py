"""Read-only replay of exact source-reviewed native annual staging blobs.

Fixtures are pinned Git blobs from the independent staging lane, not production
data or a claim of submissions-catalog completeness.
"""
import datetime as dt
import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
from security_fundamentals_db import connect
from security_fundamentals_reviewed_lines import (
    annual_reviewed_view, git_blob_sha, load_reviewed_batch,
)

BATCHES = (
    ("0001046179", "TWD", "480ace6f8b519fc1060bb70fc1817667613f62db", 52),
    ("0001000184", "EUR", "a5c41aaae48fac3a6c40f4cd01a7baa2bffdca0f", 44),
    ("0000353278", "DKK", "c035a2f740ebd85c9e08afa90b982b305342f3e3", 54),
    ("0000901832", "USD", "357b0a30b647f6d4b948e3635a960e1c0511323d", 55),
    ("0001306965", "USD", "d37783ec2c3cdb7d5dee7bdb3059f5d4b597112d", 59),
    ("0001121404", "EUR", "ff70c8f0c8f2ed88b1b9261b1c8aa680abb02dd0", 42),
    ("0000715153", "JPY", "45e29b4de8d9c81be2af6b4995ce97b8939ab36c", 56),
    ("0000313807", "USD", "91b1ddb8954545672f00ba6a5720a925ba4dd9b0", 50),
    ("0000717826", "SEK", "1d32cfdf720f2a0acc7c8fd1cb25df67ff18d33d", 49),
    ("0000924613", "EUR", "dd42f935fd64be62dddc62a1a0a033907f67cd9a", 47),
    ("0000835403", "USD", "6d7c20bd1002d507e10018376c8c6d63cf34fbe3", 40),
    ("0000313216", "EUR", "c95d6c44ccaf32a662e54a4e3bd6e0a219f36368", 35),
    ("0000217410", "EUR", "0b0a7c0fbe619e532826d2c4d377428f586df28a", 44),
    ("0001089113", "USD", "3a8bc51ea8399b1058cf3ec3113cefea0b1fdd2a", 35),
    ("0001612042", "EUR", "184939cf900b041a8ba72880310c550cb8f06ad9", 54),
    ("0001639920", "EUR", "2a4a59d1b9294dfc66c3780902c3d9a2d1d24e6e", 51),
    ("0001140625", "USD", "3a077b1f86644dc4085a3bfcf010773c7223feb8", 53),
    ("0001033767", "TWD", "926d091ec46e47dad37c05828441b72128f7a8da", 52),
    ("0000889132", "KRW", "be0722ee9c131be649a0b3ad4b8dd1329fddc284", 52),
    ("0001648416", "EUR", "2b9c25fa73548788893e13365d19378953a7f221", 58),
    ("0001395064", "JPY", "f7d3eee13ce00586afeee86700a1f77c2f64010c", 62),
    ("0000756894", "USD", "c15c6c32ccbc58c5ecbedc0f8b5384c24ae3b6f9", 44),
    ("0000718940", "CAD", "2fba691bf35b4fee5188bc02e573e6d9ebfa0bd6", 32),
)


class ReviewedActualBatchReplay(unittest.TestCase):
    def test_exact_twenty_three_issuer_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = connect(pathlib.Path(tmp) / "reviewed.sqlite")
            self.addCleanup(db.close)
            root = pathlib.Path(__file__).parent / "fixtures/reviewed_native_20261223"
            total = views = 0
            for cik, currency, digest, count in BATCHES:
                raw = (root / (cik + ".json")).read_bytes()
                self.assertEqual(git_blob_sha(raw), digest)
                batch = json.loads(raw)
                db.execute("INSERT INTO issuer VALUES (?,?,?,?,?)",
                           (cik, "Reviewed replay", "https://data.sec.gov/", "2026-12-23", "fixture"))
                db.commit()
                self.assertEqual(load_reviewed_batch(db, raw, digest)["added"], count)
                self.assertEqual(load_reviewed_batch(db, raw, digest)["added"], 0)
                total += count
                rows = batch["rows"]
                filed = rows[0]["filed"]
                prior = (dt.date.fromisoformat(filed) - dt.timedelta(days=1)).isoformat()
                for period in sorted({row["end_date"] for row in rows}):
                    view = annual_reviewed_view(db, cik, period, filed, currency)
                    self.assertEqual(view["status"], "reviewed_native_candidate_not_production")
                    self.assertEqual(view["submissions_coverage"], "unverified")
                    self.assertEqual(len(view["observations"]), sum(row["end_date"] == period for row in rows))
                    self.assertEqual(annual_reviewed_view(db, cik, period, prior, currency)["status"], "unavailable")
                    wrong = "EUR" if currency != "EUR" else "USD"
                    self.assertEqual(annual_reviewed_view(db, cik, period, filed, wrong)["status"], "unavailable")
                    if cik == "0000715153":
                        obs = {x["metric"]: x for x in view["observations"]}
                        self.assertEqual(obs["cash_begin"]["scope"], "cashflow_statement_cash")
                        self.assertEqual(obs["cash_end"]["scope"], "cashflow_statement_cash")
                        self.assertEqual(obs["cash_fx_effect"]["scope"], "cashflow_statement_fx")
                        self.assertEqual(obs["cash_change"]["scope"], "cashflow_statement_change_as_filed")
                        self.assertEqual(obs["cash_change"]["cash_change_basis"], "including_fx")
                        if period == "2026-03-31":
                            # Note 5: flow cash includes JPY 51,649m held for sale.
                            self.assertEqual(int(obs["cash_end"]["value"]), 5118477 * 1000000)
                            self.assertEqual(int(obs["cash_end"]["value"]) - 5066828 * 1000000,
                                             51649 * 1000000)
                    if cik == "0000717826":
                        obs = {x["metric"]: x for x in view["observations"]}
                        self.assertEqual(obs["cash_change"]["cash_change_basis"], "including_fx")
                        self.assertEqual(obs["cash_end"]["scope"], "cashflow_statement_cash")
                        self.assertNotIn("operating_income", obs)
                        self.assertNotIn("capital_expenditure", obs)
                        if period == "2025-12-31":
                            self.assertEqual(int(obs["cash_end"]["value"]), 43926000000)
                            self.assertEqual(int(obs["revenue"]["value"]), 236681000000)
                    if cik == "0000924613":
                        obs = {x["metric"]: x for x in view["observations"]}
                        # Continuing-only revenue and profit are not consolidated totals.
                        for withheld in ("revenue", "operating_income", "pretax_income",
                                         "income_tax_expense", "capital_expenditure"):
                            self.assertNotIn(withheld, obs)
                        self.assertEqual(obs["cash_change"]["cash_change_basis"], "including_fx")
                        self.assertEqual(obs["eps_basic"]["scope"], "ordinary_share")
                        self.assertEqual(obs["cash_end"]["scope"], "cashflow_statement_cash")
                        if period == "2025-12-31":
                            self.assertEqual(int(obs["net_income"]["value"]), 651000000)
                            self.assertEqual(int(obs["net_income_consolidated"]["value"]), 660000000)
                            self.assertEqual(int(obs["cash_end"]["value"]), 5462000000)
                            self.assertEqual(int(obs["assets"]["value"]), 37597000000)
                    if cik == "0000835403":
                        obs = {x["metric"]: x for x in view["observations"]}
                        # Gross-of-excise sales and net sales are not interchangeable.
                        # Net-overdraft cash, signed liabilities and mixed capex withheld.
                        for withheld in ("revenue", "liabilities", "current_liabilities",
                                         "cash_begin", "cash_end", "cash_change",
                                         "cash_fx_effect", "capital_expenditure"):
                            self.assertNotIn(withheld, obs)
                        for withheld in ("gross_margin", "operating_margin", "current_ratio",
                                         "free_cash_flow"):
                            self.assertNotIn(withheld, view["derived"])
                        self.assertEqual(obs["eps_basic"]["scope"], "ordinary_share")
                        self.assertEqual(obs["eps_basic"]["unit"], "USD/shares")
                        self.assertEqual(obs["net_income"]["scope"], "parent_attributable")
                        self.assertEqual(obs["net_income_consolidated"]["scope"], "including_noncontrolling")
                        if period == "2026-06-30":
                            self.assertEqual(int(obs["gross_profit"]["value"]), 11681000000)
                            self.assertEqual(int(obs["net_income"]["value"]), 1737000000)
                            self.assertEqual(int(obs["net_income_consolidated"]["value"]), 1958000000)
                            self.assertEqual(int(obs["assets"]["value"]), 46845000000)
                            self.assertEqual(int(obs["operating_cash_flow"]["value"]), 4392000000)
                            self.assertEqual(int(obs["financing_cash_flow"]["value"]), -3784000000)
                            self.assertEqual(obs["eps_basic"]["value"], "0.781")
                            self.assertTrue(all(o["source"]["source_page"] in ("R3", "R6", "R8")
                                                for o in view["observations"]))
                    if cik == "0000313216":
                        obs = {x["metric"]: x for x in view["observations"]}
                        # Continuing-operations flows cannot be combined with
                        # consolidated profit and cash. Source rounds to EUR1m.
                        for withheld in ("revenue", "operating_income", "pretax_income",
                                         "income_tax_expense", "operating_cash_flow",
                                         "investing_cash_flow", "financing_cash_flow",
                                         "capital_expenditure", "cash_change"):
                            self.assertNotIn(withheld, obs)
                        for withheld in ("gross_margin", "operating_margin", "free_cash_flow"):
                            self.assertNotIn(withheld, view["derived"])
                        self.assertEqual(obs["eps_basic"]["scope"], "ordinary_share")
                        self.assertEqual(obs["eps_basic"]["unit"], "EUR/shares")
                        self.assertEqual(obs["cash_end"]["scope"], "cashflow_statement_cash")
                        self.assertEqual(obs["net_income"]["scope"], "parent_attributable")
                        self.assertEqual(obs["net_income_consolidated"]["scope"], "including_noncontrolling")
                        if period == "2025-12-31":
                            self.assertEqual(int(obs["net_income"]["value"]), 895000000)
                            self.assertEqual(int(obs["net_income_consolidated"]["value"]), 897000000)
                            self.assertEqual(int(obs["assets"]["value"]), 26944000000)
                            self.assertEqual(int(obs["cash_end"]["value"]), 2794000000)
                            self.assertEqual(int(obs["cash_fx_effect"]["value"]), -139000000)
                            self.assertEqual(obs["eps_basic"]["value"], "0.94")
                            self.assertEqual(int(obs["liabilities"]["value"]) +
                                             int(obs["equity_including_noncontrolling"]["value"]),
                                             int(obs["assets"]["value"]))
                            self.assertIn("current_ratio", view["derived"])
                        elif period == "2024-12-31":
                            self.assertEqual(int(obs["net_income"]["value"]), -702000000)
                            self.assertEqual(obs["eps_basic"]["value"], "-0.75")
                        else:
                            self.assertNotIn("assets", obs)
                        self.assertTrue(all(o["source"]["source_page"] in ("98", "99", "100")
                                            for o in view["observations"]))
                    if cik == "0000217410":
                        obs = {x["metric"]: x for x in view["observations"]}
                        # Ice Cream demerger: total profit and total cash flows
                        # include discontinued operations; no continuing-only margins.
                        for withheld in ("revenue", "operating_income", "pretax_income",
                                         "income_tax_expense", "capital_expenditure",
                                         "cash_change"):
                            self.assertNotIn(withheld, obs)
                        for withheld in ("gross_margin", "operating_margin", "free_cash_flow"):
                            self.assertNotIn(withheld, view["derived"])
                        self.assertEqual(obs["net_income"]["scope"], "parent_attributable")
                        self.assertEqual(obs["net_income_consolidated"]["scope"], "including_noncontrolling")
                        self.assertEqual(obs["eps_basic"]["scope"], "ordinary_share")
                        self.assertEqual(obs["eps_basic"]["unit"], "EUR/shares")
                        self.assertEqual(obs["cash_end"]["scope"], "cashflow_statement_cash")
                        self.assertNotIn("cash", obs)
                        self.assertEqual(
                            sum(int(obs[m]["value"]) for m in
                                ("cash_begin", "operating_cash_flow", "investing_cash_flow",
                                 "financing_cash_flow", "cash_fx_effect")),
                            int(obs["cash_end"]["value"]))
                        if period == "2025-12-31":
                            self.assertEqual(int(obs["net_income"]["value"]), 9469000000)
                            self.assertEqual(int(obs["net_income_consolidated"]["value"]), 10011000000)
                            self.assertEqual(int(obs["cash_end"]["value"]), 3870000000)
                            self.assertEqual(int(obs["assets"]["value"]), 70471000000)
                            self.assertEqual(obs["eps_basic"]["value"], "4.33")
                        if period == "2023-12-31":
                            self.assertNotIn("assets", obs)
                        else:
                            self.assertEqual(int(obs["liabilities"]["value"]) +
                                             int(obs["equity_including_noncontrolling"]["value"]),
                                             int(obs["assets"]["value"]))
                        self.assertTrue(all(o["source"]["source_page"] in ("129", "132", "133")
                                            for o in view["observations"]))
                    if cik == "0000313807":
                        obs = {x["metric"]: x for x in view["observations"]}
                        self.assertNotIn("cash_begin", obs)
                        self.assertNotIn("cash_end", obs)
                        self.assertNotIn("cash_change_basis", obs["cash_change"])
                        self.assertNotIn("operating_income", obs)
                        self.assertNotIn("capital_expenditure", obs)
                        self.assertEqual(obs["eps_basic"]["scope"], "ordinary_share")
                    if cik == "0001089113":
                        obs = {x["metric"]: x for x in view["observations"]}
                        self.assertEqual(view["formula_policy"],
                                         "withheld_bank_scope_no_reviewed_sector_formula")
                        self.assertEqual(view["derived"], {})
                        self.assertEqual(obs["revenue"]["scope"],
                                         "bank_operating_income_before_credit_impairments")
                        self.assertEqual(obs["operating_income"]["scope"], "bank_operating_profit")
                        self.assertEqual(obs["operating_cash_flow"]["scope"], "bank_operating_cash_flow")
                        self.assertNotIn("net_income", obs)
                        self.assertNotIn("capital_expenditure", obs)
                        self.assertEqual(obs["eps_basic"]["scope"], "ordinary_share")
                        if period == "2025-12-31":
                            self.assertEqual(int(obs["revenue"]["value"]), 68274000000)
                            self.assertEqual(int(obs["operating_income"]["value"]), 27996000000)
                            self.assertEqual(int(obs["assets"]["value"]),
                                             int(obs["liabilities"]["value"]) +
                                             int(obs["equity_including_noncontrolling"]["value"]))
                        # Generic summary must fail closed even if a future raw
                        # cache contains comparable-period USD bank observations.
                        import security_fundamentals_db as sf
                        prepared = sf.normalized_statements(db, cik, "annual", filed, period)
                        for table in prepared["statements"].values():
                            for item in table:
                                native = obs.get(item["metric"])
                                if native and native["value"] is not None:
                                    item["observation"] = {
                                        "value": float(native["value"]), "unit": native["unit"],
                                        "start_date": native["source"]["start_date"],
                                        "end_date": period, "method": "test_scope_fixture",
                                        "inputs": [],
                                    }
                        summary = sf.metrics(db, cik, "annual", filed, period,
                                             normalized_view=prepared)
                        self.assertIsNotNone(summary["observations"]["revenue"])
                        self.assertTrue(all(v is None for v in summary["derived"].values()))
                        self.assertTrue(all(v is None for v in summary["multiples"].values()))
                        self.assertEqual(summary["formula_policy"], view["formula_policy"])
                        historical = sf.historical_fiscal_multiples(db, cik, period, filed)
                        self.assertEqual(historical["multiples_status"], view["formula_policy"])
                        self.assertTrue(all(v is None for v in historical["multiples"].values()))
                    if cik == "0001612042":
                        obs = {x["metric"]: x for x in view["observations"]}
                        # Mixed PPE/intangible payments and pre-FX movement
                        # are intentionally not mapped to generic capex/change.
                        for withheld in ("capital_expenditure", "cash_change",
                                         "cost_of_revenue", "income_tax_expense"):
                            self.assertNotIn(withheld, obs)
                        self.assertNotIn("free_cash_flow", view["derived"])
                        self.assertEqual(obs["eps_basic"]["unit"], "EUR/shares")
                        self.assertEqual(obs["net_income"]["scope"], "parent_attributable")
                        self.assertEqual(obs["cash_end"]["scope"], "cashflow_statement_cash")
                        delta = int(obs["cash_end"]["value"]) - int(obs["cash_begin"]["value"])
                        self.assertEqual(delta, sum(int(obs[k]["value"]) for k in
                            ("operating_cash_flow", "investing_cash_flow",
                             "financing_cash_flow", "cash_fx_effect")))
                        if period == "2025-12-31":
                            self.assertEqual(int(obs["revenue"]["value"]), 720132000)
                            self.assertEqual(int(obs["net_income"]["value"]), -228034000)
                            self.assertEqual(int(obs["equity_including_noncontrolling"]["value"]), -162821000)
                            self.assertEqual(int(obs["assets"]["value"]),
                                             int(obs["liabilities"]["value"]) +
                                             int(obs["equity_including_noncontrolling"]["value"]))
                            self.assertEqual(obs["eps_basic"]["value"], "-3.76")
                    if cik == "0001639920":
                        obs = {x["metric"]: x for x in view["observations"]}
                        # Comparative reclassifications remain within the 2025
                        # accession. Parent equity is not generic total equity;
                        # no PPE-only payments or pre-FX change was admitted.
                        for withheld in ("capital_expenditure", "cash_change",
                                         "equity_including_noncontrolling",
                                         "net_income_consolidated"):
                            self.assertNotIn(withheld, obs)
                        self.assertNotIn("free_cash_flow", view["derived"])
                        self.assertEqual(obs["net_income"]["scope"], "parent_attributable")
                        self.assertEqual(obs["eps_basic"]["unit"], "EUR/shares")
                        self.assertEqual(obs["cash_end"]["scope"], "cashflow_statement_cash")
                        self.assertEqual(int(obs["cash_end"]["value"]) -
                                         int(obs["cash_begin"]["value"]),
                                         sum(int(obs[k]["value"]) for k in
                                             ("operating_cash_flow", "investing_cash_flow",
                                              "financing_cash_flow", "cash_fx_effect")))
                        if period == "2023-12-31":
                            self.assertNotIn("assets", obs)
                        else:
                            self.assertEqual(obs["equity"]["scope"], "parent_attributable")
                            self.assertEqual(int(obs["assets"]["value"]),
                                             int(obs["liabilities"]["value"]) +
                                             int(obs["equity"]["value"]))
                        if period == "2025-12-31":
                            self.assertEqual(int(obs["revenue"]["value"]), 17186000000)
                            self.assertEqual(int(obs["net_income"]["value"]), 2212000000)
                            self.assertEqual(int(obs["equity"]["value"]), 8329000000)
                            self.assertEqual(int(obs["cash_end"]["value"]), 5258000000)
                            self.assertEqual(obs["eps_basic"]["value"], "10.77")
                        self.assertTrue(all(o["source"]["source_page"] in ("F-5", "F-7", "F-9")
                                            for o in view["observations"]))
                    if cik == "0001140625":
                        obs = {x["metric"]: x for x in view["observations"]}
                        self.assertEqual(obs["net_income"]["scope"], "parent_attributable")
                        self.assertEqual(obs["net_income_consolidated"]["scope"], "including_noncontrolling")
                        self.assertEqual(obs["eps_basic"]["unit"], "USD/shares")
                        self.assertEqual(obs["cash_end"]["scope"], "cashflow_statement_cash")
                        for withheld in ("gross_profit", "capital_expenditure", "cash_change"):
                            self.assertNotIn(withheld, obs)
                        for withheld in ("current_ratio", "gross_margin", "free_cash_flow"):
                            self.assertNotIn(withheld, view["derived"])
                        # Source is rounded to USD millions; do not force a balance.
                        residual = int(obs["cash_end"]["value"]) - int(obs["cash_begin"]["value"]) - sum(
                            int(obs[k]["value"]) for k in ("operating_cash_flow", "investing_cash_flow",
                                                            "financing_cash_flow", "cash_fx_effect"))
                        self.assertLessEqual(abs(residual), 1000000)
                        if period != "2023-12-31":
                            self.assertEqual(obs["current_assets"]["scope"], "current_excluding_held_for_sale")
                            self.assertEqual(obs["current_liabilities"]["scope"], "current_excluding_held_for_sale")
                            self.assertEqual(int(obs["assets"]["value"]), int(obs["liabilities"]["value"]) +
                                             int(obs["equity_including_noncontrolling"]["value"]))
                        if period == "2025-12-31":
                            self.assertEqual(int(obs["revenue"]["value"]), 105828000000)
                            self.assertEqual(int(obs["net_income"]["value"]), 5043000000)
                            self.assertEqual(int(obs["net_income_consolidated"]["value"]), 5058000000)
                            self.assertEqual(obs["eps_basic"]["value"], "1.94")
                            self.assertEqual(int(obs["cash_end"]["value"]), 5036000000)
                        self.assertTrue(all(o["source"]["source_page"] in ("78", "80", "82")
                                            for o in view["observations"]))
                    if cik in ("0001033767", "0000889132"):
                        obs = {x["metric"]: x for x in view["observations"]}
                        self.assertEqual(obs["net_income"]["scope"], "parent_attributable")
                        self.assertEqual(obs["net_income_consolidated"]["scope"], "including_noncontrolling")
                        self.assertEqual(obs["eps_basic"]["scope"], "ordinary_share")
                        self.assertEqual(obs["eps_basic"]["unit"], currency + "/shares")
                        self.assertEqual(obs["cash_end"]["scope"], "cashflow_statement_cash")
                        for withheld in ("liabilities", "current_liabilities", "capital_expenditure",
                                         "income_tax_expense", "cash_change"):
                            self.assertNotIn(withheld, obs)
                        self.assertNotIn("free_cash_flow", view["derived"])
                        self.assertNotIn("current_ratio", view["derived"])
                        self.assertEqual(int(obs["cash_end"]["value"]) - int(obs["cash_begin"]["value"]),
                                         sum(int(obs[k]["value"]) for k in
                                             ("operating_cash_flow", "investing_cash_flow",
                                              "financing_cash_flow", "cash_fx_effect")))
                        if period == "2025-12-31":
                            expected = ((237553199000, 40360314000, 40178813000, 567274863000,
                                         "3.3", 110660052000) if cik == "0001033767" else
                                        (68986938000000, 690686000000, 527023000000, 105287678000000,
                                         "9134", 7049800000000))
                            for metric, value in zip(("revenue", "net_income", "net_income_consolidated",
                                                      "assets", "eps_basic", "cash_end"), expected):
                                self.assertEqual(str(obs[metric]["value"]), str(value))
                        if period == "2023-12-31":
                            self.assertNotIn("assets", obs)
                    if cik == "0001648416":
                        obs = {x["metric"]: x for x in view["observations"]}
                        self.assertEqual(obs["eps_basic"]["unit"], "EUR/shares")
                        self.assertEqual(obs["net_income"]["scope"], "parent_attributable")
                        self.assertEqual(obs["net_income_consolidated"]["scope"], "including_noncontrolling")
                        self.assertEqual(obs["cash_end"]["scope"], "cashflow_statement_cash")
                        for withheld in ("liabilities", "current_liabilities", "capital_expenditure",
                                         "cash_change", "income_tax_expense"):
                            self.assertNotIn(withheld, obs)
                        for withheld in ("current_ratio", "free_cash_flow"):
                            self.assertNotIn(withheld, view["derived"])
                        self.assertEqual(int(obs["cash_end"]["value"]) - int(obs["cash_begin"]["value"]),
                                         sum(int(obs[k]["value"]) for k in
                                             ("operating_cash_flow", "investing_cash_flow",
                                              "financing_cash_flow", "cash_fx_effect")))
                        self.assertEqual(obs["depreciation_amortization"]["source"]["source_page"], "213")
                        if period == "2025-12-31":
                            expected = {"revenue": "7145768000", "net_income": "1596919000",
                                        "net_income_consolidated": "1599516000", "assets": "9628352000",
                                        "inventory": "1113904000", "goodwill": "785182000",
                                        "cash_and_equivalents": "1467711000", "cash_end": "1467711000",
                                        "depreciation_amortization": "661937000", "eps_basic": "8.97"}
                            for metric, value in expected.items():
                                self.assertEqual(obs[metric]["value"], value)
                            self.assertEqual(obs["cash_and_equivalents"]["scope"], "consolidated")
                            self.assertNotEqual(obs["cash_end"]["scope"], obs["cash_and_equivalents"]["scope"])
                        if period == "2023-12-31":
                            self.assertNotIn("assets", obs)
                            self.assertNotIn("inventory", obs)
                            self.assertNotIn("cash_and_equivalents", obs)
                    if cik == "0001395064":
                        obs = {x["metric"]: x for x in view["observations"]}
                        self.assertEqual(obs["eps_basic"]["unit"], "JPY/shares")
                        self.assertEqual(obs["net_income"]["scope"], "parent_attributable")
                        self.assertEqual(obs["net_income_consolidated"]["scope"], "including_noncontrolling")
                        for metric in ("capital_expenditure", "cash_change", "income_tax_expense"):
                            self.assertNotIn(metric, obs)
                        self.assertNotIn("free_cash_flow", view["derived"])
                        # Note 2: source figures rounded to JPY millions.
                        delta = int(obs["cash_end"]["value"]) - int(obs["cash_begin"]["value"])
                        flows = sum(int(obs[k]["value"]) for k in
                                    ("operating_cash_flow", "investing_cash_flow",
                                     "financing_cash_flow", "cash_fx_effect"))
                        self.assertLessEqual(abs(delta - flows), 1000000)
                        if period == "2026-03-31":
                            expected = {"revenue": "4505720000000", "net_income": "-152390000000",
                                        "net_income_consolidated": "-152125000000",
                                        "assets": "15511506000000", "inventory": "1396620000000",
                                        "goodwill": "5809010000000", "cash_end": "595054000000",
                                        "depreciation_amortization": "721127000000", "eps_basic": "-96.75"}
                            for metric, value in expected.items():
                                self.assertEqual(obs[metric]["value"], value)
                            self.assertEqual(obs["cash_and_equivalents"]["value"], obs["cash_end"]["value"])
                            self.assertNotEqual(obs["cash_and_equivalents"]["scope"], obs["cash_end"]["scope"])
                            self.assertIn("current_ratio", view["derived"])
                        if period == "2024-03-31":
                            self.assertNotIn("assets", obs)
                            self.assertNotIn("inventory", obs)
                    if cik == "0000718940":
                        obs = {x["metric"]: x for x in view["observations"]}
                        self.assertEqual(len(obs), 16)
                        self.assertEqual(obs["eps_basic"]["scope"], "ordinary_share")
                        self.assertEqual(obs["net_income_consolidated"]["scope"], "including_noncontrolling")
                        self.assertEqual(obs["equity"]["scope"], "parent_attributable")
                        self.assertEqual(obs["equity_including_noncontrolling"]["scope"], "including_noncontrolling")
                        self.assertEqual(int(obs["assets"]["value"]),
                                         int(obs["liabilities"]["value"]) + int(obs["equity_including_noncontrolling"]["value"]))
                        for withheld in ("cash_and_equivalents", "cash_begin", "cash_end",
                                         "cash_change", "cash_fx_effect", "capital_expenditure", "operating_income", "net_income"):
                            self.assertNotIn(withheld, obs)
                        self.assertNotIn("free_cash_flow", view["derived"])
                        self.assertEqual(obs["revenue"]["source"]["form"], "40-F")
                        if period == "2025-12-31":
                            self.assertEqual(int(obs["assets"]["value"]), 80165000000)
                            self.assertEqual(int(obs["revenue"]["value"]), 24468000000)
                            self.assertEqual(int(obs["net_income_consolidated"]["value"]), 6514000000)
                            self.assertEqual(obs["eps_diluted"]["value"], "6.79")
                            self.assertEqual(int(obs["financing_cash_flow"]["value"]), -4646000000)
                        else:
                            self.assertEqual(obs["revenue"]["source"]["observation_role"], "comparative")
                    if cik == "0000756894":
                        obs = {o["metric"]: o for o in view["observations"]}
                        from decimal import Decimal
                        v = {k: Decimal(o["value"]) for k, o in obs.items()}
                        self.assertEqual(len(obs), 22)
                        self.assertEqual(v["assets"], v["liabilities"] + v["equity_including_noncontrolling"])
                        self.assertEqual(v["cash_end"] - v["cash_begin"],
                                         sum(v[k] for k in ("operating_cash_flow", "investing_cash_flow",
                                                           "financing_cash_flow", "cash_fx_effect")))
                        self.assertEqual(v["cash_end"], v["cash_and_equivalents"])
                        self.assertNotEqual(obs["cash_end"]["scope"], obs["cash_and_equivalents"]["scope"])
                        self.assertEqual(obs["inventory"]["scope"], "current_inventory_only")
                        self.assertNotIn("operating_income", obs)
                        self.assertNotIn("capital_expenditure", obs)
                        self.assertNotIn("free_cash_flow", view["derived"])
                        self.assertTrue(all(o["source"]["form"] == "40-F" for o in obs.values()))
                        if period == "2025-12-31":
                            self.assertEqual(v["assets"], 51577000000)
                            self.assertEqual(v["equity"], 26557000000)
                            self.assertEqual(v["revenue"], 16956000000)
                            self.assertEqual(annual_reviewed_view(db, cik, period, "2026-08-10", currency)["status"],
                                             "reviewed_native_candidate_not_production")
                            for asof in ("2026-08-11", "2026-12-25"):
                                held = annual_reviewed_view(db, cik, period, asof, currency)
                                self.assertEqual(held["status"], "newer_unreviewed_vintage")
                                self.assertEqual(held["observations"], [])
                                self.assertEqual(held["derived"], {})
                                self.assertEqual(held["revision_notice"]["accession"], "0001193125-26-343857")
                        else:
                            self.assertEqual(v["assets"], 47626000000)
                            self.assertEqual(v["cash_end"], 4074000000)
                    views += 1
            self.assertEqual(total, 1120)
            self.assertEqual(views, 65)
            self.assertEqual(db.execute("SELECT count(*) FROM reviewed_filed_line").fetchone()[0], 1120)
            self.assertEqual(db.execute("SELECT count(*) FROM fact").fetchone()[0], 0)
            # Simulate an older candidate's cash scope. Loading the same pinned
            # bytes must fail atomically rather than duplicate an observation.
            db.execute("UPDATE reviewed_filed_line SET scope='consolidated' "
                       "WHERE cik='0000715153' AND metric='cash_end'")
            db.commit()
            raw = (root / "0000715153.json").read_bytes()
            with self.assertRaisesRegex(ValueError, "scope contract changed"):
                load_reviewed_batch(db, raw, "45e29b4de8d9c81be2af6b4995ce97b8939ab36c")
            self.assertEqual(db.execute("SELECT count(*) FROM reviewed_filed_line").fetchone()[0], 1120)



    def test_candidate_api_pinned_generation_and_legacy_rollback(self):
        from security_fundamentals_api import create_app
        from security_fundamentals_db import file_sha256, NORMALIZATION_VERSION
        from urllib.parse import urlencode

        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            cik, currency, digest, count = BATCHES[0]
            raw = (pathlib.Path(__file__).parent / "fixtures/reviewed_native_20261223" /
                   (cik + ".json")).read_bytes()
            batch = json.loads(raw)
            row = batch["rows"][0]
            end, filed = row["end_date"], row["filed"]

            def generation(reviewed):
                stage = root / ("reviewed.sqlite" if reviewed else "legacy.sqlite")
                db = connect(stage)
                try:
                    db.execute("INSERT INTO issuer VALUES (?,?,?,?,?)",
                               (cik, "Reviewed replay", "https://data.sec.gov/",
                                "2026-12-23", "fixture"))
                    db.commit()
                    if reviewed:
                        self.assertEqual(load_reviewed_batch(db, raw, digest)["added"], count)
                finally:
                    db.close()
                sha = file_sha256(stage)
                name = "fundamentals-" + sha + ".sqlite"
                stage.rename(root / name)
                manifest = dict(database=name, sha256=sha, bytes=(root / name).stat().st_size,
                                normalization_version=NORMALIZATION_VERSION,
                                source_revision="test-fixture", published_at="2026-12-23",
                                cache_issuer_denominator=1, counts={"issuers":1},
                                scope="candidate fixture, not production")
                m = name + ".json"
                (root / m).write_text(json.dumps(manifest))
                return m, sha

            legacy, legacy_sha = generation(False)
            native, native_sha = generation(True)
            self.assertNotEqual(legacy_sha, native_sha)

            def query(app, **overrides):
                params = dict(cik=cik, currency=currency, period_end=end, asof=filed)
                params.update(overrides)
                status = []
                result = json.loads(b"".join(app(
                    {"REQUEST_METHOD":"GET","PATH_INFO":"/v1/fundamentals/reviewed-native-annual",
                     "QUERY_STRING":urlencode(params)}, lambda s,h: status.append(s))))
                return status[0], result

            app = create_app(root, native)
            status, result = query(app)
            self.assertEqual(status, "200 OK")
            self.assertEqual(result["generation"]["sha256"], native_sha)
            self.assertEqual(result["data"]["status"], "reviewed_native_candidate_not_production")
            self.assertEqual(result["data"]["submissions_coverage"], "unverified")
            self.assertTrue(result["data"]["observations"])
            self.assertTrue(all(x["source"]["accession"] == row["accession"]
                                for x in result["data"]["observations"]))
            self.assertEqual(query(app, currency="USD")[1]["data"]["status"], "unavailable")
            prior = (dt.date.fromisoformat(filed) - dt.timedelta(days=1)).isoformat()
            self.assertEqual(query(app, asof=prior)[1]["data"]["status"], "unavailable")
            for bad in ({"frequency":"quarterly"}, {"currency":""}, {"period_end":"2099-01-01"}):
                self.assertEqual(query(app, **bad)[0], "400 Bad Request")
            status, rolled = query(create_app(root, legacy))
            self.assertEqual(status, "200 OK")
            self.assertEqual(rolled["generation"]["sha256"], legacy_sha)
            self.assertEqual(rolled["data"]["status"], "unavailable")
            self.assertEqual(query(app)[1]["generation"]["sha256"], native_sha)


    def test_snapshot_explicit_reviewed_inputs_and_rollback(self):
        import gzip
        import security_fundamentals_db as sf
        from security_fundamentals_api import create_app
        from urllib.parse import urlencode

        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            source = root / "source"
            (source / "companyfacts").mkdir(parents=True)
            cik, currency, digest, count = BATCHES[0]
            raw = (pathlib.Path(__file__).parent / "fixtures/reviewed_native_20261223" /
                   (cik + ".json")).read_bytes()
            row = json.loads(raw)["rows"][0]
            cache = {"cik": cik, "entity_name": "Test issuer identity",
                     "source_url": f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json",
                     "retrieved_at": "2026-12-23T00:00:00+00:00", "fields": {}}
            (source / "companyfacts" / (cik + ".json.gz")).write_bytes(
                gzip.compress(json.dumps(cache).encode()))
            dest = root / "snapshots"
            legacy = sf.publish_snapshot(source, dest, "legacy-fixture")
            candidate = sf.publish_snapshot(source, dest, "candidate-fixture",
                                            reviewed_inputs=([(raw, digest)], []))
            self.assertTrue(candidate["published"])
            self.assertNotEqual(candidate["sha256"], legacy["sha256"])
            self.assertEqual(candidate["reviewed_candidate"]["rows"], count)
            self.assertEqual(candidate["reviewed_candidate"]["capture_count"], 0)
            self.assertEqual(candidate["counts"], legacy["counts"])
            replay = sf.publish_snapshot(source, dest, "candidate-fixture",
                                         reviewed_inputs=([(raw, digest)], []))
            self.assertFalse(replay["published"])
            self.assertEqual(replay["sha256"], candidate["sha256"])
            self.assertEqual(replay["refresh"]["reviewed_rows_written"], 0)
            with self.assertRaises(ValueError):
                sf.publish_snapshot(source, dest, "missing-pins")
            with self.assertRaises(ValueError):
                sf.publish_snapshot(source, dest, "bad-pin",
                                    reviewed_inputs=([(raw+b" ", digest)], []))
            self.assertEqual(json.loads((dest/"current.json").read_text())["sha256"],
                             candidate["sha256"])

            # Synthetic submissions capture tests generation mechanics only.
            catalog = json.dumps({"cik": int(cik), "filings": {"recent": {
                "accessionNumber": [row["accession"]], "form": [row["form"]],
                "filingDate": [row["filed"]], "reportDate": [row["filing_period_end"]]
            }}}).encode()
            pins = ([(raw, digest)], [(catalog, git_blob_sha(catalog), "2026-12-23")])
            updated = sf.publish_snapshot(source, dest, "catalog-fixture", reviewed_inputs=pins)
            self.assertTrue(updated["published"])
            self.assertNotEqual(updated["sha256"], candidate["sha256"])
            self.assertNotEqual(updated["reviewed_candidate"]["input_fingerprint"],
                                candidate["reviewed_candidate"]["input_fingerprint"])
            self.assertEqual(updated["reviewed_candidate"]["capture_count"], 1)
            self.assertEqual(updated["reviewed_candidate"]["rows"], count)
            with self.assertRaises(ValueError):
                sf.publish_snapshot(source, dest, "lost-catalog",
                                    reviewed_inputs=([(raw, digest)], []))
            self.assertEqual(json.loads((dest/"current.json").read_text())["sha256"],
                             updated["sha256"])

            def query(manifest):
                app = create_app(dest, manifest["database"] + ".json")
                status = []
                payload = json.loads(b"".join(app({
                    "REQUEST_METHOD": "GET", "PATH_INFO": "/v1/fundamentals/reviewed-native-annual",
                    "QUERY_STRING": urlencode(dict(cik=cik, currency=currency,
                        period_end=row["end_date"], asof=row["filed"]))
                }, lambda s,h: status.append(s))))
                self.assertEqual(status, ["200 OK"])
                self.assertEqual(payload["generation"]["sha256"], manifest["sha256"])
                return payload["data"]
            self.assertEqual(query(legacy)["status"], "unavailable")
            self.assertEqual(query(candidate)["status"], "reviewed_native_candidate_not_production")
            self.assertEqual(query(updated)["status"], "reviewed_native_candidate_not_production")


    def test_submissions_coverage_requires_exact_filing_metadata(self):
        from security_fundamentals_reviewed_lines import load_submission_catalog, validate
        cik, currency, digest, _ = BATCHES[0]
        raw = (pathlib.Path(__file__).parent / "fixtures/reviewed_native_20261223" /
               (cik + ".json")).read_bytes()
        batch = json.loads(raw)
        row = batch["rows"][0]
        # A comparative observation must match the report's actual fiscal end.
        end, filed = row["end_date"], row["filed"]
        self.assertNotEqual(end, row["filing_period_end"])
        batch["rows"][1]["accounting_standard"] = "inconsistent basis"
        changed = json.dumps(batch).encode()
        with self.assertRaisesRegex(ValueError, "inconsistent accession metadata"):
            validate(changed, git_blob_sha(changed))
        with tempfile.TemporaryDirectory() as tmp:
            db = connect(pathlib.Path(tmp) / "reviewed.sqlite")
            self.addCleanup(db.close)
            db.execute("INSERT INTO issuer VALUES (?,?,?,?,?)",
                       (cik, "Reviewed replay", "https://data.sec.gov/", "2026-12-23", "fixture"))
            db.commit()
            load_reviewed_batch(db, raw, digest)

            def capture(report_date):
                payload = json.dumps({"cik": int(cik), "filings": {"recent": {
                    "accessionNumber": [row["accession"]], "form": [row["form"]],
                    "filingDate": [filed], "reportDate": [report_date]
                }}}).encode()
                load_submission_catalog(db, payload, git_blob_sha(payload), "2026-12-23")

            def view():
                return annual_reviewed_view(db, cik, end, filed, currency)

            capture("")
            self.assertEqual(view()["submissions_coverage"], "unverified")
            capture(row["filing_period_end"])
            self.assertEqual(view()["submissions_coverage"], "pinned_recent_window")
            capture(end)
            self.assertEqual(view()["status"], "conflicting_submission_metadata")
            self.assertEqual(view()["submissions_coverage"], "unverified")
            self.assertEqual(view()["observations"], [])

    def test_cross_capture_nonannual_metadata_conflicts(self):
        from security_fundamentals_reviewed_lines import load_submission_catalog
        for cik, currency, digest, _ in BATCHES:
            raw = (pathlib.Path(__file__).parent / "fixtures/reviewed_native_20261223" /
                   (cik + ".json")).read_bytes()
            row = json.loads(raw)["rows"][0]
            filed, end, report = row["filed"], row["end_date"], row["filing_period_end"]
            accession = row["accession"]
            for conflict_form, conflict_date in (("6-K", filed), (row["form"], "2026-12-23")):
                with self.subTest(cik=cik, form=conflict_form, date=conflict_date):
                    with tempfile.TemporaryDirectory() as tmp:
                        db = connect(pathlib.Path(tmp) / "reviewed.sqlite")
                        try:
                            db.execute("INSERT INTO issuer VALUES (?,?,?,?,?)",
                                       (cik, "Reviewed replay", "https://data.sec.gov/", "2026-12-23", "fixture"))
                            db.commit()
                            load_reviewed_batch(db, raw, digest)

                            def capture(acc, form, filing_date, report_date):
                                payload = json.dumps({"cik": int(cik), "filings": {"recent": {
                                    "accessionNumber": [acc], "form": [form],
                                    "filingDate": [filing_date], "reportDate": [report_date]
                                }}}).encode()
                                return load_submission_catalog(db, payload, git_blob_sha(payload), "2026-12-23")

                            def view():
                                return annual_reviewed_view(db, cik, end, filed, currency)

                            capture(accession, "", filed, "")
                            self.assertEqual(view()["submissions_coverage"], "unverified")
                            capture(accession, row["form"], filed, report)
                            self.assertEqual(view()["submissions_coverage"], "pinned_recent_window")
                            result = capture("0000000000-26-999999", "6-K", filed, report)
                            self.assertEqual(result["annual_notices"], 0)
                            self.assertEqual(result["metadata_notices"], 1)
                            self.assertEqual(view()["status"], "reviewed_native_candidate_not_production")
                            self.assertEqual(view()["submissions_coverage"], "pinned_recent_window")
                            capture(accession, conflict_form, conflict_date, report)
                            self.assertEqual(view()["status"], "conflicting_submission_metadata")
                            self.assertEqual(view()["submissions_coverage"], "unverified")
                            self.assertEqual(view()["observations"], [])
                        finally:
                            db.close()


    def test_canadian_annual_form_contract_synthetic_only(self):
        """40-F compatibility rehearsal; this does not admit real Canadian data."""
        from security_fundamentals_reviewed_lines import load_submission_catalog
        cik, currency, digest, count = BATCHES[0]
        raw = (pathlib.Path(__file__).parent / "fixtures/reviewed_native_20261223" /
               (cik + ".json")).read_bytes()
        batch = json.loads(raw)
        for row in batch["rows"]:
            row["form"] = "40-F"
        synthetic = json.dumps(batch).encode()
        row = batch["rows"][0]
        filed, end, report, accession = (row["filed"], row["end_date"],
                                          row["filing_period_end"], row["accession"])
        with tempfile.TemporaryDirectory() as tmp:
            db = connect(pathlib.Path(tmp) / "reviewed.sqlite")
            try:
                db.execute("INSERT INTO issuer VALUES (?,?,?,?,?)",
                           (cik, "Synthetic form rehearsal", "https://data.sec.gov/", "2026-12-23", "fixture"))
                db.commit()
                self.assertEqual(load_reviewed_batch(db, synthetic, git_blob_sha(synthetic))["added"], count)
                self.assertEqual(load_reviewed_batch(db, synthetic, git_blob_sha(synthetic))["added"], 0)
                self.assertEqual(db.execute("SELECT count(*) FROM fact").fetchone()[0], 0)

                def capture(acc, form, date):
                    payload = json.dumps({"cik": int(cik), "filings": {"recent": {
                        "accessionNumber": [acc], "form": [form],
                        "filingDate": [date], "reportDate": [report]
                    }}}).encode()
                    return load_submission_catalog(db, payload, git_blob_sha(payload), "2026-12-23")

                self.assertEqual(capture(accession, "40-F", filed)["annual_notices"], 1)
                view = annual_reviewed_view(db, cik, end, filed, currency)
                self.assertEqual(view["status"], "reviewed_native_candidate_not_production")
                self.assertEqual(view["submissions_coverage"], "pinned_recent_window")
                self.assertTrue(all(o["source"]["form"] == "40-F" for o in view["observations"]))
                tomorrow = (dt.date.fromisoformat(filed) + dt.timedelta(days=1)).isoformat()
                self.assertEqual(capture("0000000000-26-999999", "40-F/A", tomorrow)["annual_notices"], 1)
                self.assertEqual(annual_reviewed_view(db, cik, end, filed, currency)["status"],
                                 "reviewed_native_candidate_not_production")
                self.assertEqual(annual_reviewed_view(db, cik, end, tomorrow, currency)["status"],
                                 "newer_unreviewed_vintage")
                capture(accession, "20-F", filed)
                self.assertEqual(annual_reviewed_view(db, cik, end, filed, currency)["status"],
                                 "conflicting_submission_metadata")
            finally:
                db.close()
