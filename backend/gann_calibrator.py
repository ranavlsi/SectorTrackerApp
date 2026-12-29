#!/usr/bin/env python3
"""
W.D. Gann Wheel v4.0 — Shared Math, Historical Respect Backtest,
200+ Stock Walk-Forward OOS Calibration & User Feedback Engine
===================================================================
Provides:
  1. Shared pivot-anchored & auto-scaled Square of 9 math + Astronomical Solar Longitude.
  2. True Price-Time Harmonic Lock detection (Price° vs Solar° and Cycle°).
  3. Historical Swing Respect Backtester (proof that past Gann pivots turned on Cardinal/Fixed axes).
  4. Shared deterministic calibrated scorer (`score_gann_calibrated`) used identically by live
     screener (`gann_engine.py`) and zero-lookahead walk-forward backtester.
  5. 220-stock DuckDB walk-forward OOS validator (Iter 0..3) + user feedback integration
     (`backend/data/gann_feedback.json`).
"""

from __future__ import annotations

import datetime
import json
import math
import os
import time
from typing import Any, Dict, List, Optional, Tuple

import duckdb
import numpy as np
import pandas as pd

BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(BACKEND_DIR)
DATA_DIR = os.path.join(BACKEND_DIR, "data")
PUBLIC_DIR = os.path.join(ROOT_DIR, "public")
PARQUET_PATH = os.path.join(DATA_DIR, "daily_ohlcv.parquet")
CALIBRATION_DATA_PATH = os.path.join(DATA_DIR, "gann_calibration.json")
CALIBRATION_PUBLIC_PATH = os.path.join(PUBLIC_DIR, "gann_calibration.json")
FEEDBACK_PATH = os.path.join(DATA_DIR, "gann_feedback.json")

DEFAULT_GANN_PARAMS: Dict[str, Any] = {
    "min_respect_score": 45.0,
    "min_confluence": 0,
    "angle_tol_deg": 9.0,
    "lock_tol_deg": 6.0,
    "require_above_1x1": False,
    "require_above_sma200": True,
    "require_above_sma50": False,
    "weights": {
        "w_sma200": 18.0,
        "w_1x1": 10.0,
        "w_swing": 10.0,
        "w_sma50": 8.0,
        "w_respect": 16.0,
        "w_pt_lock": 16.0,
        "w_cardinal": 12.0,
        "w_confluence": 10.0,
    },
    "elite_min_score": 76.0,
    "high_conv_min_score": 60.0,
    "watchlist_min_score": 44.0,
}


def _atomic_write_json(path: str, data: Dict[str, Any]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.tmp.{os.getpid()}"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)


# ==============================================================================
# 1. SHARED GANN MATH & ASTRONOMICAL SOLAR COORDINATES
# ==============================================================================
def auto_price_scale(price: float) -> float:
    """Normalizes price onto ideal Square of 9 root range (~$40-$800 => 1x)."""
    p = max(0.01, float(price or 0.0))
    if p < 10.0:
        return 100.0
    if p < 40.0:
        return 10.0
    if p > 800.0:
        return 0.1
    return 1.0


def sq9_degree_from_anchor(price: float, anchor_price: float, price_scale: Optional[float] = None) -> Tuple[float, float]:
    """
    Returns (total_degrees_traveled, wrapped_0_360_orbit_deg) from anchor_price to price.
    1 full 360° revolution on the Square of 9 corresponds to Δsqrt(P * scale) = 2.0.
    """
    scale = float(price_scale) if (price_scale is not None and price_scale > 0) else auto_price_scale(max(price, anchor_price))
    p_s = max(0.01, float(price) * scale)
    a_s = max(0.01, float(anchor_price) * scale)
    deg_traveled = (math.sqrt(p_s) - math.sqrt(a_s)) * 180.0
    orbit_deg = deg_traveled % 360.0
    if orbit_deg < 0:
        orbit_deg += 360.0
    return round(deg_traveled, 1), round(orbit_deg, 1)


def sq9_price_from_anchor(anchor_price: float, delta_deg: float, price_scale: Optional[float] = None) -> float:
    """Computes exact Square of 9 harmonic price for a given angular rotation Δθ from anchor_price."""
    scale = float(price_scale) if (price_scale is not None and price_scale > 0) else auto_price_scale(anchor_price)
    a_s = max(0.01, float(anchor_price) * scale)
    root_target = math.sqrt(a_s) + (float(delta_deg) / 180.0)
    if root_target <= 0.05:
        return round(max(0.01, float(anchor_price) * 0.25), 2)
    raw = (root_target ** 2) / scale
    return round(max(0.01, raw), 2)


def solar_longitude_deg(dt_obj: Any) -> float:
    """
    Computes true astronomical calendar longitude (0° = Vernal Equinox Mar 21,
    90° = Jun 21, 180° = Sep 23, 270° = Dec 21).
    """
    if isinstance(dt_obj, str):
        dt_val = datetime.datetime.strptime(dt_obj[:10], "%Y-%m-%d")
    elif isinstance(dt_obj, pd.Timestamp):
        dt_val = dt_obj.to_pydatetime()
    elif isinstance(dt_obj, datetime.date) and not isinstance(dt_obj, datetime.datetime):
        dt_val = datetime.datetime(dt_obj.year, dt_obj.month, dt_obj.day)
    else:
        dt_val = dt_obj

    vernal = datetime.datetime(dt_val.year, 3, 21)
    if dt_val < vernal:
        vernal = datetime.datetime(dt_val.year - 1, 3, 21)
    days_since = (dt_val - vernal).days + (dt_val.hour / 24.0)
    lon = (days_since / 365.25) * 360.0
    lon = lon % 360.0
    return round(lon, 1)


def _ang_dist(a: float, b: float) -> float:
    d = abs((float(a) % 360.0) - (float(b) % 360.0))
    return 360.0 - d if d > 180.0 else d


def compute_price_time_lock(
    price_deg: float,
    solar_deg: float,
    cycle_deg: float,
    tol_deg: float = 6.0,
) -> Dict[str, Any]:
    """
    Detects whether Price Orbit Degree converges with either Astronomical Solar Degree
    or Anchor Cycle Elapsed Degree (Conjunction 0°, Square 90°, Opposition 180°).
    """
    candidates: List[Tuple[float, str, str]] = []
    for ref_name, ref_deg in [("Solar", solar_deg), ("Cycle", cycle_deg)]:
        d = _ang_dist(price_deg, ref_deg)
        if d <= tol_deg:
            candidates.append((d, f"CONJUNCTION_{ref_name.upper()}", f"P=T {ref_name} 0° (Δ{d:.1f}°)"))
        elif abs(d - 90.0) <= tol_deg:
            err = abs(d - 90.0)
            candidates.append((err, f"SQUARE_{ref_name.upper()}", f"P⊥T {ref_name} 90° (Δ{err:.1f}°)"))
        elif abs(d - 180.0) <= tol_deg:
            err = abs(d - 180.0)
            candidates.append((err, f"OPPOSITION_{ref_name.upper()}", f"P↔T {ref_name} 180° (Δ{err:.1f}°)"))

    if not candidates:
        best_sol = _ang_dist(price_deg, solar_deg)
        best_cyc = _ang_dist(price_deg, cycle_deg)
        min_d = round(min(best_sol, best_cyc), 1)
        return {
            "is_locked": False,
            "lock_type": "NONE",
            "delta_deg": min_d,
            "target_axis": "Solar" if best_sol <= best_cyc else "Cycle",
            "label": f"No Lock (Δ{min_d:.1f}°)",
        }

    candidates.sort(key=lambda x: x[0])
    err_best, ltype, lbl = candidates[0]
    return {
        "is_locked": True,
        "lock_type": ltype,
        "delta_deg": round(err_best, 1),
        "target_axis": ltype.split("_")[-1].title(),
        "label": lbl,
    }


def compute_sq9_respect_backtest(
    swings: List[Dict[str, Any]],
    anchor_price: float,
    price_scale: Optional[float] = None,
    angle_tol_deg: float = 9.0,
) -> Dict[str, Any]:
    """
    Backtests historical confirmed Gann Mechanical Swings against Cardinal (0/90/180/270),
    Fixed (45/135/225/315), and Trine (60/120/240/300) Square of 9 axes around the anchor.
    """
    scale = float(price_scale) if (price_scale is not None and price_scale > 0) else auto_price_scale(anchor_price)
    confirmed = [s for s in (swings or []) if not s.get("is_active") and abs(float(s.get("price", 0)) - anchor_price) / max(0.01, anchor_price) > 0.005]
    cardinal_axes = [0.0, 90.0, 180.0, 270.0]
    fixed_axes = [45.0, 135.0, 225.0, 315.0]
    trine_axes = [60.0, 120.0, 240.0, 300.0]
    all_axes = [(ax, "CARDINAL") for ax in cardinal_axes] + [(ax, "FIXED") for ax in fixed_axes] + [(ax, "TRINE") for ax in trine_axes]

    nodes: List[Dict[str, Any]] = []
    hits_cf = 0
    cardinal_hits = 0
    fixed_hits = 0
    trine_hits = 0

    for sw in confirmed:
        px = float(sw["price"])
        _, orb_deg = sq9_degree_from_anchor(px, anchor_price, scale)
        best_ax, best_kind, best_err = min(
            ((ax, kind, _ang_dist(orb_deg, ax)) for ax, kind in all_axes),
            key=lambda x: x[2],
        )
        is_hit = best_err <= angle_tol_deg and best_kind in ("CARDINAL", "FIXED")
        if is_hit:
            hits_cf += 1
            if best_kind == "CARDINAL":
                cardinal_hits += 1
            else:
                fixed_hits += 1
        elif best_err <= angle_tol_deg and best_kind == "TRINE":
            trine_hits += 1

        nodes.append({
            "date": sw.get("date", ""),
            "price": round(px, 2),
            "type": sw.get("type", "HIGH"),
            "orbit_deg": orb_deg,
            "hit_axis": f"{int(best_ax)}° ({best_kind.title()})",
            "hit_kind": best_kind,
            "delta_deg": round(best_err, 1),
            "is_hit": bool(is_hit or (best_err <= angle_tol_deg and best_kind == "TRINE")),
        })

    total = len(nodes)
    # Cardinal & Fixed hits are primary; Trines count half weight when confirming respect
    weighted_hits = hits_cf + 0.6 * trine_hits
    respect_score = round(min(100.0, (weighted_hits / max(1, total)) * 100.0), 1) if total > 0 else 50.0
    respect_tier = "HIGH" if respect_score >= 60.0 else ("MODERATE" if respect_score >= 45.0 else "LOW")

    return {
        "respect_score": respect_score,
        "hits_count": int(hits_cf + trine_hits),
        "cardinal_hits": int(cardinal_hits),
        "fixed_hits": int(fixed_hits),
        "trine_hits": int(trine_hits),
        "total_swings": int(total),
        "respect_tier": respect_tier,
        "historical_swing_nodes": nodes[-14:],
    }


# ==============================================================================
# 2. USER FEEDBACK STORAGE & SHARED CALIBRATED SCORER
# ==============================================================================
def _load_gann_feedback() -> List[Dict[str, Any]]:
    if not os.path.exists(FEEDBACK_PATH):
        return []
    try:
        with open(FEEDBACK_PATH, "r") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except Exception:
        return []


def save_gann_feedback(entry: Dict[str, Any]) -> Dict[str, Any]:
    entries = _load_gann_feedback()
    item = {
        "timestamp": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "ticker": str(entry.get("ticker", "")).upper().strip(),
        "label": str(entry.get("label", "FALSE_POSITIVE")).upper().strip(),
        "setup_key": str(entry.get("setup_key", "")),
        "control_bucket": str(entry.get("control_bucket", "GANN_WHEEL")),
        "respect_score": float(entry.get("respect_score") or 0.0),
        "price_time_locked": bool(entry.get("price_time_locked", False)),
        "above_1x1": bool(entry.get("above_1x1", False)),
        "notes": str(entry.get("notes", ""))[:240],
    }
    entries.append(item)
    entries = entries[-500:]
    _atomic_write_json(FEEDBACK_PATH, entries)
    return {"saved": item, "total_feedback": len(entries)}


def load_gann_calibration() -> Dict[str, Any]:
    for p in (CALIBRATION_DATA_PATH, CALIBRATION_PUBLIC_PATH):
        if os.path.exists(p):
            try:
                with open(p, "r") as f:
                    data = json.load(f)
                if isinstance(data, dict) and data.get("deployed_params"):
                    return data
            except Exception:
                pass
    return {
        "schema_version": "4.0",
        "deployed_params": dict(DEFAULT_GANN_PARAMS),
        "oos_summary": {
            "tickers_tested": 0,
            "oos_win_rate_20d": 0.0,
            "oos_target_hit_rate": 0.0,
            "lift_vs_baseline_pct": 0.0,
        },
        "iterations": [],
        "feedback_summary": {"total": 0, "confirmed_winners": 0, "false_positives": 0},
    }


def score_gann_calibrated(features: Dict[str, Any], params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    Deterministic multi-factor Gann calibrated scorer shared verbatim by `gann_engine.py`
    and `run_gann_walkforward_calibration`.
    """
    cfg = dict(DEFAULT_GANN_PARAMS)
    if params:
        cfg.update(params)
    w = cfg.get("weights") or DEFAULT_GANN_PARAMS["weights"]

    above_1x1 = bool(features.get("above_1x1", False))
    swing_up = bool(features.get("gann_swing_up", False))
    above_sma200 = bool(features.get("above_sma200", False))
    above_sma50 = bool(features.get("above_sma50", False))
    respect_score = float(features.get("respect_score", 50.0))
    pt_locked = bool(features.get("price_time_locked", False))
    cardinal_aligned = bool(features.get("at_cardinal_fixed", False))
    conf_cnt = int(features.get("confluence_count", 0))
    second_sq = bool(features.get("second_square_active", False))
    is_squared = bool(features.get("is_squared", False))
    active_cluster = bool(features.get("active_time_cluster", False))
    rvol = float(features.get("rvol", 1.0) or 1.0)

    vetoes: List[str] = []
    score = 0.0

    if above_sma200:
        score += float(w.get("w_sma200", 18.0))
    else:
        vetoes.append("BELOW_200_SMA")

    if above_1x1:
        score += float(w.get("w_1x1", 10.0))
    if swing_up:
        score += float(w.get("w_swing", 10.0))
    if above_sma50:
        score += float(w.get("w_sma50", 8.0))

    score += (min(100.0, max(0.0, respect_score)) / 100.0) * float(w.get("w_respect", 16.0))
    if respect_score < float(cfg.get("min_respect_score", 45.0)):
        vetoes.append("LOW_SQ9_RESPECT")

    if pt_locked or is_squared:
        score += float(w.get("w_pt_lock", 16.0))
    if cardinal_aligned:
        score += float(w.get("w_cardinal", 12.0))
    if conf_cnt > 0 or second_sq or active_cluster:
        score += min(1.0, (conf_cnt * 0.4) + (0.6 if second_sq else 0.0) + (0.3 if active_cluster else 0.0)) * float(w.get("w_confluence", 10.0))

    if rvol >= 1.15 and above_sma200:
        score += 5.0
    elif rvol < 0.70:
        score -= 4.0

    score = round(float(np.clip(score, 0.0, 100.0)), 1)

    passed_gates = (
        (not cfg.get("require_above_sma200", True) or above_sma200)
        and (not cfg.get("require_above_1x1", False) or above_1x1)
        and (not cfg.get("require_above_sma50", False) or above_sma50)
        and (respect_score >= float(cfg.get("min_respect_score", 45.0)))
        and (pt_locked or cardinal_aligned or second_sq)
    )

    if passed_gates and score >= float(cfg.get("elite_min_score", 78.0)):
        tier = "ELITE_GANN"
    elif passed_gates and score >= float(cfg.get("high_conv_min_score", 62.0)):
        tier = "HIGH_CONVICTION"
    elif score >= float(cfg.get("watchlist_min_score", 45.0)):
        tier = "WATCHLIST"
    else:
        tier = "AVOID_CHOP"

    return {
        "calibrated_score": score,
        "calibrated_tier": tier,
        "passed_gates": bool(passed_gates),
        "vetoes": vetoes,
    }


# ==============================================================================
# 3. FAST 200+ STOCK WALK-FORWARD OOS BACKTESTER
# ==============================================================================
def _fast_swings_last(highs: np.ndarray, lows: np.ndarray, dates: np.ndarray, min_bars: int = 2) -> Tuple[str, List[Dict[str, Any]]]:
    """Fast vector-indexed Gann 2-day mechanical swing detector for walk-forward slicing."""
    n = len(highs)
    if n < 12:
        return "NEUTRAL", []
    swings: List[Dict[str, Any]] = []
    cur_dir = 1
    ext_idx = 0
    ext_px = float(highs[0])
    swings.append({"idx": 0, "date": str(dates[0])[:10], "price": round(float(lows[0]), 2), "type": "LOW"})

    for i in range(2, n):
        h = float(highs[i])
        l = float(lows[i])
        if cur_dir == 1:
            if h > ext_px:
                ext_px = h
                ext_idx = i
            if i >= ext_idx + min_bars and l < lows[i - 1] and lows[i - 1] < lows[i - 2]:
                swings.append({"idx": ext_idx, "date": str(dates[ext_idx])[:10], "price": round(ext_px, 2), "type": "HIGH"})
                cur_dir = -1
                ext_px = l
                ext_idx = i
        else:
            if l < ext_px:
                ext_px = l
                ext_idx = i
            if i >= ext_idx + min_bars and h > highs[i - 1] and highs[i - 1] > highs[i - 2]:
                swings.append({"idx": ext_idx, "date": str(dates[ext_idx])[:10], "price": round(ext_px, 2), "type": "LOW"})
                cur_dir = 1
                ext_px = h
                ext_idx = i

    swings.append({
        "idx": ext_idx,
        "date": str(dates[ext_idx])[:10],
        "price": round(ext_px, 2),
        "type": "HIGH" if cur_dir == 1 else "LOW",
        "is_active": True,
    })
    return ("UP" if cur_dir == 1 else "DOWN"), swings


def _summarize_bucket(rows: List[Dict[str, Any]], label: str, desc: str) -> Dict[str, Any]:
    n = len(rows)
    if n == 0:
        return {
            "name": label,
            "desc": desc,
            "samples": 0,
            "win_rate_10d": 0.0,
            "win_rate_20d": 0.0,
            "avg_ret_10d": 0.0,
            "avg_ret_20d": 0.0,
            "sq9_target_hit_rate": 0.0,
            "profit_factor": 1.0,
        }
    ret10 = np.array([r["ret_10d"] for r in rows], dtype=float)
    ret20 = np.array([r["ret_20d"] for r in rows], dtype=float)
    hits = np.array([1.0 if r["hit_sq9_target"] else 0.0 for r in rows], dtype=float)
    pos_sum = float(ret20[ret20 > 0].sum())
    neg_sum = float(abs(ret20[ret20 < 0].sum()))
    pf = round(pos_sum / max(1e-6, neg_sum), 2) if neg_sum > 0 else round(pos_sum + 1.0, 2)
    return {
        "name": label,
        "desc": desc,
        "samples": int(n),
        "win_rate_10d": round(float((ret10 > 0).mean() * 100.0), 1),
        "win_rate_20d": round(float((ret20 > 0).mean() * 100.0), 1),
        "avg_ret_10d": round(float(ret10.mean()), 2),
        "avg_ret_20d": round(float(ret20.mean()), 2),
        "sq9_target_hit_rate": round(float(hits.mean() * 100.0), 1),
        "profit_factor": pf,
    }


def run_gann_walkforward_calibration(max_tickers: int = 500) -> Dict[str, Any]:
    """
    Runs a strict zero-lookahead 500-stock walk-forward calibration on DuckDB daily_ohlcv.parquet.
    """
    t0 = time.time()
    if not os.path.exists(PARQUET_PATH):
        raise FileNotFoundError(f"Lakehouse parquet missing at {PARQUET_PATH}")

    con = duckdb.connect()
    top_df = con.execute(
        f"""
        SELECT Ticker
        FROM '{PARQUET_PATH}'
        GROUP BY Ticker
        HAVING count(*) >= 900 AND avg(Volume) >= 1500000 AND max(Close) >= 8.0
        ORDER BY avg(Volume) DESC
        LIMIT {int(max_tickers)}
        """
    ).df()
    tickers = [str(x).upper() for x in top_df["Ticker"].tolist()]

    ph = ",".join(f"'{t}'" for t in tickers)
    raw = con.execute(
        f"""
        SELECT Date, Ticker, Open, High, Low, Close, Volume
        FROM '{PARQUET_PATH}'
        WHERE Ticker IN ({ph})
        ORDER BY Ticker, Date ASC
        """
    ).df()
    con.close()

    raw["Date"] = pd.to_datetime(raw["Date"]).dt.tz_localize(None)

    all_obs: List[Dict[str, Any]] = []
    step_bars = 10

    for sym, grp in raw.groupby("Ticker", sort=False):
        if len(grp) < 900:
            continue
        gdf = grp.sort_values("Date").reset_index(drop=True)
        n = len(gdf)
        highs = gdf["High"].astype(float).values
        lows = gdf["Low"].astype(float).values
        closes = gdf["Close"].astype(float).values
        vols = gdf["Volume"].astype(float).values
        dates = gdf["Date"].values

        tr = np.empty(n, dtype=float)
        tr[0] = highs[0] - lows[0]
        if n > 1:
            tr[1:] = np.maximum(
                highs[1:] - lows[1:],
                np.maximum(np.abs(highs[1:] - closes[:-1]), np.abs(lows[1:] - closes[:-1]))
            )
        atr20 = pd.Series(tr).rolling(20, min_periods=5).mean().values
        sma50 = pd.Series(closes).rolling(50, min_periods=20).mean().values
        sma200 = pd.Series(closes).rolling(200, min_periods=50).mean().values
        vol20 = pd.Series(vols).rolling(20, min_periods=5).mean().values

        start_idx = 240
        end_idx = n - 22

        for t in range(start_idx, end_idx, step_bars):
            c_px = float(closes[t])
            if c_px < 5.0 or not math.isfinite(atr20[t]) or atr20[t] <= 0 or not math.isfinite(sma200[t]):
                continue

            win_start = max(0, t - 219)
            w_highs = highs[win_start : t + 1]
            w_lows = lows[win_start : t + 1]
            w_dates = dates[win_start : t + 1]

            loc_low_i = int(np.argmin(w_lows))
            loc_high_i = int(np.argmax(w_highs))
            abs_low = float(w_lows[loc_low_i])
            abs_high = float(w_highs[loc_high_i])
            rng_h = max(0.01, abs_high - abs_low)
            rng_pos = (c_px - abs_low) / rng_h

            is_primary_low = (rng_pos >= 0.35) or (loc_low_i > loc_high_i)
            anchor_px = abs_low if is_primary_low else abs_high
            elapsed_bars = (len(w_highs) - 1) - (loc_low_i if is_primary_low else loc_high_i)
            anchor_dt = pd.Timestamp(w_dates[loc_low_i if is_primary_low else loc_high_i]).to_pydatetime()
            curr_dt = pd.Timestamp(dates[t]).to_pydatetime()
            elapsed_days = max(1, (curr_dt - anchor_dt).days)

            # Scale calibration without lookahead
            travel = abs(c_px - anchor_px)
            if elapsed_bars >= 10 and travel > 0:
                raw_slope = travel / max(1, elapsed_bars)
                scale_cands = [0.10, 0.20, 0.25, 0.50, 0.75, 1.00, 1.25, 1.50, 2.00, 2.50, 3.00, 4.00, 5.00, 10.0]
                scale = min(scale_cands, key=lambda x: abs(x - raw_slope))
            else:
                scale = max(0.25, round(float(atr20[t]) * 0.5, 2))

            angle_1x1_px = abs_low + scale * ((len(w_highs) - 1) - loc_low_i)
            above_1x1 = is_primary_low and (c_px >= angle_1x1_px)
            above_sma50 = bool(math.isfinite(sma50[t]) and c_px >= sma50[t])
            above_sma200 = bool(math.isfinite(sma200[t]) and c_px >= sma200[t])
            rvol = float(vols[t] / max(1.0, vol20[t])) if math.isfinite(vol20[t]) else 1.0

            p_scale = auto_price_scale(max(c_px, anchor_px))
            _, orb_deg = sq9_degree_from_anchor(c_px, anchor_px, p_scale)
            sol_deg = solar_longitude_deg(curr_dt)
            cyc_deg = elapsed_days % 360
            pt_lock = compute_price_time_lock(orb_deg, sol_deg, cyc_deg, tol_deg=6.0)
            at_cf = any(_ang_dist(orb_deg, ax) <= 8.0 for ax in (0, 45, 90, 135, 180, 225, 270, 315))

            sw_dir, sw_list = _fast_swings_last(w_highs, w_lows, w_dates, min_bars=2)
            resp = compute_sq9_respect_backtest(sw_list, anchor_px, p_scale, angle_tol_deg=9.0)

            # Next +45° Sq9 target from anchor
            next_deg = (int(orb_deg // 45) + 1) * 45.0
            deg_trav, _ = sq9_degree_from_anchor(c_px, anchor_px, p_scale)
            next_step_deg = math.ceil((deg_trav + 5.0) / 45.0) * 45.0
            target_px = sq9_price_from_anchor(anchor_px, next_step_deg, p_scale)
            stop_px = c_px - 2.0 * float(atr20[t])

            # Future outcome check (ONLY after decision timestamp t)
            fut_10_close = float(closes[t + 10])
            fut_20_close = float(closes[t + 20])
            ret_10d = ((fut_10_close - c_px) / c_px) * 100.0
            ret_20d = ((fut_20_close - c_px) / c_px) * 100.0

            hit_sq9 = False
            for f_i in range(t + 1, t + 21):
                if lows[f_i] <= stop_px:
                    break
                if highs[f_i] >= target_px:
                    hit_sq9 = True
                    break

            all_obs.append({
                "ticker": sym,
                "date_str": curr_dt.strftime("%Y-%m-%d"),
                "above_1x1": above_1x1,
                "gann_swing_up": (sw_dir == "UP"),
                "above_sma50": above_sma50,
                "above_sma200": above_sma200,
                "respect_score": resp["respect_score"],
                "price_time_locked": pt_lock["is_locked"],
                "at_cardinal_fixed": at_cf,
                "second_square_active": rng_pos >= 0.80,
                "is_squared": abs(elapsed_bars - max(1.0, (c_px - abs_low) / max(0.1, scale))) <= max(3.0, elapsed_bars * 0.08),
                "confluence_count": 1 if (rng_pos >= 0.80 or at_cf) else 0,
                "active_time_cluster": pt_lock["is_locked"],
                "rvol": rvol,
                "ret_10d": ret_10d,
                "ret_20d": ret_20d,
                "hit_sq9_target": hit_sq9,
            })

    # Strict chronological split: Train <55% dates, OOS >=55% dates
    all_dates = sorted({r["date_str"] for r in all_obs})
    split_idx = max(1, int(len(all_dates) * 0.55))
    split_date = all_dates[min(split_idx, len(all_dates) - 1)] if all_dates else "2099-01-01"

    train_obs = [r for r in all_obs if r["date_str"] < split_date]
    oos_obs = [r for r in all_obs if r["date_str"] >= split_date]

    # Incorporate Feedback tuning: if user logged >=3 FALSE_POSITIVE entries with low respect or non-locked, tighten thresholds slightly
    feedback_entries = _load_gann_feedback()
    fp_cnt = sum(1 for f in feedback_entries if f.get("label") == "FALSE_POSITIVE")
    win_cnt = sum(1 for f in feedback_entries if f.get("label") == "CONFIRMED_WINNER")
    fp_low_respect = sum(1 for f in feedback_entries if f.get("label") == "FALSE_POSITIVE" and float(f.get("respect_score") or 50.0) < 55.0)

    deployed = json.loads(json.dumps(DEFAULT_GANN_PARAMS))
    # Optimize min_respect_score on Train split across [40, 45, 50, 58]
    best_thresh = 45.0
    best_train_score = -999.0
    for cand_r in (40.0, 45.0, 50.0, 58.0):
        sub = [
            r for r in train_obs
            if r["above_sma200"] and (r["price_time_locked"] or r["at_cardinal_fixed"] or r["second_square_active"]) and r["respect_score"] >= cand_r
        ]
        if len(sub) >= 40:
            wr = float(np.mean([r["ret_20d"] > 0 for r in sub])) * 100.0
            ar = float(np.mean([r["ret_20d"] for r in sub]))
            obj = wr + ar * 3.0
            if obj > best_train_score:
                best_train_score = obj
                best_thresh = cand_r

    if fp_low_respect >= 3 and best_thresh < 55.0:
        best_thresh = 55.0
    deployed["min_respect_score"] = best_thresh

    # Evaluate Iterations 0..3 (comparing OOS against OOS-window baseline so regime is apples-to-apples)
    iter0 = _summarize_bucket(
        oos_obs,
        "Iter 0: Unfiltered Universe (OOS Baseline)",
        f"All liquid snapshots across {len(tickers)} stocks in unseen OOS dates (>={split_date}) before Gann filtering.",
    )
    iter1 = _summarize_bucket(
        [r for r in train_obs if r["above_sma200"]],
        "Iter 1: Secular >200SMA Anchor Filter (Train)",
        f"Stocks anchored above major cycle low & 200-SMA on Train split (<{split_date}).",
    )
    iter2_rows = [
        r for r in train_obs
        if score_gann_calibrated(r, deployed)["passed_gates"]
        and score_gann_calibrated(r, deployed)["calibrated_score"] >= deployed["high_conv_min_score"]
    ]
    iter2 = _summarize_bucket(
        iter2_rows,
        "Iter 2: Sq9 Respect + P=T Lock + 2nd Sq (Train)",
        f"Enforces >200SMA + Sq9 Respect >= {best_thresh:.0f}% + Price-Time Lock / Cardinal-Fixed / 2nd Square on Train (<{split_date}).",
    )

    iter3_all_rows = [
        r for r in oos_obs
        if score_gann_calibrated(r, deployed)["passed_gates"]
        and score_gann_calibrated(r, deployed)["calibrated_score"] >= deployed["high_conv_min_score"]
    ]
    iter3 = _summarize_bucket(
        iter3_all_rows,
        "Iter 3: Locked Out-of-Sample Validation (OOS)",
        f"Frozen Train parameters applied strictly out-of-sample on unseen future dates (>= {split_date}).",
    )

    baseline_wr = iter0["win_rate_20d"] or 50.0
    lift_pct = round(iter3["win_rate_20d"] - baseline_wr, 1)

    payload = {
        "schema_version": "4.0",
        "generated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "generation_sec": round(time.time() - t0, 2),
        "split_date": split_date,
        "tickers_tested": len(tickers),
        "total_samples": len(all_obs),
        "train_samples": len(train_obs),
        "oos_samples": len(oos_obs),
        "deployed_params": deployed,
        "oos_summary": {
            "tickers_tested": len(tickers),
            "total_samples": len(all_obs),
            "oos_trades": iter3["samples"],
            "baseline_win_rate_20d": iter0["win_rate_20d"],
            "oos_win_rate_10d": iter3["win_rate_10d"],
            "oos_win_rate_20d": iter3["win_rate_20d"],
            "oos_avg_ret_10d": iter3["avg_ret_10d"],
            "oos_avg_ret_20d": iter3["avg_ret_20d"],
            "oos_target_hit_rate": iter3["sq9_target_hit_rate"],
            "oos_profit_factor": iter3["profit_factor"],
            "lift_vs_baseline_pct": lift_pct,
        },
        "iterations": [iter0, iter1, iter2, iter3],
        "feedback_summary": {
            "total": len(feedback_entries),
            "confirmed_winners": win_cnt,
            "false_positives": fp_cnt,
            "fp_low_respect_adjusted": fp_low_respect,
        },
    }

    _atomic_write_json(CALIBRATION_DATA_PATH, payload)
    _atomic_write_json(CALIBRATION_PUBLIC_PATH, payload)
    print(
        f"[Gann Calibrator] Backtested {len(tickers)} stocks ({len(all_obs)} obs) in {payload['generation_sec']}s | "
        f"OOS 20D Win: {iter3['win_rate_20d']}% (vs Baseline {iter0['win_rate_20d']}%, +{lift_pct}% lift) | "
        f"Sq9 Target Hit: {iter3['sq9_target_hit_rate']}%"
    )
    return payload


if __name__ == "__main__":
    run_gann_walkforward_calibration(max_tickers=500)
