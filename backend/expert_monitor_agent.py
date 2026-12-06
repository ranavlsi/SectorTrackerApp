import json
import time
import requests
import pandas as pd
from datetime import datetime
import pytz
import market_hours

import os

EXPERT_FILE = '/Users/amitkumar/Desktop/SectorTrackerApp/public/screener_results.json'
RS_FILE = '/Users/amitkumar/Desktop/SectorTrackerApp/public/rs_scanner_results.json'
SQUEEZE_FILE = '/Users/amitkumar/Desktop/SectorTrackerApp/public/squeeze_results.json'
SCREENER_MONITOR_FILE = '/Users/amitkumar/Desktop/SectorTrackerApp/public/screener_monitor.json'
ROLLING_CACHE_FILE = '/Users/amitkumar/Desktop/SectorTrackerApp/backend/data/rolling_watch.json'
WEBHOOK_URL = 'http://127.0.0.1:5000/api/webhook_alert'

def get_target_tickers():
    now_ts = time.time()
    rolling_cache = {}
    
    if os.path.exists(ROLLING_CACHE_FILE):
        try:
            with open(ROLLING_CACHE_FILE, 'r') as f:
                rolling_cache = json.load(f)
        except:
            pass
            
    fresh_tickers = set()

    # 0. Screener Monitor 3.0 (all 11 engines)
    try:
        with open(SCREENER_MONITOR_FILE, 'r') as f:
            data = json.load(f)
        for item in (data.get('stocks') or []):
            if isinstance(item, dict) and item.get('ticker'):
                fresh_tickers.add(item['ticker'])
    except: pass
    
    # 1. Expert Screener
    try:
        with open(EXPERT_FILE, 'r') as f:
            data = json.load(f)
        for cat, items in data.items():
            if isinstance(items, list):
                for item in items:
                    if isinstance(item, dict) and 'ticker' in item:
                        fresh_tickers.add(item['ticker'])
    except: pass
    
    # 2. RS Line
    try:
        with open(RS_FILE, 'r') as f:
            data = json.load(f)
        for cat, items in data.items():
            if isinstance(items, list):
                for item in items:
                    if isinstance(item, dict) and 'ticker' in item:
                        fresh_tickers.add(item['ticker'])
    except: pass
    
    # 3. Squeeze Radar
    try:
        with open(SQUEEZE_FILE, 'r') as f:
            data = json.load(f)
        for cat, items in data.items():
            if isinstance(items, list):
                for item in items:
                    if isinstance(item, dict) and 'ticker' in item:
                        fresh_tickers.add(item['ticker'])
    except: pass
    
    # Update cache
    for t in fresh_tickers:
        rolling_cache[t] = now_ts
        
    # Prune older than 30 days (2592000 seconds)
    active_tickers = []
    keys_to_delete = []
    for t, ts in rolling_cache.items():
        if now_ts - ts > 2592000:
            keys_to_delete.append(t)
        else:
            active_tickers.append(t)
            
    for k in keys_to_delete:
        del rolling_cache[k]
        
    # Save cache
    os.makedirs(os.path.dirname(ROLLING_CACHE_FILE), exist_ok=True)
    with open(ROLLING_CACHE_FILE, 'w') as f:
        json.dump(rolling_cache, f)
        
    return active_tickers

FIRED_ALERTS_PATH = '/Users/amitkumar/Desktop/SectorTrackerApp/backend/data/expert_fired_alerts.json'
STALE_BAR_MINUTES = 15

def _load_fired_alerts():
    try:
        if os.path.exists(FIRED_ALERTS_PATH):
            with open(FIRED_ALERTS_PATH) as f:
                data = json.load(f) or {}
            # keep only last 3 days of keys
            return set(str(k) for k in data.keys()) if isinstance(data, dict) else set(data)
    except Exception:
        pass
    return set()

def _save_fired_alerts(fired):
    try:
        os.makedirs(os.path.dirname(FIRED_ALERTS_PATH), exist_ok=True)
        payload = {k: 1 for k in sorted(fired)}
        tmp = FIRED_ALERTS_PATH + '.tmp'
        with open(tmp, 'w') as f:
            json.dump(payload, f)
        os.replace(tmp, FIRED_ALERTS_PATH)
    except Exception as e:
        print(f"Failed to persist fired alerts: {e}")

def send_alert(ticker, setup_name, color="#f59e0b"):
    is_rth = market_hours.is_regular_session()
    payload = {
        "council": "🎯 SCREENER MONITOR",
        "ticker": ticker,
        "setup": setup_name,
        "color": color,
        "send_telegram": False,
        "source": "screener_monitor"
    }
    try:
        requests.post(WEBHOOK_URL, json=payload, timeout=5)
        print(f"[{datetime.now().strftime('%H:%M:%S')}] Alert sent for {ticker}: {setup_name}")
    except Exception as e:
        print(f"Failed to send alert for {ticker}: {e}")

def monitor_loop():
    print("Starting Master 30-Day Rolling Monitor Agent...")
    from yahooquery import Ticker
    
    # Track which alerts have fired (persisted so a restart does not re-send)
    fired_alerts = _load_fired_alerts()
    
    while True:
        try:
            # Monitor continuously across active 23/5 market sessions (Sun 21:00 ET -> Fri 20:00 ET)
            est = pytz.timezone('US/Eastern')
            now = datetime.now(est)
            if not market_hours.is_23x5_session_open(now):
                phase = market_hours.session_label(now)
                print(f"[{now.strftime('%H:%M')}] Outside 23/5 active session ({phase}). Sleeping...")
                time.sleep(60 if phase == "MAINTENANCE_PAUSE" else 300)
                continue

            tickers = get_target_tickers()
            if not tickers:
                print("No target tickers found. Sleeping...")
                time.sleep(60)
                continue

            print(f"[{now.strftime('%H:%M:%S')}] Polling {len(tickers)} tickers from Rolling 30-Day Master Screener via Alpaca (23/5 Tape)...")
            
            import os
            from dotenv import load_dotenv
            from alpaca.data.historical import StockHistoricalDataClient
            from alpaca.data.requests import StockBarsRequest
            from alpaca.data.timeframe import TimeFrame, TimeFrameUnit
            from alpaca.data.enums import DataFeed
            from datetime import timedelta
            
            load_dotenv()
            api_key = os.getenv("APCA_API_KEY_ID")
            secret_key = os.getenv("APCA_API_SECRET_KEY")
            
            if not api_key or not secret_key:
                print("Missing Alpaca API Keys in .env")
                time.sleep(60)
                continue
                
            client = StockHistoricalDataClient(api_key, secret_key)
            
            alpaca_tickers = [t.replace('-', '.') for t in tickers]
            
            try:
                request_params = StockBarsRequest(
                    symbol_or_symbols=alpaca_tickers,
                    timeframe=TimeFrame(1, TimeFrameUnit.Minute),
                    start=now - timedelta(days=2),
                    end=now,
                    feed=DataFeed.IEX # Free tier
                )
                bars = client.get_stock_bars(request_params)
                if not bars or not hasattr(bars, 'df') or bars.df.empty:
                    time.sleep(60)
                    continue
                    
                df = bars.df.reset_index()
                df['symbol'] = df['symbol'].str.replace('.', '-')
                df = df.rename(columns={'symbol': 'Ticker', 'timestamp': 'Date', 'open': 'Open', 'high': 'High', 'low': 'Low', 'close': 'Close', 'volume': 'Volume'})
                df = df.set_index(['Ticker', 'Date'])
            except Exception as e:
                print(f"Alpaca API error: {e}")
                time.sleep(60)
                continue
            
            today_str = now.strftime('%Y-%m-%d')
            for ticker in tickers:
                if ticker.upper() not in df.index.get_level_values('Ticker').str.upper():
                    continue
                    
                # Extract ticker data
                ticker_df = df.loc[ticker.upper() if ticker.upper() in df.index.levels[0] else ticker].copy()
                if len(ticker_df) < 5: continue
                
                # Convert index to EST timezone if not already
                if ticker_df.index.tz is None:
                    ticker_df.index = ticker_df.index.tz_localize('UTC').tz_convert('US/Eastern')
                else:
                    ticker_df.index = ticker_df.index.tz_convert('US/Eastern')
                
                curr_candle = ticker_df.iloc[-1]
                curr_c = curr_candle['Close']
                curr_v = curr_candle['Volume']
                last_ts = ticker_df.index[-1]
                
                # Isolate today's session only. Skip prior-session (stale) bars.
                today_df = ticker_df[ticker_df.index.strftime('%Y-%m-%d') == today_str]
                if today_df.empty or not market_hours.is_fresh_timestamp(last_ts, max_age_minutes=STALE_BAR_MINUTES, now=now):
                    continue
                pm_df = today_df.between_time('04:00', '09:29') if not today_df.empty else pd.DataFrame()
                pmh = float(pm_df['High'].max()) if not pm_df.empty else None
                pml = float(pm_df['Low'].min()) if not pm_df.empty else None
                
                # VWAP on today's bars only (never a 2-day cumulative VWAP)
                sess = today_df.copy()
                sess['Typical'] = (sess['High'] + sess['Low'] + sess['Close']) / 3
                sess['CumVol'] = sess['Volume'].cumsum()
                sess['CumVolPrice'] = (sess['Typical'] * sess['Volume']).cumsum()
                sess['VWAP'] = sess['CumVolPrice'] / sess['CumVol']
                
                curr_vwap = sess['VWAP'].iloc[-1]
                
                # Volume metrics
                avg_vol_5m = sess['Volume'].iloc[-6:-1].mean() if len(sess) >= 6 else sess['Volume'].iloc[:-1].mean()

                # 0. Premarket High (PMH) Breakout
                alert_key_pmh = f"{ticker}_pmh_{today_str}"
                if pmh and pml and len(pm_df) >= 3 and alert_key_pmh not in fired_alerts:
                    prev_pmh = float(pm_df['High'].iloc[:-1].max()) if len(pm_df) > 1 else pmh
                    if len(today_df) >= 2 and curr_c > prev_pmh and today_df['Close'].iloc[-2] <= prev_pmh:
                        send_alert(ticker, f"Premarket High (PMH) Breakout! Clearing PMH ${prev_pmh:.2f} (PML ${pml:.2f})", "#06b6d4")
                        fired_alerts.add(alert_key_pmh)
                
                # 1. VWAP Momentum Breakout
                # Price just crossed above VWAP, with volume > 250% of the recent 5-min average
                alert_key_vwap = f"{ticker}_vwap_{today_str}"
                if alert_key_vwap not in fired_alerts:
                    if len(sess) >= 2 and curr_c > curr_vwap and sess['Close'].iloc[-2] <= sess['VWAP'].iloc[-2]:
                        if curr_v > (avg_vol_5m * 2.5) and curr_v > 5000:
                            pm_ctx = f" | PMH: ${pmh:.2f} / PML: ${pml:.2f}" if pmh and pml else ""
                            send_alert(ticker, f"Surged above VWAP with {curr_v/max(1, avg_vol_5m):.1f}x Vol{pm_ctx}", "#10b981")
                            fired_alerts.add(alert_key_vwap)
                
                # 2. ORB Reclaim
                # Price drops below the 30-minute ORB high, then reclaims it.
                alert_key_orb = f"{ticker}_orb_{today_str}"
                if alert_key_orb not in fired_alerts:
                    # Get first 30 mins
                    start_time = now.replace(hour=9, minute=30, second=0, microsecond=0)
                    end_orb_time = start_time.replace(hour=10, minute=0)
                    
                    orb_data = today_df[(today_df.index >= start_time) & (today_df.index <= end_orb_time)]
                    if not orb_data.empty and len(today_df) > len(orb_data):
                        orb_high = orb_data['High'].max()
                        if curr_c > orb_high and today_df['Close'].iloc[-2] <= orb_high:
                            pm_ctx = f" | PMH: ${pmh:.2f} / PML: ${pml:.2f}" if pmh and pml else ""
                            send_alert(ticker, f"Reclaimed 30-Min ORB High (${orb_high:.2f}){pm_ctx}", "#3b82f6")
                            fired_alerts.add(alert_key_orb)

                # 3. Afternoon HOD Breakout
                # Between 1:00 PM and 4:00 PM, stock breaks the absolute highest point of the day
                alert_key_hod = f"{ticker}_hod_{today_str}"
                if alert_key_hod not in fired_alerts and now.hour >= 13:
                    hod = today_df['High'].iloc[:-1].max()
                    if curr_c > hod:
                        pm_ctx = f" | PMH: ${pmh:.2f}" if pmh else ""
                        send_alert(ticker, f"Afternoon HOD Breakout! Clearing ${hod:.2f}{pm_ctx}", "#8b5cf6")
                        fired_alerts.add(alert_key_hod)

            _save_fired_alerts(fired_alerts)
        except Exception as e:
            print(f"Error in monitor loop: {e}")
            
        # Sleep for 60 seconds
        time.sleep(60)

if __name__ == "__main__":
    monitor_loop()
