"""
Institutional Footprint Order-Flow & Cluster Engine (ATR-Binned)
=================================================================
Builds intraday order-flow footprint candle clusters, diagonal Bid x Ask
imbalances, stacked imbalance zones, absorption, delta divergences,
trapped traders, unfinished/exhaustion prints, Cumulative Volume Delta (CVD),
and session Volume/Delta profile rails using the same adaptive ATR + Price-Tier
binning as Market Profile.
"""

from __future__ import annotations

import datetime as dt
import math
import os
import sys
import time
from typing import Any, Dict, List, Optional, Tuple

import duckdb
import numpy as np
import pandas as pd
import yfinance as yf

try:
    from alpaca.data.enums import DataFeed
    from alpaca.data.historical import StockHistoricalDataClient
    from alpaca.data.requests import StockBarsRequest
    from alpaca.data.timeframe import TimeFrame, TimeFrameUnit
except Exception:
    DataFeed = None
    StockHistoricalDataClient = None
    StockBarsRequest = None
    TimeFrame = None
    TimeFrameUnit = None

try:
    from backend import market_hours
    from backend.market_profile_engine import (
        CORE_ETFS,
        DATA_DIR,
        ET_TZ,
        LAKEHOUSE_PATH,
        PUBLIC_DIR,
        _atomic_write_json,
        _build_clean_price_grid,
        _compute_adaptive_tpo_step,
        _load_live_prices_map,
        _load_single_ticker_daily,
        _read_json,
        _sanitize_json,
        _sf,
        _si,
    )
except Exception:
    try:
        import market_hours
    except Exception:
        market_hours = None
    from market_profile_engine import (
        CORE_ETFS,
        DATA_DIR,
        ET_TZ,
        LAKEHOUSE_PATH,
        PUBLIC_DIR,
        _atomic_write_json,
        _build_clean_price_grid,
        _compute_adaptive_tpo_step,
        _load_live_prices_map,
        _load_single_ticker_daily,
        _read_json,
        _sanitize_json,
        _sf,
        _si,
    )

try:
    from backend import tradier_client
except Exception:
    try:
        import tradier_client
    except Exception:
        tradier_client = None

OUT_DATA_JSON = os.path.join(DATA_DIR, "footprint_screener.json")
OUT_PUBLIC_JSON = os.path.join(PUBLIC_DIR, "footprint_screener.json")
WALL_TRACKER_FILE = os.path.join(DATA_DIR, "footprint_wall_tracker.json")
SCHEMA_VERSION = 2
CACHE_TTL_RTH = 900
CACHE_TTL_OFF = 4 * 3600
MAX_SCAN_STOCKS = 90

_WALL_CHAIN_CACHE: Dict[str, Tuple[float, Dict[str, Any]]] = {}
_WALL_CHAIN_TTL = 45.0

try:
    from backend.iceberg_detector import detect_footprint_cluster_icebergs, detect_tick_icebergs
except Exception:
    try:
        from iceberg_detector import detect_footprint_cluster_icebergs, detect_tick_icebergs
    except Exception:
        detect_footprint_cluster_icebergs = None
        detect_tick_icebergs = None

_FP_DETAIL_RAW_CACHE: Dict[str, Tuple[float, Dict[str, Any]]] = {}
_FP_DETAIL_RAW_CACHE_TTL = 45.0

SCAN_LABELS: Dict[str, str] = {
    "STACKED_BUY_IMBALANCE": "Stacked Buy Imbalance",
    "STACKED_SELL_IMBALANCE": "Stacked Sell Imbalance",
    "BULLISH_ABSORPTION": "Bullish Passive Absorption",
    "BEARISH_ABSORPTION": "Bearish Passive Absorption",
    "ICEBERG_BID": "Bid Iceberg (Hidden Buyer)",
    "ICEBERG_ASK": "Ask Iceberg (Hidden Seller)",
    "DELTA_DIVERGENCE_BULL": "Bullish Delta Divergence",
    "DELTA_DIVERGENCE_BEAR": "Bearish Delta Divergence",
    "TRAPPED_SELLERS_REVERSAL": "Trapped Sellers Reversal",
    "TRAPPED_BUYERS_REVERSAL": "Trapped Buyers Reversal",
    "POC_MIGRATION_UP": "Footprint POC Stepping Up",
    "POC_MIGRATION_DOWN": "Footprint POC Stepping Down",
    "UNFINISHED_AUCTION_HIGH": "Unfinished Auction High",
    "UNFINISHED_AUCTION_LOW": "Unfinished Auction Low",
    "EXHAUSTION_PRINT": "Extreme Exhaustion Print",
}

TF_MINUTES: Dict[str, int] = {
    "5m": 5,
    "15m": 15,
    "30m": 30,
    "1H": 60,
    "1h": 60,
}


def _normalize_rth_bars(df_raw: pd.DataFrame) -> pd.DataFrame:
    """Normalizes Alpaca/yfinance intraday bars to US/Eastern RTH (09:30-15:59)."""
    if df_raw is None or df_raw.empty:
        return pd.DataFrame()
    sub = df_raw.copy()
    if sub.index.tz is None:
        sub.index = sub.index.tz_localize("UTC")
    sub.index = sub.index.tz_convert("UTC")
    sub = sub[~sub.index.duplicated(keep="first")].sort_index()
    sub.index = sub.index.tz_convert(ET_TZ)
    sub = sub.rename(columns={
        "open": "Open",
        "high": "High",
        "low": "Low",
        "close": "Close",
        "volume": "Volume",
    })
    cols = [c for c in ("Open", "High", "Low", "Close", "Volume") if c in sub.columns]
    if len(cols) < 5:
        return pd.DataFrame()
    sub = sub[cols].dropna(subset=["Open", "High", "Low", "Close"]).copy()
    return sub.between_time("09:30", "15:59").copy()


def _fetch_bulk_intraday_bars(
    tickers: List[str],
    minutes: int = 5,
    days_back: int = 5,
) -> Dict[str, pd.DataFrame]:
    """Fetches RTH intraday sub-bars in chunks of 40 via Alpaca SIP+IEX with yfinance fallback."""
    out: Dict[str, pd.DataFrame] = {}
    clean_tickers = [str(t).upper().strip() for t in tickers if t]
    if not clean_tickers:
        return out

    if StockHistoricalDataClient is not None and StockBarsRequest is not None and DataFeed is not None:
        api_key = os.getenv("APCA_API_KEY_ID")
        secret_key = os.getenv("APCA_API_SECRET_KEY")
        if api_key and secret_key:
            client = StockHistoricalDataClient(api_key, secret_key)
            alpaca_to_sym = {s.replace("-", "."): s for s in clean_tickers}
            alpaca_list = sorted(alpaca_to_sym.keys())
            now_et = dt.datetime.now(ET_TZ)
            sip_end = now_et - dt.timedelta(minutes=16)
            sip_start = now_et - dt.timedelta(days=days_back)

            def _pull(feed: Any, start_dt: dt.datetime, end_dt: Optional[dt.datetime]) -> Dict[str, pd.DataFrame]:
                res: Dict[str, pd.DataFrame] = {}
                chunk_size = 40
                for i in range(0, len(alpaca_list), chunk_size):
                    chunk = alpaca_list[i:i + chunk_size]
                    try:
                        kwargs: Dict[str, Any] = {
                            "symbol_or_symbols": chunk,
                            "timeframe": TimeFrame(minutes, TimeFrameUnit.Minute),
                            "start": start_dt,
                            "feed": feed,
                        }
                        if end_dt is not None:
                            kwargs["end"] = end_dt
                        bars = client.get_stock_bars(StockBarsRequest(**kwargs))
                        df = getattr(bars, "df", None)
                        if df is None or df.empty:
                            continue
                        if isinstance(df.index, pd.MultiIndex):
                            for sym_k, grp in df.groupby(level=0):
                                sub = grp.droplevel(0).copy()
                                if not sub.empty:
                                    res[str(sym_k)] = sub
                        elif len(chunk) == 1:
                            res[chunk[0]] = df.copy()
                    except Exception as e:
                        print(f"[Footprint Engine] Alpaca {minutes}m {feed} warning: {e}")
                return res

            sip_map = _pull(DataFeed.SIP, sip_start, sip_end)
            iex_map: Dict[str, pd.DataFrame] = {}
            is_open_now = bool(market_hours.is_23x5_session_open(now_et)) if market_hours else True
            if is_open_now:
                sess_start = market_hours.session_start_et(now_et) if market_hours else (now_et - dt.timedelta(hours=12))
                iex_start = max(sess_start, now_et - dt.timedelta(minutes=65))
                iex_map = _pull(DataFeed.IEX, iex_start, None)

            for a_sym, orig_sym in alpaca_to_sym.items():
                parts = [p for p in (sip_map.get(a_sym), iex_map.get(a_sym)) if p is not None and not p.empty]
                if not parts:
                    continue
                merged = pd.concat(parts, axis=0) if len(parts) > 1 else parts[0].copy()
                rth = _normalize_rth_bars(merged)
                if not rth.empty:
                    out[orig_sym] = rth

    missing = [s for s in clean_tickers if s not in out]
    if missing:
        fallback_syms = [s for s in missing if s in CORE_ETFS][:10] or missing[:15]
        for sym in fallback_syms:
            try:
                ydf = yf.Ticker(sym).history(period=f"{max(5, days_back)}d", interval="5m")
                rth = _normalize_rth_bars(ydf)
                if not rth.empty:
                    out[sym] = rth
            except Exception:
                continue

    return out


def _fetch_single_1m_sub_bars(ticker: str, days_back: int = 4) -> Tuple[pd.DataFrame, str]:
    """Fetches true 1-minute RTH sub-bars via Tradier real-time (primary) or Alpaca SIP+IEX + yfinance 5m fallback."""
    sym = str(ticker or "").upper().strip()
    if not sym:
        return pd.DataFrame(), "UNAVAILABLE"

    if tradier_client is not None and tradier_client.is_configured():
        try:
            t_1m = tradier_client.get_timesales_bars(sym, interval="1min", days_back=min(max(2, days_back), 4), session_filter="open")
            if t_1m is not None and not t_1m.empty:
                rth_t = _normalize_rth_bars(t_1m)
                if len(rth_t) >= 1:
                    return rth_t, "1M_TRADIER_ORDERFLOW"
        except Exception as e:
            print(f"[Footprint Engine] Tradier 1m warning for {sym}: {e}")

    if StockHistoricalDataClient is not None and StockBarsRequest is not None and DataFeed is not None:
        api_key = os.getenv("APCA_API_KEY_ID")
        secret_key = os.getenv("APCA_API_SECRET_KEY")
        if api_key and secret_key:
            try:
                client = StockHistoricalDataClient(api_key, secret_key)
                a_sym = sym.replace("-", ".")
                now_et = dt.datetime.now(ET_TZ)
                sip_end = now_et - dt.timedelta(minutes=16)
                sip_start = now_et - dt.timedelta(days=days_back)
                parts: List[pd.DataFrame] = []

                try:
                    bars = client.get_stock_bars(StockBarsRequest(
                        symbol_or_symbols=[a_sym],
                        timeframe=TimeFrame(1, TimeFrameUnit.Minute),
                        start=sip_start,
                        end=sip_end,
                        feed=DataFeed.SIP,
                    ))
                    df_sip = getattr(bars, "df", None)
                    if df_sip is not None and not df_sip.empty:
                        if isinstance(df_sip.index, pd.MultiIndex):
                            df_sip = df_sip.droplevel(0)
                        parts.append(df_sip)
                except Exception:
                    pass

                is_open_now = bool(market_hours.is_23x5_session_open(now_et)) if market_hours else True
                if is_open_now:
                    try:
                        sess_start = market_hours.session_start_et(now_et) if market_hours else (now_et - dt.timedelta(hours=12))
                        iex_start = max(sess_start, now_et - dt.timedelta(minutes=65))
                        bars_iex = client.get_stock_bars(StockBarsRequest(
                            symbol_or_symbols=[a_sym],
                            timeframe=TimeFrame(1, TimeFrameUnit.Minute),
                            start=iex_start,
                            feed=DataFeed.IEX,
                        ))
                        df_iex = getattr(bars_iex, "df", None)
                        if df_iex is not None and not df_iex.empty:
                            if isinstance(df_iex.index, pd.MultiIndex):
                                df_iex = df_iex.droplevel(0)
                            parts.append(df_iex)
                    except Exception:
                        pass

                if parts:
                    merged = pd.concat(parts, axis=0) if len(parts) > 1 else parts[0].copy()
                    rth = _normalize_rth_bars(merged)
                    if len(rth) >= 15:
                        return rth, "1M_ALPACA_ORDERFLOW"
            except Exception as e:
                print(f"[Footprint Engine] 1m fetch warning for {sym}: {e}")

    try:
        ydf = yf.Ticker(sym).history(period="5d", interval="5m")
        rth = _normalize_rth_bars(ydf)
        if not rth.empty:
            return rth, "5M_YF_ORDERFLOW"
    except Exception:
        pass

    return pd.DataFrame(), "UNAVAILABLE"


def _decompose_sub_bar_bid_ask(
    open_p: float,
    high_p: float,
    low_p: float,
    close_p: float,
    vol: float,
    prev_close: float,
) -> Tuple[float, float]:
    """Splits a sub-bar volume into (bid_vol, ask_vol) using candle body, CLV, and tick rule."""
    v = max(0.0, float(vol or 0.0))
    if v <= 0.0:
        return 0.0, 0.0
    rng = float(high_p) - float(low_p)
    if rng > 1e-6:
        body_ratio = (float(close_p) - float(open_p)) / rng
        clv = (float(close_p) - float(low_p)) / rng
        buy_frac = 0.50 + 0.36 * body_ratio + 0.12 * (2.0 * clv - 1.0)
    else:
        if close_p > prev_close + 1e-6:
            buy_frac = 0.65
        elif close_p < prev_close - 1e-6:
            buy_frac = 0.35
        else:
            buy_frac = 0.50
    buy_frac = max(0.06, min(0.94, buy_frac))
    ask_vol = v * buy_frac
    bid_vol = v * (1.0 - buy_frac)
    return bid_vol, ask_vol


def _unfinished_anchor_reason(
    candles: List[Dict[str, Any]],
    idx: int,
    is_high: bool,
    px: float,
    step: float,
    session_high: float,
    session_low: float,
    key_levels: Optional[List[Tuple[str, float]]] = None,
) -> Optional[str]:
    """
    Filters Unfinished Auctions strictly to meaningful structural locations:
    Session High/Low, ±2-bar Swing High/Low, Stacked Imbalance Zones, or Key S/R / VA / Wall levels.
    Returns comma-joined reason string or None when mid-range noise.
    """
    if px <= 0:
        return None
    tol = max(0.02, float(step or 0.25)) * 1.15
    sess_tol = max(0.02, float(step or 0.25)) * 0.75
    reasons: List[str] = []
    n_c = len(candles)

    if is_high and session_high > 0 and abs(px - session_high) <= sess_tol:
        reasons.append("Session High")
    elif not is_high and session_low > 0 and abs(px - session_low) <= sess_tol:
        reasons.append("Session Low")

    win_lo = max(0, idx - 2)
    win_hi = min(n_c, idx + 3)
    nbrs = [candles[j] for j in range(win_lo, win_hi) if j != idx]
    if nbrs:
        if is_high:
            nbr_vals = [float(nb["high"]) for nb in nbrs]
            if px >= max(nbr_vals) - 1e-6 and any(px > v + 1e-6 for v in nbr_vals):
                reasons.append("Swing High")
        else:
            nbr_vals = [float(nb["low"]) for nb in nbrs]
            if px <= min(nbr_vals) + 1e-6 and any(px < v - 1e-6 for v in nbr_vals):
                reasons.append("Swing Low")

    for lbl, l_px in (key_levels or []):
        if l_px and abs(px - float(l_px)) <= tol:
            if lbl not in reasons:
                reasons.append(lbl)

    if not reasons:
        return None
    return " · ".join(reasons[:3])


def _detect_footprint_signals(
    candles: List[Dict[str, Any]],
    stacked_zones: List[Dict[str, Any]],
    spot: float,
    step: float = 0.25,
    session_high: float = 0.0,
    session_low: float = 0.0,
    key_levels: Optional[List[Tuple[str, float]]] = None,
) -> Tuple[List[Dict[str, Any]], str, str, str, int]:
    """Runs all 8 institutional order-flow scans plus bonus POC/auction signals."""
    signals: List[Dict[str, Any]] = []
    n_c = len(candles)
    if n_c == 0:
        return signals, "NEUTRAL", "BALANCE_WATCH", "Balanced Order-Flow Watch", 45

    vols = [max(1.0, float(c["volume"])) for c in candles]
    med_vol = float(np.median(vols))

    # 1. Stacked Buy Imbalance & 2. Stacked Sell Imbalance
    for sz in reversed(stacked_zones):
        side = sz["side"]
        is_recent = sz["candle_idx"] >= max(0, n_c - 8)
        if side == "BUY" and (sz["active"] or is_recent) and spot >= sz["low"] * 0.996:
            if not any(x["key"] == "STACKED_BUY_IMBALANCE" for x in signals):
                signals.append({
                    "key": "STACKED_BUY_IMBALANCE",
                    "label": SCAN_LABELS["STACKED_BUY_IMBALANCE"],
                    "side": "BULLISH",
                    "candle_idx": sz["candle_idx"],
                    "time_label": sz["time_label"],
                    "price": sz["low"],
                    "detail": (
                        f"{sz['count']} consecutive Ask imbalances (${sz['low']:.2f}–${sz['high']:.2f}) "
                        f"in {sz['time_label']} bar; spot holds above aggressive buyer demand zone."
                    ),
                })
        elif side == "SELL" and (sz["active"] or is_recent) and spot <= sz["high"] * 1.004:
            if not any(x["key"] == "STACKED_SELL_IMBALANCE" for x in signals):
                signals.append({
                    "key": "STACKED_SELL_IMBALANCE",
                    "label": SCAN_LABELS["STACKED_SELL_IMBALANCE"],
                    "side": "BEARISH",
                    "candle_idx": sz["candle_idx"],
                    "time_label": sz["time_label"],
                    "price": sz["high"],
                    "detail": (
                        f"{sz['count']} consecutive Bid imbalances (${sz['low']:.2f}–${sz['high']:.2f}) "
                        f"in {sz['time_label']} bar; overhead aggressive seller supply zone."
                    ),
                })

    # Recent window for local extremes
    rec_start = max(0, n_c - 8)
    rec_low_min = min(float(c["low"]) for c in candles[rec_start:])
    rec_high_max = max(float(c["high"]) for c in candles[rec_start:])

    # 3 & 4: Bullish / Bearish Absorption (last 4 candles)
    for c_i in range(max(0, n_c - 4), n_c):
        cdl = candles[c_i]
        vol_ok = cdl["volume"] >= med_vol * 1.15
        if (
            not any(x["key"] == "BULLISH_ABSORPTION" for x in signals)
            and vol_ok
            and cdl["low"] <= rec_low_min * 1.004
            and (cdl["delta"] < 0 or cdl["poc_pos_pct"] <= 38.0)
            and cdl["clv"] >= 0.55
        ):
            signals.append({
                "key": "BULLISH_ABSORPTION",
                "label": SCAN_LABELS["BULLISH_ABSORPTION"],
                "side": "BULLISH",
                "candle_idx": c_i,
                "time_label": cdl["time_label"],
                "price": cdl["low"],
                "detail": (
                    f"{cdl['time_label']} probed ${cdl['low']:.2f} on {cdl['volume'] / med_vol:.1f}x median vol "
                    f"with {cdl['delta']:+,d} delta, yet passive buyers absorbed supply to close firm ({int(cdl['clv'] * 100)}% CLV)."
                ),
            })
        if (
            not any(x["key"] == "BEARISH_ABSORPTION" for x in signals)
            and vol_ok
            and cdl["high"] >= rec_high_max * 0.996
            and (cdl["delta"] > 0 or cdl["poc_pos_pct"] >= 62.0)
            and cdl["clv"] <= 0.45
        ):
            signals.append({
                "key": "BEARISH_ABSORPTION",
                "label": SCAN_LABELS["BEARISH_ABSORPTION"],
                "side": "BEARISH",
                "candle_idx": c_i,
                "time_label": cdl["time_label"],
                "price": cdl["high"],
                "detail": (
                    f"{cdl['time_label']} pushed to ${cdl['high']:.2f} on {cdl['volume'] / med_vol:.1f}x median vol "
                    f"with {cdl['delta']:+,d} positive delta, yet passive limit offers capped rallies ({int(cdl['clv'] * 100)}% CLV)."
                ),
            })

    # 5 & 6: Bullish / Bearish Delta Divergence across last 6-10 candles
    div_start = max(0, n_c - 10)
    if n_c - div_start >= 4:
        sub_c = candles[div_start:]
        mid_k = len(sub_c) // 2
        early_half = sub_c[:mid_k]
        late_half = sub_c[mid_k:]
        if early_half and late_half:
            e_low_c = min(early_half, key=lambda x: x["low"])
            l_low_c = min(late_half, key=lambda x: x["low"])
            if l_low_c["low"] <= e_low_c["low"] * 1.0015 and (
                l_low_c["delta"] > e_low_c["delta"] or l_low_c["cum_delta"] > e_low_c["cum_delta"]
            ):
                signals.append({
                    "key": "DELTA_DIVERGENCE_BULL",
                    "label": SCAN_LABELS["DELTA_DIVERGENCE_BULL"],
                    "side": "BULLISH",
                    "candle_idx": l_low_c["candle_idx"],
                    "time_label": l_low_c["time_label"],
                    "price": l_low_c["low"],
                    "detail": (
                        f"Sweep to ${l_low_c['low']:.2f} vs prior ${e_low_c['low']:.2f} printed stronger delta "
                        f"({l_low_c['delta']:+,d} vs {e_low_c['delta']:+,d}) — aggressive selling is drying up."
                    ),
                })

            e_hi_c = max(early_half, key=lambda x: x["high"])
            l_hi_c = max(late_half, key=lambda x: x["high"])
            if l_hi_c["high"] >= e_hi_c["high"] * 0.9985 and (
                l_hi_c["delta"] < e_hi_c["delta"] or l_hi_c["cum_delta"] < e_hi_c["cum_delta"]
            ):
                signals.append({
                    "key": "DELTA_DIVERGENCE_BEAR",
                    "label": SCAN_LABELS["DELTA_DIVERGENCE_BEAR"],
                    "side": "BEARISH",
                    "candle_idx": l_hi_c["candle_idx"],
                    "time_label": l_hi_c["time_label"],
                    "price": l_hi_c["high"],
                    "detail": (
                        f"Push to ${l_hi_c['high']:.2f} vs prior ${e_hi_c['high']:.2f} failed to confirm in order flow "
                        f"(delta {l_hi_c['delta']:+,d} vs {e_hi_c['delta']:+,d}) — buying momentum exhausting."
                    ),
                })

    # 7 & 8: Trapped Sellers / Trapped Buyers Reversal (last 4 candles)
    for c_i in range(max(0, n_c - 4), n_c):
        cdl = candles[c_i]
        if (
            not any(x["key"] == "TRAPPED_SELLERS_REVERSAL" for x in signals)
            and cdl["min_delta"] < 0
            and cdl["close"] > cdl["poc_price"]
            and cdl["clv"] >= 0.62
            and cdl["bid_imb_count"] > 0
        ):
            signals.append({
                "key": "TRAPPED_SELLERS_REVERSAL",
                "label": SCAN_LABELS["TRAPPED_SELLERS_REVERSAL"],
                "side": "BULLISH",
                "candle_idx": c_i,
                "time_label": cdl["time_label"],
                "price": cdl["poc_price"],
                "detail": (
                    f"{cdl['bid_imb_count']} aggressive bid imbalances & min-delta ({cdl['min_delta']:+,d}) "
                    f"at lows were reclaimed above candle POC (${cdl['poc_price']:.2f}, {int(cdl['clv'] * 100)}% CLV)."
                ),
            })
        if (
            not any(x["key"] == "TRAPPED_BUYERS_REVERSAL" for x in signals)
            and cdl["max_delta"] > 0
            and cdl["close"] < cdl["poc_price"]
            and cdl["clv"] <= 0.38
            and cdl["ask_imb_count"] > 0
        ):
            signals.append({
                "key": "TRAPPED_BUYERS_REVERSAL",
                "label": SCAN_LABELS["TRAPPED_BUYERS_REVERSAL"],
                "side": "BEARISH",
                "candle_idx": c_i,
                "time_label": cdl["time_label"],
                "price": cdl["poc_price"],
                "detail": (
                    f"{cdl['ask_imb_count']} aggressive ask imbalances & max-delta ({cdl['max_delta']:+,d}) "
                    f"at highs got rejected below candle POC (${cdl['poc_price']:.2f}, {int(cdl['clv'] * 100)}% CLV)."
                ),
            })

    # Bonus Signals: POC Migration & Unfinished / Exhaustion Prints
    if n_c >= 4:
        p3 = [candles[k]["poc_price"] for k in range(n_c - 4, n_c)]
        if p3[3] > p3[2] > p3[1]:
            signals.append({
                "key": "POC_MIGRATION_UP",
                "label": SCAN_LABELS["POC_MIGRATION_UP"],
                "side": "BULLISH",
                "candle_idx": n_c - 1,
                "time_label": candles[-1]["time_label"],
                "price": p3[3],
                "detail": f"Consecutive candle POC migration higher (${p3[1]:.2f} → ${p3[2]:.2f} → ${p3[3]:.2f}).",
            })
        elif p3[3] < p3[2] < p3[1]:
            signals.append({
                "key": "POC_MIGRATION_DOWN",
                "label": SCAN_LABELS["POC_MIGRATION_DOWN"],
                "side": "BEARISH",
                "candle_idx": n_c - 1,
                "time_label": candles[-1]["time_label"],
                "price": p3[3],
                "detail": f"Consecutive candle POC migration lower (${p3[1]:.2f} → ${p3[2]:.2f} → ${p3[3]:.2f}).",
            })

    last_c = candles[-1]
    scan_start = max(0, n_c - 8)
    for u_i in range(n_c - 1, scan_start - 1, -1):
        cu = candles[u_i]
        if cu.get("unfinished_high") and not any(x["key"] == "UNFINISHED_AUCTION_HIGH" for x in signals):
            anchor = _unfinished_anchor_reason(
                candles, u_i, True, float(cu["high"]), step, session_high, session_low, key_levels
            )
            if anchor:
                signals.append({
                    "key": "UNFINISHED_AUCTION_HIGH",
                    "label": SCAN_LABELS["UNFINISHED_AUCTION_HIGH"],
                    "side": "INFO",
                    "candle_idx": cu["candle_idx"],
                    "time_label": cu["time_label"],
                    "price": cu["high"],
                    "anchor": anchor,
                    "detail": (
                        f"Structural Unfinished High at ${cu['high']:.2f} ({cu['time_label']} · {anchor}) "
                        "— two-way liquidity left at resistance/swing extreme often acts as a revisit magnet."
                    ),
                })
        if cu.get("unfinished_low") and not any(x["key"] == "UNFINISHED_AUCTION_LOW" for x in signals):
            anchor = _unfinished_anchor_reason(
                candles, u_i, False, float(cu["low"]), step, session_high, session_low, key_levels
            )
            if anchor:
                signals.append({
                    "key": "UNFINISHED_AUCTION_LOW",
                    "label": SCAN_LABELS["UNFINISHED_AUCTION_LOW"],
                    "side": "INFO",
                    "candle_idx": cu["candle_idx"],
                    "time_label": cu["time_label"],
                    "price": cu["low"],
                    "anchor": anchor,
                    "detail": (
                        f"Structural Unfinished Low at ${cu['low']:.2f} ({cu['time_label']} · {anchor}) "
                        "— two-way liquidity left at support/swing extreme remains a magnet for retest."
                    ),
                })
    if last_c.get("exhaustion_high") or last_c.get("exhaustion_low"):
        ex_side = "BEARISH" if last_c.get("exhaustion_high") else "BULLISH"
        ex_px = last_c["high"] if last_c.get("exhaustion_high") else last_c["low"]
        signals.append({
            "key": "EXHAUSTION_PRINT",
            "label": SCAN_LABELS["EXHAUSTION_PRINT"],
            "side": ex_side,
            "candle_idx": last_c["candle_idx"],
            "time_label": last_c["time_label"],
            "price": ex_px,
            "detail": f"Volume dried up sharply at ${ex_px:.2f} extreme ({last_c['time_label']}) — exhaustion print.",
        })

    # Conviction scoring (0-100)
    bull_sig_pts = 0
    bear_sig_pts = 0
    for sg in signals:
        k = sg["key"]
        w = 18 if k in ("STACKED_BUY_IMBALANCE", "TRAPPED_SELLERS_REVERSAL", "BULLISH_ABSORPTION") else (
            14 if k == "DELTA_DIVERGENCE_BULL" else (
                8 if k == "POC_MIGRATION_UP" else 0
            )
        )
        bw = 18 if k in ("STACKED_SELL_IMBALANCE", "TRAPPED_BUYERS_REVERSAL", "BEARISH_ABSORPTION") else (
            14 if k == "DELTA_DIVERGENCE_BEAR" else (
                8 if k == "POC_MIGRATION_DOWN" else 0
            )
        )
        bull_sig_pts += w
        bear_sig_pts += bw

    net_sig_edge = bull_sig_pts - bear_sig_pts
    total_vol = sum(float(c["volume"]) for c in candles)
    net_delta = sum(float(c["delta"]) for c in candles)
    sess_delta_pct = (net_delta / max(1.0, total_vol)) * 100.0
    cvd_trend = 0.0
    if len(candles) >= 4:
        early_cvd = float(candles[len(candles) // 2]["cum_delta"])
        last_cvd = float(candles[-1]["cum_delta"])
        cvd_trend = (last_cvd - early_cvd) / max(1.0, total_vol) * 100.0

    # Order-flow bias & score
    if net_sig_edge > 6 or (net_sig_edge >= 0 and sess_delta_pct >= 4.0 and cvd_trend >= 1.5):
        bias = "BULLISH"
        raw_score = 52.0 + min(34.0, bull_sig_pts * 0.95) + min(14.0, max(0.0, sess_delta_pct * 0.8 + cvd_trend * 1.2))
    elif net_sig_edge < -6 or (net_sig_edge <= 0 and sess_delta_pct <= -4.0 and cvd_trend <= -1.5):
        bias = "BEARISH"
        raw_score = 48.0 + min(34.0, bear_sig_pts * 0.95) + min(14.0, max(0.0, abs(sess_delta_pct) * 0.7))
    else:
        bias = "NEUTRAL"
        raw_score = 44.0 + min(22.0, (bull_sig_pts + bear_sig_pts) * 0.6)

    score = int(round(max(20.0, min(98.0, raw_score))))
    if signals:
        # Prefer primary action scan over informational tags
        priority_order = [
            "STACKED_BUY_IMBALANCE", "TRAPPED_SELLERS_REVERSAL", "BULLISH_ABSORPTION", "DELTA_DIVERGENCE_BULL",
            "STACKED_SELL_IMBALANCE", "TRAPPED_BUYERS_REVERSAL", "BEARISH_ABSORPTION", "DELTA_DIVERGENCE_BEAR",
            "POC_MIGRATION_UP", "POC_MIGRATION_DOWN", "EXHAUSTION_PRINT",
            "UNFINISHED_AUCTION_HIGH", "UNFINISHED_AUCTION_LOW",
        ]
        by_key = {s["key"]: s for s in signals}
        primary = next((by_key[k] for k in priority_order if k in by_key), signals[0])
        primary_key = primary["key"]
        primary_label = primary["label"]
    else:
        primary_key = "BALANCED_FLOW"
        primary_label = "Balanced Order Flow"

    return signals, bias, primary_key, primary_label, score


def build_footprint_chart(
    sub_df: pd.DataFrame,
    daily_atr20: float,
    timeframe: str = "15m",
    tick_mult: float = 1.0,
    imbalance_ratio: float = 3.0,
    data_source: str = "1M_ALPACA_ORDERFLOW",
    max_candles: Optional[int] = None,
    extra_levels: Optional[List[Tuple[str, float]]] = None,
) -> Optional[Dict[str, Any]]:
    """Builds an ATR-binned institutional Footprint chart payload from intraday sub-bars."""
    if sub_df is None or sub_df.empty:
        return None

    rth = sub_df.between_time("09:30", "15:59").sort_index()
    if rth.empty:
        return None

    tf_min = TF_MINUTES.get(timeframe, 15)
    tf_label = "1H" if tf_min == 60 else f"{tf_min}m"
    full_day_bars = int(math.ceil(390.0 / max(1, tf_min)))
    eff_max_candles = int(max_candles) if max_candles is not None else max(full_day_bars, 26)
    unique_dates = sorted(set(rth.index.date))
    if not unique_dates:
        return None

    latest_rows = rth[rth.index.date == unique_dates[-1]]
    est_today_buckets = len(
        set((max(0, (ts.hour * 60 + ts.minute) - (9 * 60 + 30)) // tf_min) for ts in latest_rows.index)
    )
    if tf_min >= 60:
        sessions_keep = min(len(unique_dates), 3 if est_today_buckets < 5 else 2)
    else:
        sessions_keep = min(len(unique_dates), 2 if est_today_buckets < 8 else 1)
    sel_dates = unique_dates[-sessions_keep:]
    sess_sub = rth[pd.Index(rth.index.date).isin(sel_dates)].copy()
    if sess_sub.empty:
        return None

    # Pre-decompose each sub-bar into Bid / Ask volume chronologically
    opens = sess_sub["Open"].astype(float).to_numpy()
    highs = sess_sub["High"].astype(float).to_numpy()
    lows = sess_sub["Low"].astype(float).to_numpy()
    closes = sess_sub["Close"].astype(float).to_numpy()
    vols = np.maximum(0.0, sess_sub["Volume"].astype(float).to_numpy())
    ts_idx = sess_sub.index

    bid_arr = np.zeros(len(sess_sub), dtype=float)
    ask_arr = np.zeros(len(sess_sub), dtype=float)
    prev_c = float(opens[0])
    for i in range(len(sess_sub)):
        bv, av = _decompose_sub_bar_bid_ask(opens[i], highs[i], lows[i], closes[i], vols[i], prev_c)
        bid_arr[i] = bv
        ask_arr[i] = av
        prev_c = float(closes[i])

    # Group into timeframe buckets aligned to RTH 09:30 ET open
    bucket_map: Dict[pd.Timestamp, List[int]] = {}
    for i, ts in enumerate(ts_idx):
        mins_since_open = max(0, (ts.hour * 60 + ts.minute) - (9 * 60 + 30))
        b_idx = mins_since_open // tf_min
        b_mins = 9 * 60 + 30 + b_idx * tf_min
        b_ts = ts.normalize() + pd.Timedelta(minutes=b_mins)
        bucket_map.setdefault(b_ts, []).append(i)

    bucket_keys = sorted(bucket_map.keys())[-eff_max_candles:]
    if not bucket_keys:
        return None

    # Scope price grid cleanly across the visible footprint window
    vis_indices = [i for bk in bucket_keys for i in bucket_map[bk]]
    win_low = float(np.min(lows[vis_indices]))
    win_high = float(np.max(highs[vis_indices]))
    spot = float(closes[vis_indices[-1]])
    span = max(0.02, win_high - win_low)

    step, tick_basis = _compute_adaptive_tpo_step(
        price=spot,
        daily_atr20=daily_atr20,
        span=span,
        mode="SESSION",
        tick_mult=tick_mult,
    )
    prices_asc = _build_clean_price_grid(win_low, win_high, step)
    n_rows = len(prices_asc)
    if n_rows < 2:
        return None
    prices_desc = list(reversed(prices_asc))

    # Build Session VWAP on latest date in window
    latest_d = sel_dates[-1]
    latest_mask = [i for i in vis_indices if ts_idx[i].date() == latest_d]
    session_vwap: Optional[float] = None
    if latest_mask:
        tp_l = (highs[latest_mask] + lows[latest_mask] + closes[latest_mask]) / 3.0
        v_l = vols[latest_mask]
        if np.sum(v_l) > 0:
            session_vwap = round(float(np.sum(tp_l * v_l) / np.sum(v_l)), 2)

    candles_out: List[Dict[str, Any]] = []
    stacked_zones: List[Dict[str, Any]] = []
    sess_bid = np.zeros(n_rows, dtype=float)
    sess_ask = np.zeros(n_rows, dtype=float)
    cum_delta = 0.0
    imb_ratio = max(2.0, min(5.0, float(imbalance_ratio or 3.0)))

    for c_i, bk in enumerate(bucket_keys):
        idxs = bucket_map[bk]
        c_open = float(opens[idxs[0]])
        c_high = float(np.max(highs[idxs]))
        c_low = float(np.min(lows[idxs]))
        c_close = float(closes[idxs[-1]])
        c_rng = max(1e-6, c_high - c_low)
        c_clv = max(0.0, min(1.0, (c_close - c_low) / c_rng))

        row_bid = np.zeros(n_rows, dtype=float)
        row_ask = np.zeros(n_rows, dtype=float)
        sub_cum_d = 0.0
        c_max_d = 0.0
        c_min_d = 0.0

        for si in idxs:
            sb_hi = float(highs[si])
            sb_lo = float(lows[si])
            sb_op = float(opens[si])
            sb_cl = float(closes[si])
            sb_b = float(bid_arr[si])
            sb_a = float(ask_arr[si])
            sub_cum_d += (sb_a - sb_b)
            c_max_d = max(c_max_d, sub_cum_d)
            c_min_d = min(c_min_d, sub_cum_d)

            body_lo = min(sb_op, sb_cl)
            body_hi = max(sb_op, sb_cl)
            hit_rows = [r for r in range(n_rows) if (sb_lo - step * 0.501) <= prices_asc[r] <= (sb_hi + step * 0.501)]
            if not hit_rows:
                hit_rows = [min(range(n_rows), key=lambda r: abs(prices_asc[r] - sb_cl))]

            wts = np.array(
                [1.6 if (body_lo - step * 0.25) <= prices_asc[r] <= (body_hi + step * 0.25) else 1.0 for r in hit_rows],
                dtype=float,
            )
            wt_sum = float(np.sum(wts))
            for idx_w, r in enumerate(hit_rows):
                frac = float(wts[idx_w]) / max(1e-9, wt_sum)
                row_bid[r] += sb_b * frac
                row_ask[r] += sb_a * frac

        sess_bid += row_bid
        sess_ask += row_ask
        row_tot = row_bid + row_ask
        c_vol = float(np.sum(row_tot))
        c_ask = float(np.sum(row_ask))
        c_bid = float(np.sum(row_bid))
        c_delta = c_ask - c_bid
        c_delta_pct = round((c_delta / max(1.0, c_vol)) * 100.0, 1)
        cum_delta += c_delta

        poc_asc = int(np.argmax(row_tot)) if c_vol > 0 else min(range(n_rows), key=lambda r: abs(prices_asc[r] - c_close))
        poc_price = round(float(prices_asc[poc_asc]), 2)
        touched_asc = [r for r in range(n_rows) if row_tot[r] > 0]
        if not touched_asc:
            touched_asc = [poc_asc]
        bot_r, top_r = min(touched_asc), max(touched_asc)
        poc_pos_pct = round(((poc_price - c_low) / c_rng) * 100.0, 1) if c_rng > 1e-6 else 50.0

        # Diagonal Buy (Ask) and Sell (Bid) imbalances
        min_cell_vol = max(120.0, (c_vol / max(3, len(touched_asc))) * 0.22)
        buy_imb_set = set()
        sell_imb_set = set()
        for r in touched_asc:
            if r > bot_r and row_ask[r] >= min_cell_vol and row_ask[r] >= max(1.0, row_bid[r - 1]) * imb_ratio:
                buy_imb_set.add(r)
            if r < top_r and row_bid[r] >= min_cell_vol and row_bid[r] >= max(1.0, row_ask[r + 1]) * imb_ratio:
                sell_imb_set.add(r)

        # Stacked Imbalances (>= 3 consecutive diagonal levels)
        stacked_buy_set = set()
        run_b: List[int] = []
        for r in range(bot_r, top_r + 2):
            if r in buy_imb_set:
                run_b.append(r)
            else:
                if len(run_b) >= 3:
                    stacked_buy_set.update(run_b)
                    stacked_zones.append({
                        "side": "BUY",
                        "low": round(float(prices_asc[run_b[0]]), 2),
                        "high": round(float(prices_asc[run_b[-1]]), 2),
                        "candle_idx": c_i,
                        "time_label": bk.strftime("%H:%M"),
                        "count": len(run_b),
                        "active": True,
                    })
                run_b = []

        stacked_sell_set = set()
        run_s: List[int] = []
        for r in range(bot_r, top_r + 2):
            if r in sell_imb_set:
                run_s.append(r)
            else:
                if len(run_s) >= 3:
                    stacked_sell_set.update(run_s)
                    stacked_zones.append({
                        "side": "SELL",
                        "low": round(float(prices_asc[run_s[0]]), 2),
                        "high": round(float(prices_asc[run_s[-1]]), 2),
                        "candle_idx": c_i,
                        "time_label": bk.strftime("%H:%M"),
                        "count": len(run_s),
                        "active": True,
                    })
                run_s = []

        # Extreme unfinished / exhaustion checks
        mean_bin_v = c_vol / max(1, len(touched_asc))
        top_b, top_a, top_t = float(row_bid[top_r]), float(row_ask[top_r]), float(row_tot[top_r])
        bot_b, bot_a, bot_t = float(row_bid[bot_r]), float(row_ask[bot_r]), float(row_tot[bot_r])
        unfinished_high = bool(top_t > 0 and top_b > 0 and top_a > 0 and (min(top_b, top_a) / top_t) >= 0.18)
        unfinished_low = bool(bot_t > 0 and bot_b > 0 and bot_a > 0 and (min(bot_b, bot_a) / bot_t) >= 0.18)
        exhaustion_high = bool(len(touched_asc) >= 4 and top_t <= mean_bin_v * 0.25)
        exhaustion_low = bool(len(touched_asc) >= 4 and bot_t <= mean_bin_v * 0.25)

        max_row_tot = max(1.0, float(np.max(row_tot)))
        # Emit cells aligned top-to-bottom descending
        cells_desc: List[Optional[Dict[str, Any]]] = []
        body_lo_c, body_hi_c = min(c_open, c_close), max(c_open, c_close)
        for r in range(n_rows - 1, -1, -1):
            t_v = float(row_tot[r])
            if t_v <= 0.0:
                cells_desc.append(None)
                continue
            b_v = float(row_bid[r])
            a_v = float(row_ask[r])
            d_v = a_v - b_v
            p_px = float(prices_asc[r])
            cells_desc.append({
                "bid": int(round(b_v)),
                "ask": int(round(a_v)),
                "total": int(round(t_v)),
                "delta": int(round(d_v)),
                "vol_rel": round(t_v / max_row_tot, 3),
                "is_poc": bool(r == poc_asc),
                "in_body": bool((body_lo_c - step * 0.35) <= p_px <= (body_hi_c + step * 0.35)),
                "buy_imb": bool(r in buy_imb_set),
                "sell_imb": bool(r in sell_imb_set),
                "stacked_buy": bool(r in stacked_buy_set),
                "stacked_sell": bool(r in stacked_sell_set),
            })

        candles_out.append({
            "candle_idx": c_i,
            "time_label": bk.strftime("%H:%M") if sessions_keep == 1 else bk.strftime("%m-%d %H:%M"),
            "date": str(bk.date()),
            "open": round(c_open, 2),
            "high": round(c_high, 2),
            "low": round(c_low, 2),
            "close": round(c_close, 2),
            "volume": int(round(c_vol)),
            "bid_vol": int(round(c_bid)),
            "ask_vol": int(round(c_ask)),
            "delta": int(round(c_delta)),
            "delta_pct": c_delta_pct,
            "cum_delta": int(round(cum_delta)),
            "max_delta": int(round(c_max_d)),
            "min_delta": int(round(c_min_d)),
            "poc_price": poc_price,
            "poc_row_idx": int((n_rows - 1) - poc_asc),
            "poc_pos_pct": poc_pos_pct,
            "clv": round(c_clv, 3),
            "buy_imb_count": len(buy_imb_set),
            "bid_imb_count": len(sell_imb_set),
            "ask_imb_count": len(buy_imb_set),
            "has_stacked_buy": len(stacked_buy_set) >= 3,
            "has_stacked_sell": len(stacked_sell_set) >= 3,
            "unfinished_high": unfinished_high,
            "unfinished_low": unfinished_low,
            "exhaustion_high": exhaustion_high,
            "exhaustion_low": exhaustion_low,
            "cells": cells_desc,
        })

    # Update stacked zone active/tested status based on subsequent closes
    for sz in stacked_zones:
        ci0 = sz["candle_idx"]
        for later_c in candles_out[ci0 + 1:]:
            if sz["side"] == "BUY" and later_c["close"] < sz["low"] - step * 0.25:
                sz["active"] = False
                break
            if sz["side"] == "SELL" and later_c["close"] > sz["high"] + step * 0.25:
                sz["active"] = False
                break

    # Session Volume & Delta Profile rail (70% Value Area)
    sess_tot = sess_bid + sess_ask
    total_sess_vol = float(np.sum(sess_tot))
    vpoc_asc = int(np.argmax(sess_tot)) if total_sess_vol > 0 else 0
    va_target = total_sess_vol * 0.70
    lo_i = hi_i = vpoc_asc
    acc = float(sess_tot[vpoc_asc])
    while acc < va_target and (lo_i > 0 or hi_i < n_rows - 1):
        v_lo = float(sess_tot[lo_i - 1]) if lo_i > 0 else -1.0
        v_hi = float(sess_tot[hi_i + 1]) if hi_i < n_rows - 1 else -1.0
        if v_hi >= v_lo:
            hi_i += 1
            acc += max(0.0, v_hi)
        else:
            lo_i -= 1
            acc += max(0.0, v_lo)

    session_vpoc = round(float(prices_asc[vpoc_asc]), 2)
    session_vah = round(float(prices_asc[hi_i]), 2)
    session_val = round(float(prices_asc[lo_i]), 2)
    max_sess_row = max(1.0, float(np.max(sess_tot)))

    session_profile: List[Dict[str, Any]] = []
    for r in range(n_rows - 1, -1, -1):
        tv = float(sess_tot[r])
        bv = float(sess_bid[r])
        av = float(sess_ask[r])
        dv = av - bv
        p_px = float(prices_asc[r])
        session_profile.append({
            "price": round(p_px, 2),
            "total_vol": int(round(tv)),
            "bid_vol": int(round(bv)),
            "ask_vol": int(round(av)),
            "delta": int(round(dv)),
            "vol_pct": round((tv / max(1.0, total_sess_vol)) * 100.0, 2),
            "vol_rel": round(tv / max_sess_row, 3),
            "in_va": bool(lo_i <= r <= hi_i),
            "is_vpoc": bool(r == vpoc_asc),
            "is_vwap": bool(session_vwap is not None and abs(p_px - session_vwap) <= step * 0.52),
        })

    struct_key_levels: List[Tuple[str, float]] = [
        ("Session VAH", session_vah),
        ("Session VPOC", session_vpoc),
        ("Session VAL", session_val),
    ]
    if session_vwap:
        struct_key_levels.append(("Session VWAP", float(session_vwap)))
    for sz in stacked_zones:
        if sz.get("active", True):
            tag = "Stacked Buy Zone" if sz.get("side") == "BUY" else "Stacked Sell Zone"
            struct_key_levels.append((tag, float(sz["low"])))
            struct_key_levels.append((tag, float(sz["high"])))
    if extra_levels:
        struct_key_levels.extend(extra_levels)

    signals, bias, primary_key, primary_label, of_score = _detect_footprint_signals(
        candles_out,
        stacked_zones,
        spot,
        step=step,
        session_high=win_high,
        session_low=win_low,
        key_levels=struct_key_levels,
    )

    cluster_icebergs: List[Dict[str, Any]] = []
    if detect_footprint_cluster_icebergs is not None:
        try:
            cluster_icebergs, ice_signals = detect_footprint_cluster_icebergs(
                candles=candles_out,
                prices_desc=prices_desc,
                step=step,
                session_vwap=session_vwap,
                session_vpoc=session_vpoc,
                key_levels=struct_key_levels,
            )
            if ice_signals:
                signals.extend(ice_signals)
                if any(isig.get("side") == bias for isig in ice_signals):
                    of_score = min(99, int(of_score) + 4)
        except Exception:
            cluster_icebergs = []

    total_ask = float(np.sum(sess_ask))
    total_bid = float(np.sum(sess_bid))
    net_delta = total_ask - total_bid
    net_delta_pct = round((net_delta / max(1.0, total_sess_vol)) * 100.0, 2)

    cvd_series = [
        {"time": c["time_label"], "cvd": c["cum_delta"], "delta": c["delta"], "close": c["close"]}
        for c in candles_out
    ]
    cvd_slope = "UP" if (len(candles_out) >= 3 and candles_out[-1]["cum_delta"] > candles_out[max(0, len(candles_out) // 2)]["cum_delta"]) else (
        "DOWN" if (len(candles_out) >= 3 and candles_out[-1]["cum_delta"] < candles_out[max(0, len(candles_out) // 2)]["cum_delta"]) else "FLAT"
    )

    # Live Forming-Bar & Tape Velocity Telemetry
    last_cdl = candles_out[-1]
    now_et_cur = dt.datetime.now(ET_TZ)
    is_today_bar = (str(latest_d) == str(now_et_cur.date()))
    is_forming_bar = False
    elapsed_min = float(tf_min)
    if is_today_bar and last_cdl.get("time_label"):
        try:
            t_parts = str(last_cdl["time_label"]).split(":")
            bh = int(t_parts[0])
            bm = int(t_parts[1])
            bar_start_min = bh * 60 + bm
            now_min = now_et_cur.hour * 60 + now_et_cur.minute + (now_et_cur.second / 60.0)
            if bar_start_min <= now_min < (bar_start_min + tf_min):
                is_forming_bar = True
                elapsed_min = max(0.5, min(float(tf_min), now_min - bar_start_min))
        except Exception:
            pass
    remaining_min = round(max(0.0, float(tf_min) - elapsed_min), 1) if is_forming_bar else 0.0
    bar_progress_pct = round(min(100.0, max(3.0, (elapsed_min / max(1.0, float(tf_min))) * 100.0)), 1) if is_forming_bar else 100.0
    buy_pressure_pct = round((total_ask / max(1.0, total_sess_vol)) * 100.0, 1)
    mean_bar_vol = float(np.mean([max(1.0, c["volume"]) for c in candles_out])) if candles_out else 1.0
    last_bar_rvol = round(float(last_cdl["volume"]) / max(1.0, mean_bar_vol), 2)
    delta_per_min = round(float(last_cdl["delta"]) / max(0.5, elapsed_min), 1)
    delta_accel = "BALANCED"
    if len(candles_out) >= 4:
        recent_avg_d = (candles_out[-1]["delta"] + candles_out[-2]["delta"]) / 2.0
        prior_avg_d = (candles_out[-3]["delta"] + candles_out[-4]["delta"]) / 2.0
        if recent_avg_d > prior_avg_d + max(50.0, mean_bar_vol * 0.03):
            delta_accel = "ACCELERATING_BUY"
        elif recent_avg_d < prior_avg_d - max(50.0, mean_bar_vol * 0.03):
            delta_accel = "ACCELERATING_SELL"
    if net_delta_pct >= 6.0 and spot >= session_vpoc:
        auction_control = "INITIATIVE_BUYING"
    elif net_delta_pct <= -6.0 and spot <= session_vpoc:
        auction_control = "INITIATIVE_SELLING"
    else:
        auction_control = "RESPONSIVE_ROTATION"

    live_bar_telemetry = {
        "tf_min": tf_min,
        "is_forming_bar": is_forming_bar,
        "elapsed_min": round(elapsed_min, 1),
        "remaining_min": remaining_min,
        "bar_progress_pct": bar_progress_pct,
        "buy_pressure_pct": buy_pressure_pct,
        "delta_per_min": delta_per_min,
        "last_bar_rvol": last_bar_rvol,
        "delta_accel": delta_accel,
        "auction_control": auction_control,
    }

    # Order-Flow Execution Trade Plan
    atr_step = max(step * 2.5, float(daily_atr20 or spot * 0.015) * 0.35)
    if bias == "BEARISH":
        active_sell = [sz for sz in stacked_zones if sz["side"] == "SELL"]
        res_lvl = active_sell[-1]["high"] if active_sell else max(session_vah, candles_out[-1]["high"])
        entry_lo = round(spot * 0.997, 2)
        entry_hi = round(max(spot, min(res_lvl, spot * 1.01)), 2)
        entry_lo, entry_hi = min(entry_lo, entry_hi), max(entry_lo, entry_hi)
        stop_p = round(max(res_lvl + step, spot + atr_step), 2)
        risk = max(0.01, stop_p - spot)
        t1_p = round(min(session_val if session_val < spot * 0.992 else spot - risk * 1.8, spot - risk * 1.8), 2)
        t2_p = round(spot - risk * 3.0, 2)
        rr = round(max(0.1, (spot - t1_p) / risk), 2)
        thesis = (
            f"{primary_label}: Net Delta {int(round(net_delta)):+,d} ({net_delta_pct:+.1f}%), "
            f"CVD {cvd_slope}, Session VPOC ${session_vpoc:.2f}, Bin ${step:.2f}."
        )
    else:
        active_buy = [sz for sz in stacked_zones if sz["side"] == "BUY"]
        sup_lvl = active_buy[-1]["low"] if active_buy else min(session_val, candles_out[-1]["low"])
        entry_lo = round(max(sup_lvl, spot * 0.992), 2)
        entry_hi = round(spot * 1.003, 2)
        entry_lo, entry_hi = min(entry_lo, entry_hi), max(entry_lo, entry_hi)
        stop_p = round(min(sup_lvl - step, spot - atr_step), 2)
        risk = max(0.01, spot - stop_p)
        t1_p = round(max(session_vah if session_vah > spot * 1.008 else spot + risk * 1.8, spot + risk * 1.8), 2)
        t2_p = round(spot + risk * 3.0, 2)
        rr = round(max(0.1, (t1_p - spot) / risk), 2)
        thesis = (
            f"{primary_label}: Net Delta {int(round(net_delta)):+,d} ({net_delta_pct:+.1f}%), "
            f"CVD {cvd_slope}, Session VPOC ${session_vpoc:.2f}, Bin ${step:.2f}."
        )

    return {
        "session_date": str(latest_d),
        "timeframe": tf_label,
        "data_source": data_source,
        "spot_price": round(spot, 2),
        "open_price": round(candles_out[0]["open"], 2),
        "session_high": round(win_high, 2),
        "session_low": round(win_low, 2),
        "bin_size": round(step, 2),
        "bin_basis": tick_basis,
        "tick_mult": round(float(tick_mult or 1.0), 2),
        "imbalance_ratio": imb_ratio,
        "row_count": n_rows,
        "candle_count": len(candles_out),
        "session_vol": int(round(total_sess_vol)),
        "session_bid_vol": int(round(total_bid)),
        "session_ask_vol": int(round(total_ask)),
        "net_delta": int(round(net_delta)),
        "net_delta_pct": net_delta_pct,
        "cvd_final": int(round(cum_delta)),
        "cvd_slope": cvd_slope,
        "session_vpoc": session_vpoc,
        "session_vah": session_vah,
        "session_val": session_val,
        "session_vwap": session_vwap,
        "stacked_buy_count": sum(1 for sz in stacked_zones if sz["side"] == "BUY"),
        "stacked_sell_count": sum(1 for sz in stacked_zones if sz["side"] == "SELL"),
        "stacked_zones": stacked_zones[-10:],
        "of_score": of_score,
        "bias": bias,
        "primary_scan_key": primary_key,
        "primary_scan_label": primary_label,
        "signal_keys": list(dict.fromkeys(s["key"] for s in signals)),
        "signals": signals,
        "cluster_icebergs": cluster_icebergs,
        "prices_desc": prices_desc,
        "candles": candles_out,
        "session_profile": session_profile,
        "cvd_series": cvd_series,
        "live_bar_telemetry": live_bar_telemetry,
        "trade_plan": {
            "entry_zone": f"${entry_lo:.2f} – ${entry_hi:.2f}",
            "entry_low": entry_lo,
            "entry_high": entry_hi,
            "stop": stop_p,
            "target_1": t1_p,
            "target_2": t2_p,
            "risk_reward_ratio": rr,
            "thesis": thesis,
        },
    }


def _calc_daily_metrics(df: pd.DataFrame) -> Tuple[float, int, float, float]:
    """Computes (atr20, avg_vol_50, dollar_vol_m, prev_daily_close) from daily DataFrame."""
    closes = df["Close"].astype(float)
    avg_vol_50 = int(round(float(df["Volume"].rolling(50, min_periods=10).mean().iloc[-1])))
    close_last = float(closes.iloc[-1])
    prev_close = float(closes.iloc[-2]) if len(df) >= 2 else close_last
    dollar_vol_m = round((close_last * avg_vol_50) / 1e6, 1)
    tr = np.maximum(
        df["High"].values - df["Low"].values,
        np.maximum(
            np.abs(df["High"].values - np.roll(df["Close"].values, 1)),
            np.abs(df["Low"].values - np.roll(df["Close"].values, 1)),
        ),
    )
    atr20 = float(pd.Series(tr[1:] if len(tr) > 1 else tr).rolling(20, min_periods=5).mean().iloc[-1])
    atr20 = round(max(close_last * 0.005, atr20), 2)
    return atr20, avg_vol_50, dollar_vol_m, prev_close


def _load_options_gex_map() -> Tuple[Dict[str, Dict[str, Any]], Dict[str, Dict[str, Any]]]:
    """
    Loads morning/OI options baseline (`options_screener_summary_cache.json`) and
    live RTH GEX overlay (`options_rth_live_overlay.json`), indexed by uppercase ticker.
    """
    base_map: Dict[str, Dict[str, Any]] = {}
    live_map: Dict[str, Dict[str, Any]] = {}

    sum_path = os.path.join(DATA_DIR, "options_screener_summary_cache.json")
    if os.path.exists(sum_path):
        raw_sum = _read_json(sum_path) or {}
        for r in raw_sum.get("records") or []:
            if not isinstance(r, dict) or not r.get("ticker"):
                continue
            sym = str(r["ticker"]).upper().strip()
            base_map[sym] = {
                "call_wall": _sf(r.get("call_wall"), 0.0) or None,
                "put_wall": _sf(r.get("put_wall"), 0.0) or None,
                "gamma_flip": _sf(r.get("gamma_flip"), 0.0) or None,
                "max_pain": _sf(r.get("max_pain"), 0.0) or None,
                "net_gex": round(_sf(r.get("net_gex"), 0.0), 2),
                "call_vol_pct": round(_sf(r.get("call_vol_pct"), 50.0), 1) if r.get("call_vol_pct") is not None else None,
                "total_vol": _si(r.get("total_vol"), 0),
                "vol_ratio": round(_sf(r.get("vol_ratio"), 1.0), 2),
            }

    ov_path = os.path.join(DATA_DIR, "options_rth_live_overlay.json")
    if os.path.exists(ov_path):
        raw_ov = _read_json(ov_path) or {}
        by_tk = raw_ov.get("by_ticker") or {}
        if isinstance(by_tk, dict):
            for sym_k, r in by_tk.items():
                if not isinstance(r, dict):
                    continue
                sym = str(sym_k).upper().strip()
                live_map[sym] = {
                    "call_wall": _sf(r.get("call_wall"), 0.0) or None,
                    "put_wall": _sf(r.get("put_wall"), 0.0) or None,
                    "gamma_flip": _sf(r.get("gamma_flip"), 0.0) or None,
                    "max_pain": _sf(r.get("max_pain"), 0.0) or None,
                    "net_gex": round(_sf(r.get("net_gex"), 0.0), 2) if r.get("net_gex") is not None else None,
                    "call_vol_pct": round(_sf(r.get("call_vol_pct"), 50.0), 1) if r.get("call_vol_pct") is not None else None,
                    "total_vol": _si(r.get("total_vol"), 0),
                }
    return base_map, live_map


def _fetch_live_intraday_option_walls(sym: str, spot: float) -> Dict[str, Any]:
    """Pulls front-2 expiry live strike volume concentration (cached 45s) to spot where today's walls are rolling."""
    if not sym or spot <= 0 or tradier_client is None or not tradier_client.is_configured():
        return {}
    now_ts = time.time()
    hit = _WALL_CHAIN_CACHE.get(sym)
    if hit and (now_ts - hit[0]) < _WALL_CHAIN_TTL:
        return dict(hit[1])

    out: Dict[str, Any] = {}
    try:
        exps = tradier_client.get_option_expirations(sym, priority="interactive") or []
        if not exps:
            return {}
        call_vols_by_k: Dict[float, float] = {}
        put_vols_by_k: Dict[float, float] = {}
        call_oi_by_k: Dict[float, float] = {}
        put_oi_by_k: Dict[float, float] = {}
        tot_c_vol = 0.0
        tot_p_vol = 0.0

        for exp_s in exps[:2]:
            rows = tradier_client._fetch_single_expiry_chain(sym, exp_s, priority="interactive") or []
            for r in rows:
                k = _sf(r.get("strike"), 0.0)
                if k <= 0 or abs(k - spot) / spot > 0.25:
                    continue
                opt_t = str(r.get("optionType") or r.get("option_type") or "").lower().strip()
                vol = _sf(r.get("volume"), 0.0)
                oi = _sf(r.get("openInterest") or r.get("open_interest"), 0.0)
                if opt_t in ("call", "calls"):
                    call_vols_by_k[k] = call_vols_by_k.get(k, 0.0) + vol
                    call_oi_by_k[k] = call_oi_by_k.get(k, 0.0) + oi
                    tot_c_vol += vol
                elif opt_t in ("put", "puts"):
                    put_vols_by_k[k] = put_vols_by_k.get(k, 0.0) + vol
                    put_oi_by_k[k] = put_oi_by_k.get(k, 0.0) + oi
                    tot_p_vol += vol

        if tot_c_vol + tot_p_vol > 0:
            out["live_call_vol_pct"] = round((tot_c_vol / (tot_c_vol + tot_p_vol)) * 100.0, 1)
        if call_vols_by_k:
            top_c_k = max(call_vols_by_k.items(), key=lambda kv: kv[1])
            if top_c_k[1] >= 100:
                out["intraday_call_wall"] = round(float(top_c_k[0]), 2)
                out["intraday_call_wall_vol"] = int(round(top_c_k[1]))
        if put_vols_by_k:
            top_p_k = max(put_vols_by_k.items(), key=lambda kv: kv[1])
            if top_p_k[1] >= 100:
                out["intraday_put_wall"] = round(float(top_p_k[0]), 2)
                out["intraday_put_wall_vol"] = int(round(top_p_k[1]))
        if call_oi_by_k:
            out["oi_call_wall"] = round(float(max(call_oi_by_k.items(), key=lambda kv: kv[1])[0]), 2)
        if put_oi_by_k:
            out["oi_put_wall"] = round(float(max(put_oi_by_k.items(), key=lambda kv: kv[1])[0]), 2)
    except Exception:
        out = {}

    if len(_WALL_CHAIN_CACHE) > 64:
        oldest_k = min(_WALL_CHAIN_CACHE.keys(), key=lambda k: _WALL_CHAIN_CACHE[k][0])
        _WALL_CHAIN_CACHE.pop(oldest_k, None)
    _WALL_CHAIN_CACHE[sym] = (now_ts, dict(out))
    return out


def _compute_session_wall_movement(
    sym: str,
    spot: float,
    open_opts: Dict[str, Any],
    live_opts: Dict[str, Any],
    intraday_chain_opts: Optional[Dict[str, Any]] = None,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """
    Computes complete GEX Levels (`call_wall`, `put_wall`, `zero_gamma`, `max_pain`, `net_gex_m`)
    AND tracks how walls are shifting during the current session (BULLISH vs BEARISH vs PINNING).
    """
    chain_o = dict(intraday_chain_opts or {})
    now_et = dt.datetime.now(ET_TZ)
    sess_date = now_et.strftime("%Y-%m-%d")

    base_cw = open_opts.get("call_wall") or chain_o.get("oi_call_wall")
    base_pw = open_opts.get("put_wall") or chain_o.get("oi_put_wall")
    base_gf = open_opts.get("gamma_flip")
    base_mp = open_opts.get("max_pain")
    base_gex = _sf(open_opts.get("net_gex"), 0.0) if open_opts.get("net_gex") is not None else None

    cur_cw = live_opts.get("call_wall") or base_cw
    cur_pw = live_opts.get("put_wall") or base_pw
    cur_gf = live_opts.get("gamma_flip") or base_gf
    cur_mp = live_opts.get("max_pain") or base_mp
    cur_gex = _sf(live_opts.get("net_gex"), 0.0) if live_opts.get("net_gex") is not None else base_gex
    call_vol_pct = chain_o.get("live_call_vol_pct") or live_opts.get("call_vol_pct") or open_opts.get("call_vol_pct")

    intra_cw = chain_o.get("intraday_call_wall")
    intra_pw = chain_o.get("intraday_put_wall")

    # Persist first observed walls of today's session to measure intraday migration
    tracker = {"session_date": sess_date, "open_by_ticker": {}}
    if os.path.exists(WALL_TRACKER_FILE):
        disk = _read_json(WALL_TRACKER_FILE) or {}
        if isinstance(disk, dict) and disk.get("session_date") == sess_date and isinstance(disk.get("open_by_ticker"), dict):
            tracker = disk

    open_rec = tracker["open_by_ticker"].get(sym)
    if not isinstance(open_rec, dict):
        open_rec = {
            "call_wall": base_cw or cur_cw,
            "put_wall": base_pw or cur_pw,
            "gamma_flip": base_gf or cur_gf,
            "max_pain": base_mp or cur_mp,
            "net_gex_m": base_gex if base_gex is not None else cur_gex,
            "recorded_at": now_et.strftime("%H:%M:%S"),
        }
        tracker["open_by_ticker"][sym] = open_rec
        _atomic_write_json(WALL_TRACKER_FILE, tracker)

    open_cw = open_rec.get("call_wall") or base_cw or cur_cw
    open_pw = open_rec.get("put_wall") or base_pw or cur_pw
    open_gf = open_rec.get("gamma_flip") or base_gf or cur_gf
    open_gex = open_rec.get("net_gex_m") if open_rec.get("net_gex_m") is not None else cur_gex

    eff_cw = intra_cw or cur_cw
    eff_pw = intra_pw or cur_pw
    cw_delta = round(float(eff_cw) - float(open_cw), 2) if (eff_cw and open_cw) else 0.0
    pw_delta = round(float(eff_pw) - float(open_pw), 2) if (eff_pw and open_pw) else 0.0
    gf_delta = round(float(cur_gf) - float(open_gf), 2) if (cur_gf and open_gf) else 0.0
    gex_delta = round(float(cur_gex) - float(open_gex), 2) if (cur_gex is not None and open_gex is not None) else 0.0

    cw_trend = "ROLLING_UP" if cw_delta >= max(0.5, spot * 0.004) else ("SLIDING_DOWN" if cw_delta <= -max(0.5, spot * 0.004) else "PINNED")
    pw_trend = "STEPPING_UP" if pw_delta >= max(0.5, spot * 0.004) else ("DROPPING_DOWN" if pw_delta <= -max(0.5, spot * 0.004) else "DEFENDING")

    spot_vs_flip_pct = round(((spot - float(cur_gf)) / max(0.01, float(cur_gf))) * 100.0, 2) if cur_gf else None
    above_zg = bool(cur_gf and spot >= float(cur_gf))
    gex_regime = "POSITIVE_GAMMA" if (cur_gex is not None and cur_gex >= 0) else ("NEGATIVE_GAMMA" if cur_gex is not None else "NEUTRAL")

    score = 0
    drivers: List[str] = []
    if cw_trend == "ROLLING_UP":
        score += 2
        drivers.append(f"Call Wall rolling UP (${open_cw:.0f} → ${eff_cw:.0f})")
    elif cw_trend == "SLIDING_DOWN":
        score -= 2
        drivers.append(f"Call Wall sliding DOWN (${open_cw:.0f} → ${eff_cw:.0f})")

    if pw_trend == "STEPPING_UP":
        score += 2
        drivers.append(f"Put Wall stepping UP (${open_pw:.0f} → ${eff_pw:.0f})")
    elif pw_trend == "DROPPING_DOWN":
        score -= 2
        drivers.append(f"Put Wall dropping LOWER (${open_pw:.0f} → ${eff_pw:.0f})")

    if cur_gf:
        if spot >= float(cur_gf):
            score += 1
            drivers.append(f"Spot > Zero γ (${cur_gf:.2f}, +{abs(spot_vs_flip_pct or 0):.1f}%) → +GEX Stability")
        else:
            score -= 1
            drivers.append(f"Spot < Zero γ (${cur_gf:.2f}, {spot_vs_flip_pct:+.1f}%) → -GEX Volatility")

    if gex_delta >= 5.0:
        score += 1
        drivers.append(f"Net GEX building (+{gex_delta:.1f}M)")
    elif gex_delta <= -5.0:
        score -= 1
        drivers.append(f"Net GEX fading ({gex_delta:.1f}M)")

    if call_vol_pct is not None:
        if float(call_vol_pct) >= 60.0:
            score += 1
            drivers.append(f"Calls {float(call_vol_pct):.0f}% of live flow")
        elif float(call_vol_pct) <= 42.0:
            score -= 1
            drivers.append(f"Puts {100.0 - float(call_vol_pct):.0f}% of live flow")

    if not drivers:
        drivers.append(f"OI Walls anchored PW ${cur_pw or '-'} / CW ${cur_cw or '-'} (MP ${cur_mp or '-'})")

    if score >= 2:
        dir_str, lbl_str = "BULLISH", "🟢 WALLS MOVING BULLISH"
    elif score <= -2:
        dir_str, lbl_str = "BEARISH", "🔴 WALLS MOVING BEARISH"
    else:
        dir_str, lbl_str = "PINNING_NEUTRAL", "🟡 WALLS PINNING / BALANCED"

    gex_levels = {
        "call_wall": round(float(cur_cw), 2) if cur_cw else None,
        "put_wall": round(float(cur_pw), 2) if cur_pw else None,
        "zero_gamma": round(float(cur_gf), 2) if cur_gf else None,
        "gamma_flip": round(float(cur_gf), 2) if cur_gf else None,
        "max_pain": round(float(cur_mp), 2) if cur_mp else None,
        "intraday_call_wall": intra_cw,
        "intraday_put_wall": intra_pw,
        "net_gex_m": round(float(cur_gex), 2) if cur_gex is not None else None,
        "gex_regime": gex_regime,
        "call_vol_pct": round(float(call_vol_pct), 1) if call_vol_pct is not None else None,
    }
    wall_movement = {
        "direction": dir_str,
        "label": lbl_str,
        "score": score,
        "call_wall_open": round(float(open_cw), 2) if open_cw else None,
        "call_wall_now": round(float(cur_cw), 2) if cur_cw else None,
        "intraday_call_wall": intra_cw,
        "call_wall_delta": cw_delta,
        "call_wall_trend": cw_trend,
        "put_wall_open": round(float(open_pw), 2) if open_pw else None,
        "put_wall_now": round(float(cur_pw), 2) if cur_pw else None,
        "intraday_put_wall": intra_pw,
        "put_wall_delta": pw_delta,
        "put_wall_trend": pw_trend,
        "zero_gamma": round(float(cur_gf), 2) if cur_gf else None,
        "gamma_flip_delta": gf_delta,
        "spot_vs_flip_pct": spot_vs_flip_pct,
        "above_zero_gamma": above_zg,
        "max_pain": round(float(cur_mp), 2) if cur_mp else None,
        "net_gex_open_m": round(float(open_gex), 2) if open_gex is not None else None,
        "net_gex_now_m": round(float(cur_gex), 2) if cur_gex is not None else None,
        "net_gex_delta_m": gex_delta,
        "gex_regime": gex_regime,
        "call_vol_pct": gex_levels["call_vol_pct"],
        "drivers": drivers[:4],
    }
    return gex_levels, wall_movement


def _classify_footprint_combat(
    fp: Dict[str, Any],
    gex_levels: Dict[str, Any],
    iceberg_res: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Classifies live Footprint Order-Flow Auction Combat:
      - HIDDEN BUYER ABSORBING SELLERS (passive bid absorbing aggressive market sells)
      - HIDDEN SELLER ABSORBING BUYERS (passive ask capping aggressive market buys)
      - AGGRESSIVE BUYERS LIFTING OFFERS (initiative lifting with expanding +Delta & price)
      - AGGRESSIVE SELLERS HITTING BIDS (initiative liquidation with expanding -Delta & price)
      - TWO-WAY BATTLE / BALANCED
    Also stamps per-candle `combat_tag` (`LIFT`, `HIT`, `ABS+`, `ABS−`) directly onto candles.
    """
    candles = fp.get("candles") or []
    spot = float(fp.get("spot_price") or 0.0)
    step = max(0.01, float(fp.get("bin_size") or 0.25))
    signals = fp.get("signals") or []
    ice = iceberg_res or fp.get("iceberg_detector") or {}
    ice_list = list(ice.get("icebergs") or []) + list(fp.get("cluster_icebergs") or [])

    if not candles:
        return {
            "state": "TWO_WAY_BATTLE",
            "bias": "NEUTRAL",
            "badge": "⚔️ TWO-WAY BATTLE",
            "headline": "Balanced Order-Flow",
            "explanation": "Insufficient intraday bars for auction combat breakdown.",
            "aggr_lift_score": 50,
            "aggr_hit_score": 50,
            "hidden_bid_absorb_score": 0,
            "hidden_ask_absorb_score": 0,
            "wall_combat_note": None,
        }

    vols = [max(1.0, float(c.get("volume") or 0.0)) for c in candles]
    med_vol = float(np.median(vols)) if vols else 1.0

    # Stamp per-candle combat badge on each candle in the cluster chart
    for cdl in candles:
        op = float(cdl.get("open") or 0.0)
        cl = float(cdl.get("close") or 0.0)
        hi = float(cdl.get("high") or cl)
        lo = float(cdl.get("low") or cl)
        rng = max(step * 0.5, hi - lo)
        clv = (cl - lo) / rng
        dv = float(cdl.get("delta") or 0.0)
        v_c = max(1.0, float(cdl.get("volume") or 1.0))
        dpct = (dv / v_c) * 100.0
        lower_wick = (min(op, cl) - lo) / rng
        upper_wick = (hi - max(op, cl)) / rng

        tag = None
        if dpct <= -8.0 and (clv >= 0.55 or lower_wick >= 0.42 or cl >= op) and v_c >= med_vol * 0.9:
            tag = "ABS+"
        elif dpct >= 8.0 and (clv <= 0.45 or upper_wick >= 0.42 or cl <= op) and v_c >= med_vol * 0.9:
            tag = "ABS−"
        elif dpct >= 10.0 and cl > op and clv >= 0.62 and v_c >= med_vol * 0.9:
            tag = "LIFT"
        elif dpct <= -10.0 and cl < op and clv <= 0.38 and v_c >= med_vol * 0.9:
            tag = "HIT"
        cdl["combat_tag"] = tag

    # Score recent window (last 4 bars + forming bar) + overall signals
    recent = candles[-min(5, len(candles)):]
    rec_vol = sum(max(1.0, float(c.get("volume") or 0.0)) for c in recent)
    rec_delta = sum(float(c.get("delta") or 0.0) for c in recent)
    rec_dpct = (rec_delta / max(1.0, rec_vol)) * 100.0
    sess_dpct = float(fp.get("net_delta_pct") or 0.0)
    cvd_slope = str(fp.get("cvd_slope") or "FLAT")

    rec_open = float(recent[0].get("open") or 0.0)
    rec_close = float(recent[-1].get("close") or spot)
    rec_hi = max(float(c.get("high") or rec_close) for c in recent)
    rec_lo = min(float(c.get("low") or rec_close) for c in recent)
    rec_clv = (rec_close - rec_lo) / max(step, rec_hi - rec_lo)
    price_up = rec_close > rec_open + step * 0.15
    price_dn = rec_close < rec_open - step * 0.15

    sb_cnt = int(fp.get("stacked_buy_count") or 0)
    ss_cnt = int(fp.get("stacked_sell_count") or 0)
    sig_keys = {str(s.get("key") or "") for s in signals}

    aggr_lift = 15.0 + max(0.0, rec_dpct * 2.2) + (15.0 if price_up and rec_clv >= 0.60 else 0.0) + (12.0 if cvd_slope == "UP" else 0.0) + min(18.0, sb_cnt * 6.0)
    aggr_hit = 15.0 + max(0.0, (-rec_dpct) * 2.2) + (15.0 if price_dn and rec_clv <= 0.40 else 0.0) + (12.0 if cvd_slope == "DOWN" else 0.0) + min(18.0, ss_cnt * 6.0)

    has_bid_ice = any(x.get("side") == "BID_ICEBERG" and x.get("is_holding") for x in ice_list)
    has_ask_ice = any(x.get("side") == "ASK_ICEBERG" and x.get("is_holding") for x in ice_list)
    recent_abs_pos = sum(1 for c in recent if c.get("combat_tag") == "ABS+")
    recent_abs_neg = sum(1 for c in recent if c.get("combat_tag") == "ABS−")

    hid_bid = 10.0 + recent_abs_pos * 18.0 + (26.0 if has_bid_ice else 0.0)
    if rec_dpct < -4.0 and rec_clv >= 0.52:
        hid_bid += min(28.0, abs(rec_dpct) * 1.8)
    if "BULLISH_ABSORPTION" in sig_keys or "TRAPPED_SELLERS_REVERSAL" in sig_keys:
        hid_bid += 18.0

    hid_ask = 10.0 + recent_abs_neg * 18.0 + (26.0 if has_ask_ice else 0.0)
    if rec_dpct > 4.0 and rec_clv <= 0.48:
        hid_ask += min(28.0, abs(rec_dpct) * 1.8)
    if "BEARISH_ABSORPTION" in sig_keys or "TRAPPED_BUYERS_REVERSAL" in sig_keys:
        hid_ask += 18.0

    scores = {
        "AGGRESSIVE_BUYERS_LIFTING": int(max(0, min(99, round(aggr_lift)))),
        "AGGRESSIVE_SELLERS_HITTING": int(max(0, min(99, round(aggr_hit)))),
        "HIDDEN_BUYER_ABSORBING": int(max(0, min(99, round(hid_bid)))),
        "HIDDEN_SELLER_ABSORBING": int(max(0, min(99, round(hid_ask)))),
    }
    top_state, top_val = max(scores.items(), key=lambda kv: kv[1])
    if top_val < 46:
        top_state = "TWO_WAY_BATTLE"

    meta_map = {
        "HIDDEN_BUYER_ABSORBING": (
            "BULLISH",
            "🧊 HIDDEN BUYER ABSORBING SELLERS",
            f"Passive buyer absorbing aggressive sells (recent Δ {rec_dpct:+.1f}%, CLV {int(rec_clv*100)}%) while price refuses to break lower.",
        ),
        "HIDDEN_SELLER_ABSORBING": (
            "BEARISH",
            "🧱 HIDDEN SELLER ABSORBING BUYERS",
            f"Passive seller soaking aggressive market buys (recent Δ {rec_dpct:+.1f}%, CLV {int(rec_clv*100)}%) — supply wall overhead.",
        ),
        "AGGRESSIVE_BUYERS_LIFTING": (
            "BULLISH",
            "🚀 AGGRESSIVE BUYERS LIFTING OFFERS",
            f"Initiative buyers sweeping offers (+{rec_dpct:.1f}% recent Δ, {sb_cnt} stacked buy zones, CVD {cvd_slope}).",
        ),
        "AGGRESSIVE_SELLERS_HITTING": (
            "BEARISH",
            "💥 AGGRESSIVE SELLERS HITTING BIDS",
            f"Initiative sellers dumping bids ({rec_dpct:+.1f}% recent Δ, {ss_cnt} stacked sell zones, CVD {cvd_slope}).",
        ),
        "TWO_WAY_BATTLE": (
            "NEUTRAL",
            "⚔️ TWO-WAY BATTLE / BALANCED",
            f"Buyers & sellers rotating near equilibrium (Sess Δ {sess_dpct:+.1f}%, Recent Δ {rec_dpct:+.1f}%).",
        ),
    }
    bias_str, badge_str, expl_str = meta_map[top_state]

    # Link combat directly to nearest GEX / Iceberg Wall
    wall_note: Optional[str] = None
    near_walls: List[Tuple[float, str, float]] = []
    for w_lbl, w_px in (
        ("Put Wall", gex_levels.get("put_wall")),
        ("Call Wall", gex_levels.get("call_wall")),
        ("Zero γ Flip", gex_levels.get("zero_gamma")),
        ("Max Pain", gex_levels.get("max_pain")),
    ):
        if w_px and spot > 0:
            dist = abs(spot - float(w_px)) / spot
            if dist <= 0.03:
                near_walls.append((dist, w_lbl, float(w_px)))
    for ic in ice_list[:2]:
        ip = _sf(ic.get("price"), 0.0)
        if ip > 0 and spot > 0:
            dist = abs(spot - ip) / spot
            if dist <= 0.015:
                near_walls.append((dist, "Bid Iceberg" if ic.get("side") == "BID_ICEBERG" else "Ask Iceberg", ip))
    if near_walls:
        near_walls.sort(key=lambda t: t[0])
        _, w_lbl, w_px = near_walls[0]
        short_act = {
            "HIDDEN_BUYER_ABSORBING": "Hidden Buyer Absorbing Sellers (Support Defense)",
            "HIDDEN_SELLER_ABSORBING": "Hidden Seller Absorbing Buyers (Ceiling Cap)",
            "AGGRESSIVE_BUYERS_LIFTING": "Aggressive Buyers Lifting Offers Through Level",
            "AGGRESSIVE_SELLERS_HITTING": "Aggressive Sellers Hitting Bids Through Level",
            "TWO_WAY_BATTLE": "Two-Way Liquidity Auction",
        }[top_state]
        wall_note = f"At {w_lbl} ${w_px:.2f}: {short_act}"

    return {
        "state": top_state,
        "bias": bias_str,
        "badge": badge_str,
        "headline": badge_str,
        "explanation": expl_str,
        "aggr_lift_score": scores["AGGRESSIVE_BUYERS_LIFTING"],
        "aggr_hit_score": scores["AGGRESSIVE_SELLERS_HITTING"],
        "hidden_bid_absorb_score": scores["HIDDEN_BUYER_ABSORBING"],
        "hidden_ask_absorb_score": scores["HIDDEN_SELLER_ABSORBING"],
        "recent_delta_pct": round(rec_dpct, 1),
        "wall_combat_note": wall_note,
    }


def _load_mp_confluence_map() -> Dict[str, Dict[str, Any]]:
    """Zero-latency lookup map from Market Profile AMT + Options GEX Summary + Live Overlay."""
    gex_base, gex_live = _load_options_gex_map()
    mp_path = os.path.join(DATA_DIR, "market_profile_screener.json")
    raw = _read_json(mp_path) or {} if os.path.exists(mp_path) else {}
    out: Dict[str, Dict[str, Any]] = {}
    for row in raw.get("stocks") or []:
        sym = str(row.get("ticker") or "").upper().strip()
        if not sym:
            continue
        lv21 = (row.get("levels_summary") or {}).get("21d") or {}
        opt = row.get("options_data") or {}
        gb = gex_base.get(sym) or {}
        gl = gex_live.get(sym) or {}
        lvns = row.get("lvns_63d") or []
        net_gex_val = gl.get("net_gex") if gl.get("net_gex") is not None else gb.get("net_gex")
        gex_reg = opt.get("gex_regime")
        if not gex_reg and net_gex_val is not None:
            gex_reg = "POSITIVE_GAMMA" if float(net_gex_val) >= 0 else "NEGATIVE_GAMMA"
        out[sym] = {
            "playbook_key": row.get("playbook_key"),
            "playbook_label": row.get("playbook_label"),
            "amt_score": _si(row.get("amt_score"), 0),
            "va_migration_state": str(row.get("va_migration_state") or "UNKNOWN"),
            "val_21d": _sf(lv21.get("val"), 0.0) or None,
            "poc_21d": _sf(lv21.get("poc"), 0.0) or None,
            "vah_21d": _sf(lv21.get("vah"), 0.0) or None,
            "call_wall": _sf(gl.get("call_wall") or opt.get("call_wall") or gb.get("call_wall"), 0.0) or None,
            "put_wall": _sf(gl.get("put_wall") or opt.get("put_wall") or gb.get("put_wall"), 0.0) or None,
            "gamma_flip": _sf(gl.get("gamma_flip") or opt.get("gamma_flip") or gb.get("gamma_flip"), 0.0) or None,
            "max_pain": _sf(gl.get("max_pain") or opt.get("max_pain") or gb.get("max_pain"), 0.0) or None,
            "net_gex": net_gex_val,
            "call_vol_pct": gl.get("call_vol_pct") if gl.get("call_vol_pct") is not None else gb.get("call_vol_pct"),
            "gex_regime": gex_reg,
            "nearest_lvn": _sf(lvns[0], 0.0) if lvns else None,
        }
    return out


def _compute_amt_of_confluence(
    fp: Dict[str, Any],
    mp_row: Optional[Dict[str, Any]],
    spot_override: Optional[float] = None,
) -> Dict[str, Any]:
    """Combines Footprint Order Flow + Market Profile AMT Value Migration + Options GEX Walls."""
    spot = float(spot_override if spot_override is not None else (fp.get("spot_price") or 0.0))
    bias = str(fp.get("bias") or "NEUTRAL")
    of_score = _si(fp.get("of_score"), 50)
    mp = dict(mp_row or {})

    levels: List[Dict[str, Any]] = []
    if fp.get("session_vwap"):
        levels.append({"label": "VWAP", "price": round(float(fp["session_vwap"]), 2), "color": "#5eead4", "kind": "VWAP"})
    if fp.get("session_vpoc"):
        levels.append({"label": "S-VPOC", "price": round(float(fp["session_vpoc"]), 2), "color": "#fbbf24", "kind": "VPOC"})
    if fp.get("session_vah"):
        levels.append({"label": "S-VAH", "price": round(float(fp["session_vah"]), 2), "color": "#38bdf8", "kind": "VAH"})
    if fp.get("session_val"):
        levels.append({"label": "S-VAL", "price": round(float(fp["session_val"]), 2), "color": "#38bdf8", "kind": "VAL"})

    if mp.get("vah_21d"):
        levels.append({"label": "21D VAH", "price": round(float(mp["vah_21d"]), 2), "color": "#a78bfa", "kind": "21D_VAH"})
    if mp.get("poc_21d"):
        levels.append({"label": "21D VPOC", "price": round(float(mp["poc_21d"]), 2), "color": "#f59e0b", "kind": "21D_POC"})
    if mp.get("val_21d"):
        levels.append({"label": "21D VAL", "price": round(float(mp["val_21d"]), 2), "color": "#818cf8", "kind": "21D_VAL"})
    if mp.get("call_wall"):
        levels.append({"label": "CALL WALL", "price": round(float(mp["call_wall"]), 2), "color": "#fb923c", "kind": "CALL_WALL"})
    if mp.get("put_wall"):
        levels.append({"label": "PUT WALL", "price": round(float(mp["put_wall"]), 2), "color": "#34d399", "kind": "PUT_WALL"})
    if mp.get("gamma_flip") or mp.get("zero_gamma"):
        zg_p = float(mp.get("gamma_flip") or mp.get("zero_gamma"))
        levels.append({"label": "ZERO γ / FLIP", "price": round(zg_p, 2), "color": "#c084fc", "kind": "ZERO_GAMMA"})
    if mp.get("max_pain"):
        levels.append({"label": "MAX PAIN", "price": round(float(mp["max_pain"]), 2), "color": "#cbd5e1", "kind": "MAX_PAIN"})

    va_state = str(mp.get("va_migration_state") or "UNKNOWN")
    pb_key = str(mp.get("playbook_key") or "")
    amt_score = _si(mp.get("amt_score"), 0)
    call_wall = mp.get("call_wall")
    put_wall = mp.get("put_wall")
    gex_regime = str(mp.get("gex_regime") or "")

    conf_pts = of_score * 0.55 + (amt_score * 0.35 if amt_score > 0 else 18.0)
    reasons: List[str] = []
    conflict = False

    if bias == "BULLISH":
        if va_state in ("MIGRATING_HIGHER", "OVERLAPPING_HIGHER"):
            conf_pts += 12.0
            reasons.append("Higher VA")
        elif va_state == "MIGRATING_LOWER":
            conf_pts -= 16.0
            conflict = True
            reasons.append("Lower VA Conflict")
        if pb_key in ("BALANCE_BREAKOUT_LVN", "VA_MIGRATION_TREND", "HVN_VAH_PULLBACK", "HVN_VAL_PULLBACK", "FAILED_AUCTION_RECLAIM"):
            conf_pts += 8.0
            reasons.append(str(mp.get("playbook_label") or pb_key))
        if put_wall and spot > 0 and 0.0 <= ((spot - put_wall) / spot) <= 0.015:
            conf_pts += 7.0
            reasons.append(f"Put Wall ${put_wall:.2f} Support")
        if call_wall and spot > 0 and abs(call_wall - spot) / spot <= 0.008 and spot <= call_wall * 1.002:
            conf_pts -= 9.0
            conflict = True
            reasons.append(f"Near Call Wall ${call_wall:.2f}")
    elif bias == "BEARISH":
        if va_state in ("MIGRATING_LOWER", "OVERLAPPING_LOWER"):
            conf_pts += 12.0
            reasons.append("Lower VA")
        elif va_state == "MIGRATING_HIGHER":
            conf_pts -= 14.0
            conflict = True
            reasons.append("Higher VA Conflict")
        if call_wall and spot > 0 and 0.0 <= ((call_wall - spot) / spot) <= 0.015:
            conf_pts += 7.0
            reasons.append(f"Call Wall ${call_wall:.2f} Supply")
        if put_wall and spot > 0 and abs(spot - put_wall) / spot <= 0.008:
            conf_pts -= 9.0
            conflict = True
            reasons.append(f"Near Put Wall ${put_wall:.2f}")
    else:
        reasons.append("Rotational Auction")

    if gex_regime == "NEGATIVE_GAMMA":
        conf_pts += 4.0
        reasons.append("Neg GEX")
    elif gex_regime == "POSITIVE_GAMMA":
        reasons.append("Pos GEX")

    conf_score = int(max(10, min(99, round(conf_pts))))
    if conflict and conf_score < 68:
        grade = "CONFLICT"
    elif conf_score >= 82 and of_score >= 70 and not conflict:
        grade = "A+"
    elif conf_score >= 68:
        grade = "A"
    elif conf_score >= 52:
        grade = "B"
    else:
        grade = "NEUTRAL"

    flow_tag = "Bullish Order Flow" if bias == "BULLISH" else "Bearish Supply Flow" if bias == "BEARISH" else "Rotational Order Flow"
    headline = f"{grade} {flow_tag}" + (f" · {' + '.join(reasons[:3])}" if reasons else "")

    return {
        "confluence_grade": grade,
        "confluence_score": conf_score,
        "confluence_headline": headline,
        "va_migration_state": va_state,
        "playbook_key": pb_key or None,
        "playbook_label": mp.get("playbook_label"),
        "amt_score": amt_score,
        "val_21d": mp.get("val_21d"),
        "poc_21d": mp.get("poc_21d"),
        "vah_21d": mp.get("vah_21d"),
        "call_wall": call_wall,
        "put_wall": put_wall,
        "zero_gamma": mp.get("gamma_flip") or mp.get("zero_gamma"),
        "gamma_flip": mp.get("gamma_flip") or mp.get("zero_gamma"),
        "max_pain": mp.get("max_pain"),
        "net_gex_m": mp.get("net_gex"),
        "gex_regime": gex_regime or None,
        "structural_levels": levels,
    }


def run_footprint_screener(
    force_refresh: bool = False,
    eod_mode: bool = False,
    max_stocks: Optional[int] = None,
) -> Dict[str, Any]:
    """Scans top liquid equities + core ETFs on ATR-binned 15m Footprint Order Flow."""
    now_et = dt.datetime.now(ET_TZ)
    is_open = bool(market_hours.is_23x5_session_open(now_et)) if market_hours else False
    ttl = CACHE_TTL_RTH if is_open else CACHE_TTL_OFF

    if not force_refresh and os.path.exists(OUT_DATA_JSON):
        cached = _read_json(OUT_DATA_JSON)
        if cached and cached.get("schema_version") == SCHEMA_VERSION:
            if (time.time() - os.path.getmtime(OUT_DATA_JSON)) < ttl:
                return cached

    t0 = time.time()
    if not os.path.exists(LAKEHOUSE_PATH):
        return {"error": "Lakehouse daily_ohlcv.parquet not found.", "stocks": []}

    limit_n = int(max_stocks) if max_stocks else (200 if eod_mode else MAX_SCAN_STOCKS)
    con = duckdb.connect()
    etf_sql = ", ".join(f"'{e}'" for e in CORE_ETFS)
    q = f"""
        WITH ranked AS (
            SELECT
                Ticker, Date, Open, High, Low, Close, Volume,
                ROW_NUMBER() OVER (PARTITION BY Ticker ORDER BY Date DESC) AS rn
            FROM '{LAKEHOUSE_PATH}'
        ),
        liq AS (
            SELECT
                Ticker,
                AVG(Volume) AS avg_vol,
                AVG(Close) AS avg_close,
                AVG(Close * Volume) AS avg_dvol
            FROM ranked
            WHERE rn <= 50
            GROUP BY Ticker
            HAVING (AVG(Volume) >= 2000000 AND AVG(Close) >= 10.0) OR Ticker IN ({etf_sql})
            ORDER BY avg_dvol DESC
            LIMIT {limit_n}
        )
        SELECT r.Ticker, r.Date, r.Open, r.High, r.Low, r.Close, r.Volume
        FROM ranked r
        INNER JOIN liq l ON r.Ticker = l.Ticker
        WHERE r.rn <= 60
        ORDER BY r.Ticker, r.Date ASC
    """
    all_df = con.execute(q).df()
    con.close()
    if all_df.empty:
        return {"error": "No liquid equities matched filters.", "stocks": []}

    all_df["Date"] = pd.to_datetime(all_df["Date"])
    live_map = _load_live_prices_map()

    daily_stats: Dict[str, Tuple[float, int, float, float]] = {}
    for sym, gdf in all_df.groupby("Ticker", sort=False):
        gdf = gdf.sort_values("Date").reset_index(drop=True)
        if len(gdf) >= 20:
            daily_stats[str(sym)] = _calc_daily_metrics(gdf)

    tickers_list = list(daily_stats.keys())
    bars_map = _fetch_bulk_intraday_bars(tickers_list, minutes=5, days_back=5)

    stocks: List[Dict[str, Any]] = []
    scan_counts: Dict[str, int] = {k: 0 for k in SCAN_LABELS.keys()}
    mp_map = _load_mp_confluence_map()
    a_plus_cnt = 0

    for sym in tickers_list:
        sub_df = bars_map.get(sym)
        if sub_df is None or sub_df.empty:
            continue
        atr20, avg_vol_50, dollar_vol_m, prev_d_close = daily_stats[sym]
        mp_row_sym = mp_map.get(sym) or {}
        sym_extra_lvls: List[Tuple[str, float]] = []
        for k_lbl, k_fld in (
            ("Call Wall", "call_wall"),
            ("Put Wall", "put_wall"),
            ("Max Pain", "max_pain"),
            ("21D VAH", "vah_21d"),
            ("21D VPOC", "poc_21d"),
            ("21D VAL", "val_21d"),
        ):
            v_lvl = _sf(mp_row_sym.get(k_fld), 0.0)
            if v_lvl > 0:
                sym_extra_lvls.append((k_lbl, v_lvl))

        fp = build_footprint_chart(
            sub_df=sub_df,
            daily_atr20=atr20,
            timeframe="15m",
            tick_mult=1.0,
            imbalance_ratio=3.0,
            data_source="5M_ALPACA_ORDERFLOW",
            max_candles=26,
            extra_levels=sym_extra_lvls,
        )
        if not fp:
            continue

        spot = float(fp["spot_price"])
        live_bar = live_map.get(sym)
        is_live = bool(live_bar and _sf(live_bar.get("price"), 0.0) > 0)
        if is_live:
            spot = round(float(live_bar["price"]), 2)
        pct_chg = round(((spot - prev_d_close) / max(0.01, prev_d_close)) * 100.0, 2)

        for sk in fp["signal_keys"]:
            if sk in scan_counts:
                scan_counts[sk] += 1

        amt_conf = _compute_amt_of_confluence(fp, mp_map.get(sym), spot_override=spot)
        if amt_conf.get("confluence_grade") == "A+":
            a_plus_cnt += 1

        stocks.append({
            "ticker": sym,
            "price": spot,
            "is_live_price": is_live,
            "pct_change": pct_chg,
            "atr20": atr20,
            "avg_daily_vol_50d": avg_vol_50,
            "dollar_vol_m": dollar_vol_m,
            "session_date": fp["session_date"],
            "timeframe": fp["timeframe"],
            "bin_size": fp["bin_size"],
            "bin_basis": fp["bin_basis"],
            "session_vol": fp["session_vol"],
            "net_delta": fp["net_delta"],
            "net_delta_pct": fp["net_delta_pct"],
            "cvd_final": fp["cvd_final"],
            "cvd_slope": fp["cvd_slope"],
            "session_vpoc": fp["session_vpoc"],
            "session_vah": fp["session_vah"],
            "session_val": fp["session_val"],
            "session_vwap": fp["session_vwap"],
            "stacked_buy_count": fp["stacked_buy_count"],
            "stacked_sell_count": fp["stacked_sell_count"],
            "iceberg_count": len(fp.get("cluster_icebergs") or []),
            "iceberg_bid_count": sum(1 for ic in (fp.get("cluster_icebergs") or []) if ic.get("side") == "BID_ICEBERG"),
            "iceberg_ask_count": sum(1 for ic in (fp.get("cluster_icebergs") or []) if ic.get("side") == "ASK_ICEBERG"),
            "iceberg_top": (fp.get("cluster_icebergs") or [None])[0],
            "of_score": fp["of_score"],
            "bias": fp["bias"],
            "primary_scan_key": fp["primary_scan_key"],
            "primary_scan_label": fp["primary_scan_label"],
            "signal_keys": fp["signal_keys"],
            "signals": fp["signals"][:5],
            "cvd_series": fp["cvd_series"],
            "trade_plan": fp["trade_plan"],
            "live_bar_telemetry": fp["live_bar_telemetry"],
            "amt_confluence": amt_conf,
        })

    stocks.sort(key=lambda x: (x["of_score"], x["stacked_buy_count"] + x["stacked_sell_count"], x["dollar_vol_m"]), reverse=True)

    total_n = max(1, len(stocks))
    pos_cvd_cnt = sum(1 for s in stocks if s["cvd_final"] > 0)
    pct_pos_cvd = round((pos_cvd_cnt / total_n) * 100.0, 1)

    if pct_pos_cvd >= 58.0:
        regime = "BUYER_INITIATED_DOMINANCE"
        regime_label = "Buyer-Initiated Order Flow (Positive CVD Dominance)"
    elif pct_pos_cvd >= 42.0:
        regime = "TWO_SIDED_ROTATIONAL_FLOW"
        regime_label = "Two-Sided Order Flow (Absorption & Selective Imbalances)"
    else:
        regime = "SELLER_INITIATED_SUPPLY"
        regime_label = "Seller-Initiated Supply (Negative CVD / Trapped Rallies)"

    payload = _sanitize_json({
        "schema_version": SCHEMA_VERSION,
        "scan_mode": "EOD_CLOSE" if eod_mode else ("LIVE_RTH" if is_open else "EOD_CACHED"),
        "last_updated": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "generation_sec": round(time.time() - t0, 2),
        "universe_count": len(stocks),
        "posture": {
            "regime": regime,
            "regime_label": regime_label,
            "pct_pos_cvd": pct_pos_cvd,
            "pos_cvd_count": pos_cvd_cnt,
            "stacked_buy_tickers": scan_counts.get("STACKED_BUY_IMBALANCE", 0),
            "stacked_sell_tickers": scan_counts.get("STACKED_SELL_IMBALANCE", 0),
            "absorption_tickers": scan_counts.get("BULLISH_ABSORPTION", 0) + scan_counts.get("BEARISH_ABSORPTION", 0),
            "iceberg_tickers": sum(1 for s in stocks if (s.get("iceberg_count") or 0) > 0),
            "iceberg_bid_tickers": scan_counts.get("ICEBERG_BID", 0),
            "iceberg_ask_tickers": scan_counts.get("ICEBERG_ASK", 0),
            "trapped_tickers": scan_counts.get("TRAPPED_SELLERS_REVERSAL", 0) + scan_counts.get("TRAPPED_BUYERS_REVERSAL", 0),
            "divergence_tickers": scan_counts.get("DELTA_DIVERGENCE_BULL", 0) + scan_counts.get("DELTA_DIVERGENCE_BEAR", 0),
            "a_plus_confluence_count": a_plus_cnt,
            "scan_counts": scan_counts,
        },
        "stocks": stocks,
    })

    _atomic_write_json(OUT_DATA_JSON, payload)
    _atomic_write_json(OUT_PUBLIC_JSON, payload)
    print(
        f"[Footprint Engine] Scanned {len(stocks)} liquid stocks (ATR-binned 15m Order Flow) in {payload['generation_sec']}s "
        f"| +CVD {pct_pos_cvd}% | StackedBuy {scan_counts['STACKED_BUY_IMBALANCE']} | AbsBull {scan_counts['BULLISH_ABSORPTION']}"
    )
    return payload


def get_detailed_stock_footprint(
    ticker: str,
    timeframe: str = "15m",
    tick_mult: float = 1.0,
    imbalance_ratio: float = 3.0,
) -> Dict[str, Any]:
    """Returns full ATR-binned Bid x Ask Footprint Cluster Chart & signals for any ticker (full RTH day on 5m & 15m)."""
    sym = str(ticker or "").upper().strip()
    if not sym:
        return {"error": "No ticker provided."}

    now_ts = time.time()
    cached = _FP_DETAIL_RAW_CACHE.get(sym)
    raw = cached[1] if (cached and (now_ts - cached[0]) < _FP_DETAIL_RAW_CACHE_TTL) else None

    if raw is None:
        df = _load_single_ticker_daily(sym, lookback_days=90)
        if df is None or len(df) < 10:
            return {"error": f"Insufficient historical data for {sym}."}

        atr20, avg_vol_50, dollar_vol_m, prev_d_close = _calc_daily_metrics(df)
        sub_df, src = _fetch_single_1m_sub_bars(sym, days_back=4)
        if sub_df is None or sub_df.empty:
            return {"error": f"Intraday sub-bars unavailable for {sym}."}

        live_map_init = _load_live_prices_map()
        lb_init = live_map_init.get(sym)
        spot_est = round(float(lb_init["price"]), 2) if (lb_init and _sf(lb_init.get("price"), 0.0) > 0) else float(df["Close"].iloc[-1])

        mp_row = _load_mp_confluence_map().get(sym) or {}
        gex_base_all, gex_live_all = _load_options_gex_map()
        gb_sym = gex_base_all.get(sym) or {}
        gl_sym = gex_live_all.get(sym) or {}
        if not mp_row.get("call_wall") or not mp_row.get("put_wall") or not mp_row.get("gamma_flip"):
            try:
                try:
                    from backend.market_profile_engine import _build_options_payload
                except Exception:
                    from market_profile_engine import _build_options_payload
                opt_det = _build_options_payload(
                    sym,
                    spot_est,
                    str(mp_row.get("va_migration_state") or "UNKNOWN"),
                    str(mp_row.get("playbook_key") or ""),
                    include_sweeps=True,
                ) or {}
                if opt_det:
                    mp_row = dict(mp_row)
                    mp_row["call_wall"] = mp_row.get("call_wall") or opt_det.get("call_wall")
                    mp_row["put_wall"] = mp_row.get("put_wall") or opt_det.get("put_wall")
                    mp_row["gamma_flip"] = mp_row.get("gamma_flip") or opt_det.get("gamma_flip")
                    mp_row["max_pain"] = mp_row.get("max_pain") or opt_det.get("max_pain")
                    mp_row["gex_regime"] = mp_row.get("gex_regime") or opt_det.get("gex_regime")
            except Exception:
                pass

        mp_row = dict(mp_row)
        mp_row["call_wall"] = mp_row.get("call_wall") or gl_sym.get("call_wall") or gb_sym.get("call_wall")
        mp_row["put_wall"] = mp_row.get("put_wall") or gl_sym.get("put_wall") or gb_sym.get("put_wall")
        mp_row["gamma_flip"] = mp_row.get("gamma_flip") or gl_sym.get("gamma_flip") or gb_sym.get("gamma_flip")
        mp_row["max_pain"] = mp_row.get("max_pain") or gl_sym.get("max_pain") or gb_sym.get("max_pain")

        det_extra_lvls: List[Tuple[str, float]] = []
        for k_lbl, k_fld in (
            ("Call Wall", "call_wall"),
            ("Put Wall", "put_wall"),
            ("Zero Gamma", "gamma_flip"),
            ("Max Pain", "max_pain"),
            ("21D VAH", "vah_21d"),
            ("21D VPOC", "poc_21d"),
            ("21D VAL", "val_21d"),
        ):
            v_lvl = _sf(mp_row.get(k_fld), 0.0)
            if v_lvl > 0:
                det_extra_lvls.append((k_lbl, v_lvl))

        raw = {
            "df": df,
            "atr20": atr20,
            "avg_vol_50": avg_vol_50,
            "dollar_vol_m": dollar_vol_m,
            "prev_d_close": prev_d_close,
            "sub_df": sub_df,
            "src": src,
            "mp_row": mp_row,
            "gb_sym": gb_sym,
            "gl_sym": gl_sym,
            "det_extra_lvls": det_extra_lvls,
        }
        if len(_FP_DETAIL_RAW_CACHE) >= 24:
            oldest_k = min(_FP_DETAIL_RAW_CACHE.keys(), key=lambda k: _FP_DETAIL_RAW_CACHE[k][0])
            _FP_DETAIL_RAW_CACHE.pop(oldest_k, None)
        _FP_DETAIL_RAW_CACHE[sym] = (now_ts, raw)

    atr20 = raw["atr20"]
    avg_vol_50 = raw["avg_vol_50"]
    dollar_vol_m = raw["dollar_vol_m"]
    prev_d_close = raw["prev_d_close"]
    sub_df = raw["sub_df"]
    src = raw["src"]
    mp_row = raw["mp_row"]
    gb_sym = raw.get("gb_sym") or {}
    gl_sym = raw.get("gl_sym") or {}
    det_extra_lvls = raw["det_extra_lvls"]

    live_map = _load_live_prices_map()
    live_bar = live_map.get(sym)

    fp = build_footprint_chart(
        sub_df=sub_df,
        daily_atr20=atr20,
        timeframe=timeframe,
        tick_mult=tick_mult,
        imbalance_ratio=imbalance_ratio,
        data_source=src,
        max_candles=None,
        extra_levels=det_extra_lvls,
    )
    if not fp:
        return {"error": f"Unable to construct footprint chart for {sym}."}

    spot = float(fp["spot_price"])
    is_live = bool(live_bar and _sf(live_bar.get("price"), 0.0) > 0)
    if is_live:
        spot = round(float(live_bar["price"]), 2)
        fp["spot_price"] = spot
    pct_chg = round(((spot - prev_d_close) / max(0.01, prev_d_close)) * 100.0, 2)

    # Reconcile Tier-2 cluster_icebergs holding status against updated live spot
    fp_step = max(0.01, _sf(fp.get("bin_size"), 0.25))
    for _ci in fp.get("cluster_icebergs") or []:
        _c_px = _sf(_ci.get("price"), 0.0)
        if _c_px <= 0:
            continue
        if _ci.get("side") == "BID_ICEBERG":
            _hold = bool(spot >= _c_px - fp_step * 0.5)
            _ci["is_holding"] = _hold
            _ci["status"] = "HOLDING" if _hold else "BROKEN"
        elif _ci.get("side") == "ASK_ICEBERG":
            _hold = bool(spot <= _c_px + fp_step * 0.5)
            _ci["is_holding"] = _hold
            _ci["status"] = "HOLDING" if _hold else "BROKEN_SQUEEZE"

    amt_conf = _compute_amt_of_confluence(fp, mp_row, spot_override=spot)
    fp["amt_confluence"] = amt_conf

    if detect_tick_icebergs is not None:
        try:
            ice_lvls = list(det_extra_lvls)
            for l_lbl, l_fld in (("Session VWAP", "session_vwap"), ("Session VPOC", "session_vpoc"), ("Session VAH", "session_vah"), ("Session VAL", "session_val")):
                lv_val = _sf(fp.get(l_fld), 0.0)
                if lv_val > 0:
                    ice_lvls.append((l_lbl, lv_val))
            fp["iceberg_detector"] = detect_tick_icebergs(
                sym, spot_hint=spot, minutes_back=15, structural_levels=ice_lvls
            )
        except Exception as _ie:
            print(f"[Footprint Engine] Iceberg X-Ray warning for {sym}: {_ie}")

    open_opts = dict(gb_sym or {})
    if not open_opts.get("call_wall"):
        open_opts["call_wall"] = mp_row.get("call_wall")
    if not open_opts.get("put_wall"):
        open_opts["put_wall"] = mp_row.get("put_wall")
    if not open_opts.get("gamma_flip"):
        open_opts["gamma_flip"] = mp_row.get("gamma_flip")
    if not open_opts.get("max_pain"):
        open_opts["max_pain"] = mp_row.get("max_pain")
    live_opts = dict(gl_sym or {})
    for k_o in ("call_wall", "put_wall", "gamma_flip", "max_pain", "net_gex"):
        if live_opts.get(k_o) is None and mp_row.get(k_o) is not None:
            live_opts[k_o] = mp_row.get(k_o)

    intraday_chain = _fetch_live_intraday_option_walls(sym, spot)
    gex_levels, wall_movement = _compute_session_wall_movement(sym, spot, open_opts, live_opts, intraday_chain)
    orderflow_combat = _classify_footprint_combat(fp, gex_levels, fp.get("iceberg_detector"))

    fp["gex_levels"] = gex_levels
    fp["wall_movement"] = wall_movement
    fp["orderflow_combat"] = orderflow_combat

    return _sanitize_json({
        "ticker": sym,
        "generated_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "summary": {
            "ticker": sym,
            "price": spot,
            "is_live_price": is_live,
            "pct_change": pct_chg,
            "atr20": atr20,
            "avg_daily_vol_50d": avg_vol_50,
            "dollar_vol_m": dollar_vol_m,
            "of_score": fp["of_score"],
            "bias": fp["bias"],
            "primary_scan_key": fp["primary_scan_key"],
            "primary_scan_label": fp["primary_scan_label"],
            "bin_size": fp["bin_size"],
            "bin_basis": fp["bin_basis"],
            "net_delta": fp["net_delta"],
            "net_delta_pct": fp["net_delta_pct"],
            "cvd_final": fp["cvd_final"],
            "cvd_slope": fp["cvd_slope"],
            "trade_plan": fp["trade_plan"],
            "live_bar_telemetry": fp["live_bar_telemetry"],
            "amt_confluence": amt_conf,
            "gex_levels": gex_levels,
            "wall_movement": wall_movement,
            "orderflow_combat": orderflow_combat,
        },
        "footprint": fp,
    })


if __name__ == "__main__":
    run_footprint_screener(force_refresh=True, eod_mode=("--eod" in sys.argv))
