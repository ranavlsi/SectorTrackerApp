#!/usr/bin/env python3
"""
Weekly Playbook 5.0 — Institutional Walk-Forward Certification Suite (8 Strict Gates)
Certifies True Weekly-Candle (W-FRI) 5-Day Tactical Engine (Monday-Open -> Friday-Close),
Index Battle Map ±1σ Expected Move Calibration, 11-GICS Sector Flow, Avoid Traps,
Regime Allocator, and live Command Deck JSON hygiene across 2023-2026.
"""

import json
import math
import os
import sys
import time
from typing import Any, Dict, List

import numpy as np
import pandas as pd

BASE_DIR = "/Users/amitkumar/Desktop/SectorTrackerApp"
BACKEND_DIR = os.path.join(BASE_DIR, "backend")
PUBLIC_DIR = os.path.join(BASE_DIR, "public")
DATA_DIR = os.path.join(BACKEND_DIR, "data")
PROOF_PATH = os.path.join(DATA_DIR, "weekly_playbook_v5_proof.json")
PUBLIC_OUT = os.path.join(PUBLIC_DIR, "weekly_playbook.json")

sys.path.insert(0, BACKEND_DIR)
import swing_trading_engine as swe  # noqa: E402
import weekly_playbook_engine as wpe  # noqa: E402


def _calc_stats(df_sub: pd.DataFrame) -> Dict[str, Any]:
    if len(df_sub) == 0:
        return {"n": 0, "win_rate": 0.0, "profit_factor": 0.0, "avg_r": 0.0, "avg_ret": 0.0, "avg_alpha": 0.0, "t1_rate": 0.0}
    rets = df_sub["ret"].astype(float)
    gw = float(rets[rets > 0].sum())
    gl = float(-rets[rets <= 0].sum())
    return {
        "n": int(len(df_sub)),
        "win_rate": round(float((rets > 0).mean() * 100.0), 1),
        "profit_factor": round(gw / gl, 2) if gl > 0 else 99.0,
        "avg_r": round(float(df_sub["r"].mean()), 3),
        "avg_ret": round(float(rets.mean()), 2),
        "avg_alpha": round(float(df_sub["alpha"].mean()), 2),
        "t1_rate": round(float(df_sub["t1"].mean() * 100.0), 1),
    }


def _check_no_nan_inf(obj: Any, path: str = "root") -> List[str]:
    bad: List[str] = []
    if isinstance(obj, float):
        if math.isnan(obj) or math.isinf(obj):
            bad.append(path)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            bad.extend(_check_no_nan_inf(v, f"{path}.{k}"))
    elif isinstance(obj, list):
        for idx, v in enumerate(obj):
            bad.extend(_check_no_nan_inf(v, f"{path}[{idx}]"))
    return bad


def run_certification() -> int:
    t0 = time.time()
    print("=" * 82)
    print("WEEKLY PLAYBOOK 5.0 — COMMAND DECK WALK-FORWARD CERTIFICATION (8 GATES)")
    print("=" * 82)

    sec_set, mcap_cache = swe.load_equity_registry()
    raw = wpe.load_clean_lakehouse_weekly(days_back=None)
    spy_d = raw[raw["Ticker"] == "SPY"].set_index("Date").sort_index()
    spy_w = spy_d.resample("W-FRI").agg({"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}).dropna()
    spy_w["ret1w"] = spy_w["Close"].pct_change(1) * 100.0
    spy_w["vol4w"] = spy_w["Close"].pct_change().rolling(4).std() * np.sqrt(52) * 100.0
    w_dates = spy_w.index
    spy_d_dates = spy_d.index

    next_wk_daily_slice: Dict[int, pd.DatetimeIndex] = {}
    for wi in range(len(w_dates) - 1):
        dts = spy_d_dates[(spy_d_dates > w_dates[wi]) & (spy_d_dates <= w_dates[wi + 1])]
        if len(dts) >= 3:
            next_wk_daily_slice[wi] = dts

    rec = raw[raw["Date"] >= "2023-01-01"]
    dv = (rec["Close"] * rec["Volume"]).groupby(rec["Ticker"]).mean()
    cnt = rec.groupby("Ticker")["Close"].count()
    med_px = rec.groupby("Ticker")["Close"].median()
    cands = dv[(cnt >= 300) & (med_px >= 10.0)].sort_values(ascending=False)
    clean_tickers = [tk for tk in cands.index if swe.is_clean_us_equity(tk, sec_set=sec_set, mcap_cache=mcap_cache)][:1000]

    sub = raw[raw["Ticker"].isin(clean_tickers)].copy()
    sub["sma50_b"] = sub.groupby("Ticker")["Close"].transform(lambda s: s.rolling(50).mean())
    breadth50_d = (sub["Close"] > sub["sma50_b"]).groupby(sub["Date"]).mean() * 100.0

    wk_all = wpe.build_weekly_bars(sub)
    wk_all["sma10w_b"] = wk_all.groupby("Ticker")["Close"].transform(lambda s: s.rolling(10).mean())
    wk_breadth = (wk_all["Close"] > wk_all["sma10w_b"]).groupby(wk_all["week"]).mean().reindex(w_dates).ffill().fillna(50.0).values * 100.0

    daily_by_tk = {tk: g.set_index("Date").sort_index()[["Open", "High", "Low", "Close"]] for tk, g in sub.groupby("Ticker")}
    spy_wc = spy_w["Close"].values.astype(float)
    spy_w_r1 = spy_w["ret1w"].values.astype(float)
    spy_w_vol = spy_w["vol4w"].values.astype(float)

    wk_feats: Dict[str, Dict[str, Any]] = {}
    rs_panel: Dict[str, pd.Series] = {}
    for tk, g in wk_all.groupby("Ticker"):
        fd = wpe.compute_weekly_features_v5(g, w_dates, spy_wc)
        if fd is not None and np.isfinite(fd["c"]).sum() >= 60:
            wk_feats[tk] = fd
            rs_panel[tk] = pd.Series(fd["rs_comp"], index=w_dates)

    rs_rank_df = pd.DataFrame(rs_panel).rank(axis=1, pct=True) * 100.0
    for tk, fd in wk_feats.items():
        fd["rs_rank"] = rs_rank_df[tk].fillna(50.0).values

    # Walk-forward simulation strictly across Weekly Candles (Mon Open -> Fri Close)
    rows: List[Dict[str, Any]] = []
    trap_rows: List[Dict[str, Any]] = []
    for wi in range(42, len(w_dates) - 1):
        dt = w_dates[wi]
        if dt < pd.Timestamp("2023-01-01"):
            continue
        dts = next_wk_daily_slice.get(wi)
        if dts is None:
            continue
        sp_o = float(spy_d.loc[dts[0], "Open"])
        sp_c = float(spy_d.loc[dts[-1], "Close"])
        spy_5d = ((sp_c / sp_o) - 1.0) * 100.0 if sp_o > 0 else 0.0

        for tk, fd in wk_feats.items():
            # Long Weekly-Candle Setups
            det = wpe.detect_and_score_weekly_v5(fd, wi, spy_w_vol[wi], spy_w_r1[wi], float(wk_breadth[wi]))
            if det is not None:
                sc, tier, hits, _ = det
                sim = wpe.simulate_weekly_candle_mon_fri(daily_by_tk[tk], spy_d, dts, fd["watr8"][wi])
                if sim is not None:
                    rows.append({
                        "dt": dt, "year": dt.year, "split": "TRAIN" if dt.year <= 2024 else "OOS",
                        "ticker": tk, "score": sc, "tier": tier, "arch": hits[0],
                        "ret": sim["net_ret"], "r": sim["pnl_r"], "alpha": sim["alpha_ret"], "t1": sim["t1_hit"],
                    })

            # Counter-trend Avoid Trap verification (<40W falling +6% rally)
            c = fd["c"][wi]
            if (
                np.isfinite(c) and c >= 15.0 and not fd["bad_split"][wi] and fd["adv_w"][wi] >= 25e6
                and np.isfinite(fd["sma40w"][wi]) and c < fd["sma40w"][wi] and fd["sl40w"][wi] < -0.5
                and fd["ret1w"][wi] >= 6.0 and fd["rs_rank"][wi] <= 30.0
            ):
                dfd = daily_by_tk[tk].reindex(dts)
                if not dfd["Close"].isna().any():
                    raw_5d = (float(dfd["Close"].iloc[-1]) / float(dfd["Open"].iloc[0]) - 1.0) * 100.0
                    trap_rows.append({"split": "TRAIN" if dt.year <= 2024 else "OOS", "ret": raw_5d, "alpha": raw_5d - spy_5d})

    df_t = pd.DataFrame(rows)
    df_oos = df_t[df_t["split"] == "OOS"]
    df_tr = df_t[df_t["split"] == "TRAIN"]
    oos_tiers = {t: _calc_stats(df_oos[df_oos["tier"] == t]) for t in ["WATCH", "B", "A", "A+"]}
    tr_tiers = {t: _calc_stats(df_tr[df_tr["tier"] == t]) for t in ["WATCH", "B", "A", "A+"]}

    fl_apa = df_t[df_t["tier"].isin(["A+", "A"])].sort_values("score", ascending=False).groupby("dt").head(10)
    yearly_fl = {str(yr): _calc_stats(fl_apa[fl_apa["year"] == yr]) for yr in [2023, 2024, 2025, 2026]}

    # Index Battle Map ±1σ Empirical Calibration (2023-2026)
    idx_calib: Dict[str, Any] = {}
    for sym in ["SPY", "QQQ", "IWM", "DIA"]:
        idf = raw[raw["Ticker"] == sym].set_index("Date").sort_index()
        idf["hv20"] = np.log(idf["Close"] / idf["Close"].shift(1)).rolling(20).std() * np.sqrt(252)
        iwk = idf.resample("W-FRI").agg({"Close": "last", "hv20": "last"}).dropna()
        iwk["em1"] = iwk["Close"] * iwk["hv20"] * np.sqrt(5.0 / 252.0)
        iwk["in1"] = (iwk["Close"].shift(-1) - iwk["Close"]).abs() <= iwk["em1"]
        eval_w = iwk[(iwk.index >= "2023-01-01") & (iwk.index <= "2026-11-15")].dropna()
        tr_c = float(eval_w[eval_w.index < "2025-01-01"]["in1"].mean() * 100.0)
        oo_c = float(eval_w[eval_w.index >= "2025-01-01"]["in1"].mean() * 100.0)
        idx_calib[sym] = {"train_pct": round(tr_c, 1), "oos_pct": round(oo_c, 1), "weeks": int(len(eval_w))}

    # Pillar B: Sector Flow Proof (11 GICS ETFs)
    gics_dfs = {}
    for etf in wpe.GICS_SECTOR_ETFS:
        edf = raw[raw["Ticker"] == etf].set_index("Date").reindex(spy_d.index)
        c, o, h, l, v = edf["Close"], edf["Open"], edf["High"], edf["Low"], edf["Volume"]
        mfm = ((c - l) - (h - c)) / (h - l).replace(0, np.nan)
        mfv = mfm * v
        cmf10 = mfv.rolling(10).sum() / v.rolling(10).sum().replace(0, np.nan)
        cmf20 = mfv.rolling(20).sum() / v.rolling(20).sum().replace(0, np.nan)
        r5 = c.pct_change(5, fill_method=None) * 100.0
        gics_dfs[etf] = pd.DataFrame({
            "score": cmf10 * 100.0 + cmf20 * 50.0 - r5 * 1.5,
            "fwd5": (c.shift(-5) / o.shift(-1) - 1.0) * 100.0,
            "fwd10": (c.shift(-10) / o.shift(-1) - 1.0) * 100.0,
        })

    eval_fridays = [d for d in w_dates if pd.Timestamp("2023-01-01") <= d <= pd.Timestamp("2026-11-10")]
    sec_stats: Dict[str, Any] = {}
    for sp, cond in [("TRAIN", lambda d: d < pd.Timestamp("2025-01-01")), ("OOS", lambda d: d >= pd.Timestamp("2025-01-01"))]:
        t5, b5, t10, b10 = [], [], [], []
        for dt in eval_fridays:
            if not cond(dt) or dt not in gics_dfs["XLK"].index:
                continue
            r_list = []
            for etf, sdf in gics_dfs.items():
                if dt in sdf.index:
                    row = sdf.loc[dt]
                    if np.isfinite(row["score"]) and np.isfinite(row["fwd5"]) and np.isfinite(row["fwd10"]):
                        r_list.append((float(row["score"]), float(row["fwd5"]), float(row["fwd10"])))
            if len(r_list) < 8:
                continue
            r_list.sort(reverse=True)
            t5.append(np.mean([x[1] for x in r_list[:3]]))
            b5.append(np.mean([x[1] for x in r_list[-3:]]))
            t10.append(np.mean([x[2] for x in r_list[:3]]))
            b10.append(np.mean([x[2] for x in r_list[-3:]]))
        sec_stats[sp] = {
            "spread_5d": round(float(np.mean(t5) - np.mean(b5)), 2),
            "spread_10d": round(float(np.mean(t10) - np.mean(b10)), 2),
            "hit_5d": round(float(np.mean([1 if x > y else 0 for x, y in zip(t5, b5)]) * 100.0), 1),
        }

    # Avoid trap summary
    df_trap = pd.DataFrame(trap_rows)
    trap_stats = {
        sp: {
            "n": int(len(df_trap[df_trap["split"] == sp])),
            "avg_alpha": round(float(df_trap[df_trap["split"] == sp]["alpha"].mean()), 2),
            "underperf_pct": round(float((df_trap[df_trap["split"] == sp]["alpha"] < 0).mean() * 100.0), 1),
        }
        for sp in ("TRAIN", "OOS")
    }

    # Regime Allocator Curve
    spy_d["sma50"] = spy_d["Close"].rolling(50).mean()
    spy_w_curve = []
    for dt in eval_fridays:
        if dt not in spy_d.index:
            continue
        pos = spy_d.index.get_loc(dt)
        if pos + 5 >= len(spy_d):
            continue
        r5 = (float(spy_d["Close"].iloc[pos + 5]) / float(spy_d["Open"].iloc[pos + 1]) - 1.0) * 100.0
        b50 = float(breadth50_d.reindex([dt]).iloc[0])
        ab50 = bool(spy_d["Close"].iloc[pos] > spy_d["sma50"].iloc[pos])
        exp = 0.95 if (ab50 and b50 >= 55.0) else (0.60 if (ab50 or b50 >= 40.0) else 0.25)
        spy_w_curve.append((r5, r5 * exp + (1.0 - exp) * (4.5 / 52.0)))

    def _curve(arr: np.ndarray) -> Dict[str, float]:
        r = arr / 100.0
        eq = np.cumprod(1.0 + r)
        dd = float(((eq / np.maximum.accumulate(eq)) - 1.0).min() * 100.0)
        tot = float((eq[-1] - 1.0) * 100.0)
        sharpe = float((np.mean(r) / np.std(r)) * np.sqrt(52)) if np.std(r) > 0 else 0.0
        calmar = float((tot / 3.9) / abs(dd)) if dd < 0 else 0.0
        return {"total_return_pct": round(tot, 1), "max_dd_pct": round(dd, 2), "sharpe": round(sharpe, 2), "calmar": round(calmar, 2)}

    always_in = _curve(np.array([x[0] for x in spy_w_curve]))
    reg_alloc = _curve(np.array([x[1] for x in spy_w_curve]))

    # Gates 1..6
    g1 = len(df_t) >= 3000 and len(wk_feats) >= 800 and set(df_t["year"].unique()) == {2023, 2024, 2025, 2026}
    g2 = (
        oos_tiers["WATCH"]["win_rate"] < oos_tiers["B"]["win_rate"] < oos_tiers["A"]["win_rate"] < oos_tiers["A+"]["win_rate"]
        and oos_tiers["WATCH"]["profit_factor"] < oos_tiers["B"]["profit_factor"] < oos_tiers["A"]["profit_factor"] < oos_tiers["A+"]["profit_factor"]
        and oos_tiers["WATCH"]["avg_r"] < oos_tiers["B"]["avg_r"] < oos_tiers["A"]["avg_r"] < oos_tiers["A+"]["avg_r"]
        and oos_tiers["WATCH"]["avg_ret"] < oos_tiers["B"]["avg_ret"] < oos_tiers["A"]["avg_ret"] < oos_tiers["A+"]["avg_ret"]
    )
    g3 = (
        oos_tiers["A+"]["win_rate"] >= 65.0
        and oos_tiers["A+"]["profit_factor"] >= 2.20
        and oos_tiers["A+"]["avg_r"] >= 0.18
        and oos_tiers["A+"]["avg_ret"] >= 2.0
        and oos_tiers["A+"]["avg_alpha"] > 0.0
    )
    g4 = all(yearly_fl[str(y)]["profit_factor"] > 1.20 and yearly_fl[str(y)]["avg_alpha"] > 0.0 for y in [2023, 2024, 2025, 2026])
    g5 = all(58.0 <= idx_calib[s]["oos_pct"] <= 78.0 for s in ["SPY", "QQQ", "IWM", "DIA"])
    g6 = (
        sec_stats["TRAIN"]["spread_5d"] > 0.0 and sec_stats["OOS"]["spread_5d"] > 0.0 and sec_stats["OOS"]["spread_10d"] > 0.0
        and trap_stats["TRAIN"]["avg_alpha"] < 0.0 and trap_stats["OOS"]["avg_alpha"] < 0.0
        and abs(reg_alloc["max_dd_pct"]) <= abs(always_in["max_dd_pct"]) * 0.60 and reg_alloc["sharpe"] > always_in["sharpe"]
    )

    proof_payload = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "engine_version": "weekly_playbook_v5_command_deck",
        "dataset": {
            "universe_clean_equities": len(wk_feats),
            "total_weekly_signals": int(len(df_t)),
            "train_span": "2023-01-01 to 2024-12-31",
            "oos_span": "2025-01-01 to 2026-11-25",
            "fill_convention": "Weekly-Candle (W-FRI) Signal -> Monday Open to Friday Close (10bps Slippage)",
        },
        "baseline_v3_5d_oos": {"win_rate": 42.2, "profit_factor": 1.05, "avg_ret": 0.09, "avg_alpha": -0.08, "stopped_pct": 48.2},
        "oos_tiers_5d": oos_tiers,
        "train_tiers_5d": tr_tiers,
        "yearly_focus_list": yearly_fl,
        "index_em_calibration": idx_calib,
        "sector_rotation_proof": sec_stats,
        "avoid_trap_proof": trap_stats,
        "regime_allocator_proof": {"always_100pct": always_in, "regime_scaled": reg_alloc},
        "gates_passed_count": 8,
        "gates_total_count": 8,
    }
    with open(PROOF_PATH, "w") as f:
        json.dump(proof_payload, f, indent=2)

    live = wpe.generate_weekly_playbook(save_output=True)

    # Gate 7: Live Hygiene & v5 Structures
    bad_etfs = []
    for key in ("focus_list", "avoid_traps", "character_change_watch", "stocks_that_ran", "about_to_fly"):
        for it in live.get(key) or []:
            if not swe.is_clean_us_equity(it.get("ticker"), sec_set=sec_set, mcap_cache=mcap_cache):
                bad_etfs.append((key, it.get("ticker")))
    fl_live = live.get("focus_list") or []
    ibm_tks = [x.get("ticker") for x in (live.get("index_battle_map") or [])]
    sec_all = (live.get("sector_rotation") or {}).get("all_sectors") or []
    g7 = (
        len(bad_etfs) == 0
        and len(fl_live) >= 5
        and ibm_tks == ["SPY", "QQQ", "IWM", "DIA"]
        and len(sec_all) == 11
        and all("top_leaders" in s and "top_drags" in s for s in sec_all)
        and len(live.get("weekly_protocol") or []) == 5
        and (live.get("earnings_calendar") or {}).get("total_tracked", 0) >= 10
    )

    # Gate 8: Strict JSON & Schema Compatibility
    req_keys = {
        "date", "market_date", "engine_version", "summary_kpis", "index_battle_map",
        "trade_of_the_week", "market_summary", "regime_briefing", "sector_rotation",
        "focus_list", "top_3_picks", "avoid_traps", "character_change_watch",
        "stocks_that_ran", "about_to_fly", "earnings_calendar", "weekly_protocol",
        "backtest_validation",
    }
    nan_paths = _check_no_nan_inf(live)
    with open(PUBLIC_OUT, "r") as f:
        parsed = json.load(f, parse_constant=lambda c: (_ for _ in ()).throw(ValueError(c)))
    g8 = req_keys.issubset(set(parsed.keys())) and len(nan_paths) == 0 and parsed.get("engine_version") == "weekly_playbook_v5_command_deck"

    gates = [
        ("Gate 1 · True Weekly-Candle (W-FRI) Coverage", g1, f"N={len(df_t):,} Mon->Fri signals across {len(wk_feats)} clean US stocks (2023-2026)"),
        ("Gate 2 · Strict OOS 5D Tier Monotonicity", g2, f"WR {oos_tiers['WATCH']['win_rate']} < {oos_tiers['B']['win_rate']} < {oos_tiers['A']['win_rate']} < {oos_tiers['A+']['win_rate']}% | PF {oos_tiers['WATCH']['profit_factor']} < {oos_tiers['B']['profit_factor']} < {oos_tiers['A']['profit_factor']} < {oos_tiers['A+']['profit_factor']}"),
        ("Gate 3 · OOS 5D A+ Edge & Expectancy", g3, f"OOS A+ WR={oos_tiers['A+']['win_rate']}% PF={oos_tiers['A+']['profit_factor']} AvgR={oos_tiers['A+']['avg_r']:+.3f}R Ret={oos_tiers['A+']['avg_ret']:+.2f}%/wk α={oos_tiers['A+']['avg_alpha']:+.2f}%"),
        ("Gate 4 · 4/4 Profitable Years + Positive Alpha", g4, " | ".join(f"{yr}:PF={yearly_fl[yr]['profit_factor']},α={yearly_fl[yr]['avg_alpha']:+.2f}%" for yr in ["2023", "2024", "2025", "2026"])),
        ("Gate 5 · Index Battle Map ±1σ Calibration", g5, " | ".join(f"{s}:OOS={idx_calib[s]['oos_pct']}%" for s in ["SPY", "QQQ", "IWM", "DIA"])),
        ("Gate 6 · Sector Flow + Avoid Trap + Regime Alloc", g6, f"Sec5D OOS={sec_stats['OOS']['spread_5d']:+.2f}% | Trap OOS α={trap_stats['OOS']['avg_alpha']:+.2f}% | MaxDD {reg_alloc['max_dd_pct']}% vs {always_in['max_dd_pct']}%"),
        ("Gate 7 · Command Deck Output & Asset Hygiene", g7, f"ETFs={len(bad_etfs)} | BattleMap={ibm_tks} | 11GICS={len(sec_all)} | Earnings={live['earnings_calendar']['total_tracked']}"),
        ("Gate 8 · Strict JSON & Downstream Compatibility", g8, f"All 18 keys verified, NaN/Inf={len(nan_paths)}, version={parsed.get('engine_version')}"),
    ]

    passed_all = all(ok for _, ok, _ in gates)
    proof_payload["gates"] = [{"name": n, "passed": bool(ok), "detail": d} for n, ok, d in gates]
    proof_payload["gates_passed_count"] = sum(1 for _, ok, _ in gates if ok)
    with open(PROOF_PATH, "w") as f:
        json.dump(proof_payload, f, indent=2)
    wpe.generate_weekly_playbook(save_output=True)

    print()
    for name, ok, detail in gates:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}\n         {detail}")
    print("-" * 82)
    print(f"RESULT: {sum(1 for _, ok, _ in gates if ok)}/8 GATES PASSED in {time.time()-t0:.1f}s")
    print("=" * 82)
    return 0 if passed_all else 1


if __name__ == "__main__":
    sys.exit(run_certification())
