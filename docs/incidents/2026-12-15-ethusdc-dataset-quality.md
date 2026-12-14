# ETHUSDC monthly dataset audit — 2026-12-15

Read-only laptop audit of `storage/datasets/assets/ETHUSDC/binance-usd-m/main`
at source commit `10302ff67ede4b031452be82567b4f740e14eaff`. The active catalog
has 34 monthly Parquet parts, 431,108,956 rows and 6,693,308,575 bytes. Its
UTC coverage begins at 2024-01-04 12:36:20.632 (aggregate ID 1) and ends at
2026-10-31 23:59:58.610. The first day's 2,220 local aggregates have the
same first/last IDs, timestamps and count as the checksum-verified
[official daily archive](https://data.binance.vision/data/futures/um/daily/aggTrades/ETHUSDC/ETHUSDC-aggTrades-2024-01-04.zip).

Every active part matches its catalog SHA-256, schema, row count and time
bounds. All import receipts are COMMITTED. There are no missing part files,
unreferenced Parquets in this folder, null trade fields, invalid prices or
quantities, invalid ID ranges, out-of-month rows, reversed timestamps,
duplicate aggregate IDs or overlapping native ranges. Catalog and file pins
remained unchanged during the scan. The original combined import file is no
longer present at the source path recorded in the receipts. No dataset write,
repair or research replay occurred.

## Confirmed missing coverage

| UTC date | Finding | Official source |
|---|---|---|
| 2026-10-28 | Entire day absent: **425,428 aggregates**, IDs 429,368,482–429,793,909. Local Oct 27 ends at 429,368,481 and Oct 29 starts at 429,793,910. | [Daily aggTrades ZIP](https://data.binance.vision/data/futures/um/daily/aggTrades/ETHUSDC/ETHUSDC-aggTrades-2026-10-28.zip), checksum verified. |
| 2026-10-27 | **13,804 native trades / 10,331.777 ETH** outside local aggregate ID ranges at 00:02:48.277–00:30:04.543. Aggregate IDs are consecutive; the local Oct 27 count and endpoints match the official aggregate archive, so this hole also exists in that aggregate source. | [Daily native trades ZIP](https://data.binance.vision/data/futures/um/daily/trades/ETHUSDC/ETHUSDC-trades-2026-10-27.zip) and [1m ZIP](https://data.binance.vision/data/futures/um/daily/klines/ETHUSDC/1m/ETHUSDC-1m-2026-10-27.zip), checksums and all 1,440 minutes verified. |
| 2026-06-02 | **998 native trades / 1,748.988 ETH** outside local aggregate ranges in 176 runs throughout the day; largest run is 197 prints at 15:26:38 UTC. | [Native trades ZIP](https://data.binance.vision/data/futures/um/daily/trades/ETHUSDC/ETHUSDC-trades-2026-06-02.zip) and [1m ZIP](https://data.binance.vision/data/futures/um/daily/klines/ETHUSDC/1m/ETHUSDC-1m-2026-06-02.zip), checksums and all 1,440 minutes verified. |
| 2025-08-29 | **26 native trades / 17.961 ETH** outside local aggregate ranges in five runs. | [Native trades ZIP](https://data.binance.vision/data/futures/um/daily/trades/ETHUSDC/ETHUSDC-trades-2025-08-29.zip) and [1m ZIP](https://data.binance.vision/data/futures/um/daily/klines/ETHUSDC/1m/ETHUSDC-1m-2025-08-29.zip), checksums and all 1,440 minutes verified. |

The Oct 28 aggregate archive has 425,428 rows and exactly fills the local
aggregate-ID and time seam. The Oct 27 official aggregate archive has 405,303
rows, matching local count and endpoints; both archive ZIP checksums passed.
All four sampled native days reconcile exactly against their official 1m
OHLC, trade count, base/quote volume and taker-buy volume. The fourth sample,
2024-08-27, has no uncovered native trade despite large native-ID skips.

The full scan found 2,588 empty minutes and 2,531,980 skipped underlying
native-ID values across 1,367,804 seams. A skipped ID alone does not establish
a missing trade. Only the four official native days were checked against
complete native and 1m sources; other dates are not certified native-complete.

November 2026 is outside the local catalog, which stops at Oct 31. Binance
publishes a [November 2026 monthly aggTrades archive](https://data.binance.vision/data/futures/um/monthly/aggTrades/ETHUSDC/ETHUSDC-aggTrades-2026-11.zip)
with a published checksum; its contents were not audited here. If the intended
cutoff is Nov 30, that whole month still needs ingestion and validation.

For a separately requested repair, obtain official USD-M aggTrades for Oct 28
and validate the ID/time seams. The three verified native omissions need their
daily native CSV and original ZIP, followed by `repair-preview --auto-bounds
--native-archive`; inspect the replacement envelope and source conflicts before
any token-bound publication. The scattered June 2 omissions may require a
wide replacement envelope. Preserve historical part pins.

Detailed per-part scan and upstream comparisons are in the chat artifact
directory `C:/Users/adjop/.codex/visualizations/2026/12/14/01a27370-2a28-7d13-86b1-25e83395c4e8/`
as `ethusdc-audit.json` and `ethusdc-upstream-*.json`.
