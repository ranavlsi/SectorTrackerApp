#!/usr/bin/env python3
"""
Market Profile (30m TPO) & Multi-Horizon Volume Profile (AMT) Engine
====================================================================
Institutional Auction Market Theory (AMT) engine powered by the DuckDB daily
lakehouse + live Alpaca 30m SIP/IEX (and yfinance fallback) bars:
  1. Multi-Horizon Volume Profiles (5D, 21D, 63D, YTD, 252D) with VAH/POC/VAL,
     HVNs, LVNs, and Shape Recognition (P, b, B, D, Trend).
  2. Multi-Session Value Area & POC Migration + Unvisited Naked VPOCs.
  3. True 30-Minute TPO Market Profile (Periods A-M, Initial Balance, IB
     Extensions, Day Type, Open Type, Single Prints, Buying/Selling Tails,
     Poor High/Low, 80% Rule, and Naked TPO POCs).
  4. Playbook Classifier, Trap/Exhaustion Vetoes, Trade Plans & Checklist.
"""
from __future__ import annotations

import datetime as dt
import json
import math
import os
import sqlite3
import time
from typing import Any, Dict, List, Optional, Tuple

import duckdb
import numpy as np
import pandas as pd
import pytz
import yfinance as yf
from dotenv import load_dotenv

try:
    from alpaca.data.enums import DataFeed
    from alpaca.data.historical import StockHistoricalDataClient
    from alpaca.data.requests import StockBarsRequest
    from alpaca.data.timeframe import TimeFrame, TimeFrameUnit
except Exception:
    DataFeed = None
    StockHistoricalDataClient = None
    StockBarsRequest = None
    TimeFrame = None
    TimeFrameUnit = None

try:
    from backend import market_hours
except Exception:
    try:
        import market_hours
    except Exception:
        market_hours = None

try:
    from backend import tradier_client
except Exception:
    try:
        import tradier_client
    except Exception:
        tradier_client = None

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(BASE_DIR)
DATA_DIR = os.path.join(BASE_DIR, "data")
PUBLIC_DIR = os.path.join(PROJECT_DIR, "public")
LAKEHOUSE_PATH = os.path.join(DATA_DIR, "daily_ohlcv.parquet")
OUT_DATA_JSON = os.path.join(DATA_DIR, "market_profile_screener.json")
OUT_PUBLIC_JSON = os.path.join(PUBLIC_DIR, "market_profile_screener.json")
OPTIONS_SUMMARY_CACHE = os.path.join(DATA_DIR, "options_screener_summary_cache.json")
OPTIONS_DB_PATH = os.path.join(DATA_DIR, "options_intelligence.db")

_OPTIONS_CACHE_MEM: Dict[str, Any] = {"mtime": 0.0, "by_ticker": {}}
_DETAIL_RAW_CACHE: Dict[str, Tuple[float, Dict[str, Any]]] = {}
_DETAIL_RAW_CACHE_TTL_SEC = 90.0

load_dotenv(os.path.join(BASE_DIR, ".env"))

ET_TZ = pytz.timezone("US/Eastern")
SCHEMA_VERSION = 3
CACHE_TTL_SECONDS = 4 * 3600
MAX_UNIVERSE_STOCKS = 350
TOP_TPO_ENRICH_COUNT = 25

CORE_ETFS = ["SPY", "QQQ", "IWM", "SMH", "XLK", "XLF", "XLE", "XLI", "XLV"]
TPO_LETTERS = "ABCDEFGHIJKLM"  # 09:30 -> 15:30 ET (13 x 30m periods)


def _sf(val: Any, default: float = 0.0) -> float:
    try:
        if val is None:
            return default
        f = float(val)
        return default if (math.isnan(f) or math.isinf(f)) else f
    except Exception:
        return default


def _si(val: Any, default: int = 0) -> int:
    try:
        if val is None:
            return default
        return int(round(float(val)))
    except Exception:
        return default


def _sanitize_json(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): _sanitize_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_sanitize_json(x) for x in obj]
    if isinstance(obj, float):
        return 0.0 if (math.isnan(obj) or math.isinf(obj)) else obj
    if hasattr(obj, "item"):
        try:
            return _sanitize_json(obj.item())
        except Exception:
            return str(obj)
    if isinstance(obj, (dt.date, dt.datetime, pd.Timestamp)):
        return str(obj)
    return obj


def _atomic_write_json(path: str, payload: Any) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    clean = _sanitize_json(payload)
    tmp_path = f"{path}.tmp.{os.getpid()}"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(clean, f, allow_nan=False)
    os.replace(tmp_path, path)


def _read_json(path: str) -> Any:
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


# ==============================================================================
# 1. VECTORIZED VOLUME PROFILE ENGINE
# ==============================================================================
def compute_volume_profile(
    df: pd.DataFrame,
    bins: int = 48,
    va_pct: float = 0.70,
    include_bins: bool = True,
) -> Optional[Dict[str, Any]]:
    """
    Computes proportional overlap Volume Profile with POC, 70% VAH/VAL,
    High Volume Nodes (HVNs), Low Volume Nodes (LVNs), and AMT shape.
    """
    if df is None or len(df) < 2:
        return None

    lows = pd.to_numeric(df["Low"], errors="coerce").to_numpy(dtype=float)
    highs = pd.to_numeric(df["High"], errors="coerce").to_numpy(dtype=float)
    closes = pd.to_numeric(df["Close"], errors="coerce").to_numpy(dtype=float)
    vols = pd.to_numeric(df["Volume"], errors="coerce").fillna(0.0).to_numpy(dtype=float)

    valid = np.isfinite(lows) & np.isfinite(highs) & np.isfinite(closes) & (vols > 0)
    if np.sum(valid) < 2:
        return None

    lows = lows[valid]
    highs = highs[valid]
    closes = closes[valid]
    vols = vols[valid]

    total_vol = float(np.sum(vols))
    if total_vol <= 0:
        return None

    p_min = float(np.min(lows))
    p_max = float(np.max(highs))
    if p_max <= p_min + 1e-6:
        mid = round(float(np.mean(closes)), 2)
        return {
            "poc": mid,
            "vah": mid,
            "val": mid,
            "va_mid": mid,
            "va_width_pct": 0.0,
            "range_low": mid,
            "range_high": mid,
            "total_volume": int(round(total_vol)),
            "hvns": [{"price": mid, "vol_pct": 100.0, "ratio_to_mean": 1.0}],
            "lvns": [],
            "shape": "D_SHAPE",
            "shape_label": "D-Shape (Balanced)",
            "bins": [],
        }

    edges = np.linspace(p_min, p_max, bins + 1)
    step = (p_max - p_min) / bins
    bin_vols = np.zeros(bins, dtype=float)
    bin_buy_vols = np.zeros(bins, dtype=float)
    bin_sell_vols = np.zeros(bins, dtype=float)

    for lo, hi, cl, v in zip(lows, highs, closes, vols):
        bar_clv = float(np.clip((cl - lo) / (hi - lo), 0.0, 1.0)) if hi > lo + 1e-6 else 0.5
        bv = v * bar_clv
        sv = v * (1.0 - bar_clv)
        if hi <= lo + 1e-6:
            idx = min(bins - 1, max(0, int((lo - p_min) / step)))
            bin_vols[idx] += v
            bin_buy_vols[idx] += bv
            bin_sell_vols[idx] += sv
            continue
        i0 = max(0, int((lo - p_min) / step))
        i1 = min(bins - 1, int((hi - p_min) / step))
        if i0 == i1:
            bin_vols[i0] += v
            bin_buy_vols[i0] += bv
            bin_sell_vols[i0] += sv
        else:
            overlaps = np.minimum(edges[i0 + 1:i1 + 2], hi) - np.maximum(edges[i0:i1 + 1], lo)
            overlaps = np.maximum(0.0, overlaps)
            o_sum = float(np.sum(overlaps))
            if o_sum > 0:
                weights = overlaps / o_sum
                bin_vols[i0:i1 + 1] += v * weights
                bin_buy_vols[i0:i1 + 1] += bv * weights
                bin_sell_vols[i0:i1 + 1] += sv * weights
            else:
                bin_vols[i0] += v
                bin_buy_vols[i0] += bv
                bin_sell_vols[i0] += sv

    poc_idx = int(np.argmax(bin_vols))
    poc_price = float((edges[poc_idx] + edges[poc_idx + 1]) / 2.0)

    # 70% Value Area expansion outward from POC
    target = total_vol * va_pct
    acc = float(bin_vols[poc_idx])
    lo_idx = poc_idx
    hi_idx = poc_idx
    while acc < target and (lo_idx > 0 or hi_idx < bins - 1):
        v_lo = float(bin_vols[lo_idx - 1]) if lo_idx > 0 else -1.0
        v_hi = float(bin_vols[hi_idx + 1]) if hi_idx < bins - 1 else -1.0
        if v_hi >= v_lo:
            hi_idx += 1
            acc += max(0.0, v_hi)
        else:
            lo_idx -= 1
            acc += max(0.0, v_lo)

    val_price = float(edges[lo_idx])
    vah_price = float(edges[hi_idx + 1])
    va_mid = (val_price + vah_price) / 2.0
    va_width_pct = ((vah_price - val_price) / max(0.01, poc_price)) * 100.0

    # HVN & LVN detection
    non_zero = bin_vols[bin_vols > 0]
    mean_vol = float(np.mean(non_zero)) if len(non_zero) > 0 else float(np.mean(bin_vols))
    smooth_vols = np.convolve(bin_vols, np.array([0.2, 0.6, 0.2]), mode="same")

    # Local peaks >= 1.35x mean
    candidate_peaks: List[Tuple[float, int]] = []
    for i in range(bins):
        v_i = float(bin_vols[i])
        if v_i < mean_vol * 1.35:
            continue
        left_v = float(bin_vols[i - 1]) if i > 0 else 0.0
        right_v = float(bin_vols[i + 1]) if i < bins - 1 else 0.0
        if v_i >= left_v and v_i >= right_v:
            candidate_peaks.append((v_i, i))
    candidate_peaks.sort(reverse=True)

    hvn_indices: List[int] = []
    for _, idx in candidate_peaks:
        if all(abs(idx - kept) >= 3 for kept in hvn_indices):
            hvn_indices.append(idx)
        if len(hvn_indices) >= 4:
            break
    if not hvn_indices:
        hvn_indices = [poc_idx]

    hvns = [
        {
            "price": round(float((edges[idx] + edges[idx + 1]) / 2.0), 2),
            "vol_pct": round((float(bin_vols[idx]) / total_vol) * 100.0, 2),
            "ratio_to_mean": round(float(bin_vols[idx]) / max(1e-6, mean_vol), 2),
            "delta_pct": round(((float(bin_buy_vols[idx]) - float(bin_sell_vols[idx])) / max(1.0, float(bin_vols[idx]))) * 100.0, 1),
        }
        for idx in sorted(hvn_indices)
    ]

    vah_vol = float(bin_vols[hi_idx])
    vah_vol_ratio = round(vah_vol / max(1e-6, mean_vol), 2)
    vah_delta_pct = round(((float(bin_buy_vols[hi_idx]) - float(bin_sell_vols[hi_idx])) / max(1.0, vah_vol)) * 100.0, 1)
    vah_out_vol = float(bin_vols[hi_idx + 1]) if hi_idx + 1 < bins else 0.0
    vah_dropoff_ratio = round(min(3.0, vah_vol / max(mean_vol * 0.25, vah_out_vol)), 2)

    val_vol = float(bin_vols[lo_idx])
    val_vol_ratio = round(val_vol / max(1e-6, mean_vol), 2)
    val_delta_pct = round(((float(bin_buy_vols[lo_idx]) - float(bin_sell_vols[lo_idx])) / max(1.0, val_vol)) * 100.0, 1)
    val_out_vol = float(bin_vols[lo_idx - 1]) if lo_idx > 0 else 0.0
    val_dropoff_ratio = round(min(3.0, val_vol / max(mean_vol * 0.25, val_out_vol)), 2)

    # Local valleys <= 0.50x mean strictly between active bounds
    active_idxs = np.where(bin_vols > 0)[0]
    min_act = int(active_idxs[0]) if len(active_idxs) else 0
    max_act = int(active_idxs[-1]) if len(active_idxs) else bins - 1

    candidate_valleys: List[Tuple[float, int]] = []
    for i in range(min_act + 1, max_act):
        v_s = float(smooth_vols[i])
        v_raw = float(bin_vols[i])
        if v_raw <= mean_vol * 0.50 and v_s <= float(smooth_vols[i - 1]) and v_s <= float(smooth_vols[i + 1]):
            candidate_valleys.append((v_raw, i))
    candidate_valleys.sort()

    lvn_indices: List[int] = []
    for _, idx in candidate_valleys:
        if all(abs(idx - kept) >= 3 for kept in lvn_indices):
            lvn_indices.append(idx)
        if len(lvn_indices) >= 4:
            break

    lvns = [
        {
            "price": round(float((edges[idx] + edges[idx + 1]) / 2.0), 2),
            "vol_pct": round((float(bin_vols[idx]) / total_vol) * 100.0, 2),
            "ratio_to_mean": round(float(bin_vols[idx]) / max(1e-6, mean_vol), 2),
        }
        for idx in sorted(lvn_indices)
    ]

    # Profile Shape Classification
    poc_rel = poc_idx / max(1, bins - 1)
    half = bins // 2
    lower_vol = float(np.sum(bin_vols[:half]))
    upper_vol = float(np.sum(bin_vols[half:]))

    # Check bimodal B-shape: two HVN peaks >= 8 bins apart with a clear valley between them
    is_bimodal = False
    if len(hvn_indices) >= 2:
        h_sorted = sorted(hvn_indices)
        for a_i in range(len(h_sorted) - 1):
            idx_a = h_sorted[a_i]
            idx_b = h_sorted[a_i + 1]
            if idx_b - idx_a >= max(5, bins // 8):
                valley_min = float(np.min(bin_vols[idx_a + 1:idx_b]))
                peak_floor = min(float(bin_vols[idx_a]), float(bin_vols[idx_b]))
                if valley_min <= peak_floor * 0.55:
                    is_bimodal = True
                    break

    range_pct = ((p_max - p_min) / max(0.01, p_min)) * 100.0
    if is_bimodal:
        shape = "B_SHAPE"
        shape_label = "B-Shape (Double Distribution)"
    elif poc_rel >= 0.60 and upper_vol >= lower_vol * 1.30:
        shape = "P_SHAPE"
        shape_label = "P-Shape (Bullish Upper Acceptance)"
    elif poc_rel <= 0.40 and lower_vol >= upper_vol * 1.30:
        shape = "b_SHAPE"
        shape_label = "b-Shape (Lower Liquidation / Base)"
    elif range_pct >= 22.0 and (hi_idx - lo_idx) / max(1, bins) >= 0.62:
        shape = "ELONGATED_TREND"
        shape_label = "Elongated Trend Profile"
    else:
        shape = "D_SHAPE"
        shape_label = "D-Shape (Balanced Bell)"

    hvn_set = set(hvn_indices)
    lvn_set = set(lvn_indices)
    net_delta_pct = round(((float(np.sum(bin_buy_vols)) - float(np.sum(bin_sell_vols))) / max(1.0, total_vol)) * 100.0, 1)
    poc_delta_pct = round(((float(bin_buy_vols[poc_idx]) - float(bin_sell_vols[poc_idx])) / max(1.0, float(bin_vols[poc_idx]))) * 100.0, 1)

    bins_out: List[Dict[str, Any]] = []
    if include_bins:
        for i in range(bins):
            b_v = float(bin_vols[i])
            b_buy = float(bin_buy_vols[i])
            b_sell = float(bin_sell_vols[i])
            b_delta = b_buy - b_sell
            b_delta_pct = round((b_delta / max(1.0, b_v)) * 100.0, 1) if b_v > 0 else 0.0
            bins_out.append({
                "price_lo": round(float(edges[i]), 2),
                "price_hi": round(float(edges[i + 1]), 2),
                "price_mid": round(float((edges[i] + edges[i + 1]) / 2.0), 2),
                "volume": int(round(b_v)),
                "buy_vol": int(round(b_buy)),
                "sell_vol": int(round(b_sell)),
                "delta": int(round(b_delta)),
                "delta_pct": b_delta_pct,
                "vol_pct": round((b_v / total_vol) * 100.0, 2),
                "in_va": bool(lo_idx <= i <= hi_idx),
                "is_poc": bool(i == poc_idx),
                "is_hvn": bool(i in hvn_set),
                "is_lvn": bool(i in lvn_set),
            })

    return {
        "poc": round(poc_price, 2),
        "vah": round(vah_price, 2),
        "val": round(val_price, 2),
        "va_mid": round(va_mid, 2),
        "va_width_pct": round(va_width_pct, 2),
        "vah_vol_ratio": vah_vol_ratio,
        "vah_delta_pct": vah_delta_pct,
        "vah_dropoff_ratio": vah_dropoff_ratio,
        "val_vol_ratio": val_vol_ratio,
        "val_delta_pct": val_delta_pct,
        "val_dropoff_ratio": val_dropoff_ratio,
        "range_low": round(p_min, 2),
        "range_high": round(p_max, 2),
        "total_volume": int(round(total_vol)),
        "net_delta_pct": net_delta_pct,
        "poc_delta_pct": poc_delta_pct,
        "hvns": hvns,
        "lvns": lvns,
        "shape": shape,
        "shape_label": shape_label,
        "bins": bins_out,
    }


# ==============================================================================
# 2. MULTI-HORIZON VOLUME PROFILE, VA MIGRATION & NAKED VPOCs
# ==============================================================================
def _compute_daily_session_va_vs_prev(df: pd.DataFrame) -> Tuple[str, float, float, float, float]:
    """Computes today vs prior day core session Value Area relation from daily OHLC."""
    if df is None or len(df) < 2:
        return ("NEUTRAL", 0.0, 0.0, 0.0, 0.0)

    def _bar_va(row: pd.Series) -> Tuple[float, float]:
        o = _sf(row.get("Open"), 0.0)
        h = _sf(row.get("High"), 0.0)
        l = _sf(row.get("Low"), 0.0)
        c = _sf(row.get("Close"), 0.0)
        rng = max(1e-6, h - l)
        typ = (h + l + 2.0 * c) / 4.0
        val = max(l, min(min(o, c), typ - 0.25 * rng))
        vah = min(h, max(max(o, c), typ + 0.25 * rng))
        return (val, vah)

    y_val, y_vah = _bar_va(df.iloc[-2])
    t_val, t_vah = _bar_va(df.iloc[-1])

    if t_val > y_vah:
        sv_state = "HIGHER_GAP"
    elif t_vah > y_vah and t_val >= y_val:
        sv_state = "HIGHER"
    elif t_vah < y_val:
        sv_state = "LOWER_GAP"
    elif t_val < y_val and t_vah <= y_vah:
        sv_state = "LOWER"
    elif t_val >= y_val and t_vah <= y_vah:
        sv_state = "INSIDE"
    elif t_val <= y_val and t_vah >= y_vah:
        sv_state = "OUTSIDE"
    else:
        sv_state = "OVERLAP"

    return (sv_state, round(t_val, 2), round(t_vah, 2), round(y_val, 2), round(y_vah, 2))


def analyze_multi_horizon_vp(
    df: pd.DataFrame,
    include_full_bins: bool = False,
) -> Dict[str, Any]:
    """
    Computes 5D, 21D, 63D, YTD, 252D Volume Profiles, rolling 5-day VA/POC
    migration, unvisited Naked VPOCs, and overhead HVN wall warnings.
    """
    n = len(df)
    curr_close = float(df["Close"].iloc[-1])

    horizons: Dict[str, Any] = {}
    bins_count = 48 if include_full_bins else 24

    slices: List[Tuple[str, pd.DataFrame]] = [
        ("5D", df.tail(5)),
        ("21D", df.tail(21)),
        ("63D", df.tail(63)),
    ]
    # YTD slice
    if "Date" in df.columns and n >= 5:
        latest_year = pd.Timestamp(df["Date"].iloc[-1]).year
        ytd_df = df[pd.to_datetime(df["Date"]).dt.year == latest_year]
        if len(ytd_df) >= 5:
            slices.append(("YTD", ytd_df))
        else:
            slices.append(("YTD", df.tail(min(n, 63))))
    slices.append(("252D", df.tail(252)))

    for label, sub in slices:
        want_bins = include_full_bins and (label in ("21D", "63D", "YTD", "252D"))
        vp = compute_volume_profile(sub, bins=bins_count if want_bins else 24, va_pct=0.70, include_bins=want_bins)
        horizons[label] = vp

    vp5 = horizons.get("5D") or {}
    vp21 = horizons.get("21D") or {}
    vp63 = horizons.get("63D") or {}
    vp252 = horizons.get("252D") or {}

    # Rolling 5-day VA/POC migration over last 10 sessions
    rolling_vps: List[Dict[str, Any]] = []
    max_look = min(10, max(0, n - 5))
    for offset in range(max_look - 1, -1, -1):
        end_i = n - offset
        start_i = max(0, end_i - 5)
        rvp = compute_volume_profile(df.iloc[start_i:end_i], bins=20, va_pct=0.70, include_bins=False)
        if rvp:
            rolling_vps.append(rvp)

    consec_higher = 0
    consec_lower = 0
    if len(rolling_vps) >= 2:
        for k in range(len(rolling_vps) - 1, 0, -1):
            cur_r = rolling_vps[k]
            prv_r = rolling_vps[k - 1]
            if (
                cur_r["vah"] >= prv_r["vah"]
                and cur_r["val"] >= prv_r["val"]
                and cur_r["va_mid"] >= prv_r["va_mid"]
                and cur_r["poc"] >= prv_r["poc"] * 0.9975
            ):
                consec_higher += 1
            else:
                break
        for k in range(len(rolling_vps) - 1, 0, -1):
            cur_r = rolling_vps[k]
            prv_r = rolling_vps[k - 1]
            if (
                cur_r["vah"] <= prv_r["vah"]
                and cur_r["val"] <= prv_r["val"]
                and cur_r["va_mid"] <= prv_r["va_mid"]
                and cur_r["poc"] <= prv_r["poc"] * 1.0025
            ):
                consec_lower += 1
            else:
                break

    poc_5d_shift_pct = 0.0
    if n >= 10:
        prev_5 = compute_volume_profile(df.iloc[-10:-5], bins=24, va_pct=0.70, include_bins=False)
        if prev_5 and prev_5["poc"] > 0 and vp5.get("poc"):
            poc_5d_shift_pct = ((vp5["poc"] - prev_5["poc"]) / prev_5["poc"]) * 100.0
    else:
        prev_5 = None

    poc_21d_shift_pct = 0.0
    if n >= 42:
        prev_21 = compute_volume_profile(df.iloc[-42:-21], bins=24, va_pct=0.70, include_bins=False)
        if prev_21 and prev_21["poc"] > 0 and vp21.get("poc"):
            poc_21d_shift_pct = ((vp21["poc"] - prev_21["poc"]) / prev_21["poc"]) * 100.0
    else:
        prev_21 = None

    # Classify overall VA migration state (guarded so dead-cat bounces cannot override 5D VA)
    if prev_5 and vp5.get("val", 0) > prev_5["val"] and vp5.get("vah", 0) > prev_5["vah"]:
        va_mig_state = "MIGRATING_HIGHER"
    elif prev_5 and vp5.get("vah", 0) < prev_5["vah"] and vp5.get("val", 0) < prev_5["val"]:
        va_mig_state = "MIGRATING_LOWER"
    elif consec_higher >= 2 and (not prev_5 or vp5.get("va_mid", 0) >= prev_5["va_mid"]):
        va_mig_state = "MIGRATING_HIGHER"
    elif consec_lower >= 2 and (not prev_5 or vp5.get("va_mid", 0) <= prev_5["va_mid"]):
        va_mig_state = "MIGRATING_LOWER"
    elif prev_5 and (vp5.get("va_mid", 0) > prev_5["va_mid"] or poc_5d_shift_pct >= 0.5):
        va_mig_state = "OVERLAPPING_HIGHER"
    elif prev_5 and vp5.get("va_mid", 0) < prev_5["va_mid"] and poc_5d_shift_pct <= -0.5:
        va_mig_state = "OVERLAPPING_LOWER"
    else:
        va_mig_state = "BALANCED_COIL"

    # Naked VPOCs: non-overlapping 5-day blocks (up to 12) + 21-day blocks (up to 6)
    naked_vpocs: List[Dict[str, Any]] = []
    seen_prices: List[float] = []

    def _scan_naked_blocks(block_len: int, max_blocks: int, h_label: str) -> None:
        end_idx = n - block_len
        blocks_done = 0
        while end_idx >= block_len and blocks_done < max_blocks:
            start_idx = end_idx - block_len
            blk_df = df.iloc[start_idx:end_idx]
            bvp = compute_volume_profile(blk_df, bins=24, va_pct=0.70, include_bins=False)
            if bvp and bvp["poc"] > 0:
                poc_p = bvp["poc"]
                subseq = df.iloc[end_idx:]
                tol = poc_p * 0.0005
                touched = bool(((subseq["Low"] <= poc_p + tol) & (subseq["High"] >= poc_p - tol)).any())
                if not touched and all(abs(poc_p - sp) / max(0.01, sp) > 0.004 for sp in seen_prices):
                    dist_pct = ((poc_p - curr_close) / max(0.01, curr_close)) * 100.0
                    blk_date = str(blk_df["Date"].iloc[-1])[:10] if "Date" in blk_df.columns else ""
                    naked_vpocs.append({
                        "price": round(poc_p, 2),
                        "dist_pct": round(dist_pct, 2),
                        "side": "ABOVE" if poc_p >= curr_close else "BELOW",
                        "horizon": h_label,
                        "block_date": blk_date,
                    })
                    seen_prices.append(poc_p)
            end_idx -= block_len
            blocks_done += 1

    _scan_naked_blocks(5, 12, "5D")
    _scan_naked_blocks(21, 6, "21D")
    naked_vpocs.sort(key=lambda x: abs(x["dist_pct"]))

    # Overhead HVN supply wall check (+0.3% to +1.8% above close in 63D or 252D)
    overhead_hvn_wall: Optional[Dict[str, Any]] = None
    wall_candidates: List[Dict[str, Any]] = []
    for h_name, h_vp in (("63D", vp63), ("252D", vp252)):
        for node in (h_vp.get("hvns") or []):
            hp = _sf(node.get("price"), 0.0)
            if hp > curr_close * 1.003 and hp <= curr_close * 1.018:
                wall_candidates.append({
                    "price": round(hp, 2),
                    "dist_pct": round(((hp - curr_close) / max(0.01, curr_close)) * 100.0, 2),
                    "horizon": h_name,
                    "ratio_to_mean": node.get("ratio_to_mean", 1.5),
                })
    if wall_candidates:
        wall_candidates.sort(key=lambda x: x["dist_pct"])
        overhead_hvn_wall = wall_candidates[0]

    return {
        "horizons": horizons,
        "va_migration_state": va_mig_state,
        "consecutive_higher_va_days": consec_higher,
        "consecutive_lower_va_days": consec_lower,
        "poc_5d_shift_pct": round(poc_5d_shift_pct, 2),
        "poc_21d_shift_pct": round(poc_21d_shift_pct, 2),
        "naked_vpocs": naked_vpocs[:6],
        "overhead_hvn_wall": overhead_hvn_wall,
    }


# ==============================================================================
# 3. TRUE 30-MINUTE TPO MARKET PROFILE ENGINE (PERIODS A - M)
# ==============================================================================
def _fetch_batched_30m_bars(tickers: List[str], days_back: int = 12) -> Dict[str, pd.DataFrame]:
    """Fetches RTH 30-minute bars (SIP + IEX) in batch for a list of tickers."""
    out: Dict[str, pd.DataFrame] = {}
    if not tickers or StockHistoricalDataClient is None or StockBarsRequest is None or DataFeed is None:
        return out

    api_key = os.getenv("APCA_API_KEY_ID")
    secret_key = os.getenv("APCA_API_SECRET_KEY")
    if not api_key or not secret_key:
        return out

    client = StockHistoricalDataClient(api_key, secret_key)
    alpaca_to_sym: Dict[str, str] = {}
    for t in tickers:
        s = str(t).upper().strip()
        if s:
            alpaca_to_sym[s.replace("-", ".")] = s

    alpaca_list = sorted(alpaca_to_sym.keys())
    now_et = dt.datetime.now(ET_TZ)
    sip_end = now_et - dt.timedelta(minutes=16)
    sip_start = now_et - dt.timedelta(days=days_back)

    def _pull(feed: Any, start_dt: dt.datetime, end_dt: Optional[dt.datetime]) -> Dict[str, pd.DataFrame]:
        res: Dict[str, pd.DataFrame] = {}
        chunk_size = 50
        for i in range(0, len(alpaca_list), chunk_size):
            chunk = alpaca_list[i:i + chunk_size]
            try:
                kwargs: Dict[str, Any] = {
                    "symbol_or_symbols": chunk,
                    "timeframe": TimeFrame(30, TimeFrameUnit.Minute),
                    "start": start_dt,
                    "feed": feed,
                }
                if end_dt is not None:
                    kwargs["end"] = end_dt
                bars = client.get_stock_bars(StockBarsRequest(**kwargs))
                df = getattr(bars, "df", None)
                if df is None or df.empty:
                    continue
                if isinstance(df.index, pd.MultiIndex):
                    for sym_k, grp in df.groupby(level=0):
                        sub = grp.droplevel(0).copy()
                        if not sub.empty:
                            res[str(sym_k)] = sub
                elif len(chunk) == 1:
                    res[chunk[0]] = df.copy()
            except Exception as e:
                print(f"[Market Profile] Alpaca 30m {feed} warning: {e}")
        return res

    sip_map = _pull(DataFeed.SIP, sip_start, sip_end)
    iex_map: Dict[str, pd.DataFrame] = {}
    is_open_now = bool(market_hours.is_23x5_session_open(now_et)) if market_hours else True
    if is_open_now:
        sess_start = market_hours.session_start_et(now_et) if market_hours else (now_et - dt.timedelta(hours=12))
        iex_start = max(sess_start, now_et - dt.timedelta(minutes=65))
        iex_map = _pull(DataFeed.IEX, iex_start, None)

    sip_cutoff_utc = pd.Timestamp(sip_end).tz_convert("UTC") - pd.Timedelta(minutes=30)

    def _norm_utc_df(df_in: Optional[pd.DataFrame]) -> Optional[pd.DataFrame]:
        if df_in is None or df_in.empty:
            return None
        d_c = df_in.copy()
        if d_c.index.tz is None:
            d_c.index = d_c.index.tz_localize("UTC")
        else:
            d_c.index = d_c.index.tz_convert("UTC")
        return d_c[~d_c.index.duplicated(keep="last")].sort_index()

    for a_sym, orig_sym in alpaca_to_sym.items():
        p_sip = _norm_utc_df(sip_map.get(a_sym))
        p_iex = _norm_utc_df(iex_map.get(a_sym))
        if p_sip is None and p_iex is None:
            continue

        if p_sip is not None and p_iex is not None:
            # Keep finished historical SIP bars, and let live IEX enrich/replace developing SIP partial bars
            sub = p_sip[p_sip.index < sip_cutoff_utc].copy()
            recent_sip = p_sip[p_sip.index >= sip_cutoff_utc]
            merged_recent_rows = []
            recent_idx = sorted(set(recent_sip.index) | set(p_iex.index))
            for ts_u in recent_idx:
                in_sip = ts_u in recent_sip.index
                in_iex = ts_u in p_iex.index
                if in_sip and in_iex:
                    rs = recent_sip.loc[ts_u]
                    ri = p_iex.loc[ts_u]
                    row_m = ri.copy()
                    row_m["open"] = float(rs["open"]) if pd.notna(rs.get("open")) else float(ri["open"])
                    row_m["high"] = max(float(rs["high"]), float(ri["high"]))
                    row_m["low"] = min(float(rs["low"]), float(ri["low"]))
                    row_m["close"] = float(ri["close"])
                    row_m["volume"] = max(float(rs.get("volume", 0) or 0), float(ri.get("volume", 0) or 0))
                    merged_recent_rows.append((ts_u, row_m))
                elif in_iex:
                    merged_recent_rows.append((ts_u, p_iex.loc[ts_u]))
                else:
                    merged_recent_rows.append((ts_u, recent_sip.loc[ts_u]))
            if merged_recent_rows:
                rec_df = pd.DataFrame([r for _, r in merged_recent_rows], index=pd.DatetimeIndex([t for t, _ in merged_recent_rows], tz="UTC"))
                sub = pd.concat([sub, rec_df], axis=0) if not sub.empty else rec_df
        else:
            sub = p_sip if p_sip is not None else p_iex.copy()

        sub = sub[~sub.index.duplicated(keep="last")].sort_index()
        sub.index = sub.index.tz_convert(ET_TZ)
        sub = sub.rename(columns={
            "open": "Open",
            "high": "High",
            "low": "Low",
            "close": "Close",
            "volume": "Volume",
        })
        sub = sub.dropna(subset=["Open", "High", "Low", "Close"]).copy()
        rth = sub.between_time("09:30", "15:59")
        if not rth.empty:
            out[orig_sym] = rth

    return out


def _fetch_single_30m_bars_with_fallback(ticker: str, days_back: int = 14) -> pd.DataFrame:
    # 1. Primary during live RTH / single-stock detail: Tradier 15m+1m consolidated bars (0s delay)
    if tradier_client is not None and tradier_client.is_configured():
        try:
            t_df = tradier_client.get_30m_rth_bars(ticker, days_back=days_back)
            if t_df is not None and len(t_df) >= 6:
                return t_df
        except Exception:
            pass

    res = _fetch_batched_30m_bars([ticker], days_back=days_back)
    df = res.get(ticker.upper().strip())
    if df is not None and len(df) >= 6:
        return df

    # yfinance fallback
    try:
        t = yf.Ticker(ticker.upper().strip())
        ydf = t.history(period="15d", interval="30m")
        if ydf is not None and not ydf.empty:
            if ydf.index.tz is None:
                ydf.index = ydf.index.tz_localize("UTC")
            ydf.index = ydf.index.tz_convert(ET_TZ)
            rth = ydf.between_time("09:30", "15:59")[["Open", "High", "Low", "Close", "Volume"]].dropna().copy()
            return rth
    except Exception:
        pass
    return pd.DataFrame()


def _fetch_latest_session_sub_bars(ticker: str, target_date: dt.date) -> Tuple[pd.DataFrame, str]:
    """Fetches 1m (Tradier real-time or Alpaca SIP+IEX) or 5m (yfinance) sub-bars for a target session."""
    sym = str(ticker).upper().strip()
    now_et = dt.datetime.now(ET_TZ)
    min_sub_1m = 1 if target_date == now_et.date() else 5

    # 1. Tradier Production 1-minute consolidated timesales (0s delay, full tape volume)
    if sym and tradier_client is not None and tradier_client.is_configured():
        try:
            t_1m = tradier_client.get_timesales_bars(sym, interval="1min", days_back=3, session_filter="open")
            if t_1m is not None and not t_1m.empty:
                t_day = t_1m[t_1m.index.date == target_date]
                if len(t_day) >= min_sub_1m:
                    return t_day[["Open", "High", "Low", "Close", "Volume"]].copy(), "1M_TRADIER"
        except Exception as e:
            print(f"[Market Profile] Tradier 1m warning for {sym}: {e}")

    if sym and StockHistoricalDataClient is not None and StockBarsRequest is not None and DataFeed is not None:
        api_key = os.getenv("APCA_API_KEY_ID")
        secret_key = os.getenv("APCA_API_SECRET_KEY")
        if api_key and secret_key:
            try:
                client = StockHistoricalDataClient(api_key, secret_key)
                a_sym = sym.replace("-", ".")
                now_et = dt.datetime.now(ET_TZ)
                sip_end = now_et - dt.timedelta(minutes=16)
                sip_start = now_et - dt.timedelta(days=3)

                parts: List[pd.DataFrame] = []
                try:
                    bars = client.get_stock_bars(StockBarsRequest(
                        symbol_or_symbols=[a_sym],
                        timeframe=TimeFrame(1, TimeFrameUnit.Minute),
                        start=sip_start,
                        end=sip_end,
                        feed=DataFeed.SIP,
                    ))
                    df_sip = getattr(bars, "df", None)
                    if df_sip is not None and not df_sip.empty:
                        if isinstance(df_sip.index, pd.MultiIndex):
                            df_sip = df_sip.droplevel(0)
                        parts.append(df_sip)
                except Exception:
                    pass

                is_open_now = bool(market_hours.is_23x5_session_open(now_et)) if market_hours else True
                if is_open_now:
                    try:
                        sess_start = market_hours.session_start_et(now_et) if market_hours else (now_et - dt.timedelta(hours=12))
                        iex_start = max(sess_start, now_et - dt.timedelta(minutes=65))
                        bars_iex = client.get_stock_bars(StockBarsRequest(
                            symbol_or_symbols=[a_sym],
                            timeframe=TimeFrame(1, TimeFrameUnit.Minute),
                            start=iex_start,
                            feed=DataFeed.IEX,
                        ))
                        df_iex = getattr(bars_iex, "df", None)
                        if df_iex is not None and not df_iex.empty:
                            if isinstance(df_iex.index, pd.MultiIndex):
                                df_iex = df_iex.droplevel(0)
                            parts.append(df_iex)
                    except Exception:
                        pass

                if parts:
                    sub = pd.concat(parts, axis=0) if len(parts) > 1 else parts[0].copy()
                    if sub.index.tz is None:
                        sub.index = sub.index.tz_localize("UTC")
                    sub.index = sub.index.tz_convert("UTC")
                    sub = sub[~sub.index.duplicated(keep="first")].sort_index()
                    sub.index = sub.index.tz_convert(ET_TZ)
                    sub = sub.rename(columns={
                        "open": "Open",
                        "high": "High",
                        "low": "Low",
                        "close": "Close",
                        "volume": "Volume",
                    }).dropna(subset=["Open", "High", "Low", "Close"]).copy()
                    rth = sub.between_time("09:30", "15:59")
                    rth_day = rth[rth.index.date == target_date]
                    min_sub_1m = 1 if target_date == now_et.date() else 5
                    if len(rth_day) >= min_sub_1m:
                        return rth_day, "1M_VOL"
            except Exception as e:
                print(f"[Market Profile] 1m sub-bar fetch warning for {sym}: {e}")

    try:
        ydf = yf.Ticker(sym).history(period="5d", interval="5m")
        if ydf is not None and not ydf.empty:
            if ydf.index.tz is None:
                ydf.index = ydf.index.tz_localize("UTC")
            ydf.index = ydf.index.tz_convert(ET_TZ)
            rth = ydf.between_time("09:30", "15:59")[["Open", "High", "Low", "Close", "Volume"]].dropna().copy()
            rth_day = rth[rth.index.date == target_date]
            min_sub_5m = 1 if target_date == dt.datetime.now(ET_TZ).date() else 3
            if len(rth_day) >= min_sub_5m:
                return rth_day, "5M_VOL"
    except Exception:
        pass

    return pd.DataFrame(), "OHLC_EST"


def _compute_weekly_levels(
    daily_df: Optional[pd.DataFrame],
    bars_30m: pd.DataFrame,
    latest_date: dt.date,
) -> Dict[str, Any]:
    """Computes current week High/Low, prior week days (excluding latest_date), and previous week High/Low."""
    cur_iso = latest_date.isocalendar()
    cur_yw = (int(cur_iso[0]), int(cur_iso[1]))

    week_buckets: Dict[Tuple[int, int], List[Tuple[dt.date, float, float]]] = {}

    if daily_df is not None and not daily_df.empty:
        for _, row in daily_df.tail(25).iterrows():
            try:
                d_val = pd.to_datetime(row["Date"]).date()
                hi = float(row["High"])
                lo = float(row["Low"])
                if not (math.isfinite(hi) and math.isfinite(lo)):
                    continue
                iso = d_val.isocalendar()
                yw = (int(iso[0]), int(iso[1]))
                week_buckets.setdefault(yw, []).append((d_val, hi, lo))
            except Exception:
                continue

    if bars_30m is not None and not bars_30m.empty:
        for d_val in sorted(set(bars_30m.index.date)):
            day_df = bars_30m[bars_30m.index.date == d_val]
            if day_df.empty:
                continue
            hi = float(day_df["High"].max())
            lo = float(day_df["Low"].min())
            iso = d_val.isocalendar()
            yw = (int(iso[0]), int(iso[1]))
            week_buckets.setdefault(yw, []).append((d_val, hi, lo))

    cur_entries = week_buckets.get(cur_yw, [])
    week_high = round(max(x[1] for x in cur_entries), 2) if cur_entries else None
    week_low = round(min(x[2] for x in cur_entries), 2) if cur_entries else None

    prior_cur_entries = [x for x in cur_entries if x[0] < latest_date]
    prior_week_days_high = round(max(x[1] for x in prior_cur_entries), 2) if prior_cur_entries else None
    prior_week_days_low = round(min(x[2] for x in prior_cur_entries), 2) if prior_cur_entries else None

    prev_yws = sorted([yw for yw in week_buckets.keys() if yw < cur_yw])
    prev_week_high = None
    prev_week_low = None
    if prev_yws:
        prev_entries = week_buckets[prev_yws[-1]]
        prev_week_high = round(max(x[1] for x in prev_entries), 2)
        prev_week_low = round(min(x[2] for x in prev_entries), 2)

    return {
        "week_high": week_high,
        "week_low": week_low,
        "prev_week_high": prev_week_high,
        "prev_week_low": prev_week_low,
        "prior_week_days_high": prior_week_days_high,
        "prior_week_days_low": prior_week_days_low,
    }


def _load_options_map() -> Dict[str, Dict[str, Any]]:
    """Loads cached real options intelligence indexed by uppercase ticker (reloads only when file mtime changes)."""
    if not os.path.exists(OPTIONS_SUMMARY_CACHE):
        return {}
    try:
        mt = os.path.getmtime(OPTIONS_SUMMARY_CACHE)
        if _OPTIONS_CACHE_MEM["by_ticker"] and _OPTIONS_CACHE_MEM["mtime"] == mt:
            return _OPTIONS_CACHE_MEM["by_ticker"]
        with open(OPTIONS_SUMMARY_CACHE, "r") as f:
            raw = json.load(f)
        by_sym: Dict[str, Dict[str, Any]] = {}
        for rec in raw.get("records", []) if isinstance(raw, dict) else []:
            sym = str(rec.get("ticker") or "").upper().strip()
            if sym:
                by_sym[sym] = rec
        _OPTIONS_CACHE_MEM["mtime"] = mt
        _OPTIONS_CACHE_MEM["by_ticker"] = by_sym
        return by_sym
    except Exception:
        return _OPTIONS_CACHE_MEM.get("by_ticker") or {}


def _load_ticker_unusual_contracts(ticker: str) -> List[Dict[str, Any]]:
    """Fetches top 5 real unusual options contracts from options_intelligence.db."""
    if not os.path.exists(OPTIONS_DB_PATH):
        return []
    sym = str(ticker or "").upper().strip()
    if not sym:
        return []
    try:
        con = sqlite3.connect(OPTIONS_DB_PATH, timeout=2.0)
        cur = con.cursor()
        row = cur.execute(
            "SELECT unusual_contracts_json FROM options_daily_summary WHERE ticker = ? ORDER BY date DESC LIMIT 1",
            (sym,),
        ).fetchone()
        con.close()
        if not row or not row[0]:
            return []
        parsed = json.loads(row[0])
        if not isinstance(parsed, list):
            return []
        out: List[Dict[str, Any]] = []
        for c in parsed[:5]:
            if not isinstance(c, dict):
                continue
            out.append({
                "type": str(c.get("contract_type") or c.get("type") or "").upper() or "-",
                "strike": _sf(c.get("strike"), 0.0),
                "expiry": c.get("expiration") or c.get("expiry") or "-",
                "volume": _si(c.get("volume"), 0),
                "oi": _si(c.get("open_interest") if c.get("open_interest") is not None else c.get("oi"), 0),
                "vol_oi": round(_sf(c.get("vol_oi_ratio") if c.get("vol_oi_ratio") is not None else c.get("vol_oi"), 0.0), 1),
            })
        return out
    except Exception:
        return []


_WALLS_CACHE_MEM: Dict[str, Tuple[float, Dict[str, Any]]] = {}

_WALL_META_KEYS = (
    "call_wall", "call_wall_oi", "call_wall_dist_pct", "call_wall_gex_m", "call_wall_oi_share_pct",
    "call_wall_strength", "call_wall_tier", "call_wall_thickness", "call_wall_gamma_short", "call_wall_gamma_reason",
    "put_wall", "put_wall_oi", "put_wall_dist_pct", "put_wall_gex_m", "put_wall_oi_share_pct",
    "put_wall_strength", "put_wall_tier", "put_wall_thickness", "put_wall_gamma_short", "put_wall_gamma_reason",
    "net_gex", "gex_regime",
)


def _extract_wall_meta(src: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Returns normalized put/call wall strength & gamma-reason metadata dict."""
    if not src:
        return None
    out = {k: src.get(k) for k in _WALL_META_KEYS if src.get(k) is not None}
    return out or None


def _bs_gamma_per_share(spot: float, strike: float, t_years: float, iv: float, r: float = 0.045) -> float:
    """Analytical Black-Scholes option gamma per share."""
    if spot <= 0 or strike <= 0 or t_years <= 1e-4 or iv <= 1e-4:
        return 0.0
    try:
        sqrt_t = math.sqrt(t_years)
        d1 = (math.log(spot / strike) + (r + 0.5 * iv * iv) * t_years) / (iv * sqrt_t)
        return math.exp(-0.5 * d1 * d1) / (spot * iv * math.sqrt(2.0 * math.pi) * sqrt_t)
    except Exception:
        return 0.0


def _attach_wall_gamma_reasons(walls: Dict[str, Any], spot_price: float, net_gex: Optional[float] = None) -> Dict[str, Any]:
    """Attaches dealer-gamma hedging rationale and regime tags to raw option wall metrics."""
    out = dict(walls)
    if not out:
        return out
    is_neg_gex = net_gex is not None and float(net_gex) < 0.0
    gex_str = f"{float(net_gex):+.1f}M" if net_gex is not None else "Neutral"

    if out.get("call_wall") is not None:
        cw_px = _sf(out.get("call_wall"), 0.0)
        cw_oi = int(_sf(out.get("call_wall_oi"), 0.0))
        cw_sh = _sf(out.get("call_wall_oi_share_pct"), 0.0)
        cw_gex = _sf(out.get("call_wall_gex_m"), 0.0)
        cw_str = int(_sf(out.get("call_wall_strength"), 50.0))
        cw_tier = str(out.get("call_wall_tier") or "MODERATE")
        cw_k_oi = f"{cw_oi / 1000.0:.1f}k" if cw_oi >= 1000 else str(cw_oi)
        if is_neg_gex:
            out["call_wall_gamma_short"] = "-GEX Squeeze / Cap"
            out["call_wall_gamma_reason"] = (
                f"{cw_tier} ({cw_str}/100) Call Wall: {cw_k_oi} OI ({cw_sh:.0f}% call OI, ${cw_gex:.1f}M GEX) inside Negative GEX ({gex_str}). "
                f"Heavy overhead call supply slows initial pushes into ${cw_px:.2f}, while acceptance above forces dealer short-gamma buying & squeeze acceleration."
            )
        else:
            out["call_wall_gamma_short"] = "+GEX Sell-Rally Cap"
            out["call_wall_gamma_reason"] = (
                f"{cw_tier} ({cw_str}/100) Call Wall: {cw_k_oi} OI ({cw_sh:.0f}% call OI, ${cw_gex:.1f}M GEX) in Positive GEX ({gex_str}). "
                f"Dealers long strike calls sell shares into rallies toward ${cw_px:.2f} — creating stiff mean-reverting resistance & expiry pin."
            )

    if out.get("put_wall") is not None:
        pw_px = _sf(out.get("put_wall"), 0.0)
        pw_oi = int(_sf(out.get("put_wall_oi"), 0.0))
        pw_sh = _sf(out.get("put_wall_oi_share_pct"), 0.0)
        pw_gex = _sf(out.get("put_wall_gex_m"), 0.0)
        pw_str = int(_sf(out.get("put_wall_strength"), 50.0))
        pw_tier = str(out.get("put_wall_tier") or "MODERATE")
        pw_k_oi = f"{pw_oi / 1000.0:.1f}k" if pw_oi >= 1000 else str(pw_oi)
        if is_neg_gex:
            out["put_wall_gamma_short"] = "-GEX Cushion / Break"
            out["put_wall_gamma_reason"] = (
                f"{pw_tier} ({pw_str}/100) Put Wall: {pw_k_oi} OI ({pw_sh:.0f}% put OI, ${pw_gex:.1f}M GEX) inside Negative GEX ({gex_str}). "
                f"Put monetization triggers sharp reflex bounces near ${pw_px:.2f}, whereas losing the wall forces dealers to short shares into downside acceleration."
            )
        else:
            out["put_wall_gamma_short"] = "+GEX Dip-Buy Floor"
            out["put_wall_gamma_reason"] = (
                f"{pw_tier} ({pw_str}/100) Put Wall: {pw_k_oi} OI ({pw_sh:.0f}% put OI, ${pw_gex:.1f}M GEX) in Positive GEX ({gex_str}). "
                f"Dealer hedging absorbs dips by buying shares approaching ${pw_px:.2f} — acting as institutional support & downside stabilization floor."
            )
    return out


def _score_wall_strength(oi: float, total_oi: float, gex_m: float, total_gex_m: float) -> Tuple[int, str, int, float]:
    """Computes 0-100 wall strength score, tier label, line thickness (2-4px), and OI share pct."""
    oi_share = min(100.0, (oi / max(1.0, total_oi)) * 100.0)
    gex_share = min(100.0, (gex_m / max(1e-6, total_gex_m)) * 100.0)
    raw_score = (
        min(35.0, oi_share * 1.45)
        + min(40.0, gex_share * 1.35)
        + min(25.0, math.log10(max(1.0, oi)) * 4.2 + min(8.0, gex_m * 0.55))
    )
    score = int(round(max(20.0, min(100.0, raw_score))))
    tier = "EXTREME" if score >= 78 else ("STRONG" if score >= 55 else "MODERATE")
    thickness = 4 if score >= 78 else (3 if score >= 55 else 2)
    return score, tier, thickness, oi_share


def _fetch_options_walls(ticker: str, spot_price: float, net_gex: Optional[float] = None) -> Dict[str, Any]:
    """Fetches real Put/Call Walls, Black-Scholes GEX ($M), 0-100 wall strength & gamma rationale (15m TTL)."""
    sym = str(ticker or "").upper().strip()
    if not sym or spot_price <= 0:
        return {}
    now_ts = time.time()
    cached = _WALLS_CACHE_MEM.get(sym)
    if cached and (now_ts - cached[0]) < 900.0:
        return _attach_wall_gamma_reasons(cached[1], spot_price, net_gex=net_gex)

    try:
        lo_bound = spot_price * 0.72
        hi_bound = spot_price * 1.28
        c_oi_map: Dict[float, float] = {}
        p_oi_map: Dict[float, float] = {}
        c_gex_map: Dict[float, float] = {}
        p_gex_map: Dict[float, float] = {}
        today = dt.datetime.now(ET_TZ).date()
        loaded_from_tradier = False

        # 1. Try Tradier Production OPRA chains + live ORATS Gamma first
        if tradier_client is not None and tradier_client.is_configured():
            try:
                cdf, _ = tradier_client.get_option_chain_df(sym, max_dte=45, include_far_iv90=False, max_expirations=4, spot_hint=spot_price)
                if cdf is not None and not cdf.empty:
                    for _, row in cdf.iterrows():
                        k = _sf(row.get("strike"), 0.0)
                        oi = _sf(row.get("openInterest"), 0.0)
                        if oi <= 0 or not (lo_bound <= k <= hi_bound):
                            continue
                        exp_s = str(row.get("expiration") or "")[:10]
                        try:
                            dte = max(1, (dt.date.fromisoformat(exp_s) - today).days)
                        except Exception:
                            dte = 14
                        t_yr = max(1.0 / 365.0, dte / 365.0)
                        iv_val = _sf(row.get("impliedVolatility"), 0.35)
                        if iv_val <= 0.01 or iv_val > 4.0:
                            iv_val = 0.35
                        gam = _sf(row.get("gamma"), 0.0)
                        if gam <= 0.0:
                            gam = _bs_gamma_per_share(spot_price, k, t_yr, iv_val)
                        gex_m = gam * oi * 100.0 * (spot_price ** 2) * 0.01 / 1e6
                        if str(row.get("optionType")) == "calls":
                            c_oi_map[k] = c_oi_map.get(k, 0.0) + oi
                            c_gex_map[k] = c_gex_map.get(k, 0.0) + gex_m
                        else:
                            p_oi_map[k] = p_oi_map.get(k, 0.0) + oi
                            p_gex_map[k] = p_gex_map.get(k, 0.0) + gex_m
                    if c_oi_map or p_oi_map:
                        loaded_from_tradier = True
            except Exception:
                pass

        # 2. YFinance fallback if Tradier unavailable or empty
        if not loaded_from_tradier:
            tk = yf.Ticker(sym)
            exps_all = list(getattr(tk, "options", []) or [])
            if not exps_all:
                _WALLS_CACHE_MEM[sym] = (now_ts, {})
                return {}
            near_exps: List[Tuple[str, float]] = []
            for e_str in exps_all[:8]:
                try:
                    ed = dt.date.fromisoformat(str(e_str)[:10])
                    dte = (ed - today).days
                    if 0 <= dte <= 45:
                        near_exps.append((str(e_str), max(1.0 / 365.0, dte / 365.0)))
                except Exception:
                    continue
            use_exps = (near_exps or [(str(e), 14.0 / 365.0) for e in exps_all[:4]])[:4]

            for exp, t_yr in use_exps:
                try:
                    ch = tk.option_chain(exp)
                    for df_side, oi_m, gex_m_map in (
                        (ch.calls, c_oi_map, c_gex_map),
                        (ch.puts, p_oi_map, p_gex_map),
                    ):
                        for _, row in df_side.iterrows():
                            k = _sf(row.get("strike"), 0.0)
                            oi = _sf(row.get("openInterest"), 0.0)
                            iv_val = _sf(row.get("impliedVolatility"), 0.35)
                            if iv_val <= 0.01 or iv_val > 4.0:
                                iv_val = 0.35
                            if oi > 0 and lo_bound <= k <= hi_bound:
                                oi_m[k] = oi_m.get(k, 0.0) + oi
                                gam = _bs_gamma_per_share(spot_price, k, t_yr, iv_val)
                                gex_m_map[k] = gex_m_map.get(k, 0.0) + (gam * oi * 100.0 * (spot_price ** 2) * 0.01 / 1e6)
                except Exception:
                    continue

        res: Dict[str, Any] = {}
        total_c_oi = sum(c_oi_map.values())
        total_c_gex = sum(c_gex_map.values())
        if c_oi_map:
            above_c = {k: v for k, v in c_oi_map.items() if k >= spot_price * 0.98}
            cw_k, cw_oi = max((above_c or c_oi_map).items(), key=lambda kv: kv[1])
            cw_gex_m = float(c_gex_map.get(cw_k, 0.0))
            cw_score, cw_tier, cw_thick, cw_oi_sh = _score_wall_strength(cw_oi, total_c_oi, cw_gex_m, total_c_gex)
            res["call_wall"] = round(float(cw_k), 2)
            res["call_wall_oi"] = int(round(cw_oi))
            res["call_wall_dist_pct"] = round(((cw_k - spot_price) / max(0.01, spot_price)) * 100.0, 2)
            res["call_wall_gex_m"] = round(cw_gex_m, 2)
            res["call_wall_oi_share_pct"] = round(cw_oi_sh, 1)
            res["call_wall_strength"] = cw_score
            res["call_wall_tier"] = cw_tier
            res["call_wall_thickness"] = cw_thick

        total_p_oi = sum(p_oi_map.values())
        total_p_gex = sum(p_gex_map.values())
        if p_oi_map:
            below_p = {k: v for k, v in p_oi_map.items() if k <= spot_price * 1.02}
            pw_k, pw_oi = max((below_p or p_oi_map).items(), key=lambda kv: kv[1])
            pw_gex_m = float(p_gex_map.get(pw_k, 0.0))
            pw_score, pw_tier, pw_thick, pw_oi_sh = _score_wall_strength(pw_oi, total_p_oi, pw_gex_m, total_p_gex)
            res["put_wall"] = round(float(pw_k), 2)
            res["put_wall_oi"] = int(round(pw_oi))
            res["put_wall_dist_pct"] = round(((pw_k - spot_price) / max(0.01, spot_price)) * 100.0, 2)
            res["put_wall_gex_m"] = round(pw_gex_m, 2)
            res["put_wall_oi_share_pct"] = round(pw_oi_sh, 1)
            res["put_wall_strength"] = pw_score
            res["put_wall_tier"] = pw_tier
            res["put_wall_thickness"] = pw_thick

        _WALLS_CACHE_MEM[sym] = (now_ts, res)
        return _attach_wall_gamma_reasons(res, spot_price, net_gex=net_gex)
    except Exception:
        _WALLS_CACHE_MEM[sym] = (now_ts, {})
        return {}


def _build_options_payload(
    ticker: str,
    spot_price: float,
    va_state: str,
    playbook_key: str,
    include_sweeps: bool = False,
) -> Optional[Dict[str, Any]]:
    """Builds verified institutional Options/GEX context for Market Profile setup evaluation."""
    rec = _load_options_map().get(str(ticker or "").upper().strip())
    rec_net_gex = _sf(rec.get("net_gex"), 0.0) if rec else None
    walls = _fetch_options_walls(ticker, spot_price, net_gex=rec_net_gex) if include_sweeps else {}
    if not rec:
        if not walls:
            return None
        return {
            "available": True,
            "net_gex": None,
            "gex_regime": "LIVE_CHAIN_WALLS",
            "max_pain": None,
            "max_pain_dist_pct": None,
            "amt_options_confluence": "LIVE_WALLS_ONLY",
            "amt_options_note": "Live Put/Call OI Walls detected from active option expirations.",
            "unusual_contracts": _load_ticker_unusual_contracts(ticker) if include_sweeps else [],
            **walls,
        }

    net_gex = _sf(rec.get("net_gex"), 0.0)
    gex_regime = "NEGATIVE_GAMMA" if net_gex < 0 else "POSITIVE_GAMMA"
    max_pain = _sf(rec.get("max_pain"), 0.0)
    max_pain_dist_pct = round(((max_pain - spot_price) / max(0.01, spot_price)) * 100.0, 2) if (max_pain > 0 and spot_price > 0) else None
    call_vol_pct = _sf(rec.get("call_vol_pct"), 0.0)
    pcr_vol = _sf(rec.get("pcr_vol"), 0.0)
    pcr_oi = _sf(rec.get("pcr_oi"), 0.0)
    flow_driver_label = str(rec.get("flow_driver_label") or "")

    # AMT x Options Confluence Regime
    if ("Conflict" in flow_driver_label or "Divergence" in flow_driver_label) or (net_gex < -50.0 and call_vol_pct >= 62.0):
        amt_conf = "FLOW_REGIME_CONFLICT"
        amt_note = (
            f"Call dominance ({call_vol_pct:.0f}%) conflicts with Negative Dealer Gamma (Net GEX {net_gex:+.1f}M) — watch Value Area rejection risk."
        )
    elif net_gex < 0 and (playbook_key == "BALANCE_BREAKOUT_LVN" or va_state in ("MIGRATING_HIGHER", "MIGRATING_LOWER")):
        amt_conf = "NEG_GAMMA_EXPANSION"
        amt_note = (
            f"Negative Gamma ({net_gex:+.1f}M) amplifies directional VA migration / LVN imbalance expansion."
        )
    elif net_gex > 0 and max_pain_dist_pct is not None and abs(max_pain_dist_pct) <= 3.0:
        amt_conf = "POS_GAMMA_VA_PIN"
        amt_note = (
            f"Positive Dealer Gamma ({net_gex:+.1f}M) favors range containment & mean reversion toward POC / Max Pain (${max_pain:.2f})."
        )
    else:
        amt_conf = "ALIGNED_NEUTRAL"
        amt_note = rec.get("flow_implication") or "Balanced dealer gamma without extreme pin or cascade pressure."

    payload: Dict[str, Any] = {
        "available": True,
        "net_gex": round(net_gex, 2),
        "gex_regime": gex_regime,
        "max_pain": round(max_pain, 2) if max_pain > 0 else None,
        "max_pain_dist_pct": max_pain_dist_pct,
        "call_vol_pct": round(call_vol_pct, 1),
        "pcr_vol": round(pcr_vol, 3),
        "pcr_oi": round(pcr_oi, 3),
        "total_vol": _si(rec.get("total_vol"), 0),
        "total_oi": _si(rec.get("total_oi"), 0),
        "oi_chg_1d_pct": round(_sf(rec.get("oi_chg_1d_pct"), 0.0), 2),
        "atm_iv_30d": round(_sf(rec.get("atm_iv_30d"), 0.0), 1),
        "iv_rank": round(_sf(rec.get("iv_rank"), 0.0), 1),
        "iv_percentile": round(_sf(rec.get("iv_percentile"), 0.0), 1),
        "skew_25d": round(_sf(rec.get("skew_25d"), 0.0), 2),
        "flow_signal": rec.get("flow_signal"),
        "flow_signal_badge": rec.get("flow_signal_badge"),
        "flow_driver_label": flow_driver_label,
        "flow_implication": rec.get("flow_implication"),
        "flow_impact_score": round(_sf(rec.get("flow_impact_score"), 0.0), 1),
        "notional_flow_m": round(_sf(rec.get("notional_flow"), 0.0) / 1e6, 1),
        "net_delta_flow_m": round(_sf(rec.get("net_delta_flow"), 0.0) / 1e6, 1),
        "vanna_fuel_pct": round(_sf(rec.get("vanna_fuel_pct"), 0.0), 1),
        "vanna_rally_badge": rec.get("vanna_rally_badge"),
        "event_vol_badge": rec.get("event_vol_badge"),
        "amt_options_confluence": amt_conf,
        "amt_options_note": amt_note,
    }
    if include_sweeps:
        payload["unusual_contracts"] = _load_ticker_unusual_contracts(ticker)
        if walls:
            payload.update(walls)
    return payload


def _calc_avwap_series(df_slice: pd.DataFrame) -> np.ndarray:
    """Computes cumulative Anchored VWAP series using Typical Price * Volume."""
    hi = df_slice["High"].astype(float).to_numpy()
    lo = df_slice["Low"].astype(float).to_numpy()
    cl = df_slice["Close"].astype(float).to_numpy()
    vo = np.maximum(0.0, df_slice["Volume"].astype(float).to_numpy())
    tp = (hi + lo + cl) / 3.0
    cum_pv = np.cumsum(tp * vo)
    cum_v = np.cumsum(vo)
    out = np.where(cum_v > 0, cum_pv / np.maximum(cum_v, 1e-9), cl)
    return out


def _detect_approaching_avwaps(
    spot: float,
    prev_close: float,
    atr20: float,
    avwap_entries: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Detects Anchored VWAPs that spot is currently testing or approaching within ATR/pct proximity."""
    if spot <= 0 or not avwap_entries:
        return []
    atr_ref = max(spot * 0.012, float(atr20 or 0.0))
    out: List[Dict[str, Any]] = []
    for entry in avwap_entries:
        av_px = _sf(entry.get("price"), 0.0)
        if av_px <= 0:
            continue
        dist_pct = ((spot - av_px) / max(0.01, av_px)) * 100.0
        abs_dist_pct = abs(dist_pct)
        dist_atr = abs(spot - av_px) / max(0.01, atr_ref)
        if dist_atr <= 0.35 or abs_dist_pct <= 0.50:
            status = "AT_LEVEL"
        elif dist_atr <= 0.85 or abs_dist_pct <= 1.50:
            status = "IMMINENT"
        elif dist_atr <= 1.40 or abs_dist_pct <= 2.50:
            status = "NEAR"
        else:
            continue

        closing_in = bool(prev_close > 0 and abs(spot - av_px) < abs(prev_close - av_px))
        role = "SUPPORT_TEST" if spot >= av_px else "RESISTANCE_TEST"
        lbl = str(entry.get("label") or entry.get("key") or "AVWAP")
        if status == "AT_LEVEL":
            direction_label = "TESTING NOW"
        elif spot >= av_px:
            direction_label = "PULLBACK TO SUP ↓" if closing_in else "NEAR SUP ↓"
        else:
            direction_label = "APPROACHING RES ↑" if closing_in else "NEAR RES ↑"

        if role == "SUPPORT_TEST":
            reason = (
                f"Spot ${spot:.2f} is {abs_dist_pct:.2f}% ({dist_atr:.2f}x ATR) above {lbl} (${av_px:.2f}) "
                f"— testing institutional buyer cost basis for support absorption."
            )
        else:
            reason = (
                f"Spot ${spot:.2f} is {abs_dist_pct:.2f}% ({dist_atr:.2f}x ATR) below {lbl} (${av_px:.2f}) "
                f"— approaching overhead institutional supply/breakeven resistance."
            )

        out.append({
            "key": entry.get("key"),
            "label": lbl,
            "price": round(av_px, 2),
            "dist_pct": round(dist_pct, 2),
            "dist_atr": round(dist_atr, 2),
            "status": status,
            "closing_in": closing_in,
            "role": role,
            "direction_label": direction_label,
            "color": entry.get("color") or "#38bdf8",
            "anchor_date": entry.get("anchor_date"),
            "reason": reason,
        })

    out.sort(key=lambda x: (0 if x["status"] == "AT_LEVEL" else (1 if x["closing_in"] else 2), x["dist_atr"]))
    is_pinch = len(out) >= 2
    for item in out:
        item["confluence_count"] = len(out)
        item["is_avwap_pinch"] = is_pinch
    return out


def compute_avwap_suite(
    daily_df: pd.DataFrame,
    bars_30m: Optional[pd.DataFrame],
    sub_bars_latest: Optional[pd.DataFrame],
    latest_date: Optional[dt.date],
    curve_start_idx: int = 0,
    live_price: Optional[float] = None,
    atr20: Optional[float] = None,
) -> Dict[str, Any]:
    """Computes Daily Anchored VWAPs (YTD, Swing Low, Swing High, Max-Vol Bar, 21D) + Session VWAP & WTD AVWAP."""
    n = len(daily_df)
    if n == 0:
        return {"session_vwap": None, "wtd_avwap": None, "period_vwaps": {}, "anchors": [], "summary": {}}

    spot = _sf(live_price, float(daily_df["Close"].iloc[-1]))
    dates_s = pd.to_datetime(daily_df["Date"])
    latest_yr = int(dates_s.iloc[-1].year)
    yr_idxs = [i for i, d_v in enumerate(dates_s) if int(d_v.year) == latest_yr]
    ytd_idx = yr_idxs[0] if yr_idxs else 0

    w63_start = max(0, n - 63)
    sub63 = daily_df.iloc[w63_start:]
    sw_lo_idx = int(sub63["Low"].astype(float).idxmin())
    sw_hi_idx = int(sub63["High"].astype(float).idxmax())
    max_vol_idx = int(sub63["Volume"].astype(float).idxmax())
    m21_idx = max(0, n - 21)

    anchor_specs = [
        ("ytd", f"YTD ({latest_yr})", ytd_idx, "#e879f9"),
        ("swing_low", "63D Swing Low", sw_lo_idx, "#34d399"),
        ("swing_high", "63D Swing High", sw_hi_idx, "#fb7185"),
        ("max_vol", "63D Max-Vol Bar", max_vol_idx, "#fbbf24"),
        ("month_21d", "21D Anchor", m21_idx, "#38bdf8"),
    ]

    curve_len = max(1, n - curve_start_idx)
    anchors_out: List[Dict[str, Any]] = []
    summary_map: Dict[str, Optional[float]] = {}

    for a_key, a_lbl, a_idx, a_col in anchor_specs:
        a_idx = max(0, min(n - 1, int(a_idx)))
        av_arr = _calc_avwap_series(daily_df.iloc[a_idx:])
        av_last = round(float(av_arr[-1]), 2) if len(av_arr) else None
        aligned: List[Optional[float]] = [None] * curve_len
        for rel_i, val in enumerate(av_arr):
            abs_i = a_idx + rel_i
            c_i = abs_i - curve_start_idx
            if 0 <= c_i < curve_len and math.isfinite(float(val)):
                aligned[c_i] = round(float(val), 2)
        dist_pct = round(((spot - av_last) / max(0.01, av_last)) * 100.0, 2) if (av_last and spot > 0) else 0.0
        a_date = str(dates_s.iloc[a_idx])[:10]
        anchors_out.append({
            "key": a_key,
            "label": a_lbl,
            "anchor_date": a_date,
            "price": av_last,
            "dist_pct": dist_pct,
            "side": "ABOVE" if (av_last is not None and spot >= av_last) else "BELOW",
            "color": a_col,
            "curve": aligned,
        })
        summary_map[a_key] = av_last

    # Intraday Session VWAP, Per-Period VWAPs (Session + WTD), and Week-to-Date AVWAP
    session_vwap: Optional[float] = None
    wtd_avwap: Optional[float] = None
    period_vwaps: Dict[str, float] = {}
    period_wtd_vwaps: Dict[str, float] = {}

    rth_30 = bars_30m.between_time("09:30", "15:59").copy() if (bars_30m is not None and not bars_30m.empty) else pd.DataFrame()
    eff_date = latest_date or (max(rth_30.index.date) if not rth_30.empty else None)

    sess_vwap_df = None
    if sub_bars_latest is not None and len(sub_bars_latest) >= 5:
        sess_vwap_df = sub_bars_latest.sort_index()
    elif not rth_30.empty and eff_date is not None:
        d_sub = rth_30[rth_30.index.date == eff_date].sort_index()
        if not d_sub.empty:
            sess_vwap_df = d_sub

    if sess_vwap_df is not None and not sess_vwap_df.empty:
        sv_arr = _calc_avwap_series(sess_vwap_df)
        if len(sv_arr) > 0 and math.isfinite(float(sv_arr[-1])):
            session_vwap = round(float(sv_arr[-1]), 2)
        for idx_r, (ts, _) in enumerate(sess_vwap_df.iterrows()):
            mins = ts.hour * 60 + ts.minute
            idx_30 = (mins - (9 * 60 + 30)) // 30
            if 0 <= idx_30 < len(TPO_LETTERS):
                ltr = TPO_LETTERS[idx_30]
                v_at = sv_arr[idx_r]
                if math.isfinite(float(v_at)):
                    period_vwaps[ltr] = round(float(v_at), 2)

    if not rth_30.empty and eff_date is not None:
        cur_iso = eff_date.isocalendar()
        cur_yw = (int(cur_iso[0]), int(cur_iso[1]))
        wtd_mask = [(int(d.isocalendar()[0]), int(d.isocalendar()[1])) == cur_yw and d <= eff_date for d in rth_30.index.date]
        wtd_df = rth_30[wtd_mask].sort_index()
        if not wtd_df.empty:
            wv_arr = _calc_avwap_series(wtd_df)
            if len(wv_arr) > 0 and math.isfinite(float(wv_arr[-1])):
                wtd_avwap = round(float(wv_arr[-1]), 2)
            for idx_w, (ts_w, _) in enumerate(wtd_df.iterrows()):
                if ts_w.date() == eff_date:
                    mins_w = ts_w.hour * 60 + ts_w.minute
                    idx_30_w = (mins_w - (9 * 60 + 30)) // 30
                    if 0 <= idx_30_w < len(TPO_LETTERS) and idx_w < len(wv_arr):
                        vw_at = wv_arr[idx_w]
                        if math.isfinite(float(vw_at)):
                            period_wtd_vwaps[TPO_LETTERS[idx_30_w]] = round(float(vw_at), 2)

    # Smooth curves for Composite Daily chart (rolling 1-day Typical-Price Session VWAP + WTD cumulative VWAP)
    session_vwap_curve: List[Optional[float]] = [None] * curve_len
    sess_curve_bars = min(30, curve_len)
    for c_i in range(max(0, curve_len - sess_curve_bars), curve_len):
        abs_i = curve_start_idx + c_i
        if 0 <= abs_i < n:
            rw = daily_df.iloc[abs_i]
            tp_day = (_sf(rw["High"]) + _sf(rw["Low"]) + _sf(rw["Close"])) / 3.0
            if math.isfinite(tp_day) and tp_day > 0:
                session_vwap_curve[c_i] = round(tp_day, 2)
    if session_vwap is not None and curve_len > 0:
        session_vwap_curve[-1] = session_vwap

    wtd_curve: List[Optional[float]] = [None] * curve_len
    if n > 0:
        last_iso = dates_s.iloc[-1].isocalendar()
        last_yw = (int(last_iso[0]), int(last_iso[1]))
        w_start_abs = n - 1
        while w_start_abs > 0:
            prev_iso = dates_s.iloc[w_start_abs - 1].isocalendar()
            if (int(prev_iso[0]), int(prev_iso[1])) == last_yw:
                w_start_abs -= 1
            else:
                break
        if (n - w_start_abs) < 4:
            # Ensure WTD curve has at least ~5 bars of visible curve (include prior week if early week)
            w_start_abs = max(0, n - 5)
        wtd_daily_arr = _calc_avwap_series(daily_df.iloc[w_start_abs:])
        for rel_i, val in enumerate(wtd_daily_arr):
            c_i = (w_start_abs + rel_i) - curve_start_idx
            if 0 <= c_i < curve_len and math.isfinite(float(val)):
                wtd_curve[c_i] = round(float(val), 2)
        if wtd_avwap is not None and curve_len > 0:
            wtd_curve[-1] = wtd_avwap

    summary_map["session_vwap"] = session_vwap
    summary_map["wtd_avwap"] = wtd_avwap

    prev_close = float(daily_df["Close"].iloc[-2]) if n >= 2 else spot
    eff_atr = (
        float(atr20)
        if (atr20 is not None and atr20 > 0)
        else float((daily_df["High"].astype(float) - daily_df["Low"].astype(float)).tail(20).mean())
    )
    all_entries = [
        {"key": a["key"], "label": a["label"], "price": a["price"], "color": a["color"], "anchor_date": a["anchor_date"]}
        for a in anchors_out
        if a.get("price") is not None
    ]
    if session_vwap is not None:
        all_entries.append({
            "key": "session_vwap",
            "label": "Session VWAP",
            "price": session_vwap,
            "color": "#14b8a6",
            "anchor_date": str(eff_date) if eff_date else None,
        })
    if wtd_avwap is not None:
        all_entries.append({
            "key": "wtd_avwap",
            "label": "WTD AVWAP",
            "price": wtd_avwap,
            "color": "#818cf8",
            "anchor_date": str(eff_date) if eff_date else None,
        })

    approaching = _detect_approaching_avwaps(spot, prev_close, eff_atr, all_entries)
    app_by_key = {str(a.get("key") or ""): a for a in approaching}
    for a in anchors_out:
        hit = app_by_key.get(str(a.get("key") or ""))
        if hit:
            a["approaching_status"] = hit["status"]
            a["direction_label"] = hit["direction_label"]
            a["closing_in"] = hit["closing_in"]
            a["dist_atr"] = hit["dist_atr"]
            a["role"] = hit["role"]
            a["reason"] = hit["reason"]

    sess_vwap_dist_pct = (
        round(((spot - session_vwap) / max(0.01, session_vwap)) * 100.0, 2)
        if (session_vwap is not None and session_vwap > 0 and spot > 0)
        else None
    )
    wtd_avwap_dist_pct = (
        round(((spot - wtd_avwap) / max(0.01, wtd_avwap)) * 100.0, 2)
        if (wtd_avwap is not None and wtd_avwap > 0 and spot > 0)
        else None
    )

    return {
        "session_vwap": session_vwap,
        "session_vwap_dist_pct": sess_vwap_dist_pct,
        "wtd_avwap": wtd_avwap,
        "wtd_avwap_dist_pct": wtd_avwap_dist_pct,
        "session_vwap_approaching": app_by_key.get("session_vwap"),
        "wtd_avwap_approaching": app_by_key.get("wtd_avwap"),
        "period_vwaps": period_vwaps,
        "period_wtd_vwaps": period_wtd_vwaps,
        "session_vwap_curve": session_vwap_curve,
        "wtd_curve": wtd_curve,
        "anchors": anchors_out,
        "approaching_avwaps": approaching,
        "nearest_avwap": approaching[0] if approaching else None,
        "avwap_confluence_count": len(approaching),
        "summary": summary_map,
    }


CLEAN_TPO_TICKS = [
    0.01, 0.02, 0.05, 0.10, 0.15, 0.20, 0.25, 0.50, 0.75, 1.00,
    1.50, 2.00, 2.50, 3.00, 5.00, 10.00, 15.00, 20.00, 25.00, 50.00,
]


def _compute_adaptive_tpo_step(
    price: float,
    daily_atr20: float,
    span: float,
    mode: str = "SESSION",
    tick_mult: float = 1.0,
) -> Tuple[float, str]:
    """Selects a clean institutional TPO tick scaled to both ATR and stock price tier, guaranteeing Fine 0.5x < Auto ATR < Coarse 2x."""
    px = max(0.5, float(price or 1.0))
    if px < 20.0:
        price_floor = 0.02
    elif px < 50.0:
        price_floor = 0.05
    elif px < 150.0:
        price_floor = 0.10
    elif px < 400.0:
        price_floor = 0.25
    elif px < 1000.0:
        price_floor = 0.50
    else:
        price_floor = 1.00

    atr_ref = float(daily_atr20) if (daily_atr20 and math.isfinite(daily_atr20) and daily_atr20 > 0) else max(span, px * 0.015)
    div = 24.0 if mode == "SESSION" else 16.0
    eff_span = max(0.02, float(span or atr_ref))

    # 1. Baseline 1.0x Auto ATR step
    raw_base = max(atr_ref / div, price_floor)
    base_idx = min(range(len(CLEAN_TPO_TICKS)), key=lambda i: abs(math.log(CLEAN_TPO_TICKS[i]) - math.log(max(0.01, raw_base))))
    min_rows = 12 if mode == "SESSION" else 16
    max_rows = 44 if mode == "SESSION" else 48
    while base_idx < len(CLEAN_TPO_TICKS) - 1 and (math.ceil(eff_span / CLEAN_TPO_TICKS[base_idx]) + 1) > max_rows:
        base_idx += 1
    while base_idx > 0 and (math.ceil(eff_span / CLEAN_TPO_TICKS[base_idx]) + 1) < min_rows and CLEAN_TPO_TICKS[base_idx - 1] >= price_floor * 0.5:
        base_idx -= 1

    # 2. Apply user Fine 0.5x / Coarse 2x multiplier relative to baseline so it ALWAYS changes granularity visibly
    mult = max(0.5, min(2.0, float(tick_mult or 1.0)))
    if mult <= 0.6:
        target_tick = CLEAN_TPO_TICKS[base_idx] * mult
        idx = min(range(len(CLEAN_TPO_TICKS)), key=lambda i: abs(math.log(CLEAN_TPO_TICKS[i]) - math.log(max(0.01, target_tick))))
        if base_idx > 0:
            idx = min(idx, base_idx - 1)
        fine_max_rows = 88 if mode == "SESSION" else 96
        while idx < len(CLEAN_TPO_TICKS) - 1 and (math.ceil(eff_span / CLEAN_TPO_TICKS[idx]) + 1) > fine_max_rows:
            idx += 1
    elif mult >= 1.6:
        target_tick = CLEAN_TPO_TICKS[base_idx] * mult
        idx = min(range(len(CLEAN_TPO_TICKS)), key=lambda i: abs(math.log(CLEAN_TPO_TICKS[i]) - math.log(max(0.01, target_tick))))
        if base_idx < len(CLEAN_TPO_TICKS) - 1:
            idx = max(idx, base_idx + 1)
        coarse_min_rows = 5 if mode == "SESSION" else 7
        while idx > 0 and (math.ceil(eff_span / CLEAN_TPO_TICKS[idx]) + 1) < coarse_min_rows:
            idx -= 1
    else:
        idx = base_idx

    tick = CLEAN_TPO_TICKS[idx]
    mult_tag = " (Fine 0.5x)" if mult <= 0.6 else (" (Coarse 2x)" if mult >= 1.6 else "")
    basis = f"ATR ${atr_ref:.2f} · ${px:.0f} Tier{mult_tag}"
    return tick, basis


def _build_clean_price_grid(low_px: float, high_px: float, tick: float) -> List[float]:
    """Builds a deduplicated sorted ascending price grid aligned to clean multiples of `tick`."""
    t = max(0.01, float(tick))
    grid_lo = round(math.floor(low_px / t) * t, 2)
    grid_hi = round(math.ceil(high_px / t) * t, 2)
    if grid_hi <= grid_lo:
        grid_hi = round(grid_lo + t, 2)
    n_steps = max(1, int(round((grid_hi - grid_lo) / t)))
    out: List[float] = []
    seen = set()
    for i in range(n_steps + 1):
        val = round(grid_lo + i * t, 2)
        if val not in seen:
            seen.add(val)
            out.append(val)
    return out


def _detect_otf_streak(
    recs: List[Tuple[str, float, float, float, float, float]],
    steps: List[str],
    tol: float,
) -> Tuple[str, int, Optional[str], Optional[float]]:
    """Detects active or developing 30m One-Timeframing streak from period records."""
    n_p = len(recs)
    otf_direction = "ROTATIONAL"
    otf_streak_periods = 0
    otf_streak_span: Optional[str] = None
    otf_invalidation_price: Optional[float] = None
    if n_p < 2:
        return otf_direction, otf_streak_periods, otf_streak_span, otf_invalidation_price

    up_len = 0
    dn_len = 0
    for idx in range(n_p - 1, 0, -1):
        if steps[idx] == "OTF_UP":
            up_len += 1
        else:
            break
    for idx in range(n_p - 1, 0, -1):
        if steps[idx] == "OTF_DOWN":
            dn_len += 1
        else:
            break

    # Early session Period B: allow single A->B step as developing OTF
    min_streak = 1 if n_p == 2 else 2
    if up_len >= min_streak:
        otf_direction = "UP"
        start_i = max(0, n_p - 1 - up_len)
        otf_streak_periods = up_len + 1
        otf_streak_span = f"{recs[start_i][0]}→{recs[-1][0]}"
        otf_invalidation_price = round(float(recs[-2][3]), 2)
    elif dn_len >= min_streak:
        otf_direction = "DOWN"
        start_i = max(0, n_p - 1 - dn_len)
        otf_streak_periods = dn_len + 1
        otf_streak_span = f"{recs[start_i][0]}→{recs[-1][0]}"
        otf_invalidation_price = round(float(recs[-2][2]), 2)
    else:
        up_run = 0
        dn_run = 0
        had_up_break = False
        had_dn_break = False
        for idx, st_l in enumerate(steps):
            if st_l == "OTF_UP":
                up_run += 1
                dn_run = 0
            elif st_l == "OTF_DOWN":
                dn_run += 1
                up_run = 0
            else:
                if up_run >= 2 and idx >= n_p - 3:
                    had_up_break = True
                if dn_run >= 2 and idx >= n_p - 3:
                    had_dn_break = True
                up_run = 0
                dn_run = 0
        if had_up_break and not had_dn_break:
            otf_direction = "BROKEN_UP"
        elif had_dn_break and not had_up_break:
            otf_direction = "BROKEN_DOWN"

    return otf_direction, otf_streak_periods, otf_streak_span, otf_invalidation_price


def _score_participant_snapshot(
    n_p: int,
    otf_direction: str,
    otf_streak_periods: int,
    otf_streak_span: Optional[str],
    otf_invalidation_price: Optional[float],
    rf_total: int,
    open_type: str,
    day_type: str,
    range_ext_dir: str,
    ib_vs_atr: float,
    buying_tail: bool,
    selling_tail: bool,
    poor_high: bool,
    poor_low: bool,
    weak_high: bool,
    weak_low: bool,
    single_prints_count: int,
    intraday_poc_migration: str,
    va_vs_prev: str,
    activity_type: str,
    prominent_poc: bool,
    max_cnt: int,
    hb_crosses: int,
    s_open: float,
    s_close: float,
    session_halfback: float,
    sess_vwap_val: Optional[float],
    session_rvol: Optional[float],
) -> Dict[str, Any]:
    """Computes weighted OTF Buyer vs OTF Seller vs Day Trader score and shares for any cumulative prefix."""
    otf_bull = 0.0
    otf_bear = 0.0
    dt_pts = 0.0
    bull_reasons: List[str] = []
    bear_reasons: List[str] = []
    dt_reasons: List[str] = []
    early_session = n_p <= 2

    if otf_direction == "UP":
        w = 18.0 if (early_session and otf_streak_periods == 2) else (24.0 + min(12.0, max(0, otf_streak_periods - 2) * 4.0))
        otf_bull += w
        lbl = f"Early 30m OTF Up ({otf_streak_span})" if early_session else f"30m OTF Up ({otf_streak_span})"
        bull_reasons.append(lbl)
    elif otf_direction == "DOWN":
        w = 18.0 if (early_session and otf_streak_periods == 2) else (24.0 + min(12.0, max(0, otf_streak_periods - 2) * 4.0))
        otf_bear += w
        lbl = f"Early 30m OTF Down ({otf_streak_span})" if early_session else f"30m OTF Down ({otf_streak_span})"
        bear_reasons.append(lbl)
    elif otf_direction in ("ROTATIONAL", "BROKEN_UP", "BROKEN_DOWN"):
        dt_pts += (10.0 if early_session else 16.0)
        if not early_session:
            dt_reasons.append("No active 30m OTF streak" if otf_direction == "ROTATIONAL" else "Prior OTF streak broken")
        else:
            dt_reasons.append("IB still forming (rotational open)")

    if rf_total >= 3 or (early_session and rf_total >= 2):
        otf_bull += min(20.0, 8.0 + rf_total * 1.8)
        bull_reasons.append(f"Rotation Factor +{rf_total}")
    elif rf_total <= -3 or (early_session and rf_total <= -2):
        otf_bear += min(20.0, 8.0 + abs(rf_total) * 1.8)
        bear_reasons.append(f"Rotation Factor {rf_total}")
    elif not early_session:
        dt_pts += 15.0
        dt_reasons.append(f"Flat RF ({rf_total:+d})")
    else:
        dt_pts += 8.0

    if open_type in ("OPEN_DRIVE", "OPEN_TEST_DRIVE"):
        if s_close >= s_open:
            otf_bull += 14.0
            bull_reasons.append(open_type.replace("_", " ").title())
        else:
            otf_bear += 14.0
            bear_reasons.append(open_type.replace("_", " ").title())
    elif open_type == "OPEN_REJECTION_REVERSE":
        if s_close >= session_halfback:
            otf_bull += 8.0
        else:
            otf_bear += 8.0
    else:
        dt_pts += 10.0 if early_session else 12.0
        dt_reasons.append("Open Auction rotation")

    if not early_session:
        if day_type in ("TREND_DAY", "DOUBLE_DISTRIBUTION"):
            if s_close >= session_halfback:
                otf_bull += 16.0
                bull_reasons.append(day_type.replace("_", " ").title())
            else:
                otf_bear += 16.0
                bear_reasons.append(day_type.replace("_", " ").title())
        elif day_type == "NEUTRAL_EXTREME":
            if s_close >= session_halfback:
                otf_bull += 12.0
                bull_reasons.append("Neutral Extreme High Close")
            else:
                otf_bear += 12.0
                bear_reasons.append("Neutral Extreme Low Close")
        elif day_type == "BALANCE_DAY":
            dt_pts += 18.0
            dt_reasons.append("Balance Day bracket")
        elif range_ext_dir == "NONE":
            dt_pts += 14.0
            dt_reasons.append("Zero IB range extension")

    if range_ext_dir == "UP":
        otf_bull += 10.0
        bull_reasons.append("IB Extension Up")
    elif range_ext_dir == "DOWN":
        otf_bear += 10.0
        bear_reasons.append("IB Extension Down")
    elif range_ext_dir == "BOTH" and not early_session:
        dt_pts += 10.0
        dt_reasons.append("2-sided IB extension chop")

    if buying_tail and not selling_tail:
        otf_bull += 10.0
        bull_reasons.append("OTF Buying Tail")
    elif selling_tail and not buying_tail:
        otf_bear += 10.0
        bear_reasons.append("OTF Selling Tail")

    if single_prints_count > 0:
        if s_close >= session_halfback:
            otf_bull += 8.0
            bull_reasons.append(f"{single_prints_count}x Single Print(s)")
        else:
            otf_bear += 8.0
            bear_reasons.append(f"{single_prints_count}x Single Print(s)")

    if va_vs_prev in ("HIGHER", "HIGHER_GAP"):
        otf_bull += 10.0
        bull_reasons.append(f"Value {va_vs_prev.replace('_', ' ').title()}")
    elif va_vs_prev in ("LOWER", "LOWER_GAP"):
        otf_bear += 10.0
        bear_reasons.append(f"Value {va_vs_prev.replace('_', ' ').title()}")
    elif va_vs_prev in ("INSIDE", "OVERLAP"):
        dt_pts += 8.0

    if intraday_poc_migration == "MIGRATING_UP":
        otf_bull += 8.0
        bull_reasons.append("Intraday POC Migrating Up")
    elif intraday_poc_migration == "MIGRATING_DOWN":
        otf_bear += 8.0
        bear_reasons.append("Intraday POC Migrating Down")
    elif not early_session:
        dt_pts += 6.0

    if activity_type == "INITIATIVE_BUYING":
        otf_bull += 10.0
        bull_reasons.append("Initiative Buying > pVAH")
    elif activity_type == "INITIATIVE_SELLING":
        otf_bear += 10.0
        bear_reasons.append("Initiative Selling < pVAL")
    elif activity_type in ("RESPONSIVE_BUYING", "RESPONSIVE_SELLING"):
        dt_pts += 6.0
        dt_reasons.append(activity_type.replace("_", " ").title())

    if poor_high or poor_low or weak_high or weak_low:
        dt_pts += 10.0
        pf_tags = []
        if poor_high:
            pf_tags.append("Poor High")
        if poor_low:
            pf_tags.append("Poor Low")
        if weak_high:
            pf_tags.append("Weak High")
        if weak_low:
            pf_tags.append("Weak Low")
        dt_reasons.append("/".join(pf_tags[:2]))

    if prominent_poc:
        dt_pts += 10.0
        dt_reasons.append(f"Prominent {max_cnt}-TPO POC")

    if hb_crosses >= 3:
        dt_pts += 10.0
        dt_reasons.append(f"{hb_crosses}x Half-Back crosses")

    if (not early_session) and ib_vs_atr >= 1.15 and range_ext_dir in ("NONE", "BOTH"):
        dt_pts += 8.0
        dt_reasons.append(f"Wide IB ({ib_vs_atr:.2f}x ATR)")

    if session_rvol is not None:
        if session_rvol >= 1.25:
            if otf_bull >= otf_bear:
                otf_bull += 6.0
                bull_reasons.append(f"RVOL {session_rvol:.2f}x")
            else:
                otf_bear += 6.0
                bear_reasons.append(f"RVOL {session_rvol:.2f}x")
        elif session_rvol <= 0.80:
            dt_pts += 6.0
            dt_reasons.append(f"Light RVOL {session_rvol:.2f}x")

    if sess_vwap_val is not None:
        if early_session:
            if s_close > sess_vwap_val * 1.0005:
                otf_bull += 6.0
                bull_reasons.append("Holding > Live VWAP")
            elif s_close < sess_vwap_val * 0.9995:
                otf_bear += 6.0
                bear_reasons.append("Trading < Live VWAP")
        else:
            if s_close > sess_vwap_val and intraday_poc_migration == "MIGRATING_UP":
                otf_bull += 4.0
            elif s_close < sess_vwap_val and intraday_poc_migration == "MIGRATING_DOWN":
                otf_bear += 4.0

    # Normalized 3-way control power shares (sum to 100)
    b_raw = max(2.0, otf_bull)
    s_raw = max(2.0, otf_bear)
    d_raw = max(4.0, dt_pts)
    raw_sum = b_raw + s_raw + d_raw
    otf_buy_pct = int(round((b_raw / raw_sum) * 100.0))
    otf_sell_pct = int(round((s_raw / raw_sum) * 100.0))
    day_trader_pct = max(0, 100 - otf_buy_pct - otf_sell_pct)

    max_otf = max(otf_bull, otf_bear)
    total_mass = max(1.0, otf_bull + otf_bear + dt_pts)
    min_otf_thresh = 24.0 if early_session else 34.0

    if otf_direction in ("BROKEN_UP", "BROKEN_DOWN") and max_otf >= dt_pts * 0.85:
        control_state = "OTF_TRANSITION"
        control_short = "OTF SHIFT"
        control_label = "OTF Transition (One-Timeframing Broken)"
        conf_raw = 55.0 + min(30.0, abs(otf_bull - otf_bear))
        drivers = (bull_reasons if otf_bull >= otf_bear else bear_reasons)[:2] + dt_reasons[:1]
        playbook_hint = "Wait for 30m acceptance or a new Value Area edge before entering — prior OTF streak just paused."
    elif otf_bull >= otf_bear + 10.0 and otf_bull >= dt_pts * 1.02 and otf_bull >= min_otf_thresh:
        control_state = "OTF_BUYERS"
        control_short = "OTF BUY"
        control_label = "OTF Buyers in Control"
        conf_raw = 50.0 + ((otf_bull - max(otf_bear, dt_pts * 0.7)) / total_mass) * 65.0
        drivers = bull_reasons[:3]
        inv_txt = f" below ${otf_invalidation_price:.2f}" if otf_invalidation_price else " back inside IB/POC"
        playbook_hint = f"Do not fade strength blindly — ride VWAP / Single-Print pullbacks while OTF stays intact{inv_txt}."
    elif otf_bear >= otf_bull + 10.0 and otf_bear >= dt_pts * 1.02 and otf_bear >= min_otf_thresh:
        control_state = "OTF_SELLERS"
        control_short = "OTF SELL"
        control_label = "OTF Sellers in Control"
        conf_raw = 50.0 + ((otf_bear - max(otf_bull, dt_pts * 0.7)) / total_mass) * 65.0
        drivers = bear_reasons[:3]
        inv_txt = f" above ${otf_invalidation_price:.2f}" if otf_invalidation_price else " back inside IB/POC"
        playbook_hint = f"Respect institutional liquidation — fade dead-cat bounces at VWAP/Single Prints while OTF holds{inv_txt}."
    else:
        control_state = "DAY_TRADERS"
        control_short = "DAY TRADERS"
        control_label = "Day Traders / Rotational"
        conf_raw = 50.0 + ((dt_pts - max_otf * 0.55) / total_mass) * 62.0
        drivers = dt_reasons[:3] if dt_reasons else ["Rotational 30m bars around POC/Half-Back"]
        playbook_hint = "Bracketed day-trader auction — trade VAH/VAL & IB extremes back toward POC/VWAP rather than chasing breakouts."

    otf_confidence = int(round(max(35.0, min(96.0, conf_raw))))
    return {
        "control_state": control_state,
        "control_short": control_short,
        "control_label": control_label,
        "otf_confidence": otf_confidence,
        "otf_buy_pct": otf_buy_pct,
        "day_trader_pct": day_trader_pct,
        "otf_sell_pct": otf_sell_pct,
        "drivers": drivers,
        "playbook_hint": playbook_hint,
    }


def _compute_participant_control(
    period_records: List[Tuple[str, float, float, float, float, float]],
    tpo_periods: List[Dict[str, Any]],
    counts: List[int],
    tpo_poc_idx: int,
    top_i: int,
    bot_i: int,
    step: float,
    open_type: str,
    day_type: str,
    range_ext_dir: str,
    ext_ratio: float,
    ib_vs_atr: float,
    buying_tail: bool,
    selling_tail: bool,
    poor_high: bool,
    poor_low: bool,
    weak_high: bool,
    weak_low: bool,
    single_prints: List[Dict[str, Any]],
    intraday_poc_migration: str,
    va_vs_prev: str,
    prev_summary: Optional[Dict[str, Any]],
    s_open: float,
    s_high: float,
    s_low: float,
    s_close: float,
    session_halfback: float,
    sess_vwap_val: Optional[float],
    session_rvol: Optional[float] = None,
    is_live_session: bool = False,
) -> Dict[str, Any]:
    """Determines whether OTF (institutions) or Day Traders (locals) control today's auction, with live progressive timeline."""
    tol = max(step * 0.10, 0.01)
    n_p = len(period_records)

    # 1. Per-period 30m One-Timeframing & Jim Dalton Rotation Factor (RF)
    rf_total = 0
    rf_deltas: List[int] = []
    step_list: List[str] = []
    for idx in range(n_p):
        if idx == 0:
            step_lbl = "OPEN"
            rf_d = 0
        else:
            _, _, p_hi, p_lo, _, _ = period_records[idx - 1]
            _, _, c_hi, c_lo, _, _ = period_records[idx]
            hh = c_hi > p_hi + tol
            lh = c_hi < p_hi - tol
            hl = c_lo > p_lo + tol
            ll = c_lo < p_lo - tol
            rf_d = (1 if hh else (-1 if lh else 0)) + (1 if hl else (-1 if ll else 0))
            rf_total += rf_d
            if (c_lo >= p_lo - tol) and (hh or hl):
                step_lbl = "OTF_UP"
            elif (c_hi <= p_hi + tol) and (ll or lh):
                step_lbl = "OTF_DOWN"
            elif hh and ll:
                step_lbl = "OUTSIDE"
            elif (not hh) and (not ll):
                step_lbl = "INSIDE"
            else:
                step_lbl = "ROTATIONAL"
        rf_deltas.append(rf_d)
        step_list.append(step_lbl)
        if idx < len(tpo_periods):
            tpo_periods[idx]["otf_step"] = step_lbl
            tpo_periods[idx]["rf_delta"] = rf_d

    otf_direction, otf_streak_periods, otf_streak_span, otf_invalidation_price = _detect_otf_streak(
        period_records, step_list, tol
    )

    # 2. Initiative vs. Responsive vs. Neutral Balance (relative to Yesterday's Value Area)
    p_vah = _sf((prev_summary or {}).get("tpo_vah"), 0.0)
    p_val = _sf((prev_summary or {}).get("tpo_val"), 0.0)
    p_poc = _sf((prev_summary or {}).get("tpo_poc"), 0.0)
    activity_type = "NEUTRAL_BALANCE"
    if p_vah > p_val > 0:
        init_buy = (s_close > p_vah) and (range_ext_dir in ("UP", "BOTH") or va_vs_prev in ("HIGHER", "HIGHER_GAP"))
        init_sell = (s_close < p_val) and (range_ext_dir in ("DOWN", "BOTH") or va_vs_prev in ("LOWER", "LOWER_GAP"))
        if init_buy and not init_sell:
            activity_type = "INITIATIVE_BUYING"
        elif init_sell and not init_buy:
            activity_type = "INITIATIVE_SELLING"
        elif s_low < p_val and s_close >= p_val and (buying_tail or s_close >= p_poc):
            activity_type = "RESPONSIVE_BUYING"
        elif s_high > p_vah and s_close <= p_vah and (selling_tail or s_close <= p_poc):
            activity_type = "RESPONSIVE_SELLING"

    # 3. TPO Count Symmetry (Above vs Below POC) & Session Half-Back Chop
    tpos_above_poc = int(sum(counts[i] for i in range(tpo_poc_idx + 1, len(counts))))
    tpos_below_poc = int(sum(counts[i] for i in range(0, tpo_poc_idx)))
    asym_den = max(1, tpos_above_poc + tpos_below_poc)
    tpo_imbalance_pct = round(((tpos_above_poc - tpos_below_poc) / asym_den) * 100.0, 1)

    hb_crosses = 0
    prev_side = 0
    for _, _, _, _, cl_p, _ in period_records:
        cur_side = 1 if cl_p > session_halfback + tol else (-1 if cl_p < session_halfback - tol else prev_side)
        if prev_side != 0 and cur_side != 0 and cur_side != prev_side:
            hb_crosses += 1
        if cur_side != 0:
            prev_side = cur_side

    max_cnt = max(counts) if counts else 0
    prominent_poc = n_p >= 6 and max_cnt >= max(5, int(round(n_p * 0.55)))

    # 4. Full-session Verdict
    verdict = _score_participant_snapshot(
        n_p=n_p,
        otf_direction=otf_direction,
        otf_streak_periods=otf_streak_periods,
        otf_streak_span=otf_streak_span,
        otf_invalidation_price=otf_invalidation_price,
        rf_total=rf_total,
        open_type=open_type,
        day_type=day_type,
        range_ext_dir=range_ext_dir,
        ib_vs_atr=ib_vs_atr,
        buying_tail=buying_tail,
        selling_tail=selling_tail,
        poor_high=poor_high,
        poor_low=poor_low,
        weak_high=weak_high,
        weak_low=weak_low,
        single_prints_count=len(single_prints),
        intraday_poc_migration=intraday_poc_migration,
        va_vs_prev=va_vs_prev,
        activity_type=activity_type,
        prominent_poc=prominent_poc,
        max_cnt=max_cnt,
        hb_crosses=hb_crosses,
        s_open=s_open,
        s_close=s_close,
        session_halfback=session_halfback,
        sess_vwap_val=sess_vwap_val,
        session_rvol=session_rvol,
    )

    # 5. Session Phase & Elapsed Progress Telemetry
    now_et = dt.datetime.now(ET_TZ)
    if is_live_session:
        elapsed_mins = max(1.0, min(390.0, (now_et.hour * 60 + now_et.minute) - (9 * 60 + 30)))
        session_progress_pct = int(round((elapsed_mins / 390.0) * 100.0))
    else:
        session_progress_pct = 100

    if n_p <= 1:
        session_phase = "OPEN_DRIVE_PHASE"
        session_phase_label = "Opening Auction (Period A)"
    elif n_p == 2:
        session_phase = "IB_FORMATION"
        session_phase_label = "Forming Initial Balance (A–B)"
    elif n_p <= 5:
        session_phase = "POST_IB_DISCOVERY"
        session_phase_label = "Post-IB Range Discovery (C–E)"
    elif n_p <= 9:
        session_phase = "MIDDAY_CONSOLIDATION"
        session_phase_label = "Midday Value Build (F–I)"
    else:
        session_phase = "AFTERNOON_CLOSE"
        session_phase_label = "Afternoon Trend / Close (J–M)"

    # 6. Period-by-Period Progressive Control Timeline (A -> current period)
    control_timeline: List[Dict[str, Any]] = []
    rf_running = 0
    for k in range(n_p):
        rf_running += rf_deltas[k]
        p_meta = tpo_periods[k] if k < len(tpo_periods) else {}
        p_letter = period_records[k][0]
        is_last_k = (k == n_p - 1)
        if is_last_k:
            snap = verdict
        else:
            sub_recs = period_records[:k + 1]
            sub_steps = step_list[:k + 1]
            sub_hi = max(r[2] for r in sub_recs)
            sub_lo = min(r[3] for r in sub_recs)
            sub_cl = float(sub_recs[-1][4])
            sub_hb = (sub_hi + sub_lo) / 2.0
            sub_otf_dir, sub_streak, sub_span, sub_inv = _detect_otf_streak(sub_recs, sub_steps, tol)
            if k >= 2:
                ib_h_k = max(r[2] for r in sub_recs[:2])
                ib_l_k = min(r[3] for r in sub_recs[:2])
                ext_u_k = sub_hi > ib_h_k + step * 0.35
                ext_d_k = sub_lo < ib_l_k - step * 0.35
                sub_ext_dir = "BOTH" if (ext_u_k and ext_d_k) else ("UP" if ext_u_k else ("DOWN" if ext_d_k else "NONE"))
                sub_day_t = "NORMAL_VARIATION" if sub_ext_dir in ("UP", "DOWN") else "BALANCE_DAY"
            else:
                sub_ext_dir = "NONE"
                sub_day_t = "BALANCE_DAY"
            sub_vw = p_meta.get("period_vwap") if p_meta.get("period_vwap") is not None else sess_vwap_val
            snap = _score_participant_snapshot(
                n_p=k + 1,
                otf_direction=sub_otf_dir,
                otf_streak_periods=sub_streak,
                otf_streak_span=sub_span,
                otf_invalidation_price=sub_inv,
                rf_total=rf_running,
                open_type=open_type,
                day_type=sub_day_t,
                range_ext_dir=sub_ext_dir,
                ib_vs_atr=ib_vs_atr,
                buying_tail=False,
                selling_tail=False,
                poor_high=False,
                poor_low=False,
                weak_high=False,
                weak_low=False,
                single_prints_count=0,
                intraday_poc_migration="FLAT",
                va_vs_prev=va_vs_prev,
                activity_type=activity_type,
                prominent_poc=False,
                max_cnt=0,
                hb_crosses=0,
                s_open=s_open,
                s_close=sub_cl,
                session_halfback=sub_hb,
                sess_vwap_val=sub_vw,
                session_rvol=session_rvol,
            )

        control_timeline.append({
            "letter": p_letter,
            "time_label": p_meta.get("time_label") or "",
            "otf_step": step_list[k],
            "rf_delta": rf_deltas[k],
            "rf_cum": rf_running,
            "close": round(float(period_records[k][4]), 2),
            "control_state": snap["control_state"],
            "control_short": snap["control_short"],
            "confidence": snap["otf_confidence"],
            "is_developing": bool(is_live_session and is_last_k),
        })

    # Derive crisp control-shift narrative across elapsed periods
    control_state = verdict["control_state"]
    control_short = verdict["control_short"]
    control_label = verdict["control_label"]
    developing_letter = period_records[-1][0] if period_records else "A"
    if len(control_timeline) >= 2 and control_timeline[-2]["control_state"] != control_state:
        prev_c = control_timeline[-2]
        control_shift_summary = (
            f"Control hand-off in Period {developing_letter}: "
            f"{prev_c['control_short']} ({prev_c['letter']}) → {control_label} ({verdict['otf_confidence']}%)"
        )
    elif control_state in ("OTF_BUYERS", "OTF_SELLERS") and otf_streak_periods >= 2:
        control_shift_summary = (
            f"{control_label} sustained across {otf_streak_periods} periods ({otf_streak_span}, RF {rf_total:+d})"
        )
    elif len(control_timeline) >= 2 and control_timeline[0]["control_state"] != control_state:
        control_shift_summary = (
            f"Shifted since Open (Period A: {control_timeline[0]['control_short']}) → "
            f"{control_label} by Period {developing_letter}"
        )
    elif is_live_session:
        control_shift_summary = (
            f"{session_phase_label}: {control_label} leading — auto-updating every 20s as live volume & periods evolve"
        )
    else:
        control_shift_summary = f"Session closed under {control_label} control (RF {rf_total:+d})"

    return {
        "control_state": control_state,
        "control_short": control_short,
        "control_label": control_label,
        "otf_confidence": verdict["otf_confidence"],
        "otf_buy_pct": verdict["otf_buy_pct"],
        "day_trader_pct": verdict["day_trader_pct"],
        "otf_sell_pct": verdict["otf_sell_pct"],
        "otf_direction": otf_direction,
        "otf_streak_periods": int(otf_streak_periods),
        "otf_streak_span": otf_streak_span,
        "otf_invalidation_price": otf_invalidation_price,
        "rotation_factor": int(rf_total),
        "activity_type": activity_type,
        "tpos_above_poc": tpos_above_poc,
        "tpos_below_poc": tpos_below_poc,
        "tpo_imbalance_pct": tpo_imbalance_pct,
        "halfback_crosses": int(hb_crosses),
        "session_rvol": round(float(session_rvol), 2) if session_rvol is not None else None,
        "drivers": verdict["drivers"],
        "playbook_hint": verdict["playbook_hint"],
        "is_live_session": bool(is_live_session),
        "session_phase": session_phase,
        "session_phase_label": session_phase_label,
        "session_progress_pct": int(session_progress_pct),
        "developing_period": developing_letter,
        "updated_at_et": now_et.strftime("%H:%M:%S ET"),
        "control_timeline": control_timeline,
        "control_shift_summary": control_shift_summary,
    }


def _build_session_tpo_profile(
    sess_df: pd.DataFrame,
    prev_summary: Optional[Dict[str, Any]],
    daily_atr20: float,
    target_rows: int = 28,
    sub_bars_df: Optional[pd.DataFrame] = None,
    sub_bar_source: str = "OHLC_EST",
    weekly_levels: Optional[Dict[str, Any]] = None,
    avwap_intraday: Optional[Dict[str, Any]] = None,
    max_pain_level: Optional[float] = None,
    call_wall_level: Optional[float] = None,
    put_wall_level: Optional[float] = None,
    tick_mult: float = 1.0,
    options_walls: Optional[Dict[str, Any]] = None,
    avg_daily_vol: float = 0.0,
    is_live_session: bool = False,
) -> Optional[Dict[str, Any]]:
    """Constructs true A-M 30-minute TPO Market Profile for a single RTH session."""
    if sess_df is None or sess_df.empty:
        return None

    sess_df = sess_df.sort_index()
    s_low = float(sess_df["Low"].min())
    s_high = float(sess_df["High"].max())
    s_open = float(sess_df["Open"].iloc[0])
    s_close = float(sess_df["Close"].iloc[-1])
    if s_high <= s_low + 1e-6:
        return None

    step, tick_basis = _compute_adaptive_tpo_step(
        price=s_close,
        daily_atr20=daily_atr20,
        span=(s_high - s_low),
        mode="SESSION",
        tick_mult=tick_mult,
    )
    prices = _build_clean_price_grid(s_low, s_high, step)
    n_rows = len(prices)

    letter_sets: List[List[str]] = [[] for _ in range(n_rows)]
    ib_bars: List[pd.Series] = []
    period_records: List[Tuple[str, float, float, float, float, float]] = []

    for ts, row in sess_df.iterrows():
        mins = ts.hour * 60 + ts.minute
        idx_30 = (mins - (9 * 60 + 30)) // 30
        if idx_30 < 0 or idx_30 >= len(TPO_LETTERS):
            continue
        letter = TPO_LETTERS[idx_30]
        lo = float(row["Low"])
        hi = float(row["High"])
        op = float(row["Open"])
        cl = float(row["Close"])
        vo = _sf(row["Volume"], 0.0)
        period_records.append((letter, op, hi, lo, cl, vo))
        if idx_30 in (0, 1):
            ib_bars.append(row)

        for r_i, p_lvl in enumerate(prices):
            if (lo - step * 0.501) <= p_lvl <= (hi + step * 0.501):
                if letter not in letter_sets[r_i]:
                    letter_sets[r_i].append(letter)

    counts = [len(ls) for ls in letter_sets]
    total_tpos = sum(counts)
    if total_tpos == 0:
        return None

    # TPO POC (closest to range midpoint on ties)
    mid_idx = n_rows / 2.0
    max_cnt = max(counts)
    poc_candidates = [i for i, c in enumerate(counts) if c == max_cnt]
    tpo_poc_idx = min(poc_candidates, key=lambda i: abs(i - mid_idx))
    tpo_poc = prices[tpo_poc_idx]

    # 70% TPO Value Area
    target_tpos = total_tpos * 0.70
    acc_tpos = counts[tpo_poc_idx]
    lo_i = tpo_poc_idx
    hi_i = tpo_poc_idx
    while acc_tpos < target_tpos and (lo_i > 0 or hi_i < n_rows - 1):
        c_lo = counts[lo_i - 1] if lo_i > 0 else -1
        c_hi = counts[hi_i + 1] if hi_i < n_rows - 1 else -1
        if c_hi >= c_lo:
            hi_i += 1
            acc_tpos += max(0, c_hi)
        else:
            lo_i -= 1
            acc_tpos += max(0, c_lo)

    tpo_val = prices[lo_i]
    tpo_vah = prices[hi_i]

    # Volume POC on the same 30m bars (or sub-bars when only 1 30m bar has printed so far, e.g. Period A)
    vol_prof = compute_volume_profile(sess_df, bins=min(32, n_rows), va_pct=0.70, include_bins=False)
    if vol_prof is None and sub_bars_df is not None and len(sub_bars_df) >= 2:
        vol_prof = compute_volume_profile(sub_bars_df, bins=min(32, n_rows), va_pct=0.70, include_bins=False)
    vol_poc = vol_prof["poc"] if vol_prof else tpo_poc
    tpo_vol_div_pct = ((vol_poc - tpo_poc) / max(0.01, tpo_poc)) * 100.0

    # Initial Balance (periods A + B)
    if ib_bars:
        ib_high = round(max(float(b["High"]) for b in ib_bars), 2)
        ib_low = round(min(float(b["Low"]) for b in ib_bars), 2)
    else:
        ib_high = round(float(sess_df["High"].iloc[:min(2, len(sess_df))].max()), 2)
        ib_low = round(float(sess_df["Low"].iloc[:min(2, len(sess_df))].min()), 2)

    ib_width = max(0.01, ib_high - ib_low)
    ib_width_pct = (ib_width / max(0.01, ib_low)) * 100.0
    ib_vs_atr = (ib_width / max(0.01, daily_atr20)) if daily_atr20 > 0 else 1.0

    ext_up = s_high > ib_high + step * 0.35
    ext_dn = s_low < ib_low - step * 0.35
    if ext_up and ext_dn:
        range_ext_dir = "BOTH"
    elif ext_up:
        range_ext_dir = "UP"
    elif ext_dn:
        range_ext_dir = "DOWN"
    else:
        range_ext_dir = "NONE"

    # Tails, Poor High / Low, Single Prints
    active_rows = [i for i, c in enumerate(counts) if c > 0]
    bot_i = active_rows[0] if active_rows else 0
    top_i = active_rows[-1] if active_rows else n_rows - 1

    # Buying tail: >= 2 consecutive single-TPO rows from bottom (requires >= 2 TPO periods; 1-period A is never a tail)
    buy_tail_rows: List[int] = []
    if len(period_records) >= 2:
        for i in range(bot_i, top_i):
            if counts[i] == 1 and letter_sets[i] != ["M"]:
                buy_tail_rows.append(i)
            else:
                break
    buying_tail = len(buy_tail_rows) >= 2

    sell_tail_rows: List[int] = []
    if len(period_records) >= 2:
        for i in range(top_i, bot_i, -1):
            if counts[i] == 1 and letter_sets[i] != ["M"]:
                sell_tail_rows.append(i)
            else:
                break
    selling_tail = len(sell_tail_rows) >= 2

    poor_high = counts[top_i] >= 2
    poor_low = counts[bot_i] >= 2

    # Single Prints: interior corridors of count == 1 separating >= 2 TPO bulges
    single_print_indices: set = set()
    single_prints: List[Dict[str, Any]] = []
    in_run: List[int] = []
    tail_set = set(buy_tail_rows if buying_tail else []) | set(sell_tail_rows if selling_tail else [])
    for i in range(bot_i + 1, top_i):
        if counts[i] == 1 and i not in tail_set:
            in_run.append(i)
        else:
            if in_run:
                has_below = any(counts[k] >= 2 for k in range(bot_i, in_run[0]))
                has_above = any(counts[k] >= 2 for k in range(in_run[-1] + 1, top_i + 1))
                if has_below and has_above:
                    sp_letters = "".join(sorted(set(ch for k in in_run for ch in letter_sets[k])))
                    for k in in_run:
                        single_print_indices.add(k)
                    single_prints.append({
                        "low": prices[in_run[0]],
                        "high": prices[in_run[-1]],
                        "direction": "UP" if s_close >= s_open else "DOWN",
                        "letters": sp_letters,
                        "row_count": len(in_run),
                    })
                in_run = []
    if in_run:
        has_below = any(counts[k] >= 2 for k in range(bot_i, in_run[0]))
        has_above = any(counts[k] >= 2 for k in range(in_run[-1] + 1, top_i + 1))
        if has_below and has_above:
            sp_letters = "".join(sorted(set(ch for k in in_run for ch in letter_sets[k])))
            for k in in_run:
                single_print_indices.add(k)
            single_prints.append({
                "low": prices[in_run[0]],
                "high": prices[in_run[-1]],
                "direction": "UP" if s_close >= s_open else "DOWN",
                "letters": sp_letters,
                "row_count": len(in_run),
            })

    # Open Type Classification (Full Dalton / Steidlmayer Opening Types)
    a_rec = period_records[0] if period_records else None
    b_rec = period_records[1] if len(period_records) > 1 else None
    prev_val = _sf((prev_summary or {}).get("tpo_val"), 0.0)
    prev_vah = _sf((prev_summary or {}).get("tpo_vah"), 0.0)
    prev_high = _sf((prev_summary or {}).get("high"), 0.0)
    prev_low = _sf((prev_summary or {}).get("low"), 0.0)
    prev_poc = _sf((prev_summary or {}).get("tpo_poc"), 0.0)
    in_prev_va = bool(prev_val > 0 and prev_val <= s_open <= prev_vah)

    if prev_high > 0 and s_open > prev_high:
        open_location = "ABOVE_PREV_RANGE"
        loc_desc = f"above prior range high (${prev_high:.2f})"
    elif prev_low > 0 and s_open < prev_low:
        open_location = "BELOW_PREV_RANGE"
        loc_desc = f"below prior range low (${prev_low:.2f})"
    elif prev_vah > 0 and s_open > prev_vah:
        open_location = "ABOVE_PREV_VA"
        loc_desc = f"above prior VAH (${prev_vah:.2f})"
    elif prev_val > 0 and s_open < prev_val:
        open_location = "BELOW_PREV_VA"
        loc_desc = f"below prior VAL (${prev_val:.2f})"
    elif in_prev_va:
        open_location = "INSIDE_PREV_VA"
        loc_desc = f"inside prior Value Area (${prev_val:.2f}–${prev_vah:.2f})"
    else:
        open_location = "NEUTRAL"
        loc_desc = "with no prior VA baseline"

    open_type = "OPEN_AUCTION_IN_VA" if in_prev_va else "OPEN_AUCTION_OUT_VA"
    open_dir = "NEUTRAL"
    open_conv = "LOW" if in_prev_va else "EVENT"
    open_label = "Open-Auction In-VA" if in_prev_va else "Open-Auction Out-of-VA"
    open_short = "OA-In" if in_prev_va else "OA-Out"
    open_a_lo = round(a_rec[3], 2) if a_rec else round(s_open, 2)
    open_a_hi = round(a_rec[2], 2) if a_rec else round(s_open, 2)
    open_reason = f"Opened ${s_open:.2f} {loc_desc}; early A/B periods auctioned two-sided without decisive rejection or drive."
    open_playbook = (
        "Expect rotational balance inside prior VA — fade extremes toward POC until a clean range break develops."
        if in_prev_va
        else "Two-sided probe outside prior value — watch for acceptance (trend away) vs 80% rule re-entry back inside prior VA."
    )

    if not in_prev_va and prev_vah > 0 and prev_val > 0:
        if s_open > prev_vah and s_close >= s_open:
            open_dir = "BULLISH"
        elif s_open < prev_val and s_close <= s_open:
            open_dir = "BEARISH"

    if a_rec:
        _, a_op, a_hi, a_lo, a_cl, _ = a_rec
        a_sp = max(1e-6, a_hi - a_lo)
        a_clv = (a_cl - a_lo) / a_sp
        a_lower_tail = (a_op - a_lo) / a_sp
        a_upper_tail = (a_hi - a_op) / a_sp
        b_op = b_hi = b_lo = b_cl = None
        if b_rec:
            _, b_op, b_hi, b_lo, b_cl, _ = b_rec

        bull_od = (
            a_cl > a_op
            and a_lower_tail <= 0.18
            and a_clv >= 0.72
            and (b_rec is None or b_lo >= a_op - 0.15 * a_sp)
        )
        bear_od = (
            a_cl < a_op
            and a_upper_tail <= 0.18
            and a_clv <= 0.28
            and (b_rec is None or b_hi <= a_op + 0.15 * a_sp)
        )
        bear_orr = bool(
            b_rec is not None
            and (
                (a_cl > a_op and b_cl < a_op)
                or ((a_hi - a_op) > 0.35 * a_sp and b_cl < a_lo)
            )
        )
        bull_orr = bool(
            b_rec is not None
            and (
                (a_cl < a_op and b_cl > a_op)
                or ((a_op - a_lo) > 0.35 * a_sp and b_cl > a_hi)
            )
        )
        bull_otd = bool(
            (
                a_lower_tail >= 0.18
                and a_clv >= 0.65
                and (b_rec is None or (b_cl >= a_op and b_lo >= a_lo - 0.05 * a_sp))
            )
            or (b_rec is not None and a_hi > s_open and b_cl > a_hi and b_lo >= a_lo)
        )
        bear_otd = bool(
            (
                a_upper_tail >= 0.18
                and a_clv <= 0.35
                and (b_rec is None or (b_cl <= a_op and b_hi <= a_hi + 0.05 * a_sp))
            )
            or (b_rec is not None and a_lo < s_open and b_cl < a_lo and b_hi <= a_hi)
        )

        if bull_od:
            open_type = "OPEN_DRIVE"
            open_dir = "BULLISH"
            open_conv = "HIGHEST"
            open_label = "Open-Drive ↑"
            open_short = "OD ↑"
            open_reason = (
                f"Opened ${s_open:.2f} {loc_desc} and drove immediately higher off the A-period low "
                f"(${a_lo:.2f}→${a_cl:.2f}, CLV {a_clv * 100:.0f}%)."
            )
            open_playbook = "Highest bullish conviction — aggressive buyers in control from the bell. Look to buy shallow pullbacks above A-period midpoint/VWAP; avoid fading early."
        elif bear_od:
            open_type = "OPEN_DRIVE"
            open_dir = "BEARISH"
            open_conv = "HIGHEST"
            open_label = "Open-Drive ↓"
            open_short = "OD ↓"
            open_reason = (
                f"Opened ${s_open:.2f} {loc_desc} and drove immediately lower off the A-period high "
                f"(${a_hi:.2f}→${a_cl:.2f}, CLV {a_clv * 100:.0f}%)."
            )
            open_playbook = "Highest bearish conviction — aggressive sellers dominating from the open. Respect downside momentum; sell weak retests under A-period midpoint/VWAP."
        elif bear_orr:
            open_type = "OPEN_REJECTION_REVERSE"
            open_dir = "BEARISH"
            open_conv = "MODERATE"
            open_label = "Open-Rejection-Reverse ↓"
            open_short = "ORR ↓"
            open_reason = (
                f"Opened ${s_open:.2f} {loc_desc}, pushed up to ${a_hi:.2f} in A-period, then B-period "
                f"rejected and reversed below the open (${b_cl:.2f} < ${a_op:.2f})."
            )
            open_playbook = "Failed upside probe at the bell — sellers absorbed buyers. Favor shorts/trims below opening price with stop above A-period high."
        elif bull_orr:
            open_type = "OPEN_REJECTION_REVERSE"
            open_dir = "BULLISH"
            open_conv = "MODERATE"
            open_label = "Open-Rejection-Reverse ↑"
            open_short = "ORR ↑"
            open_reason = (
                f"Opened ${s_open:.2f} {loc_desc}, probed down to ${a_lo:.2f} in A-period, then B-period "
                f"rejected lows and reversed above the open (${b_cl:.2f} > ${a_op:.2f})."
            )
            open_playbook = "Failed downside probe (sweep & reclaim) — buyers stepped in forcefully. Favor longs above opening price targeting POC/VAH with stop under A-period low."
        elif bull_otd:
            open_type = "OPEN_TEST_DRIVE"
            open_dir = "BULLISH"
            open_conv = "HIGH"
            open_label = "Open-Test-Drive ↑"
            open_short = "OTD ↑"
            open_reason = (
                f"Opened ${s_open:.2f} {loc_desc}, tested lower to ${a_lo:.2f} (wick {a_lower_tail * 100:.0f}%), "
                f"found strong demand, and drove upward (CLV {a_clv * 100:.0f}%)."
            )
            open_playbook = "Second-highest bullish conviction — tested support held cleanly before driving higher. Buy pullbacks above the open/A-low toward IB extensions."
        elif bear_otd:
            open_type = "OPEN_TEST_DRIVE"
            open_dir = "BEARISH"
            open_conv = "HIGH"
            open_label = "Open-Test-Drive ↓"
            open_short = "OTD ↓"
            open_reason = (
                f"Opened ${s_open:.2f} {loc_desc}, tested higher to ${a_hi:.2f} (wick {a_upper_tail * 100:.0f}%), "
                f"hit responsive supply, and drove lower (CLV {a_clv * 100:.0f}%)."
            )
            open_playbook = "Second-highest bearish conviction — tested resistance rejected before driving down. Sell retests below the open/A-high toward lower IB extensions."

    open_type_detail = {
        "code": open_type,
        "label": open_label,
        "short": open_short,
        "direction": open_dir,
        "conviction": open_conv,
        "open_location": open_location,
        "open_price": round(s_open, 2),
        "a_low": open_a_lo,
        "a_high": open_a_hi,
        "prev_poc": round(prev_poc, 2) if prev_poc > 0 else None,
        "reason": open_reason,
        "playbook": open_playbook,
    }

    # Day Type Classification
    total_range = s_high - s_low
    ext_ratio = total_range / ib_width
    if len(single_prints) >= 1 and ext_ratio >= 1.75:
        day_type = "DOUBLE_DISTRIBUTION" if any(counts[k] >= 3 for k in range(bot_i, top_i)) else "TREND_DAY"
    elif ext_ratio >= 2.0 and (buying_tail or selling_tail):
        day_type = "TREND_DAY"
    elif range_ext_dir == "BOTH" and (s_close >= s_high - total_range * 0.25 or s_close <= s_low + total_range * 0.25):
        day_type = "NEUTRAL_EXTREME"
    elif ext_ratio >= 1.25:
        day_type = "NORMAL_VARIATION"
    else:
        day_type = "BALANCE_DAY"

    # 80% Rule check (open outside prior VA, >= 2 consecutive 30m closes/periods inside prior VA)
    eighty_pct_rule = "NONE"
    if prev_val > 0 and prev_vah > prev_val:
        opened_above = s_open > prev_vah
        opened_below = s_open < prev_val
        if opened_above or opened_below:
            consec_in_va = 0
            max_consec_in_va = 0
            for _, _, _, _, cl_p, _ in period_records[1:]:
                if prev_val <= cl_p <= prev_vah:
                    consec_in_va += 1
                    max_consec_in_va = max(max_consec_in_va, consec_in_va)
                else:
                    consec_in_va = 0
            if max_consec_in_va >= 2:
                eighty_pct_rule = "ACTIVE_SHORT" if opened_above else "ACTIVE_LONG"

    # Intraday POC migration using elapsed 30m bars OR 1m/5m sub-bars during early RTH (< 11:00 ET)
    intraday_poc_migration = "FLAT"
    if len(sess_df) >= 4:
        mid_bar = len(sess_df) // 2
        early_vp = compute_volume_profile(sess_df.iloc[:mid_bar], bins=16, va_pct=0.70, include_bins=False)
        late_vp = compute_volume_profile(sess_df.iloc[mid_bar:], bins=16, va_pct=0.70, include_bins=False)
        if early_vp and late_vp and early_vp["poc"] > 0:
            if late_vp["poc"] > early_vp["poc"] * 1.001:
                intraday_poc_migration = "MIGRATING_UP"
            elif late_vp["poc"] < early_vp["poc"] * 0.999:
                intraday_poc_migration = "MIGRATING_DOWN"
    elif sub_bars_df is not None and len(sub_bars_df) >= 6:
        mid_sb = len(sub_bars_df) // 2
        early_vp = compute_volume_profile(sub_bars_df.iloc[:mid_sb], bins=16, va_pct=0.70, include_bins=False)
        late_vp = compute_volume_profile(sub_bars_df.iloc[mid_sb:], bins=16, va_pct=0.70, include_bins=False)
        if early_vp and late_vp and early_vp["poc"] > 0:
            if late_vp["poc"] > early_vp["poc"] * 1.001:
                intraday_poc_migration = "MIGRATING_UP"
            elif late_vp["poc"] < early_vp["poc"] * 0.999:
                intraday_poc_migration = "MIGRATING_DOWN"

    # Build per-row total session volume from sub-bars when available for Finished/Unfinished auction taper checks
    has_sub_bars = sub_bars_df is not None and not sub_bars_df.empty
    sess_row_vols: List[float] = [0.0] * n_rows
    period_bucket_vols: Dict[int, List[float]] = {}
    if has_sub_bars:
        for sb_ts, sb_row in sub_bars_df.iterrows():
            sb_mins = sb_ts.hour * 60 + sb_ts.minute
            sb_idx30 = (sb_mins - (9 * 60 + 30)) // 30
            if sb_idx30 < 0 or sb_idx30 >= len(TPO_LETTERS):
                continue
            sb_lo = float(sb_row["Low"])
            sb_hi = float(sb_row["High"])
            sb_cl = float(sb_row["Close"])
            sb_vo = max(0.0, _sf(sb_row.get("Volume"), 0.0))
            if sb_vo <= 0:
                continue
            hit_rows = [r_i for r_i, p_lvl in enumerate(prices) if (sb_lo - step * 0.501) <= p_lvl <= (sb_hi + step * 0.501)]
            if not hit_rows:
                hit_rows = [min(range(n_rows), key=lambda r_i: abs(prices[r_i] - sb_cl))]
            share = sb_vo / max(1, len(hit_rows))
            p_vols = period_bucket_vols.setdefault(sb_idx30, [0.0] * n_rows)
            for r_i in hit_rows:
                sess_row_vols[r_i] += share
                p_vols[r_i] += share

    # Session Half-Back (50% retracement of full RTH range)
    session_halfback = round((s_high + s_low) / 2.0, 2)
    hb_asc_idx = min(range(n_rows), key=lambda i: abs(prices[i] - session_halfback))
    session_halfback_row_idx = (n_rows - 1) - hb_asc_idx

    # Per-TPO Period Telemetry (Per-TPO POC + Per-TPO Half-Back + Period VWAP + Descending Row Indices)
    period_vwaps_map = (avwap_intraday or {}).get("period_vwaps") or {}
    period_wtd_vwaps_map = (avwap_intraday or {}).get("period_wtd_vwaps") or {}
    sv_30m_arr = _calc_avwap_series(sess_df)
    sv_30m_by_letter: Dict[str, float] = {}
    for sv_i, (sv_ts, _) in enumerate(sess_df.iterrows()):
        sv_m = sv_ts.hour * 60 + sv_ts.minute
        sv_idx = (sv_m - (9 * 60 + 30)) // 30
        if 0 <= sv_idx < len(TPO_LETTERS) and sv_i < len(sv_30m_arr) and math.isfinite(float(sv_30m_arr[sv_i])):
            sv_30m_by_letter[TPO_LETTERS[sv_idx]] = round(float(sv_30m_arr[sv_i]), 2)
    sess_vwap_fallback = round(float(sv_30m_arr[-1]), 2) if (len(sv_30m_arr) > 0 and math.isfinite(float(sv_30m_arr[-1]))) else None

    tpo_periods: List[Dict[str, Any]] = []
    for p_letter, p_op, p_hi, p_lo, p_cl, p_vo in period_records:
        idx_30 = TPO_LETTERS.index(p_letter)
        mins_s = 9 * 60 + 30 + idx_30 * 30
        time_label = f"{mins_s // 60:02d}:{mins_s % 60:02d}"
        period_hb = round((p_hi + p_lo) / 2.0, 2)
        p_hb_asc = min(range(n_rows), key=lambda i: abs(prices[i] - period_hb))

        covered_asc = [r_i for r_i, p_lvl in enumerate(prices) if (p_lo - step * 0.501) <= p_lvl <= (p_hi + step * 0.501)]
        if not covered_asc:
            covered_asc = [min(range(n_rows), key=lambda i: abs(prices[i] - p_cl))]

        p_vols = period_bucket_vols.get(idx_30)
        if p_vols and any(p_vols[r_i] > 0 for r_i in covered_asc):
            p_poc_asc = max(covered_asc, key=lambda r_i: (p_vols[r_i], -abs(prices[r_i] - period_hb)))
            p_poc_src = sub_bar_source
        else:
            typ_px = (p_hi + p_lo + 2.0 * p_cl) / 4.0
            p_poc_asc = min(covered_asc, key=lambda r_i: abs(prices[r_i] - typ_px))
            p_poc_src = "OHLC_EST"

        p_vw = period_vwaps_map.get(p_letter)
        if p_vw is None:
            p_vw = sv_30m_by_letter.get(p_letter)
        p_wtd_vw = period_wtd_vwaps_map.get(p_letter)
        p_vw_asc = min(range(n_rows), key=lambda i: abs(prices[i] - float(p_vw))) if p_vw is not None else None

        desc_indices = sorted((n_rows - 1) - r_i for r_i in covered_asc)
        tpo_periods.append({
            "letter": p_letter,
            "time_label": time_label,
            "open": round(p_op, 2),
            "high": round(p_hi, 2),
            "low": round(p_lo, 2),
            "close": round(p_cl, 2),
            "volume": int(round(p_vo)),
            "poc": round(prices[p_poc_asc], 2),
            "poc_row_idx": int((n_rows - 1) - p_poc_asc),
            "poc_source": p_poc_src,
            "half_back": period_hb,
            "hb_row_idx": int((n_rows - 1) - p_hb_asc),
            "period_vwap": round(float(p_vw), 2) if p_vw is not None else None,
            "period_wtd_vwap": round(float(p_wtd_vw), 2) if p_wtd_vw is not None else None,
            "vwap_row_idx": int((n_rows - 1) - p_vw_asc) if p_vw_asc is not None else None,
            "row_indices": desc_indices,
            "is_ib": bool(p_letter in ("A", "B")),
        })

    # Weak High / Weak Low (stops mechanically at prior structural reference without tail excess)
    wk_levels = weekly_levels or {}
    wk_hi = wk_levels.get("week_high")
    wk_lo = wk_levels.get("week_low")
    prev_wk_hi = wk_levels.get("prev_week_high")
    prev_wk_lo = wk_levels.get("prev_week_low")
    prior_wk_days_hi = wk_levels.get("prior_week_days_high")
    prior_wk_days_lo = wk_levels.get("prior_week_days_low")

    ref_candidates: List[Tuple[str, float]] = []
    if prev_summary:
        for lbl_k, key_k in [
            ("PDH", "high"),
            ("PDL", "low"),
            ("pVAH", "tpo_vah"),
            ("pVAL", "tpo_val"),
            ("pPOC", "tpo_poc"),
        ]:
            rv = _sf(prev_summary.get(key_k), 0.0)
            if rv > 0:
                ref_candidates.append((lbl_k, rv))
    for lbl_k, rv in [
        ("Prev Wk Hi", prev_wk_hi),
        ("Prev Wk Lo", prev_wk_lo),
        ("Wk Hi", prior_wk_days_hi),
        ("Wk Lo", prior_wk_days_lo),
    ]:
        if rv is not None and _sf(rv, 0.0) > 0:
            ref_candidates.append((lbl_k, _sf(rv)))

    weak_tol = max(step * 1.15, s_high * 0.0015)
    weak_high = False
    weak_high_ref: Optional[str] = None
    if not selling_tail:
        for ref_lbl, ref_val in ref_candidates:
            if abs(s_high - ref_val) <= weak_tol:
                weak_high = True
                weak_high_ref = f"{ref_lbl} ${ref_val:.2f}"
                break

    weak_low = False
    weak_low_ref: Optional[str] = None
    if not buying_tail:
        for ref_lbl, ref_val in ref_candidates:
            if abs(s_low - ref_val) <= weak_tol:
                weak_low = True
                weak_low_ref = f"{ref_lbl} ${ref_val:.2f}"
                break

    # Finished vs Unfinished Auction Status (High & Low)
    nonzero_row_vols = [v for v in sess_row_vols if v > 0]
    mean_row_vol = (sum(nonzero_row_vols) / len(nonzero_row_vols)) if nonzero_row_vols else 0.0
    top_vol_ratio = (sess_row_vols[top_i] / mean_row_vol) if mean_row_vol > 0 else None
    bot_vol_ratio = (sess_row_vols[bot_i] / mean_row_vol) if mean_row_vol > 0 else None

    last_letter = period_records[-1][0] if period_records else ""
    high_cutoff_last = bool(last_letter and letter_sets[top_i] == [last_letter] and not selling_tail)
    low_cutoff_last = bool(last_letter and letter_sets[bot_i] == [last_letter] and not buying_tail)

    if poor_high:
        high_auction_status = "UNFINISHED"
        high_auction_reason = f"Poor High ({counts[top_i]} TPOs at high, no selling tail)"
    elif weak_high:
        high_auction_status = "UNFINISHED"
        high_auction_reason = f"Weak High at {weak_high_ref} (no selling excess)"
    elif high_cutoff_last:
        high_auction_status = "UNFINISHED"
        high_auction_reason = f"Session Cutoff at High (Period {last_letter}, no rejection)"
    elif not selling_tail and top_vol_ratio is not None and top_vol_ratio >= 0.70:
        high_auction_status = "UNFINISHED"
        high_auction_reason = f"Two-Way Volume at High ({top_vol_ratio:.2f}x avg, unfinished)"
    elif not selling_tail and (s_high - s_close) <= step * 1.25:
        high_auction_status = "UNFINISHED"
        high_auction_reason = "No Selling Tail (closed near session high)"
    else:
        high_auction_status = "FINISHED"
        high_auction_reason = (
            f"Selling Tail Excess ({len(sell_tail_rows)} rows)"
            if selling_tail
            else "Clean Rejection / Tapered Volume at High"
        )

    if poor_low:
        low_auction_status = "UNFINISHED"
        low_auction_reason = f"Poor Low ({counts[bot_i]} TPOs at low, no buying tail)"
    elif weak_low:
        low_auction_status = "UNFINISHED"
        low_auction_reason = f"Weak Low at {weak_low_ref} (no buying excess)"
    elif low_cutoff_last:
        low_auction_status = "UNFINISHED"
        low_auction_reason = f"Session Cutoff at Low (Period {last_letter}, no rejection)"
    elif not buying_tail and bot_vol_ratio is not None and bot_vol_ratio >= 0.70:
        low_auction_status = "UNFINISHED"
        low_auction_reason = f"Two-Way Volume at Low ({bot_vol_ratio:.2f}x avg, unfinished)"
    elif not buying_tail and (s_close - s_low) <= step * 1.25:
        low_auction_status = "UNFINISHED"
        low_auction_reason = "No Buying Tail (closed near session low)"
    else:
        low_auction_status = "FINISHED"
        low_auction_reason = (
            f"Buying Tail Excess ({len(buy_tail_rows)} rows)"
            if buying_tail
            else "Clean Rejection / Tapered Volume at Low"
        )

    # ── Structural Market Profile Anomalies Locator ──────────────────────────
    anomalies: List[Dict[str, Any]] = []
    tpo_anom_asc: set = set()
    ledge_asc_map: Dict[int, str] = {}

    def _side_of(px: float) -> str:
        if abs(px - s_close) <= step * 0.65:
            return "AT"
        return "ABOVE" if px > s_close else "BELOW"

    # 1. Mid-Profile Pinch / Thin Indent (2-3 TPOs flanked closely by thicker >=4 TPO bulges)
    for i in range(bot_i + 1, top_i):
        if i in single_print_indices or i in tail_set:
            continue
        if 2 <= counts[i] <= 3:
            hi_below = max(counts[max(bot_i, i - 2):i], default=0)
            hi_above = max(counts[i + 1:min(top_i + 1, i + 3)], default=0)
            if hi_below >= counts[i] + 2 and hi_above >= counts[i] + 2 and max(hi_below, hi_above) >= 4:
                tpo_anom_asc.add(i)
                px_v = round(prices[i], 2)
                p_lets = "".join(letter_sets[i])
                anomalies.append({
                    "type": "TPO_ANOMALY",
                    "badge": "⚡ TPO PINCH",
                    "label": f"Thin Anomaly ({counts[i]} TPOs)",
                    "price": px_v,
                    "row_idx": int((n_rows - 1) - i),
                    "severity": "HIGH",
                    "side": _side_of(px_v),
                    "evidence_tag": f"{counts[i]} TPOs ({p_lets}) vs {hi_below}/{hi_above} neighbors",
                    "why_anomaly": (
                        f"A balanced bell curve tapers smoothly, but ${px_v:.2f} pinched abruptly to just "
                        f"{counts[i]} TPOs ({p_lets}) wedged between wider {hi_below}-TPO and {hi_above}-TPO bulges — "
                        f"showing hurried auctioning with incomplete two-way trade."
                    ),
                    "auction_implication": "High odds of a rotational revisit through this thin seam to repair missing time/volume acceptance.",
                    "detail": f"Only {counts[i]} TPOs separating thick {hi_below}/{hi_above}-TPO distributions at ${px_v:.2f} — hurried auction often fills on revisit.",
                })

    # 2. Mechanical Flat Ledges (>=3 TPO cliff between adjacent levels on >=4 TPO wall, top 2 strongest)
    ledge_cands: List[Tuple[int, int, str, int, int]] = []
    for i in range(bot_i, top_i):
        diff = abs(counts[i] - counts[i + 1])
        wider = max(counts[i], counts[i + 1])
        if diff >= 3 and wider >= 4:
            if counts[i] > counts[i + 1]:
                ledge_cands.append((diff * wider, i, "LEDGE_TOP", counts[i], counts[i + 1]))
            else:
                ledge_cands.append((diff * wider, i + 1, "LEDGE_BOTTOM", counts[i + 1], counts[i]))
    ledge_cands.sort(reverse=True)
    for _, l_asc, l_dir, c_wide, c_thin in ledge_cands[:2]:
        if l_asc not in ledge_asc_map:
            ledge_asc_map[l_asc] = l_dir
            px_v = round(prices[l_asc], 2)
            l_lets = "".join(letter_sets[l_asc])
            diff_cnt = c_wide - c_thin
            edge_name = "ceiling" if l_dir == "LEDGE_TOP" else "floor"
            side_word = "above" if l_dir == "LEDGE_TOP" else "below"
            anomalies.append({
                "type": "LEDGE_ANOMALY",
                "badge": "▬ LEDGE",
                "label": f"Flat {'Ceiling' if l_dir == 'LEDGE_TOP' else 'Floor'} Ledge ({c_wide}->{c_thin})",
                "price": px_v,
                "row_idx": int((n_rows - 1) - l_asc),
                "severity": "MEDIUM",
                "side": _side_of(px_v),
                "evidence_tag": f"{c_wide}→{c_thin} TPO cliff ({diff_cnt}-TPO drop)",
                "why_anomaly": (
                    f"Instead of tapering naturally, {c_wide} TPO periods ({l_lets}) terminated flatly at ${px_v:.2f} "
                    f"with an abrupt {diff_cnt}-TPO cliff down to {c_thin} TPOs {side_word} — "
                    f"revealing mechanical passive limit orders pinning a hard {edge_name}."
                ),
                "auction_implication": f"Acts as a rigid {edge_name} while defended; a clean break through the ledge typically triggers stops and a fast directional snap.",
                "detail": f"Mechanical shelf where {c_wide} TPOs halt flatly against {c_thin} TPOs near ${px_v:.2f} — breakout trigger through the ledge often snaps quickly.",
            })

    # 3. Single Prints
    for sp in single_prints:
        sp_mid = round((sp["low"] + sp["high"]) / 2.0, 2)
        sp_asc = min(range(n_rows), key=lambda i: abs(prices[i] - sp_mid))
        sp_lets = sp.get("letters") or "1P"
        sp_rc = int(sp.get("row_count") or 1)
        sp_dir = sp.get("direction", "UP")
        anomalies.append({
            "type": "SINGLE_PRINT",
            "badge": "⚡ 1-PRINT",
            "label": f"Single Print (${sp['low']:.2f}-${sp['high']:.2f})",
            "price": sp_mid,
            "row_idx": int((n_rows - 1) - sp_asc),
            "severity": "HIGH",
            "side": _side_of(sp_mid),
            "evidence_tag": f"1 TPO ({sp_lets}) · {sp_rc} row{'s' if sp_rc != 1 else ''}",
            "why_anomaly": (
                f"Only 1 TPO period ({sp_lets}) traded across ${sp['low']:.2f}–${sp['high']:.2f} "
                f"({sp_rc} price row{'s' if sp_rc != 1 else ''}) separating two multi-TPO distributions — "
                f"proving fast one-sided OTF repricing left an unfilled liquidity vacuum with zero two-way acceptance."
            ),
            "auction_implication": f"Acts as immediate {'support' if sp_dir == 'UP' else 'resistance'} while the impulse holds; re-entry into the corridor often slices cleanly across the vacuum.",
            "detail": f"Directional 1-TPO impulse zone (${sp['low']:.2f}-${sp['high']:.2f}) with zero acceptance — unfilled liquidity pocket.",
        })

    # 4. Prominent / Mechanical TPO POC
    n_periods_sess = max(1, len(period_records))
    if max_cnt >= 9 or (n_periods_sess >= 5 and (max_cnt / n_periods_sess) >= 0.72):
        pct_sess = round((max_cnt / n_periods_sess) * 100)
        poc_lets = "".join(letter_sets[tpo_poc_idx])
        anomalies.append({
            "type": "PROMINENT_POC",
            "badge": "★ PROM POC",
            "label": f"Prominent POC ({max_cnt}/{n_periods_sess} TPOs)",
            "price": round(tpo_poc, 2),
            "row_idx": int((n_rows - 1) - tpo_poc_idx),
            "severity": "MEDIUM",
            "side": _side_of(tpo_poc),
            "evidence_tag": f"{max_cnt}/{n_periods_sess} periods ({pct_sess}%) stacked",
            "why_anomaly": (
                f"{max_cnt} of {n_periods_sess} TPO periods ({pct_sess}% of the session: {poc_lets}) "
                f"piled onto the exact same price (${tpo_poc:.2f}) — abnormal horizontal crowding driven by "
                f"short-term mechanical/day-trader rotation rather than institutional price discovery."
            ),
            "auction_implication": "Acts as a sticky gravitational magnet during chop; once broken decisively, crowded rotational positions unwinding often fuel sharp range expansion.",
            "detail": f"Heavy {max_cnt}-TPO congestion at ${tpo_poc:.2f} ({pct_sess}%) — classic mechanical day-trader magnet/pivot.",
        })

    # 5. TPO POC vs Volume POC Divergence (>= 0.45%)
    if abs(tpo_vol_div_pct) >= 0.45:
        vpoc_asc = min(range(n_rows), key=lambda i: abs(prices[i] - vol_poc))
        spread_abs = round(abs(vol_poc - tpo_poc), 2)
        rel_word = "above" if vol_poc > tpo_poc else "below"
        anomalies.append({
            "type": "POC_VOL_DIVERGENCE",
            "badge": "⇄ POC DIV",
            "label": f"Vol POC ${vol_poc:.2f} vs TPO ${tpo_poc:.2f} ({tpo_vol_div_pct:+.2f}%)",
            "price": round(vol_poc, 2),
            "row_idx": int((n_rows - 1) - vpoc_asc),
            "severity": "MEDIUM",
            "side": _side_of(vol_poc),
            "evidence_tag": f"VPOC ${vol_poc:.2f} vs TPOC ${tpo_poc:.2f} ({tpo_vol_div_pct:+.2f}%)",
            "why_anomaly": (
                f"Heaviest traded volume (VPOC ${vol_poc:.2f}) settled ${spread_abs:.2f} ({tpo_vol_div_pct:+.2f}%) "
                f"{rel_word} where price spent the most time (TPO POC ${tpo_poc:.2f}) — "
                f"proving institutional size accumulated away from the retail time-balance price."
            ),
            "auction_implication": f"Price tends to gravitate toward true volume acceptance at ${vol_poc:.2f} rather than remaining pinned to the time-only POC.",
            "detail": f"Institutional volume settled {tpo_vol_div_pct:+.2f}% away from time POC — price tends to gravitate toward real volume acceptance (${vol_poc:.2f}).",
        })

    # 6. Poor / Weak High & Low
    if poor_high:
        hi_lets = "".join(letter_sets[top_i])
        anomalies.append({
            "type": "POOR_HIGH",
            "badge": "⚠ POOR HI",
            "label": f"Poor High ({counts[top_i]} TPOs)",
            "price": round(s_high, 2),
            "row_idx": int((n_rows - 1) - top_i),
            "severity": "HIGH",
            "side": _side_of(s_high),
            "evidence_tag": f"{counts[top_i]} TPOs ({hi_lets}) tied · 0 tail",
            "why_anomaly": (
                f"Finished highs end with a 2+ row single-TPO selling tail, but ${s_high:.2f} has "
                f"{counts[top_i]} TPO periods ({hi_lets}) tied at the exact session high with zero selling excess — "
                f"showing upside stalled from buyer exhaustion/short-covering rather than true institutional supply."
            ),
            "auction_implication": f"Unfinished upside auction — elevated odds of a revisit and probe above ${s_high:.2f} to finish business.",
            "detail": high_auction_reason,
        })
    elif weak_high:
        hi_lets = "".join(letter_sets[top_i])
        anomalies.append({
            "type": "WEAK_HIGH",
            "badge": "⚠ WEAK HI",
            "label": f"Weak High ({weak_high_ref})",
            "price": round(s_high, 2),
            "row_idx": int((n_rows - 1) - top_i),
            "severity": "HIGH",
            "side": _side_of(s_high),
            "evidence_tag": f"Stopped at {weak_high_ref} · no tail",
            "why_anomaly": (
                f"Rally halted mechanically right at prior visual reference {weak_high_ref} (${s_high:.2f}) "
                f"with no selling excess tail ({counts[top_i]} TPO: {hi_lets}) — "
                f"signaling short-term technical traders fading an obvious line rather than committed OTF sellers."
            ),
            "auction_implication": f"Fragile visual ceiling — vulnerable to a liquidity stop-run above ${s_high:.2f} on retest.",
            "detail": high_auction_reason,
        })

    if poor_low:
        lo_lets = "".join(letter_sets[bot_i])
        anomalies.append({
            "type": "POOR_LOW",
            "badge": "⚠ POOR LO",
            "label": f"Poor Low ({counts[bot_i]} TPOs)",
            "price": round(s_low, 2),
            "row_idx": int((n_rows - 1) - bot_i),
            "severity": "HIGH",
            "side": _side_of(s_low),
            "evidence_tag": f"{counts[bot_i]} TPOs ({lo_lets}) tied · 0 tail",
            "why_anomaly": (
                f"Finished lows end with a 2+ row single-TPO buying tail, but ${s_low:.2f} has "
                f"{counts[bot_i]} TPO periods ({lo_lets}) tied at the exact session low with zero buying excess — "
                f"showing selling paused/exhausted without strong institutional demand stepping in."
            ),
            "auction_implication": f"Unfinished downside auction — elevated odds of a revisit and sweep below ${s_low:.2f} to test for real buyers.",
            "detail": low_auction_reason,
        })
    elif weak_low:
        lo_lets = "".join(letter_sets[bot_i])
        anomalies.append({
            "type": "WEAK_LOW",
            "badge": "⚠ WEAK LO",
            "label": f"Weak Low ({weak_low_ref})",
            "price": round(s_low, 2),
            "row_idx": int((n_rows - 1) - bot_i),
            "severity": "HIGH",
            "side": _side_of(s_low),
            "evidence_tag": f"Stopped at {weak_low_ref} · no tail",
            "why_anomaly": (
                f"Selloff bounced mechanically right off prior visual reference {weak_low_ref} (${s_low:.2f}) "
                f"with no buying excess tail ({counts[bot_i]} TPO: {lo_lets}) — "
                f"signaling short-term traders leaning on a visual chart line rather than institutional accumulation."
            ),
            "auction_implication": f"Fragile visual floor — prone to a liquidity sweep below ${s_low:.2f} on retest.",
            "detail": low_auction_reason,
        })

    # Intraday VWAP & Options Walls / Max Pain row flags (strictly when inside session range)
    sess_vwap_val = (avwap_intraday or {}).get("session_vwap")
    if sess_vwap_val is None:
        sess_vwap_val = sess_vwap_fallback
    wtd_vwap_val = (avwap_intraday or {}).get("wtd_avwap")
    sv_asc = min(range(n_rows), key=lambda i: abs(prices[i] - float(sess_vwap_val))) if (sess_vwap_val is not None and (s_low - step) <= float(sess_vwap_val) <= (s_high + step)) else None
    wv_asc = min(range(n_rows), key=lambda i: abs(prices[i] - float(wtd_vwap_val))) if (wtd_vwap_val is not None and (s_low - step) <= float(wtd_vwap_val) <= (s_high + step)) else None
    mp_in_range = bool(max_pain_level is not None and max_pain_level > 0 and (s_low - step) <= float(max_pain_level) <= (s_high + step))
    mp_asc = min(range(n_rows), key=lambda i: abs(prices[i] - float(max_pain_level))) if mp_in_range else None
    cw_in_range = bool(call_wall_level is not None and call_wall_level > 0 and (s_low - step) <= float(call_wall_level) <= (s_high + step))
    cw_asc = min(range(n_rows), key=lambda i: abs(prices[i] - float(call_wall_level))) if cw_in_range else None
    pw_in_range = bool(put_wall_level is not None and put_wall_level > 0 and (s_low - step) <= float(put_wall_level) <= (s_high + step))
    pw_asc = min(range(n_rows), key=lambda i: abs(prices[i] - float(put_wall_level))) if pw_in_range else None

    row_avwaps: Dict[int, List[Dict[str, Any]]] = {}
    for a_item in ((avwap_intraday or {}).get("anchors") or []):
        av_px = _sf(a_item.get("price"), 0.0)
        if av_px > 0 and (s_low - step) <= av_px <= (s_high + step):
            ar_i = min(range(n_rows), key=lambda i: abs(prices[i] - av_px))
            row_avwaps.setdefault(ar_i, []).append({
                "key": a_item.get("key"),
                "label": a_item.get("label"),
                "price": round(av_px, 2),
                "color": a_item.get("color") or "#38bdf8",
                "approaching_status": a_item.get("approaching_status"),
                "direction_label": a_item.get("direction_label"),
                "reason": a_item.get("reason"),
            })

    # Map structural interior anomalies by descending row index so every row carries clean inline metadata
    row_anom_map: Dict[int, Dict[str, Any]] = {}
    for anom_item in anomalies:
        r_d = anom_item.get("row_idx")
        a_t = anom_item.get("type")
        if r_d is not None and a_t in ("TPO_ANOMALY", "LEDGE_ANOMALY", "SINGLE_PRINT", "POC_VOL_DIVERGENCE", "PROMINENT_POC"):
            # Prefer pinch/ledge/single-print over prominent/poc-div if sharing the same row
            prev_item = row_anom_map.get(r_d)
            if not prev_item or a_t in ("TPO_ANOMALY", "LEDGE_ANOMALY", "SINGLE_PRINT"):
                row_anom_map[r_d] = anom_item

    # Build TPO grid top-to-bottom for rendering
    tpo_rows: List[Dict[str, Any]] = []
    for r_i in range(n_rows - 1, -1, -1):
        desc_idx = (n_rows - 1) - r_i
        p_lvl = prices[r_i]
        is_sh = bool(r_i == top_i)
        is_sl = bool(r_i == bot_i)
        auction_marker: Optional[str] = None
        if is_sh:
            auction_marker = f"{high_auction_status}_HIGH"
        elif is_sl:
            auction_marker = f"{low_auction_status}_LOW"

        mapped_anom = row_anom_map.get(desc_idx)
        anom_tag: Optional[str] = None
        if mapped_anom:
            mt = mapped_anom.get("type")
            anom_tag = (
                "PINCH"
                if mt == "TPO_ANOMALY"
                else "LEDGE"
                if mt == "LEDGE_ANOMALY"
                else "1-PRINT"
                if mt == "SINGLE_PRINT"
                else "POC DIV"
                if mt == "POC_VOL_DIVERGENCE"
                else "PROM POC"
            )

        tpo_rows.append({
            "price": p_lvl,
            "letters": "".join(letter_sets[r_i]),
            "count": counts[r_i],
            "in_va": bool(lo_i <= r_i <= hi_i),
            "is_poc": bool(r_i == tpo_poc_idx),
            "is_halfback": bool(r_i == hb_asc_idx),
            "is_ib": bool(ib_low - step * 0.5 <= p_lvl <= ib_high + step * 0.5),
            "is_single_print": bool(r_i in single_print_indices),
            "is_tail": bool(r_i in tail_set),
            "is_anomaly": bool(mapped_anom is not None),
            "anomaly_tag": anom_tag,
            "anomaly_badge": mapped_anom.get("badge") if mapped_anom else None,
            "anomaly_detail": mapped_anom.get("detail") if mapped_anom else None,
            "anomaly_evidence": mapped_anom.get("evidence_tag") if mapped_anom else None,
            "anomaly_why": mapped_anom.get("why_anomaly") if mapped_anom else None,
            "anomaly_implication": mapped_anom.get("auction_implication") if mapped_anom else None,
            "is_session_vwap": bool(sv_asc is not None and r_i == sv_asc),
            "is_wtd_avwap": bool(wv_asc is not None and r_i == wv_asc),
            "is_max_pain": bool(mp_asc is not None and r_i == mp_asc),
            "is_call_wall": bool(cw_asc is not None and r_i == cw_asc),
            "is_put_wall": bool(pw_asc is not None and r_i == pw_asc),
            "is_session_high": is_sh,
            "is_session_low": is_sl,
            "is_poor_high": bool(is_sh and poor_high),
            "is_poor_low": bool(is_sl and poor_low),
            "is_weak_high": bool(is_sh and weak_high),
            "is_weak_low": bool(is_sl and weak_low),
            "is_week_high": bool(wk_hi is not None and abs(p_lvl - _sf(wk_hi)) <= step * 0.55),
            "is_week_low": bool(wk_lo is not None and abs(p_lvl - _sf(wk_lo)) <= step * 0.55),
            "avwap_tags": row_avwaps.get(r_i, []),
            "auction_marker": auction_marker,
        })

    va_vs_prev = "NEUTRAL"
    if prev_summary:
        p_vah = _sf(prev_summary.get("tpo_vah"), 0.0)
        p_val = _sf(prev_summary.get("tpo_val"), 0.0)
        if tpo_val > p_vah:
            va_vs_prev = "HIGHER_GAP"
        elif tpo_vah > p_vah and tpo_val >= p_val:
            va_vs_prev = "HIGHER"
        elif tpo_vah < p_val:
            va_vs_prev = "LOWER_GAP"
        elif tpo_val < p_val and tpo_vah <= p_vah:
            va_vs_prev = "LOWER"
        elif tpo_val >= p_val and tpo_vah <= p_vah:
            va_vs_prev = "INSIDE"
        elif tpo_val <= p_val and tpo_vah >= p_vah:
            va_vs_prev = "OUTSIDE"
        else:
            va_vs_prev = "OVERLAP"

    session_rvol: Optional[float] = None
    if avg_daily_vol and avg_daily_vol > 0:
        sess_tot_vol = float(sum(max(0.0, p_vo) for _, _, _, _, _, p_vo in period_records))
        if has_sub_bars:
            try:
                sb_vol_sum = float(pd.to_numeric(sub_bars_df["Volume"], errors="coerce").fillna(0.0).sum())
                sess_tot_vol = max(sess_tot_vol, sb_vol_sum)
            except Exception:
                pass
        if is_live_session:
            cur_et = dt.datetime.now(ET_TZ)
            elapsed_mins = max(5.0, min(390.0, (cur_et.hour * 60 + cur_et.minute) - (9 * 60 + 30)))
            elapsed_frac = elapsed_mins / 390.0
        else:
            elapsed_frac = min(1.0, max(1, len(period_records)) / 13.0)
        expected_vol = avg_daily_vol * elapsed_frac
        if expected_vol > 0 and sess_tot_vol > 0:
            session_rvol = round(sess_tot_vol / expected_vol, 2)

    participant_control = _compute_participant_control(
        period_records=period_records,
        tpo_periods=tpo_periods,
        counts=counts,
        tpo_poc_idx=tpo_poc_idx,
        top_i=top_i,
        bot_i=bot_i,
        step=step,
        open_type=open_type,
        day_type=day_type,
        range_ext_dir=range_ext_dir,
        ext_ratio=ext_ratio,
        ib_vs_atr=ib_vs_atr,
        buying_tail=buying_tail,
        selling_tail=selling_tail,
        poor_high=poor_high,
        poor_low=poor_low,
        weak_high=weak_high,
        weak_low=weak_low,
        single_prints=single_prints,
        intraday_poc_migration=intraday_poc_migration,
        va_vs_prev=va_vs_prev,
        prev_summary=prev_summary,
        s_open=s_open,
        s_high=s_high,
        s_low=s_low,
        s_close=s_close,
        session_halfback=session_halfback,
        sess_vwap_val=sess_vwap_val,
        session_rvol=session_rvol,
        is_live_session=is_live_session,
    )

    sess_date = str(sess_df.index[0].date())
    return {
        "date": sess_date,
        "open": round(s_open, 2),
        "high": round(s_high, 2),
        "low": round(s_low, 2),
        "close": round(s_close, 2),
        "tpo_poc": round(tpo_poc, 2),
        "tpo_vah": round(tpo_vah, 2),
        "tpo_val": round(tpo_val, 2),
        "vol_poc": round(vol_poc, 2),
        "tpo_vol_poc_divergence_pct": round(tpo_vol_div_pct, 2),
        "ib_high": ib_high,
        "ib_low": ib_low,
        "ib_width_pct": round(ib_width_pct, 2),
        "ib_vs_atr": round(ib_vs_atr, 2),
        "ib_ext_up_15": round(ib_high + ib_width * 0.5, 2),
        "ib_ext_up_20": round(ib_high + ib_width * 1.0, 2),
        "ib_ext_dn_15": round(ib_low - ib_width * 0.5, 2),
        "ib_ext_dn_20": round(ib_low - ib_width * 1.0, 2),
        "range_ext_dir": range_ext_dir,
        "open_type": open_type,
        "open_type_detail": open_type_detail,
        "day_type": day_type,
        "single_prints": single_prints,
        "buying_tail": bool(buying_tail),
        "selling_tail": bool(selling_tail),
        "poor_high": bool(poor_high),
        "poor_low": bool(poor_low),
        "weak_high": bool(weak_high),
        "weak_high_ref": weak_high_ref,
        "weak_low": bool(weak_low),
        "weak_low_ref": weak_low_ref,
        "high_auction_status": high_auction_status,
        "high_auction_reason": high_auction_reason,
        "low_auction_status": low_auction_status,
        "low_auction_reason": low_auction_reason,
        "session_halfback": session_halfback,
        "session_halfback_row_idx": int(session_halfback_row_idx),
        "week_high": wk_hi,
        "week_low": wk_lo,
        "prev_week_high": prev_wk_hi,
        "prev_week_low": prev_wk_lo,
        "session_vwap": round(float(sess_vwap_val), 2) if sess_vwap_val is not None else None,
        "wtd_avwap": round(float(wtd_vwap_val), 2) if wtd_vwap_val is not None else None,
        "max_pain_in_range": round(float(max_pain_level), 2) if mp_in_range else None,
        "call_wall": round(float(call_wall_level), 2) if call_wall_level else None,
        "put_wall": round(float(put_wall_level), 2) if put_wall_level else None,
        "call_wall_in_range": round(float(call_wall_level), 2) if cw_in_range else None,
        "put_wall_in_range": round(float(put_wall_level), 2) if pw_in_range else None,
        "options_walls": _extract_wall_meta(options_walls),
        "approaching_avwaps": (avwap_intraday or {}).get("approaching_avwaps") or [],
        "anomalies": anomalies,
        "anomaly_count": len(anomalies),
        "tpo_tick_size": round(step, 2),
        "tpo_tick_basis": tick_basis,
        "tpo_tick_mult": round(float(tick_mult or 1.0), 2),
        "tpo_row_count": n_rows,
        "sub_bar_source": sub_bar_source,
        "tpo_periods": tpo_periods,
        "eighty_pct_rule": eighty_pct_rule,
        "intraday_poc_migration": intraday_poc_migration,
        "va_vs_prev": va_vs_prev,
        "participant_control": participant_control,
        "tpo_rows": tpo_rows,
    }


def _is_rth_window_now(now_et: Optional[dt.datetime] = None) -> bool:
    cur = now_et or dt.datetime.now(ET_TZ)
    if cur.weekday() >= 5:
        return False
    mins = cur.hour * 60 + cur.minute
    return (9 * 60 + 30) <= mins <= (16 * 60 + 5)


def _upsert_sub_bars_into_30m_rth(
    rth: pd.DataFrame,
    sub_bars: Optional[pd.DataFrame],
    target_date: dt.date,
) -> pd.DataFrame:
    """Resamples live 1m/5m sub-bars into 09:30-aligned 30m RTH buckets and upserts them into rth."""
    if sub_bars is None or sub_bars.empty:
        return rth
    sb = sub_bars.copy()
    if sb.index.tz is None:
        sb.index = sb.index.tz_localize(ET_TZ)
    else:
        sb.index = sb.index.tz_convert(ET_TZ)
    sb = sb.between_time("09:30", "15:59")
    sb = sb[sb.index.date == target_date]
    if sb.empty:
        return rth

    buckets: Dict[pd.Timestamp, Dict[str, float]] = {}
    for ts_sb, row_sb in sb.sort_index().iterrows():
        mins = ts_sb.hour * 60 + ts_sb.minute
        slot = (mins - (9 * 60 + 30)) // 30
        if slot < 0 or slot >= len(TPO_LETTERS):
            continue
        b_mins = 9 * 60 + 30 + slot * 30
        b_dt = dt.datetime.combine(target_date, dt.time(b_mins // 60, b_mins % 60))
        b_ts = pd.Timestamp(b_dt, tz=ET_TZ)
        op_v = float(row_sb["Open"])
        hi_v = float(row_sb["High"])
        lo_v = float(row_sb["Low"])
        cl_v = float(row_sb["Close"])
        vo_v = max(0.0, _sf(row_sb.get("Volume"), 0.0))
        if b_ts not in buckets:
            buckets[b_ts] = {"Open": op_v, "High": hi_v, "Low": lo_v, "Close": cl_v, "Volume": vo_v}
        else:
            b = buckets[b_ts]
            b["High"] = max(b["High"], hi_v)
            b["Low"] = min(b["Low"], lo_v)
            b["Close"] = cl_v
            b["Volume"] += vo_v

    if not buckets:
        return rth

    out_rth = rth.copy()
    if out_rth.index.tz is None:
        out_rth.index = out_rth.index.tz_localize(ET_TZ)
    else:
        out_rth.index = out_rth.index.tz_convert(ET_TZ)

    new_rows: Dict[pd.Timestamp, Dict[str, float]] = {}
    for b_ts, b_vals in buckets.items():
        if b_ts in out_rth.index:
            out_rth.loc[b_ts, "High"] = max(float(out_rth.loc[b_ts, "High"]), b_vals["High"])
            out_rth.loc[b_ts, "Low"] = min(float(out_rth.loc[b_ts, "Low"]), b_vals["Low"])
            out_rth.loc[b_ts, "Close"] = b_vals["Close"]
            out_rth.loc[b_ts, "Volume"] = max(float(out_rth.loc[b_ts, "Volume"]), b_vals["Volume"])
        else:
            new_rows[b_ts] = b_vals

    if new_rows:
        add_df = pd.DataFrame.from_dict(new_rows, orient="index")
        add_df.index = pd.DatetimeIndex(add_df.index).tz_convert(ET_TZ)
        for col in out_rth.columns:
            if col not in add_df.columns:
                add_df[col] = np.nan
        add_df = add_df[out_rth.columns]
        out_rth = pd.concat([out_rth, add_df], axis=0)

    return out_rth.sort_index()


def compute_tpo_market_profile(
    ticker: str,
    sessions: int = 6,
    bars_et: Optional[pd.DataFrame] = None,
    daily_atr20: float = 0.0,
    daily_df: Optional[pd.DataFrame] = None,
    include_sub_bars: bool = False,
    avwap_suite: Optional[Dict[str, Any]] = None,
    max_pain_level: Optional[float] = None,
    call_wall_level: Optional[float] = None,
    put_wall_level: Optional[float] = None,
    tick_mult: float = 1.0,
    options_walls: Optional[Dict[str, Any]] = None,
    sub_bars_latest_override: Optional[pd.DataFrame] = None,
    sub_bar_src_override: str = "OHLC_EST",
) -> Optional[Dict[str, Any]]:
    """Computes multi-session 30m TPO Market Profile + Naked TPO POCs for a ticker."""
    df_30m = bars_et if bars_et is not None else _fetch_single_30m_bars_with_fallback(ticker, days_back=14)
    if df_30m is None or df_30m.empty:
        return None

    rth = df_30m.between_time("09:30", "15:59").copy()
    if rth.empty:
        return None

    now_et = dt.datetime.now(ET_TZ)
    today_et = now_et.date()
    is_rth_now = _is_rth_window_now(now_et)

    unique_dates = sorted(set(rth.index.date))
    if not unique_dates:
        return None

    sub_bars_latest: Optional[pd.DataFrame] = sub_bars_latest_override
    sub_bar_src = sub_bar_src_override if sub_bars_latest_override is not None else "OHLC_EST"
    if sub_bars_latest is None and include_sub_bars:
        if is_rth_now and unique_dates[-1] < today_et:
            sb_today, sb_src_today = _fetch_latest_session_sub_bars(ticker, today_et)
            if sb_today is not None and not sb_today.empty:
                sub_bars_latest, sub_bar_src = sb_today, sb_src_today
            else:
                sub_bars_latest, sub_bar_src = _fetch_latest_session_sub_bars(ticker, unique_dates[-1])
        else:
            sub_bars_latest, sub_bar_src = _fetch_latest_session_sub_bars(ticker, unique_dates[-1])

    if sub_bars_latest is not None and not sub_bars_latest.empty:
        sb_dates = sorted(set(sub_bars_latest.index.date))
        target_sb_date = sb_dates[-1] if sb_dates else unique_dates[-1]
        rth = _upsert_sub_bars_into_30m_rth(rth, sub_bars_latest, target_sb_date)
        unique_dates = sorted(set(rth.index.date))

    # Build all available sessions (up to 9) to detect naked TPO POCs across prior sessions
    eval_dates = unique_dates[-min(9, len(unique_dates)):]
    weekly_levels = _compute_weekly_levels(daily_df, rth, eval_dates[-1])

    avwap_intraday: Optional[Dict[str, Any]] = avwap_suite
    if avwap_intraday is None and daily_df is not None and not daily_df.empty:
        avwap_intraday = compute_avwap_suite(
            daily_df=daily_df,
            bars_30m=rth,
            sub_bars_latest=sub_bars_latest,
            latest_date=eval_dates[-1],
            curve_start_idx=max(0, len(daily_df) - 120),
        )

    built_sessions: List[Dict[str, Any]] = []
    session_dfs: List[pd.DataFrame] = []
    prev_summary: Optional[Dict[str, Any]] = None

    avg_daily_vol = 0.0
    if daily_df is not None and not daily_df.empty and "Volume" in daily_df.columns:
        avg_daily_vol = _sf(daily_df["Volume"].astype(float).tail(20).mean(), 0.0)

    for idx_d, d in enumerate(eval_dates):
        s_df = rth[rth.index.date == d]
        is_final = (idx_d == len(eval_dates) - 1)
        min_bars = 1 if is_final else 2
        if len(s_df) < min_bars:
            continue
        prof = _build_session_tpo_profile(
            s_df,
            prev_summary,
            daily_atr20=daily_atr20,
            target_rows=28,
            sub_bars_df=sub_bars_latest if is_final else None,
            sub_bar_source=sub_bar_src if is_final else "OHLC_EST",
            weekly_levels=weekly_levels if is_final else None,
            avwap_intraday=avwap_intraday if is_final else None,
            max_pain_level=max_pain_level if is_final else None,
            call_wall_level=call_wall_level if is_final else None,
            put_wall_level=put_wall_level if is_final else None,
            tick_mult=tick_mult,
            options_walls=options_walls if is_final else None,
            avg_daily_vol=avg_daily_vol,
            is_live_session=bool(is_final and is_rth_now and d == today_et),
        )
        if prof:
            built_sessions.append(prof)
            session_dfs.append(s_df)
            prev_summary = prof

    if not built_sessions:
        return None

    latest = built_sessions[-1]
    curr_close = latest["close"]

    # Detect Naked TPO POCs across prior sessions
    naked_tpocs: List[Dict[str, Any]] = []
    if len(built_sessions) >= 2:
        for idx in range(len(built_sessions) - 2, -1, -1):
            p_sess = built_sessions[idx]
            tpoc = p_sess["tpo_poc"]
            tol = tpoc * 0.0005
            touched = any(
                (built_sessions[j]["low"] <= tpoc + tol and built_sessions[j]["high"] >= tpoc - tol)
                for j in range(idx + 1, len(built_sessions))
            )
            if not touched:
                dist_pct = ((tpoc - curr_close) / max(0.01, curr_close)) * 100.0
                naked_tpocs.append({
                    "price": tpoc,
                    "date": p_sess["date"],
                    "dist_pct": round(dist_pct, 2),
                    "side": "ABOVE" if tpoc >= curr_close else "BELOW",
                })

    session_history = [
        {
            "date": s["date"],
            "open": s["open"],
            "high": s["high"],
            "low": s["low"],
            "close": s["close"],
            "tpo_val": s["tpo_val"],
            "tpo_poc": s["tpo_poc"],
            "tpo_vah": s["tpo_vah"],
            "vol_poc": s["vol_poc"],
            "ib_low": s["ib_low"],
            "ib_high": s["ib_high"],
            "day_type": s["day_type"],
            "open_type": s["open_type"],
            "open_type_detail": s.get("open_type_detail"),
            "poor_high": s["poor_high"],
            "poor_low": s["poor_low"],
            "weak_high": s["weak_high"],
            "weak_low": s["weak_low"],
            "high_auction_status": s["high_auction_status"],
            "low_auction_status": s["low_auction_status"],
            "session_halfback": s["session_halfback"],
            "va_vs_prev": s["va_vs_prev"],
            "eighty_pct_rule": s["eighty_pct_rule"],
            "control_state": (s.get("participant_control") or {}).get("control_state"),
            "control_short": (s.get("participant_control") or {}).get("control_short"),
            "otf_confidence": (s.get("participant_control") or {}).get("otf_confidence"),
            "rotation_factor": (s.get("participant_control") or {}).get("rotation_factor"),
            "otf_direction": (s.get("participant_control") or {}).get("otf_direction"),
        }
        for s in built_sessions[-sessions:]
    ]

    # Build unified-price-axis 5-session side-by-side TPO matrix
    matrix_n = min(5, len(built_sessions))
    multi_session_matrix: Optional[Dict[str, Any]] = None
    if matrix_n >= 2:
        m_sess = built_sessions[-matrix_n:]
        m_dfs = session_dfs[-matrix_n:]
        g_low = min(s["low"] for s in m_sess)
        g_high = max(s["high"] for s in m_sess)
        if g_high > g_low + 1e-6:
            u_step, multi_tick_basis = _compute_adaptive_tpo_step(
                price=curr_close,
                daily_atr20=daily_atr20,
                span=(g_high - g_low),
                mode="MULTI_5D",
                tick_mult=tick_mult,
            )
            u_prices_asc = _build_clean_price_grid(g_low, g_high, u_step)
            n_u = len(u_prices_asc)
            u_prices_desc = list(reversed(u_prices_asc))
            cols_out: List[Dict[str, Any]] = []
            for s_meta, s_bars in zip(m_sess, m_dfs):
                row_letters: List[List[str]] = [[] for _ in range(n_u)]
                for ts, b_row in s_bars.iterrows():
                    mins = ts.hour * 60 + ts.minute
                    idx_30 = (mins - (9 * 60 + 30)) // 30
                    if idx_30 < 0 or idx_30 >= len(TPO_LETTERS):
                        continue
                    ch = TPO_LETTERS[idx_30]
                    lo_b = float(b_row["Low"])
                    hi_b = float(b_row["High"])
                    for r_i, p_lvl in enumerate(u_prices_asc):
                        if (lo_b - u_step * 0.501) <= p_lvl <= (hi_b + u_step * 0.501):
                            if ch not in row_letters[r_i]:
                                row_letters[r_i].append(ch)
                sp_zones = s_meta.get("single_prints") or []
                sess_anoms = s_meta.get("anomalies") or []
                cells_desc: List[Dict[str, Any]] = []
                for r_i in range(n_u - 1, -1, -1):
                    p_lvl = u_prices_asc[r_i]
                    lets = row_letters[r_i]
                    is_sp = bool(len(lets) == 1 and any((sp["low"] - u_step * 0.5 <= p_lvl <= sp["high"] + u_step * 0.5) for sp in sp_zones))
                    is_sh = bool(abs(p_lvl - s_meta["high"]) <= u_step * 0.55)
                    is_sl = bool(abs(p_lvl - s_meta["low"]) <= u_step * 0.55)
                    c_marker: Optional[str] = None
                    if is_sh:
                        c_marker = f"{s_meta['high_auction_status']}_HIGH"
                    elif is_sl:
                        c_marker = f"{s_meta['low_auction_status']}_LOW"

                    matched_anom = None
                    for sa in sess_anoms:
                        if abs(p_lvl - float(sa.get("price") or 0.0)) <= u_step * 0.55:
                            if not matched_anom or sa.get("type") in ("TPO_ANOMALY", "LEDGE_ANOMALY", "SINGLE_PRINT", "POOR_HIGH", "POOR_LOW"):
                                matched_anom = sa

                    is_cell_anom = bool(
                        matched_anom is not None
                        and matched_anom.get("type") in ("TPO_ANOMALY", "LEDGE_ANOMALY", "SINGLE_PRINT", "POC_VOL_DIVERGENCE")
                    )

                    cells_desc.append({
                        "letters": "".join(lets),
                        "count": len(lets),
                        "in_va": bool(s_meta["tpo_val"] - u_step * 0.5 <= p_lvl <= s_meta["tpo_vah"] + u_step * 0.5),
                        "is_poc": bool(abs(p_lvl - s_meta["tpo_poc"]) <= u_step * 0.55),
                        "is_halfback": bool(abs(p_lvl - s_meta["session_halfback"]) <= u_step * 0.55),
                        "is_vwap": bool(s_meta.get("session_vwap") is not None and abs(p_lvl - float(s_meta["session_vwap"])) <= u_step * 0.55),
                        "is_ib": bool(s_meta["ib_low"] - u_step * 0.5 <= p_lvl <= s_meta["ib_high"] + u_step * 0.5),
                        "is_sp": is_sp,
                        "is_anomaly": is_cell_anom,
                        "anomaly_type": matched_anom.get("type") if matched_anom else None,
                        "anomaly_badge": matched_anom.get("badge") if matched_anom else None,
                        "anomaly_price": matched_anom.get("price") if matched_anom else None,
                        "anomaly_detail": matched_anom.get("detail") if matched_anom else None,
                        "anomaly_evidence": matched_anom.get("evidence_tag") if matched_anom else None,
                        "anomaly_why": matched_anom.get("why_anomaly") if matched_anom else None,
                        "anomaly_implication": matched_anom.get("auction_implication") if matched_anom else None,
                        "is_session_high": is_sh,
                        "is_session_low": is_sl,
                        "auction_marker": c_marker,
                    })
                sv_sess_series = _calc_avwap_series(s_bars)
                n_s_bars = len(s_bars)
                sess_vwap_curve = []
                for j_b in range(n_s_bars):
                    val_j = sv_sess_series[j_b] if j_b < len(sv_sess_series) else None
                    if val_j is not None and math.isfinite(float(val_j)):
                        sess_vwap_curve.append({
                            "frac": round(j_b / max(1, n_s_bars - 1), 4) if n_s_bars > 1 else 0.5,
                            "price": round(float(val_j), 2),
                        })
                if sess_vwap_curve and s_meta.get("session_vwap") is not None:
                    sess_vwap_curve[-1]["price"] = round(float(s_meta["session_vwap"]), 2)

                cols_out.append({
                    "date": s_meta["date"],
                    "va_vs_prev": s_meta["va_vs_prev"],
                    "day_type": s_meta["day_type"],
                    "open_type": s_meta["open_type"],
                    "open_type_detail": s_meta.get("open_type_detail"),
                    "tpo_val": s_meta["tpo_val"],
                    "tpo_poc": s_meta["tpo_poc"],
                    "tpo_vah": s_meta["tpo_vah"],
                    "session_halfback": s_meta["session_halfback"],
                    "session_vwap": s_meta.get("session_vwap"),
                    "vwap_curve": sess_vwap_curve,
                    "ib_low": s_meta["ib_low"],
                    "ib_high": s_meta["ib_high"],
                    "poor_high": s_meta["poor_high"],
                    "poor_low": s_meta["poor_low"],
                    "weak_high": s_meta["weak_high"],
                    "weak_low": s_meta["weak_low"],
                    "high_auction_status": s_meta["high_auction_status"],
                    "low_auction_status": s_meta["low_auction_status"],
                    "control_state": (s_meta.get("participant_control") or {}).get("control_state"),
                    "control_short": (s_meta.get("participant_control") or {}).get("control_short"),
                    "otf_confidence": (s_meta.get("participant_control") or {}).get("otf_confidence"),
                    "rotation_factor": (s_meta.get("participant_control") or {}).get("rotation_factor"),
                    "otf_direction": (s_meta.get("participant_control") or {}).get("otf_direction"),
                    "anomalies": sess_anoms,
                    "anomaly_count": len(sess_anoms),
                    "cells": cells_desc,
                })

            # Build continuous Week-to-Date AVWAP curve spanning current week's session columns
            wtd_vwap_curve: List[Dict[str, Any]] = []
            try:
                latest_dt = dt.date.fromisoformat(m_sess[-1]["date"][:10])
                cur_yw = (latest_dt.isocalendar()[0], latest_dt.isocalendar()[1])
                wk_dfs = []
                wk_meta_pts = []
                for c_idx_w, (sm_w, df_w) in enumerate(zip(m_sess, m_dfs)):
                    sd_w = dt.date.fromisoformat(sm_w["date"][:10])
                    if (sd_w.isocalendar()[0], sd_w.isocalendar()[1]) == cur_yw:
                        s_df_sorted = df_w.sort_index()
                        wk_dfs.append(s_df_sorted)
                        nb_w = len(s_df_sorted)
                        for j_w in range(nb_w):
                            wk_meta_pts.append((c_idx_w, round(j_w / max(1, nb_w - 1), 4) if nb_w > 1 else 0.5))
                if wk_dfs:
                    wk_cat = pd.concat(wk_dfs, axis=0)
                    wk_arr = _calc_avwap_series(wk_cat)
                    for idx_wk, (c_i_w, fr_w) in enumerate(wk_meta_pts):
                        if idx_wk < len(wk_arr) and math.isfinite(float(wk_arr[idx_wk])):
                            wtd_vwap_curve.append({
                                "sess_idx": c_i_w,
                                "frac": fr_w,
                                "price": round(float(wk_arr[idx_wk]), 2),
                            })
                    if wtd_vwap_curve and latest.get("wtd_avwap") is not None:
                        wtd_vwap_curve[-1]["price"] = round(float(latest["wtd_avwap"]), 2)
            except Exception:
                wtd_vwap_curve = []

            multi_session_matrix = {
                "prices": u_prices_desc,
                "tick_size": round(u_step, 2),
                "tick_basis": multi_tick_basis,
                "sessions": cols_out,
                "wtd_vwap_curve": wtd_vwap_curve,
                "week_high": weekly_levels.get("week_high"),
                "week_low": weekly_levels.get("week_low"),
                "prev_week_high": weekly_levels.get("prev_week_high"),
                "prev_week_low": weekly_levels.get("prev_week_low"),
                "call_wall": round(float(call_wall_level), 2) if call_wall_level else None,
                "put_wall": round(float(put_wall_level), 2) if put_wall_level else None,
                "options_walls": _extract_wall_meta(options_walls),
                "approaching_avwaps": (avwap_intraday or {}).get("approaching_avwaps") or [],
                "max_pain": round(float(max_pain_level), 2) if max_pain_level else None,
                "wtd_avwap": latest.get("wtd_avwap"),
            }

    # Return latest session full grid + multi-session summaries + real-time live price marker
    result = dict(latest)
    latest_periods = result.get("tpo_periods") or []
    is_live_rth_sess = bool(is_rth_now and latest.get("date") == today_et.strftime("%Y-%m-%d"))

    # Fetch live NBBO quote (includes Extended-Hours Premarket/AH mid via tradier_client.get_quotes)
    tq_live: Optional[Dict[str, Any]] = None
    if tradier_client is not None and tradier_client.is_configured():
        try:
            tq_live = (tradier_client.get_quotes([ticker], priority="interactive") or {}).get(ticker.upper().strip())
        except Exception:
            tq_live = None

    live_px = round(float(tq_live["price"]), 2) if (tq_live and float(tq_live.get("price") or 0.0) > 0) else round(float(latest["close"]), 2)
    live_prev_c = round(float(tq_live["prev_close"]), 2) if (tq_live and float(tq_live.get("prev_close") or 0.0) > 0) else None
    if tq_live and tq_live.get("change_pct") is not None:
        live_chg_pct = round(float(tq_live["change_pct"]), 2)
    elif live_prev_c and live_prev_c > 0:
        live_chg_pct = round(((live_px - live_prev_c) / live_prev_c) * 100.0, 2)
    else:
        live_chg_pct = None

    now_et_mins = now_et.hour * 60 + now_et.minute
    if is_live_rth_sess:
        live_price_session = "LIVE_RTH"
    elif tq_live and tq_live.get("is_extended_quote"):
        live_price_session = "PREMARKET" if (4 * 60) <= now_et_mins < (9 * 60 + 30) else "AFTERHOURS"
    elif (4 * 60) <= now_et_mins < (9 * 60 + 30) and tq_live:
        live_price_session = "PREMARKET"
    elif (16 * 60) < now_et_mins <= (20 * 60) and tq_live:
        live_price_session = "AFTERHOURS"
    else:
        live_price_session = "LAST_CLOSE"

    current_tpo_letter: Optional[str] = None
    for idx_p, p_item in enumerate(latest_periods):
        is_cur_p = (idx_p == len(latest_periods) - 1)
        p_item["is_current_period"] = is_cur_p
        p_item["is_live_period"] = bool(is_cur_p and is_live_rth_sess)
        if is_cur_p:
            current_tpo_letter = p_item.get("letter")

    rows_l = result.get("tpo_rows") or []
    step_l = max(0.01, float(result.get("tpo_tick_size") or 0.25))
    live_row_idx: Optional[int] = None
    if rows_l:
        top_row_px = float(rows_l[0]["price"])
        bot_row_px = float(rows_l[-1]["price"])
        if live_px > top_row_px + step_l * 0.6:
            live_price_position = "ABOVE_RANGE"
        elif live_px < bot_row_px - step_l * 0.6:
            live_price_position = "BELOW_RANGE"
        else:
            live_price_position = "IN_RANGE"
            live_row_idx = min(range(len(rows_l)), key=lambda i: abs(float(rows_l[i]["price"]) - live_px))
        for r_idx_i, r_obj in enumerate(rows_l):
            r_obj["is_live_price"] = bool(live_row_idx is not None and r_idx_i == live_row_idx)
    else:
        live_price_position = "IN_RANGE"

    if multi_session_matrix and multi_session_matrix.get("prices") and multi_session_matrix.get("sessions"):
        m_prices = multi_session_matrix["prices"]
        m_step = max(0.01, float(multi_session_matrix.get("tick_size") or 0.25))
        m_sessions = multi_session_matrix["sessions"]
        m_live_idx: Optional[int] = None
        if live_px > float(m_prices[0]) + m_step * 0.6:
            m_live_pos = "ABOVE_RANGE"
        elif live_px < float(m_prices[-1]) - m_step * 0.6:
            m_live_pos = "BELOW_RANGE"
        else:
            m_live_pos = "IN_RANGE"
            m_live_idx = min(range(len(m_prices)), key=lambda i: abs(float(m_prices[i]) - live_px))
        last_cells = m_sessions[-1].get("cells") or []
        for ci, c_obj in enumerate(last_cells):
            c_obj["is_live_price"] = bool(m_live_idx is not None and ci == m_live_idx)
        m_sessions[-1]["is_live_session"] = is_live_rth_sess
        m_sessions[-1]["live_price"] = live_px
        m_sessions[-1]["current_tpo_letter"] = current_tpo_letter
        multi_session_matrix["live_price"] = live_px
        multi_session_matrix["live_change_pct"] = live_chg_pct
        multi_session_matrix["live_price_session"] = live_price_session
        multi_session_matrix["live_price_position"] = m_live_pos
        multi_session_matrix["live_price_row_idx"] = m_live_idx
        multi_session_matrix["current_tpo_letter"] = current_tpo_letter

    result["is_live_session"] = is_live_rth_sess
    result["live_price"] = live_px
    result["live_change_pct"] = live_chg_pct
    result["live_price_session"] = live_price_session
    result["live_price_position"] = live_price_position
    result["live_price_row_idx"] = live_row_idx
    result["current_tpo_letter"] = current_tpo_letter
    result["developing_period"] = current_tpo_letter
    result["periods_completed"] = len(latest_periods)
    result["naked_tpocs"] = naked_tpocs[:5]
    result["session_history"] = session_history
    result["multi_session_matrix"] = multi_session_matrix
    if options_walls:
        result["options_walls"] = _extract_wall_meta(options_walls)
    return result


# ==============================================================================
# 4. AMT PLAYBOOK CLASSIFIER, SCORING (0-100), VETOES & TRADE PLAN
# ==============================================================================
def _load_live_prices_map() -> Dict[str, Dict[str, Any]]:
    """Loads latest active-session prices from intraday_live.parquet without distorting daily volume."""
    live_path = os.path.join(DATA_DIR, "intraday_live.parquet")
    if not os.path.exists(live_path):
        return {}
    try:
        con = duckdb.connect()
        df = con.execute(f"SELECT Ticker, Close, High, Low, Timestamp FROM '{live_path}'").df()
        con.close()
        if df is None or df.empty:
            return {}
        ts_utc = pd.to_datetime(df["Timestamp"], utc=True, errors="coerce")
        now_et = dt.datetime.now(ET_TZ)
        sess_start = market_hours.session_start_et(now_et) if market_hours else now_et.replace(hour=0, minute=0, second=0, microsecond=0)
        cutoff_utc = pd.Timestamp(sess_start).tz_convert("UTC")
        df = df[ts_utc.notna() & (ts_utc >= cutoff_utc)]
        out: Dict[str, Dict[str, Any]] = {}
        for _, row in df.iterrows():
            sym = str(row["Ticker"] or "").upper().strip()
            cp = _sf(row["Close"], 0.0)
            if sym and cp > 0:
                out[sym] = {
                    "price": cp,
                    "high": _sf(row["High"], cp),
                    "low": _sf(row["Low"], cp),
                    "time": str(row["Timestamp"]),
                }
        return out
    except Exception:
        return {}


def _score_structural_levels(
    df: pd.DataFrame,
    multi_vp: Dict[str, Any],
    sma50: float,
    close_p: float,
) -> Dict[str, Any]:
    """Scores structural strength (0-100) of 21D VAL, 21D VAH, and major HVN nodes."""
    horizons = multi_vp.get("horizons") or {}
    vp5 = horizons.get("5D") or {}
    vp21 = horizons.get("21D") or {}
    vp63 = horizons.get("63D") or {}
    vp_ytd = horizons.get("YTD") or {}
    vp252 = horizons.get("252D") or {}

    refs: List[Tuple[str, float]] = [
        ("5D VAL", _sf(vp5.get("val"), 0.0)),
        ("5D POC", _sf(vp5.get("poc"), 0.0)),
        ("5D VAH", _sf(vp5.get("vah"), 0.0)),
        ("21D VAL", _sf(vp21.get("val"), 0.0)),
        ("21D POC", _sf(vp21.get("poc"), 0.0)),
        ("21D VAH", _sf(vp21.get("vah"), 0.0)),
        ("63D VAL", _sf(vp63.get("val"), 0.0)),
        ("63D POC", _sf(vp63.get("poc"), 0.0)),
        ("63D VAH", _sf(vp63.get("vah"), 0.0)),
        ("252D VAL", _sf(vp252.get("val"), 0.0)),
        ("252D POC", _sf(vp252.get("poc"), 0.0)),
        ("252D VAH", _sf(vp252.get("vah"), 0.0)),
        ("50 SMA", _sf(sma50, 0.0)),
    ]
    for hn in (vp63.get("hvns") or []):
        h_px = _sf(hn.get("price"), 0.0)
        if h_px > 0:
            refs.append(("63D HVN", h_px))

    recent = df.tail(min(45, len(df)))
    lows = recent["Low"].astype(float).to_numpy()
    highs = recent["High"].astype(float).to_numpy()
    closes_r = recent["Close"].astype(float).to_numpy()

    def _eval_level(
        kind: str,
        price: float,
        vol_ratio: float,
        delta_pct: float,
        dropoff_ratio: float,
        exclude_tags: Tuple[str, ...],
    ) -> Optional[Dict[str, Any]]:
        if price <= 0:
            return None
        vol_pts = min(32.0, max(0.0, vol_ratio) * 14.0)

        confluences: List[str] = []
        for r_lbl, r_px in refs:
            if r_lbl in exclude_tags or r_px <= 0:
                continue
            if abs(r_px - price) / max(0.01, price) <= 0.018:
                if r_lbl not in confluences:
                    confluences.append(r_lbl)
        conf_pts = min(28.0, len(confluences) * 9.5)

        touches = 0
        if kind in ("VAL", "HVN"):
            for i_b in range(len(lows)):
                if lows[i_b] <= price * 1.015 and lows[i_b] >= price * 0.975 and closes_r[i_b] >= price * 0.992:
                    touches += 1
        else:
            for i_b in range(len(lows)):
                rej = highs[i_b] >= price * 0.985 and highs[i_b] <= price * 1.025 and closes_r[i_b] <= price * 1.008
                sup = lows[i_b] <= price * 1.015 and lows[i_b] >= price * 0.975 and closes_r[i_b] >= price * 0.992
                if rej or sup:
                    touches += 1
        touch_pts = min(22.0, touches * 6.0)

        if kind in ("VAL", "HVN"):
            delta_pts = 10.0 if delta_pct >= 15.0 else (7.0 if delta_pct >= 5.0 else (4.0 if delta_pct >= -5.0 else 1.5))
        else:
            ad = abs(delta_pct)
            delta_pts = 9.0 if ad >= 15.0 else (6.0 if ad >= 5.0 else 3.5)

        if kind in ("VAH", "VAL"):
            edge_pts = min(8.0, max(0.0, dropoff_ratio) * 3.5)
        else:
            edge_pts = min(8.0, max(0.0, (vol_ratio - 1.15) * 6.5))

        score = int(round(max(15.0, min(100.0, vol_pts + conf_pts + touch_pts + delta_pts + edge_pts))))
        tier = "FORTRESS" if score >= 78 else ("STRONG" if score >= 60 else ("MODERATE" if score >= 42 else "WEAK"))
        thickness = 3.0 if score >= 78 else (2.2 if score >= 60 else (1.5 if score >= 42 else 1.0))

        conf_str = f" · {', '.join(confluences[:3])} Confluence" if confluences else ""
        reason = (
            f"{tier} {score}/100 · {vol_ratio:.1f}x Vol · {touches}x Tested"
            f"{conf_str} · {delta_pct:+.0f}% Delta"
        )
        return {
            "kind": kind,
            "price": round(price, 2),
            "score": score,
            "tier": tier,
            "thickness": thickness,
            "vol_ratio": round(vol_ratio, 2),
            "delta_pct": round(delta_pct, 1),
            "touches": int(touches),
            "confluences": confluences[:3],
            "reason": reason,
        }

    vah_s = _eval_level(
        "VAH",
        _sf(vp21.get("vah"), 0.0),
        _sf(vp21.get("vah_vol_ratio"), 0.8),
        _sf(vp21.get("vah_delta_pct"), 0.0),
        _sf(vp21.get("vah_dropoff_ratio"), 1.0),
        ("21D VAH",),
    )
    val_s = _eval_level(
        "VAL",
        _sf(vp21.get("val"), 0.0),
        _sf(vp21.get("val_vol_ratio"), 0.8),
        _sf(vp21.get("val_delta_pct"), 0.0),
        _sf(vp21.get("val_dropoff_ratio"), 1.0),
        ("21D VAL",),
    )

    for vp_hz in (vp21, vp63, vp_ytd, vp252):
        for hn in (vp_hz.get("hvns") or []):
            ev = _eval_level(
                "HVN",
                _sf(hn.get("price"), 0.0),
                _sf(hn.get("ratio_to_mean"), 1.35),
                _sf(hn.get("delta_pct"), 0.0),
                1.0,
                ("63D HVN",) if vp_hz is vp63 else (),
            )
            if ev:
                hn["score"] = ev["score"]
                hn["tier"] = ev["tier"]
                hn["touches"] = ev["touches"]
                hn["confluences"] = ev["confluences"]
                hn["reason"] = ev["reason"]

    scored_hvns = [
        _eval_level(
            "HVN",
            _sf(hn.get("price"), 0.0),
            _sf(hn.get("ratio_to_mean"), 1.35),
            _sf(hn.get("delta_pct"), 0.0),
            1.0,
            ("63D HVN",),
        )
        for hn in (vp63.get("hvns") or vp21.get("hvns") or [])
    ]
    scored_hvns = [x for x in scored_hvns if x is not None]
    hvn_top = None
    if scored_hvns:
        hvn_top = max(
            scored_hvns,
            key=lambda x: (x["score"], -abs(x["price"] - close_p) / max(0.01, close_p)),
        )

    return {
        "vah": vah_s,
        "val": val_s,
        "hvn": hvn_top,
        "hvns_scored": scored_hvns,
    }


def classify_amt_setup(
    ticker: str,
    df: pd.DataFrame,
    multi_vp: Dict[str, Any],
    tpo_data: Optional[Dict[str, Any]] = None,
    live_bar: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Scores Auction Market Theory conviction (0-100), detects vetoes & builds Trade Plan."""
    n = len(df)
    curr = df.iloc[-1]
    prev = df.iloc[-2] if n >= 2 else curr

    daily_close = float(curr["Close"])
    open_p = float(curr["Open"])
    high_p = float(curr["High"])
    low_p = float(curr["Low"])
    vol_curr = _sf(curr["Volume"], 0.0)
    prev_close = float(prev["Close"])

    is_live_price = False
    live_time = None
    last_daily_date = pd.Timestamp(df["Date"].iloc[-1]).date() if "Date" in df.columns else None
    active_td = market_hours.active_trade_date_et() if market_hours else dt.datetime.now(ET_TZ).date()

    live_px = _sf((live_bar or {}).get("price"), 0.0)
    if live_px <= 0 and tpo_data:
        live_px = _sf(tpo_data.get("close"), 0.0)
    if live_px > 0:
        close_p = live_px
        high_p = max(high_p, _sf((live_bar or {}).get("high"), live_px), _sf((tpo_data or {}).get("high"), live_px))
        low_p = min(low_p, _sf((live_bar or {}).get("low"), live_px), _sf((tpo_data or {}).get("low"), live_px))
        ref_close = prev_close if (last_daily_date is not None and last_daily_date >= active_td) else daily_close
        pct_chg = ((close_p - ref_close) / max(0.01, ref_close)) * 100.0
        is_live_price = True
        live_time = (live_bar or {}).get("time") or (tpo_data or {}).get("date")
    else:
        close_p = daily_close
        pct_chg = ((close_p - prev_close) / max(0.01, prev_close)) * 100.0

    spread = max(1e-6, high_p - low_p)
    clv = max(0.0, min(1.0, (close_p - low_p) / spread))
    upper_wick_pct = ((high_p - max(open_p, close_p)) / spread) * 100.0

    closes = df["Close"].astype(float)
    sma20 = float(closes.rolling(20, min_periods=5).mean().iloc[-1])
    sma50 = float(closes.rolling(50, min_periods=10).mean().iloc[-1])
    avg_vol_50 = float(df["Volume"].rolling(50, min_periods=10).mean().iloc[-1])
    avg_vol_20 = float(df["Volume"].rolling(20, min_periods=5).mean().iloc[-1])
    rvol = vol_curr / max(1.0, avg_vol_20)
    dollar_vol_m = (close_p * avg_vol_50) / 1e6

    tr = np.maximum(
        df["High"].values - df["Low"].values,
        np.maximum(
            np.abs(df["High"].values - np.roll(df["Close"].values, 1)),
            np.abs(df["Low"].values - np.roll(df["Close"].values, 1)),
        ),
    )
    atr20 = float(pd.Series(tr[1:] if len(tr) > 1 else tr).rolling(20, min_periods=5).mean().iloc[-1])
    atr20 = max(close_p * 0.005, atr20)

    horizons = multi_vp.get("horizons") or {}
    vp5 = horizons.get("5D") or {}
    vp21 = horizons.get("21D") or {}
    vp63 = horizons.get("63D") or {}
    vp252 = horizons.get("252D") or {}

    vah_21 = _sf(vp21.get("vah"), close_p)
    val_21 = _sf(vp21.get("val"), close_p)
    poc_21 = _sf(vp21.get("poc"), close_p)
    vah_63 = _sf(vp63.get("vah"), close_p)
    val_63 = _sf(vp63.get("val"), close_p)
    poc_63 = _sf(vp63.get("poc"), close_p)
    vah_5 = _sf(vp5.get("vah"), close_p)
    val_5 = _sf(vp5.get("val"), close_p)
    poc_5 = _sf(vp5.get("poc"), close_p)

    va_mig = str(multi_vp.get("va_migration_state") or "BALANCED_COIL")
    consec_hi = _si(multi_vp.get("consecutive_higher_va_days"), 0)
    consec_lo = _si(multi_vp.get("consecutive_lower_va_days"), 0)
    poc_5d_shift = _sf(multi_vp.get("poc_5d_shift_pct"), 0.0)
    poc_21d_shift = _sf(multi_vp.get("poc_21d_shift_pct"), 0.0)
    naked_vpocs = multi_vp.get("naked_vpocs") or []
    hvn_wall = multi_vp.get("overhead_hvn_wall")
    level_strength = _score_structural_levels(df, multi_vp, sma50, close_p)

    # 1. Trap & Exhaustion Veto Detection
    vetoes: List[str] = []
    # Failed Auction VAH Trap: pierced 21D or 63D VAH and rejected back inside VA on elevated vol
    pierced_vah = (high_p > vah_21 * 1.004 and close_p < vah_21 * 0.998) or (
        high_p > vah_63 * 1.004 and close_p < vah_63 * 0.998
    )
    if pierced_vah and clv <= 0.35 and rvol >= 1.25:
        vetoes.append("FAILED_AUCTION_VAH_TRAP")

    # Prominent / Flat POC Snapback Risk: >= 2.2x ATR above flat 21D POC
    atr_from_poc21 = (close_p - poc_21) / max(0.01, atr20)
    if atr_from_poc21 >= 2.2 and abs(poc_21d_shift) <= 0.4 and va_mig != "MIGRATING_HIGHER":
        vetoes.append("PROMINENT_POC_SNAPBACK")

    if hvn_wall:
        vetoes.append("OVERHEAD_HVN_WALL")

    if va_mig == "MIGRATING_LOWER" and close_p < val_21:
        vetoes.append("VA_MIGRATING_LOWER")

    # 2. Structural Signal Checks
    # Balance Breakout into LVN: breaks 21D VAH (or 63D VAH) with firm close
    broke_vah_21 = close_p >= vah_21 * 1.001 and (
        prev_close <= vah_21 * 1.005 or df["Low"].iloc[-3:].min() <= vah_21 * 1.01
    )
    near_lvn = any(abs(close_p - _sf(lv.get("price"))) / max(0.01, close_p) <= 0.025 for lv in (vp63.get("lvns") or vp21.get("lvns") or []))

    # HVN / VAH Pullback Support vs HVN / VAL Lower Support Pullback
    upper_hvn_levels = [vah_21, vah_63] + [_sf(h.get("price")) for h in (vp63.get("hvns") or []) if _sf(h.get("price")) >= poc_21]
    vah_pullback_hit = any((h > 0 and h * 0.985 <= low_p <= h * 1.015 and close_p >= h * 0.995) for h in upper_hvn_levels)

    lower_hvn_levels = [val_21, val_63] + [_sf(h.get("price")) for h in (vp63.get("hvns") or []) if _sf(h.get("price")) < poc_21]
    val_hits = [lv for lv in lower_hvn_levels if (lv > 0 and lv * 0.985 <= low_p <= lv * 1.015 and close_p >= lv * 0.992)]
    val_pullback_hit = len(val_hits) > 0
    val_pullback_anchor = min(val_hits) if val_hits else val_21

    # Look Below VAL & Reclaim (Failed Downside Auction)
    last3_low = float(df["Low"].iloc[-min(3, n):].min())
    failed_down_reclaim = (
        (last3_low < val_21 * 0.996 and close_p > val_21 * 1.002 and clv >= 0.55)
        or (last3_low < val_5 * 0.996 and close_p > val_5 * 1.002 and clv >= 0.58)
    )

    # Double Distribution B-Shape LVN Reclaim
    b_shape_reclaim = False
    b_lvn_target = None
    for vp_chk in (vp21, vp63):
        if vp_chk.get("shape") == "B_SHAPE" and vp_chk.get("lvns"):
            mid_lvn = _sf(vp_chk["lvns"][0].get("price"), 0.0)
            if mid_lvn > 0 and last3_low <= mid_lvn * 1.01 and close_p >= mid_lvn and clv >= 0.50:
                b_shape_reclaim = True
                b_lvn_target = _sf((vp_chk.get("hvns") or [{}])[-1].get("price"), vah_21)
                break

    # Naked VPOC overhead magnet (-4.0% to -0.3% below overhead nVPOC)
    overhead_nvpocs = [nv for nv in naked_vpocs if nv["side"] == "ABOVE" and 0.3 <= nv["dist_pct"] <= 5.5]
    top_nvpoc = overhead_nvpocs[0] if overhead_nvpocs else None

    # 3. Assign Primary Playbook
    if "FAILED_AUCTION_VAH_TRAP" in vetoes or "VA_MIGRATING_LOWER" in vetoes:
        playbook_key = "TRAP_DISTRIBUTION"
        playbook_label = "Trap / Distribution Warning"
        bias = "BEARISH"
    elif broke_vah_21 and (clv >= 0.55 or rvol >= 1.1) and va_mig in ("MIGRATING_HIGHER", "OVERLAPPING_HIGHER", "BALANCED_COIL"):
        playbook_key = "BALANCE_BREAKOUT_LVN"
        playbook_label = "Balance Breakout (LVN)"
        bias = "BULLISH"
    elif (consec_hi >= 2 or va_mig == "MIGRATING_HIGHER") and close_p >= min(poc_21, val_5) and close_p >= sma20 * 0.99:
        playbook_key = "VA_MIGRATION_TREND"
        playbook_label = "Higher VA Migration Trend"
        bias = "BULLISH"
    elif b_shape_reclaim:
        playbook_key = "DOUBLE_DIST_LVN_RECLAIM"
        playbook_label = "B-Shape LVN Reclaim"
        bias = "BULLISH"
    elif failed_down_reclaim and close_p >= sma50 * 0.96:
        playbook_key = "FAILED_AUCTION_RECLAIM"
        playbook_label = "Failed Auction Reclaim"
        bias = "BULLISH"
    elif vah_pullback_hit and close_p >= sma50 and clv >= 0.45:
        playbook_key = "HVN_VAH_PULLBACK"
        playbook_label = "HVN / VAH Pullback"
        bias = "BULLISH"
    elif val_pullback_hit and close_p >= sma50 * 0.95 and clv >= 0.45 and va_mig != "MIGRATING_LOWER":
        playbook_key = "HVN_VAL_PULLBACK"
        playbook_label = "HVN / VAL Pullback"
        bias = "BULLISH"
    elif top_nvpoc and close_p >= val_21 and va_mig != "MIGRATING_LOWER":
        playbook_key = "NVPO_REPAIR_MAGNET"
        playbook_label = "Naked VPOC Magnet"
        bias = "BULLISH"
    else:
        playbook_key = "BALANCE_WATCH"
        playbook_label = "Balanced Value Watch"
        bias = "NEUTRAL"

    # 4. Score Breakdown (0 - 100)
    # A. Value Area Migration & Acceptance (0-30)
    va_pts = 8
    if va_mig == "MIGRATING_HIGHER":
        va_pts = 24
    elif va_mig == "OVERLAPPING_HIGHER":
        va_pts = 18
    elif va_mig == "BALANCED_COIL":
        va_pts = 12
    elif va_mig == "OVERLAPPING_LOWER":
        va_pts = 5
    else:
        va_pts = 0
    if close_p >= vah_21:
        va_pts += 4
    elif close_p >= poc_21:
        va_pts += 2
    if consec_hi >= 3:
        va_pts += 2
    va_pts = min(30, va_pts)

    # B. Volume Profile Structure & POC Alignment (0-25)
    vp_pts = 8
    sh21 = vp21.get("shape", "D_SHAPE")
    if sh21 == "P_SHAPE":
        vp_pts += 7
    elif sh21 == "B_SHAPE" and b_shape_reclaim:
        vp_pts += 6
    elif sh21 == "D_SHAPE" and broke_vah_21:
        vp_pts += 6
    elif sh21 == "ELONGATED_TREND" and close_p >= poc_21:
        vp_pts += 5
    elif sh21 == "b_SHAPE":
        vp_pts -= 2

    if poc_5d_shift >= 0.4:
        vp_pts += 5
    elif poc_5d_shift > 0:
        vp_pts += 3
    if close_p >= poc_63 and close_p >= poc_21:
        vp_pts += 5
    elif close_p >= poc_21:
        vp_pts += 2
    if near_lvn and broke_vah_21:
        vp_pts += 2
    active_lvl = level_strength.get("val") if playbook_key == "HVN_VAL_PULLBACK" else (level_strength.get("vah") if playbook_key == "HVN_VAH_PULLBACK" else level_strength.get("hvn"))
    if active_lvl:
        if active_lvl.get("tier") == "FORTRESS":
            vp_pts += 3
        elif active_lvl.get("tier") == "STRONG":
            vp_pts += 1
    vp_pts = max(0, min(25, vp_pts))

    # C. Price Action, Liquidity & Trend Alignment (0-25)
    pa_pts = 5
    if close_p > sma20 and sma20 > sma50:
        pa_pts += 7
    elif close_p > sma50:
        pa_pts += 4
    if rvol >= 1.4 and clv >= 0.65:
        pa_pts += 8
    elif rvol >= 1.1 and clv >= 0.55:
        pa_pts += 5
    elif clv >= 0.55:
        pa_pts += 3
    if dollar_vol_m >= 100.0:
        pa_pts += 5
    elif dollar_vol_m >= 30.0:
        pa_pts += 3
    pa_pts = min(25, pa_pts)

    # D. TPO / Playbook Edge (0-20)
    tpo_pts = 8
    if playbook_key in ("BALANCE_BREAKOUT_LVN", "VA_MIGRATION_TREND"):
        tpo_pts = 16
    elif playbook_key in ("HVN_VAH_PULLBACK", "HVN_VAL_PULLBACK", "FAILED_AUCTION_RECLAIM", "DOUBLE_DIST_LVN_RECLAIM"):
        tpo_pts = 14
    elif playbook_key == "NVPO_REPAIR_MAGNET":
        tpo_pts = 12
    elif playbook_key == "TRAP_DISTRIBUTION":
        tpo_pts = 2

    if tpo_data:
        if tpo_data.get("intraday_poc_migration") == "MIGRATING_UP":
            tpo_pts += 2
        if tpo_data.get("eighty_pct_rule") == "ACTIVE_LONG":
            tpo_pts += 2
        if tpo_data.get("buying_tail") and close_p >= tpo_data.get("tpo_poc", 0):
            tpo_pts += 2
        if tpo_data.get("eighty_pct_rule") == "ACTIVE_SHORT" or tpo_data.get("selling_tail"):
            tpo_pts -= 3
    tpo_pts = max(0, min(20, tpo_pts))

    penalty = 0
    if "FAILED_AUCTION_VAH_TRAP" in vetoes:
        penalty -= 24
    if "VA_MIGRATING_LOWER" in vetoes:
        penalty -= 18
    if "PROMINENT_POC_SNAPBACK" in vetoes:
        penalty -= 10
    if "OVERHEAD_HVN_WALL" in vetoes:
        penalty -= 8

    # Enforce Intraday TPO / Session VA Conflict Veto when daily structure reads bullish
    daily_sv, d_tval, d_tvah, d_yval, d_yvah = _compute_daily_session_va_vs_prev(df)
    tpo_va_vs_prev = str((tpo_data or {}).get("va_vs_prev") or "")
    if tpo_data and tpo_va_vs_prev and tpo_va_vs_prev != "NEUTRAL":
        session_va_vs_prev = tpo_va_vs_prev
        session_va_source = "TPO_30M"
    else:
        session_va_vs_prev = daily_sv
        session_va_source = "DAILY_CORE"

    va_timeframe_conflict = False
    tpo_conflict_reason = None
    if bias == "BULLISH":
        if tpo_data:
            conflict_reasons: List[str] = []
            eighty = tpo_data.get("eighty_pct_rule")
            open_t = tpo_data.get("open_type")
            ext_dir = tpo_data.get("range_ext_dir")
            sell_t = bool(tpo_data.get("selling_tail"))
            intraday_poc_mig = str(tpo_data.get("intraday_poc_migration") or "")
            pc = tpo_data.get("participant_control") or {}
            otf_state = str(pc.get("control_state") or "")
            otf_dir = str(pc.get("otf_direction") or "")
            rf = _si(pc.get("rotation_factor"), 0)

            if eighty == "ACTIVE_SHORT":
                conflict_reasons.append("80% Rule Short")
            if open_t == "OPEN_REJECTION_REVERSE" and ext_dir == "DOWN":
                conflict_reasons.append("ORR Down")
            if sell_t and ext_dir == "DOWN":
                conflict_reasons.append("Selling Tail + Downside IB Ext")
            if tpo_va_vs_prev == "LOWER_GAP":
                conflict_reasons.append(
                    f"Today TPO VA Gapped Lower (${_sf(tpo_data.get('tpo_val')):.2f}–${_sf(tpo_data.get('tpo_vah')):.2f})"
                )
            elif tpo_va_vs_prev == "LOWER" and (
                intraday_poc_mig == "MIGRATING_DOWN" or clv < 0.42 or otf_state == "OTF_SELLERS" or rf <= -4
            ):
                conflict_reasons.append(
                    f"Today TPO VA Shifted Lower (${_sf(tpo_data.get('tpo_val')):.2f}–${_sf(tpo_data.get('tpo_vah')):.2f})"
                )
            if intraday_poc_mig == "MIGRATING_DOWN" and (
                close_p < _sf(tpo_data.get("tpo_poc"), close_p) or clv < 0.40 or rf <= -4
            ):
                conflict_reasons.append("Intraday POC Migrating Down")
            if otf_state == "OTF_SELLERS" or (otf_dir == "BROKEN_DOWN" and rf <= -5):
                conflict_reasons.append(f"OTF Sellers / Broken Down (RF {rf})")

            if conflict_reasons:
                vetoes.append("INTRADAY_TPO_CONFLICT")
                penalty -= 22
                bias = "CAUTION"
                tpo_conflict_reason = "Intraday TPO Conflict: " + " + ".join(conflict_reasons)
                if va_mig in ("MIGRATING_HIGHER", "OVERLAPPING_HIGHER") and (
                    tpo_va_vs_prev in ("LOWER_GAP", "LOWER") or intraday_poc_mig == "MIGRATING_DOWN"
                ):
                    va_timeframe_conflict = True
        else:
            if daily_sv == "LOWER_GAP" or (
                daily_sv == "LOWER" and close_p < open_p and clv < 0.35 and close_p < poc_5
            ):
                vetoes.append("SESSION_VA_LOWER_CONFLICT")
                penalty -= 18
                bias = "CAUTION"
                tpo_conflict_reason = (
                    f"Today Session Value Shifted Lower ({daily_sv.replace('_', ' ')}) vs Prior Day "
                    f"while 5D VA is higher — wait for reclaim/stabilization."
                )
                if va_mig in ("MIGRATING_HIGHER", "OVERLAPPING_HIGHER"):
                    va_timeframe_conflict = True

    if playbook_key == "VA_MIGRATION_TREND" and va_timeframe_conflict:
        playbook_label = "Higher 5D VA · Today Value Lower (Caution)"

    amt_score = max(12, min(98, va_pts + vp_pts + pa_pts + tpo_pts + penalty))

    # 5. Exact Execution Trade Plan & 6-Point Checklist
    if bias == "BEARISH":
        entry_lo = round(close_p * 0.995, 2)
        entry_hi = round(max(close_p, vah_21) * 1.003, 2)
        stop_p = round(max(high_p, vah_21) * 1.012, 2)
        t1_p = round(min(poc_21, val_21 * 1.005), 2)
        t2_p = round(val_63 if val_63 < t1_p else t1_p * 0.96, 2)
        risk = max(0.01, stop_p - close_p)
        reward = max(0.01, close_p - t1_p)
        rr = round(reward / risk, 2)
        thesis = f"Auction rejection / lower value migration ({va_mig.replace('_', ' ').title()}). Avoid chasing longs until price reclaims ${vah_21:.2f} VAH."
    else:
        anchor_sup = max(val_5, poc_21) if close_p > poc_21 else val_21
        if playbook_key == "BALANCE_BREAKOUT_LVN":
            anchor_sup = max(vah_21 * 0.992, poc_5)
        elif playbook_key == "HVN_VAH_PULLBACK":
            anchor_sup = max(vah_21 * 0.99, poc_21)
        elif playbook_key == "HVN_VAL_PULLBACK":
            anchor_sup = min(val_pullback_anchor, val_21)
        elif playbook_key == "FAILED_AUCTION_RECLAIM":
            anchor_sup = min(val_21, last3_low)
        entry_lo = round(min(close_p, max(anchor_sup, close_p * 0.985)), 2)
        entry_hi = round(close_p * 1.006, 2)
        stop_raw = min(anchor_sup * 0.988, close_p - atr20 * 1.25)
        stop_p = round(max(close_p * 0.91, stop_raw), 2)
        risk = max(0.01, close_p - stop_p)

        # Targets: overhead nVPOC / IB 1.5x-2x / 1.8R & 3.0R measured move
        t1_cand = round(close_p + risk * 1.85, 2)
        if playbook_key == "HVN_VAL_PULLBACK" and poc_21 >= close_p * 1.018:
            t1_p = round(poc_21, 2)
        elif top_nvpoc and top_nvpoc["price"] > close_p * 1.015:
            t1_p = round(top_nvpoc["price"], 2)
        elif b_lvn_target and b_lvn_target > close_p * 1.015:
            t1_p = round(b_lvn_target, 2)
        else:
            t1_p = t1_cand
        t2_p = round(max(vah_21, t1_p * 1.025, close_p + risk * 3.1) if playbook_key == "HVN_VAL_PULLBACK" else max(t1_p * 1.025, close_p + risk * 3.1), 2)
        rr = round(max(0.1, (t1_p - close_p) / risk), 2)
        if va_timeframe_conflict:
            reclaim_px = round(_sf((tpo_data or {}).get("tpo_poc"), poc_5), 2)
            thesis = (
                f"⚠️ Multi-TF Value Conflict: 5D/21D swing VA is higher, but TODAY's value moved lower "
                f"({session_va_vs_prev.replace('_', ' ')}). Historical backtest shows elevated next-day undercut & drawdown — "
                f"wait for reclaim above ${reclaim_px:.2f} POC before entering longs."
            )
        else:
            thesis = (
                f"{playbook_label}: 21D VA ${val_21:.2f}–${vah_21:.2f} (POC ${poc_21:.2f}), "
                f"5D migration {poc_5d_shift:+.2f}%, shape {vp21.get('shape_label', 'D-Shape')}."
            )

    checklist = [
        {"label": "Value Area Migration Higher / Positive (5D & Today)", "pass": bool((va_mig in ("MIGRATING_HIGHER", "OVERLAPPING_HIGHER") or consec_hi >= 2) and not va_timeframe_conflict)},
        {"label": "Price Holding Above 21D Value Area POC", "pass": bool(close_p >= poc_21)},
        {"label": "5D POC Shifting Higher vs Prior Week", "pass": bool(poc_5d_shift > 0.0)},
        {"label": "Clean of Overhead HVN Supply Wall (<1.8%)", "pass": bool(not hvn_wall)},
        {"label": "No VAH Failed Auction / Snapback / TPO Conflict", "pass": bool("FAILED_AUCTION_VAH_TRAP" not in vetoes and "PROMINENT_POC_SNAPBACK" not in vetoes and "INTRADAY_TPO_CONFLICT" not in vetoes and "SESSION_VA_LOWER_CONFLICT" not in vetoes)},
        {"label": "Institutional Liquidity (>= 2M/d & >= $20M/d)", "pass": bool(avg_vol_50 >= 2_000_000 and dollar_vol_m >= 20.0)},
    ]

    # Compact 60D sparkline + 20-bin 63D histogram for fast card SVG
    sp_df = df.tail(60)
    sp_vp = compute_volume_profile(sp_df, bins=20, va_pct=0.70, include_bins=True) or {}
    options_data = _build_options_payload(ticker, close_p, va_mig, playbook_key, include_sweeps=False)
    avwap_21d_series = _calc_avwap_series(df.iloc[max(0, n - 21):])
    avwap_21d_val = round(float(avwap_21d_series[-1]), 2) if len(avwap_21d_series) else None

    dates_list = pd.to_datetime(df["Date"]).tolist()
    latest_yr_card = int(dates_list[-1].year) if dates_list else 2026
    ytd_i_card = next((i for i, d_v in enumerate(dates_list) if int(d_v.year) == latest_yr_card), 0)
    w63_s_card = max(0, n - 63)
    sub63_card = df.iloc[w63_s_card:]
    sw_lo_i_card = w63_s_card + int(np.argmin(sub63_card["Low"].astype(float).to_numpy()))
    sw_hi_i_card = w63_s_card + int(np.argmax(sub63_card["High"].astype(float).to_numpy()))
    max_vol_i_card = w63_s_card + int(np.argmax(sub63_card["Volume"].astype(float).to_numpy()))
    card_anchor_specs = [
        ("ytd", f"YTD ({latest_yr_card})", ytd_i_card, "#e879f9"),
        ("swing_low", "63D Swing Low", sw_lo_i_card, "#34d399"),
        ("swing_high", "63D Swing High", sw_hi_i_card, "#fb7185"),
        ("max_vol", "63D Max-Vol Bar", max_vol_i_card, "#fbbf24"),
        ("month_21d", "21D Anchor", max(0, n - 21), "#38bdf8"),
    ]
    card_avwap_entries: List[Dict[str, Any]] = []
    for ak, albl, aidx, acol in card_anchor_specs:
        if ak == "month_21d" and avwap_21d_val is not None:
            apx = avwap_21d_val
        else:
            s_av = _calc_avwap_series(df.iloc[max(0, min(n - 1, aidx)):])
            apx = round(float(s_av[-1]), 2) if len(s_av) else None
        if apx is not None:
            card_avwap_entries.append({
                "key": ak,
                "label": albl,
                "price": apx,
                "color": acol,
                "anchor_date": str(dates_list[max(0, min(n - 1, aidx))])[:10] if dates_list else None,
            })
    if tpo_data:
        if tpo_data.get("session_vwap") is not None:
            card_avwap_entries.append({
                "key": "session_vwap",
                "label": "Session VWAP",
                "price": tpo_data.get("session_vwap"),
                "color": "#14b8a6",
                "anchor_date": tpo_data.get("date"),
            })
        if tpo_data.get("wtd_avwap") is not None:
            card_avwap_entries.append({
                "key": "wtd_avwap",
                "label": "WTD AVWAP",
                "price": tpo_data.get("wtd_avwap"),
                "color": "#818cf8",
                "anchor_date": tpo_data.get("date"),
            })
    approaching_avwaps_card = _detect_approaching_avwaps(close_p, float(prev["Close"]), atr20, card_avwap_entries)
    sparkline = {
        "closes": [round(float(c), 2) for c in sp_df["Close"].tolist()],
        "vah": sp_vp.get("vah", vah_63),
        "poc": sp_vp.get("poc", poc_63),
        "val": sp_vp.get("val", val_63),
        "nvpoc": top_nvpoc["price"] if top_nvpoc else None,
        "bins": [
            {
                "mid": b["price_mid"],
                "pct": b["vol_pct"],
                "in_va": b["in_va"],
                "is_poc": b["is_poc"],
            }
            for b in (sp_vp.get("bins") or [])
        ],
    }

    return {
        "ticker": ticker,
        "price": round(close_p, 2),
        "is_live_price": bool(is_live_price),
        "live_time": live_time,
        "pct_change": round(pct_chg, 2),
        "avg_daily_vol_50d": int(round(avg_vol_50)),
        "dollar_vol_m": round(dollar_vol_m, 1),
        "rvol": round(rvol, 2),
        "net_delta_pct_21d": _sf(vp21.get("net_delta_pct"), 0.0),
        "poc_delta_pct_21d": _sf(vp21.get("poc_delta_pct"), 0.0),
        "atr20": round(atr20, 2),
        "atr_from_poc21": round(atr_from_poc21, 2),
        "sma20": round(sma20, 2),
        "sma50": round(sma50, 2),
        "amt_score": int(amt_score),
        "bias": bias,
        "playbook_key": playbook_key,
        "playbook_label": playbook_label,
        "tpo_conflict_reason": tpo_conflict_reason,
        "shape_21d": vp21.get("shape", "D_SHAPE"),
        "shape_21d_label": vp21.get("shape_label", "D-Shape (Balanced)"),
        "shape_63d": vp63.get("shape", "D_SHAPE"),
        "va_migration_state": va_mig,
        "session_va_vs_prev": session_va_vs_prev,
        "session_va_source": session_va_source,
        "va_timeframe_conflict": bool(va_timeframe_conflict),
        "consecutive_higher_va_days": consec_hi,
        "consecutive_lower_va_days": consec_lo,
        "poc_5d_shift_pct": round(poc_5d_shift, 2),
        "poc_21d_shift_pct": round(poc_21d_shift, 2),
        "levels_summary": {
            "5d": {"val": val_5, "poc": poc_5, "vah": vah_5},
            "21d": {"val": val_21, "poc": poc_21, "vah": vah_21},
            "63d": {"val": val_63, "poc": poc_63, "vah": vah_63},
            "252d": {
                "val": _sf(vp252.get("val"), val_63),
                "poc": _sf(vp252.get("poc"), poc_63),
                "vah": _sf(vp252.get("vah"), vah_63),
            },
        },
        "lvns_63d": [round(_sf(lv.get("price")), 2) for lv in (vp63.get("lvns") or [])[:3]],
        "naked_vpocs": naked_vpocs,
        "overhead_hvn_wall": hvn_wall,
        "vetoes": vetoes,
        "has_tpo": bool(tpo_data),
        "tpo_summary": {
            "date": tpo_data.get("date"),
            "day_type": tpo_data.get("day_type"),
            "open_type": tpo_data.get("open_type"),
            "open_type_detail": tpo_data.get("open_type_detail"),
            "tpo_poc": tpo_data.get("tpo_poc"),
            "tpo_vah": tpo_data.get("tpo_vah"),
            "tpo_val": tpo_data.get("tpo_val"),
            "vol_poc": tpo_data.get("vol_poc"),
            "ib_high": tpo_data.get("ib_high"),
            "ib_low": tpo_data.get("ib_low"),
            "ib_vs_atr": tpo_data.get("ib_vs_atr"),
            "range_ext_dir": tpo_data.get("range_ext_dir"),
            "poor_high": tpo_data.get("poor_high"),
            "poor_low": tpo_data.get("poor_low"),
            "weak_high": tpo_data.get("weak_high"),
            "weak_low": tpo_data.get("weak_low"),
            "high_auction_status": tpo_data.get("high_auction_status"),
            "low_auction_status": tpo_data.get("low_auction_status"),
            "session_halfback": tpo_data.get("session_halfback"),
            "week_high": tpo_data.get("week_high"),
            "week_low": tpo_data.get("week_low"),
            "session_vwap": tpo_data.get("session_vwap"),
            "wtd_avwap": tpo_data.get("wtd_avwap"),
            "anomaly_count": _si(tpo_data.get("anomaly_count"), 0),
            "top_anomalies": [
                {
                    "type": a.get("type"),
                    "badge": a.get("badge"),
                    "label": a.get("label"),
                    "price": a.get("price"),
                    "side": a.get("side"),
                    "severity": a.get("severity"),
                    "evidence_tag": a.get("evidence_tag"),
                    "why_anomaly": a.get("why_anomaly"),
                    "auction_implication": a.get("auction_implication"),
                }
                for a in sorted(
                    (tpo_data.get("anomalies") or []),
                    key=lambda a: 0 if a.get("severity") == "HIGH" else 1,
                )[:3]
            ],
            "tpo_tick_size": tpo_data.get("tpo_tick_size"),
            "buying_tail": tpo_data.get("buying_tail"),
            "selling_tail": tpo_data.get("selling_tail"),
            "single_print_count": len(tpo_data.get("single_prints") or []),
            "eighty_pct_rule": tpo_data.get("eighty_pct_rule"),
            "intraday_poc_migration": tpo_data.get("intraday_poc_migration"),
            "va_vs_prev": tpo_data.get("va_vs_prev"),
            "naked_tpoc_count": len(tpo_data.get("naked_tpocs") or []),
            "control_state": (tpo_data.get("participant_control") or {}).get("control_state"),
            "control_short": (tpo_data.get("participant_control") or {}).get("control_short"),
            "control_label": (tpo_data.get("participant_control") or {}).get("control_label"),
            "otf_confidence": (tpo_data.get("participant_control") or {}).get("otf_confidence"),
            "otf_direction": (tpo_data.get("participant_control") or {}).get("otf_direction"),
            "otf_streak_periods": (tpo_data.get("participant_control") or {}).get("otf_streak_periods"),
            "otf_streak_span": (tpo_data.get("participant_control") or {}).get("otf_streak_span"),
            "otf_invalidation_price": (tpo_data.get("participant_control") or {}).get("otf_invalidation_price"),
            "rotation_factor": (tpo_data.get("participant_control") or {}).get("rotation_factor"),
            "activity_type": (tpo_data.get("participant_control") or {}).get("activity_type"),
            "drivers": (tpo_data.get("participant_control") or {}).get("drivers") or [],
        } if tpo_data else None,
        "trade_plan": {
            "entry_zone": f"${entry_lo:.2f} – ${entry_hi:.2f}",
            "entry_low": entry_lo,
            "entry_high": entry_hi,
            "invalidation_stop": stop_p,
            "target_1": t1_p,
            "target_2": t2_p,
            "risk_reward_ratio": rr,
            "playbook_thesis": thesis,
        },
        "amt_checklist": checklist,
        "is_vah_pullback": bool(vah_pullback_hit and close_p >= sma50 * 0.98 and clv >= 0.42),
        "is_val_pullback": bool(val_pullback_hit and close_p >= sma50 * 0.94 and clv >= 0.42 and va_mig != "MIGRATING_LOWER"),
        "level_strength": level_strength,
        "avwap_21d": avwap_21d_val,
        "approaching_avwaps": approaching_avwaps_card[:3],
        "nearest_avwap": approaching_avwaps_card[0] if approaching_avwaps_card else None,
        "options_data": options_data,
        "sparkline": sparkline,
    }


# ==============================================================================
# 5. SCREENER & SINGLE-TICKER ENTRYPOINTS
# ==============================================================================
def _load_single_ticker_daily(ticker: str, lookback_days: int = 270) -> pd.DataFrame:
    sym = ticker.upper().strip()
    if os.path.exists(LAKEHOUSE_PATH):
        try:
            con = duckdb.connect()
            q = f"""
                SELECT Date, Open, High, Low, Close, Volume
                FROM '{LAKEHOUSE_PATH}'
                WHERE Ticker = ?
                ORDER BY Date DESC
                LIMIT {lookback_days}
            """
            df = con.execute(q, [sym]).df()
            con.close()
            if df is not None and len(df) >= 30:
                df["Date"] = pd.to_datetime(df["Date"]).dt.tz_localize(None)
                return df.sort_values("Date").dropna(subset=["Close", "High", "Low"]).reset_index(drop=True)
        except Exception:
            pass

    try:
        t = yf.Ticker(sym)
        df = t.history(period="400d", interval="1d")
        if df is not None and len(df) >= 25:
            df = df.reset_index()
            df["Date"] = pd.to_datetime(df["Date"]).dt.tz_localize(None)
            df = df.sort_values("Date").dropna(subset=["Close", "High", "Low"]).reset_index(drop=True)
            return df[["Date", "Open", "High", "Low", "Close", "Volume"]].tail(lookback_days).reset_index(drop=True)
    except Exception:
        pass
    return pd.DataFrame()


def run_market_profile_screener(force_refresh: bool = False) -> Dict[str, Any]:
    """
    Bulk-loads top 350 liquid stocks (>=2M/d & >=$10) + core ETFs from DuckDB,
    computes multi-horizon Volume Profile & AMT setups, enriches top 25 with
    live 30m TPO Market Profile telemetry, and caches JSON outputs atomically.
    """
    now_et = dt.datetime.now(ET_TZ)
    is_open = bool(market_hours.is_23x5_session_open(now_et)) if market_hours else False
    eff_ttl = 300 if is_open else CACHE_TTL_SECONDS

    if not force_refresh and os.path.exists(OUT_DATA_JSON):
        cached = _read_json(OUT_DATA_JSON)
        if cached and cached.get("schema_version") == SCHEMA_VERSION:
            cache_mtime = os.path.getmtime(OUT_DATA_JSON)
            lh_mtime = os.path.getmtime(LAKEHOUSE_PATH) if os.path.exists(LAKEHOUSE_PATH) else 0.0
            if (time.time() - cache_mtime) < eff_ttl and cache_mtime >= lh_mtime:
                return cached

    t0 = time.time()
    if not os.path.exists(LAKEHOUSE_PATH):
        return {"error": "Lakehouse daily_ohlcv.parquet not found.", "stocks": []}

    con = duckdb.connect()
    etf_sql = ", ".join(f"'{e}'" for e in CORE_ETFS)
    q = f"""
        WITH ranked AS (
            SELECT
                Ticker,
                Date,
                Open,
                High,
                Low,
                Close,
                Volume,
                ROW_NUMBER() OVER (PARTITION BY Ticker ORDER BY Date DESC) AS rn
            FROM '{LAKEHOUSE_PATH}'
        ),
        liq AS (
            SELECT
                Ticker,
                AVG(Volume) AS avg_vol,
                AVG(Close) AS avg_close,
                AVG(Close * Volume) AS avg_dvol
            FROM ranked
            WHERE rn <= 50
            GROUP BY Ticker
            HAVING (AVG(Volume) >= 2000000 AND AVG(Close) >= 10.0) OR Ticker IN ({etf_sql})
            ORDER BY avg_dvol DESC
            LIMIT {MAX_UNIVERSE_STOCKS}
        )
        SELECT r.Ticker, r.Date, r.Open, r.High, r.Low, r.Close, r.Volume
        FROM ranked r
        INNER JOIN liq l ON r.Ticker = l.Ticker
        WHERE r.rn <= 260
        ORDER BY r.Ticker, r.Date ASC
    """
    bulk_df = con.execute(q).df()
    con.close()

    if bulk_df is None or bulk_df.empty:
        return {"error": "No liquid stocks found in DuckDB lakehouse.", "stocks": []}

    bulk_df["Date"] = pd.to_datetime(bulk_df["Date"]).dt.tz_localize(None)

    live_map = _load_live_prices_map()
    prelim_items: List[Tuple[str, pd.DataFrame, Dict[str, Any], Dict[str, Any]]] = []
    for sym, grp in bulk_df.groupby("Ticker", sort=False):
        gdf = grp.dropna(subset=["Open", "High", "Low", "Close", "Volume"]).reset_index(drop=True)
        if len(gdf) < 30:
            continue
        sym_s = str(sym)
        mvp = analyze_multi_horizon_vp(gdf, include_full_bins=False)
        res = classify_amt_setup(sym_s, gdf, mvp, tpo_data=None, live_bar=live_map.get(sym_s))
        prelim_items.append((sym_s, gdf, mvp, res))

    # Rank by AMT score & enrich top N with live 30m TPO Market Profile
    prelim_items.sort(key=lambda x: (x[3]["amt_score"], x[3]["dollar_vol_m"]), reverse=True)
    top_syms = [x[0] for x in prelim_items[:TOP_TPO_ENRICH_COUNT]]
    bars_30m_map = _fetch_batched_30m_bars(top_syms, days_back=12)

    stocks: List[Dict[str, Any]] = []
    for sym, gdf, mvp, res in prelim_items:
        b30 = bars_30m_map.get(sym)
        if b30 is not None and not b30.empty:
            tpo = compute_tpo_market_profile(sym, sessions=6, bars_et=b30, daily_atr20=res["atr20"], daily_df=gdf, include_sub_bars=False)
            if tpo:
                res = classify_amt_setup(sym, gdf, mvp, tpo_data=tpo, live_bar=live_map.get(sym))
        stocks.append(res)

    stocks.sort(key=lambda x: (x["amt_score"], x["dollar_vol_m"]), reverse=True)

    # Market-wide AMT Breadth Posture
    total_n = max(1, len(stocks))
    higher_va_cnt = sum(1 for s in stocks if s["va_migration_state"] in ("MIGRATING_HIGHER", "OVERLAPPING_HIGHER"))
    above_vah_cnt = sum(1 for s in stocks if s["price"] >= (s["levels_summary"]["21d"]["vah"]))
    shape_counts: Dict[str, int] = {}
    playbook_counts: Dict[str, int] = {}
    for s in stocks:
        sh = s["shape_21d"]
        shape_counts[sh] = shape_counts.get(sh, 0) + 1
        pk = s["playbook_key"]
        playbook_counts[pk] = playbook_counts.get(pk, 0) + 1

    tpo_signal_cnt = sum(
        1 for s in stocks
        if s.get("has_tpo") and (
            (s.get("tpo_summary") or {}).get("eighty_pct_rule") in ("ACTIVE_LONG", "ACTIVE_SHORT")
            or (s.get("tpo_summary") or {}).get("intraday_poc_migration") == "MIGRATING_UP"
            or (s.get("tpo_summary") or {}).get("single_print_count", 0) > 0
            or (s.get("tpo_summary") or {}).get("poor_high")
        )
    )
    trap_cnt = sum(1 for s in stocks if s.get("vetoes"))

    pct_higher_va = round((higher_va_cnt / total_n) * 100.0, 1)
    pct_above_21d_vah = round((above_vah_cnt / total_n) * 100.0, 1)

    if pct_higher_va >= 55.0:
        regime = "EXPANSIVE_IMBALANCE_BULL"
        regime_label = "Institutional Risk-On Imbalance (Higher Value)"
    elif pct_higher_va >= 38.0:
        regime = "ROTATIONAL_SELECTIVE"
        regime_label = "Rotational Auction (Selective Breakouts & HVN Pullbacks)"
    else:
        regime = "BALANCED_DEFENSIVE"
        regime_label = "Balanced / Defensive Auction (Favor Failed Auctions & Tight Stops)"

    otf_buyers_cnt = sum(
        1 for s in stocks
        if s.get("has_tpo") and (s.get("tpo_summary") or {}).get("control_state") == "OTF_BUYERS"
    )
    otf_sellers_cnt = sum(
        1 for s in stocks
        if s.get("has_tpo") and (s.get("tpo_summary") or {}).get("control_state") == "OTF_SELLERS"
    )
    day_traders_cnt = sum(
        1 for s in stocks
        if s.get("has_tpo") and (s.get("tpo_summary") or {}).get("control_state") == "DAY_TRADERS"
    )

    payload = _sanitize_json({
        "schema_version": SCHEMA_VERSION,
        "last_updated": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "generation_sec": round(time.time() - t0, 2),
        "universe_count": len(stocks),
        "tpo_enriched_count": sum(1 for s in stocks if s.get("has_tpo")),
        "posture": {
            "regime": regime,
            "regime_label": regime_label,
            "pct_higher_va": pct_higher_va,
            "pct_above_21d_vah": pct_above_21d_vah,
            "higher_va_count": higher_va_cnt,
            "above_21d_vah_count": above_vah_cnt,
            "balance_breakout_count": playbook_counts.get("BALANCE_BREAKOUT_LVN", 0),
            "tpo_anomaly_count": tpo_signal_cnt,
            "trap_count": trap_cnt,
            "otf_buyers_count": otf_buyers_cnt,
            "otf_sellers_count": otf_sellers_cnt,
            "day_traders_count": day_traders_cnt,
            "shape_counts": shape_counts,
            "playbook_counts": playbook_counts,
        },
        "stocks": stocks,
    })

    _atomic_write_json(OUT_DATA_JSON, payload)
    _atomic_write_json(OUT_PUBLIC_JSON, payload)
    print(
        f"[Market Profile Engine] Scanned {len(stocks)} liquid stocks ({payload['tpo_enriched_count']} live 30m TPO) "
        f"in {payload['generation_sec']}s | Higher VA {pct_higher_va}% | Breakouts {playbook_counts.get('BALANCE_BREAKOUT_LVN', 0)}"
    )
    return payload


def get_detailed_stock_market_profile(ticker: str, tick_mult: float = 1.0, force_refresh: bool = False) -> Dict[str, Any]:
    """Returns full multi-horizon VP histograms + developing VA curve + live 6-session 30m TPO (with RTH-aware raw-input cache)."""
    sym = ticker.upper().strip()
    now_ts = time.time()
    effective_ttl = 15.0 if _is_rth_window_now() else _DETAIL_RAW_CACHE_TTL_SEC
    cached_entry = None if force_refresh else _DETAIL_RAW_CACHE.get(sym)
    raw = None
    if cached_entry and (now_ts - cached_entry[0]) < effective_ttl:
        raw = cached_entry[1]

    if raw is None:
        df = _load_single_ticker_daily(sym, lookback_days=260)
        if df is None or len(df) < 20:
            return {"error": f"Insufficient historical data for {sym}."}

        live_map = _load_live_prices_map()
        live_bar = live_map.get(sym)
        if tradier_client is not None and tradier_client.is_configured():
            try:
                tq = tradier_client.get_quotes([sym]).get(sym)
                if tq and tq.get("price", 0.0) > 0:
                    live_bar = tq
            except Exception:
                pass

        multi_vp = analyze_multi_horizon_vp(df, include_full_bins=True)
        prelim = classify_amt_setup(sym, df, multi_vp, tpo_data=None, live_bar=live_bar)
        options_full = _build_options_payload(
            sym,
            prelim["price"],
            prelim["va_migration_state"],
            prelim["playbook_key"],
            include_sweeps=True,
        )
        bars_30m = _fetch_single_30m_bars_with_fallback(sym, days_back=14)
        rth_dates = sorted(set(bars_30m.index.date)) if (bars_30m is not None and not bars_30m.empty) else []
        now_et = dt.datetime.now(ET_TZ)
        today_et = now_et.date()
        is_rth_now = _is_rth_window_now(now_et)
        sub_bars_latest, sub_bar_src = (pd.DataFrame(), "OHLC_EST")
        if is_rth_now:
            sub_bars_latest, sub_bar_src = _fetch_latest_session_sub_bars(sym, today_et)
        if (sub_bars_latest is None or sub_bars_latest.empty) and rth_dates:
            sub_bars_latest, sub_bar_src = _fetch_latest_session_sub_bars(sym, rth_dates[-1])
        if sub_bars_latest is not None and not sub_bars_latest.empty:
            sb_dates = sorted(set(sub_bars_latest.index.date))
            target_sb_d = sb_dates[-1] if sb_dates else today_et
            if bars_30m is not None and not bars_30m.empty:
                bars_30m = _upsert_sub_bars_into_30m_rth(bars_30m, sub_bars_latest, target_sb_d)
                rth_dates = sorted(set(bars_30m.index.date))
        latest_rth_date = rth_dates[-1] if rth_dates else None

        n = len(df)
        start_idx = max(0, n - 120)
        avwap_suite = compute_avwap_suite(
            daily_df=df,
            bars_30m=bars_30m,
            sub_bars_latest=sub_bars_latest,
            latest_date=latest_rth_date,
            curve_start_idx=start_idx,
            live_price=prelim["price"],
            atr20=prelim["atr20"],
        )

        # Last 120 daily candlesticks + rolling 21-day Developing Value Area curve
        candles = []
        developing_va = []
        for idx in range(start_idx, n):
            row = df.iloc[idx]
            d_str = str(row["Date"])[:10]
            candles.append({
                "date": d_str,
                "open": round(float(row["Open"]), 2),
                "high": round(float(row["High"]), 2),
                "low": round(float(row["Low"]), 2),
                "close": round(float(row["Close"]), 2),
                "volume": int(round(_sf(row["Volume"], 0.0))),
            })
            w_start = max(0, idx - 20)
            dvp = compute_volume_profile(df.iloc[w_start:idx + 1], bins=16, va_pct=0.70, include_bins=False)
            if dvp:
                developing_va.append({
                    "date": d_str,
                    "val": dvp["val"],
                    "poc": dvp["poc"],
                    "vah": dvp["vah"],
                })

        raw = {
            "df": df,
            "live_bar": live_bar,
            "multi_vp": multi_vp,
            "prelim": prelim,
            "options_full": options_full,
            "bars_30m": bars_30m,
            "sub_bars_latest": sub_bars_latest,
            "sub_bar_src": sub_bar_src,
            "avwap_suite": avwap_suite,
            "candles": candles,
            "developing_va": developing_va,
        }
        if len(_DETAIL_RAW_CACHE) >= 24:
            oldest_k = min(_DETAIL_RAW_CACHE.keys(), key=lambda k: _DETAIL_RAW_CACHE[k][0])
            _DETAIL_RAW_CACHE.pop(oldest_k, None)
        _DETAIL_RAW_CACHE[sym] = (now_ts, raw)

    df = raw["df"]
    live_bar = raw["live_bar"]
    multi_vp = raw["multi_vp"]
    prelim = raw["prelim"]
    options_full = raw["options_full"]
    bars_30m = raw["bars_30m"]
    avwap_suite = raw["avwap_suite"]
    candles = raw["candles"]
    developing_va = raw["developing_va"]
    max_pain_lvl = (options_full or {}).get("max_pain")
    call_wall_lvl = (options_full or {}).get("call_wall")
    put_wall_lvl = (options_full or {}).get("put_wall")

    tpo_data = compute_tpo_market_profile(
        sym,
        sessions=6,
        bars_et=bars_30m if (bars_30m is not None and not bars_30m.empty) else None,
        daily_atr20=prelim["atr20"],
        daily_df=df,
        include_sub_bars=False,
        avwap_suite=avwap_suite,
        max_pain_level=max_pain_lvl,
        call_wall_level=call_wall_lvl,
        put_wall_level=put_wall_lvl,
        tick_mult=tick_mult,
        options_walls=options_full,
        sub_bars_latest_override=raw.get("sub_bars_latest"),
        sub_bar_src_override=raw.get("sub_bar_src") or "OHLC_EST",
    )

    summary_card = classify_amt_setup(sym, df, multi_vp, tpo_data=tpo_data, live_bar=live_bar)
    summary_card["approaching_avwaps"] = avwap_suite.get("approaching_avwaps") or []
    summary_card["nearest_avwap"] = avwap_suite.get("nearest_avwap")
    if options_full:
        summary_card["options_data"] = options_full

    return _sanitize_json({
        "ticker": sym,
        "generated_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "summary": summary_card,
        "multi_horizon_vp": multi_vp,
        "tpo_profile": tpo_data,
        "avwap_suite": avwap_suite,
        "options_data": options_full,
        "candles": candles,
        "developing_va": developing_va,
    })


if __name__ == "__main__":
    run_market_profile_screener(force_refresh=True)
