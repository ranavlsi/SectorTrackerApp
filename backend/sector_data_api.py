import yfinance as yf
import pandas as pd
import json
import os
from datetime import datetime
import warnings

warnings.filterwarnings('ignore')

ETFS = {
    'XLK': 'Technology', 'XLF': 'Financials', 'XLE': 'Energy', 'XLV': 'Healthcare',
    'XLI': 'Industrials', 'XLY': 'Consumer Discr', 'XLP': 'Consumer Staples',
    'XLU': 'Utilities', 'XLB': 'Materials', 'XLRE': 'Real Estate', 'XLC': 'Communication',
    'SMH': 'Semiconductors', 'IGV': 'Software', 'IBB': 'Biotechnology', 'KRE': 'Regional Banks',
    'ITB': 'Homebuilders', 'XRT': 'Retail', 'ICLN': 'Clean Energy', 'ARKK': 'Innovation',
    'IYT': 'Transportation', 'JETS': 'Airlines', 'URNM': 'Uranium', 'BOTZ': 'Robotics & AI',
    'GDX': 'Gold Miners', 'XME': 'Metals & Mining',
    'QTUM': 'Quantum', 'TAN': 'Solar'
}

PURE_PLAY_BASKETS = {
    'QTUM': ['IONQ', 'QBTS', 'RGTI', 'IBM', 'GOOGL', 'MSFT', 'HON'],
    'TAN': ['FSLR', 'ENPH', 'SEDG', 'RUN', 'ARRY', 'SHLS', 'DQ', 'CSIQ']
}

FALLBACK_HOLDINGS = {
    'XLK': ['MSFT', 'AAPL', 'NVDA', 'AVGO', 'ADBE'],
    'XLF': ['BRK-B', 'JPM', 'V', 'MA', 'BAC'],
    'XLE': ['XOM', 'CVX', 'COP', 'EOG', 'SLB'],
    'XLV': ['LLY', 'UNH', 'JNJ', 'MRK', 'ABBV'],
    'XLI': ['GE', 'CAT', 'UNP', 'BA', 'HON'],
    'XLY': ['AMZN', 'TSLA', 'HD', 'MCD', 'NKE'],
    'XLP': ['PG', 'COST', 'WMT', 'PEP', 'KO'],
    'XLU': ['NEE', 'SO', 'DUK', 'SRE', 'AEP'],
    'XLB': ['LIN', 'SHW', 'FCX', 'ECL', 'NEM'],
    'XLRE': ['PLD', 'AMT', 'EQIX', 'CCI', 'PSA'],
    'XLC': ['META', 'GOOGL', 'GOOG', 'NFLX', 'DIS'],
    'SMH': ['NVDA', 'TSM', 'AVGO', 'ASML', 'AMD'],
    'IGV': ['MSFT', 'ADBE', 'CRM', 'ORCL', 'INTU'],
    'IBB': ['VRTX', 'REGN', 'AMGN', 'GILD', 'BIIB'],
    'KRE': ['NYCB', 'ZION', 'RF', 'KEY', 'FITB'],
    'ITB': ['DHI', 'LEN', 'NVR', 'PHM', 'TOL'],
    'XRT': ['W', 'CVNA', 'GME', 'DKS', 'SIG'],
    'ICLN': ['ENPH', 'FSLR', 'PLUG', 'SEDG', 'RUN'],
    'ARKK': ['TSLA', 'COIN', 'ROKU', 'U', 'ZM'],
    'IYT': ['UNP', 'UPS', 'UBER', 'FDX', 'CSX'],
    'JETS': ['DAL', 'UAL', 'AAL', 'LUV', 'ALK'],
    'URNM': ['CCJ', 'UUUU', 'NXE', 'UEC', 'DNN'],
    'BOTZ': ['NVDA', 'ISRG', 'PATH', 'SYM', 'UPST'],
    'GDX': ['NEM', 'GOLD', 'AEM', 'WPM', 'FNV'],
    'XME': ['RS', 'STLD', 'NUE', 'CLF', 'X']
}

def calculate_stage(close_series, sma200_series):
    if len(close_series) < 200 or pd.isna(sma200_series.iloc[-1]):
        return "Unknown"
    current_price = float(close_series.iloc[-1])
    current_sma200 = float(sma200_series.iloc[-1])
    past_sma200 = float(sma200_series.iloc[-20])
    
    sma50_series = close_series.rolling(50).mean()
    sma20_series = close_series.rolling(20).mean()
    current_sma50 = float(sma50_series.iloc[-1])
    current_sma20 = float(sma20_series.iloc[-1])
    
    slope200 = (current_sma200 - past_sma200) / past_sma200 * 100
    slope50 = (current_sma50 - float(sma50_series.iloc[-10])) / float(sma50_series.iloc[-10]) * 100
    slope20 = (current_sma20 - float(sma20_series.iloc[-5])) / float(sma20_series.iloc[-5]) * 100
    
    price_pos = (current_price - current_sma200) / current_sma200 * 100
    
    # 1. Strong Stage 2: 200 SMA slope is rising (>0.3%), price above 200 SMA and above 50 SMA
    if slope200 > 0.3 and price_pos > 0 and current_price > current_sma50:
        return "Stage 2 (Advancing)"
    # 2. Stage 4 Declining: 200 SMA slope is falling (<-0.3%) and price below 200 SMA
    elif slope200 < -0.3 and price_pos < 0:
        return "Stage 4 (Declining)"
    # 3. Early Stage 2 Breakout: 200 SMA is flattening/turning up (-0.5 <= slope200 <= 0.5), price > 200 SMA, price > 50 SMA, AND MA slopes are moving UP!
    elif price_pos > 0 and current_price > current_sma50 and slope20 > 0 and slope50 > -0.2 and slope200 >= -0.5:
        return "Early Stage 2 Breakout"
    # 4. Stage 1 Basing: Price is above 200 SMA or consolidating, but MAs are not yet aligned/sloping up (e.g. QCOM)
    elif price_pos > 0:
        return "Stage 1 (Basing)"
    # 5. Distribution / Breakdown
    elif abs(slope200) <= 0.3:
        past_price = float(close_series.iloc[-60])
        if past_price > current_sma200:
            return "Stage 3 (Distribution)"
        else:
            return "Stage 1 (Basing)"
    else:
        return "Stage 4 Breakdown"

def calculate_macd(series):
    exp1 = series.ewm(span=12, adjust=False).mean()
    exp2 = series.ewm(span=26, adjust=False).mean()
    macd = exp1 - exp2
    signal = macd.ewm(span=9, adjust=False).mean()
    return macd, signal

def calculate_rsi(series, period=14):
    delta = series.diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))

def calculate_momentum_fade(macd, signal, rsi):
    if len(macd) < 2 or pd.isna(macd.iloc[-1]): return "Unknown", "Neutral"
    hist_current = float(macd.iloc[-1] - signal.iloc[-1])
    hist_past = float(macd.iloc[-2] - signal.iloc[-2])
    rsi_current = float(rsi.iloc[-1])
    
    if hist_current > hist_past and rsi_current > 50:
        return "🔥 Momentum Building (Bullish)", "bullish"
    elif hist_current < hist_past and rsi_current > 50:
        return "⚠️ Momentum Fading (Exhaustion)", "warning"
    elif hist_current < hist_past and rsi_current < 50:
        return "🩸 Momentum Building (Bearish)", "bearish"
    elif hist_current > hist_past and rsi_current < 50:
        return "♻️ Momentum Fading (Oversold Bounce)", "bounce"
    return "Neutral", "neutral"

def generate_super_app_playbook(rrg_payload):
    daily = rrg_payload['daily']
    weekly = rrg_payload['weekly']
    
    d_hooks = sorted(daily, key=lambda i: i['trail'][-1]['y'], reverse=True)
    top_day_hooks = [x['name'] for x in d_hooks[:3] if x['trail'][-1]['y'] > 100]
    
    w_leading = sorted([x for x in weekly if x['trail'][-1]['x'] > 100 and x['trail'][-1]['y'] > 100], 
                       key=lambda i: i['trail'][-1]['x'], reverse=True)
    top_week_leaders = [x['name'] for x in w_leading[:3]]
    
    fading = [x['name'] for x in daily if x['trail'][-1]['x'] > 100 and x['trail'][-1]['y'] < 100]
    
    playbook = f"### Trading Playbook ({datetime.now().strftime('%B %d, %Y')})\n\n"
    
    playbook += "#### 🎯 Next Day Playbook (Short-Term Catalyst)\n"
    if top_day_hooks:
        playbook += f"For tomorrow's session, focus on **{', '.join(top_day_hooks)}**. These sectors are displaying massive short-term relative momentum (Y-Axis) on the Daily RRG, indicating aggressive immediate capital inflows.\n\n"
    else:
        playbook += "No clear immediate short-term momentum surges detected. Sit on hands or stick to core swings.\n\n"
        
    playbook += "#### 📈 Next Week Playbook (Swing Trade Leaders)\n"
    if top_week_leaders:
        playbook += f"For multi-day or weekly swing trades, allocate to **{', '.join(top_week_leaders)}**. These are the undisputed structural leaders on the Weekly RRG, firmly planted in the Leading quadrant with both high trend and high momentum.\n\n"
    else:
        playbook += "The market lacks structural leadership on the weekly timeframe. Be cautious with long swing trades.\n\n"
        
    playbook += "#### ⚠️ Fading Momentum Warnings\n"
    if fading:
        playbook += f"**Watch Out:** {', '.join(fading[:4])} have crossed down into the Weakening quadrant. Their structural trend is still high, but their immediate momentum has collapsed. This is a primary signal to take profits or tighten stop losses.\n\n"
    else:
        playbook += "No major sectors are currently showing structural deterioration.\n\n"
        
    return playbook

def fetch_dynamic_holdings():
    print("Extracting ETF holdings (Dynamic + Pure-Play Custom Baskets)...")
    dynamic_map = {}
    all_stocks = set()
    
    for etf in ETFS.keys():
        if etf in PURE_PLAY_BASKETS:
            dynamic_map[etf] = PURE_PLAY_BASKETS[etf]
            all_stocks.update(dynamic_map[etf])
        else:
            t = yf.Ticker(etf)
            try:
                holdings = t.funds_data.top_holdings
                if holdings is not None and not holdings.empty:
                    stock_list = holdings.index.tolist()
                    dynamic_map[etf] = stock_list
                    all_stocks.update(stock_list)
                else:
                    dynamic_map[etf] = FALLBACK_HOLDINGS.get(etf, [])
                    all_stocks.update(dynamic_map[etf])
            except Exception:
                dynamic_map[etf] = FALLBACK_HOLDINGS.get(etf, [])
                all_stocks.update(dynamic_map[etf])
            
    return dynamic_map, list(all_stocks)

def _load_holdings_cached(force_refresh=False):
    """Returns 24h cached ETF holdings map + flat symbol list, falling back to yfinance/FALLBACK_HOLDINGS."""
    cache_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cache")
    os.makedirs(cache_dir, exist_ok=True)
    cache_path = os.path.join(cache_dir, "sector_holdings_cache.json")
    if not force_refresh and os.path.exists(cache_path):
        try:
            import time as _time
            if (_time.time() - os.path.getmtime(cache_path)) < 86400:
                with open(cache_path, "r") as f:
                    cached = json.load(f)
                if isinstance(cached, dict) and len(cached) >= len(ETFS) - 2:
                    all_s = sorted({s for lst in cached.values() for s in lst if s})
                    return cached, all_s
        except Exception:
            pass
    dmap, all_s = fetch_dynamic_holdings()
    try:
        with open(cache_path, "w") as f:
            json.dump(dmap, f)
    except Exception:
        pass
    return dmap, all_s


def _load_intraday_live_latest(tickers):
    """Reads latest RTH Close & Timestamp per ticker from intraday_live.parquet in 1 DuckDB query."""
    live_pq = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "intraday_live.parquet")
    if not os.path.exists(live_pq) or not tickers:
        return {}, None
    clean = sorted({str(t).upper().strip() for t in tickers if t})
    try:
        import duckdb
        con = duckdb.connect()
        placeholders = ",".join(["?"] * len(clean))
        rows = con.execute(f"""
            WITH latest_sess AS (SELECT SUBSTR(MAX(Timestamp), 1, 10) AS sdate FROM '{live_pq}'),
            ranked AS (
                SELECT Ticker, Open, High, Low, Close, Volume, Timestamp,
                       ROW_NUMBER() OVER (PARTITION BY Ticker ORDER BY Timestamp DESC) AS rn
                FROM '{live_pq}'
                WHERE SUBSTR(Timestamp, 1, 10) = (SELECT sdate FROM latest_sess)
                  AND Ticker IN ({placeholders})
            )
            SELECT Ticker, Close, High, Low, Open, Volume, Timestamp
            FROM ranked WHERE rn = 1
        """, clean).fetchall()
        con.close()
        out = {}
        latest_ts = None
        for tk, cl, hi, lo, op, vol, ts in rows:
            if tk and cl is not None and float(cl) > 0:
                dt_norm = pd.to_datetime(str(ts)[:10])
                out[str(tk).upper()] = {
                    "date": dt_norm,
                    "open": float(op or cl),
                    "high": float(hi or cl),
                    "low": float(lo or cl),
                    "close": float(cl),
                    "volume": float(vol or 0),
                    "timestamp": str(ts),
                }
                if latest_ts is None or str(ts) > latest_ts:
                    latest_ts = str(ts)
        return out, latest_ts
    except Exception:
        return {}, None


def _overlay_live_on_ohlcv(df_hist, live_rec):
    if df_hist is None or df_hist.empty or not live_rec:
        return df_hist, False
    dt_live = live_rec["date"]
    last_dt = pd.to_datetime(df_hist.index[-1]).normalize()
    if dt_live < last_dt:
        return df_hist, False
    out = df_hist.copy()
    row_vals = {
        "Open": live_rec["open"],
        "High": live_rec["high"],
        "Low": live_rec["low"],
        "Close": live_rec["close"],
        "Volume": live_rec["volume"],
    }
    if dt_live == last_dt:
        for col, val in row_vals.items():
            if col in out.columns:
                out.iloc[-1, out.columns.get_loc(col)] = val
    else:
        new_row = pd.DataFrame([row_vals], index=[dt_live])
        out = pd.concat([out, new_row])
    return out, True


def _load_breadth_sync_map():
    """Loads latest internal-breadth coordinates & divergences from public/rrg_sma_data.json."""
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(base_dir, "public", "rrg_sma_data.json")
    out = {}
    if not os.path.exists(path):
        return out
    try:
        with open(path, "r") as f:
            raw = json.load(f)
        variants = raw.get("variants") or {}
        for vkey in ("daily__sectors__relative__ew", "daily__themes__relative__ew", "daily__all_rrg__relative__ew"):
            ranked = (variants.get(vkey) or {}).get("ranked") or []
            for r in ranked:
                etf = str(r.get("etf") or "").upper().strip()
                if not etf:
                    continue
                if etf not in out:
                    out[etf] = {
                        "breadth_quad": r.get("quadrant"),
                        "breadth_x": r.get("x"),
                        "breadth_y": r.get("y"),
                        "pct_50": r.get("pct_50"),
                        "pct_200": r.get("pct_200"),
                        "div_state": r.get("div_state"),
                        "div_label": r.get("div_label"),
                        "mtf_badge": r.get("mtf_badge"),
                        "crossing_target": r.get("crossing_target"),
                        "crossing_eta_days": r.get("crossing_eta_days"),
                    }
    except Exception:
        pass
    return out


def _load_earnings_guard_map():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cache", "stage_fundamentals_cache.json")
    out = {}
    if not os.path.exists(path):
        return out
    try:
        with open(path, "r") as f:
            raw = json.load(f)
        if isinstance(raw, dict):
            for tk, rec in raw.items():
                if isinstance(rec, dict) and rec.get("days_to_earnings") is not None:
                    dte = int(rec["days_to_earnings"])
                    out[str(tk).upper()] = {
                        "days_to_earnings": dte,
                        "next_earnings_date": rec.get("next_earnings_date"),
                        "earnings_risk_flag": bool(0 <= dte <= 7),
                    }
    except Exception:
        pass
    return out


def _compute_projection_eta(trail):
    """Computes 3-bar projected coordinates (proj_x, proj_y) & quadrant crossing ETA from latest trail."""
    if not trail or len(trail) < 3:
        last = trail[-1] if trail else {"x": 100.0, "y": 100.0}
        return {"proj_x": last["x"], "proj_y": last["y"], "vx": 0.0, "vy": 0.0, "crossing_target": None, "crossing_eta_days": None}

    pts = trail[-4:]
    vx = (float(pts[-1]["x"]) - float(pts[0]["x"])) / max(1, len(pts) - 1)
    vy = (float(pts[-1]["y"]) - float(pts[0]["y"])) / max(1, len(pts) - 1)
    cx = float(pts[-1]["x"])
    cy = float(pts[-1]["y"])
    proj_x = round(cx + vx * 3.0, 2)
    proj_y = round(cy + vy * 3.0, 2)

    crossing_target = None
    eta = None
    cands = []
    if cx < 100.0 and vx > 0.15:
        d = (100.0 - cx) / vx
        if 0.2 <= d <= 10.0:
            cands.append((d, "Leading" if (cy + vy * d) >= 100.0 else "Weakening"))
    elif cx >= 100.0 and vx < -0.15:
        d = (cx - 100.0) / abs(vx)
        if 0.2 <= d <= 10.0:
            cands.append((d, "Improving" if (cy + vy * d) >= 100.0 else "Lagging"))
    if cy < 100.0 and vy > 0.15:
        d = (100.0 - cy) / vy
        if 0.2 <= d <= 10.0:
            cands.append((d, "Leading" if (cx + vx * d) >= 100.0 else "Improving"))
    elif cy >= 100.0 and vy < -0.15:
        d = (cy - 100.0) / abs(vy)
        if 0.2 <= d <= 10.0:
            cands.append((d, "Weakening" if (cx + vx * d) >= 100.0 else "Lagging"))

    if cands:
        cands.sort(key=lambda z: z[0])
        eta = max(1, int(round(cands[0][0])))
        crossing_target = cands[0][1]

    return {
        "proj_x": proj_x,
        "proj_y": proj_y,
        "vx": round(vx, 2),
        "vy": round(vy, 2),
        "crossing_target": crossing_target,
        "crossing_eta_days": eta,
    }


def _sanitize_json(obj):
    import math as _math
    import numpy as _np
    if isinstance(obj, (bool, _np.bool_)):
        return bool(obj)
    if isinstance(obj, (int, _np.integer)):
        return int(obj)
    if isinstance(obj, (float, _np.floating)):
        v = float(obj)
        return None if (_math.isnan(v) or _math.isinf(v)) else v
    if isinstance(obj, dict):
        return {str(k): _sanitize_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_sanitize_json(v) for v in obj]
    return obj


def _load_parquet_daily_ohlcv(tickers):
    """Offline/resilient loader from DuckDB daily_ohlcv.parquet (5Y window)."""
    pq = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "daily_ohlcv.parquet")
    if not os.path.exists(pq) or not tickers:
        return {}
    try:
        import duckdb
        con = duckdb.connect()
        sym_sql = ",".join(f"'{t}'" for t in sorted(set(tickers)))
        df_l = con.execute(
            f"SELECT Ticker, CAST(Date AS DATE) AS dt, Open, High, Low, Close, Volume FROM '{pq}' WHERE Ticker IN ({sym_sql}) ORDER BY Ticker, dt ASC"
        ).df()
        con.close()
        out = {}
        df_l["dt"] = pd.to_datetime(df_l["dt"])
        for t, g in df_l.groupby("Ticker"):
            g = g.drop_duplicates(subset=["dt"], keep="last").set_index("dt").sort_index()
            out[t] = g[["Open", "High", "Low", "Close", "Volume"]]
        return out
    except Exception:
        return {}


def _extract_series(df_multi, ticker, col="Close"):
    try:
        if df_multi is None or getattr(df_multi, "empty", True):
            return pd.Series(dtype=float)
        if ticker in df_multi:
            s = df_multi[ticker][col].dropna()
            return s
        if isinstance(df_multi.columns, pd.MultiIndex) and ticker in df_multi.columns.get_level_values(0):
            return df_multi[ticker][col].dropna()
    except Exception:
        pass
    return pd.Series(dtype=float)


def generate_data(force_holdings=False):
    import time as _time
    import numpy as np
    t0 = _time.time()
    from rrg_emerging_calibrator import (
        CALIBRATION_PATH,
        calc_smoothed_jdk_rrg,
        evaluate_sector_mtf_emerging,
        load_deployed_calibration,
    )
    try:
        from brg.confluence import load_cross_engine_map, compute_atr_extension_and_plan
    except Exception:
        load_cross_engine_map = lambda: {}
        compute_atr_extension_and_plan = None

    calib_cfg = load_deployed_calibration()
    smooth_cfg = calib_cfg.get("jdk_smoothing", {})
    sector_cfg = calib_cfg.get("sector_mtf", {})

    calib_meta = {}
    if os.path.exists(CALIBRATION_PATH):
        try:
            with open(CALIBRATION_PATH, "r") as f:
                calib_meta = json.load(f)
        except Exception:
            calib_meta = {}

    bench_tickers = ['SPY', 'RSP', 'QQQ', 'IWM']
    etf_and_bench = list(ETFS.keys()) + bench_tickers
    dynamic_holdings_map, all_underlying = _load_holdings_cached(force_refresh=force_holdings)
    all_symbols = sorted(set(etf_and_bench + all_underlying))

    print(f"Loading 5Y daily OHLCV (DuckDB Lakehouse + Live Intraday overlay) for {len(all_symbols)} symbols...")
    parquet_all = _load_parquet_daily_ohlcv(all_symbols)
    missing_syms = [s for s in all_symbols if s not in parquet_all or len(parquet_all[s]) < 260]

    df = pd.DataFrame()
    if missing_syms:
        try:
            df = yf.download(missing_syms, period='5y', interval='1d', group_by='ticker', progress=False)
        except Exception:
            df = pd.DataFrame()

    try:
        df_intra = yf.download(etf_and_bench, period='5d', interval='15m', group_by='ticker', progress=False)
    except Exception:
        df_intra = pd.DataFrame()

    live_latest_map, live_ts = _load_intraday_live_latest(all_symbols)
    live_updated_count = 0

    def get_ohlcv_df(sym):
        nonlocal live_updated_count
        sym_u = sym.upper()
        base = parquet_all.get(sym_u)
        if base is None or len(base) < 200:
            s_c = _extract_series(df, sym_u, "Close")
            if len(s_c) >= 60:
                s_c.index = pd.to_datetime(s_c.index).tz_localize(None)
                base = pd.DataFrame({
                    "Open": _extract_series(df, sym_u, "Open").reindex(s_c.index).ffill(),
                    "High": _extract_series(df, sym_u, "High").reindex(s_c.index).ffill(),
                    "Low": _extract_series(df, sym_u, "Low").reindex(s_c.index).ffill(),
                    "Close": s_c,
                    "Volume": _extract_series(df, sym_u, "Volume").reindex(s_c.index).fillna(0.0),
                })
        if base is not None and sym_u in live_latest_map:
            base, did_ov = _overlay_live_on_ohlcv(base, live_latest_map[sym_u])
            if did_ov:
                live_updated_count += 1
        return base

    etf_ohlcv_map = {s: get_ohlcv_df(s) for s in etf_and_bench}
    etf_close_map = {s: (d["Close"].dropna() if d is not None and not d.empty else pd.Series(dtype=float)) for s, d in etf_ohlcv_map.items()}

    spy_close = etf_close_map.get('SPY', pd.Series(dtype=float))
    if len(spy_close) < 260:
        print("Error fetching S&P 500 baseline data.")
        return None

    spy_sma50 = spy_close.rolling(50).mean()
    spy_sma200 = spy_close.rolling(200).mean()
    spy_rsi = calculate_rsi(spy_close)

    # Generate Global Market Trend Meter
    spy_price = float(spy_close.iloc[-1])
    spy_s200 = float(spy_sma200.iloc[-1])
    spy_s50 = float(spy_sma50.iloc[-1])
    spy_r = float(spy_rsi.iloc[-1])

    if spy_price > spy_s50 and spy_price > spy_s200 and spy_r > 50:
        market_meter = {"status": "Bullish", "color": "#10b981", "desc": "Price above key moving averages. Momentum is positive."}
    elif spy_price < spy_s200:
        market_meter = {"status": "Bearish", "color": "#ef4444", "desc": "Price below 200 SMA. Structural downtrend."}
    elif spy_price < spy_s50 and spy_price > spy_s200:
        market_meter = {"status": "Correction", "color": "#f59e0b", "desc": "Short-term weakness but long-term trend remains intact."}
    else:
        market_meter = {"status": "Neutral", "color": "#94a3b8", "desc": "Market is chopping sideways without clear direction."}

    breadth_sync_map = _load_breadth_sync_map()
    cross_engine_map = load_cross_engine_map()
    earnings_map = _load_earnings_guard_map()

    data_payload = {
        "market_meter": market_meter,
        "live_intraday": {
            "active": bool(live_updated_count > 0),
            "updated_count": int(live_updated_count),
            "timestamp": live_ts,
        },
        "rrg": {
            'intraday': [],
            "daily": [],
            "weekly": [],
            "monthly": []
        },
        "benchmarks": {b: {"daily": [], "weekly": [], "monthly": []} for b in bench_tickers},
        "analysis": "",
        "calibration_summary": {
            "unique_stocks_tested": calib_meta.get("unique_stocks_tested", 0),
            "min_deploy_stocks": calib_meta.get("min_deploy_stocks", 100),
            "deploy_gate_passed": calib_meta.get("deploy_gate_passed", False),
            "updated_at": calib_meta.get("updated_at"),
            "sector_oos": calib_meta.get("sector_oos", {}),
            "mtf_stock_oos": calib_meta.get("mtf_stock_oos", {}),
            "emerging_engine_oos": calib_meta.get("emerging_engine_oos", {}),
            "discovered_limitations": calib_meta.get("discovered_limitations", []),
        },
        "last_updated": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }

    stock_analysis = {}
    for ticker in all_underlying:
        st_df = get_ohlcv_df(ticker)
        if st_df is None or st_df.empty:
            stock_analysis[ticker] = {"perf": 0, "stage": "Unknown", "momentum_text": "Unknown", "momentum_color": "neutral", "rs_spy_1mo": 0, "dist_200sma": 0}
            continue
        t_open, t_high, t_low, t_close, t_vol = st_df["Open"], st_df["High"], st_df["Low"], st_df["Close"], st_df["Volume"]

        if len(t_close) >= 200:
            try:
                t_sma200 = t_close.rolling(200).mean()
                t_sma50 = t_close.rolling(50).mean()
                t_ema21 = t_close.ewm(span=21, adjust=False).mean()
                t_macd, t_signal = calculate_macd(t_close)
                t_rsi = calculate_rsi(t_close)

                stage = calculate_stage(t_close, t_sma200)
                momentum_text, momentum_color = calculate_momentum_fade(t_macd, t_signal, t_rsi)

                curr_c = float(t_close.iloc[-1])
                s200_c = float(t_sma200.iloc[-1])
                s50_c = float(t_sma50.iloc[-1])
                s50_prev = float(t_sma50.iloc[-11]) if len(t_sma50) >= 11 else s50_c
                e21_c = float(t_ema21.iloc[-1])

                perf = ((curr_c / float(t_close.iloc[-2])) - 1.0) * 100.0
                spy_al = spy_close.reindex(t_close.index).ffill()
                rs_spy_1m = ((curr_c / float(spy_al.iloc[-1])) / (float(t_close.iloc[-21]) / float(spy_al.iloc[-21])) - 1.0) * 100.0 if len(t_close) >= 21 else 0.0
                rs_spy_3m = ((curr_c / float(spy_al.iloc[-1])) / (float(t_close.iloc[-64]) / float(spy_al.iloc[-64])) - 1.0) * 100.0 if len(t_close) >= 64 else rs_spy_1m

                h20 = float(t_high.iloc[-20:].max()) if len(t_high) >= 20 else curr_c
                l20 = float(t_low.iloc[-20:].min()) if len(t_low) >= 20 else curr_c
                range_pos_20d = (curr_c - l20) / (h20 - l20) if h20 > l20 else 0.5

                avg_vol_20d = float(t_vol.iloc[-20:].mean()) if len(t_vol) >= 20 else 0.0
                avg_dv_m = float((t_close.iloc[-20:] * t_vol.iloc[-20:]).mean() / 1e6) if len(t_vol) >= 20 else 0.0
                is_liquid = (curr_c >= 5.0) and (avg_vol_20d >= 5_000_000 or avg_dv_m >= 100.0)

                if len(t_open) >= 20 and len(t_vol) >= 20:
                    c20 = t_close.iloc[-20:].to_numpy()
                    o20 = t_open.reindex(t_close.index).ffill().iloc[-20:].to_numpy()
                    v20 = t_vol.reindex(t_close.index).fillna(0.0).iloc[-20:].to_numpy()
                    up_v = float(v20[c20 >= o20].sum()) if np.any(c20 >= o20) else 1.0
                    dn_v = float(v20[c20 < o20].sum()) if np.any(c20 < o20) else 1.0
                    ud_vol_20d = round(up_v / max(1.0, dn_v), 2)
                else:
                    ud_vol_20d = 1.0

                dist50_val = round(float(((curr_c / s50_c) - 1.0) * 100.0), 2)
                ext_flag = "EXTENDED" if dist50_val > 20.0 else ("IDEAL" if 0.0 <= dist50_val <= 12.0 else "NORMAL")
                ext_plan = (
                    compute_atr_extension_and_plan(t_close, high_s=t_high, low_s=t_low, ma20_val=float(t_close.rolling(20).mean().iloc[-1]), ma50_val=s50_c)
                    if compute_atr_extension_and_plan is not None
                    else {"atr_ext_20": None, "ext_guard": "HEALTHY", "trade_plan": {}}
                )
                cm = cross_engine_map.get(ticker.upper(), {})
                eg = earnings_map.get(ticker.upper(), {})

                stock_analysis[ticker] = {
                    "price": round(curr_c, 2),
                    "perf": round(float(perf), 2),
                    "stage": stage,
                    "momentum_text": momentum_text,
                    "momentum_color": momentum_color,
                    "rs_spy_1mo": round(float(rs_spy_1m), 2),
                    "rs_spy_3mo": round(float(rs_spy_3m), 2),
                    "dist_200sma": round(float(((curr_c / s200_c) - 1.0) * 100.0), 2),
                    "dist_50sma": dist50_val,
                    "dist_21ema": round(float(((curr_c / e21_c) - 1.0) * 100.0), 2),
                    "above_50sma": bool(curr_c > s50_c),
                    "sma50_rising": bool(s50_c > s50_prev),
                    "range_pos_20d": round(float(range_pos_20d), 2),
                    "ud_vol_20d": ud_vol_20d,
                    "avg_vol_20d": int(avg_vol_20d),
                    "avg_dollar_vol_m": round(avg_dv_m, 1),
                    "is_liquid": bool(is_liquid),
                    "ext_flag": ext_flag,
                    "atr_ext_20": ext_plan.get("atr_ext_20"),
                    "ext_guard": ext_plan.get("ext_guard"),
                    "trade_plan": ext_plan.get("trade_plan"),
                    "confluence_badges": cm.get("badges", []),
                    "confluence_count": int(cm.get("confluence_count", 0)),
                    "call_wall": cm.get("call_wall"),
                    "put_wall": cm.get("put_wall"),
                    "days_to_earnings": eg.get("days_to_earnings"),
                    "earnings_risk_flag": bool(eg.get("earnings_risk_flag")),
                    "_close": t_close,
                }
            except Exception:
                stock_analysis[ticker] = {"perf": 0, "stage": "Error", "momentum_text": "Error", "momentum_color": "neutral", "rs_spy_1mo": 0, "dist_200sma": 0}
        elif len(t_close) >= 2:
            perf = ((t_close.iloc[-1] / t_close.iloc[-2]) - 1) * 100
            stock_analysis[ticker] = {"perf": float(perf), "stage": "Insufficient Data", "momentum_text": "Neutral", "momentum_color": "neutral", "rs_spy_1mo": 0, "dist_200sma": 0}
        else:
            stock_analysis[ticker] = {"perf": 0, "stage": "Unknown", "momentum_text": "Unknown", "momentum_color": "neutral", "rs_spy_1mo": 0, "dist_200sma": 0}

    chart_dates = spy_close.index[-15:]

    for ticker, name in ETFS.items():
        t_close = etf_close_map.get(ticker, pd.Series(dtype=float))
        if len(t_close) < 260:
            continue

        spy_aligned = spy_close.reindex(t_close.index).ffill()
        rs = (t_close / spy_aligned).dropna()

        d_ratio, d_mom = calc_smoothed_jdk_rrg(
            rs,
            smooth_cfg.get("daily_norm", 14),
            smooth_cfg.get("daily_rs_ema", 2),
            smooth_cfg.get("daily_mom_ema", 2),
            smooth_cfg.get("daily_mom_norm", 14),
        )
        w_ratio, w_mom = calc_smoothed_jdk_rrg(
            rs,
            smooth_cfg.get("weekly_norm", 65),
            smooth_cfg.get("weekly_rs_ema", 4),
            smooth_cfg.get("weekly_mom_ema", 3),
            smooth_cfg.get("weekly_mom_norm", 35),
        )
        m_ratio, m_mom = calc_smoothed_jdk_rrg(
            rs,
            smooth_cfg.get("monthly_norm", 200),
            smooth_cfg.get("monthly_rs_ema", 8),
            smooth_cfg.get("monthly_mom_ema", 4),
            smooth_cfg.get("monthly_mom_norm", 65),
        )

        mtf_emerging = evaluate_sector_mtf_emerging(
            m_ratio, m_mom, w_ratio, w_mom, d_ratio, d_mom, t_close, spy_aligned, sector_cfg
        )

        i_trail = []
        if df_intra is not None and not getattr(df_intra, "empty", True) and ticker in df_intra and 'SPY' in df_intra:
            t_close_intra = df_intra[ticker]['Close'].dropna()
            spy_close_intra = df_intra['SPY']['Close'].dropna()
            if len(t_close_intra) > 20 and len(spy_close_intra) > 20:
                idx = t_close_intra.index.intersection(spy_close_intra.index)
                if len(idx) > 20:
                    rs_intra = t_close_intra.loc[idx] / spy_close_intra.loc[idx]
                    i_ratio, i_mom = calc_smoothed_jdk_rrg(rs_intra.dropna(), 14, 2, 2, 14)
                    i_dates = i_ratio.index[-15:]
                    for dt in i_dates:
                        if dt in i_ratio.index and dt in i_mom.index:
                            i_trail.append({
                                "date": dt.strftime('%Y-%m-%d %H:%M'),
                                "x": round(float(i_ratio.loc[dt]), 2),
                                "y": round(float(i_mom.loc[dt]), 2)
                            })

        top_stocks = []
        if ticker in dynamic_holdings_map:
            holdings = dynamic_holdings_map[ticker]
            holding_perfs = []
            for h in holdings:
                if h in stock_analysis:
                    s_data = {k: v for k, v in stock_analysis[h].items() if k != "_close"}
                    # Compute stock RS vs this sector ETF over 1 month
                    rs_sec_1m = s_data.get("rs_spy_1mo", 0.0)
                    st_close = stock_analysis[h].get("_close")
                    if st_close is not None and len(st_close) >= 21 and len(t_close) >= 21:
                        try:
                            etf_al = t_close.reindex(st_close.index).ffill()
                            rs_sec_1m = round(
                                ((float(st_close.iloc[-1]) / float(etf_al.iloc[-1])) / (float(st_close.iloc[-21]) / float(etf_al.iloc[-21])) - 1.0) * 100.0,
                                2,
                            )
                        except Exception:
                            pass
                    s_data["ticker"] = h
                    s_data["rs_sector_1mo"] = rs_sec_1m
                    # Rank by structural Stage 2 / RS quality instead of noisy 1-day jump
                    qual_rank = (
                        (25.0 if s_data.get("above_50sma") else 0.0)
                        + (10.0 if "Stage 2" in str(s_data.get("stage", "")) else 0.0)
                        + (8.0 if s_data.get("is_liquid") else 0.0)
                        + float(s_data.get("rs_spy_1mo", 0.0)) * 1.5
                        + float(s_data.get("rs_spy_3mo", 0.0)) * 0.5
                        + (float(s_data.get("range_pos_20d", 0.5)) - 0.5) * 20.0
                    )
                    s_data["_rank"] = qual_rank
                    holding_perfs.append(s_data)
            holding_perfs.sort(key=lambda x: x.get("_rank", x.get("perf", 0)), reverse=True)
            for hp in holding_perfs[:10]:
                hp.pop("_rank", None)
            top_stocks = holding_perfs[:10]

        def build_trail(r_series, m_series):
            trail = []
            for date in chart_dates:
                if date in r_series.index and date in m_series.index:
                    trail.append({
                        "date": date.strftime('%Y-%m-%d'),
                        "x": round(float(r_series.loc[date]), 2),
                        "y": round(float(m_series.loc[date]), 2)
                    })
            return trail

        d_trail = build_trail(d_ratio, d_mom)
        w_trail = build_trail(w_ratio, w_mom)
        m_trail = build_trail(m_ratio, m_mom)

        b_sync = breadth_sync_map.get(ticker)
        base_obj = {
            "ticker": ticker,
            "name": name,
            "mtf_emerging": mtf_emerging,
            "breadth_sync": b_sync,
            "top_stocks": top_stocks
        }

        if len(i_trail) > 0:
            i_obj = base_obj.copy(); i_obj["trail"] = i_trail; i_obj["projection"] = _compute_projection_eta(i_trail)
            data_payload["rrg"]["intraday"].append(i_obj)
        if len(d_trail) > 0:
            d_obj = base_obj.copy(); d_obj["trail"] = d_trail; d_obj["projection"] = _compute_projection_eta(d_trail)
            data_payload["rrg"]["daily"].append(d_obj)
        if len(w_trail) > 0:
            w_obj = base_obj.copy(); w_obj["trail"] = w_trail; w_obj["projection"] = _compute_projection_eta(w_trail)
            data_payload["rrg"]["weekly"].append(w_obj)
        if len(m_trail) > 0:
            m_obj = base_obj.copy(); m_obj["trail"] = m_trail; m_obj["projection"] = _compute_projection_eta(m_trail)
            data_payload["rrg"]["monthly"].append(m_obj)

        # Compute multi-benchmark slim trails (RSP / QQQ / IWM) + mirror SPY for instant client switching
        for bm in bench_tickers:
            if bm == 'SPY':
                if d_trail:
                    data_payload["benchmarks"]["SPY"]["daily"].append({"ticker": ticker, "name": name, "trail": d_trail, "projection": _compute_projection_eta(d_trail)})
                if w_trail:
                    data_payload["benchmarks"]["SPY"]["weekly"].append({"ticker": ticker, "name": name, "trail": w_trail, "projection": _compute_projection_eta(w_trail)})
                if m_trail:
                    data_payload["benchmarks"]["SPY"]["monthly"].append({"ticker": ticker, "name": name, "trail": m_trail, "projection": _compute_projection_eta(m_trail)})
            else:
                bm_close = etf_close_map.get(bm, pd.Series(dtype=float))
                if len(bm_close) >= 260:
                    bm_al = bm_close.reindex(t_close.index).ffill()
                    rs_bm = (t_close / bm_al).dropna()
                    if len(rs_bm) >= 220:
                        bd_r, bd_m = calc_smoothed_jdk_rrg(rs_bm, smooth_cfg.get("daily_norm", 14), smooth_cfg.get("daily_rs_ema", 2), smooth_cfg.get("daily_mom_ema", 2), smooth_cfg.get("daily_mom_norm", 14))
                        bw_r, bw_m = calc_smoothed_jdk_rrg(rs_bm, smooth_cfg.get("weekly_norm", 65), smooth_cfg.get("weekly_rs_ema", 4), smooth_cfg.get("weekly_mom_ema", 3), smooth_cfg.get("weekly_mom_norm", 35))
                        bm_r, bm_m = calc_smoothed_jdk_rrg(rs_bm, smooth_cfg.get("monthly_norm", 200), smooth_cfg.get("monthly_rs_ema", 8), smooth_cfg.get("monthly_mom_ema", 4), smooth_cfg.get("monthly_mom_norm", 65))
                        bd_t = build_trail(bd_r, bd_m)
                        bw_t = build_trail(bw_r, bw_m)
                        bm_t = build_trail(bm_r, bm_m)
                        if bd_t:
                            data_payload["benchmarks"][bm]["daily"].append({"ticker": ticker, "name": name, "trail": bd_t, "projection": _compute_projection_eta(bd_t)})
                        if bw_t:
                            data_payload["benchmarks"][bm]["weekly"].append({"ticker": ticker, "name": name, "trail": bw_t, "projection": _compute_projection_eta(bw_t)})
                        if bm_t:
                            data_payload["benchmarks"][bm]["monthly"].append({"ticker": ticker, "name": name, "trail": bm_t, "projection": _compute_projection_eta(bm_t)})

    data_payload["analysis"] = generate_super_app_playbook(data_payload["rrg"])
    data_payload["generation_sec"] = round(_time.time() - t0, 2)
    data_payload = _sanitize_json(data_payload)

    output_file = '/Users/amitkumar/Desktop/SectorTrackerApp/public/sector_flow.json'

    with open(output_file, 'w') as f:
        json.dump(data_payload, f)

    print(f"Successfully generated Calibrated Expert Stage Analysis payload to {output_file} in {data_payload['generation_sec']}s")
    return data_payload

if __name__ == "__main__":
    generate_data()
