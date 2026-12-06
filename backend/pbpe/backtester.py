"""
Walk-Forward Historical Backtester for PBPE 2.0
----------------------------------------------
Evaluates PBPE strictly point-in-time across liquid US equities & ETFs in
daily_ohlcv.parquet (Pillars A + B + D normalized to 100 — zero lookahead,
strict chronological walk-forward across historical pivot tests).
Saves empirical proof to backend/data/pbpe_backtest_proof.json and
public/pbpe_backtest_proof.json.
"""

from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Tuple

import duckdb
import numpy as np
import pandas as pd

if __package__ is None or __package__ == "":
    import sys as _sys
    _bdir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if _bdir not in _sys.path:
        _sys.path.insert(0, _bdir)
    from pbpe.breakout_scorer import evaluate_df_pbpe
else:
    from .breakout_scorer import evaluate_df_pbpe

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.dirname(BASE_DIR)
DATA_DIR = os.path.join(BACKEND_DIR, "data")
PUBLIC_DIR = os.path.join(os.path.dirname(BACKEND_DIR), "public")
DAILY_PARQUET_PATH = os.path.join(DATA_DIR, "daily_ohlcv.parquet")
PROOF_DATA_PATH = os.path.join(DATA_DIR, "pbpe_backtest_proof.json")
PROOF_PUBLIC_PATH = os.path.join(PUBLIC_DIR, "pbpe_backtest_proof.json")


def _summarize_bucket(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    if not rows:
        return {
            "n": 0,
            "win_rate_pct": 0.0,
            "trap_rate_pct": 0.0,
            "avg_ret_5d_pct": 0.0,
            "avg_ret_10d_pct": 0.0,
            "avg_ret_20d_pct": 0.0,
            "avg_r_multiple": 0.0,
            "profit_factor": 0.0,
        }
    wins = sum(1 for r in rows if r["win"])
    traps = sum(1 for r in rows if r["trap"])
    r5 = [r["ret_5d"] for r in rows]
    r10 = [r["ret_10d"] for r in rows]
    r20 = [r["ret_20d"] for r in rows]
    rm = [r["r_mult"] for r in rows]
    pos_r = sum(x for x in rm if x > 0)
    neg_r = abs(sum(x for x in rm if x < 0))
    pf = round(pos_r / neg_r, 2) if neg_r > 0 else (round(pos_r, 2) if pos_r > 0 else 0.0)
    n = len(rows)
    return {
        "n": n,
        "win_rate_pct": round((wins / n) * 100.0, 1),
        "trap_rate_pct": round((traps / n) * 100.0, 1),
        "avg_ret_5d_pct": round(float(np.mean(r5)), 2),
        "avg_ret_10d_pct": round(float(np.mean(r10)), 2),
        "avg_ret_20d_pct": round(float(np.mean(r20)), 2),
        "avg_r_multiple": round(float(np.mean(rm)), 2),
        "profit_factor": pf,
    }


def run_pbpe_walkforward_backtest(
    max_tickers: int = 100,
    step_days: int = 6,
    lookback_bars: int = 80,
) -> Dict[str, Any]:
    """
    Run point-in-time walk-forward PBPE backtest on the top `max_tickers`
    most liquid US stocks/ETFs in daily_ohlcv.parquet (Pillars A+B+D).
    """
    t0 = time.time()
    if not os.path.exists(DAILY_PARQUET_PATH):
        return {"error": f"Missing {DAILY_PARQUET_PATH}"}

    con = duckdb.connect()
    top_rows = con.execute(
        f"""
        SELECT Ticker, COUNT(*) AS bars, AVG(Close * Volume) AS avg_dv
        FROM '{DAILY_PARQUET_PATH}'
        WHERE Close >= 5.0 AND Volume > 0
        GROUP BY Ticker
        HAVING COUNT(*) >= 350
        ORDER BY avg_dv DESC
        LIMIT ?
        """,
        [int(max_tickers)],
    ).fetchall()
    tickers = [str(r[0]) for r in top_rows]
    if not tickers:
        con.close()
        return {"error": "No liquid tickers with >= 350 bars"}

    placeholders = ",".join(["?"] * len(tickers))
    df_all = con.execute(
        f"""
        SELECT Ticker, Date, Open, High, Low, Close, Volume
        FROM '{DAILY_PARQUET_PATH}'
        WHERE Ticker IN ({placeholders})
        ORDER BY Ticker ASC, Date ASC
        """,
        tickers,
    ).df()
    con.close()

    events: List[Dict[str, Any]] = []
    min_date = None
    max_date = None

    for sym, grp in df_all.groupby("Ticker", sort=False):
        df = grp[["Date", "Open", "High", "Low", "Close", "Volume"]].reset_index(drop=True)
        n = len(df)
        if n < 140:
            continue

        d_start = str(df["Date"].iloc[lookback_bars])[:10]
        d_end = str(df["Date"].iloc[-21])[:10]
        if min_date is None or d_start < min_date:
            min_date = d_start
        if max_date is None or d_end > max_date:
            max_date = d_end

        highs = df["High"].astype(float).values
        lows = df["Low"].astype(float).values
        closes = df["Close"].astype(float).values

        for idx in range(max(lookback_bars, 90), n - 21, step_days):
            win_df = df.iloc[idx - lookback_bars : idx + 1].reset_index(drop=True)
            res = evaluate_df_pbpe(
                ticker=str(sym),
                df=win_df,
                timeframe="1D",
                data_source="walkforward_parquet",
                pivot_type="RESISTANCE",
                use_live_gex=False,
                db_rows=[],
                pivot_mode="horizontal",
                include_mtf=False,
            )
            if res.get("error"):
                continue

            dist_pct = float(res.get("dist_to_pivot_pct") or 0.0)
            # Evaluate strictly when price is testing or initiating a pivot breakout (-2.0% to +1.5%)
            if not (-2.0 <= dist_pct <= 1.5):
                continue

            pivot = float(res["pivot_price"])
            inval = float(res["execution_guidance"]["invalidation_level"])
            atr_14 = float(res["key_telemetry"].get("atr_14") or (pivot * 0.015))
            entry = float(closes[idx])
            if entry <= 0 or pivot <= 0:
                continue

            fwd_h = highs[idx + 1 : idx + 11]
            fwd_l = lows[idx + 1 : idx + 11]
            fwd_c = closes[idx + 1 : idx + 21]
            if len(fwd_h) < 10 or len(fwd_c) < 20:
                continue

            target_hit_bar = None
            stop_hit_bar = None
            target_level = pivot + (1.25 * atr_14)
            for k in range(10):
                if target_hit_bar is None and fwd_h[k] >= target_level:
                    target_hit_bar = k
                if stop_hit_bar is None and fwd_c[k] < inval:
                    stop_hit_bar = k

            ret_5d = ((float(fwd_c[4]) - entry) / entry) * 100.0
            ret_10d = ((float(fwd_c[9]) - entry) / entry) * 100.0
            ret_20d = ((float(fwd_c[19]) - entry) / entry) * 100.0

            win = bool(
                (target_hit_bar is not None and (stop_hit_bar is None or target_hit_bar < stop_hit_bar))
                or (stop_hit_bar is None and ret_10d >= 2.0)
            )
            trap = bool(stop_hit_bar is not None and stop_hit_bar <= 5)
            risk_denom = max(entry - inval, entry * 0.01)
            r_mult = float(np.clip((float(fwd_c[9]) - entry) / risk_denom, -2.0, 6.0))

            events.append({
                "ticker": str(sym),
                "date": str(df["Date"].iloc[idx])[:10],
                "prob": float(res["total_probability"]),
                "regime": str(res["regime_classification"]),
                "win": win,
                "trap": trap,
                "ret_5d": ret_5d,
                "ret_10d": ret_10d,
                "ret_20d": ret_20d,
                "r_mult": r_mult,
            })

    by_regime = {}
    for reg in ("ABSORPTION_SQUEEZE", "NEUTRAL_CONSOLIDATION", "DISTRIBUTION_TRAP"):
        by_regime[reg] = _summarize_bucket([e for e in events if e["regime"] == reg])

    by_prob_tier = {
        "HIGH (>=75%)": _summarize_bucket([e for e in events if e["prob"] >= 75.0]),
        "MED_HIGH (60-74.9%)": _summarize_bucket([e for e in events if 60.0 <= e["prob"] < 75.0]),
        "NEUTRAL (45-59.9%)": _summarize_bucket([e for e in events if 45.0 <= e["prob"] < 60.0]),
        "LOW (<45%)": _summarize_bucket([e for e in events if e["prob"] < 45.0]),
    }

    sqz_win = by_regime["ABSORPTION_SQUEEZE"]["win_rate_pct"]
    trap_win = by_regime["DISTRIBUTION_TRAP"]["win_rate_pct"]
    sqz_ret10 = by_regime["ABSORPTION_SQUEEZE"]["avg_ret_10d_pct"]
    trap_ret10 = by_regime["DISTRIBUTION_TRAP"]["avg_ret_10d_pct"]

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "elapsed_sec": round(time.time() - t0, 2),
        "methodology": {
            "pillars_tested": "Pillars A + B + D normalized to 100 (OHLCV point-in-time; options Pillar C omitted in historical parquet backtest)",
            "universe_tickers": len(tickers),
            "step_days": step_days,
            "lookback_bars": lookback_bars,
            "pivot_test_window_pct": [-2.0, 1.5],
            "date_range": [min_date, max_date],
            "win_definition": "10D high reaches Pivot + 1.25*ATR14 before close < invalidation (or +2% 10D without stop breach)",
            "trap_definition": "Close < invalidation within 5 trading days of pivot test",
        },
        "total_events": len(events),
        "by_regime": by_regime,
        "by_probability_tier": by_prob_tier,
        "headline": {
            "squeeze_win_rate_pct": sqz_win,
            "trap_win_rate_pct": trap_win,
            "win_rate_edge_pct": round(sqz_win - trap_win, 1),
            "squeeze_avg_10d_pct": sqz_ret10,
            "trap_avg_10d_pct": trap_ret10,
            "squeeze_profit_factor": by_regime["ABSORPTION_SQUEEZE"]["profit_factor"],
            "trap_rate_squeeze_pct": by_regime["ABSORPTION_SQUEEZE"]["trap_rate_pct"],
            "trap_rate_distribution_pct": by_regime["DISTRIBUTION_TRAP"]["trap_rate_pct"],
        },
    }

    for out_p in (PROOF_DATA_PATH, PROOF_PUBLIC_PATH):
        os.makedirs(os.path.dirname(out_p), exist_ok=True)
        with open(out_p, "w") as f:
            json.dump(payload, f, indent=2)

    return payload


def load_pbpe_backtest_proof() -> Dict[str, Any]:
    for p in (PROOF_PUBLIC_PATH, PROOF_DATA_PATH):
        if os.path.exists(p):
            try:
                with open(p, "r") as f:
                    return json.load(f)
            except Exception:
                pass
    return run_pbpe_walkforward_backtest()


if __name__ == "__main__":
    res = run_pbpe_walkforward_backtest()
    print(json.dumps({k: v for k, v in res.items() if k != "by_probability_tier"}, indent=2))
    print("Probability Tiers:", json.dumps(res.get("by_probability_tier", {}), indent=2))
