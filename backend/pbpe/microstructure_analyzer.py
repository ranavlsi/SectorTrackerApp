"""
Pillar B: Volume Profile & Order Flow Absorption Analyzer (Max 35 Points)
-------------------------------------------------------------------------
Computes rejection-volume decay across historical pivot tests, rolling
Volume Profile POC migration (early vs recent range), and bar-level
Close-Location Volume Delta (CVD proxy) absorption divergence. Also computes
RVOL and bar close strength used by Pillar D.
"""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd

try:
    import market_hours
except Exception:
    market_hours = None


def _compute_volume_profile_poc(
    df_slice: pd.DataFrame, n_bins: int = 28
) -> Tuple[float, float, float]:
    """
    Distribute each bar's volume across price bins spanned by [Low, High].
    Returns (poc_price, hvn_price, lvn_price).
    """
    if df_slice is None or df_slice.empty:
        return 0.0, 0.0, 0.0

    lows = df_slice["Low"].astype(float).values
    highs = df_slice["High"].astype(float).values
    closes = df_slice["Close"].astype(float).values
    vols = df_slice["Volume"].astype(float).values

    p_min = float(np.min(lows))
    p_max = float(np.max(highs))
    if p_max <= p_min or not np.isfinite(p_min) or not np.isfinite(p_max):
        c_last = float(closes[-1])
        return c_last, c_last, c_last

    edges = np.linspace(p_min, p_max, n_bins + 1)
    centers = 0.5 * (edges[:-1] + edges[1:])
    hist = np.zeros(n_bins, dtype=float)
    step = max((p_max - p_min) / n_bins, 1e-9)

    for lo, hi, v in zip(lows, highs, vols):
        if v <= 0 or not np.isfinite(v):
            continue
        i0 = int(np.clip((lo - p_min) / step, 0, n_bins - 1))
        i1 = int(np.clip((hi - p_min) / step, 0, n_bins - 1))
        if i1 < i0:
            i0, i1 = i1, i0
        span = (i1 - i0 + 1)
        hist[i0 : i1 + 1] += v / span

    if np.sum(hist) <= 0:
        c_last = float(closes[-1])
        return c_last, c_last, c_last

    poc_idx = int(np.argmax(hist))
    poc_price = float(centers[poc_idx])
    hvn_price = poc_price

    positive_bins = np.where(hist > 0)[0]
    if len(positive_bins) > 2:
        lvn_sub_idx = int(positive_bins[int(np.argmin(hist[positive_bins]))])
        lvn_price = float(centers[lvn_sub_idx])
    else:
        lvn_price = poc_price

    return poc_price, hvn_price, lvn_price


def analyze_microstructure(
    df: pd.DataFrame,
    pivot_price: float,
    touch_indices: List[int],
    pivot_type: str = "RESISTANCE",
    timeframe: str = "1D",
) -> Dict[str, Any]:
    """
    Pillar B (Max 35 Points):
      1. Rejection Volume Decay (0-10 pts)
      2. POC Migration into Upper 30% Launchpad (0-10 pts)
      3. CVD Divergence & Passive Absorption (0-15 pts)
    Plus live Pillar D inputs: rvol, bar_close_pct.
    """
    if df is None or len(df) < 10 or pivot_price <= 0:
        return {
            "score": 0.0,
            "sub_scores": {"rejection_vol_decay": 0.0, "poc_migration": 0.0, "cvd_absorption": 0.0},
            "rejection_vol_trend": "INSUFFICIENT_DATA",
            "poc_shift": "INSUFFICIENT_DATA",
            "poc_price": 0.0,
            "nearest_hvn": 0.0,
            "nearest_lvn": 0.0,
            "poc_pos_in_range": 0.0,
            "cvd_divergence": "NEUTRAL",
            "cvd_method": "bar_clv_proxy",
            "rvol": 1.0,
            "bar_close_pct": 0.5,
        }

    ptype = str(pivot_type or "RESISTANCE").upper()
    opens = df["Open"].astype(float).values
    highs = df["High"].astype(float).values
    lows = df["Low"].astype(float).values
    closes = df["Close"].astype(float).values
    vols = np.nan_to_num(df["Volume"].astype(float).values, nan=0.0, posinf=0.0, neginf=0.0)
    n = len(df)

    # Effective SMA20 volume (ignore trailing zero-volume placeholder bars if any)
    non_zero_vols = vols[:-1][vols[:-1] > 0]
    sma20_vol = float(np.mean(non_zero_vols[-20:])) if len(non_zero_vols) >= 1 else float(np.mean(vols) or 1.0)
    sma20_vol = max(sma20_vol, 1.0)

    is_rth_open = False
    elapsed_mins = 390.0
    if market_hours is not None:
        try:
            is_rth_open = bool(market_hours.is_regular_session())
            if is_rth_open:
                nct = market_hours.now_ct()
                elapsed_mins = max(1.0, float((nct.hour * 60 + nct.minute) - market_hours.RTH_START_MIN_CT))
        except Exception:
            is_rth_open = False

    is_live_bar = bool(getattr(df, "attrs", {}).get("live_bar_appended", False))
    raw_last_vol = float(vols[-1])
    if raw_last_vol <= 0 or (is_live_bar and raw_last_vol < 0.01 * sma20_vol):
        cur_vol = float(vols[-2] if n >= 2 and vols[-2] > 0 else sma20_vol)
        rvol = round(cur_vol / sma20_vol, 2)
        rvol_mode = "prior_completed_bar"
    elif str(timeframe) == "1D" and (is_live_bar or is_rth_open) and is_rth_open and elapsed_mins < 385.0:
        elapsed_frac = float(np.clip(elapsed_mins / 390.0, 0.08, 1.0))
        rvol = round((raw_last_vol / elapsed_frac) / sma20_vol, 2)
        rvol_mode = "rth_pace_projected"
    else:
        rvol = round(raw_last_vol / sma20_vol, 2)
        rvol_mode = "completed_bar"

    last_rng = max(highs[-1] - lows[-1], 1e-9)
    raw_clv = (closes[-1] - lows[-1]) / last_rng
    bar_close_pct = round(float(np.clip(raw_clv if ptype == "RESISTANCE" else (1.0 - raw_clv), 0.0, 1.0)), 3)

    # 1. Rejection Volume Decay (0-10 pts)
    rej_vols: List[float] = []
    for idx in touch_indices:
        lo_i = max(0, idx - 1)
        hi_i = min(n, idx + 2)
        rej_vols.append(float(np.max(vols[lo_i:hi_i])))

    if len(rej_vols) >= 3 and all(rej_vols[k] < rej_vols[k - 1] for k in range(1, len(rej_vols))):
        rej_score = 10.0
        rej_trend = "DECLINING"
    elif len(rej_vols) >= 2 and rej_vols[-1] < rej_vols[-2]:
        rej_score = 8.5 if rej_vols[-1] <= 0.95 * sma20_vol else 7.0
        rej_trend = "DECLINING"
    elif len(rej_vols) >= 2 and rej_vols[-1] > 1.25 * rej_vols[-2] and rej_vols[-1] > 1.3 * sma20_vol:
        rej_score = 0.0
        rej_trend = "SPIKING"
    elif len(rej_vols) == 1:
        if rej_vols[0] < 0.85 * sma20_vol:
            rej_score = 6.0
            rej_trend = "LIGHT_TEST"
        elif rej_vols[0] > 1.5 * sma20_vol:
            rej_score = 1.5
            rej_trend = "HEAVY_SUPPLY"
        else:
            rej_score = 4.0
            rej_trend = "NEUTRAL"
    else:
        # No direct touch yet: reward dry-up into pivot approach
        recent_vol_ratio = float(np.mean(vols[-3:])) / sma20_vol
        rej_score = 6.0 if recent_vol_ratio <= 0.85 else (4.0 if recent_vol_ratio <= 1.2 else 2.0)
        rej_trend = "DRYING_UP" if recent_vol_ratio <= 0.85 else "NEUTRAL"

    # 2. POC Migration (0-10 pts)
    win = min(40, n)
    half = max(5, win // 2)
    df_early = df.iloc[-win : -win + half]
    df_recent = df.iloc[-half:]
    poc_early, _, _ = _compute_volume_profile_poc(df_early, n_bins=24)
    poc_recent, hvn_recent, lvn_recent = _compute_volume_profile_poc(df_recent, n_bins=28)

    range_slice = df.iloc[-win:]
    r_low = float(range_slice["Low"].min())
    r_high = float(range_slice["High"].max())
    if ptype == "RESISTANCE":
        denom = max(pivot_price - r_low, 1e-6)
        poc_pos = float(np.clip((poc_recent - r_low) / denom, 0.0, 1.0))
        migrating_toward_pivot = poc_recent > (poc_early * 1.001)
    else:
        denom = max(r_high - pivot_price, 1e-6)
        poc_pos = float(np.clip((r_high - poc_recent) / denom, 0.0, 1.0))
        migrating_toward_pivot = poc_recent < (poc_early * 0.999)

    if migrating_toward_pivot and poc_pos >= 0.70:
        poc_score = 10.0
        poc_shift = "UPWARD_UPPER_30" if ptype == "RESISTANCE" else "DOWNWARD_LOWER_30"
    elif migrating_toward_pivot or poc_pos >= 0.62:
        poc_score = 6.5
        poc_shift = "BUILDING_LAUNCHPAD"
    elif abs(poc_recent - poc_early) / max(poc_early, 1e-9) <= 0.005 or poc_pos >= 0.45:
        poc_score = 3.5
        poc_shift = "FLAT_MIDRANGE"
    else:
        poc_score = 0.0
        poc_shift = "RETREATING_FROM_PIVOT"

    # 3. CVD Divergence & Passive Absorption (0-15 pts)
    # Bar-level Close-Location Volume Delta proxy: [-1, +1] * Volume
    hl_rng = np.maximum(highs - lows, 1e-9)
    clv_signed = ((2.0 * closes - highs - lows) / hl_rng)
    # Handle zero-range bars
    flat_mask = (highs - lows) <= 1e-9
    clv_signed = np.where(flat_mask, np.where(closes >= opens, 1.0, -1.0), clv_signed)
    bar_delta = vols * clv_signed
    cvd = np.cumsum(bar_delta)

    cvd_win = min(10 if str(timeframe) == "1D" else 14, n)
    x = np.arange(cvd_win, dtype=float)
    x_centered = x - np.mean(x)
    denom_x = float(np.sum(x_centered ** 2)) or 1.0

    p_seg = closes[-cvd_win:]
    l_seg = lows[-cvd_win:]
    h_seg = highs[-cvd_win:]
    c_seg = cvd[-cvd_win:]

    price_slope_norm = float(np.sum(x_centered * (p_seg - np.mean(p_seg))) / denom_x) / max(float(np.mean(p_seg)), 1e-9)
    cvd_slope_norm = float(np.sum(x_centered * (c_seg - np.mean(c_seg))) / denom_x) / sma20_vol

    if ptype == "RESISTANCE":
        lows_holding = float(np.min(l_seg[cvd_win // 2 :])) >= float(np.min(l_seg[: max(1, cvd_win // 2)])) * 0.997
        if (price_slope_norm >= -0.0005 or lows_holding) and cvd_slope_norm < -0.02:
            cvd_score = 15.0
            cvd_div = "BULLISH_ABSORPTION"
        elif price_slope_norm > 0.0 and cvd_slope_norm >= 0.02:
            cvd_score = 11.0
            cvd_div = "CONSTRUCTIVE_ACCUMULATION"
        elif price_slope_norm < -0.0005 and cvd_slope_norm > 0.02:
            cvd_score = 0.0
            cvd_div = "BEARISH_ABSORPTION"
        elif price_slope_norm < -0.0015 and cvd_slope_norm < -0.05:
            cvd_score = 2.0
            cvd_div = "ACTIVE_SELLING"
        else:
            cvd_score = 6.5
            cvd_div = "NEUTRAL"
    else:
        highs_capped = float(np.max(h_seg[cvd_win // 2 :])) <= float(np.max(h_seg[: max(1, cvd_win // 2)])) * 1.003
        if (price_slope_norm <= 0.0005 or highs_capped) and cvd_slope_norm > 0.02:
            cvd_score = 15.0
            cvd_div = "BEARISH_ABSORPTION_BREAKDOWN"
        elif price_slope_norm < 0.0 and cvd_slope_norm <= -0.02:
            cvd_score = 11.0
            cvd_div = "CONSTRUCTIVE_DISTRIBUTION"
        elif price_slope_norm > 0.0005 and cvd_slope_norm < -0.02:
            cvd_score = 0.0
            cvd_div = "BULLISH_ABSORPTION_TRAP"
        else:
            cvd_score = 6.5
            cvd_div = "NEUTRAL"

    # 4. VSA Effort-vs-Result Absorption Adjustment
    prev_c = np.roll(closes, 1)
    prev_c[0] = closes[0]
    tr_arr = np.maximum(highs - lows, np.maximum(np.abs(highs - prev_c), np.abs(lows - prev_c)))
    atr14_val = float(np.mean(tr_arr[-14:])) if n >= 1 else 1.0
    atr14_safe = max(atr14_val, 1e-6)
    spread_ratio_3b = float(np.mean(highs[-3:] - lows[-3:])) / atr14_safe
    valid_v3 = vols[-3:]
    if valid_v3[-1] <= 0 and n >= 4:
        valid_v3 = vols[-4:-1]
    vol_ratio_3b = float(np.mean(valid_v3)) / sma20_vol
    clv_3b = float(np.mean((closes[-3:] - lows[-3:]) / np.maximum(highs[-3:] - lows[-3:], 1e-9)))
    if ptype == "SUPPORT":
        clv_3b = 1.0 - clv_3b

    vsa_adj = 0.0
    vsa_signal = "NEUTRAL"
    if spread_ratio_3b <= 0.80 and vol_ratio_3b >= 1.15 and clv_3b >= 0.50:
        vsa_adj = 2.5
        vsa_signal = "EFFORT_ABSORPTION"
    elif spread_ratio_3b >= 1.35 and vol_ratio_3b >= 1.40 and clv_3b <= 0.30:
        vsa_adj = -3.0
        vsa_signal = "SUPPLY_CLIMAX"

    total_b = round(float(np.clip(rej_score + poc_score + cvd_score + vsa_adj, 0.0, 35.0)), 1)

    return {
        "score": total_b,
        "sub_scores": {
            "rejection_vol_decay": round(rej_score, 1),
            "poc_migration": round(poc_score, 1),
            "cvd_absorption": round(cvd_score, 1),
            "vsa_adj": round(vsa_adj, 1),
        },
        "vsa_signal": vsa_signal,
        "rejection_vol_trend": rej_trend,
        "rejection_vols": [round(v, 0) for v in rej_vols],
        "poc_shift": poc_shift,
        "poc_price": round(poc_recent, 2),
        "poc_early": round(poc_early, 2),
        "nearest_hvn": round(hvn_recent, 2),
        "nearest_lvn": round(lvn_recent, 2),
        "poc_pos_in_range": round(poc_pos, 3),
        "cvd_divergence": cvd_div,
        "cvd_slope_norm": round(cvd_slope_norm, 4),
        "price_slope_norm": round(price_slope_norm, 5),
        "cvd_method": "bar_clv_proxy",
        "rvol": float(rvol),
        "rvol_mode": rvol_mode,
        "bar_close_pct": float(bar_close_pct),
    }
