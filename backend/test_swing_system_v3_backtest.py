#!/usr/bin/env python3
"""
Walk-Forward Institutional Backtest & 8-Gate Certification Suite
for 1-3W Swing System 3.0 (backend/swing_trading_engine.py).

Tests the EXACT production detector, 5-pillar scorer, equity universe filter,
and ATR exit simulator across 1,000 pure US equities (2023-2026) with:
  - Strict TRAIN (2023-2024) vs UNTOUCHED OOS (2025-2026) temporal split
  - Next-day Open execution + 5bps slippage each way + gap-aware stop execution
  - Persists empirical walk-forward proof to backend/data/swing_v3_backtest_proof.json
  - Regenerates and validates live public/swing_trading_setups.json against 8 strict gates
"""

import os
import sys
import json
import math
import time
import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from swing_trading_engine import (
    LAKEHOUSE_PATH,
    PROOF_PATH,
    PUBLIC_OUTPUT_PATH,
    BAD_ETFS,
    load_equity_registry,
    load_json_safe,
    is_clean_us_equity,
    compute_indicators_v3,
    detect_swing_archetypes_v3,
    compute_swing_score_v3,
    simulate_swing_trade_v3,
    scan_swing_setups,
)


def _calc_metrics(sub: pd.DataFrame) -> dict:
    if len(sub) == 0:
        return {'n': 0, 'win_rate': 0.0, 'avg_r': 0.0, 'profit_factor': 0.0, 'avg_pct': 0.0, 'alpha_pct': 0.0}
    w = float(sub[sub['pnl_r'] > 0]['pnl_r'].sum())
    l = float(abs(sub[sub['pnl_r'] <= 0]['pnl_r'].sum()))
    pf = round(w / max(1e-9, l), 2) if l > 0 else 99.0
    return {
        'n': int(len(sub)),
        'win_rate': round(float((sub['pnl_r'] > 0).mean() * 100.0), 1),
        'avg_r': round(float(sub['pnl_r'].mean()), 3),
        'profit_factor': pf,
        'avg_pct': round(float(sub['pct_ret'].mean()), 2),
        'alpha_pct': round(float(sub['alpha_ret'].mean()), 2),
    }


def run_walk_forward_backtest() -> dict:
    t0 = time.time()
    sec_set, mcap_cache = load_equity_registry()
    rs_raw = load_json_safe('rs_scanner_results.json')
    rs_map = {str(it['ticker']).upper(): it for it in (rs_raw.get('results') or []) if isinstance(it, dict) and it.get('ticker')}

    con = duckdb.connect()
    top_df = con.query(f"""
        SELECT Ticker, AVG(Close * Volume) AS adv, COUNT(*) AS n
        FROM read_parquet('{LAKEHOUSE_PATH}')
        WHERE Close >= 10 AND Volume >= 300000
        GROUP BY Ticker
        HAVING n >= 450 AND adv >= 8000000
        ORDER BY adv DESC
        LIMIT 1350
    """).df()
    tickers = [t for t in top_df['Ticker'].tolist() if is_clean_us_equity(t, sec_set, mcap_cache, rs_map)][:1000]
    t_list = "', '".join(['SPY'] + tickers)
    raw = con.query(f"""
        SELECT Date, Ticker, Open, High, Low, Close, Volume
        FROM read_parquet('{LAKEHOUSE_PATH}')
        WHERE Ticker IN ('{t_list}')
        ORDER BY Ticker, Date
    """).df()
    raw['Date'] = pd.to_datetime(raw['Date']).dt.normalize()
    raw = raw.drop_duplicates(subset=['Ticker', 'Date'], keep='last')

    spy_raw = raw[raw['Ticker'] == 'SPY'].sort_values('Date').set_index('Date')
    spy_df = pd.DataFrame({
        'Close': spy_raw['Close'].astype(float),
        'sma20': spy_raw['Close'].rolling(20).mean(),
        'ret5': spy_raw['Close'].pct_change(5),
        'ret30': spy_raw['Close'].pct_change(30),
        'vol20': spy_raw['Close'].pct_change().rolling(20).std() * np.sqrt(252) * 100.0,
    })

    stock_data = {}
    breadth_parts = []
    rs_parts = []
    for sym, grp in raw.groupby('Ticker'):
        if sym == 'SPY' or len(grp) < 265:
            continue
        sd = compute_indicators_v3(grp, spy_df)
        stock_data[sym] = sd
        breadth_parts.append(pd.DataFrame({'Date': sd['dt'], 'above50': (sd['c'] > sd['sma50']).astype(float)}))
        rs_parts.append(pd.DataFrame({'Date': sd['dt'], 'Ticker': sym, 'rs_comp': sd['rs_comp']}))

    bdf = pd.concat(breadth_parts).groupby('Date')['above50'].mean() * 100.0
    rs_all = pd.concat(rs_parts)
    rs_all['rs_rank'] = rs_all.groupby('Date')['rs_comp'].rank(pct=True) * 100.0
    rs_lookup = {sym: g.set_index('Date')['rs_rank'] for sym, g in rs_all.groupby('Ticker')}
    for sym, sd in stock_data.items():
        sd['rs_rank'] = rs_lookup[sym].reindex(sd['dt']).ffill().fillna(50.0).values
        sd['breadth50'] = bdf.reindex(sd['dt']).ffill().fillna(50.0).values

    recs = []
    for sym, sd in stock_data.items():
        n = len(sd['c'])
        last_exit = -1
        for i in range(255, n - 18):
            if i <= last_exit:
                continue
            hits = detect_swing_archetypes_v3(sd, i)
            if not hits:
                continue
            out = simulate_swing_trade_v3(sd, i)
            if not out:
                continue
            pnl_r, pct_ret, alpha_ret, t1h, rsn, ex = out
            c = float(sd['c'][i]); a = float(sd['atr14'][i])
            d52 = ((float(sd['hi252'][i]) - c) / max(0.01, float(sd['hi252'][i]))) * 100.0
            feat = {
                'primary': hits[0], 'n_arch': len(hits),
                'atr_pct': (a / c) * 100.0, 'd52': d52,
                'bb_pos': float(sd['bb_pos'][i]), 'rsi5': float(sd['rsi5'][i]),
                'ext21': (c - float(sd['ema21'][i])) / a, 'rs_rank': float(sd['rs_rank'][i]),
                'spy_vol': float(sd['spy_vol'][i]), 'spy_ret5': float(sd['spy_ret5'][i]) * 100.0,
                'breadth50': float(sd['breadth50'][i]),
            }
            score, tier, _ = compute_swing_score_v3(feat)
            yr = int(sd['dt'].iloc[i].year)
            recs.append({
                'ticker': sym, 'year': yr, 'is_oos': int(yr >= 2025),
                'primary': hits[0], 'score': score, 'tier': tier,
                'pnl_r': pnl_r, 'pct_ret': pct_ret, 'alpha_ret': alpha_ret, 't1h': t1h, 'rsn': rsn,
            })
            last_exit = ex

    rdf = pd.DataFrame(recs)
    tr = rdf[rdf['is_oos'] == 0]
    oo = rdf[rdf['is_oos'] == 1]

    tiers_out = []
    for tier_lbl, tr_sub, oo_sub in [
        ('WATCH (<56)', tr[tr['tier'] == 'WATCH'], oo[oo['tier'] == 'WATCH']),
        ('B (56-67.9)', tr[tr['tier'] == 'B'], oo[oo['tier'] == 'B']),
        ('A (68-77.9)', tr[tr['tier'] == 'A'], oo[oo['tier'] == 'A']),
        ('A+ (78-99)', tr[tr['tier'] == 'A+'], oo[oo['tier'] == 'A+']),
    ]:
        tiers_out.append({'tier': tier_lbl, 'train': _calc_metrics(tr_sub), 'oos': _calc_metrics(oo_sub)})

    aplus_yearly = {}
    actionable_yearly = {}
    for yr in sorted(rdf['year'].unique()):
        aplus_yearly[str(yr)] = _calc_metrics(rdf[(rdf['year'] == yr) & (rdf['score'] >= 78.0)])
        actionable_yearly[str(yr)] = _calc_metrics(rdf[(rdf['year'] == yr) & (rdf['score'] >= 68.0)])

    proof = {
        'model_version': 'swing_v3_0_walkforward',
        'universe_equities': len(stock_data),
        'date_range': f"{str(spy_raw.index.min().date())} -> {str(spy_raw.index.max().date())}",
        'train_period': '2023-01-01 -> 2024-12-31',
        'oos_period': '2025-01-01 -> 2026-11-25',
        'execution_assumptions': 'Next-day Open + 5bps slippage each way, 2.4x ATR stop, 1.75x ATR T1 (50%) -> -0.45x ATR cushion, 3.6x ATR T2, 15D max hold',
        'total_simulated_trades': int(len(rdf)),
        'v2_baseline': {'win_rate': 42.2, 'avg_r': 0.076, 'profit_factor': 1.12, 'yr_2026_pf': 0.91},
        'tiers': tiers_out,
        'aplus_oos': _calc_metrics(oo[oo['score'] >= 78.0]),
        'actionable_oos': _calc_metrics(oo[oo['score'] >= 68.0]),
        'aplus_yearly': aplus_yearly,
        'actionable_yearly': actionable_yearly,
        'runtime_sec': round(time.time() - t0, 2),
    }

    with open(PROOF_PATH, 'w') as f:
        json.dump(proof, f, indent=2, allow_nan=False)
    return proof


def run_certification():
    print("=================================================================")
    print("1-3W SWING SYSTEM 3.0 — 8-GATE WALK-FORWARD CERTIFICATION SUITE")
    print("=================================================================")
    proof = run_walk_forward_backtest()
    print(f"Simulated {proof['total_simulated_trades']} trades across {proof['universe_equities']} equities in {proof['runtime_sec']}s\n")
    for t in proof['tiers']:
        tr_m, oo_m = t['train'], t['oos']
        print(f"  {t['tier']:12s} | TR: n={tr_m['n']:4d} WR={tr_m['win_rate']:5.1f}% AvgR={tr_m['avg_r']:+.3f}R PF={tr_m['profit_factor']:4.2f} Alpha={tr_m['alpha_pct']:+.2f}% || "
              f"OOS: n={oo_m['n']:4d} WR={oo_m['win_rate']:5.1f}% AvgR={oo_m['avg_r']:+.3f}R PF={oo_m['profit_factor']:4.2f} Alpha={oo_m['alpha_pct']:+.2f}%")

    print("\nYearly A+ (>=78):")
    for yr, m in proof['aplus_yearly'].items():
        print(f"  {yr}: n={m['n']:3d} WR={m['win_rate']:5.1f}% AvgR={m['avg_r']:+.3f}R PF={m['profit_factor']:4.2f} Avg%={m['avg_pct']:+.2f}% Alpha={m['alpha_pct']:+.2f}%")

    print("\nRunning live scan_swing_setups(fetch_live=False)...")
    payload = scan_swing_setups(fetch_live=False)

    gates = []
    # Gate 1: Strict OOS Tier Monotonicity
    o_wrs = [t['oos']['win_rate'] for t in proof['tiers']]
    o_avgr = [t['oos']['avg_r'] for t in proof['tiers']]
    o_pfs = [t['oos']['profit_factor'] for t in proof['tiers']]
    g1 = (o_wrs == sorted(o_wrs)) and (o_avgr == sorted(o_avgr)) and (o_pfs == sorted(o_pfs))
    gates.append(('Gate 1: Strict OOS Tier Monotonicity (WATCH < B < A < A+)', g1, f"WR={o_wrs}, AvgR={o_avgr}, PF={o_pfs}"))

    # Gate 2: A+ OOS Institutional Hurdle
    ap = proof['aplus_oos']
    g2 = (ap['win_rate'] >= 65.0 and ap['profit_factor'] >= 2.00 and ap['avg_r'] >= 0.25 and ap['alpha_pct'] >= 1.0)
    gates.append(('Gate 2: A+ OOS Hurdle (WR>=65%, PF>=2.0, AvgR>=+0.25R, Alpha>=+1.0%)', g2, str(ap)))

    # Gate 3: A & A+ Actionable OOS Hurdle
    act = proof['actionable_oos']
    g3 = (act['win_rate'] >= 60.0 and act['profit_factor'] >= 1.45 and act['alpha_pct'] > 0.0)
    gates.append(('Gate 3: A & A+ Actionable OOS Hurdle (WR>=60%, PF>=1.45, Alpha>0%)', g3, str(act)))

    # Gate 4: 4/4 Profitable Years (2023, 2024, 2025, 2026) for A+ & Actionable
    ap_yrs_ok = all(m['avg_r'] > 0 and m['profit_factor'] >= 1.40 and m['win_rate'] >= 60.0 and m['alpha_pct'] > 0 for m in proof['aplus_yearly'].values())
    act_yrs_ok = all(m['avg_r'] > 0 and m['profit_factor'] >= 1.35 and m['win_rate'] >= 60.0 and m['alpha_pct'] > 0 for m in proof['actionable_yearly'].values())
    g4 = ap_yrs_ok and act_yrs_ok and len(proof['aplus_yearly']) >= 4
    gates.append(('Gate 4: Zero Losing Years (4/4 Positive AvgR, PF>=1.35, WR>=60%, Alpha>0)', g4, f"A+ yrs={list(proof['aplus_yearly'].keys())}"))

    # Gate 5: Massive Out-of-Sample Lift vs v2.0 Baseline
    g5 = (ap['win_rate'] > proof['v2_baseline']['win_rate'] + 20.0) and (proof['aplus_yearly'].get('2026', {}).get('profit_factor', 0) > 2.0)
    gates.append(('Gate 5: Massive OOS Lift vs v2.0 Baseline (2026 PF 0.91 -> >2.0)', g5, f"2026 PF={proof['aplus_yearly'].get('2026', {}).get('profit_factor')}"))

    # Gate 6: Clean Equity Universe, Zero ETFs/Distorted Splits, Zero Fabricated Options
    setups = payload.get('setups') or []
    bad_etf_hits = [s['ticker'] for s in setups if s['ticker'] in BAD_ETFS]
    split_hits = [s['ticker'] for s in setups if (s.get('volatility_intel') or {}).get('hv_10d', 0) > 180.0]
    fake_opt_hits = [s['ticker'] for s in setups if (not (s.get('options_intel') or {}).get('has_live_options')) and 'Bullish' in str((s.get('options_intel') or {}).get('flow_badge', ''))]
    g6 = (len(setups) > 0 and len(bad_etf_hits) == 0 and len(split_hits) == 0 and len(fake_opt_hits) == 0)
    gates.append(('Gate 6: Pure Equity Hygiene & Honest Options (0 ETFs, 0 Splits, 0 Fake Calls)', g6, f"n={len(setups)}, etf={bad_etf_hits}, split={split_hits}, fake_opt={fake_opt_hits}"))

    # Gate 7: Authentic 9-Section Checklist Invariant (Never PASS/A/A+ on Failed Gate)
    invalid_chk = [
        (s['ticker'], c['id'], c['grade'])
        for s in setups
        for c in (s.get('legacy_checklist') or [])
        if (not c['passed']) and c['grade'] in ('PASS', 'A', 'A+')
    ]
    wrong_cnt = [s['ticker'] for s in setups if len(s.get('legacy_checklist') or []) != 9]
    g7 = (len(invalid_chk) == 0 and len(wrong_cnt) == 0)
    gates.append(('Gate 7: Real 9-Section Checklist (0 False PASS/A on Failed Veto)', g7, f"invalid={invalid_chk}, wrong_cnt={wrong_cnt}"))

    # Gate 8: Schema Integrity, Strict JSON & Meaningful Score Dispersion
    scores = [s['score'] for s in setups] if setups else [0]
    spread_pts = max(scores) - min(scores)
    all_setups = payload.get('all_setups') or []
    has_tp = all(isinstance(x.get('trade_plan'), dict) and x.get('name') for x in all_setups)
    with open(PUBLIC_OUTPUT_PATH, 'r') as f:
        raw_txt = f.read()
    no_nan = ('NaN' not in raw_txt) and ('Infinity' not in raw_txt)
    g8 = (len(all_setups) == len(setups) and has_tp and no_nan and spread_pts >= 20.0 and payload.get('backtest_validation') is not None)
    gates.append(('Gate 8: Downstream Compatibility (all_setups), Strict JSON & Dispersion >=20pts', g8, f"spread={spread_pts:.1f} ({min(scores)}..{max(scores)})"))

    print("\n=== CERTIFICATION SUMMARY ===")
    passed = 0
    for name, ok, detail in gates:
        status = "PASS" if ok else "FAIL"
        if ok:
            passed += 1
        print(f"  [{status}] {name} :: {detail}")

    print(f"\nRESULT: {passed}/{len(gates)} GATES PASSED")
    if passed != len(gates):
        sys.exit(1)


if __name__ == '__main__':
    run_certification()
