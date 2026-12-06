"""
Vectorized Moving-Average Breadth, Slope, Acceleration & MA-Spread Metrics
for both single-stock constituent panels and 50-year CRSP 49-industry panels.
"""

import numpy as np
import pandas as pd


def _moving_average(df, window, ma_type="SMA"):
    if str(ma_type).upper() == "EMA":
        return df.ewm(span=window, adjust=False, min_periods=max(5, window // 3)).mean()
    return df.rolling(window, min_periods=max(5, window // 2)).mean()


def resample_panel_weekly(panel_df, how="last"):
    """Resample daily panel cleanly to Friday weekly close/mask."""
    if how == "any":
        return panel_df.resample("W-FRI").max()
    if how == "sum":
        return panel_df.resample("W-FRI").sum()
    return panel_df.resample("W-FRI").last()


def compute_member_metrics(close_df, cfg, ma_type_override=None):
    """
    Compute per-member daily/weekly trend & spread matrices:
      - ma20, ma50, ma200
      - above_20, above_50, above_200 (0/1 floats)
      - slope_20, slope_50, slope_200 (% change of MA over k_short/k_mid/k_long)
      - accel_20, accel_50, accel_200 (change in slope over k bars)
      - spread_short = (MA20 - MA50) / MA50 * 100
      - spread_long  = (MA50 - MA200) / MA200 * 100
      - spread_chg_short, spread_chg_long (change over k_mid / k_long)
      - expanding (True when spread_chg_short > 0 and spread_chg_long > 0)
    """
    m_cfg = cfg["metrics"]
    ma_type = ma_type_override or m_cfg.get("ma_type", "SMA")
    w20, w50, w200 = int(m_cfg["ma_short"]), int(m_cfg["ma_mid"]), int(m_cfg["ma_long"])
    k20, k50, k200 = int(m_cfg["k_short"]), int(m_cfg["k_mid"]), int(m_cfg["k_long"])

    ma20 = _moving_average(close_df, w20, ma_type)
    ma50 = _moving_average(close_df, w50, ma_type)
    ma200 = _moving_average(close_df, w200, ma_type)

    above_20 = (close_df > ma20).astype(float).where(close_df.notna() & ma20.notna())
    above_50 = (close_df > ma50).astype(float).where(close_df.notna() & ma50.notna())
    above_200 = (close_df > ma200).astype(float).where(close_df.notna() & ma200.notna())

    slope_20 = ((ma20 / ma20.shift(k20)) - 1.0) * 100.0
    slope_50 = ((ma50 / ma50.shift(k50)) - 1.0) * 100.0
    slope_200 = ((ma200 / ma200.shift(k200)) - 1.0) * 100.0

    accel_20 = slope_20 - slope_20.shift(k20)
    accel_50 = slope_50 - slope_50.shift(k50)
    accel_200 = slope_200 - slope_200.shift(k200)

    spread_short = ((ma20 - ma50) / ma50.replace(0, np.nan)) * 100.0
    spread_long = ((ma50 - ma200) / ma200.replace(0, np.nan)) * 100.0
    spread_chg_short = spread_short - spread_short.shift(k50)
    spread_chg_long = spread_long - spread_long.shift(k200)

    expanding = (spread_chg_short > 0) & (spread_chg_long > 0)
    contracting = (spread_chg_short < 0) & (spread_chg_long < 0)

    return {
        "close": close_df,
        "ma20": ma20,
        "ma50": ma50,
        "ma200": ma200,
        "above_20": above_20,
        "above_50": above_50,
        "above_200": above_200,
        "slope_20": slope_20,
        "slope_50": slope_50,
        "slope_200": slope_200,
        "accel_20": accel_20,
        "accel_50": accel_50,
        "accel_200": accel_200,
        "spread_short": spread_short,
        "spread_long": spread_long,
        "spread_chg_short": spread_chg_short,
        "spread_chg_long": spread_chg_long,
        "expanding": expanding.astype(float).where(spread_chg_long.notna()),
        "contracting": contracting.astype(float).where(spread_chg_long.notna()),
    }


def _weighted_or_mean(sub_df, weight_vec=None, use_median=False):
    if sub_df.shape[1] == 0:
        return pd.Series(np.nan, index=sub_df.index)
    if weight_vec is None or use_median:
        return sub_df.median(axis=1, skipna=True) if use_median else sub_df.mean(axis=1, skipna=True)
    w = weight_vec.reindex(sub_df.columns).fillna(0.0)
    mask = sub_df.notna().astype(float)
    w_mat = mask.mul(w, axis=1)
    denom = w_mat.sum(axis=1).replace(0, np.nan)
    return sub_df.fillna(0.0).mul(w, axis=1).sum(axis=1) / denom


def aggregate_group_breadth(member_metrics, eligible_mask, group_cols, weight_vec=None, min_group_size=8, price_index_series=None):
    """
    Aggregate per-member metrics into daily/weekly breadth time series for one group.
    Returns DataFrame indexed by Date.
    """
    cols = [c for c in group_cols if c in member_metrics["close"].columns]
    idx = member_metrics["close"].index
    if not cols:
        return pd.DataFrame(index=idx)

    elig = eligible_mask[cols] if eligible_mask is not None else member_metrics["above_200"][cols].notna()
    n_elig = elig.sum(axis=1).fillna(0).astype(int)

    def _masked(key):
        return member_metrics[key][cols].where(elig)

    a20 = _masked("above_20")
    a50 = _masked("above_50")
    a200 = _masked("above_200")
    s20 = _masked("slope_20")
    s50 = _masked("slope_50")
    s200 = _masked("slope_200")
    ac50 = _masked("accel_50")
    ac200 = _masked("accel_200")
    sp_s = _masked("spread_short")
    sp_l = _masked("spread_long")
    sp_cs = _masked("spread_chg_short")
    sp_cl = _masked("spread_chg_long")
    exp_m = _masked("expanding")
    cnt_m = _masked("contracting")

    w = weight_vec.reindex(cols) if weight_vec is not None else None

    pct20 = _weighted_or_mean(a20, w) * 100.0
    pct50 = _weighted_or_mean(a50, w) * 100.0
    pct200 = _weighted_or_mean(a200, w) * 100.0

    rise20 = _weighted_or_mean((s20 > 0).astype(float).where(s20.notna()), w) * 100.0
    rise50 = _weighted_or_mean((s50 > 0).astype(float).where(s50.notna()), w) * 100.0
    rise200 = _weighted_or_mean((s200 > 0).astype(float).where(s200.notna()), w) * 100.0

    med_slope50 = s50.median(axis=1, skipna=True)
    med_slope200 = s200.median(axis=1, skipna=True)
    med_accel50 = ac50.median(axis=1, skipna=True)
    med_accel200 = ac200.median(axis=1, skipna=True)

    med_spread_short = sp_s.median(axis=1, skipna=True)
    med_spread_long = sp_l.median(axis=1, skipna=True)
    med_spread = 0.5 * (med_spread_short.fillna(0.0) + med_spread_long.fillna(0.0))
    med_spread_chg = 0.5 * (sp_cs.median(axis=1, skipna=True).fillna(0.0) + sp_cl.median(axis=1, skipna=True).fillna(0.0))

    pct_expanding = _weighted_or_mean(exp_m, w) * 100.0
    pct_contracting = _weighted_or_mean(cnt_m, w) * 100.0
    breadth_spread = pct20 - pct200

    # Synthetic equal-weighted group price index from member daily returns if not supplied
    if price_index_series is not None:
        g_idx = price_index_series.reindex(idx).ffill()
    else:
        rets = member_metrics["close"][cols].pct_change(fill_method=None).where(elig)
        grp_ret = _weighted_or_mean(rets, w).fillna(0.0).clip(-0.35, 0.35)
        g_idx = (1.0 + grp_ret).cumprod() * 100.0

    out = pd.DataFrame({
        "n_eligible": n_elig,
        "low_confidence": (n_elig < int(min_group_size)),
        "pct_above_20": pct20,
        "pct_above_50": pct50,
        "pct_above_200": pct200,
        "pct_rising_20": rise20,
        "pct_rising_50": rise50,
        "pct_rising_200": rise200,
        "med_slope_50": med_slope50,
        "med_slope_200": med_slope200,
        "med_accel_50": med_accel50,
        "med_accel_200": med_accel200,
        "med_spread_short": med_spread_short,
        "med_spread_long": med_spread_long,
        "med_spread": med_spread,
        "med_spread_chg": med_spread_chg,
        "pct_expanding": pct_expanding,
        "pct_contracting": pct_contracting,
        "breadth_spread": breadth_spread,
        "group_index": g_idx,
    }, index=idx)
    return out
