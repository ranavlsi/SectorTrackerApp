"""
SPY & QQQ Live Institutional Options Flow + Technical Positioning Engine.

Provides a fast, non-blocking stale-while-revalidate snapshot combining:
- Live near-term (0DTE + next 3 expiries) signed options flow from Tradier OPRA chains
- Dealer structural levels (Call Wall, Put Wall, Gamma Flip, Max Pain, Net GEX)
- Intraday 5m technicals (Session VWAP, 30m ORH/ORL, EMA 9/21, RSI 14, ATR%, PDH/PDL)
- Synthesized Big-Money Positioning Verdict & actionable trigger playbook
- Cross-index SPY vs QQQ Alignment / Divergence summary
"""

from concurrent.futures import ThreadPoolExecutor
import datetime
import json
import math
import os
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

try:
    from zoneinfo import ZoneInfo
    _ET = ZoneInfo("America/New_York")
except Exception:
    _ET = datetime.timezone(datetime.timedelta(hours=-5))

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
LAKEHOUSE_PARQUET_PATH = os.path.join(DATA_DIR, "daily_ohlcv.parquet")
RTH_OVERLAY_PATH = os.path.join(DATA_DIR, "options_rth_live_overlay.json")
PULSE_SNAPSHOT_PATH = os.path.join(DATA_DIR, "spy_qqq_index_pulse.json")
PULSE_TAPE_PATH = os.path.join(DATA_DIR, "spy_qqq_flow_tape.json")

_PULSE_LOCK = threading.Lock()
_REFRESH_FLAG_LOCK = threading.Lock()
_REFRESH_IN_PROGRESS = False
_PULSE_CACHE: Dict[str, Any] = {"data": None, "timestamp": 0.0}
_DAILY_TECH_CACHE: Dict[str, Any] = {"parquet_mtime": -1.0, "data": {}}

SYMBOLS = ("SPY", "QQQ")


def _safe_float(val: Any, default: Optional[float] = 0.0) -> Optional[float]:
    try:
        if val is None:
            return default
        f = float(val)
        if not math.isfinite(f):
            return default
        return f
    except Exception:
        return default


def _sanitize(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: _sanitize(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sanitize(v) for v in obj]
    if isinstance(obj, float):
        if not math.isfinite(obj):
            return None
        return obj
    return obj


def _atomic_write_json(path: str, payload: Dict[str, Any]) -> None:
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = f"{path}.tmp.{os.getpid()}.{threading.get_ident()}"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(_sanitize(payload), f)
        os.replace(tmp, path)
    except Exception as e:
        print(f"[IndexPulse] atomic write warning ({path}): {e}")


def _is_market_open_et() -> Tuple[bool, datetime.datetime]:
    now_et = datetime.datetime.now(_ET)
    mins = now_et.hour * 60 + now_et.minute
    is_open = (now_et.weekday() < 5) and ((9 * 60 + 30) <= mins < (16 * 60))
    return is_open, now_et


def _load_rth_overlay_map() -> Dict[str, Dict[str, Any]]:
    if not os.path.exists(RTH_OVERLAY_PATH):
        return {}
    try:
        with open(RTH_OVERLAY_PATH, "r", encoding="utf-8") as f:
            doc = json.load(f)
        return doc.get("by_ticker") or {}
    except Exception:
        return {}


def _load_index_daily_tech() -> Dict[str, Dict[str, Any]]:
    """Loads PDH, PDL, Prev Close, SMA 20/50/200, and ATR-14 for SPY/QQQ cached by parquet mtime."""
    pq_mtime = 0.0
    if os.path.exists(LAKEHOUSE_PARQUET_PATH):
        try:
            pq_mtime = round(os.path.getmtime(LAKEHOUSE_PARQUET_PATH), 3)
        except OSError:
            pq_mtime = 0.0
    else:
        return {}

    if _DAILY_TECH_CACHE.get("parquet_mtime") == pq_mtime and _DAILY_TECH_CACHE.get("data"):
        return _DAILY_TECH_CACHE["data"]

    out: Dict[str, Dict[str, Any]] = {}
    try:
        import duckdb
        con = duckdb.connect()
        con.execute("PRAGMA threads=2")
        sql = f"""
        WITH bars AS (
            SELECT
                UPPER(Ticker) AS sym,
                Date,
                High,
                Low,
                Close,
                LAG(Close, 1) OVER (PARTITION BY Ticker ORDER BY Date) AS prev_close,
                LAG(High, 1) OVER (PARTITION BY Ticker ORDER BY Date) AS prev_high,
                LAG(Low, 1) OVER (PARTITION BY Ticker ORDER BY Date) AS prev_low
            FROM '{LAKEHOUSE_PARQUET_PATH}'
            WHERE UPPER(Ticker) IN ('SPY', 'QQQ')
              AND Date >= CURRENT_DATE - INTERVAL 360 DAY
              AND Close > 0
        ),
        tr_win AS (
            SELECT
                sym,
                Date,
                Close,
                High,
                Low,
                prev_close,
                prev_high,
                prev_low,
                GREATEST(
                    High - Low,
                    ABS(High - COALESCE(prev_close, Close)),
                    ABS(Low - COALESCE(prev_close, Close))
                ) AS tr,
                AVG(Close) OVER (PARTITION BY sym ORDER BY Date ROWS BETWEEN 19 PRECEDING AND CURRENT ROW) AS sma20,
                AVG(Close) OVER (PARTITION BY sym ORDER BY Date ROWS BETWEEN 49 PRECEDING AND CURRENT ROW) AS sma50,
                AVG(Close) OVER (PARTITION BY sym ORDER BY Date ROWS BETWEEN 199 PRECEDING AND CURRENT ROW) AS sma200
            FROM bars
        ),
        ranked AS (
            SELECT
                sym,
                strftime(CAST(Date AS DATE), '%Y-%m-%d') AS last_date,
                Close AS last_close,
                High AS last_high,
                Low AS last_low,
                prev_close,
                prev_high,
                prev_low,
                sma20,
                sma50,
                sma200,
                AVG(tr) OVER (PARTITION BY sym ORDER BY Date ROWS BETWEEN 13 PRECEDING AND CURRENT ROW) AS atr_14,
                ROW_NUMBER() OVER (PARTITION BY sym ORDER BY Date DESC) AS rn
            FROM tr_win
        )
        SELECT * FROM ranked WHERE rn = 1
        """
        df = con.execute(sql).fetchdf()
        con.close()
        today_str = datetime.datetime.now(_ET).strftime("%Y-%m-%d")
        for _, r in df.iterrows():
            sym = str(r["sym"]).upper()
            last_dt = str(r["last_date"])[:10]
            # If parquet already has today's row, use prev_high/prev_low; else last row IS yesterday.
            if last_dt == today_str:
                pdh = _safe_float(r["prev_high"], _safe_float(r["last_high"], 0.0))
                pdl = _safe_float(r["prev_low"], _safe_float(r["last_low"], 0.0))
                p_close = _safe_float(r["prev_close"], _safe_float(r["last_close"], 0.0))
            else:
                pdh = _safe_float(r["last_high"], 0.0)
                pdl = _safe_float(r["last_low"], 0.0)
                p_close = _safe_float(r["last_close"], 0.0)

            s20 = _safe_float(r["sma20"], p_close)
            s50 = _safe_float(r["sma50"], p_close)
            s200 = _safe_float(r["sma200"], p_close)
            atr14 = max(0.5, _safe_float(r["atr_14"], p_close * 0.012))

            if p_close > s50 > s200:
                d_trend = "STAGE2_UP"
            elif p_close >= s50:
                d_trend = "ABOVE_50"
            elif p_close >= s200:
                d_trend = "PULLBACK"
            else:
                d_trend = "DOWNTREND"

            out[sym] = {
                "last_date": last_dt,
                "pdh": round(pdh, 2),
                "pdl": round(pdl, 2),
                "prev_close": round(p_close, 2),
                "sma20": round(s20, 2),
                "sma50": round(s50, 2),
                "sma200": round(s200, 2),
                "atr_14": round(atr14, 2),
                "daily_trend": d_trend,
            }
        if out:
            _DAILY_TECH_CACHE["parquet_mtime"] = pq_mtime
            _DAILY_TECH_CACHE["data"] = out
    except Exception as e:
        print(f"[IndexPulse] daily tech warning: {e}")
    return out


def _compute_ema(values: List[float], period: int) -> List[float]:
    if not values:
        return []
    k = 2.0 / (period + 1.0)
    ema = [values[0]]
    for v in values[1:]:
        ema.append(v * k + ema[-1] * (1.0 - k))
    return ema


def _compute_rsi(values: List[float], period: int = 14) -> float:
    if len(values) < 3:
        return 50.0
    deltas = [values[i] - values[i - 1] for i in range(1, len(values))]
    use = deltas[-max(period, len(deltas)):]
    gains = [max(0.0, d) for d in use]
    losses = [max(0.0, -d) for d in use]
    n = min(period, len(use))
    avg_g = sum(gains[:n]) / max(1, n)
    avg_l = sum(losses[:n]) / max(1, n)
    for g, l in zip(gains[n:], losses[n:]):
        avg_g = ((avg_g * (n - 1)) + g) / n
        avg_l = ((avg_l * (n - 1)) + l) / n
    if avg_l <= 1e-9:
        return 100.0 if avg_g > 0 else 50.0
    rs = avg_g / avg_l
    return round(100.0 - (100.0 / (1.0 + rs)), 1)


def _compute_intraday_technicals(
    spot: float,
    bars_payload: Optional[Dict[str, Any]],
    daily_tech: Dict[str, Any],
) -> Dict[str, Any]:
    bars = (bars_payload or {}).get("bars") or []
    pdh = _safe_float(daily_tech.get("pdh"), 0.0) or 0.0
    pdl = _safe_float(daily_tech.get("pdl"), 0.0) or 0.0
    atr_14 = max(0.5, _safe_float(daily_tech.get("atr_14"), spot * 0.012 if spot > 0 else 5.0) or 5.0)
    sma20 = _safe_float(daily_tech.get("sma20"), spot) or spot
    sma50 = _safe_float(daily_tech.get("sma50"), spot) or spot
    sma200 = _safe_float(daily_tech.get("sma200"), spot) or spot

    if not bars:
        return {
            "session_date": (bars_payload or {}).get("session_date") or "",
            "bars_count": 0,
            "vwap": round(spot, 2),
            "vwap_dist_pct": 0.0,
            "above_vwap": True,
            "vwap_slope": "FLAT",
            "orh": round(spot, 2),
            "orl": round(spot, 2),
            "or_status": "INSIDE_OR",
            "ema_9": round(spot, 2),
            "ema_21": round(spot, 2),
            "ema_stack": "NEUTRAL",
            "rsi_14": 50.0,
            "structure": "RANGE_CHOP",
            "day_high": round(spot, 2),
            "day_low": round(spot, 2),
            "day_open": round(spot, 2),
            "atr_14": round(atr_14, 2),
            "atr_used_pct": 0.0,
            "pdh": round(pdh, 2),
            "pdl": round(pdl, 2),
            "pd_status": "INSIDE_PREV_RANGE",
            "sma20": round(sma20, 2),
            "sma50": round(sma50, 2),
            "sma200": round(sma200, 2),
            "daily_trend": daily_tech.get("daily_trend") or "NEUTRAL",
            "tech_score": 0.0,
            "tech_bias": "NEUTRAL",
            "chart_series": [],
        }

    closes = [float(b["c"]) for b in bars]
    highs = [float(b["h"]) for b in bars]
    lows = [float(b["l"]) for b in bars]
    vwaps = [float(b.get("vwap") or b["c"]) for b in bars]

    curr_price = spot if spot > 0 else closes[-1]
    vwap_now = vwaps[-1]
    vwap_dist_pct = ((curr_price - vwap_now) / max(vwap_now, 0.01)) * 100.0
    above_vwap = curr_price >= vwap_now

    if len(vwaps) >= 6:
        vwap_chg = ((vwaps[-1] - vwaps[-6]) / max(vwaps[-6], 0.01)) * 100.0
        vwap_slope = "RISING" if vwap_chg > 0.04 else ("FALLING" if vwap_chg < -0.04 else "FLAT")
    else:
        vwap_slope = "FLAT"

    # 30-Min Opening Range (first 6 five-minute bars: 09:30–10:00 ET)
    or_bars = bars[:6]
    orh = max(float(b["h"]) for b in or_bars)
    orl = min(float(b["l"]) for b in or_bars)
    if curr_price > orh:
        or_status = "ABOVE_ORH"
    elif curr_price < orl:
        or_status = "BELOW_ORL"
    else:
        or_status = "INSIDE_OR"

    ema9_list = _compute_ema(closes, 9)
    ema21_list = _compute_ema(closes, 21)
    ema9 = ema9_list[-1]
    ema21 = ema21_list[-1]
    if curr_price > ema9 > ema21:
        ema_stack = "BULLISH"
    elif curr_price < ema9 < ema21:
        ema_stack = "BEARISH"
    else:
        ema_stack = "NEUTRAL"

    rsi_14 = _compute_rsi(closes, 14)

    # Intraday market structure (compare recent half vs prior half of last 18 bars)
    win_n = min(len(bars), 18)
    if win_n >= 8:
        recent = bars[-win_n:]
        mid = len(recent) // 2
        h1, l1 = max(b["h"] for b in recent[:mid]), min(b["l"] for b in recent[:mid])
        h2, l2 = max(b["h"] for b in recent[mid:]), min(b["l"] for b in recent[mid:])
        if h2 > h1 * 1.0005 and l2 > l1 * 1.0005:
            structure = "UPTREND_HH_HL"
        elif h2 < h1 * 0.9995 and l2 < l1 * 0.9995:
            structure = "DOWNTREND_LH_LL"
        else:
            structure = "RANGE_CHOP"
    else:
        structure = "EARLY_SESSION"

    day_high = max(highs)
    day_low = min(lows)
    day_open = float(bars[0]["o"])
    atr_used_pct = round(((day_high - day_low) / max(atr_14, 0.25)) * 100.0, 1)

    if pdh > 0 and curr_price > pdh:
        pd_status = "ABOVE_PDH"
    elif pdl > 0 and curr_price < pdl:
        pd_status = "BELOW_PDL"
    else:
        pd_status = "INSIDE_PREV_RANGE"

    # Weighted Technical Score (-100 to +100)
    t_score = 0.0
    t_score += 28.0 if above_vwap else -28.0
    t_score += 12.0 if vwap_slope == "RISING" else (-12.0 if vwap_slope == "FALLING" else 0.0)
    t_score += 20.0 if or_status == "ABOVE_ORH" else (-20.0 if or_status == "BELOW_ORL" else 0.0)
    t_score += 16.0 if ema_stack == "BULLISH" else (-16.0 if ema_stack == "BEARISH" else 0.0)
    t_score += 12.0 if structure == "UPTREND_HH_HL" else (-12.0 if structure == "DOWNTREND_LH_LL" else 0.0)
    t_score += 12.0 if pd_status == "ABOVE_PDH" else (-12.0 if pd_status == "BELOW_PDL" else 0.0)
    t_score += max(-10.0, min(10.0, (rsi_14 - 50.0) * 0.4))
    t_score = round(max(-100.0, min(100.0, t_score)), 1)

    if t_score >= 45:
        tech_bias = "BULLISH"
    elif t_score >= 15:
        tech_bias = "LEAN_BULL"
    elif t_score <= -45:
        tech_bias = "BEARISH"
    elif t_score <= -15:
        tech_bias = "LEAN_BEAR"
    else:
        tech_bias = "NEUTRAL"

    chart_series = [
        {"t": str(b["t"]), "c": round(float(b["c"]), 2), "vwap": round(float(b.get("vwap") or b["c"]), 2)}
        for b in bars[-78:]
    ]

    return {
        "session_date": str((bars_payload or {}).get("session_date") or ""),
        "bars_count": len(bars),
        "vwap": round(vwap_now, 2),
        "vwap_dist_pct": round(vwap_dist_pct, 2),
        "above_vwap": bool(above_vwap),
        "vwap_slope": vwap_slope,
        "orh": round(orh, 2),
        "orl": round(orl, 2),
        "or_status": or_status,
        "ema_9": round(ema9, 2),
        "ema_21": round(ema21, 2),
        "ema_stack": ema_stack,
        "rsi_14": rsi_14,
        "structure": structure,
        "day_high": round(day_high, 2),
        "day_low": round(day_low, 2),
        "day_open": round(day_open, 2),
        "atr_14": round(atr_14, 2),
        "atr_used_pct": atr_used_pct,
        "pdh": round(pdh, 2),
        "pdl": round(pdl, 2),
        "pd_status": pd_status,
        "sma20": round(sma20, 2),
        "sma50": round(sma50, 2),
        "sma200": round(sma200, 2),
        "daily_trend": daily_tech.get("daily_trend") or "NEUTRAL",
        "tech_score": t_score,
        "tech_bias": tech_bias,
        "chart_series": chart_series,
    }


def _compute_options_flow_and_levels(
    sym: str,
    spot: float,
    overlay_row: Dict[str, Any],
    now_et: datetime.datetime,
) -> Dict[str, Any]:
    """Pulls nearest 4 expirations from Tradier (including 0DTE) and computes signed flow + top contracts."""
    from backend import tradier_client

    today_d = now_et.date()
    exp_list: List[str] = []
    chains: List[Dict[str, Any]] = []

    if tradier_client.is_configured():
        try:
            all_exps = tradier_client.get_option_expirations(sym, priority="interactive") or []
            future_exps = [e for e in all_exps if e >= today_d.strftime("%Y-%m-%d")]
            exp_list = future_exps[:4]
        except Exception as e:
            print(f"[IndexPulse] expirations err ({sym}): {e}")

        if exp_list:
            with ThreadPoolExecutor(max_workers=min(4, len(exp_list))) as ex:
                futs = {exp: ex.submit(tradier_client._fetch_single_expiry_chain, sym, exp, "interactive") for exp in exp_list}
                for exp, fut in futs.items():
                    try:
                        rows = fut.result(timeout=12) or []
                        chains.extend(rows)
                    except Exception as e:
                        print(f"[IndexPulse] chain err ({sym} {exp}): {e}")

    lo_s = spot * 0.94 if spot > 0 else 0.0
    hi_s = spot * 1.06 if spot > 0 else 1e9

    total_call_vol = 0
    total_put_vol = 0
    call_prem = 0.0
    put_prem = 0.0
    call_delta_vol_d = 0.0
    put_delta_vol_d = 0.0

    # Front / 0DTE expiry bucket
    front_exp = exp_list[0] if exp_list else None
    front_dte = 0
    if front_exp:
        try:
            front_dte = max(0, (datetime.datetime.strptime(front_exp, "%Y-%m-%d").date() - today_d).days)
        except Exception:
            front_dte = 0
    front_dte_label = f"{front_dte}DTE"
    front_call_vol = 0
    front_put_vol = 0
    front_call_prem = 0.0
    front_put_prem = 0.0
    front_call_gex_by_k: Dict[float, float] = {}
    front_put_gex_by_k: Dict[float, float] = {}

    agg_call_gex_by_k: Dict[float, float] = {}
    agg_put_gex_by_k: Dict[float, float] = {}
    net_gex_live = 0.0

    top_candidates: List[Dict[str, Any]] = []

    for c in chains:
        strike = float(c.get("strike") or 0.0)
        if strike < lo_s or strike > hi_s:
            continue
        vol = int(max(0.0, float(c.get("volume") or 0.0)))
        oi = int(max(0.0, float(c.get("openInterest") or 0.0)))
        if vol <= 0 and oi <= 0:
            continue

        otype = "CALL" if c.get("optionType") == "calls" else "PUT"
        exp_s = str(c.get("expiration") or "")[:10]
        try:
            dte = max(0, (datetime.datetime.strptime(exp_s, "%Y-%m-%d").date() - today_d).days)
        except Exception:
            dte = 0

        bid = max(0.0, float(c.get("bid") or 0.0))
        ask = max(0.0, float(c.get("ask") or 0.0))
        last = max(0.0, float(c.get("lastPrice") or 0.0))
        mid = 0.5 * (bid + ask) if (bid > 0 and ask > 0) else last
        mark = mid if mid > 0 else last
        gamma = float(c.get("gamma") or 0.0)

        # Dealer GEX contribution ($M per 1% spot move approximation)
        if oi > 0 and gamma > 0 and spot > 0:
            g_val = gamma * oi * 100.0 * (spot * spot) * 0.01 / 1e6
            if otype == "CALL":
                agg_call_gex_by_k[strike] = agg_call_gex_by_k.get(strike, 0.0) + g_val
                net_gex_live += g_val
                if exp_s == front_exp:
                    front_call_gex_by_k[strike] = front_call_gex_by_k.get(strike, 0.0) + g_val
            else:
                agg_put_gex_by_k[strike] = agg_put_gex_by_k.get(strike, 0.0) + g_val
                net_gex_live -= g_val
                if exp_s == front_exp:
                    front_put_gex_by_k[strike] = front_put_gex_by_k.get(strike, 0.0) + g_val

        if vol <= 0 or mark <= 0:
            continue

        prem = vol * mark * 100.0
        # Keep exec_side purely as a single latest-print indicator on Top 3 contracts
        spread = max(0.0, ask - bid)
        if bid > 0 and ask > bid and last > 0:
            if last >= ask - 0.15 * spread:
                exec_side = "ASK"
            elif last <= bid + 0.15 * spread:
                exec_side = "BID"
            else:
                exec_side = "MID"
        else:
            exec_side = "MID"

        abs_delta = abs(float(c.get("delta") or 0.0))
        if abs_delta <= 0.01 or abs_delta > 1.0:
            abs_delta = 0.5
        delta_notional = abs_delta * vol * 100.0 * spot

        if otype == "CALL":
            total_call_vol += vol
            call_prem += prem
            call_delta_vol_d += delta_notional
            if exp_s == front_exp:
                front_call_vol += vol
                front_call_prem += prem
        else:
            total_put_vol += vol
            put_prem += prem
            put_delta_vol_d += delta_notional
            if exp_s == front_exp:
                front_put_vol += vol
                front_put_prem += prem

        if prem >= 250_000 and vol >= 200:
            k_fmt = f"{int(strike)}" if strike.is_integer() else f"{strike:.1f}"
            top_candidates.append({
                "contract_label": f"${k_fmt}{'C' if otype == 'CALL' else 'P'} {dte}D",
                "option_type": otype,
                "strike": round(strike, 2),
                "expiration": exp_s,
                "dte": int(dte),
                "volume": vol,
                "open_interest": oi,
                "vol_oi_ratio": round(vol / max(1, oi), 2),
                "est_premium_m": round(prem / 1e6, 2),
                "exec_side": exec_side,
                "last_price": round(mark, 2),
            })

    total_vol = total_call_vol + total_put_vol
    front_vol = front_call_vol + front_put_vol

    # Fallback cleanly to overlay if Tradier chain returned empty
    if total_vol == 0 and overlay_row:
        total_vol = int(_safe_float(overlay_row.get("total_vol"), 0.0) or 0)
        c_pct = _safe_float(overlay_row.get("call_vol_pct"), 50.0) or 50.0
        total_call_vol = int(round(total_vol * c_pct / 100.0))
        total_put_vol = max(0, total_vol - total_call_vol)

    call_vol_pct = round((total_call_vol / max(1, total_vol)) * 100.0, 1)
    pcr_vol = round(total_put_vol / max(1, total_call_vol), 2) if total_call_vol > 0 else 1.0

    call_prem_m = round(call_prem / 1e6, 2)
    put_prem_m = round(put_prem / 1e6, 2)
    net_flow_m = round((call_prem - put_prem) / 1e6, 2)
    total_prem = call_prem + put_prem
    call_prem_pct = round((call_prem / max(1.0, total_prem)) * 100.0, 1) if total_prem > 0 else call_vol_pct

    total_delta_vol = call_delta_vol_d + put_delta_vol_d
    net_delta_flow_b = round((call_delta_vol_d - put_delta_vol_d) / 1e9, 2)
    bull_flow_pct = round((call_delta_vol_d / max(1.0, total_delta_vol)) * 100.0, 1) if total_delta_vol > 0 else call_vol_pct

    front_vol_share_pct = round((front_vol / max(1, total_vol)) * 100.0, 1)
    front_call_pct = round((front_call_vol / max(1, front_vol)) * 100.0, 1) if front_vol > 0 else 50.0
    front_net_prem_m = round((front_call_prem - front_put_prem) / 1e6, 2)

    front_call_wall = max(front_call_gex_by_k.items(), key=lambda x: x[1])[0] if front_call_gex_by_k else None
    front_put_wall = max(front_put_gex_by_k.items(), key=lambda x: x[1])[0] if front_put_gex_by_k else None

    live_cw = max(agg_call_gex_by_k.items(), key=lambda x: x[1])[0] if agg_call_gex_by_k else None
    live_pw = max(agg_put_gex_by_k.items(), key=lambda x: x[1])[0] if agg_put_gex_by_k else None

    call_wall = _safe_float(overlay_row.get("call_wall"), None) or live_cw or round(spot * 1.01, 0)
    put_wall = _safe_float(overlay_row.get("put_wall"), None) or live_pw or round(spot * 0.99, 0)
    gamma_flip = _safe_float(overlay_row.get("gamma_flip"), None) or round((call_wall + put_wall) * 0.5, 2)
    max_pain = _safe_float(overlay_row.get("max_pain"), None) or round(spot, 0)
    net_gex = _safe_float(overlay_row.get("net_gex"), None)
    if net_gex is None:
        net_gex = round(net_gex_live, 2)
    atm_iv_30d = _safe_float(overlay_row.get("atm_iv_30d"), None)
    term_slope = _safe_float(overlay_row.get("term_slope"), None)
    opex_gex_pct = _safe_float(overlay_row.get("opex_gex_pct"), None)

    dealer_regime = "POSITIVE_GEX" if (net_gex or 0.0) >= 0 else "NEGATIVE_GEX"
    span = max(0.5, float(call_wall - put_wall))
    wall_pos_pct = round(max(0.0, min(100.0, ((spot - put_wall) / span) * 100.0)), 1)

    top_candidates.sort(key=lambda x: x["est_premium_m"], reverse=True)
    # Deduplicate by contract_label while keeping top 3
    top_contracts = []
    seen_lbl = set()
    for tc in top_candidates:
        if tc["contract_label"] in seen_lbl:
            continue
        seen_lbl.add(tc["contract_label"])
        top_contracts.append(tc)
        if len(top_contracts) >= 3:
            break

    # Weighted Flow Score (-100 to +100): stable delta-weighted + volume + Call/Put premium
    f_score = 0.0
    f_score += max(-45.0, min(45.0, (bull_flow_pct - 50.0) * 1.8))
    f_score += max(-25.0, min(25.0, (call_vol_pct - 50.0) * 1.1))
    f_score += max(-20.0, min(20.0, (call_prem_pct - 50.0) * 0.8))
    f_score += 10.0 if (spot >= gamma_flip) else -10.0
    f_score = round(max(-100.0, min(100.0, f_score)), 1)

    if f_score >= 35:
        flow_bias = "BULLISH"
    elif f_score >= 12:
        flow_bias = "LEAN_BULL"
    elif f_score <= -35:
        flow_bias = "BEARISH"
    elif f_score <= -12:
        flow_bias = "LEAN_BEAR"
    else:
        flow_bias = "NEUTRAL"

    return {
        "expiries_scanned": exp_list,
        "total_call_vol": total_call_vol,
        "total_put_vol": total_put_vol,
        "total_vol": total_vol,
        "call_vol_pct": call_vol_pct,
        "pcr_vol": pcr_vol,
        "call_prem_m": call_prem_m,
        "put_prem_m": put_prem_m,
        "call_prem_pct": call_prem_pct,
        "bull_prem_m": call_prem_m,
        "bear_prem_m": put_prem_m,
        "net_flow_m": net_flow_m,
        "net_delta_flow_b": net_delta_flow_b,
        "bull_flow_pct": bull_flow_pct,
        "front_exp": front_exp or "",
        "front_dte": int(front_dte),
        "front_dte_label": front_dte_label,
        "front_vol_share_pct": front_vol_share_pct,
        "front_call_pct": front_call_pct,
        "front_net_prem_m": front_net_prem_m,
        "front_call_wall": round(front_call_wall, 2) if front_call_wall else None,
        "front_put_wall": round(front_put_wall, 2) if front_put_wall else None,
        "call_wall": round(float(call_wall), 2),
        "put_wall": round(float(put_wall), 2),
        "gamma_flip": round(float(gamma_flip), 2),
        "max_pain": round(float(max_pain), 2),
        "net_gex": round(float(net_gex or 0.0), 2),
        "dealer_regime": dealer_regime,
        "wall_position_pct": wall_pos_pct,
        "atm_iv_30d_pct": round(atm_iv_30d * 100.0, 1) if atm_iv_30d is not None and atm_iv_30d < 3.0 else (round(atm_iv_30d, 1) if atm_iv_30d is not None else None),
        "term_slope": round(term_slope, 3) if term_slope is not None else None,
        "opex_gex_pct": round(opex_gex_pct, 1) if opex_gex_pct is not None else None,
        "cw_dist_pct": round(((call_wall - spot) / max(spot, 0.01)) * 100.0, 2),
        "pw_dist_pct": round(((spot - put_wall) / max(spot, 0.01)) * 100.0, 2),
        "gf_dist_pct": round(((spot - gamma_flip) / max(gamma_flip, 0.01)) * 100.0, 2),
        "top_contracts": top_contracts,
        "flow_score": f_score,
        "flow_bias": flow_bias,
    }


def _synthesize_verdict(sym: str, spot: float, flow: Dict[str, Any], tech: Dict[str, Any]) -> Dict[str, Any]:
    fs = float(flow.get("flow_score") or 0.0)
    ts = float(tech.get("tech_score") or 0.0)
    abv_vwap = bool(tech.get("above_vwap"))
    vwap = float(tech.get("vwap") or spot)
    cw = float(flow.get("call_wall") or spot)
    pw = float(flow.get("put_wall") or spot)
    gf = float(flow.get("gamma_flip") or spot)
    pos_gex = flow.get("dealer_regime") == "POSITIVE_GEX"
    net_m = float(flow.get("net_flow_m") or 0.0)
    net_s = f"{'+' if net_m >= 0 else '-'}${abs(net_m):.1f}M"
    c_prem = float(flow.get("call_prem_m") or 0.0)
    p_prem = float(flow.get("put_prem_m") or 0.0)
    d_flow_b = float(flow.get("net_delta_flow_b") or 0.0)
    d_flow_s = f"{'+' if d_flow_b >= 0 else '-'}${abs(d_flow_b):.1f}B"
    dte_lbl = flow.get("front_dte_label") or "0DTE"

    if fs >= 18 and ts >= 18:
        code = "BIG_MONEY_ACCUMULATION"
        badge = "🟢 ALIGNED BULLISH · ACCUMULATION"
        color = "#10b981"
        align = "ALIGNED BULL"
        headline = f"Call flow dominating ({net_s} C-P net, {flow['bull_flow_pct']:.0f}% Δ calls, {d_flow_s} Δ) above VWAP (${vwap:.2f})."
        playbook = f"Long bias above VWAP ${vwap:.2f} / Flip ${gf:.2f} targeting Call Wall ${cw:.0f}; caution below Put Wall ${pw:.0f}."
    elif fs <= -18 and ts <= -18:
        code = "BIG_MONEY_DISTRIBUTION"
        badge = "🔴 ALIGNED BEARISH · DISTRIBUTION"
        color = "#ef4444"
        align = "ALIGNED BEAR"
        headline = f"Heavy put positioning (${p_prem:.0f}M P vs ${c_prem:.0f}M C, {100.0 - flow['bull_flow_pct']:.0f}% Δ puts) with {sym} below VWAP (${vwap:.2f})."
        playbook = f"Bear bias below VWAP ${vwap:.2f} targeting Put Wall ${pw:.0f}; squeeze risk if {sym} reclaims Flip ${gf:.2f}."
    elif fs >= 18 and not abv_vwap:
        code = "BULL_DIVERGENCE"
        badge = "💎 BULL FLOW DIVERGENCE · DIP BUY"
        color = "#38bdf8"
        align = "BULL DIVERGENCE"
        headline = f"Calls lead delta flow ({flow['bull_flow_pct']:.0f}% Δ calls, {net_s} C-P net) even though {sym} trades below VWAP (${vwap:.2f})."
        playbook = f"Watch VWAP reclaim (${vwap:.2f}) to confirm upside trigger toward ${cw:.0f}; thesis invalidated below ${pw:.0f}."
    elif fs <= -18 and abv_vwap:
        code = "BEAR_DIVERGENCE"
        badge = "⚠️ BEAR FLOW DIVERGENCE · HEDGING"
        color = "#f59e0b"
        align = "BEAR DIVERGENCE"
        headline = f"Price holds above VWAP (${vwap:.2f}), but put premium outweighs calls (${p_prem:.0f}M P vs ${c_prem:.0f}M C, {flow['pcr_vol']:.2f} PCR)."
        playbook = f"Upside may stall near Call Wall ${cw:.0f}; watch for VWAP ${vwap:.2f} loss to unlock drop toward Flip ${gf:.2f}."
    elif pos_gex:
        code = "GAMMA_PIN"
        badge = "🧲 +GEX RANGE PIN · CHOP"
        color = "#a855f7"
        align = "GAMMA PIN"
        headline = f"Balanced {dte_lbl} flow ({flow['bull_flow_pct']:.0f}% Δ calls, {net_s} C-P net) inside +GEX (+${abs(flow['net_gex']):.0f}M) pinning ${pw:.0f}–${cw:.0f}."
        playbook = f"Fade extremes into Put Wall ${pw:.0f} / Call Wall ${cw:.0f} unless a directional flow surge breaks VWAP ${vwap:.2f}."
    else:
        code = "MIXED_VOLATILE"
        badge = "⚡ -GEX MIXED · EXPANSION RISK"
        color = "#fb7185"
        align = "VOLATILE"
        headline = f"Negative GEX (${flow['net_gex']:.0f}M) amplifies swings with mixed flow ({net_s} C-P net, {d_flow_s} Δ)."
        playbook = f"Breakout above ${vwap:.2f} accelerates toward ${cw:.0f}; break below ${pw:.0f} triggers dealer selling."

    return {
        "verdict_code": code,
        "verdict_badge": badge,
        "verdict_color": color,
        "alignment_label": align,
        "composite_score": round(0.55 * fs + 0.45 * ts, 1),
        "headline": headline,
        "playbook": playbook,
    }


def _compute_cross_index(spy: Dict[str, Any], qqq: Dict[str, Any]) -> Dict[str, Any]:
    s_f = float((spy.get("flow") or {}).get("net_flow_m") or 0.0)
    q_f = float((qqq.get("flow") or {}).get("net_flow_m") or 0.0)
    s_c = float((spy.get("flow") or {}).get("bull_flow_pct") or 50.0)
    q_c = float((qqq.get("flow") or {}).get("bull_flow_pct") or 50.0)
    s_vwap = bool((spy.get("technicals") or {}).get("above_vwap"))
    q_vwap = bool((qqq.get("technicals") or {}).get("above_vwap"))
    s_chg = float(spy.get("day_change_pct") or 0.0)
    q_chg = float(qqq.get("day_change_pct") or 0.0)
    s_vc = (spy.get("verdict") or {}).get("verdict_code")
    q_vc = (qqq.get("verdict") or {}).get("verdict_code")

    if s_f >= 1.0 and q_f >= 1.0 and s_vwap and q_vwap:
        return {
            "regime_badge": "🟢 RISK-ON ALIGNMENT",
            "regime_color": "#10b981",
            "summary": f"Both SPY (+${s_f:.1f}M C-P, {s_c:.0f}% ΔC) and QQQ (+${q_f:.1f}M C-P, {q_c:.0f}% ΔC) show call flow above VWAP.",
        }
    if s_f <= -1.0 and q_f <= -1.0 and (not s_vwap) and (not q_vwap):
        return {
            "regime_badge": "🔴 RISK-OFF · PUT HEDGING",
            "regime_color": "#ef4444",
            "summary": f"Synchronized defensive put flow: SPY ({s_f:+.1f}M C-P, {s_c:.0f}% ΔC) & QQQ ({q_f:+.1f}M C-P, {q_c:.0f}% ΔC) below VWAP.",
        }
    if (q_c - s_c) > 6.0:
        return {
            "regime_badge": "⚡ TECH-LED FLOW",
            "regime_color": "#38bdf8",
            "summary": f"QQQ shows stronger delta-weighted call share ({q_c:.0f}% ΔC, {q_f:+.1f}M C-P) than SPY ({s_c:.0f}% ΔC, {s_f:+.1f}M C-P).",
        }
    if (s_c - q_c) > 6.0:
        return {
            "regime_badge": "🛡️ BROAD OVER TECH",
            "regime_color": "#f59e0b",
            "summary": f"SPY delta-weighted call share ({s_c:.0f}% ΔC, {s_f:+.1f}M C-P) leads QQQ ({q_c:.0f}% ΔC, {q_f:+.1f}M C-P).",
        }
    if s_vc in ("BULL_DIVERGENCE",) or q_vc in ("BULL_DIVERGENCE",):
        return {
            "regime_badge": "💎 SELECTIVE DIP BUYING",
            "regime_color": "#38bdf8",
            "summary": f"Mixed tape (SPY {s_chg:+.2f}% / QQQ {q_chg:+.2f}%) with call delta strength emerging beneath VWAP.",
        }
    return {
        "regime_badge": "⚖️ MIXED / GAMMA CHOP",
        "regime_color": "#a855f7",
        "summary": f"Two-way flow between SPY ({s_c:.0f}% ΔC, {s_f:+.1f}M C-P) and QQQ ({q_c:.0f}% ΔC, {q_f:+.1f}M C-P); watch VWAP breaks.",
    }


def _append_flow_tape(session_date: str, time_et: str, spy: Dict[str, Any], qqq: Dict[str, Any]) -> Dict[str, List[Dict[str, Any]]]:
    tape: Dict[str, Any] = {"session_date": session_date, "SPY": [], "QQQ": []}
    if os.path.exists(PULSE_TAPE_PATH):
        try:
            with open(PULSE_TAPE_PATH, "r", encoding="utf-8") as f:
                old = json.load(f)
            if old.get("session_date") == session_date:
                tape["SPY"] = list(old.get("SPY") or [])
                tape["QQQ"] = list(old.get("QQQ") or [])
        except Exception:
            pass

    for sym, doc in (("SPY", spy), ("QQQ", qqq)):
        pt = {
            "time_et": time_et,
            "spot": round(float(doc.get("spot_price") or 0.0), 2),
            "net_flow_m": round(float((doc.get("flow") or {}).get("net_flow_m") or 0.0), 2),
            "call_pct": round(float((doc.get("flow") or {}).get("call_vol_pct") or 50.0), 1),
        }
        arr = tape[sym]
        if arr and arr[-1].get("time_et") == time_et:
            arr[-1] = pt
        else:
            arr.append(pt)
        tape[sym] = arr[-120:]

    _atomic_write_json(PULSE_TAPE_PATH, tape)
    return {"SPY": tape["SPY"], "QQQ": tape["QQQ"]}


def _compute_single_index_pulse(
    sym: str,
    quote: Dict[str, Any],
    daily_tech: Dict[str, Any],
    overlay_row: Dict[str, Any],
    now_et: datetime.datetime,
) -> Dict[str, Any]:
    from backend import gex_engine

    spot = _safe_float(quote.get("price"), None) or _safe_float(overlay_row.get("spot_price"), None) or _safe_float(daily_tech.get("prev_close"), 0.0) or 0.0
    prev_close = _safe_float(quote.get("prev_close"), None) or _safe_float(daily_tech.get("prev_close"), spot) or spot
    day_chg_pct = _safe_float(quote.get("change_pct"), None)
    if day_chg_pct is None:
        day_chg_pct = ((spot - prev_close) / max(prev_close, 0.01)) * 100.0 if prev_close > 0 else _safe_float(overlay_row.get("day_change_pct"), 0.0) or 0.0

    # Fetch 5m bars + near-term chains concurrently
    bars_payload = None
    flow_res = None
    with ThreadPoolExecutor(max_workers=2) as ex:
        f_bars = ex.submit(gex_engine._fetch_intraday_5m_bars, sym, spot)
        f_flow = ex.submit(_compute_options_flow_and_levels, sym, spot, overlay_row, now_et)
        try:
            bars_payload = f_bars.result(timeout=10)
        except Exception as e:
            print(f"[IndexPulse] 5m bars warning ({sym}): {e}")
        flow_res = f_flow.result(timeout=16)

    tech_res = _compute_intraday_technicals(spot, bars_payload, daily_tech)
    verdict = _synthesize_verdict(sym, spot, flow_res, tech_res)

    return _sanitize({
        "ticker": sym,
        "spot_price": round(spot, 2),
        "prev_close": round(prev_close, 2),
        "day_change_pct": round(float(day_chg_pct), 2),
        "flow": flow_res,
        "technicals": tech_res,
        "verdict": verdict,
    })


def _build_index_pulse() -> Dict[str, Any]:
    t0 = time.perf_counter()
    from backend import tradier_client

    is_open, now_et = _is_market_open_et()
    overlay_map = _load_rth_overlay_map()
    daily_map = _load_index_daily_tech()

    quotes: Dict[str, Dict[str, Any]] = {}
    if tradier_client.is_configured():
        try:
            quotes = tradier_client.get_quotes(list(SYMBOLS), priority="interactive") or {}
        except Exception as e:
            print(f"[IndexPulse] quotes warning: {e}")

    results: Dict[str, Dict[str, Any]] = {}
    with ThreadPoolExecutor(max_workers=2) as ex:
        futs = {
            sym: ex.submit(
                _compute_single_index_pulse,
                sym,
                quotes.get(sym) or {},
                daily_map.get(sym) or {},
                overlay_map.get(sym) or {},
                now_et,
            )
            for sym in SYMBOLS
        }
        for sym, fut in futs.items():
            results[sym] = fut.result(timeout=20)

    cross = _compute_cross_index(results["SPY"], results["QQQ"])
    session_date = (results["SPY"].get("technicals") or {}).get("session_date") or now_et.strftime("%Y-%m-%d")
    time_et = now_et.strftime("%I:%M %p ET").lstrip("0")
    tape = _append_flow_tape(session_date, time_et, results["SPY"], results["QQQ"])

    payload = _sanitize({
        "ok": True,
        "is_market_open": is_open,
        "session_date": session_date,
        "updated_at_et": time_et,
        "updated_epoch": time.time(),
        "build_ms": round((time.perf_counter() - t0) * 1000.0, 1),
        "cross_index": cross,
        "indices": results,
        "flow_tape": tape,
    })

    _atomic_write_json(PULSE_SNAPSHOT_PATH, payload)
    _PULSE_CACHE["data"] = payload
    _PULSE_CACHE["timestamp"] = time.time()
    return payload


def _trigger_async_refresh() -> None:
    global _REFRESH_IN_PROGRESS
    with _REFRESH_FLAG_LOCK:
        if _REFRESH_IN_PROGRESS:
            return
        _REFRESH_IN_PROGRESS = True

    def _job():
        global _REFRESH_IN_PROGRESS
        try:
            with _PULSE_LOCK:
                _build_index_pulse()
        except Exception as e:
            print(f"[IndexPulse] async refresh error: {e}")
        finally:
            with _REFRESH_FLAG_LOCK:
                _REFRESH_IN_PROGRESS = False

    threading.Thread(target=_job, daemon=True, name="spy_qqq_pulse_refresh").start()


def get_spy_qqq_index_pulse(force: bool = False) -> Dict[str, Any]:
    """Non-blocking stale-while-revalidate fetcher for SPY & QQQ options flow + technical pulse."""
    is_open, _ = _is_market_open_et()
    ttl = 45.0 if is_open else 300.0
    now = time.time()

    if not force:
        cached = _PULSE_CACHE.get("data")
        if cached is not None:
            if (now - float(_PULSE_CACHE.get("timestamp") or 0.0)) >= ttl:
                _trigger_async_refresh()
            return cached

        if os.path.exists(PULSE_SNAPSHOT_PATH):
            try:
                with open(PULSE_SNAPSHOT_PATH, "r", encoding="utf-8") as f:
                    snap = json.load(f)
                if snap and snap.get("indices"):
                    snap_ts = float(snap.get("updated_epoch") or os.path.getmtime(PULSE_SNAPSHOT_PATH))
                    _PULSE_CACHE["data"] = snap
                    _PULSE_CACHE["timestamp"] = snap_ts
                    if (now - snap_ts) >= ttl:
                        _trigger_async_refresh()
                    return snap
            except Exception:
                pass

    with _PULSE_LOCK:
        if not force and _PULSE_CACHE.get("data") is not None:
            if (time.time() - float(_PULSE_CACHE.get("timestamp") or 0.0)) < ttl:
                return _PULSE_CACHE["data"]
        return _build_index_pulse()
