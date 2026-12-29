import os
import time
import requests
import pandas as pd
import yfinance as yf
from datetime import datetime, timedelta
from dotenv import load_dotenv
import pytz
from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockSnapshotRequest, StockBarsRequest
from alpaca.data.timeframe import TimeFrame, TimeFrameUnit
from alpaca.data.enums import DataFeed


dotenv_path = os.path.join(os.path.dirname(__file__), '.env')
load_dotenv(dotenv_path)
api_key = os.getenv("APCA_API_KEY_ID")
secret_key = os.getenv("APCA_API_SECRET_KEY")

if not api_key or not secret_key:
    print("FATAL ERROR: Missing Alpaca API keys from backend/.env")
    exit(1)

def format_large_number(num):
    if num >= 1e9:
        return f"{num/1e9:.2f}B"
    elif num >= 1e6:
        return f"{num/1e6:.2f}M"
    else:
        return str(num)

def fetch_premarket_briefing(send_telegram: bool = True, manual_override: bool = False):
    """Upgraded institutional Premarket Brief (Risk-On/Off, VIX, SPY/QQQ/SPX EM, Calendar, Fed Speak, News, Trade Plans & PNG Charts)."""
    try:
        try:
            from premarket_brief_engine import build_and_dispatch_premarket_brief
        except ImportError:
            from backend.premarket_brief_engine import build_and_dispatch_premarket_brief
        return build_and_dispatch_premarket_brief(send_telegram=send_telegram, manual_override=manual_override)
    except Exception as e:
        print(f"[PremarketBrief] Delegated engine error: {e}")
        return None


def _legacy_fetch_premarket_briefing():
    print("Fetching Premarket Snapshots for Top Gappers...")
    client = StockHistoricalDataClient(api_key, secret_key)
    
    # 0. Fetch True Previous Close & Top 2000 Liquid Stocks from Lakehouse
    import duckdb
    lakehouse_path = "/Users/amitkumar/Desktop/SectorTrackerApp/backend/data/daily_ohlcv.parquet"
    if os.path.exists(lakehouse_path):
        query = f"""
        SELECT Ticker, Close 
        FROM read_parquet('{lakehouse_path}') 
        WHERE Date = (SELECT MAX(Date) FROM read_parquet('{lakehouse_path}'))
        ORDER BY Close * Volume DESC
        """
        df = duckdb.query(query).to_df()
        prev_closes = df.set_index('Ticker')['Close'].to_dict()
        top_2000 = df['Ticker'].head(2000).tolist()
    else:
        prev_closes = {}
        top_2000 = ["SPY", "QQQ", "TSLA", "NVDA", "AMD", "AAPL", "META", "MSFT", "AMZN"]
    
    # 1. Fetch Snapshots (Alpaca expects BRK.B instead of BRK-B)
    alpaca_universe = [sym.replace('-', '.') for sym in top_2000]
    
    # Alpaca can handle up to ~3000 symbols in a single snapshot request
    req = StockSnapshotRequest(symbol_or_symbols=alpaca_universe)
    snapshots = client.get_stock_snapshot(req)
    
    now = datetime.now(pytz.timezone('America/New_York'))
    start_time = now.replace(hour=4, minute=0, second=0, microsecond=0)
    
    gaps = []
    for ticker, snap in snapshots.items():
        original_ticker = ticker.replace('.', '-')
        if snap.latest_trade and snap.latest_trade.timestamp >= start_time:
            # Use Lakehouse true close if available, else fallback to Alpaca (which may be stale)
            prev_close = prev_closes.get(original_ticker, snap.previous_daily_bar.close if snap.previous_daily_bar else 0)
            curr_price = snap.latest_trade.price
            
            if prev_close > 5.0: # Filter out penny stocks
                gap_pct = ((curr_price - prev_close) / prev_close) * 100
                if gap_pct >= 5: # Only look for Gap Ups >= 5%
                    gaps.append((original_ticker, gap_pct, curr_price, prev_close, snap.latest_trade.size))
                    
    # Sort by gap percentage and take top 5
    top_5 = sorted(gaps, key=lambda x: x[1], reverse=True)[:5]
    if not top_5:
        return
        
    top_tickers = [x[0] for x in top_5]
    
    # 2. Fetch 1-minute premarket data for PMH and PML
    now = datetime.now(pytz.timezone('America/New_York'))
    # Set start to 4:00 AM today
    start_time = now.replace(hour=4, minute=0, second=0, microsecond=0)
    
    alpaca_top_tickers = [sym.replace('-', '.') for sym in top_tickers]
    bars_req = StockBarsRequest(
        symbol_or_symbols=alpaca_top_tickers,
        timeframe=TimeFrame(1, TimeFrameUnit.Minute),
        start=start_time,
        end=now,
        feed=DataFeed.IEX
    )
    
    bars_df = client.get_stock_bars(bars_req).df
    if not bars_df.empty:
        bars_df = bars_df.reset_index()
        
    # 3. Fetch yfinance Macro Pulse + News
    date_str = datetime.now(pytz.timezone('America/New_York')).strftime('%B %d, %Y')
    briefing_lines = [f"*Top 5 Premarket Gap-Ups ({date_str}):*"]

    try:
        macro_parts = []
        for sym_m, lbl_m in [("SPY", "SPY"), ("QQQ", "QQQ"), ("^VIX", "VIX"), ("^TNX", "10Y")]:
            h_m = yf.Ticker(sym_m).history(period="5d")
            if h_m is not None and len(h_m) >= 2:
                c_now = float(h_m["Close"].iloc[-1])
                c_prev = float(h_m["Close"].iloc[-2])
                chg_m = ((c_now / c_prev) - 1.0) * 100.0 if c_prev > 0 else 0.0
                macro_parts.append(f"{lbl_m}: {c_now:.2f} ({chg_m:+.2f}%)")
        if macro_parts:
            briefing_lines.append("*📊 Macro Pulse:* " + " | ".join(macro_parts))
    except Exception:
        pass
    
    try:
        spy = yf.Ticker('SPY')
        if spy.news:
            briefing_lines.append("\n*📰 Broad Market News:*")
            for n in spy.news[:3]:
                # Handle old yfinance format and new yfinance format
                title = n.get('content', {}).get('title', n.get('title', ''))
                prov = n.get('content', {}).get('provider', {}).get('displayName', n.get('provider', 'News'))
                if title:
                    briefing_lines.append(f"• {title} ({prov})")
            briefing_lines.append("\n*🔥 Top Individual Gappers:*")
    except Exception as e:
        pass
    
    qualified_entries = []
    for i, (ticker, gap_pct, curr_price, prev_close, last_size) in enumerate(top_5):
        pmh_val = None
        pml_val = None
        pm_vol_val = 0.0
        if not bars_df.empty and ticker in bars_df['symbol'].values:
            ticker_bars = bars_df[bars_df['symbol'] == ticker]
            if not ticker_bars.empty:
                pmh_val = float(ticker_bars['high'].max())
                pml_val = float(ticker_bars['low'].min())
                if 'volume' in ticker_bars.columns:
                    pm_vol_val = float(ticker_bars['volume'].sum())

        pmh = f"${pmh_val:.2f}" if pmh_val is not None else "N/A"
        pml = f"${pml_val:.2f}" if pml_val is not None else "N/A"

        # yfinance metrics
        try:
            tkr = yf.Ticker(ticker)
            info = tkr.info
            float_shares = info.get("floatShares", 0)
            short_pct = info.get("shortPercentOfFloat", 0)

            float_str = format_large_number(float_shares) if float_shares else "Unknown"
            short_str = f"{short_pct * 100:.1f}%" if short_pct else "N/A"

            news_items = []
            if tkr.news:
                for n in tkr.news[:2]:  # Grab top 2 headlines
                    news_items.append(n.get('content', {}).get('title', n.get('title', '')))
            catalyst = " | ".join([n for n in news_items if n]) if news_items else "No specific headline"
        except Exception:
            float_str = "Unknown"
            short_str = "N/A"
            catalyst = "No specific headline"

        # Fetch Social Sentiment and Unusual Options
        bull_pct = 50.0
        has_unusual_opt = False
        try:
            from agents_engine import get_market_agents_data
            agent_data = get_market_agents_data(ticker)
            sentiment_label = agent_data.get('surge_metrics', {}).get('sentiment_label', 'neutral').upper()
            bull_pct = float(agent_data.get('surge_metrics', {}).get('bullish_percent', 50) or 50.0)
            options_data = agent_data.get('unusual_options', [])

            sentiment_str = f"{sentiment_label} ({bull_pct:.0f}% Bullish)"

            if options_data:
                has_unusual_opt = True
                top_option = sorted(options_data, key=lambda x: x['vol'], reverse=True)[0]
                options_str = f"Active Strike: ${top_option['strike']} (Vol: {top_option['vol']} vs OI: {top_option['oi']})"
            else:
                options_str = "No unusual options detected"
        except Exception:
            sentiment_str = "N/A"
            options_str = "N/A"

        # Quant Confidence Scoring (>70% gate) & Full Bracket Plan
        conf = 52.0
        reasons = [f"+{gap_pct:.1f}% Gap"]
        conf += min(16.0, gap_pct * 1.1)
        if pm_vol_val >= 100_000:
            conf += 8.0
            reasons.append("Strong PM Vol")
        elif pm_vol_val >= 25_000:
            conf += 4.0
        if has_unusual_opt:
            conf += 8.0
            reasons.append("Unusual Options")
        if bull_pct >= 62.0:
            conf += 6.0
            reasons.append(f"{bull_pct:.0f}% Bullish Sentiment")
        if catalyst and "No specific headline" not in catalyst:
            conf += 6.0
            reasons.append("Fresh Catalyst")
        conf = round(max(40.0, min(95.0, conf)), 1)

        if conf <= 70.0:
            continue

        entry_px = round(pmh_val if (pmh_val and pmh_val >= curr_price * 0.99) else curr_price * 1.005, 2)
        raw_stop = pml_val if (pml_val and pml_val < entry_px) else entry_px * 0.972
        stop_px = round(min(max(raw_stop, entry_px * 0.965), entry_px * 0.99), 2)
        risk_d = max(0.05, entry_px - stop_px)
        risk_pct = round((risk_d / max(entry_px, 1e-6)) * 100.0, 2)
        t1_px = round(entry_px + 1.8 * risk_d, 2)
        t2_px = round(entry_px + 3.2 * risk_d, 2)
        rr = round((t2_px - entry_px) / risk_d, 1)

        plan_dict = {
            "direction": "LONG",
            "confidence": conf,
            "grade": "A+" if conf >= 85 else ("A" if conf >= 78 else "B+"),
            "current_price": round(float(curr_price), 2),
            "entry_trigger": entry_px,
            "stop_loss": stop_px,
            "risk_pct": risk_pct,
            "scalp_target_1": t1_px,
            "runner_target_2": t2_px,
            "t1_pct": round(((t1_px - entry_px) / entry_px) * 100.0, 2),
            "t2_pct": round(((t2_px - entry_px) / entry_px) * 100.0, 2),
            "reward_risk": rr,
            "key_levels": f"PMH {pmh} · PML {pml} · Prev Close ${prev_close:.2f}",
            "invalidation": f"Abort if ORB fails below PML {pml} / ${stop_px:.2f}; scale 50% at T1 (${t1_px:.2f}) and trail stop to breakeven.",
            "confidence_reasons": reasons[:4],
        }
        qualified_entries.append((ticker, gap_pct, curr_price, prev_close, pmh, pml, float_str, short_str, sentiment_str, options_str, catalyst, conf, plan_dict))

    if not qualified_entries:
        print("[Premarket] No gappers met strict >70% confidence gate; skipping Telegram dispatch.")
        return

    qualified_entries.sort(key=lambda x: x[11], reverse=True)
    for idx_q, (ticker, gap_pct, curr_price, prev_close, pmh, pml, float_str, short_str, sentiment_str, options_str, catalyst, conf, p_d) in enumerate(qualified_entries):
        briefing_lines.append(f"\n{idx_q+1}. {ticker} (+{gap_pct:.1f}%) @ ${curr_price:.2f} | Confidence: {conf:.1f}%")
        briefing_lines.append(f"• Entry Trigger (ORB/PMH): ${p_d['entry_trigger']:.2f} | Stop Loss: ${p_d['stop_loss']:.2f} (-{p_d['risk_pct']:.2f}%)")
        briefing_lines.append(f"• Target 1 (Scale 50%): ${p_d['scalp_target_1']:.2f} (+{p_d['t1_pct']:.1f}%) | Target 2 (Runner): ${p_d['runner_target_2']:.2f} (+{p_d['t2_pct']:.1f}%) · R:R 1:{p_d['reward_risk']}")
        briefing_lines.append(f"• PMH: {pmh} | PML: {pml} | Prev Close: ${prev_close:.2f}")
        briefing_lines.append(f"• Float: {float_str} | Short: {short_str} | Sentiment: {sentiment_str}")
        briefing_lines.append(f"• Options: {options_str}")
        briefing_lines.append(f"• Catalyst: {catalyst}")
        briefing_lines.append(f"• Plan: {p_d['invalidation']}")

    top_ticker = qualified_entries[0][0]
    top_conf = qualified_entries[0][11]
    top_plan = qualified_entries[0][12]

    payload = {
        "council": "🌅 PREMARKET BRIEFING",
        "source": "premarket",
        "ticker": top_ticker if len(qualified_entries) == 1 else "MARKET",
        "setup": "\n".join(briefing_lines),
        "color": "#f59e0b",
        "confidence": top_conf,
        "direction": "LONG",
        "grade": top_plan["grade"],
        "trade_plan": top_plan,
        "send_telegram": True,
        "type": "PREMARKET_BRIEFING"
    }
    try:
        requests.post("http://127.0.0.1:5000/api/webhook_alert", json=payload, timeout=2)
        print(f"Premarket Briefing sent successfully ({len(qualified_entries)} setups >70% conf, top={top_conf:.1f}%).")
    except Exception as e:
        print(f"Failed to send briefing: {e}")

if __name__ == "__main__":
    fetch_premarket_briefing()
