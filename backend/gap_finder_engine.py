#!/usr/bin/env python3
"""
Gap Finder Engine (>=7% Completely Unfilled OR Filled Today / Yesterday)
=======================================================================
Scans all liquid operating-equity tickers in the DuckDB daily OHLCV Lakehouse
over the trailing 130 trading days for daily opening gaps >= 7.0% (up or down).
Strictly filters out ETFs/ETNs/warrants and enforces $500M+ verified market cap,
Close >= $8.00, 20D avg volume >= 300K, and 20D dollar volume >= $10M.

Strict 3-state lifecycle (rejects ALL partially filled gaps and stale fills):
  1. FILLED_TODAY     - Filled on today's session (fill_idx == n - 1)
  2. UNFILLED_GAP     - Completely unfilled (0% touched virgin gap), within <= 8%
  3. FILLED_YESTERDAY - Filled on yesterday's session (fill_idx == n - 2)
"""

import datetime
import json
import math
import os
import re
import time
from typing import Any, Dict, List, Optional

import duckdb
import numpy as np
import pandas as pd

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PUBLIC_DIR = os.path.join(BASE_DIR, "..", "public")
LAKEHOUSE_PATH = os.path.join(BASE_DIR, "data", "daily_ohlcv.parquet")
OUTPUT_PATH = os.path.join(PUBLIC_DIR, "gap_finder.json")

try:
    from market_cap_utils import enforce_min_market_cap
except ImportError:
    from backend.market_cap_utils import enforce_min_market_cap

_TICKER_OK_RE = re.compile(r"^[A-Z]{1,5}$")


def _is_clean_ticker(sym: str) -> bool:
    s = str(sym or "").upper().strip()
    if not _TICKER_OK_RE.match(s):
        return False
    if len(s) == 5 and s[-1] in ("W", "U", "R"):
        return False
    return True


def _evaluate_single_ticker(ticker: str, df: pd.DataFrame) -> Optional[Dict[str, Any]]:
    """Find the single most actionable >= 7% gap setup for one ticker."""
    if df is None or len(df) < 22:
        return None

    df = df.sort_values("Date").reset_index(drop=True)
    for col in ("Open", "High", "Low", "Close", "Volume"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna(subset=["Open", "High", "Low", "Close"])
    df = df[df["Close"] > 0].reset_index(drop=True)

    n = len(df)
    if n < 22:
        return None

    o = df["Open"].to_numpy(dtype=np.float64)
    h = df["High"].to_numpy(dtype=np.float64)
    l = df["Low"].to_numpy(dtype=np.float64)
    c = df["Close"].to_numpy(dtype=np.float64)
    v = np.maximum(0.0, df["Volume"].fillna(0.0).to_numpy(dtype=np.float64))
    dates = df["Date"].to_numpy()

    last_c = float(c[-1])
    if last_c < 8.0 or not math.isfinite(last_c):
        return None

    avg_vol_20 = float(np.mean(v[-20:]))
    dollar_vol_20 = avg_vol_20 * last_c
    if avg_vol_20 < 300_000.0 or dollar_vol_20 < 10_000_000.0:
        return None

    recent_rvol = float(v[-1]) / max(1.0, avg_vol_20)
    status_priority = {"FILLED_TODAY": 3, "UNFILLED_GAP": 2, "FILLED_YESTERDAY": 1}

    best_cand: Optional[Dict[str, Any]] = None
    best_rank = (-1, -1.0, -1)

    start_i = max(1, n - 120)
    for i in range(start_i, n - 1):
        prev_c = float(c[i - 1])
        prev_h = float(h[i - 1])
        prev_l = float(l[i - 1])
        if prev_c <= 0:
            continue
        gap_pct = ((float(o[i]) - prev_c) / prev_c) * 100.0
        abs_gap = abs(gap_pct)
        if abs_gap < 7.0:
            continue

        gap_origin = prev_c
        gap_age = (n - 1) - i
        vol_win_lo = max(0, i - 20)
        base_vol_gap = float(np.mean(v[vol_win_lo:i])) if i > vol_win_lo else avg_vol_20
        gap_day_rvol = float(v[i]) / max(1.0, base_vol_gap)

        gap_status = None
        gap_status_label = None
        gap_status_color = None
        gap_direction = None
        gap_edge = None
        fill_recency = None
        pct_filled = 0.0
        dist_to_edge_pct = 0.0
        dist_to_fill_pct = 0.0
        entry_pivot = round(last_c, 2)
        stop_loss = None
        target_1 = None
        target_2 = None

        if gap_pct >= 7.0:
            # Strict true-gap air pocket: no wick overlap with prior day high or close
            gap_direction = "GAP_UP"
            gap_edge = float(l[i])
            if gap_edge <= gap_origin * 1.02 or gap_edge <= prev_h * 1.015:
                continue

            post_l = l[i + 1:n]
            fill_hits = np.where(post_l <= gap_origin * 1.005)[0]
            fill_idx = int(i + 1 + fill_hits[0]) if len(fill_hits) > 0 else None
            gap_span = max(0.01, gap_edge - gap_origin)

            if fill_idx is not None:
                if fill_idx == n - 1 and last_c >= gap_origin * 0.94:
                    gap_status = "FILLED_TODAY"
                    gap_status_label = "⚡ Filled Today"
                    gap_status_color = "#10b981"
                    fill_recency = "TODAY"
                    pct_filled = 100.0
                    dist_to_edge_pct = round(((last_c - gap_edge) / max(0.01, last_c)) * 100.0, 2)
                    dist_to_fill_pct = round(((last_c - gap_origin) / max(0.01, last_c)) * 100.0, 2)
                    entry_pivot = round(last_c, 2)
                    stop_loss = round(min(float(np.min(post_l)), gap_origin) * 0.985, 2)
                    target_1 = round(gap_edge, 2)
                    target_2 = round(gap_edge + gap_span * 0.75, 2)
                elif fill_idx == n - 2 and last_c >= gap_origin * 0.94:
                    gap_status = "FILLED_YESTERDAY"
                    gap_status_label = "✅ Filled Yesterday"
                    gap_status_color = "#34d399"
                    fill_recency = "YESTERDAY"
                    pct_filled = 100.0
                    dist_to_edge_pct = round(((last_c - gap_edge) / max(0.01, last_c)) * 100.0, 2)
                    dist_to_fill_pct = round(((last_c - gap_origin) / max(0.01, last_c)) * 100.0, 2)
                    entry_pivot = round(last_c, 2)
                    stop_loss = round(min(float(np.min(post_l)), gap_origin) * 0.985, 2)
                    target_1 = round(gap_edge, 2)
                    target_2 = round(gap_edge + gap_span * 0.75, 2)
                else:
                    # Stale fill (>1 session ago) or broke down hard below origin
                    continue
            else:
                # Strictly completely unfilled (0% touched across ALL post-gap bars)
                min_low_since = float(np.min(post_l))
                if min_low_since < gap_edge * 0.998 or last_c < gap_edge:
                    continue
                d_edge = (last_c - gap_edge) / max(0.01, last_c)
                if d_edge > 0.08:
                    continue
                gap_status = "UNFILLED_GAP"
                gap_status_label = "🎯 Completely Unfilled"
                gap_status_color = "#38bdf8"
                fill_recency = "UNFILLED"
                pct_filled = 0.0
                dist_to_edge_pct = round(d_edge * 100.0, 2)
                dist_to_fill_pct = round(((last_c - gap_origin) / max(0.01, last_c)) * 100.0, 2)
                entry_pivot = round(gap_edge, 2)
                stop_loss = round(gap_edge * 1.03, 2)
                target_1 = round((gap_edge + gap_origin) / 2.0, 2)
                target_2 = round(gap_origin, 2)
        else:
            # Strict true-gap air pocket: no wick overlap with prior day low or close
            gap_direction = "GAP_DOWN"
            gap_edge = float(h[i])
            if gap_edge >= gap_origin * 0.98 or gap_edge >= prev_l * 0.985:
                continue

            post_h = h[i + 1:n]
            fill_hits = np.where(post_h >= gap_origin * 0.995)[0]
            fill_idx = int(i + 1 + fill_hits[0]) if len(fill_hits) > 0 else None
            gap_span = max(0.01, gap_origin - gap_edge)

            if fill_idx is not None:
                if fill_idx == n - 1 and last_c <= gap_origin * 1.10:
                    gap_status = "FILLED_TODAY"
                    gap_status_label = "⚡ Filled Today"
                    gap_status_color = "#10b981"
                    fill_recency = "TODAY"
                    pct_filled = 100.0
                    dist_to_edge_pct = round(((last_c - gap_edge) / max(0.01, last_c)) * 100.0, 2)
                    dist_to_fill_pct = round(((gap_origin - last_c) / max(0.01, last_c)) * 100.0, 2)
                    entry_pivot = round(last_c, 2)
                    stop_loss = round(gap_edge * 0.98, 2)
                    target_1 = round(gap_origin * 1.04, 2)
                    target_2 = round(gap_origin + gap_span * 0.65, 2)
                elif fill_idx == n - 2 and last_c <= gap_origin * 1.10:
                    gap_status = "FILLED_YESTERDAY"
                    gap_status_label = "✅ Filled Yesterday"
                    gap_status_color = "#34d399"
                    fill_recency = "YESTERDAY"
                    pct_filled = 100.0
                    dist_to_edge_pct = round(((last_c - gap_edge) / max(0.01, last_c)) * 100.0, 2)
                    dist_to_fill_pct = round(((gap_origin - last_c) / max(0.01, last_c)) * 100.0, 2)
                    entry_pivot = round(last_c, 2)
                    stop_loss = round(gap_edge * 0.98, 2)
                    target_1 = round(gap_origin * 1.04, 2)
                    target_2 = round(gap_origin + gap_span * 0.65, 2)
                else:
                    continue
            else:
                # Strictly completely unfilled (0% touched across ALL post-gap bars)
                max_high_since = float(np.max(post_h))
                if max_high_since > gap_edge * 1.002 or last_c > gap_edge:
                    continue
                d_edge = (gap_edge - last_c) / max(0.01, last_c)
                if d_edge > 0.08:
                    continue
                gap_status = "UNFILLED_GAP"
                gap_status_label = "🎯 Completely Unfilled"
                gap_status_color = "#38bdf8"
                fill_recency = "UNFILLED"
                pct_filled = 0.0
                dist_to_edge_pct = round(d_edge * 100.0, 2)
                dist_to_fill_pct = round(((gap_origin - last_c) / max(0.01, last_c)) * 100.0, 2)
                entry_pivot = round(gap_edge, 2)
                stop_loss = round(last_c * 0.96, 2)
                target_1 = round((gap_edge + gap_origin) / 2.0, 2)
                target_2 = round(gap_origin, 2)

        # Institutional scoring (55 - 99)
        size_bonus = min(16.0, (abs_gap - 7.0) * 1.1)
        if gap_status == "FILLED_TODAY":
            act_bonus = 20.0
        elif gap_status == "UNFILLED_GAP":
            act_bonus = 15.0 + max(0.0, (8.0 - abs(dist_to_edge_pct)) * 0.85)
        else:
            act_bonus = 13.0

        vol_bonus = 7.0 if gap_day_rvol >= 3.0 else (4.5 if gap_day_rvol >= 2.0 else (2.0 if gap_day_rvol >= 1.3 else 0.0))
        rvol_bonus = 5.0 if recent_rvol >= 1.6 else (2.5 if recent_rvol >= 1.15 else 0.0)
        liq_bonus = 5.0 if dollar_vol_20 >= 250_000_000 else (3.0 if dollar_vol_20 >= 50_000_000 else 1.0)

        score = round(min(99.0, max(55.0, 52.0 + size_bonus + act_bonus + vol_bonus + rvol_bonus + liq_bonus)), 1)
        risk_pct = round(abs(entry_pivot - stop_loss) / max(0.01, entry_pivot) * 100.0, 2) if stop_loss else 3.5
        gap_mid = round((gap_origin + gap_edge) / 2.0, 2)
        gap_date_str = pd.Timestamp(dates[i]).strftime("%Y-%m-%d")

        dir_arrow = "↑" if gap_direction == "GAP_UP" else "↓"
        lo_z = min(gap_origin, gap_edge)
        hi_z = max(gap_origin, gap_edge)
        if gap_status == "UNFILLED_GAP":
            status_tail = f"0% touched · {dist_to_edge_pct:.1f}% to gap"
        elif gap_status == "FILLED_TODAY":
            status_tail = "100% filled today"
        else:
            status_tail = "100% filled yesterday"
        metric = (
            f"${last_c:.2f} | {gap_status_label} | {dir_arrow} {gap_pct:+.1f}% Gap ({gap_date_str}, {gap_age}d) "
            f"| Zone ${lo_z:.2f}-${hi_z:.2f} | Fill ${gap_origin:.2f} ({status_tail})"
        )

        cand = {
            "ticker": ticker,
            "score": score,
            "price": round(last_c, 2),
            "gap_pct": round(gap_pct, 2),
            "abs_gap_pct": round(abs_gap, 2),
            "gap_direction": gap_direction,
            "gap_status": gap_status,
            "gap_status_label": gap_status_label,
            "gap_status_color": gap_status_color,
            "fill_recency": fill_recency,
            "gap_date": gap_date_str,
            "gap_age_days": int(gap_age),
            "gap_origin": round(gap_origin, 2),
            "gap_edge": round(gap_edge, 2),
            "gap_mid": gap_mid,
            "pct_filled": round(pct_filled, 1),
            "dist_to_gap_edge_pct": dist_to_edge_pct,
            "dist_to_fill_pct": dist_to_fill_pct,
            "gap_day_rvol": round(gap_day_rvol, 2),
            "recent_rvol": round(recent_rvol, 2),
            "avg_vol_20_m": round(avg_vol_20 / 1e6, 2),
            "dollar_vol_m": round(dollar_vol_20 / 1e6, 1),
            "entry_pivot": entry_pivot,
            "stop_loss": stop_loss,
            "risk_pct": risk_pct,
            "target_1": target_1,
            "target_2": target_2,
            "metric": metric,
        }

        rank = (status_priority.get(gap_status, 0), score, -gap_age)
        if rank > best_rank:
            best_rank = rank
            best_cand = cand

    return best_cand


def run_gap_finder_scanner(save_json: bool = True, max_results: int = 120) -> List[Dict[str, Any]]:
    """Scan DuckDB Lakehouse for liquid non-ETF >= 7% gap setups."""
    t0 = time.time()
    if not os.path.exists(LAKEHOUSE_PATH):
        print(f"⚠️ [Gap Finder] Lakehouse missing at {LAKEHOUSE_PATH}")
        return []

    con = duckdb.connect()
    try:
        meta = con.execute(
            f"SELECT MAX(Date) FROM read_parquet('{LAKEHOUSE_PATH}')"
        ).fetchone()
        if not meta or meta[0] is None:
            return []
        max_dt = pd.Timestamp(meta[0])
        lakehouse_date = max_dt.strftime("%Y-%m-%d")
        cutoff_str = (max_dt - pd.Timedelta(days=200)).strftime("%Y-%m-%d")

        # Pull trailing ~130 trading days across liquid tickers in one vectorized DuckDB read
        bars_df = con.execute(
            f"""
            WITH recent AS (
                SELECT Ticker, Date, Open, High, Low, Close, Volume
                FROM read_parquet('{LAKEHOUSE_PATH}')
                WHERE Date >= DATE '{cutoff_str}'
            ),
            liq AS (
                SELECT Ticker,
                       COUNT(*) AS n_bars,
                       LAST(Close ORDER BY Date) AS last_c,
                       AVG(Volume) AS avg_v,
                       MAX(Date) AS last_dt
                FROM recent
                GROUP BY Ticker
                HAVING COUNT(*) >= 22
                   AND LAST(Close ORDER BY Date) >= 8.0
                   AND AVG(Volume) >= 250000
                   AND MAX(Date) >= DATE '{lakehouse_date}' - INTERVAL 7 DAY
            )
            SELECT r.Ticker, r.Date, r.Open, r.High, r.Low, r.Close, r.Volume
            FROM recent r
            INNER JOIN liq l ON r.Ticker = l.Ticker
            ORDER BY r.Ticker, r.Date
            """
        ).fetchdf()
    finally:
        con.close()

    if bars_df.empty:
        return []

    prelim: List[Dict[str, Any]] = []
    universe_count = 0
    for sym, grp in bars_df.groupby("Ticker", sort=False):
        tk = str(sym).upper().strip()
        if not _is_clean_ticker(tk):
            continue
        universe_count += 1
        item = _evaluate_single_ticker(tk, grp)
        if item is not None:
            prelim.append(item)

    # Sort preliminaries and cap to top 240 before market-cap verification so runtime stays snappy
    prelim.sort(
        key=lambda x: (float(x.get("score") or 0.0), float(x.get("dollar_vol_m") or 0.0)),
        reverse=True,
    )
    prelim_capped = prelim[:240]

    verified = enforce_min_market_cap(
        prelim_capped,
        min_mcap_usd=500_000_000,
        ticker_key="ticker",
    )
    verified.sort(
        key=lambda x: (float(x.get("score") or 0.0), float(x.get("dollar_vol_m") or 0.0)),
        reverse=True,
    )
    results = verified[:max_results]

    summary = {
        "unfilled": sum(1 for x in results if x["gap_status"] == "UNFILLED_GAP"),
        "filled_today": sum(1 for x in results if x["gap_status"] == "FILLED_TODAY"),
        "filled_yesterday": sum(1 for x in results if x["gap_status"] == "FILLED_YESTERDAY"),
        "gap_up": sum(1 for x in results if x["gap_direction"] == "GAP_UP"),
        "gap_down": sum(1 for x in results if x["gap_direction"] == "GAP_DOWN"),
    }

    if save_json:
        os.makedirs(PUBLIC_DIR, exist_ok=True)
        payload = {
            "generated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "lakehouse_date": lakehouse_date,
            "count": len(results),
            "universe_screened": universe_count,
            "prelim_passed": len(prelim),
            "summary": summary,
            "results": results,
        }
        tmp_path = OUTPUT_PATH + ".tmp"
        with open(tmp_path, "w") as f:
            json.dump(payload, f, indent=2)
        os.replace(tmp_path, OUTPUT_PATH)
        print(
            f"✅ [Gap Finder Engine] Done in {time.time() - t0:.2f}s | Screened {universe_count} stocks -> "
            f"{len(prelim)} technical -> {len(results)} verified equity >=7% gaps saved to {OUTPUT_PATH}"
        )
        print(f"   Summary: {summary}")

    return results


if __name__ == "__main__":
    run_gap_finder_scanner(save_json=True)
