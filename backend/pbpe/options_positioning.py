"""
Pillar C: Options Positioning & Dealer Gamma Analyzer (Max 20 Points)
---------------------------------------------------------------------
Evaluates strike-level Net GEX around the pivot (+1/+2 strikes above pivot),
dealer Long vs. Short Gamma regime, 25-delta IV skew flattening, and Call OI/Vol
flow using existing gex_engine.py and local options_intelligence.db.

If no options data exists for the asset, returns available=False so Pillar A, B,
and D normalize proportionally to 100.
"""

from __future__ import annotations

import os
import sqlite3
import concurrent.futures
from typing import Any, Dict, List, Optional

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.dirname(BASE_DIR)
OPTIONS_DB_PATH = os.path.join(BACKEND_DIR, "data", "options_intelligence.db")
_GEX_POOL = concurrent.futures.ThreadPoolExecutor(max_workers=4)


def load_batch_options_summary(tickers: List[str]) -> Dict[str, List[Dict[str, Any]]]:
    """Load the latest 2 daily options summary rows per ticker in one SQLite query."""
    clean = sorted({str(t).upper().strip() for t in tickers if t})
    if not clean or not os.path.exists(OPTIONS_DB_PATH):
        return {}

    out: Dict[str, List[Dict[str, Any]]] = {}
    try:
        conn = sqlite3.connect(OPTIONS_DB_PATH, timeout=5.0)
        conn.row_factory = sqlite3.Row
        placeholders = ",".join(["?"] * len(clean))
        sql = f"""
            SELECT ticker, date, spot_price, total_call_oi, total_put_oi,
                   total_call_vol, total_put_vol, call_vol_pct, atm_iv_30d,
                   skew_25d, net_gex, max_pain
            FROM (
                SELECT ticker, date, spot_price, total_call_oi, total_put_oi,
                       total_call_vol, total_put_vol, call_vol_pct, atm_iv_30d,
                       skew_25d, net_gex, max_pain,
                       ROW_NUMBER() OVER (PARTITION BY ticker ORDER BY date DESC) AS rn
                FROM options_daily_summary
                WHERE ticker IN ({placeholders})
            )
            WHERE rn <= 2
            ORDER BY ticker ASC, date DESC
        """
        rows = conn.execute(sql, clean).fetchall()
        conn.close()
        for r in rows:
            sym = str(r["ticker"]).upper()
            out.setdefault(sym, []).append(dict(r))
    except Exception:
        return {}
    return out


def _fetch_live_gex_safe(ticker: str, timeout_sec: float = 3.5) -> Optional[Dict[str, Any]]:
    try:
        import sys
        if BACKEND_DIR not in sys.path:
            sys.path.insert(0, BACKEND_DIR)
        import gex_engine
        fut = _GEX_POOL.submit(gex_engine.get_gex_profile, ticker, "ALL", False)
        res = fut.result(timeout=timeout_sec)
        if isinstance(res, dict) and not res.get("error") and res.get("gex_profile"):
            return res
    except Exception:
        return None
    return None


def analyze_options_positioning(
    ticker: str,
    spot_price: float,
    pivot_price: float,
    pivot_type: str = "RESISTANCE",
    use_live_gex: bool = True,
    db_rows: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    Pillar C (Max 20 Points):
      1. Net GEX Regime at/above pivot (0-10 pts)
      2. 25d IV Skew & Call OI/Volume Flow (0-10 pts)
    """
    sym = str(ticker).upper().strip()
    ptype = str(pivot_type or "RESISTANCE").upper()

    if db_rows is None:
        db_rows = load_batch_options_summary([sym]).get(sym, [])

    live_gex = _fetch_live_gex_safe(sym) if use_live_gex else None

    if live_gex is None and not db_rows:
        return {
            "available": False,
            "score": 0.0,
            "sub_scores": {"net_gex_regime": 0.0, "iv_skew_call_flow": 0.0},
            "gex_regime": "UNAVAILABLE",
            "local_pivot_gex": 0.0,
            "call_wall": None,
            "put_wall": None,
            "zero_gamma": None,
            "skew_delta_25d": None,
            "call_vol_pct": None,
            "call_oi_delta_pct": None,
            "flow_source": "unavailable",
        }

    gex_score = 5.0
    gex_regime = "NEUTRAL_GAMMA"
    local_pivot_gex = 0.0
    call_wall = None
    put_wall = None
    zero_gamma = None
    live_call_vol_pct = None
    flow_source = "options_daily_summary"

    # 1. Net GEX Regime (0-10 pts)
    if live_gex is not None:
        flow_source = "live_gex_engine"
        kl = live_gex.get("key_levels") or {}
        totals = live_gex.get("totals") or {}
        call_wall = kl.get("call_wall")
        put_wall = kl.get("put_wall")
        zero_gamma = kl.get("zero_gamma")
        total_net_gex = float(totals.get("total_net_gex") or 0.0)

        tc = float(totals.get("total_call_vol") or 0.0)
        tp = float(totals.get("total_put_vol") or 0.0)
        if (tc + tp) > 0:
            live_call_vol_pct = round((tc / (tc + tp)) * 100.0, 1)

        profile = sorted(live_gex.get("gex_profile") or [], key=lambda r: float(r.get("strike") or 0.0))
        strikes = [float(r.get("strike") or 0.0) for r in profile]
        if strikes and pivot_price > 0:
            nearest_idx = min(range(len(strikes)), key=lambda i: abs(strikes[i] - pivot_price))
            if ptype == "RESISTANCE":
                sel_indices = [i for i in (nearest_idx, nearest_idx + 1, nearest_idx + 2) if 0 <= i < len(profile)]
            else:
                sel_indices = [i for i in (nearest_idx, nearest_idx - 1, nearest_idx - 2) if 0 <= i < len(profile)]
            local_pivot_gex = sum(float(profile[i].get("net_gex") or 0.0) for i in sel_indices)

        wall_near_pivot = False
        if ptype == "RESISTANCE" and call_wall and pivot_price > 0:
            wall_near_pivot = abs(float(call_wall) - pivot_price) / pivot_price <= 0.015
        elif ptype == "SUPPORT" and put_wall and pivot_price > 0:
            wall_near_pivot = abs(float(put_wall) - pivot_price) / pivot_price <= 0.015

        if local_pivot_gex < 0 or (zero_gamma and total_net_gex < 0 and pivot_price < float(zero_gamma)):
            gex_score = 10.0
            gex_regime = "SHORT_GAMMA_ACCELERATION"
        elif wall_near_pivot and local_pivot_gex > 0:
            gex_score = 1.0
            gex_regime = "POSITIVE_GEX_PIN_WALL"
        else:
            gex_score = 6.0 if local_pivot_gex >= 0 else 8.0
            gex_regime = "NEUTRAL_GAMMA"
    elif db_rows:
        latest = db_rows[0]
        net_gex_db = float(latest.get("net_gex") or 0.0)
        local_pivot_gex = net_gex_db
        if net_gex_db < 0:
            gex_score = 9.0
            gex_regime = "SHORT_GAMMA_ACCELERATION"
        elif net_gex_db > 50000:
            gex_score = 2.5
            gex_regime = "POSITIVE_GEX_PIN_WALL"
        else:
            gex_score = 5.5
            gex_regime = "NEUTRAL_GAMMA"

    # 2. IV Skew & Call Flow (0-10 pts)
    skew_delta = None
    call_oi_delta_pct = None
    call_vol_pct = live_call_vol_pct

    if db_rows:
        latest = db_rows[0]
        if call_vol_pct is None and latest.get("call_vol_pct") is not None:
            call_vol_pct = round(float(latest["call_vol_pct"]), 1)
        if len(db_rows) >= 2:
            prev = db_rows[1]
            s_now = latest.get("skew_25d")
            s_prev = prev.get("skew_25d")
            if s_now is not None and s_prev is not None:
                skew_delta = round(float(s_now) - float(s_prev), 3)
            oi_now = float(latest.get("total_call_oi") or 0.0)
            oi_prev = float(prev.get("total_call_oi") or 0.0)
            if oi_prev > 0:
                call_oi_delta_pct = round(((oi_now - oi_prev) / oi_prev) * 100.0, 2)

    # Skew points (0-5)
    if skew_delta is not None:
        if ptype == "RESISTANCE":
            if skew_delta <= -0.15:
                skew_pts = 5.0
            elif skew_delta <= 0.25:
                skew_pts = 3.0
            else:
                skew_pts = 1.0
        else:
            if skew_delta >= 0.15:
                skew_pts = 5.0
            elif skew_delta >= -0.25:
                skew_pts = 3.0
            else:
                skew_pts = 1.0
    else:
        skew_pts = 2.5

    # Flow & OI points (0-5)
    flow_pts = 0.0
    if call_vol_pct is not None:
        if ptype == "RESISTANCE":
            flow_pts += 2.5 if call_vol_pct >= 58.0 else (1.5 if call_vol_pct >= 50.0 else 0.5)
        else:
            put_pct = 100.0 - call_vol_pct
            flow_pts += 2.5 if put_pct >= 52.0 else (1.5 if put_pct >= 45.0 else 0.5)
    else:
        flow_pts += 1.25

    if call_oi_delta_pct is not None:
        if ptype == "RESISTANCE":
            flow_pts += 2.5 if call_oi_delta_pct > 1.0 else (1.5 if call_oi_delta_pct >= 0.0 else 0.5)
        else:
            flow_pts += 2.0
    else:
        flow_pts += 1.25

    skew_flow_score = round(min(10.0, skew_pts + flow_pts), 1)
    total_c = round(min(20.0, gex_score + skew_flow_score), 1)

    return {
        "available": True,
        "score": total_c,
        "sub_scores": {
            "net_gex_regime": round(gex_score, 1),
            "iv_skew_call_flow": skew_flow_score,
        },
        "gex_regime": gex_regime,
        "local_pivot_gex": round(float(local_pivot_gex), 2),
        "call_wall": round(float(call_wall), 2) if call_wall is not None else None,
        "put_wall": round(float(put_wall), 2) if put_wall is not None else None,
        "zero_gamma": round(float(zero_gamma), 2) if zero_gamma is not None else None,
        "skew_delta_25d": skew_delta,
        "call_vol_pct": call_vol_pct,
        "call_oi_delta_pct": call_oi_delta_pct,
        "flow_source": flow_source,
    }
