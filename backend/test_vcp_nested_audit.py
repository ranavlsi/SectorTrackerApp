#!/usr/bin/env python3
"""
Strict Nested Swing High/Low VCP Verification & Walk-Forward Backtest Suite
===========================================================================
Audits all 4 VCP engines:
  1. stage_canslim_engine.detect_vcp_contractions
  2. deep_charting_engine._compute_patterns (vcp_waves)
  3. trade_council.TradeCouncil._detect_vcp_waves
  4. advanced_quant_utils.is_vcp_adaptive
"""

import os
import sys
import datetime
import numpy as np
import pandas as pd
import duckdb

BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from stage_canslim_engine import detect_vcp_contractions
from deep_charting_engine import _compute_patterns
from trade_council import TradeCouncil
from advanced_quant_utils import is_vcp_adaptive

LAKEHOUSE_PATH = os.path.join(BACKEND_DIR, "data", "daily_ohlcv.parquet")


def _make_synthetic_vcp_df(waypoints, pre_uptrend_bars=170):
    """
    Constructs a valid Stage 2 uptrend followed by linear High/Low/Close interpolation
    between exact (bar_offset, close, high, low) waypoints so wave swings match
    controlled test geometry.
    """
    rows = []
    start_dt = datetime.date(2026, 1, 2)
    base_start = 45.0
    p1_close = waypoints[0][1]
    for i in range(pre_uptrend_bars):
        dt = start_dt + datetime.timedelta(days=i)
        c = base_start + (p1_close - base_start) * ((i + 1) / float(pre_uptrend_bars))
        rows.append({
            "Date": pd.Timestamp(dt),
            "Open": round(c * 0.996, 2),
            "High": round(c * 1.006, 2),
            "Low": round(c * 0.994, 2),
            "Close": round(c, 2),
            "Volume": 3_500_000.0,
        })

    # Interpolate waypoints linearly
    total_wp_bars = waypoints[-1][0]
    wp_map = {w[0]: w for w in waypoints}
    for step in range(total_wp_bars + 1):
        # Find enclosing waypoints
        prev_w = [w for w in waypoints if w[0] <= step][-1]
        next_w = next((w for w in waypoints if w[0] >= step), prev_w)
        if next_w[0] == prev_w[0]:
            frac = 0.0
        else:
            frac = (step - prev_w[0]) / float(next_w[0] - prev_w[0])
        c = prev_w[1] + (next_w[1] - prev_w[1]) * frac
        h = prev_w[2] + (next_w[2] - prev_w[2]) * frac
        l = prev_w[3] + (next_w[3] - prev_w[3]) * frac
        if step in wp_map:
            _, c, h, l = wp_map[step]
        dt = start_dt + datetime.timedelta(days=pre_uptrend_bars + step)
        vol = 1_800_000.0 if step > total_wp_bars - 6 else 3_200_000.0
        rows.append({
            "Date": pd.Timestamp(dt),
            "Open": round((h + l) / 2.0, 2),
            "High": round(h, 2),
            "Low": round(l, 2),
            "Close": round(c, 2),
            "Volume": vol,
        })
    return pd.DataFrame(rows)


def run_synthetic_unit_tests():
    # Case 1: Strictly Nested Symmetric Coil (100 -> 80 -> 96 -> 85.5 -> 93 -> 87.5 -> 92.2)
    sym_df = _make_synthetic_vcp_df([
        (0, 99.0, 100.0, 98.0),
        (14, 81.0, 82.0, 80.0),
        (26, 95.2, 96.0, 94.0),
        (36, 86.2, 87.2, 85.5),
        (45, 92.4, 93.0, 91.2),
        (51, 88.2, 89.2, 87.5),
        (57, 92.0, 92.4, 90.8),
    ])
    res_sym = detect_vcp_contractions(sym_df)
    assert res_sym["is_vcp"] is True, f"Symmetric coil should pass: {res_sym}"
    assert res_sym["audit"]["nested_inside_prev"] is True

    # Case 2: Flat-Top Ascending VCP (100 -> 80 -> 100 -> 89 -> 99.8 -> 94 -> 99.0)
    flat_df = _make_synthetic_vcp_df([
        (0, 99.0, 100.0, 98.0),
        (14, 81.0, 82.0, 80.0),
        (28, 99.2, 100.0, 98.0),
        (38, 89.6, 90.5, 89.0),
        (47, 99.2, 99.8, 98.5),
        (53, 94.4, 95.2, 94.0),
        (58, 99.0, 99.5, 97.5),
    ])
    res_flat = detect_vcp_contractions(flat_df)
    assert res_flat["is_vcp"] is True, f"Flat-top ascending VCP should pass: {res_flat}"

    # Case 3: Expanding Megaphone (T1: 100->80, T2: 104->96 -> MUST FAIL nested_inside_prev)
    mega_df = _make_synthetic_vcp_df([
        (0, 99.0, 100.0, 98.0),
        (16, 81.0, 82.0, 80.0),
        (36, 103.0, 104.0, 101.0),
        (41, 96.5, 97.5, 96.0),
        (44, 101.0, 101.8, 99.0),
    ])
    res_mega = detect_vcp_contractions(mega_df)
    assert res_mega["is_vcp"] is False and res_mega["audit"]["nested_inside_prev"] is False, f"Megaphone must be rejected: {res_mega}"
    # Also check TradeCouncil on classic megaphone with T2 peaking slightly above base high within last 25 bars
    tc_mega_df = _make_synthetic_vcp_df([
        (0, 99.0, 100.0, 98.0),
        (16, 81.0, 82.0, 80.0),
        (32, 101.2, 101.5, 99.0),
        (40, 94.2, 95.0, 93.8),
        (44, 98.8, 99.2, 97.5),
    ])
    tc_mega, _ = TradeCouncil._detect_vcp_waves(tc_mega_df)
    assert tc_mega is False, "TradeCouncil must reject megaphone T2 > T1 peak"

    # Case 4: Undercutting Lower Low (100 -> 80 -> 95 -> 78 -> 94) -> MUST FAIL
    ulow_df = _make_synthetic_vcp_df([
        (0, 99.0, 100.0, 98.0),
        (14, 81.0, 82.0, 80.0),
        (26, 94.2, 95.0, 93.0),
        (36, 78.8, 80.0, 78.0),
        (44, 93.0, 93.5, 91.5),
    ])
    res_ulow = detect_vcp_contractions(ulow_df)
    assert res_ulow["is_vcp"] is False and res_ulow["audit"]["nested_inside_prev"] is False, f"Lower low must be rejected: {res_ulow}"
    tc_ulow, _ = TradeCouncil._detect_vcp_waves(ulow_df)
    assert tc_ulow is False

    # Case 5: Staircase Downtrend (100 -> 85, 88 -> 78, 80 -> 74) -> ALL 4 MUST REJECT
    stair_df = _make_synthetic_vcp_df([
        (0, 99.0, 100.0, 98.0),
        (14, 85.8, 87.0, 85.0),
        (24, 87.5, 88.2, 86.5),
        (34, 78.5, 79.5, 78.0),
        (42, 79.5, 80.2, 78.5),
        (50, 74.5, 75.5, 74.0),
        (56, 75.8, 76.2, 74.5),
    ])
    res_stair = detect_vcp_contractions(stair_df)
    assert res_stair["is_vcp"] is False, f"Staircase downtrend must be rejected: {res_stair}"
    tc_stair, _ = TradeCouncil._detect_vcp_waves(stair_df)
    assert tc_stair is False, "TradeCouncil must reject staircase downtrend"
    assert is_vcp_adaptive(stair_df) is False, "is_vcp_adaptive must reject staircase downtrend"

    # Case 6: T3 escapes T2's preceding swing high (T1: 100->80, T2: 94->85, spike 97.5 > 94 -> T3: 97.5->89 -> 95)
    esc_df = _make_synthetic_vcp_df([
        (0, 99.0, 100.0, 98.0),
        (14, 81.0, 82.0, 80.0),
        (24, 93.4, 94.0, 92.5),
        (34, 85.6, 86.5, 85.0),
        (42, 96.8, 97.5, 95.5),
        (50, 89.4, 90.2, 89.0),
        (55, 95.2, 95.6, 93.8),
    ])
    res_esc = detect_vcp_contractions(esc_df)
    assert res_esc["is_vcp"] is False and res_esc["audit"]["nested_inside_prev"] is False, f"T3 exceeding T2 high must be rejected: {res_esc}"

    # Case 7: Tiny +0.1% high overshoot -> MUST FAIL across all 4 engines!
    # 7a: T3 ($94.10) overshoots T2 ($94.00) by just +0.11% inside $100 P1 envelope
    tiny_over_3w_df = _make_synthetic_vcp_df([
        (0, 99.0, 100.0, 98.0),
        (14, 81.0, 82.0, 80.0),
        (24, 93.4, 94.0, 92.5),
        (34, 85.6, 86.5, 85.0),
        (42, 93.6, 94.1, 92.8),
        (50, 88.9, 89.6, 88.5),
        (55, 92.0, 92.5, 91.0),
    ])
    res_tiny = detect_vcp_contractions(tiny_over_3w_df)
    assert res_tiny["is_vcp"] is False and res_tiny["audit"]["nested_inside_prev"] is False, f"Tiny +0.1% overshoot must be rejected: {res_tiny}"
    # 7b: T2 ($100.10) overshoots T1 ($100.00) by +0.10% for 2-wave engines
    tiny_over_df = _make_synthetic_vcp_df([
        (0, 99.0, 100.0, 98.0),
        (14, 81.0, 82.0, 80.0),
        (28, 99.4, 100.1, 98.0),
        (36, 90.6, 91.5, 90.0),
        (42, 98.0, 98.5, 96.5),
    ])
    tc_tiny, _ = TradeCouncil._detect_vcp_waves(tiny_over_df)
    assert tc_tiny is False, "TradeCouncil must reject +0.1% overshoot"
    assert is_vcp_adaptive(tiny_over_df) is False, "is_vcp_adaptive must reject +0.1% overshoot"
    vis_tiny = tiny_over_df.iloc[-65:].copy().reset_index(drop=True)
    vis_tiny["date_str"] = vis_tiny["Date"].dt.strftime("%Y-%m-%d")
    dc_tiny_waves, _, _ = _compute_patterns(vis_tiny, "Stage 2B", -2.0, "1D", 98.0, {"ema21": {"value": 94.0}, "sma50": {"value": 88.0}, "sma200": {"value": 72.0}})
    for k in range(1, len(dc_tiny_waves or [])):
        assert dc_tiny_waves[k]["start_price"] <= dc_tiny_waves[k - 1]["start_price"], f"DeepChart allowed +0.1% overshoot: {dc_tiny_waves}"

    # Case 8: 1-day T1 whipsaw (T1 spans only 1 bar) -> MUST FAIL duration_pass
    whip_df = _make_synthetic_vcp_df([
        (0, 99.0, 100.0, 98.0),
        (1, 86.0, 95.0, 85.0),
        (12, 95.0, 96.0, 94.0),
        (20, 90.5, 91.5, 90.0),
        (25, 94.5, 95.0, 93.2),
    ])
    res_whip = detect_vcp_contractions(whip_df)
    assert res_whip["is_vcp"] is False and res_whip["audit"]["duration_pass"] is False, f"1-day T1 whipsaw must fail duration_pass: {res_whip}"

    # Case 9: Stale +20% already-broken-out VCP in DeepChart -> MUST return empty
    stale_df = _make_synthetic_vcp_df([
        (0, 99.0, 100.0, 98.0),
        (10, 82.0, 83.0, 81.0),
        (20, 94.0, 95.0, 93.0),
        (28, 88.5, 89.5, 88.0),
        (45, 118.0, 121.0, 116.5),
    ])
    vis_stale = stale_df.iloc[-65:].copy().reset_index(drop=True)
    vis_stale["date_str"] = vis_stale["Date"].dt.strftime("%Y-%m-%d")
    dc_stale_waves, _, _ = _compute_patterns(vis_stale, "Stage 2B", -1.0, "1D", 118.0, {"ema21": {"value": 108.0}, "sma50": {"value": 98.0}, "sma200": {"value": 80.0}})
    assert not dc_stale_waves, f"DeepChart must reject stale +21% broken-out VCP: {dc_stale_waves}"

    print("  [Unit Tests] All 9 synthetic VCP nesting, duration & staleness tests PASSED!")


def run_live_universe_audit():
    conn = duckdb.connect()
    top_syms = conn.execute(f"""
        WITH latest AS (
            SELECT Ticker, AVG(Volume * Close) AS dv, COUNT(*) AS cnt
            FROM read_parquet('{LAKEHOUSE_PATH}')
            WHERE Date >= CURRENT_DATE - INTERVAL 420 DAY
            GROUP BY Ticker
            HAVING cnt >= 210 AND AVG(Volume) >= 1500000
        )
        SELECT Ticker FROM latest ORDER BY dv DESC LIMIT 220
    """).df()["Ticker"].tolist()
    placeholders = ", ".join("?" for _ in top_syms)
    df_all = conn.execute(f"""
        SELECT Date, UPPER(Ticker) AS Ticker, Open, High, Low, Close, Volume
        FROM read_parquet('{LAKEHOUSE_PATH}')
        WHERE Date >= CURRENT_DATE - INTERVAL 420 DAY
          AND UPPER(Ticker) IN ({placeholders})
        ORDER BY Ticker ASC, Date ASC
    """, top_syms).df()
    conn.close()

    df_all["Date"] = pd.to_datetime(df_all["Date"])

    sc_vcp = 0
    dc_vcp = 0
    tc_vcp = 0
    aq_vcp = 0
    sc_violations = []
    dc_violations = []
    sample_sc = []
    sample_dc = []

    for sym, grp in df_all.groupby("Ticker", sort=False):
        sub = grp.reset_index(drop=True)
        if len(sub) < 120:
            continue

        # 1) Stage + CANSLIM VCP
        res = detect_vcp_contractions(sub)
        if res.get("is_vcp"):
            sc_vcp += 1
            w = res.get("waves_detail") or []
            sample_sc.append((sym, [x["depth_pct"] for x in w], [(x["peak_price"], x["trough_price"]) for x in w]))
            for k in range(1, len(w)):
                p0, t0, d0 = w[k - 1]["peak_price"], w[k - 1]["trough_price"], w[k - 1]["depth_pct"]
                p1, t1, d1 = w[k]["peak_price"], w[k]["trough_price"], w[k]["depth_pct"]
                if p1 > p0 or t1 < t0 or d1 > d0 * 0.90 or (p1 - t1) >= (p0 - t0):
                    sc_violations.append((sym, "non_nested_or_non_contracting", w))
                    break
            if w[0]["days"] < 3 or any(x["days"] < 2 for x in w[1:]) or not res["audit"]["atr_compressed"]:
                sc_violations.append((sym, "duration_or_atr_violation", w))

        # 2) Deep Charting _compute_patterns VCP Waves
        vis = sub.iloc[-180:].copy().reset_index(drop=True)
        vis["date_str"] = vis["Date"].dt.strftime("%Y-%m-%d")
        c = float(vis["Close"].iloc[-1])
        s50 = float(sub["Close"].rolling(50).mean().iloc[-1])
        s200 = float(sub["Close"].rolling(200).mean().iloc[-1]) if len(sub) >= 200 else s50
        h52 = float(sub["High"].iloc[-250:].max()) if len(sub) >= 250 else float(sub["High"].max())
        pct_off = ((c / h52) - 1.0) * 100.0 if h52 > 0 else 0.0
        ma_rib = {"ema21": {"value": float(sub["Close"].ewm(span=21).mean().iloc[-1])}, "sma50": {"value": s50}, "sma200": {"value": s200}}
        waves_dc, piv_dc, _ = _compute_patterns(vis, "Stage 2A", pct_off, "1D", c, ma_rib)
        if waves_dc:
            dc_vcp += 1
            sample_dc.append((sym, [x["depth_pct"] for x in waves_dc], [(x["start_price"], x["end_price"]) for x in waves_dc]))
            if len(waves_dc) < 2:
                dc_violations.append((sym, "less_than_2_waves", waves_dc))
            for k in range(1, len(waves_dc)):
                p0, t0, d0 = waves_dc[k - 1]["start_price"], waves_dc[k - 1]["end_price"], waves_dc[k - 1]["depth_pct"]
                p1, t1, d1 = waves_dc[k]["start_price"], waves_dc[k]["end_price"], waves_dc[k]["depth_pct"]
                if p1 > p0 or t1 < t0 or d1 > d0 * 0.90 or (p1 - t1) >= (p0 - t0):
                    dc_violations.append((sym, waves_dc))
                    break
            t1_hi = waves_dc[0]["start_price"]
            max_post_t1 = max(float(x["High"]) for _, x in vis[vis["date_str"] >= waves_dc[0]["start_date"]].iterrows())
            if max_post_t1 > t1_hi * 1.05:
                dc_violations.append((sym, "stale_broken_out", waves_dc))

        # 3) TradeCouncil VCP
        tc_ok, _ = TradeCouncil._detect_vcp_waves(sub)
        if tc_ok:
            tc_vcp += 1

        # 4) Adaptive Quant VCP
        if len(sub) >= 200 and is_vcp_adaptive(sub):
            aq_vcp += 1

    print(f"  [220-Stock Audit] Stage+CANSLIM VCP={sc_vcp} (violations={len(sc_violations)}) | DeepChart VCP={dc_vcp} (violations={len(dc_violations)}) | TradeCouncil={tc_vcp} | Quant={aq_vcp}")
    for ex in sample_sc[:5]:
        print("    SC Certified VCP:", ex)
    for ex in sample_dc[:5]:
        print("    DC Nested VCP   :", ex)
    assert len(sc_violations) == 0, f"Stage+CANSLIM VCP violations: {sc_violations}"
    assert len(dc_violations) == 0, f"DeepChart VCP violations: {dc_violations}"

    # 5) Walk-Forward Historical Backtest (120 liquid stocks x 12 checkpoints)
    nested_10d, nested_20d = [], []
    non_nested_10d, non_nested_20d = [], []
    for sym, grp in df_all.groupby("Ticker", sort=False):
        sub_full = grp.reset_index(drop=True)
        if len(sub_full) < 230:
            continue
        for t_idx in range(len(sub_full) - 130, len(sub_full) - 21, 10):
            slc = sub_full.iloc[:t_idx + 1].copy().reset_index(drop=True)
            v = detect_vcp_contractions(slc)
            if not v["audit"]["trend_template_pass"] or len(v["waves_detail"]) < 2:
                continue
            c0 = float(sub_full.iloc[t_idx]["Close"])
            r10 = ((float(sub_full.iloc[t_idx + 10]["Close"]) / c0) - 1.0) * 100.0
            r20 = ((float(sub_full.iloc[t_idx + 20]["Close"]) / c0) - 1.0) * 100.0
            if v["is_vcp"]:
                nested_10d.append(r10)
                nested_20d.append(r20)
            elif not v["audit"]["nested_inside_prev"]:
                non_nested_10d.append(r10)
                non_nested_20d.append(r20)

    def _stats(arr):
        if not arr:
            return "n=0"
        wr = sum(1 for x in arr if x > 0) / len(arr) * 100.0
        pf = sum(x for x in arr if x > 0) / max(1e-6, abs(sum(x for x in arr if x < 0)))
        return f"n={len(arr):3d} | avg={np.mean(arr):+5.2f}% | WR={wr:4.1f}% | PF={pf:.2f}"

    print("\n  [Walk-Forward Backtest (Stage-2 Uptrends with >=2 Swings)]")
    print(f"    Strictly Nested VCP : 10D [{_stats(nested_10d)}] | 20D [{_stats(nested_20d)}]")
    print(f"    Non-Nested Base     : 10D [{_stats(non_nested_10d)}] | 20D [{_stats(non_nested_20d)}]")


if __name__ == "__main__":
    run_synthetic_unit_tests()
    run_live_universe_audit()
    print("\nALL STRICT NESTED VCP AUDITS & BACKTEST PASSED")
