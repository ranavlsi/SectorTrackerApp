#!/usr/bin/env python3
"""
Wyckoff Method Screener & Interactive Analysis Engine
=====================================================
Analyzes institutional accumulation & distribution footprints using Richard Wyckoff's 
Three Fundamental Laws:
  1. Law of Supply and Demand (Volume Spread Analysis & CLV)
  2. Law of Cause and Effect (Dynamic Base Duration & Point & Figure Projection)
  3. Law of Effort vs. Result (Volume Spread Analysis - VSA)

Detects structural Wyckoff phases and actionable setups:
  - Phase C: Springs (Type 1, 2, 3) & Shakeouts
  - Phase D: Sign of Strength (SOS) & Jump Across The Creek (JAC)
  - Phase D: Last Point of Support (LPS) / Back-Up (BU)
  - Phase B->C: Supply Absorption at Resistance
  - Phase C/D (Distribution): Upthrust After Distribution (UTAD) & Sign of Weakness (SOW)
"""

import os
import sys
import json
import time
import datetime
import math
import numpy as np
import pandas as pd
import duckdb

# Optional fallback
try:
    import yfinance as yf
except ImportError:
    yf = None

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(CURRENT_DIR)
LAKEHOUSE_PATH = os.path.join(CURRENT_DIR, 'data', 'daily_ohlcv.parquet')
DATA_DIR = os.path.join(CURRENT_DIR, 'data')
CACHE_FILE = os.path.join(DATA_DIR, 'wyckoff_screener.json')

MIN_MARKET_CAP_USD = 2_000_000_000
MIN_AVG_DAILY_VOL = 2_000_000
CACHE_SCHEMA_VERSION = 5

try:
    from market_cap_utils import fetch_and_cache_market_caps
except Exception:
    try:
        from backend.market_cap_utils import fetch_and_cache_market_caps
    except Exception:
        fetch_and_cache_market_caps = None


def _sanitize_json(obj):
    """Recursively convert numpy scalars and replace NaN/Inf with None for strict JSON serialization."""
    if obj is None:
        return None
    if isinstance(obj, bool):
        return obj
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    if isinstance(obj, (int, np.integer)):
        return int(obj)
    if isinstance(obj, (float, np.floating)):
        v = float(obj)
        if math.isnan(v) or math.isinf(v):
            return None
        return v
    if isinstance(obj, dict):
        return {str(k): _sanitize_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_sanitize_json(v) for v in obj]
    return obj

# Liquid tickers for the universe scan
CORE_UNIVERSE = [
    "NVDA", "AAPL", "MSFT", "AMZN", "GOOGL", "META", "TSLA", "AMD", "AVGO", "SMCI",
    "ARM", "PLTR", "COIN", "MSTR", "NFLX", "UBER", "CRWD", "PANW", "SNOW", "DDOG",
    "APP", "NOW", "SHOP", "NET", "PATH", "ORCL", "CRM", "INTC", "QCOM", "MU",
    "AMAT", "LRCX", "KLAC", "MRVL", "TSM", "ASML", "GFS", "ON", "MPWR", "TXN",
    "JPM", "GS", "MS", "BAC", "WFC", "V", "MA", "AXP", "BLK", "SCHW",
    "LLY", "NVO", "UNH", "ISRG", "VRTX", "REGN", "BIIB", "MRK", "ABBV", "PFE",
    "XOM", "CVX", "COP", "SLB", "EOG", "OXY", "HAL", "MPC", "PSX", "VLO",
    "CAT", "DE", "GE", "HON", "BA", "LMT", "RTX", "NOC", "GD", "ETN",
    "COST", "WMT", "TGT", "HD", "LOW", "TJX", "ROST", "NKE", "SBUX", "CMG",
    "DIS", "BKNG", "ABNB", "MAR", "HLT", "RCL", "CCL", "LVS", "WYNN", "DKNG",
    "FCX", "NEM", "SCCO", "AA", "CLF", "STLD", "NUE", "X", "ALB", "SQM",
    "SOFI", "HOOD", "SPY", "QQQ", "IWM", "SMH", "XBI", "XLE", "XLF", "XLK", "XLI", "XLV"
]

def _clean_contiguous_ohlcv(df, lookback_days=320, max_gap_days=30):
    """
    Normalizes OHLCV to the canonical trailing 480-calendar-day regime and trims any
    stale multi-month ticker-reuse/delisting gaps (> max_gap_days), guaranteeing
    100% identical input DataFrames between batch screener & single-stock analysis.
    """
    if df is None or df.empty:
        return None
    sub = df[['Date', 'Open', 'High', 'Low', 'Close', 'Volume']].copy()
    sub['Date'] = pd.to_datetime(sub['Date'])
    sub = sub.dropna(subset=['Date', 'Open', 'High', 'Low', 'Close']).drop_duplicates(subset=['Date']).sort_values('Date').reset_index(drop=True)
    if sub.empty:
        return None
    max_dt = sub['Date'].max()
    sub = sub[sub['Date'] >= max_dt - pd.Timedelta(days=480)].reset_index(drop=True)
    if len(sub) < 30:
        return None
    gaps = sub['Date'].diff().dt.days
    bad_gaps = gaps[gaps > max_gap_days]
    if not bad_gaps.empty:
        last_gap_pos = int(bad_gaps.index[-1])
        sub = sub.iloc[last_gap_pos:].reset_index(drop=True)
    if len(sub) < 30:
        return None
    if len(sub) > lookback_days:
        sub = sub.iloc[-lookback_days:].reset_index(drop=True)
    return sub


def fetch_ohlcv_from_lakehouse(ticker, lookback_days=320):
    """Fetches contiguous daily OHLCV bars from local DuckDB Parquet lakehouse."""
    if not os.path.exists(LAKEHOUSE_PATH):
        return None
    conn = None
    try:
        conn = duckdb.connect()
        query = """
            WITH max_dt AS (
                SELECT MAX(Date) AS dt FROM read_parquet(?)
            )
            SELECT
                Date,
                Open,
                High,
                Low,
                Close,
                Volume
            FROM read_parquet(?)
            WHERE UPPER(Ticker) = UPPER(?)
              AND Date >= (SELECT dt - INTERVAL 480 DAY FROM max_dt)
            ORDER BY Date ASC
        """
        df = conn.execute(query, [LAKEHOUSE_PATH, LAKEHOUSE_PATH, str(ticker).strip()]).df()
        return _clean_contiguous_ohlcv(df, lookback_days=lookback_days)
    except Exception:
        pass
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
    return None

def fetch_ohlcv_from_yfinance(ticker, lookback_days=320):
    """Fetches daily OHLCV bars from Yahoo Finance if lakehouse doesn't have it."""
    if yf is None:
        return None
    try:
        t = yf.Ticker(ticker)
        df = t.history(period="2y")
        if df is not None and not df.empty and len(df) >= 30:
            df = df.reset_index()
            date_col = 'Date' if 'Date' in df.columns else 'Datetime'
            df = df[[date_col, 'Open', 'High', 'Low', 'Close', 'Volume']].copy()
            df.columns = ['Date', 'Open', 'High', 'Low', 'Close', 'Volume']
            df['Date'] = pd.to_datetime(df['Date']).dt.tz_localize(None)
            return _clean_contiguous_ohlcv(df, lookback_days=lookback_days)
    except Exception:
        return None
    return None

def get_stock_data(ticker, lookback_days=320):
    """Retrieves OHLCV data with fallback."""
    df = fetch_ohlcv_from_lakehouse(ticker, lookback_days=lookback_days)
    if df is None or len(df) < 30:
        df = fetch_ohlcv_from_yfinance(ticker, lookback_days=lookback_days)
    return df

def calculate_vsa_indicators(df):
    """Enriches OHLCV DataFrame with Volume Spread Analysis (VSA) indicators."""
    df = df.copy()
    df['Vol_SMA20'] = df['Volume'].rolling(window=20, min_periods=5).mean()
    df['RVOL'] = df['Volume'] / (df['Vol_SMA20'] + 1e-6)
    df['Spread'] = df['High'] - df['Low']
    df['ATR20'] = df['Spread'].rolling(window=20, min_periods=5).mean()
    df['Spread_Ratio'] = df['Spread'] / (df['ATR20'] + 1e-6)
    df['CLV'] = (df['Close'] - df['Low']) / (df['Spread'] + 1e-6)
    df['CLV'] = df['CLV'].clip(0.0, 1.0)
    df['Pct_Change'] = df['Close'].pct_change() * 100.0
    
    # 20-day Up/Down Volume Accumulation Flow
    is_up = df['Close'] >= df['Open']
    df['Up_Vol'] = np.where(is_up, df['Volume'], 0.0)
    df['Down_Vol'] = np.where(~is_up, df['Volume'], 0.0)
    
    # Volume Dry-Up (VDU) Index: 3-day volume vs 20-day SMA
    df['Vol_SMA3'] = df['Volume'].rolling(window=3, min_periods=1).mean()
    df['VDU_Index'] = df['Vol_SMA3'] / (df['Vol_SMA20'] + 1e-6)

    # Fast trailing EMAs & main SMAs (for Phase E extension & risk-reset checks)
    df['EMA8'] = df['Close'].ewm(span=8, adjust=False).mean()
    df['EMA10'] = df['Close'].ewm(span=10, adjust=False).mean()
    df['SMA20'] = df['Close'].rolling(window=20, min_periods=5).mean()
    df['SMA50'] = df['Close'].rolling(window=50, min_periods=10).mean()
    df['SMA200'] = df['Close'].rolling(window=200, min_periods=40).mean()
    
    bar_evals = []
    for idx, row in df.iterrows():
        rvol = row['RVOL']
        spread_r = row['Spread_Ratio']
        clv = row['CLV']
        pct = row['Pct_Change']
        
        if pd.isna(rvol) or pd.isna(spread_r):
            bar_evals.append("Normal")
            continue
            
        if rvol >= 1.8 and spread_r >= 1.5 and clv >= 0.7:
            bar_evals.append("Strong Demand (Bullish Expansion)")
        elif rvol >= 1.8 and spread_r < 0.9 and clv >= 0.5:
            bar_evals.append("Absorption / Stopping Volume (High Effort, Hidden Demand)")
        elif rvol >= 1.8 and spread_r >= 1.5 and clv <= 0.3:
            bar_evals.append("Supply Expansion (Sign of Weakness)")
        elif rvol >= 1.8 and spread_r < 0.9 and clv <= 0.4:
            bar_evals.append("Churning / Distribution (High Effort, Poor Result)")
        elif rvol <= 0.65 and abs(pct) < 1.0:
            bar_evals.append("Volume Dry-Up / No Supply (VDU)")
        elif rvol <= 0.65 and pct > 0:
            bar_evals.append("No Demand Test")
        else:
            bar_evals.append("Neutral Volume")
            
    df['VSA_Class'] = bar_evals

    # David Weis Wave Cumulative Volume (CVD) - Canonical Clean ZigZag Segmentation
    n = len(df)
    wave_dir = np.zeros(n, dtype=int)
    wave_vol = np.zeros(n, dtype=float)
    wave_bars = np.zeros(n, dtype=int)
    wave_dp = np.zeros(n, dtype=float)
    
    if n >= 2:
        highs_arr = df['High'].values
        lows_arr = df['Low'].values
        closes_arr = df['Close'].values
        vols_arr = df['Volume'].values
        atr_arr = df['ATR20'].values
        
        cur_dir = 1 if closes_arr[1] >= closes_arr[0] else -1
        last_pivot_idx = 0
        cur_extreme_idx = 0
        waves = []  # List of tuples: (start_idx, end_idx, direction, start_price, end_price)
        
        for i in range(1, n):
            bar_atr = atr_arr[i] if not np.isnan(atr_arr[i]) and atr_arr[i] > 0 else (highs_arr[i] - lows_arr[i])
            rev_thresh = max(0.5, bar_atr * 1.5)
            
            if cur_dir == 1:
                if highs_arr[i] >= highs_arr[cur_extreme_idx]:
                    cur_extreme_idx = i
                if closes_arr[i] <= highs_arr[cur_extreme_idx] - rev_thresh:
                    # Confirmed reversal! UP wave completed at cur_extreme_idx
                    up_end = max(last_pivot_idx, cur_extreme_idx)
                    sp = lows_arr[last_pivot_idx - 1] if last_pivot_idx > 0 else lows_arr[last_pivot_idx]
                    ep = highs_arr[up_end]
                    waves.append((last_pivot_idx, up_end, 1, sp, ep))
                    last_pivot_idx = up_end + 1
                    cur_dir = -1
                    if last_pivot_idx <= i:
                        cur_extreme_idx = last_pivot_idx + int(np.argmin(lows_arr[last_pivot_idx : i + 1]))
                    else:
                        cur_extreme_idx = i
            else:
                if lows_arr[i] <= lows_arr[cur_extreme_idx]:
                    cur_extreme_idx = i
                if closes_arr[i] >= lows_arr[cur_extreme_idx] + rev_thresh:
                    # Confirmed reversal! DOWN wave completed at cur_extreme_idx
                    down_end = max(last_pivot_idx, cur_extreme_idx)
                    sp = highs_arr[last_pivot_idx - 1] if last_pivot_idx > 0 else highs_arr[last_pivot_idx]
                    ep = lows_arr[down_end]
                    waves.append((last_pivot_idx, down_end, -1, sp, ep))
                    last_pivot_idx = down_end + 1
                    cur_dir = 1
                    if last_pivot_idx <= i:
                        cur_extreme_idx = last_pivot_idx + int(np.argmax(highs_arr[last_pivot_idx : i + 1]))
                    else:
                        cur_extreme_idx = i
                        
        if last_pivot_idx < n:
            sp = lows_arr[last_pivot_idx - 1] if cur_dir == 1 and last_pivot_idx > 0 else highs_arr[last_pivot_idx - 1] if last_pivot_idx > 0 else closes_arr[0]
            waves.append((last_pivot_idx, n - 1, cur_dir, sp, closes_arr[-1]))
            
        # Populate per-bar series cleanly without retrospective lag or double counting
        for s_idx, e_idx, wdir, sp, ep in waves:
            running_vol = 0.0
            for k in range(s_idx, e_idx + 1):
                running_vol += vols_arr[k]
                wave_dir[k] = wdir
                wave_vol[k] = running_vol
                wave_bars[k] = k - s_idx + 1
                wave_dp[k] = round(closes_arr[k] - sp, 2)
                
    df['Weis_Wave_Dir'] = wave_dir
    df['Weis_Wave_Vol'] = wave_vol
    df['Weis_Wave_Bars'] = wave_bars
    df['Weis_Wave_DP'] = wave_dp
    return df

def identify_trading_range(df):
    """
    Identifies the institutional Trading Range (TR) dynamically:
      - Automatically detects the structural onset (Selling Climax / stopping pivot)
        so each stock gets its true unique Cause duration (bars & calendar days).
      - Computes 'The Creek' (Resistance) and 'The Ice' (Support).
      - Computes Multi-Tier Point & Figure Cause & Effect projections (Conservative T1, Base T2, Macro T3).
      - Computes Weis Wave cumulative volume metrics.
      - Calculates Range Position % and Up/Down Volume Accumulation ratio.
    """
    if len(df) < 30:
        return None
        
    last_idx = len(df) - 1
    lows = df['Low'].values
    highs = df['High'].values
    closes = df['Close'].values
    dates = df['Date'].values
    
    # 1. Detect structural swing lows to find the anchor / onset of the current consolidation base
    swing_lows = []
    for i in range(8, len(df) - 3):
        look = 3
        if lows[i] <= np.min(lows[max(0, i-look):i]) and lows[i] <= np.min(lows[i+1:min(len(df), i+look+1)]):
            swing_lows.append((i, lows[i], float(df.iloc[i].get('RVOL', 1.0)), dates[i]))
            
    # Search for the structural base anchor: deepest structural test within last 14 to 200 bars
    max_base_lookback = min(200, len(df) - 15)
    recent_swings = [s for s in swing_lows if 14 <= (last_idx - s[0]) <= max_base_lookback]

    # Guard: If a major peak (+22% above pre-peak low followed by >=22% pullback) occurred AFTER
    # the oldest/deepest swing low, that pre-peak low belongs to a prior markup cycle (e.g. MU before $1255 peak).
    # Re-anchor to the post-peak regime so Creek/Ice & Wyckoff markers align with the current structure.
    search_start_idx = max(0, last_idx - max_base_lookback)
    peak_local_offset = int(np.argmax(highs[search_start_idx:]))
    peak_idx = search_start_idx + peak_local_offset
    peak_high = float(highs[peak_idx])
    post_peak_min = float(np.min(lows[peak_idx:])) if peak_idx < len(lows) else peak_high

    if recent_swings:
        min_swing = min(recent_swings, key=lambda x: x[1])
        min_low = min_swing[1]
        support_band_swings = [
            s for s in recent_swings
            if s[0] <= min_swing[0]
            and s[1] <= min_low * 1.035
            and np.max(highs[s[0]:min_swing[0] + 1]) <= min_low * 1.65
        ]
        deepest = support_band_swings[0] if support_band_swings else min_swing

        # Re-anchor if deepest preceded a major peak + >=22% drawdown
        if peak_idx > deepest[0] and post_peak_min <= peak_high * 0.78 and (last_idx - peak_idx) >= 14:
            post_peak_swings = [s for s in recent_swings if s[0] >= peak_idx]
            if post_peak_swings:
                pp_min = min(post_peak_swings, key=lambda x: x[1])
                deepest = pp_min
                base_bars = max(14, last_idx - deepest[0])
            else:
                base_bars = max(20, min(90, last_idx - peak_idx))
                deepest = (last_idx - base_bars, float(np.min(lows[-base_bars:])), 1.0, dates[-base_bars])
        else:
            base_bars = last_idx - deepest[0]

        base_start_date = pd.to_datetime(deepest[3]).strftime('%Y-%m-%d')
        cal_days = (pd.to_datetime(dates[-1]) - pd.to_datetime(deepest[3])).days
        anchor_low = deepest[1]
    else:
        # Fallback: estimate base from ATR stabilization
        base_bars = min(45, len(df) - 5)
        cal_days = int(base_bars * 1.45)
        base_start_date = pd.to_datetime(dates[-base_bars]).strftime('%Y-%m-%d')
        anchor_low = float(np.min(lows[-base_bars:]))

    # Sanity check: A single Wyckoff trading range should not span a >60% vertical impulse
    cand_df = df.iloc[-base_bars:]
    cand_h = float(np.max(cand_df['High']))
    cand_l = float(np.min(cand_df['Low']))
    if cand_l > 0 and ((cand_h - cand_l) / cand_l) > 0.60 and base_bars > 45:
        base_bars = min(65, max(25, last_idx - peak_idx if (last_idx - peak_idx) >= 20 else 45))
        base_start_date = pd.to_datetime(dates[-base_bars]).strftime('%Y-%m-%d')
        cal_days = (pd.to_datetime(dates[-1]) - pd.to_datetime(dates[-base_bars])).days
        anchor_low = float(np.min(lows[-base_bars:]))
        
    sub_df = df.iloc[-base_bars:]
    c_p88 = float(np.percentile(sub_df['High'], 88))
    i_p12 = float(np.percentile(sub_df['Low'], 12))
    abs_h = float(np.max(sub_df['High']))
    abs_l = float(np.min(sub_df['Low']))
    
    the_creek = round(c_p88 * 0.7 + abs_h * 0.3, 2)
    the_ice = round(i_p12 * 0.7 + abs_l * 0.3, 2)
    
    if the_creek <= the_ice:
        the_creek = round(abs_h, 2)
        the_ice = round(abs_l, 2)
        
    tr_height = round(the_creek - the_ice, 2)
    tr_height_pct = round((tr_height / the_ice) * 100.0, 2) if the_ice > 0 else 0.0
    mid_point = round((the_creek + the_ice) / 2.0, 2)
    
    curr_close = float(closes[-1])
    range_pos_pct = round(((curr_close - the_ice) / (tr_height + 1e-6)) * 100.0, 1)
    
    # Distance to collars
    dist_to_creek_pct = round(((the_creek - curr_close) / curr_close) * 100.0, 1)
    dist_to_ice_pct = round(((curr_close - the_ice) / curr_close) * 100.0, 1)
    
    # Up/Down Volume Accumulation Ratio over last 20 bars
    last20 = df.iloc[-min(20, len(df)):]
    up_vol_sum = last20['Up_Vol'].sum()
    down_vol_sum = last20['Down_Vol'].sum()
    up_down_ratio = round(up_vol_sum / (down_vol_sum + 1e-6), 2)
    
    # Point & Figure (P&F) Box Size and Multi-Tier Target Projections (Law of Cause and Effect)
    atr = float(df.iloc[-1].get('ATR20', tr_height / 10.0))
    box_size = round(max(0.5, atr * 0.75), 2)
    
    # 1. Conservative Target (T1 - Phase C/D swing count)
    pf_effect_t1 = round(base_bars * box_size * 0.20 + tr_height * 0.5, 2)
    pf_target_t1 = round(the_creek + pf_effect_t1, 2)
    pf_gain_t1 = round(((pf_target_t1 - curr_close) / curr_close) * 100.0, 1)

    # 2. Standard Base Target (T2 - Full Base count across TR)
    pf_effect_t2 = round(base_bars * box_size * 0.35 + tr_height, 2)
    pf_target_t2 = round(the_creek + pf_effect_t2, 2)
    pf_gain_t2 = round(((pf_target_t2 - curr_close) / curr_close) * 100.0, 1)

    # 3. Macro Secular Target (T3 - Multi-Cycle horizontal cause count)
    pf_effect_t3 = round(base_bars * box_size * 0.65 + tr_height * 1.6, 2)
    pf_target_t3 = round(the_creek + pf_effect_t3, 2)
    pf_gain_t3 = round(((pf_target_t3 - curr_close) / curr_close) * 100.0, 1)

    # Downside Distribution Markdown Projections (if The Ice fails)
    pf_down_t1 = round(the_ice - (base_bars * box_size * 0.20 + tr_height * 0.5), 2)
    pf_down_t1 = max(round(the_ice * 0.35, 2), pf_down_t1)
    pf_down_gain_t1 = round(((pf_down_t1 - curr_close) / curr_close) * 100.0, 1)

    pf_down_t2 = round(the_ice - (base_bars * box_size * 0.35 + tr_height), 2)
    pf_down_t2 = max(round(the_ice * 0.25, 2), pf_down_t2)
    pf_down_gain_t2 = round(((pf_down_t2 - curr_close) / curr_close) * 100.0, 1)

    pf_down_t3 = round(the_ice - (base_bars * box_size * 0.65 + tr_height * 1.6), 2)
    pf_down_t3 = max(round(the_ice * 0.15, 2), pf_down_t3)
    pf_down_gain_t3 = round(((pf_down_t3 - curr_close) / curr_close) * 100.0, 1)

    pf_target = pf_target_t2
    pf_gain_pct = pf_gain_t2
    
    # Cause Potency (0-100%)
    potency_score = min(100, int(base_bars * 0.8 + (1.0 if up_down_ratio > 1.2 else 0.5) * 30))
    
    # Cause Maturity Classification
    if base_bars >= 75:
        maturity = "Multi-Month Secular Base"
    elif base_bars >= 45:
        maturity = "Prime Readiness"
    elif base_bars >= 25:
        maturity = "Forming Cause"
    else:
        maturity = "Early Incubation"

    # Weis Wave Analytics
    current_wave_dir = "DEMAND" if df.iloc[-1].get('Weis_Wave_Dir', 1) == 1 else "SUPPLY"
    current_wave_vol = float(df.iloc[-1].get('Weis_Wave_Vol', df.iloc[-1]['Volume']))
    current_wave_bars = int(df.iloc[-1].get('Weis_Wave_Bars', 1))
    current_wave_dp = float(df.iloc[-1].get('Weis_Wave_DP', 0.0))
    current_wave_dp_pct = round((current_wave_dp / (curr_close - current_wave_dp + 1e-6)) * 100.0, 1)
    
    # 1. Scan backwards to locate the immediate completed counter wave
    current_num_dir = df.iloc[-1].get('Weis_Wave_Dir', 1)
    counter_num_dir = -current_num_dir
    prior_counter_vol = current_wave_vol
    prior_counter_bars = 1
    prior_counter_dp = 0.0
    counter_found = False
    counter_end_k = -1
    
    for k in range(len(df) - 1, -1, -1):
        if df.iloc[k].get('Weis_Wave_Dir', current_num_dir) == counter_num_dir:
            prior_counter_vol = float(df.iloc[k].get('Weis_Wave_Vol', current_wave_vol))
            prior_counter_bars = int(df.iloc[k].get('Weis_Wave_Bars', 1))
            prior_counter_dp = float(df.iloc[k].get('Weis_Wave_DP', 0.0))
            counter_found = True
            counter_end_k = k
            break
            
    # 2. Scan further backwards to locate the prior wave of the SAME direction
    prior_same_vol = current_wave_vol
    prior_same_bars = 1
    prior_same_dp = 0.0
    same_found = False
    
    if counter_found and counter_end_k > 0:
        for k in range(counter_end_k, -1, -1):
            if df.iloc[k].get('Weis_Wave_Dir', counter_num_dir) == current_num_dir:
                prior_same_vol = float(df.iloc[k].get('Weis_Wave_Vol', current_wave_vol))
                prior_same_bars = int(df.iloc[k].get('Weis_Wave_Bars', 1))
                prior_same_dp = float(df.iloc[k].get('Weis_Wave_DP', 0.0))
                same_found = True
                break
                
    weis_ratio = round(current_wave_vol / (prior_counter_vol + 1e-6), 2)
    same_dir_ratio = round(current_wave_vol / (prior_same_vol + 1e-6), 2) if same_found else 1.0
    same_dir_dp_ratio = round(abs(current_wave_dp) / (abs(prior_same_dp) + 1e-6), 2) if same_found else 1.0
    is_emerging = current_wave_bars <= 2
    effort_result = round((current_wave_vol / 1e6) / (abs(current_wave_dp) + 0.1), 1)

    # Canonical Shortening of the Thrust (SOT)
    sot_detected = same_found and (same_dir_dp_ratio <= 0.65) and (same_dir_ratio >= 0.85) and (current_wave_bars >= 3)

    if is_emerging:
        weis_status = f"Emerging {current_wave_dir} Leg ({current_wave_bars}b, {current_wave_vol/1e6:.1f}M) — monitoring volume follow-through"
    elif current_wave_dir == "DEMAND":
        if sot_detected:
            weis_status = f"Shortening of Thrust (SOT): {same_dir_ratio:.1f}x vol of prior demand wave with only {int(same_dir_dp_ratio*100)}% price travel (+${current_wave_dp:.2f} vs +${prior_same_dp:.2f})"
        elif weis_ratio >= 1.25:
            weis_status = f"Demand Wave Dominance ({weis_ratio:.1f}x vs prior supply wave, +${abs(current_wave_dp):.2f})"
        elif weis_ratio <= 0.65:
            weis_status = f"Low-Volume Demand Test ({weis_ratio:.1f}x vs prior supply wave, +${abs(current_wave_dp):.2f})"
        else:
            weis_status = f"Steady Demand Advance ({weis_ratio:.1f}x volume, +${abs(current_wave_dp):.2f})"
    else: # SUPPLY
        if sot_detected:
            weis_status = f"Shortening of Downward Thrust: {same_dir_ratio:.1f}x vol with only {int(same_dir_dp_ratio*100)}% price travel (-${abs(current_wave_dp):.2f} vs -${abs(prior_same_dp):.2f})"
        elif weis_ratio <= 0.65:
            weis_status = f"Supply Wave Exhaustion / Low-Volume Test ({weis_ratio:.1f}x vs demand wave, -${abs(current_wave_dp):.2f})"
        elif weis_ratio >= 1.25:
            weis_status = f"Supply Wave Expansion ({weis_ratio:.1f}x volume vs demand wave, -${abs(current_wave_dp):.2f})"
        else:
            weis_status = f"Normal Retracement Leg ({weis_ratio:.1f}x volume, {current_wave_bars}b)"
        
    return {
        'creek': the_creek,
        'ice': the_ice,
        'mid': mid_point,
        'tr_height': tr_height,
        'tr_height_pct': tr_height_pct,
        'cause_bars': base_bars,
        'cause_days': cal_days,
        'cause_start_date': base_start_date,
        'range_pos_pct': range_pos_pct,
        'dist_to_creek_pct': dist_to_creek_pct,
        'dist_to_ice_pct': dist_to_ice_pct,
        'up_down_vol_ratio': up_down_ratio,
        'box_size': box_size,
        'pf_target': pf_target,
        'pf_gain_pct': pf_gain_pct,
        'pf_target_t1': pf_target_t1,
        'pf_gain_t1': pf_gain_t1,
        'pf_target_t2': pf_target_t2,
        'pf_gain_t2': pf_gain_t2,
        'pf_target_t3': pf_target_t3,
        'pf_gain_t3': pf_gain_t3,
        'multi_tier_targets': {
            't1': {'name': 'Conservative (T1)', 'target': pf_target_t1, 'gain_pct': pf_gain_t1, 'basis': 'Phase C-D Count'},
            't2': {'name': 'Standard Base (T2)', 'target': pf_target_t2, 'gain_pct': pf_gain_t2, 'basis': 'Full Horizontal Cause'},
            't3': {'name': 'Macro Secular (T3)', 'target': pf_target_t3, 'gain_pct': pf_gain_t3, 'basis': 'Multi-Cycle Projection'}
        },
        'pf_down_t1': pf_down_t1,
        'pf_down_gain_t1': pf_down_gain_t1,
        'pf_down_t2': pf_down_t2,
        'pf_down_gain_t2': pf_down_gain_t2,
        'pf_down_t3': pf_down_t3,
        'pf_down_gain_t3': pf_down_gain_t3,
        'multi_tier_downside_targets': {
            't1': {'name': 'Breakdown Test (T1)', 'target': pf_down_t1, 'gain_pct': pf_down_gain_t1, 'basis': 'Ice Breach Count'},
            't2': {'name': 'Full Distribution Base (T2)', 'target': pf_down_t2, 'gain_pct': pf_down_gain_t2, 'basis': 'Full Horizontal Cause Markdown'},
            't3': {'name': 'Secular Markdown (T3)', 'target': pf_down_t3, 'gain_pct': pf_down_gain_t3, 'basis': 'Multi-Cycle Distribution Count'}
        },
        'cause_potency': potency_score,
        'cause_maturity': maturity,
        'vdu_index': round(float(df.iloc[-1].get('VDU_Index', 1.0)), 2),
        'weis_wave': {
            'wave_dir': current_wave_dir,
            'wave_vol_m': round(current_wave_vol / 1e6, 2),
            'prior_vol_m': round(prior_counter_vol / 1e6, 2),
            'prior_same_vol_m': round(prior_same_vol / 1e6, 2) if same_found else round(current_wave_vol / 1e6, 2),
            'wave_bars': current_wave_bars,
            'price_change': current_wave_dp,
            'price_change_pct': current_wave_dp_pct,
            'effort_result': effort_result,
            'ratio': weis_ratio,
            'same_dir_ratio': same_dir_ratio,
            'same_dir_dp_ratio': same_dir_dp_ratio,
            'sot_detected': sot_detected,
            'status': weis_status,
            'is_emerging': is_emerging
        }
    }

def _fmt_wyckoff_date(val):
    if hasattr(val, 'strftime'):
        return val.strftime('%Y-%m-%d')
    return str(val)[:10]


def compute_phase_e_overextended_playbook(df, creek, ice, atr, current_close, sma20, sma50):
    """
    Evaluates Wyckoff Phase E extension above main SMAs, Effort-vs-Result Buying Climax risk,
    JAC-Anchored VWAP & post-breakout HVN, Stepping Stone time-correction ranges, and 25-33% pilot rules.
    """
    n = len(df)
    atr_safe = max(0.01, float(atr if (atr and not pd.isna(atr) and atr > 0) else current_close * 0.025))
    sma20_val = float(sma20 if (sma20 and not pd.isna(sma20) and sma20 > 0) else current_close)
    sma50_val = float(sma50 if (sma50 and not pd.isna(sma50) and sma50 > 0) else sma20_val)
    ema8_val = float(df['EMA8'].iloc[-1]) if 'EMA8' in df.columns and not pd.isna(df['EMA8'].iloc[-1]) else current_close * 0.985
    ema10_val = float(df['EMA10'].iloc[-1]) if 'EMA10' in df.columns and not pd.isna(df['EMA10'].iloc[-1]) else current_close * 0.98
    sma200_val = (
        float(df['SMA200'].iloc[-1])
        if 'SMA200' in df.columns and not pd.isna(df['SMA200'].iloc[-1])
        else sma50_val
    )

    ext_8_atr = round((current_close - ema8_val) / atr_safe, 2)
    ext_20_atr = round((current_close - sma20_val) / atr_safe, 2)
    ext_50_atr = round((current_close - sma50_val) / atr_safe, 2)
    ext_20_pct = round(((current_close / sma20_val) - 1.0) * 100.0, 2)
    ext_50_pct = round(((current_close / sma50_val) - 1.0) * 100.0, 2)
    is_overextended = (ext_20_atr >= 2.2) or (ext_50_atr >= 3.5)

    # 1. Locate most recent JAC / SOS breakout bar above The Creek (within trailing 90 bars)
    search_start = max(0, n - 90)
    jac_idx = max(0, n - 15)
    found_cross = False
    for i in range(max(1, search_start), n):
        c_i = float(df['Close'].iloc[i])
        c_prev = float(df['Close'].iloc[i - 1])
        if c_i >= creek * 1.005 and c_prev < creek * 1.005:
            jac_idx = i
            found_cross = True
    if not found_cross:
        post_creek = df.iloc[search_start:]
        above_mask = post_creek[post_creek['Close'] >= creek * 0.995]
        if not above_mask.empty:
            rvol_s = above_mask['RVOL'].fillna(1.0)
            jac_idx = int(rvol_s.idxmax())

    jac_idx = max(0, min(n - 1, int(jac_idx)))
    jac_date = _fmt_wyckoff_date(df['Date'].iloc[jac_idx])
    jac_price = round(float(df['Close'].iloc[jac_idx]), 2)

    # JAC-Anchored VWAP & Post-JAC High Volume Node (HVN)
    sub_jac = df.iloc[jac_idx:]
    typ = (sub_jac['High'].astype(float) + sub_jac['Low'].astype(float) + sub_jac['Close'].astype(float)) / 3.0
    vols = sub_jac['Volume'].fillna(0.0).astype(float)
    cum_v = vols.sum()
    if cum_v > 0:
        jac_avwap = round(float((typ * vols).sum() / cum_v), 2)
        try:
            hist_w, edges = np.histogram(typ.values, bins=min(16, max(4, len(sub_jac))), weights=vols.values)
            top_bin = int(np.argmax(hist_w))
            post_jac_hvn = round(float((edges[top_bin] + edges[top_bin + 1]) / 2.0), 2)
        except Exception:
            post_jac_hvn = jac_avwap
    else:
        jac_avwap = round(float(typ.iloc[-1]), 2)
        post_jac_hvn = jac_avwap

    # 2. Stepping Stone (Time Correction / Mini Re-Accumulation) Detector
    mini_len = min(10, n)
    mini_w = df.iloc[-mini_len:]
    mini_hi = round(float(mini_w['High'].max()), 2)
    mini_lo = round(float(mini_w['Low'].min()), 2)
    mini_start_date = _fmt_wyckoff_date(mini_w['Date'].iloc[0])
    mini_range_atr = round((mini_hi - mini_lo) / atr_safe, 2)

    recent_3 = df.iloc[-min(3, n):]
    prior_5 = df.iloc[-min(8, n):-min(3, n)] if n >= 8 else mini_w
    recent_3_sr = float(recent_3['Spread_Ratio'].fillna(1.0).mean())
    prior_5_sr = float(prior_5['Spread_Ratio'].fillna(1.0).mean()) if not prior_5.empty else recent_3_sr
    spread_contracting = (recent_3_sr < prior_5_sr * 0.95) or (recent_3_sr <= 0.95)

    pullback_bars = mini_w[mini_w['Close'] <= mini_w['Open']]
    pullback_rvol = round(
        float(pullback_bars['RVOL'].fillna(1.0).mean())
        if not pullback_bars.empty
        else float(mini_w['RVOL'].fillna(1.0).mean()),
        2,
    )
    vdu_3d = round(float(df['VDU_Index'].iloc[-1]) if 'VDU_Index' in df.columns and not pd.isna(df['VDU_Index'].iloc[-1]) else 1.0, 2)
    held_fast_ma = mini_lo >= min(ema10_val * 0.975, sma20_val * 0.985)

    mini_spring = False
    if len(mini_w) >= 6:
        prior_mini_lo = float(mini_w.iloc[:-3]['Low'].min())
        tail3 = mini_w.iloc[-3:]
        for _, rb in tail3.iterrows():
            if float(rb['Low']) < prior_mini_lo * 0.999 and float(rb['Close']) >= prior_mini_lo and float(rb['CLV']) >= 0.55:
                mini_spring = True
                break

    has_stepping_stone = bool(
        (len(mini_w) >= 5)
        and (mini_range_atr <= 2.6)
        and (pullback_rvol <= 0.95 or vdu_3d <= 0.88 or spread_contracting)
        and held_fast_ma
    )

    # 3. Healthy Markup vs. Buying Climax / Change of Character (Effort vs. Result)
    tail3 = df.iloc[-min(3, n):]
    climax_vol_stall = False
    choch_red_bar = False
    for _, rb in tail3.iterrows():
        r_rvol = float(rb['RVOL']) if not pd.isna(rb['RVOL']) else 1.0
        r_clv = float(rb['CLV']) if not pd.isna(rb['CLV']) else 0.5
        r_sr = float(rb['Spread_Ratio']) if not pd.isna(rb['Spread_Ratio']) else 1.0
        r_pct = float(rb['Pct_Change']) if not pd.isna(rb['Pct_Change']) else 0.0
        r_span = max(0.001, float(rb['High']) - float(rb['Low']))
        upper_wick_ratio = (float(rb['High']) - max(float(rb['Open']), float(rb['Close']))) / r_span

        if r_rvol >= 1.9 and (r_clv <= 0.42 or upper_wick_ratio >= 0.45):
            climax_vol_stall = True
        if float(rb['Close']) < float(rb['Open']) and r_sr >= 1.45 and r_pct <= -2.5 and r_rvol >= 1.55:
            choch_red_bar = True

    if (climax_vol_stall or choch_red_bar) and (ext_20_atr >= 2.2 or ext_50_atr >= 3.5):
        effort_result_status = 'BUYING_CLIMAX_RISK'
    elif ext_20_atr >= 3.5 or ext_50_atr >= 5.5:
        effort_result_status = 'CLIMAX_WARNING'
    else:
        effort_result_status = 'HEALTHY_MARKUP'

    volume_status = (
        "Climax volume spike into stall / heavy supply"
        if climax_vol_stall
        else (f"Dry supply on pauses ({pullback_rvol}x pullback RVOL)" if pullback_rvol <= 0.95 else f"Steady demand flow ({round(float(tail3['RVOL'].mean()), 2)}x RVOL)")
    )
    spread_status = (
        "Sharp wide red CHoCH bar detected"
        if choch_red_bar
        else ("Contracting stepping-stone spreads" if has_stepping_stone else "Clean trend expansion near highs")
    )
    pullback_status = (
        "Upper-wick exhaustion / distribution into FOMO"
        if effort_result_status == 'BUYING_CLIMAX_RISK'
        else ("Mini-Spring shakeout held support" if mini_spring else ("Shallow orderly pullbacks above 10E/20S" if held_fast_ma else "Stretched vertical extension"))
    )

    # 3b. Last-Candle Rejection Check (final completed/current bar)
    last_bar = df.iloc[-1]
    prev_bar = df.iloc[-2] if n >= 2 else last_bar
    o_l = float(last_bar['Open'])
    h_l = float(last_bar['High'])
    l_l = float(last_bar['Low'])
    c_l = float(last_bar['Close'])
    span_l = max(1e-6, h_l - l_l)
    upper_wick_pct = round(((h_l - max(o_l, c_l)) / span_l) * 100.0, 1)
    lower_wick_pct = round(((min(o_l, c_l) - l_l) / span_l) * 100.0, 1)
    clv_last_pct = round(((c_l - l_l) / span_l) * 100.0, 1)
    rvol_last = round(float(last_bar['RVOL']) if not pd.isna(last_bar['RVOL']) else 1.0, 2)
    sr_last = round(float(last_bar['Spread_Ratio']) if not pd.isna(last_bar['Spread_Ratio']) else 1.0, 2)
    max_5d_h = float(df.iloc[-min(5, n):]['High'].max())

    is_red_last = c_l < o_l
    is_outside_down = (h_l > float(prev_bar['High'])) and (c_l < float(prev_bar['Open'])) and is_red_last
    is_shooting_star = (upper_wick_pct >= 45.0) and (clv_last_pct <= 45.0)
    is_failed_high_reject = (h_l >= max_5d_h * 0.998) and (upper_wick_pct >= 35.0) and (clv_last_pct <= 38.0)
    is_heavy_red_reject = is_red_last and (clv_last_pct <= 30.0) and (sr_last >= 1.15 or rvol_last >= 1.25)
    is_bearish_rejection = bool(is_shooting_star or is_outside_down or is_failed_high_reject or is_heavy_red_reject)
    is_bullish_rejection = bool((not is_bearish_rejection) and (lower_wick_pct >= 45.0) and (clv_last_pct >= 60.0))

    if is_bearish_rejection:
        rej_status = 'BEARISH_REJECTION'
        if is_outside_down:
            rej_pattern = "Outside-Down Reversal Rejection"
        elif is_shooting_star:
            rej_pattern = "Upper-Wick / Shooting Star Rejection"
        elif is_failed_high_reject:
            rej_pattern = "Failed High Upper-Wick Rejection"
        else:
            rej_pattern = "Weak-Close Supply Rejection"
        rej_badge = "🚫 REJECTION CANDLE"
        rej_detail = f"UW {upper_wick_pct:.0f}% · CLV {clv_last_pct:.0f}% · RVOL {rvol_last}x — Wait for reclaim > ${h_l:.2f}"
    elif is_bullish_rejection:
        rej_status = 'BULLISH_REJECTION'
        rej_pattern = "Lower-Wick Demand Absorption (Hammer)"
        rej_badge = "🛡️ DEMAND WICK"
        rej_detail = f"LW {lower_wick_pct:.0f}% · CLV {clv_last_pct:.0f}% · RVOL {rvol_last}x — Buyers rejected lower prices"
    else:
        rej_status = 'CLEAN_NO_REJECTION'
        rej_pattern = "Clean Close (No Bearish Rejection)"
        rej_badge = "✅ CLEAN BAR"
        rej_detail = f"UW {upper_wick_pct:.0f}% · LW {lower_wick_pct:.0f}% · CLV {clv_last_pct:.0f}% · RVOL {rvol_last}x"

    last_candle_rejection = {
        'status': rej_status,
        'is_rejection': is_bearish_rejection,
        'is_bullish_rejection': is_bullish_rejection,
        'pattern': rej_pattern,
        'badge': rej_badge,
        'upper_wick_pct': upper_wick_pct,
        'lower_wick_pct': lower_wick_pct,
        'clv_pct': clv_last_pct,
        'rvol': rvol_last,
        'rejection_high': round(h_l, 2),
        'detail': rej_detail,
    }

    # 4. Playbook Selection & Concrete Risk Reset Levels
    reset_anchor = round(max(jac_avwap, post_jac_hvn), 2)
    dist_reset_pct = round(((current_close - reset_anchor) / max(0.01, current_close)) * 100.0, 2)

    if effort_result_status == 'BUYING_CLIMAX_RISK':
        playbook_key = 'CLIMAX_DO_NOT_CHASE'
        playbook_label = "⚠️ Buying Climax Risk — Do Not Chase"
        sizing_label = "0% New Longs (Trim 25–50% / Trail 8 EMA)"
        sizing_pct = 0
        entry_action = "AVOID FOMO ENTRY • WAIT FOR RESET"
        entry_price = round(min(ema10_val, reset_anchor), 2)
        stop_price = round(ema8_val * 0.995, 2)
    elif has_stepping_stone:
        playbook_key = 'STEPPING_STONE'
        playbook_label = "🧱 Stepping Stone (Time Correction)"
        sizing_label = "100% Full Size on Mini-Range Break"
        sizing_pct = 100
        entry_action = "MINI-SPRING RECLAIM" if mini_spring else f"BREAKOUT ABOVE ${mini_hi:.2f}"
        entry_price = round(current_close if (mini_spring or current_close >= mini_hi * 0.995) else mini_hi, 2)
        stop_price = round(mini_lo * 0.992, 2)
    elif is_overextended and reset_anchor > 0 and dist_reset_pct <= 4.5:
        playbook_key = 'AVWAP_HVN_PULLBACK'
        playbook_label = "⚓ JAC-AVWAP / HVN Pullback Reset"
        sizing_label = "50–75% at AVWAP / HVN Absorption"
        sizing_pct = 65
        entry_action = f"LIMIT PULLBACK AT ${reset_anchor:.2f}"
        entry_price = reset_anchor
        stop_price = round(min(jac_avwap, post_jac_hvn) * 0.988, 2)
    elif is_overextended:
        playbook_key = 'PILOT_SIZE'
        playbook_label = "🪶 Pilot Size (25–33% Runaway Markup)"
        sizing_label = "25–33% Pilot + Add on Higher Low"
        sizing_pct = 30
        entry_action = "25–33% PILOT • ADD ON PAUSE / AVWAP"
        entry_price = round(current_close, 2)
        stop_price = round(max(ema10_val * 0.99, current_close - 1.5 * atr_safe), 2)
    else:
        playbook_key = 'HEALTHY_EARLY_MARKUP'
        playbook_label = "⚡ Healthy Phase E Markup (Early)"
        sizing_label = "100% Standard Size • Trail 10 EMA"
        sizing_pct = 100
        entry_action = "ACTIVE PHASE E CONTINUATION"
        entry_price = round(current_close, 2)
        stop_price = round(max(creek * 0.985, ema10_val * 0.99), 2)

    if stop_price >= entry_price and playbook_key != 'CLIMAX_DO_NOT_CHASE':
        stop_price = round(entry_price - 0.9 * atr_safe, 2)

    if is_bearish_rejection and playbook_key != 'CLIMAX_DO_NOT_CHASE':
        entry_action = f"WAIT (LAST BAR REJECTION) • {entry_action}"

    parabolic_trim_price = round(sma20_val + 3.5 * atr_safe, 2)
    addon_trigger = f"Break above ${mini_hi:.2f} stepping stone or 1H higher low above ${ema10_val:.2f}"

    # 5. Auto-Graded 6-Point Pre-Trade Checklist
    checklist = [
        {
            'id': 'confirm_phase_e',
            'label': 'Confirmed Phase E markup (no Buying Climax or CHoCH)',
            'passed': effort_result_status != 'BUYING_CLIMAX_RISK',
            'detail': 'No Climax/CHoCH' if effort_result_status != 'BUYING_CLIMAX_RISK' else 'Buying Climax / CHoCH risk flagged',
        },
        {
            'id': 'no_last_bar_rejection',
            'label': 'Last candle is NOT a bearish rejection candle',
            'passed': not is_bearish_rejection,
            'detail': rej_detail,
        },
        {
            'id': 'risk_reset',
            'label': 'Concrete risk reset (Stepping Stone, AVWAP/HVN, or Pilot size)',
            'passed': playbook_key != 'CLIMAX_DO_NOT_CHASE',
            'detail': f"{playbook_label} ({sizing_label})",
        },
        {
            'id': 'low_supply',
            'label': 'Volume confirms lack of supply on pullbacks / sideways pauses',
            'passed': (pullback_rvol <= 1.05 or vdu_3d <= 0.95 or mini_spring) and effort_result_status != 'BUYING_CLIMAX_RISK',
            'detail': f"Pullback RVOL {pullback_rvol}x · 3D VDU {vdu_3d}x",
        },
        {
            'id': 'invalidation_defined',
            'label': 'Clear tight invalidation level defined before entry',
            'passed': stop_price > 0 and ((entry_price - stop_price) / max(0.01, entry_price)) <= 0.085,
            'detail': f"Invalidation ${stop_price:.2f} ({round(((entry_price - stop_price) / max(0.01, entry_price)) * 100.0, 1)}% risk)",
        },
        {
            'id': 'trail_and_trim',
            'label': 'Fast trailing stop (8/10 EMA) & parabolic trim (+3.5 ATR) set',
            'passed': True,
            'detail': f"Trail 8E ${ema8_val:.2f} / 10E ${ema10_val:.2f} · Trim ${parabolic_trim_price:.2f}",
        },
    ]

    return {
        'playbook_key': playbook_key,
        'playbook_label': playbook_label,
        'sizing_label': sizing_label,
        'sizing_pct': sizing_pct,
        'entry_action': entry_action,
        'entry_price': round(float(entry_price), 2),
        'stop_price': round(float(stop_price), 2),
        'is_overextended': bool(is_overextended),
        'ext_8_atr': ext_8_atr,
        'ext_20_atr': ext_20_atr,
        'ext_50_atr': ext_50_atr,
        'ext_20_pct': ext_20_pct,
        'ext_50_pct': ext_50_pct,
        'ema8': round(ema8_val, 2),
        'ema10': round(ema10_val, 2),
        'sma20': round(sma20_val, 2),
        'sma50': round(sma50_val, 2),
        'sma200': round(sma200_val, 2),
        'trail_ema8': round(ema8_val, 2),
        'trail_ema10': round(ema10_val, 2),
        'parabolic_trim_price': parabolic_trim_price,
        'addon_trigger': addon_trigger,
        'jac_date': jac_date,
        'jac_price': jac_price,
        'jac_avwap': jac_avwap,
        'post_jac_hvn': post_jac_hvn,
        'dist_jac_avwap_pct': round(((current_close - jac_avwap) / max(0.01, current_close)) * 100.0, 2),
        'has_stepping_stone': bool(has_stepping_stone),
        'mini_spring': bool(mini_spring),
        'mini_range_high': mini_hi,
        'mini_range_low': mini_lo,
        'mini_range_atr': mini_range_atr,
        'mini_range_start_date': mini_start_date,
        'pullback_rvol': pullback_rvol,
        'spread_contracting': bool(spread_contracting),
        'effort_result_status': effort_result_status,
        'climax_vol_stall': bool(climax_vol_stall),
        'choch_red_bar': bool(choch_red_bar),
        'effort_result_table': {
            'volume': volume_status,
            'spread': spread_status,
            'pullbacks': pullback_status,
        },
        'last_candle_rejection': last_candle_rejection,
        'checklist': checklist,
    }


def detect_wyckoff_setups(ticker, df):
    """
    Evaluates Wyckoff structural footprints and classifies setups with dynamic Cause metrics
    across Richard Wyckoff's canonical Phase A, Phase B, Phase C (Schematic #1 & #2), Phase D, and Phase E.
    """
    if df is None or len(df) < 30:
        return None
        
    df = calculate_vsa_indicators(df)
    tr = identify_trading_range(df)
    if not tr:
        return None
        
    creek = tr['creek']
    ice = tr['ice']
    mid = tr['mid']
    height = tr['tr_height']
    base_bars = tr['cause_bars']
    cal_days = tr['cause_days']
    pf_target = tr['pf_target']
    pf_gain_pct = tr['pf_gain_pct']
    pf_target_t1 = tr.get('pf_target_t1', pf_target)
    pf_gain_t1 = tr.get('pf_gain_t1', pf_gain_pct)
    pf_target_t2 = tr.get('pf_target_t2', pf_target)
    pf_gain_t2 = tr.get('pf_gain_t2', pf_gain_pct)
    pf_target_t3 = tr.get('pf_target_t3', pf_target)
    pf_gain_t3 = tr.get('pf_gain_t3', pf_gain_pct)
    pf_down_t1 = tr.get('pf_down_t1', round(ice * 0.95, 2))
    pf_down_gain_t1 = tr.get('pf_down_gain_t1', -5.0)
    pf_down_t2 = tr.get('pf_down_t2', round(ice * 0.90, 2))
    pf_down_gain_t2 = tr.get('pf_down_gain_t2', -10.0)
    pf_down_t3 = tr.get('pf_down_t3', round(ice * 0.80, 2))
    pf_down_gain_t3 = tr.get('pf_down_gain_t3', -20.0)
    up_down_vol = tr['up_down_vol_ratio']
    range_pos = tr['range_pos_pct']
    vdu_index = tr.get('vdu_index', 1.0)
    
    curr = df.iloc[-1]
    prev1 = df.iloc[-2]
    
    current_close = float(curr['Close'])
    rvol = float(curr['RVOL']) if not pd.isna(curr['RVOL']) else 1.0
    clv = float(curr['CLV']) if not pd.isna(curr['CLV']) else 0.5
    spread_ratio = float(curr['Spread_Ratio']) if not pd.isna(curr['Spread_Ratio']) else 1.0
    atr = float(curr.get('ATR20', height / 10.0))
    
    # Moving Averages & 52-Week Macro Context
    sma20 = float(df['Close'].rolling(20, min_periods=5).mean().iloc[-1])
    sma50 = float(df['Close'].rolling(50, min_periods=10).mean().iloc[-1])
    high_1y = float(df['High'].max())
    low_1y = float(df['Low'].min())
    dd_from_high = (current_close - high_1y) / (high_1y + 1e-6) * 100.0
    pos_in_52w = (current_close - low_1y) / ((high_1y - low_1y) + 1e-6) * 100.0
    
    recent_6 = df.iloc[-6:]
    min_recent_low = float(recent_6['Low'].min())
    max_recent_high = float(recent_6['High'].max())
    
    detected_setups = []
    primary_setup = None
    wyckoff_phase = "Phase B (Consolidation)"
    phase_letter = 'B'
    wyckoff_score = 50
    effort_result_bias = "Neutral"
    phase_e_playbook = None

    ww = tr.get('weis_wave') or {}
    ww_dir = ww.get('wave_dir', '')
    ww_ratio = float(ww.get('ratio', 1.0))

    # =========================================================================
    # 1. DISTRIBUTION: SOW (Sign of Weakness) Breakdown (Phase D Markdown)
    # =========================================================================
    broke_ice = current_close < ice * 0.985
    expanding_down_vol = rvol >= 1.25 and clv <= 0.35
    if broke_ice and (expanding_down_vol or current_close < ice * 0.97):
        confidence = 88 if expanding_down_vol else 80
        entry = round(current_close, 2)
        stop_loss = round(max(ice * 1.025, entry + max(atr * 1.0, entry * 0.02)), 2)
        risk = max(0.01, stop_loss - entry)
        target1 = round(max(0.05, min(pf_down_t1, entry - max(risk * 1.6, atr * 1.5))), 2)
        target2 = round(max(0.02, min(pf_down_t2, target1 - max(risk * 1.2, atr))), 2)
        rr_ratio = round((entry - target1) / risk, 2) if risk > 0 else 2.6
        
        detected_setups.append({
            'setup_key': 'sow',
            'name': 'Sign of Weakness (SOW)',
            'phase': 'Phase D (Markdown Breakdown)',
            'phase_letter': 'D',
            'sub_type': 'Fall Through The Ice',
            'direction': 'BEARISH',
            'confidence': confidence,
            'entry': entry,
            'stop_loss': stop_loss,
            'target_1': target1,
            'target_1_label': 'The Ice Breakdown (T1)',
            'target_2': target2,
            'target_2_label': 'Markdown P&F Count (T2)',
            'macro_pf_target': round(pf_down_t3, 2),
            'macro_pf_gain': pf_down_gain_t3,
            'risk_reward': rr_ratio,
            'description': f"Markdown initiation! Stock broke down through The Ice support (${ice:.2f}) on heavy volume ({rvol:.1f}x). Floating demand has vanished, activating Point & Figure markdown targets."
        })
        wyckoff_phase = "Phase D (SOW Markdown)"
        phase_letter = 'D'
        wyckoff_score = 20
        effort_result_bias = "Supply Expansion / Breakdown (Bearish)"

    # =========================================================================
    # 2. DISTRIBUTION: UTAD (Upthrust After Distribution) (Phase C Trap)
    # =========================================================================
    spiked_creek = max_recent_high >= creek * 1.005
    is_red_close = current_close <= float(curr['Open'])
    meaningful_rejection = (max_recent_high - current_close) >= max(0.75 * atr, max_recent_high * 0.015)
    failed_rejection = (current_close < creek * 0.996) and is_red_close and (clv <= 0.42) and meaningful_rejection
    is_distribution_location = (pos_in_52w >= 50.0) or (dd_from_high > -22.0)
    demand_uptrend_veto = (ww_dir == 'DEMAND' and ww_ratio >= 2.0 and current_close > sma20 and sma20 >= sma50 * 0.99)
    has_heavy_supply = (up_down_vol <= 0.85) or (ww_dir == 'SUPPLY' and (rvol >= 1.15 or up_down_vol <= 0.95))

    if spiked_creek and failed_rejection and is_distribution_location and has_heavy_supply and not demand_uptrend_veto and not detected_setups:
        confidence = 88
        entry = round(current_close, 2)
        stop_loss = round(max_recent_high * 1.015, 2)
        risk = max(0.01, stop_loss - entry)
        target1 = round(ice, 2)
        target2 = round(pf_down_t1, 2)
        rr_ratio = round((entry - target1) / risk, 2) if risk > 0 else 2.8
        
        detected_setups.append({
            'setup_key': 'utad',
            'name': 'Upthrust After Distribution (UTAD)',
            'phase': 'Phase C (Distribution Trap)',
            'phase_letter': 'C',
            'sub_type': 'Bull Trap / Rejection',
            'direction': 'BEARISH',
            'confidence': confidence,
            'entry': entry,
            'stop_loss': stop_loss,
            'target_1': target1,
            'target_1_label': 'The Ice Support (T1)',
            'target_2': target2,
            'target_2_label': 'Distribution Breakdown (T2)',
            'macro_pf_target': round(pf_down_t2, 2),
            'macro_pf_gain': pf_down_gain_t2,
            'risk_reward': rr_ratio,
            'description': f"Distribution trap! Spiked above Buying Climax resistance (BC ${creek:.2f}) up to ${max_recent_high:.2f} but rejected hard back into range on heavy supply ({up_down_vol}x vol flow, pos in 52W: {pos_in_52w:.1f}%). Institutional distribution footprint after {base_bars} bars of building cause targeting breakdown through The Ice (${ice:.2f})."
        })
        wyckoff_phase = "Phase C (UTAD Trap)"
        phase_letter = 'C'
        wyckoff_score = 28
        effort_result_bias = "Upthrust Rejection (Bearish Distribution)"

    # =========================================================================
    # 3. ACCUMULATION: PHASE E - Unfolded Markup Trend (Above Creek Expansion)
    # =========================================================================
    is_above_creek = current_close >= creek * 1.015
    trend_aligned = (current_close > sma20) and (sma20 >= sma50 * 0.995)
    has_volume_support = (up_down_vol >= 0.95) or (ww_dir == 'DEMAND')
    sustained_above = (recent_6['Close'] >= creek * 0.998).sum() >= 4

    if is_above_creek and trend_aligned and has_volume_support and (sustained_above or up_down_vol >= 1.05) and not detected_setups:
        pe = compute_phase_e_overextended_playbook(df, creek=creek, ice=ice, atr=atr, current_close=current_close, sma20=sma20, sma50=sma50)
        phase_e_playbook = pe
        is_climax_block = pe['playbook_key'] == 'CLIMAX_DO_NOT_CHASE'

        if is_climax_block:
            confidence = 62
            wyckoff_score = max(wyckoff_score, 62)
            effort_result_bias = "Buying Climax / Exhaustion Risk (Do Not Chase)"
        elif pe['playbook_key'] in ('STEPPING_STONE', 'HEALTHY_EARLY_MARKUP'):
            confidence = 94 if (trend_aligned and up_down_vol >= 1.05) else 89
            wyckoff_score = max(wyckoff_score, confidence)
            effort_result_bias = (
                "Stepping Stone Time Correction (Low Supply)"
                if pe['playbook_key'] == 'STEPPING_STONE'
                else "Unfolded Markup / Open Trend Expansion (Bullish)"
            )
        elif pe['playbook_key'] == 'AVWAP_HVN_PULLBACK':
            confidence = 89
            wyckoff_score = max(wyckoff_score, 89)
            effort_result_bias = "Stretched Markup • Wait for JAC-AVWAP / HVN Reset"
        else:
            confidence = 84
            wyckoff_score = max(wyckoff_score, 84)
            effort_result_bias = "Overextended Runaway • Use 25–33% Pilot Sizing"

        if up_down_vol < 1.0 and not is_climax_block:
            confidence = min(confidence, 82)
            wyckoff_score = min(wyckoff_score, 82)

        lcr = pe.get('last_candle_rejection') or {}
        if lcr.get('is_rejection') and not is_climax_block:
            confidence = min(79, max(65, confidence - 10))
            wyckoff_score = min(79, max(65, wyckoff_score - 10))
            effort_result_bias = f"⚠️ Last-Bar Rejection ({lcr.get('pattern', 'Upper Wick')})"

        entry = pe['entry_price']
        stop_loss = pe['stop_price']
        risk = max(0.01, abs(entry - stop_loss))
        target1 = round(max(pf_target_t1, entry + 2.0 * risk), 2)
        target2 = round(max(pf_target_t2, entry + 3.5 * risk), 2)
        rr_ratio = round((target1 - entry) / risk, 2) if risk > 0 else 2.5

        pe_desc = (
            f"Phase E markup above The Creek (${creek:.2f}) — "
            f"+{pe['ext_20_atr']} ATR ({pe['ext_20_pct']:+.1f}%) vs 20 SMA, "
            f"+{pe['ext_50_atr']} ATR ({pe['ext_50_pct']:+.1f}%) vs 50 SMA. "
            f"Playbook: {pe['playbook_label']} | Sizing: {pe['sizing_label']} | "
            f"JAC-AVWAP ${pe['jac_avwap']:.2f} (since {pe['jac_date']}) & HVN ${pe['post_jac_hvn']:.2f} | "
            f"8/10 EMA Trail: ${pe['trail_ema8']:.2f} / ${pe['trail_ema10']:.2f}."
        )

        detected_setups.append({
            'setup_key': 'phase_e_markup',
            'name': 'Phase E Markup Trend',
            'phase': 'Phase E (Unfolded Markup)',
            'phase_letter': 'E',
            'sub_type': pe['playbook_label'],
            'direction': 'BULLISH',
            'confidence': confidence,
            'entry': entry,
            'stop_loss': stop_loss,
            'target_1': target1,
            'target_1_label': 'Conservative P&F (T1)',
            'target_2': target2,
            'target_2_label': 'Standard Base P&F (T2)',
            'macro_pf_target': round(pf_target_t3, 2),
            'macro_pf_gain': pf_gain_t3,
            'risk_reward': rr_ratio,
            'description': pe_desc
        })
        wyckoff_phase = "Phase E (Unfolded Markup)"
        phase_letter = 'E'

    # =========================================================================
    # 4. ACCUMULATION: PHASE C - Springs (Schematic #1) & LPS (Schematic #2)
    # =========================================================================
    # Look back over recent 15 bars for a Spring shakeout below Ice
    recent_15 = df.iloc[-15:]
    spring_bar_info = None
    for idx_pos, (idx_val, b) in enumerate(recent_15.iterrows()):
        if b['Low'] < ice * 0.998 and (b['Close'] >= ice * 0.990 or current_close >= ice * 0.995):
            # Record historical spring bar details
            global_idx = df.index.get_loc(idx_val) if hasattr(df.index, 'get_loc') else int(df.index.get_loc(idx_val))
            date_str = b['Date'].strftime('%Y-%m-%d') if hasattr(b['Date'], 'strftime') else str(b['Date'])
            spring_bar_info = {
                'index': global_idx,
                'date': date_str,
                'low': round(float(b['Low']), 2),
                'rvol': float(b['RVOL']) if not pd.isna(b['RVOL']) else 1.0
            }
            break

    is_heavy_red_breakdown = (rvol >= 1.3 and clv <= 0.25 and current_close < float(curr['Open']))
    if spring_bar_info is not None and current_close >= ice and not is_heavy_red_breakdown and not detected_setups:
        # Check if price has already advanced into upper/mid range -> Phase D transition!
        is_phase_d_advance = range_pos >= 45.0 or current_close >= (ice + creek) / 2.0
        
        spring_type = "Type 2 (Low-Volume Test)" if spring_bar_info['rvol'] < 1.1 else "Type 1 (Stopping Shakeout)"
        confidence = 90 if current_close > ice * 1.01 else 82
        entry = round(current_close, 2)
        stop_loss = round(min_recent_low * 0.985, 2)
        risk = max(0.01, entry - stop_loss)
        target1 = round(creek, 2)
        target2 = round(pf_target_t1, 2)
        rr_ratio = round((target1 - entry) / risk, 2) if risk > 0 else 3.0
        
        if is_phase_d_advance:
            setup_key = 'phase_d_post_spring'
            phase_name = 'Phase D (Post-Spring Markup)'
            phase_ltr = 'D'
            desc = f"Phase D Sign of Strength advance following Phase C Spring! Price pierced SC support (${ice:.2f}) down to ${spring_bar_info['low']:.2f} on {spring_bar_info['date']} and has advanced to {range_pos:.1f}% range position (${current_close:.2f})."
        else:
            setup_key = 'spring'
            phase_name = 'Phase C (Spring)'
            phase_ltr = 'C'
            desc = f"Bear trap identified! Price pierced Selling Climax support (${ice:.2f}) down to ${spring_bar_info['low']:.2f} on {spring_bar_info['date']} and immediately reclaimed the range. {spring_type} confirms exhausted supply after {base_bars} bars ({cal_days}d) of cause."

        detected_setups.append({
            'setup_key': setup_key,
            'name': 'Post-Spring Markup (Phase D)' if is_phase_d_advance else 'Spring / Shakeout',
            'phase': phase_name,
            'phase_letter': phase_ltr,
            'sub_type': spring_type,
            'direction': 'BULLISH',
            'confidence': confidence,
            'entry': entry,
            'stop_loss': stop_loss,
            'target_1': target1,
            'target_1_label': 'The Creek Target (T1)',
            'target_2': target2,
            'target_2_label': 'Post-Spring Expansion (T2)',
            'macro_pf_target': round(pf_target_t2, 2),
            'macro_pf_gain': pf_gain_t2,
            'risk_reward': rr_ratio,
            'spring_bar_idx': spring_bar_info['index'],
            'spring_bar_date': spring_bar_info['date'],
            'spring_bar_low': spring_bar_info['low'],
            'description': desc
        })
        wyckoff_phase = phase_name
        phase_letter = phase_ltr
        wyckoff_score = max(wyckoff_score, 88)
        effort_result_bias = "Post-Spring Demand Advance (Bullish)" if is_phase_d_advance else "Smart Money Absorption (Bullish)"

    # Schematic #2: Phase C LPS (Higher Low Test on VDU without Spring)
    tested_lower_tr = (min_recent_low >= ice * 0.995) and (min_recent_low <= ice + 0.48 * height)
    vdu_confirmed = (rvol <= 0.92 or vdu_index <= 0.85 or (recent_6['RVOL'] <= 0.78).any())
    turning_up = (clv >= 0.45 or current_close > prev1['Close']) and base_bars >= 18
    still_in_test_range = range_pos <= 62.0
    
    if tested_lower_tr and vdu_confirmed and turning_up and still_in_test_range and not detected_setups:
        confidence = 85
        entry = round(current_close, 2)
        stop_loss = round(min_recent_low * 0.985, 2)
        risk = max(0.01, entry - stop_loss)
        target1 = round(creek, 2)
        target2 = round(pf_target_t1, 2)
        rr_ratio = round((target1 - entry) / risk, 2) if risk > 0 else 3.1
        
        dist_to_ice = ((min_recent_low - ice) / ice) * 100.0
        detected_setups.append({
            'setup_key': 'phase_c_lps',
            'name': 'Phase C Last Point of Support (LPS)',
            'phase': 'Phase C (The Test: LPS)',
            'phase_letter': 'C',
            'sub_type': 'Schematic #2 Dry Higher Low',
            'direction': 'BULLISH',
            'confidence': confidence,
            'entry': entry,
            'stop_loss': stop_loss,
            'target_1': target1,
            'target_1_label': 'The Creek Target (T1)',
            'target_2': target2,
            'target_2_label': 'Phase D Expansion (T2)',
            'macro_pf_target': round(pf_target_t2, 2),
            'macro_pf_gain': pf_gain_t2,
            'risk_reward': rr_ratio,
            'description': f"Wyckoff Accumulation Schematic #2 confirmed! Formed a clean higher-low test at ${min_recent_low:.2f} ({dist_to_ice:.1f}% above SC support ${ice:.2f}) on Volume Dry-Up ({rvol:.2f}x RVOL, VDU: {vdu_index:.2f}x). Sellers are exhausted without needing a spring break."
        })
        wyckoff_phase = "Phase C (LPS Higher Low Test)"
        phase_letter = 'C'
        wyckoff_score = max(wyckoff_score, 85)
        effort_result_bias = "Volume Dry-Up / Supply Exhaustion (Bullish)"

    # =========================================================================
    # =========================================================================
    # 5. ACCUMULATION: PHASE D - Transition to Markup (SOS / LPS / JAC / BUEC)
    # =========================================================================
    # Wyckoff Law of Cause and Effect: Phase D represents the transition into markup
    # AFTER substantial Cause (Phase B) has been built across the trading range.
    has_sufficient_cause = base_bars >= 25 or range_pos >= 75.0 or current_close >= creek * 0.98

    # Prior SOS Jump across Creek in recent 25 bars
    prior_sos = any(df.iloc[-25:]['Close'] >= creek * 0.995) or any(df.iloc[-25:]['High'] >= creek * 1.005)
    near_creek_support = (current_close >= creek * 0.985 and current_close <= creek * 1.035)
    volume_digesting = (rvol <= 1.25 and clv >= 0.35) or (vdu_index <= 0.95)
    is_pulling_back_from_sos = max_recent_high >= creek * 1.005 and current_close < max_recent_high * 0.99

    # Case D2: Back-Up to the Edge of the Creek (BUEC / LPS) - Stock jumped Creek and is retesting support
    lps_reclaim_bar = (clv >= 0.48) and (current_close >= float(curr['Open']) * 0.995) and (current_close >= sma20 * 0.985) and (up_down_vol >= 0.98)
    if has_sufficient_cause and prior_sos and near_creek_support and is_pulling_back_from_sos and volume_digesting and lps_reclaim_bar and not detected_setups:
        confidence = 90
        entry = round(current_close, 2)
        stop_loss = round(creek * 0.95, 2)
        risk = max(0.01, entry - stop_loss)
        target1 = round(pf_target_t1, 2)
        target2 = round(pf_target_t2, 2)
        rr_ratio = round((target1 - entry) / risk, 2) if risk > 0 else 3.2
        
        detected_setups.append({
            'setup_key': 'lps',
            'name': 'Back-Up to Creek (BUEC / LPS)',
            'phase': 'Phase D (Back-Up Retest)',
            'phase_letter': 'D',
            'sub_type': 'Back-Up to Edge of Creek (BUEC)',
            'direction': 'BULLISH',
            'confidence': confidence,
            'entry': entry,
            'stop_loss': stop_loss,
            'target_1': target1,
            'target_1_label': 'Phase D Continuation (T1)',
            'target_2': target2,
            'target_2_label': 'Standard Base P&F (T2)',
            'macro_pf_target': round(pf_target_t3, 2),
            'macro_pf_gain': pf_gain_t3,
            'risk_reward': rr_ratio,
            'description': f"Low-risk continuation entry! Jumped Creek to ${max_recent_high:.2f} and is now testing broken Creek resistance (${creek:.2f}) as new support on digesting volume ({rvol:.2f}x). Confirms old resistance has flipped to support."
        })
        wyckoff_phase = "Phase D (BUEC / LPS Retest)"
        phase_letter = 'D'
        wyckoff_score = max(wyckoff_score, 89)
        effort_result_bias = "Supply Exhaustion / VDU at Creek (Bullish)"

    # Case D1: Breaking / testing Creek on expanding volume (SOS / JAC)
    is_breaking_creek = (current_close >= creek * 0.992) or (float(prev1['Close']) >= creek * 0.992) or (max_recent_high >= creek * 1.005 and range_pos >= 80.0)
    high_volume_break = (rvol >= 1.15) or (float(prev1['RVOL']) >= 1.15) or ((recent_6['RVOL'] >= 1.25).any())
    bullish_spread = (clv >= 0.40) or (float(prev1['CLV']) >= 0.50) or (current_close >= creek * 0.995)
    
    if has_sufficient_cause and is_breaking_creek and (high_volume_break or current_close >= creek) and bullish_spread and not detected_setups:
        confidence = 92 if rvol >= 1.6 else 85
        entry = round(current_close, 2)
        stop_loss = round(ice + 0.7 * height, 2)
        risk = max(0.01, entry - stop_loss)
        target1 = round(pf_target_t1, 2)
        target2 = round(pf_target_t2, 2)
        rr_ratio = round((target1 - entry) / risk, 2) if risk > 0 else 2.8
        
        detected_setups.append({
            'setup_key': 'sos',
            'name': 'Sign of Strength (SOS / JAC)',
            'phase': 'Phase D (Markup Entry)',
            'phase_letter': 'D',
            'sub_type': 'Jump Across The Creek',
            'direction': 'BULLISH',
            'confidence': confidence,
            'entry': entry,
            'stop_loss': stop_loss,
            'target_1': target1,
            'target_1_label': 'Phase D Expansion (T1)',
            'target_2': target2,
            'target_2_label': 'Standard Base P&F (T2)',
            'macro_pf_target': round(pf_target_t3, 2),
            'macro_pf_gain': pf_gain_t3,
            'risk_reward': rr_ratio,
            'description': f"Institutional expansion! Stock jumped across The Creek (${creek:.2f}) on {rvol:.1f}x relative volume. Built {base_bars} bars ({cal_days}d) of cause with {up_down_vol}x up-volume accumulation."
        })
        wyckoff_phase = "Phase D (SOS Breakout)"
        phase_letter = 'D'
        wyckoff_score = max(wyckoff_score, 90)
        effort_result_bias = "High Demand Effort, Strong Result (Bullish)"

    # Case D2b: Fallback Back-Up to the Edge of the Creek (BU / LPS) if not caught above
    if has_sufficient_cause and prior_sos and near_creek_support and volume_digesting and lps_reclaim_bar and not detected_setups:
        confidence = 88
        entry = round(current_close, 2)
        stop_loss = round(creek * 0.95, 2)
        risk = max(0.01, entry - stop_loss)
        target1 = round(pf_target_t1, 2)
        target2 = round(pf_target_t2, 2)
        rr_ratio = round((target1 - entry) / risk, 2) if risk > 0 else 3.2
        
        detected_setups.append({
            'setup_key': 'lps',
            'name': 'Back-Up to Creek (BUEC / LPS)',
            'phase': 'Phase D (Back-Up Retest)',
            'phase_letter': 'D',
            'sub_type': 'Back-Up to Edge of Creek (BUEC)',
            'direction': 'BULLISH',
            'confidence': confidence,
            'entry': entry,
            'stop_loss': stop_loss,
            'target_1': target1,
            'target_1_label': 'Phase D Continuation (T1)',
            'target_2': target2,
            'target_2_label': 'Standard Base P&F (T2)',
            'macro_pf_target': round(pf_target_t3, 2),
            'macro_pf_gain': pf_gain_t3,
            'risk_reward': rr_ratio,
            'description': f"Low-risk continuation entry! Testing broken Creek resistance (${creek:.2f}) as new support on dry volume ({rvol:.2f}x). Confirms old resistance has flipped to support."
        })
        wyckoff_phase = "Phase D (BUEC / LPS Retest)"
        phase_letter = 'D'
        wyckoff_score = max(wyckoff_score, 88)
        effort_result_bias = "Supply Exhaustion / VDU at Creek (Bullish)"

    # Case D3: Phase D Internal Markup Advance (requires mature cause)
    advancing_upper_range = has_sufficient_cause and range_pos >= 65.0 and base_bars >= 42
    favorable_demand = (up_down_vol >= 1.05) or (current_close > sma20 and pos_in_52w >= 45.0)
    
    if advancing_upper_range and favorable_demand and not detected_setups:
        confidence = 83
        entry = round(current_close, 2)
        stop_loss = round(mid * 0.98, 2)
        risk = max(0.01, entry - stop_loss)
        target1 = round(creek, 2)
        target2 = round(pf_target_t1, 2)
        rr_ratio = round((target1 - entry) / risk, 2) if risk > 0 else 2.6
        
        detected_setups.append({
            'setup_key': 'markup_advance',
            'name': 'Phase D Markup Advance',
            'phase': 'Phase D (Internal Markup)',
            'phase_letter': 'D',
            'sub_type': 'Advancing to Creek',
            'direction': 'BULLISH',
            'confidence': confidence,
            'entry': entry,
            'stop_loss': stop_loss,
            'target_1': target1,
            'target_1_label': 'The Creek Target (T1)',
            'target_2': target2,
            'target_2_label': 'Post-JAC Objective (T2)',
            'macro_pf_target': round(pf_target_t2, 2),
            'macro_pf_gain': pf_gain_t2,
            'risk_reward': rr_ratio,
            'description': f"Phase D momentum expansion inside the trading range! Stock is advancing towards The Creek (${creek:.2f}) at {range_pos:.1f}% TR position with dominant institutional buying flow ({up_down_vol}x volume accumulation)."
        })
        wyckoff_phase = "Phase D (Internal Markup)"
        phase_letter = 'D'
        wyckoff_score = max(wyckoff_score, 82)
        effort_result_bias = "Demand Wave Dominance (Bullish)"

    # Case D4: Phase D Upper Range Guardrail (requires mature cause)
    if has_sufficient_cause and range_pos >= 78.0 and not detected_setups:
        confidence = 82
        entry = round(current_close, 2)
        stop_loss = round(ice + 0.65 * height, 2)
        risk = max(0.01, entry - stop_loss)
        target1 = round(creek * 1.01, 2)
        target2 = round(pf_target_t1, 2)
        rr_ratio = round((target1 - entry) / risk, 2) if risk > 0 else 2.5
        
        detected_setups.append({
            'setup_key': 'markup_advance',
            'name': 'Phase D Markup Advance',
            'phase': 'Phase D (Internal Markup)',
            'phase_letter': 'D',
            'sub_type': 'Testing The Creek',
            'direction': 'BULLISH',
            'confidence': confidence,
            'entry': entry,
            'stop_loss': stop_loss,
            'target_1': target1,
            'target_1_label': 'The Creek Target (T1)',
            'target_2': target2,
            'target_2_label': 'Post-JAC Objective (T2)',
            'macro_pf_target': round(pf_target_t2, 2),
            'macro_pf_gain': pf_gain_t2,
            'risk_reward': rr_ratio,
            'description': f"Phase D momentum expansion inside the trading range! Stock has rallied to {range_pos:.1f}% TR position near The Creek (${creek:.2f}) after building {base_bars} bars ({cal_days}d) of cause. Floating supply absorbed; transitioning into markup."
        })
        wyckoff_phase = "Phase D (Internal Markup)"
        phase_letter = 'D'
        wyckoff_score = max(wyckoff_score, 82)
        effort_result_bias = "Markup Advance / Supply Absorbed (Bullish)"

    # Case B1: Young Base Advancing / Building Cause at Resistance
    if not has_sufficient_cause and range_pos >= 60.0 and not detected_setups:
        confidence = 82
        entry = round(current_close, 2)
        stop_loss = round(ice + 0.5 * height, 2)
        risk = max(0.01, entry - stop_loss)
        target1 = round(creek, 2)
        target2 = round(pf_target_t1, 2)
        rr_ratio = round((target1 - entry) / risk, 2) if risk > 0 else 2.4
        
        detected_setups.append({
            'setup_key': 'absorption',
            'name': 'Supply Absorption (Phase B)',
            'phase': 'Phase B (Building Cause)',
            'phase_letter': 'B',
            'sub_type': 'Testing Resistance in Phase B',
            'direction': 'BULLISH',
            'confidence': confidence,
            'entry': entry,
            'stop_loss': stop_loss,
            'target_1': target1,
            'target_1_label': 'Creek Ceiling (T1)',
            'target_2': target2,
            'target_2_label': 'Conservative P&F (T2)',
            'macro_pf_target': round(pf_target_t2, 2),
            'macro_pf_gain': pf_gain_t2,
            'risk_reward': rr_ratio,
            'description': f"Developing accumulation base ({base_bars} bars / {cal_days}d). Stock completed its initial relief rally off Selling Climax (${ice:.2f}) to establish The Creek (${creek:.2f}) and is now building Phase B horizontal cause to absorb overhead floating supply."
        })
        wyckoff_phase = "Phase B (Absorption / Building Cause)"
        phase_letter = 'B'
        wyckoff_score = 78
        effort_result_bias = "Phase B Cause Building / Supply Absorption"

    # =========================================================================
    # 6. ACCUMULATION: PHASE A - Stopping Action (SC / AR / ST Active)
    # =========================================================================
    is_young_base = base_bars <= 25
    is_near_stopping_zone = range_pos <= 45.0 or (current_close <= ice + 0.40 * height)
    
    if is_young_base and is_near_stopping_zone and not detected_setups:
        confidence = 74
        entry = round(current_close, 2)
        stop_loss = round(ice * 0.97, 2)
        risk = max(0.01, entry - stop_loss)
        target1 = round(mid, 2)
        target2 = round(creek, 2)
        rr_ratio = round((target1 - entry) / risk, 2) if risk > 0 else 2.2
        
        detected_setups.append({
            'setup_key': 'stopping_action',
            'name': 'Phase A Stopping Action',
            'phase': 'Phase A (Stopping Action)',
            'phase_letter': 'A',
            'sub_type': 'SC / AR / ST Formation',
            'direction': 'NEUTRAL_BULLISH',
            'confidence': confidence,
            'entry': entry,
            'stop_loss': stop_loss,
            'target_1': target1,
            'target_1_label': 'Range Midpoint (T1)',
            'target_2': target2,
            'target_2_label': 'The Creek Resistance (T2)',
            'macro_pf_target': round(pf_target_t2, 2),
            'macro_pf_gain': pf_gain_t2,
            'risk_reward': rr_ratio,
            'description': f"Prior markdown halted by institutional stopping action! Establishing the trading range collars (Selling Climax support ${ice:.2f}, Automatic Rally ${creek:.2f}). Currently forming secondary tests to absorb residual selling."
        })
        wyckoff_phase = "Phase A (Stopping Action)"
        phase_letter = 'A'
        wyckoff_score = 65
        effort_result_bias = "Stopping Action Absorption (Phase A)"

    # =========================================================================
    # 7. PHASE B: Building Cause & Consolidation
    # =========================================================================
    if not detected_setups:
        # Check for Supply Absorption coiling at Creek
        in_upper_bracket = current_close >= (ice + 0.72 * height) and current_close <= (creek * 1.01)
        recent_5_closes = df.iloc[-5:]['Close'].values
        tight_range = (np.max(recent_5_closes) - np.min(recent_5_closes)) / (current_close + 1e-6) < 0.048
        
        if in_upper_bracket and tight_range and clv >= 0.42:
            confidence = 80
            entry = round(current_close, 2)
            stop_loss = round(ice + 0.5 * height, 2)
            risk = max(0.01, entry - stop_loss)
            target1 = round(creek * 1.02, 2)
            target2 = round(pf_target_t1, 2)
            rr_ratio = round((target1 - entry) / risk, 2) if risk > 0 else 2.5
            
            detected_setups.append({
                'setup_key': 'absorption',
                'name': 'Supply Absorption',
                'phase': 'Phase B/C (Pre-Breakout)',
                'phase_letter': 'B',
                'sub_type': 'Coiling at The Creek',
                'direction': 'BULLISH',
                'confidence': confidence,
                'entry': entry,
                'stop_loss': stop_loss,
                'target_1': target1,
                'target_1_label': 'Creek Breakout Pivot (T1)',
                'target_2': target2,
                'target_2_label': 'Conservative P&F (T2)',
                'macro_pf_target': round(pf_target_t2, 2),
                'macro_pf_gain': pf_gain_t2,
                'risk_reward': rr_ratio,
                'description': f"Institutional absorption underway! Price is hovering tightly under The Creek (${creek:.2f}) for {base_bars} bars ({cal_days}d), absorbing floating supply before markup."
            })
            wyckoff_phase = "Phase B/C (Absorption)"
            phase_letter = 'B'
            wyckoff_score = max(wyckoff_score, 78)
            effort_result_bias = "Absorption at Resistance (Bullish)"
        elif current_close >= mid:
            wyckoff_phase = "Phase B (Building Cause)"
            phase_letter = 'B'
            wyckoff_score = 62
            effort_result_bias = "Upper Range Equilibrium"
            primary_setup = {
                'setup_key': 'base_acc',
                'name': 'Base Accumulation (TR)',
                'phase': 'Phase B (Building Cause)',
                'phase_letter': 'B',
                'sub_type': 'Upper Trading Range',
                'direction': 'NEUTRAL_BULLISH',
                'confidence': 65,
                'entry': round(current_close, 2),
                'stop_loss': round(ice * 0.98, 2),
                'target_1': round(creek, 2),
                'target_1_label': 'The Creek Resistance (T1)',
                'target_2': round(pf_target_t1, 2),
                'target_2_label': 'Phase C/D Expansion (T2)',
                'macro_pf_target': round(pf_target_t2, 2),
                'macro_pf_gain': pf_gain_t2,
                'risk_reward': 2.1,
                'description': f"Stock is building cause inside an established Trading Range between ${ice:.2f} and ${creek:.2f} for {base_bars} bars ({cal_days}d). Tactical targets reflect intra-range bounds; secular P&F target (${pf_target:.2f}, +{pf_gain_pct}%) activates upon Phase D confirmation (Jump Across the Creek)."
            }
            detected_setups.append(primary_setup)
        else:
            wyckoff_phase = "Phase B (Consolidation)"
            phase_letter = 'B'
            wyckoff_score = 48
            effort_result_bias = "Lower Range Consolidation"
            primary_setup = {
                'setup_key': 'base_neut',
                'name': 'Range Consolidation',
                'phase': 'Phase B (Consolidation)',
                'phase_letter': 'B',
                'sub_type': 'Lower Trading Range',
                'direction': 'NEUTRAL',
                'confidence': 50,
                'entry': round(current_close, 2),
                'stop_loss': round(ice * 0.97, 2),
                'target_1': round(mid, 2),
                'target_1_label': 'Range Midpoint (T1)',
                'target_2': round(creek, 2),
                'target_2_label': 'The Creek Resistance (T2)',
                'macro_pf_target': round(pf_target_t2, 2),
                'macro_pf_gain': pf_gain_t2,
                'risk_reward': 1.8,
                'description': f"Trading inside lower range band for {base_bars} bars ({cal_days}d). Tactical targets reflect intra-range mean reversion. Secular Point & Figure target (${pf_target:.2f}, +{pf_gain_pct}%) activates only upon Phase D confirmation (Jump Across the Creek). Monitor for Phase C test (Spring or LPS)."
            }
            detected_setups.append(primary_setup)

    def _enforce_wyckoff_brackets(setup, atr_val):
        """Guarantees strict directional Stop < Entry < T1 < T2 (Long) or T2 < T1 < Entry < Stop (Short)."""
        e = float(setup.get('entry') or current_close)
        s = float(setup.get('stop_loss') or e)
        t1 = float(setup.get('target_1') or e)
        t2 = float(setup.get('target_2') or t1)
        d = setup.get('direction', 'BULLISH')
        min_buf = max(atr_val * 0.8, e * 0.015, 0.05)

        if d == 'BEARISH':
            s = round(max(s, e + min_buf), 2)
            rk = max(0.01, s - e)
            t1 = round(max(0.05, min(t1, e - max(rk * 1.5, atr_val * 1.2))), 2)
            t2 = round(max(0.02, min(t2, t1 - max(rk * 0.8, atr_val * 0.8))), 2)
            if t2 >= t1:
                t2 = round(max(0.01, t1 * 0.94), 2)
            rr = round((e - t1) / rk, 2)
        else:
            s = round(max(0.05, min(s, e - min_buf)), 2)
            rk = max(0.01, e - s)
            t1 = round(max(t1, e + max(rk * 1.5, atr_val * 1.2)), 2)
            t2 = round(max(t2, t1 + max(rk * 0.8, atr_val * 0.8)), 2)
            rr = round((t1 - e) / rk, 2)

        setup['entry'] = round(e, 2)
        setup['stop_loss'] = s
        setup['target_1'] = t1
        setup['target_2'] = t2
        setup['risk_reward'] = max(0.5, rr)
        return setup

    for idx_s in range(len(detected_setups)):
        detected_setups[idx_s] = _enforce_wyckoff_brackets(detected_setups[idx_s], atr)

    detected_setups.sort(key=lambda s: s['confidence'], reverse=True)
    primary_setup = detected_setups[0]

    direction = primary_setup.get('direction', 'BULLISH')
    is_bearish = direction == 'BEARISH'
    is_phase_b = phase_letter == 'B' or 'Phase B' in wyckoff_phase

    if is_bearish:
        tr['effect_type'] = 'MARKDOWN'
        tr['upper_collar_name'] = 'Buying Climax (BC) / Supply Resistance'
        tr['lower_collar_name'] = 'The Ice (Breakdown Pivot)'
    elif is_phase_b:
        tr['effect_type'] = 'CONDITIONAL_PHASE_B'
        tr['upper_collar_name'] = 'Range Ceiling (Preliminary Supply)'
        tr['lower_collar_name'] = 'Range Floor (Preliminary Support)'
    else:
        tr['effect_type'] = 'MARKUP'
        tr['upper_collar_name'] = 'The Creek (Jump Resistance)'
        tr['lower_collar_name'] = 'The Ice / Primary Support'

    return {
        'ticker': ticker,
        'current_price': round(current_close, 2),
        'pct_change': round(float(curr['Pct_Change']), 2),
        'trading_range': tr,
        'rvol': round(rvol, 2),
        'spread_ratio': round(float(curr['Spread_Ratio']), 2),
        'clv': round(clv, 2),
        'wyckoff_phase': wyckoff_phase,
        'phase_letter': phase_letter,
        'wyckoff_score': wyckoff_score,
        'effort_result_bias': effort_result_bias,
        'primary_setup': primary_setup,
        'all_setups': detected_setups,
        'phase_e_playbook': phase_e_playbook,
    }

def compute_wyckoff_phase_progression(wyckoff_phase, setup_key, base_bars, current_close, creek, ice, phase_letter=None, direction='BULLISH'):
    """Computes Wyckoff Phase A-E progression, completion percentage, and active criteria with 100% phase synchronization and distinct Accumulation vs Distribution schematics."""
    current_price = current_close
    if not phase_letter:
        if 'Phase E' in wyckoff_phase or setup_key in ['phase_e_markup', 'phase_e_markdown']:
            phase_letter = 'E'
        elif 'Phase D' in wyckoff_phase or setup_key in ['sos', 'lps', 'markup_advance', 'sow']:
            phase_letter = 'D'
        elif 'Phase C' in wyckoff_phase or setup_key in ['spring', 'phase_c_lps', 'utad']:
            phase_letter = 'C'
        elif 'Phase A' in wyckoff_phase or setup_key == 'stopping_action':
            phase_letter = 'A'
        else:
            phase_letter = 'B'

    is_distribution = (direction == 'BEARISH') or (setup_key in ['utad', 'sow', 'lpsy', 'phase_e_markdown']) or ('Markdown' in wyckoff_phase)

    if is_distribution:
        schematic_type = 'DISTRIBUTION'
        if setup_key == 'utad':
            schematic_name = 'Wyckoff Distribution Schematic #1 (UTAD Climax Trap)'
        elif setup_key == 'sow':
            schematic_name = 'Wyckoff Distribution Schematic #2 (SOW Ice Breakdown)'
        elif phase_letter == 'E':
            schematic_name = 'Wyckoff Distribution Schematic (Phase E Markdown)'
        else:
            schematic_name = 'Wyckoff Distribution Schematic (Phase B Supply Building)'

        phases = [
            {'id': 'A', 'name': 'Phase A', 'role': 'Stopping Action', 'events': 'PSY • BC • AR • ST'},
            {'id': 'B', 'name': 'Phase B', 'role': 'Building Cause', 'events': 'Distribution • UT'},
            {'id': 'C', 'name': 'Phase C', 'role': 'The Test', 'events': 'UTAD • Terminal Trap'},
            {'id': 'D', 'name': 'Phase D', 'role': 'Markdown in Range', 'events': 'SOW • LPSY • Breakdown'},
            {'id': 'E', 'name': 'Phase E', 'role': 'Runaway Markdown', 'events': 'Waterfall • Markdown'}
        ]

        if phase_letter == 'E':
            phase_title = 'Phase E (Unfolded Markdown Cascade)'
            progress_pct = 100
            desc = "Runaway markdown phase underway outside and beneath the distribution range in cascading downward expansion."
            checklist = [
                {'title': 'Phase A: Stopping Action (PSY/BC/AR/ST)', 'done': True},
                {'title': 'Phase B: Horizontal Cause (Distribution)', 'done': True},
                {'title': 'Phase C: Upthrust Trap Confirmed (UTAD)', 'done': True},
                {'title': 'Phase D: Ice Support Breached (SOW)', 'done': True},
                {'title': 'Phase E: Sustained Markdown Cascade', 'done': True, 'active': True}
            ]
        elif phase_letter == 'D':
            phase_title = 'Phase D (Supply Dominance & Ice Breakdown)'
            progress_pct = 85
            desc = "Supply has completely overwhelmed demand. Price breaking through The Ice support with Signs of Weakness (SOW) and failed rallies (LPSY)."
            checklist = [
                {'title': 'Phase A: Stopping Action (PSY/BC/AR/ST)', 'done': True},
                {'title': 'Phase B: Horizontal Cause (Distribution)', 'done': True},
                {'title': 'Phase C: Upthrust Trap Confirmed', 'done': True},
                {'title': 'Phase D: Breakdown Below Ice (SOW/LPSY)', 'done': True, 'active': True},
                {'title': 'Phase E: Sustained Markdown Trend', 'done': False}
            ]
        elif phase_letter == 'C':
            phase_title = 'Phase C (The Distribution Test - UTAD)'
            progress_pct = 70
            desc = "Terminal distribution trap! Price staged an Upthrust After Distribution (UTAD) piercing above Buying Climax resistance to trap late buyers before the markdown cascade."
            checklist = [
                {'title': 'Phase A: Stopping Action (PSY/BC/AR/ST)', 'done': True},
                {'title': 'Phase B: Horizontal Cause (Distribution)', 'done': True},
                {'title': 'Phase C: Boundary Test Active (UTAD)', 'done': True, 'active': True},
                {'title': 'Phase D: Breakdown Below Ice (SOW)', 'done': False},
                {'title': 'Phase E: Sustained Markdown Trend', 'done': False}
            ]
        elif phase_letter == 'A':
            phase_title = 'Phase A (Stopping Prior Uptrend)'
            progress_pct = 20
            desc = "Halting prior markup via Preliminary Supply (PSY), Buying Climax (BC), Automatic Reaction (AR), and Secondary Test (ST)."
            checklist = [
                {'title': 'Phase A: Stopping Action (PSY/BC/AR/ST)', 'done': True, 'active': True},
                {'title': 'Phase B: Horizontal Cause (Distribution)', 'done': False},
                {'title': 'Phase C: Boundary Supply Test (UTAD)', 'done': False},
                {'title': 'Phase D: Breakdown Below Ice (SOW)', 'done': False},
                {'title': 'Phase E: Sustained Markdown Trend', 'done': False}
            ]
        else: # Phase B
            phase_title = 'Phase B (Building Distribution Cause)'
            progress_pct = 45
            desc = f"Institutional distribution in progress. Smart money liquidating inventory ({base_bars} bars) and testing buyer exhaustion with upthrusts (UT)."
            checklist = [
                {'title': 'Phase A: Stopping Action (PSY/BC/AR/ST)', 'done': True},
                {'title': 'Phase B: Horizontal Cause (Distribution)', 'done': True, 'active': True},
                {'title': 'Phase C: Boundary Supply Test (UTAD)', 'done': False},
                {'title': 'Phase D: Breakdown Below Ice (SOW)', 'done': False},
                {'title': 'Phase E: Sustained Markdown Trend', 'done': False}
            ]

    else: # ACCUMULATION
        schematic_type = 'ACCUMULATION'
        if setup_key == 'spring':
            schematic_name = 'Wyckoff Accumulation Schematic #1 (Spring & Shakeout)'
        elif setup_key in ['sos', 'lps', 'markup_advance']:
            schematic_name = 'Wyckoff Accumulation Schematic #2 (LPS & Creek Breakout)'
        elif phase_letter == 'B':
            schematic_name = 'Wyckoff Consolidation Schematic (Phase B Range Trading)'
        else:
            schematic_name = 'Wyckoff Accumulation Schematic (Markup Expansion)'

        phases = [
            {'id': 'A', 'name': 'Phase A', 'role': 'Stopping Action', 'events': 'PS • SC • AR • ST'},
            {'id': 'B', 'name': 'Phase B', 'role': 'Building Cause', 'events': 'Absorption • TR'},
            {'id': 'C', 'name': 'Phase C', 'role': 'The Test', 'events': 'Spring • LPS Test'},
            {'id': 'D', 'name': 'Phase D', 'role': 'Markup in Range', 'events': 'SOS • BUEC / LPS'},
            {'id': 'E', 'name': 'Phase E', 'role': 'Runaway Trend', 'events': 'Expansion • Markup'}
        ]

        if phase_letter == 'E':
            phase_title = 'Phase E (Unfolded Markup Expansion)'
            progress_pct = 100
            desc = "Runaway markup phase underway outside and above the accumulation base in open market expansion."
            checklist = [
                {'title': 'Phase A: Stopping Action (SC/AR/ST)', 'done': True},
                {'title': 'Phase B: Horizontal Cause Built', 'done': True},
                {'title': 'Phase C: Boundary Test Confirmed', 'done': True},
                {'title': 'Phase D: Jump Across Creek (SOS / JAC)', 'done': True},
                {'title': 'Phase D: Back-Up to Creek (BUEC / LPS)', 'done': True},
                {'title': 'Phase E: Sustained Markup Trend', 'done': True, 'active': True}
            ]
        elif phase_letter == 'D':
            is_buec = (setup_key in ['lps', 'buec']) or (current_price <= creek * 1.035 and setup_key != 'markup_advance')
            if is_buec:
                phase_title = 'Phase D (Back-Up to Creek - BUEC / LPS)'
                progress_pct = 90
                desc = "Demand has overcome supply. Price completed the Jump Across The Creek (SOS / JAC) and is now executing a Back-Up to Creek / Last Point of Support (BUEC / LPS) retest to confirm Creek as new support."
                checklist = [
                    {'title': 'Phase A: Stopping Action (SC/AR/ST)', 'done': True},
                    {'title': 'Phase B: Horizontal Cause Built', 'done': True},
                    {'title': 'Phase C: Boundary Test Confirmed', 'done': True},
                    {'title': 'Phase D: Jump Across Creek (SOS / JAC)', 'done': True},
                    {'title': 'Phase D: Back-Up to Creek (BUEC / LPS)', 'done': True, 'active': True},
                    {'title': 'Phase E: Sustained Markup Trend', 'done': False}
                ]
            else:
                phase_title = 'Phase D (Jump Across Creek - SOS / JAC)'
                progress_pct = 82
                desc = "Demand has overcome supply. Price is staging a high-momentum Sign of Strength (SOS / JAC) breakout across The Creek resistance."
                checklist = [
                    {'title': 'Phase A: Stopping Action (SC/AR/ST)', 'done': True},
                    {'title': 'Phase B: Horizontal Cause Built', 'done': True},
                    {'title': 'Phase C: Boundary Test Confirmed', 'done': True},
                    {'title': 'Phase D: Jump Across Creek (SOS / JAC)', 'done': True, 'active': True},
                    {'title': 'Phase D: Back-Up to Creek (BUEC / LPS)', 'done': False},
                    {'title': 'Phase E: Sustained Markup Trend', 'done': False}
                ]
        elif phase_letter == 'C':
            phase_title = 'Phase C (The Definitive Test)'
            progress_pct = 70
            desc = "Testing floating supply at boundary. Spring/LPS confirms lack of selling pressure before markup."
            checklist = [
                {'title': 'Phase A: Stopping Action (SC/AR/ST)', 'done': True},
                {'title': 'Phase B: Horizontal Cause Built', 'done': True},
                {'title': 'Phase C: Boundary Test Active', 'done': True, 'active': True},
                {'title': 'Phase D: Jump Across Creek (SOS / JAC)', 'done': False},
                {'title': 'Phase D: Back-Up to Creek (BUEC / LPS)', 'done': False},
                {'title': 'Phase E: Sustained Markup Trend', 'done': False}
            ]
        elif phase_letter == 'A':
            phase_title = 'Phase A (Stopping Action)'
            progress_pct = 20
            desc = "Halting prior markdown via Selling Climax (SC), Automatic Rally (AR), and Secondary Test (ST)."
            checklist = [
                {'title': 'Phase A: Stopping Action (SC/AR/ST)', 'done': True, 'active': True},
                {'title': 'Phase B: Horizontal Cause Building', 'done': False},
                {'title': 'Phase C: Boundary Supply Test', 'done': False},
                {'title': 'Phase D: Jump Across Creek (SOS / JAC)', 'done': False},
                {'title': 'Phase D: Back-Up to Creek (BUEC / LPS)', 'done': False},
                {'title': 'Phase E: Sustained Markup Trend', 'done': False}
            ]
        else: # Phase B
            phase_title = 'Phase B (Building Cause)'
            progress_pct = 45
            desc = f"Institutional accumulation in progress. Building horizontal cause ({base_bars} bars) while digesting floating supply."
            checklist = [
                {'title': 'Phase A: Stopping Action (SC/AR/ST)', 'done': True},
                {'title': 'Phase B: Horizontal Cause Building', 'done': True, 'active': True},
                {'title': 'Phase C: Boundary Supply Test', 'done': False},
                {'title': 'Phase D: Jump Across Creek (SOS / JAC)', 'done': False},
                {'title': 'Phase D: Back-Up to Creek (BUEC / LPS)', 'done': False},
                {'title': 'Phase E: Sustained Markup Trend', 'done': False}
            ]

    return {
        'current_phase': phase_letter,
        'schematic_type': schematic_type,
        'schematic_name': schematic_name,
        'phase_title': phase_title,
        'progress_pct': progress_pct,
        'description': desc,
        'checklist': checklist,
        'phases': phases
    }

def generate_annotated_chart_data(df, setup_result, limit_bars=260):
    """Constructs serialized candlestick and volume data with rich Wyckoff Phase A-E event markers."""
    if df is None or len(df) == 0:
        return {'candles': [], 'markers': []}

    if len(df) > limit_bars:
        df = df.iloc[-limit_bars:].reset_index(drop=True)

    tr = setup_result['trading_range']
    creek = tr['creek']
    ice = tr['ice']
    mid = tr['mid']
    base_bars = tr['cause_bars']
    primary = setup_result.get('primary_setup', {})
    direction = primary.get('direction', 'BULLISH')
    effect_type = tr.get('effect_type', 'MARKDOWN' if direction == 'BEARISH' else 'MARKUP')
    is_distribution = (direction == 'BEARISH') or (effect_type == 'MARKDOWN')
    
    candles = []
    markers = []
    
    highs = df['High'].values
    lows = df['Low'].values
    closes = df['Close'].values
    
    # 1. Base Window & Phase A Stopping Action Detection
    cause_start_date = tr.get('cause_start_date', '')
    onset_matches = df[df['Date'].astype(str).str.startswith(cause_start_date)] if cause_start_date else []
    if len(onset_matches) > 0:
        onset_idx = int(df.index.get_loc(onset_matches.index[0]))
    else:
        onset_idx = max(0, len(df) - 1 - base_bars)
    base_window = df.iloc[onset_idx:].reset_index(drop=True)
    if len(base_window) >= 6:
        if is_distribution:
            # DISTRIBUTION: Phase A stops the prior uptrend (PSY -> BC -> AR -> ST)
            # Find Buying Climax (BC) in early window of base
            bc_search_len = max(5, int(len(base_window) * 0.50))
            bc_local_idx = int(base_window.iloc[:bc_search_len]['High'].idxmax())
            bc_global_idx = onset_idx + bc_local_idx
            bc_date = df.iloc[bc_global_idx]['Date'].strftime('%Y-%m-%d')
            bc_price = round(float(highs[bc_global_idx]), 2)

            # Always mark Buying Climax (BC)
            markers.append({
                'index': bc_global_idx,
                'date': bc_date,
                'price': bc_price,
                'label': 'BC',
                'name': 'Buying Climax',
                'position': 'above',
                'color': '#ef4444'
            })

            # Base onset anchor only if separated from BC by at least 5 bars
            if bc_global_idx - onset_idx >= 5:
                markers.append({
                    'index': onset_idx,
                    'date': df.iloc[onset_idx]['Date'].strftime('%Y-%m-%d'),
                    'price': round(float(highs[onset_idx]), 2),
                    'label': 'DIST ONSET',
                    'name': 'Distribution Window Anchor',
                    'position': 'above',
                    'color': '#f59e0b'
                })

            # Preliminary Supply (PSY) before BC: Must have High < BC_price
            psy_search_start = max(0, bc_global_idx - 20)
            psy_search_end = max(0, bc_global_idx - 1)
            if psy_search_end > psy_search_start:
                pre_window = df.iloc[psy_search_start:psy_search_end]
                # ENFORCE: PSY high must be strictly less than BC high
                valid_psy_bars = pre_window[pre_window['High'] < bc_price]
                if not valid_psy_bars.empty:
                    # Pick high volume or peak swing high before BC
                    high_vol = valid_psy_bars[valid_psy_bars['RVOL'] >= 1.15]
                    target_bars = high_vol if not high_vol.empty else valid_psy_bars
                    psy_idx = int(target_bars['High'].idxmax())
                    markers.append({
                        'index': psy_idx,
                        'date': df.iloc[psy_idx]['Date'].strftime('%Y-%m-%d'),
                        'price': round(float(highs[psy_idx]), 2),
                        'label': 'PSY',
                        'name': 'Preliminary Supply',
                        'position': 'above',
                        'color': '#f59e0b'
                    })

            # Automatic Reaction (AR) following BC:
            # AR is established as the reaction drop directly reacting off BC
            ar_search_start = bc_global_idx + 1
            ar_search_end = min(len(df) - 1, bc_global_idx + 18)
            if ar_search_end > ar_search_start:
                post_bc = df.iloc[ar_search_start:ar_search_end]
                ar_idx = int(post_bc['Low'].idxmin())
                ar_date = df.iloc[ar_idx]['Date'].strftime('%Y-%m-%d')
                ar_price = round(float(lows[ar_idx]), 2)
                markers.append({
                    'index': ar_idx,
                    'date': ar_date,
                    'price': ar_price,
                    'label': 'AR',
                    'name': 'Automatic Reaction',
                    'position': 'below',
                    'color': '#f43f5e'
                })

                # Secondary Test (ST) following AR
                st_search_start = ar_idx + 1
                st_search_end = min(len(df) - 1, ar_idx + 20)
                if st_search_end > st_search_start:
                    post_ar = df.iloc[st_search_start:st_search_end]
                    st_idx = int(post_ar['High'].idxmax())
                    st_date = df.iloc[st_idx]['Date'].strftime('%Y-%m-%d')
                    st_price = round(float(highs[st_idx]), 2)
                    markers.append({
                        'index': st_idx,
                        'date': st_date,
                        'price': st_price,
                        'label': 'ST',
                        'name': 'Secondary Test (Supply)',
                        'position': 'above',
                        'color': '#fbbf24'
                    })

        else:
            # ACCUMULATION: Phase A stops the prior downtrend (PS -> SC -> AR -> ST)
            # Find Selling Climax (SC) in early window of base (avoiding Phase C Springs & Phase B Secondary Tests)
            sc_search_len = max(6, int(len(base_window) * 0.50))
            early_window = base_window.iloc[:sc_search_len]
            min_early_low = float(early_window['Low'].min())
            climax_cluster_len = min(6, len(early_window))
            cluster_min_idx = int(early_window.iloc[:climax_cluster_len]['Low'].idxmin())
            if float(early_window.iloc[cluster_min_idx]['Low']) <= min_early_low * 1.035:
                sc_local_idx = cluster_min_idx
            else:
                sc_local_idx = int(early_window['Low'].idxmin())
            sc_global_idx = onset_idx + sc_local_idx
            sc_date = df.iloc[sc_global_idx]['Date'].strftime('%Y-%m-%d')
            sc_price = round(float(lows[sc_global_idx]), 2)
            
            # Always mark Selling Climax (SC)
            markers.append({
                'index': sc_global_idx,
                'date': sc_date,
                'price': sc_price,
                'label': 'SC',
                'name': 'Selling Climax',
                'position': 'below',
                'color': '#ef4444'
            })

            # Base onset anchor only if separated from SC by at least 5 bars
            if sc_global_idx - onset_idx >= 5:
                markers.append({
                    'index': onset_idx,
                    'date': df.iloc[onset_idx]['Date'].strftime('%Y-%m-%d'),
                    'price': round(float(lows[onset_idx]), 2),
                    'label': 'ACCUM ONSET',
                    'name': 'Accumulation Anchor',
                    'position': 'below',
                    'color': '#38bdf8'
                })
                
            # Preliminary Support (PS) before SC:
            # ENFORCE: SC MUST be a lower low than PS (i.e. PS low > SC low)
            ps_search_start = max(0, sc_global_idx - 25)
            ps_search_end = max(0, sc_global_idx - 3)
            if ps_search_end <= ps_search_start:
                ps_search_end = max(0, sc_global_idx - 1)
            if ps_search_end > ps_search_start:
                pre_window = df.iloc[ps_search_start:ps_search_end]
                # ENFORCE STRICT RULE: PS low must be strictly greater than SC low
                valid_ps_bars = pre_window[pre_window['Low'] > sc_price * 1.015]
                if valid_ps_bars.empty:
                    valid_ps_bars = pre_window[pre_window['Low'] > sc_price]
                if not valid_ps_bars.empty:
                    # Pick high RVOL bar or swing low where initial demand emerged before SC
                    high_vol = valid_ps_bars[valid_ps_bars['RVOL'] >= 1.15]
                    target_bars = high_vol if not high_vol.empty else valid_ps_bars
                    ps_idx = int(target_bars['Low'].idxmin())
                    markers.append({
                        'index': ps_idx,
                        'date': df.iloc[ps_idx]['Date'].strftime('%Y-%m-%d'),
                        'price': round(float(lows[ps_idx]), 2),
                        'label': 'PS',
                        'name': 'Preliminary Support',
                        'position': 'below',
                        'color': '#f59e0b'
                    })
                    
            # Automatic Rally (AR) following SC:
            # AR is established as the reaction rally directly following SC (peak of initial relief surge)
            ar_search_start = sc_global_idx + 1
            ar_search_end = min(len(df) - 1, sc_global_idx + 18)
            if ar_search_end > ar_search_start:
                post_sc = df.iloc[ar_search_start:ar_search_end]
                ar_idx = int(post_sc['High'].idxmax())
                ar_date = df.iloc[ar_idx]['Date'].strftime('%Y-%m-%d')
                ar_price = round(float(highs[ar_idx]), 2)
                markers.append({
                    'index': ar_idx,
                    'date': ar_date,
                    'price': ar_price,
                    'label': 'AR',
                    'name': 'Automatic Rally',
                    'position': 'above',
                    'color': '#10b981'
                })
                
                # Secondary Test (ST) following AR:
                # ST tests supply by pulling back from AR towards SC
                st_search_start = ar_idx + 1
                st_search_end = min(len(df) - 1, ar_idx + 25)
                if st_search_end > st_search_start:
                    post_ar = df.iloc[st_search_start:st_search_end]
                    st_idx = int(post_ar['Low'].idxmin())
                    st_date = df.iloc[st_idx]['Date'].strftime('%Y-%m-%d')
                    st_price = round(float(lows[st_idx]), 2)
                    markers.append({
                        'index': st_idx,
                        'date': st_date,
                        'price': st_price,
                        'label': 'ST',
                        'name': 'Secondary Test',
                        'position': 'below',
                        'color': '#38bdf8'
                    })
    elif onset_idx < len(df):
        markers.append({
            'index': onset_idx,
            'date': df.iloc[onset_idx]['Date'].strftime('%Y-%m-%d'),
            'price': round(float(highs[onset_idx] if is_distribution else lows[onset_idx]), 2),
            'label': 'DIST ONSET' if is_distribution else 'ACCUM ONSET',
            'name': 'Distribution Window Anchor' if is_distribution else 'Accumulation Anchor',
            'position': 'above' if is_distribution else 'below',
            'color': '#f59e0b' if is_distribution else '#38bdf8'
        })

    # 3. Setup Specific Markers on Recent Action
    last_idx = len(df) - 1
    last_date = df.iloc[-1]['Date'].strftime('%Y-%m-%d')
    p_setup = setup_result['primary_setup']
    p_key = p_setup.get('setup_key', '')
    
    if p_key in ['spring', 'phase_d_post_spring']:
        spring_date = p_setup.get('spring_bar_date', last_date)
        # Match by date string in sliced df if present, otherwise fallback
        date_matches = df[df['Date'].astype(str).str.contains(spring_date)] if 'Date' in df.columns else []
        if len(date_matches) > 0:
            spring_idx = int(df.index.get_loc(date_matches.index[0]))
        else:
            spring_idx = min(last_idx, max(0, p_setup.get('spring_bar_idx', last_idx)))
        spring_low = p_setup.get('spring_bar_low', round(float(df.iloc[spring_idx]['Low']), 2))
        
        markers.append({
            'index': spring_idx,
            'date': spring_date,
            'price': spring_low,
            'label': 'SPRING',
            'name': 'Spring / Shakeout',
            'position': 'below',
            'color': '#10b981'
        })
    elif p_key == 'phase_c_lps':
        markers.append({
            'index': last_idx,
            'date': last_date,
            'price': round(float(df.iloc[-1]['Low']), 2),
            'label': 'LPS (Phase C)',
            'name': 'Phase C Last Point of Support',
            'position': 'below',
            'color': '#a855f7'
        })
    elif p_key in ['sos', 'lps']:
        # Phase D (SOS / JAC & BUEC / LPS) occurs strictly AFTER Phase A and intervening Phase B cause.
        # Find where Phase A finished (ST or AR) so we don't accidentally pick Phase A candles.
        st_marker = next((m for m in markers if m['label'] == 'ST'), None)
        ar_marker = next((m for m in markers if m['label'] == 'AR'), None)
        
        if st_marker:
            phase_d_start = st_marker['index'] + 1
        elif ar_marker:
            phase_d_start = ar_marker['index'] + 12
        else:
            phase_d_start = max(0, len(df) - 30)
        
        # Ensure valid non-empty window
        phase_d_start = min(phase_d_start, len(df) - 2)
        post_phase_a = df.iloc[phase_d_start:]
        
        if len(post_phase_a) >= 2:
            if p_key == 'lps':
                # Back-Up to Creek (BUEC / LPS): Stock made a prior Jump Across Creek (SOS), followed by a pullback retest (LPS)
                # 1. Identify prior SOS Jump Across Creek before recent retest
                prior_window = post_phase_a.iloc[:-2] if len(post_phase_a) >= 5 else post_phase_a
                creek_candidates = prior_window[prior_window['High'] >= creek * 0.97]
                if not creek_candidates.empty:
                    sos_global_idx = int(creek_candidates['High'].idxmax())
                else:
                    sos_global_idx = int(prior_window['High'].idxmax())
                
                sos_high = round(float(df.iloc[sos_global_idx]['High']), 2)
                sos_date = df.iloc[sos_global_idx]['Date'].strftime('%Y-%m-%d')
                
                markers.append({
                    'index': sos_global_idx,
                    'date': sos_date,
                    'price': sos_high,
                    'label': 'SOS / JAC',
                    'name': 'Jump Across The Creek',
                    'position': 'above',
                    'color': '#3b82f6'
                })
                
                # 2. Identify the Back-Up (BUEC / LPS) pullback low following the SOS jump
                if sos_global_idx < last_idx:
                    post_sos = df.iloc[sos_global_idx + 1:]
                    lps_global_idx = int(post_sos['Low'].idxmin())
                    lps_low = round(float(df.iloc[lps_global_idx]['Low']), 2)
                    lps_date = df.iloc[lps_global_idx]['Date'].strftime('%Y-%m-%d')
                    
                    markers.append({
                        'index': lps_global_idx,
                        'date': lps_date,
                        'price': lps_low,
                        'label': 'BUEC / LPS',
                        'name': 'Back-Up to Creek (LPS)',
                        'position': 'below',
                        'color': '#a855f7'
                    })
                else:
                    markers.append({
                        'index': last_idx,
                        'date': last_date,
                        'price': round(float(df.iloc[-1]['Low']), 2),
                        'label': 'BUEC / LPS',
                        'name': 'Back-Up to Creek (LPS)',
                        'position': 'below',
                        'color': '#a855f7'
                    })
            else:
                # Sign of Strength (SOS / JAC Breakout):
                sos_global_idx = int(post_phase_a['High'].idxmax())
                sos_high = round(float(df.iloc[sos_global_idx]['High']), 2)
                sos_date = df.iloc[sos_global_idx]['Date'].strftime('%Y-%m-%d')
                
                markers.append({
                    'index': sos_global_idx,
                    'date': sos_date,
                    'price': sos_high,
                    'label': 'SOS / JAC',
                    'name': 'Jump Across The Creek',
                    'position': 'above',
                    'color': '#3b82f6'
                })
                
                # If price consolidated or pulled back after the initial breakout jump
                if sos_global_idx < last_idx:
                    post_sos = df.iloc[sos_global_idx + 1:]
                    lps_global_idx = int(post_sos['Low'].idxmin())
                    lps_low = round(float(df.iloc[lps_global_idx]['Low']), 2)
                    lps_date = df.iloc[lps_global_idx]['Date'].strftime('%Y-%m-%d')
                    
                    markers.append({
                        'index': lps_global_idx,
                        'date': lps_date,
                        'price': lps_low,
                        'label': 'BUEC / LPS',
                        'name': 'Back-Up to Creek (LPS)',
                        'position': 'below',
                        'color': '#a855f7'
                    })
    elif p_key == 'markup_advance':
        markers.append({
            'index': last_idx,
            'date': last_date,
            'price': round(float(df.iloc[-1]['High']), 2),
            'label': 'MARKUP (Phase D)',
            'name': 'Phase D Markup Advance',
            'position': 'above',
            'color': '#38bdf8'
        })
    elif p_key == 'phase_e_markup':
        markers.append({
            'index': last_idx,
            'date': last_date,
            'price': round(float(df.iloc[-1]['High']), 2),
            'label': 'PHASE E MARKUP',
            'name': 'Phase E Markup Trend',
            'position': 'above',
            'color': '#10b981'
        })
    elif p_key == 'stopping_action':
        markers.append({
            'index': last_idx,
            'date': last_date,
            'price': round(float(df.iloc[-1]['Low']), 2),
            'label': 'PHASE A STOPPING',
            'name': 'Phase A Stopping Action',
            'position': 'below',
            'color': '#f59e0b'
        })
    elif p_key == 'absorption':
        markers.append({
            'index': last_idx,
            'date': last_date,
            'price': round(float(df.iloc[-1]['High']), 2),
            'label': 'ABSORPTION',
            'name': 'Supply Absorption at Creek',
            'position': 'above',
            'color': '#38bdf8'
        })
    elif p_key == 'utad':
        markers.append({
            'index': last_idx,
            'date': last_date,
            'price': round(float(df.iloc[-1]['High']), 2),
            'label': 'UTAD',
            'name': 'Upthrust After Distribution',
            'position': 'above',
            'color': '#f43f5e'
        })
    elif p_key == 'phase_b_st':
        markers.append({
            'index': last_idx,
            'date': last_date,
            'price': round(float(df.iloc[-1]['High']), 2),
            'label': 'ST (Phase B)',
            'name': 'Phase B Resistance Test',
            'position': 'above',
            'color': '#60a5fa'
        })
    elif p_key == 'sow':
        markers.append({
            'index': last_idx,
            'date': last_date,
            'price': round(float(df.iloc[-1]['Low']), 2),
            'label': 'SOW',
            'name': 'Sign of Weakness',
            'position': 'below',
            'color': '#f43f5e'
        })

    # Sort markers by index to maintain chronological order
    markers.sort(key=lambda m: m['index'])

    pe_playbook = setup_result.get('phase_e_playbook')
    jac_date = pe_playbook.get('jac_date') if pe_playbook else None
    jac_avwap_arr = [None] * len(df)
    if jac_date:
        anchor_pos = None
        for idx_row, (_, r_row) in enumerate(df.iterrows()):
            r_ds = r_row['Date'].strftime('%Y-%m-%d') if hasattr(r_row['Date'], 'strftime') else str(r_row['Date'])[:10]
            if r_ds >= jac_date:
                anchor_pos = idx_row
                break
        if anchor_pos is not None:
            cum_pv = 0.0
            cum_v = 0.0
            for idx_row in range(anchor_pos, len(df)):
                r_row = df.iloc[idx_row]
                tp = (float(r_row['High']) + float(r_row['Low']) + float(r_row['Close'])) / 3.0
                vv = float(r_row['Volume']) if pd.notna(r_row['Volume']) else 0.0
                cum_pv += tp * vv
                cum_v += vv
                jac_avwap_arr[idx_row] = round(cum_pv / cum_v, 2) if cum_v > 0 else round(tp, 2)

    ema8_s = df['EMA8'] if 'EMA8' in df.columns else df['Close'].ewm(span=8, adjust=False).mean()
    ema10_s = df['EMA10'] if 'EMA10' in df.columns else df['Close'].ewm(span=10, adjust=False).mean()

    for idx_i, (_, row) in enumerate(df.iterrows()):
        d_str = row['Date'].strftime('%Y-%m-%d') if hasattr(row['Date'], 'strftime') else str(row['Date'])[:10]
        candles.append({
            'date': d_str,
            'open': round(float(row['Open']), 2),
            'high': round(float(row['High']), 2),
            'low': round(float(row['Low']), 2),
            'close': round(float(row['Close']), 2),
            'volume': int(row['Volume']),
            'rvol': round(float(row['RVOL']), 2) if not pd.isna(row['RVOL']) else 1.0,
            'vsa_class': row.get('VSA_Class', 'Normal'),
            'weis_wave_dir': int(row.get('Weis_Wave_Dir', 1)),
            'weis_wave_vol': float(row.get('Weis_Wave_Vol', row['Volume'])),
            'ema8': round(float(ema8_s.iloc[idx_i]), 2) if pd.notna(ema8_s.iloc[idx_i]) else None,
            'ema10': round(float(ema10_s.iloc[idx_i]), 2) if pd.notna(ema10_s.iloc[idx_i]) else None,
            'jac_avwap': jac_avwap_arr[idx_i],
            'creek': creek,
            'ice': ice,
            'mid': mid
        })

    phase_e_overlay = None
    if pe_playbook:
        phase_e_overlay = {
            'jac_date': pe_playbook.get('jac_date'),
            'jac_avwap': pe_playbook.get('jac_avwap'),
            'post_jac_hvn': pe_playbook.get('post_jac_hvn'),
            'has_stepping_stone': pe_playbook.get('has_stepping_stone'),
            'mini_range_high': pe_playbook.get('mini_range_high'),
            'mini_range_low': pe_playbook.get('mini_range_low'),
            'mini_range_start_date': pe_playbook.get('mini_range_start_date'),
            'trail_ema8': pe_playbook.get('trail_ema8'),
            'trail_ema10': pe_playbook.get('trail_ema10'),
            'parabolic_trim_price': pe_playbook.get('parabolic_trim_price'),
            'playbook_key': pe_playbook.get('playbook_key'),
        }

    return {
        'candles': candles,
        'markers': markers,
        'creek': creek,
        'ice': ice,
        'mid': mid,
        'phase_e_overlay': phase_e_overlay,
    }

def get_qualified_us_universe(min_mcap_usd=MIN_MARKET_CAP_USD, min_avg_vol=MIN_AVG_DAILY_VOL):
    """
    Discovers all active US equities from the local Parquet lakehouse with:
      - 20-Day average daily share volume > min_avg_vol (default > 2,000,000)
      - Verified equity market cap >= min_mcap_usd (default >= $2B, excluding ETFs/trusts)
      - At least 30 historical daily bars and active within 14 days of lakehouse latest date
    Returns (sorted_tickers, mcap_meta_map, avg_vol_map).
    """
    if not os.path.exists(LAKEHOUSE_PATH):
        return [], {}, {}

    conn = duckdb.connect()
    try:
        df_liq = conn.execute("""
            WITH max_dt AS (
                SELECT MAX(Date) AS dt FROM read_parquet(?)
            ),
            window_480 AS (
                SELECT UPPER(Ticker) AS ticker, Date, Volume
                FROM read_parquet(?)
                WHERE Date >= (SELECT dt - INTERVAL 480 DAY FROM max_dt)
                  AND Volume IS NOT NULL AND Close IS NOT NULL
            ),
            total_counts AS (
                SELECT ticker, COUNT(*) AS total_bars, MAX(Date) AS last_dt
                FROM window_480
                GROUP BY ticker
                HAVING COUNT(*) >= 30
                   AND MAX(Date) >= (SELECT dt - INTERVAL 14 DAY FROM max_dt)
            ),
            ranked_20 AS (
                SELECT w.ticker, w.Volume,
                       ROW_NUMBER() OVER (PARTITION BY w.ticker ORDER BY w.Date DESC) AS rn
                FROM window_480 w
                JOIN total_counts tc ON w.ticker = tc.ticker
                WHERE w.Date >= (SELECT dt - INTERVAL 45 DAY FROM max_dt)
            )
            SELECT ticker, AVG(Volume) AS avg_vol_20d, COUNT(*) AS bars_20d
            FROM ranked_20
            WHERE rn <= 20
            GROUP BY ticker
            HAVING AVG(Volume) > ? AND COUNT(*) >= 15
        """, [LAKEHOUSE_PATH, LAKEHOUSE_PATH, float(min_avg_vol)]).df()
    finally:
        conn.close()

    if df_liq is None or df_liq.empty:
        return [], {}, {}

    # Strict symbol sanity check & build avg_vol_map
    candidate_tickers = []
    avg_vol_map = {}
    for _, row in df_liq.iterrows():
        sym = str(row['ticker'] or '').upper().strip()
        if not sym or len(sym) > 6 or not sym.replace('-', '').replace('.', '').isalnum():
            continue
        av = float(row['avg_vol_20d'] or 0.0)
        if av > float(min_avg_vol):
            candidate_tickers.append(sym)
            avg_vol_map[sym] = av

    if not candidate_tickers:
        return [], {}, {}

    # Resolve & cache market caps for all volume-qualified tickers (excludes ETFs/non-equities)
    mcap_meta = {}
    if fetch_and_cache_market_caps is not None:
        try:
            mcap_meta = fetch_and_cache_market_caps(candidate_tickers, allow_yfinance_fallback=False)
        except Exception as e:
            print(f"[Wyckoff Engine] Market cap lookup warning: {e}")

    qualified = []
    verified_mcap = {}
    for sym in candidate_tickers:
        info = mcap_meta.get(sym)
        if not info or info.get('is_etf', False):
            continue
        mc = float(info.get('market_cap') or 0.0)
        if mc < float(min_mcap_usd):
            continue
        qualified.append(sym)
        verified_mcap[sym] = info

    return sorted(qualified), verified_mcap, avg_vol_map


def load_batch_ohlcv_from_lakehouse(tickers, lookback_days=320):
    """
    Loads OHLCV histories for all target tickers in ONE DuckDB Parquet scan,
    returning {ticker: DataFrame[Date, Open, High, Low, Close, Volume]}.
    """
    if not tickers or not os.path.exists(LAKEHOUSE_PATH):
        return {}

    clean_syms = sorted({str(t).upper().strip() for t in tickers if t})
    if not clean_syms:
        return {}

    placeholders = ", ".join("?" for _ in clean_syms)
    query = f"""
        WITH max_dt AS (
            SELECT MAX(Date) AS dt FROM read_parquet(?)
        )
        SELECT
            Date,
            UPPER(Ticker) AS Ticker,
            Open,
            High,
            Low,
            Close,
            Volume
        FROM read_parquet(?)
        WHERE Date >= (SELECT dt - INTERVAL 480 DAY FROM max_dt)
          AND UPPER(Ticker) IN ({placeholders})
        ORDER BY Ticker ASC, Date ASC
    """
    conn = duckdb.connect()
    try:
        df_all = conn.execute(query, [LAKEHOUSE_PATH, LAKEHOUSE_PATH, *clean_syms]).df()
    finally:
        conn.close()

    if df_all is None or df_all.empty:
        return {}

    df_all['Date'] = pd.to_datetime(df_all['Date'])
    batch_map = {}
    for sym, grp in df_all.groupby('Ticker', sort=False):
        sub = _clean_contiguous_ohlcv(grp, lookback_days=lookback_days)
        if sub is not None:
            batch_map[str(sym)] = sub
    return batch_map


def run_wyckoff_screener(
    symbols=None,
    force_refresh=False,
    min_mcap_usd=MIN_MARKET_CAP_USD,
    min_avg_vol=MIN_AVG_DAILY_VOL,
):
    """Scans qualifying US equities (MCap >= $2B, 20D Avg Vol > 2M) and caches results to JSON."""
    is_default_universe = symbols is None
    target_mcap_b = round(float(min_mcap_usd) / 1e9, 2)
    target_vol_m = round(float(min_avg_vol) / 1e6, 2)

    if is_default_universe and not force_refresh and os.path.exists(CACHE_FILE):
        try:
            cache_mtime = os.path.getmtime(CACHE_FILE)
            pq_mtime = os.path.getmtime(LAKEHOUSE_PATH) if os.path.exists(LAKEHOUSE_PATH) else 0.0
            if (time.time() - cache_mtime) < 1800 and cache_mtime >= pq_mtime:
                with open(CACHE_FILE, 'r') as f:
                    cached = json.load(f)
                uf = cached.get('universe_filters') or {}
                if (
                    cached.get('schema_version') == CACHE_SCHEMA_VERSION
                    and uf.get('min_market_cap_b') == target_mcap_b
                    and uf.get('min_avg_vol_m') == target_vol_m
                    and uf.get('exclude_etfs') is True
                ):
                    return cached
        except Exception:
            pass

    t0 = time.time()
    mcap_meta = {}
    avg_vol_map = {}
    batch_ohlcv = {}

    if is_default_universe:
        if os.path.exists(LAKEHOUSE_PATH):
            symbols, mcap_meta, avg_vol_map = get_qualified_us_universe(
                min_mcap_usd=min_mcap_usd,
                min_avg_vol=min_avg_vol,
            )
            batch_ohlcv = load_batch_ohlcv_from_lakehouse(symbols, lookback_days=320)
        if not symbols:
            symbols = CORE_UNIVERSE
    else:
        clean_custom = [str(s).upper().strip() for s in symbols if s]
        if fetch_and_cache_market_caps is not None:
            try:
                mcap_meta = fetch_and_cache_market_caps(clean_custom, allow_yfinance_fallback=False)
            except Exception:
                pass
        if os.path.exists(LAKEHOUSE_PATH):
            batch_ohlcv = load_batch_ohlcv_from_lakehouse(clean_custom, lookback_days=320)

    results = []
    spring_count = 0
    sos_count = 0
    lps_count = 0
    absorption_count = 0
    utad_count = 0
    sow_count = 0
    phase_a_count = 0
    phase_b_count = 0
    phase_c_count = 0
    phase_d_count = 0
    phase_e_count = 0
    phase_e_stepping_stone = 0
    phase_e_avwap_pullback = 0
    phase_e_pilot_size = 0
    phase_e_climax_risk = 0
    phase_e_rejection_count = 0
    total_acc = 0
    total_dist = 0

    print(f"[Wyckoff Engine] Scanning {len(symbols)} US equities (MCap >= ${target_mcap_b}B, AvgVol > {target_vol_m}M)...")
    for sym in symbols:
        try:
            df = batch_ohlcv.get(sym)
            if df is None:
                if not is_default_universe:
                    df = get_stock_data(sym, lookback_days=320)
            if df is None or len(df) < 30:
                continue

            res = detect_wyckoff_setups(sym, df)
            if not res:
                continue

            # Enrich with Market Cap, 20D Avg Vol & Sector metadata
            info = mcap_meta.get(sym, {})
            mc_usd = float(info.get('market_cap') or 0.0)
            avg_v = float(avg_vol_map.get(sym) or df['Volume'].tail(20).mean())
            if is_default_universe and mc_usd > 0:
                if avg_v <= float(min_avg_vol) or mc_usd < float(min_mcap_usd):
                    continue

            res['market_cap_usd'] = int(round(mc_usd)) if mc_usd > 0 else None
            res['market_cap_b'] = round(mc_usd / 1e9, 1) if mc_usd > 0 else None
            res['avg_vol_20d'] = int(round(avg_v))
            res['avg_vol_20_m'] = round(avg_v / 1e6, 2)
            res['name'] = info.get('name', '')
            res['sector'] = info.get('sector', '')
            res['industry'] = info.get('industry', '')

            setup_key = res['primary_setup']['setup_key']
            ph_letter = res.get('phase_letter', 'B')
            
            if ph_letter == 'A':
                phase_a_count += 1
                total_acc += 1
            elif ph_letter == 'C':
                phase_c_count += 1
                if setup_key == 'utad':
                    total_dist += 1
                else:
                    total_acc += 1
            elif ph_letter == 'D':
                phase_d_count += 1
                if setup_key == 'sow':
                    total_dist += 1
                else:
                    total_acc += 1
            elif ph_letter == 'E':
                phase_e_count += 1
                total_acc += 1
                pe_pb = res.get('phase_e_playbook') or {}
                pe_k = pe_pb.get('playbook_key')
                if pe_k == 'STEPPING_STONE':
                    phase_e_stepping_stone += 1
                elif pe_k == 'AVWAP_HVN_PULLBACK':
                    phase_e_avwap_pullback += 1
                elif pe_k == 'PILOT_SIZE':
                    phase_e_pilot_size += 1
                elif pe_k == 'CLIMAX_DO_NOT_CHASE':
                    phase_e_climax_risk += 1
                if (pe_pb.get('last_candle_rejection') or {}).get('is_rejection'):
                    phase_e_rejection_count += 1
            else:
                phase_b_count += 1
                if res['wyckoff_score'] >= 55:
                    total_acc += 1
                else:
                    total_dist += 1

            if setup_key == 'spring':
                spring_count += 1
            elif setup_key in ['phase_c_lps', 'lps']:
                lps_count += 1
            elif setup_key == 'sos':
                sos_count += 1
            elif setup_key == 'absorption':
                absorption_count += 1
            elif setup_key == 'utad':
                utad_count += 1
            elif setup_key == 'sow':
                sow_count += 1

            results.append(res)
        except Exception:
            continue

    results.sort(key=lambda x: x['wyckoff_score'], reverse=True)
    total_scanned = len(results)
    acc_ratio = round((total_acc / total_scanned) * 100.0, 1) if total_scanned > 0 else 50.0
    dist_ratio = round((total_dist / total_scanned) * 100.0, 1) if total_scanned > 0 else 50.0
    
    if acc_ratio >= 65:
        posture = "Institutional Accumulation Dominant (Strong Markup Posture)"
        posture_badge = "BULLISH_ACCUMULATION"
    elif dist_ratio >= 60:
        posture = "Institutional Distribution Dominant (Defensive / Markdown Posture)"
        posture_badge = "BEARISH_DISTRIBUTION"
    else:
        posture = "Equilibrium / Selective Accumulation"
        posture_badge = "SELECTIVE_EQUILIBRIUM"

    payload = {
        'schema_version': CACHE_SCHEMA_VERSION,
        'last_updated': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'scan_duration_sec': round(time.time() - t0, 2),
        'total_scanned': total_scanned,
        'universe_filters': {
            'scope': 'ALL_US_STOCKS',
            'min_market_cap_b': target_mcap_b,
            'min_avg_vol_m': target_vol_m,
            'exclude_etfs': True,
        },
        'market_posture': {
            'text': posture,
            'badge': posture_badge,
            'accumulation_pct': acc_ratio,
            'distribution_pct': dist_ratio,
            'spring_count': spring_count,
            'sos_count': sos_count,
            'lps_count': lps_count,
            'absorption_count': absorption_count,
            'utad_count': utad_count,
            'sow_count': sow_count,
            'phase_a_count': phase_a_count,
            'phase_b_count': phase_b_count,
            'phase_c_count': phase_c_count,
            'phase_d_count': phase_d_count,
            'phase_e_count': phase_e_count,
            'phase_e_stepping_stone': phase_e_stepping_stone,
            'phase_e_avwap_pullback': phase_e_avwap_pullback,
            'phase_e_pilot_size': phase_e_pilot_size,
            'phase_e_climax_risk': phase_e_climax_risk,
            'phase_e_rejection_count': phase_e_rejection_count,
        },
        'stocks': results
    }
    payload = _sanitize_json(payload)

    if is_default_universe:
        try:
            os.makedirs(DATA_DIR, exist_ok=True)
            tmp_path = f"{CACHE_FILE}.tmp.{os.getpid()}"
            with open(tmp_path, 'w') as f:
                json.dump(payload, f, indent=2, allow_nan=False)
            os.replace(tmp_path, CACHE_FILE)
        except Exception as e:
            print(f"[Wyckoff Engine] Cache save warning: {e}")

    print(f"[Wyckoff Engine] Completed full-US scan: {total_scanned} stocks in {payload['scan_duration_sec']}s.")
    return payload


def get_detailed_stock_wyckoff(ticker, lookback_bars=260, force_refresh=False, **kwargs):
    """Returns deep analysis, multi-timeframe chart candles (up to 1-year), Creek/Ice lines, markers, and trade plan for a single stock."""
    sym = ticker.upper().strip()
    df = get_stock_data(sym, lookback_days=320)
    if df is None or len(df) < 25:
        return {'error': f"Insufficient historical price data found for {ticker}."}

    setup_result = detect_wyckoff_setups(sym, df)
    if not setup_result:
        return {'error': f"Could not construct Wyckoff trading range for {ticker}."}
    df = calculate_vsa_indicators(df)

    # Attach Market Cap, 20D Avg Vol & Sector metadata if available
    try:
        avg_v = float(df['Volume'].tail(20).mean())
        setup_result['avg_vol_20d'] = int(round(avg_v))
        setup_result['avg_vol_20_m'] = round(avg_v / 1e6, 2)
        if fetch_and_cache_market_caps is not None:
            info = fetch_and_cache_market_caps([sym], allow_yfinance_fallback=False).get(sym, {})
            mc_usd = float(info.get('market_cap') or 0.0)
            if mc_usd > 0:
                setup_result['market_cap_usd'] = int(round(mc_usd))
                setup_result['market_cap_b'] = round(mc_usd / 1e9, 1)
            setup_result['name'] = info.get('name', '')
            setup_result['sector'] = info.get('sector', '')
    except Exception:
        pass

    chart_data = generate_annotated_chart_data(df, setup_result, limit_bars=lookback_bars)
    tr = setup_result['trading_range']
    primary = setup_result.get('primary_setup', {})
    direction = primary.get('direction', 'BULLISH')

    phase_progression = compute_wyckoff_phase_progression(
        setup_result['wyckoff_phase'],
        setup_result['primary_setup']['setup_key'],
        tr['cause_bars'],
        setup_result['current_price'],
        tr['creek'],
        tr['ice'],
        phase_letter=setup_result.get('phase_letter'),
        direction=direction
    )

    phase_let = setup_result.get('phase_letter', 'C')
    effect_type = tr.get('effect_type', 'MARKDOWN' if direction == 'BEARISH' else ('CONDITIONAL_PHASE_B' if phase_let == 'B' else 'MARKUP'))

    if effect_type == 'MARKDOWN':
        proj_target = tr.get('pf_down_t2', tr['pf_target'])
        proj_gain = tr.get('pf_down_gain_t2', tr['pf_gain_pct'])
        active_multi_tier = tr.get('multi_tier_downside_targets', tr.get('multi_tier_targets'))
    else:
        proj_target = tr['pf_target']
        proj_gain = tr['pf_gain_pct']
        active_multi_tier = tr['multi_tier_targets']

    return {
        'ticker': ticker.upper(),
        'setup_result': setup_result,
        'chart_data': chart_data,
        'phase_progression': phase_progression,
        'weis_wave': tr.get('weis_wave', {}),
        'cause_and_effect': {
            'cause_duration_bars': tr['cause_bars'],
            'cause_duration_days': tr['cause_days'],
            'cause_start_date': tr['cause_start_date'],
            'tr_height_dollars': tr['tr_height'],
            'tr_height_pct': tr['tr_height_pct'],
            'effect_type': effect_type,
            'upper_collar_name': tr.get('upper_collar_name', 'The Creek'),
            'lower_collar_name': tr.get('lower_collar_name', 'The Ice'),
            'projected_target': proj_target,
            'projected_markup_target': proj_target,
            'projected_gain_pct': proj_gain,
            'box_size': tr.get('box_size', 1.0),
            'multi_tier_targets': active_multi_tier,
            'multi_tier_downside_targets': tr.get('multi_tier_downside_targets', {}),
            'multi_tier_upside_targets': tr.get('multi_tier_targets', {}),
            'cause_potency': tr['cause_potency'],
            'cause_maturity': tr['cause_maturity'],
            'range_pos_pct': tr['range_pos_pct'],
            'up_down_vol_ratio': tr['up_down_vol_ratio'],
            'dist_to_creek_pct': tr['dist_to_creek_pct'],
            'dist_to_ice_pct': tr['dist_to_ice_pct'],
            'vdu_index': tr['vdu_index']
        }
    }

if __name__ == '__main__':
    print("Testing upgraded Wyckoff Engine locally...")
    test_symbols = ["NVDA", "AAPL", "TSLA", "AMD", "COIN", "AVGO"]
    summary = run_wyckoff_screener(symbols=test_symbols, force_refresh=True)
    print(f"Scanned {summary['total_scanned']} stocks.")
    for s in summary['stocks']:
        tr = s['trading_range']
        print(f"{s['ticker']:5s} | Setup: {s['primary_setup']['name']:25s} | Base: {tr['cause_bars']:2d} bars ({tr['cause_days']:3d}d) | P&F Target: ${tr['pf_target']:.2f} (+{tr['pf_gain_pct']}%)")
