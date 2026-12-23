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


## CS-12 · SEC ingestion and four-product expansion

Owner approved queue entry on December 3, 2026. Status: **queued**, not running or verified complete. Owner: ChatGPT / Executive Supervisor. Coverage and completion percentage remain unknown pending audit. Preserve all existing P0–P7 deadlines.

| Segment | Current-data pilot | Later enrichment |
|---|---|---|
| Company intelligence | Company Facts, submissions, 10-K/10-Q, selected 8-K and exhibits; searchable financial/event pages | Notes, segments, custom tags and foreign issuer depth |
| Investor intelligence | Current 13F/amendments, significant ownership, existing N-PX and sustainability commitments | N-PORT with fund identity reconciliation; ADV and N-CEN |
| Capital markets | Registrations, prospectuses, financing 8-K; issuer-linked offering tracker | Form D, then Regulation A and crowdfunding |
| M&A intelligence | Deal 8-K/exhibits, merger proxies, S-4/F-4, tender offers and 13E-3; buyer/target and shareholder links | Agreement extraction and advanced combined scenarios |

Sequence: audit/reuse existing collectors and Drive datasets → shared entity and filing foundations → scoped product views → expand current coverage → broad history. Use shared rate limits, accession deduplication, amendment lineage and independent parsing queues. Discover, archive, parse, normalize, validate and publish are distinct stages.

New broad historical backfills wait until existing P0–P7 release commitments complete; retain bounded existing P5 ownership work and minimum periods required for committed comparisons. Standalone market microstructure and broad regulatory intelligence are outside initial scope.

Acceptance: defined pilot denominator, source-linked validated records, dated freshness, search/drilldown/export checks, reproducible calculations and production smoke tests. Dashboard must show unknown metrics as unknown. No ingestion completion is claimed by this queue addition.

**End-of-week review: Friday December 4, 2026, 6 PM ET**, included in existing Capital Signal Executive Review. Report verified output and 12/24-hour durable changes, blockers, dependencies and next actions even if unchanged. A separate task could not be created because the scheduled-task limit was reached; the existing executive task was successfully extended.

## Shared pilot issuer · Keurig Dr Pepper

Through December 31, 2026, include Keurig Dr Pepper (KDP, CIK 0001418135) alongside existing test issuers for every issuer-facing initiative. Investor Sustainability uses dated Form N-PORT filings for position size, equity exposure, security counts, and position change.

### Investor Sustainability publication recovery

GitHub Pages run [47404926821](https://github.com/cstrohwork/aibank_public/actions/runs/47404926821) failed to deploy. The retry found two artifacts with the same name. The publisher now uses an attempt-specific artifact name for upload, readiness checks, and deployment. Verify the custom-domain page and ESG holdings payload after deployment.


## P0 private dashboard access recovery — 2026-12-22 ET

**Verified:** the authorized administrator browser session rendered the live private Worker Dashboard after deployment, instead of HTTP 403. Access policy tester approved the sole administrator; the Worker audience and administrator digest were correct. Live diagnostics isolated a certificate-fetch exception. The pinned Worker runtime date (2026-11-24) did not support `redirect: "error"` without a compatibility flag. [PR #106](https://github.com/cstrohwork/aibank/pull/106) uses receiver-safe fetch and `redirect: "manual"`, rejecting non-OK responses without following redirects; all 14 tests passed, including invalid assertions and 3xx rejection. [Verified branch deployment](https://github.com/cstrohwork/aibank/actions/runs/51222969798). The fix is merged into main; the previous version remains retained for rollback. No credential, Access policy, DNS, or repository visibility changes. This resolves the private-login incident, not broader P0 telemetry, data coverage, or live anonymous post-release checks.


## CS-13 · P0 commercial access and release security (2026-12-22 ET)

Independent engineering lane; preserve P0 administrator access, ownership/fundamentals processing and publications. [Assignment #108](https://github.com/cstrohwork/aibank/issues/108) · [Isolated draft PR #109](https://github.com/cstrohwork/aibank/pull/109). 12 candidate source files read back from the branch and matched local contents; nine generated-token / SQLite / mocked-provider regression tests pass, portal syntax passes. No production deployment or customer account activated. Release remains gated by provider authorization, independent security review, actual private backend/data configuration and approved cutover, real provider billing/login tests, direct-origin and tenant isolation checks, backups/rollback and live product/regression verification. No secrets or sensitive findings are recorded here. Completion notifications only after all gates pass.

**2026-12-22 ET independent candidate recheck:** [review evidence](https://github.com/cstrohwork/aibank/issues/108#issuecomment-7977061543) · [draft revision](https://github.com/cstrohwork/aibank/commit/59df73bd65623f7a0f1a10dc359b099db278748e) · [exact-head CI](https://github.com/cstrohwork/aibank/actions/runs/51232259426). 18/18 branch blobs exactly matched; 16/16 isolated regression tests passed (up from 9), including a temporary fixture backup and restore. Locked dependency installation, advisory checks (zero findings reported) and three-file portal build verified. Public home, ownership, fundamentals, daily, weekly and worker dashboard returned HTTP 200 with expected titles; anonymous admin dashboard redirected (302); authenticated administrator and live customer acceptance not independently verified. Earlier health run had a known inherited fundamentals fixture failure already handled by #84/#105; no edits to that lane. No provider, account, payment, production, DNS or visibility changes. Approved customer API origin, test identities, provider configuration, private serving/storage and actual release gates remain unverified. No percentage or completion claim.


## Owner override — December 22, 2026 ET

Priority: preserve P0/P1/core releases; accelerate historical firm/fund ownership from portfolio date 2025-12-31, international ownership and international fundamentals as independent lanes. Defer older historical work and make investor sustainability, sustainable fund intelligence and issuer sustainability the final three discretionary initiatives; activism does not wait for sustainability. See [#21](https://github.com/cstrohwork/aibank/issues/21).

UK registrar monthly positions are an explicit acquisition source where accessible and licensed for the intended use, distinct from TR-1 threshold notices and complete fund disclosures; preserve reporting frequency and registered/beneficial/nominee distinctions. No spending or private access assumed. International positions integrate via #75 canonical identities after validation; international fundamentals remain in #84 standalone database.

Ownership contract: distinct portfolio/as-of date, first public position filing, latest position-specific public update date, optional sourced effective date, acceptance timestamps and immutable revisions. Test point-in-time and latest-restated queries and avoid look-ahead or reporting-date/transaction-date substitution.

Worker schedules: active centralized database engineering assignment amended; paused international ownership and global fundamentals engineering schedules enabled. Activation is not evidence of completed acquisition or production deployment. Historical Jan 15; international fundamentals Jan 26; international ownership Jan 29; joint production QA and acceptance Jan 31, 2027. Source inventory/coverage denominators freeze Jan 5. All delivery dates are owner-directed targets contingent on measured throughput and defined accessible scope.


## January 31 joint delivery allocation

Five active hourly schedules: Centralized Database Engineering (historical/canonical integration); International Ownership Worker (public/authorized international acquisition); Global Fundamentals Worker (international standalone acquisition); Security Fundamentals Database (standalone release integration); Global Data Completion Watch (independent QA/recovery and completion-only alert). Preserve current processing and security, reuse existing databases and sources; no duplicate writers or proprietary data access assumptions. Report actual durable row counts, tested query and coverage evidence in the dashboards and [#21](https://github.com/cstrohwork/aibank/issues/21). Jan 30–31 production acceptance checks, not automatic completion.


## Executive recovery checkpoint — December 22, 2026, 10:20 PM ET

Independent browser audit: public and authenticated private dashboards rendered. Published public checkpoint at 10:10 ET: 29,866/29,866 discovered quarter investor submissions archived, 20,543 position forms parsed, one normalization error; 117 D1 pilot positions, separate full-market artifact 3,434,368 firm + 607,439 fund positions, 4,145 normalized issuer read views, 9,487/9,487 cached profiles generated. These are bounded stage counts, not final acceptance. Historical retry [51232138594](https://github.com/cstrohwork/aibank/actions/runs/51232138594) reached acquisition; no new durable records claimed yet. Fundamentals build 51226674648 failed at 633,170,781 bytes against reviewed 600,000,000-byte projection budget; retain cap and verify subsequent compact release rather than bypassing gate. [Audit #21](https://github.com/cstrohwork/aibank/issues/21#issuecomment-7977569975).

- Public telemetry: [#115](https://github.com/cstrohwork/aibank/pull/115) merged exact tested source (correct archive numerator, pending state and workflow links). Reviewed mirror [51235536612](https://github.com/cstrohwork/aibank/actions/runs/51235536612) running; public deployment not yet verified.
- Private Access: authenticated browser independently rendered at 10:15 ET, no Forbidden. Private template parity still defective. [#116](https://github.com/cstrohwork/aibank/pull/116) main-only auto deploy guard merged. [#118](https://github.com/cstrohwork/aibank/pull/118) isolated draft candidate generates private view from reviewed source, fixes nav and data mappings and adds two fixed authenticated read-only public metadata routes; 16/16 tests and five exact branch blob readbacks passed. No private parity release or policy change; independent security review and live smoke required.
- CS-13 candidate CI root cause: canceled full checkout at 75,177/305,881 paths. Sparse-checkout fix `38ae12462fb5a1b810e8a1e935a91aebd2dd3fcb` preserved tests and read-only permission, and exact-head [51235604377](https://github.com/cstrohwork/aibank/actions/runs/51235604377) passed all steps. [#108 recovery](https://github.com/cstrohwork/aibank/issues/108#issuecomment-7977585788). Actual commercial login, approved test billing, private storage/origin and production release remain outstanding. No spend, new account, auth policy, visibility or DNS changes. Existing completion watches remain enabled; no routine owner notification.


## Global Data Completion Watch independent release QA — December 22, 2026, 11:54 PM ET

Consolidated dashboard [#120](https://github.com/cstrohwork/aibank/pull/120) independently verified on both actual live canonical URLs. Public publisher [51239891167](https://github.com/cstrohwork/aibank/actions/runs/51239891167), destination Pages [51240846229](https://github.com/cstrohwork/aibank_public/actions/runs/51240846229), and authenticated private Worker [51239891179](https://github.com/cstrohwork/aibank/actions/runs/51239891179) succeeded. Rendered tables have exactly matching 34 rows, ranks 1–34, eight columns, all Jan 5/15/26/29/31 gates and sustainability ranks 32–34. Three unknown initiation values are labeled Unconfirmed; unknown completion dates remain TBD. Static rank 7 4,145 count lags public 5,889 projection; full private CORS/telemetry/nav parity is still #118. Shared path table corrections handed to current #118/#122 writers; no competing template write. Consolidated display notification only, not data acceptance; preserve previous milestone notification dedupe.

Historical recovery: exact logs of 51234498462 and 51247586969 identify stale pre-override quarterly regression fixture. Independent focused suite 3/3 passed against exact main selector and shard writer; [#123](https://github.com/cstrohwork/aibank/pull/123) test-only merged ba1aea838f17dc30bfd00518505e90bf084b868a, final blob verified. Main [51250779942](https://github.com/cstrohwork/aibank/actions/runs/51250779942) pending. No backfill recovery declared: durable status at 22:33 ET reports Q2 *filing-window* investor archive 4,768/35,459 (30,691 pending), current-quarter 30,094/30,094, 20,733 parsed and one normalization error. Not proof of four portfolio date coverage. #121 exact-head job 158281159979 also failed two TIMESTAMPTZ reads because pytz unavailable; owning lane asked to fix/test. #122 reverted the owner-approved selector and modified shared workflow; QA converted it to draft and required removal of unrelated changes. No canonical writes or duplicated acquisition.

International scope remains pending: UK TR-1 1 staged threshold position, EAPF workbook blocked, no confirmed fund-provider or registrar coverage or parent rollups; TSMC stage 52 candidates held for provenance/native-unit correction per #84. Jan 5 denominator freeze, Jan 15 historical, Jan 26 international fundamentals, Jan 29 international ownership, Jan 30–31 joint production regression and acceptance remain targets, not verified ETAs. [Evidence and handoff #21](https://github.com/cstrohwork/aibank/issues/21#issuecomment-7979946702). No owner-only decision; retain current production and no spend, accounts, outreach, DNS/visibility or authentication changes.


## Accelerated release recovery — December 23, 2026, 12:53 AM ET

[#122](https://github.com/cstrohwork/aibank/pull/122) merged UK acquisition/staging; it also mistakenly flipped the owner-approved historical priority and ran green against an obsolete fixture lacking #123. Post-merge [health 51254526291](https://github.com/cstrohwork/aibank/actions/runs/51254526291) failed the exact priority regression. [#125](https://github.com/cstrohwork/aibank/pull/125) restored the one-line #113 selector (current → June → March → December → deferred September 2025), 3/3 targeted tests and exact merged readback at `234b20a0fe2c1d7a63d569d917a3e9f409f9d96d`. Require base-aligned/merged-candidate shared tests and approved scope before release. Existing serialized backfill 51251920623 reached derived rebuild; no duplicate dispatch. Committed archive 180,858 → 181,281 (+423), Q2 investor *filing-window* archive 4,768 → 5,191/35,459, pending 30,268; not four portfolio-date acceptance. Current quarter 30,094/30,094, 20,733 parsed and one error. Earlier #123 health 51250779942 passed; #125 end-to-end recovery pending. Corrected #121 exact-head [CI 51251202070](https://github.com/cstrohwork/aibank/actions/runs/51251202070) passed, still private/draft; no hosted history acceptance.

International ownership #122 staged one official threshold record; EAPF workbook blocked and permitted registrar/market denominators, canonical IDs/rollups and production read contract remain pending. International fundamentals #124 candidate native-unit bridge [CI 51259335885](https://github.com/cstrohwork/aibank/actions/runs/51259335885) passed selected tests, acquisition/retention skipped, broader health pending. 52 TSMC reviewed lines corrected to source pages; actual bridge integration and native/coverage/rollback read checks pending. No worldwide or production-complete claims.

Shared consolidated table correction: #122 changed public rank 11 but incorrectly attributed that ownership status to fundamentals rank 10 in registry and did not update private table. Correct rank statuses/5,889 cached issuer projection (exact current main/mirror manifest); all 34 rows, milestone dates, sustainability ranks and all eight columns preserved. Three null initiation dates render TBD; other unestablished dates retained. The shared block is identical in public and private candidate sources, full #118 private telemetry/navigation work remains separate. Live rollout not yet verified. [Recovery and QA evidence](https://github.com/cstrohwork/aibank/issues/21#issuecomment-7981329846). Prior dashboard completion notifications already delivered, no repeat. All three data initiatives remain open; no owner-only decision.
