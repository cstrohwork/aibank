# #52 — bounded complete-export origin performance, Dec 27 ET

**Nonproduction isolated successor.** This is a transport correction, not a
new N-PX source/DB candidate, public deployment, production/access
configuration, runner, related worker allocation or dashboard change.

Latest immutable main e496d5d54e9f4af8616a7ce336b16e7cdd07c71b actual archive
gzip 17,341,306 bytes, Git b11dc1ca3ae7603b89f0e43bc84c86d96c160eec,
SHA256 29d7572a01bbff71852403dbe4ef25d03624d1ad1f0057718fdf9a4f579245cc:
252 more overall records since prior snapshot, all **12,271 calendar
N-PX/N-PX/A shared records exactly unchanged**, all eight catalogue pins
unchanged, four exact shared/isolated overlaps, 35 isolated remaining =
12,306 unique candidate. No extra acquisition or candidate rebuild.
64 retained raw/reader pairs, 14 verified serving routes,
11,887 loaded/20,762,267 as-filed proposals/20,598,079 splits/419 holds;
8,056,120 gated annual proposals and 16,263,726 classifications unchanged,
including exact 107/619,817/660,390/3 baseline.

## Addressed export latency blocker

The normal query retains its existing 1,000-row page max. A separate
download-only path may coalesce *only* contiguous independently pinned
frames for an exact bounded scope (maximum 10,000 rows), rejects oversized
single-scope result counts before payload retrieval, and preserves every
compressed/raw SHA, frame size, key/period check, 8 MB per-range cap,
24 MB per-query compressed, 48 MB per-query raw and 24 MB CSV bounds. It
starts from offset zero, no arbitrary read endpoint, credentials, redirect
cache, or data cache. Only an explicit typed ScopeLimit size/scan error
falls back to the existing 1,000/500-row paging path; integrity/auth,
wrong scope, invalid count and transport failures never retry/fallback.

- Actual retained KDP first page + full export exact 4,446 ordered rows,
  SHA256 3c9e80df895cacb8a8f234612857b0680fa0549eb9b991f6f9e4e0fc424ea244.
  Proposal data calls 6→2 (all retained bytes identical); normal >1,000
  limit rejection, >10,000 export rejection before data, late corrupted
  frame and truncated range all rejected.
- Actual GitHub redirected origin, same 45 asset pins and 17 exact
  bootstrap bytes: 7→3 actual 206s, identical 346,317 bytes, first page
  16.294→10.770s, first page plus complete export 69.729→16.905s
  in separate local runs; **not controlled or hosted WAN measurements**.
  New full export uses one 302, one 206, 302,823 compressed bytes. Same
  ordered source rows. First-page external latency remains unresolved.
- Actual Chromium identity browser on new static exact hashes: same
  3 distinct NVIDIA-labeled CUSIPs, exact conflicting source links,
  full 4,446 KDP CSV, mixed-scope rejection, true fast path and typed-only
  fallback mock, no errors/mobile overflow; 21→17 range calls same bytes.
- Actual exact-date workerd + actual Chromium using current immutable main
  Worker c8d92daf and current verified main dashboard template
  b4d3755a0c45811912a9a1400649e8d2c9713e68, Wrangler dry-run only.
  Worker bundle 2dcc0b7842ca8b7c5624e7358d304370e193124cb8fd53dbbb73d05dce42785a
  compressed 1,681.48 KiB. 60→56 browser 206s, 1,390,573 bytes same;
  exact legacy responses 10; 24 invalid/missing signed denials,
  2 anonymous browser denials, strict CSP/inline block; 600 proposal rows
  participation and eligible-not-voted remain unavailable/blank;
  all six issuer and six scoped investor/topic/dissent/filing checks,
  previous real Dodge & Cox amendment review, exact full KDP CSV SHA
  0aa8d1f80c9f1accd7f8efc5d2c351ec9886890dc1e98a69b38147276cd8fc27.
  Local KDP complete export 880ms vs prior 389ms (larger one-call work,
  environment not controlled; no local speedup claim). No hosted evidence.
- 97 Python regressions, 7 router Node tests, 43 multi-reader query probes,
  4 search probes and 10 protected range negatives passed against
  existing independently prepared retained candidate. No new Actions run.

Build exact isolated candidate module from the checked-in static files
and prior accepted 64/14 proof using scripts/npx_prepare_authenticated_preview.py
with new 2026-12-27-npx-single-export-browser-proof.json and prior identity
source/scope receipts. Base module SHA e4d34af2a5fa34c6e815064d0b54dd1cf1e8d345b3febed042fa3bfc85cad4f2.
Generate optional metadata bootstrap module using existing builder,
2026-12-27-npx-single-export-base-build-receipt.json and existing retained
17 metadata bytes. Bootstrap generated SHA
fba1bda12bca67344bd9467885bfe3a812a40f0c8151882fa939d3096a1af357.
Exact full runtime recipe and receipt provided adjacent. Old generation
remains untouched on its prior immutable commit, no deployed change.
Only two static texts differ; all 45 release asset pins, 17 metadata bytes,
all actual source and row counts remain exact.

Independent Core QA and commercial/security owner must review exact new
candidate and determine readiness; then actual signed/anonymous host
preview, account-specific no-spend CPU/quota, actual WAN latency, existing
product readback and rollback remain required. No public/customer
entitlement or live modification authorized by this evidence. Calendar
2026 cutoff reconciliation remains after final shared intake. Completion
Watch sole dashboard/registry writer. Jan deadlines stay unchanged.
