# Capital Signal executive project registry
Owner directive: 2026-11-29. All agents consult this registry before work. Assignments below are planned, not verified operational status.

| Priority | Workstream | Responsible | Acceptance evidence | Status |
|---|---|---|---|---|
| P0 | Production continuity, dashboards, telemetry | Supervisor / ChatGPT / Claude | Public smoke tests, authenticated private checks, rollback evidence | Audit pending |
| P1 | Current SEC ownership | ChatGPT / GitHub Actions | Unique accession counts by discovered/downloaded/archived/parsed/normalized/validated; coverage denominator and freshness | Audit pending |
| P2 | Investor intelligence | ChatGPT / Claude | Validated incremental profiles, EAUM, turnover, style, orientation, fund data | Audit pending |
| P3 | Security ownership | ChatGPT / Claude | NVIDIA then major holdings, source-linked deduplicated positions | Audit pending |
| P4 | Fundamentals and modeling | ChatGPT / Claude | Universe coverage, benchmark matching, reproducible models | Audit pending |
| P5 | Historical ownership | GitHub Actions / ChatGPT | June 2026, September 2025, December 2025, March 2026 in order; independent of current processing | Audit pending |
| P6 | Additional products and research | Gemini / Perplexity / ChatGPT | Source-linked publications, datasets and tested products; existing publications continue independently | Audit pending |

## Operating rules
Supervisor independently verifies evidence; no completion based solely on successful runs or self-report. Claude reviews high-risk engineering; Gemini owns publications; Perplexity researches free public datasets; GitHub Actions executes; Cloudflare delivers and authenticates. Reassign based on verified performance. Separate substantial changes into branches; preserve screenshots, HTML, styling, dependencies, code and last working version. Test in isolation, review security and regressions, verify dependencies and rollback, smoke-test production, roll back material regressions. Public dashboard read-only. No spending, external accounts, outreach, agreements, legal formation, regulated activities, credential exposure, visibility changes or unauthorized DNS changes.

## Autonomous failure recovery and accountability
All project chats, agents, scheduled automations, GitHub Actions, Cloudflare workers and infrastructure processes follow [AUTONOMOUS_FAILURE_RECOVERY.md](AUTONOMOUS_FAILURE_RECOVERY.md). Retry transient failures automatically with bounded backoff and limits; diagnose persistent failures from logs/dependencies/permissions/resources/configuration/code; fix within authorized constraints; verify durable data growth, integrity and downstream functionality; prevent recurrence; and continue unrelated work. Record each failure, root cause, corrective action and verified recovery in this registry, project-registry.json and applicable dashboards. Retrieval failure is never completion. Escalate only for a concrete unavailable permission/credential, spending, owner decision or out-of-scope action.

## Required operational records
For each assignment record owner, priority and queue order, initiation/start dates, state, verified completion percent, last durable progress, rate, ETA, completion date, dependencies, blockers, last successful execution, failures, evidence and links. Unknown values remain unknown. Keep verified deliverable, failure, coverage and agent performance logs. Worker monitoring distinguishes execution from durable progress; bounded retries/backoff, rate limits, deduplication and conflict prevention. Routine deterministic checks: 15-minute health, hourly freshness, four-hour dependencies, 6 AM/PM ET reporting, weekly audit, each-deployment checks. Alert only material events and unavoidable owner decisions.

## Initial audit
Repository access confirmed by supervisor tool on 2026-11-29; reported visibility public, default branch main, push permission true. No visibility change authorized or performed. Dashboard reachability, workflow state, dataset counts and private migration effects remain unverified. Next: inspect workflows and durable manifests, verify public/private delivery, isolate P1 from P5, reconcile registry with evidence. Do not infer production failure from an unavailable verification tool.

## P0 incident — 2026-12-02
Owner continues to receive Forbidden. [December 1 deployment](https://github.com/cstrohwork/aibank/actions/runs/46653530308) passed 11 tests and deployed Worker version at 100%; authenticated access remains unverified. Migration automation expired before acceptance; re-enabled hourly without fixed expiry. [Read-only diagnostic](https://github.com/cstrohwork/aibank/actions/runs/46872120559) confirmed anonymous private requests redirect to Access (302), issuer keys reachable (200), expected audience and administrator binding present on Worker, but no exact matching Access application found on first page. [Expanded diagnostic](https://github.com/cstrohwork/aibank/actions/runs/46872230212) checks wildcard and audience matches, policy identity comparison and public canonical redirect. No security or production authentication change; incident open pending root cause and authenticated smoke test. See #21.

## CS-10 · ESG and sustainability disclosures (P6)

The environmental disclosure pilot starts with six issuer-reported measures across Apple, Google and Microsoft. A dedicated GitHub Actions workflow checks issuer report availability daily and publishes a dated checkpoint for both worker dashboards. Metrics are curated from issuer sources. Pilot coverage and latest source-check outcomes are reported on the dashboards.

## CS-11 · Investor sustainability

The issuer lookup connects a dated source review to disclosed fund positions and distinguishes the fund's security-selection rules, manager-level policies and stewardship. Expansion should join security identifiers and dated N-PORT positions to fund mandates and manager identities. N-PX can add proposal-level voting evidence where the reporting fund and voting authority are resolved.

Company disclosures are a separate modeling input. Normalize emissions by scope, Scope 2 accounting method, reporting period and organizational boundary. Normalize water withdrawal and consumption separately, with units, geography and source context. The M&A model should compare stand-alone and combined baselines by metric and aligned period, with boundary adjustments, identified double-counting, and pro forma assumptions visible. Missing inputs remain missing rather than being treated as zero. Portfolio analysis can reuse normalized issuer metrics once holdings coverage, weighting and attribution rules are documented.
