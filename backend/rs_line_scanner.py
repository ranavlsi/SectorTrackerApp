import pandas as pd
import numpy as np
import json
import duckdb
import datetime
from yahooquery import Ticker as YQTicker
import sys
import time
from dotenv import load_dotenv
load_dotenv()
from stock_personality_engine import classify_personality

LAKEHOUSE_PATH = '/Users/amitkumar/Desktop/SectorTrackerApp/backend/data/daily_ohlcv.parquet'
OUTPUT_PATH = '/Users/amitkumar/Desktop/SectorTrackerApp/public/rs_scanner_results.json'

def detect_rs_cup_and_handle(weekly_data, daily_sub=None):
    """
    Detects O'Neil / MarketSurge Cup & Cup-with-Handle patterns using TRUE intraday
    highs/lows and validates a genuine >=5 trading-day handle strictly AFTER the right rim peak.
    Accepts either weekly OHLC DataFrame (columns: high, low, close) or fallback Series.
    """
    if isinstance(weekly_data, pd.DataFrame):
        if len(weekly_data) < 15:
            return {"status": "none", "score": 0, "details": {}}
        high_s = weekly_data["high"].astype(float)
        low_s = weekly_data["low"].astype(float)
        close_s = weekly_data["close"].astype(float)
    else:
        if weekly_data is None or len(weekly_data) < 15:
            return {"status": "none", "score": 0, "details": {}}
        high_s = weekly_data.astype(float)
        low_s = weekly_data.astype(float)
        close_s = weekly_data.astype(float)

    high_arr = high_s.to_numpy(dtype=float)
    low_arr = low_s.to_numpy(dtype=float)

    peak_idx = int(np.argmax(high_arr))
    peak_val = float(high_arr[peak_idx])
    if peak_val <= 0 or peak_idx > len(high_arr) - 6:
        return {"status": "none", "score": 0, "details": {}}

    trough_rel = int(np.argmin(low_arr[peak_idx:]))
    trough_idx = peak_idx + trough_rel
    trough_val = float(low_arr[trough_idx])

    if trough_idx >= len(high_arr) - 2:
        return {"status": "none", "score": 0, "details": {}}

    cup_depth = float((peak_val - trough_val) / peak_val)
    if not (0.08 <= cup_depth <= 0.42):  # QUANT STRICT: Max cup depth 42%
        return {"status": "none", "score": 0, "details": {}}

    cup_duration = int(trough_idx - peak_idx)
    if cup_duration < 3:
        return {"status": "none", "score": 0, "details": {}}

    right_side_h = high_arr[trough_idx + 1:]
    if len(right_side_h) == 0:
        return {"status": "none", "score": 0, "details": {}}

    right_rim_idx = trough_idx + 1 + int(np.argmax(right_side_h))
    right_rim_val = float(right_side_h.max())

    # O'Neil minimum 6-week cup span and >= 85% right-rim recovery of true intraday left rim
    if (right_rim_idx - peak_idx) < 6 or right_rim_val < peak_val * 0.85:
        return {"status": "none", "score": 0, "details": {}}

    cup_only_res = {
        "status": "cup",
        "score": 40 + (10 if 0.12 <= cup_depth <= 0.25 else 0),
        "details": {"depth": round(cup_depth, 4), "duration": cup_duration},
    }

    # Genuine Handle Validation STRICTLY AFTER the right-rim intraday high
    handle_days = 0
    handle_duration = 0
    handle_low = None
    curr_close = float(close_s.iloc[-1])

    if daily_sub is not None and not daily_sub.empty and isinstance(weekly_data, pd.DataFrame):
        rim_week_dt = pd.Timestamp(weekly_data.index[right_rim_idx])
        trough_dt = pd.Timestamp(weekly_data.index[trough_idx])
        rim_win = daily_sub[
            (daily_sub["date"] >= rim_week_dt - pd.Timedelta(days=6))
            & (daily_sub["date"] <= rim_week_dt + pd.Timedelta(days=1))
        ]
        if rim_win.empty:
            rim_win = daily_sub[daily_sub["date"] > trough_dt]
        if rim_win.empty:
            return cup_only_res

        rim_pos = int(np.argmax(rim_win["high"].to_numpy(dtype=float)))
        rim_row = rim_win.iloc[rim_pos]
        rim_peak_date = rim_row["date"]
        right_rim_val = max(right_rim_val, float(rim_row["high"]))

        handle_daily = daily_sub[daily_sub["date"] > rim_peak_date]
        handle_days = int(len(handle_daily))
        # Mandatory MarketSurge minimum 5 full trading days in handle (up to ~7 weeks)
        if not (5 <= handle_days <= 35):
            return cup_only_res

        # If price subsequently exceeded right-rim high, it isn't a finished lower handle
        if float(handle_daily["high"].max()) > right_rim_val * 1.005:
            return cup_only_res

        handle_low = float(handle_daily["low"].min())
        curr_close = float(daily_sub["close"].iloc[-1])
        handle_duration = max(1, int(round(handle_days / 5.0)))
    else:
        handle_slice_len = (len(high_arr) - 1) - right_rim_idx
        if not (2 <= handle_slice_len <= 7):
            return cup_only_res
        handle_low = float(low_arr[right_rim_idx + 1:].min())
        handle_duration = int(handle_slice_len)
        handle_days = handle_duration * 5

    # Upper-half of cup & handle tightness validation
    cup_midpoint = trough_val + (peak_val - trough_val) * 0.50
    handle_midpoint = (right_rim_val + handle_low) / 2.0
    if handle_midpoint < cup_midpoint or handle_low < trough_val + (peak_val - trough_val) * 0.45:
        return cup_only_res

    handle_depth = float((right_rim_val - handle_low) / right_rim_val)
    if not (0.02 <= handle_depth <= 0.15) or curr_close < handle_low * 0.99:
        return cup_only_res

    score = 70
    if 0.12 <= cup_depth <= 0.25:
        score += 10
    if right_rim_val >= peak_val * 0.95:
        score += 10
    if handle_depth <= 0.08:
        score += 5
    if 7 <= cup_duration <= 26:
        score += 5

    return {
        "status": "c_and_h",
        "score": score,
        "details": {
            "cup_depth": round(cup_depth, 4),
            "handle_depth": round(handle_depth, 4),
            "cup_duration": cup_duration,
            "handle_duration": handle_duration,
            "handle_days": handle_days,
            "breakout_trigger": round(float(right_rim_val) + 0.10, 2),
        },
    }

def compute_mansfield_rs(stock_series, benchmark_series, period=52):
    """
    Computes Mansfield Relative Strength (RS) line and slope.
    Formula: Base_RS = (Stock / Benchmark), Mansfield_RS = ((Base_RS / SMA(Base_RS, 52)) - 1) * 100
    """
    base_rs = stock_series / benchmark_series
    sma_base = base_rs.rolling(period, min_periods=10).mean()
    mansfield_rs = ((base_rs / sma_base) - 1.0) * 100.0
    return mansfield_rs


def _ols_log_slope_r2(arr):
    """Returns (total_pct_change_over_window, r2) from log-linear OLS fit on a 1D array."""
    n = len(arr)
    if n < 4:
        return 0.0, 0.0
    vals = np.maximum(1e-6, np.asarray(arr, dtype=float))
    y = np.log(vals)
    x = np.arange(n, dtype=float)
    x_mean = x.mean()
    y_mean = y.mean()
    ss_xx = float(np.sum((x - x_mean) ** 2))
    if ss_xx <= 0:
        return 0.0, 0.0
    slope = float(np.sum((x - x_mean) * (y - y_mean)) / ss_xx)
    ss_tot = float(np.sum((y - y_mean) ** 2))
    if ss_tot <= 1e-12:
        r2 = 0.0
    else:
        y_hat = y_mean + slope * (x - x_mean)
        ss_res = float(np.sum((y - y_hat) ** 2))
        r2 = max(0.0, min(1.0, 1.0 - (ss_res / ss_tot)))
    pct_window = (math.exp(slope * (n - 1)) - 1.0) * 100.0
    return round(pct_window, 2), round(r2, 2)


def compute_rs_line_trend(rs_values):
    """
    Analyzes the trend of the RS Line itself (additive metrics only):
      - RS Moving Average Stack (4W / 10W / 20W / 40W) & weeks above RS-10W
      - 13W & 26W log-linear OLS slope and R^2 smoothness
      - Multi-horizon RS ROC (4W / 13W / 26W) & Velocity Acceleration
      - RS Higher Highs / Higher Lows & Tight Coil detection
      - RS Downtrend Line Breakout (rs_dtl_breakout + rs_dtl_line coordinates)
      - Composite RS Line Trend Score (0-99) and State
    """
    import math
    if rs_values is None:
        return {}
    s = pd.Series(list(rs_values), dtype=float).dropna()
    n = len(s)
    if n < 12:
        return {
            "rs_trend_score": 50,
            "rs_trend_state": "RS_BASE_CHOP",
            "rs_trend_label": "➖ RS Basing",
            "rs_trend_color": "#94a3b8",
            "rs_above_4w": False,
            "rs_above_10w": False,
            "rs_above_40w": False,
            "rs_ma_stack_bullish": False,
            "rs_ma10_rising": False,
            "rs_ma40_rising": False,
            "rs_weeks_above_10w": 0,
            "rs_slope_13w_pct": 0.0,
            "rs_slope_26w_pct": 0.0,
            "rs_r2_13w": 0.0,
            "rs_r2_26w": 0.0,
            "rs_roc_4w": 0.0,
            "rs_roc_13w": 0.0,
            "rs_roc_26w": 0.0,
            "rs_accel_state": "STEADY",
            "rs_higher_lows": False,
            "rs_higher_highs": False,
            "rs_tight_coil": False,
            "rs_dtl_breakout": False,
            "rs_dtl_line": None,
            "rs_ma10_sparkline": [round(float(v), 3) for v in s.tolist()],
        }

    arr = s.to_numpy(dtype=float)
    ma4 = s.rolling(4, min_periods=2).mean()
    ma10 = s.rolling(10, min_periods=2).mean()
    ma20 = s.rolling(20, min_periods=4).mean()
    ma40 = s.rolling(min(40, max(12, n - 2)), min_periods=6).mean()

    cur_rs = float(arr[-1])
    v4 = float(ma4.iloc[-1])
    v10 = float(ma10.iloc[-1])
    v20 = float(ma20.iloc[-1])
    v40 = float(ma40.iloc[-1])

    v10_prev = float(ma10.iloc[-5]) if n >= 15 else float(ma10.iloc[0])
    v40_prev = float(ma40.iloc[-5]) if n >= 15 else float(ma40.iloc[0])

    rs_above_4w = bool(cur_rs >= v4)
    rs_above_10w = bool(cur_rs >= v10)
    rs_above_40w = bool(cur_rs >= v40)
    rs_ma_stack_bullish = bool(cur_rs >= v4 >= v10 >= v40)
    rs_ma10_rising = bool(v10 > v10_prev * 1.001)
    rs_ma40_rising = bool(v40 > v40_prev * 1.0005)

    # Consecutive weeks closing above RS 10W MA
    weeks_above_10w = 0
    ma10_arr = ma10.to_numpy(dtype=float)
    for idx_b in range(n - 1, -1, -1):
        if np.isfinite(ma10_arr[idx_b]) and arr[idx_b] >= ma10_arr[idx_b]:
            weeks_above_10w += 1
        else:
            break

    # Regression slopes & R^2 smoothness
    # (inline math to avoid closure dependency)
    def _reg(sub):
        m = len(sub)
        if m < 4:
            return 0.0, 0.0
        y = np.log(np.maximum(1e-6, sub))
        x = np.arange(m, dtype=float)
        xm = x.mean()
        ym = y.mean()
        ssx = float(np.sum((x - xm) ** 2))
        if ssx <= 0:
            return 0.0, 0.0
        slp = float(np.sum((x - xm) * (y - ym)) / ssx)
        sst = float(np.sum((y - ym) ** 2))
        if sst <= 1e-12:
            r2_v = 0.0
        else:
            ssr = float(np.sum((y - (ym + slp * (x - xm))) ** 2))
            r2_v = max(0.0, min(1.0, 1.0 - ssr / sst))
        return round((math.exp(slp * (m - 1)) - 1.0) * 100.0, 2), round(r2_v, 2)

    rs_slope_13w, rs_r2_13w = _reg(arr[-min(13, n):])
    rs_slope_26w, rs_r2_26w = _reg(arr[-min(26, n):])

    # Multi-horizon ROC & Velocity Acceleration
    rs_roc_4w = round(((cur_rs / max(1e-6, float(arr[-min(5, n)]))) - 1.0) * 100.0, 2)
    rs_roc_13w = round(((cur_rs / max(1e-6, float(arr[-min(14, n)]))) - 1.0) * 100.0, 2)
    rs_roc_26w = round(((cur_rs / max(1e-6, float(arr[-min(27, n)]))) - 1.0) * 100.0, 2)

    weekly_rate_4w = rs_roc_4w / 4.0
    weekly_rate_13w = rs_roc_13w / 13.0
    if weekly_rate_4w > max(0.25, weekly_rate_13w * 1.18):
        rs_accel_state = "ACCELERATING"
    elif rs_roc_4w < -1.5 or weekly_rate_4w < weekly_rate_13w * 0.55:
        rs_accel_state = "DECELERATING"
    else:
        rs_accel_state = "STEADY"

    # RS Structure: Higher Lows / Higher Highs over trailing 24 weeks (4 blocks of 6 weeks)
    rs_higher_lows = False
    rs_higher_highs = False
    if n >= 20:
        b_len = min(6, n // 4)
        if b_len >= 4:
            sub = arr[-(b_len * 4):]
            b_lows = [float(sub[k * b_len : (k + 1) * b_len].min()) for k in range(4)]
            b_highs = [float(sub[k * b_len : (k + 1) * b_len].max()) for k in range(4)]
            rs_higher_lows = bool(b_lows[3] > b_lows[2] > b_lows[1] * 0.995)
            rs_higher_highs = bool(b_highs[3] >= b_highs[2] * 0.998 and b_highs[2] > b_highs[1])

    # RS Tight Coil (4-6W tight consolidation above rising RS-10W)
    tail5 = arr[-5:]
    coil_range_pct = ((float(tail5.max()) - float(tail5.min())) / max(1e-6, float(tail5.mean()))) * 100.0
    rs_tight_coil = bool(coil_range_pct <= 4.5 and rs_above_10w and rs_ma10_rising and rs_roc_13w > -2.0)

    # RS Downtrend Line Breakout Detection (descending line from earlier peak to lower secondary peak)
    rs_dtl_breakout = False
    rs_dtl_line = None
    if n >= 22:
        w1_start = max(0, n - 42)
        w1_end = n - 12
        if w1_end > w1_start + 3:
            p1_rel = int(np.argmax(arr[w1_start:w1_end]))
            x1 = w1_start + p1_rel
            y1 = float(arr[x1])
            w2_start = max(x1 + 4, n - 14)
            w2_end = n - 3
            if w2_end > w2_start + 1:
                p2_rel = int(np.argmax(arr[w2_start:w2_end]))
                x2 = w2_start + p2_rel
                y2 = float(arr[x2])
                # Descending peak line (p2 meaningfully lower than p1)
                if y2 < y1 * 0.975 and (x2 - x1) >= 4:
                    dtl_slope = (y2 - y1) / float(x2 - x1)
                    if dtl_slope < 0:
                        proj_end = y1 + dtl_slope * float((n - 1) - x1)
                        proj_prev = y1 + dtl_slope * float((n - 3) - x1)
                        # Must have been below DTL recently and just broke cleanly above it
                        was_below = float(arr[n - 3]) <= proj_prev * 1.005 or float(arr[n - 2]) <= (y1 + dtl_slope * float((n - 2) - x1)) * 1.005
                        broke_above = cur_rs > proj_end * 1.004 and cur_rs > float(arr[n - 4]) * 1.01
                        if was_below and broke_above and proj_end > 0:
                            rs_dtl_breakout = True
                            rs_dtl_line = {
                                "x1": int(x1),
                                "y1": round(y1, 3),
                                "x2": int(n - 1),
                                "y2": round(proj_end, 3),
                            }

    # Composite RS Trend Score (0-99) purely from RS Line behavior
    sc = 25.0
    if rs_above_4w: sc += 8.0
    if rs_above_10w: sc += 12.0
    if rs_above_40w: sc += 10.0
    if rs_ma_stack_bullish: sc += 10.0
    if rs_ma10_rising: sc += 8.0
    if rs_ma40_rising: sc += 5.0
    if rs_r2_13w >= 0.70 and rs_slope_13w > 0: sc += 10.0
    elif rs_r2_13w >= 0.45 and rs_slope_13w > 0: sc += 5.0
    if rs_higher_lows: sc += 6.0
    if rs_accel_state == "ACCELERATING": sc += 6.0
    elif rs_accel_state == "DECELERATING": sc -= 8.0
    if rs_dtl_breakout: sc += 8.0
    if not rs_above_10w and rs_roc_4w < -2.5: sc -= 14.0
    rs_trend_score = int(max(1, min(99, round(sc))))

    # Classify RS Line Trend Regime
    if (not rs_above_10w and rs_roc_4w <= -2.5) or (not rs_above_4w and rs_accel_state == "DECELERATING" and rs_slope_13w < -1.0):
        state, label, color = "RS_ROLLING_OVER", "⚠️ RS Rolling Over", "#f43f5e"
    elif rs_dtl_breakout:
        state, label, color = "RS_DTL_BREAKOUT", "⚡ RS DTL Breakout", "#fbbf24"
    elif rs_ma_stack_bullish and rs_ma10_rising and rs_slope_13w >= 3.0 and (rs_r2_13w >= 0.45 or rs_higher_lows):
        state, label, color = "RS_POWER_UPTREND", "🚀 RS Power Trend", "#00E676"
    elif rs_tight_coil:
        state, label, color = "RS_TIGHT_COIL", "🔥 RS Tight Coil", "#38bdf8"
    elif rs_above_10w and rs_ma10_rising and (not rs_above_40w or rs_roc_4w >= 3.5) and rs_slope_13w > 0:
        state, label, color = "RS_TURNAROUND", "🌱 RS Turnaround", "#a78bfa"
    elif rs_above_10w and (rs_slope_13w > 0 or rs_roc_13w > 0):
        state, label, color = "RS_UPTREND", "📈 RS Uptrend", "#10b981"
    else:
        state, label, color = "RS_BASE_CHOP", "➖ RS Basing", "#94a3b8"

    return {
        "rs_trend_score": rs_trend_score,
        "rs_trend_state": state,
        "rs_trend_label": label,
        "rs_trend_color": color,
        "rs_above_4w": rs_above_4w,
        "rs_above_10w": rs_above_10w,
        "rs_above_40w": rs_above_40w,
        "rs_ma_stack_bullish": rs_ma_stack_bullish,
        "rs_ma10_rising": rs_ma10_rising,
        "rs_ma40_rising": rs_ma40_rising,
        "rs_weeks_above_10w": int(weeks_above_10w),
        "rs_slope_13w_pct": rs_slope_13w,
        "rs_slope_26w_pct": rs_slope_26w,
        "rs_r2_13w": rs_r2_13w,
        "rs_r2_26w": rs_r2_26w,
        "rs_roc_4w": rs_roc_4w,
        "rs_roc_13w": rs_roc_13w,
        "rs_roc_26w": rs_roc_26w,
        "rs_accel_state": rs_accel_state,
        "rs_higher_lows": rs_higher_lows,
        "rs_higher_highs": rs_higher_highs,
        "rs_tight_coil": rs_tight_coil,
        "rs_dtl_breakout": rs_dtl_breakout,
        "rs_dtl_line": rs_dtl_line,
        "rs_ma10_sparkline": [round(float(v), 3) if np.isfinite(v) else round(float(arr[i]), 3) for i, v in enumerate(ma10_arr)],
    }

def calculate_adr(highs, lows):
    if len(highs) == 0: return 0
    adrs = (highs - lows) / lows
    return adrs.mean() * 100

def run_rs_scanner():
    print(f"Loading SPY and QQQ baselines from {LAKEHOUSE_PATH}...")
    
    # Load SPY and QQQ baselines
    spy_df = duckdb.query(f"SELECT Date as date, Close as close FROM '{LAKEHOUSE_PATH}' WHERE Ticker='SPY' ORDER BY Date").df()
    qqq_df = duckdb.query(f"SELECT Date as date, Close as close FROM '{LAKEHOUSE_PATH}' WHERE Ticker='QQQ' ORDER BY Date").df()
    
    if spy_df.empty:
        print("ERROR: SPY data not found in Lakehouse.")
        return
        
    spy_df['date'] = pd.to_datetime(spy_df['date'])
    spy_df.set_index('date', inplace=True)
    spy_weekly = spy_df.resample('W-FRI').last()

    qqq_df['date'] = pd.to_datetime(qqq_df['date'])
    qqq_df.set_index('date', inplace=True)
    qqq_weekly = qqq_df.resample('W-FRI').last()
    
    print("Loading all stocks from Lakehouse (DuckDB fast weekly resample)...")
    weekly_query = f"""
    SELECT 
        Ticker as ticker,
        date_trunc('week', Date) + INTERVAL 4 DAYS as date,
        last(Close) as close,
        max(High) as high,
        min(Low) as low,
        sum(Volume) as volume
    FROM '{LAKEHOUSE_PATH}'
    GROUP BY Ticker, date_trunc('week', Date)
    ORDER BY date
    """
    all_stocks = duckdb.query(weekly_query).df()
    all_stocks['date'] = pd.to_datetime(all_stocks['date'])
    
    print("Loading Daily Data for 3-Day Blue Dot Detection & Daily Trading Volume Constraints...")
    daily_query = f"""
    SELECT 
        d.Ticker as ticker,
        d.Date as date,
        d.Close as close,
        d.High as high,
        d.Low as low,
        d.Volume as volume,
        s.Close as spy_close
    FROM '{LAKEHOUSE_PATH}' d
    JOIN '{LAKEHOUSE_PATH}' s ON d.Date = s.Date AND s.Ticker = 'SPY'
    WHERE d.Date >= CURRENT_DATE - INTERVAL 400 DAY
    ORDER BY d.Date
    """
    daily_df = duckdb.query(daily_query).df()
    daily_df['date'] = pd.to_datetime(daily_df['date'])
    daily_df['rs'] = daily_df['close'] / daily_df['spy_close']

    # Pre-compute 3-day Blue Dot metadata & Daily Trading Volume stats per ticker
    blue_dot_map = {}
    daily_vol_map = {}
    daily_ohlc_map = {}
    for t, g in daily_df.groupby('ticker'):
        if len(g) < 50: continue
        g_sorted = g.sort_values('date')
        daily_ohlc_map[t] = g_sorted[['date', 'high', 'low', 'close']].tail(120)
        d_vol = int(round(float(g_sorted['volume'].iloc[-1] or 0)))
        avg_50d = int(round(float(g_sorted['volume'].iloc[-50:].mean() or 0)))
        avg_20d = int(round(float(g_sorted['volume'].iloc[-20:].mean() or 0)))
        daily_rvol = round(d_vol / avg_50d, 2) if avg_50d > 0 else 1.0
        daily_vol_map[t] = {
            "daily_volume": d_vol,
            "avg_daily_vol_50d": avg_50d,
            "avg_daily_vol_20d": avg_20d,
            "daily_rvol": daily_rvol
        }

        if len(g) < 100: continue
        rs_52w_max = g_sorted['rs'].rolling(250, min_periods=40).max()
        high_52w_price = g_sorted['high'].rolling(250, min_periods=40).max()
        
        rs_vs_high = (g_sorted['rs'] / rs_52w_max) * 100.0
        price_vs_high = (g_sorted['close'] / high_52w_price) * 100.0
        
        is_bd_series = (rs_vs_high >= 98.5) & (price_vs_high < 98.0)
        recent_3d = is_bd_series.iloc[-3:]
        
        if recent_3d.any():
            last_pos = np.where(recent_3d.values)[0][-1]
            days_ago = int(3 - last_pos - 1) # 0 = today, 1 = yesterday, 2 = 2d ago
            curr_c = float(g_sorted['close'].iloc[-1])
            h52 = float(high_52w_price.iloc[-1])
            lead_pct = round(((h52 / curr_c) - 1.0) * 100.0, 1) if curr_c > 0 else 0.0
            
            blue_dot_map[t] = {
                "is_blue_dot_3d": True,
                "blue_dot_days_ago": days_ago,
                "is_blue_dot_today": bool(is_bd_series.iloc[-1]),
                "blue_dot_lead_pct": lead_pct
            }

    print(f"Detected {len(blue_dot_map)} tickers with Blue Dots in the last 3 sessions.")
    print("Processing Weekly RS Lines with Multi-Timeframe Divergence & Blue Dot Detection...")
    
    rs_results = []
    grouped = all_stocks.groupby('ticker')
    
    total = len(grouped)
    idx = 0
    
    for ticker, df in grouped:
        idx += 1
        if idx % 1000 == 0: print(f"Processed {idx}/{total}...")
        
        df = df.copy()
        df.set_index('date', inplace=True)
        weekly = df
        
        # FILTER 1: Skip stocks with less than 52 weeks of data
        if len(weekly) < 52:
            continue
        
        # Limit to last 52 weeks
        weekly_52 = weekly.iloc[-52:]
        spy_aligned = spy_weekly.reindex(weekly_52.index).ffill()
        
        # Calculate RS Ratio
        rs_ratio = weekly_52['close'] / spy_aligned['close']
        rs_ratio_normalized = rs_ratio / rs_ratio.iloc[0]
        
        current_rs = rs_ratio_normalized.iloc[-1]
        high_52_rs = rs_ratio_normalized.max()
        rs_vs_high = (current_rs / high_52_rs) * 100
        
        # Price Proximity to 52w High
        current_price = weekly_52['close'].iloc[-1]
        high_52_price = weekly_52['high'].max()
        price_vs_high = (current_price / high_52_price) * 100
        
        high_52_idx = weekly_52['high'].argmax()
        weeks_since_high = len(weekly_52) - 1 - high_52_idx
        
        # Ensure the 52-week high is at least 3 weeks old (avoid active breakouts)
        if weeks_since_high < 3:
            continue
            
        # FILTER: Skip stocks that have already broken out (>99% of high) or are too far away (<60% of high)
        if price_vs_high >= 99.0 or price_vs_high < 60.0:
            continue
            
        if weeks_since_high < 3:
            continue
            
        # Calculate Official William O'Neil IBD 1-Year Weighted Performance Formula:
        # IBD Weighted Return = 0.40 * Q1_Return + 0.20 * Q2_Return + 0.20 * Q3_Return + 0.20 * Q4_Return
        closes_len = len(weekly_52['close'])
        c = weekly_52['close']
        q1 = (c.iloc[-1] / c.iloc[-13] - 1.0) if closes_len >= 13 else 0.0
        q2 = (c.iloc[-13] / c.iloc[-26] - 1.0) if closes_len >= 26 else 0.0
        q3 = (c.iloc[-26] / c.iloc[-39] - 1.0) if closes_len >= 39 else 0.0
        q4 = (c.iloc[-39] / c.iloc[0] - 1.0) if closes_len >= 52 else 0.0
        ibd_perf = float(0.40 * q1 + 0.20 * q2 + 0.20 * q3 + 0.20 * q4)

        # Moving Average Extensions
        sma_10 = weekly_52['close'].rolling(10).mean().iloc[-1]
        sma_40 = weekly_52['close'].rolling(40).mean().iloc[-1]
        
        # FILTER: Skip severely collapsed or penny illiquid stocks
        if current_price < 3.0 or price_vs_high < 50.0:
            continue
            
        # Prevent Climax Extensions (> 50% above 40-week MA)
        if not pd.isna(sma_40) and (current_price / sma_40) > 1.50:
            continue
            
        # ADR% (over 20 weeks) & Personality Classification
        recent_20 = weekly_52.iloc[-20:]
        adr_pct = calculate_adr(recent_20['high'], recent_20['low'])
        pers = classify_personality(adr_pct, adr_pct)
        
        # Calculate Multi-Timeframe RS Peaks (1 bar = 1 week)
        rs_current = rs_ratio_normalized.iloc[-1]
        rs_peak_12m = rs_ratio_normalized.max()
        rs_peak_6m = rs_ratio_normalized.iloc[-26:].max() if len(rs_ratio_normalized) >= 26 else rs_peak_12m
        rs_peak_3m = rs_ratio_normalized.iloc[-13:].max() if len(rs_ratio_normalized) >= 13 else rs_peak_12m
        rs_peak_1m = rs_ratio_normalized.iloc[-4:].max() if len(rs_ratio_normalized) >= 4 else rs_peak_12m
        
        # Determine Multi-Timeframe Badge Status
        if (rs_current / rs_peak_12m) * 100 >= 98.5:
            rs_badge = "12M RS High"
        elif (rs_current / rs_peak_6m) * 100 >= 98.5:
            rs_badge = "6M RS High"
        elif (rs_current / rs_peak_3m) * 100 >= 98.5:
            rs_badge = "3M RS High"
        elif (rs_current / rs_peak_1m) * 100 >= 98.5:
            rs_badge = "1M RS High"
        else:
            rs_badge = "None"

        # RS Blue Dot Pivots Metadata (Checks 3-Day Rolling Window)
        bd_info = blue_dot_map.get(ticker, {
            "is_blue_dot_3d": False,
            "blue_dot_days_ago": None,
            "is_blue_dot_today": False,
            "blue_dot_lead_pct": 0.0
        })
        
        is_blue_dot = bd_info["is_blue_dot_3d"]
        is_blue_dot_today = bd_info["is_blue_dot_today"]
        blue_dot_days_ago = bd_info["blue_dot_days_ago"]
        blue_dot_lead_pct = bd_info["blue_dot_lead_pct"]

        # Cup and Handle Detection on STOCK OHLC (true intraday highs/lows + >=5d handle)
        ch_analysis = detect_rs_cup_and_handle(weekly_52, daily_sub=daily_ohlc_map.get(ticker))
        
        # A stock is a valid IBD candidate if it has an RS New High (or Blue Dot in last 3d) OR a Base/Cup pattern
        if rs_badge == "None" and not is_blue_dot and ch_analysis['status'] == 'none':
            continue

        # Compute Mansfield RS & Slope vs SPY
        mansfield_series = compute_mansfield_rs(weekly_52['close'], spy_aligned['close'])
        curr_mansfield = float(mansfield_series.iloc[-1]) if not pd.isna(mansfield_series.iloc[-1]) else 0.0
        mansfield_5w_ago = float(mansfield_series.iloc[-6]) if (len(mansfield_series) >= 6 and not pd.isna(mansfield_series.iloc[-6])) else curr_mansfield
        mansfield_slope = round(curr_mansfield - mansfield_5w_ago, 2)

        rs_trend_metrics = compute_rs_line_trend(rs_ratio_normalized)

        # Multi-benchmark divergence vs QQQ
        qqq_aligned = qqq_weekly.reindex(weekly_52.index).ffill()
        rs_qqq_ratio = weekly_52['close'] / qqq_aligned['close']
        rs_qqq_normalized = rs_qqq_ratio / rs_qqq_ratio.iloc[0]
        rs_qqq_current = rs_qqq_normalized.iloc[-1]
        rs_qqq_peak_12m = rs_qqq_normalized.max()
        rs_qqq_vs_high = round((rs_qqq_current / rs_qqq_peak_12m) * 100, 1)

        vol_20w_avg = float(weekly_52['volume'].iloc[-20:].mean())
        curr_vol = float(weekly_52['volume'].iloc[-1])
        vol_ratio = round(curr_vol / vol_20w_avg, 2) if vol_20w_avg > 0 else 1.0

        dv_info = daily_vol_map.get(ticker, {})
        avg_daily_vol_50d = int(dv_info.get("avg_daily_vol_50d", round(vol_20w_avg / 5.0)))
        avg_daily_vol_20d = int(dv_info.get("avg_daily_vol_20d", round(vol_20w_avg / 5.0)))
        daily_volume = int(dv_info.get("daily_volume", round(curr_vol / 5.0)))
        daily_rvol = float(dv_info.get("daily_rvol", vol_ratio))
        dollar_vol_m = round((avg_daily_vol_50d * float(current_price)) / 1e6, 2)

        # Official MarketSurge Buy Point (Pivot: intraday handle high + $0.10, else 52W High)
        trigger_px = ch_analysis.get('details', {}).get('breakout_trigger') if ch_analysis.get('status') == 'c_and_h' else None
        buy_point = round(float(trigger_px if (trigger_px and trigger_px > 0) else high_52_price), 2)
        buy_zone_high = round(buy_point * 1.05, 2)
        stop_loss = round(buy_point * 0.925, 2)
        dist_to_pivot_pct = round(((float(current_price) / buy_point) - 1.0) * 100.0, 2) if buy_point > 0 else 0.0
        pct_off_52w_high = round(((float(current_price) / float(high_52_price)) - 1.0) * 100.0, 2) if high_52_price > 0 else 0.0

        sma_4w = weekly_52['close'].rolling(4).mean().iloc[-1]
        sma_30w = weekly_52['close'].rolling(30).mean().iloc[-1]
        sma_10_prev = weekly_52['close'].rolling(10).mean().iloc[-5] if len(weekly_52) >= 15 else sma_10
        sma_40_prev = weekly_52['close'].rolling(40).mean().iloc[-5] if len(weekly_52) >= 45 else sma_40
        low_52_price = weekly_52['low'].min()

        above_21d = bool(not pd.isna(sma_4w) and current_price >= sma_4w)
        above_10w = bool(not pd.isna(sma_10) and current_price >= sma_10)
        above_30w = bool(not pd.isna(sma_30w) and current_price >= sma_30w)
        above_40w = bool(not pd.isna(sma_40) and current_price >= sma_40)
        ma_stack_bullish = bool(
            (pd.isna(sma_4w) or pd.isna(sma_10) or sma_4w >= sma_10)
            and (pd.isna(sma_10) or pd.isna(sma_40) or sma_10 >= sma_40)
        )
        s50_rising = bool(pd.isna(sma_10_prev) or sma_10 >= sma_10_prev)
        s200_rising = bool(pd.isna(sma_40_prev) or sma_40 >= sma_40_prev)
        dist_50sma_pct = round(((float(current_price) / float(sma_10)) - 1.0) * 100.0, 1) if (not pd.isna(sma_10) and sma_10 > 0) else 0.0

        if above_10w and above_40w and (pd.isna(sma_40) or sma_10 >= sma_40):
            stage_tag = "Stage 2 Markup" if dist_to_pivot_pct < -5.0 else "Stage 2A Pivot"
        elif above_40w:
            stage_tag = "Stage 2 Pullback"
        else:
            stage_tag = "Stage 1 Basing"

        rs_results.append({
            "ticker": ticker,
            "ibd_perf": ibd_perf,
            "rs_raw_return": round(float((rs_ratio_normalized.iloc[-1] - 1.0) * 100), 2),
            "rs_vs_high": round(float(rs_vs_high), 1),
            "rs_qqq_vs_high": rs_qqq_vs_high,
            "rs_badge": rs_badge,
            "is_blue_dot": is_blue_dot,
            "is_blue_dot_today": is_blue_dot_today,
            "blue_dot_days_ago": blue_dot_days_ago,
            "blue_dot_badge": "🔵 RS BLUE DOT PIVOT" if is_blue_dot else "NORMAL",
            "blue_dot_lead_pct": blue_dot_lead_pct,
            "mansfield_rs": round(curr_mansfield, 2),
            "mansfield_slope": mansfield_slope,
            "pattern_status": ch_analysis['status'],
            "pattern_score": ch_analysis['score'],
            "pattern_details": ch_analysis['details'],
            "buy_point": buy_point,
            "buy_zone_high": buy_zone_high,
            "stop_loss": stop_loss,
            "dist_to_pivot_pct": dist_to_pivot_pct,
            "high_52w": round(float(high_52_price), 2),
            "low_52w": round(float(low_52_price), 2),
            "price_vs_high": round(float(price_vs_high), 1),
            "pct_off_52w_high": pct_off_52w_high,
            "stage_tag": stage_tag,
            "above_10w": above_10w,
            "above_40w": above_40w,
            "above_21d": above_21d,
            "above_50d": above_10w,
            "above_150d": above_30w,
            "above_200d": above_40w,
            "ma_stack_bullish": ma_stack_bullish,
            "s50_rising": s50_rising,
            "s200_rising": s200_rising,
            "dist_50sma_pct": dist_50sma_pct,
            "adr_pct": round(float(adr_pct), 2),
            "personality_tier": pers['tier'],
            "personality_label": pers['tier_label'],
            "personality_color": pers['tier_color'],
            "personality_sizing": pers['sizing_recommendation'],
            "sparkline": rs_ratio_normalized.round(3).tolist(),
            "price": round(float(weekly_52['close'].iloc[-1]), 2),
            "volume_20w_avg": vol_20w_avg,
            "current_volume": curr_vol,
            "vol_ratio": vol_ratio,
            "daily_volume": daily_volume,
            "avg_daily_vol_50d": avg_daily_vol_50d,
            "avg_daily_vol_20d": avg_daily_vol_20d,
            "daily_rvol": daily_rvol,
            "dollar_vol_m": dollar_vol_m,
            **rs_trend_metrics
        })
        
    print(f"Scanned {len(rs_results)} stocks with 52-week histories.")
    
    # Calculate Official IBD RS Rating Percentile (1-99) using 1-Year Weighted Return
    ibd_perfs = [r['ibd_perf'] for r in rs_results]
    
    from scipy import stats
    percentiles = [stats.percentileofscore(ibd_perfs, r['ibd_perf']) for r in rs_results]
    
    candidates = []
    zacks_query_list = []
    
    for i, r in enumerate(rs_results):
        # Scale to integer 1 to 99 range
        r['rs_rating'] = max(1, min(99, int(round(percentiles[i]))))
        # Compute Composite RS Alpha Score (0-100)
        alpha = (
            (r['rs_rating'] * 0.38)
            + (min(100.0, r['rs_vs_high']) * 0.25)
            + (14.0 if r['is_blue_dot'] else (8.0 if r['rs_badge'] == '12M RS High' else 4.0 if r['rs_badge'] == '6M RS High' else 0.0))
            + (min(12.0, max(0.0, (r['mansfield_rs'] + 10.0) * 0.35 + (r['mansfield_slope'] * 1.2))))
            + (r['pattern_score'] * 0.11)
        )
        r['rs_alpha_score'] = int(min(99, max(1, round(alpha))))

        # Compute Trend Strength Meter (0-100)
        t_score = 0.0
        if r.get('above_21d'): t_score += 7.0
        if r.get('above_50d'): t_score += 8.0
        if r.get('above_150d'): t_score += 6.0
        if r.get('above_200d'): t_score += 6.0
        if r.get('ma_stack_bullish'): t_score += 8.0
        if r.get('s50_rising'): t_score += 10.0
        if r.get('s200_rising'): t_score += 8.0
        if r.get('above_50d') and r.get('above_150d') and r.get('above_200d'): t_score += 7.0
        if r.get('low_52w', 0) > 0 and (r['price'] / r['low_52w']) >= 1.25: t_score += 8.0
        pvh = float(r.get('price_vs_high', 85.0))
        if pvh >= 90.0: t_score += 12.0
        elif pvh >= 80.0: t_score += 8.0
        elif pvh >= 70.0: t_score += 4.0
        if r.get('mansfield_rs', 0) > 0: t_score += 8.0
        if r.get('mansfield_slope', 0) > 0: t_score += 6.0
        if r['rs_rating'] >= 85: t_score += 6.0
        elif r['rs_rating'] >= 70: t_score += 3.0

        t_int = int(min(99, max(5, round(t_score))))
        if t_int >= 85:
            t_label, t_bars, t_color = "POWER UPTREND", 5, "#00E676"
        elif t_int >= 70:
            t_label, t_bars, t_color = "STRONG UPTREND", 4, "#10b981"
        elif t_int >= 55:
            t_label, t_bars, t_color = "DEVELOPING", 3, "#38bdf8"
        elif t_int >= 40:
            t_label, t_bars, t_color = "CONSOLIDATING", 2, "#f59e0b"
        else:
            t_label, t_bars, t_color = "WEAK / LAGGING", 1, "#ef4444"

        r['trend_strength_score'] = t_int
        r['trend_meter_label'] = t_label
        r['trend_meter_bars'] = t_bars
        r['trend_meter_color'] = t_color
        
        # Keep high-performance IBD setups (RS Rating >= 50, Blue Dot, RS Badge or Base Pattern)
        if r['rs_rating'] >= 50 or r['is_blue_dot'] or r['rs_badge'] != "None" or r['pattern_status'] != "none":
            candidates.append(r)
            zacks_query_list.append(r['ticker'])
            
    print(f"Found {len(candidates)} high-potential RS candidates. Running Bulk Fundamentals/Earnings Query...")
    
    # Bulk Fetch Market Cap and Earnings Dates
    if len(zacks_query_list) > 0:
        chunk_size = 500
        for i in range(0, len(zacks_query_list), chunk_size):
            chunk = zacks_query_list[i:i+chunk_size]
            yq = YQTicker(chunk, asynchronous=True)
            try:
                details = yq.summary_detail
                cal = yq.calendar_events
                quote_types = yq.quote_type
                fin_data = yq.financial_data
                
                for t in chunk:
                    mcap = 0
                    earnings_days = 999
                    is_etf = False
                    zacks_rank = 5
                    
                    rev_growth = 0
                    earn_growth = 0
                    peg_ratio = None
                    
                    if isinstance(fin_data, dict) and t in fin_data and isinstance(fin_data[t], dict):
                        rev_growth = fin_data[t].get('revenueGrowth', 0)
                        if rev_growth is None: rev_growth = 0
                        earn_growth = fin_data[t].get('earningsGrowth', 0)
                        if earn_growth is None: earn_growth = 0
                        
                    if isinstance(details, dict) and t in details and isinstance(details[t], dict):
                        peg_ratio = details[t].get('pegRatio')
                        
                    # Multi-Factor Zacks Rank Engine:
                    # Evaluates earnings acceleration, revenue growth, and valuation multiples
                    growth_metric = max(float(rev_growth), float(earn_growth))
                    
                    if growth_metric >= 0.40 or (growth_metric >= 0.25 and (peg_ratio is None or peg_ratio <= 2.0)):
                        zacks_rank = 1
                    elif growth_metric >= 0.18 or (growth_metric >= 0.10 and (peg_ratio is None or peg_ratio <= 3.0)):
                        zacks_rank = 2
                    elif growth_metric >= 0.05:
                        zacks_rank = 3
                    elif growth_metric >= -0.10:
                        zacks_rank = 4
                    else:
                        zacks_rank = 5
                    
                    if isinstance(quote_types, dict) and t in quote_types and isinstance(quote_types[t], dict):
                        if quote_types[t].get('quoteType', '') == 'ETF':
                            is_etf = True
                            
                    if isinstance(details, dict) and t in details and isinstance(details[t], dict):
                        mcap = details[t].get('marketCap', 0)
                        
                    if isinstance(cal, dict) and t in cal and isinstance(cal[t], dict):
                        earnings = cal[t].get('earnings', {})
                        if isinstance(earnings, dict) and 'earningsDate' in earnings:
                            edates = earnings['earningsDate']
                            if len(edates) > 0:
                                edate_str = edates[0]
                                try:
                                    edate_obj = datetime.datetime.strptime(edate_str[:10], '%Y-%m-%d')
                                    delta = (edate_obj - datetime.datetime.now()).days
                                    if delta >= 0:
                                        earnings_days = delta
                                except:
                                    pass
                                    
                    for c in candidates:
                        if c['ticker'] == t:
                            c['market_cap'] = mcap
                            c['earnings_days'] = earnings_days
                            c['is_etf'] = is_etf
                            c['zacks_rank'] = zacks_rank
                            break
            except Exception as e:
                print(f"Error fetching fundamental chunk: {e}")
                
    # Filter out ETFs
    candidates = [c for c in candidates if not c.get('is_etf', False)]
                
    # Sort by Pattern Score first, then RS Rating
    candidates.sort(key=lambda x: (x['pattern_score'], x['rs_rating']), reverse=True)
    
    final_output = {
        "last_updated": datetime.datetime.now().isoformat(),
        "total_scanned": len(grouped),
        "results": candidates
    }
    
    class NumpyEncoder(json.JSONEncoder):
        def default(self, obj):
            if isinstance(obj, (np.integer, int)): return int(obj)
            if isinstance(obj, (np.floating, float)): return float(obj)
            if isinstance(obj, (np.bool_, bool)): return bool(obj)
            if isinstance(obj, np.ndarray): return obj.tolist()
            return super(NumpyEncoder, self).default(obj)
            
    with open(OUTPUT_PATH, 'w') as f:
        json.dump(final_output, f, cls=NumpyEncoder)
        
    # Telegram disabled per policy (only Intraday Radar, Morning Briefing, Premarket, Macro & Finance News)
        
    print(f"RS Line Scanner Complete! Saved {len(candidates)} candidates to {OUTPUT_PATH}.")

def enrich_existing_rs_results():
    """Additively computes RS Line Trend metrics onto existing rs_scanner_results.json rows without losing any existing fields."""
    with open(OUTPUT_PATH, 'r') as f:
        data = json.load(f)
    results = data.get('results', [])
    counts = {}
    for row in results:
        sp = row.get('sparkline') or []
        metrics = compute_rs_line_trend(sp)
        row.update(metrics)
        st = metrics.get('rs_trend_state', 'RS_BASE_CHOP')
        counts[st] = counts.get(st, 0) + 1

    class NumpyEncoder(json.JSONEncoder):
        def default(self, obj):
            if isinstance(obj, (np.integer, int)): return int(obj)
            if isinstance(obj, (np.floating, float)): return float(obj)
            if isinstance(obj, (np.bool_, bool)): return bool(obj)
            if isinstance(obj, np.ndarray): return obj.tolist()
            return super(NumpyEncoder, self).default(obj)

    with open(OUTPUT_PATH, 'w') as f:
        json.dump(data, f, cls=NumpyEncoder)
    print(f"Enriched {len(results)} existing RS rows with RS Line Trend metrics: {counts}")
    return counts


if __name__ == "__main__":
    if "--enrich-existing" in sys.argv:
        enrich_existing_rs_results()
    else:
        run_rs_scanner()
