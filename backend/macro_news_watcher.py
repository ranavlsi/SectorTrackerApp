import os
import re
import html
import json
import time
import hashlib
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from typing import List, Optional
import requests
import yfinance as yf
from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, '.env'))

CACHE_PATH = os.path.join(BASE_DIR, 'data', 'macro_news_sent_cache.json')
WEBHOOK_URL = "http://127.0.0.1:5000/api/webhook_alert"
CACHE_TTL_SEC = 72 * 3600

MACRO_KEYWORDS = (
    "CPI",
    "PPI",
    "PCE",
    "FOMC",
    "FEDERAL RESERVE",
    "FED CHAIR",
    "POWELL",
    "NONFARM PAYROLL",
    "PAYROLLS",
    "JOBS REPORT",
    "UNEMPLOYMENT RATE",
    "INITIAL JOBLESS",
    "GDP",
    "RATE CUT",
    "RATE HIKE",
    "INTEREST RATE",
    "INFLATION",
    "TREASURY YIELD",
    "RECESSION",
    "TARIFF",
    "TARIFFS",
    "ECB",
    "BANK OF JAPAN",
    "BOJ",
    "OPEC",
    "RETAIL SALES",
    "ISM MANUFACTURING",
    "ISM SERVICES",
    "PMI",
)

FINANCE_NEWS_KEYWORDS = (
    "BREAKING",
    "SEC ",
    "ANTITRUST",
    "ACQUISITION",
    "BUYOUT",
    "MERGER",
    "GUIDANCE",
    "DOWNGRADE",
    "UPGRADE",
    "BANKRUPTCY",
    "SANCTIONS",
    "EXPORT CONTROLS",
    "CIRCUIT BREAKER",
    "EARNINGS BEAT",
    "EARNINGS MISS",
    "STOCK SPLIT",
    "BUYBACK",
    "FDA APPROVAL",
)

NOISE_FILTER_PHRASES = (
    "STOCKS TO BUY",
    "MOTLEY FOOL",
    "ZACKS",
    "WHY YOU SHOULD",
    "COULD SOAR",
    "MIGHT BE THE",
    "TOP 3 STOCKS",
    "BEST DIVIDEND",
    "WALL STREET ANALYSTS THINK",
    "PREDICTION FOR",
    "STOCK QUOTE PRICE AND FORECAST",
    "WEISS RATINGS",
    "PREDICTION:",
    "INSURANCENEWSNET",
    "DIASORIN",
    "THERALASE",
    "QUESTCORP",
    "DIALIGHT",
    "DIAGNOSTYKA",
)

_TRUSTED_NEWS_PUBLISHERS = (
    "REUTERS",
    "BLOOMBERG",
    "WALL STREET JOURNAL",
    "WSJ",
    "CNBC",
    "FINANCIAL TIMES",
    "BARRON",
    "MARKETWATCH",
    "INVESTOR'S BUSINESS DAILY",
    "NASDAQ",
    "YAHOO FINANCE",
    "SEEKING ALPHA",
    "BENZINGA",
    "AP NEWS",
    "ASSOCIATED PRESS",
    "INVESTING.COM",
    "TIPRANKS",
    "THESTREET",
    "FORBES",
    "FORTUNE",
    "BUSINESS INSIDER",
    "FXSTREET",
    "TRADINGVIEW",
    "GLOBENEWSWIRE",
    "PR NEWSWIRE",
    "BUSINESS WIRE",
    "THE NEW YORK TIMES",
    "AXIOS",
    "MORNINGSTAR",
    "BARCHART",
    "24/7 WALL ST",
    "FISCAL.AI",
)

_COLLIDING_ETF_SYMBOLS = {"SPY", "QQQ", "TLT", "GLD", "USO", "DIA"}

_ALPACA_BELLWETHERS = (
    "NVDA", "AAPL", "MSFT", "AMZN", "META", "GOOGL", "TSLA", "AVGO", "AMD",
    "JPM", "GS", "XOM", "LLY", "WMT", "NFLX", "BA", "UNH", "CRM", "ORCL", "PLTR",
)

_SYMBOL_KW_MAP = (
    ("S&P 500", "SPY"),
    ("S&P500", "SPY"),
    ("SPY", "SPY"),
    ("NASDAQ", "QQQ"),
    ("QQQ", "QQQ"),
    ("TREASURY", "TLT"),
    ("BOND", "TLT"),
    ("10-YEAR", "TLT"),
    ("GOLD", "GLD"),
    ("CRUDE", "USO"),
    ("OIL", "USO"),
    ("WTI", "USO"),
    ("BRENT", "USO"),
    ("DOLLAR", "DXY"),
    ("DXY", "DXY"),
    ("BITCOIN", "BTC"),
    ("BTC", "BTC"),
    ("FOMC", "FED"),
    ("FEDERAL RESERVE", "FED"),
    ("POWELL", "FED"),
    ("FED ", "FED"),
    ("NVIDIA", "NVDA"),
    ("NVDA", "NVDA"),
    ("APPLE", "AAPL"),
    ("AAPL", "AAPL"),
    ("MICROSOFT", "MSFT"),
    ("MSFT", "MSFT"),
    ("AMAZON", "AMZN"),
    ("AMZN", "AMZN"),
    ("META", "META"),
    ("ALPHABET", "GOOGL"),
    ("GOOGLE", "GOOGL"),
    ("GOOGL", "GOOGL"),
    ("TESLA", "TSLA"),
    ("TSLA", "TSLA"),
    ("AMD", "AMD"),
    ("BROADCOM", "AVGO"),
    ("AVGO", "AVGO"),
    ("JPMORGAN", "JPM"),
    ("JPM", "JPM"),
    ("GOLDMAN", "GS"),
    ("EXXON", "XOM"),
    ("WALMART", "WMT"),
    ("NETFLIX", "NFLX"),
    ("BOEING", "BA"),
    ("PALANTIR", "PLTR"),
    ("ORACLE", "ORCL"),
    ("SALESFORCE", "CRM"),
    ("ELI LILLY", "LLY"),
)


def _kw_match(text_upper, kw):
    if re.match(r'^[A-Z0-9 ]+$', kw.strip()):
        pattern = r'\b' + re.escape(kw.strip()) + r'\b'
        return re.search(pattern, text_upper) is not None
    return kw in text_upper


def classify_headline(headline, summary="", source_name=""):
    """
    Classify a headline as ('MACRO_DATA', 'macro_data', tags) or
    ('FINANCE_NEWS', 'finance_news', tags), or (None, None, []) if fluff/routine.
    """
    title_u = str(headline or "").upper().strip()
    body_u = str(summary or "").upper().strip()
    src_u = str(source_name or "").upper().strip()
    combined = f"{title_u} {src_u}".strip()

    if not title_u:
        return None, None, []

    for noise in NOISE_FILTER_PHRASES:
        if noise in combined:
            return None, None, []

    macro_hits = [kw.strip() for kw in MACRO_KEYWORDS if _kw_match(title_u, kw) or _kw_match(body_u[:280], kw)]
    if macro_hits:
        return "MACRO_DATA", "macro_data", macro_hits[:3]

    news_hits = [kw.strip() for kw in FINANCE_NEWS_KEYWORDS if _kw_match(title_u, kw)]
    if news_hits:
        return "FINANCE_NEWS", "finance_news", news_hits[:3]

    return None, None, []


def _load_cache():
    try:
        if not os.path.exists(CACHE_PATH):
            return {}, True
        with open(CACHE_PATH, 'r') as f:
            raw = json.load(f) or {}
        cutoff = time.time() - CACHE_TTL_SEC
        cleaned = {str(k): float(v) for k, v in raw.items() if float(v) >= cutoff}
        return cleaned, False
    except Exception:
        return {}, True


def _save_cache(cache_map):
    try:
        os.makedirs(os.path.dirname(CACHE_PATH), exist_ok=True)
        tmp = CACHE_PATH + '.tmp'
        with open(tmp, 'w') as f:
            json.dump(cache_map, f)
        os.replace(tmp, CACHE_PATH)
    except Exception as e:
        print(f"[MacroNewsWatcher] cache save warning: {e}")


def _parse_news_timestamp_utc(raw_ts: str) -> Optional[datetime]:
    """Parse ISO-8601 or RFC-2822 timestamp string into timezone-aware UTC datetime."""
    if not raw_ts:
        return None
    s = str(raw_ts).strip()
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        pass
    try:
        dt = parsedate_to_datetime(s)
        if dt is None:
            return None
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def _is_trusted_publisher(source_name: str) -> bool:
    su = str(source_name or "").upper().strip()
    if not su:
        return False
    return any(p in su for p in _TRUSTED_NEWS_PUBLISHERS)


def _infer_news_symbols(title: str, default_sym: str = "MACRO") -> List[str]:
    tu = f" {str(title or '').upper()} "
    syms: List[str] = []
    for kw, sym in _SYMBOL_KW_MAP:
        if kw.strip().isalpha() and len(kw.strip()) <= 4 and not kw.endswith(" "):
            if re.search(r'\b' + re.escape(kw.strip()) + r'\b', tu):
                if sym not in syms:
                    syms.append(sym)
        elif kw in tu:
            if sym not in syms:
                syms.append(sym)
        if len(syms) >= 4:
            break
    return syms or [default_sym]


def _strip_publisher_suffix(title: str, publisher: str) -> str:
    t = html.unescape(str(title or "")).strip()
    pub = html.unescape(str(publisher or "")).strip()
    if pub:
        suffix = f" - {pub}"
        if t.lower().endswith(suffix.lower()):
            t = t[: -len(suffix)].strip()
            return t
    m = re.match(r"^(.*)\s+-\s+([^-\n]{2,45})$", t)
    if m and pub and pub.lower().startswith(m.group(2).strip().lower()[:6]):
        return m.group(1).strip()
    return t


def fetch_live_macro_rss_news(max_age_hours: int = 48, extra_fallback_hours: int = 96) -> List[dict]:
    """Fetch fresh US macro, rates/commodities, and corporate catalyst news from Google News RSS."""
    feeds = (
        (
            "macro_policy",
            "https://news.google.com/rss/search?q=(%22S%26P+500%22+OR+%22Nasdaq%22+OR+%22Fed%22+OR+%22FOMC%22+OR+%22Wall+Street%22+OR+%22stock+futures%22)+when:2d&hl=en-US&gl=US&ceid=US:en",
        ),
        (
            "rates_commodities",
            "https://news.google.com/rss/search?q=(%22Treasury+yield%22+OR+%22crude+oil%22+OR+%22gold+prices%22+OR+%22U.S.+dollar%22+OR+%22inflation%22)+when:2d&hl=en-US&gl=US&ceid=US:en",
        ),
        (
            "corporate_catalysts",
            "https://news.google.com/rss/search?q=(%22premarket%22+OR+%22earnings%22+OR+%22price+target%22+OR+%22upgrade%22+OR+%22downgrade%22)+(%22stock%22+OR+%22shares%22)+when:2d&hl=en-US&gl=US&ceid=US:en",
        ),
    )
    hdrs = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"}
    now_utc = datetime.now(timezone.utc)
    primary: List[dict] = []
    secondary: List[dict] = []

    for cat_hint, url in feeds:
        try:
            resp = requests.get(url, headers=hdrs, timeout=6)
            if resp.status_code != 200 or not resp.content:
                print(f"[MacroNewsWatcher] RSS {cat_hint} status={resp.status_code}")
                continue
            root = ET.fromstring(resp.content)
            for item in root.findall(".//item"):
                raw_title = (item.findtext("title") or "").strip()
                link = (item.findtext("link") or "").strip()
                pub_date = (item.findtext("pubDate") or "").strip()
                src_el = item.find("source")
                source = html.unescape(src_el.text).strip() if (src_el is not None and src_el.text) else ""
                if not raw_title or not source:
                    continue
                if not _is_trusted_publisher(source):
                    continue
                hl = _strip_publisher_suffix(raw_title, source)
                if not hl:
                    continue
                comb_u = f"{hl} {source}".upper()
                if any(np_p in comb_u for np_p in NOISE_FILTER_PHRASES):
                    continue
                dt_utc = _parse_news_timestamp_utc(pub_date)
                if dt_utc is None:
                    continue
                age_hours = (now_utc - dt_utc).total_seconds() / 3600.0
                if age_hours < -2.0 or age_hours > float(extra_fallback_hours):
                    continue
                art = {
                    "headline": hl,
                    "summary": "",
                    "source": source,
                    "url": link,
                    "symbols": _infer_news_symbols(hl, default_sym="MACRO" if cat_hint != "corporate_catalysts" else "US"),
                    "created_at": dt_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "category_hint": cat_hint,
                    "_ts": dt_utc.timestamp(),
                }
                if age_hours <= float(max_age_hours):
                    primary.append(art)
                else:
                    secondary.append(art)
        except Exception as e:
            print(f"[MacroNewsWatcher] RSS {cat_hint} warning: {e}")

    return primary + secondary


def fetch_latest_macro_and_finance_news(limit=25, max_age_hours=48, extra_symbols=None):
    """Fetch fresh market & macro headlines from Alpaca bellwethers + live Google News RSS."""
    now_utc = datetime.now(timezone.utc)
    primary_articles: List[dict] = []
    secondary_articles: List[dict] = []
    extra_fallback_hours = max(96, int(max_age_hours))

    # 1. Alpaca News across US mega-cap & sector bellwethers + top movers (NO colliding ETF symbols)
    api_key = os.getenv("APCA_API_KEY_ID")
    secret_key = os.getenv("APCA_API_SECRET_KEY")
    if api_key and secret_key:
        syms_list = list(_ALPACA_BELLWETHERS)
        for s in (extra_symbols or []):
            su = str(s or "").upper().strip()
            if su and su.isalpha() and 1 <= len(su) <= 5 and su not in _COLLIDING_ETF_SYMBOLS and su not in syms_list:
                syms_list.append(su)
        cutoff_iso = (now_utc - timedelta(hours=extra_fallback_hours)).strftime("%Y-%m-%dT%H:%M:%SZ")
        try:
            resp = requests.get(
                "https://data.alpaca.markets/v1beta1/news",
                params={
                    "symbols": ",".join(syms_list[:28]),
                    "limit": 25,
                    "start": cutoff_iso,
                    "sort": "desc",
                },
                headers={
                    "APCA-API-KEY-ID": api_key,
                    "APCA-API-SECRET-KEY": secret_key,
                },
                timeout=8,
            )
            if resp.status_code == 200:
                for art in (resp.json() or {}).get("news", []):
                    hl = html.unescape(str(art.get("headline") or "").strip())
                    if not hl:
                        continue
                    src = str(art.get("source") or "Alpaca News").strip()
                    comb_u = f"{hl} {src}".upper()
                    if any(np_p in comb_u for np_p in NOISE_FILTER_PHRASES):
                        continue
                    dt_utc = _parse_news_timestamp_utc(str(art.get("created_at") or ""))
                    if dt_utc is None:
                        continue
                    age_hours = (now_utc - dt_utc).total_seconds() / 3600.0
                    if age_hours < -2.0 or age_hours > float(extra_fallback_hours):
                        continue
                    clean_syms = [
                        str(x).upper() for x in (art.get("symbols") or [])
                        if str(x).upper() not in _COLLIDING_ETF_SYMBOLS
                    ][:5]
                    item = {
                        "headline": hl,
                        "summary": html.unescape(str(art.get("summary") or "").strip()),
                        "source": src,
                        "url": str(art.get("url") or "").strip(),
                        "symbols": clean_syms or _infer_news_symbols(hl, default_sym="US"),
                        "created_at": dt_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "category_hint": "corporate_catalysts",
                        "_ts": dt_utc.timestamp(),
                    }
                    if age_hours <= float(max_age_hours):
                        primary_articles.append(item)
                    else:
                        secondary_articles.append(item)
        except Exception as e:
            print(f"[MacroNewsWatcher] Alpaca news fetch warning: {e}")

    # 2. Live Google News US Markets RSS (Macro/Fed, Rates/Commodities, Corporate/Earnings)
    rss_items = fetch_live_macro_rss_news(max_age_hours=max_age_hours, extra_fallback_hours=extra_fallback_hours)
    for item in rss_items:
        age_hours = (now_utc.timestamp() - float(item.get("_ts", 0.0))) / 3600.0
        if age_hours <= float(max_age_hours):
            primary_articles.append(item)
        else:
            secondary_articles.append(item)

    # Deduplicate helper & prefer primary (<= max_age_hours) before backfilling 48h-96h
    def _dedup_and_sort(items: List[dict]) -> List[dict]:
        seen = set()
        out = []
        for a in sorted(items, key=lambda x: float(x.get("_ts") or 0.0), reverse=True):
            key = re.sub(r"[^A-Z0-9]+", " ", str(a.get("headline") or "").upper()).strip()
            if not key or key in seen:
                continue
            seen.add(key)
            cleaned = {k: v for k, v in a.items() if k != "_ts"}
            out.append(cleaned)
        return out

    merged = _dedup_and_sort(primary_articles)
    if len(merged) < 10 and secondary_articles:
        merged = _dedup_and_sort(primary_articles + secondary_articles)

    # 3. Last-resort yfinance fallback only if both Alpaca & RSS returned zero articles
    if not merged:
        try:
            raw_news = yf.Ticker("SPY").news or []
            for item in raw_news[:15]:
                content = item.get("content") or item
                hl = str(content.get("title") or "").strip()
                if not hl:
                    continue
                prov = (content.get("provider") or {}).get("displayName", "Yahoo Finance") if isinstance(content.get("provider"), dict) else "Yahoo Finance"
                merged.append({
                    "headline": hl,
                    "summary": str(content.get("summary") or "").strip(),
                    "source": str(prov),
                    "url": ((content.get("canonicalUrl") or {}).get("url")) or item.get("link") or "",
                    "symbols": ["SPY"],
                    "created_at": str(content.get("pubDate") or ""),
                })
        except Exception as e:
            print(f"[MacroNewsWatcher] Yahoo news fallback warning: {e}")

    return merged[: int(limit)]


_TIER1_MACRO_KWS = {
    "CPI", "PPI", "PCE", "FOMC", "FEDERAL RESERVE", "FED CHAIR", "POWELL",
    "NONFARM PAYROLL", "PAYROLLS", "JOBS REPORT", "GDP", "RATE CUT", "RATE HIKE",
    "TARIFF", "TARIFFS", "EMERGENCY",
}
_BEARISH_HEADLINE_KWS = (
    "MISS", "CUTS GUIDANCE", "DOWNGRADE", "BANKRUPTCY", "SANCTIONS",
    "RATE HIKE", "RECESSION", "TARIFF", "EXPORT CONTROLS", "CIRCUIT BREAKER", "HOTTER",
)
_BULLISH_HEADLINE_KWS = (
    "BEAT", "RAISES GUIDANCE", "UPGRADE", "FDA APPROVAL", "ACQUISITION",
    "BUYOUT", "BUYBACK", "RATE CUT", "COOLER", "STOCK SPLIT",
)


def _fetch_live_ref_price(symbol):
    sym = str(symbol or "SPY").upper().strip()
    if sym in ("MACRO", "MARKET", ""):
        sym = "SPY"
    try:
        from backend import tradier_client
        if tradier_client.is_configured():
            q = tradier_client.get_quotes([sym], priority="background").get(sym)
            if q and float(q.get("price") or 0.0) > 0:
                return sym, float(q["price"])
    except Exception:
        pass
    try:
        fi = getattr(yf.Ticker(sym), "fast_info", None) or {}
        px = float((fi.get("lastPrice") if isinstance(fi, dict) else getattr(fi, "last_price", 0)) or 0.0)
        if px > 0:
            return sym, px
    except Exception:
        pass
    return sym, 0.0


def score_news_confidence_and_plan(atype, headline, hits, symbols):
    """
    Score catalyst news confidence [0..95] and construct an actionable post-headline
    bracket plan with Entry, Stop, T1, T2, R:R, and Risk Management notes.
    """
    hl_u = str(headline or "").upper()
    hits_set = {str(h).upper().strip() for h in (hits or [])}

    if atype == "MACRO_DATA":
        base = 76.0 if (hits_set & _TIER1_MACRO_KWS) else 64.0
        if len(hits_set) >= 2:
            base += 8.0
        if any(w in hl_u for w in ("SURPRISE", "UNEXPECTED", "EMERGENCY", "FED", "CPI", "FOMC", "POWELL")):
            base += 5.0
    else:
        base = 73.0 if symbols and str(symbols[0]).upper() not in ("MACRO", "MARKET", "") else 65.0
        if any(w in hl_u for w in ("EARNINGS", "GUIDANCE", "FDA", "BUYOUT", "ACQUISITION", "MERGER", "UPGRADE", "DOWNGRADE", "BREAKING")):
            base += 6.0
        if len(hits_set) >= 2:
            base += 5.0

    confidence = round(max(45.0, min(94.0, base)), 1)

    direction = "LONG"
    if any(bk in hl_u for bk in _BEARISH_HEADLINE_KWS):
        direction = "SHORT"
    elif any(bk in hl_u for bk in _BULLISH_HEADLINE_KWS):
        direction = "LONG"

    primary_sym = (symbols[0] if symbols else "SPY")
    ref_sym, spot_px = _fetch_live_ref_price(primary_sym)
    trade_plan = None
    if spot_px > 0:
        if direction == "LONG":
            entry = round(spot_px * 1.003, 2)
            stop = round(spot_px * 0.988, 2)
            risk_d = max(0.05, entry - stop)
            t1 = round(entry + 1.8 * risk_d, 2)
            t2 = round(entry + 3.2 * risk_d, 2)
            t1_pct = round(((t1 - entry) / entry) * 100.0, 2)
            t2_pct = round(((t2 - entry) / entry) * 100.0, 2)
        else:
            entry = round(spot_px * 0.997, 2)
            stop = round(spot_px * 1.012, 2)
            risk_d = max(0.05, stop - entry)
            t1 = round(entry - 1.8 * risk_d, 2)
            t2 = round(entry - 3.2 * risk_d, 2)
            t1_pct = round(((entry - t1) / entry) * 100.0, 2)
            t2_pct = round(((entry - t2) / entry) * 100.0, 2)

        trade_plan = {
            "direction": direction,
            "confidence": confidence,
            "grade": "A+" if confidence >= 85 else ("A" if confidence >= 78 else "B+"),
            "current_price": round(spot_px, 2),
            "entry_trigger": entry,
            "stop_loss": stop,
            "risk_pct": round((risk_d / max(entry, 1e-6)) * 100.0, 2),
            "scalp_target_1": t1,
            "runner_target_2": t2,
            "t1_pct": t1_pct,
            "t2_pct": t2_pct,
            "reward_risk": round(abs(t2 - entry) / risk_d, 1),
            "key_levels": f"{ref_sym} Spot ${spot_px:.2f} · Catalysts: {', '.join(sorted(hits_set)[:3])}",
            "invalidation": f"Wait for 5m post-headline stabilization above/below ${entry:.2f}; hard exit at ${stop:.2f} if catalyst fades.",
            "confidence_reasons": [f"{atype.replace('_', ' ')}", f"Triggers: {', '.join(list(hits_set)[:2])}"],
        }
    return confidence, direction, trade_plan


def poll_and_dispatch_macro_news(seed_only_on_empty=True, max_per_cycle=3, post_fn=None):
    """
    Poll macro/finance news, deduplicate by headline SHA-1, and dispatch at most
    `max_per_cycle` high-impact (>70% confidence) items with full trade plans via webhook_alert.
    """
    articles = fetch_latest_macro_and_finance_news(limit=25)
    if not articles:
        return {"checked": 0, "dispatched": 0, "seeded": False}

    cache_map, was_empty = _load_cache()
    now_ts = time.time()

    if was_empty and seed_only_on_empty:
        for art in articles:
            h = hashlib.sha1(art["headline"].lower().strip().encode("utf-8")).hexdigest()[:16]
            cache_map[h] = now_ts
        _save_cache(cache_map)
        return {"checked": len(articles), "dispatched": 0, "seeded": True}

    sender = post_fn or requests.post
    dispatched = 0

    for art in articles:
        if dispatched >= max_per_cycle:
            break
        hl = art["headline"]
        h_key = hashlib.sha1(hl.lower().strip().encode("utf-8")).hexdigest()[:16]
        if h_key in cache_map:
            continue

        atype, source_tag, hits = classify_headline(hl, art.get("summary", ""), art.get("source", ""))
        cache_map[h_key] = now_ts
        if not atype:
            continue

        conf_v, direction_v, plan_v = score_news_confidence_and_plan(
            atype, hl, hits, art.get("symbols") or []
        )
        if conf_v <= 70.0:
            continue

        council_lbl = "🏛️ MACRO DATA" if atype == "MACRO_DATA" else "📰 FINANCE NEWS"
        syms_lbl = ",".join([str(s) for s in (art.get("symbols") or [])[:3]]) or "MARKET"
        tkr_lbl = "SPY" if atype == "MACRO_DATA" else syms_lbl
        prov_lbl = art.get("source") or "Market Wire"
        tags_lbl = ", ".join(hits)
        setup_msg = f"[{tags_lbl}] {hl} ({prov_lbl}) · Conf {conf_v:.0f}%"

        payload = {
            "council": council_lbl,
            "source": source_tag,
            "type": atype,
            "ticker": tkr_lbl,
            "setup": setup_msg,
            "color": "#38bdf8" if atype == "MACRO_DATA" else "#fbbf24",
            "confidence": conf_v,
            "direction": direction_v,
            "grade": (plan_v or {}).get("grade", "A"),
            "trade_plan": plan_v,
            "send_telegram": True,
        }
        try:
            sender(WEBHOOK_URL, json=payload, timeout=3)
            dispatched += 1
        except Exception as e:
            print(f"[MacroNewsWatcher] Webhook dispatch error: {e}")

    _save_cache(cache_map)
    return {"checked": len(articles), "dispatched": dispatched, "seeded": False}


if __name__ == "__main__":
    print(poll_and_dispatch_macro_news(seed_only_on_empty=True))
