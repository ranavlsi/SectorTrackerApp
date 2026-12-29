#!/usr/bin/env python3
"""
High-Conviction Live Intraday Pivot Radar (RS Line Scanner)
===========================================================
Monitors liquid RS leaders approaching (-3.0% to 0%) or breaking (0% to +5.0%)
their institutional pivot, scoring every candidate across 4 intraday pillars:
  1. Volume & Pace (Intraday RVOL Pace, 3-Bar Surge, Up/Down Volume Ratio)
  2. VSA — Volume Spread Analysis (Demand / Absorption / No-Supply vs Upthrust Veto)
  3. Value Area Migration (Current 70% VA vs Prior RTH Value Area)
  4. POC Migration & VWAP Alignment (Session & Intraday POC Shift + VWAP Hold)
"""
from __future__ import annotations

import json
import math
import os
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

import duckdb
import numpy as np
import pandas as pd
import pytz
from dotenv import load_dotenv

try:
    from backend import market_hours
except Exception:
    import market_hours

try:
    from alpaca.data.enums import DataFeed
    from alpaca.data.historical import StockHistoricalDataClient
    from alpaca.data.requests import StockBarsRequest
    from alpaca.data.timeframe import TimeFrame, TimeFrameUnit
except Exception:
    DataFeed = None
    StockHistoricalDataClient = None
    StockBarsRequest = None
    TimeFrame = None
    TimeFrameUnit = None

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(BASE_DIR)
load_dotenv(os.path.join(BASE_DIR, '.env'))

INTRADAY_PARQUET = os.path.join(BASE_DIR, 'data', 'intraday_live.parquet')
OUTPUT_JSON = os.path.join(PROJECT_DIR, 'public', 'live_market_alerts.json')
RS_JSON = os.path.join(PROJECT_DIR, 'public', 'rs_scanner_results.json')
ET_TZ = pytz.timezone('US/Eastern')

MAX_DEEP_CANDIDATES = 60
MIN_AVG_DAILY_VOL = 2_000_000


def _sf(val: Any, default: float = 0.0) -> float:
    try:
        if val is None:
            return default
        f = float(val)
        return default if (math.isnan(f) or math.isinf(f)) else f
    except Exception:
        return default


def _sanitize_json(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): _sanitize_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_sanitize_json(x) for x in obj]
    if isinstance(obj, float):
        return 0.0 if (math.isnan(obj) or math.isinf(obj)) else obj
    if hasattr(obj, 'item'):
        try:
            return _sanitize_json(obj.item())
        except Exception:
            return str(obj)
    return obj


def _write_alerts_atomic(alerts: List[Dict[str, Any]], summary: Optional[Dict[str, Any]] = None) -> None:
    os.makedirs(os.path.dirname(OUTPUT_JSON), exist_ok=True)
    payload = _sanitize_json({
        "last_updated": datetime.now().isoformat(),
        "summary": summary or {
            "total_near_pivot": 0,
            "flashing_count": 0,
            "approaching_count": 0,
            "breaking_count": 0,
            "filtered_low_conviction": 0,
            "vsa_vetoed": 0,
            "min_avg_daily_vol": MIN_AVG_DAILY_VOL,
        },
        "alerts": alerts,
    })
    tmp_path = f"{OUTPUT_JSON}.tmp.{os.getpid()}"
    with open(tmp_path, 'w', encoding='utf-8') as f:
        json.dump(payload, f, allow_nan=False)
    os.replace(tmp_path, OUTPUT_JSON)


def _session_cutoff_et() -> datetime:
    try:
        return market_hours.session_start_et()
    except Exception:
        now_et = datetime.now(ET_TZ)
        return now_et.replace(hour=0, minute=0, second=0, microsecond=0)


def _rth_elapsed_fraction(now_et: datetime) -> float:
    """U-shaped RTH cumulative volume fraction (floor 0.06 outside regular hours)."""
    mins = now_et.hour * 60 + now_et.minute
    rth_open = 9 * 60 + 30
    rth_close = 16 * 60
    if mins <= rth_open:
        return 0.06
    if mins >= rth_close:
        return 1.0
    since_open = mins - rth_open  # 0 .. 390
    if since_open <= 30:
        # 09:30 -> 10:00: 0.06 -> 0.18
        return 0.06 + (since_open / 30.0) * 0.12
    if since_open <= 60:
        # 10:00 -> 10:30: 0.18 -> 0.28
        return 0.18 + ((since_open - 30) / 30.0) * 0.10
    # 10:30 -> 16:00 (330 min): 0.28 -> 1.00
    return min(1.0, 0.28 + ((since_open - 60) / 330.0) * 0.72)


def _compute_volume_profile_5m(
    df: pd.DataFrame,
    bins: int = 36,
    va_pct: float = 0.70,
) -> Optional[Dict[str, float]]:
    """Computes POC, VAH, VAL, and VA midpoint over 5-minute OHLCV bars."""
    if df is None or len(df) < 2:
        return None

    lows = pd.to_numeric(df['Low'], errors='coerce').to_numpy(dtype=float)
    highs = pd.to_numeric(df['High'], errors='coerce').to_numpy(dtype=float)
    closes = pd.to_numeric(df['Close'], errors='coerce').to_numpy(dtype=float)
    vols = pd.to_numeric(df['Volume'], errors='coerce').fillna(0.0).to_numpy(dtype=float)

    valid = np.isfinite(lows) & np.isfinite(highs) & np.isfinite(closes) & (vols > 0)
    if np.sum(valid) < 2:
        return None

    lows = lows[valid]
    highs = highs[valid]
    closes = closes[valid]
    vols = vols[valid]

    total_vol = float(np.sum(vols))
    if total_vol <= 0:
        return None

    p_min = float(np.min(lows))
    p_max = float(np.max(highs))
    if p_max <= p_min + 1e-6:
        mid_p = float(np.mean(closes))
        return {
            "poc": round(mid_p, 2),
            "vah": round(mid_p, 2),
            "val": round(mid_p, 2),
            "mid": round(mid_p, 2),
            "total_vol": total_vol,
        }

    edges = np.linspace(p_min, p_max, bins + 1)
    bin_vols = np.zeros(bins, dtype=float)
    step = (p_max - p_min) / bins

    for lo, hi, v in zip(lows, highs, vols):
        if hi <= lo + 1e-6:
            idx = min(bins - 1, max(0, int((lo - p_min) / step)))
            bin_vols[idx] += v
            continue
        i0 = max(0, int((lo - p_min) / step))
        i1 = min(bins - 1, int((hi - p_min) / step))
        if i0 == i1:
            bin_vols[i0] += v
        else:
            overlaps = np.minimum(edges[i0 + 1:i1 + 2], hi) - np.maximum(edges[i0:i1 + 1], lo)
            overlaps = np.maximum(0.0, overlaps)
            o_sum = float(np.sum(overlaps))
            if o_sum > 0:
                bin_vols[i0:i1 + 1] += v * (overlaps / o_sum)
            else:
                bin_vols[i0] += v

    poc_idx = int(np.argmax(bin_vols))
    poc_price = float((edges[poc_idx] + edges[poc_idx + 1]) / 2.0)

    target = total_vol * va_pct
    acc = float(bin_vols[poc_idx])
    lo_idx = poc_idx
    hi_idx = poc_idx

    while acc < target and (lo_idx > 0 or hi_idx < bins - 1):
        v_lo = float(bin_vols[lo_idx - 1]) if lo_idx > 0 else -1.0
        v_hi = float(bin_vols[hi_idx + 1]) if hi_idx < bins - 1 else -1.0
        if v_hi >= v_lo:
            hi_idx += 1
            acc += max(0.0, v_hi)
        else:
            lo_idx -= 1
            acc += max(0.0, v_lo)

    val_price = float(edges[lo_idx])
    vah_price = float(edges[hi_idx + 1])
    va_mid = (val_price + vah_price) / 2.0
    return {
        "poc": round(poc_price, 2),
        "vah": round(vah_price, 2),
        "val": round(val_price, 2),
        "mid": round(va_mid, 2),
        "total_vol": total_vol,
    }


def _fetch_batched_5m_bars(tickers: List[str], now_et: datetime) -> Dict[str, Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]]:
    """
    Fetches 5m bars (SIP + IEX) for up to ~60 tickers in batched Alpaca calls.
    Returns ticker -> (combined_recent_df, curr_session_df, prev_rth_df), all indexed in ET_TZ.
    """
    out: Dict[str, Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]] = {}
    if not tickers or StockHistoricalDataClient is None or StockBarsRequest is None or DataFeed is None:
        return out

    api_key = os.getenv("APCA_API_KEY_ID")
    secret_key = os.getenv("APCA_API_SECRET_KEY")
    if not api_key or not secret_key:
        return out

    client = StockHistoricalDataClient(api_key, secret_key)
    alpaca_to_sym: Dict[str, str] = {}
    for s in tickers:
        a_sym = s.upper().strip().replace('-', '.')
        alpaca_to_sym[a_sym] = s.upper().strip()

    alpaca_list = sorted(alpaca_to_sym.keys())

    def _fetch_feed(sym_list: List[str], start_dt: datetime, end_dt: Optional[datetime], feed: Any, chunk_size: int) -> Dict[str, pd.DataFrame]:
        res: Dict[str, pd.DataFrame] = {}
        for i in range(0, len(sym_list), chunk_size):
            chunk = sym_list[i:i + chunk_size]
            try:
                kwargs: Dict[str, Any] = {
                    "symbol_or_symbols": chunk,
                    "timeframe": TimeFrame(5, TimeFrameUnit.Minute),
                    "start": start_dt,
                    "feed": feed,
                }
                if end_dt is not None:
                    kwargs["end"] = end_dt
                bars = client.get_stock_bars(StockBarsRequest(**kwargs))
                df = getattr(bars, "df", None)
                if df is None or df.empty:
                    continue
                if isinstance(df.index, pd.MultiIndex):
                    for sym_key, grp in df.groupby(level=0):
                        sub = grp.droplevel(0).copy()
                        if not sub.empty:
                            res[str(sym_key)] = sub
                elif len(chunk) == 1:
                    res[chunk[0]] = df.copy()
            except Exception as e:
                print(f"[Live Market Scanner] Alpaca 5m {feed} fetch warning: {e}")
        return res

    sip_end = now_et - timedelta(minutes=16)
    sip_start = now_et - timedelta(days=5)
    sess_start = _session_cutoff_et()
    sess_start_utc = pd.Timestamp(sess_start).tz_convert('UTC')
    iex_start = max(sess_start, now_et - timedelta(minutes=30))

    sip_map = _fetch_feed(alpaca_list, sip_start, sip_end, DataFeed.SIP, chunk_size=60)
    iex_map: Dict[str, pd.DataFrame] = {}
    if market_hours.is_23x5_session_open(now_et):
        iex_map = _fetch_feed(alpaca_list, iex_start, None, DataFeed.IEX, chunk_size=60)

    for a_sym, orig_sym in alpaca_to_sym.items():
        p_sip = sip_map.get(a_sym)
        p_iex = iex_map.get(a_sym)
        sub_sip = p_sip.copy() if (p_sip is not None and not p_sip.empty) else pd.DataFrame()
        sub_iex = p_iex.copy() if (p_iex is not None and not p_iex.empty) else pd.DataFrame()
        if not sub_sip.empty:
            sub_sip['is_sip'] = True
        if not sub_iex.empty:
            sub_iex['is_sip'] = False
        parts = [p for p in (sub_sip, sub_iex) if not p.empty]
        if not parts:
            continue

        sub = pd.concat(parts, axis=0) if len(parts) > 1 else parts[0].copy()
        if sub.index.tz is None:
            sub.index = sub.index.tz_localize('UTC')
        idx_utc = sub.index.tz_convert('UTC')
        sub.index = idx_utc
        sub = sub[~sub.index.duplicated(keep='first')].sort_index()
        sub = sub.rename(columns={
            'open': 'Open',
            'high': 'High',
            'low': 'Low',
            'close': 'Close',
            'volume': 'Volume',
        })
        sub = sub.dropna(subset=['Open', 'High', 'Low', 'Close', 'Volume'])
        if sub.empty:
            continue

        sub_et = sub.copy()
        sub_et.index = sub_et.index.tz_convert(ET_TZ)

        # Current active session bars; prefer RTH bars once RTH is underway
        curr_mask_utc = sub.index >= sess_start_utc
        curr_all = sub_et[curr_mask_utc]
        if not curr_all.empty:
            rth_today = curr_all.between_time('09:30', '16:00')
            curr_df = rth_today if len(rth_today) >= 2 else curr_all
        else:
            curr_df = curr_all

        # Prior completed RTH session bars
        prior_all = sub_et[~curr_mask_utc]
        prev_df = pd.DataFrame()
        if not prior_all.empty:
            prior_rth = prior_all.between_time('09:30', '16:00')
            if not prior_rth.empty:
                last_prev_date = prior_rth.index[-1].date()
                prev_df = prior_rth[prior_rth.index.date == last_prev_date]

        out[orig_sym] = (sub_et, curr_df, prev_df)

    return out


def _score_volume_pillar(
    curr_df: pd.DataFrame,
    prev_df: pd.DataFrame,
    avg_daily_vol: float,
    now_et: datetime,
    fallback_vol_1m: int,
) -> Tuple[int, Dict[str, Any]]:
    if curr_df is None or curr_df.empty:
        return 6, {
            "pace_rvol": 1.0,
            "vol_surge_3bar": 1.0,
            "up_down_vol_ratio": 1.0,
            "score": 6,
            "label": f"1m Vol {fallback_vol_1m:,}",
        }

    # Prefer consolidated SIP bars for volume-based calculations (IEX last-16m bars carry ~3-10% of volume)
    sip_curr = curr_df[curr_df['is_sip']] if ('is_sip' in curr_df.columns and curr_df['is_sip'].any()) else curr_df
    vols = pd.to_numeric(sip_curr['Volume'], errors='coerce').fillna(0.0)
    today_cum_vol = float(vols.sum())
    vol_as_of_et = sip_curr.index[-1].to_pydatetime() if not sip_curr.empty else now_et
    elapsed_frac = _rth_elapsed_fraction(vol_as_of_et)
    denom = max(50_000.0, avg_daily_vol * elapsed_frac)
    pace_rvol = today_cum_vol / denom if avg_daily_vol > 0 else 1.0

    # 3-bar surge vs prior session 5m mean (evaluated strictly on consolidated SIP bars)
    last3_mean = float(vols.iloc[-3:].mean()) if len(vols) >= 1 else 0.0
    if prev_df is not None and len(prev_df) >= 5:
        base_5m_mean = float(pd.to_numeric(prev_df['Volume'], errors='coerce').fillna(0.0).mean())
    elif len(vols) > 3:
        base_5m_mean = float(vols.iloc[:-3].mean())
    else:
        base_5m_mean = max(1.0, (avg_daily_vol / 78.0) if avg_daily_vol > 0 else last3_mean)
    vol_surge_3bar = last3_mean / max(1.0, base_5m_mean)

    closes = pd.to_numeric(sip_curr['Close'], errors='coerce')
    opens = pd.to_numeric(sip_curr['Open'], errors='coerce')
    up_mask = closes >= opens
    up_vol = float(vols[up_mask].sum())
    down_vol = float(vols[~up_mask].sum())
    up_down_ratio = up_vol / max(1.0, down_vol) if down_vol > 0 else (2.5 if up_vol > 0 else 1.0)
    up_down_ratio = min(5.0, up_down_ratio)

    pts = 0
    if pace_rvol >= 1.5:
        pts += 12
    elif pace_rvol >= 1.2:
        pts += 8
    elif pace_rvol >= 0.9:
        pts += 4

    if vol_surge_3bar >= 1.8:
        pts += 7
    elif vol_surge_3bar >= 1.3:
        pts += 4

    if up_down_ratio >= 1.6:
        pts += 6
    elif up_down_ratio >= 1.2:
        pts += 3

    pts = min(25, pts)
    if pts >= 18:
        lbl = f"🔊 {pace_rvol:.1f}x Pace • {vol_surge_3bar:.1f}x Surge"
    elif pts >= 12:
        lbl = f"📊 {pace_rvol:.1f}x RVOL • U/D {up_down_ratio:.1f}"
    else:
        lbl = f"🔉 {pace_rvol:.1f}x RVOL"

    return pts, {
        "pace_rvol": round(pace_rvol, 2),
        "vol_surge_3bar": round(vol_surge_3bar, 2),
        "up_down_vol_ratio": round(up_down_ratio, 2),
        "score": pts,
        "label": lbl,
    }


def _score_vsa_pillar(sub_df: pd.DataFrame, dist_pct: float) -> Tuple[int, int, Dict[str, Any]]:
    """Returns (vsa_pts 0..25, penalty <=0, vsa_dict). Uses consolidated SIP bars for volume VSA."""
    if sub_df is None or len(sub_df) < 5:
        return 6, 0, {
            "signal": "NEUTRAL",
            "label": "⚪ VSA Pending",
            "veto": False,
            "score": 6,
        }

    # Check latest IEX-only bars strictly for severe price-action upthrust wicks near/above pivot
    if 'is_sip' in sub_df.columns:
        iex_tail = sub_df[~sub_df['is_sip']].tail(2)
        if not iex_tail.empty and dist_pct >= -0.8:
            for _, irow in iex_tail.iterrows():
                sp = max(1e-6, float(irow['High']) - float(irow['Low']))
                clv_i = (float(irow['Close']) - float(irow['Low'])) / sp
                uwick_i = (float(irow['High']) - max(float(irow['Open']), float(irow['Close']))) / sp
                if uwick_i >= 0.62 and clv_i <= 0.25 and float(irow['Close']) < float(irow['Open']):
                    return 0, -20, {
                        "signal": "UPTHRUST_REJECTION",
                        "label": "🚫 VSA Upthrust",
                        "veto": True,
                        "score": 0,
                    }
        sip_df = sub_df[sub_df['is_sip']]
    else:
        sip_df = sub_df

    if sip_df is None or len(sip_df) < 5:
        return 6, 0, {
            "signal": "NEUTRAL",
            "label": "⚪ VSA Pending",
            "veto": False,
            "score": 6,
        }

    df = sip_df.tail(35).copy()
    vol = pd.to_numeric(df['Volume'], errors='coerce').fillna(0.0)
    high = pd.to_numeric(df['High'], errors='coerce')
    low = pd.to_numeric(df['Low'], errors='coerce')
    close = pd.to_numeric(df['Close'], errors='coerce')
    opn = pd.to_numeric(df['Open'], errors='coerce')

    spread = (high - low).clip(lower=1e-6)
    vol_sma20 = vol.rolling(20, min_periods=5).mean().clip(lower=1.0)
    atr20 = spread.rolling(20, min_periods=5).mean().clip(lower=1e-6)

    rvol = vol / vol_sma20
    spread_r = spread / atr20
    clv = ((close - low) / spread).clip(0.0, 1.0)
    upper_wick = (high - np.maximum(opn, close)) / spread

    recent4 = df.iloc[-4:]
    n = len(df)
    last2_idx = range(max(0, n - 2), n)
    last3_idx = range(max(0, n - 3), n)

    # 1. Veto: Upthrust Rejection near/above pivot
    if dist_pct >= -1.2:
        for idx in last2_idx:
            if float(rvol.iloc[idx]) >= 1.6 and (float(clv.iloc[idx]) <= 0.35 or float(upper_wick.iloc[idx]) >= 0.48):
                return 0, -20, {
                    "signal": "UPTHRUST_REJECTION",
                    "label": "🚫 VSA Upthrust",
                    "veto": True,
                    "score": 0,
                }

    # 2. Churning / Supply Absorption Warning
    for idx in last2_idx:
        if float(rvol.iloc[idx]) >= 1.7 and float(spread_r.iloc[idx]) <= 0.90 and float(clv.iloc[idx]) <= 0.40:
            return 2, -12, {
                "signal": "CHURNING_SUPPLY",
                "label": "⚠️ VSA Churn",
                "veto": False,
                "score": 2,
            }

    # 3. Strong Demand Expansion
    for idx in last3_idx:
        if (
            float(rvol.iloc[idx]) >= 1.5
            and float(spread_r.iloc[idx]) >= 1.15
            and float(clv.iloc[idx]) >= 0.68
            and float(close.iloc[idx]) >= float(opn.iloc[idx])
        ):
            return 24, 0, {
                "signal": "STRONG_DEMAND",
                "label": "🟢 VSA Demand",
                "veto": False,
                "score": 24,
            }

    # 4. Institutional Absorption
    for idx in last3_idx:
        if float(rvol.iloc[idx]) >= 1.35 and float(spread_r.iloc[idx]) <= 1.05 and float(clv.iloc[idx]) >= 0.55:
            return 19, 0, {
                "signal": "ABSORPTION",
                "label": "🛡️ VSA Absorption",
                "veto": False,
                "score": 19,
            }

    # 5. No-Supply Test followed by higher close / firm CLV
    if n >= 3:
        for idx in range(max(0, n - 3), n - 1):
            if float(rvol.iloc[idx]) <= 0.72 and float(spread_r.iloc[idx]) <= 0.85:
                next_c = float(close.iloc[idx + 1])
                if next_c >= float(close.iloc[idx]) or float(clv.iloc[idx + 1]) >= 0.55:
                    return 16, 0, {
                        "signal": "NO_SUPPLY_TEST",
                        "label": "🤏 VSA No Supply",
                        "veto": False,
                        "score": 16,
                    }

    # 6. Constructive order flow
    avg_clv4 = float(clv.iloc[-4:].mean())
    r_green_vol = float(vol.iloc[-4:][close.iloc[-4:] >= opn.iloc[-4:]].sum())
    r_red_vol = float(vol.iloc[-4:][close.iloc[-4:] < opn.iloc[-4:]].sum())
    if avg_clv4 >= 0.56 and r_green_vol >= r_red_vol:
        return 12, 0, {
            "signal": "CONSTRUCTIVE",
            "label": "✅ VSA Firm",
            "veto": False,
            "score": 12,
        }

    return 6, 0, {
        "signal": "NEUTRAL",
        "label": "⚪ VSA Neutral",
        "veto": False,
        "score": 6,
    }


def _score_va_migration_pillar(
    price: float,
    curr_vp: Optional[Dict[str, float]],
    prev_vp: Optional[Dict[str, float]],
) -> Tuple[int, Dict[str, Any]]:
    if not curr_vp:
        return 6, {
            "migration": "UNKNOWN",
            "label": "📐 VA Pending",
            "curr_val": None,
            "curr_vah": None,
            "prev_val": prev_vp["val"] if prev_vp else None,
            "prev_vah": prev_vp["vah"] if prev_vp else None,
            "above_vah": False,
            "score": 6,
        }

    c_vah = curr_vp["vah"]
    c_val = curr_vp["val"]
    c_mid = curr_vp["mid"]
    c_poc = curr_vp["poc"]

    above_vah = price >= c_vah
    pts = 0
    mig = "NEUTRAL"
    lbl = "📐 VA Mixed"

    if prev_vp:
        p_vah = prev_vp["vah"]
        p_val = prev_vp["val"]
        p_mid = prev_vp["mid"]
        if c_vah > p_vah and c_val > p_val:
            pts = 20
            mig = "VA_HIGHER"
            lbl = "📐 VA Higher"
        elif (c_vah > p_vah or c_val > p_val) and c_mid > p_mid:
            pts = 14
            mig = "VA_OVERLAP_HIGHER"
            lbl = "📐 VA Overlap ↑"
        elif price >= p_mid and price >= c_poc:
            pts = 10
            mig = "VA_INSIDE_UPPER"
            lbl = "📐 VA Upper"
        elif c_vah < p_vah and c_val < p_val:
            pts = 0
            mig = "VA_LOWER"
            lbl = "⬇️ VA Lower"
        else:
            pts = 6
            mig = "VA_ROTATION"
            lbl = "📐 VA Balanced"

        if above_vah or (price >= p_vah and price >= c_poc):
            pts = min(25, pts + 5)
    else:
        if above_vah:
            pts = 15
            mig = "ABOVE_CURR_VAH"
            lbl = "📐 > Curr VAH"
        elif price >= c_poc:
            pts = 9
            mig = "ABOVE_CURR_POC"
            lbl = "📐 > Curr POC"
        else:
            pts = 3
            mig = "BELOW_CURR_POC"
            lbl = "⬇️ < Curr POC"

    return pts, {
        "migration": mig,
        "label": lbl,
        "curr_val": c_val,
        "curr_vah": c_vah,
        "prev_val": prev_vp["val"] if prev_vp else None,
        "prev_vah": prev_vp["vah"] if prev_vp else None,
        "above_vah": bool(above_vah),
        "score": pts,
    }


def _score_poc_vwap_pillar(
    price: float,
    curr_df: pd.DataFrame,
    curr_vp: Optional[Dict[str, float]],
    prev_vp: Optional[Dict[str, float]],
) -> Tuple[int, Dict[str, Any]]:
    curr_poc = curr_vp["poc"] if curr_vp else None
    prev_poc = prev_vp["poc"] if prev_vp else None

    pts = 0
    poc_shift_pct = 0.0
    if curr_poc and prev_poc and prev_poc > 0:
        poc_shift_pct = ((curr_poc - prev_poc) / prev_poc) * 100.0
        if poc_shift_pct >= 0.4:
            pts += 10
        elif poc_shift_pct > 0.0:
            pts += 6

    intraday_migrating_up = False
    early_poc = None
    recent_poc = None
    if curr_df is not None and len(curr_df) >= 6:
        mid_n = len(curr_df) // 2
        early_vp = _compute_volume_profile_5m(curr_df.iloc[:mid_n], bins=24, va_pct=0.70)
        recent_vp = _compute_volume_profile_5m(curr_df.iloc[mid_n:], bins=24, va_pct=0.70)
        if early_vp and recent_vp and early_vp["poc"] > 0:
            early_poc = early_vp["poc"]
            recent_poc = recent_vp["poc"]
            if recent_poc > early_poc * 1.0005:
                intraday_migrating_up = True
                pts += 8
            elif recent_poc >= early_poc * 0.999:
                pts += 3

    vwap_val = None
    if curr_df is not None and not curr_df.empty:
        tp = (
            pd.to_numeric(curr_df['High'], errors='coerce')
            + pd.to_numeric(curr_df['Low'], errors='coerce')
            + pd.to_numeric(curr_df['Close'], errors='coerce')
        ) / 3.0
        vols = pd.to_numeric(curr_df['Volume'], errors='coerce').fillna(0.0)
        v_sum = float(vols.sum())
        if v_sum > 0:
            vwap_val = round(float((tp * vols).sum() / v_sum), 2)

    above_poc = bool(curr_poc is not None and price >= curr_poc)
    above_vwap = bool(vwap_val is not None and price >= vwap_val)
    above_both = bool(above_poc and above_vwap)
    if above_both:
        pts += 7
    elif above_poc or above_vwap:
        pts += 3

    pts = min(25, pts)
    if intraday_migrating_up and poc_shift_pct > 0:
        lbl = f"🎯 POC ↑ +{poc_shift_pct:.1f}% (Intra ↑)"
    elif poc_shift_pct > 0:
        lbl = f"🎯 POC ↑ +{poc_shift_pct:.1f}%"
    elif intraday_migrating_up:
        lbl = "🎯 Intra POC ↑"
    elif above_both:
        lbl = "✅ > POC & VWAP"
    elif curr_poc is not None and price < curr_poc:
        lbl = "⬇️ < POC"
    else:
        lbl = "🎯 POC Flat"

    return pts, {
        "curr_poc": curr_poc,
        "prev_poc": prev_poc,
        "early_poc": early_poc,
        "recent_poc": recent_poc,
        "poc_shift_pct": round(poc_shift_pct, 2),
        "intraday_migrating_up": intraday_migrating_up,
        "vwap": vwap_val,
        "above_poc_vwap": above_both,
        "label": lbl,
        "score": pts,
    }


def _build_reasons(
    state: str,
    dist_pct: float,
    vol_m: Dict[str, Any],
    vsa_m: Dict[str, Any],
    va_m: Dict[str, Any],
    poc_m: Dict[str, Any],
) -> List[str]:
    reasons: List[str] = []
    if state == "BREAKING_NOW":
        reasons.append(f"Breaking +{dist_pct:.2f}% above pivot")
    elif state == "AT_PIVOT":
        reasons.append(f"Testing pivot ({dist_pct:+.2f}%)")
    else:
        reasons.append(f"Approaching pivot ({dist_pct:+.2f}%)")

    reasons.append(vol_m["label"])
    reasons.append(vsa_m["label"])
    if va_m["score"] >= 14:
        reasons.append(va_m["label"])
    elif poc_m["score"] >= 14:
        reasons.append(poc_m["label"])
    return reasons[:4]


def run_live_scan() -> None:
    if not os.path.exists(INTRADAY_PARQUET) or not os.path.exists(RS_JSON):
        return

    with open(RS_JSON, 'r', encoding='utf-8') as f:
        rs_data = json.load(f)

    candidates = rs_data.get('results', [])
    cand_map: Dict[str, Dict[str, Any]] = {}
    for c in candidates:
        sym = str(c.get('ticker') or '').upper().strip()
        if not sym:
            continue
        p_status = c.get('pattern_status')
        is_cnh = p_status == 'c_and_h'
        is_blue = bool(c.get('is_blue_dot'))
        rs_rating = _sf(c.get('rs_rating'), 0.0)
        stage_tag = str(c.get('stage_tag') or '')
        dollar_vol_m = _sf(c.get('dollar_vol_m'), 0.0)
        avg_vol_50d = _sf(c.get('avg_daily_vol_50d'), 0.0)

        eligible = is_cnh or (
            rs_rating >= 80.0 and (p_status == 'cup' or is_blue or stage_tag == 'Stage 2A Pivot')
        )
        if not eligible:
            continue
        if dollar_vol_m < 5.0:
            continue
        if avg_vol_50d < MIN_AVG_DAILY_VOL:
            continue

        pivot = None
        if is_cnh:
            pivot = (c.get('pattern_details') or {}).get('breakout_trigger') or c.get('buy_point')
        else:
            pivot = c.get('buy_point')
        pivot_f = _sf(pivot, 0.0)
        if pivot_f <= 0.0:
            continue

        cand_map[sym] = {
            "ticker": sym,
            "pivot": pivot_f,
            "is_cnh": is_cnh,
            "pattern_status": str(p_status or ''),
            "is_blue_dot": is_blue,
            "rs_rating": int(round(rs_rating)),
            "dollar_vol_m": round(dollar_vol_m, 1),
            "avg_vol_50d": avg_vol_50d,
        }

    if not cand_map:
        _write_alerts_atomic([])
        return

    query = f"SELECT * FROM read_parquet('{INTRADAY_PARQUET}')"
    df = duckdb.query(query).to_df()
    if df is None or df.empty:
        _write_alerts_atomic([])
        return

    df = df[df['Ticker'].isin(cand_map)].copy()
    if df.empty:
        _write_alerts_atomic([])
        return

    ts_utc = pd.to_datetime(df['Timestamp'], utc=True, errors='coerce')
    ts_et = ts_utc.dt.tz_convert(ET_TZ)
    cutoff_utc = pd.Timestamp(_session_cutoff_et()).tz_convert('UTC')
    active_td = market_hours.active_trade_date_et()
    valid_mask = ts_utc.notna() & ((ts_utc >= cutoff_utc) | (ts_et.dt.date == active_td))
    df = df[valid_mask]
    if df.empty:
        _write_alerts_atomic([])
        return

    near_candidates: List[Dict[str, Any]] = []
    for _, row in df.iterrows():
        sym = str(row['Ticker']).upper().strip()
        meta = cand_map.get(sym)
        if not meta:
            continue
        close_p = _sf(row['Close'], 0.0)
        if close_p <= 0.0:
            continue
        pivot_p = meta["pivot"]
        dist_pct = ((close_p - pivot_p) / pivot_p) * 100.0
        if -3.0 <= dist_pct <= 5.0:
            near_candidates.append({
                **meta,
                "price": close_p,
                "dist_pct": dist_pct,
                "volume_1m": int(_sf(row['Volume'], 0.0)),
                "time": str(row['Timestamp']),
            })

    total_near_pivot = len(near_candidates)
    if not near_candidates:
        _write_alerts_atomic([], {
            "total_near_pivot": 0,
            "flashing_count": 0,
            "approaching_count": 0,
            "breaking_count": 0,
            "filtered_low_conviction": 0,
            "vsa_vetoed": 0,
            "min_avg_daily_vol": MIN_AVG_DAILY_VOL,
        })
        return

    near_candidates.sort(
        key=lambda x: (0 if x["is_cnh"] else 1, abs(x["dist_pct"]), -x["rs_rating"])
    )
    shortlist = near_candidates[:MAX_DEEP_CANDIDATES]

    now_et = datetime.now(ET_TZ)
    bars_map = _fetch_batched_5m_bars([c["ticker"] for c in shortlist], now_et)

    alerts: List[Dict[str, Any]] = []
    filtered_low_conviction = 0
    vsa_vetoed = 0

    for item in shortlist:
        sym = item["ticker"]
        price = item["price"]
        dist_pct = item["dist_pct"]
        sub_df, curr_df, prev_df = bars_map.get(sym, (pd.DataFrame(), pd.DataFrame(), pd.DataFrame()))

        curr_vp = _compute_volume_profile_5m(curr_df, bins=36, va_pct=0.70)
        prev_vp = _compute_volume_profile_5m(prev_df, bins=36, va_pct=0.70)

        vol_pts, vol_m = _score_volume_pillar(curr_df, prev_df, item["avg_vol_50d"], now_et, item["volume_1m"])
        vsa_pts, vsa_pen, vsa_m = _score_vsa_pillar(sub_df, dist_pct)
        va_pts, va_m = _score_va_migration_pillar(price, curr_vp, prev_vp)
        poc_pts, poc_m = _score_poc_vwap_pillar(price, curr_df, curr_vp, prev_vp)

        leader_bonus = 3 if (item["is_blue_dot"] or item["rs_rating"] >= 90) else 0
        conviction = max(0, min(100, vol_pts + vsa_pts + va_pts + poc_pts + vsa_pen + leader_bonus))

        vsa_veto = bool(vsa_m["veto"])
        if vsa_veto:
            vsa_vetoed += 1
            continue

        if conviction < 48:
            filtered_low_conviction += 1
            continue

        bullish_pillars = sum([
            vol_pts >= 12,
            vsa_pts >= 12 and not vsa_veto,
            va_pts >= 14,
            poc_pts >= 14,
        ])

        if dist_pct >= 0.0:
            state = "BREAKING_NOW"
            alert_type = "🚀 Pivot Breakout" if not item["is_cnh"] else "🚀 Handle Breakout"
        elif dist_pct >= -0.5:
            state = "AT_PIVOT"
            alert_type = "🔥 At Pivot"
        else:
            state = "APPROACHING"
            alert_type = "⚡ Approaching Pivot"

        curr_poc = poc_m.get("curr_poc")
        if state == "BREAKING_NOW":
            is_flashing = conviction >= 65 and not vsa_veto and (curr_poc is None or price >= curr_poc)
        else:
            is_flashing = conviction >= 62 and not vsa_veto and bullish_pillars >= 2

        if conviction >= 82:
            grade = "A+"
        elif conviction >= 72:
            grade = "A"
        elif conviction >= 62:
            grade = "B+"
        else:
            grade = "B"

        alerts.append({
            "ticker": sym,
            "time": item["time"],
            "price": round(price, 2),
            "trigger_price": round(item["pivot"], 2),
            "pct_above": round(dist_pct, 2),
            "volume_1m": item["volume_1m"],
            "type": alert_type,
            "state": state,
            "is_flashing": bool(is_flashing),
            "conviction_score": int(conviction),
            "conviction_grade": grade,
            "bullish_pillars": int(bullish_pillars),
            "rs_rating": item["rs_rating"],
            "pattern_status": item["pattern_status"],
            "is_blue_dot": item["is_blue_dot"],
            "dollar_vol_m": item["dollar_vol_m"],
            "avg_daily_vol_50d": int(round(item["avg_vol_50d"])),
            "volume_metrics": vol_m,
            "vsa": vsa_m,
            "value_area": va_m,
            "poc": poc_m,
            "reasons": _build_reasons(state, dist_pct, vol_m, vsa_m, va_m, poc_m),
        })

    alerts.sort(key=lambda x: (1 if x["is_flashing"] else 0, x["conviction_score"], -abs(x["pct_above"])), reverse=True)

    summary = {
        "total_near_pivot": total_near_pivot,
        "evaluated_count": len(shortlist),
        "flashing_count": sum(1 for a in alerts if a["is_flashing"]),
        "approaching_count": sum(1 for a in alerts if a["state"] in ("APPROACHING", "AT_PIVOT")),
        "breaking_count": sum(1 for a in alerts if a["state"] == "BREAKING_NOW"),
        "filtered_low_conviction": filtered_low_conviction,
        "vsa_vetoed": vsa_vetoed,
        "min_avg_daily_vol": MIN_AVG_DAILY_VOL,
    }
    _write_alerts_atomic(alerts, summary)

    print(
        f"[{datetime.now().strftime('%H:%M:%S')}] ⚡ Pivot Radar: {len(alerts)} qualified "
        f"({summary['flashing_count']} flashing: {summary['approaching_count']} approaching, "
        f"{summary['breaking_count']} breaking | vetoed {vsa_vetoed} VSA traps, "
        f"filtered {filtered_low_conviction} low-conv)"
    )


if __name__ == "__main__":
    run_live_scan()
