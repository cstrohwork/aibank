# Capital Signal continuity and private migration — December 1, 2026

Owner: Executive Supervisor (registry #21). Scope: P0 uptime, P1 durable workers, then security/private-repository transition. No spending, DNS change, repository visibility change, credential exposure, or public restart API is authorized by this plan.

## P0 — Preserve the last verified public deployment

- Treat `cstrohwork/aibank_public` as the reviewed public-output destination and `cstrohwork/aibank` as source. **Do not move a custom domain or change GitHub Pages source settings until the preview is independently validated.**
- Keep the last successful public mirror deployment intact when a new validation, Pages sync, or data build fails. Never delete the working site in response to an ingestion failure.
- Run the lightweight `site-availability.yml` probe on a staggered 15-minute best-effort schedule and on demand; it does not check out the enormous source repository. Require HTTP 200 for the public homepage, dashboard, daily, and weekly. Require anonymous private requests to produce a challenge (302/303/307/308/401/403), not HTTP 200. Private login success must be separately tested; do **not** infer it from the challenge.
- Archive the probe's timestamped HTTP/latency diagnostics. Display verified last success, failure, and public/private freshness in dashboard telemetry; never substitute workflow success for URL availability.
- Gate a release on reviewed allowlist, excluded secrets, valid HTML/JSON references, exact artifact inventory, and post-deployment HTTP/status/hash smoke tests. A missing investor `discover.json` blocks the new release, not the existing site.
- The current publisher describes >2 GB and >160,000 files. Until a tested lean delivery strategy is ready, **do not** trigger a full public-site redeploy for every raw SEC checkpoint or every generated profile. Keep reviewed content releases independent of ingestion.
- Preserve dated visual backups of site **design** changes. Never have routine data-only commits trigger Playwright installation and screenshots.

Rollback: retain the last working `aibank_public` commit and Pages run ID, plus original DNS and Worker route records. If a staged release fails, stop publication and leave current public deployment unchanged. If a newly deployed release regresses, restore the previous reviewed public commit via a guarded revert/PR, validate that commit and redeploy it; do not alter DNS reflexively.

## P1 — Reliable acquisition and analytics

- One shared serialized SEC writer group for live refresh/history, with idempotent accession keys, storage gates, bounded requests, per-source rate limits and backoff. Separate daily refresh failures from history failure cooldowns. Do not re-run deterministic failures without a code fix.
- `refresh-sec.yml` performs acquisition + persists source snapshots, then stops. Full historical reconstruction, investor profile generation and model/intelligence calculations run in **independent workflows**, already triggered by refresh/backfill completion. Verify their durable output separately.
- Keep immutable raw originals and checksum/archived state; retain recoverable artifacts before heavy rebuilds. A runner shutdown after acquisition must not delete checkpointed originals.
- Recover watchdog on best-effort 15-minute schedule plus workflow completion events. Query both history and refresh runs before dispatching; protect shared concurrency, backoff, SEC cooldown and storage limits. GitHub scheduled events can be delayed and **are not an always-on worker guarantee**.
- Report per-lane counts for source acquisitions, archived originals, parsed positions, rejected records, pending denominator, timestamps and delta versus prior checkpoint. Keep P3 N-PX #52, P4 fundamentals/model #57, Drive recovery #53, ESG P7 and publications independently queued.
- Treat a worker as productive only when a newly persisted source/derived record delta is verified, not merely when a run is green.

Recovery: inspect job logs, identify deterministic vs transient failure, confirm no running/pending duplicate, and dispatch once under bounds. For recurring runner shutdowns, narrow checkout/input, reduce per-run work, and split acquisition from derived computation. Never change GitHub Actions worker quotas or incur additional costs without authorization.

## P2 — Security validation, then private repository

1. Verify both `https://www.ainvestmentbank.ai/CapitalSignal/` and reviewed mirror `https://cstrohwork.github.io/aibank_public/CapitalSignal/` actually deliver the expected pages; verify the mirror inventory hashes and no private files or data are exposed. Site uptime must not depend on the source repository being public.
2. Verify the private Cloudflare Access route, IdP callback, application audience, JWT issuer/signature/audience/expiry/identity claims, and both authorized login and unauthorized denial. Repository CI unit tests and an anonymous HTTP challenge **do not prove authorized login works**.
3. Add any future restart endpoint only behind verified Cloudflare Access and a server-side permission check, with CSRF protection, audit log, allowed workflow list, per-user throttling, and worker/queue deduplication. Never add mutating actions to the public dashboard.
4. Keep a read-only aggregate-safe public dashboard; separate internal worker diagnostics, detailed checkpoints and secrets behind the private gate. Run a public mirror secret/private-path scan and targeted URL 404 checks.
5. Rehearse private source access using scoped GitHub token/App permissions on a nonproduction branch and verify workflow, mirror publication, data persistence, backup restoration and Cloudflare deployment under private-repository permissions and Actions limits.
6. Only after above acceptance, request explicit owner authorization for repository visibility and DNS/Pages route changes; do not execute either change implicitly. Test rollback before any cutover.

## Evidence and go/no-go checklist

- **Site gate:** public pages return HTTP 200; deployment smoke/manifest integrity passes; previous known-good mirror remains accessible; unauthorized private access not exposed.
- **Worker gate:** 24 hours of successful successive watchdog decisions and source acquisition checkpoints, with nonzero durable growth when there is work, no duplicate writers, bounded failures, and visible stale counters. A green run alone is insufficient.
- **Dashboard gate:** per-initiative real dates, stage, owner, durable counts with denominators, 24-hour trend, provenance, failures and links, plus explicit `unavailable` where telemetry has not been built; public data is aggregate-safe.
- **Security gate:** positive and negative Cloudflare Access login tests; source-secret scan; private-repo dry run; verified publication from public mirror; documented rollback.
- **Owner intervention:** required **only** for visibility changes, DNS/cutover authorization, unavailable credential scope or an external identity-provider setting we cannot change with connected tools.

Key live evidence: executive registry #21, PR #56, SEC `CapitalSignal/data/history/status.json`, deployment workflows, artifact `site-reachability`, N-PX #52, Drive #53, model/fundamentals #57. This runbook describes acceptance criteria, not proof that the criteria are already met.
