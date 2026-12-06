import math
import numpy as np
import pandas as pd
import yfinance as yf


def _sf(val, default=0.0):
    """Safe finite float conversion."""
    try:
        f = float(val)
        return f if math.isfinite(f) else float(default)
    except Exception:
        return float(default)


def _r(val, digits=2, default=0.0):
    return round(_sf(val, default), digits)


def calculate_adr_metrics(df):
    """
    Calculate 10D, 20D, and 50D Average Daily Range % ((High - Low) / Low * 100),
    plus weighted effective_adr and 10D/50D volatility expansion ratio.
    """
    if df is None or len(df) < 10:
        return {
            "adr_10d": 0.0,
            "adr_20d": 0.0,
            "adr_50d": 0.0,
            "effective_adr": 0.0,
            "expansion_ratio": 1.0,
        }

    high = pd.to_numeric(df["High"], errors="coerce").astype(float)
    low = pd.to_numeric(df["Low"], errors="coerce").replace(0, np.nan).astype(float)
    daily_range_pct = (((high - low) / low) * 100.0).replace([np.inf, -np.inf], np.nan).dropna()
    if daily_range_pct.empty:
        return {
            "adr_10d": 0.0,
            "adr_20d": 0.0,
            "adr_50d": 0.0,
            "effective_adr": 0.0,
            "expansion_ratio": 1.0,
        }

    adr_10d = _sf(daily_range_pct.iloc[-10:].mean()) if len(daily_range_pct) >= 10 else _sf(daily_range_pct.mean())
    adr_20d = _sf(daily_range_pct.iloc[-20:].mean()) if len(daily_range_pct) >= 20 else adr_10d
    adr_50d = _sf(daily_range_pct.iloc[-50:].mean()) if len(daily_range_pct) >= 50 else adr_20d
    effective_adr = (adr_10d * 0.6) + (adr_20d * 0.4)
    exp_ratio = (adr_10d / adr_50d) if adr_50d > 0 else 1.0

    return {
        "adr_10d": _r(adr_10d, 2),
        "adr_20d": _r(adr_20d, 2),
        "adr_50d": _r(adr_50d, 2),
        "effective_adr": _r(effective_adr, 2),
        "expansion_ratio": _r(exp_ratio, 2, 1.0),
    }


def classify_personality(adr_10d, adr_20d):
    """
    Ross Haber's 3-Tier Classification:
    1. Tight & Orderly: ~1% to 3.5%
    2. In-Between: ~3.5% to 6.0%
    3. Wide & Loose: > 6.0%
    """
    effective_adr = (_sf(adr_10d) * 0.6) + (_sf(adr_20d) * 0.4)

    if effective_adr <= 3.5:
        return {
            "tier": "TIGHT_AND_ORDERLY",
            "tier_label": "Tight & Orderly",
            "tier_color": "#10b981",
            "badge_color": "rgba(16, 185, 129, 0.15)",
            "sizing_recommendation": "Full Position (Core Book Leader)",
            "max_allocation_pct": 100,
            "playbook": "High-conviction core position. Narrow daily spreads, minimal emotional shakeout, institutional accumulation glide. Allows tight, logical stops without noise-induced stop-outs.",
        }
    elif effective_adr <= 6.0:
        return {
            "tier": "IN_BETWEEN",
            "tier_label": "In-Between",
            "tier_color": "#f59e0b",
            "badge_color": "rgba(245, 158, 11, 0.15)",
            "sizing_recommendation": "Moderate Size (Selective / Group Leader)",
            "max_allocation_pct": 60,
            "playbook": "Trade selectively. Must be a liquid leader in a leading industry group. The ADR number gets it on the radar; the chart's visual respect for support decides the trade.",
        }
    else:
        return {
            "tier": "WIDE_AND_LOOSE",
            "tier_label": "Wide & Loose",
            "tier_color": "#ef4444",
            "badge_color": "rgba(239, 68, 68, 0.15)",
            "sizing_recommendation": "Small / Satellite (Performance Enhancer Only)",
            "max_allocation_pct": 30,
            "playbook": "Performance enhancer only. Whippy, double-digit daily swings with erratic spread. Trade 1/4 to 1/3 size, take fast partial profits, and only trade when the core book is already working.",
        }


def detect_guardian_ma(df):
    """
    Evaluate historical respect over the last 200 bars (with 5-bar cooldown between tests)
    for 10-SMA, 21-SMA, 23-EMA, and 50-SMA, returning bounce win rates, test counts,
    live MA prices, and % distance from spot.
    """
    default_prices = {"10-SMA": 0.0, "21-SMA": 0.0, "23-EMA": 0.0, "50-SMA": 0.0}
    default_dists = {"10-SMA": 0.0, "21-SMA": 0.0, "23-EMA": 0.0, "50-SMA": 0.0}
    default_tests = {"10-SMA": 0, "21-SMA": 0, "23-EMA": 0, "50-SMA": 0}
    if df is None or len(df) < 55:
        return {
            "guardian_ma": "21-SMA",
            "respect_score": 75.0,
            "ma_matrix": {"10-SMA": 70.0, "21-SMA": 75.0, "23-EMA": 72.0, "50-SMA": 70.0},
            "ma_tests": default_tests,
            "ma_prices": default_prices,
            "ma_dist_pct": default_dists,
            "guardian_ma_price": 0.0,
            "dist_to_guardian_pct": 0.0,
        }

    close_s = pd.to_numeric(df["Close"], errors="coerce").astype(float)
    low_s = pd.to_numeric(df["Low"], errors="coerce").astype(float)
    high_s = pd.to_numeric(df["High"], errors="coerce").astype(float)

    mas = {
        "10-SMA": close_s.rolling(10).mean(),
        "21-SMA": close_s.rolling(21).mean(),
        "23-EMA": close_s.ewm(span=23, adjust=False).mean(),
        "50-SMA": close_s.rolling(50).mean(),
    }

    sub_slice = slice(-200, None)
    sub_close = close_s.iloc[sub_slice].to_numpy(dtype=float)
    sub_low = low_s.iloc[sub_slice].to_numpy(dtype=float)
    sub_high = high_s.iloc[sub_slice].to_numpy(dtype=float)
    sub_n = len(sub_close)
    spot = _sf(sub_close[-1], 0.0) if sub_n > 0 else 0.0

    respect_scores = {}
    ma_tests = {}
    ma_prices = {}
    ma_dist_pct = {}

    for ma_name, ma_series in mas.items():
        sub_ma = ma_series.iloc[sub_slice].to_numpy(dtype=float)
        last_ma_val = _sf(sub_ma[-1], 0.0) if sub_n > 0 else 0.0
        ma_prices[ma_name] = _r(last_ma_val, 2)
        ma_dist_pct[ma_name] = _r(((spot / last_ma_val) - 1.0) * 100.0, 2) if (last_ma_val > 0 and spot > 0) else 0.0

        bounces = 0
        total_tests = 0
        last_test_pos = -10

        for pos in range(sub_n - 5):
            ma_v = sub_ma[pos]
            c_v = sub_close[pos]
            l_v = sub_low[pos]
            if not (math.isfinite(ma_v) and math.isfinite(c_v) and math.isfinite(l_v)) or ma_v <= 0 or c_v <= 0:
                continue
            if l_v <= ma_v * 1.015 and c_v >= ma_v * 0.97:
                if (pos - last_test_pos) < 5:
                    continue
                last_test_pos = pos
                fwd_high = float(np.nanmax(sub_high[pos + 1 : pos + 6]))
                if math.isfinite(fwd_high) and ((fwd_high - c_v) / c_v) >= 0.03:
                    bounces += 1
                total_tests += 1

        ma_tests[ma_name] = int(total_tests)
        if total_tests < 2:
            respect_scores[ma_name] = 50.0
        else:
            respect_scores[ma_name] = _r((bounces / float(total_tests)) * 100.0, 1)

    best_ma = max(respect_scores, key=lambda k: (respect_scores[k], ma_tests.get(k, 0)))
    return {
        "guardian_ma": best_ma,
        "respect_score": respect_scores[best_ma],
        "ma_matrix": respect_scores,
        "ma_tests": ma_tests,
        "ma_prices": ma_prices,
        "ma_dist_pct": ma_dist_pct,
        "guardian_ma_price": ma_prices.get(best_ma, 0.0),
        "dist_to_guardian_pct": ma_dist_pct.get(best_ma, 0.0),
    }


def detect_character_change(df, adr_10d, adr_50d):
    """
    Detect Ross Haber's character-change signatures plus 10D tape orderliness metrics:
    1. 2-day consecutive close below 21-SMA after an uptrend.
    2. Volatility climax: 10D ADR >= 1.5x 50D baseline.
    3. 10D Tight Closes (|dClose%| <= 1.5%) & Wide Bars counts.
    """
    if df is None or len(df) < 25:
        return {
            "character_change_detected": False,
            "status": "NORMAL_GLIDE",
            "warning_level": "LOW",
            "signal": "Action orderly. Normal trend structure.",
            "consecutive_closes_below_21": 0,
            "consecutive_closes_above_21": 0,
            "sma_21_price": 0.0,
            "dist_to_21sma_pct": 0.0,
            "tight_closes_10d": 0,
            "wide_bars_10d": 0,
            "orderliness_label": "NORMAL",
        }

    close = pd.to_numeric(df["Close"], errors="coerce").astype(float)
    high = pd.to_numeric(df["High"], errors="coerce").astype(float)
    low = pd.to_numeric(df["Low"], errors="coerce").replace(0, np.nan).astype(float)
    sma_21 = close.rolling(21).mean()

    last_close = _sf(close.iloc[-1])
    prev_close = _sf(close.iloc[-2], last_close)
    last_sma = _sf(sma_21.iloc[-1], last_close)
    prev_sma = _sf(sma_21.iloc[-2], last_sma)
    dist_21_pct = _r(((last_close / last_sma) - 1.0) * 100.0, 2) if last_sma > 0 else 0.0

    # 10D tape orderliness metrics
    close_chg_10 = (close.pct_change().abs() * 100.0).iloc[-10:].dropna()
    tight_closes_10d = int((close_chg_10 <= 1.5).sum()) if not close_chg_10.empty else 0
    range_pct_10 = (((high - low) / low) * 100.0).iloc[-10:].dropna()
    wide_thresh = max(4.5, 1.5 * _sf(adr_50d, 3.0))
    wide_bars_10d = int((range_pct_10 >= wide_thresh).sum()) if not range_pct_10.empty else 0

    if tight_closes_10d >= 6 and wide_bars_10d <= 1:
        orderliness_label = "TIGHT / ORDERLY"
    elif wide_bars_10d >= 4 or (tight_closes_10d <= 2 and _sf(adr_10d) >= 5.0):
        orderliness_label = "CHOPPY / WIDE"
    else:
        orderliness_label = "NORMAL"

    # Streak above / below 21-SMA
    above_streak = 0
    for vc, vma in zip(close.iloc[::-1], sma_21.iloc[::-1]):
        if pd.notna(vma) and pd.notna(vc) and float(vc) >= float(vma):
            above_streak += 1
        else:
            break

    below_streak = 0
    for vc, vma in zip(close.iloc[::-1], sma_21.iloc[::-1]):
        if pd.notna(vma) and pd.notna(vc) and float(vc) < float(vma):
            below_streak += 1
        else:
            break

    double_close_below = (last_close < last_sma) and (prev_close < prev_sma)
    single_close_below = (last_close < last_sma) and not double_close_below
    was_trending = int((close.iloc[-20:-2] > sma_21.iloc[-20:-2]).sum()) >= 10

    vol_blowout = False
    if _sf(adr_50d) > 0 and (_sf(adr_10d) / _sf(adr_50d)) >= 1.50 and _sf(adr_10d) >= 5.0:
        vol_blowout = True

    if double_close_below and was_trending:
        res = {
            "character_change_detected": True,
            "status": "SELL_RULE_TRIGGERED",
            "warning_level": "HIGH",
            "signal": "🚨 Character Change: 2nd consecutive close below 21-day SMA. Trim full size or exit into strength.",
            "consecutive_closes_below_21": max(2, int(below_streak)),
        }
    elif vol_blowout:
        res = {
            "character_change_detected": True,
            "status": "VOLATILITY_EXPANSION",
            "warning_level": "MEDIUM",
            "signal": "⚠️ Volatility Climax: 10D ADR expanded >50% above 50D baseline. Stock turning wide and loose.",
            "consecutive_closes_below_21": int(below_streak),
        }
    elif single_close_below and was_trending:
        res = {
            "character_change_detected": False,
            "status": "TESTING_SUPPORT",
            "warning_level": "MEDIUM",
            "signal": "1st day below 21-day SMA. Watch for reclaim or risk 2-day sell rule trigger.",
            "consecutive_closes_below_21": 1,
        }
    elif last_close < last_sma:
        res = {
            "character_change_detected": True,
            "status": "BELOW_21SMA_DOWNTREND",
            "warning_level": "HIGH",
            "signal": f"⚠️ Below 21-day SMA for {below_streak} bars — Overhead resistance; wait for volume reclaim.",
            "consecutive_closes_below_21": int(below_streak),
        }
    else:
        res = {
            "character_change_detected": False,
            "status": "NORMAL_GLIDE",
            "warning_level": "LOW",
            "signal": f"Action orderly ({above_streak}d above 21-SMA). Holding key trend support.",
            "consecutive_closes_below_21": 0,
        }

    res.update({
        "consecutive_closes_above_21": int(above_streak),
        "sma_21_price": _r(last_sma, 2),
        "dist_to_21sma_pct": dist_21_pct,
        "tight_closes_10d": tight_closes_10d,
        "wide_bars_10d": wide_bars_10d,
        "orderliness_label": orderliness_label,
    })
    return res


def get_stock_personality_profile(ticker, df=None):
    """
    Main entry point for generating the complete Ross Haber Stock Personality profile.
    """
    try:
        if df is None or len(df) < 25:
            try:
                from backend.deep_charting_engine import fetch_ohlcv_resilient
                df, _ = fetch_ohlcv_resilient(ticker, "1D", "1Y")
            except Exception:
                t = yf.Ticker(ticker)
                df = t.history(period="1y")

        if df is None or df.empty or len(df) < 15:
            return {"error": f"Insufficient price data for {ticker}"}

        adr_metrics = calculate_adr_metrics(df)
        personality = classify_personality(adr_metrics["adr_10d"], adr_metrics["adr_20d"])
        guardian = detect_guardian_ma(df)
        character = detect_character_change(df, adr_metrics["adr_10d"], adr_metrics["adr_50d"])
        current_price = _r(df["Close"].iloc[-1], 2)

        return {
            "ticker": str(ticker).upper(),
            "current_price": current_price,
            "adr_metrics": adr_metrics,
            "effective_adr": adr_metrics["effective_adr"],
            "adr_expansion_ratio": adr_metrics["expansion_ratio"],
            "personality_tier": personality["tier"],
            "tier_label": personality["tier_label"],
            "tier_color": personality["tier_color"],
            "badge_color": personality["badge_color"],
            "sizing_recommendation": personality["sizing_recommendation"],
            "max_allocation_pct": personality["max_allocation_pct"],
            "playbook": personality["playbook"],
            "guardian_ma": guardian["guardian_ma"],
            "guardian_respect_score": guardian["respect_score"],
            "guardian_ma_price": guardian["guardian_ma_price"],
            "dist_to_guardian_pct": guardian["dist_to_guardian_pct"],
            "ma_matrix": guardian["ma_matrix"],
            "ma_tests": guardian["ma_tests"],
            "ma_prices": guardian["ma_prices"],
            "ma_dist_pct": guardian["ma_dist_pct"],
            "orderliness_metrics": {
                "tight_closes_10d": character["tight_closes_10d"],
                "wide_bars_10d": character["wide_bars_10d"],
                "orderliness_label": character["orderliness_label"],
            },
            "character_change": character,
        }
    except Exception as e:
        return {"error": str(e)}


if __name__ == "__main__":
    import sys
    import pprint
    test_symbol = sys.argv[1] if len(sys.argv) > 1 else "NVDA"
    pprint.pprint(get_stock_personality_profile(test_symbol))
