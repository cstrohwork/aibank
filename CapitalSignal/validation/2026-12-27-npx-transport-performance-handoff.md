# N-PX transport and private preview rehearsal — December 27, 2026 ET

**Candidate only. No hosted acceptance, production writes, new credentials, new
routes, DNS, visibility, shared dashboard or registry modifications.** Core
Release QA's independent review of the earlier identity bundle identified
sequential origin range costs and required an explicitly opted-in signed
administrator predicate plus hosted performance and rollback QA.

- Immutable data release unchanged: 64 raw/reader pairs, 14 independently
  byte/read-back verified serving routes, 71,823 name entries, 12,306 known
  calendar-2026 accessions, 11,887 filings/notices, 20,762,267 as-filed
  proposals, 20,598,079 splits and 419 preserved source/coverage holds; exact
  baseline 107/619,817/660,390/3. Annual-gated proposal denominator 8,056,120;
  classification rows 16,263,726. Do not add overlapping route rows.
- Latest main `d7e16fa8e13a0a46ea3e2a97d0b81fb2ea458910`: actual
  compressed archive-state blob `4b5f11f8fa5277734be8f89b0ec789157f88964b`
  SHA-256 `3b44cee3d7cec5b69fd08177bcf44e9dc09a26b6492cede93122ab95b0f0db62`.
  Two new shared N-PX accessions were already retained in isolation, with
  exact raw SHA, source, form, dates and accepted partition pins; one 43-row
  prior-cycle original and one zero-row notice. 12,270 shared + 36 isolated =
  12,306 unchanged unique universe; all eight calendar catalogue blobs
  unchanged. No redundant acquisitions or candidate rebuild. See
  `2026-12-27-npx-main-archive-reconciliation-1713.json`.
- Exact new client coalesces *adjacent* requested pinned page frames only
  (max 8 MB per range), verifies compressed/raw SHA and source scope of
  each individual frame, and limits per-client compressed immutable
  search/directory metadata LRU to 4 MB/128 entries. No row cache, auth
  cache, shared/persistent storage, redirect URL cache, or forwarding
  identity. Cumulative 24 MB transfer and 48 MB decompression bounds remain.
  Tests reject corrupted later coalesced frame, truncated range and
  corrupted fresh data with warm metadata. 19 exact response payloads
  equal prior client; full 4,446 KDP rows; 78→24 range requests,
  1,259,356→667,563 bytes. Separate actual 2-reader/14-route regression
  against independently obtained SQLite expectations: 43 query/4 search
  probes, ten negative checks; 131→82 requests, 1,209,641→879,329 bytes.
- Actual Chromium [run 52180216698](https://github.com/cstrohwork/aibank/actions/runs/52180216698),
  commit `20fdd63a6718520fd0be40a01cc2528d0762742b`, exact artifact
  18003682203, ZIP bytes 1,509 SHA-256
  `acf8156989e6982ce25f1ba4c9be89f49ac74b70df632fb62bc801fcc0011022`;
  downloaded independently, CRC/hash and both member hashes checked.
  Same prior actual browser identity/CSV/mobile workload: 82→25 requests
  (69.5% fewer), 1,315,647→682,438 bytes (48.1% fewer). Three exact distinct
  NVIDIA-labeled keys (19,223 / 12,910 / 11,187 observed annual rows);
  two discordant original source ordinals retained; full 4,446-row KDP
  exact-source CSV, mixed-scope rejection, no browser errors, mobile no
  overflow. This is a loopback Chromium proof on retained actual origin
  bytes, not WAN performance. Prior full 64/14 browser proof unchanged
  for source/index and original UI; revised transport full route parity
  exercised separately on two accepted readers, not a second full 64
  browser run.
- Actual GitHub origin range replay via candidate-only relay, real 302/206
  and exact immutable index, confirms 4,446 KDP rows and 419 held accessions
  in 12 bounded requests / 422,885 bytes. **Cold first page 27.146 seconds;
  complete KDP export workload 109.535 seconds** including first-page
  preflight. Local relay/egress timing remains slow, not a Cloudflare
  service measurement or acceptance. Hosted latency remains HOLD; do not
  promote as responsive merely because request counts fell.
- Strict gated immutable candidate module SHA-256
  `845a1ee881e847996410f8cbb7a1a33811929e5b18eff54d050a34e200423218`
  46,848 bytes, 45 pinned served assets and exact new static SHA. This
  module is opt-in input for independent review only; old live products
  unchanged. Existing dashboard Worker source Git blob
  `c8d92dafed9d74997cffae572f72a27a855eb76f`, actual source independently
  fetched from latest main. Local fixture rehearsed one exact guard
  insertion (after existing host/method guard, before existing path
  allowlist): require `NPX_ADMIN_PREVIEW_ENABLED === "true"` and exact
  preview path, then use existing signed `authenticate` function; otherwise
  delegate unchanged. Tested 24 exact existing route response parity
  cases, 24 rejected invalid/missing/signed-wrong-claim assertions, 3
  authorized static assets, exact 17,620-byte pinned index, host/method/
  query denial, no assertion/cookie forwarding, flag-off rollback.
  Synthetic template and ephemeral test key only; no real credentials,
  live JWT, shared file or deployment. This does not authorize new env
  settings, public or customer service.
- Core Database Release QA to check exact new bundle, receipt hashes,
  actual source and transport scope, and independent commercial security
  owner to review integration. Before any owner authorization, define and
  verify a bounded hosted response-time gate, negative signed auth tests,
  legacy route parity, actual source/page/export desktop/mobile and
  rollback; if no hosted measurement can be obtained before deployment,
  request precise existing private-host preview authority only once the
  independent reviewer determines sandbox evidence sufficient. No live
  release or readiness claim here. Do not cache signed assertions or
  relax security to improve speed.
- Dec 31 target unchanged. Completion Watch sole shared dashboard writer,
  #52 evidence handoff only, preserve 36 isolated prior originals until
  shared exact intake adoption and reconcile final post-cutoff arrivals.
