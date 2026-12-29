"""
Backtest + Live Verification for Dual-Timeframe Value Area Conflict & Anomaly Reasons.
Python 3.9 compatible.
"""
import os
import sys
import duckdb
import numpy as np
import pandas as pd

BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

import market_profile_engine as mpe


def _approx_va(highs, lows, closes, vols):
    lo, hi = float(np.min(lows)), float(np.max(highs))
    if hi <= lo:
        return lo, lo, hi
    bins = 20
    edges = np.linspace(lo, hi, bins + 1)
    mids = 0.5 * (edges[:-1] + edges[1:])
    bv = np.zeros(bins)
    for h, l, c, v in zip(highs, lows, closes, vols):
        typ = (h + l + 2.0 * c) / 4.0
        idx = int(np.clip((typ - lo) / (hi - lo) * bins, 0, bins - 1))
        bv[idx] += v
        i0 = int(np.clip((l - lo) / (hi - lo) * bins, 0, bins - 1))
        i1 = int(np.clip((h - lo) / (hi - lo) * bins, 0, bins - 1))
        if i1 >= i0:
            bv[i0 : i1 + 1] += (0.5 * v) / (i1 - i0 + 1)
    tot = bv.sum()
    if tot <= 0:
        return lo, (lo + hi) / 2.0, hi
    pi = int(np.argmax(bv))
    li = ri = pi
    acc = bv[pi]
    target = 0.70 * tot
    while acc < target and (li > 0 or ri < bins - 1):
        lv = bv[li - 1] if li > 0 else -1
        rv = bv[ri + 1] if ri < bins - 1 else -1
        if lv >= rv:
            li -= 1
            acc += bv[li]
        else:
            ri += 1
            acc += bv[ri]
    return mids[li], mids[pi], mids[ri]


def _sess_va(o, h, l, c):
    rng = max(1e-6, h - l)
    typ = (h + l + 2.0 * c) / 4.0
    val = max(l, min(min(o, c), typ - 0.25 * rng))
    vah = min(h, max(max(o, c), typ + 0.25 * rng))
    return val, typ, vah


def run_va_conflict_backtest():
    p = mpe.LAKEHOUSE_PATH
    assert os.path.exists(p), f"Lakehouse missing at {p}"
    con = duckdb.connect()
    df_all = con.execute(
        f"""
        WITH liq AS (
            SELECT Ticker, AVG(Close * Volume) AS adv
            FROM '{p}'
            WHERE Date >= (SELECT MAX(Date) - INTERVAL 60 DAY FROM '{p}')
            GROUP BY Ticker
            HAVING COUNT(*) >= 30 AND AVG(Close) >= 5.0 AND AVG(Close * Volume) >= 20000000
            ORDER BY adv DESC
            LIMIT 300
        )
        SELECT d.Ticker, d.Date, d.Open, d.High, d.Low, d.Close, d.Volume
        FROM '{p}' d
        JOIN liq ON d.Ticker = liq.Ticker
        WHERE d.Date >= (SELECT MAX(Date) - INTERVAL 420 DAY FROM '{p}')
        ORDER BY d.Ticker, d.Date
        """
    ).fetchdf()
    con.close()

    rows = []
    for _, g in df_all.groupby("Ticker", sort=False):
        g = g.reset_index(drop=True)
        n = len(g)
        if n < 50:
            continue
        O = g["Open"].to_numpy(float)
        H = g["High"].to_numpy(float)
        L = g["Low"].to_numpy(float)
        C = g["Close"].to_numpy(float)
        V = g["Volume"].to_numpy(float)
        sma20 = pd.Series(C).rolling(20).mean().to_numpy()
        tr = np.maximum(H - L, np.maximum(np.abs(H - np.roll(C, 1)), np.abs(L - np.roll(C, 1))))
        atr20 = pd.Series(tr).rolling(20).mean().to_numpy()

        for i in range(25, n - 12):
            if abs(C[i] / max(1e-6, C[i - 1]) - 1.0) > 0.35 or abs(C[i + 1] / max(1e-6, C[i]) - 1.0) > 0.35:
                continue
            val5, poc5, vah5 = _approx_va(H[i - 4 : i + 1], L[i - 4 : i + 1], C[i - 4 : i + 1], V[i - 4 : i + 1])
            pval5, _, pvah5 = _approx_va(H[i - 9 : i - 4], L[i - 9 : i - 4], C[i - 9 : i - 4], V[i - 9 : i - 4])
            if not (val5 > pval5 and vah5 > pvah5):
                continue
            if C[i] < sma20[i] * 0.99 or C[i] < val5 * 0.995:
                continue

            t_val, _, t_vah = _sess_va(O[i], H[i], L[i], C[i])
            y_val, _, y_vah = _sess_va(O[i - 1], H[i - 1], L[i - 1], C[i - 1])
            if t_val > y_vah:
                sv = "HIGHER_GAP"
            elif t_vah > y_vah and t_val >= y_val:
                sv = "HIGHER"
            elif t_vah < y_val:
                sv = "LOWER_GAP"
            elif t_val < y_val and t_vah <= y_vah:
                sv = "LOWER"
            elif t_val >= y_val and t_vah <= y_vah:
                sv = "INSIDE"
            else:
                sv = "OUTSIDE"

            clv = (C[i] - L[i]) / max(1e-6, H[i] - L[i])
            r1 = float(np.clip((C[i + 1] - C[i]) / C[i] * 100.0, -20, 20))
            r3 = float(np.clip((C[i + 3] - C[i]) / C[i] * 100.0, -25, 25))
            r5 = float(np.clip((C[i + 5] - C[i]) / C[i] * 100.0, -30, 30))
            mae3 = float(np.clip((np.min(L[i + 1 : i + 4]) - C[i]) / C[i] * 100.0, -25, 0))
            undercut_1d = bool(L[i + 1] < L[i])

            stop_p = max(C[i] * 0.91, min(val5 * 0.988, C[i] - atr20[i] * 1.25))
            risk = max(0.01, C[i] - stop_p)
            t1_p = C[i] + risk * 1.85
            stopped = 0
            for j in range(i + 1, min(n, i + 11)):
                if L[j] <= stop_p:
                    stopped = 1
                    break
                if H[j] >= t1_p:
                    break
            rows.append((sv, clv, C[i] < O[i], C[i] < poc5, r1, r3, r5, mae3, undercut_1d, stopped))

    df = pd.DataFrame(
        rows,
        columns=["sv", "clv", "red", "below_poc5", "r1", "r3", "r5", "mae3", "undercut_1d", "stopped"],
    )
    aligned = df[df["sv"].isin(["HIGHER", "HIGHER_GAP", "INSIDE"])]
    conflict = df[(df["sv"] == "LOWER_GAP") | ((df["sv"] == "LOWER") & (df["clv"] < 0.35) & (df["red"]))]

    print("=== 300-STOCK VALUE AREA CONFLICT BACKTEST ===")
    for lbl, sub in [("ALIGNED (Higher/Inside)", aligned), ("CONFLICT (Today VA Lower Bearish)", conflict)]:
        print(
            f"  {lbl:36s} | n={len(sub):5d} | 1D:{sub.r1.mean():+.2f}% | 3D:{sub.r3.mean():+.2f}% | "
            f"5D:{sub.r5.mean():+.2f}% | MAE3:{sub.mae3.mean():+.2f}% | "
            f"Undercut1D:{sub.undercut_1d.mean() * 100:5.1f}% | 1.85R StopOut:{sub.stopped.mean() * 100:5.1f}%"
        )

    assert conflict["undercut_1d"].mean() * 100.0 > 55.0, "Expected >55% next-day undercut on conflict cohort"
    assert conflict["stopped"].mean() > aligned["stopped"].mean(), "Expected higher 1.85R stop-out on conflict cohort"


def verify_live_tickers():
    print("=== LIVE CVNA + ANOMALY METADATA VERIFICATION ===")
    cvna = mpe.get_detailed_stock_market_profile("CVNA", force_refresh=True)
    assert "error" not in cvna, f"CVNA error: {cvna.get('error')}"
    s = cvna["summary"]
    tpo = cvna["tpo_profile"]

    print(
        f"  CVNA: va_mig={s['va_migration_state']} | session_va={s['session_va_vs_prev']} ({s['session_va_source']}) | "
        f"conflict={s['va_timeframe_conflict']} | bias={s['bias']} | vetoes={s['vetoes']}"
    )
    print(f"  CVNA reason: {s['tpo_conflict_reason']}")

    assert "LOWER" in str(s.get("session_va_vs_prev")), f"Expected LOWER session VA for CVNA, got {s.get('session_va_vs_prev')}"
    assert s.get("va_timeframe_conflict") is True, "Expected va_timeframe_conflict=True for CVNA"
    assert "INTRADAY_TPO_CONFLICT" in (s.get("vetoes") or []), f"Expected INTRADAY_TPO_CONFLICT veto, got {s.get('vetoes')}"
    assert s.get("bias") == "CAUTION", f"Expected CAUTION bias for CVNA, got {s.get('bias')}"
    assert bool(s.get("tpo_conflict_reason")), "Expected non-empty tpo_conflict_reason"
    assert s["amt_checklist"][0]["pass"] is False, "Expected checklist[0] (5D & Today VA) fail on CVNA"
    assert s["amt_checklist"][4]["pass"] is False, "Expected checklist[4] (No TPO Conflict) fail on CVNA"

    for sym, res in [("CVNA", cvna), ("NVDA", mpe.get_detailed_stock_market_profile("NVDA", force_refresh=True)), ("SPY", mpe.get_detailed_stock_market_profile("SPY", force_refresh=True))]:
        anoms = (res.get("tpo_profile") or {}).get("anomalies") or []
        print(f"  {sym} anomalies ({len(anoms)}):")
        for a in anoms:
            assert a.get("evidence_tag"), f"{sym} anomaly missing evidence_tag: {a}"
            assert a.get("why_anomaly"), f"{sym} anomaly missing why_anomaly: {a}"
            assert a.get("auction_implication"), f"{sym} anomaly missing auction_implication: {a}"
        assert len(s.get("tpo_summary", {}).get("top_anomalies") or []) > 0 or len(anoms) == 0


if __name__ == "__main__":
    run_va_conflict_backtest()
    verify_live_tickers()
    print("ALL MARKET PROFILE VA CONFLICT & ANOMALY TESTS PASSED")
