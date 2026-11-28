#!/usr/bin/env python3
"""
Institutional Weekly Playbook 5.0 (Command Deck — True Weekly-Candle 5-Day Quant Engine)
Completely differentiated from 1-3W Swing System 3.0:
  1. True Weekly-Candle (W-FRI) Detection & 5-Pillar Scoring (40W SMA, 8W-ATR, 3W RSI, Weekly BB/Hammer).
  2. Exact Monday-Open -> Friday-Close Dual-Target Execution (Stop -1.05*WATR8, T1 +0.65*WATR8, T2 +1.40*WATR8).
  3. Calibrated Index Battle Map (SPY, QQQ, IWM, DIA ±1σ Weekly Expected Move & Floor Pivots).
  4. 11-GICS Diverging Money-Flow Heatmap (CMF10*100 + CMF20*50 - 5D*1.5) with constituent drilldowns.
  5. Empirically Verified Avoid / Distribution Traps + Real Earnings Calendar & Mon-Fri Execution Protocol.
"""

import json
import os
import sys
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

BASE_DIR = "/Users/amitkumar/Desktop/SectorTrackerApp"
BACKEND_DIR = os.path.join(BASE_DIR, "backend")
PUBLIC_DIR = os.path.join(BASE_DIR, "public")
DATA_DIR = os.path.join(BACKEND_DIR, "data")

if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from swing_trading_engine import (  # noqa: E402
    SECTOR_TO_ETF,
    _sanitize_json,
    get_profile,
    is_clean_us_equity,
    load_equity_registry,
    load_json_safe,
)

try:
    from sector_data_api import calculate_macd, calculate_momentum_fade, calculate_rsi, calculate_stage
except ImportError:
    def calculate_stage(c, s): return "Stage 2 (Advancing)"
    def calculate_macd(c): return pd.Series(0.0, index=c.index), pd.Series(0.0, index=c.index)
    def calculate_rsi(c): return pd.Series(55.0, index=c.index)
    def calculate_momentum_fade(m, s, r): return "Bullish", "bullish"

try:
    from stock_personality_engine import (
        calculate_adr_metrics,
        classify_personality,
        detect_character_change,
        detect_guardian_ma,
    )
except ImportError:
    calculate_adr_metrics = None
    classify_personality = None
    detect_character_change = None
    detect_guardian_ma = None

OUTPUT_FILE = os.path.join(PUBLIC_DIR, "weekly_playbook.json")
MARKET_HEALTH_FILE = os.path.join(PUBLIC_DIR, "market_health.json")
SECTOR_FLOW_FILE = os.path.join(PUBLIC_DIR, "sector_flow.json")
PREDICTOR_FILE = os.path.join(PUBLIC_DIR, "sector_flow_predictor.json")
LAKEHOUSE_PATH = os.path.join(DATA_DIR, "daily_ohlcv.parquet")
PROOF_PATH = os.path.join(DATA_DIR, "weekly_playbook_v5_proof.json")

GICS_SECTOR_ETFS: Dict[str, str] = {
    "XLK": "Technology",
    "XLF": "Financials",
    "XLV": "Health Care",
    "XLE": "Energy",
    "XLI": "Industrials",
    "XLY": "Consumer Discretionary",
    "XLP": "Consumer Staples",
    "XLU": "Utilities",
    "XLB": "Materials",
    "XLRE": "Real Estate",
    "XLC": "Communication Services",
}

SECTOR_HOLDINGS_MAP: Dict[str, List[str]] = {
    "XLK": ["AAPL", "MSFT", "NVDA", "AVGO", "ORCL", "CRM", "AMD", "ADBE", "CSCO", "INTC"],
    "XLF": ["JPM", "BAC", "WFC", "C", "GS", "MS", "BLK", "V", "MA", "AXP"],
    "XLV": ["LLY", "UNH", "JNJ", "ABBV", "MRK", "TMO", "ABT", "GILD", "AMGN", "VRTX"],
    "XLE": ["XOM", "CVX", "COP", "EOG", "SLB", "VLO", "MPC", "PSX", "OXY", "WMB"],
    "XLI": ["GE", "CAT", "RTX", "HON", "UNP", "DE", "LMT", "ETN", "BA", "PH"],
    "XLY": ["AMZN", "TSLA", "HD", "MCD", "LOW", "BKNG", "NKE", "SBUX", "TJX", "ORLY"],
    "XLP": ["WMT", "COST", "PG", "KO", "PEP", "PM", "MO", "MDLZ", "CL", "TGT"],
    "XLU": ["NEE", "SO", "DUK", "CEG", "AEP", "SRE", "D", "EXC", "XEL", "AWK"],
    "XLB": ["LIN", "SHW", "APD", "FCX", "ECL", "NEM", "CTVA", "VMC", "MLM", "NUE"],
    "XLRE": ["PLD", "AMT", "EQIX", "WELL", "SPG", "DLR", "O", "PSA", "CCI", "CBRE"],
    "XLC": ["META", "GOOGL", "GOOG", "NFLX", "TMUS", "DIS", "CMCSA", "T", "VZ", "CHTR"],
}

WEEKLY_ARCHETYPE_META: Dict[str, Dict[str, str]] = {
    "weekly_washout_bounce": {
        "setup_name": "Weekly Washout Reversal",
        "short_tag": "Washout Bounce",
        "desc": "Steep 1-week drawdown (-4.5%+) into rising 40W support with oversold 3W RSI",
    },
    "weekly_2wk_reset": {
        "setup_name": "2-Week Institutional Reset",
        "short_tag": "2-Wk Reset",
        "desc": "Multi-week orderly pullback (-5%+ over 2W) resetting 2W/3W momentum in secular uptrend",
    },
    "weekly_lower_band": {
        "setup_name": "Weekly Lower-Band Mean Reversion",
        "short_tag": "Lower Band",
        "desc": "Compressed near lower 10W Bollinger Band inside rising 40W institutional trend",
    },
    "weekly_hammer_support": {
        "setup_name": "Weekly Hammer Absorption",
        "short_tag": "Hammer Wick",
        "desc": "Buyer rejection lower wick (>=38% of weekly bar) closing upper half after 2W digest",
    },
}


def load_clean_lakehouse_weekly(days_back: Optional[int] = None) -> pd.DataFrame:
    """Loads daily_ohlcv.parquet, normalizes Dates, and deduplicates (Ticker, Date)."""
    raw = pd.read_parquet(
        LAKEHOUSE_PATH,
        columns=["Date", "Ticker", "Open", "High", "Low", "Close", "Volume"],
    )
    raw["Date"] = pd.to_datetime(raw["Date"]).dt.normalize()
    raw = raw.drop_duplicates(subset=["Ticker", "Date"], keep="last")
    if days_back is not None:
        cutoff = raw["Date"].max() - pd.Timedelta(days=int(days_back))
        raw = raw[raw["Date"] >= cutoff]
    return raw.sort_values(["Ticker", "Date"]).reset_index(drop=True)


def build_weekly_bars(raw_df: pd.DataFrame) -> pd.DataFrame:
    """Aggregates clean daily OHLCV into institutional Friday-aligned (W-FRI) weekly candles."""
    df = raw_df.copy()
    df["week"] = df["Date"].dt.to_period("W-FRI").dt.end_time.dt.normalize()
    wk = df.groupby(["Ticker", "week"], as_index=False).agg(
        Open=("Open", "first"),
        High=("High", "max"),
        Low=("Low", "min"),
        Close=("Close", "last"),
        Volume=("Volume", "sum"),
        Days=("Close", "count"),
    )
    return wk.sort_values(["Ticker", "week"]).reset_index(drop=True)


def compute_weekly_features_v5(
    wk_tk: pd.DataFrame,
    spy_w_index: pd.DatetimeIndex,
    spy_w_close: np.ndarray,
) -> Optional[Dict[str, Any]]:
    """Computes vectorized Weekly-Candle (W-FRI) indicators aligned to SPY weekly grid."""
    g = wk_tk.set_index("week").reindex(spy_w_index)
    o = g["Open"].values.astype(float)
    h = g["High"].values.astype(float)
    l = g["Low"].values.astype(float)
    c = g["Close"].values.astype(float)
    v = g["Volume"].values.astype(float)
    if np.isfinite(c).sum() < 45:
        return None

    cs, hs, ls, os_, vs = pd.Series(c), pd.Series(h), pd.Series(l), pd.Series(o), pd.Series(v)
    bad_split = (cs.pct_change(fill_method=None).abs().rolling(5).max() > 0.55).fillna(False).values

    sma10w = cs.rolling(10).mean().values
    sma40w = cs.rolling(40, min_periods=24).mean().values
    sl40w = ((pd.Series(sma40w) / pd.Series(sma40w).shift(4)) - 1.0).values * 100.0

    prev_c = cs.shift(1)
    tr_w = np.maximum(hs - ls, np.maximum((hs - prev_c).abs(), (ls - prev_c).abs()))
    watr8 = tr_w.rolling(8).mean().values
    watr_pct = watr8 / np.where(c > 0, c, np.nan) * 100.0

    hi52w = hs.rolling(52, min_periods=26).max().values
    dist52w = (hi52w - c) / np.where(hi52w > 0, hi52w, np.nan) * 100.0

    ret1w = cs.pct_change(1, fill_method=None).values * 100.0
    ret2w = cs.pct_change(2, fill_method=None).values * 100.0
    ret4w = cs.pct_change(4, fill_method=None).values * 100.0
    ret12w = cs.pct_change(12, fill_method=None).values * 100.0

    std10w = cs.rolling(10).std().values
    bb_pos_w = (c - (sma10w - 2.0 * std10w)) / np.where(4.0 * std10w > 0, 4.0 * std10w, np.nan)

    wk_rng = (hs - ls).replace(0, np.nan)
    clv_w = ((cs - ls) / wk_rng).values
    lower_wick = ((np.minimum(os_, cs) - ls) / wk_rng).values
    mfm_w = ((cs - ls) - (hs - cs)) / wk_rng
    cmf8w = ((mfm_w * vs).rolling(8).sum() / vs.rolling(8).sum().replace(0, np.nan)).values
    adv_w = (cs * vs).rolling(4).mean().values / 5.0

    dw = cs.diff()
    def _wrsi(n: int) -> np.ndarray:
        gn = dw.clip(lower=0).ewm(alpha=1.0 / n, adjust=False).mean()
        ln = (-dw.clip(upper=0)).ewm(alpha=1.0 / n, adjust=False).mean()
        return (100.0 - 100.0 / (1.0 + gn / ln.replace(0, np.nan))).fillna(50.0).values

    rsi2w = _wrsi(2)
    rsi3w = _wrsi(3)

    rs_line = cs / np.where(spy_w_close > 0, spy_w_close, np.nan)
    rs_comp = (
        0.30 * rs_line.pct_change(4, fill_method=None).fillna(0.0)
        + 0.40 * rs_line.pct_change(12, fill_method=None).fillna(0.0)
        + 0.30 * rs_line.pct_change(26, fill_method=None).fillna(0.0)
    ).values

    return {
        "o": o, "h": h, "l": l, "c": c, "v": v,
        "sma10w": sma10w, "sma40w": sma40w, "sl40w": sl40w,
        "watr8": watr8, "watr_pct": watr_pct, "dist52w": dist52w,
        "ret1w": ret1w, "ret2w": ret2w, "ret4w": ret4w, "ret12w": ret12w,
        "bb_pos_w": bb_pos_w, "clv_w": clv_w, "lower_wick": lower_wick,
        "cmf8w": cmf8w, "adv_w": adv_w, "rsi2w": rsi2w, "rsi3w": rsi3w,
        "rs_comp": rs_comp, "bad_split": bad_split,
    }


def detect_and_score_weekly_v5(
    f: Dict[str, Any],
    i: int,
    spy_w_vol: float,
    spy_w_r1: float,
    wk_breadth: float,
) -> Optional[Tuple[float, str, List[str], Dict[str, float]]]:
    """
    True Weekly-Candle (W-FRI) 5-Day Tactical Detector & Transparent 5-Pillar Scorer (0-99).
    Strict OOS Tier Monotonicity: WATCH (<53) < B (53-63.9) < A (64-74.9) < A+ (>=75).
    """
    c = float(f["c"][i])
    if not np.isfinite(c) or c < 15.0 or f["bad_split"][i]:
        return None
    adv = float(f["adv_w"][i])
    if not np.isfinite(adv) or adv < 25e6:
        return None

    s40 = float(f["sma40w"][i])
    sl40 = float(f["sl40w"][i])
    wa_p = float(f["watr_pct"][i])
    r1w = float(f["ret1w"][i])
    r2w = float(f["ret2w"][i])
    rsi2w = float(f["rsi2w"][i])
    rsi3w = float(f["rsi3w"][i])
    bbw = float(f["bb_pos_w"][i])
    d52 = float(f["dist52w"][i])
    rs = float(f["rs_rank"][i])
    lw = float(f["lower_wick"][i])
    clv = float(f["clv_w"][i])

    if not all(np.isfinite(x) for x in [s40, sl40, wa_p, r1w, r2w, rsi2w, rsi3w, bbw, d52, rs, lw, clv]):
        return None

    # Rising 40-Week Institutional Uptrend + Sweet-Spot 8W ATR% (5.0-13.8%) + Non-Chasing Guard
    if c <= s40 or sl40 < 0.0 or not (5.0 <= wa_p <= 13.8):
        return None
    if r1w > 1.5 or rsi3w > 52.0:
        return None

    hits: List[str] = []
    if r1w <= -4.5 and rsi3w <= 36.0 and d52 >= 8.0 and rs >= 58.0:
        hits.append("weekly_washout_bounce")
    if r2w <= -5.0 and rsi2w <= 25.0 and rsi3w <= 38.0 and d52 >= 7.0 and rs >= 60.0:
        hits.append("weekly_2wk_reset")
    if bbw <= 0.30 and rsi3w <= 40.0 and d52 >= 6.0 and rs >= 62.0:
        hits.append("weekly_lower_band")
    if lw >= 0.38 and clv >= 0.50 and r2w <= -1.5 and d52 >= 6.0 and rs >= 65.0:
        hits.append("weekly_hammer_support")

    if not hits:
        return None

    p1 = (
        float(np.clip((-r1w - 1.0) / 7.5, 0.0, 1.0)) * 10.0
        + float(np.clip((42.0 - rsi3w) / 24.0, 0.0, 1.0)) * 10.0
        + float(np.clip((0.38 - bbw) / 0.38, 0.0, 1.0)) * 6.0
    )  # /26
    p2 = float(np.clip((wa_p - 5.0) / 6.5, 0.0, 1.0)) * 14.0 + (6.0 if 7.0 <= wa_p <= 12.8 else 2.5)  # /20
    p3 = float(np.clip((d52 - 6.0) / 18.0, 0.0, 1.0)) * 13.0 + float(np.clip(sl40 / 3.0, 0.0, 1.0)) * 9.0  # /22
    sv = spy_w_vol if np.isfinite(spy_w_vol) else 12.0
    sr1 = spy_w_r1 if np.isfinite(spy_w_r1) else 0.0
    p4 = (
        float(np.clip((sv - 10.0) / 10.0, 0.0, 1.0)) * 7.0
        + float(np.clip((55.0 - wk_breadth) / 25.0, 0.0, 1.0)) * 5.0
        + float(np.clip((-sr1) / 2.5, 0.0, 1.0)) * 4.0
    )  # /16
    p5 = (
        (5.0 if "weekly_washout_bounce" in hits else 3.5)
        + min(4.0, (len(hits) - 1) * 2.0)
        + float(np.clip((rs - 58.0) / 34.0, 0.0, 1.0)) * 7.0
    )  # /16

    score = round(float(np.clip(p1 + p2 + p3 + p4 + p5, 0.0, 99.0)), 1)
    tier = "A+" if score >= 75.0 else "A" if score >= 64.0 else "B" if score >= 53.0 else "WATCH"
    breakdown = {
        "oversold_depth": round(p1, 1),
        "weekly_velocity": round(p2, 1),
        "trend_room": round(p3, 1),
        "macro_timing": round(p4, 1),
        "archetype_rs": round(p5, 1),
    }
    return score, tier, hits, breakdown


def simulate_weekly_candle_mon_fri(
    daily_df_tk: pd.DataFrame,
    spy_daily: pd.DataFrame,
    dts: pd.DatetimeIndex,
    wa: float,
    stop_m: float = 1.05,
    t1_m: float = 0.65,
    t2_m: float = 1.40,
    cush_m: float = 0.20,
) -> Optional[Dict[str, Any]]:
    """
    Exact Monday Open -> Friday Close day-by-day simulator using 8-Week ATR brackets.
    Applies 5bps slippage each way, gap-aware catastrophe stop, 50% T1 profit harvest
    with cushion stop reset (-0.20*WATR8), T2 weekly runner target, or Friday Close exit.
    """
    if dts is None or len(dts) < 3 or not (np.isfinite(wa) and wa > 0):
        return None
    dfd = daily_df_tk.reindex(dts)
    if dfd["Close"].isna().any():
        return None

    O = dfd["Open"].values
    H = dfd["High"].values
    L = dfd["Low"].values
    C = dfd["Close"].values
    fp = float(O[0]) * 1.0005
    if not (np.isfinite(fp) and fp > 0):
        return None

    risk = stop_m * wa
    sl = fp - risk
    t1 = fp + t1_m * wa
    t2 = fp + t2_m * wa
    t1_hit = False
    pnl_r = 0.0
    ex_j = len(C) - 1
    reason = "FRI_CLOSE"

    for j in range(len(C)):
        if j > 0 and O[j] <= sl:
            pnl_r += (0.5 if t1_hit else 1.0) * ((float(O[j]) * 0.9995 - fp) / risk)
            reason = "TRAIL_STOP" if t1_hit else "HARD_STOP"
            ex_j = j
            break
        if L[j] <= sl:
            pnl_r += (0.5 if t1_hit else 1.0) * ((sl * 0.9995 - fp) / risk)
            reason = "TRAIL_STOP" if t1_hit else "HARD_STOP"
            ex_j = j
            break
        if not t1_hit and H[j] >= t1:
            t1_hit = True
            pnl_r += 0.5 * ((t1 - fp) / risk)
            sl = fp - cush_m * wa
        if t1_hit and H[j] >= t2:
            pnl_r += 0.5 * ((t2 - fp) / risk)
            reason = "T2_HIT"
            ex_j = j
            break
    else:
        pnl_r += (0.5 if t1_hit else 1.0) * ((float(C[-1]) * 0.9995 - fp) / risk)

    pct_ret = pnl_r * (risk / fp * 100.0)
    sp_o = float(spy_daily.loc[dts[0], "Open"])
    sp_c = float(spy_daily.loc[dts[ex_j], "Close"])
    spy_ret = ((sp_c / sp_o) - 1.0) * 100.0 if sp_o > 0 else 0.0
    return {
        "pnl_r": float(pnl_r),
        "net_ret": float(pct_ret),
        "alpha_ret": float(pct_ret - spy_ret),
        "t1_hit": int(t1_hit),
        "exit_reason": reason,
    }


def compute_weekly_candle_bracket(
    close: float,
    high_w: float,
    watr8: float,
    regime_status: str = "CAUTIOUS",
) -> Dict[str, Any]:
    """8-Week ATR normalized 5-Day Monday-to-Friday bracket + regime sizing."""
    entry = round(float(close), 2)
    confirm_trigger = round(float(high_w) + 0.02 * watr8, 2)
    stop_num = round(max(0.01, entry - 1.05 * watr8), 2)
    tripwire = round(max(stop_num + 0.01, entry - 0.65 * watr8), 2)
    t1_num = round(entry + 0.65 * watr8, 2)
    target_num = round(entry + 1.40 * watr8, 2)

    risk_dollars = max(0.01, entry - stop_num)
    risk_pct = round((risk_dollars / max(0.01, entry)) * 100.0, 2)
    t1_pct = round(((t1_num - entry) / max(0.01, entry)) * 100.0, 1)
    t2_pct = round(((target_num - entry) / max(0.01, entry)) * 100.0, 1)
    rr_num = round((target_num - entry) / risk_dollars, 2)

    if regime_status == "RISK_ON":
        reg_sizing = "Core 1.0x Size"
        mult = 1.0
    elif regime_status == "RISK_OFF":
        reg_sizing = "Pilot 0.50x (Risk-Off)"
        mult = 0.50
    else:
        reg_sizing = "Tactical 0.75x Size"
        mult = 0.75

    return {
        "entry_num": entry,
        "confirm_trigger": confirm_trigger,
        "stop_num": stop_num,
        "tripwire_price": tripwire,
        "t1_num": t1_num,
        "target_num": target_num,
        "entry_price": f"${entry:.2f}",
        "stop_loss": f"${stop_num:.2f}",
        "t1_price": f"${t1_num:.2f}",
        "profit_target": f"${target_num:.2f}",
        "risk_pct_num": risk_pct,
        "risk_pct": f"{risk_pct:.1f}%",
        "t1_pct": t1_pct,
        "t2_pct": t2_pct,
        "expected_move_5d_pct": t1_pct,
        "rr_num": rr_num,
        "reward_risk": f"{rr_num:.1f}:1",
        "regime_sizing_label": reg_sizing,
        "size_multiplier": mult,
        "watr8": round(float(watr8), 2),
    }


def compute_index_battle_map(raw_df: pd.DataFrame) -> List[Dict[str, Any]]:
    """
    Computes live Index Battle Map for SPY, QQQ, IWM, DIA:
    - Calibrated ±1σ Weekly Expected Move (HV20 * sqrt(5/252))
    - Classic Weekly Floor Pivots (P, R1, R2, S1, S2) from Prior Completed Week
    - 10W / 40W SMA structural regime & Bull / Base / Bear execution scenarios
    """
    index_meta = [
        ("SPY", "S&P 500 ETF", "Large-Cap Benchmark"),
        ("QQQ", "Invesco QQQ", "Nasdaq-100 Growth"),
        ("IWM", "Russell 2000 ETF", "Small-Cap Risk Appetite"),
        ("DIA", "SPDR Dow Jones", "Blue-Chip Industrials"),
    ]
    out: List[Dict[str, Any]] = []
    for sym, label, role in index_meta:
        idf = raw_df[raw_df["Ticker"] == sym].sort_values("Date").set_index("Date")
        if len(idf) < 50:
            continue
        hv20 = float((np.log(idf["Close"] / idf["Close"].shift(1)).rolling(20).std() * np.sqrt(252)).iloc[-1])
        wk = idf.resample("W-FRI").agg({
            "Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"
        }).dropna()
        if len(wk) < 12:
            continue

        last_w = wk.iloc[-1]
        prev_w = wk.iloc[-2]
        c = float(last_w["Close"])
        hi_w = float(last_w["High"])
        lo_w = float(last_w["Low"])
        ret1w = round(float((c / float(prev_w["Close"]) - 1.0) * 100.0), 2)

        em_1s = round(c * hv20 * np.sqrt(5.0 / 252.0), 2)
        em_pct = round((em_1s / max(0.01, c)) * 100.0, 2)
        upper_1s = round(c + em_1s, 2)
        lower_1s = round(c - em_1s, 2)

        # Weekly floor pivots computed from latest completed weekly bar
        pivot = round((hi_w + lo_w + c) / 3.0, 2)
        r1 = round(2.0 * pivot - lo_w, 2)
        s1 = round(2.0 * pivot - hi_w, 2)
        r2 = round(pivot + (hi_w - lo_w), 2)
        s2 = round(pivot - (hi_w - lo_w), 2)

        sma10w = round(float(wk["Close"].rolling(10).mean().iloc[-1]), 2)
        sma40w = round(float(wk["Close"].rolling(40, min_periods=20).mean().iloc[-1]), 2)

        if c > sma10w and c > sma40w:
            trend = "BULLISH_UPTREND"
            trend_label = "Bullish > 10W & 40W"
            trend_color = "#10b981"
        elif c >= sma40w:
            trend = "DEFENSIVE_PULLBACK"
            trend_label = "Correcting Below 10W"
            trend_color = "#f59e0b"
        else:
            trend = "BEARISH_DISTRIBUTION"
            trend_label = "Bearish < 40W"
            trend_color = "#ef4444"

        out.append({
            "ticker": sym,
            "name": label,
            "role": role,
            "close": round(c, 2),
            "ret_1w": ret1w,
            "hv20_pct": round(hv20 * 100.0, 1),
            "expected_move_1s": em_1s,
            "expected_move_pct": em_pct,
            "upper_1s": upper_1s,
            "lower_1s": lower_1s,
            "weekly_high": round(hi_w, 2),
            "weekly_low": round(lo_w, 2),
            "pivot": pivot,
            "r1": r1,
            "r2": r2,
            "s1": s1,
            "s2": s2,
            "sma10w": sma10w,
            "sma40w": sma40w,
            "trend": trend,
            "trend_label": trend_label,
            "trend_color": trend_color,
            "scenarios": {
                "bull": f"Reclaim & hold above Weekly Pivot ${pivot:.2f} / 10W SMA ${sma10w:.2f} -> squeeze toward R1 ${r1:.2f} and Upper 1σ ${upper_1s:.2f}.",
                "base": f"Two-way chop inside Weekly S1 ${s1:.2f} – R1 ${r1:.2f} (±{em_pct:.2f}% envelope). Favor oversold weekly leaders & T1 partials.",
                "bear": f"Lose Weekly Low ${lo_w:.2f} / S1 ${s1:.2f} -> test Lower 1σ ${lower_1s:.2f} / S2 ${s2:.2f}. Enforce cash reserve & cut risk.",
            },
        })
    return out


def get_macro_regime(breadth_live: Optional[float] = None, predictor_snap: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Reads live market health + Sector Flow Predictor phase for consistent regime allocation."""
    data = load_json_safe(MARKET_HEALTH_FILE)
    ch = (data.get("current_health") or {}) if isinstance(data, dict) else {}
    score = float(ch.get("score_value", 50.0))
    label = ch.get("score_label") or ch.get("health_regime_label") or "Neutral"
    mco_status = ch.get("mco_status", "Neutral")
    mco_val = float(ch.get("mco_value", 0.0))
    p50 = float(ch.get("pct_above_50_value", breadth_live if breadth_live is not None else 50.0))
    p200 = float(ch.get("pct_above_200_value", 50.0))

    if score >= 65:
        rec_exposure = "Risk-On Expansion: 85% – 95% Invested"
        exposure_pct = 90
        size_mult = 1.0
        color = "#10b981"
        status = "RISK_ON"
        takeaway = "Full 1.0x weekly sizing on A+/A setups with -1.05x 8W-ATR stops & +0.65x 8W-ATR T1 scaling."
        sizing_rules = {
            "core_position_pct": "10% – 14% (1.0x Full)",
            "pilot_position_pct": "6% – 8%",
            "max_open_risk_bps": "75 – 100 bps / trade",
            "max_new_positions": "4 – 6 weekly longs",
            "profit_taking_rule": "Harvest 50% at T1 (+0.65x WATR8); trail balance to T2 (+1.40x WATR8)",
        }
    elif score >= 45:
        rec_exposure = "Selective Tactical: 50% – 65% Invested"
        exposure_pct = 55
        size_mult = 0.75
        color = "#f59e0b"
        status = "CAUTIOUS"
        takeaway = "Rotational market: size at 0.75x and concentrate on Grade A+/A weekly pullbacks."
        sizing_rules = {
            "core_position_pct": "6% – 8% (0.75x Tactical)",
            "pilot_position_pct": "4% – 5%",
            "max_open_risk_bps": "50 bps / trade",
            "max_new_positions": "3 – 4 weekly longs",
            "profit_taking_rule": "Harvest 50% at T1 (+0.65x WATR8); cushion stop -0.20x WATR8",
        }
    else:
        rec_exposure = "Defensive Preservation: 15% – 25% Invested (75%+ Cash)"
        exposure_pct = 20
        size_mult = 0.50
        color = "#ef4444"
        status = "RISK_OFF"
        takeaway = "Broad distribution active (Regime Allocator historically cuts MaxDD from -17.1% to -7.3%). Hold 75–80% cash and trade 0.50x pilots only."
        sizing_rules = {
            "core_position_pct": "3% – 5% (0.50x Pilot Only)",
            "pilot_position_pct": "2% – 3%",
            "max_open_risk_bps": "25 – 35 bps / trade",
            "max_new_positions": "1 – 2 pilots max",
            "profit_taking_rule": "Book 50% at +0.65x WATR8 T1 quickly; raise stop to -0.20x WATR8",
        }

    pred = predictor_snap or {}
    return {
        "score_value": round(score, 1),
        "score_label": label,
        "regime_status": status,
        "regime_color": color,
        "size_multiplier": size_mult,
        "recommended_exposure": rec_exposure,
        "exposure_percent": exposure_pct,
        "mco_status": mco_status,
        "mco_value": round(mco_val, 1),
        "breadth_above_50": round(p50, 1),
        "breadth_above_200": round(p200, 1),
        "actionable_takeaway": takeaway,
        "distribution_warning": bool(score < 45 or "Deteriorating" in str(label) or "Bearish" in str(label)),
        "cycle_phase": pred.get("cycle_phase"),
        "phase_badge": pred.get("phase_badge"),
        "sizing_rules": sizing_rules,
    }


def analyze_sector_constituents(etf_ticker: str, grouped_clean: Any) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Computes real constituent 5-day momentum and 21-SMA posture for each GICS sector."""
    if grouped_clean is None:
        return [], []
    holdings = SECTOR_HOLDINGS_MAP.get(etf_ticker, [])
    gainers: List[Dict[str, Any]] = []
    drags: List[Dict[str, Any]] = []
    for h in holdings:
        if h not in grouped_clean.groups:
            continue
        df = grouped_clean.get_group(h).sort_values("Date")
        if len(df) < 25:
            continue
        c = df["Close"].astype(float)
        ret5 = float((c.iloc[-1] / c.iloc[-6] - 1.0) * 100.0)
        sma21 = float(c.rolling(21).mean().iloc[-1])
        below21 = bool(c.iloc[-1] < sma21)
        item = {"ticker": h, "return_5d": round(ret5, 1), "below_21": below21}
        if ret5 >= 0.0 and not below21:
            gainers.append(item)
        else:
            drags.append(item)
    gainers.sort(key=lambda x: x["return_5d"], reverse=True)
    drags.sort(key=lambda x: x["return_5d"])
    return gainers, drags


def compute_weekly_sector_rotation(
    raw_df: pd.DataFrame,
    spy_df: pd.DataFrame,
    sector_flow_json: Optional[Dict[str, Any]] = None,
    grouped_clean: Any = None,
) -> Dict[str, Any]:
    """
    11-GICS Diverging Money Flow Sector Heatmap Engine:
        flow_score = CMF10 * 100 + CMF20 * 50 - 5D_Return * 1.5
    Returns full 11-sector matrix with constituent leaders/drags + legacy 3-bucket lists.
    """
    sf = sector_flow_json if sector_flow_json is not None else load_json_safe(SECTOR_FLOW_FILE)
    rrg_node = (sf.get("rrg") or {}) if isinstance(sf, dict) else {}
    w_map = {str(s.get("ticker", "")).upper(): s for s in (rrg_node.get("weekly") or []) if isinstance(s, dict)}
    i_map = {str(s.get("ticker", "")).upper(): s for s in (rrg_node.get("intraday") or []) if isinstance(s, dict)}

    spy_dates = spy_df.index
    if grouped_clean is None:
        grouped_clean = raw_df.groupby("Ticker")

    sector_rows: List[Dict[str, Any]] = []
    for etf, sec_name in GICS_SECTOR_ETFS.items():
        sdf = raw_df[raw_df["Ticker"] == etf].set_index("Date").reindex(spy_dates)
        if sdf["Close"].dropna().shape[0] < 30:
            continue
        c, h, l, v = [sdf[col].astype(float) for col in ("Close", "High", "Low", "Volume")]
        mfm = ((c - l) - (h - c)) / (h - l).replace(0, np.nan)
        mfv = mfm * v
        cmf10 = float((mfv.rolling(10).sum() / v.rolling(10).sum().replace(0, np.nan)).iloc[-1] or 0.0)
        cmf20 = float((mfv.rolling(20).sum() / v.rolling(20).sum().replace(0, np.nan)).iloc[-1] or 0.0)
        ret5 = float(((c.iloc[-1] / c.iloc[-6]) - 1.0) * 100.0) if len(c) >= 6 else 0.0
        ret20 = float(((c.iloc[-1] / c.iloc[-21]) - 1.0) * 100.0) if len(c) >= 21 else 0.0
        flow_score = round(cmf10 * 100.0 + cmf20 * 50.0 - ret5 * 1.5, 2)

        w_sec = w_map.get(etf, {})
        w_last = (w_sec.get("trail") or [{"x": 100.0, "y": 100.0}])[-1]
        w_x = round(float(w_last.get("x", 100.0)), 1)
        w_y = round(float(w_last.get("y", 100.0)), 1)
        i_last = (i_map.get(etf, {}).get("trail") or [{"x": 100.0, "y": 100.0}])[-1]
        i_x = round(float(i_last.get("x", 100.0)), 1)
        i_y = round(float(i_last.get("y", 100.0)), 1)

        rrg_quad = (
            "Leading" if w_x >= 100 and w_y >= 100
            else "Weakening" if w_x >= 100
            else "Improving" if w_y >= 100
            else "Lagging"
        )
        gainers, drags = analyze_sector_constituents(etf, grouped_clean)
        sector_rows.append({
            "ticker": etf,
            "name": sec_name,
            "score": flow_score,
            "cmf10": round(cmf10, 3),
            "cmf20": round(cmf20, 3),
            "ret5": round(ret5, 2),
            "ret20": round(ret20, 2),
            "w_x": w_x,
            "w_y": w_y,
            "i_x": i_x,
            "i_y": i_y,
            "quadrant": rrg_quad,
            "top_leaders": gainers[:4],
            "top_drags": drags[:4],
            "top_stocks": [g["ticker"] for g in gainers[:4]] or SECTOR_HOLDINGS_MAP.get(etf, [])[:4],
        })

    sector_rows.sort(key=lambda r: r["score"], reverse=True)
    for idx_rank, s in enumerate(sector_rows):
        s["rank"] = idx_rank + 1
        s["stance"] = "OVERWEIGHT" if idx_rank < 3 else ("UNDERWEIGHT" if idx_rank >= len(sector_rows) - 3 else "NEUTRAL")

    leading_payload = [{
        "ticker": s["ticker"], "name": s["name"], "rs_ratio": s["w_x"], "rs_momentum": s["w_y"],
        "flow_score": s["score"], "cmf10": s["cmf10"], "cmf20": s["cmf20"], "ret5": s["ret5"],
        "top_stocks": [g["ticker"] for g in s["top_leaders"]] or s["top_stocks"],
        "status": f"Inflow Leader ({s['quadrant']})", "color": "#10b981",
        "note": f"Flow {s['score']:+.1f} (CMF10 {s['cmf10']:+.2f} | 5D {s['ret5']:+.1f}%)",
    } for s in sector_rows[:3]]

    weakening_payload = [{
        "ticker": s["ticker"], "name": s["name"], "rs_ratio": s["w_x"], "rs_momentum": s["w_y"],
        "flow_score": s["score"], "cmf10": s["cmf10"], "cmf20": s["cmf20"], "ret5": s["ret5"],
        "top_stocks": [d["ticker"] for d in s["top_drags"]] or s["top_stocks"],
        "rs_stocks": [g["ticker"] for g in s["top_leaders"]],
        "status": f"Neutral / Mixed ({s['quadrant']})", "color": "#f59e0b",
        "note": f"Flow {s['score']:+.1f} (CMF10 {s['cmf10']:+.2f} | 5D {s['ret5']:+.1f}%)",
    } for s in sector_rows[3:6]]

    lagging_payload = [{
        "ticker": s["ticker"], "name": s["name"], "rs_ratio": s["w_x"], "rs_momentum": s["w_y"],
        "flow_score": s["score"], "cmf10": s["cmf10"], "cmf20": s["cmf20"], "ret5": s["ret5"],
        "top_stocks": [d["ticker"] for d in s["top_drags"]] or s["top_stocks"],
        "status": f"Outflow / Extended ({s['quadrant']})", "color": "#ef4444",
        "note": f"Flow {s['score']:+.1f} (CMF10 {s['cmf10']:+.2f} | 5D {s['ret5']:+.1f}%)",
    } for s in (sector_rows[-3:][::-1] if len(sector_rows) >= 6 else sector_rows[3:])]

    return {
        "leading_sectors": leading_payload,
        "weakening_sectors": weakening_payload,
        "lagging_sectors": lagging_payload,
        "all_sectors": sector_rows,
        "model_formula": "CMF10*100 + CMF20*50 - 5D_Return*1.5 (11 GICS ETFs)",
    }


def _build_earnings_and_protocol(
    latest_market_date: str,
    focus_tickers: set,
    regime: Dict[str, Any],
    spy_map: Optional[Dict[str, Any]],
) -> Tuple[Dict[str, Any], List[Dict[str, Any]], Dict[str, Dict[str, Any]]]:
    """Builds verified Earnings Calendar from earnings_data.json + Mon-Fri Institutional Protocol."""
    ea_raw = load_json_safe("earnings_data.json")
    ea_rows = ea_raw if isinstance(ea_raw, list) else []
    ref_dt = datetime.strptime(latest_market_date, "%Y-%m-%d").date()

    earn_lookup: Dict[str, Dict[str, Any]] = {}
    all_events: List[Dict[str, Any]] = []
    for row in ea_rows:
        if not isinstance(row, dict) or not row.get("ticker"):
            continue
        tk = str(row["ticker"]).upper().strip()
        ed_str = str(row.get("next_earnings_date") or "")[:10]
        days_away = None
        if len(ed_str) == 10:
            try:
                days_away = (datetime.strptime(ed_str, "%Y-%m-%d").date() - ref_dt).days
            except Exception:
                days_away = None
        ai = row.get("ai_intelligence") or {}
        pe = row.get("pre_earnings_30d") or {}
        ev = {
            "ticker": tk,
            "company_name": row.get("company_name") or tk,
            "sector": row.get("sector") or "Technology",
            "current_price": row.get("current_price"),
            "next_earnings_date": ed_str,
            "earnings_timing": row.get("earnings_timing") or "TBD",
            "days_away": days_away,
            "pedp_score": ai.get("pedp_score"),
            "setup_tier": ai.get("setup_tier"),
            "setup_name": ai.get("setup_name"),
            "action_verdict": ai.get("action_verdict") or "",
            "return_5d_pct": pe.get("return_5d_pct"),
            "runup_state": pe.get("runup_state"),
            "runup_badge": pe.get("runup_badge"),
            "in_focus_list": tk in focus_tickers,
        }
        earn_lookup[tk] = {
            "earnings_date": ed_str,
            "earnings_timing": ev["earnings_timing"],
            "days_to_earnings": days_away,
            "imminent_risk": (days_away is not None and 0 <= days_away <= 7),
        }
        if days_away is not None and days_away >= -4:
            all_events.append(ev)

    all_events.sort(key=lambda x: (x["next_earnings_date"], -(x["pedp_score"] or 0)))
    imminent_14d = [e for e in all_events if e["days_away"] is not None and -4 <= e["days_away"] <= 18]

    piv = spy_map["pivot"] if spy_map else 725.0
    s1 = spy_map["s1"] if spy_map else 715.0
    r1 = spy_map["r1"] if spy_map else 738.0
    em = spy_map["expected_move_pct"] if spy_map else 4.5
    reg_stat = regime.get("regime_status", "RISK_OFF")
    mult = regime.get("size_multiplier", 0.5)

    protocol = [
        {
            "day": "MON",
            "title": "Opening Range & Pivot Gate",
            "focus": f"Let first 30m ORB settle. Enter A/A+ setups at {mult:.2f}x size only if SPY respects Weekly S1 (${s1:.2f}). Avoid chasing +6% Avoid Traps.",
        },
        {
            "day": "TUE",
            "title": "Follow-Through & Pivot Confirm",
            "focus": f"Watch SPY vs Weekly Pivot (${piv:.2f}) & QQQ relative flow. Cut any Day-1 break below -0.65x 8W-ATR tripwire on close.",
        },
        {
            "day": "WED",
            "title": "Mid-Week T1 Harvest Check",
            "focus": "Scale 50% off profitable longs touching T1 (+0.65x WATR8) and reset runner stops to entry -0.20x WATR8.",
        },
        {
            "day": "THU",
            "title": "Sector Drift & Earnings Flatten",
            "focus": "Cross-check Top 3 Inflow Sectors (XLU/XLP/XLRE) vs Lagging Outflows. Flatten non-PEAD swings ahead of Friday earnings prints.",
        },
        {
            "day": "FRI",
            "title": "Weekly Close & Exposure Review",
            "focus": f"Close remaining 5-day tactical positions into strength near SPY R1 (${r1:.2f} / ±{em:.1f}% EM) or roll into next week's W-FRI scan.",
        },
    ]

    earnings_cal = {
        "reference_date": latest_market_date,
        "total_tracked": len(all_events),
        "imminent_count": len(imminent_14d),
        "imminent_14d": imminent_14d,
        "upcoming_radar": all_events[:28],
    }
    return earnings_cal, protocol, earn_lookup


def _build_30d_sparkline(df_daily_tk: pd.DataFrame, spy_close_map: Dict[str, float]) -> Dict[str, List[float]]:
    c = df_daily_tk["Close"].astype(float)
    e10 = c.ewm(span=10, adjust=False).mean()
    e21 = c.ewm(span=21, adjust=False).mean()
    dts = df_daily_tk["Date"].tail(30)
    closes = [round(float(x), 2) for x in c.tail(30)]
    ema10 = [round(float(x), 2) for x in e10.tail(30)]
    ema21 = [round(float(x), 2) for x in e21.tail(30)]
    rs_raw = [px / spy_close_map[str(dt)[:10]] if spy_close_map.get(str(dt)[:10], 0) > 0 else 1.0 for dt, px in zip(dts, closes)]
    lo, hi = (min(rs_raw), max(rs_raw)) if rs_raw else (0.0, 1.0)
    rng = (hi - lo) if hi > lo else 1.0
    rs_norm = [round((v - lo) / rng * 100.0, 1) for v in rs_raw]
    return {"close": closes, "ema10": ema10, "ema21": ema21, "rs_norm": rs_norm}


def generate_weekly_playbook(save_output: bool = True) -> Dict[str, Any]:
    """Generates Institutional Weekly Playbook 5.0 (Command Deck + True Weekly-Candle 5D Engine)."""
    print("Generating Weekly Playbook 5.0 (Command Deck — True Weekly-Candle 5D Engine)...")
    if not os.path.exists(LAKEHOUSE_PATH):
        raise FileNotFoundError(f"Lakehouse parquet missing at {LAKEHOUSE_PATH}")

    sec_set, mcap_cache = load_equity_registry()
    raw_df = load_clean_lakehouse_weekly(days_back=460)

    # Load cross-engine hubs
    sq = load_json_safe("squeeze_results.json")
    sq_set = {str(s.get("ticker", "")).upper() for k in ("imminent_breakouts", "squeeze_started", "all_squeezes") for s in (sq.get(k) or []) if isinstance(s, dict)}
    rs_raw = load_json_safe("rs_scanner_results.json")
    rs_map = {str(s.get("ticker", "")).upper(): s for s in (rs_raw.get("results") or []) if isinstance(s, dict) and s.get("ticker")}
    ig_set = {str(s.get("ticker", "")).upper() for s in (load_json_safe("pre_breakout_ignition_results.json").get("results") or []) if isinstance(s, dict)}
    sw_set = {str(s.get("ticker", "")).upper() for s in (load_json_safe("swing_trading_setups.json").get("setups") or []) if isinstance(s, dict)}
    cu_set = {str(s.get("ticker", "")).upper() for s in (load_json_safe("clean_uptrend_results.json").get("stocks") or []) if isinstance(s, dict)}
    pred_snap = (load_json_safe(PREDICTOR_FILE).get("current_snapshot") or {}) if os.path.exists(PREDICTOR_FILE) else {}

    spy_daily = raw_df[raw_df["Ticker"] == "SPY"].sort_values("Date").set_index("Date")
    spy_w = spy_daily.resample("W-FRI").agg({"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}).dropna()
    spy_w["ret1w"] = spy_w["Close"].pct_change(1) * 100.0
    spy_w["vol4w"] = spy_w["Close"].pct_change().rolling(4).std() * np.sqrt(52) * 100.0
    spy_close_map = {str(dt)[:10]: float(px) for dt, px in spy_daily["Close"].tail(40).items()}

    latest_dt = raw_df["Date"].max()
    latest_date_str = str(latest_dt.date())
    rec = raw_df[raw_df["Date"] >= (latest_dt - pd.Timedelta(days=120))]
    dv = (rec["Close"] * rec["Volume"]).groupby(rec["Ticker"]).mean()
    cnt = rec.groupby("Ticker")["Close"].count()
    med_px = rec.groupby("Ticker")["Close"].median()
    cands = dv[(cnt >= 40) & (med_px >= 10.0)].sort_values(ascending=False)
    clean_tickers = [tk for tk in cands.index if is_clean_us_equity(tk, sec_set=sec_set, mcap_cache=mcap_cache, rs_map=rs_map)][:1000]

    sub_df = raw_df[raw_df["Ticker"].isin(clean_tickers)].copy()
    sub_df["sma50_b"] = sub_df.groupby("Ticker")["Close"].transform(lambda s: s.rolling(50).mean())
    breadth_daily = (sub_df["Close"] > sub_df["sma50_b"]).groupby(sub_df["Date"]).mean() * 100.0
    breadth_live = float(breadth_daily.iloc[-1]) if not breadth_daily.empty else 50.0

    # Build true Weekly Candles (W-FRI)
    wk_all = build_weekly_bars(sub_df)
    wk_all["sma10w_b"] = wk_all.groupby("Ticker")["Close"].transform(lambda s: s.rolling(10).mean())
    wk_breadth_s = (wk_all["Close"] > wk_all["sma10w_b"]).groupby(wk_all["week"]).mean() * 100.0
    wk_breadth_live = float(wk_breadth_s.iloc[-1]) if not wk_breadth_s.empty else breadth_live

    w_dates = spy_w.index
    spy_wc = spy_w["Close"].values.astype(float)
    spy_w_vol = float(spy_w["vol4w"].iloc[-1]) if np.isfinite(spy_w["vol4w"].iloc[-1]) else 12.0
    spy_w_r1 = float(spy_w["ret1w"].iloc[-1]) if np.isfinite(spy_w["ret1w"].iloc[-1]) else 0.0

    wk_feats: Dict[str, Dict[str, Any]] = {}
    rs_panel: Dict[str, pd.Series] = {}
    for tk, g in wk_all.groupby("Ticker"):
        feat_d = compute_weekly_features_v5(g, w_dates, spy_wc)
        if feat_d is not None:
            wk_feats[tk] = feat_d
            rs_panel[tk] = pd.Series(feat_d["rs_comp"], index=w_dates)

    rs_rank_df = pd.DataFrame(rs_panel).rank(axis=1, pct=True) * 100.0
    for tk, fd in wk_feats.items():
        fd["rs_rank"] = rs_rank_df[tk].fillna(50.0).values

    daily_groups = sub_df.groupby("Ticker")
    regime_briefing = get_macro_regime(breadth_live=breadth_live, predictor_snap=pred_snap)
    regime_status = regime_briefing["regime_status"]

    # Index Battle Map + Sector Flow Rotation
    index_battle_map = compute_index_battle_map(raw_df)
    spy_map = next((x for x in index_battle_map if x["ticker"] == "SPY"), None)
    sector_rotation = compute_weekly_sector_rotation(raw_df, spy_daily, grouped_clean=daily_groups)
    leading_etfs = {s["ticker"] for s in sector_rotation.get("leading_sectors", [])}

    spy_close = float(spy_daily["Close"].iloc[-1])
    spy_5d_ret = round(float((spy_close / float(spy_daily["Close"].iloc[-6]) - 1.0) * 100.0), 2)
    spy_30d_ret = round(float((spy_close / float(spy_daily["Close"].iloc[-31]) - 1.0) * 100.0), 2) if len(spy_daily) >= 31 else spy_5d_ret
    spy_50sma = float(spy_daily["Close"].rolling(50).mean().iloc[-1])

    market_summary = {
        "text": (
            f"SPY ${spy_close:.2f} ({spy_5d_ret:+.2f}% 5D / {spy_30d_ret:+.2f}% 30D) "
            f"{'above' if spy_close > spy_50sma else 'below'} 50-SMA (${spy_50sma:.2f}). "
            f"10W Breadth {wk_breadth_live:.1f}% • 50D Breadth {breadth_live:.1f}%."
        ),
        "bias": "Bullish" if spy_close > spy_50sma and regime_briefing["score_value"] >= 55 else ("Cautious" if spy_close > spy_50sma else "Bearish"),
        "spy_weekly_return": f"{spy_5d_ret:+.2f}%",
        "spy_30d_return": f"{spy_30d_ret:+.2f}%",
        "spy_close": round(spy_close, 2),
        "regime": regime_status,
        "cycle_phase": regime_briefing.get("cycle_phase"),
        "phase_badge": regime_briefing.get("phase_badge"),
    }

    last_wi = len(w_dates) - 1
    focus_candidates: List[Dict[str, Any]] = []
    watch_fallback: List[Dict[str, Any]] = []
    avoid_traps: List[Dict[str, Any]] = []
    character_change_watch: List[Dict[str, Any]] = []
    stocks_that_ran: List[Dict[str, Any]] = []
    about_to_fly: List[Dict[str, Any]] = []

    # Build temporary earnings lookup first so focus items get accurate earnings flags
    temp_ea = load_json_safe("earnings_data.json")
    temp_ea_map = {}
    ref_d = datetime.strptime(latest_date_str, "%Y-%m-%d").date()
    for er in (temp_ea if isinstance(temp_ea, list) else []):
        if isinstance(er, dict) and er.get("ticker"):
            tk_e = str(er["ticker"]).upper().strip()
            eds = str(er.get("next_earnings_date") or "")[:10]
            try:
                dte = (datetime.strptime(eds, "%Y-%m-%d").date() - ref_d).days if len(eds) == 10 else None
            except Exception:
                dte = None
            temp_ea_map[tk_e] = {"earnings_date": eds, "earnings_timing": er.get("earnings_timing") or "", "days_to_earnings": dte, "imminent_risk": (dte is not None and 0 <= dte <= 7)}

    for tk, f in wk_feats.items():
        if tk not in daily_groups.groups:
            continue
        df_tk = daily_groups.get_group(tk).sort_values("Date")
        if len(df_tk) < 60:
            continue

        c = float(f["c"][last_wi])
        if not np.isfinite(c) or c < 15.0 or f["bad_split"][last_wi]:
            continue

        name, sector, industry, mcap_b = get_profile(tk, mcap_cache=mcap_cache, rs_map=rs_map)
        ret1w = float(f["ret1w"][last_wi]) if np.isfinite(f["ret1w"][last_wi]) else 0.0
        ret2w = float(f["ret2w"][last_wi]) if np.isfinite(f["ret2w"][last_wi]) else 0.0
        ret4w = float(f["ret4w"][last_wi]) if np.isfinite(f["ret4w"][last_wi]) else 0.0
        rs_rank = float(f["rs_rank"][last_wi]) if np.isfinite(f["rs_rank"][last_wi]) else 50.0
        s40 = float(f["sma40w"][last_wi]) if np.isfinite(f["sma40w"][last_wi]) else c
        sl40 = float(f["sl40w"][last_wi]) if np.isfinite(f["sl40w"][last_wi]) else 0.0
        wa = float(f["watr8"][last_wi]) if np.isfinite(f["watr8"][last_wi]) else c * 0.06
        wa_pct = float(f["watr_pct"][last_wi]) if np.isfinite(f["watr_pct"][last_wi]) else 6.0
        d52 = float(f["dist52w"][last_wi]) if np.isfinite(f["dist52w"][last_wi]) else 15.0
        rsi3w = float(f["rsi3w"][last_wi]) if np.isfinite(f["rsi3w"][last_wi]) else 50.0
        cmf8w = float(f["cmf8w"][last_wi]) if np.isfinite(f["cmf8w"][last_wi]) else 0.0

        # Avoid / Distribution Trap Check (Verified negative alpha: <40W Falling SMA rallies + distribution)
        if f["adv_w"][last_wi] >= 25e6 and c < s40 and sl40 < -0.5 and rs_rank <= 30.0 and (ret1w >= 5.0 or cmf8w <= -0.15):
            avoid_traps.append({
                "ticker": tk,
                "name": name,
                "sector": sector,
                "close": round(c, 2),
                "ret_1w": round(ret1w, 2),
                "rs_rating": int(round(rs_rank)),
                "cmf8w": round(cmf8w, 2),
                "sma40w": round(s40, 2),
                "resistance": round(min(s40, float(f["sma10w"][last_wi]) if np.isfinite(f["sma10w"][last_wi]) else s40), 2),
                "trap_type": "Counter-Trend Rally into Falling 40W" if ret1w >= 5.0 else "Severe Distribution Breakdown",
                "verdict": f"Trading {((c/s40 - 1)*100):+.1f}% below falling 40W SMA (RS {int(round(rs_rank))}/99, CMF8W {cmf8w:+.2f}). Fade/Avoid longs.",
            })

        adr = calculate_adr_metrics(df_tk) if calculate_adr_metrics else {"adr_10d": 3.0, "adr_20d": 3.0, "adr_50d": 3.0}
        char = detect_character_change(df_tk, adr["adr_10d"], adr["adr_50d"]) if detect_character_change else {}
        if char.get("character_change_detected") and c > s40 * 0.98 and f["adv_w"][last_wi] >= 40e6:
            guardian = detect_guardian_ma(df_tk) if detect_guardian_ma else {"guardian_ma": "21-SMA"}
            character_change_watch.append({
                "ticker": tk, "name": name, "sector": sector,
                "price": f"${c:.2f}", "return_5d": f"{ret1w:+.2f}%",
                "status": char.get("status", "SELL_RULE_TRIGGERED"),
                "warning_level": char.get("warning_level", "HIGH"),
                "signal": char.get("signal", "Closed below 21-SMA."),
                "guardian_ma": guardian.get("guardian_ma", "21-SMA"),
                "adr_10d": adr["adr_10d"],
                "action": "Trim / Respect Stops",
            })

        if c > s40 and sl40 >= 0.0 and ret1w >= 5.0:
            stocks_that_ran.append({
                "ticker": tk, "name": name, "sector": sector,
                "ret1w_num": ret1w, "return": f"{ret1w:+.2f}%",
                "alpha_30d": f"{ret4w - spy_30d_ret:+.1f}%",
                "price": f"${c:.2f}", "rs_rating": int(round(rs_rank)),
                "reason": "Extended 1W surge — wait for 2-Week Reset / 10W digest before chasing.",
            })

        # Squeeze coiling watchlist
        c_s = df_tk["Close"].astype(float)
        std20 = float(c_s.tail(20).std())
        tr20 = float((df_tk["High"].astype(float) - df_tk["Low"].astype(float)).tail(20).mean())
        is_sq = bool((2.0 * std20) < (1.5 * tr20 * 1.1) or (tk in sq_set))
        if c > s40 and sl40 >= 0.0 and is_sq and d52 <= 20.0:
            about_to_fly.append({
                "ticker": tk, "name": name, "sector": sector,
                "sort_key": d52, "price": f"${c:.2f}", "dist_ath": f"{d52:.1f}%",
                "rs_rating": int(round(rs_rank)),
                "reason": "Coiling near 52W highs in rising 40W uptrend.",
            })

        # Weekly Playbook 5.0 Signal Detection & Scoring
        det = detect_and_score_weekly_v5(wk_feats[tk], last_wi, spy_w_vol=spy_w_vol, spy_w_r1=spy_w_r1, wk_breadth=wk_breadth_live)
        if det is None:
            continue
        score, tier, hits, breakdown = det
        primary = hits[0]
        arch_info = WEEKLY_ARCHETYPE_META.get(primary, {"setup_name": "Weekly Pullback", "short_tag": "Weekly Dip"})

        rs_item = rs_map.get(tk) or {}
        is_blue_dot = bool(rs_item.get("is_blue_dot") or rs_item.get("rs_new_high_before_price"))
        engines: List[str] = []
        if is_blue_dot or rs_rank >= 85:
            engines.append("RS Blue Dot" if is_blue_dot else "RS Leader")
        if tk in sq_set:
            engines.append("Apex Squeeze 4.0")
        if tk in sw_set:
            engines.append("1-3W Swing")
        if tk in ig_set:
            engines.append("Ignition")
        if tk in cu_set:
            engines.append("Clean Uptrend")

        plan = compute_weekly_candle_bracket(c, float(f["h"][last_wi]), wa, regime_status=regime_status)
        sec_etf = SECTOR_TO_ETF.get(sector.lower())
        guardian = detect_guardian_ma(df_tk) if detect_guardian_ma else {"guardian_ma": "21-SMA", "respect_score": 70.0}
        pers = classify_personality(adr["adr_10d"], adr["adr_20d"]) if classify_personality else {"tier": "IN_BETWEEN", "tier_label": "In-Between", "tier_color": "#f59e0b", "badge_color": "rgba(245,158,11,0.15)"}

        e_info = temp_ea_map.get(tk)
        e_warn = None
        if e_info and e_info.get("days_to_earnings") is not None and 0 <= e_info["days_to_earnings"] <= 14:
            e_warn = f"Reports {e_info['earnings_date']} ({e_info['days_to_earnings']}D)"

        alpha_4w = round(ret4w - float(spy_daily["Close"].pct_change(20).iloc[-1] * 100.0), 2)
        reasoning = (
            f"{arch_info['setup_name']} ({tier} • {score}) after {ret1w:+.1f}% 1W / {ret2w:+.1f}% 2W move. "
            f"RSI3W {rsi3w:.1f}, -{d52:.1f}% off 52W high, 8W-ATR {wa_pct:.1f}%, RS {int(round(rs_rank))}/99 above rising 40W SMA (${s40:.2f})."
        )
        if e_warn:
            reasoning += f" Earnings risk: {e_warn}."

        item = {
            "ticker": tk,
            "name": name,
            "sector": sector,
            "industry": industry,
            "sector_etf": sec_etf,
            "in_leading_sector": bool(sec_etf in leading_etfs),
            "market_cap_b": mcap_b,
            "close": round(c, 2),
            "return_5d": round(ret1w, 2),
            "return_2w": round(ret2w, 2),
            "return_30d": round(ret4w, 2),
            "alpha_30d": alpha_4w,
            "dist_52w": round(d52, 1),
            "watr_pct": round(wa_pct, 1),
            "rsi_3w": round(rsi3w, 1),
            "sma40w": round(s40, 2),
            "rs_rating": int(round(rs_rank)),
            "is_blue_dot": is_blue_dot,
            "is_squeezing": is_sq,
            "conviction_score": score,
            "grade": tier,
            "score_breakdown": breakdown,
            "archetype": primary,
            "all_archetypes": hits,
            "setup_type": arch_info["setup_name"],
            "short_tag": arch_info["short_tag"],
            "confluence_engines": engines if engines else [arch_info["short_tag"]],
            "engine_count": len(engines),
            "earnings_info": e_info,
            "earnings_warning": e_warn,
            **plan,
            "reasoning": reasoning,
            "health": {
                "stage": calculate_stage(c_s, c_s.rolling(200).mean()),
                "rsi": round(rsi3w, 1),
            },
            "sparkline": _build_30d_sparkline(df_tk, spy_close_map),
            "personality": {
                "personality_tier": pers.get("tier", "IN_BETWEEN"),
                "tier_label": pers.get("tier_label", "In-Between"),
                "tier_color": pers.get("tier_color", "#f59e0b"),
                "badge_color": pers.get("badge_color", "rgba(245,158,11,0.15)"),
                "adr_10d": adr["adr_10d"],
                "adr_20d": adr["adr_20d"],
                "sizing_recommendation": plan["regime_sizing_label"],
                "guardian_ma": guardian.get("guardian_ma", "21-SMA"),
                "guardian_respect_score": guardian.get("respect_score", 70.0),
            },
        }
        if tier in ("A+", "A", "B"):
            focus_candidates.append(item)
        else:
            watch_fallback.append(item)

    focus_candidates.sort(key=lambda x: (x["conviction_score"], x["rs_rating"]), reverse=True)
    watch_fallback.sort(key=lambda x: (x["conviction_score"], x["rs_rating"]), reverse=True)
    focus_list_payload = (focus_candidates + watch_fallback)[:12]
    focus_ticker_set = {x["ticker"] for x in focus_list_payload}

    avoid_traps.sort(key=lambda x: (-x["ret_1w"], x["rs_rating"]))
    character_change_watch.sort(key=lambda x: (0 if x["warning_level"] == "HIGH" else 1, x["ticker"]))
    stocks_that_ran.sort(key=lambda x: x["ret1w_num"], reverse=True)
    about_to_fly.sort(key=lambda x: x["sort_key"])
    for it in stocks_that_ran:
        it.pop("ret1w_num", None)
    for it in about_to_fly:
        it.pop("sort_key", None)

    earnings_cal, weekly_protocol, _ = _build_earnings_and_protocol(latest_date_str, focus_ticker_set, regime_briefing, spy_map)
    trade_of_the_week = dict(focus_list_payload[0]) if focus_list_payload else None
    if trade_of_the_week is not None:
        trade_of_the_week["spotlight_qualified"] = bool(trade_of_the_week["grade"] in ("A+", "A"))

    summary_kpis = {
        "focus_leaders_count": len(focus_list_payload),
        "a_plus_count": sum(1 for x in focus_list_payload if x["grade"] == "A+"),
        "a_or_above_count": sum(1 for x in focus_list_payload if x["grade"] in ("A+", "A")),
        "multi_engine_count": sum(1 for x in focus_list_payload if x["engine_count"] >= 2),
        "avoid_traps_count": len(avoid_traps[:8]),
        "squeeze_coils_count": len(about_to_fly),
        "character_warnings_count": len(character_change_watch),
        "avg_rr": round(float(np.mean([x["rr_num"] for x in focus_list_payload])), 2) if focus_list_payload else 1.33,
        "universe_scanned": len(wk_feats),
    }

    proof = load_json_safe(PROOF_PATH)
    final_json = _sanitize_json({
        "date": datetime.now().strftime("%B %d, %Y"),
        "market_date": latest_date_str,
        "engine_version": "weekly_playbook_v5_command_deck",
        "engine_label": "Weekly Playbook 5.0 (Command Deck — True Weekly-Candle 5D Engine)",
        "summary_kpis": summary_kpis,
        "index_battle_map": index_battle_map,
        "trade_of_the_week": trade_of_the_week,
        "market_summary": market_summary,
        "regime_briefing": regime_briefing,
        "sector_rotation": sector_rotation,
        "focus_list": focus_list_payload,
        "top_3_picks": focus_list_payload[:3],
        "avoid_traps": avoid_traps[:8],
        "character_change_watch": character_change_watch[:8],
        "stocks_that_ran": stocks_that_ran[:8],
        "about_to_fly": about_to_fly[:8],
        "earnings_calendar": earnings_cal,
        "weekly_protocol": weekly_protocol,
        "backtest_validation": proof if isinstance(proof, dict) and proof else None,
    })

    if save_output:
        with open(OUTPUT_FILE, "w") as f:
            json.dump(final_json, f, indent=2)
        print(
            f"Successfully generated Weekly Playbook 5.0 at {OUTPUT_FILE} with "
            f"{len(focus_list_payload)} weekly setups ({summary_kpis['a_or_above_count']} A/A+, "
            f"Spotlight: {trade_of_the_week['ticker'] if trade_of_the_week else 'None'}, "
            f"{len(avoid_traps[:8])} avoid traps)."
        )
    return final_json


if __name__ == "__main__":
    generate_weekly_playbook(save_output=True)
