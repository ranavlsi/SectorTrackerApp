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
RTH_FLOW_TAPE_PATH = os.path.join(DATA_DIR, "options_rth_flow_tape.json")
RTH_GAMMA_TAPE_PATH = os.path.join(DATA_DIR, "options_rth_gamma_tape.json")
RTH_VELOCITY_TAPE_PATH = os.path.join(DATA_DIR, "options_rth_velocity_tape.json")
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
    "IGV": "Technology",
    "SMH": "Technology",
    "SOXX": "Technology",
    "HACK": "Technology",
    "CIBR": "Technology",
    "SKYY": "Technology",
    "CLOU": "Technology",
    "XLF": "Financial Services",
    "KRE": "Financial Services",
    "KBE": "Financial Services",
    "XLE": "Energy",
    "XOP": "Energy",
    "OIH": "Energy",
    "XLV": "Healthcare",
    "XBI": "Healthcare",
    "IBB": "Healthcare",
    "XLI": "Industrials",
    "ITA": "Industrials",
    "XLY": "Consumer Cyclical",
    "XHB": "Consumer Cyclical",
    "XRT": "Consumer Cyclical",
    "XLP": "Consumer Defensive",
    "XLU": "Utilities",
    "TAN": "Utilities",
    "URA": "Utilities",
    "XLB": "Basic Materials",
    "GDX": "Basic Materials",
    "XME": "Basic Materials",
    "XLRE": "Real Estate",
    "XLC": "Communication Services",
}


def _norm_sec_label(val: Any) -> str:
    """Normalize tuple/list/string sector values into clean GICS sector names (never raw tuples)."""
    if isinstance(val, (tuple, list)) and len(val) > 0:
        code = str(val[0] or "").upper().strip()
        if code in _SECTOR_ETF_TO_GICS:
            return _SECTOR_ETF_TO_GICS[code]
        return str(val[1] if len(val) > 1 and val[1] else val[0]).strip()
    s = str(val or "").strip()
    if s.startswith("(") and s.endswith(")"):
        parts = re.findall(r"""['"]([^'"]+)['"]""", s)
        if parts:
            code = parts[0].upper().strip()
            if code in _SECTOR_ETF_TO_GICS:
                return _SECTOR_ETF_TO_GICS[code]
            return (parts[1] if len(parts) > 1 else parts[0]).strip()
    return _SECTOR_ETF_TO_GICS.get(s.upper(), s)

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
        mapped = _norm_sec_label(val)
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
        mapped = _norm_sec_label(val)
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
        "campaign_stage": "NONE",
        "cumulative_5d_prem": 0.0,
        "oi_trend_str": "",
    }
    if not hist_rows:
        return default_res

    recent = hist_rows[-5:]
    call_days = 0
    put_days = 0
    cum_call_prem = 0.0
    cum_put_prem = 0.0
    call_top_strikes: List[float] = []
    for row in recent:
        ucs = row.get("unusual_contracts") or []
        c_ucs = [u for u in ucs if (u.get("type") == "CALL") and ((u.get("volume") or 0) >= 200 or (u.get("est_premium") or 0) >= 25000)]
        p_ucs = [u for u in ucs if (u.get("type") == "PUT") and ((u.get("volume") or 0) >= 200 or (u.get("est_premium") or 0) >= 25000)]
        if c_ucs:
            call_days += 1
            cum_call_prem += sum(float(u.get("est_premium") or 0.0) for u in c_ucs)
            top_c = max(c_ucs, key=lambda u: float(u.get("est_premium") or 0.0))
            if top_c.get("strike"):
                call_top_strikes.append(float(top_c["strike"]))
        if p_ucs:
            put_days += 1
            cum_put_prem += sum(float(u.get("est_premium") or 0.0) for u in p_ucs)

    repeat_side = "CALL" if call_days >= put_days and call_days >= 2 else ("PUT" if put_days >= 2 else None)
    repeat_days = max(call_days, put_days) if repeat_side else max(call_days, put_days)
    cum_5d_prem = round(cum_call_prem if (repeat_side == "CALL" or cum_call_prem >= cum_put_prem) else cum_put_prem, 0)
    strikes_stepped_up = bool(len(call_top_strikes) >= 2 and call_top_strikes[-1] > call_top_strikes[0])

    if len(hist_rows) < 2:
        default_res["repeat_sweep_days"] = repeat_days
        default_res["repeat_sweep_side"] = repeat_side
        default_res["cumulative_5d_prem"] = cum_5d_prem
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
            "cumulative_5d_prem": cum_5d_prem,
        }

    # Evaluate highest-premium sweep from T-1
    prev_top = max(prev_ucs, key=lambda u: float(u.get("est_premium") or 0.0))
    prev_sym = prev_top.get("contract")
    prev_side = prev_top.get("type", "CALL")
    prev_vol = max(1.0, float(prev_top.get("volume") or 1.0))
    prev_c_oi = float(prev_top.get("open_interest") or 0.0)

    curr_ucs = curr_row.get("unusual_contracts") or []
    exact_match = next((u for u in curr_ucs if prev_sym and u.get("contract") == prev_sym), None)

    oi_from = prev_c_oi
    oi_to = prev_c_oi
    if exact_match is not None:
        curr_c_oi = float(exact_match.get("open_interest") or 0.0)
        delta_oi = curr_c_oi - prev_c_oi
        sticky_pct = round(max(0.0, min(150.0, (delta_oi / prev_vol) * 100.0)), 1)
        oi_from, oi_to = prev_c_oi, curr_c_oi
    else:
        if prev_side == "CALL":
            oi_from = float(prev_row.get("total_call_oi") or 0.0)
            oi_to = float(curr_row.get("total_call_oi") or 0.0)
            agg_delta = oi_to - oi_from
        else:
            oi_from = float(prev_row.get("total_put_oi") or 0.0)
            oi_to = float(curr_row.get("total_put_oi") or 0.0)
            agg_delta = oi_to - oi_from
        sticky_pct = round(max(0.0, min(150.0, (agg_delta / prev_vol) * 100.0)), 1)

    def _fmt_k(v: float) -> str:
        return f"{v / 1000.0:.1f}K" if abs(v) >= 1000 else f"{int(round(v))}"

    oi_trend_str = f"OI {_fmt_k(oi_from)}→{_fmt_k(oi_to)}" if (oi_from > 0 or oi_to > 0) else ""

    if sticky_pct >= 65.0:
        status = "CONFIRMED_OPEN"
        label = f"Sticky Open {sticky_pct:.0f}% ({prev_side})"
    elif sticky_pct >= 30.0:
        status = "PARTIAL_HOLD"
        label = f"Partial Hold {sticky_pct:.0f}% ({prev_side})"
    else:
        status = "DAY_TRADE_CLOSE"
        label = f"Unwound {sticky_pct:.0f}% ({prev_side})"

    if repeat_side == "CALL" and repeat_days >= 2 and strikes_stepped_up:
        campaign_stage = "STRIKE_LADDERS_UP"
    elif repeat_days >= 2 and sticky_pct >= 50.0:
        campaign_stage = "MULTI_DAY_STACKING"
    elif status == "DAY_TRADE_CLOSE" and prev_vol >= 500:
        campaign_stage = "CHURN_DAYTRADE"
    elif status == "CONFIRMED_OPEN":
        campaign_stage = "CONFIRMED_OPEN"
    else:
        campaign_stage = "NONE"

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
        "campaign_stage": campaign_stage,
        "cumulative_5d_prem": cum_5d_prem,
        "oi_trend_str": oi_trend_str,
    }


def compute_post_flow_ledger(
    by_ticker: Dict[str, List[Dict[str, Any]]],
    lakehouse_path: str = LAKEHOUSE_PATH,
) -> Dict[str, Any]:
    """
    Phase 2: 30-Day Post-Flow Performance Ledger (100% vectorized DuckDB SQL join).
    Evaluates every directional bullish call sweep across the rolling SQLite window
    for forward +1D/+3D/+5D/+10D returns, 5D MFE/MAE, cohort comparisons, and per-ticker track records.
    """
    empty_out: Dict[str, Any] = {
        "cohorts": [],
        "recent_outcomes": [],
        "per_ticker_track_record": {},
        "total_events_analyzed": 0,
        "matured_events": 0,
    }
    if not by_ticker or not os.path.exists(lakehouse_path):
        return empty_out

    events: List[Dict[str, Any]] = []
    for sym, hist_rows in by_ticker.items():
        tk = str(sym or "").upper().strip()
        if not tk or tk in _NON_DIRECTIONAL_FLOW_ETFS or not hist_rows:
            continue
        qual_days: List[bool] = []
        for i, row in enumerate(hist_rows):
            sp = float(row.get("spot_price") or 0.0)
            cpct = float(row.get("call_vol_pct") or 0.0)
            ucs = row.get("unusual_contracts") or []
            cands = []
            if sp > 0 and cpct >= 55.0:
                for u in ucs:
                    if str(u.get("type") or "").upper() != "CALL":
                        continue
                    strike = float(u.get("strike") or 0.0)
                    if strike < sp * 0.95:
                        continue
                    vol_u = float(u.get("volume") or 0.0)
                    prem_u = float(u.get("est_premium") or 0.0)
                    voi_u = float(u.get("vol_oi_ratio") or 0.0)
                    if (vol_u >= 200 or prem_u >= 50_000) and voi_u >= 1.4:
                        cands.append(u)
            if not cands:
                qual_days.append(False)
                continue
            is_repeat = any(qual_days[max(0, i - 4):i])
            qual_days.append(True)
            top_u = max(cands, key=lambda x: float(x.get("est_premium") or 0.0))

            # Next-day OI stickiness proof when i+1 exists
            is_sticky_open = None
            if i + 1 < len(hist_rows):
                nxt_row = hist_rows[i + 1]
                prev_vol = max(1.0, float(top_u.get("volume") or 1.0))
                prev_oi = float(top_u.get("open_interest") or 0.0)
                c_sym = top_u.get("contract")
                nxt_match = next(
                    (x for x in (nxt_row.get("unusual_contracts") or []) if c_sym and x.get("contract") == c_sym),
                    None,
                )
                if nxt_match is not None:
                    d_oi = float(nxt_match.get("open_interest") or 0.0) - prev_oi
                else:
                    d_oi = float(nxt_row.get("total_call_oi") or 0.0) - float(row.get("total_call_oi") or 0.0)
                is_sticky_open = bool((d_oi / prev_vol) >= 0.50)

            events.append({
                "ticker": tk,
                "flow_date": str(row.get("date") or "")[:10],
                "contract": str(top_u.get("contract") or ""),
                "strike": float(top_u.get("strike") or 0.0),
                "expiration": str(top_u.get("expiration") or ""),
                "est_premium": float(top_u.get("est_premium") or 0.0),
                "volume": int(top_u.get("volume") or 0),
                "vol_oi_ratio": round(float(top_u.get("vol_oi_ratio") or 0.0), 2),
                "is_repeat": bool(is_repeat),
                "is_sticky_open": is_sticky_open,
            })

    if not events:
        return empty_out

    try:
        import duckdb
        ev_df = pd.DataFrame(events)
        min_dt = str(ev_df["flow_date"].min())
        con = duckdb.connect()
        con.execute("PRAGMA threads=2")
        con.register("ev_tbl", ev_df)
        sql = f"""
        WITH bars AS (
            SELECT
                UPPER(Ticker) AS ticker,
                strftime(CAST(Date AS TIMESTAMP), '%Y-%m-%d') AS dt_s,
                Close AS c0,
                LEAD(Close, 1) OVER (PARTITION BY Ticker ORDER BY Date) AS c1,
                LEAD(Close, 3) OVER (PARTITION BY Ticker ORDER BY Date) AS c3,
                LEAD(Close, 5) OVER (PARTITION BY Ticker ORDER BY Date) AS c5,
                LEAD(Close, 10) OVER (PARTITION BY Ticker ORDER BY Date) AS c10,
                MAX(High) OVER (PARTITION BY Ticker ORDER BY Date ROWS BETWEEN 1 FOLLOWING AND 5 FOLLOWING) AS h5,
                MIN(Low) OVER (PARTITION BY Ticker ORDER BY Date ROWS BETWEEN 1 FOLLOWING AND 5 FOLLOWING) AS l5
            FROM '{lakehouse_path}'
            WHERE CAST(Date AS DATE) >= DATE '{min_dt}' - INTERVAL 3 DAY
        )
        SELECT
            e.ticker, e.flow_date, e.contract, e.strike, e.expiration,
            e.est_premium, e.volume, e.vol_oi_ratio, e.is_repeat, e.is_sticky_open,
            ROUND((b.c1 - b.c0) / NULLIF(b.c0, 0) * 100.0, 2) AS ret_1d,
            ROUND((b.c3 - b.c0) / NULLIF(b.c0, 0) * 100.0, 2) AS ret_3d,
            ROUND((b.c5 - b.c0) / NULLIF(b.c0, 0) * 100.0, 2) AS ret_5d,
            ROUND((b.c10 - b.c0) / NULLIF(b.c0, 0) * 100.0, 2) AS ret_10d,
            ROUND((b.h5 - b.c0) / NULLIF(b.c0, 0) * 100.0, 2) AS mfe_5d,
            ROUND((b.l5 - b.c0) / NULLIF(b.c0, 0) * 100.0, 2) AS mae_5d
        FROM ev_tbl e
        JOIN bars b ON e.ticker = b.ticker AND e.flow_date = b.dt_s
        ORDER BY e.flow_date DESC, e.est_premium DESC
        """
        df_res = con.execute(sql).fetchdf()
        con.close()
    except Exception as e:
        print(f"[Post-Flow Ledger] DuckDB query warning: {e}")
        return empty_out

    if df_res is None or df_res.empty:
        return empty_out

    def _cohort_stats(sub: pd.DataFrame, key: str, title: str, color: str) -> Dict[str, Any]:
        r1 = sub["ret_1d"].dropna()
        r3 = sub["ret_3d"].dropna()
        r5 = sub["ret_5d"].dropna()
        mfe = sub["mfe_5d"].dropna()
        mae = sub["mae_5d"].dropna()
        return {
            "key": key,
            "title": title,
            "color": color,
            "count": int(len(sub)),
            "matured_5d": int(len(r5)),
            "win_rate_3d_pct": round(float((r3 > 0).mean() * 100.0), 1) if len(r3) else None,
            "win_rate_5d_pct": round(float((r5 > 0).mean() * 100.0), 1) if len(r5) else None,
            "avg_ret_1d": round(float(r1.mean()), 2) if len(r1) else None,
            "avg_ret_3d": round(float(r3.mean()), 2) if len(r3) else None,
            "avg_ret_5d": round(float(r5.mean()), 2) if len(r5) else None,
            "avg_mfe_5d": round(float(mfe.mean()), 2) if len(mfe) else None,
            "avg_mae_5d": round(float(mae.mean()), 2) if len(mae) else None,
        }

    cohorts = [
        _cohort_stats(df_res, "ALL_CALL_SWEEPS", "All Call Sweeps", "#38bdf8"),
        _cohort_stats(df_res[df_res["is_repeat"] == True], "REPEAT_FLOW", "🔁 Multi-Day Repeat", "#10b981"),
        _cohort_stats(df_res[df_res["is_sticky_open"] == True], "STICKY_OPEN", "💎 Sticky Open OI", "#a855f7"),
        _cohort_stats(
            df_res[(df_res["is_repeat"] == False) & (df_res["is_sticky_open"] == False)],
            "SINGLE_DAY_CHURN",
            "💨 Single-Day Churn",
            "#94a3b8",
        ),
    ]

    def _clean_f(v: Any) -> Optional[float]:
        if v is None or (isinstance(v, float) and (math.isnan(v) or math.isinf(v))):
            return None
        try:
            f = float(v)
            return None if (math.isnan(f) or math.isinf(f)) else round(f, 2)
        except Exception:
            return None

    matured_df = df_res[df_res["ret_1d"].notna()]
    recent_outcomes: List[Dict[str, Any]] = []
    for _, row in matured_df.head(12).iterrows():
        r5 = _clean_f(row["ret_5d"])
        r3 = _clean_f(row["ret_3d"])
        r1 = _clean_f(row["ret_1d"])
        ref_r = r5 if r5 is not None else (r3 if r3 is not None else (r1 or 0.0))
        if ref_r >= 5.0:
            verdict = "BIG_WINNER"
        elif ref_r >= 1.5:
            verdict = "FOLLOW_THROUGH"
        elif ref_r <= -2.5:
            verdict = "FADED"
        else:
            verdict = "CONSOLIDATING"
        sticky_raw = row["is_sticky_open"]
        sticky_val = None if (sticky_raw is None or (isinstance(sticky_raw, float) and math.isnan(sticky_raw))) else bool(sticky_raw)
        recent_outcomes.append({
            "ticker": str(row["ticker"]),
            "flow_date": str(row["flow_date"]),
            "contract": str(row["contract"]),
            "strike": _clean_f(row["strike"]) or 0.0,
            "expiration": str(row["expiration"]),
            "est_premium": round(float(row["est_premium"] or 0.0), 0),
            "vol_oi_ratio": _clean_f(row["vol_oi_ratio"]) or 0.0,
            "is_repeat": bool(row["is_repeat"]),
            "is_sticky_open": sticky_val,
            "ret_1d": r1,
            "ret_3d": r3,
            "ret_5d": r5,
            "mfe_5d": _clean_f(row["mfe_5d"]),
            "mae_5d": _clean_f(row["mae_5d"]),
            "verdict": verdict,
        })

    per_ticker_tr: Dict[str, Dict[str, Any]] = {}
    for tk, grp in df_res.groupby("ticker"):
        m_sub = grp[grp["ret_5d"].notna() | grp["ret_3d"].notna()]
        if m_sub.empty:
            continue
        r5_s = m_sub["ret_5d"].dropna()
        r3_s = m_sub["ret_3d"].dropna()
        mfe_s = m_sub["mfe_5d"].dropna()
        ref_s = r5_s if len(r5_s) else r3_s
        wins = int((ref_s > 0).sum())
        mat_n = int(len(ref_s))
        win_pct = round((wins / max(1, mat_n)) * 100.0, 1)
        avg_r5 = round(float(r5_s.mean()), 2) if len(r5_s) else None
        avg_r3 = round(float(r3_s.mean()), 2) if len(r3_s) else None
        avg_mfe = round(float(mfe_s.mean()), 2) if len(mfe_s) else None
        horizon_lbl = "5D" if len(r5_s) else "3D"
        avg_disp = avg_r5 if len(r5_s) else avg_r3
        sign_s = "+" if (avg_disp or 0.0) >= 0 else ""
        per_ticker_tr[str(tk)] = {
            "events_n": int(len(grp)),
            "matured_n": mat_n,
            "win_count_5d": wins,
            "win_rate_5d_pct": win_pct,
            "avg_ret_3d": avg_r3,
            "avg_ret_5d": avg_r5,
            "avg_mfe_5d": avg_mfe,
            "last_event_date": str(grp.iloc[0]["flow_date"]),
            "last_event_ret_5d": _clean_f(grp.iloc[0]["ret_5d"]),
            "label": f"{wins}/{mat_n} Win · {sign_s}{avg_disp:.1f}% ({horizon_lbl})",
        }

    return _sanitize({
        "cohorts": cohorts,
        "recent_outcomes": recent_outcomes,
        "per_ticker_track_record": per_ticker_tr,
        "total_events_analyzed": int(len(df_res)),
        "matured_events": int(len(matured_df)),
    })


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
_NON_DIRECTIONAL_FLOW_ETFS = {
    "SHV", "BIL", "SGOV", "BSV", "IEF", "SHY", "TLT", "HYG", "LQD", "BND", "AGG", "JNK",
    "XBIL", "IGSB", "SCHD", "UVXY", "VXX", "UVIX", "SVXY", "SQQQ", "SOXS", "TZA", "TSLQ",
    "NVDS", "SPXS", "SDS", "QID", "LABD", "FAZ", "KOLD", "TBT", "YANG", "TMF", "TMV",
}


def load_rth_live_overlay() -> Dict[str, Any]:
    if os.path.exists(RTH_OVERLAY_PATH):
        try:
            with open(RTH_OVERLAY_PATH, "r") as f:
                data = json.load(f)
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {
        "updated_at": None,
        "tickers_refreshed": 0,
        "live_rth_active": False,
        "live_unusual_bullish": None,
        "live_gamma_squeeze": None,
        "live_unusual_bearish": None,
        "live_put_sellers": None,
        "live_stealth_accumulation": None,
        "live_iv_surge": None,
        "live_gamma_flip_pins": None,
        "live_call_writers": None,
        "live_sector_rotation": None,
        "live_super_confluence": None,
        "live_velocity_surge": None,
        "by_ticker": {},
    }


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


_RTH_CONTRACTS_CACHE: Dict[str, Any] = {
    "date": None,
    "ts": 0.0,
    "by_ticker": {},
}
_RTH_CONTRACTS_TTL_SEC = 45 * 60
_RTH_PREV_SKEW_CACHE: Dict[str, Any] = {"date": None, "ts": 0.0, "data": {}}
_RTH_SECTOR_MAP_CACHE: Dict[str, Any] = {"ts": 0.0, "data": {}}
_RTH_BASELINE_CACHE: Dict[str, Any] = {"date": None, "ts": 0.0, "data": {}}


def run_rth_top_live_refresh(top_n: int = 250) -> Dict[str, Any]:
    """Refreshes Top-N active optionable stocks with a 55s faulthandler watchdog."""
    import faulthandler
    import sys
    import threading

    def _watchdog_fire():
        print("[RTH Options Refresh] WATCHDOG >55s — dumping stack traces", flush=True)
        try:
            faulthandler.dump_traceback(file=sys.stdout, all_threads=True)
            sys.stdout.flush()
        except Exception as _we:
            print(f"[RTH Options Refresh] Watchdog dump error: {_we}", flush=True)

    wd = threading.Timer(55.0, _watchdog_fire)
    wd.daemon = True
    wd.start()
    try:
        return _run_rth_top_live_refresh_inner(top_n=top_n)
    finally:
        wd.cancel()


def _run_rth_top_live_refresh_inner(top_n: int = 250) -> Dict[str, Any]:
    """Refreshes Top-N active optionable stocks with live NBBO quotes, Dealer Walls, Gamma Flip, IV90 Term Slope, and Best Spreads."""
    t0 = time.time()
    print(f"[RTH Phase] start top_n={top_n}", flush=True)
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

    conn = sqlite3.connect(DB_PATH, timeout=10.0)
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

    now_cache_ts = time.time()
    if (
        _RTH_PREV_SKEW_CACHE.get("date") == latest_date
        and _RTH_PREV_SKEW_CACHE.get("data")
        and (now_cache_ts - float(_RTH_PREV_SKEW_CACHE.get("ts") or 0.0)) < 1800.0
    ):
        prev_skew_map = _RTH_PREV_SKEW_CACHE["data"]
    else:
        prev_skew_map = od._load_prev_skew_map()
        _RTH_PREV_SKEW_CACHE["date"] = latest_date
        _RTH_PREV_SKEW_CACHE["ts"] = now_cache_ts
        _RTH_PREV_SKEW_CACHE["data"] = prev_skew_map

    if (
        _RTH_SECTOR_MAP_CACHE.get("data")
        and (now_cache_ts - float(_RTH_SECTOR_MAP_CACHE.get("ts") or 0.0)) < 1800.0
    ):
        sector_map = _RTH_SECTOR_MAP_CACHE["data"]
    else:
        sector_map = load_sector_map()
        _RTH_SECTOR_MAP_CACHE["ts"] = now_cache_ts
        _RTH_SECTOR_MAP_CACHE["data"] = sector_map

    if (
        _RTH_BASELINE_CACHE.get("date") == latest_date
        and _RTH_BASELINE_CACHE.get("data")
        and (now_cache_ts - float(_RTH_BASELINE_CACHE.get("ts") or 0.0)) < 1800.0
    ):
        baseline_map = _RTH_BASELINE_CACHE["data"]
    else:
        baseline_map = {}
        try:
            conn_b = sqlite3.connect(DB_PATH, timeout=10.0)
            cur_b = conn_b.cursor()
            cur_b.execute(
                """
                SELECT ticker, atm_iv_30d, gamma_flip, spot_price, put_wall, call_wall
                FROM options_daily_summary
                WHERE date = (SELECT MAX(date) FROM options_daily_summary WHERE date < ?)
                """,
                (latest_date,),
            )
            for row_b in cur_b.fetchall():
                if row_b and row_b[0]:
                    baseline_map[str(row_b[0]).upper().strip()] = {
                        "atm_iv_30d": row_b[1],
                        "gamma_flip": row_b[2],
                        "spot_price": row_b[3],
                        "put_wall": row_b[4],
                        "call_wall": row_b[5],
                    }
            conn_b.close()
        except Exception as _be:
            print(f"[RTH Options Refresh] Baseline cache warning: {_be}", flush=True)
        _RTH_BASELINE_CACHE["date"] = latest_date
        _RTH_BASELINE_CACHE["ts"] = now_cache_ts
        _RTH_BASELINE_CACHE["data"] = baseline_map

    t_db = round(time.time() - t0, 2)
    print(f"[RTH Phase] db={t_db}s (targets={len(targets)}, latest={latest_date})", flush=True)
    t_spot = 0.0
    t_contracts = 0.0
    t_snaps = 0.0
    t_calc = 0.0
    t_save = 0.0
    saved_records: List[Dict[str, Any]] = []
    alpaca_success_syms = set()
    day_change_pct_map: Dict[str, float] = {}
    live_unusual_bullish: Optional[Dict[str, Any]] = None
    live_gamma_squeeze: Optional[Dict[str, Any]] = None
    live_unusual_bearish: Optional[Dict[str, Any]] = None
    live_put_sellers: Optional[Dict[str, Any]] = None
    live_stealth_accumulation: Optional[Dict[str, Any]] = None
    live_iv_surge: Optional[Dict[str, Any]] = None
    live_gamma_flip_pins: Optional[Dict[str, Any]] = None
    live_call_writers: Optional[Dict[str, Any]] = None
    live_sector_rotation: Optional[Dict[str, Any]] = None
    live_super_confluence: Optional[Dict[str, Any]] = None
    live_velocity_surge: Optional[Dict[str, Any]] = None

    try:
        from zoneinfo import ZoneInfo
        et_zone = ZoneInfo("America/New_York")
    except Exception:
        et_zone = datetime.timezone(datetime.timedelta(hours=-5))
    now_et = datetime.datetime.now(et_zone)
    today_et_str = now_et.strftime("%Y-%m-%d")
    if now_et.weekday() < 5 and (9 * 60 + 30) <= (now_et.hour * 60 + now_et.minute) < (16 * 60):
        actual_mins = max(1.0, float((now_et.hour * 60 + now_et.minute) - (9 * 60 + 30)))
    else:
        actual_mins = 390.0
    mins_since_open = max(15.0, min(390.0, actual_mins))
    pace_mult = min(6.0, 390.0 / max(15.0, mins_since_open))
    early_scale = max(0.30, min(1.0, actual_mins / 30.0))

    t1_vol_a = max(50, int(round(150 * early_scale)))
    t1_prem_a = max(20_000, int(round(50_000 * early_scale)))
    t1_vol_b = max(100, int(round(300 * early_scale)))
    t1_prem_b = max(50_000, int(round(150_000 * early_scale)))
    t2_vol = max(35, int(round(100 * early_scale)))
    t2_prem = max(12_000, int(round(35_000 * early_scale)))
    g_min_vol = max(100, int(round(300 * early_scale)))
    g_min_prem = max(12_000, int(round(35_000 * early_scale)))
    g_strict_vol = max(200, int(round(600 * early_scale)))
    g_strict_prem = max(25_000, int(round(75_000 * early_scale)))
    contracts_cache_status = "SKIPPED"

    def _fmt_trade_et(iso_str: str) -> str:
        s = str(iso_str or "")
        if len(s) < 19:
            return ""
        try:
            dt_utc = datetime.datetime.strptime(s[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=datetime.timezone.utc)
            return dt_utc.astimezone(et_zone).strftime("%I:%M %p ET").lstrip("0")
        except Exception:
            return ""

    # Path A: Tradier-first live spots + per-ticker cached contracts + deadline-bounded Alpaca snapshots
    headers = od._get_alpaca_headers()
    if headers:
        try:
            from concurrent.futures import TimeoutError as FuturesTimeoutError
            session = od._new_alpaca_session(pool_size=16)
            data_lim = od._RateLimiter(110)
            trad_lim = od._RateLimiter(110)

            t_s0 = time.time()
            spot_map: Dict[str, float] = {}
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
            missing_spot_tks = [tk for tk in targets if tk not in spot_map]
            if missing_spot_tks:
                spot_deadline = time.time() + 12.0
                alp_to_sym = {s.replace("-", "."): s for s in missing_spot_tks}
                alp_syms_m = sorted(alp_to_sym.keys())
                for ci in range(0, len(alp_syms_m), 200):
                    if time.time() >= spot_deadline:
                        break
                    chk = alp_syms_m[ci:ci + 200]
                    data = od._alpaca_http_get(
                        session,
                        "https://data.alpaca.markets/v2/stocks/snapshots",
                        params={"symbols": ",".join(chk)},
                        headers=headers,
                        limiter=data_lim,
                        timeout=8,
                        retries=2,
                    )
                    if isinstance(data, dict):
                        for a_sym, snap in data.items():
                            if not isinstance(snap, dict):
                                continue
                            orig_sym = alp_to_sym.get(a_sym, a_sym.replace(".", "-"))
                            lt_s = snap.get("latestTrade") or {}
                            db_s = snap.get("dailyBar") or {}
                            pdb_s = snap.get("previousDailyBar") or {}
                            px_s = lt_s.get("p") or db_s.get("c") or pdb_s.get("c")
                            if px_s and float(px_s) > 0:
                                spot_map[orig_sym] = float(px_s)
            t_spot = round(time.time() - t_s0, 2)
            print(f"[RTH Phase] spot={t_spot}s (spots={len(spot_map)}/{len(targets)}, missing_alp={len(missing_spot_tks)})", flush=True)

            today_d = od._now_cst().date()
            gte_s = today_d.strftime("%Y-%m-%d")
            lte_s = (today_d + datetime.timedelta(days=125)).strftime("%Y-%m-%d")

            t_c0 = time.time()
            if (
                _RTH_CONTRACTS_CACHE.get("date") != today_et_str
                or (time.time() - float(_RTH_CONTRACTS_CACHE.get("ts") or 0.0)) >= _RTH_CONTRACTS_TTL_SEC
            ):
                _RTH_CONTRACTS_CACHE["date"] = today_et_str
                _RTH_CONTRACTS_CACHE["ts"] = time.time()
                _RTH_CONTRACTS_CACHE["by_ticker"] = {}

            cache_bt = _RTH_CONTRACTS_CACHE["by_ticker"]
            cached_tks = [tk for tk in targets if tk in spot_map and tk in cache_bt]
            uncached_tks = [tk for tk in targets if tk in spot_map and tk not in cache_bt]

            if uncached_tks:
                new_contracts_by_tk: Dict[str, list] = {}
                new_oi_sum_by_tk: Dict[str, float] = {}
                uncached_set = set(uncached_tks)
                contract_deadline = time.time() + 25.0

                def _fetch_chunk_contracts(sym_chunk):
                    alp_syms = [s.replace("-", ".") for s in sym_chunk]
                    token = None
                    for _ in range(25):
                        if time.time() >= contract_deadline:
                            break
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
                            timeout=12,
                            retries=2,
                        )
                        if not isinstance(j, dict):
                            break
                        for c in (j.get("option_contracts") or []):
                            und = str(c.get("underlying_symbol") or "").upper().replace(".", "-")
                            if und not in uncached_set or und not in spot_map:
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
                            new_contracts_by_tk.setdefault(und, []).append((c.get("symbol"), opt_t, strike, str(c.get("expiration_date") or ""), oi, close_px))
                            new_oi_sum_by_tk[und] = new_oi_sum_by_tk.get(und, 0.0) + oi
                        token = j.get("next_page_token")
                        if not token:
                            break

                chunks = [uncached_tks[i:i + 15] for i in range(0, len(uncached_tks), 15)]
                ex_c = ThreadPoolExecutor(max_workers=6)
                try:
                    c_futs = [ex_c.submit(_fetch_chunk_contracts, chk) for chk in chunks]
                    for fut in as_completed(c_futs, timeout=max(5.0, contract_deadline - time.time() + 5.0)):
                        try:
                            fut.result()
                        except Exception:
                            pass
                except (FuturesTimeoutError, TimeoutError):
                    print("[RTH Options Refresh] Contract paging hit wall-clock timeout; proceeding with fetched contracts.")
                finally:
                    ex_c.shutdown(wait=False, cancel_futures=True)

                for tk, c_list in new_contracts_by_tk.items():
                    sp = spot_map.get(tk) or spot_hints.get(tk, 0.0)
                    if sp <= 0:
                        continue
                    oi_sum = new_oi_sum_by_tk.get(tk, 0.0)
                    rep_syms = list(od._select_representative_contracts(c_list, sp, today_d, oi_sum))[:24]
                    far_c = []
                    for tup in c_list:
                        try:
                            dte = (datetime.datetime.strptime(tup[3], "%Y-%m-%d").date() - today_d).days
                        except Exception:
                            dte = 0
                        if 60 <= dte <= 125 and abs(tup[2] - sp) / max(sp, 1.0) <= 0.08:
                            far_c.append(tup)
                    tk_needed = list(dict.fromkeys(
                        rep_syms + [tup[0] for tup in sorted(far_c, key=lambda x: abs(x[2] - sp))[:2]]
                    ))[:26]
                    cache_bt[tk] = (c_list, oi_sum, tk_needed)
                if new_contracts_by_tk and not cached_tks:
                    _RTH_CONTRACTS_CACHE["ts"] = time.time()

            contracts_by_tk: Dict[str, list] = {}
            oi_sum_by_tk: Dict[str, float] = {}
            needed_set = set()
            for tk in targets:
                entry = cache_bt.get(tk)
                if not entry or tk not in spot_map:
                    continue
                c_list, oi_sum, tk_needed = entry
                contracts_by_tk[tk] = c_list
                oi_sum_by_tk[tk] = oi_sum
                for cs in tk_needed:
                    needed_set.add(cs)
            needed_list = list(needed_set)

            if not uncached_tks:
                contracts_cache_status = f"CACHED({len(cached_tks)}/{len(targets)})"
            else:
                contracts_cache_status = f"FETCHED({len(uncached_tks)}/{len(targets)})"
            t_contracts = round(time.time() - t_c0, 2)
            print(f"[RTH Phase] ctr={t_contracts}s ({contracts_cache_status}, needed={len(needed_list)})", flush=True)

            t_sn0 = time.time()
            snap_chunks = [needed_list[i:i + 100] for i in range(0, len(needed_list), 100)]
            snaps: Dict[str, dict] = {}
            snap_deadline = time.time() + 42.0
            ex_s = ThreadPoolExecutor(max_workers=6)
            try:
                futs = [
                    ex_s.submit(
                        od._fetch_snapshot_chunk_with_fallback,
                        chk,
                        session,
                        headers,
                        data_lim,
                        12,
                        2,
                        0,
                        snap_deadline,
                    )
                    for chk in snap_chunks
                ]
                for fut in as_completed(futs, timeout=max(5.0, snap_deadline - time.time() + 5.0)):
                    try:
                        res = fut.result()
                        if res:
                            snaps.update(res)
                    except Exception:
                        pass
            except (FuturesTimeoutError, TimeoutError):
                print(f"[RTH Options Refresh] Snapshot fetch hit 42s deadline; proceeding with {len(snaps)} snapshots.")
            finally:
                ex_s.shutdown(wait=False, cancel_futures=True)
            t_snaps = round(time.time() - t_sn0, 2)
            print(f"[RTH Phase] snap={t_snaps}s (snaps={len(snaps)}/{len(needed_list)})", flush=True)

            t_ca0 = time.time()

            ticker_leads: List[Dict[str, Any]] = []
            gamma_leads: List[Dict[str, Any]] = []
            bearish_put_leads: List[Dict[str, Any]] = []
            put_seller_leads: List[Dict[str, Any]] = []
            stealth_leads: List[Dict[str, Any]] = []
            iv_surge_leads: List[Dict[str, Any]] = []
            flip_pin_leads: List[Dict[str, Any]] = []
            call_writer_leads: List[Dict[str, Any]] = []
            sector_agg: Dict[str, Dict[str, Any]] = {}
            divergence_leads: List[Dict[str, Any]] = []
            cur_vel_by_tk: Dict[str, Dict[str, Any]] = {}
            write_min_vol = max(30, int(round(75 * early_scale)))
            write_min_prem = max(10_000, int(round(25_000 * early_scale)))
            iv_min_vol = max(150, int(round(400 * early_scale)))

            for tk, c_list in contracts_by_tk.items():
                sp = spot_map.get(tk) or spot_hints.get(tk, 0.0)
                if sp <= 0:
                    continue
                rows = []
                today_call_vol = 0
                today_put_vol = 0
                today_call_prem = 0.0
                today_put_prem = 0.0
                today_snap_cnt = 0
                top_any_contract: Optional[Dict[str, Any]] = None
                short_dte_call_vol = 0
                short_dte_call_prem = 0.0
                short_dte_ask_vol = 0
                short_dte_top_call: Optional[Dict[str, Any]] = None
                tk_cands: List[Dict[str, Any]] = []
                tk_put_cands: List[Dict[str, Any]] = []
                tk_put_sell_cands: List[Dict[str, Any]] = []
                tk_call_write_cands: List[Dict[str, Any]] = []
                tk_stealth_cands: List[Dict[str, Any]] = []
                skip_flow = tk in _NON_DIRECTIONAL_FLOW_ETFS
                d_chg_tk_raw = day_change_pct_map.get(tk)
                d_chg_tk_f = float(d_chg_tk_raw) if d_chg_tk_raw is not None else 0.0
                sec_tk = sector_map.get(tk, "") or "Other"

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

                    # Strictly today-since-market-open scan for BOTH calls and puts
                    if str(db.get("t") or "")[:10] != today_et_str:
                        continue
                    today_vol = int(float(db.get("v") or 0.0))
                    if today_vol <= 0:
                        continue
                    today_snap_cnt += 1
                    if opt_type == "calls":
                        today_call_vol += today_vol
                    else:
                        today_put_vol += today_vol

                    try:
                        dte_c = (datetime.datetime.strptime(exp_str, "%Y-%m-%d").date() - now_et.date()).days
                    except Exception:
                        continue
                    if dte_c < 0 or dte_c > 125:
                        continue
                    vwap_v = float(db.get("vw") or lt.get("p") or db.get("c") or 0.0)
                    if vwap_v <= 0.02:
                        continue
                    lt_px = float(lt.get("p") or vwap_v)
                    prem = round(today_vol * vwap_v * 100.0, 0)
                    if opt_type == "calls":
                        today_call_prem += float(prem)
                    else:
                        today_put_prem += float(prem)
                    oi_int = int(oi)
                    vol_oi = round(today_vol / max(1.0, oi), 2)
                    proj_vol_oi = round(vol_oi * pace_mult, 2)

                    opt_mark_c = (0.5 * (bid_v + ask_v)) if (bid_v > 0 and ask_v > bid_v) else lt_px
                    opt_pnl_c = round(max(-95.0, min(500.0, ((opt_mark_c - vwap_v) / max(0.01, vwap_v)) * 100.0)), 1)

                    exec_side = "MID"
                    is_strict_bid = False
                    if bid_v > 0 and ask_v > bid_v:
                        mid_v = 0.5 * (bid_v + ask_v)
                        rng_v = ask_v - bid_v
                        if lt_px >= ask_v - 0.15 * rng_v or vwap_v >= ask_v - 0.15 * rng_v:
                            exec_side = "ASK_SIDE"
                        elif lt_px > mid_v or vwap_v > mid_v:
                            exec_side = "ABOVE_MID"
                        elif lt_px <= bid_v + 0.15 * rng_v and vwap_v <= bid_v + 0.20 * rng_v:
                            exec_side = "BID_SIDE"
                        if lt_px <= bid_v + 0.20 * rng_v and vwap_v <= bid_v + 0.25 * rng_v:
                            is_strict_bid = True

                    if top_any_contract is None or float(prem) > float(top_any_contract["est_premium"]):
                        top_any_contract = {
                            "contract": c_sym,
                            "opt_code": "C" if opt_type == "calls" else "P",
                            "strike": round(float(strike), 2),
                            "expiration": exp_str,
                            "dte": int(dte_c),
                            "today_vol": today_vol,
                            "est_premium": float(prem),
                            "execution_side": exec_side,
                        }

                    if skip_flow:
                        continue

                    iv_pct_c = round(float(iv_v) * 100.0, 1) if (isinstance(iv_v, float) and math.isfinite(iv_v) and iv_v > 0) else None
                    max_strike_mult = 1.50 if sp < 10.0 else 1.35

                    if opt_type == "calls":
                        otm_pct = round(((strike - sp) / max(sp, 1e-4)) * 100.0, 1)

                        # #6 Call Writers (BID_SIDE upside cap / selling into strength)
                        if (
                            is_strict_bid
                            and 0 <= dte_c <= 65
                            and sp * 0.98 <= strike <= sp * 1.30
                            and today_vol >= write_min_vol
                            and prem >= write_min_prem
                        ):
                            tk_call_write_cands.append({
                                "ticker": tk,
                                "spot_price": round(float(sp), 2),
                                "day_change_pct": d_chg_tk_raw,
                                "contract": c_sym,
                                "strike": round(float(strike), 2),
                                "expiration": exp_str,
                                "dte": int(dte_c),
                                "otm_pct": otm_pct,
                                "today_vol": today_vol,
                                "open_interest": oi_int,
                                "vol_oi_ratio": vol_oi,
                                "vwap": round(vwap_v, 2),
                                "last_price": round(lt_px, 2),
                                "bid": round(bid_v, 2),
                                "ask": round(ask_v, 2),
                                "est_premium": float(prem),
                                "execution_side": "BID_SIDE",
                                "last_trade_et": _fmt_trade_et(lt.get("t")),
                                "iv_pct": iv_pct_c,
                            })

                        if strike < sp * 0.95 or strike > sp * max_strike_mult:
                            continue
                        if exec_side == "BID_SIDE":
                            continue

                        # #3 Stealth Calls (flat price, aggressive ask-side call buying)
                        if (
                            exec_side in ("ASK_SIDE", "ABOVE_MID")
                            and abs(d_chg_tk_f) <= 1.25
                            and today_vol >= t2_vol
                            and prem >= t2_prem
                            and (vol_oi >= 0.75 or proj_vol_oi >= 1.75)
                        ):
                            tk_stealth_cands.append({
                                "direction": "BULLISH",
                                "opt_code": "C",
                                "ticker": tk,
                                "spot_price": round(float(sp), 2),
                                "day_change_pct": d_chg_tk_raw,
                                "contract": c_sym,
                                "strike": round(float(strike), 2),
                                "expiration": exp_str,
                                "dte": int(dte_c),
                                "otm_pct": otm_pct,
                                "today_vol": today_vol,
                                "open_interest": oi_int,
                                "vol_oi_ratio": vol_oi,
                                "proj_vol_oi": proj_vol_oi,
                                "vwap": round(vwap_v, 2),
                                "last_price": round(lt_px, 2),
                                "option_mark": round(opt_mark_c, 2),
                                "option_pnl_pct": opt_pnl_c,
                                "est_premium": float(prem),
                                "execution_side": exec_side,
                                "last_trade_et": _fmt_trade_et(lt.get("t")),
                                "iv_pct": iv_pct_c,
                            })

                        # Existing Gamma Squeeze short-DTE call tracking (unchanged)
                        if 0 <= dte_c <= 14 and strike >= sp * 0.96:
                            short_dte_call_vol += today_vol
                            short_dte_call_prem += float(prem)
                            if exec_side in ("ASK_SIDE", "ABOVE_MID"):
                                short_dte_ask_vol += today_vol
                            if strike <= sp * (1.40 if sp < 10.0 else 1.25):
                                if short_dte_top_call is None or float(prem) > float(short_dte_top_call["est_premium"]):
                                    short_dte_top_call = {
                                        "contract": c_sym,
                                        "strike": round(float(strike), 2),
                                        "expiration": exp_str,
                                        "dte": int(dte_c),
                                        "otm_pct": otm_pct,
                                        "today_vol": today_vol,
                                        "open_interest": oi_int,
                                        "vol_oi_ratio": vol_oi,
                                        "vwap": round(vwap_v, 2),
                                        "last_price": round(lt_px, 2),
                                        "bid": round(bid_v, 2),
                                        "ask": round(ask_v, 2),
                                        "est_premium": float(prem),
                                        "execution_side": exec_side,
                                        "last_trade_et": _fmt_trade_et(lt.get("t")),
                                    }

                        is_t1 = (today_vol >= t1_vol_a and prem >= t1_prem_a and vol_oi >= 1.25) or (
                            today_vol >= t1_vol_b and prem >= t1_prem_b and vol_oi >= 0.65
                        )
                        is_t2 = (not is_t1) and (
                            today_vol >= t2_vol and prem >= t2_prem and (vol_oi >= 0.45 or proj_vol_oi >= 1.50)
                        )
                        if not (is_t1 or is_t2):
                            continue

                        tk_cands.append({
                            "tier": 1 if is_t1 else 2,
                            "ticker": tk,
                            "spot_price": round(float(sp), 2),
                            "day_change_pct": day_change_pct_map.get(tk),
                            "contract": c_sym,
                            "strike": round(float(strike), 2),
                            "expiration": exp_str,
                            "dte": int(dte_c),
                            "otm_pct": otm_pct,
                            "today_vol": today_vol,
                            "open_interest": oi_int,
                            "vol_oi_ratio": vol_oi,
                            "proj_vol_oi": proj_vol_oi,
                            "vwap": round(vwap_v, 2),
                            "last_price": round(lt_px, 2),
                            "bid": round(bid_v, 2),
                            "ask": round(ask_v, 2),
                            "est_premium": float(prem),
                            "trade_count": int(float(db.get("n") or 0)),
                            "execution_side": exec_side,
                            "last_trade_et": _fmt_trade_et(lt.get("t")),
                            "iv_pct": iv_pct_c,
                        })
                    else:
                        # Puts branch (#1 Bearish Sweeps, #2 Bullish Put Sellers, #3 Stealth Puts)
                        put_otm_pct = round(((sp - strike) / max(sp, 1e-4)) * 100.0, 1)

                        # #2 Bullish Put Sellers (BID_SIDE floor builders)
                        if (
                            is_strict_bid
                            and 0 <= dte_c <= 65
                            and sp * 0.72 <= strike <= sp * 1.02
                            and today_vol >= write_min_vol
                            and prem >= write_min_prem
                        ):
                            tk_put_sell_cands.append({
                                "ticker": tk,
                                "spot_price": round(float(sp), 2),
                                "day_change_pct": d_chg_tk_raw,
                                "contract": c_sym,
                                "strike": round(float(strike), 2),
                                "expiration": exp_str,
                                "dte": int(dte_c),
                                "otm_pct": put_otm_pct,
                                "breakeven": round(float(strike - vwap_v), 2),
                                "dist_to_floor_pct": round(((sp - strike) / max(sp, 1e-4)) * 100.0, 1),
                                "today_vol": today_vol,
                                "open_interest": oi_int,
                                "vol_oi_ratio": vol_oi,
                                "vwap": round(vwap_v, 2),
                                "last_price": round(lt_px, 2),
                                "bid": round(bid_v, 2),
                                "ask": round(ask_v, 2),
                                "est_premium": float(prem),
                                "execution_side": "BID_SIDE",
                                "last_trade_et": _fmt_trade_et(lt.get("t")),
                                "iv_pct": iv_pct_c,
                            })

                        if exec_side == "BID_SIDE":
                            continue

                        # #3 Stealth Puts (flat price, aggressive ask-side put buying)
                        if (
                            exec_side in ("ASK_SIDE", "ABOVE_MID")
                            and abs(d_chg_tk_f) <= 1.25
                            and sp * 0.72 <= strike <= sp * 1.03
                            and today_vol >= t2_vol
                            and prem >= t2_prem
                            and (vol_oi >= 0.75 or proj_vol_oi >= 1.75)
                        ):
                            tk_stealth_cands.append({
                                "direction": "BEARISH",
                                "opt_code": "P",
                                "ticker": tk,
                                "spot_price": round(float(sp), 2),
                                "day_change_pct": d_chg_tk_raw,
                                "contract": c_sym,
                                "strike": round(float(strike), 2),
                                "expiration": exp_str,
                                "dte": int(dte_c),
                                "otm_pct": put_otm_pct,
                                "today_vol": today_vol,
                                "open_interest": oi_int,
                                "vol_oi_ratio": vol_oi,
                                "proj_vol_oi": proj_vol_oi,
                                "vwap": round(vwap_v, 2),
                                "last_price": round(lt_px, 2),
                                "option_mark": round(opt_mark_c, 2),
                                "option_pnl_pct": opt_pnl_c,
                                "est_premium": float(prem),
                                "execution_side": exec_side,
                                "last_trade_et": _fmt_trade_et(lt.get("t")),
                                "iv_pct": iv_pct_c,
                            })

                        # #1 Bearish Put Sweeps
                        if sp * 0.65 <= strike <= sp * 1.05:
                            is_pt1 = (today_vol >= t1_vol_a and prem >= t1_prem_a and vol_oi >= 1.25) or (
                                today_vol >= t1_vol_b and prem >= t1_prem_b and vol_oi >= 0.65
                            )
                            is_pt2 = (not is_pt1) and (
                                today_vol >= t2_vol and prem >= t2_prem and (vol_oi >= 0.45 or proj_vol_oi >= 1.50)
                            )
                            if is_pt1 or is_pt2:
                                tk_put_cands.append({
                                    "tier": 1 if is_pt1 else 2,
                                    "ticker": tk,
                                    "spot_price": round(float(sp), 2),
                                    "day_change_pct": d_chg_tk_raw,
                                    "contract": c_sym,
                                    "strike": round(float(strike), 2),
                                    "expiration": exp_str,
                                    "dte": int(dte_c),
                                    "otm_pct": put_otm_pct,
                                    "today_vol": today_vol,
                                    "open_interest": oi_int,
                                    "vol_oi_ratio": vol_oi,
                                    "proj_vol_oi": proj_vol_oi,
                                    "vwap": round(vwap_v, 2),
                                    "last_price": round(lt_px, 2),
                                    "option_mark": round(opt_mark_c, 2),
                                    "option_pnl_pct": opt_pnl_c,
                                    "bid": round(bid_v, 2),
                                    "ask": round(ask_v, 2),
                                    "est_premium": float(prem),
                                    "execution_side": exec_side,
                                    "last_trade_et": _fmt_trade_et(lt.get("t")),
                                    "iv_pct": iv_pct_c,
                                })

                if tk_cands:
                    tk_today_tot = today_call_vol + today_put_vol
                    tk_call_pct = round((today_call_vol / max(1, tk_today_tot)) * 100.0, 1)
                    if tk_call_pct >= 55.0:
                        for cnd in tk_cands:
                            d_chg = float(cnd.get("day_change_pct") or 0.0)
                            sc = 35.0
                            sc += min(26.0, max(0.0, (math.log10(max(10_000.0, cnd["est_premium"])) - 4.0) * 11.0))
                            sc += min(14.0, cnd["vol_oi_ratio"] * 4.5)
                            sc += 12.0 if cnd["execution_side"] == "ASK_SIDE" else (6.0 if cnd["execution_side"] == "ABOVE_MID" else 0.0)
                            sc += min(8.0, max(0.0, (tk_call_pct - 55.0) * 0.22))
                            sc += 5.0 if 0.0 <= cnd["otm_pct"] <= 15.0 else 0.0
                            sc += 4.0 if d_chg >= 0.0 else 0.0
                            sc += 5.0 if cnd["tier"] == 1 else 0.0
                            cnd["score"] = round(max(40.0, min(99.0, sc)), 1)
                        tk_cands.sort(key=lambda x: (x["tier"] == 1, x["score"], x["est_premium"]), reverse=True)
                        lead = tk_cands[0]
                        lead["ticker_call_pct"] = tk_call_pct
                        lead["ticker_today_vol"] = tk_today_tot
                        lead["extra_unusual_calls"] = max(0, len(tk_cands) - 1)
                        lead["_qual_strikes"] = sorted({round(float(x["strike"]), 2) for x in tk_cands})
                        lead["sector"] = sector_map.get(tk, "")
                        lead["is_etf"] = lead["sector"] == "Index / ETF"
                        ticker_leads.append(lead)

                # Accumulate #7 Sector Rotation Money-Flow (includes ETFs cleanly in Index / ETF bucket)
                tk_today_tot_all = today_call_vol + today_put_vol
                if tk_today_tot_all > 0:
                    cur_vel_by_tk[tk] = {
                        "call_vol": int(today_call_vol),
                        "put_vol": int(today_put_vol),
                        "call_prem": round(float(today_call_prem), 0),
                        "put_prem": round(float(today_put_prem), 0),
                        "spot": round(float(sp), 2),
                        "sn_cnt": int(today_snap_cnt),
                        "top_contract": top_any_contract,
                        "sector": sec_tk,
                        "day_change_pct": d_chg_tk_raw,
                        "call_wall": None,
                        "put_wall": None,
                        "net_gex": 0.0,
                        "is_etf": bool(skip_flow or sec_tk == "Index / ETF"),
                    }
                    tk_cpct_all = round((today_call_vol / max(1, tk_today_tot_all)) * 100.0, 1)
                    tk_ppct_all = round(100.0 - tk_cpct_all, 1)
                    net_tk_prem = float(today_call_prem - today_put_prem)
                    s_rec = sector_agg.setdefault(sec_tk, {
                        "sector": sec_tk,
                        "call_prem": 0.0,
                        "put_prem": 0.0,
                        "call_vol": 0,
                        "put_vol": 0,
                        "bull_tickers": 0,
                        "bear_tickers": 0,
                        "tickers_count": 0,
                        "top_ticker": "",
                        "top_ticker_abs_net": 0.0,
                        "top_ticker_net": 0.0,
                    })
                    s_rec["call_prem"] += float(today_call_prem)
                    s_rec["put_prem"] += float(today_put_prem)
                    s_rec["call_vol"] += int(today_call_vol)
                    s_rec["put_vol"] += int(today_put_vol)
                    s_rec["tickers_count"] += 1
                    if tk_cpct_all >= 55.0:
                        s_rec["bull_tickers"] += 1
                    elif tk_ppct_all >= 55.0:
                        s_rec["bear_tickers"] += 1
                    if abs(net_tk_prem) > s_rec["top_ticker_abs_net"]:
                        s_rec["top_ticker_abs_net"] = abs(net_tk_prem)
                        s_rec["top_ticker"] = tk
                        s_rec["top_ticker_net"] = net_tk_prem

                    # #7 Price-vs-Flow Divergences
                    if not skip_flow:
                        if d_chg_tk_f <= -0.75 and tk_cpct_all >= 68.0 and today_call_prem >= 120_000:
                            divergence_leads.append({
                                "ticker": tk,
                                "spot_price": round(float(sp), 2),
                                "day_change_pct": d_chg_tk_raw,
                                "div_type": "BULLISH_DIV",
                                "div_label": "🟢 RED STOCK / WHALE CALLS",
                                "call_prem": float(round(today_call_prem, 0)),
                                "put_prem": float(round(today_put_prem, 0)),
                                "ticker_call_pct": tk_cpct_all,
                                "sector": sec_tk,
                                "score": round(min(99.0, 50.0 + abs(d_chg_tk_f) * 5.0 + min(30.0, math.log10(max(10_000.0, today_call_prem)) * 5.0)), 1),
                            })
                        elif d_chg_tk_f >= 0.75 and tk_ppct_all >= 60.0 and today_put_prem >= 120_000:
                            divergence_leads.append({
                                "ticker": tk,
                                "spot_price": round(float(sp), 2),
                                "day_change_pct": d_chg_tk_raw,
                                "div_type": "BEARISH_DIV",
                                "div_label": "🔴 GREEN STOCK / WHALE PUTS",
                                "call_prem": float(round(today_call_prem, 0)),
                                "put_prem": float(round(today_put_prem, 0)),
                                "ticker_put_pct": tk_ppct_all,
                                "sector": sec_tk,
                                "score": round(min(99.0, 50.0 + abs(d_chg_tk_f) * 5.0 + min(30.0, math.log10(max(10_000.0, today_put_prem)) * 5.0)), 1),
                            })

                if not rows:
                    continue
                cdf = pd.DataFrame(rows)
                rec = od.process_single_chain(tk, cdf, sp, latest_date, prev_skew_map=prev_skew_map)
                if rec:
                    saved_records.append(rec)
                    alpaca_success_syms.add(tk)

                    cw_val = float(rec.get("call_wall") or 0.0)
                    pw_val = float(rec.get("put_wall") or 0.0)
                    gf_val = float(rec.get("gamma_flip") or 0.0) if rec.get("gamma_flip") else None
                    mp_val = float(rec.get("max_pain") or 0.0)
                    ng_val = float(rec.get("net_gex") or 0.0)
                    opex_gex_v = float(rec.get("opex_gex_pct") or 0.0)
                    tk_tot_g = today_call_vol + today_put_vol
                    tk_cpct_g = round((today_call_vol / max(1, tk_tot_g)) * 100.0, 1) if tk_tot_g > 0 else 50.0
                    tk_ppct_g = round(100.0 - tk_cpct_g, 1)
                    d_chg_raw = day_change_pct_map.get(tk)
                    d_chg_g = float(d_chg_raw) if d_chg_raw is not None else 0.0
                    base_info = baseline_map.get(tk) or {}
                    if tk in cur_vel_by_tk:
                        cur_vel_by_tk[tk]["call_wall"] = round(cw_val, 2) if cw_val > 0 else None
                        cur_vel_by_tk[tk]["put_wall"] = round(pw_val, 2) if pw_val > 0 else None
                        cur_vel_by_tk[tk]["net_gex"] = round(ng_val, 2)

                    # #1 Bearish Put Sweeps & Downside Breakdowns
                    if (not skip_flow) and tk_put_cands and tk_ppct_g >= 45.0:
                        pw_broken = bool(pw_val > 0 and sp <= pw_val)
                        pw_dist_pct = round(((sp - pw_val) / max(sp, 1e-4)) * 100.0, 2) if pw_val > 0 else None
                        for pnd in tk_put_cands:
                            sc_p = 34.0
                            sc_p += min(24.0, max(0.0, (math.log10(max(10_000.0, pnd["est_premium"])) - 4.0) * 10.5))
                            sc_p += min(13.0, pnd["vol_oi_ratio"] * 4.2)
                            sc_p += 12.0 if pnd["execution_side"] == "ASK_SIDE" else (6.0 if pnd["execution_side"] == "ABOVE_MID" else 0.0)
                            sc_p += min(8.0, max(0.0, (tk_ppct_g - 45.0) * 0.22))
                            sc_p += 5.0 if d_chg_g <= -0.5 else 0.0
                            sc_p += 7.0 if pw_broken else 0.0
                            sc_p += 5.0 if ng_val < 0 else 0.0
                            sc_p += 5.0 if pnd["tier"] == 1 else 0.0
                            pnd["score"] = round(max(40.0, min(99.0, sc_p)), 1)
                        tk_put_cands.sort(key=lambda x: (x["tier"] == 1, x["score"], x["est_premium"]), reverse=True)
                        p_lead = tk_put_cands[0]
                        if pw_broken:
                            bd_lbl = "💥 PUT WALL BREAK"
                        elif ng_val < 0 and d_chg_g <= -0.75:
                            bd_lbl = "⚡ NEG-GEX CRASH"
                        else:
                            bd_lbl = "🩸 PUT SWEEP"
                        p_lead["put_wall"] = round(pw_val, 2) if pw_val > 0 else None
                        p_lead["pw_dist_pct"] = pw_dist_pct
                        p_lead["net_gex"] = round(ng_val, 2)
                        p_lead["ticker_put_pct"] = tk_ppct_g
                        p_lead["ticker_today_vol"] = int(tk_tot_g)
                        p_lead["breakdown_label"] = bd_lbl
                        p_lead["sector"] = sec_tk
                        p_lead["extra_unusual_puts"] = max(0, len(tk_put_cands) - 1)
                        bearish_put_leads.append(p_lead)

                    # #2 Smart-Money Bullish Put Sellers (Floor Builders)
                    if (not skip_flow) and tk_put_sell_cands:
                        for ps in tk_put_sell_cands:
                            near_pw = bool(pw_val > 0 and abs(ps["strike"] - pw_val) / max(sp, 1e-4) <= 0.03)
                            sc_ps = 36.0
                            sc_ps += min(24.0, max(0.0, (math.log10(max(10_000.0, ps["est_premium"])) - 4.0) * 10.5))
                            sc_ps += min(12.0, ps["vol_oi_ratio"] * 4.0)
                            sc_ps += 10.0 if d_chg_g <= -0.3 else (4.0 if d_chg_g <= 0.5 else 0.0)
                            sc_ps += 10.0 if near_pw else 0.0
                            sc_ps += 5.0 if ng_val > 0 else 0.0
                            ps["score"] = round(max(42.0, min(99.0, sc_ps)), 1)
                            ps["_near_pw"] = near_pw
                        tk_put_sell_cands.sort(key=lambda x: (x["score"], x["est_premium"]), reverse=True)
                        ps_lead = tk_put_sell_cands[0]
                        near_pw_flag = bool(ps_lead.pop("_near_pw", False))
                        if d_chg_g <= -0.5:
                            fl_lbl = "🛡️ DIP FLOOR BUILDER"
                        elif near_pw_flag:
                            fl_lbl = "🧱 DEFENDING PUT WALL"
                        else:
                            fl_lbl = "🏦 BULLISH PUT WRITE"
                        ps_lead["put_wall"] = round(pw_val, 2) if pw_val > 0 else None
                        ps_lead["floor_label"] = fl_lbl
                        ps_lead["ticker_call_pct"] = tk_cpct_g
                        ps_lead["ticker_today_vol"] = int(tk_tot_g)
                        ps_lead["sector"] = sec_tk
                        put_seller_leads.append(ps_lead)

                    # #3 Stealth Whale Accumulation (Big Flow, Flat Price)
                    if (not skip_flow) and tk_stealth_cands:
                        aligned_st = [
                            stc for stc in tk_stealth_cands
                            if (stc["direction"] == "BULLISH" and tk_cpct_g >= 58.0)
                            or (stc["direction"] == "BEARISH" and tk_ppct_g >= 55.0)
                        ]
                        if aligned_st:
                            for stc in aligned_st:
                                sc_st = 38.0
                                sc_st += max(0.0, 14.0 - abs(d_chg_g) * 9.0)
                                sc_st += min(24.0, max(0.0, (math.log10(max(10_000.0, stc["est_premium"])) - 4.0) * 10.5))
                                sc_st += min(13.0, stc["vol_oi_ratio"] * 4.5)
                                sc_st += 10.0 if stc["execution_side"] == "ASK_SIDE" else 4.0
                                stc["score"] = round(max(42.0, min(99.0, sc_st)), 1)
                            aligned_st.sort(key=lambda x: (x["score"], x["est_premium"]), reverse=True)
                            st_lead = aligned_st[0]
                            st_lead["coil_label"] = "🧲 FLAT COIL" if abs(d_chg_g) <= 0.5 else "🤫 STEALTH LOAD"
                            st_lead["ticker_call_pct"] = tk_cpct_g
                            st_lead["ticker_put_pct"] = tk_ppct_g
                            st_lead["ticker_today_vol"] = int(tk_tot_g)
                            st_lead["sector"] = sec_tk
                            stealth_leads.append(st_lead)

                    # #4 Live IV Surge / Rumor & Leak Detector
                    if (not skip_flow) and base_info.get("atm_iv_30d") and rec.get("atm_iv_30d"):
                        try:
                            base_iv = float(base_info["atm_iv_30d"])
                            now_iv = float(rec["atm_iv_30d"])
                            if 0.10 <= base_iv <= 2.2 and 0.10 <= now_iv <= 2.5:
                                iv_chg_pts = round((now_iv - base_iv) * 100.0, 1)
                                iv_rel_pct = round(((now_iv - base_iv) / max(base_iv, 0.05)) * 100.0, 1)
                                if iv_chg_pts >= 3.0 and iv_rel_pct >= 8.0 and tk_tot_g >= iv_min_vol:
                                    iv_90 = float(rec.get("iv_90d") or 0.0)
                                    backwardation = bool(iv_90 > 0 and now_iv > iv_90 * 1.03)
                                    if iv_rel_pct >= 20.0 and abs(d_chg_g) <= 3.5:
                                        iv_lbl = "🚨 RUMOR / EVENT POP"
                                    elif iv_rel_pct >= 15.0:
                                        iv_lbl = "🔥 VOL EXPANSION"
                                    else:
                                        iv_lbl = "⚡ IV BIDDING UP"
                                    sc_iv = min(99.0, max(45.0, 42.0 + iv_chg_pts * 2.1 + iv_rel_pct * 0.7 + (8.0 if backwardation else 0.0)))
                                    iv_surge_leads.append({
                                        "ticker": tk,
                                        "spot_price": round(float(sp), 2),
                                        "day_change_pct": d_chg_raw,
                                        "iv_now_pct": round(now_iv * 100.0, 1),
                                        "iv_base_pct": round(base_iv * 100.0, 1),
                                        "iv_chg_pts": iv_chg_pts,
                                        "iv_rel_pct": iv_rel_pct,
                                        "backwardation": backwardation,
                                        "iv_label": iv_lbl,
                                        "top_contract": top_any_contract,
                                        "ticker_today_vol": int(tk_tot_g),
                                        "ticker_call_pct": tk_cpct_g,
                                        "sector": sec_tk,
                                        "score": round(sc_iv, 1),
                                    })
                        except Exception:
                            pass

                    # #5 Live Gamma Flip Crossovers & OpEx Pin Magnets
                    if not skip_flow:
                        base_sp = float(base_info.get("spot_price") or 0.0)
                        if base_sp <= 0 and d_chg_raw is not None and abs(d_chg_g) < 95.0:
                            base_sp = sp / max(0.05, 1.0 + d_chg_g / 100.0)
                        fp_ev = None
                        if gf_val and gf_val > 0 and tk_tot_g >= 400:
                            gf_dist_abs = abs((sp - gf_val) / max(sp, 1e-4)) * 100.0
                            if base_sp > gf_val >= sp:
                                fp_ev = ("FLIP_BEAR", "🔴 FLIPPED NEG-GEX", gf_val, round(((sp - gf_val) / max(sp, 1e-4)) * 100.0, 2), 92.0)
                            elif base_sp > 0 and base_sp < gf_val <= sp:
                                fp_ev = ("FLIP_BULL", "🟢 FLIPPED LONG-GEX", gf_val, round(((sp - gf_val) / max(sp, 1e-4)) * 100.0, 2), 90.0)
                            elif gf_dist_abs <= 0.75:
                                fp_ev = ("AT_FLIP", "⚡ TESTING GAMMA FLIP", gf_val, round(((sp - gf_val) / max(sp, 1e-4)) * 100.0, 2), 82.0 - gf_dist_abs * 10.0)
                        if fp_ev is None and ng_val > 0 and (opex_gex_v >= 25.0 or tk_tot_g >= 1500):
                            pin_cands = []
                            if cw_val > 0:
                                pin_cands.append(("PIN_CW", "🧲 CALL WALL PIN", cw_val, abs((sp - cw_val) / max(sp, 1e-4)) * 100.0))
                            if pw_val > 0:
                                pin_cands.append(("PIN_PW", "🧲 PUT WALL PIN", pw_val, abs((sp - pw_val) / max(sp, 1e-4)) * 100.0))
                            if mp_val > 0:
                                pin_cands.append(("PIN_MP", "🧲 MAX PAIN PIN", mp_val, abs((sp - mp_val) / max(sp, 1e-4)) * 100.0))
                            pin_cands = [pc for pc in pin_cands if pc[3] <= 0.65]
                            if pin_cands:
                                pin_cands.sort(key=lambda x: x[3])
                                et_p, lb_p, lv_p, ad_p = pin_cands[0]
                                fp_ev = (et_p, lb_p, lv_p, round(((sp - lv_p) / max(sp, 1e-4)) * 100.0, 2), 78.0 - ad_p * 18.0 + min(12.0, opex_gex_v * 0.16))
                        if fp_ev is not None:
                            et_p, lb_p, lv_p, sd_p, sc_fp = fp_ev
                            sc_fp += min(8.0, math.log10(max(100.0, tk_tot_g)) * 1.4)
                            flip_pin_leads.append({
                                "ticker": tk,
                                "spot_price": round(float(sp), 2),
                                "day_change_pct": d_chg_raw,
                                "event_type": et_p,
                                "event_label": lb_p,
                                "key_level": round(float(lv_p), 2),
                                "dist_pct": sd_p,
                                "gamma_flip": round(gf_val, 2) if gf_val else None,
                                "call_wall": round(cw_val, 2) if cw_val > 0 else None,
                                "put_wall": round(pw_val, 2) if pw_val > 0 else None,
                                "max_pain": round(mp_val, 2) if mp_val > 0 else None,
                                "net_gex": round(ng_val, 2),
                                "opex_gex_pct": round(opex_gex_v, 1),
                                "ticker_today_vol": int(tk_tot_g),
                                "ticker_call_pct": tk_cpct_g,
                                "sector": sec_tk,
                                "score": round(max(45.0, min(99.0, sc_fp)), 1),
                            })

                    # #6 Upside Cap / Call Writers (BID_SIDE calls into strength)
                    if (not skip_flow) and tk_call_write_cands:
                        for cwr in tk_call_write_cands:
                            near_cw = bool(cw_val > 0 and abs(cwr["strike"] - cw_val) / max(sp, 1e-4) <= 0.03)
                            sc_cw = 36.0
                            sc_cw += min(24.0, max(0.0, (math.log10(max(10_000.0, cwr["est_premium"])) - 4.0) * 10.5))
                            sc_cw += min(12.0, cwr["vol_oi_ratio"] * 4.0)
                            sc_cw += 10.0 if d_chg_g >= 0.3 else (4.0 if d_chg_g >= -0.3 else 0.0)
                            sc_cw += 10.0 if near_cw else 0.0
                            sc_cw += 4.0 if cw_val > 0 and sp >= cw_val * 0.985 else 0.0
                            cwr["score"] = round(max(42.0, min(99.0, sc_cw)), 1)
                            cwr["_near_cw"] = near_cw
                        tk_call_write_cands.sort(key=lambda x: (x["score"], x["est_premium"]), reverse=True)
                        cw_lead = tk_call_write_cands[0]
                        near_cw_flag = bool(cw_lead.pop("_near_cw", False))
                        if near_cw_flag:
                            cap_lbl = "🧱 CAPPING AT WALL"
                        elif d_chg_g >= 0.5:
                            cap_lbl = "⚠️ SELLING INTO RALLY"
                        else:
                            cap_lbl = "📉 CALL OVERWRITE"
                        cw_lead["call_wall"] = round(cw_val, 2) if cw_val > 0 else None
                        cw_lead["cap_label"] = cap_lbl
                        cw_lead["ticker_call_pct"] = tk_cpct_g
                        cw_lead["ticker_today_vol"] = int(tk_tot_g)
                        cw_lead["sector"] = sec_tk
                        call_writer_leads.append(cw_lead)

                    # Live Gamma Squeeze Detector (strictly since 9:30 AM ET open, zero extra API calls)
                    if (not skip_flow) and short_dte_top_call is not None and rec.get("call_wall"):
                        cw_dist_pct = round(((cw_val - sp) / max(sp, 1e-4)) * 100.0, 2)
                        gf_dist_pct = round(((sp - gf_val) / max(sp, 1e-4)) * 100.0, 2) if (gf_val and gf_val > 0) else None
                        sd_share_pct = round((short_dte_call_vol / max(1, today_call_vol)) * 100.0, 1)

                        wall_trig = (-4.5 <= cw_dist_pct <= 3.5)
                        neg_gex_trig = (ng_val < 0 and d_chg_g >= 1.2 and tk_cpct_g >= 68.0 and short_dte_call_prem >= 75_000)
                        if (
                            cw_val > 0
                            and d_chg_g >= -0.75
                            and tk_cpct_g >= 60.0
                            and short_dte_call_vol >= g_min_vol
                            and short_dte_call_prem >= g_min_prem
                            and (wall_trig or neg_gex_trig)
                        ):
                            is_g_strict = (
                                (-3.5 <= cw_dist_pct <= 2.5 and short_dte_call_vol >= g_strict_vol and short_dte_call_prem >= g_strict_prem and tk_cpct_g >= 65.0 and d_chg_g >= 0.0)
                                or (cw_dist_pct <= 0.0 and short_dte_call_prem >= max(35_000, int(round(100_000 * early_scale))) and tk_cpct_g >= 62.0 and d_chg_g >= 0.5)
                            )
                            g_sc = 34.0
                            if -3.0 <= cw_dist_pct <= 0.0:
                                g_sc += 18.0
                            elif 0.0 < cw_dist_pct <= 1.2:
                                g_sc += 14.0
                            elif 1.2 < cw_dist_pct <= 3.0:
                                g_sc += 9.0
                            if ng_val < 0 and d_chg_g >= 1.5:
                                g_sc += 6.0
                            g_sc += min(18.0, max(0.0, (math.log10(max(10_000.0, short_dte_call_prem)) - 4.0) * 8.5))
                            g_sc += min(10.0, sd_share_pct * 0.12)
                            g_sc += min(8.0, max(0.0, (tk_cpct_g - 60.0) * 0.25))
                            g_sc += min(8.0, max(0.0, d_chg_g * 2.2))
                            g_sc += 8.0 if short_dte_top_call["execution_side"] == "ASK_SIDE" else (4.0 if short_dte_top_call["execution_side"] == "ABOVE_MID" else 0.0)
                            g_sc += min(5.0, opex_gex_v * 0.07)
                            gamma_leads.append({
                                "tier": 1 if is_g_strict else 2,
                                "ticker": tk,
                                "spot_price": round(float(sp), 2),
                                "day_change_pct": d_chg_raw,
                                "call_wall": round(cw_val, 2),
                                "cw_dist_pct": cw_dist_pct,
                                "gamma_flip": round(gf_val, 2) if gf_val else None,
                                "gf_dist_pct": gf_dist_pct,
                                "net_gex": round(ng_val, 2),
                                "opex_gex_pct": round(opex_gex_v, 1),
                                "short_dte_call_vol": int(short_dte_call_vol),
                                "short_dte_call_prem": float(round(short_dte_call_prem, 0)),
                                "short_dte_share_pct": sd_share_pct,
                                "short_dte_ask_vol": int(short_dte_ask_vol),
                                "ticker_call_pct": tk_cpct_g,
                                "ticker_today_vol": int(tk_tot_g),
                                "contract": short_dte_top_call["contract"],
                                "strike": short_dte_top_call["strike"],
                                "expiration": short_dte_top_call["expiration"],
                                "dte": short_dte_top_call["dte"],
                                "otm_pct": short_dte_top_call["otm_pct"],
                                "today_vol": short_dte_top_call["today_vol"],
                                "open_interest": short_dte_top_call["open_interest"],
                                "vol_oi_ratio": short_dte_top_call["vol_oi_ratio"],
                                "vwap": short_dte_top_call["vwap"],
                                "last_price": short_dte_top_call["last_price"],
                                "bid": short_dte_top_call["bid"],
                                "ask": short_dte_top_call["ask"],
                                "est_premium": short_dte_top_call["est_premium"],
                                "execution_side": short_dte_top_call["execution_side"],
                                "last_trade_et": short_dte_top_call["last_trade_et"],
                                "sector": sector_map.get(tk, ""),
                                "score": round(max(45.0, min(99.0, g_sc)), 1),
                            })

            # Load / update intraday flow tape for Repeat-Wave Tracking, Strike Laddering & Whale Cost-Basis Drift
            flow_tape = {"session_date": today_et_str, "by_ticker": {}}
            if os.path.exists(RTH_FLOW_TAPE_PATH):
                try:
                    with open(RTH_FLOW_TAPE_PATH, "r") as tf:
                        loaded_tape = json.load(tf)
                    if isinstance(loaded_tape, dict) and loaded_tape.get("session_date") == today_et_str:
                        flow_tape = loaded_tape
                except Exception:
                    pass
            tape_by_tk = flow_tape.setdefault("by_ticker", {})
            now_et_lbl = now_et.strftime("%I:%M %p ET").lstrip("0")

            for lead in ticker_leads:
                tk_l = lead["ticker"]
                t_rec = tape_by_tk.get(tk_l)
                if not isinstance(t_rec, dict):
                    t_rec = {
                        "first_seen_et": lead.get("last_trade_et") or now_et_lbl,
                        "spot_at_first_alert": float(lead["spot_price"]),
                        "first_contract": lead["contract"],
                        "first_strike": float(lead["strike"]),
                        "vwap_at_first_alert": float(lead["vwap"]),
                        "strikes_seen": [],
                        "waves": [],
                    }
                    tape_by_tk[tk_l] = t_rec

                strikes_seen = list(t_rec.get("strikes_seen") or [])
                for sk_v in (lead.get("_qual_strikes") or [lead["strike"]]):
                    sk_f = round(float(sk_v), 2)
                    if sk_f not in strikes_seen:
                        strikes_seen.append(sk_f)
                t_rec["strikes_seen"] = strikes_seen

                waves = list(t_rec.get("waves") or [])
                cur_vol = int(lead["today_vol"])
                cur_prem = float(lead["est_premium"])
                cur_strike = float(lead["strike"])
                w_time = lead.get("last_trade_et") or now_et_lbl
                if not waves:
                    waves.append({
                        "time_et": w_time,
                        "vol": cur_vol,
                        "delta_vol": cur_vol,
                        "prem": cur_prem,
                        "delta_prem": cur_prem,
                        "strike": cur_strike,
                        "spot": float(lead["spot_price"]),
                        "vwap": float(lead["vwap"]),
                    })
                else:
                    lw = waves[-1]
                    if cur_vol >= int(lw.get("vol") or 0) + max(100, int(int(lw.get("vol") or 0) * 0.15)) or cur_strike != float(lw.get("strike") or 0):
                        waves.append({
                            "time_et": now_et_lbl,
                            "vol": cur_vol,
                            "delta_vol": max(0, cur_vol - int(lw.get("vol") or 0)) if cur_strike == float(lw.get("strike") or 0) else cur_vol,
                            "prem": cur_prem,
                            "delta_prem": max(0.0, cur_prem - float(lw.get("prem") or 0.0)) if cur_strike == float(lw.get("strike") or 0) else cur_prem,
                            "strike": cur_strike,
                            "spot": float(lead["spot_price"]),
                            "vwap": float(lead["vwap"]),
                        })
                        waves = waves[-12:]
                t_rec["waves"] = waves
                wave_count = len(waves)
                wave_timeline = "→".join(str(w.get("time_et") or "").replace(" ET", "") for w in waves[-4:]) + " ET"

                if len(strikes_seen) >= 2 and max(strikes_seen) > strikes_seen[0]:
                    camp_type = "STRIKE_LADDER"
                    camp_lbl = "🪜 STRIKE LADDER"
                elif wave_count >= 2:
                    camp_type = "REPEAT_RELOAD"
                    camp_lbl = f"🔁 RELOADING x{wave_count}"
                elif int(lead.get("extra_unusual_calls") or 0) > 0:
                    camp_type = "MULTI_STRIKE"
                    camp_lbl = f"🎯 {int(lead['extra_unusual_calls']) + 1} STRIKES"
                else:
                    camp_type = "FRESH_SWEEP"
                    camp_lbl = "⚡ FRESH SWEEP"

                sp_first = float(t_rec.get("spot_at_first_alert") or lead["spot_price"])
                stock_drift_pct = round(((float(lead["spot_price"]) - sp_first) / max(sp_first, 1e-4)) * 100.0, 2)
                t_rec["scan_hits"] = int(t_rec.get("scan_hits") or 0) + 1
                is_just_spotted = (t_rec["scan_hits"] <= 1 and abs(stock_drift_pct) < 0.05)

                # Mark-to-market option P&L vs contract's session VWAP (always live even on Wave 1!)
                opt_bid = float(lead.get("bid") or 0.0)
                opt_ask = float(lead.get("ask") or 0.0)
                opt_vwap = max(0.01, float(lead.get("vwap") or 0.01))
                opt_mark = (0.5 * (opt_bid + opt_ask)) if (opt_bid > 0 and opt_ask > opt_bid) else float(lead.get("last_price") or opt_vwap)
                opt_pnl_pct = round(max(-95.0, min(500.0, ((opt_mark - opt_vwap) / opt_vwap) * 100.0)), 1)

                if is_just_spotted:
                    cb_status, cb_lbl = "JUST_SPOTTED", f"🆕 SPOTTED @ ${sp_first:.2f}"
                elif -1.5 <= stock_drift_pct <= 1.2:
                    cb_status, cb_lbl = "AT_WHALE_COST", "🎯 AT WHALE COST"
                elif 1.2 < stock_drift_pct <= 3.5:
                    cb_status, cb_lbl = "CONFIRMING", "⚡ CONFIRMING"
                elif stock_drift_pct > 3.5:
                    cb_status, cb_lbl = "EXTENDED", "⚠️ EXTENDED"
                else:
                    cb_status, cb_lbl = (
                        ("WHALE_DEFENDING", "🛡️ DEFENDING") if wave_count >= 2 else ("UNDERWATER", "🩸 UNDERWATER")
                    )

                d_chg_l = float(lead.get("day_change_pct") or 0.0)
                if (stock_drift_pct >= 0.8 or d_chg_l >= 1.2) and lead["execution_side"] in ("ASK_SIDE", "ABOVE_MID"):
                    rx_state, rx_lbl = "IGNITION", "🚀 IGNITION"
                elif -1.2 <= stock_drift_pct <= 1.2 and (wave_count >= 2 or lead["vol_oi_ratio"] >= 1.25):
                    rx_state, rx_lbl = "STEALTH_COIL", "🧲 STEALTH COIL"
                elif d_chg_l <= -2.0 and lead["ticker_call_pct"] < 68.0:
                    rx_state, rx_lbl = "HEDGE_TRAP", "🪤 HEDGE / FADE"
                else:
                    rx_state, rx_lbl = "ACCUMULATING", "🟢 ACCUMULATING"

                lead["first_seen_et"] = t_rec["first_seen_et"]
                lead["spot_at_first_alert"] = round(sp_first, 2)
                lead["stock_drift_pct"] = stock_drift_pct
                lead["option_mark"] = round(opt_mark, 2)
                lead["option_pnl_pct"] = opt_pnl_pct
                lead["wave_count"] = wave_count
                lead["wave_timeline"] = wave_timeline
                lead["incremental_vol"] = int(waves[-1].get("delta_vol") or 0)
                lead["campaign_type"] = camp_type
                lead["campaign_label"] = camp_lbl
                lead["cost_basis_status"] = cb_status
                lead["cost_basis_label"] = cb_lbl
                lead["reaction_state"] = rx_state
                lead["reaction_label"] = rx_lbl
                lead["score"] = round(min(99.0, float(lead["score"]) + min(6.0, (wave_count - 1) * 2.5)), 1)
                lead.pop("_qual_strikes", None)

            try:
                os.makedirs(DATA_DIR, exist_ok=True)
                tmp_tp = RTH_FLOW_TAPE_PATH + ".tmp"
                with open(tmp_tp, "w") as tf:
                    json.dump(flow_tape, tf)
                os.replace(tmp_tp, RTH_FLOW_TAPE_PATH)
            except Exception as _te:
                print(f"[RTH Flow Tape] Save warning: {_te}")

            ticker_leads.sort(key=lambda x: (x["tier"] == 1, x["score"], x["est_premium"]), reverse=True)
            top_10_bullish = ticker_leads[:10]
            done_et = datetime.datetime.now(et_zone)
            done_et_lbl = done_et.strftime("%I:%M %p ET").lstrip("0")
            live_unusual_bullish = {
                "session_date": today_et_str,
                "since_label": "Since 9:30 AM ET Open",
                "updated_at_et": done_et_lbl,
                "mins_since_open": int(round(actual_mins)),
                "tickers_scanned": len(contracts_by_tk),
                "total_qualifying_tickers": len(ticker_leads),
                "strict_count": sum(1 for x in top_10_bullish if x["tier"] == 1),
                "top_10": top_10_bullish,
                "top_5": top_10_bullish[:5],
            }

            # Load / update persistent intraday Gamma Squeeze tape (Call Wall Rolling Up, Waves, Drift, Option P&L)
            gamma_tape = {"session_date": today_et_str, "by_ticker": {}}
            if os.path.exists(RTH_GAMMA_TAPE_PATH):
                try:
                    with open(RTH_GAMMA_TAPE_PATH, "r") as gtf:
                        loaded_gt = json.load(gtf)
                    if isinstance(loaded_gt, dict) and loaded_gt.get("session_date") == today_et_str:
                        gamma_tape = loaded_gt
                except Exception:
                    pass
            gt_by_tk = gamma_tape.setdefault("by_ticker", {})

            for g_lead in gamma_leads:
                tk_g = g_lead["ticker"]
                g_rec = gt_by_tk.get(tk_g)
                if not isinstance(g_rec, dict):
                    g_rec = {
                        "first_seen_et": g_lead.get("last_trade_et") or now_et_lbl,
                        "spot_at_first_alert": float(g_lead["spot_price"]),
                        "first_call_wall": float(g_lead["call_wall"]),
                        "scan_hits": 0,
                        "waves": [],
                    }
                    gt_by_tk[tk_g] = g_rec

                g_waves = list(g_rec.get("waves") or [])
                cur_sd_vol = int(g_lead["short_dte_call_vol"])
                cur_cw = float(g_lead["call_wall"])
                gw_time = g_lead.get("last_trade_et") or now_et_lbl
                if not g_waves:
                    g_waves.append({
                        "time_et": gw_time,
                        "short_dte_vol": cur_sd_vol,
                        "delta_vol": cur_sd_vol,
                        "call_wall": cur_cw,
                        "spot": float(g_lead["spot_price"]),
                    })
                else:
                    lgw = g_waves[-1]
                    if cur_sd_vol >= int(lgw.get("short_dte_vol") or 0) + max(150, int(int(lgw.get("short_dte_vol") or 0) * 0.15)) or cur_cw != float(lgw.get("call_wall") or 0):
                        g_waves.append({
                            "time_et": now_et_lbl,
                            "short_dte_vol": cur_sd_vol,
                            "delta_vol": max(0, cur_sd_vol - int(lgw.get("short_dte_vol") or 0)),
                            "call_wall": cur_cw,
                            "spot": float(g_lead["spot_price"]),
                        })
                        g_waves = g_waves[-12:]
                g_rec["waves"] = g_waves
                g_wave_count = len(g_waves)
                g_wave_tl = "→".join(str(w.get("time_et") or "").replace(" ET", "") for w in g_waves[-4:]) + " ET"

                first_cw = float(g_rec.get("first_call_wall") or cur_cw)
                wall_rolled_up = bool(cur_cw > first_cw + 0.01)
                g_sp_first = float(g_rec.get("spot_at_first_alert") or g_lead["spot_price"])
                g_drift_pct = round(((float(g_lead["spot_price"]) - g_sp_first) / max(g_sp_first, 1e-4)) * 100.0, 2)
                g_rec["scan_hits"] = int(g_rec.get("scan_hits") or 0) + 1
                g_just_spotted = (g_rec["scan_hits"] <= 1 and abs(g_drift_pct) < 0.05)

                g_bid = float(g_lead.get("bid") or 0.0)
                g_ask = float(g_lead.get("ask") or 0.0)
                g_vwap = max(0.01, float(g_lead.get("vwap") or 0.01))
                g_mark = (0.5 * (g_bid + g_ask)) if (g_bid > 0 and g_ask > g_bid) else float(g_lead.get("last_price") or g_vwap)
                g_opt_pnl = round(max(-95.0, min(500.0, ((g_mark - g_vwap) / g_vwap) * 100.0)), 1)

                cw_d = float(g_lead["cw_dist_pct"])
                d_chg_f = float(g_lead.get("day_change_pct") or 0.0)
                if wall_rolled_up:
                    sq_stage, sq_lbl = "WALL_ROLLING_UP", f"🧱 WALL ROLL ${first_cw:g}→${cur_cw:g}"
                elif cw_d <= 0.0 and d_chg_f >= 0.3:
                    sq_stage, sq_lbl = "WALL_BREAKOUT", "🔥 CALL WALL BREAK"
                elif 0.0 < cw_d <= 2.5:
                    sq_stage, sq_lbl = "PIN_PRESSURE", "⚡ HAMMERING WALL"
                elif float(g_lead["net_gex"]) < 0:
                    sq_stage, sq_lbl = "FLIP_IGNITION", "💥 NEG-GEX IGNITION"
                else:
                    sq_stage, sq_lbl = "GAMMA_BUILD", "📈 GAMMA BUILDING"

                if g_just_spotted:
                    g_cb_st, g_cb_lbl = "JUST_SPOTTED", f"🆕 SPOTTED @ ${g_sp_first:.2f}"
                elif -1.2 <= g_drift_pct <= 1.2:
                    g_cb_st, g_cb_lbl = "AT_ENTRY", "🎯 AT SQUEEZE BASE"
                elif 1.2 < g_drift_pct <= 3.5:
                    g_cb_st, g_cb_lbl = "SQUEEZING", "🚀 SQUEEZING"
                elif g_drift_pct > 3.5:
                    g_cb_st, g_cb_lbl = "EXTENDED", "⚠️ EXTENDED"
                else:
                    g_cb_st, g_cb_lbl = "PULLBACK", "🔄 WALL RETEST"

                g_lead["first_seen_et"] = g_rec["first_seen_et"]
                g_lead["first_call_wall"] = round(first_cw, 2)
                g_lead["wall_rolled_up"] = wall_rolled_up
                g_lead["spot_at_first_alert"] = round(g_sp_first, 2)
                g_lead["stock_drift_pct"] = g_drift_pct
                g_lead["option_mark"] = round(g_mark, 2)
                g_lead["option_pnl_pct"] = g_opt_pnl
                g_lead["wave_count"] = g_wave_count
                g_lead["wave_timeline"] = g_wave_tl
                g_lead["squeeze_stage"] = sq_stage
                g_lead["squeeze_label"] = sq_lbl
                g_lead["cost_basis_status"] = g_cb_st
                g_lead["cost_basis_label"] = g_cb_lbl
                g_lead["score"] = round(min(99.0, float(g_lead["score"]) + (4.0 if wall_rolled_up else 0.0) + min(5.0, (g_wave_count - 1) * 2.5)), 1)

            try:
                os.makedirs(DATA_DIR, exist_ok=True)
                tmp_gt = RTH_GAMMA_TAPE_PATH + ".tmp"
                with open(tmp_gt, "w") as gtf:
                    json.dump(gamma_tape, gtf)
                os.replace(tmp_gt, RTH_GAMMA_TAPE_PATH)
            except Exception as _gte:
                print(f"[RTH Gamma Tape] Save warning: {_gte}")

            gamma_leads.sort(key=lambda x: (x["tier"] == 1, x["score"], x["short_dte_call_prem"]), reverse=True)
            top_10_gamma = gamma_leads[:10]
            done_et_g = datetime.datetime.now(et_zone)
            live_gamma_squeeze = {
                "session_date": today_et_str,
                "since_label": "Since 9:30 AM ET Open",
                "updated_at_et": done_et_g.strftime("%I:%M %p ET").lstrip("0"),
                "mins_since_open": int(round(actual_mins)),
                "tickers_scanned": len(contracts_by_tk),
                "total_qualifying_tickers": len(gamma_leads),
                "strict_count": sum(1 for x in top_10_gamma if x["tier"] == 1),
                "top_10": top_10_gamma,
            }

            _upd_lbl_all = done_et_g.strftime("%I:%M %p ET").lstrip("0")
            _base_meta = {
                "session_date": today_et_str,
                "since_label": "Since 9:30 AM ET Open",
                "updated_at_et": _upd_lbl_all,
                "mins_since_open": int(round(actual_mins)),
                "tickers_scanned": len(contracts_by_tk),
            }

            # #1 Bearish Put Sweeps
            bearish_put_leads.sort(key=lambda x: (x["tier"] == 1, x["score"], x["est_premium"]), reverse=True)
            top_10_bearish = bearish_put_leads[:10]
            live_unusual_bearish = {
                **_base_meta,
                "total_qualifying_tickers": len(bearish_put_leads),
                "strict_count": sum(1 for x in top_10_bearish if x["tier"] == 1),
                "top_10": top_10_bearish,
            }

            # #2 Bullish Put Sellers
            put_seller_leads.sort(key=lambda x: (x["score"], x["est_premium"]), reverse=True)
            top_10_put_sellers = put_seller_leads[:10]
            live_put_sellers = {
                **_base_meta,
                "total_qualifying_tickers": len(put_seller_leads),
                "top_10": top_10_put_sellers,
            }

            # #3 Stealth Whale Accumulation (enrich wave_count from tape_by_tk if seen)
            for st_it in stealth_leads:
                t_st = tape_by_tk.get(st_it["ticker"])
                st_it["wave_count"] = len(t_st.get("waves") or []) if isinstance(t_st, dict) else 0
            stealth_leads.sort(key=lambda x: (x["score"], x["est_premium"]), reverse=True)
            top_10_stealth = stealth_leads[:10]
            live_stealth_accumulation = {
                **_base_meta,
                "total_qualifying_tickers": len(stealth_leads),
                "bullish_count": sum(1 for x in top_10_stealth if x["direction"] == "BULLISH"),
                "bearish_count": sum(1 for x in top_10_stealth if x["direction"] == "BEARISH"),
                "top_10": top_10_stealth,
            }

            # #4 Live IV Surge
            iv_surge_leads.sort(key=lambda x: (x["score"], x["iv_chg_pts"]), reverse=True)
            top_10_iv = iv_surge_leads[:10]
            live_iv_surge = {
                **_base_meta,
                "total_qualifying_tickers": len(iv_surge_leads),
                "top_10": top_10_iv,
            }

            # #5 Live Gamma Flip Crossovers & OpEx Pin Magnets
            flip_pin_leads.sort(key=lambda x: (x["event_type"].startswith("FLIP"), x["score"]), reverse=True)
            top_10_fp = flip_pin_leads[:10]
            live_gamma_flip_pins = {
                **_base_meta,
                "total_qualifying_tickers": len(flip_pin_leads),
                "flip_count": sum(1 for x in top_10_fp if x["event_type"].startswith("FLIP") or x["event_type"] == "AT_FLIP"),
                "pin_count": sum(1 for x in top_10_fp if x["event_type"].startswith("PIN_")),
                "top_10": top_10_fp,
            }

            # #6 Call Writers (Upside Cap)
            call_writer_leads.sort(key=lambda x: (x["score"], x["est_premium"]), reverse=True)
            top_10_cw = call_writer_leads[:10]
            live_call_writers = {
                **_base_meta,
                "total_qualifying_tickers": len(call_writer_leads),
                "top_10": top_10_cw,
            }

            # #7 Live Sector Rotation & Price-vs-Flow Divergences
            tot_mkt_call_prem = sum(v["call_prem"] for v in sector_agg.values())
            tot_mkt_put_prem = sum(v["put_prem"] for v in sector_agg.values())
            sectors_out = []
            for s_rec in sector_agg.values():
                s_tot = s_rec["call_prem"] + s_rec["put_prem"]
                if s_tot <= 0:
                    continue
                s_net = s_rec["call_prem"] - s_rec["put_prem"]
                s_cpct = round((s_rec["call_prem"] / max(1.0, s_tot)) * 100.0, 1)
                sectors_out.append({
                    "sector": s_rec["sector"],
                    "call_prem": round(s_rec["call_prem"], 0),
                    "put_prem": round(s_rec["put_prem"], 0),
                    "net_prem": round(s_net, 0),
                    "total_prem": round(s_tot, 0),
                    "call_pct": s_cpct,
                    "call_vol": s_rec["call_vol"],
                    "put_vol": s_rec["put_vol"],
                    "bull_tickers": s_rec["bull_tickers"],
                    "bear_tickers": s_rec["bear_tickers"],
                    "tickers_count": s_rec["tickers_count"],
                    "top_ticker": s_rec["top_ticker"],
                    "top_ticker_net": round(s_rec["top_ticker_net"], 0),
                })
            sectors_out.sort(key=lambda x: abs(x["net_prem"]), reverse=True)
            divergence_leads.sort(key=lambda x: (x["score"], max(x["call_prem"], x["put_prem"])), reverse=True)
            live_sector_rotation = {
                **_base_meta,
                "total_qualifying_tickers": len(sectors_out),
                "total_call_prem": round(tot_mkt_call_prem, 0),
                "total_put_prem": round(tot_mkt_put_prem, 0),
                "net_prem": round(tot_mkt_call_prem - tot_mkt_put_prem, 0),
                "sectors": sectors_out[:12],
                "divergences": divergence_leads[:10],
            }

            # ------------------------------------------------------------------
            # #8 (UPGRADE #2): LAST 10-MIN VELOCITY TAPE (ΔVol / Δ$ / Pace Accel)
            # ------------------------------------------------------------------
            now_ts_v = time.time()
            vel_tape = {"session_date": today_et_str, "snapshots": []}
            if os.path.exists(RTH_VELOCITY_TAPE_PATH):
                try:
                    with open(RTH_VELOCITY_TAPE_PATH, "r") as vf:
                        loaded_vt = json.load(vf)
                    if isinstance(loaded_vt, dict) and loaded_vt.get("session_date") == today_et_str:
                        vel_tape = loaded_vt
                except Exception:
                    pass
            prev_snaps = [s for s in (vel_tape.get("snapshots") or []) if isinstance(s, dict) and isinstance(s.get("by_ticker"), dict)]
            cands_10 = [s for s in prev_snaps if 45.0 <= (now_ts_v - float(s.get("ts") or 0.0)) <= 1500.0]
            if cands_10:
                ref_snap = min(cands_10, key=lambda s: abs((now_ts_v - float(s.get("ts") or 0.0)) - 600.0))
            else:
                cands_fb = [s for s in prev_snaps if (now_ts_v - float(s.get("ts") or 0.0)) >= 15.0]
                ref_snap = cands_fb[0] if cands_fb else None

            ref_bt = ref_snap.get("by_ticker") if ref_snap else {}
            global_has_delta = ref_snap is not None
            global_win_min = max(0.5, round((now_ts_v - float(ref_snap.get("ts") or now_ts_v)) / 60.0, 1)) if ref_snap else 10.0
            ref_time_et = str(ref_snap.get("time_et") or "") if ref_snap else ""

            compact_cur_bt = {
                tk_v: {
                    "call_vol": info["call_vol"],
                    "put_vol": info["put_vol"],
                    "call_prem": info["call_prem"],
                    "put_prem": info["put_prem"],
                    "spot": info["spot"],
                    "sn_cnt": int(info.get("sn_cnt") or 0),
                }
                for tk_v, info in cur_vel_by_tk.items()
            }
            prev_snaps.append({
                "ts": round(now_ts_v, 1),
                "time_et": _upd_lbl_all,
                "by_ticker": compact_cur_bt,
            })
            vel_tape["session_date"] = today_et_str
            vel_tape["snapshots"] = prev_snaps[-12:]
            try:
                os.makedirs(DATA_DIR, exist_ok=True)
                tmp_vt = RTH_VELOCITY_TAPE_PATH + ".tmp"
                with open(tmp_vt, "w") as vf:
                    json.dump(vel_tape, vf)
                os.replace(tmp_vt, RTH_VELOCITY_TAPE_PATH)
            except Exception as _ve:
                print(f"[RTH Velocity Tape] Save warning: {_ve}", flush=True)

            vel_metrics_by_tk: Dict[str, Dict[str, Any]] = {}
            velocity_leads: List[Dict[str, Any]] = []
            scale_win_v = max(0.25, global_win_min / 10.0) if (global_has_delta and global_win_min < 3.0) else 1.0
            vel_min_vol = max(40, int(round(150 * scale_win_v)))
            vel_min_prem = max(10_000, int(round(35_000 * scale_win_v)))

            for tk_v, info in cur_vel_by_tk.items():
                cur_cv = int(info["call_vol"])
                cur_pv = int(info["put_vol"])
                cur_cp = float(info["call_prem"])
                cur_pp = float(info["put_prem"])
                cur_sp = float(info["spot"])
                prev_v = ref_bt.get(tk_v) if ref_snap else None

                cur_sn_cnt = int(info.get("sn_cnt") or 0)
                prev_sn_cnt = int(prev_v.get("sn_cnt") or -1) if isinstance(prev_v, dict) else -1
                coverage_ok = (
                    isinstance(prev_v, dict)
                    and prev_sn_cnt > 0
                    and abs(cur_sn_cnt - prev_sn_cnt) <= 1
                )

                if coverage_ok:
                    d_cv_raw = cur_cv - int(prev_v.get("call_vol") or 0)
                    d_pv_raw = cur_pv - int(prev_v.get("put_vol") or 0)
                    d_v_raw = max(0, d_cv_raw) + max(0, d_pv_raw)
                    tot_day_v = max(1, cur_cv + cur_pv)
                    # Reject impossible single-scan missing-chunk artifacts (>45% of a 60m+ session in <=5m)
                    is_artifact = (actual_mins >= 60.0 and global_win_min <= 5.0 and (d_v_raw / tot_day_v) > 0.45)
                else:
                    is_artifact = True

                if coverage_ok and not is_artifact:
                    has_d = True
                    win_m = global_win_min
                    d_cv = max(0, cur_cv - int(prev_v.get("call_vol") or 0))
                    d_pv = max(0, cur_pv - int(prev_v.get("put_vol") or 0))
                    d_v = d_cv + d_pv
                    d_cp = max(0.0, cur_cp - float(prev_v.get("call_prem") or 0.0))
                    d_pp = max(0.0, cur_pp - float(prev_v.get("put_prem") or 0.0))
                    d_pr = d_cp + d_pp
                    d_net = d_cp - d_pp
                    prev_sp = float(prev_v.get("spot") or cur_sp)
                    d_sp_pct = round(((cur_sp - prev_sp) / max(prev_sp, 1e-4)) * 100.0, 2)
                    avg_rate = max(1.0, (cur_cv + cur_pv) / max(1.0, actual_mins))
                    cur_rate = d_v / max(0.5, win_m)
                    accel = round(min(12.0, cur_rate / avg_rate), 2)
                else:
                    has_d = False
                    win_m = 10.0
                    s10 = min(1.0, 10.0 / max(10.0, actual_mins))
                    d_cv = int(round(cur_cv * s10))
                    d_pv = int(round(cur_pv * s10))
                    d_v = d_cv + d_pv
                    d_cp = round(cur_cp * s10, 0)
                    d_pp = round(cur_pp * s10, 0)
                    d_pr = d_cp + d_pp
                    d_net = d_cp - d_pp
                    d_sp_pct = round(float(info.get("day_change_pct") or 0.0), 2)
                    accel = 1.0

                vel_metrics_by_tk[tk_v] = {
                    "delta_10m_vol": int(d_v),
                    "delta_10m_prem": round(float(d_pr), 0),
                    "delta_10m_net_prem": round(float(d_net), 0),
                    "delta_10m_window_min": win_m,
                    "velocity_accel": accel,
                    "has_delta_baseline": has_d,
                }

                if (not info.get("is_etf")) and d_v >= vel_min_vol and d_pr >= vel_min_prem:
                    d_cpct = round((d_cv / max(1, d_v)) * 100.0, 1)
                    if d_cpct >= 62.0:
                        v_dir, v_dir_lbl = "CALL_SURGE", "🟢 CALL SURGE"
                    elif d_cpct <= 38.0:
                        v_dir, v_dir_lbl = "PUT_SURGE", "🔴 PUT SURGE"
                    else:
                        v_dir, v_dir_lbl = "TWO_WAY_BURST", "⚡ TWO-WAY BURST"
                    if has_d and accel >= 1.5:
                        p_lbl = f"🔥 {accel:.1f}× ACCEL"
                    elif has_d:
                        p_lbl = "⚡ LIVE BURST"
                    else:
                        p_lbl = "⏱️ 10M PACE"
                    skew_mag = abs(d_cpct - 50.0)
                    v_sc = (
                        34.0
                        + min(28.0, max(0.0, (math.log10(max(10_000.0, d_pr)) - 4.0) * 11.0))
                        + min(18.0, max(0.0, (accel - 0.8) * 6.5) if has_d else 6.0)
                        + min(10.0, skew_mag * 0.22)
                        + min(8.0, abs(d_sp_pct) * 3.0)
                    )
                    velocity_leads.append({
                        "ticker": tk_v,
                        "spot_price": cur_sp,
                        "day_change_pct": info.get("day_change_pct"),
                        "delta_10m_vol": int(d_v),
                        "delta_10m_call_vol": int(d_cv),
                        "delta_10m_put_vol": int(d_pv),
                        "delta_10m_prem": round(float(d_pr), 0),
                        "delta_10m_net_prem": round(float(d_net), 0),
                        "delta_10m_call_pct": d_cpct,
                        "delta_spot_pct": d_sp_pct,
                        "delta_10m_window_min": win_m,
                        "velocity_accel": accel,
                        "has_delta_baseline": has_d,
                        "direction": v_dir,
                        "direction_label": v_dir_lbl,
                        "pace_label": p_lbl,
                        "top_contract": info.get("top_contract"),
                        "sector": info.get("sector") or "",
                        "score": round(max(42.0, min(99.0, v_sc)), 1),
                    })

            velocity_leads.sort(key=lambda x: (x["has_delta_baseline"], x["score"], x["delta_10m_prem"]), reverse=True)
            top_10_velocity = velocity_leads[:10]
            live_velocity_surge = {
                **_base_meta,
                "has_delta_baseline": global_has_delta,
                "window_min": global_win_min,
                "baseline_time_et": ref_time_et,
                "total_qualifying_tickers": len(velocity_leads),
                "top_10": top_10_velocity,
            }

            # Attach velocity metrics to all ticker-level live scanner lists
            for _lst_ref in (
                ticker_leads, gamma_leads, bearish_put_leads, put_seller_leads,
                stealth_leads, iv_surge_leads, flip_pin_leads, call_writer_leads,
            ):
                for _it in _lst_ref:
                    _vm = vel_metrics_by_tk.get(str(_it.get("ticker") or ""))
                    if _vm:
                        _it.update(_vm)

            # ------------------------------------------------------------------
            # #9 (UPGRADE #1): LIVE SUPER-CONFLUENCE (Multi-Scanner Overlap)
            # ------------------------------------------------------------------
            conf_map: Dict[str, Dict[str, Any]] = {}

            def _add_conf(item: dict, key: str, badge: str, polarity: str):
                tk_c = str(item.get("ticker") or "").upper()
                if not tk_c:
                    return
                cm = conf_map.setdefault(tk_c, {
                    "ticker": tk_c,
                    "signals": {},
                    "scores": [],
                    "best_contract": None,
                    "best_prem": 0.0,
                    "spot_price": item.get("spot_price"),
                    "day_change_pct": item.get("day_change_pct"),
                    "sector": item.get("sector") or "",
                    "ticker_call_pct": item.get("ticker_call_pct"),
                    "call_wall": item.get("call_wall"),
                    "put_wall": item.get("put_wall"),
                    "net_gex": item.get("net_gex"),
                })
                if key not in cm["signals"]:
                    cm["signals"][key] = {"key": key, "badge": badge, "polarity": polarity}
                    cm["scores"].append(float(item.get("score") or 70.0))
                if not cm.get("spot_price") and item.get("spot_price"):
                    cm["spot_price"] = item.get("spot_price")
                if cm.get("day_change_pct") is None and item.get("day_change_pct") is not None:
                    cm["day_change_pct"] = item.get("day_change_pct")
                if not cm.get("sector") and item.get("sector"):
                    cm["sector"] = item.get("sector")
                if cm.get("ticker_call_pct") is None and item.get("ticker_call_pct") is not None:
                    cm["ticker_call_pct"] = item.get("ticker_call_pct")
                for _lk in ("call_wall", "put_wall", "net_gex"):
                    if cm.get(_lk) is None and item.get(_lk) is not None:
                        cm[_lk] = item.get(_lk)
                prem_i = float(item.get("est_premium") or item.get("short_dte_call_prem") or item.get("call_prem") or 0.0)
                if item.get("contract") and prem_i >= cm["best_prem"]:
                    cm["best_prem"] = prem_i
                    cm["best_contract"] = {
                        "contract": item.get("contract"),
                        "strike": item.get("strike"),
                        "expiration": item.get("expiration"),
                        "dte": item.get("dte"),
                        "opt_code": item.get("opt_code") or ("P" if "P" in str(item.get("contract") or "")[6:13] else "C"),
                        "est_premium": round(prem_i, 0),
                    }

            for _x in ticker_leads:
                _add_conf(_x, "unusual", "🔥 Unusual Calls", "BULL")
            for _x in gamma_leads:
                _add_conf(_x, "gamma", "⚡ Gamma Squeeze", "BULL")
            for _x in put_seller_leads:
                _add_conf(_x, "put_sellers", "🏦 Put Sellers", "BULL")
            for _x in bearish_put_leads:
                _add_conf(_x, "bearish_puts", "🩸 Bearish Puts", "BEAR")
            for _x in call_writer_leads:
                _add_conf(_x, "call_writers", "⚠️ Call Writers", "BEAR")
            for _x in stealth_leads:
                if _x.get("direction") == "BEARISH":
                    _add_conf(_x, "stealth", "🤫 Stealth Puts", "BEAR")
                else:
                    _add_conf(_x, "stealth", "🤫 Stealth Calls", "BULL")
            for _x in iv_surge_leads:
                _add_conf(_x, "iv_surge", "💣 IV Surge", "VOL")
            for _x in flip_pin_leads:
                et_f = str(_x.get("event_type") or "")
                if et_f == "FLIP_BULL":
                    _add_conf(_x, "flip_pins", "🟢 Flipped Long-GEX", "BULL")
                elif et_f == "FLIP_BEAR":
                    _add_conf(_x, "flip_pins", "🔴 Flipped Neg-GEX", "BEAR")
                else:
                    _add_conf(_x, "flip_pins", "🧲 Flip/Pin", "VOL")
            for _x in divergence_leads:
                if _x.get("div_type") == "BULLISH_DIV":
                    _add_conf(_x, "divergence", "🟢 Red/Whale Calls", "BULL")
                else:
                    _add_conf(_x, "divergence", "🔴 Green/Whale Puts", "BEAR")

            super_confluence_leads: List[Dict[str, Any]] = []
            conf_tags_by_tk: Dict[str, List[str]] = {}
            for tk_c, cm in conf_map.items():
                sigs = list(cm["signals"].values())
                sig_cnt = len(sigs)
                if sig_cnt < 2:
                    continue
                conf_tags_by_tk[tk_c] = [s["badge"] for s in sigs]
                bull_cnt = sum(1 for s in sigs if s["polarity"] == "BULL")
                bear_cnt = sum(1 for s in sigs if s["polarity"] == "BEAR")
                vol_cnt = sum(1 for s in sigs if s["polarity"] == "VOL")
                if (bull_cnt >= 2 and bear_cnt == 0) or (bull_cnt >= 3 and bull_cnt > bear_cnt):
                    align_k, align_lbl = "BULLISH_A_PLUS", "🏆 BULLISH A++"
                elif (bear_cnt >= 2 and bull_cnt == 0) or (bear_cnt >= 3 and bear_cnt > bull_cnt):
                    align_k, align_lbl = "BEARISH_A_PLUS", "🏆 BEARISH A++"
                elif vol_cnt >= 1 and (bull_cnt >= 1 or bear_cnt >= 1) and not (bull_cnt >= 1 and bear_cnt >= 1):
                    align_k, align_lbl = "VOL_REGIME", "⚡ VOL CONFLUENCE"
                else:
                    align_k, align_lbl = "BATTLEGROUND", "⚔️ BATTLEGROUND"

                avg_sc = (sum(cm["scores"]) / len(cm["scores"])) if cm["scores"] else 70.0
                vm_c = vel_metrics_by_tk.get(tk_c) or {}
                d10_prem = float(vm_c.get("delta_10m_prem") or 0.0)
                sc_conf = (
                    48.0
                    + min(30.0, sig_cnt * 10.0)
                    + (10.0 if align_k in ("BULLISH_A_PLUS", "BEARISH_A_PLUS") else 4.0 if align_k == "VOL_REGIME" else 0.0)
                    + min(10.0, avg_sc * 0.10)
                    + (4.0 if d10_prem >= 50_000 else 0.0)
                )
                v_info_tk = cur_vel_by_tk.get(tk_c) or {}
                super_confluence_leads.append({
                    "ticker": tk_c,
                    "spot_price": round(float(cm.get("spot_price") or v_info_tk.get("spot") or 0.0), 2),
                    "day_change_pct": cm.get("day_change_pct"),
                    "sector": cm.get("sector") or v_info_tk.get("sector") or "",
                    "signal_count": sig_cnt,
                    "bull_count": bull_cnt,
                    "bear_count": bear_cnt,
                    "vol_count": vol_cnt,
                    "alignment": align_k,
                    "alignment_label": align_lbl,
                    "signals": sigs,
                    "best_contract": cm.get("best_contract") or v_info_tk.get("top_contract"),
                    "call_wall": cm.get("call_wall") if cm.get("call_wall") is not None else v_info_tk.get("call_wall"),
                    "put_wall": cm.get("put_wall") if cm.get("put_wall") is not None else v_info_tk.get("put_wall"),
                    "net_gex": cm.get("net_gex") if cm.get("net_gex") is not None else v_info_tk.get("net_gex"),
                    "ticker_call_pct": cm.get("ticker_call_pct"),
                    "score": round(min(99.0, max(50.0, sc_conf)), 1),
                    **vm_c,
                })

            super_confluence_leads.sort(
                key=lambda x: (
                    x["alignment"] in ("BULLISH_A_PLUS", "BEARISH_A_PLUS"),
                    x["signal_count"],
                    x["score"],
                    float(x.get("delta_10m_prem") or 0.0),
                ),
                reverse=True,
            )
            top_10_super = super_confluence_leads[:10]
            live_super_confluence = {
                **_base_meta,
                "total_qualifying_tickers": len(super_confluence_leads),
                "bullish_count": sum(1 for x in super_confluence_leads if x["alignment"] == "BULLISH_A_PLUS"),
                "bearish_count": sum(1 for x in super_confluence_leads if x["alignment"] == "BEARISH_A_PLUS"),
                "battleground_count": sum(1 for x in super_confluence_leads if x["alignment"] == "BATTLEGROUND"),
                "top_10": top_10_super,
            }

            # Annotate inline confluence_count & confluence_tags across all live tabs
            for _lst_ref in (
                ticker_leads, gamma_leads, bearish_put_leads, put_seller_leads,
                stealth_leads, iv_surge_leads, flip_pin_leads, call_writer_leads,
                velocity_leads,
            ):
                for _it in _lst_ref:
                    _tags = conf_tags_by_tk.get(str(_it.get("ticker") or "").upper())
                    if _tags:
                        _it["confluence_count"] = len(_tags)
                        _it["confluence_tags"] = _tags

            t_calc = round(time.time() - t_ca0, 2)
            print(
                f"[RTH Phase] calc={t_calc}s (saved={len(saved_records)}, unusual={len(top_10_bullish)}, "
                f"gamma={len(top_10_gamma)}, bear={len(top_10_bearish)}, psell={len(top_10_put_sellers)}, "
                f"stealth={len(top_10_stealth)}, iv={len(top_10_iv)}, fp={len(top_10_fp)}, "
                f"cwrite={len(top_10_cw)}, sec={len(sectors_out)}, div={len(divergence_leads[:10])}, "
                f"super={len(top_10_super)}/{len(super_confluence_leads)}, vel={len(top_10_velocity)} delta={global_has_delta} win={global_win_min}m)",
                flush=True,
            )
        except Exception as e:
            print(f"[RTH Options Refresh] Alpaca wave warning: {e}", flush=True)

    # Path B: Tradier Production real-time fallback only (capped at 15s; skip hanging Yahoo Finance during live RTH)
    missing_top = [tk for tk in targets[:25] if tk not in alpaca_success_syms][:8]
    if missing_top and tradier_client is not None and tradier_client.is_configured():
        from concurrent.futures import TimeoutError as FuturesTimeoutError

        def _fallback_worker(tk):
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
                    return od.process_single_chain(tk, cdf, sp, latest_date, prev_skew_map=prev_skew_map)
            except Exception:
                pass
            return None

        ex_b = ThreadPoolExecutor(max_workers=4)
        try:
            b_futs = [ex_b.submit(_fallback_worker, tk) for tk in missing_top]
            for fut in as_completed(b_futs, timeout=15.0):
                try:
                    rec = fut.result()
                    if rec:
                        saved_records.append(rec)
                except Exception:
                    pass
        except (FuturesTimeoutError, TimeoutError):
            print("[RTH Options Refresh] Tradier fallback hit 15s cap.", flush=True)
        finally:
            ex_b.shutdown(wait=False, cancel_futures=True)
        print(f"[RTH Phase] path_b done (missing_top={len(missing_top)}, saved={len(saved_records)})", flush=True)

    t_sv0 = time.time()
    if saved_records:
        conn = sqlite3.connect(DB_PATH, timeout=10.0)
        cur = conn.cursor()
        od._save_records(cur, saved_records)
        conn.commit()
        conn.close()
    t_save = round(time.time() - t_sv0, 2)
    print(f"[RTH Phase] save={t_save}s (total={round(time.time()-t0, 2)}s)", flush=True)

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
        "live_unusual_bullish": live_unusual_bullish,
        "live_gamma_squeeze": live_gamma_squeeze,
        "live_unusual_bearish": live_unusual_bearish,
        "live_put_sellers": live_put_sellers,
        "live_stealth_accumulation": live_stealth_accumulation,
        "live_iv_surge": live_iv_surge,
        "live_gamma_flip_pins": live_gamma_flip_pins,
        "live_call_writers": live_call_writers,
        "live_sector_rotation": live_sector_rotation,
        "live_super_confluence": live_super_confluence,
        "live_velocity_surge": live_velocity_surge,
        "by_ticker": by_ticker,
    })
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(RTH_OVERLAY_PATH, "w") as f:
        json.dump(overlay_payload, f)
    unusual_cnt = len((live_unusual_bullish or {}).get("top_10") or [])
    gamma_cnt = len((live_gamma_squeeze or {}).get("top_10") or [])
    print(
        f"[RTH Options Refresh] Updated {len(saved_records)}/{len(targets)} leaders in "
        f"{overlay_payload['duration_sec']}s (contracts={contracts_cache_status}, "
        f"unusual={unusual_cnt}, gamma={gamma_cnt}, "
        f"db={t_db}s, spot={t_spot}s, ctr={t_contracts}s, snap={t_snaps}s, calc={t_calc}s, save={t_save}s)."
    )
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
