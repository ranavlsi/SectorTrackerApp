#!/usr/bin/env python3
"""
Institutional 1-3 Week Swing Trading Engine 3.0 (Walk-Forward Quant Edition)
Specialized for 5 to 15 trading day swing horizons, empirically redesigned through
research -> backtest -> feedback-loop correction across 1,000 pure US equities (2023-2026).

Key v3.0 Upgrades over v2.0:
1. Clean 1,000-Equity Institutional Universe:
   - Purges ETFs, inverse/leveraged funds, warrants, trusts, and split-distorted tickers
     using official SEC equity registry (company_tickers.json) + market_cap_cache.json + anomaly filters.
   - Normalizes parquet timestamps to prevent SPY date-alignment drops.
2. Empirical Factor & Archetype Selection (6 Walk-Forward Proven Archetypes):
   - Vol Shakeout Spring (vdu_squeeze)
   - PEAD Power-Gap Pullback (pead_drift)
   - RS Leader Dip Resilience (rs_leader)
   - 10/21-EMA Oversold Pullback (ema_pullback)
   - High-Tight Flag Pullback (bull_flag)
   - Deep-Base VCP Volatility Coil (vcp_coil)
3. Transparent 5-Pillar Walk-Forward Score (0-99) with Strictly Monotonic Tiers:
   - Tiers: A+ (>=78) > A (68-77.9) > B (56-67.9) > WATCH (<56)
4. ATR-Normalized Dual-Target Exit Architecture (Replaces Toxic 3.5% Clamp):
   - Catastrophe Hard Stop = Entry - 2.40*ATR14 (eliminates Day 1-2 noise whipsaws)
   - EOD Tripwire Level    = Entry - 1.50*ATR14
   - T1 (50% Harvest, 5-8D) = Entry + 1.75*ATR14 (or RSI5 >= 76 while profitable -> cushion stop)
   - T2 (Runner Target)     = Entry + 3.60*ATR14 (15-trading-day swing horizon)
5. Zero Fabricated Options Flow & Real 9-Section Institutional Checklist:
   - Never fabricates 66% bullish call flow when live options data is unavailable.
   - Renders authentic 9-gate Veto/Grader/Arithmetic checklist where failed vetoes never receive PASS/A.
"""

import os
import sys
import json
import time
import math
import duckdb
import numpy as np
import pandas as pd
from datetime import datetime
from typing import List, Dict, Tuple, Any, Optional

BASE_DIR = '/Users/amitkumar/Desktop/SectorTrackerApp'
PUBLIC_DIR = os.path.join(BASE_DIR, 'public')
DATA_DIR = os.path.join(BASE_DIR, 'backend', 'data')
SEC_CACHE_PATH = os.path.join(BASE_DIR, 'data', 'sec_cache', 'company_tickers.json')
MCAP_CACHE_PATH = os.path.join(DATA_DIR, 'market_cap_cache.json')
LAKEHOUSE_PATH = os.path.join(DATA_DIR, 'daily_ohlcv.parquet')
PROOF_PATH = os.path.join(DATA_DIR, 'swing_v3_backtest_proof.json')
PUBLIC_OUTPUT_PATH = os.path.join(PUBLIC_DIR, 'swing_trading_setups.json')
MARKET_HEALTH_PATH = os.path.join(PUBLIC_DIR, 'market_health.json')

MONTH_NAMES = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

BAD_ETFS = {
    'SPY','QQQ','IWM','DIA','VOO','VTI','IVV','VEA','VWO','EFA','EEM','AGG','BND','TLT','IEF','SHY','LQD','HYG','JNK','TIP',
    'GLD','SLV','USO','UNG','DBA','GDX','GDXJ','XLF','XLK','XLE','XLV','XLI','XLP','XLY','XLU','XLB','XLRE','XLC','SMH','XBI','KRE','XRT','XHB','XOP','OIH','ARKK','ARKG','ARKW',
    'TQQQ','SQQQ','SPXL','SPXS','UPRO','SPXU','UDOW','SDOW','TNA','TZA','SOXL','SOXS','LABU','LABD','FNGU','FNGD','TECL','TECS','YINN','YANG','BOIL','KOLD','UVXY','SVXY','VXX','VIXY',
    'SH','SDS','PSQ','QID','RWM','TWM','DOG','DXD','TSLL','TSLS','NVDL','NVDS','CONL','MSTX','MSTU','MSTZ','BITO','IBIT','FBTC','GBTC','ETHE','ETHA','BIL','SGOV','SHV','JPST','MINT','USFR',
    'SCHD','JEPI','JEPQ','VIG','VYM','VUG','VTV','RSP','MDY','IJH','IJR','IWF','IWD','IWB','IWO','IWN','VNQ','MTUM','QUAL','VLUE','USMV','SPLV','MOAT','KWEB','FXI','EWZ','EWJ','EWY','INDA',
    'TBF','TBT','TMF','TMV','UUP','UDN','FXE','FXY','SGOL','SIVR','PPLT','CPER','COPX','URA','URNM','TAN','ICLN','JETS','ITB','KIE','KBE','IBB','XME','XPH','XSD','IGV','HACK','CIBR','BOTZ','ROBO',
    'PSLV','PHYS','CEF','DBC','PDBC','GSG','WEAT','CORN','SOYB','BNO','UCO','SCO','AGQ','ZSL','UGL','GLL','NUGT','DUST','JNUG','JDST','ERX','ERY','DRIP','GUSH','DPST','FAS','FAZ','CURE','NAIL',
    'VGT','VHT','VFH','VDE','VIS','VCR','VDC','VPU','VAW','VOX','MGK','MGV','SCHG','SCHV','SCHB','SCHX','SPYG','SPYV','SPYD','SDY','DVY','HDV','NOBL','DGRO','DGRW','VXUS','IXUS','ACWI','VT',
    'MUB','MBB','VCIT','VCSH','VCLT','BSV','BIV','BLV','GOVT','IEI','VGSH','VGIT','VGLT','IGSB','IGIB','SJNK','SHYG','ANGL','EMB','VWOB','BNDX','BKLN','SRLN','FLOT','NEAR','ICSH','PULS','BOXX',
    'QQQM','ONEQ','XLG','OEF','VV','VO','VB','VBK','VBR','VOE','VOT','IWR','IWS','IWP','IWV','SPMO','SPHQ','COWZ','CALF','AVUV','AVDV','DFAC','DFAT','DFAS','ESGV','ESGU','ESGD','SUSA','ICF','IYR','SCHH',
    'EWG','EWU','EWC','EWA','EWT','EWH','EWW','EWL','EWQ','EWP','EWI','EWD','EWN','MCHI','ASHR','GXC','VPL','VGK','IEFA','IEMG','SCZ','ACWX','SPDW','SPEM','EFAV','EEMV','FEZ','EZU','HEDJ','DXJ','DBEF',
    'AMLP','AMZA','MLPA','MLPX','EMLP','PAVE','GRID','LIT','REMX','SIL','SILJ','RING','SLVP','PICK','WOOD','MOO','XES','FCG','IEO','IXC','IYE','FENY','KCE','IAI','KBWB','IYF','FNCL',
    'SOXX','PSI','XSW','SKYY','CLOU','WCLD','FINX','IPAY','BLOK','ARKF','ARKQ','ARKX','AIQ','DRIV','IDRV','CARZ','ESPO','HERO','NERD','BETZ','PEJ','PBJ','AWAY','MJ','MSOS','YOLO',
    'QYLD','XYLD','RYLD','DIVO','SVOL','TSLY','NVDY','CONY','MSTY','ULTY','YMAX','YMAG','FEPI','AIPI','SPYI','QQQI','XDTE','QDTE','RDTE','BITX','BITU','SBIT','ETHU','ETHD','AMDL','AMDU','AMDD',
    'NVDX','NVDQ','TSLT','TSLQ','PLTU','PLTD','SMCX','SMCL','GGLL','GGLS','MSFU','MSFD','AAPU','AAPD','AMZU','AMZD','METU','METD',
}

ETF_NAME_KEYWORDS = (
    ' ETF', ' TRUST', ' FUND', ' PROSHARES', ' DIREXION', ' ISHARES', ' VANGUARD',
    ' SPDR', ' INVESCO', ' ULTRA ', ' 2X ', ' 3X ', ' SHORT ', ' INVERSE ',
    ' TREASURY', ' BOND ', ' INDEX ', 'ISHARES ', 'PROSHARES ', 'DIREXION ',
)

SECTOR_MAP = {
    'NVDA': ('Nvidia Corp.', 'Technology'),
    'AAPL': ('Apple Inc.', 'Technology'),
    'MSFT': ('Microsoft Corp.', 'Technology'),
    'AMZN': ('Amazon.com Inc.', 'Consumer Cyclical'),
    'GOOGL': ('Alphabet Inc.', 'Communication Services'),
    'META': ('Meta Platforms Inc.', 'Communication Services'),
    'TSLA': ('Tesla Inc.', 'Consumer Cyclical'),
    'PLTR': ('Palantir Technologies', 'Technology'),
    'AVGO': ('Broadcom Inc.', 'Technology'),
    'AMD': ('Advanced Micro Devices', 'Technology'),
    'ARM': ('Arm Holdings', 'Technology'),
    'ALAB': ('Astera Labs', 'Technology'),
    'RDDT': ('Reddit Inc.', 'Communication Services'),
    'HOOD': ('Robinhood Markets', 'Financial Services'),
    'CAVA': ('Cava Group Inc.', 'Consumer Cyclical'),
    'CRWD': ('CrowdStrike Holdings', 'Technology'),
    'NET': ('Cloudflare Inc.', 'Technology'),
    'FTNT': ('Fortinet Inc.', 'Technology'),
    'PANW': ('Palo Alto Networks', 'Technology'),
    'DELL': ('Dell Technologies', 'Technology'),
    'VLO': ('Valero Energy Corp.', 'Energy'),
    'MPC': ('Marathon Petroleum Corp.', 'Energy'),
    'PSX': ('Phillips 66', 'Energy'),
    'XOM': ('Exxon Mobil Corp.', 'Energy'),
    'CVX': ('Chevron Corp.', 'Energy'),
    'GE': ('GE Aerospace', 'Industrials'),
    'CAT': ('Caterpillar Inc.', 'Industrials'),
    'LLY': ('Eli Lilly and Co.', 'Healthcare'),
    'UNH': ('UnitedHealth Group', 'Healthcare'),
    'JPM': ('JPMorgan Chase & Co.', 'Financial Services'),
    'GS': ('Goldman Sachs Group', 'Financial Services'),
    'MS': ('Morgan Stanley', 'Financial Services'),
    'COIN': ('Coinbase Global', 'Financial Services'),
    'MSTR': ('Strategy Inc.', 'Technology'),
    'NFLX': ('Netflix Inc.', 'Communication Services'),
    'COST': ('Costco Wholesale', 'Consumer Defensive'),
    'WMT': ('Walmart Inc.', 'Consumer Defensive'),
    'TJX': ('TJX Companies', 'Consumer Cyclical'),
    'VEEV': ('Veeva Systems Inc.', 'Healthcare'),
    'WST': ('West Pharmaceutical Services', 'Healthcare'),
    'CNC': ('Centene Corp.', 'Healthcare'),
    'IQV': ('IQVIA Holdings Inc.', 'Healthcare'),
    'MDT': ('Medtronic plc', 'Healthcare'),
    'TMO': ('Thermo Fisher Scientific', 'Healthcare'),
    'ETSY': ('Etsy Inc.', 'Consumer Cyclical'),
    'ABNB': ('Airbnb Inc.', 'Consumer Cyclical'),
    'HAS': ('Hasbro Inc.', 'Consumer Cyclical'),
    'BJ': ("BJ's Wholesale Club", 'Consumer Defensive'),
    'J': ('Jacobs Solutions Inc.', 'Industrials'),
    'SWK': ('Stanley Black & Decker', 'Industrials'),
    'CBOE': ('Cboe Global Markets', 'Financial Services'),
    'MTN': ('Vail Resorts Inc.', 'Consumer Cyclical'),
    'TDOC': ('Teladoc Health Inc.', 'Healthcare'),
    'VSXY': ("Victoria's Secret & Co.", 'Consumer Cyclical'),
}

SECTOR_TO_ETF = {
    'technology': 'XLK',
    'semiconductors': 'SMH',
    'energy': 'XLE',
    'healthcare': 'XLV',
    'financial services': 'XLF',
    'financials': 'XLF',
    'industrials': 'XLI',
    'consumer cyclical': 'XLY',
    'consumer discretionary': 'XLY',
    'consumer defensive': 'XLP',
    'consumer staples': 'XLP',
    'utilities': 'XLU',
    'basic materials': 'XLB',
    'materials': 'XLB',
    'real estate': 'XLRE',
    'communication services': 'XLC',
}

ARCHETYPE_META = {
    'vdu_squeeze': {
        'setup_name': 'Vol Shakeout Spring',
        'category_badge': '⚡ Vol Shakeout',
        'timeframe': '5-15 Trading Days',
        'trail_rule': 'Catastrophe ATR Stop -> 21-EMA / T1 Cushion',
    },
    'pead_drift': {
        'setup_name': 'PEAD Power-Gap Pullback',
        'category_badge': '💥 PEAD Shelf',
        'timeframe': '5-15 Trading Days',
        'trail_rule': 'Gap-Day Floor or 1.5*ATR EOD Tripwire',
    },
    'rs_leader': {
        'setup_name': 'RS Leader Dip Resilience',
        'category_badge': '🚀 RS Leader',
        'timeframe': '5-15 Trading Days',
        'trail_rule': '1.5*ATR EOD Tripwire -> 21-EMA Runner',
    },
    'ema_pullback': {
        'setup_name': '10/21-EMA Oversold Pullback',
        'category_badge': '📈 EMA Pullback',
        'timeframe': '5-15 Trading Days',
        'trail_rule': '2.4*ATR Floor -> T1 Cushion Stop',
    },
    'bull_flag': {
        'setup_name': 'High-Tight Flag Pullback',
        'category_badge': '🚩 Bull Flag',
        'timeframe': '5-15 Trading Days',
        'trail_rule': '1.5*ATR EOD Tripwire -> 10-EMA Trail',
    },
    'vcp_coil': {
        'setup_name': 'Deep-Base VCP Coil',
        'category_badge': '🌀 VCP Coil',
        'timeframe': '7-15 Trading Days',
        'trail_rule': '2.4*ATR Floor -> 21-EMA Trail',
    },
}

DUAL_LISTED_TSX = {
    'AEM': 'AEM.TO', 'CNQ': 'CNQ.TO', 'WPM': 'WPM.TO', 'TD': 'TD.TO',
    'SHOP': 'SHOP.TO', 'ENB': 'ENB.TO', 'SU': 'SU.TO', 'BMO': 'BMO.TO',
    'BNS': 'BNS.TO', 'RY': 'RY.TO', 'GOLD': 'ABX.TO',
}


def load_json_safe(path_or_name: str) -> Any:
    path = path_or_name if os.path.isabs(path_or_name) else os.path.join(PUBLIC_DIR, path_or_name)
    if os.path.exists(path):
        try:
            with open(path, 'r') as f:
                txt = f.read().replace(': NaN', ': 0.0').replace(': Infinity', ': 0.0').replace(': -Infinity', ': 0.0')
                return json.loads(txt)
        except Exception as e:
            print(f"[SwingEngine 3.0] Warning loading {os.path.basename(path)}: {e}")
    return {}


def load_equity_registry() -> Tuple[set, Dict[str, Dict[str, Any]]]:
    """Loads official SEC equity tickers + cached market cap/sector metadata."""
    sec_raw = load_json_safe(SEC_CACHE_PATH)
    sec_set = {str(k).upper().strip() for k in sec_raw.keys()} if isinstance(sec_raw, dict) else set()
    mcap_raw = load_json_safe(MCAP_CACHE_PATH)
    mcap_cache = {str(k).upper().strip(): v for k, v in mcap_raw.items() if isinstance(v, dict)} if isinstance(mcap_raw, dict) else {}
    return sec_set, mcap_cache


def is_clean_us_equity(
    sym: str,
    sec_set: Optional[set] = None,
    mcap_cache: Optional[Dict[str, Dict[str, Any]]] = None,
    rs_map: Optional[Dict[str, Any]] = None,
) -> bool:
    """Strictly filters out ETFs, leveraged/inverse funds, trusts, warrants, and OTC artifacts."""
    if not sym:
        return False
    t = str(sym).upper().strip()
    if t in BAD_ETFS or '.' in t or '-' in t or len(t) > 5:
        return False
    if len(t) >= 5 and t.endswith('W'):
        return False

    if sec_set and t not in sec_set and t not in SECTOR_MAP:
        return False

    mc = (mcap_cache or {}).get(t) or {}
    mc_name = str(mc.get('name') or '').upper()
    if mc.get('is_etf') is True and mc_name:
        return False
    if any(k in mc_name for k in ETF_NAME_KEYWORDS):
        return False

    rs_info = (rs_map or {}).get(t) or {}
    rs_name = str(rs_info.get('name') or '').upper()
    rs_sec = str(rs_info.get('sector') or '').upper()
    if rs_sec in ('ETF', 'EXCHANGE TRADED FUND', 'FUND'):
        return False
    if any(k in rs_name for k in ETF_NAME_KEYWORDS):
        return False

    return True


def get_profile(
    ticker: str,
    mcap_cache: Optional[Dict[str, Dict[str, Any]]] = None,
    rs_map: Optional[Dict[str, Any]] = None,
) -> Tuple[str, str, str, Optional[float]]:
    """Resolves authentic company name, GICS sector, industry, and Market Cap ($B)."""
    t = str(ticker).upper().strip()
    mc = (mcap_cache or {}).get(t) or {}
    rs_item = (rs_map or {}).get(t) or {}

    name = mc.get('name') or rs_item.get('name') or SECTOR_MAP.get(t, (t, ''))[0] or t
    sector = mc.get('sector') or rs_item.get('sector') or SECTOR_MAP.get(t, (t, 'US Equity'))[1] or 'US Equity'
    industry = mc.get('industry') or rs_item.get('industry') or ''
    mcap_val = float(mc.get('market_cap') or 0.0)
    mcap_b = round(mcap_val / 1e9, 1) if mcap_val > 1e6 else None
    return str(name), str(sector), str(industry), mcap_b


def build_cross_engine_lookups() -> Dict[str, Any]:
    """Loads authentic cross-screener lookups from public/*.json using actual keys (zero fabricated options)."""
    rs_raw = load_json_safe('rs_scanner_results.json')
    rs_map = {str(it['ticker']).upper(): it for it in (rs_raw.get('results') or []) if isinstance(it, dict) and it.get('ticker')}

    seas_raw = load_json_safe('seasonality_results.json')
    seas_map = {}
    for bucket in ['all_candidates', 'top_picks', 'seasonal_breakout_leaders', 'upcoming_monthly_tailwinds']:
        for item in (seas_raw.get(bucket) or []):
            t = str(item.get('ticker') or '').upper() if isinstance(item, dict) else ''
            if t and t not in seas_map:
                seas_map[t] = item

    opt_raw = load_json_safe('options_screener.json')
    opt_map = {str(r['ticker']).upper(): r for r in (opt_raw.get('data') or []) if isinstance(r, dict) and r.get('ticker')}
    unusual_map = {}
    for c in (opt_raw.get('unusual_whales') or []):
        t = str(c.get('ticker') or '').upper() if isinstance(c, dict) else ''
        if t and (t not in unusual_map or float(c.get('vol_oi_ratio', 0)) > float(unusual_map[t].get('vol_oi_ratio', 0))):
            unusual_map[t] = c

    # Upcoming Earnings guard from earnings_data.json
    earn_raw = load_json_safe('earnings_data.json')
    earn_map = {}
    today_dt = datetime.now().date()
    if isinstance(earn_raw, list):
        for row in earn_raw:
            if not isinstance(row, dict) or not row.get('ticker'):
                continue
            t = str(row['ticker']).upper()
            ed_str = str(row.get('earnings_date') or row.get('date') or '')[:10]
            dte_e = None
            if len(ed_str) == 10:
                try:
                    dte_e = (datetime.strptime(ed_str, '%Y-%m-%d').date() - today_dt).days
                except Exception:
                    dte_e = None
            earn_map[t] = {'earnings_date': ed_str, 'days_to_earnings': dte_e}

    # Sector RRG quadrants from sector_flow.json
    sec_raw = load_json_safe('sector_flow.json')
    etf_quad_map = {}
    rrg_node = sec_raw.get('rrg') if isinstance(sec_raw, dict) else None
    if isinstance(rrg_node, dict):
        for etf_sym, info in rrg_node.items():
            if isinstance(info, dict):
                etf_quad_map[str(etf_sym).upper()] = str(info.get('quadrant') or 'Neutral')
        for quad_bucket, list_val in rrg_node.items():
            if isinstance(list_val, list):
                for item in list_val:
                    if isinstance(item, dict) and item.get('symbol'):
                        etf_quad_map[str(item['symbol']).upper()] = str(item.get('quadrant') or quad_bucket.title())

    engine_hits: Dict[str, List[str]] = {}
    def _add_hit(t_raw: Any, label: str):
        t = str(t_raw or '').upper().strip()
        if not t:
            return
        lst = engine_hits.setdefault(t, [])
        if label not in lst:
            lst.append(label)

    for t, item in rs_map.items():
        if item.get('is_blue_dot'):
            _add_hit(t, '🔵 Blue Dot RS')
        elif float(item.get('rs_rating') or 0) >= 85:
            _add_hit(t, f"RS {int(float(item.get('rs_rating')))}")

    for t, item in seas_map.items():
        s = item.get('seasonality') or {}
        if float(s.get('cur_month_win') or 0) >= 65:
            _add_hit(t, f"🌊 {int(float(s.get('cur_month_win')))}% Seasonal")

    for t, row in opt_map.items():
        if float(row.get('call_vol_pct') or 0) >= 62 and float(row.get('opt_vol_ratio') or 0) >= 1.1:
            _add_hit(t, f"🐳 {int(float(row.get('call_vol_pct')))}% Call Flow")

    sqz = load_json_safe('squeeze_results.json')
    for bucket in ['imminent_breakouts', 'squeeze_started', 'all_squeezes']:
        for item in (sqz.get(bucket) or []):
            if isinstance(item, dict):
                _add_hit(item.get('ticker'), '🔥 Apex Squeeze')

    for fn, key, badge in [
        ('first_ma_pullback_results.json', 'results', '🛡️ 1st MA Pullback'),
        ('wick_absorption_results.json', 'results', '🧲 Wick Absorption'),
        ('clean_uptrend_results.json', 'stocks', '✨ Clean Uptrend'),
        ('best_acting_stocks.json', 'stocks', '⚡ Best Acting'),
        ('emerging_leaders.json', 'candidates', '🌱 Emerging Leader'),
        ('pre_breakout_ignition_results.json', 'results', '🚀 Pre-Breakout Ignition'),
        ('elliott_wave_results.json', 'stocks', '🌊 Elliott Wave'),
    ]:
        raw = load_json_safe(fn)
        rows = raw.get(key) or raw.get('setups') or raw.get('results') or []
        if isinstance(rows, list):
            for it in rows:
                if isinstance(it, dict):
                    _add_hit(it.get('ticker'), badge)

    return {
        'rs_map': rs_map,
        'seas_map': seas_map,
        'opt_map': opt_map,
        'unusual_map': unusual_map,
        'earn_map': earn_map,
        'etf_quad_map': etf_quad_map,
        'engine_hits': engine_hits,
    }


def load_macro_regime(breadth_live: Optional[float] = None) -> Dict[str, Any]:
    """Extract macro swing regime & strictly consistent pilot/exposure rules."""
    default_regime = {
        'regime': 'SELECTIVE',
        'regime_label': 'Selective Tactical Swing Regime',
        'regime_color': '#f59e0b',
        'score_value': 55.0,
        'size_multiplier': 0.75,
        'recommended_exposure': '40% - 65% Invested (0.75x Pilot Sizing)',
        'exposure_pct': 55,
        'swing_verdict': 'Tactical Market: Use 0.75x sizing, enter strictly A/A+ setups with ATR-normalized 2.4x ATR stops, harvest 50% at T1 (+1.75x ATR).',
        'mco_status': 'Neutral',
        'breadth_above_50': round(breadth_live, 1) if breadth_live is not None else 48.0,
    }

    if os.path.exists(MARKET_HEALTH_PATH):
        try:
            health = load_json_safe(MARKET_HEALTH_PATH)
            cur = health.get('current_health', {})
            score = float(cur.get('score_value', 55.0))
            regime = cur.get('health_regime', 'CAUTIOUS')
            regime_label = cur.get('health_regime_label', 'Cautious (Neutral/Choppy)')
            regime_color = cur.get('health_regime_color', '#f59e0b')
            b50 = float(cur.get('pct_above_50_value', breadth_live if breadth_live is not None else 45.0))

            if score >= 65:
                size_mult = 1.0
                recommended_exp = '75% - 100% Invested (1.0x Full Swing Sizing)'
                exposure_pct = 90
                verdict = 'Risk-On Regime: Deploy 1.0x sizing on A+/A setups. Use 2.4x ATR catastrophe stops, scale 50% at T1 (+1.75x ATR), ride runners to T2 (+3.6x ATR).'
            elif score >= 45:
                size_mult = 0.75
                recommended_exp = '40% - 65% Invested (0.75x Tactical Sizing)'
                exposure_pct = 55
                verdict = 'Selective Regime: Scale risk to 0.75x pilot size. Focus strictly on A+ (≥78) & A (≥68) shakeouts and RS dips with 2.4x ATR stops and 50% T1 harvest.'
            else:
                size_mult = 0.50
                recommended_exp = '15% - 35% Invested (0.50x Defensive Pilot Sizing)'
                exposure_pct = 25
                verdict = 'Risk-Off Defensive Regime: Half-size pilots (0.50x R) strictly in highest-conviction A+ (≥78) setups. Keep 2.4x ATR volatility cushion stops to survive swings and take 50% off quickly at T1 (+1.75x ATR).'

            return {
                'regime': regime,
                'regime_label': regime_label,
                'regime_color': regime_color,
                'score_value': round(score, 1),
                'size_multiplier': size_mult,
                'recommended_exposure': recommended_exp,
                'exposure_pct': exposure_pct,
                'swing_verdict': verdict,
                'mco_status': cur.get('mco_status', 'Neutral'),
                'breadth_above_50': round(b50, 1),
            }
        except Exception as e:
            print(f"[SwingEngine 3.0] Error reading market health: {e}")

    return default_regime


def compute_indicators_v3(df: pd.DataFrame, spy_df: pd.DataFrame) -> Dict[str, Any]:
    """
    Computes vectorized institutional indicators + SPY benchmark alignment.
    Returns a lightweight dictionary of numpy arrays used identically by both live scanner and walk-forward backtester.
    """
    g = df.sort_values('Date').reset_index(drop=True)
    c = g['Close'].values.astype(float)
    o = g['Open'].values.astype(float)
    h = g['High'].values.astype(float)
    l = g['Low'].values.astype(float)
    v = g['Volume'].values.astype(float)
    dt_s = g['Date']

    cs = pd.Series(c); hs = pd.Series(h); ls = pd.Series(l); vs = pd.Series(v)
    prev_c = cs.shift(1)
    abs_1d = (cs / prev_c - 1.0).abs().fillna(0.0)
    bad_split = (abs_1d > 0.45).rolling(25).max().fillna(0).values

    ema10 = cs.ewm(span=10, adjust=False).mean().values
    ema21 = cs.ewm(span=21, adjust=False).mean().values
    sma20 = cs.rolling(20).mean().values
    sma50 = cs.rolling(50).mean().values
    sma200 = cs.rolling(200).mean().values
    sma200_20 = pd.Series(sma200).shift(20).values

    tr = pd.concat([hs - ls, (hs - prev_c).abs(), (ls - prev_c).abs()], axis=1).max(axis=1)
    atr14 = tr.rolling(14).mean().values
    atr5 = tr.rolling(5).mean().values
    atr20 = tr.rolling(20).mean().values
    vol50 = vs.rolling(50).mean().values

    diff = cs.diff()
    def _rsi(n_p: int) -> np.ndarray:
        gn = diff.clip(lower=0).ewm(alpha=1.0 / n_p, adjust=False).mean()
        ls_ = (-diff.clip(upper=0)).ewm(alpha=1.0 / n_p, adjust=False).mean()
        return (100.0 - 100.0 / (1.0 + gn / ls_.replace(0, np.nan))).fillna(50.0).values

    rsi2 = _rsi(2)
    rsi5 = _rsi(5)
    rsi14 = _rsi(14)

    s_spy = spy_df['Close'].reindex(dt_s).ffill().values.astype(float)
    s_spy_sma20 = spy_df['sma20'].reindex(dt_s).ffill().values.astype(float)
    s_spy_ret5 = spy_df['ret5'].reindex(dt_s).ffill().values.astype(float)
    s_spy_ret30 = spy_df['ret30'].reindex(dt_s).ffill().values.astype(float)
    s_spy_vol = spy_df['vol20'].reindex(dt_s).ffill().values.astype(float)

    rs = c / np.where(s_spy > 0, s_spy, np.nan)
    rs_s = pd.Series(rs)
    rs_20 = rs_s.pct_change(20).values
    rs_63 = rs_s.pct_change(63).values
    rs_126 = rs_s.pct_change(126).values
    rs_hi60 = rs_s.rolling(60).max().values
    rs_comp = 0.25 * np.nan_to_num(rs_20) + 0.40 * np.nan_to_num(rs_63) + 0.35 * np.nan_to_num(rs_126)

    hi252 = hs.rolling(min(252, len(g))).max().values
    hi20 = hs.rolling(20).max().values
    hi30 = hs.rolling(30).max().values
    lo30 = ls.rolling(30).min().values
    clv = (c - l) / np.where((h - l) > 0, (h - l), np.nan)

    ret3 = cs.pct_change(3).values
    ret5 = cs.pct_change(5).values
    ret10 = cs.pct_change(10).values
    ret30 = cs.pct_change(min(30, max(2, len(g) - 1))).values
    ret63 = cs.pct_change(63).values
    ret126 = cs.pct_change(126).values

    gap_pct = (o - prev_c.values) / np.where(prev_c.values > 0, prev_c.values, np.nan)
    vol_mult = v / np.where(vol50 > 0, vol50, np.nan)

    std20 = cs.rolling(20).std().values
    bbw = (4.0 * std20) / np.where(sma20 > 0, sma20, np.nan)
    bb_lo = sma20 - 2.0 * std20
    bb_pos = (c - bb_lo) / np.maximum(1e-6, 4.0 * std20)
    z20 = (c - sma20) / np.maximum(1e-6, std20)

    hv10 = np.log(cs / prev_c).rolling(10).std().values * np.sqrt(252) * 100.0
    hv30 = np.log(cs / prev_c).rolling(30).std().values * np.sqrt(252) * 100.0

    r5 = (hs.rolling(5).max() - ls.rolling(5).min()).values / np.where(c > 0, c, np.nan)
    r20 = (hs.rolling(20).max() - ls.rolling(20).min()).values / np.where(c > 0, c, np.nan)

    dn_only = np.where(diff < 0, v, 0.0)
    max_dn10 = pd.Series(dn_only).shift(1).rolling(10).max().values
    pp = ((diff > 0) & (v > max_dn10) & (clv >= 0.55)).astype(int)
    pp_10d = pd.Series(pp).rolling(10).sum().values
    vdu_10d = pd.Series((v <= vol50 * 0.70).astype(int)).rolling(10).sum().values

    up_v30 = pd.Series(np.where(diff > 0, v, 0.0)).rolling(30).sum().values
    dn_v30 = pd.Series(np.where(diff <= 0, v, 0.0)).rolling(30).sum().values
    ud_vol30 = up_v30 / np.maximum(1.0, dn_v30)
    up_days30 = pd.Series((diff > 0).astype(int)).rolling(30).sum().values
    obv = (np.sign(diff) * v).fillna(0.0).cumsum().values
    obv_hi20 = pd.Series(obv).rolling(20).max().values

    return {
        'c': c, 'o': o, 'h': h, 'l': l, 'v': v, 'dt': dt_s, 'bad_split': bad_split,
        'ema10': ema10, 'ema21': ema21, 'sma20': sma20, 'sma50': sma50, 'sma200': sma200, 'sma200_20': sma200_20,
        'atr14': atr14, 'atr5': atr5, 'atr20': atr20, 'vol50': vol50,
        'rsi2': rsi2, 'rsi5': rsi5, 'rsi14': rsi14,
        'rs': rs, 'rs_comp': rs_comp, 'rs_hi60': rs_hi60,
        'hi252': hi252, 'hi20': hi20, 'hi30': hi30, 'lo30': lo30, 'clv': clv,
        'ret3': ret3, 'ret5': ret5, 'ret10': ret10, 'ret30': ret30, 'ret63': ret63, 'ret126': ret126,
        'gap_pct': gap_pct, 'vol_mult': vol_mult, 'bbw': bbw, 'bb_pos': bb_pos, 'z20': z20,
        'hv10': hv10, 'hv30': hv30, 'r5': r5, 'r20': r20,
        'pp_10d': pp_10d, 'vdu_10d': vdu_10d, 'ud_vol30': ud_vol30, 'up_days30': up_days30,
        'obv': obv, 'obv_hi20': obv_hi20,
        'spy': s_spy, 'spy_sma20': s_spy_sma20, 'spy_ret5': s_spy_ret5, 'spy_ret30': s_spy_ret30, 'spy_vol': s_spy_vol,
    }


def detect_swing_archetypes_v3(sd: Dict[str, Any], i: int) -> Optional[List[str]]:
    """
    Production 6-Archetype Detector (Zero Look-Ahead).
    Used identically by live scanner and walk-forward validation harness.
    """
    if sd['bad_split'][i] > 0:
        return None
    hv10 = sd['hv10'][i] if 'hv10' in sd else 30.0
    if np.isfinite(hv10) and hv10 > 180.0:
        return None

    c = float(sd['c'][i])
    a = float(sd['atr14'][i])
    sma50 = float(sd['sma50'][i])
    sma200 = float(sd['sma200'][i])
    s200_20 = float(sd['sma200_20'][i])
    if not (np.isfinite(c) and c > 0 and np.isfinite(a) and a > 0 and np.isfinite(sma200) and np.isfinite(s200_20) and sma200 > 0 and sma50 > 0):
        return None

    atr_pct = (a / c) * 100.0
    if atr_pct < 2.2 or atr_pct > 7.5:
        return None

    # Rising 200-SMA secular uptrend + anti-chase guard
    if not (c > sma200 and sma200 >= s200_20 * 0.998):
        return None
    ext21 = (c - float(sd['ema21'][i])) / a
    rsi5 = float(sd['rsi5'][i])
    if rsi5 > 56.0 or ext21 > 1.3:
        return None

    hi252 = float(sd['hi252'][i])
    d52 = (hi252 - c) / hi252 if hi252 > 0 else 0.0
    pb20_atr = (float(sd['hi20'][i]) - c) / a
    bb_pos = float(sd['bb_pos'][i])
    rs_rank = float(sd['rs_rank'][i])
    spy_vol = float(sd['spy_vol'][i])
    spy_ret5 = float(sd['spy_ret5'][i])
    breadth50 = float(sd['breadth50'][i])

    hits: List[str] = []

    # 1. Volatility Shakeout Spring (vdu_squeeze)
    if (bb_pos <= 0.22 and rsi5 <= 36.0
            and (spy_vol >= 13.5 or breadth50 <= 50.0)
            and rs_rank >= 55.0 and d52 >= 0.06):
        hits.append('vdu_squeeze')

    # 2. PEAD Power-Gap Pullback (pead_drift)
    if i >= 18:
        gp = sd['gap_pct'][i - 18:i - 3]
        vm = sd['vol_mult'][i - 18:i - 3]
        gh = np.where((gp >= 0.045) & (vm >= 1.8))[0]
        if len(gh) > 0:
            g_idx = i - 18 + int(gh[-1])
            if (np.min(sd['c'][g_idx:i + 1]) >= sd['l'][g_idx] * 0.985
                    and rsi5 <= 50.0 and sd['ret3'][i] <= 0.005
                    and rs_rank >= 60.0 and d52 >= 0.04):
                hits.append('pead_drift')

    # 3. RS Leader Market-Dip Resilience (rs_leader)
    if (c > sma50 and sma50 >= sma200 * 0.98 and rs_rank >= 72.0
            and (spy_ret5 <= -0.010 or float(sd['spy'][i]) < float(sd['spy_sma20'][i]))
            and rsi5 <= 46.0 and ext21 <= 0.6 and d52 >= 0.05):
        hits.append('rs_leader')

    # 4. 10/21-EMA Oversold Pullback (ema_pullback)
    if (c > sma200 * 1.03 and sd['ret126'][i] >= 0.12 and sd['rsi2'][i] <= 12.0 and rsi5 <= 30.0
            and bb_pos <= 0.25 and sd['ret5'][i] <= -0.035 and (sd['ret5'][i] - spy_ret5) >= -0.10
            and (spy_vol >= 13.0 or spy_ret5 <= -0.008)
            and d52 >= 0.08 and rs_rank >= 65.0):
        hits.append('ema_pullback')

    # 5. High-Tight Bull Flag Pullback (bull_flag)
    if (c > sma50 and sd['ret63'][i] >= 0.20 and 2.0 <= pb20_atr <= 4.5
            and bb_pos <= 0.35 and rsi5 <= 40.0
            and (spy_vol >= 13.0 or spy_ret5 <= -0.008)
            and rs_rank >= 75.0 and d52 >= 0.09):
        hits.append('bull_flag')

    # 6. Deep-Base VCP Volatility Coil (vcp_coil)
    if (c > sma50 and sma50 > sma200 and 0.10 <= d52 <= 0.32
            and sd['atr5'][i] / max(1e-6, sd['atr20'][i]) <= 0.84
            and sd['r5'][i] / max(1e-6, sd['r20'][i]) <= 0.68
            and bb_pos <= 0.42 and rsi5 <= 44.0
            and rs_rank >= 60.0):
        hits.append('vcp_coil')

    return hits if hits else None


def compute_swing_score_v3(feat: Dict[str, Any]) -> Tuple[float, str, Dict[str, float]]:
    """
    Transparent 5-Pillar Walk-Forward Swing Score (0..99).
    Strict Monotonicity Verified: C (<56) < B (56-67.9) < A (68-77.9) < A+ (>=78).
    """
    p1 = (
        float(np.clip((50.0 - feat['rsi5']) / 28.0, 0.0, 1.0)) * 9.0
        + float(np.clip((0.45 - feat['bb_pos']) / 0.45, 0.0, 1.0)) * 9.0
        + float(np.clip((0.6 - feat['ext21']) / 2.2, 0.0, 1.0)) * 6.0
    )  # max 24

    p2 = (
        float(np.clip((feat['atr_pct'] - 2.0) / 3.4, 0.0, 1.0)) * 16.0
        + (6.0 if 2.8 <= feat['atr_pct'] <= 6.5 else 2.0)
    )  # max 22

    p3 = (
        float(np.clip((feat['d52'] - 5.0) / 18.0, 0.0, 1.0)) * 16.0
        + (6.0 if feat['d52'] >= 10.0 else 1.0)
    )  # max 22

    p4 = (
        float(np.clip((feat['spy_vol'] - 11.5) / 9.5, 0.0, 1.0)) * 12.0
        + float(np.clip((55.0 - feat['breadth50']) / 25.0, 0.0, 1.0)) * 4.5
        + float(np.clip((-feat['spy_ret5']) / 2.5, 0.0, 1.0)) * 3.5
    )  # max 20

    arch_w = {'vdu_squeeze': 5.0, 'pead_drift': 4.5, 'rs_leader': 4.0, 'ema_pullback': 4.0, 'vcp_coil': 3.5, 'bull_flag': 3.5}
    p5 = (
        arch_w.get(feat['primary'], 3.0)
        + min(4.0, max(0, int(feat['n_arch']) - 1) * 2.0)
        + float(np.clip((feat['rs_rank'] - 55.0) / 35.0, 0.0, 1.0)) * 3.0
    )  # max 12

    total = round(float(np.clip(p1 + p2 + p3 + p4 + p5, 0.0, 99.0)), 1)
    tier = 'A+' if total >= 78.0 else 'A' if total >= 68.0 else 'B' if total >= 56.0 else 'WATCH'
    breakdown = {
        'pullback_stretch': round(p1, 1),   # /24
        'mover_velocity': round(p2, 1),     # /22
        'base_room': round(p3, 1),          # /22
        'regime_timing': round(p4, 1),      # /20
        'archetype_rs': round(p5, 1),       # /12
    }
    return total, tier, breakdown


def simulate_swing_trade_v3(sd: Dict[str, Any], i: int) -> Optional[Tuple[float, float, float, int, str, int]]:
    """
    Leak-free 1-3W Walk-Forward Simulator (t -> t+1..t+15, 5bps slippage each way, gap-aware exits).
    Returns (pnl_r, pct_ret, alpha_ret, t1_hit, exit_reason, exit_idx).
    """
    c, o, h, l, a = sd['c'], sd['o'], sd['h'], sd['l'], float(sd['atr14'][i])
    n = len(c)
    if not (np.isfinite(a) and a > 0) or i + 16 >= n:
        return None
    fi = i + 1
    fp = float(o[fi]) * 1.0005
    if fp <= 0:
        return None

    risk = 2.40 * a
    sl = fp - risk
    t1 = fp + 1.75 * a
    t2 = fp + 3.60 * a
    t1h = False
    pnl_r = 0.0
    ex = fi + 15
    rsn = 'TIME_15D'

    for j in range(fi, ex + 1):
        if j > fi and o[j] <= sl:
            pnl_r += (0.5 if t1h else 1.0) * ((float(o[j]) * 0.9995 - fp) / risk)
            rsn = 'TRAIL_STOP' if t1h else 'HARD_STOP'
            ex = j
            break
        if l[j] <= sl:
            pnl_r += (0.5 if t1h else 1.0) * ((sl * 0.9995 - fp) / risk)
            rsn = 'TRAIL_STOP' if t1h else 'HARD_STOP'
            ex = j
            break
        if not t1h and (h[j] >= t1 or (j > fi and c[j] > fp + 0.5 * a and sd['rsi5'][j] >= 76.0)):
            px1 = t1 if h[j] >= t1 else float(c[j])
            t1h = True
            pnl_r += 0.5 * ((px1 - fp) / risk)
            sl = fp - 0.45 * a
        if t1h and h[j] >= t2:
            pnl_r += 0.5 * ((t2 - fp) / risk)
            rsn = 'T2_HIT'
            ex = j
            break
    else:
        pnl_r += (0.5 if t1h else 1.0) * ((float(c[ex]) * 0.9995 - fp) / risk)

    pct_ret = pnl_r * (risk / fp * 100.0)
    spy_fi = float(sd['spy'][fi])
    spy_ex = float(sd['spy'][ex])
    spy_ret = ((spy_ex - spy_fi) / spy_fi) * 100.0 if spy_fi > 0 else 0.0
    return pnl_r, pct_ret, pct_ret - spy_ret, int(t1h), rsn, ex


def compute_atr_trade_plan_v3(close: float, high: float, atr14: float) -> Dict[str, Any]:
    """Computes volatility-normalized 1-3W swing entry, catastrophe stop, EOD tripwire, and T1/T2 targets."""
    entry = round(float(close), 2)
    confirm_trigger = round(float(high) + 0.05 * atr14, 2)
    stop_loss = round(max(0.01, entry - 2.40 * atr14), 2)
    tripwire = round(max(stop_loss + 0.01, entry - 1.50 * atr14), 2)
    target_1 = round(entry + 1.75 * atr14, 2)
    target_2 = round(entry + 3.60 * atr14, 2)
    chase_ceiling = round(entry + 0.65 * atr14, 2)

    risk_dollars = max(0.01, entry - stop_loss)
    risk_pct = round((risk_dollars / entry) * 100.0, 2)
    t1_pct = round(((target_1 - entry) / entry) * 100.0, 1)
    t2_pct = round(((target_2 - entry) / entry) * 100.0, 1)
    rr = round((target_2 - entry) / risk_dollars, 2)

    return {
        'entry': entry,
        'confirm_trigger': confirm_trigger,
        'stop_loss': stop_loss,
        'tripwire_price': tripwire,
        'target_1': target_1,
        'target_1_pct': t1_pct,
        'target_2': target_2,
        'target_2_pct': t2_pct,
        'risk_pct': risk_pct,
        'reward_risk': rr,
        'chase_ceiling': chase_ceiling,
        'atr_stop_mult': 2.4,
        'atr_t1_mult': 1.75,
        'atr_t2_mult': 3.6,
    }


def _classify_status(close: float, entry: float, stop_loss: float, atr14: float, rsi5: float) -> Tuple[str, str, str]:
    """Classifies execution status cleanly around live price vs ATR zone."""
    if close < stop_loss:
        return 'STOPPED_OUT', 'Below Stop Loss', '#ef4444'
    dist_pct = ((close - entry) / max(0.01, entry)) * 100.0
    chase_limit_pct = ((0.65 * atr14) / max(0.01, entry)) * 100.0
    if dist_pct > max(3.5, chase_limit_pct * 1.4) or rsi5 > 65.0:
        return 'EXTENDED', f'Extended (+{dist_pct:.1f}%)', '#a855f7'
    if -1.8 <= dist_pct <= max(1.8, chase_limit_pct):
        return 'TRIGGERED', '🎯 In Buy Zone', '#10b981'
    if dist_pct < -1.8:
        return 'COILING', '⏳ Dipping Into Support', '#38bdf8'
    return 'ON_WATCH', '👀 On Watch', '#fbbf24'


def build_rich_setup(
    sym: str,
    hits: List[str],
    sd: Dict[str, Any],
    mcap_cache: Dict[str, Dict[str, Any]],
    lookups: Dict[str, Any],
    macro_regime: Dict[str, Any],
) -> Dict[str, Any]:
    i = len(sd['c']) - 1
    c = float(sd['c'][i])
    h = float(sd['h'][i])
    l = float(sd['l'][i])
    a = float(sd['atr14'][i])
    ema10 = float(sd['ema10'][i])
    ema21 = float(sd['ema21'][i])
    sma50 = float(sd['sma50'][i])
    sma200 = float(sd['sma200'][i])
    sma200_20 = float(sd['sma200_20'][i])
    rsi5 = float(sd['rsi5'][i])
    rsi14 = float(sd['rsi14'][i])
    bb_pos = float(sd['bb_pos'][i])
    d52 = round(((float(sd['hi252'][i]) - c) / max(0.01, float(sd['hi252'][i]))) * 100.0, 1)
    atr_pct = round((a / c) * 100.0, 2)
    ext21 = round((c - ema21) / max(0.01, a), 2)
    rs_rank = round(float(sd['rs_rank'][i]), 1)
    spy_vol = round(float(sd['spy_vol'][i]), 1)
    spy_ret5 = round(float(sd['spy_ret5'][i]) * 100.0, 2)
    breadth50 = round(float(sd['breadth50'][i]), 1)

    primary = hits[0]
    meta = ARCHETYPE_META.get(primary, ARCHETYPE_META['vdu_squeeze'])
    feat = {
        'primary': primary, 'n_arch': len(hits),
        'atr_pct': atr_pct, 'd52': d52, 'bb_pos': bb_pos,
        'rsi5': rsi5, 'ext21': ext21, 'rs_rank': rs_rank,
        'spy_vol': spy_vol, 'spy_ret5': spy_ret5, 'breadth50': breadth50,
    }
    score, tier, breakdown = compute_swing_score_v3(feat)
    plan = compute_atr_trade_plan_v3(c, h, a)
    status, status_lbl, status_col = _classify_status(c, plan['entry'], plan['stop_loss'], a, rsi5)

    rs_item = lookups['rs_map'].get(sym) or {}
    seas_item = lookups['seas_map'].get(sym) or {}
    opt_row = lookups['opt_map'].get(sym) or {}
    whale = lookups['unusual_map'].get(sym)
    earn_info = lookups['earn_map'].get(sym) or {}
    name, sector, industry, mcap_b = get_profile(sym, mcap_cache, lookups['rs_map'])

    etf_proxy = SECTOR_TO_ETF.get(sector.lower(), 'SPY')
    sec_quad = lookups['etf_quad_map'].get(etf_proxy) or ('Leading' if float(sd['ret30'][i]) > float(sd['spy_ret30'][i]) else 'Improving')

    engine_hits = list(lookups['engine_hits'].get(sym) or [])
    primary_tag = f"{meta['category_badge']} ({meta['setup_name']})"
    if primary_tag not in engine_hits:
        engine_hits.insert(0, primary_tag)

    # 30-day sparkline
    t0 = max(0, i - 29)
    closes_30 = [round(float(x), 2) for x in sd['c'][t0:i + 1]]
    ema10_30 = [round(float(x), 2) for x in sd['ema10'][t0:i + 1]]
    ema21_30 = [round(float(x), 2) for x in sd['ema21'][t0:i + 1]]
    rs_seg = sd['rs'][t0:i + 1]
    rs_norm_30 = []
    if len(rs_seg) >= 5 and np.isfinite(rs_seg[0]) and rs_seg[0] > 0 and closes_30:
        rs_norm_30 = [round(float(closes_30[0] * (r / rs_seg[0])), 2) if np.isfinite(r) else closes_30[0] for r in rs_seg]

    ret_5d = round(float(sd['ret5'][i]) * 100.0, 2) if np.isfinite(sd['ret5'][i]) else 0.0
    ret_10d = round(float(sd['ret10'][i]) * 100.0, 2) if np.isfinite(sd['ret10'][i]) else 0.0
    ret_30d = round(float(sd['ret30'][i]) * 100.0, 2) if np.isfinite(sd['ret30'][i]) else 0.0
    spy_ret_30d = round(float(sd['spy_ret30'][i]) * 100.0, 2) if np.isfinite(sd['spy_ret30'][i]) else 0.0
    alpha_30d = round(ret_30d - spy_ret_30d, 2)
    up_d30 = int(sd['up_days30'][i]) if np.isfinite(sd['up_days30'][i]) else 15
    ud_vol = round(float(sd['ud_vol30'][i]), 2) if np.isfinite(sd['ud_vol30'][i]) else 1.0
    high_30 = round(float(sd['hi30'][i]), 2)
    low_30 = round(float(sd['lo30'][i]), 2)
    range_pos = round(((c - low_30) / max(0.01, high_30 - low_30)) * 100.0, 1)
    pp_10d = int(sd['pp_10d'][i]) if np.isfinite(sd['pp_10d'][i]) else 0
    vdu_10d = int(sd['vdu_10d'][i]) if np.isfinite(sd['vdu_10d'][i]) else 0
    obv_strong = bool(sd['obv'][i] >= sd['obv_hi20'][i] * 0.98)

    hv10 = round(float(sd['hv10'][i]), 1) if np.isfinite(sd['hv10'][i]) else 25.0
    hv30 = round(float(sd['hv30'][i]), 1) if np.isfinite(sd['hv30'][i]) else 26.0
    hv_comp = round(hv10 / max(1.0, hv30), 2)
    atr5_20 = round(float(sd['atr5'][i] / max(1e-6, sd['atr20'][i])), 2)
    bbw_pctl = int(round(bb_pos * 100.0))

    # Honest Volatility & Options Intelligence (NEVER fabricate 66% call flow!)
    has_live_opt = bool(opt_row)
    if has_live_opt:
        atm_iv = round(float(opt_row.get('iv_30d') or opt_row.get('atm_iv') or hv30), 1)
        iv_rank = int(round(float(opt_row.get('iv_rank') or opt_row.get('ivr') or 40)))
        vrp_spread = round(atm_iv - hv30, 1)
        call_pct = int(round(float(opt_row.get('call_vol_pct') or 50)))
        opt_vol_ratio = round(float(opt_row.get('opt_vol_ratio') or 1.0), 2)
        max_pain = round(float(opt_row.get('max_pain') or c), 2)
        if call_pct >= 62 and opt_vol_ratio >= 1.1:
            flow_status, flow_badge, flow_color = 'CONFIRMED_BULLISH', f'🐳 {call_pct}% Call Flow', '#00E676'
        elif call_pct >= 55:
            flow_status, flow_badge, flow_color = 'CONSTRUCTIVE', f'📈 {call_pct}% Calls', '#00F0FF'
        else:
            flow_status, flow_badge, flow_color = 'NEUTRAL', f'⚖️ {call_pct}% Calls', '#94a3b8'
    else:
        atm_iv = None
        iv_rank = None
        vrp_spread = None
        call_pct = None
        opt_vol_ratio = None
        max_pain = None
        flow_status = 'REALIZED_VOL_ONLY'
        flow_badge = '📊 Realized Vol Model'
        flow_color = '#94a3b8'

    ref_vol = atm_iv if atm_iv is not None else hv30
    swing_15d_em_pct = round(ref_vol * math.sqrt(15.0 / 252.0), 1)
    swing_15d_em_pts = round(c * (swing_15d_em_pct / 100.0), 2)

    if bb_pos <= 0.25 and hv_comp <= 0.95:
        vol_state, vol_badge, vol_color = 'SHAKEOUT_STRETCH', '⚡ Lower-Band Shakeout', '#00E676'
    elif hv_comp <= 0.85:
        vol_state, vol_badge, vol_color = 'HV_CONTRACTING', '🧬 HV10/30 Coiled', '#00F0FF'
    elif vrp_spread is not None and vrp_spread < 0:
        vol_state, vol_badge, vol_color = 'NEGATIVE_VRP', '💎 Negative VRP (IV < HV)', '#38bdf8'
    else:
        vol_state, vol_badge, vol_color = 'BALANCED_VOL', '⚖️ Balanced Realized Vol', '#94a3b8'

    is_blue_dot = bool(rs_item.get('is_blue_dot') or (rs_norm_30 and rs_norm_30[-1] >= max(rs_norm_30) * 0.998))
    ms_pattern = rs_item.get('pattern_type') or rs_item.get('pattern_status') or meta['setup_name']
    ms_buy_pt = round(float(rs_item.get('buy_point') or plan['confirm_trigger']), 2)

    # 10Y Cyclical Seasonality (from seasonality_results.json or empirical parquet monthly closes)
    cur_m_idx = datetime.now().month - 1
    next_m_idx = (cur_m_idx + 1) % 12
    cur_m_name, next_m_name = MONTH_NAMES[cur_m_idx], MONTH_NAMES[next_m_idx]
    s_obj = seas_item.get('seasonality') or {}
    if s_obj.get('cur_month_win') is not None:
        cur_win = int(round(float(s_obj.get('cur_month_win', 55))))
        cur_avg = round(float(s_obj.get('cur_month_avg', 1.2)), 2)
        nxt_win = int(round(float(s_obj.get('next_month_win', 55))))
        nxt_avg = round(float(s_obj.get('next_month_avg', 1.2)), 2)
    else:
        df_m = pd.DataFrame({'Date': sd['dt'], 'Close': sd['c']})
        df_m['YM'] = df_m['Date'].dt.to_period('M')
        m_last = df_m.groupby('YM').agg(Close=('Close', 'last'), Month=('Date', lambda x: x.iloc[-1].month)).reset_index()
        m_last['Ret'] = m_last['Close'].pct_change() * 100.0
        cur_sub = m_last[m_last['Month'] == (cur_m_idx + 1)]['Ret'].dropna()
        nxt_sub = m_last[m_last['Month'] == (next_m_idx + 1)]['Ret'].dropna()
        cur_win = int(round((cur_sub > 0).mean() * 100.0)) if len(cur_sub) >= 2 else 50
        cur_avg = round(float(cur_sub.mean()), 2) if len(cur_sub) >= 2 else 0.0
        nxt_win = int(round((nxt_sub > 0).mean() * 100.0)) if len(nxt_sub) >= 2 else 50
        nxt_avg = round(float(nxt_sub.mean()), 2) if len(nxt_sub) >= 2 else 0.0

    if cur_win >= 65 and cur_avg > 1.0:
        seas_state, seas_badge, seas_color = 'STRONG_TAILWIND', f'🌊 {cur_m_name} Tailwind ({cur_win}% Win)', '#10b981'
    elif cur_win >= 55 or nxt_win >= 65:
        seas_state, seas_badge, seas_color = 'FAVORABLE', f'🌤️ {cur_m_name}/{next_m_name} Favorable ({cur_win}% Win)', '#38bdf8'
    else:
        seas_state, seas_badge, seas_color = 'NEUTRAL', f'⚖️ {cur_m_name} Neutral ({cur_win}% Win)', '#94a3b8'

    # Options Structure Suggestion (grounded in realized/implied vol)
    step = 1.0 if c < 50 else 2.5 if c < 150 else 5.0 if c < 400 else 10.0
    long_k = round(round(plan['entry'] / step) * step, 1)
    short_k = round(round(plan['target_1'] / step) * step, 1)
    if short_k <= long_k:
        short_k = round(long_k + step * 2, 1)
    opt_structure = f"30-45 DTE ${long_k:g}/${short_k:g} Bull Call Vertical"
    opt_rationale = (
        f"Defined-risk call spread anchored to ${plan['target_1']:.2f} T1 (~{swing_15d_em_pct}% 15D move); "
        f"{'IVR ' + str(iv_rank) + '% / VRP ' + f'{vrp_spread:+.1f}%' if has_live_opt else f'HV30 {hv30}% realized vol basis'}."
    )

    # Authentic 9-Section Legacy TA Veto, Grader & Arithmetic Checklist (failed check NEVER gets PASS/A/A+!)
    days_earn = earn_info.get('days_to_earnings')
    earn_clear = (days_earn is None) or (days_earn < 0) or (days_earn >= 12)
    earn_txt = f"Earnings in {days_earn}D ({earn_info.get('earnings_date')})" if days_earn is not None and 0 <= days_earn < 25 else "No imminent 12D earnings conflict"

    v1_ok = bool(c > sma200 and sma200 >= sma200_20 * 0.998)
    v2_ok = bool(2.2 <= atr_pct <= 7.5 and sd['bad_split'][i] == 0 and hv10 <= 180.0)
    v3_ok = bool(rsi5 <= 56.0 and ext21 <= 1.3 and earn_clear)

    def _grade(cond_ap, cond_a, cond_b):
        return 'A+' if cond_ap else 'A' if cond_a else 'B' if cond_b else 'C'

    g4_ok = bool(rsi5 <= 42.0 and bb_pos <= 0.35)
    g4_grd = _grade(rsi5 <= 30.0 and bb_pos <= 0.20, rsi5 <= 42.0 and bb_pos <= 0.35, rsi5 <= 52.0)

    g5_ok = bool(rs_rank >= 65.0)
    g5_grd = _grade(rs_rank >= 82.0, rs_rank >= 68.0, rs_rank >= 55.0)

    g6_ok = bool(d52 >= 8.0 and (bb_pos <= 0.35 or atr5_20 <= 0.95 or hv_comp <= 0.95))
    g6_grd = _grade(g6_ok and d52 >= 14.0 and bb_pos <= 0.25, g6_ok, d52 >= 4.0)

    g7_ok = bool(len(engine_hits) >= 2 or cur_win >= 60)
    g7_grd = _grade(len(engine_hits) >= 3 and cur_win >= 65, len(engine_hits) >= 2 or cur_win >= 60, cur_win >= 50)

    a8_ok = bool(plan['reward_risk'] >= 1.45 and plan['risk_pct'] > 0)
    a9_ok = True

    checklist = [
        {'id': 'veto_1_trend', 'section': 'VETO 1 · Rising 200-SMA Uptrend', 'passed': v1_ok, 'grade': 'PASS' if v1_ok else 'VETO',
         'detail': f"${c:.2f} vs 200S ${sma200:.2f} · {sector} ({sec_quad})"},
        {'id': 'veto_2_velocity', 'section': 'VETO 2 · Mover Velocity & Clean Tape', 'passed': v2_ok, 'grade': 'PASS' if v2_ok else 'VETO',
         'detail': f"ATR% {atr_pct:.2f}% (2.2-7.5% band) · HV10 {hv10:.1f}% · Clean splits"},
        {'id': 'veto_3_antichase', 'section': 'VETO 3 · Anti-Chase & Earnings', 'passed': v3_ok, 'grade': 'PASS' if v3_ok else ('WARN' if earn_clear else 'VETO'),
         'detail': f"RSI5 {rsi5:.1f} · Ext {ext21:+.2f} ATR vs 21E · {earn_txt}"},
        {'id': 'grader_4_stretch', 'section': 'GRADER 4 · Pullback Stretch', 'passed': g4_ok, 'grade': g4_grd,
         'detail': f"RSI5 {rsi5:.1f} · BB Pos {int(bb_pos*100)}% · 5D {ret_5d:+.1f}%"},
        {'id': 'grader_5_rs', 'section': 'GRADER 5 · Universe RS Rank', 'passed': g5_ok, 'grade': g5_grd,
         'detail': f"True RS Rank {rs_rank:.0f}/99 {'(🔵 Blue Dot)' if is_blue_dot else ''} · 30D α {alpha_30d:+.1f}%"},
        {'id': 'grader_6_base', 'section': 'GRADER 6 · Base Depth & Coiling', 'passed': g6_ok, 'grade': g6_grd,
         'detail': f"-{d52:.1f}% off 52W High · ATR5/20 {atr5_20}x · HV10/30 {hv_comp}x"},
        {'id': 'grader_7_confluence', 'section': 'GRADER 7 · Engine & Seasonal Cycle', 'passed': g7_ok, 'grade': g7_grd,
         'detail': f"{len(engine_hits)} Engine(s) · {cur_m_name} {cur_win}% Win ({cur_avg:+.1f}%)"},
        {'id': 'arith_8_risk', 'section': 'ARITHMETIC 8 · ATR Stop & T1/T2 Math', 'passed': a8_ok, 'grade': 'PASS' if a8_ok else 'WARN',
         'detail': f"2.4x ATR Stop (-{plan['risk_pct']:.1f}%) · T1 +{plan['target_1_pct']}% · T2 +{plan['target_2_pct']}%"},
        {'id': 'arith_9_regime', 'section': 'ARITHMETIC 9 · Regime Pilot Sizing', 'passed': a9_ok, 'grade': 'PASS',
         'detail': f"{macro_regime['regime']} {macro_regime['size_multiplier']:.2f}x R · Tripwire ${plan['tripwire_price']:.2f}"},
    ]
    passed_domains = sum(1 for ck in checklist if ck['passed'])

    catalyst_note = (
        f"{meta['setup_name']} inside rising 200-SMA uptrend (-{d52:.1f}% off 52W high, RSI5 {rsi5:.1f}, "
        f"BB {int(bb_pos*100)}%, True RS {rs_rank:.0f}/99). 15D implied/realized swing move ±{swing_15d_em_pct}%."
    )
    exec_strategy = (
        f"Enter {int(macro_regime['size_multiplier']*100)}% regime-scaled pilot near ${plan['entry']:.2f} "
        f"(or breakout confirm ${plan['confirm_trigger']:.2f}). Hard catastrophe stop ${plan['stop_loss']:.2f} (-2.4x ATR), "
        f"EOD tripwire ${plan['tripwire_price']:.2f}. Harvest 50% at T1 ${plan['target_1']:.2f} and move stop to entry -0.45x ATR."
    )

    pyramid_plan = [
        {'tier': 'Tranche 1 · Pilot Entry (40%)', 'pct': 40, 'trigger_price': plan['entry'],
         'condition': f"Initial 40% pilot in pullback zone (${plan['entry']:.2f}) with 2.4x ATR stop at ${plan['stop_loss']:.2f}"},
        {'tier': 'Tranche 2 · High Confirmation (40%)', 'pct': 40, 'trigger_price': plan['confirm_trigger'],
         'condition': f"Add 40% when price reclaims prior high (${plan['confirm_trigger']:.2f}) on expanding volume"},
        {'tier': 'Tranche 3 · Runner Add (20%)', 'pct': 20, 'trigger_price': plan['chase_ceiling'],
         'condition': f"Final 20% add below Chase Ceiling (${plan['chase_ceiling']:.2f}); harvest 50% at T1 ${plan['target_1']:.2f}"},
    ]

    return {
        'ticker': sym,
        'company_name': name,
        'sector': sector,
        'industry': industry,
        'market_cap_b': mcap_b,
        'sector_quadrant': sec_quad,
        'currency': 'USD',
        'setup_type': primary,
        'setup_name': meta['setup_name'],
        'category_badge': meta['category_badge'],
        'all_setup_types': list(dict.fromkeys(hits)),
        'secondary_patterns': [ARCHETYPE_META[x]['setup_name'] for x in hits[1:] if x in ARCHETYPE_META],
        'timeframe': meta['timeframe'],
        'score': score,
        'conviction_tier': tier,
        'score_breakdown': breakdown,
        'current_price': round(c, 2),
        'prev_close': round(float(sd['c'][i - 1]), 2) if i > 0 else round(c, 2),
        'change_pct': round(((c - float(sd['c'][i - 1])) / max(0.01, float(sd['c'][i - 1]))) * 100.0, 2) if i > 0 else 0.0,
        'is_live_quote': False,
        **plan,
        'proximity_pct': round(((plan['entry'] - c) / max(0.01, c)) * 100.0, 1),
        'support_level': round(plan['tripwire_price'], 2),
        'trail_rule': meta['trail_rule'],
        'status': status,
        'status_label': status_lbl,
        'status_color': status_col,
        'catalyst_note': catalyst_note,
        'execution_strategy': exec_strategy,
        'sparkline': {'close': closes_30, 'ema10': ema10_30, 'ema21': ema21_30, 'rs_norm': rs_norm_30},
        'movement_30d': {
            'return_5d_pct': ret_5d, 'return_10d_pct': ret_10d, 'return_30d_pct': ret_30d,
            'spy_return_30d_pct': spy_ret_30d, 'alpha_30d_pct': alpha_30d,
            'up_days_30d': up_d30, 'down_days_30d': max(0, 30 - up_d30),
            'ud_vol_ratio_30d': ud_vol, 'high_30d': high_30, 'low_30d': low_30,
            'range_pos_30d_pct': range_pos, 'pocket_pivots_10d': pp_10d, 'vdu_days_10d': vdu_10d,
            'obv_strong': obv_strong,
        },
        'volatility_intel': {
            'vol_state': vol_state, 'vol_badge': vol_badge, 'vol_color': vol_color,
            'hv_10d': hv10, 'hv_30d': hv30, 'hv_compression_ratio': hv_comp,
            'atm_iv_30d': atm_iv, 'iv_rank': iv_rank, 'vrp_spread': vrp_spread,
            'atr_14': round(a, 2), 'atr_pct': atr_pct, 'atr_5_20_ratio': atr5_20,
            'bbw_percentile': bbw_pctl, 'bb_pos_pct': int(round(bb_pos * 100.0)),
            'swing_15d_move_pct': swing_15d_em_pct, 'swing_15d_move_pts': swing_15d_em_pts,
        },
        'rs_intel': {
            'rs_rating': int(round(rs_rank)), 'is_blue_dot': is_blue_dot,
            'rs_badge': '🔵 Blue Dot RS High' if is_blue_dot else f'📈 RS Rank {int(round(rs_rank))}/99',
            'marketsurge_pattern': ms_pattern, 'marketsurge_buy_point': ms_buy_pt,
            'dist_52w_high_pct': d52,
            'ema_10': round(ema10, 2), 'ema_21': round(ema21, 2), 'sma_50': round(sma50, 2),
            'rsi_5': round(rsi5, 1), 'rsi_14': round(rsi14, 1),
            'clv_pct': int(round(float(sd['clv'][i]) * 100.0)) if np.isfinite(sd['clv'][i]) else 50,
        },
        'seasonality_intel': {
            'seasonal_state': seas_state, 'seasonal_badge': seas_badge, 'seasonal_color': seas_color,
            'cur_month_name': cur_m_name, 'cur_month_win': cur_win, 'cur_month_avg': cur_avg,
            'next_month_name': next_m_name, 'next_month_win': nxt_win, 'next_month_avg': nxt_avg,
        },
        'options_intel': {
            'has_live_options': has_live_opt, 'flow_status': flow_status, 'flow_badge': flow_badge, 'flow_color': flow_color,
            'call_vol_pct': call_pct, 'opt_vol_ratio': opt_vol_ratio, 'atm_iv_30d': atm_iv, 'iv_rank': iv_rank,
            'max_pain': max_pain, 'options_structure': opt_structure, 'options_rationale': opt_rationale,
            'whale_sweep': {
                'expiration': whale.get('expiration'), 'strike': whale.get('strike'),
                'type': whale.get('type', 'CALL'), 'volume': whale.get('volume'),
                'vol_oi_ratio': round(float(whale.get('vol_oi_ratio', 0)), 1),
            } if (has_live_opt and whale) else None,
        },
        'earnings_intel': earn_info if earn_info else None,
        'legacy_checklist': checklist,
        'aligned_domains_count': passed_domains,
        'total_domains_count': len(checklist),
        'pyramid_plan': pyramid_plan,
        'converged_engines': engine_hits,
        'confluence_count': len(engine_hits),
    }


def _build_all_setups_compat(setups: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Builds downstream-compatible all_setups entries (name + trade_plan) for Ask AI, Squeeze, Monitor, Playbook, Elliott."""
    out = []
    for s in setups:
        item = dict(s)
        item['name'] = s.get('company_name') or s.get('ticker')
        item['trade_plan'] = {
            'entry_price': s['entry'],
            'stop_loss': s['stop_loss'],
            'target_1': s['target_1'],
            'target_2': s['target_2'],
            'risk_pct': s['risk_pct'],
            'reward_risk': s['reward_risk'],
        }
        out.append(item)
    return out


def _sanitize_json(obj: Any) -> Any:
    if isinstance(obj, (bool, np.bool_)):
        return bool(obj)
    if isinstance(obj, (int, np.integer)):
        return int(obj)
    if isinstance(obj, (float, np.floating)):
        v = float(obj)
        return 0.0 if (math.isnan(v) or math.isinf(v)) else v
    if isinstance(obj, dict):
        return {k: _sanitize_json(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sanitize_json(v) for v in obj]
    return obj


def fetch_live_quotes(tickers: List[str], max_workers: int = 30) -> Dict[str, Tuple[float, float]]:
    import yfinance as yf
    from concurrent.futures import ThreadPoolExecutor
    quotes: Dict[str, Tuple[float, float]] = {}

    def _fetch(sym: str):
        try:
            tk = yf.Ticker(sym)
            p = tk.fast_info.last_price
            prev = tk.fast_info.regular_market_previous_close
            if p is not None and not pd.isna(p):
                fp = float(p)
                if math.isfinite(fp) and fp > 0:
                    fprev = float(prev) if (prev is not None and not pd.isna(prev) and math.isfinite(float(prev)) and float(prev) > 0) else fp
                    return sym, fp, fprev
        except Exception:
            pass
        return sym, None, None

    with ThreadPoolExecutor(max_workers=max_workers) as ex:
        for sym, p, prev in ex.map(_fetch, tickers):
            if p is not None:
                quotes[sym] = (p, prev)
    return quotes


def enrich_setups_with_live_quotes(setups: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    if not setups:
        return setups
    tickers = [s['ticker'] for s in setups]
    tsx_syms = [DUAL_LISTED_TSX[t] for t in tickers if t in DUAL_LISTED_TSX]
    all_syms = list(set(tickers + tsx_syms))
    live_quotes = fetch_live_quotes(all_syms)

    for s in setups:
        sym = s['ticker']
        s['currency'] = 'USD'
        if sym in DUAL_LISTED_TSX and DUAL_LISTED_TSX[sym] in live_quotes:
            cad_p, _ = live_quotes[DUAL_LISTED_TSX[sym]]
            if math.isfinite(cad_p) and cad_p > 0:
                s['dual_listed'] = {
                    'exchange': 'TSX', 'ticker': DUAL_LISTED_TSX[sym].replace('.TO', ''),
                    'symbol': DUAL_LISTED_TSX[sym], 'currency': 'CAD', 'price': round(cad_p, 2),
                }

        if sym in live_quotes:
            lp, prev_c = live_quotes[sym]
            if not math.isfinite(lp) or lp <= 0:
                lp = float(s.get('current_price', 1.0))
            if not math.isfinite(prev_c) or prev_c <= 0:
                prev_c = lp
            s['current_price'] = round(lp, 2)
            s['prev_close'] = round(prev_c, 2)
            s['change_pct'] = round(((lp - prev_c) / prev_c) * 100.0, 2) if prev_c > 0 else 0.0
            s['is_live_quote'] = True
            atr14 = float((s.get('volatility_intel') or {}).get('atr_14') or (lp * 0.03))
            rsi5 = float((s.get('rs_intel') or {}).get('rsi_5') or 40.0)
            st, lbl, col = _classify_status(lp, float(s['entry']), float(s['stop_loss']), atr14, rsi5)
            s['status'], s['status_label'], s['status_color'] = st, lbl, col
            s['proximity_pct'] = round(((float(s['entry']) - lp) / lp) * 100.0, 1)
        else:
            s['prev_close'] = float(s.get('current_price', 0.0))
            s['change_pct'] = 0.0
            s['is_live_quote'] = False
    return setups


def refresh_swing_quotes() -> Dict[str, Any]:
    if not os.path.exists(PUBLIC_OUTPUT_PATH):
        return scan_swing_setups()
    payload = load_json_safe(PUBLIC_OUTPUT_PATH)
    setups = payload.get('setups', []) if isinstance(payload, dict) else []
    if not setups or 'score_breakdown' not in setups[0] or payload.get('engine_version') != 'swing_v3_0_walkforward':
        return scan_swing_setups()

    setups = enrich_setups_with_live_quotes(setups)
    status_priority = {'TRIGGERED': 0, 'COILING': 1, 'ON_WATCH': 2, 'EXTENDED': 3, 'STOPPED_OUT': 4}
    setups.sort(key=lambda x: (status_priority.get(x['status'], 5), -x['score']))

    active_setups = [s for s in setups if s['status'] != 'STOPPED_OUT']
    payload['generated_at'] = datetime.now().strftime('%B %d, %Y - %I:%M:%S %p')
    payload['is_live_market'] = True
    payload['summary']['triggered_count'] = len([s for s in setups if s['status'] == 'TRIGGERED'])
    payload['summary']['coiling_count'] = len([s for s in setups if s['status'] == 'COILING'])
    payload['summary']['on_watch_count'] = len([s for s in setups if s['status'] == 'ON_WATCH'])
    payload['setups'] = setups
    payload['all_setups'] = _build_all_setups_compat(setups)
    payload['top_focus_setups'] = (active_setups or setups)[:5]
    payload['trade_of_the_week'] = active_setups[0] if active_setups else (setups[0] if setups else None)

    payload = _sanitize_json(payload)
    with open(PUBLIC_OUTPUT_PATH, 'w') as f:
        json.dump(payload, f, indent=2, allow_nan=False)
    return payload


def scan_swing_setups(fetch_live: bool = True) -> Dict[str, Any]:
    t0 = time.time()
    print('🚀 [SwingEngine 3.0] Scanning 1,000 Pure US Equities (Walk-Forward Quant Engine)...')

    sec_set, mcap_cache = load_equity_registry()
    lookups = build_cross_engine_lookups()
    rs_map = lookups['rs_map']

    con = duckdb.connect()
    top_df = con.query(f"""
        WITH latest AS (SELECT MAX(Date) AS max_dt FROM read_parquet('{LAKEHOUSE_PATH}'))
        SELECT
            Ticker,
            LAST(Close) AS last_close,
            AVG(Volume) AS avg_vol,
            AVG(Close * Volume) AS avg_dv,
            COUNT(*) AS bar_count
        FROM read_parquet('{LAKEHOUSE_PATH}')
        WHERE Date >= (SELECT max_dt - INTERVAL 140 DAYS FROM latest)
        GROUP BY Ticker
        HAVING last_close >= 10.0
           AND avg_vol >= 300000
           AND avg_dv >= 8000000
           AND bar_count >= 50
        ORDER BY avg_dv DESC
        LIMIT 1350
    """).df()

    tickers = [t for t in top_df['Ticker'].tolist() if is_clean_us_equity(t, sec_set, mcap_cache, rs_map)][:1000]
    t_list = "', '".join(['SPY'] + tickers)
    raw = con.query(f"""
        SELECT Date, Ticker, Open, High, Low, Close, Volume
        FROM read_parquet('{LAKEHOUSE_PATH}')
        WHERE Ticker IN ('{t_list}')
        ORDER BY Ticker, Date
    """).df()
    raw['Date'] = pd.to_datetime(raw['Date']).dt.normalize()
    raw = raw.drop_duplicates(subset=['Ticker', 'Date'], keep='last')

    spy_raw = raw[raw['Ticker'] == 'SPY'].sort_values('Date').set_index('Date')
    spy_df = pd.DataFrame({
        'Close': spy_raw['Close'].astype(float),
        'sma20': spy_raw['Close'].rolling(20).mean(),
        'ret5': spy_raw['Close'].pct_change(5),
        'ret30': spy_raw['Close'].pct_change(30),
        'vol20': spy_raw['Close'].pct_change().rolling(20).std() * np.sqrt(252) * 100.0,
    })

    stock_map: Dict[str, Dict[str, Any]] = {}
    latest_rs_rows = []
    breadth_hits = 0
    breadth_total = 0

    for sym, grp in raw.groupby('Ticker'):
        if sym == 'SPY' or len(grp) < 265:
            continue
        sd = compute_indicators_v3(grp, spy_df)
        li = len(sd['c']) - 1
        sma50_v = float(sd['sma50'][li])
        if np.isfinite(sma50_v) and sma50_v > 0:
            breadth_total += 1
            if float(sd['c'][li]) > sma50_v:
                breadth_hits += 1
        latest_rs_rows.append((sym, float(sd['rs_comp'][li]) if np.isfinite(sd['rs_comp'][li]) else 0.0))
        stock_map[sym] = sd

    live_breadth50 = round((breadth_hits / max(1, breadth_total)) * 100.0, 1)
    # Cross-sectional universe RS Rank (0..99)
    rs_series = pd.Series({sym: val for sym, val in latest_rs_rows}).rank(pct=True) * 100.0

    macro_regime = load_macro_regime(live_breadth50)

    setups: List[Dict[str, Any]] = []
    for sym, sd in stock_map.items():
        n = len(sd['c'])
        sd['rs_rank'] = np.full(n, float(rs_series.get(sym, 50.0)))
        sd['breadth50'] = np.full(n, live_breadth50)
        hits = detect_swing_archetypes_v3(sd, n - 1)
        if not hits:
            continue
        setups.append(build_rich_setup(sym, hits, sd, mcap_cache, lookups, macro_regime))

    if fetch_live and setups:
        setups = enrich_setups_with_live_quotes(setups)

    # Sort primarily by Tier & Conviction Score, then execution status (keep A+ and A cleanly at top!)
    status_priority = {'TRIGGERED': 0, 'COILING': 1, 'ON_WATCH': 2, 'EXTENDED': 3, 'STOPPED_OUT': 4}
    setups.sort(key=lambda x: (
        1 if x['status'] == 'STOPPED_OUT' else 0,
        -x['score'],
        status_priority.get(x['status'], 5),
    ))

    def _matches_cat(s: Dict[str, Any], cid: str) -> bool:
        return s.get('setup_type') == cid or cid in (s.get('all_setup_types') or [])

    categories = {
        'all': len(setups),
        'vdu_squeeze': len([s for s in setups if _matches_cat(s, 'vdu_squeeze')]),
        'pead_drift': len([s for s in setups if _matches_cat(s, 'pead_drift')]),
        'rs_leader': len([s for s in setups if _matches_cat(s, 'rs_leader')]),
        'ema_pullback': len([s for s in setups if _matches_cat(s, 'ema_pullback')]),
        'bull_flag': len([s for s in setups if _matches_cat(s, 'bull_flag')]),
        'vcp_coil': len([s for s in setups if _matches_cat(s, 'vcp_coil')]),
    }

    tier_counts = {
        'A+': len([s for s in setups if s.get('conviction_tier') == 'A+']),
        'A': len([s for s in setups if s.get('conviction_tier') == 'A']),
        'B': len([s for s in setups if s.get('conviction_tier') == 'B']),
        'WATCH': len([s for s in setups if s.get('conviction_tier') == 'WATCH']),
    }

    active_setups = [s for s in setups if s['status'] != 'STOPPED_OUT']
    avg_rr = round(float(np.mean([s['reward_risk'] for s in setups])), 2) if setups else 1.5
    avg_risk = round(float(np.mean([s['risk_pct'] for s in setups])), 1) if setups else 8.0
    avg_score = round(float(np.mean([s['score'] for s in setups])), 1) if setups else 0.0

    proof = load_json_safe(PROOF_PATH)
    backtest_validation = proof if isinstance(proof, dict) and proof.get('tiers') else None

    payload = _sanitize_json({
        'engine_version': 'swing_v3_0_walkforward',
        'generated_at': datetime.now().strftime('%B %d, %Y - %I:%M %p'),
        'scan_date': str(spy_raw.index.max().date()) if len(spy_raw) else datetime.now().strftime('%Y-%m-%d'),
        'universe_scanned': len(stock_map),
        'time_horizon': '1-3 Weeks (5-15 Trading Days)',
        'engines_integrated': 11,
        'macro_regime': macro_regime,
        'backtest_validation': backtest_validation,
        'trade_of_the_week': active_setups[0] if active_setups else (setups[0] if setups else None),
        'top_focus_setups': (active_setups or setups)[:5],
        'summary': {
            'total_setups': len(setups),
            'triggered_count': len([s for s in setups if s['status'] == 'TRIGGERED']),
            'coiling_count': len([s for s in setups if s['status'] == 'COILING']),
            'on_watch_count': len([s for s in setups if s['status'] == 'ON_WATCH']),
            'a_plus_count': tier_counts['A+'],
            'actionable_count': tier_counts['A+'] + tier_counts['A'],
            'vol_squeeze_count': len([s for s in setups if s.get('volatility_intel', {}).get('vol_state') in ('SHAKEOUT_STRETCH', 'HV_CONTRACTING', 'NEGATIVE_VRP')]),
            'blue_dot_count': len([s for s in setups if s.get('rs_intel', {}).get('is_blue_dot')]),
            'options_confirmed_count': len([s for s in setups if s.get('options_intel', {}).get('flow_status') in ('CONFIRMED_BULLISH', 'CONSTRUCTIVE')]),
            'seasonal_tailwind_count': len([s for s in setups if s.get('seasonality_intel', {}).get('seasonal_state') in ('STRONG_TAILWIND', 'FAVORABLE')]),
            'avg_score': avg_score,
            'avg_reward_risk': f'{avg_rr}:1',
            'avg_risk_pct': f'{avg_risk}%',
            'categories': categories,
            'tier_counts': tier_counts,
        },
        'setups': setups,
        'all_setups': _build_all_setups_compat(setups),
    })

    os.makedirs(os.path.dirname(PUBLIC_OUTPUT_PATH), exist_ok=True)
    with open(PUBLIC_OUTPUT_PATH, 'w') as f:
        json.dump(payload, f, indent=2, allow_nan=False)

    print(
        f"✅ [SwingEngine 3.0] Scanned {len(stock_map)} pure US equities in {time.time() - t0:.2f}s -> "
        f"{len(setups)} setups (A+: {tier_counts['A+']}, A: {tier_counts['A']}, B: {tier_counts['B']}, WATCH: {tier_counts['WATCH']})."
    )
    return payload


if __name__ == '__main__':
    scan_swing_setups()
