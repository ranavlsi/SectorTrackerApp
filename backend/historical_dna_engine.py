import math
import time
import numpy as np
import pandas as pd
import yfinance as yf

# Module-level TTL caches
_SPY_CACHE = {}   # years -> {"ts": float, "df": DataFrame}
_DNA_CACHE = {}   # (sym, years) -> {"ts": float, "payload": dict}
_SPY_TTL_SEC = 1800
_DNA_TTL_SEC = 900


def _sf(val, default=0.0):
    """Safe finite float conversion."""
    try:
        f = float(val)
        return f if math.isfinite(f) else float(default)
    except Exception:
        return float(default)


def _r(val, digits=2, default=0.0):
    """Round finite float safely."""
    return round(_sf(val, default), digits)


def _clamp(val, lo=0.0, hi=100.0):
    return max(lo, min(hi, _sf(val, lo)))


def _normalize_daily_df(df):
    """Ensure tz-naive normalized DatetimeIndex and required OHLCV float columns."""
    if df is None or df.empty:
        return pd.DataFrame()
    out = df.copy()
    if isinstance(out.columns, pd.MultiIndex):
        out.columns = [c[0] for c in out.columns]
    cols_needed = ["Open", "High", "Low", "Close", "Volume"]
    if not all(c in out.columns for c in cols_needed):
        return pd.DataFrame()
    idx = pd.to_datetime(out.index, errors="coerce")
    if getattr(idx, "tz", None) is not None:
        idx = idx.tz_localize(None)
    out.index = idx.normalize()
    out = out[out.index.notna()]
    for col in cols_needed:
        out[col] = pd.to_numeric(out[col], errors="coerce")
    out = out.dropna(subset=["Open", "High", "Low", "Close"])
    out["Volume"] = out["Volume"].fillna(0.0)
    out = out[~out.index.duplicated(keep="last")].sort_index()
    out = out[(out["Close"] > 0) & (out["Low"] > 0) & (out["High"] >= out["Low"])]
    return out[cols_needed]


def _load_multi_year_ohlcv(sym, years=10):
    """Load 5-15Y daily OHLCV via yfinance first, falling back to lakehouse parquet."""
    df = pd.DataFrame()
    source = f"YFINANCE_{years}Y"
    try:
        t = yf.Ticker(sym)
        raw = t.history(period=f"{years}y", auto_adjust=True)
        df = _normalize_daily_df(raw)
    except Exception:
        df = pd.DataFrame()

    if len(df) < 200:
        try:
            from backend.deep_charting_engine import _fetch_parquet_daily, fetch_ohlcv_resilient
            df_pq = _normalize_daily_df(_fetch_parquet_daily(sym, days_back=years * 365))
            df_alp_raw, _ = fetch_ohlcv_resilient(sym, "1D", "5Y")
            df_alp = _normalize_daily_df(df_alp_raw)
            frames = [f for f in (df_pq, df_alp, df) if f is not None and not f.empty]
            if frames:
                merged = pd.concat(frames)
                df = merged[~merged.index.duplicated(keep="last")].sort_index()
                source = "LAKEHOUSE"
        except Exception:
            pass

    if len(df) > 0:
        cutoff = df.index[-1] - pd.DateOffset(years=years)
        sliced = df[df.index >= cutoff]
        if len(sliced) >= 200:
            df = sliced

    return df, source


def _get_spy_benchmark(years=10):
    """Cached SPY daily OHLCV for beta asymmetry & correlation."""
    now = time.time()
    cached = _SPY_CACHE.get(years)
    if cached and (now - cached["ts"]) < _SPY_TTL_SEC and not cached["df"].empty:
        return cached["df"]
    spy_df, _ = _load_multi_year_ohlcv("SPY", years=years)
    if not spy_df.empty:
        _SPY_CACHE[years] = {"ts": now, "df": spy_df}
    return spy_df


def _run_event_backtest(name, strat_id, cond_mask, closes, highs, lows, n, cooldown=10):
    """Non-overlapping forward 10D & 20D return + 20D MAE audit on signal bars."""
    idx_list = np.flatnonzero(cond_mask)
    selected = []
    last_bar = -cooldown - 1
    for i in idx_list:
        if i < 20 or i >= n - 21:
            continue
        if (i - last_bar) >= cooldown:
            selected.append(int(i))
            last_bar = int(i)

    if not selected:
        return {
            "id": strat_id,
            "name": name,
            "trades": 0,
            "win_rate_10d": 0.0,
            "win_rate_20d": 0.0,
            "avg_ret_20d": 0.0,
            "profit_factor_20d": 0.0,
            "avg_mdd_20d": 0.0,
            "verdict": "LOW SAMPLE",
            "_indices": [],
            "_rets20": [],
            "_maes20": [],
        }

    rets_10 = []
    rets_20 = []
    maes_20 = []
    for i in selected:
        c0 = closes[i]
        if c0 <= 0:
            continue
        r10 = ((closes[i + 10] / c0) - 1.0) * 100.0
        r20 = ((closes[i + 20] / c0) - 1.0) * 100.0
        min_lo = float(np.min(lows[i + 1 : i + 21]))
        mae20 = min(0.0, ((min_lo / c0) - 1.0) * 100.0)
        rets_10.append(r10)
        rets_20.append(r20)
        maes_20.append(mae20)

    trades = len(rets_20)
    if trades == 0:
        return {
            "id": strat_id,
            "name": name,
            "trades": 0,
            "win_rate_10d": 0.0,
            "win_rate_20d": 0.0,
            "avg_ret_20d": 0.0,
            "profit_factor_20d": 0.0,
            "avg_mdd_20d": 0.0,
            "verdict": "LOW SAMPLE",
            "_indices": [],
            "_rets20": [],
            "_maes20": [],
        }

    r10_arr = np.asarray(rets_10, dtype=float)
    r20_arr = np.asarray(rets_20, dtype=float)
    mae_arr = np.asarray(maes_20, dtype=float)

    wr10 = float(np.mean(r10_arr > 0) * 100.0)
    wr20 = float(np.mean(r20_arr > 0) * 100.0)
    avg20 = float(np.mean(r20_arr))
    avg_mdd = float(np.mean(mae_arr))

    wins_sum = float(np.sum(r20_arr[r20_arr > 0]))
    loss_sum = float(abs(np.sum(r20_arr[r20_arr < 0])))
    pf20 = (wins_sum / loss_sum) if loss_sum > 1e-6 else (3.5 if wins_sum > 0 else 1.0)
    pf20 = min(pf20, 9.99)

    if trades < 6:
        verdict = "LOW SAMPLE"
    elif pf20 >= 1.85 and wr20 >= 55.0 and avg20 > 1.5:
        verdict = "BEST FIT"
    elif pf20 >= 1.25 and avg20 > 0.0:
        verdict = "VIABLE"
    else:
        verdict = "AVOID"

    return {
        "id": strat_id,
        "name": name,
        "trades": int(trades),
        "win_rate_10d": _r(wr10, 1),
        "win_rate_20d": _r(wr20, 1),
        "avg_ret_20d": _r(avg20, 2),
        "profit_factor_20d": _r(pf20, 2),
        "avg_mdd_20d": _r(avg_mdd, 2),
        "verdict": verdict,
        "_indices": selected[:len(rets_20)],
        "_rets20": rets_20,
        "_maes20": maes_20,
    }


def _compute_trailing_ma_expectancy(breakout_indices, closes, ma_dict, n):
    """Evaluate 10-EMA vs 21-EMA vs 50-SMA trailing exit (2 closes below MA) after breakouts."""
    if not breakout_indices or len(breakout_indices) < 4:
        return "21-EMA", {"10-EMA": 0.0, "21-EMA": 0.0, "50-SMA": 0.0}

    comparison = {}
    for ma_name, ma_arr in ma_dict.items():
        trade_rets = []
        for idx in breakout_indices:
            entry_c = closes[idx]
            if entry_c <= 0:
                continue
            exit_idx = min(n - 1, idx + 90)
            below_streak = 0
            for j in range(idx + 3, min(n, idx + 91)):
                ma_v = ma_arr[j]
                if not math.isfinite(ma_v) or ma_v <= 0:
                    continue
                if closes[j] < ma_v:
                    below_streak += 1
                    if below_streak >= 2:
                        exit_idx = j
                        break
                else:
                    below_streak = 0
            trade_rets.append(((closes[exit_idx] / entry_c) - 1.0) * 100.0)
        comparison[ma_name] = _r(np.mean(trade_rets) if trade_rets else 0.0, 2)

    best_ma = max(comparison, key=comparison.get) if comparison else "21-EMA"
    return best_ma, comparison


def _classify_archetype(fp, best_style, strat_map, gap_dna, beta_up):
    """Deterministically assign empirical trading archetype & concise summary."""
    bo = strat_map.get("breakout_20d", {})
    pb = strat_map.get("pullback_21ema", {})
    uc = strat_map.get("undercut_reclaim", {})
    sd = strat_map.get("deep_dip_50sma", {})

    tp = fp["trend_persistence"]
    br = fp["breakout_reliability"]
    sh = fp["shakeout_intensity"]
    mr = fp["mean_reversion"]
    oa = fp["overnight_alpha_share"]

    bo_pf = _sf(bo.get("profit_factor_20d"), 1.0)
    pb_pf = _sf(pb.get("profit_factor_20d"), 1.0)
    uc_pf = _sf(uc.get("profit_factor_20d"), 1.0)

    if oa >= 65.0 and _sf(gap_dna.get("overnight_cum_pct")) > _sf(gap_dna.get("intraday_cum_pct")) * 1.5:
        code = "OVERNIGHT_GAP_MOVER"
        label = "Overnight Gap Mover"
        icon = "🌙"
        color = "#a855f7"
        summary = (
            f"Generates {gap_dna.get('overnight_cum_pct', 0):+.1f}% cumulative overnight drift vs "
            f"{gap_dna.get('intraday_cum_pct', 0):+.1f}% intraday, with {gap_dna.get('gap_up_follow_through_pct', 50)}% "
            f"up-gap follow-through ({gap_dna.get('gap_up_verdict', 'BALANCED')})."
        )
    elif sh >= 62.0 and uc_pf >= max(bo_pf, pb_pf) * 0.95 and _sf(uc.get("win_rate_20d")) >= 55.0:
        code = "SHAKEOUT_RECLAIM"
        label = "Shakeout & Reclaim Specialist"
        icon = "⚡"
        color = "#f59e0b"
        summary = (
            f"Frequently runs stops before rallying (shakeout {sh:.0f}/100); Undercut & Reclaim entries "
            f"win {uc.get('win_rate_20d', 0)}% over 20D (PF {uc.get('profit_factor_20d', 0)}x)."
        )
    elif best_style and best_style["id"] == "breakout_20d" and bo_pf >= pb_pf and br >= 58.0:
        code = "BREAKOUT_RUNNER"
        label = "Breakout Momentum Runner"
        icon = "🚀"
        color = "#10b981"
        summary = (
            f"Follows through cleanly on expansion: 20D Breakouts win {bo.get('win_rate_20d', 0)}% "
            f"with PF {bo.get('profit_factor_20d', 0)}x and avg 20D gain {bo.get('avg_ret_20d', 0):+.2f}%."
        )
    elif tp >= 62.0 and pb_pf >= 1.35:
        code = "CLEAN_TREND_SURFER"
        label = "Clean Trend Surfer"
        icon = "🌊"
        color = "#38bdf8"
        summary = (
            f"Respects institutional moving-average glide paths (trend persistence {tp:.0f}/100, "
            f"Up-Beta {beta_up:.2f}x); 21-EMA pullbacks yield {pb.get('win_rate_20d', 0)}% 20D win rate."
        )
    elif mr >= 60.0 or max(pb_pf, _sf(sd.get("profit_factor_20d"), 1.0)) > bo_pf * 1.25:
        code = "MEAN_REVERTER"
        label = "Pullback / Dip Buyer"
        icon = "🧲"
        color = "#22d3ee"
        best_pb = best_style or pb
        summary = (
            f"Chasing highs underperforms pullbacks: {best_pb.get('name', '21-EMA Pullback')} achieves "
            f"{best_pb.get('win_rate_20d', 0)}% 20D wins (PF {best_pb.get('profit_factor_20d', 0)}x) vs breakout PF {bo_pf:.2f}x."
        )
    else:
        code = "HYBRID_SWING_LEADER"
        label = "Tactical Swing Compounder"
        icon = "⚖️"
        color = "#94a3b8"
        chosen = best_style or bo
        summary = (
            f"Balanced multi-regime behavior (trend {tp:.0f}/100, shakeout {sh:.0f}/100); "
            f"{chosen.get('name', '21-EMA Pullback')} leads with PF {chosen.get('profit_factor_20d', 0)}x."
        )

    secondary_parts = []
    if fp["volatility_temperament"] >= 68:
        secondary_parts.append("High-Beta Volatile")
    elif fp["volatility_temperament"] <= 35:
        secondary_parts.append("Low-Noise Compounder")
    if oa >= 60:
        secondary_parts.append("Overnight-Driven")
    if sh >= 58 and code != "SHAKEOUT_RECLAIM":
        secondary_parts.append("Stop-Hunting Wicks")
    secondary_trait = " · ".join(secondary_parts) if secondary_parts else "Institutional Core Profile"

    return {
        "code": code,
        "label": label,
        "icon": icon,
        "color": color,
        "secondary_trait": secondary_trait,
        "summary": summary,
    }


def calculate_dna(ticker, years=10, force_refresh=False):
    try:
        sym = str(ticker or "").upper().strip()
        if not sym:
            return {"error": "No ticker provided"}
        try:
            req_years = int(years)
        except Exception:
            req_years = 10
        req_years = max(3, min(15, req_years))

        now_ts = time.time()
        cache_key = (sym, req_years)
        if not force_refresh and cache_key in _DNA_CACHE:
            entry = _DNA_CACHE[cache_key]
            if (now_ts - entry["ts"]) < _DNA_TTL_SEC:
                return entry["payload"]

        df, source = _load_multi_year_ohlcv(sym, years=req_years)
        if df is None or df.empty or len(df) < 250:
            return {"error": f"Not enough historical data for {sym} ({len(df) if df is not None else 0} bars)."}

        close = df["Close"].astype(float)
        high = df["High"].astype(float)
        low = df["Low"].astype(float)
        open_s = df["Open"].astype(float)
        vol = df["Volume"].astype(float)
        n = len(df)

        # --- Core MAs ---
        ma10 = close.ewm(span=10, adjust=False).mean()
        ma21 = close.ewm(span=21, adjust=False).mean()
        ma50 = close.rolling(window=50).mean()
        ma200 = close.rolling(window=200).mean()
        vol20 = vol.rolling(window=20).mean()

        # 1. Moving Average Respect Matrix (preserved backward-compatible keys)
        def get_ma_respect(ma_series):
            touches = (low < ma_series * 1.015) & (close > ma_series * 0.985)
            fwd_ret = close.shift(-5) / close - 1.0
            touch_returns = fwd_ret[touches].dropna()
            if len(touch_returns) == 0:
                return 0.0, 0
            bounces = int((touch_returns > 0.03).sum())
            slices = int((touch_returns < -0.03).sum())
            if (bounces + slices) == 0:
                return 0.0, 0
            return bounces / float(bounces + slices), bounces

        respect_10, _ = get_ma_respect(ma10)
        respect_21, _ = get_ma_respect(ma21)
        respect_50, _ = get_ma_respect(ma50)
        respect_200, _ = get_ma_respect(ma200)

        ma_stats = {
            "10-EMA": _r(respect_10 * 100.0, 1),
            "21-EMA": _r(respect_21 * 100.0, 1),
            "50-SMA": _r(respect_50 * 100.0, 1),
            "200-SMA": _r(respect_200 * 100.0, 1),
        }
        best_ma = max(ma_stats, key=ma_stats.get)

        # 2. Maximum Extension
        ext_50 = ((high / ma50) - 1.0).dropna()
        ext_200 = ((high / ma200) - 1.0).dropna()
        max_ext_50 = float(ext_50.max()) if not ext_50.empty else 0.0
        max_ext_200 = float(ext_200.max()) if not ext_200.empty else 0.0

        # 3. Biggest Streaks & Above-10-EMA Runs
        is_green = close > open_s
        streak_groups = (~is_green).cumsum()
        max_green_streak = int(is_green.groupby(streak_groups).sum().max()) if n else 0

        above_10 = close > ma10
        run_groups = (~above_10).cumsum()
        above_df = df[above_10]
        if not above_df.empty:
            run_returns = above_df.groupby(run_groups[above_10]).apply(
                lambda g: (float(g["Close"].iloc[-1]) / float(g["Close"].iloc[0]) - 1.0)
                if len(g) >= 2 and float(g["Close"].iloc[0]) > 0 else 0.0
            )
            max_run_pct = float(run_returns.max()) if not run_returns.empty else 0.0
        else:
            max_run_pct = 0.0

        # 4. Whale Activity (400%+ volume surge continuation)
        vol_surge = vol > (vol20 * 4.0)
        surge_dates = df[vol_surge].index
        whale_str = "No massive 400%+ volume surges found."
        if len(surge_dates) > 0:
            best_surge = surge_dates[-1]
            idx_loc = df.index.get_loc(best_surge)
            if isinstance(idx_loc, slice):
                idx_loc = idx_loc.start
            if idx_loc < n - 60:
                p_at = float(close.iloc[idx_loc])
                p_60 = float(close.iloc[idx_loc + 60])
                if p_60 > p_at:
                    whale_str = f"Confirmed Whale Entry on {best_surge.strftime('%Y-%m-%d')}! Trend continued successfully."
                else:
                    whale_str = f"Whale Fakeout on {best_surge.strftime('%Y-%m-%d')}. Price collapsed within 60 days."
            else:
                whale_str = f"Recent volume climax on {best_surge.strftime('%Y-%m-%d')} (Waiting 60 days to confirm trend)."

        # 5. Technical Adherence Score + Consolidation Timing + 90D Pattern
        ma200_roc = ma200.pct_change()
        noise = ma200_roc.std()
        score = max(0.0, min(100.0, 100.0 - (_sf(noise) * 20000.0))) if pd.notna(noise) else 50.0

        prev_c = close.shift(1)
        tr = np.maximum(high - low, np.maximum((high - prev_c).abs(), (low - prev_c).abs()))
        atr14 = tr.rolling(14).mean()
        natr = (atr14 / close) * 100.0
        natr_50 = natr.rolling(50).mean()

        is_breakout_s = close > high.shift(1).rolling(20).max()
        is_consolidating = (natr < natr_50) & (~is_breakout_s)
        consolidation_groups = (~is_consolidating).cumsum()
        consolidation_phases = is_consolidating.groupby(consolidation_groups).sum()
        consolidation_phases = consolidation_phases[consolidation_phases > 3]
        median_consolidation = int(consolidation_phases.median()) if not consolidation_phases.empty else 14

        current_consolidation_days = 0
        if bool(is_consolidating.iloc[-1]):
            for val_c in is_consolidating.iloc[::-1]:
                if bool(val_c):
                    current_consolidation_days += 1
                else:
                    break

        timing_str = f"Usually rests for {median_consolidation} days. Currently expanding (Not consolidating)."
        if current_consolidation_days > 0:
            timing_str = f"Currently on Day {current_consolidation_days} of consolidation. Historical Median: {median_consolidation} days."

        recent_90 = df.iloc[-90:]
        max_90_high = float(recent_90["High"].max())
        max_90_idx = recent_90["High"].idxmax()
        days_since_peak = int((recent_90.index[-1] - max_90_idx).days)
        curr_price = float(close.iloc[-1])
        drawdown_from_peak = (max_90_high - curr_price) / max_90_high if max_90_high > 0 else 0.0
        pattern_str = "No clear pattern (Messy/Choppy)"
        if 30 <= days_since_peak <= 80 and drawdown_from_peak < 0.08 and current_consolidation_days > 3:
            pattern_str = "Cup & Handle Building ☕"
        elif 5 <= days_since_peak <= 20 and drawdown_from_peak < 0.15 and _sf(natr.iloc[-1]) < _sf(natr.iloc[-max(1, min(len(natr) - 1, days_since_peak))]):
            pattern_str = "Bull Flag Consolidating 🚩"
        elif days_since_peak > 80 and drawdown_from_peak < 0.20:
            pattern_str = "Saucer / Rounded Bottom 🥣"

        # =====================================================================
        # PHASE 3: 5-10Y EMPIRICAL STOCK PERSONALITY & PLAYBOOK ENGINE
        # =====================================================================
        closes_np = close.to_numpy(dtype=float)
        highs_np = high.to_numpy(dtype=float)
        lows_np = low.to_numpy(dtype=float)
        opens_np = open_s.to_numpy(dtype=float)
        ma10_np = ma10.to_numpy(dtype=float)
        ma21_np = ma21.to_numpy(dtype=float)
        ma50_np = ma50.to_numpy(dtype=float)
        ma200_np = ma200.to_numpy(dtype=float)
        atr14_np = atr14.fillna(close * 0.02).to_numpy(dtype=float)
        vol20_np = vol20.fillna(vol).to_numpy(dtype=float)
        vols_np = vol.to_numpy(dtype=float)

        rng_bar = np.maximum(highs_np - lows_np, 1e-6)
        clv_np = (closes_np - lows_np) / rng_bar

        prev_hi20 = pd.Series(highs_np).shift(1).rolling(20).max().to_numpy(dtype=float)
        prev_lo10 = pd.Series(lows_np).shift(1).rolling(10).min().to_numpy(dtype=float)
        prev_close_np = pd.Series(closes_np).shift(1).to_numpy(dtype=float)

        cond_bo = (closes_np > prev_hi20) & (closes_np > ma50_np) & (vols_np >= 1.2 * vol20_np)
        cond_pb21 = (closes_np > ma50_np) & (ma21_np > ma50_np) & (lows_np <= ma21_np * 1.012) & (closes_np >= ma21_np * 0.99)
        cond_undercut = (closes_np > ma200_np) & ((lows_np < prev_lo10) | (prev_close_np < ma21_np)) & (closes_np > ma21_np) & (clv_np >= 0.55)
        cond_dip50 = (ma50_np > ma200_np) & (lows_np <= ma50_np * 1.015) & (closes_np >= ma50_np * 0.99)

        bt_bo = _run_event_backtest("20D Breakout", "breakout_20d", cond_bo, closes_np, highs_np, lows_np, n, cooldown=10)
        bt_pb = _run_event_backtest("21-EMA Pullback", "pullback_21ema", cond_pb21, closes_np, highs_np, lows_np, n, cooldown=10)
        bt_uc = _run_event_backtest("Undercut & Reclaim", "undercut_reclaim", cond_undercut, closes_np, highs_np, lows_np, n, cooldown=10)
        bt_sd = _run_event_backtest("50-SMA Deep Dip", "deep_dip_50sma", cond_dip50, closes_np, highs_np, lows_np, n, cooldown=10)

        raw_strats = [bt_bo, bt_pb, bt_uc, bt_sd]
        strategy_matrix = [
            {k: v for k, v in s.items() if not k.startswith("_")}
            for s in raw_strats
        ]
        strat_map = {s["id"]: s for s in strategy_matrix}

        viable_strats = [s for s in strategy_matrix if s["trades"] >= 6]
        best_entry_style = (
            max(viable_strats, key=lambda s: (s["profit_factor_20d"], s["win_rate_20d"]))
            if viable_strats else max(strategy_matrix, key=lambda s: s["trades"])
        )
        worst_entry_style = (
            min(viable_strats, key=lambda s: (s["profit_factor_20d"], s["win_rate_20d"]))
            if len(viable_strats) >= 2 else None
        )

        # --- Stop-Loss & Shakeout Calibration (Winner MAE + Trailing MA) ---
        win_maes = []
        win_mae_atrs = []
        for s in raw_strats:
            for idx_e, r20, mae20 in zip(s["_indices"], s["_rets20"], s["_maes20"]):
                if r20 >= 5.0:
                    win_maes.append(abs(mae20))
                    atr_pct_e = (atr14_np[idx_e] / closes_np[idx_e]) * 100.0 if closes_np[idx_e] > 0 else 2.0
                    win_mae_atrs.append(abs(mae20) / max(atr_pct_e, 0.4))

        if len(win_maes) < 8:
            for i in range(20, n - 21, 5):
                c0 = closes_np[i]
                if c0 <= 0:
                    continue
                if ((closes_np[i + 20] / c0) - 1.0) * 100.0 >= 5.0:
                    mae = abs(min(0.0, ((float(np.min(lows_np[i + 1 : i + 21])) / c0) - 1.0) * 100.0))
                    win_maes.append(mae)
                    atr_pct_e = (atr14_np[i] / c0) * 100.0
                    win_mae_atrs.append(mae / max(atr_pct_e, 0.4))

        mae_arr = np.asarray(win_maes, dtype=float) if win_maes else np.asarray([3.5, 5.2, 6.8], dtype=float)
        mae_atr_arr = np.asarray(win_mae_atrs, dtype=float) if win_mae_atrs else np.asarray([1.4, 1.8], dtype=float)

        med_mae = _r(np.median(mae_arr), 2)
        p75_mae = _r(np.percentile(mae_arr, 75), 2)
        p75_mae_atr = _r(np.percentile(mae_atr_arr, 75), 2)
        rec_stop_pct = round(max(2.5, min(14.0, p75_mae * 1.08)), 1)
        rec_stop_atr = round(max(1.0, min(3.5, p75_mae_atr * 1.05)), 2)

        stop_out_rates = {
            "3pct": _r(np.mean(mae_arr >= 3.0) * 100.0, 1),
            "5pct": _r(np.mean(mae_arr >= 5.0) * 100.0, 1),
            "7pct": _r(np.mean(mae_arr >= 7.0) * 100.0, 1),
            "10pct": _r(np.mean(mae_arr >= 10.0) * 100.0, 1),
        }

        bo_and_uc_indices = sorted(set(bt_bo["_indices"] + bt_uc["_indices"]))
        best_trailing_ma, trail_comparison = _compute_trailing_ma_expectancy(
            bo_and_uc_indices,
            closes_np,
            {"10-EMA": ma10_np, "21-EMA": ma21_np, "50-SMA": ma50_np},
            n,
        )

        risk_calibration = {
            "winner_sample_n": int(len(win_maes)),
            "median_winner_mae_pct": med_mae,
            "p75_winner_mae_pct": p75_mae,
            "p75_winner_mae_atr": p75_mae_atr,
            "stop_out_rates": stop_out_rates,
            "recommended_stop_pct": rec_stop_pct,
            "recommended_stop_atr": rec_stop_atr,
            "best_trailing_ma": best_trailing_ma,
            "trail_comparison": trail_comparison,
        }

        # --- Overnight vs Intraday & Gap DNA ---
        on_ret = (open_s / close.shift(1) - 1.0).replace([np.inf, -np.inf], np.nan).dropna()
        id_ret = (close / open_s - 1.0).replace([np.inf, -np.inf], np.nan).dropna()
        on_cum = ((1.0 + on_ret).prod() - 1.0) * 100.0 if not on_ret.empty else 0.0
        id_cum = ((1.0 + id_ret).prod() - 1.0) * 100.0 if not id_ret.empty else 0.0
        on_wr = float(np.mean(on_ret > 0) * 100.0) if not on_ret.empty else 50.0
        id_wr = float(np.mean(id_ret > 0) * 100.0) if not id_ret.empty else 50.0

        on_abs_drift = float(on_ret.abs().sum())
        id_abs_drift = float(id_ret.abs().sum())
        on_drift_share = (on_abs_drift / max(on_abs_drift + id_abs_drift, 1e-6)) * 100.0

        gap_pct_s = ((open_s / close.shift(1)) - 1.0) * 100.0
        fwd5_from_open = ((close.shift(-5) / open_s) - 1.0) * 100.0
        intraday_from_open = ((close / open_s) - 1.0) * 100.0

        gap_up_mask = gap_pct_s >= 2.0
        gap_dn_mask = gap_pct_s <= -2.0
        gu_cnt = int(gap_up_mask.sum())
        gd_cnt = int(gap_dn_mask.sum())

        gu_ft = float((intraday_from_open[gap_up_mask] > 0).mean() * 100.0) if gu_cnt > 0 else 50.0
        gu_5d = float(fwd5_from_open[gap_up_mask].dropna().mean()) if gu_cnt > 0 and not fwd5_from_open[gap_up_mask].dropna().empty else 0.0
        gd_bounce = float((intraday_from_open[gap_dn_mask] > 0).mean() * 100.0) if gd_cnt > 0 else 50.0
        gd_5d = float(fwd5_from_open[gap_dn_mask].dropna().mean()) if gd_cnt > 0 and not fwd5_from_open[gap_dn_mask].dropna().empty else 0.0

        if on_cum > max(id_cum * 1.4, 20.0) and on_drift_share >= 30.0:
            dom_session = "OVERNIGHT"
        elif id_cum > max(on_cum * 1.4, 20.0):
            dom_session = "INTRADAY"
        else:
            dom_session = "BALANCED"

        gap_up_verdict = "GAP & GO" if gu_ft >= 52.0 else "GAP FADE"
        gap_intraday_dna = {
            "overnight_cum_pct": _r(on_cum, 1),
            "intraday_cum_pct": _r(id_cum, 1),
            "overnight_win_rate": _r(on_wr, 1),
            "intraday_win_rate": _r(id_wr, 1),
            "overnight_drift_share_pct": _r(on_drift_share, 1),
            "dominant_session": dom_session,
            "gap_up_count": gu_cnt,
            "gap_up_follow_through_pct": _r(gu_ft, 1),
            "gap_up_5d_avg_pct": _r(gu_5d, 2),
            "gap_up_verdict": gap_up_verdict,
            "gap_down_count": gd_cnt,
            "gap_down_bounce_pct": _r(gd_bounce, 1),
            "gap_down_5d_avg_pct": _r(gd_5d, 2),
        }

        # --- Beta Asymmetry, Drawdown & 12-Month Seasonality ---
        ret1 = close.pct_change().dropna()
        spy_df = _get_spy_benchmark(years=req_years)
        overall_beta, up_beta, down_beta, spy_corr = 1.0, 1.0, 1.0, 0.5
        aligned_df = pd.DataFrame()
        if spy_df is not None and not spy_df.empty:
            spy_ret1 = spy_df["Close"].pct_change().dropna()
            aligned_df = pd.DataFrame({"stk": ret1, "spy": spy_ret1}).dropna()
            if len(aligned_df) >= 60:
                spy_var = float(aligned_df["spy"].var())
                if spy_var > 1e-10:
                    overall_beta = float(aligned_df["stk"].cov(aligned_df["spy"]) / spy_var)
                spy_corr = float(aligned_df["stk"].corr(aligned_df["spy"]))
                up_sub = aligned_df[aligned_df["spy"] > 0]
                dn_sub = aligned_df[aligned_df["spy"] < 0]
                if len(up_sub) >= 25 and float(up_sub["spy"].var()) > 1e-10:
                    up_beta = float(up_sub["stk"].cov(up_sub["spy"]) / float(up_sub["spy"].var()))
                if len(dn_sub) >= 25 and float(dn_sub["spy"].var()) > 1e-10:
                    down_beta = float(dn_sub["stk"].cov(dn_sub["spy"]) / float(dn_sub["spy"].var()))

        beta_asym = up_beta - down_beta

        adr_series = ((high - low) / low) * 100.0
        med_adr_pct = float(adr_series.median())
        curr_adr_20 = float(adr_series.iloc[-20:].mean()) if n >= 20 else med_adr_pct
        rolling_adr20 = adr_series.rolling(20).mean().dropna()
        adr_pctile = float((rolling_adr20 <= curr_adr_20).mean() * 100.0) if not rolling_adr20.empty else 50.0

        running_peak = close.cummax()
        dd_series = ((close / running_peak) - 1.0) * 100.0
        max_dd_pct = float(dd_series.min())

        # Bull runs above 21EMA & Pullback legs below 21EMA
        above_21 = close > ma21
        ab21_groups = (~above_21).cumsum()
        bull_legs_days, bull_legs_ret = [], []
        if not df[above_21].empty:
            for _, grp in df[above_21].groupby(ab21_groups[above_21]):
                if len(grp) >= 5:
                    bull_legs_days.append(len(grp))
                    bull_legs_ret.append(((float(grp["Close"].iloc[-1]) / float(grp["Close"].iloc[0])) - 1.0) * 100.0)
        med_bull_days = int(np.median(bull_legs_days)) if bull_legs_days else 18
        med_bull_ret = float(np.median(bull_legs_ret)) if bull_legs_ret else 6.0

        below_21 = close < ma21
        bl21_groups = (~below_21).cumsum()
        pb_depths = []
        if not df[below_21].empty:
            for _, grp in df[below_21].groupby(bl21_groups[below_21]):
                if len(grp) >= 3:
                    p0 = float(grp["High"].iloc[0])
                    if p0 > 0:
                        pb_depths.append(((float(grp["Low"].min()) / p0) - 1.0) * 100.0)
        med_pb_pct = float(np.median(pb_depths)) if pb_depths else -5.0

        # Monthly seasonality
        m_close = close.resample("ME").last() if hasattr(pd.Series, "resample") else pd.Series(dtype=float)
        if m_close.empty or len(m_close) < 12:
            m_close = close.groupby([close.index.year, close.index.month]).last()
            m_ret = m_close.pct_change().dropna() * 100.0
            m_months = m_ret.index.get_level_values(1)
        else:
            m_ret = m_close.pct_change().dropna() * 100.0
            m_months = m_ret.index.month

        month_names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        monthly_stats = []
        for m_num in range(1, 13):
            vals = m_ret[m_months == m_num]
            cnt_m = int(len(vals))
            avg_m = float(vals.mean()) if cnt_m > 0 else 0.0
            wr_m = float((vals > 0).mean() * 100.0) if cnt_m > 0 else 50.0
            monthly_stats.append({
                "month": month_names[m_num - 1],
                "month_num": m_num,
                "avg_ret_pct": _r(avg_m, 2),
                "win_rate_pct": _r(wr_m, 0),
                "years_n": cnt_m,
            })

        sorted_months = sorted(monthly_stats, key=lambda x: x["avg_ret_pct"], reverse=True)
        best_months = [m["month"] for m in sorted_months[:3]]
        worst_months = [m["month"] for m in sorted_months[-3:]]

        regime_seasonality = {
            "overall_beta": _r(overall_beta, 2),
            "up_beta": _r(up_beta, 2),
            "down_beta": _r(down_beta, 2),
            "beta_asymmetry": _r(beta_asym, 2),
            "spy_corr": _r(spy_corr, 2),
            "median_adr_pct": _r(med_adr_pct, 2),
            "current_adr_20d_pct": _r(curr_adr_20, 2),
            "adr_percentile": _r(adr_pctile, 0),
            "max_drawdown_pct": _r(max_dd_pct, 1),
            "median_bull_run_days": med_bull_days,
            "median_bull_run_pct": _r(med_bull_ret, 1),
            "median_pullback_pct": _r(med_pb_pct, 1),
            "best_months": best_months,
            "worst_months": worst_months,
            "monthly_stats": monthly_stats,
        }

        # --- 6-Axis Empirical Fingerprint (0-100) ---
        eff20_s = ((close - close.shift(20)).abs() / close.diff().abs().rolling(20).sum().replace(0, np.nan)).dropna()
        med_eff20 = float(eff20_s.median()) if not eff20_s.empty else 0.30
        aligned_stack_pct = float(((close > ma21) & (ma21 > ma50)).mean() * 100.0)
        ret5 = close.pct_change(5).dropna()
        var1 = float(ret1.var()) if len(ret1) > 10 else 1e-5
        var5 = float(ret5.var()) if len(ret5) > 10 else 5e-5
        vr5 = var5 / max(5.0 * var1, 1e-8)

        trend_persistence = _clamp((med_eff20 / 0.50) * 42.0 + (aligned_stack_pct / 70.0) * 33.0 + (_clamp(vr5, 0.5, 1.5) / 1.5) * 25.0)
        breakout_reliability = _clamp(bt_bo["win_rate_20d"] * 0.65 + min(3.0, bt_bo["profit_factor_20d"]) * 12.0)

        shake_rate = (cond_undercut.sum() / max(float(n), 1.0)) * 100.0
        lower_wick_ratio = float(((np.minimum(opens_np, closes_np) - lows_np) / rng_bar).mean() * 100.0)
        shakeout_intensity = _clamp(shake_rate * 4.2 + lower_wick_ratio * 1.15 + max(0.0, bt_uc["profit_factor_20d"] - 1.0) * 14.0)

        pb_vs_bo_ratio = (_sf(bt_pb["profit_factor_20d"], 1.0) + 0.1) / max(_sf(bt_bo["profit_factor_20d"], 1.0) + 0.1, 0.2)
        mr_vr_bonus = max(0.0, (1.1 - vr5) * 45.0)
        mean_reversion = _clamp(min(60.0, pb_vs_bo_ratio * 32.0) + mr_vr_bonus + max(0.0, bt_pb["win_rate_20d"] - 45.0) * 0.6)

        overnight_alpha_share = _clamp(on_drift_share * 0.85 + max(0.0, on_wr - 48.0) * 2.5)
        volatility_temperament = _clamp((med_adr_pct / 7.0) * 100.0)

        fingerprint = {
            "trend_persistence": int(round(trend_persistence)),
            "breakout_reliability": int(round(breakout_reliability)),
            "shakeout_intensity": int(round(shakeout_intensity)),
            "mean_reversion": int(round(mean_reversion)),
            "overnight_alpha_share": int(round(overnight_alpha_share)),
            "volatility_temperament": int(round(volatility_temperament)),
        }

        archetype = _classify_archetype(fingerprint, best_entry_style, strat_map, gap_intraday_dna, up_beta)

        # --- Personality Drift (Last 60D vs 5-10Y Baseline) ---
        adr_60d = float(adr_series.iloc[-60:].mean()) if n >= 60 else curr_adr_20
        adr_ratio = adr_60d / max(med_adr_pct, 0.1)
        eff_60d = float(eff20_s.iloc[-60:].mean()) if len(eff20_s) >= 60 else med_eff20
        corr_60d = float(aligned_df["stk"].iloc[-60:].corr(aligned_df["spy"].iloc[-60:])) if len(aligned_df) >= 60 else spy_corr
        corr_60d = _sf(corr_60d, spy_corr)

        drift_reasons = []
        if adr_ratio >= 1.40:
            drift_reasons.append(f"ADR running {adr_ratio:.2f}x 10Y norm ({adr_60d:.1f}% vs {med_adr_pct:.1f}%)")
        elif adr_ratio <= 0.68:
            drift_reasons.append(f"Volatility compressed ({adr_ratio:.2f}x baseline)")
        if abs(corr_60d - spy_corr) >= 0.30:
            drift_reasons.append(f"SPY corr shifted ({corr_60d:.2f} vs {spy_corr:.2f})")
        if abs(eff_60d - med_eff20) >= 0.16:
            drift_reasons.append(f"Trend efficiency shifted ({eff_60d:.2f} vs {med_eff20:.2f})")

        drift_detected = len(drift_reasons) > 0
        personality_drift = {
            "adr_60d_pct": _r(adr_60d, 2),
            "adr_baseline_pct": _r(med_adr_pct, 2),
            "adr_ratio": _r(adr_ratio, 2),
            "corr_spy_60d": _r(corr_60d, 2),
            "corr_spy_baseline": _r(spy_corr, 2),
            "trend_eff_60d": _r(eff_60d, 2),
            "trend_eff_baseline": _r(med_eff20, 2),
            "drift_detected": drift_detected,
            "drift_badge": "DRIFT ALERT" if drift_detected else "TRUE TO DNA",
            "drift_summary": " · ".join(drift_reasons) if drift_reasons else f"Last 60D tracks {req_years}Y behavioral baseline ({adr_ratio:.2f}x ADR norm).",
        }

        # --- Actionable Ticker-Specific Playbook Rules ---
        avoid_txt = (
            f"Avoid {worst_entry_style['name']} ({worst_entry_style['win_rate_20d']}% win, PF {worst_entry_style['profit_factor_20d']}x)"
            if worst_entry_style and worst_entry_style["id"] != best_entry_style["id"]
            else f"Avoid chasing outside top window; seasonal drag in {', '.join(worst_months)}"
        )
        playbook_rules = [
            {
                "tag": "ENTRY",
                "color": "#10b981",
                "text": f"Favor {best_entry_style['name']} ({best_entry_style['win_rate_20d']}% 20D win, PF {best_entry_style['profit_factor_20d']}x over {best_entry_style['trades']} setups).",
            },
            {
                "tag": "STOP",
                "color": "#f59e0b",
                "text": f"Set anti-shakeout stop near -{rec_stop_pct}% ({rec_stop_atr}x ATR); a tight -3% stop shakes out {stop_out_rates['3pct']}% of winners.",
            },
            {
                "tag": "TRAIL",
                "color": "#38bdf8",
                "text": f"Trail winning swings with {best_trailing_ma} ({trail_comparison.get(best_trailing_ma, 0):+.2f}% avg trend ride; primary bounce guard: {best_ma} at {ma_stats[best_ma]}%).",
            },
            {
                "tag": "AVOID",
                "color": "#fb7185",
                "text": f"{avoid_txt}. Weakest months: {', '.join(worst_months)}.",
            },
        ]

        history_window = {
            "start_date": df.index[0].strftime("%Y-%m-%d"),
            "end_date": df.index[-1].strftime("%Y-%m-%d"),
            "trading_days": int(n),
            "years_covered": _r(n / 252.0, 1),
            "requested_years": int(req_years),
            "source": source,
        }

        payload = {
            "ticker": sym,
            # Legacy keys preserved 100%
            "best_ma": best_ma,
            "ma_respect": ma_stats,
            "max_ext_50": _r(max_ext_50 * 100.0, 1),
            "max_ext_200": _r(max_ext_200 * 100.0, 1),
            "max_green_streak": max_green_streak,
            "max_run_above_10ema": _r(max_run_pct * 100.0, 1),
            "whale_insight": whale_str,
            "technical_score": _r(score, 1),
            "current_pattern": pattern_str,
            "consolidation_timing": timing_str,
            # New 5-10Y Stock Personality Profiler keys
            "history_window": history_window,
            "archetype": archetype,
            "fingerprint": fingerprint,
            "strategy_matrix": strategy_matrix,
            "best_entry_style": best_entry_style,
            "worst_entry_style": worst_entry_style,
            "risk_calibration": risk_calibration,
            "gap_intraday_dna": gap_intraday_dna,
            "regime_seasonality": regime_seasonality,
            "personality_drift": personality_drift,
            "playbook_rules": playbook_rules,
        }

        _DNA_CACHE[cache_key] = {"ts": now_ts, "payload": payload}
        return payload
    except Exception as e:
        return {"error": str(e)}


if __name__ == "__main__":
    import pprint
    res = calculate_dna("NVDA", years=10)
    pprint.pprint({k: v for k, v in res.items() if k != "regime_seasonality"})
