"""
Pillar A: Pivot Detector & Structural Compression Analyzer (Max 30 Points)
--------------------------------------------------------------------------
Loads multi-timeframe OHLCV bars (DuckDB daily_ohlcv.parquet + live intraday
overlay, or yfinance intraday 5m/15m/1h with automatic fallback), detects active
structural pivots, and scores touch count decay, higher-low pullback
compression in ATR(14) units, and rejection-wick shrinkage.
"""

from __future__ import annotations

import json
import os
import time
import threading
import concurrent.futures
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import duckdb
import numpy as np
import pandas as pd

try:
    import market_hours
except Exception:
    market_hours = None

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.dirname(BASE_DIR)
DATA_DIR = os.path.join(BACKEND_DIR, "data")
DAILY_PARQUET_PATH = os.path.join(DATA_DIR, "daily_ohlcv.parquet")
INTRADAY_PARQUET_PATH = os.path.join(DATA_DIR, "intraday_live.parquet")
INTRADAY_CACHE_PATH = os.path.join(DATA_DIR, "intraday_bars_cache.json")
STRUCTURAL_LEVELS_PATH = os.path.join(DATA_DIR, "structural_levels.json")

_INTRADAY_YF_CACHE: Dict[str, Tuple[pd.DataFrame, float]] = {}
_CACHE_LOCK = threading.Lock()
_YF_POOL = concurrent.futures.ThreadPoolExecutor(max_workers=4)


def _is_rth_now() -> bool:
    if market_hours is not None:
        try:
            return bool(market_hours.is_regular_session())
        except Exception:
            pass
    return False


def _load_structural_levels_map() -> Dict[str, Dict[str, Any]]:
    if not os.path.exists(STRUCTURAL_LEVELS_PATH):
        return {}
    try:
        with open(STRUCTURAL_LEVELS_PATH, "r") as f:
            payload = json.load(f)
        levels = payload.get("levels", {})
        return levels if isinstance(levels, dict) else {}
    except Exception:
        return {}


def _load_intraday_live_quotes() -> Dict[str, Dict[str, Any]]:
    """Load latest session OHLCV snapshots per ticker from local caches."""
    out: Dict[str, Dict[str, Any]] = {}
    if os.path.exists(INTRADAY_CACHE_PATH):
        try:
            with open(INTRADAY_CACHE_PATH, "r") as f:
                payload = json.load(f)
            raw = payload.get("data", {})
            if isinstance(raw, dict):
                for sym, item in raw.items():
                    if not isinstance(item, dict):
                        continue
                    lp = item.get("live_price") or item.get("reg_close")
                    if not lp or float(lp) <= 0:
                        continue
                    out[str(sym).upper()] = {
                        "date": str(item.get("date") or datetime.now().strftime("%Y-%m-%d"))[:10],
                        "open": float(item.get("session_open") or item.get("reg_open") or lp),
                        "high": float(item.get("session_high") or item.get("reg_high") or lp),
                        "low": float(item.get("session_low") or item.get("reg_low") or lp),
                        "close": float(lp),
                        "volume": float(item.get("reg_vol") or item.get("session_vol") or item.get("volume") or 0.0),
                    }
        except Exception:
            pass

    if os.path.exists(INTRADAY_PARQUET_PATH):
        try:
            con = duckdb.connect()
            rows = con.execute(
                f"""
                SELECT Ticker, Open, High, Low, Close, Volume, Timestamp
                FROM (
                    SELECT *, ROW_NUMBER() OVER (PARTITION BY Ticker ORDER BY Timestamp DESC) AS rn
                    FROM '{INTRADAY_PARQUET_PATH}'
                )
                WHERE rn = 1
                """
            ).fetchall()
            con.close()
            for tkr, o, h, l, c, v, ts in rows:
                sym = str(tkr).upper()
                if sym not in out and c and float(c) > 0:
                    out[sym] = {
                        "date": str(ts or datetime.now().strftime("%Y-%m-%d"))[:10],
                        "open": float(o or c),
                        "high": float(h or c),
                        "low": float(l or c),
                        "close": float(c),
                        "volume": float(v or 0.0),
                    }
        except Exception:
            pass
    return out


def _format_bar_date(val: Any, timeframe: str = "1D") -> str:
    try:
        ts = pd.Timestamp(val)
        if ts.tzinfo is not None:
            ts = ts.tz_convert("America/New_York").tz_localize(None)
        return ts.strftime("%Y-%m-%d") if str(timeframe) == "1D" else ts.strftime("%Y-%m-%d %H:%M")
    except Exception:
        return str(val)[:10]


def _append_live_daily_bar(df: pd.DataFrame, live_q: Optional[Dict[str, Any]]) -> pd.DataFrame:
    if df is None or df.empty or not live_q:
        return df
    try:
        last_dt = pd.Timestamp(df["Date"].iloc[-1]).tz_localize(None).normalize()
        q_dt = pd.Timestamp(live_q["date"]).tz_localize(None).normalize()
        q_close = float(live_q.get("close") or 0.0)
        if q_close <= 0:
            return df
        q_open = float(live_q.get("open") or q_close)
        q_high = float(max(live_q.get("high") or q_close, q_close))
        q_low = float(min(live_q.get("low") or q_close, q_close))
        q_vol = float(live_q.get("volume") or 0.0)
        if q_dt > last_dt:
            row = pd.DataFrame([{
                "Date": q_dt,
                "Open": q_open,
                "High": q_high,
                "Low": q_low,
                "Close": q_close,
                "Volume": q_vol,
            }])
            df = pd.concat([df, row], ignore_index=True)
            df.attrs["live_bar_appended"] = True
        elif q_dt == last_dt:
            last_idx = df.index[-1]
            df = df.copy()
            df.loc[last_idx, "High"] = max(float(df.loc[last_idx, "High"]), q_high, q_close)
            df.loc[last_idx, "Low"] = min(float(df.loc[last_idx, "Low"]), q_low, q_close)
            df.loc[last_idx, "Close"] = q_close
            df.loc[last_idx, "Volume"] = max(float(df.loc[last_idx, "Volume"] or 0.0), q_vol)
            df.attrs["live_bar_appended"] = True
    except Exception:
        pass
    return df


def _normalize_yf_df(raw_df: pd.DataFrame) -> pd.DataFrame:
    if raw_df is None or raw_df.empty:
        return pd.DataFrame()
    df = raw_df.copy().reset_index()
    dt_col = "Datetime" if "Datetime" in df.columns else ("Date" if "Date" in df.columns else df.columns[0])
    df = df.rename(columns={dt_col: "Date"})
    for col in ("Open", "High", "Low", "Close", "Volume"):
        if col not in df.columns:
            return pd.DataFrame()
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df[["Date", "Open", "High", "Low", "Close", "Volume"]].dropna(subset=["High", "Low", "Close"])
    df = df[df["Close"] > 0].reset_index(drop=True)
    return df


def load_ohlcv_bars(ticker: str, timeframe: str = "1D", lookback: int = 160) -> Tuple[pd.DataFrame, str, str]:
    """
    Returns (df, timeframe_used, data_source).
    Falls back cleanly to daily parquet if intraday yfinance data is unavailable.
    """
    sym = str(ticker).upper().strip()
    tf = str(timeframe or "1D").strip()
    tf_lower = tf.lower()

    if tf_lower in ("5m", "15m", "1h", "60m"):
        yf_interval = "1h" if tf_lower in ("1h", "60m") else tf_lower
        yf_period = "5d" if yf_interval == "5m" else ("14d" if yf_interval == "15m" else "30d")
        cache_key = f"{sym}:{yf_interval}"
        ttl = 60 if _is_rth_now() else 300
        now_ts = time.time()
        with _CACHE_LOCK:
            cached = _INTRADAY_YF_CACHE.get(cache_key)
        if cached and (now_ts - cached[1]) < ttl and not cached[0].empty:
            return cached[0].tail(lookback).reset_index(drop=True), yf_interval, "yfinance_intraday_cache"

        try:
            import yfinance as yf
            fut = _YF_POOL.submit(
                lambda: yf.Ticker(sym).history(period=yf_period, interval=yf_interval, auto_adjust=True)
            )
            hist = fut.result(timeout=4.0)
            df_intra = _normalize_yf_df(hist)
            if len(df_intra) >= 25:
                with _CACHE_LOCK:
                    _INTRADAY_YF_CACHE[cache_key] = (df_intra, now_ts)
                return df_intra.tail(lookback).reset_index(drop=True), yf_interval, "yfinance_intraday"
        except Exception:
            pass
        # Fall back cleanly to 1D parquet
        tf = "1D"
        source_override = "parquet_fallback"
    else:
        tf = "1D"
        source_override = "daily_ohlcv_parquet"

    df = pd.DataFrame()
    if os.path.exists(DAILY_PARQUET_PATH):
        try:
            con = duckdb.connect()
            df = con.execute(
                f"""
                SELECT Date, Open, High, Low, Close, Volume
                FROM '{DAILY_PARQUET_PATH}'
                WHERE Ticker = ?
                ORDER BY Date DESC
                LIMIT ?
                """,
                [sym, int(lookback)],
            ).df()
            con.close()
            if not df.empty:
                df = df.sort_values("Date").reset_index(drop=True)
        except Exception:
            df = pd.DataFrame()

    if df.empty or len(df) < 25:
        try:
            import yfinance as yf
            hist = yf.Ticker(sym).history(period="9mo", interval="1d", auto_adjust=True)
            df_yf = _normalize_yf_df(hist)
            if not df_yf.empty:
                df = df_yf.tail(lookback).reset_index(drop=True)
                source_override = "yfinance_daily_fallback"
        except Exception:
            pass

    if not df.empty and tf == "1D":
        live_map = _load_intraday_live_quotes()
        df = _append_live_daily_bar(df, live_map.get(sym))

    live_flag = bool(df.attrs.get("live_bar_appended", False))
    df_out = df.tail(lookback).reset_index(drop=True)
    df_out.attrs["live_bar_appended"] = live_flag
    return df_out, tf, source_override


def load_batch_daily_ohlcv(tickers: List[str], lookback: int = 120) -> Dict[str, pd.DataFrame]:
    """Single DuckDB query to load recent daily OHLCV for a list of tickers."""
    clean = sorted({str(t).upper().strip() for t in tickers if t})
    if not clean or not os.path.exists(DAILY_PARQUET_PATH):
        return {}
    live_map = _load_intraday_live_quotes()
    out: Dict[str, pd.DataFrame] = {}
    try:
        con = duckdb.connect()
        placeholders = ",".join(["?"] * len(clean))
        sql = f"""
            SELECT Ticker, Date, Open, High, Low, Close, Volume
            FROM (
                SELECT Ticker, Date, Open, High, Low, Close, Volume,
                       ROW_NUMBER() OVER (PARTITION BY Ticker ORDER BY Date DESC) AS rn
                FROM '{DAILY_PARQUET_PATH}'
                WHERE Ticker IN ({placeholders})
            )
            WHERE rn <= ?
            ORDER BY Ticker ASC, Date ASC
        """
        df_all = con.execute(sql, clean + [int(lookback)]).df()
        con.close()
        if not df_all.empty:
            for sym, grp in df_all.groupby("Ticker", sort=False):
                sub = grp[["Date", "Open", "High", "Low", "Close", "Volume"]].reset_index(drop=True)
                sub = _append_live_daily_bar(sub, live_map.get(str(sym).upper()))
                out[str(sym).upper()] = sub
    except Exception:
        return {}
    return out


def compute_atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    high = df["High"].astype(float)
    low = df["Low"].astype(float)
    prev_close = df["Close"].astype(float).shift(1).fillna(df["Close"].astype(float))
    tr = pd.concat(
        [
            high - low,
            (high - prev_close).abs(),
            (low - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    return tr.rolling(period, min_periods=1).mean()


def detect_dynamic_pivots(
    df: pd.DataFrame,
    pivot_type: str = "RESISTANCE",
    timeframe: str = "1D",
) -> Dict[str, Any]:
    """
    Detect dynamic pivots:
      - Descending trendline resistance (or ascending trendline support)
      - Anchored VWAP (from highest high / lowest low in last 60 bars)
      - Key MA Reclaim (SMA50 or EMA21 near spot)
    """
    out: Dict[str, Any] = {
        "trendline_price": None,
        "trendline_coords": [],
        "avwap_price": None,
        "avwap_anchor_date": None,
        "ma_pivot_price": None,
        "ma_pivot_label": None,
    }
    if df is None or len(df) < 15:
        return out

    ptype = str(pivot_type or "RESISTANCE").upper()
    highs = df["High"].astype(float).values
    lows = df["Low"].astype(float).values
    closes = df["Close"].astype(float).values
    vols = np.nan_to_num(df["Volume"].astype(float).values, nan=0.0, posinf=0.0, neginf=0.0)
    dates = df["Date"].values
    n = len(df)
    spot = float(closes[-1])

    # 1. Descending Resistance / Ascending Support Trendline
    win_start = max(1, n - 60)
    win_end = max(win_start + 1, n - 2)
    swings: List[Tuple[int, float]] = []
    if ptype == "RESISTANCE":
        for i in range(win_start, win_end):
            if highs[i] >= highs[i - 1] and highs[i] >= highs[i + 1]:
                swings.append((i, float(highs[i])))
    else:
        for i in range(win_start, win_end):
            if lows[i] <= lows[i - 1] and lows[i] <= lows[i + 1]:
                swings.append((i, float(lows[i])))

    # Search recent swing pairs for tight declining resistance (or rising support)
    best_pair = None
    best_proj = None
    recent_sw = swings[-8:]
    for a_i in range(len(recent_sw)):
        idx1, p1 = recent_sw[a_i]
        for b_i in range(a_i + 1, len(recent_sw)):
            idx2, p2 = recent_sw[b_i]
            if idx2 - idx1 < 4:
                continue
            slope = (p2 - p1) / float(idx2 - idx1)
            if ptype == "RESISTANCE" and slope >= 0:
                continue
            if ptype == "SUPPORT" and slope <= 0:
                continue
            proj = p2 + slope * float((n - 1) - idx2)
            if proj <= 0:
                continue
            rel = (proj - spot) / max(spot, 1e-9)
            valid = (-0.04 <= rel <= 0.10) if ptype == "RESISTANCE" else (-0.10 <= rel <= 0.04)
            if valid:
                # Prefer closer to spot and more recent anchor
                score_pair = (idx2 / max(n, 1)) - abs(rel) * 3.0
                if best_pair is None or score_pair > best_pair[0]:
                    best_pair = (score_pair, idx1, p1, idx2, p2, proj)
                    best_proj = proj

    if best_pair is not None and best_proj is not None:
        _, idx1, p1, idx2, p2, proj = best_pair
        out["trendline_price"] = round(float(proj), 2)
        out["trendline_coords"] = [
            {"date": _format_bar_date(dates[idx1], timeframe), "price": round(float(p1), 2)},
            {"date": _format_bar_date(dates[n - 1], timeframe), "price": round(float(proj), 2)},
        ]

    # 2. Anchored VWAP from major 60-bar extreme
    look_start = max(0, n - 60)
    if ptype == "RESISTANCE":
        anchor_rel = int(np.argmax(highs[look_start:]))
    else:
        anchor_rel = int(np.argmin(lows[look_start:]))
    anchor_idx = look_start + anchor_rel
    tp = (highs[anchor_idx:] + lows[anchor_idx:] + closes[anchor_idx:]) / 3.0
    v_seg = vols[anchor_idx:]
    v_sum = float(np.sum(v_seg))
    if v_sum > 0:
        avwap_val = float(np.sum(tp * v_seg) / v_sum)
        out["avwap_price"] = round(avwap_val, 2)
        out["avwap_anchor_date"] = _format_bar_date(dates[anchor_idx], timeframe)

    # 3. Key MA Reclaim Pivot (SMA50 / EMA21)
    c_series = pd.Series(closes)
    sma50 = float(c_series.rolling(min(50, n)).mean().iloc[-1])
    ema21 = float(c_series.ewm(span=min(21, n), adjust=False).mean().iloc[-1])
    ma_candidates = [("SMA50", sma50), ("EMA21", ema21)]
    best_ma = None
    for lbl, mval in ma_candidates:
        if mval <= 0:
            continue
        rel = (mval - spot) / max(spot, 1e-9)
        if (-0.02 <= rel <= 0.05) if ptype == "RESISTANCE" else (-0.05 <= rel <= 0.02):
            if best_ma is None or abs(rel) < best_ma[0]:
                best_ma = (abs(rel), lbl, mval)
    if best_ma is not None:
        out["ma_pivot_label"] = best_ma[1]
        out["ma_pivot_price"] = round(float(best_ma[2]), 2)

    return out


def detect_active_pivot(
    df: pd.DataFrame,
    pivot_override: Optional[float] = None,
    pivot_type: str = "RESISTANCE",
    timeframe: str = "1D",
    structural_levels: Optional[Dict[str, Any]] = None,
    pivot_mode: str = "auto",
) -> Tuple[float, str, Dict[str, Any]]:
    """
    Identify the most relevant active resistance or support pivot near spot.
    Supports pivot_mode: auto | horizontal | trendline | avwap | ma.
    Returns (pivot_price, pivot_source, active_pivots_dict).
    """
    dyn = detect_dynamic_pivots(df, pivot_type=pivot_type, timeframe=timeframe)
    if pivot_override is not None and float(pivot_override) > 0:
        pov = round(float(pivot_override), 4)
        dyn["horizontal_price"] = pov
        return pov, "override", dyn

    if df is None or df.empty:
        return 0.0, "unavailable", dyn

    closes = df["Close"].astype(float).values
    highs = df["High"].astype(float).values
    lows = df["Low"].astype(float).values
    spot = float(closes[-1])
    ptype = str(pivot_type or "RESISTANCE").upper()
    pmode = str(pivot_mode or "auto").lower().strip()
    tol = 0.0075 if str(timeframe) == "1D" else 0.0035

    n = len(df)
    start_idx = max(1, n - 75)
    end_idx = max(start_idx + 1, n - 2)
    swings: List[Tuple[float, int]] = []

    if ptype == "RESISTANCE":
        for i in range(start_idx, end_idx):
            if highs[i] >= highs[i - 1] and highs[i] >= highs[i + 1]:
                swings.append((float(highs[i]), i))
    else:
        for i in range(start_idx, end_idx):
            if lows[i] <= lows[i - 1] and lows[i] <= lows[i + 1]:
                swings.append((float(lows[i]), i))

    clusters: List[Dict[str, Any]] = []
    for price_val, idx in swings:
        placed = False
        for cl in clusters:
            if abs(price_val - cl["anchor"]) / max(cl["anchor"], 1e-9) <= tol:
                cl["prices"].append(price_val)
                cl["indices"].append(idx)
                cl["anchor"] = float(np.median(cl["prices"]))
                placed = True
                break
        if not placed:
            clusters.append({"anchor": price_val, "prices": [price_val], "indices": [idx]})

    scored_clusters: List[Tuple[float, float, int]] = []
    for cl in clusters:
        lvl = float(max(cl["prices"]) if ptype == "RESISTANCE" else min(cl["prices"]))
        rel_dist = (lvl - spot) / max(spot, 1e-9)
        in_zone = (-0.05 <= rel_dist <= 0.12) if ptype == "RESISTANCE" else (-0.12 <= rel_dist <= 0.05)
        if not in_zone:
            continue
        touches = len(cl["indices"])
        recency = max(cl["indices"]) / max(n, 1)
        proximity_bonus = max(0.0, 1.0 - abs(rel_dist) / 0.12)
        rank_score = (touches * 2.5) + proximity_bonus * 2.0 + recency
        scored_clusters.append((rank_score, lvl, touches))

    horiz_price = None
    horiz_source = None
    horiz_touches = 0
    if scored_clusters:
        scored_clusters.sort(key=lambda x: x[0], reverse=True)
        horiz_price = round(float(scored_clusters[0][1]), 4)
        horiz_touches = int(scored_clusters[0][2])
        horiz_source = "swing_cluster"
    elif structural_levels and isinstance(structural_levels, dict):
        keys = ("PWH", "PMH", "PDH") if ptype == "RESISTANCE" else ("PWL", "PML", "PDL")
        candidates = []
        for k in keys:
            v = structural_levels.get(k)
            if v is not None and float(v) > 0:
                fv = float(v)
                rel = abs(fv - spot) / max(spot, 1e-9)
                if rel <= 0.12:
                    candidates.append((rel, fv, k))
        if candidates:
            candidates.sort(key=lambda x: x[0])
            horiz_price = round(float(candidates[0][1]), 4)
            horiz_source = f"structural_{candidates[0][2]}"

    if horiz_price is None:
        look = highs[:-1][-20:] if n > 2 else highs
        horiz_price = round(float(np.max(look)) if ptype == "RESISTANCE" else float(np.min(lows[:-1][-20:] if n > 2 else lows)), 4)
        horiz_source = "rolling_20_extreme"

    dyn["horizontal_price"] = round(float(horiz_price), 2)

    if pmode == "trendline" and dyn.get("trendline_price"):
        return round(float(dyn["trendline_price"]), 4), "dynamic_trendline", dyn
    if pmode == "avwap" and dyn.get("avwap_price"):
        return round(float(dyn["avwap_price"]), 4), "dynamic_avwap", dyn
    if pmode == "ma" and dyn.get("ma_pivot_price"):
        return round(float(dyn["ma_pivot_price"]), 4), f"dynamic_{dyn.get('ma_pivot_label', 'MA')}", dyn
    if pmode == "horizontal":
        return horiz_price, horiz_source, dyn

    # Auto mode: prefer multi-touch horizontal cluster (>=2 touches); else consider tighter dynamic trendline or AVWAP
    if horiz_touches >= 2:
        return horiz_price, horiz_source, dyn

    for dyn_key, dyn_lbl in (("trendline_price", "dynamic_trendline"), ("avwap_price", "dynamic_avwap")):
        dv = dyn.get(dyn_key)
        if dv and float(dv) > 0:
            rel_d = (float(dv) - spot) / max(spot, 1e-9)
            if (-0.03 <= rel_d <= 0.06) if ptype == "RESISTANCE" else (-0.06 <= rel_d <= 0.03):
                return round(float(dv), 4), dyn_lbl, dyn

    return horiz_price, horiz_source, dyn


def analyze_structural_compression(
    df: pd.DataFrame,
    pivot_price: float,
    pivot_type: str = "RESISTANCE",
    timeframe: str = "1D",
) -> Dict[str, Any]:
    """
    Pillar A (Max 30 Points):
      1. Touch Count & Decay (0-10 pts)
      2. Pullback Compression / Higher Lows (0-10 pts)
      3. Candle Anatomy & Rejection Wicks (0-10 pts)
    """
    if df is None or len(df) < 10 or pivot_price <= 0:
        return {
            "score": 0.0,
            "sub_scores": {"touch_count": 0.0, "pullback_compression": 0.0, "candle_anatomy": 0.0},
            "touch_indices": [],
            "touch_count": 0,
            "inter_touch_bars": [],
            "pullback_depths": [],
            "higher_lows_confirmed": False,
            "pullback_compression_atr": 0.0,
            "wick_ratio_trend": "INSUFFICIENT_DATA",
            "atr_14": 0.0,
            "invalidation_level": round(pivot_price * 0.96, 2) if pivot_price > 0 else 0.0,
        }

    ptype = str(pivot_type or "RESISTANCE").upper()
    tol = 0.0075 if str(timeframe) == "1D" else 0.0035
    atr_series = compute_atr(df, 14)
    atr_14 = float(atr_series.iloc[-1])
    atr_safe = max(atr_14, pivot_price * 0.002, 1e-6)

    opens = df["Open"].astype(float).values
    highs = df["High"].astype(float).values
    lows = df["Low"].astype(float).values
    closes = df["Close"].astype(float).values
    n = len(df)

    # Identify distinct touch episodes over recent 80 bars
    scan_start = max(0, n - 80)
    touch_indices: List[int] = []
    min_sep = 2
    last_touch_idx = -999
    has_pulled_back = True

    for i in range(scan_start, n):
        if ptype == "RESISTANCE":
            is_touch = highs[i] >= pivot_price * (1.0 - tol) and lows[i] <= pivot_price * 1.05
            pulled_away = (pivot_price - lows[i]) >= (0.35 * atr_safe)
        else:
            is_touch = lows[i] <= pivot_price * (1.0 + tol) and highs[i] >= pivot_price * 0.95
            pulled_away = (highs[i] - pivot_price) >= (0.35 * atr_safe)

        if is_touch:
            if (i - last_touch_idx >= min_sep and has_pulled_back) or last_touch_idx < 0:
                touch_indices.append(i)
                last_touch_idx = i
                has_pulled_back = False
        elif pulled_away:
            has_pulled_back = True

    touch_count = len(touch_indices)

    # 1. Touch Count & Decay (0-10 pts)
    if touch_count <= 0:
        touch_score = 0.0
    elif touch_count == 1:
        touch_score = 2.0
    elif touch_count == 2:
        touch_score = 5.0
    elif touch_count in (3, 4):
        touch_score = 10.0
    else:
        touch_score = 4.0

    # Inter-touch intervals & pullback compression
    inter_touch_bars = [
        int(touch_indices[k] - touch_indices[k - 1]) for k in range(1, len(touch_indices))
    ]

    swing_extremes: List[float] = []
    pullback_depths: List[float] = []
    for k, idx in enumerate(touch_indices):
        end_seg = touch_indices[k + 1] if (k + 1) < len(touch_indices) else n
        if end_seg <= idx + 1:
            seg_slice = slice(idx, min(n, idx + 2))
        else:
            seg_slice = slice(idx, end_seg)

        if ptype == "RESISTANCE":
            swing_val = float(np.min(lows[seg_slice]))
            depth = max(0.0, pivot_price - swing_val)
        else:
            swing_val = float(np.max(highs[seg_slice]))
            depth = max(0.0, swing_val - pivot_price)
        swing_extremes.append(round(swing_val, 4))
        pullback_depths.append(round(depth, 4))

    # 2. Pullback Compression / Higher Lows (0-10 pts)
    higher_lows_confirmed = False
    last_depth_atr = round((pullback_depths[-1] / atr_safe), 2) if pullback_depths else round(
        abs(pivot_price - float(np.min(lows[-5:]))) / atr_safe, 2
    )

    if len(pullback_depths) >= 2:
        d_prev, d_last = pullback_depths[-2], pullback_depths[-1]
        s_prev, s_last = swing_extremes[-2], swing_extremes[-1]
        if ptype == "RESISTANCE":
            ascending = s_last > s_prev
        else:
            ascending = s_last < s_prev
        shrinking = d_last < d_prev
        within_tight = d_last <= (1.5 * atr_safe)
        within_mod = d_last <= (2.3 * atr_safe)
        if ascending and shrinking and within_tight:
            pullback_score = 10.0
            higher_lows_confirmed = True
        elif (ascending or shrinking) and within_mod:
            pullback_score = 6.0
            higher_lows_confirmed = bool(ascending)
        elif within_tight:
            pullback_score = 4.0
        else:
            pullback_score = 1.0
    elif len(pullback_depths) == 1:
        pullback_score = 4.0 if last_depth_atr <= 1.5 else (2.0 if last_depth_atr <= 2.3 else 0.0)
    else:
        pullback_score = 2.0 if last_depth_atr <= 1.5 else 0.0

    # 3. Candle Anatomy & Rejection Wicks (0-10 pts)
    wick_ratios: List[float] = []
    clv_values: List[float] = []
    for idx in touch_indices:
        rng = max(highs[idx] - lows[idx], 1e-9)
        if ptype == "RESISTANCE":
            wick = (highs[idx] - max(opens[idx], closes[idx])) / rng
            clv = (closes[idx] - lows[idx]) / rng
        else:
            wick = (min(opens[idx], closes[idx]) - lows[idx]) / rng
            clv = (highs[idx] - closes[idx]) / rng
        wick_ratios.append(float(np.clip(wick, 0.0, 1.0)))
        clv_values.append(float(np.clip(clv, 0.0, 1.0)))

    # Recent 3 bars close-in-range strength
    recent_clvs: List[float] = []
    for j in range(max(0, n - 3), n):
        rng = max(highs[j] - lows[j], 1e-9)
        c_val = (closes[j] - lows[j]) / rng if ptype == "RESISTANCE" else (highs[j] - closes[j]) / rng
        recent_clvs.append(float(np.clip(c_val, 0.0, 1.0)))
    mean_recent_clv = float(np.mean(recent_clvs)) if recent_clvs else 0.5

    if len(wick_ratios) >= 2:
        wick_delta = wick_ratios[-1] - wick_ratios[0]
        if wick_delta < -0.05 and wick_ratios[-1] <= 0.35:
            wick_trend = "SHRINKING"
            wick_pts = 6.0
        elif wick_ratios[-1] < wick_ratios[-2] or wick_ratios[-1] <= 0.25:
            wick_trend = "IMPROVING"
            wick_pts = 4.5
        elif wick_ratios[-1] > 0.50:
            wick_trend = "WIDENING_REJECTION"
            wick_pts = 1.0
        else:
            wick_trend = "FLAT"
            wick_pts = 3.0
    elif len(wick_ratios) == 1:
        wick_trend = "SINGLE_LOW_WICK" if wick_ratios[0] <= 0.25 else "SINGLE_MODERATE"
        wick_pts = 4.0 if wick_ratios[0] <= 0.25 else (2.5 if wick_ratios[0] <= 0.45 else 1.0)
    else:
        wick_trend = "NO_TOUCH_YET"
        wick_pts = 2.0 if mean_recent_clv >= 0.6 else 1.0

    clv_pts = 4.0 if mean_recent_clv >= 0.75 else round(4.0 * (mean_recent_clv / 0.75), 1)
    anatomy_score = round(min(10.0, wick_pts + clv_pts), 1)

    total_a = round(min(30.0, touch_score + pullback_score + anatomy_score), 1)

    # Structural invalidation level
    if ptype == "RESISTANCE":
        ref_low = swing_extremes[-1] if swing_extremes else float(np.min(lows[-5:]))
        raw_inval = ref_low - (0.25 * atr_safe)
        inval = float(np.clip(raw_inval, pivot_price - 2.4 * atr_safe, pivot_price - 0.5 * atr_safe))
    else:
        ref_high = swing_extremes[-1] if swing_extremes else float(np.max(highs[-5:]))
        raw_inval = ref_high + (0.25 * atr_safe)
        inval = float(np.clip(raw_inval, pivot_price + 0.5 * atr_safe, pivot_price + 2.4 * atr_safe))

    touch_points: List[Dict[str, Any]] = []
    dates_arr = df["Date"].values
    vols_arr = np.nan_to_num(df["Volume"].astype(float).values, nan=0.0, posinf=0.0, neginf=0.0)
    for seq_k, (idx, wr) in enumerate(zip(touch_indices, wick_ratios), start=1):
        p_val = float(highs[idx] if ptype == "RESISTANCE" else lows[idx])
        touch_points.append({
            "date": _format_bar_date(dates_arr[idx], timeframe),
            "price": round(p_val, 2),
            "wick_ratio": round(wr, 3),
            "volume": round(float(vols_arr[idx]), 0),
            "label": f"T{seq_k}",
        })

    return {
        "score": total_a,
        "sub_scores": {
            "touch_count": round(touch_score, 1),
            "pullback_compression": round(pullback_score, 1),
            "candle_anatomy": round(anatomy_score, 1),
        },
        "touch_indices": touch_indices,
        "touch_points": touch_points,
        "touch_count": int(touch_count),
        "inter_touch_bars": inter_touch_bars,
        "pullback_depths": pullback_depths,
        "higher_lows_confirmed": bool(higher_lows_confirmed),
        "pullback_compression_atr": float(last_depth_atr),
        "wick_ratio_trend": wick_trend,
        "wick_ratios": [round(w, 3) for w in wick_ratios],
        "recent_clv": round(mean_recent_clv, 3),
        "atr_14": round(atr_14, 4),
        "invalidation_level": round(inval, 2),
    }
