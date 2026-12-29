"""
Gann Quantitative Analysis Engine (W.D. Gann Geometric & Cycle Terminal) - Upgraded v3.0
========================================================================================
Implements institutional W.D. Gann price and time methodologies:
  1. Dual Anchor Detection & Dynamic Gann Box (Square of High and Low, Midpoints, X-Diagonals).
  2. The Second Square: Forward Box Projection Engine (Predictive expansion into next square).
  3. W.D. Gann Mechanical Swing Chart Engine (Minor, 2-Day Intermediate, and 3-Day Main Swings).
  4. Dual Gann Fan (Ascending from Low + Descending from High) with Intersection Cross Nodes.
  5. Square of 9 Numerical Spiral Matrix (81-cell concentric matrix with Cardinal & Fixed cross).
  6. Master Time Cycle Confluence Engine: combining Trading Bar Counts (Gann/Fibonacci numbers),
     Solar Calendar Cycles, and Weekly Square of 52 / Square of 144 cycles.
  7. Three Canonical Squaring Methods: Squaring the Range, Squaring the Low, Squaring the High.
  8. Octave 8ths Grid (0/8 to 8/8) with Confluence Detection.
  9. Gann Pyramiding Trade Playbook (3-tier capital allocation & trailing angle ratchet).
"""

import os
import math
import json
import datetime
import numpy as np
import pandas as pd
import yfinance as yf

try:
    from backend.gann_calibrator import (
        auto_price_scale,
        sq9_degree_from_anchor,
        sq9_price_from_anchor,
        solar_longitude_deg,
        compute_price_time_lock,
        compute_sq9_respect_backtest,
        score_gann_calibrated,
        load_gann_calibration,
    )
except ImportError:
    from gann_calibrator import (
        auto_price_scale,
        sq9_degree_from_anchor,
        sq9_price_from_anchor,
        solar_longitude_deg,
        compute_price_time_lock,
        compute_sq9_respect_backtest,
        score_gann_calibrated,
        load_gann_calibration,
    )

# Fallback liquid core universe (auto-expanded to top 200 liquid DuckDB equities during batch scans)
CORE_GANN_UNIVERSE = [
    "SPY", "QQQ", "NVDA", "AAPL", "MSFT", "AMZN", "META", "GOOGL", "TSLA",
    "AMD", "AVGO", "SMCI", "ARM", "PLTR", "COIN", "NFLX", "OXY", "XYL"
]

_CROSS_ENGINE_CACHE = {"ts": 0.0, "map": {}}


def _load_cross_engine_confluence_map(ttl_sec=120.0):
    """Caches Market Profile VAH/VAL/POC, Naked VPOCs, AVWAPs, and Options Max Pain per ticker."""
    now_ts = datetime.datetime.now().timestamp()
    if _CROSS_ENGINE_CACHE["map"] and (now_ts - _CROSS_ENGINE_CACHE["ts"]) < ttl_sec:
        return _CROSS_ENGINE_CACHE["map"]

    base_dir = os.path.dirname(os.path.abspath(__file__))
    mp_path = os.path.join(base_dir, "data", "market_profile_screener.json")
    out = {}
    if os.path.exists(mp_path):
        try:
            with open(mp_path, "r") as f:
                mp = json.load(f)
            for s in mp.get("stocks") or []:
                sym = str(s.get("ticker", "")).upper().strip()
                if not sym:
                    continue
                levels = []
                lv_sum = s.get("levels_summary") or {}
                for h_key, h_lbl in (("21d", "MP 21D"), ("63d", "MP 63D")):
                    h_obj = lv_sum.get(h_key) or {}
                    for lv_k, lv_tag in (("vah", "VAH"), ("poc", "POC"), ("val", "VAL")):
                        px = h_obj.get(lv_k)
                        if px and float(px) > 0:
                            levels.append({"price": float(px), "tag": f"{h_lbl} {lv_tag}"})
                for nv in (s.get("naked_vpocs") or [])[:2]:
                    if nv.get("price"):
                        levels.append({"price": float(nv["price"]), "tag": "Naked VPOC"})
                for av in (s.get("approaching_avwaps") or [])[:2]:
                    if av.get("price"):
                        levels.append({"price": float(av["price"]), "tag": av.get("label") or "AVWAP"})
                opt = s.get("options_data") or {}
                if opt.get("max_pain"):
                    levels.append({"price": float(opt["max_pain"]), "tag": "Max Pain"})
                tpo_sum = s.get("tpo_summary") or {}
                for w_k, w_tag in (("call_wall", "Call Wall"), ("put_wall", "Put Wall"), ("wtd_avwap", "WTD AVWAP")):
                    if tpo_sum.get(w_k):
                        levels.append({"price": float(tpo_sum[w_k]), "tag": w_tag})
                out[sym] = levels
        except Exception:
            pass

    _CROSS_ENGINE_CACHE["ts"] = now_ts
    _CROSS_ENGINE_CACHE["map"] = out
    return out


def _load_live_rth_overlay():
    """Loads active-session live bars from intraday_live.parquet indexed by upper ticker."""
    base_dir = os.path.dirname(os.path.abspath(__file__))
    live_path = os.path.join(base_dir, "data", "intraday_live.parquet")
    if not os.path.exists(live_path):
        return {}
    try:
        import duckdb
        con = duckdb.connect()
        df = con.execute(f"SELECT Ticker, Open, High, Low, Close, Volume, Timestamp FROM '{live_path}'").df()
        con.close()
        if df is None or df.empty:
            return {}
        ts_utc = pd.to_datetime(df["Timestamp"], utc=True, errors="coerce")
        try:
            import pytz
            et_tz = pytz.timezone("US/Eastern")
            ts_et = ts_utc.dt.tz_convert(et_tz)
            now_et = datetime.datetime.now(et_tz)
            # Active ET date or most recent live date in parquet
            latest_d = ts_et.max().date() if not ts_et.empty else now_et.date()
            if (now_et.date() - latest_d).days > 4:
                return {}
            df = df[ts_et.dt.date == latest_d].copy()
            df["_ts"] = ts_et[ts_et.dt.date == latest_d]
        except Exception:
            df["_ts"] = ts_utc
        if df.empty:
            return {}
        df = df.sort_values("_ts")
        out = {}
        for sym, grp in df.groupby("Ticker"):
            sym_u = str(sym).upper().strip()
            last_row = grp.iloc[-1]
            out[sym_u] = {
                "date": str(last_row["_ts"])[:10],
                "open": float(grp.iloc[0]["Open"]),
                "high": float(grp["High"].astype(float).max()),
                "low": float(grp["Low"].astype(float).min()),
                "close": float(last_row["Close"]),
                "volume": float(grp["Volume"].astype(float).sum()),
            }
        return out
    except Exception:
        return {}


def _apply_live_overlay_to_df(df, live_bar):
    """Applies live intraday RTH OHLC cleanly onto the daily DataFrame without lookahead/duplicate rows."""
    if df is None or df.empty or not live_bar:
        return df
    df = df.copy()
    live_dt = pd.to_datetime(live_bar["date"]).tz_localize(None)
    last_dt = pd.to_datetime(df.iloc[-1]["Date"]).tz_localize(None)
    if live_dt.date() == last_dt.date():
        idx = df.index[-1]
        df.at[idx, "High"] = max(float(df.at[idx, "High"]), live_bar["high"])
        df.at[idx, "Low"] = min(float(df.at[idx, "Low"]), live_bar["low"])
        df.at[idx, "Close"] = live_bar["close"]
        if live_bar["volume"] > 0:
            df.at[idx, "Volume"] = max(float(df.at[idx, "Volume"]), live_bar["volume"])
    elif live_dt.date() > last_dt.date():
        new_row = pd.DataFrame([{
            "Date": live_dt,
            "Open": live_bar["open"],
            "High": live_bar["high"],
            "Low": live_bar["low"],
            "Close": live_bar["close"],
            "Volume": max(1.0, live_bar["volume"]),
        }])
        df = pd.concat([df, new_row], ignore_index=True)
    return df


def _load_batch_ohlcv_duckdb(symbols=None, max_tickers=2000, min_avg_vol=1500000, lookback_days=340):
    """Loads all liquid equities (avg vol >= min_avg_vol) up to max_tickers in ONE DuckDB scan + live RTH overlay."""
    base_dir = os.path.dirname(os.path.abspath(__file__))
    lakehouse_path = os.path.join(base_dir, "data", "daily_ohlcv.parquet")
    if not os.path.exists(lakehouse_path):
        return {}, False

    try:
        import duckdb
        con = duckdb.connect()
        if symbols:
            target_syms = [str(s).upper().strip() for s in symbols if s]
        else:
            top_df = con.execute(
                f"""
                SELECT Ticker
                FROM '{lakehouse_path}'
                GROUP BY Ticker
                HAVING count(*) >= 260 AND avg(Volume) >= {int(min_avg_vol)} AND max(Close) >= 8.0
                ORDER BY avg(Volume) DESC
                LIMIT {int(max_tickers)}
                """
            ).df()
            target_syms = [str(x).upper().strip() for x in top_df["Ticker"].tolist()]

        if not target_syms:
            con.close()
            return {}, False

        ph = ",".join(f"'{t}'" for t in target_syms)
        cutoff = (datetime.datetime.now() - datetime.timedelta(days=int(lookback_days * 1.6))).strftime("%Y-%m-%d")
        raw = con.execute(
            f"""
            SELECT Date, Ticker, Open, High, Low, Close, Volume
            FROM '{lakehouse_path}'
            WHERE Ticker IN ({ph}) AND Date >= '{cutoff}'
            ORDER BY Ticker, Date ASC
            """
        ).df()
        con.close()

        live_map = _load_live_rth_overlay()
        raw["Date"] = pd.to_datetime(raw["Date"]).dt.tz_localize(None)
        dfs = {}
        for sym, grp in raw.groupby("Ticker", sort=False):
            sym_u = str(sym).upper().strip()
            gdf = grp[["Date", "Open", "High", "Low", "Close", "Volume"]].dropna(subset=["Close", "High", "Low"]).tail(lookback_days).reset_index(drop=True)
            if len(gdf) < 30:
                continue
            if sym_u in live_map:
                gdf = _apply_live_overlay_to_df(gdf, live_map[sym_u])
            dfs[sym_u] = gdf
        return dfs, bool(live_map)
    except Exception as e:
        print(f"[Gann Engine] Batch DuckDB load warning: {e}")
        return {}, False

def fetch_ohlcv_from_lakehouse(ticker, lookback_days=320):
    """Attempts to load daily OHLCV from the local Lakehouse parquet database."""
    base_dir = os.path.dirname(os.path.abspath(__file__))
    lakehouse_path = os.path.join(base_dir, 'data', 'daily_ohlcv.parquet')
    if not os.path.exists(lakehouse_path):
        return None
    try:
        import duckdb
        con = duckdb.connect()
        query = f"""
            SELECT date, open, high, low, close, volume 
            FROM '{lakehouse_path}' 
            WHERE ticker = '{ticker.upper()}' 
            ORDER BY date DESC 
            LIMIT {lookback_days}
        """
        df = con.execute(query).df()
        con.close()
        if df is not None and not df.empty and len(df) >= 30:
            col_map = {c: c.capitalize() for c in df.columns}
            df = df.rename(columns=col_map)
            df = df.dropna(subset=['Close', 'High', 'Low']).reset_index(drop=True)
            df = df.sort_values('Date').reset_index(drop=True)
            df['Date'] = pd.to_datetime(df['Date']).dt.tz_localize(None)
            return df[['Date', 'Open', 'High', 'Low', 'Close', 'Volume']].copy()
        return None
    except Exception:
        return None

def fetch_ohlcv_from_yfinance(ticker, lookback_days=320):
    """Fetches high-quality daily OHLCV directly via yfinance as fallback."""
    try:
        t = yf.Ticker(ticker.upper())
        df = t.history(period=f"{max(lookback_days, 180)}d", interval="1d")
        if df is None or len(df) < 25:
            return None
        df = df.reset_index()
        df['Date'] = pd.to_datetime(df['Date']).dt.tz_localize(None)
        df = df.sort_values('Date').reset_index(drop=True)
        return df[['Date', 'Open', 'High', 'Low', 'Close', 'Volume']].copy()
    except Exception:
        return None

def get_stock_data(ticker, lookback_days=350):
    """Loads OHLCV from lakehouse + live RTH overlay if present, otherwise fetches from Yahoo Finance."""
    df = fetch_ohlcv_from_lakehouse(ticker, lookback_days)
    if df is None or len(df) < 30:
        df = fetch_ohlcv_from_yfinance(ticker, lookback_days)
    if df is not None:
        df = df.dropna(subset=['Close', 'High', 'Low']).reset_index(drop=True)
        live_map = _load_live_rth_overlay()
        sym_u = ticker.upper().strip()
        if sym_u in live_map:
            df = _apply_live_overlay_to_df(df, live_map[sym_u])
    return df

def calculate_gann_indicators(df):
    """Enriches OHLCV with vectorized True Range, ATR, 20/50/200 SMAs, and Volume moving averages."""
    if df is None or len(df) < 14:
        return df

    highs = df['High'].to_numpy(dtype=float)
    lows = df['Low'].to_numpy(dtype=float)
    closes = df['Close'].to_numpy(dtype=float)

    tr = np.empty(len(df), dtype=float)
    tr[0] = highs[0] - lows[0]
    if len(df) > 1:
        tr[1:] = np.maximum(
            highs[1:] - lows[1:],
            np.maximum(np.abs(highs[1:] - closes[:-1]), np.abs(lows[1:] - closes[:-1]))
        )
    df['TR'] = tr
    df['ATR20'] = df['TR'].rolling(20, min_periods=5).mean()
    df['SMA20'] = df['Close'].rolling(20, min_periods=5).mean()
    df['SMA50'] = df['Close'].rolling(50, min_periods=10).mean()
    df['SMA200'] = df['Close'].rolling(200, min_periods=20).mean()
    df['VolSMA20'] = df['Volume'].rolling(20, min_periods=5).mean()
    df['RVOL'] = round(df['Volume'] / (df['VolSMA20'] + 1e-6), 2)
    return df

# ==============================================================================
# 1. W.D. GANN MECHANICAL SWING CHART ENGINE (2-DAY & 3-DAY SWINGS)
# ==============================================================================
def compute_gann_mechanical_swings(df, min_bars=2):
    """
    Implements W.D. Gann's classical Mechanical Method for swing identification:
      - Ignores inside bars.
      - Expands on outside bars.
      - Reverses direction only on N consecutive qualifying bars breaking previous range.
      - Identifies confirmed Swing Tops (Resistance) and Swing Bottoms (Support).
    """
    n = len(df)
    if n < 10:
        return {'swings': [], 'current_trend': 'NEUTRAL', 'bars_in_swing': 0, 'swing_change_pct': 0.0}

    highs = df['High'].to_numpy(dtype=float)
    lows = df['Low'].to_numpy(dtype=float)
    closes = df['Close'].to_numpy(dtype=float)
    dates = pd.to_datetime(df['Date']).dt.strftime('%Y-%m-%d').to_numpy()

    swings = []
    cur_dir = 1  # 1 = Up Swing, -1 = Down Swing
    swing_start_price = float(lows[0])
    cur_extreme_idx = 0
    cur_extreme_price = float(highs[0])

    swings.append({
        'idx': 0,
        'date': str(dates[0]),
        'price': swing_start_price,
        'type': 'LOW'
    })

    for i in range(1, n):
        h = float(highs[i])
        l = float(lows[i])

        if cur_dir == 1:
            if h > cur_extreme_price:
                cur_extreme_price = h
                cur_extreme_idx = i
            # 2-bar reversal confirmation down
            if i >= 2 and i >= cur_extreme_idx + min_bars and l < lows[i - 1] and lows[i - 1] < lows[i - 2]:
                swings.append({
                    'idx': cur_extreme_idx,
                    'date': str(dates[cur_extreme_idx]),
                    'price': round(cur_extreme_price, 2),
                    'type': 'HIGH'
                })
                cur_dir = -1
                cur_extreme_price = l
                cur_extreme_idx = i
        else:
            if l < cur_extreme_price:
                cur_extreme_price = l
                cur_extreme_idx = i
            # 2-bar reversal confirmation up
            if i >= 2 and i >= cur_extreme_idx + min_bars and h > highs[i - 1] and highs[i - 1] > highs[i - 2]:
                swings.append({
                    'idx': cur_extreme_idx,
                    'date': str(dates[cur_extreme_idx]),
                    'price': round(cur_extreme_price, 2),
                    'type': 'LOW'
                })
                cur_dir = 1
                cur_extreme_price = h
                cur_extreme_idx = i

    # Active swing tip
    swings.append({
        'idx': cur_extreme_idx,
        'date': str(dates[cur_extreme_idx]),
        'price': round(cur_extreme_price, 2),
        'type': 'HIGH' if cur_dir == 1 else 'LOW',
        'is_active': True
    })

    last_confirmed = swings[-2] if len(swings) >= 2 else swings[0]
    current_close = float(closes[-1])
    bars_in_swing = (n - 1) - cur_extreme_idx
    swing_change_pct = round(((current_close - last_confirmed['price']) / max(0.01, last_confirmed['price'])) * 100.0, 1)
    
    return {
        'swings': swings,
        'current_trend': 'UP' if cur_dir == 1 else 'DOWN',
        'bars_in_swing': bars_in_swing,
        'swing_change_pct': swing_change_pct,
        'last_pivot': last_confirmed,
        'summary': f"Gann Mechanical 2-Day Swing: {'UPTREND (Advancing toward swing top)' if cur_dir == 1 else 'DOWNTREND (Pullback testing swing bottom)'} ({bars_in_swing} bars in swing)."
    }

# ==============================================================================
# 2. DUAL ANCHORS, GANN BOX & THE SECOND SQUARE (FORWARD PROJECTION)
# ==============================================================================
def detect_dual_gann_anchors(df):
    """
    Identifies BOTH the Master Cycle Low and the Master Swing High over a 120-220 bar window.
    Constructs the canonical Gann Box (Square of High and Low) and calibrates scale factor S.
    """
    n = len(df)
    if n < 30:
        return None
    
    lookback = min(n, 220)
    window = df.iloc[-lookback:].copy()
    
    abs_low_idx = int(window['Low'].idxmin())
    abs_high_idx = int(window['High'].idxmax())
    
    abs_low = float(df.iloc[abs_low_idx]['Low'])
    abs_high = float(df.iloc[abs_high_idx]['High'])
    current_close = float(df.iloc[-1]['Close'])
    
    low_bar = df.iloc[abs_low_idx]
    high_bar = df.iloc[abs_high_idx]
    
    elapsed_bars_low = (n - 1) - abs_low_idx
    elapsed_days_low = (df.iloc[-1]['Date'] - low_bar['Date']).days
    
    elapsed_bars_high = (n - 1) - abs_high_idx
    elapsed_days_high = (df.iloc[-1]['Date'] - high_bar['Date']).days
    
    range_height = abs_high - abs_low
    range_pos = (current_close - abs_low) / max(0.01, range_height)
    
    is_primary_low = (range_pos >= 0.35) or (abs_low_idx > abs_high_idx)
    primary_idx = abs_low_idx if is_primary_low else abs_high_idx
    
    # Scale factor S calibration
    atr = float(df.iloc[-1].get('ATR20', 2.0))
    if np.isnan(atr) or atr <= 0:
        atr = max(1.0, current_close * 0.02)
        
    primary_elapsed = elapsed_bars_low if is_primary_low else elapsed_bars_high
    price_travel = abs(current_close - (abs_low if is_primary_low else abs_high))
    
    if primary_elapsed >= 10 and price_travel > 0:
        raw_slope = price_travel / max(1, primary_elapsed)
        candidates = [0.10, 0.20, 0.25, 0.50, 0.75, 1.00, 1.25, 1.50, 2.00, 2.50, 3.00, 4.00, 5.00, 10.0, 20.0]
        scale_factor = min(candidates, key=lambda x: abs(x - raw_slope))
    else:
        scale_factor = max(0.25, round(atr * 0.5, 2))
        
    # Primary Gann Box (Square 1)
    box_start_idx = min(abs_low_idx, abs_high_idx)
    box_end_idx = max(abs_low_idx, abs_high_idx)
    box_bar_width = max(1, abs(abs_high_idx - abs_low_idx))
    box_mid_price = round((abs_high + abs_low) / 2.0, 2)
    box_mid_idx = round((abs_low_idx + abs_high_idx) / 2.0)
    
    gann_box = {
        'box_start_idx': box_start_idx,
        'box_end_idx': box_end_idx,
        'box_bar_width': box_bar_width,
        'low_price': round(abs_low, 2),
        'high_price': round(abs_high, 2),
        'range_height': round(range_height, 2),
        'mid_price': box_mid_price,
        'mid_idx': box_mid_idx,
        'p25_price': round(abs_low + 0.25 * range_height, 2),
        'p75_price': round(abs_low + 0.75 * range_height, 2),
        'is_inside_box': (current_close >= abs_low) and (current_close <= abs_high)
    }
    
    # The Second Square (Forward Box Projection)
    # When price breaks above high_price or reaches mature phase, projects next box forward
    second_square = {
        'is_active': current_close >= (abs_low + 0.75 * range_height),
        'start_idx': box_end_idx,
        'end_idx': box_end_idx + box_bar_width,
        'low_price': round(abs_high, 2),
        'high_price': round(abs_high + range_height, 2),
        'mid_price': round(abs_high + 0.50 * range_height, 2),
        'target_25': round(abs_high + 0.25 * range_height, 2),
        'target_50': round(abs_high + 0.50 * range_height, 2),
        'target_100': round(abs_high + range_height, 2),
        'desc': f"Entering Gann Second Square! Projecting macro expansion targets to ${abs_high + 0.50 * range_height:.2f} (50% Mid) and ${abs_high + range_height:.2f} (100% Orbit)."
    }
    
    return {
        'primary_anchor': {
            'anchor_idx': primary_idx,
            'anchor_date': df.iloc[primary_idx]['Date'].strftime('%Y-%m-%d'),
            'anchor_price': round(abs_low if is_primary_low else abs_high, 2),
            'anchor_type': "MAJOR_LOW" if is_primary_low else "MAJOR_HIGH",
            'is_bullish': is_primary_low,
            'elapsed_bars': primary_elapsed,
            'elapsed_days': elapsed_days_low if is_primary_low else elapsed_days_high,
            'scale_factor': scale_factor,
            'range_height': round(range_height, 2),
            'abs_low': round(abs_low, 2),
            'abs_high': round(abs_high, 2)
        },
        'anchor_low': {
            'idx': abs_low_idx,
            'date': low_bar['Date'].strftime('%Y-%m-%d'),
            'price': round(abs_low, 2),
            'elapsed_bars': elapsed_bars_low,
            'elapsed_days': elapsed_days_low
        },
        'anchor_high': {
            'idx': abs_high_idx,
            'date': high_bar['Date'].strftime('%Y-%m-%d'),
            'price': round(abs_high, 2),
            'elapsed_bars': elapsed_bars_high,
            'elapsed_days': elapsed_days_high
        },
        'gann_box': gann_box,
        'second_square': second_square,
        'scale_factor': scale_factor,
        'range_pos_pct': round(range_pos * 100.0, 1)
    }

# ==============================================================================
# 3. DUAL GANN FAN GEOMETRIC ANGLES & INTERSECTIONS
# ==============================================================================
GANN_ANGLE_SPECS = [
    {'name': '8x1', 'p_mult': 8.0, 't_mult': 1.0, 'deg': 82.5, 'color': '#f43f5e', 'desc': 'Parabolic Thrust'},
    {'name': '4x1', 'p_mult': 4.0, 't_mult': 1.0, 'deg': 75.0, 'color': '#fb7185', 'desc': 'Strong Momentum'},
    {'name': '3x1', 'p_mult': 3.0, 't_mult': 1.0, 'deg': 71.25, 'color': '#f59e0b', 'desc': 'Accelerated Trend'},
    {'name': '2x1', 'p_mult': 2.0, 't_mult': 1.0, 'deg': 63.75, 'color': '#fbbf24', 'desc': 'Strong Trend'},
    {'name': '1x1', 'p_mult': 1.0, 't_mult': 1.0, 'deg': 45.0, 'color': '#10b981', 'desc': 'Master 45° Balance'},
    {'name': '1x2', 'p_mult': 1.0, 't_mult': 2.0, 'deg': 26.25, 'color': '#38bdf8', 'desc': 'Supportive Glide'},
    {'name': '1x3', 'p_mult': 1.0, 't_mult': 3.0, 'deg': 18.75, 'color': '#818cf8', 'desc': 'Moderate Defense'},
    {'name': '1x4', 'p_mult': 1.0, 't_mult': 4.0, 'deg': 15.0, 'color': '#c084fc', 'desc': 'Major Base Support'},
    {'name': '1x8', 'p_mult': 1.0, 't_mult': 8.0, 'deg': 7.5, 'color': '#94a3b8', 'desc': 'Deep Floor Support'}
]

def compute_dual_gann_fan_angles(anchors, current_close, days_ahead=40):
    """
    Computes BOTH Upward Fan (from anchor_low) and Downward Fan (from anchor_high),
    plus calculates geometric intersection points between opposing angles.
    """
    scale = anchors['scale_factor']
    low_info = anchors['anchor_low']
    high_info = anchors['anchor_high']
    
    p_low = low_info['price']
    t_low_bars = max(1, low_info['elapsed_bars'])
    
    p_high = high_info['price']
    t_high_bars = max(1, high_info['elapsed_bars'])
    
    up_angles = []
    active_up_angle = '1x1'
    nearest_up_dist = float('inf')
    above_1x1_up = False
    
    for spec in GANN_ANGLE_SPECS:
        slope = (spec['p_mult'] / spec['t_mult']) * scale
        curr_price = round(p_low + slope * t_low_bars, 2)
        proj_price = round(p_low + slope * (t_low_bars + days_ahead), 2)
        diff = current_close - curr_price
        dist_pct = round((diff / (curr_price + 1e-6)) * 100.0, 2)
        
        if spec['name'] == '1x1':
            above_1x1_up = (current_close >= curr_price)
            
        if abs(dist_pct) < abs(nearest_up_dist):
            nearest_up_dist = dist_pct
            active_up_angle = spec['name']
            
        up_angles.append({
            'name': spec['name'],
            'price': curr_price,
            'projected_ahead': proj_price,
            'slope_daily': round(slope, 3),
            'degrees': spec['deg'],
            'color': spec['color'],
            'dist_pct': dist_pct,
            'status': 'SUPPORT' if current_close >= curr_price else 'RESISTANCE',
            'desc': spec['desc']
        })
        
    down_angles = []
    for spec in GANN_ANGLE_SPECS:
        slope = (spec['p_mult'] / spec['t_mult']) * scale
        curr_price = round(max(1.0, p_high - slope * t_high_bars), 2)
        proj_price = round(max(1.0, p_high - slope * (t_high_bars + days_ahead)), 2)
        diff = current_close - curr_price
        dist_pct = round((diff / (curr_price + 1e-6)) * 100.0, 2)
        
        down_angles.append({
            'name': spec['name'],
            'price': curr_price,
            'projected_ahead': proj_price,
            'slope_daily': round(-slope, 3),
            'degrees': spec['deg'],
            'color': spec['color'],
            'dist_pct': dist_pct,
            'status': 'SUPPORT' if current_close >= curr_price else 'RESISTANCE',
            'desc': f"Descending {spec['name']}"
        })
        
    slope_1x1 = scale
    intersection_nodes = []
    if high_info['idx'] != low_info['idx']:
        delta_bars = high_info['idx'] - low_info['idx']
        t_cross = (p_high - p_low + slope_1x1 * delta_bars) / (2.0 * slope_1x1 + 1e-6)
        p_cross = p_low + slope_1x1 * t_cross
        intersection_nodes.append({
            'name': '1x1 Master Intersection',
            'price': round(p_cross, 2),
            'bar_offset_from_low': round(t_cross, 1),
            'desc': 'Magnetic crossing node of ascending and descending 1x1 rays'
        })
        
    primary_is_low = anchors['primary_anchor']['is_bullish']
    chosen_angles = up_angles if primary_is_low else down_angles
    chosen_active = active_up_angle if primary_is_low else '1x1'
    chosen_above = above_1x1_up if primary_is_low else False
    
    return {
        'up_angles': up_angles,
        'down_angles': down_angles,
        'angles': chosen_angles,
        'active_angle': chosen_active,
        'above_1x1': chosen_above,
        'scale_factor': scale,
        'intersections': intersection_nodes,
        'summary': f"Trading above Master 1x1 Angle ({nearest_up_dist:+.1f}% from {active_up_angle}). Geometric markup dominance." if chosen_above else f"Trading below Master 1x1 Angle ({nearest_up_dist:+.1f}% from {active_up_angle}). Corrective/defensive geometry."
    }

# ==============================================================================
# 4. SQUARE OF 9 NUMERICAL MATRIX (81-CELL SPIRAL TABLE GENERATOR)
# ==============================================================================
def generate_square_of_9_matrix(current_price, anchor_price, price_scale=None, size=9):
    """
    Generates the authentic W.D. Gann Square of 9 Spiral Matrix (81 concentric cells).
    Uses canonical Square of 9 spiral root math (+2.0 in sqrt(P * scale) per 360° ring)
    with price-tier normalization so $13 and $900 stocks share accurate wheel spacing.
    """
    center = size // 2
    int_grid = np.zeros((size, size), dtype=int)
    int_grid[center, center] = 1
    
    moves = [(0, 1), (-1, 0), (0, -1), (1, 0)]  # right, up, left, down
    val = 2
    steps = 1
    m_idx = 0
    r, c = center, center
    
    while val <= size * size:
        for _ in range(2):
            dr, dc = moves[m_idx % 4]
            for _ in range(steps):
                if val > size * size:
                    break
                r += dr
                c += dc
                if 0 <= r < size and 0 <= c < size:
                    int_grid[r, c] = val
                    val += 1
            m_idx += 1
        steps += 1
        
    p_scale = float(price_scale) if (price_scale is not None and price_scale > 0) else auto_price_scale(max(current_price, anchor_price))
    root_base = math.sqrt(max(0.01, anchor_price * p_scale))
    cells = []
    closest_dist = float('inf')
    active_cell = (center, center)
    
    for row in range(size):
        for col in range(size):
            num = int(int_grid[row, col])
            dy = center - row
            dx = col - center
            rad = math.atan2(dx, dy)
            deg = math.degrees(rad)
            if deg < 0:
                deg += 360.0
                
            ring = max(abs(row - center), abs(col - center))
            is_cardinal = (row == center) or (col == center)
            is_fixed = (abs(row - center) == abs(col - center)) and (ring > 0)
            
            # Canonical Square of 9 concentric progression: 8*ring cells advance Δsqrt = +2.0 per orbit
            if ring == 0:
                delta_root = 0.0
            else:
                inner_sq = (2 * ring - 1) ** 2
                pos_in_ring = max(1, num - inner_sq)
                delta_root = (ring - 1) * 2.0 + pos_in_ring * (2.0 / (8.0 * ring))
            cell_price = round(((root_base + delta_root) ** 2) / p_scale, 2)
            dist = abs(cell_price - current_price)
            if dist < closest_dist:
                closest_dist = dist
                active_cell = (row, col)
                
            cells.append({
                'row': row,
                'col': col,
                'num': num,
                'ring': ring,
                'degrees': round(deg, 1),
                'is_cardinal': is_cardinal,
                'is_fixed': is_fixed,
                'axis_name': "0° (N)" if row < center and col == center else
                             "90° (E)" if row == center and col > center else
                             "180° (S)" if row > center and col == center else
                             "270° (W)" if row == center and col < center else
                             "45° (NE)" if row < center and col > center and is_fixed else
                             "135° (SE)" if row > center and col > center and is_fixed else
                             "225° (SW)" if row > center and col < center and is_fixed else
                             "315° (NW)" if row < center and col < center and is_fixed else "",
                'price': cell_price
            })
            
    return {
        'size': size,
        'price_scale': p_scale,
        'anchor_price': round(anchor_price, 2),
        'active_cell': {'row': active_cell[0], 'col': active_cell[1]},
        'cells': cells
    }

# ==============================================================================
# 5. SQUARE OF 9 HARMONIC MATRIX & ASPECT ENGINE
# ==============================================================================
SQ9_ASPECT_SPECS = [
    (0, '0° Conjunction', 'ORIGIN_HARMONIC', 0.00, '#fbbf24'),
    (45, '45° Semi-Square', 'FIXED_CROSS', 0.25, '#38bdf8'),
    (60, '60° Sextile', 'HEXAGON_TRINE', 0.333, '#a855f7'),
    (90, '90° Square', 'CARDINAL_CROSS', 0.50, '#10b981'),
    (120, '120° Trine', 'HEXAGON_TRINE', 0.667, '#ec4899'),
    (135, '135° Sesquisquare', 'FIXED_CROSS', 0.75, '#38bdf8'),
    (180, '180° Opposition', 'POLARITY_REVERSAL', 1.00, '#f43f5e'),
    (225, '225° Tri-Octave', 'FIXED_CROSS', 1.25, '#38bdf8'),
    (240, '240° Trine', 'HEXAGON_TRINE', 1.333, '#ec4899'),
    (270, '270° Square', 'CARDINAL_CROSS', 1.50, '#10b981'),
    (315, '315° Septile', 'FIXED_CROSS', 1.75, '#38bdf8'),
    (360, '360° Full Cycle', 'COMPLETE_ORBIT', 2.00, '#fbbf24')
]

def _match_node_confluence(price, oct_prices, cross_levels):
    """Matches a Gann price node against Octaves, Market Profile, AVWAP, and Options Walls within 1.25%."""
    badges = []
    seen = set()
    for op in oct_prices:
        if op > 0 and abs(price - op) / max(1.0, op) <= 0.0125:
            tag = f"Octave ${op:.0f}"
            if tag not in seen:
                badges.append(tag)
                seen.add(tag)
            break
    for cl in (cross_levels or []):
        cp = float(cl.get("price") or 0.0)
        tag = str(cl.get("tag") or "").strip()
        if cp > 0 and tag and abs(price - cp) / max(1.0, cp) <= 0.0125:
            if tag not in seen:
                badges.append(tag)
                seen.add(tag)
    return {
        "has_confluence": len(badges) > 0,
        "confluence_count": len(badges),
        "confluence_badges": badges[:4],
        "confluence_label": " + ".join(badges[:3]),
    }


def _build_anchor_sq9_targets(anchor_px, current_price, p_scale, oct_prices, cross_levels):
    """Builds non-drifting Pivot-Anchored Square of 9 resistance/support steps surrounding Spot."""
    deg_traveled, orbit_pos = sq9_degree_from_anchor(current_price, anchor_px, p_scale)
    spec_list = list(SQ9_ASPECT_SPECS[1:])
    upside = []
    # Find next 11 aspect stops strictly above current_price anchored to anchor_px
    base_orbit = math.floor(deg_traveled / 360.0) * 360.0
    k_orbit = 0
    while len(upside) < 11 and k_orbit <= 8:
        orb_offset = base_orbit + k_orbit * 360.0
        for deg, name, aspect_type, _, col in spec_list:
            abs_deg = orb_offset + deg
            px = sq9_price_from_anchor(anchor_px, abs_deg, p_scale)
            if px > current_price * 1.003:
                gain_pct = round(((px - current_price) / current_price) * 100.0, 1)
                conf = _match_node_confluence(px, oct_prices, cross_levels)
                upside.append({
                    "deg": deg,
                    "abs_deg": round(abs_deg, 1),
                    "name": name,
                    "price": px,
                    "gain_pct": gain_pct,
                    "type": aspect_type,
                    "color": col,
                    **conf,
                })
                if len(upside) >= 11:
                    break
        k_orbit += 1

    # Fallback if somehow empty
    if not upside:
        for deg, name, aspect_type, _, col in spec_list:
            px = sq9_price_from_anchor(current_price, deg, p_scale)
            conf = _match_node_confluence(px, oct_prices, cross_levels)
            upside.append({
                "deg": deg, "abs_deg": float(deg), "name": name, "price": px,
                "gain_pct": round(((px - current_price) / current_price) * 100.0, 1),
                "type": aspect_type, "color": col, **conf,
            })

    # Supports strictly below current_price along the same anchor spiral
    downside = []
    for k_back in range(0, 6):
        orb_offset = base_orbit - k_back * 360.0
        for deg, name, aspect_type, _, col in reversed(SQ9_ASPECT_SPECS):
            abs_deg = orb_offset + deg
            px = sq9_price_from_anchor(anchor_px, abs_deg, p_scale)
            if 0.5 < px < current_price * 0.997:
                drop_pct = round(abs((current_price - px) / current_price) * 100.0, 1)
                conf = _match_node_confluence(px, oct_prices, cross_levels)
                downside.append({
                    "deg": deg if deg > 0 else 360,
                    "abs_deg": round(abs_deg, 1),
                    "name": name,
                    "price": px,
                    "drop_pct": drop_pct,
                    "type": aspect_type,
                    "color": col,
                    **conf,
                })
                if len(downside) >= 11:
                    break
        if len(downside) >= 11:
            break

    if not downside:
        for deg, name, aspect_type, _, col in spec_list:
            px = sq9_price_from_anchor(current_price, -deg, p_scale)
            conf = _match_node_confluence(px, oct_prices, cross_levels)
            downside.append({
                "deg": deg, "abs_deg": float(-deg), "name": name, "price": px,
                "drop_pct": round(abs((current_price - px) / current_price) * 100.0, 1),
                "type": aspect_type, "color": col, **conf,
            })

    return deg_traveled, orbit_pos, upside, downside


def compute_square_of_9(
    p0,
    current_price,
    octaves=None,
    anchors=None,
    current_date=None,
    swings=None,
    cross_levels=None,
    price_scale_override=None,
    include_full_studio=True,
):
    """
    Upgraded Wheel v4.0 Square of 9 Harmonic Engine:
      - Pivot-Anchored (non-drifting) + Auto-Scaled Square of 9 across 4 Anchor Sets
      - True Astronomical Solar Longitude vs Cycle Elapsed Degree + Price-Time Lock
      - Historical Gann Swing Respect Backtest (% turns on Cardinal/Fixed axes)
      - Cross-Engine Confluence Tags (Market Profile VAH/VAL/POC, Naked VPOC, AVWAP, Options Walls)
      - Wheel Geometry Modes: SQ9, HEXAGON_24 (Wheel of 24), SQ144 (1/8..8/8 Master Cycle)
    """
    p_scale = float(price_scale_override) if (price_scale_override is not None and price_scale_override > 0) else auto_price_scale(max(current_price, p0))
    oct_prices = [e['price'] for e in (octaves or [])]

    deg_traveled, orbit_position, upside_targets, downside_supports = _build_anchor_sq9_targets(
        p0, current_price, p_scale, oct_prices, cross_levels
    )
    root_curr_s = math.sqrt(max(0.01, current_price * p_scale))
    ring_level = max(1, math.ceil((root_curr_s - 1.0) / 2.0))

    # Build 4 selectable Anchor Sets only when full Studio UI is requested
    anchor_sets = {}
    if include_full_studio:
        if anchors:
            low_a = anchors.get('anchor_low') or {}
            high_a = anchors.get('anchor_high') or {}
            if low_a.get('price'):
                d_t, d_o, up_a, dn_a = _build_anchor_sq9_targets(low_a['price'], current_price, p_scale, oct_prices, cross_levels)
                anchor_sets['ANCHOR_LOW'] = {
                    'key': 'ANCHOR_LOW', 'label': 'Anchor Low', 'anchor_price': low_a['price'],
                    'anchor_date': low_a.get('date', ''), 'elapsed_days': low_a.get('elapsed_days', 0),
                    'current_degree': d_o, 'degrees_traveled': d_t,
                    'upside_targets': up_a, 'downside_supports': dn_a,
                }
            if high_a.get('price'):
                d_t, d_o, up_a, dn_a = _build_anchor_sq9_targets(high_a['price'], current_price, p_scale, oct_prices, cross_levels)
                anchor_sets['ANCHOR_HIGH'] = {
                    'key': 'ANCHOR_HIGH', 'label': 'Anchor High', 'anchor_price': high_a['price'],
                    'anchor_date': high_a.get('date', ''), 'elapsed_days': high_a.get('elapsed_days', 0),
                    'current_degree': d_o, 'degrees_traveled': d_t,
                    'upside_targets': up_a, 'downside_supports': dn_a,
                }
        confirmed_sw = [s for s in (swings or []) if not s.get('is_active')]
        if confirmed_sw:
            ls = confirmed_sw[-1]
            d_t, d_o, up_a, dn_a = _build_anchor_sq9_targets(ls['price'], current_price, p_scale, oct_prices, cross_levels)
            anchor_sets['LAST_SWING'] = {
                'key': 'LAST_SWING', 'label': f"Last Swing ({ls.get('type', 'PIVOT')})", 'anchor_price': ls['price'],
                'anchor_date': ls.get('date', ''), 'elapsed_days': 0,
                'current_degree': d_o, 'degrees_traveled': d_t,
                'upside_targets': up_a, 'downside_supports': dn_a,
            }
        # Spot Anchor (traditional immediate spot spiral)
        _, _, spot_up, spot_dn = _build_anchor_sq9_targets(current_price, current_price, p_scale, oct_prices, cross_levels)
        anchor_sets['SPOT'] = {
            'key': 'SPOT', 'label': 'Live Spot', 'anchor_price': round(current_price, 2),
            'anchor_date': str(current_date)[:10] if current_date else '', 'elapsed_days': 0,
            'current_degree': 0.0, 'degrees_traveled': 0.0,
            'upside_targets': spot_up, 'downside_supports': spot_dn,
        }

    next_sq9_res = upside_targets[0]
    major_sq9_res = next((t for t in upside_targets if t['deg'] in (90, 180, 270, 360)), upside_targets[min(2, len(upside_targets) - 1)])
    nearest_sq9_sup = downside_supports[0]

    def _c_dist(a, b):
        d = abs((a % 360.0) - (b % 360.0))
        return 360.0 - d if d > 180.0 else d

    is_cardinal = any(_c_dist(orbit_position, c) <= 8.0 for c in [0, 90, 180, 270])
    is_fixed = any(_c_dist(orbit_position, f) <= 8.0 for f in [45, 135, 225, 315])
    is_trine = any(_c_dist(orbit_position, t) <= 8.0 for t in [60, 120, 240, 300])

    aspect_label = (
        "Cardinal Cross Alignment" if is_cardinal else
        "Fixed Cross Harmonic" if is_fixed else
        "Hexagon Trine Alignment" if is_trine else
        "Orbital Spiral"
    )

    # Dual Coordinate Solar + Cycle Time & Price-Time Lock
    cur_dt = current_date
    if cur_dt is None:
        cur_dt = datetime.datetime.now()
    elif hasattr(cur_dt, 'to_pydatetime'):
        cur_dt = cur_dt.to_pydatetime()
    elif isinstance(cur_dt, str):
        cur_dt = datetime.datetime.strptime(cur_dt[:10], '%Y-%m-%d')

    solar_deg = solar_longitude_deg(cur_dt)
    primary_anchor_obj = (anchors or {}).get('primary_anchor') or {}
    anchor_date_str = primary_anchor_obj.get('anchor_date')
    anchor_solar_deg = solar_longitude_deg(anchor_date_str) if anchor_date_str else solar_deg
    elapsed_days = int(primary_anchor_obj.get('elapsed_days') or 0)
    cycle_time_deg = round(elapsed_days % 360.0, 1)
    price_time_lock = compute_price_time_lock(orbit_position, solar_deg, cycle_time_deg, tol_deg=6.0)

    # Wheel Geometry Modes & Matrix (only built when include_full_studio is True)
    hex_nodes = []
    sq144_nodes = []
    upcoming_turn_dates = []
    if include_full_studio:
        if anchor_date_str:
            anchor_dt_obj = datetime.datetime.strptime(anchor_date_str[:10], '%Y-%m-%d')
            for cyc_d, cyc_lbl in [(30, '30d'), (45, '45d'), (90, '90d'), (120, '120d'), (144, '144d'), (180, '180d'), (270, '270d'), (360, '360d')]:
                t_dt = anchor_dt_obj + datetime.timedelta(days=cyc_d)
                delta_d = (t_dt - cur_dt).days
                if -3 <= delta_d <= 150:
                    upcoming_turn_dates.append({
                        'name': cyc_lbl,
                        'date': t_dt.strftime('%Y-%m-%d'),
                        'short_date': t_dt.strftime('%b %d'),
                        'delta_days': delta_d,
                        'solar_deg': solar_longitude_deg(t_dt),
                        'cycle_deg': cyc_d % 360,
                    })

        for h_deg in range(30, 361, 30):
            h_px = sq9_price_from_anchor(current_price, h_deg, p_scale)
            h_conf = _match_node_confluence(h_px, oct_prices, cross_levels)
            hex_nodes.append({
                'deg': h_deg,
                'name': f"{h_deg}° ({'Hexagon' if h_deg % 60 == 0 else 'Wheel-24'})",
                'price': h_px,
                'gain_pct': round(((h_px - current_price) / current_price) * 100.0, 1),
                **h_conf,
            })

        gbox = (anchors or {}).get('gann_box') or {}
        box_lo = float(gbox.get('low_price') or p0)
        box_rng = float(gbox.get('range_height') or max(1.0, current_price * 0.20))
        for k_i in range(1, 9):
            frac = k_i / 8.0
            deg_eq = int(frac * 360)
            px144 = round(box_lo + frac * box_rng, 2)
            c144 = _match_node_confluence(px144, oct_prices, cross_levels)
            sq144_nodes.append({
                'deg': deg_eq,
                'name': f"{int(k_i * 18)}/144 ({k_i}/8 Box)",
                'price': px144,
                'gain_pct': round(((px144 - current_price) / current_price) * 100.0, 1),
                **c144,
            })

    # Historical Gann Swing Respect Backtest
    respect_proof = compute_sq9_respect_backtest(swings or [], p0, p_scale, angle_tol_deg=9.0)

    # Count total unique confluence tags across visible upside/downside nodes
    all_badges = []
    for n in upside_targets[:6] + downside_supports[:4]:
        for b in (n.get('confluence_badges') or []):
            if b not in all_badges:
                all_badges.append(b)

    matrix_grid = generate_square_of_9_matrix(current_price, p0, price_scale=p_scale, size=9) if include_full_studio else None

    channel_span = max(0.01, next_sq9_res['price'] - nearest_sq9_sup['price'])
    pos_in_channel = round(((current_price - nearest_sq9_sup['price']) / channel_span) * 100.0, 1)

    sr_ladder = {
        'current_price': current_price,
        'r1': {'name': f"R1 ({next_sq9_res['deg']}°)", 'deg': next_sq9_res['deg'], 'price': next_sq9_res['price'], 'gain_pct': next_sq9_res['gain_pct'], 'has_confluence': next_sq9_res['has_confluence']},
        'r2': {'name': f"R2 ({major_sq9_res['deg']}°)", 'deg': major_sq9_res['deg'], 'price': major_sq9_res['price'], 'gain_pct': major_sq9_res['gain_pct'], 'has_confluence': major_sq9_res['has_confluence']},
        'r3': {'name': 'R3 (+2 Nodes)', 'deg': upside_targets[4]['deg'] if len(upside_targets) > 4 else upside_targets[-1]['deg'], 'price': upside_targets[4]['price'] if len(upside_targets) > 4 else upside_targets[-1]['price'], 'gain_pct': upside_targets[4]['gain_pct'] if len(upside_targets) > 4 else upside_targets[-1]['gain_pct']},
        'r4': {'name': 'R4 (+3 Nodes)', 'deg': upside_targets[6]['deg'] if len(upside_targets) > 6 else upside_targets[-1]['deg'], 'price': upside_targets[6]['price'] if len(upside_targets) > 6 else upside_targets[-1]['price'], 'gain_pct': upside_targets[6]['gain_pct'] if len(upside_targets) > 6 else upside_targets[-1]['gain_pct']},
        's1': {'name': f"S1 (-{nearest_sq9_sup['deg']}°)", 'deg': nearest_sq9_sup['deg'], 'price': nearest_sq9_sup['price'], 'drop_pct': abs(nearest_sq9_sup['drop_pct']), 'has_confluence': nearest_sq9_sup['has_confluence']},
        's2': {'name': 'S2 (-2 Nodes)', 'deg': downside_supports[2]['deg'] if len(downside_supports) > 2 else downside_supports[0]['deg'], 'price': downside_supports[2]['price'] if len(downside_supports) > 2 else downside_supports[0]['price'], 'drop_pct': abs(downside_supports[2]['drop_pct']) if len(downside_supports) > 2 else abs(downside_supports[0]['drop_pct']), 'has_confluence': downside_supports[2]['has_confluence'] if len(downside_supports) > 2 else False},
        's3': {'name': 'S3 (-4 Nodes)', 'deg': downside_supports[4]['deg'] if len(downside_supports) > 4 else downside_supports[-1]['deg'], 'price': downside_supports[4]['price'] if len(downside_supports) > 4 else downside_supports[-1]['price'], 'drop_pct': abs(downside_supports[4]['drop_pct']) if len(downside_supports) > 4 else abs(downside_supports[-1]['drop_pct'])},
        's4': {'name': 'S4 (-5 Nodes)', 'deg': downside_supports[5]['deg'] if len(downside_supports) > 5 else downside_supports[-1]['deg'], 'price': downside_supports[5]['price'] if len(downside_supports) > 5 else downside_supports[-1]['price'], 'drop_pct': abs(downside_supports[5]['drop_pct']) if len(downside_supports) > 5 else abs(downside_supports[-1]['drop_pct'])},
        'channel_spread_pct': round(((next_sq9_res['price'] - nearest_sq9_sup['price']) / current_price) * 100.0, 1),
        'channel_position_pct': pos_in_channel,
        'tactical_posture': (
            f"Testing Immediate Resistance R1 (${next_sq9_res['price']:.2f})" if pos_in_channel >= 80 else
            f"Testing Immediate Support S1 (${nearest_sq9_sup['price']:.2f})" if pos_in_channel <= 20 else
            f"In Equilibrium Channel: S1 (${nearest_sq9_sup['price']:.2f}) to R1 (${next_sq9_res['price']:.2f})"
        )
    }

    return {
        'anchor_price': round(p0, 2),
        'price_scale': p_scale,
        'ring_level': ring_level,
        'current_degree': orbit_position,
        'degrees_traveled': deg_traveled,
        'aspect_label': aspect_label,
        'next_target_price': next_sq9_res['price'],
        'next_target_gain': next_sq9_res['gain_pct'],
        'next_target_deg': next_sq9_res['deg'],
        'next_target_name': next_sq9_res['name'],
        'major_target_price': major_sq9_res['price'],
        'major_target_gain': major_sq9_res['gain_pct'],
        'nearest_support_price': nearest_sq9_sup['price'],
        'nearest_support_drop': nearest_sq9_sup['drop_pct'],
        'upside_targets': upside_targets,
        'downside_supports': downside_supports,
        'anchor_sets': anchor_sets,
        'solar_longitude_deg': solar_deg,
        'anchor_solar_deg': anchor_solar_deg,
        'cycle_time_deg': cycle_time_deg,
        'price_time_lock': price_time_lock,
        'upcoming_turn_dates': upcoming_turn_dates[:6],
        'respect_proof': respect_proof,
        'wheel_modes': {
            'SQ9': {'label': 'Square of 9 (Spiral)'},
            'HEXAGON_24': {'label': 'Hexagon / Wheel of 24 (60°/120°)', 'nodes': hex_nodes},
            'SQ144': {'label': 'Square of 144 (Price-Time Box)', 'nodes': sq144_nodes},
        },
        'confluence_count': len(all_badges),
        'top_confluence_badges': all_badges[:4],
        'sr_ladder': sr_ladder,
        'cardinal_aligned': is_cardinal or is_fixed,
        'matrix_grid': matrix_grid,
    }

# ==============================================================================
# 6. MASTER TIME CYCLE CONFLUENCE ENGINE (DAILY + WEEKLY SQUARE OF 52/144)
# ==============================================================================
GANN_CALENDAR_CYCLES = [
    {'days': 30, 'name': '30-Day Cycle', 'type': 'Solar Month', 'weight': 1},
    {'days': 45, 'name': '45-Day Cycle', 'type': '1/8 Solar Year', 'weight': 2},
    {'days': 60, 'name': '60-Day Cycle', 'type': 'Bi-Monthly', 'weight': 1},
    {'days': 90, 'name': '90-Day Cycle', 'type': '1/4 Solar Year (Equinox/Solstice)', 'weight': 3},
    {'days': 91, 'name': '13-Week Quarter', 'type': 'Square of 52 (Quarterly)', 'weight': 2},
    {'days': 120, 'name': '120-Day Cycle', 'type': 'Trine (1/3 Year)', 'weight': 2},
    {'days': 135, 'name': '135-Day Cycle', 'type': '3/8 Solar Year', 'weight': 2},
    {'days': 144, 'name': '144-Day Cycle', 'type': 'Gann Square of 12 (12x12)', 'weight': 3},
    {'days': 180, 'name': '180-Day Cycle', 'type': '1/2 Solar Year (Opposition)', 'weight': 4},
    {'days': 182, 'name': '26-Week Half', 'type': 'Square of 52 (Semi-Annual)', 'weight': 2},
    {'days': 216, 'name': '216-Day Cycle', 'type': '60% Great Year', 'weight': 2},
    {'days': 240, 'name': '240-Day Cycle', 'type': 'Trine (2/3 Year)', 'weight': 2},
    {'days': 270, 'name': '270-Day Cycle', 'type': '3/4 Solar Year', 'weight': 3},
    {'days': 273, 'name': '39-Week Three-Quarter', 'type': 'Square of 52 (3/4 Annual)', 'weight': 2},
    {'days': 360, 'name': '360/365-Day Cycle', 'type': 'Master Annual Solar Orbit', 'weight': 4},
    {'days': 364, 'name': '52-Week Cycle', 'type': 'Master Square of 52 Weeks', 'weight': 4},
    {'days': 504, 'name': '72-Week Cycle', 'type': '1/2 Square of 144 Weeks', 'weight': 3}
]

GANN_TRADING_BAR_COUNTS = [21, 34, 45, 55, 89, 90, 120, 144, 180, 233, 252]

def compute_gann_time_confluence(anchors, current_date):
    """
    Synthesizes Calendar Solar Cycles, Square of 52/144 Weekly Cycles, and Trading Bar Counts.
    Clusters milestones within a +/- 3 day window into high-conviction Time Confluence Clusters.
    """
    primary = anchors['primary_anchor']
    anchor_dt = datetime.datetime.strptime(primary['anchor_date'], '%Y-%m-%d')
    elapsed_cal_days = (current_date - anchor_dt).days
    
    all_events = []
    
    for cycle in GANN_CALENDAR_CYCLES:
        target_dt = anchor_dt + datetime.timedelta(days=cycle['days'])
        delta = (target_dt - current_date).days
        all_events.append({
            'source': 'SOLAR_CALENDAR',
            'name': cycle['name'],
            'type': cycle['type'],
            'weight': cycle['weight'],
            'target_dt': target_dt,
            'target_date_str': target_dt.strftime('%b %d, %Y'),
            'target_day': target_dt.strftime('%A'),
            'delta_days': delta,
            'is_past': delta < 0
        })
        
    for bars in GANN_TRADING_BAR_COUNTS:
        approx_cal_days = int(round(bars * 1.45))
        target_dt = anchor_dt + datetime.timedelta(days=approx_cal_days)
        delta = (target_dt - current_date).days
        all_events.append({
            'source': 'TRADING_BARS',
            'name': f"{bars} Trading Bars",
            'type': 'Gann/Fibonacci Bar Count',
            'weight': 2 if bars in [45, 90, 144, 180] else 1,
            'target_dt': target_dt,
            'target_date_str': target_dt.strftime('%b %d, %Y'),
            'target_day': target_dt.strftime('%A'),
            'delta_days': delta,
            'is_past': delta < 0
        })
        
    future_events = [e for e in all_events if e['delta_days'] >= -1]
    future_events.sort(key=lambda x: x['target_dt'])
    
    clusters = []
    used_indices = set()
    
    for i, ev in enumerate(future_events):
        if i in used_indices:
            continue
        cluster_items = [ev]
        used_indices.add(i)
        
        for j in range(i + 1, len(future_events)):
            if j in used_indices:
                continue
            delta_diff = abs((future_events[j]['target_dt'] - ev['target_dt']).days)
            if delta_diff <= 4:
                cluster_items.append(future_events[j])
                used_indices.add(j)
                
        total_weight = sum(item['weight'] for item in cluster_items)
        cluster_score = min(100, total_weight * 20)
        median_dt = cluster_items[len(cluster_items) // 2]['target_dt']
        median_delta = (median_dt - current_date).days
        
        clusters.append({
            'target_date': median_dt.strftime('%b %d, %Y'),
            'target_day': median_dt.strftime('%A'),
            'delta_days': median_delta,
            'confluence_score': cluster_score,
            'cycle_count': len(cluster_items),
            'converging_cycles': [f"{it['name']} ({it['type']})" for it in cluster_items],
            'description': f"{len(cluster_items)} Sacred Harmonic Cycles Converging. High-velocity inflection window."
        })
        
    clusters.sort(key=lambda x: x['delta_days'])
    next_cluster = clusters[0] if clusters else None
    
    active_window = None
    for c in clusters:
        if abs(c['delta_days']) <= 3:
            active_window = c
            break
            
    milestones = []
    for cycle in GANN_CALENDAR_CYCLES:
        target_dt = anchor_dt + datetime.timedelta(days=cycle['days'])
        delta = (target_dt - current_date).days
        milestones.append({
            'cycle_days': cycle['days'],
            'name': cycle['name'],
            'type': cycle['type'],
            'target_date': target_dt.strftime('%b %d, %Y'),
            'target_day': target_dt.strftime('%A'),
            'full_date': target_dt.strftime('%A, %b %d, %Y'),
            'delta_days': delta,
            'is_past': delta < 0
        })
        
    return {
        'anchor_date': primary['anchor_date'],
        'elapsed_days': elapsed_cal_days,
        'active_window': active_window,
        'next_turn': milestones[0] if milestones else None,
        'next_cluster': next_cluster,
        'confluence_clusters': clusters[:4],
        'milestones': milestones
    }

# ==============================================================================
# 7. THREE SQUARING METHODS & 8THS OCTAVE GRID
# ==============================================================================
def compute_three_squaring_methods_and_octaves(anchors, current_price):
    """
    Evaluates:
      1. Squaring the Range: T_bars approx (High - Low) / Scale
      2. Squaring the Low: T_bars approx Low / ScaleUnit
      3. Squaring the High: T_bars approx High / ScaleUnit
    Plus constructs the full 0/8 to 8/8 Octave grid with 4/8 50% equilibrium.
    """
    gbox = anchors['gann_box']
    abs_low = gbox['low_price']
    abs_high = gbox['high_price']
    rng = gbox['range_height']
    scale = anchors['scale_factor']
    primary = anchors['primary_anchor']
    elapsed_bars = primary['elapsed_bars']
    
    eighths = []
    labels = [
        ('0/8', 0.0, 'Major Cycle Floor (Extreme Support)', '#f43f5e'),
        ('1/8', 0.125, 'Weak Support / Bounce Pivot', '#fb7185'),
        ('2/8', 0.250, 'Quarter Range (Lower Collar)', '#f59e0b'),
        ('3/8', 0.375, 'Sub-Equilibrium Level', '#fbbf24'),
        ('4/8', 0.500, 'Master 50% Balance / Equilibrium', '#10b981'),
        ('5/8', 0.625, 'Upper Midpoint Expansion', '#38bdf8'),
        ('6/8', 0.750, 'Three-Quarter Range (Upper Collar)', '#818cf8'),
        ('7/8', 0.875, 'Overbought Resistance', '#c084fc'),
        ('8/8', 1.000, 'Major Cycle Ceiling (Breakout Pivot)', '#10b981')
    ]
    
    for lbl, frac, role, col in labels:
        p = round(abs_low + frac * rng, 2)
        eighths.append({
            'label': lbl,
            'fraction': frac,
            'price': p,
            'role': role,
            'color': col,
            'is_active': abs(current_price - p) / max(1.0, p) < 0.018
        })
        
    p_fifty = round(abs_low + 0.50 * rng, 2)
    above_50 = current_price >= p_fifty
    
    expected_bars_range = rng / max(0.1, scale)
    ratio_range = round(elapsed_bars / (expected_bars_range + 1e-6), 2)
    is_squared_range = abs(ratio_range - 1.0) <= 0.12 or abs(ratio_range - 2.0) <= 0.12
    
    scale_unit = 10.0 if abs_low >= 100 else 1.0
    expected_bars_low = abs_low / scale_unit
    ratio_low = round(elapsed_bars / (expected_bars_low + 1e-6), 2)
    is_squared_low = abs(ratio_low - 1.0) <= 0.12
    
    is_squared = is_squared_range or is_squared_low
    if is_squared_range:
        status_text = f"Price & Time SQUARED (Range Harmony {ratio_range:.2f}x)! Cycle culmination or explosive thrust imminent."
    elif is_squared_low:
        status_text = f"Time has SQUARED the Cycle Low ({ratio_low:.2f}x)! Structural polar inflection active."
    else:
        status_text = f"Time/Price Squaring Ratio at {ratio_range:.2f}x. Approaching next squaring harmonic."
        
    return {
        'eighths': eighths,
        'fifty_pct_price': p_fifty,
        'above_fifty': above_50,
        'square_ratio': ratio_range,
        'is_squared': is_squared,
        'squaring_range': {'ratio': ratio_range, 'is_squared': is_squared_range},
        'squaring_low': {'ratio': ratio_low, 'is_squared': is_squared_low},
        'squaring_status': status_text
    }

# ==============================================================================
# 8. ENHANCED PLAYBOOK WITH GANN PYRAMIDING MATRIX
# ==============================================================================
def add_trading_days(start_date, num_days):
    """Adds or subtracts trading days (skipping weekends)."""
    if hasattr(start_date, 'to_pydatetime'):
        start_date = start_date.to_pydatetime()
    cur = start_date
    step = 1 if num_days >= 0 else -1
    added = 0
    while added < abs(num_days):
        cur += datetime.timedelta(days=step)
        if cur.weekday() < 5:
            added += 1
    return cur

def classify_enhanced_gann_setup(anchors, fan_info, sq9_info, cycle_info, octave_info, swing_info, current_close, atr, current_date=None):
    """
    Classifies the setup and builds a 3-tier Gann Pyramiding position sizing strategy
    with Price-Time harmonic milestone projections (Target Dates, Days of Week, and Windows).
    """
    if current_date is None:
        current_date = datetime.datetime.now()
    elif hasattr(current_date, 'to_pydatetime'):
        current_date = current_date.to_pydatetime()
    elif isinstance(current_date, str):
        try:
            current_date = datetime.datetime.strptime(current_date[:10], '%Y-%m-%d')
        except Exception:
            current_date = datetime.datetime.now()

    above_1x1 = fan_info['above_1x1']
    active_angle = fan_info['active_angle']
    next_sq9 = sq9_info['next_target_price']
    major_sq9 = sq9_info['major_target_price']
    gain_sq9 = sq9_info['next_target_gain']
    fifty_p = octave_info['fifty_pct_price']
    is_squared = octave_info['is_squared']
    active_window = cycle_info['active_window']
    sec_sq = anchors['second_square']
    swing_trend = swing_info['current_trend']
    
    setup_key = 'sq9_vibration_target'
    setup_name = 'Square of 9 Vibration Target'
    direction = 'BULLISH' if swing_trend == 'UP' else 'BEARISH'
    conviction = 82
    
    if sec_sq['is_active']:
        setup_key = 'second_square_breakout'
        setup_name = 'Gann Second Square Breakout'
        conviction = 96
        direction = 'BULLISH'
        desc = f"Entering the Gann Second Square! Price has absorbed the base high (${anchors['anchor_high']['price']}). Macro targets project toward ${sec_sq['mid_price']} (50% Mid) and ${sec_sq['high_price']} (Full Square expansion)."
    elif is_squared:
        setup_key = 'price_time_squared'
        setup_name = 'Price & Time Squared (T = P)'
        conviction = 94
        direction = 'BULLISH' if above_1x1 else 'BEARISH'
        desc = f"Master Gann Squaring event! Elapsed time has squared price ({octave_info['square_ratio']:.2f}x harmony). Expect explosive momentum thrust toward ${next_sq9:.2f}."
    elif active_window:
        setup_key = 'time_cycle_turn'
        setup_name = f"Time Confluence: {active_window['target_date']}"
        conviction = 90
        direction = 'BULLISH' if above_1x1 else 'NEUTRAL_BULLISH'
        desc = f"Stock is inside an active Master Time Confluence Window ({active_window['target_date']}) with {active_window.get('cycle_count', 2)} harmonics converging."
    elif above_1x1 and active_angle in ['1x1', '2x1', '1x2']:
        setup_key = '1x1_angle_bounce'
        setup_name = 'Master 1x1 Geometric Defense'
        conviction = 88
        direction = 'BULLISH'
        desc = f"Holding firmly above the Master 1x1 (45°) angle. Dynamic geometric support confirms ongoing institutional markup."
    elif abs(current_close - fifty_p) / fifty_p <= 0.025 and octave_info['above_fifty']:
        setup_key = 'gann_50_pct_retest'
        setup_name = 'Gann 4/8 Equilibrium Retest'
        conviction = 85
        direction = 'BULLISH'
        desc = f"Defending the legendary 4/8 (50%) equilibrium price (${fifty_p:.2f}). Holding the upper octave preserves markup posture."
    else:
        desc = f"Navigating Square of 9 harmonics. Currently at {active_angle} angle targeting ${next_sq9:.2f} (+{gain_sq9}%)."
        
    entry = round(current_close, 2)
    stop_loss = round(max(current_close * 0.93, min(fifty_p * 0.985, current_close - 2.0 * atr)), 2)
    risk = max(0.01, entry - stop_loss)
    
    macro_target = round(sq9_info['upside_targets'][7]['price'] if len(sq9_info['upside_targets']) > 7 else next_sq9 * 1.20, 2)
    rr_ratio = round((next_sq9 - entry) / risk, 2) if risk > 0 else 2.5
    
    # -------------------------------------------------------------------------
    # W.D. GANN TIME PROJECTIONS & HARMONIC ROADMAP
    # -------------------------------------------------------------------------
    scale = anchors.get('scale_factor', 1.0)
    if scale <= 0:
        scale = 1.0
        
    dist_1 = max(0.01, abs(next_sq9 - entry))
    dist_2 = max(0.01, abs(major_sq9 - entry))
    dist_m = max(0.01, abs(macro_target - entry))
    
    # Calculate harmonic bar durations using Gann 1x1 slope
    raw_bars_1 = dist_1 / scale
    if fan_info.get('above_1x1', False) and active_angle in ['2x1', '3x1', '4x1']:
        bars_1 = max(3, int(round(raw_bars_1 * 0.65)))
    elif not fan_info.get('above_1x1', True):
        bars_1 = max(5, int(round(raw_bars_1 * 1.35)))
    else:
        bars_1 = max(4, int(round(raw_bars_1)))
        
    raw_bars_2 = dist_2 / scale
    bars_2 = max(bars_1 + 4, int(round(raw_bars_2 * 0.85 if fan_info.get('above_1x1', False) else raw_bars_2 * 1.2)))
    
    raw_bars_m = dist_m / scale
    bars_m = max(bars_2 + 12, int(round(raw_bars_m)))
    
    td_1 = add_trading_days(current_date, bars_1)
    w_start_1 = add_trading_days(td_1, -2)
    w_end_1 = add_trading_days(td_1, 2)
    
    td_2 = add_trading_days(current_date, bars_2)
    w_start_2 = add_trading_days(td_2, -2)
    w_end_2 = add_trading_days(td_2, 2)
    
    td_m = add_trading_days(current_date, bars_m)
    w_start_m = add_trading_days(td_m, -3)
    w_end_m = add_trading_days(td_m, 3)
    
    clusters = cycle_info.get('confluence_clusters', [])
    def get_confluence_note(target_dt, default_name):
        for cl in clusters:
            try:
                cl_dt = datetime.datetime.strptime(cl['target_date'], '%b %d, %Y')
                if abs((cl_dt - target_dt).days) <= 4:
                    return f"{cl['confluence_score']}% Cluster ({cl['converging_cycles'][0]})"
            except Exception:
                pass
        return default_name

    conf_1 = get_confluence_note(td_1, f"{bars_1}-Bar Fibonacci Pivot")
    conf_2 = get_confluence_note(td_2, "Square of 9 90° Cardinal Axis")
    conf_m = get_confluence_note(td_m, "Master Solar Cycle / Full Orbit")
    
    target_1_time = {
        'target_date': td_1.strftime('%b %d, %Y'),
        'target_day': td_1.strftime('%A'),
        'trading_bars': bars_1,
        'calendar_days': (td_1 - current_date).days,
        'window': f"{w_start_1.strftime('%b %d')} – {w_end_1.strftime('%b %d, %Y')}",
        'confluence_cycle': conf_1,
        'timing_rule': f"Gann 1x1 Master Velocity: {bars_1} bars @ ${scale:.2f}/day"
    }
    
    target_2_time = {
        'target_date': td_2.strftime('%b %d, %Y'),
        'target_day': td_2.strftime('%A'),
        'trading_bars': bars_2,
        'calendar_days': (td_2 - current_date).days,
        'window': f"{w_start_2.strftime('%b %d')} – {w_end_2.strftime('%b %d, %Y')}",
        'confluence_cycle': conf_2,
        'timing_rule': f"Square of 9 90° Axis Rotation: {bars_2} bars"
    }
    
    macro_target_time = {
        'target_date': td_m.strftime('%b %d, %Y'),
        'target_day': td_m.strftime('%A'),
        'trading_bars': bars_m,
        'calendar_days': (td_m - current_date).days,
        'window': f"{w_start_m.strftime('%b %d')} – {w_end_m.strftime('%b %d, %Y')}",
        'confluence_cycle': conf_m,
        'timing_rule': f"Master Solar Orbit: {bars_m} bars"
    }
    
    milestone_roadmap = [
        {
            'milestone': f"Target 1: Next Sq9 ({sq9_info['next_target_deg']}°)",
            'price': next_sq9,
            'gain_pct': gain_sq9,
            'target_date': td_1.strftime('%b %d, %Y'),
            'target_day': td_1.strftime('%A'),
            'window': f"{w_start_1.strftime('%b %d')} – {w_end_1.strftime('%b %d, %Y')}",
            'bars': bars_1,
            'confluence_cycle': conf_1,
            'gann_rule': f"1x1 Master Velocity: {bars_1} bars @ ${scale:.2f}/day"
        },
        {
            'milestone': 'Target 2: 90° Major Square',
            'price': major_sq9,
            'gain_pct': round((major_sq9 - entry) / entry * 100, 1),
            'target_date': td_2.strftime('%b %d, %Y'),
            'target_day': td_2.strftime('%A'),
            'window': f"{w_start_2.strftime('%b %d')} – {w_end_2.strftime('%b %d, %Y')}",
            'bars': bars_2,
            'confluence_cycle': conf_2,
            'gann_rule': f"Square of 9 Cardinal Cross: {bars_2} bars"
        },
        {
            'milestone': 'Macro Target: 360° Orbit / Expansion',
            'price': macro_target,
            'gain_pct': round((macro_target - entry) / entry * 100, 1),
            'target_date': td_m.strftime('%b %d, %Y'),
            'target_day': td_m.strftime('%A'),
            'window': f"{w_start_m.strftime('%b %d')} – {w_end_m.strftime('%b %d, %Y')}",
            'bars': bars_m,
            'confluence_cycle': conf_m,
            'gann_rule': f"Master Solar Cycle: {bars_m} bars"
        }
    ]
    
    pyramiding_plan = [
        {
            'tier': 'Tier 1: Core Allocation (50%)',
            'entry_trigger': f"Current Level (${entry:.2f}) on 1x1 Angle confirmation",
            'stop_loss': f"${stop_loss:.2f}",
            'capital_alloc': '50% Initial Position',
            'timing': 'Immediate Execution (Active Cycle Phase)',
            'target_date': 'Active Now'
        },
        {
            'tier': 'Tier 2: First Pyramid Add (30%)',
            'entry_trigger': f"Breakout above +45° Semi-Square (${next_sq9:.2f})",
            'stop_loss': f"Ratchet stop to ${entry:.2f} (Breakeven)",
            'capital_alloc': '30% Additional Size',
            'timing': f"Est. {td_1.strftime('%b %d, %Y')} ({td_1.strftime('%A')})",
            'target_date': f"~{bars_1} Trading Bars"
        },
        {
            'tier': 'Tier 3: Final Runner Add (20%)',
            'entry_trigger': f"Expansion through 90° Major Square (${major_sq9:.2f})",
            'stop_loss': f"Trail along 1x1 Master Angle (${next_sq9 * 0.98:.2f})",
            'capital_alloc': '20% Final Size',
            'timing': f"Est. {td_2.strftime('%b %d, %Y')} ({td_2.strftime('%A')})",
            'target_date': f"~{bars_2} Trading Bars"
        }
    ]
    
    return {
        'setup_key': setup_key,
        'setup_name': setup_name,
        'direction': direction,
        'conviction': conviction,
        'entry': entry,
        'stop_loss': stop_loss,
        'target_1': next_sq9,
        'target_1_label': f"Next Sq9 ({sq9_info['next_target_deg']}°)",
        'target_1_time': target_1_time,
        'target_2': major_sq9,
        'target_2_label': '90° Major Square',
        'target_2_time': target_2_time,
        'macro_target': macro_target,
        'macro_target_label': '360° Full Orbit',
        'macro_target_time': macro_target_time,
        'risk_reward': max(1.5, rr_ratio),
        'description': desc,
        'pyramiding_plan': pyramiding_plan,
        'milestone_roadmap': milestone_roadmap,
        'timing_summary': f"Targets project across {bars_1} to {bars_m} trading bars ({td_1.strftime('%b %d')} to {td_m.strftime('%b %d, %Y')}) harmonized with Gann Master Cycles."
    }

# ==============================================================================
# 9. HIGH PRECISION CHART SERIALIZER (WITH GANN SWINGS & SECOND SQUARE)
# ==============================================================================
def generate_annotated_gann_chart(df, anchors, fan_info, sq9_info, cycle_info, octave_info, swing_info, limit_bars=260):
    """
    Serializes complete geometric overlays:
      - Candles & RVOL
      - Dual Anchors & Gann Box coordinates
      - Second Square Forward Box coordinates
      - Gann Mechanical Swing Line (stepped zigzag)
      - Upward & Downward Gann Fan rays
      - Square of 9 levels with confluence tags
      - Time Confluence Cluster Bands
      - 8ths Octaves
    """
    if df is None or len(df) == 0:
        return {'candles': [], 'fan_rays': [], 'sq9_levels': [], 'time_cycle_lines': [], 'octaves': []}
        
    if len(df) > limit_bars:
        df = df.iloc[-limit_bars:].reset_index(drop=True)
        
    candles = []
    for i, row in df.iterrows():
        d_str = row['Date'].strftime('%Y-%m-%d') if hasattr(row['Date'], 'strftime') else str(row['Date'])[:10]
        candles.append({
            'date': d_str,
            'open': round(float(row['Open']), 2),
            'high': round(float(row['High']), 2),
            'low': round(float(row['Low']), 2),
            'close': round(float(row['Close']), 2),
            'volume': int(row['Volume']),
            'rvol': round(float(row.get('RVOL', 1.0)), 2),
            'atr': round(float(row.get('ATR20', 1.5)), 2)
        })
        
    primary = anchors['primary_anchor']
    anchor_idx_trimmed = max(0, len(df) - 1 - primary['elapsed_bars'])
    low_idx_trimmed = max(0, len(df) - 1 - anchors['anchor_low']['elapsed_bars'])
    high_idx_trimmed = max(0, len(df) - 1 - anchors['anchor_high']['elapsed_bars'])
    
    # Upward Fan Rays (from Low)
    fan_rays = []
    for ang in fan_info['up_angles']:
        if ang['name'] in ['1x4', '1x2', '1x1', '2x1', '4x1']:
            fan_rays.append({
                'name': ang['name'],
                'type': 'UPWARD',
                'start_idx': low_idx_trimmed,
                'start_price': anchors['anchor_low']['price'],
                'end_idx': len(df) - 1,
                'end_price': ang['price'],
                'projected_price': ang['projected_ahead'],
                'degrees': ang['degrees'],
                'color': ang['color']
            })
            
    # Downward Fan Rays (from High)
    down_rays = []
    for ang in fan_info['down_angles']:
        if ang['name'] in ['1x4', '1x2', '1x1', '2x1', '4x1']:
            down_rays.append({
                'name': ang['name'],
                'type': 'DOWNWARD',
                'start_idx': high_idx_trimmed,
                'start_price': anchors['anchor_high']['price'],
                'end_idx': len(df) - 1,
                'end_price': ang['price'],
                'projected_price': ang['projected_ahead'],
                'degrees': ang['degrees'],
                'color': '#f43f5e' if ang['name'] in ['1x1', '2x1'] else '#fb7185'
            })
            
    # Square of 9 levels (Harmonic Resistance & Support Ladder)
    sq9_levels = []
    r_map = {45: 'R1', 90: 'R2', 135: 'R3', 180: 'R4', 225: 'R5', 270: 'R6'}
    for t in sq9_info['upside_targets'][:5]:
        r_tag = r_map.get(t['deg'], f"R ({t['deg']}°)")
        sq9_levels.append({
            'deg': t['deg'],
            'name': f"{r_tag} ({t['deg']}°)",
            'full_name': t['name'],
            'price': t['price'],
            'gain_pct': t['gain_pct'],
            'type': 'RESISTANCE',
            'color': '#10b981' if t['deg'] in [90, 180, 270, 360] else '#34d399',
            'has_confluence': t['has_confluence'],
            'confluence_label': t.get('confluence_label', '')
        })
    s_map = {45: 'S1', 90: 'S2', 135: 'S3', 180: 'S4', 225: 'S5', 270: 'S6'}
    for s in sq9_info['downside_supports'][:4]:
        s_tag = s_map.get(s['deg'], f"S ({s['deg']}°)")
        sq9_levels.append({
            'deg': s['deg'],
            'name': f"{s_tag} ({s['deg']}°)",
            'full_name': s['name'],
            'price': s['price'],
            'drop_pct': s['drop_pct'],
            'type': 'SUPPORT',
            'color': '#f43f5e' if s['deg'] in [90, 180, 270, 360] else '#fb7185',
            'has_confluence': s.get('has_confluence', False),
            'confluence_label': s.get('confluence_label', '')
        })
        
    # Time Cycle Lines
    anchor_dt = datetime.datetime.strptime(primary['anchor_date'], '%Y-%m-%d')
    date_to_idx = {c['date']: idx for idx, c in enumerate(candles)}
    time_cycle_lines = []
    
    for cycle in GANN_CALENDAR_CYCLES:
        target_dt = anchor_dt + datetime.timedelta(days=cycle['days'])
        target_str = target_dt.strftime('%Y-%m-%d')
        if target_str in date_to_idx:
            time_cycle_lines.append({
                'index': date_to_idx[target_str],
                'date': target_str,
                'name': cycle['name'],
                'type': cycle['type']
            })
            
    time_confluence_bands = []
    for cl in cycle_info.get('confluence_clusters', []):
        target_str = datetime.datetime.strptime(cl['target_date'], '%b %d, %Y').strftime('%Y-%m-%d')
        if target_str in date_to_idx:
            time_confluence_bands.append({
                'center_idx': date_to_idx[target_str],
                'date': target_str,
                'score': cl['confluence_score'],
                'cycles': cl['converging_cycles']
            })
            
    gann_box = anchors['gann_box']
    box_overlay = {
        'start_idx': min(low_idx_trimmed, high_idx_trimmed),
        'end_idx': max(low_idx_trimmed, high_idx_trimmed),
        'low_price': gann_box['low_price'],
        'high_price': gann_box['high_price'],
        'mid_price': gann_box['mid_price'],
        'p25_price': gann_box['p25_price'],
        'p75_price': gann_box['p75_price'],
        'low_idx': low_idx_trimmed,
        'high_idx': high_idx_trimmed
    }
    
    # Second Square Forward Box Overlay
    sec_sq = anchors['second_square']
    second_square_overlay = {
        'is_active': sec_sq['is_active'],
        'start_idx': box_overlay['end_idx'],
        'end_idx': min(len(df) - 1 + 20, box_overlay['end_idx'] + gann_box['box_bar_width']),
        'low_price': sec_sq['low_price'],
        'high_price': sec_sq['high_price'],
        'mid_price': sec_sq['mid_price'],
        'target_25': sec_sq['target_25'],
        'target_50': sec_sq['target_50'],
        'target_100': sec_sq['target_100']
    }
    
    # Remap Gann Swings to trimmed candles
    swing_points = []
    for s in swing_info.get('swings', []):
        if s['date'] in date_to_idx:
            swing_points.append({
                'idx': date_to_idx[s['date']],
                'date': s['date'],
                'price': s['price'],
                'type': s['type'],
                'is_active': s.get('is_active', False)
            })
            
    return {
        'candles': candles,
        'anchor': primary,
        'anchor_low': {**anchors['anchor_low'], 'trimmed_idx': low_idx_trimmed},
        'anchor_high': {**anchors['anchor_high'], 'trimmed_idx': high_idx_trimmed},
        'gann_box': box_overlay,
        'second_square': second_square_overlay,
        'gann_swings': swing_points,
        'fan_rays': fan_rays,
        'down_rays': down_rays,
        'sq9_levels': sq9_levels,
        'time_cycle_lines': time_cycle_lines,
        'time_confluence_bands': time_confluence_bands,
        'octaves': octave_info['eighths']
    }

# ==============================================================================
# 10. PUBLIC API EXPORTS
# ==============================================================================
def _analyze_gann_from_df(ticker, df, lookback_bars=260, live_rth_applied=False, cross_map=None, cal_params=None):
    """Shared quantitative W.D. Gann pipeline used identically for single stock detail & 200-stock screener."""
    if df is None or len(df) < 30:
        return {'error': f"Insufficient historical data to construct Gann geometry for {ticker}."}

    sym_u = ticker.upper().strip()
    df = calculate_gann_indicators(df)
    last_row = df.iloc[-1]
    current_close = float(last_row['Close'])
    atr = float(last_row.get('ATR20', 2.0))
    if np.isnan(atr) or atr <= 0:
        atr = max(0.5, current_close * 0.02)
    current_date = last_row['Date']
    sma50 = float(last_row.get('SMA50', current_close)) if not pd.isna(last_row.get('SMA50')) else current_close
    sma200 = float(last_row.get('SMA200', current_close)) if not pd.isna(last_row.get('SMA200')) else current_close
    rvol = float(last_row.get('RVOL', 1.0)) if not pd.isna(last_row.get('RVOL')) else 1.0

    anchors = detect_dual_gann_anchors(df)
    if not anchors:
        return {'error': f"Could not establish Gann dual anchors for {ticker}."}

    primary = anchors['primary_anchor']
    fan_info = compute_dual_gann_fan_angles(anchors, current_close)
    octave_info = compute_three_squaring_methods_and_octaves(anchors, current_close)
    swing_info = compute_gann_mechanical_swings(df, min_bars=2)
    c_levels = (cross_map if cross_map is not None else _load_cross_engine_confluence_map()).get(sym_u, [])

    sq9_info = compute_square_of_9(
        primary['anchor_price'],
        current_close,
        octaves=octave_info['eighths'],
        anchors=anchors,
        current_date=current_date,
        swings=swing_info.get('swings', []),
        cross_levels=c_levels,
        include_full_studio=(lookback_bars > 0),
    )
    cycle_info = compute_gann_time_confluence(anchors, current_date)
    playbook = classify_enhanced_gann_setup(
        anchors, fan_info, sq9_info, cycle_info, octave_info, swing_info, current_close, atr, current_date=current_date
    )

    resp_proof = sq9_info.get('respect_proof') or {}
    pt_lock = sq9_info.get('price_time_lock') or {}
    cal_res = score_gann_calibrated({
        'above_1x1': fan_info['above_1x1'],
        'gann_swing_up': (swing_info['current_trend'] == 'UP'),
        'above_sma50': (current_close >= sma50),
        'above_sma200': (current_close >= sma200),
        'respect_score': resp_proof.get('respect_score', 50.0),
        'price_time_locked': bool(pt_lock.get('is_locked')),
        'at_cardinal_fixed': bool(sq9_info.get('cardinal_aligned')),
        'confluence_count': int(sq9_info.get('confluence_count', 0)),
        'second_square_active': bool(anchors['second_square'].get('is_active')),
        'is_squared': bool(octave_info.get('is_squared')),
        'active_time_cluster': bool(cycle_info.get('active_window')),
        'rvol': rvol,
    }, params=cal_params)

    chart_data = generate_annotated_gann_chart(
        df, anchors, fan_info, sq9_info, cycle_info, octave_info, swing_info, limit_bars=lookback_bars
    ) if lookback_bars > 0 else None

    return {
        'ticker': sym_u,
        'current_price': round(current_close, 2),
        'live_rth_applied': bool(live_rth_applied),
        'anchors': anchors,
        'anchor': primary,
        'gann_box': anchors['gann_box'],
        'second_square': anchors['second_square'],
        'fan_angles': fan_info,
        'square_of_9': sq9_info,
        'time_cycles': cycle_info,
        'octaves_and_squaring': octave_info,
        'gann_swings': swing_info,
        'calibrated': cal_res,
        'playbook': playbook,
        'chart_data': chart_data
    }


def get_detailed_stock_gann(ticker, lookback_bars=260):
    """Complete quantitative W.D. Gann analysis suite for a single stock."""
    df = get_stock_data(ticker, lookback_days=350)
    live_map = _load_live_rth_overlay()
    cal_data = load_gann_calibration()
    return _analyze_gann_from_df(
        ticker,
        df,
        lookback_bars=lookback_bars,
        live_rth_applied=(ticker.upper().strip() in live_map),
        cross_map=_load_cross_engine_confluence_map(),
        cal_params=cal_data.get('deployed_params'),
    )


DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data')
GANN_CACHE_FILE = os.path.join(DATA_DIR, 'gann_screener.json')

def run_gann_screener(symbols=None, force_refresh=False, max_tickers=2000, min_avg_vol=1500000):
    """
    Scans all liquid equities (avg vol >= 1.5M, ~1,735 stocks) via batch DuckDB + live RTH overlay.
    """
    if not force_refresh and not symbols and os.path.exists(GANN_CACHE_FILE):
        try:
            mtime = os.path.getmtime(GANN_CACHE_FILE)
            if (datetime.datetime.now().timestamp() - mtime) < 1800:
                with open(GANN_CACHE_FILE, 'r') as f:
                    cached = json.load(f)
                if (cached.get('posture') or {}).get('total_scanned', 0) >= 500:
                    return cached
        except Exception:
            pass

    dfs_map, live_active = _load_batch_ohlcv_duckdb(symbols=symbols, max_tickers=max_tickers, min_avg_vol=min_avg_vol, lookback_days=340)
    if not dfs_map:
        for sym in (symbols or CORE_GANN_UNIVERSE):
            d_single = get_stock_data(sym, lookback_days=340)
            if d_single is not None and len(d_single) >= 30:
                dfs_map[sym.upper()] = d_single

    live_map = _load_live_rth_overlay() if live_active else {}
    cross_map = _load_cross_engine_confluence_map()
    cal_data = load_gann_calibration()
    cal_params = cal_data.get('deployed_params')

    results = []
    bullish_1x1_count = 0
    squared_count = 0
    active_time_window_count = 0
    sq9_target_count = 0
    confluence_window_count = 0
    second_square_count = 0
    swing_uptrend_count = 0
    price_time_lock_count = 0
    high_respect_count = 0
    confluence_magnet_count = 0

    for sym, df_sym in dfs_map.items():
        try:
            res = _analyze_gann_from_df(
                sym,
                df_sym,
                lookback_bars=0,
                live_rth_applied=(sym in live_map),
                cross_map=cross_map,
                cal_params=cal_params,
            )
            if 'error' in res:
                continue

            pb = res['playbook']
            fan = res['fan_angles']
            sq9 = res['square_of_9']
            tc = res['time_cycles']
            octv = res['octaves_and_squaring']
            sw = res['gann_swings']
            sec_sq = res['second_square']
            cal_res = res['calibrated']
            resp = sq9.get('respect_proof') or {}
            pt_lock = sq9.get('price_time_lock') or {}

            if fan['above_1x1']:
                bullish_1x1_count += 1
            if octv['is_squared']:
                squared_count += 1
            if tc.get('active_window'):
                active_time_window_count += 1
            if tc.get('next_cluster') and tc['next_cluster']['delta_days'] <= 7:
                confluence_window_count += 1
            if sq9['cardinal_aligned']:
                sq9_target_count += 1
            if sec_sq['is_active']:
                second_square_count += 1
            if sw['current_trend'] == 'UP':
                swing_uptrend_count += 1
            if pt_lock.get('is_locked'):
                price_time_lock_count += 1
            if float(resp.get('respect_score') or 0) >= 60.0:
                high_respect_count += 1
            if int(sq9.get('confluence_count') or 0) > 0:
                confluence_magnet_count += 1

            next_turn_str = tc['milestones'][0]['target_date'] if tc['milestones'] else 'N/A'
            next_cycle_str = tc['milestones'][0]['name'] if tc['milestones'] else 'N/A'

            results.append({
                'ticker': sym,
                'current_price': res['current_price'],
                'live_rth_applied': res['live_rth_applied'],
                'setup_name': pb['setup_name'],
                'setup_key': pb['setup_key'],
                'direction': pb['direction'],
                'conviction': pb['conviction'],
                'calibrated_score': cal_res['calibrated_score'],
                'calibrated_tier': cal_res['calibrated_tier'],
                'passed_gates': cal_res['passed_gates'],
                'active_angle': fan['active_angle'],
                'above_1x1': fan['above_1x1'],
                'gann_swing_trend': sw['current_trend'],
                'second_square_active': sec_sq['is_active'],
                'current_sq9_degree': sq9['current_degree'],
                'price_scale': sq9.get('price_scale', 1.0),
                'solar_longitude_deg': sq9.get('solar_longitude_deg'),
                'price_time_locked': bool(pt_lock.get('is_locked')),
                'price_time_lock_label': pt_lock.get('label', ''),
                'respect_score': resp.get('respect_score', 50.0),
                'respect_tier': resp.get('respect_tier', 'MODERATE'),
                'respect_hits': resp.get('hits_count', 0),
                'respect_total': resp.get('total_swings', 0),
                'confluence_count': sq9.get('confluence_count', 0),
                'top_confluence_badges': sq9.get('top_confluence_badges', []),
                'aspect_label': sq9.get('aspect_label', 'Orbital Spiral'),
                'next_sq9_target': sq9['next_target_price'],
                'next_sq9_gain': sq9['next_target_gain'],
                'nearest_sq9_support': sq9['nearest_support_price'],
                'nearest_sq9_support_drop': sq9['nearest_support_drop'],
                'gann_sr_summary': sq9.get('sr_ladder', {}),
                'next_time_turn': next_turn_str,
                'next_time_cycle': next_cycle_str,
                'next_confluence_cluster': tc.get('next_cluster'),
                'is_squared': octv['is_squared'],
                'squaring_ratio': octv['square_ratio'],
                'entry': pb['entry'],
                'stop_loss': pb['stop_loss'],
                'target_1': pb['target_1'],
                'risk_reward': pb['risk_reward']
            })
        except Exception:
            continue

    results.sort(key=lambda x: (x['calibrated_score'], x['conviction']), reverse=True)
    total_scanned = len(results)

    posture = {
        'total_scanned': total_scanned,
        'live_rth_active': bool(live_active),
        'bullish_1x1_count': bullish_1x1_count,
        'bullish_1x1_pct': round((bullish_1x1_count / max(1, total_scanned)) * 100.0, 1),
        'squared_count': squared_count,
        'active_time_window_count': active_time_window_count,
        'confluence_window_count': confluence_window_count,
        'second_square_count': second_square_count,
        'swing_uptrend_count': swing_uptrend_count,
        'sq9_target_count': sq9_target_count,
        'price_time_lock_count': price_time_lock_count,
        'high_respect_count': high_respect_count,
        'confluence_magnet_count': confluence_magnet_count,
        'oos_summary': cal_data.get('oos_summary'),
        'primary_regime': "Geometric Markup Dominance" if (bullish_1x1_count / max(1, total_scanned)) >= 0.60 else "Cycle Transition & Defense"
    }

    payload = {
        'last_updated': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'posture': posture,
        'stocks': results
    }

    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(GANN_CACHE_FILE, 'w') as f:
            json.dump(payload, f, indent=2)
    except Exception as e:
        print(f"[Gann Engine] Cache save warning: {e}")

    return payload

if __name__ == '__main__':
    print("Testing upgraded Gann Engine v3.0...")
    run_gann_screener(force_refresh=True)
    print("Gann Screener cache updated successfully.")
