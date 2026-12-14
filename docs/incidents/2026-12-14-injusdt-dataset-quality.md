# INJUSDT monthly dataset audit — 2026-12-14

Laptop audit at `fd6042d84dd38abb834741317fe47b59694ca9ed`, verified against
GitHub main at entry. Scope is `storage/datasets/assets/INJUSDT/binance-usd-m/main`
and its active SQLite catalog. No dataset write, repair, market replay or
production change was performed.

All 52 active Parquet parts contain 290,916,615 rows (4,215,429,062 bytes),
from 2022-08-17 02:45:12.005 through 2026-11-30 23:59:59.211 UTC. The first
day's local count, first/last ID and timestamps match the checksum-verified
archive. Its first time is consistent with the announced 02:45 UTC launch.
[Binance USD-M launch announcement](https://www.binance.com/en/support/announcement/detail/c562f0d46b0e404c89d9eb8e56a70a2c)

Every active file matches its catalog SHA-256, schema, row count and time
bounds. There are no missing monthly pointers, unreferenced Parquets in the
inspected folder, nulls, invalid prices/quantities or trade ID ranges, rows
outside the named month, backwards timestamps or overlapping native ranges.
Aggregate IDs are strictly increasing across every batch and month seam, so
there are no duplicate aggregate IDs or exact duplicate rows. Import receipts
record 211,193 exact duplicates removed in September 2022. All 52 receipts
are COMMITTED. The source files are absent from their recorded paths. File
identities and catalog pointers remained stable during the scan.

## Confirmed missing coverage

Seven aggregate sequence jumps skip 381,681 IDs, all in August–November 2022.
Eight full UTC days account for 380,116 of these IDs. Each official daily
aggregate archive passed ZIP checksum verification, contains strictly
consecutive IDs and exactly tiles the corresponding local gap.

| Missing UTC day | Official aggregate rows | Aggregate IDs |
|---|---:|---|
| 2022-08-28 | 12,369 | 463,253–475,621 |
| 2022-08-29 | 18,808 | 475,622–494,429 |
| 2022-08-30 | 33,390 | 494,430–527,819 |
| 2022-09-01 | 11,330 | 540,720–552,049 |
| 2022-09-10 | 22,629 | 727,714–750,342 |
| 2022-10-29 | 119,321 | 3,558,870–3,678,190 |
| 2022-11-07 | 104,557 | 4,764,924–4,869,480 |
| 2022-11-14 | 57,712 | 5,479,644–5,537,355 |

The remaining 1,565 skipped aggregate IDs (648,122–649,686) lie between
17:09:33.147 and 17:20:55.595 UTC on 2022-09-06. The official daily and monthly
aggregate archives both exclude that range. Official native trades include
3,480 uncovered prints totaling 462,708.9 INJ, from 17:09:35.269 through
17:20:55.225 UTC.
The local aggregate ranges miss native IDs 1,605,030–1,608,519, of which ten
values are also absent in the checked native source.
[Official native ZIP](https://data.binance.vision/data/futures/um/daily/trades/INJUSDT/INJUSDT-trades-2022-09-06.zip)

On 2026-10-27 the aggregate sequence joins at IDs 285,723,798 and 285,723,799
across a 27-minute time gap. The native archive confirms 10,854 uncovered
prints totaling 133,725.8 INJ from 00:02:47.525 through 00:30:00.623 UTC, in
the range 814,977,771–814,988,626. Two ID values in the interval are also
absent in the checked native source.
[Official native ZIP](https://data.binance.vision/data/futures/um/daily/trades/INJUSDT/INJUSDT-trades-2026-10-27.zip)

Four further days were selected from large time gaps and large native ID
skips. September 12, 2023 and August 29, 2025 had zero native prints outside
the local ranges. April 12, 2024 had one uncovered print (22.5 INJ, ID
343,735,234 at 17:28:47.631 UTC). June 4, 2026 had 2,435 uncovered prints
totaling 97,779.6 INJ across 629 ranges.
[April native ZIP](https://data.binance.vision/data/futures/um/daily/trades/INJUSDT/INJUSDT-trades-2024-04-12.zip)
[June native ZIP](https://data.binance.vision/data/futures/um/daily/trades/INJUSDT/INJUSDT-trades-2026-06-04.zip)

All six native ZIPs and six corresponding 1m ZIPs passed published checksums.
All 8,640 minutes reconcile in OHLC, trade count, base/quote volume and taker
buy volumes. The October 28, 2026 local day matches the official daily
aggregate archive's row count and first/last aggregate IDs and timestamps.

The full scan counts 14,424 empty minutes and 1,226,958 skipped native ID
values across 59,669 seams. These include the confirmed gaps. Individual
availability outside the checked dates has not been established.

For a separately authorized repair, source the eight missing full days as
USD-M `aggTrades`, checking all ID/time seams before import. Use full daily
native CSVs and original ZIPs with `repair-preview --auto-bounds` and
`--native-archive` where aggregate coverage is absent. Inspect the actual
replacement envelope for June 4 because its 629 gaps are scattered through
the day. Require clean source and mixed-candidate verification before
token-bound publication. Preserve existing historical part pins.

Per-part hashes, full measurements, and archive checksum evidence are in the
audit chat artifact directory
`C:/Users/adjop/.codex/visualizations/2026/12/14/01a27370-2a28-7d13-86b1-25e83395c4e8/`
as `injusdt-audit.json` and `injusdt-upstream-*.json`.
