"""Adaptive consolidation and source-start readiness, without market studies."""
from copy import deepcopy
from dataclasses import asdict
import json
import hashlib

import pandas as pd
import pytest

from model_development.models.trend_following_weekly.strategy import Config, WeeklyTrend, DAY
from model_development.models.trend_following_weekly.tests.test_weekly_trend import (
    MODEL, START, END, prepare, replay, source,
)
from model_development.observation_cache import RawPrints, candle_cache
from model_development.phase_1.observe import main
from model_development.research_storage import read_batch

SMALL = ([100., 98., 102., 100.], [1., 1., 1., 10.])
EVENTS = {
    -1: ([100., 90., 110., 100.], [1., 1., 1., 10.]),
    0: SMALL, 1: SMALL, 2: SMALL,
    3: ([100., 112., 110.], [1., 100., 100.]),
    4: ([110., 114., 112.], [1., 100., 100.]),
    5: ([112., 101.5, 101.5], [1., 1., 1.]),
}


def adaptive(mode="anchored", **settings):
    return Config(**dict(dict(context_mode="adaptive", variants="C", profile_mode=mode), **settings))


@pytest.mark.parametrize("mode", ["rolling", "anchored"])
@pytest.mark.parametrize("mirror", [False, True])
def test_adaptive_base_excludes_impulse_and_keeps_c_fill_stop_exit(tmp_path, mode, mirror):
    model, reader, schedule = prepare(tmp_path, EVENTS, config=adaptive(mode), mirror=mirror)
    try:
        rows = replay(model, reader, schedule)
    finally:
        reader.close()
    context = model.contexts[0]
    attempt = model.attempts[0]
    assert context["anchor_start_ms"] == START
    assert context["known_at_ms"] == START + 3*DAY
    assert context["seed_days"] == 3
    assert attempt["d0_ms"] == START + 3*DAY
    assert attempt["profile"]["start_ms"] == START
    assert attempt["profile"]["end_exclusive_ms"] == START + 3*DAY
    assert attempt["profile"]["high"] == 102 and attempt["profile"]["low"] == 98
    trade = next(r for r in rows if r["setup_id"] == attempt["setup_id"]+":C")
    assert trade["entry_timestamp_ms"] == START + 5*DAY
    assert trade["exit_timestamp_ms"] == START + 6*DAY
    assert trade["direction"] == ("short" if mirror else "long")
    assert trade["exit_reason"] == "failed_breakout_close_next_print"
    expected_stop = 100 + (1 if mirror else -1)*.1*attempt["atr_d0"]
    assert trade["stop"] == pytest.approx(expected_stop)
    assert trade["quantity"]*abs(trade["entry_price"]-trade["stop"]) == pytest.approx(10.)
    assert trade["net_pnl"] == pytest.approx(trade["gross_pnl"]-trade["fees"])


def test_expansion_releases_base_and_new_base_does_not_wait_fourteen_days(tmp_path):
    events = dict(EVENTS)
    events.update({3: ([100., 85., 115., 100.], [1., 1., 1., 10.]),
                   4: SMALL, 5: SMALL, 6: SMALL})
    model, reader, schedule = prepare(tmp_path, events, config=adaptive())
    try:
        replay(model, reader, schedule)
    finally:
        reader.close()
    first, second = model.contexts[:2]
    assert first["status"] == "invalidated_by_expansion"
    assert first["invalidated_at_ms"] == START+4*DAY
    assert second["anchor_start_ms"] == START+4*DAY
    assert second["known_at_ms"] == START+7*DAY
    assert second["known_at_ms"]-first["invalidated_at_ms"] < 14*DAY


def test_base_boundaries_do_not_expand_with_failed_breakout_wick(tmp_path):
    events = dict(EVENTS)
    events[4] = ([110., 99., 100.], [1., 1., 10.])
    model, reader, schedule = prepare(tmp_path, events, config=adaptive())
    try:
        replay(model, reader, schedule)
    finally:
        reader.close()
    assert model.attempts[0]["state"] == "failed_acceptance"
    assert model.contexts[0]["seed_high"] == 102
    assert model.contexts[0]["seed_low"] == 98
    assert model.attempts[0]["edge"] == 102


def test_failed_confirmation_with_expansion_releases_anchor(tmp_path):
    events = dict(EVENTS)
    events[4] = ([110., 85., 115., 100.], [1., 1., 1., 10.])
    model, reader, schedule = prepare(tmp_path, events, config=adaptive())
    try:
        replay(model, reader, schedule)
    finally:
        reader.close()
    assert model.attempts[0]['state'] == 'failed_acceptance'
    assert model.contexts[0]['status'] == 'invalidated_by_expansion'
    assert model.attempts[0]['status']['C'] == 'failed_acceptance'


def test_longest_valid_suffix_and_no_backdated_recognition(tmp_path):
    events = {-9: ([100., 85., 115., 100.], [1., 1., 1., 10.])}
    events.update({day: SMALL for day in range(-8, 1)})
    model, reader, _ = prepare(tmp_path, events, config=adaptive())
    try:
        model.evaluate_prepared(START, decision_timestamp_ms=START+DAY)
    finally:
        reader.close()
    assert model.contexts[0]["seed_days"] == 9
    assert model.contexts[0]["anchor_start_ms"] == START-8*DAY
    assert model.contexts[0]["known_at_ms"] == START+DAY
    assert model.attempts == [] and model.pending == {}


def test_new_base_can_form_while_prior_trade_is_open(tmp_path):
    events = dict(EVENTS)
    quiet = ([112.,110.,114.,112.],[1.,1.,1.,10.])
    events.update({5:quiet,6:quiet,7:quiet,
                   8:([112.,124.,122.],[1.,100.,100.]),
                   9:([122.,126.,124.],[1.,100.,100.])})
    model, reader, schedule = prepare(tmp_path,events,config=adaptive())
    try:
        rows=replay(model,reader,schedule)
    finally:reader.close()
    first_trade=next(row for row in rows if row['record_type']=='closed_trade')
    assert model.contexts[1]['known_at_ms'] < first_trade['exit_timestamp_ms']
    assert any(row['record_type']=='position_block' for row in rows)


def test_shorter_valid_suffix_can_be_used_after_prior_anchor_release(tmp_path):
    events = {-9: ([100., 85., 115., 100.], [1., 1., 1., 10.])}
    events.update({day: SMALL for day in range(-8, 1)})
    model, reader, _ = prepare(tmp_path, events, config=adaptive())
    model.seed_floor = START-3*DAY
    try:
        model.evaluate_prepared(START, decision_timestamp_ms=START+DAY)
    finally:
        reader.close()
    assert model.contexts[0]["anchor_start_ms"] == START-3*DAY
    assert model.contexts[0]["seed_days"] == 4


def partial_source(tmp_path, events=None, *, short=False):
    path = source(tmp_path, events)
    raw = pd.read_parquet(path)
    first_day = START-56*DAY
    mask = raw.timestamp < first_day+DAY
    raw.loc[mask, "timestamp"] += DAY//2
    if short:
        raw = raw[raw.timestamp <= first_day+3*DAY]
    raw.to_parquet(path,index=False,row_group_size=17)
    minutes, cache = candle_cache([path], tmp_path/'cache')
    return path, minutes, cache


def test_source_start_partial_day_and_independent_c_t_readiness(tmp_path):
    events = dict(EVENTS)
    for day, values in EVENTS.items():
        events[day-36] = values
    path, minutes, cache = partial_source(tmp_path, events)
    reader = RawPrints([path])
    model = WeeklyTrend(Config(context_mode="adaptive", variants="CT"))
    report_start = START-56*DAY
    start = pd.Timestamp(report_start,unit='ms',tz='UTC').isoformat()
    window = model.prepare_observation_window(start,"2026-02-01",cache['source_start_ms'],cache['source_end_ms'])
    try:
        schedule = model.prepare_observation_from_cache(minutes,start_ms=report_start,as_of_ms=END,prints=reader)
        rows = replay(model,reader,schedule)
    finally:
        reader.close()
    assert window['start_ms'] == report_start
    assert window['warmup_missing_days'] > 0
    assert schedule[0][0] == report_start+DAY
    first_c = min(r['entry_timestamp_ms'] for r in rows if r['record_type']=='closed_trade' and r['submodel_id']=='C')
    assert first_c < model.observation_diagnostics['readiness']['trend_first_available_ms']
    assert any(a['status']['T']=='trend_not_ready' for a in model.attempts)


@pytest.mark.parametrize('short',[False,True])
def test_full_source_cli_shared_analysis_and_zero_trade(tmp_path, short):
    path, _, cache = partial_source(tmp_path, EVENTS, short=short)
    report_start = START-56*DAY
    end = report_start+2*DAY if short else END
    grid = tmp_path/'grid.json'
    grid.write_text(json.dumps([asdict(adaptive(mode)) for mode in ('rolling','anchored')]))
    main(['--batch','--model',str(MODEL/'strategy.py'),'--grid-file',str(grid),'--input',str(path),
          '--cache-dir',str(tmp_path/'cache'),'--start',pd.Timestamp(report_start,unit='ms',tz='UTC').strftime('%Y-%m-%d'),
          '--end',pd.Timestamp(end,unit='ms',tz='UTC').strftime('%Y-%m-%d'),
          '--risk','10','--venue','synthetic','--iteration','ITER-003','--inspection-status','development',
          '--output',str(tmp_path/'observe')])
    receipt = read_batch(tmp_path/'observe/run.json',include_plan=True,verify=True)
    analysis = json.loads((tmp_path/'observe/analysis.json').read_text())
    assert receipt['status'] == analysis['status'] == 'complete'
    assert len(receipt['jobs']) == 2 and analysis['accounts'] == 2
    if short:
        assert all(j['counts']['closed_trades']==0 for j in receipt['jobs'])
    else:
        assert any(j['counts']['closed_trades']>0 for j in receipt['jobs'])
    for job in receipt['jobs']:
        assert job['window']['start_ms'] == report_start
        assert job['window']['warmup_missing_days'] > 0
    # Re-publish a failed pointer from the committed ledger, without replay.
    from model_development.research_results import publish_analysis
    folder=tmp_path/'observe'
    before={name:hashlib.sha256((folder/name).read_bytes()).hexdigest()
            for name in ('run.json','trades.parquet')}
    (folder/'analysis.json').write_text(json.dumps({'status':'failed','error':'synthetic recovery check'}))
    publish_analysis(folder/'run.json')
    assert json.loads((folder/'analysis.json').read_text())['status']=='complete'
    assert before=={name:hashlib.sha256((folder/name).read_bytes()).hexdigest() for name in before}


def test_adaptive_future_invariance(tmp_path):
    outcomes=[]
    for name, tail in [('a',[100.,95.,105.]),('b',[1.,10000.,9999.])]:
        folder=tmp_path/name;folder.mkdir()
        events=dict(EVENTS);events[10]=(tail,[999.,999.,999.])
        model,reader,schedule=prepare(folder,events,config=adaptive())
        try:
            for opening, closing in schedule[:5]:
                model.evaluate_prepared(opening,decision_timestamp_ms=closing)
                for key in list(model.pending):model.accept_fill(key,price=112.,timestamp_ms=closing)
            outcomes.append(deepcopy((model.contexts,model.attempts)))
        finally:reader.close()
    assert outcomes[0] == outcomes[1]


@pytest.mark.parametrize('settings',[
    {'consolidation_min_days':2},{'consolidation_max_days':2},
    {'consolidation_mean_tr_atr':float('nan')},{'consolidation_min_overlap':0},
    {'consolidation_max_tr_atr':.5},{'context_mode':'hmm'},
])
def test_invalid_adaptive_settings(settings):
    with pytest.raises(ValueError):adaptive(**settings)
