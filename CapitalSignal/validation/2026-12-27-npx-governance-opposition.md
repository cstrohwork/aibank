# N-PX governance opposition and activism signal — isolated pilot

**Scope:** Additive views, bounded read-only export, two analytics pages, and regression tests. Parent: participation branch commit `0d56b58e248e4ee98f8530a1009d5b475cdd147d`. No production migration, scheduled worker, deployment, spending, or January ownership/fundamentals changes. This is the issue #52 / #62 governance evidence integration; the existing 13D monitor is not modified. Independent integration/release review remains required.

## Metric contract

- **Against proposal:** explicit AGAINST share opportunities divided by reconciled cast share opportunities on applicable (non-frequency) ballots. Abstain and withhold are cast but not AGAINST. Frequency choices receive no binary opposition rate.
- **Against management:** explicit AGAINST management share opportunities divided by shares with explicit FOR/AGAINST management alignment.
- **Management alignment:** explicit FOR management share opportunities divided by that same management denominator. The latter two sum to 100% when this denominator is positive.
- SEC Form N-PX Item 1(l), https://www.sec.gov/files/formn-px.pdf, asks whether the vote was for or against management's recommendation. The XML field `managementRecommendation` is reported alignment; do not compare it to `howVoted` or infer management's recommendation. NONE and missing/unrecognized alignment remain separate.
- Management coverage = known management alignment / reconciled cast shares; it is not total proposal coverage, record-date eligibility, market share, or issuer turnout. Separate proposal counts and denominators expose omissions; a partial sample is never treated as full coverage. All zero-denominator rates are NULL; true measured zero is distinct.
- Annual views preserve the existing original-only/unparsed/amendment gate and report period/reporting CIK/report type. No joint filer, fund-series, related manager or issuer-wide rollup. Topic membership can overlap. Share sums are approximate SQLite REAL aggregates over repeated proposal opportunities; original decimal text is retained per proposal/split. Do not interpret sums as unique held shares.
- Activism analytics expose historical management dissent observed / no dissent in covered votes / unavailable. No score, ownership inference, campaign attribution, coordination, or probability; requires independent point-in-time campaign, ownership and fundamental evidence and a validated model.

## SEC source witnesses

Both official submissions index snapshots showed exactly one 2026 N-PX original for the relevant CIK (no 2026 amendment shown), filed August 28, 2026, report period June 30, 2026. Both are institutional manager voting reports covering Section 14A say-on-pay, not comprehensive mutual-fund voting records.

| Reporting CIK | SEC original | SHA-256 | Reported / reconciled / unresolved |
|---|---|---|---|
| 0001422848 – Capital Research Global Investors | [0001104659-26-102965](https://www.sec.gov/Archives/edgar/data/1422848/000110465926102965/0001104659-26-102965.txt) | 9262fe41db6a808b168a72287f28a0a7aaecb6916a179de28053c7466b11209a | 404 / 378 / 26 |
| 0001422849 – Capital World Investors | [0001104659-26-102967](https://www.sec.gov/Archives/edgar/data/1422849/000110465926102967/0001104659-26-102967.txt) | ec3419953290c65b8cd986c18b4167632eb7a50bf7023de784bd2d43fdd9ed40 | 514 / 474 / 40 |

Local parse transactions: both accepted, 918 annual proposal rows, 852 reconciled, 66 unresolved directions excluded from metrics; integrity_check OK, foreign_key_check empty. 100% management coverage of reconciled cast shares for these two report samples (not 100% record coverage). Reconciled proposal rates:

| Issuer | Reporting manager | Source ordinal | Exact voted shares | Against proposal | Against management | Alignment |
|---|---|---:|---:|---:|---:|---:|
| NVIDIA | CRGI | 399 | 193686376.972067 | 0% | 0% | 100% |
| NVIDIA | CWI | 507 | 134531278.619141 | 0% | 0% | 100% |
| Keurig Dr Pepper | CRGI | 382 | 537778.218001 | 0% | 0% | 100% |
| Keurig Dr Pepper | CWI | 486 | 98175673.577434 | 0% | 0% | 100% |
| Tesla | CRGI | 30 | 8995262.354703 | 100% | 100% | 0% |
| Tesla | CWI | 36 | 45879256.403909 | 100% | 100% | 0% |

These are one covered say-on-pay ballot per reporting investor/issuer, not issuer-wide totals. Investor-level weighted rates across each admitted filing: CRGI 11.3969% against proposal and management; 88.6031% alignment (378/404 reconciled). CWI 18.8144%, 18.8144%, 81.1856% (474/514 reconciled).

## Reproduce and release gates

`python -m unittest discover -s tests -v`: 45 tests pass, including nine new opposition tests. `node tests/test_npx_opposition_ui.cjs`: passes DOM-contract checks (scope filters, linked source, signal statuses and failed export), `node --check CapitalSignal/corpgov/opposition.js`: passes. Real browser rendering was attempted but the installed Chromium launcher lacks its executable; no visual/browser QA claim. A browser-level check is still required before production.

The scoped export is generated from the locally verified SQLite source:

```sh
python scripts/npx_governance_export.py --db opposition-pilot.sqlite --period 2026-06-30 \
  --investor cik:0001422848 --investor cik:0001422849 \
  --security cusip:67066G104 --security cusip:49271V100 --security cusip:88160R101 \
  --out CapitalSignal/corpgov/opposition-pilot.json
```

The database source can be rebuilt from retained SEC originals and submissions snapshots. The pages consume this static, explicitly bounded pilot export, not a live database or full market. To release: review the parent participation migration and this additive schema, verify classification backfill across admitted archives, resolve outstanding annual amendment gates, benchmark full-market queries/indexes, generate scoped data from reviewed database, test live rendering, review deployment independently. Read-only pilot file generation does not modify deployment workflows.

The December 24 three source reconciliation exceptions (HC Capital Trust, SouthState Bank Corp, Knott David M Jr) remain held; no reinterpretation as not voted, no force-reconciliation. See participation validation and retained original reconciliation evidence.
