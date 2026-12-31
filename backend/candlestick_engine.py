"""
Institutional Candlestick Pattern Engine (90-Pattern Huntraders Taxonomy)
=========================================================================
Full 88 Huntraders pattern catalog + Bullish Tweezer Bottom & Bearish Tweezer Top (90 total),
vectorized TA-Lib + custom OHLC geometry detectors, institutional confluence scoring
(SMA 20/50/200, 63D Volume Profile VAH/POC/VAL, RVOL, CLV), empirical 350-stock 2Y walk-forward
calibration, actionable entry/stop/2R levels, and single-stock historical marker inspection.
"""

import os
import json
import math
import time
import datetime
import numpy as np
import pandas as pd
import talib

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
LAKEHOUSE_PATH = os.path.join(DATA_DIR, "daily_ohlcv.parquet")
CALIBRATION_PATH = os.path.join(DATA_DIR, "candlestick_calibration.json")
SCREENER_CACHE_PATH = os.path.join(DATA_DIR, "candlestick_screener_cache.json")
CACHE_TTL_SECONDS = 4 * 3600


def _clean_float(val, default=0.0):
    try:
        f = float(val)
        if math.isnan(f) or math.isinf(f):
            return default
        return f
    except Exception:
        return default


def _sanitize_for_json(obj):
    if isinstance(obj, dict):
        return {k: _sanitize_for_json(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sanitize_for_json(v) for v in obj]
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating, float)):
        f = float(obj)
        if math.isnan(f) or math.isinf(f):
            return 0.0
        return f
    if isinstance(obj, np.bool_):
        return bool(obj)
    return obj


def _c(o, h, l, c):
    return {"o": o, "h": h, "l": l, "c": c}


# ---------------------------------------------------------------------------
# 90-PATTERN CATALOG (Huntraders 6-Axis Taxonomy + SVG Schematics)
# ---------------------------------------------------------------------------
def _build_catalog():
    """Returns list of 90 standardized candlestick pattern definitions."""
    items = [
        # ==================== BEARISH (33 primary + 3 bearish-biased neutral marubozu/long) ====================
        {
            "id": "bearish_abandoned_baby",
            "name": "Bearish Abandoned Baby",
            "type": "bearish", "role": "reversal", "reliability": "high", "bar_quantity": 3,
            "previous_trend": "bullish", "expected_trend": "bearish",
            "detector": ("talib", "CDLABANDONEDBABY", -1),
            "summary": "Tall bullish bar, island-gapped Doji star above highs, followed by a gap-down bearish candle.",
            "schematic": [_c(18, 60, 14, 56), _c(76, 86, 68, 76), _c(58, 62, 16, 20)],
        },
        {
            "id": "bearish_4_gap",
            "name": "Bearish 4 Gap",
            "type": "bearish", "role": "reversal", "reliability": "high", "bar_quantity": 4,
            "previous_trend": "bullish", "expected_trend": "bearish",
            "detector": ("custom", "bearish_4_gap"),
            "summary": "Exhaustion rally printing three consecutive upward gaps before buyers stall and reverse lower.",
            "schematic": [_c(14, 30, 12, 28), _c(36, 52, 34, 50), _c(58, 74, 56, 72), _c(82, 88, 60, 64)],
        },
        {
            "id": "bearish_advance_block",
            "name": "Bearish Advance Block",
            "type": "bearish", "role": "reversal", "reliability": "medium", "bar_quantity": 3,
            "previous_trend": "bullish", "expected_trend": "bearish",
            "detector": ("talib", "CDLADVANCEBLOCK", -1),
            "summary": "Three consecutive white candles with shrinking real bodies and growing upper wicks signaling fading demand.",
            "schematic": [_c(16, 50, 14, 46), _c(40, 74, 38, 66), _c(62, 92, 60, 76)],
        },
        {
            "id": "bearish_belt_hold",
            "name": "Bearish Belt Hold",
            "type": "bearish", "role": "reversal", "reliability": "low", "bar_quantity": 1,
            "previous_trend": "bullish", "expected_trend": "bearish",
            "detector": ("talib", "CDLBELTHOLD", -1),
            "summary": "Opens at or near the session high after an advance and sells off steadily to close near lows.",
            "schematic": [_c(84, 86, 16, 22)],
        },
        {
            "id": "bearish_breakaway",
            "name": "Bearish Breakaway",
            "type": "bearish", "role": "reversal", "reliability": "low", "bar_quantity": 5,
            "previous_trend": "bullish", "expected_trend": "bearish",
            "detector": ("talib", "CDLBREAKAWAY", -1),
            "summary": "Tall bullish candle, gap-up drift of three small bars, and a sharp fifth bearish bar closing into the gap.",
            "schematic": [_c(14, 48, 12, 44), _c(54, 68, 52, 64), _c(62, 76, 60, 72), _c(70, 86, 68, 82), _c(78, 82, 38, 42)],
        },
        {
            "id": "bearish_dark_cloud_cover",
            "name": "Bearish Dark Cloud Cover",
            "type": "bearish", "role": "reversal", "reliability": "high", "bar_quantity": 2,
            "previous_trend": "bullish", "expected_trend": "bearish",
            "detector": ("talib", "CDLDARKCLOUDCOVER", -1),
            "summary": "Opens above prior green bar's high and drives back down below the midpoint of its real body.",
            "schematic": [_c(20, 76, 16, 72), _c(82, 88, 32, 36)],
        },
        {
            "id": "bearish_deliberation",
            "name": "Bearish Deliberation",
            "type": "bearish", "role": "reversal", "reliability": "medium", "bar_quantity": 3,
            "previous_trend": "bullish", "expected_trend": "bearish",
            "detector": ("talib", "CDLSTALLEDPATTERN", -1),
            "summary": "Two strong white candles followed by a third small spinning top/star that stalls near highs.",
            "schematic": [_c(16, 48, 14, 44), _c(42, 78, 40, 74), _c(78, 88, 72, 82)],
        },
        {
            "id": "bearish_doji_star",
            "name": "Bearish Doji Star",
            "type": "bearish", "role": "reversal", "reliability": "high", "bar_quantity": 2,
            "previous_trend": "bullish", "expected_trend": "bearish",
            "detector": ("talib", "CDLDOJISTAR", -1),
            "summary": "Long white candle followed by an upside-gapped Doji indicating abrupt buyer indecision at highs.",
            "schematic": [_c(18, 70, 14, 66), _c(78, 88, 68, 78)],
        },
        {
            "id": "bearish_downside_gap_three_methods",
            "name": "Bearish Downside Gap Three Methods",
            "type": "bearish", "role": "continuation", "reliability": "low", "bar_quantity": 3,
            "previous_trend": "bearish", "expected_trend": "bearish",
            "detector": ("talib", "CDLXSIDEGAP3METHODS", -1),
            "summary": "Two gapped-down red candles followed by a white counter-bar filling the gap before trend resumes lower.",
            "schematic": [_c(86, 88, 56, 60), _c(48, 52, 20, 24), _c(26, 62, 22, 58)],
        },
        {
            "id": "bearish_downside_tasuki_gap",
            "name": "Bearish Downside Tasuki Gap",
            "type": "bearish", "role": "continuation", "reliability": "low", "bar_quantity": 3,
            "previous_trend": "bearish", "expected_trend": "bearish",
            "detector": ("talib", "CDLTASUKIGAP", -1),
            "summary": "Downside gap between two red candles followed by a white bounce that fails to close the gap.",
            "schematic": [_c(86, 88, 58, 62), _c(48, 52, 18, 22), _c(26, 44, 24, 40)],
        },
        {
            "id": "bearish_dragonfly_doji",
            "name": "Bearish Dragonfly Doji",
            "type": "bearish", "role": "reversal", "reliability": "medium", "bar_quantity": 1,
            "previous_trend": "bullish", "expected_trend": "bearish",
            "detector": ("talib_ctx", "CDLDRAGONFLYDOJI", 1, "bullish"),
            "summary": "Long lower shadow Doji at the top of an advance showing intraday selling pressure emerged.",
            "schematic": [_c(80, 84, 20, 80)],
        },
        {
            "id": "bearish_engulfing",
            "name": "Bearish Engulfing",
            "type": "bearish", "role": "reversal", "reliability": "high", "bar_quantity": 2,
            "previous_trend": "bullish", "expected_trend": "bearish",
            "detector": ("talib", "CDLENGULFING", -1),
            "summary": "Large red real body completely engulfs the prior green candle's real body after an upswing.",
            "schematic": [_c(34, 66, 30, 62), _c(74, 80, 18, 22)],
        },
        {
            "id": "bearish_evening_doji_star",
            "name": "Bearish Evening Doji Star",
            "type": "bearish", "role": "reversal", "reliability": "high", "bar_quantity": 3,
            "previous_trend": "bullish", "expected_trend": "bearish",
            "detector": ("talib", "CDLEVENINGDOJISTAR", -1),
            "summary": "Tall green candle, elevated Doji star showing stalemate, and decisive red third candle breaking into bar 1.",
            "schematic": [_c(18, 66, 14, 62), _c(74, 86, 66, 74), _c(64, 68, 20, 26)],
        },
        {
            "id": "bearish_evening_star",
            "name": "Bearish Evening Star",
            "type": "bearish", "role": "reversal", "reliability": "high", "bar_quantity": 3,
            "previous_trend": "bullish", "expected_trend": "bearish",
            "detector": ("talib", "CDLEVENINGSTAR", -1),
            "summary": "Classic 3-bar top reversal: strong rally bar, small star body at peak, and sharp red breakdown bar.",
            "schematic": [_c(18, 66, 14, 62), _c(70, 84, 64, 76), _c(62, 66, 20, 24)],
        },
        {
            "id": "bearish_falling_three_methods",
            "name": "Bearish Falling Three Methods",
            "type": "bearish", "role": "continuation", "reliability": "low", "bar_quantity": 5,
            "previous_trend": "bearish", "expected_trend": "bearish",
            "detector": ("talib", "CDLRISEFALL3METHODS", -1),
            "summary": "Long red impulse, three weak small green bounces trapped inside its range, then fresh red breakdown.",
            "schematic": [_c(86, 88, 30, 34), _c(38, 52, 36, 48), _c(46, 60, 44, 56), _c(54, 68, 52, 64), _c(62, 66, 14, 18)],
        },
        {
            "id": "bearish_gravestone_doji",
            "name": "Bearish Gravestone Doji",
            "type": "bearish", "role": "reversal", "reliability": "high", "bar_quantity": 2,
            "previous_trend": "bullish", "expected_trend": "bearish",
            "detector": ("talib_ctx", "CDLGRAVESTONEDOJI", 1, "bullish"),
            "summary": "Spike higher is completely rejected back to the open/low, leaving a towering upper supply wick.",
            "schematic": [_c(24, 58, 20, 56), _c(60, 92, 58, 60)],
        },
        {
            "id": "bearish_hanging_man",
            "name": "Bearish Hanging Man",
            "type": "bearish", "role": "reversal", "reliability": "low", "bar_quantity": 1,
            "previous_trend": "bullish", "expected_trend": "bearish",
            "detector": ("talib", "CDLHANGINGMAN", -1),
            "summary": "Small top body with a long lower wick after a rally, warning of hidden intraday liquidation.",
            "schematic": [_c(78, 84, 20, 70)],
        },
        {
            "id": "bearish_harami_cross",
            "name": "Bearish Harami Cross",
            "type": "bearish", "role": "reversal", "reliability": "medium", "bar_quantity": 2,
            "previous_trend": "bullish", "expected_trend": "bearish",
            "detector": ("talib", "CDLHARAMICROSS", -1),
            "summary": "Inside Doji contained entirely within a tall green candle's body signaling sudden buying exhaustion.",
            "schematic": [_c(16, 84, 12, 80), _c(48, 62, 34, 48)],
        },
        {
            "id": "bearish_harami",
            "name": "Bearish Harami",
            "type": "bearish", "role": "reversal", "reliability": "low", "bar_quantity": 2,
            "previous_trend": "bullish", "expected_trend": "bearish",
            "detector": ("talib", "CDLHARAMI", -1),
            "summary": "Small red inside candle cradled inside a large prior green real body, hinting upside momentum stalled.",
            "schematic": [_c(16, 84, 12, 80), _c(56, 62, 36, 40)],
        },
        {
            "id": "bearish_kicking",
            "name": "Bearish Kicking",
            "type": "bearish", "role": "reversal", "reliability": "high", "bar_quantity": 2,
            "previous_trend": "neutral", "expected_trend": "bearish",
            "detector": ("talib", "CDLKICKING", -1),
            "summary": "White Marubozu immediately negated by a gap-down Black Marubozu — violent shift in control.",
            "schematic": [_c(52, 86, 52, 86), _c(46, 46, 14, 14)],
        },
        {
            "id": "bearish_long_black",
            "name": "Bearish Long Black",
            "type": "neutral", "role": "neutral", "reliability": "low", "bar_quantity": 1,
            "previous_trend": "neutral", "expected_trend": "bearish",
            "detector": ("talib", "CDLLONGLINE", -1),
            "summary": "Expanded bearish real body spanning open-to-close with sustained selling pressure.",
            "schematic": [_c(82, 88, 12, 18)],
        },
        {
            "id": "bearish_long_legged_doji",
            "name": "Bearish Long Legged Doji",
            "type": "bearish", "role": "reversal", "reliability": "medium", "bar_quantity": 1,
            "previous_trend": "neutral", "expected_trend": "bearish",
            "detector": ("talib_ctx", "CDLLONGLEGGEDDOJI", 1, "bullish"),
            "summary": "Wide volatile high-to-low range closing flat at midpoint after an advance, marking distribution tug-of-war.",
            "schematic": [_c(52, 90, 14, 52)],
        },
        {
            "id": "bearish_marubozu_closing",
            "name": "Bearish Marubozu Closing",
            "type": "neutral", "role": "neutral", "reliability": "low", "bar_quantity": 1,
            "previous_trend": "neutral", "expected_trend": "bearish",
            "detector": ("talib", "CDLCLOSINGMARUBOZU", -1),
            "summary": "Red candle with a small upper shadow that closes right at its session low with zero lower wick.",
            "schematic": [_c(76, 88, 16, 16)],
        },
        {
            "id": "bearish_marubozu_opening",
            "name": "Bearish Marubozu Opening",
            "type": "neutral", "role": "neutral", "reliability": "low", "bar_quantity": 1,
            "previous_trend": "neutral", "expected_trend": "bearish",
            "detector": ("custom", "opening_marubozu_bear"),
            "summary": "Opens at its absolute session high with zero upper shadow and trends lower throughout the bar.",
            "schematic": [_c(84, 84, 14, 24)],
        },
        {
            "id": "bearish_marubozu_black",
            "name": "Bearish Marubozu Black",
            "type": "neutral", "role": "neutral", "reliability": "low", "bar_quantity": 1,
            "previous_trend": "neutral", "expected_trend": "bearish",
            "detector": ("talib", "CDLMARUBOZU", -1),
            "summary": "Pure red Marubozu with neither upper nor lower wicks — total seller dominance from open to close.",
            "schematic": [_c(86, 86, 14, 14)],
        },
        {
            "id": "bearish_meeting_lines",
            "name": "Bearish Meeting Lines",
            "type": "bearish", "role": "reversal", "reliability": "medium", "bar_quantity": 2,
            "previous_trend": "bullish", "expected_trend": "bearish",
            "detector": ("talib", "CDLCOUNTERATTACK", -1),
            "summary": "Gap-up red counterattack candle drops back to close at roughly the same price as prior green close.",
            "schematic": [_c(20, 60, 16, 56), _c(86, 90, 52, 56)],
        },
        {
            "id": "bearish_separating_lines",
            "name": "Bearish Separating Lines",
            "type": "bearish", "role": "continuation", "reliability": "low", "bar_quantity": 2,
            "previous_trend": "bearish", "expected_trend": "bearish",
            "detector": ("talib", "CDLSEPARATINGLINES", -1),
            "summary": "After a green bounce candle, price gaps back to the prior open and plunges in a red belt-hold continuation.",
            "schematic": [_c(48, 78, 44, 74), _c(48, 50, 14, 18)],
        },
        {
            "id": "bearish_shooting_star",
            "name": "Bearish Shooting Star",
            "type": "bearish", "role": "reversal", "reliability": "medium", "bar_quantity": 2,
            "previous_trend": "bullish", "expected_trend": "bearish",
            "detector": ("talib", "CDLSHOOTINGSTAR", -1),
            "summary": "Small lower body with an upper wick >= 2x body rejecting higher prices after a bullish swing.",
            "schematic": [_c(20, 56, 18, 52), _c(64, 92, 56, 60)],
        },
        {
            "id": "bearish_side_by_side_white_lines",
            "name": "Bearish Side By Side White Lines",
            "type": "bearish", "role": "continuation", "reliability": "low", "bar_quantity": 3,
            "previous_trend": "bearish", "expected_trend": "bearish",
            "detector": ("talib", "CDLGAPSIDESIDEWHITE", -1),
            "summary": "Downtrend gap-down followed by two matching white short-covering candles failing to fill the gap.",
            "schematic": [_c(86, 88, 56, 60), _c(22, 46, 20, 42), _c(24, 48, 22, 44)],
        },
        {
            "id": "bearish_three_black_crows",
            "name": "Bearish Three Black Crows",
            "type": "bearish", "role": "reversal", "reliability": "high", "bar_quantity": 3,
            "previous_trend": "bullish", "expected_trend": "bearish",
            "detector": ("talib", "CDL3BLACKCROWS", -1),
            "summary": "Three consecutive long red bars stepping lower, each opening inside prior body and closing near lows.",
            "schematic": [_c(86, 88, 58, 62), _c(68, 70, 36, 40), _c(46, 48, 14, 18)],
        },
        {
            "id": "bearish_three_inside_down",
            "name": "Bearish Three Inside Down",
            "type": "bearish", "role": "reversal", "reliability": "medium", "bar_quantity": 3,
            "previous_trend": "bullish", "expected_trend": "bearish",
            "detector": ("talib", "CDL3INSIDE", -1),
            "summary": "Confirmed Bearish Harami: inside red bar followed by a third red candle closing below bar 1's open.",
            "schematic": [_c(34, 84, 30, 80), _c(68, 72, 52, 56), _c(54, 58, 18, 22)],
        },
        {
            "id": "bearish_three_line_strike",
            "name": "Bearish Three Line Strike",
            "type": "bearish", "role": "continuation", "reliability": "low", "bar_quantity": 4,
            "previous_trend": "bearish", "expected_trend": "bearish",
            "detector": ("talib", "CDL3LINESTRIKE", -1),
            "summary": "Three declining red bars followed by a sharp green bar engulfing all three before bears reload.",
            "schematic": [_c(82, 84, 62, 66), _c(64, 66, 44, 48), _c(46, 48, 24, 28), _c(22, 86, 20, 84)],
        },
        {
            "id": "bearish_three_outside_down",
            "name": "Bearish Three Outside Down",
            "type": "bearish", "role": "reversal", "reliability": "high", "bar_quantity": 3,
            "previous_trend": "bullish", "expected_trend": "bearish",
            "detector": ("talib", "CDL3OUTSIDE", -1),
            "summary": "Confirmed Bearish Engulfing: engulfing red bar followed by a second red follow-through lower close.",
            "schematic": [_c(46, 74, 42, 70), _c(78, 84, 36, 40), _c(38, 42, 16, 20)],
        },
        {
            "id": "bearish_thrusting",
            "name": "Bearish Thrusting",
            "type": "bearish", "role": "continuation", "reliability": "low", "bar_quantity": 2,
            "previous_trend": "bearish", "expected_trend": "bearish",
            "detector": ("talib", "CDLTHRUSTING", -1),
            "summary": "After a red impulse, a gap-down green rally fails to reclaim the midpoint of the red body.",
            "schematic": [_c(84, 88, 24, 28), _c(16, 48, 14, 44)],
        },
        {
            "id": "bearish_tri_star",
            "name": "Bearish Tri Star",
            "type": "bearish", "role": "reversal", "reliability": "medium", "bar_quantity": 3,
            "previous_trend": "bullish", "expected_trend": "bearish",
            "detector": ("talib", "CDLTRISTAR", -1),
            "summary": "Three consecutive Dojis at an uptrend apex, middle star gapping highest — rare exhaustion pivot.",
            "schematic": [_c(56, 66, 48, 56), _c(74, 86, 64, 74), _c(60, 68, 50, 60)],
        },
        {
            "id": "bearish_two_crows",
            "name": "Bearish Two Crows",
            "type": "bearish", "role": "reversal", "reliability": "medium", "bar_quantity": 3,
            "previous_trend": "bullish", "expected_trend": "bearish",
            "detector": ("talib", "CDL2CROWS", -1),
            "summary": "Tall green bar, upside gap red crow, then a second red crow opening inside #2 and closing deep in #1.",
            "schematic": [_c(16, 66, 14, 62), _c(76, 82, 64, 68), _c(72, 76, 30, 34)],
        },
        {
            "id": "bearish_upside_gap_two_crows",
            "name": "Bearish Upside Gap Two Crows",
            "type": "bearish", "role": "reversal", "reliability": "high", "bar_quantity": 3,
            "previous_trend": "bullish", "expected_trend": "bearish",
            "detector": ("talib", "CDLUPSIDEGAP2CROWS", -1),
            "summary": "Tall green candle followed by two gapped-up red bars where the second engulfs the first crow.",
            "schematic": [_c(16, 56, 14, 52), _c(74, 80, 62, 66), _c(78, 84, 56, 58)],
        },
        {
            "id": "bearish_tweezer_top",
            "name": "Bearish Tweezer Top",
            "type": "bearish", "role": "reversal", "reliability": "medium", "bar_quantity": 2,
            "previous_trend": "bullish", "expected_trend": "bearish",
            "detector": ("custom", "tweezer_top"),
            "summary": "Two bars hitting virtually the exact same ceiling high: green push rejected immediately by red follow-through.",
            "schematic": [_c(34, 82, 30, 74), _c(74, 82, 26, 32)],
        },

        # ==================== BULLISH (36 Huntraders + 4 bullish-biased neutral + Tweezer Bottom) ====================
        {
            "id": "bullish_4_gap",
            "name": "Bullish 4 Gap",
            "type": "bullish", "role": "reversal", "reliability": "high", "bar_quantity": 4,
            "previous_trend": "bearish", "expected_trend": "bullish",
            "detector": ("custom", "bullish_4_gap"),
            "summary": "Capitulation selloff printing three consecutive downside gaps followed by a bullish snapback bar.",
            "schematic": [_c(86, 88, 70, 72), _c(64, 66, 48, 50), _c(42, 44, 26, 28), _c(16, 38, 14, 34)],
        },
        {
            "id": "bullish_abandoned_baby",
            "name": "Bullish Abandoned Baby",
            "type": "bullish", "role": "reversal", "reliability": "high", "bar_quantity": 3,
            "previous_trend": "bearish", "expected_trend": "bullish",
            "detector": ("talib", "CDLABANDONEDBABY", 1),
            "summary": "Sharp red candle, island-gapped Doji bottom below shadows, followed by a gap-up white reversal bar.",
            "schematic": [_c(82, 86, 40, 44), _c(22, 30, 14, 22), _c(42, 84, 38, 80)],
        },
        {
            "id": "bullish_belt_hold",
            "name": "Bullish Belt Hold",
            "type": "bullish", "role": "reversal", "reliability": "low", "bar_quantity": 1,
            "previous_trend": "bearish", "expected_trend": "bullish",
            "detector": ("talib", "CDLBELTHOLD", 1),
            "summary": "Opens on its session low after a decline and rallies strongly to close near the top of the range.",
            "schematic": [_c(16, 84, 14, 78)],
        },
        {
            "id": "bullish_breakaway",
            "name": "Bullish Breakaway",
            "type": "bullish", "role": "reversal", "reliability": "low", "bar_quantity": 5,
            "previous_trend": "bearish", "expected_trend": "bullish",
            "detector": ("talib", "CDLBREAKAWAY", 1),
            "summary": "Long red bar, three gapped-down fading red bars, then a fifth tall green candle closing into bar 1's gap.",
            "schematic": [_c(86, 88, 52, 56), _c(46, 48, 32, 36), _c(38, 40, 24, 28), _c(30, 32, 14, 18), _c(22, 62, 18, 58)],
        },
        {
            "id": "bullish_concealing_baby_swallow",
            "name": "Bullish Concealing Baby Swallow",
            "type": "bullish", "role": "reversal", "reliability": "medium", "bar_quantity": 4,
            "previous_trend": "bearish", "expected_trend": "bullish",
            "detector": ("talib", "CDLCONCEALBABYSWALL", 1),
            "summary": "Four-bar capitulation sequence where seller exhaustion traps shorts after a failed upside gap-down flush.",
            "schematic": [_c(86, 86, 56, 56), _c(64, 64, 36, 36), _c(34, 52, 26, 28), _c(48, 50, 16, 18)],
        },
        {
            "id": "bullish_doji_star",
            "name": "Bullish Doji Star",
            "type": "bullish", "role": "reversal", "reliability": "high", "bar_quantity": 2,
            "previous_trend": "bearish", "expected_trend": "bullish",
            "detector": ("talib", "CDLDOJISTAR", 1),
            "summary": "Long red candle followed by a downside-gapped Doji signaling seller momentum suddenly froze.",
            "schematic": [_c(82, 86, 30, 34), _c(20, 30, 12, 20)],
        },
        {
            "id": "bullish_dragonfly_doji",
            "name": "Bullish Dragonfly Doji",
            "type": "bullish", "role": "reversal", "reliability": "high", "bar_quantity": 1,
            "previous_trend": "bearish", "expected_trend": "bullish",
            "detector": ("talib_ctx", "CDLDRAGONFLYDOJI", 1, "bearish"),
            "summary": "Deep intraday flush is completely absorbed, snapping price back to open/high with a long demand tail.",
            "schematic": [_c(78, 82, 14, 78)],
        },
        {
            "id": "bullish_engulfing",
            "name": "Bullish Engulfing",
            "type": "bullish", "role": "reversal", "reliability": "high", "bar_quantity": 2,
            "previous_trend": "bearish", "expected_trend": "bullish",
            "detector": ("talib", "CDLENGULFING", 1),
            "summary": "Powerful green real body completely engulfs the prior red candle's body at swing support.",
            "schematic": [_c(64, 68, 34, 38), _c(26, 84, 20, 80)],
        },
        {
            "id": "bullish_gravestone_doji",
            "name": "Bullish Gravestone Doji",
            "type": "bullish", "role": "reversal", "reliability": "medium", "bar_quantity": 2,
            "previous_trend": "bearish", "expected_trend": "bullish",
            "detector": ("talib_ctx", "CDLGRAVESTONEDOJI", 1, "bearish"),
            "summary": "After a downtrend bar, buyers probe higher leaving an upper shadow probe before testing supply.",
            "schematic": [_c(74, 78, 38, 42), _c(24, 62, 22, 24)],
        },
        {
            "id": "bullish_hammer",
            "name": "Bullish Hammer",
            "type": "bullish", "role": "reversal", "reliability": "medium", "bar_quantity": 1,
            "previous_trend": "bearish", "expected_trend": "bullish",
            "detector": ("talib", "CDLHAMMER", 1),
            "summary": "Small upper body with a lower tail >= 2x the body showing decisive institutional dip-buying.",
            "schematic": [_c(72, 84, 16, 80)],
        },
        {
            "id": "bullish_harami_cross",
            "name": "Bullish Harami Cross",
            "type": "bullish", "role": "reversal", "reliability": "medium", "bar_quantity": 2,
            "previous_trend": "bearish", "expected_trend": "bullish",
            "detector": ("talib", "CDLHARAMICROSS", 1),
            "summary": "Inside Doji tucked within a tall red bar's real body marking tight supply dry-up.",
            "schematic": [_c(84, 88, 14, 18), _c(50, 64, 36, 50)],
        },
        {
            "id": "bullish_harami",
            "name": "Bullish Harami",
            "type": "bullish", "role": "reversal", "reliability": "low", "bar_quantity": 2,
            "previous_trend": "bearish", "expected_trend": "bullish",
            "detector": ("talib", "CDLHARAMI", 1),
            "summary": "Small green inside bar contained inside a wide red candle's body, halting downward expansion.",
            "schematic": [_c(84, 88, 14, 18), _c(40, 62, 36, 56)],
        },
        {
            "id": "bullish_homing_pigeon",
            "name": "Bullish Homing Pigeon",
            "type": "bullish", "role": "reversal", "reliability": "medium", "bar_quantity": 2,
            "previous_trend": "bearish", "expected_trend": "bullish",
            "detector": ("talib", "CDLHOMINGPIGEON", 1),
            "summary": "Two red candles where the second is a small inside body — selling pressure dramatically contracts.",
            "schematic": [_c(86, 88, 14, 18), _c(64, 68, 34, 40)],
        },
        {
            "id": "bullish_inverted_hammer",
            "name": "Bullish Inverted Hammer",
            "type": "bullish", "role": "reversal", "reliability": "low", "bar_quantity": 2,
            "previous_trend": "bearish", "expected_trend": "bullish",
            "detector": ("talib", "CDLINVERTEDHAMMER", 1),
            "summary": "Down-bar followed by a bottom small body with a tall upper probe — buyers testing overhead supply.",
            "schematic": [_c(80, 82, 42, 46), _c(24, 62, 20, 32)],
        },
        {
            "id": "bullish_kicking",
            "name": "Bullish Kicking Pattern",
            "type": "bullish", "role": "reversal", "reliability": "high", "bar_quantity": 2,
            "previous_trend": "neutral", "expected_trend": "bullish",
            "detector": ("talib", "CDLKICKING", 1),
            "summary": "Black Marubozu violently reversed by a gap-up White Marubozu — immediate institutional demand flip.",
            "schematic": [_c(48, 48, 14, 14), _c(54, 86, 54, 86)],
        },
        {
            "id": "bullish_ladder_bottom",
            "name": "Bullish Ladder Bottom",
            "type": "bullish", "role": "reversal", "reliability": "medium", "bar_quantity": 5,
            "previous_trend": "bearish", "expected_trend": "bullish",
            "detector": ("talib", "CDLLADDERBOTTOM", 1),
            "summary": "Three stepping red candles, an inverted-hammer pause, and a gap-up white breakout above bar 4 high.",
            "schematic": [_c(86, 88, 66, 70), _c(70, 72, 48, 52), _c(52, 54, 30, 34), _c(32, 48, 18, 22), _c(38, 76, 36, 72)],
        },
        {
            "id": "bullish_long_legged_doji",
            "name": "Bullish Long Legged Doji",
            "type": "bullish", "role": "reversal", "reliability": "medium", "bar_quantity": 1,
            "previous_trend": "bearish", "expected_trend": "bullish",
            "detector": ("talib_ctx", "CDLLONGLEGGEDDOJI", 1, "bearish"),
            "summary": "High-volatility long-shadowed Doji at a downtrend low showing buyers neutralizing heavy supply.",
            "schematic": [_c(48, 86, 12, 48)],
        },
        {
            "id": "bullish_long_white",
            "name": "Bullish Long White",
            "type": "neutral", "role": "neutral", "reliability": "low", "bar_quantity": 1,
            "previous_trend": "neutral", "expected_trend": "bullish",
            "detector": ("talib", "CDLLONGLINE", 1),
            "summary": "Expanded bullish real body signaling strong net buying across the session.",
            "schematic": [_c(18, 88, 12, 82)],
        },
        {
            "id": "bullish_marubozu_closing",
            "name": "Bullish Marubozu Closing",
            "type": "neutral", "role": "neutral", "reliability": "low", "bar_quantity": 1,
            "previous_trend": "neutral", "expected_trend": "bullish",
            "detector": ("talib", "CDLCLOSINGMARUBOZU", 1),
            "summary": "Green candle with a brief lower dip that closes right at its session high with zero upper wick.",
            "schematic": [_c(24, 86, 14, 86)],
        },
        {
            "id": "bullish_marubozu_opening",
            "name": "Bullish Marubozu Opening",
            "type": "neutral", "role": "neutral", "reliability": "low", "bar_quantity": 1,
            "previous_trend": "neutral", "expected_trend": "bullish",
            "detector": ("custom", "opening_marubozu_bull"),
            "summary": "Opens at its absolute low with no lower wick and drives persistently upward.",
            "schematic": [_c(16, 86, 16, 76)],
        },
        {
            "id": "bullish_marubozu_white",
            "name": "Bullish Marubozu White",
            "type": "neutral", "role": "neutral", "reliability": "low", "bar_quantity": 1,
            "previous_trend": "neutral", "expected_trend": "bullish",
            "detector": ("talib", "CDLMARUBOZU", 1),
            "summary": "Pure white Marubozu with no upper or lower shadows — complete buyer control from open to close.",
            "schematic": [_c(14, 86, 14, 86)],
        },
        {
            "id": "bullish_mat_hold",
            "name": "Bullish Mat Hold",
            "type": "bullish", "role": "continuation", "reliability": "low", "bar_quantity": 5,
            "previous_trend": "bullish", "expected_trend": "bullish",
            "detector": ("talib", "CDLMATHOLD", 1),
            "summary": "Strong green breakout, gap-up small pullback of three quiet bars holding above bar 1 low, then continuation thrust.",
            "schematic": [_c(14, 58, 12, 54), _c(62, 66, 52, 54), _c(54, 58, 44, 46), _c(46, 50, 36, 38), _c(44, 88, 42, 84)],
        },
        {
            "id": "bullish_matching_low",
            "name": "Bullish Matching Low",
            "type": "bullish", "role": "reversal", "reliability": "medium", "bar_quantity": 2,
            "previous_trend": "bearish", "expected_trend": "bullish",
            "detector": ("talib", "CDLMATCHINGLOW", 1),
            "summary": "Two red candles closing at the exact same floor price — buyers quietly defend a hard institutional bid.",
            "schematic": [_c(82, 86, 22, 24), _c(54, 58, 22, 24)],
        },
        {
            "id": "bullish_meeting_lines",
            "name": "Bullish Meeting Lines",
            "type": "bullish", "role": "reversal", "reliability": "medium", "bar_quantity": 2,
            "previous_trend": "bearish", "expected_trend": "bullish",
            "detector": ("talib", "CDLCOUNTERATTACK", 1),
            "summary": "Gap-down green counterattack candle rallies all the way back to close even with the prior red close.",
            "schematic": [_c(82, 86, 42, 46), _c(14, 50, 12, 46)],
        },
        {
            "id": "bullish_morning_doji_star",
            "name": "Bullish Morning Doji Star",
            "type": "bullish", "role": "reversal", "reliability": "high", "bar_quantity": 3,
            "previous_trend": "bearish", "expected_trend": "bullish",
            "detector": ("talib", "CDLMORNINGDOJISTAR", 1),
            "summary": "Wide red bar, gapped-down Doji star marking capitulation balance, and strong green third candle above midpoint.",
            "schematic": [_c(82, 86, 34, 38), _c(24, 34, 14, 24), _c(36, 82, 32, 78)],
        },
        {
            "id": "bullish_morning_star",
            "name": "Bullish Morning Star",
            "type": "bullish", "role": "reversal", "reliability": "high", "bar_quantity": 3,
            "previous_trend": "bearish", "expected_trend": "bullish",
            "detector": ("talib", "CDLMORNINGSTAR", 1),
            "summary": "Premier 3-bar bottom reversal: red sell bar, small star at troughs, and impulsive green close well into bar 1.",
            "schematic": [_c(82, 86, 34, 38), _c(28, 34, 14, 22), _c(38, 82, 34, 78)],
        },
        {
            "id": "bullish_piercing_line",
            "name": "Bullish Piercing Line",
            "type": "bullish", "role": "reversal", "reliability": "high", "bar_quantity": 2,
            "previous_trend": "bearish", "expected_trend": "bullish",
            "detector": ("talib", "CDLPIERCING", 1),
            "summary": "Opens below the prior red low and drives upward to close strictly past the 50% midpoint of bar 1.",
            "schematic": [_c(82, 86, 26, 30), _c(18, 68, 12, 64)],
        },
        {
            "id": "bullish_rising_three_methods",
            "name": "Bullish Rising Three Methods",
            "type": "bullish", "role": "continuation", "reliability": "low", "bar_quantity": 5,
            "previous_trend": "bullish", "expected_trend": "bullish",
            "detector": ("talib", "CDLRISEFALL3METHODS", 1),
            "summary": "Long white thrust, three tiny controlled red pullbacks inside bar 1's range, and fresh white breakout.",
            "schematic": [_c(14, 70, 12, 66), _c(62, 64, 48, 52), _c(54, 56, 40, 44), _c(46, 48, 32, 36), _c(38, 88, 36, 84)],
        },
        {
            "id": "bullish_separating_lines",
            "name": "Bullish Separating Lines",
            "type": "bullish", "role": "continuation", "reliability": "medium", "bar_quantity": 2,
            "previous_trend": "bullish", "expected_trend": "bullish",
            "detector": ("talib", "CDLSEPARATINGLINES", 1),
            "summary": "Pullback red candle immediately countered by a green candle opening at prior open and surging higher.",
            "schematic": [_c(52, 56, 24, 28), _c(52, 86, 50, 82)],
        },
        {
            "id": "bullish_side_by_side_white_lines",
            "name": "Bullish Side By Side White Lines",
            "type": "bullish", "role": "continuation", "reliability": "low", "bar_quantity": 3,
            "previous_trend": "bullish", "expected_trend": "bullish",
            "detector": ("talib", "CDLGAPSIDESIDEWHITE", 1),
            "summary": "Upside gap followed by two similar-sized white candles holding the breakout shelf cleanly.",
            "schematic": [_c(14, 42, 12, 38), _c(56, 82, 54, 78), _c(58, 84, 56, 80)],
        },
        {
            "id": "bullish_stick_sandwich",
            "name": "Bullish Stick Sandwich",
            "type": "bullish", "role": "reversal", "reliability": "low", "bar_quantity": 3,
            "previous_trend": "bearish", "expected_trend": "bullish",
            "detector": ("talib", "CDLSTICKSANDWICH", 1),
            "summary": "Green bar sandwiched between two red bars whose closes pin the exact same support level.",
            "schematic": [_c(74, 78, 22, 24), _c(30, 82, 28, 78), _c(84, 88, 22, 24)],
        },
        {
            "id": "bullish_three_inside_up",
            "name": "Bullish Three Inside Up",
            "type": "bullish", "role": "reversal", "reliability": "medium", "bar_quantity": 3,
            "previous_trend": "bearish", "expected_trend": "bullish",
            "detector": ("talib", "CDL3INSIDE", 1),
            "summary": "Confirmed Bullish Harami: inside green bar followed by a third green candle closing above bar 1's open.",
            "schematic": [_c(70, 74, 18, 22), _c(34, 52, 30, 48), _c(50, 86, 46, 82)],
        },
        {
            "id": "bullish_three_line_strike",
            "name": "Bullish Three Line Strike",
            "type": "bullish", "role": "continuation", "reliability": "low", "bar_quantity": 4,
            "previous_trend": "bullish", "expected_trend": "bullish",
            "detector": ("talib", "CDL3LINESTRIKE", 1),
            "summary": "Three rising green bars swept lower by a sudden red bar engulfing all three before trend resumes up.",
            "schematic": [_c(18, 38, 16, 34), _c(36, 56, 34, 52), _c(54, 76, 52, 72), _c(78, 80, 14, 16)],
        },
        {
            "id": "bullish_three_outside_up",
            "name": "Bullish Three Outside Up",
            "type": "bullish", "role": "reversal", "reliability": "high", "bar_quantity": 3,
            "previous_trend": "bearish", "expected_trend": "bullish",
            "detector": ("talib", "CDL3OUTSIDE", 1),
            "summary": "Confirmed Bullish Engulfing: engulfing green bar followed by a second green close confirming breakout.",
            "schematic": [_c(54, 58, 26, 30), _c(22, 64, 16, 60), _c(62, 86, 58, 82)],
        },
        {
            "id": "bullish_three_stars_in_the_south",
            "name": "Bullish Three Stars in the South",
            "type": "bullish", "role": "reversal", "reliability": "medium", "bar_quantity": 3,
            "previous_trend": "bearish", "expected_trend": "bullish",
            "detector": ("talib", "CDL3STARSINSOUTH", 1),
            "summary": "Three successively smaller red candles holding higher lows as bearish impulse steadily exhausts.",
            "schematic": [_c(86, 88, 16, 40), _c(68, 70, 24, 38), _c(48, 48, 30, 32)],
        },
        {
            "id": "bullish_three_white_soldiers",
            "name": "Bullish Three White Soldiers",
            "type": "bullish", "role": "reversal", "reliability": "high", "bar_quantity": 3,
            "previous_trend": "bearish", "expected_trend": "bullish",
            "detector": ("talib", "CDL3WHITESOLDIERS", 1),
            "summary": "Three consecutive strong green bars stepping higher, each opening in prior body and closing near highs.",
            "schematic": [_c(16, 42, 14, 38), _c(32, 66, 30, 62), _c(54, 88, 52, 84)],
        },
        {
            "id": "bullish_tri_star",
            "name": "Bullish Tri Star",
            "type": "bullish", "role": "reversal", "reliability": "medium", "bar_quantity": 3,
            "previous_trend": "bearish", "expected_trend": "bullish",
            "detector": ("talib", "CDLTRISTAR", 1),
            "summary": "Three consecutive Dojis at a downtrend low with the middle Doji gapped below — rare cycle turn.",
            "schematic": [_c(46, 54, 36, 46), _c(26, 36, 14, 26), _c(42, 52, 34, 42)],
        },
        {
            "id": "bullish_unique_three_river_bottom",
            "name": "Bullish Unique Three River Bottom",
            "type": "bullish", "role": "reversal", "reliability": "medium", "bar_quantity": 3,
            "previous_trend": "bearish", "expected_trend": "bullish",
            "detector": ("talib", "CDLUNIQUE3RIVER", 1),
            "summary": "Tall red candle, hammer-shaped red undercut making a new low, then tiny green bar below bar 2 body.",
            "schematic": [_c(84, 86, 28, 32), _c(46, 50, 14, 40), _c(22, 36, 20, 32)],
        },
        {
            "id": "bullish_upside_gap_three_methods",
            "name": "Bullish Upside Gap Three Methods",
            "type": "bullish", "role": "continuation", "reliability": "low", "bar_quantity": 3,
            "previous_trend": "bullish", "expected_trend": "bullish",
            "detector": ("talib", "CDLXSIDEGAP3METHODS", 1),
            "summary": "Two gapped-up green bars followed by a red pullback filling the gap to reset weak hands.",
            "schematic": [_c(16, 46, 14, 42), _c(54, 84, 52, 80), _c(76, 78, 38, 42)],
        },
        {
            "id": "bullish_upside_tasuki_gap",
            "name": "Bullish Upside Tasuki Gap",
            "type": "bullish", "role": "continuation", "reliability": "low", "bar_quantity": 3,
            "previous_trend": "bullish", "expected_trend": "bullish",
            "detector": ("talib", "CDLTASUKIGAP", 1),
            "summary": "Upside gap between two green bars followed by a minor red dip that stays above the unfilled gap.",
            "schematic": [_c(14, 42, 12, 38), _c(52, 82, 50, 78), _c(74, 76, 54, 58)],
        },
        {
            "id": "bullish_tweezer_bottom",
            "name": "Bullish Tweezer Bottom",
            "type": "bullish", "role": "reversal", "reliability": "medium", "bar_quantity": 2,
            "previous_trend": "bearish", "expected_trend": "bullish",
            "detector": ("custom", "tweezer_bottom"),
            "summary": "Two sessions testing virtually the identical low price — red breakdown rejected by green twin-low rebound.",
            "schematic": [_c(68, 72, 18, 28), _c(28, 74, 18, 68)],
        },

        # ==================== NEUTRAL (11 Huntraders explicit Neutral patterns) ====================
        {
            "id": "neutral_black",
            "name": "Neutral Black",
            "type": "neutral", "role": "neutral", "reliability": "low", "bar_quantity": 1,
            "previous_trend": "neutral", "expected_trend": "bearish",
            "detector": ("custom", "neutral_black"),
            "summary": "Balanced red session candle with standard real body and moderate upper/lower shadows.",
            "schematic": [_c(66, 82, 18, 34)],
        },
        {
            "id": "neutral_white",
            "name": "Neutral White",
            "type": "neutral", "role": "neutral", "reliability": "low", "bar_quantity": 1,
            "previous_trend": "neutral", "expected_trend": "bullish",
            "detector": ("custom", "neutral_white"),
            "summary": "Balanced green session candle with standard real body and moderate upper/lower shadows.",
            "schematic": [_c(34, 82, 18, 66)],
        },
        {
            "id": "neutral_doji_four_price",
            "name": "Neutral Doji Four Price",
            "type": "neutral", "role": "neutral", "reliability": "low", "bar_quantity": 1,
            "previous_trend": "neutral", "expected_trend": "neutral",
            "detector": ("custom", "four_price_doji"),
            "summary": "Open, High, Low, and Close print virtually identically — extreme illiquidity or pinned equilibrium.",
            "schematic": [_c(50, 50, 50, 50)],
        },
        {
            "id": "neutral_doji",
            "name": "Neutral Doji",
            "type": "neutral", "role": "reversal", "reliability": "low", "bar_quantity": 1,
            "previous_trend": "neutral", "expected_trend": "neutral",
            "detector": ("talib", "CDLDOJI", 0),
            "summary": "Open and close align near the same level — equilibrium pause signaling potential inflection.",
            "schematic": [_c(50, 74, 26, 50)],
        },
        {
            "id": "neutral_doji_long_legged",
            "name": "Neutral Doji Long Legged",
            "type": "neutral", "role": "reversal", "reliability": "medium", "bar_quantity": 1,
            "previous_trend": "neutral", "expected_trend": "neutral",
            "detector": ("talib_ctx", "CDLLONGLEGGEDDOJI", 1, "neutral"),
            "summary": "Wide bidirectional swings closing back at midpoint in a sideways range — coiled balance bar.",
            "schematic": [_c(50, 90, 10, 50)],
        },
        {
            "id": "neutral_high_wave",
            "name": "Neutral High Wave",
            "type": "neutral", "role": "reversal", "reliability": "medium", "bar_quantity": 1,
            "previous_trend": "neutral", "expected_trend": "neutral",
            "detector": ("talib", "CDLHIGHWAVE", 0),
            "summary": "Tiny body flanked by tall upper and lower shadows — intense two-way confusion near a pivot.",
            "schematic": [_c(46, 92, 8, 54)],
        },
        {
            "id": "neutral_short_black",
            "name": "Neutral Short Black",
            "type": "neutral", "role": "neutral", "reliability": "low", "bar_quantity": 1,
            "previous_trend": "neutral", "expected_trend": "bearish",
            "detector": ("talib", "CDLSHORTLINE", -1),
            "summary": "Compressed red real body and tight range signaling low conviction / volatility contraction.",
            "schematic": [_c(58, 68, 32, 42)],
        },
        {
            "id": "neutral_short_white",
            "name": "Neutral Short White",
            "type": "neutral", "role": "neutral", "reliability": "low", "bar_quantity": 1,
            "previous_trend": "neutral", "expected_trend": "bullish",
            "detector": ("talib", "CDLSHORTLINE", 1),
            "summary": "Compressed green real body and tight range signaling quiet consolidation.",
            "schematic": [_c(42, 68, 32, 58)],
        },
        {
            "id": "neutral_spinning_top",
            "name": "Neutral Spinning Top",
            "type": "neutral", "role": "reversal", "reliability": "low", "bar_quantity": 1,
            "previous_trend": "neutral", "expected_trend": "neutral",
            "detector": ("talib", "CDLSPINNINGTOP", 0),
            "summary": "Small centered body with balanced upper and lower shadows — buyers and sellers at deadlock.",
            "schematic": [_c(44, 78, 22, 54)],
        },
        {
            "id": "neutral_umbrella",
            "name": "Neutral Umbrella",
            "type": "neutral", "role": "reversal", "reliability": "medium", "bar_quantity": 1,
            "previous_trend": "neutral", "expected_trend": "neutral",
            "detector": ("custom", "neutral_umbrella"),
            "summary": "Long lower shadow (>= 2x small upper body) emerging inside a neutral range — Hammer/Hanging Man archetype.",
            "schematic": [_c(70, 82, 16, 78)],
        },
        {
            "id": "neutral_umbrella_inverted",
            "name": "Neutral Umbrella Inverted",
            "type": "neutral", "role": "reversal", "reliability": "medium", "bar_quantity": 1,
            "previous_trend": "neutral", "expected_trend": "neutral",
            "detector": ("custom", "neutral_umbrella_inverted"),
            "summary": "Long upper shadow (>= 2x small lower body) inside a neutral range — Shooting Star/Inverted Hammer archetype.",
            "schematic": [_c(22, 84, 18, 30)],
        },
    ]
    return items


PATTERN_CATALOG = _build_catalog()
PATTERN_BY_ID = {p["id"]: p for p in PATTERN_CATALOG}

_CONTRACTION_KEYWORDS = ("harami", "doji", "spinning", "high_wave", "short", "inside", "homing", "matching")


# ---------------------------------------------------------------------------
# TECHNICAL INDICATORS & CUSTOM GEOMETRY DETECTORS (Vectorized)
# ---------------------------------------------------------------------------
def _compute_prior_trends(close, sma10):
    """Returns array of 'bullish' | 'bearish' | 'neutral' representing trend arriving BEFORE bar i."""
    n = len(close)
    trends = np.full(n, "neutral", dtype=object)
    if n < 12:
        return trends

    c_prev = np.roll(close, 1)
    c_prev6 = np.roll(close, 6)
    s10_prev = np.roll(sma10, 1)

    with np.errstate(divide="ignore", invalid="ignore"):
        ret5 = (c_prev - c_prev6) / np.where(c_prev6 > 0, c_prev6, np.nan)
        roll20_max = pd.Series(close).rolling(20, min_periods=5).max().shift(1).values
        dd20 = (c_prev - roll20_max) / np.where(roll20_max > 0, roll20_max, np.nan)

    bear_mask = (
        (c_prev <= s10_prev * 1.008)
        | (ret5 <= -0.012)
        | (dd20 <= -0.035)
    )
    bull_mask = (
        (c_prev >= s10_prev * 0.992)
        | (ret5 >= 0.012)
        | (dd20 >= -0.025)
    )

    # Clear conflict defaults to stronger directional return when both fire
    both = bear_mask & bull_mask
    bear_only = bear_mask & ~both
    bull_only = bull_mask & ~both
    bear_tie = both & ((ret5 < 0) | (c_prev < s10_prev))
    bull_tie = both & ~bear_tie

    trends[bear_only | bear_tie] = "bearish"
    trends[bull_only | bull_tie] = "bullish"
    trends[:10] = "neutral"
    return trends


def _run_custom_detectors(o, h, l, c, atr14, prior_trends):
    """Returns dict of custom_key -> boolean numpy array of shape (len(c),)."""
    n = len(c)
    rng = h - l
    body = np.abs(c - o)
    upper_wick = h - np.maximum(o, c)
    lower_wick = np.minimum(o, c) - l
    is_green = c > o
    is_red = c < o
    pos_rng = rng > 1e-8

    # 1. Opening Marubozu Bull/Bear
    open_bull = (
        is_green & pos_rng & (lower_wick <= 0.03 * rng) & (body >= 0.58 * rng)
        & (upper_wick <= 0.30 * rng) & (rng >= 0.65 * atr14)
    )
    open_bear = (
        is_red & pos_rng & (upper_wick <= 0.03 * rng) & (body >= 0.58 * rng)
        & (lower_wick <= 0.30 * rng) & (rng >= 0.65 * atr14)
    )

    # 2. Four Price Doji
    four_price = (rng <= np.maximum(1e-6, c * 0.0004)) & (c > 0)

    # 3. 4 Gap Exhaustion Reversals (3 consecutive gaps down/up + counter bar)
    prev_h = np.roll(h, 1)
    prev_l = np.roll(l, 1)
    gap_dn = h < prev_l
    gap_up = l > prev_h
    gap_dn[0] = False
    gap_up[0] = False
    bull_4_gap = np.zeros(n, dtype=bool)
    bear_4_gap = np.zeros(n, dtype=bool)
    if n >= 5:
        g_dn_run = np.roll(gap_dn, 1) & np.roll(gap_dn, 2) & np.roll(gap_dn, 3)
        g_up_run = np.roll(gap_up, 1) & np.roll(gap_up, 2) & np.roll(gap_up, 3)
        bull_4_gap = g_dn_run & is_green & (c > (o + l) * 0.5)
        bear_4_gap = g_up_run & is_red & (c < (o + h) * 0.5)
        bull_4_gap[:4] = False
        bear_4_gap[:4] = False

    # 4. Neutral White / Black standard candle (moderate body, not Marubozu/Long/Short)
    safe_atr = np.where(atr14 > 0, atr14, rng)
    mod_body = (body >= 0.35 * safe_atr) & (body <= 0.85 * safe_atr) & (body >= 0.38 * np.where(pos_rng, rng, 1.0))
    mod_wicks = (upper_wick > 0.05 * rng) & (lower_wick > 0.05 * rng)
    neutral_white = is_green & mod_body & mod_wicks
    neutral_black = is_red & mod_body & mod_wicks

    # 5. Neutral Umbrella / Inverted Umbrella (hammer/star geometry inside neutral trend)
    is_neutral_ctx = prior_trends == "neutral"
    small_body = (body > 0) & (body <= 0.32 * np.where(pos_rng, rng, 1.0)) & (rng >= 0.45 * safe_atr)
    neutral_umbrella = is_neutral_ctx & small_body & (lower_wick >= 2.0 * body) & (upper_wick <= 0.15 * rng)
    neutral_umbrella_inv = is_neutral_ctx & small_body & (upper_wick >= 2.0 * body) & (lower_wick <= 0.15 * rng)

    # 6. Tweezer Bottom & Tweezer Top
    c_m1 = np.roll(c, 1)
    o_m1 = np.roll(o, 1)
    h_m1 = np.roll(h, 1)
    l_m1 = np.roll(l, 1)
    tweezer_bottom = np.zeros(n, dtype=bool)
    tweezer_top = np.zeros(n, dtype=bool)
    if n >= 3:
        low_diff = np.abs(l - l_m1) / np.where(l > 0, l, 1.0)
        high_diff = np.abs(h - h_m1) / np.where(h > 0, h, 1.0)
        tweezer_bottom = (
            (c_m1 < o_m1) & is_green
            & (low_diff <= 0.0025)
            & (body >= 0.30 * safe_atr)
            & (prior_trends == "bearish")
        )
        tweezer_top = (
            (c_m1 > o_m1) & is_red
            & (high_diff <= 0.0025)
            & (body >= 0.30 * safe_atr)
            & (prior_trends == "bullish")
        )
        tweezer_bottom[:2] = False
        tweezer_top[:2] = False

    return {
        "opening_marubozu_bull": open_bull,
        "opening_marubozu_bear": open_bear,
        "four_price_doji": four_price,
        "bullish_4_gap": bull_4_gap,
        "bearish_4_gap": bear_4_gap,
        "neutral_white": neutral_white,
        "neutral_black": neutral_black,
        "neutral_umbrella": neutral_umbrella,
        "neutral_umbrella_inverted": neutral_umbrella_inv,
        "tweezer_bottom": tweezer_bottom,
        "tweezer_top": tweezer_top,
    }


def _compute_all_signal_masks(o, h, l, c, atr14, prior_trends):
    """Computes boolean array (len=n) for every pattern_id in PATTERN_CATALOG on one ticker series."""
    talib_cache = {}
    custom_map = _run_custom_detectors(o, h, l, c, atr14, prior_trends)
    masks = {}

    for pat in PATTERN_CATALOG:
        det = pat["detector"]
        kind = det[0]
        if kind == "talib":
            _, func_name, sign = det
            if func_name not in talib_cache:
                fn = getattr(talib, func_name, None)
                talib_cache[func_name] = fn(o, h, l, c) if fn is not None else np.zeros(len(c), dtype=np.int32)
            arr = talib_cache[func_name]
            if sign > 0:
                m = arr > 0
            elif sign < 0:
                m = arr < 0
            else:
                m = arr != 0
            # Apply previous_trend gate when pattern requires directional context
            req_prev = pat["previous_trend"]
            if req_prev != "neutral":
                m = m & (prior_trends == req_prev)
            masks[pat["id"]] = m
        elif kind == "talib_ctx":
            _, func_name, sign, req_prev = det
            if func_name not in talib_cache:
                fn = getattr(talib, func_name, None)
                talib_cache[func_name] = fn(o, h, l, c) if fn is not None else np.zeros(len(c), dtype=np.int32)
            arr = talib_cache[func_name]
            m = (arr > 0) if sign > 0 else ((arr < 0) if sign < 0 else (arr != 0))
            m = m & (prior_trends == req_prev)
            masks[pat["id"]] = m
        elif kind == "custom":
            masks[pat["id"]] = custom_map.get(det[1], np.zeros(len(c), dtype=bool))

    # Post-process Doji geometry & mutual exclusivity:
    # TA-Lib CDLLONGLEGGEDDOJI uses OR (long upper OR long lower), wrongly firing on
    # Dragonfly/Gravestone Dojis and overlapping generic Neutral Doji/High Wave/Spinning Top.
    n = len(c)
    zeros_b = np.zeros(n, dtype=bool)
    rng = h - l
    pos_rng = rng > 1e-8
    upper_wick = h - np.maximum(o, c)
    lower_wick = np.minimum(o, c) - l

    four_price = masks.get("neutral_doji_four_price", zeros_b)

    dragonfly_geom = pos_rng & (lower_wick >= 0.55 * rng) & (upper_wick <= 0.18 * rng) & ~four_price
    for dk in ("bullish_dragonfly_doji", "bearish_dragonfly_doji"):
        if dk in masks:
            masks[dk] = masks[dk] & dragonfly_geom

    gravestone_geom = pos_rng & (upper_wick >= 0.55 * rng) & (lower_wick <= 0.18 * rng) & ~four_price
    for gk in ("bullish_gravestone_doji", "bearish_gravestone_doji"):
        if gk in masks:
            masks[gk] = masks[gk] & gravestone_geom

    any_dragonfly = masks.get("bullish_dragonfly_doji", zeros_b) | masks.get("bearish_dragonfly_doji", zeros_b)
    any_gravestone = masks.get("bullish_gravestone_doji", zeros_b) | masks.get("bearish_gravestone_doji", zeros_b)

    lld_geom = (
        pos_rng
        & (upper_wick >= 0.25 * rng)
        & (lower_wick >= 0.25 * rng)
        & ~any_dragonfly
        & ~any_gravestone
        & ~four_price
    )
    for lk in ("bullish_long_legged_doji", "bearish_long_legged_doji", "neutral_doji_long_legged"):
        if lk in masks:
            masks[lk] = masks[lk] & lld_geom

    any_long_legged = (
        masks.get("bullish_long_legged_doji", zeros_b)
        | masks.get("bearish_long_legged_doji", zeros_b)
        | masks.get("neutral_doji_long_legged", zeros_b)
    )
    any_specific_doji = four_price | any_dragonfly | any_gravestone | any_long_legged

    if "neutral_doji" in masks:
        masks["neutral_doji"] = masks["neutral_doji"] & ~any_specific_doji
    if "neutral_high_wave" in masks:
        masks["neutral_high_wave"] = (
            masks["neutral_high_wave"]
            & ~any_specific_doji
            & pos_rng
            & (upper_wick >= 0.22 * rng)
            & (lower_wick >= 0.22 * rng)
        )
    if "neutral_spinning_top" in masks:
        masks["neutral_spinning_top"] = masks["neutral_spinning_top"] & ~any_specific_doji

    return masks


def _compute_vp_levels_63d(h, l, c, v):
    """Fast 24-bin 63-day Volume Profile (POC, VAH, VAL) returning floats."""
    tail_n = min(63, len(c))
    if tail_n < 10:
        last_c = float(c[-1])
        return last_c, last_c, last_c
    hs = h[-tail_n:]
    ls = l[-tail_n:]
    cs = c[-tail_n:]
    vs = v[-tail_n:]
    p_min = float(np.min(ls))
    p_max = float(np.max(hs))
    if p_max <= p_min or np.sum(vs) <= 0:
        last_c = float(cs[-1])
        return last_c, last_c, last_c

    bins = 24
    edges = np.linspace(p_min, p_max, bins + 1)
    mids = 0.5 * (edges[:-1] + edges[1:])
    tp = (hs + ls + cs) / 3.0
    hist, _ = np.histogram(tp, bins=edges, weights=vs)
    total_v = float(np.sum(hist))
    if total_v <= 0:
        last_c = float(cs[-1])
        return last_c, last_c, last_c

    poc_idx = int(np.argmax(hist))
    poc = float(mids[poc_idx])
    target_v = total_v * 0.70
    acc = float(hist[poc_idx])
    lo_idx = poc_idx
    hi_idx = poc_idx
    while acc < target_v and (lo_idx > 0 or hi_idx < bins - 1):
        left_v = float(hist[lo_idx - 1]) if lo_idx > 0 else -1.0
        right_v = float(hist[hi_idx + 1]) if hi_idx < bins - 1 else -1.0
        if right_v >= left_v and hi_idx < bins - 1:
            hi_idx += 1
            acc += float(hist[hi_idx])
        elif lo_idx > 0:
            lo_idx -= 1
            acc += float(hist[lo_idx])
        else:
            break
    val = float(edges[lo_idx])
    vah = float(edges[hi_idx + 1])
    return round(poc, 2), round(vah, 2), round(val, 2)


# ---------------------------------------------------------------------------
# DUCKDB BATCH LOADER + LIVE RTH OVERLAY
# ---------------------------------------------------------------------------
def _load_liquid_universe_duckdb(max_tickers=1800, lookback_days=240):
    if not os.path.exists(LAKEHOUSE_PATH):
        return {}, False
    try:
        import duckdb
        con = duckdb.connect()
        con.execute("PRAGMA threads=2")
        top_df = con.execute(
            f"""
            SELECT Ticker
            FROM '{LAKEHOUSE_PATH}'
            WHERE Date >= CURRENT_DATE - INTERVAL 365 DAY
            GROUP BY Ticker
            HAVING count(*) >= 180
               AND avg(Volume) >= 300000
               AND avg(Volume * Close) >= 5000000
               AND last(Close) >= 5.0
            ORDER BY avg(Volume * Close) DESC
            LIMIT {int(max_tickers)}
            """
        ).df()
        target_syms = [str(x).upper().strip() for x in top_df["Ticker"].tolist() if x]
        if not target_syms:
            con.close()
            return {}, False

        ph = ",".join(f"'{t}'" for t in target_syms)
        cutoff = (datetime.datetime.now() - datetime.timedelta(days=int(lookback_days * 1.65))).strftime("%Y-%m-%d")
        raw = con.execute(
            f"""
            SELECT Date, Ticker, Open, High, Low, Close, Volume
            FROM '{LAKEHOUSE_PATH}'
            WHERE Ticker IN ({ph}) AND Date >= '{cutoff}'
            ORDER BY Ticker, Date ASC
            """
        ).df()
        con.close()

        live_map = {}
        live_active = False
        try:
            from backend.gann_engine import _load_live_rth_overlay, _apply_live_overlay_to_df
            live_map = _load_live_rth_overlay()
            live_active = bool(live_map)
        except Exception:
            try:
                from gann_engine import _load_live_rth_overlay, _apply_live_overlay_to_df
                live_map = _load_live_rth_overlay()
                live_active = bool(live_map)
            except Exception:
                _apply_live_overlay_to_df = None

        raw["Date"] = pd.to_datetime(raw["Date"]).dt.tz_localize(None)
        dfs = {}
        for sym, grp in raw.groupby("Ticker", sort=False):
            sym_u = str(sym).upper().strip()
            gdf = grp[["Date", "Open", "High", "Low", "Close", "Volume"]].dropna(subset=["Open", "High", "Low", "Close"]).tail(lookback_days).reset_index(drop=True)
            if len(gdf) < 40:
                continue
            if sym_u in live_map and _apply_live_overlay_to_df is not None:
                gdf = _apply_live_overlay_to_df(gdf, live_map[sym_u])
            dfs[sym_u] = gdf
        return dfs, live_active
    except Exception as e:
        print(f"[Candlestick Engine] Batch load warning: {e}")
        return {}, False


# ---------------------------------------------------------------------------
# EMPIRICAL CALIBRATION BACKTESTER (350 Liquid Stocks x 2 Years)
# ---------------------------------------------------------------------------
def _load_calibration_cache():
    if os.path.exists(CALIBRATION_PATH):
        try:
            with open(CALIBRATION_PATH, "r") as f:
                return json.load(f)
        except Exception:
            pass
    return {"generated_at": None, "sample_size": 0, "lookback_days": 504, "by_pattern": {}}


def run_candlestick_calibration(sample_size=350):
    """Walk-forward 2-year historical calibration over top liquid equities for all 90 patterns."""
    t0 = time.time()
    print(f"[Candlestick Calibrator] Loading top {sample_size} liquid equities (2Y horizon)...")
    dfs, _ = _load_liquid_universe_duckdb(max_tickers=sample_size, lookback_days=520)

    stats = {p["id"]: {"r5": [], "r10": [], "a5": [], "a10": []} for p in PATTERN_CATALOG}

    for sym, df in dfs.items():
        if len(df) < 50:
            continue
        o = df["Open"].astype(float).values
        h = df["High"].astype(float).values
        l = df["Low"].astype(float).values
        c = df["Close"].astype(float).values
        n = len(c)

        sma10 = pd.Series(c).rolling(10, min_periods=5).mean().values
        atr14 = talib.ATR(h, l, c, timeperiod=14)
        atr14 = np.where(np.isnan(atr14), pd.Series(h - l).rolling(14, min_periods=1).mean().values, atr14)

        prior_trends = _compute_prior_trends(c, sma10)
        masks = _compute_all_signal_masks(o, h, l, c, atr14, prior_trends)

        fwd5 = np.full(n, np.nan)
        fwd10 = np.full(n, np.nan)
        fwd5[:-5] = (c[5:] - c[:-5]) / np.where(c[:-5] > 0, c[:-5], np.nan) * 100.0
        fwd10[:-10] = (c[10:] - c[:-10]) / np.where(c[:-10] > 0, c[:-10], np.nan) * 100.0

        valid_window = np.zeros(n, dtype=bool)
        valid_window[20:max(20, n - 10)] = True

        for pat in PATTERN_CATALOG:
            pid = pat["id"]
            hits = np.where(masks[pid] & valid_window)[0]
            if len(hits) == 0:
                continue
            r5 = fwd5[hits]
            r10 = fwd10[hits]
            ok = (~np.isnan(r5)) & (~np.isnan(r10)) & (np.abs(r10) < 120.0)
            r5 = r5[ok]
            r10 = r10[ok]
            if len(r10) == 0:
                continue
            if pat["type"] == "bearish":
                stats[pid]["r5"].extend((-r5).tolist())
                stats[pid]["r10"].extend((-r10).tolist())
            else:
                stats[pid]["r5"].extend(r5.tolist())
                stats[pid]["r10"].extend(r10.tolist())
            stats[pid]["a5"].extend(np.abs(r5).tolist())
            stats[pid]["a10"].extend(np.abs(r10).tolist())

    by_pattern = {}
    high_cnt = med_cnt = low_cnt = 0
    for pat in PATTERN_CATALOG:
        pid = pat["id"]
        r5 = np.array(stats[pid]["r5"], dtype=float)
        r10 = np.array(stats[pid]["r10"], dtype=float)
        a10 = np.array(stats[pid]["a10"], dtype=float)
        occ = int(len(r10))
        if occ > 0:
            wr5 = round(float(np.mean(r5 > 0) * 100.0), 1)
            avg5 = round(float(np.mean(r5)), 2)
            wr10 = round(float(np.mean(r10 > 0) * 100.0), 1)
            avg10 = round(float(np.mean(r10)), 2)
            abs10 = round(float(np.mean(a10)), 2)
            wins = r10[r10 > 0]
            losses = np.abs(r10[r10 < 0])
            sum_w = float(np.sum(wins))
            sum_l = float(np.sum(losses))
            pf10 = round(min(9.99, sum_w / sum_l), 2) if sum_l > 0 else (3.0 if sum_w > 0 else 1.0)
        else:
            wr5 = avg5 = wr10 = avg10 = abs10 = 0.0
            pf10 = 1.0

        if occ < 10:
            emp_rel = "low"
        elif occ >= 30 and wr10 >= 56.0 and pf10 >= 1.35:
            emp_rel = "high"
            high_cnt += 1
        elif occ >= 20 and wr10 >= 50.0 and pf10 >= 1.05:
            emp_rel = "medium"
            med_cnt += 1
        else:
            emp_rel = "low"
            low_cnt += 1

        by_pattern[pid] = {
            "occurrences": occ,
            "win_rate_5d": wr5,
            "avg_ret_5d": avg5,
            "win_rate_10d": wr10,
            "avg_ret_10d": avg10,
            "avg_abs_move_10d": abs10,
            "profit_factor_10d": pf10,
            "empirical_reliability": emp_rel,
            "directional_mode": "short_edge" if pat["type"] == "bearish" else ("upside_bias" if pat["type"] == "neutral" else "long_edge"),
        }

    cal_payload = _sanitize_for_json({
        "generated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "sample_size": len(dfs),
        "lookback_days": 520,
        "duration_sec": round(time.time() - t0, 2),
        "summary": {
            "total_patterns": len(PATTERN_CATALOG),
            "empirical_high": high_cnt,
            "empirical_medium": med_cnt,
            "empirical_low": low_cnt,
            "total_signals_tested": sum(v["occurrences"] for v in by_pattern.values()),
        },
        "by_pattern": by_pattern,
    })

    os.makedirs(DATA_DIR, exist_ok=True)
    with open(CALIBRATION_PATH, "w") as f:
        json.dump(cal_payload, f, allow_nan=False)
    print(f"[Candlestick Calibrator] Done in {cal_payload['duration_sec']}s across {len(dfs)} tickers ({cal_payload['summary']['total_signals_tested']:,} historical signals).")
    return cal_payload


# ---------------------------------------------------------------------------
# CONFLUENCE SCORER & SCREENER ENGINE
# ---------------------------------------------------------------------------
def _score_signal(pat, idx, o, h, l, c, v, sma20, sma50, sma200, atr14, rsi14, rvol_arr, avg_v20_arr, avg_v50_arr, poc, vah, val, cal_stats):
    """Scores a single pattern firing on bar `idx` for institutional quality, VSA volume & trade levels."""
    curr_c = float(c[idx])
    curr_o = float(o[idx])
    curr_h = float(h[idx])
    curr_l = float(l[idx])
    curr_vol = max(0.0, _clean_float(v[idx], 0.0))
    curr_avg_v20 = max(1.0, _clean_float(avg_v20_arr[idx], curr_vol))
    curr_avg_v50 = max(1.0, _clean_float(avg_v50_arr[idx], curr_avg_v20))
    avg_vol_20d_m = round(curr_avg_v20 / 1_000_000.0, 2)
    avg_vol_50d_m = round(curr_avg_v50 / 1_000_000.0, 2)
    dollar_vol_m = round((curr_avg_v20 * curr_c) / 1_000_000.0, 1)

    curr_atr = max(0.01, _clean_float(atr14[idx], curr_c * 0.02))
    curr_rvol = _clean_float(rvol_arr[idx], 1.0)
    curr_rsi = _clean_float(rsi14[idx], 50.0)
    rng = max(1e-6, curr_h - curr_l)
    clv = (curr_c - curr_l) / rng
    clv_pct = round(clv * 100.0, 1)

    rel_base = {"high": 44, "medium": 32, "low": 20}.get(pat["reliability"], 24)
    score = rel_base
    badges = []

    # 1. Volume / VSA alignment (-6..+18)
    is_contraction = any(k in pat["id"] for k in _CONTRACTION_KEYWORDS)
    vol_confirmed = False
    if is_contraction and pat["role"] != "continuation":
        if curr_rvol <= 0.85:
            score += 12
            vol_confirmed = True
            volume_signal = "VSA_DRYUP"
            volume_label = f"Dry-Up {curr_rvol:.2f}x"
            badges.append(f"Dry-Up {curr_rvol:.2f}x")
        elif curr_rvol >= 1.35:
            score += 14
            vol_confirmed = True
            volume_signal = "EXPANSION_SURGE"
            volume_label = f"Surge {curr_rvol:.2f}x"
            badges.append(f"Vol Surge {curr_rvol:.2f}x")
        else:
            score += 6
            volume_signal = "NORMAL"
            volume_label = f"Normal {curr_rvol:.2f}x"
    else:
        if curr_rvol >= 1.60:
            score += 18
            vol_confirmed = True
            volume_signal = "EXPANSION_SURGE"
            volume_label = f"Surge {curr_rvol:.2f}x"
            badges.append(f"Inst Vol {curr_rvol:.2f}x")
        elif curr_rvol >= 1.25:
            score += 13
            vol_confirmed = True
            volume_signal = "STRONG_VOL"
            volume_label = f"Confirmed {curr_rvol:.2f}x"
            badges.append(f"RVOL {curr_rvol:.2f}x")
        elif curr_rvol >= 0.95:
            score += 7
            volume_signal = "ABOVE_AVG"
            volume_label = f"Normal {curr_rvol:.2f}x"
        elif curr_rvol >= 0.75:
            volume_signal = "BELOW_AVG"
            volume_label = f"Below Avg {curr_rvol:.2f}x"
        else:
            score -= 6
            volume_signal = "WEAK_VOL"
            volume_label = f"Light {curr_rvol:.2f}x"
            badges.append("Light Vol")

    # 2. Structural Location Confluence (+0..22)
    tol = max(1.15 * curr_atr, curr_c * 0.020)
    win20_h = float(np.max(h[max(0, idx - 20):idx])) if idx > 0 else curr_h
    win20_l = float(np.min(l[max(0, idx - 20):idx])) if idx > 0 else curr_l

    levels = [
        ("20 SMA", _clean_float(sma20[idx], 0.0)),
        ("50 SMA", _clean_float(sma50[idx], 0.0)),
        ("200 SMA", _clean_float(sma200[idx], 0.0)),
        ("VAL", val),
        ("POC", poc),
        ("VAH", vah),
        ("20D Low", win20_l),
        ("20D High", win20_h),
    ]
    loc_hits = 0
    for lbl, lvl in levels:
        if lvl <= 0:
            continue
        dist = min(abs(curr_c - lvl), abs(curr_l - lvl), abs(curr_h - lvl))
        if dist <= tol:
            loc_hits += 1
            if len(badges) < 4:
                badges.append(f"At {lbl}")
    score += min(22, loc_hits * 8)
    at_key_level = loc_hits > 0

    # 3. Candle Execution Quality / CLV (+0..10)
    if pat["type"] == "bullish":
        if clv >= 0.68:
            score += 10
            if len(badges) < 4:
                badges.append(f"Strong Close {clv_pct:.0f}%")
        elif clv >= 0.50:
            score += 5
    elif pat["type"] == "bearish":
        if clv <= 0.32:
            score += 10
            if len(badges) < 4:
                badges.append(f"Weak Close {clv_pct:.0f}%")
        elif clv <= 0.50:
            score += 5
    else:
        body_ratio = abs(curr_c - curr_o) / rng
        if body_ratio <= 0.25:
            score += 6

    # 4. Empirical Backtest Edge (-5..+10)
    occ = int(cal_stats.get("occurrences", 0))
    wr10 = float(cal_stats.get("win_rate_10d", 50.0))
    avg10 = float(cal_stats.get("avg_ret_10d", 0.0))
    pf10 = float(cal_stats.get("profit_factor_10d", 1.0))
    if pat["type"] != "neutral" and occ >= 25:
        if wr10 >= 58.0 and avg10 > 0:
            score += 10
            if len(badges) < 4:
                badges.append(f"Hist WR {wr10:.0f}%")
        elif wr10 >= 53.0 and avg10 > 0:
            score += 5
        elif wr10 < 46.0:
            score -= 5
            if len(badges) < 4:
                badges.append("Low Hist Edge")

    conviction = int(max(5, min(99, round(score))))

    # Actionable trade levels covering full multi-bar pattern span
    bars = int(pat["bar_quantity"])
    b_start = max(0, idx - bars + 1)
    pat_h = float(np.max(h[b_start:idx + 1]))
    pat_l = float(np.min(l[b_start:idx + 1]))
    if pat["type"] == "bearish":
        trigger = round(pat_l, 2)
        stop = round(pat_h + 0.25 * curr_atr, 2)
        risk = max(0.01, stop - trigger)
        target_2r = round(max(0.01, trigger - 2.0 * risk), 2)
        risk_pct = round((risk / max(0.01, trigger)) * 100.0, 2)
    else:
        trigger = round(pat_h, 2)
        stop = round(max(0.01, pat_l - 0.25 * curr_atr), 2)
        risk = max(0.01, trigger - stop)
        target_2r = round(trigger + 2.0 * risk, 2)
        risk_pct = round((risk / max(0.01, trigger)) * 100.0, 2)

    return {
        "conviction": conviction,
        "clv_pct": clv_pct,
        "confluence_badges": badges,
        "at_key_level": at_key_level,
        "trigger_price": trigger,
        "stop_price": stop,
        "target_2r": target_2r,
        "risk_pct": risk_pct,
        "rvol": round(curr_rvol, 2),
        "volume": int(round(curr_vol)),
        "avg_vol_20d": int(round(curr_avg_v20)),
        "avg_vol_20d_m": avg_vol_20d_m,
        "avg_vol_50d_m": avg_vol_50d_m,
        "dollar_vol_m": dollar_vol_m,
        "vol_confirmed": vol_confirmed,
        "volume_signal": volume_signal,
        "volume_label": volume_label,
        "rsi14": round(curr_rsi, 1),
        "win_rate_10d": round(wr10, 1),
        "avg_ret_10d": round(avg10, 2),
        "profit_factor_10d": round(pf10, 2),
        "sample_n": occ,
    }


def _enrich_catalog_summary(cal_by_pattern, live_counts):
    enriched = []
    for p in PATTERN_CATALOG:
        pid = p["id"]
        cal = cal_by_pattern.get(pid, {})
        enriched.append({
            "id": pid,
            "name": p["name"],
            "type": p["type"],
            "role": p["role"],
            "reliability": p["reliability"],
            "empirical_reliability": cal.get("empirical_reliability", "low"),
            "bar_quantity": p["bar_quantity"],
            "previous_trend": p["previous_trend"],
            "expected_trend": p["expected_trend"],
            "summary": p["summary"],
            "schematic": p["schematic"],
            "live_count": int(live_counts.get(pid, 0)),
            "calibration": cal,
        })
    return enriched


def run_candlestick_screener(force_refresh=False):
    """Runs the 90-pattern institutional screener across up to 1,800 liquid equities."""
    if not force_refresh and os.path.exists(SCREENER_CACHE_PATH):
        try:
            age = time.time() - os.path.getmtime(SCREENER_CACHE_PATH)
            if age < CACHE_TTL_SECONDS:
                with open(SCREENER_CACHE_PATH, "r") as f:
                    cached = json.load(f)
                if cached and "catalog" in cached and "matches" in cached:
                    return cached
        except Exception:
            pass

    t0 = time.time()
    cal_data = _load_calibration_cache()
    if not cal_data.get("by_pattern"):
        cal_data = run_candlestick_calibration(sample_size=350)
    cal_by_pat = cal_data.get("by_pattern", {})

    dfs, live_rth = _load_liquid_universe_duckdb(max_tickers=1800, lookback_days=240)

    all_matches = []
    live_counts = {p["id"]: 0 for p in PATTERN_CATALOG}
    unique_tickers_set = set()
    bull_tickers = set()
    bear_tickers = set()
    neut_tickers = set()

    for sym, df in dfs.items():
        if len(df) < 40:
            continue
        o = df["Open"].astype(float).values
        h = df["High"].astype(float).values
        l = df["Low"].astype(float).values
        c = df["Close"].astype(float).values
        v = df["Volume"].astype(float).values
        n = len(c)
        idx = n - 1
        curr_c = float(c[idx])
        prev_c = float(c[idx - 1]) if idx >= 1 else curr_c
        chg_1d = round(((curr_c - prev_c) / prev_c) * 100.0, 2) if prev_c > 0 else 0.0

        s_c = pd.Series(c)
        s_v = pd.Series(v)
        sma10 = s_c.rolling(10, min_periods=5).mean().values
        sma20 = s_c.rolling(20, min_periods=10).mean().values
        sma50 = s_c.rolling(50, min_periods=20).mean().values
        sma200 = s_c.rolling(200, min_periods=60).mean().values
        avg_v20 = s_v.rolling(20, min_periods=5).mean().values
        avg_v50 = s_v.rolling(50, min_periods=10).mean().values
        rvol_arr = v / np.where(avg_v20 > 0, avg_v20, 1.0)
        atr14 = talib.ATR(h, l, c, timeperiod=14)
        atr14 = np.where(np.isnan(atr14), pd.Series(h - l).rolling(14, min_periods=1).mean().values, atr14)
        rsi14 = talib.RSI(c, timeperiod=14)

        prior_trends = _compute_prior_trends(c, sma10)
        masks = _compute_all_signal_masks(o, h, l, c, atr14, prior_trends)

        fired_pats = [pat for pat in PATTERN_CATALOG if bool(masks[pat["id"]][idx])]
        if not fired_pats:
            continue

        poc, vah, val = _compute_vp_levels_63d(h, l, c, v)
        fired_names = [p["name"] for p in fired_pats]
        last_date = str(df["Date"].iloc[-1])[:10]

        for pat in fired_pats:
            pid = pat["id"]
            live_counts[pid] += 1
            unique_tickers_set.add(sym)
            if pat["type"] == "bullish":
                bull_tickers.add(sym)
            elif pat["type"] == "bearish":
                bear_tickers.add(sym)
            else:
                neut_tickers.add(sym)

            cal_stats = cal_by_pat.get(pid, {})
            scored = _score_signal(
                pat, idx, o, h, l, c, v, sma20, sma50, sma200,
                atr14, rsi14, rvol_arr, avg_v20, avg_v50, poc, vah, val, cal_stats
            )

            all_matches.append({
                "ticker": sym,
                "date": last_date,
                "price": round(curr_c, 2),
                "change_1d_pct": chg_1d,
                "pattern_id": pid,
                "pattern_name": pat["name"],
                "type": pat["type"],
                "role": pat["role"],
                "reliability": pat["reliability"],
                "empirical_reliability": cal_stats.get("empirical_reliability", "low"),
                "bar_quantity": pat["bar_quantity"],
                "previous_trend": pat["previous_trend"],
                "expected_trend": pat["expected_trend"],
                "schematic": pat["schematic"],
                "summary": pat["summary"],
                "prior_context_detected": str(prior_trends[idx]),
                "all_ticker_patterns": [nm for nm in fired_names if nm != pat["name"]],
                **scored,
            })

    # Prioritize directional & high-conviction setups when capping serialized matches
    all_matches.sort(
        key=lambda m: (
            1 if m["type"] != "neutral" else 0,
            {"high": 3, "medium": 2, "low": 1}.get(m["reliability"], 0),
            m["conviction"],
            m["rvol"],
        ),
        reverse=True,
    )
    capped_matches = all_matches[:1800]

    bull_sig = sum(1 for m in all_matches if m["type"] == "bullish")
    bear_sig = sum(1 for m in all_matches if m["type"] == "bearish")
    neut_sig = sum(1 for m in all_matches if m["type"] == "neutral")
    dir_total = max(1, bull_sig + bear_sig)
    bull_pct = round((bull_sig / dir_total) * 100.0, 1)

    top_patterns = sorted(
        [{"id": p["id"], "name": p["name"], "type": p["type"], "count": live_counts[p["id"]]} for p in PATTERN_CATALOG if live_counts[p["id"]] > 0],
        key=lambda x: x["count"],
        reverse=True,
    )[:10]

    payload = _sanitize_for_json({
        "generated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "duration_sec": round(time.time() - t0, 2),
        "posture": {
            "total_scanned": len(dfs),
            "total_matches": len(all_matches),
            "returned_matches": len(capped_matches),
            "unique_tickers": len(unique_tickers_set),
            "bullish_count": bull_sig,
            "bearish_count": bear_sig,
            "neutral_count": neut_sig,
            "bullish_pct": bull_pct,
            "high_reliability_count": sum(1 for m in all_matches if m["reliability"] == "high"),
            "high_conviction_count": sum(1 for m in all_matches if m["conviction"] >= 75),
            "key_level_count": sum(1 for m in all_matches if m["at_key_level"]),
            "volume_surge_count": sum(1 for m in all_matches if m["rvol"] >= 1.3),
            "vol_confirmed_count": sum(1 for m in all_matches if m.get("vol_confirmed")),
            "liquid_2m_count": sum(1 for m in all_matches if (m.get("avg_vol_20d_m") or 0) >= 2.0),
            "live_rth_active": live_rth,
            "top_patterns": top_patterns,
            "calibration_meta": {
                "generated_at": cal_data.get("generated_at"),
                "sample_size": cal_data.get("sample_size", 0),
                "total_signals_tested": cal_data.get("summary", {}).get("total_signals_tested", 0),
            },
        },
        "catalog": _enrich_catalog_summary(cal_by_pat, live_counts),
        "matches": capped_matches,
    })

    os.makedirs(DATA_DIR, exist_ok=True)
    with open(SCREENER_CACHE_PATH, "w") as f:
        json.dump(payload, f, allow_nan=False)
    print(f"[Candlestick Engine] Scanned {len(dfs)} tickers in {payload['duration_sec']}s -> {len(all_matches)} pattern hits across {len(unique_tickers_set)} tickers.")
    return payload


# ---------------------------------------------------------------------------
# SINGLE-STOCK DEEP INSPECTION (95-bar OHLCV + 60-bar Historical Markers)
# ---------------------------------------------------------------------------
def _fetch_single_ticker_df(ticker, lookback_days=260):
    sym = ticker.upper().strip()
    if os.path.exists(LAKEHOUSE_PATH):
        try:
            import duckdb
            con = duckdb.connect()
            df = con.execute(
                f"""
                SELECT Date, Open, High, Low, Close, Volume
                FROM '{LAKEHOUSE_PATH}'
                WHERE upper(Ticker) = '{sym}'
                ORDER BY Date DESC
                LIMIT {int(lookback_days)}
                """
            ).df()
            con.close()
            if df is not None and not df.empty and len(df) >= 35:
                df["Date"] = pd.to_datetime(df["Date"]).dt.tz_localize(None)
                df = df.sort_values("Date").reset_index(drop=True)
                try:
                    from backend.gann_engine import _load_live_rth_overlay, _apply_live_overlay_to_df
                    live_map = _load_live_rth_overlay()
                    if sym in live_map:
                        df = _apply_live_overlay_to_df(df, live_map[sym])
                except Exception:
                    pass
                return df
        except Exception:
            pass

    # yfinance fallback for arbitrary tickers not in lakehouse
    try:
        import yfinance as yf
        hist = yf.Ticker(sym).history(period="1y", interval="1d")
        if hist is not None and not hist.empty and len(hist) >= 35:
            hist = hist.reset_index()
            date_col = "Date" if "Date" in hist.columns else hist.columns[0]
            df = pd.DataFrame({
                "Date": pd.to_datetime(hist[date_col]).dt.tz_localize(None),
                "Open": hist["Open"].astype(float),
                "High": hist["High"].astype(float),
                "Low": hist["Low"].astype(float),
                "Close": hist["Close"].astype(float),
                "Volume": hist["Volume"].astype(float),
            }).dropna().reset_index(drop=True)
            return df
    except Exception:
        pass
    return None


def analyze_stock_candlesticks(ticker):
    """Returns 95 daily bars, SMA/VP overlays, 60-session pattern markers, and active pattern playbooks."""
    sym = ticker.upper().strip()
    df = _fetch_single_ticker_df(sym, lookback_days=260)
    if df is None or len(df) < 35:
        return {"error": f"Insufficient OHLCV history found for {sym}."}

    o = df["Open"].astype(float).values
    h = df["High"].astype(float).values
    l = df["Low"].astype(float).values
    c = df["Close"].astype(float).values
    v = df["Volume"].astype(float).values
    dates = [str(d)[:10] for d in df["Date"].tolist()]
    n = len(c)

    s_c = pd.Series(c)
    s_v = pd.Series(v)
    sma10 = s_c.rolling(10, min_periods=5).mean().values
    sma20 = s_c.rolling(20, min_periods=10).mean().values
    sma50 = s_c.rolling(50, min_periods=20).mean().values
    sma200 = s_c.rolling(200, min_periods=60).mean().values
    avg_v20 = s_v.rolling(20, min_periods=5).mean().values
    avg_v50 = s_v.rolling(50, min_periods=10).mean().values
    rvol_arr = v / np.where(avg_v20 > 0, avg_v20, 1.0)
    atr14 = talib.ATR(h, l, c, timeperiod=14)
    atr14 = np.where(np.isnan(atr14), pd.Series(h - l).rolling(14, min_periods=1).mean().values, atr14)
    rsi14 = talib.RSI(c, timeperiod=14)

    prior_trends = _compute_prior_trends(c, sma10)
    masks = _compute_all_signal_masks(o, h, l, c, atr14, prior_trends)
    cal_by_pat = _load_calibration_cache().get("by_pattern", {})
    poc, vah, val = _compute_vp_levels_63d(h, l, c, v)

    chart_len = min(95, n)
    chart_start = n - chart_len
    marker_start = max(chart_start, n - 60)

    candles = []
    for k in range(chart_start, n):
        candles.append({
            "date": dates[k],
            "open": round(float(o[k]), 2),
            "high": round(float(h[k]), 2),
            "low": round(float(l[k]), 2),
            "close": round(float(c[k]), 2),
            "volume": int(v[k]),
            "avg_vol_20d": int(round(_clean_float(avg_v20[k], v[k]))),
            "sma20": round(_clean_float(sma20[k], 0.0), 2) if not math.isnan(sma20[k]) else None,
            "sma50": round(_clean_float(sma50[k], 0.0), 2) if not math.isnan(sma50[k]) else None,
            "sma200": round(_clean_float(sma200[k], 0.0), 2) if not math.isnan(sma200[k]) else None,
        })

    historical_markers = []
    active_patterns = []
    recent_patterns = []

    rel_rank = {"high": 3, "medium": 2, "low": 1}

    for k in range(marker_start, n):
        bar_hits = []
        for pat in PATTERN_CATALOG:
            if not bool(masks[pat["id"]][k]):
                continue
            cal_stats = cal_by_pat.get(pat["id"], {})
            scored = _score_signal(
                pat, k, o, h, l, c, v, sma20, sma50, sma200,
                atr14, rsi14, rvol_arr, avg_v20, avg_v50, poc, vah, val, cal_stats
            )
            entry = {
                "bar_index": k - chart_start,
                "date": dates[k],
                "close": round(float(c[k]), 2),
                "high": round(float(h[k]), 2),
                "low": round(float(l[k]), 2),
                "pattern_id": pat["id"],
                "pattern_name": pat["name"],
                "type": pat["type"],
                "role": pat["role"],
                "reliability": pat["reliability"],
                "empirical_reliability": cal_stats.get("empirical_reliability", "low"),
                "bar_quantity": pat["bar_quantity"],
                "previous_trend": pat["previous_trend"],
                "expected_trend": pat["expected_trend"],
                "summary": pat["summary"],
                "schematic": pat["schematic"],
                "prior_context_detected": str(prior_trends[k]),
                "win_rate_5d": round(float(cal_stats.get("win_rate_5d", 0.0)), 1),
                "avg_ret_5d": round(float(cal_stats.get("avg_ret_5d", 0.0)), 2),
                **scored,
            }
            bar_hits.append(entry)

        if not bar_hits:
            continue

        bar_hits.sort(
            key=lambda x: (1 if x["type"] != "neutral" else 0, rel_rank.get(x["reliability"], 0), x["conviction"]),
            reverse=True,
        )
        # Keep top marker on chart per bar so chart stays readable; store all latest-bar hits in active_patterns
        best = bar_hits[0]
        historical_markers.append({
            **best,
            "co_patterns": [x["pattern_name"] for x in bar_hits[1:4]],
        })

        if k == n - 1:
            active_patterns = bar_hits
        elif k >= n - 6:
            recent_patterns.extend(bar_hits[:2])

    curr_c = float(c[-1])
    prev_c = float(c[-2]) if n >= 2 else curr_c
    chg_1d = round(((curr_c - prev_c) / prev_c) * 100.0, 2) if prev_c > 0 else 0.0

    return _sanitize_for_json({
        "ticker": sym,
        "date": dates[-1],
        "price": round(curr_c, 2),
        "change_1d_pct": chg_1d,
        "rvol": round(_clean_float(rvol_arr[-1], 1.0), 2),
        "volume": int(round(_clean_float(v[-1], 0.0))),
        "avg_vol_20d": int(round(_clean_float(avg_v20[-1], v[-1]))),
        "avg_vol_20d_m": round(_clean_float(avg_v20[-1], v[-1]) / 1_000_000.0, 2),
        "dollar_vol_m": round((_clean_float(avg_v20[-1], v[-1]) * curr_c) / 1_000_000.0, 1),
        "rsi14": round(_clean_float(rsi14[-1], 50.0), 1),
        "atr14": round(_clean_float(atr14[-1], curr_c * 0.02), 2),
        "prior_context_detected": str(prior_trends[-1]),
        "overlays": {
            "sma20": round(_clean_float(sma20[-1], curr_c), 2) if not math.isnan(sma20[-1]) else None,
            "sma50": round(_clean_float(sma50[-1], curr_c), 2) if not math.isnan(sma50[-1]) else None,
            "sma200": round(_clean_float(sma200[-1], curr_c), 2) if not math.isnan(sma200[-1]) else None,
            "vp_63d": {"poc": poc, "vah": vah, "val": val},
        },
        "candles": candles,
        "historical_markers": historical_markers,
        "active_patterns": active_patterns,
        "recent_patterns": list(reversed(recent_patterns))[:8],
    })


if __name__ == "__main__":
    cal = run_candlestick_calibration(sample_size=350)
    res = run_candlestick_screener(force_refresh=True)
    print("Catalog count:", len(res["catalog"]), "Matches:", len(res["matches"]))
