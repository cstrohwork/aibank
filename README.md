# Capital Signal (aibank)

Engineering repository for Capital Signal, an institutional ownership and company-data research platform built from public SEC filings.

## What it covers

- Ingestion of SEC Form 13F (institutional holdings) and N-PORT (fund holdings) filings, including amendments.
- A centralized identity master of entities, securities (validated CUSIPs), fund-to-registrant relationships, and issuer mappings. See `IDENTITY_MASTER.md` and `CapitalSignal/`.
- Investor profiles, security ownership views, and standalone fundamentals datasets.
- A public, read-only site published from `aibank_public`. Private dashboards are access-gated.

## Repository layout

- `CapitalSignal/`: agent coordination rules, the project registry, the failure-recovery policy, and pipeline documentation.
- `ownership-pilot/`: the bounded ownership pilot, including the D1 staging scripts, the Worker, and its tests.
- `private-dashboard/`: the dashboard template and Worker. Access-gated.
- `workerdashboard/`: the dashboard front-end page.
- `scripts/`: build and materialization scripts, such as `build_identity_master.py`.
- `tests/` and `validation/`: test suites and validation tooling.
- `index.html`: the main page. The same file is mirrored to `aibank_public`.

## Running the main checks

```bash
# Build the identity master (after refreshing the cached 13F, N-PORT and fundamentals-universe data)
python scripts/build_identity_master.py

# Identity master tests
python -m unittest discover -s tests -p test_identity_master.py

# Ownership pilot Worker tests
node --test ownership-pilot/worker.test.mjs
```

The builder accepts `--data-root` and `--output-dir` for isolated builds. It writes `CapitalSignal/data/intelligence/identity_master.json` and `identity_status.json`.

## Data notes

- `valid_from` and `valid_to` are intentionally null. They mean unknown, not unlimited. A current mapping does not establish the issuer for an earlier holding.
- Missing cached files are reported as missing. They are never treated as empty portfolios.
- Source-type counts are discovery metadata. Filing-level evidence and ownership amounts come from the cached 13F and N-PORT files.

## Contributing

- Read `CapitalSignal/project-registry.json` and claim work there before starting.
- Work on a branch and open a pull request. Do not commit to `main` directly: GitHub Actions also update `main`, and the public site publishes automatically from `aibank_public`.
- Do not commit private data, client material, credentials, or API keys. This repository is public.

## Status

Several workstreams are in progress and none is yet verified for production. See the project registry for current status.

Nothing in this repository is investment advice.
