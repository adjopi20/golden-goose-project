"""Offline Rolling VP ITER-017 policy for the selected Extreme → POC grids."""
from collections import deque
from math import isclose, isfinite

import pandas as pd

from indicator.research.atr import average_true_range
from indicator.volume_profile import build_basic_volume_profile

HOUR = 3_600_000
DAY = 24 * HOUR


def _below(value, minimum):
    return value < minimum and not isclose(value, minimum, rel_tol=1e-12)


def passes_filters(config, signal, price, fee_bps):
    """Evaluate the selected gates at a candidate price without consuming quota."""
    sign = 1 if signal["direction"] == "long" else -1
    risk = sign * (price - signal["stop"])
    reward = sign * (signal["target"] - price)
    if not isfinite(price) or min(price, signal["stop"], signal["target"], risk, reward) <= 0:
        return False
    if _below(risk / reward, config["min_extreme_stop_to_target"]):
        return False
    minimum = config["min_reward_risk"]
    if minimum is not None and _below(reward / risk, minimum):
        return False
    fee_r = price / risk * (2 * fee_bps / 10000)
    if config["max_fee_r"] is not None and _below(config["max_fee_r"], fee_r):
        return False
    fee_tp = (price * (fee_bps / 10000) + signal["target"] * (fee_bps / 10000)) / reward
    if _below(config["max_fee_tp"], fee_tp):
        return False
    if config["tp_atr_band"] == "off":
        return True
    atr = signal["atr"]
    return (atr is not None and atr > 0 and 0.5 <= reward / atr < 2
            and (config["sl_atr_band"] == "off" or risk / atr >= 1))


class RollingPolicy:
    """One independent lane. Feed consecutive aggTrades, including warm-up prints."""

    def __init__(self, config, fee_bps):
        self.config = config
        self.fee_bps = fee_bps
        self.hours = deque(maxlen=config["lookback_bars"])
        self.candles = deque(maxlen=15)
        self.current = []
        self.cursor = None
        self.profile = self.atr = self.candidate = self.window = None
        self.position = None
        self.crossed = False
        self.warming_up = True

    def _close_hour(self):
        prices, quantities = zip(*self.current)
        self.hours.append(pd.DataFrame(dict(price=prices, qty=quantities)))
        if self.config["tp_atr_band"] != "off":
            high, low, close = max(prices), min(prices), prices[-1]
            if self.atr is not None:
                previous = self.candles[-1][2]
                tr = max(high - low, abs(high - previous), abs(low - previous))
                self.atr = self.atr * (1 - 1 / 14) + tr * (1 / 14)
            self.candles.append((high, low, close))
            if len(self.candles) == 15 and self.atr is None:
                bars = pd.DataFrame(self.candles, columns=["high", "low", "close"])
                self.atr = float(average_true_range(bars.high, bars.low, bars.close).iloc[-1])
        if self.candidate:
            long = self.candidate["direction"] == "long"
            val, vah = self.profile["val"], self.profile["vah"]
            inside = val <= prices[-1] < vah if long else val < prices[-1] <= vah
            body = prices[-1] > prices[0] if long else prices[-1] < prices[0]
            self.candidate["confirmed"] = self.crossed and inside and body
        self.current.clear()
        self.crossed = False

    def _open_hour(self, opening):
        if self.current:
            self._close_hour()
        if len(self.hours) < self.hours.maxlen:
            return
        self.rebuild_profile()
        if self.profile["val"] >= self.profile["vah"]:
            self.candidate = None
        if self.candidate and opening >= self.candidate["expiry"]:
            self.candidate = None

    def rebuild_profile(self):
        if len(self.hours) < self.hours.maxlen:
            return
        self.profile = build_basic_volume_profile(
            pd.concat(self.hours, ignore_index=True), n_bins=self.config["profile_bins"],
            value_area_pct=self.config["value_area_fraction"])

    def _first_print(self, stamp, trade_id, price):
        candidate = self.candidate
        if not candidate or not candidate["confirmed"]:
            return
        self.candidate = None
        window = self.window
        if (self.position or stamp >= window["start"] + DAY
                or window["filled"] >= 4 or window["losses"] >= 2):
            return
        signal = dict(direction=candidate["direction"], touch_id=candidate["touch_id"],
                      entry_id=trade_id, entry_ms=stamp, entry_price=price, window_start=window["start"],
                      stop=candidate["extreme"], target=self.profile["poc_price"], atr=self.atr)
        if passes_filters(self.config, signal, price, self.fee_bps):
            return signal

    def _track(self, stamp, trade_id, price, previous):
        profile = self.profile
        if not profile or profile["val"] >= profile["vah"]:
            return
        direction = ("long" if price <= profile["session_low"] else
                     "short" if price >= profile["session_high"] else None)
        if direction and (not self.candidate or direction != self.candidate["direction"]):
            if not self.window or stamp >= self.window["start"] + DAY:
                self.window = dict(start=stamp, filled=0, losses=0)
            self.candidate = dict(direction=direction, touch_id=trade_id, extreme=price,
                                  expiry=(stamp // HOUR + self.hours.maxlen + 1) * HOUR, confirmed=False)
            self.crossed = False
        if not self.candidate:
            return
        val, vah = profile["val"], profile["vah"]
        if self.candidate["direction"] == "long":
            self.candidate["extreme"] = min(self.candidate["extreme"], price)
            self.crossed |= previous < val <= price < vah
        else:
            self.candidate["extreme"] = max(self.candidate["extreme"], price)
            self.crossed |= previous > vah >= price > val

    def ingest(self, tick, *, allow_entry):
        stamp, trade_id = tick["timestamp_ms"], tick["agg_trade_id"]
        price, quantity = tick["price"], tick["quantity"]
        if not all(isfinite(v) and v > 0 for v in (price, quantity)):
            raise ValueError("Invalid aggregate trade")
        if type(stamp) is not int or type(trade_id) is not int or min(stamp, trade_id) < 0:
            raise ValueError("Invalid aggregate trade identity")
        if self.cursor:
            last_ms, last_id, previous = self.cursor
            if trade_id != last_id + 1 or stamp < last_ms:
                raise ValueError("Discontinuous aggregate trades")
            if stamp // HOUR > last_ms // HOUR + 1:
                self.reset_profile()
        else:
            previous = price
        signal = None
        if self.warming_up:
            # The first observed hour may start mid-candle. Only a boundary
            # witnessed on a consecutive stream proves the next hour complete.
            if not self.cursor or self.cursor[0] // HOUR == stamp // HOUR:
                self.cursor = stamp, trade_id, price
                return
            self.warming_up = False
        if not self.current or stamp // HOUR != self.cursor[0] // HOUR:
            self._open_hour(stamp // HOUR * HOUR)
            signal = self._first_print(stamp, trade_id, price)
        self._track(stamp, trade_id, price, previous)
        self.current.append((price, quantity))
        self.cursor = stamp, trade_id, price
        if allow_entry:
            return signal

    def reset_profile(self):
        self.hours.clear()
        self.candles.clear()
        self.current.clear()
        self.candidate = self.profile = self.atr = None
        self.cursor = None
        self.warming_up = True

    def record_fill(self, signal, fill_ms):
        if self.position or signal["entry_id"] != self.cursor[1] or fill_ms < signal["entry_ms"]:
            raise ValueError("Invalid fill for this lane")
        self.window["filled"] += 1
        self.position = dict(signal, deadline_ms=fill_ms + self.config["max_holding_hours"] * HOUR)

    def record_exit(self, exit_ms, net_pnl):
        if not self.position or not isfinite(net_pnl):
            raise ValueError("Missing position or invalid outcome")
        if exit_ms < self.window["start"] + DAY:
            self.window["losses"] = self.window["losses"] + 1 if net_pnl < 0 else 0
        self.position = None
