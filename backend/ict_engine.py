#!/usr/bin/env python3
"""
Institutional ICT (Inner Circle Trader / Smart Money Concepts) Engine
=====================================================================
Empirically calibrated across 300 liquid US equities (85,942 historical bars):
  1. Market Structure (BOS / MSS with Displacement Body + ATR Gate)
  2. Dealing Range (Premium / 50% Equilibrium / Discount + 61.8%-70.5%-78.6% OTE)
  3. Institutional PD Arrays (BISI/SIBI FVGs + CE, Inverse FVGs, Order Blocks, Breaker Blocks, Unicorn)
  4. Liquidity Pools & Turtle Soup Sweeps (EQH/EQL Clusters, PDH/PDL, PWH/PWL, Buy/Sell-Side DOL)
  5. Power of Three (AMD: Weekly/Daily Open Judas Swing vs Distribution) & NY Killzone / Silver Bullet
  6. Backtest-Calibrated Scoring + Counter-HTF Short Veto + Bidirectional Bracket Engine
"""

import os
import sys
import math
import json
import time
import datetime as dt
from typing import Any, Dict, List, Optional, Tuple

import duckdb
import numpy as np
import pandas as pd
import pytz
from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(BASE_DIR)
DATA_DIR = os.path.join(BASE_DIR, "data")
PUBLIC_DIR = os.path.join(PROJECT_DIR, "public")
LAKEHOUSE_PATH = os.path.join(DATA_DIR, "daily_ohlcv.parquet")
OUT_DATA_JSON = os.path.join(DATA_DIR, "ict_screener.json")
OUT_PUBLIC_JSON = os.path.join(PUBLIC_DIR, "ict_screener.json")
BACKTEST_CAL_JSON = os.path.join(DATA_DIR, "ict_backtest_calibration.json")
PUBLIC_BACKTEST_JSON = os.path.join(PUBLIC_DIR, "ict_backtest_calibration.json")

load_dotenv(os.path.join(BASE_DIR, ".env"))

if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

try:
    import tradier_client
except Exception:
    tradier_client = None

try:
    import market_hours
except Exception:
    market_hours = None

try:
    from alpaca.data.historical import StockHistoricalDataClient
    from alpaca.data.requests import StockBarsRequest
    from alpaca.data.timeframe import TimeFrame, TimeFrameUnit
    from alpaca.data.enums import DataFeed
    _HAS_ALPACA = True
except Exception:
    StockHistoricalDataClient = None
    StockBarsRequest = None
    TimeFrame = None
    TimeFrameUnit = None
    DataFeed = None
    _HAS_ALPACA = False

ET_TZ = pytz.timezone("America/New_York")
SCHEMA_VERSION = "2.0"
CACHE_TTL_SECONDS = 15 * 60
MAX_UNIVERSE_STOCKS = 350

_ICT_MEMORY_CACHE: Dict[str, Any] = {"ts": 0.0, "payload": None}
_DETAIL_CACHE: Dict[Tuple[str, str], Tuple[float, Dict[str, Any]]] = {}
_DETAIL_TTL_SEC = 45.0

PLAYBOOK_META: Dict[str, Dict[str, str]] = {
    "ICT_2022_MODEL": {
        "label": "ICT 2022 Model (Sweep → MSS → PD Retrace)",
        "short": "2022 Model",
        "color": "#10b981",
    },
    "ICT_TURTLE_SOUP": {
        "label": "Turtle Soup (SSL/BSL Sweep Reclaim)",
        "short": "Turtle Soup",
        "color": "#38bdf8",
    },
    "ICT_IFVG_FLIP": {
        "label": "Inverse FVG Flip (IFVG Reclaim)",
        "short": "IFVG Flip",
        "color": "#f59e0b",
    },
    "ICT_UNICORN": {
        "label": "ICT Unicorn (Breaker + FVG Confluence)",
        "short": "Unicorn",
        "color": "#c084fc",
    },
    "ICT_OTE_DISCOUNT": {
        "label": "OTE 62–79% Fib + PD Array",
        "short": "OTE + PD",
        "color": "#22d3ee",
    },
    "ICT_SILVER_BULLET": {
        "label": "Silver Bullet (Disp FVG → External DOL)",
        "short": "Silver Bullet",
        "color": "#e879f9",
    },
    "ICT_MSS_WATCH": {
        "label": "MSS Structure / Active PD Watch",
        "short": "MSS Watch",
        "color": "#94a3b8",
    },
    "ICT_SMT_DIVERGENCE": {
        "label": "SMT Divergence (vs SPY/QQQ)",
        "short": "SMT Div",
        "color": "#a78bfa",
    },
}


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
        return 0.0 if (math.isnan(obj) or math.isinf(obj)) else round(obj, 4) if abs(obj) < 1 else obj
    if hasattr(obj, "item"):
        try:
            return _sanitize_json(obj.item())
        except Exception:
            return str(obj)
    if isinstance(obj, (dt.date, dt.datetime, pd.Timestamp)):
        return str(obj)
    return obj


def _atomic_write_json(path: str, payload: Dict[str, Any]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.tmp"
    with open(tmp, "w") as f:
        json.dump(_sanitize_json(payload), f, allow_nan=False)
    os.replace(tmp, path)


def get_killzone_context(now_et: Optional[dt.datetime] = None) -> Dict[str, Any]:
    """Returns current NY Killzone, Silver Bullet & 20-min Macro window status in US/Eastern."""
    now = now_et or dt.datetime.now(ET_TZ)
    if now.tzinfo is None:
        now = ET_TZ.localize(now)
    else:
        now = now.astimezone(ET_TZ)

    mins = now.hour * 60 + now.minute
    is_weekday = now.weekday() < 5
    session_label = "Closed / Weekend"
    active_window = "OFF_KILLZONE"
    is_sb = False
    sb_label = None

    macro_windows = [
        (530, 550, "NY Pre-Open Macro (08:50–09:10 ET)"),
        (590, 610, "NY AM Open Macro (09:50–10:10 ET)"),
        (650, 670, "AM Silver Bullet Macro (10:50–11:10 ET)"),
        (710, 730, "NY Lunch Macro (11:50–12:10 ET)"),
        (790, 820, "NY PM Open Macro (13:10–13:40 ET)"),
        (890, 910, "PM Silver Bullet Macro (14:50–15:10 ET)"),
        (915, 945, "MOC / Closing Macro (15:15–15:45 ET)"),
    ]
    is_macro = False
    active_macro_label = None

    if is_weekday:
        if 120 <= mins < 300:
            session_label = "London Killzone (02:00–05:00 ET)"
            active_window = "LONDON_KZ"
        elif 510 <= mins < 660:
            session_label = "NY AM Killzone (08:30–11:00 ET)"
            active_window = "NY_AM_KZ"
            if 600 <= mins <= 660:
                is_sb = True
                sb_label = "NY AM Silver Bullet (10:00–11:00 ET)"
        elif 660 <= mins < 720:
            session_label = "London Close / Late AM (11:00–12:00 ET)"
            active_window = "NY_LATE_AM"
        elif 720 <= mins < 810:
            session_label = "NY Lunch Liquidity Coil (12:00–13:30 ET)"
            active_window = "NY_LUNCH"
        elif 810 <= mins < 960:
            session_label = "NY PM Session / Silver Bullet (13:30–16:00 ET)"
            active_window = "NY_PM_KZ"
            if 840 <= mins <= 900:
                is_sb = True
                sb_label = "NY PM Silver Bullet (14:00–15:00 ET)"
        elif 960 <= mins < 1200:
            session_label = "After-Hours Balance (16:00–20:00 ET)"
            active_window = "AFTERHOURS"
        else:
            session_label = "Asian Range Build (20:00–02:00 ET)"
            active_window = "ASIAN_RANGE"

        for m_start, m_end, m_lbl in macro_windows:
            if m_start <= mins < m_end:
                is_macro = True
                active_macro_label = m_lbl
                break

    # Next key institutional window & countdown
    key_schedule = [
        (120, "London KZ"),
        (510, "NY AM KZ"),
        (600, "AM Silver Bullet"),
        (720, "NY Lunch"),
        (810, "NY PM KZ"),
        (840, "PM Silver Bullet"),
        (915, "MOC Macro"),
        (960, "After-Hours"),
        (1200, "Asian Range"),
    ]
    if is_weekday:
        next_label = "London KZ"
        mins_to_next = (1440 - mins) + 120
        for t_m, t_lbl in key_schedule:
            if t_m > mins:
                next_label = t_lbl
                mins_to_next = t_m - mins
                break
    else:
        # Weekend countdown to Monday 02:00 ET London KZ
        days_until_mon = (7 - now.weekday()) % 7
        if days_until_mon == 0:
            days_until_mon = 1
        next_label = "Mon London KZ"
        mins_to_next = days_until_mon * 1440 + 120 - mins
        if mins_to_next < 0:
            mins_to_next += 1440

    # 7-segment session timeline
    tl_active = "OFF_KILLZONE"
    if is_weekday:
        if mins >= 1200 or mins < 120:
            tl_active = "ASIAN_RANGE"
        elif 120 <= mins < 300:
            tl_active = "LONDON_KZ"
        elif 510 <= mins < 600:
            tl_active = "NY_AM_KZ"
        elif 600 <= mins < 660:
            tl_active = "NY_AM_SB"
        elif 660 <= mins < 810:
            tl_active = "NY_LUNCH"
        elif 810 <= mins < 960:
            tl_active = "NY_PM_SB"
        elif 960 <= mins < 1200:
            tl_active = "AFTERHOURS"

    timeline = [
        {"id": "ASIAN_RANGE", "short": "Asian", "range": "20–02", "active": tl_active == "ASIAN_RANGE"},
        {"id": "LONDON_KZ", "short": "London", "range": "02–05", "active": tl_active == "LONDON_KZ"},
        {"id": "NY_AM_KZ", "short": "NY AM", "range": "08:30–10", "active": tl_active == "NY_AM_KZ"},
        {"id": "NY_AM_SB", "short": "AM SB", "range": "10–11", "active": tl_active == "NY_AM_SB"},
        {"id": "NY_LUNCH", "short": "Lunch", "range": "11–13:30", "active": tl_active == "NY_LUNCH"},
        {"id": "NY_PM_SB", "short": "PM SB", "range": "13:30–16", "active": tl_active == "NY_PM_SB"},
        {"id": "AFTERHOURS", "short": "AH", "range": "16–20", "active": tl_active == "AFTERHOURS"},
    ]

    return {
        "session_label": session_label,
        "active_window": active_window,
        "is_silver_bullet_window": bool(is_sb),
        "silver_bullet_label": sb_label,
        "is_macro_window": bool(is_macro),
        "active_macro_label": active_macro_label,
        "next_window_label": next_label,
        "minutes_to_next": int(max(0, mins_to_next)),
        "et_hhmm": now.strftime("%H:%M ET"),
        "et_minutes": int(mins),
        "et_time": now.strftime("%Y-%m-%d %H:%M ET"),
        "timeline": timeline,
    }


def _bar_is_silver_bullet_window(ts_val: Any, timeframe: str) -> Optional[str]:
    if timeframe not in ("5m", "15m", "1H"):
        return None
    try:
        ts = pd.Timestamp(ts_val)
        if ts.tzinfo is not None:
            ts = ts.tz_convert(ET_TZ)
        mins = ts.hour * 60 + ts.minute
        if 600 <= mins < 660:
            return "NY_AM_SB"
        if 840 <= mins < 900:
            return "NY_PM_SB"
    except Exception:
        pass
    return None


def _load_backtest_benchmark() -> Dict[str, Any]:
    for path in (BACKTEST_CAL_JSON, PUBLIC_BACKTEST_JSON):
        if os.path.exists(path):
            try:
                with open(path, "r") as f:
                    d = json.load(f)
                if isinstance(d, dict) and d.get("playbooks"):
                    return d
            except Exception:
                pass
    return {
        "universe_size": 300,
        "total_bars": 85942,
        "playbooks": {
            "ICT_2022_MODEL": {
                "long_n": 709,
                "long_wr_5d": 54.2,
                "long_pf_5d": 1.35,
                "long_avg_5d": 0.74,
                "long_exp_2r": 0.153,
                "short_wr_5d": 52.6,
                "short_pf_5d": 1.06,
                "note": "Sweep -> MSS -> PD Retrace + Reaction Close boosts 2.2R expectancy ~5.6x vs unconfirmed",
            },
            "ICT_TURTLE_SOUP": {
                "long_n": 605,
                "long_wr_5d": 57.4,
                "long_pf_5d": 1.31,
                "short_wr_5d": 56.8,
                "short_pf_5d": 1.23,
                "note": "SSL/BSL sweep + reclaim close in Discount (Long) or HTF-Bearish Premium (Short)",
            },
            "ICT_IFVG_FLIP": {
                "long_n": 907,
                "long_wr_2r": 43.6,
                "long_exp_2r": 0.111,
                "note": "Decisive opposing FVG inversion with >=1.15x RVol + reaction close",
            },
        },
        "veto_findings": {
            "COUNTER_HTF_SHORT_VETO": "Shorting BSL/Unicorns against bullish HTF >50SMA yielded PF 0.82–0.93 — blocked/penalized.",
            "NO_REACTION_CLOSE": "Confirmed reaction close required at FVG/OB to avoid falling-knife stops.",
        },
    }


def _compute_htf_alignment(
    df: pd.DataFrame,
    daily_df: Optional[pd.DataFrame],
    weekly_df: Optional[pd.DataFrame],
    setup_dir: str,
) -> Dict[str, Any]:
    ref_d = daily_df if (daily_df is not None and len(daily_df) >= 20) else df
    c_d = ref_d["Close"].astype(float)
    last_d = float(c_d.iloc[-1])
    sma20 = float(c_d.rolling(20, min_periods=5).mean().iloc[-1])
    sma50 = float(c_d.rolling(50, min_periods=10).mean().iloc[-1])

    if last_d > sma50 and sma20 >= sma50 * 0.99:
        daily_bias = "BULLISH"
    elif last_d < sma50 and sma20 <= sma50 * 1.01:
        daily_bias = "BEARISH"
    else:
        daily_bias = "NEUTRAL"

    if weekly_df is not None and len(weekly_df) >= 10:
        w_c = weekly_df["Close"].astype(float)
        w_last = float(w_c.iloc[-1])
        w_sma10 = float(w_c.rolling(10, min_periods=4).mean().iloc[-1])
        w_prev_hi = float(weekly_df["High"].iloc[-2]) if len(weekly_df) >= 2 else w_last
        w_prev_lo = float(weekly_df["Low"].iloc[-2]) if len(weekly_df) >= 2 else w_last
        weekly_open = float(weekly_df["Open"].iloc[-1])
        if w_last > w_sma10 and w_last >= w_prev_lo:
            weekly_bias = "BULLISH"
        elif w_last < w_sma10 and w_last <= w_prev_hi:
            weekly_bias = "BEARISH"
        else:
            weekly_bias = "NEUTRAL"
    else:
        weekly_bias = daily_bias
        weekly_open = float(ref_d["Open"].iloc[-min(5, len(ref_d))])
        w_prev_hi = float(ref_d["High"].iloc[max(0, len(ref_d) - 10):max(1, len(ref_d) - 5)].max()) if len(ref_d) >= 7 else float(ref_d["High"].max())
        w_prev_lo = float(ref_d["Low"].iloc[max(0, len(ref_d) - 10):max(1, len(ref_d) - 5)].min()) if len(ref_d) >= 7 else float(ref_d["Low"].min())

    bull_aligned = (daily_bias == "BULLISH" and weekly_bias != "BEARISH") or (daily_bias == "NEUTRAL" and weekly_bias == "BULLISH")
    bear_aligned = (daily_bias == "BEARISH" and weekly_bias != "BULLISH") or (daily_bias == "NEUTRAL" and weekly_bias == "BEARISH")
    aligned = (setup_dir == "LONG" and bull_aligned) or (setup_dir == "SHORT" and bear_aligned)

    return {
        "weekly_bias": weekly_bias,
        "daily_bias": daily_bias,
        "sma20": round(sma20, 2),
        "sma50": round(sma50, 2),
        "weekly_open": round(weekly_open, 2),
        "prev_week_high": round(w_prev_hi, 2),
        "prev_week_low": round(w_prev_lo, 2),
        "aligned_with_setup": bool(aligned),
    }


def _find_liquidity_clusters(
    swings: List[Tuple[int, float, str]],
    tol_pct: float = 0.0048,
    is_high: bool = True,
) -> List[Dict[str, Any]]:
    """Groups equal highs (EQH / BSL) or equal lows (EQL / SSL) within tol_pct."""
    pools: List[Dict[str, Any]] = []
    used = set()
    tail_sw = swings[-14:]
    for idx_a, (bar_i, px_a, dt_a) in enumerate(tail_sw):
        if bar_i in used:
            continue
        matches = [(bar_i, px_a, dt_a)]
        for idx_b in range(idx_a + 1, len(tail_sw)):
            bar_j, px_b, dt_b = tail_sw[idx_b]
            if abs(px_b - px_a) / max(0.01, px_a) <= tol_pct:
                matches.append((bar_j, px_b, dt_b))
        if len(matches) >= 2:
            for m in matches:
                used.add(m[0])
            level = max(m[1] for m in matches) if is_high else min(m[1] for m in matches)
            pools.append({
                "pool_type": "EQH" if is_high else "EQL",
                "side": "BSL" if is_high else "SSL",
                "label": f"{'EQH (BSL)' if is_high else 'EQL (SSL)'} x{len(matches)}",
                "price": round(float(level), 2),
                "touches": len(matches),
                "start_idx": int(matches[0][0]),
                "start_date": matches[0][2],
                "end_idx": int(matches[-1][0]),
                "end_date": matches[-1][2],
                "swept": False,
            })
    return pools


def _compute_opening_gaps(
    daily_df: Optional[pd.DataFrame],
    close_p: float,
) -> Dict[str, Optional[Dict[str, Any]]]:
    """Detects ICT NWOG (New Week Opening Gap) and NDOG (New Day Opening Gap) from daily bars."""
    out: Dict[str, Optional[Dict[str, Any]]] = {"nwog": None, "ndog": None}
    if daily_df is None or len(daily_df) < 3:
        return out

    try:
        d = daily_df.copy()
        if "Date" in d.columns:
            dt_idx = pd.to_datetime(d["Date"], errors="coerce")
        else:
            dt_idx = pd.to_datetime(d.index, errors="coerce")
        d = d.assign(_dt=dt_idx).dropna(subset=["_dt"]).sort_values("_dt").reset_index(drop=True)
        if len(d) < 3:
            return out

        opens = pd.to_numeric(d["Open"], errors="coerce").to_numpy(dtype=float)
        highs = pd.to_numeric(d["High"], errors="coerce").to_numpy(dtype=float)
        lows = pd.to_numeric(d["Low"], errors="coerce").to_numpy(dtype=float)
        closes = pd.to_numeric(d["Close"], errors="coerce").to_numpy(dtype=float)
        dts = d["_dt"].tolist()
        m = len(closes)

        # NDOG: prior day close -> latest day open
        prev_c = float(closes[-2])
        cur_o = float(opens[-1])
        if prev_c > 0 and cur_o > 0:
            gap_pct = ((cur_o - prev_c) / prev_c) * 100.0
            if abs(gap_pct) >= 0.18:
                g_lo = min(prev_c, cur_o)
                g_hi = max(prev_c, cur_o)
                ce = (g_lo + g_hi) / 2.0
                if cur_o > prev_c:
                    status = "FILLED" if lows[-1] <= prev_c else ("PARTIAL" if lows[-1] < cur_o else "UNFILLED")
                    side = "BULL"
                else:
                    status = "FILLED" if highs[-1] >= prev_c else ("PARTIAL" if highs[-1] > cur_o else "UNFILLED")
                    side = "BEAR"
                out["ndog"] = {
                    "kind": "NDOG",
                    "label": "NDOG (Day Gap)",
                    "side": side,
                    "low": round(g_lo, 2),
                    "high": round(g_hi, 2),
                    "ce_50": round(ce, 2),
                    "gap_pct": round(gap_pct, 2),
                    "status": status,
                    "date": str(dts[-1].date()),
                    "dist_pct": round(((ce - close_p) / max(0.01, close_p)) * 100.0, 2),
                }

        # NWOG: prior week close -> first trading day open of latest ISO week
        iso_weeks = [(ts.isocalendar()[0], ts.isocalendar()[1]) for ts in dts]
        latest_wk = iso_weeks[-1]
        w_start = m - 1
        while w_start > 0 and iso_weeks[w_start - 1] == latest_wk:
            w_start -= 1
        if w_start >= 1:
            p_wk_c = float(closes[w_start - 1])
            wk_o = float(opens[w_start])
            if p_wk_c > 0 and wk_o > 0:
                gap_pct = ((wk_o - p_wk_c) / p_wk_c) * 100.0
                if abs(gap_pct) >= 0.20:
                    g_lo = min(p_wk_c, wk_o)
                    g_hi = max(p_wk_c, wk_o)
                    ce = (g_lo + g_hi) / 2.0
                    sub_lo = float(np.min(lows[w_start:]))
                    sub_hi = float(np.max(highs[w_start:]))
                    if wk_o > p_wk_c:
                        status = "FILLED" if sub_lo <= p_wk_c else ("PARTIAL" if sub_lo < wk_o else "UNFILLED")
                        side = "BULL"
                    else:
                        status = "FILLED" if sub_hi >= p_wk_c else ("PARTIAL" if sub_hi > wk_o else "UNFILLED")
                        side = "BEAR"
                    out["nwog"] = {
                        "kind": "NWOG",
                        "label": "NWOG (Wk Gap)",
                        "side": side,
                        "low": round(g_lo, 2),
                        "high": round(g_hi, 2),
                        "ce_50": round(ce, 2),
                        "gap_pct": round(gap_pct, 2),
                        "status": status,
                        "date": str(dts[w_start].date()),
                        "dist_pct": round(((ce - close_p) / max(0.01, close_p)) * 100.0, 2),
                    }
    except Exception:
        pass
    return out


def _compute_smt_divergence(
    stock_df: Optional[pd.DataFrame],
    bench_dfs: Optional[Dict[str, pd.DataFrame]],
    ticker: str,
) -> Dict[str, Any]:
    """Detects ICT Smart Money Technique (SMT) divergence vs SPY / QQQ over trailing 20 daily bars."""
    none_res: Dict[str, Any] = {
        "type": "NONE",
        "benchmark": None,
        "label": "No SMT Div",
        "detail": "Aligned with SPY/QQQ swing highs & lows",
    }
    if ticker.upper() in ("SPY", "QQQ") or stock_df is None or not bench_dfs:
        return none_res

    try:
        sdf = stock_df.copy()
        s_dt = pd.to_datetime(sdf["Date"] if "Date" in sdf.columns else sdf.index, errors="coerce")
        sdf = sdf.assign(_d=s_dt.dt.normalize()).dropna(subset=["_d"]).drop_duplicates("_d", keep="last").sort_values("_d")
        if len(sdf) < 20:
            return none_res

        for b_sym in ("SPY", "QQQ"):
            bdf = bench_dfs.get(b_sym)
            if bdf is None or len(bdf) < 20:
                continue
            b_work = bdf.copy()
            b_dt = pd.to_datetime(b_work["Date"] if "Date" in b_work.columns else b_work.index, errors="coerce")
            b_work = b_work.assign(_d=b_dt.dt.normalize()).dropna(subset=["_d"]).drop_duplicates("_d", keep="last").sort_values("_d")
            merged = pd.merge(
                sdf[["_d", "High", "Low", "Close"]],
                b_work[["_d", "High", "Low", "Close"]],
                on="_d",
                suffixes=("_s", "_b"),
            ).tail(20).reset_index(drop=True)
            if len(merged) < 15:
                continue

            prior = merged.iloc[:-6]
            recent = merged.iloc[-6:]
            stk_p_lo = float(prior["Low_s"].min())
            stk_r_lo = float(recent["Low_s"].min())
            ben_p_lo = float(prior["Low_b"].min())
            ben_r_lo = float(recent["Low_b"].min())
            stk_last_c = float(recent["Close_s"].iloc[-1])

            stk_p_hi = float(prior["High_s"].max())
            stk_r_hi = float(recent["High_s"].max())
            ben_p_hi = float(prior["High_b"].max())
            ben_r_hi = float(recent["High_b"].max())

            # Bullish SMT: Benchmark LL vs Stock HL, OR Stock sweeps LL while Benchmark holds HL & stock reclaims
            if ben_r_lo < ben_p_lo * 0.998 and stk_r_lo > stk_p_lo * 1.002:
                return {
                    "type": "BULL_SMT",
                    "benchmark": b_sym,
                    "label": f"Bullish SMT vs {b_sym}",
                    "detail": f"{b_sym} made LL (${ben_r_lo:.2f} < ${ben_p_lo:.2f}) while {ticker} held HL (${stk_r_lo:.2f} > ${stk_p_lo:.2f})",
                }
            if stk_r_lo < stk_p_lo * 0.998 and ben_r_lo > ben_p_lo * 1.002 and stk_last_c >= stk_p_lo:
                return {
                    "type": "BULL_SMT",
                    "benchmark": b_sym,
                    "label": f"Bullish SMT Reclaim vs {b_sym}",
                    "detail": f"{ticker} swept SSL (${stk_r_lo:.2f}) & reclaimed while {b_sym} held HL (${ben_r_lo:.2f})",
                }

            # Bearish SMT: Benchmark HH vs Stock LH
            if ben_r_hi > ben_p_hi * 1.002 and stk_r_hi < stk_p_hi * 0.998:
                return {
                    "type": "BEAR_SMT",
                    "benchmark": b_sym,
                    "label": f"Bearish SMT vs {b_sym}",
                    "detail": f"{b_sym} made HH (${ben_r_hi:.2f} > ${ben_p_hi:.2f}) while {ticker} made LH (${stk_r_hi:.2f} < ${stk_p_hi:.2f})",
                }
    except Exception:
        pass
    return none_res


def _load_bench_dfs(lookback_days: int = 80) -> Dict[str, pd.DataFrame]:
    """Loads SPY & QQQ daily bars once from lakehouse for SMT Divergence comparison."""
    out: Dict[str, pd.DataFrame] = {}
    if not os.path.exists(LAKEHOUSE_PATH):
        return out
    try:
        con = duckdb.connect()
        df_b = con.execute(
            f"""
            SELECT Ticker, Date, High, Low, Close
            FROM '{LAKEHOUSE_PATH}'
            WHERE Ticker IN ('SPY', 'QQQ')
              AND Date >= (SELECT MAX(Date) - INTERVAL {int(lookback_days)} DAY FROM '{LAKEHOUSE_PATH}')
            ORDER BY Ticker, Date ASC
            """
        ).df()
        con.close()
        for sym in ("SPY", "QQQ"):
            sub = df_b[df_b["Ticker"] == sym]
            if not sub.empty:
                out[sym] = sub.reset_index(drop=True)
    except Exception:
        pass
    return out


def analyze_ict_structure(
    df: pd.DataFrame,
    ticker: str,
    timeframe: str = "1D",
    weekly_df: Optional[pd.DataFrame] = None,
    daily_df: Optional[pd.DataFrame] = None,
    live_quote: Optional[Dict[str, Any]] = None,
    candle_limit: int = 120,
    bench_dfs: Optional[Dict[str, pd.DataFrame]] = None,
) -> Optional[Dict[str, Any]]:
    """
    Computes complete ICT Institutional Market Structure, Liquidity Pools/Sweeps,
    PD Arrays (FVGs, IFVGs, Order Blocks, Breaker Blocks, Unicorn), Dealing Range + OTE,
    AMD Power-of-Three, Trade Plan, Checklist & Card Sparkline.
    """
    if df is None or len(df) < 35:
        return None

    work = df.copy()
    if "Date" in work.columns:
        date_series = work["Date"].astype(str).tolist()
    else:
        date_series = [str(idx) for idx in work.index]

    O = pd.to_numeric(work["Open"], errors="coerce").to_numpy(dtype=float)
    H = pd.to_numeric(work["High"], errors="coerce").to_numpy(dtype=float)
    L = pd.to_numeric(work["Low"], errors="coerce").to_numpy(dtype=float)
    C = pd.to_numeric(work["Close"], errors="coerce").to_numpy(dtype=float)
    V = pd.to_numeric(work["Volume"], errors="coerce").fillna(0.0).to_numpy(dtype=float)

    n_full = len(C)
    if n_full < 35 or np.isnan(C[-1]):
        return None

    # Slice to trailing max window (up to 160 bars for PD array detection, returning candle_limit=120 for chart)
    base_len = min(n_full, max(candle_limit + 30, 150))
    s_off = n_full - base_len
    O = O[s_off:]
    H = H[s_off:]
    L = L[s_off:]
    C = C[s_off:]
    V = V[s_off:]
    dates = date_series[s_off:]
    n = len(C)

    # Apply live quote overlay on final bar
    prev_close = float(C[-2]) if n >= 2 else float(C[-1])
    is_live = False
    live_time = None
    if live_quote and _sf(live_quote.get("price"), 0.0) > 0:
        lp = _sf(live_quote.get("price"))
        C[-1] = lp
        H[-1] = max(float(H[-1]), lp, _sf(live_quote.get("high"), lp))
        L[-1] = min(float(L[-1]), lp, _sf(live_quote.get("low"), lp))
        q_pc = _sf(live_quote.get("prev_close"), 0.0)
        if q_pc > 0 and timeframe in ("1D", "5m", "15m", "1H", "4H"):
            prev_close = q_pc
        if live_quote.get("volume") and _sf(live_quote.get("volume"), 0.0) > V[-1] and timeframe == "1D":
            V[-1] = _sf(live_quote.get("volume"))
        is_live = True
        live_time = live_quote.get("time")

    close_p = float(C[-1])
    open_p = float(O[-1])
    high_p = float(H[-1])
    low_p = float(L[-1])
    pct_chg = ((close_p - prev_close) / max(0.01, prev_close)) * 100.0
    spread = max(1e-6, high_p - low_p)
    clv = max(0.0, min(1.0, (close_p - low_p) / spread))

    # Indicators (ATR14, AvgVol20)
    prev_c_arr = np.roll(C, 1)
    prev_c_arr[0] = C[0]
    tr = np.maximum(H - L, np.maximum(np.abs(H - prev_c_arr), np.abs(L - prev_c_arr)))
    atr14_arr = pd.Series(tr).rolling(14, min_periods=5).mean().bfill().to_numpy(dtype=float)
    atr14 = max(close_p * 0.004, float(atr14_arr[-1]))
    avgv20_arr = pd.Series(V).rolling(20, min_periods=5).mean().bfill().to_numpy(dtype=float)
    rvol = float(V[-1]) / max(1.0, float(avgv20_arr[-1]))
    avg_vol_50 = float(pd.Series(work["Volume"].astype(float)).rolling(50, min_periods=10).mean().iloc[-1])
    dollar_vol_m = (close_p * avg_vol_50) / 1e6

    # Chart offset: indices in `candles` (last candle_limit bars of `work[s_off:]`)
    vis_start = max(0, n - candle_limit)

    def _to_vis_idx(idx_local: int) -> int:
        return int(idx_local - vis_start)

    # ── 1. Swing Fractals & Market Structure (BOS / MSS) ────────────────────
    lr = 3 if timeframe in ("1D", "1W") else 2
    swing_highs: List[Tuple[int, float, str]] = []
    swing_lows: List[Tuple[int, float, str]] = []
    for j in range(lr, n - lr):
        if H[j] == np.max(H[j - lr : j + lr + 1]) and H[j] > H[j - 1] and H[j] >= H[j + 1]:
            swing_highs.append((j, float(H[j]), dates[j]))
        if L[j] == np.min(L[j - lr : j + lr + 1]) and L[j] < L[j - 1] and L[j] <= L[j + 1]:
            swing_lows.append((j, float(L[j]), dates[j]))

    # Causal BOS / MSS tracking across visible window
    structure_events: List[Dict[str, Any]] = []
    trend_dir = "BULL" if C[min(n - 1, 20)] >= C[0] else "BEAR"
    sh_ptr = 0
    sl_ptr = 0
    active_sh = None
    active_sl = None
    broken_sh_indices = set()
    broken_sl_indices = set()
    last_bull_mss_i = -999
    last_bear_mss_i = -999
    last_bull_bos_i = -999
    last_bear_bos_i = -999

    for i in range(lr + 2, n):
        while sh_ptr < len(swing_highs) and swing_highs[sh_ptr][0] <= i - lr:
            active_sh = swing_highs[sh_ptr]
            sh_ptr += 1
        while sl_ptr < len(swing_lows) and swing_lows[sl_ptr][0] <= i - lr:
            active_sl = swing_lows[sl_ptr]
            sl_ptr += 1

        body_i = abs(C[i] - O[i])
        rng_i = max(1e-6, H[i] - L[i])
        body_ratio = body_i / rng_i
        atr_mult = body_i / max(1e-6, atr14_arr[i])
        rvol_i = float(V[i]) / max(1.0, float(avgv20_arr[i]))
        has_disp = bool(body_ratio >= 0.48 and atr_mult >= 0.65)

        if active_sh is not None and active_sh[0] not in broken_sh_indices:
            sh_idx, sh_px, sh_dt = active_sh
            if C[i] > sh_px and C[i - 1] <= sh_px:
                broken_sh_indices.add(sh_idx)
                is_mss = (trend_dir == "BEAR")
                ev_type = "MSS_BULL" if is_mss else "BOS_BULL"
                trend_dir = "BULL"
                if is_mss:
                    last_bull_mss_i = i
                else:
                    last_bull_bos_i = i
                if _to_vis_idx(i) >= 0:
                    structure_events.append({
                        "type": ev_type,
                        "direction": "BULL",
                        "idx": _to_vis_idx(i),
                        "date": dates[i],
                        "pivot_idx": max(0, _to_vis_idx(sh_idx)),
                        "pivot_date": sh_dt,
                        "price": round(sh_px, 2),
                        "has_displacement": has_disp,
                        "atr_mult": round(atr_mult, 2),
                        "body_ratio": round(body_ratio, 2),
                        "rvol": round(rvol_i, 2),
                    })

        if active_sl is not None and active_sl[0] not in broken_sl_indices:
            sl_idx, sl_px, sl_dt = active_sl
            if C[i] < sl_px and C[i - 1] >= sl_px:
                broken_sl_indices.add(sl_idx)
                is_mss = (trend_dir == "BULL")
                ev_type = "MSS_BEAR" if is_mss else "BOS_BEAR"
                trend_dir = "BEAR"
                if is_mss:
                    last_bear_mss_i = i
                else:
                    last_bear_bos_i = i
                if _to_vis_idx(i) >= 0:
                    structure_events.append({
                        "type": ev_type,
                        "direction": "BEAR",
                        "idx": _to_vis_idx(i),
                        "date": dates[i],
                        "pivot_idx": max(0, _to_vis_idx(sl_idx)),
                        "pivot_date": sl_dt,
                        "price": round(sl_px, 2),
                        "has_displacement": has_disp,
                        "atr_mult": round(atr_mult, 2),
                        "body_ratio": round(body_ratio, 2),
                        "rvol": round(rvol_i, 2),
                    })

    latest_struct = structure_events[-1] if structure_events else None

    # ── 2. Dealing Range, Equilibrium 50% & OTE (61.8% - 70.5% - 78.6%) ─────
    dr_look = min(n, 35 if timeframe in ("1D", "1W") else 45)
    dr_slice_start = n - dr_look
    dr_hi_rel = int(np.argmax(H[dr_slice_start:]))
    dr_lo_rel = int(np.argmin(L[dr_slice_start:]))
    dr_hi = float(H[dr_slice_start + dr_hi_rel])
    dr_lo = float(L[dr_slice_start + dr_lo_rel])
    dr_rng = max(1e-6, dr_hi - dr_lo)
    eq_50 = (dr_hi + dr_lo) / 2.0
    pos_pct = max(0.0, min(100.0, ((close_p - dr_lo) / dr_rng) * 100.0))

    if pos_pct <= 46.0:
        pd_zone = "DISCOUNT"
    elif pos_pct >= 54.0:
        pd_zone = "PREMIUM"
    else:
        pd_zone = "EQUILIBRIUM"

    bull_ote_high = round(dr_hi - 0.618 * dr_rng, 2)
    bull_ote_mid = round(dr_hi - 0.705 * dr_rng, 2)
    bull_ote_low = round(dr_hi - 0.786 * dr_rng, 2)
    bear_ote_low = round(dr_lo + 0.618 * dr_rng, 2)
    bear_ote_mid = round(dr_lo + 0.705 * dr_rng, 2)
    bear_ote_high = round(dr_lo + 0.786 * dr_rng, 2)

    in_bull_ote = bool(bull_ote_low - 0.25 * atr14 <= close_p <= bull_ote_high + 0.25 * atr14)
    in_bear_ote = bool(bear_ote_low - 0.25 * atr14 <= close_p <= bear_ote_high + 0.25 * atr14)

    dealing_range = {
        "range_high": round(dr_hi, 2),
        "range_low": round(dr_lo, 2),
        "equilibrium_50": round(eq_50, 2),
        "zone": pd_zone,
        "position_pct": round(pos_pct, 1),
        "in_discount": bool(close_p <= eq_50),
        "in_premium": bool(close_p >= eq_50),
        "bull_ote_low": bull_ote_low,
        "bull_ote_mid": bull_ote_mid,
        "bull_ote_high": bull_ote_high,
        "bear_ote_low": bear_ote_low,
        "bear_ote_mid": bear_ote_mid,
        "bear_ote_high": bear_ote_high,
        "in_bull_ote": in_bull_ote,
        "in_bear_ote": in_bear_ote,
        "lookback_bars": dr_look,
    }

    # ── 3. PD Arrays: FVGs (BISI/SIBI), IFVGs, Order Blocks & Breakers ──────
    fvgs_raw: List[Dict[str, Any]] = []
    ifvgs_raw: List[Dict[str, Any]] = []
    obs_raw: List[Dict[str, Any]] = []
    breakers_raw: List[Dict[str, Any]] = []

    scan_start = max(2, n - 90)
    for i in range(scan_start, n):
        atr_i = max(close_p * 0.003, float(atr14_arr[i]))
        body_mid = abs(C[i - 1] - O[i - 1])
        rng_mid = max(1e-6, H[i - 1] - L[i - 1])
        disp_mid = bool((body_mid >= 0.48 * rng_mid) and (body_mid >= 0.65 * max(1e-6, atr14_arr[i - 1])))
        rvol_mid = float(V[i - 1]) / max(1.0, float(avgv20_arr[i - 1]))
        sb_tag = _bar_is_silver_bullet_window(dates[i - 1], timeframe)

        # Bullish FVG (BISI)
        if L[i] > H[i - 2] and (L[i] - H[i - 2]) >= 0.14 * atr_i:
            gap_lo = float(H[i - 2])
            gap_hi = float(L[i])
            ce_px = (gap_lo + gap_hi) / 2.0
            fvgs_raw.append({
                "type": "BULL_FVG",
                "side": "BULL",
                "label": "BISI Bull FVG",
                "created_i": i,
                "created_idx": max(0, _to_vis_idx(i)),
                "start_idx": max(0, _to_vis_idx(i - 2)),
                "origin_date": dates[i - 2],
                "start_date": dates[i - 2],
                "end_idx": _to_vis_idx(n - 1),
                "low": round(gap_lo, 2),
                "high": round(gap_hi, 2),
                "ce_50": round(ce_px, 2),
                "has_displacement": disp_mid,
                "rvol": round(rvol_mid, 2),
                "silver_bullet": sb_tag,
                "status": "FRESH",
                "inverted": False,
            })
            # Associated Bullish Order Block (last bearish candle in i-4..i-1)
            for k in range(i - 1, max(0, i - 5), -1):
                if C[k] < O[k]:
                    ob_lo = float(L[k])
                    ob_hi = float(max(O[k], C[k]))
                    obs_raw.append({
                        "type": "BULL_OB",
                        "side": "BULL",
                        "label": "Bull Order Block",
                        "created_i": k,
                        "start_idx": max(0, _to_vis_idx(k)),
                        "start_date": dates[k],
                        "low": round(ob_lo, 2),
                        "high": round(ob_hi, 2),
                        "mt_50": round((ob_lo + ob_hi) / 2.0, 2),
                        "has_displacement": disp_mid,
                        "status": "FRESH",
                        "broken": False,
                        "is_unicorn": False,
                    })
                    break

        # Bearish FVG (SIBI)
        if H[i] < L[i - 2] and (L[i - 2] - H[i]) >= 0.14 * atr_i:
            gap_lo = float(H[i])
            gap_hi = float(L[i - 2])
            ce_px = (gap_lo + gap_hi) / 2.0
            fvgs_raw.append({
                "type": "BEAR_FVG",
                "side": "BEAR",
                "label": "SIBI Bear FVG",
                "created_i": i,
                "created_idx": max(0, _to_vis_idx(i)),
                "start_idx": max(0, _to_vis_idx(i - 2)),
                "origin_date": dates[i - 2],
                "start_date": dates[i - 2],
                "end_idx": _to_vis_idx(n - 1),
                "low": round(gap_lo, 2),
                "high": round(gap_hi, 2),
                "ce_50": round(ce_px, 2),
                "has_displacement": disp_mid,
                "rvol": round(rvol_mid, 2),
                "silver_bullet": sb_tag,
                "status": "FRESH",
                "inverted": False,
            })
            # Associated Bearish Order Block (last bullish candle in i-4..i-1)
            for k in range(i - 1, max(0, i - 5), -1):
                if C[k] > O[k]:
                    ob_lo = float(min(O[k], C[k]))
                    ob_hi = float(H[k])
                    obs_raw.append({
                        "type": "BEAR_OB",
                        "side": "BEAR",
                        "label": "Bear Order Block",
                        "created_i": k,
                        "start_idx": max(0, _to_vis_idx(k)),
                        "start_date": dates[k],
                        "low": round(ob_lo, 2),
                        "high": round(ob_hi, 2),
                        "mt_50": round((ob_lo + ob_hi) / 2.0, 2),
                        "has_displacement": disp_mid,
                        "status": "FRESH",
                        "broken": False,
                        "is_unicorn": False,
                    })
                    break

    # Track lifecycle mitigation / IFVG inversion causally (with post-flip invalidation check)
    for f in fvgs_raw:
        c_i = f["created_i"]
        touched_ce = False
        for j in range(c_i + 1, n):
            if f["side"] == "BULL":
                if C[j] < f["low"]:
                    f["status"] = "MITIGATED"
                    f["inverted"] = True
                    f["end_idx"] = _to_vis_idx(j)
                    # Becomes Bearish IFVG only if NOT subsequently invalidated by a close above f["high"]
                    if (n - 1 - j) <= 18 and C[n - 1] <= f["high"]:
                        invalidated = False
                        retested = False
                        for k in range(j + 1, n):
                            if C[k] > f["high"]:
                                invalidated = True
                                break
                            if H[k] >= f["low"]:
                                retested = True
                        if not invalidated:
                            if j >= n - 2:
                                inv_st = "FRESH_FLIP"
                            elif H[n - 1] >= f["low"] and C[n - 1] <= f["high"]:
                                inv_st = "RETESTING"
                            elif retested:
                                inv_st = "TESTED"
                            else:
                                inv_st = "ACTIVE"
                            flip_v = max(0, _to_vis_idx(j))
                            ifvgs_raw.append({
                                "type": "BEAR_IFVG",
                                "side": "BEAR",
                                "label": "Bearish IFVG Flip",
                                "flip_i": j,
                                "flip_idx": flip_v,
                                "origin_start_idx": f["start_idx"],
                                "origin_created_idx": f["created_idx"],
                                "origin_date": f["start_date"],
                                "flip_date": dates[j],
                                "start_idx": flip_v,
                                "start_date": dates[j],
                                "low": f["low"],
                                "high": f["high"],
                                "ce_50": f["ce_50"],
                                "rvol_flip": round(float(V[j]) / max(1.0, float(avgv20_arr[j])), 2),
                                "status": inv_st,
                            })
                    break
                elif L[j] <= f["high"] and L[j] >= f["low"] - 0.15 * atr14:
                    touched_ce = True
                    if j == n - 1:
                        f["status"] = "TAPPING"
                elif L[j] < f["low"] and C[j] >= f["low"]:
                    touched_ce = True
                    if j == n - 1:
                        f["status"] = "CE_HELD"
        if f["side"] == "BULL" and not f["inverted"] and f["status"] == "FRESH" and touched_ce:
            f["status"] = "CE_HELD" if C[-1] >= f["ce_50"] else "TESTED"

    # Separate second pass for Bearish FVG -> Bullish IFVG (with post-flip invalidation check)
    for f in fvgs_raw:
        if f["side"] != "BEAR":
            continue
        c_i = f["created_i"]
        touched_ce = False
        for j in range(c_i + 1, n):
            if C[j] > f["high"]:
                f["status"] = "MITIGATED"
                f["inverted"] = True
                f["end_idx"] = _to_vis_idx(j)
                if (n - 1 - j) <= 18 and C[n - 1] >= f["low"]:
                    invalidated = False
                    retested = False
                    for k in range(j + 1, n):
                        if C[k] < f["low"]:
                            invalidated = True
                            break
                        if L[k] <= f["high"]:
                            retested = True
                    if not invalidated:
                        if j >= n - 2:
                            inv_st = "FRESH_FLIP"
                        elif L[n - 1] <= f["high"] and C[n - 1] >= f["low"]:
                            inv_st = "RETESTING"
                        elif retested:
                            inv_st = "TESTED"
                        else:
                            inv_st = "ACTIVE"
                        flip_v = max(0, _to_vis_idx(j))
                        ifvgs_raw.append({
                            "type": "BULL_IFVG",
                            "side": "BULL",
                            "label": "Bullish IFVG Flip",
                            "flip_i": j,
                            "flip_idx": flip_v,
                            "origin_start_idx": f["start_idx"],
                            "origin_created_idx": f["created_idx"],
                            "origin_date": f["start_date"],
                            "flip_date": dates[j],
                            "start_idx": flip_v,
                            "start_date": dates[j],
                            "low": f["low"],
                            "high": f["high"],
                            "ce_50": f["ce_50"],
                            "rvol_flip": round(float(V[j]) / max(1.0, float(avgv20_arr[j])), 2),
                            "status": inv_st,
                        })
                break
            elif H[j] >= f["low"]:
                touched_ce = True
                if j == n - 1:
                    f["status"] = "TAPPING"
        if not f["inverted"] and f["status"] == "FRESH" and touched_ce:
            f["status"] = "CE_HELD" if C[-1] <= f["ce_50"] else "TESTED"

    active_fvgs = [f for f in fvgs_raw if not f["inverted"] and f["start_idx"] >= 0]
    active_fvgs.sort(key=lambda x: x["created_i"], reverse=True)
    active_fvgs = active_fvgs[:12]

    seen_ifvg = set()
    active_ifvgs = []
    for f in sorted((x for x in ifvgs_raw if x["start_idx"] >= 0), key=lambda x: x["flip_i"], reverse=True):
        ikey = (f["side"], f["low"], f["high"])
        if ikey in seen_ifvg:
            continue
        seen_ifvg.add(ikey)
        active_ifvgs.append(f)
        if len(active_ifvgs) >= 6:
            break

    # Order Blocks -> Breakers & Unicorn Confluence (with post-flip invalidation check)
    for ob in obs_raw:
        c_i = ob["created_i"]
        touched = False
        for j in range(c_i + 2, n):
            if ob["side"] == "BULL":
                if C[j] < ob["low"]:
                    ob["status"] = "MITIGATED"
                    ob["broken"] = True
                    if (n - 1 - j) <= 25 and C[-1] <= ob["high"]:
                        invalidated = False
                        retested = False
                        for k in range(j + 1, n):
                            if C[k] > ob["high"]:
                                invalidated = True
                                break
                            if H[k] >= ob["low"]:
                                retested = True
                        if not invalidated:
                            st_b = (
                                "RETESTING"
                                if (H[n - 1] >= ob["low"] and C[n - 1] <= ob["high"])
                                else ("TESTED" if retested else "ACTIVE")
                            )
                            flip_v = max(0, _to_vis_idx(j))
                            breakers_raw.append({
                                "type": "BEAR_BREAKER",
                                "side": "BEAR",
                                "label": "Bear Breaker Block",
                                "flip_i": j,
                                "flip_idx": flip_v,
                                "origin_start_idx": ob["start_idx"],
                                "origin_date": ob["start_date"],
                                "flip_date": dates[j],
                                "start_idx": flip_v,
                                "start_date": dates[j],
                                "low": ob["low"],
                                "high": ob["high"],
                                "mt_50": ob["mt_50"],
                                "status": st_b,
                                "is_unicorn": False,
                            })
                    break
                elif L[j] <= ob["high"] and C[j] >= ob["low"]:
                    touched = True
                    if j == n - 1:
                        ob["status"] = "TAPPING"
            else:
                if C[j] > ob["high"]:
                    ob["status"] = "MITIGATED"
                    ob["broken"] = True
                    if (n - 1 - j) <= 25 and C[-1] >= ob["low"]:
                        invalidated = False
                        retested = False
                        for k in range(j + 1, n):
                            if C[k] < ob["low"]:
                                invalidated = True
                                break
                            if L[k] <= ob["high"]:
                                retested = True
                        if not invalidated:
                            st_b = (
                                "RETESTING"
                                if (L[n - 1] <= ob["high"] and C[n - 1] >= ob["low"])
                                else ("TESTED" if retested else "ACTIVE")
                            )
                            flip_v = max(0, _to_vis_idx(j))
                            breakers_raw.append({
                                "type": "BULL_BREAKER",
                                "side": "BULL",
                                "label": "Bull Breaker Block",
                                "flip_i": j,
                                "flip_idx": flip_v,
                                "origin_start_idx": ob["start_idx"],
                                "origin_date": ob["start_date"],
                                "flip_date": dates[j],
                                "start_idx": flip_v,
                                "start_date": dates[j],
                                "low": ob["low"],
                                "high": ob["high"],
                                "mt_50": ob["mt_50"],
                                "status": st_b,
                                "is_unicorn": False,
                            })
                    break
                elif H[j] >= ob["low"] and C[j] <= ob["high"]:
                    touched = True
                    if j == n - 1:
                        ob["status"] = "TAPPING"
        if not ob["broken"] and ob["status"] == "FRESH" and touched:
            ob["status"] = "MT_HELD"

    # Authentic ICT Unicorn check: Breaker strictly overlapping active same-direction FVG from the same leg (<=8 bars)
    for brk in breakers_raw:
        brk_h = max(1e-6, brk["high"] - brk["low"])
        best_match = None
        for f in active_fvgs:
            if f["side"] != brk["side"]:
                continue
            time_gap = abs(f["created_i"] - brk["flip_i"])
            if time_gap > 8:
                continue
            ov_lo = max(brk["low"], f["low"])
            ov_hi = min(brk["high"], f["high"])
            ov_h = ov_hi - ov_lo
            fvg_h = max(1e-6, f["high"] - f["low"])
            min_h = min(brk_h, fvg_h)
            if ov_h > 0.0 and (ov_h >= 0.05 * atr14 or ov_h >= 0.15 * min_h):
                score_key = (time_gap, -ov_h)
                if best_match is None or score_key < best_match[0]:
                    best_match = (score_key, f, ov_lo, ov_hi)
        if best_match is not None:
            _, f, ov_lo, ov_hi = best_match
            brk["is_unicorn"] = True
            brk["label"] = f"{'Bull' if brk['side'] == 'BULL' else 'Bear'} Unicorn (Brk∩FVG)"
            brk["unicorn_low"] = round(ov_lo, 2)
            brk["unicorn_high"] = round(ov_hi, 2)
            brk["unicorn_ce"] = round((ov_lo + ov_hi) / 2.0, 2)
            brk["unicorn_fvg_low"] = f["low"]
            brk["unicorn_fvg_high"] = f["high"]
            brk["unicorn_fvg_start_idx"] = f["start_idx"]
            brk["unicorn_fvg_created_i"] = f["created_i"]

    seen_obs = set()
    active_obs = []
    for o in sorted((x for x in obs_raw if not x["broken"] and x["start_idx"] >= 0), key=lambda x: x["created_i"], reverse=True):
        key_ci = ("ci", o["side"], o["created_i"])
        key_box = ("box", o["side"], o["low"], o["high"])
        if key_ci in seen_obs or key_box in seen_obs:
            continue
        seen_obs.add(key_ci)
        seen_obs.add(key_box)
        active_obs.append(o)
        if len(active_obs) >= 8:
            break

    seen_brk = set()
    active_breakers = []
    for b in sorted(
        (x for x in breakers_raw if x["start_idx"] >= 0),
        key=lambda x: (1 if x["is_unicorn"] else 0, x["flip_i"]),
        reverse=True,
    ):
        key_box = (b["side"], b["low"], b["high"])
        if key_box in seen_brk:
            continue
        seen_brk.add(key_box)
        active_breakers.append(b)
        if len(active_breakers) >= 6:
            break

    # ── 4. Liquidity Pools, Sweeps (Turtle Soup) & Draw on Liquidity ────────
    liq_pools: List[Dict[str, Any]] = []
    eqh_pools = _find_liquidity_clusters(swing_highs, tol_pct=0.0048, is_high=True)
    eql_pools = _find_liquidity_clusters(swing_lows, tol_pct=0.0048, is_high=False)
    liq_pools.extend(eqh_pools)
    liq_pools.extend(eql_pools)

    # PDH / PDL & PWH / PWL
    if n >= 2:
        pdh = round(float(H[-2]), 2)
        pdl = round(float(L[-2]), 2)
        liq_pools.append({
            "pool_type": "PDH" if timeframe == "1D" else "PREV_BAR_HI",
            "side": "BSL",
            "label": "PDH (BSL)" if timeframe == "1D" else "Prev High (BSL)",
            "price": pdh,
            "touches": 1,
            "start_idx": max(0, _to_vis_idx(n - 2)),
            "start_date": dates[n - 2],
            "swept": False,
        })
        liq_pools.append({
            "pool_type": "PDL" if timeframe == "1D" else "PREV_BAR_LO",
            "side": "SSL",
            "label": "PDL (SSL)" if timeframe == "1D" else "Prev Low (SSL)",
            "price": pdl,
            "touches": 1,
            "start_idx": max(0, _to_vis_idx(n - 2)),
            "start_date": dates[n - 2],
            "swept": False,
        })

    # External Swing High / Low liquidity pools
    for sw_i, sw_px, sw_dt in swing_highs[-5:]:
        if _to_vis_idx(sw_i) >= 0 and all(abs(sw_px - p["price"]) / max(0.01, sw_px) > 0.003 for p in liq_pools if p["side"] == "BSL"):
            liq_pools.append({
                "pool_type": "SWING_BSL",
                "side": "BSL",
                "label": f"Swing High BSL",
                "price": round(sw_px, 2),
                "touches": 1,
                "start_idx": _to_vis_idx(sw_i),
                "start_date": sw_dt,
                "swept": False,
            })
    for sw_i, sw_px, sw_dt in swing_lows[-5:]:
        if _to_vis_idx(sw_i) >= 0 and all(abs(sw_px - p["price"]) / max(0.01, sw_px) > 0.003 for p in liq_pools if p["side"] == "SSL"):
            liq_pools.append({
                "pool_type": "SWING_SSL",
                "side": "SSL",
                "label": f"Swing Low SSL",
                "price": round(sw_px, 2),
                "touches": 1,
                "start_idx": _to_vis_idx(sw_i),
                "start_date": sw_dt,
                "swept": False,
            })

    # Detect Turtle Soup Liquidity Sweeps over last 8 bars
    sweeps: List[Dict[str, Any]] = []
    sweep_look_start = max(lr + 2, n - 8)
    for idx_k in range(sweep_look_start, n):
        clv_k = (C[idx_k] - L[idx_k]) / max(1e-6, H[idx_k] - L[idx_k])
        # Check SSL sweeps (low pierces below prior swing/EQL low and closes back above)
        for sw_i, sw_px, sw_dt in swing_lows:
            if sw_i >= idx_k - 1 or (idx_k - sw_i) > 45:
                continue
            if L[idx_k] < sw_px * 0.999 and C[idx_k] > sw_px:
                sweeps.append({
                    "type": "SSL_SWEEP",
                    "side": "BULL",
                    "label": f"SSL Sweep @ ${sw_px:.2f}",
                    "idx": max(0, _to_vis_idx(idx_k)),
                    "bars_ago": int((n - 1) - idx_k),
                    "date": dates[idx_k],
                    "swept_level": round(sw_px, 2),
                    "wick_extreme": round(float(L[idx_k]), 2),
                    "close_price": round(float(C[idx_k]), 2),
                    "clv": round(clv_k, 2),
                    "strong_reclaim": bool(clv_k >= 0.55 and C[idx_k] >= O[idx_k]),
                })
                break
        # Check BSL sweeps (high pierces above prior swing/EQH high and closes back below)
        for sw_i, sw_px, sw_dt in swing_highs:
            if sw_i >= idx_k - 1 or (idx_k - sw_i) > 45:
                continue
            if H[idx_k] > sw_px * 1.001 and C[idx_k] < sw_px:
                sweeps.append({
                    "type": "BSL_SWEEP",
                    "side": "BEAR",
                    "label": f"BSL Sweep @ ${sw_px:.2f}",
                    "idx": max(0, _to_vis_idx(idx_k)),
                    "bars_ago": int((n - 1) - idx_k),
                    "date": dates[idx_k],
                    "swept_level": round(sw_px, 2),
                    "wick_extreme": round(float(H[idx_k]), 2),
                    "close_price": round(float(C[idx_k]), 2),
                    "clv": round(clv_k, 2),
                    "strong_reclaim": bool(clv_k <= 0.45 and C[idx_k] <= O[idx_k]),
                })
                break

    recent_bull_sweeps = [sw for sw in sweeps if sw["side"] == "BULL"]
    recent_bear_sweeps = [sw for sw in sweeps if sw["side"] == "BEAR"]
    latest_bull_sweep = recent_bull_sweeps[-1] if recent_bull_sweeps else None
    latest_bear_sweep = recent_bear_sweeps[-1] if recent_bear_sweeps else None

    # Mark swept pools, merge clustered same-side liquidity pools, and cap to 10 closest to spot
    for p in liq_pools:
        expected_sw_side = "BULL" if p["side"] == "SSL" else "BEAR"
        if any(
            sw["side"] == expected_sw_side
            and abs(p["price"] - sw["swept_level"]) / max(0.01, p["price"]) <= 0.004
            for sw in sweeps
        ):
            p["swept"] = True

    def _pool_priority(p: Dict[str, Any]) -> Tuple[int, int, int]:
        pt = p.get("pool_type", "")
        rank = 3 if pt in ("EQH", "EQL") else (2 if pt in ("PDH", "PDL", "PREV_BAR_HI", "PREV_BAR_LO") else 1)
        return (rank, int(p.get("touches", 1)), int(p.get("start_idx", 0)))

    merged_pools: List[Dict[str, Any]] = []
    for p in sorted(liq_pools, key=_pool_priority, reverse=True):
        tol = max(p["price"] * 0.008, atr14 * 0.35)
        if any(mp["side"] == p["side"] and abs(mp["price"] - p["price"]) <= tol for mp in merged_pools):
            continue
        merged_pools.append(p)

    bsl_pools = sorted(
        [p for p in merged_pools if p["side"] == "BSL"],
        key=lambda x: abs(x["price"] - close_p),
    )[:5]
    ssl_pools = sorted(
        [p for p in merged_pools if p["side"] == "SSL"],
        key=lambda x: abs(x["price"] - close_p),
    )[:5]
    liq_pools = bsl_pools + ssl_pools

    # ── 5. Signal Conditions & Playbook Selection ───────────────────────────
    bars_since_bull_mss = (n - 1) - max(last_bull_mss_i, last_bull_bos_i)
    bars_since_bear_mss = (n - 1) - max(last_bear_mss_i, last_bear_bos_i)

    # Active tapping/nearby PD arrays (strictly actionable engagement windows)
    tap_bull_fvgs = [f for f in active_fvgs if f["side"] == "BULL" and (f["status"] == "TAPPING" or (low_p <= f["high"] + 0.35 * atr14 and close_p >= f["low"] - 0.35 * atr14))]
    tap_bear_fvgs = [f for f in active_fvgs if f["side"] == "BEAR" and (f["status"] == "TAPPING" or (high_p >= f["low"] - 0.35 * atr14 and close_p <= f["high"] + 0.35 * atr14))]
    tap_bull_obs = [o for o in active_obs if o["side"] == "BULL" and (o["status"] == "TAPPING" or (low_p <= o["high"] + 0.30 * atr14 and close_p >= o["low"] - 0.30 * atr14))]
    tap_bear_obs = [o for o in active_obs if o["side"] == "BEAR" and (o["status"] == "TAPPING" or (high_p >= o["low"] - 0.30 * atr14 and close_p <= o["high"] + 0.30 * atr14))]
    bull_unicorns = [
        b for b in active_breakers
        if b["side"] == "BULL" and b["is_unicorn"] and (
            b["flip_i"] >= n - 5
            or (b.get("unicorn_low", b["low"]) - 1.25 * atr14 <= close_p <= b.get("unicorn_high", b["high"]) + 1.25 * atr14)
        )
    ]
    bear_unicorns = [
        b for b in active_breakers
        if b["side"] == "BEAR" and b["is_unicorn"] and (
            b["flip_i"] >= n - 5
            or (b.get("unicorn_low", b["low"]) - 1.25 * atr14 <= close_p <= b.get("unicorn_high", b["high"]) + 1.25 * atr14)
        )
    ]
    fresh_bull_ifvgs = [
        f for f in active_ifvgs
        if f["side"] == "BULL" and (
            f["flip_i"] >= n - 4
            or (f["status"] in ("FRESH_FLIP", "RETESTING") and f["low"] - 0.85 * atr14 <= close_p <= f["high"] + 0.85 * atr14)
        )
    ]
    fresh_bear_ifvgs = [
        f for f in active_ifvgs
        if f["side"] == "BEAR" and (
            f["flip_i"] >= n - 4
            or (f["status"] in ("FRESH_FLIP", "RETESTING") and f["low"] - 0.85 * atr14 <= close_p <= f["high"] + 0.85 * atr14)
        )
    ]

    sb_bull_fvgs = [f for f in tap_bull_fvgs if f.get("silver_bullet") or (f.get("has_displacement") and f.get("rvol", 1.0) >= 1.2)]
    sb_bear_fvgs = [f for f in tap_bear_fvgs if f.get("silver_bullet") or (f.get("has_displacement") and f.get("rvol", 1.0) >= 1.2)]

    # NWOG/NDOG Opening Gaps & SMT Divergence vs SPY/QQQ
    ref_daily_for_macro = daily_df if (daily_df is not None and len(daily_df) >= 20) else work
    opening_gaps = _compute_opening_gaps(ref_daily_for_macro, close_p)
    smt_divergence = _compute_smt_divergence(ref_daily_for_macro, bench_dfs, ticker)

    has_2022_bull = bool(
        latest_bull_sweep is not None
        and 0 <= bars_since_bull_mss <= 12
        and (tap_bull_fvgs or tap_bull_obs)
    )
    has_2022_bear = bool(
        latest_bear_sweep is not None
        and 0 <= bars_since_bear_mss <= 12
        and (tap_bear_fvgs or tap_bear_obs)
    )

    green_react = bool(close_p >= open_p and clv >= 0.48)
    red_react = bool(close_p <= open_p and clv <= 0.52)

    htf_probe = _compute_htf_alignment(work, daily_df, weekly_df, "LONG")
    daily_bias = htf_probe["daily_bias"]

    # Score Bullish vs Bearish evidence so we pick authentic direction (with HTF weighting)
    bull_ev = (
        (30 if has_2022_bull else 0)
        + (20 if bull_unicorns else 0)
        + (18 if fresh_bull_ifvgs else 0)
        + (18 if (latest_bull_sweep and latest_bull_sweep["bars_ago"] <= 3) else 0)
        + (14 if tap_bull_fvgs else 0)
        + (10 if tap_bull_obs else 0)
        + (10 if in_bull_ote else 0)
        + (12 if 0 <= bars_since_bull_mss <= 8 else 0)
        + (8 if green_react else 0)
        + (10 if daily_bias == "BULLISH" else (-6 if daily_bias == "BEARISH" else 0))
    )
    bear_ev = (
        (30 if has_2022_bear else 0)
        + (20 if bear_unicorns else 0)
        + (18 if fresh_bear_ifvgs else 0)
        + (18 if (latest_bear_sweep and latest_bear_sweep["bars_ago"] <= 3) else 0)
        + (14 if tap_bear_fvgs else 0)
        + (10 if tap_bear_obs else 0)
        + (10 if in_bear_ote else 0)
        + (12 if 0 <= bars_since_bear_mss <= 8 else 0)
        + (8 if red_react else 0)
        + (10 if daily_bias == "BEARISH" else (-10 if daily_bias == "BULLISH" else 0))
    )

    direction = "SHORT" if bear_ev > bull_ev else "LONG"
    htf_alignment = _compute_htf_alignment(work, daily_df, weekly_df, direction)

    # All matching playbook tags for filtering
    all_playbooks: List[str] = []
    if direction == "LONG":
        if has_2022_bull:
            all_playbooks.append("ICT_2022_MODEL")
        if latest_bull_sweep and latest_bull_sweep["bars_ago"] <= 4:
            all_playbooks.append("ICT_TURTLE_SOUP")
        if fresh_bull_ifvgs:
            all_playbooks.append("ICT_IFVG_FLIP")
        if bull_unicorns:
            all_playbooks.append("ICT_UNICORN")
        if in_bull_ote and (tap_bull_fvgs or tap_bull_obs):
            all_playbooks.append("ICT_OTE_DISCOUNT")
        if sb_bull_fvgs:
            all_playbooks.append("ICT_SILVER_BULLET")
        if smt_divergence.get("type") == "BULL_SMT":
            all_playbooks.append("ICT_SMT_DIVERGENCE")
    else:
        if has_2022_bear:
            all_playbooks.append("ICT_2022_MODEL")
        if latest_bear_sweep and latest_bear_sweep["bars_ago"] <= 4:
            all_playbooks.append("ICT_TURTLE_SOUP")
        if fresh_bear_ifvgs:
            all_playbooks.append("ICT_IFVG_FLIP")
        if bear_unicorns:
            all_playbooks.append("ICT_UNICORN")
        if in_bear_ote and (tap_bear_fvgs or tap_bear_obs):
            all_playbooks.append("ICT_OTE_DISCOUNT")
        if sb_bear_fvgs:
            all_playbooks.append("ICT_SILVER_BULLET")
        if smt_divergence.get("type") == "BEAR_SMT":
            all_playbooks.append("ICT_SMT_DIVERGENCE")

    if not all_playbooks:
        all_playbooks.append("ICT_MSS_WATCH")

    # Primary playbook selection (prioritizing highest backtest edge)
    primary_key = all_playbooks[0]
    for pref in ("ICT_2022_MODEL", "ICT_UNICORN", "ICT_IFVG_FLIP", "ICT_TURTLE_SOUP", "ICT_SILVER_BULLET", "ICT_SMT_DIVERGENCE", "ICT_OTE_DISCOUNT", "ICT_MSS_WATCH"):
        if pref in all_playbooks:
            primary_key = pref
            break

    has_smt_aligned = bool("ICT_SMT_DIVERGENCE" in all_playbooks)
    has_unicorn_aligned = bool("ICT_UNICORN" in all_playbooks)
    has_ifvg_aligned = bool("ICT_IFVG_FLIP" in all_playbooks)

    pb_info = PLAYBOOK_META.get(primary_key, PLAYBOOK_META["ICT_MSS_WATCH"])

    # ── 6. Power of Three (AMD) & Live Killzone ─────────────────────────────
    daily_open = round(open_p, 2)
    weekly_open = htf_alignment["weekly_open"]
    killzone = get_killzone_context()
    if close_p <= eq_50 and (latest_bull_sweep is not None and latest_bull_sweep["bars_ago"] <= 4):
        amd_phase = "JUDAS_DISCOUNT_SWEEP"
        amd_label = "AMD Manipulation (SSL Judas Sweep → Expanding)"
    elif close_p < weekly_open and direction == "LONG":
        amd_phase = "ACCUMULATION_MANIPULATION"
        amd_label = "AMD Manipulation Below Weekly Open (Smart Money Accum)"
    elif close_p > weekly_open and direction == "LONG":
        amd_phase = "DISTRIBUTION_EXPANSION"
        amd_label = "AMD Expansion Phase Above Weekly Open"
    elif close_p >= weekly_open and direction == "SHORT":
        amd_phase = "PREMIUM_DISTRIBUTION"
        amd_label = "AMD Premium Manipulation / Distribution Above Wk Open"
    else:
        amd_phase = "MARKDOWN_EXPANSION"
        amd_label = "AMD Bearish Expansion Below Weekly Open"

    amd_power_of_3 = {
        "phase": amd_phase,
        "label": amd_label,
        "daily_open": daily_open,
        "weekly_open": weekly_open,
        "vs_weekly_open_pct": round(((close_p - weekly_open) / max(0.01, weekly_open)) * 100.0, 2),
        "vs_daily_open_pct": round(((close_p - daily_open) / max(0.01, daily_open)) * 100.0, 2),
    }

    # ── 7. Draw on Liquidity (DOL) & Strict Bidirectional Brackets ─────────
    if direction == "LONG":
        bsl_cands = sorted(
            [p for p in liq_pools if p["side"] == "BSL" and p["price"] >= close_p * 1.008],
            key=lambda x: x["price"],
        )
        active_pd = (tap_bull_fvgs[0] if tap_bull_fvgs else (bull_unicorns[0] if bull_unicorns else (tap_bull_obs[0] if tap_bull_obs else None)))
        raw_lo = active_pd["low"] if active_pd else close_p * 0.99
        raw_hi = active_pd["high"] if active_pd else close_p * 1.004
        entry_lo = round(max(close_p * 0.96, min(close_p * 0.996, raw_lo)), 2)
        entry_hi = round(min(close_p * 1.02, max(entry_lo, close_p * 1.004, raw_hi)), 2)

        anchor_low = min(
            low_p,
            raw_lo,
            latest_bull_sweep["wick_extreme"] if latest_bull_sweep else low_p,
        )
        stop_raw = min(anchor_low * 0.994, close_p - 1.35 * atr14)
        stop_p = round(min(entry_lo * 0.992, max(entry_lo * 0.90, stop_raw)), 2)
        risk = max(0.05, close_p - stop_p)

        t1_min = round(max(entry_hi * 1.012, close_p + risk * 1.85), 2)
        t1_max_realistic = round(max(t1_min * 1.01, close_p + risk * 4.2), 2)
        dol_t1 = next(
            (b for b in bsl_cands if t1_min <= b["price"] <= t1_max_realistic),
            None,
        )
        if dol_t1 is None:
            dol_t1 = next(
                (b for b in bsl_cands if max(entry_hi * 1.012, close_p + risk * 1.4) <= b["price"] <= t1_max_realistic),
                None,
            )
        t1_p = round(max(t1_min, dol_t1["price"]) if dol_t1 else t1_min, 2)

        dol_t2 = next((b for b in bsl_cands if b["price"] > t1_p * 1.015), None)
        t2_min = round(max(t1_p * 1.025, close_p + risk * 3.1), 2)
        t2_p = round(max(t2_min, dol_t2["price"]) if dol_t2 else t2_min, 2)
        rr = round((t1_p - close_p) / risk, 2)
        primary_dol = dol_t1 if dol_t1 else {"label": f"Measured {rr}R BSL", "price": t1_p}
    else:
        ssl_cands = sorted(
            [p for p in liq_pools if p["side"] == "SSL" and p["price"] <= close_p * 0.992],
            key=lambda x: x["price"],
            reverse=True,
        )
        active_pd = (tap_bear_fvgs[0] if tap_bear_fvgs else (bear_unicorns[0] if bear_unicorns else (tap_bear_obs[0] if tap_bear_obs else None)))
        raw_lo = active_pd["low"] if active_pd else close_p * 0.996
        raw_hi = active_pd["high"] if active_pd else close_p * 1.01
        entry_hi = round(min(close_p * 1.04, max(close_p * 1.004, raw_hi)), 2)
        entry_lo = round(max(close_p * 0.98, min(entry_hi, close_p * 0.996, raw_lo)), 2)

        anchor_high = max(
            high_p,
            raw_hi,
            latest_bear_sweep["wick_extreme"] if latest_bear_sweep else high_p,
        )
        stop_raw = max(anchor_high * 1.006, close_p + 1.35 * atr14)
        stop_p = round(max(entry_hi * 1.008, min(entry_hi * 1.10, stop_raw)), 2)
        risk = max(0.05, stop_p - close_p)

        t1_max = round(max(0.25, min(entry_lo * 0.988, close_p - risk * 1.85)), 2)
        t1_min_realistic = round(max(0.20, close_p - risk * 4.2), 2)
        dol_t1 = next(
            (b for b in ssl_cands if t1_min_realistic <= b["price"] <= t1_max),
            None,
        )
        if dol_t1 is None:
            dol_t1 = next(
                (b for b in ssl_cands if t1_min_realistic <= b["price"] <= min(entry_lo * 0.988, close_p - risk * 1.4)),
                None,
            )
        t1_p = round(max(0.20, min(t1_max, dol_t1["price"]) if dol_t1 else t1_max), 2)

        dol_t2 = next((b for b in ssl_cands if b["price"] < t1_p * 0.985), None)
        t2_max = round(max(0.10, min(t1_p * 0.975, close_p - risk * 3.1)), 2)
        t2_p = round(max(0.05, min(t2_max, dol_t2["price"]) if dol_t2 else t2_max), 2)
        rr = round((close_p - t1_p) / risk, 2)
        primary_dol = dol_t1 if dol_t1 else {"label": f"Measured {rr}R SSL", "price": t1_p}

    dol_dist_pct = round(((t1_p - close_p) / max(0.01, close_p)) * 100.0, 2)
    draw_on_liquidity = {
        "target_label": primary_dol.get("label", "External DOL"),
        "target_price": round(float(t1_p), 2),
        "runner_label": dol_t2.get("label", "External 3R Pool") if dol_t2 else "External 3.1R Pool",
        "runner_price": t2_p,
        "dist_pct": dol_dist_pct,
        "side": "BSL" if direction == "LONG" else "SSL",
    }

    # ── 8. Backtest-Weighted Scoring (0–100) + Empirical Vetoes ─────────────
    # Pillar A: Liquidity Sweep & Dealing Zone (0-28)
    liq_pts = 8
    has_dir_sweep = bool(latest_bull_sweep if direction == "LONG" else latest_bear_sweep)
    if has_dir_sweep:
        sw_use = latest_bull_sweep if direction == "LONG" else latest_bear_sweep
        liq_pts += 14 if sw_use["strong_reclaim"] else 9
    if (direction == "LONG" and dealing_range["in_discount"]) or (direction == "SHORT" and dealing_range["in_premium"]):
        liq_pts += 6
    liq_pts = min(28, liq_pts)

    # Pillar B: Market Structure Shift & HTF Alignment (0-24)
    struct_pts = 6
    if (direction == "LONG" and bars_since_bull_mss <= 8) or (direction == "SHORT" and bars_since_bear_mss <= 8):
        struct_pts += 10
    if htf_alignment["aligned_with_setup"]:
        struct_pts += 8
    struct_pts = min(24, struct_pts)

    # Pillar C: PD Array Confluence & Reaction Close (0-26)
    pd_pts = 6
    if (direction == "LONG" and (has_2022_bull or bull_unicorns)) or (direction == "SHORT" and (has_2022_bear or bear_unicorns)):
        pd_pts += 12
    elif (direction == "LONG" and (fresh_bull_ifvgs or tap_bull_fvgs or tap_bull_obs)) or (
        direction == "SHORT" and (fresh_bear_ifvgs or tap_bear_fvgs or tap_bear_obs)
    ):
        pd_pts += 9
    has_react = green_react if direction == "LONG" else red_react
    if has_react:
        pd_pts += 8
    pd_pts = min(26, pd_pts)

    # Pillar D: DOL Distance & R:R Quality (0-22) + SMT Confluence Bonus (+5)
    dol_pts = 10
    if rr >= 2.5:
        dol_pts = 22
    elif rr >= 1.85:
        dol_pts = 18
    elif rr >= 1.5:
        dol_pts = 14
    smt_bonus = 5 if has_smt_aligned else 0

    vetoes: List[str] = []
    penalty = 0
    # Mandatory Backtest Veto #1: Counter-HTF Short Trap (PF 0.82-0.93 when shorting against >50SMA)
    if direction == "SHORT" and htf_alignment["daily_bias"] == "BULLISH":
        vetoes.append("COUNTER_HTF_SHORT_VETO")
        penalty -= 24
    # Mandatory Backtest Veto #2: No Reaction Close at PD Array
    tapping_any = bool((tap_bull_fvgs or tap_bull_obs) if direction == "LONG" else (tap_bear_fvgs or tap_bear_obs))
    if tapping_any and not has_react:
        vetoes.append("NO_REACTION_CLOSE")
        penalty -= 12
    # Veto #3: Wrong Dealing Zone (Buy Discount / Sell Premium Discipline)
    if (direction == "LONG" and pos_pct >= 72.0) or (direction == "SHORT" and pos_pct <= 28.0):
        vetoes.append("WRONG_PD_ZONE")
        penalty -= 14
    # Veto #4: Extended without Discount/Premium pullback
    if (direction == "LONG" and pos_pct >= 85.0) or (direction == "SHORT" and pos_pct <= 15.0):
        vetoes.append("EXTENDED_NO_PULLBACK")
        penalty -= 8
    # Veto #5: Poor DOL R:R
    if rr < 1.5:
        vetoes.append("POOR_DOL_RR")
        penalty -= 14

    ict_score = max(15, min(98, liq_pts + struct_pts + pd_pts + dol_pts + smt_bonus + penalty))
    pd_aligned_aplusplus = (direction == "LONG" and pos_pct <= 56.0) or (direction == "SHORT" and pos_pct >= 44.0)
    if ict_score >= 86 and not vetoes and pd_aligned_aplusplus:
        grade = "A++"
    elif ict_score >= 78 and "WRONG_PD_ZONE" not in vetoes and "COUNTER_HTF_SHORT_VETO" not in vetoes:
        grade = "A+"
    elif ict_score >= 68:
        grade = "A"
    elif ict_score >= 56:
        grade = "B"
    else:
        grade = "C"

    # ── 9. Plain-English Setup Reason ("Why It Triggered") ──────────────────
    reason_parts: List[str] = []
    if direction == "LONG":
        if latest_bull_sweep:
            reason_parts.append(f"Swept SSL at ${latest_bull_sweep['swept_level']:.2f} ({latest_bull_sweep['bars_ago']}b ago)")
        if bars_since_bull_mss <= 12:
            reason_parts.append(f"Bullish {'MSS' if last_bull_mss_i >= last_bull_bos_i else 'BOS'} structure")
        if bull_unicorns:
            b0 = bull_unicorns[0]
            reason_parts.append(f"Unicorn Brk+FVG (${b0['low']:.2f}–${b0['high']:.2f})")
        elif fresh_bull_ifvgs:
            f0 = fresh_bull_ifvgs[0]
            reason_parts.append(f"Bullish IFVG Flip (${f0['low']:.2f}–${f0['high']:.2f})")
        elif tap_bull_fvgs:
            f0 = tap_bull_fvgs[0]
            reason_parts.append(f"Holding {pd_zone.title()} Bull FVG (${f0['low']:.2f}–${f0['high']:.2f})")
        elif tap_bull_obs:
            o0 = tap_bull_obs[0]
            reason_parts.append(f"Tapping Bull OB (${o0['low']:.2f}–${o0['high']:.2f})")
        elif in_bull_ote:
            reason_parts.append(f"In Bull OTE (${bull_ote_low:.2f}–${bull_ote_high:.2f})")
        reason_parts.append(f"{'Confirmed green reaction' if green_react else 'Awaiting green reaction'} (CLV {round(clv * 100)}%) targeting {primary_dol.get('label', 'BSL')} ${t1_p:.2f}")
    else:
        if latest_bear_sweep:
            reason_parts.append(f"Swept BSL at ${latest_bear_sweep['swept_level']:.2f} ({latest_bear_sweep['bars_ago']}b ago)")
        if bars_since_bear_mss <= 12:
            reason_parts.append(f"Bearish {'MSS' if last_bear_mss_i >= last_bear_bos_i else 'BOS'} structure")
        if bear_unicorns:
            b0 = bear_unicorns[0]
            reason_parts.append(f"Bear Unicorn Brk+FVG (${b0['low']:.2f}–${b0['high']:.2f})")
        elif fresh_bear_ifvgs:
            f0 = fresh_bear_ifvgs[0]
            reason_parts.append(f"Bearish IFVG Flip (${f0['low']:.2f}–${f0['high']:.2f})")
        elif tap_bear_fvgs:
            f0 = tap_bear_fvgs[0]
            reason_parts.append(f"Rejecting {pd_zone.title()} Bear FVG (${f0['low']:.2f}–${f0['high']:.2f})")
        elif tap_bear_obs:
            o0 = tap_bear_obs[0]
            reason_parts.append(f"Tapping Bear OB (${o0['low']:.2f}–${o0['high']:.2f})")
        elif in_bear_ote:
            reason_parts.append(f"In Bear OTE (${bear_ote_low:.2f}–${bear_ote_high:.2f})")
        reason_parts.append(f"{'Confirmed red rejection' if red_react else 'Awaiting red rejection'} (CLV {round(clv * 100)}%) targeting {primary_dol.get('label', 'SSL')} ${t1_p:.2f}")

    if "COUNTER_HTF_SHORT_VETO" in vetoes:
        reason_parts.append("⚠ VETO: Counter-HTF short against bullish >50SMA trend")
    if "WRONG_PD_ZONE" in vetoes:
        reason_parts.append(f"⚠ VETO: {'Chasing Premium' if direction == 'LONG' else 'Shorting Discount'} ({pos_pct:.0f}%)")
    setup_reason = " → ".join(reason_parts[:3]) + (f". ({' | '.join(reason_parts[3:])})" if len(reason_parts) > 3 else ".")

    # ── 10. 6-Point Institutional ICT Checklist & Active PD Inventory ─────────
    ict_checklist = [
        {"label": f"HTF Bias Aligned ({htf_alignment['weekly_bias']} Wk / {htf_alignment['daily_bias']} Day)", "pass": bool(htf_alignment["aligned_with_setup"])},
        {"label": f"Liquidity Sweep ({'SSL' if direction == 'LONG' else 'BSL'} Stop Hunt)", "pass": bool(has_dir_sweep)},
        {"label": f"Market Structure Break ({'MSS/BOS Bull' if direction == 'LONG' else 'MSS/BOS Bear'})", "pass": bool((direction == "LONG" and bars_since_bull_mss <= 12) or (direction == "SHORT" and bars_since_bear_mss <= 12))},
        {"label": f"PD Zone ({pd_zone}) & Active FVG / OB / IFVG", "pass": bool(((direction == "LONG" and dealing_range["in_discount"]) or (direction == "SHORT" and dealing_range["in_premium"])) or bool(all_playbooks[0] != "ICT_MSS_WATCH"))},
        {"label": "Reaction Candle Close Confirmation", "pass": bool(has_react)},
        {"label": "Clean Draw on Liquidity (>= 1.5R, No HTF Veto)", "pass": bool(rr >= 1.5 and "COUNTER_HTF_SHORT_VETO" not in vetoes)},
    ]

    # Active PD Array & Liquidity Inventory Table
    pd_inventory: List[Dict[str, Any]] = []
    for f in active_fvgs[:5]:
        mid = f["ce_50"]
        pd_inventory.append({
            "kind": f["label"],
            "side": f["side"],
            "zone": f"${f['low']:.2f}–${f['high']:.2f}",
            "price": mid,
            "status": f["status"],
            "dist_pct": round(((mid - close_p) / max(0.01, close_p)) * 100.0, 2),
            "role": "Discount FVG Support" if f["side"] == "BULL" else "Premium FVG Resistance",
        })
    for f in active_ifvgs[:3]:
        mid = f["ce_50"]
        pd_inventory.append({
            "kind": f["label"],
            "side": f["side"],
            "zone": f"${f['low']:.2f}–${f['high']:.2f}",
            "price": mid,
            "status": f["status"],
            "dist_pct": round(((mid - close_p) / max(0.01, close_p)) * 100.0, 2),
            "role": "Inverted Bull IFVG Support" if f["side"] == "BULL" else "Inverted Bear IFVG Resistance",
        })
    for o in active_obs[:4]:
        pd_inventory.append({
            "kind": o["label"],
            "side": o["side"],
            "zone": f"${o['low']:.2f}–${o['high']:.2f}",
            "price": o["mt_50"],
            "status": o["status"],
            "dist_pct": round(((o["mt_50"] - close_p) / max(0.01, close_p)) * 100.0, 2),
            "role": "Institutional Demand Block" if o["side"] == "BULL" else "Institutional Supply Block",
        })
    for b in active_breakers[:3]:
        is_u = bool(b.get("is_unicorn"))
        z_lo = b.get("unicorn_low", b["low"]) if is_u else b["low"]
        z_hi = b.get("unicorn_high", b["high"]) if is_u else b["high"]
        z_px = b.get("unicorn_ce", b["mt_50"]) if is_u else b["mt_50"]
        pd_inventory.append({
            "kind": b["label"],
            "side": b["side"],
            "zone": f"${z_lo:.2f}–${z_hi:.2f}",
            "price": z_px,
            "status": b["status"],
            "dist_pct": round(((z_px - close_p) / max(0.01, close_p)) * 100.0, 2),
            "role": "Unicorn Brk∩FVG Confluence" if is_u else "Polarity Flip Breaker",
        })
    for lp in liq_pools[:6]:
        pd_inventory.append({
            "kind": lp["label"],
            "side": lp["side"],
            "zone": f"${lp['price']:.2f}",
            "price": lp["price"],
            "status": "ACTIVE_POOL",
            "dist_pct": round(((lp["price"] - close_p) / max(0.01, close_p)) * 100.0, 2),
            "role": "Buy-Side Target / Sweep" if lp["side"] == "BSL" else "Sell-Side Target / Sweep",
        })
    for gk in ("nwog", "ndog"):
        gap = opening_gaps.get(gk)
        if gap and gap.get("status") in ("UNFILLED", "PARTIAL"):
            pd_inventory.append({
                "kind": gap["label"],
                "side": gap["side"],
                "zone": f"${gap['low']:.2f}–${gap['high']:.2f}",
                "price": gap["ce_50"],
                "status": gap["status"],
                "dist_pct": gap["dist_pct"],
                "role": "Opening Gap Magnet (50% CE)",
            })
    pd_inventory.sort(key=lambda x: abs(x["dist_pct"]))

    # Visible candle list for detail modal (candles[vis_start:])
    candles: List[Dict[str, Any]] = []
    for k in range(vis_start, n):
        candles.append({
            "date": dates[k],
            "open": round(float(O[k]), 2),
            "high": round(float(H[k]), 2),
            "low": round(float(L[k]), 2),
            "close": round(float(C[k]), 2),
            "volume": int(round(float(V[k]))),
        })

    # Card compact 45-bar Sparkline
    sp_start = max(0, n - 45)
    sp_pd = None
    if direction == "LONG" and (tap_bull_fvgs or active_fvgs):
        cand_f = tap_bull_fvgs[0] if tap_bull_fvgs else next((x for x in active_fvgs if x["side"] == "BULL"), None)
        if cand_f:
            sp_pd = {"low": cand_f["low"], "high": cand_f["high"], "side": "BULL"}
    elif direction == "SHORT" and (tap_bear_fvgs or active_fvgs):
        cand_f = tap_bear_fvgs[0] if tap_bear_fvgs else next((x for x in active_fvgs if x["side"] == "BEAR"), None)
        if cand_f:
            sp_pd = {"low": cand_f["low"], "high": cand_f["high"], "side": "BEAR"}

    sparkline = {
        "closes": [round(float(v), 2) for v in C[sp_start:]],
        "eq_50": round(eq_50, 2),
        "pd_zone": sp_pd,
        "dol_price": t1_p,
        "stop_price": stop_p,
    }

    trade_plan = {
        "direction": direction,
        "entry_zone": f"${entry_lo:.2f} – ${entry_hi:.2f}",
        "entry_low": entry_lo,
        "entry_high": entry_hi,
        "invalidation_stop": stop_p,
        "risk_pct": round((risk / max(0.01, close_p)) * 100.0, 2),
        "target_1": t1_p,
        "target_2": t2_p,
        "risk_reward_ratio": rr,
        "dol_label": primary_dol.get("label", "External DOL"),
    }

    # Align card structure badge with setup direction when a matching BOS/MSS occurred in last 25 bars
    want_struct_dir = "BULL" if direction == "LONG" else "BEAR"
    dir_struct = next((ev for ev in reversed(structure_events) if ev.get("direction") == want_struct_dir), None)
    last_bar_vis = max(0, _to_vis_idx(n - 1))
    raw_latest_structure = (
        f"{latest_struct['type']} @ ${latest_struct['price']:.2f}"
        if latest_struct
        else ("BULLISH" if trend_dir == "BULL" else "BEARISH")
    )
    if dir_struct and (last_bar_vis - int(dir_struct.get("idx", 0))) <= 25:
        aligned_latest_structure = f"{dir_struct['type']} @ ${dir_struct['price']:.2f}"
    else:
        aligned_latest_structure = raw_latest_structure

    mtf_matrix = [
        {"tf": "Weekly", "bias": htf_alignment["weekly_bias"], "structure": f"Wk Open ${htf_alignment['weekly_open']:.2f}", "zone": f"PWH ${htf_alignment['prev_week_high']:.2f}"},
        {"tf": "Daily", "bias": htf_alignment["daily_bias"], "structure": f"SMA50 ${htf_alignment['sma50']:.2f}", "zone": f"SMA20 ${htf_alignment['sma20']:.2f}"},
        {"tf": timeframe, "bias": "BULLISH" if direction == "LONG" else "BEARISH", "structure": aligned_latest_structure, "zone": f"{pd_zone} ({pos_pct:.0f}%)"},
    ]

    summary = {
        "ticker": ticker,
        "timeframe": timeframe,
        "price": round(close_p, 2),
        "is_live_price": bool(is_live),
        "live_time": live_time,
        "pct_change": round(pct_chg, 2),
        "avg_daily_vol_50d": int(round(avg_vol_50)),
        "dollar_vol_m": round(dollar_vol_m, 1),
        "rvol": round(rvol, 2),
        "atr14": round(atr14, 2),
        "clv_pct": round(clv * 100.0, 1),
        "ict_score": int(ict_score),
        "grade": grade,
        "direction": direction,
        "playbook_key": primary_key,
        "playbook_label": pb_info["label"],
        "playbook_short": pb_info["short"],
        "playbook_color": pb_info["color"],
        "all_playbooks": all_playbooks,
        "pd_zone": pd_zone,
        "position_pct": round(pos_pct, 1),
        "htf_bias": htf_alignment["daily_bias"],
        "weekly_bias": htf_alignment["weekly_bias"],
        "htf_aligned": bool(htf_alignment["aligned_with_setup"]),
        "latest_structure": aligned_latest_structure,
        "raw_latest_structure": raw_latest_structure,
        "has_sweep": bool(has_dir_sweep),
        "has_unicorn": has_unicorn_aligned,
        "has_ifvg": has_ifvg_aligned,
        "has_smt": has_smt_aligned,
        "smt_type": smt_divergence.get("type", "NONE"),
        "smt_divergence": smt_divergence,
        "opening_gaps": opening_gaps,
        "is_silver_bullet": bool("ICT_SILVER_BULLET" in all_playbooks),
        "amd_phase": amd_phase,
        "amd_label": amd_label,
        "draw_on_liquidity": draw_on_liquidity,
        "vetoes": vetoes,
        "setup_reason": setup_reason,
        "trade_plan": trade_plan,
        "dealing_range": dealing_range,
        "ict_checklist": ict_checklist,
        "sparkline": sparkline,
        "score_breakdown": {
            "liquidity_pts": liq_pts,
            "structure_pts": struct_pts,
            "pd_array_pts": pd_pts,
            "dol_rr_pts": dol_pts,
            "smt_bonus": smt_bonus,
            "veto_penalty": penalty,
        },
        "counts": {
            "fvgs": len(active_fvgs),
            "ifvgs": len(active_ifvgs),
            "order_blocks": len(active_obs),
            "breakers": len(active_breakers),
            "sweeps": len(sweeps),
            "liq_pools": len(liq_pools),
        },
    }

    return {
        "ticker": ticker,
        "timeframe": timeframe,
        "summary": summary,
        "candles": candles,
        "fvgs": active_fvgs,
        "ifvgs": active_ifvgs,
        "order_blocks": active_obs,
        "breaker_blocks": active_breakers,
        "liquidity_pools": liq_pools,
        "sweeps": sweeps,
        "structure_events": structure_events[-14:],
        "dealing_range": dealing_range,
        "htf_alignment": htf_alignment,
        "mtf_matrix": mtf_matrix,
        "amd_power_of_3": amd_power_of_3,
        "killzone": killzone,
        "opening_gaps": opening_gaps,
        "smt_divergence": smt_divergence,
        "draw_on_liquidity": draw_on_liquidity,
        "trade_plan": trade_plan,
        "ict_checklist": ict_checklist,
        "pd_inventory": pd_inventory[:16],
    }


def _load_daily_from_lakehouse(ticker: str, lookback_days: int = 260) -> pd.DataFrame:
    sym = ticker.upper().strip()
    if not os.path.exists(LAKEHOUSE_PATH):
        return pd.DataFrame()
    try:
        con = duckdb.connect()
        df = con.execute(
            f"""
            SELECT Date, Open, High, Low, Close, Volume
            FROM '{LAKEHOUSE_PATH}'
            WHERE Ticker = ?
            ORDER BY Date DESC
            LIMIT {int(lookback_days)}
            """,
            [sym],
        ).df()
        con.close()
        if df is not None and not df.empty:
            return df.sort_values("Date").reset_index(drop=True)
    except Exception:
        pass
    return pd.DataFrame()


def _resample_ohlcv(df: pd.DataFrame, rule: str) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame()
    work = df.copy()
    if not isinstance(work.index, pd.DatetimeIndex):
        if "Date" in work.columns:
            work.index = pd.to_datetime(work["Date"])
        else:
            return pd.DataFrame()
    res = work.resample(rule).agg({
        "Open": "first",
        "High": "max",
        "Low": "min",
        "Close": "last",
        "Volume": "sum",
    }).dropna(subset=["Open", "High", "Low", "Close"])
    res["Date"] = res.index.astype(str)
    return res.reset_index(drop=True)


def _fetch_intraday_bars(ticker: str, timeframe: str) -> pd.DataFrame:
    """Fetches 5m / 15m / 1H / 4H RTH+extended bars from Tradier -> Alpaca -> yfinance fallback."""
    sym = ticker.upper().strip()
    df_bars = pd.DataFrame()

    # 1. Tradier timesales (fast real-time RTH)
    if tradier_client is not None and tradier_client.is_configured():
        try:
            interval = "5min" if timeframe == "5m" else "15min"
            days_b = 7 if timeframe == "5m" else (14 if timeframe == "15m" else (28 if timeframe == "1H" else 42))
            raw = tradier_client.get_timesales_bars(sym, interval=interval, days_back=days_b, session_filter="open", priority="interactive")
            if raw is not None and len(raw) >= 40:
                if timeframe in ("5m", "15m"):
                    df_bars = raw.copy()
                elif timeframe == "1H":
                    df_bars = _resample_ohlcv(raw, "60min")
                else:
                    df_bars = _resample_ohlcv(raw, "240min")
                if "Date" not in df_bars.columns and isinstance(df_bars.index, pd.DatetimeIndex):
                    df_bars = df_bars.copy()
                    df_bars["Date"] = df_bars.index.astype(str)
                    df_bars = df_bars.reset_index(drop=True)
                if len(df_bars) >= 35:
                    return df_bars
        except Exception:
            pass

    # 2. Alpaca bars fallback
    api_key = os.getenv("APCA_API_KEY_ID")
    secret_key = os.getenv("APCA_API_SECRET_KEY")
    if _HAS_ALPACA and api_key and secret_key:
        try:
            client = StockHistoricalDataClient(api_key, secret_key)
            now_et = dt.datetime.now(ET_TZ)
            if timeframe == "5m":
                tf_obj = TimeFrame(5, TimeFrameUnit.Minute)
                days_b = 8
            elif timeframe == "15m":
                tf_obj = TimeFrame(15, TimeFrameUnit.Minute)
                days_b = 15
            else:
                tf_obj = TimeFrame(1, TimeFrameUnit.Hour)
                days_b = 50
            req = StockBarsRequest(
                symbol_or_symbols=[sym.replace("-", ".")],
                timeframe=tf_obj,
                start=now_et - dt.timedelta(days=days_b),
                feed=DataFeed.IEX,
            )
            bars = client.get_stock_bars(req)
            bdf = getattr(bars, "df", None)
            if bdf is not None and not bdf.empty:
                if isinstance(bdf.index, pd.MultiIndex):
                    bdf = bdf.droplevel(0)
                if bdf.index.tz is None:
                    bdf.index = bdf.index.tz_localize("UTC").tz_convert(ET_TZ)
                else:
                    bdf.index = bdf.index.tz_convert(ET_TZ)
                bdf = bdf.rename(columns={"open": "Open", "high": "High", "low": "Low", "close": "Close", "volume": "Volume"})
                bdf = bdf.between_time("09:30", "15:59").sort_index()
                if timeframe == "4H":
                    bdf = _resample_ohlcv(bdf, "240min")
                else:
                    bdf["Date"] = bdf.index.astype(str)
                    bdf = bdf.reset_index(drop=True)
                if len(bdf) >= 35:
                    return bdf
        except Exception:
            pass

    # 3. yfinance fallback
    try:
        import yfinance as yf
        if timeframe == "5m":
            intv, per = "5m", "5d"
        elif timeframe == "15m":
            intv, per = "15m", "1mo"
        else:
            intv, per = "1h", "3mo"
        yf_df = yf.download(sym, period=per, interval=intv, progress=False, auto_adjust=False)
        if yf_df is not None and not yf_df.empty:
            if isinstance(yf_df.columns, pd.MultiIndex):
                yf_df.columns = yf_df.columns.get_level_values(0)
            if timeframe == "4H":
                yf_df = _resample_ohlcv(yf_df, "240min")
            else:
                yf_df["Date"] = yf_df.index.astype(str)
                yf_df = yf_df.reset_index(drop=True)
            if len(yf_df) >= 35:
                return yf_df
    except Exception:
        pass

    return pd.DataFrame()


def run_ict_screener(force_refresh: bool = False) -> Dict[str, Any]:
    """Scans ~350 liquid US equities for calibrated ICT institutional setups."""
    global _ICT_MEMORY_CACHE
    t0 = time.time()
    now_ts = t0

    if not force_refresh and _ICT_MEMORY_CACHE.get("payload") is not None:
        if (now_ts - float(_ICT_MEMORY_CACHE.get("ts") or 0.0)) < CACHE_TTL_SECONDS:
            return _ICT_MEMORY_CACHE["payload"]

    if not force_refresh and os.path.exists(OUT_PUBLIC_JSON):
        try:
            st = os.stat(OUT_PUBLIC_JSON)
            if (now_ts - st.st_mtime) < CACHE_TTL_SECONDS:
                with open(OUT_PUBLIC_JSON, "r") as f:
                    cached = json.load(f)
                if isinstance(cached, dict) and cached.get("schema_version") == SCHEMA_VERSION and cached.get("stocks"):
                    _ICT_MEMORY_CACHE = {"ts": now_ts, "payload": cached}
                    return cached
        except Exception:
            pass

    if not os.path.exists(LAKEHOUSE_PATH):
        return {"error": f"Lakehouse missing at {LAKEHOUSE_PATH}", "stocks": []}

    con = duckdb.connect()
    df_all = con.execute(
        f"""
        WITH liq AS (
            SELECT Ticker, AVG(Close * Volume) AS adv
            FROM '{LAKEHOUSE_PATH}'
            WHERE Date >= (SELECT MAX(Date) - INTERVAL 60 DAY FROM '{LAKEHOUSE_PATH}')
            GROUP BY Ticker
            HAVING COUNT(*) >= 35 AND AVG(Close) >= 8.0 AND AVG(Close * Volume) >= 20000000
            ORDER BY adv DESC
            LIMIT {MAX_UNIVERSE_STOCKS}
        )
        SELECT d.Ticker, d.Date, d.Open, d.High, d.Low, d.Close, d.Volume
        FROM '{LAKEHOUSE_PATH}' d
        JOIN liq ON d.Ticker = liq.Ticker
        WHERE d.Date >= (SELECT MAX(Date) - INTERVAL 240 DAY FROM '{LAKEHOUSE_PATH}')
        ORDER BY d.Ticker, d.Date ASC
        """
    ).df()
    con.close()

    tickers_list = sorted(df_all["Ticker"].unique().tolist())
    quotes_map: Dict[str, Dict[str, Any]] = {}
    if tradier_client is not None and tradier_client.is_configured() and tickers_list:
        try:
            quotes_map = tradier_client.get_quotes(tickers_list, priority="background")
        except Exception:
            quotes_map = {}

    bench_dfs: Dict[str, pd.DataFrame] = {}
    for b_sym in ("SPY", "QQQ"):
        b_sub = df_all[df_all["Ticker"] == b_sym]
        if not b_sub.empty:
            bench_dfs[b_sym] = b_sub.reset_index(drop=True)
    if len(bench_dfs) < 2:
        loaded_b = _load_bench_dfs(lookback_days=80)
        for k, v in loaded_b.items():
            bench_dfs.setdefault(k, v)

    stocks_out: List[Dict[str, Any]] = []
    for sym, grp in df_all.groupby("Ticker", sort=False):
        if len(grp) < 40:
            continue
        lq = quotes_map.get(sym)
        res = analyze_ict_structure(
            grp.reset_index(drop=True),
            sym,
            timeframe="1D",
            live_quote=lq,
            candle_limit=120,
            bench_dfs=bench_dfs,
        )
        if res and res.get("summary"):
            stocks_out.append(res["summary"])

    # Sort primarily by ICT score desc, then setup tier & R:R
    stocks_out.sort(key=lambda s: (s["ict_score"], s["trade_plan"]["risk_reward_ratio"], s["rvol"]), reverse=True)

    n_tot = max(1, len(stocks_out))
    long_cnt = sum(1 for s in stocks_out if s["direction"] == "LONG")
    short_cnt = sum(1 for s in stocks_out if s["direction"] == "SHORT")
    disc_cnt = sum(1 for s in stocks_out if s["pd_zone"] == "DISCOUNT")
    eq_cnt = sum(1 for s in stocks_out if s["pd_zone"] == "EQUILIBRIUM")
    prem_cnt = sum(1 for s in stocks_out if s["pd_zone"] == "PREMIUM")
    htf_bull_cnt = sum(1 for s in stocks_out if s["htf_bias"] == "BULLISH")

    pct_discount = round((disc_cnt / n_tot) * 100.0, 1)
    pct_bull_htf = round((htf_bull_cnt / n_tot) * 100.0, 1)

    if pct_bull_htf >= 55.0:
        bias_label = "Institutional Accumulation / Bullish Draw"
        bias_state = "BULLISH"
    elif pct_bull_htf <= 35.0:
        bias_label = "Bearish Distribution / Lower SSL Draw"
        bias_state = "BEARISH"
    else:
        bias_label = "Selective Two-Way Liquidity Rotation"
        bias_state = "ROTATIONAL"

    playbook_counts: Dict[str, int] = {}
    for pk in PLAYBOOK_META.keys():
        playbook_counts[pk] = sum(1 for s in stocks_out if pk in (s.get("all_playbooks") or []))

    payload = _sanitize_json({
        "schema_version": SCHEMA_VERSION,
        "last_updated": dt.datetime.now(ET_TZ).strftime("%Y-%m-%d %H:%M:%S ET"),
        "generation_sec": round(time.time() - t0, 2),
        "universe_count": len(stocks_out),
        "killzone": get_killzone_context(),
        "backtest_benchmark": _load_backtest_benchmark(),
        "market_posture": {
            "bias_state": bias_state,
            "bias_label": bias_label,
            "long_count": long_cnt,
            "short_count": short_cnt,
            "discount_count": disc_cnt,
            "equilibrium_count": eq_cnt,
            "premium_count": prem_cnt,
            "pct_discount": pct_discount,
            "pct_htf_bullish": pct_bull_htf,
            "a_plus_count": sum(1 for s in stocks_out if s["grade"] in ("A++", "A+")),
            "clean_a_plus_count": sum(1 for s in stocks_out if s["grade"] in ("A++", "A+") and not (s.get("vetoes") or [])),
            "unicorn_count": playbook_counts.get("ICT_UNICORN", 0),
            "ifvg_count": playbook_counts.get("ICT_IFVG_FLIP", 0),
            "smt_count": playbook_counts.get("ICT_SMT_DIVERGENCE", 0),
            "sweep_count": sum(1 for s in stocks_out if s["has_sweep"]),
            "playbook_counts": playbook_counts,
        },
        "stocks": stocks_out,
    })

    _ICT_MEMORY_CACHE = {"ts": now_ts, "payload": payload}
    _atomic_write_json(OUT_DATA_JSON, payload)
    _atomic_write_json(OUT_PUBLIC_JSON, payload)
    print(f"[ICT Engine] Scanned {len(stocks_out)} liquid stocks in {payload['generation_sec']}s | HTF Bull {pct_bull_htf}% | 2022 Models: {playbook_counts.get('ICT_2022_MODEL', 0)}")
    return payload


def get_detailed_stock_ict(
    ticker: str,
    timeframe: str = "1D",
    force_refresh: bool = False,
) -> Dict[str, Any]:
    """Returns full multi-timeframe ICT structural analysis & overlays for charting."""
    sym = str(ticker or "").upper().strip()
    tf = str(timeframe or "1D").upper().strip()
    if tf not in ("1W", "1D", "4H", "1H", "15M", "5M"):
        tf = "1D"
    tf_norm = "5m" if tf == "5M" else ("15m" if tf == "15M" else tf)

    now_ts = time.time()
    ckey = (sym, tf_norm)
    if not force_refresh and ckey in _DETAIL_CACHE:
        ts_c, cached = _DETAIL_CACHE[ckey]
        if (now_ts - ts_c) < _DETAIL_TTL_SEC:
            return cached

    daily_df = _load_daily_from_lakehouse(sym, lookback_days=280)
    if daily_df.empty or len(daily_df) < 35:
        # Try yfinance daily fallback
        try:
            import yfinance as yf
            yfd = yf.download(sym, period="1y", interval="1d", progress=False, auto_adjust=False)
            if yfd is not None and not yfd.empty:
                if isinstance(yfd.columns, pd.MultiIndex):
                    yfd.columns = yfd.columns.get_level_values(0)
                yfd = yfd.reset_index()
                if "Date" not in yfd.columns and "index" in yfd.columns:
                    yfd = yfd.rename(columns={"index": "Date"})
                daily_df = yfd[["Date", "Open", "High", "Low", "Close", "Volume"]].dropna()
        except Exception:
            pass

    if daily_df.empty or len(daily_df) < 35:
        return {"error": f"Insufficient historical data for {sym}"}

    weekly_df = _resample_ohlcv(daily_df, "W-FRI")

    live_q = None
    if tradier_client is not None and tradier_client.is_configured():
        try:
            live_q = tradier_client.get_quotes([sym], priority="interactive").get(sym)
        except Exception:
            live_q = None

    if tf_norm == "1W":
        target_df = weekly_df if len(weekly_df) >= 35 else daily_df
    elif tf_norm == "1D":
        target_df = daily_df
    else:
        intraday_df = _fetch_intraday_bars(sym, tf_norm)
        target_df = intraday_df if (intraday_df is not None and len(intraday_df) >= 35) else daily_df

    bench_dfs = _load_bench_dfs(lookback_days=80)
    analysis = analyze_ict_structure(
        target_df,
        sym,
        timeframe=tf_norm,
        weekly_df=weekly_df,
        daily_df=daily_df,
        live_quote=live_q,
        candle_limit=180,
        bench_dfs=bench_dfs,
    )
    if not analysis:
        return {"error": f"Could not analyze ICT structure for {sym} ({tf_norm})"}

    analysis["backtest_benchmark"] = _load_backtest_benchmark()
    out = _sanitize_json(analysis)
    _DETAIL_CACHE[ckey] = (now_ts, out)
    return out


if __name__ == "__main__":
    res = run_ict_screener(force_refresh=True)
    print("Screener count:", res.get("universe_count"))
