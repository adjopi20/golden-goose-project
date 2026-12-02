from __future__ import annotations

import pandas as pd

from indicator.vwap import vwap, vwap_bands, vwap_std


def test_vwap_resets_by_group() -> None:
    result = vwap(pd.Series([10, 20, 100]), pd.Series([1, 3, 2]), pd.Series(["a", "a", "b"]))

    assert result.round(6).to_list() == [10.0, 17.5, 100.0]


def test_vwap_std_and_bands_use_caller_supplied_group_and_multiplier() -> None:
    price = pd.Series([10.0, 20.0, 100.0])
    volume = pd.Series([1.0, 3.0, 2.0])
    group = pd.Series(["a", "a", "b"])
    anchor = vwap(price, volume, group)
    std = vwap_std(price, volume, anchor, group)
    bands = vwap_bands(anchor, std, 2.0)

    assert anchor.round(6).to_list() == [10.0, 17.5, 100.0]
    assert std.round(6).to_list() == [0.0, 2.165064, 0.0]
    assert bands["vwap_upper"].round(6).to_list() == [10.0, 21.830127, 100.0]
    assert bands["vwap_lower"].round(6).to_list() == [10.0, 13.169873, 100.0]


def test_research_vwap_uses_same_weighted_mean_for_anchor_and_windows():
    from indicator.research.vwap import anchored_vwap, anchored_vwap_stats, candle_vwap_window_lookup

    index = pd.to_datetime(["2026-01-31T23:58Z", "2026-01-31T23:59Z", "2026-02-01T00:00Z"])
    stamps = [int(t.timestamp() * 1000) for t in index]
    bars = pd.DataFrame(dict(timestamp_ms=stamps, high=[13, 25, 51], low=[7, 16, 48],
                             close=[10, 19, 51], volume=[1, 3, 2]), index=index)
    stats = anchored_vwap_stats(bars)
    assert stats.vwap.to_list() == [10., 17.5, 50.]
    assert stats["std"].round(6).to_list() == [0., 4.330127, 0.]
    assert anchored_vwap(bars).equals(stats.vwap)
    lookup = candle_vwap_window_lookup(bars)
    assert lookup(stamps[0], stamps[2]) == 17.5
    assert lookup(stamps[1], stamps[2] + 60_000) == 32.
    assert lookup(stamps[0] - 60_000, stamps[0]) is None
    assert candle_vwap_window_lookup(bars, source="close")(stamps[0], stamps[2]) == 16.75
