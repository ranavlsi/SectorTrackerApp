"""
Institutional 2-Tier Iceberg Order Detector Engine
===================================================
Tier 1 (Live Tick-Tape Microstructure):
  Pulls real-time Tradier millisecond print tape (`interval=tick`) + NBBO
  `bidsize`/`asksize` to detect hidden reserve liquidity reloading at fixed price
  levels (Displayed Size vs Executed Reserve Multiple, Lee-Ready aggressor absorption,
  algo clip uniformity, structural anchor alignment, and actionable bracket trade plan).

Tier 2 (Multi-Bar ATR Footprint Cluster Icebergs):
  Zero-API multi-candle defense & passive absorption detector running across all 90
  Footprint Screener equities on every EOD / live scan.
"""

from __future__ import annotations

import bisect
import datetime as dt
import math
from collections import Counter
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

try:
    from backend import tradier_client
except Exception:
    try:
        import tradier_client
    except Exception:
        tradier_client = None


def _sf(val: Any, default: float = 0.0) -> float:
    try:
        v = float(val)
        return v if math.isfinite(v) else default
    except Exception:
        return default


def _match_structural_anchor(
    price: float,
    structural_levels: Optional[List[Tuple[str, float]]],
    spot: float,
) -> Optional[str]:
    if not structural_levels or price <= 0 or spot <= 0:
        return None
    tol = max(0.05, spot * 0.0035)
    best_lbl = None
    best_dist = tol
    for lbl, lvl in structural_levels:
        lv = _sf(lvl, 0.0)
        if lv <= 0:
            continue
        d = abs(price - lv)
        if d <= best_dist:
            best_dist = d
            best_lbl = str(lbl)
    return best_lbl


def detect_tick_icebergs(
    ticker: str,
    spot_hint: float = 0.0,
    minutes_back: int = 15,
    structural_levels: Optional[List[Tuple[str, float]]] = None,
) -> Dict[str, Any]:
    """
    Detect active & recently broken institutional iceberg orders on millisecond Tradier
    tick prints + live NBBO displayed size.
    """
    sym = str(ticker or "").upper().strip()
    mins = max(2, min(60, int(minutes_back or 15)))

    empty_resp: Dict[str, Any] = {
        "ticker": sym,
        "status": "NO_LIVE_TICKS",
        "dominant_side": "NONE",
        "tick_count_analyzed": 0,
        "window_mins": mins,
        "spot_price": round(_sf(spot_hint, 0.0), 2),
        "bid_price": 0.0,
        "ask_price": 0.0,
        "displayed_bid_shares": 0,
        "displayed_ask_shares": 0,
        "active_count": 0,
        "bid_iceberg_count": 0,
        "ask_iceberg_count": 0,
        "total_hidden_notional_m": 0.0,
        "max_confidence": 0.0,
        "icebergs": [],
        "trade_plan": None,
        "data_source": "UNAVAILABLE",
    }

    if not sym or tradier_client is None or not tradier_client.is_configured():
        return empty_resp

    q = tradier_client.get_quotes([sym], priority="interactive").get(sym) or {}
    spot = _sf(q.get("price"), _sf(spot_hint, 0.0))
    bid_px = _sf(q.get("bid"), 0.0)
    ask_px = _sf(q.get("ask"), 0.0)
    disp_bid_shs = max(100, int(q.get("bid_shares") or 100))
    disp_ask_shs = max(100, int(q.get("ask_shares") or 100))

    ticks = tradier_client.get_tick_prints(sym, minutes_back=mins, priority="interactive")
    if not ticks:
        empty_resp["spot_price"] = round(spot, 2)
        empty_resp["bid_price"] = round(bid_px, 2)
        empty_resp["ask_price"] = round(ask_px, 2)
        empty_resp["displayed_bid_shares"] = disp_bid_shs
        empty_resp["displayed_ask_shares"] = disp_ask_shs
        return empty_resp

    # Anchor session mode to the analyzed tick stream; reconcile ref_spot with spot_hint when close
    is_live_rth = not bool(ticks[-1].get("is_rth_close_replay"))
    data_source = "TRADIER_TICK_LIVE" if is_live_rth else "TRADIER_RTH_CLOSE_TAPE"
    tape_spot = float(ticks[-1]["price"])
    hint_val = _sf(spot_hint, 0.0)
    ref_spot = hint_val if (hint_val > 0 and abs(hint_val - tape_spot) / max(tape_spot, 1e-6) <= 0.05) else tape_spot
    spot = ref_spot
    last_ts_global = int(ticks[-1]["ts_ms"])
    tick_step = 0.01
    step_inv = 100.0

    # Pure Lee-Ready Tick Rule historically; live NBBO quote alignment only within final 10s of live RTH
    buckets: Dict[float, Dict[str, Any]] = {}
    px_arr: List[float] = []
    ts_arr: List[int] = []
    prev_px = float(ticks[0]["price"])
    prev_side = 1  # +1 buy aggressor hitting ask, -1 sell aggressor hitting bid

    all_sizes: List[int] = []
    for t_i, t in enumerate(ticks):
        px = float(t["price"])
        vol = int(t["volume"])
        ts_ms = int(t["ts_ms"])
        t_str = str(t.get("time") or "")
        px_arr.append(px)
        ts_arr.append(ts_ms)
        all_sizes.append(vol)

        if is_live_rth and (last_ts_global - ts_ms) <= 10_000 and ask_px > 0 and bid_px > 0 and abs(px - tape_spot) <= max(0.05, tape_spot * 0.002):
            if px >= ask_px - 0.002:
                aggr = 1
            elif px <= bid_px + 0.002:
                aggr = -1
            else:
                aggr = 1 if px > prev_px + 1e-5 else (-1 if px < prev_px - 1e-5 else prev_side)
        else:
            if px > prev_px + 1e-5:
                aggr = 1
            elif px < prev_px - 1e-5:
                aggr = -1
            else:
                aggr = prev_side
        prev_px = px
        prev_side = aggr

        lvl = round(round(px * step_inv) / step_inv, 2)
        bkt = buckets.get(lvl)
        if bkt is None:
            bkt = {
                "price": lvl,
                "total_vol": 0,
                "buy_vol": 0,
                "sell_vol": 0,
                "print_count": 0,
                "reloads": 0,
                "last_ts_ms": -1,
                "last_ti": -99,
                "wave_indices": [],
                "pegged_runs": 0,
                "consec_cnt": 0,
                "sizes": [],
                "first_time": t_str,
                "last_time": t_str,
            }
            buckets[lvl] = bkt

        bkt["total_vol"] += vol
        if aggr >= 0:
            bkt["buy_vol"] += vol
        else:
            bkt["sell_vol"] += vol
        bkt["print_count"] += 1
        bkt["sizes"].append(vol)
        if t_str:
            if not bkt["first_time"]:
                bkt["first_time"] = t_str
            bkt["last_time"] = t_str

        if bkt["last_ti"] == t_i - 1:
            bkt["consec_cnt"] += 1
            if bkt["consec_cnt"] == 3:
                bkt["pegged_runs"] += 1
        else:
            bkt["consec_cnt"] = 1

        # Distinct reload wave: separated >= 2.0s OR left level for >= 10 ticks and moved away
        pen_check = 0.01 if ref_spot < 100.0 else (0.02 if ref_spot < 500.0 else 0.03)
        if (
            bkt["last_ts_ms"] < 0
            or (ts_ms - bkt["last_ts_ms"]) >= 2000
            or ((t_i - bkt["last_ti"]) >= 10 and t_i > 0 and abs(px_arr[t_i - 1] - lvl) >= pen_check)
        ):
            bkt["reloads"] += 1
            bkt["wave_indices"].append(t_i)
            bkt["last_ts_ms"] = ts_ms
        bkt["last_ti"] = t_i

    if not buckets:
        empty_resp["spot_price"] = round(ref_spot, 2)
        return empty_resp

    lvl_vols = sorted(b["total_vol"] for b in buckets.values())
    med_lvl_vol = max(100.0, float(np.median(lvl_vols)))
    med_print_vol = max(10, int(np.median(all_sizes))) if all_sizes else 100
    n_ticks = len(px_arr)
    span_s = max(1.0, (ts_arr[-1] - ts_arr[0]) / 1000.0)
    px_range = max(0.01, max(px_arr) - min(px_arr))

    min_prints = 15 if n_ticks >= 1000 else 8
    min_reloads = 4 if n_ticks >= 1000 else 3
    min_notional = 250_000.0 if ref_spot >= 30.0 else 100_000.0
    pen_tol = 0.01 if ref_spot < 100.0 else (0.02 if ref_spot < 500.0 else 0.03)
    bounce_thresh = max(0.03, min(px_range * 0.15, round(ref_spot * 0.00018, 2)))
    win_ms = 15_000 if span_s < 180.0 else (25_000 if span_s < 480.0 else 40_000)
    hold_pad = max(pen_tol * 2.0, round(ref_spot * 0.0004, 2))

    def _barrier_proof(wave_idxs: List[int], lvl_px: float, want_side: str) -> Tuple[int, int, float]:
        holds = 0
        tests = 0
        for wi in wave_idxs:
            end_i = bisect.bisect_right(ts_arr, ts_arr[wi] + win_ms)
            win = px_arr[wi + 1: end_i]
            if len(win) < 5:
                continue
            tests += 1
            w_max = max(win)
            w_min = min(win)
            if want_side == "ASK_ICEBERG":
                if w_max <= lvl_px + pen_tol and w_min <= lvl_px - bounce_thresh:
                    holds += 1
            else:
                if w_min >= lvl_px - pen_tol and w_max >= lvl_px + bounce_thresh:
                    holds += 1
        return holds, tests, (holds / float(tests) if tests > 0 else 0.0)

    detected: List[Dict[str, Any]] = []
    for lvl, bkt in buckets.items():
        tot_v = int(bkt["total_vol"])
        p_cnt = int(bkt["print_count"])
        reloads = int(bkt["reloads"])
        pegged_runs = int(bkt["pegged_runs"])
        wave_idxs = bkt["wave_indices"]
        notional = tot_v * lvl

        if p_cnt < min_prints or reloads < min_reloads:
            continue
        if tot_v < med_lvl_vol * 2.5 or notional < min_notional:
            continue

        buy_v = int(bkt["buy_vol"])
        sell_v = int(bkt["sell_vol"])
        buy_pct = round((buy_v / max(1, tot_v)) * 100.0, 1)
        sell_pct = round((sell_v / max(1, tot_v)) * 100.0, 1)

        # Algo clip uniformity: share of fills matching modal clip size
        size_counts = Counter(bkt["sizes"])
        modal_clip, modal_cnt = size_counts.most_common(1)[0]
        algo_clip_pct = round((modal_cnt / max(1, p_cnt)) * 100.0, 1)

        # Evaluate both Bid-floor & Ask-ceiling barrier proof with strict hold-ratio & absorbing-side gates
        bid_holds, bid_tests, bid_hr = _barrier_proof(wave_idxs, lvl, "BID_ICEBERG")
        ask_holds, ask_tests, ask_hr = _barrier_proof(wave_idxs, lvl, "ASK_ICEBERG")

        bid_ok = (
            sell_pct >= 54.0
            and bid_hr >= 0.35
            and bid_holds >= 2
            and (bid_tests < 8 or bid_holds >= 3)
            and (bid_hr >= ask_hr + 0.05 or (bid_hr >= ask_hr and sell_pct >= 58.0))
        )
        ask_ok = (
            buy_pct >= 54.0
            and ask_hr >= 0.35
            and ask_holds >= 2
            and (ask_tests < 8 or ask_holds >= 3)
            and (ask_hr >= bid_hr + 0.05 or (ask_hr >= bid_hr and buy_pct >= 58.0))
        )

        if bid_ok and not ask_ok:
            side = "BID_ICEBERG"
        elif ask_ok and not bid_ok:
            side = "ASK_ICEBERG"
        elif bid_ok and ask_ok:
            side = "BID_ICEBERG" if (bid_hr, sell_pct) >= (ask_hr, buy_pct) else "ASK_ICEBERG"
        else:
            continue

        if side == "BID_ICEBERG":
            raw_disp = disp_bid_shs if is_live_rth else max(100, med_print_vol * 3)
            disp_ref = max(100, min(raw_disp, max(350, med_print_vol * 5)), int(modal_clip)) if is_live_rth else max(100, int(med_print_vol * 3), int(modal_clip))
            absorbing_pct = sell_pct
            holds, tests, hold_ratio = bid_holds, bid_tests, bid_hr
            is_holding = bool(ref_spot >= lvl - hold_pad)
            status = "HOLDING" if is_holding else "BROKEN"
        else:
            raw_disp = disp_ask_shs if is_live_rth else max(100, med_print_vol * 3)
            disp_ref = max(100, min(raw_disp, max(350, med_print_vol * 5)), int(modal_clip)) if is_live_rth else max(100, int(med_print_vol * 3), int(modal_clip))
            absorbing_pct = buy_pct
            holds, tests, hold_ratio = ask_holds, ask_tests, ask_hr
            is_holding = bool(ref_spot <= lvl + hold_pad)
            status = "HOLDING" if is_holding else "BROKEN_SQUEEZE"

        hidden_mult = round(tot_v / max(1, disp_ref), 1)
        if hidden_mult < 2.5:
            continue

        anchor = _match_structural_anchor(lvl, structural_levels, ref_spot)

        # Calibrated Institutional Conviction [52..96], anchored primarily on barrier hold proof
        conf = 44.0
        conf += min(22.0, hold_ratio * 28.0)
        conf += min(10.0, math.log1p(min(120.0, max(1.0, hidden_mult))) * 2.1)
        conf += min(10.0, max(0.0, (absorbing_pct - 52.0) * 0.45))
        conf += min(6.0, reloads * 0.35)
        conf += min(4.0, pegged_runs * 0.25)
        conf += min(4.0, max(0.0, (algo_clip_pct - 20.0) * 0.12))
        conf += 6.0 if is_holding else -8.0
        if anchor:
            conf += 4.0
        confidence = round(max(52.0, min(96.0, conf)), 1)

        dist_pct = round(((lvl - ref_spot) / max(ref_spot, 1e-6)) * 100.0, 2)
        hold_ratio_pct = round(hold_ratio * 100.0, 1)
        t_last_clean = bkt["last_time"][11:19] if len(bkt["last_time"]) >= 19 else bkt["last_time"][-8:]
        if side == "BID_ICEBERG":
            interp = (
                f"Passive Bid Iceberg absorbed {absorbing_pct:.1f}% aggressive selling across {reloads} reload waves "
                f"({holds}/{tests} = {hold_ratio_pct:.1f}% held); "
                f"{'actively holding support.' if is_holding else 'broken below wall.'}"
            )
        else:
            interp = (
                f"Passive Ask Iceberg absorbed {absorbing_pct:.1f}% aggressive buying across {reloads} reload waves "
                f"({holds}/{tests} = {hold_ratio_pct:.1f}% held); "
                f"{'actively capping resistance.' if is_holding else 'broken upward (squeezed).'}"
            )
        detected.append({
            "price": round(lvl, 2),
            "side": side,
            "side_label": "🧊 BID ICEBERG (Hidden Buyer)" if side == "BID_ICEBERG" else "🧱 ASK ICEBERG (Hidden Seller)",
            "status": status,
            "is_holding": is_holding,
            "total_vol": tot_v,
            "buy_vol": buy_v,
            "sell_vol": sell_v,
            "absorbing_pct": absorbing_pct,
            "hold_ratio_pct": hold_ratio_pct,
            "barrier_holds": holds,
            "barrier_tests": tests,
            "pegged_runs": pegged_runs,
            "notional_usd": int(round(notional)),
            "notional_m": round(notional / 1e6, 2),
            "print_count": p_cnt,
            "reloads": reloads,
            "modal_clip": int(modal_clip),
            "algo_clip_pct": algo_clip_pct,
            "displayed_ref_shares": int(disp_ref),
            "hidden_multiple": hidden_mult,
            "anchor": anchor,
            "dist_pct": dist_pct,
            "last_time": t_last_clean,
            "confidence": confidence,
            "interpretation": interp,
        })

    detected.sort(
        key=lambda x: (1 if x["is_holding"] else 0, x["confidence"], x["notional_m"]),
        reverse=True,
    )

    # Spatial Non-Max Suppression: prevent clustered same-cent spam (e.g. 119.53/54/55)
    min_sep = max(0.05, round(spot * 0.0012, 2))
    top_icebergs: List[Dict[str, Any]] = []
    bid_kept = 0
    ask_kept = 0
    for cand in detected:
        c_px = float(cand["price"])
        c_side = cand["side"]
        if c_side == "BID_ICEBERG" and bid_kept >= 2:
            continue
        if c_side == "ASK_ICEBERG" and ask_kept >= 2:
            continue
        too_close = False
        for k in top_icebergs:
            k_px = float(k["price"])
            sep_req = min_sep if k["side"] == c_side else (min_sep * 0.5)
            if abs(c_px - k_px) < sep_req:
                too_close = True
                break
        if too_close:
            continue
        top_icebergs.append(cand)
        if c_side == "BID_ICEBERG":
            bid_kept += 1
        else:
            ask_kept += 1
        if len(top_icebergs) >= 4:
            break

    bid_cnt = sum(1 for x in top_icebergs if x["side"] == "BID_ICEBERG")
    ask_cnt = sum(1 for x in top_icebergs if x["side"] == "ASK_ICEBERG")
    holding_list = [x for x in top_icebergs if x["is_holding"]]
    total_notional_m = round(sum(float(x["notional_m"]) for x in top_icebergs), 2)
    max_conf = round(max((float(x["confidence"]) for x in top_icebergs), default=0.0), 1)

    if not top_icebergs:
        status_str = "NO_ACTIVE_ICEBERG"
        dom_side = "NONE"
    elif bid_cnt > 0 and ask_cnt > 0:
        dom_side = top_icebergs[0]["side"]
        status_str = "TWO_WAY_ICEBERGS"
    elif bid_cnt > 0:
        dom_side = "BID_ICEBERG"
        status_str = "ACTIVE_BID_ICEBERG" if holding_list else "BROKEN_BID_ICEBERG"
    else:
        dom_side = "ASK_ICEBERG"
        status_str = "ACTIVE_ASK_ICEBERG" if holding_list else "SQUEEZE_BROKEN_ASK"

    # Actionable Execution Trade Plan anchored to top Iceberg Wall
    trade_plan: Optional[Dict[str, Any]] = None
    if top_icebergs:
        lead = top_icebergs[0]
        wall_p = float(lead["price"])
        anchor_pad = max(tick_step * 4.0, spot * 0.0035)
        if lead["side"] == "BID_ICEBERG" and lead["is_holding"]:
            direction = "LONG"
            entry_p = round(max(spot, wall_p), 2)
            stop_p = round(min(wall_p - anchor_pad, entry_p * 0.994), 2)
            risk_d = max(0.05, entry_p - stop_p)
            t1_p = round(entry_p + 1.8 * risk_d, 2)
            t2_p = round(entry_p + 3.2 * risk_d, 2)
            invalidation = f"Exit immediately on 1m close below Bid Iceberg (${wall_p:.2f}); trail to breakeven after T1."
        elif lead["side"] == "ASK_ICEBERG" and not lead["is_holding"]:
            direction = "LONG"
            entry_p = round(spot, 2)
            stop_p = round(wall_p - anchor_pad, 2)
            risk_d = max(0.05, entry_p - stop_p)
            t1_p = round(entry_p + 1.8 * risk_d, 2)
            t2_p = round(entry_p + 3.2 * risk_d, 2)
            invalidation = f"Ask Iceberg at ${wall_p:.2f} absorbed & squeezed; invalidates back below ${stop_p:.2f}."
        else:
            direction = "SHORT"
            entry_p = round(min(spot, wall_p), 2)
            stop_p = round(max(wall_p + anchor_pad, entry_p * 1.006), 2)
            risk_d = max(0.05, stop_p - entry_p)
            t1_p = round(entry_p - 1.8 * risk_d, 2)
            t2_p = round(entry_p - 3.2 * risk_d, 2)
            invalidation = f"Cover on 1m close above Ask Iceberg (${wall_p:.2f}); move stop to breakeven at T1."

        trade_plan = {
            "direction": direction,
            "wall_price": wall_p,
            "entry": entry_p,
            "stop": stop_p,
            "target_1": t1_p,
            "target_2": t2_p,
            "risk_pct": round((risk_d / max(entry_p, 1e-6)) * 100.0, 2),
            "reward_risk": round(abs(t2_p - entry_p) / risk_d, 1),
            "confidence": float(lead["confidence"]),
            "invalidation": invalidation,
        }

    return {
        "ticker": sym,
        "status": status_str,
        "dominant_side": dom_side,
        "tick_count_analyzed": len(ticks),
        "window_mins": mins,
        "spot_price": round(spot, 2),
        "bid_price": round(bid_px, 2),
        "ask_price": round(ask_px, 2),
        "displayed_bid_shares": disp_bid_shs,
        "displayed_ask_shares": disp_ask_shs,
        "active_count": len(top_icebergs),
        "bid_iceberg_count": bid_cnt,
        "ask_iceberg_count": ask_cnt,
        "total_hidden_notional_m": total_notional_m,
        "max_confidence": max_conf,
        "icebergs": top_icebergs,
        "trade_plan": trade_plan,
        "data_source": data_source,
    }


def detect_footprint_cluster_icebergs(
    candles: List[Dict[str, Any]],
    prices_desc: List[float],
    step: float,
    session_vwap: Optional[float] = None,
    session_vpoc: Optional[float] = None,
    key_levels: Optional[List[Tuple[str, float]]] = None,
    spot_override: Optional[float] = None,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Tier-2 Multi-Bar ATR-Binned Footprint Iceberg Detector (zero API calls):
    Identifies passive price bins that absorb repeated aggressive attacks at candle
    extremes across multiple bars while holding structure.
    """
    if not candles or not prices_desc or len(candles) < 3:
        return [], []

    n_rows = len(prices_desc)
    low_tests: Dict[int, Dict[str, Any]] = {}
    high_tests: Dict[int, Dict[str, Any]] = {}
    extreme_bin_vols: List[float] = []

    for cdl in candles:
        cells = cdl.get("cells") or []
        if not cells:
            continue
        c_open = float(cdl.get("open") or 0.0)
        c_close = float(cdl.get("close") or 0.0)
        c_low = float(cdl.get("low") or 0.0)
        c_high = float(cdl.get("high") or 0.0)
        c_idx = int(cdl.get("candle_idx") or 0)
        t_lbl = str(cdl.get("time_label") or "")
        rng = max(step * 0.5, c_high - c_low)
        lower_wick = (min(c_open, c_close) - c_low) / rng
        upper_wick = (c_high - max(c_open, c_close)) / rng

        for r_i, cell in enumerate(cells):
            if not cell or not isinstance(cell, dict):
                continue
            tv = float(cell.get("total") or 0.0)
            if tv <= 0:
                continue
            px = float(prices_desc[r_i]) if r_i < n_rows else 0.0
            if px <= 0:
                continue
            bv = float(cell.get("bid") or 0.0)
            av = float(cell.get("ask") or 0.0)

            # Repeated aggressive selling absorbed strictly at candle lows -> Passive Bid Iceberg
            if abs(px - c_low) <= step * 0.65:
                extreme_bin_vols.append(tv)
                rec = low_tests.setdefault(r_i, {
                    "price": px, "touches": 0, "defended": 0, "total_vol": 0.0,
                    "bid_vol": 0.0, "ask_vol": 0.0, "first_idx": c_idx, "last_idx": c_idx, "last_time": t_lbl,
                })
                rec["touches"] += 1
                if c_close >= px + step * 0.15 or (c_close >= px - step * 0.10 and (c_close > c_open or lower_wick >= 0.30)):
                    rec["defended"] += 1
                rec["total_vol"] += tv
                rec["bid_vol"] += bv
                rec["ask_vol"] += av
                rec["last_idx"] = c_idx
                rec["last_time"] = t_lbl

            # Repeated aggressive buying absorbed strictly at candle highs -> Passive Ask Iceberg
            if abs(px - c_high) <= step * 0.65:
                extreme_bin_vols.append(tv)
                rec = high_tests.setdefault(r_i, {
                    "price": px, "touches": 0, "defended": 0, "total_vol": 0.0,
                    "bid_vol": 0.0, "ask_vol": 0.0, "first_idx": c_idx, "last_idx": c_idx, "last_time": t_lbl,
                })
                rec["touches"] += 1
                if c_close <= px - step * 0.15 or (c_close <= px + step * 0.10 and (c_close < c_open or upper_wick >= 0.30)):
                    rec["defended"] += 1
                rec["total_vol"] += tv
                rec["bid_vol"] += bv
                rec["ask_vol"] += av
                rec["last_idx"] = c_idx
                rec["last_time"] = t_lbl

    if not extreme_bin_vols:
        return [], []

    med_bin_v = max(100.0, float(np.median(extreme_bin_vols)))
    spot_last = float(spot_override) if (spot_override and spot_override > 0) else float(candles[-1].get("close") or 0.0)

    combined_lvls: List[Tuple[str, float]] = list(key_levels or [])
    if session_vwap:
        combined_lvls.append(("VWAP", float(session_vwap)))
    if session_vpoc:
        combined_lvls.append(("VPOC", float(session_vpoc)))

    cluster_icebergs: List[Dict[str, Any]] = []
    signals: List[Dict[str, Any]] = []

    best_bid = None
    best_bid_score = -1.0
    for r_i, rec in low_tests.items():
        avg_touch_vol = rec["total_vol"] / max(1, rec["touches"])
        def_ratio = rec["defended"] / max(1, rec["touches"])
        if (
            rec["touches"] >= 3
            and rec["defended"] >= 2
            and def_ratio >= 0.55
            and avg_touch_vol >= med_bin_v * 1.85
            and rec["total_vol"] >= med_bin_v * 5.0
        ):
            bid_ratio = rec["bid_vol"] / max(1.0, rec["total_vol"])
            if bid_ratio >= 0.54:
                sc = rec["touches"] * def_ratio * avg_touch_vol * (1.25 if spot_last >= rec["price"] else 0.7)
                if sc > best_bid_score:
                    best_bid_score = sc
                    best_bid = (r_i, rec, round(bid_ratio * 100.0, 1), round(def_ratio * 100.0, 1))

    if best_bid is not None:
        _, rec, absorb_pct, hold_ratio_pct = best_bid
        is_hold = bool(spot_last >= rec["price"] - step * 0.5)
        anc = _match_structural_anchor(rec["price"], combined_lvls, spot_last)
        conf = 58.0 + min(14.0, (hold_ratio_pct / 100.0) * 14.0) + min(10.0, rec["touches"] * 2.5) + min(6.0, max(0.0, (absorb_pct - 54.0) * 0.4))
        conf += 6.0 if is_hold else -8.0
        if anc:
            conf += 4.0
        conf = round(max(52.0, min(94.0, conf)), 1)
        interp = (
            f"Passive Bid Iceberg defended ${rec['price']:.2f} across {rec['defended']}/{rec['touches']} "
            f"({hold_ratio_pct:.1f}%) candle-low tests, absorbing {absorb_pct:.1f}% sell flow; "
            f"{'holding support.' if is_hold else 'broken below level.'}"
        )
        item = {
            "price": round(rec["price"], 2),
            "side": "BID_ICEBERG",
            "side_label": "🧊 Bid Iceberg (Passive Buyer)",
            "status": "HOLDING" if is_hold else "BROKEN",
            "is_holding": is_hold,
            "touches": rec["touches"],
            "defended": rec["defended"],
            "barrier_holds": rec["defended"],
            "barrier_tests": rec["touches"],
            "hold_ratio_pct": hold_ratio_pct,
            "total_vol": int(round(rec["total_vol"])),
            "notional_usd": int(round(rec["total_vol"] * rec["price"])),
            "notional_m": round((rec["total_vol"] * rec["price"]) / 1e6, 2),
            "absorbing_pct": absorb_pct,
            "anchor": anc,
            "first_candle_idx": rec["first_idx"],
            "candle_idx": rec["last_idx"],
            "time_label": rec["last_time"],
            "confidence": conf,
            "interpretation": interp,
        }
        cluster_icebergs.append(item)
        signals.append({
            "key": "ICEBERG_BID",
            "label": "Bid Iceberg (Hidden Buyer)",
            "side": "BULLISH",
            "candle_idx": rec["last_idx"],
            "time_label": rec["last_time"],
            "price": round(rec["price"], 2),
            "confidence": conf,
            "detail": (
                f"Passive Bid Iceberg defended ${rec['price']:.2f} across {rec['defended']}/{rec['touches']} bar tests "
                f"({int(round(rec['total_vol'])):,d} vol, {absorb_pct:.0f}% sell flow absorbed"
                f"{' @ ' + anc if anc else ''})."
            ),
        })

    best_ask = None
    best_ask_score = -1.0
    for r_i, rec in high_tests.items():
        avg_touch_vol = rec["total_vol"] / max(1, rec["touches"])
        def_ratio = rec["defended"] / max(1, rec["touches"])
        if (
            rec["touches"] >= 3
            and rec["defended"] >= 2
            and def_ratio >= 0.55
            and avg_touch_vol >= med_bin_v * 1.85
            and rec["total_vol"] >= med_bin_v * 5.0
        ):
            ask_ratio = rec["ask_vol"] / max(1.0, rec["total_vol"])
            if ask_ratio >= 0.54:
                sc = rec["touches"] * def_ratio * avg_touch_vol * (1.25 if spot_last <= rec["price"] else 0.7)
                if sc > best_ask_score:
                    best_ask_score = sc
                    best_ask = (r_i, rec, round(ask_ratio * 100.0, 1), round(def_ratio * 100.0, 1))

    if best_ask is not None:
        _, rec, absorb_pct, hold_ratio_pct = best_ask
        is_hold = bool(spot_last <= rec["price"] + step * 0.5)
        anc = _match_structural_anchor(rec["price"], combined_lvls, spot_last)
        conf = 58.0 + min(14.0, (hold_ratio_pct / 100.0) * 14.0) + min(10.0, rec["touches"] * 2.5) + min(6.0, max(0.0, (absorb_pct - 54.0) * 0.4))
        conf += 6.0 if is_hold else -8.0
        if anc:
            conf += 4.0
        conf = round(max(52.0, min(94.0, conf)), 1)
        interp = (
            f"Passive Ask Iceberg capped ${rec['price']:.2f} across {rec['defended']}/{rec['touches']} "
            f"({hold_ratio_pct:.1f}%) candle-high tests, absorbing {absorb_pct:.1f}% buy flow; "
            f"{'holding resistance.' if is_hold else 'broken upward (squeezed).'}"
        )
        item = {
            "price": round(rec["price"], 2),
            "side": "ASK_ICEBERG",
            "side_label": "🧱 Ask Iceberg (Passive Seller)",
            "status": "HOLDING" if is_hold else "BROKEN_SQUEEZE",
            "is_holding": is_hold,
            "touches": rec["touches"],
            "defended": rec["defended"],
            "barrier_holds": rec["defended"],
            "barrier_tests": rec["touches"],
            "hold_ratio_pct": hold_ratio_pct,
            "total_vol": int(round(rec["total_vol"])),
            "notional_usd": int(round(rec["total_vol"] * rec["price"])),
            "notional_m": round((rec["total_vol"] * rec["price"]) / 1e6, 2),
            "absorbing_pct": absorb_pct,
            "anchor": anc,
            "first_candle_idx": rec["first_idx"],
            "candle_idx": rec["last_idx"],
            "time_label": rec["last_time"],
            "confidence": conf,
            "interpretation": interp,
        }
        cluster_icebergs.append(item)
        signals.append({
            "key": "ICEBERG_ASK",
            "label": "Ask Iceberg (Hidden Seller)",
            "side": "BEARISH",
            "candle_idx": rec["last_idx"],
            "time_label": rec["last_time"],
            "price": round(rec["price"], 2),
            "confidence": conf,
            "detail": (
                f"Passive Ask Iceberg capped ${rec['price']:.2f} across {rec['defended']}/{rec['touches']} bar tests "
                f"({int(round(rec['total_vol'])):,d} vol, {absorb_pct:.0f}% buy flow absorbed"
                f"{' @ ' + anc if anc else ''})."
            ),
        })

    return cluster_icebergs, signals
