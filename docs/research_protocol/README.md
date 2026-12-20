# Protokol riset kanonik

Mulai sesi melalui [AGENTS](../../AGENTS.md). Muat bagian relevan dengan tugas.
Model berada di model_development/models/<model>; BRIEF menunjuk aturan dan
status family. Protokol berlaku untuk semua model dan AI.

| Pertanyaan | Dokumen |
| --- | --- |
| Premis, Observe/Selection/Final OOS, Backtest, ITER/checkpoint, metrik | [PROTOCOL](PROTOCOL.md) |
| Schema, receipt, output, gross/net dan provenance | [OUTPUT_CONTRACT](OUTPUT_CONTRACT.md) |
| Reuse, candle, VWAP/CVD dan konvensi research | [RESEARCH_CONVENTIONS](RESEARCH_CONVENTIONS.md) |
| Rumus, seed, warm-up MA/ATR/ADX | [TECHNICAL_INDICATOR_STANDARD](TECHNICAL_INDICATOR_STANDARD.md) |
| Interface model dan Observe | [OBSERVER](OBSERVER.md) |
| Definisi order flow terukur | [ORDER_FLOW](ORDER_FLOW.md) |

Panduan CLI/GUI ada di [Model Development](../../model_development/README.md).
Katalog parameter berada di docs/catalogue; setting efektif strategi dan
source identities tetap dicatat runner existing. Source/kontrak pin yang
berbeda tidak boleh disamakan berdasarkan nama indikator saja.

Riwayat migrasi dan proposal lama disimpan di
[arsip](../archive/context-2026-12-20/docs/research_protocol/README.md).
Riwayat tidak menyatakan capability atau status deployment sekarang.
