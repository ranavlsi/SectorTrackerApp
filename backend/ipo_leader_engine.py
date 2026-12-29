"""
4-Pillar Institutional IPO Leader Engine
========================================
Scans all true recent operating-equity IPOs (15 to 756 trading days old, ~3 weeks to 3 years)
in the DuckDB daily OHLCV Lakehouse. Strictly filters out ETFs/ETNs/warrants and enforces
$500M+ verified market cap, holding IPO Anchored VWAP, proximity to Post-IPO ATH, Relative
Strength leadership vs SPY, VCP/Base tightness, and institutional Up/Down Volume accumulation.
"""

import datetime
import json
import math
import os
import re
import time
from typing import Any, Dict, List, Optional, Tuple

import duckdb
import numpy as np
import pandas as pd

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PUBLIC_DIR = os.path.join(BASE_DIR, "..", "public")
LAKEHOUSE_PATH = os.path.join(BASE_DIR, "data", "daily_ohlcv.parquet")
OUTPUT_PATH = os.path.join(PUBLIC_DIR, "ipo_leaders.json")

try:
    from market_cap_utils import enforce_min_market_cap
except ImportError:
    from backend.market_cap_utils import enforce_min_market_cap

_TICKER_OK_RE = re.compile(r"^[A-Z]{1,5}$")


def _is_clean_ipo_ticker(sym: str) -> bool:
    s = str(sym or "").upper().strip()
    if not _TICKER_OK_RE.match(s):
        return False
    if len(s) == 5 and s[-1] in ("W", "U", "R"):
        return False
    return True


def _format_ipo_age(trading_days: int) -> str:
    if trading_days < 42:
        weeks = max(2, int(round(trading_days / 5.0)))
        return f"{weeks}w"
    if trading_days < 252:
        months = max(2, int(round(trading_days / 21.0)))
        return f"{months}m"
    years = round(trading_days / 252.0, 1)
    return f"{years:g}y"


def _evaluate_single_ipo(
    ticker: str,
    df: pd.DataFrame,
    spy_series: pd.Series,
) -> Optional[Dict[str, Any]]:
    """Compute 4-pillar IPO Leader indicators, gates, archetype, and score for one ticker."""
    if df is None or len(df) < 15:
        return None

    df = df.sort_values("Date").reset_index(drop=True)
    close_s = pd.to_numeric(df["Close"], errors="coerce")
    open_s = pd.to_numeric(df["Open"], errors="coerce")
    high_s = pd.to_numeric(df["High"], errors="coerce")
    low_s = pd.to_numeric(df["Low"], errors="coerce")
    vol_s = pd.to_numeric(df["Volume"], errors="coerce").fillna(0.0)

    valid_mask = close_s.notna() & high_s.notna() & low_s.notna() & open_s.notna() & (close_s > 0)
    df = df.loc[valid_mask].reset_index(drop=True)
    n = len(df)
    if n < 15:
        return None

    c = df["Close"].to_numpy(dtype=np.float64)
    o = df["Open"].to_numpy(dtype=np.float64)
    h = df["High"].to_numpy(dtype=np.float64)
    l = df["Low"].to_numpy(dtype=np.float64)
    v = np.maximum(0.0, df["Volume"].to_numpy(dtype=np.float64))

    last_c = float(c[-1])
    if last_c < 8.0:
        return None

    win20 = min(20, n)
    avg_vol_20 = float(np.mean(v[-win20:]))
    dollar_vol_20 = avg_vol_20 * last_c
    if avg_vol_20 < 250_000.0 or dollar_vol_20 < 8_000_000.0:
        return None

    ipo_dt = pd.Timestamp(df["Date"].iloc[0]).strftime("%Y-%m-%d")
    ipo_open = float(o[0]) if o[0] > 0 else float(c[0])
    ipo_ath = float(np.max(h))
    if ipo_ath <= 0:
        return None
    pct_from_ipo_ath = ((last_c - ipo_ath) / ipo_ath) * 100.0
    since_ipo_pct = ((last_c - ipo_open) / max(ipo_open, 1e-6)) * 100.0

    # Anchored VWAP from IPO Day 1
    typical = (h + l + c) / 3.0
    cum_vol = float(np.sum(v))
    if cum_vol <= 0:
        return None
    ipo_avwap = float(np.sum(typical * v) / cum_vol)
    if ipo_avwap <= 0:
        return None
    vs_ipo_avwap_pct = ((last_c - ipo_avwap) / ipo_avwap) * 100.0

    # Moving averages
    s_close = pd.Series(c)
    ema10 = float(s_close.ewm(span=10, adjust=False).mean().iloc[-1])
    ema21 = float(s_close.ewm(span=21, adjust=False).mean().iloc[-1])
    sma50 = float(s_close.rolling(50).mean().iloc[-1]) if n >= 50 else ema21

    # Hard Leadership Gates
    if pct_from_ipo_ath < -28.0:
        return None
    if last_c < ipo_avwap * 0.98:
        return None
    if last_c < ema21 * 0.99:
        return None
    if n >= 50 and (last_c < sma50 * 0.98 or ema21 < sma50 * 0.97):
        return None

    # Relative Strength vs SPY
    dates_idx = pd.to_datetime(df["Date"]).dt.tz_localize(None)
    spy_aligned = spy_series.reindex(dates_idx).ffill().bfill()
    rs_vs_spy_pct = 0.0
    is_rs_new_high = False
    if not spy_aligned.empty and spy_aligned.notna().all() and float(spy_aligned.iloc[-1]) > 0:
        spy_arr = spy_aligned.to_numpy(dtype=np.float64)
        lb = min(63, n - 1)
        stock_ret = (c[-1] / max(c[-1 - lb], 1e-6)) - 1.0
        spy_ret = (spy_arr[-1] / max(spy_arr[-1 - lb], 1e-6)) - 1.0
        rs_vs_spy_pct = (stock_ret - spy_ret) * 100.0
        rs_line = c / np.maximum(spy_arr, 1e-6)
        is_rs_new_high = bool(rs_line[-1] >= float(np.max(rs_line)) * 0.985)

    if rs_vs_spy_pct < -2.0:
        return None

    # Base Tightness / VCP & VDU
    w10 = min(10, n)
    w20 = min(20, n)
    range_10d_pct = ((float(np.max(h[-w10:])) - float(np.min(l[-w10:]))) / last_c) * 100.0
    range_20d_pct = ((float(np.max(h[-w20:])) - float(np.min(l[-w20:]))) / last_c) * 100.0
    vcp_ratio = range_10d_pct / max(range_20d_pct, 0.5)
    vol_5d_avg = float(np.mean(v[-min(5, n):]))
    vdu_ratio = vol_5d_avg / max(avg_vol_20, 1.0)
    rvol_20 = float(v[-1] / max(avg_vol_20, 1.0))

    # Institutional Accumulation: 20D Up/Down Volume Ratio + Pocket Pivot
    up_vol_20 = 0.0
    dn_vol_20 = 0.0
    start_ud = max(1, n - win20)
    for idx in range(start_ud, n):
        if c[idx] >= c[idx - 1]:
            up_vol_20 += v[idx]
        else:
            dn_vol_20 += v[idx]
    if dn_vol_20 > 0:
        up_down_vol_ratio = min(5.0, up_vol_20 / dn_vol_20)
    else:
        up_down_vol_ratio = 3.0 if up_vol_20 > 0 else 1.0

    has_pocket_pivot = False
    if n >= 12 and c[-1] > c[-2]:
        prev_dn_vols = [v[j] for j in range(max(1, n - 11), n - 1) if c[j] < c[j - 1]]
        if prev_dn_vols and v[-1] > max(prev_dn_vols):
            has_pocket_pivot = True

    # ------------------------------------------------------------------
    # 4-PILLAR QUANTITATIVE SCORE (0 - 100)
    # ------------------------------------------------------------------
    # Pillar 1: Trend & IPO ATH Proximity (30 pts)
    p1 = 0.0
    p1 += max(0.0, min(15.0, 15.0 * (1.0 - max(0.0, -pct_from_ipo_ath) / 28.0)))
    if last_c >= ipo_avwap:
        p1 += 5.0
    if last_c >= ipo_open:
        p1 += 3.0
    if last_c >= ema10 and ema10 >= ema21 and (n < 50 or ema21 >= sma50):
        p1 += 7.0
    elif last_c >= ema21:
        p1 += 3.5

    # Pillar 2: Relative Strength Leadership (25 pts)
    p2 = max(0.0, min(16.0, (rs_vs_spy_pct + 2.0) * 0.48))
    if is_rs_new_high:
        p2 += 9.0

    # Pillar 3: IPO Freshness, VCP & Tightness (25 pts)
    p3 = 0.0
    if n <= 120:
        p3 += 6.0
    elif n <= 252:
        p3 += 4.0
    elif n <= 504:
        p3 += 2.0
    if vcp_ratio <= 0.65:
        p3 += 8.0
    elif vcp_ratio <= 0.80:
        p3 += 5.0
    elif vcp_ratio <= 0.95:
        p3 += 2.5
    if vdu_ratio <= 0.82:
        p3 += 6.0
    elif vdu_ratio <= 0.95:
        p3 += 3.0
    if range_20d_pct <= 22.0:
        p3 += 5.0
    elif range_20d_pct <= 32.0:
        p3 += 2.5

    # Pillar 4: Institutional Accumulation (20 pts)
    p4 = 0.0
    if up_down_vol_ratio >= 1.5:
        p4 += 8.0
    elif up_down_vol_ratio >= 1.15:
        p4 += 5.0
    elif up_down_vol_ratio >= 0.95:
        p4 += 2.5
    if has_pocket_pivot:
        p4 += 6.0
    elif rvol_20 >= 1.35 and c[-1] >= c[-2]:
        p4 += 5.0
    elif rvol_20 >= 1.0:
        p4 += 2.0
    if dollar_vol_20 >= 50_000_000.0:
        p4 += 6.0
    elif dollar_vol_20 >= 20_000_000.0:
        p4 += 4.0
    else:
        p4 += 2.0

    total_score = round(min(100.0, p1 + p2 + p3 + p4), 1)
    if total_score < 42.0:
        return None

    # Setup Archetype Classification
    if pct_from_ipo_ath >= -3.5:
        setup_type = "IPO ATH BREAKOUT"
        setup_color = "#00E676"
    elif n <= 90 and pct_from_ipo_ath >= -18.0:
        setup_type = "FRESH IPO BASE"
        setup_color = "#00F0FF"
    elif vcp_ratio <= 0.75 and vdu_ratio <= 0.92:
        setup_type = "IPO VCP COIL"
        setup_color = "#f59e0b"
    elif -1.5 <= vs_ipo_avwap_pct <= 5.0:
        setup_type = "IPO AVWAP LEADER"
        setup_color = "#a855f7"
    else:
        setup_type = "POST-IPO STAGE 2 LEADER"
        setup_color = "#38bdf8"

    entry_pivot = round(float(np.max(h[-w20:])), 2)
    stop_loss = round(max(ema21 * 0.985, last_c * 0.92), 2)
    risk_pct = round(max(0.5, ((last_c - stop_loss) / last_c) * 100.0), 1)
    age_lbl = _format_ipo_age(n)

    metric = (
        f"{setup_type} · IPO {ipo_dt} ({age_lbl}) · ATH {pct_from_ipo_ath:+.1f}% "
        f"· AVWAP {vs_ipo_avwap_pct:+.1f}% · RS {rs_vs_spy_pct:+.1f}% · U/D {up_down_vol_ratio:.1f}x"
    )

    return {
        "ticker": ticker,
        "metric": metric,
        "score": total_score,
        "price": round(last_c, 2),
        "ipo_date": ipo_dt,
        "trading_days_old": int(n),
        "ipo_age_label": age_lbl,
        "setup_type": setup_type,
        "setup_color": setup_color,
        "ipo_open": round(ipo_open, 2),
        "ipo_ath": round(ipo_ath, 2),
        "pct_from_ipo_ath": round(pct_from_ipo_ath, 1),
        "since_ipo_pct": round(since_ipo_pct, 1),
        "ipo_avwap": round(ipo_avwap, 2),
        "vs_ipo_avwap_pct": round(vs_ipo_avwap_pct, 1),
        "rs_vs_spy_pct": round(rs_vs_spy_pct, 1),
        "is_rs_new_high": is_rs_new_high,
        "vcp_ratio": round(vcp_ratio, 2),
        "vdu_ratio": round(vdu_ratio, 2),
        "rvol_20": round(rvol_20, 2),
        "up_down_vol_ratio": round(up_down_vol_ratio, 2),
        "has_pocket_pivot": has_pocket_pivot,
        "entry_pivot": entry_pivot,
        "stop_loss": stop_loss,
        "risk_pct": risk_pct,
        "dollar_vol_m": round(dollar_vol_20 / 1e6, 1),
        "avg_vol_20_m": round(avg_vol_20 / 1e6, 2),
    }


def run_ipo_leader_scanner(save_json: bool = True, max_results: int = 50) -> List[Dict[str, Any]]:
    """
    Scan the DuckDB Lakehouse for recent non-ETF operating-equity IPO leaders
    (15 to 756 trading days old) and optionally persist public/ipo_leaders.json.
    """
    t0 = time.time()
    if not os.path.exists(LAKEHOUSE_PATH):
        print(f"[IPO Leader Engine] Lakehouse parquet not found at {LAKEHOUSE_PATH}")
        return []

    con = duckdb.connect()
    try:
        meta_row = con.execute(
            f"SELECT MIN(Date), MAX(Date) FROM read_parquet('{LAKEHOUSE_PATH}')"
        ).fetchone()
        if not meta_row or meta_row[0] is None:
            return []
        lakehouse_date = str(meta_row[1]).split(" ")[0]

        cand_rows = con.execute(
            f"""
            WITH bounds AS (
                SELECT MIN(Date) AS g_min, MAX(Date) AS g_max
                FROM read_parquet('{LAKEHOUSE_PATH}')
            ),
            per_t AS (
                SELECT
                    Ticker,
                    COUNT(*) AS n_bars,
                    MIN(Date) AS first_dt,
                    MAX(Date) AS last_dt,
                    LAST(Close ORDER BY Date) AS last_c,
                    AVG(Volume) AS avg_v
                FROM read_parquet('{LAKEHOUSE_PATH}')
                GROUP BY Ticker
            )
            SELECT p.Ticker
            FROM per_t p, bounds b
            WHERE p.first_dt > b.g_min + INTERVAL 30 DAY
              AND p.last_dt >= b.g_max - INTERVAL 10 DAY
              AND p.n_bars BETWEEN 15 AND 756
              AND p.last_c >= 8.0
              AND p.avg_v >= 200000
            """
        ).fetchall()

        raw_tickers = [str(r[0]).upper().strip() for r in cand_rows if r and _is_clean_ipo_ticker(str(r[0]))]
        if not raw_tickers:
            return []

        spy_df = con.execute(
            f"SELECT Date, Close FROM read_parquet('{LAKEHOUSE_PATH}') WHERE Ticker = 'SPY' ORDER BY Date"
        ).df()
        if not spy_df.empty:
            spy_df["Date"] = pd.to_datetime(spy_df["Date"]).dt.tz_localize(None)
            spy_df = spy_df.drop_duplicates(subset=["Date"]).sort_values("Date")
            spy_series = pd.Series(
                pd.to_numeric(spy_df["Close"], errors="coerce").to_numpy(dtype=np.float64),
                index=spy_df["Date"],
            )
        else:
            spy_series = pd.Series(dtype=np.float64)

        placeholders = ", ".join(f"'{tk}'" for tk in raw_tickers)
        bars_df = con.execute(
            f"""
            SELECT Date, Ticker, Open, High, Low, Close, Volume
            FROM read_parquet('{LAKEHOUSE_PATH}')
            WHERE Ticker IN ({placeholders})
            ORDER BY Ticker, Date
            """
        ).df()
    finally:
        con.close()

    prelim_candidates: List[Dict[str, Any]] = []
    if not bars_df.empty:
        for sym, grp in bars_df.groupby("Ticker", sort=False):
            item = _evaluate_single_ipo(str(sym).upper().strip(), grp, spy_series)
            if item is not None:
                prelim_candidates.append(item)

    # Strictly enforce real operating-equity check (drops leveraged/crypto ETFs & < $500M caps)
    verified_candidates = enforce_min_market_cap(
        prelim_candidates,
        min_mcap_usd=500_000_000,
        ticker_key="ticker",
    )

    verified_candidates.sort(
        key=lambda x: (float(x.get("score") or 0.0), float(x.get("dollar_vol_m") or 0.0)),
        reverse=True,
    )
    leaders = verified_candidates[:max_results]

    archetype_counts: Dict[str, int] = {}
    for l_item in leaders:
        st = str(l_item.get("setup_type") or "POST-IPO STAGE 2 LEADER")
        archetype_counts[st] = archetype_counts.get(st, 0) + 1

    if save_json:
        os.makedirs(PUBLIC_DIR, exist_ok=True)
        payload = {
            "generated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "lakehouse_date": lakehouse_date,
            "count": len(leaders),
            "universe_screened": len(raw_tickers),
            "prelim_passed": len(prelim_candidates),
            "archetype_counts": archetype_counts,
            "leaders": leaders,
        }
        tmp_path = OUTPUT_PATH + ".tmp"
        with open(tmp_path, "w") as f:
            json.dump(payload, f, indent=2)
        os.replace(tmp_path, OUTPUT_PATH)
        print(
            f"✅ [IPO Leader Engine] Done in {time.time() - t0:.2f}s | Screened {len(raw_tickers)} IPOs -> "
            f"{len(prelim_candidates)} technical -> {len(leaders)} verified equity leaders saved to {OUTPUT_PATH}"
        )

    return leaders


if __name__ == "__main__":
    run_ipo_leader_scanner(save_json=True)
