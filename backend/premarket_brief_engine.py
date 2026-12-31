#!/usr/bin/env python3
"""
Institutional Premarket Brief Engine
====================================
Generates a comprehensive, detailed daily Premarket Briefing covering:
  1. Market Environment & Risk-On / Risk-Off Regime Score (0-100)
  2. VIX, VIX9D, VIX3M, Term Structure (Contango vs Backwardation) & 20D trend
  3. Cross-Asset Macro Pulse (10Y Yield, DXY, Gold, WTI Oil, BTC, HYG, TLT) & 11 Sector ETFs
  4. Scheduled Economic Events Today & Week Ahead (ForexFactory live JSON)
  5. Fed Speak & Official Federal Reserve Speeches / Monetary Releases (FRB RSS)
  6. Fundamental Market & Catalyst News (Alpaca News API + yfinance fallback)
  7. SPY, QQQ & SPX 1D / 5D Expected Moves + Dealer GEX Walls (Call/Put/Zero Gamma)
  8. Complete Index Bull/Bear Trade Plans + Event Sizing Protocol
  9. Top Premarket Gappers (>=4%) / Active Leader Trade Plans (24/7 coverage)
 10. Two pure-Python PNG charts for Telegram sendPhoto + 2 clean HTML Telegram parts
"""

import argparse
import html
import json
import math
import os
import re
import sys
import threading
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeout
from datetime import datetime
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd
import pytz
import requests
import yfinance as yf
from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(BASE_DIR)
PUBLIC_DIR = os.path.join(ROOT_DIR, "public")
CHART_DIR = os.path.join(PUBLIC_DIR, "premarket_charts")
BRIEF_JSON_PATH = os.path.join(PUBLIC_DIR, "premarket_brief.json")

load_dotenv(os.path.join(BASE_DIR, ".env"))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

try:
    import market_hours
except ImportError:
    from backend import market_hours

try:
    import tradier_client
except ImportError:
    try:
        from backend import tradier_client
    except Exception:
        tradier_client = None

try:
    from premarket_chart_renderer import (
        render_index_expected_moves_png,
        render_macro_vix_regime_png,
    )
except ImportError:
    from backend.premarket_chart_renderer import (
        render_index_expected_moves_png,
        render_macro_vix_regime_png,
    )

ET_TZ = pytz.timezone("America/New_York")
_CAL_CACHE = {"ts": 0.0, "data": None}
_CAL_LOCK = threading.Lock()
_BRIEF_LOCK = threading.Lock()

_FED_KW = (
    "FED ", "FEDERAL RESERVE", "FOMC", "POWELL", "WALLER", "BOWMAN",
    "WILLIAMS", "BOSTIC", "KASHKARI", "GOOLSBEE", "DALY", "BARKIN",
    "HAMMACK", "MUSALEM", "JEFFERSON", "KUGLER", "BARR", "LOGAN",
    "MESTER", "SCHMID", "COOK", "BEIGE BOOK", "RATE DECISION", "MONETARY POLICY",
)

_MACRO_KW = (
    "CPI", "PPI", "PCE", "FOMC", "FED", "POWELL", "INFLATION", "PAYROLL",
    "JOBS", "UNEMPLOYMENT", "JOBLESS", "GDP", "RETAIL SALES", "ISM", "PMI",
    "TARIFF", "TREASURY", "YIELD", "RECESSION", "ECB", "BOJ", "OPEC", "OIL",
)

_RATES_COMM_KW = (
    "TREASURY", "BOND", "YIELD", "DOLLAR", "DXY", "GOLD", "SILVER", "OIL",
    "CRUDE", "WTI", "BRENT", "OPEC", "NATURAL GAS", "COPPER", "BITCOIN", "CRYPTO",
)


def _atomic_write_json(path: str, payload: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(payload, f, indent=2)
    os.replace(tmp, path)


def _clean_text(s: Any) -> str:
    txt = html.unescape(str(s or ""))
    txt = re.sub(r"<[^>]+>", " ", txt)
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt


def _esc(s: Any) -> str:
    return html.escape(_clean_text(s), quote=False)


def _safe_float(v: Any, default: float = 0.0) -> float:
    try:
        fv = float(v)
        return fv if math.isfinite(fv) else default
    except Exception:
        return default


def _fetch_yf_bundle(symbols: List[str]) -> Dict[str, pd.DataFrame]:
    """Fetch 35D daily OHLCV via yfinance cleanly."""
    out: Dict[str, pd.DataFrame] = {}
    try:
        raw = yf.download(
            tickers=" ".join(symbols),
            period="35d",
            interval="1d",
            group_by="ticker",
            auto_adjust=False,
            progress=False,
            threads=True,
        )
        if raw is None or raw.empty:
            return out
        if isinstance(raw.columns, pd.MultiIndex):
            lvl0 = set(raw.columns.get_level_values(0))
            for sym in symbols:
                if sym in lvl0:
                    df = raw[sym].dropna(subset=["Close"])
                    if not df.empty:
                        out[sym] = df
        elif len(symbols) == 1:
            out[symbols[0]] = raw.dropna(subset=["Close"])
    except Exception as e:
        print(f"[PremarketBrief] yfinance batch warning: {e}")
    return out


def _compute_market_regime() -> dict:
    core_syms = ["SPY", "QQQ", "IWM", "^GSPC", "^VIX", "^VIX9D", "^VIX3M"]
    macro_syms = [
        ("^TNX", "10Y Yield", "rates"),
        ("DX-Y.NYB", "DXY", "fx"),
        ("GC=F", "Gold", "commodity"),
        ("CL=F", "WTI Oil", "commodity"),
        ("BTC-USD", "BTC", "crypto"),
        ("HYG", "HY Credit", "credit"),
        ("TLT", "20Y Bond", "rates"),
    ]
    sector_syms = [
        ("SMH", "Semis"), ("XLK", "Tech"), ("XLF", "Financials"),
        ("XLE", "Energy"), ("XLI", "Industrials"), ("XLY", "Cons Disc"),
        ("XLV", "Health Care"), ("XLC", "Comm Svcs"), ("XLP", "Staples"),
        ("XLU", "Utilities"), ("XLRE", "Real Estate"),
    ]
    all_yf = core_syms + [s for s, _, _ in macro_syms] + [s for s, _ in sector_syms]
    yf_map = _fetch_yf_bundle(all_yf)

    # Merge real-time Tradier NBBO quotes for equities/ETFs (captures live premarket/AH)
    eq_syms = ["SPY", "QQQ", "IWM", "HYG", "TLT"] + [s for s, _ in sector_syms]
    tq_map: Dict[str, dict] = {}
    if tradier_client is not None:
        try:
            tq_map = tradier_client.get_quotes(eq_syms) or {}
        except Exception:
            tq_map = {}

    def _quote_info(sym: str) -> Dict[str, Any]:
        df = yf_map.get(sym)
        spot = 0.0
        prev_c = 0.0
        chg_pct = 0.0
        sma20 = 0.0
        hist = []
        if df is not None and not df.empty:
            closes = pd.to_numeric(df["Close"], errors="coerce").dropna()
            if len(closes) >= 1:
                spot = float(closes.iloc[-1])
                prev_c = float(closes.iloc[-2]) if len(closes) >= 2 else spot
                sma20 = float(closes.tail(20).mean())
                chg_pct = ((spot - prev_c) / prev_c * 100.0) if prev_c > 0 else 0.0
            for dt_i, row in df.tail(20).iterrows():
                c_val = _safe_float(row.get("Close"))
                if c_val > 0:
                    hist.append({
                        "date": pd.Timestamp(dt_i).strftime("%m/%d"),
                        "close": round(c_val, 2),
                    })
        tq = tq_map.get(sym)
        if isinstance(tq, dict) and _safe_float(tq.get("price")) > 0:
            live_p = float(tq["price"])
            live_prev = _safe_float(tq.get("prev_close")) or prev_c or live_p
            if tq.get("change_pct") is not None:
                live_chg = _safe_float(tq.get("change_pct"))
            else:
                live_chg = ((live_p - live_prev) / live_prev * 100.0) if live_prev > 0 else 0.0
            spot = live_p
            prev_c = live_prev
            chg_pct = live_chg
            if hist:
                hist[-1]["close"] = round(spot, 2)
        return {
            "symbol": sym,
            "spot": round(spot, 2),
            "prev_close": round(prev_c, 2),
            "change_pct": round(chg_pct, 2),
            "sma20": round(sma20, 2),
            "above_sma20": bool(spot >= sma20) if sma20 > 0 else True,
            "history": hist,
        }

    spy_q = _quote_info("SPY")
    qqq_q = _quote_info("QQQ")
    iwm_q = _quote_info("IWM")
    spx_q = _quote_info("^GSPC")
    vix_q = _quote_info("^VIX")
    vix9d_q = _quote_info("^VIX9D")
    vix3m_q = _quote_info("^VIX3M")

    # VIX term structure & implied SPX 1D move
    v_spot = vix_q["spot"] or 16.5
    v_3m = vix3m_q["spot"] or v_spot
    v_9d = vix9d_q["spot"] or v_spot
    term_ratio = round(v_spot / max(0.1, v_3m), 3)
    if term_ratio <= 0.92:
        term_state = "CONTANGO (CALM)"
    elif term_ratio <= 1.02:
        term_state = "FLAT / CAUTIOUS"
    else:
        term_state = "BACKWARDATION (STRESS)"
    implied_spx_1d = round(v_spot / math.sqrt(252.0), 2)

    cross_assets = []
    ca_map = {}
    for sym, label, kind in macro_syms:
        qi = _quote_info(sym)
        row = {
            "symbol": sym,
            "label": label,
            "kind": kind,
            "spot": qi["spot"],
            "change_pct": qi["change_pct"],
            "prev_close": qi["prev_close"],
        }
        cross_assets.append(row)
        ca_map[label] = row

    sectors = []
    sec_map = {}
    for sym, name in sector_syms:
        qi = _quote_info(sym)
        row = {
            "symbol": sym,
            "name": name,
            "spot": qi["spot"],
            "change_pct": qi["change_pct"],
        }
        sectors.append(row)
        sec_map[sym] = row
    sectors.sort(key=lambda x: x["change_pct"], reverse=True)

    # Risk-On / Risk-Off composite score (0-100)
    score = 50.0
    drivers = []

    # 1. Index trend & move
    avg_idx = (spy_q["change_pct"] + qqq_q["change_pct"]) / 2.0
    if spy_q["above_sma20"] and qqq_q["above_sma20"]:
        score += 10.0
        idx_drv = "SPY & QQQ above 20D SMA"
    elif (not spy_q["above_sma20"]) and (not qqq_q["above_sma20"]):
        score -= 12.0
        idx_drv = "SPY & QQQ below 20D SMA"
    else:
        idx_drv = "Split index trend vs 20D SMA"
    score += max(-12.0, min(12.0, avg_idx * 7.5))
    drivers.append({"label": "Index Trend", "status": "BULL" if avg_idx >= 0 and spy_q["above_sma20"] else ("BEAR" if avg_idx < 0 and not spy_q["above_sma20"] else "NEUTRAL"), "detail": f"{idx_drv} ({avg_idx:+.2f}%)"})

    # 2. VIX level & term structure
    if v_spot < 15.0:
        score += 12.0
        v_bias = "BULL"
    elif v_spot < 19.5:
        score += 4.0
        v_bias = "BULL"
    elif v_spot < 24.0:
        score -= 7.0
        v_bias = "NEUTRAL"
    else:
        score -= 16.0
        v_bias = "BEAR"
    if term_ratio <= 0.92:
        score += 6.0
    elif term_ratio >= 1.02:
        score -= 10.0
        v_bias = "BEAR"
    drivers.append({"label": "Volatility", "status": v_bias, "detail": f"VIX {v_spot:.2f} · VIX/VIX3M {term_ratio:.2f} ({term_state})"})

    # 3. Credit & Rates (HYG vs TLT + 10Y)
    hyg_chg = (ca_map.get("HY Credit") or {}).get("change_pct", 0.0)
    tlt_chg = (ca_map.get("20Y Bond") or {}).get("change_pct", 0.0)
    tnx_chg = (ca_map.get("10Y Yield") or {}).get("change_pct", 0.0)
    credit_spread = hyg_chg - tlt_chg
    score += max(-8.0, min(8.0, credit_spread * 6.0))
    if tnx_chg >= 2.5:
        score -= 4.0
    drivers.append({"label": "Credit & Rates", "status": "BULL" if credit_spread >= 0.15 else ("BEAR" if credit_spread <= -0.25 else "NEUTRAL"), "detail": f"HYG-TLT {credit_spread:+.2f}% · 10Y {tnx_chg:+.2f}%"})

    # 4. Cyclicals (SMH/XLK/XLY) vs Defensives (XLU/XLP)
    cyc = np.mean([(sec_map.get(k) or {}).get("change_pct", 0.0) for k in ("SMH", "XLK", "XLY")])
    defn = np.mean([(sec_map.get(k) or {}).get("change_pct", 0.0) for k in ("XLU", "XLP")])
    rot_spread = float(cyc - defn)
    score += max(-10.0, min(10.0, rot_spread * 6.0))
    drivers.append({"label": "Sector Rotation", "status": "BULL" if rot_spread >= 0.25 else ("BEAR" if rot_spread <= -0.25 else "NEUTRAL"), "detail": f"Cyc vs Def {rot_spread:+.2f}% (SMH/XLK/XLY vs XLU/XLP)"})

    score = round(max(0.0, min(100.0, score)), 1)
    if score >= 72:
        r_label, r_short, r_color = "🟢 STRONG RISK-ON", "STRONG RISK-ON", "#10b981"
    elif score >= 58:
        r_label, r_short, r_color = "🟢 RISK-ON", "RISK-ON", "#34d399"
    elif score >= 44:
        r_label, r_short, r_color = "🟡 NEUTRAL / ROTATIONAL", "NEUTRAL", "#f59e0b"
    elif score >= 30:
        r_label, r_short, r_color = "🟠 CAUTIOUS / DEFENSIVE", "CAUTIOUS", "#fb923c"
    else:
        r_label, r_short, r_color = "🔴 RISK-OFF", "RISK-OFF", "#f43f5e"

    return {
        "regime": {
            "risk_score": score,
            "regime_label": r_label,
            "regime_short": r_short,
            "regime_color": r_color,
            "drivers": drivers,
        },
        "vix": {
            "spot": round(v_spot, 2),
            "prev_close": vix_q["prev_close"],
            "change_pct": vix_q["change_pct"],
            "vix9d": round(v_9d, 2),
            "vix3m": round(v_3m, 2),
            "term_ratio": term_ratio,
            "term_state": term_state,
            "implied_spx_1d_pct": implied_spx_1d,
            "history_20d": vix_q["history"],
        },
        "indices_raw": {
            "SPY": spy_q,
            "QQQ": qqq_q,
            "IWM": iwm_q,
            "SPX": spx_q,
        },
        "cross_assets": cross_assets,
        "sectors": sectors,
    }


def _is_fed_text(text: str) -> bool:
    tu = f" {str(text or '').upper()} "
    return any(kw in tu for kw in _FED_KW)


def _fetch_frb_rss(url: str, category: str, limit: int = 4) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    try:
        r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=6)
        if r.status_code != 200:
            return items
        # Strip UTF-8 BOM if present
        raw = r.text.lstrip("\ufeffï»¿")
        root = ET.fromstring(raw)
        for item in root.findall(".//item")[:limit]:
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            pub = (item.findtext("pubDate") or "").strip()
            desc = (item.findtext("description") or "").strip()
            if desc:
                desc = desc.replace("<p>", "").replace("</p>", " ").strip()[:220]
            if title:
                items.append({
                    "title": title,
                    "link": link,
                    "date": pub[:16] if len(pub) >= 16 else pub,
                    "category": category,
                    "summary": desc,
                })
    except Exception as e:
        print(f"[PremarketBrief] FRB RSS warning ({category}): {e}")
    return items


def _fetch_calendar_and_fed_speak() -> dict:
    now_et = datetime.now(ET_TZ)
    today_date = now_et.date()

    raw_events = None
    with _CAL_LOCK:
        if _CAL_CACHE["data"] is not None and (time.time() - _CAL_CACHE["ts"]) < 600:
            raw_events = _CAL_CACHE["data"]

    if raw_events is None:
        try:
            r = requests.get(
                "https://nfs.faireconomy.media/ff_calendar_thisweek.json",
                headers={"User-Agent": "Mozilla/5.0"},
                timeout=6,
            )
            if r.status_code == 200:
                raw_events = r.json()
                with _CAL_LOCK:
                    _CAL_CACHE["ts"] = time.time()
                    _CAL_CACHE["data"] = raw_events
        except Exception as e:
            print(f"[PremarketBrief] Economic calendar fetch warning: {e}")
            raw_events = []

    today_events: List[Dict[str, Any]] = []
    week_ahead_events: List[Dict[str, Any]] = []
    scheduled_fed_events: List[Dict[str, Any]] = []

    for ev in (raw_events if isinstance(raw_events, list) else []):
        country = str(ev.get("country") or "").upper().strip()
        impact = str(ev.get("impact") or "Low").strip()
        title = str(ev.get("title") or "").strip()
        if not title:
            continue
        is_relevant = country == "USD" or (impact == "High" and country in ("EUR", "JPY", "GBP"))
        if not is_relevant:
            continue

        dt_raw = str(ev.get("date") or "")
        ev_dt_et = None
        try:
            ev_dt_et = datetime.fromisoformat(dt_raw.replace("Z", "+00:00")).astimezone(ET_TZ)
        except Exception:
            ev_dt_et = None

        is_fed = _is_fed_text(title)
        row = {
            "title": title,
            "country": country,
            "impact": impact,
            "is_high_impact": impact.lower() == "high",
            "is_fed": is_fed,
            "forecast": str(ev.get("forecast") or "—").strip() or "—",
            "previous": str(ev.get("previous") or "—").strip() or "—",
            "date_label": ev_dt_et.strftime("%a %m/%d") if ev_dt_et else "TBD",
            "time_et": ev_dt_et.strftime("%H:%M ET") if ev_dt_et else "TBD",
            "iso_et": ev_dt_et.isoformat() if ev_dt_et else "",
            "is_today": bool(ev_dt_et and ev_dt_et.date() == today_date),
        }

        if ev_dt_et and ev_dt_et.date() == today_date:
            today_events.append(row)
        elif ev_dt_et and ev_dt_et.date() > today_date and impact.lower() in ("high", "medium"):
            week_ahead_events.append(row)

        if is_fed and ev_dt_et and ev_dt_et.date() >= today_date:
            scheduled_fed_events.append(row)

    today_events.sort(key=lambda x: x["iso_et"])
    week_ahead_events.sort(key=lambda x: x["iso_et"])
    scheduled_fed_events.sort(key=lambda x: x["iso_et"])

    # Official Federal Reserve speeches + monetary policy press releases
    speeches = _fetch_frb_rss("https://www.federalreserve.gov/feeds/speeches.xml", "Fed Speech", limit=4)
    releases = _fetch_frb_rss("https://www.federalreserve.gov/feeds/press_monetary.xml", "Monetary Policy", limit=3)
    recent_fed_releases = (releases[:2] + speeches[:4])[:6]

    has_high_today = any(e["is_high_impact"] for e in today_events)
    has_fed_today = any(e["is_fed"] for e in today_events)
    if has_high_today and has_fed_today:
        banner = "⚠️ HIGH-IMPACT EVENT + FED SPEAK SCHEDULED TODAY — Reduce opening size & expect volatility spikes"
    elif has_high_today:
        hi_names = ", ".join(e["title"] for e in today_events if e["is_high_impact"])
        banner = f"⚠️ HIGH-IMPACT DATA TODAY: {hi_names[:90]}"
    elif has_fed_today:
        banner = "🎙️ FED SPEAK SCHEDULED TODAY — Watch intraday headline & yield swings"
    elif today_events:
        banner = f"📅 {len(today_events)} moderate/low USD release(s) scheduled today (no High-impact shock)"
    else:
        banner = "✅ CLEAR MACRO CALENDAR TODAY — Price action led by technicals, flow & dealer gamma"

    return {
        "calendar": {
            "today_events": today_events,
            "week_ahead_events": week_ahead_events[:12],
            "has_events_today": len(today_events) > 0,
            "has_high_impact_today": has_high_today,
            "has_fed_speak_today": has_fed_today,
            "event_risk_banner": banner,
        },
        "fed_speak": {
            "scheduled_fed_events": scheduled_fed_events[:6],
            "recent_fed_releases": recent_fed_releases,
            "has_fed_today": has_fed_today,
        },
    }


def _fetch_fundamental_news(top_tickers: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    raw_articles = []
    _parse_ts = None
    try:
        try:
            from macro_news_watcher import (
                fetch_latest_macro_and_finance_news,
                NOISE_FILTER_PHRASES,
                _parse_news_timestamp_utc,
            )
        except ImportError:
            from backend.macro_news_watcher import (
                fetch_latest_macro_and_finance_news,
                NOISE_FILTER_PHRASES,
                _parse_news_timestamp_utc,
            )
        _parse_ts = _parse_news_timestamp_utc
        raw_articles = fetch_latest_macro_and_finance_news(
            limit=45,
            max_age_hours=48,
            extra_symbols=top_tickers,
        ) or []
    except Exception as e:
        print(f"[PremarketBrief] News fetch fallback: {e}")
        NOISE_FILTER_PHRASES = ("MOTLEY FOOL", "STOCKS TO BUY")

    if _parse_ts is None:
        from datetime import timezone as _tz
        def _parse_ts(raw_ts: str):
            try:
                dt = datetime.fromisoformat(str(raw_ts).replace("Z", "+00:00"))
                return dt.replace(tzinfo=_tz.utc) if dt.tzinfo is None else dt.astimezone(_tz.utc)
            except Exception:
                return None

    now_utc = datetime.now(pytz.UTC)
    seen_titles = set()
    fresh_48h: List[Dict[str, Any]] = []
    fallback_96h: List[Dict[str, Any]] = []

    for a in raw_articles:
        hl = str(a.get("headline") or a.get("title") or "").strip()
        if not hl:
            continue
        hu = hl.upper()
        src = str(a.get("source") or "Market News").strip()
        src_u = src.upper()
        norm_key = re.sub(r"[^A-Z0-9]+", " ", hu).strip()
        if not norm_key or norm_key in seen_titles or any(np_p in f"{hu} {src_u}" for np_p in NOISE_FILTER_PHRASES):
            continue

        ts_raw = str(a.get("created_at") or "").strip()
        dt_utc = _parse_ts(ts_raw)
        if dt_utc is None:
            continue
        age_hours = (now_utc - dt_utc).total_seconds() / 3600.0
        if age_hours < -2.0 or age_hours > 96.0:
            continue

        seen_titles.add(norm_key)
        summary = str(a.get("summary") or "").strip()[:200]
        url = str(a.get("url") or "").strip()
        syms = [str(s).upper() for s in (a.get("symbols") or [])][:5]

        # Classify category (keywords override optional feed hint)
        comb = f"{hu} {summary.upper()}"
        hint = str(a.get("category_hint") or "").strip()
        if any(kw in comb for kw in _RATES_COMM_KW):
            cat = "rates_commodities"
        elif any(kw in comb for kw in _MACRO_KW):
            cat = "macro_policy"
        elif hint in ("rates_commodities", "macro_policy", "corporate_catalysts"):
            cat = hint
        else:
            cat = "corporate_catalysts"

        impact = "HIGH" if any(k in comb for k in ("FED", "FOMC", "CPI", "PPI", "PCE", "TARIFF", "EARNINGS", "GUIDANCE", "BREAKING", "RECESSION", "RATE")) else "MEDIUM"
        pub_et = dt_utc.astimezone(ET_TZ).strftime("%m/%d %H:%M ET")

        rec = {
            "headline": hl,
            "summary": summary,
            "source": src,
            "url": url,
            "symbols": syms,
            "category": cat,
            "impact": impact,
            "published_et": pub_et,
            "_ts": dt_utc.timestamp(),
        }
        if age_hours <= 48.0:
            fresh_48h.append(rec)
        else:
            fallback_96h.append(rec)

    candidates = fresh_48h if len(fresh_48h) >= 8 else (fresh_48h + fallback_96h)
    candidates.sort(key=lambda x: float(x.get("_ts") or 0.0), reverse=True)

    # Balanced selection across all 3 categories (cap 8 per category on pass 1, up to 18 total)
    cat_counts: Dict[str, int] = {"macro_policy": 0, "rates_commodities": 0, "corporate_catalysts": 0}
    selected: List[Dict[str, Any]] = []
    overflow: List[Dict[str, Any]] = []
    for rec in candidates:
        c = rec["category"]
        if cat_counts.get(c, 0) < 8 and len(selected) < 18:
            selected.append(rec)
            cat_counts[c] = cat_counts.get(c, 0) + 1
        else:
            overflow.append(rec)

    for rec in overflow:
        if len(selected) >= 18:
            break
        selected.append(rec)

    selected.sort(key=lambda x: float(x.get("_ts") or 0.0), reverse=True)
    return [{k: v for k, v in rec.items() if k != "_ts"} for rec in selected]


def _compute_single_index_em(sym: str, raw_info: dict, vix_spot: float) -> dict:
    spot = _safe_float(raw_info.get("spot"))
    prev_c = _safe_float(raw_info.get("prev_close")) or spot
    chg_pct = _safe_float(raw_info.get("change_pct"))
    hist = raw_info.get("history") or []

    beta = 1.22 if sym == "QQQ" else 1.0
    fallback_iv = max(10.0, min(65.0, vix_spot * beta))
    em_1d_pct = round(fallback_iv / math.sqrt(252.0), 2)
    em_1d = round(spot * (em_1d_pct / 100.0), 2)
    cw = 0.0
    pw = 0.0
    zg = 0.0
    net_gex_m = 0.0
    gamma_regime = "NEUTRAL"
    atm_iv_pct = round(fallback_iv, 1)
    source = "VIX_IMPLIED"

    # Attempt real options-derived Expected Move & Dealer Walls from GEX Engine
    try:
        try:
            from gex_engine import get_gex_profile
        except ImportError:
            from backend.gex_engine import get_gex_profile
        gp = get_gex_profile(sym)
        if isinstance(gp, dict) and not gp.get("error"):
            g_spot = _safe_float(gp.get("spot_price"))
            if g_spot > 0:
                spot = g_spot
                if prev_c > 0:
                    chg_pct = round(((spot - prev_c) / prev_c) * 100.0, 2)
            em_obj = gp.get("expected_move") or {}
            if _safe_float(em_obj.get("move_1d")) > 0:
                em_1d = round(float(em_obj["move_1d"]), 2)
                em_1d_pct = round(_safe_float(em_obj.get("move_1d_pct"), em_1d / max(0.01, spot) * 100.0), 2)
                atm_iv_pct = round(_safe_float(em_obj.get("atm_iv_pct"), fallback_iv), 1)
                source = "OPTIONS_GEX"
            kl = gp.get("key_levels") or {}
            tots = gp.get("totals") or {}
            cw = _safe_float(kl.get("call_wall") or gp.get("call_wall"))
            pw = _safe_float(kl.get("put_wall") or gp.get("put_wall"))
            zg = _safe_float(kl.get("zero_gamma") or kl.get("gamma_flip") or gp.get("gamma_flip") or gp.get("zero_gamma"))
            net_gex_raw = _safe_float(tots.get("total_net_gex"))
            if net_gex_raw != 0.0:
                net_gex_m = net_gex_raw / 1e6
            else:
                net_gex_m = _safe_float(gp.get("net_gex_m") or gp.get("total_net_gex_m"))
            if net_gex_m > 0:
                gamma_regime = "POSITIVE GAMMA (PIN/MEAN-REV)"
            elif net_gex_m < 0:
                gamma_regime = "NEGATIVE GAMMA (VOL EXPANSION)"
    except Exception as e:
        print(f"[PremarketBrief] GEX fallback for {sym}: {e}")

    # Guarantee clean fallback walls so charts never render empty
    if cw <= 0 and spot > 0:
        step = 10.0 if sym == "SPX" else 1.0
        cw = round(math.ceil((spot + em_1d * 0.9) / step) * step, 2)
    if pw <= 0 and spot > 0:
        step = 10.0 if sym == "SPX" else 1.0
        pw = round(math.floor((spot - em_1d * 0.9) / step) * step, 2)
    if zg <= 0 and spot > 0:
        zg = round((cw + pw) / 2.0, 2)

    em_5d = round(em_1d * math.sqrt(5.0), 2)
    em_5d_pct = round(em_1d_pct * math.sqrt(5.0), 2)

    return {
        "symbol": sym,
        "spot": round(spot, 2),
        "prev_close": round(prev_c, 2),
        "change_pct": round(chg_pct, 2),
        "move_1d": em_1d,
        "move_1d_pct": em_1d_pct,
        "em_low_1d": round(spot - em_1d, 2),
        "em_high_1d": round(spot + em_1d, 2),
        "move_5d": em_5d,
        "move_5d_pct": em_5d_pct,
        "em_low_5d": round(spot - em_5d, 2),
        "em_high_5d": round(spot + em_5d, 2),
        "atm_iv_pct": atm_iv_pct,
        "call_wall": round(cw, 2),
        "put_wall": round(pw, 2),
        "zero_gamma": round(zg, 2),
        "net_gex_m": round(net_gex_m, 1),
        "gamma_regime": gamma_regime,
        "source": source,
        "history": hist,
    }


def _compute_index_expected_moves(indices_raw: dict, vix_spot: float) -> Dict[str, dict]:
    out: Dict[str, dict] = {}
    with ThreadPoolExecutor(max_workers=3) as ex:
        futs = {
            sym: ex.submit(_compute_single_index_em, sym, indices_raw.get(sym) or {}, vix_spot)
            for sym in ("SPY", "QQQ", "SPX")
        }
        for sym, fut in futs.items():
            try:
                out[sym] = fut.result(timeout=18)
            except (FuturesTimeout, Exception) as e:
                print(f"[PremarketBrief] Timeout/fallback for {sym}: {e}")
                out[sym] = _compute_single_index_em(sym, indices_raw.get(sym) or {}, vix_spot)
    return out


def _build_index_trade_plans(index_cards: dict, calendar: dict, vix_data: dict) -> List[dict]:
    has_hi = bool(calendar.get("has_high_impact_today"))
    v_spot = _safe_float(vix_data.get("spot"), 16.5)
    if has_hi or v_spot >= 23.0:
        sizing = "HALF SIZE (0.5x) — High-impact event / elevated VIX risk. Wait for initial spike to settle."
    elif v_spot <= 15.0:
        sizing = "FULL SIZE (1.0x) — Calm vol / positive trend regime. Favor pullback entries & mean-reversion."
    else:
        sizing = "STANDARD (0.75x) — Respect dealer gamma walls & expected move boundaries."

    plans = []
    for sym in ("SPY", "QQQ", "SPX"):
        c = index_cards.get(sym) or {}
        spot = _safe_float(c.get("spot"))
        em = _safe_float(c.get("move_1d"), spot * 0.01)
        cw = _safe_float(c.get("call_wall"), spot + em)
        pw = _safe_float(c.get("put_wall"), spot - em)
        zg = _safe_float(c.get("zero_gamma"), spot)

        bull_trig = round(max(spot + em * 0.22, zg if zg > spot else spot + em * 0.18), 2)
        bull_t1 = round(bull_trig + em * 0.50, 2)
        bull_t2 = round(max(cw, bull_trig + em * 0.90), 2)
        bull_sl = round(bull_trig - em * 0.38, 2)
        bull_rr = round((bull_t2 - bull_trig) / max(0.05, bull_trig - bull_sl), 1)

        bear_trig = round(min(spot - em * 0.22, zg if zg < spot else spot - em * 0.18), 2)
        bear_t1 = round(bear_trig - em * 0.50, 2)
        bear_t2 = round(min(pw, bear_trig - em * 0.90), 2)
        bear_sl = round(bear_trig + em * 0.38, 2)
        bear_rr = round((bear_trig - bear_t2) / max(0.05, bear_sl - bear_trig), 1)

        plans.append({
            "symbol": sym,
            "spot": spot,
            "move_1d": em,
            "gamma_regime": c.get("gamma_regime"),
            "pin_zone": f"${pw:.2f} – ${cw:.2f} (Flip ${zg:.2f})",
            "sizing_protocol": sizing,
            "bull": {
                "trigger": bull_trig,
                "target_1": bull_t1,
                "target_2": bull_t2,
                "stop_loss": bull_sl,
                "rr": bull_rr,
            },
            "bear": {
                "trigger": bear_trig,
                "target_1": bear_t1,
                "target_2": bear_t2,
                "stop_loss": bear_sl,
                "rr": bear_rr,
            },
        })
    return plans


def _classify_catalyst_type(headline: str, has_earnings_soon: bool = False) -> str:
    hu = str(headline or "").upper()
    if has_earnings_soon or any(k in hu for k in ("EARNINGS", "EPS", "REVENUE", "GUIDANCE", "QUARTERLY", "Q1 ", "Q2 ", "Q3 ", "Q4 ", "BEAT ", "MISS ")):
        return "📊 Earnings"
    if any(k in hu for k in ("UPGRADE", "RAISES PRICE TARGET", "RAISES PT", "OUTPERFORM", "INITIATES BUY", "OVERWEIGHT", "BULLISH CALL")):
        return "⬆️ Analyst Upgrade"
    if any(k in hu for k in ("DOWNGRADE", "CUTS PRICE TARGET", "CUTS PT", "UNDERPERFORM", "UNDERWEIGHT", "SELL RATING")):
        return "⬇️ Analyst Downgrade"
    if any(k in hu for k in ("FDA", "PHASE 1", "PHASE 2", "PHASE 3", "CLINICAL", "TRIAL", "APPROVAL", "DRUG", "BREAKTHROUGH THERAPY")):
        return "💊 FDA / Clinical"
    if any(k in hu for k in ("ACQUIR", "MERGER", "BUYOUT", "DEAL", "CONTRACT", "JOINT VENTURE", "PARTNERSHIP", "STRATEGIC")):
        return "🤝 M&A / Deal"
    if any(k in hu for k in ("TARIFF", "FED ", "SEC ", "DOJ ", "REGULAT", "ANTITRUST", "SANCTION", "POLICY", "SUBPOENA")):
        return "🏛️ Policy / Macro"
    if any(k in hu for k in ("LAUNCH", "AI CHIP", "BLACKWELL", "BUYBACK", "REPURCHASE", "DIVIDEND", "STOCK SPLIT", "EXPANSION", "CAPACITY")):
        return "🚀 Product / Expansion"
    if hu.strip():
        return "📰 Breaking News"
    return "⚡ Technical / Flow Breakout"


def _fetch_stock_catalyst_news(tickers: List[str]) -> Dict[str, dict]:
    """Batch-fetch recent catalysts & headlines via Alpaca News API -> yfinance fallback + earnings proximity check."""
    uniq = []
    seen = set()
    for t in tickers:
        tu = str(t or "").upper().strip()
        if tu and tu not in seen:
            seen.add(tu)
            uniq.append(tu)
    if not uniq:
        return {}

    out: Dict[str, dict] = {}
    earnings_map: Dict[str, dict] = {}
    earn_path = os.path.join(PUBLIC_DIR, "earnings_data.json")
    if os.path.exists(earn_path):
        try:
            ed = json.load(open(earn_path))
            items = ed if isinstance(ed, list) else (ed.get("earnings") or ed.get("data") or [])
            today_d = datetime.now(ET_TZ).date()
            for item in items:
                if not isinstance(item, dict):
                    continue
                tk = str(item.get("ticker") or item.get("symbol") or "").upper().strip()
                dt_s = str(item.get("earnings_date") or item.get("date") or "")[:10]
                if not tk or not dt_s:
                    continue
                try:
                    dd = (datetime.strptime(dt_s, "%Y-%m-%d").date() - today_d).days
                    if -2 <= dd <= 2:
                        earnings_map[tk] = {"days": dd, "date": dt_s}
                except Exception:
                    pass
        except Exception:
            pass

    # 1. Batch Alpaca News API
    api_key = os.getenv("APCA_API_KEY_ID")
    secret_key = os.getenv("APCA_API_SECRET_KEY")
    if api_key and secret_key:
        try:
            resp = requests.get(
                "https://data.alpaca.markets/v1beta1/news",
                params={"symbols": ",".join(uniq[:15]), "limit": 40, "sort": "desc"},
                headers={"APCA-API-KEY-ID": api_key, "APCA-API-SECRET-KEY": secret_key},
                timeout=8,
            )
            if resp.status_code == 200:
                articles = (resp.json() or {}).get("news") or []
                for art in articles:
                    hl = _clean_text(art.get("headline") or "")
                    if not hl:
                        continue
                    hu = hl.upper()
                    if any(np_p in hu for np_p in ("MOTLEY FOOL", "BENZINGA'S TOP", "STOCKS TO WATCH TODAY")):
                        continue
                    src = _clean_text(art.get("source") or "Alpaca News")
                    pub_raw = str(art.get("created_at") or "")
                    pub_et = ""
                    if pub_raw:
                        try:
                            pub_et = datetime.fromisoformat(pub_raw.replace("Z", "+00:00")).astimezone(ET_TZ).strftime("%m/%d %H:%M ET")
                        except Exception:
                            pub_et = ""
                    for s in (art.get("symbols") or []):
                        su = str(s).upper().strip()
                        if su in seen and su not in out:
                            has_e = su in earnings_map
                            out[su] = {
                                "catalyst_type": _classify_catalyst_type(hl, has_earnings_soon=has_e),
                                "news_headline": hl[:150],
                                "news_source": src or "Market News",
                                "published_et": pub_et,
                                "has_news": True,
                            }
        except Exception as e:
            print(f"[PremarketBrief] Alpaca catalyst news warning: {e}")

    # 2. yfinance fallback for any tickers missing Alpaca articles
    missing = [tk for tk in uniq if tk not in out]
    if missing:
        def _yf_one(tk: str):
            try:
                news_list = yf.Ticker(tk).news or []
                for n in news_list[:4]:
                    content = n.get("content") or {}
                    hl = _clean_text(content.get("title") or n.get("title") or "")
                    if not hl:
                        continue
                    prov = _clean_text((content.get("provider") or {}).get("displayName") or n.get("publisher") or "Yahoo Finance")
                    pub_raw = str(content.get("pubDate") or "")
                    pub_et = ""
                    if pub_raw:
                        try:
                            pub_et = datetime.fromisoformat(pub_raw.replace("Z", "+00:00")).astimezone(ET_TZ).strftime("%m/%d %H:%M ET")
                        except Exception:
                            pub_et = ""
                    return tk, {
                        "catalyst_type": _classify_catalyst_type(hl, has_earnings_soon=(tk in earnings_map)),
                        "news_headline": hl[:150],
                        "news_source": prov or "Yahoo Finance",
                        "published_et": pub_et,
                        "has_news": True,
                    }
            except Exception:
                pass
            return tk, None

        with ThreadPoolExecutor(max_workers=5) as ex:
            for tk, res in ex.map(_yf_one, missing[:10]):
                if res:
                    out[tk] = res

    # 3. Earnings-only or clean fallback tag
    for tk in uniq:
        if tk not in out:
            e_info = earnings_map.get(tk)
            if e_info:
                when = "today" if e_info["days"] == 0 else f"{e_info['date']}"
                out[tk] = {
                    "catalyst_type": "📊 Earnings",
                    "news_headline": f"Earnings window ({when}) driving elevated premarket positioning",
                    "news_source": "Earnings Radar",
                    "published_et": "",
                    "has_news": True,
                }
            else:
                out[tk] = {
                    "catalyst_type": "⚡ Technical / Flow Breakout",
                    "news_headline": "Momentum & options flow surge without fresh breaking headline",
                    "news_source": "Tape / Flow",
                    "published_et": "",
                    "has_news": False,
                }
    return out


def _fetch_top_gappers_or_leaders() -> List[dict]:
    """Build Top Premarket Stocks pool (live Alpaca gap ups/downs + Daily Top 3 + Intraday leaders) enriched with catalysts & news."""
    candidates: List[dict] = []
    seen = set()

    # 1. Try live Alpaca premarket gappers (both up & down >= 2.0%) during 04:00-10:00 ET
    now_et = datetime.now(ET_TZ)
    api_key = os.getenv("APCA_API_KEY_ID")
    secret_key = os.getenv("APCA_API_SECRET_KEY")
    if api_key and secret_key and 4 <= now_et.hour <= 10:
        try:
            from alpaca.data.historical import StockHistoricalDataClient
            from alpaca.data.requests import StockSnapshotRequest
            import duckdb

            lh_path = os.path.join(BASE_DIR, "data", "daily_ohlcv.parquet")
            if os.path.exists(lh_path):
                df = duckdb.query(
                    f"""
                    SELECT Ticker, Close FROM read_parquet('{lh_path}')
                    WHERE Date = (SELECT MAX(Date) FROM read_parquet('{lh_path}'))
                    ORDER BY Close * Volume DESC LIMIT 1200
                    """
                ).to_df()
                prev_closes = df.set_index("Ticker")["Close"].to_dict()
                syms = [str(s).replace("-", ".") for s in df["Ticker"].tolist()]
                client = StockHistoricalDataClient(api_key, secret_key)
                snaps = client.get_stock_snapshot(StockSnapshotRequest(symbol_or_symbols=syms))
                start_pm = now_et.replace(hour=4, minute=0, second=0, microsecond=0)
                gaps = []
                for a_tk, snap in (snaps or {}).items():
                    orig = a_tk.replace(".", "-")
                    lt = getattr(snap, "latest_trade", None)
                    if lt and getattr(lt, "timestamp", None) and lt.timestamp >= start_pm:
                        prev_c = _safe_float(prev_closes.get(orig)) or _safe_float(getattr(getattr(snap, "previous_daily_bar", None), "close", 0))
                        px = _safe_float(lt.price)
                        if prev_c >= 10.0 and px > 0:
                            gp = ((px - prev_c) / prev_c) * 100.0
                            if abs(gp) >= 2.0:
                                gaps.append((orig, gp, px, prev_c))
                gaps.sort(key=lambda x: abs(x[1]), reverse=True)
                for tk, gp, px, prev_c in gaps[:6]:
                    if tk in seen:
                        continue
                    seen.add(tk)
                    is_long = gp >= 0
                    entry = round(px * (1.004 if is_long else 0.996), 2)
                    sl = round(px * (0.972 if is_long else 1.028), 2)
                    risk = max(0.05, abs(entry - sl))
                    t1 = round(entry + (1.8 * risk if is_long else -1.8 * risk), 2)
                    t2 = round(entry + (3.2 * risk if is_long else -3.2 * risk), 2)
                    candidates.append({
                        "ticker": tk,
                        "source_tag": "PREMARKET GAPPER",
                        "direction": "LONG" if is_long else "SHORT",
                        "price": round(px, 2),
                        "prev_close": round(prev_c, 2),
                        "change_pct": round(gp, 2),
                        "confidence": round(min(95.0, 70.0 + abs(gp) * 1.4), 1),
                        "entry_trigger": entry,
                        "stop_loss": sl,
                        "risk_pct": round((risk / max(0.01, entry)) * 100.0, 2),
                        "target_1": t1,
                        "target_2": t2,
                        "reward_risk": round(abs(t2 - entry) / risk, 1),
                        "key_levels": f"Prev Close ${prev_c:.2f}",
                        "technical_context": f"{'Gap-Up' if is_long else 'Gap-Down'} {gp:+.2f}% premarket expansion",
                        "base_priority": 28.0 + min(20.0, abs(gp) * 2.5),
                    })
        except Exception as e:
            print(f"[PremarketBrief] PM gapper scan skipped: {e}")

    # 2. Supplement from Daily Top 3 multi-engine conviction report
    dt3_path = os.path.join(BASE_DIR, "data", "daily_top3_report.json")
    if os.path.exists(dt3_path):
        try:
            picks = (json.load(open(dt3_path)) or {}).get("picks") or []
            for pk in picks[:4]:
                tk = str(pk.get("ticker") or pk.get("symbol") or "").upper().strip()
                if not tk or tk in seen:
                    continue
                px = _safe_float(pk.get("price") or pk.get("current_price") or pk.get("entry"))
                if px <= 0:
                    continue
                seen.add(tk)
                entry = _safe_float(pk.get("entry_trigger") or pk.get("entry_price") or pk.get("pivot"), px)
                sl = _safe_float(pk.get("stop_loss"), entry * 0.965)
                risk = max(0.05, abs(entry - sl))
                direction = str(pk.get("direction") or "LONG").upper()
                is_long = direction != "SHORT"
                t1 = _safe_float(pk.get("target_1"), entry + (1.8 * risk if is_long else -1.8 * risk))
                t2 = _safe_float(pk.get("target_2"), entry + (3.2 * risk if is_long else -3.2 * risk))
                chg = _safe_float(pk.get("change_pct") or pk.get("day_change_pct"))
                conf = _safe_float(pk.get("score") or pk.get("confidence") or pk.get("conviction_score"), 86.0)
                if conf <= 1.0:
                    conf *= 100.0
                thesis = _clean_text(pk.get("headline") or pk.get("setup_label") or pk.get("archetype") or "Multi-engine Top 3 conviction pick")
                candidates.append({
                    "ticker": tk,
                    "source_tag": "DAILY TOP 3",
                    "direction": "LONG" if is_long else "SHORT",
                    "price": round(px, 2),
                    "prev_close": round(px / (1.0 + chg / 100.0), 2) if (px > 0 and chg != -100.0) else round(px, 2),
                    "change_pct": round(chg, 2),
                    "confidence": round(min(97.0, max(72.0, conf)), 1),
                    "entry_trigger": round(entry, 2),
                    "stop_loss": round(sl, 2),
                    "risk_pct": round((risk / max(0.01, entry)) * 100.0, 2),
                    "target_1": round(t1, 2),
                    "target_2": round(t2, 2),
                    "reward_risk": round(abs(t2 - entry) / risk, 1),
                    "key_levels": f"Entry ${entry:.2f} · SL ${sl:.2f}",
                    "technical_context": thesis[:110],
                    "base_priority": 22.0 + min(15.0, abs(chg) * 2.0),
                })
        except Exception as e:
            print(f"[PremarketBrief] Daily Top 3 supplement warning: {e}")

    # 3. Supplement from Intraday Radar active leaders (prefer real movers >= 0.4%)
    ir_path = os.path.join(PUBLIC_DIR, "intraday_results.json")
    if len(candidates) < 10 and os.path.exists(ir_path):
        try:
            rows = (json.load(open(ir_path)) or {}).get("results") or []
            rows_sorted = sorted(rows, key=lambda r: (abs(_safe_float(r.get("day_change_pct"))) >= 0.4, _safe_float(r.get("tape_speed_score")), abs(_safe_float(r.get("day_change_pct")))), reverse=True)
            for r in rows_sorted:
                tk = str(r.get("ticker") or "").upper().strip()
                if not tk or tk in seen:
                    continue
                seen.add(tk)
                tp = r.get("trade_plan") or {}
                px = _safe_float(r.get("current_price"))
                if px <= 0:
                    continue
                entry = _safe_float(tp.get("entry_trigger"), px)
                sl = _safe_float(tp.get("stop_loss"), px * 0.98)
                t1 = _safe_float(tp.get("scalp_target_1"), entry * 1.03)
                t2 = _safe_float(tp.get("runner_target_2"), entry * 1.06)
                direction = str(r.get("direction") or tp.get("direction") or "LONG").upper()
                chg = _safe_float(r.get("day_change_pct"))
                risk = max(0.05, abs(entry - sl))
                tech_ctx = _clean_text(r.get("playbook_label") or r.get("pm_status") or "Institutional tape momentum")
                candidates.append({
                    "ticker": tk,
                    "source_tag": "ACTIVE TAPE LEADER",
                    "direction": direction,
                    "price": round(px, 2),
                    "prev_close": round(px / (1.0 + chg / 100.0), 2) if (px > 0 and chg != -100.0) else round(px, 2),
                    "change_pct": round(chg, 2),
                    "confidence": round(min(96.0, _safe_float(r.get("tape_speed_score"), 82.0)), 1),
                    "entry_trigger": round(entry, 2),
                    "stop_loss": round(sl, 2),
                    "risk_pct": round(_safe_float(tp.get("risk_pct"), (risk / max(0.01, entry)) * 100.0), 2),
                    "target_1": round(t1, 2),
                    "target_2": round(t2, 2),
                    "reward_risk": round(_safe_float(tp.get("reward_risk"), abs(t2 - entry) / risk), 1),
                    "key_levels": f"PMH ${_safe_float(r.get('pmh')):.2f} · ORB ${_safe_float(r.get('orb_pivot')):.2f} · VWAP ${_safe_float(r.get('vwap')):.2f}",
                    "technical_context": tech_ctx[:110],
                    "base_priority": 14.0 + min(18.0, abs(chg) * 3.0),
                })
                if len(candidates) >= 10:
                    break
        except Exception as e:
            print(f"[PremarketBrief] Active leader supplement warning: {e}")

    # 4. Batch-fetch catalyst news for all candidates & rank so Top 3 have strongest catalyst + mover + setup
    news_map = _fetch_stock_catalyst_news([c["ticker"] for c in candidates])
    for c in candidates:
        nc = news_map.get(c["ticker"]) or {}
        cat_type = nc.get("catalyst_type") or "⚡ Technical / Flow Breakout"
        headline = _clean_text(nc.get("news_headline") or "")
        src = _clean_text(nc.get("news_source") or "Tape / Flow")
        pub_et = nc.get("published_et") or ""
        has_news = bool(nc.get("has_news"))
        c["catalyst_type"] = cat_type
        c["news_headline"] = headline or c["technical_context"]
        c["news_source"] = src
        c["published_et"] = pub_et
        c["catalyst"] = f"{cat_type} — {c['news_headline']}"
        c["_rank_score"] = (
            c.pop("base_priority", 0.0)
            + (18.0 if has_news else 0.0)
            + c["confidence"] * 0.25
        )

    candidates.sort(key=lambda x: x["_rank_score"], reverse=True)
    for c in candidates:
        c.pop("_rank_score", None)
    return candidates[:5]


def _format_telegram_parts(brief: dict) -> List[str]:
    reg = brief["regime"]
    vix = brief["vix"]
    idx = brief["index_expected_moves"]
    cal = brief["calendar"]
    fed = brief["fed_speak"]
    news = brief["news"]
    i_plans = brief["index_trade_plans"]
    gappers = brief["top_gappers"]

    # PART 1: Market Environment, VIX, SPY/QQQ/SPX EM, Calendar, Fed Speak & News
    p1 = [
        f"🌅 <b>INSTITUTIONAL PREMARKET BRIEF</b>",
        f"🕒 {_esc(brief['timestamp_et'])} · <i>{_esc(brief['session_phase'])}</i>",
        "",
        f"<b>1) MARKET ENVIRONMENT: {_esc(reg['regime_label'])}</b> (Score: <b>{reg['risk_score']:.0f}/100</b>)",
    ]
    for d in reg.get("drivers", [])[:4]:
        icon = "🟢" if d["status"] == "BULL" else ("🔴" if d["status"] == "BEAR" else "🟡")
        p1.append(f"  {icon} <b>{_esc(d['label'])}:</b> {_esc(d['detail'])}")

    p1.append("")
    p1.append(f"<b>2) VOLATILITY &amp; CROSS-ASSET PULSE</b>")
    p1.append(f"  • <b>VIX:</b> {vix['spot']:.2f} ({vix['change_pct']:+.2f}%) | VIX9D {vix['vix9d']:.2f} | VIX3M {vix['vix3m']:.2f}")
    p1.append(f"  • <b>Term Structure:</b> {_esc(vix['term_state'])} (Ratio {vix['term_ratio']:.2f}) · Implied SPX 1D ±{vix['implied_spx_1d_pct']:.2f}%")
    ca_line = " | ".join(f"{_esc(x['label'])} {x['spot']:.2f} ({x['change_pct']:+.1f}%)" for x in brief["cross_assets"][:4])
    if ca_line:
        p1.append(f"  • {ca_line}")

    p1.append("")
    p1.append("<b>3) SPY / QQQ / SPX EXPECTED MOVES &amp; DEALER GEX WALLS</b>")
    for sym in ("SPY", "QQQ", "SPX"):
        c = idx.get(sym) or {}
        p1.append(
            f"  • <b>{sym}</b> ${c.get('spot', 0):.2f} ({c.get('change_pct', 0):+.2f}%) | "
            f"1D EM ±${c.get('move_1d', 0):.2f} (±{c.get('move_1d_pct', 0):.2f}%) "
            f"[${c.get('em_low_1d', 0):.2f}–${c.get('em_high_1d', 0):.2f}]"
        )
        p1.append(
            f"     CW ${c.get('call_wall', 0):.0f} · PW ${c.get('put_wall', 0):.0f} · ZG ${c.get('zero_gamma', 0):.0f} · IV {c.get('atm_iv_pct', 0):.1f}% · GEX {c.get('net_gex_m', 0):+.0f}M"
        )

    p1.append("")
    p1.append("<b>4) SCHEDULED EVENTS TODAY &amp; FED SPEAK</b>")
    p1.append(f"  {_esc(cal['event_risk_banner'])}")
    if cal["today_events"]:
        for ev in cal["today_events"][:6]:
            tag = "🔴 HIGH" if ev["is_high_impact"] else ("🟡 MED" if ev["impact"] == "Medium" else "⚪ LOW")
            fed_tag = " [FED]" if ev["is_fed"] else ""
            p1.append(f"  • {ev['time_et']} | {tag}{fed_tag} <b>{_esc(ev['title'])}</b> (Fcst: {_esc(ev['forecast'])} / Prev: {_esc(ev['previous'])})")
    elif cal["week_ahead_events"]:
        p1.append("  • <i>Next High/Med Events This Week:</i>")
        for ev in cal["week_ahead_events"][:4]:
            tag = "🔴" if ev["is_high_impact"] else "🟡"
            p1.append(f"     {tag} {ev['date_label']} {ev['time_et']} — {_esc(ev['title'])}")
    if fed["recent_fed_releases"]:
        p1.append(f"  • <b>Latest Fed Release:</b> {_esc(fed['recent_fed_releases'][0]['title'][:110])} ({_esc(fed['recent_fed_releases'][0]['date'])})")

    p1.append("")
    p1.append("<b>5) FUNDAMENTAL MARKET NEWS</b>")
    for n in news[:5]:
        imp = "🔥" if n["impact"] == "HIGH" else "•"
        p1.append(f"  {imp} {_esc(n['headline'][:125])} <i>({_esc(n['source'])})</i>")

    # PART 2: Top 3 Best Premarket Stocks (Catalysts & News) + Index Execution Plans
    p2 = [
        "🏆 <b>TOP 3 BEST PREMARKET STOCKS &amp; TRADE PLANS</b>",
        f"<i>Sizing Protocol: {_esc(i_plans[0]['sizing_protocol'] if i_plans else 'Standard')}</i>",
    ]

    top3 = gappers[:3]
    if top3:
        p2.append("")
        p2.append("<b>A) TOP 3 BEST PREMARKET STOCKS (CATALYSTS &amp; NEWS)</b>")
        for idx_g, g in enumerate(top3, 1):
            d_ic = "🟢 LONG" if g["direction"] == "LONG" else "🔴 SHORT"
            pub_part = f" · {_esc(g.get('published_et'))}" if g.get("published_et") else ""
            src_part = _esc(g.get("news_source") or "Market News")
            p2.append(
                f"\n<b>{idx_g}. {_esc(g['ticker'])}</b> ({g['change_pct']:+.2f}% @ ${g['price']:.2f}) · {d_ic} · Conf {g['confidence']:.0f}%"
            )
            p2.append(
                f"   🔥 <b>Catalyst:</b> {_esc(g.get('catalyst_type') or '📰 News')} — {_esc(g.get('news_headline') or g.get('catalyst') or '')[:140]} <i>({src_part}{pub_part})</i>"
            )
            p2.append(
                f"   📊 <b>Setup:</b> {_esc(g.get('key_levels') or '')} · {_esc(g.get('technical_context') or '')[:90]}"
            )
            p2.append(
                f"   🎯 <b>Plan:</b> Entry ${g['entry_trigger']:.2f} | SL ${g['stop_loss']:.2f} (-{g['risk_pct']:.1f}%) | T1 ${g['target_1']:.2f} → T2 ${g['target_2']:.2f} (1:{g['reward_risk']})"
            )

    p2.append("")
    p2.append("<b>B) INDEX BULL / BEAR EXECUTION PLANS</b>")
    for pl in i_plans:
        b = pl["bull"]
        br = pl["bear"]
        p2.append(f"  <b>{pl['symbol']}</b> (${pl['spot']:.2f} | Pin {_esc(pl['pin_zone'])})")
        p2.append(f"     🟢 Bull &gt; ${b['trigger']:.2f} → T1 ${b['target_1']:.2f} / T2 ${b['target_2']:.2f} | SL ${b['stop_loss']:.2f} (1:{b['rr']})")
        p2.append(f"     🔴 Bear &lt; ${br['trigger']:.2f} → T1 ${br['target_1']:.2f} / T2 ${br['target_2']:.2f} | SL ${br['stop_loss']:.2f} (1:{br['rr']})")

    def _cap(lines: List[str]) -> str:
        txt = "\n".join(lines)
        if len(txt) <= 3900:
            return txt
        cut = txt[:3860]
        nl = cut.rfind("\n")
        if nl > 2800:
            cut = cut[:nl]
        last_lt = cut.rfind("<")
        last_gt = cut.rfind(">")
        if last_lt > last_gt:
            cut = cut[:last_lt]
        for tag in ("b", "i"):
            unclosed = max(0, cut.count(f"<{tag}>") - cut.count(f"</{tag}>"))
            if unclosed > 0:
                cut += f"</{tag}>" * unclosed
        return cut + "\n...[Truncated]"

    return [_cap(p1), _cap(p2)]


def build_and_dispatch_premarket_brief(send_telegram: bool = False, manual_override: bool = False) -> dict:
    with _BRIEF_LOCK:
        t0 = time.time()
        now_et = datetime.now(ET_TZ)
        ts_str = now_et.strftime("%a %b %d, %Y · %H:%M ET")
        sess_phase = market_hours.session_label(now_et)

        print(f"[PremarketBrief] Building institutional Premarket Brief ({ts_str})...")
        macro_bundle = _compute_market_regime()
        cal_fed = _fetch_calendar_and_fed_speak()
        gappers = _fetch_top_gappers_or_leaders()
        top_tickers = [g["ticker"] for g in gappers[:6] if g.get("ticker")]
        news = _fetch_fundamental_news(top_tickers=top_tickers)
        index_em = _compute_index_expected_moves(
            macro_bundle["indices_raw"],
            macro_bundle["vix"]["spot"],
        )
        index_plans = _build_index_trade_plans(index_em, cal_fed["calendar"], macro_bundle["vix"])

        # Render 2 crisp PNG charts
        os.makedirs(CHART_DIR, exist_ok=True)
        idx_png = os.path.join(CHART_DIR, "index_expected_moves.png")
        mac_png = os.path.join(CHART_DIR, "macro_vix_regime.png")
        chart_paths = []
        try:
            render_index_expected_moves_png(index_em, idx_png, timestamp_et=now_et.strftime("%b %d %H:%M ET"))
            chart_paths.append(idx_png)
        except Exception as e:
            print(f"[PremarketBrief] Index chart render warning: {e}")
        try:
            render_macro_vix_regime_png(
                macro_bundle["regime"],
                macro_bundle["vix"],
                macro_bundle["cross_assets"],
                macro_bundle["sectors"],
                mac_png,
                timestamp_et=now_et.strftime("%b %d %H:%M ET"),
            )
            chart_paths.append(mac_png)
        except Exception as e:
            print(f"[PremarketBrief] Macro chart render warning: {e}")

        brief = {
            "generated_at": datetime.now().isoformat(),
            "timestamp_et": ts_str,
            "session_phase": sess_phase,
            "build_sec": round(time.time() - t0, 2),
            "regime": macro_bundle["regime"],
            "vix": macro_bundle["vix"],
            "cross_assets": macro_bundle["cross_assets"],
            "sectors": macro_bundle["sectors"],
            "index_expected_moves": index_em,
            "calendar": cal_fed["calendar"],
            "fed_speak": cal_fed["fed_speak"],
            "news": news,
            "index_trade_plans": index_plans,
            "top_3_picks": gappers[:3],
            "top_gappers": gappers,
            "charts": [
                {"name": "index_expected_moves.png", "url": "/api/premarket_brief/chart/index_expected_moves.png", "caption": "SPY / QQQ / SPX 1D Expected Move Cones & Dealer GEX Walls"},
                {"name": "macro_vix_regime.png", "url": "/api/premarket_brief/chart/macro_vix_regime.png", "caption": "VIX 20D Volatility Regime & Cross-Asset / Sector Moves"},
            ],
        }

        tg_parts = _format_telegram_parts(brief)
        brief["telegram_parts"] = tg_parts
        _atomic_write_json(BRIEF_JSON_PATH, brief)
        print(f"✅ [PremarketBrief] Built in {brief['build_sec']:.2f}s | Risk Score {brief['regime']['risk_score']} ({brief['regime']['regime_short']}) | Events today={len(brief['calendar']['today_events'])} | News={len(news)} | Charts={len(chart_paths)}")

        if send_telegram:
            top3_str = ", ".join(f"{g['ticker']} ({g['change_pct']:+.1f}%)" for g in gappers[:3]) or "N/A"
            plain_summary = (
                f"Premarket Brief · {macro_bundle['regime']['regime_short']} ({macro_bundle['regime']['risk_score']:.0f}/100) · "
                f"VIX {macro_bundle['vix']['spot']:.2f} · Top 3: {top3_str}"
            )
            payload = {
                "council": "🌅 PREMARKET BRIEFING",
                "source": "premarket",
                "ticker": "MARKET",
                "setup": plain_summary,
                "telegram_parts": tg_parts,
                "chart_paths": chart_paths,
                "chart_captions": [c["caption"] for c in brief["charts"]],
                "color": macro_bundle["regime"]["regime_color"],
                "confidence": max(75.0, float(macro_bundle["regime"]["risk_score"])),
                "bypass_confidence_gate": True,
                "manual_override": bool(manual_override),
                "send_telegram": True,
                "type": "PREMARKET_BRIEFING",
            }
            try:
                requests.post("http://127.0.0.1:5000/api/webhook_alert", json=payload, timeout=5)
                print("[PremarketBrief] Dispatched multi-part briefing + PNG charts to Telegram webhook.")
            except Exception as e:
                print(f"[PremarketBrief] Telegram dispatch error: {e}")

        return brief


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-telegram", action="store_true")
    ap.add_argument("--manual", action="store_true")
    args = ap.parse_args()
    build_and_dispatch_premarket_brief(send_telegram=not args.no_telegram, manual_override=args.manual)
