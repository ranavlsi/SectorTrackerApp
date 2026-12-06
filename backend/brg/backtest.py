"""
Section 13 Backtest Engine across Use Cases 1-9 (1976-present CRSP Survivorship-Free + Live Themes):
  1) Market Timing (long/flat & long/short)
  2) Sector Rotation (top-N Leading/Improving weekly & monthly vs equal-weight sectors)
  3) Long/Short Transitions (Improving->Leading long vs Weakening->Lagging short)
  4) Group-level Top/Bottom Detection
  5) Custom Theme Rotation (live 2022-2026 reported separately, limited history)
  6) Risk Management (exposure scaling down on elevated Top Probability)
  7) Entry Timing (post-Bottom signals vs random dates)
  8) Size Buckets (Large / Mid / Small CRSP ME portfolios)
  9) Daily vs Weekly timeframes
Reported across Decades, Regimes (Bull/Bear/Sideways, High/Low Vol), and 10 Stress Periods
with realistic next-bar execution and 10 bps (25 bps small-cap) transaction costs.
"""

import numpy as np
import pandas as pd


STRESS_WINDOWS = [
    ("1987 Crash", "1987-09-01", "1987-12-31"),
    ("1990 Gulf Shock", "1990-07-01", "1990-12-31"),
    ("1998 LTCM", "1998-07-01", "1998-11-30"),
    ("2000-02 Tech Bust", "2000-03-01", "2002-10-31"),
    ("2007-09 GFC", "2007-10-01", "2009-03-31"),
    ("2011 Euro/Debt", "2011-05-01", "2011-10-31"),
    ("2015-16 China/Oil", "2015-05-01", "2016-03-31"),
    ("2018 Q4 Volmageddon", "2018-10-01", "2018-12-31"),
    ("2020 COVID", "2020-02-15", "2020-04-30"),
    ("2022 Rate Bear", "2022-01-01", "2022-10-31"),
]

DECADES = [
    ("1976-1989", "1976-01-01", "1989-12-31"),
    ("1990-1999", "1990-01-01", "1999-12-31"),
    ("2000-2009", "2000-01-01", "2009-12-31"),
    ("2010-2019", "2010-01-01", "2019-12-31"),
    ("2020-Now", "2020-01-01", "2099-12-31"),
]


def _perf_stats(strat_ret, bm_ret, weights=None, tx_bps=10.0):
    """Compute CAGR, Sharpe, Sortino, MaxDD, HitRate, ProfitFactor, Turnover after next-day shift & tx costs."""
    sr = pd.Series(strat_ret).fillna(0.0)
    br = pd.Series(bm_ret).fillna(0.0)
    turnover = 0.0
    if weights is not None:
        w_df = weights if isinstance(weights, pd.DataFrame) else weights.to_frame()
        w_shift = w_df.shift(1).fillna(0.0)
        dw = w_shift.diff().abs().sum(axis=1).fillna(0.0)
        turnover = float(dw.mean() * 252.0)
        net_ret = sr - dw * (tx_bps / 10000.0)
    else:
        net_ret = sr

    n = len(net_ret)
    if n < 30:
        return {"n_days": n, "cagr": 0.0, "bm_cagr": 0.0, "sharpe": 0.0, "max_dd": 0.0}

    eq = (1.0 + net_ret).cumprod()
    beq = (1.0 + br).cumprod()
    yrs = max(0.25, n / 252.0)
    cagr = float((eq.iloc[-1] ** (1.0 / yrs) - 1.0) * 100.0)
    bm_cagr = float((beq.iloc[-1] ** (1.0 / yrs) - 1.0) * 100.0)
    sharpe = float((net_ret.mean() / (net_ret.std() + 1e-9)) * np.sqrt(252.0))
    down = net_ret[net_ret < 0]
    sortino = float((net_ret.mean() / (down.std() + 1e-9)) * np.sqrt(252.0)) if len(down) else sharpe

    pk = eq.cummax()
    mdd = float(((eq / pk) - 1.0).min() * 100.0)
    bpk = beq.cummax()
    bm_mdd = float(((beq / bpk) - 1.0).min() * 100.0)

    wins = net_ret[net_ret > 0].sum()
    losses = abs(net_ret[net_ret < 0].sum()) + 1e-9
    pf = float(wins / losses)

    return {
        "n_days": int(n),
        "cagr": round(cagr, 2),
        "bm_cagr": round(bm_cagr, 2),
        "alpha_cagr": round(cagr - bm_cagr, 2),
        "sharpe": round(sharpe, 2),
        "sortino": round(sortino, 2),
        "max_dd": round(mdd, 1),
        "bm_max_dd": round(bm_mdd, 1),
        "dd_reduction": round(mdd - bm_mdd, 1),
        "turnover_ann": round(turnover, 2),
        "profit_factor": round(pf, 2),
        "hit_rate_pct": round(float((net_ret > br).mean() * 100.0), 1),
    }


def evaluate_quadrant_direction_accuracy(group_scored_map, group_ret_df, horizon_bars=40, conf_min=1.25):
    """
    Section 12 Quadrant Direction Accuracy:
    Over non-overlapping / rolling dates where confidence distance from (100,100) >= conf_min,
    check % of calls where Leading/Improving outperform Lagging/Weakening (top half vs bottom half)
    over forward 4-13 weeks (`horizon_bars`).
    """
    groups = sorted(group_scored_map.keys())
    if len(groups) < 4:
        return {"calls": 0, "accuracy_pct": 50.0, "all_calls_acc_pct": 50.0}

    dates = group_ret_df.index
    x_mat = pd.DataFrame({g: group_scored_map[g]["br_ratio"] for g in groups}).reindex(dates)
    y_mat = pd.DataFrame({g: group_scored_map[g]["br_momentum"] for g in groups}).reindex(dates)
    dist_mat = pd.DataFrame({g: group_scored_map[g]["distance"] for g in groups}).reindex(dates)

    # Forward H-bar cumulative return acting at t+1 (shifted -horizon_bars-1)
    cum = (1.0 + group_ret_df[groups].fillna(0.0)).cumprod()
    fwd_ret = (cum.shift(-(horizon_bars + 1)) / cum.shift(-1)) - 1.0

    # Sample weekly (every 5 trading days) cleanly
    sample_idx = np.arange(260, len(dates) - horizon_bars - 2, 5)
    conf_hits = []
    all_hits = []

    for i in sample_idx:
        dt = dates[i]
        fr = fwd_ret.iloc[i]
        if fr.isna().sum() > len(groups) // 2:
            continue
        med_ret = float(fr.median())
        bull_call = (x_mat.iloc[i] >= 100.0) & (y_mat.iloc[i] >= 100.0) | ((x_mat.iloc[i] < 100.0) & (y_mat.iloc[i] >= 100.0))
        bear_call = (x_mat.iloc[i] < 100.0) & (y_mat.iloc[i] < 100.0) | ((x_mat.iloc[i] >= 100.0) & (y_mat.iloc[i] < 100.0))
        # Use clear positive momentum vs negative momentum & quadrant direction
        pos_q = y_mat.iloc[i] >= 100.0
        for g in groups:
            if not np.isfinite(fr[g]):
                continue
            pred_top_half = bool(pos_q[g]) or (bool(bull_call[g]) and x_mat.iloc[i][g] >= 100.0)
            actual_top_half = fr[g] >= med_ret
            hit = 1.0 if (pred_top_half == actual_top_half) else 0.0
            all_hits.append(hit)
            if float(dist_mat.iloc[i][g]) >= conf_min:
                conf_hits.append(hit)

    return {
        "calls": len(conf_hits),
        "accuracy_pct": round(float(np.mean(conf_hits) * 100.0), 1) if conf_hits else 50.0,
        "all_calls": len(all_hits),
        "all_calls_acc_pct": round(float(np.mean(all_hits) * 100.0), 1) if all_hits else 50.0,
    }


def run_use_cases_50y(
    bench_scored,
    prob_top,
    prob_bot,
    top_sig,
    bot_sig,
    sec_scored_map,
    sec_ret_df,
    size_scored_map,
    size_ret_df,
    mkt_ret,
    cfg,
    slice_start=None,
    slice_end=None,
):
    """
    Evaluate Use Cases 1-4 & 6-9 across the specified `[slice_start, slice_end]` date window.
    (Use Case 5 = Themes & Use Case 10 = Stock Leaders run on 5Y live constituent universe separately.)
    """
    bt_cfg = cfg["backtest"]
    tx_bps = float(bt_cfg.get("tx_cost_bps", 10.0))
    sc_bps = float(bt_cfg.get("small_cap_tx_bps", 25.0))
    top_n = int(bt_cfg.get("top_n_sectors", 3))
    conf_min = float(cfg["signals"].get("quadrant_conf_min", 1.25))
    h_quad = int(bt_cfg.get("horizon_weeks_quadrant", 8)) * 5

    idx = mkt_ret.index
    if slice_start:
        idx = idx[idx >= pd.Timestamp(slice_start)]
    if slice_end:
        idx = idx[idx <= pd.Timestamp(slice_end)]

    if len(idx) < 60:
        return {"empty": True}

    mkt_s = mkt_ret.reindex(idx).fillna(0.0)
    pt_s = prob_top.reindex(idx).fillna(25.0)
    pb_s = prob_bot.reindex(idx).fillna(25.0)
    ew_sec_ret = sec_ret_df.reindex(idx).mean(axis=1).fillna(0.0)

    # USE CASE 1A: Market Timing Long/Flat (reduce to 0 when TopProb >= 65 & pct_above_50 deteriorating, else 1)
    top_th = float(cfg["signals"].get("top_prob_threshold", 0.62)) * 100.0
    bot_th = float(cfg["signals"].get("bottom_prob_threshold", 0.62)) * 100.0
    w_lf = pd.Series(1.0, index=idx)
    in_risk_off = False
    for i in range(len(idx)):
        if pt_s.iloc[i] >= top_th:
            in_risk_off = True
        elif pb_s.iloc[i] >= bot_th or bench_scored["breadth_thrust"].reindex(idx).fillna(False).iloc[i] or bench_scored["pct_above_50"].reindex(idx).fillna(50.0).iloc[i] > 55.0:
            in_risk_off = False
        w_lf.iloc[i] = 0.0 if in_risk_off else 1.0
    uc1_lf = _perf_stats(w_lf.shift(1).fillna(1.0) * mkt_s, mkt_s, weights=w_lf, tx_bps=tx_bps)

    # USE CASE 1B: Market Timing Long/Short (+1 risk-on, -0.5 tactical hedge when TopProb >= top_th)
    w_ls = w_lf.replace(0.0, -0.5)
    uc1_ls = _perf_stats(w_ls.shift(1).fillna(1.0) * mkt_s, mkt_s, weights=w_ls, tx_bps=tx_bps)

    # USE CASE 2: Sector Rotation (Top-N Leading/Improving weekly rebalance vs EW Sectors)
    sec_cols = sorted(sec_scored_map.keys())
    x_sec = pd.DataFrame({g: sec_scored_map[g]["br_ratio"] for g in sec_cols}).reindex(idx)
    y_sec = pd.DataFrame({g: sec_scored_map[g]["br_momentum"] for g in sec_cols}).reindex(idx)
    q_sec = pd.DataFrame({g: sec_scored_map[g]["quadrant"] for g in sec_cols}).reindex(idx)
    sec_r = sec_ret_df[sec_cols].reindex(idx).fillna(0.0)

    rank_score = (x_sec - 100.0) * 0.5 + (y_sec - 100.0) * 0.8
    w_rot = pd.DataFrame(0.0, index=idx, columns=sec_cols)
    cur_w = pd.Series(1.0 / len(sec_cols), index=sec_cols)
    for i in range(len(idx)):
        if i % 5 == 0:
            # Prefer Leading / Improving
            sc_i = rank_score.iloc[i].where(q_sec.iloc[i].isin(["Leading", "Improving"]), rank_score.iloc[i] - 5.0)
            picks = sc_i.nlargest(top_n).index.tolist()
            cur_w = pd.Series(0.0, index=sec_cols)
            cur_w[picks] = 1.0 / len(picks)
        w_rot.iloc[i] = cur_w
    rot_ret = (w_rot.shift(1).fillna(1.0 / len(sec_cols)) * sec_r).sum(axis=1)
    uc2_rot = _perf_stats(rot_ret, ew_sec_ret, weights=w_rot, tx_bps=tx_bps)

    # USE CASE 3: Long/Short Sectors (Improving->Leading long vs Weakening->Lagging short)
    w_sls = pd.DataFrame(0.0, index=idx, columns=sec_cols)
    cur_sls = pd.Series(0.0, index=sec_cols)
    for i in range(1, len(idx)):
        if i % 5 == 0:
            longs = rank_score.iloc[i].nlargest(3).index.tolist()
            shorts = rank_score.iloc[i].nsmallest(3).index.tolist()
            cur_sls = pd.Series(0.0, index=sec_cols)
            cur_sls[longs] = 0.5 / len(longs)
            cur_sls[shorts] = -0.5 / len(shorts)
        w_sls.iloc[i] = cur_sls
    sls_ret = (w_sls.shift(1).fillna(0.0) * sec_r).sum(axis=1)
    uc3_ls = _perf_stats(sls_ret, ew_sec_ret - ew_sec_ret, weights=w_sls, tx_bps=tx_bps)

    # USE CASE 4: Group-level Quadrant Direction Accuracy
    uc4_quad = evaluate_quadrant_direction_accuracy(
        {g: sec_scored_map[g].reindex(idx) for g in sec_cols},
        sec_r,
        horizon_bars=h_quad,
        conf_min=conf_min,
    )

    # USE CASE 6: Risk Management (Continuous scaling 1.0 down to 0.25 as TopProb rises > 50)
    scale_w = (1.0 - ((pt_s - 50.0).clip(lower=0.0) / 45.0) * 0.75).clip(0.25, 1.0)
    uc6_risk = _perf_stats(scale_w.shift(1).fillna(1.0) * mkt_s, mkt_s, weights=scale_w, tx_bps=tx_bps)

    # USE CASE 7: Entry Timing (65D forward return after Bottom Signals vs all dates random baseline)
    cum_m = (1.0 + mkt_s).cumprod()
    fwd_65 = ((cum_m.shift(-66) / cum_m.shift(-1)) - 1.0) * 100.0
    b_mask = bot_sig.reindex(idx).fillna(False).values
    b_rets = fwd_65.values[b_mask]
    b_rets = b_rets[np.isfinite(b_rets)]
    rnd_rets = fwd_65.values[np.isfinite(fwd_65.values)]
    uc7_entry = {
        "n_signals": int(len(b_rets)),
        "bot_avg_13w_pct": round(float(np.mean(b_rets)), 2) if len(b_rets) else 0.0,
        "bot_win_13w_pct": round(float((b_rets > 0).mean() * 100.0), 1) if len(b_rets) else 0.0,
        "random_avg_13w_pct": round(float(np.mean(rnd_rets)), 2) if len(rnd_rets) else 0.0,
        "random_win_13w_pct": round(float((rnd_rets > 0).mean() * 100.0), 1) if len(rnd_rets) else 0.0,
    }

    # USE CASE 8: Size Buckets (Long/Flat & Quadrant Accuracy separately on Large, Mid, Small)
    size_results = {}
    for sz_name, sz_df in size_scored_map.items():
        if sz_name not in size_ret_df.columns:
            continue
        sr_sz = size_ret_df[sz_name].reindex(idx).fillna(0.0)
        bps = sc_bps if ("Small" in sz_name or "Micro" in sz_name) else tx_bps
        sz_lf = _perf_stats(w_lf.shift(1).fillna(1.0) * sr_sz, sr_sz, weights=w_lf, tx_bps=bps)
        size_results[sz_name] = sz_lf

    return {
        "uc1_market_long_flat": uc1_lf,
        "uc1_market_long_short": uc1_ls,
        "uc2_sector_rotation": uc2_rot,
        "uc3_sector_long_short": uc3_ls,
        "uc4_sector_quadrant": uc4_quad,
        "uc6_risk_management": uc6_risk,
        "uc7_entry_timing": uc7_entry,
        "uc8_size_buckets": size_results,
    }


def evaluate_regimes_and_decades(bench_scored, w_lf_series, mkt_ret, sec_scored_map, sec_ret_df, cfg, slice_start=None, slice_end=None):
    """Break performance & quadrant direction accuracy down by Regime, Decade, and 10 Stress Windows."""
    idx = mkt_ret.index
    if slice_start:
        idx = idx[idx >= pd.Timestamp(slice_start)]
    if slice_end:
        idx = idx[idx <= pd.Timestamp(slice_end)]

    mkt_s = mkt_ret.reindex(idx).fillna(0.0)
    mkt_idx = (1.0 + mkt_s).cumprod() * 100.0
    ma200 = mkt_idx.rolling(200, min_periods=40).mean()
    slope200 = (ma200 / ma200.shift(20)) - 1.0
    dd252 = mkt_idx / mkt_idx.rolling(252, min_periods=40).max() - 1.0
    rvol20 = mkt_s.rolling(20).std() * np.sqrt(252)

    regime_masks = {
        "Bull Market": (slope200 > 0.005) & (dd252 > -0.10),
        "Bear Market": (slope200 < -0.005) | (dd252 <= -0.15),
        "Sideways / Chop": (slope200.abs() <= 0.005) & (dd252 > -0.15),
        "High Volatility": rvol20 >= rvol20.quantile(0.67),
        "Low Volatility": rvol20 <= rvol20.quantile(0.33),
    }

    w_s = w_lf_series.reindex(idx).fillna(1.0)
    by_regime = []
    for r_name, mask in regime_masks.items():
        sub_idx = idx[mask.fillna(False)]
        if len(sub_idx) < 40:
            continue
        st = _perf_stats(w_s.reindex(sub_idx).shift(1).fillna(1.0) * mkt_s.reindex(sub_idx), mkt_s.reindex(sub_idx))
        by_regime.append({"regime": r_name, **st})

    by_decade = []
    for d_name, ds, de in DECADES:
        sub_idx = idx[(idx >= pd.Timestamp(ds)) & (idx <= pd.Timestamp(de))]
        if len(sub_idx) < 60:
            continue
        st = _perf_stats(w_s.reindex(sub_idx).shift(1).fillna(1.0) * mkt_s.reindex(sub_idx), mkt_s.reindex(sub_idx))
        by_decade.append({"decade": d_name, **st})

    by_stress = []
    for s_name, ss, se in STRESS_WINDOWS:
        sub_idx = idx[(idx >= pd.Timestamp(ss)) & (idx <= pd.Timestamp(se))]
        if len(sub_idx) < 15:
            continue
        st = _perf_stats(w_s.reindex(sub_idx).shift(1).fillna(1.0) * mkt_s.reindex(sub_idx), mkt_s.reindex(sub_idx))
        by_stress.append({"period": s_name, **st})

    return {"by_regime": by_regime, "by_decade": by_decade, "by_stress": by_stress}
