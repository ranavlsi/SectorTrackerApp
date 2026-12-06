#!/usr/bin/env python3
"""
Walk-Forward Out-of-Sample Vanna Fuel Tank & Long Profit-Booking Backtest Suite
================================================================================
Zero-lookahead validation across real `options_intelligence.db` x `daily_ohlcv.parquet`:
  1. Uses the exact same deterministic 4-pillar scoring (`_score_vanna_fuel_components` / vectorized equivalent):
       - Put Skew Cushion Remaining (35%)
       - Diffusive VRP / IV Cushion Remaining (30%)
       - Dealer GEX Cushion & Live Vanna Proximity (20%)
       - Put OI Hedge Inventory Retention (15%) minus IV-spike stress penalty
  2. Filters to active long rallies (`5D return >= +1.5%`, `total_vol >= 200`), splits chronologically
     into Train (< 55% date quantile) vs strictly OOS Test (>= 55%), and evaluates forward 5D return,
     SPY-relative excess alpha, win rate vs SPY, and 5D intraday max drawdown.
  3. Asserts Gates G1-G4:
       - G1 (TANK_EMPTY < 25%): OOS danger of profit give-back (`alpha_5d <= -1.5%`, `avg_mdd <= -9.0%`, `deep_dd >= 65%`)
       - G2 (FULL_TANK >= 68%): OOS Vanna tailwind (`alpha_5d >= +0.5%`, `beat_spy >= 52%`)
       - G3 (Monotonic Separation): OOS FULL minus EMPTY alpha spread >= +3.0% + Train & OOS consistency
       - G4 (Unit Tests): Analytical Black-76 Vanna matches finite-difference dDelta/dSigma to < 1%, and
         `compute_vanna_fuel_tank()` distinguishes TANK_EMPTY (< 25%) from FULL_TANK (>= 68%).
  4. Saves structured empirical proof JSON to `backend/data/vanna_fuel_proof.json`.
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
PROOF_PATH = os.path.join(DATA_DIR, "vanna_fuel_proof.json")

if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from vol_surface_engine import b76_greeks, compute_vanna_fuel_tank, _score_vanna_fuel_components


def _bucket_stats(df: pd.DataFrame) -> dict:
    if df.empty:
        return {
            "n": 0,
            "avg_fwd_5d_pct": 0.0,
            "avg_alpha_vs_spy_pct": 0.0,
            "beat_spy_pct": 0.0,
            "avg_mdd_5d_pct": 0.0,
            "deep_dd_5pct_rate": 0.0,
            "avg_fuel_pct": 0.0,
        }
    return {
        "n": int(len(df)),
        "avg_fwd_5d_pct": round(float(df["fwd_ret_5d"].mean()), 2),
        "avg_alpha_vs_spy_pct": round(float(df["alpha_5d"].mean()), 2),
        "beat_spy_pct": round(float((df["alpha_5d"] > 0).mean() * 100.0), 1),
        "avg_mdd_5d_pct": round(float(df["fwd_mdd_5d"].mean()), 2),
        "deep_dd_5pct_rate": round(float((df["fwd_mdd_5d"] <= -5.0).mean() * 100.0), 1),
        "avg_fuel_pct": round(float(df["vanna_fuel_pct"].mean()), 1),
    }


def load_vanna_walkforward_dataset() -> pd.DataFrame:
    if not os.path.exists(DB_PATH):
        raise FileNotFoundError(f"Missing SQLite DB: {DB_PATH}")
    if not os.path.exists(PARQUET_PATH):
        raise FileNotFoundError(f"Missing Parquet file: {PARQUET_PATH}")

    conn = sqlite3.connect(DB_PATH)
    opt = pd.read_sql_query(
        """
        SELECT date, UPPER(ticker) AS ticker, spot_price, atm_iv_30d, skew_25d,
               total_put_oi, total_call_oi, total_vol, net_gex
        FROM options_daily_summary
        WHERE atm_iv_30d IS NOT NULL AND atm_iv_30d > 0.02 AND total_vol >= 200
        ORDER BY ticker, date ASC
        """,
        conn,
    )
    conn.close()

    opt["date_dt"] = pd.to_datetime(opt["date"]).dt.normalize()
    opt["iv"] = np.where(opt["atm_iv_30d"] <= 3.0, opt["atm_iv_30d"] * 100.0, opt["atm_iv_30d"])
    opt = opt.sort_values(["ticker", "date_dt"]).drop_duplicates(subset=["ticker", "date_dt"], keep="last")
    opt["skew"] = opt["skew_25d"].replace(0.0, np.nan)
    opt["skew"] = opt.groupby("ticker")["skew"].ffill().bfill()

    g = opt.groupby("ticker", sort=False)
    opt["skew_max_10d"] = g["skew"].transform(lambda s: s.rolling(10, min_periods=5).max())
    opt["skew_min_15d"] = g["skew"].transform(lambda s: s.rolling(15, min_periods=5).min())
    opt["iv_max_10d"] = g["iv"].transform(lambda s: s.rolling(10, min_periods=5).max())
    opt["iv_min_15d"] = g["iv"].transform(lambda s: s.rolling(15, min_periods=5).min())
    opt["iv_chg_5d"] = g["iv"].transform(lambda s: s - s.shift(5))
    opt["put_oi_chg_5d_pct"] = g["total_put_oi"].transform(
        lambda s: (s - s.shift(5)) / np.maximum(s.shift(5), 10.0) * 100.0
    )

    min_d = (opt["date_dt"].min() - pd.Timedelta(days=45)).strftime("%Y-%m-%d")
    con = duckdb.connect()
    px = con.execute(
        f"""
        SELECT UPPER(Ticker) AS ticker, CAST(Date AS DATE) AS date_dt,
               CAST(Close AS DOUBLE) AS close_px, CAST(Low AS DOUBLE) AS low_px
        FROM '{PARQUET_PATH}'
        WHERE Date >= DATE '{min_d}' AND Close > 0
        ORDER BY ticker, date_dt ASC
        """
    ).df()
    con.close()

    px["date_dt"] = pd.to_datetime(px["date_dt"]).dt.normalize()
    px = px.sort_values(["ticker", "date_dt"]).drop_duplicates(subset=["ticker", "date_dt"], keep="last")

    gp = px.groupby("ticker", sort=False)
    px["ret_5d"] = gp["close_px"].transform(lambda s: (s / s.shift(5) - 1.0) * 100.0)
    px["fwd_ret_5d"] = gp["close_px"].transform(lambda s: (s.shift(-5) / s - 1.0) * 100.0)
    px["fwd_min_low_5d"] = gp["low_px"].transform(lambda s: s.shift(-1).rolling(5, min_periods=5).min().shift(-4))
    px["fwd_mdd_5d"] = (px["fwd_min_low_5d"] / px["close_px"] - 1.0) * 100.0
    px["log_ret"] = gp["close_px"].transform(lambda s: np.log(s / s.shift(1)))
    px["hv_20d"] = gp["log_ret"].transform(lambda s: s.rolling(20, min_periods=15).std() * math.sqrt(252.0) * 100.0)

    spy = px[px["ticker"] == "SPY"][["date_dt", "fwd_ret_5d"]].rename(columns={"fwd_ret_5d": "spy_fwd_5d"})
    df = pd.merge(
        opt,
        px[["ticker", "date_dt", "close_px", "ret_5d", "fwd_ret_5d", "fwd_mdd_5d", "hv_20d"]],
        on=["ticker", "date_dt"],
        how="inner",
    )
    df = pd.merge(df, spy, on="date_dt", how="left")
    df["alpha_5d"] = df["fwd_ret_5d"] - df["spy_fwd_5d"].fillna(0.0)
    df = df.dropna(
        subset=[
            "skew", "skew_max_10d", "skew_min_15d", "iv_max_10d", "iv_min_15d",
            "iv_chg_5d", "ret_5d", "fwd_ret_5d", "fwd_mdd_5d", "hv_20d",
        ]
    ).copy()

    # Identical scoring to _score_vanna_fuel_components (without live node proxy since historical snapshots store daily aggregates)
    skew_span = np.maximum(df["skew_max_10d"] - df["skew_min_15d"], 1.5)
    skew_pos = np.clip((df["skew"] - df["skew_min_15d"]) / skew_span, 0.0, 1.0) * 100.0
    skew_abs = np.clip((df["skew"] + 1.0) / 9.0, 0.0, 1.0) * 100.0
    skew_fuel = 0.55 * skew_pos + 0.45 * skew_abs

    iv_span = np.maximum(df["iv_max_10d"] - df["iv_min_15d"], 3.0)
    iv_pos = np.clip((df["iv"] - df["iv_min_15d"]) / iv_span, 0.0, 1.0) * 100.0
    vrp_fuel = np.clip(((df["iv"] - df["hv_20d"]) + 8.0) / 26.0, 0.0, 1.0) * 100.0
    iv_fuel = 0.40 * iv_pos + 0.60 * vrp_fuel

    gex_fuel = np.where(df["net_gex"] > 0, 80.0, np.where(df["net_gex"] < 0, 20.0, 50.0))
    put_oi_fuel = np.clip((df["put_oi_chg_5d_pct"] + 20.0) / 40.0, 0.0, 1.0) * 100.0
    stress_pen = np.clip((df["iv_chg_5d"] - 6.0) * 3.0, 0.0, 30.0)

    df["vanna_fuel_pct"] = np.clip(
        0.35 * skew_fuel + 0.30 * iv_fuel + 0.20 * gex_fuel + 0.15 * put_oi_fuel - stress_pen,
        0.0,
        100.0,
    )

    conds = [
        df["vanna_fuel_pct"] < 25.0,
        (df["vanna_fuel_pct"] >= 25.0) & (df["vanna_fuel_pct"] < 45.0),
        (df["vanna_fuel_pct"] >= 45.0) & (df["vanna_fuel_pct"] < 68.0),
    ]
    choices = ["TANK_EMPTY", "LOW_FUEL", "HALF_TANK"]
    df["bucket"] = np.select(conds, choices, default="FULL_TANK")
    return df


def run_vanna_unit_tests() -> dict:
    res = {}

    # 1. Exact B76 Analytical Vanna vs Numerical Finite-Difference d(Delta)/d(sigma)
    F, K, T, r, sig = 505.0, 475.0, 30.0 / 365.0, 0.043, 0.22
    df_disc = math.exp(-r * T)
    eps = 1e-4
    for is_call, tag in ((False, "otm_put"), (True, "itm_call")):
        ana = b76_greeks(F, K, T, sig, df_disc, is_call=is_call)
        up = b76_greeks(F, K, T, sig + eps, df_disc, is_call=is_call)
        dn = b76_greeks(F, K, T, sig - eps, df_disc, is_call=is_call)
        fd_vanna = (up["delta"] - dn["delta"]) / (2.0 * eps)
        rel_err = abs(ana["vanna"] - fd_vanna) / max(abs(fd_vanna), 1e-6)
        assert rel_err < 0.005, f"Analytical vanna mismatch ({tag}): ana={ana['vanna']}, fd={fd_vanna}, rel={rel_err}"
        res[f"b76_vanna_fd_{tag}"] = "PASS"

    # 2. TANK_EMPTY vs FULL_TANK fixture differentiation
    empty_series = [
        {"date": "2026-11-10", "spot": 100.0, "atm_iv_30d": 36.0, "skew_25d": 8.0, "hv_10d": 28.0, "put_oi": 10000, "net_gex": 5e6},
        {"date": "2026-11-11", "spot": 101.0, "atm_iv_30d": 33.0, "skew_25d": 6.5, "hv_10d": 28.0, "put_oi": 9500, "net_gex": 4e6},
        {"date": "2026-11-12", "spot": 103.0, "atm_iv_30d": 29.0, "skew_25d": 4.2, "hv_10d": 28.0, "put_oi": 8500, "net_gex": 1e6},
        {"date": "2026-11-13", "spot": 105.0, "atm_iv_30d": 25.0, "skew_25d": 2.1, "hv_10d": 28.0, "put_oi": 7200, "net_gex": -2e6},
        {"date": "2026-11-14", "spot": 107.0, "atm_iv_30d": 21.0, "skew_25d": 0.4, "hv_10d": 28.0, "put_oi": 6200, "net_gex": -5e6},
        {"date": "2026-11-17", "spot": 109.0, "atm_iv_30d": 18.0, "skew_25d": -0.8, "hv_10d": 28.0, "put_oi": 5400, "net_gex": -8e6},
    ]
    empty_surface = [
        {"dte": 30, "strike": 82.0, "iv": 20.0, "fit_iv": 20.0, "oi": 5000, "type": "otm_put"},  # far deep OTM left behind
    ]
    vf_empty = compute_vanna_fuel_tank(
        spot=109.0,
        surface_data=empty_surface,
        daily_series=empty_series,
        desk_metrics={"atm_iv_30d": 18.0, "realized_hv_30d": 28.0, "skew_spread": -0.8},
    )
    assert vf_empty["regime"] == "TANK_EMPTY" and vf_empty["fuel_pct"] < 25.0, f"Expected TANK_EMPTY: {vf_empty}"
    assert "BOOK PROFITS" in vf_empty["badge"] or "CLOSE" in vf_empty["long_action"], f"Expected book profit directive: {vf_empty}"
    res["fixture_tank_empty"] = "PASS"

    full_series = [
        {"date": "2026-11-10", "spot": 100.0, "atm_iv_30d": 24.0, "skew_25d": 3.0, "hv_10d": 18.0, "put_oi": 8000, "net_gex": 3e6},
        {"date": "2026-11-11", "spot": 99.5, "atm_iv_30d": 25.0, "skew_25d": 4.2, "hv_10d": 18.0, "put_oi": 8800, "net_gex": 4e6},
        {"date": "2026-11-12", "spot": 100.2, "atm_iv_30d": 26.5, "skew_25d": 5.5, "hv_10d": 18.0, "put_oi": 9600, "net_gex": 6e6},
        {"date": "2026-11-13", "spot": 101.0, "atm_iv_30d": 27.5, "skew_25d": 6.8, "hv_10d": 18.0, "put_oi": 10500, "net_gex": 8e6},
        {"date": "2026-11-14", "spot": 102.0, "atm_iv_30d": 28.0, "skew_25d": 7.6, "hv_10d": 18.0, "put_oi": 11500, "net_gex": 10e6},
        {"date": "2026-11-17", "spot": 103.0, "atm_iv_30d": 28.5, "skew_25d": 8.4, "hv_10d": 18.0, "put_oi": 12500, "net_gex": 12e6},
    ]
    full_surface = [
        {"dte": 28, "strike": 98.0, "iv": 32.0, "fit_iv": 32.0, "oi": 12000, "type": "otm_put"},
        {"dte": 42, "strike": 95.0, "iv": 34.0, "fit_iv": 34.0, "oi": 9000, "type": "otm_put"},
    ]
    vf_full = compute_vanna_fuel_tank(
        spot=103.0,
        surface_data=full_surface,
        daily_series=full_series,
        desk_metrics={"atm_iv_30d": 28.5, "realized_hv_30d": 18.0, "skew_spread": 8.4},
    )
    assert vf_full["regime"] == "FULL_TANK" and vf_full["fuel_pct"] >= 68.0, f"Expected FULL_TANK: {vf_full}"
    assert vf_full["live_vanna"]["active_put_vex_1v_m"] > 0.0, "Expected positive nearby Put VEX"
    res["fixture_full_tank"] = "PASS"

    return res


def main() -> int:
    df = load_vanna_walkforward_dataset()
    rallies = df[df["ret_5d"] >= 1.5].copy()
    dates = sorted(rallies["date_dt"].unique())
    if len(dates) < 10:
        raise RuntimeError(f"Insufficient rally dates for Walk-Forward split: {len(dates)}")

    split_idx = max(4, min(int(len(dates) * 0.55), len(dates) - 4))
    split_date = pd.Timestamp(dates[split_idx])
    train_r = rallies[rallies["date_dt"] < split_date]
    oos_r = rallies[rallies["date_dt"] >= split_date]

    buckets_out = {}
    for b in ("TANK_EMPTY", "LOW_FUEL", "HALF_TANK", "FULL_TANK"):
        buckets_out[b] = {
            "train": _bucket_stats(train_r[train_r["bucket"] == b]),
            "oos": _bucket_stats(oos_r[oos_r["bucket"] == b]),
            "all": _bucket_stats(rallies[rallies["bucket"] == b]),
        }

    emp_oos = buckets_out["TANK_EMPTY"]["oos"]
    low_oos = buckets_out["LOW_FUEL"]["oos"]
    half_oos = buckets_out["HALF_TANK"]["oos"]
    full_oos = buckets_out["FULL_TANK"]["oos"]

    emp_tr = buckets_out["TANK_EMPTY"]["train"]
    low_tr = buckets_out["LOW_FUEL"]["train"]
    half_tr = buckets_out["HALF_TANK"]["train"]

    g1_pass = (
        emp_oos["n"] >= 200
        and emp_oos["avg_alpha_vs_spy_pct"] <= -1.5
        and emp_oos["avg_mdd_5d_pct"] <= -9.0
        and emp_oos["deep_dd_5pct_rate"] >= 65.0
    )
    g2_pass = (
        full_oos["n"] >= 100
        and full_oos["avg_alpha_vs_spy_pct"] >= 0.5
        and full_oos["beat_spy_pct"] >= 52.0
    )
    alpha_spread = round(full_oos["avg_alpha_vs_spy_pct"] - emp_oos["avg_alpha_vs_spy_pct"], 2)
    g3_pass = (
        alpha_spread >= 3.0
        and (emp_oos["avg_alpha_vs_spy_pct"] < low_oos["avg_alpha_vs_spy_pct"])
        and (emp_oos["avg_alpha_vs_spy_pct"] < half_oos["avg_alpha_vs_spy_pct"])
        and (emp_tr["avg_alpha_vs_spy_pct"] < low_tr["avg_alpha_vs_spy_pct"])
        and (emp_tr["avg_alpha_vs_spy_pct"] < half_tr["avg_alpha_vs_spy_pct"])
    )

    unit_res = run_vanna_unit_tests()
    g4_pass = all(v == "PASS" for v in unit_res.values())

    gates = {
        "G1_TANK_EMPTY_RISK": {
            "passed": bool(g1_pass),
            "detail": f"n={emp_oos['n']}, OOS AlphaVsSPY={emp_oos['avg_alpha_vs_spy_pct']:+.2f}% (<= -1.5%), AvgMDD5D={emp_oos['avg_mdd_5d_pct']:+.2f}% (<= -9%), DD<=-5%={emp_oos['deep_dd_5pct_rate']:.1f}%",
        },
        "G2_FULL_TANK_TAILWIND": {
            "passed": bool(g2_pass),
            "detail": f"n={full_oos['n']}, OOS AlphaVsSPY={full_oos['avg_alpha_vs_spy_pct']:+.2f}% (>= +0.5%), BeatSPY={full_oos['beat_spy_pct']:.1f}% (>= 52%)",
        },
        "G3_MONOTONIC_SEPARATION": {
            "passed": bool(g3_pass),
            "detail": f"OOS FULL vs EMPTY Alpha Spread={alpha_spread:+.2f}% (>= +3.0%) & TANK_EMPTY lags LOW/HALF in both Train & OOS",
        },
        "G4_B76_VANNA_UNIT_TESTS": {
            "passed": bool(g4_pass),
            "detail": ", ".join(f"{k}:{v}" for k, v in unit_res.items()),
        },
    }

    all_passed = all(g["passed"] for g in gates.values())
    proof = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "date_range": {
            "start": pd.Timestamp(dates[0]).strftime("%Y-%m-%d"),
            "end": pd.Timestamp(dates[-1]).strftime("%Y-%m-%d"),
            "unique_dates": int(len(dates)),
        },
        "split_date": split_date.strftime("%Y-%m-%d"),
        "total_rally_samples": int(len(rallies)),
        "train_samples": int(len(train_r)),
        "oos_samples": int(len(oos_r)),
        "buckets": buckets_out,
        "gates": gates,
        "all_gates_passed": bool(all_passed),
    }
    with open(PROOF_PATH, "w", encoding="utf-8") as f:
        json.dump(proof, f, indent=2)

    print("=" * 84)
    print("WALK-FORWARD VANNA FUEL TANK & LONG PROFIT-BOOKING BACKTEST REPORT")
    print(f"Active Rallies (5D >= +1.5%): {proof['total_rally_samples']:,} | Split: Train (< {proof['split_date']}, n={proof['train_samples']:,}) vs OOS (n={proof['oos_samples']:,})")
    print("-" * 84)
    for b in ("TANK_EMPTY", "LOW_FUEL", "HALF_TANK", "FULL_TANK"):
        tr = buckets_out[b]["train"]
        oo = buckets_out[b]["oos"]
        print(
            f"{b:<12} | Train(n={tr['n']:>4}): αVsSPY={tr['avg_alpha_vs_spy_pct']:>+6.2f}% MDD={tr['avg_mdd_5d_pct']:>+6.2f}%"
            f" || OOS(n={oo['n']:>4}): Fwd5D={oo['avg_fwd_5d_pct']:>+6.2f}% αVsSPY={oo['avg_alpha_vs_spy_pct']:>+6.2f}% BeatSPY={oo['beat_spy_pct']:>5.1f}% MDD={oo['avg_mdd_5d_pct']:>+6.2f}% DD<=-5%={oo['deep_dd_5pct_rate']:>5.1f}%"
        )
    print("-" * 84)
    for gname, ginfo in gates.items():
        print(f"[{'PASS' if ginfo['passed'] else 'FAIL'}] {gname}: {ginfo['detail']}")
    print("=" * 84)

    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
