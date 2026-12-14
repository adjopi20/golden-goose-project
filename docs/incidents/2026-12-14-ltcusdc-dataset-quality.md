# LTCUSDC monthly dataset audit — 2026-12-14

Read-only laptop audit at source commit
`3973171a14a2b92d54bf7744a75d6ed1529a7258`, equal to GitHub main before work.
Scope: `storage/datasets/assets/LTCUSDC/binance-usd-m/main`, its active catalog
pointers and import receipts. No production access, repair, import, deletion,
market replay or historical receipt rewrite was performed.

## Result

Partition storage and aggregate identity checks pass. The dataset is **not
certified complete against public native trades**: two checked days contain
native prints outside every local aggregate's underlying-ID range. Matching
the official aggregate archive and consecutive aggregate IDs do not establish
complete native coverage.

### Full local scan

- 32 active monthly parts, April 2024–November 2026; 26,394,102 rows;
  460,882,948 bytes. No missing month, missing active file or unreferenced Parquet
  in the inspected folder. All 32 owning import receipts are COMMITTED.
- Actual UTC extent: 2024-04-11 07:01:07.748 through 2026-11-30 23:59:49.283.
  April is a partial launch month. Binance announced the contract launch at
  2024-04-11 07:00 UTC, consistent with the observed start:
  https://www.binance.com/en/support/announcement/detail/984e858adc314bc59076e238670da557
- Every file SHA-256 matches the catalog before scanning and remains identical
  afterward. File path/size/mtime pins and final catalog mappings remain stable.
- Seven expected columns and types; no nulls, invalid/nonpositive/nonfinite
  price or quantity, negative IDs, inverted underlying-ID ranges, rows outside
  their UTC month, row-count mismatch or timestamp-bound mismatch.
- Aggregate IDs are exactly 1..26,394,102 in stored order, including all batch
  and month seams. No skipped, duplicate or reversed aggregate IDs; no reversed
  timestamp and no overlapping underlying native-ID ranges. This strict global
  order also rules out nonadjacent duplicate IDs and exact duplicate rows.
- The shared `observation_cache.validate_batch` passes every batch with its
  preceding batch's tail. Integer identity columns never pass through floats.
  Prices/quantities are cast only for finite-positive profiling; sources are
  neither normalized nor rewritten.
- 37,731 of 1,387,739 minute bins between first/last observed minutes have no
  local print (2.719%); no empty calendar day. These are time bins, not proven
  missing trades. There are 2,906,486 same-millisecond adjacent pairs with
  distinct IDs; those are not duplicates.
- Underlying ranges skip 16,838 native ID values over 13,793 adjacent pairs.
  Most causes are unverified. Do not label all skipped values missing trades:
  official native archives can themselves skip IDs, and aggregate/native
  domains have different coverage. Binance documents exclusions from aggregate
  trades, including insurance-fund and ADL trades:
  https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Compressed-Aggregate-Trades-List

### Independent archive checks

Read three official daily aggregate ZIPs, three native ZIPs and three 1m kline
ZIPs into memory. Verified all nine ZIP SHA-256 values against official
`.CHECKSUM` files and pinned each single CSV member identity. Compared all seven
local aggregate fields, allowing only the exact legacy binary64 expansion of
the official decimal value, as in the maintained repair comparison contract.
All selected daily aggregate rows match, with no count or value conflict.

Native prices/quantities/quote quantities were parsed as Decimal; each quote
quantity equals price times quantity. Reused `dataset_store._minute_add` to
reconcile native OHLC, base/quote volume, trade count and taker-buy volumes
against every published minute in each selected day. All 3,899 published
minutes reconcile; the first listing day has 1,019 published minutes, and the
other two days each have 1,440. This validates the selected source days, not
the remaining history or a repair candidate.

| UTC day | Local/official aggregate rows | Native rows | Native rows outside local ranges | Uncovered LTC quantity |
| --- | ---: | ---: | ---: | ---: |
| 2024-04-11 | 1,383 / 1,383 | 1,669 | 0 | 0 |
| 2025-08-29 | 37,873 / 37,873 | 88,887 | 2 | 2.484 |
| 2026-10-27 | 16,825 / 16,825 | 43,157 | 787 | 1,795.620 |

**High-priority native coverage finding, high confidence:** On 2026-10-27,
local aggregate IDs 25,552,331 and 25,552,332 join consecutively, from
00:02:47.196 to 00:30:12.345 UTC, but their native ranges skip IDs
55,588,178..55,588,964. All 787 skipped IDs exist in the verified native
archive, from 00:02:51.420 through 00:29:35.872 UTC. The 27 complete empty
local minute bins at 00:03–00:30 UTC therefore cannot all be interpreted as
an absence of native trading. These prints represent 1,795.620 LTC.
This affects volume/profile and potentially intrabar execution research.
The official aggregate archive has the same coverage omission; no local
partitioning error is demonstrated by this comparison.

**Smaller native coverage finding, high confidence:** On 2025-08-29,
native ID 26,888,121 at 14:07:53.323 UTC (0.372 LTC) and ID 26,921,023 at
22:22:23.378 UTC (2.112 LTC) lie outside local aggregate ranges. They also lie
outside the matching official aggregate ranges. The longer local time gap
06:17:33.533–06:37:08.910 on that day contains no additional native prints;
a long time gap alone is insufficient evidence of lost data.

**Provenance limitation:** The original 750,052,278-byte long Parquet referenced
by imports 362..393 is absent from its recorded
`storage/LTCUSDC/LTCUSDC-aggTrades-2024-04-12_to_2026_11-30.parquet` path. The
recorded filename starts April 12 but actual first data is April 11. Active
parts remain readable and checksum-valid; exact source-to-part reconstruction
from that original file was not possible. Its presence elsewhere was not
searched or inferred. Price/quantity strings preserve legacy binary64 decimal
expansions; no value rewrite is warranted by the cosmetic representation.

## Key official evidence

URLs have the prefix `https://data.binance.vision/data/futures/um/daily/`.
Each checksum was checked against the same URL with `.CHECKSUM` appended.

| Relative URL | ZIP SHA-256 |
| --- | --- |
| `trades/LTCUSDC/LTCUSDC-trades-2026-10-27.zip` | `727d44a18cd3c3967b0310f5a99925b0f196fc5eea6cae43ef58519110553182` |
| `aggTrades/LTCUSDC/LTCUSDC-aggTrades-2026-10-27.zip` | `ca23e1f8f3509f9aaf995eea6cb02dff88f114441cb0acccd09ba41d879aab5e` |
| `klines/LTCUSDC/1m/LTCUSDC-1m-2026-10-27.zip` | `7b6853d73f3d929601442044ed92bb28373b10a65530f8eaeef67c58d9759d97` |
| `trades/LTCUSDC/LTCUSDC-trades-2025-08-29.zip` | `16f5fe126557b666c95cafd2601706a2a14a3c2791c82f446a394e26e77eaca8` |

Detailed local evidence is in the audit chat's artifact directory
`C:/Users/adjop/.codex/visualizations/2026/12/14/01a27370-2a28-7d13-86b1-25e83395c4e8/`:
`ltcusdc-audit.json` (per-part catalog/hash, counters, largest skips and seams)
and `ltcusdc-upstream-audit.json` (all nine source identities, counts and
reconciliation results). Artifacts stay outside the repository.

## Smallest next action and acceptance

Prioritize an explicitly requested native-repair preview for October 27 using
the maintained `dataset_store repair-preview --auto-bounds --native-archive`
flow and verified local native CSV/ZIP inputs. A preview must close over whole
aggregates and same-ms events, reconcile enclosing mixed-candidate seam minutes
and recheck source conflicts and continuity. This audit is not that preview
and grants no repair publication authorization.

Do not synthesize trades for all empty minutes, waive native-ID gaps globally,
or import native files as seven-column aggregates. Any separately authorized
publication must recompute under the writer lock, preserve historical pins,
then pass a complete local rescan. Broader native-source comparison is needed
before certifying the remaining 16,049 skipped native values; their causes and
individual availability remain unproved.

## Supplied-source repair previews — 2026-12-14

The owner supplied the two native CSV paths under Downloads and asked how to
repair the dataset. Both matching original ZIPs were also present. Executed
the maintained `repair-preview --auto-bounds --native-archive` separately per
day at published source `23566ca5d2a2cae9fdf9cf59cfd1385ca5518af9`.
No `repair-publish` was run and all parent catalog pointers remained unchanged.

| Source UTC day | Replacement UTC interval, end exclusive | Native replacement rows | Existing aggregate rows replaced | Uncovered native prints |
| --- | --- | ---: | ---: | ---: |
| 2026-10-27 | 00:02:51.420–00:29:35.873 | 787 | 0 | 787 |
| 2025-08-29 | 14:07:53.323–22:22:23.379 | 32,903 | 13,769 | 2 |

Both previews return `publishable=true`, `conflicts=0`, `issues=[]` and no
native-ID gap within their replacement intervals. Each supplied day reconciles
all 1,440 official minutes; mixed-candidate reconciliation passes 28 enclosing
minutes for October and 496 for August. August uses one envelope covering
both omissions, so it replaces intervening aggregates with native prints.
The larger row count is a change of event grain, not duplicate volume.
Its extra native quantity is 2.484 LTC; exact legacy binary64 expansions in
the removed aggregate quantity remain visible in the preview.

Preview SHA-256 tokens:

- October: `9fb93440223092665bd5aadb876b0e661496403d86bfbe9706b1e811b4dae511`
- August: `1d1e9419f4c09bb2f5bd815ba0ff81e1488c37a372bd389247ed9b1c53ed5b76`

Full preview JSONs are alongside the existing audit artifacts as
`ltcusdc-preview-2026-10-27.json` and `ltcusdc-preview-2025-08-29.json`.
Publication remains a separate action: use the same source/archive/market
arguments with `repair-publish --expected-preview <verified token>`.
If any bound source or parent changes, regenerate and inspect its preview
instead of bypassing a token mismatch. Historical pinned files stay intact.
