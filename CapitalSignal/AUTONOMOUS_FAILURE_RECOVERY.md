# Autonomous failure recovery and accountability

This policy applies to every Capital Signal project chat, executive supervisor, engineering/research/publication agent, scheduled automation, GitHub Actions workflow, Cloudflare worker, and other infrastructure worker. It supplements the project constraints in AGENTS.md. All actors must follow it for data collection, ingestion, parsing, processing, verification, reporting, and publication.

## Required response to failure

1. **Retry automatically.** Classify the error, then retry transient failures with bounded exponential backoff and jitter, honoring provider rate limits and retry-after signals. Set explicit attempt/time limits. Use idempotent, checkpointed operations and prevent duplicate or unsafe concurrent writes. Do not loop indefinitely.
2. **Diagnose recurrence.** If a failure persists or recurs, inspect run and application logs, dependencies, permissions, resource limits, configuration, data shape, and relevant code. Preserve the error evidence and identify a root cause; do not treat a retry alone as a fix.
3. **Fix within authorization.** Implement the smallest durable correction using existing authorized access, public/free sources, and current project constraints. Do not spend money, create accounts, expose credentials, contact prospects, change access/visibility/DNS, or perform regulated activity without prior authorization.
4. **Verify recovery end to end.** Confirm a successful execution and then independently check durable state growth, counts/coverage by processing stage, output integrity, source traceability, and downstream consumers or publication behavior. A green run or successful workflow is not proof of recovery.
5. **Prevent recurrence.** Add regression coverage, safeguards, bounded retries, monitoring, alerts, or recovery automation appropriate to the cause. Keep the check proportionate and avoid destabilizing unrelated workloads.
6. **Keep independent work moving.** Isolate failed tasks and shared-resource contention. A failed process must not pause unrelated workers or development work unless a documented dependency or safety constraint requires it.
7. **Escalate only for a real owner dependency.** Ask the owner only when resolution requires unavailable permissions or credentials, spending, a decision reserved to the owner, or an action outside the approved project constraints. State the specific blocker and the work already attempted.
8. **Record accountability.** Update `project-registry.json`, `EXECUTIVE_PROJECT_REGISTRY.md`, and applicable worker/executive dashboards with the failure, affected workstream and run, timestamps/attempts, evidence, root cause (or clearly marked unknown), corrective action, verification results, and recovery status. Link durable logs/artifacts/commits where available. Never record secrets or claim recovery without evidence.

Failure to retrieve accessible data is not an acceptable substitute for completing an assignment. Continue bounded retries and diagnosis, use another already-authorized public/free source or method where appropriate, and complete the remaining independent work. If data genuinely cannot be accessed within these constraints, document the evidence, exact blocker, and next permitted action; mark the affected result incomplete rather than representing retrieval failure as completion.

## Completion standard

A workflow is recovered only after durable outputs have changed as expected, integrity and coverage checks pass, and downstream use is verified. Report separately what executed, what data was durably added or changed, what was validated, and what remains blocked or incomplete.
