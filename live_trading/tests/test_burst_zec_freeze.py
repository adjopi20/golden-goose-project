"""Frozen selected research evidence and Static-only signal parity for ZEC M1."""
import ast
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from live_trading import burst_signals
from live_trading.live_model.burst_breakout.zecusdc import strategy as package
from utils.model_registry import verify_model

ROOT=Path(__file__).resolve().parents[2]


def reference():
    contract=verify_model(package.__file__)
    checkpoint=json.loads((ROOT/contract["checkpoint"]["path"]).read_text(encoding="utf-8"))
    path=ROOT/checkpoint["frozen_research_source"]["path"]
    assert hashlib.sha256(path.read_bytes()).hexdigest()==checkpoint["frozen_research_source"]["sha256"]
    tree=ast.parse(path.read_text(encoding="utf-8"))
    nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in
        ("_burst_signals_from_features","assess_breakout_flow","interpret_dynamic_flow","confirm_flow_entries")]
    namespace=dict(np=np,pd=pd,FLOW_INTERPRETATIONS=("static","dynamic","price_persistence","static_or_persistence"))
    exec(compile(ast.Module(body=nodes,type_ignores=[]),str(path),"exec"),namespace)
    return contract,checkpoint,namespace


def test_checkpoint_pins_exact_selected_baseline_and_no_operational_capital():
    contract,checkpoint,_=reference()
    assert checkpoint["checkpoint"]=="CHECKPOINT-002" and checkpoint["label"]=="M1 baseline"
    assert checkpoint["results"]["trade_count"]==189
    assert checkpoint["results"]["return_geometric"]==pytest.approx(.7553422590039354)
    research={k:v for k,v in checkpoint["model_config"].items() if k not in ("start_date","end_date")}
    assert research==contract["model_config"]==package.Strategy.model_config()
    assert research["position_sizing"] is None and research["entry_filter"] is None
    assert research["trailing"]=="initial_stop_until_2r_double_r"
    assert research["partial_exit"]=="tp10_at_1r" and research["risk_exit_hours"]==24
    assert contract["initial_equity"] is None and contract["activation"]["allowed"] is False
    assert contract["engine_release"]["path"].endswith("shared_engine_20261231_v20.json")
    assert hashlib.sha256((ROOT/contract["checkpoint"]["path"]).read_bytes()).hexdigest()==contract["checkpoint"]["sha256"]
    index=json.loads((ROOT/'model_development/models/burst_breakout/checkpoints/index.json').read_text())
    assert index["legacy_checkpoint_ids"]==["breakout_kontol_cp001_a","breakout_kontol_cp001_b"]


@pytest.mark.parametrize("direction",["long","short"])
def test_profile_p85_strict_boundaries_match_frozen_research(direction):
    _,_,ref=reference();side=1 if direction=="long" else -1
    values=[]
    for body,volume in [(2.,20.),(1.,20.),(2.,10.)]:
        values.append(dict(closing=1_700_000_000_000,open=100.,close=100.+side*body,
            body=body,volume=volume,body_p85=1.,volume_p85=10.,val=99.,vah=101.,poc=100.))
    frame=pd.DataFrame(values)
    assert burst_signals._burst_signals_from_features(frame,1_700_000_000_001)==ref['_burst_signals_from_features'](frame,1_700_000_000_001)


@pytest.mark.parametrize("direction",["long","short"])
@pytest.mark.parametrize("condition",["confirmed","urgency","progress","poc","missing","expiry"])
def test_static_confirmation_matches_selected_frozen_policy(direction,condition):
    _,_,ref=reference();start=1_700_000_000_000;side=1 if direction=="long" else -1
    signal=dict(sample_id='same',feature_available_at_ms=start,direction=direction,entry_reference=100.,stop=90. if side>0 else 110.)
    rows=[dict(sample_id='same',elapsed_minutes=elapsed,assessment_timestamp_ms=start+elapsed*60000,
        path_complete=condition!='missing',poc_touched=condition=='poc',window_complete=True,
        progress_from_anchor_pct=.5,progress_window_pct=0. if condition=='progress' else .5,
        progress_bar_pct=.1,urgency_percentile=75 if condition in ('urgency','expiry') else 85,
        initiative_candidate=True,absorption_candidate=False,exhaustion_candidate=False,low_volume_expansion=False,
        close=100+side*.5) for elapsed in range(10,61,5)]
    trace=pd.DataFrame(rows)
    actual,actual_trace=burst_signals.confirm_flow_entries(trace,[signal],start+61*60000,window_minutes=10)
    expected,expected_trace=ref['confirm_flow_entries'](trace,[signal],start+61*60000,window_minutes=10)
    assert actual==expected
    pd.testing.assert_frame_equal(actual_trace,expected_trace)
    if condition=='confirmed':
        assert actual[0]['entry_eligible_timestamp_ms']==start+10*60000
    else:
        assert not actual


def test_static_assessment_source_is_exactly_frozen():
    contract,checkpoint,_=reference()
    frozen=ast.parse((ROOT/checkpoint['frozen_research_source']['path']).read_text(encoding='utf-8'))
    live=ast.parse(Path(burst_signals.__file__).read_text(encoding='utf-8'))
    for name in ['assess_breakout_flow','interpret_dynamic_flow']:
        a=next(n for n in frozen.body if isinstance(n,ast.FunctionDef) and n.name==name)
        b=next(n for n in live.body if isinstance(n,ast.FunctionDef) and n.name==name)
        assert ast.dump(a)==ast.dump(b)
