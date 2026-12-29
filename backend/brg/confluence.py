"""
Cross-Engine Confluence, ATR Extension Risk Guard & Live RTH Overlay for RRG_SMA (BRG).
Reads local screener JSON caches with a 60s in-memory TTL (zero external network latency).
"""

import datetime as dt
import json
import math
import os
import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

try:
    from backend import market_hours
except Exception:
    try:
        import market_hours
    except Exception:
        market_hours = None

BRG_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.dirname(BRG_DIR)
PROJECT_DIR = os.path.dirname(BACKEND_DIR)
DATA_DIR = os.path.join(BACKEND_DIR, "data")
PUBLIC_DIR = os.path.join(PROJECT_DIR, "public")

WYCKOFF_JSON = os.path.join(DATA_DIR, "wyckoff_screener.json")
MP_JSON = os.path.join(DATA_DIR, "market_profile_screener.json")
FP_JSON = os.path.join(DATA_DIR, "footprint_screener.json")
SQZ_JSON = os.path.join(PUBLIC_DIR, "squeeze_results.json")
INTRADAY_JSON = os.path.join(PUBLIC_DIR, "intraday_results.json")

_CONFLUENCE_CACHE: Dict[str, Any] = {"ts": 0.0, "data": {}}
_CONFLUENCE_TTL = 60.0


def _read_json_safe(path: str) -> Any:
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r") as f:
            txt = f.read().replace(": NaN", ": null").replace(": Infinity", ": null")
        return json.loads(txt)
    except Exception:
        return None


def _sf(val: Any, default: Optional[float] = None) -> Optional[float]:
    try:
        if val is None:
            return default
        f = float(val)
        return f if math.isfinite(f) else default
    except Exception:
        return default


def load_cross_engine_map(force: bool = False) -> Dict[str, Dict[str, Any]]:
    """
    Aggregates Wyckoff, Market Profile (AMT + Options Walls), Squeeze Radar,
    and Footprint Order-Flow caches by uppercase ticker symbol.
    """
    now_ts = time.time()
    if not force and _CONFLUENCE_CACHE["data"] and (now_ts - _CONFLUENCE_CACHE["ts"]) < _CONFLUENCE_TTL:
        return _CONFLUENCE_CACHE["data"]

    merged: Dict[str, Dict[str, Any]] = {}

    def _slot(sym: str) -> Dict[str, Any]:
        if sym not in merged:
            merged[sym] = {
                "wyckoff_phase": None,
                "wyckoff_letter": None,
                "wyckoff_setup": None,
                "wyckoff_score": None,
                "amt_va": None,
                "amt_playbook": None,
                "amt_score": None,
                "call_wall": None,
                "put_wall": None,
                "squeeze_dir": None,
                "squeeze_score": None,
                "fp_bias": None,
                "fp_scan": None,
                "fp_score": None,
                "badges": [],
                "confluence_count": 0,
            }
        return merged[sym]

    # 1. Wyckoff Screener
    wy = _read_json_safe(WYCKOFF_JSON) or {}
    for row in wy.get("stocks") or []:
        sym = str(row.get("ticker") or "").upper().strip()
        if not sym:
            continue
        s = _slot(sym)
        s["wyckoff_phase"] = row.get("wyckoff_phase")
        s["wyckoff_letter"] = row.get("phase_letter")
        s["wyckoff_setup"] = row.get("primary_setup")
        s["wyckoff_score"] = _sf(row.get("wyckoff_score"))

    # 2. Market Profile (AMT + Options GEX Walls)
    mp = _read_json_safe(MP_JSON) or {}
    for row in mp.get("stocks") or []:
        sym = str(row.get("ticker") or "").upper().strip()
        if not sym:
            continue
        s = _slot(sym)
        s["amt_va"] = row.get("va_migration_state")
        s["amt_playbook"] = row.get("playbook_label")
        s["amt_score"] = _sf(row.get("amt_score"))
        opt = row.get("options_data") or {}
        s["call_wall"] = _sf(opt.get("call_wall"))
        s["put_wall"] = _sf(opt.get("put_wall"))

    # 3. Squeeze Radar
    sq = _read_json_safe(SQZ_JSON) or {}
    sq_list = sq.get("all_squeezes") or sq.get("ttm_keltner_squeeze") or []
    for row in sq_list:
        sym = str(row.get("ticker") or "").upper().strip()
        if not sym:
            continue
        s = _slot(sym)
        s["squeeze_dir"] = str(row.get("direction") or "BULL").upper()
        s["squeeze_score"] = _sf(row.get("squeeze_score") or row.get("score"))

    # 4. Footprint Order-Flow
    fp = _read_json_safe(FP_JSON) or {}
    for row in fp.get("stocks") or []:
        sym = str(row.get("ticker") or "").upper().strip()
        if not sym:
            continue
        s = _slot(sym)
        s["fp_bias"] = row.get("bias")
        s["fp_scan"] = row.get("primary_scan_label")
        s["fp_score"] = _sf(row.get("of_score"))

    # Build concise UI badge chips & bullish/confluence count
    for sym, s in merged.items():
        badges: List[Dict[str, str]] = []
        bull_count = 0

        if s["wyckoff_letter"]:
            ltr = str(s["wyckoff_letter"]).upper()
            is_bull_w = ltr in ("C", "D", "E") and "SOW" not in str(s["wyckoff_phase"] or "").upper() and "UTAD" not in str(s["wyckoff_phase"] or "").upper()
            badges.append({
                "tag": f"WK:{ltr}",
                "tone": "bull" if is_bull_w else "bear",
                "title": f"{s['wyckoff_phase'] or ''} · {s['wyckoff_setup'] or ''} (Score {s['wyckoff_score'] or '-'})",
            })
            if is_bull_w:
                bull_count += 1

        if s["amt_va"]:
            va_u = str(s["amt_va"]).upper()
            is_bull_va = "HIGH" in va_u or "OVERLAP_H" in va_u
            short_va = "HiVA" if "HIGHER" in va_u else ("OvHi" if "OVERLAP_H" in va_u else ("LoVA" if "LOWER" in va_u else "Inside"))
            badges.append({
                "tag": f"AMT:{short_va}",
                "tone": "bull" if is_bull_va else ("bear" if "LOWER" in va_u else "neu"),
                "title": f"{s['amt_va']} · {s['amt_playbook'] or ''} (AMT {s['amt_score'] or '-'})",
            })
            if is_bull_va:
                bull_count += 1

        if s["squeeze_dir"]:
            is_bull_sq = "BEAR" not in s["squeeze_dir"] and "SHORT" not in s["squeeze_dir"]
            badges.append({
                "tag": f"SQZ:{'↑' if is_bull_sq else '↓'}",
                "tone": "bull" if is_bull_sq else "bear",
                "title": f"TTM/Gamma Squeeze ({s['squeeze_dir']})",
            })
            if is_bull_sq:
                bull_count += 1

        if s["fp_bias"]:
            fb = str(s["fp_bias"]).upper()
            is_bull_fp = fb == "BULLISH"
            badges.append({
                "tag": f"FP:{'Bull' if is_bull_fp else 'Bear' if fb == 'BEARISH' else 'Neu'}",
                "tone": "bull" if is_bull_fp else ("bear" if fb == "BEARISH" else "neu"),
                "title": f"Footprint {s['fp_bias']} · {s['fp_scan'] or ''} (OF {s['fp_score'] or '-'})",
            })
            if is_bull_fp:
                bull_count += 1

        if s["call_wall"]:
            badges.append({
                "tag": f"CW:${round(float(s['call_wall']), 1):g}",
                "tone": "wall",
                "title": f"Options Call Wall Resistance ${s['call_wall']}",
            })

        s["badges"] = badges[:5]
        s["confluence_count"] = bull_count

    _CONFLUENCE_CACHE["ts"] = now_ts
    _CONFLUENCE_CACHE["data"] = merged
    return merged


def compute_atr_extension_and_plan(
    close_s: pd.Series,
    high_s: Optional[pd.Series] = None,
    low_s: Optional[pd.Series] = None,
    ma20_val: Optional[float] = None,
    ma50_val: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Computes 14D ATR multiple above MA20 (Extension Risk Guard) and actionable Entry/Stop/T1/T2 plan.
    """
    cs = pd.Series(close_s).dropna().astype(float)
    if cs.empty:
        return {"atr14": None, "atr_ext_20": 0.0, "ext_guard": "HEALTHY", "trade_plan": {}}

    spot = float(cs.iloc[-1])
    if high_s is not None and low_s is not None:
        hs = pd.Series(high_s).reindex(cs.index).ffill().astype(float)
        ls = pd.Series(low_s).reindex(cs.index).ffill().astype(float)
        prev_c = cs.shift(1).fillna(cs)
        tr = pd.concat([(hs - ls).abs(), (hs - prev_c).abs(), (ls - prev_c).abs()], axis=1).max(axis=1)
        atr14 = float(tr.tail(14).mean())
    else:
        diffs = cs.diff().abs().dropna()
        atr14 = float(diffs.tail(14).mean()) * 1.25 if len(diffs) else spot * 0.02

    atr14 = max(spot * 0.005, atr14) if math.isfinite(atr14) else spot * 0.02
    v20 = float(ma20_val) if (ma20_val is not None and math.isfinite(float(ma20_val))) else float(cs.tail(20).mean())
    v50 = float(ma50_val) if (ma50_val is not None and math.isfinite(float(ma50_val))) else float(cs.tail(50).mean())

    atr_ext_20 = round((spot - v20) / max(0.01, atr14), 2)
    if atr_ext_20 <= 1.0:
        ext_guard = "TIGHT"
    elif atr_ext_20 <= 2.0:
        ext_guard = "HEALTHY"
    else:
        ext_guard = "EXTENDED"

    # Concrete risk-defined swing trade plan (Entry near Spot or pull to MA20 if extended, Stop under structure)
    entry = round(v20 + 0.5 * atr14, 2) if atr_ext_20 > 2.2 else round(spot, 2)
    raw_stop = max(v50 * 0.992, min(v20 - 0.5 * atr14, entry - 1.5 * atr14))
    stop = round(min(entry * 0.985, raw_stop), 2)
    risk = max(0.01, entry - stop)
    t1 = round(entry + 1.8 * risk, 2)
    t2 = round(entry + 3.2 * risk, 2)
    rr = round((t1 - entry) / risk, 1)

    return {
        "atr14": round(atr14, 2),
        "atr_ext_20": atr_ext_20,
        "ext_guard": ext_guard,
        "trade_plan": {
            "entry": entry,
            "stop": stop,
            "risk_pct": round((risk / max(0.01, entry)) * 100.0, 2),
            "target_1": t1,
            "target_2": t2,
            "rr_ratio": rr,
            "note": "Pullback to MA20" if atr_ext_20 > 2.2 else "Spot Breakout / Trail 10-20EMA",
        },
    }


def apply_live_intraday_overlay(
    close_df: pd.DataFrame,
    spy_close: Optional[pd.Series] = None,
) -> Tuple[pd.DataFrame, Optional[pd.Series], Dict[str, Any]]:
    """
    During live market sessions, overlays fresh prices from local Intraday Radar & Market Profile
    caches onto a copy of `close_df` so BRG reflects live tape without mutating historical Parquet.
    """
    meta = {"active": False, "updated_count": 0, "session": "OFF_HOURS", "timestamp": None}
    if close_df is None or close_df.empty:
        return close_df, spy_close, meta

    is_open = True
    sess_name = "LIVE"
    if market_hours is not None:
        try:
            sess_name = str(market_hours.get_market_session())
            is_open = bool(market_hours.is_23x5_session_open())
        except Exception:
            is_open = False

    if not is_open:
        meta["session"] = sess_name
        return close_df, spy_close, meta

    live_quotes: Dict[str, float] = {}
    latest_ts = None

    # Gather fresh prices from Intraday Radar & Market Profile JSON caches (zero network wait)
    intra = _read_json_safe(INTRADAY_JSON) or {}
    for row in intra.get("results") or []:
        sym = str(row.get("ticker") or "").upper().strip()
        px = _sf(row.get("current_price"))
        if sym and px and px > 0:
            live_quotes[sym] = px
    if intra.get("last_updated"):
        latest_ts = intra.get("last_updated")

    mp = _read_json_safe(MP_JSON) or {}
    for row in mp.get("stocks") or []:
        sym = str(row.get("ticker") or "").upper().strip()
        px = _sf(row.get("price"))
        if sym and px and px > 0 and row.get("is_live_price") and sym not in live_quotes:
            live_quotes[sym] = px
    if not latest_ts and mp.get("last_updated"):
        latest_ts = mp.get("last_updated")

    if len(live_quotes) < 10:
        meta["session"] = sess_name
        return close_df, spy_close, meta

    try:
        if market_hours is not None:
            today_et = market_hours.now_et().date()
        else:
            today_et = dt.date.today()
    except Exception:
        today_et = dt.date.today()

    today_ts = pd.Timestamp(today_et)
    last_bar_date = close_df.index[-1].date()

    # Only overlay when today matches or is ahead of last_bar_date
    if today_et < last_bar_date:
        meta["session"] = sess_name
        return close_df, spy_close, meta

    out_close = close_df.copy()
    if today_et > last_bar_date:
        # Append a new live session row copying prior closes then overlaying live tickers
        new_row = out_close.iloc[-1].copy()
        updated = 0
        for sym, px in live_quotes.items():
            if sym in new_row.index:
                new_row[sym] = px
                updated += 1
        if updated < 10:
            meta["session"] = sess_name
            return close_df, spy_close, meta
        out_close.loc[today_ts] = new_row
    else:
        updated = 0
        for sym, px in live_quotes.items():
            if sym in out_close.columns:
                out_close.iloc[-1, out_close.columns.get_loc(sym)] = px
                updated += 1

    out_spy = spy_close.copy() if spy_close is not None else None
    if out_spy is not None and "SPY" in live_quotes:
        if today_et > out_spy.index[-1].date():
            out_spy.loc[today_ts] = live_quotes["SPY"]
        else:
            out_spy.iloc[-1] = live_quotes["SPY"]

    meta = {
        "active": updated >= 10,
        "updated_count": int(updated),
        "session": sess_name,
        "timestamp": str(latest_ts or dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
    }
    return out_close, out_spy, meta
