#!/usr/bin/env python3
"""
Walk-Forward Out-of-Sample Event Volatility, Term-Structure Kink & Clean VRP Backtest Suite
============================================================================================
Strictly zero-lookahead validation harness across real `options_intelligence.db` x `daily_ohlcv.parquet`:
  1. Computes causal trailing 20D realized volatility (`hv_20d`), causal prior 15D IV median (`iv_med_20d`),
     causal 5D IV jump (`iv_chg_5d`), raw VRP (`atm_iv - hv_20d`), event-stripped `clean_iv` and `clean_vrp`,
     and classifies each observation into:
       - EVENT_KINK
       - POST_CRUSH_BUY
       - CLEAN_RICH_SELL
       - CLEAN_CHEAP_BUY
       - FAIR_VOL
  2. Splits chronologically into Walk-Forward Train (< 60% date quantile) vs Out-of-Sample Test (>= 60%).
  3. Evaluates strictly forward 5-trading-day outcomes (`fwd_rv_5d`, `inside_1s_pct`, `crush_rate_8pt_pct`,
     `avg_fwd_iv_chg_5d`, `blowout_1_5s_pct`) and asserts OOS Gates G1-G5.
  4. Runs G6 unit tests on `decompose_event_vol_and_kink()` and `build_institutional_ai_playbook()`
     (forward-variance term-structure extraction & strategy gating).
  5. Writes persisted empirical proof JSON to `backend/data/options_event_vrp_proof.json`.
"""

import json
import math
import os
import sqlite3
import sys
from datetime import datetime, timezone

import duckdb
import numpy as np
import pandas as pd

BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(BACKEND_DIR)
DATA_DIR = os.path.join(BACKEND_DIR, "data")
DB_PATH = os.path.join(DATA_DIR, "options_intelligence.db")
PARQUET_PATH = os.path.join(DATA_DIR, "daily_ohlcv.parquet")
PROOF_PATH = os.path.join(DATA_DIR, "options_event_vrp_proof.json")

if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from options_terminal_engine import (
    decompose_event_vol_and_kink,
    compute_vrp_metrics,
    build_institutional_ai_playbook,
)


def _compute_cohort_stats(df: pd.DataFrame) -> dict:
    if df.empty:
        return {
            "n": 0,
            "iv_overpriced_pct": 0.0,
            "in_raw_1s_pct": 0.0,
            "crush_rate_8pt_pct": 0.0,
            "avg_fwd_iv_chg_5d": 0.0,
            "blowout_1_5s_pct": 0.0,
            "avg_raw_vrp": 0.0,
            "avg_clean_vrp": 0.0,
        }
    return {
        "n": int(len(df)),
        "iv_overpriced_pct": round(float((df["atm_iv_pct"] > df["fwd_rv_5d"]).mean() * 100.0), 1),
        "in_raw_1s_pct": round(float(df["in_raw_1s"].mean() * 100.0), 1),
        "crush_rate_8pt_pct": round(float((df["fwd_iv_chg_5d"] <= -8.0).mean() * 100.0), 1),
        "avg_fwd_iv_chg_5d": round(float(df["fwd_iv_chg_5d"].mean()), 1),
        "blowout_1_5s_pct": round(float(df["blowout_1_5s"].mean() * 100.0), 1),
        "avg_raw_vrp": round(float(df["raw_vrp"].mean()), 1),
        "avg_clean_vrp": round(float(df["clean_vrp"].mean()), 1),
    }


def load_walkforward_dataset() -> pd.DataFrame:
    """Load and join real options_daily_summary with daily_ohlcv.parquet using strict causal features."""
    if not os.path.exists(DB_PATH):
        raise FileNotFoundError(f"Missing SQLite DB: {DB_PATH}")
    if not os.path.exists(PARQUET_PATH):
        raise FileNotFoundError(f"Missing Parquet lakehouse: {PARQUET_PATH}")

    conn = sqlite3.connect(DB_PATH)
    opt = pd.read_sql_query(
        """
        SELECT date, UPPER(ticker) AS ticker, spot_price, atm_iv_30d, total_vol
        FROM options_daily_summary
        WHERE atm_iv_30d IS NOT NULL AND atm_iv_30d > 0.02
        ORDER BY ticker, date ASC
        """,
        conn,
    )
    conn.close()

    opt["date_dt"] = pd.to_datetime(opt["date"]).dt.normalize()
    opt["atm_iv_pct"] = np.where(opt["atm_iv_30d"] <= 3.0, opt["atm_iv_30d"] * 100.0, opt["atm_iv_30d"])
    opt = opt.sort_values(["ticker", "date_dt"]).drop_duplicates(subset=["ticker", "date_dt"], keep="last")

    # Strictly causal option-level features (computed only from sessions <= t)
    g_opt = opt.groupby("ticker", sort=False)
    opt["iv_med_20d"] = g_opt["atm_iv_pct"].transform(
        lambda s: s.shift(1).rolling(15, min_periods=5).median()
    )
    opt["iv_chg_5d"] = g_opt["atm_iv_pct"].transform(lambda s: s - s.shift(5))
    opt["fwd_iv_5d"] = g_opt["atm_iv_pct"].shift(-5)
    opt["fwd_iv_chg_5d"] = opt["fwd_iv_5d"] - opt["atm_iv_pct"]

    min_date_str = (opt["date_dt"].min() - pd.Timedelta(days=60)).strftime("%Y-%m-%d")
    con = duckdb.connect()
    px = con.execute(
        f"""
        SELECT UPPER(Ticker) AS ticker, CAST(Date AS DATE) AS date_dt, CAST(Close AS DOUBLE) AS close_px
        FROM '{PARQUET_PATH}'
        WHERE Date >= DATE '{min_date_str}' AND Close > 0
        ORDER BY ticker, date_dt ASC
        """
    ).df()
    con.close()

    px["date_dt"] = pd.to_datetime(px["date_dt"]).dt.normalize()
    px = px.sort_values(["ticker", "date_dt"]).drop_duplicates(subset=["ticker", "date_dt"], keep="last")

    # Strictly causal trailing HV20 and strictly forward 5-day RV + absolute 5D return
    g_px = px.groupby("ticker", sort=False)
    px["log_ret"] = g_px["close_px"].transform(lambda s: np.log(s / s.shift(1)))
    px["hv_20d"] = g_px["log_ret"].transform(
        lambda s: s.rolling(20, min_periods=15).std() * math.sqrt(252.0) * 100.0
    )

    # Forward 5-day realized vol: sqrt(mean(r_{t+1..t+5}^2) * 252) * 100
    px["sq_ret"] = px["log_ret"] ** 2
    px["fwd_sq_mean_5d"] = g_px["sq_ret"].transform(
        lambda s: s.shift(-1).rolling(5, min_periods=5).mean().shift(-4)
    )
    px["fwd_rv_5d"] = np.sqrt(np.maximum(px["fwd_sq_mean_5d"], 0.0) * 252.0) * 100.0
    px["fwd_close_5d"] = g_px["close_px"].shift(-5)
    px["fwd_ret_5d_abs"] = np.abs(px["fwd_close_5d"] / px["close_px"] - 1.0) * 100.0

    merged = pd.merge(opt, px[["ticker", "date_dt", "close_px", "hv_20d", "fwd_rv_5d", "fwd_ret_5d_abs"]], on=["ticker", "date_dt"], how="inner")
    merged = merged.dropna(subset=["hv_20d", "iv_med_20d", "iv_chg_5d", "fwd_rv_5d", "fwd_ret_5d_abs", "fwd_iv_chg_5d"]).copy()
    merged = merged[(merged["hv_20d"] >= 3.0) & (merged["iv_med_20d"] >= 5.0)].copy()

    merged["iv_ratio_med"] = merged["atm_iv_pct"] / merged["iv_med_20d"]
    merged["raw_vrp"] = merged["atm_iv_pct"] - merged["hv_20d"]
    merged["kink_flag"] = (
        ((merged["iv_ratio_med"] >= 1.25) & (merged["iv_chg_5d"] >= 5.0))
        | (merged["iv_ratio_med"] >= 1.35)
    )
    clean_anchor = np.maximum(merged["iv_med_20d"], merged["hv_20d"] * 0.90)
    merged["clean_iv"] = np.where(merged["kink_flag"], np.minimum(merged["atm_iv_pct"], clean_anchor), merged["atm_iv_pct"])
    merged["event_kink_pts"] = np.maximum(0.0, merged["atm_iv_pct"] - merged["clean_iv"])
    merged["clean_vrp"] = merged["clean_iv"] - merged["hv_20d"]

    raw_1s_pct = merged["atm_iv_pct"] * math.sqrt(5.0 / 252.0)
    merged["in_raw_1s"] = merged["fwd_ret_5d_abs"] <= raw_1s_pct
    merged["blowout_1_5s"] = merged["fwd_ret_5d_abs"] > (1.5 * raw_1s_pct)

    conds = [
        merged["kink_flag"] & (merged["raw_vrp"] >= 8.0),
        (~merged["kink_flag"]) & (merged["iv_chg_5d"] <= -10.0) & (merged["raw_vrp"] < 6.0),
        (~merged["kink_flag"]) & (merged["clean_vrp"] >= 8.0),
        (~merged["kink_flag"]) & (merged["clean_vrp"] <= -4.0),
    ]
    choices = ["EVENT_KINK", "POST_CRUSH_BUY", "CLEAN_RICH_SELL", "CLEAN_CHEAP_BUY"]
    merged["regime"] = np.select(conds, choices, default="FAIR_VOL")
    return merged


def run_forward_variance_unit_tests() -> dict:
    """Gate G6: Verify term-structure forward-variance kink extraction and AI Playbook Event-Kink gating."""
    results = {}

    # Case 1: Normal contango term curve (no event kink)
    contango_ts = [
        {"expiry": "2026-12-08", "dte": 7, "atm_iv": 28.0},
        {"expiry": "2027-01-02", "dte": 32, "atm_iv": 30.0},
        {"expiry": "2027-02-06", "dte": 67, "atm_iv": 32.0},
    ]
    r_contango = decompose_event_vol_and_kink(
        term_structure=contango_ts,
        atm_iv_pct=30.0,
        hv_20d=29.0,
        iv_history_pct=[29.0, 29.5, 30.0, 29.8, 30.2, 30.0],
        iv_chg_5d=0.5,
    )
    assert r_contango["term_kink_detected"] is False, f"Expected no term kink in contango: {r_contango}"
    assert r_contango["event_kink_pts"] == 0.0, f"Expected 0 event_kink_pts in contango: {r_contango}"
    assert r_contango["implied_event_move_1s_pct"] == 0.0, f"Expected 0 implied move in contango: {r_contango}"
    results["contango_clean"] = "PASS"

    # Case 2: Inverted front earnings kink ([72%, 38%, 34%] at [7, 35, 63] DTE)
    inv_ts = [
        {"expiry": "2026-12-08", "dte": 7, "atm_iv": 72.0},
        {"expiry": "2027-01-05", "dte": 35, "atm_iv": 38.0},
        {"expiry": "2027-02-02", "dte": 63, "atm_iv": 34.0},
    ]
    r_inv = decompose_event_vol_and_kink(
        term_structure=inv_ts,
        atm_iv_pct=72.0,
        hv_20d=32.0,
        iv_history_pct=[36.0, 38.0, 41.0, 48.0, 58.0, 72.0],
        iv_chg_5d=31.0,
        earnings_days=4,
    )
    assert r_inv["term_kink_detected"] is True, f"Expected term kink for inverted curve: {r_inv}"
    assert r_inv["clean_diffusive_iv"] < 40.0, f"Expected clean IV < 40%, got {r_inv['clean_diffusive_iv']}"
    assert r_inv["event_variance_share_pct"] > 50.0, f"Expected >50% event variance share: {r_inv}"
    assert r_inv["implied_event_move_1s_pct"] > 5.0, f"Expected >5% implied event move: {r_inv}"
    assert r_inv["event_vol_regime"] == "EVENT_KINK", f"Expected EVENT_KINK regime: {r_inv}"
    results["inverted_earnings_kink"] = "PASS"

    # Case 3: Localized mid-cycle catalyst kink ([32%, 58%, 35%, 33%] at [7, 21, 35, 63] DTE)
    mid_ts = [
        {"expiry": "2026-12-08", "dte": 7, "atm_iv": 32.0},
        {"expiry": "2026-12-22", "dte": 21, "atm_iv": 58.0},
        {"expiry": "2027-01-05", "dte": 35, "atm_iv": 35.0},
        {"expiry": "2027-02-02", "dte": 63, "atm_iv": 33.0},
    ]
    r_mid = decompose_event_vol_and_kink(
        term_structure=mid_ts,
        atm_iv_pct=46.0,
        hv_20d=31.0,
        iv_history_pct=[33.0, 34.0, 35.0, 36.0, 39.0, 46.0],
        iv_chg_5d=12.0,
        earnings_days=19,
    )
    assert r_mid["peak_dte"] == 21, f"Expected peak_dte == 21, got {r_mid['peak_dte']}"
    assert r_mid["term_kink_detected"] is True, f"Expected mid-cycle term kink: {r_mid}"
    assert r_mid["event_kink_pts"] > 10.0, f"Expected event_kink_pts > 10: {r_mid}"
    assert r_mid["implied_event_move_1s_pct"] > 5.0, f"Expected implied event move > 5%: {r_mid}"
    results["localized_mid_cycle_kink"] = "PASS"

    # Case 4: AI Playbook Event-Kink Gating (blocks naive naked debit chase into -42.5% crush)
    vrp_kink = compute_vrp_metrics(
        atm_iv_pct=72.0,
        hv_20d=32.0,
        hv_30d=31.0,
        net_gex_millions=12.5,
        event_vol_info=r_inv,
    )
    playbook = build_institutional_ai_playbook(
        ticker="TEST",
        spot_price=150.0,
        net_gex_millions=12.5,
        call_wall=165.0,
        put_wall=140.0,
        zero_gamma=148.0,
        max_pain=150.0,
        atm_iv_pct=72.0,
        iv_rank_30d=95.0,
        curr_skew=2.1,
        pcr_vol=0.55,
        pcr_oi=0.72,
        call_vol_pct=68.0,
        net_delta_flow=250_000_000.0,
        net_call_accum_5d=4500,
        vol_ratio=2.4,
        squeeze_score=75.0,
        pin_score=35.0,
        cascade_score=15.0,
        vrp_metrics=vrp_kink,
        equity_context={"stage_code": "Stage 2B", "stage_label": "Stage 2B", "trend_bias": "BULLISH", "atr_14": 4.5},
        event_vol_info=r_inv,
    )
    assert playbook["event_vol_regime"] == "EVENT_KINK", f"Expected playbook EVENT_KINK: {playbook}"
    assert playbook["conflict_warning"] and "Event" in playbook["conflict_warning"], "Expected Event Kink conflict_warning"
    assert "DIAGONAL" in playbook["action"] or "CONDOR" in playbook["action"], (
        f"Playbook must pivot away from naive debit spread into EVENT_KINK: {playbook['action']}"
    )
    assert "Diagonal" in playbook["strategy"] or "Condor" in playbook["strategy"], (
        f"Strategy must be event-aware calendar/diagonal or condor: {playbook['strategy']}"
    )
    results["playbook_event_kink_gating"] = "PASS"
    return results


def main() -> int:
    df = load_walkforward_dataset()
    unique_dates = sorted(df["date_dt"].unique())
    if len(unique_dates) < 10:
        raise RuntimeError(f"Insufficient overlapping dates for Walk-Forward split: {len(unique_dates)}")

    split_idx = int(len(unique_dates) * 0.55)
    split_idx = max(4, min(split_idx, len(unique_dates) - 4))
    split_date = pd.Timestamp(unique_dates[split_idx])

    train_df = df[df["date_dt"] < split_date]
    oos_df = df[df["date_dt"] >= split_date]

    regimes_out = {}
    for reg in ("EVENT_KINK", "CLEAN_RICH_SELL", "CLEAN_CHEAP_BUY", "POST_CRUSH_BUY", "FAIR_VOL"):
        reg_train = train_df[train_df["regime"] == reg]
        reg_oos = oos_df[oos_df["regime"] == reg]
        reg_all = df[df["regime"] == reg]
        regimes_out[reg] = {
            "train": _compute_cohort_stats(reg_train),
            "oos": _compute_cohort_stats(reg_oos),
            "all": _compute_cohort_stats(reg_all),
        }

    kink_oos = regimes_out["EVENT_KINK"]["oos"]
    rich_oos = regimes_out["CLEAN_RICH_SELL"]["oos"]
    cheap_oos = regimes_out["CLEAN_CHEAP_BUY"]["oos"]
    crush_oos = regimes_out["POST_CRUSH_BUY"]["oos"]

    # Strict OOS Feedback-Correction Pass/Fail Gates
    g1_pass = (
        kink_oos["n"] >= 200
        and kink_oos["avg_fwd_iv_chg_5d"] <= -25.0
        and kink_oos["crush_rate_8pt_pct"] >= 60.0
    )
    g2_pass = (
        rich_oos["n"] >= 1000
        and rich_oos["iv_overpriced_pct"] >= 75.0
        and rich_oos["in_raw_1s_pct"] >= 75.0
    )
    g3_pass = (
        cheap_oos["n"] >= 1000
        and cheap_oos["iv_overpriced_pct"] <= 48.0
        and cheap_oos["avg_fwd_iv_chg_5d"] >= 3.0
    )
    g4_pass = (
        crush_oos["n"] >= 200
        and crush_oos["avg_fwd_iv_chg_5d"] >= 8.0
    )
    g5_pass = (
        (kink_oos["crush_rate_8pt_pct"] - rich_oos["crush_rate_8pt_pct"]) >= 40.0
        and (rich_oos["iv_overpriced_pct"] - cheap_oos["iv_overpriced_pct"]) >= 30.0
    )

    unit_res = run_forward_variance_unit_tests()
    g6_pass = all(v == "PASS" for v in unit_res.values())

    gates = {
        "G1_EVENT_KINK_VEGA_CRUSH": {
            "passed": bool(g1_pass),
            "detail": f"n={kink_oos['n']}, Avg 5D IV Δ={kink_oos['avg_fwd_iv_chg_5d']:+.1f}% (<= -25%), Crush(-8pt)={kink_oos['crush_rate_8pt_pct']:.1f}% (>= 60%)",
        },
        "G2_CLEAN_RICH_VRP_SELL": {
            "passed": bool(g2_pass),
            "detail": f"n={rich_oos['n']}, IV>RV5={rich_oos['iv_overpriced_pct']:.1f}% (>= 75%), In±1σ={rich_oos['in_raw_1s_pct']:.1f}% (>= 75%)",
        },
        "G3_CLEAN_CHEAP_VRP_BUY": {
            "passed": bool(g3_pass),
            "detail": f"n={cheap_oos['n']}, IV>RV5={cheap_oos['iv_overpriced_pct']:.1f}% (<= 48%), Avg 5D IV Δ={cheap_oos['avg_fwd_iv_chg_5d']:+.1f}% (>= +3%)",
        },
        "G4_POST_CRUSH_RESET": {
            "passed": bool(g4_pass),
            "detail": f"n={crush_oos['n']}, Avg 5D IV Δ={crush_oos['avg_fwd_iv_chg_5d']:+.1f}% (>= +8%)",
        },
        "G5_MONOTONIC_SEPARATION": {
            "passed": bool(g5_pass),
            "detail": f"Kink-vs-CleanRich Crush Spread={kink_oos['crush_rate_8pt_pct'] - rich_oos['crush_rate_8pt_pct']:+.1f}pt (>=40pt), Rich-vs-Cheap IV>RV5 Spread={rich_oos['iv_overpriced_pct'] - cheap_oos['iv_overpriced_pct']:+.1f}pt (>=30pt)",
        },
        "G6_TERM_STRUCTURE_UNIT_TESTS": {
            "passed": bool(g6_pass),
            "detail": ", ".join(f"{k}:{v}" for k, v in unit_res.items()),
        },
    }

    all_passed = all(g["passed"] for g in gates.values())

    proof = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "date_range": {
            "start": pd.Timestamp(unique_dates[0]).strftime("%Y-%m-%d"),
            "end": pd.Timestamp(unique_dates[-1]).strftime("%Y-%m-%d"),
            "unique_dates": int(len(unique_dates)),
        },
        "split_date": split_date.strftime("%Y-%m-%d"),
        "total_samples": int(len(df)),
        "unique_tickers": int(df["ticker"].nunique()),
        "train_samples": int(len(train_df)),
        "oos_samples": int(len(oos_df)),
        "regimes": regimes_out,
        "gates": gates,
        "all_gates_passed": bool(all_passed),
    }

    with open(PROOF_PATH, "w", encoding="utf-8") as f:
        json.dump(proof, f, indent=2)

    print("=" * 78)
    print("WALK-FORWARD EVENT VOLATILITY / KINK / CLEAN VRP BACKTEST REPORT")
    print(f"Dataset: {proof['total_samples']:,} ticker-days ({proof['unique_tickers']:,} tickers) | {proof['date_range']['start']} -> {proof['date_range']['end']}")
    print(f"Walk-Forward Split: Train (< {proof['split_date']}, n={proof['train_samples']:,}) vs OOS Test (>= {proof['split_date']}, n={proof['oos_samples']:,})")
    print("-" * 78)
    for reg in ("EVENT_KINK", "CLEAN_RICH_SELL", "CLEAN_CHEAP_BUY", "POST_CRUSH_BUY", "FAIR_VOL"):
        tr = regimes_out[reg]["train"]
        oo = regimes_out[reg]["oos"]
        print(
            f"{reg:<16} | Train(n={tr['n']:>5}): IV>RV5={tr['iv_overpriced_pct']:>5.1f}% Crush={tr['crush_rate_8pt_pct']:>5.1f}% IVΔ={tr['avg_fwd_iv_chg_5d']:>+6.1f}%"
            f" || OOS(n={oo['n']:>5}): IV>RV5={oo['iv_overpriced_pct']:>5.1f}% In1σ={oo['in_raw_1s_pct']:>5.1f}% Crush={oo['crush_rate_8pt_pct']:>5.1f}% IVΔ={oo['avg_fwd_iv_chg_5d']:>+6.1f}%"
        )
    print("-" * 78)
    for gname, ginfo in gates.items():
        status = "PASS" if ginfo["passed"] else "FAIL"
        print(f"[{status}] {gname}: {ginfo['detail']}")
    print("=" * 78)

    if not all_passed:
        print("ERROR: One or more Walk-Forward OOS gates failed.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
