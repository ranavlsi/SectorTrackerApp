"""
Geometry & Lifecycle Audit Test for ICT Engine FVG, IFVG, Breaker & Unicorn PD Arrays.
Python 3.9 compatible.
"""
import json
import os
import sys

import duckdb

BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

import ict_engine as ie


def run_geometry_audit():
    sc_path = os.path.join(BACKEND_DIR, "data", "ict_screener.json")
    assert os.path.exists(sc_path), f"Missing {sc_path}"
    with open(sc_path, "r", encoding="utf-8") as f:
        stocks = json.load(f).get("stocks") or []

    # Top 45 tickers prioritizing Unicorns/IFVGs plus explicitly checked tickers
    seed = ["AMZN", "DDOG", "DAL", "MDLZ", "MUB", "MRVL", "WDC"]
    uni_ifvg = [s["ticker"] for s in stocks if s.get("has_unicorn") or s.get("has_ifvg")]
    rest = [s["ticker"] for s in stocks]
    sample = list(dict.fromkeys(seed + uni_ifvg + rest))[:50]

    con = duckdb.connect()
    placeholders = ",".join(["?"] * len(sample))
    df_all = con.execute(
        f"""
        SELECT Ticker, Date, Open, High, Low, Close, Volume
        FROM '{ie.LAKEHOUSE_PATH}'
        WHERE Ticker IN ({placeholders})
          AND Date >= (SELECT MAX(Date) - INTERVAL 240 DAY FROM '{ie.LAKEHOUSE_PATH}')
        ORDER BY Ticker, Date ASC
        """,
        sample,
    ).df()
    con.close()

    total_fvgs = total_ifvgs = total_brks = total_unis = 0
    bad_fvg_bounds = []
    bad_ifvg_inval = []
    bad_ifvg_origin = []
    bad_brk_inval = []
    bad_brk_origin = []
    bad_uni_overlap = []

    for sym, grp in df_all.groupby("Ticker", sort=False):
        if len(grp) < 40:
            continue
        res = ie.analyze_ict_structure(grp.reset_index(drop=True), sym, timeframe="1D", live_quote=None, candle_limit=120)
        if not res:
            continue
        cs = res["candles"]
        n = len(cs)
        fvgs = res["fvgs"]
        ifvgs = res["ifvgs"]
        brks = res["breaker_blocks"]

        # 1. Exact 3-candle wick bounds on unclipped FVGs
        for f in fvgs:
            total_fvgs += 1
            si = f["start_idx"]
            ci = f.get("created_idx", si + 2)
            assert 0 <= si <= ci < n, f"{sym} FVG index out of bounds: {f}"
            if si > 0 and ci == si + 2 and ci < n:
                c0, c2 = cs[si], cs[ci]
                if f["side"] == "BULL":
                    if abs(c0["high"] - f["low"]) > 0.02 or abs(c2["low"] - f["high"]) > 0.02:
                        bad_fvg_bounds.append((sym, f["type"], si, f["low"], f["high"], c0["high"], c2["low"]))
                else:
                    if abs(c0["low"] - f["high"]) > 0.02 or abs(c2["high"] - f["low"]) > 0.02:
                        bad_fvg_bounds.append((sym, f["type"], si, f["low"], f["high"], c0["low"], c2["high"]))

        # 2. IFVG causal invalidation + origin index preservation
        for f in ifvgs:
            total_ifvgs += 1
            osi = f.get("origin_start_idx")
            fi = f.get("flip_idx")
            if osi is None or fi is None or not (0 <= osi <= fi < n):
                bad_ifvg_origin.append((sym, f.get("type"), osi, fi, n))
                continue
            for k in range(fi + 1, n):
                cl = cs[k]["close"]
                if (f["side"] == "BEAR" and cl > f["high"] + 1e-6) or (f["side"] == "BULL" and cl < f["low"] - 1e-6):
                    bad_ifvg_inval.append((sym, f["type"], fi, k, cl, f["low"], f["high"]))
                    break

        # 3. Breaker causal invalidation + origin index + strict Unicorn overlap
        for b in brks:
            total_brks += 1
            osi = b.get("origin_start_idx")
            fi = b.get("flip_idx")
            if osi is None or fi is None or not (0 <= osi <= fi < n):
                bad_brk_origin.append((sym, b.get("type"), osi, fi, n))
                continue
            for k in range(fi + 1, n):
                cl = cs[k]["close"]
                if (b["side"] == "BEAR" and cl > b["high"] + 1e-6) or (b["side"] == "BULL" and cl < b["low"] - 1e-6):
                    bad_brk_inval.append((sym, b["type"], fi, k, cl, b["low"], b["high"]))
                    break
            if b.get("is_unicorn"):
                total_unis += 1
                ul = b.get("unicorn_low")
                uh = b.get("unicorn_high")
                uc = b.get("unicorn_ce")
                fci = b.get("unicorn_fvg_created_i")
                if ul is None or uh is None or uc is None or not (ul < uh) or not (b["low"] - 0.02 <= ul < uh <= b["high"] + 0.02):
                    bad_uni_overlap.append((sym, "bad_band", b))
                elif fci is None or abs(fci - b["flip_i"]) > 8:
                    bad_uni_overlap.append((sym, "far_fvg", fci, b["flip_i"]))
                else:
                    matched_fvg = any(
                        f["side"] == b["side"]
                        and f["created_i"] == fci
                        and abs(max(b["low"], f["low"]) - ul) <= 0.02
                        and abs(min(b["high"], f["high"]) - uh) <= 0.02
                        for f in fvgs
                    )
                    if not matched_fvg:
                        bad_uni_overlap.append((sym, "missing_paired_fvg", b["side"], ul, uh, fci))

    print(f"=== ICT PD ARRAY GEOMETRY AUDIT ({len(sample)} tickers) ===")
    print(f"  FVGs:     {total_fvgs:3d} | bad_wick_bounds: {len(bad_fvg_bounds)}")
    print(f"  IFVGs:    {total_ifvgs:3d} | invalidated: {len(bad_ifvg_inval)} | bad_origin: {len(bad_ifvg_origin)}")
    print(f"  Breakers: {total_brks:3d} | invalidated: {len(bad_brk_inval)} | bad_origin: {len(bad_brk_origin)}")
    print(f"  Unicorns: {total_unis:3d} | bad_overlap_or_gap: {len(bad_uni_overlap)}")

    if bad_fvg_bounds:
        print("  Bad FVG bounds:", bad_fvg_bounds[:5])
    if bad_ifvg_inval:
        print("  Invalidated IFVGs:", bad_ifvg_inval[:5])
    if bad_ifvg_origin:
        print("  Bad IFVG origin:", bad_ifvg_origin[:5])
    if bad_brk_inval:
        print("  Invalidated Breakers:", bad_brk_inval[:5])
    if bad_brk_origin:
        print("  Bad Breaker origin:", bad_brk_origin[:5])
    if bad_uni_overlap:
        print("  Bad Unicorns:", bad_uni_overlap[:5])

    assert len(bad_fvg_bounds) == 0, f"Bad FVG bounds: {bad_fvg_bounds[:5]}"
    assert len(bad_ifvg_inval) == 0, f"Invalidated IFVGs: {bad_ifvg_inval[:5]}"
    assert len(bad_ifvg_origin) == 0, f"Bad IFVG origins: {bad_ifvg_origin[:5]}"
    assert len(bad_brk_inval) == 0, f"Invalidated Breakers: {bad_brk_inval[:5]}"
    assert len(bad_brk_origin) == 0, f"Bad Breaker origins: {bad_brk_origin[:5]}"
    assert len(bad_uni_overlap) == 0, f"Bad Unicorns: {bad_uni_overlap[:5]}"
    assert total_unis > 0, "Expected at least 1 valid Unicorn across 50 tickers"
    print("ALL ICT PD ARRAY GEOMETRY & LIFECYCLE TESTS PASSED!")


if __name__ == "__main__":
    run_geometry_audit()
