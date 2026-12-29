import os
import re
import json
import time
import hashlib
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


def fetch_latest_macro_and_finance_news(limit=25):
    """Fetch recent market & macro headlines from Alpaca News API with yfinance fallback."""
    articles = []
    api_key = os.getenv("APCA_API_KEY_ID")
    secret_key = os.getenv("APCA_API_SECRET_KEY")

    if api_key and secret_key:
        try:
            resp = requests.get(
                "https://data.alpaca.markets/v1beta1/news",
                params={"symbols": "SPY,QQQ,TLT,GLD,USO,DIA", "limit": int(limit)},
                headers={
                    "APCA-API-KEY-ID": api_key,
                    "APCA-API-SECRET-KEY": secret_key,
                },
                timeout=8,
            )
            if resp.status_code == 200:
                for art in (resp.json() or {}).get("news", []):
                    hl = str(art.get("headline") or "").strip()
                    if not hl:
                        continue
                    articles.append({
                        "headline": hl,
                        "summary": str(art.get("summary") or "").strip(),
                        "source": str(art.get("source") or "Alpaca News").strip(),
                        "symbols": list(art.get("symbols") or ["MACRO"]),
                        "created_at": str(art.get("created_at") or ""),
                    })
        except Exception as e:
            print(f"[MacroNewsWatcher] Alpaca news fetch warning: {e}")

    if not articles:
        try:
            raw_news = yf.Ticker("SPY").news or []
            for item in raw_news[:15]:
                content = item.get("content") or item
                hl = str(content.get("title") or "").strip()
                if not hl:
                    continue
                prov = (content.get("provider") or {}).get("displayName", "Yahoo Finance") if isinstance(content.get("provider"), dict) else "Yahoo Finance"
                articles.append({
                    "headline": hl,
                    "summary": str(content.get("summary") or "").strip(),
                    "source": str(prov),
                    "symbols": ["SPY"],
                    "created_at": "",
                })
        except Exception as e:
            print(f"[MacroNewsWatcher] Yahoo news fallback warning: {e}")

    return articles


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
