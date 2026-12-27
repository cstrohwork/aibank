# N-PX bounded transport / metadata bootstrap — Dec 27, 2026 ET

**Nonproduction candidate; no activation, public visibility, access policy,
credentials, deployment, shared dashboard/registry, or runner allocation
changes.** This is a successor within the existing isolated serving lease,
not a new population or parallel database candidate.

## Source and scope preserved

Latest independently read main at 18:13 ET
`f9c651ccd39856651d21627aac94710d966911f3` has the same archive-state Git
blob `4b5f11f8fa5277734be8f89b0ec789157f88964b` (prior actual gzip byte
readback SHA256 `3b44cee3d7cec5b69fd08177bcf44e9dc09a26b6492cede93122ab95b0f0db62`)
and all eight 2026 catalogue input blobs. Shared 12,270 + isolated 36 =
unchanged 12,306 known calendar accessions; no new SEC retrieval or
candidate rebuild. The 64 independently accepted raw/reader pairs and
14/14 retained serving routes, 11,887 filings/notices, 20,762,267 as-filed
proposals, 20,598,079 splits, 419 held accessions, 8,056,120 admitted annual
proposals, 16,263,726 classifications, and exact earlier 107 / 619,817 /
660,390 / 3 baseline remain unchanged. Final calendar cutoff reconciliation
still follows last SEC intake.

## Performance correction and regression evidence

1. Browser full filtered export now starts at 1,000 rows per query, within
   the existing reader's 1,000 maximum, 24 MB transfer / 48 MB decompression
   and existing export size/row bounds. It falls back to 500 **only** on
   the typed `ScopeLimit` exception; no retry or bypass of integrity,
   authorization, or other failures. Bounded proposal result count,
   source links, exact identifiers, and export coverage unchanged.
2. Actual [targeted Chromium run 52187328352](https://github.com/cstrohwork/aibank/actions/runs/52187328352),
   exact head `1ba0a282903a295f8cca5e3003ee3f0662129e05`, job
   161378654783, 88 scoped Python tests and real Chrome 159. Artifact
   18007176954 ZIP independently downloaded, 1,541 bytes, SHA256
   `eb006af0e0921dc7c50590a75ffca1fdd4cf21af41f61762ebc9af0adb8f472c`,
   CRC and both member hashes checked. Browser 21 requests (same older
   workload 82 and most recent 25), 682,438 bytes. Three distinct
   NVIDIA-labeled CUSIPs 19,223 / 12,910 / 11,187 rows, two original
   discordant source ordinals/links, complete 4,446 KDP CSV, exact
   mixed-scope reject, actual fallback-only-on-ScopeLimit test, no errors,
   no mobile overflow. Loopback browser, not hosted.
3. Optional immutable metadata bootstrap removes third-party release-origin
   hops for the index, 14 route roots and both search assets; exact raw
   bytes only, no data packs, network cache, shared external storage, real
   credentials, auth cache, redirect state, or write path. Actual 17/17
   assets 2,247,951 bytes independently SHA/size read back, 13 freshly
   obtained from **existing retained release**, 4 verified local copies.
   Build-time exact pins required, runtime full asset SHA and bounded
   206 checked even for partial range; no origin fallback on corrupted
   embedded asset. Existing signed authorization remains before all
   responses, including bootstrap. Native base64 acceleration with
   compatibility fallback tested, not a runtime availability claim.
4. Local actual byte relay/client parity: 20 exact old/new payloads,
   17 full SHA checks, 17 partial range checks, 17 anonymous denials and
   8 negative cases; same workload 31→20 origin ranges, then 16 with
   1,000-row export. KDP exact 500 vs 1,000 complete row sequence SHA256
   `3c9e80df895cacb8a8f234612857b0680fa0549eb9b991f6f9e4e0fc424ea244`.
   Search uses no origin ranges when bootstrap supplied. Local 97 Python
   regression tests plus prior 8 Node and exact retained bootstrap tests.
5. Real immutable GitHub-origin local relay probe with bootstrap and
   1,000-row batch: 7 actual origin 206 ranges, 346,317 bytes, 9 client
   ranges including 2 embedded; all 4,446 KDP rows, exact same row
   sequence hash as retained local parity. Observed cold first page
   16.294s, full first-page + export 69.729s (earlier 27.146s / 109.535s,
   12 origin ranges; environmental timings are not controlled or hosted).
   **Interactive WAN performance is still HOLD.** No claim of satisfying a
   production latency gate, no live load test.
6. Exact existing main dashboard Worker Git blob
   `c8d92dafed9d74997cffae572f72a27a855eb76f` and actual dashboard template
   Git blob `cfc3648b4411ef46b45c811090bfed2df46347c4`, retained source
   opt-in rehearsal. 24 old-route exact response parity checks (actual
   dashboard HTML; synthetic investor upstream response), 24 invalid
   assertion denials, 3 authorized static responses, exact 17,620-byte
   index, host/method/query denial and flag-off rollback. Ephemeral
   fixture assertion only; no actual logged-in Access test. Public desired
   governance URL followed 301→404, anonymous private URL 302. No
   production modification or inference of other service outage.

## Reproducible candidate and release handoff

Base gated module `CapitalSignal/corpgov/npx-hosted-preview-candidate.mjs`
SHA256 `98dfdaa6130f840c3a41569000eb6263e95360193f4dd39938c54e03bbd42dcf`,
47,251 bytes, exact current browser receipt including static hashes.
Optional bootstrap generated module SHA256
`0ffc8e9c06b8f913a8d3a8a5180ce708f971a03df4e8898297cd8b38143896e8`,
3,045,230 bytes, generated module gzip estimate 1,703,262 bytes. Exact
reviewed source concatenated gzip estimate 1,735,545 bytes, **not a
Wrangler full runtime/CPU or upload measurement**; local full embedded
response+separate readback hash wall time varied and cannot prove edge
CPU quota. Do not deploy without measuring actual approved environment.

No duplicate large source artifact checked into Git. The optional large
module is reproducibly generated from the **already durable immutable
release 499930384**, verified 17 asset byte pins, exact base candidate
module, and checked-in builder. Use only the already retained asset bytes
listed in `2026-12-27-npx-bootstrap-byte-readback.json` and final build
receipt; no SEC intake or alternate release. From repo root, after
independently restoring those 17 exact named files into a bounded local
directory:

```sh
python scripts/npx_prepare_preview_bootstrap.py \
  --candidate CapitalSignal/corpgov/npx-hosted-preview-candidate.mjs \
  --receipt CapitalSignal/validation/2026-12-27-npx-bootstrap-base-build-receipt.json \
  --source /path/to/verified-17-files \
  --out /path/to/nonproduction-generated-preview.mjs
```

The generated module has the same interface as the base
`PREVIEW_CANDIDATE`; opt-in import only, after independent review. No
change to current main/private-dashboard files, routing or authorization
configuration. Base module is safe to generate without the optional
bootstrap but retains prior origin costs. Do not activate either live
without Core QA and existing security owner review. Verify actual full
Worker bundle/CPU, signed admin positive/negative access, existing hosted
products/rollback, exact 206 bytes, NVDA/KDP source/export, browser
desktop/mobile and actual interaction/export latency under a bounded
agreed gate. Do not use an unauthenticated cross-origin API or cache
assertions to improve speed. If access/owner release approval is then the
only remaining gate, request precise existing private-host preview
authority; customer/public launch is separate.

Completion Watch alone updates shared registry/dashboard; all earlier
Dec24 misses and Dec31 target / Jan5/15/26/29/30–31 deadlines preserved.
No other worker changes; no duplicate candidate or new schedule.
