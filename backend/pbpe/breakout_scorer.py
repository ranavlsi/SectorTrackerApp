"""
Pillar D + Breakout Probability Aggregator (PBPE 2.0 Scorer)
------------------------------------------------------------
Aggregates Pillars A, B, C, and D into a 0-100% deterministic breakout score,
adds Macro Regime sizing & adjustment, Multi-Timeframe (1D x 15m) confluence,
R:R Target Ladder, and visual chart overlay coordinates.
"""

from __future__ import annotations

import json
import math
import os
import threading
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from .pivot_detector import (
    _is_rth_now,
    _load_structural_levels_map,
    analyze_structural_compression,
    detect_active_pivot,
    load_batch_daily_ohlcv,
    load_ohlcv_bars,
)
from .microstructure_analyzer import analyze_microstructure
from .options_positioning import analyze_options_positioning, load_batch_options_summary

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.dirname(BASE_DIR)
PUBLIC_DIR = os.path.join(os.path.dirname(BACKEND_DIR), "public")
MARKET_HEALTH_PATH = os.path.join(PUBLIC_DIR, "market_health.json")
MARKET_PROFILE_PATH = os.path.join(BACKEND_DIR, "data", "market_profile_screener.json")

_PBPE_CACHE: Dict[str, Tuple[Dict[str, Any], float]] = {}
_MACRO_CACHE: Tuple[Optional[Dict[str, Any]], float] = (None, 0.0)
_AMT_CACHE: Tuple[Dict[str, Dict[str, Any]], float] = ({}, 0.0)
_CACHE_LOCK = threading.Lock()


def _sanitize(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): _sanitize(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sanitize(v) for v in obj]
    if isinstance(obj, (bool, np.bool_)):
        return bool(obj)
    if isinstance(obj, (float, np.floating)):
        fv = float(obj)
        return 0.0 if (math.isnan(fv) or math.isinf(fv)) else fv
    if isinstance(obj, (int, np.integer)):
        return int(obj)
    return obj


def _load_macro_context() -> Dict[str, Any]:
    global _MACRO_CACHE
    now_ts = time.time()
    cached_val, cached_ts = _MACRO_CACHE
    if cached_val is not None and (now_ts - cached_ts) < 60.0:
        return cached_val

    ctx = {
        "regime": "CAUTIOUS",
        "score": 45.0,
        "macro_adj": 0.0,
        "size_guidance": "Normal / Partial T1 at 2R",
    }
    if os.path.exists(MARKET_HEALTH_PATH):
        try:
            with open(MARKET_HEALTH_PATH, "r") as f:
                raw = json.load(f)
            cur = raw.get("current_health") or {}
            score = float(cur.get("score_value", 45.0) or 45.0)
            regime = str(cur.get("health_regime") or "CAUTIOUS")
            if score >= 65.0:
                adj = 3.0
                sg = "Full Size (Bullish Tailwind)"
            elif score >= 45.0:
                adj = 0.0
                sg = "Normal / Partial T1 at 2R"
            else:
                adj = -4.0
                sg = "Defensive — Half Size / Require ≥75% Squeeze"
            ctx = {
                "regime": regime,
                "score": round(score, 1),
                "macro_adj": adj,
                "size_guidance": sg,
            }
        except Exception:
            pass

    _MACRO_CACHE = (ctx, now_ts)
    return ctx


def _load_cached_amt_context(ticker: str) -> Optional[Dict[str, Any]]:
    """Fast mtime-cached lookup into market_profile_screener.json for live 30m TPO context."""
    global _AMT_CACHE
    sym = str(ticker or "").upper().strip()
    if not sym or not os.path.exists(MARKET_PROFILE_PATH):
        return None
    try:
        mtime = os.path.getmtime(MARKET_PROFILE_PATH)
        with _CACHE_LOCK:
            mp_map, cached_mtime = _AMT_CACHE
        if not mp_map or mtime > cached_mtime:
            with open(MARKET_PROFILE_PATH, "r", encoding="utf-8") as f:
                raw = json.load(f)
            new_map: Dict[str, Dict[str, Any]] = {}
            for row in raw.get("stocks") or []:
                t_key = str(row.get("ticker") or "").upper().strip()
                if t_key:
                    new_map[t_key] = row
            with _CACHE_LOCK:
                _AMT_CACHE = (new_map, mtime)
            mp_map = new_map
        return mp_map.get(sym)
    except Exception:
        return None


def _score_from_components(
    ticker: str,
    df: pd.DataFrame,
    timeframe: str,
    data_source: str,
    pivot_price: float,
    pivot_source: str,
    pivot_type: str,
    pillar_a: Dict[str, Any],
    pillar_b: Dict[str, Any],
    pillar_c: Dict[str, Any],
    active_pivots: Optional[Dict[str, Any]] = None,
    apply_macro: bool = True,
) -> Dict[str, Any]:
    ptype = str(pivot_type or "RESISTANCE").upper()
    spot = float(df["Close"].iloc[-1]) if df is not None and not df.empty else 0.0
    rvol = float(pillar_b.get("rvol") or 0.0)
    bar_close_pct = float(pillar_b.get("bar_close_pct") or 0.5)

    # Pillar D: Live Trigger Confirmation (Max 15 pts)
    if rvol >= 1.8:
        rvol_pts = 10.0
    elif rvol >= 1.3:
        rvol_pts = 5.0
    else:
        rvol_pts = 0.0

    if bar_close_pct >= 0.80:
        close_pts = 5.0
    elif bar_close_pct >= 0.65:
        close_pts = 2.0
    else:
        close_pts = 0.0

    score_d = round(rvol_pts + close_pts, 1)
    score_a = float(pillar_a.get("score") or 0.0)
    score_b = float(pillar_b.get("score") or 0.0)
    score_c = float(pillar_c.get("score") or 0.0)
    options_avail = bool(pillar_c.get("available"))

    if options_avail:
        raw_total = score_a + score_b + score_c + score_d
        base_prob = float(np.clip(raw_total, 0.0, 100.0))
    else:
        base_prob = float(np.clip(((score_a + score_b + score_d) / 80.0) * 100.0, 0.0, 100.0))

    breakout_buffer = 0.0015
    if ptype == "RESISTANCE":
        breakout_trigger = round(pivot_price * (1.0 + breakout_buffer), 2)
        dist_pct = round(((spot - pivot_price) / max(pivot_price, 1e-9)) * 100.0, 2)
        if spot >= pivot_price * 1.05:
            trigger_status = "EXTENDED"
        elif spot >= breakout_trigger:
            trigger_status = "TRIGGERED"
        elif dist_pct >= -1.5:
            trigger_status = "TESTING_PIVOT"
        elif dist_pct >= -5.0:
            trigger_status = "PRE_BREAKOUT"
        else:
            trigger_status = "DISTANT"
    else:
        breakout_trigger = round(pivot_price * (1.0 - breakout_buffer), 2)
        dist_pct = round(((pivot_price - spot) / max(pivot_price, 1e-9)) * 100.0, 2)
        if spot <= pivot_price * 0.95:
            trigger_status = "EXTENDED"
        elif spot <= breakout_trigger:
            trigger_status = "TRIGGERED"
        elif dist_pct >= -1.5:
            trigger_status = "TESTING_PIVOT"
        elif dist_pct >= -5.0:
            trigger_status = "PRE_BREAKOUT"
        else:
            trigger_status = "DISTANT"

    macro_ctx = _load_macro_context() if apply_macro else {
        "regime": "NEUTRAL", "score": 50.0, "macro_adj": 0.0, "size_guidance": "Normal / Walk-Forward",
    }
    applied_macro_adj = float(macro_ctx["macro_adj"])
    if applied_macro_adj < 0 and rvol >= 1.8 and trigger_status == "TRIGGERED":
        applied_macro_adj = 0.0

    total_prob = round(float(np.clip(base_prob + applied_macro_adj, 0.0, 100.0)), 1)

    cvd_div = str(pillar_b.get("cvd_divergence") or "NEUTRAL")
    rej_trend = str(pillar_b.get("rejection_vol_trend") or "NEUTRAL")
    gex_regime = str(pillar_c.get("gex_regime") or "UNAVAILABLE")

    if (
        total_prob < 45.0
        or (cvd_div in ("BEARISH_ABSORPTION", "BULLISH_ABSORPTION_TRAP") and rej_trend == "SPIKING")
        or (gex_regime == "POSITIVE_GEX_PIN_WALL" and score_b < 15.0)
    ):
        regime = "DISTRIBUTION_TRAP"
    elif total_prob >= 70.0 and (
        score_b >= 20.0
        or cvd_div in ("BULLISH_ABSORPTION", "CONSTRUCTIVE_ACCUMULATION", "BEARISH_ABSORPTION_BREAKDOWN")
        or gex_regime == "SHORT_GAMMA_ACCELERATION"
    ):
        regime = "ABSORPTION_SQUEEZE"
    else:
        regime = "NEUTRAL_CONSOLIDATION"

    if total_prob >= 75.0:
        tier = "HIGH"
    elif total_prob >= 55.0:
        tier = "MEDIUM"
    else:
        tier = "LOW"

    if regime == "DISTRIBUTION_TRAP":
        action = "AVOID_TRAP"
    elif regime == "ABSORPTION_SQUEEZE" and trigger_status in ("TRIGGERED", "TESTING_PIVOT", "PRE_BREAKOUT"):
        action = "ENTER_ON_BREAK"
    else:
        action = "WAIT_CONFIRMATION"

    rth_eligible = bool(total_prob >= 75.0 and regime == "ABSORPTION_SQUEEZE")
    inval = float(pillar_a.get("invalidation_level") or round(pivot_price * 0.96, 2))
    risk_per_share = max(abs(breakout_trigger - inval), pivot_price * 0.008)
    risk_pct = round((risk_per_share / max(breakout_trigger, 1e-9)) * 100.0, 2)
    if ptype == "RESISTANCE":
        t1_target = round(breakout_trigger + (2.0 * risk_per_share), 2)
        t2_target = round(breakout_trigger + (3.5 * risk_per_share), 2)
    else:
        t1_target = round(max(0.01, breakout_trigger - (2.0 * risk_per_share)), 2)
        t2_target = round(max(0.01, breakout_trigger - (3.5 * risk_per_share)), 2)

    touches = int(pillar_a.get("touch_count") or 0)
    poc_shift = str(pillar_b.get("poc_shift") or "FLAT")
    poc_early_val = float(pillar_b.get("poc_early") or 0.0)
    poc_recent_val = float(pillar_b.get("poc_price") or 0.0)
    poc_shift_pct = float(pillar_b.get("poc_shift_pct") or 0.0)
    va_mig_state = str(pillar_b.get("va_migration_state") or "VA_BALANCED_COIL")
    va_consec_steps = int(pillar_b.get("va_consec_steps") or 0)
    va_early = pillar_b.get("va_early") or {"val": 0.0, "poc": 0.0, "vah": 0.0}
    va_recent = pillar_b.get("va_recent") or {"val": 0.0, "poc": 0.0, "vah": 0.0}
    vsa_sig = str(pillar_b.get("vsa_signal") or "NEUTRAL")
    dyn = active_pivots or {}

    va_lbl = va_mig_state.lower().replace("_", " ")
    summary = (
        f"{touches} pivot touches ({pivot_source}), {rej_trend.lower()} rejection vol, "
        f"{va_lbl}, POC ${poc_early_val:.2f}->${poc_recent_val:.2f} ({poc_shift_pct:+.1f}%), "
        f"CVD {cvd_div.lower().replace('_', ' ')}, GEX {gex_regime.lower().replace('_', ' ')}."
    )

    return _sanitize(
        {
            "pbpe_version": "2.0",
            "ticker": str(ticker).upper().strip(),
            "timeframe": timeframe,
            "data_source": data_source,
            "spot_price": round(spot, 2),
            "pivot_price": round(pivot_price, 2),
            "pivot_source": pivot_source,
            "pivot_type": ptype,
            "dist_to_pivot_pct": dist_pct,
            "trigger_status": trigger_status,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "total_probability": total_prob,
            "confidence_tier": tier,
            "regime_classification": regime,
            "options_available": options_avail,
            "scores": {
                "pillar_a_structural": round(score_a, 1),
                "pillar_b_microstructure": round(score_b, 1),
                "pillar_c_options": round(score_c, 1) if options_avail else None,
                "pillar_d_trigger": round(score_d, 1),
                "macro_adj": round(applied_macro_adj, 1),
                "pillar_a_detail": pillar_a.get("sub_scores"),
                "pillar_b_detail": pillar_b.get("sub_scores"),
                "pillar_c_detail": pillar_c.get("sub_scores") if options_avail else None,
                "pillar_d_detail": {"rvol": round(rvol_pts, 1), "bar_close": round(close_pts, 1)},
            },
            "macro_context": {
                "regime": macro_ctx["regime"],
                "score": macro_ctx["score"],
                "macro_adj": round(applied_macro_adj, 1),
                "size_guidance": macro_ctx["size_guidance"],
            },
            "key_telemetry": {
                "touch_count": touches,
                "inter_touch_bars": pillar_a.get("inter_touch_bars", []),
                "pullback_compression_atr": pillar_a.get("pullback_compression_atr", 0.0),
                "higher_lows_confirmed": pillar_a.get("higher_lows_confirmed", False),
                "wick_ratio_trend": pillar_a.get("wick_ratio_trend", "NEUTRAL"),
                "atr_14": pillar_a.get("atr_14", 0.0),
                "rejection_vol_trend": rej_trend,
                "vsa_signal": vsa_sig,
                "poc_shift": poc_shift,
                "poc_price": pillar_b.get("poc_price", 0.0),
                "poc_early": poc_early_val,
                "poc_shift_pct": poc_shift_pct,
                "va_migration_state": va_mig_state,
                "va_consec_steps": va_consec_steps,
                "va_early": va_early,
                "va_recent": va_recent,
                "price_vs_va": pillar_b.get("price_vs_va", "UPPER_VA_ABOVE_POC"),
                "profile_shape": pillar_b.get("profile_shape", "D_SHAPE"),
                "poc_delta_pct": pillar_b.get("poc_delta_pct", 0.0),
                "net_delta_pct": pillar_b.get("net_delta_pct", 0.0),
                "overhead_hvn_wall": pillar_b.get("overhead_hvn_wall"),
                "nearest_nvpoc": pillar_b.get("nearest_nvpoc"),
                "nearest_hvn": pillar_b.get("nearest_hvn", 0.0),
                "nearest_lvn": pillar_b.get("nearest_lvn", 0.0),
                "poc_pos_in_range": pillar_b.get("poc_pos_in_range", 0.0),
                "cvd_divergence": cvd_div,
                "cvd_method": pillar_b.get("cvd_method", "bar_clv_proxy"),
                "gex_regime": gex_regime,
                "local_pivot_gex": pillar_c.get("local_pivot_gex", 0.0),
                "call_wall": pillar_c.get("call_wall"),
                "put_wall": pillar_c.get("put_wall"),
                "zero_gamma": pillar_c.get("zero_gamma"),
                "skew_delta_25d": pillar_c.get("skew_delta_25d"),
                "call_vol_pct": pillar_c.get("call_vol_pct"),
                "call_oi_delta_pct": pillar_c.get("call_oi_delta_pct"),
                "options_flow_source": pillar_c.get("flow_source", "unavailable"),
                "rvol": rvol,
                "rvol_mode": pillar_b.get("rvol_mode", "completed_bar"),
                "bar_close_pct": bar_close_pct,
            },
            "amt_context": {
                "va_migration_state": va_mig_state,
                "va_window_label": pillar_b.get("va_window_label", "PREV 5D -> 5D"),
                "va_consec_steps": va_consec_steps,
                "va_early": va_early,
                "va_recent": va_recent,
                "poc_early": poc_early_val,
                "poc_price": poc_recent_val,
                "poc_shift_pct": poc_shift_pct,
                "price_vs_va": pillar_b.get("price_vs_va", "UPPER_VA_ABOVE_POC"),
                "profile_shape": pillar_b.get("profile_shape", "D_SHAPE"),
                "poc_delta_pct": pillar_b.get("poc_delta_pct", 0.0),
                "net_delta_pct": pillar_b.get("net_delta_pct", 0.0),
                "overhead_hvn_wall": pillar_b.get("overhead_hvn_wall"),
                "nearest_nvpoc": pillar_b.get("nearest_nvpoc"),
                "tpo_conflict": False,
                "tpo_conflict_reason": None,
            },
            "chart_overlay": {
                "pivot_price": round(pivot_price, 2),
                "pivot_source": pivot_source,
                "breakout_trigger": breakout_trigger,
                "invalidation_level": round(inval, 2),
                "t1_target": t1_target,
                "t2_target": t2_target,
                "poc_price": pillar_b.get("poc_price", 0.0),
                "poc_early": poc_early_val,
                "vah_price": va_recent.get("vah", 0.0),
                "val_price": va_recent.get("val", 0.0),
                "nearest_nvpoc": pillar_b.get("nearest_nvpoc"),
                "call_wall": pillar_c.get("call_wall"),
                "trendline_coords": dyn.get("trendline_coords", []),
                "touch_points": pillar_a.get("touch_points", []),
                "active_pivots": dyn,
            },
            "execution_guidance": {
                "action": action,
                "invalidation_level": round(inval, 2),
                "breakout_trigger": breakout_trigger,
                "t1_target": t1_target,
                "t2_target": t2_target,
                "risk_pct": risk_pct,
                "size_guidance": macro_ctx["size_guidance"],
                "rth_telegram_eligible": rth_eligible,
                "summary": summary,
            },
        }
    )


def evaluate_df_pbpe(
    ticker: str,
    df: pd.DataFrame,
    timeframe: str = "1D",
    data_source: str = "dataframe",
    pivot_override: Optional[float] = None,
    pivot_type: str = "RESISTANCE",
    use_live_gex: bool = True,
    db_rows: Optional[List[Dict[str, Any]]] = None,
    structural_levels: Optional[Dict[str, Any]] = None,
    pivot_mode: str = "auto",
    include_mtf: bool = False,
    apply_macro: bool = True,
) -> Dict[str, Any]:
    """Score PBPE directly from an already-loaded OHLCV DataFrame."""
    if df is None or len(df) < 10:
        return {
            "pbpe_version": "2.0",
            "ticker": str(ticker).upper().strip(),
            "error": "Insufficient OHLCV bars for PBPE evaluation",
            "total_probability": 0.0,
            "confidence_tier": "LOW",
            "regime_classification": "NEUTRAL_CONSOLIDATION",
            "scores": {"pillar_a_structural": 0.0, "pillar_b_microstructure": 0.0, "pillar_c_options": None, "pillar_d_trigger": 0.0},
            "key_telemetry": {},
            "execution_guidance": {"action": "WAIT_CONFIRMATION", "rth_telegram_eligible": False, "summary": "Insufficient price history."},
        }

    pivot_price, pivot_source, active_pivots = detect_active_pivot(
        df,
        pivot_override=pivot_override,
        pivot_type=pivot_type,
        timeframe=timeframe,
        structural_levels=structural_levels,
        pivot_mode=pivot_mode,
    )
    pillar_a = analyze_structural_compression(df, pivot_price, pivot_type=pivot_type, timeframe=timeframe)
    pillar_b = analyze_microstructure(df, pivot_price, pillar_a["touch_indices"], pivot_type=pivot_type, timeframe=timeframe)
    spot = float(df["Close"].iloc[-1])
    pillar_c = analyze_options_positioning(
        ticker,
        spot_price=spot,
        pivot_price=pivot_price,
        pivot_type=pivot_type,
        use_live_gex=use_live_gex,
        db_rows=db_rows,
    )
    return _score_from_components(
        ticker=ticker,
        df=df,
        timeframe=timeframe,
        data_source=data_source,
        pivot_price=pivot_price,
        pivot_source=pivot_source,
        pivot_type=pivot_type,
        pillar_a=pillar_a,
        pillar_b=pillar_b,
        pillar_c=pillar_c,
        active_pivots=active_pivots,
        apply_macro=apply_macro,
    )


def _compute_mtf_confluence(
    primary_res: Dict[str, Any],
    ticker: str,
    tf_used: str,
    pivot_type: str,
    pivot_mode: str,
) -> Dict[str, Any]:
    """Evaluate complement timeframe (15m when primary is 1D, or 1D when primary is intraday)."""
    sec_tf = "15m" if str(tf_used) == "1D" else "1D"
    try:
        df_sec, sec_tf_used, sec_src = load_ohlcv_bars(ticker, timeframe=sec_tf, lookback=120)
        sec_res = evaluate_df_pbpe(
            ticker=ticker,
            df=df_sec,
            timeframe=sec_tf_used,
            data_source=sec_src,
            pivot_override=None,
            pivot_type=pivot_type,
            use_live_gex=False,
            db_rows=None,
            structural_levels=None,
            pivot_mode=pivot_mode,
            include_mtf=False,
            apply_macro=False,
        )
    except Exception:
        sec_res = {}

    if not sec_res or sec_res.get("error"):
        return {}

    htf = primary_res if str(tf_used) == "1D" else sec_res
    ltf = sec_res if str(tf_used) == "1D" else primary_res
    h_prob = float(htf.get("total_probability") or 0.0)
    l_prob = float(ltf.get("total_probability") or 0.0)
    h_reg = str(htf.get("regime_classification") or "NEUTRAL_CONSOLIDATION")
    l_reg = str(ltf.get("regime_classification") or "NEUTRAL_CONSOLIDATION")

    if h_reg == "ABSORPTION_SQUEEZE" and l_reg == "ABSORPTION_SQUEEZE":
        alignment = "ALIGNED_SQUEEZE"
    elif h_reg == "DISTRIBUTION_TRAP" or l_reg == "DISTRIBUTION_TRAP":
        alignment = "CONFLICTING_TRAP" if (h_prob >= 60 or l_prob >= 60) else "DIVERGENT"
    elif h_prob >= 55.0 and l_prob >= 55.0:
        alignment = "CONSTRUCTIVE"
    else:
        alignment = "NEUTRAL"

    return {
        "htf_tf": htf.get("timeframe", "1D"),
        "htf_prob": round(h_prob, 1),
        "htf_regime": h_reg,
        "htf_pivot": htf.get("pivot_price"),
        "ltf_tf": ltf.get("timeframe", "15m"),
        "ltf_prob": round(l_prob, 1),
        "ltf_regime": l_reg,
        "ltf_pivot": ltf.get("pivot_price"),
        "alignment": alignment,
    }


def evaluate_pivot_breakout(
    ticker: str,
    timeframe: str = "1D",
    pivot_override: Optional[float] = None,
    pivot_type: str = "RESISTANCE",
    use_live_gex: bool = True,
    force_refresh: bool = False,
    pivot_mode: str = "auto",
    include_mtf: bool = True,
) -> Dict[str, Any]:
    """Single-ticker PBPE 2.0 entrypoint with TTL cache."""
    sym = str(ticker).upper().strip()
    tf_req = str(timeframe or "1D").strip()
    ptype = str(pivot_type or "RESISTANCE").upper().strip()
    pmode = str(pivot_mode or "auto").lower().strip()
    pov_key = f"{float(pivot_override):.4f}" if (pivot_override is not None and float(pivot_override) > 0) else pmode
    cache_key = f"v2:{sym}:{tf_req}:{ptype}:{pov_key}:{int(bool(use_live_gex))}:{int(bool(include_mtf))}"
    ttl = 60 if _is_rth_now() else 300
    now_ts = time.time()

    if not force_refresh:
        with _CACHE_LOCK:
            hit = _PBPE_CACHE.get(cache_key)
        if hit and (now_ts - hit[1]) < ttl:
            return hit[0]

    df, tf_used, data_source = load_ohlcv_bars(sym, timeframe=tf_req, lookback=160)
    struct_map = _load_structural_levels_map()
    res = evaluate_df_pbpe(
        ticker=sym,
        df=df,
        timeframe=tf_used,
        data_source=data_source,
        pivot_override=pivot_override,
        pivot_type=ptype,
        use_live_gex=use_live_gex,
        db_rows=None,
        structural_levels=struct_map.get(sym),
        pivot_mode=pmode,
        include_mtf=False,
        apply_macro=True,
    )
    if include_mtf and not res.get("error"):
        mtf = _compute_mtf_confluence(res, sym, tf_used, ptype, pmode)
        if mtf:
            res["mtf_confluence"] = _sanitize(mtf)

    # Enrich live PBPE response with cached Market Profile / 30m TPO context
    if not res.get("error"):
        amt_rec = _load_cached_amt_context(sym)
        if amt_rec:
            amt_ctx = dict(res.get("amt_context") or {})
            tpo_sum = amt_rec.get("tpo_summary") or {}
            vetoes = list(amt_rec.get("vetoes") or [])
            tpo_conflict = bool("INTRADAY_TPO_CONFLICT" in vetoes)
            tpo_conflict_reason = amt_rec.get("tpo_conflict_reason")
            intra_mig = tpo_sum.get("intraday_poc_migration")
            eighty_rule = tpo_sum.get("eighty_pct_rule")

            amt_ctx.update({
                "amt_score": amt_rec.get("amt_score"),
                "amt_playbook": amt_rec.get("playbook_label"),
                "mp_va_migration_state": amt_rec.get("va_migration_state"),
                "session_va_vs_prev": amt_rec.get("session_va_vs_prev"),
                "va_timeframe_conflict": bool(amt_rec.get("va_timeframe_conflict", False)),
                "tpo_day_type": tpo_sum.get("day_type"),
                "tpo_open_type": tpo_sum.get("open_type"),
                "tpo_intraday_poc_migration": intra_mig,
                "tpo_eighty_pct_rule": eighty_rule,
                "tpo_conflict": tpo_conflict,
                "tpo_conflict_reason": tpo_conflict_reason,
            })
            res["amt_context"] = _sanitize(amt_ctx)

            amt_tpo_adj = 0.0
            if ptype == "RESISTANCE":
                if tpo_conflict:
                    amt_tpo_adj = -10.0
                elif intra_mig == "MIGRATING_UP" or eighty_rule == "ACTIVE_LONG":
                    amt_tpo_adj = 4.0

            if amt_tpo_adj != 0.0:
                new_prob = round(float(np.clip(float(res.get("total_probability") or 0.0) + amt_tpo_adj, 0.0, 100.0)), 1)
                res["total_probability"] = new_prob
                res["scores"]["amt_tpo_adj"] = amt_tpo_adj
                if new_prob >= 75.0:
                    res["confidence_tier"] = "HIGH"
                elif new_prob >= 55.0:
                    res["confidence_tier"] = "MEDIUM"
                else:
                    res["confidence_tier"] = "LOW"
                if tpo_conflict:
                    res["execution_guidance"]["rth_telegram_eligible"] = False
                    res["execution_guidance"]["summary"] = (
                        f"{res['execution_guidance']['summary']} [WARNING: {tpo_conflict_reason or 'Intraday TPO Conflict'} (-10% PBPE)]."
                    )
                elif amt_tpo_adj > 0:
                    res["execution_guidance"]["summary"] = (
                        f"{res['execution_guidance']['summary']} [TPO Tailwind: {intra_mig or eighty_rule} (+4% PBPE)]."
                    )
            else:
                res["scores"]["amt_tpo_adj"] = 0.0

    if not res.get("error"):
        with _CACHE_LOCK:
            _PBPE_CACHE[cache_key] = (res, now_ts)
    return res


def batch_evaluate_pbpe(
    tickers: List[str],
    pivots: Optional[Dict[str, float]] = None,
    timeframe: str = "1D",
    use_live_gex: bool = False,
    pivot_type: str = "RESISTANCE",
    pivot_mode: str = "auto",
) -> Dict[str, Dict[str, Any]]:
    """Fast batch PBPE 2.0 evaluation using single DuckDB & SQLite queries."""
    clean = sorted({str(t).upper().strip() for t in tickers if t})
    if not clean:
        return {}

    piv_map = {str(k).upper().strip(): float(v) for k, v in (pivots or {}).items() if v is not None and float(v) > 0}
    tf = str(timeframe or "1D").strip()
    struct_map = _load_structural_levels_map()
    opt_map = load_batch_options_summary(clean)

    results: Dict[str, Dict[str, Any]] = {}
    if tf == "1D":
        ohlcv_map = load_batch_daily_ohlcv(clean, lookback=120)
        for sym in clean:
            df = ohlcv_map.get(sym)
            if df is None or len(df) < 15:
                continue
            results[sym] = evaluate_df_pbpe(
                ticker=sym,
                df=df,
                timeframe="1D",
                data_source="daily_ohlcv_parquet",
                pivot_override=piv_map.get(sym),
                pivot_type=pivot_type,
                use_live_gex=use_live_gex,
                db_rows=opt_map.get(sym, []),
                structural_levels=struct_map.get(sym),
                pivot_mode=pivot_mode,
                include_mtf=False,
                apply_macro=True,
            )
    else:
        for sym in clean:
            df, tf_used, d_src = load_ohlcv_bars(sym, timeframe=tf, lookback=120)
            if df is None or len(df) < 15:
                continue
            results[sym] = evaluate_df_pbpe(
                ticker=sym,
                df=df,
                timeframe=tf_used,
                data_source=d_src,
                pivot_override=piv_map.get(sym),
                pivot_type=pivot_type,
                use_live_gex=use_live_gex,
                db_rows=opt_map.get(sym, []),
                structural_levels=struct_map.get(sym),
                pivot_mode=pivot_mode,
                include_mtf=False,
                apply_macro=True,
            )

    return results
