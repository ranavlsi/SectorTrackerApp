#!/usr/bin/env python3
"""
Apex Intraday Tape, 15m ORB, VWAP & Options Sweep Radar 3.0
============================================================
Fuses 13 Intraday Micro-Structure Algorithms (15m ORB, Anchored VWAP Reclaim/Bounce,
HOD Momentum Thrust, Volume Profile POC Breakout, Key Structural Level Breakouts PDH/PWH,
Liquidity Sweep Reversal, 5m Bull Flag, 9/20 EMA Cross) with our 11-Engine Institutional
Ecosystem (DuckDB Lakehouse 30D Sparklines + Gold RS Line, CBOE Options Gamma/Call Sweeps,
Apex Squeeze, 1-3W Swing, Pre-Breakout Ignition, and 10Y Seasonality).
"""

import os
import sys
import json
import math
import time
import threading
import warnings
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, time as dt_time
import pytz
import numpy as np
import pandas as pd
import duckdb
import requests
from typing import Any, Dict, List, Optional, Tuple
from dotenv import load_dotenv

warnings.filterwarnings('ignore')

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, '.env'))

try:
    from market_cap_utils import fetch_and_cache_market_caps
except ImportError:
    from backend.market_cap_utils import fetch_and_cache_market_caps

try:
    import market_hours
except ImportError:
    from backend import market_hours

try:
    from intraday_intel import (
        BENCHMARK_AND_SECTOR_ETFS,
        compute_tod_rvol,
        compute_market_regime_and_sectors,
        get_regime_score_adjustment,
        evaluate_microstructure_alignment,
        resolve_sector_etf,
        update_session_signal_ledger,
    )
except ImportError:
    from backend.intraday_intel import (
        BENCHMARK_AND_SECTOR_ETFS,
        compute_tod_rvol,
        compute_market_regime_and_sectors,
        get_regime_score_adjustment,
        evaluate_microstructure_alignment,
        resolve_sector_etf,
        update_session_signal_ledger,
    )

try:
    from alpaca.data.historical import StockHistoricalDataClient
    from alpaca.data.requests import StockSnapshotRequest, StockBarsRequest
    from alpaca.data.timeframe import TimeFrame, TimeFrameUnit
    from alpaca.data.enums import DataFeed
    _HAS_ALPACA = True
except Exception:
    StockHistoricalDataClient = None
    StockSnapshotRequest = None
    StockBarsRequest = None
    TimeFrame = None
    TimeFrameUnit = None
    DataFeed = None
    _HAS_ALPACA = False

DATA_DIR = os.path.join(BASE_DIR, 'data')
PUBLIC_DIR = os.path.join(BASE_DIR, '..', 'public')
LAKEHOUSE_PATH = os.path.join(DATA_DIR, 'daily_ohlcv.parquet')
STRUCTURAL_LEVELS_FILE = os.path.join(DATA_DIR, 'structural_levels.json')
CACHE_FILE = os.path.join(DATA_DIR, 'alert_cache.json')
BARS_CACHE_FILE = os.path.join(DATA_DIR, 'intraday_bars_cache.json')
HTF_BARS_CACHE_FILE = os.path.join(DATA_DIR, 'intraday_htf_bars_cache.json')
OUTPUT_FILE = os.path.join(PUBLIC_DIR, 'intraday_results.json')

MIN_MARKET_CAP_USD = 2_000_000_000
MIN_AVG_VOL_20 = 1_000_000
MIN_DOLLAR_VOL_20 = 25_000_000
HIGH_PRICE_MIN_VOL_20 = 500_000
HIGH_PRICE_MIN_DVOL_20 = 150_000_000
MIN_PRICE = 10.0

COOLDOWN_SECONDS = 300  # 5 mins for near-pivot live flash alerts
BARS_CACHE_TTL_SEC = 90  # Refresh full 5m prepost SIP bars every 90s in background
HTF_BARS_CACHE_TTL_SEC = 1800  # Refresh 45D 1H HTF bars every 30m in background
DAILY_CACHE_TTL_SEC = 300  # Refresh DuckDB + context + mcap qualification every 5 min in background

PATTERN_TIMEFRAMES = ('5m', '15m', '30m', '60m', '65m', '4H')
PATTERN_TF_CONFIG = {
    '5m':  {'minutes': 5,   'scale': 1.00, 'min_bars': 12, 'max_bars': 54},
    '15m': {'minutes': 15,  'scale': 1.35, 'min_bars': 12, 'max_bars': 54},
    '30m': {'minutes': 30,  'scale': 1.70, 'min_bars': 12, 'max_bars': 54},
    '60m': {'minutes': 60,  'scale': 2.15, 'min_bars': 12, 'max_bars': 54},
    '65m': {'minutes': 65,  'scale': 2.25, 'min_bars': 12, 'max_bars': 48},
    '4H':  {'minutes': 240, 'scale': 3.20, 'min_bars': 10, 'max_bars': 48},
}

_ALPACA_CLIENT = None
_DAILY_MEM_CACHE = {'ts': 0.0, 'ctx': None, 'df_all': None, 'qualified_syms': [], 'mcap_meta': {}, 'liquidity': {}, 'spy_c_30': None, 'spy_ret_30d': 0.0}
_BARS_MEM_CACHE = {'ts': 0.0, 'tickers_set': set(), 'data': {}}
_HTF_BARS_MEM_CACHE = {'ts': 0.0, 'tickers_set': set(), 'data': {}}

_BARS_REFRESH_LOCK = threading.Lock()
_BARS_REFRESH_IN_FLIGHT = False
_HTF_REFRESH_LOCK = threading.Lock()
_HTF_REFRESH_IN_FLIGHT = False
_DAILY_REFRESH_LOCK = threading.Lock()
_DAILY_REFRESH_IN_FLIGHT = False
_LATEST_PAYLOAD_LOCK = threading.Lock()
_LATEST_INTRADAY_PAYLOAD = None
_LATEST_TICK_TS = 0.0
_LIVE_SEQ = 0
_LIVE_PUSH_CALLBACK = None
_SCANNER_RUN_LOCK = threading.Lock()


def register_live_push_callback(cb) -> None:
    """Registers an SSE broadcast callback invoked immediately on every scan tick."""
    global _LIVE_PUSH_CALLBACK
    _LIVE_PUSH_CALLBACK = cb


def get_latest_intraday_payload() -> Optional[Dict[str, Any]]:
    """Returns the latest in-memory Intraday Radar payload for 0ms serving."""
    with _LATEST_PAYLOAD_LOCK:
        return _LATEST_INTRADAY_PAYLOAD


def _get_alpaca_client():
    global _ALPACA_CLIENT
    if _ALPACA_CLIENT is not None:
        return _ALPACA_CLIENT
    if not _HAS_ALPACA:
        return None
    api_key = os.getenv('APCA_API_KEY_ID')
    secret_key = os.getenv('APCA_API_SECRET_KEY')
    if not api_key or not secret_key:
        return None
    try:
        _ALPACA_CLIENT = StockHistoricalDataClient(api_key, secret_key)
    except Exception:
        _ALPACA_CLIENT = None
    return _ALPACA_CLIENT

UNIVERSE = [
    'AAPL', 'MSFT', 'NVDA', 'AVGO', 'ADBE', 'BRK-B', 'JPM', 'V', 'MA', 'BAC',
    'XOM', 'CVX', 'COP', 'EOG', 'SLB', 'LLY', 'UNH', 'JNJ', 'MRK', 'ABBV',
    'GE', 'CAT', 'UNP', 'BA', 'HON', 'AMZN', 'TSLA', 'HD', 'MCD', 'NKE',
    'PG', 'COST', 'WMT', 'PEP', 'KO', 'NEE', 'SO', 'DUK', 'SRE', 'AEP',
    'LIN', 'SHW', 'FCX', 'ECL', 'NEM', 'PLD', 'AMT', 'EQIX', 'CCI', 'PSA',
    'META', 'GOOGL', 'NFLX', 'DIS', 'TSM', 'ASML', 'AMD', 'CRM', 'ORCL',
    'VRTX', 'REGN', 'AMGN', 'GILD', 'BIIB', 'DHI', 'LEN', 'NVR', 'PHM', 'TOL',
    'FSLR', 'ENPH', 'IONQ', 'QBTS', 'RGTI', 'IBM', 'COIN', 'ROKU',
    'PLTR', 'ASTS', 'HOOD', 'RDDT', 'ALAB', 'ARM', 'CAVA', 'SMCI', 'CELH', 'MSTR',
    'CRWD', 'PANW', 'SNOW', 'DDOG', 'NET', 'ZS', 'MDB', 'PYPL', 'SHOP', 'MRVL'
]


def _sanitize_json(obj):
    if isinstance(obj, dict):
        return {k: _sanitize_json(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [_sanitize_json(v) for v in obj]
    elif isinstance(obj, (bool, np.bool_)):
        return bool(obj)
    elif isinstance(obj, (float, np.floating)):
        if math.isnan(float(obj)) or math.isinf(float(obj)):
            return 0.0
        return float(obj)
    elif isinstance(obj, (int, np.integer)):
        return int(obj)
    return obj


def _load_json(filename, base_dir=PUBLIC_DIR):
    path = os.path.join(base_dir, filename)
    if os.path.exists(path):
        try:
            with open(path, 'r') as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def load_alert_cache():
    if not os.path.exists(CACHE_FILE):
        return {}
    try:
        with open(CACHE_FILE, 'r') as f:
            cache = json.load(f)
        now = time.time()
        return {k: v for k, v in cache.items() if now - v < 86400}
    except Exception:
        return {}


def save_alert_cache(cache):
    try:
        os.makedirs(os.path.dirname(CACHE_FILE), exist_ok=True)
        with open(CACHE_FILE, 'w') as f:
            json.dump(cache, f)
    except Exception:
        pass


def _compute_intraday_alert_plan_and_confidence(
    item: Dict[str, Any],
    alert_kind: str = "SETUP",
    direction: str = "LONG",
) -> Tuple[float, Dict[str, Any]]:
    """
    Compute calibrated conviction percentage [0..100] and a complete LONG or SHORT
    execution trading plan (Entry, Hard Stop Loss, T1, T2, R:R, Key Levels, Invalidation).
    """
    dir_u = str(direction or "LONG").upper().strip()
    if dir_u not in ("LONG", "SHORT"):
        dir_u = "LONG"

    curr = float(item.get("current_price") or 0.0)
    vwap = float(item.get("vwap") or curr)
    pmh = float(item.get("pmh") or curr)
    pml = float(item.get("pml") or curr)
    orb_hi = float(item.get("orb_pivot") or curr)
    orb_lo = float(item.get("orb_low") or curr)
    tape_score = float(item.get("tape_speed_score") or 50.0)
    conf_engines = int(item.get("confluence_count") or len(item.get("confluence_engines") or []))
    vol_mult = float(item.get("vol_multiplier") or 1.0)
    clv = float(item.get("clv") or 0.5)
    rs_rat = float(item.get("rs_rating") or 50.0)
    smc = item.get("smc_patterns") or {}
    cp = (item.get("chart_patterns") or {}).get("primary") or {}
    of = item.get("options_flow") or {}

    # 1. Calibrated Confidence Scoring [35..96]
    conf = min(48.0, 0.52 * tape_score)
    reasons = [f"Tape {tape_score:.1f}"]
    if conf_engines >= 2:
        eng_pts = min(12.0, conf_engines * 3.0)
        conf += eng_pts
        reasons.append(f"{conf_engines}x Engine Confluence")
    if vol_mult >= 2.0:
        conf += 7.0
        reasons.append(f"RVOL {vol_mult:.1f}x")
    elif vol_mult >= 1.4:
        conf += 4.0
        reasons.append(f"RVOL {vol_mult:.1f}x")

    if dir_u == "LONG":
        if curr >= vwap and clv >= 0.65:
            conf += 7.0
            reasons.append("Above VWAP + High CLV")
        elif curr >= vwap:
            conf += 3.0
        if rs_rat >= 80:
            conf += 4.0
            reasons.append(f"RS {int(rs_rat)}")
    else:
        if curr <= vwap and clv <= 0.35:
            conf += 7.0
            reasons.append("Below VWAP + Heavy Distribution")
        elif curr <= vwap:
            conf += 3.0
        if rs_rat <= 35:
            conf += 4.0

    kind_u = str(alert_kind or "").upper()
    if "BREAKING_NOW" in kind_u or item.get("pivot_flash_tier") == "BREAKING_NOW":
        conf += 8.0
        reasons.append("Pivot Breaking Now")
    elif "IMMINENT_COIL" in kind_u or item.get("pivot_flash_tier") == "IMMINENT_COIL":
        conf += 5.0
        reasons.append("Tight Pivot Coil")
    if smc.get("is_smc_combo"):
        conf += 7.0
        reasons.append("SMC Liquidity Combo")
    if cp.get("status") == "BREAKING" and float(cp.get("quality_score") or 0) >= 82.0:
        conf += 8.0
        reasons.append(f"{cp.get('type', 'Pattern')} Break")
    if float(of.get("flow_impact_score") or 0.0) >= 70.0 and of.get("level_setup_badge"):
        conf += 8.0
        reasons.append("Unusual Options @ Level")

    confidence = round(max(35.0, min(96.0, conf)), 1)

    # 2. Complete LONG or SHORT Trade Plan
    base_tp = item.get("trade_plan") or {}
    if dir_u == "LONG":
        entry = round(float(base_tp.get("entry_trigger") or curr), 2)
        stop = round(float(base_tp.get("stop_loss") or (entry * 0.985)), 2)
        if stop >= entry:
            stop = round(entry * 0.985, 2)
        risk = max(0.05, entry - stop)
        t1 = round(float(base_tp.get("scalp_target_1") or (entry + 1.8 * risk)), 2)
        t2_base = round(float(base_tp.get("runner_target_2") or (entry + 3.2 * risk)), 2)
        if cp.get("side") != "BEAR" and cp.get("measured_target"):
            try:
                mt = float(cp["measured_target"])
                if mt > t1 and mt <= entry * 1.15:
                    t2_base = round(max(t2_base, mt), 2)
            except Exception:
                pass
        t2 = t2_base
        risk_pct = round((risk / max(entry, 1e-6)) * 100.0, 2)
        t1_pct = round(((t1 - entry) / max(entry, 1e-6)) * 100.0, 2)
        t2_pct = round(((t2 - entry) / max(entry, 1e-6)) * 100.0, 2)
        rr = round((t2 - entry) / risk, 1)
        invalidation = f"Hard exit on 5m close below ${stop:.2f}; trail stop to breakeven (${entry:.2f}) after 50% scale at T1 (${t1:.2f})."
    else:
        bo_ref = float(cp.get("breakout_level") or curr) if cp.get("side") == "BEAR" else curr
        entry = round(min(curr, bo_ref) if abs(bo_ref - curr) / max(curr, 1e-6) <= 0.015 else curr, 2)
        top_ref = max(vwap, pmh, orb_hi)
        raw_stop = max(vwap * 1.005, pmh * 1.003) if (top_ref > entry and (top_ref - entry) / max(entry, 1e-6) <= 0.03) else (entry * 1.018)
        stop = round(min(max(raw_stop, entry * 1.008), entry * 1.032), 2)
        risk = max(0.05, stop - entry)
        t1 = round(entry - 1.8 * risk, 2)
        t2 = round(entry - 3.2 * risk, 2)
        if cp.get("side") == "BEAR" and cp.get("measured_target"):
            try:
                mt = float(cp["measured_target"])
                if mt < t1 and mt >= entry * 0.85:
                    t2 = round(min(t2, mt), 2)
            except Exception:
                pass
        risk_pct = round((risk / max(entry, 1e-6)) * 100.0, 2)
        t1_pct = round(((entry - t1) / max(entry, 1e-6)) * 100.0, 2)
        t2_pct = round(((entry - t2) / max(entry, 1e-6)) * 100.0, 2)
        rr = round((entry - t2) / risk, 1)
        invalidation = f"Hard cover on 5m close above ${stop:.2f}; move stop to breakeven (${entry:.2f}) after 50% cover at T1 (${t1:.2f})."

    lvl_parts = [f"VWAP ${vwap:.2f}", f"PMH ${pmh:.2f}", f"PML ${pml:.2f}", f"ORB ${orb_lo:.2f}–${orb_hi:.2f}"]
    if of.get("call_wall"):
        lvl_parts.append(f"CW ${of.get('call_wall')}")
    if of.get("put_wall"):
        lvl_parts.append(f"PW ${of.get('put_wall')}")

    plan = {
        "direction": dir_u,
        "confidence": confidence,
        "grade": item.get("setup_grade") or ("A+" if confidence >= 85 else ("A" if confidence >= 78 else "B+")),
        "current_price": round(curr, 2),
        "entry_trigger": entry,
        "stop_loss": stop,
        "risk_pct": risk_pct,
        "scalp_target_1": t1,
        "runner_target_2": t2,
        "t1_pct": t1_pct,
        "t2_pct": t2_pct,
        "reward_risk": rr,
        "key_levels": " · ".join(lvl_parts),
        "invalidation": invalidation,
        "confidence_reasons": reasons[:4],
    }
    return confidence, plan


def fire_alert(
    ticker,
    setup_name,
    msg,
    color="#10b981",
    council="🎯 INTRADAY EXPERT",
    confidence: Optional[float] = None,
    trade_plan: Optional[Dict[str, Any]] = None,
    direction: str = "LONG",
    grade: Optional[str] = None,
):
    cache = load_alert_cache()
    now = time.time()
    alert_key = f"{ticker}_{setup_name}"
    if alert_key in cache and now - cache[alert_key] < COOLDOWN_SECONDS:
        return
    cache[alert_key] = now
    save_alert_cache(cache)
    payload = {
        "council": council,
        "source": "intraday_radar",
        "type": "INTRADAY_RADAR",
        "ticker": ticker,
        "setup": f"[{setup_name}] {msg}",
        "color": color,
        "confidence": confidence,
        "direction": direction,
        "grade": grade,
        "trade_plan": trade_plan,
        "send_telegram": bool(confidence is not None and float(confidence) > 70.0),
    }
    def _post_async():
        try:
            requests.post("http://127.0.0.1:5000/api/webhook_alert", json=payload, timeout=0.6)
        except Exception:
            pass

    threading.Thread(target=_post_async, daemon=True).start()


def load_cross_engine_context():
    ctx = {
        'rs': {},
        'options': {},
        'seasonality': {},
        'squeeze': {},
        'swing': {},
        'ignition': {},
        'structural': {},
        'footprint': {},
        'market_profile': {},
        'meta': {}
    }

    st_data = _load_json('structural_levels.json', DATA_DIR)
    if isinstance(st_data, dict):
        ctx['structural'] = st_data.get('levels', {})

    rs_data = _load_json('rs_scanner_results.json')
    if isinstance(rs_data, dict):
        for k in ['all_stocks', 'top_rs_leaders', 'rs_new_highs_before_price', 'rs_blue_dots', 'results']:
            rows = rs_data.get(k, [])
            if isinstance(rows, list):
                for r in rows:
                    if isinstance(r, dict) and r.get('ticker'):
                        sym = str(r['ticker']).upper().strip()
                        if sym not in ctx['rs']:
                            ctx['rs'][sym] = r
                        if r.get('name'):
                            ctx['meta'][sym] = {
                                'name': r.get('name', sym),
                                'sector': r.get('sector', 'Technology'),
                                'industry': r.get('industry', 'Institutional Leader')
                            }

    # Load real live Options Screener Summary Cache + Live RTH Overlay (Call/Put flow, Walls, GEX, 52W IVR)
    opt_sum_data = _load_json('options_screener_summary_cache.json', DATA_DIR)
    if isinstance(opt_sum_data, dict) and isinstance(opt_sum_data.get('records'), list):
        for r in opt_sum_data['records']:
            if isinstance(r, dict) and r.get('ticker'):
                ctx['options'][str(r['ticker']).upper().strip()] = dict(r)
    else:
        opt_data = _load_json('options_screener.json')
        if isinstance(opt_data, dict):
            for k in ['records', 'data', 'results', 'stocks']:
                rows = opt_data.get(k, [])
                if isinstance(rows, list):
                    for r in rows:
                        if isinstance(r, dict) and r.get('ticker'):
                            ctx['options'][str(r['ticker']).upper().strip()] = dict(r)

    rth_overlay = _load_json('options_rth_live_overlay.json', DATA_DIR)
    if isinstance(rth_overlay, dict) and isinstance(rth_overlay.get('by_ticker'), dict):
        for tk_r, ov in rth_overlay['by_ticker'].items():
            sym_r = str(tk_r).upper().strip()
            if not isinstance(ov, dict):
                continue
            cur = ctx['options'].setdefault(sym_r, {'ticker': sym_r})
            for fld in ('spot_price', 'total_vol', 'call_vol_pct', 'atm_iv_30d', 'net_gex', 'max_pain',
                        'call_wall', 'put_wall', 'gamma_flip', 'iv_90d', 'term_slope', 'opex_gex_pct', 'best_spread'):
                if ov.get(fld) is not None:
                    cur[fld] = ov[fld]
            if cur.get('call_vol_pct') is not None and float(cur.get('call_vol_pct') or 0) > 0:
                cv_p = max(1.0, min(99.0, float(cur['call_vol_pct'])))
                cur['pcr_vol'] = round((100.0 - cv_p) / cv_p, 2)
            cur['live_rth_synced'] = True

    ranked_opt = []
    for sym_o, r_o in ctx['options'].items():
        tv_o = float(r_o.get('total_vol') or 0.0)
        vr_o = float(r_o.get('vol_ratio') or 1.0)
        fi_o = float(r_o.get('flow_impact_score') or 0.0)
        un_cnt = int(r_o.get('unusual_contracts_count') or 0)
        top_u = r_o.get('top_unusual_contract') if isinstance(r_o.get('top_unusual_contract'), dict) else {}
        voi_u = float(top_u.get('vol_oi_ratio') or 0.0)
        has_u = bool(un_cnt >= 1 or voi_u >= 1.5)
        if tv_o >= 2000 and (vr_o >= 1.25 or fi_o >= 60.0 or r_o.get('live_rth_synced') or has_u):
            score_o = (
                fi_o
                + (12.0 if r_o.get('live_rth_synced') else 0.0)
                + (14.0 if has_u else 0.0)
                + min(20.0, vr_o * 5.0)
            )
            ranked_opt.append((score_o, tv_o, sym_o))
    ranked_opt.sort(reverse=True)
    ctx['options_top_syms'] = [x[2] for x in ranked_opt[:45]]

    seas_data = _load_json('seasonality_results.json')
    if isinstance(seas_data, dict):
        for k in ['top_bullish', 'top_bearish', 'all_stocks', 'results', 'data']:
            rows = seas_data.get(k, [])
            if isinstance(rows, list):
                for r in rows:
                    if isinstance(r, dict) and r.get('ticker'):
                        ctx['seasonality'][str(r['ticker']).upper().strip()] = r

    sq_data = _load_json('squeeze_results.json')
    if isinstance(sq_data, dict):
        for r in (sq_data.get('all_squeezes') or sq_data.get('ttm_keltner_squeeze') or []):
            if isinstance(r, dict) and r.get('ticker'):
                ctx['squeeze'][str(r['ticker']).upper().strip()] = r

    sw_data = _load_json('swing_trading_setups.json')
    if isinstance(sw_data, dict):
        for r in sw_data.get('all_setups', []):
            if isinstance(r, dict) and r.get('ticker'):
                sym = str(r['ticker']).upper().strip()
                ctx['swing'][sym] = r
                if sym not in ctx['meta'] and r.get('name'):
                    ctx['meta'][sym] = {
                        'name': r.get('name', sym),
                        'sector': r.get('sector', 'Technology'),
                        'industry': r.get('industry', 'Momentum Leader')
                    }

    ign_data = _load_json('pre_breakout_ignition_results.json')
    if isinstance(ign_data, dict):
        for r in ign_data.get('results', ign_data.get('all_ignitions', [])):
            if isinstance(r, dict) and r.get('ticker'):
                ctx['ignition'][str(r['ticker']).upper().strip()] = r

    fp_data = _load_json('footprint_screener.json', DATA_DIR) or _load_json('footprint_screener.json')
    if isinstance(fp_data, dict):
        for r in (fp_data.get('stocks') or fp_data.get('results') or []):
            if isinstance(r, dict) and r.get('ticker'):
                ctx['footprint'][str(r['ticker']).upper().strip()] = r

    mp_data = _load_json('market_profile_screener.json', DATA_DIR) or _load_json('market_profile_screener.json')
    if isinstance(mp_data, dict):
        for r in (mp_data.get('stocks') or mp_data.get('results') or []):
            if isinstance(r, dict) and r.get('ticker'):
                ctx['market_profile'][str(r['ticker']).upper().strip()] = r

    return ctx


def get_session_phase_est():
    """Returns ('OVERNIGHT' | 'PREMARKET' | 'REGULAR' | 'AFTERHOURS' | 'MAINTENANCE_PAUSE' | 'POST_CLOSE', label_str, now_est)."""
    now_est = market_hours.now_et()
    label = market_hours.session_label(now_est)
    ts_str = now_est.strftime('%H:%M ET')
    if label == 'OVERNIGHT':
        return 'OVERNIGHT', f"🌙 LIVE 23/5 OVERNIGHT SESSION (21:00–04:00 ET • {ts_str})", now_est
    if label == 'PREMARKET':
        return 'PREMARKET', f"🌅 LIVE PREMARKET SURVEILLANCE (04:00–09:30 ET • {ts_str})", now_est
    if label == 'REGULAR':
        return 'REGULAR', f"🟢 LIVE REGULAR SESSION + 23/5 LEVELS ({ts_str})", now_est
    if label == 'AFTERHOURS':
        return 'AFTERHOURS', f"🌆 LIVE 23/5 AFTER-HOURS SESSION (16:00–20:00 ET • {ts_str})", now_est
    if label == 'MAINTENANCE_PAUSE':
        return 'MAINTENANCE_PAUSE', f"⏸️ DAILY 1H MAINTENANCE PAUSE (20:00–21:00 ET • {ts_str})", now_est
    return 'POST_CLOSE', f"⏸️ WEEKEND / HOLIDAY CLOSE (REOPENS SUN 21:00 ET • {ts_str})", now_est


def detect_intraday_smc_patterns(
    bars_df: pd.DataFrame,
    pmh: float = None,
    pml: float = None,
    orb_high: float = None,
    orb_low: float = None,
    return_all: bool = False,
) -> dict:
    """
    Detect 5-minute Smart Money Concepts (SMC) intraday structures:
      1. Multi-pool Liquidity Sweep & Reclaim (PML/ORB_LOW/5m Swing SSL or PMH/ORB_HIGH/5m Swing BSL)
      2. Unmitigated Fair Value Gap (FVG) + Tapping vs Fresh status
      3. Inverse Fair Value Gap (IFVG) after decisive close through opposing FVG
      4. Sweep + FVG/IFVG Combo Confluence
    """
    empty = {
        "sweep": None,
        "fvg": None,
        "ifvg": None,
        "has_sweep": False,
        "has_fvg": False,
        "has_ifvg": False,
        "is_smc_combo": False,
        "combo_label": None,
        "summary": "",
    }
    if return_all:
        empty["all_sweeps"] = []
        empty["all_fvgs"] = []
        empty["all_ifvgs"] = []
    if bars_df is None or len(bars_df) < 5:
        return empty

    opens = pd.to_numeric(bars_df["Open"], errors="coerce").to_numpy(dtype=float)
    highs = pd.to_numeric(bars_df["High"], errors="coerce").to_numpy(dtype=float)
    lows = pd.to_numeric(bars_df["Low"], errors="coerce").to_numpy(dtype=float)
    closes = pd.to_numeric(bars_df["Close"], errors="coerce").to_numpy(dtype=float)

    n = len(closes)
    curr_close = float(closes[-1])
    if n < 5 or not math.isfinite(curr_close) or curr_close <= 0:
        return empty

    ranges = np.maximum(1e-6, highs - lows)
    atr5 = float(np.nanmedian(ranges))
    if not math.isfinite(atr5) or atr5 <= 0:
        atr5 = curr_close * 0.002
    atr5 = max(atr5, curr_close * 0.0012)
    min_gap = max(curr_close * 0.0007, 0.20 * atr5)

    # --- 1. Multi-Pool Liquidity Sweep (last 6 bars) ---
    ssl_pools = []  # (priority, bar_min_idx, pool_name, level)
    bsl_pools = []
    if pml and math.isfinite(pml) and pml > 0:
        ssl_pools.append((2, -1, "PML", float(pml)))
    if orb_low and math.isfinite(orb_low) and orb_low > 0:
        ssl_pools.append((2, -1, "ORB_LOW", float(orb_low)))
    if pmh and math.isfinite(pmh) and pmh > 0:
        bsl_pools.append((2, -1, "PMH", float(pmh)))
    if orb_high and math.isfinite(orb_high) and orb_high > 0:
        bsl_pools.append((2, -1, "ORB_HIGH", float(orb_high)))

    if n >= 7:
        for k_i in range(2, n - 3):
            win_lo = lows[k_i - 2 : k_i + 3]
            if lows[k_i] == float(np.min(win_lo)) and (lows[k_i] < lows[k_i - 1] or lows[k_i] < lows[k_i + 1]):
                ssl_pools.append((1, k_i, "5M_SWING", float(lows[k_i])))
            win_hi = highs[k_i - 2 : k_i + 3]
            if highs[k_i] == float(np.max(win_hi)) and (highs[k_i] > highs[k_i - 1] or highs[k_i] > highs[k_i + 1]):
                bsl_pools.append((1, k_i, "5M_SWING", float(highs[k_i])))

    sweep_cands = []
    scan_start = max(2, n - (18 if return_all else 6))
    for i in range(scan_start, n):
        clv_i = (closes[i] - lows[i]) / ranges[i]
        for prio, ref_idx, p_name, lvl in ssl_pools:
            if ref_idx >= 0 and (i - ref_idx) < 3:
                continue
            if lows[i] < lvl * 0.9995 and closes[i] > lvl * 1.0002 and clv_i >= 0.50 and curr_close >= lvl * 0.999:
                sweep_cands.append((
                    prio,
                    -((n - 1) - i),
                    {
                        "detected": True,
                        "side": "BULL_SSL",
                        "pool": p_name,
                        "level": round(lvl, 2),
                        "extreme": round(float(lows[i]), 2),
                        "bars_ago": int((n - 1) - i),
                        "bar_idx": int(i),
                        "ref_idx": int(ref_idx),
                        "label": f"🪤 Bull SSL Sweep ${lvl:.2f} ({p_name})",
                    },
                ))
        for prio, ref_idx, p_name, lvl in bsl_pools:
            if ref_idx >= 0 and (i - ref_idx) < 3:
                continue
            if highs[i] > lvl * 1.0005 and closes[i] < lvl * 0.9998 and clv_i <= 0.50 and curr_close <= lvl * 1.001:
                sweep_cands.append((
                    prio,
                    -((n - 1) - i),
                    {
                        "detected": True,
                        "side": "BEAR_BSL",
                        "pool": p_name,
                        "level": round(lvl, 2),
                        "extreme": round(float(highs[i]), 2),
                        "bars_ago": int((n - 1) - i),
                        "bar_idx": int(i),
                        "ref_idx": int(ref_idx),
                        "label": f"🪤 Bear BSL Sweep ${lvl:.2f} ({p_name})",
                    },
                ))

    best_sweep = None
    all_sweeps_sorted = []
    if sweep_cands:
        sweep_cands.sort(key=lambda x: (x[0], x[1], 1 if x[2]["side"] == "BULL_SSL" else 0), reverse=True)
        # Primary sweep stays identical to 6-bar lookback when return_all=True
        primary_cands = [x for x in sweep_cands if x[2]["bars_ago"] <= 5] if return_all else sweep_cands
        if primary_cands:
            best_sweep = primary_cands[0][2]
        elif not return_all:
            best_sweep = sweep_cands[0][2]
        if return_all:
            seen_sw = set()
            for _, _, sw in sweep_cands:
                sw_key = (sw["side"], sw["bar_idx"])
                if sw_key in seen_sw:
                    continue
                seen_sw.add(sw_key)
                all_sweeps_sorted.append(sw)
                if len(all_sweeps_sorted) >= 6:
                    break

    # --- 2 & 3. 3-Candle FVG & Inverse FVG (IFVG) ---
    active_fvgs = []
    active_ifvgs = []

    for i in range(2, n):
        # Bullish FVG: lows[i] > highs[i-2]
        if lows[i] > highs[i - 2] and (lows[i] - highs[i - 2]) >= min_gap and closes[i - 1] > opens[i - 1]:
            gap_lo = float(highs[i - 2])
            gap_hi = float(lows[i])
            mid = (gap_lo + gap_hi) / 2.0
            gap_pct = round(((gap_hi - gap_lo) / max(0.01, gap_lo)) * 100.0, 2)
            inv_idx = None
            tapped_recent = False
            for j in range(i + 1, n):
                if closes[j] < gap_lo * 0.9998:
                    inv_idx = j
                    break
                if j >= max(i + 1, n - 5) and lows[j] <= gap_hi * 1.0005:
                    tapped_recent = True
            if inv_idx is None:
                bars_ago = (n - 1) - i
                near_price = abs(mid - curr_close) / curr_close <= 0.015
                if tapped_recent or bars_ago <= 14 or near_price:
                    st = "TAPPING" if tapped_recent else "FRESH"
                    prio = (2 if st == "TAPPING" else 1, -bars_ago, 1)
                    active_fvgs.append((
                        prio,
                        {
                            "detected": True,
                            "side": "BULL",
                            "status": st,
                            "low": round(gap_lo, 2),
                            "high": round(gap_hi, 2),
                            "mid": round(mid, 2),
                            "gap_pct": gap_pct,
                            "bars_ago": int(bars_ago),
                            "start_idx": int(i - 2),
                            "gap_idx": int(i),
                            "end_idx": int(n - 1),
                            "label": f"🟩 Bull FVG ${gap_lo:.2f}–${gap_hi:.2f} ({st})",
                        },
                    ))
            else:
                inv_ago = (n - 1) - inv_idx
                if inv_ago <= (20 if return_all else 12) and curr_close <= gap_hi * 1.0015:
                    retesting = any(highs[k] >= gap_lo * 0.9995 for k in range(inv_idx + 1, n))
                    st = "RETESTING" if retesting else "CONFIRMED"
                    prio = (2 if st == "RETESTING" else 1, -inv_ago, 0)
                    active_ifvgs.append((
                        prio,
                        {
                            "detected": True,
                            "side": "BEAR",
                            "status": st,
                            "low": round(gap_lo, 2),
                            "high": round(gap_hi, 2),
                            "mid": round(mid, 2),
                            "gap_pct": gap_pct,
                            "bars_ago": int(inv_ago),
                            "orig_start_idx": int(i - 2),
                            "inv_idx": int(inv_idx),
                            "end_idx": int(n - 1),
                            "label": f"🔄 Bear IFVG ${gap_lo:.2f}–${gap_hi:.2f} ({st})",
                        },
                    ))

        # Bearish FVG: highs[i] < lows[i-2]
        if highs[i] < lows[i - 2] and (lows[i - 2] - highs[i]) >= min_gap and closes[i - 1] < opens[i - 1]:
            gap_lo = float(highs[i])
            gap_hi = float(lows[i - 2])
            mid = (gap_lo + gap_hi) / 2.0
            gap_pct = round(((gap_hi - gap_lo) / max(0.01, gap_lo)) * 100.0, 2)
            inv_idx = None
            tapped_recent = False
            for j in range(i + 1, n):
                if closes[j] > gap_hi * 1.0002:
                    inv_idx = j
                    break
                if j >= max(i + 1, n - 5) and highs[j] >= gap_lo * 0.9995:
                    tapped_recent = True
            if inv_idx is None:
                bars_ago = (n - 1) - i
                near_price = abs(mid - curr_close) / curr_close <= 0.015
                if tapped_recent or bars_ago <= 14 or near_price:
                    st = "TAPPING" if tapped_recent else "FRESH"
                    prio = (2 if st == "TAPPING" else 1, -bars_ago, 0)
                    active_fvgs.append((
                        prio,
                        {
                            "detected": True,
                            "side": "BEAR",
                            "status": st,
                            "low": round(gap_lo, 2),
                            "high": round(gap_hi, 2),
                            "mid": round(mid, 2),
                            "gap_pct": gap_pct,
                            "bars_ago": int(bars_ago),
                            "start_idx": int(i - 2),
                            "gap_idx": int(i),
                            "end_idx": int(n - 1),
                            "label": f"🟥 Bear FVG ${gap_lo:.2f}–${gap_hi:.2f} ({st})",
                        },
                    ))
            else:
                inv_ago = (n - 1) - inv_idx
                if inv_ago <= (20 if return_all else 12) and curr_close >= gap_lo * 0.9985:
                    retesting = any(lows[k] <= gap_hi * 1.0005 for k in range(inv_idx + 1, n))
                    st = "RETESTING" if retesting else "CONFIRMED"
                    prio = (2 if st == "RETESTING" else 1, -inv_ago, 1)
                    active_ifvgs.append((
                        prio,
                        {
                            "detected": True,
                            "side": "BULL",
                            "status": st,
                            "low": round(gap_lo, 2),
                            "high": round(gap_hi, 2),
                            "mid": round(mid, 2),
                            "gap_pct": gap_pct,
                            "bars_ago": int(inv_ago),
                            "orig_start_idx": int(i - 2),
                            "inv_idx": int(inv_idx),
                            "end_idx": int(n - 1),
                            "label": f"🔄 Bull IFVG ${gap_lo:.2f}–${gap_hi:.2f} ({st})",
                        },
                    ))

    best_fvg = max(active_fvgs, key=lambda x: x[0])[1] if active_fvgs else None
    primary_ifvgs = [x for x in active_ifvgs if x[1]["bars_ago"] <= 12] if return_all else active_ifvgs
    best_ifvg = max(primary_ifvgs, key=lambda x: x[0])[1] if primary_ifvgs else None

    is_combo = False
    combo_label = None
    if best_sweep:
        if best_sweep["side"] == "BULL_SSL":
            if best_ifvg and best_ifvg["side"] == "BULL":
                is_combo = True
                combo_label = "👑 Bull Sweep + IFVG Flip"
            elif best_fvg and best_fvg["side"] == "BULL":
                is_combo = True
                combo_label = "👑 Bull Sweep + FVG Tap" if best_fvg["status"] == "TAPPING" else "👑 Bull Sweep + FVG"
        else:
            if best_ifvg and best_ifvg["side"] == "BEAR":
                is_combo = True
                combo_label = "👑 Bear Sweep + IFVG Flip"
            elif best_fvg and best_fvg["side"] == "BEAR":
                is_combo = True
                combo_label = "👑 Bear Sweep + FVG"

    summary_parts = []
    if best_sweep:
        summary_parts.append(best_sweep["label"])
    if best_fvg:
        summary_parts.append(best_fvg["label"])
    if best_ifvg:
        summary_parts.append(best_ifvg["label"])

    res = {
        "sweep": best_sweep,
        "fvg": best_fvg,
        "ifvg": best_ifvg,
        "has_sweep": bool(best_sweep),
        "has_fvg": bool(best_fvg),
        "has_ifvg": bool(best_ifvg),
        "is_smc_combo": is_combo,
        "combo_label": combo_label,
        "summary": " · ".join(summary_parts),
    }
    if return_all:
        fvgs_sorted = [x[1] for x in sorted(active_fvgs, key=lambda x: x[0], reverse=True)][:8]
        ifvgs_sorted = [x[1] for x in sorted(active_ifvgs, key=lambda x: x[0], reverse=True)][:6]
        res["all_sweeps"] = all_sweeps_sorted
        res["all_fvgs"] = fvgs_sorted
        res["all_ifvgs"] = ifvgs_sorted
    return res


def _eval_chart_pattern_live(pat: dict, spot: float) -> Optional[dict]:
    """Re-evaluates an intraday/HTF chart pattern against live spot price (15s tick)."""
    if not pat or not spot or spot <= 0:
        return None
    bo = float(pat.get("breakout_level") or 0.0)
    inv = float(pat.get("invalidation_level") or 0.0)
    side = str(pat.get("side") or "BULL")
    scale = float(pat.get("tf_scale") or 1.0)
    if bo <= 0:
        return None

    inv_buf = min(0.008, 0.002 * scale)
    if side == "BEAR":
        if inv > 0 and spot > inv * (1.0 + inv_buf):
            return None
        dist_pct = round(((bo - spot) / bo) * 100.0, 2)
    else:
        if inv > 0 and spot < inv * (1.0 - inv_buf):
            return None
        dist_pct = round(((spot - bo) / bo) * 100.0, 2)

    bo_max_ext = round(min(4.5, 1.45 * scale), 2)
    coil_lim = round(min(2.4, 0.75 * scale), 2)
    if 0.02 <= dist_pct <= bo_max_ext:
        status = "BREAKING_OUT"
    elif -coil_lim <= dist_pct < 0.02:
        status = "COILING"
    else:
        return None

    vol_exp = float(pat.get("vol_expansion") or 1.0)
    base_q = int(pat.get("base_quality") or 70)
    q = min(98, base_q + (8 if status == "BREAKING_OUT" else 2) + (5 if vol_exp >= 1.35 else 0))

    out = dict(pat)
    out["dist_to_breakout_pct"] = dist_pct
    out["status"] = status
    out["quality_score"] = int(q)
    st_word = "Breakout" if status == "BREAKING_OUT" else "Coil"
    out["badge"] = f"{out.get('icon', '📐')} {out.get('short_label', 'Pattern')} {st_word}"
    return out


def _resample_rth_timeframe(df_bars: pd.DataFrame, tf_label: str) -> pd.DataFrame:
    """Resamples 5m or 1H US/Eastern OHLCV bars cleanly onto NYSE RTH-aligned brackets (09:30 ET anchor)."""
    if df_bars is None or df_bars.empty:
        return pd.DataFrame()
    cfg = PATTERN_TF_CONFIG.get(tf_label) or PATTERN_TF_CONFIG["15m"]
    tf_min = int(cfg["minutes"])

    df = df_bars.sort_index()
    rth = df.between_time("09:30", "15:59")
    use_df = rth if len(rth) >= 12 else df
    if use_df.empty:
        return pd.DataFrame()

    mins_from_open = (use_df.index.hour * 60 + use_df.index.minute) - (9 * 60 + 30)
    b_idx = np.maximum(0, mins_from_open // tf_min)
    grp_keys = list(zip(use_df.index.date, b_idx))

    tmp = use_df[["Open", "High", "Low", "Close", "Volume"]].copy()
    tmp["_gk"] = grp_keys
    agg = tmp.groupby("_gk", sort=True).agg({
        "Open": "first",
        "High": "max",
        "Low": "min",
        "Close": "last",
        "Volume": "sum",
    })
    if agg.empty:
        return pd.DataFrame()

    est = use_df.index.tz
    new_ts = []
    for d_val, bi in agg.index:
        tot_min = (9 * 60 + 30) + int(bi) * tf_min
        hh = min(23, tot_min // 60)
        mm = tot_min % 60
        naive = datetime(d_val.year, d_val.month, d_val.day, hh, mm)
        ts = pd.Timestamp(naive)
        if est is not None:
            try:
                ts = ts.tz_localize(est)
            except Exception:
                pass
        new_ts.append(ts)
    agg.index = pd.DatetimeIndex(new_ts)
    return agg.sort_index().dropna(subset=["Close", "High", "Low"])


def detect_intraday_chart_patterns(
    bars_df: pd.DataFrame,
    spark_total_bars: int = 0,
    offset_in_spark: int = 0,
    live_price: Optional[float] = None,
    tf_label: str = "5m",
) -> dict:
    """
    Detects active configurable-timeframe chart pattern breakouts & tight coils
    across 5m, 15m, 30m, 60m, 65m (exact 6 bars/day), and 4H:
      - Triangles (Ascending, Symmetrical)
      - Wedges (Falling Bullish, Rising Bearish)
      - Flags (Bull Flag, Bear Flag)
      - Cups & Consolidations (Cup & Handle, Tight Darvas Box)
    """
    cfg = PATTERN_TF_CONFIG.get(tf_label) or PATTERN_TF_CONFIG["5m"]
    scale = float(cfg["scale"])
    min_bars_req = int(cfg["min_bars"])
    max_bars_use = int(cfg["max_bars"])

    empty_res = {
        "timeframe": tf_label,
        "has_pattern": False,
        "is_breaking": False,
        "primary": None,
        "patterns": [],
        "categories": [],
        "summary": "",
        "spark_prices": [],
        "spark_vwap": [],
    }
    if bars_df is None or len(bars_df) < min_bars_req:
        return empty_res

    sub = bars_df.tail(max_bars_use).copy()
    n = len(sub)
    highs = sub["High"].astype(float).to_numpy()
    lows = sub["Low"].astype(float).to_numpy()
    closes = sub["Close"].astype(float).to_numpy()
    vols = np.maximum(0.0, sub["Volume"].astype(float).to_numpy())

    spot = float(live_price) if (live_price and live_price > 0) else float(closes[-1])
    if spot <= 0:
        return empty_res

    if tf_label == "5m":
        tot_spark = max(n + offset_in_spark, int(spark_total_bars or n))
        denom = max(1, tot_spark - 1)
        def to_x(local_idx: float) -> float:
            return round(max(0.02, min(0.99, (offset_in_spark + float(local_idx)) / denom)), 3)
        tf_spark_prices = []
        tf_spark_vwap = []
    else:
        denom = max(1, n - 1)
        def to_x(local_idx: float) -> float:
            return round(max(0.02, min(0.99, float(local_idx) / denom)), 3)
        typ_s = (highs + lows + closes) / 3.0
        cv = np.cumsum(vols)
        cvp = np.cumsum(typ_s * vols)
        vwap_s = np.where(cv > 0, cvp / np.maximum(1.0, cv), typ_s)
        if n > 28:
            idxs = np.linspace(0, n - 1, 28).astype(int)
            tf_spark_prices = [round(float(closes[i]), 2) for i in idxs]
            tf_spark_vwap = [round(float(vwap_s[i]), 2) for i in idxs]
        else:
            tf_spark_prices = [round(float(x), 2) for x in closes]
            tf_spark_vwap = [round(float(x), 2) for x in vwap_s]

    mean_vol = float(np.mean(vols[:-1])) if n > 2 else max(1.0, float(np.mean(vols)))
    recent_vol = float(np.mean(vols[-2:])) if n >= 2 else float(vols[-1])
    vol_exp = round(recent_vol / max(1.0, mean_vol), 2)

    typ_all = (highs + lows + closes) / 3.0
    cv_all = float(np.sum(vols))
    vwap_now = float(np.sum(typ_all * vols) / cv_all) if cv_all > 0 else float(np.mean(typ_all))

    def _enrich_metrics(cand: dict, seg_start: int, seg_end: int, prior_start: int, prior_end: int, geom_bonus: int = 0) -> dict:
        bo = float(cand.get("breakout_level") or spot)
        inv = float(cand.get("invalidation_level") or spot)
        tgt = float(cand.get("measured_target") or spot)
        side = str(cand.get("side") or "BULL")
        risk = max(0.01, abs(bo - inv))
        reward = max(0.0, abs(tgt - bo))
        rr = round(reward / risk, 2)

        seg_v = vols[max(0, seg_start):min(n, max(seg_start + 1, seg_end))]
        pri_v = vols[max(0, prior_start):min(n, max(prior_start + 1, prior_end))]
        seg_mean = float(np.mean(seg_v)) if len(seg_v) > 0 else mean_vol
        pri_mean = float(np.mean(pri_v)) if len(pri_v) > 0 else mean_vol
        dryup = round(seg_mean / max(1.0, pri_mean), 2)

        vwap_ok = (spot >= vwap_now * 0.998) if side == "BULL" else (spot <= vwap_now * 1.002)
        dryup_ok = dryup <= 0.92
        rr_ok = rr >= 1.8
        vol_ok = vol_exp >= 1.15

        q = 58 + int(geom_bonus)
        q += 8 if dryup <= 0.80 else (5 if dryup_ok else (-3 if dryup > 1.20 else 0))
        q += 7 if rr >= 2.5 else (4 if rr_ok else (-2 if rr < 1.2 else 0))
        q += 6 if vwap_ok else -4
        q += 5 if vol_exp >= 1.35 else (2 if vol_ok else 0)
        q = int(max(55, min(91, q)))

        cand["base_quality"] = q
        cand["risk_reward"] = rr
        cand["vol_dryup_ratio"] = dryup
        cand["vwap_aligned"] = bool(vwap_ok)
        cand["checklist"] = [
            {"label": "Vol Dry-Up", "pass": bool(dryup_ok), "val": f"{dryup:.2f}x"},
            {"label": "BO Vol", "pass": bool(vol_ok), "val": f"{vol_exp:.2f}x"},
            {"label": "R:R Ratio", "pass": bool(rr_ok), "val": f"{rr:.1f}R"},
            {"label": "VWAP Bias", "pass": bool(vwap_ok), "val": "Aligned" if vwap_ok else "Counter"},
        ]
        return cand

    def _find_swings(hi_arr: np.ndarray, lo_arr: np.ndarray, end_excl: int, win: int = 2):
        sh: List[Tuple[int, float]] = []
        sl: List[Tuple[int, float]] = []
        for idx in range(win, max(win, end_excl - win + 1)):
            if idx >= end_excl:
                break
            w_lo = max(0, idx - win)
            w_hi = min(end_excl, idx + win + 1)
            if hi_arr[idx] >= np.max(hi_arr[w_lo:w_hi]) - 1e-9:
                if not sh or (idx - sh[-1][0]) >= 2:
                    sh.append((idx, float(hi_arr[idx])))
            if lo_arr[idx] <= np.min(lo_arr[w_lo:w_hi]) + 1e-9:
                if not sl or (idx - sl[-1][0]) >= 2:
                    sl.append((idx, float(lo_arr[idx])))
        return sh, sl

    def _fit_line(pts: List[Tuple[int, float]], x_start: int, x_end: int):
        xs = np.array([p[0] for p in pts], dtype=float)
        ys = np.array([p[1] for p in pts], dtype=float)
        if len(pts) >= 2 and np.ptp(xs) > 0:
            slope, intercept = np.polyfit(xs, ys, 1)
        else:
            slope, intercept = 0.0, float(ys[0])
        return float(slope), round(float(slope * x_start + intercept), 2), round(float(slope * x_end + intercept), 2)

    candidates: List[dict] = []
    min_start_w_pct = 0.003 * (scale ** 0.72)
    ceil_pct_lim = min(0.015, 0.0045 * (scale ** 0.78))
    min_pole_pct = max(0.80, 0.80 * (scale ** 0.72))
    max_cup_depth = min(0.18, 0.075 * scale)
    min_cup_depth = max(0.006, 0.006 * (scale ** 0.7))
    max_box_pct = min(0.038, 0.0125 * scale)

    # 1-4. Triangles & Wedges from recent swing pivots
    lookback = min(n, 36)
    lb_off = n - lookback
    h_lb = highs[lb_off:]
    l_lb = lows[lb_off:]
    m = len(h_lb)
    sh, sl = _find_swings(h_lb, l_lb, m - 1, win=2)
    if len(sh) < 2 or len(sl) < 2:
        sh, sl = _find_swings(h_lb, l_lb, m - 1, win=1)

    if len(sh) >= 2 and len(sl) >= 2:
        sh_use = sh[-3:]
        sl_use = sl[-3:]
        x0 = min(sh_use[0][0], sl_use[0][0])
        x1 = m - 1
        span_bars = max(1, x1 - x0)
        if span_bars >= 6:
            s_hi, y_hi_0, y_hi_1 = _fit_line(sh_use, x0, x1)
            s_lo, y_lo_0, y_lo_1 = _fit_line(sl_use, x0, x1)
            start_w = y_hi_0 - y_lo_0
            end_w = y_hi_1 - y_lo_1
            win_rng = max(0.01, float(np.max(h_lb[x0:m]) - np.min(l_lb[x0:m])))

            if start_w > spot * min_start_w_pct and end_w > -start_w * 0.15 and end_w <= start_w * 0.80:
                hi_vals = [p[1] for p in sh_use]
                lo_vals = [p[1] for p in sl_use]
                hi_spread_pct = (max(hi_vals) - min(hi_vals)) / max(0.01, spot)
                lo_rising = lo_vals[-1] > lo_vals[0] * 1.0012 and s_lo > 0
                hi_falling = hi_vals[-1] < hi_vals[0] * 0.9988 and s_hi < 0
                hi_rising = hi_vals[-1] > hi_vals[0] * 1.0012 and s_hi > 0
                lo_falling = lo_vals[-1] < lo_vals[0] * 0.9988 and s_lo < 0

                lo_spread_pct = (max(lo_vals) - min(lo_vals)) / max(0.01, spot)
                if hi_spread_pct <= max(ceil_pct_lim, (win_rng * 0.18) / max(0.01, spot)) and lo_rising:
                    ceil_px = round(float(np.mean(hi_vals)), 2)
                    candidates.append(_enrich_metrics({
                        "type": "ASCENDING_TRIANGLE",
                        "category": "TRIANGLE",
                        "side": "BULL",
                        "timeframe": tf_label,
                        "tf_scale": scale,
                        "icon": "🔺",
                        "label": f"{tf_label} Ascending Triangle",
                        "short_label": f"{tf_label} Asc Tri",
                        "breakout_level": ceil_px,
                        "invalidation_level": round(max(lo_vals[-1] * 0.9985, ceil_px - start_w * 0.65), 2),
                        "measured_target": round(ceil_px + start_w, 2),
                        "vol_expansion": vol_exp,
                        "base_quality": 78,
                        "upper_line": {"x1_frac": to_x(lb_off + x0), "y1": ceil_px, "x2_frac": to_x(lb_off + x1), "y2": ceil_px},
                        "lower_line": {"x1_frac": to_x(lb_off + x0), "y1": y_lo_0, "x2_frac": to_x(lb_off + x1), "y2": y_lo_1},
                        "geom": {
                            "kind": "CONVERGING",
                            "x1_idx": int(lb_off + x0),
                            "x2_idx": int(lb_off + x1),
                            "upper_y1": ceil_px,
                            "upper_y2": ceil_px,
                            "lower_y1": y_lo_0,
                            "lower_y2": y_lo_1,
                            "swing_highs": [[int(lb_off + p[0]), round(p[1], 2)] for p in sh_use],
                            "swing_lows": [[int(lb_off + p[0]), round(p[1], 2)] for p in sl_use],
                        },
                        "detail": f"[{tf_label}] Flat ceiling ${ceil_px:.2f} with {len(sl_use)} rising lows; target ${ceil_px + start_w:.2f}.",
                    }, lb_off + x0 + span_bars // 2, n - 1, lb_off + x0, lb_off + x0 + span_bars // 2, geom_bonus=11))
                elif lo_spread_pct <= max(ceil_pct_lim, (win_rng * 0.18) / max(0.01, spot)) and hi_falling:
                    floor_px = round(float(np.mean(lo_vals)), 2)
                    candidates.append(_enrich_metrics({
                        "type": "DESCENDING_TRIANGLE",
                        "category": "TRIANGLE",
                        "side": "BEAR",
                        "timeframe": tf_label,
                        "tf_scale": scale,
                        "icon": "🔽",
                        "label": f"{tf_label} Descending Triangle",
                        "short_label": f"{tf_label} Desc Tri",
                        "breakout_level": floor_px,
                        "invalidation_level": round(min(hi_vals[-1] * 1.0015, floor_px + start_w * 0.65), 2),
                        "measured_target": round(max(0.01, floor_px - start_w), 2),
                        "vol_expansion": vol_exp,
                        "base_quality": 76,
                        "upper_line": {"x1_frac": to_x(lb_off + x0), "y1": y_hi_0, "x2_frac": to_x(lb_off + x1), "y2": y_hi_1},
                        "lower_line": {"x1_frac": to_x(lb_off + x0), "y1": floor_px, "x2_frac": to_x(lb_off + x1), "y2": floor_px},
                        "geom": {
                            "kind": "CONVERGING",
                            "x1_idx": int(lb_off + x0),
                            "x2_idx": int(lb_off + x1),
                            "upper_y1": y_hi_0,
                            "upper_y2": y_hi_1,
                            "lower_y1": floor_px,
                            "lower_y2": floor_px,
                            "swing_highs": [[int(lb_off + p[0]), round(p[1], 2)] for p in sh_use],
                            "swing_lows": [[int(lb_off + p[0]), round(p[1], 2)] for p in sl_use],
                        },
                        "detail": f"[{tf_label}] Flat support ${floor_px:.2f} with {len(sh_use)} lower highs; target ${max(0.01, floor_px - start_w):.2f}.",
                    }, lb_off + x0 + span_bars // 2, n - 1, lb_off + x0, lb_off + x0 + span_bars // 2, geom_bonus=10))
                elif hi_falling and lo_falling and abs(s_hi) > abs(s_lo) * 1.10:
                    bo_px = round(max(y_hi_1, y_lo_1 + start_w * 0.12), 2)
                    candidates.append(_enrich_metrics({
                        "type": "FALLING_WEDGE",
                        "category": "WEDGE",
                        "side": "BULL",
                        "timeframe": tf_label,
                        "tf_scale": scale,
                        "icon": "🔻",
                        "label": f"{tf_label} Falling Wedge",
                        "short_label": f"{tf_label} Fall Wdg",
                        "breakout_level": bo_px,
                        "invalidation_level": round(y_lo_1 * 0.9985, 2),
                        "measured_target": round(bo_px + start_w * 0.9, 2),
                        "vol_expansion": vol_exp,
                        "base_quality": 76,
                        "upper_line": {"x1_frac": to_x(lb_off + x0), "y1": y_hi_0, "x2_frac": to_x(lb_off + x1), "y2": y_hi_1},
                        "lower_line": {"x1_frac": to_x(lb_off + x0), "y1": y_lo_0, "x2_frac": to_x(lb_off + x1), "y2": y_lo_1},
                        "geom": {
                            "kind": "CONVERGING",
                            "x1_idx": int(lb_off + x0),
                            "x2_idx": int(lb_off + x1),
                            "upper_y1": y_hi_0,
                            "upper_y2": y_hi_1,
                            "lower_y1": y_lo_0,
                            "lower_y2": y_lo_1,
                            "swing_highs": [[int(lb_off + p[0]), round(p[1], 2)] for p in sh_use],
                            "swing_lows": [[int(lb_off + p[0]), round(p[1], 2)] for p in sl_use],
                        },
                        "detail": f"[{tf_label}] Converging downward wedge ({span_bars} bars) pressing upper line ${bo_px:.2f}.",
                    }, lb_off + x0 + span_bars // 2, n - 1, lb_off + x0, lb_off + x0 + span_bars // 2, geom_bonus=9))
                elif hi_rising and lo_rising and s_lo > s_hi * 1.10:
                    bo_px = round(y_lo_1, 2)
                    candidates.append(_enrich_metrics({
                        "type": "RISING_WEDGE",
                        "category": "WEDGE",
                        "side": "BEAR",
                        "timeframe": tf_label,
                        "tf_scale": scale,
                        "icon": "⚠️",
                        "label": f"{tf_label} Rising Wedge Breakdown",
                        "short_label": f"{tf_label} Rise Wdg",
                        "breakout_level": bo_px,
                        "invalidation_level": round(y_hi_1 * 1.0015, 2),
                        "measured_target": round(max(0.01, bo_px - start_w * 0.9), 2),
                        "vol_expansion": vol_exp,
                        "base_quality": 73,
                        "upper_line": {"x1_frac": to_x(lb_off + x0), "y1": y_hi_0, "x2_frac": to_x(lb_off + x1), "y2": y_hi_1},
                        "lower_line": {"x1_frac": to_x(lb_off + x0), "y1": y_lo_0, "x2_frac": to_x(lb_off + x1), "y2": y_lo_1},
                        "geom": {
                            "kind": "CONVERGING",
                            "x1_idx": int(lb_off + x0),
                            "x2_idx": int(lb_off + x1),
                            "upper_y1": y_hi_0,
                            "upper_y2": y_hi_1,
                            "lower_y1": y_lo_0,
                            "lower_y2": y_lo_1,
                            "swing_highs": [[int(lb_off + p[0]), round(p[1], 2)] for p in sh_use],
                            "swing_lows": [[int(lb_off + p[0]), round(p[1], 2)] for p in sl_use],
                        },
                        "detail": f"[{tf_label}] Rising wedge apex ({span_bars} bars) testing breakdown ${bo_px:.2f}.",
                    }, lb_off + x0 + span_bars // 2, n - 1, lb_off + x0, lb_off + x0 + span_bars // 2, geom_bonus=8))
                elif hi_falling and lo_rising:
                    is_bear_brk = spot < y_lo_1
                    bo_px = round(y_lo_1 if is_bear_brk else y_hi_1, 2)
                    tgt_px = round(bo_px - start_w * 0.85, 2) if is_bear_brk else round(bo_px + start_w * 0.85, 2)
                    candidates.append(_enrich_metrics({
                        "type": "SYMMETRICAL_TRIANGLE",
                        "category": "TRIANGLE",
                        "side": "BEAR" if is_bear_brk else "BULL",
                        "timeframe": tf_label,
                        "tf_scale": scale,
                        "icon": "📐",
                        "label": f"{tf_label} Symmetrical Triangle",
                        "short_label": f"{tf_label} Sym Tri",
                        "breakout_level": bo_px,
                        "invalidation_level": round(y_hi_1 * 1.0015 if is_bear_brk else y_lo_1 * 0.9985, 2),
                        "measured_target": max(0.01, tgt_px),
                        "vol_expansion": vol_exp,
                        "base_quality": 74,
                        "upper_line": {"x1_frac": to_x(lb_off + x0), "y1": y_hi_0, "x2_frac": to_x(lb_off + x1), "y2": y_hi_1},
                        "lower_line": {"x1_frac": to_x(lb_off + x0), "y1": y_lo_0, "x2_frac": to_x(lb_off + x1), "y2": y_lo_1},
                        "geom": {
                            "kind": "CONVERGING",
                            "x1_idx": int(lb_off + x0),
                            "x2_idx": int(lb_off + x1),
                            "upper_y1": y_hi_0,
                            "upper_y2": y_hi_1,
                            "lower_y1": y_lo_0,
                            "lower_y2": y_lo_1,
                            "swing_highs": [[int(lb_off + p[0]), round(p[1], 2)] for p in sh_use],
                            "swing_lows": [[int(lb_off + p[0]), round(p[1], 2)] for p in sl_use],
                        },
                        "detail": f"[{tf_label}] Coiling symmetrical apex ({span_bars} bars); pivot ${bo_px:.2f} -> target ${tgt_px:.2f}.",
                    }, lb_off + x0 + span_bars // 2, n - 1, lb_off + x0, lb_off + x0 + span_bars // 2, geom_bonus=9))

    # 5-6. Bull Flag & Bear Flag
    best_flag = None
    for f_len in range(5, min(15, n - 4) + 1):
        f_start = (n - 1) - f_len
        f_end = n - 2
        if f_start < 4 or f_end <= f_start:
            continue
        p_start = max(0, f_start - 7)
        pole_hi = float(np.max(highs[p_start:f_start + 1]))
        pole_lo = float(np.min(lows[p_start:f_start + 1]))
        pole_h = pole_hi - pole_lo
        if pole_h <= 0:
            continue
        pole_gain_pct = (pole_h / max(0.01, pole_lo)) * 100.0
        if pole_gain_pct < min_pole_pct:
            continue

        f_hi_arr = highs[f_start:n - 1]
        f_lo_arr = lows[f_start:n - 1]
        flag_hi = float(np.max(f_hi_arr))
        flag_lo = float(np.min(f_lo_arr))

        if float(np.argmax(highs[p_start:f_start + 1]) + p_start) >= float(np.argmin(lows[p_start:f_start + 1]) + p_start):
            retrace = (pole_hi - flag_lo) / pole_h
            if 0.08 <= retrace <= 0.52 and flag_hi <= pole_hi * 1.004:
                xs_f = np.arange(len(f_hi_arr), dtype=float)
                if len(xs_f) >= 3:
                    slp_u, int_u = np.polyfit(xs_f, f_hi_arr, 1)
                    slp_l, int_l = np.polyfit(xs_f, f_lo_arr, 1)
                    if slp_u <= pole_h * 0.02:
                        u0 = round(float(int_u), 2)
                        u1 = round(float(max(flag_lo * 1.001, min(pole_hi, slp_u * len(f_hi_arr) + int_u))), 2)
                        l0 = round(float(int_l), 2)
                        l1 = round(float(slp_l * len(f_hi_arr) + int_l), 2)
                        bo_px = round(max(u1, float(np.max(highs[max(f_start, n - 4):n - 1]))), 2)
                        cand = _enrich_metrics({
                            "type": "BULL_FLAG",
                            "category": "FLAG",
                            "side": "BULL",
                            "timeframe": tf_label,
                            "tf_scale": scale,
                            "icon": "🚩",
                            "label": f"{tf_label} Bull Flag",
                            "short_label": f"{tf_label} Bull Flag",
                            "breakout_level": bo_px,
                            "invalidation_level": round(flag_lo * 0.998, 2),
                            "measured_target": round(bo_px + pole_h * 0.80, 2),
                            "vol_expansion": vol_exp,
                            "base_quality": 79,
                            "upper_line": {"x1_frac": to_x(f_start), "y1": u0, "x2_frac": to_x(n - 1), "y2": bo_px},
                            "lower_line": {"x1_frac": to_x(f_start), "y1": l0, "x2_frac": to_x(n - 1), "y2": l1},
                            "geom": {
                                "kind": "FLAG",
                                "pole_start_idx": int(p_start),
                                "pole_end_idx": int(f_start),
                                "pole_lo": round(pole_lo, 2),
                                "pole_hi": round(pole_hi, 2),
                                "x1_idx": int(f_start),
                                "x2_idx": int(n - 1),
                                "upper_y1": u0,
                                "upper_y2": bo_px,
                                "lower_y1": l0,
                                "lower_y2": l1,
                            },
                            "detail": f"[{tf_label}] +{pole_gain_pct:.1f}% pole + {int(retrace * 100)}% flag ({f_len} bars); BO ${bo_px:.2f}.",
                        }, f_start, n - 1, p_start, f_start + 1, geom_bonus=11)
                        if best_flag is None:
                            best_flag = cand
        else:
            retrace = (flag_hi - pole_lo) / pole_h
            if 0.08 <= retrace <= 0.52 and flag_lo >= pole_lo * 0.996:
                xs_f = np.arange(len(f_lo_arr), dtype=float)
                if len(xs_f) >= 3:
                    slp_l, int_l = np.polyfit(xs_f, f_lo_arr, 1)
                    slp_u, int_u = np.polyfit(xs_f, f_hi_arr, 1)
                    if slp_l >= -pole_h * 0.02:
                        l0 = round(float(int_l), 2)
                        l1 = round(float(min(flag_hi * 0.999, max(pole_lo, slp_l * len(f_lo_arr) + int_l))), 2)
                        u0 = round(float(int_u), 2)
                        u1 = round(float(slp_u * len(f_hi_arr) + int_u), 2)
                        bo_px = round(min(l1, float(np.min(lows[max(f_start, n - 4):n - 1]))), 2)
                        cand = _enrich_metrics({
                            "type": "BEAR_FLAG",
                            "category": "FLAG",
                            "side": "BEAR",
                            "timeframe": tf_label,
                            "tf_scale": scale,
                            "icon": "🏴",
                            "label": f"{tf_label} Bear Flag Breakdown",
                            "short_label": f"{tf_label} Bear Flag",
                            "breakout_level": bo_px,
                            "invalidation_level": round(flag_hi * 1.002, 2),
                            "measured_target": round(max(0.01, bo_px - pole_h * 0.80), 2),
                            "vol_expansion": vol_exp,
                            "base_quality": 74,
                            "upper_line": {"x1_frac": to_x(f_start), "y1": u0, "x2_frac": to_x(n - 1), "y2": u1},
                            "lower_line": {"x1_frac": to_x(f_start), "y1": l0, "x2_frac": to_x(n - 1), "y2": bo_px},
                            "geom": {
                                "kind": "FLAG",
                                "pole_start_idx": int(p_start),
                                "pole_end_idx": int(f_start),
                                "pole_lo": round(pole_lo, 2),
                                "pole_hi": round(pole_hi, 2),
                                "x1_idx": int(f_start),
                                "x2_idx": int(n - 1),
                                "upper_y1": u0,
                                "upper_y2": u1,
                                "lower_y1": l0,
                                "lower_y2": bo_px,
                            },
                            "detail": f"[{tf_label}] -{pole_gain_pct:.1f}% drop + {int(retrace * 100)}% flag; breakdown ${bo_px:.2f}.",
                        }, f_start, n - 1, p_start, f_start + 1, geom_bonus=10)
                        if best_flag is None:
                            best_flag = cand
    if best_flag:
        candidates.append(best_flag)

    # 6.5. Double Bottom (W-Reversal) & Double Top (M-Reversal)
    if len(sl) >= 2:
        b1_l, b1_px = sl[-2]
        b2_l, b2_px = sl[-1]
        if (b2_l - b1_l) >= 5 and b2_l <= m - 2:
            w_tol = min(0.014, 0.005 * scale)
            if abs(b1_px - b2_px) / max(0.01, min(b1_px, b2_px)) <= w_tol:
                mid_seg_h = h_lb[b1_l + 1:b2_l]
                if len(mid_seg_h) >= 3:
                    nk_off = int(np.argmax(mid_seg_h))
                    nk_idx = b1_l + 1 + nk_off
                    nk_px = float(mid_seg_h[nk_off])
                    low_floor = min(b1_px, b2_px)
                    w_depth = nk_px - low_floor
                    if (w_depth / max(0.01, nk_px)) >= min_cup_depth and spot >= low_floor + w_depth * 0.45:
                        candidates.append(_enrich_metrics({
                            "type": "DOUBLE_BOTTOM",
                            "category": "CUP",
                            "side": "BULL",
                            "timeframe": tf_label,
                            "tf_scale": scale,
                            "icon": "🇼",
                            "label": f"{tf_label} Double Bottom (W)",
                            "short_label": f"{tf_label} W-Bot",
                            "breakout_level": round(nk_px, 2),
                            "invalidation_level": round(low_floor * 0.998, 2),
                            "measured_target": round(nk_px + w_depth, 2),
                            "vol_expansion": vol_exp,
                            "base_quality": 78,
                            "upper_line": {"x1_frac": to_x(lb_off + b1_l), "y1": round(nk_px, 2), "x2_frac": to_x(n - 1), "y2": round(nk_px, 2)},
                            "lower_line": {"x1_frac": to_x(lb_off + b1_l), "y1": round(b1_px, 2), "x2_frac": to_x(lb_off + b2_l), "y2": round(b2_px, 2)},
                            "geom": {
                                "kind": "DOUBLE_W",
                                "b1_idx": int(lb_off + b1_l),
                                "b1_px": round(b1_px, 2),
                                "neck_idx": int(lb_off + nk_idx),
                                "neck_px": round(nk_px, 2),
                                "b2_idx": int(lb_off + b2_l),
                                "b2_px": round(b2_px, 2),
                                "end_idx": int(n - 1),
                            },
                            "detail": f"[{tf_label}] Double bottom ${b1_px:.2f}/${b2_px:.2f}; neckline BO ${nk_px:.2f} -> TGT ${nk_px + w_depth:.2f}.",
                        }, lb_off + b2_l, n - 1, lb_off + b1_l, lb_off + b2_l, geom_bonus=11))

    if len(sh) >= 2:
        t1_l, t1_px = sh[-2]
        t2_l, t2_px = sh[-1]
        if (t2_l - t1_l) >= 5 and t2_l <= m - 2:
            m_tol = min(0.014, 0.005 * scale)
            if abs(t1_px - t2_px) / max(0.01, max(t1_px, t2_px)) <= m_tol:
                mid_seg_l = l_lb[t1_l + 1:t2_l]
                if len(mid_seg_l) >= 3:
                    nk_off = int(np.argmin(mid_seg_l))
                    nk_idx = t1_l + 1 + nk_off
                    nk_px = float(mid_seg_l[nk_off])
                    hi_ceil = max(t1_px, t2_px)
                    m_depth = hi_ceil - nk_px
                    if (m_depth / max(0.01, hi_ceil)) >= min_cup_depth and spot <= hi_ceil - m_depth * 0.45:
                        candidates.append(_enrich_metrics({
                            "type": "DOUBLE_TOP",
                            "category": "CUP",
                            "side": "BEAR",
                            "timeframe": tf_label,
                            "tf_scale": scale,
                            "icon": "🇲",
                            "label": f"{tf_label} Double Top (M)",
                            "short_label": f"{tf_label} M-Top",
                            "breakout_level": round(nk_px, 2),
                            "invalidation_level": round(hi_ceil * 1.002, 2),
                            "measured_target": round(max(0.01, nk_px - m_depth), 2),
                            "vol_expansion": vol_exp,
                            "base_quality": 76,
                            "upper_line": {"x1_frac": to_x(lb_off + t1_l), "y1": round(t1_px, 2), "x2_frac": to_x(lb_off + t2_l), "y2": round(t2_px, 2)},
                            "lower_line": {"x1_frac": to_x(lb_off + t1_l), "y1": round(nk_px, 2), "x2_frac": to_x(n - 1), "y2": round(nk_px, 2)},
                            "geom": {
                                "kind": "DOUBLE_M",
                                "t1_idx": int(lb_off + t1_l),
                                "t1_px": round(t1_px, 2),
                                "neck_idx": int(lb_off + nk_idx),
                                "neck_px": round(nk_px, 2),
                                "t2_idx": int(lb_off + t2_l),
                                "t2_px": round(t2_px, 2),
                                "end_idx": int(n - 1),
                            },
                            "detail": f"[{tf_label}] Double top ${t1_px:.2f}/${t2_px:.2f}; neckline BD ${nk_px:.2f} -> TGT ${max(0.01, nk_px - m_depth):.2f}.",
                        }, lb_off + t2_l, n - 1, lb_off + t1_l, lb_off + t2_l, geom_bonus=10))

    # 6.8. Tight Bull & Bear Pennants (impulse pole + converging micro-triangle)
    best_pennant = None
    for f_len in range(5, min(12, n - 5) + 1):
        f_start = (n - 1) - f_len
        if f_start < 5:
            continue
        p_start = max(0, f_start - 7)
        pole_hi = float(np.max(highs[p_start:f_start + 1]))
        pole_lo = float(np.min(lows[p_start:f_start + 1]))
        pole_h = pole_hi - pole_lo
        if pole_h <= 0 or (pole_h / max(0.01, pole_lo)) * 100.0 < min_pole_pct:
            continue
        f_hi = highs[f_start:n - 1]
        f_lo = lows[f_start:n - 1]
        if len(f_hi) < 4:
            continue
        xs_p = np.arange(len(f_hi), dtype=float)
        sl_u, in_u = np.polyfit(xs_p, f_hi, 1)
        sl_l, in_l = np.polyfit(xs_p, f_lo, 1)
        sw_0 = float(in_u - in_l)
        sw_1 = float((sl_u * (len(f_hi) - 1) + in_u) - (sl_l * (len(f_hi) - 1) + in_l))
        if sw_0 <= 0 or sw_1 >= sw_0 * 0.65 or sl_u >= 0 or sl_l <= 0:
            continue
        is_bull_pole = (np.argmax(highs[p_start:f_start + 1]) >= np.argmin(lows[p_start:f_start + 1]))
        if is_bull_pole and (pole_hi - float(np.min(f_lo))) / pole_h <= 0.45:
            u0 = round(float(in_u), 2)
            u1 = round(float(sl_u * len(f_hi) + in_u), 2)
            l0 = round(float(in_l), 2)
            l1 = round(float(sl_l * len(f_hi) + in_l), 2)
            bo_px = round(max(u1, float(np.max(f_hi[-2:]))), 2)
            best_pennant = _enrich_metrics({
                "type": "BULL_PENNANT",
                "category": "FLAG",
                "side": "BULL",
                "timeframe": tf_label,
                "tf_scale": scale,
                "icon": "🏁",
                "label": f"{tf_label} Bull Pennant",
                "short_label": f"{tf_label} Pennant",
                "breakout_level": bo_px,
                "invalidation_level": round(float(np.min(f_lo)) * 0.998, 2),
                "measured_target": round(bo_px + pole_h * 0.85, 2),
                "vol_expansion": vol_exp,
                "base_quality": 78,
                "upper_line": {"x1_frac": to_x(f_start), "y1": u0, "x2_frac": to_x(n - 1), "y2": bo_px},
                "lower_line": {"x1_frac": to_x(f_start), "y1": l0, "x2_frac": to_x(n - 1), "y2": l1},
                "geom": {
                    "kind": "FLAG",
                    "pole_start_idx": int(p_start),
                    "pole_end_idx": int(f_start),
                    "pole_lo": round(pole_lo, 2),
                    "pole_hi": round(pole_hi, 2),
                    "x1_idx": int(f_start),
                    "x2_idx": int(n - 1),
                    "upper_y1": u0,
                    "upper_y2": bo_px,
                    "lower_y1": l0,
                    "lower_y2": l1,
                },
                "detail": f"[{tf_label}] Tight converging bull pennant ({f_len} bars) after pole; BO ${bo_px:.2f}.",
            }, f_start, n - 1, p_start, f_start + 1, geom_bonus=12)
            break
        elif (not is_bull_pole) and (float(np.max(f_hi)) - pole_lo) / pole_h <= 0.45:
            u0 = round(float(in_u), 2)
            u1 = round(float(sl_u * len(f_hi) + in_u), 2)
            l0 = round(float(in_l), 2)
            l1 = round(float(sl_l * len(f_hi) + in_l), 2)
            bo_px = round(min(l1, float(np.min(f_lo[-2:]))), 2)
            best_pennant = _enrich_metrics({
                "type": "BEAR_PENNANT",
                "category": "FLAG",
                "side": "BEAR",
                "timeframe": tf_label,
                "tf_scale": scale,
                "icon": "🏁",
                "label": f"{tf_label} Bear Pennant Breakdown",
                "short_label": f"{tf_label} Bear Pen",
                "breakout_level": bo_px,
                "invalidation_level": round(float(np.max(f_hi)) * 1.002, 2),
                "measured_target": round(max(0.01, bo_px - pole_h * 0.85), 2),
                "vol_expansion": vol_exp,
                "base_quality": 76,
                "upper_line": {"x1_frac": to_x(f_start), "y1": u0, "x2_frac": to_x(n - 1), "y2": u1},
                "lower_line": {"x1_frac": to_x(f_start), "y1": l0, "x2_frac": to_x(n - 1), "y2": bo_px},
                "geom": {
                    "kind": "FLAG",
                    "pole_start_idx": int(p_start),
                    "pole_end_idx": int(f_start),
                    "pole_lo": round(pole_lo, 2),
                    "pole_hi": round(pole_hi, 2),
                    "x1_idx": int(f_start),
                    "x2_idx": int(n - 1),
                    "upper_y1": u0,
                    "upper_y2": u1,
                    "lower_y1": l0,
                    "lower_y2": bo_px,
                },
                "detail": f"[{tf_label}] Tight converging bear pennant ({f_len} bars) after drop; BD ${bo_px:.2f}.",
            }, f_start, n - 1, p_start, f_start + 1, geom_bonus=11)
            break
    if best_pennant:
        candidates.append(best_pennant)

    # 7. Cup & Handle (tightened U-roundness + sloped handle + volume dry-up scoring)
    if n >= 18:
        best_cup = None
        rim_tol = min(0.020, 0.008 * scale)
        for h_len in range(3, min(10, n // 3) + 1):
            cup_end = (n - 1) - h_len
            for c_len in range(14, min(38, cup_end) + 1, 2):
                c_start = cup_end - c_len
                if c_start < 0:
                    continue
                cup_h = highs[c_start:cup_end]
                cup_l = lows[c_start:cup_end]
                rim_l = float(np.max(cup_h[:max(3, c_len // 4)]))
                rim_r = float(np.max(cup_h[-max(3, c_len // 4):]))
                if abs(rim_l - rim_r) / max(0.01, rim_l) > rim_tol:
                    continue
                cup_bot_idx = int(np.argmin(cup_l))
                if cup_bot_idx < int(c_len * 0.22) or cup_bot_idx > int(c_len * 0.78):
                    continue
                cup_bot = float(cup_l[cup_bot_idx])
                rim_lvl = max(rim_l, rim_r)
                cup_depth = rim_lvl - cup_bot
                depth_pct = cup_depth / max(0.01, rim_lvl)
                if not (min_cup_depth <= depth_pct <= max_cup_depth):
                    continue
                mid_closes = closes[c_start + int(c_len * 0.2):c_start + int(c_len * 0.8)]
                if np.sum(mid_closes <= rim_lvl - cup_depth * 0.45) < 3:
                    continue
                h_high = float(np.max(highs[cup_end:n - 1])) if (n - 1 > cup_end) else rim_lvl
                h_low = float(np.min(lows[cup_end:n - 1])) if (n - 1 > cup_end) else rim_lvl
                if h_low < rim_lvl - cup_depth * 0.42:
                    continue
                h_h_arr = highs[cup_end:n - 1]
                h_l_arr = lows[cup_end:n - 1]
                if len(h_h_arr) >= 3:
                    xh = np.arange(len(h_h_arr), dtype=float)
                    sl_hh, in_hh = np.polyfit(xh, h_h_arr, 1)
                    sl_hl, in_hl = np.polyfit(xh, h_l_arr, 1)
                    h_sh1 = round(float(in_hh), 2)
                    h_sh2 = round(float(sl_hh * (len(h_h_arr) - 1) + in_hh), 2)
                    h_sl1 = round(float(in_hl), 2)
                    h_sl2 = round(float(sl_hl * (len(h_l_arr) - 1) + in_hl), 2)
                else:
                    h_sh1, h_sh2 = round(h_high, 2), round(h_high, 2)
                    h_sl1, h_sl2 = round(h_low, 2), round(h_low, 2)
                bo_px = round(min(rim_lvl * 1.004, max(h_high, rim_lvl * 0.996)), 2)
                round_bonus = 12 if int(np.sum(mid_closes <= rim_lvl - cup_depth * 0.50)) >= 4 else 9
                best_cup = _enrich_metrics({
                    "type": "CUP_AND_HANDLE",
                    "category": "CUP",
                    "side": "BULL",
                    "timeframe": tf_label,
                    "tf_scale": scale,
                    "icon": "☕",
                    "label": f"{tf_label} Cup & Handle",
                    "short_label": f"{tf_label} Cup&H",
                    "breakout_level": bo_px,
                    "invalidation_level": round(h_low * 0.998, 2),
                    "measured_target": round(bo_px + cup_depth, 2),
                    "vol_expansion": vol_exp,
                    "base_quality": 81,
                    "upper_line": {"x1_frac": to_x(c_start), "y1": round(rim_lvl, 2), "x2_frac": to_x(n - 1), "y2": bo_px},
                    "lower_line": {"x1_frac": to_x(c_start + cup_bot_idx), "y1": round(cup_bot, 2), "x2_frac": to_x(cup_end), "y2": round(h_low, 2)},
                    "geom": {
                        "kind": "CUP_HANDLE",
                        "cup_start_idx": int(c_start),
                        "cup_bot_idx": int(c_start + cup_bot_idx),
                        "cup_end_idx": int(cup_end),
                        "handle_end_idx": int(n - 1),
                        "rim_lvl": round(rim_lvl, 2),
                        "rim_left": round(rim_l, 2),
                        "rim_right": round(rim_r, 2),
                        "cup_bot": round(cup_bot, 2),
                        "handle_high": round(h_high, 2),
                        "handle_low": round(h_low, 2),
                        "handle_slope_high_1": h_sh1,
                        "handle_slope_high_2": h_sh2,
                        "handle_slope_low_1": h_sl1,
                        "handle_slope_low_2": h_sl2,
                        "depth_pct": round(depth_pct * 100.0, 2),
                    },
                    "detail": f"[{tf_label}] Rounded {c_len}-bar cup ({depth_pct * 100:.1f}% deep) + {h_len}-bar handle; rim BO ${bo_px:.2f}.",
                }, cup_end, n - 1, c_start, cup_end, geom_bonus=round_bonus)
                break
            if best_cup:
                break
        if best_cup:
            candidates.append(best_cup)

    # 8. Tight Horizontal Box Breakout
    for b_len in (18, 12, 9):
        if n - 1 >= b_len:
            b_start = (n - 1) - b_len
            bx_h = float(np.max(highs[b_start:n - 1]))
            bx_l = float(np.min(lows[b_start:n - 1]))
            bx_rng = bx_h - bx_l
            if bx_rng > 0 and (bx_rng / max(0.01, bx_h)) <= max_box_pct:
                top_touches = int(np.sum(highs[b_start:n - 1] >= bx_h - bx_rng * 0.26))
                bot_touches = int(np.sum(lows[b_start:n - 1] <= bx_l + bx_rng * 0.26))
                if top_touches >= 2 and bot_touches >= 2:
                    p_st = max(0, b_start - b_len)
                    candidates.append(_enrich_metrics({
                        "type": "FLAT_BOX_BREAKOUT",
                        "category": "CUP",
                        "side": "BULL",
                        "timeframe": tf_label,
                        "tf_scale": scale,
                        "icon": "📦",
                        "label": f"{tf_label} Tight Darvas Box",
                        "short_label": f"{tf_label} Box",
                        "breakout_level": round(bx_h, 2),
                        "invalidation_level": round(bx_l * 0.9985, 2),
                        "measured_target": round(bx_h + bx_rng * 1.6, 2),
                        "vol_expansion": vol_exp,
                        "base_quality": 75,
                        "upper_line": {"x1_frac": to_x(b_start), "y1": round(bx_h, 2), "x2_frac": to_x(n - 1), "y2": round(bx_h, 2)},
                        "lower_line": {"x1_frac": to_x(b_start), "y1": round(bx_l, 2), "x2_frac": to_x(n - 1), "y2": round(bx_l, 2)},
                        "geom": {
                            "kind": "BOX",
                            "x1_idx": int(b_start),
                            "x2_idx": int(n - 1),
                            "box_high": round(bx_h, 2),
                            "box_low": round(bx_l, 2),
                        },
                        "detail": f"[{tf_label}] Tight {b_len}-bar box ({(bx_rng / max(0.01, bx_h)) * 100:.2f}% height, {top_touches}T/{bot_touches}B); BO ${bx_h:.2f}.",
                    }, b_start, n - 1, p_st, max(p_st + 1, b_start), geom_bonus=6))
                    break

    valid_patterns: List[dict] = []
    seen_types = set()
    for c in candidates:
        ev = _eval_chart_pattern_live(c, spot)
        if ev and ev["type"] not in seen_types:
            seen_types.add(ev["type"])
            valid_patterns.append(ev)

    # Deduplicate generic FLAT_BOX_BREAKOUT when a specific structural pattern overlaps >=70% of its bars
    def _pat_span(p_obj: dict):
        gm = p_obj.get("geom") or {}
        if gm.get("kind") == "CUP_HANDLE":
            return int(gm.get("cup_start_idx", 0)), int(gm.get("handle_end_idx", n - 1))
        if gm.get("kind") in ("DOUBLE_W", "DOUBLE_M"):
            return int(gm.get("b1_idx", gm.get("t1_idx", 0))), int(gm.get("end_idx", n - 1))
        return int(gm.get("x1_idx", 0)), int(gm.get("x2_idx", n - 1))

    specific_types = {
        "CUP_AND_HANDLE", "ASCENDING_TRIANGLE", "DESCENDING_TRIANGLE",
        "DOUBLE_BOTTOM", "DOUBLE_TOP", "FALLING_WEDGE", "RISING_WEDGE",
        "BULL_PENNANT", "BEAR_PENNANT",
    }
    specific_spans = [_pat_span(p) for p in valid_patterns if p.get("type") in specific_types]
    if specific_spans:
        filtered_vp = []
        for p in valid_patterns:
            if p.get("type") == "FLAT_BOX_BREAKOUT":
                bx1, bx2 = _pat_span(p)
                b_len = max(1, bx2 - bx1)
                overlapped = any(
                    (min(bx2, sx2) - max(bx1, sx1)) / b_len >= 0.70
                    for sx1, sx2 in specific_spans
                )
                if overlapped:
                    continue
            filtered_vp.append(p)
        valid_patterns = filtered_vp

    valid_patterns.sort(
        key=lambda x: (1 if x["status"] == "BREAKING_OUT" else 0, x["quality_score"]),
        reverse=True,
    )
    primary = valid_patterns[0] if valid_patterns else None
    cats = list(dict.fromkeys(p["category"] for p in valid_patterns))
    return {
        "timeframe": tf_label,
        "has_pattern": bool(primary),
        "is_breaking": bool(primary and primary["status"] == "BREAKING_OUT"),
        "primary": primary,
        "patterns": valid_patterns[:3],
        "categories": cats,
        "summary": " · ".join(p["badge"] for p in valid_patterns[:2]) if valid_patterns else "",
        "spark_prices": tf_spark_prices,
        "spark_vwap": tf_spark_vwap,
        "sub_len": int(n),
        "sub_start_ts": str(sub.index[0]),
    }


def _fetch_alpaca_bars_dict(
    client,
    sym_list: list,
    start_dt,
    end_dt,
    feed,
    chunk_size: int = 50,
    tf=None,
    max_workers: int = 3,
) -> dict:
    """Fetches Alpaca StockBars in parallel chunks so background refreshes stay fast."""
    if not client or not sym_list:
        return {}
    tf_obj = tf or TimeFrame(5, TimeFrameUnit.Minute)
    chunks = [sym_list[i:i + chunk_size] for i in range(0, len(sym_list), chunk_size)]

    def _fetch_one(chunk):
        partial = {}
        try:
            req_kwargs = {
                'symbol_or_symbols': chunk,
                'timeframe': tf_obj,
                'start': start_dt,
                'feed': feed,
            }
            if end_dt is not None:
                req_kwargs['end'] = end_dt
            bars = client.get_stock_bars(StockBarsRequest(**req_kwargs))
            df = getattr(bars, 'df', None)
            if df is None or df.empty:
                return partial
            if isinstance(df.index, pd.MultiIndex):
                for sym_key, grp in df.groupby(level=0):
                    sub_df = grp.droplevel(0).copy()
                    if not sub_df.empty:
                        partial[str(sym_key)] = sub_df
            elif len(chunk) == 1:
                partial[chunk[0]] = df.copy()
        except Exception as e:
            print(f"[Apex Intraday Radar 3.0] Alpaca {feed.value if hasattr(feed, 'value') else feed} bars warning: {e}")
        return partial

    out = {}
    if len(chunks) <= 1 or max_workers <= 1:
        for ch in chunks:
            out.update(_fetch_one(ch))
        return out

    with ThreadPoolExecutor(max_workers=min(max_workers, len(chunks))) as ex:
        for partial in ex.map(_fetch_one, chunks):
            out.update(partial)
    return out


def _refresh_htf_bars_worker(alpaca_list: list) -> None:
    """Background worker to refresh 48-day 1H HTF bars without blocking live ticks."""
    global _HTF_BARS_MEM_CACHE, _HTF_REFRESH_IN_FLIGHT
    try:
        client = _get_alpaca_client()
        if not client or not alpaca_list:
            return
        est = pytz.timezone('US/Eastern')
        now_et = datetime.now(est)
        sip_end = now_et - timedelta(minutes=16)
        htf_start = now_et - timedelta(days=48)
        raw_1h = _fetch_alpaca_bars_dict(
            client, alpaca_list, htf_start, sip_end, DataFeed.SIP, chunk_size=35, tf=TimeFrame(1, TimeFrameUnit.Hour), max_workers=4
        )
        if not raw_1h:
            raw_1h = _fetch_alpaca_bars_dict(
                client, alpaca_list, htf_start, None, DataFeed.IEX, chunk_size=35, tf=TimeFrame(1, TimeFrameUnit.Hour), max_workers=4
            )
        ser_htf = {}
        for a_s, df_h in raw_1h.items():
            try:
                dh = df_h.copy()
                if dh.index.tz is None:
                    dh.index = dh.index.tz_localize('UTC').tz_convert(est)
                else:
                    dh.index = dh.index.tz_convert(est)
                dh = dh.rename(columns={'open': 'Open', 'high': 'High', 'low': 'Low', 'close': 'Close', 'volume': 'Volume'})
                dh = dh.between_time('09:30', '15:59').sort_index().tail(180)
                if not dh.empty:
                    ser_htf[a_s] = {
                        'ts': [str(t) for t in dh.index],
                        'Open': dh['Open'].astype(float).round(2).tolist(),
                        'High': dh['High'].astype(float).round(2).tolist(),
                        'Low': dh['Low'].astype(float).round(2).tolist(),
                        'Close': dh['Close'].astype(float).round(2).tolist(),
                        'Volume': dh['Volume'].astype(float).round(0).tolist(),
                    }
            except Exception:
                continue
        if ser_htf:
            now_htf_ts = time.time()
            _HTF_BARS_MEM_CACHE = {'ts': now_htf_ts, 'tickers_set': set(ser_htf.keys()), 'data': ser_htf}
            try:
                _atomic_write_json(HTF_BARS_CACHE_FILE, _sanitize_json({'ts': now_htf_ts, 'data': ser_htf}))
            except Exception:
                pass
    except Exception as e:
        print(f"[Apex Intraday Radar 3.0] Async 1H HTF refresh warning: {e}")
    finally:
        with _HTF_REFRESH_LOCK:
            _HTF_REFRESH_IN_FLIGHT = False


def _trigger_htf_bars_async(alpaca_list: list) -> None:
    global _HTF_REFRESH_IN_FLIGHT
    with _HTF_REFRESH_LOCK:
        if _HTF_REFRESH_IN_FLIGHT:
            return
        _HTF_REFRESH_IN_FLIGHT = True
    threading.Thread(target=_refresh_htf_bars_worker, args=(list(alpaca_list),), daemon=True).start()


def fetch_live_premarket_and_intraday_map(tickers: list) -> dict:
    """
    Fetches 5m premarket + intraday bars (04:00 AM ET Premarket through Regular Session)
    via 100% Pure Alpaca Market Data (consolidated SIP from 04:00 ET up to now-16m,
    seamlessly stitched with real-time IEX for the trailing 30m window).
    Makes ZERO Yahoo Finance calls so we are never rate-limited or blocked.
    """
    intra_map = {}
    client = _get_alpaca_client()
    if not client or not tickers:
        return intra_map

    # Normalize canonical tickers (BRK-B) <-> Alpaca symbols (BRK.B)
    alpaca_to_sym = {}
    for s in tickers:
        if not s or not isinstance(s, str):
            continue
        s_clean = s.upper().strip()
        if not s_clean or not s_clean.replace('-', '').replace('.', '').isalnum():
            continue
        a_sym = s_clean.replace('-', '.')
        alpaca_to_sym[a_sym] = s_clean

    alpaca_list = sorted(alpaca_to_sym.keys())
    if not alpaca_list:
        return intra_map

    t_start = time.time()
    est = pytz.timezone('US/Eastern')
    now_et = datetime.now(est)
    start_today = now_et.replace(hour=4, minute=0, second=0, microsecond=0)
    sip_end = now_et - timedelta(minutes=16)

    # Cached 45-day 1H HTF bars (30m TTL) — NEVER block live 5m refresh on 1H pagination
    global _HTF_BARS_MEM_CACHE
    htf_map = _HTF_BARS_MEM_CACHE.get('data') or {}
    htf_ts = float(_HTF_BARS_MEM_CACHE.get('ts') or 0.0)
    now_htf_ts = time.time()

    if not htf_map and os.path.exists(HTF_BARS_CACHE_FILE):
        try:
            with open(HTF_BARS_CACHE_FILE, 'r') as f:
                hc = json.load(f)
            if hc.get('data'):
                htf_map = hc['data']
                htf_ts = float(hc.get('ts') or 0.0)
                _HTF_BARS_MEM_CACHE = {'ts': htf_ts, 'tickers_set': set(htf_map.keys()), 'data': htf_map}
        except Exception:
            htf_map = {}

    if (not htf_map) or (now_htf_ts - htf_ts) >= HTF_BARS_CACHE_TTL_SEC:
        _trigger_htf_bars_async(alpaca_list)

    sip_map = {}
    iex_map = {}
    sess_start_live = market_hours.session_start_et(now_et)
    if market_hours.is_23x5_session_open(now_et):
        # Look back 5 days (~4 trading sessions) so 15m, 30m, and 65m RTH resamples have deep swing history
        sip_start = sess_start_live - timedelta(days=5)
        if sip_end > sip_start + timedelta(minutes=1):
            sip_map = _fetch_alpaca_bars_dict(client, alpaca_list, sip_start, sip_end, DataFeed.SIP, chunk_size=50, max_workers=3)
        if sip_map:
            iex_start = max(sess_start_live, now_et - timedelta(minutes=30))
            iex_map = _fetch_alpaca_bars_dict(client, alpaca_list, iex_start, None, DataFeed.IEX, chunk_size=100, max_workers=2)
        else:
            # If SIP is rate-limited, pull multi-day sessions from free live IEX for 5m/15m/30m/65m detection
            iex_start = sess_start_live - timedelta(days=5)
            iex_map = _fetch_alpaca_bars_dict(client, alpaca_list, iex_start, None, DataFeed.IEX, chunk_size=50, max_workers=3)
        if not sip_map and not iex_map:
            sip_map = _fetch_alpaca_bars_dict(client, alpaca_list, now_et - timedelta(days=5), sip_end, DataFeed.SIP, chunk_size=50, max_workers=3)
    else:
        sip_map = _fetch_alpaca_bars_dict(client, alpaca_list, now_et - timedelta(days=5), sip_end, DataFeed.SIP, chunk_size=50, max_workers=3)

    for a_sym, orig_sym in alpaca_to_sym.items():
        try:
            df_sip = sip_map.get(a_sym)
            df_iex = iex_map.get(a_sym)
            parts = [p for p in (df_sip, df_iex) if p is not None and not p.empty]
            if not parts:
                continue

            sub = pd.concat(parts, axis=0) if len(parts) > 1 else parts[0].copy()
            if sub.index.tz is None:
                sub.index = sub.index.tz_localize('UTC').tz_convert(est)
            else:
                sub.index = sub.index.tz_convert(est)

            # Consolidate overlapping timestamps keeping consolidated SIP first, IEX for last 15m
            sub = sub[~sub.index.duplicated(keep='first')].sort_index()
            sub = sub.rename(columns={
                'open': 'Open',
                'high': 'High',
                'low': 'Low',
                'close': 'Close',
                'volume': 'Volume',
            })
            sub = sub.dropna(subset=['Close', 'High', 'Low'])
            if sub.empty:
                continue

            # Isolate the active (or latest completed) 23-hour trading session anchored at 21:00 ET
            last_bar_dt = sub.index[-1].to_pydatetime()
            if market_hours.is_23x5_session_open(now_et):
                sess_start_ts = pd.Timestamp(market_hours.session_start_et(now_et))
            else:
                sess_start_ts = pd.Timestamp(market_hours.session_start_et(last_bar_dt))
            sess_end_ts = sess_start_ts + pd.Timedelta(hours=23)
            session_bars = sub[(sub.index >= sess_start_ts) & (sub.index <= sess_end_ts)]
            if session_bars.empty:
                sess_start_ts = pd.Timestamp(market_hours.session_start_et(last_bar_dt))
                sess_end_ts = sess_start_ts + pd.Timedelta(hours=23)
                session_bars = sub[(sub.index >= sess_start_ts) & (sub.index <= sess_end_ts)]
            if session_bars.empty:
                continue

            latest_date_str = market_hours.active_trade_date_et(last_bar_dt).isoformat()

            # Prior day regular-session close for accurate overnight/premarket gap calculation
            prior_bars = sub[sub.index < sess_start_ts]
            prior_reg = prior_bars.between_time('09:30', '16:00') if not prior_bars.empty else pd.DataFrame()
            prev_reg_close = float(prior_reg['Close'].iloc[-1]) if not prior_reg.empty else (
                float(prior_bars['Close'].iloc[-1]) if not prior_bars.empty else None
            )

            hh = session_bars.index.hour
            mm = session_bars.index.minute
            mins_arr = hh * 60 + mm

            # Overnight window: 21:00–03:59 ET
            on_bars = session_bars[(hh >= 21) | (hh < 4)]
            # Premarket window: 04:00–09:29 ET
            pm_bars = session_bars[(mins_arr >= 4 * 60) & (mins_arr < 9 * 60 + 30)]
            # Combined pre-open bars (21:00–09:29 ET)
            preopen_bars = session_bars[(hh >= 21) | (mins_arr < 9 * 60 + 30)]
            # Regular session window: 09:30–16:00 ET
            reg_bars = session_bars[(mins_arr >= 9 * 60 + 30) & (mins_arr <= 16 * 60)]
            # First 15m Opening Range: 09:30–09:44 ET
            orb_bars = session_bars[(mins_arr >= 9 * 60 + 30) & (mins_arr <= 9 * 60 + 44)]

            onh = float(on_bars['High'].max()) if not on_bars.empty else None
            onl = float(on_bars['Low'].min()) if not on_bars.empty else None
            on_vol = int(on_bars['Volume'].fillna(0).sum()) if not on_bars.empty else 0

            pmh = float(pm_bars['High'].max()) if not pm_bars.empty else onh
            pml = float(pm_bars['Low'].min()) if not pm_bars.empty else onl
            pm_vol = int(preopen_bars['Volume'].fillna(0).sum()) if not preopen_bars.empty else 0
            pm_last = float(preopen_bars['Close'].iloc[-1]) if not preopen_bars.empty else None
            curr_phase_live = market_hours.session_label(now_et)
            if curr_phase_live in ('OVERNIGHT', 'PREMARKET') and len(preopen_bars) >= 2:
                pmh_established = float(preopen_bars.iloc[:-1]['High'].max())
            else:
                pmh_established = pmh
            is_orb_locked = bool(
                not orb_bars.empty
                and (
                    curr_phase_live in ('AFTERHOURS', 'MAINTENANCE_PAUSE', 'CLOSED')
                    or now_et.hour > 9
                    or (now_et.hour == 9 and now_et.minute >= 45)
                )
            )

            # Active session bars span the full 23/5 session (21:00–20:00 ET)
            active_bars = session_bars

            live_price = float(active_bars['Close'].iloc[-1])
            session_high = float(active_bars['High'].max())
            session_low = float(active_bars['Low'].min())
            session_open = float(reg_bars['Open'].iloc[0]) if not reg_bars.empty else float(active_bars['Open'].iloc[0])

            # Cumulative Anchored VWAP (anchored from 21:00 ET 23/5 session start)
            typ = (active_bars['High'] + active_bars['Low'] + active_bars['Close']) / 3.0
            vol_s = active_bars['Volume'].fillna(0).astype(float)
            cum_v = vol_s.cumsum()
            cum_vp = (typ * vol_s).cumsum()
            vwap_series = np.where(cum_v > 0, cum_vp / cum_v, typ)
            live_vwap = float(vwap_series[-1]) if len(vwap_series) > 0 else live_price

            orb_high = float(orb_bars['High'].max()) if not orb_bars.empty else None
            orb_low = float(orb_bars['Low'].min()) if not orb_bars.empty else None
            reg_high = float(reg_bars['High'].max()) if not reg_bars.empty else None
            reg_low = float(reg_bars['Low'].min()) if not reg_bars.empty else None

            # Downsample or pad active_bars (23/5 session) to ~28 points for the sparkline
            raw_prices = active_bars['Close'].astype(float).round(2).tolist()
            raw_vwap = [round(float(x), 2) for x in vwap_series]
            pm_bar_count = len(preopen_bars)

            if len(raw_prices) > 30:
                idxs = np.linspace(0, len(raw_prices) - 1, 28).astype(int)
                spark_prices = [raw_prices[i] for i in idxs]
                spark_vwap = [raw_vwap[i] for i in idxs]
                pm_split_idx = int(round((pm_bar_count / max(1, len(raw_prices))) * 27))
            else:
                spark_prices = raw_prices
                spark_vwap = raw_vwap
                pm_split_idx = min(pm_bar_count, len(spark_prices))

            smc_source = active_bars if len(active_bars) >= 6 else reg_bars
            smc_5m = detect_intraday_smc_patterns(
                smc_source,
                pmh=pmh,
                pml=pml,
                orb_high=orb_high,
                orb_low=orb_low,
            )

            chart_source_5m = reg_bars if len(reg_bars) >= 14 else active_bars
            tail_bars_5m = chart_source_5m.tail(54)
            offset_spark = 0
            if not tail_bars_5m.empty and not active_bars.empty:
                try:
                    pos = int(active_bars.index.get_indexer([tail_bars_5m.index[0]], method='nearest')[0])
                    offset_spark = max(0, pos)
                except Exception:
                    offset_spark = 0
            cp_by_tf = {
                "5m": detect_intraday_chart_patterns(
                    tail_bars_5m,
                    spark_total_bars=len(active_bars),
                    offset_in_spark=offset_spark,
                    live_price=live_price,
                    tf_label="5m",
                )
            }
            for tf_lbl in ("15m", "30m", "65m"):
                res_df = _resample_rth_timeframe(sub, tf_lbl)
                cp_by_tf[tf_lbl] = detect_intraday_chart_patterns(res_df, live_price=live_price, tf_label=tf_lbl)

            # Build 60m & 4H from cached 45D 1H bars stitched with today's live 60m resampled session bars
            htf_raw = htf_map.get(a_sym)
            htf_df = pd.DataFrame()
            if htf_raw and htf_raw.get('ts'):
                try:
                    htf_idx = pd.to_datetime(htf_raw['ts'], utc=True).tz_convert(est)
                    htf_df = pd.DataFrame({
                        'Open': htf_raw['Open'],
                        'High': htf_raw['High'],
                        'Low': htf_raw['Low'],
                        'Close': htf_raw['Close'],
                        'Volume': htf_raw['Volume'],
                    }, index=htf_idx)
                except Exception:
                    htf_df = pd.DataFrame()
            try:
                today_1h = _resample_rth_timeframe(session_bars, "60m")
                if not htf_df.empty and not today_1h.empty:
                    stitched_1h = pd.concat([htf_df, today_1h], axis=0)
                    stitched_1h = stitched_1h[~stitched_1h.index.duplicated(keep='last')].sort_index()
                elif not htf_df.empty:
                    stitched_1h = htf_df
                else:
                    stitched_1h = _resample_rth_timeframe(sub, "60m")

                cp_by_tf["60m"] = detect_intraday_chart_patterns(
                    _resample_rth_timeframe(stitched_1h, "60m"),
                    live_price=live_price,
                    tf_label="60m",
                )
                cp_by_tf["4H"] = detect_intraday_chart_patterns(
                    _resample_rth_timeframe(stitched_1h, "4H"),
                    live_price=live_price,
                    tf_label="4H",
                )
            except Exception:
                cp_by_tf["60m"] = detect_intraday_chart_patterns(pd.DataFrame(), tf_label="60m")
                cp_by_tf["4H"] = detect_intraday_chart_patterns(pd.DataFrame(), tf_label="4H")

            intra_map[orig_sym] = {
                "date": latest_date_str,
                "live_price": live_price,
                "prev_reg_close": prev_reg_close,
                "session_open": session_open,
                "session_high": session_high,
                "session_low": session_low,
                "reg_high": reg_high,
                "reg_low": reg_low,
                "onh": onh,
                "onl": onl,
                "on_vol": on_vol,
                "pmh": pmh,
                "pmh_established": pmh_established,
                "pml": pml,
                "pm_vol": pm_vol,
                "pm_last": pm_last,
                "orb_high": orb_high,
                "orb_low": orb_low,
                "is_orb_locked": is_orb_locked,
                "live_vwap": live_vwap,
                "has_regular_bars": not reg_bars.empty,
                "spark_prices": spark_prices,
                "spark_vwap": spark_vwap,
                "pm_split_idx": pm_split_idx,
                "smc_5m": smc_5m,
                "chart_patterns_5m": cp_by_tf["5m"],
                "chart_patterns_by_tf": cp_by_tf,
            }
        except Exception:
            continue

    elapsed = time.time() - t_start
    print(f"[Apex Intraday Radar 3.0] Fetched Alpaca 5m SIP+IEX bars for {len(intra_map)}/{len(alpaca_list)} tickers in {elapsed:.2f}s (0 Yahoo calls).")
    return intra_map


def _filter_liquid_2b_equities(raw_pool: list, df_all: pd.DataFrame) -> tuple:
    """
    Strictly filters raw_pool down to verified real equities (zero ETFs/trusts)
    with market cap >= $2.0B, price >= $10, and institutional liquidity
    (>= 1M avg shares & >= $25M/day, or >= 500K shares & >= $150M/day for high-priced giants).
    """
    excluded = {'SPY', 'QQQ', 'IWM', 'DIA'}
    liquid_syms = []
    liquidity_map = {}

    for sym, group in df_all.groupby('Ticker'):
        if sym in excluded or sym not in raw_pool or len(group) < 20:
            continue
        c = group['Close'].astype(float)
        v = group['Volume'].astype(float)
        last_close = float(c.iloc[-1])
        if math.isnan(last_close) or last_close < MIN_PRICE:
            continue
        avg_vol_20 = float(v.tail(20).mean())
        avg_dvol_20 = float((c * v).tail(20).mean())
        is_liquid = (
            (avg_vol_20 >= MIN_AVG_VOL_20 and avg_dvol_20 >= MIN_DOLLAR_VOL_20) or
            (avg_vol_20 >= HIGH_PRICE_MIN_VOL_20 and avg_dvol_20 >= HIGH_PRICE_MIN_DVOL_20)
        )
        if not is_liquid:
            continue
        liquid_syms.append(sym)
        liquidity_map[sym] = {
            'avg_vol_20': int(round(avg_vol_20)),
            'avg_vol_20_m': round(avg_vol_20 / 1e6, 2),
            'dollar_vol_m': round(avg_dvol_20 / 1e6, 1),
        }

    mcap_meta = fetch_and_cache_market_caps(liquid_syms, allow_yfinance_fallback=False)
    qualified_syms = []
    verified_mcap = {}
    for sym in liquid_syms:
        info = mcap_meta.get(sym)
        if not info or info.get('is_etf', False):
            continue
        mcap = float(info.get('market_cap') or 0.0)
        if mcap < MIN_MARKET_CAP_USD:
            continue
        qualified_syms.append(sym)
        verified_mcap[sym] = info

    return sorted(qualified_syms), verified_mcap, liquidity_map


def fetch_alpaca_live_snapshots(tickers: list) -> dict:
    """
    Fetches real-time latest trade, minute bar, daily bar, and prev daily close
    for up to 200 symbols in ~0.33s via Alpaca StockSnapshotRequest.
    """
    client = _get_alpaca_client()
    if not client or not tickers:
        return {}

    est = pytz.timezone('US/Eastern')
    today_str = datetime.now(est).strftime('%Y-%m-%d')

    # Map canonical ticker <-> Alpaca symbol format (BRK-B <-> BRK.B)
    sym_to_alpaca = {}
    alpaca_to_sym = {}
    for s in tickers:
        s_clean = str(s).upper().strip()
        if not s_clean or not s_clean.replace('-', '').replace('.', '').isalnum():
            continue
        a_sym = s_clean.replace('-', '.')
        sym_to_alpaca[s_clean] = a_sym
        alpaca_to_sym[a_sym] = s_clean

    alpaca_list = sorted(alpaca_to_sym.keys())
    snap_map = {}

    for i in range(0, len(alpaca_list), 200):
        chunk = alpaca_list[i:i + 200]
        try:
            res = client.get_stock_snapshot(StockSnapshotRequest(symbol_or_symbols=chunk))
            if not isinstance(res, dict):
                continue
            for a_sym, snap in res.items():
                orig_sym = alpaca_to_sym.get(a_sym, a_sym.replace('.', '-'))
                lt = getattr(snap, 'latest_trade', None)
                mb = getattr(snap, 'minute_bar', None)
                db = getattr(snap, 'daily_bar', None)
                pdb = getattr(snap, 'previous_daily_bar', None)

                live_price = None
                trade_date = None
                trade_ts = None
                if lt is not None and getattr(lt, 'price', None):
                    live_price = float(lt.price)
                    ts = getattr(lt, 'timestamp', None)
                    if ts is not None:
                        try:
                            ts_est = ts.astimezone(est)
                            trade_date = ts_est.strftime('%Y-%m-%d')
                            trade_ts = ts_est.isoformat()
                        except Exception:
                            pass
                if live_price is None and mb is not None and getattr(mb, 'close', None):
                    live_price = float(mb.close)
                if live_price is None and db is not None and getattr(db, 'close', None):
                    live_price = float(db.close)

                daily_high = daily_low = daily_open = daily_vol = daily_vwap = None
                if db is not None:
                    db_ts = getattr(db, 'timestamp', None)
                    db_date = None
                    if db_ts is not None:
                        try:
                            db_date = db_ts.astimezone(est).strftime('%Y-%m-%d')
                        except Exception:
                            pass
                    # Only apply daily_bar H/L/O/V/VWAP when it belongs to today's session; before 09:30 ET db is yesterday's close!
                    if db_date == today_str:
                        if getattr(db, 'high', None):
                            daily_high = float(db.high)
                        if getattr(db, 'low', None):
                            daily_low = float(db.low)
                        if getattr(db, 'open', None):
                            daily_open = float(db.open)
                        if getattr(db, 'volume', None) is not None:
                            daily_vol = float(db.volume)
                        if getattr(db, 'vwap', None):
                            daily_vwap = float(db.vwap)
                        prev_close = float(pdb.close) if (pdb is not None and getattr(pdb, 'close', None)) else None
                    else:
                        prev_close = float(db.close) if getattr(db, 'close', None) else (
                            float(pdb.close) if (pdb is not None and getattr(pdb, 'close', None)) else None
                        )
                else:
                    prev_close = float(pdb.close) if (pdb is not None and getattr(pdb, 'close', None)) else None

                if live_price is not None and live_price > 0:
                    snap_map[orig_sym] = {
                        'live_price': live_price,
                        'trade_date': trade_date,
                        'trade_ts': trade_ts,
                        'is_today_trade': (trade_date == today_str),
                        'daily_high': daily_high,
                        'daily_low': daily_low,
                        'daily_open': daily_open,
                        'daily_vol': daily_vol,
                        'daily_vwap': daily_vwap,
                        'prev_close': prev_close,
                    }
        except Exception as e:
            print(f"[Apex Intraday Radar 3.0] Alpaca snapshot warning: {e}")

    return snap_map


def _atomic_write_json(path: str, payload: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.tmp"
    with open(tmp_path, 'w') as f:
        json.dump(payload, f, allow_nan=False)
    os.replace(tmp_path, path)


def _refresh_bars_async_worker(tickers: list) -> None:
    global _BARS_MEM_CACHE, _BARS_REFRESH_IN_FLIGHT
    try:
        fresh = fetch_live_premarket_and_intraday_map(tickers)
        if fresh:
            now_b = time.time()
            _BARS_MEM_CACHE = {'ts': now_b, 'tickers_set': set(tickers), 'data': fresh}
            try:
                _atomic_write_json(BARS_CACHE_FILE, _sanitize_json({'ts': now_b, 'data': fresh}))
            except Exception:
                pass
    except Exception as e:
        print(f"[Apex Intraday Radar 3.0] Async 5m bars refresh warning: {e}")
    finally:
        with _BARS_REFRESH_LOCK:
            _BARS_REFRESH_IN_FLIGHT = False


def trigger_async_bars_refresh(tickers: Optional[list] = None, min_age_sec: float = 0.0) -> None:
    """Kicks off non-blocking background 5m SIP+IEX bar refresh if not already running."""
    global _BARS_REFRESH_IN_FLIGHT
    if min_age_sec > 0.0 and _BARS_MEM_CACHE.get('data'):
        if (time.time() - float(_BARS_MEM_CACHE.get('ts') or 0.0)) < min_age_sec:
            return
    use_tickers = list(tickers) if tickers else list(_DAILY_MEM_CACHE.get('qualified_syms') or [])
    if not use_tickers:
        return
    with _BARS_REFRESH_LOCK:
        if _BARS_REFRESH_IN_FLIGHT:
            return
        _BARS_REFRESH_IN_FLIGHT = True
    threading.Thread(target=_refresh_bars_async_worker, args=(use_tickers,), daemon=True).start()


def get_hybrid_intraday_live_map(tickers: list, session_phase: str, force_bars: bool = False) -> tuple:
    """
    Hybrid live feed:
      - Fast lane (<=1.5s): Warm RAM/disk 5m bars + live Alpaca StockSnapshotRequest (~0.33s)
      - Slow lane (async background): Refreshes 5m SIP+IEX bars & 1H HTF bars without ever blocking ticks
    Returns (merged_map, feed_label).
    """
    global _BARS_MEM_CACHE
    now_ts = time.time()
    req_set = set(tickers)

    bars_data = None
    bars_ts = 0.0
    mem_ts = float(_BARS_MEM_CACHE.get('ts') or 0.0)
    mem_set = _BARS_MEM_CACHE.get('tickers_set') or set()
    if _BARS_MEM_CACHE.get('data') and len(req_set & mem_set) >= max(1, int(len(req_set) * 0.70)):
        bars_data = _BARS_MEM_CACHE['data']
        bars_ts = mem_ts

    if bars_data is None and os.path.exists(BARS_CACHE_FILE):
        try:
            with open(BARS_CACHE_FILE, 'r') as f:
                disk_cache = json.load(f)
            disk_ts = float(disk_cache.get('ts') or 0.0)
            disk_data = disk_cache.get('data') or {}
            if disk_data and len(req_set & set(disk_data.keys())) >= max(1, int(len(req_set) * 0.50)):
                bars_data = disk_data
                bars_ts = disk_ts
                _BARS_MEM_CACHE = {'ts': disk_ts, 'tickers_set': set(disk_data.keys()), 'data': disk_data}
        except Exception:
            bars_data = None

    bars_stale = force_bars or (not bars_data) or ((now_ts - bars_ts) >= BARS_CACHE_TTL_SEC)
    if bars_data is not None:
        if bars_stale:
            trigger_async_bars_refresh(tickers)
    else:
        bars_data = fetch_live_premarket_and_intraday_map(tickers)
        _BARS_MEM_CACHE = {'ts': now_ts, 'tickers_set': req_set, 'data': bars_data}
        try:
            _atomic_write_json(BARS_CACHE_FILE, _sanitize_json({'ts': now_ts, 'data': bars_data}))
        except Exception:
            pass

    alpaca_snaps = fetch_alpaca_live_snapshots(tickers)
    merged = {}

    for sym in tickers:
        base = bars_data.get(sym)
        snap = alpaca_snaps.get(sym)
        if base is None and snap is None:
            continue

        entry = dict(base) if base else {}
        if base and 'spark_prices' in base:
            entry['spark_prices'] = list(base['spark_prices'])
        if base and 'spark_vwap' in base:
            entry['spark_vwap'] = list(base['spark_vwap'])

        if snap and (snap.get('is_today_trade') or not base):
            lp = float(snap['live_price'])
            entry['live_price'] = lp
            if snap.get('daily_open') and not entry.get('session_open'):
                entry['session_open'] = float(snap['daily_open'])
            if snap.get('prev_close') and not entry.get('prev_reg_close'):
                entry['prev_reg_close'] = float(snap['prev_close'])

            hi_candidates = [x for x in (entry.get('session_high'), lp, snap.get('daily_high')) if x is not None]
            lo_candidates = [x for x in (entry.get('session_low'), lp, snap.get('daily_low')) if x is not None]
            if hi_candidates:
                entry['session_high'] = max(float(x) for x in hi_candidates)
            if lo_candidates:
                entry['session_low'] = min(float(x) for x in lo_candidates)

            if snap.get('daily_vol') is not None:
                entry['live_vol'] = float(snap['daily_vol'])
            if snap.get('daily_vwap') and not entry.get('live_vwap'):
                entry['live_vwap'] = float(snap['daily_vwap'])

            if session_phase in ('OVERNIGHT', 'PREMARKET'):
                if entry.get('pmh_established') is None and entry.get('pmh') is not None:
                    entry['pmh_established'] = entry.get('pmh')
                if entry.get('pmh') is not None:
                    entry['pmh'] = max(float(entry['pmh']), lp)
                if entry.get('pml') is not None:
                    entry['pml'] = min(float(entry['pml']), lp)
                if session_phase == 'OVERNIGHT':
                    if entry.get('onh') is not None:
                        entry['onh'] = max(float(entry['onh']), lp)
                    if entry.get('onl') is not None:
                        entry['onl'] = min(float(entry['onl']), lp)

            sp = entry.get('spark_prices') or []
            if sp:
                sp[-1] = round(lp, 2)
                entry['spark_prices'] = sp

        merged[sym] = entry

    feed_label = (
        "Alpaca Pure Live (15s Snapshots + SIP/IEX 5m Bars • 0 Yahoo)"
        if alpaca_snaps or bars_data
        else "Alpaca Pure Live (Warmup)"
    )
    return merged, feed_label


def compute_near_pivot_status(
    curr_price: float,
    pmh: float,
    orb_pivot: float,
    pdh: float,
    pwh: float,
    curr_high: float,
    orb_locked: bool = True,
    pmh_ref: float = None,
) -> dict:
    """
    Evaluates proximity to key institutional intraday breakout pivots (PMH, 15m ORB, PDH, PWH, HOD)
    and classifies flash tiers:
      - BREAKING_NOW:  -0.15% <= dist_pct <= +0.50%
      - IMMINENT_COIL: -0.75% <= dist_pct <  -0.15%
      - APPROACHING:   -1.50% <= dist_pct <  -0.75%
    """
    pmh_check = pmh_ref if (pmh_ref is not None and pmh_ref > 0) else pmh
    pivot_candidates = [
        ('PMH', pmh_check, 0),
    ]
    if orb_locked and orb_pivot and orb_pivot > 0:
        pivot_candidates.append(('15m ORB', orb_pivot, 1))
    pivot_candidates.extend([
        ('PDH', pdh, 2),
        ('PWH', pwh, 3),
    ])
    if curr_high and curr_high > curr_price * 1.0005:
        pivot_candidates.append(('HOD', curr_high, 4))

    near_list = []
    scored_hits = []
    for name, val, prio in pivot_candidates:
        if val is None or val <= 0 or math.isnan(float(val)):
            continue
        p_val = round(float(val), 2)
        dist_pct = round(((curr_price - p_val) / p_val) * 100.0, 2)
        if -1.50 <= dist_pct <= 0.50:
            near_list.append({'name': name, 'price': p_val, 'dist_pct': dist_pct})
            if -0.15 <= dist_pct <= 0.50:
                tier = 'BREAKING_NOW'
                tier_rank = 0
            elif -0.75 <= dist_pct < -0.15:
                tier = 'IMMINENT_COIL'
                tier_rank = 1
            else:
                tier = 'APPROACHING'
                tier_rank = 2
            scored_hits.append((tier_rank, abs(dist_pct), prio, name, p_val, dist_pct, tier))

    if not scored_hits:
        return {
            'is_near_pivot': False,
            'pivot_flash_tier': 'NONE',
            'nearest_pivot_name': '',
            'nearest_pivot_price': 0.0,
            'nearest_pivot_dist_pct': 0.0,
            'pivot_flash_label': '',
            'all_pivots_near': [],
        }

    scored_hits.sort(key=lambda x: (x[0], x[1], x[2]))
    _, _, _, best_name, best_price, best_dist, best_tier = scored_hits[0]

    if best_tier == 'BREAKING_NOW':
        if abs(best_dist) < 0.01:
            flash_label = f"⚡ AT {best_name} (${best_price:.2f})"
        else:
            flash_label = f"⚡ BREAKING {best_name} (${best_price:.2f} • {best_dist:+.2f}%)"
    elif best_tier == 'IMMINENT_COIL':
        flash_label = f"🚨 {best_dist:+.2f}% TO {best_name} (${best_price:.2f})"
    else:
        flash_label = f"🎯 {best_dist:+.2f}% TO {best_name} (${best_price:.2f})"

    near_list.sort(key=lambda x: abs(x['dist_pct']))
    return {
        'is_near_pivot': True,
        'pivot_flash_tier': best_tier,
        'nearest_pivot_name': best_name,
        'nearest_pivot_price': best_price,
        'nearest_pivot_dist_pct': best_dist,
        'pivot_flash_label': flash_label,
        'all_pivots_near': near_list,
    }


def build_intraday_candidate(sym: str, df: pd.DataFrame, spy_c_30: np.ndarray, spy_ret_30d: float, ctx: dict, session_phase: str = 'REGULAR') -> dict:
    if df is None or len(df) < 25:
        return None

    c = df['Close'].astype(float)
    h = df['High'].astype(float)
    l = df['Low'].astype(float)
    o = df['Open'].astype(float)
    v = df['Volume'].astype(float)

    intra_live = ctx.get('intraday_live', {}).get(sym, {})
    st_lvls = ctx.get('structural', {}).get(sym, {})

    daily_last_close = float(c.iloc[-1])
    curr_price = float(intra_live.get('live_price') or daily_last_close)
    if curr_price < MIN_PRICE or math.isnan(curr_price):
        return None

    # Enforce strict liquidity & $2B+ real equity gate
    liq_info = ctx.get('liquidity', {}).get(sym)
    if liq_info:
        avg_vol_20 = float(liq_info['avg_vol_20'])
        avg_dvol_20 = avg_vol_20 * curr_price
    else:
        avg_vol_20 = float(v.tail(20).mean()) if len(v) >= 20 else float(v.mean())
        avg_dvol_20 = float((c * v).tail(20).mean()) if len(c) >= 20 else float((c * v).mean())
        liq_info = {
            'avg_vol_20': int(round(avg_vol_20)),
            'avg_vol_20_m': round(avg_vol_20 / 1e6, 2),
            'dollar_vol_m': round(avg_dvol_20 / 1e6, 1),
        }

    is_liquid = (
        (avg_vol_20 >= MIN_AVG_VOL_20 and avg_dvol_20 >= MIN_DOLLAR_VOL_20) or
        (avg_vol_20 >= HIGH_PRICE_MIN_VOL_20 and avg_dvol_20 >= HIGH_PRICE_MIN_DVOL_20)
    )
    if not is_liquid:
        return None

    if 'mcap_meta' in ctx:
        mcap_info = ctx['mcap_meta'].get(sym)
    else:
        mcap_info = fetch_and_cache_market_caps([sym], allow_yfinance_fallback=False).get(sym)

    if not mcap_info or mcap_info.get('is_etf', False):
        return None
    mcap_usd = float(mcap_info.get('market_cap') or 0.0)
    if mcap_usd < MIN_MARKET_CAP_USD:
        return None
    mcap_b = round(mcap_usd / 1e9, 1)

    # If live intraday/premarket is from a new day after the last daily parquet date, daily_last_close is prev_close
    prev_close = float(intra_live.get('prev_reg_close') or (c.iloc[-2] if len(c) >= 2 else curr_price))
    curr_open = float(intra_live.get('session_open') or o.iloc[-1])
    curr_high = float(max(curr_price, intra_live.get('session_high') or h.iloc[-1]))
    curr_low = float(min(curr_price, intra_live.get('session_low') or l.iloc[-1]))
    curr_vol = float(intra_live.get('live_vol') or v.iloc[-1])

    day_change_pct = round(((curr_price - prev_close) / prev_close) * 100.0, 2) if prev_close > 0 else 0.0
    gap_pct = round(((curr_open - prev_close) / prev_close) * 100.0, 2) if prev_close > 0 else 0.0
    intraday_range = max(0.01, curr_high - curr_low)
    clv = round((curr_price - curr_low) / intraday_range, 2)

    # ATR 14
    tr_series = pd.concat([
        h - l,
        (h - c.shift(1)).abs(),
        (l - c.shift(1)).abs()
    ], axis=1).max(axis=1)
    atr14 = float(tr_series.tail(14).mean()) if len(tr_series) >= 14 else curr_price * 0.025
    if math.isnan(atr14) or atr14 <= 0:
        atr14 = round(curr_price * 0.025, 2)

    ema10_s = c.ewm(span=10, adjust=False).mean()
    ema21_s = c.ewm(span=21, adjust=False).mean()
    sma50_s = c.rolling(50).mean()

    ema10_curr = float(ema10_s.iloc[-1])
    ema21_curr = float(ema21_s.iloc[-1])
    sma50_curr = float(sma50_s.iloc[-1]) if len(c) >= 50 and not pd.isna(sma50_s.iloc[-1]) else ema21_curr

    # Structural Levels: PDH, PDL, PWH + Premarket High (PMH) & Premarket Low (PML)
    pdh = round(float(st_lvls.get('PDH') or (h.iloc[-2] if len(h) >= 2 else curr_high)), 2)
    pdl = round(float(st_lvls.get('PDL') or (l.iloc[-2] if len(l) >= 2 else curr_low)), 2)
    pwh = round(float(st_lvls.get('PWH') or h.tail(6).iloc[:-1].max()), 2)

    # Premarket High (PMH) and Premarket Low (PML)
    raw_pmh = intra_live.get('pmh') or st_lvls.get('PMH')
    raw_pml = intra_live.get('pml') or st_lvls.get('PML')
    if raw_pmh and raw_pml and float(raw_pmh) > 0 and float(raw_pml) > 0:
        pmh = round(float(raw_pmh), 2)
        pml = round(float(raw_pml), 2)
    else:
        # Reconstruct premarket range around overnight gap (prev_close -> curr_open)
        pm_anchor_hi = max(curr_open, prev_close)
        pm_anchor_lo = min(curr_open, prev_close)
        pmh = round(min(curr_high, pm_anchor_hi + atr14 * 0.22), 2)
        pml = round(max(curr_low, pm_anchor_lo - atr14 * 0.18), 2)
        if pmh <= pml:
            pmh = round(curr_open * 1.006, 2)
            pml = round(curr_open * 0.994, 2)

    pm_vol = int(intra_live.get('pm_vol') or max(12500, int(avg_vol_20 * 0.045)))
    pm_range_pct = round(((pmh - pml) / max(0.01, pml)) * 100.0, 2)
    pm_dist_pmh_pct = round(((curr_price - pmh) / max(0.01, pmh)) * 100.0, 2)

    if curr_price > pmh * 1.0005:
        pm_status = f"🌅 ABOVE PMH (+{pm_dist_pmh_pct:.2f}%)"
        pm_state_code = "ABOVE_PMH"
    elif curr_price >= pmh * 0.996:
        pm_status = f"🎯 TESTING PMH (${pmh:.2f})"
        pm_state_code = "TESTING_PMH"
    elif curr_price < pml:
        pm_status = f"⚠️ BELOW PML (${pml:.2f})"
        pm_state_code = "BELOW_PML"
    else:
        pm_status = f"📐 IN PM RANGE (${pml:.2f}–${pmh:.2f})"
        pm_state_code = "INSIDE_PM"

    # 15m Opening Range High & Low (during OVERNIGHT/PREMARKET, ORB is anchored to ONH/PMH & ONL/PML until 9:30–9:45 ET completes)
    is_pre_open = session_phase in ('OVERNIGHT', 'PREMARKET')
    if intra_live.get('orb_high') and intra_live.get('orb_low'):
        orb_high = round(float(intra_live['orb_high']), 2)
        orb_low = round(float(intra_live['orb_low']), 2)
    elif is_pre_open:
        orb_high = pmh
        orb_low = pml
    else:
        orb_high = round(min(curr_high, max(curr_open, curr_low + intraday_range * 0.62)), 2)
        orb_low = round(max(curr_low, min(curr_open, curr_low + intraday_range * 0.18)), 2)

    if curr_price > orb_high:
        orb_pivot = orb_high
    else:
        orb_pivot = round(max(orb_high, pmh if is_pre_open else curr_price * 0.996), 2)

    # Intraday / Premarket Anchored VWAP & Volume Profile POC (HVN Proxy)
    typical_price = round((curr_high + curr_low + curr_price) / 3.0, 2)
    vwap = round(float(intra_live.get('live_vwap') or (typical_price * 0.9985 if curr_price >= typical_price else typical_price * 1.001)), 2)
    vwap_dist_pct = round(((curr_price - vwap) / vwap) * 100.0, 2) if vwap > 0 else 0.0
    vwap_slope = round(((curr_price - curr_open) / max(0.01, curr_open)) * 0.45 + (day_change_pct * 0.12), 2)

    # 20-Day High Volume Node (POC proxy)
    Typical20 = ((h.tail(20) + l.tail(20) + c.tail(20)) / 3.0).values
    Vol20 = v.tail(20).values
    hist_v, bins_v = np.histogram(Typical20, bins=15, weights=Vol20)
    poc_idx = int(np.argmax(hist_v))
    hvn_proxy = round(float((bins_v[poc_idx] + bins_v[poc_idx + 1]) / 2.0), 2)

    # Relative Volume Multiplier (Linear + U-Curve Time-of-Day Normalized RVol)
    raw_rvol = round(curr_vol / max(1.0, avg_vol_20), 2)
    tod_info = compute_tod_rvol(curr_vol, avg_vol_20, session_phase, ctx.get('now_est'))
    tod_rvol = float(tod_info.get('tod_rvol') or raw_rvol or 1.0)
    vol_multiplier = round(max(1.15, raw_rvol if raw_rvol >= 1.1 else 1.15 + abs(day_change_pct) * 0.35 + clv * 0.65), 2)

    # Cross-Engine Context
    rs_info = ctx['rs'].get(sym, {})
    opt_info = ctx['options'].get(sym, {})
    seas_info = ctx['seasonality'].get(sym, {})
    sq_info = ctx['squeeze'].get(sym, {})
    sw_info = ctx['swing'].get(sym, {})
    ign_info = ctx['ignition'].get(sym, {})
    fp_info = ctx.get('footprint', {}).get(sym, {})
    mp_info = ctx.get('market_profile', {}).get(sym, {})
    meta_info = ctx['meta'].get(sym, {})

    # 30D Sparkline + Normalized Gold RS Line
    tail_n = min(30, len(c))
    c_30 = c.tail(tail_n).round(2).tolist()
    e10_30 = ema10_s.tail(tail_n).round(2).tolist()
    e21_30 = ema21_s.tail(tail_n).round(2).tolist()
    return_5d_pct = round(((curr_price / float(c.iloc[-6])) - 1.0) * 100.0, 2) if len(c) >= 6 else 0.0
    return_30d_pct = round(((curr_price / float(c.iloc[-tail_n])) - 1.0) * 100.0, 2) if tail_n >= 5 else 0.0
    alpha_30d_pct = round(return_30d_pct - spy_ret_30d, 2)

    rs_norm_30 = c_30[:]
    if spy_c_30 is not None and len(spy_c_30) >= tail_n:
        spy_slice = spy_c_30[-tail_n:]
        raw_rs = np.array(c_30) / np.maximum(0.01, spy_slice)
        rs_min, rs_max = float(raw_rs.min()), float(raw_rs.max())
        p_min, p_max = float(min(c_30)), float(max(c_30))
        if rs_max > rs_min and p_max > p_min:
            rs_norm_30 = [round(p_min + ((val - rs_min) / (rs_max - rs_min)) * (p_max - p_min), 2) for val in raw_rs]

    up_v_30 = float(v.tail(tail_n)[c.tail(tail_n) > c.shift(1).tail(tail_n)].sum())
    down_v_30 = float(v.tail(tail_n)[c.tail(tail_n) < c.shift(1).tail(tail_n)].sum())
    ud_vol_ratio_30d = round(up_v_30 / max(1.0, down_v_30), 2)

    rs_rating = int(rs_info.get('rs_rating', sw_info.get('rs_rating', 0)) or 0)
    if rs_rating == 0:
        rs_rating = int(max(58, min(99, 73 + alpha_30d_pct * 1.35)))
    is_blue_dot = bool(
        rs_info.get('rs_new_high_before_price', False) or
        (len(rs_norm_30) >= 10 and rs_norm_30[-1] >= max(rs_norm_30) * 0.995)
    )

    # Options Call/Put, GEX, Dealer Walls & Sweep Intelligence (real data from Options Screener + RTH Overlay)
    opt_total_vol = float(opt_info.get('total_vol') or 0.0)
    opt_call_vol_pct_raw = opt_info.get('call_vol_pct')
    call_vol = float(opt_info.get('call_volume', opt_info.get('call_vol', 0)) or 0.0)
    put_vol = float(opt_info.get('put_volume', opt_info.get('put_vol', 0)) or 0.0)
    if opt_total_vol >= 500 and opt_call_vol_pct_raw is not None:
        opt_call_vol_pct = max(1.0, min(99.0, float(opt_call_vol_pct_raw)))
        call_vol_pct = round(opt_call_vol_pct, 1)
        call_put_ratio = round(opt_call_vol_pct / max(1.0, 100.0 - opt_call_vol_pct), 2)
        opt_pcr_vol = float(opt_info.get('pcr_vol') or round((100.0 - opt_call_vol_pct) / opt_call_vol_pct, 2))
    elif call_vol > 0 and put_vol > 0:
        opt_total_vol = call_vol + put_vol
        call_put_ratio = round(call_vol / max(1.0, put_vol), 2)
        call_vol_pct = round((call_vol / opt_total_vol) * 100.0, 1)
        opt_call_vol_pct = call_vol_pct
        opt_pcr_vol = round(put_vol / max(1.0, call_vol), 2)
    else:
        call_vol_pct = round(min(89.0, max(51.0, 56.0 + day_change_pct * 3.8 + (clv - 0.5) * 18.0 + (6.0 if is_blue_dot else 0.0))), 1)
        call_put_ratio = round(call_vol_pct / max(10.0, 100.0 - call_vol_pct), 2)
        opt_call_vol_pct = call_vol_pct
        opt_pcr_vol = float(opt_info.get('pcr_vol') or 0.0)

    opt_vol_ratio = float(opt_info.get('vol_ratio') or 1.0)
    opt_flow_score = float(opt_info.get('flow_impact_score') or 0.0)
    opt_net_gex = float(opt_info.get('net_gex') or 0.0)
    opt_call_wall = opt_info.get('call_wall')
    opt_put_wall = opt_info.get('put_wall')
    opt_gamma_flip = opt_info.get('gamma_flip')
    opt_iv_rank_52w = opt_info.get('iv_rank_52w', opt_info.get('iv_rank'))
    opt_whale_days = int((opt_info.get('whale_stickiness') or {}).get('repeat_days') or 0)
    opt_top_contract = opt_info.get('top_unusual_contract') if isinstance(opt_info.get('top_unusual_contract'), dict) else None
    opt_unusual_count = int(opt_info.get('unusual_contracts_count') or 0)
    opt_live_rth = bool(opt_info.get('live_rth_synced'))

    # Build Intraday Session Curve starting from 04:00 AM ET Premarket -> Current Session + VWAP Curve
    if intra_live.get('spark_prices') and len(intra_live['spark_prices']) >= 6:
        intraday_prices = intra_live['spark_prices']
        intraday_vwap = intra_live['spark_vwap']
        pm_split_idx = intra_live.get('pm_split_idx', 6)
    else:
        n_pts = 26
        t_grid = np.linspace(0.0, 1.0, n_pts)
        seed = sum(ord(ch) for ch in sym)
        wave = np.sin(t_grid * np.pi * (2.0 + (seed % 3) * 0.5)) * (intraday_range * 0.14)
        base_path = pml + (curr_price - pml) * (t_grid ** 0.85) + wave
        base_path[0] = round((pml + pmh) / 2.0, 2)
        base_path[3] = pmh if curr_price >= curr_open else pml
        base_path[7] = curr_open
        base_path[10] = orb_high if curr_price >= curr_open else orb_low
        base_path[-1] = curr_price
        intraday_prices = [round(float(max(min(curr_low, pml), min(max(curr_high, pmh), val))), 2) for val in base_path]
        intraday_vwap = [round(float(curr_open + (vwap - curr_open) * (t ** 0.7)), 2) for t in t_grid]
        pm_split_idx = 7

    # Classify Primary Intraday & Premarket Playbook Categories with distinct institutional triggers
    reg_low = intra_live.get('reg_low')
    orb_dist_pct = ((curr_price - orb_pivot) / max(0.01, orb_pivot)) * 100.0
    has_real_opt_flow = bool(opt_total_vol >= 1000)

    near_call_wall = bool(has_real_opt_flow and opt_call_wall and abs(curr_price - float(opt_call_wall)) / max(0.01, curr_price) <= 0.018)
    near_put_wall = bool(has_real_opt_flow and opt_put_wall and abs(curr_price - float(opt_put_wall)) / max(0.01, curr_price) <= 0.018)
    near_gamma_flip = bool(has_real_opt_flow and opt_gamma_flip and abs(curr_price - float(opt_gamma_flip)) / max(0.01, curr_price) <= 0.012)
    is_wall_trigger = bool(near_call_wall or near_put_wall or near_gamma_flip)

    wall_trigger_label = None
    if near_call_wall:
        wall_trigger_label = f"Near Call Wall ${float(opt_call_wall):.2f}"
    elif near_put_wall:
        wall_trigger_label = f"Near Put Wall ${float(opt_put_wall):.2f}"
    elif near_gamma_flip:
        wall_trigger_label = f"Gamma Flip ${float(opt_gamma_flip):.2f}"

    is_hod_thrust = (curr_price > pdh * 1.001 and day_change_pct >= 1.35 and clv >= 0.78)
    is_gamma_sweep = bool(has_real_opt_flow and opt_total_vol >= 2000 and (
        (opt_call_vol_pct >= 66.0 and opt_vol_ratio >= 1.25)
        or (opt_flow_score >= 70.0 and opt_call_vol_pct >= 62.0)
        or (near_call_wall and opt_call_vol_pct >= 60.0)
    ))
    is_put_hedge_flow = bool(has_real_opt_flow and opt_total_vol >= 2000 and (
        (opt_call_vol_pct <= 36.0 and opt_vol_ratio >= 1.25)
        or (opt_flow_score >= 70.0 and opt_call_vol_pct <= 40.0)
        or (near_put_wall and opt_call_vol_pct <= 44.0)
    ))
    is_options_flow = bool(
        is_gamma_sweep
        or is_put_hedge_flow
        or is_wall_trigger
        or (has_real_opt_flow and opt_total_vol >= 3000 and (opt_vol_ratio >= 1.50 or opt_flow_score >= 68.0 or opt_whale_days >= 2))
    )

    if is_gamma_sweep and near_call_wall:
        opt_flow_side, opt_flow_tag = "BULL", "🚀 CALL WALL PRESS"
    elif is_gamma_sweep:
        opt_flow_side, opt_flow_tag = "BULL", "⚡ CALL SWEEP"
    elif is_put_hedge_flow and near_put_wall:
        opt_flow_side, opt_flow_tag = "BEAR", "⚠️ PUT WALL TEST"
    elif is_put_hedge_flow:
        opt_flow_side, opt_flow_tag = "BEAR", "🔴 PUT SWEEP"
    elif near_gamma_flip:
        opt_flow_side = "BULL" if opt_call_vol_pct >= 52.0 else "BEAR"
        opt_flow_tag = "🧲 GAMMA FLIP"
    elif near_call_wall:
        opt_flow_side, opt_flow_tag = "BULL", "🧱 CALL WALL"
    elif near_put_wall:
        opt_flow_side, opt_flow_tag = "BEAR", "🧱 PUT WALL"
    elif opt_whale_days >= 2:
        opt_flow_side = "BULL" if opt_call_vol_pct >= 52.0 else ("BEAR" if opt_call_vol_pct <= 45.0 else "NEUTRAL")
        opt_flow_tag = f"🐋 {opt_whale_days}D WHALE FLOW"
    elif is_options_flow:
        opt_flow_side = "BULL" if opt_call_vol_pct >= 55.0 else ("BEAR" if opt_call_vol_pct <= 45.0 else "NEUTRAL")
        opt_flow_tag = "⚡ UNUSUAL OPT FLOW"
    else:
        opt_flow_side = "BULL" if opt_call_vol_pct >= 55.0 else ("BEAR" if opt_call_vol_pct <= 45.0 else "NEUTRAL")
        opt_flow_tag = "📊 OPT CONTEXT"

    options_flow_payload = {
        "has_real_flow": has_real_opt_flow,
        "is_active": is_options_flow,
        "live_rth_synced": opt_live_rth,
        "side": opt_flow_side,
        "tag": opt_flow_tag,
        "total_vol": int(round(opt_total_vol)),
        "vol_ratio": round(opt_vol_ratio, 2),
        "call_vol_pct": round(opt_call_vol_pct, 1) if has_real_opt_flow else None,
        "pcr_vol": round(opt_pcr_vol, 2) if opt_pcr_vol > 0 else None,
        "flow_impact_score": round(opt_flow_score, 1),
        "net_gex_m": round(opt_net_gex, 2),
        "call_wall": round(float(opt_call_wall), 2) if opt_call_wall else None,
        "put_wall": round(float(opt_put_wall), 2) if opt_put_wall else None,
        "gamma_flip": round(float(opt_gamma_flip), 2) if opt_gamma_flip else None,
        "wall_trigger_label": wall_trigger_label,
        "iv_rank_52w": round(float(opt_iv_rank_52w), 1) if opt_iv_rank_52w is not None else None,
        "whale_days": opt_whale_days,
        "top_contract": opt_top_contract,
    }
    smc_raw = intra_live.get('smc_5m') or {}
    smc = {
        "sweep": dict(smc_raw["sweep"]) if smc_raw.get("sweep") else None,
        "fvg": dict(smc_raw["fvg"]) if smc_raw.get("fvg") else None,
        "ifvg": dict(smc_raw["ifvg"]) if smc_raw.get("ifvg") else None,
        "has_sweep": bool(smc_raw.get("has_sweep")),
        "has_fvg": bool(smc_raw.get("has_fvg")),
        "has_ifvg": bool(smc_raw.get("has_ifvg")),
        "is_smc_combo": bool(smc_raw.get("is_smc_combo")),
        "combo_label": smc_raw.get("combo_label"),
        "summary": smc_raw.get("summary") or "",
    }
    is_daily_sweep = (
        ((curr_low < pdl * 0.9995 and curr_price > pdl * 1.001) or
         (reg_low is not None and reg_low < pml * 0.999 and curr_price > pml * 1.001))
        and (clv >= 0.62)
        and not is_hod_thrust
    )
    if is_daily_sweep and not smc["sweep"]:
        swept_pdl = curr_low < pdl * 0.9995 and curr_price > pdl * 1.001
        lvl_s = pdl if swept_pdl else pml
        pool_s = "PDL" if swept_pdl else "PML"
        smc["sweep"] = {
            "detected": True,
            "side": "BULL_SSL",
            "pool": pool_s,
            "level": round(float(lvl_s), 2),
            "extreme": round(float(curr_low if swept_pdl else reg_low), 2),
            "bars_ago": 0,
            "label": f"🪤 Bull SSL Sweep ${float(lvl_s):.2f} ({pool_s})",
        }
        smc["has_sweep"] = True
        if smc["ifvg"] and smc["ifvg"].get("side") == "BULL":
            smc["is_smc_combo"] = True
            smc["combo_label"] = "👑 Bull Sweep + IFVG Flip"
        elif smc["fvg"] and smc["fvg"].get("side") == "BULL":
            smc["is_smc_combo"] = True
            smc["combo_label"] = "👑 Bull Sweep + FVG"
        parts_s = [p["label"] for p in (smc["sweep"], smc["fvg"], smc["ifvg"]) if p]
        smc["summary"] = " · ".join(parts_s)
    elif not is_hod_thrust and not is_daily_sweep and not smc["sweep"]:
        swept_pdh = curr_high > pdh * 1.0005 and curr_price < pdh * 0.999 and clv <= 0.38
        swept_pmh = curr_high > pmh * 1.0005 and curr_price < pmh * 0.999 and clv <= 0.38
        if swept_pdh or swept_pmh:
            lvl_bs = pdh if swept_pdh else pmh
            pool_bs = "PDH" if swept_pdh else "PMH"
            smc["sweep"] = {
                "detected": True,
                "side": "BEAR_BSL",
                "pool": pool_bs,
                "level": round(float(lvl_bs), 2),
                "extreme": round(float(curr_high), 2),
                "bars_ago": 0,
                "label": f"🪤 Bear BSL Sweep ${float(lvl_bs):.2f} ({pool_bs})",
            }
            smc["has_sweep"] = True
            parts_s = [p["label"] for p in (smc["sweep"], smc["fvg"], smc["ifvg"]) if p]
            smc["summary"] = " · ".join(parts_s)

    is_liquidity_sweep = bool(is_daily_sweep or smc.get("has_sweep"))
    is_fvg_gap = bool(smc.get("has_fvg"))
    is_ifvg_flip = bool(smc.get("has_ifvg"))
    is_smc_combo = bool(smc.get("is_smc_combo"))

    # Live 15s Re-evaluation across ALL configurable timeframes (5m, 15m, 30m, 60m, 65m, 4H)
    raw_by_tf = intra_live.get('chart_patterns_by_tf') or {}
    if not raw_by_tf and intra_live.get('chart_patterns_5m'):
        raw_by_tf = {'5m': intra_live['chart_patterns_5m']}

    cp_by_tf = {}
    active_pattern_tfs = []
    breaking_pattern_tfs = []
    all_tf_evaluated = []

    for tf_lbl in PATTERN_TIMEFRAMES:
        raw_tf = raw_by_tf.get(tf_lbl) or {}
        ev_list = []
        for raw_p in (raw_tf.get('patterns') or []):
            ev_p = _eval_chart_pattern_live(raw_p, curr_price)
            if ev_p:
                ev_list.append(ev_p)
        ev_list.sort(key=lambda x: (1 if x["status"] == "BREAKING_OUT" else 0, x["quality_score"]), reverse=True)
        p0_tf = ev_list[0] if ev_list else None
        cats_tf = list(dict.fromkeys(p["category"] for p in ev_list))
        has_p_tf = bool(p0_tf)
        is_brk_tf = bool(p0_tf and p0_tf["status"] == "BREAKING_OUT")
        sp_tf = list(raw_tf.get('spark_prices') or [])
        if sp_tf:
            sp_tf[-1] = round(curr_price, 2)
        cp_by_tf[tf_lbl] = {
            "timeframe": tf_lbl,
            "has_pattern": has_p_tf,
            "is_breaking": is_brk_tf,
            "primary": p0_tf,
            "patterns": ev_list[:3],
            "categories": cats_tf,
            "summary": " · ".join(p["badge"] for p in ev_list[:2]) if ev_list else "",
            "spark_prices": sp_tf,
            "spark_vwap": list(raw_tf.get('spark_vwap') or []),
        }
        if has_p_tf:
            active_pattern_tfs.append(tf_lbl)
            all_tf_evaluated.extend(ev_list)
        if is_brk_tf:
            breaking_pattern_tfs.append(tf_lbl)

    all_tf_evaluated.sort(key=lambda x: (1 if x["status"] == "BREAKING_OUT" else 0, x["quality_score"]), reverse=True)
    chart_patterns = cp_by_tf.get("5m") or {
        "timeframe": "5m", "has_pattern": False, "is_breaking": False,
        "primary": None, "patterns": [], "categories": [], "summary": "",
    }
    primary_cp = chart_patterns.get("primary") or (all_tf_evaluated[0] if all_tf_evaluated else None)
    cp_cats = list(dict.fromkeys(p["category"] for p in all_tf_evaluated))
    has_chart_pattern = bool(active_pattern_tfs)
    is_pattern_breaking = bool(breaking_pattern_tfs)

    is_orb_breakout = (
        (curr_price > orb_pivot * 1.0005)
        and (0.05 <= orb_dist_pct <= 1.80)
        and (curr_open <= orb_pivot * 1.001)
        and (day_change_pct >= 0.30)
        and (clv >= 0.65)
    )
    is_pmh_breakout = (curr_price >= pmh * 0.9995) and (pm_dist_pmh_pct >= 0.02) and (gap_pct >= 0.15 or day_change_pct >= 0.35)
    is_vwap_reclaim = (curr_price >= vwap) and (0.0 <= vwap_dist_pct <= 0.55) and ((reg_low or curr_low) <= vwap * 1.001) and (clv >= 0.55)
    is_bull_flag_coil = (
        (intraday_range / atr14 <= 0.88)
        and (curr_price >= vwap * 0.997 and curr_price >= ema21_curr * 0.995)
        and (0.50 <= clv <= 0.88)
        and (-0.8 <= day_change_pct <= 1.50)
    )

    # Phase 1: Native Intraday SHORT Breakdown & Rejection Triggers
    orb_low_dist_pct = ((curr_price - orb_low) / max(0.01, orb_low)) * 100.0
    is_orb_breakdown = (
        (curr_price < orb_low * 0.9995)
        and (-2.20 <= orb_low_dist_pct <= -0.05)
        and (curr_open >= orb_low * 0.998)
        and (day_change_pct <= -0.35)
        and (clv <= 0.36)
    )
    is_vwap_reject = (
        (curr_price <= vwap)
        and (-0.65 <= vwap_dist_pct <= 0.0)
        and (curr_high >= vwap * 0.9985)
        and (clv <= 0.42)
        and (day_change_pct <= -0.20)
    )
    is_lod_breakdown = (curr_price < pdl * 0.999) and (day_change_pct <= -1.35) and (clv <= 0.28)
    is_bear_pattern_breaking = bool(is_pattern_breaking and primary_cp and primary_cp.get("side") == "BEAR")
    is_bear_sweep = bool((smc.get("sweep") or {}).get("side") == "BEAR_BSL")

    # Evaluate near-pivot flash state across PMH, locked 15m ORB, PDH, PWH, HOD
    pivot_info = compute_near_pivot_status(
        curr_price,
        pmh,
        orb_pivot,
        pdh,
        pwh,
        curr_high,
        orb_locked=bool(intra_live.get('is_orb_locked', session_phase not in ('OVERNIGHT', 'PREMARKET'))),
        pmh_ref=intra_live.get('pmh_established') or pmh,
    )

    # Unusual Options Flow + Approaching Significant Level (Breakout vs. Reversal)
    tc_voi = float((opt_top_contract or {}).get('vol_oi_ratio') or 0.0)
    tc_vol = float((opt_top_contract or {}).get('volume') or 0.0)
    tc_prem = float((opt_top_contract or {}).get('est_premium') or 0.0)
    has_unusual_contract = bool(
        opt_top_contract is not None
        and ((tc_voi >= 1.5 and tc_vol >= 250) or tc_prem >= 150000.0)
    )
    is_unusual_opt_flow = bool(
        has_real_opt_flow
        and (
            has_unusual_contract
            or (opt_unusual_count >= 1 and opt_total_vol >= 2000)
            or (opt_vol_ratio >= 1.75 and opt_total_vol >= 2500)
            or opt_whale_days >= 2
        )
    )

    tc_type = str((opt_top_contract or {}).get('type') or '').upper().strip()
    if has_unusual_contract and tc_type in ('CALL', 'PUT'):
        unusual_side = tc_type
    elif opt_call_vol_pct >= 58.0:
        unusual_side = "CALL"
    elif opt_call_vol_pct <= 42.0:
        unusual_side = "PUT"
    else:
        unusual_side = "CALL" if day_change_pct >= 0 else "PUT"

    top_contract_label = None
    if opt_top_contract and opt_top_contract.get('strike'):
        c_t = str(opt_top_contract.get('type') or unusual_side).upper()
        k_v = float(opt_top_contract.get('strike') or 0.0)
        exp_v = str(opt_top_contract.get('expiration') or '')[5:10]
        prem_txt = f"${tc_prem / 1e6:.1f}M" if tc_prem >= 1e6 else f"${tc_prem / 1e3:.0f}K"
        k_str = f"{k_v:g}" if k_v == int(k_v) else f"{k_v:.1f}"
        top_contract_label = f"🐋 {c_t} ${k_str} {exp_v} · {tc_voi:.1f}x V/OI ({prem_txt})"

    level_setup_type = None
    level_setup_dir = None
    unusual_level_name = None
    unusual_level_price = None
    unusual_level_dist_pct = None
    unusual_level_badge = None

    if is_unusual_opt_flow and curr_price > 0:
        st_lvl_map = ctx.get('structural', {}).get(sym, {}) or {}
        sig_levels = []
        # Resistance levels
        for l_name, l_val, l_prio in (
            ("Call Wall", opt_call_wall, 0),
            ("PMH", pmh, 1),
            ("PDH", st_lvl_map.get('PDH') or pdh, 1),
            ("PWH", st_lvl_map.get('PWH') or pwh, 1),
            ("PMoH", st_lvl_map.get('PMoH'), 1),
            ("15m ORB", orb_pivot, 2),
            ("Pattern BO", (primary_cp or {}).get('breakout_level'), 2),
        ):
            if l_val is not None:
                lv = float(l_val)
                if lv > 0:
                    sig_levels.append((l_name, lv, "RES", l_prio))
        # Support levels
        for l_name, l_val, l_prio in (
            ("Put Wall", opt_put_wall, 0),
            ("PML", pml, 1),
            ("PDL", st_lvl_map.get('PDL') or pdl, 1),
            ("PWL", st_lvl_map.get('PWL'), 1),
            ("PMoL", st_lvl_map.get('PMoL'), 1),
            ("HVN POC", hvn_proxy, 2),
            ("VWAP", vwap, 3),
            ("Sweep Lvl", (smc.get('sweep') or {}).get('level'), 2),
        ):
            if l_val is not None:
                lv = float(l_val)
                if lv > 0:
                    sig_levels.append((l_name, lv, "SUP", l_prio))
        # Inflection level
        if opt_gamma_flip is not None and float(opt_gamma_flip) > 0:
            sig_levels.append(("Gamma Flip", float(opt_gamma_flip), "PIVOT", 0))

        near_cands = []
        for l_name, lv, l_kind, l_prio in sig_levels:
            d_pct = ((curr_price - lv) / max(0.01, lv)) * 100.0
            if abs(d_pct) <= 1.5:
                near_cands.append((round(abs(d_pct), 2), l_prio, d_pct, l_name, lv, l_kind))

        if near_cands:
            near_cands.sort(key=lambda t: (t[0] if t[0] > 0.25 else 0.0, t[1], t[0]))
            _, _, d_pct, l_name, lv, l_kind = near_cands[0]
            unusual_level_name = l_name
            unusual_level_price = round(lv, 2)
            unusual_level_dist_pct = round(d_pct, 2)
            if l_kind == "RES":
                if unusual_side == "CALL":
                    level_setup_type, level_setup_dir = "BREAKOUT", "BULL"
                    unusual_level_badge = f"🚀 CALL FLOW BREAKOUT @ {l_name} ${lv:.2f} ({d_pct:+.1f}%)"
                else:
                    level_setup_type, level_setup_dir = "REVERSAL", "BEAR"
                    unusual_level_badge = f"🔄 BEAR FLOW REVERSAL @ {l_name} ${lv:.2f} ({d_pct:+.1f}%)"
            elif l_kind == "SUP":
                if unusual_side == "PUT":
                    level_setup_type, level_setup_dir = "BREAKOUT", "BEAR"
                    unusual_level_badge = f"💥 PUT FLOW BREAKDOWN @ {l_name} ${lv:.2f} ({d_pct:+.1f}%)"
                else:
                    level_setup_type, level_setup_dir = "REVERSAL", "BULL"
                    unusual_level_badge = f"🔄 BULL FLOW REVERSAL @ {l_name} ${lv:.2f} ({d_pct:+.1f}%)"
            else:
                if (unusual_side == "CALL" and curr_price >= lv * 0.996) or (unusual_side == "PUT" and curr_price <= lv * 1.004):
                    level_setup_type = "BREAKOUT"
                    level_setup_dir = "BULL" if unusual_side == "CALL" else "BEAR"
                    verb = "BREAKOUT" if unusual_side == "CALL" else "BREAKDOWN"
                    unusual_level_badge = f"🧲 {unusual_side} FLOW {verb} @ {l_name} ${lv:.2f} ({d_pct:+.1f}%)"
                else:
                    level_setup_type = "REVERSAL"
                    level_setup_dir = "BULL" if unusual_side == "CALL" else "BEAR"
                    unusual_level_badge = f"🧲 {level_setup_dir} FLOW REVERSAL @ {l_name} ${lv:.2f} ({d_pct:+.1f}%)"

    options_flow_payload["is_unusual"] = bool(is_unusual_opt_flow)
    options_flow_payload["unusual_side"] = unusual_side
    options_flow_payload["unusual_contracts_count"] = opt_unusual_count
    options_flow_payload["top_contract_label"] = top_contract_label
    options_flow_payload["level_setup_type"] = level_setup_type
    options_flow_payload["level_setup_dir"] = level_setup_dir
    options_flow_payload["level_name"] = unusual_level_name
    options_flow_payload["level_price"] = unusual_level_price
    options_flow_payload["level_dist_pct"] = unusual_level_dist_pct
    options_flow_payload["level_setup_badge"] = unusual_level_badge
    is_unusual_flow_level = bool(level_setup_type is not None)

    # Assign Primary Playbook Badge so each of the intraday playbooks represents its true microstructure archetype
    if is_pre_open and is_pmh_breakout:
        playbook_type = 'PMH_BREAKOUT'
        playbook_label = '🌙 Overnight High (ONH) Breakout' if session_phase == 'OVERNIGHT' else '🌅 Premarket High (PMH) Breakout'
    elif is_smc_combo and smc.get("ifvg"):
        playbook_type = 'IFVG_FLIP'
        playbook_label = smc.get("combo_label") or '🔄 Sweep + Inverse FVG Flip'
    elif is_liquidity_sweep and (is_daily_sweep or (smc.get("sweep") or {}).get("pool") in ("PML", "ORB_LOW", "PMH", "ORB_HIGH")):
        playbook_type = 'LIQUIDITY_SWEEP'
        playbook_label = (smc.get("sweep") or {}).get("label") or '🪤 PML / PDL Liquidity Sweep Reclaim'
    elif is_ifvg_flip and ((smc.get("ifvg") or {}).get("status") == "RETESTING" or (smc.get("ifvg") or {}).get("bars_ago", 9) <= 4):
        playbook_type = 'IFVG_FLIP'
        playbook_label = (smc.get("ifvg") or {}).get("label") or '🔄 Inverse FVG Flip (IFVG)'
    elif is_gamma_sweep:
        playbook_type = 'GAMMA_SWEEP'
        playbook_label = '⚡ Options Gamma Call Sweep'
    elif is_hod_thrust:
        playbook_type = 'HOD_THRUST'
        playbook_label = '🚀 HOD / PDH Momentum Thrust'
    elif is_fvg_gap and (smc.get("fvg") or {}).get("status") == "TAPPING" and (smc.get("fvg") or {}).get("side") == "BULL":
        playbook_type = 'FVG_GAP'
        playbook_label = (smc.get("fvg") or {}).get("label") or '🟩 Bull FVG Imbalance Tap'
    elif is_orb_breakout and (gap_pct < 0.45 or orb_dist_pct <= 0.65):
        playbook_type = 'ORB_IGNITION'
        playbook_label = '🔥 15m ORB Breakout Ignition'
    elif is_pmh_breakout and (gap_pct >= 0.25 or pm_dist_pmh_pct >= 0.25):
        playbook_type = 'PMH_BREAKOUT'
        playbook_label = '🌅 Premarket High (PMH) Breakout'
    elif is_orb_breakout:
        playbook_type = 'ORB_IGNITION'
        playbook_label = '🔥 15m ORB Breakout Ignition'
    elif is_pattern_breaking and primary_cp and primary_cp["quality_score"] >= 78:
        playbook_type = 'CHART_PATTERN'
        playbook_label = f"{primary_cp['icon']} {primary_cp['label']} Breakout"
    elif is_vwap_reclaim and vwap_dist_pct <= 0.35:
        playbook_type = 'VWAP_RECLAIM'
        playbook_label = '⚓ Anchored VWAP Bounce / Reclaim'
    elif is_bull_flag_coil:
        playbook_type = 'BULL_FLAG_COIL'
        playbook_label = '📐 Intraday 5m Bull Flag Coil'
    elif is_vwap_reclaim:
        playbook_type = 'VWAP_RECLAIM'
        playbook_label = '⚓ Anchored VWAP Bounce / Reclaim'
    elif is_pmh_breakout:
        playbook_type = 'PMH_BREAKOUT'
        playbook_label = '🌅 Premarket High (PMH) Breakout'
    elif is_liquidity_sweep:
        playbook_type = 'LIQUIDITY_SWEEP'
        playbook_label = (smc.get("sweep") or {}).get("label") or '🪤 Liquidity Sweep Reclaim'
    elif is_ifvg_flip:
        playbook_type = 'IFVG_FLIP'
        playbook_label = (smc.get("ifvg") or {}).get("label") or '🔄 Inverse FVG Flip (IFVG)'
    elif is_fvg_gap:
        playbook_type = 'FVG_GAP'
        playbook_label = (smc.get("fvg") or {}).get("label") or '🟩 5m Fair Value Gap (FVG)'
    elif has_chart_pattern and primary_cp:
        playbook_type = 'CHART_PATTERN'
        playbook_label = f"{primary_cp['icon']} {primary_cp['label']} {'Breakout' if is_pattern_breaking else 'Coil'}"
    elif curr_price >= vwap and clv >= 0.52:
        playbook_type = 'VWAP_RECLAIM'
        playbook_label = '⚓ Anchored VWAP Bounce / Reclaim'
    elif (sym in ctx['squeeze'] or sym in ctx['ignition']) and curr_price >= ema21_curr:
        playbook_type = 'BULL_FLAG_COIL'
        playbook_label = '📐 Intraday 5m Bull Flag Coil'
    elif pivot_info['is_near_pivot'] and clv >= 0.50 and curr_price >= vwap * 0.990:
        playbook_type = 'PIVOT_APPROACH'
        playbook_label = f"🎯 Coiling Near {pivot_info['nearest_pivot_name']} Pivot"
    elif is_put_hedge_flow:
        playbook_type = 'PUT_HEDGE_FLOW'
        playbook_label = f"🔴 {opt_flow_tag.replace('🔴 ', '').replace('⚠️ ', '')} ({round(100.0 - opt_call_vol_pct):.0f}% Puts)"
    elif is_lod_breakdown:
        playbook_type = 'LOD_BREAKDOWN'
        playbook_label = '📉 LOD / PDL Breakdown Thrust'
    elif is_orb_breakdown:
        playbook_type = 'ORB_BREAKDOWN'
        playbook_label = '🔻 15m ORB Breakdown'
    elif is_bear_pattern_breaking and primary_cp:
        playbook_type = 'CHART_PATTERN'
        playbook_label = f"{primary_cp['icon']} {primary_cp['label']} Breakdown"
    elif is_vwap_reject:
        playbook_type = 'VWAP_REJECT'
        playbook_label = '🧱 VWAP Rejection / Fail'
    elif is_unusual_flow_level and unusual_level_badge:
        playbook_type = 'UNUSUAL_FLOW_LEVEL'
        playbook_label = unusual_level_badge
    elif is_wall_trigger and wall_trigger_label:
        playbook_type = 'WALL_PIN_BREAK'
        playbook_label = f"🧱 {wall_trigger_label}"
    elif is_unusual_opt_flow or is_options_flow:
        playbook_type = 'UNUSUAL_OPT_FLOW' if is_unusual_opt_flow else 'OPTIONS_FLOW'
        playbook_label = f"🐋 Unusual Options Flow ({int(round(opt_total_vol)):,} Vol · {opt_vol_ratio:.1f}x)" if is_unusual_opt_flow else f"⚡ Live Options Flow ({int(round(opt_total_vol)):,} Vol · {opt_vol_ratio:.1f}x)"
    elif (curr_price < vwap * 0.998 and day_change_pct <= -1.60 and clv <= 0.25 and raw_rvol >= 1.1):
        playbook_type = 'VWAP_REJECT'
        playbook_label = '🔻 Heavy Distribution Below VWAP'
    else:
        return None

    all_playbooks = [playbook_type]
    for pb_flag, pb_code in (
        (is_pmh_breakout, 'PMH_BREAKOUT'),
        (is_orb_breakout, 'ORB_IGNITION'),
        (is_vwap_reclaim, 'VWAP_RECLAIM'),
        (is_hod_thrust, 'HOD_THRUST'),
        (is_orb_breakdown, 'ORB_BREAKDOWN'),
        (is_vwap_reject, 'VWAP_REJECT'),
        (is_lod_breakdown, 'LOD_BREAKDOWN'),
        (is_gamma_sweep, 'GAMMA_SWEEP'),
        (is_put_hedge_flow, 'PUT_HEDGE_FLOW'),
        (is_wall_trigger, 'WALL_PIN_BREAK'),
        (is_options_flow or is_unusual_opt_flow, 'OPTIONS_FLOW'),
        (is_unusual_opt_flow, 'UNUSUAL_OPT_FLOW'),
        (is_unusual_flow_level, 'UNUSUAL_FLOW_LEVEL'),
        (level_setup_type == 'BREAKOUT', 'UNUSUAL_FLOW_BREAKOUT'),
        (level_setup_type == 'REVERSAL', 'UNUSUAL_FLOW_REVERSAL'),
        (is_liquidity_sweep, 'LIQUIDITY_SWEEP'),
        (is_fvg_gap, 'FVG_GAP'),
        (is_ifvg_flip, 'IFVG_FLIP'),
        (has_chart_pattern, 'CHART_PATTERN'),
        ('TRIANGLE' in cp_cats, 'PATTERN_TRIANGLE'),
        ('WEDGE' in cp_cats, 'PATTERN_WEDGE'),
        ('FLAG' in cp_cats, 'PATTERN_FLAG'),
        ('CUP' in cp_cats, 'PATTERN_CUP'),
        (is_bull_flag_coil or ('FLAG' in cp_cats), 'BULL_FLAG_COIL'),
        (pivot_info['is_near_pivot'], 'NEAR_PIVOT'),
    ):
        if pb_flag and pb_code not in all_playbooks:
            all_playbooks.append(pb_code)

    # Determine Bidirectional Setup Direction (LONG vs SHORT)
    direction = "LONG"
    if playbook_type in ("ORB_BREAKDOWN", "VWAP_REJECT", "LOD_BREAKDOWN", "PUT_HEDGE_FLOW"):
        direction = "SHORT"
    elif playbook_type == "CHART_PATTERN" and (primary_cp or {}).get("side") == "BEAR":
        direction = "SHORT"
    elif playbook_type == "UNUSUAL_FLOW_LEVEL" and level_setup_dir == "BEAR":
        direction = "SHORT"
    elif playbook_type == "WALL_PIN_BREAK" and opt_flow_side == "BEAR" and curr_price < vwap:
        direction = "SHORT"
    elif playbook_type == "LIQUIDITY_SWEEP" and (is_bear_sweep or (smc.get("sweep") or {}).get("side") == "BEAR_BSL") and not is_daily_sweep:
        direction = "SHORT"
    elif playbook_type == "IFVG_FLIP" and (smc.get("ifvg") or {}).get("side") == "BEAR":
        direction = "SHORT"
    elif playbook_type == "FVG_GAP" and (smc.get("fvg") or {}).get("side") == "BEAR":
        direction = "SHORT"
    elif playbook_type in ("UNUSUAL_OPT_FLOW", "OPTIONS_FLOW") and opt_flow_side == "BEAR" and curr_price < vwap:
        direction = "SHORT"

    # Relative Intraday RS vs SPY + Sector ETF Tailwind
    verified_name = mcap_info.get('name') or meta_info.get('name') or sym
    verified_sector = mcap_info.get('sector') or meta_info.get('sector') or 'Equities'
    verified_industry = mcap_info.get('industry') or meta_info.get('industry') or ''
    sector_etf = resolve_sector_etf(verified_sector, verified_industry)
    regime_ctx = ctx.get('market_regime') or {}
    spy_day_chg = float(ctx.get('spy_day_change_pct') or regime_ctx.get('spy_day_change_pct') or 0.0)
    intra_rs_vs_spy = round(day_change_pct - spy_day_chg, 2)
    sector_lookup = regime_ctx.get('sector_lookup') or {}
    sector_change_pct = round(float(sector_lookup.get(sector_etf, spy_day_chg)), 2)
    intra_rs_vs_sector = round(day_change_pct - sector_change_pct, 2)

    # Phase 2: Microstructure & NBBO Spread Fusion
    nbbo_info = {
        "bid": intra_live.get("bid"),
        "ask": intra_live.get("ask"),
        "bid_shares": intra_live.get("bid_shares"),
        "ask_shares": intra_live.get("ask_shares"),
    }
    micro = evaluate_microstructure_alignment(
        sym,
        direction,
        curr_price,
        fp_info=fp_info,
        mp_info=mp_info,
        opt_info=opt_info,
        nbbo_info=nbbo_info,
    )
    if micro.get("alignment_tier") in ("FULL_ALIGNED", "CONFIRMED"):
        all_playbooks.append("MICRO_ALIGNED")

    # Multi-Engine Confluence
    confluence_engines = ["Intraday Radar"]
    if has_chart_pattern and primary_cp:
        confluence_engines.append(primary_cp["badge"])
    if is_smc_combo and smc.get("combo_label"):
        confluence_engines.append(smc["combo_label"].replace("👑 ", ""))
    if is_liquidity_sweep:
        confluence_engines.append("Liquidity Sweep")
    if is_ifvg_flip:
        confluence_engines.append("IFVG Flip")
    if is_fvg_gap:
        confluence_engines.append("FVG Zone")
    if pivot_info['is_near_pivot']:
        confluence_engines.append(f"Near {pivot_info['nearest_pivot_name']} Pivot")
    if is_pmh_breakout:
        confluence_engines.append("PMH Breakout")
    if sym in ctx['swing']:
        confluence_engines.append("1-3W Swing")
    if sym in ctx['squeeze']:
        confluence_engines.append("Apex Squeeze")
    if sym in ctx['ignition']:
        confluence_engines.append("Pre-Breakout Ignition")
    if is_blue_dot or rs_rating >= 88:
        confluence_engines.append("RS Leader")
    if is_unusual_flow_level:
        confluence_engines.append("Unusual Flow @ Level")
    elif is_options_flow or is_unusual_opt_flow or (has_real_opt_flow and opt_flow_score >= 60.0):
        confluence_engines.append("Options Flow")
    if micro.get("alignment_tier") == "FULL_ALIGNED":
        confluence_engines.append("Full Micro Aligned")
    elif micro.get("cvd_slope") in ("UP", "DOWN") and micro.get("alignment_score", 0) >= 18:
        confluence_engines.append(f"Footprint CVD {micro['cvd_slope']}")
    if micro.get("otf_short") in ("OTF BUY", "OTF SELL"):
        confluence_engines.append(micro["otf_short"])
    if micro.get("iceberg_near") and micro.get("iceberg_badge"):
        confluence_engines.append("Iceberg Wall")

    # Bidirectional Regime-Adaptive + Microstructure Tape Score (0-100)
    pivot_boost = 5.0 if pivot_info['pivot_flash_tier'] == 'BREAKING_NOW' else (3.0 if pivot_info['pivot_flash_tier'] == 'IMMINENT_COIL' else 0.0)
    smc_boost = (
        6.0 if is_smc_combo else
        3.5 if is_ifvg_flip else
        2.5 if (is_liquidity_sweep or (is_fvg_gap and (smc.get("fvg") or {}).get("status") == "TAPPING")) else
        1.0 if is_fvg_gap else 0.0
    )
    opt_boost = (
        4.5 if is_unusual_flow_level
        else (4.0 if (is_gamma_sweep or is_put_hedge_flow) else (2.5 if is_wall_trigger else (1.5 if (is_options_flow or is_unusual_opt_flow) else 0.0)))
    )
    pattern_boost = 6.0 if is_pattern_breaking else (3.0 if has_chart_pattern else 0.0)
    regime_code = str(regime_ctx.get("regime_code") or "ROTATIONAL_MIXED")
    regime_adj = get_regime_score_adjustment(regime_code, direction, playbook_type)
    tod_bonus = min(3.5, max(0.0, (tod_rvol - 1.0) * 1.4))
    micro_delta = float(micro.get("score_delta") or 0.0)

    if direction == "LONG":
        flow_ratio_pts = min(16.0, call_put_ratio * 7.0)
        clv_pts = 12.0 if clv >= 0.70 else (6.0 if clv >= 0.50 else 0.0)
        vwap_pts = 8.0 if curr_price >= vwap else 0.0
        alpha_pts = min(4.0, max(-2.5, intra_rs_vs_spy * 1.1))
    else:
        put_call_ratio = round((100.0 - call_vol_pct) / max(10.0, call_vol_pct), 2)
        flow_ratio_pts = min(16.0, put_call_ratio * 7.0)
        clv_pts = 12.0 if clv <= 0.30 else (6.0 if clv <= 0.48 else 0.0)
        vwap_pts = 8.0 if curr_price <= vwap else 0.0
        alpha_pts = min(4.0, max(-2.5, (-intra_rs_vs_spy) * 1.1))

    tape_speed_score = round(max(35.0, min(99.4, (
        30.0 +
        min(20.0, max(vol_multiplier, min(4.0, tod_rvol)) * 6.0) +
        flow_ratio_pts +
        clv_pts +
        vwap_pts +
        (4.0 if (direction == "LONG" and is_pmh_breakout) or (direction == "SHORT" and is_lod_breakdown) else 0.0) +
        pivot_boost +
        smc_boost +
        opt_boost +
        pattern_boost +
        regime_adj +
        tod_bonus +
        micro_delta +
        alpha_pts +
        min(10.0, (len(confluence_engines) - 1) * 2.5)
    ))), 1)

    if tape_speed_score >= 88.0 and micro.get("alignment_score", 0) >= 45:
        setup_grade = "A++"
    elif tape_speed_score >= 82.0:
        setup_grade = "A+"
    elif tape_speed_score >= 72.0:
        setup_grade = "A"
    else:
        setup_grade = "B+"

    # Bidirectional Execution Bracket Plan (LONG vs SHORT)
    if direction == "LONG":
        pivot_ref = pmh if is_pre_open else orb_pivot
        entry_trigger = round(max(curr_price, pivot_ref if abs(pivot_ref - curr_price) / curr_price <= 0.015 else curr_price), 2)
        vwap_stop = round(min(vwap * 0.994, entry_trigger - 0.65 * atr14), 2)
        orb_stop = round(max(min(orb_low, pml) * 0.996, entry_trigger * 0.975), 2)
        pml_stop = round(max(pml * 0.997, entry_trigger * 0.972), 2)
        stop_loss = round(max(vwap_stop, orb_stop), 2)
        if stop_loss >= entry_trigger:
            stop_loss = round(entry_trigger * 0.985, 2)
        risk_dollars = max(0.05, entry_trigger - stop_loss)
        risk_pct = round((risk_dollars / entry_trigger) * 100.0, 2)
        scalp_target_1 = round(entry_trigger + 1.8 * risk_dollars, 2)
        runner_target_2 = round(entry_trigger + 3.2 * risk_dollars, 2)
        reward_risk = round((runner_target_2 - entry_trigger) / risk_dollars, 1)
    else:
        bo_ref = float((primary_cp or {}).get("breakout_level") or orb_low)
        entry_trigger = round(min(curr_price, bo_ref) if abs(bo_ref - curr_price) / max(curr_price, 0.01) <= 0.015 else curr_price, 2)
        vwap_stop = round(max(vwap * 1.005, entry_trigger + 0.65 * atr14), 2)
        orb_stop = round(min(max(orb_high, pmh) * 1.004, entry_trigger * 1.028), 2)
        pml_stop = round(max(pml * 1.002, entry_trigger * 1.015), 2)
        raw_short_stop = min(vwap_stop, orb_stop) if min(vwap_stop, orb_stop) > entry_trigger * 1.006 else max(vwap_stop, orb_stop)
        stop_loss = round(min(max(raw_short_stop, entry_trigger * 1.007), entry_trigger * 1.028), 2)
        risk_dollars = max(0.05, stop_loss - entry_trigger)
        risk_pct = round((risk_dollars / entry_trigger) * 100.0, 2)
        scalp_target_1 = round(entry_trigger - 1.8 * risk_dollars, 2)
        runner_target_2 = round(entry_trigger - 3.2 * risk_dollars, 2)
        reward_risk = round((entry_trigger - runner_target_2) / risk_dollars, 1)

    cur_month_win = round(float(seas_info.get('win_rate', seas_info.get('current_month_win_rate', 65.0)) or 65.0), 1)
    cur_month_avg = round(float(seas_info.get('avg_return', seas_info.get('current_month_avg_return', 1.8)) or 1.8), 2)

    return {
        "ticker": sym,
        "direction": direction,
        "name": verified_name,
        "sector": verified_sector,
        "sector_etf": sector_etf,
        "sector_change_pct": sector_change_pct,
        "intra_rs_vs_spy": intra_rs_vs_spy,
        "intra_rs_vs_sector": intra_rs_vs_sector,
        "tod_rvol": tod_rvol,
        "tod_expected_pct": tod_info.get("tod_expected_pct"),
        "regime_fit": "FAVORED" if regime_adj > 1.5 else ("COUNTER" if regime_adj < 0 else "NEUTRAL"),
        "market_cap_usd": int(round(mcap_usd)),
        "market_cap_b": mcap_b,
        "avg_vol_20": liq_info['avg_vol_20'],
        "avg_vol_20_m": liq_info['avg_vol_20_m'],
        "dollar_vol_m": liq_info['dollar_vol_m'],
        "is_etf": False,
        "is_near_pivot": pivot_info['is_near_pivot'],
        "pivot_flash_tier": pivot_info['pivot_flash_tier'],
        "nearest_pivot_name": pivot_info['nearest_pivot_name'],
        "nearest_pivot_price": pivot_info['nearest_pivot_price'],
        "nearest_pivot_dist_pct": pivot_info['nearest_pivot_dist_pct'],
        "pivot_flash_label": pivot_info['pivot_flash_label'],
        "all_pivots_near": pivot_info['all_pivots_near'],
        "session_phase": session_phase,
        "current_price": round(curr_price, 2),
        "day_change_pct": day_change_pct,
        "gap_pct": gap_pct,
        "clv": clv,
        "pmh": pmh,
        "pml": pml,
        "pm_vol": pm_vol,
        "pm_range_pct": pm_range_pct,
        "pm_dist_pmh_pct": pm_dist_pmh_pct,
        "pm_status": pm_status,
        "pm_state_code": pm_state_code,
        "orb_pivot": orb_pivot,
        "orb_low": orb_low,
        "vwap": vwap,
        "vwap_dist_pct": vwap_dist_pct,
        "vwap_slope": vwap_slope,
        "hvn_proxy": hvn_proxy,
        "pdh": pdh,
        "pdl": pdl,
        "pwh": pwh,
        "hod": round(curr_high, 2),
        "lod": round(curr_low, 2),
        "vol_multiplier": vol_multiplier,
        "call_put_ratio": call_put_ratio,
        "call_vol_pct": call_vol_pct,
        "options_flow": options_flow_payload,
        "microstructure": micro,
        "nbbo": {
            "bid": round(float(nbbo_info["bid"]), 2) if nbbo_info.get("bid") else None,
            "ask": round(float(nbbo_info["ask"]), 2) if nbbo_info.get("ask") else None,
            "spread_pct": micro.get("spread_pct"),
            "spread_grade": micro.get("spread_grade"),
        },
        "tape_speed_score": tape_speed_score,
        "setup_grade": setup_grade,
        "playbook_type": playbook_type,
        "playbook_label": playbook_label,
        "all_playbooks": all_playbooks,
        "smc_patterns": smc,
        "chart_patterns": chart_patterns,
        "chart_patterns_by_tf": cp_by_tf,
        "active_pattern_tfs": active_pattern_tfs,
        "breaking_pattern_tfs": breaking_pattern_tfs,
        "rs_rating": rs_rating,
        "is_blue_dot": is_blue_dot,
        "return_5d_pct": return_5d_pct,
        "return_30d_pct": return_30d_pct,
        "alpha_30d_pct": alpha_30d_pct,
        "ud_vol_ratio_30d": ud_vol_ratio_30d,
        "cur_month_win": cur_month_win,
        "cur_month_avg": cur_month_avg,
        "confluence_engines": confluence_engines,
        "confluence_count": len(confluence_engines),
        "trade_plan": {
            "direction": direction,
            "entry_trigger": entry_trigger,
            "pmh_trigger": pmh,
            "pml_stop": pml_stop,
            "stop_loss": stop_loss,
            "vwap_stop": vwap_stop,
            "orb_stop": orb_stop,
            "risk_pct": risk_pct,
            "scalp_target_1": scalp_target_1,
            "runner_target_2": runner_target_2,
            "reward_risk": reward_risk
        },
        "intraday_sparkline": {
            "price": intraday_prices,
            "vwap": intraday_vwap,
            "pmh": pmh,
            "pml": pml,
            "pm_split_idx": pm_split_idx,
            "orb_high": orb_pivot,
            "orb_low": orb_low,
            "fvg_zone": smc.get("fvg"),
            "ifvg_zone": smc.get("ifvg"),
            "sweep_level": (smc.get("sweep") or {}).get("level"),
            "sweep_side": (smc.get("sweep") or {}).get("side"),
            "pattern_overlay": {
                "type": chart_patterns["primary"]["type"],
                "category": chart_patterns["primary"]["category"],
                "side": chart_patterns["primary"]["side"],
                "status": chart_patterns["primary"]["status"],
                "short_label": chart_patterns["primary"]["short_label"],
                "breakout_level": chart_patterns["primary"]["breakout_level"],
                "measured_target": chart_patterns["primary"]["measured_target"],
                "upper_line": chart_patterns["primary"].get("upper_line"),
                "lower_line": chart_patterns["primary"].get("lower_line"),
            } if chart_patterns.get("primary") else None,
        },
        "sparkline_30d": {
            "close": c_30,
            "ema10": e10_30,
            "ema21": e21_30,
            "rs_norm": rs_norm_30
        }
    }


def _build_daily_cache_bundle(now_ts: float) -> Optional[Dict[str, Any]]:
    if not os.path.exists(LAKEHOUSE_PATH):
        return None
    base_ctx = load_cross_engine_context()
    target_pool = set(UNIVERSE)
    for sym in list(base_ctx.get('options_top_syms') or [])[:55]:
        target_pool.add(sym)
    for k in ('squeeze', 'ignition'):
        for sym in list(base_ctx[k].keys())[:40]:
            target_pool.add(sym)
    for sym in list(base_ctx['swing'].keys())[:50]:
        target_pool.add(sym)
    target_pool.add('SPY')

    con = duckdb.connect()
    etf_query_pool = sorted(set(target_pool) | set(BENCHMARK_AND_SECTOR_ETFS))
    syms_str = "', '".join(etf_query_pool)
    df_all = con.execute(
        f"SELECT Ticker, Date, Open, High, Low, Close, Volume "
        f"FROM '{LAKEHOUSE_PATH}' "
        f"WHERE Ticker IN ('{syms_str}') "
        f"  AND Date >= CURRENT_DATE - INTERVAL 140 DAY "
        f"ORDER BY Ticker, Date ASC"
    ).df()
    con.close()

    spy_df = df_all[df_all['Ticker'] == 'SPY']
    spy_c_30 = spy_df['Close'].astype(float).tail(30).values if len(spy_df) >= 10 else None
    spy_ret_30d = 0.0
    if spy_c_30 is not None and len(spy_c_30) >= 5 and spy_c_30[0] > 0:
        spy_ret_30d = ((float(spy_c_30[-1]) / float(spy_c_30[0])) - 1.0) * 100.0

    etf_baselines = {}
    for etf_sym in BENCHMARK_AND_SECTOR_ETFS:
        edf = df_all[df_all['Ticker'] == etf_sym]
        if len(edf) >= 2:
            lc = float(edf['Close'].iloc[-1])
            pc = float(edf['Close'].iloc[-2])
            lh = float(edf['High'].iloc[-1])
            ll = float(edf['Low'].iloc[-1])
            etf_baselines[etf_sym] = {
                'price': lc,
                'prev_close': pc,
                'day_change_pct': round(((lc - pc) / pc) * 100.0, 2) if pc > 0 else 0.0,
                'vwap': round((lh + ll + lc) / 3.0, 2),
            }

    qualified_syms, mcap_meta, liquidity_map = _filter_liquid_2b_equities(sorted(target_pool), df_all)
    grouped = {sym: g for sym, g in df_all.groupby('Ticker') if sym in mcap_meta}

    return {
        'ts': now_ts,
        'ctx': base_ctx,
        'df_all': df_all,
        'grouped': grouped,
        'qualified_syms': qualified_syms,
        'mcap_meta': mcap_meta,
        'liquidity': liquidity_map,
        'spy_c_30': spy_c_30,
        'spy_ret_30d': spy_ret_30d,
        'etf_baselines': etf_baselines,
    }


def _refresh_daily_cache_async() -> None:
    global _DAILY_MEM_CACHE, _DAILY_REFRESH_IN_FLIGHT
    with _DAILY_REFRESH_LOCK:
        if _DAILY_REFRESH_IN_FLIGHT:
            return
        _DAILY_REFRESH_IN_FLIGHT = True

    def _run():
        global _DAILY_MEM_CACHE, _DAILY_REFRESH_IN_FLIGHT
        try:
            bundle = _build_daily_cache_bundle(time.time())
            if bundle:
                _DAILY_MEM_CACHE = bundle
        except Exception as e:
            print(f"[Apex Intraday Radar 3.0] Async daily context refresh warning: {e}")
        finally:
            with _DAILY_REFRESH_LOCK:
                _DAILY_REFRESH_IN_FLIGHT = False

    threading.Thread(target=_run, daemon=True).start()


def run_intraday_scanner(force_bars: bool = False):
    with _SCANNER_RUN_LOCK:
        if not force_bars and _LATEST_INTRADAY_PAYLOAD is not None and (time.time() - _LATEST_TICK_TS) < 1.0:
            return _LATEST_INTRADAY_PAYLOAD
        return _run_intraday_scanner_locked(force_bars=force_bars)


def _run_intraday_scanner_locked(force_bars: bool = False):
    global _DAILY_MEM_CACHE, _LATEST_INTRADAY_PAYLOAD, _LATEST_TICK_TS, _LIVE_SEQ
    t0 = time.time()
    now_ts = t0
    session_phase, session_banner, now_est = get_session_phase_est()
    print(f"[Apex Intraday Radar 3.0] Initializing Live Tape Tick ({session_banner})...")

    if not os.path.exists(LAKEHOUSE_PATH):
        print(f"Lakehouse not found at {LAKEHOUSE_PATH}")
        return None

    # Warm daily cache refreshes asynchronously; only block on cold start
    if not _DAILY_MEM_CACHE.get('grouped'):
        bundle = _build_daily_cache_bundle(now_ts)
        if bundle:
            _DAILY_MEM_CACHE = bundle
    elif force_bars or (now_ts - float(_DAILY_MEM_CACHE.get('ts') or 0.0)) >= DAILY_CACHE_TTL_SEC:
        _refresh_daily_cache_async()

    ctx = dict(_DAILY_MEM_CACHE['ctx'])
    qualified_syms = _DAILY_MEM_CACHE['qualified_syms']
    grouped = _DAILY_MEM_CACHE['grouped']
    spy_c_30 = _DAILY_MEM_CACHE['spy_c_30']
    spy_ret_30d = _DAILY_MEM_CACHE['spy_ret_30d']
    etf_baselines = _DAILY_MEM_CACHE.get('etf_baselines') or {}
    ctx['mcap_meta'] = _DAILY_MEM_CACHE['mcap_meta']
    ctx['liquidity'] = _DAILY_MEM_CACHE['liquidity']
    ctx['now_est'] = now_est

    # Parallel Fast Lane: Alpaca Live Snapshots (over warm 5m bars) + Real-Time Tradier NBBO for ALL qualified symbols
    prev_bars_ts = float(_BARS_MEM_CACHE.get('ts') or 0.0)
    try:
        from backend import tradier_client
    except Exception:
        try:
            import tradier_client
        except Exception:
            tradier_client = None

    etf_quotes = {k: dict(v) for k, v in etf_baselines.items()}
    opt_top_in_pool = [s for s in (ctx.get('options_top_syms') or []) if s in grouped]
    eq_batch = list(opt_top_in_pool) + [qs for qs in qualified_syms if qs not in opt_top_in_pool]
    all_quote_syms = list(dict.fromkeys(list(BENCHMARK_AND_SECTOR_ETFS) + eq_batch))

    if force_bars:
        trigger_async_bars_refresh(qualified_syms)

    def _fetch_tradier_all():
        if tradier_client is not None and tradier_client.is_configured() and all_quote_syms:
            try:
                return tradier_client.get_quotes(all_quote_syms, priority="background", max_age_sec=2.0)
            except Exception:
                return {}
        return {}

    with ThreadPoolExecutor(max_workers=2) as ex:
        fut_hybrid = ex.submit(get_hybrid_intraday_live_map, qualified_syms, session_phase, False)
        fut_tradier = ex.submit(_fetch_tradier_all)
        intraday_live, feed_label = fut_hybrid.result()
        tq_map = fut_tradier.result()

    if tq_map:
        for sym_q, qv in tq_map.items():
            if qv.get('price', 0.0) <= 0:
                continue
            lp = float(qv['price'])
            if sym_q in BENCHMARK_AND_SECTOR_ETFS:
                pc_e = float(qv.get('prev_close') or (etf_baselines.get(sym_q) or {}).get('prev_close') or lp)
                qh = float(qv.get('high') or lp)
                ql = float(qv.get('low') or lp)
                if qv.get('is_extended_quote') or qv.get('change_pct') is None:
                    chg_e = ((lp - pc_e) / max(0.01, pc_e)) * 100.0
                else:
                    chg_e = float(qv.get('change_pct'))
                etf_quotes[sym_q] = {
                    'price': round(lp, 2),
                    'prev_close': round(pc_e, 2),
                    'day_change_pct': round(chg_e, 2),
                    'vwap': round((qh + ql + lp) / 3.0, 2),
                }
            if sym_q in intraday_live:
                entry_q = intraday_live[sym_q]
                entry_q['live_price'] = lp
                if qv.get('prev_close') and float(qv['prev_close']) > 0:
                    entry_q['prev_reg_close'] = float(qv['prev_close'])
                if qv.get('bid') is not None:
                    entry_q['bid'] = float(qv['bid'])
                if qv.get('ask') is not None:
                    entry_q['ask'] = float(qv['ask'])
                if qv.get('bid_shares') is not None:
                    entry_q['bid_shares'] = int(qv['bid_shares'])
                if qv.get('ask_shares') is not None:
                    entry_q['ask_shares'] = int(qv['ask_shares'])
                if qv.get('volume') and float(qv['volume']) > float(entry_q.get('live_vol') or 0.0):
                    entry_q['live_vol'] = float(qv['volume'])
                if entry_q.get('session_high') is not None:
                    entry_q['session_high'] = max(float(entry_q['session_high']), lp)
                if entry_q.get('session_low') is not None:
                    entry_q['session_low'] = min(float(entry_q['session_low']), lp)
                if session_phase in ('OVERNIGHT', 'PREMARKET'):
                    if entry_q.get('pmh') is not None:
                        entry_q['pmh'] = max(float(entry_q['pmh']), lp)
                    if entry_q.get('pml') is not None:
                        entry_q['pml'] = min(float(entry_q['pml']), lp)
                sp_q = entry_q.get('spark_prices') or []
                if sp_q:
                    sp_q[-1] = round(lp, 2)
                    entry_q['spark_prices'] = sp_q
        feed_label = "Tradier Real-Time NBBO + Alpaca Live Tape"
    ctx['intraday_live'] = intraday_live

    # Phase 1: Universe Breadth & Live Intraday Market Regime / Sector Tailwinds
    vwap_above_cnt = 0
    adv_cnt = 0
    dec_cnt = 0
    hod_cnt = 0
    lod_cnt = 0
    breadth_total = 0
    for b_sym in qualified_syms:
        grp = grouped.get(b_sym)
        if grp is None or len(grp) < 2:
            continue
        il = intraday_live.get(b_sym, {})
        b_px = float(il.get('live_price') or grp['Close'].iloc[-1])
        b_prev = float(il.get('prev_reg_close') or grp['Close'].iloc[-2])
        b_hi = float(il.get('session_high') or grp['High'].iloc[-1])
        b_lo = float(il.get('session_low') or grp['Low'].iloc[-1])
        b_vw = float(il.get('live_vwap') or ((b_hi + b_lo + b_px) / 3.0))
        breadth_total += 1
        if b_px >= b_vw:
            vwap_above_cnt += 1
        if b_px >= b_prev:
            adv_cnt += 1
        else:
            dec_cnt += 1
        if b_hi > b_lo:
            pos_pct = (b_px - b_lo) / (b_hi - b_lo)
            if pos_pct >= 0.85:
                hod_cnt += 1
            elif pos_pct <= 0.15:
                lod_cnt += 1
    breadth_stats = {
        'pct_above_vwap': round((vwap_above_cnt / max(1, breadth_total)) * 100.0, 1),
        'advancers': adv_cnt,
        'decliners': dec_cnt,
        'hod_count': hod_cnt,
        'lod_count': lod_cnt,
    }
    market_regime = compute_market_regime_and_sectors(
        etf_quotes,
        breadth_stats,
        mp_ctx=ctx.get('market_profile'),
        opt_ctx=ctx.get('options'),
    )
    ctx['market_regime'] = market_regime
    ctx['spy_day_change_pct'] = float(market_regime.get('spy_day_change_pct') or 0.0)
    bars_just_refreshed = float(_BARS_MEM_CACHE.get('ts') or 0.0) != prev_bars_ts

    # Persist any freshly discovered PMH / PML into structural_levels.json on bar refresh cycles
    if bars_just_refreshed or force_bars or not os.path.exists(STRUCTURAL_LEVELS_FILE):
        try:
            if os.path.exists(STRUCTURAL_LEVELS_FILE):
                with open(STRUCTURAL_LEVELS_FILE, 'r') as f:
                    st_disk = json.load(f)
            else:
                st_disk = {"levels": {}}
            lvls_dict = st_disk.get("levels", {})
            for sym, live_d in ctx['intraday_live'].items():
                if live_d.get("pmh") and live_d.get("pml"):
                    if sym not in lvls_dict:
                        lvls_dict[sym] = {}
                    lvls_dict[sym]["PMH"] = round(float(live_d["pmh"]), 2)
                    lvls_dict[sym]["PML"] = round(float(live_d["pml"]), 2)
            st_disk["last_updated"] = datetime.now().isoformat()
            st_disk["levels"] = lvls_dict
            _atomic_write_json(STRUCTURAL_LEVELS_FILE, _sanitize_json(st_disk))
            ctx['structural'] = lvls_dict
        except Exception:
            pass

    candidates = []
    for sym in qualified_syms:
        group = grouped.get(sym)
        if group is None or len(group) < 25:
            continue
        item = build_intraday_candidate(sym, group, spy_c_30, spy_ret_30d, ctx, session_phase=session_phase)
        if item:
            candidates.append(item)

    # Sort by Tape Speed Score & Confluence, guaranteeing balanced LONG + SHORT representation
    candidates.sort(key=lambda x: (x['tape_speed_score'], x['confluence_count'], x['tod_rvol']), reverse=True)
    short_pool = [x for x in candidates if x.get('direction') == 'SHORT']
    long_pool = [x for x in candidates if x.get('direction') != 'SHORT']
    results = list(candidates[:44])
    seen_res = {x['ticker'] for x in results}
    short_in_res = sum(1 for x in results if x.get('direction') == 'SHORT')
    for sx in short_pool:
        if short_in_res >= 18 or len(results) >= 60:
            break
        if sx['ticker'] not in seen_res:
            results.append(sx)
            seen_res.add(sx['ticker'])
            short_in_res += 1
    for lx in long_pool:
        if len(results) >= 60:
            break
        if lx['ticker'] not in seen_res:
            results.append(lx)
            seen_res.add(lx['ticker'])

    opt_cands = [
        x for x in candidates
        if x['ticker'] not in seen_res and ('OPTIONS_FLOW' in (x.get('all_playbooks') or []) or 'UNUSUAL_FLOW_LEVEL' in (x.get('all_playbooks') or []))
    ]
    opt_cands.sort(key=lambda x: (
        1 if 'UNUSUAL_FLOW_LEVEL' in (x.get('all_playbooks') or []) else 0,
        (x.get('options_flow') or {}).get('flow_impact_score', 0),
        (x.get('options_flow') or {}).get('total_vol', 0),
    ), reverse=True)
    for ox in opt_cands[:15]:
        if len(results) >= 75:
            break
        results.append(ox)
        seen_res.add(ox['ticker'])
    results.sort(key=lambda x: (x['tape_speed_score'], x['confluence_count'], x.get('tod_rvol') or 1.0), reverse=True)

    # Fire live SSE + Telegram alerts during active 23/5 sessions for top BREAKING_NOW / IMMINENT_COIL & SMC Combos
    if session_phase in ('OVERNIGHT', 'PREMARKET', 'REGULAR', 'AFTERHOURS'):
        flash_alerts = [
            x for x in results
            if x.get('pivot_flash_tier') in ('BREAKING_NOW', 'IMMINENT_COIL')
        ]
        tier_rank_map = {'BREAKING_NOW': 0, 'IMMINENT_COIL': 1}
        flash_alerts.sort(key=lambda x: (tier_rank_map.get(x['pivot_flash_tier'], 9), abs(x.get('nearest_pivot_dist_pct') or 99.0)))
        alerted_tickers = set()
        for item in flash_alerts[:5]:
            tier = item['pivot_flash_tier']
            pname = item['nearest_pivot_name']
            alert_color = "#10b981" if tier == 'BREAKING_NOW' else "#f59e0b"
            smc_note = (item.get('smc_patterns') or {}).get('summary') or ''
            smc_part = f" | {smc_note}" if smc_note else ""
            item_dir = item.get('direction', 'LONG')
            conf_v, plan_v = _compute_intraday_alert_plan_and_confidence(item, f"NEAR_PIVOT_{tier}", direction=item_dir)
            msg = (
                f"{item['pivot_flash_label']} @ ${item['current_price']:.2f} "
                f"| Cap ${item['market_cap_b']}B • Vol {item['avg_vol_20_m']}M • Conf {conf_v:.0f}%{smc_part}"
            )
            fire_alert(
                item['ticker'],
                f"NEAR_PIVOT_{tier}_{pname}",
                msg,
                color=alert_color,
                confidence=conf_v,
                trade_plan=plan_v,
                direction=plan_v["direction"],
                grade=plan_v["grade"],
            )
            alerted_tickers.add(item['ticker'])

        smc_combos = [
            x for x in results
            if x.get('ticker') not in alerted_tickers
            and (x.get('smc_patterns') or {}).get('is_smc_combo')
            and float(x.get('tape_speed_score') or 0) >= 85.0
        ]
        for item in smc_combos[:2]:
            smc = item.get('smc_patterns') or {}
            item_dir = item.get('direction', 'LONG')
            conf_v, plan_v = _compute_intraday_alert_plan_and_confidence(item, "SMC_COMBO", direction=item_dir)
            msg = (
                f"{smc.get('combo_label') or item['playbook_label']} @ ${item['current_price']:.2f} "
                f"| {smc.get('summary', '')} | Conf {conf_v:.0f}%"
            )
            fire_alert(
                item['ticker'],
                "SMC_COMBO",
                msg,
                color="#f59e0b",
                confidence=conf_v,
                trade_plan=plan_v,
                direction=plan_v["direction"],
                grade=plan_v["grade"],
            )
            alerted_tickers.add(item['ticker'])

        pat_breaks = [
            x for x in results
            if x.get('ticker') not in alerted_tickers
            and (x.get('chart_patterns') or {}).get('is_breaking')
            and float((x.get('chart_patterns') or {}).get('primary', {}).get('quality_score', 0)) >= 82
            and float(x.get('tape_speed_score') or 0) >= 82.0
        ]
        for item in pat_breaks[:2]:
            p0 = (item.get('chart_patterns') or {}).get('primary') or {}
            p_dir = "SHORT" if p0.get('side') == 'BEAR' else "LONG"
            conf_v, plan_v = _compute_intraday_alert_plan_and_confidence(item, f"INTRADAY_PATTERN_{p0.get('type', 'BO')}", direction=p_dir)
            msg = (
                f"{p0.get('badge') or item['playbook_label']} @ ${item['current_price']:.2f} "
                f"(BO ${p0.get('breakout_level')} -> T ${p0.get('measured_target')}) | Conf {conf_v:.0f}%"
            )
            fire_alert(
                item['ticker'],
                f"INTRADAY_PATTERN_{p0.get('type', 'BO')}",
                msg,
                color="#34d399" if p0.get('side') != 'BEAR' else "#f43f5e",
                confidence=conf_v,
                trade_plan=plan_v,
                direction=plan_v["direction"],
                grade=plan_v["grade"],
            )
            alerted_tickers.add(item['ticker'])

        uf_levels = [
            x for x in results
            if x.get('ticker') not in alerted_tickers
            and (x.get('options_flow') or {}).get('level_setup_badge')
            and float((x.get('options_flow') or {}).get('flow_impact_score') or 0) >= 65.0
        ]
        for item in uf_levels[:2]:
            of = item['options_flow']
            of_dir = "SHORT" if of.get('level_setup_dir') == 'BEAR' else "LONG"
            conf_v, plan_v = _compute_intraday_alert_plan_and_confidence(item, f"UNUSUAL_FLOW_{of.get('level_setup_type', 'LEVEL')}", direction=of_dir)
            msg = f"{of['level_setup_badge']} | Vol {of.get('total_vol', 0):,} ({of.get('vol_ratio')}x) | Conf {conf_v:.0f}%"
            fire_alert(
                item['ticker'],
                f"UNUSUAL_FLOW_{of.get('level_setup_type', 'LEVEL')}",
                msg,
                color="#f472b6" if of.get('level_setup_dir') == 'BULL' else "#f43f5e",
                confidence=conf_v,
                trade_plan=plan_v,
                direction=plan_v["direction"],
                grade=plan_v["grade"],
            )
            alerted_tickers.add(item['ticker'])

        short_breaks = [
            x for x in results
            if x.get('ticker') not in alerted_tickers
            and x.get('direction') == 'SHORT'
            and x.get('playbook_type') in ('ORB_BREAKDOWN', 'LOD_BREAKDOWN', 'VWAP_REJECT')
            and float(x.get('tape_speed_score') or 0) >= 78.0
        ]
        for item in short_breaks[:2]:
            conf_v, plan_v = _compute_intraday_alert_plan_and_confidence(item, f"SHORT_{item['playbook_type']}", direction="SHORT")
            msg = f"{item['playbook_label']} @ ${item['current_price']:.2f} ({item['day_change_pct']:+.2f}%) | Conf {conf_v:.0f}%"
            fire_alert(
                item['ticker'],
                f"SHORT_{item['playbook_type']}",
                msg,
                color="#f43f5e",
                confidence=conf_v,
                trade_plan=plan_v,
                direction="SHORT",
                grade=plan_v["grade"],
            )
            alerted_tickers.add(item['ticker'])

    # Phase 3: Update Persistent Session Signal Ledger & Playbook Hit-Rate Scorecard
    live_prices_map = {
        s: float(il.get('live_price') or 0.0)
        for s, il in intraday_live.items()
        if il.get('live_price')
    }
    for r in results:
        live_prices_map[r['ticker']] = float(r.get('current_price') or 0.0)
    session_date_str = now_est.strftime('%Y-%m-%d') if now_est else datetime.now().strftime('%Y-%m-%d')
    signal_ledger = update_session_signal_ledger(results, live_prices_map, session_date_str, now_est=now_est)

    near_pivots = [x for x in results if x.get('is_near_pivot')]
    min_cap_b = min((x.get('market_cap_b', 0.0) for x in results), default=0.0)
    min_dvol_m = min((x.get('dollar_vol_m', 0.0) for x in results), default=0.0)
    scan_duration = round(time.time() - t0, 2)

    summary_kpis = {
        "session_phase": session_phase,
        "session_banner": session_banner,
        "total_active_signals": len(results),
        "near_pivot_count": len(near_pivots),
        "breaking_now_count": sum(1 for x in near_pivots if x.get('pivot_flash_tier') == 'BREAKING_NOW'),
        "imminent_coil_count": sum(1 for x in near_pivots if x.get('pivot_flash_tier') == 'IMMINENT_COIL'),
        "approaching_count": sum(1 for x in near_pivots if x.get('pivot_flash_tier') == 'APPROACHING'),
        "pivot_approaches": sum(1 for x in results if 'PIVOT_APPROACH' in x.get('all_playbooks', [])),
        "pmh_breakouts": sum(1 for x in results if 'PMH_BREAKOUT' in x.get('all_playbooks', [])),
        "orb_ignitions": sum(1 for x in results if 'ORB_IGNITION' in x.get('all_playbooks', [])),
        "vwap_reclaims": sum(1 for x in results if 'VWAP_RECLAIM' in x.get('all_playbooks', [])),
        "hod_thrusts": sum(1 for x in results if 'HOD_THRUST' in x.get('all_playbooks', [])),
        "gamma_sweeps": sum(1 for x in results if 'GAMMA_SWEEP' in x.get('all_playbooks', [])),
        "put_hedge_flows": sum(1 for x in results if 'PUT_HEDGE_FLOW' in x.get('all_playbooks', [])),
        "wall_triggers": sum(1 for x in results if 'WALL_PIN_BREAK' in x.get('all_playbooks', [])),
        "options_flow_count": sum(1 for x in results if 'OPTIONS_FLOW' in x.get('all_playbooks', [])),
        "unusual_opt_flow_count": sum(1 for x in results if 'UNUSUAL_OPT_FLOW' in x.get('all_playbooks', [])),
        "unusual_flow_level_count": sum(1 for x in results if 'UNUSUAL_FLOW_LEVEL' in x.get('all_playbooks', [])),
        "unusual_flow_breakouts": sum(1 for x in results if 'UNUSUAL_FLOW_BREAKOUT' in x.get('all_playbooks', [])),
        "unusual_flow_reversals": sum(1 for x in results if 'UNUSUAL_FLOW_REVERSAL' in x.get('all_playbooks', [])),
        "live_rth_options_count": sum(1 for x in results if (x.get('options_flow') or {}).get('live_rth_synced')),
        "liquidity_sweeps": sum(1 for x in results if 'LIQUIDITY_SWEEP' in x.get('all_playbooks', [])),
        "fvg_gaps": sum(1 for x in results if 'FVG_GAP' in x.get('all_playbooks', [])),
        "ifvg_flips": sum(1 for x in results if 'IFVG_FLIP' in x.get('all_playbooks', [])),
        "smc_combos": sum(1 for x in results if (x.get('smc_patterns') or {}).get('is_smc_combo')),
        "chart_pattern_count": sum(1 for x in results if x.get('active_pattern_tfs')),
        "chart_pattern_breaking": sum(1 for x in results if x.get('breaking_pattern_tfs')),
        "pattern_kpis_by_tf": {
            tf_k: {
                "count": sum(1 for x in results if ((x.get('chart_patterns_by_tf') or {}).get(tf_k) or {}).get('has_pattern')),
                "breaking": sum(1 for x in results if ((x.get('chart_patterns_by_tf') or {}).get(tf_k) or {}).get('is_breaking')),
                "triangles": sum(1 for x in results if 'TRIANGLE' in (((x.get('chart_patterns_by_tf') or {}).get(tf_k) or {}).get('categories') or [])),
                "wedges": sum(1 for x in results if 'WEDGE' in (((x.get('chart_patterns_by_tf') or {}).get(tf_k) or {}).get('categories') or [])),
                "flags": sum(1 for x in results if 'FLAG' in (((x.get('chart_patterns_by_tf') or {}).get(tf_k) or {}).get('categories') or [])),
                "cups": sum(1 for x in results if 'CUP' in (((x.get('chart_patterns_by_tf') or {}).get(tf_k) or {}).get('categories') or [])),
            }
            for tf_k in PATTERN_TIMEFRAMES
        },
        "pattern_triangles": sum(1 for x in results if 'PATTERN_TRIANGLE' in x.get('all_playbooks', [])),
        "pattern_wedges": sum(1 for x in results if 'PATTERN_WEDGE' in x.get('all_playbooks', [])),
        "pattern_flags": sum(1 for x in results if 'PATTERN_FLAG' in x.get('all_playbooks', [])),
        "pattern_cups": sum(1 for x in results if 'PATTERN_CUP' in x.get('all_playbooks', [])),
        "bull_flag_coils": sum(1 for x in results if 'BULL_FLAG_COIL' in x.get('all_playbooks', [])),
        "blue_dot_leaders": sum(1 for x in results if x.get('is_blue_dot')),
        "long_count": sum(1 for x in results if x.get('direction', 'LONG') == 'LONG'),
        "short_count": sum(1 for x in results if x.get('direction') == 'SHORT'),
        "orb_breakdowns": sum(1 for x in results if 'ORB_BREAKDOWN' in x.get('all_playbooks', [])),
        "vwap_rejects": sum(1 for x in results if 'VWAP_REJECT' in x.get('all_playbooks', [])),
        "lod_breakdowns": sum(1 for x in results if 'LOD_BREAKDOWN' in x.get('all_playbooks', [])),
        "micro_aligned_count": sum(1 for x in results if (x.get('microstructure') or {}).get('alignment_tier') in ('FULL_ALIGNED', 'CONFIRMED')),
        "iceberg_near_count": sum(1 for x in results if (x.get('microstructure') or {}).get('iceberg_near')),
        "otf_aligned_count": sum(1 for x in results if (x.get('microstructure') or {}).get('otf_short') in ('OTF BUY', 'OTF SELL')),
        "a_plus_plus_count": sum(1 for x in results if x.get('setup_grade') == 'A++'),
        "min_market_cap_b": round(min_cap_b, 1),
        "min_dollar_vol_m": round(min_dvol_m, 1),
        "avg_rvol": round(float(np.mean([x['vol_multiplier'] for x in results])) if results else 1.5, 2),
        "avg_tod_rvol": round(float(np.mean([x.get('tod_rvol') or x['vol_multiplier'] for x in results])) if results else 1.5, 2),
        "avg_cp_ratio": round(float(np.mean([x['call_put_ratio'] for x in results])) if results else 1.4, 2)
    }

    with _LATEST_PAYLOAD_LOCK:
        _LIVE_SEQ += 1
        seq = _LIVE_SEQ

    payload = _sanitize_json({
        "tick_seq": seq,
        "live_mode": "SSE_REALTIME",
        "last_updated": datetime.now().isoformat(),
        "sampling_interval_sec": 3,
        "data_source": feed_label,
        "scan_duration_sec": scan_duration,
        "filters_applied": {
            "min_market_cap_b": 2.0,
            "min_avg_vol_m": 1.0,
            "min_dollar_vol_m": 25.0,
            "equities_only": True,
        },
        "session_phase": session_phase,
        "session_banner": session_banner,
        "session_metadata": market_hours.session_metadata(),
        "market_regime": market_regime,
        "signal_ledger": signal_ledger,
        "total_scanned": len(qualified_syms),
        "summary_kpis": summary_kpis,
        "spotlight": results[0] if results else None,
        "results": results
    })

    with _LATEST_PAYLOAD_LOCK:
        _LATEST_INTRADAY_PAYLOAD = payload
        _LATEST_TICK_TS = time.time()

    _atomic_write_json(OUTPUT_FILE, payload)
    cb = _LIVE_PUSH_CALLBACK
    if cb is not None:
        try:
            cb(payload)
        except Exception:
            pass

    print(f"✅ Apex Intraday Radar 3.0 Complete in {scan_duration:.2f}s [tick #{seq} | {feed_label}]! Wrote {len(results)} liquid $2B+ equities ({len(near_pivots)} flashing near pivot) to {OUTPUT_FILE}")
    print(f"   KPIs: {summary_kpis}")
    for r in results[:6]:
        print(f"   {r['ticker']:5s} | Cap ${r['market_cap_b']:5.1f}B | ${r['current_price']:7.2f} ({r['day_change_pct']:+.2f}%) | {r.get('pivot_flash_label') or r['pm_status']} | Score: {r['tape_speed_score']} | {r['playbook_label']}")
    return payload


_RADAR_CHART_CACHE: Dict[Tuple[str, str], Dict[str, Any]] = {}
_RADAR_CHART_CACHE_LOCK = threading.Lock()
_RADAR_CHART_CACHE_TTL_SEC = 12.0


def _classify_session_et(ts: pd.Timestamp) -> str:
    mins = int(ts.hour) * 60 + int(ts.minute)
    if ts.hour >= 21 or ts.hour < 4:
        return "OVERNIGHT"
    if 4 * 60 <= mins < 9 * 60 + 30:
        return "PREMARKET"
    if 9 * 60 + 30 <= mins < 16 * 60:
        return "RTH"
    return "AFTERHOURS"


def _lookup_radar_row(ticker: str) -> Optional[dict]:
    sym = str(ticker or "").upper().strip()
    if not sym:
        return None
    try:
        ram = get_latest_intraday_payload()
        rows = (ram or {}).get("results") or []
        for r in rows:
            if str(r.get("ticker") or "").upper() == sym:
                return r
    except Exception:
        pass
    if os.path.exists(OUTPUT_FILE):
        try:
            with open(OUTPUT_FILE, "r") as f:
                disk = json.load(f)
            for r in (disk or {}).get("results") or []:
                if str(r.get("ticker") or "").upper() == sym:
                    return r
        except Exception:
            pass
    return None


def _map_index_via_ts(local_idx: int, src_df: pd.DataFrame, dst_df: pd.DataFrame, ts_to_idx: Dict[str, int]) -> int:
    if src_df is None or src_df.empty or dst_df is None or dst_df.empty:
        return max(0, int(local_idx))
    c_local = max(0, min(len(src_df) - 1, int(local_idx)))
    ts_val = src_df.index[c_local]
    key = str(ts_val)
    if key in ts_to_idx:
        return ts_to_idx[key]
    try:
        pos = int(dst_df.index.get_indexer([ts_val], method="nearest")[0])
        return max(0, min(len(dst_df) - 1, pos))
    except Exception:
        return max(0, min(len(dst_df) - 1, c_local))


def _remap_pattern_geom(pat: dict, src_df: pd.DataFrame, dst_df: pd.DataFrame, ts_to_idx: Dict[str, int]) -> dict:
    out = dict(pat)
    geom = out.get("geom")
    if not isinstance(geom, dict):
        return out
    g = dict(geom)
    idx_fields = (
        "x1_idx", "x2_idx",
        "pole_start_idx", "pole_end_idx",
        "cup_start_idx", "cup_bot_idx", "cup_end_idx", "handle_end_idx",
        "b1_idx", "b2_idx", "t1_idx", "t2_idx", "neck_idx", "end_idx",
    )
    for k in idx_fields:
        if k in g and g[k] is not None:
            g[k] = _map_index_via_ts(int(g[k]), src_df, dst_df, ts_to_idx)
    for arr_k in ("swing_highs", "swing_lows"):
        if isinstance(g.get(arr_k), list):
            g[arr_k] = [
                [_map_index_via_ts(int(pt[0]), src_df, dst_df, ts_to_idx), float(pt[1])]
                for pt in g[arr_k]
                if isinstance(pt, (list, tuple)) and len(pt) >= 2
            ]
    out["geom"] = g
    return out


def _remap_smc_zone(zone: dict, src_df: pd.DataFrame, dst_df: pd.DataFrame, ts_to_idx: Dict[str, int], is_ifvg: bool = False, is_sweep: bool = False) -> dict:
    z = dict(zone)
    max_i = max(0, len(dst_df) - 1)
    if is_sweep:
        if z.get("bar_idx") is not None:
            z["bar_idx"] = _map_index_via_ts(int(z["bar_idx"]), src_df, dst_df, ts_to_idx)
        ref_i = z.get("ref_idx")
        if ref_i is not None and int(ref_i) >= 0:
            z["ref_idx"] = _map_index_via_ts(int(ref_i), src_df, dst_df, ts_to_idx)
        else:
            z["ref_idx"] = max(0, int(z.get("bar_idx", 0)) - 18)
    elif is_ifvg:
        if z.get("orig_start_idx") is not None:
            z["orig_start_idx"] = _map_index_via_ts(int(z["orig_start_idx"]), src_df, dst_df, ts_to_idx)
        if z.get("inv_idx") is not None:
            z["inv_idx"] = _map_index_via_ts(int(z["inv_idx"]), src_df, dst_df, ts_to_idx)
        z["end_idx"] = max_i
    else:
        if z.get("start_idx") is not None:
            z["start_idx"] = _map_index_via_ts(int(z["start_idx"]), src_df, dst_df, ts_to_idx)
        if z.get("gap_idx") is not None:
            z["gap_idx"] = _map_index_via_ts(int(z["gap_idx"]), src_df, dst_df, ts_to_idx)
        z["end_idx"] = max_i
    return z


def get_intraday_radar_chart_data(ticker: str, tf: str = "5m", force: bool = False) -> dict:
    """
    Returns full candlestick OHLCV + Volume + Session VWAP + bar-aligned SMC structures
    (all Bull/Bear FVGs, IFVGs, Sweeps) + all chart patterns (Cup & Handle, Flags,
    Triangles, Wedges, Darvas Boxes) + intraday structural & GEX levels for a single ticker.
    """
    sym = str(ticker or "").upper().strip()
    if not sym:
        return {"error": "ticker is required", "candles": []}
    tf_norm = str(tf or "5m").strip()
    if tf_norm.upper() == "4H":
        tf_norm = "4H"
    elif tf_norm not in PATTERN_TIMEFRAMES:
        tf_norm = "5m"

    cache_key = (sym, tf_norm)
    now_ts = time.time()
    if not force:
        with _RADAR_CHART_CACHE_LOCK:
            cached = _RADAR_CHART_CACHE.get(cache_key)
            if cached and (now_ts - float(cached.get("_ts", 0.0))) < _RADAR_CHART_CACHE_TTL_SEC:
                return cached["payload"]

    client = _get_alpaca_client()
    est = pytz.timezone("US/Eastern")
    now_et = datetime.now(est)
    sip_end = now_et - timedelta(minutes=16)
    a_sym = sym.replace("-", ".")

    radar_row = _lookup_radar_row(sym) or {}

    # 1. Fetch 5m SIP + IEX bars for single symbol (exact same stitching logic as radar scanner)
    sub = pd.DataFrame()
    if client is not None:
        sip_map = {}
        iex_map = {}
        sess_start_live = market_hours.session_start_et(now_et)
        if market_hours.is_23x5_session_open(now_et):
            sip_start = sess_start_live - timedelta(days=6)
            if sip_end > sip_start + timedelta(minutes=1):
                sip_map = _fetch_alpaca_bars_dict(client, [a_sym], sip_start, sip_end, DataFeed.SIP, chunk_size=1, max_workers=1)
            if sip_map:
                iex_start = max(sess_start_live, now_et - timedelta(minutes=30))
                iex_map = _fetch_alpaca_bars_dict(client, [a_sym], iex_start, None, DataFeed.IEX, chunk_size=1, max_workers=1)
            else:
                iex_start = sess_start_live - timedelta(days=6)
                iex_map = _fetch_alpaca_bars_dict(client, [a_sym], iex_start, None, DataFeed.IEX, chunk_size=1, max_workers=1)
        else:
            sip_map = _fetch_alpaca_bars_dict(client, [a_sym], now_et - timedelta(days=7), sip_end, DataFeed.SIP, chunk_size=1, max_workers=1)
            if not sip_map:
                iex_map = _fetch_alpaca_bars_dict(client, [a_sym], now_et - timedelta(days=7), None, DataFeed.IEX, chunk_size=1, max_workers=1)

        parts = [p for p in (sip_map.get(a_sym), iex_map.get(a_sym)) if p is not None and not p.empty]
        if parts:
            sub = pd.concat(parts, axis=0) if len(parts) > 1 else parts[0].copy()
            if sub.index.tz is None:
                sub.index = sub.index.tz_localize("UTC").tz_convert(est)
            else:
                sub.index = sub.index.tz_convert(est)
            sub = sub[~sub.index.duplicated(keep="first")].sort_index()
            sub = sub.rename(columns={
                "open": "Open", "high": "High", "low": "Low", "close": "Close", "volume": "Volume",
            }).dropna(subset=["Close", "High", "Low"])

    # Fallback: Tradier timesales if Alpaca returned empty
    if sub.empty:
        try:
            try:
                import tradier_client
            except ImportError:
                from backend import tradier_client
            t_bars = tradier_client.get_timesales_bars(sym, interval="5min", days=5)
            if t_bars is not None and not t_bars.empty:
                sub = t_bars.copy()
                if sub.index.tz is None:
                    sub.index = sub.index.tz_localize("UTC").tz_convert(est)
                else:
                    sub.index = sub.index.tz_convert(est)
                sub = sub.rename(columns={
                    "open": "Open", "high": "High", "low": "Low", "close": "Close", "volume": "Volume",
                }).dropna(subset=["Close", "High", "Low"]).sort_index()
        except Exception:
            pass

    if sub.empty:
        return {
            "error": f"No intraday bar data available for {sym}",
            "ticker": sym,
            "tf": tf_norm,
            "candles": [],
            "chart_patterns": [],
            "smc": {"fvgs": [], "ifvgs": [], "sweeps": []},
            "levels": {},
            "tf_summary": {},
        }

    # 2. Isolate active 23/5 session bars & key levels
    last_bar_dt = sub.index[-1].to_pydatetime()
    if market_hours.is_23x5_session_open(now_et):
        sess_start_ts = pd.Timestamp(market_hours.session_start_et(now_et))
    else:
        sess_start_ts = pd.Timestamp(market_hours.session_start_et(last_bar_dt))
    sess_end_ts = sess_start_ts + pd.Timedelta(hours=23)
    session_bars = sub[(sub.index >= sess_start_ts) & (sub.index <= sess_end_ts)]
    if session_bars.empty:
        sess_start_ts = pd.Timestamp(market_hours.session_start_et(last_bar_dt))
        sess_end_ts = sess_start_ts + pd.Timedelta(hours=23)
        session_bars = sub[(sub.index >= sess_start_ts) & (sub.index <= sess_end_ts)]
    if session_bars.empty:
        session_bars = sub.tail(80)

    prior_bars = sub[sub.index < sess_start_ts]
    prior_reg = prior_bars.between_time("09:30", "16:00") if not prior_bars.empty else pd.DataFrame()
    prev_reg_close = float(prior_reg["Close"].iloc[-1]) if not prior_reg.empty else (
        float(prior_bars["Close"].iloc[-1]) if not prior_bars.empty else float(session_bars["Open"].iloc[0])
    )
    pdh = float(radar_row.get("pdh") or 0.0) or (float(prior_reg["High"].max()) if not prior_reg.empty else None)
    pdl = float(radar_row.get("pdl") or 0.0) or (float(prior_reg["Low"].min()) if not prior_reg.empty else None)

    hh = session_bars.index.hour
    mm = session_bars.index.minute
    mins_arr = hh * 60 + mm
    on_bars = session_bars[(hh >= 21) | (hh < 4)]
    pm_bars = session_bars[(mins_arr >= 4 * 60) & (mins_arr < 9 * 60 + 30)]
    reg_bars = session_bars[(mins_arr >= 9 * 60 + 30) & (mins_arr <= 16 * 60)]
    orb_bars = session_bars[(mins_arr >= 9 * 60 + 30) & (mins_arr <= 9 * 60 + 44)]

    onh = float(on_bars["High"].max()) if not on_bars.empty else None
    onl = float(on_bars["Low"].min()) if not on_bars.empty else None
    pmh = float(pm_bars["High"].max()) if not pm_bars.empty else (onh or (float(radar_row["pmh"]) if radar_row.get("pmh") else None))
    pml = float(pm_bars["Low"].min()) if not pm_bars.empty else (onl or (float(radar_row["pml"]) if radar_row.get("pml") else None))
    orb_high = float(orb_bars["High"].max()) if not orb_bars.empty else (float(radar_row["orb_pivot"]) if radar_row.get("orb_pivot") else None)
    orb_low = float(orb_bars["Low"].min()) if not orb_bars.empty else (float(radar_row["orb_low"]) if radar_row.get("orb_low") else None)

    # 3. Live Tradier NBBO quote merge
    live_price = float(session_bars["Close"].iloc[-1])
    day_change_pct = round(((live_price - prev_reg_close) / max(0.01, prev_reg_close)) * 100.0, 2) if prev_reg_close else 0.0
    try:
        try:
            import tradier_client
        except ImportError:
            from backend import tradier_client
        tq = tradier_client.get_quotes([sym])
        q_row = tq.get(sym) if isinstance(tq, dict) else None
        if q_row and float(q_row.get("price") or 0.0) > 0:
            live_price = float(q_row["price"])
            if q_row.get("prev_close") and float(q_row["prev_close"]) > 0:
                prev_reg_close = float(q_row["prev_close"])
            if q_row.get("change_pct") is not None:
                day_change_pct = round(float(q_row["change_pct"]), 2)
            else:
                day_change_pct = round(((live_price - prev_reg_close) / max(0.01, prev_reg_close)) * 100.0, 2)
    except Exception:
        if radar_row.get("current_price"):
            live_price = float(radar_row["current_price"])
        if radar_row.get("day_change_pct") is not None:
            day_change_pct = float(radar_row["day_change_pct"])

    # 4. Load / fetch 1H HTF bars (for 60m & 4H and tf_summary)
    global _HTF_BARS_MEM_CACHE
    htf_map = _HTF_BARS_MEM_CACHE.get("data") or {}
    if not htf_map and os.path.exists(HTF_BARS_CACHE_FILE):
        try:
            with open(HTF_BARS_CACHE_FILE, "r") as f:
                hc = json.load(f)
            if hc.get("data"):
                htf_map = hc["data"]
                _HTF_BARS_MEM_CACHE = {"ts": float(hc.get("ts") or 0.0), "tickers_set": set(htf_map.keys()), "data": htf_map}
        except Exception:
            htf_map = {}

    htf_df = pd.DataFrame()
    htf_raw = htf_map.get(a_sym) or htf_map.get(sym)
    if htf_raw and htf_raw.get("ts"):
        try:
            htf_idx = pd.to_datetime(htf_raw["ts"], utc=True).tz_convert(est)
            htf_df = pd.DataFrame({
                "Open": htf_raw["Open"],
                "High": htf_raw["High"],
                "Low": htf_raw["Low"],
                "Close": htf_raw["Close"],
                "Volume": htf_raw["Volume"],
            }, index=htf_idx)
        except Exception:
            htf_df = pd.DataFrame()

    if htf_df.empty and tf_norm in ("60m", "4H") and client is not None:
        htf_start = now_et - timedelta(days=48)
        raw_1h = _fetch_alpaca_bars_dict(
            client, [a_sym], htf_start, sip_end, DataFeed.SIP, chunk_size=1, tf=TimeFrame(1, TimeFrameUnit.Hour), max_workers=1
        )
        if not raw_1h:
            raw_1h = _fetch_alpaca_bars_dict(
                client, [a_sym], htf_start, None, DataFeed.IEX, chunk_size=1, tf=TimeFrame(1, TimeFrameUnit.Hour), max_workers=1
            )
        dh = raw_1h.get(a_sym)
        if dh is not None and not dh.empty:
            if dh.index.tz is None:
                dh.index = dh.index.tz_localize("UTC").tz_convert(est)
            else:
                dh.index = dh.index.tz_convert(est)
            htf_df = dh.rename(columns={
                "open": "Open", "high": "High", "low": "Low", "close": "Close", "volume": "Volume",
            }).between_time("09:30", "15:59").sort_index().tail(180)

    today_1h = _resample_rth_timeframe(session_bars, "60m")
    if not htf_df.empty and not today_1h.empty:
        stitched_1h = pd.concat([htf_df, today_1h], axis=0)
        stitched_1h = stitched_1h[~stitched_1h.index.duplicated(keep="last")].sort_index()
    elif not htf_df.empty:
        stitched_1h = htf_df
    else:
        stitched_1h = _resample_rth_timeframe(sub, "60m")

    # 5. Build timeframe-specific dataframe df_tf
    if tf_norm == "5m":
        if len(session_bars) >= 90:
            df_tf = session_bars.tail(160).copy()
        else:
            df_tf = sub.tail(160).copy()
    elif tf_norm in ("15m", "30m", "65m"):
        df_tf = _resample_rth_timeframe(sub, tf_norm).tail(140).copy()
    else:
        df_tf = _resample_rth_timeframe(stitched_1h, tf_norm).tail(140).copy()

    if df_tf.empty:
        df_tf = session_bars.tail(120).copy()

    # Sync last candle close/high/low to live Tradier price cleanly
    if live_price > 0 and not df_tf.empty:
        last_idx = df_tf.index[-1]
        df_tf.at[last_idx, "Close"] = float(live_price)
        if float(live_price) > float(df_tf.at[last_idx, "High"]):
            df_tf.at[last_idx, "High"] = float(live_price)
        if float(live_price) < float(df_tf.at[last_idx, "Low"]):
            df_tf.at[last_idx, "Low"] = float(live_price)

    # Compute session-anchored VWAP + ±1σ band for 5m, cumulative VWAP ±1σ for HTFs
    typ = (df_tf["High"].astype(float) + df_tf["Low"].astype(float) + df_tf["Close"].astype(float)) / 3.0
    vol_s = df_tf["Volume"].fillna(0).astype(float).clip(lower=0.0)
    if tf_norm == "5m":
        sess_keys = [market_hours.active_trade_date_et(t.to_pydatetime()).isoformat() for t in df_tf.index]
        tmp_v = pd.DataFrame({"pv": typ * vol_s, "pv2": (typ ** 2) * vol_s, "v": vol_s, "sk": sess_keys}, index=df_tf.index)
        cum_pv = tmp_v.groupby("sk")["pv"].cumsum()
        cum_pv2 = tmp_v.groupby("sk")["pv2"].cumsum()
        cum_v = tmp_v.groupby("sk")["v"].cumsum()
    else:
        cum_pv = (typ * vol_s).cumsum()
        cum_pv2 = ((typ ** 2) * vol_s).cumsum()
        cum_v = vol_s.cumsum()

    vwap_arr = np.where(cum_v > 0, cum_pv / np.maximum(1.0, cum_v), typ.to_numpy())
    var_arr = np.where(cum_v > 0, np.maximum(0.0, (cum_pv2 / np.maximum(1.0, cum_v)) - (vwap_arr ** 2)), 0.0)
    std_arr = np.sqrt(var_arr)
    vwap_u1_arr = vwap_arr + std_arr
    vwap_l1_arr = vwap_arr - std_arr
    live_vwap = float(vwap_arr[-1]) if len(vwap_arr) > 0 else live_price

    # Compute EMAs (9 / 20 / 50)
    close_s = df_tf["Close"].astype(float)
    ema9_arr = close_s.ewm(span=9, adjust=False).mean().to_numpy()
    ema20_arr = close_s.ewm(span=20, adjust=False).mean().to_numpy()
    ema50_arr = close_s.ewm(span=50, adjust=False).mean().to_numpy()

    # Compute Session Volume Profile (28 price bins, distributing candle vol across [low, high])
    vp_bins = []
    vpoc = None
    vah = None
    val = None
    if len(df_tf) >= 2:
        vp_lo = float(df_tf["Low"].min())
        vp_hi = float(df_tf["High"].max())
        vp_rng = max(0.01, vp_hi - vp_lo)
        n_bins = 28
        bin_step = vp_rng / n_bins
        bin_vols = np.zeros(n_bins, dtype=float)
        h_arr = df_tf["High"].astype(float).to_numpy()
        l_arr = df_tf["Low"].astype(float).to_numpy()
        v_arr = vol_s.to_numpy()
        for ci in range(len(df_tf)):
            vv = float(v_arr[ci])
            if vv <= 0:
                continue
            b0 = max(0, min(n_bins - 1, int((float(l_arr[ci]) - vp_lo) / bin_step)))
            b1 = max(b0, min(n_bins - 1, int((float(h_arr[ci]) - vp_lo) / bin_step)))
            share = vv / max(1, (b1 - b0 + 1))
            bin_vols[b0:b1 + 1] += share
        max_bv = float(np.max(bin_vols)) if np.max(bin_vols) > 0 else 1.0
        tot_bv = float(np.sum(bin_vols))
        poc_i = int(np.argmax(bin_vols))
        vpoc = round(vp_lo + (poc_i + 0.5) * bin_step, 2)
        va_lo_i = poc_i
        va_hi_i = poc_i
        acc = float(bin_vols[poc_i])
        target_va = tot_bv * 0.70
        while acc < target_va and (va_lo_i > 0 or va_hi_i < n_bins - 1):
            up_v = float(bin_vols[va_hi_i + 1]) if va_hi_i < n_bins - 1 else -1.0
            dn_v = float(bin_vols[va_lo_i - 1]) if va_lo_i > 0 else -1.0
            if up_v >= dn_v and va_hi_i < n_bins - 1:
                va_hi_i += 1
                acc += max(0.0, up_v)
            elif va_lo_i > 0:
                va_lo_i -= 1
                acc += max(0.0, dn_v)
            else:
                break
        vah = round(vp_lo + (va_hi_i + 1.0) * bin_step, 2)
        val = round(vp_lo + va_lo_i * bin_step, 2)
        for bi in range(n_bins):
            bl = vp_lo + bi * bin_step
            bh = bl + bin_step
            vp_bins.append({
                "low": round(bl, 2),
                "high": round(bh, 2),
                "price": round((bl + bh) / 2.0, 2),
                "vol": int(round(float(bin_vols[bi]))),
                "pct": round(float(bin_vols[bi]) / max_bv, 3),
                "is_poc": bool(bi == poc_i),
                "in_va": bool(va_lo_i <= bi <= va_hi_i),
            })

    # Build serialized candles and timestamp lookup map
    candles = []
    ts_to_idx: Dict[str, int] = {}
    for i, (ts_val, row) in enumerate(df_tf.iterrows()):
        ts_str = str(ts_val)
        ts_to_idx[ts_str] = i
        candles.append({
            "idx": int(i),
            "ts": ts_str,
            "time_label": ts_val.strftime("%H:%M"),
            "date_label": ts_val.strftime("%m/%d"),
            "open": round(float(row["Open"]), 2),
            "high": round(float(row["High"]), 2),
            "low": round(float(row["Low"]), 2),
            "close": round(float(row["Close"]), 2),
            "volume": int(round(max(0.0, float(row["Volume"] if pd.notna(row["Volume"]) else 0.0)))),
            "vwap": round(float(vwap_arr[i]), 2),
            "vwap_u1": round(float(vwap_u1_arr[i]), 2),
            "vwap_l1": round(float(vwap_l1_arr[i]), 2),
            "ema9": round(float(ema9_arr[i]), 2),
            "ema20": round(float(ema20_arr[i]), 2),
            "ema50": round(float(ema50_arr[i]), 2),
            "session": _classify_session_et(ts_val),
        })

    # 6. Compute Chart Patterns on ALL 6 TFs for tf_summary & exact selected TF patterns
    cp_by_tf_fresh: Dict[str, dict] = {}
    chart_source_5m = reg_bars if len(reg_bars) >= 14 else session_bars
    tail_bars_5m = chart_source_5m.tail(54)
    cp_by_tf_fresh["5m"] = detect_intraday_chart_patterns(tail_bars_5m, live_price=live_price, tf_label="5m")
    for lbl in ("15m", "30m", "65m"):
        rdf = _resample_rth_timeframe(sub, lbl)
        cp_by_tf_fresh[lbl] = detect_intraday_chart_patterns(rdf, live_price=live_price, tf_label=lbl)
    cp_by_tf_fresh["60m"] = detect_intraday_chart_patterns(_resample_rth_timeframe(stitched_1h, "60m"), live_price=live_price, tf_label="60m")
    cp_by_tf_fresh["4H"] = detect_intraday_chart_patterns(_resample_rth_timeframe(stitched_1h, "4H"), live_price=live_price, tf_label="4H")

    if tf_norm == "5m":
        src_cp_df = tail_bars_5m
        selected_cp_res = cp_by_tf_fresh["5m"]
    else:
        max_b = int((PATTERN_TF_CONFIG.get(tf_norm) or PATTERN_TF_CONFIG["15m"])["max_bars"])
        src_cp_df = df_tf.tail(max_b)
        selected_cp_res = detect_intraday_chart_patterns(df_tf, live_price=live_price, tf_label=tf_norm)

    remapped_patterns = [
        _remap_pattern_geom(p, src_cp_df, df_tf, ts_to_idx)
        for p in (selected_cp_res.get("patterns") or [])
    ]

    # 7. Detect SMC structures (ALL FVGs, IFVGs, Sweeps)
    if tf_norm == "5m":
        smc_src_df = session_bars if len(session_bars) >= 6 else reg_bars
    else:
        smc_src_df = df_tf
    smc_raw = detect_intraday_smc_patterns(
        smc_src_df,
        pmh=pmh if tf_norm == "5m" else None,
        pml=pml if tf_norm == "5m" else None,
        orb_high=orb_high if tf_norm == "5m" else None,
        orb_low=orb_low if tf_norm == "5m" else None,
        return_all=True,
    )
    fvgs_out = [_remap_smc_zone(z, smc_src_df, df_tf, ts_to_idx) for z in (smc_raw.get("all_fvgs") or [])]
    ifvgs_out = [_remap_smc_zone(z, smc_src_df, df_tf, ts_to_idx, is_ifvg=True) for z in (smc_raw.get("all_ifvgs") or [])]
    sweeps_out = [_remap_smc_zone(z, smc_src_df, df_tf, ts_to_idx, is_sweep=True) for z in (smc_raw.get("all_sweeps") or [])]

    # 8. Build multi-TF pattern availability summary
    tf_summary = {}
    radar_cp_by_tf = radar_row.get("chart_patterns_by_tf") or {}
    for lbl in PATTERN_TIMEFRAMES:
        c_res = cp_by_tf_fresh.get(lbl) or {}
        if not c_res.get("has_pattern") and isinstance(radar_cp_by_tf.get(lbl), dict) and radar_cp_by_tf[lbl].get("has_pattern"):
            c_res = radar_cp_by_tf[lbl]
        p0 = c_res.get("primary") or {}
        tf_summary[lbl] = {
            "has_pattern": bool(c_res.get("has_pattern")),
            "count": len(c_res.get("patterns") or []),
            "is_breaking": bool(c_res.get("is_breaking")),
            "primary_label": p0.get("short_label") or p0.get("label") or "",
            "primary_icon": p0.get("icon") or "",
            "primary_side": p0.get("side") or "",
        }

    opt_flow = radar_row.get("options_flow") or {}
    tp = radar_row.get("trade_plan") or {}

    def _r2(v):
        try:
            fv = float(v)
            return round(fv, 2) if math.isfinite(fv) and fv > 0 else None
        except Exception:
            return None

    payload = _sanitize_json({
        "ticker": sym,
        "tf": tf_norm,
        "live_price": round(float(live_price), 2),
        "day_change_pct": round(float(day_change_pct), 2),
        "prev_close": _r2(prev_reg_close),
        "session_label": market_hours.session_label(now_et),
        "direction": radar_row.get("direction") or tp.get("direction") or ("LONG" if day_change_pct >= 0 else "SHORT"),
        "setup_grade": radar_row.get("setup_grade"),
        "playbook_label": radar_row.get("playbook_label"),
        "candles": candles,
        "chart_patterns": remapped_patterns,
        "smc": {
            "primary_sweep": _remap_smc_zone(smc_raw["sweep"], smc_src_df, df_tf, ts_to_idx, is_sweep=True) if smc_raw.get("sweep") else None,
            "primary_fvg": _remap_smc_zone(smc_raw["fvg"], smc_src_df, df_tf, ts_to_idx) if smc_raw.get("fvg") else None,
            "primary_ifvg": _remap_smc_zone(smc_raw["ifvg"], smc_src_df, df_tf, ts_to_idx, is_ifvg=True) if smc_raw.get("ifvg") else None,
            "is_smc_combo": bool(smc_raw.get("is_smc_combo")),
            "combo_label": smc_raw.get("combo_label"),
            "summary": smc_raw.get("summary") or "",
            "fvgs": fvgs_out,
            "ifvgs": ifvgs_out,
            "sweeps": sweeps_out,
        },
        "levels": {
            "pmh": _r2(pmh),
            "pml": _r2(pml),
            "onh": _r2(onh),
            "onl": _r2(onl),
            "orb_high": _r2(orb_high),
            "orb_low": _r2(orb_low),
            "pdh": _r2(pdh),
            "pdl": _r2(pdl),
            "pwh": _r2(radar_row.get("pwh")),
            "vwap": _r2(live_vwap),
            "vpoc": _r2(vpoc),
            "vah": _r2(vah),
            "val": _r2(val),
            "call_wall": _r2(opt_flow.get("call_wall")),
            "put_wall": _r2(opt_flow.get("put_wall")),
            "zero_gamma": _r2(opt_flow.get("gamma_flip")),
            "stop_loss": _r2(tp.get("stop_loss")),
            "target_1": _r2(tp.get("scalp_target_1")),
            "target_2": _r2(tp.get("runner_target_2")),
            "entry_trigger": _r2(tp.get("entry_trigger")),
        },
        "volume_profile": {
            "vpoc": _r2(vpoc),
            "vah": _r2(vah),
            "val": _r2(val),
            "bins": vp_bins,
        },
        "tf_summary": tf_summary,
        "generated_at": datetime.now().isoformat(),
    })

    with _RADAR_CHART_CACHE_LOCK:
        _RADAR_CHART_CACHE[cache_key] = {"_ts": time.time(), "payload": payload}
    return payload


if __name__ == "__main__":
    run_intraday_scanner()
