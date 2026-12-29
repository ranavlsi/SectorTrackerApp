"""
Breadth Composite Scoring, RRG Normalization (Centered at 100), Quadrants,
Tail Geometry (Heading, Distance, Velocity, Days in Quadrant) & Rotation Signals.
"""

import numpy as np
import pandas as pd


def compute_level_and_momentum_raw(group_df, cfg):
    """
    Section 5:
      Breadth Level Score (L): weighted blend of pct_above[20/50/200], pct_rising[50/200], med_spread
      Breadth Momentum Score (M): blend of d_level, d_pct20, d_pct50, med_accel, med_spread_chg, d_breadth_spread
    """
    sc = cfg["scoring"]
    lw = sc["level_weights"]
    mw = sc["momentum_weights"]
    m_win = int(sc.get("mom_window", 10))

    # Map med_spread (%) onto [0, 100] scale softly centered at 50 for balanced blend
    spread_scaled = (50.0 + group_df["med_spread"].fillna(0.0) * 4.0).clip(0.0, 100.0)

    w_sum = sum(float(v) for v in lw.values()) or 1.0
    level = (
        float(lw["pct_20"]) * group_df["pct_above_20"].fillna(50.0)
        + float(lw["pct_50"]) * group_df["pct_above_50"].fillna(50.0)
        + float(lw["pct_200"]) * group_df["pct_above_200"].fillna(50.0)
        + float(lw["rise_50"]) * group_df["pct_rising_50"].fillna(50.0)
        + float(lw["rise_200"]) * group_df["pct_rising_200"].fillna(50.0)
        + float(lw["med_spread"]) * spread_scaled
    ) / w_sum

    d_level = level - level.shift(m_win)
    d_pct20 = group_df["pct_above_20"] - group_df["pct_above_20"].shift(m_win)
    d_pct50 = group_df["pct_above_50"] - group_df["pct_above_50"].shift(m_win)
    accel_blend = 0.6 * group_df["med_accel_50"].fillna(0.0) + 0.4 * group_df["med_accel_200"].fillna(0.0)
    sp_chg = group_df["med_spread_chg"].fillna(0.0)

    mw_sum = sum(float(v) for v in mw.values()) or 1.0
    mom_raw = (
        float(mw["d_level"]) * d_level.fillna(0.0)
        + float(mw["d_pct20"]) * d_pct20.fillna(0.0)
        + float(mw["d_pct50"]) * d_pct50.fillna(0.0)
        + float(mw["med_accel"]) * (accel_blend * 10.0)
        + float(mw["med_spread_chg"]) * (sp_chg * 6.0)
    ) / mw_sum

    return level, mom_raw


def normalize_brg_axes(group_df, bench_df, cfg, mode="relative"):
    """
    Section 6 Normalization:
      - X = BR-Ratio: 100 + rolling z-score(L_group - L_bench) * z_scale
      - Y = BR-Momentum: 100 + rolling z-score(momentum_blend + d(BR-Ratio)) * z_scale
      - In 'absolute' mode, normalizes group's own Breadth Level Score & Momentum Score vs self history.
    """
    sc = cfg["scoring"]
    norm_w = int(sc.get("norm_window", 252))
    mom_w = int(sc.get("mom_window", 10))
    ema_span = max(2, int(sc.get("ema_smooth", 4)))
    z_scale = float(sc.get("z_scale", 2.0))
    min_p = max(20, min(60, norm_w // 4))

    g_lvl, g_mom = compute_level_and_momentum_raw(group_df, cfg)
    if mode == "relative" and bench_df is not None and not bench_df.empty:
        b_lvl, b_mom = compute_level_and_momentum_raw(bench_df.reindex(group_df.index), cfg)
        rel_lvl = g_lvl - b_lvl
        rel_mom = g_mom - b_mom
    else:
        rel_lvl = g_lvl
        rel_mom = g_mom

    mean_x = rel_lvl.rolling(norm_w, min_periods=min_p).mean()
    std_x = rel_lvl.rolling(norm_w, min_periods=min_p).std().clip(lower=1.5)
    raw_x = 100.0 + ((rel_lvl - mean_x) / std_x).clip(-5.0, 5.0) * z_scale
    x_smooth = raw_x.ewm(span=ema_span, adjust=False).mean()

    d_ratio = x_smooth - x_smooth.shift(mom_w)
    # Combine BR-Ratio slope + breadth momentum acceleration for clean clockwise rotation
    comb_mom = 0.65 * d_ratio.fillna(0.0) + 0.35 * (rel_mom / 8.0).fillna(0.0)
    mean_y = comb_mom.rolling(norm_w, min_periods=min_p).mean()
    std_y = comb_mom.rolling(norm_w, min_periods=min_p).std().clip(lower=0.25)
    raw_y = 100.0 + ((comb_mom - mean_y) / std_y).clip(-5.0, 5.0) * z_scale
    y_smooth = raw_y.ewm(span=ema_span, adjust=False).mean()

    x_out = x_smooth.fillna(100.0).clip(88.0, 112.0)
    y_out = y_smooth.fillna(100.0).clip(88.0, 112.0)

    # Quadrant classification & Tail geometry
    quads = np.where(
        x_out >= 100.0,
        np.where(y_out >= 100.0, "Leading", "Weakening"),
        np.where(y_out >= 100.0, "Improving", "Lagging"),
    )
    dx = x_out - 100.0
    dy = y_out - 100.0
    dist = np.sqrt(dx * dx + dy * dy)
    vx = x_out - x_out.shift(1).fillna(x_out)
    vy = y_out - y_out.shift(1).fillna(y_out)
    velocity = np.sqrt(vx * vx + vy * vy)
    # Clockwise bearing or math angle in degrees [0, 360)
    heading = (np.degrees(np.arctan2(vy, vx)) + 360.0) % 360.0

    # Days consecutively in current quadrant
    days_q = np.ones(len(quads), dtype=int)
    for i in range(1, len(quads)):
        days_q[i] = (days_q[i - 1] + 1) if quads[i] == quads[i - 1] else 1

    # Section 8 Rotation & Thrust Flags
    pct20 = group_df["pct_above_20"].fillna(50.0)
    t_win = int(cfg["signals"].get("thrust_window", 10))
    t_lo = float(cfg["signals"].get("thrust_low", 30.0))
    t_hi = float(cfg["signals"].get("thrust_high", 70.0))
    thrust = (pct20.rolling(t_win, min_periods=2).min() < t_lo) & (pct20 > t_hi)

    sp_chg = group_df["med_spread_chg"].fillna(0.0)
    prev_sp_chg = sp_chg.shift(1).fillna(0.0)
    exp_flag = (sp_chg > 0) & (prev_sp_chg <= 0) & (group_df["pct_expanding"].fillna(0) >= 35.0)
    con_flag = (sp_chg < 0) & (prev_sp_chg >= 0) & (group_df["pct_contracting"].fillna(0) >= 35.0)

    # Bearish/Bullish Price vs Breadth Divergence (over 20 bars)
    g_idx = group_df["group_index"]
    pct50 = group_df["pct_above_50"].fillna(50.0)
    near_hi = g_idx >= g_idx.rolling(60, min_periods=10).max() * 0.992
    bear_div = near_hi & (pct50 < pct50.rolling(40, min_periods=10).max() - 12.0)
    near_lo = g_idx <= g_idx.rolling(60, min_periods=10).min() * 1.008
    bull_div = near_lo & (pct50 > pct50.rolling(40, min_periods=10).min() + 12.0)

    res = group_df.copy()
    res["level_score"] = g_lvl.round(2)
    res["momentum_raw"] = g_mom.round(2)
    res["br_ratio"] = x_out.round(3)
    res["br_momentum"] = y_out.round(3)
    res["quadrant"] = quads
    res["distance"] = dist.round(3)
    res["velocity"] = velocity.round(3)
    res["heading"] = heading.round(1)
    res["days_in_quad"] = days_q
    res["breadth_thrust"] = thrust.fillna(False)
    res["expansion_cross"] = exp_flag.fillna(False)
    res["contraction_cross"] = con_flag.fillna(False)
    res["bear_div"] = bear_div.fillna(False)
    res["bull_div"] = bull_div.fillna(False)
    return res


def compute_price_rrg_axes(group_index, bench_index, cfg, mode="relative"):
    """
    Classic Price RS-Ratio & RS-Momentum (centered at 100.0) for each group
    to expose Breadth-vs-Price divergence (Stealth Accumulation vs Hollow Mega-Cap Rallies).
    """
    sc = cfg["scoring"]
    norm_w = int(sc.get("norm_window", 252))
    mom_w = int(sc.get("mom_window", 10))
    ema_span = max(2, int(sc.get("ema_smooth", 4)))
    z_scale = float(sc.get("z_scale", 2.0))
    min_p = max(20, min(60, norm_w // 4))

    g_px = pd.Series(group_index, dtype=float).ffill().clip(lower=1e-4)
    if mode == "relative" and bench_index is not None:
        b_px = pd.Series(bench_index, dtype=float).reindex(g_px.index).ffill().clip(lower=1e-4)
        rel_px = (g_px / b_px) * 100.0
    else:
        rel_px = g_px

    rs_base = (rel_px / rel_px.rolling(norm_w, min_periods=min_p).mean().clip(lower=1e-4) - 1.0) * 100.0
    mx = rs_base.rolling(norm_w, min_periods=min_p).mean()
    sx = rs_base.rolling(norm_w, min_periods=min_p).std().clip(lower=1.0)
    raw_x = 100.0 + ((rs_base - mx) / sx).clip(-5.0, 5.0) * z_scale
    px_x = raw_x.ewm(span=ema_span, adjust=False).mean().fillna(100.0).clip(88.0, 112.0)

    d_px = px_x - px_x.shift(mom_w)
    my = d_px.rolling(norm_w, min_periods=min_p).mean()
    sy = d_px.rolling(norm_w, min_periods=min_p).std().clip(lower=0.20)
    raw_y = 100.0 + ((d_px - my) / sy).clip(-5.0, 5.0) * z_scale
    px_y = raw_y.ewm(span=ema_span, adjust=False).mean().fillna(100.0).clip(88.0, 112.0)

    p_quad = np.where(
        px_x >= 100.0,
        np.where(px_y >= 100.0, "Leading", "Weakening"),
        np.where(px_y >= 100.0, "Improving", "Lagging"),
    )
    return pd.DataFrame(
        {
            "price_x": px_x.round(2),
            "price_y": px_y.round(2),
            "price_quadrant": p_quad,
        },
        index=g_px.index,
    )
