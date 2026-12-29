"""
Stage Analysis & CANSLIM Quantitative Super-Terminal Engine v3.0
=================================================================
Combines Stan Weinstein's 4-Stage Lifecycle Model (with all 12 Granular Sub-Stages)
and William J. O'Neil's 7-Pillar CANSLIM Growth Investing Methodology.

v3.0 Elite Accuracy Breakthroughs:
  1. Sector & Industry Group Stage Confluence (O'Neil's #1 Law):
     - Tracks Sector ETFs (SMH, IGV, FINX, XLY, XLE, QQQ, SPY).
     - Identifies Dual Stage 2 Tailwinds (Stock & Sector both in Stage 2).
  2. Triple-Timeframe Stage Confluence (Monthly + Weekly + Daily):
     - Monthly: Secular Macro Cycle (10-month / 30-month MA stack).
     - Weekly: Primary Weinstein Cycle (10-week / 30-week MA).
     - Daily: Tactical Execution (Minervini Trend Template: 10-EMA, 21-EMA, 50-SMA, 200-SMA).
     - "Triple Green Stage 2" institutional alignment badge.
  3. Institutional Undercut & Rally (U&R) / Shakeout Detector:
     - Detects when price undercuts a base low by 0.5-3.5% and immediately reclaims it on volume.
  4. 3-Quarter Acceleration Matrix (Delta EPS & Delta Sales):
     - Quantifies sequential second-derivative acceleration across Q-2 -> Q-1 -> Q0.
  5. Power Earnings Gap (PEG) & Episodic Pivot Engine:
     - Gaps up >= +6.5% on >= 2.2x volume with anchored support floor.
  6. Volume Spread Analysis (VSA) & IBD-Style A/D Rating (A+, A, B, C, D, E).
  7. AI Trade Council Conviction Synthesizer (0-100 pts) & Dynamic R/R Simulator.
"""

import os
import sys
import json
import math
import time
import datetime
import threading
import warnings
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import pandas as pd
import yfinance as yf

warnings.filterwarnings("ignore")

CACHE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'cache')
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data')
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.makedirs(CACHE_DIR, exist_ok=True)
CACHE_FILE = os.path.join(CACHE_DIR, 'stage_canslim_cache.json')
CACHE_FILE_LIQUID = os.path.join(CACHE_DIR, 'stage_canslim_cache_liquid.json')
CACHE_FILE_CORE38 = os.path.join(CACHE_DIR, 'stage_canslim_cache_core38.json')
FUNDAMENTALS_CACHE_FILE = os.path.join(CACHE_DIR, 'stage_fundamentals_cache.json')
CACHE_TTL_SECONDS = 3600  # 1 hour cache
FUNDAMENTALS_TTL_SECONDS = 86400  # 24 hour fundamentals cache

_FUND_LOCK = threading.Lock()
_CACHE_LOCK = threading.Lock()
_OHLCV_BATCH_CACHE = {}
_FUNDAMENTALS_MEM = {}
_FUNDAMENTALS_LOADED = False
_RS_DIST_MEM = []  # sorted list of weighted raw momentum returns for single-stock RS 1-99 mapping

_ETF_BLOCKLIST = {
    "SPY", "QQQ", "IWM", "DIA", "VTI", "VOO", "IVV", "TLT", "SHY", "IEF", "BIL", "SGOV",
    "BND", "AGG", "TIP", "MUB", "HYG", "LQD", "JNK", "SQQQ", "TQQQ", "UVXY", "VXX",
    "SPXU", "SPXS", "UPRO", "SDOW", "UDOW", "QID", "PSQ", "SDS", "SSO", "SOXL", "SOXS",
    "LABU", "LABD", "TNA", "TZA", "GLD", "SLV", "IAU", "USO", "UNG", "UUP", "FXI", "KWEB",
    "EEM", "EFA", "EWZ", "VEA", "VWO", "ARKK", "XLF", "XLK", "XLE", "XLI", "XLY", "XLP",
    "XLU", "XLV", "XLB", "XLC", "XLRE", "SMH", "IGV", "XBI", "IBB", "ITA", "XHB", "KRE",
    "XME", "GDX", "GDXJ", "CIBR", "BUG", "HACK", "BOTZ", "ROBO", "CLOU", "QTUM", "URA", "NLR",
    "IYT", "XTN", "XAR", "ITB", "FINX"
}

_GICS_SECTOR_TO_ETF = {
    "Technology": ("XLK", "Information Technology"),
    "Financial Services": ("XLF", "Financial Services"),
    "Financials": ("XLF", "Financial Services"),
    "Energy": ("XLE", "Energy"),
    "Industrials": ("XLI", "Industrials"),
    "Consumer Cyclical": ("XLY", "Consumer Discretionary"),
    "Consumer Discretionary": ("XLY", "Consumer Discretionary"),
    "Consumer Defensive": ("XLP", "Consumer Staples"),
    "Consumer Staples": ("XLP", "Consumer Staples"),
    "Utilities": ("XLU", "Utilities"),
    "Healthcare": ("XLV", "Health Care"),
    "Health Care": ("XLV", "Health Care"),
    "Basic Materials": ("XLB", "Materials"),
    "Materials": ("XLB", "Materials"),
    "Communication Services": ("XLC", "Communication Services"),
    "Real Estate": ("XLRE", "Real Estate"),
}

_INDUSTRY_TO_ETF = [
    (("semiconductor", "chip", "wafer"), "SMH"),
    (("software", "saas", "cloud", "application", "infrastructure"), "IGV"),
    (("cyber", "security"), "CIBR"),
    (("biotech", "genom"), "XBI"),
    (("uranium", "nuclear"), "URA"),
    (("aerospace", "defense"), "ITA"),
    (("homebuild", "residential construction"), "XHB"),
    (("regional bank",), "KRE"),
    (("gold", "silver", "precious metal"), "GDX"),
    (("steel", "aluminum", "copper", "mining", "metal"), "XME"),
    (("railroad", "trucking", "airline", "freight", "logistics"), "IYT"),
]

_MARKET_CAP_MAP_CACHE = None

def _load_market_cap_map():
    global _MARKET_CAP_MAP_CACHE
    if _MARKET_CAP_MAP_CACHE is not None:
        return _MARKET_CAP_MAP_CACHE
    path = os.path.join(DATA_DIR, 'market_cap_cache.json')
    try:
        if os.path.exists(path):
            with open(path, 'r') as f:
                data = json.load(f)
                if isinstance(data, dict):
                    _MARKET_CAP_MAP_CACHE = data
                    return _MARKET_CAP_MAP_CACHE
    except Exception:
        pass
    _MARKET_CAP_MAP_CACHE = {}
    return _MARKET_CAP_MAP_CACHE

def _sanitize_json(obj):
    if isinstance(obj, (bool, np.bool_)):
        return bool(obj)
    if isinstance(obj, (int, np.integer)):
        return int(obj)
    if isinstance(obj, (float, np.floating)):
        v = float(obj)
        return None if (math.isnan(v) or math.isinf(v)) else v
    if isinstance(obj, dict):
        return {str(k): _sanitize_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_sanitize_json(v) for v in obj]
    return obj

# High-liquid growth and momentum universe
STAGE_CANSLIM_UNIVERSE = [
    "NVDA", "AAPL", "MSFT", "AMZN", "META", "GOOGL", "TSLA", "AMD", "AVGO",
    "SMCI", "ARM", "PLTR", "COIN", "NFLX", "OXY", "CRWD", "PANW", "CELH",
    "ANET", "UBER", "APP", "MELI", "LULU", "DKNG", "SHOP", "NET", "SNOW",
    "DDOG", "ZS", "MDB", "NOW", "TTD", "ELF", "DUOL", "WING", "CAVA", "SPY", "QQQ"
]

# Sector / Industry Mapping
TICKER_SECTOR_MAP = {
    "NVDA": ("SMH", "Semiconductor Devices & AI Hardware"),
    "AMD": ("SMH", "Semiconductor Microprocessors"),
    "AVGO": ("SMH", "Broadband & Networking Semiconductors"),
    "ARM": ("SMH", "Semiconductor IP Architecture"),
    "SMCI": ("SMH", "AI Server Infrastructure"),
    "MSFT": ("IGV", "Enterprise Cloud & Software"),
    "PLTR": ("IGV", "Enterprise AI & Defense Analytics"),
    "CRWD": ("IGV", "Cloud Cybersecurity"),
    "PANW": ("IGV", "Enterprise Cybersecurity"),
    "NET": ("IGV", "Edge Cloud & Content Delivery"),
    "SNOW": ("IGV", "Cloud Data Warehousing"),
    "DDOG": ("IGV", "Cloud Infrastructure Monitoring"),
    "ZS": ("IGV", "Zero Trust Cloud Security"),
    "MDB": ("IGV", "NoSQL Database Platforms"),
    "NOW": ("IGV", "Enterprise Workflow Automation"),
    "AAPL": ("QQQ", "Consumer Electronics & Services"),
    "AMZN": ("QQQ", "E-Commerce & Cloud Infrastructure"),
    "META": ("QQQ", "Social Platforms & Generative AI"),
    "GOOGL": ("QQQ", "Search & Cloud Platforms"),
    "NFLX": ("QQQ", "Streaming Media Entertainment"),
    "UBER": ("QQQ", "Mobility & Delivery Platforms"),
    "SHOP": ("QQQ", "E-Commerce Merchant Solutions"),
    "TTD": ("QQQ", "Programmatic AdTech"),
    "APP": ("QQQ", "Mobile App Monetization Engine"),
    "COIN": ("FINX", "Crypto Exchange & Custodial Infrastructure"),
    "TSLA": ("XLY", "Electric Vehicles & Clean Energy"),
    "LULU": ("XLY", "Athletic Apparel"),
    "DKNG": ("XLY", "Digital Sports Gaming"),
    "CELH": ("XLY", "Functional Energy Beverages"),
    "ELF": ("XLY", "Beauty & Cosmetics"),
    "DUOL": ("QQQ", "EdTech Learning Platforms"),
    "WING": ("XLY", "Franchised Fast-Casual Dining"),
    "CAVA": ("XLY", "Mediterranean Fast-Casual Dining"),
    "MELI": ("XLY", "Latin America E-Commerce & FinTech"),
    "OXY": ("XLE", "Oil & Gas Exploration"),
    "SPY": ("SPY", "S&P 500 Benchmark"),
    "QQQ": ("QQQ", "Nasdaq 100 Benchmark")
}

def fetch_ohlcv(ticker, period="5y", interval="1d"):
    """Fetches clean daily OHLCV dataframe over 5-year historical horizon (checks batch cache first)."""
    sym = ticker.upper().strip()
    if period == "5y" and interval == "1d" and sym in _OHLCV_BATCH_CACHE:
        return _OHLCV_BATCH_CACHE[sym]

    lakehouse_path = os.path.join(DATA_DIR, 'daily_ohlcv.parquet')
    if os.path.exists(lakehouse_path):
        try:
            import duckdb
            con = duckdb.connect()
            df_l = con.execute(
                "SELECT Date, Open, High, Low, Close, Volume FROM read_parquet(?) WHERE Ticker = ? ORDER BY Date ASC",
                [lakehouse_path, sym]
            ).df()
            con.close()
            if df_l is not None and len(df_l) >= 60:
                df_l['Date'] = pd.to_datetime(df_l['Date']).dt.tz_localize(None)
                return df_l[['Date', 'Open', 'High', 'Low', 'Close', 'Volume']].copy()
        except Exception:
            pass

    try:
        t = yf.Ticker(sym)
        df = t.history(period=period, interval=interval)
        if df is None or len(df) < 60:
            return None
        df = df.reset_index()
        date_col = 'Date' if 'Date' in df.columns else 'Datetime'
        df['Date'] = pd.to_datetime(df[date_col]).dt.tz_localize(None)
        df = df.sort_values('Date').reset_index(drop=True)
        return df[['Date', 'Open', 'High', 'Low', 'Close', 'Volume']].copy()
    except Exception as e:
        print(f"Error fetching {sym}: {e}")
        return None


def _batch_load_ohlcv_from_parquet(tickers):
    """Loads 5Y daily OHLCV for all target tickers in ONE vectorized DuckDB query."""
    global _OHLCV_BATCH_CACHE
    lakehouse_path = os.path.join(DATA_DIR, 'daily_ohlcv.parquet')
    if not os.path.exists(lakehouse_path) or not tickers:
        return {}
    clean_syms = sorted({str(t).upper().strip() for t in tickers if t})
    loaded = {}
    try:
        import duckdb
        con = duckdb.connect()
        placeholders = ",".join(["?"] * len(clean_syms))
        query = f"""
            SELECT Ticker, Date, Open, High, Low, Close, Volume
            FROM '{lakehouse_path}'
            WHERE Ticker IN ({placeholders})
            ORDER BY Ticker, Date ASC
        """
        df_all = con.execute(query, clean_syms).df()
        con.close()
        if df_all is not None and not df_all.empty:
            df_all['Date'] = pd.to_datetime(df_all['Date']).dt.tz_localize(None)
            for sym, grp in df_all.groupby('Ticker', sort=False):
                if len(grp) >= 60:
                    df_sym = grp[['Date', 'Open', 'High', 'Low', 'Close', 'Volume']].reset_index(drop=True)
                    loaded[sym] = df_sym
                    _OHLCV_BATCH_CACHE[sym] = df_sym
    except Exception as e:
        print(f"[Stage+CANSLIM] Batch DuckDB OHLCV load error: {e}")
    return loaded


def get_liquid_growth_universe(max_tickers=250):
    """Returns Top ~250 liquid US growth stocks from DuckDB lakehouse while preserving Core 38 coverage."""
    lakehouse_path = os.path.join(DATA_DIR, 'daily_ohlcv.parquet')
    core_equities = [t for t in STAGE_CANSLIM_UNIVERSE if t not in ("SPY", "QQQ")]
    if not os.path.exists(lakehouse_path):
        return list(STAGE_CANSLIM_UNIVERSE)

    mc_map = _load_market_cap_map()
    candidates = []
    try:
        import duckdb
        con = duckdb.connect()
        rows = con.execute(f"""
            WITH max_dt AS (SELECT MAX(Date) AS mdate FROM '{lakehouse_path}'),
            recent AS (
                SELECT Ticker, Date, Close, Volume,
                       ROW_NUMBER() OVER (PARTITION BY Ticker ORDER BY Date DESC) AS rn
                FROM '{lakehouse_path}'
                WHERE Date >= (SELECT mdate - INTERVAL '400 days' FROM max_dt)
            ),
            stats AS (
                SELECT Ticker,
                       COUNT(*) AS n_bars,
                       MAX(CASE WHEN rn = 1 THEN Close END) AS last_close,
                       MAX(CASE WHEN rn = 63 THEN Close END) AS close_63,
                       AVG(CASE WHEN rn <= 20 THEN Volume END) AS avg_vol_20,
                       AVG(CASE WHEN rn <= 20 THEN Close * Volume END) AS avg_dvol_20
                FROM recent
                GROUP BY Ticker
            )
            SELECT Ticker, last_close, close_63, avg_vol_20, avg_dvol_20, n_bars
            FROM stats
            WHERE n_bars >= 180
              AND last_close >= 10.0
              AND avg_vol_20 >= 1000000
              AND avg_dvol_20 >= 50000000
            ORDER BY avg_dvol_20 DESC
            LIMIT 650
        """).fetchall()
        con.close()

        for sym, last_close, close_63, avg_vol_20, avg_dvol_20, _ in rows:
            sym_u = str(sym or "").upper().strip()
            if not sym_u or sym_u in _ETF_BLOCKLIST or not sym_u.replace("-", "").isalpha():
                continue
            mc_info = mc_map.get(sym_u, {})
            # Exclude ETFs & funds (real equities have a non-empty GICS sector or is_etf=False)
            if mc_info.get("is_etf") is True and (
                (mc_info.get("market_cap") or 0) > 0
                or not str(mc_info.get("sector") or "").strip()
            ):
                continue
            mc_name = str(mc_info.get("name") or "").lower()
            if any(tok in mc_name for tok in (" etf", "ishares", "spdr", "proshares", "direxion", "invesco ", "vanguard ", "wisdomtree")):
                continue
            ret_63 = ((last_close - close_63) / close_63) if (close_63 and close_63 > 0) else 0.0
            score = math.log10(max(1.0, float(avg_dvol_20))) + max(-0.5, min(1.5, float(ret_63))) * 1.2
            candidates.append((score, sym_u))
    except Exception as e:
        print(f"[Stage+CANSLIM] Liquid universe query warning: {e}")

    candidates.sort(key=lambda x: x[0], reverse=True)
    selected = []
    seen = set()
    for sym in core_equities:
        if sym not in seen:
            selected.append(sym)
            seen.add(sym)
    for _, sym in candidates:
        if len(selected) >= max_tickers:
            break
        if sym not in seen:
            selected.append(sym)
            seen.add(sym)
    return selected if selected else list(STAGE_CANSLIM_UNIVERSE)

def compute_weekly_bars(df_daily):
    """Resamples daily OHLCV into Friday-ending weekly bars."""
    if df_daily is None or len(df_daily) < 10:
        return None
    df = df_daily.copy()
    df.set_index('Date', inplace=True)
    df_weekly = df.resample('W-FRI').agg({
        'Open': 'first',
        'High': 'max',
        'Low': 'min',
        'Close': 'last',
        'Volume': 'sum'
    }).dropna().reset_index()
    return df_weekly

def compute_monthly_bars(df_daily):
    """Resamples daily OHLCV into month-ending bars."""
    if df_daily is None or len(df_daily) < 30:
        return None
    df = df_daily.copy()
    df.set_index('Date', inplace=True)
    df_monthly = df.resample('ME').agg({
        'Open': 'first',
        'High': 'max',
        'Low': 'min',
        'Close': 'last',
        'Volume': 'sum'
    }).dropna().reset_index()
    return df_monthly

def compute_mansfield_rs(df_stock_weekly, df_spy_weekly, window=52):
    """
    Computes Stan Weinstein's Mansfield Relative Strength vs SPY on weekly data.
    R_t = Close_stock / Close_spy
    RS_Mansfield = ((R_t / SMA(R_t, window)) - 1) * 100
    """
    try:
        m = pd.merge(
            df_stock_weekly[['Date', 'Close']].rename(columns={'Close': 'Close_stock'}),
            df_spy_weekly[['Date', 'Close']].rename(columns={'Close': 'Close_spy'}),
            on='Date', how='inner'
        ).sort_values('Date').reset_index(drop=True)

        if len(m) < window + 5:
            window = max(10, len(m) // 2)

        m['Raw_RS'] = m['Close_stock'] / m['Close_spy']
        m['RS_SMA'] = m['Raw_RS'].rolling(window=window).mean()
        m['Mansfield_RS'] = ((m['Raw_RS'] / m['RS_SMA']) - 1.0) * 100.0
        return m[['Date', 'Raw_RS', 'Mansfield_RS']].copy()
    except Exception as e:
        print(f"Mansfield RS error: {e}")
        return None

# ==============================================================================
# 1. SECTOR & INDUSTRY GROUP CONFLUENCE (O'NEIL'S #1 LAW)
# ==============================================================================
_ETF_REVERSE_MAP = None

def _get_etf_reverse_map():
    global _ETF_REVERSE_MAP
    if _ETF_REVERSE_MAP is not None:
        return _ETF_REVERSE_MAP
    rev = {}
    etf_names = {
        "SMH": "Semiconductors", "IGV": "Expanded Tech-Software", "CIBR": "Cybersecurity",
        "XBI": "Biotech & Genomics", "URA": "Uranium & Nuclear", "NLR": "Nuclear & Clean Energy",
        "ITA": "Aerospace & Defense", "XAR": "Aerospace & Defense", "XHB": "Homebuilders",
        "ITB": "Home Construction", "KRE": "Regional Banking", "XME": "Metals & Mining",
        "GDX": "Gold Miners", "BOTZ": "AI & Robotics", "CLOU": "Cloud Computing",
        "XLK": "Information Technology", "XLF": "Financials", "XLE": "Energy",
        "XLI": "Industrials", "XLY": "Consumer Discretionary", "XLP": "Consumer Staples",
        "XLU": "Utilities", "XLV": "Health Care", "XLB": "Materials",
        "XLC": "Communication Services", "XLRE": "Real Estate"
    }
    try:
        # Thematic ETFs first so they aren't overwritten by broad spiders
        order = [k for k in ETF_CONSTITUENTS_MAP.keys() if k not in ("SPY", "QQQ", "IWM", "XLK", "XLF", "XLE", "XLI", "XLY", "XLP", "XLU", "XLV", "XLB", "XLC", "XLRE")]
        order += ["XLK", "XLF", "XLE", "XLI", "XLY", "XLP", "XLU", "XLV", "XLB", "XLC", "XLRE"]
        for etf in order:
            for sym in ETF_CONSTITUENTS_MAP.get(etf, []):
                s_u = str(sym).upper().strip()
                if s_u not in rev:
                    rev[s_u] = (etf, etf_names.get(etf, etf))
    except Exception:
        pass
    _ETF_REVERSE_MAP = rev
    return _ETF_REVERSE_MAP


def resolve_sector_etf(ticker):
    sym = str(ticker or "").upper().strip()
    if sym in TICKER_SECTOR_MAP:
        return TICKER_SECTOR_MAP[sym]

    rev = _get_etf_reverse_map()
    if sym in rev:
        return rev[sym]

    mc = _load_market_cap_map().get(sym, {})
    sec_str = str(mc.get("sector") or "").strip()
    ind_str = str(mc.get("industry") or "").strip()
    ind_l = ind_str.lower()

    for keywords, etf in _INDUSTRY_TO_ETF:
        if any(kw in ind_l for kw in keywords):
            return (etf, ind_str or etf)

    if sec_str in _GICS_SECTOR_TO_ETF:
        etf, label = _GICS_SECTOR_TO_ETF[sec_str]
        return (etf, ind_str or label)

    return ("SPY", "Broad Market Equities")


_SECTOR_CACHE = {}
def get_sector_data(sector_etf):
    global _SECTOR_CACHE
    etf_u = str(sector_etf).upper().strip()
    if etf_u in _SECTOR_CACHE:
        return _SECTOR_CACHE[etf_u]
    df_daily = fetch_ohlcv(etf_u, period="5y")
    if df_daily is not None:
        df_weekly = compute_weekly_bars(df_daily)
        _SECTOR_CACHE[etf_u] = (df_daily, df_weekly)
        return _SECTOR_CACHE[etf_u]
    return None, None


def evaluate_sector_confluence(ticker, stock_stage):
    """
    Evaluates real Sector ETF stage dynamically and computes 'Double Stage 2 Tailwind'.
    """
    sector_etf, industry_name = resolve_sector_etf(ticker)

    sec_daily, sec_weekly = get_sector_data(sector_etf)
    if sec_weekly is None or len(sec_weekly) < 30:
        return {
            "sector_etf": sector_etf,
            "industry_name": industry_name,
            "sector_stage": "Unknown (Sector Data N/A)",
            "sector_stage_id": "N/A",
            "sector_ma30_slope": 0.0,
            "has_sector_tailwind": False,
            "tailwind_badge": "SECTOR DATA UNAVAILABLE"
        }

    sec_w = sec_weekly.copy()
    sec_w['MA30'] = sec_w['Close'].rolling(30).mean()
    curr_c = float(sec_w['Close'].iloc[-1])
    curr_ma30 = float(sec_w['MA30'].iloc[-1]) if pd.notna(sec_w['MA30'].iloc[-1]) else curr_c
    prev_ma30_4w = float(sec_w['MA30'].iloc[-5]) if len(sec_w) >= 5 and pd.notna(sec_w['MA30'].iloc[-5]) else curr_ma30
    ma30_slope = ((curr_ma30 - prev_ma30_4w) / prev_ma30_4w) * 100 if prev_ma30_4w > 0 else 0

    if curr_c > curr_ma30 and ma30_slope >= 0:
        sec_stage = "Stage 2: Advancing"
        sec_stage_id = "2"
    elif curr_c <= curr_ma30 and abs(ma30_slope) < 0.4:
        sec_stage = "Stage 1: Basing"
        sec_stage_id = "1"
    elif curr_c > curr_ma30 and ma30_slope < 0:
        sec_stage = "Stage 1C / Rebound"
        sec_stage_id = "1C"
    elif curr_c <= curr_ma30 and ma30_slope < -0.4:
        sec_stage = "Stage 4: Declining"
        sec_stage_id = "4"
    else:
        sec_stage = "Stage 3: Topping"
        sec_stage_id = "3"

    is_stock_stage2 = str(stock_stage).startswith("2")
    is_sec_stage2 = sec_stage_id.startswith("2")
    has_tailwind = bool(is_stock_stage2 and is_sec_stage2)

    tailwind_badge = "DOUBLE STAGE 2 TAILWIND" if has_tailwind else (
        "SECTOR ADVANCING" if is_sec_stage2 else "SECTOR HEADWIND (CAUTION)"
    )

    return {
        "sector_etf": sector_etf,
        "industry_name": industry_name,
        "sector_stage": sec_stage,
        "sector_stage_id": sec_stage_id,
        "sector_ma30_slope": round(ma30_slope, 2),
        "has_sector_tailwind": bool(has_tailwind),
        "tailwind_badge": tailwind_badge
    }

# ==============================================================================
# 2. TRIPLE-TIMEFRAME STAGE CONFLUENCE (MONTHLY + WEEKLY + DAILY)
# ==============================================================================
def evaluate_triple_timeframe_stage(df_daily, df_weekly, weekly_stage_id):
    """
    Evaluates Monthly, Weekly, and Daily technical alignment.
    Monthly: 10m / 30m MA secular trend.
    Weekly: Stan Weinstein 10w / 30w MA primary trend.
    Daily: Mark Minervini Trend Template (10-EMA, 21-EMA, 50-SMA, 200-SMA).
    """
    df_m = compute_monthly_bars(df_daily)
    monthly_stage = "Stage 2: Bullish Secular Markup"
    monthly_status = "BULLISH"
    if df_m is not None and len(df_m) >= 12:
        df_m['MA10'] = df_m['Close'].rolling(10).mean()
        df_m['MA30'] = df_m['Close'].rolling(30).mean()
        m_c = float(df_m['Close'].iloc[-1])
        m_ma10 = float(df_m['MA10'].iloc[-1]) if pd.notna(df_m['MA10'].iloc[-1]) else m_c
        m_ma30 = float(df_m['MA30'].iloc[-1]) if pd.notna(df_m['MA30'].iloc[-1]) else m_c
        if m_c > m_ma10 and m_ma10 >= m_ma30:
            monthly_stage = "Stage 2: Secular Bullish Markup"
            monthly_status = "BULLISH"
        elif m_c < m_ma10 and m_c < m_ma30:
            monthly_stage = "Stage 4: Secular Markdown"
            monthly_status = "BEARISH"
        else:
            monthly_stage = "Stage 1/3: Secular Consolidation"
            monthly_status = "NEUTRAL"

    # Daily: Minervini Trend Template
    daily_stage = "Stage 2: Bullish Tactical Trend"
    daily_status = "BULLISH"
    if df_daily is not None and len(df_daily) >= 150:
        d = df_daily.copy()
        d['EMA10'] = d['Close'].ewm(span=10, adjust=False).mean()
        d['EMA21'] = d['Close'].ewm(span=21, adjust=False).mean()
        d['SMA50'] = d['Close'].rolling(50).mean()
        d['SMA200'] = d['Close'].rolling(200).mean()
        curr_d = d.iloc[-1]
        c = float(curr_d['Close'])
        e21 = float(curr_d['EMA21'])
        s50 = float(curr_d['SMA50'])
        s200 = float(curr_d['SMA200']) if pd.notna(curr_d['SMA200']) else s50 * 0.95

        cond_bull = (c > e21) and (e21 > s50) and (s50 > s200)
        cond_bear = (c < s50) and (s50 < s200)
        if cond_bull:
            daily_stage = "Stage 2: Tactical Expansion"
            daily_status = "BULLISH"
        elif cond_bear:
            daily_stage = "Stage 4: Tactical Downtrend"
            daily_status = "BEARISH"
        else:
            daily_stage = "Consolidation / Pullback"
            daily_status = "NEUTRAL"

    is_weekly_stage2 = weekly_stage_id.startswith("2")
    is_monthly_stage2 = (monthly_status == "BULLISH")
    is_daily_stage2 = (daily_status == "BULLISH")

    is_triple_green = bool(is_weekly_stage2 and is_monthly_stage2 and is_daily_stage2)

    confluence_badge = "TRIPLE GREEN STAGE 2" if is_triple_green else ("DOUBLE GREEN" if (is_weekly_stage2 and is_daily_stage2) else "MIXED TIMEFRAMES")
    return {
        "is_triple_green": is_triple_green,
        "confluence_badge": confluence_badge,
        "alignment_badge": confluence_badge,
        "monthly_stage": monthly_stage,
        "weekly_stage": f"Stage {weekly_stage_id}",
        "daily_stage": daily_stage,
        "monthly": {"status": monthly_status, "label": monthly_stage},
        "weekly": {"status": "BULLISH" if is_weekly_stage2 else ("BEARISH" if weekly_stage_id.startswith("4") else "NEUTRAL"), "label": f"Stage {weekly_stage_id}"},
        "daily": {"status": daily_status, "label": daily_stage}
    }

# ==============================================================================
# 3. INSTITUTIONAL UNDERCUT & RALLY (U&R) / SHAKEOUT DETECTOR
# ==============================================================================
def detect_undercut_and_rally(df_daily):
    """
    Detects Stan Weinstein & Gil Morales Undercut & Rally (U&R) shakeouts inside bases.
    Price breaks below a prior swing low by 0.5% - 3.5%, traps bears, and closes back above it within 1-3 bars.
    """
    if len(df_daily) < 40:
        return {
            "has_ur_setup": False,
            "ur_prior_low": None,
            "prior_low": None,
            "ur_shakeout_low": None,
            "shakeout_low": None,
            "ur_pivot_price": None,
            "undercut_pivot": None,
            "ur_stop_price": None,
            "stop_price": None,
            "undercut_pct": 0.0,
            "gain_to_base_high": 0.0,
            "action_note": "None",
            "ur_description": "None"
        }

    recent = df_daily.iloc[-40:].copy().reset_index(drop=True)
    lows = recent['Low'].values
    highs = recent['High'].values
    closes = recent['Close'].values
    vols = recent['Volume'].values

    # Find prior swing low (trough) between bar 10 and 32
    prior_low_idx = None
    prior_low_val = 999999.0
    for i in range(5, len(recent) - 6):
        if lows[i] == min(lows[max(0, i-4) : min(len(recent), i+5)]):
            prior_low_idx = i
            prior_low_val = lows[i]

    if prior_low_idx is None:
        return {
            "has_ur_setup": False,
            "ur_prior_low": None,
            "prior_low": None,
            "ur_shakeout_low": None,
            "shakeout_low": None,
            "ur_pivot_price": None,
            "undercut_pivot": None,
            "ur_stop_price": None,
            "stop_price": None,
            "undercut_pct": 0.0,
            "gain_to_base_high": 0.0,
            "action_note": "None",
            "ur_description": "None"
        }

    # Look for subsequent undercut in last 6 bars
    has_ur = False
    shakeout_low = None
    reclaim_price = None

    for k in range(max(prior_low_idx + 3, len(recent) - 6), len(recent)):
        # Undercut condition: low dips below prior low by 0.5% to 4%
        if lows[k] < prior_low_val and (prior_low_val - lows[k]) / prior_low_val <= 0.045:
            # Reclaim: close is back above prior low
            if closes[k] >= prior_low_val * 0.998:
                has_ur = True
                shakeout_low = round(float(lows[k]), 2)
                reclaim_price = round(float(closes[k]), 2)
                break

    desc = f"Institutional Shakeout (Undercut ${round(prior_low_val, 2)} -> Reclaimed @ ${reclaim_price})" if has_ur else "No Active U&R Shakeout"

    undercut_pct = float(round(((prior_low_val - shakeout_low) / prior_low_val) * 100, 1)) if (has_ur and prior_low_val > 0 and shakeout_low) else 0.0
    base_high = float(highs.max())
    gain_to_base_high = float(round(((base_high - reclaim_price) / reclaim_price) * 100, 1)) if (has_ur and reclaim_price and reclaim_price > 0) else 0.0
    action_note = f"Enter near ${reclaim_price} | Hard Stop @ ${shakeout_low}" if has_ur else "None"

    return {
        "has_ur_setup": bool(has_ur),
        "ur_prior_low": round(float(prior_low_val), 2),
        "prior_low": round(float(prior_low_val), 2),
        "ur_shakeout_low": shakeout_low,
        "shakeout_low": shakeout_low,
        "ur_pivot_price": reclaim_price,
        "undercut_pivot": reclaim_price,
        "ur_stop_price": shakeout_low,
        "stop_price": shakeout_low,
        "undercut_pct": undercut_pct,
        "gain_to_base_high": max(0.0, gain_to_base_high),
        "action_note": action_note,
        "ur_description": desc
    }

# ==============================================================================
# 4. PERSISTENT REAL FUNDAMENTALS CACHE + 3-QUARTER ACCELERATION MATRIX
# ==============================================================================
def _load_fundamentals_disk():
    global _FUNDAMENTALS_MEM, _FUNDAMENTALS_LOADED
    with _FUND_LOCK:
        if _FUNDAMENTALS_LOADED:
            return
        _FUNDAMENTALS_LOADED = True
        if os.path.exists(FUNDAMENTALS_CACHE_FILE):
            try:
                with open(FUNDAMENTALS_CACHE_FILE, 'r') as f:
                    raw = json.load(f)
                    if isinstance(raw, dict):
                        _FUNDAMENTALS_MEM.update(raw)
            except Exception:
                pass


def _save_fundamentals_disk():
    with _FUND_LOCK:
        try:
            with open(FUNDAMENTALS_CACHE_FILE, 'w') as f:
                json.dump(_sanitize_json(_FUNDAMENTALS_MEM), f)
        except Exception:
            pass


def _extract_row_series(df, candidate_names):
    if df is None or df.empty:
        return None
    for name in candidate_names:
        if name in df.index:
            vals = pd.to_numeric(df.loc[name], errors='coerce').dropna().values
            if len(vals) > 0:
                return [float(v) for v in vals]
    return None


def _compute_yoy_list(vals):
    """Computes YoY % growths [Q0_yoy, Q1_yoy, Q2_yoy] when 5-7 quarters exist."""
    res = []
    if not vals or len(vals) < 5:
        return res
    for i in range(min(3, len(vals) - 4)):
        curr_v = vals[i]
        prior_v = vals[i + 4]
        if prior_v is not None and abs(prior_v) > 1e-6:
            res.append(((curr_v - prior_v) / abs(prior_v)) * 100.0)
    return res


def _extract_next_earnings_date(ticker_obj, info):
    today = datetime.date.today()
    dt_candidate = None
    try:
        cal = ticker_obj.calendar
        if isinstance(cal, dict):
            ed = cal.get("Earnings Date")
            if isinstance(ed, (list, tuple)) and ed:
                ed = ed[0]
            if isinstance(ed, datetime.datetime):
                dt_candidate = ed.date()
            elif isinstance(ed, datetime.date):
                dt_candidate = ed
            elif isinstance(ed, str):
                dt_candidate = datetime.date.fromisoformat(ed[:10])
    except Exception:
        pass
    if dt_candidate is None and isinstance(info, dict):
        ts = info.get("earningsTimestamp") or info.get("earningsTimestampStart")
        if ts:
            try:
                dt_candidate = datetime.datetime.fromtimestamp(int(ts), tz=datetime.timezone.utc).date()
            except Exception:
                pass
    if dt_candidate is None:
        return None, None
    days = (dt_candidate - today).days
    if days < -14 or days > 180:
        return dt_candidate.isoformat(), None
    return dt_candidate.isoformat(), int(days)


def _fetch_single_fundamental_sync(ticker):
    sym = ticker.upper().strip()
    record = {
        "ticker": sym,
        "ts": time.time(),
        "data_quality": "PARTIAL",
        "eps_yoy": [],
        "eps_qoq_0": None,
        "rev_yoy": [],
        "rev_qoq_0": None,
        "eps_cagr_3yr": None,
        "rev_cagr_3yr": None,
        "roe": None,
        "operating_margin": None,
        "profit_margin": None,
        "inst_own": None,
        "top_institutions": [],
        "next_earnings_date": None,
        "days_to_earnings": None,
        "sector": None,
        "industry": None,
    }
    try:
        t = yf.Ticker(sym)
        info = {}
        try:
            info = t.info or {}
        except Exception:
            info = {}

        if isinstance(info, dict):
            roe = info.get("returnOnEquity")
            op_m = info.get("operatingMargins")
            pr_m = info.get("profitMargins")
            inst_o = info.get("heldPercentInstitutions")
            eq_g = info.get("earningsQuarterlyGrowth")
            rv_g = info.get("revenueGrowth")

            record["roe"] = float(roe) if roe is not None else None
            record["operating_margin"] = float(op_m) if op_m is not None else None
            record["profit_margin"] = float(pr_m) if pr_m is not None else None
            record["inst_own"] = float(inst_o) if inst_o is not None else None
            record["sector"] = info.get("sector")
            record["industry"] = info.get("industry")

            if eq_g is not None and not record["eps_yoy"]:
                record["info_eps_yoy"] = float(eq_g) * 100.0
            if rv_g is not None and not record["rev_yoy"]:
                record["info_rev_yoy"] = float(rv_g) * 100.0

        try:
            q_inc = t.quarterly_income_stmt
        except Exception:
            q_inc = None

        eps_vals = _extract_row_series(q_inc, ['Diluted EPS', 'Basic EPS', 'Normalized EPS'])
        if not eps_vals or len(eps_vals) < 2:
            eps_vals = _extract_row_series(q_inc, ['Net Income Common Stockholders', 'Net Income'])
        rev_vals = _extract_row_series(q_inc, ['Total Revenue', 'Operating Revenue'])

        eps_yoy = _compute_yoy_list(eps_vals)
        rev_yoy = _compute_yoy_list(rev_vals)

        if not eps_yoy and record.get("info_eps_yoy") is not None:
            eps_yoy = [record["info_eps_yoy"]]
        if not rev_yoy and record.get("info_rev_yoy") is not None:
            rev_yoy = [record["info_rev_yoy"]]

        record["eps_yoy"] = [round(float(x), 1) for x in eps_yoy]
        record["rev_yoy"] = [round(float(x), 1) for x in rev_yoy]

        if eps_vals and len(eps_vals) >= 2 and abs(eps_vals[1]) > 1e-6:
            record["eps_qoq_0"] = round(((eps_vals[0] - eps_vals[1]) / abs(eps_vals[1])) * 100.0, 1)
        if rev_vals and len(rev_vals) >= 2 and abs(rev_vals[1]) > 1e-6:
            record["rev_qoq_0"] = round(((rev_vals[0] - rev_vals[1]) / abs(rev_vals[1])) * 100.0, 1)

        try:
            a_inc = t.income_stmt
        except Exception:
            a_inc = None

        a_eps = _extract_row_series(a_inc, ['Diluted EPS', 'Basic EPS', 'Normalized EPS'])
        if not a_eps or len(a_eps) < 3:
            a_eps = _extract_row_series(a_inc, ['Net Income Common Stockholders', 'Net Income'])
        a_rev = _extract_row_series(a_inc, ['Total Revenue', 'Operating Revenue'])

        if a_eps and len(a_eps) >= 3:
            newest, oldest = a_eps[0], a_eps[-1]
            yrs = max(1, len(a_eps) - 1)
            if newest > 0 and oldest > 0:
                record["eps_cagr_3yr"] = round(((newest / oldest) ** (1.0 / yrs) - 1.0) * 100.0, 1)
            elif abs(oldest) > 1e-6:
                record["eps_cagr_3yr"] = round((((newest - oldest) / abs(oldest)) / yrs) * 100.0, 1)
        if a_rev and len(a_rev) >= 3:
            newest, oldest = a_rev[0], a_rev[-1]
            yrs = max(1, len(a_rev) - 1)
            if newest > 0 and oldest > 0:
                record["rev_cagr_3yr"] = round(((newest / oldest) ** (1.0 / yrs) - 1.0) * 100.0, 1)

        ed_str, ed_days = _extract_next_earnings_date(t, info)
        record["next_earnings_date"] = ed_str
        record["days_to_earnings"] = ed_days

        try:
            ih = t.institutional_holders
            if ih is not None and not ih.empty and 'Holder' in ih.columns:
                record["top_institutions"] = [str(x).strip() for x in ih['Holder'].dropna().head(3).tolist()]
        except Exception:
            pass

        if record["eps_yoy"] or record["rev_yoy"] or record["roe"] is not None:
            record["data_quality"] = "VERIFIED"
    except Exception:
        pass
    return _sanitize_json(record)


def get_cached_fundamentals(ticker, allow_fetch=True):
    _load_fundamentals_disk()
    sym = ticker.upper().strip()
    now = time.time()
    with _FUND_LOCK:
        cached = _FUNDAMENTALS_MEM.get(sym)
        if cached and (now - float(cached.get("ts", 0))) < FUNDAMENTALS_TTL_SECONDS:
            return cached
    if not allow_fetch:
        return cached or {}
    fresh = _fetch_single_fundamental_sync(sym)
    with _FUND_LOCK:
        _FUNDAMENTALS_MEM[sym] = fresh
    return fresh


def warm_fundamentals_cache(tickers, max_workers=12):
    _load_fundamentals_disk()
    now = time.time()
    missing = []
    with _FUND_LOCK:
        for t in tickers:
            sym = str(t).upper().strip()
            c = _FUNDAMENTALS_MEM.get(sym)
            if not c or (now - float(c.get("ts", 0))) >= FUNDAMENTALS_TTL_SECONDS:
                missing.append(sym)
    if not missing:
        return
    print(f"[Stage+CANSLIM] Fetching real fundamentals & earnings dates for {len(missing)} uncached tickers...")
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futs = {pool.submit(_fetch_single_fundamental_sync, sym): sym for sym in missing}
        for fut in futs:
            sym = futs[fut]
            try:
                rec = fut.result(timeout=18)
                with _FUND_LOCK:
                    _FUNDAMENTALS_MEM[sym] = rec
            except Exception:
                pass
    _save_fundamentals_disk()


def calculate_3qtr_acceleration(ticker, fund_data=None):
    """
    Calculates REAL second-derivative acceleration in EPS and Revenue growth + Earnings Risk Guard.
    Zero hardcoded fake fallbacks: returns 'N/A' when fundamental filings are unavailable.
    """
    f = fund_data if fund_data is not None else get_cached_fundamentals(ticker, allow_fetch=True)
    eps_yoy = f.get("eps_yoy") or []
    rev_yoy = f.get("rev_yoy") or []

    g_e0 = eps_yoy[0] if len(eps_yoy) >= 1 else None
    g_e1 = eps_yoy[1] if len(eps_yoy) >= 2 else None
    g_e2 = eps_yoy[2] if len(eps_yoy) >= 3 else None

    g_s0 = rev_yoy[0] if len(rev_yoy) >= 1 else None
    g_s1 = rev_yoy[1] if len(rev_yoy) >= 2 else None

    delta_eps = (g_e0 - g_e1) if (g_e0 is not None and g_e1 is not None) else None
    delta_sales = (g_s0 - g_s1) if (g_s0 is not None and g_s1 is not None) else None

    # Fallback sequential QoQ delta when yfinance only exposes 1 YoY window (5 quarters -> 1 YoY diff)
    if delta_eps is None and f.get("eps_qoq_0") is not None and g_e0 is not None:
        delta_eps = f.get("eps_qoq_0")
    if delta_sales is None and f.get("rev_qoq_0") is not None and g_s0 is not None:
        delta_sales = f.get("rev_qoq_0")

    eps_accel_bool = bool((delta_eps is not None and delta_eps > 0) and (g_e0 is not None and g_e0 >= 20.0))
    sales_accel_bool = bool((delta_sales is not None and delta_sales > 0) and (g_s0 is not None and g_s0 >= 12.0))
    high_dual_growth = bool(
        (g_e0 is not None and g_e0 >= 25.0)
        and (g_s0 is not None and g_s0 >= 18.0)
        and ((delta_eps is not None and delta_eps > 0) or (f.get("rev_qoq_0") is not None and f.get("rev_qoq_0") > 5.0))
    )
    is_dual = bool(high_dual_growth or (eps_accel_bool and sales_accel_bool))

    if is_dual:
        accel_score = 95
        status_badge = "DUAL EPS & SALES ACCELERATION ⚡"
    elif eps_accel_bool:
        accel_score = 84
        status_badge = "EPS ACCELERATING ⚡"
    elif g_e0 is not None and g_e0 >= 25.0:
        accel_score = 78
        status_badge = "STRONG EPS GROWTH (+25% YoY)"
    elif g_e0 is not None and g_e0 > 0:
        accel_score = 68
        status_badge = "POSITIVE GROWTH"
    elif g_e0 is not None:
        accel_score = 40
        status_badge = "EARNINGS DECELERATION"
    else:
        accel_score = 55
        status_badge = "FUNDAMENTALS N/A"

    days_to_earn = f.get("days_to_earnings")
    earn_risk = bool(days_to_earn is not None and 0 <= days_to_earn <= 7)

    return {
        "is_dual_accelerating": is_dual,
        "eps_acceleration": f"{delta_eps:+.1f}%" if delta_eps is not None else "N/A",
        "sales_acceleration": f"{delta_sales:+.1f}%" if delta_sales is not None else "N/A",
        "q0_eps_growth": f"{g_e0:+.1f}%" if g_e0 is not None else "N/A",
        "q1_eps_growth": f"{g_e1:+.1f}%" if g_e1 is not None else "N/A",
        "q2_eps_growth": f"{g_e2:+.1f}%" if g_e2 is not None else "N/A",
        "q0_sales_growth": f"{g_s0:+.1f}%" if g_s0 is not None else "N/A",
        "q1_sales_growth": f"{g_s1:+.1f}%" if g_s1 is not None else "N/A",
        "q0_eps_val": g_e0,
        "q0_sales_val": g_s0,
        "acceleration_score": int(accel_score),
        "status_badge": status_badge,
        "data_quality": f.get("data_quality", "PARTIAL"),
        "next_earnings_date": f.get("next_earnings_date"),
        "days_to_earnings": days_to_earn,
        "earnings_risk_flag": earn_risk
    }

# ==============================================================================
# 5. POWER EARNINGS GAP (PEG) & EPISODIC PIVOT ENGINE
# ==============================================================================
def detect_power_earnings_gap(df_daily):
    """
    Detects Power Earnings Gaps (PEG) / Episodic Pivots in the last 60 days:
    Gap Up >= +6.5% on Volume >= 2.2x 50-day average, holding upper half of spread.
    """
    if len(df_daily) < 60:
        return {"has_recent_peg": False, "peg_date": None, "peg_gap_pct": 0, "peg_support_floor": None, "description": "No PEG"}

    df = df_daily.copy()
    avg_vol50 = df['Volume'].rolling(50).mean()

    recent_slice = df.iloc[-60:].copy()
    found_peg = False
    peg_info = {}

    for i in range(1, len(recent_slice)):
        row = recent_slice.iloc[i]
        prev_row = recent_slice.iloc[i-1]
        v_avg = avg_vol50.iloc[recent_slice.index[i]] if pd.notna(avg_vol50.iloc[recent_slice.index[i]]) else 1.0

        gap_pct = ((row['Open'] - prev_row['Close']) / prev_row['Close']) * 100
        vol_multiple = row['Volume'] / v_avg if v_avg > 0 else 1.0
        candle_spread = row['High'] - row['Low']
        closed_strong = (row['Close'] - row['Low']) >= candle_spread * 0.40 if candle_spread > 0 else True

        if gap_pct >= 6.5 and vol_multiple >= 2.2 and closed_strong:
            found_peg = True
            peg_info = {
                "has_recent_peg": True,
                "peg_date": row['Date'].strftime('%Y-%m-%d'),
                "peg_gap_pct": round(gap_pct, 1),
                "peg_volume_multiple": round(vol_multiple, 1),
                "peg_support_floor": round(float(row['Low']), 2),
                "description": f"Power Earnings Gap (+{gap_pct:.1f}% on {vol_multiple:.1f}x vol on {row['Date'].strftime('%b %d')})"
            }

    if not found_peg:
        return {"has_recent_peg": False, "peg_date": None, "peg_gap_pct": 0, "peg_support_floor": None, "description": "No Recent PEG"}
    return peg_info

# ==============================================================================
# 6. VOLUME SPREAD ANALYSIS (VSA) & IBD-STYLE A/D RATING
# ==============================================================================
def calculate_vsa_and_ad_rating(df_daily):
    """
    Volume Spread Analysis (VSA):
      - Squat/Churning detection: High volume with narrow price progress near range highs.
      - Absorption: Closes near top of bar on light volume.
      - IBD-style Accumulation/Distribution (A/D) Letter Grade (A+, A, B, C, D, E).
    """
    if len(df_daily) < 30:
        return {"ad_rating": "B", "ad_score": 65, "vsa_signal": "Normal Flow", "is_squat_warning": False}

    recent = df_daily.iloc[-25:].copy()
    avg_vol = float(df_daily['Volume'].iloc[-50:].mean()) if len(df_daily) >= 50 else float(recent['Volume'].mean())

    accum_points = 0
    squat_detected = False

    for _, r in recent.iterrows():
        spread = r['High'] - r['Low']
        cl_pos = (r['Close'] - r['Low']) / spread if spread > 0 else 0.5
        vol_ratio = r['Volume'] / avg_vol if avg_vol > 0 else 1.0

        if r['Close'] >= r['Open']:
            if cl_pos >= 0.65 and vol_ratio >= 1.2:
                accum_points += 2  # Strong institutional accumulation day
            elif cl_pos >= 0.50:
                accum_points += 1
            # Squat / Churning: Volume > 1.3x but spread < 0.8% and closes off highs
            if vol_ratio >= 1.3 and (spread / r['Close']) < 0.008 and cl_pos < 0.55:
                squat_detected = True
        else:
            if cl_pos <= 0.35 and vol_ratio >= 1.2:
                accum_points -= 2  # Strong distribution day
            elif cl_pos <= 0.50:
                accum_points -= 1

    if accum_points >= 8:
        ad_grade = "A+"
        ad_label = "Heavy Institutional Accumulation"
    elif accum_points >= 4:
        ad_grade = "A"
        ad_label = "Moderate Accumulation"
    elif accum_points >= 0:
        ad_grade = "B"
        ad_label = "Neutral Flow"
    elif accum_points >= -4:
        ad_grade = "C"
        ad_label = "Mild Distribution"
    elif accum_points >= -8:
        ad_grade = "D"
        ad_label = "Active Institutional Distribution"
    else:
        ad_grade = "E"
        ad_label = "Severe Distribution"

    vsa_sig = "⚠️ High-Volume Squat / Churning" if squat_detected else (
        "Institutional Volume Support" if accum_points >= 4 else "Order Flow Balanced"
    )

    return {
        "ad_rating": ad_grade,
        "ad_label": ad_label,
        "accum_score": int(accum_points),
        "is_squat_warning": bool(squat_detected),
        "vsa_signal": vsa_sig
    }

# ==============================================================================
# 7. AI TRADE COUNCIL CONVICTION SYNTHESIZER + CONFLUENCE & GUARDS
# ==============================================================================
def compute_trade_council_conviction(stage_score, canslim_score, sector_info, triple_tf, vcp_info, ad_info, climax_info, confluence=None):
    """
    Synthesizes all institutional accuracy pillars into Master Conviction Score (0-100) + Tier/Color.
    """
    sector_pts = 95 if sector_info.get("has_sector_tailwind") else 60
    tf_pts = 100 if triple_tf.get("is_triple_green") else (75 if triple_tf.get("daily", {}).get("status") == "BULLISH" else 45)
    vcp_pts = vcp_info.get("vcp_quality_score", 60)
    ad_pts = 95 if ad_info.get("ad_rating") in ["A+", "A"] else (75 if ad_info.get("ad_rating") == "B" else 40)

    conviction = (
        0.25 * stage_score +
        0.25 * canslim_score +
        0.15 * sector_pts +
        0.15 * tf_pts +
        0.10 * vcp_pts +
        0.10 * ad_pts
    )

    if isinstance(confluence, dict) and confluence.get("aligned_engines", 0) >= 3:
        conviction = min(99.0, conviction + 3.5)

    if climax_info.get("is_climax_risk"):
        conviction = min(65.0, conviction - 20)

    conviction = round(float(conviction), 1)

    if conviction >= 90:
        tier = "CONVICTION A+"
        tier_color = "#10b981"
        grade = "CONVICTION A+ (HIGH PROBABILITY)"
    elif conviction >= 80:
        tier = "CONVICTION A"
        tier_color = "#38bdf8"
        grade = "CONVICTION A (STRONG SETUP)"
    elif conviction >= 70:
        tier = "CONVICTION B"
        tier_color = "#f59e0b"
        grade = "CONVICTION B (MODERATE)"
    else:
        tier = "CONVICTION C"
        tier_color = "#ef4444"
        grade = "CONVICTION C / AVOID"

    return {
        "master_conviction_score": conviction,
        "conviction_grade": grade,
        "tier": tier,
        "tier_color": tier_color,
        "pillar_breakdown": {
            "stage_contribution": round(0.25 * stage_score, 1),
            "canslim_contribution": round(0.25 * canslim_score, 1),
            "sector_contribution": round(0.15 * sector_pts, 1),
            "timeframe_contribution": round(0.15 * tf_pts, 1),
            "vcp_contribution": round(0.10 * vcp_pts, 1),
            "ad_flow_contribution": round(0.10 * ad_pts, 1)
        }
    }

# ==============================================================================
# VCP, POCKET PIVOT, CLIMAX, AND STAGE CLASSIFIERS
# ==============================================================================
def detect_vcp_contractions(df_daily):
    if len(df_daily) < 60:
        return {
            "is_vcp": False,
            "is_forming": False,
            "has_ascending_floor": False,
            "contractions_count": 0,
            "contraction_depths": [],
            "waves_detail": [],
            "t1_envelope": None,
            "vdu_ratio": 1.0,
            "vdu_confirmed": False,
            "vcp_quality_score": 50,
            "total_dampening_pct": 0.0,
            "lower_low_breaches": [],
            "audit": {
                "trend_template_pass": False,
                "nested_inside_t1": False,
                "nested_inside_prev": False,
                "ascending_floors": False,
                "volatility_dampened": False,
                "atr_compressed": False,
                "duration_pass": False,
                "final_tightness_pass": False,
                "vdu_confirmed": False,
                "breaches": ["Insufficient history for VCP analysis"]
            },
            "description": "Insufficient history for VCP analysis"
        }

    # Calculate 14-day ATR and 50-day average volume
    high = df_daily['High']
    low = df_daily['Low']
    close = df_daily['Close']
    tr1 = high - low
    tr2 = (high - close.shift(1)).abs()
    tr3 = (low - close.shift(1)).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    df = df_daily.copy()
    df['ATR14'] = tr.rolling(14).mean()
    df['Vol50'] = df['Volume'].rolling(50).mean()

    # 1. Minervini Stage 2 / Trend Template Check:
    # Price must be above SMA150, SMA150 >= SMA200, within 30% of 52w high, >= 25% off 52w low
    sma50 = float(df['Close'].rolling(50).mean().iloc[-1])
    sma150 = float(df['Close'].rolling(150).mean().iloc[-1]) if len(df) >= 150 else sma50 * 0.95
    sma200 = float(df['Close'].rolling(200).mean().iloc[-1]) if len(df) >= 200 else sma150 * 0.95
    curr_price = float(df['Close'].iloc[-1])
    high_52w = float(df['High'].iloc[-250:].max()) if len(df) >= 250 else float(df['High'].max())
    low_52w = float(df['Low'].iloc[-250:].min()) if len(df) >= 250 else float(df['Low'].min())

    trend_template_pass = bool(
        curr_price >= sma150 and
        sma150 >= sma200 * 0.98 and
        curr_price >= high_52w * 0.70 and
        curr_price >= low_52w * 1.25
    )

    # 2. Base Anchor P1 Detection:
    # Scan recent 25 to 100 bars for the dominant ceiling peak from which the base initiated
    lookback = min(len(df), 90)
    recent = df.iloc[-lookback:].copy().reset_index(drop=True)
    highs = recent['High'].values
    lows = recent['Low'].values
    dates = [pd.to_datetime(d).strftime('%Y-%m-%d') for d in recent['Date']]
    atrs = recent['ATR14'].values
    vols = recent['Volume'].values

    best_p1_idx = None
    max_h = 0.0
    for i in range(0, len(recent) - 10):
        h = float(highs[i])
        sub_min = float(np.min(lows[i:min(len(recent), i + 25)]))
        pullback = (h - sub_min) / h if h > 0 else 0
        if pullback >= 0.07:  # minimum 7% correction to constitute a base high
            if h > max_h:
                max_h = h
                best_p1_idx = i

    if best_p1_idx is None:
        best_p1_idx = int(np.argmax(highs[:-5]))

    p1_idx = best_p1_idx
    p1_price = round(float(highs[p1_idx]), 2)
    p1_date = dates[p1_idx]

    # 3. Extract alternating swings from P1 forward
    sub_highs = highs[p1_idx:]
    sub_lows = lows[p1_idx:]
    sub_dates = dates[p1_idx:]
    sub_atrs = atrs[p1_idx:]
    sub_vols = vols[p1_idx:]

    min_rev = 4.5  # 4.5% reversal threshold filters micro-noise while preserving genuine contractions
    swings = [('PEAK', 0, p1_price, p1_date)]
    trend = 'DOWN'
    cur_l, cur_l_idx = float(sub_lows[0]), 0
    cur_h, cur_h_idx = float(sub_highs[0]), 0

    for i in range(1, len(sub_highs)):
        h = float(sub_highs[i])
        l = float(sub_lows[i])
        if trend == 'DOWN':
            if l < cur_l:
                cur_l = l
                cur_l_idx = i
            elif h >= cur_l * (1 + min_rev / 100):
                swings.append(('TROUGH', cur_l_idx, cur_l, sub_dates[cur_l_idx]))
                trend = 'UP'
                cur_h = h
                cur_h_idx = i
        elif trend == 'UP':
            if h > cur_h:
                cur_h = h
                cur_h_idx = i
            elif l <= cur_h * (1 - min_rev / 100):
                swings.append(('PEAK', cur_h_idx, cur_h, sub_dates[cur_h_idx]))
                trend = 'DOWN'
                cur_l = l
                cur_l_idx = i

    if trend == 'DOWN' and (len(swings) == 0 or cur_l_idx != swings[-1][1]):
        swings.append(('TROUGH', cur_l_idx, cur_l, sub_dates[cur_l_idx]))
    elif trend == 'UP' and (len(swings) == 0 or cur_h_idx != swings[-1][1]):
        swings.append(('PEAK', cur_h_idx, cur_h, sub_dates[cur_h_idx]))

    # Pair alternating Peak -> Trough into Contractions
    waves = []
    for k in range(len(swings) - 1):
        s1 = swings[k]
        s2 = swings[k+1]
        if s1[0] == 'PEAK' and s2[0] == 'TROUGH':
            peak_p = float(s1[2])
            trough_p = float(s2[2])
            depth = round(((peak_p - trough_p) / peak_p) * 100, 1)
            p_sub_idx = s1[1]
            t_sub_idx = s2[1]
            p_glob_idx = p1_idx + p_sub_idx
            t_glob_idx = p1_idx + t_sub_idx

            wave_vols = sub_vols[p_sub_idx:t_sub_idx+1] if t_sub_idx >= p_sub_idx else [sub_vols[t_sub_idx]]
            wave_atrs = sub_atrs[p_sub_idx:t_sub_idx+1] if t_sub_idx >= p_sub_idx else [sub_atrs[t_sub_idx]]
            avg_vol = int(np.mean(wave_vols)) if len(wave_vols) > 0 else 0
            avg_atr = float(np.mean(wave_atrs)) if len(wave_atrs) > 0 else 0.0

            waves.append({
                "wave": f"T{len(waves) + 1}",
                "depth_pct": float(depth),
                "peak_price": round(peak_p, 2),
                "trough_price": round(trough_p, 2),
                "peak_date": s1[3],
                "trough_date": s2[3],
                "peak_idx": int(p_glob_idx),
                "t_idx": int(t_glob_idx),
                "avg_vol": int(avg_vol),
                "avg_atr": round(avg_atr, 2),
                "days": max(1, t_sub_idx - p_sub_idx)
            })

    # Limit to first 4 contractions anchored from base T1 (preserving outer T1 envelope)
    if len(waves) > 4:
        waves = waves[:4]

    if len(waves) == 0:
        return {
            "is_vcp": False,
            "is_forming": False,
            "has_ascending_floor": False,
            "contractions_count": 0,
            "contraction_depths": [],
            "waves_detail": [],
            "t1_envelope": None,
            "vdu_ratio": 1.0,
            "vdu_confirmed": False,
            "vcp_quality_score": 30,
            "total_dampening_pct": 0.0,
            "lower_low_breaches": [],
            "audit": {
                "trend_template_pass": trend_template_pass,
                "nested_inside_t1": False,
                "nested_inside_prev": False,
                "ascending_floors": False,
                "volatility_dampened": False,
                "atr_compressed": False,
                "duration_pass": False,
                "final_tightness_pass": False,
                "vdu_confirmed": False,
                "breaches": ["No distinct base contractions identified"]
            },
            "description": "No defined base contractions found"
        }

    # 4. Master T1 Envelope (Ceiling and Floor Boundaries)
    t1_wave = waves[0]
    t1_floor = float(t1_wave["trough_price"])
    t1_ceiling = float(t1_wave["peak_price"])
    t1_depth = float(t1_wave["depth_pct"])

    # 5. Audit Each Wave against Strict Nested Swing High/Low Invariants
    breaches = []
    is_nested_all = True
    nested_inside_prev = True
    ascending_floors = True
    volatility_dampened = True
    duration_pass = True

    if waves[0]["days"] < 3:
        duration_pass = False
        waves[0]["breach_reason"] = f"T1 too short ({waves[0]['days']}d < 3d)"
        breaches.append(waves[0]["breach_reason"])
    else:
        waves[0]["breach_reason"] = ""

    if len(waves) >= 2:
        base_span_days = int(waves[-1]["t_idx"]) - int(waves[0]["peak_idx"])
        if base_span_days < 10:
            duration_pass = False
            breaches.append(f"Base span too short ({base_span_days}d < 10d)")

    for idx, w in enumerate(waves):
        if idx == 0:
            w["dampening_ratio"] = 1.0
            w["is_nested"] = True
            w["is_inside_prev_high"] = True
            w["is_inside_prev_low"] = True
            w["is_higher_low"] = True
            w["is_lower_low"] = False
        else:
            prev_w = waves[idx - 1]
            prev_depth = float(prev_w["depth_pct"])
            prev_trough = float(prev_w["trough_price"])
            prev_peak = float(prev_w["peak_price"])
            curr_depth = float(w["depth_pct"])
            curr_trough = float(w["trough_price"])
            curr_peak = float(w["peak_price"])
            curr_amp = curr_peak - curr_trough
            prev_amp = prev_peak - prev_trough
            wave_breaches = []

            if int(w.get("days", 1)) < 2:
                duration_pass = False
                wave_breaches.append(f"Wave Too Short ({w.get('days', 1)}d < 2d)")
                breaches.append(f"{w['wave']} too short ({w.get('days', 1)}d < 2d)")

            # Halving Dampening Ratio
            ratio = round(curr_depth / prev_depth, 2) if prev_depth > 0 else 1.0
            w["dampening_ratio"] = ratio

            # Strict Volatility Contraction: must shrink by >=10% AND strictly smaller dollar amplitude
            if curr_depth > prev_depth * 0.90 or curr_amp >= prev_amp:
                volatility_dampened = False
                breaches.append(f"{w['wave']} non-contracting ({curr_depth}% vs {prev_depth}%, amp ${curr_amp:.2f} vs ${prev_amp:.2f})")

            # Strict Preceding & T1 High Containment (zero overshoot above prior peak / P1 ceiling)
            high_ok = (curr_peak <= prev_peak) and (curr_peak <= t1_ceiling)
            if not high_ok:
                is_nested_all = False
                nested_inside_prev = False
                wave_breaches.append("High Exceeded Prior Wave")
                if curr_peak > prev_peak:
                    breaches.append(f"{w['wave']} exceeded {prev_w['wave']} high (${curr_peak:.2f} > ${prev_peak:.2f})")
                else:
                    breaches.append(f"{w['wave']} broke P1 ceiling (${curr_peak:.2f} > P1 Ceiling ${t1_ceiling:.2f})")

            # Strict Preceding & T1 Low Containment (no lower-low undercuts)
            low_ok = (curr_trough >= prev_trough) and (curr_trough >= t1_floor)
            if not low_ok:
                is_nested_all = False
                nested_inside_prev = False
                ascending_floors = False
                w["is_higher_low"] = False
                w["is_lower_low"] = True
                wave_breaches.append("Floor / Lower-Low Breach")
                if curr_trough < t1_floor:
                    breaches.append(f"{w['wave']} floor breach (${curr_trough:.2f} < T1 Floor ${t1_floor:.2f})")
                else:
                    breaches.append(f"{w['wave']} undercut {prev_w['wave']} low (${curr_trough:.2f} < ${prev_trough:.2f})")
            else:
                w["is_higher_low"] = True
                w["is_lower_low"] = False

            # Intra-Wave Containment: all bars from prev_w trough to curr_w trough stay inside [prev_trough, prev_peak]
            seg_lo = min(int(prev_w["t_idx"]), int(w["t_idx"]))
            seg_hi = max(int(prev_w["t_idx"]), int(w["t_idx"]))
            mid_highs = highs[seg_lo : seg_hi + 1]
            mid_lows = lows[seg_lo : seg_hi + 1]
            intra_ok = True
            if len(mid_highs) > 0 and (round(float(np.max(mid_highs)), 2) > prev_peak or round(float(np.min(mid_lows)), 2) < prev_trough):
                intra_ok = False
                is_nested_all = False
                nested_inside_prev = False
                wave_breaches.append("Intra-Wave Envelope Breach")
                breaches.append(f"{w['wave']} intra-wave escape outside {prev_w['wave']} envelope")

            w["is_inside_prev_high"] = bool(high_ok)
            w["is_inside_prev_low"] = bool(low_ok)
            w["is_nested"] = bool(high_ok and low_ok and intra_ok)
            w["breach_reason"] = "; ".join(wave_breaches)

    # Right-Edge Containment Check after final contraction trough
    final_t_idx = int(waves[-1]["t_idx"])
    final_floor = float(waves[-1]["trough_price"])
    post_overextended = False
    if final_t_idx < len(lows):
        post_min_low = float(np.min(lows[final_t_idx:]))
        if post_min_low < final_floor * 0.998:
            is_nested_all = False
            nested_inside_prev = False
            ascending_floors = False
            breaches.append(f"Right-edge breakdown (${post_min_low:.2f} < final floor ${final_floor:.2f})")
        post_max_high = float(np.max(highs[final_t_idx:]))
        if post_max_high > t1_ceiling * 1.03:
            post_overextended = True
            breaches.append(f"Already extended above P1 ceiling (${post_max_high:.2f} > ${t1_ceiling:.2f})")

    # 6. ATR Compression & Volume Dry-Up (VDU)
    t1_atr = waves[0]["avg_atr"]
    final_atr = waves[-1]["avg_atr"]
    atr_compressed = bool(final_atr <= t1_atr * 1.05)

    avg_vol_50 = float(df['Vol50'].iloc[-1]) if not np.isnan(df['Vol50'].iloc[-1]) else float(df['Volume'].mean())
    recent_3d_vol = float(df['Volume'].iloc[-3:].mean())
    vdu_ratio = round(recent_3d_vol / avg_vol_50, 2) if avg_vol_50 > 0 else 1.0
    vdu_confirmed = bool(vdu_ratio <= 0.70)

    # 7. Terminal Tightness (Final Contraction <= 8.5%) & Active Coil Range Check
    final_wave = waves[-1]
    final_depth = float(final_wave["depth_pct"])
    final_tightness_pass = bool(final_depth <= 8.5)
    not_overextended = bool((curr_price <= t1_ceiling * 1.03) and (not post_overextended))

    # 8. Overall Dampening %
    total_dampening_pct = round((1.0 - (final_depth / t1_depth)) * 100, 1) if t1_depth > 0 else 0.0

    # 9. Strict Minervini Nested VCP Verdict
    is_vcp = bool(
        len(waves) >= 2 and
        is_nested_all and
        nested_inside_prev and
        ascending_floors and
        volatility_dampened and
        atr_compressed and
        duration_pass and
        final_tightness_pass and
        trend_template_pass and
        not_overextended
    )
    is_forming = bool(
        len(waves) >= 1 and
        is_nested_all and
        nested_inside_prev and
        ascending_floors and
        volatility_dampened and
        duration_pass and
        not final_tightness_pass and
        trend_template_pass and
        not_overextended
    )

    # Scoring: 100 pts max
    score = 40
    if is_nested_all: score += 15
    if ascending_floors: score += 15
    if volatility_dampened: score += 10
    if atr_compressed: score += 5
    if final_tightness_pass: score += 10
    if vdu_confirmed: score += 5
    score = min(100, score)

    depths_str = " -> ".join([f"{w['depth_pct']}%" for w in waves])
    if not trend_template_pass:
        desc = f"Failed Stage 2 Trend Template - Disqualified from VCP"
    elif len(breaches) > 0:
        desc = f"VCP Disqualified: {', '.join(breaches[:2])}"
    elif not atr_compressed:
        desc = f"ATR Expanded (${final_atr:.2f} vs T1 ${t1_atr:.2f}) - Disqualified from Tight VCP"
    elif is_vcp:
        desc = f"Certified Minervini {len(waves)}T VCP ({depths_str}, {total_dampening_pct}% dampened) with {int(vdu_ratio*100)}% VDU"
    elif is_forming:
        desc = f"Forming Base ({len(waves)}T: {depths_str}) - Waiting for Tight Terminal Wave (current {final_depth}% > 8%)"
    else:
        desc = f"{len(waves)}T Consolidation ({depths_str})"

    return {
        "is_vcp": bool(is_vcp),
        "is_forming": bool(is_forming),
        "has_ascending_floor": bool(ascending_floors),
        "lower_low_breaches": breaches,
        "t1_envelope": {
            "ceiling": t1_ceiling,
            "floor": t1_floor,
            "depth_pct": t1_depth,
            "peak_date": t1_wave["peak_date"],
            "trough_date": t1_wave["trough_date"]
        },
        "contractions_count": int(len(waves)),
        "contraction_depths": [w["depth_pct"] for w in waves],
        "waves_detail": waves,
        "vdu_ratio": float(vdu_ratio),
        "vdu_confirmed": bool(vdu_confirmed),
        "vcp_quality_score": int(score),
        "total_dampening_pct": float(total_dampening_pct),
        "audit": {
            "trend_template_pass": bool(trend_template_pass),
            "nested_inside_t1": bool(is_nested_all),
            "nested_inside_prev": bool(nested_inside_prev),
            "ascending_floors": bool(ascending_floors),
            "volatility_dampened": bool(volatility_dampened),
            "atr_compressed": bool(atr_compressed),
            "duration_pass": bool(duration_pass),
            "final_tightness_pass": bool(final_tightness_pass),
            "vdu_confirmed": bool(vdu_confirmed),
            "dampening_pct": float(total_dampening_pct),
            "breaches": breaches
        },
        "description": desc
    }

def detect_pocket_pivots_and_distribution(df_daily):
    if len(df_daily) < 30:
        return {
            "has_recent_pocket_pivot": False,
            "pocket_pivot_count_20d": 0,
            "distribution_days_25d": 0,
            "pocket_pivot_dates": [],
            "distribution_status": "Healthy / Low Churn"
        }

    df = df_daily.copy()
    df['EMA10'] = df['Close'].ewm(span=10, adjust=False).mean()
    df['SMA50'] = df['Close'].rolling(50).mean()

    pocket_pivots = []
    start_idx = max(11, len(df) - 20)
    for i in range(start_idx, len(df)):
        row = df.iloc[i]
        is_up_day = row['Close'] > row['Open'] and row['Close'] >= df.iloc[i-1]['Close']
        if not is_up_day:
            continue
        lookback_10 = df.iloc[i-10:i]
        down_days = lookback_10[lookback_10['Close'] < lookback_10['Open']]
        max_down_vol = float(down_days['Volume'].max()) if len(down_days) > 0 else 0

        ema10 = row['EMA10'] if pd.notna(row['EMA10']) else row['Close']
        sma50 = row['SMA50'] if pd.notna(row['SMA50']) else row['Close']
        near_ma = (row['Close'] >= ema10 * 0.98) or (row['Close'] >= sma50 * 0.98)

        if row['Volume'] > max_down_vol and near_ma:
            pocket_pivots.append(row['Date'].strftime('%Y-%m-%d'))

    dist_days_count = 0
    dist_slice = df.iloc[-25:]
    for j in range(1, len(dist_slice)):
        prev = dist_slice.iloc[j-1]
        curr = dist_slice.iloc[j]
        if curr['Close'] < prev['Close'] * 0.998 and curr['Volume'] > prev['Volume']:
            dist_days_count += 1

    dist_status = "Institutional Accumulation" if dist_days_count <= 2 else (
        "Moderate Churn (Caution)" if dist_days_count <= 5 else "Heavy Distribution Alert (Danger)"
    )

    return {
        "has_recent_pocket_pivot": bool(len(pocket_pivots) > 0),
        "pocket_pivot_count_20d": int(len(pocket_pivots)),
        "distribution_days_25d": int(dist_days_count),
        "pocket_pivot_dates": pocket_pivots,
        "distribution_status": dist_status
    }

def detect_rs_new_high_ahead_of_price(df_stock_weekly, df_spy_weekly, mansfield_df, df_daily):
    if mansfield_df is None or len(mansfield_df) < 26 or len(df_daily) < 120:
        return {
            "rs_new_high_ahead": False,
            "rs_velocity_4w": 0.0,
            "rs_divergence_signal": "Normal Alignment",
            "rs_badge": "Standard"
        }

    rs_series = mansfield_df['Mansfield_RS'].dropna()
    if len(rs_series) < 26:
        return {"rs_new_high_ahead": False, "rs_velocity_4w": 0.0, "rs_divergence_signal": "Normal Alignment", "rs_badge": "Standard"}

    recent_rs = rs_series.iloc[-4:].max()
    max_rs_26w = rs_series.iloc[-26:].max()
    rs_near_high = (recent_rs >= max_rs_26w * 0.98) or (recent_rs > 0 and recent_rs >= max_rs_26w - 1.0)

    curr_price = float(df_daily['Close'].iloc[-1])
    high_26w = float(df_daily['High'].iloc[-130:].max()) if len(df_daily) >= 130 else float(df_daily['High'].max())
    price_pct_from_high = ((high_26w - curr_price) / high_26w) * 100

    curr_rs = float(rs_series.iloc[-1])
    prev_rs_4w = float(rs_series.iloc[-5]) if len(rs_series) >= 5 else curr_rs
    rs_velocity = round(curr_rs - prev_rs_4w, 2)

    is_rs_ahead = bool(rs_near_high and (price_pct_from_high >= 3.5))

    signal = "🌟 RS NEW HIGH AHEAD OF PRICE (ALPHA DIVERGENCE)" if is_rs_ahead else (
        "Bullish RS Leadership" if curr_rs > 10 else ("Lagging RS" if curr_rs < 0 else "Neutral Alignment")
    )

    return {
        "rs_new_high_ahead": bool(is_rs_ahead),
        "rs_velocity_4w": float(rs_velocity),
        "mansfield_rs": round(curr_rs, 2),
        "rs_divergence_signal": signal,
        "price_lag_pct": float(round(price_pct_from_high, 1)),
        "rs_badge": "ALPHA DIVERGENCE" if is_rs_ahead else ("LEADER" if curr_rs > 15 else "NEUTRAL")
    }

def detect_climax_run_exhaustion(df_weekly, df_daily, stage_info):
    dist_ma10 = stage_info.get("dist_ma10_pct", 0)
    dist_ma30 = stage_info.get("dist_ma30_pct", 0)
    sub_stage = stage_info.get("sub_stage", "2A")

    exhaustion_points = 0
    exhaustion_flags = []

    if dist_ma10 > 25 or dist_ma30 > 60:
        exhaustion_points += 35
        exhaustion_flags.append(f"Severely Extended (+{dist_ma10:.1f}% above 10w MA, +{dist_ma30:.1f}% above 30w MA)")
    elif dist_ma10 > 15 or dist_ma30 > 35:
        exhaustion_points += 20
        exhaustion_flags.append(f"Extended (+{dist_ma10:.1f}% above 10w MA)")

    if df_weekly is not None and len(df_weekly) >= 10:
        w_slice = df_weekly.iloc[-8:]
        up_weeks = sum(1 for _, r in w_slice.iterrows() if r['Close'] >= r['Open'])
        if up_weeks >= 6:
            exhaustion_points += 25
            exhaustion_flags.append(f"Climactic Streak ({up_weeks} of last 8 weeks closed green)")

    if df_weekly is not None and len(df_weekly) >= 26:
        w_ranges = [(r['High'] - r['Low']) / r['Low'] * 100 for _, r in df_weekly.iloc[-26:].iterrows()]
        recent_range = w_ranges[-1] if w_ranges else 0
        if recent_range >= max(w_ranges[:-1], default=0) * 0.95 and recent_range > 15.0:
            exhaustion_points += 25
            exhaustion_flags.append(f"Widest Weekly Price Spread ({recent_range:.1f}% range, Blow-off Risk)")

    if sub_stage == "2D":
        exhaustion_points += 15

    exhaustion_score = int(min(100, exhaustion_points))
    is_climax_risk = bool(exhaustion_score >= 60)

    climax_verdict = "HIGH CLIMAX EXHAUSTION RISK" if is_climax_risk else (
        "MODERATE EXTENSION" if exhaustion_score >= 35 else "HEALTHY ADVANCE / NO EXHAUSTION"
    )

    return {
        "climax_exhaustion_score": int(exhaustion_score),
        "is_climax_risk": bool(is_climax_risk),
        "climax_verdict": climax_verdict,
        "exhaustion_flags": exhaustion_flags
    }

def detect_bases_and_pivot(df_daily):
    """
    Structural Base Counter & O'Neil Pattern Classifier:
      - Counts actual distinct consolidation bases since last Stage 4 reset (>=32% off highs & below declining 200 SMA),
        requiring >=15 bars consolidation and >=18% prior markup advance between bases.
      - Classifies: 3-Weeks-Tight (3WT), High-Tight Flag, Flat Base, Cup-with-Handle, Double Bottom, or Consolidation Base.
    """
    if len(df_daily) < 120:
        curr_price = float(df_daily['Close'].iloc[-1])
        return 1, round(curr_price, 2), round(curr_price * 1.05, 2), "Standard Base", "Base 1 (Early Super-Cycle Ignition)"

    d = df_daily.copy().reset_index(drop=True)
    d['SMA200'] = d['Close'].rolling(200).mean()
    win = d.iloc[-504:].copy().reset_index(drop=True) if len(d) >= 504 else d.copy()

    # Find last major Stage 4 reset index (>= 32% drawdown from running peak AND below 200 SMA for >=10 bars)
    highs = win['High'].values
    lows = win['Low'].values
    closes = win['Close'].values
    sma200_vals = win['SMA200'].values

    reset_idx = 0
    running_pk = highs[0]
    below_streak = 0
    for i in range(len(win)):
        if highs[i] > running_pk:
            running_pk = highs[i]
        dd = (running_pk - lows[i]) / running_pk if running_pk > 0 else 0
        is_below_200 = pd.notna(sma200_vals[i]) and closes[i] < sma200_vals[i]
        below_streak = (below_streak + 1) if is_below_200 else 0
        if dd >= 0.32 and below_streak >= 10:
            reset_idx = i
            running_pk = closes[i]

    cycle = win.iloc[reset_idx:].reset_index(drop=True)
    base_count = 1
    if len(cycle) >= 60:
        # Walk forward in 15-bar stepping windows to detect completed bases followed by >=18% breakout thrusts
        idx = 20
        confirmed_bases = 0
        while idx < len(cycle) - 25:
            sub = cycle.iloc[max(0, idx - 25):idx + 1]
            hi = float(sub['High'].max())
            lo = float(sub['Low'].min())
            depth = ((hi - lo) / hi) if hi > 0 else 1.0
            if depth <= 0.38:
                fut = cycle.iloc[idx + 1:min(len(cycle), idx + 45)]
                fut_max = float(fut['High'].max()) if len(fut) > 0 else hi
                if fut_max >= hi * 1.18:
                    confirmed_bases += 1
                    idx += 30
                    continue
            idx += 10
        base_count = max(1, min(6, confirmed_bases + 1))

    recent_45 = d.iloc[-45:]
    pivot_high = float(recent_45['High'].max())
    pivot_low = float(recent_45['Low'].min())
    base_depth_pct = round(((pivot_high - pivot_low) / pivot_high) * 100, 1) if pivot_high > 0 else 0.0

    # 3-Weeks-Tight check on recent weekly closes
    w = compute_weekly_bars(d)
    is_3wt = False
    if w is not None and len(w) >= 4:
        w3 = w['Close'].iloc[-3:].values
        w3_span = (max(w3) - min(w3)) / min(w3) if min(w3) > 0 else 1.0
        is_3wt = bool(w3_span <= 0.018)

    # High-Tight Flag check (>= 80% surge in 40 bars prior + <= 25% pullback)
    is_htf = False
    if len(d) >= 65:
        pre_low = float(d['Low'].iloc[-65:-15].min())
        pre_high = float(d['High'].iloc[-45:-5].max())
        surge = ((pre_high - pre_low) / pre_low) if pre_low > 0 else 0.0
        cur_pull = ((pre_high - float(d['Low'].iloc[-15:].min())) / pre_high) if pre_high > 0 else 1.0
        is_htf = bool(surge >= 0.80 and cur_pull <= 0.25)

    # Double Bottom check (two distinct lows inside 45d with second low undercutting first)
    is_double_bottom = False
    first_half_low = float(recent_45.iloc[:22]['Low'].min())
    second_half_low = float(recent_45.iloc[22:]['Low'].min())
    if 0 < second_half_low < first_half_low * 0.992 and base_depth_pct <= 36:
        is_double_bottom = True

    if is_htf:
        base_type = "High-Tight Flag"
    elif is_3wt:
        base_type = "3-Weeks-Tight (3WT)"
    elif base_depth_pct < 15:
        base_type = "Flat Base"
    elif is_double_bottom:
        base_type = "Double Bottom"
    elif 12 <= base_depth_pct <= 35:
        base_type = "Cup-with-Handle"
    else:
        base_type = "Deep Base / Consolidation"

    if base_count >= 4:
        base_ladder_desc = f"Base {base_count} (Late Stage / Tighten Stops)"
    elif base_count == 3:
        base_ladder_desc = "Base 3 (Mature Compounder)"
    elif base_count == 2:
        base_ladder_desc = "Base 2 (Prime Follow-Through)"
    else:
        base_ladder_desc = "Base 1 (Early Super-Cycle Ignition)"

    buy_zone_upper = round(pivot_high * 1.05, 2)
    return int(base_count), round(pivot_high, 2), buy_zone_upper, f"{base_type} ({base_depth_pct}% depth)", base_ladder_desc

def _classify_12_substages_core(df_weekly, mansfield_df, df_daily):
    w = df_weekly.copy()
    w['MA10'] = w['Close'].rolling(window=10).mean()
    w['MA30'] = w['Close'].rolling(window=30).mean()

    curr_close = float(w['Close'].iloc[-1])
    curr_ma10 = float(w['MA10'].iloc[-1]) if pd.notna(w['MA10'].iloc[-1]) else curr_close
    curr_ma30 = float(w['MA30'].iloc[-1]) if pd.notna(w['MA30'].iloc[-1]) else curr_close

    prev_ma30_4w = float(w['MA30'].iloc[-5]) if len(w) >= 5 and pd.notna(w['MA30'].iloc[-5]) else curr_ma30
    ma30_slope_pct = ((curr_ma30 - prev_ma30_4w) / prev_ma30_4w) * 100 if prev_ma30_4w > 0 else 0

    prev_ma10_4w = float(w['MA10'].iloc[-5]) if len(w) >= 5 and pd.notna(w['MA10'].iloc[-5]) else curr_ma10
    ma10_slope_pct = ((curr_ma10 - prev_ma10_4w) / prev_ma10_4w) * 100 if prev_ma10_4w > 0 else 0

    dist_ma30_pct = ((curr_close - curr_ma30) / curr_ma30) * 100 if curr_ma30 > 0 else 0
    dist_ma10_pct = ((curr_close - curr_ma10) / curr_ma10) * 100 if curr_ma10 > 0 else 0

    curr_rs = 0.0
    prev_rs_4w = 0.0
    rs_slope = 0.0
    if mansfield_df is not None and len(mansfield_df) > 0:
        rs_vals = mansfield_df['Mansfield_RS'].dropna().values
        if len(rs_vals) > 0:
            curr_rs = float(rs_vals[-1])
        if len(rs_vals) >= 5:
            prev_rs_4w = float(rs_vals[-5])
            rs_slope = curr_rs - prev_rs_4w

    vol_ratio = 1.0
    vol_dry_up = False
    if df_daily is not None and len(df_daily) >= 50:
        avg_vol50 = float(df_daily['Volume'].iloc[-50:].mean())
        recent_vol = float(df_daily['Volume'].iloc[-1])
        vol_ratio = round(recent_vol / avg_vol50, 2) if avg_vol50 > 0 else 1.0
        vol_dry_up = (vol_ratio < 0.70)

    high_52w = float(df_daily['High'].iloc[-252:].max()) if len(df_daily) >= 252 else float(df_daily['High'].max())
    low_52w = float(df_daily['Low'].iloc[-252:].min()) if len(df_daily) >= 252 else float(df_daily['Low'].min())
    pct_from_52w_high = ((high_52w - curr_close) / high_52w) * 100

    # Historical 10w MA Trajectory Analysis over last 6 weeks (Upside Support vs Underneath Resistance)
    recent_w = w.iloc[-6:].copy()
    closes_recent = recent_w['Close'].values
    ma10_recent = recent_w['MA10'].values
    below_count_last4 = sum(1 for c, m in zip(closes_recent[-4:], ma10_recent[-4:]) if c < m)
    min_low_last4 = float(np.min(recent_w['Low'].iloc[-4:])) if len(recent_w) >= 4 else curr_close
    rebounded_from_low = ((curr_close - min_low_last4) / min_low_last4 > 0.05) if min_low_last4 > 0 else False

    is_testing_from_underneath = False
    is_testing_from_above = False

    if curr_close < curr_ma10:
        if below_count_last4 >= 2 or dist_ma10_pct < -4.0:
            is_testing_from_underneath = True
        else:
            is_testing_from_above = True
    else:
        # Price is strictly ABOVE 10w MA -> 10w MA is UPSIDE SUPPORT
        is_testing_from_above = True
        is_testing_from_underneath = False

    ma10_test_label = "UNDERNEATH_RESISTANCE" if is_testing_from_underneath else "UPSIDE_SUPPORT"

    sub_stage = "2A"
    sub_stage_name = "Stage 2A: Breakout Ignition"
    stage_category = "Stage 2: Advancing"
    status_color = "#10B981"
    stage_score = 85
    action_directive = "STRONG BUY"
    key_characteristics = []

    # 12 SUB-STAGE RECALIBRATION RULES
    if curr_close > curr_ma30 and ma30_slope_pct >= 0:
        if dist_ma30_pct > 30 or (dist_ma10_pct > 15 and pct_from_52w_high < 3):
            sub_stage = "2D"
            sub_stage_name = "Stage 2D: Extended Climax"
            stage_category = "Stage 2: Advancing"
            status_color = "#F59E0B"
            stage_score = 70
            action_directive = "TRIM / HOLD (DO NOT CHASE)"
            key_characteristics = [
                f"Extended +{dist_ma30_pct:.1f}% above 30-week MA baseline (${curr_ma30:.2f})",
                f"Parabolic extension (-{pct_from_52w_high:.1f}% from 52w high ${high_52w:.2f})",
                "Reward/Risk unfavorable for fresh buying; raise trailing stop loss"
            ]
        elif is_testing_from_underneath and curr_close < curr_ma10:
            # Crucial Fix: Testing 10w MA from underneath as overhead resistance (e.g. DDOG)
            sub_stage = "3A"
            sub_stage_name = "Stage 3A: Top Churning / 10w MA Resistance Test"
            stage_category = "Stage 3: Topping"
            status_color = "#EC4899"
            stage_score = 45
            action_directive = "WATCH RESISTANCE / TRIM (TESTING 10W MA FROM UNDERNEATH)"
            key_characteristics = [
                f"Testing declining 10-week MA (${curr_ma10:.2f}) from underneath as overhead resistance",
                f"Closed below 10-week MA for {below_count_last4} of last 4 weeks (-{pct_from_52w_high:.1f}% from 52w high)",
                "Not a Stage 2B reload buy point; wait for stock to cleanly reclaim and base above 10w MA"
            ]
        elif is_testing_from_above and -3.5 <= dist_ma10_pct <= 3.0 and ma10_slope_pct >= -0.3 and pct_from_52w_high <= 18.0:
            # Genuine Stage 2B: Pullback from upside resting on rising 10w MA support
            sub_stage = "2B"
            sub_stage_name = "Stage 2B: 10w MA Pullback Reload"
            stage_category = "Stage 2: Advancing"
            status_color = "#34D399"
            stage_score = 95
            action_directive = "PRIME RELOAD BUY (SUPPORT TEST FROM UPSIDE)"
            key_characteristics = [
                f"Orderly pullback from upside holding near rising 10w MA (${curr_ma10:.2f})",
                f"Mansfield RS robust (+{curr_rs:.1f}%)",
                "High R/R entry as stock tests key moving average support floor"
            ]
        elif dist_ma30_pct <= 12 and ma30_slope_pct >= 0.2 and curr_rs > -2 and pct_from_52w_high <= 15:
            sub_stage = "2A"
            sub_stage_name = "Stage 2A: Breakout Ignition"
            stage_category = "Stage 2: Advancing"
            status_color = "#10B981"
            stage_score = 98
            action_directive = "PRIME CANSLIM BUY"
            key_characteristics = [
                "Clean breakout above base ceiling with rising 30-week MA",
                f"Mansfield RS crossed into bullish zone ({curr_rs:+.1f}%)",
                "Institutionally sponsored primary expansion"
            ]
        elif curr_close > curr_ma10 and curr_ma10 > curr_ma30 and ma30_slope_pct >= 0.2:
            sub_stage = "2C"
            sub_stage_name = "Stage 2C: Mature Compounder"
            stage_category = "Stage 2: Advancing"
            status_color = "#059669"
            stage_score = 88
            action_directive = "COMPOUND / TRAIL STOP"
            key_characteristics = [
                "Bullish moving average alignment (Price > 10w > 30w)",
                "Steady stair-step advance along rising 10w MA",
                f"Superior relative strength persistence (Mansfield RS {curr_rs:+.1f}%)"
            ]
        elif pct_from_52w_high > 25.0 or curr_ma10 < curr_ma30 or curr_rs < -5.0:
            sub_stage = "1C"
            sub_stage_name = "Stage 1C: Late Base / Pre-Breakout Transition"
            stage_category = "Stage 1: Basing"
            status_color = "#6366F1"
            stage_score = 80
            action_directive = "ACCUMULATE ON WATCHLIST"
            key_characteristics = [
                f"Climbing out of deep base (-{pct_from_52w_high:.1f}% from 52w high)",
                "Price holding above flattening/rising 30-week MA",
                "10-week MA curling up from below to confirm trend reversal"
            ]
        else:
            sub_stage = "3A"
            sub_stage_name = "Stage 3A: Top Churning / Distribution"
            stage_category = "Stage 3: Topping"
            status_color = "#EC4899"
            stage_score = 45
            action_directive = "CAUTION / RAISE STOPS"
            key_characteristics = [
                "Momentum stalling near highs despite active volume",
                "10-week MA flattening and losing momentum",
                "RS divergence appearing vs SPY"
            ]
    elif curr_close > curr_ma30 and ma30_slope_pct < 0:
        if pct_from_52w_high > 40:
            sub_stage = "4B"
            sub_stage_name = "Stage 4B: Bear Snapback Rally"
            stage_category = "Stage 4: Declining"
            status_color = "#EF4444"
            stage_score = 25
            action_directive = "SELL RALLIES / SHORT"
            key_characteristics = [
                "Counter-trend oversold snapback into declining 30w MA",
                "Declining 30w MA acts as formidable institutional overhead resistance",
                f"Negative Mansfield RS ({curr_rs:+.1f}%)"
            ]
        else:
            sub_stage = "1C"
            sub_stage_name = "Stage 1C: Late Base / VCP Pre-Breakout"
            stage_category = "Stage 1: Basing"
            status_color = "#6366F1"
            stage_score = 82
            action_directive = "ACCUMULATE ON WATCHLIST"
            key_characteristics = [
                "Volatility contraction pattern (VCP) coiling near base ceiling",
                "Volume drying up significantly ahead of anticipated breakout",
                "Mansfield RS curling upward towards zero line"
            ]
    elif curr_close <= curr_ma30 and ma30_slope_pct >= -0.3 and ma30_slope_pct <= 0.3:
        if vol_dry_up or dist_ma30_pct > -8:
            sub_stage = "1B"
            sub_stage_name = "Stage 1B: Neutral Base Building"
            stage_category = "Stage 1: Basing"
            status_color = "#8B5CF6"
            stage_score = 65
            action_directive = "MONITOR BASE FORMATION"
            key_characteristics = [
                "Horizontal trading range establishing base floor and ceiling",
                "30-week MA has completely flattened out",
                "Smart money institutional accumulation quietly absorbing supply"
            ]
        else:
            sub_stage = "3C"
            sub_stage_name = "Stage 3C: Late Distribution Breakdown Threat"
            stage_category = "Stage 3: Topping"
            status_color = "#F43F5E"
            stage_score = 35
            action_directive = "EXIT LONGS / CAPITAL DEFENSE"
            key_characteristics = [
                "Repeated tests of distribution support floor",
                "30-week MA rolling over into negative territory",
                "Distribution volume overwhelming institutional buying"
            ]
    elif curr_close <= curr_ma30 and ma30_slope_pct < -0.3:
        if pct_from_52w_high > 50 and rs_slope > 1.0:
            sub_stage = "1A"
            sub_stage_name = "Stage 1A: Selling Climax / Bottoming"
            stage_category = "Stage 1: Basing"
            status_color = "#A855F7"
            stage_score = 50
            action_directive = "SPECULATIVE BOTTOM WATCH"
            key_characteristics = [
                "Capitulation volume exhaustion climax",
                "Severe markdown decelerating as downward momentum abates",
                "Smart money starting early stealth scale-ins"
            ]
        elif dist_ma30_pct < -15:
            sub_stage = "4C"
            sub_stage_name = "Stage 4C: Capitulation Markdown"
            stage_category = "Stage 4: Declining"
            status_color = "#DC2626"
            stage_score = 10
            action_directive = "STRICT AVOID / SHORT"
            key_characteristics = [
                "Freefall markdown below sharply declining 10w and 30w MAs",
                "Violent cascades with failed bounces",
                f"Severe Mansfield RS underperformance ({curr_rs:+.1f}%)"
            ]
        else:
            sub_stage = "4A"
            sub_stage_name = "Stage 4A: Breakdown Ignition"
            stage_category = "Stage 4: Declining"
            status_color = "#B91C1C"
            stage_score = 20
            action_directive = "IMMEDIATE STOP OUT"
            key_characteristics = [
                "Decisive break below distribution neckline support",
                "30-week MA trending downward with expanding volume on down days",
                "Relative Strength sinking below zero line"
            ]
    elif curr_close <= curr_ma30 and ma30_slope_pct > 0.3:
        if dist_ma30_pct >= -2.0:
            sub_stage = "3A"
            sub_stage_name = "Stage 3A: 30-Week MA Support Test"
            stage_category = "Stage 3: Topping"
            status_color = "#F97316"
            stage_score = 52
            action_directive = "TIGHTEN STOPS / TRIM INTO STRENGTH"
            key_characteristics = [
                f"Price testing or slightly undercutting still-rising 30-week MA ({dist_ma30_pct:+.1f}%)",
                f"30-week MA slope remains positive ({ma30_slope_pct:+.2f}%) from prior Stage 2 advance",
                "Watch for rapid reclaim of 30w MA vs. multi-week distribution breakdown"
            ]
        else:
            sub_stage = "3C"
            sub_stage_name = "Stage 3C: Late Distribution Breakdown Threat"
            stage_category = "Stage 3: Topping"
            status_color = "#F43F5E"
            stage_score = 35
            action_directive = "EXIT LONGS / CAPITAL DEFENSE"
            key_characteristics = [
                f"Price broken {abs(dist_ma30_pct):.1f}% below rising 30-week MA ({ma30_slope_pct:+.2f}% lagged slope)",
                "10-week MA curling down toward 30-week MA as Stage 2 momentum rolls over",
                "Mansfield Relative Strength deteriorating below zero line"
            ]
    else:
        sub_stage = "3B"
        sub_stage_name = "Stage 3B: Upthrust / Failed Breakout Trap"
        stage_category = "Stage 3: Topping"
        status_color = "#E11D48"
        stage_score = 40
        action_directive = "SELL UPTHRUST"
        key_characteristics = [
            "Attempted new high swiftly rejected back inside consolidation",
            "High volume distribution trap catching late retail buyers",
            "Mansfield RS failing to confirm price highs"
        ]

    regime_weeks = 4
    if df_weekly is not None and len(df_weekly) >= 15:
        lookback_w = min(len(df_weekly), 200)
        w_closes = df_weekly['Close'].iloc[-lookback_w:].values
        w_ma30 = df_weekly['Close'].rolling(30).mean().iloc[-lookback_w:].values
        streak = 0
        is_above = curr_close >= curr_ma30
        for k in range(len(w_closes)-1, -1, -1):
            if pd.notna(w_ma30[k]) and (w_closes[k] >= w_ma30[k]) == is_above:
                streak += 1
            else:
                break
        regime_weeks = max(1, streak)

    return {
        "sub_stage": sub_stage,
        "sub_stage_name": sub_stage_name,
        "stage_category": stage_category,
        "status_color": status_color,
        "stage_score": stage_score,
        "action_directive": action_directive,
        "ma10_test_label": ma10_test_label,
        "weeks_below_ma10": int(below_count_last4),
        "regime_duration_weeks": int(regime_weeks),
        "ma10_weekly": round(curr_ma10, 2),
        "ma30_weekly": round(curr_ma30, 2),
        "ma30_w": round(curr_ma30, 2),
        "ma30_slope_pct": round(ma30_slope_pct, 2),
        "ma10_slope_pct": round(ma10_slope_pct, 2),
        "dist_ma30_pct": round(dist_ma30_pct, 2),
        "dist_ma10_pct": round(dist_ma10_pct, 2),
        "mansfield_rs": round(curr_rs, 2),
        "mansfield_slope": round(rs_slope, 2),
        "key_characteristics": key_characteristics,
        "pct_from_52w_high": round(pct_from_52w_high, 2)
    }


def classify_12_substages(df_weekly, mansfield_df, df_daily):
    curr = _classify_12_substages_core(df_weekly, mansfield_df, df_daily)
    prev_sub = curr["sub_stage"]
    if df_weekly is not None and len(df_weekly) >= 36 and df_daily is not None and len(df_daily) >= 35:
        try:
            prev_w = df_weekly.iloc[:-1]
            prev_d = df_daily.iloc[:-5]
            prev_m = mansfield_df.iloc[:-1] if mansfield_df is not None and len(mansfield_df) >= 2 else mansfield_df
            prev_res = _classify_12_substages_core(prev_w, prev_m, prev_d)
            prev_sub = prev_res["sub_stage"]
        except Exception:
            prev_sub = curr["sub_stage"]

    cur_sub = curr["sub_stage"]
    changed = bool(prev_sub != cur_sub)
    is_fresh_ignition = bool(changed and cur_sub == "2A" and (prev_sub.startswith("1") or prev_sub == "2B"))
    is_topping_warning = bool(changed and cur_sub.startswith("3") and prev_sub.startswith("2"))
    is_breakdown = bool(changed and cur_sub.startswith("4") and not prev_sub.startswith("4"))

    if is_fresh_ignition:
        t_label = f"🔥 {prev_sub} → 2A FRESH IGNITION"
    elif is_topping_warning:
        t_label = f"⚠️ {prev_sub} → {cur_sub} TOPPING SHIFT"
    elif is_breakdown:
        t_label = f"🛑 {prev_sub} → {cur_sub} MARKDOWN BREAK"
    elif changed:
        t_label = f"↻ {prev_sub} → {cur_sub}"
    else:
        t_label = "STEADY"

    curr["prev_sub_stage"] = prev_sub
    curr["stage_transition"] = {
        "prev_sub_stage": prev_sub,
        "curr_sub_stage": cur_sub,
        "changed": changed,
        "transition_label": t_label,
        "is_fresh_ignition": is_fresh_ignition,
        "is_topping_warning": is_topping_warning,
        "is_breakdown": is_breakdown
    }
    return curr


def compute_market_direction_regime(df_spy_daily, df_qqq_daily=None, stage_2_breadth_pct=None):
    """Computes genuine O'Neil M (Market Direction) using SPY/QQQ Weinstein Stage & 25D Distribution Days."""
    def _dist_days(df):
        if df is None or len(df) < 30:
            return 0
        tail = df.iloc[-30:].reset_index(drop=True)
        n = len(tail)
        dist = 0
        start_i = max(1, n - 25)
        for i in range(start_i, n):
            prev_c = float(tail['Close'].iloc[i - 1])
            curr_c = float(tail['Close'].iloc[i])
            prev_v = float(tail['Volume'].iloc[i - 1])
            curr_v = float(tail['Volume'].iloc[i])
            if prev_c > 0 and ((curr_c - prev_c) / prev_c) <= -0.002 and curr_v > prev_v:
                # Check +5% rally expiration after the distribution day
                post_max = float(tail['High'].iloc[i + 1:].max()) if i + 1 < n else curr_c
                if post_max < curr_c * 1.05:
                    dist += 1
        return int(dist)

    def _idx_stage(df):
        if df is None or len(df) < 200:
            return {"stage": "N/A", "above_50": True, "above_200": True, "dist_days_25d": 0}
        c = float(df['Close'].iloc[-1])
        s50 = float(df['Close'].rolling(50).mean().iloc[-1])
        s200 = float(df['Close'].rolling(200).mean().iloc[-1])
        w = compute_weekly_bars(df)
        w_ma30 = w['Close'].rolling(30).mean() if w is not None and len(w) >= 30 else None
        ma30_now = float(w_ma30.iloc[-1]) if w_ma30 is not None and pd.notna(w_ma30.iloc[-1]) else c
        ma30_prev = float(w_ma30.iloc[-5]) if w_ma30 is not None and len(w_ma30) >= 5 and pd.notna(w_ma30.iloc[-5]) else ma30_now
        slope = ((ma30_now - ma30_prev) / ma30_prev) * 100 if ma30_prev > 0 else 0
        if c > ma30_now and slope >= 0:
            st = "Stage 2"
        elif c <= ma30_now and slope < -0.3:
            st = "Stage 4"
        elif c > ma30_now:
            st = "Stage 3/1C"
        else:
            st = "Stage 1/3"
        return {
            "stage": st,
            "above_50": bool(c >= s50),
            "above_200": bool(c >= s200),
            "dist_days_25d": _dist_days(df),
            "close": round(c, 2)
        }

    spy_info = _idx_stage(df_spy_daily)
    qqq_info = _idx_stage(df_qqq_daily) if df_qqq_daily is not None else spy_info
    max_dist = max(spy_info["dist_days_25d"], qqq_info["dist_days_25d"])

    if not spy_info["above_200"] and not qqq_info["above_200"]:
        regime = "MARKET IN CORRECTION"
        m_score = 1
        color = "#ef4444"
    elif max_dist >= 6 or (not spy_info["above_50"] and not qqq_info["above_50"]):
        regime = "MARKET IN CORRECTION"
        m_score = 2
        color = "#ef4444"
    elif max_dist >= 4 or (not spy_info["above_50"] or not qqq_info["above_50"]) or (stage_2_breadth_pct is not None and stage_2_breadth_pct < 38):
        regime = "UPTREND UNDER PRESSURE"
        m_score = 3
        color = "#f59e0b"
    else:
        regime = "CONFIRMED UPTREND"
        m_score = 5
        color = "#10b981"

    return {
        "regime_label": regime,
        "regime_color": color,
        "m_score": int(m_score),
        "spy_stage": spy_info["stage"],
        "qqq_stage": qqq_info["stage"],
        "spy_dist_days_25d": spy_info["dist_days_25d"],
        "qqq_dist_days_25d": qqq_info["dist_days_25d"],
        "max_dist_days": int(max_dist),
        "spy_above_50sma": spy_info["above_50"],
        "qqq_above_50sma": qqq_info["above_50"],
        "spy_above_200sma": spy_info["above_200"],
        "summary": f"{regime} · SPY {spy_info['stage']} ({spy_info['dist_days_25d']}d dist) · QQQ {qqq_info['stage']} ({qqq_info['dist_days_25d']}d dist)"
    }


def compute_weighted_rs_raw(df_daily):
    """IBD-style weighted multi-horizon return (40% 3M + 20% 6M + 20% 9M + 20% 12M)."""
    if df_daily is None or len(df_daily) < 70:
        return None
    closes = df_daily['Close'].values
    c_now = float(closes[-1])
    def _ret(n):
        idx = max(0, len(closes) - 1 - n)
        base = float(closes[idx])
        return ((c_now - base) / base) * 100.0 if base > 0 else 0.0
    return round(0.40 * _ret(63) + 0.20 * _ret(126) + 0.20 * _ret(189) + 0.20 * _ret(252), 3)


def compute_atr_extension(df_daily, curr_price):
    """Computes ATR14 distance above 21 EMA and 50 SMA for Phase-E / overextension risk resets."""
    if df_daily is None or len(df_daily) < 55:
        return {
            "atr14": 0.0, "atr_pct": 0.0, "atr_above_ema21": 0.0, "atr_above_sma50": 0.0,
            "pct_above_sma50": 0.0, "extension_state": "OPTIMAL",
            "risk_reset_guidance": "Inside base / normal distance from 21 EMA & 50 SMA"
        }
    d = df_daily.tail(80).copy()
    prev_c = d['Close'].shift(1)
    tr = pd.concat([(d['High'] - d['Low']), (d['High'] - prev_c).abs(), (d['Low'] - prev_c).abs()], axis=1).max(axis=1)
    atr14 = float(tr.rolling(14).mean().iloc[-1])
    ema21 = float(d['Close'].ewm(span=21, adjust=False).mean().iloc[-1])
    sma50 = float(d['Close'].rolling(50).mean().iloc[-1])

    atr14 = atr14 if pd.notna(atr14) and atr14 > 0 else max(0.01, curr_price * 0.02)
    ema21 = ema21 if pd.notna(ema21) and ema21 > 0 else curr_price
    sma50 = sma50 if pd.notna(sma50) and sma50 > 0 else curr_price

    atr_e21 = round((curr_price - ema21) / atr14, 2)
    atr_s50 = round((curr_price - sma50) / atr14, 2)
    pct_s50 = round(((curr_price - sma50) / sma50) * 100.0, 1)

    if atr_e21 > 3.5 or atr_s50 > 5.0:
        state = "OVEREXTENDED"
        guide = "Use 25–33% Pilot Size or wait for 10w / 21-EMA Stepping-Stone or AVWAP reset"
    elif atr_e21 > 2.0:
        state = "ELEVATED"
        guide = "Moderately stretched above 21 EMA — avoid chasing >5% above pivot"
    else:
        state = "OPTIMAL"
        guide = "Controlled ATR extension relative to 21 EMA — full R:R setup intact"

    return {
        "atr14": round(atr14, 2),
        "atr_pct": round((atr14 / curr_price) * 100.0, 2) if curr_price > 0 else 0.0,
        "ema21": round(ema21, 2),
        "sma50": round(sma50, 2),
        "atr_above_ema21": atr_e21,
        "atr_above_sma50": atr_s50,
        "pct_above_sma50": pct_s50,
        "extension_state": state,
        "risk_reset_guidance": guide
    }


def load_sibling_engine_maps():
    """Reads Wyckoff, Market Profile, Footprint, RRG_SMA, and Options GEX local caches in O(1)."""
    maps = {"wyckoff": {}, "market_profile": {}, "footprint": {}, "rrg": {}, "options": {}}

    def _safe_json(p):
        if os.path.exists(p):
            with open(p, 'r') as f:
                return json.load(f)
        return None

    try:
        wyk = _safe_json(os.path.join(DATA_DIR, 'wyckoff_screener.json')) or {}
        for row in (wyk.get('stocks') or []):
            tk = str(row.get('ticker', '')).upper()
            if tk:
                maps["wyckoff"][tk] = {
                    "phase": row.get("wyckoff_phase"),
                    "phase_letter": row.get("phase_letter"),
                    "score": row.get("wyckoff_score"),
                    "setup": row.get("primary_setup")
                }
    except Exception:
        pass

    try:
        mp = _safe_json(os.path.join(DATA_DIR, 'market_profile_screener.json')) or {}
        for row in (mp.get('stocks') or []):
            tk = str(row.get('ticker', '')).upper()
            if tk:
                maps["market_profile"][tk] = {
                    "va_migration": row.get("va_migration_state"),
                    "amt_score": row.get("amt_score"),
                    "bias": row.get("bias"),
                    "playbook": row.get("playbook_label"),
                    "options_data": row.get("options_data") or {}
                }
    except Exception:
        pass

    try:
        fp = _safe_json(os.path.join(DATA_DIR, 'footprint_screener.json')) or {}
        for row in (fp.get('stocks') or []):
            tk = str(row.get('ticker', '')).upper()
            if tk:
                maps["footprint"][tk] = {
                    "net_delta_pct": row.get("net_delta_pct"),
                    "cvd_slope": row.get("cvd_slope"),
                    "signal": row.get("primary_signal") or row.get("bias")
                }
    except Exception:
        pass

    try:
        rrg = _safe_json(os.path.join(ROOT_DIR, 'public', 'rrg_sma_data.json')) or {}
        v = (rrg.get('variants') or {}).get('daily__sectors__relative__ew') or {}
        for row in (v.get('ranked') or v.get('groups') or []):
            tk = str(row.get('ticker', '')).upper()
            if tk:
                maps["rrg"][tk] = {
                    "quadrant": row.get("quadrant") or row.get("quadrant_label"),
                    "rs_ratio": row.get("rs_ratio"),
                    "rs_momentum": row.get("rs_momentum"),
                    "score": row.get("composite_score") or row.get("score")
                }
    except Exception:
        pass

    try:
        opt = _safe_json(os.path.join(DATA_DIR, 'options_screener_summary_cache.json')) or {}
        for row in (opt.get('records') or []):
            tk = str(row.get('ticker', '')).upper()
            if tk:
                maps["options"][tk] = {
                    "net_gex": row.get("net_gex"),
                    "signal_badge": row.get("signal_badge"),
                    "call_vol_pct": row.get("call_vol_pct"),
                    "net_call_acc_5d": row.get("net_call_acc_5d")
                }
    except Exception:
        pass

    return maps


def build_cross_engine_confluence(ticker, sector_etf, curr_price, sibling_maps):
    """Computes additive Cross-Engine Confluence across Wyckoff, Market Profile, Footprint, RRG, and GEX."""
    tk = str(ticker).upper()
    etf = str(sector_etf).upper()
    badges = []
    aligned = 0
    present = 0

    wyk = (sibling_maps or {}).get("wyckoff", {}).get(tk)
    if wyk:
        present += 1
        ph = str(wyk.get("phase_letter") or wyk.get("phase") or "").upper()
        bull_wyk = ph in ("C", "D", "E") or "ACCUM" in ph or "MARKUP" in ph
        if bull_wyk:
            aligned += 1
            badges.append({"engine": "WYK", "label": f"WYK {ph}", "tone": "bull"})
        else:
            badges.append({"engine": "WYK", "label": f"WYK {ph or 'TR'}", "tone": "neutral"})

    mp = (sibling_maps or {}).get("market_profile", {}).get(tk)
    call_wall = None
    put_wall = None
    pct_to_call_wall = None
    overhead_wall_warning = False
    if mp:
        present += 1
        va = str(mp.get("va_migration") or "").upper()
        amt_sc = float(mp.get("amt_score") or 0)
        bull_mp = ("HIGHER" in va or "BULL" in str(mp.get("bias") or "").upper() or amt_sc >= 70)
        if bull_mp:
            aligned += 1
            badges.append({"engine": "AMT", "label": f"AMT {amt_sc:.0f}", "tone": "bull"})
        else:
            badges.append({"engine": "AMT", "label": f"AMT {amt_sc:.0f}", "tone": "neutral"})
        od = mp.get("options_data") or {}
        call_wall = od.get("call_wall")
        put_wall = od.get("put_wall")
        if call_wall and curr_price and curr_price > 0:
            pct_to_call_wall = round(((float(call_wall) - curr_price) / curr_price) * 100.0, 1)
            if 0.0 <= pct_to_call_wall <= 3.0:
                overhead_wall_warning = True

    fp = (sibling_maps or {}).get("footprint", {}).get(tk)
    if fp:
        present += 1
        nd = float(fp.get("net_delta_pct") or 0)
        bull_fp = nd > 0
        if bull_fp:
            aligned += 1
            badges.append({"engine": "FP", "label": f"FP {nd:+.1f}%Δ", "tone": "bull"})
        else:
            badges.append({"engine": "FP", "label": f"FP {nd:+.1f}%Δ", "tone": "bear"})

    rrg = (sibling_maps or {}).get("rrg", {}).get(etf)
    if rrg:
        present += 1
        quad = str(rrg.get("quadrant") or "").upper()
        bull_rrg = ("LEADING" in quad or "IMPROVING" in quad)
        if bull_rrg:
            aligned += 1
            badges.append({"engine": "RRG", "label": f"{etf} {quad[:4]}", "tone": "bull"})
        else:
            badges.append({"engine": "RRG", "label": f"{etf} {quad[:4] or 'LAG'}", "tone": "warn"})

    opt = (sibling_maps or {}).get("options", {}).get(tk)
    if opt:
        present += 1
        gex = opt.get("net_gex") or 0
        c_acc = opt.get("net_call_acc_5d") or 0
        if (float(gex) > 0) or (float(c_acc) > 0):
            aligned += 1
            badges.append({"engine": "GEX", "label": opt.get("signal_badge") or "Call Flow", "tone": "bull"})
        else:
            badges.append({"engine": "GEX", "label": opt.get("signal_badge") or "Neg GEX", "tone": "neutral"})

    conf_score = int(round((aligned / max(1, present)) * 100)) if present > 0 else 50
    return {
        "score": conf_score,
        "aligned_engines": int(aligned),
        "total_engines_present": int(present),
        "is_multi_engine_a_plus": bool(aligned >= 3),
        "badges": badges,
        "wyckoff": wyk,
        "market_profile": mp,
        "footprint": fp,
        "rrg_sector": rrg,
        "options_gex": {
            **(opt or {}),
            "call_wall": call_wall,
            "put_wall": put_wall,
            "pct_to_call_wall": pct_to_call_wall,
            "overhead_wall_warning": overhead_wall_warning
        }
    }

def evaluate_canslim_pillars(ticker, df_daily, stage_info, accel_data, fund_data=None, market_regime=None, rs_rating=None):
    pillars = {}
    total_score = 0
    f = fund_data if fund_data is not None else get_cached_fundamentals(ticker, allow_fetch=True)

    # --- C: Current Quarterly Earnings & Sales (20 pts) ---
    q0_eps_val = accel_data.get("q0_eps_val")
    q0_sales_val = accel_data.get("q0_sales_val")
    c_metrics = {
        "eps_growth_yoy": accel_data.get("q0_eps_growth", "N/A"),
        "sales_growth_yoy": accel_data.get("q0_sales_growth", "N/A"),
        "eps_acceleration": accel_data.get("eps_acceleration", "N/A"),
        "growth_accelerating": accel_data.get("status_badge", "N/A")
    }
    if accel_data.get("is_dual_accelerating"):
        c_score = 20
    elif "+" in str(accel_data.get("eps_acceleration", "")) and q0_eps_val is not None and q0_eps_val >= 20:
        c_score = 17
    elif q0_eps_val is not None and q0_eps_val >= 25:
        c_score = 16
    elif q0_eps_val is not None and q0_eps_val >= 10:
        c_score = 13
    elif q0_eps_val is None:
        c_score = 10
    elif q0_eps_val > 0:
        c_score = 9
    else:
        c_score = 4

    pillars["C"] = {
        "pillar_name": "Current Quarterly Earnings",
        "weight": 20,
        "score": c_score,
        "verdict": "Superior Acceleration" if c_score >= 18 else ("Pass" if c_score >= 13 else ("Data N/A" if q0_eps_val is None else "Lagging")),
        "details": c_metrics
    }
    total_score += c_score

    # --- A: Annual Earnings Growth & ROE (20 pts) ---
    eps_cagr = f.get("eps_cagr_3yr")
    roe = f.get("roe")
    op_margin = f.get("operating_margin") if f.get("operating_margin") is not None else f.get("profit_margin")
    a_metrics = {
        "eps_cagr_3yr": f"{eps_cagr:+.1f}%" if eps_cagr is not None else "N/A",
        "roe": f"{roe * 100:.1f}%" if roe is not None else "N/A",
        "pre_tax_margin": f"{op_margin * 100:.1f}%" if op_margin is not None else "N/A"
    }
    if eps_cagr is not None and roe is not None:
        if eps_cagr >= 25 and roe >= 0.17:
            a_score = 20
        elif eps_cagr >= 15 and roe >= 0.12:
            a_score = 16
        elif eps_cagr > 0 or roe >= 0.15:
            a_score = 12
        else:
            a_score = 5
    elif roe is not None:
        a_score = 16 if roe >= 0.17 else (11 if roe >= 0.08 else 6)
    elif eps_cagr is not None:
        a_score = 16 if eps_cagr >= 20 else (11 if eps_cagr > 0 else 5)
    else:
        a_score = 10

    pillars["A"] = {
        "pillar_name": "Annual Earnings & ROE",
        "weight": 20,
        "score": a_score,
        "verdict": "Elite (ROE > 17%)" if a_score >= 18 else ("Solid" if a_score >= 12 else ("Data N/A" if (roe is None and eps_cagr is None) else "Sub-par")),
        "details": a_metrics
    }
    total_score += a_score

    # --- N: New Highs & Earnings Catalysts (15 pts) ---
    pct_from_high = stage_info.get("pct_from_52w_high", 10.0)
    if pct_from_high <= 5:
        n_score = 15
    elif pct_from_high <= 15:
        n_score = 12
    elif pct_from_high <= 25:
        n_score = 8
    else:
        n_score = 3
    days_to_earn = f.get("days_to_earnings")
    ind_label = f.get("industry") or resolve_sector_etf(ticker)[1]
    catalyst_str = f"{ind_label}" + (f" · Earnings in {days_to_earn}d" if days_to_earn is not None and days_to_earn >= 0 else "")
    pillars["N"] = {
        "pillar_name": "New Highs & Products",
        "weight": 15,
        "score": n_score,
        "verdict": "Leader (Within 5% of Highs)" if n_score == 15 else ("In Range" if n_score >= 10 else "Lagging Base"),
        "details": {
            "pct_from_52w_high": f"-{pct_from_high:.1f}%",
            "catalyst": catalyst_str,
            "next_earnings_date": f.get("next_earnings_date") or "TBD"
        }
    }
    total_score += n_score

    # --- S: Supply and Demand / Volume Surge (15 pts) ---
    if len(df_daily) >= 30:
        up_vol = df_daily[df_daily['Close'] > df_daily['Open']]['Volume'].iloc[-20:].sum()
        down_vol = df_daily[df_daily['Close'] < df_daily['Open']]['Volume'].iloc[-20:].sum()
        up_down_ratio = round(up_vol / down_vol, 2) if down_vol > 0 else 1.5
        avg_dvol_m = round(float((df_daily['Close'] * df_daily['Volume']).iloc[-20:].mean()) / 1e6, 1)
        if up_down_ratio > 1.3:
            s_score = 15
        elif up_down_ratio >= 1.0:
            s_score = 12
        else:
            s_score = 6
    else:
        up_down_ratio = 1.0
        avg_dvol_m = 0.0
    pillars["S"] = {
        "pillar_name": "Supply & Demand",
        "weight": 15,
        "score": s_score,
        "verdict": "Heavy Accumulation" if s_score >= 14 else ("Neutral Flow" if s_score >= 10 else "Distribution"),
        "details": {"up_down_volume_ratio": up_down_ratio, "float_turnover": f"${avg_dvol_m:,.1f}M / day avg liquidity"}
    }
    total_score += s_score

    # --- L: Leader vs Laggard (Real 1-99 RS Rating + Mansfield RS) (15 pts) ---
    m_rs = stage_info.get("mansfield_rs", 0.0)
    rs_val = int(rs_rating) if rs_rating is not None else int(max(1, min(99, round(50 + m_rs * 1.5))))
    if rs_val >= 85 or (m_rs > 15 and rs_val >= 75):
        l_score = 15
    elif rs_val >= 70 or m_rs > 0:
        l_score = 12
    elif rs_val >= 45:
        l_score = 7
    else:
        l_score = 2
    pillars["L"] = {
        "pillar_name": "Leader vs Laggard",
        "weight": 15,
        "score": l_score,
        "verdict": "Market Leader (RS 85+)" if l_score >= 14 else ("Emerging Contender" if l_score >= 10 else "Laggard"),
        "details": {
            "rs_rating": f"{rs_val}/99",
            "mansfield_relative_strength": f"{m_rs:+.1f}% vs SPY",
            "percentile": f"Top {max(1, 100 - rs_val)}% Momentum"
        }
    }
    total_score += l_score

    # --- I: Institutional Sponsorship (10 pts) ---
    inst_own = f.get("inst_own")
    top_holders = f.get("top_institutions") or []
    if inst_own is not None:
        inst_pct = f"{inst_own * 100:.1f}%"
        if inst_own >= 0.65:
            i_score = 10
        elif inst_own >= 0.45:
            i_score = 8
        elif inst_own >= 0.25:
            i_score = 5
        else:
            i_score = 3
    else:
        inst_pct = "N/A"
        i_score = 6
    holders_desc = ", ".join(top_holders[:3]) if top_holders else (f"{inst_pct} Institutional Float Held" if inst_own is not None else "Institutional Filings N/A")
    pillars["I"] = {
        "pillar_name": "Institutional Sponsorship",
        "weight": 10,
        "score": i_score,
        "verdict": "Heavy Smart Money Backing" if i_score >= 9 else ("Moderate Sponsorship" if i_score >= 6 else "Light Institutional Ownership"),
        "details": {"institutional_ownership": inst_pct, "quality_funds": holders_desc}
    }
    total_score += i_score

    # --- M: Real Market Direction (SPY & QQQ Stage + Dist Days) (5 pts) ---
    if isinstance(market_regime, dict) and market_regime.get("m_score") is not None:
        m_score = int(market_regime["m_score"])
        m_verdict = market_regime.get("regime_label", "UPTREND UNDER PRESSURE").title()
        m_detail = market_regime.get("summary", "SPY & QQQ Regime")
    else:
        m_score = 4
        m_verdict = "Confirmed Uptrend"
        m_detail = "SPY/QQQ Benchmark Trend"

    pillars["M"] = {
        "pillar_name": "Market Direction",
        "weight": 5,
        "score": m_score,
        "verdict": m_verdict,
        "details": {"market_regime": m_detail}
    }
    total_score += m_score

    grade = "A+" if total_score >= 90 else ("A" if total_score >= 80 else ("B" if total_score >= 70 else ("C" if total_score >= 50 else "D")))

    return {
        "total_canslim_score": int(total_score),
        "total_score": int(total_score),
        "canslim_grade": grade,
        "overall_grade": grade,
        "data_quality": f.get("data_quality", "PARTIAL"),
        "pillars": pillars
    }

def build_synergy_verdict(stage_info, canslim_info, vcp_info, rs_alpha, climax_info, sector_info, triple_tf):
    stage_score = stage_info["stage_score"]
    canslim_score = canslim_info["total_canslim_score"]
    composite_score = round(0.50 * stage_score + 0.50 * canslim_score, 1)

    sub_stage = stage_info["sub_stage"]
    grade = canslim_info["canslim_grade"]

    if climax_info.get("is_climax_risk"):
        synergy_title = "⚠️ CLIMAX EXHAUSTION TOP (TIGHTEN STOPS)"
        synergy_desc = f"Stock is extended into late-stage climax ({climax_info['climax_exhaustion_score']}% risk). High probability of mean-reversion."
        playbook_action = "TRIM RUNNER / TIGHTEN STOPS"
        badge_color = "#F59E0B"
    elif triple_tf.get("is_triple_green") and sub_stage.startswith("2") and grade in ["A+", "A"]:
        synergy_title = "🚀 TRIPLE GREEN SUPER-GROWTH BREAKOUT"
        synergy_desc = "Flawless alignment: Monthly, Weekly, and Daily all expanding in Stage 2 with top-tier CANSLIM growth."
        playbook_action = "PRIME INSTITUTIONAL BUY"
        badge_color = "#10B981"
    elif sub_stage in ["2A", "2B"] and grade in ["A+", "A"]:
        synergy_title = "🚀 HIGH CONVICTION SUPER-GROWTH BREAKOUT"
        synergy_desc = "Flawless intersection of Stan Weinstein Stage 2 expansion and William O'Neil CANSLIM growth excellence."
        playbook_action = "BUY IN 5% ZONE"
        badge_color = "#10B981"
    elif rs_alpha.get("rs_new_high_ahead") and grade in ["A+", "A"]:
        synergy_title = "🌟 ALPHA RS DIVERGENCE (LEADER AHEAD OF PRICE)"
        synergy_desc = "Relative strength line is breaking to new highs before price. Classic O'Neil tell of imminent breakout."
        playbook_action = "PRE-POSITION / AGGRESSIVE BUY"
        badge_color = "#38BDF8"
    elif sub_stage == "1C":
        synergy_title = "⚡ STAGE 1C BASE COIL (WATCHLIST ACCUMULATION)"
        synergy_desc = "Climbing out of base above 30-week MA. Smart money quietly absorbing supply."
        playbook_action = "WATCHLIST / PRE-POSITION"
        badge_color = "#6366F1"
    elif sub_stage in ["2C"] and grade in ["A+", "A", "B"]:
        synergy_title = "💎 INSTITUTIONAL COMPOUNDER RUNNER"
        synergy_desc = "Stage 2C mature markup. Respecting 10w and 30w moving averages with strong fundamentals."
        playbook_action = "HOLD & TRAIL 10W MA"
        badge_color = "#059669"
    elif sub_stage.startswith("3") and grade in ["A+", "A"]:
        synergy_title = "🛑 FUNDAMENTAL TRAP / TOPPING"
        synergy_desc = "Great fundamentals, but smart money is actively distributing shares into overhead supply."
        playbook_action = "DEFENSIVE EXIT / AVOID"
        badge_color = "#EC4899"
    elif sub_stage.startswith("4"):
        synergy_title = "⛔ STAGE 4 MARKDOWN CASCADE"
        synergy_desc = "Capital preservation priority. Stock is locked in a Stage 4 downtrend below declining 30-week MA."
        playbook_action = "STRICT SHORT / AVOID"
        badge_color = "#DC2626"
    else:
        synergy_title = "🔍 SELECTIVE CONSOLIDATION"
        synergy_desc = "Mixed stage and fundamental characteristics. Await clearer breakout confirmation."
        playbook_action = "WATCHLIST ONLY"
        badge_color = "#8B5CF6"

    return {
        "composite_score": composite_score,
        "synergy_title": synergy_title,
        "synergy_desc": synergy_desc,
        "playbook_action": playbook_action,
        "badge_color": badge_color
    }

def build_trade_execution_playbook(curr_price, pivot_high, buy_zone_upper, sub_stage, ma10_weekly, ur_info, atr_extension=None, accel_data=None):
    pivot = pivot_high if pivot_high > 0 else curr_price
    buy_zone_max = round(pivot * 1.05, 2)
    stop_loss = round(pivot * 0.925, 2)
    target_1 = round(pivot * 1.22, 2)
    target_2 = round(pivot * 1.35, 2)
    risk_per_share = round(pivot - stop_loss, 2)
    reward_per_share = round(target_1 - pivot, 2)
    rr_ratio = round(reward_per_share / risk_per_share, 2) if risk_per_share > 0 else 3.0

    in_buy_zone = bool((curr_price >= pivot * 0.98) and (curr_price <= buy_zone_max))
    extended = bool(curr_price > buy_zone_max)

    status_tag = "IN BUY ZONE" if in_buy_zone else (
        f"EXTENDED (+{((curr_price - pivot)/pivot)*100:.1f}% above pivot)" if extended else "BELOW PIVOT"
    )

    atr_ext = atr_extension or {}
    ext_state = atr_ext.get("extension_state", "OPTIMAL")
    is_pilot = ext_state == "OVEREXTENDED"
    risk_budget = 330.0 if is_pilot else 1000.0  # Auto-adjust to 25-33% pilot sizing when >3.5 ATR stretched
    total_shares = int(risk_budget / risk_per_share) if risk_per_share > 0 else int((3300 if is_pilot else 10000) / max(0.01, curr_price))
    allocated_capital = round(total_shares * curr_price, 2)

    tier1_shares = int(total_shares * 0.50)
    tier2_shares = int(total_shares * 0.30)
    tier3_shares = total_shares - tier1_shares - tier2_shares

    tier1_price = round(pivot, 2)
    tier2_price = round(pivot * 1.02, 2)
    tier3_price = round(ma10_weekly, 2)

    # U&R Early Entry alternate pivot
    ur_entry = None
    if ur_info.get("has_ur_setup") and ur_info.get("ur_pivot_price"):
        ur_entry = {
            "ur_entry_price": ur_info["ur_pivot_price"],
            "ur_stop_price": ur_info["ur_stop_price"],
            "ur_risk_pct": f"-{round(((ur_info['ur_pivot_price'] - ur_info['ur_stop_price'])/ur_info['ur_pivot_price'])*100, 1)}%",
            "ur_advantage": "Enter inside base with tight stop before crowd buys breakout pivot"
        }

    earn_risk = bool((accel_data or {}).get("earnings_risk_flag"))
    days_to_earn = (accel_data or {}).get("days_to_earnings")

    return {
        "current_price": round(curr_price, 2),
        "pivot_buy_point": round(pivot, 2),
        "buy_zone_min": round(pivot, 2),
        "buy_zone_max": buy_zone_max,
        "status_tag": status_tag,
        "in_buy_zone": bool(in_buy_zone),
        "stop_loss_price": stop_loss,
        "stop_loss_pct": "-7.5%",
        "profit_target_1": target_1,
        "profit_target_1_pct": "+22.0%",
        "profit_target_2": target_2,
        "profit_target_2_pct": "+35.0%",
        "risk_reward_ratio": f"{rr_ratio}:1",
        "ur_early_entry": ur_entry,
        "atr_extension": atr_ext,
        "earnings_risk_flag": earn_risk,
        "days_to_earnings": days_to_earn,
        "scale_in_ticket": {
            "tier_1": {"name": "Pilot Entry (50%)" if is_pilot else "Initial Pivot Breakout (50%)", "shares": int(tier1_shares), "trigger_price": tier1_price, "action": f"Buy {tier1_shares} shares @ ${tier1_price}"},
            "tier_2": {"name": "Confirmation Follow-Through (30%)", "shares": int(tier2_shares), "trigger_price": tier2_price, "action": f"Add {tier2_shares} shares @ ${tier2_price} (+2%)"},
            "tier_3": {"name": "10-Week MA Test (20%)", "shares": int(tier3_shares), "trigger_price": tier3_price, "action": f"Add {tier3_shares} shares on first 10w MA pullback @ ${tier3_price}"}
        },
        "position_sizing": {
            "account_basis": "$100,000 Portfolio",
            "max_risk_pct": "0.33% Pilot Risk ($330)" if is_pilot else "1.0% ($1,000)",
            "recommended_shares": int(total_shares),
            "allocated_capital": f"${allocated_capital:,.2f} ({round((allocated_capital/100000)*100, 1)}% size)",
            "oneil_rule": atr_ext.get("risk_reset_guidance") if is_pilot else "Scale 50% on initial pivot breakout, add 30% on +2% confirmation, add final 20% on first 10w MA test."
        }
    }

def serialize_chart_data(df_weekly, mansfield_df, pivot_point, pocket_pivot_dates):
    if df_weekly is None or len(df_weekly) < 15:
        return []

    w = df_weekly.copy()
    w['MA10'] = w['Close'].rolling(10).mean()
    w['MA30'] = w['Close'].rolling(30).mean()

    if mansfield_df is not None:
        w = pd.merge(w, mansfield_df[['Date', 'Mansfield_RS']], on='Date', how='left')
    else:
        w['Mansfield_RS'] = 0.0

    # Serialize full 5-year weekly bars (up to 260 weeks) for true multi-year cycle analysis
    chart_slice = w.iloc[-260:].copy() if len(w) >= 260 else w.copy()
    serialized_bars = []
    pp_date_set = set(pocket_pivot_dates or [])

    for _, row in chart_slice.iterrows():
        bar_date_str = row['Date'].strftime('%Y-%m-%d')
        has_pp = bool(any(abs((pd.to_datetime(d) - row['Date']).days) <= 4 for d in pp_date_set))

        serialized_bars.append({
            "date": bar_date_str,
            "open": round(float(row['Open']), 2),
            "high": round(float(row['High']), 2),
            "low": round(float(row['Low']), 2),
            "close": round(float(row['Close']), 2),
            "volume": int(row['Volume']),
            "ma10": round(float(row['MA10']), 2) if pd.notna(row['MA10']) else None,
            "ma30": round(float(row['MA30']), 2) if pd.notna(row['MA30']) else None,
            "mansfield_rs": round(float(row['Mansfield_RS']), 2) if pd.notna(row['Mansfield_RS']) else 0.0,
            "pivot_line": round(float(pivot_point), 2),
            "is_pocket_pivot": bool(has_pp)
        })

    return serialized_bars

_SPY_WEEKLY_CACHE = None
def get_spy_weekly():
    global _SPY_WEEKLY_CACHE
    if _SPY_WEEKLY_CACHE is not None:
        return _SPY_WEEKLY_CACHE
    df_spy_daily = fetch_ohlcv("SPY", period="5y")
    if df_spy_daily is not None:
        _SPY_WEEKLY_CACHE = compute_weekly_bars(df_spy_daily)
    return _SPY_WEEKLY_CACHE

def analyze_single_stock(
    ticker,
    df_spy_weekly=None,
    df_daily=None,
    include_chart=True,
    fund_data=None,
    market_regime=None,
    rs_rating=None,
    sibling_maps=None
):
    if df_spy_weekly is None:
        df_spy_weekly = get_spy_weekly()

    if df_daily is None:
        df_daily = fetch_ohlcv(ticker, period="5y")
    if df_daily is None or len(df_daily) < 60:
        return None

    df_weekly = compute_weekly_bars(df_daily)
    if df_weekly is None or len(df_weekly) < 35:
        return None

    curr_price = float(df_daily['Close'].iloc[-1])
    mansfield_df = compute_mansfield_rs(df_weekly, df_spy_weekly) if df_spy_weekly is not None else None
    base_count, pivot_high, buy_zone_upper, base_pattern_desc, base_ladder_desc = detect_bases_and_pivot(df_daily)
    stage_info = classify_12_substages(df_weekly, mansfield_df, df_daily)

    raw_rs = compute_weighted_rs_raw(df_daily)
    if rs_rating is None and raw_rs is not None and _RS_DIST_MEM:
        import bisect
        pos = bisect.bisect_left(_RS_DIST_MEM, raw_rs)
        rs_rating = max(1, min(99, int(round((pos / max(1, len(_RS_DIST_MEM))) * 98)) + 1))
    if rs_rating is None:
        rs_rating = max(1, min(99, int(round(50 + stage_info.get("mansfield_rs", 0.0) * 1.5))))
    stage_info["rs_rating"] = int(rs_rating)

    # Accuracy & Institutional Pillars
    vcp_info = detect_vcp_contractions(df_daily)
    pp_info = detect_pocket_pivots_and_distribution(df_daily)
    rs_alpha = detect_rs_new_high_ahead_of_price(df_weekly, df_spy_weekly, mansfield_df, df_daily)
    rs_alpha["rs_rating"] = int(rs_rating)
    climax_info = detect_climax_run_exhaustion(df_weekly, df_daily, stage_info)
    sector_info = evaluate_sector_confluence(ticker, stage_info["sub_stage"])
    triple_tf = evaluate_triple_timeframe_stage(df_daily, df_weekly, stage_info["sub_stage"])
    ur_info = detect_undercut_and_rally(df_daily)

    if fund_data is None:
        fund_data = get_cached_fundamentals(ticker, allow_fetch=True)
    accel_data = calculate_3qtr_acceleration(ticker, fund_data=fund_data)
    peg_info = detect_power_earnings_gap(df_daily)
    ad_info = calculate_vsa_and_ad_rating(df_daily)
    atr_extension = compute_atr_extension(df_daily, curr_price)

    canslim_info = evaluate_canslim_pillars(
        ticker, df_daily, stage_info, accel_data,
        fund_data=fund_data, market_regime=market_regime, rs_rating=rs_rating
    )
    if sibling_maps is None:
        sibling_maps = load_sibling_engine_maps()
    confluence = build_cross_engine_confluence(ticker, sector_info.get("sector_etf", "SPY"), curr_price, sibling_maps)

    synergy = build_synergy_verdict(stage_info, canslim_info, vcp_info, rs_alpha, climax_info, sector_info, triple_tf)
    playbook = build_trade_execution_playbook(
        curr_price, pivot_high, buy_zone_upper, stage_info["sub_stage"], stage_info["ma10_weekly"],
        ur_info, atr_extension=atr_extension, accel_data=accel_data
    )
    chart_bars = serialize_chart_data(df_weekly, mansfield_df, pivot_high, pp_info["pocket_pivot_dates"]) if include_chart else []

    trade_council = compute_trade_council_conviction(
        stage_info["stage_score"],
        canslim_info["total_canslim_score"],
        sector_info,
        triple_tf,
        vcp_info,
        ad_info,
        climax_info,
        confluence=confluence
    )

    avg_vol_50d = float(df_daily['Volume'].iloc[-50:].mean()) if len(df_daily) >= 50 else float(df_daily['Volume'].mean())

    return {
        "ticker": ticker.upper(),
        "current_price": round(curr_price, 2),
        "avg_vol_50d": int(avg_vol_50d),
        "rs_rating": int(rs_rating),
        "raw_rs_weighted": raw_rs,
        "base_count": int(base_count),
        "base_pattern_desc": base_pattern_desc,
        "base_ladder_desc": base_ladder_desc,
        "stage_info": stage_info,
        "vcp_info": vcp_info,
        "pp_info": pp_info,
        "rs_alpha": rs_alpha,
        "climax_info": climax_info,
        "sector_info": sector_info,
        "triple_tf": triple_tf,
        "ur_info": ur_info,
        "accel_data": accel_data,
        "peg_info": peg_info,
        "ad_info": ad_info,
        "atr_extension": atr_extension,
        "confluence": confluence,
        "canslim_info": canslim_info,
        "trade_council": trade_council,
        "synergy": synergy,
        "playbook": playbook,
        "chart_data": chart_bars,
        "updated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }


def apply_live_rth_overlay(payload):
    """Overlays latest live RTH snapshots & elapsed-time Projected RVOL from intraday_live.parquet in 1 DuckDB query."""
    if not isinstance(payload, dict) or not payload.get("stocks"):
        return payload
    live_path = os.path.join(DATA_DIR, 'intraday_live.parquet')
    if not os.path.exists(live_path):
        for s in payload.get("stocks", []):
            s.setdefault("live_rth", {"active": False, "live_pivot_state": "EOD"})
        payload["live_overlay_active"] = False
        return payload

    stocks = payload["stocks"]
    tickers = [s["ticker"] for s in stocks if s.get("ticker")]
    live_map = {}
    latest_ts = None
    elapsed_frac = 1.0
    try:
        import duckdb, pytz
        con = duckdb.connect()
        placeholders = ",".join(["?"] * len(tickers))
        rows = con.execute(f"""
            WITH max_dt AS (SELECT SUBSTR(MAX(Timestamp), 1, 10) AS sdate FROM '{live_path}'),
            today_bars AS (
                SELECT Ticker, Close, Volume, Timestamp,
                       ROW_NUMBER() OVER (PARTITION BY Ticker ORDER BY Timestamp DESC) AS rn
                FROM '{live_path}'
                WHERE SUBSTR(Timestamp, 1, 10) = (SELECT sdate FROM max_dt)
                  AND Ticker IN ({placeholders})
            )
            SELECT Ticker,
                   MAX(CASE WHEN rn = 1 THEN Close END) AS last_price,
                   SUM(Volume) AS cum_vol,
                   MAX(CASE WHEN rn = 1 THEN Timestamp END) AS last_ts
            FROM today_bars
            GROUP BY Ticker
        """, tickers).fetchall()
        con.close()

        for tk, lp, cv, lts in rows:
            if tk and lp is not None:
                live_map[str(tk).upper()] = (float(lp), float(cv or 0), str(lts or ""))
                if lts and (latest_ts is None or str(lts) > latest_ts):
                    latest_ts = str(lts)

        if latest_ts:
            try:
                dt_ts = pd.to_datetime(latest_ts)
                if dt_ts.tzinfo is None:
                    dt_ts = dt_ts.tz_localize('UTC')
                et_dt = dt_ts.tz_convert(pytz.timezone("America/New_York"))
                mins_since_open = (et_dt.hour * 60 + et_dt.minute) - (9 * 60 + 30)
                if 0 < mins_since_open < 390:
                    elapsed_frac = max(0.08, min(1.0, mins_since_open / 390.0))
            except Exception:
                elapsed_frac = 1.0
    except Exception as e:
        print(f"[Stage+CANSLIM] Live RTH overlay query warning: {e}")

    live_breakout_count = 0
    for s in stocks:
        tk = s.get("ticker", "")
        pb = s.get("playbook") or {}
        pivot = float(pb.get("pivot_buy_point") or s.get("current_price") or 0)
        avg_v50 = float(s.get("avg_vol_50d") or 1)

        if tk in live_map and pivot > 0:
            lp, cum_v, lts = live_map[tk]
            proj_rvol = round((cum_v / elapsed_frac) / max(1.0, avg_v50), 2) if cum_v > 0 else 1.0
            dist_pct = round(((lp - pivot) / pivot) * 100.0, 2)
            if 0.0 <= dist_pct <= 5.0 and proj_rvol >= 1.25:
                state = "LIVE_BREAKOUT"
                live_breakout_count += 1
            elif -2.5 <= dist_pct < 0.0:
                state = "APPROACHING_PIVOT"
            elif dist_pct > 5.0:
                state = "EXTENDED_LIVE"
            else:
                state = "BELOW_PIVOT"

            s["live_rth"] = {
                "active": True,
                "live_price": round(lp, 2),
                "projected_rvol": proj_rvol,
                "live_dist_to_pivot_pct": dist_pct,
                "live_pivot_state": state,
                "live_timestamp": lts
            }
        else:
            s["live_rth"] = {"active": False, "live_pivot_state": "EOD"}

    payload["live_overlay_active"] = bool(len(live_map) > 0)
    payload["live_timestamp"] = latest_ts
    if isinstance(payload.get("alpha_counts"), dict):
        payload["alpha_counts"]["live_breakouts"] = int(live_breakout_count)
    return payload


def build_action_desk(stocks, market_regime):
    """Creates Executive Action Desk top setup buckets from scanned universe."""
    def _card(s):
        st = s.get("stage_info") or {}
        pb = s.get("playbook") or {}
        tc = s.get("trade_council") or {}
        cs = s.get("canslim_info") or {}
        lr = s.get("live_rth") or {}
        ae = s.get("atr_extension") or {}
        cf = s.get("confluence") or {}
        ac = s.get("accel_data") or {}
        return {
            "ticker": s.get("ticker"),
            "price": lr.get("live_price") if lr.get("active") else s.get("current_price"),
            "sub_stage": st.get("sub_stage"),
            "transition": (st.get("stage_transition") or {}).get("transition_label"),
            "conviction": tc.get("master_conviction_score"),
            "tier": tc.get("tier"),
            "canslim_grade": cs.get("canslim_grade"),
            "rs_rating": s.get("rs_rating"),
            "pivot": pb.get("pivot_buy_point"),
            "status_tag": pb.get("status_tag"),
            "atr_state": ae.get("extension_state"),
            "aligned_engines": cf.get("aligned_engines", 0),
            "earnings_risk": bool(ac.get("earnings_risk_flag")),
            "live_state": lr.get("live_pivot_state"),
            "projected_rvol": lr.get("projected_rvol")
        }

    fresh_breakouts = [
        _card(s) for s in stocks
        if (
            s.get("stage_info", {}).get("sub_stage") == "2A"
            or s.get("stage_info", {}).get("stage_transition", {}).get("is_fresh_ignition")
            or s.get("live_rth", {}).get("live_pivot_state") == "LIVE_BREAKOUT"
        )
        and s.get("canslim_info", {}).get("canslim_grade") in ("A+", "A", "B")
        and s.get("atr_extension", {}).get("extension_state") != "OVEREXTENDED"
        and not s.get("accel_data", {}).get("earnings_risk_flag")
    ][:5]

    imminent_coils = [
        _card(s) for s in stocks
        if (
            s.get("stage_info", {}).get("sub_stage") in ("1C", "2B")
            and (
                s.get("vcp_info", {}).get("is_vcp")
                or s.get("vcp_info", {}).get("is_forming")
                or s.get("ur_info", {}).get("has_ur_setup")
                or s.get("rs_alpha", {}).get("rs_new_high_ahead")
            )
        )
        and abs(((s.get("current_price", 1) - s.get("playbook", {}).get("pivot_buy_point", 1)) / max(0.01, s.get("playbook", {}).get("pivot_buy_point", 1))) * 100.0) <= 8.0
    ][:5]

    multi_engine_leaders = [
        _card(s) for s in stocks
        if s.get("confluence", {}).get("is_multi_engine_a_plus")
        and s.get("stage_info", {}).get("sub_stage", "").startswith(("1C", "2"))
    ][:5]

    exit_warnings = [
        _card(s) for s in stocks
        if s.get("climax_info", {}).get("is_climax_risk")
        or s.get("pp_info", {}).get("distribution_days_25d", 0) >= 5
        or s.get("stage_info", {}).get("stage_transition", {}).get("is_topping_warning")
        or s.get("atr_extension", {}).get("extension_state") == "OVEREXTENDED"
    ][:5]

    return {
        "market_regime": market_regime,
        "fresh_breakouts": fresh_breakouts,
        "imminent_coils": imminent_coils,
        "multi_engine_leaders": multi_engine_leaders,
        "exit_warnings": exit_warnings
    }


def get_detailed_stage_canslim(ticker):
    # Seed RS distribution cache if empty so single-stock analysis gets real cross-sectional RS 1-99
    if not _RS_DIST_MEM:
        for p in (CACHE_FILE_LIQUID, CACHE_FILE):
            if os.path.exists(p):
                try:
                    cached = json.load(open(p))
                    vals = sorted(float(s["raw_rs_weighted"]) for s in (cached.get("stocks") or []) if s.get("raw_rs_weighted") is not None)
                    if vals:
                        _RS_DIST_MEM[:] = vals
                        break
                except Exception:
                    pass

    spy_daily = fetch_ohlcv("SPY", period="5y")
    qqq_daily = fetch_ohlcv("QQQ", period="5y")
    spy_weekly = compute_weekly_bars(spy_daily) if spy_daily is not None else get_spy_weekly()
    market_regime = compute_market_direction_regime(spy_daily, qqq_daily)

    result = analyze_single_stock(
        ticker,
        df_spy_weekly=spy_weekly,
        include_chart=True,
        market_regime=market_regime,
        sibling_maps=load_sibling_engine_maps()
    )
    if result is None:
        return {"error": f"Unable to generate Stage + CANSLIM analysis for {ticker}"}
    _save_fundamentals_disk()
    tmp = apply_live_rth_overlay({"stocks": [result]})
    return _sanitize_json(tmp["stocks"][0])


def run_stage_canslim_screener(force_refresh=False, scope="liquid", apply_live=True):
    scope_norm = "core38" if str(scope).lower().strip() in ("core38", "core", "legacy") else "liquid"
    target_cache = CACHE_FILE_CORE38 if scope_norm == "core38" else CACHE_FILE_LIQUID

    if not force_refresh and os.path.exists(target_cache):
        try:
            mtime = os.path.getmtime(target_cache)
            if (time.time() - mtime) < CACHE_TTL_SECONDS:
                with open(target_cache, 'r') as f:
                    cached_payload = json.load(f)
                if apply_live:
                    cached_payload = apply_live_rth_overlay(cached_payload)
                return _sanitize_json(cached_payload)
        except Exception:
            pass

    t0 = time.time()
    universe = list(STAGE_CANSLIM_UNIVERSE) if scope_norm == "core38" else get_liquid_growth_universe(max_tickers=250)
    print(f"[Stage+CANSLIM v3.5] Running 9.9/10 Scan ({scope_norm}, {len(universe)} tickers)...")

    sector_etfs = [
        "SPY", "QQQ", "IWM", "XLK", "SMH", "IGV", "XLF", "XLE", "XLI", "XLY",
        "XLP", "XLU", "XLV", "XLB", "XLC", "XLRE", "XBI", "FINX", "ITA", "XHB",
        "XME", "KRE", "CIBR", "GDX", "URA", "BOTZ", "CLOU", "IYT", "ITB", "XAR", "NLR"
    ]
    batch_dfs = _batch_load_ohlcv_from_parquet(list(set(universe + sector_etfs)))

    df_spy_daily = batch_dfs.get("SPY")
    if df_spy_daily is None:
        df_spy_daily = fetch_ohlcv("SPY", period="5y")
    df_qqq_daily = batch_dfs.get("QQQ")
    if df_qqq_daily is None:
        df_qqq_daily = fetch_ohlcv("QQQ", period="5y")
    spy_weekly = compute_weekly_bars(df_spy_daily) if df_spy_daily is not None else get_spy_weekly()

    # Pre-warm Sector Cache from batch_dfs
    for etf in sector_etfs:
        if etf in batch_dfs and batch_dfs[etf] is not None:
            _SECTOR_CACHE[etf] = (batch_dfs[etf], compute_weekly_bars(batch_dfs[etf]))

    # Compute true Market Direction Regime (O'Neil M)
    prelim_regime = compute_market_direction_regime(df_spy_daily, df_qqq_daily)

    # Pre-warm persistent fundamentals & earnings cache (skip if all 24h cached -> 0.00s)
    warm_fundamentals_cache(universe, max_workers=12)
    sibling_maps = load_sibling_engine_maps()

    # Pass 1: Compute cross-sectional weighted RS scores across entire universe for true 1-99 IBD RS Rating
    raw_rs_map = {}
    for sym in universe:
        df_d = batch_dfs.get(sym)
        if df_d is not None:
            r = compute_weighted_rs_raw(df_d)
            if r is not None:
                raw_rs_map[sym] = r

    sorted_rs = sorted(raw_rs_map.items(), key=lambda x: x[1])
    _RS_DIST_MEM[:] = [v for _, v in sorted_rs]
    rs_rating_map = {}
    n_rs = max(1, len(sorted_rs))
    for idx, (sym, _) in enumerate(sorted_rs):
        rs_rating_map[sym] = max(1, min(99, int(round((idx / max(1, n_rs - 1)) * 98)) + 1))

    stocks = []
    def _worker(sym):
        df_d = batch_dfs.get(sym)
        f_rec = get_cached_fundamentals(sym, allow_fetch=False)
        return analyze_single_stock(
            sym,
            df_spy_weekly=spy_weekly,
            df_daily=df_d,
            include_chart=False,
            fund_data=f_rec,
            market_regime=prelim_regime,
            rs_rating=rs_rating_map.get(sym),
            sibling_maps=sibling_maps
        )

    with ThreadPoolExecutor(max_workers=8) as executor:
        futures = {executor.submit(_worker, sym): sym for sym in universe}
        for future in futures:
            try:
                res = future.result()
                if res is not None:
                    stocks.append(res)
            except Exception as e:
                print(f"Error analyzing {futures[future]}: {e}")

    stocks.sort(key=lambda s: s["trade_council"]["master_conviction_score"], reverse=True)

    breadth_counts = {
        "Stage 1 (Basing)": sum(1 for s in stocks if s["stage_info"]["sub_stage"].startswith("1")),
        "Stage 2 (Advancing)": sum(1 for s in stocks if s["stage_info"]["sub_stage"].startswith("2")),
        "Stage 3 (Topping)": sum(1 for s in stocks if s["stage_info"]["sub_stage"].startswith("3")),
        "Stage 4 (Declining)": sum(1 for s in stocks if s["stage_info"]["sub_stage"].startswith("4"))
    }
    total_stocks = len(stocks)
    stage_2_pct = round((breadth_counts["Stage 2 (Advancing)"] / total_stocks) * 100, 1) if total_stocks > 0 else 0
    market_regime = compute_market_direction_regime(df_spy_daily, df_qqq_daily, stage_2_breadth_pct=stage_2_pct)

    screener_payload = {
        "status": "success",
        "scope": scope_norm,
        "scan_duration_sec": round(time.time() - t0, 2),
        "total_screened": int(total_stocks),
        "stage_2_breadth_pct": float(stage_2_pct),
        "market_stage_posture": "Stage 2 Bullish Expansion" if stage_2_pct >= 50 else ("Stage 3 Distribution Risk" if stage_2_pct >= 30 else "Stage 4 Defensive Regime"),
        "market_regime": market_regime,
        "stage_distribution": breadth_counts,
        "alpha_counts": {
            "triple_green": sum(1 for s in stocks if s["triple_tf"]["is_triple_green"]),
            "sector_tailwind": sum(1 for s in stocks if s["sector_info"]["has_sector_tailwind"]),
            "ur_shakeouts": sum(1 for s in stocks if s["ur_info"]["has_ur_setup"]),
            "rs_new_high_ahead": sum(1 for s in stocks if s["rs_alpha"]["rs_new_high_ahead"]),
            "vcp_coils": sum(1 for s in stocks if s["vcp_info"]["is_vcp"]),
            "forming_vcp": sum(1 for s in stocks if s["vcp_info"]["is_forming"]),
            "pocket_pivots": sum(1 for s in stocks if s["pp_info"]["has_recent_pocket_pivot"]),
            "eps_acceleration": sum(1 for s in stocks if s["accel_data"]["is_dual_accelerating"]),
            "climax_risk": sum(1 for s in stocks if s["climax_info"]["is_climax_risk"]),
            "multi_engine_a_plus": sum(1 for s in stocks if s.get("confluence", {}).get("is_multi_engine_a_plus")),
            "fresh_ignition": sum(1 for s in stocks if s["stage_info"].get("stage_transition", {}).get("is_fresh_ignition")),
            "live_breakouts": 0,
            "earnings_warning": sum(1 for s in stocks if s.get("accel_data", {}).get("earnings_risk_flag")),
            "overextended": sum(1 for s in stocks if s.get("atr_extension", {}).get("extension_state") == "OVEREXTENDED")
        },
        "stocks": stocks,
        "last_updated": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }

    if apply_live:
        screener_payload = apply_live_rth_overlay(screener_payload)
    screener_payload["action_desk"] = build_action_desk(stocks, market_regime)
    screener_payload = _sanitize_json(screener_payload)

    try:
        with _CACHE_LOCK:
            with open(target_cache, 'w') as f:
                json.dump(screener_payload, f)
            if scope_norm == "liquid":
                with open(CACHE_FILE, 'w') as f:
                    json.dump(screener_payload, f)
    except Exception as e:
        print(f"Error caching Stage+CANSLIM results: {e}")

    print(f"[Stage+CANSLIM v3.5] Done in {screener_payload['scan_duration_sec']}s ({total_stocks} stocks, Stage2={stage_2_pct}%).")
    return screener_payload


def compute_sector_stage_rotation(lookback_bars=10, mode="stage", force_refresh=False):
    """
    Computes Stan Weinstein 4-Quadrant Sector Stage Rotation Matrix with Movement Arcs (Head & Tail).
    
    Quadrants:
      Quadrant I (Top-Right): Stage 2 (Advancing / Markup)   - Price > 30W-SMA, Accelerating Slope (+X, +Y)
      Quadrant II (Bottom-Right): Stage 3 (Distribution / Topping) - Price > 30W-SMA, Decelerating/Rolling Slope (+X, -Y)
      Quadrant III (Bottom-Left): Stage 4 (Declining / Markdown) - Price < 30W-SMA, Negative Slope (-X, -Y)
      Quadrant IV (Top-Left): Stage 1 (Accumulation / Basing)  - Price < 30W-SMA, Curling Positive Slope (-X, +Y)
      
    Movement Arcs:
      - Head: Latest bar coordinate (X, Y) with directional angle, velocity, and current Stage.
      - Tail: Trail of historical coordinates over past N bars (oldest -> newest), showing exact rotation path.
    """
    sectors_config = [
        # --- Core Sector Spiders (Macro) ---
        {"ticker": "XLK", "name": "Technology", "category": "Sectors", "theme": "Macro Tech", "theme_id": "SECTORS", "color": "#38bdf8"},
        {"ticker": "SMH", "name": "Semiconductors", "category": "Sectors", "theme": "Semiconductors", "theme_id": "SECTORS", "color": "#06b6d4"},
        {"ticker": "XLF", "name": "Financials", "category": "Sectors", "theme": "Financials", "theme_id": "SECTORS", "color": "#60a5fa"},
        {"ticker": "XLE", "name": "Energy", "category": "Sectors", "theme": "Energy", "theme_id": "SECTORS", "color": "#f59e0b"},
        {"ticker": "XLI", "name": "Industrials", "category": "Sectors", "theme": "Industrials", "theme_id": "SECTORS", "color": "#f97316"},
        {"ticker": "XLY", "name": "Consumer Discretionary", "category": "Sectors", "theme": "Discretionary", "theme_id": "SECTORS", "color": "#ec4899"},
        {"ticker": "XLP", "name": "Consumer Staples", "category": "Sectors", "theme": "Staples", "theme_id": "SECTORS", "color": "#10b981"},
        {"ticker": "XLU", "name": "Utilities", "category": "Sectors", "theme": "Utilities", "theme_id": "SECTORS", "color": "#a855f7"},
        {"ticker": "XLV", "name": "Health Care", "category": "Sectors", "theme": "Health Care", "theme_id": "SECTORS", "color": "#14b8a6"},
        {"ticker": "XLB", "name": "Materials", "category": "Sectors", "theme": "Materials", "theme_id": "SECTORS", "color": "#eab308"},
        {"ticker": "XLC", "name": "Communication Services", "category": "Sectors", "theme": "Communications", "theme_id": "SECTORS", "color": "#818cf8"},
        {"ticker": "XLRE", "name": "Real Estate", "category": "Sectors", "theme": "Real Estate", "theme_id": "SECTORS", "color": "#fb7185"},

        # --- Thematic: Quantum Computing & Advanced Tech ---
        {"ticker": "QTUM", "name": "Quantum Computing & ML", "category": "Thematic", "theme": "Quantum Computing", "theme_id": "QUANTUM", "color": "#8b5cf6"},

        # --- Thematic: Cybersecurity ---
        {"ticker": "CIBR", "name": "Cybersecurity First Trust", "category": "Thematic", "theme": "Cybersecurity", "theme_id": "CYBERSECURITY", "color": "#06b6d4"},
        {"ticker": "BUG", "name": "Cybersecurity Global X", "category": "Thematic", "theme": "Cybersecurity", "theme_id": "CYBERSECURITY", "color": "#0ea5e9"},
        {"ticker": "HACK", "name": "Cybersecurity Amplify", "category": "Thematic", "theme": "Cybersecurity", "theme_id": "CYBERSECURITY", "color": "#38bdf8"},

        # --- Thematic: Transportation & Logistics ---
        {"ticker": "IYT", "name": "Transportation iShares", "category": "Thematic", "theme": "Transportation", "theme_id": "TRANSPORT", "color": "#f59e0b"},
        {"ticker": "XTN", "name": "Transportation SPDR", "category": "Thematic", "theme": "Transportation", "theme_id": "TRANSPORT", "color": "#d97706"},

        # --- Thematic: AI & Robotics ---
        {"ticker": "BOTZ", "name": "Robotics & AI Global X", "category": "Thematic", "theme": "AI & Robotics", "theme_id": "AI_ROBOTICS", "color": "#a855f7"},
        {"ticker": "ROBO", "name": "Robotics & Automation Global", "category": "Thematic", "theme": "AI & Robotics", "theme_id": "AI_ROBOTICS", "color": "#c084fc"},

        # --- Thematic: Cloud Software & SaaS ---
        {"ticker": "IGV", "name": "Expanded Tech-Software", "category": "Thematic", "theme": "Software & Cloud", "theme_id": "SOFTWARE", "color": "#3b82f6"},
        {"ticker": "CLOU", "name": "Cloud Computing Global X", "category": "Thematic", "theme": "Software & Cloud", "theme_id": "SOFTWARE", "color": "#60a5fa"},

        # --- Thematic: Biotech & Genomics ---
        {"ticker": "XBI", "name": "Biotech SPDR S&P", "category": "Thematic", "theme": "Biotech", "theme_id": "BIOTECH", "color": "#ec4899"},
        {"ticker": "IBB", "name": "Biotechnology iShares", "category": "Thematic", "theme": "Biotech", "theme_id": "BIOTECH", "color": "#f43f5e"},

        # --- Thematic: Nuclear & Clean Energy / Uranium ---
        {"ticker": "URA", "name": "Uranium Global X", "category": "Thematic", "theme": "Nuclear & Uranium", "theme_id": "NUCLEAR", "color": "#84cc16"},
        {"ticker": "NLR", "name": "Uranium & Nuclear VanEck", "category": "Thematic", "theme": "Nuclear & Uranium", "theme_id": "NUCLEAR", "color": "#a3e635"},

        # --- Thematic: Aerospace & Defense ---
        {"ticker": "ITA", "name": "Aerospace & Defense iShares", "category": "Thematic", "theme": "Defense", "theme_id": "DEFENSE", "color": "#64748b"},
        {"ticker": "XAR", "name": "Aerospace & Defense SPDR", "category": "Thematic", "theme": "Defense", "theme_id": "DEFENSE", "color": "#94a3b8"},

        # --- Thematic: Housing & Homebuilders ---
        {"ticker": "XHB", "name": "Homebuilders SPDR", "category": "Thematic", "theme": "Housing", "theme_id": "HOUSING", "color": "#10b981"},
        {"ticker": "ITB", "name": "Home Construction iShares", "category": "Thematic", "theme": "Housing", "theme_id": "HOUSING", "color": "#059669"},

        # --- Thematic: Regional Banking ---
        {"ticker": "KRE", "name": "Regional Banking SPDR", "category": "Thematic", "theme": "Regional Banks", "theme_id": "REGIONAL_BANKS", "color": "#0284c7"},

        # --- Thematic: Metals & Mining / Gold ---
        {"ticker": "XME", "name": "Metals & Mining SPDR", "category": "Thematic", "theme": "Metals & Mining", "theme_id": "METALS", "color": "#eab308"},
        {"ticker": "GDX", "name": "Gold Miners VanEck", "category": "Thematic", "theme": "Gold Miners", "theme_id": "METALS", "color": "#fbbf24"},

        # --- Core Benchmarks ---
        {"ticker": "QQQ", "name": "Nasdaq 100", "category": "Benchmark", "theme": "Broad Benchmark", "theme_id": "BENCHMARK", "color": "#c084fc"},
        {"ticker": "IWM", "name": "Russell 2000", "category": "Benchmark", "theme": "Small-Cap Benchmark", "theme_id": "BENCHMARK", "color": "#f43f5e"},
        {"ticker": "SPY", "name": "S&P 500 Benchmark", "category": "Benchmark", "theme": "Large-Cap Benchmark", "theme_id": "BENCHMARK", "color": "#94a3b8"}
    ]

    spy_w = get_spy_weekly()

    def get_quadrant(x, y):
        if x >= 0 and y >= 0:
            return {"id": 2, "name": "Stage 2: Advancing / Markup", "short": "Stage 2", "phase": "Advancing", "color": "#10b981"}
        elif x >= 0 and y < 0:
            return {"id": 3, "name": "Stage 3: Distribution / Topping", "short": "Stage 3", "phase": "Topping", "color": "#ec4899"}
        elif x < 0 and y < 0:
            return {"id": 4, "name": "Stage 4: Declining / Markdown", "short": "Stage 4", "phase": "Declining", "color": "#ef4444"}
        else:
            return {"id": 1, "name": "Stage 1: Accumulation / Basing", "short": "Stage 1", "phase": "Basing", "color": "#8b5cf6"}

    try:
        lookback_bars = int(lookback_bars)
    except Exception:
        lookback_bars = 10
    lookback_bars = max(3, min(25, lookback_bars))

    etf_results = []
    all_x = []
    all_y = []

    for item in sectors_config:
        sym = item["ticker"]
        df_d = fetch_ohlcv(sym)
        if df_d is None or len(df_d) < 60:
            continue
        w = compute_weekly_bars(df_d)
        if w is None or len(w) < 35:
            continue
        rs_df = compute_mansfield_rs(w, spy_w)
        w["MA30"] = w["Close"].rolling(30).mean()
        w["MA10"] = w["Close"].rolling(10).mean()

        stage_details = classify_12_substages(w, rs_df, df_d)

        trail = []
        start_idx = max(30, len(w) - lookback_bars)
        for idx in range(start_idx, len(w)):
            sub_w = w.iloc[:idx+1]
            c = float(sub_w["Close"].iloc[-1])
            ma30 = float(sub_w["MA30"].iloc[-1]) if pd.notna(sub_w["MA30"].iloc[-1]) else c
            ma10 = float(sub_w["MA10"].iloc[-1]) if pd.notna(sub_w["MA10"].iloc[-1]) else c
            dist_ma30 = ((c - ma30) / ma30) * 100 if ma30 > 0 else 0.0

            prev_ma30 = float(sub_w["MA30"].iloc[-5]) if len(sub_w) >= 5 and pd.notna(sub_w["MA30"].iloc[-5]) else ma30
            ma30_slope = ((ma30 - prev_ma30) / prev_ma30) * 100 if prev_ma30 > 0 else 0.0

            rs_val = float(rs_df["Mansfield_RS"].iloc[idx]) if rs_df is not None and idx < len(rs_df) and pd.notna(rs_df["Mansfield_RS"].iloc[idx]) else 0.0
            prev_rs = float(rs_df["Mansfield_RS"].iloc[idx-4]) if rs_df is not None and 0 <= (idx-4) < len(rs_df) and pd.notna(rs_df["Mansfield_RS"].iloc[idx-4]) else rs_val
            rs_slope = rs_val - prev_rs

            if mode == "rrg":
                x = round(rs_val, 2)
                y = round(rs_slope * 2.0, 2)
            else:
                x = round(dist_ma30, 2)
                y = round(ma30_slope * 1.5 + rs_slope * 0.5, 2)

            q = get_quadrant(x, y)
            dt_val = sub_w["Date"].iloc[-1]
            d_str = dt_val.strftime("%Y-%m-%d") if hasattr(dt_val, "strftime") else str(dt_val)[:10]

            trail.append({
                "date": d_str,
                "close": round(c, 2),
                "x": x,
                "y": y,
                "dist_ma30_pct": round(dist_ma30, 2),
                "ma30_slope_pct": round(ma30_slope, 2),
                "mansfield_rs": round(rs_val, 2),
                "quadrant_id": q["id"],
                "quadrant_name": q["short"]
            })
            all_x.append(x)
            all_y.append(y)

        if not trail:
            continue

        head = trail[-1]
        tail_start = trail[0]
        prev_pt = trail[-2] if len(trail) >= 2 else trail[0]

        dx = round(head["x"] - prev_pt["x"], 2)
        dy = round(head["y"] - prev_pt["y"], 2)
        trail_dx = round(head["x"] - tail_start["x"], 2)
        trail_dy = round(head["y"] - tail_start["y"], 2)

        velocity = round(math.sqrt(dx**2 + dy**2), 2)
        trail_velocity = round(math.sqrt(trail_dx**2 + trail_dy**2), 2)
        angle = round(math.atan2(dy, dx) * 180.0 / math.pi, 1)

        # Direction heading text
        if -22.5 <= angle <= 22.5:
            heading_desc = "East (Expanding Right)"
            heading_arrow = "➔"
        elif 22.5 < angle <= 67.5:
            heading_desc = "North-East (Expanding Markup)"
            heading_arrow = "↗"
        elif 67.5 < angle <= 112.5:
            heading_desc = "North (Accelerating Upward)"
            heading_arrow = "↑"
        elif 112.5 < angle <= 157.5:
            heading_desc = "North-West (Basing Recovery)"
            heading_arrow = "↖"
        elif angle > 157.5 or angle <= -157.5:
            heading_desc = "West (Decelerating Left)"
            heading_arrow = "⬅"
        elif -157.5 < angle <= -112.5:
            heading_desc = "South-West (Markdown Degradation)"
            heading_arrow = "↙"
        elif -112.5 < angle <= -67.5:
            heading_desc = "South (Rapid Deterioration)"
            heading_arrow = "↓"
        else:
            heading_desc = "South-East (Churning Distribution)"
            heading_arrow = "↘"

        current_q = get_quadrant(head["x"], head["y"])
        start_q = get_quadrant(tail_start["x"], tail_start["y"])

        # Determine target transition stage
        if start_q["id"] != current_q["id"]:
            transition_path = f"{start_q['short']} ➔ {current_q['short']}"
            target_stage = current_q["short"]
            is_transitioning = True
        else:
            if current_q["id"] == 1:
                target_stage = "Stage 2" if dy > 0 and dx > 0 else "Stage 1"
                transition_path = "Stage 1 ➔ Approaching Stage 2 (Ignition)" if dy > 0 else "Consolidating in Stage 1 Base"
                is_transitioning = (dy > 0)
            elif current_q["id"] == 2:
                target_stage = "Stage 3" if dy < 0 else "Stage 2"
                transition_path = "Stage 2 ➔ Weakening toward Stage 3" if dy < 0 else "Expanding inside Stage 2 Markup"
                is_transitioning = (dy < 0)
            elif current_q["id"] == 3:
                target_stage = "Stage 4" if dx < 0 else "Stage 3"
                transition_path = "Stage 3 ➔ Rolling toward Stage 4" if dx < 0 else "Distribution Churning in Stage 3"
                is_transitioning = (dx < 0)
            else: # Stage 4
                target_stage = "Stage 1" if dy > 0 else "Stage 4"
                transition_path = "Stage 4 ➔ Bottoming toward Stage 1" if dy > 0 else "Persistent Stage 4 Markdown"
                is_transitioning = (dy > 0)

        # Status badge
        if current_q["id"] == 2:
            badge = "EXPANDING LEADER" if dy >= 0 else "LATE STAGE 2"
        elif current_q["id"] == 1:
            badge = "PRE-BREAKOUT" if dy > 0 else "BASING"
        elif current_q["id"] == 3:
            badge = "TOPPING RISK"
        else:
            badge = "MARKDOWN AVOID"

        etf_results.append({
            "ticker": sym,
            "name": item["name"],
            "category": item["category"],
            "theme": item.get("theme", item["category"]),
            "theme_id": item.get("theme_id", "ALL"),
            "color": item["color"],
            "current_price": head["close"],
            "sub_stage": stage_details.get("sub_stage", "N/A"),
            "sub_stage_name": stage_details.get("sub_stage_name", "N/A"),
            "stage_category": stage_details.get("stage_category", "N/A"),
            "action_directive": stage_details.get("action_directive", ""),
            "dist_ma30_pct": head["dist_ma30_pct"],
            "ma30_slope_pct": head["ma30_slope_pct"],
            "mansfield_rs": head["mansfield_rs"],
            "current_quadrant": current_q["id"],
            "current_quadrant_name": current_q["name"],
            "current_quadrant_short": current_q["short"],
            "current_phase": current_q["phase"],
            "quadrant_color": current_q["color"],
            "origin_quadrant": start_q["id"],
            "origin_quadrant_short": start_q["short"],
            "target_stage": target_stage,
            "transition_path": transition_path,
            "is_transitioning": is_transitioning,
            "transition_badge": badge,
            "velocity": velocity,
            "trail_velocity": trail_velocity,
            "heading_degrees": angle,
            "heading_desc": heading_desc,
            "heading_arrow": heading_arrow,
            "head": head,
            "tail_start": tail_start,
            "tail": trail
        })

    # Sort etfs: Leaders (Stage 2) first, then Stage 1 (Improving), etc.
    quadrant_order = {2: 1, 1: 2, 3: 3, 4: 4}
    etf_results.sort(key=lambda item: (quadrant_order.get(item["current_quadrant"], 5), -item["velocity"]))

    # Symmetrical grid bounds
    max_abs_x = max([abs(v) for v in all_x] + [12.0]) * 1.15
    max_abs_y = max([abs(v) for v in all_y] + [8.0]) * 1.15

    # Groupings
    stage_1_etfs = [e["ticker"] for e in etf_results if e["current_quadrant"] == 1]
    stage_2_etfs = [e["ticker"] for e in etf_results if e["current_quadrant"] == 2]
    stage_3_etfs = [e["ticker"] for e in etf_results if e["current_quadrant"] == 3]
    stage_4_etfs = [e["ticker"] for e in etf_results if e["current_quadrant"] == 4]

    entering_stage_2 = [e["ticker"] for e in etf_results if e["target_stage"] == "Stage 2" or e["transition_badge"] in ("PRE-BREAKOUT", "EXPANDING LEADER")]
    entering_stage_3 = [e["ticker"] for e in etf_results if e["target_stage"] == "Stage 3" or e["transition_badge"] in ("TOPPING RISK", "LATE STAGE 2")]
    entering_stage_4 = [e["ticker"] for e in etf_results if e["target_stage"] == "Stage 4" or e["transition_badge"] == "MARKDOWN AVOID"]
    entering_stage_1 = [e["ticker"] for e in etf_results if e["target_stage"] == "Stage 1" or e["transition_badge"] in ("BASING", "IMPROVING")]

    available_themes = [
        {"id": "ALL", "label": "All ETFs & Themes", "count": len(etf_results)},
        {"id": "SECTORS", "label": "Core Sectors", "count": len([e for e in etf_results if e.get("category") == "Sectors"])},
        {"id": "THEMATIC", "label": "All Thematics", "count": len([e for e in etf_results if e.get("category") == "Thematic"])},
        {"id": "QUANTUM", "label": "Quantum", "count": len([e for e in etf_results if e.get("theme_id") == "QUANTUM"])},
        {"id": "CYBERSECURITY", "label": "Cybersecurity", "count": len([e for e in etf_results if e.get("theme_id") == "CYBERSECURITY"])},
        {"id": "TRANSPORT", "label": "Transportation", "count": len([e for e in etf_results if e.get("theme_id") == "TRANSPORT"])},
        {"id": "AI_ROBOTICS", "label": "AI & Robotics", "count": len([e for e in etf_results if e.get("theme_id") == "AI_ROBOTICS"])},
        {"id": "SOFTWARE", "label": "Cloud & Software", "count": len([e for e in etf_results if e.get("theme_id") == "SOFTWARE"])},
        {"id": "BIOTECH", "label": "Biotech", "count": len([e for e in etf_results if e.get("theme_id") == "BIOTECH"])},
        {"id": "NUCLEAR", "label": "Nuclear & Uranium", "count": len([e for e in etf_results if e.get("theme_id") == "NUCLEAR"])},
        {"id": "DEFENSE", "label": "Aerospace & Defense", "count": len([e for e in etf_results if e.get("theme_id") == "DEFENSE"])},
        {"id": "HOUSING", "label": "Homebuilders", "count": len([e for e in etf_results if e.get("theme_id") == "HOUSING"])},
        {"id": "REGIONAL_BANKS", "label": "Regional Banks", "count": len([e for e in etf_results if e.get("theme_id") == "REGIONAL_BANKS"])},
        {"id": "METALS", "label": "Metals & Gold", "count": len([e for e in etf_results if e.get("theme_id") == "METALS"])},
        {"id": "BENCHMARK", "label": "Benchmarks", "count": len([e for e in etf_results if e.get("category") == "Benchmark"])}
    ]

    return {
        "status": "success",
        "lookback_bars": lookback_bars,
        "mode": mode,
        "x_axis_label": "Price Distance to 30-Week SMA (%)" if mode == "stage" else "Mansfield Relative Strength Ratio vs SPY",
        "y_axis_label": "Stage Velocity & Rotational Momentum (%)" if mode == "stage" else "Relative Strength Momentum (ROC %)",
        "bounds": {
            "x_min": -round(max_abs_x, 1),
            "x_max": round(max_abs_x, 1),
            "y_min": -round(max_abs_y, 1),
            "y_max": round(max_abs_y, 1),
            "max_abs_x": round(max_abs_x, 1),
            "max_abs_y": round(max_abs_y, 1)
        },
        "quadrant_counts": {
            "stage_1_basing": len(stage_1_etfs),
            "stage_2_advancing": len(stage_2_etfs),
            "stage_3_topping": len(stage_3_etfs),
            "stage_4_declining": len(stage_4_etfs),
            "total": len(etf_results)
        },
        "stage_transitions": {
            "entering_stage_2": entering_stage_2,
            "entering_stage_3": entering_stage_3,
            "entering_stage_4": entering_stage_4,
            "entering_stage_1": entering_stage_1
        },
        "available_themes": available_themes,
        "sector_etfs": etf_results,
        "last_updated": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }

ETF_CONSTITUENTS_MAP = {
    # Quantum Computing & Advanced ML
    "QTUM": ["RGTI", "QBTS", "IONQ", "IBM", "HON", "GOOGL", "MSFT", "NVDA", "AMAT", "KEYS"],
    
    # Cybersecurity
    "CIBR": ["CRWD", "PANW", "FTNT", "NET", "CHKP", "ZS", "OKTA", "GEN", "QLYS", "RPD"],
    "BUG": ["PANW", "CRWD", "FTNT", "NET", "CHKP", "ZS", "OKTA", "QLYS", "RPD", "TENB"],
    "HACK": ["CRWD", "PANW", "FTNT", "NET", "CHKP", "ZS", "CSCO", "AKAM", "VRNS", "GEN"],
    
    # Transportation & Logistics
    "IYT": ["UNP", "UPS", "UBER", "FDX", "CSX", "NSC", "DAL", "UAL", "ODFL", "LUV"],
    "XTN": ["ODFL", "SAIA", "XPO", "JBHT", "KNX", "LSTR", "EXPD", "CHRW", "LUV", "DAL"],
    
    # AI & Robotics
    "BOTZ": ["NVDA", "ISRG", "PATH", "SYM", "UPST", "TER", "ROK", "OMCL", "ABB"],
    "ROBO": ["ISRG", "NVDA", "TER", "CGNX", "IPGP", "ROK", "SYM", "PATH", "AZPN"],
    
    # Cloud Software & SaaS
    "IGV": ["MSFT", "CRM", "ORCL", "ADBE", "INTU", "NOW", "PLTR", "PANW", "WDAY", "SNOW"],
    "CLOU": ["NET", "DDOG", "ZS", "TWLO", "MDB", "CRWD", "OKTA", "BOX", "DBX", "DOCU"],
    
    # Biotechnology & Genomics
    "XBI": ["VRTX", "REGN", "AMGN", "GILD", "BIIB", "MRNA", "ILMN", "ALNY", "INCY", "BMRN"],
    "IBB": ["VRTX", "REGN", "AMGN", "GILD", "BIIB", "MRNA", "ILMN", "ALNY", "INCY", "ARGX"],
    
    # Uranium & Nuclear Clean Energy
    "URA": ["CCJ", "NXE", "DNN", "UEC", "UUUU", "EU", "LEU", "OKLO", "SMR", "BWXT"],
    "NLR": ["CEG", "VST", "CCJ", "DUK", "SO", "ETR", "PEG", "OKLO", "SMR", "LEU"],
    
    # Aerospace & Defense
    "ITA": ["RTX", "BA", "LMT", "GE", "NOC", "GD", "TDG", "LHX", "AXON", "HWM"],
    "XAR": ["AXON", "HWM", "TDG", "HEI", "KTOS", "CAE", "BWXT", "CW", "SPR", "AIR"],
    
    # Housing & Homebuilders
    "XHB": ["DHI", "LEN", "PHM", "TOL", "NVR", "KBH", "MHO", "BLD", "GRBK", "CCS"],
    "ITB": ["DHI", "LEN", "PHM", "NVR", "TOL", "SHW", "HD", "LOW", "BLD", "IBP"],
    
    # Regional Banks
    "KRE": ["CFG", "KEY", "HBAN", "FITB", "RF", "ZION", "WAL", "MTB", "TFC", "CMA"],
    
    # Metals & Mining / Gold
    "XME": ["FCX", "NUE", "STLD", "CLF", "AA", "RS", "ATI", "CRS", "MP", "CENX"],
    "GDX": ["NEM", "GOLD", "AEM", "WPM", "FNV", "KGC", "AU", "AGI", "GFI", "KNTNF"],
    
    # Macro Sector Spiders
    "XLK": ["NVDA", "AAPL", "MSFT", "AVGO", "ORCL", "CRM", "AMD", "ADBE", "QCOM", "TXN"],
    "SMH": ["NVDA", "TSM", "AVGO", "AMD", "QCOM", "ASML", "TXN", "AMAT", "MU", "LRCX"],
    "XLF": ["JPM", "BAC", "WFC", "C", "GS", "MS", "BLK", "V", "MA", "AXP"],
    "XLE": ["XOM", "CVX", "COP", "EOG", "SLB", "VLO", "MPC", "PSX", "OXY", "DVN"],
    "XLI": ["GE", "CAT", "UNP", "HON", "RTX", "BA", "DE", "LMT", "ETN", "WM"],
    "XLY": ["AMZN", "TSLA", "HD", "MCD", "NKE", "LOW", "SBUX", "BKNG", "TJX", "CMG"],
    "XLP": ["PG", "COST", "WMT", "KO", "PEP", "PM", "MO", "MDLZ", "CL", "KMB"],
    "XLU": ["NEE", "SO", "DUK", "SRE", "AEP", "EXC", "XEL", "ED", "PEG", "WEC"],
    "XLV": ["LLY", "UNH", "JNJ", "ABBV", "MRK", "TMO", "ABT", "PFE", "DHR", "ISRG"],
    "XLB": ["LIN", "SHW", "FCX", "ECL", "NEM", "APD", "CTVA", "DOW", "DD", "ALB"],
    "XLC": ["META", "GOOGL", "GOOG", "NFLX", "DIS", "TMUS", "CMCSA", "T", "VZ", "CHTR"],
    "XLRE": ["PLD", "AMT", "EQIX", "WELL", "PSA", "O", "SPG", "CCI", "DLR", "VICI"],
    
    # Benchmarks
    "QQQ": ["AAPL", "MSFT", "NVDA", "AMZN", "META", "AVGO", "GOOGL", "TSLA", "COST", "NFLX"],
    "IWM": ["PLTR", "ASTS", "HOOD", "RDDT", "CAVA", "APP", "SOFI", "CVNA", "TEM", "CELH"],
    "SPY": ["MSFT", "AAPL", "NVDA", "AMZN", "META", "GOOGL", "LLY", "AVGO", "JPM", "V"]
}

def compute_etf_stock_rotation(etf_symbol, lookback_bars=10, mode="stage", force_refresh=False):
    """
    Computes 4-Quadrant Rotation Matrix for an ETF AND its top constituent stocks.
    The ETF acts as the benchmark anchor on the chart.
    Constituents show exact Stan Weinstein Stage, head & tail movement vectors,
    rotational velocity, and leadership vs the ETF.
    """
    etf_symbol = (etf_symbol or "XLK").upper()
    constituents = ETF_CONSTITUENTS_MAP.get(etf_symbol, [])
    # Always include the ETF itself as the anchor
    all_symbols = [etf_symbol] + [s for s in constituents if s != etf_symbol]
    
    spy_w = get_spy_weekly()

    def get_quadrant(x, y):
        if x >= 0 and y >= 0:
            return {"id": 2, "name": "Stage 2: Advancing / Markup", "short": "Stage 2", "phase": "Advancing", "color": "#10b981"}
        elif x >= 0 and y < 0:
            return {"id": 3, "name": "Stage 3: Distribution / Topping", "short": "Stage 3", "phase": "Topping", "color": "#ec4899"}
        elif x < 0 and y < 0:
            return {"id": 4, "name": "Stage 4: Declining / Markdown", "short": "Stage 4", "phase": "Declining", "color": "#ef4444"}
        else:
            return {"id": 1, "name": "Stage 1: Accumulation / Basing", "short": "Stage 1", "phase": "Basing", "color": "#8b5cf6"}

    try:
        lookback_bars = int(lookback_bars)
    except Exception:
        lookback_bars = 10
    lookback_bars = max(3, min(25, lookback_bars))

    stock_results = []
    all_x = []
    all_y = []

    palette = [
        "#38bdf8", "#06b6d4", "#60a5fa", "#f59e0b", "#f97316", 
        "#ec4899", "#10b981", "#a855f7", "#14b8a6", "#eab308",
        "#818cf8", "#fb7185", "#c084fc", "#f43f5e", "#a3e635"
    ]

    etf_item = None

    for idx_sym, sym in enumerate(all_symbols):
        is_etf = (sym == etf_symbol)
        df_d = fetch_ohlcv(sym)
        if df_d is None or len(df_d) < 60:
            continue
        w = compute_weekly_bars(df_d)
        if w is None or len(w) < 35:
            continue
        rs_df = compute_mansfield_rs(w, spy_w)
        w["MA30"] = w["Close"].rolling(30).mean()
        w["MA10"] = w["Close"].rolling(10).mean()

        stage_details = classify_12_substages(w, rs_df, df_d)

        trail = []
        start_idx = max(30, len(w) - lookback_bars)
        for idx in range(start_idx, len(w)):
            sub_w = w.iloc[:idx+1]
            c = float(sub_w["Close"].iloc[-1])
            ma30 = float(sub_w["MA30"].iloc[-1]) if pd.notna(sub_w["MA30"].iloc[-1]) else c
            ma10 = float(sub_w["MA10"].iloc[-1]) if pd.notna(sub_w["MA10"].iloc[-1]) else c
            dist_ma30 = ((c - ma30) / ma30) * 100 if ma30 > 0 else 0.0

            prev_ma30 = float(sub_w["MA30"].iloc[-5]) if len(sub_w) >= 5 and pd.notna(sub_w["MA30"].iloc[-5]) else ma30
            ma30_slope = ((ma30 - prev_ma30) / prev_ma30) * 100 if prev_ma30 > 0 else 0.0

            rs_val = float(rs_df["Mansfield_RS"].iloc[idx]) if rs_df is not None and idx < len(rs_df) and pd.notna(rs_df["Mansfield_RS"].iloc[idx]) else 0.0
            prev_rs = float(rs_df["Mansfield_RS"].iloc[idx-4]) if rs_df is not None and 0 <= (idx-4) < len(rs_df) and pd.notna(rs_df["Mansfield_RS"].iloc[idx-4]) else rs_val
            rs_slope = rs_val - prev_rs

            if mode == "rrg":
                x = round(rs_val, 2)
                y = round(rs_slope * 2.0, 2)
            else:
                x = round(dist_ma30, 2)
                y = round(ma30_slope * 1.5 + rs_slope * 0.5, 2)

            q = get_quadrant(x, y)
            dt_val = sub_w["Date"].iloc[-1]
            d_str = dt_val.strftime("%Y-%m-%d") if hasattr(dt_val, "strftime") else str(dt_val)[:10]

            trail.append({
                "date": d_str,
                "close": round(c, 2),
                "x": x,
                "y": y,
                "dist_ma30_pct": round(dist_ma30, 2),
                "ma30_slope_pct": round(ma30_slope, 2),
                "mansfield_rs": round(rs_val, 2),
                "quadrant_id": q["id"],
                "quadrant_name": q["short"]
            })
            all_x.append(x)
            all_y.append(y)

        if not trail:
            continue

        head = trail[-1]
        tail_start = trail[0]
        prev_pt = trail[-2] if len(trail) >= 2 else trail[0]

        dx = round(head["x"] - prev_pt["x"], 2)
        dy = round(head["y"] - prev_pt["y"], 2)
        trail_dx = round(head["x"] - tail_start["x"], 2)
        trail_dy = round(head["y"] - tail_start["y"], 2)

        velocity = round(math.sqrt(dx**2 + dy**2), 2)
        trail_velocity = round(math.sqrt(trail_dx**2 + trail_dy**2), 2)
        angle = round(math.atan2(dy, dx) * 180.0 / math.pi, 1)

        # Direction heading text
        if -22.5 <= angle <= 22.5:
            heading_desc = "East (Expanding Right)"
            heading_arrow = "➔"
        elif 22.5 < angle <= 67.5:
            heading_desc = "North-East (Expanding Markup)"
            heading_arrow = "↗"
        elif 67.5 < angle <= 112.5:
            heading_desc = "North (Accelerating Upward)"
            heading_arrow = "↑"
        elif 112.5 < angle <= 157.5:
            heading_desc = "North-West (Basing Recovery)"
            heading_arrow = "↖"
        elif angle > 157.5 or angle <= -157.5:
            heading_desc = "West (Decelerating Left)"
            heading_arrow = "⬅"
        elif -157.5 < angle <= -112.5:
            heading_desc = "South-West (Markdown Degradation)"
            heading_arrow = "↙"
        elif -112.5 < angle <= -67.5:
            heading_desc = "South (Rapid Deterioration)"
            heading_arrow = "↓"
        else:
            heading_desc = "South-East (Churning Distribution)"
            heading_arrow = "↘"

        current_q = get_quadrant(head["x"], head["y"])
        start_q = get_quadrant(tail_start["x"], tail_start["y"])

        if start_q["id"] != current_q["id"]:
            transition_path = f"{start_q['short']} ➔ {current_q['short']}"
            target_stage = current_q["short"]
            is_transitioning = True
        else:
            if current_q["id"] == 1:
                target_stage = "Stage 2" if dy > 0 and dx > 0 else "Stage 1"
                transition_path = "Stage 1 ➔ Approaching Stage 2 (Ignition)" if dy > 0 else "Consolidating in Stage 1 Base"
                is_transitioning = (dy > 0)
            elif current_q["id"] == 2:
                target_stage = "Stage 3" if dy < 0 else "Stage 2"
                transition_path = "Stage 2 ➔ Weakening toward Stage 3" if dy < 0 else "Expanding inside Stage 2 Markup"
                is_transitioning = (dy < 0)
            elif current_q["id"] == 3:
                target_stage = "Stage 4" if dx < 0 else "Stage 3"
                transition_path = "Stage 3 ➔ Rolling toward Stage 4" if dx < 0 else "Distribution Churning in Stage 3"
                is_transitioning = (dx < 0)
            else: # Stage 4
                target_stage = "Stage 1" if dy > 0 else "Stage 4"
                transition_path = "Stage 4 ➔ Bottoming toward Stage 1" if dy > 0 else "Persistent Stage 4 Markdown"
                is_transitioning = (dy > 0)

        if current_q["id"] == 2:
            badge = "EXPANDING LEADER" if dy >= 0 else "LATE STAGE 2"
        elif current_q["id"] == 1:
            badge = "PRE-BREAKOUT" if dy > 0 else "BASING"
        elif current_q["id"] == 3:
            badge = "TOPPING RISK"
        else:
            badge = "MARKDOWN AVOID"

        item_color = "#38bdf8" if is_etf else palette[(idx_sym - 1) % len(palette)]

        stock_payload = {
            "ticker": sym,
            "name": f"{sym} (ETF Anchor)" if is_etf else sym,
            "is_etf_anchor": is_etf,
            "category": "ETF Anchor" if is_etf else "Constituent",
            "theme": etf_symbol,
            "theme_id": etf_symbol,
            "color": item_color,
            "current_price": head["close"],
            "sub_stage": stage_details.get("sub_stage", "N/A"),
            "sub_stage_name": stage_details.get("sub_stage_name", "N/A"),
            "stage_category": stage_details.get("stage_category", "N/A"),
            "action_directive": stage_details.get("action_directive", ""),
            "dist_ma30_pct": head["dist_ma30_pct"],
            "ma30_slope_pct": head["ma30_slope_pct"],
            "mansfield_rs": head["mansfield_rs"],
            "current_quadrant": current_q["id"],
            "current_quadrant_name": current_q["name"],
            "current_quadrant_short": current_q["short"],
            "current_phase": current_q["phase"],
            "quadrant_color": current_q["color"],
            "origin_quadrant": start_q["id"],
            "origin_quadrant_short": start_q["short"],
            "target_stage": target_stage,
            "transition_path": transition_path,
            "is_transitioning": is_transitioning,
            "transition_badge": badge,
            "velocity": velocity,
            "trail_velocity": trail_velocity,
            "heading_degrees": angle,
            "heading_desc": heading_desc,
            "heading_arrow": heading_arrow,
            "head": head,
            "tail_start": tail_start,
            "tail": trail
        }

        if is_etf:
            etf_item = stock_payload
        else:
            stock_results.append(stock_payload)

    # Sort constituents by quadrant order and velocity
    quadrant_order = {2: 1, 1: 2, 3: 3, 4: 4}
    stock_results.sort(key=lambda s: (quadrant_order.get(s["current_quadrant"], 5), -s["velocity"]))

    final_list = ([etf_item] if etf_item else []) + stock_results

    max_abs_x = max([abs(v) for v in all_x] + [12.0]) * 1.15
    max_abs_y = max([abs(v) for v in all_y] + [8.0]) * 1.15

    stage_1_stocks = [s["ticker"] for s in stock_results if s["current_quadrant"] == 1]
    stage_2_stocks = [s["ticker"] for s in stock_results if s["current_quadrant"] == 2]
    stage_3_stocks = [s["ticker"] for s in stock_results if s["current_quadrant"] == 3]
    stage_4_stocks = [s["ticker"] for s in stock_results if s["current_quadrant"] == 4]

    entering_stage_2 = [s["ticker"] for s in stock_results if s["target_stage"] == "Stage 2" or s["transition_badge"] in ("PRE-BREAKOUT", "EXPANDING LEADER")]
    entering_stage_3 = [s["ticker"] for s in stock_results if s["target_stage"] == "Stage 3" or s["transition_badge"] in ("TOPPING RISK", "LATE STAGE 2")]
    entering_stage_4 = [s["ticker"] for s in stock_results if s["target_stage"] == "Stage 4" or s["transition_badge"] == "MARKDOWN AVOID"]
    entering_stage_1 = [s["ticker"] for s in stock_results if s["target_stage"] == "Stage 1" or s["transition_badge"] in ("BASING", "IMPROVING")]

    return {
        "status": "success",
        "drilldown_mode": True,
        "etf": etf_symbol,
        "etf_anchor": etf_item,
        "lookback_bars": lookback_bars,
        "mode": mode,
        "x_axis_label": "Price Distance to 30-Week SMA (%)" if mode == "stage" else "Mansfield Relative Strength Ratio vs SPY",
        "y_axis_label": "Stage Velocity & Rotational Momentum (%)" if mode == "stage" else "Relative Strength Momentum (ROC %)",
        "bounds": {
            "x_min": -round(max_abs_x, 1),
            "x_max": round(max_abs_x, 1),
            "y_min": -round(max_abs_y, 1),
            "y_max": round(max_abs_y, 1),
            "max_abs_x": round(max_abs_x, 1),
            "max_abs_y": round(max_abs_y, 1)
        },
        "quadrant_counts": {
            "stage_1_basing": len(stage_1_stocks),
            "stage_2_advancing": len(stage_2_stocks),
            "stage_3_topping": len(stage_3_stocks),
            "stage_4_declining": len(stage_4_stocks),
            "total": len(stock_results)
        },
        "stage_transitions": {
            "entering_stage_2": entering_stage_2,
            "entering_stage_3": entering_stage_3,
            "entering_stage_4": entering_stage_4,
            "entering_stage_1": entering_stage_1
        },
        "available_themes": [
            {"id": "ALL", "label": "All Basket Stocks", "count": len(final_list)},
            {"id": "STAGE2", "label": "Stage 2 Leaders", "count": len(stage_2_stocks)},
            {"id": "STAGE1", "label": "Stage 1 Basing", "count": len(stage_1_stocks)},
            {"id": "STAGE3", "label": "Stage 3 Topping", "count": len(stage_3_stocks)},
            {"id": "STAGE4", "label": "Stage 4 Markdown", "count": len(stage_4_stocks)}
        ],
        "sector_etfs": final_list,
        "available_etfs": list(ETF_CONSTITUENTS_MAP.keys()),
        "last_updated": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }

if __name__ == "__main__":
    print("Testing Stage Analysis + CANSLIM Engine v3.0 Accuracy Core...")
    test_res = get_detailed_stage_canslim("NVDA")
    if "error" in test_res:
        print("Error:", test_res["error"])
    else:
        print(f"Success! NVDA Sub-Stage: {test_res['stage_info']['sub_stage_name']}")
        print(f"Trade Council Conviction: {test_res['trade_council']['master_conviction_score']}/100 ({test_res['trade_council']['conviction_grade']})")
        print(f"Sector Confluence: {test_res['sector_info']['industry_name']} ({test_res['sector_info']['tailwind_badge']})")
        print(f"Triple Timeframe: {test_res['triple_tf']['confluence_badge']}")
        print(f"Undercut & Rally: {test_res['ur_info']['ur_description']}")
        print(f"A/D Rating: {test_res['ad_info']['ad_rating']} ({test_res['ad_info']['ad_label']})")
        print(f"3-Qtr Accel: {test_res['accel_data']['status_badge']}")
