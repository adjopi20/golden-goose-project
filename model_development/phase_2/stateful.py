"""Generic prepared-candle model driver; models own all features and geometry."""
from datetime import datetime, timezone
import hashlib
import importlib.util
from math import inf, nextafter
from pathlib import Path
import sys
import pyarrow as pa

from model_development.lifecycle import Session, PreparedModel, VERSION, validate_model
from model_development.phase_2.lifecycle_output import write_result
from model_development.observation_cache import RawPrints, aggregate_candles


from model_development.research_dependencies import bind_clock


def observer(module, request, minutes, cache):
    bind_clock(request.shared_core)
    namespace=getattr(module,'SHARED_INDICATOR_NAMESPACE',None)
    if namespace is not None:
        from model_development.research_dependencies import bind_indicator_namespace
        bind_indicator_namespace(namespace)
    else:
        # The main execution package stays bound; only research indicator lookup uses
        # the declared checkout. Never overwrite an already-loaded indicator package.
        existing=sys.modules.get('indicator')
        if existing is not None and Path(existing.__file__).resolve().parent != (request.shared_core/'indicator').resolve():
            raise ImportError('Mutable/legacy indicator package already loaded; use a clean research process')
        if existing is None:
            init=request.shared_core/'indicator/__init__.py'
            spec=importlib.util.spec_from_file_location('indicator',init,submodule_search_locations=[str(init.parent)])
            package=importlib.util.module_from_spec(spec);sys.modules['indicator']=package;spec.loader.exec_module(package)
    config = dict(request.model_config)
    # The maintained VWAP model uses the same complete-anchor window as Observe.
    raw = getattr(module, 'SUPPORTS_RAW_BACKTEST', False)
    first = config.pop('start_date', None) if raw or module.__file__.endswith('monthly_sd_reversion.py') else None
    last = config.pop('end_date', None) if first is not None else None
    model=module.create_observer(config)
    validate_model(model)
    for name in ('prepare_observation_window','prepare_observation','evaluate_prepared'):
        if not callable(getattr(model,name,None)):
            raise ValueError(f'Unsupported prepared-candle lifecycle capability: {name}')
    import pandas as pd
    end_inclusive = pd.Timestamp(last) + pd.Timedelta(days=1) if last is not None else None
    window=model.prepare_observation_window(first,end_inclusive,cache['source_start_ms'],cache['source_end_ms'])
    start=int(pd.Timestamp(window['effective_start_utc']).timestamp()*1000)
    end=int(pd.Timestamp(window['effective_end_exclusive_utc']).timestamp()*1000)
    if getattr(model, 'needs_observation_prints', False):
        if not getattr(model, 'supports_raw_backtest', False):
            raise ValueError('Model does not declare raw-print Backtest support')
        reader = RawPrints([request.input])
        try:
            schedule = model.prepare_observation_cached(minutes, start_ms=start, as_of_ms=end,
                prints=reader, directory=request.cache_dir/'prepared',
                identity=dict(source=cache['identity'], pyarrow=pa.__version__))
        finally:
            reader.close()
        model.configure_execution(entry_fee_bps=request.fee_bps, exit_fee_bps=request.fee_bps)
        if any(not start <= closing < end for _, closing in schedule):
            raise ValueError('Raw model decision outside replay window')
        return model, schedule, start, end, window
    bars=aggregate_candles(minutes,model.config.base_timeframe,start,end)
    schedule=model.prepare_observation(bars,as_of_ms=end)
    previous=None
    for opening,closing in schedule:
        if not start <= opening < closing <= end or (previous is not None and closing <= previous):
            raise ValueError('Invalid/unsorted model decision schedule')
        previous=closing
    return model,schedule,start,end,window


def drive(session, reader, schedule, start_ms, end_ms, evaluate, *, skip_inert_prints=False):
    """Decisions see pre-print positions; fills/callbacks consume ordered prints."""
    cursor=reader.first(start_ms);limit=reader.first(end_ms)
    iterator=iter(schedule); upcoming=next(iterator,None)
    can_skip = (
        skip_inert_prints and type(session.model) is PreparedModel
        and isinstance(reader, RawPrints) and len(session.portfolios) == 1
    )
    portfolio = next(iter(session.portfolios.values())) if can_skip else None
    processed_prints = 0
    while cursor<limit and cursor[0]<len(reader.groups):
        processed_prints += 1
        tick=reader.tick(cursor);ts=tick['timestamp_ms']
        while upcoming is not None and upcoming[1] <= ts:
            opening,closing=upcoming
            session.decide(lambda:evaluate(opening,closing,ts),ts)
            if session.position_decision is not None:
                session.decide_position(closing, tick, reader)
            upcoming=next(iterator,None)
        session.tick(tick)
        cursor=reader.next(cursor)
        if not can_skip or session.model.pending:
            continue
        boundary = min(limit, reader.first(upcoming[1])) if upcoming is not None else limit
        if cursor >= boundary:
            continue
        position = portfolio.position
        if position is None:
            cursor = boundary
        elif ("pending_add" not in position and portfolio.stop_trigger is None
              and portfolio.target_trigger is None and portfolio.partial_trigger is None):
            sign = 1 if position["direction"] == "long" else -1
            target = position.get("target_price")
            if target is None:
                target = float("inf") if sign == 1 else -float("inf")
            risk_trigger = position.get("risk_trigger_price")
            if risk_trigger is not None and risk_trigger > 0:
                target = min(target, risk_trigger) if sign == 1 else max(target, risk_trigger)
            partial_target = position.get("tp1_target_price")
            if partial_target is not None and not position.get("tp1_filled", False):
                target = min(target, partial_target) if sign == 1 else max(target, partial_target)
            deadline = position["force_exit_timestamp_ms"]
            if session.timed_scale_out is not None and not position.get("tp1_filled", False):
                deadline = min(deadline, position["entry_timestamp_ms"] + session.timed_scale_out[0])
            stop = position["stop"]
            add_limit = position.get("add_limit_price")
            if add_limit is not None:
                order = position.get("add_limit_order")
                if order is not None and order["status"] == "resting":
                    trade_through = nextafter(add_limit, -sign * inf)
                    stop = max(stop, trade_through) if sign == 1 else min(stop, trade_through)
                else:
                    activation = add_limit if order is None else nextafter(add_limit, sign * inf)
                    target = min(target, activation) if sign == 1 else max(target, activation)
            hit = reader.crossing(cursor, boundary, stop, target, sign, force_exit=deadline)
            cursor = hit if hit is not None else boundary
    return dict(skip_inert_prints=can_skip, processed_prints=processed_prints)


def drive_raw(session, reader, schedule, start_ms, end_ms, evaluate):
    """Resolve model print identities and skip only intervals without decisions or crossings."""
    if len(session.portfolios) != 1:
        raise ValueError('Raw prepared replay requires one model account')
    portfolio = next(iter(session.portfolios.values()))
    cursor, cutoff = reader.first(start_ms), reader.first(end_ms)
    consumed = 0

    def tick(ref):
        nonlocal consumed
        session.tick(reader.tick(ref))
        consumed += 1

    def advance(limit):
        nonlocal cursor
        while cursor < limit:
            position = portfolio.position
            if position is None:
                cursor = limit
                return
            if portfolio.stop_trigger is None and portfolio.target_trigger is None:
                sign = 1 if position['direction'] == 'long' else -1
                hit = reader.crossing(cursor, limit, position['stop'], position['target_price'], sign,
                                      force_exit=position['force_exit_timestamp_ms'])
                if hit is None:
                    cursor = limit
                    return
                cursor = hit
            tick(cursor)
            cursor = reader.next(cursor)

    for opening, closing in schedule:
        ref = reader.first(closing)
        print_id = session.model.prepared_print_id(opening)
        if print_id is not None:
            while ref < cutoff and reader.tick(ref)['agg_trade_id'] < print_id:
                ref = reader.next(ref)
            if ref >= cutoff or reader.tick(ref)['agg_trade_id'] != print_id:
                raise ValueError('Prepared entry aggTrade is missing')
        if ref >= cutoff:
            break
        if ref < cursor:
            raise ValueError('Raw model decisions must follow replay print order')
        advance(ref)
        ts = reader.tick(ref)['timestamp_ms']
        session.decide(lambda: evaluate(opening, closing, ts), ts)
        tick(ref)
        cursor = reader.next(ref)
    advance(cutoff)
    return dict(skip_inert_prints=True, processed_prints=consumed)


def drive_timed_exposure(session, reader, start_ms, end_ms, fraction):
    """Replay timed intentions and optional static stops in raw print order."""
    limit = reader.first(end_ms)
    last_exit = exit_ref = stop_trigger = None
    rate = session.config.fee_bps / 10_000

    def close(key, portfolio):
        position = portfolio.position
        tick = reader.tick(exit_ref)
        price = tick['price']
        quantity = position['quantity']
        side = 1 if position['direction'] == 'long' else -1
        gross = side * quantity * (price - position['entry_price'])
        exit_fee = quantity * price * rate
        fees = position['entry_fee'] + exit_fee
        net = gross - fees
        portfolio.equity += net
        risk = position['actual_initial_risk']
        trade = dict(position, exit_timestamp_ms=tick['timestamp_ms'],
                     exit_agg_trade_id=tick['agg_trade_id'], exit_price=price,
                     exit_reason='initial_stop_next_print' if stop_trigger else 'time_exit_next_print',
                     stop_trigger_timestamp_ms=stop_trigger['timestamp_ms'] if stop_trigger else None,
                     gross_pnl_before_costs=gross,
                     exit_fee=exit_fee, fees=fees, pnl=net, r=None if risk is None else net / risk,
                     equity_after_exit=portfolio.equity)
        portfolio.trades.append(trade)
        portfolio.equity_curve.append(dict(timestamp_ms=tick['timestamp_ms'], equity=portfolio.equity))
        portfolio.position = None
        if portfolio.equity <= 0:
            session.insolvent.add(key)
        session.notify('exit_fill', key, trade)

    key, portfolio = next(iter(session.portfolios.items()))
    for _, signal in session.model.signals:
        eligible = signal['entry_eligible_timestamp_ms']
        if portfolio.position is not None:
            position = portfolio.position
            if (eligible < position['force_exit_timestamp_ms']
                    and (exit_ref >= limit or reader.tick(exit_ref)['timestamp_ms'] >= eligible)):
                session.blocks.append((key, dict(signal, setup_id=signal['sample_id'],
                    blocking_setup_id=position['sample_id'], blocking_entry_timestamp_ms=position['entry_timestamp_ms'])))
                continue
            if exit_ref >= limit:
                break
            close(key, portfolio)
            last_exit = exit_ref
        if key in session.insolvent:
            break

        ref = reader.first(max(start_ms, eligible))
        if last_exit is not None and ref <= last_exit:
            ref = reader.next(last_exit)
        if ref >= limit:
            session.notify('entry_rejected', key, dict(reason='no_print_before_cutoff'))
            continue
        tick = reader.tick(ref)
        if tick['timestamp_ms'] > min(signal['entry_deadline_timestamp_ms'],
                                       eligible + session.config.max_entry_delay_ms):
            session.notify('entry_rejected', key, dict(reason='entry_deadline_passed'))
            continue
        price = tick['price']
        stop = signal.get('stop')
        side = 1 if signal['direction'] == 'long' else -1
        distance = None if stop is None else side * (price - stop)
        if distance is not None and distance <= 0:
            session.notify('entry_rejected', key, dict(reason='stop_invalid_at_actual_fill'))
            continue
        if fraction is None:
            quantity = min(portfolio.equity * session.config.risk_fraction / distance,
                           portfolio.equity * session.config.max_leverage / price)
        else:
            quantity = portfolio.equity * fraction / price
        portfolio.position = dict(
            sample_id=signal['sample_id'], direction=signal['direction'], session_day=signal['session_day'],
            entry_timestamp_ms=tick['timestamp_ms'], entry_agg_trade_id=tick['agg_trade_id'],
            entry_price=price, entry_fee=quantity * price * rate, quantity=quantity,
            equity_before_entry=portfolio.equity, stop=stop,
            actual_initial_risk=None if distance is None else quantity * distance,
            force_exit_timestamp_ms=signal['force_exit_timestamp_ms'],
        )
        session.entries[key, signal['sample_id']] = signal
        session.notify('entry_fill', key, portfolio.position)
        exit_ref = reader.first(signal['force_exit_timestamp_ms'])
        stop_trigger = None
        if stop is not None:
            trigger_ref = reader.crossing(reader.next(ref), min(exit_ref, limit), stop, side * inf, side)
            if trigger_ref is not None:
                stop_trigger = reader.tick(trigger_ref)
                exit_ref = reader.next(trigger_ref)
    if portfolio.position is not None and exit_ref < limit:
        close(key, portfolio)
    return dict(indexed_timed_exposure=True,
                processed_fill_prints=sum(session.event_counts.get(k, 0) for k in ('entry_fill', 'exit_fill')))


def finish(session, reader, schedule, start, end, evaluate, request, metadata, *, dates=None, sink=None):
    try:
        if metadata.get('adapter') == 'prepared_raw_lifecycle_v1':
            metadata['replay'] = drive_raw(session, reader, schedule, start, end, evaluate)
            session.model.finish_observation()
        elif 'exposure_fraction' in metadata:
            metadata['replay'] = drive_timed_exposure(session, reader, start, end, metadata['exposure_fraction'])
        else:
            metadata["replay"] = drive(
                session,reader,schedule,start,end,evaluate,
                skip_inert_prints=metadata.get("adapter") == "prepared_linear_single_source_v1",
            )
    finally:
        reader.close()
    from model_development.observation_cache import source_identity
    if source_identity([request.input]) != metadata['source']:
        raise ValueError('Raw source changed during lifecycle replay')
    metadata['lifecycle']=VERSION
    metadata['execution_dependency'] = str(Path(
        __file__ if 'exposure_fraction' in metadata else sys.modules['utils.engine.adapters.paper_execution'].__file__
    ).resolve())
    metadata['code'].update({str(p.resolve()):hashlib.sha256(p.read_bytes()).hexdigest()
        for p in (Path(__file__),Path(__file__).with_name('lifecycle_output.py'),Path(__file__).parents[1]/'lifecycle.py',
                  Path(metadata['execution_dependency']))})
    end_day = end - 1 if metadata.get('adapter') == 'prepared_raw_lifecycle_v1' else end
    dates=dates or [datetime.fromtimestamp(t/1000,timezone.utc).date() for t in (start,end_day)]
    return write_result(session,request.output_dir,metadata,*dates,end,sink=sink)
