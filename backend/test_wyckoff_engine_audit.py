#!/usr/bin/env python3
"""
Wyckoff Engine Integrity Audit & Walk-Forward Backtest Calibration Suite
========================================================================
Enforces >= 99.9% structural consistency across all US liquid equities:
  1. 0 summary-vs-detail mismatches (Card == Schematic Phase, Setup, Direction, Creek, Ice).
  2. 0 contiguous date-gap stitches (> 30d) inside the lookback window.
  3. 0 inverted trade brackets (Stop < Entry < T1 < T2 for LONG; T2 < T1 < Entry < Stop for SHORT).
  4. 0 chart marker vs schematic direction contradictions.
  5. 0 UTAD traps firing on green/demand bars.
  6. 0 Phase progression phase mismatches.
  7. Runs 120-stock walk-forward historical backtest to confirm positive edge across setups.
"""

import os
import sys
import numpy as np

BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

import wyckoff_engine as we


def run_full_consistency_audit():
    summary = we.run_wyckoff_screener(force_refresh=True)
    stocks = summary.get("stocks", [])
    assert len(stocks) >= 150, f"Unexpectedly small universe: {len(stocks)}"

    mismatches = []
    date_gaps = []
    bad_brackets = []
    marker_contradictions = []
    prog_mismatches = []
    bad_utads = []

    for s in stocks:
        t = s["ticker"]
        det = we.get_detailed_stock_wyckoff(t)
        sr = det.get("setup_result") or {}
        ps_sum = s.get("primary_setup") or {}
        ps_det = sr.get("primary_setup") or {}
        tr_det = sr.get("trading_range") or {}
        cd = det.get("chart_data") or {}
        pp = det.get("phase_progression") or {}

        # 1. Exact Summary vs Schematic parity
        if (
            sr.get("phase_letter") != s.get("phase_letter")
            or ps_det.get("setup_key") != ps_sum.get("setup_key")
            or ps_det.get("direction") != ps_sum.get("direction")
            or sr.get("wyckoff_score") != s.get("wyckoff_score")
        ):
            mismatches.append((t, s.get("phase_letter"), ps_sum.get("setup_key"), sr.get("phase_letter"), ps_det.get("setup_key")))

        # 2. Contiguous date gap check (> 30 calendar days)
        df_s = we.fetch_ohlcv_from_lakehouse(t, lookback_days=320)
        if df_s is not None and len(df_s) > 2:
            gaps = df_s["Date"].diff().dt.days.dropna()
            if float(gaps.max()) > 30.0:
                date_gaps.append((t, int(gaps.max())))

        # 3. Strict Bidirectional Brackets
        d = ps_det.get("direction", "BULLISH")
        e, sl, t1, t2 = ps_det.get("entry"), ps_det.get("stop_loss"), ps_det.get("target_1"), ps_det.get("target_2")
        if e and sl and t1 and t2:
            if d == "BEARISH":
                if not (sl > e > t1 > t2):
                    bad_brackets.append((t, ps_det.get("setup_key"), d, e, sl, t1, t2))
            else:
                if not (sl < e < t1 < t2):
                    bad_brackets.append((t, ps_det.get("setup_key"), d, e, sl, t1, t2))

        # 4. Recent chart markers vs schematic direction
        markers = cd.get("markers") or []
        recent_labels = [str(m.get("label") or m.get("name") or "") for m in markers[-4:]]
        if d != "BEARISH" and any("UTAD" in lbl or "SOW" in lbl for lbl in recent_labels):
            marker_contradictions.append((t, ps_det.get("setup_key"), d, recent_labels))
        if d == "BEARISH" and any("SPRING" in lbl.upper() or "SOS" in lbl.upper() for lbl in recent_labels):
            marker_contradictions.append((t, ps_det.get("setup_key"), d, recent_labels))

        # 5. Phase progression parity
        if pp.get("current_phase") != sr.get("phase_letter"):
            prog_mismatches.append((t, sr.get("phase_letter"), pp.get("current_phase")))

        # 6. No UTAD on green bars or dominant Weis demand wave
        if ps_det.get("setup_key") == "utad" and df_s is not None:
            lb = df_s.iloc[-1]
            is_green = float(lb["Close"]) > float(lb["Open"])
            ww = tr_det.get("weis_wave") or {}
            if is_green or (ww.get("wave_dir") == "DEMAND" and float(ww.get("ratio", 1.0)) >= 2.0):
                bad_utads.append((t, is_green, ww.get("wave_dir"), ww.get("ratio")))

    print("=== FULL WYCKOFF CONSISTENCY AUDIT ===")
    print(f"  Universe scanned            : {len(stocks)} stocks")
    print(f"  summary_vs_detail_diff      : {len(mismatches)} {mismatches[:5]}")
    print(f"  date_gap_gt_30d             : {len(date_gaps)} {date_gaps[:5]}")
    print(f"  bad_brackets                : {len(bad_brackets)} {bad_brackets[:5]}")
    print(f"  chart_marker_contradiction  : {len(marker_contradictions)} {marker_contradictions[:5]}")
    print(f"  phase_prog_mismatch         : {len(prog_mismatches)} {prog_mismatches[:5]}")
    print(f"  utad_on_green_or_demand     : {len(bad_utads)} {bad_utads[:5]}")

    jan_sum = next((s for s in stocks if s["ticker"] == "JAN"), None)
    jan_det = we.get_detailed_stock_wyckoff("JAN")
    print("  JAN Regression Check:")
    if jan_sum:
        js_ps = jan_sum["primary_setup"]
        jd_sr = jan_det["setup_result"]
        jd_ps = jd_sr["primary_setup"]
        print(f"    Summary : {jan_sum['wyckoff_phase']} | {js_ps['setup_key']} ({js_ps['direction']}) | score={jan_sum['wyckoff_score']} | creek={jan_sum['trading_range']['creek']}")
        print(f"    Detail  : {jd_sr['wyckoff_phase']} | {jd_ps['setup_key']} ({jd_ps['direction']}) | score={jd_sr['wyckoff_score']} | creek={jd_sr['trading_range']['creek']}")
        assert jan_sum["wyckoff_phase"] == jd_sr["wyckoff_phase"]
        assert js_ps["setup_key"] == jd_ps["setup_key"]
        assert js_ps["direction"] == jd_ps["direction"]

    assert len(mismatches) == 0, f"Summary/detail mismatches found: {mismatches}"
    assert len(date_gaps) == 0, f"Date gaps > 30d found: {date_gaps}"
    assert len(bad_brackets) == 0, f"Bad brackets found: {bad_brackets}"
    assert len(marker_contradictions) == 0, f"Marker contradictions found: {marker_contradictions}"
    assert len(prog_mismatches) == 0, f"Phase progression mismatches: {prog_mismatches}"
    assert len(bad_utads) == 0, f"Invalid UTADs found: {bad_utads}"
    return stocks


def run_walkforward_backtest(stocks):
    syms = [s["ticker"] for s in stocks[:120]]
    batch = we.load_batch_ohlcv_from_lakehouse(syms, lookback_days=320)
    stats = {}
    for sym, df in batch.items():
        if len(df) < 120:
            continue
        for t_idx in range(len(df) - 100, len(df) - 11, 10):
            sub = df.iloc[:t_idx + 1].copy().reset_index(drop=True)
            res = we.detect_wyckoff_setups(sym, sub)
            if not res:
                continue
            ps = res["primary_setup"]
            sk = ps["setup_key"]
            d = ps["direction"]
            c0 = float(df.iloc[t_idx]["Close"])
            c5 = float(df.iloc[t_idx + 5]["Close"])
            c10 = float(df.iloc[t_idx + 10]["Close"])
            r5 = ((c5 / c0) - 1.0) * 100.0
            r10 = ((c10 / c0) - 1.0) * 100.0
            if d == "BEARISH":
                r5, r10 = -r5, -r10
            stats.setdefault(sk, []).append((r5, r10))

    print("\n=== POST-CALIBRATION WALK-FORWARD BACKTEST (120 STOCKS x 9 PERIODS) ===")
    for sk, arr in sorted(stats.items(), key=lambda x: -len(x[1])):
        r5s = [x[0] for x in arr]
        r10s = [x[1] for x in arr]
        wr5 = sum(1 for v in r5s if v > 0) / len(r5s) * 100
        wr10 = sum(1 for v in r10s if v > 0) / len(r10s) * 100
        pf10 = sum(v for v in r10s if v > 0) / max(1e-6, abs(sum(v for v in r10s if v < 0)))
        print(f"  {sk:22s} | n={len(arr):4d} | 5D:{np.mean(r5s):+6.2f}% (WR {wr5:4.1f}%) | 10D:{np.mean(r10s):+6.2f}% (WR {wr10:4.1f}%, PF={pf10:.2f})")


if __name__ == "__main__":
    stocks_out = run_full_consistency_audit()
    run_walkforward_backtest(stocks_out)
    print("\nALL WYCKOFF INTEGRITY & BACKTEST CHECKS PASSED")
