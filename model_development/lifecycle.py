"""Research model/execution lifecycle shared across strategy families.

Models own setup state and geometry. Portfolio is authoritative for executed
quantity/equity; model positions mirror accepted setup identity, not cash.
No transport, deployment, strategy formula or alternative fill engine here.
"""
from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timezone
import math
import sys

from utils.engine.adapters.paper_execution import Config, Portfolio, close_position, on_tick, take_partial, validate_config

VERSION = 'research_lifecycle_v1'


def estimated_roundtrip_fee_r(price, stop, fee_bps):
    """Entry plus exit fee estimate at the known entry price, per initial stop risk."""
    if (any(isinstance(v, bool) for v in (price, stop, fee_bps))
            or not all(math.isfinite(v) for v in (price, stop, fee_bps))
            or price <= 0 or stop <= 0 or price == stop or not 0 <= fee_bps < 10000):
        raise ValueError('Invalid price, stop or per-side fee for fee/R estimate')
    return (2 * fee_bps / 10_000) * price / abs(price - stop)


def validate_model(model):
    names = ('submodels', 'pending', 'positions', 'position_blocks', 'records', 'accept_fill', 'record_exit')
    if any(not hasattr(model, name) for name in names):
        raise ValueError('Unsupported lifecycle model: missing state/fill/exit interface')
    keys = tuple(model.submodels)
    if not keys or len(set(keys)) != len(keys) or model.positions or model.pending:
        raise ValueError('Require unique submodels and fresh empty model state; resume is unsupported')
    return keys


def timing(signal, decision_ms):
    fields = ('feature_as_of_ms', 'feature_available_at_ms', 'decision_timestamp_ms', 'entry_eligible_timestamp_ms')
    if any(type(signal.get(k)) is not int or signal[k] < 0 for k in fields):
        raise ValueError('Missing integer feature/availability/decision/eligibility timing')
    a, b, c, d = (signal[k] for k in fields)
    if not a <= b <= c <= d or c > decision_ms:
        raise ValueError('Signal availability/decision timing is not causal')


class Session:
    def __init__(self, model, config, *, timed_scale_out=None, one_entry_per_utc_day=False,
                 risk_manager=None, position_decision=None, fixed_risk=None,
                 max_entries_per_utc_day=None, max_daily_loss_streak=None, limit_add=None):
        validate_config(config)
        self.model, self.config = model, config
        if fixed_risk is not None and (type(fixed_risk) not in (int, float)
                or not math.isfinite(fixed_risk) or fixed_risk <= 0):
            raise ValueError('Fixed observation risk must be positive and finite')
        self.fixed_risk = fixed_risk
        self.risk_manager = risk_manager
        if risk_manager is not None and not callable(risk_manager):
            raise ValueError("Risk manager requires a callable")
        if position_decision is not None and not callable(position_decision):
            raise ValueError("Position decision requires a callable")
        self.position_decision = position_decision
        self.timed_scale_out = timed_scale_out
        if limit_add is not None:
            if fixed_risk is not None:
                raise ValueError("Fixed-risk observation does not support position additions")
            names = ("trigger_r", "max_quantity_fraction", "max_initial_risk_fraction")
            if (not isinstance(limit_add, dict) or set(limit_add) != set(names)
                    or any(type(limit_add[name]) not in (int, float) or not math.isfinite(limit_add[name])
                           for name in names)
                    or not (limit_add["trigger_r"] > 0 and all(0 < limit_add[name] <= 1 for name in names[1:]))):
                raise ValueError("Invalid retracement limit add settings")
        self.limit_add = limit_add
        if max_entries_per_utc_day is not None and (type(max_entries_per_utc_day) is not int
                or max_entries_per_utc_day <= 0 or (one_entry_per_utc_day and max_entries_per_utc_day != 1)):
            raise ValueError('Invalid UTC daily entry limit')
        if max_daily_loss_streak is not None and (type(max_daily_loss_streak) is not int or max_daily_loss_streak <= 0):
            raise ValueError('Invalid UTC daily loss streak limit')
        self.max_entries_per_utc_day = 1 if one_entry_per_utc_day else max_entries_per_utc_day
        self.max_daily_loss_streak = max_daily_loss_streak
        self.daily_entries, self.daily_losses = {}, {}
        if timed_scale_out is not None:
            partial_ms, final_ms, fraction = timed_scale_out
            if (type(partial_ms) is not int or type(final_ms) is not int
                    or not 0 < partial_ms < final_ms or not 0 < fraction < 1
                    or config.tp1_r is not None):
                raise ValueError("Invalid timed scale-out")
            self.partial_config = replace(config, tp1_fraction=fraction)
        keys = validate_model(model)
        self.portfolios = {k: Portfolio(str(k), [], config.initial_equity, config=config) for k in keys}
        for p in self.portfolios.values():
            p.equity_curve.append(dict(timestamp_ms=None, equity=config.initial_equity))
        self.entries, self.blocks = {}, []
        self.last_order = None
        self.event_counts = {}
        self.entry_rejection_counts = {}
        self.entry_filter_rejections = []
        self.insolvent = set()
        self.add_legs, self.add_fills, self.add_limit_orders = {}, [], []

    def notify(self, kind, key, payload):
        self.event_counts[kind] = self.event_counts.get(kind, 0) + 1
        if kind == 'entry_rejected':
            reason = payload.get('reason', 'unspecified')
            self.entry_rejection_counts[reason] = self.entry_rejection_counts.get(reason, 0) + 1
            if reason in ('entry_fee_r_exceeds_cap', 'entry_stop_distance_exceeds_cap'):
                self.entry_filter_rejections.append(deepcopy(dict(submodel_key=str(key), **payload)))
        callback = getattr(self.model, 'on_execution', None)
        if callback is not None:
            callback(deepcopy(dict(type=kind, submodel_key=key, **payload)))

    def decide(self, callback, decision_ms):
        if type(decision_ms) is not int or (self.last_order and decision_ms < self.last_order[0]):
            raise ValueError('Decision precedes consumed execution data')
        self.check_state()
        for key,signal in tuple(self.model.pending.items()):
            if ((signal.get('expires_at_ms') is not None and decision_ms >= signal['expires_at_ms'])
                    or (signal.get('entry_deadline_timestamp_ms') is not None
                        and decision_ms > signal['entry_deadline_timestamp_ms'])):
                self.cancel_pending(key,decision_ms,'expired_before_next_decision')
        previous=deepcopy(self.model.pending)
        callback()
        for key,signal in previous.items():
            current=self.model.pending.get(key)
            if current is None or current['setup_id'] != signal['setup_id']:
                self.notify('entry_rejected',key,dict(timestamp_ms=decision_ms,reason='model_cancelled_or_replaced',setup_id=signal['setup_id']))
        for block in self.model.position_blocks:
            key = block['submodel_key']
            timing(dict(block, entry_eligible_timestamp_ms=block.get('entry_eligible_timestamp_ms', decision_ms)), decision_ms)
            p = self.portfolios[key]
            if p.position is None or block['blocking_setup_id'] != p.position['sample_id']:
                raise ValueError('Position-block evidence does not match executed position')
            self.blocks.append((key, deepcopy(block)))
        self.model.position_blocks.clear()
        for key, signal in self.model.pending.items():
            if key not in self.portfolios:
                raise ValueError('Unknown pending submodel')
            timing(signal, decision_ms)

    def check_state(self):
        active = {k for k,p in self.portfolios.items() if p.position is not None}
        if active != set(self.model.positions):
            raise ValueError('Model/executor position state diverged')
        for key in active:
            if self.model.positions[key]['setup_id'] != self.portfolios[key].position['sample_id']:
                raise ValueError('Model/executor setup identity diverged')

    def cancel_pending(self, key, timestamp_ms, reason='cancelled', *, details=None):
        signal = self.model.pending.get(key)
        if signal is None:
            return
        if type(timestamp_ms) is not int or timestamp_ms < signal['decision_timestamp_ms']:
            raise ValueError('Cancellation precedes decision')
        del self.model.pending[key]
        self.notify('entry_rejected', key, dict(timestamp_ms=timestamp_ms, reason=reason,
                    setup_id=signal['setup_id'], **(details or {})))

    def manage_risk(self, key, portfolio, tick):
        position = portfolio.position
        update = self.risk_manager(deepcopy(position), dict(tick))
        if update is None:
            return
        update = dict(update)
        add = update.pop("add", None)
        stop = update["stop"]
        side = 1 if position["direction"] == "long" else -1
        if (not math.isfinite(stop) or stop <= 0
                or side * (stop - position["stop"]) < 0
                or side * (tick["price"] - stop) <= 0
                or not math.isfinite(update["risk_trigger_price"])
                or side * (update["risk_trigger_price"] - tick["price"]) <= 0):
            raise ValueError("Invalid stop update or next reward milestone")
        changed = stop != position["stop"]
        position.update(update)
        if changed:
            position.pop("closed_bar_stop_active", None)
            position["risk_stop_updates"] += 1
            portfolio.orders.append(dict(
                sample_id=position["sample_id"], action="STOP_UPDATE",
                timestamp_ms=tick["timestamp_ms"], agg_trade_id=tick["agg_trade_id"],
                stop=stop, locked_r=position["risk_lock_r"],
            ))
            self.notify("stop_update", key, portfolio.orders[-1])
        if add is not None and key not in self.add_legs and "pending_add" not in position:
            self.queue_add(position, add, tick["timestamp_ms"])

    def queue_add(self, position, add, decision_ms):
        if self.fixed_risk is not None:
            raise ValueError('Fixed-risk observation does not support position additions')
        timing(add, decision_ms)
        if (add["decision_timestamp_ms"] != decision_ms or add["entry_eligible_timestamp_ms"] != decision_ms
                or type(add["entry_deadline_timestamp_ms"]) is not int
                or not decision_ms <= add["entry_deadline_timestamp_ms"] < add["force_exit_timestamp_ms"]
                or not math.isfinite(add["trigger_price"]) or add["trigger_price"] <= 0
                or not math.isfinite(add["entry_reference"]) or add["entry_reference"] <= 0
                or not all(0 < add[field] <= 1 for field in ("max_quantity_fraction", "max_initial_risk_fraction"))):
            raise ValueError("Invalid add intention")
        position["pending_add"] = add

    def add_capacity(self, portfolio, price, distance, proposal):
        position = portfolio.position
        return min(
            position["quantity"] * proposal["max_quantity_fraction"],
            position["actual_initial_risk"] * proposal["max_initial_risk_fraction"] / distance,
            portfolio.equity * self.config.max_leverage / price - position.get("remaining_quantity", position["quantity"]),
        )

    def manage_limit_add(self, key, portfolio, position, tick):
        limit = position["add_limit_price"]
        side = 1 if position["direction"] == "long" else -1
        timestamp = tick["timestamp_ms"]
        progress = side * (tick["price"] - limit)
        order = position.get("add_limit_order")
        if portfolio.position is None or portfolio.stop_trigger is not None or portfolio.target_trigger is not None:
            position.pop("add_limit_price")
            if order is not None:
                order.update(status="cancelled", reason="exit_has_priority", end_timestamp_ms=timestamp)
            return
        if order is None:
            if progress < 0:
                return
            order = dict(sample_id=position["sample_id"], status="triggered", limit_price=limit,
                         trigger_timestamp_ms=timestamp, trigger_agg_trade_id=tick["agg_trade_id"],
                         trigger_print_price=tick["price"])
            position["add_limit_order"] = order
            self.add_limit_orders.append(order)
        distance = side * (limit - position["stop"])
        if distance <= 0:
            position.pop("add_limit_price")
            order.update(status="cancelled", reason="limit_at_or_beyond_stop", end_timestamp_ms=timestamp)
        elif order["status"] == "triggered" and progress > 0:
            quantity = self.add_capacity(portfolio, limit, distance, self.limit_add)
            if quantity <= 0:
                position.pop("add_limit_price")
                order.update(status="cancelled", reason="no_leverage_capacity", end_timestamp_ms=timestamp)
                return
            order.update(status="resting", quantity=quantity, placed_timestamp_ms=timestamp,
                         placed_agg_trade_id=tick["agg_trade_id"], stop_at_placement=position["stop"])
        elif order["status"] == "resting" and progress < 0 and portfolio.partial_trigger is None:
            position.pop("add_limit_price")
            proposal = dict(
                **self.limit_add, sample_id=f'{position["sample_id"]}-limit-add', limit_price=limit,
                trigger_price=limit, entry_reference=limit, quantity=order["quantity"],
                decision_timestamp_ms=order["placed_timestamp_ms"],
                entry_deadline_timestamp_ms=position["force_exit_timestamp_ms"] - 1,
                evidence=dict(trigger_agg_trade_id=order["trigger_agg_trade_id"],
                              placed_agg_trade_id=order["placed_agg_trade_id"], trade_through_price=tick["price"]),
            )
            reason = self.fill_add(key, portfolio, tick, proposal)
            order.update(status="cancelled" if reason else "filled", end_timestamp_ms=timestamp,
                         end_agg_trade_id=tick["agg_trade_id"])
            if reason:
                order["reason"] = reason

    def fill_add(self, key, portfolio, tick, proposal):
        position = portfolio.position
        is_limit = "limit_price" in proposal
        price, timestamp = proposal.get("limit_price", tick["price"]), tick["timestamp_ms"]
        side = 1 if position["direction"] == "long" else -1
        distance = side * (price - position["stop"])
        deadline = proposal["entry_deadline_timestamp_ms"]
        invalid_price = (side * (tick["price"] - price) >= 0 if is_limit
                         else side * (price - proposal["trigger_price"]) <= 0)
        if (timestamp > deadline or distance <= 0 or invalid_price or (
                not is_limit and timestamp - proposal["decision_timestamp_ms"] > self.config.max_entry_delay_ms)):
            reason = "expired_or_invalid_fill"
            self.notify("add_rejected", key, dict(timestamp_ms=timestamp, reason=reason))
            return reason
        quantity = self.add_capacity(portfolio, price, distance, proposal)
        if quantity <= 0 or (is_limit and quantity < proposal["quantity"] and
                             not math.isclose(quantity, proposal["quantity"], rel_tol=1e-12)):
            reason = "no_leverage_capacity" if quantity <= 0 else "placed_quantity_exceeds_current_cap"
            self.notify("add_rejected", key, dict(timestamp_ms=timestamp, reason=reason))
            return reason
        if is_limit:
            quantity = min(quantity, proposal["quantity"])
        config = replace(
            self.config, risk_fraction=quantity * distance / portfolio.equity,
            max_leverage=quantity * price / portfolio.equity, tp1_r=None, tp1_fraction=None,
        )
        signal = dict(
            sample_id=position["sample_id"], session_day=position["session_day"], direction=position["direction"],
            stop=position["stop"], entry_reference=proposal["entry_reference"],
            entry_eligible_timestamp_ms=timestamp if is_limit else proposal["decision_timestamp_ms"],
            entry_deadline_timestamp_ms=deadline,
            force_exit_timestamp_ms=position["force_exit_timestamp_ms"],
        )
        leg = Portfolio(portfolio.label, [signal], portfolio.equity, config=config)
        on_tick(leg, dict(tick, price=price) if is_limit else tick, config)
        if leg.position is None:
            raise ValueError("Executor rejected validated add")
        fill = dict(
            sample_id=position["sample_id"], pattern_id=proposal["sample_id"],
            direction=position["direction"], entry_timestamp_ms=timestamp, entry_agg_trade_id=tick["agg_trade_id"],
            entry_price=price, quantity=leg.position["quantity"], stop_at_fill=position["stop"],
            stop_risk=leg.position["actual_initial_risk"], entry_fee=leg.position["entry_fee"],
            decision_timestamp_ms=proposal["decision_timestamp_ms"], trigger_price=proposal["trigger_price"],
            evidence=deepcopy(proposal.get("evidence", {})), status="open",
        )
        self.add_legs[key] = leg, fill
        self.add_fills.append(fill)
        self.notify("add_fill", key, fill)

    def settle_add(self, key, portfolio, tick, event, trade):
        leg, fill = self.add_legs.pop(key)
        close_position(leg, tick, trade["exit_reason"], leg.config)
        add = leg.trades[-1]
        fill.update(
            status="closed", exit_timestamp_ms=add["exit_timestamp_ms"], exit_agg_trade_id=add["exit_agg_trade_id"],
            exit_price=add["exit_price"], exit_reason=add["exit_reason"], exit_fee=add["exit_fee"],
            gross_pnl=add["gross_pnl_before_costs"], net_pnl=add["pnl"],
        )
        trade.update(
            capital_add_entry_timestamp_ms=fill["entry_timestamp_ms"],
            capital_add_entry_price=fill["entry_price"], capital_add_exit_price=add["exit_price"],
            capital_add_quantity=fill["quantity"], capital_add_fees=add["fees"], capital_add_net_pnl=add["pnl"],
        )
        for field in ("entry_fee", "exit_fee", "fees", "gross_pnl_before_costs", "pnl"):
            trade[field] += add[field]
        portfolio.equity += add["pnl"]
        portfolio.equity_curve[-1]["equity"] = portfolio.equity
        trade["equity_after_exit"] = portfolio.equity
        trade["r"] = trade["pnl"] / trade["actual_initial_risk"]
        event["quantity"] += add["quantity"]
        event["fee"] += add["exit_fee"]
        trade["remaining_exit_quantity"] = event["quantity"]
        trade["final_exit_fee"] = event["fee"]

    def decide_position(self, boundary, tick, reader):
        for key, portfolio in self.portfolios.items():
            position = portfolio.position
            if (position is None or position.get("scheduled_exit")
                    or portfolio.stop_trigger is not None or portfolio.target_trigger is not None
                    or portfolio.partial_trigger is not None or boundary >= position["force_exit_timestamp_ms"]
                    or tick["timestamp_ms"] >= position["force_exit_timestamp_ms"]):
                continue
            update = self.position_decision(dict(position), boundary, reader)
            if update is None:
                continue
            stop = update.get("stop")
            reason = update.get("exit_reason")
            add = update.get("add")
            if sum(value is not None for value in (stop, reason, add)) != 1:
                raise ValueError("Position decision requires exactly one stop, exit or add")
            if add is not None:
                if key in self.add_legs:
                    continue
                self.queue_add(position, add, boundary)
                continue
            if reason is not None:
                if not isinstance(reason, str) or not reason:
                    raise ValueError("Position exit requires a reason")
                position["scheduled_exit"] = reason
                continue
            side = 1 if position["direction"] == "long" else -1
            if not math.isfinite(stop) or stop <= 0 or side * (stop - position["stop"]) <= 0:
                raise ValueError("Position decision must strictly protect the stop")
            position["stop"] = stop
            position["risk_stop_updates"] += 1
            position["closed_bar_stop_active"] = True
            if self.risk_manager is None:
                entry = position["entry_price"]
                position["risk_lock_r"] = side * (stop - entry) / abs(entry - position["initial_stop"])
            event = dict(sample_id=position["sample_id"], action="STOP_UPDATE",
                         timestamp_ms=boundary, stop=stop, locked_r=position["risk_lock_r"])
            portfolio.orders.append(event)
            self.notify("stop_update", key, event)

    def tick(self, tick):
        order = (tick['timestamp_ms'], tick['agg_trade_id'])
        if (any(type(x) is not int or x < 0 for x in order)
                or not math.isfinite(tick['price']) or tick['price'] <= 0
                or (self.last_order is not None and order <= self.last_order)):
            raise ValueError('Invalid or non-increasing execution print')
        self.check_state()
        for key,p in self.portfolios.items():
            if p.position is not None:
                count = len(p.orders)
                position = p.position
                if self.timed_scale_out is not None:
                    partial_ms, _, _ = self.timed_scale_out
                    ts = tick['timestamp_ms']
                    side = 1 if position['direction'] == 'long' else -1
                    if (not position.get('tp1_filled') and p.stop_trigger is None
                            and (self.limit_add is None or (p.target_trigger is None and not position.get("scheduled_exit")))
                            and position['entry_timestamp_ms'] + partial_ms <= ts < position['force_exit_timestamp_ms']
                            and side * (tick['price'] - position['stop']) > 0):
                        p.partial_trigger = dict(timestamp_ms=position['entry_timestamp_ms'] + partial_ms)
                        take_partial(p, tick, self.partial_config)
                        p.orders[-1]['reason'] = 'timed_partial_next_print'
                if position.get("scheduled_exit"):
                    close_position(p, tick, position["scheduled_exit"], self.config)
                else:
                    if self.limit_add is not None and p.partial_trigger is not None:
                        side = 1 if position["direction"] == "long" else -1
                        if (tick["timestamp_ms"] >= position["force_exit_timestamp_ms"]
                                or side * (tick["price"] - position["stop"]) <= 0):
                            p.partial_trigger = None
                    on_tick(p, tick, self.config)
                # Only intentions armed before this print may fill on it.
                add = position.get("pending_add")
                if (self.risk_manager is not None and p.position is not None
                        and p.stop_trigger is None and p.target_trigger is None):
                    self.manage_risk(key, p, tick)
                if add is not None:
                    position.pop("pending_add")
                if (add is not None and p.position is not None and p.stop_trigger is None
                        and p.target_trigger is None and p.partial_trigger is None):
                    self.fill_add(key, p, tick, add)
                for event in p.orders[count:]:
                    if event['action'] == 'PARTIAL_EXIT':
                        self.notify('partial_fill', key, event)
                    elif event['action'] == 'EXIT':
                        trade = p.trades[-1]
                        if 'entry_risk_fraction' in position:
                            trade['planned_risk_fraction'] = position['entry_risk_fraction']
                        if "initial_stop" in position:
                            trade.update(
                                initial_stop=position["initial_stop"], final_stop=position["stop"],
                                risk_lock_r=position["risk_lock_r"],
                                risk_stop_updates=position["risk_stop_updates"],
                                stop=position["initial_stop"],
                            )
                            if trade["exit_reason"] == "initial_stop_next_print":
                                if position.get("closed_bar_stop_active"):
                                    trade["exit_reason"] = "adaptive_stop_next_print"
                                elif position["risk_lock_r"] >= 0:
                                    trade["exit_reason"] = "risk_lock_stop_next_print"
                                event["reason"] = trade["exit_reason"]
                        if self.timed_scale_out is not None:
                            trade.update(
                                tp1_fraction=self.timed_scale_out[2],
                                tp1_filled=position.get('tp1_filled', False),
                                tp1_price=position.get('tp1_fill_price'),
                                tp1_timestamp_ms=position.get('tp1_timestamp_ms'),
                                remaining_exit_quantity=position.get('remaining_quantity', position['quantity']),
                                partial_gross=position.get('partial_gross', 0.0),
                                partial_exit_fee=position.get('partial_fee', 0.0),
                                final_exit_fee=event['fee'],
                            )
                        if key in self.add_legs:
                            self.settle_add(key, p, tick, event, trade)
                        if self.max_daily_loss_streak is not None:
                            exit_day = trade["exit_timestamp_ms"] // 86_400_000
                            loss_day, streak = self.daily_losses.get(key, (None, 0))
                            streak = streak if loss_day == exit_day else 0
                            self.daily_losses[key] = (exit_day, streak + 1 if trade["pnl"] < 0 else 0)
                        if self.fixed_risk is None and p.equity <= 0:
                            self.insolvent.add(key)
                        self.model.record_exit(key, price=tick['price'], timestamp_ms=tick['timestamp_ms'], reason=trade['exit_reason'])
                        self.model.records[key].clear()
                        self.notify('exit_fill', key, dict(event, trade=trade))
                if "add_limit_price" in position:
                    self.manage_limit_add(key, p, position, tick)
                # Never close and re-enter using the same print.
                continue
            pending = self.model.pending.get(key)
            if pending is None:
                continue
            timing(pending, tick['timestamp_ms'])
            ts = tick['timestamp_ms']
            eligible = pending['entry_eligible_timestamp_ms']
            if ts < eligible:
                continue
            expires = pending.get('expires_at_ms')
            deadline = pending.get('entry_deadline_timestamp_ms')
            if ((expires is not None and ts >= expires) or (deadline is not None and ts > deadline)
                    or ts - pending.get('intended_entry_eligible_timestamp_ms', eligible) > self.config.max_entry_delay_ms):
                self.cancel_pending(key, ts, 'entry_expired_or_late')
                continue
            if self.fixed_risk is None and p.equity <= 0:
                self.insolvent.add(key)
                self.cancel_pending(key, ts, 'insufficient_equity')
                continue
            entry_day = ts // 86_400_000
            loss_day, streak = self.daily_losses.get(key, (None, 0))
            if self.max_daily_loss_streak is not None and loss_day == entry_day and streak >= self.max_daily_loss_streak:
                self.cancel_pending(key, ts, 'daily_loss_streak_limit')
                continue
            counted_day, entry_count = self.daily_entries.get(key, (None, 0))
            if counted_day != entry_day:
                entry_count = 0
            if self.max_entries_per_utc_day is not None and entry_count >= self.max_entries_per_utc_day:
                self.cancel_pending(key, ts, 'daily_entry_limit')
                continue
            cap = pending.get('max_entry_stop_fraction')
            if cap is not None:
                if not math.isfinite(cap) or cap <= 0:
                    raise ValueError('Invalid maximum entry-to-stop fraction')
                if abs(tick['price'] - pending['stop']) / tick['price'] > cap:
                    self.cancel_pending(key, ts, 'entry_stop_distance_exceeds_cap', details=dict(
                        candidate_price=tick['price'], stop=pending['stop'], max_entry_stop_fraction=cap,
                        actual_entry_stop_fraction=abs(tick['price'] - pending['stop']) / tick['price']))
                    continue
            fee_cap = pending.get('max_fee_r')
            if fee_cap is not None:
                if type(fee_cap) not in (int, float) or not math.isfinite(fee_cap) or fee_cap <= 0:
                    raise ValueError('Maximum fee/R must be positive and finite')
                side = 1 if pending['direction'] == 'long' else -1
                if side * (tick['price'] - pending['stop']) > 0:
                    estimate = estimated_roundtrip_fee_r(tick['price'], pending['stop'], self.config.fee_bps)
                    if estimate > fee_cap and not math.isclose(estimate, fee_cap, rel_tol=1e-12, abs_tol=1e-12):
                        self.cancel_pending(key, ts, 'entry_fee_r_exceeds_cap', details=dict(
                            candidate_price=tick['price'], stop=pending['stop'], max_fee_r=fee_cap,
                            estimated_roundtrip_fee_r=estimate, fee_bps_per_side=self.config.fee_bps))
                        continue
                    pending['estimated_fee_r_at_fill'] = estimate
            entry_config = self.config
            if self.fixed_risk is not None and 'entry_risk_fraction' in pending:
                raise ValueError('Fixed-risk observation does not support entry risk multipliers')
            if 'entry_risk_fraction' in pending:
                risk_fraction = pending['entry_risk_fraction']
                if type(risk_fraction) not in (int, float) or not 0 < risk_fraction < 1:
                    raise ValueError('Entry risk fraction must be strictly between 0 and 1')
                entry_config = replace(self.config, risk_fraction=risk_fraction)
            proposal = self.model.accept_fill(key, price=tick['price'], timestamp_ms=ts)
            if key in self.model.pending:
                raise ValueError('accept_fill must consume the pending intention')
            if proposal is None:
                if key in self.model.positions:
                    raise ValueError('Rejected geometry left a model position')
                self.notify('entry_rejected', key, dict(timestamp_ms=ts, reason='model_geometry', setup_id=pending['setup_id']))
                continue
            side = 1 if proposal['direction'] == 'long' else -1 if proposal['direction'] == 'short' else 0
            distance = side * (tick['price']-proposal['stop'])
            target = proposal.get('target')
            if (not side or not math.isfinite(distance) or distance <= 0 or proposal['stop'] <= 0
                    or (target is not None and (not math.isfinite(target) or side*(target-tick['price']) <= 0))):
                raise ValueError('Invalid accepted entry geometry')
            force = proposal.get('force_exit_timestamp_ms', sys.maxsize)
            if type(force) is not int or force <= ts:
                raise ValueError('Accepted time exit must follow entry')
            if self.timed_scale_out is not None:
                force = ts + self.timed_scale_out[1]
            elif 'exit_after_fill_ms' in proposal:
                delay = proposal['exit_after_fill_ms']
                if type(delay) is not int or delay <= 0:
                    raise ValueError('Invalid fill-relative exit duration')
                force = ts + delay
            signal = dict(proposal, sample_id=proposal['setup_id'],
                session_day=proposal.get('session_day', datetime.fromtimestamp(ts/1000, timezone.utc).date().isoformat()),
                entry_reference=proposal.get('entry_reference', tick['price']),
                entry_eligible_timestamp_ms=eligible, entry_deadline_timestamp_ms=deadline if deadline is not None else ts,
                force_exit_timestamp_ms=force)
            self.entries[key, signal['sample_id']] = deepcopy(signal)
            p.signals.append(signal)
            p.target_r = side*(target-tick['price'])/distance if target is not None else None
            if self.fixed_risk is None:
                on_tick(p, tick, entry_config)
            else:
                # A sizing-only reference reuses native fills/fees without equity or leverage caps.
                cash = p.equity
                p.equity = 2 * self.fixed_risk
                try:
                    on_tick(p, tick, replace(entry_config, risk_fraction=.5,
                                             max_leverage=tick['price'] / distance))
                finally:
                    p.equity = cash
                if p.position is not None:
                    p.position['equity_before_entry'] = cash
            if p.position is None:
                raise ValueError('Executor rejected geometry already accepted by model')
            if self.fixed_risk is not None and not math.isclose(
                    p.position['actual_initial_risk'], self.fixed_risk, rel_tol=1e-12, abs_tol=1e-12):
                raise ValueError('Observation entry did not retain the requested fixed risk')
            # Retain the exact absolute model target, avoiding ratio reconstruction drift.
            p.position['target_price'] = target
            if entry_config is not self.config:
                p.position['entry_risk_fraction'] = entry_config.risk_fraction
            if self.risk_manager is not None or self.position_decision is not None:
                p.position.update(initial_stop=p.position["stop"], risk_stop_updates=0, risk_lock_r=-1.0)
            if self.risk_manager is not None:
                self.manage_risk(key, p, tick)
            if self.limit_add is not None:
                limit = tick["price"] + side * self.limit_add["trigger_r"] * distance
                if math.isfinite(limit) and limit > 0:
                    p.position["add_limit_price"] = limit
            if self.max_entries_per_utc_day is not None:
                self.daily_entries[key] = (entry_day, entry_count + 1)
            self.notify('entry_fill', key, dict(p.orders[-1], position=p.position))
        self.last_order = order
        self.check_state()


class PreparedModel:
    """Compatibility normalization for complete prepared intentions, no strategy rules."""
    submodels = ('prepared',)

    def __init__(self, signals):
        lanes = signals if isinstance(signals, dict) else {'prepared': signals}
        if not lanes or any(not isinstance(key, str) or not key for key in lanes):
            raise ValueError('Require named prepared portfolios')
        self.submodels = tuple(lanes)
        for rows in lanes.values():
            if len({s['sample_id'] for s in rows}) != len(rows):
                raise ValueError('Duplicate prepared setup identity within portfolio')
        self.signals = sorted(((key, deepcopy(s)) for key, rows in lanes.items() for s in rows),
                              key=lambda item: (item[1]['entry_eligible_timestamp_ms'], item[0], item[1]['sample_id']))
        self.pending, self.positions, self.position_blocks = {}, {}, []
        self.records = {key: [] for key in lanes}
        self.index = 0

    def evaluate_at(self, boundary, decision_ms):
        while self.index < len(self.signals) and self.signals[self.index][1]['entry_eligible_timestamp_ms'] == boundary:
            key, original = self.signals[self.index]; self.index += 1
            signal = dict(original, setup_id=original['sample_id'],
                          intended_entry_eligible_timestamp_ms=original['entry_eligible_timestamp_ms'],
                          decision_timestamp_ms=max(decision_ms, original['decision_timestamp_ms']))
            signal['entry_eligible_timestamp_ms'] = max(signal['entry_eligible_timestamp_ms'], signal['decision_timestamp_ms'])
            if key in self.positions:
                self.position_blocks.append(dict(signal, submodel_key=key,
                    blocking_setup_id=self.positions[key]['setup_id'],
                    blocking_entry_timestamp_ms=self.positions[key]['entry_timestamp_ms']))
            else:
                if key in self.pending:
                    raise ValueError('Prepared model requires at most one unfilled intention per lane')
                self.pending[key] = signal

    def accept_fill(self, key, *, price, timestamp_ms):
        signal = self.pending.pop(key)
        side = 1 if signal['direction']=='long' else -1
        if side*(price-signal['stop']) <= 0:
            return None
        position = dict(signal, entry_timestamp_ms=timestamp_ms)
        self.positions[key] = position
        return deepcopy(position)

    def record_exit(self, key, **kwargs):
        del self.positions[key]
