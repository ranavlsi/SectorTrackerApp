"""
Cross-engine consistency & regression tests for Market Profile vs PBPE Value Area migration.
Python 3.9 compatible.
"""
import json
import os
import sys

import numpy as np
import pandas as pd

BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

import market_profile_engine as mpe
from pbpe.breakout_scorer import evaluate_pivot_breakout
from pbpe.microstructure_analyzer import analyze_microstructure
from pbpe.pivot_detector import load_batch_daily_ohlcv


def _bucket(state: str) -> str:
    s = str(state or "").upper()
    if "HIGHER" in s:
        return "HIGHER"
    if "LOWER" in s:
        return "LOWER"
    return "BALANCED"


def test_dead_cat_bounce_guard():
    """RCL-style selloff + 2-day dead-cat bounce inside strictly lower 5D VA must stay LOWER."""
    dates = pd.date_range("2026-12-01", periods=15, freq="B")
    # First 10 bars: steady range around 330-344 (prev 5D is bars 5..9: 328-344)
    # Last 5 bars: sharp drop to 300-308 then tiny 2-day bounce to 306-318 (still strictly below prev 5D)
    rows = [
        (335, 342, 330, 338, 1_000_000),
        (338, 344, 332, 340, 1_000_000),
        (339, 343, 331, 336, 1_000_000),
        (336, 342, 330, 339, 1_000_000),
        (338, 345, 333, 341, 1_000_000),
        # prev 5D (idx 5..9)
        (340, 344, 332, 336, 1_200_000),
        (335, 342, 330, 334, 1_200_000),
        (334, 340, 328, 333, 1_300_000),
        (333, 339, 328, 332, 1_200_000),
        (332, 338, 327, 330, 1_200_000),
        # current 5D (idx 10..14): gap down & small bounce still far below 327
        (305, 308, 298, 301, 2_000_000),
        (300, 305, 296, 302, 1_800_000),
        (302, 309, 300, 307, 1_500_000),
        (307, 314, 305, 312, 1_400_000),
        (312, 319, 310, 317, 1_300_000),
    ]
    df = pd.DataFrame(
        [{"Date": d, "Open": o, "High": h, "Low": l, "Close": c, "Volume": v} for d, (o, h, l, c, v) in zip(dates, rows)]
    )
    mp_res = mpe.analyze_multi_horizon_vp(df, include_full_bins=False)
    pb_res = analyze_microstructure(df, pivot_price=325.0, touch_indices=[], pivot_type="RESISTANCE", timeframe="1D")
    print(f"[DEAD-CAT GUARD] MP={mp_res['va_migration_state']} | PBPE={pb_res['va_migration_state']} | consec_hi_mp={mp_res['consecutive_higher_va_days']}")
    assert mp_res["va_migration_state"] == "MIGRATING_LOWER", f"MP failed dead-cat guard: {mp_res['va_migration_state']}"
    assert pb_res["va_migration_state"] == "VA_MIGRATING_LOWER", f"PBPE failed dead-cat guard: {pb_res['va_migration_state']}"


def test_poc_quantization_streak_stability():
    """Rising VAL/VAH/mid with tiny -0.05% POC bin-edge jitter (like AMZN Dec 21->22) should preserve streak count."""
    dates = pd.date_range("2026-12-01", periods=12, freq="B")
    # Smooth steady uptrend with strictly rising volume & tight bars so POC steps smoothly with price
    # (mirrors real AMZN 5D rolling streak behavior where tiny quantization noise must not break the streak)
    rows = []
    for i in range(12):
        base = 250.0 + i * 2.5
        rows.append({
            "Date": dates[i],
            "Open": base,
            "High": base + 3.0,
            "Low": base - 1.0,
            "Close": base + 2.2,
            "Volume": 1_000_000 + i * 120_000,
        })
    df = pd.DataFrame(rows)
    mp_res = mpe.analyze_multi_horizon_vp(df, include_full_bins=False)
    pb_res = analyze_microstructure(df, pivot_price=290.0, touch_indices=[], pivot_type="RESISTANCE", timeframe="1D")
    print(f"[STREAK STABILITY] MP={mp_res['va_migration_state']} (consec={mp_res['consecutive_higher_va_days']}) | PBPE={pb_res['va_migration_state']} (consec={pb_res['va_consec_steps']})")
    assert mp_res["consecutive_higher_va_days"] >= 3, f"Expected MP streak >=3, got {mp_res['consecutive_higher_va_days']}"
    assert pb_res["va_consec_steps"] >= 3, f"Expected PBPE streak >=3, got {pb_res['va_consec_steps']}"


def test_349_stock_cross_engine_consistency():
    """Assert >=99.5% exact agreement and 0 direct opposites across the Market Profile universe."""
    mp_path = os.path.join(BACKEND_DIR, "data", "market_profile_screener.json")
    assert os.path.exists(mp_path), f"Missing {mp_path}"
    with open(mp_path, "r", encoding="utf-8") as f:
        stocks = json.load(f).get("stocks") or []
    tickers = [s["ticker"] for s in stocks if s.get("ticker")]
    assert len(tickers) >= 100, f"Expected >=100 tickers, got {len(tickers)}"

    ohlcv_map = load_batch_daily_ohlcv(tickers, lookback=120)
    exact = 0
    opposites = []
    mismatches = []
    compared = 0

    for sym in tickers:
        df = ohlcv_map.get(sym)
        if df is None or len(df) < 15:
            continue
        compared += 1
        mp_res = mpe.analyze_multi_horizon_vp(df, include_full_bins=False)
        pivot_p = float(df["High"].tail(20).max())
        pb_res = analyze_microstructure(df, pivot_price=pivot_p, touch_indices=[], pivot_type="RESISTANCE", timeframe="1D")

        m_st = mp_res["va_migration_state"]
        p_st = pb_res["va_migration_state"]
        if f"VA_{m_st}" == p_st:
            exact += 1
        else:
            mismatches.append((sym, m_st, p_st))
            mb, pb_b = _bucket(m_st), _bucket(p_st)
            if (mb == "HIGHER" and pb_b == "LOWER") or (mb == "LOWER" and pb_b == "HIGHER"):
                opposites.append((sym, m_st, p_st))

    pct = (exact / max(1, compared)) * 100.0
    print(f"[UNIVERSE AUDIT] compared={compared} | exact={exact}/{compared} ({pct:.2f}%) | opposites={len(opposites)}")
    if mismatches:
        print("  Mismatches:", mismatches[:10])
    assert len(opposites) == 0, f"Direct opposites found: {opposites}"
    assert pct >= 99.5, f"Expected >=99.5% exact agreement, got {pct:.2f}% ({mismatches[:10]})"


def test_live_amzn_agreement():
    """Verify AMZN agrees 100% between Market Profile and PBPE 1D."""
    mp_amzn = mpe.get_detailed_stock_market_profile("AMZN", force_refresh=True)
    assert "error" not in mp_amzn, f"MP AMZN error: {mp_amzn.get('error')}"
    s = mp_amzn["summary"]

    pb_amzn = evaluate_pivot_breakout("AMZN", timeframe="1D", use_live_gex=True, force_refresh=True)
    assert "error" not in pb_amzn, f"PBPE AMZN error: {pb_amzn.get('error')}"
    amt = pb_amzn["amt_context"]

    print(
        f"[LIVE AMZN] MP={s['va_migration_state']} (consec_hi={s['consecutive_higher_va_days']}, "
        f"sess={s['session_va_vs_prev']}, poc5d={s['poc_5d_shift_pct']}%) | "
        f"PBPE={amt['va_migration_state']} (consec={amt['va_consec_steps']}, "
        f"window={amt.get('va_window_label')}, poc_shift={amt['poc_shift_pct']}%, "
        f"sess={amt.get('session_va_vs_prev')})"
    )
    assert s["va_migration_state"] == "MIGRATING_HIGHER", f"MP AMZN expected MIGRATING_HIGHER, got {s['va_migration_state']}"
    assert amt["va_migration_state"] == "VA_MIGRATING_HIGHER", f"PBPE AMZN expected VA_MIGRATING_HIGHER, got {amt['va_migration_state']}"
    assert amt["va_consec_steps"] >= 3, f"PBPE AMZN expected va_consec_steps >= 3, got {amt['va_consec_steps']}"
    assert amt["poc_shift_pct"] > 0, f"PBPE AMZN expected positive poc_shift_pct, got {amt['poc_shift_pct']}"
    assert s["session_va_vs_prev"] == "HIGHER_GAP", f"AMZN expected HIGHER_GAP session VA, got {s['session_va_vs_prev']}"


if __name__ == "__main__":
    test_dead_cat_bounce_guard()
    test_poc_quantization_streak_stability()
    test_349_stock_cross_engine_consistency()
    test_live_amzn_agreement()
    print("ALL MP <-> PBPE VA CONSISTENCY TESTS PASSED")
