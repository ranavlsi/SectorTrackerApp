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
    return {"updated_at": None, "tickers_refreshed": 0, "live_rth_active": False, "live_unusual_bullish": None, "live_gamma_squeeze": None, "by_ticker": {}}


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
    sector_map = load_sector_map()
    saved_records: List[Dict[str, Any]] = []
    alpaca_success_syms = set()
    day_change_pct_map: Dict[str, float] = {}
    live_unusual_bullish: Optional[Dict[str, Any]] = None
    live_gamma_squeeze: Optional[Dict[str, Any]] = None

    try:
        from zoneinfo import ZoneInfo
        et_zone = ZoneInfo("America/New_York")
    except Exception:
        et_zone = datetime.timezone(datetime.timedelta(hours=-5))
    now_et = datetime.datetime.now(et_zone)
    today_et_str = now_et.strftime("%Y-%m-%d")
    if now_et.weekday() < 5 and (9 * 60 + 30) <= (now_et.hour * 60 + now_et.minute) < (16 * 60):
        mins_since_open = max(15.0, min(390.0, float((now_et.hour * 60 + now_et.minute) - (9 * 60 + 30))))
    else:
        mins_since_open = 390.0
    pace_mult = min(6.0, 390.0 / max(15.0, mins_since_open))

    def _fmt_trade_et(iso_str: str) -> str:
        s = str(iso_str or "")
        if len(s) < 19:
            return ""
        try:
            dt_utc = datetime.datetime.strptime(s[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=datetime.timezone.utc)
            return dt_utc.astimezone(et_zone).strftime("%I:%M %p ET").lstrip("0")
        except Exception:
            return ""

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

            ticker_leads: List[Dict[str, Any]] = []
            gamma_leads: List[Dict[str, Any]] = []
            for tk, c_list in contracts_by_tk.items():
                sp = spot_map.get(tk) or spot_hints.get(tk, 0.0)
                if sp <= 0:
                    continue
                rows = []
                today_call_vol = 0
                today_put_vol = 0
                short_dte_call_vol = 0
                short_dte_call_prem = 0.0
                short_dte_ask_vol = 0
                short_dte_top_call: Optional[Dict[str, Any]] = None
                tk_cands: List[Dict[str, Any]] = []
                skip_flow = tk in _NON_DIRECTIONAL_FLOW_ETFS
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

                    # Strictly today-since-market-open unusual bullish call sweep scan
                    if skip_flow or str(db.get("t") or "")[:10] != today_et_str:
                        continue
                    today_vol = int(float(db.get("v") or 0.0))
                    if today_vol <= 0:
                        continue
                    if opt_type == "calls":
                        today_call_vol += today_vol
                    else:
                        today_put_vol += today_vol
                        continue

                    max_strike_mult = 1.50 if sp < 10.0 else 1.35
                    if strike < sp * 0.95 or strike > sp * max_strike_mult:
                        continue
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
                    oi_int = int(oi)
                    vol_oi = round(today_vol / max(1.0, oi), 2)
                    proj_vol_oi = round(vol_oi * pace_mult, 2)

                    exec_side = "MID"
                    if bid_v > 0 and ask_v > bid_v:
                        mid_v = 0.5 * (bid_v + ask_v)
                        rng_v = ask_v - bid_v
                        if lt_px >= ask_v - 0.15 * rng_v or vwap_v >= ask_v - 0.15 * rng_v:
                            exec_side = "ASK_SIDE"
                        elif lt_px > mid_v or vwap_v > mid_v:
                            exec_side = "ABOVE_MID"
                        elif lt_px <= bid_v + 0.15 * rng_v and vwap_v <= bid_v + 0.20 * rng_v:
                            exec_side = "BID_SIDE"
                    if exec_side == "BID_SIDE":
                        continue

                    otm_pct = round(((strike - sp) / max(sp, 1e-4)) * 100.0, 1)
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

                    is_t1 = (today_vol >= 150 and prem >= 50_000 and vol_oi >= 1.25) or (
                        today_vol >= 300 and prem >= 150_000 and vol_oi >= 0.65
                    )
                    is_t2 = (not is_t1) and (
                        today_vol >= 100 and prem >= 35_000 and (vol_oi >= 0.45 or proj_vol_oi >= 1.50)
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
                        "iv_pct": round(float(iv_v) * 100.0, 1) if (isinstance(iv_v, float) and math.isfinite(iv_v) and iv_v > 0) else None,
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

                if not rows:
                    continue
                cdf = pd.DataFrame(rows)
                rec = od.process_single_chain(tk, cdf, sp, latest_date, prev_skew_map=prev_skew_map)
                if rec:
                    saved_records.append(rec)
                    alpaca_success_syms.add(tk)

                    # Live Gamma Squeeze Detector (strictly since 9:30 AM ET open, zero extra API calls)
                    if (not skip_flow) and short_dte_top_call is not None and rec.get("call_wall"):
                        cw_val = float(rec.get("call_wall") or 0.0)
                        gf_val = float(rec.get("gamma_flip") or 0.0) if rec.get("gamma_flip") else None
                        ng_val = float(rec.get("net_gex") or 0.0)
                        opex_gex_v = float(rec.get("opex_gex_pct") or 0.0)
                        cw_dist_pct = round(((cw_val - sp) / max(sp, 1e-4)) * 100.0, 2)
                        gf_dist_pct = round(((sp - gf_val) / max(sp, 1e-4)) * 100.0, 2) if (gf_val and gf_val > 0) else None
                        tk_tot_g = today_call_vol + today_put_vol
                        tk_cpct_g = round((today_call_vol / max(1, tk_tot_g)) * 100.0, 1)
                        d_chg_raw = day_change_pct_map.get(tk)
                        d_chg_g = float(d_chg_raw) if d_chg_raw is not None else 0.0
                        sd_share_pct = round((short_dte_call_vol / max(1, today_call_vol)) * 100.0, 1)

                        wall_trig = (-4.5 <= cw_dist_pct <= 3.5)
                        neg_gex_trig = (ng_val < 0 and d_chg_g >= 1.2 and tk_cpct_g >= 68.0 and short_dte_call_prem >= 75_000)
                        if (
                            cw_val > 0
                            and d_chg_g >= -0.75
                            and tk_cpct_g >= 60.0
                            and short_dte_call_vol >= 300
                            and short_dte_call_prem >= 35_000
                            and (wall_trig or neg_gex_trig)
                        ):
                            is_g_strict = (
                                (-3.5 <= cw_dist_pct <= 2.5 and short_dte_call_vol >= 600 and short_dte_call_prem >= 75_000 and tk_cpct_g >= 65.0 and d_chg_g >= 0.0)
                                or (cw_dist_pct <= 0.0 and short_dte_call_prem >= 100_000 and tk_cpct_g >= 62.0 and d_chg_g >= 0.5)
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
            live_unusual_bullish = {
                "session_date": today_et_str,
                "since_label": "Since 9:30 AM ET Open",
                "updated_at_et": now_et.strftime("%I:%M %p ET").lstrip("0"),
                "mins_since_open": int(round(mins_since_open)),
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
            live_gamma_squeeze = {
                "session_date": today_et_str,
                "since_label": "Since 9:30 AM ET Open",
                "updated_at_et": now_et.strftime("%I:%M %p ET").lstrip("0"),
                "mins_since_open": int(round(mins_since_open)),
                "tickers_scanned": len(contracts_by_tk),
                "total_qualifying_tickers": len(gamma_leads),
                "strict_count": sum(1 for x in top_10_gamma if x["tier"] == 1),
                "top_10": top_10_gamma,
            }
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
        "live_unusual_bullish": live_unusual_bullish,
        "live_gamma_squeeze": live_gamma_squeeze,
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
