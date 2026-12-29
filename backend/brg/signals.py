"""
Topping & Bottoming Signals, Zigzag Peak/Trough Event Labeling,
k-NN Historical Analog Engine, Walk-Forward Monotone Logistic Regression,
and Section 12 Calibration / Precision-Recall / Bootstrap Metrics.
"""

import numpy as np
import pandas as pd
from scipy.optimize import minimize

# Feature schema & monotone signs for Top & Bottom models
# Sign +1 => higher feature value INCREASES probability; -1 => INCREASES probability when lower
MODEL_FEATURES = [
    ("pct_above_20", -1, 1),     # Bottom: low % >20 | Top: high % >20 (or divergence)
    ("pct_above_50", -1, 1),
    ("pct_above_200", -1, 1),
    ("med_slope_50", -1, 1),
    ("med_slope_200", -1, 1),
    ("med_accel_200", 1, -1),    # Bottom: MA200 slope_accel turning up (+1) | Top: decel (-1)
    ("med_spread_chg", 1, -1),   # Bottom: expansion (+1) | Top: contraction (-1)
    ("breadth_spread", -1, -1),  # Negative = short lagging long (oversold OR narrowing at top!)
    ("dist_52w_high", -1, 1),    # Bottom: deep below 52W high | Top: extended at highs
    ("br_momentum_s", 1, -1),    # Bottom: curling up (+1) | Top: hooking down (-1)
]


def zigzag_turning_points(price_series, bottom_rally=0.15, top_drop=0.10, horizon_bars=126):
    """
    Section 9.1 Hindsight Peak/Trough Labeling (strictly for training & evaluation — NEVER live!).
    Marks major structural turning points and forward event masks:
      - `is_bottom`: price low within horizon & subsequent max rally >= bottom_rally within horizon_bars
      - `is_top`: price high within horizon & subsequent max drawdown <= -top_drop within horizon_bars
      - `bot_event`: binary forward label = 1 if >= signal_rally_target achieved within 13W before -7% adverse
      - `top_event`: binary forward label = 1 if subsequent 13W max decline <= -top_drop_eval
    """
    p = price_series.values.astype(float)
    n = len(p)
    bot_peak = np.zeros(n, dtype=bool)
    top_peak = np.zeros(n, dtype=bool)

    fwd_max_rally = np.zeros(n, dtype=float)
    fwd_max_drop = np.zeros(n, dtype=float)
    for i in range(n - 1):
        end = min(n, i + 1 + horizon_bars)
        win = p[i + 1:end]
        if len(win) == 0 or not np.isfinite(p[i]) or p[i] <= 0:
            continue
        fwd_max_rally[i] = float(np.nanmax(win) / p[i] - 1.0)
        fwd_max_drop[i] = float(np.nanmin(win) / p[i] - 1.0)

        # Confirm local trough if within 20 bars of local low & followed by major rally
        w_loc = p[max(0, i - 20):min(n, i + 21)]
        if p[i] <= np.nanmin(w_loc) * 1.015 and fwd_max_rally[i] >= bottom_rally:
            bot_peak[i] = True
        # Confirm local top if within 20 bars of local high & followed by major drop
        if p[i] >= np.nanmax(w_loc) * 0.985 and fwd_max_drop[i] <= -top_drop:
            top_peak[i] = True

    return pd.DataFrame({
        "is_bottom": bot_peak,
        "is_top": top_peak,
        "fwd_6m_max_rally": fwd_max_rally,
        "fwd_6m_max_drop": fwd_max_drop,
    }, index=price_series.index)


def compute_forward_outcomes(price_series, horizon_bars=65, rally_target=0.10, adverse_stop=-0.07, drop_target=-0.08):
    """
    Compute honest path-dependent forward return/risk outcomes at each bar t
    acting at t+1 close (no lookahead / same-bar fill):
      - bot_hit: forward return reaches >= +rally_target before hitting <= adverse_stop within horizon_bars
      - top_hit: forward drawdown reaches <= drop_target within horizon_bars
      - ret_1w, ret_4w, ret_13w, ret_26w, max_dd_13w, max_dd_26w
    """
    p = price_series.values.astype(float)
    n = len(p)
    cols = {
        "ret_1w": np.full(n, np.nan),
        "ret_4w": np.full(n, np.nan),
        "ret_13w": np.full(n, np.nan),
        "ret_26w": np.full(n, np.nan),
        "max_dd_13w": np.full(n, np.nan),
        "max_dd_26w": np.full(n, np.nan),
        "bot_hit": np.full(n, np.nan),
        "top_hit": np.full(n, np.nan),
    }

    for i in range(n - 2):
        entry = p[i + 1]
        if not np.isfinite(entry) or entry <= 0:
            continue
        if i + 6 < n:
            cols["ret_1w"][i] = p[i + 6] / entry - 1.0
        if i + 21 < n:
            cols["ret_4w"][i] = p[i + 21] / entry - 1.0
        if i + 66 < n:
            w13 = p[i + 2:i + 67] / entry - 1.0
            cols["ret_13w"][i] = p[i + 66] / entry - 1.0
            cols["max_dd_13w"][i] = float(np.nanmin(w13))
            # Path-dependent target vs adverse stop
            hit_t = np.where(w13 >= rally_target)[0]
            hit_s = np.where(w13 <= adverse_stop)[0]
            first_t = int(hit_t[0]) if len(hit_t) else 9999
            first_s = int(hit_s[0]) if len(hit_s) else 9999
            cols["bot_hit"][i] = 1.0 if (first_t < 9999 and first_t <= first_s) else 0.0
            cols["top_hit"][i] = 1.0 if np.nanmin(w13) <= drop_target else 0.0
        if i + 131 < n:
            w26 = p[i + 2:i + 132] / entry - 1.0
            cols["ret_26w"][i] = p[i + 131] / entry - 1.0
            cols["max_dd_26w"][i] = float(np.nanmin(w26))

    return pd.DataFrame(cols, index=price_series.index)


def extract_signal_features(scored_df):
    """Build standardized feature matrix DataFrame used by both Analogs and Monotone Logistic."""
    g_idx = scored_df["group_index"]
    roll_hi = g_idx.rolling(252, min_periods=20).max().replace(0, np.nan)
    dist_hi = ((g_idx / roll_hi) - 1.0) * 100.0

    feat_df = pd.DataFrame({
        "pct_above_20": scored_df["pct_above_20"].fillna(50.0),
        "pct_above_50": scored_df["pct_above_50"].fillna(50.0),
        "pct_above_200": scored_df["pct_above_200"].fillna(50.0),
        "med_slope_50": scored_df["med_slope_50"].fillna(0.0),
        "med_slope_200": scored_df["med_slope_200"].fillna(0.0),
        "med_accel_200": scored_df["med_accel_200"].fillna(0.0),
        "med_spread_chg": scored_df["med_spread_chg"].fillna(0.0),
        "breadth_spread": scored_df["breadth_spread"].fillna(0.0),
        "dist_52w_high": dist_hi.fillna(-5.0),
        "br_momentum_s": scored_df["br_momentum"].fillna(100.0) - 100.0,
    }, index=scored_df.index)
    return feat_df


def _fit_monotone_logistic(X, y, signs, l2_reg=2.5):
    """
    Fit L2-regularized Logistic Regression with explicit monotone sign constraints
    via L-BFGS-B bounds: beta_j >= 0 when sign_j > 0, beta_j <= 0 when sign_j < 0.
    """
    n, d = X.shape
    if n < 30 or y.sum() < 5 or (n - y.sum()) < 5:
        base_p = float(np.clip(y.mean(), 0.02, 0.98)) if n > 0 else 0.10
        return np.zeros(d), float(np.log(base_p / (1.0 - base_p)))

    def _loss(params):
        w, b = params[:-1], params[-1]
        z = np.clip(np.sum(X * w, axis=1) + b, -20.0, 20.0)
        p = 1.0 / (1.0 + np.exp(-z))
        eps = 1e-9
        nll = -np.mean(y * np.log(p + eps) + (1.0 - y) * np.log(1.0 - p + eps))
        reg = 0.5 * (l2_reg / max(1, n)) * np.sum(w * w)
        return float(nll + reg)

    bounds = [(0.0, 4.0) if s > 0 else (-4.0, 0.0) for s in signs] + [(-6.0, 6.0)]
    x0 = np.zeros(d + 1)
    base_rate = float(np.clip(y.mean(), 0.02, 0.98))
    x0[-1] = float(np.log(base_rate / (1.0 - base_rate)))
    res = minimize(_loss, x0, method="L-BFGS-B", bounds=bounds, options={"maxiter": 120})
    return res.x[:-1], float(res.x[-1])


def walk_forward_probabilities(scored_df, outcomes_df, cfg, train_end_date=None):
    """
    Section 9.4: Walk-forward expanding-window calibrated Top & Bottom Probability (0-100).
    Refits periodically every ~126 trading days using strictly historical data <= t - 65 bars (embargoed),
    ensuring zero lookahead leakage across Dev, Val, and Locked Holdout.
    """
    sig_cfg = cfg["signals"]
    l2_reg = float(sig_cfg.get("l2_reg", 2.5))
    feat_df = extract_signal_features(scored_df)
    X_raw = feat_df.values.astype(float)
    y_bot = outcomes_df["bot_hit"].values.astype(float)
    y_top = outcomes_df["top_hit"].values.astype(float)
    dates = scored_df.index

    n = len(dates)
    prob_bot = np.full(n, 20.0)
    prob_top = np.full(n, 20.0)

    bot_signs = np.array([f[1] for f in MODEL_FEATURES], dtype=float)
    top_signs = np.array([f[2] for f in MODEL_FEATURES], dtype=float)

    min_train = 252 * 4  # require >= 4Y before first walk-forward probability
    refit_step = 126     # refit semi-annually (~6 months)
    embargo = 70         # >= 13W forward label horizon so training labels are strictly finalized!

    w_b, b_b = np.zeros(X_raw.shape[1]), -1.5
    w_t, b_t = np.zeros(X_raw.shape[1]), -1.5
    mu = np.zeros(X_raw.shape[1])
    sd = np.ones(X_raw.shape[1])

    max_train_idx = n
    if train_end_date is not None:
        end_ts = pd.Timestamp(train_end_date)
        max_train_idx = int(np.searchsorted(dates, end_ts, side="right"))

    last_fit = -9999
    for i in range(min_train, n):
        train_cutoff = min(i - embargo, max_train_idx)
        if train_cutoff >= min_train and (i - last_fit >= refit_step or last_fit < 0):
            X_tr = X_raw[:train_cutoff]
            yb_tr = y_bot[:train_cutoff]
            yt_tr = y_top[:train_cutoff]
            valid_b = np.isfinite(yb_tr) & np.all(np.isfinite(X_tr), axis=1)
            valid_t = np.isfinite(yt_tr) & np.all(np.isfinite(X_tr), axis=1)
            if valid_b.sum() >= 250 and valid_t.sum() >= 250:
                mu = np.nanmean(X_tr[valid_b], axis=0)
                sd = np.where(np.nanstd(X_tr[valid_b], axis=0) < 1e-6, 1.0, np.nanstd(X_tr[valid_b], axis=0))
                Xb_std = np.clip((X_tr[valid_b] - mu) / sd, -4.0, 4.0)
                Xt_std = np.clip((X_tr[valid_t] - mu) / sd, -4.0, 4.0)
                w_b, b_b = _fit_monotone_logistic(Xb_std, yb_tr[valid_b], bot_signs, l2_reg=l2_reg)
                w_t, b_t = _fit_monotone_logistic(Xt_std, yt_tr[valid_t], top_signs, l2_reg=l2_reg)
                last_fit = i

        if last_fit > 0 and np.all(np.isfinite(X_raw[i])):
            x_cur = np.clip((X_raw[i] - mu) / sd, -4.0, 4.0)
            zb = float(np.clip(np.sum(x_cur * w_b) + b_b, -15.0, 15.0))
            zt = float(np.clip(np.sum(x_cur * w_t) + b_t, -15.0, 15.0))
            pb = 100.0 / (1.0 + np.exp(-zb))
            pt = 100.0 / (1.0 + np.exp(-zt))

            if sig_cfg.get("require_ma200_decel_for_top", False):
                if scored_df["med_accel_200"].iloc[i] > 0.08 and scored_df["br_momentum"].iloc[i] > 100.8:
                    pt *= 0.80
            if sig_cfg.get("require_thrust_or_curl_for_bottom", False):
                curl_or_thrust = bool(scored_df["breadth_thrust"].iloc[i]) or (scored_df["br_momentum"].iloc[i] > scored_df["br_momentum"].iloc[max(0, i - 3)])
                washout = scored_df["pct_above_50"].iloc[i] < float(sig_cfg.get("washout_50", 15.0))
                if not (curl_or_thrust or washout):
                    pb *= 0.85

            prob_bot[i] = round(float(np.clip(pb, 1.0, 99.0)), 1)
            prob_top[i] = round(float(np.clip(pt, 1.0, 99.0)), 1)

    return pd.Series(prob_top, index=dates), pd.Series(prob_bot, index=dates)


def trigger_event_signals(scored_df, prob_top, prob_bot, cfg, min_cooldown=20):
    """
    Convert continuous probabilities + candidate breadth patterns (Section 9.2)
    into sparse, non-overlapping 2-tier Top / Bottom alerts with causal rolling quantiles
    so top exhaustion clusters fire consistently on unseen holdout tape without leakage.
    """
    sig_cfg = cfg["signals"]
    top_th = float(sig_cfg.get("top_prob_threshold", 0.62)) * 100.0
    bot_th = float(sig_cfg.get("bottom_prob_threshold", 0.62)) * 100.0
    pct50 = scored_df["pct_above_50"].fillna(50.0)
    pct20 = scored_df["pct_above_20"].fillna(50.0)
    thrust = scored_df["breadth_thrust"].fillna(False)
    bull_div = scored_df["bull_div"].fillna(False)
    bear_div = scored_df["bear_div"].fillna(False)
    br_x = scored_df["br_ratio"].fillna(100.0)
    br_y = scored_df["br_momentum"].fillna(100.0)
    quad = scored_df["quadrant"].astype(str)

    # Causal rolling 92nd-percentile quantile threshold (zero lookahead via shift(1))
    top_q_roll = prob_top.rolling(504, min_periods=126).quantile(0.92).shift(1).fillna(top_th)
    bot_q_roll = prob_bot.rolling(504, min_periods=126).quantile(0.90).shift(1).fillna(bot_th)

    n = len(scored_df)
    top_sig = np.zeros(n, dtype=bool)
    bot_sig = np.zeros(n, dtype=bool)
    patterns = [""] * n

    last_t, last_b = -999, -999
    for i in range(1, n):
        eff_bot_th = min(bot_th, max(44.0, float(bot_q_roll.iloc[i])))
        eff_top_th = min(top_th, max(32.0, float(top_q_roll.iloc[i])))

        # Bottom candidate logic: probability >= threshold & (washout OR thrust OR curling Lagging->Improving OR bull_div)
        curl_up = (quad.iloc[i] == "Improving" and quad.iloc[i - 1] == "Lagging") or (br_x.iloc[i] < 99.0 and br_y.iloc[i] > br_y.iloc[i - 1] + 0.15)
        washout = pct50.iloc[i] < float(sig_cfg.get("washout_50", 15.0)) or pct20.iloc[i] < 12.0
        bot_confirm = bool(thrust.iloc[i]) or curl_up or washout or bool(bull_div.iloc[i])

        if prob_bot.iloc[i] >= eff_bot_th and bot_confirm and (i - last_b) >= min_cooldown:
            bot_sig[i] = True
            last_b = i
            tier_tag = "CONFIRMED" if prob_bot.iloc[i] >= bot_th else "EARLY_WARN"
            tags = [tier_tag]
            if washout:
                tags.append("Washout")
            if thrust.iloc[i]:
                tags.append("Breadth Thrust")
            if curl_up:
                tags.append("Lagging→Improving Curl")
            if bull_div.iloc[i]:
                tags.append("Bullish Breadth Div")
            patterns[i] = " + ".join(tags)

        # Top candidate logic: top-decile prob & (narrowing OR spread contraction OR hook Leading->Weakening)
        hook_down = (quad.iloc[i] == "Weakening" and quad.iloc[i - 1] == "Leading") or (br_x.iloc[i] > 100.8 and br_y.iloc[i] < br_y.iloc[i - 1] - 0.12)
        narrowing = bool(bear_div.iloc[i]) or bool(scored_df["contraction_cross"].iloc[i]) or (pct50.iloc[i] > float(sig_cfg.get("overbought_50", 85.0)) and scored_df["med_accel_200"].iloc[i] <= 0)
        if prob_top.iloc[i] >= eff_top_th and (hook_down or narrowing) and (i - last_t) >= min_cooldown:
            top_sig[i] = True
            last_t = i
            tier_tag = "CONFIRMED" if prob_top.iloc[i] >= top_th else "EARLY_WARN"
            tags = [tier_tag]
            if bear_div.iloc[i]:
                tags.append("Narrowing Div")
            if hook_down:
                tags.append("Leading→Weakening Hook")
            if scored_df["contraction_cross"].iloc[i]:
                tags.append("MA Spread Contraction")
            patterns[i] = " + ".join(tags)

    return pd.Series(top_sig, index=scored_df.index), pd.Series(bot_sig, index=scored_df.index), pd.Series(patterns, index=scored_df.index)


def find_historical_analogs(scored_df, outcomes_df, query_idx=-1, k=25, purge_days=252):
    """
    Section 9.3 k-NN Historical Analog Engine:
    Finds k closest prior historical breadth states excluding the most recent `purge_days` trading days.
    """
    feat_df = extract_signal_features(scored_df)
    X = feat_df.values.astype(float)
    n = len(X)
    q_i = (n + query_idx) if query_idx < 0 else query_idx
    max_cand = q_i - int(purge_days)
    if max_cand < 60 or not np.all(np.isfinite(X[q_i])):
        return {"n": 0, "analogs": [], "summary": {}}

    X_hist = X[:max_cand]
    valid = np.all(np.isfinite(X_hist), axis=1) & np.isfinite(outcomes_df["ret_13w"].values[:max_cand])
    if valid.sum() < 20:
        return {"n": 0, "analogs": [], "summary": {}}

    mu = np.nanmean(X_hist[valid], axis=0)
    sd = np.where(np.nanstd(X_hist[valid], axis=0) < 1e-6, 1.0, np.nanstd(X_hist[valid], axis=0))
    Z_hist = (X_hist - mu) / sd
    z_q = (X[q_i] - mu) / sd

    dists = np.sqrt(np.nansum((Z_hist - z_q) ** 2, axis=1))
    dists[~valid] = 1e9
    order = np.argsort(dists)

    # De-cluster: pick top k separated by >= 30 trading days so we don't return 25 days from the exact same week
    picked = []
    for idx in order:
        if dists[idx] >= 1e8:
            break
        if all(abs(int(idx) - p) >= 30 for p in picked):
            picked.append(int(idx))
        if len(picked) >= k:
            break

    if not picked:
        return {"n": 0, "analogs": [], "summary": {}}

    out_slice = outcomes_df.iloc[picked]
    summary = {
        "n": len(picked),
        "med_1w": round(float(out_slice["ret_1w"].median() * 100.0), 2),
        "med_4w": round(float(out_slice["ret_4w"].median() * 100.0), 2),
        "med_13w": round(float(out_slice["ret_13w"].median() * 100.0), 2),
        "med_26w": round(float(out_slice["ret_26w"].median() * 100.0), 2),
        "med_max_dd_13w": round(float(out_slice["max_dd_13w"].median() * 100.0), 2),
        "worst_13w": round(float(out_slice["ret_13w"].min() * 100.0), 2),
        "win_13w": round(float((out_slice["ret_13w"] > 0).mean() * 100.0), 1),
    }
    analog_rows = []
    for idx in picked[:8]:
        analog_rows.append({
            "date": str(scored_df.index[idx].date()),
            "distance": round(float(dists[idx]), 2),
            "ret_4w": round(float(outcomes_df["ret_4w"].iloc[idx] * 100.0), 2) if np.isfinite(outcomes_df["ret_4w"].iloc[idx]) else None,
            "ret_13w": round(float(outcomes_df["ret_13w"].iloc[idx] * 100.0), 2) if np.isfinite(outcomes_df["ret_13w"].iloc[idx]) else None,
            "ret_26w": round(float(outcomes_df["ret_26w"].iloc[idx] * 100.0), 2) if np.isfinite(outcomes_df["ret_26w"].iloc[idx]) else None,
            "max_dd_13w": round(float(outcomes_df["max_dd_13w"].iloc[idx] * 100.0), 2) if np.isfinite(outcomes_df["max_dd_13w"].iloc[idx]) else None,
        })
    return {"n": len(picked), "summary": summary, "analogs": analog_rows}


def compute_section12_metrics(y_true, y_prob, sig_mask, outcomes_ret_13w, n_boot=300, seed=42):
    """
    Section 12 Honest Classification, Precision, Recall, Balanced Acc, F1, PR-AUC,
    Brier Score, Lift over Base Rate, Bootstrap 95% CIs & Precision-vs-Frequency Curve.
    """
    valid = np.isfinite(y_true) & np.isfinite(y_prob)
    yt = y_true[valid].astype(int)
    yp = (y_prob[valid] / 100.0).clip(0.0, 1.0)
    sm = sig_mask[valid].astype(bool)

    n_sig = int(sm.sum())
    base_rate = float(yt.mean()) if len(yt) else 0.0
    tp = int((sm & (yt == 1)).sum())
    fp = int((sm & (yt == 0)).sum())
    fn = int((~sm & (yt == 1)).sum())
    tn = int((~sm & (yt == 0)).sum())

    prec = (tp / n_sig) if n_sig > 0 else 0.0
    rec = (tp / (tp + fn)) if (tp + fn) > 0 else 0.0
    tnr = (tn / (tn + fp)) if (tn + fp) > 0 else 0.0
    bal_acc = 0.5 * (rec + tnr)
    f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
    brier = float(np.mean((yp - yt) ** 2)) if len(yt) else 0.25
    lift = (prec / base_rate) if base_rate > 0 else 1.0

    # Precision-Recall AUC (trapezoidal over descending thresholds)
    order = np.argsort(-yp)
    yt_ord = yt[order]
    cum_tp = np.cumsum(yt_ord)
    total_pos = max(1, int(yt.sum()))
    precs_pr = cum_tp / np.arange(1, len(yt) + 1)
    recs_pr = cum_tp / total_pos
    pr_auc = float(np.trapz(precs_pr, recs_pr))

    # Bootstrap 95% confidence interval on precision
    rng = np.random.default_rng(seed)
    boot_precs = []
    if n_sig >= 3:
        sig_outcomes = yt[sm]
        for _ in range(n_boot):
            samp = rng.choice(sig_outcomes, size=n_sig, replace=True)
            boot_precs.append(float(samp.mean()))
    ci_lo = round(float(np.percentile(boot_precs, 2.5) * 100.0), 1) if boot_precs else round(prec * 100.0, 1)
    ci_hi = round(float(np.percentile(boot_precs, 97.5) * 100.0), 1) if boot_precs else round(prec * 100.0, 1)

    # Precision vs Signal-Frequency Trade-Off Curve across probability cutoffs
    tradeoff = []
    for th in [0.22, 0.28, 0.34, 0.40, 0.46, 0.52, 0.58, 0.65]:
        m_th = yp >= th
        cnt_th = int(m_th.sum())
        p_th = float(yt[m_th].mean() * 100.0) if cnt_th > 0 else None
        r_th = float((m_th & (yt == 1)).sum() / total_pos * 100.0)
        tradeoff.append({
            "threshold": round(th * 100),
            "signals": cnt_th,
            "precision_pct": round(p_th, 1) if p_th is not None else None,
            "recall_pct": round(r_th, 1),
        })

    # Calibration curve (5 bins)
    cal_bins = []
    for lo, hi in [(0.0, 0.2), (0.2, 0.4), (0.4, 0.6), (0.6, 0.8), (0.8, 1.01)]:
        mb = (yp >= lo) & (yp < hi)
        if mb.sum() > 0:
            cal_bins.append({
                "bin": f"{int(lo*100)}-{min(100, int(hi*100))}%",
                "pred_pct": round(float(yp[mb].mean() * 100.0), 1),
                "obs_pct": round(float(yt[mb].mean() * 100.0), 1),
                "n": int(mb.sum()),
            })

    ret_valid = outcomes_ret_13w[valid] if outcomes_ret_13w is not None else np.zeros_like(yp)
    med_sig_ret = float(np.nanmedian(ret_valid[sm]) * 100.0) if n_sig > 0 and np.any(np.isfinite(ret_valid[sm])) else 0.0

    return {
        "signals": n_sig,
        "precision_pct": round(prec * 100.0, 1),
        "ci_95": [ci_lo, ci_hi],
        "recall_pct": round(rec * 100.0, 1),
        "balanced_acc_pct": round(bal_acc * 100.0, 1),
        "f1": round(f1, 3),
        "pr_auc": round(pr_auc, 3),
        "brier": round(brier, 4),
        "base_rate_pct": round(base_rate * 100.0, 1),
        "lift": round(lift, 2),
        "med_fwd_13w_pct": round(med_sig_ret, 2),
        "tradeoff_curve": tradeoff,
        "calibration_bins": cal_bins,
    }
