"""
Section 16: Leader Stocks from Leading (and Emerging Improving) Groups.

Custom Quantitative Two-Tier Leader Selection:
  - Tier 1 (Core Leading): Group in LEADING (excl. groups with Top Prob > 70 unless flagged),
    Price > $10, 50D $Vol > $10M, Close > MA20 > MA50 > MA200, Slope50 > 0, Slope200 > 0, no severe 10D gap-down.
  - Tier 2 (Emerging Pivot): Group in IMPROVING with positive tail velocity, Close > MA20 & MA50, Slope20 > 0,
    positive 3M RS vs SPY — captures institutional rotation leaders early out of market corrections.
  - Use Case 10 Walk-Forward Backtest: weekly/monthly top-N leaders vs group equal-weight, SPY, and random peers.
"""

import json
import os
import numpy as np
import pandas as pd

from .confluence import compute_atr_extension_and_plan, load_cross_engine_map

EARNINGS_JSON = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "public", "earnings_data.json")


def _load_earnings_within_5d():
    flags = {}
    if not os.path.exists(EARNINGS_JSON):
        return flags
    try:
        with open(EARNINGS_JSON, "r") as f:
            raw = json.load(f)
        for item in raw if isinstance(raw, list) else []:
            sym = str(item.get("ticker") or "").upper()
            dte = item.get("days_to_earnings")
            if sym and isinstance(dte, (int, float)) and 0 <= dte <= 5:
                flags[sym] = f"Earn T-{int(dte)}d ({item.get('earnings_timing', '')})"
    except Exception:
        pass
    return flags


def _classify_leader_triage(rec):
    """Classify a leader stock into ACTIONABLE / WAIT_PULLBACK / WATCH_ONLY using the 4-filter checklist."""
    ext_guard = str(rec.get("ext_guard") or "").upper()
    ext_flag = str(rec.get("ext_flag") or "").upper()
    atr_ext = float(rec.get("atr_ext_20") or 0.0)
    ud = float(rec.get("ud_vol_ratio") or 0.0)
    r1 = float(rec.get("ret_1d_pct") or 0.0)
    r5 = float(rec.get("ret_5d_pct") or 0.0)
    score = float(rec.get("leader_score") or 0.0)
    price = float(rec.get("price") or 0.0)
    fresh_tag = str(rec.get("fresh_tag") or "")
    tp = rec.get("trade_plan") or {}
    entry = float(tp.get("entry") or price)

    badges = rec.get("confluence_badges") or []
    tags = [str(b.get("tag") or "") for b in badges if isinstance(b, dict)]
    bull_conf_tags = [t for t in tags if t in ("WK:D", "WK:E", "AMT:HiVA", "FP:Bull", "SQZ:↑") or t.startswith("WK:D") or t.startswith("WK:E")]
    has_bull_conf = len(bull_conf_tags) > 0
    has_fp_bear = any("FP:Bear" in t for t in tags)

    pullback_target = round(entry if (0 < entry < price * 0.99) else (price * 0.96), 2)

    is_extended = (ext_guard == "EXTENDED") or (ext_flag == "EXTENDED") or (atr_ext > 2.0)
    if is_extended:
        reason = f"{atr_ext:.2f}x ATR stretched — wait near ${pullback_target:.2f}"
        focus_score = round(score * 0.85, 1)
        return {
            "triage_bucket": "WAIT_PULLBACK",
            "triage_label": "🟡 Wait Pullback",
            "triage_reason": reason,
            "focus_score": focus_score,
            "pullback_target": pullback_target,
        }

    watch_reasons = []
    if has_fp_bear:
        watch_reasons.append("FP:Bear conflict")
    if r1 <= -1.5:
        watch_reasons.append(f"Red 1D {r1:+.1f}%")
    if r5 <= -2.0:
        watch_reasons.append(f"Red 5D {r5:+.1f}%")
    if ud < 1.2 and not has_bull_conf:
        watch_reasons.append(f"Low U/D {ud:.2f}x")

    if watch_reasons:
        return {
            "triage_bucket": "WATCH_ONLY",
            "triage_label": "⚪ Watch Only",
            "triage_reason": " · ".join(watch_reasons),
            "focus_score": round(score * 0.72, 1),
            "pullback_target": pullback_target,
        }

    focus_score = round(
        min(
            99.9,
            score
            + (5.0 if ext_guard == "TIGHT" else 0.0)
            + (4.0 if ud >= 1.8 else 0.0)
            + 3.5 * len(bull_conf_tags)
            + (3.0 if fresh_tag else 0.0),
        ),
        1,
    )
    parts = [f"{ext_guard or 'OK'} {atr_ext:.2f}x ATR"]
    if ud >= 1.2:
        parts.append(f"U/D {ud:.2f}x")
    if bull_conf_tags:
        parts.append("+".join(bull_conf_tags[:2]))
    return {
        "triage_bucket": "ACTIONABLE",
        "triage_label": "🟢 Actionable Now",
        "triage_reason": " · ".join(parts),
        "focus_score": focus_score,
        "pullback_target": pullback_target,
    }


def extract_group_and_overall_leaders(live_universe, member_metrics, group_scored_map, group_meta_map, cfg, spy_close=None):
    """
    Extract percentile-ranked Leader Stocks for all qualifying groups + de-duplicated Top 20 Overall Leaders.
    """
    l_cfg = cfg["leaders"]
    min_p = float(l_cfg["min_price"])
    min_adv50 = float(l_cfg["min_adv50_dollar"])
    max_top_excl = float(l_cfg["max_top_prob_exclude"])
    ext_pct = float(l_cfg["overextension_pct50"])
    top_k_grp = int(l_cfg["top_per_group"])
    top_overall_n = int(l_cfg["top_overall"])
    sw = l_cfg["score_weights"]

    close = member_metrics["close"]
    ma20 = member_metrics["ma20"]
    ma50 = member_metrics["ma50"]
    ma200 = member_metrics["ma200"]
    s20 = member_metrics["slope_20"]
    s50 = member_metrics["slope_50"]
    s200 = member_metrics["slope_200"]
    ac50 = member_metrics["accel_50"]
    sp_s = member_metrics["spread_short"]
    sp_l = member_metrics["spread_long"]
    sp_cs = member_metrics["spread_chg_short"]
    vol = live_universe["volume"]
    ticker_meta = live_universe["membership"]["ticker_meta"]

    if close.shape[0] < 210:
        return {"group_leaders": [], "top_20": [], "qualifying_groups": []}

    adv50 = (close * vol).rolling(50, min_periods=20).mean().iloc[-1]
    c_now = close.iloc[-1]
    m20_now, m50_now, m200_now = ma20.iloc[-1], ma50.iloc[-1], ma200.iloc[-1]
    s20_now, s50_now, s200_now = s20.iloc[-1], s50.iloc[-1], s200.iloc[-1]
    ac50_now = ac50.iloc[-1]
    sps_now, spl_now, spcs_now = sp_s.iloc[-1], sp_l.iloc[-1], sp_cs.iloc[-1]

    ret_1d = close.pct_change(fill_method=None)
    ret_1d_now = ret_1d.iloc[-1].fillna(0.0) * 100.0
    ret_5d = ((close.iloc[-1] / close.iloc[-min(6, len(close) - 1)]) - 1.0).fillna(0.0) * 100.0
    ret_20d = ((close.iloc[-1] / close.iloc[-min(21, len(close) - 1)]) - 1.0).fillna(0.0) * 100.0
    ret_10d_min = ret_1d.iloc[-10:].min()
    ret_3m = (close.iloc[-1] / close.iloc[-min(63, len(close) - 1)]) - 1.0
    ret_6m = (close.iloc[-1] / close.iloc[-min(126, len(close) - 1)]) - 1.0
    ret_12m = (close.iloc[-1] / close.iloc[-min(252, len(close) - 1)]) - 1.0
    hi_52w = close.iloc[-min(252, len(close)):].max()
    pct_from_hi = ((c_now / hi_52w.replace(0, np.nan)) - 1.0) * 100.0

    # 20D Up/Down Volume Ratio + 6M Consistency (% days > MA50)
    up_vol = vol.where(ret_1d > 0, 0.0).iloc[-20:].sum()
    dn_vol = vol.where(ret_1d < 0, 0.0).iloc[-20:].sum().replace(0, np.nan)
    ud_ratio = (up_vol / dn_vol).fillna(1.2).clip(0.2, 5.0)
    cons_6m = ((close > ma50).iloc[-min(126, len(close)):].mean() * 100.0).fillna(50.0)
    vol_20d = ret_1d.iloc[-20:].std().fillna(0.02)

    if spy_close is not None and len(spy_close) > 10:
        sp_aligned = spy_close.reindex(close.index).ffill()
        spy_5d = float((sp_aligned.iloc[-1] / sp_aligned.iloc[-min(6, len(sp_aligned) - 1)]) - 1.0)
        spy_20d = float((sp_aligned.iloc[-1] / sp_aligned.iloc[-min(21, len(sp_aligned) - 1)]) - 1.0)
        spy_3m = (sp_aligned.iloc[-1] / sp_aligned.iloc[-min(63, len(sp_aligned) - 1)]) - 1.0
        spy_6m = (sp_aligned.iloc[-1] / sp_aligned.iloc[-min(126, len(sp_aligned) - 1)]) - 1.0
        spy_12m = (sp_aligned.iloc[-1] / sp_aligned.iloc[-min(252, len(sp_aligned) - 1)]) - 1.0
    else:
        bm_ew = ret_1d.mean(axis=1).fillna(0.0)
        bm_idx = (1.0 + bm_ew).cumprod()
        spy_5d = float(bm_idx.iloc[-1] / bm_idx.iloc[-min(6, len(bm_idx) - 1)] - 1.0)
        spy_20d = float(bm_idx.iloc[-1] / bm_idx.iloc[-min(21, len(bm_idx) - 1)] - 1.0)
        spy_3m = float(bm_idx.iloc[-1] / bm_idx.iloc[-min(63, len(bm_idx) - 1)] - 1.0)
        spy_6m = float(bm_idx.iloc[-1] / bm_idx.iloc[-min(126, len(bm_idx) - 1)] - 1.0)
        spy_12m = float(bm_idx.iloc[-1] / bm_idx.iloc[-min(252, len(bm_idx) - 1)] - 1.0)

    earn_5d_map = _load_earnings_within_5d()

    # Select Leading groups + Emerging Improving groups
    qualifying = []
    for g_name, g_df in group_scored_map.items():
        if g_df.empty:
            continue
        last = g_df.iloc[-1]
        meta = group_meta_map.get(g_name, {})
        quad = str(last.get("quadrant", "Lagging"))
        vel = float(last.get("velocity", 0.0))
        top_p = float(meta.get("top_prob", 25.0))
        is_leading = quad == "Leading"
        is_emerging = quad == "Improving" and vel > 0.05 and float(last.get("br_momentum", 100.0)) > 100.2
        if not (is_leading or is_emerging):
            continue
        qualifying.append({
            "group": g_name,
            "kind": meta.get("kind", "Sector"),
            "quadrant": quad,
            "tier": "CORE_LEADING" if is_leading else "EMERGING_IMPROVING",
            "x": round(float(last["br_ratio"]), 2),
            "y": round(float(last["br_momentum"]), 2),
            "distance": round(float(last["distance"]), 2),
            "days_in_quad": int(last["days_in_quad"]),
            "top_prob": round(top_p, 1),
            "top_warning": bool(top_p > max_top_excl),
            "members": meta.get("members", []),
        })

    qualifying.sort(key=lambda g: (0 if g["tier"] == "CORE_LEADING" else 1, -g["distance"], -g["days_in_quad"]))

    high_df = live_universe.get("high") if isinstance(live_universe, dict) else None
    low_df = live_universe.get("low") if isinstance(live_universe, dict) else None
    cross_map = load_cross_engine_map()
    group_leaders_out = []
    overall_pool = {}

    for grp in qualifying:
        members = [m for m in grp["members"] if m in close.columns]
        if not members:
            continue

        # Equal-weighted group returns for vs-group relative strength
        g_3m = float(ret_3m.reindex(members).median()) if members else 0.0
        g_6m = float(ret_6m.reindex(members).median()) if members else 0.0
        g_12m = float(ret_12m.reindex(members).median()) if members else 0.0
        g_vol_med = float(vol_20d.reindex(members).median()) if members else 0.02

        raw_rows = []
        for sym in members:
            p_now = float(c_now.get(sym, np.nan))
            a50 = float(adv50.get(sym, np.nan))
            if not (np.isfinite(p_now) and np.isfinite(a50)):
                continue
            if p_now < min_p or a50 < min_adv50:
                continue

            v20, v50, v200 = float(m20_now.get(sym, np.nan)), float(m50_now.get(sym, np.nan)), float(m200_now.get(sym, np.nan))
            if not (np.isfinite(v20) and np.isfinite(v50) and np.isfinite(v200)):
                continue

            sl20 = float(s20_now.get(sym, 0.0))
            sl50 = float(s50_now.get(sym, 0.0))
            sl200 = float(s200_now.get(sym, 0.0))
            acc50 = float(ac50_now.get(sym, 0.0))
            gap_min = float(ret_10d_min.get(sym, 0.0))
            if gap_min <= -0.10:
                continue

            if grp["tier"] == "CORE_LEADING":
                if not (p_now > v20 > v50 > v200 and sl50 > 0 and sl200 > 0):
                    continue
            else:
                # Tier 2 Emerging Leader filter: reclaimed MA20 & MA50 with positive MA20 & MA200/RS tailwind
                rs3_b = float(ret_3m.get(sym, 0.0) - spy_3m)
                if not (p_now > v20 and p_now > v50 and sl20 > 0 and rs3_b > 0):
                    continue

            rs3_vs_grp = (float(ret_3m.get(sym, 0.0)) - g_3m) * 100.0
            rs6_vs_grp = (float(ret_6m.get(sym, 0.0)) - g_6m) * 100.0
            rs12_vs_grp = (float(ret_12m.get(sym, 0.0)) - g_12m) * 100.0
            rs3_vs_bm = (float(ret_3m.get(sym, 0.0)) - spy_3m) * 100.0
            rs6_vs_bm = (float(ret_6m.get(sym, 0.0)) - spy_6m) * 100.0
            rs12_vs_bm = (float(ret_12m.get(sym, 0.0)) - spy_12m) * 100.0
            r1 = round(float(ret_1d_now.get(sym, 0.0)), 2)
            r5 = round(float(ret_5d.get(sym, 0.0)), 2)
            rs5_bm = round(r5 - spy_5d * 100.0, 2)
            rs20_bm = round(float(ret_20d.get(sym, 0.0)) - spy_20d * 100.0, 2)
            fresh_score = 0.35 * r1 + 0.40 * rs5_bm + 0.25 * rs20_bm
            fresh_tag = "🚀 Fresh Today" if r1 >= 2.0 else ("🔥 5D Surge" if rs5_bm >= 4.0 else "")

            rs_blend = 0.5 * (0.4 * rs3_vs_grp + 0.3 * rs6_vs_grp + 0.3 * rs12_vs_grp) + 0.5 * (0.4 * rs3_vs_bm + 0.3 * rs6_vs_bm + 0.3 * rs12_vs_bm)
            pct_hi = float(pct_from_hi.get(sym, -20.0))
            dist_ma50 = ((p_now / v50) - 1.0) * 100.0
            ext_flag = "EXTENDED" if dist_ma50 > ext_pct else ("IDEAL" if dist_ma50 <= 12.0 else "NORMAL")
            vol_pen = max(0.0, (float(vol_20d.get(sym, 0.02)) - g_vol_med) * 100.0) * 2.5

            sp_tail = [round(float(x), 2) for x in close[sym].iloc[-30:].dropna().tolist()]
            tinfo = ticker_meta.get(sym, {})
            notes = []
            if sym in earn_5d_map:
                notes.append(earn_5d_map[sym])
            if len(tinfo.get("themes", [])) > 1:
                notes.append(f"Multi-theme: {', '.join(tinfo['themes'])}")
            elif len(tinfo.get("themes", [])) == 1:
                notes.append(f"Theme: {tinfo['themes'][0]}")
            if grp["top_warning"]:
                notes.append(f"Group TopProb {grp['top_prob']}%")

            ext_plan = compute_atr_extension_and_plan(
                close[sym],
                high_s=high_df[sym] if (isinstance(high_df, pd.DataFrame) and sym in high_df.columns) else None,
                low_s=low_df[sym] if (isinstance(low_df, pd.DataFrame) and sym in low_df.columns) else None,
                ma20_val=v20,
                ma50_val=v50,
            )
            cm = cross_map.get(sym, {})
            if grp.get("mtf_badge"):
                notes.append(grp["mtf_badge"])

            raw_rows.append({
                "group": grp["group"],
                "group_tier": grp["tier"],
                "group_quadrant": grp["quadrant"],
                "group_x": grp["x"],
                "group_y": grp["y"],
                "group_mtf_badge": grp.get("mtf_badge", ""),
                "ticker": sym,
                "company": tinfo.get("name", sym),
                "price": round(p_now, 2),
                "pct_above_20": round(((p_now / v20) - 1.0) * 100.0, 1),
                "pct_above_50": round(dist_ma50, 1),
                "pct_above_200": round(((p_now / v200) - 1.0) * 100.0, 1),
                "slope_50": round(sl50, 2),
                "slope_200": round(sl200, 2),
                "accel_50": round(acc50, 2),
                "rs_3m_bm": round(rs3_vs_bm, 1),
                "rs_6m_bm": round(rs6_vs_bm, 1),
                "rs_12m_bm": round(rs12_vs_bm, 1),
                "ret_1d_pct": r1,
                "ret_5d_pct": r5,
                "rs_5d_bm": rs5_bm,
                "fresh_tag": fresh_tag,
                "pct_from_52w_high": round(pct_hi, 1),
                "ext_flag": ext_flag,
                "atr14": ext_plan["atr14"],
                "atr_ext_20": ext_plan["atr_ext_20"],
                "ext_guard": ext_plan["ext_guard"],
                "trade_plan": ext_plan["trade_plan"],
                "confluence_badges": cm.get("badges", []),
                "confluence_count": int(cm.get("confluence_count", 0)),
                "ud_vol_ratio": round(float(ud_ratio.get(sym, 1.0)), 2),
                "consistency_6m": round(float(cons_6m.get(sym, 50.0)), 1),
                "market_cap_b": round(float(tinfo.get("market_cap", 0.0)) / 1e9, 2),
                "notes": " | ".join(notes) if notes else "Clean Leader",
                "sparkline": sp_tail,
                "_f_trend": sl50 * 0.5 + sl200 * 0.35 + max(-2.0, acc50) * 0.15,
                "_f_exp": float(sps_now.get(sym, 0.0)) * 0.4 + float(spl_now.get(sym, 0.0)) * 0.4 + float(spcs_now.get(sym, 0.0)) * 0.2,
                "_f_rs": rs_blend,
                "_f_hi": pct_hi,
                "_f_acc": float(ud_ratio.get(sym, 1.0)),
                "_f_cons": float(cons_6m.get(sym, 50.0)),
                "_f_fresh": fresh_score,
                "_vol_pen": vol_pen + (6.0 if ext_flag == "EXTENDED" else 0.0),
            })

        if not raw_rows:
            continue

        rdf = pd.DataFrame(raw_rows)
        # Percentile rank within the group (0-100) for each sub-component
        r_trend = rdf["_f_trend"].rank(pct=True) * 100.0
        r_exp = rdf["_f_exp"].rank(pct=True) * 100.0
        r_rs = rdf["_f_rs"].rank(pct=True) * 100.0
        r_hi = rdf["_f_hi"].rank(pct=True) * 100.0
        r_acc = rdf["_f_acc"].rank(pct=True) * 100.0
        r_cons = rdf["_f_cons"].rank(pct=True) * 100.0
        r_fresh = rdf["_f_fresh"].rank(pct=True) * 100.0

        base_score = (
            sw["trend"] * r_trend
            + sw["expansion"] * r_exp
            + sw["rs"] * r_rs
            + sw["high52w"] * r_hi
            + sw["accum"] * r_acc
            + sw["consistency"] * r_cons
        )
        raw_score = (0.78 * base_score + 0.22 * r_fresh - rdf["_vol_pen"]).clip(5.0, 99.5)
        rdf["leader_score"] = raw_score.round(1)
        rdf = rdf.sort_values(["leader_score", "rs_3m_bm"], ascending=[False, False]).reset_index(drop=True)
        rdf["rank_in_group"] = np.arange(1, len(rdf) + 1)

        drop_cols = [c for c in rdf.columns if c.startswith("_")]
        clean_recs = rdf.drop(columns=drop_cols).head(top_k_grp).to_dict(orient="records")
        group_leaders_out.append({
            **{k: v for k, v in grp.items() if k != "members"},
            "leaders": clean_recs,
            "total_eligible_leaders": int(len(rdf)),
        })

        for rec in clean_recs:
            rec.update(_classify_leader_triage(rec))
            t_sym = rec["ticker"]
            if t_sym not in overall_pool or rec["leader_score"] > overall_pool[t_sym]["leader_score"]:
                overall_pool[t_sym] = rec

    top_20 = sorted(overall_pool.values(), key=lambda x: (-x["leader_score"], -x["rs_3m_bm"]))[:top_overall_n]
    actionable = sorted([r for r in top_20 if r.get("triage_bucket") == "ACTIONABLE"], key=lambda x: -float(x.get("focus_score") or 0.0))
    wait_pullback = sorted([r for r in top_20 if r.get("triage_bucket") == "WAIT_PULLBACK"], key=lambda x: -float(x.get("leader_score") or 0.0))
    watch_only = sorted([r for r in top_20 if r.get("triage_bucket") == "WATCH_ONLY"], key=lambda x: -float(x.get("leader_score") or 0.0))
    return {
        "qualifying_groups": [{k: v for k, v in g.items() if k != "members"} for g in qualifying],
        "group_leaders": group_leaders_out,
        "top_20": top_20,
        "focus_triage": {
            "actionable": actionable,
            "wait_pullback": wait_pullback,
            "watch_only": watch_only,
            "counts": {
                "actionable": len(actionable),
                "wait_pullback": len(wait_pullback),
                "watch_only": len(watch_only),
            },
        },
    }


def backtest_leader_selection_usecase10(live_universe, member_metrics, group_scored_map, group_meta_map, cfg, spy_close=None):
    """
    Section 16.5 Use Case 10: Walk-forward monthly-rebalanced Top-N Leader selection backtest (2022-2026)
    vs (a) Equal-Weight Group, (b) Benchmark (SPY / Universe EW), and (c) Random Peers from same groups.
    Reports leader-selection precision (% picks outperforming their own group over 4-13W).
    """
    close = member_metrics["close"]
    ma20, ma50, ma200 = member_metrics["ma20"], member_metrics["ma50"], member_metrics["ma200"]
    s50, s200 = member_metrics["slope_50"], member_metrics["slope_200"]
    elig = live_universe["eligible"]
    tx_cost = float(cfg["backtest"].get("tx_cost_bps", 10.0)) / 10000.0

    dates = close.index
    if len(dates) < 280:
        return {"n_rebalances": 0}

    # Pre-align SPY / benchmark daily close
    if spy_close is not None and len(spy_close) > 10:
        bm_close = spy_close.reindex(dates).ffill()
    else:
        bm_ret_s = close.pct_change(fill_method=None).where(elig).mean(axis=1).fillna(0.0)
        bm_close = (1.0 + bm_ret_s).cumprod() * 100.0

    # Monthly rebalance indices starting after 252 warmup bars
    rebal_indices = []
    last_ym = None
    for idx_i in range(252, len(dates) - 25):
        ym = (dates[idx_i].year, dates[idx_i].month)
        if ym != last_ym:
            rebal_indices.append(idx_i)
            last_ym = ym

    rng = np.random.default_rng(101)
    picks_1w, picks_4w, picks_13w = [], [], []
    grp_4w, grp_13w, bm_4w, rnd_4w = [], [], [], []
    outperf_grp_4w = []

    strat_eq = [1.0]
    bm_eq = [1.0]

    for r_i in rebal_indices:
        # Next-day open / close realism: entry at r_i + 1 close, horizon 20 bars (~4W), 63 bars (~13W)
        entry_i = r_i + 1
        exit4_i = min(len(dates) - 1, entry_i + 20)
        exit13_i = min(len(dates) - 1, entry_i + 63)
        exit1_i = min(len(dates) - 1, entry_i + 5)

        dt = dates[r_i]
        # Find active Leading / Improving groups on date dt
        active_members = []
        for g_name, g_df in group_scored_map.items():
            if dt not in g_df.index:
                continue
            row = g_df.loc[dt]
            if row["quadrant"] in ("Leading", "Improving") and float(row["br_momentum"]) >= 99.8:
                active_members.extend([m for m in group_meta_map[g_name]["members"] if m in close.columns])

        active_members = sorted(set(active_members))
        if len(active_members) < 8:
            active_members = [c for c in close.columns if bool(elig.iloc[r_i].get(c, False))]

        if not active_members:
            continue

        # Vectorized cross-sectional leader ranking on date r_i (zero lookahead!)
        c_r = close[active_members].iloc[r_i]
        m20_r = ma20[active_members].iloc[r_i]
        m50_r = ma50[active_members].iloc[r_i]
        m200_r = ma200[active_members].iloc[r_i]
        sl50_r = s50[active_members].iloc[r_i]
        sl200_r = s200[active_members].iloc[r_i]
        rs3_r = (close[active_members].iloc[r_i] / close[active_members].iloc[max(0, r_i - 63)]) - 1.0
        rs6_r = (close[active_members].iloc[r_i] / close[active_members].iloc[max(0, r_i - 126)]) - 1.0
        el_r = elig[active_members].iloc[r_i]

        aligned_mask = el_r & (c_r > 10.0) & (c_r > m20_r) & (m20_r > m50_r) & (c_r > m200_r) & (sl50_r > 0) & (sl200_r > 0)
        cand_syms = aligned_mask[aligned_mask].index.tolist()
        if len(cand_syms) < 3:
            # Fallback to Improving-tier filter (Close > MA50 & positive 3M RS)
            alt_mask = el_r & (c_r > 10.0) & (c_r > m50_r) & (rs3_r > 0)
            cand_syms = alt_mask[alt_mask].index.tolist()
        if not cand_syms:
            continue

        score_s = (0.5 * rs3_r[cand_syms].rank(pct=True) + 0.3 * rs6_r[cand_syms].rank(pct=True) + 0.2 * sl50_r[cand_syms].rank(pct=True))
        top_picks = score_s.sort_values(ascending=False).head(10).index.tolist()

        # Group Equal-Weight forward returns across all eligible active_members
        g_elig = [m for m in active_members if bool(el_r.get(m, False)) and np.isfinite(close[m].iloc[entry_i]) and np.isfinite(close[m].iloc[exit4_i])]
        if not g_elig:
            continue

        def _fwd(syms, ei, xi):
            vals = ((close[syms].iloc[xi] / close[syms].iloc[ei]) - 1.0).dropna().values
            return float(np.mean(vals)) if len(vals) else 0.0

        p1 = _fwd(top_picks, entry_i, exit1_i) - 2.0 * tx_cost
        p4 = _fwd(top_picks, entry_i, exit4_i) - 2.0 * tx_cost
        p13 = _fwd(top_picks, entry_i, exit13_i) - 2.0 * tx_cost
        g4 = _fwd(g_elig, entry_i, exit4_i)
        g13 = _fwd(g_elig, entry_i, exit13_i)
        rnd_syms = rng.choice(g_elig, size=min(len(top_picks), len(g_elig)), replace=False).tolist()
        r4 = _fwd(rnd_syms, entry_i, exit4_i) - 2.0 * tx_cost
        b4 = float((bm_close.iloc[exit4_i] / bm_close.iloc[entry_i]) - 1.0)

        picks_1w.append(p1)
        picks_4w.append(p4)
        picks_13w.append(p13)
        grp_4w.append(g4)
        grp_13w.append(g13)
        rnd_4w.append(r4)
        bm_4w.append(b4)
        outperf_grp_4w.append(1.0 if p4 > g4 else 0.0)
        strat_eq.append(strat_eq[-1] * (1.0 + p4))
        bm_eq.append(bm_eq[-1] * (1.0 + b4))

    if not picks_4w:
        return {"n_rebalances": 0}

    eq_arr = np.array(strat_eq)
    pk = np.maximum.accumulate(eq_arr)
    max_dd = float(np.min(eq_arr / pk - 1.0) * 100.0)
    years = max(0.5, len(picks_4w) / 12.0)
    cagr = (eq_arr[-1] ** (1.0 / years) - 1.0) * 100.0
    bm_arr = np.array(bm_eq)
    bm_cagr = (bm_arr[-1] ** (1.0 / years) - 1.0) * 100.0
    p4_arr = np.array(picks_4w)
    sharpe = float((p4_arr.mean() / (p4_arr.std() + 1e-6)) * np.sqrt(12.0))

    return {
        "n_rebalances": len(picks_4w),
        "leader_precision_vs_group_pct": round(float(np.mean(outperf_grp_4w) * 100.0), 1),
        "avg_1w_pct": round(float(np.mean(picks_1w) * 100.0), 2),
        "avg_4w_pct": round(float(np.mean(picks_4w) * 100.0), 2),
        "avg_13w_pct": round(float(np.mean(picks_13w) * 100.0), 2),
        "group_4w_pct": round(float(np.mean(grp_4w) * 100.0), 2),
        "group_13w_pct": round(float(np.mean(grp_13w) * 100.0), 2),
        "random_4w_pct": round(float(np.mean(rnd_4w) * 100.0), 2),
        "benchmark_4w_pct": round(float(np.mean(bm_4w) * 100.0), 2),
        "cagr_pct": round(cagr, 1),
        "benchmark_cagr_pct": round(bm_cagr, 1),
        "sharpe": round(sharpe, 2),
        "max_dd_pct": round(max_dd, 1),
        "period": f"{dates[rebal_indices[0]].date()}..{dates[rebal_indices[-1]].date()}",
    }
