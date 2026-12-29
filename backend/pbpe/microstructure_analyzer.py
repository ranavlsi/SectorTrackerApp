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


def _compute_vp_va_delta(
    df_slice: pd.DataFrame,
    n_bins: int = 28,
    va_pct: float = 0.70,
) -> Dict[str, Any]:
    """
    Computes proportional Volume Profile with POC, 70% Value Area (VAL/VAH),
    HVNs, LVN, Shape (P/b/B/D), and CLV-weighted Buy/Sell Volume Delta.
    """
    if df_slice is None or df_slice.empty:
        return {
            "poc": 0.0, "val": 0.0, "vah": 0.0, "va_mid": 0.0,
            "hvn": 0.0, "lvn": 0.0, "hvns": [], "shape": "D_SHAPE",
            "poc_delta_pct": 0.0, "net_delta_pct": 0.0,
        }

    lows = df_slice["Low"].astype(float).values
    highs = df_slice["High"].astype(float).values
    closes = df_slice["Close"].astype(float).values
    vols = np.nan_to_num(df_slice["Volume"].astype(float).values, nan=0.0, posinf=0.0, neginf=0.0)

    p_min = float(np.min(lows))
    p_max = float(np.max(highs))
    if p_max <= p_min + 1e-9 or not np.isfinite(p_min) or not np.isfinite(p_max):
        c_last = float(closes[-1])
        return {
            "poc": c_last, "val": c_last, "vah": c_last, "va_mid": c_last,
            "hvn": c_last, "lvn": c_last, "hvns": [c_last], "shape": "D_SHAPE",
            "poc_delta_pct": 0.0, "net_delta_pct": 0.0,
        }

    edges = np.linspace(p_min, p_max, n_bins + 1)
    centers = 0.5 * (edges[:-1] + edges[1:])
    hist = np.zeros(n_bins, dtype=float)
    buy_hist = np.zeros(n_bins, dtype=float)
    sell_hist = np.zeros(n_bins, dtype=float)
    step = max((p_max - p_min) / n_bins, 1e-9)

    for lo, hi, cl, v in zip(lows, highs, closes, vols):
        if v <= 0 or not np.isfinite(v):
            continue
        clv = float(np.clip((cl - lo) / (hi - lo), 0.0, 1.0)) if hi > lo + 1e-9 else 0.5
        bv = v * clv
        sv = v * (1.0 - clv)
        i0 = int(np.clip((lo - p_min) / step, 0, n_bins - 1))
        i1 = int(np.clip((hi - p_min) / step, 0, n_bins - 1))
        if i1 < i0:
            i0, i1 = i1, i0
        if i0 == i1:
            hist[i0] += v
            buy_hist[i0] += bv
            sell_hist[i0] += sv
        else:
            overlaps = np.minimum(edges[i0 + 1 : i1 + 2], hi) - np.maximum(edges[i0 : i1 + 1], lo)
            overlaps = np.maximum(0.0, overlaps)
            o_sum = float(np.sum(overlaps))
            if o_sum > 0:
                w = overlaps / o_sum
                hist[i0 : i1 + 1] += v * w
                buy_hist[i0 : i1 + 1] += bv * w
                sell_hist[i0 : i1 + 1] += sv * w
            else:
                span = (i1 - i0 + 1)
                hist[i0 : i1 + 1] += v / span
                buy_hist[i0 : i1 + 1] += bv / span
                sell_hist[i0 : i1 + 1] += sv / span

    total_vol = float(np.sum(hist))
    if total_vol <= 0:
        c_last = float(closes[-1])
        return {
            "poc": c_last, "val": c_last, "vah": c_last, "va_mid": c_last,
            "hvn": c_last, "lvn": c_last, "hvns": [c_last], "shape": "D_SHAPE",
            "poc_delta_pct": 0.0, "net_delta_pct": 0.0,
        }

    poc_idx = int(np.argmax(hist))
    poc_price = float(centers[poc_idx])

    # 70% Value Area expansion outward from POC
    target = total_vol * va_pct
    acc = float(hist[poc_idx])
    lo_idx = poc_idx
    hi_idx = poc_idx
    while acc < target and (lo_idx > 0 or hi_idx < n_bins - 1):
        v_lo = float(hist[lo_idx - 1]) if lo_idx > 0 else -1.0
        v_hi = float(hist[hi_idx + 1]) if hi_idx < n_bins - 1 else -1.0
        if v_hi >= v_lo:
            hi_idx += 1
            acc += max(0.0, v_hi)
        else:
            lo_idx -= 1
            acc += max(0.0, v_lo)

    val_price = float(edges[lo_idx])
    vah_price = float(edges[hi_idx + 1])
    va_mid = 0.5 * (val_price + vah_price)

    positive_bins = np.where(hist > 0)[0]
    mean_v = float(np.mean(hist[positive_bins])) if len(positive_bins) > 0 else float(np.mean(hist))
    if len(positive_bins) > 2:
        lvn_sub_idx = int(positive_bins[int(np.argmin(hist[positive_bins]))])
        lvn_price = float(centers[lvn_sub_idx])
    else:
        lvn_price = poc_price

    # Top non-adjacent HVN peaks >= 1.35x mean
    peaks: List[Tuple[float, int]] = []
    for i in range(n_bins):
        vi = float(hist[i])
        if vi < mean_v * 1.35:
            continue
        lv = float(hist[i - 1]) if i > 0 else 0.0
        rv = float(hist[i + 1]) if i < n_bins - 1 else 0.0
        if vi >= lv and vi >= rv:
            peaks.append((vi, i))
    peaks.sort(reverse=True)
    hvn_idxs: List[int] = []
    for _, idx in peaks:
        if all(abs(idx - k) >= 3 for k in hvn_idxs):
            hvn_idxs.append(idx)
        if len(hvn_idxs) >= 3:
            break
    if not hvn_idxs:
        hvn_idxs = [poc_idx]
    hvns = [round(float(centers[idx]), 2) for idx in sorted(hvn_idxs)]

    # Profile Shape (P, b, B, D)
    is_bimodal = False
    if len(hvn_idxs) >= 2:
        hs = sorted(hvn_idxs)
        for a_i in range(len(hs) - 1):
            ia, ib = hs[a_i], hs[a_i + 1]
            if ib - ia >= max(4, n_bins // 7):
                valley_min = float(np.min(hist[ia + 1 : ib]))
                peak_floor = min(float(hist[ia]), float(hist[ib]))
                if valley_min <= peak_floor * 0.55:
                    is_bimodal = True
                    break

    poc_rel = poc_idx / max(1, n_bins - 1)
    half_b = n_bins // 2
    lo_vol = float(np.sum(hist[:half_b]))
    hi_vol = float(np.sum(hist[half_b:]))
    if is_bimodal:
        shape = "B_SHAPE"
    elif poc_rel >= 0.60 and hi_vol >= lo_vol * 1.30:
        shape = "P_SHAPE"
    elif poc_rel <= 0.40 and lo_vol >= hi_vol * 1.30:
        shape = "b_SHAPE"
    else:
        shape = "D_SHAPE"

    poc_delta_pct = round(((float(buy_hist[poc_idx]) - float(sell_hist[poc_idx])) / max(1.0, float(hist[poc_idx]))) * 100.0, 1)
    net_delta_pct = round(((float(np.sum(buy_hist)) - float(np.sum(sell_hist))) / max(1.0, total_vol)) * 100.0, 1)

    return {
        "poc": poc_price,
        "val": val_price,
        "vah": vah_price,
        "va_mid": va_mid,
        "hvn": poc_price,
        "lvn": lvn_price,
        "hvns": hvns,
        "shape": shape,
        "poc_delta_pct": poc_delta_pct,
        "net_delta_pct": net_delta_pct,
    }


def _compute_volume_profile_poc(
    df_slice: pd.DataFrame, n_bins: int = 28
) -> Tuple[float, float, float]:
    """
    Distribute each bar's volume across price bins spanned by [Low, High].
    Returns (poc_price, hvn_price, lvn_price).
    """
    vp = _compute_vp_va_delta(df_slice, n_bins=n_bins, va_pct=0.70)
    return vp["poc"], vp["hvn"], vp["lvn"]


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
            "sub_scores": {"rejection_vol_decay": 0.0, "poc_migration": 0.0, "cvd_absorption": 0.0, "amt_adj": 0.0},
            "rejection_vol_trend": "INSUFFICIENT_DATA",
            "poc_shift": "INSUFFICIENT_DATA",
            "poc_price": 0.0,
            "poc_early": 0.0,
            "poc_shift_pct": 0.0,
            "nearest_hvn": 0.0,
            "nearest_lvn": 0.0,
            "poc_pos_in_range": 0.0,
            "va_migration_state": "VA_BALANCED_COIL",
            "va_window_label": "PREV 5D -> 5D",
            "va_consec_steps": 0,
            "va_early": {"val": 0.0, "poc": 0.0, "vah": 0.0},
            "va_recent": {"val": 0.0, "poc": 0.0, "vah": 0.0},
            "price_vs_va": "UPPER_VA_ABOVE_POC",
            "profile_shape": "D_SHAPE",
            "poc_delta_pct": 0.0,
            "net_delta_pct": 0.0,
            "overhead_hvn_wall": None,
            "nearest_nvpoc": None,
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

    # 2. POC & Value Area Migration (0-10 pts + AMT adjustment)
    win = min(40, n)
    if str(timeframe).upper() == "1D" and n >= 10:
        df_early = df.iloc[-10:-5]
        df_recent = df.iloc[-5:]
        vp_early = _compute_vp_va_delta(df_early, n_bins=24, va_pct=0.70)
        vp_recent = _compute_vp_va_delta(df_recent, n_bins=24, va_pct=0.70)
        vp_struct = _compute_vp_va_delta(df.iloc[-min(21, n):], n_bins=28, va_pct=0.70)
        va_window_label = "PREV 5D -> 5D"
    else:
        half = max(5, win // 2)
        df_early = df.iloc[-win : -win + half]
        df_recent = df.iloc[-half:]
        vp_early = _compute_vp_va_delta(df_early, n_bins=24, va_pct=0.70)
        vp_recent = _compute_vp_va_delta(df_recent, n_bins=28, va_pct=0.70)
        vp_struct = vp_recent
        va_window_label = f"EARLY -> RECENT ({half}B)"
    vp_full = _compute_vp_va_delta(df.iloc[-win:], n_bins=32, va_pct=0.70)

    poc_early = vp_early["poc"]
    poc_recent = vp_recent["poc"]
    hvn_recent = vp_recent["hvn"]
    lvn_recent = vp_recent["lvn"]
    poc_shift_pct = ((poc_recent - poc_early) / max(poc_early, 1e-6)) * 100.0

    val_e = round(float(vp_early["val"]), 2)
    vah_e = round(float(vp_early["vah"]), 2)
    mid_e = round(float(vp_early["va_mid"]), 2)
    val_r = round(float(vp_recent["val"]), 2)
    vah_r = round(float(vp_recent["vah"]), 2)
    mid_r = round(float(vp_recent["va_mid"]), 2)
    poc_e_r = round(float(poc_early), 2)
    poc_r_r = round(float(poc_recent), 2)
    poc_shift_pct = ((poc_r_r - poc_e_r) / max(poc_e_r, 1e-6)) * 100.0

    # Consecutive rolling 5-bar VA steps (with 0.25% POC bin-quantization tolerance)
    roll_vas = []
    max_look = min(10, max(0, n - 5))
    for off in range(max_look - 1, -1, -1):
        end_i = n - off
        start_i = max(0, end_i - 5)
        rvp = _compute_vp_va_delta(df.iloc[start_i:end_i], n_bins=20, va_pct=0.70)
        roll_vas.append({
            "val": round(float(rvp["val"]), 2),
            "vah": round(float(rvp["vah"]), 2),
            "va_mid": round(float(rvp["va_mid"]), 2),
            "poc": round(float(rvp["poc"]), 2),
        })

    consec_higher = 0
    consec_lower = 0
    if len(roll_vas) >= 2:
        for k in range(len(roll_vas) - 1, 0, -1):
            cur_v, prv_v = roll_vas[k], roll_vas[k - 1]
            moved_up = (
                cur_v["vah"] >= prv_v["vah"]
                and cur_v["val"] >= prv_v["val"]
                and cur_v["va_mid"] >= prv_v["va_mid"]
                and cur_v["poc"] >= prv_v["poc"] * 0.9975
            )
            if moved_up:
                consec_higher += 1
            else:
                break
        for k in range(len(roll_vas) - 1, 0, -1):
            cur_v, prv_v = roll_vas[k], roll_vas[k - 1]
            moved_dn = (
                cur_v["vah"] <= prv_v["vah"]
                and cur_v["val"] <= prv_v["val"]
                and cur_v["va_mid"] <= prv_v["va_mid"]
                and cur_v["poc"] <= prv_v["poc"] * 1.0025
            )
            if moved_dn:
                consec_lower += 1
            else:
                break

    va_consec_steps = consec_higher if ptype == "RESISTANCE" else consec_lower

    # Unified VA migration classifier (matches market_profile_engine.analyze_multi_horizon_vp)
    if val_r > val_e and vah_r > vah_e:
        va_migration_state = "VA_MIGRATING_HIGHER"
    elif vah_r < vah_e and val_r < val_e:
        va_migration_state = "VA_MIGRATING_LOWER"
    elif consec_higher >= 2 and mid_r >= mid_e:
        va_migration_state = "VA_MIGRATING_HIGHER"
    elif consec_lower >= 2 and mid_r <= mid_e:
        va_migration_state = "VA_MIGRATING_LOWER"
    elif mid_r > mid_e or poc_shift_pct >= 0.5:
        va_migration_state = "VA_OVERLAPPING_HIGHER"
    elif mid_r < mid_e and poc_shift_pct <= -0.5:
        va_migration_state = "VA_OVERLAPPING_LOWER"
    else:
        va_migration_state = "VA_BALANCED_COIL"

    spot_now = float(closes[-1])
    if spot_now >= vah_r:
        price_vs_va = "ABOVE_VAH"
    elif spot_now >= poc_recent:
        price_vs_va = "UPPER_VA_ABOVE_POC"
    elif spot_now >= val_r:
        price_vs_va = "LOWER_VA_BELOW_POC"
    else:
        price_vs_va = "BELOW_VAL"

    # Overhead HVN wall (RESISTANCE) or Underlying HVN floor (SUPPORT)
    overhead_hvn_wall = None
    ref_lvl = max(spot_now, pivot_price) if ptype == "RESISTANCE" else min(spot_now, pivot_price)
    for hp in vp_full.get("hvns", []):
        if ptype == "RESISTANCE" and ref_lvl * 1.003 <= hp <= ref_lvl * 1.020:
            overhead_hvn_wall = {
                "price": round(hp, 2),
                "dist_pct": round(((hp - spot_now) / max(spot_now, 1e-6)) * 100.0, 2),
            }
            break
        if ptype == "SUPPORT" and ref_lvl * 0.980 <= hp <= ref_lvl * 0.997:
            overhead_hvn_wall = {
                "price": round(hp, 2),
                "dist_pct": round(((hp - spot_now) / max(spot_now, 1e-6)) * 100.0, 2),
            }
            break

    # Nearest Naked VPOC across up to 8 prior non-overlapping 5-bar blocks
    nearest_nvpoc = None
    end_b = n - 5
    done_b = 0
    best_nv_dist = 999.0
    while end_b >= 5 and done_b < 8:
        b_df = df.iloc[end_b - 5 : end_b]
        b_vp = _compute_vp_va_delta(b_df, n_bins=18, va_pct=0.70)
        bpoc = b_vp["poc"]
        if bpoc > 0:
            tol = bpoc * 0.0005
            touched = bool(np.any((lows[end_b:] <= bpoc + tol) & (highs[end_b:] >= bpoc - tol)))
            if not touched:
                d_pct = ((bpoc - spot_now) / max(spot_now, 1e-6)) * 100.0
                if abs(d_pct) < best_nv_dist:
                    best_nv_dist = abs(d_pct)
                    nearest_nvpoc = {
                        "price": round(bpoc, 2),
                        "dist_pct": round(d_pct, 2),
                        "side": "ABOVE" if bpoc >= spot_now else "BELOW",
                    }
        end_b -= 5
        done_b += 1

    range_slice = df.iloc[-win:]
    r_low = float(range_slice["Low"].min())
    r_high = float(range_slice["High"].max())
    if ptype == "RESISTANCE":
        denom = max(pivot_price - r_low, 1e-6)
        poc_pos = float(np.clip((poc_recent - r_low) / denom, 0.0, 1.0))
        migrating_toward_pivot = poc_recent > (poc_early * 1.001)
        va_toward_pivot = va_migration_state in ("VA_MIGRATING_HIGHER", "VA_OVERLAPPING_HIGHER")
        va_away = va_migration_state in ("VA_MIGRATING_LOWER", "VA_OVERLAPPING_LOWER")
    else:
        denom = max(r_high - pivot_price, 1e-6)
        poc_pos = float(np.clip((r_high - poc_recent) / denom, 0.0, 1.0))
        migrating_toward_pivot = poc_recent < (poc_early * 0.999)
        va_toward_pivot = va_migration_state in ("VA_MIGRATING_LOWER", "VA_OVERLAPPING_LOWER")
        va_away = va_migration_state in ("VA_MIGRATING_HIGHER", "VA_OVERLAPPING_HIGHER")

    if migrating_toward_pivot and poc_pos >= 0.65 and va_toward_pivot:
        poc_score = 10.0
        poc_shift = "UPWARD_UPPER_30" if ptype == "RESISTANCE" else "DOWNWARD_LOWER_30"
    elif (migrating_toward_pivot and poc_pos >= 0.55) or (va_toward_pivot and poc_pos >= 0.55):
        poc_score = 7.5
        poc_shift = "BUILDING_LAUNCHPAD"
    elif abs(poc_recent - poc_early) / max(poc_early, 1e-9) <= 0.005 or poc_pos >= 0.45:
        poc_score = 4.0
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

    # 5. AMT Value Area, Profile Shape, Delta & HVN Wall Adjustment (-4.0 to +3.0 pts)
    profile_shape = vp_struct["shape"]
    poc_delta_pct = vp_recent["poc_delta_pct"]
    net_delta_pct = vp_recent["net_delta_pct"]
    amt_adj = 0.0
    if (
        ptype == "RESISTANCE"
        and va_migration_state == "VA_MIGRATING_HIGHER"
        and (
            price_vs_va == "ABOVE_VAH"
            or (price_vs_va == "UPPER_VA_ABOVE_POC" and spot_now >= vp_struct["vah"])
        )
    ) or (
        ptype == "SUPPORT"
        and va_migration_state == "VA_MIGRATING_LOWER"
        and (
            price_vs_va == "BELOW_VAL"
            or (price_vs_va == "LOWER_VA_BELOW_POC" and spot_now <= vp_struct["val"])
        )
    ):
        amt_adj += 1.5
    if (ptype == "RESISTANCE" and profile_shape == "P_SHAPE") or (ptype == "SUPPORT" and profile_shape == "b_SHAPE"):
        amt_adj += 1.0
    if (ptype == "RESISTANCE" and poc_delta_pct >= 8.0) or (ptype == "SUPPORT" and poc_delta_pct <= -8.0):
        amt_adj += 0.5
    if va_away:
        amt_adj -= 2.0
    if overhead_hvn_wall:
        amt_adj -= 1.5
    if (ptype == "RESISTANCE" and poc_delta_pct <= -12.0) or (ptype == "SUPPORT" and poc_delta_pct >= 12.0):
        amt_adj -= 1.0
    amt_adj = round(float(np.clip(amt_adj, -4.0, 3.0)), 1)

    total_b = round(float(np.clip(rej_score + poc_score + cvd_score + vsa_adj + amt_adj, 0.0, 35.0)), 1)

    return {
        "score": total_b,
        "sub_scores": {
            "rejection_vol_decay": round(rej_score, 1),
            "poc_migration": round(poc_score, 1),
            "cvd_absorption": round(cvd_score, 1),
            "vsa_adj": round(vsa_adj, 1),
            "amt_adj": amt_adj,
        },
        "vsa_signal": vsa_signal,
        "rejection_vol_trend": rej_trend,
        "rejection_vols": [round(v, 0) for v in rej_vols],
        "poc_shift": poc_shift,
        "poc_price": round(poc_recent, 2),
        "poc_early": round(poc_early, 2),
        "poc_shift_pct": round(poc_shift_pct, 2),
        "nearest_hvn": round(hvn_recent, 2),
        "nearest_lvn": round(lvn_recent, 2),
        "poc_pos_in_range": round(poc_pos, 3),
        "va_migration_state": va_migration_state,
        "va_window_label": va_window_label,
        "va_consec_steps": int(va_consec_steps),
        "va_early": {"val": round(val_e, 2), "poc": round(poc_early, 2), "vah": round(vah_e, 2)},
        "va_recent": {"val": round(val_r, 2), "poc": round(poc_recent, 2), "vah": round(vah_r, 2)},
        "price_vs_va": price_vs_va,
        "profile_shape": profile_shape,
        "poc_delta_pct": poc_delta_pct,
        "net_delta_pct": net_delta_pct,
        "overhead_hvn_wall": overhead_hvn_wall,
        "nearest_nvpoc": nearest_nvpoc,
        "cvd_divergence": cvd_div,
        "cvd_slope_norm": round(cvd_slope_norm, 4),
        "price_slope_norm": round(price_slope_norm, 5),
        "cvd_method": "bar_clv_proxy",
        "rvol": float(rvol),
        "rvol_mode": rvol_mode,
        "bar_close_pct": float(bar_close_pct),
    }
