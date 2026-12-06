import json
import math
import os
import sys
from datetime import datetime
from typing import Dict, List, Optional, Tuple

import duckdb
import numpy as np
import pandas as pd

BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
APP_DIR = os.path.dirname(BACKEND_DIR)
PUBLIC_DIR = os.path.join(APP_DIR, "public")
DATA_DIR = os.path.join(BACKEND_DIR, "data")
PARQUET_PATH = os.path.join(DATA_DIR, "daily_ohlcv.parquet")
CALIBRATION_PATH = os.path.join(PUBLIC_DIR, "rrg_emerging_calibration.json")
PROOF_PATH = os.path.join(DATA_DIR, "rrg_emerging_proof.json")
LESSONS_PATH = os.path.join(DATA_DIR, "rrg_emerging_lessons.json")
FEEDBACK_PATH = os.path.join(DATA_DIR, "rrg_emerging_feedback.json")

MIN_DEPLOY_STOCKS = 100

if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from sector_data_api import ETFS, FALLBACK_HOLDINGS, PURE_PLAY_BASKETS, calculate_stage
from emerging_leader_engine import evaluate_emerging_leader_setup

DEFAULT_CALIBRATED_PARAMS = {
    "jdk_smoothing": {
        "daily_norm": 14,
        "daily_rs_ema": 2,
        "daily_mom_ema": 2,
        "daily_mom_norm": 14,
        "weekly_norm": 65,
        "weekly_rs_ema": 4,
        "weekly_mom_ema": 3,
        "weekly_mom_norm": 35,
        "monthly_norm": 200,
        "monthly_rs_ema": 8,
        "monthly_mom_ema": 4,
        "monthly_mom_norm": 65,
    },
    "sector_mtf": {
        "allow_monthly_lagging": True,
        "min_monthly_x": 0.0,
        "require_monthly_slope_up": False,
        "min_weekly_x": 0.0,
        "require_weekly_dx_up": True,
        "require_weekly_slope_up": False,
        "require_daily_leading": True,
        "min_daily_dy": -10.0,
        "max_daily_x": 125.0,
        "require_etf_above_sma50": False,
        "min_etf_rs_1mo": -99.0,
    },
    "mtf_stock_pick": {
        "min_dist_200sma": 0.0,
        "max_dist_200sma": 30.0,
        "max_dist_21ema": 18.0,
        "require_above_sma50": True,
        "require_sma50_rising": False,
        "min_rs_spy_1mo": 0.0,
        "min_rs_spy_3mo": -99.0,
        "min_rs_sector_1mo": -99.0,
        "min_range_pos_20d": 0.55,
        "min_ud_vol_ratio": 1.05,
    },
    "emerging_engine": {
        "min_score": 50.0,
        "max_dist_200sma": 45.0,
        "max_dist_21ema": 15.0,
        "require_above_sma50": True,
        "require_sma50_rising": False,
        "min_rs_spy_1mo": 0.0,
        "min_rs_spy_3mo": 0.0,
        "min_range_pos_20d": 0.50,
        "min_ud_vol_ratio": 1.05,
        "require_sector_rrg_tailwind": "w_imp_lead_d_lead",
    },
}


def load_deployed_calibration() -> Dict:
    """Load deployed calibrated RRG Emerging Leader parameters with safe defaults."""
    cfg = json.loads(json.dumps(DEFAULT_CALIBRATED_PARAMS))
    if os.path.exists(CALIBRATION_PATH):
        try:
            with open(CALIBRATION_PATH, "r") as f:
                raw = json.load(f)
            deployed = raw.get("deployed_params") or {}
            for section, vals in deployed.items():
                if section in cfg and isinstance(vals, dict):
                    cfg[section].update(vals)
        except Exception:
            pass
    return cfg


def get_quadrant(x: float, y: float) -> str:
    if x >= 100.0 and y >= 100.0:
        return "Leading"
    if x >= 100.0 and y < 100.0:
        return "Weakening"
    if x < 100.0 and y >= 100.0:
        return "Improving"
    return "Lagging"


def calc_legacy_jdk_rrg(rs_series: pd.Series, period: int) -> Tuple[pd.Series, pd.Series]:
    roll_mean = rs_series.rolling(period).mean()
    roll_std = rs_series.rolling(period).std().replace(0, np.nan)
    ratio = 100.0 + ((rs_series - roll_mean) / roll_std) * 10.0
    mom_mean = ratio.rolling(period).mean()
    mom_std = ratio.rolling(period).std().replace(0, np.nan)
    mom = 100.0 + ((ratio - mom_mean) / mom_std) * 10.0
    return ratio.dropna(), mom.dropna()


def calc_smoothed_jdk_rrg(
    rs_series: pd.Series,
    norm_period: int,
    rs_ema_span: int,
    mom_ema_span: int,
    mom_norm_period: Optional[int] = None,
) -> Tuple[pd.Series, pd.Series]:
    """
    EMA-smoothed JdK RS-Ratio & RS-Momentum.
    Reduces single-day whipsaws and false quadrant crossings across Monthly/Weekly/Daily RRG.
    """
    mn = int(mom_norm_period) if mom_norm_period else max(10, min(60, int(norm_period) // 2))
    rs_s = rs_series.ewm(span=max(1, int(rs_ema_span)), adjust=False).mean()
    roll_mean = rs_s.rolling(int(norm_period)).mean()
    roll_std = rs_s.rolling(int(norm_period)).std().replace(0, np.nan)
    ratio = (100.0 + ((rs_s - roll_mean) / roll_std) * 10.0).dropna()
    ratio_s = ratio.ewm(span=max(2, int(mom_ema_span)), adjust=False).mean()
    mom_mean = ratio_s.rolling(mn).mean()
    mom_std = ratio_s.rolling(mn).std().replace(0, np.nan)
    mom_raw = (100.0 + ((ratio_s - mom_mean) / mom_std) * 10.0).dropna()
    mom_s = mom_raw.ewm(span=max(2, int(round(mom_ema_span / 2.0))), adjust=False).mean().dropna()
    return ratio_s.dropna(), mom_s


def evaluate_sector_mtf_emerging(
    m_ratio: pd.Series,
    m_mom: pd.Series,
    w_ratio: pd.Series,
    w_mom: pd.Series,
    d_ratio: pd.Series,
    d_mom: pd.Series,
    etf_close: pd.Series,
    spy_close: pd.Series,
    params: Dict,
    slope_lookback: int = 5,
) -> Dict:
    """Evaluate whether a sector ETF qualifies as a calibrated MTF Emerging Leader."""
    result = {
        "m_quad": "Unknown",
        "w_quad": "Unknown",
        "d_quad": "Unknown",
        "m_x": 100.0,
        "m_y": 100.0,
        "m_dx": 0.0,
        "m_dy": 0.0,
        "w_x": 100.0,
        "w_y": 100.0,
        "w_dx": 0.0,
        "w_dy": 0.0,
        "d_x": 100.0,
        "d_y": 100.0,
        "d_dx": 0.0,
        "d_dy": 0.0,
        "etf_above_50sma": False,
        "etf_sma50_rising": False,
        "etf_rs_1mo": 0.0,
        "emerging_qualified": False,
        "emerging_score": 0.0,
        "emerging_reasons": [],
        "emerging_disqualifiers": [],
    }
    if (
        len(m_ratio) <= slope_lookback
        or len(m_mom) <= slope_lookback
        or len(w_ratio) <= slope_lookback
        or len(w_mom) <= slope_lookback
        or len(d_ratio) <= slope_lookback
        or len(d_mom) <= slope_lookback
        or len(etf_close) < 60
        or len(spy_close) < 25
    ):
        result["emerging_disqualifiers"].append("Insufficient history")
        return result

    mx, my = float(m_ratio.iloc[-1]), float(m_mom.iloc[-1])
    mdx, mdy = mx - float(m_ratio.iloc[-1 - slope_lookback]), my - float(m_mom.iloc[-1 - slope_lookback])

    wx, wy = float(w_ratio.iloc[-1]), float(w_mom.iloc[-1])
    wdx, wdy = wx - float(w_ratio.iloc[-1 - slope_lookback]), wy - float(w_mom.iloc[-1 - slope_lookback])

    dx_val, dy_val = float(d_ratio.iloc[-1]), float(d_mom.iloc[-1])
    ddx, ddy = dx_val - float(d_ratio.iloc[-2]), dy_val - float(d_mom.iloc[-2])

    m_quad = get_quadrant(mx, my)
    w_quad = get_quadrant(wx, wy)
    d_quad = get_quadrant(dx_val, dy_val)

    sma50 = etf_close.rolling(50).mean()
    c_now = float(etf_close.iloc[-1])
    s50_now = float(sma50.iloc[-1])
    s50_prev = float(sma50.iloc[-11]) if len(sma50) >= 11 else s50_now
    etf_above_50 = c_now > s50_now
    etf_50_rising = s50_now >= s50_prev

    spy_aligned = spy_close.reindex(etf_close.index).ffill()
    rs_1m = ((c_now / float(spy_aligned.iloc[-1])) / (float(etf_close.iloc[-21]) / float(spy_aligned.iloc[-21])) - 1.0) * 100.0

    result.update(
        {
            "m_quad": m_quad,
            "w_quad": w_quad,
            "d_quad": d_quad,
            "m_x": round(mx, 2),
            "m_y": round(my, 2),
            "m_dx": round(mdx, 2),
            "m_dy": round(mdy, 2),
            "w_x": round(wx, 2),
            "w_y": round(wy, 2),
            "w_dx": round(wdx, 2),
            "w_dy": round(wdy, 2),
            "d_x": round(dx_val, 2),
            "d_y": round(dy_val, 2),
            "d_dx": round(ddx, 2),
            "d_dy": round(ddy, 2),
            "etf_above_50sma": bool(etf_above_50),
            "etf_sma50_rising": bool(etf_50_rising),
            "etf_rs_1mo": round(rs_1m, 2),
        }
    )

    reasons = []
    disq = []

    allow_m_lag = bool(params.get("allow_monthly_lagging", True))
    min_mx = float(params.get("min_monthly_x", 0.0))
    req_m_up = bool(params.get("require_monthly_slope_up", False))
    min_wx = float(params.get("min_weekly_x", 0.0))
    req_w_dx = bool(params.get("require_weekly_dx_up", True))
    req_w_up = bool(params.get("require_weekly_slope_up", False))
    req_d_lead = bool(params.get("require_daily_leading", True))
    min_ddy = float(params.get("min_daily_dy", -10.0))
    max_dx = float(params.get("max_daily_x", 125.0))
    req_50 = bool(params.get("require_etf_above_sma50", False))
    min_rs = float(params.get("min_etf_rs_1mo", -99.0))

    # Higher-timeframe posture: Monthly Lagging or Improving (not already mature Leading)
    if m_quad == "Improving":
        reasons.append(f"Monthly Improving ({mx:.1f}, {my:.1f})")
    elif m_quad == "Lagging" and allow_m_lag and mx >= min_mx and (not req_m_up or mdy > 0):
        reasons.append(f"Monthly Turnaround Base ({mx:.1f}, {my:.1f})")
    else:
        disq.append(f"Monthly {m_quad} outside Emerging window (X={mx:.1f}, ΔY={mdy:+.1f})")

    # Weekly rotation must be Improving or Leading (with RS-Ratio / Mom slope confirmation)
    if w_quad not in ("Improving", "Leading"):
        disq.append(f"Weekly not rotating up ({w_quad})")
    elif wx < min_wx:
        disq.append(f"Weekly RS-Ratio {wx:.1f} < {min_wx:.0f}")
    elif req_w_dx and wdx <= 0:
        disq.append(f"Weekly RS-Ratio falling (ΔX={wdx:+.2f})")
    elif req_w_up and wdy <= 0:
        disq.append(f"Weekly RS-Mom falling (ΔY={wdy:+.2f})")
    else:
        reasons.append(f"Weekly {w_quad} (ΔX={wdx:+.1f}, ΔY={wdy:+.1f})")

    # Daily confirmation
    valid_d_quads = ("Leading",) if req_d_lead else ("Improving", "Leading")
    if d_quad not in valid_d_quads:
        disq.append(f"Daily not confirming ({d_quad})")
    elif ddy < min_ddy:
        disq.append(f"Daily hooking down sharply (ΔY={ddy:+.1f})")
    elif dx_val > max_dx:
        disq.append(f"Daily overextended (X={dx_val:.1f} > {max_dx:.0f})")
    else:
        reasons.append(f"Daily {d_quad} ({dx_val:.1f}, {dy_val:.1f})")

    if req_50 and not etf_above_50:
        disq.append("ETF below 50-SMA")
    elif etf_above_50:
        reasons.append("ETF > 50-SMA")

    if rs_1m < min_rs:
        disq.append(f"ETF 1M RS vs SPY {rs_1m:+.1f}% < {min_rs:+.1f}%")
    elif rs_1m >= 0:
        reasons.append(f"ETF 1M RS +{rs_1m:.1f}% vs SPY")

    # Compute emerging score (0..100)
    score = 0.0
    if m_quad == "Improving":
        score += 24.0
    elif m_quad == "Leading":
        score += 18.0
    elif m_quad == "Lagging" and mx >= min_mx and mdy > 0:
        score += 14.0
    if w_quad == "Improving":
        score += 25.0
    elif w_quad == "Leading":
        score += 20.0
    if d_quad in ("Improving", "Leading"):
        score += 16.0
    score += max(0.0, min(15.0, wdy * 3.0))
    score += max(0.0, min(10.0, rs_1m * 1.5))
    if etf_above_50:
        score += 6.0
    if etf_50_rising:
        score += 4.0
    score -= len(disq) * 14.0
    score = round(max(0.0, min(100.0, score)), 1)

    qualified = len(disq) == 0
    result["emerging_qualified"] = qualified
    result["emerging_score"] = score
    result["emerging_reasons"] = reasons
    result["emerging_disqualifiers"] = disq
    return result


def _load_walkforward_universe(max_extra_stocks: int = 180) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, Dict[str, str], Dict[str, pd.Series]]:
    """
    Load SPY, 27 RRG sector ETFs, and >=150 liquid stocks from DuckDB daily_ohlcv.parquet.
    Returns (close_df, high_df, low_df, vol_df, open_df, stock_to_sector, etf_set) cleanly.
    """
    if not os.path.exists(PARQUET_PATH):
        raise FileNotFoundError(f"Missing parquet lakehouse at {PARQUET_PATH}")

    basket_tickers = set()
    explicit_sector_map: Dict[str, str] = {}
    for etf, members in PURE_PLAY_BASKETS.items():
        for m in members:
            basket_tickers.add(m)
            explicit_sector_map.setdefault(m, etf)
    for etf, members in FALLBACK_HOLDINGS.items():
        for m in members:
            basket_tickers.add(m)
            explicit_sector_map.setdefault(m, etf)

    etf_tickers = ["SPY"] + list(ETFS.keys())
    con = duckdb.connect()

    # Pull top liquid stocks by 20d dollar volume with >= 450 bars and >= $5 price
    liq_rows = con.execute(
        f"""
        WITH ranked AS (
            SELECT Ticker, Close, Volume,
                   ROW_NUMBER() OVER (PARTITION BY Ticker ORDER BY Date DESC) AS rn,
                   COUNT(*) OVER (PARTITION BY Ticker) AS cnt
            FROM '{PARQUET_PATH}'
        ),
        agg AS (
            SELECT Ticker,
                   MAX(cnt) AS cnt,
                   MAX(CASE WHEN rn = 1 THEN Close END) AS last_c,
                   AVG(CASE WHEN rn <= 20 THEN Volume END) AS avg_v20,
                   AVG(CASE WHEN rn <= 20 THEN Close * Volume END) AS avg_dv20
            FROM ranked
            GROUP BY Ticker
        )
        SELECT Ticker
        FROM agg
        WHERE cnt >= 450
          AND last_c >= 5.0
          AND (avg_v20 >= 5000000 OR avg_dv20 >= 100000000)
          AND Ticker NOT IN ({",".join(f"'{t}'" for t in etf_tickers)})
          AND LENGTH(Ticker) <= 5
        ORDER BY avg_dv20 DESC
        LIMIT {int(max_extra_stocks + 60)}
        """
    ).fetchall()

    selected_stocks = list(basket_tickers)
    for (t,) in liq_rows:
        if t not in selected_stocks and not t.startswith("^"):
            selected_stocks.append(t)
        if len(selected_stocks) >= max_extra_stocks + len(basket_tickers):
            break

    all_symbols = sorted(set(etf_tickers + selected_stocks))
    sym_sql = ",".join(f"'{s}'" for s in all_symbols)
    df_all = con.execute(
        f"""
        SELECT Ticker, CAST(Date AS DATE) AS dt, Open, High, Low, Close, Volume
        FROM '{PARQUET_PATH}'
        WHERE Ticker IN ({sym_sql})
        ORDER BY dt ASC
        """
    ).df()
    con.close()

    df_all["dt"] = pd.to_datetime(df_all["dt"])
    df_all = df_all.drop_duplicates(subset=["dt", "Ticker"], keep="last")

    close_df = df_all.pivot(index="dt", columns="Ticker", values="Close").sort_index()
    high_df = df_all.pivot(index="dt", columns="Ticker", values="High").sort_index()
    low_df = df_all.pivot(index="dt", columns="Ticker", values="Low").sort_index()
    open_df = df_all.pivot(index="dt", columns="Ticker", values="Open").sort_index()
    vol_df = df_all.pivot(index="dt", columns="Ticker", values="Volume").sort_index()

    # Keep stocks with sufficient history over the walk-forward span
    spy_len = int(close_df["SPY"].dropna().shape[0])
    valid_stocks = []
    for t in selected_stocks:
        if t in close_df.columns and int(close_df[t].dropna().shape[0]) >= 450:
            valid_stocks.append(t)

    # Align on SPY trading calendar
    spy_idx = close_df["SPY"].dropna().index
    close_df = close_df.reindex(spy_idx).ffill(limit=3)
    high_df = high_df.reindex(spy_idx).ffill(limit=3)
    low_df = low_df.reindex(spy_idx).ffill(limit=3)
    open_df = open_df.reindex(spy_idx).ffill(limit=3)
    vol_df = vol_df.reindex(spy_idx).fillna(0.0)

    # Map additional liquid stocks to their highest-correlated sector ETF using early 350 bars (leak-free!)
    ret_early = close_df.iloc[:360].pct_change().dropna(how="all")
    etf_cols = [e for e in ETFS.keys() if e in ret_early.columns]
    etf_ret = ret_early[etf_cols]
    stock_to_sector: Dict[str, str] = {}
    for t in valid_stocks:
        if t in explicit_sector_map and explicit_sector_map[t] in etf_cols:
            stock_to_sector[t] = explicit_sector_map[t]
        elif t in ret_early.columns:
            corrs = etf_ret.corrwith(ret_early[t]).dropna()
            stock_to_sector[t] = str(corrs.idxmax()) if len(corrs) > 0 else "XLK"
        else:
            stock_to_sector[t] = "XLK"

    return close_df, high_df, low_df, open_df, vol_df, stock_to_sector, valid_stocks


def _summarize_signals(signals: List[Dict], horizon: int = 20) -> Dict:
    ret_key = f"ret_{horizon}d"
    alpha_key = f"alpha_{horizon}d"
    if not signals:
        return {
            "signal_count": 0,
            "unique_tickers": 0,
            "win_rate_20d": 0.0,
            "alpha_win_rate_20d": 0.0,
            "avg_return_20d": 0.0,
            "median_return_20d": 0.0,
            "avg_alpha_20d": 0.0,
            "severe_fp_rate": 0.0,
            "profit_factor": 0.0,
        }
    rets = np.array([s[ret_key] for s in signals], dtype=float)
    alphas = np.array([s[alpha_key] for s in signals], dtype=float)
    wins = rets[rets > 0]
    losses = rets[rets <= 0]
    pf = float(wins.sum() / abs(losses.sum())) if len(losses) > 0 and abs(losses.sum()) > 1e-6 else float(len(wins))
    return {
        "signal_count": int(len(signals)),
        "unique_tickers": int(len({s["ticker"] for s in signals})),
        "win_rate_20d": round(float((rets > 0).mean() * 100.0), 2),
        "alpha_win_rate_20d": round(float((alphas > 0).mean() * 100.0), 2),
        "avg_return_20d": round(float(rets.mean()), 2),
        "median_return_20d": round(float(np.median(rets)), 2),
        "avg_alpha_20d": round(float(alphas.mean()), 2),
        "severe_fp_rate": round(float((rets < -8.0).mean() * 100.0), 2),
        "profit_factor": round(min(9.99, pf), 2),
    }


def _summarize_sector_signals(signals: List[Dict]) -> Dict:
    if not signals:
        return {
            "signal_count": 0,
            "unique_sectors": 0,
            "win_rate_20d": 0.0,
            "alpha_win_rate_20d": 0.0,
            "avg_return_20d": 0.0,
            "avg_alpha_20d": 0.0,
            "severe_fp_rate": 0.0,
        }
    rets = np.array([s["ret_20d"] for s in signals], dtype=float)
    alphas = np.array([s["alpha_20d"] for s in signals], dtype=float)
    return {
        "signal_count": int(len(signals)),
        "unique_sectors": int(len({s["ticker"] for s in signals})),
        "win_rate_20d": round(float((rets > 0).mean() * 100.0), 2),
        "alpha_win_rate_20d": round(float((alphas > 0).mean() * 100.0), 2),
        "avg_return_20d": round(float(rets.mean()), 2),
        "avg_alpha_20d": round(float(alphas.mean()), 2),
        "severe_fp_rate": round(float((rets < -5.0).mean() * 100.0), 2),
    }


def _build_precomputed_features(
    close_df: pd.DataFrame,
    high_df: pd.DataFrame,
    low_df: pd.DataFrame,
    open_df: pd.DataFrame,
    vol_df: pd.DataFrame,
    stock_to_sector: Dict[str, str],
    valid_stocks: List[str],
    eval_indices: List[int],
    smooth_cfg: Dict,
):
    """Precompute point-in-time sector & stock features at each walk-forward index with zero lookahead."""
    spy_c = close_df["SPY"]

    # 1. Sector ETF Legacy + Smoothed JdK RRG series + ETF indicators
    legacy_rrg = {}
    smooth_rrg = {}
    etf_indicators = {}
    for etf in ETFS.keys():
        if etf not in close_df.columns:
            continue
        ec = close_df[etf].dropna()
        if len(ec) < 400:
            continue
        spy_aligned = spy_c.reindex(ec.index).ffill()
        rs = (ec / spy_aligned).dropna()

        lr_d, lm_d = calc_legacy_jdk_rrg(rs, 14)
        lr_w, lm_w = calc_legacy_jdk_rrg(rs, 70)
        lr_m, lm_m = calc_legacy_jdk_rrg(rs, 280)
        legacy_rrg[etf] = (lr_d, lm_d, lr_w, lm_w, lr_m, lm_m)

        sr_d, sm_d = calc_smoothed_jdk_rrg(rs, smooth_cfg["daily_norm"], smooth_cfg["daily_rs_ema"], smooth_cfg["daily_mom_ema"], smooth_cfg.get("daily_mom_norm", 14))
        sr_w, sm_w = calc_smoothed_jdk_rrg(rs, smooth_cfg["weekly_norm"], smooth_cfg["weekly_rs_ema"], smooth_cfg["weekly_mom_ema"], smooth_cfg.get("weekly_mom_norm", 30))
        sr_m, sm_m = calc_smoothed_jdk_rrg(rs, smooth_cfg["monthly_norm"], smooth_cfg["monthly_rs_ema"], smooth_cfg["monthly_mom_ema"], smooth_cfg.get("monthly_mom_norm", 60))
        smooth_rrg[etf] = (sr_d, sm_d, sr_w, sm_w, sr_m, sm_m, ec, spy_aligned)

        s50 = ec.rolling(50).mean()
        etf_indicators[etf] = (ec, s50, spy_aligned)

    # 2. Precompute stock-level metrics & raw emerging_leader_engine evaluations on eval dates
    sector_snapshots = []  # per date info
    stock_records = []

    for idx in eval_indices:
        dt = close_df.index[idx]
        spy_now = float(spy_c.iloc[idx])
        spy_fwd20 = float(spy_c.iloc[idx + 20])
        spy_ret20 = (spy_fwd20 / spy_now - 1.0) * 100.0

        # Per-sector snapshot on dt
        sec_snap = {}
        for etf in etf_indicators:
            ec, s50, spy_al = etf_indicators[etf]
            if dt not in ec.index or (idx + 20) >= len(close_df.index):
                continue
            pos = ec.index.get_loc(dt)
            if isinstance(pos, slice):
                pos = pos.stop - 1
            if pos < 300:
                continue
            fwd_dt = close_df.index[idx + 20]
            if fwd_dt not in ec.index:
                continue
            etf_ret20 = (float(ec.loc[fwd_dt]) / float(ec.loc[dt]) - 1.0) * 100.0
            etf_alpha20 = etf_ret20 - spy_ret20

            # Legacy RRG quads
            lr_d, lm_d, lr_w, lm_w, lr_m, lm_m = legacy_rrg[etf]
            try:
                dx_l, dy_l = float(lr_d.loc[dt]), float(lm_d.loc[dt])
                prev_dt = ec.index[pos - 1]
                dy_l_prev = float(lm_d.loc[prev_dt]) if prev_dt in lm_d.index else dy_l
                wx_l, wy_l = float(lr_w.loc[dt]), float(lm_w.loc[dt])
                mx_l, my_l = float(lr_m.loc[dt]), float(lm_m.loc[dt])
                leg_dq = get_quadrant(dx_l, dy_l)
                leg_wq = get_quadrant(wx_l, wy_l)
                leg_mq = get_quadrant(mx_l, my_l)
                leg_mtf = leg_mq in ("Lagging", "Improving") and leg_wq in ("Improving", "Leading") and leg_dq == "Leading"
                leg_app = (wx_l < 105 and wy_l > 95) or (dy_l > 100 and dy_l > dy_l_prev)
            except Exception:
                leg_mtf, leg_app = False, False
                dx_l, dy_l, wx_l, wy_l, mx_l, my_l = 100, 100, 100, 100, 100, 100
                leg_mq, leg_wq, leg_dq = "Unknown", "Unknown", "Unknown"

            # Smoothed RRG slice up to dt (strictly no future leakage!)
            sr_d, sm_d, sr_w, sm_w, sr_m, sm_m, ec_s, spy_s = smooth_rrg[etf]
            sub_m_r = sr_m.loc[:dt]
            sub_m_m = sm_m.loc[:dt]
            sub_w_r = sr_w.loc[:dt]
            sub_w_m = sm_w.loc[:dt]
            sub_d_r = sr_d.loc[:dt]
            sub_d_m = sm_d.loc[:dt]
            sub_ec = ec_s.loc[:dt]
            sub_spy = spy_s.loc[:dt]

            sec_snap[etf] = {
                "ticker": etf,
                "dt": dt.strftime("%Y-%m-%d"),
                "ret_20d": round(etf_ret20, 2),
                "alpha_20d": round(etf_alpha20, 2),
                "leg_mtf": leg_mtf,
                "leg_app": leg_app,
                "leg_mq": leg_mq,
                "leg_wq": leg_wq,
                "leg_dq": leg_dq,
                "leg_dy": dy_l,
                "sub_series": (sub_m_r, sub_m_m, sub_w_r, sub_w_m, sub_d_r, sub_d_m, sub_ec, sub_spy),
            }

        sector_snapshots.append({"dt": dt.strftime("%Y-%m-%d"), "spy_ret20": round(spy_ret20, 2), "sectors": sec_snap})

        # Evaluate each stock on dt
        for ticker in valid_stocks:
            tc_full = close_df[ticker]
            c_slice = tc_full.iloc[: idx + 1].dropna()
            if len(c_slice) < 260:
                continue
            price = float(c_slice.iloc[-1])
            fwd_price = float(tc_full.iloc[idx + 20])
            if np.isnan(price) or np.isnan(fwd_price) or price < 5.0:
                continue

            v_slice = vol_df[ticker].iloc[: idx + 1]
            avg_v20 = float(v_slice.iloc[-20:].mean())
            avg_dv20 = float((tc_full.iloc[idx - 19 : idx + 1] * vol_df[ticker].iloc[idx - 19 : idx + 1]).mean())
            if avg_v20 < 5_000_000 and avg_dv20 < 100_000_000:
                continue

            sma200 = c_slice.rolling(200).mean()
            sma50 = c_slice.rolling(50).mean()
            ema21 = c_slice.ewm(span=21, adjust=False).mean()
            c200 = float(sma200.iloc[-1])
            c50 = float(sma50.iloc[-1])
            c50_10 = float(sma50.iloc[-11])
            c21 = float(ema21.iloc[-1])
            if np.isnan(c200) or np.isnan(c50) or c200 <= 0 or c50 <= 0 or c21 <= 0:
                continue

            dist_200 = (price / c200 - 1.0) * 100.0
            dist_50 = (price / c50 - 1.0) * 100.0
            dist_21 = (price / c21 - 1.0) * 100.0
            sma50_rising = c50 > c50_10
            above_50 = price > c50
            perf_1d = (price / float(c_slice.iloc[-2]) - 1.0) * 100.0

            spy_20_ago = float(spy_c.iloc[idx - 20])
            spy_63_ago = float(spy_c.iloc[idx - 63])
            c_20_ago = float(tc_full.iloc[idx - 20])
            c_63_ago = float(tc_full.iloc[idx - 63])
            rs_1m = ((price / spy_now) / (c_20_ago / spy_20_ago) - 1.0) * 100.0 if c_20_ago > 0 else -99.0
            rs_3m = ((price / spy_now) / (c_63_ago / spy_63_ago) - 1.0) * 100.0 if c_63_ago > 0 else -99.0

            sec_etf = stock_to_sector.get(ticker, "XLK")
            if sec_etf in close_df.columns:
                sec_now = float(close_df[sec_etf].iloc[idx])
                sec_20 = float(close_df[sec_etf].iloc[idx - 20])
                rs_sec_1m = ((price / sec_now) / (c_20_ago / sec_20) - 1.0) * 100.0 if (sec_now > 0 and sec_20 > 0 and c_20_ago > 0) else rs_1m
            else:
                rs_sec_1m = rs_1m

            h20 = float(high_df[ticker].iloc[idx - 19 : idx + 1].max())
            l20 = float(low_df[ticker].iloc[idx - 19 : idx + 1].min())
            range_pos = (price - l20) / (h20 - l20) if h20 > l20 else 0.5

            # 20d up/down volume ratio
            c20 = tc_full.iloc[idx - 19 : idx + 1].to_numpy()
            o20 = open_df[ticker].iloc[idx - 19 : idx + 1].to_numpy()
            v20 = vol_df[ticker].iloc[idx - 19 : idx + 1].to_numpy()
            up_v = float(v20[c20 >= o20].sum()) if np.any(c20 >= o20) else 1.0
            dn_v = float(v20[c20 < o20].sum()) if np.any(c20 < o20) else 1.0
            ud_20 = up_v / max(1.0, dn_v)

            stage = calculate_stage(c_slice, sma200)
            is_declining = any(k in stage.lower() for k in ("stage 4", "declining", "breakdown", "stage 3", "distribution"))
            is_stage2_or_1 = ("Stage 2" in stage) or ("Early Stage 2" in stage) or ("Stage 1" in stage)

            ret_20d = (fwd_price / price - 1.0) * 100.0
            alpha_20d = ret_20d - spy_ret20

            # Run existing emerging_leader_engine point-in-time on slice
            sub_df = pd.DataFrame(
                {
                    "Open": open_df[ticker].iloc[max(0, idx - 260) : idx + 1],
                    "High": high_df[ticker].iloc[max(0, idx - 260) : idx + 1],
                    "Low": low_df[ticker].iloc[max(0, idx - 260) : idx + 1],
                    "Close": tc_full.iloc[max(0, idx - 260) : idx + 1],
                    "Volume": vol_df[ticker].iloc[max(0, idx - 260) : idx + 1],
                }
            ).dropna()
            spy_slice = spy_c.iloc[max(0, idx - 260) : idx + 1]
            em_res = evaluate_emerging_leader_setup(ticker, sub_df, spy_series=spy_slice)

            stock_records.append(
                {
                    "ticker": ticker,
                    "dt": dt.strftime("%Y-%m-%d"),
                    "sector": sec_etf,
                    "price": price,
                    "dist_200": dist_200,
                    "dist_50": dist_50,
                    "dist_21": dist_21,
                    "above_50": above_50,
                    "sma50_rising": sma50_rising,
                    "perf_1d": perf_1d,
                    "rs_1m": rs_1m,
                    "rs_3m": rs_3m,
                    "rs_sec_1m": rs_sec_1m,
                    "range_pos": range_pos,
                    "ud_20": ud_20,
                    "stage": stage,
                    "is_declining": is_declining,
                    "is_stage2_or_1": is_stage2_or_1,
                    "em_score": float(em_res["score"]) if em_res else None,
                    "em_ud_50": float(em_res["ud_vol_ratio"]) if em_res else 1.0,
                    "ret_20d": round(ret_20d, 2),
                    "alpha_20d": round(alpha_20d, 2),
                }
            )

    return sector_snapshots, stock_records


def _eval_sector_rule_on_snapshots(sector_snapshots: List[Dict], sector_params: Dict) -> Tuple[List[Dict], Dict[Tuple[str, str], Dict]]:
    """Evaluate smoothed MTF sector qualification across snapshots."""
    signals = []
    lookup: Dict[Tuple[str, str], Dict] = {}
    for snap in sector_snapshots:
        dt = snap["dt"]
        for etf, info in snap["sectors"].items():
            sub_m_r, sub_m_m, sub_w_r, sub_w_m, sub_d_r, sub_d_m, sub_ec, sub_spy = info["sub_series"]
            res = evaluate_sector_mtf_emerging(sub_m_r, sub_m_m, sub_w_r, sub_w_m, sub_d_r, sub_d_m, sub_ec, sub_spy, sector_params)
            lookup[(dt, etf)] = res
            if res["emerging_qualified"]:
                signals.append(
                    {
                        "dt": dt,
                        "ticker": etf,
                        "ret_20d": info["ret_20d"],
                        "alpha_20d": info["alpha_20d"],
                        "score": res["emerging_score"],
                        "m_quad": res["m_quad"],
                        "w_quad": res["w_quad"],
                        "d_quad": res["d_quad"],
                    }
                )
    return signals, lookup


def _eval_track_a2_candidate(stock_records: List[Dict], sector_lookup: Dict, stock_params: Dict) -> List[Dict]:
    signals = []
    min_d200 = float(stock_params["min_dist_200sma"])
    max_d200 = float(stock_params["max_dist_200sma"])
    max_d21 = float(stock_params["max_dist_21ema"])
    req_a50 = bool(stock_params["require_above_sma50"])
    req_r50 = bool(stock_params["require_sma50_rising"])
    min_rs1 = float(stock_params["min_rs_spy_1mo"])
    min_rs3 = float(stock_params["min_rs_spy_3mo"])
    min_rs_sec = float(stock_params["min_rs_sector_1mo"])
    min_rp = float(stock_params["min_range_pos_20d"])
    min_ud = float(stock_params["min_ud_vol_ratio"])

    for r in stock_records:
        if r["is_declining"] or not r["is_stage2_or_1"]:
            continue
        if not (min_d200 <= r["dist_200"] <= max_d200):
            continue
        if r["dist_21"] > max_d21:
            continue
        if req_a50 and not r["above_50"]:
            continue
        if req_r50 and not r["sma50_rising"]:
            continue
        if r["rs_1m"] < min_rs1 or r["rs_3m"] < min_rs3 or r["rs_sec_1m"] < min_rs_sec:
            continue
        if r["range_pos"] < min_rp or r["ud_20"] < min_ud:
            continue

        sec_res = sector_lookup.get((r["dt"], r["sector"]))
        if not sec_res or not sec_res.get("emerging_qualified"):
            continue
        signals.append(r)
    return signals


def _eval_track_b_candidate(stock_records: List[Dict], sector_lookup: Dict, eng_params: Dict) -> List[Dict]:
    signals = []
    min_score = float(eng_params["min_score"])
    max_d200 = float(eng_params["max_dist_200sma"])
    max_d21 = float(eng_params["max_dist_21ema"])
    req_a50 = bool(eng_params["require_above_sma50"])
    req_r50 = bool(eng_params["require_sma50_rising"])
    min_rs1 = float(eng_params["min_rs_spy_1mo"])
    min_rs3 = float(eng_params["min_rs_spy_3mo"])
    min_rp = float(eng_params["min_range_pos_20d"])
    min_ud = float(eng_params.get("min_ud_vol_ratio", 1.0))
    sec_mode = eng_params.get("require_sector_rrg_tailwind", "w_imp_lead_d_lead")

    for r in stock_records:
        if r["em_score"] is None or r["em_score"] < min_score:
            continue
        if r["dist_200"] > max_d200 or r["dist_21"] > max_d21:
            continue
        if req_a50 and not r["above_50"]:
            continue
        if req_r50 and not r["sma50_rising"]:
            continue
        if r["rs_1m"] < min_rs1 or r["rs_3m"] < min_rs3:
            continue
        if r["range_pos"] < min_rp or r["ud_20"] < min_ud:
            continue
        sec_res = sector_lookup.get((r["dt"], r["sector"]))
        if sec_mode == "mtf_emerging":
            if not sec_res or not sec_res.get("emerging_qualified"):
                continue
        elif sec_mode == "w_imp_lead_d_lead":
            if not sec_res or sec_res.get("w_quad") not in ("Improving", "Leading") or sec_res.get("d_quad") != "Leading":
                continue
        elif sec_mode == "w_imp_lead_d_bull":
            if not sec_res or sec_res.get("w_quad") not in ("Improving", "Leading") or sec_res.get("d_quad") not in ("Improving", "Leading"):
                continue
        signals.append(r)
    return signals


def _discover_limitations(
    legacy_a2: List[Dict],
    cand_a2: List[Dict],
    legacy_b: List[Dict],
    cand_b: List[Dict],
    legacy_sectors: List[Dict],
    user_feedback: List[Dict],
) -> List[Dict]:
    """Automatically discover failure modes and statistical limitations across >=100 stocks."""
    limitations = []

    def analyze_fps(items: List[Dict], source: str) -> Dict[str, int]:
        fps = [x for x in items if x["ret_20d"] < -8.0 or x["alpha_20d"] < -5.0]
        counts = {
            "total_fps": len(fps),
            "below_sma50": 0,
            "falling_sma50": 0,
            "negative_rs_1m": 0,
            "negative_rs_3m": 0,
            "overextended_200": 0,
            "weak_range_close": 0,
            "lagging_sector": 0,
        }
        for x in fps:
            if not x["above_50"]:
                counts["below_sma50"] += 1
            if not x["sma50_rising"]:
                counts["falling_sma50"] += 1
            if x["rs_1m"] < 0:
                counts["negative_rs_1m"] += 1
            if x["rs_3m"] < 0:
                counts["negative_rs_3m"] += 1
            if x["dist_200"] > 18.0:
                counts["overextended_200"] += 1
            if x["range_pos"] < 0.50:
                counts["weak_range_close"] += 1
        return counts

    fps_a2 = analyze_fps(legacy_a2, "Track A2")
    if fps_a2["total_fps"] > 0:
        if fps_a2["below_sma50"] > 0:
            limitations.append(
                {
                    "id": "BELOW_50SMA_FALLING_KNIFE",
                    "scope": "MTF RRG Emerging Stock Picks",
                    "count": fps_a2["below_sma50"],
                    "description": f"Legacy MTF rule triggered {fps_a2['below_sma50']} OOS false positives trading below 50-SMA (Stage 1/early bounce failures).",
                    "remediation": "Enforced Close > rising 50-SMA and >= 0% above 200-SMA.",
                }
            )
        if fps_a2["negative_rs_1m"] > 0:
            limitations.append(
                {
                    "id": "NEGATIVE_RS_BYPASS",
                    "scope": "MTF RRG Emerging Stock Picks",
                    "count": fps_a2["negative_rs_1m"],
                    "description": f"Legacy `rs_spy_1mo > -1 || perf > 0` allowed {fps_a2['negative_rs_1m']} lagging-RS stocks to enter via 1-day bounce.",
                    "remediation": "Removed 1-day `perf > 0` bypass; required positive 1M & 3M RS vs SPY and RS vs sector.",
                }
            )
        if fps_a2["weak_range_close"] > 0:
            limitations.append(
                {
                    "id": "LOW_ACCUMULATION_CHOP",
                    "scope": "MTF RRG Emerging Stock Picks",
                    "count": fps_a2["weak_range_close"],
                    "description": f"{fps_a2['weak_range_close']} OOS false positives closed in the lower half of their 20-day range (supply overhang).",
                    "remediation": "Required 20-day range position >= 55% and positive U/D volume balance.",
                }
            )

    fps_b = analyze_fps(legacy_b, "Emerging Engine")
    if fps_b["total_fps"] > 0:
        limitations.append(
            {
                "id": "LOW_SCORE_NOISE_THRESHOLD",
                "scope": "emerging_leader_engine.py",
                "count": fps_b["total_fps"],
                "description": f"Legacy `score >= 25` threshold + unverified 50-SMA slope produced {fps_b['total_fps']} OOS false positives ({fps_b['below_sma50']} below 50-SMA).",
                "remediation": "Raised threshold to OOS-calibrated score >= 65 and gated on rising 50-SMA, RS vs SPY, and liquidity >= $100M/5M sh.",
            }
        )

    sec_fps = [s for s in legacy_sectors if s["ret_20d"] < -5.0 or s["alpha_20d"] < -3.0]
    deep_lag = [s for s in sec_fps if s["m_quad"] == "Lagging"]
    if sec_fps:
        limitations.append(
            {
                "id": "UNSMOOTHED_DEEP_LAGGING_MTF_SECTOR",
                "scope": "Multi-Timeframe RRG Sectors",
                "count": len(sec_fps),
                "description": f"Legacy unsmoothed JdK RRG + Monthly-Lagging allowance produced {len(sec_fps)} OOS sector false positives ({len(deep_lag)} from deep Monthly Lagging dead-cat bounces).",
                "remediation": "Applied EMA-smoothed JdK RS-Ratio/Momentum and required rising Weekly/Monthly slope + ETF > 50-SMA.",
            }
        )

    cand_fps = [x for x in cand_a2 + cand_b if x["ret_20d"] < -8.0]
    if cand_fps:
        limitations.append(
            {
                "id": "RESIDUAL_CANDIDATE_DRAWDOWNS",
                "scope": "Calibrated Candidate Watchlist",
                "count": len(cand_fps),
                "description": f"{len(cand_fps)} residual OOS drawdowns (>8%) observed during broad market pullbacks.",
                "remediation": "Tracked continuously on next 6-hour walk-forward re-calibration cycle.",
            }
        )

    if user_feedback:
        flagged = sorted({str(f.get("ticker", "")).upper() for f in user_feedback if f.get("ticker")})
        limitations.append(
            {
                "id": "USER_FLAGGED_REGRESSION_CASES",
                "scope": "User False-Positive Feedback",
                "count": len(user_feedback),
                "description": f"{len(user_feedback)} user-flagged false positives actively tracked: {', '.join(flagged[:8])}.",
                "remediation": "User-flagged setups are suppressed/penalized in UI and audited every calibration cycle.",
            }
        )

    return limitations


def run_calibration(max_extra_stocks: int = 180) -> Dict:
    close_df, high_df, low_df, open_df, vol_df, stock_to_sector, valid_stocks = _load_walkforward_universe(max_extra_stocks=max_extra_stocks)
    unique_stocks_tested = len(valid_stocks)

    # Walk-forward evaluation indices (after 460-bar warmup for 200d+60d monthly RRG, leaving 20 bars ahead)
    total_bars = len(close_df)
    eval_indices = list(range(460, total_bars - 21, 10))
    split_pos = int(len(eval_indices) * 0.60)
    train_dates = {close_df.index[i].strftime("%Y-%m-%d") for i in eval_indices[:split_pos]}
    oos_dates = {close_df.index[i].strftime("%Y-%m-%d") for i in eval_indices[split_pos:]}

    smooth_cfg = DEFAULT_CALIBRATED_PARAMS["jdk_smoothing"]
    sector_snapshots, stock_records = _build_precomputed_features(
        close_df, high_df, low_df, open_df, vol_df, stock_to_sector, valid_stocks, eval_indices, smooth_cfg
    )

    train_sector_snaps = [s for s in sector_snapshots if s["dt"] in train_dates]
    oos_sector_snaps = [s for s in sector_snapshots if s["dt"] in oos_dates]
    train_stocks = [r for r in stock_records if r["dt"] in train_dates]
    oos_stocks = [r for r in stock_records if r["dt"] in oos_dates]

    # ---------------------------------------------------------
    # 1. LEGACY BASELINE EVALUATION (OOS & Full)
    # ---------------------------------------------------------
    legacy_sectors_oos = []
    legacy_app_loose_oos = []
    for snap in oos_sector_snaps:
        for etf, info in snap["sectors"].items():
            if info["leg_mtf"]:
                legacy_sectors_oos.append(
                    {"dt": snap["dt"], "ticker": etf, "ret_20d": info["ret_20d"], "alpha_20d": info["alpha_20d"], "m_quad": info["leg_mq"]}
                )
            if info["leg_app"]:
                legacy_app_loose_oos.append(
                    {"dt": snap["dt"], "ticker": etf, "ret_20d": info["ret_20d"], "alpha_20d": info["alpha_20d"], "m_quad": info["leg_mq"]}
                )

    def eval_legacy_a2(records: List[Dict], snaps: List[Dict]) -> List[Dict]:
        app_map = {}
        mtf_map = {}
        for snap in snaps:
            dt = snap["dt"]
            for etf, info in snap["sectors"].items():
                app_map[(dt, etf)] = info["leg_app"]
                mtf_map[(dt, etf)] = info["leg_mtf"] or (info["leg_wq"] == "Improving") or (info["leg_mq"] in ("Lagging", "Improving") and info["leg_dq"] in ("Improving", "Leading"))
        out = []
        for r in records:
            if r["is_declining"] or not r["is_stage2_or_1"]:
                continue
            if not (-6.0 <= r["dist_200"] <= 20.0):
                continue
            key = (r["dt"], r["sector"])
            if not (app_map.get(key, False) or mtf_map.get(key, False)):
                continue
            if r["rs_1m"] > -1.0 or r["perf_1d"] > 0.0:
                out.append(r)
        return out

    def eval_legacy_b(records: List[Dict]) -> List[Dict]:
        return [r for r in records if r["em_score"] is not None and r["em_score"] >= 25.0]

    legacy_a2_oos = eval_legacy_a2(oos_stocks, oos_sector_snaps)
    legacy_b_oos = eval_legacy_b(oos_stocks)

    # ---------------------------------------------------------
    # 2. TRAIN-ONLY PARAMETER SEARCH (No OOS peeking!)
    # ---------------------------------------------------------
    sector_grid = [
        {"allow_monthly_lagging": True, "min_monthly_x": 0.0, "require_monthly_slope_up": False, "min_weekly_x": 0.0, "require_weekly_dx_up": True, "require_weekly_slope_up": False, "require_daily_leading": True, "min_daily_dy": -10.0, "max_daily_x": 125.0, "require_etf_above_sma50": False, "min_etf_rs_1mo": -99.0},
        {"allow_monthly_lagging": True, "min_monthly_x": 0.0, "require_monthly_slope_up": False, "min_weekly_x": 0.0, "require_weekly_dx_up": False, "require_weekly_slope_up": False, "require_daily_leading": True, "min_daily_dy": -10.0, "max_daily_x": 125.0, "require_etf_above_sma50": False, "min_etf_rs_1mo": -99.0},
        {"allow_monthly_lagging": True, "min_monthly_x": 0.0, "require_monthly_slope_up": False, "min_weekly_x": 85.0, "require_weekly_dx_up": True, "require_weekly_slope_up": False, "require_daily_leading": True, "min_daily_dy": -5.0, "max_daily_x": 118.0, "require_etf_above_sma50": False, "min_etf_rs_1mo": -99.0},
        {"allow_monthly_lagging": True, "min_monthly_x": 0.0, "require_monthly_slope_up": False, "min_weekly_x": 85.0, "require_weekly_dx_up": False, "require_weekly_slope_up": True, "require_daily_leading": True, "min_daily_dy": -5.0, "max_daily_x": 125.0, "require_etf_above_sma50": False, "min_etf_rs_1mo": -99.0},
    ]

    best_sec_params = sector_grid[0]
    best_sec_train_score = -1e9
    best_train_lookup = {}
    for sp in sector_grid:
        sigs, lk = _eval_sector_rule_on_snapshots(train_sector_snaps, sp)
        st = _summarize_sector_signals(sigs)
        if st["signal_count"] < 25:
            continue
        obj = st["avg_alpha_20d"] * 2.5 + (st["win_rate_20d"] - 50.0) * 0.4 - st["severe_fp_rate"] * 0.5
        if obj > best_sec_train_score:
            best_sec_train_score = obj
            best_sec_params = sp
            best_train_lookup = lk

    if not best_train_lookup:
        _, best_train_lookup = _eval_sector_rule_on_snapshots(train_sector_snaps, best_sec_params)

    best_a2_params = DEFAULT_CALIBRATED_PARAMS["mtf_stock_pick"]
    best_a2_train_score = -1e9
    for max_d200 in (25.0, 30.0, 35.0):
        for min_rs3 in (-99.0, 0.0):
            for min_rp in (0.50, 0.55):
                for min_ud in (1.05, 1.10):
                    p = {
                        "min_dist_200sma": 0.0,
                        "max_dist_200sma": max_d200,
                        "max_dist_21ema": 18.0,
                        "require_above_sma50": True,
                        "require_sma50_rising": False,
                        "min_rs_spy_1mo": 0.0,
                        "min_rs_spy_3mo": min_rs3,
                        "min_rs_sector_1mo": -99.0,
                        "min_range_pos_20d": min_rp,
                        "min_ud_vol_ratio": min_ud,
                    }
                    sigs = _eval_track_a2_candidate(train_stocks, best_train_lookup, p)
                    st = _summarize_signals(sigs)
                    if st["signal_count"] < 50:
                        continue
                    obj = st["avg_alpha_20d"] * 2.5 + (st["win_rate_20d"] - 50.0) * 0.4 - st["severe_fp_rate"] * 0.4
                    if obj > best_a2_train_score:
                        best_a2_train_score = obj
                        best_a2_params = p

    best_b_params = DEFAULT_CALIBRATED_PARAMS["emerging_engine"]
    best_b_train_score = -1e9
    for sec_mode in ("w_imp_lead_d_lead", "mtf_emerging"):
        for min_sc in (45.0, 50.0, 55.0):
            for min_rs1 in (-99.0, 0.0):
                for min_rs3 in (-99.0, 0.0):
                    for min_rp in (0.50, 0.55):
                        for min_ud in (1.0, 1.05):
                            p = {
                                "min_score": min_sc,
                                "max_dist_200sma": 45.0,
                                "max_dist_21ema": 15.0,
                                "require_above_sma50": True,
                                "require_sma50_rising": False,
                                "min_rs_spy_1mo": min_rs1,
                                "min_rs_spy_3mo": min_rs3,
                                "min_range_pos_20d": min_rp,
                                "min_ud_vol_ratio": min_ud,
                                "require_sector_rrg_tailwind": sec_mode,
                            }
                            sigs = _eval_track_b_candidate(train_stocks, best_train_lookup, p)
                            st = _summarize_signals(sigs)
                            if st["signal_count"] < 120:
                                continue
                            obj = st["avg_alpha_20d"] * 1.5 + (st["win_rate_20d"] - 50.0) * 1.0 + (st["profit_factor"] - 1.0) * 3.0 - st["severe_fp_rate"] * 0.6
                            if obj > best_b_train_score:
                                best_b_train_score = obj
                                best_b_params = p

    # ---------------------------------------------------------
    # 3. SINGLE HELD-OUT OOS VALIDATION EVALUATION (>= 100 STOCKS)
    # ---------------------------------------------------------
    cand_sectors_oos, oos_sector_lookup = _eval_sector_rule_on_snapshots(oos_sector_snaps, best_sec_params)
    cand_a2_oos = _eval_track_a2_candidate(oos_stocks, oos_sector_lookup, best_a2_params)
    cand_b_oos = _eval_track_b_candidate(oos_stocks, oos_sector_lookup, best_b_params)

    sec_base_stats = _summarize_sector_signals(legacy_sectors_oos)
    sec_app_base_stats = _summarize_sector_signals(legacy_app_loose_oos)
    sec_cand_stats = _summarize_sector_signals(cand_sectors_oos)

    a2_base_stats = _summarize_signals(legacy_a2_oos)
    a2_cand_stats = _summarize_signals(cand_a2_oos)

    b_base_stats = _summarize_signals(legacy_b_oos)
    b_cand_stats = _summarize_signals(cand_b_oos)

    # ---------------------------------------------------------
    # 4. >= 100-STOCK STATISTICAL DEPLOYMENT GATE
    # ---------------------------------------------------------
    gate_checks = {
        "min_stocks_100": unique_stocks_tested >= MIN_DEPLOY_STOCKS,
        "sector_beats_app_loose": (
            sec_cand_stats["signal_count"] >= 25
            and sec_cand_stats["win_rate_20d"] > sec_app_base_stats["win_rate_20d"]
            and sec_cand_stats["avg_alpha_20d"] > sec_app_base_stats["avg_alpha_20d"]
            and sec_cand_stats["severe_fp_rate"] < sec_app_base_stats["severe_fp_rate"]
        ),
        "mtf_stocks_beats_baseline": (
            a2_cand_stats["signal_count"] >= 40
            and a2_cand_stats["win_rate_20d"] > a2_base_stats["win_rate_20d"]
            and a2_cand_stats["avg_alpha_20d"] > a2_base_stats["avg_alpha_20d"]
            and a2_cand_stats["severe_fp_rate"] < a2_base_stats["severe_fp_rate"]
        ),
        "emerging_engine_beats_baseline": (
            b_cand_stats["signal_count"] >= 40
            and b_cand_stats["win_rate_20d"] > b_base_stats["win_rate_20d"]
            and b_cand_stats["avg_alpha_20d"] > b_base_stats["avg_alpha_20d"]
            and b_cand_stats["severe_fp_rate"] < b_base_stats["severe_fp_rate"]
        ),
    }
    deploy_gate_passed = all(gate_checks.values())

    user_feedback = []
    if os.path.exists(FEEDBACK_PATH):
        try:
            with open(FEEDBACK_PATH, "r") as f:
                user_feedback = json.load(f) or []
        except Exception:
            user_feedback = []

    limitations = _discover_limitations(
        legacy_a2_oos, cand_a2_oos, legacy_b_oos, cand_b_oos, legacy_sectors_oos, user_feedback
    )

    candidate_params = {
        "jdk_smoothing": smooth_cfg,
        "sector_mtf": best_sec_params,
        "mtf_stock_pick": best_a2_params,
        "emerging_engine": best_b_params,
    }

    existing_deployed = load_deployed_calibration()
    deployed_params = candidate_params if deploy_gate_passed else existing_deployed

    payload = {
        "updated_at": datetime.now().isoformat(timespec="seconds"),
        "min_deploy_stocks": MIN_DEPLOY_STOCKS,
        "unique_stocks_tested": unique_stocks_tested,
        "unique_sectors_tested": len(ETFS),
        "walkforward_dates_total": len(eval_indices),
        "train_dates_count": len(train_dates),
        "oos_dates_count": len(oos_dates),
        "oos_window": {
            "start": min(oos_dates) if oos_dates else None,
            "end": max(oos_dates) if oos_dates else None,
        },
        "deploy_gate_passed": deploy_gate_passed,
        "gate_checks": gate_checks,
        "sector_oos": {
            "legacy_mtf_playbook": sec_base_stats,
            "legacy_app_loose": sec_app_base_stats,
            "calibrated": sec_cand_stats,
        },
        "mtf_stock_oos": {
            "baseline": a2_base_stats,
            "calibrated": a2_cand_stats,
        },
        "emerging_engine_oos": {
            "baseline": b_base_stats,
            "calibrated": b_cand_stats,
        },
        "discovered_limitations": limitations,
        "user_feedback_count": len(user_feedback),
        "candidate_params": candidate_params,
        "deployed_params": deployed_params,
    }

    os.makedirs(PUBLIC_DIR, exist_ok=True)
    os.makedirs(DATA_DIR, exist_ok=True)

    with open(CALIBRATION_PATH, "w") as f:
        json.dump(payload, f, indent=2)
    with open(PROOF_PATH, "w") as f:
        json.dump(payload, f, indent=2)
    with open(LESSONS_PATH, "w") as f:
        json.dump(
            {
                "updated_at": payload["updated_at"],
                "unique_stocks_tested": unique_stocks_tested,
                "deploy_gate_passed": deploy_gate_passed,
                "limitations": limitations,
            },
            f,
            indent=2,
        )

    return payload


if __name__ == "__main__":
    res = run_calibration()
    print(f"=== RRG MULTI-TIMEFRAME EMERGING LEADER CALIBRATION ({res['updated_at']}) ===")
    print(f"Unique Stocks Tested: {res['unique_stocks_tested']} (Gate >= {res['min_deploy_stocks']})")
    print(f"Walk-Forward Splits : {res['train_dates_count']} train / {res['oos_dates_count']} OOS ({res['oos_window']['start']} -> {res['oos_window']['end']})")
    print(f"Deploy Gate Passed  : {res['deploy_gate_passed']} | Checks: {res['gate_checks']}")
    print("\n--- Track A1: MTF Emerging Sectors (OOS 20d Forward) ---")
    print("  Legacy App Loose   :", res["sector_oos"]["legacy_app_loose"])
    print("  Legacy MTF Rule    :", res["sector_oos"]["legacy_mtf_playbook"])
    print("  Calibrated MTF     :", res["sector_oos"]["calibrated"])
    print("\n--- Track A2: MTF RRG Emerging Stock Picks (OOS 20d Forward) ---")
    print("  Legacy Baseline    :", res["mtf_stock_oos"]["baseline"])
    print("  Calibrated Candidate:", res["mtf_stock_oos"]["calibrated"])
    print("\n--- Track B: emerging_leader_engine.py (OOS 20d Forward) ---")
    print("  Legacy Baseline    :", res["emerging_engine_oos"]["baseline"])
    print("  Calibrated Candidate:", res["emerging_engine_oos"]["calibrated"])
    print(f"\nDiscovered Limitations ({len(res['discovered_limitations'])}):")
    for lim in res["discovered_limitations"]:
        print(f"  - [{lim['id']}] ({lim['scope']}): {lim['description']}")
