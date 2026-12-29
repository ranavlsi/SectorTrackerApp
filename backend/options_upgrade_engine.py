"""
Institutional Options Upgrade Engine (Phases 1-3)
=================================================
1. Real GICS Sector Lookup + Sector Flow & VRP Rotation Aggregator.
2. T+1 Whale Stickiness & Multi-Day Repeat Sweeper Proof.
3. Zero-Latency Cross-Engine Confluence Fusion (Market Profile, Wyckoff, Candlestick, Gann, DeepVue RS).
4. Top-150 Live RTH Chain Refresh (Call/Put Walls, Gamma Flip, IV30/IV90 Term Slope, OpEx GEX %, Best Spread).
5. Unified Walk-Forward OOS Calibration + User Setup Feedback Loop.
"""

import os
import json
import math
import time
import sqlite3
import datetime
from typing import Any, Dict, List, Optional
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np
import pandas as pd

try:
    from backend import tradier_client
except Exception:
    try:
        import tradier_client
    except Exception:
        tradier_client = None

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
PUBLIC_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "public")
DB_PATH = os.path.join(DATA_DIR, "options_intelligence.db")
LAKEHOUSE_PATH = os.path.join(DATA_DIR, "daily_ohlcv.parquet")

RTH_OVERLAY_PATH = os.path.join(DATA_DIR, "options_rth_live_overlay.json")
UNIFIED_CAL_PATH = os.path.join(DATA_DIR, "options_unified_calibration.json")
SETUP_FEEDBACK_PATH = os.path.join(DATA_DIR, "options_setup_feedback.json")

KNOWN_INDEX_ETFS = {
    "SPY", "QQQ", "IWM", "DIA", "VOO", "IVV", "TLT", "HYG", "LQD", "GLD", "SLV", "GDX", "USO", "UNG",
    "XLK", "XLF", "XLE", "XLV", "XLI", "XLY", "XLP", "XLU", "XLB", "XLRE", "XLC", "SMH", "SOXX", "XBI",
    "ARKK", "KRE", "XOP", "OIH", "EEM", "FXI", "KWEB", "EWZ", "TQQQ", "SQQQ", "SOXL", "SOXS", "UVXY", "VXX",
    "SPXL", "SPXS", "RSP", "MDY", "JEPI", "JEPQ", "IBIT", "FBTC", "BITO", "ETHA",
    "SHV", "IGSB", "NVDS", "YINN", "YANG", "COPX", "TSLL", "TSLQ", "TSLZ", "NVDL", "NVDX", "NVDY",
    "TSMX", "AMDL", "MSTU", "MSTX", "CONL", "BITX", "ARKB", "GBTC", "BITB", "HODL", "ETHE", "BLOK",
    "URNM", "URA", "NLR", "TAN", "ICLN", "SIL", "SILJ", "GDXJ", "XME", "IAU", "AGQ", "XHB", "ITB",
    "XRT", "JETS", "IBB", "LABU", "LABD", "IHF", "ITA", "XAR", "UFO", "ARKX", "DFEN", "KBE", "ARKF",
    "FAS", "FAZ", "BOTZ", "ROBO", "DRIV", "QTUM", "ASHR", "EWW", "INDA", "MCHI", "EWY", "EWT", "EWJ",
    "MAGS", "FDN", "IGV", "CIBR", "HACK", "WCLD", "CLOU", "SKYY", "AMLP", "ERX", "BOIL", "KOLD",
    "TMF", "TBT", "SVXY", "UVIX", "UUP", "FXY", "FXE", "QLD", "QID", "UPRO", "SDS", "TNA", "TZA",
    "IEF", "SHY", "JNK", "XBIL", "SPHB", "VTI", "VEA", "VWO", "SCHD", "AGG", "BND", "SGOV", "BIL",
}

try:
    from backend.options_terminal_engine import ETF_TICKERS as _TERM_ETF_TICKERS
    KNOWN_INDEX_ETFS = KNOWN_INDEX_ETFS.union({str(s).upper().strip() for s in _TERM_ETF_TICKERS})
except Exception:
    try:
        from options_terminal_engine import ETF_TICKERS as _TERM_ETF_TICKERS
        KNOWN_INDEX_ETFS = KNOWN_INDEX_ETFS.union({str(s).upper().strip() for s in _TERM_ETF_TICKERS})
    except Exception:
        pass

_ETF_NAME_KEYWORDS = (
    "etf", "trust", "fund", "index", "ishares", "spdr", "vanguard", "invesco",
    "proshares", "direxion", "vaneck", "global x", "first trust", "yieldmax",
    "graniteshares", "2x", "3x", "ultra", "inverse", "shares",
)

_SECTOR_ETF_TO_GICS = {
    "XLK": "Technology",
    "XLF": "Financial Services",
    "XLE": "Energy",
    "XLV": "Healthcare",
    "XLI": "Industrials",
    "XLY": "Consumer Cyclical",
    "XLP": "Consumer Defensive",
    "XLU": "Utilities",
    "XLB": "Basic Materials",
    "XLRE": "Real Estate",
    "XLC": "Communication Services",
}

_THEME_TO_SECTOR_FALLBACK = {
    "AI & Semiconductors": "Technology",
    "Cloud, SaaS & Cyber": "Technology",
    "Quantum & Frontier Tech": "Technology",
    "Mega-Cap & Internet": "Communication Services",
    "Biotech & Pharma": "Healthcare",
    "Oil, Gas & Energy": "Energy",
    "Gold, Silver & Metals": "Basic Materials",
    "Defense, Space & Drones": "Industrials",
    "Fintech, Banks & Credit": "Financial Services",
    "Crypto & Digital Assets": "Financial Services",
    "EV, Auto & Robotics": "Consumer Cyclical",
    "Housing, Retail & Travel": "Consumer Cyclical",
    "Nuclear, Uranium & Power": "Utilities",
}


def _is_genuine_etf(sym: str, info: Optional[Dict[str, Any]]) -> bool:
    """Only classify a symbol as Index/ETF if it is a known ETF or carries positive ETF metadata (never failed empty lookups)."""
    s = str(sym or "").upper().strip()
    if s in KNOWN_INDEX_ETFS:
        return True
    if not isinstance(info, dict) or not info.get("is_etf"):
        return False
    nm = str(info.get("name") or "").strip().lower()
    if not nm:
        return False
    if str(info.get("quoteType") or "").upper().strip() == "ETF":
        return True
    return any(k in nm for k in _ETF_NAME_KEYWORDS)


def _sanitize(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: _sanitize(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sanitize(v) for v in obj]
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating, float)):
        f = float(obj)
        return 0.0 if (math.isnan(f) or math.isinf(f)) else f
    if isinstance(obj, np.bool_):
        return bool(obj)
    return obj


# ---------------------------------------------------------------------------
# 1. REAL GICS SECTOR MAP & SECTOR FLOW ROTATION
# ---------------------------------------------------------------------------
def load_sector_map() -> Dict[str, str]:
    sector_map = {sym: "Index / ETF" for sym in KNOWN_INDEX_ETFS}
    mc_path = os.path.join(DATA_DIR, "market_cap_cache.json")
    if os.path.exists(mc_path):
        try:
            with open(mc_path, "r") as f:
                mc = json.load(f)
            if isinstance(mc, dict):
                for tk, info in mc.items():
                    if not isinstance(info, dict):
                        continue
                    sym = str(tk).upper().strip()
                    if _is_genuine_etf(sym, info):
                        sector_map[sym] = "Index / ETF"
                    else:
                        sec = str(info.get("sector") or "").strip()
                        if sec:
                            sector_map[sym] = sec
        except Exception:
            pass

    # Backfill non-ETF stocks from internal sector maps (never overwriting genuine ETFs or Yahoo GICS)
    try:
        from backend.stage_canslim_engine import TICKER_SECTOR_MAP as _SC_SEC_MAP
    except Exception:
        try:
            from stage_canslim_engine import TICKER_SECTOR_MAP as _SC_SEC_MAP
        except Exception:
            _SC_SEC_MAP = {}
    for tk, val in (_SC_SEC_MAP or {}).items():
        sym = str(tk).upper().strip()
        if sym in sector_map or sym in KNOWN_INDEX_ETFS:
            continue
        v_s = str(val or "").strip()
        mapped = _SECTOR_ETF_TO_GICS.get(v_s.upper(), v_s)
        if mapped and mapped != "Other":
            sector_map[sym] = mapped

    try:
        from backend.seasonality_engine import SECTOR_MAP as _SEAS_SEC_MAP
    except Exception:
        try:
            from seasonality_engine import SECTOR_MAP as _SEAS_SEC_MAP
        except Exception:
            _SEAS_SEC_MAP = {}
    for tk, val in (_SEAS_SEC_MAP or {}).items():
        sym = str(tk).upper().strip()
        if sym in sector_map or sym in KNOWN_INDEX_ETFS:
            continue
        v_s = str(val or "").strip()
        mapped = _SECTOR_ETF_TO_GICS.get(v_s.upper(), v_s)
        if mapped and mapped != "Other":
            sector_map[sym] = mapped

    # Final fallback from curated _THEME_SEED for non-ETF symbols
    for theme_name, syms in _THEME_SEED.items():
        sec_fb = _THEME_TO_SECTOR_FALLBACK.get(theme_name)
        if not sec_fb:
            continue
        for tk in syms:
            sym = str(tk).upper().strip()
            if sym not in sector_map and sym not in KNOWN_INDEX_ETFS:
                sector_map[sym] = sec_fb

    return sector_map


_THEME_SEED = {
    "AI & Semiconductors": [
        "NVDA", "AMD", "AVGO", "TSM", "MU", "MRVL", "ARM", "INTC", "QCOM", "ASML", "LRCX", "AMAT",
        "KLAC", "SMCI", "ALAB", "CRDO", "NBIS", "ON", "TXN", "ADI", "MCHP", "TER", "SNPS", "CDNS",
        "NXPI", "MPWR", "STM", "GFS", "SWKS", "QRVO", "WOLF", "COHR", "LITE", "CRUS", "RMBS", "AEHR",
        "SMH", "SOXX", "SOXL", "SOXS", "NVDL", "NVDX", "NVDY", "TSMX", "AMDL",
    ],
    "Cloud, SaaS & Cyber": [
        "MSFT", "ORCL", "CRM", "NOW", "SNOW", "DDOG", "CRWD", "PANW", "ZS", "FTNT", "NET", "PLTR",
        "MDB", "SHOP", "HUBS", "TEAM", "APP", "CHKP", "OKTA", "S", "CFLT", "DOCU", "U", "PATH",
        "WDAY", "ADBE", "INTU", "ANSS", "CYBR", "IOT", "ESTC", "BILL", "GTLB", "ZS", "DT", "TWLO",
        "ZM", "BOX", "DBX", "MNDY", "KVYO", "BRZE", "IGV", "CIBR", "HACK", "WCLD", "CLOU", "SKYY",
    ],
    "Mega-Cap & Internet": [
        "AAPL", "AMZN", "GOOGL", "GOOG", "META", "NFLX", "SPOT", "UBER", "ABNB", "BKNG", "RBLX",
        "SNAP", "PINS", "RDDT", "DASH", "LYFT", "PTON", "EXPE", "TRIP", "EBAY", "ETSY", "ZM", "MTCH",
        "DIS", "CMCSA", "WBD", "PARA", "ROKU", "TTD", "VZ", "T", "TMUS", "MAGS", "FDN", "XLC",
    ],
    "Crypto & Digital Assets": [
        "COIN", "MSTR", "MARA", "RIOT", "CLSK", "IREN", "CIFR", "HUT", "WULF", "CORZ", "HOOD",
        "BTBT", "BITF", "BMNR", "SBET", "IBIT", "FBTC", "BITO", "ETHA", "ETHE", "BITX", "MSTU",
        "MSTX", "CONL", "BLOK", "ARKB", "GBTC", "BITB", "HODL",
    ],
    "Biotech & Pharma": [
        "LLY", "NVO", "AMGN", "GILD", "VRTX", "REGN", "BIIB", "MRNA", "BNTX", "VKTX", "ALNY",
        "ABBV", "PFE", "MRK", "JNJ", "BMY", "UNH", "HIMS", "TEM", "NUVB", "ISRG", "BSX", "MDT",
        "SYK", "TMO", "DHR", "CVS", "CI", "HUM", "CNC", "ELV", "SRPT", "EXAS", "CRSP", "BEAM",
        "NTLA", "RXRX", "XBI", "IBB", "LABU", "LABD", "XLV", "IHF",
    ],
    "Nuclear, Uranium & Power": [
        "CEG", "VST", "NRG", "OKLO", "SMR", "CCJ", "UEC", "UUUU", "DNN", "NXE", "GEV", "ETN",
        "VRT", "PWR", "NEE", "SO", "DUK", "EXC", "AEP", "PCG", "ED", "AES", "BE", "PLUG", "FCEL",
        "FSLR", "ENPH", "RUN", "SEDG", "NXT", "URA", "URNM", "NLR", "XLU", "TAN", "ICLN",
    ],
    "Oil, Gas & Energy": [
        "XOM", "CVX", "COP", "OXY", "SLB", "HAL", "BKR", "EOG", "MPC", "VLO", "PSX", "DVN",
        "FANG", "CTRA", "EQT", "AR", "APA", "MRO", "KMI", "WMB", "ET", "EPD", "MPLX", "TRGP",
        "OKE", "PR", "CHRD", "SM", "MUR", "RIG", "VAL", "TDW", "NE", "XLE", "XOP", "OIH", "USO",
        "UNG", "BOIL", "KOLD", "AMLP", "ERX",
    ],
    "Gold, Silver & Metals": [
        "NEM", "GOLD", "AEM", "WPM", "FNV", "PAAS", "AG", "HL", "KGC", "AU", "GFI", "HMY", "CDE",
        "FSM", "EGO", "FCX", "SCCO", "AA", "CENX", "NUE", "STLD", "CLF", "X", "MT", "MP", "VALE",
        "RIO", "BHP", "TECK", "LAC", "ALB", "SQM", "GLD", "SLV", "GDX", "GDXJ", "SIL", "SILJ",
        "COPX", "XME", "XLB", "IAU", "AGQ",
    ],
    "Defense, Space & Drones": [
        "LMT", "RTX", "NOC", "GD", "BA", "LHX", "KTOS", "AVAV", "RKLB", "ASTS", "LUNR", "JOBY",
        "ACHR", "PL", "HWM", "TDG", "HEI", "TXT", "HII", "LDOS", "SAIC", "CACI", "BWXT", "RDW",
        "BKSY", "ITA", "XAR", "UFO", "ARKX", "DFEN",
    ],
    "Fintech, Banks & Credit": [
        "JPM", "BAC", "WFC", "C", "GS", "MS", "V", "MA", "AXP", "PYPL", "SQ", "XYZ", "AFRM",
        "SOFI", "UPST", "NU", "SCHW", "BLK", "KKR", "APO", "BX", "CG", "ARES", "COF", "USB",
        "PNC", "TFC", "RF", "FITB", "KEY", "CFG", "ALLY", "LMND", "BMO", "TD", "RY", "XLF", "KRE",
        "KBE", "ARKF", "FAS", "FAZ",
    ],
    "EV, Auto & Robotics": [
        "TSLA", "RIVN", "LCID", "NIO", "XPEV", "LI", "F", "GM", "TM", "HMC", "STLA", "RACE",
        "SYM", "SERV", "AUR", "MBLY", "QS", "ENVX", "TSLL", "TSLQ", "TSLZ", "BOTZ", "ROBO", "DRIV",
    ],
    "Quantum & Frontier Tech": [
        "IONQ", "RGTI", "QBTS", "QUBT", "ARQQ", "LAES", "QTUM",
    ],
    "China & Emerging ADRs": [
        "BABA", "PDD", "JD", "BIDU", "BILI", "FUTU", "TME", "YUMC", "BEKE", "TCOM", "IQ", "WB",
        "VNET", "KC", "GDS", "LI", "NIO", "XPEV", "FXI", "KWEB", "EEM", "EWW", "EWZ", "INDA",
        "ASHR", "YINN", "YANG", "MCHI", "EWY", "EWT", "EWJ",
    ],
    "Housing, Retail & Travel": [
        "WMT", "COST", "HD", "LOW", "TGT", "NKE", "LULU", "SBUX", "MCD", "CMG", "DPZ", "CAVA",
        "WING", "DHI", "LEN", "PHM", "TOL", "KBH", "BZH", "DFH", "DAL", "UAL", "AAL", "LUV",
        "JBLU", "ALK", "CCL", "RCL", "NCLH", "MAR", "HLT", "H", "WYNN", "LVS", "MGM", "DKNG",
        "PENN", "FLUT", "CVNA", "KMX", "BBY", "GPS", "ANF", "ONON", "DECK", "XHB", "ITB", "XRT",
        "JETS", "XLY", "XLP",
    ],
    "Rates, Bonds & Macro ETFs": [
        "SPY", "QQQ", "IWM", "DIA", "VOO", "IVV", "RSP", "MDY", "TQQQ", "SQQQ", "SPXL", "SPXS",
        "QID", "QLD", "UPRO", "SDS", "TNA", "TZA", "TLT", "IEF", "SHY", "HYG", "LQD", "JNK",
        "TMF", "TBT", "ZB", "VXX", "UVXY", "UVIX", "SVXY", "UUP", "FXY", "FXE", "XLK", "XLI",
        "XLRE", "ARKK", "JEPI", "JEPQ", "XBIL", "SPHB",
    ],
}


def load_theme_map() -> Dict[str, str]:
    theme_map: Dict[str, str] = {}
    for theme_name, syms in _THEME_SEED.items():
        for s in syms:
            theme_map[s.upper().strip()] = theme_name

    mc_path = os.path.join(DATA_DIR, "market_cap_cache.json")
    if os.path.exists(mc_path):
        try:
            with open(mc_path, "r") as f:
                mc = json.load(f)
            if isinstance(mc, dict):
                for tk, info in mc.items():
                    if not isinstance(info, dict):
                        continue
                    sym = str(tk).upper().strip()
                    if sym in theme_map:
                        continue
                    ind = str(info.get("industry") or "").lower()
                    sec = str(info.get("sector") or "").lower()
                    nm = str(info.get("name") or "").lower()
                    if _is_genuine_etf(sym, info):
                        if any(k in nm for k in ("semiconductor", "chip")):
                            theme_map[sym] = "AI & Semiconductors"
                        elif any(k in nm for k in ("gold", "silver", "metal", "mining", "copper")):
                            theme_map[sym] = "Gold, Silver & Metals"
                        elif any(k in nm for k in ("oil", "gas", "energy")):
                            theme_map[sym] = "Oil, Gas & Energy"
                        elif any(k in nm for k in ("uranium", "nuclear", "solar", "clean energy")):
                            theme_map[sym] = "Nuclear, Uranium & Power"
                        elif any(k in nm for k in ("bitcoin", "crypto", "ether", "blockchain")):
                            theme_map[sym] = "Crypto & Digital Assets"
                        elif any(k in nm for k in ("china", "emerging", "brazil", "india", "mexico", "japan", "korea", "taiwan")):
                            theme_map[sym] = "China & Emerging ADRs"
                        elif any(k in nm for k in ("biotech", "health", "pharma")):
                            theme_map[sym] = "Biotech & Pharma"
                        elif any(k in nm for k in ("bank", "financial")):
                            theme_map[sym] = "Fintech, Banks & Credit"
                        else:
                            theme_map[sym] = "Rates, Bonds & Macro ETFs"
                    elif "semiconductor" in ind or "semiconductor" in nm:
                        theme_map[sym] = "AI & Semiconductors"
                    elif any(k in ind for k in ("software", "information technology", "cloud", "cyber", "internet")):
                        theme_map[sym] = "Cloud, SaaS & Cyber"
                    elif any(k in ind for k in ("biotech", "drug", "pharm", "medical", "health", "diagnostics")):
                        theme_map[sym] = "Biotech & Pharma"
                    elif any(k in ind for k in ("oil", "gas", "petroleum", "energy")):
                        theme_map[sym] = "Oil, Gas & Energy"
                    elif any(k in ind for k in ("gold", "silver", "copper", "steel", "aluminum", "mining", "metal")):
                        theme_map[sym] = "Gold, Silver & Metals"
                    elif any(k in ind for k in ("aerospace", "defense")):
                        theme_map[sym] = "Defense, Space & Drones"
                    elif any(k in ind for k in ("bank", "credit", "financial", "capital markets", "insurance", "asset management")) or "financial" in sec:
                        theme_map[sym] = "Fintech, Banks & Credit"
                    elif any(k in ind for k in ("auto", "vehicle", "robotics")):
                        theme_map[sym] = "EV, Auto & Robotics"
                    elif any(k in ind for k in ("utilities", "solar", "power", "electric")):
                        theme_map[sym] = "Nuclear, Uranium & Power"
                    elif any(k in ind for k in ("retail", "restaurant", "airline", "travel", "hotel", "resort", "apparel", "housing", "homebuilding", "grocery", "beverages", "household", "leisure", "gambling")) or "consumer" in sec:
                        theme_map[sym] = "Housing, Retail & Travel"
                    elif "reit" in ind or "real estate" in sec or "real estate" in ind:
                        theme_map[sym] = "Real Estate & REITs"
                    elif "industrial" in sec:
                        theme_map[sym] = "Industrials & Infrastructure"
                    elif "communication" in sec:
                        theme_map[sym] = "Mega-Cap & Internet"
                    elif "technology" in sec:
                        theme_map[sym] = "Cloud, SaaS & Cyber"
                    elif "basic materials" in sec:
                        theme_map[sym] = "Gold, Silver & Metals"
        except Exception:
            pass
    return theme_map


def _aggregate_group_flow(records: List[Dict[str, Any]], group_key: str, min_count: int = 2) -> List[Dict[str, Any]]:
    buckets: Dict[str, Dict[str, Any]] = {}
    for r in records:
        grp = r.get(group_key) or "Other"
        b = buckets.setdefault(grp, {
            "name": grp,
            group_key: grp,
            "ticker_count": 0,
            "total_vol": 0.0,
            "notional_flow": 0.0,
            "net_delta_flow": 0.0,
            "call_pcts": [],
            "ret_1ds": [],
            "call_deltas": [],
            "vol_ratios": [],
            "ret_5ds": [],
            "oi_5ds": [],
            "clean_vrps": [],
            "live_rth_count": 0,
            "vanna_ignition_count": 0,
            "high_impact_count": 0,
            "whale_sticky_count": 0,
            "put_wall_defense_count": 0,
            "super_confluence_count": 0,
            "top_candidates": [],
        })
        b["ticker_count"] += 1
        b["total_vol"] += float(r.get("total_vol") or 0.0)
        b["notional_flow"] += float(r.get("notional_flow") or 0.0)
        b["net_delta_flow"] += float(r.get("net_delta_flow") or 0.0)
        b["call_pcts"].append(float(r.get("call_vol_pct") or 50.0))
        if r.get("day_change_pct") is not None:
            b["ret_1ds"].append(float(r.get("day_change_pct")))
        if r.get("call_vol_pct_delta_5d") is not None:
            b["call_deltas"].append(float(r.get("call_vol_pct_delta_5d")))
        if r.get("vol_ratio") is not None:
            b["vol_ratios"].append(float(r.get("vol_ratio")))
        if r.get("is_live_rth"):
            b["live_rth_count"] += 1
        if r.get("ret_5d") is not None:
            b["ret_5ds"].append(float(r.get("ret_5d")))
        if r.get("oi_chg_5d_pct") is not None:
            b["oi_5ds"].append(float(r.get("oi_chg_5d_pct")))
        if r.get("clean_vrp") is not None:
            b["clean_vrps"].append(float(r.get("clean_vrp")))
        if r.get("vanna_rally_regime") == "VANNA_IGNITION":
            b["vanna_ignition_count"] += 1
        if float(r.get("flow_impact_score") or 0.0) >= 55.0:
            b["high_impact_count"] += 1
        sigs = r.get("active_signals") or []
        if "WHALE_STICKY" in sigs:
            b["whale_sticky_count"] += 1
        if "PUT_WALL_DEFENSE" in sigs:
            b["put_wall_defense_count"] += 1
        if "SUPER_CONFLUENCE" in sigs:
            b["super_confluence_count"] += 1
        b["top_candidates"].append((
            float(r.get("flow_impact_score") or 0.0),
            float(r.get("notional_flow") or 0.0),
            r.get("ticker"),
        ))

    out = []
    for grp, b in buckets.items():
        if b["ticker_count"] < min_count and grp not in ("Index / ETF", "Rates, Bonds & Macro ETFs"):
            continue
        avg_call = round(float(np.mean(b["call_pcts"])), 1) if b["call_pcts"] else 50.0
        avg_ret1 = round(float(np.mean(b["ret_1ds"])), 2) if b["ret_1ds"] else 0.0
        avg_call_d5 = round(float(np.mean(b["call_deltas"])), 1) if b["call_deltas"] else 0.0
        avg_vol_r = round(float(np.median(b["vol_ratios"])), 2) if b["vol_ratios"] else 1.0
        avg_ret5 = round(float(np.mean(b["ret_5ds"])), 2) if b["ret_5ds"] else 0.0
        avg_oi5 = round(float(np.median(b["oi_5ds"])), 1) if b["oi_5ds"] else 0.0
        avg_vrp = round(float(np.mean(b["clean_vrps"])), 1) if b["clean_vrps"] else 0.0
        ndf = round(b["net_delta_flow"], 0)
        tot_not = max(1.0, float(b["notional_flow"]))
        delta_ratio = max(-1.0, min(1.0, ndf / tot_not))
        vol_surge_dir = delta_ratio * min(2.2, max(0.5, avg_vol_r))

        # Today's Live Intraday Rotation Score (-98..+98, smooth tanh so high-call themes never pin at 100.0)
        raw_live = (
            avg_call_d5 * 2.2
            + max(-18.0, min(18.0, avg_ret1 * 9.0))
            + vol_surge_dir * 26.0
            + (avg_call - 50.0) * 0.45
        )
        live_rotation_score = round(math.tanh(raw_live / 45.0) * 98.0, 1)

        if live_rotation_score >= 25.0:
            live_status, live_label, live_color = "ROTATING_IN", "Rotating In", "#10b981"
        elif live_rotation_score >= 10.0:
            live_status, live_label, live_color = "BUILDING_TODAY", "Picking Up", "#38bdf8"
        elif live_rotation_score <= -25.0:
            live_status, live_label, live_color = "ROTATING_OUT", "Rotating Out", "#ef4444"
        elif live_rotation_score <= -10.0:
            live_status, live_label, live_color = "FADING_TODAY", "Softening", "#f59e0b"
        else:
            live_status, live_label, live_color = "STEADY", "Steady", "#94a3b8"

        # 5-Day Multi-Session Trend Score (-98..+98 smooth tanh)
        raw_strength = (
            delta_ratio * 34.0
            + (avg_call - 50.0) * 1.15
            + max(-24.0, min(24.0, avg_ret5 * 3.0))
            + max(-14.0, min(14.0, avg_oi5 * 0.5))
        )
        strength_score = round(math.tanh(raw_strength / 55.0) * 98.0, 1)

        if strength_score >= 22.0:
            mom_status, mom_label, mom_color = "ACCUMULATING", "Getting Strong", "#10b981"
        elif strength_score >= 8.0:
            mom_status, mom_label, mom_color = "STRENGTHENING", "Building", "#38bdf8"
        elif strength_score <= -22.0:
            mom_status, mom_label, mom_color = "DISTRIBUTING", "Getting Weak", "#ef4444"
        elif strength_score <= -8.0:
            mom_status, mom_label, mom_color = "ROTATING_OUT", "Softening", "#f59e0b"
        else:
            mom_status, mom_label, mom_color = "MIXED", "Neutral", "#94a3b8"

        bias = "BULLISH" if (ndf > 0 and avg_call >= 52.0) else ("BEARISH" if (ndf < 0 and avg_call <= 48.0) else "MIXED")
        b["top_candidates"].sort(reverse=True)
        top_tks = [t[2] for t in b["top_candidates"][:3] if t[2]]

        out.append({
            group_key: grp,
            "name": grp,
            "ticker_count": b["ticker_count"],
            "total_vol": int(round(b["total_vol"])),
            "notional_flow": round(b["notional_flow"], 0),
            "net_delta_flow": ndf,
            "avg_call_vol_pct": avg_call,
            "avg_ret_1d": avg_ret1,
            "avg_call_delta_5d": avg_call_d5,
            "avg_vol_ratio": avg_vol_r,
            "live_rth_count": b["live_rth_count"],
            "live_rotation_score": live_rotation_score,
            "live_status": live_status,
            "live_label": live_label,
            "live_color": live_color,
            "avg_ret_5d": avg_ret5,
            "avg_oi_chg_5d_pct": avg_oi5,
            "avg_clean_vrp": avg_vrp,
            "strength_score": strength_score,
            "momentum_status": mom_status,
            "momentum_label": mom_label,
            "momentum_color": mom_color,
            "top_tickers": top_tks,
            "vanna_ignition_count": b["vanna_ignition_count"],
            "high_impact_count": b["high_impact_count"],
            "whale_sticky_count": b["whale_sticky_count"],
            "put_wall_defense_count": b["put_wall_defense_count"],
            "super_confluence_count": b["super_confluence_count"],
            "bias": bias,
        })

    out.sort(key=lambda x: abs(x["net_delta_flow"]), reverse=True)
    return out


def build_sector_flow_summary(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return _aggregate_group_flow(records, "sector", min_count=3)


def build_theme_flow_summary(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return _aggregate_group_flow(records, "theme", min_count=2)


def _fmt_compact_dollar(val: float) -> str:
    sign = "+" if val > 0 else ("-" if val < 0 else "")
    a = abs(val)
    if a >= 1e9:
        return f"{sign}${a / 1e9:.2f}B"
    if a >= 1e6:
        return f"{sign}${a / 1e6:.1f}M"
    if a >= 1e3:
        return f"{sign}${a / 1e3:.0f}K"
    return f"{sign}${a:.0f}"


def build_money_flow_commentary(
    sector_flow: List[Dict[str, Any]],
    theme_flow: List[Dict[str, Any]],
    records: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Synthesizes an institutional desk brief explaining where money is flowing, strongest/weakest sectors & themes."""
    eq_recs = [r for r in records if (r.get("sector") or "") != "Index / ETF"]
    etf_recs = [r for r in records if (r.get("sector") or "") == "Index / ETF"]

    eq_net_d = round(sum(float(r.get("net_delta_flow") or 0.0) for r in eq_recs), 0)
    etf_net_d = round(sum(float(r.get("net_delta_flow") or 0.0) for r in etf_recs), 0)
    eq_call_pct = round(float(np.mean([float(r.get("call_vol_pct") or 50.0) for r in eq_recs])), 1) if eq_recs else 50.0
    etf_call_pct = round(float(np.mean([float(r.get("call_vol_pct") or 50.0) for r in etf_recs])), 1) if etf_recs else 50.0

    if eq_net_d > 0 and etf_net_d < 0:
        regime_key = "HEDGED_BULL"
        regime_badge = "🛡️ Hedged Bull: Equity Accumulation + Index Hedging"
        regime_color = "#34d399"
    elif eq_net_d > 0 and etf_net_d >= 0:
        regime_key = "RISK_ON_ACCUMULATION"
        regime_badge = "🚀 Broad Risk-On Accumulation"
        regime_color = "#10b981"
    elif eq_net_d < 0 and etf_net_d < 0:
        regime_key = "RISK_OFF_DISTRIBUTION"
        regime_badge = "🚨 Broad Risk-Off Distribution"
        regime_color = "#f87171"
    elif eq_net_d < 0 and etf_net_d > 0:
        regime_key = "INDEX_SQUEEZE_NARROW"
        regime_badge = "⚠️ Narrow Index Bid / Stock Rotation Out"
        regime_color = "#f59e0b"
    else:
        regime_key = "SELECTIVE_ROTATION"
        regime_badge = "⚖️ Selective Sector & Theme Rotation"
        regime_color = "#38bdf8"

    named_sectors = [s for s in sector_flow if s.get("sector") not in ("Index / ETF", "Other")]
    named_themes = [t for t in theme_flow if t.get("theme") not in ("Rates, Bonds & Macro ETFs", "Other")]

    # Build shared macro/smart-money/VRP bullets
    div_bullet = (
        f"Macro Index vs. Single-Stock Divergence: Single stocks show {_fmt_compact_dollar(eq_net_d)} Net Δ ({eq_call_pct}% avg Call vol across {len(eq_recs)} stocks) vs. Index/ETFs at {_fmt_compact_dollar(etf_net_d)} Net Δ ({etf_call_pct}% Call vol across {len(etf_recs)} ETFs)."
    )
    sticky_top = sorted(named_themes, key=lambda x: (x["whale_sticky_count"], x["vanna_ignition_count"]), reverse=True)[:2]
    sticky_bullet = None
    if sticky_top and sticky_top[0]["whale_sticky_count"] > 0:
        st_str = ", ".join(f"{t['theme']} ({t['whale_sticky_count']} Sticky Whales, {t['vanna_ignition_count']} Vanna Ign)" for t in sticky_top)
        sticky_bullet = f"Overnight Smart-Money Footprints: Highest T+1 Open Interest retention is concentrated in {st_str}."

    rich_thms = sorted([t for t in named_themes if t["avg_clean_vrp"] > 0], key=lambda x: x["avg_clean_vrp"], reverse=True)[:2]
    cheap_thms = sorted([t for t in named_themes if t["avg_clean_vrp"] < 0], key=lambda x: x["avg_clean_vrp"])[:2]
    vrp_parts = []
    if rich_thms:
        vrp_parts.append("Richest VRP (credit-selling edge): " + ", ".join(f"{t['theme']} ({t['avg_clean_vrp']:+.1f})" for t in rich_thms))
    if cheap_thms:
        vrp_parts.append("Cheapest VRP (long convexity / debit edge): " + ", ".join(f"{t['theme']} ({t['avg_clean_vrp']:+.1f})" for t in cheap_thms))
    vrp_bullet = ("Volatility & VRP Regime: " + " | ".join(vrp_parts) + ".") if vrp_parts else None

    # Mode A: Today's Live Intraday Rotation (ranked by live_rotation_score — delta vs 5D baseline + live 1D %)
    live_strong_sec = sorted(named_sectors, key=lambda x: x.get("live_rotation_score", 0.0), reverse=True)[:3]
    live_weak_sec = sorted(named_sectors, key=lambda x: x.get("live_rotation_score", 0.0))[:3]
    live_strong_thm = sorted(named_themes, key=lambda x: x.get("live_rotation_score", 0.0), reverse=True)[:4]
    live_weak_thm = sorted(named_themes, key=lambda x: x.get("live_rotation_score", 0.0))[:4]
    live_bullets = []
    if live_strong_thm:
        t_str = ", ".join(
            f"{t['theme']} ({t['avg_ret_1d']:+.2f}% 1D, {t['avg_call_delta_5d']:+.1f}% ΔCall vs 5D, {_fmt_compact_dollar(t['net_delta_flow'])} Δ · {'/'.join(t['top_tickers'][:2])})"
            for t in live_strong_thm[:2]
        )
        s_str = ", ".join(f"{s['sector']} ({s['avg_ret_1d']:+.2f}% 1D, {s['live_rotation_score']:+.1f})" for s in live_strong_sec[:2])
        live_bullets.append(f"Rotating In Today (Live Flow Shift): Fresh bid accelerating in {t_str}" + (f" and sectors {s_str}." if s_str else "."))
    if live_weak_thm:
        w_str = ", ".join(
            f"{t['theme']} ({t['avg_ret_1d']:+.2f}% 1D, {t['avg_call_delta_5d']:+.1f}% ΔCall vs 5D, {_fmt_compact_dollar(t['net_delta_flow'])} Δ)"
            for t in live_weak_thm[:2]
        )
        ws_str = ", ".join(f"{s['sector']} ({s['avg_ret_1d']:+.2f}% 1D, {s['live_rotation_score']:+.1f})" for s in live_weak_sec[:2])
        live_bullets.append(f"Rotating Out Today (Fresh Hedging / Lagging): Relative selling & put tilt in {w_str}" + (f"; softest sectors: {ws_str}." if ws_str else "."))
    live_bullets.append(div_bullet)
    if sticky_bullet:
        live_bullets.append(sticky_bullet)
    if vrp_bullet:
        live_bullets.append(vrp_bullet)

    # Mode B: 5-Day Multi-Session Trend (ranked by strength_score)
    t5_strong_sec = sorted(named_sectors, key=lambda x: x["strength_score"], reverse=True)[:3]
    t5_weak_sec = sorted(named_sectors, key=lambda x: x["strength_score"])[:3]
    t5_strong_thm = sorted(named_themes, key=lambda x: x["strength_score"], reverse=True)[:4]
    t5_weak_thm = sorted(named_themes, key=lambda x: x["strength_score"])[:4]
    t5_bullets = []
    if t5_strong_thm:
        t_str = ", ".join(
            f"{t['theme']} ({_fmt_compact_dollar(t['net_delta_flow'])} Δ, {t['avg_call_vol_pct']}% Calls, {t['avg_ret_5d']:+.1f}% 5D · {'/'.join(t['top_tickers'][:2])})"
            for t in t5_strong_thm[:2]
        )
        s_str = ", ".join(f"{s['sector']} ({_fmt_compact_dollar(s['net_delta_flow'])})" for s in t5_strong_sec[:2])
        t5_bullets.append(f"5D Inflow Leaders (Multi-Session Trend): Capital concentrated in {t_str}" + (f" and sectors {s_str}." if s_str else "."))
    if t5_weak_thm:
        w_str = ", ".join(
            f"{t['theme']} ({_fmt_compact_dollar(t['net_delta_flow'])} Δ, {t['avg_call_vol_pct']}% Calls, {t['avg_ret_5d']:+.1f}% 5D)"
            for t in t5_weak_thm[:2]
        )
        ws_str = ", ".join(f"{s['sector']} ({_fmt_compact_dollar(s['net_delta_flow'])})" for s in t5_weak_sec[:2])
        t5_bullets.append(f"5D Rotation Out / Hedging: Persistent put hedging & outflows in {w_str}" + (f"; weakest sectors: {ws_str}." if ws_str else "."))
    t5_bullets.append(div_bullet)
    if sticky_bullet:
        t5_bullets.append(sticky_bullet)
    if vrp_bullet:
        t5_bullets.append(vrp_bullet)

    return _sanitize({
        "regime_key": regime_key,
        "regime_badge": regime_badge,
        "regime_color": regime_color,
        "single_stock_count": len(eq_recs),
        "single_stock_net_delta": eq_net_d,
        "single_stock_call_pct": eq_call_pct,
        "etf_count": len(etf_recs),
        "etf_net_delta": etf_net_d,
        "etf_call_pct": etf_call_pct,
        "strongest_sectors": live_strong_sec,
        "weakest_sectors": live_weak_sec,
        "strongest_themes": live_strong_thm,
        "weakest_themes": live_weak_thm,
        "bullets": live_bullets,
        "live_rotation": {
            "strongest_sectors": live_strong_sec,
            "weakest_sectors": live_weak_sec,
            "strongest_themes": live_strong_thm,
            "weakest_themes": live_weak_thm,
            "bullets": live_bullets,
        },
        "trend_5d": {
            "strongest_sectors": t5_strong_sec,
            "weakest_sectors": t5_weak_sec,
            "strongest_themes": t5_strong_thm,
            "weakest_themes": t5_weak_thm,
            "bullets": t5_bullets,
        },
    })


# ---------------------------------------------------------------------------
# 2. T+1 WHALE STICKINESS & MULTI-DAY REPEAT SWEEPER
# ---------------------------------------------------------------------------
def compute_whale_stickiness(hist_rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Verifies whether yesterday's unusual sweep turned into overnight Open Interest (Sticky Open)
    vs closed intraday (Day-Trade Close), plus counts 5-day repeat sweep streaks.
    """
    default_res = {
        "whale_stickiness_status": "NONE",
        "whale_stickiness_label": "",
        "whale_stickiness_pct": 0.0,
        "sticky_contract": None,
        "repeat_sweep_days": 0,
        "repeat_sweep_side": None,
    }
    if not hist_rows:
        return default_res

    recent = hist_rows[-5:]
    call_days = 0
    put_days = 0
    for row in recent:
        ucs = row.get("unusual_contracts") or []
        has_c = any((u.get("type") == "CALL") and ((u.get("volume") or 0) >= 200 or (u.get("est_premium") or 0) >= 25000) for u in ucs)
        has_p = any((u.get("type") == "PUT") and ((u.get("volume") or 0) >= 200 or (u.get("est_premium") or 0) >= 25000) for u in ucs)
        if has_c:
            call_days += 1
        if has_p:
            put_days += 1

    repeat_side = "CALL" if call_days >= put_days and call_days >= 2 else ("PUT" if put_days >= 2 else None)
    repeat_days = max(call_days, put_days) if repeat_side else max(call_days, put_days)

    if len(hist_rows) < 2:
        default_res["repeat_sweep_days"] = repeat_days
        default_res["repeat_sweep_side"] = repeat_side
        return default_res

    prev_row = hist_rows[-2]
    curr_row = hist_rows[-1]
    prev_ucs = [
        u for u in (prev_row.get("unusual_contracts") or [])
        if (u.get("volume") or 0) >= 200 or (u.get("est_premium") or 0) >= 35000
    ]
    if not prev_ucs:
        return {
            **default_res,
            "repeat_sweep_days": repeat_days,
            "repeat_sweep_side": repeat_side,
        }

    # Evaluate highest-premium sweep from T-1
    prev_top = max(prev_ucs, key=lambda u: float(u.get("est_premium") or 0.0))
    prev_sym = prev_top.get("contract")
    prev_side = prev_top.get("type", "CALL")
    prev_vol = max(1.0, float(prev_top.get("volume") or 1.0))
    prev_c_oi = float(prev_top.get("open_interest") or 0.0)

    curr_ucs = curr_row.get("unusual_contracts") or []
    exact_match = next((u for u in curr_ucs if prev_sym and u.get("contract") == prev_sym), None)

    if exact_match is not None:
        curr_c_oi = float(exact_match.get("open_interest") or 0.0)
        delta_oi = curr_c_oi - prev_c_oi
        sticky_pct = round(max(0.0, min(150.0, (delta_oi / prev_vol) * 100.0)), 1)
    else:
        if prev_side == "CALL":
            agg_delta = float(curr_row.get("total_call_oi") or 0.0) - float(prev_row.get("total_call_oi") or 0.0)
        else:
            agg_delta = float(curr_row.get("total_put_oi") or 0.0) - float(prev_row.get("total_put_oi") or 0.0)
        sticky_pct = round(max(0.0, min(150.0, (agg_delta / prev_vol) * 100.0)), 1)

    if sticky_pct >= 65.0:
        status = "CONFIRMED_OPEN"
        label = f"Sticky Open {sticky_pct:.0f}% ({prev_side})"
    elif sticky_pct >= 30.0:
        status = "PARTIAL_HOLD"
        label = f"Partial Hold {sticky_pct:.0f}% ({prev_side})"
    else:
        status = "DAY_TRADE_CLOSE"
        label = f"Unwound {sticky_pct:.0f}% ({prev_side})"

    return {
        "whale_stickiness_status": status,
        "whale_stickiness_label": label,
        "whale_stickiness_pct": sticky_pct,
        "sticky_contract": {
            "contract": prev_sym,
            "type": prev_side,
            "strike": prev_top.get("strike"),
            "expiration": prev_top.get("expiration"),
            "prev_vol": int(prev_vol),
            "prev_prem": float(prev_top.get("est_premium") or 0.0),
        },
        "repeat_sweep_days": repeat_days,
        "repeat_sweep_side": repeat_side,
    }


# ---------------------------------------------------------------------------
# 3. ZERO-LATENCY CROSS-ENGINE CONFLUENCE MAP
# ---------------------------------------------------------------------------
def load_cross_engine_confluence_map() -> Dict[str, Dict[str, Any]]:
    conf: Dict[str, Dict[str, Any]] = {}

    def _entry(sym: str) -> Dict[str, Any]:
        return conf.setdefault(sym, {})

    # 1. Market Profile (VAL/VAH/POC & OTF Control)
    mp_path = os.path.join(DATA_DIR, "market_profile_screener.json")
    if os.path.exists(mp_path):
        try:
            with open(mp_path, "r") as f:
                mp = json.load(f)
            for s in mp.get("stocks") or []:
                sym = str(s.get("ticker") or "").upper().strip()
                if not sym:
                    continue
                tpo = s.get("tpo_summary") or {}
                otf_dir = ""
                if isinstance(tpo, dict):
                    otf_obj = tpo.get("otf_control") or {}
                    if isinstance(otf_obj, dict):
                        otf_dir = str(otf_obj.get("control_bias") or otf_obj.get("dominant_side") or "").upper()
                _entry(sym)["mp"] = {
                    "va_state": s.get("va_migration_state"),
                    "is_val_pullback": bool(s.get("is_val_pullback")),
                    "is_vah_pullback": bool(s.get("is_vah_pullback")),
                    "amt_score": float(s.get("amt_score") or 0.0),
                    "otf_dir": otf_dir,
                    "playbook": s.get("playbook_label"),
                }
        except Exception:
            pass

    # 2. Wyckoff Phase
    wy_path = os.path.join(DATA_DIR, "wyckoff_screener.json")
    if os.path.exists(wy_path):
        try:
            with open(wy_path, "r") as f:
                wy = json.load(f)
            for s in wy.get("stocks") or []:
                sym = str(s.get("ticker") or "").upper().strip()
                if not sym:
                    continue
                ps = s.get("primary_setup") or {}
                _entry(sym)["wyckoff"] = {
                    "phase_letter": s.get("phase_letter"),
                    "phase": s.get("wyckoff_phase"),
                    "direction": str(ps.get("direction") or "").upper(),
                    "score": float(s.get("wyckoff_score") or 0.0),
                    "setup": ps.get("name"),
                }
        except Exception:
            pass

    # 3. Candlestick Pattern Engine
    cs_path = os.path.join(DATA_DIR, "candlestick_screener_cache.json")
    if os.path.exists(cs_path):
        try:
            with open(cs_path, "r") as f:
                cs = json.load(f)
            for m in cs.get("matches") or []:
                if m.get("type") not in ("bullish", "bearish"):
                    continue
                sym = str(m.get("ticker") or "").upper().strip()
                if not sym:
                    continue
                prev = _entry(sym).get("candlestick")
                if (prev is None) or float(m.get("conviction") or 0.0) > float(prev.get("conviction") or 0.0):
                    _entry(sym)["candlestick"] = {
                        "pattern_name": m.get("pattern_name"),
                        "type": m.get("type"),
                        "reliability": m.get("reliability"),
                        "conviction": float(m.get("conviction") or 0.0),
                    }
        except Exception:
            pass

    # 4. Gann Wheel v4.0
    gn_path = os.path.join(DATA_DIR, "gann_screener.json")
    if os.path.exists(gn_path):
        try:
            with open(gn_path, "r") as f:
                gn = json.load(f)
            for s in gn.get("stocks") or []:
                sym = str(s.get("ticker") or "").upper().strip()
                if not sym:
                    continue
                _entry(sym)["gann"] = {
                    "direction": str(s.get("direction") or "").upper(),
                    "above_1x1": bool(s.get("above_1x1")),
                    "price_time_locked": bool(s.get("price_time_locked")),
                    "setup": s.get("setup_name"),
                    "conviction": float(s.get("conviction") or 0.0),
                }
        except Exception:
            pass

    # 5. DeepVue RS Rating & VCP
    dv_path = os.path.join(PUBLIC_DIR, "deepvue_results.json")
    if os.path.exists(dv_path):
        try:
            with open(dv_path, "r") as f:
                dv = json.load(f)
            for key in ("leaders", "all_stocks", "stocks"):
                items = dv.get(key)
                if not isinstance(items, list):
                    continue
                for s in items:
                    sym = str(s.get("ticker") or "").upper().strip()
                    if not sym:
                        continue
                    _entry(sym)["deepvue"] = {
                        "rs_rating": float(s.get("rs_rating") or s.get("rs_score") or 0.0),
                        "vcp_setup": bool(s.get("vcp_setup")),
                        "is_uptrend": bool(s.get("is_uptrend")),
                    }
        except Exception:
            pass

    return conf


def evaluate_ticker_confluence(sym: str, options_bias: str, conf_map: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    raw = conf_map.get(sym.upper()) or {}
    if not raw:
        return {
            "confluence_badges": [],
            "confluence_count": 0,
            "confluence_score": 0,
            "has_super_confluence": False,
            "confluence_detail": {},
        }

    is_bull = options_bias == "BULLISH"
    is_bear = options_bias == "BEARISH"
    badges: List[str] = []
    aligned = 0

    mp = raw.get("mp")
    if mp:
        mp_bull = mp.get("is_val_pullback") or ("BUY" in str(mp.get("otf_dir", ""))) or ("HIGHER" in str(mp.get("va_state", "")).upper())
        mp_bear = mp.get("is_vah_pullback") or ("SELL" in str(mp.get("otf_dir", ""))) or ("LOWER" in str(mp.get("va_state", "")).upper())
        if (is_bull and mp_bull) or (is_bear and mp_bear):
            aligned += 1
            if mp.get("is_val_pullback"):
                badges.append("MP VAL Defense")
            elif mp.get("is_vah_pullback"):
                badges.append("MP VAH Rejection")
            elif "BUY" in str(mp.get("otf_dir", "")):
                badges.append("MP OTF Buyers")
            elif "SELL" in str(mp.get("otf_dir", "")):
                badges.append("MP OTF Sellers")
            else:
                badges.append(f"MP {mp.get('va_state') or 'Aligned'}")

    wy = raw.get("wyckoff")
    if wy and float(wy.get("score") or 0.0) >= 65.0:
        wy_dir = wy.get("direction", "")
        if (is_bull and wy_dir == "BULLISH") or (is_bear and wy_dir == "BEARISH"):
            aligned += 1
            badges.append(f"Wyckoff Ph {wy.get('phase_letter') or 'Setup'}")

    cs = raw.get("candlestick")
    if cs and float(cs.get("conviction") or 0.0) >= 60.0:
        cs_t = cs.get("type")
        if (is_bull and cs_t == "bullish") or (is_bear and cs_t == "bearish"):
            aligned += 1
            badges.append(str(cs.get("pattern_name") or "Candle Signal"))

    gn = raw.get("gann")
    if gn and float(gn.get("conviction") or 0.0) >= 68.0:
        gn_dir = gn.get("direction", "")
        if (is_bull and (gn_dir == "BULLISH" or gn.get("above_1x1"))) or (is_bear and gn_dir == "BEARISH"):
            aligned += 1
            badges.append("Gann P=T Lock" if gn.get("price_time_locked") else "Gann 1x1 Align")

    dv = raw.get("deepvue")
    if dv:
        rs = float(dv.get("rs_rating") or 0.0)
        if is_bull and (rs >= 85.0 or dv.get("vcp_setup")):
            aligned += 1
            badges.append(f"RS {int(round(rs))}" if rs >= 85 else "DeepVue VCP")

    score = min(100, aligned * 26)
    return {
        "confluence_badges": badges[:5],
        "confluence_count": aligned,
        "confluence_score": score,
        "has_super_confluence": aligned >= 2,
        "confluence_detail": raw,
    }


# ---------------------------------------------------------------------------
# 4. TOP-150 LIVE RTH CHAIN REFRESH (ALPACA + YFINANCE FALLBACK)
# ---------------------------------------------------------------------------
def load_rth_live_overlay() -> Dict[str, Any]:
    if os.path.exists(RTH_OVERLAY_PATH):
        try:
            with open(RTH_OVERLAY_PATH, "r") as f:
                data = json.load(f)
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {"updated_at": None, "tickers_refreshed": 0, "live_rth_active": False, "by_ticker": {}}


def _fetch_yfinance_chain(sym: str, spot_hint: float = 0.0):
    import yfinance as yf
    tk = yf.Ticker(sym)
    spot = spot_hint
    try:
        fi = tk.fast_info
        lp = fi.get("lastPrice") or fi.get("regularMarketPrice")
        if lp and float(lp) > 0:
            spot = float(lp)
    except Exception:
        pass
    if spot <= 0:
        try:
            h = tk.history(period="5d", interval="1d")
            if not h.empty:
                spot = float(h["Close"].iloc[-1])
        except Exception:
            pass
    if spot <= 0:
        return None, 0.0

    exps = list(tk.options or [])
    if not exps:
        return None, spot

    today_d = datetime.date.today()
    sel_exps = []
    far_added = 0
    for exp_s in exps:
        try:
            dte = (datetime.datetime.strptime(exp_s, "%Y-%m-%d").date() - today_d).days
        except Exception:
            continue
        if 0 <= dte <= 50:
            sel_exps.append(exp_s)
        elif 55 <= dte <= 125 and far_added < 2:
            sel_exps.append(exp_s)
            far_added += 1
    if not sel_exps:
        sel_exps = exps[:4]
    sel_exps = sel_exps[:7]

    frames = []
    for exp_s in sel_exps:
        try:
            ch = tk.option_chain(exp_s)
            for opt_type, df_part in (("calls", ch.calls), ("puts", ch.puts)):
                if df_part is None or df_part.empty:
                    continue
                part = df_part.copy()
                part["optionType"] = opt_type
                part["expiration"] = exp_s
                frames.append(part)
        except Exception:
            continue
    if not frames:
        return None, spot
    return pd.concat(frames, ignore_index=True), spot


def run_rth_top_live_refresh(top_n: int = 250) -> Dict[str, Any]:
    """Refreshes Top-N active optionable stocks with live NBBO quotes, Dealer Walls, Gamma Flip, IV90 Term Slope, and Best Spreads."""
    t0 = time.time()
    if not os.path.exists(DB_PATH):
        return {"error": "Options DB missing", "tickers_refreshed": 0}

    try:
        from dotenv import load_dotenv
        app_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        load_dotenv(os.path.join(app_root, ".env"))
        load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))
    except Exception:
        pass

    import sys
    backend_dir = os.path.dirname(os.path.abspath(__file__))
    if backend_dir not in sys.path:
        sys.path.insert(0, backend_dir)
    import options_dumper as od

    od.init_db()
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT MAX(date) FROM options_daily_summary")
    r_dt = cur.fetchone()
    latest_date = r_dt[0] if r_dt and r_dt[0] else od._today_cst_str()

    cur.execute(
        """
        SELECT ticker, spot_price
        FROM options_daily_summary
        WHERE date = ?
        ORDER BY COALESCE(total_vol, 0) DESC, COALESCE(total_oi, 0) DESC
        LIMIT ?
        """,
        (latest_date, int(top_n)),
    )
    top_rows = cur.fetchall()
    conn.close()

    targets = [str(r[0]).upper().strip() for r in top_rows if r and r[0]]
    spot_hints = {str(r[0]).upper().strip(): float(r[1] or 0.0) for r in top_rows if r and r[0]}
    if not targets:
        return {"error": "No tickers on latest_date", "tickers_refreshed": 0}

    prev_skew_map = od._load_prev_skew_map()
    saved_records: List[Dict[str, Any]] = []
    alpaca_success_syms = set()
    day_change_pct_map: Dict[str, float] = {}

    # Path A: Fast Alpaca HTTP batch snapshots (0..125 DTE so both GEX walls & IV90 populate)
    headers = od._get_alpaca_headers()
    if headers:
        try:
            session = od._new_alpaca_session(pool_size=20)
            data_lim = od._RateLimiter(175)
            trad_lim = od._RateLimiter(175)
            spot_map = od._fetch_alpaca_spot_map_http(targets, session, headers, data_lim)
            if tradier_client is not None and tradier_client.is_configured():
                try:
                    tq_map = tradier_client.get_quotes(targets, priority="background")
                    for tk_q, qv in tq_map.items():
                        if qv and qv.get("price", 0.0) > 0:
                            spot_map[tk_q] = float(qv["price"])
                            if qv.get("change_pct") is not None:
                                day_change_pct_map[tk_q] = round(float(qv["change_pct"]), 2)
                except Exception:
                    pass
            today_d = od._now_cst().date()
            gte_s = today_d.strftime("%Y-%m-%d")
            lte_s = (today_d + datetime.timedelta(days=125)).strftime("%Y-%m-%d")

            contracts_by_tk: Dict[str, list] = {}
            oi_sum_by_tk: Dict[str, float] = {}
            target_set = set(targets)

            def _fetch_chunk_contracts(sym_chunk):
                alp_syms = [s.replace("-", ".") for s in sym_chunk]
                token = None
                for _ in range(25):
                    params = {
                        "underlying_symbols": ",".join(alp_syms),
                        "expiration_date_gte": gte_s,
                        "expiration_date_lte": lte_s,
                        "status": "active",
                        "limit": 10000,
                    }
                    if token:
                        params["page_token"] = token
                    j = od._alpaca_http_get(
                        session,
                        "https://paper-api.alpaca.markets/v2/options/contracts",
                        params=params,
                        headers=headers,
                        limiter=trad_lim,
                        timeout=25,
                    )
                    if not isinstance(j, dict):
                        break
                    for c in (j.get("option_contracts") or []):
                        und = str(c.get("underlying_symbol") or "").upper().replace(".", "-")
                        if und not in target_set or und not in spot_map:
                            continue
                        try:
                            strike = float(c.get("strike_price") or 0.0)
                        except Exception:
                            strike = 0.0
                        if strike <= 0:
                            continue
                        try:
                            oi = float(c.get("open_interest") or 0.0)
                        except Exception:
                            oi = 0.0
                        try:
                            close_px = float(c.get("close_price") or 0.0)
                        except Exception:
                            close_px = 0.0
                        opt_t = "calls" if str(c.get("type", "")).lower() == "call" else "puts"
                        contracts_by_tk.setdefault(und, []).append((c.get("symbol"), opt_t, strike, str(c.get("expiration_date") or ""), oi, close_px))
                        oi_sum_by_tk[und] = oi_sum_by_tk.get(und, 0.0) + oi
                    token = j.get("next_page_token")
                    if not token:
                        break

            chunks = [targets[i:i + 15] for i in range(0, len(targets), 15)]
            with ThreadPoolExecutor(max_workers=8) as ex:
                list(ex.map(_fetch_chunk_contracts, chunks))

            # Select 0-50 DTE representative contracts + up to 4 near-ATM 60-125 DTE contracts for IV90
            needed = set()
            for tk, c_list in contracts_by_tk.items():
                sp = spot_map[tk]
                for cs in od._select_representative_contracts(c_list, sp, today_d, oi_sum_by_tk.get(tk, 0.0)):
                    needed.add(cs)
                far_c = []
                for tup in c_list:
                    try:
                        dte = (datetime.datetime.strptime(tup[3], "%Y-%m-%d").date() - today_d).days
                    except Exception:
                        dte = 0
                    if 60 <= dte <= 125 and abs(tup[2] - sp) / max(sp, 1.0) <= 0.08:
                        far_c.append(tup)
                for tup in sorted(far_c, key=lambda x: abs(x[2] - sp))[:4]:
                    needed.add(tup[0])

            needed_list = list(needed)
            snap_chunks = [needed_list[i:i + 100] for i in range(0, len(needed_list), 100)]
            snaps: Dict[str, dict] = {}
            with ThreadPoolExecutor(max_workers=8) as ex:
                futs = [ex.submit(od._fetch_snapshot_chunk_with_fallback, chk, session, headers, data_lim) for chk in snap_chunks]
                for fut in as_completed(futs):
                    try:
                        res = fut.result()
                        if res:
                            snaps.update(res)
                    except Exception:
                        pass

            for tk, c_list in contracts_by_tk.items():
                sp = spot_map.get(tk) or spot_hints.get(tk, 0.0)
                if sp <= 0:
                    continue
                rows = []
                for (c_sym, opt_type, strike, exp_str, oi, close_px) in c_list:
                    sn = snaps.get(c_sym) or {}
                    db = sn.get("dailyBar") or {}
                    pdb = sn.get("prevDailyBar") or {}
                    lq = sn.get("latestQuote") or {}
                    lt = sn.get("latestTrade") or {}
                    try:
                        iv_v = float(sn["impliedVolatility"]) if sn.get("impliedVolatility") is not None else np.nan
                    except Exception:
                        iv_v = np.nan
                    vol_v = int(float(db.get("v") or pdb.get("v") or 0.0))
                    bid_v = float(lq.get("bp") or 0.0)
                    ask_v = float(lq.get("ap") or 0.0)
                    last_v = float(lt.get("p") or db.get("c") or pdb.get("c") or close_px or 0.0)
                    if last_v <= 0 and bid_v > 0 and ask_v > 0:
                        last_v = 0.5 * (bid_v + ask_v)
                    rows.append({
                        "contractSymbol": c_sym, "optionType": opt_type, "strike": strike, "expiration": exp_str,
                        "openInterest": oi, "volume": vol_v, "bid": bid_v, "ask": ask_v, "lastPrice": last_v,
                        "impliedVolatility": iv_v,
                    })
                if not rows:
                    continue
                cdf = pd.DataFrame(rows)
                rec = od.process_single_chain(tk, cdf, sp, latest_date, prev_skew_map=prev_skew_map)
                if rec:
                    saved_records.append(rec)
                    alpaca_success_syms.add(tk)
        except Exception as e:
            print(f"[RTH Options Refresh] Alpaca wave warning: {e}")

    # Path B: Tradier Production real-time fallback -> YFinance if any top-25 tickers missed Alpaca
    missing_top = [tk for tk in targets[:25] if tk not in alpaca_success_syms]
    if missing_top:
        def _fallback_worker(tk):
            if tradier_client is not None and tradier_client.is_configured():
                try:
                    cdf, sp = tradier_client.get_option_chain_df(
                        tk,
                        max_dte=50,
                        include_far_iv90=True,
                        max_expirations=6,
                        spot_hint=spot_hints.get(tk, 0.0),
                        priority="background",
                    )
                    if cdf is not None and not cdf.empty and sp > 0:
                        rec = od.process_single_chain(tk, cdf, sp, latest_date, prev_skew_map=prev_skew_map)
                        if rec:
                            return rec
                except Exception:
                    pass
            try:
                cdf, sp = _fetch_yfinance_chain(tk, spot_hints.get(tk, 0.0))
                if cdf is not None and not cdf.empty and sp > 0:
                    return od.process_single_chain(tk, cdf, sp, latest_date, prev_skew_map=prev_skew_map)
            except Exception:
                pass
            return None

        with ThreadPoolExecutor(max_workers=4) as ex:
            for rec in ex.map(_fallback_worker, missing_top):
                if rec:
                    saved_records.append(rec)

    if saved_records:
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        od._save_records(cur, saved_records)
        conn.commit()
        conn.close()

    by_ticker = {}
    for r in saved_records:
        try:
            sp_obj = json.loads(r["best_spread_json"]) if r.get("best_spread_json") else None
        except Exception:
            sp_obj = None
        by_ticker[r["ticker"]] = {
            "spot_price": r["spot_price"],
            "day_change_pct": day_change_pct_map.get(r["ticker"]),
            "total_vol": r["total_vol"],
            "call_vol_pct": r["call_vol_pct"],
            "atm_iv_30d": r["atm_iv_30d"],
            "net_gex": r["net_gex"],
            "max_pain": r["max_pain"],
            "call_wall": r.get("call_wall"),
            "put_wall": r.get("put_wall"),
            "gamma_flip": r.get("gamma_flip"),
            "iv_90d": r.get("iv_90d"),
            "term_slope": r.get("term_slope"),
            "opex_gex_pct": r.get("opex_gex_pct"),
            "best_spread": sp_obj,
        }

    overlay_payload = _sanitize({
        "updated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "updated_epoch": round(time.time(), 1),
        "refresh_interval_sec": 240,
        "feed_source": "ALPACA_BATCH+TRADIER_NBBO",
        "latest_date": latest_date,
        "tickers_requested": len(targets),
        "tickers_refreshed": len(saved_records),
        "duration_sec": round(time.time() - t0, 2),
        "live_rth_active": True,
        "by_ticker": by_ticker,
    })
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(RTH_OVERLAY_PATH, "w") as f:
        json.dump(overlay_payload, f)
    print(f"[RTH Options Refresh] Updated {len(saved_records)}/{len(targets)} leaders in {overlay_payload['duration_sec']}s.")
    return overlay_payload


# ---------------------------------------------------------------------------
# 5. UNIFIED WALK-FORWARD OOS CALIBRATION + FEEDBACK LOOP
# ---------------------------------------------------------------------------
def _load_feedback_entries() -> List[Dict[str, Any]]:
    if os.path.exists(SETUP_FEEDBACK_PATH):
        try:
            with open(SETUP_FEEDBACK_PATH, "r") as f:
                data = json.load(f)
            if isinstance(data, list):
                return data
        except Exception:
            pass
    return []


def record_options_setup_feedback(ticker: str, setup_key: str, label: str, score: float = 0.0) -> Dict[str, Any]:
    entries = _load_feedback_entries()
    entries.append({
        "ts": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "ticker": str(ticker).upper().strip(),
        "setup_key": str(setup_key).upper().strip(),
        "label": str(label).upper().strip(),
        "score": float(score or 0.0),
    })
    entries = entries[-500:]
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(SETUP_FEEDBACK_PATH, "w") as f:
        json.dump(entries, f)

    summary = {
        "total": len(entries),
        "confirmed_winners": sum(1 for e in entries if e.get("label") == "CONFIRMED_WINNER"),
        "false_positives": sum(1 for e in entries if e.get("label") == "FALSE_POSITIVE"),
    }
    if os.path.exists(UNIFIED_CAL_PATH):
        try:
            with open(UNIFIED_CAL_PATH, "r") as f:
                cal = json.load(f)
            cal["feedback_summary"] = summary
            cal["recent_feedback"] = entries[-25:]
            with open(UNIFIED_CAL_PATH, "w") as f:
                json.dump(cal, f)
        except Exception:
            pass
    return summary


def load_options_unified_calibration() -> Dict[str, Any]:
    if os.path.exists(UNIFIED_CAL_PATH):
        try:
            with open(UNIFIED_CAL_PATH, "r") as f:
                data = json.load(f)
            if isinstance(data, dict) and data.get("setups"):
                return data
        except Exception:
            pass
    return {"generated_at": None, "setups": {}, "feedback_summary": {"total": 0, "confirmed_winners": 0, "false_positives": 0}}


def run_options_unified_calibration() -> Dict[str, Any]:
    """Walk-forward chronological OOS validation across options_daily_summary x DuckDB OHLCV."""
    t0 = time.time()
    if not os.path.exists(DB_PATH) or not os.path.exists(LAKEHOUSE_PATH):
        return load_options_unified_calibration()

    import duckdb
    conn = sqlite3.connect(DB_PATH)
    df_opt = pd.read_sql_query(
        """
        SELECT date, ticker, spot_price, total_call_oi, total_put_oi, total_oi,
               total_vol, call_vol_pct, pcr_vol, atm_iv_30d, skew_25d, net_gex, max_pain,
               unusual_contracts_json
        FROM options_daily_summary
        WHERE total_vol >= 250
        ORDER BY ticker, date ASC
        """,
        conn,
    )
    conn.close()

    if df_opt.empty:
        return load_options_unified_calibration()

    # Previous day OI/unusual features per ticker
    df_opt["prev_call_oi"] = df_opt.groupby("ticker")["total_call_oi"].shift(1)
    df_opt["prev_unusual"] = df_opt.groupby("ticker")["unusual_contracts_json"].shift(1)
    df_opt["call_oi_1d"] = df_opt["total_call_oi"] - df_opt["prev_call_oi"]

    def _is_sticky_call(row) -> bool:
        try:
            ucs = json.loads(row["prev_unusual"]) if isinstance(row["prev_unusual"], str) and row["prev_unusual"] else []
            call_ucs = [u for u in ucs if u.get("type") == "CALL" and (u.get("volume") or 0) >= 250]
            if not call_ucs:
                return False
            top_v = max(float(u.get("volume") or 1.0) for u in call_ucs)
            return float(row["call_oi_1d"] or 0.0) >= 0.50 * top_v
        except Exception:
            return False

    df_opt["is_sticky_call"] = df_opt.apply(_is_sticky_call, axis=1)

    min_d = str(df_opt["date"].min())
    con_l = duckdb.connect()
    q_ohlcv = f"""
    WITH base AS (
        SELECT UPPER(Ticker) AS ticker,
               strftime(CAST(Date AS DATE), '%Y-%m-%d') AS date,
               Close,
               AVG(Close) OVER (PARTITION BY Ticker ORDER BY Date ROWS BETWEEN 19 PRECEDING AND CURRENT ROW) AS sma20,
               AVG(Close) OVER (PARTITION BY Ticker ORDER BY Date ROWS BETWEEN 49 PRECEDING AND CURRENT ROW) AS sma50,
               AVG(Close) OVER (PARTITION BY Ticker ORDER BY Date ROWS BETWEEN 199 PRECEDING AND CURRENT ROW) AS sma200,
               LEAD(Close, 5) OVER (PARTITION BY Ticker ORDER BY Date) AS c_p5,
               LEAD(Close, 10) OVER (PARTITION BY Ticker ORDER BY Date) AS c_p10,
               MIN(Low) OVER (PARTITION BY Ticker ORDER BY Date ROWS BETWEEN 1 FOLLOWING AND 5 FOLLOWING) AS min_l5
        FROM '{LAKEHOUSE_PATH}'
        WHERE Date >= DATE '{min_d}' - INTERVAL 280 DAY AND Close > 0
    )
    SELECT ticker, date, Close AS px, sma20, sma50, sma200,
           ((c_p5 - Close) / Close) * 100.0 AS ret_5d,
           ((c_p10 - Close) / Close) * 100.0 AS ret_10d,
           ((min_l5 - Close) / Close) * 100.0 AS mdd_5d
    FROM base
    WHERE date >= '{min_d}' AND c_p5 IS NOT NULL
    """
    df_eq = con_l.execute(q_ohlcv).df()
    con_l.close()

    spy_df = df_eq[df_eq["ticker"] == "SPY"][["date", "ret_5d", "ret_10d"]].rename(columns={"ret_5d": "spy_5d", "ret_10d": "spy_10d"})
    df_m = df_opt.merge(df_eq, on=["ticker", "date"], how="inner").merge(spy_df, on="date", how="left")
    df_m["spy_5d"] = df_m["spy_5d"].fillna(0.0)
    df_m["spy_10d"] = df_m["spy_10d"].fillna(0.0)
    df_m["alpha_5d"] = df_m["ret_5d"] - df_m["spy_5d"]
    df_m["alpha_10d"] = df_m["ret_10d"] - df_m["spy_10d"]
    df_m = df_m[(df_m["ret_5d"].abs() < 80.0)].copy()

    dates_sorted = sorted(df_m["date"].unique().tolist())
    split_idx = max(1, int(len(dates_sorted) * 0.60))
    train_dates = set(dates_sorted[:split_idx])
    oos_dates = set(dates_sorted[split_idx:]) if split_idx < len(dates_sorted) else set(dates_sorted[-3:])

    is_stage2 = (df_m["px"] > df_m["sma50"]) & (df_m["sma50"] > df_m["sma200"])
    near_20 = (df_m["px"] - df_m["sma20"]).abs() / df_m["sma20"].clip(lower=1.0) <= 0.035

    setup_masks = {
        "WHALE_STICKY_OPEN": df_m["is_sticky_call"] & (df_m["call_vol_pct"] >= 55.0),
        "PUT_WALL_DEFENSE": (df_m["net_gex"] >= 0.0) & near_20 & (df_m["call_vol_pct"] >= 55.0),
        "GAMMA_UNCLENCH": (df_m["net_gex"].abs() >= 1.5) & (df_m["total_vol"] >= 2500),
        "SUPER_CONFLUENCE": is_stage2 & (df_m["call_vol_pct"] >= 60.0) & (df_m["total_vol"] >= 1500) & (df_m["atm_iv_30d"] <= 0.85),
    }

    def _stats(sub: pd.DataFrame) -> Dict[str, Any]:
        if sub.empty:
            return {"n": 0, "win_rate_5d": 0.0, "avg_ret_5d": 0.0, "alpha_5d": 0.0, "beat_spy_5d": 0.0, "avg_mdd_5d": 0.0}
        return {
            "n": int(len(sub)),
            "win_rate_5d": round(float((sub["ret_5d"] > 0).mean() * 100.0), 1),
            "avg_ret_5d": round(float(sub["ret_5d"].mean()), 2),
            "alpha_5d": round(float(sub["alpha_5d"].mean()), 2),
            "beat_spy_5d": round(float((sub["alpha_5d"] > 0).mean() * 100.0), 1),
            "avg_mdd_5d": round(float(sub["mdd_5d"].mean()), 2),
        }

    setups_out = {}
    for k, mask in setup_masks.items():
        sub = df_m[mask]
        setups_out[k] = {
            "train": _stats(sub[sub["date"].isin(train_dates)]),
            "oos": _stats(sub[sub["date"].isin(oos_dates)]),
            "all": _stats(sub),
        }

    fb = _load_feedback_entries()
    cal_payload = _sanitize({
        "generated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "duration_sec": round(time.time() - t0, 2),
        "total_rows_evaluated": int(len(df_m)),
        "dates_count": len(dates_sorted),
        "train_dates": len(train_dates),
        "oos_dates": len(oos_dates),
        "setups": setups_out,
        "feedback_summary": {
            "total": len(fb),
            "confirmed_winners": sum(1 for e in fb if e.get("label") == "CONFIRMED_WINNER"),
            "false_positives": sum(1 for e in fb if e.get("label") == "FALSE_POSITIVE"),
        },
        "recent_feedback": fb[-25:],
    })
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(UNIFIED_CAL_PATH, "w") as f:
        json.dump(cal_payload, f)
    print(f"[Options Unified Calibrator] Done in {cal_payload['duration_sec']}s across {len(df_m):,} rows.")
    return cal_payload
