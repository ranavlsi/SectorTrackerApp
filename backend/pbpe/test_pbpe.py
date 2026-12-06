"""
Unit & Smoke Tests for Pivot Breakout Probability Engine (PBPE)
"""

import math
import os
import sys

import numpy as np
import pandas as pd

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from pbpe.breakout_scorer import _score_from_components, evaluate_df_pbpe, evaluate_pivot_breakout, batch_evaluate_pbpe
from pbpe.pivot_detector import analyze_structural_compression
from pbpe.microstructure_analyzer import analyze_microstructure


def _assert_no_nan(obj, path="root"):
    if isinstance(obj, dict):
        for k, v in obj.items():
            _assert_no_nan(v, f"{path}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            _assert_no_nan(v, f"{path}[{i}]")
    elif isinstance(obj, float):
        assert not math.isnan(obj) and not math.isinf(obj), f"Invalid float at {path}: {obj}"


def _make_absorption_squeeze_df(pivot=100.0) -> pd.DataFrame:
    # Build 50 daily bars culminating in 3 touches at ~100.0 with higher lows, shrinking wicks,
    # declining rejection volume, upward POC migration, negative bar CVD divergence, and RVOL >= 2.0 breakout bar
    np.random.seed(42)
    dates = pd.date_range("2026-09-01", periods=50, freq="B")
    rows = []
    for i in range(50):
        # Early range: 88..94 (bars 0..24), then tightening base toward 100
        if i < 20:
            o = 90.0 + (i % 4) * 0.6
            c = o + 0.3
            h = c + 0.6
            l = o - 0.5
            v = 1_500_000.0
        elif i == 22:  # Touch 1 @ 100 with larger upper wick & heavy volume
            o, h, l, c, v = 97.0, 100.0, 94.5, 95.8, 2_200_000.0
        elif 23 <= i <= 29:  # Pullback 1 down to 93.0 (~7 below pivot)
            l = 93.0 if i == 25 else 94.2
            o, h, c, v = 94.8, 96.0, 95.0, 1_100_000.0
        elif i == 31:  # Touch 2 @ 99.9 with smaller wick & lower volume
            o, h, l, c, v = 97.5, 99.9, 96.4, 98.2, 1_400_000.0
        elif 32 <= i <= 37:  # Shallow Pullback 2 higher low @ 96.5
            l = 96.5 if i == 34 else 97.2
            o, h, c, v = 97.6, 98.5, 97.8, 950_000.0
        elif i == 39:  # Touch 3 @ 99.95 tight wick & lightest rejection volume
            o, h, l, c, v = 98.5, 99.95, 98.0, 99.4, 800_000.0
        elif 40 <= i <= 48:
            # Flat/higher lows near 98.6..99.6 with lower-half closes (negative CLV proxy => negative CVD while holding high)
            o, h, l, c, v = 99.3, 99.7, 98.6, 98.9, 1_350_000.0
        elif i == 49:  # Live breakout bar crossing 100.15 on high RVOL + top 20% close
            o, h, l, c, v = 99.4, 100.9, 99.2, 100.75, 3_400_000.0
        else:
            o, h, l, c, v = 96.0, 97.2, 95.5, 96.5, 1_000_000.0
        rows.append({"Date": dates[i], "Open": o, "High": h, "Low": l, "Close": c, "Volume": v})
    return pd.DataFrame(rows)


def _make_distribution_trap_df(pivot=100.0) -> pd.DataFrame:
    dates = pd.date_range("2026-09-01", periods=50, freq="B")
    rows = []
    for i in range(50):
        if i < 20:
            o, h, l, c, v = 95.0, 96.5, 94.0, 95.8, 1_000_000.0
        elif i == 25:  # Touch 1 modest volume
            o, h, l, c, v = 98.0, 100.0, 97.0, 97.5, 1_200_000.0
        elif 26 <= i <= 34:  # Deep flush low to 91.0
            l = 91.0 if i == 30 else 92.5
            o, h, c, v = 94.0, 95.0, 93.0, 1_300_000.0
        elif i == 38:  # Touch 2 giant upper wick + spiking rejection volume
            o, h, l, c, v = 98.5, 100.1, 95.0, 95.4, 3_200_000.0
        elif 39 <= i <= 48:
            # Lower highs/down drift while bars close slightly off lows (weak structure)
            o, h, l, c, v = 95.5 - (i - 39) * 0.4, 96.2 - (i - 39) * 0.4, 93.0 - (i - 39) * 0.4, 95.7 - (i - 39) * 0.4, 1_600_000.0
        elif i == 49:  # Weak bounce on low RVOL & bottom close
            o, h, l, c, v = 94.0, 94.5, 91.2, 91.5, 750_000.0
        else:
            o, h, l, c, v = 94.5, 95.5, 93.5, 94.2, 1_100_000.0
        rows.append({"Date": dates[i], "Open": o, "High": h, "Low": l, "Close": c, "Volume": v})
    return pd.DataFrame(rows)


def test_absorption_squeeze_synthetic():
    df = _make_absorption_squeeze_df(100.0)
    pa = analyze_structural_compression(df, 100.0, pivot_type="RESISTANCE", timeframe="1D")
    pb = analyze_microstructure(df, 100.0, pa["touch_indices"], pivot_type="RESISTANCE", timeframe="1D")
    pc = {
        "available": True,
        "score": 18.0,
        "sub_scores": {"net_gex_regime": 10.0, "iv_skew_call_flow": 8.0},
        "gex_regime": "SHORT_GAMMA_ACCELERATION",
        "local_pivot_gex": -12500.0,
        "call_wall": 105.0,
        "put_wall": 95.0,
        "zero_gamma": 102.0,
        "skew_delta_25d": -0.35,
        "call_vol_pct": 66.0,
        "call_oi_delta_pct": 4.2,
        "flow_source": "synthetic_test",
    }
    res = _score_from_components("SYNTH_SQZ", df, "1D", "synthetic", 100.0, "override", "RESISTANCE", pa, pb, pc)
    print("[TEST SQZ]", res["total_probability"], res["regime_classification"], res["scores"])
    assert res["total_probability"] >= 80.0, f"Expected >=80, got {res['total_probability']}"
    assert res["regime_classification"] == "ABSORPTION_SQUEEZE"
    assert res["execution_guidance"]["rth_telegram_eligible"] is True
    _assert_no_nan(res)


def test_distribution_trap_synthetic():
    df = _make_distribution_trap_df(100.0)
    pa = analyze_structural_compression(df, 100.0, pivot_type="RESISTANCE", timeframe="1D")
    pb = analyze_microstructure(df, 100.0, pa["touch_indices"], pivot_type="RESISTANCE", timeframe="1D")
    pc = {
        "available": True,
        "score": 3.0,
        "sub_scores": {"net_gex_regime": 1.0, "iv_skew_call_flow": 2.0},
        "gex_regime": "POSITIVE_GEX_PIN_WALL",
        "local_pivot_gex": 420000.0,
        "call_wall": 100.0,
        "put_wall": 90.0,
        "zero_gamma": 94.0,
        "skew_delta_25d": 0.45,
        "call_vol_pct": 38.0,
        "call_oi_delta_pct": -3.0,
        "flow_source": "synthetic_test",
    }
    res = _score_from_components("SYNTH_TRAP", df, "1D", "synthetic", 100.0, "override", "RESISTANCE", pa, pb, pc)
    print("[TEST TRAP]", res["total_probability"], res["regime_classification"], res["scores"])
    assert res["total_probability"] < 45.0, f"Expected <45, got {res['total_probability']}"
    assert res["regime_classification"] == "DISTRIBUTION_TRAP"
    assert res["execution_guidance"]["action"] == "AVOID_TRAP"
    _assert_no_nan(res)


def test_missing_options_normalization():
    df = _make_absorption_squeeze_df(100.0)
    res = evaluate_df_pbpe(
        "NO_OPT",
        df,
        timeframe="1D",
        data_source="synthetic",
        pivot_override=100.0,
        use_live_gex=False,
        db_rows=[],
    )
    print("[TEST NO_OPT]", res["total_probability"], res["options_available"], res["scores"])
    assert res["options_available"] is False
    assert res["scores"]["pillar_c_options"] is None
    expected = round(((res["scores"]["pillar_a_structural"] + res["scores"]["pillar_b_microstructure"] + res["scores"]["pillar_d_trigger"]) / 80.0) * 100.0, 1)
    assert abs(res["total_probability"] - expected) <= 0.2
    _assert_no_nan(res)


def test_real_market_smoke():
    required_keys = {
        "ticker", "timeframe", "pivot_price", "pivot_type", "timestamp",
        "total_probability", "confidence_tier", "regime_classification",
        "scores", "key_telemetry", "execution_guidance",
    }
    for tkr, tf in [("SPY", "1D"), ("SPY", "15m"), ("NVDA", "1D")]:
        res = evaluate_pivot_breakout(tkr, timeframe=tf, use_live_gex=True, force_refresh=True)
        missing = required_keys - set(res.keys())
        assert not missing, f"Missing keys for {tkr} {tf}: {missing}"
        _assert_no_nan(res)
        print(f"[SMOKE {tkr} {tf}] prob={res['total_probability']}% tier={res['confidence_tier']} regime={res['regime_classification']} pivot=${res['pivot_price']} ({res['pivot_source']}) opt={res['options_available']}")

    batch = batch_evaluate_pbpe(["NVDA", "AAPL", "MSFT", "SMH"], timeframe="1D", use_live_gex=False)
    assert len(batch) >= 3, f"Expected >=3 batch results, got {len(batch)}"
    _assert_no_nan(batch)
    print(f"[BATCH SMOKE] scored {len(batch)} tickers cleanly")


def test_pbpe_v2_features():
    # 1. Zero-volume trailing bar RVOL fallback (never returns 0x on partial live tick)
    df = _make_absorption_squeeze_df(100.0)
    df.loc[df.index[-1], "Volume"] = 0.0
    pa = analyze_structural_compression(df, 100.0, pivot_type="RESISTANCE", timeframe="1D")
    pb = analyze_microstructure(df, 100.0, pa["touch_indices"], pivot_type="RESISTANCE", timeframe="1D")
    assert pb["rvol"] > 0.0, f"Expected positive RVOL fallback, got {pb['rvol']}"
    assert pb["rvol_mode"] == "prior_completed_bar"
    assert len(pa.get("touch_points", [])) >= 2
    assert "label" in pa["touch_points"][0] and "date" in pa["touch_points"][0]

    # 2. Dynamic pivots + chart_overlay + R:R target ladder + MTF confluence
    res = evaluate_pivot_breakout("SPY", timeframe="1D", pivot_mode="trendline", include_mtf=True, use_live_gex=False, force_refresh=True)
    assert res.get("pbpe_version") == "2.0"
    assert "chart_overlay" in res and "touch_points" in res["chart_overlay"]
    assert "t1_target" in res["execution_guidance"] and "t2_target" in res["execution_guidance"]
    guid = res["execution_guidance"]
    assert guid["t2_target"] > guid["t1_target"] > guid["breakout_trigger"] > guid["invalidation_level"]
    assert "macro_context" in res
    print(f"[V2 DYNAMIC] pivot={res['pivot_price']} ({res['pivot_source']}) rvol={res['key_telemetry']['rvol']}x ({res['key_telemetry']['rvol_mode']}) mtf={res.get('mtf_confluence', {}).get('alignment')}")


if __name__ == "__main__":
    test_absorption_squeeze_synthetic()
    test_distribution_trap_synthetic()
    test_missing_options_normalization()
    test_real_market_smoke()
    test_pbpe_v2_features()
    print("✅ All PBPE 2.0 unit & smoke tests passed!")
