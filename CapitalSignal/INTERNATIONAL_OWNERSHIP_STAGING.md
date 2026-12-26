# International ownership staging

Issue [#20](https://github.com/cstrohwork/aibank/issues/20) owns authorized international acquisition and staging. Issue [#75](https://github.com/cstrohwork/aibank/issues/75) owns canonical identity resolution, merge, release and rollback. This lane never writes the canonical database.

`scripts/international_ownership_stage.py` produces immutable, SHA-256-addressed bundles containing the source document, source metadata, reported entity and security observations, positions, quarantines and a handoff manifest. Replaying identical bytes returns the same vintage. A different source response creates a new vintage; prior files are never overwritten.

The temporal contract keeps the disclosed portfolio/as-of or threshold-crossing date, initial public filing/publication date, latest position-specific amendment date, issuer notification date and ingestion timestamp separate. A trade date remains null unless the source explicitly states one. Threshold notifications are labeled `threshold_disclosure_not_full_portfolio`. Registered names, controlled undertakings, nominees, managers, funds and ultimate parents remain separate unless an evidence-backed canonical resolution is supplied by #75.

## UK FCA TR-1

Stage either legacy PDF or current NSM/RNS HTML. The worker may consume documents found through the official free NSM search or CSV export, subject to FCA terms and a bounded request budget. The future FCA MIRA bulk API is not assumed available.

```bash
python scripts/international_ownership_stage.py fca-tr1-html source.html /private/staging \
  --source-url https://data.fca.org.uk/artefacts/NSM/RNS/<record>.html \
  --source-record-id <record> --retrieved-at 2026-12-22T23:10:00-05:00
```

The parser retains the authoritative attached and total voting-right counts and percentages. Where HTML omits blank direct/indirect cells from its text representation, that split remains null rather than being inferred. Financial instruments are included in the total disclosed voting rights but are not recast as shares.

## Environment Agency Pension Fund

The EAPF publishes quarterly holdings under the Open Government Licence v3.0 with the attribution recorded in the bundle. The adapter accepts the source XLSX, detects common holdings columns across sheets, preserves the reported native currency, manager, portfolio, quantity, value and weight, and quarantines invalid identifiers and exact duplicates. It does not roll manager holdings into a parent or combine the asset-owner row with another source.

```bash
python scripts/international_ownership_stage.py eapf-xlsx holdings.xlsx /private/staging \
  --source-url https://www.eapf.org.uk/investment/companies-we-invest-in \
  --source-record-id eapf-2026-06-30 --as-of 2026-06-30 \
  --publication-date 2026-09-18 --retrieved-at 2026-12-22T23:10:00-05:00
```

The adapter rejects an HTML access-block response presented as an XLSX. As of December 22, 2026 the public source page and licence were accessible, but the worker's workbook request returned an HTML web-application-firewall response. No EAPF production holdings are claimed until authorized workbook bytes are retrieved and the handoff passes #75 reconciliation.

## Verified bounded evidence

The current FCA HTML parser staged the official December 8, 2026 BlackRock/London Stock Exchange Group TR-1 record `e33a21d2-c685-47c2-b0ed-b21350a9d730` as one threshold position, one reported holder and one ISIN observation. The source SHA-256 is `720ca833b8386e2dd3510d2edf8e375911fb7c4545505e4ef3ac522c8eec6a49`. The record reports a December 4 threshold date, December 7 issuer-notified date and December 8 public document date; no trade date or amendment date was supplied. It reports 24,138,668 attached voting rights (5.05%) and 37,577,278 total voting rights including instruments (7.84%). The staged bundle contained zero quarantines and was not merged into #75.

The source inventory is `CapitalSignal/data/international/source-inventory.json`. It records permitted sources, explicit exclusions and unresolved access/licensing coverage. Coverage denominators remain pending the January 5 inventory freeze; an implemented adapter or sample is not production-market completion.

## Netherlands AFM substantial-holdings register

The AFM adapter consumes the regulator's official public CSV export and produces an immutable SHA-addressed bundle. AFM website information is reusable only with explicit AFM source acknowledgement; the bundle records the attribution and [terms](https://www.afm.nl/en/over-de-afm/over-deze-website). The 115.8 MB full snapshot is retrieved only by a bounded manual workflow with a 256 MiB ceiling.

```bash
python scripts/international_ownership_stage.py afm-csv substantial-holdings.csv /private/staging \
  --source-url 'https://www.afm.nl/export.aspx?format=csv&type=1331d46f-3fb6-4a36-b903-9584972675af' \
  --source-record-id afm-full-export-51268510939 \
  --since 2026-01-01
```

Run [51268510939](https://github.com/cstrohwork/aibank/actions/runs/51268510939) staged 80,492 unique 2026 disclosure components, 3,515 date/issuer/notifier groups, 208 notifying-person observations, 451 issuer/share-class observations and four exact-duplicate quarantines from source SHA `9437dca3cc3c657adc6bd8de1ad0ee34a04a39fa826b07a1d4a32352e0a36202`. The full export denominator was 313,466 raw components, 130 issuers and 1,199 notifying persons. The source footer was last updated December 23, 2026.

AFM's notification-obligation date is preserved as the position as-of/effective disclosure date, with trade date null. Initial public filing and position-level amendment dates are unavailable in the export and remain null. Currency and market value are not reported. The notifying person, disposition path, share class and direct/indirect percentages are preserved exactly; no beneficial-owner, controlled-undertaking, nominee, fund, manager or parent rollup is inferred. Component rows are withheld from aggregation pending #75 notification/share-class reconciliation. The register is a threshold-disclosure source, not full portfolio coverage, and AFM warns that register updates are being completed step by step.

Detailed validation and recovery evidence is in [validation/2026-12-23-afm-acquisition.md](validation/2026-12-23-afm-acquisition.md).
