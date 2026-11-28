"""
Autonomous Multi-Scanner Agent Council & Alert Engine.

Continuously ingests discoveries across 17+ scanner/engine JSON feeds into a
persistent SQLite lifecycle ledger (backend/data/agent_council_ledger.db),
evaluates 6 specialized Council Agents per stock via fast batch DuckDB OHLCV
and SQLite Options Intelligence queries, maintains a self-correcting agent and
scanner scorecard from real historical returns, and dispatches high-signal
alerts via SSE (/api/stream), public/alerts.json, and Telegram.
"""

import json
import math
import os
import re
import sqlite3
import threading
import time
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, List, Optional, Tuple

import duckdb
import numpy as np
import pandas as pd
try:
    import pytz
    import holidays as _holidays
    _NYSE_HOLIDAYS = _holidays.NYSE()
except Exception:
    pytz = None
    _NYSE_HOLIDAYS = set()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(BASE_DIR, '..'))
PUBLIC_DIR = os.path.join(PROJECT_ROOT, 'public')
DATA_DIR = os.path.join(BASE_DIR, 'data')

DB_PATH = os.path.join(DATA_DIR, 'agent_council_ledger.db')
LAKEHOUSE_PATH = os.path.join(DATA_DIR, 'daily_ohlcv.parquet')
INTRADAY_PARQUET_PATH = os.path.join(DATA_DIR, 'intraday_live.parquet')
OPTIONS_DB_PATH = os.path.join(DATA_DIR, 'options_intelligence.db')

TICKER_RE = re.compile(r'^[A-Z]{1,5}$')
_SWEEP_LOCK = threading.Lock()
_DB_LOCK = threading.Lock()

DEFAULT_SETTINGS = {
    'auto_alerts_enabled': True,
    'telegram_enabled': True,
    'live_market_only_telegram': True,
    'min_alert_confluence': 2,
    'min_alert_score': 70,
    'alert_on_triggered': True,
    'alert_on_high_confluence': True,
    'alert_on_stop_hit': True,
    'alert_on_target_hit': True,
    'alert_on_risk_veto': True,
    'alert_on_thesis_break': True,
    'keep_until_thesis_breaks': True,
    'min_tracking_days': 28,
    'cooldown_minutes': 120,
}


def _is_live_market_et() -> Tuple[bool, Any]:
    """Returns (is_live_regular_session_et, current_et_date)."""
    if pytz is not None:
        now_et = datetime.now(pytz.timezone('America/New_York'))
    else:
        now_et = datetime.now()
    if now_et.weekday() >= 5 or now_et.date() in _NYSE_HOLIDAYS:
        return False, now_et.date()
    mins = now_et.hour * 60 + now_et.minute
    return (9 * 60 + 30 <= mins <= 16 * 60), now_et.date()

ENGINE_WEIGHTS = {
    'Weekly Playbook': 1.25,
    '1-3W Swing': 1.25,
    'AI Playbook': 1.15,
    'Clean Uptrend': 1.15,
    'Squeeze Radar': 1.15,
    'Pre-Breakout': 1.05,
    'Wick Absorption': 1.05,
    'Wyckoff VSA': 1.00,
    'Gann Sq9': 1.00,
    'Elliott Wave': 0.95,
    'Emerging Leaders': 1.00,
    'Best Acting': 0.95,
    'Expert Screener': 0.95,
    'RS Line Scanner': 1.10,
    'Options Screener': 1.20,
    'Stage + CANSLIM': 1.20,
    'Screener Monitor': 1.15,
    'Seasonality': 0.90,
    'Intraday Radar': 0.95,
    '1st MA Pullback': 1.00,
    'DeepVue VCP': 1.05,
    'RealSimple': 0.95,
}

SECTOR_TO_ETF = {
    'technology': 'XLK',
    'semiconductors': 'SMH',
    'financial': 'XLF',
    'financials': 'XLF',
    'healthcare': 'XLV',
    'health care': 'XLV',
    'energy': 'XLE',
    'industrials': 'XLI',
    'consumer cyclical': 'XLY',
    'consumer discretionary': 'XLY',
    'consumer defensive': 'XLP',
    'consumer staples': 'XLP',
    'utilities': 'XLU',
    'real estate': 'XLRE',
    'basic materials': 'XLB',
    'materials': 'XLB',
    'communication services': 'XLC',
    'communication': 'XLC',
}


def _sf(val: Any, default: float = 0.0) -> float:
    try:
        if val is None or isinstance(val, bool):
            return default
        f = float(val)
        if math.isnan(f) or math.isinf(f):
            return default
        return f
    except Exception:
        return default


def _sanitize_json(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: _sanitize_json(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sanitize_json(x) for x in obj]
    if isinstance(obj, (float, np.floating)):
        return _sf(obj, 0.0)
    if isinstance(obj, (int, np.integer)):
        return int(obj)
    if isinstance(obj, (bool, np.bool_)):
        return bool(obj)
    return obj


def _load_json(path: str) -> Any:
    if not os.path.exists(path):
        return None
    try:
        with open(path, 'r') as f:
            txt = f.read().replace(': NaN', ': null').replace(':NaN', ':null')
            return json.loads(txt)
    except Exception:
        return None


def _get_conn() -> sqlite3.Connection:
    os.makedirs(DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA journal_mode=WAL;')
    conn.execute('PRAGMA synchronous=NORMAL;')
    return conn


def _init_db() -> None:
    with _DB_LOCK:
        conn = _get_conn()
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS tracked_stocks (
                    ticker TEXT PRIMARY KEY,
                    company_name TEXT,
                    sector TEXT,
                    first_seen_at TEXT,
                    last_seen_at TEXT,
                    days_tracked INTEGER DEFAULT 1,
                    source_engines_json TEXT,
                    engine_count INTEGER DEFAULT 1,
                    confluence_score REAL DEFAULT 0.0,
                    lifecycle_state TEXT DEFAULT 'STALKING',
                    prev_lifecycle_state TEXT DEFAULT '',
                    state_changed_at TEXT,
                    spot_price REAL DEFAULT 0.0,
                    change_1d_pct REAL DEFAULT 0.0,
                    first_seen_price REAL DEFAULT 0.0,
                    return_since_discovery_pct REAL DEFAULT 0.0,
                    entry_pivot REAL DEFAULT 0.0,
                    stop_loss REAL DEFAULT 0.0,
                    target_1 REAL DEFAULT 0.0,
                    target_2 REAL DEFAULT 0.0,
                    dist_to_pivot_pct REAL DEFAULT 0.0,
                    dist_to_stop_pct REAL DEFAULT 0.0,
                    rvol REAL DEFAULT 1.0,
                    rsi14 REAL DEFAULT 50.0,
                    sma20 REAL DEFAULT 0.0,
                    sma50 REAL DEFAULT 0.0,
                    sma200 REAL DEFAULT 0.0,
                    ext_from_50sma_pct REAL DEFAULT 0.0,
                    council_score REAL DEFAULT 50.0,
                    council_verdict TEXT DEFAULT 'STALK',
                    agent_votes_json TEXT,
                    pinned INTEGER DEFAULT 0,
                    muted INTEGER DEFAULT 0,
                    user_archived INTEGER DEFAULT 0,
                    notes TEXT DEFAULT '',
                    last_alerted_at TEXT DEFAULT '',
                    last_alert_state TEXT DEFAULT '',
                    thesis_status TEXT DEFAULT 'INTACT',
                    thesis_reason TEXT DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS council_alerts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    alert_uid TEXT UNIQUE,
                    created_at TEXT,
                    ticker TEXT,
                    alert_type TEXT,
                    severity TEXT,
                    title TEXT,
                    message TEXT,
                    state_from TEXT,
                    state_to TEXT,
                    council_score REAL,
                    engine_count INTEGER,
                    sent_sse INTEGER DEFAULT 0,
                    sent_telegram INTEGER DEFAULT 0,
                    acknowledged INTEGER DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS state_transitions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ticker TEXT,
                    created_at TEXT,
                    from_state TEXT,
                    to_state TEXT,
                    price REAL,
                    council_score REAL,
                    reason TEXT
                );

                CREATE TABLE IF NOT EXISTS council_settings (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    settings_json TEXT
                );

                CREATE TABLE IF NOT EXISTS council_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT
                );
                """
            )
            # Safe idempotent migration for existing databases
            existing_cols = {r['name'] for r in conn.execute('PRAGMA table_info(tracked_stocks)').fetchall()}
            if 'thesis_status' not in existing_cols:
                conn.execute("ALTER TABLE tracked_stocks ADD COLUMN thesis_status TEXT DEFAULT 'INTACT'")
            if 'thesis_reason' not in existing_cols:
                conn.execute("ALTER TABLE tracked_stocks ADD COLUMN thesis_reason TEXT DEFAULT ''")

            cur = conn.execute('SELECT settings_json FROM council_settings WHERE id = 1').fetchone()
            if not cur:
                conn.execute(
                    'INSERT INTO council_settings (id, settings_json) VALUES (1, ?)',
                    (json.dumps(DEFAULT_SETTINGS),),
                )
            conn.commit()
        finally:
            conn.close()


_init_db()


def _valid_ticker(raw: Any) -> Optional[str]:
    if not raw or not isinstance(raw, str):
        return None
    t = raw.strip().upper().replace('$', '')
    if not TICKER_RE.match(t):
        return None
    if t in {'SPY', 'QQQ', 'IWM', 'DIA', 'VIX', 'NONE', 'NULL', 'TRUE', 'FALSE'}:
        return None
    return t


def _add_candidate(
    bag: Dict[str, Dict[str, Any]],
    item: Any,
    engine_name: str,
    score_hint: float = 70.0,
    reason_hint: str = '',
) -> None:
    if not isinstance(item, dict):
        return
    t = _valid_ticker(item.get('ticker') or item.get('symbol'))
    if not t:
        return

    entry = bag.setdefault(
        t,
        {
            'ticker': t,
            'company_name': '',
            'sector': '',
            'engines': [],
            'scanner_scores': [],
            'hints': [],
            'pivot': None,
            'stop': None,
            'target_1': None,
            'target_2': None,
            'price_hint': None,
        },
    )

    if engine_name not in entry['engines']:
        entry['engines'].append(engine_name)
    entry['scanner_scores'].append((_sf(score_hint, 70.0), engine_name))

    if reason_hint and reason_hint not in entry['hints']:
        entry['hints'].append(reason_hint)

    cname = item.get('company_name') or item.get('name') or ''
    if cname and not entry['company_name']:
        entry['company_name'] = str(cname)[:60]

    sec = item.get('sector') or ''
    if sec and not entry['sector']:
        entry['sector'] = str(sec)[:40]

    p_hint = _sf(
        item.get('current_price') or item.get('close') or item.get('price') or item.get('spot'),
        0.0,
    )
    if p_hint > 0 and not entry['price_hint']:
        entry['price_hint'] = p_hint

    # Preserve authoritative entry / stop / target levels from structured playbooks
    tp = item.get('trade_plan') if isinstance(item.get('trade_plan'), dict) else {}
    pivot = _sf(
        item.get('entry_pivot') or item.get('pivot') or item.get('buy_point') or item.get('entry_zone_max') or tp.get('entry'),
        0.0,
    )
    stop = _sf(item.get('stop_loss') or item.get('stop') or tp.get('stop'), 0.0)
    t1 = _sf(item.get('target_1') or tp.get('target_1') or tp.get('t1'), 0.0)
    t2 = _sf(item.get('target_2') or tp.get('target_2') or tp.get('t2'), 0.0)
    if pivot > 0 and not entry['pivot']:
        entry['pivot'] = pivot
    if stop > 0 and not entry['stop']:
        entry['stop'] = stop
    if t1 > 0 and not entry['target_1']:
        entry['target_1'] = t1
    if t2 > 0 and not entry['target_2']:
        entry['target_2'] = t2


def ingest_all_scanners() -> Tuple[Dict[str, Dict[str, Any]], List[Dict[str, Any]]]:
    """Reads all 17+ scanner/engine feeds and builds deduplicated multi-engine candidates."""
    bag: Dict[str, Dict[str, Any]] = {}
    scanner_stats: List[Dict[str, Any]] = []

    def track_stat(name: str, count: int, file_path: str):
        updated = ''
        if os.path.exists(file_path):
            updated = datetime.fromtimestamp(os.path.getmtime(file_path)).strftime('%m-%d %H:%M')
        scanner_stats.append({'engine': name, 'signals': count, 'updated_at': updated})

    # 1. Weekly Playbook
    wp_path = os.path.join(PUBLIC_DIR, 'weekly_playbook.json')
    wp = _load_json(wp_path) or {}
    wp_items = list(wp.get('top_3_picks') or []) + list(wp.get('focus_list') or [])
    for it in wp_items:
        _add_candidate(bag, it, 'Weekly Playbook', _sf(it.get('composite_score') or it.get('score'), 88), 'Weekly Playbook Focus')
    track_stat('Weekly Playbook', len(wp_items), wp_path)

    # 2. 1-3W Swing Trading System
    sw_path = os.path.join(PUBLIC_DIR, 'swing_trading_setups.json')
    sw = _load_json(sw_path) or {}
    sw_items = list(sw.get('top_focus_setups') or []) + list(sw.get('setups') or [])
    for it in sw_items:
        _add_candidate(bag, it, '1-3W Swing', _sf(it.get('conviction_score') or it.get('score'), 85), it.get('setup_type') or '1-3W Swing Setup')
    track_stat('1-3W Swing', len(sw_items), sw_path)

    # 3. AI Playbook
    ap_path = os.path.join(PUBLIC_DIR, 'ai_playbook.json')
    ap = _load_json(ap_path) or {}
    ap_items = list(ap.get('focus_list') or []) + list(ap.get('all_setups') or [])
    for it in ap_items:
        _add_candidate(bag, it, 'AI Playbook', _sf(it.get('playbook_score') or it.get('score'), 82), it.get('playbook_name') or 'AI Playbook')
    track_stat('AI Playbook', len(ap_items), ap_path)

    # 4. Clean Uptrend
    cu_path = os.path.join(PUBLIC_DIR, 'clean_uptrend_results.json')
    cu = _load_json(cu_path) or {}
    cu_items = cu.get('stocks') or []
    for it in cu_items:
        _add_candidate(bag, it, 'Clean Uptrend', _sf(it.get('score') or it.get('clean_score'), 82), 'Smooth MA Uptrend')
    track_stat('Clean Uptrend', len(cu_items), cu_path)

    # 5. Squeeze Radar
    sq_path = os.path.join(PUBLIC_DIR, 'squeeze_results.json')
    sq = _load_json(sq_path) or {}
    sq_items = (
        list(sq.get('gamma_squeeze_setup') or [])
        + list(sq.get('ttm_keltner_squeeze') or [])
        + list((sq.get('all_squeezes') or [])[:35])
    )
    sq_bull = [
        it for it in sq_items
        if isinstance(it, dict) and str(it.get('direction', 'BULLISH')).upper() != 'BEARISH'
    ]
    for it in sq_bull:
        _add_candidate(bag, it, 'Squeeze Radar', _sf(it.get('squeeze_score') or it.get('score'), 80), it.get('squeeze_type') or 'Compression Squeeze')
    track_stat('Squeeze Radar', len(sq_bull), sq_path)

    # 6. Expert Screeners (multi-category)
    sc_path = os.path.join(PUBLIC_DIR, 'screener_results.json')
    sc = _load_json(sc_path) or {}
    sc_count = 0
    if isinstance(sc, dict):
        for cat, arr in sc.items():
            if not isinstance(arr, list) or 'bearish' in str(cat).lower():
                continue
            for it in arr[:20]:
                if isinstance(it, dict):
                    _add_candidate(bag, it, 'Expert Screener', _sf(it.get('score'), 76), str(cat).replace('_', ' ').title())
                    sc_count += 1
    track_stat('Expert Screener', sc_count, sc_path)

    # 7. Pre-Breakout Ignition
    ign_path = os.path.join(PUBLIC_DIR, 'pre_breakout_ignition_results.json')
    ign = _load_json(ign_path) or {}
    ign_items = sorted(
        [it for it in (ign.get('results') or []) if _sf(it.get('ignition_score'), 0) >= 72],
        key=lambda x: _sf(x.get('ignition_score'), 0),
        reverse=True,
    )[:35]
    for it in ign_items:
        _add_candidate(bag, it, 'Pre-Breakout', _sf(it.get('ignition_score'), 76), it.get('status') or 'Pre-Breakout Ignition')
    track_stat('Pre-Breakout', len(ign_items), ign_path)

    # 8. Emerging Leaders
    em_path = os.path.join(PUBLIC_DIR, 'emerging_leaders.json')
    em = _load_json(em_path) or {}
    em_items = (em.get('candidates') or [])[:35]
    for it in em_items:
        _add_candidate(bag, it, 'Emerging Leaders', _sf(it.get('score'), 75), it.get('tier_label') or 'Emerging Leader')
    track_stat('Emerging Leaders', len(em_items), em_path)

    # 9. Best Acting Stocks
    ba_path = os.path.join(PUBLIC_DIR, 'best_acting_stocks.json')
    ba = _load_json(ba_path) or {}
    ba_items = (ba.get('stocks') or [])[:35]
    for it in ba_items:
        _add_candidate(bag, it, 'Best Acting', _sf(it.get('score'), 76), 'ADX Momentum Leader')
    track_stat('Best Acting', len(ba_items), ba_path)

    # 10. Wick Absorption
    wa_path = os.path.join(PUBLIC_DIR, 'wick_absorption_results.json')
    wa = _load_json(wa_path) or {}
    wa_items = wa.get('results') or []
    for it in wa_items:
        _add_candidate(bag, it, 'Wick Absorption', _sf(it.get('score'), 78), it.get('tier_badge') or 'Institutional Wick Support')
    track_stat('Wick Absorption', len(wa_items), wa_path)

    # 11. Elliott Wave
    ew_path = os.path.join(PUBLIC_DIR, 'elliott_wave_results.json')
    ew = _load_json(ew_path) or {}
    ew_items = sorted(
        [
            it for it in (ew.get('stocks') or [])
            if isinstance(it, dict) and 'bear' not in str(it.get('pattern', '')).lower()
        ],
        key=lambda x: _sf(x.get('conviction') or x.get('score') or (x.get('fusion') or {}).get('score'), 74),
        reverse=True,
    )[:80]
    for it in ew_items:
        _add_candidate(bag, it, 'Elliott Wave', _sf(it.get('conviction') or it.get('score'), 74), str(it.get('pattern') or 'Wave Impulse'))
    track_stat('Elliott Wave', len(ew_items), ew_path)

    # 12. Wyckoff VSA Screener
    wy_path = os.path.join(DATA_DIR, 'wyckoff_screener.json')
    wy = _load_json(wy_path) or {}
    wy_items = sorted(
        [
            it for it in (wy.get('stocks') or [])
            if isinstance(it, dict) and str(it.get('direction', 'BULLISH')).upper() != 'BEARISH'
        ],
        key=lambda x: _sf(x.get('score') or x.get('conviction'), 74),
        reverse=True,
    )[:60]
    for it in wy_items:
        _add_candidate(bag, it, 'Wyckoff VSA', _sf(it.get('score') or it.get('conviction'), 74), it.get('phase') or 'Wyckoff Accumulation')
    track_stat('Wyckoff VSA', len(wy_items), wy_path)

    # 13. Gann Sq9 Screener (100% of bullish setups)
    gn_path = os.path.join(DATA_DIR, 'gann_screener.json')
    gn = _load_json(gn_path) or {}
    gn_items = [
        it for it in (gn.get('stocks') or [])
        if isinstance(it, dict) and str(it.get('direction', 'BULLISH')).upper() != 'BEARISH'
    ]
    for it in gn_items:
        _add_candidate(bag, it, 'Gann Sq9', _sf(it.get('conviction') or 76, 76), it.get('setup_name') or 'Gann Geometry')
    track_stat('Gann Sq9', len(gn_items), gn_path)

    # 14. RS Line Scanner (ranked by Blue Dot, 12M RS High & RS Alpha)
    rs_path = os.path.join(PUBLIC_DIR, 'rs_scanner_results.json')
    rs = _load_json(rs_path) or {}
    rs_all = [it for it in (rs.get('results') or []) if isinstance(it, dict)]
    rs_items = sorted(
        rs_all,
        key=lambda x: (
            1 if x.get('is_blue_dot_today') else 0,
            1 if x.get('is_blue_dot') else 0,
            1 if str(x.get('rs_badge') or '') == '12M RS High' else 0,
            _sf(x.get('rs_alpha_score'), 0.0),
            _sf(x.get('rs_rating'), 0.0),
        ),
        reverse=True,
    )[:60]
    for it in rs_items:
        _add_candidate(
            bag,
            it,
            'RS Line Scanner',
            max(76.0, _sf(it.get('rs_alpha_score'), 78.0)),
            it.get('rs_badge') or it.get('stage_tag') or 'Relative Strength Breakout',
        )
    track_stat('RS Line Scanner', len(rs_items), rs_path)

    # 15. Seasonality
    se_path = os.path.join(PUBLIC_DIR, 'seasonality_results.json')
    se = _load_json(se_path) or {}
    se_items = list(se.get('seasonal_breakout_leaders') or []) + list((se.get('top_picks') or [])[:25])
    for it in se_items:
        _add_candidate(bag, it, 'Seasonality', _sf(it.get('score'), 74), it.get('setup_label') or 'Seasonal Window')
    track_stat('Seasonality', len(se_items), se_path)

    # 16. Intraday Radar
    ir_path = os.path.join(PUBLIC_DIR, 'intraday_results.json')
    ir = _load_json(ir_path) or {}
    ir_items = (ir.get('results') or [])[:30]
    for it in ir_items:
        _add_candidate(bag, it, 'Intraday Radar', _sf(it.get('score') or 76, 76), 'Intraday Institutional Tape')
    track_stat('Intraday Radar', len(ir_items), ir_path)

    # 17. Auxiliary: DeepVue / First MA Pullback / RealSimple
    aux_specs = [
        ('DeepVue VCP', os.path.join(PUBLIC_DIR, 'deepvue_results.json'), lambda d: list(d.get('leaders') or []) + list(d.get('active_vcp') or [])),
        ('1st MA Pullback', os.path.join(PUBLIC_DIR, 'first_ma_pullback_results.json'), lambda d: list(d.get('results') or [])),
        ('RealSimple', os.path.join(PUBLIC_DIR, 'realsimple_results.json'), lambda d: list(d.get('stocks') or [])),
    ]
    for eng_name, fpath, getter in aux_specs:
        raw_d = _load_json(fpath) or {}
        arr = getter(raw_d) if isinstance(raw_d, dict) else []
        for it in arr:
            _add_candidate(bag, it, eng_name, _sf(it.get('score') or 76, 76), eng_name)
        if arr:
            track_stat(eng_name, len(arr), fpath)

    # 18. Options Screener (Institutional Bullish Flow & Tailwinds)
    opt_cache_path = os.path.join(DATA_DIR, 'options_screener_summary_cache.json')
    opt_cache = _load_json(opt_cache_path) or {}
    bull_tags = {'OPTIONS_TAILWIND', 'CALL_ACCUMULATION', 'BOTTOM_FISHER', 'BULLISH_BIAS'}
    opt_recs = []
    for it in (opt_cache.get('records') or []):
        if not isinstance(it, dict):
            continue
        sig_set = set(str(x).upper() for x in (it.get('active_signals') or []))
        if str(it.get('signal') or '').upper() in bull_tags or str(it.get('flow_signal') or '').upper() in bull_tags or (sig_set & bull_tags):
            if _sf(it.get('flow_impact_score'), 0.0) >= 65.0:
                opt_recs.append(it)
    opt_recs = sorted(opt_recs, key=lambda x: _sf(x.get('flow_impact_score'), 0.0), reverse=True)[:60]
    for it in opt_recs:
        _add_candidate(
            bag,
            it,
            'Options Screener',
            min(92.0, max(76.0, _sf(it.get('flow_impact_score'), 76.0))),
            it.get('signal_badge') or it.get('flow_signal_badge') or 'Institutional Options Flow',
        )
    if opt_recs:
        track_stat('Options Screener', len(opt_recs), opt_cache_path)

    # 19. Stage + CANSLIM Engine Cache
    stg_path = os.path.join(BASE_DIR, 'cache', 'stage_canslim_cache.json')
    stg_data = _load_json(stg_path) or {}
    stg_stocks = [it for it in (stg_data.get('stocks') or []) if isinstance(it, dict)]
    for it in stg_stocks[:60]:
        vcp = it.get('vcp_info') if isinstance(it.get('vcp_info'), dict) else {}
        enriched = dict(it)
        if vcp.get('pivot') and not enriched.get('pivot'):
            enriched['pivot'] = vcp.get('pivot')
        _add_candidate(
            bag,
            enriched,
            'Stage + CANSLIM',
            84.0,
            it.get('base_pattern_desc') or 'Stage 2 CANSLIM',
        )
    if stg_stocks:
        track_stat('Stage + CANSLIM', len(stg_stocks), stg_path)

    # 20. Screener Monitor Multi-Confluence Radar
    sm_path = os.path.join(PUBLIC_DIR, 'screener_monitor.json')
    sm_data = _load_json(sm_path) or {}
    sm_pool = list(sm_data.get('radar_stocks') or []) + list(sm_data.get('stocks') or [])
    sm_dedup = {}
    for it in sm_pool:
        if isinstance(it, dict) and it.get('ticker'):
            tk = str(it['ticker']).upper().strip()
            if tk not in sm_dedup:
                sm_dedup[tk] = it
    sm_items = sorted(sm_dedup.values(), key=lambda x: _sf(x.get('confluence_count'), 1), reverse=True)[:60]
    for it in sm_items:
        conf = int(_sf(it.get('confluence_count'), 1))
        _add_candidate(bag, it, 'Screener Monitor', min(90.0, 74.0 + conf * 3.0), f'{conf}x Screener Monitor')
    if sm_items:
        track_stat('Screener Monitor', len(sm_items), sm_path)

    return bag, scanner_stats


def _batch_fetch_ohlcv(tickers: List[str]) -> Dict[str, pd.DataFrame]:
    """Loads last 220 sessions per ticker from DuckDB Lakehouse in a single vectorized query."""
    if not tickers or not os.path.exists(LAKEHOUSE_PATH):
        return {}
    clean_list = [t for t in tickers if _valid_ticker(t)]
    if not clean_list:
        return {}

    quoted = ', '.join(f"'{t}'" for t in clean_list)
    con = duckdb.connect()
    try:
        q = f"""
        WITH ranked AS (
            SELECT Date, Ticker, Open, High, Low, Close, Volume,
                   ROW_NUMBER() OVER (PARTITION BY Ticker ORDER BY Date DESC) AS rn
            FROM '{LAKEHOUSE_PATH}'
            WHERE Ticker IN ({quoted})
        )
        SELECT Date, Ticker, Open, High, Low, Close, Volume
        FROM ranked
        WHERE rn <= 220
        ORDER BY Ticker, Date ASC
        """
        df = con.execute(q).df()
    finally:
        con.close()

    # Overlay fresher intraday spot bar if available and newer than daily tail
    intraday_spot: Dict[str, Tuple[datetime, float, float, float, float, float]] = {}
    if os.path.exists(INTRADAY_PARQUET_PATH):
        try:
            con2 = duckdb.connect()
            iq = f"""
            SELECT Ticker,
                   LAST(Datetime ORDER BY Datetime) AS dt,
                   FIRST(Open ORDER BY Datetime) AS Open,
                   MAX(High) AS High,
                   MIN(Low) AS Low,
                   LAST(Close ORDER BY Datetime) AS Close,
                   SUM(Volume) AS Volume
            FROM '{INTRADAY_PARQUET_PATH}'
            WHERE Ticker IN ({quoted})
            GROUP BY Ticker
            """
            idf = con2.execute(iq).df()
            con2.close()
            for _, row in idf.iterrows():
                dt_val = pd.to_datetime(row['dt']).tz_localize(None).normalize()
                intraday_spot[str(row['Ticker']).upper()] = (
                    dt_val,
                    _sf(row['Open']),
                    _sf(row['High']),
                    _sf(row['Low']),
                    _sf(row['Close']),
                    _sf(row['Volume']),
                )
        except Exception:
            pass

    out: Dict[str, pd.DataFrame] = {}
    if df is not None and not df.empty:
        df['Date'] = pd.to_datetime(df['Date']).dt.tz_localize(None).dt.normalize()
        for t, grp in df.groupby('Ticker'):
            g = grp.sort_values('Date').drop_duplicates('Date', keep='last').reset_index(drop=True)
            tu = str(t).upper()
            if tu in intraday_spot and not g.empty:
                idt, o, h, l, c, v = intraday_spot[tu]
                if c > 0 and idt > g['Date'].iloc[-1]:
                    g = pd.concat(
                        [
                            g,
                            pd.DataFrame([{'Date': idt, 'Ticker': tu, 'Open': o, 'High': h, 'Low': l, 'Close': c, 'Volume': v}]),
                        ],
                        ignore_index=True,
                    )
            out[tu] = g
    return out


def _batch_fetch_options(tickers: List[str]) -> Dict[str, Dict[str, Any]]:
    if not tickers or not os.path.exists(OPTIONS_DB_PATH):
        return {}
    out: Dict[str, Dict[str, Any]] = {}
    try:
        con = sqlite3.connect(OPTIONS_DB_PATH, timeout=5.0)
        con.row_factory = sqlite3.Row
        chunk_size = 400
        for i in range(0, len(tickers), chunk_size):
            chunk = tickers[i:i + chunk_size]
            placeholders = ', '.join('?' for _ in chunk)
            q = f"""
            SELECT o.*
            FROM options_daily_summary o
            INNER JOIN (
                SELECT ticker, MAX(date) AS max_d
                FROM options_daily_summary
                WHERE ticker IN ({placeholders})
                GROUP BY ticker
            ) m ON o.ticker = m.ticker AND o.date = m.max_d
            """
            rows = con.execute(q, chunk).fetchall()
            for r in rows:
                out[str(r['ticker']).upper()] = dict(r)
        con.close()
    except Exception:
        pass
    return out


def _load_macro_and_earnings() -> Tuple[Dict[str, Any], Dict[str, int]]:
    mh = _load_json(os.path.join(PUBLIC_DIR, 'market_health.json')) or {}
    curr = mh.get('current_health') or {}
    cr = _load_json(os.path.join(PUBLIC_DIR, 'correlation_results.json')) or {}
    sfp = _load_json(os.path.join(PUBLIC_DIR, 'sector_flow_predictor.json')) or {}

    sector_cmf: Dict[str, float] = {}
    for row in (sfp.get('sector_rankings') or []):
        sym = str(row.get('ticker') or row.get('etf') or '').upper()
        if sym:
            sector_cmf[sym] = _sf(row.get('cmf_20d') or row.get('cmf'), 0.0)

    active_reg = cr.get('active_regime') or {}
    macro_ctx = {
        'health_score': _sf(curr.get('score_value'), 50.0),
        'health_regime': str(curr.get('health_regime') or 'CAUTIOUS'),
        'pct_above_50': _sf(curr.get('pct_above_50_value'), 50.0),
        'mco': _sf(curr.get('mco_value'), 0.0),
        'vix': _sf(curr.get('vix_value'), 18.0),
        'vix_ratio': _sf(curr.get('vix_ratio'), 1.0),
        'hyg_z': _sf(curr.get('hyg_zscore_val'), 0.0),
        'quadrant': str(active_reg.get('id') or 'DEFLATION'),
        'favored_sectors': [str(x).split(' ')[0].upper() for x in (active_reg.get('favored_sectors') or [])],
        'unfavored_sectors': [str(x).split(' ')[0].upper() for x in (active_reg.get('unfavored_sectors') or [])],
        'sector_cmf': sector_cmf,
    }

    earn_days: Dict[str, int] = {}
    raw_earn = _load_json(os.path.join(PUBLIC_DIR, 'earnings_data.json')) or []
    now_dt = datetime.now().date()
    if isinstance(raw_earn, list):
        for it in raw_earn:
            t = _valid_ticker(it.get('ticker'))
            ds = str(it.get('next_earnings_date') or '')[:10]
            if t and ds:
                try:
                    d_dt = datetime.strptime(ds, '%Y-%m-%d').date()
                    earn_days[t] = (d_dt - now_dt).days
                except Exception:
                    pass
    return macro_ctx, earn_days


def _compute_technicals_and_forward(
    df: pd.DataFrame,
    cand: Dict[str, Any],
) -> Dict[str, Any]:
    closes = df['Close'].astype(float).values
    highs = df['High'].astype(float).values
    lows = df['Low'].astype(float).values
    vols = df['Volume'].astype(float).values

    spot = float(closes[-1])
    prev_c = float(closes[-2]) if len(closes) >= 2 else spot
    chg1d = ((spot / prev_c) - 1.0) * 100.0 if prev_c > 0 else 0.0

    sma20 = float(np.mean(closes[-20:])) if len(closes) >= 20 else float(np.mean(closes))
    sma50 = float(np.mean(closes[-50:])) if len(closes) >= 50 else sma20
    sma200 = float(np.mean(closes[-200:])) if len(closes) >= 200 else float(np.mean(closes))

    avg_vol20 = float(np.mean(vols[-21:-1])) if len(vols) >= 21 else float(np.mean(vols))
    rvol = (float(vols[-1]) / avg_vol20) if avg_vol20 > 0 else 1.0

    # RSI-14
    diffs = np.diff(closes[-16:]) if len(closes) >= 16 else np.diff(closes)
    gains = np.where(diffs > 0, diffs, 0.0)
    losses = np.where(diffs < 0, -diffs, 0.0)
    avg_g = float(np.mean(gains)) if len(gains) else 0.0
    avg_l = float(np.mean(losses)) if len(losses) else 0.0
    rsi14 = 100.0 - (100.0 / (1.0 + (avg_g / avg_l))) if avg_l > 1e-9 else 70.0

    # ATR-14
    tr_list = []
    start_idx = max(1, len(closes) - 15)
    for i in range(start_idx, len(closes)):
        tr = max(
            highs[i] - lows[i],
            abs(highs[i] - closes[i - 1]),
            abs(lows[i] - closes[i - 1]),
        )
        tr_list.append(tr)
    atr14 = float(np.mean(tr_list)) if tr_list else spot * 0.025

    high20 = float(np.max(highs[-21:-1])) if len(highs) >= 21 else float(np.max(highs))
    low10 = float(np.min(lows[-10:])) if len(lows) >= 10 else float(np.min(lows))

    pivot = _sf(cand.get('pivot'), 0.0)
    if pivot <= 0 or pivot < spot * 0.65 or pivot > spot * 1.45:
        pivot = round(high20, 2)

    stop = _sf(cand.get('stop'), 0.0)
    if stop <= 0 or stop >= spot * 0.995 or stop < spot * 0.65:
        stop = round(max(low10, min(sma50, spot - 1.5 * atr14)), 2)

    t1 = _sf(cand.get('target_1'), 0.0)
    if t1 <= spot * 1.01 or t1 > spot * 2.0:
        t1 = round(spot + max(2.2 * atr14, (spot - stop) * 2.0), 2)

    t2 = _sf(cand.get('target_2'), 0.0)
    if t2 <= t1:
        t2 = round(spot + max(3.8 * atr14, (spot - stop) * 3.5), 2)

    ext50 = ((spot / sma50) - 1.0) * 100.0 if sma50 > 0 else 0.0
    dist_pivot = ((spot / pivot) - 1.0) * 100.0 if pivot > 0 else 0.0
    dist_stop = ((spot - stop) / spot) * 100.0 if spot > 0 else 0.0

    # Trailing 5D & 10D return for real empirical feedback calibration (t-10 -> t-5 and t-10 -> t)
    fwd5_from_10 = None
    fwd10_from_10 = None
    if len(closes) >= 12 and closes[-11] > 0:
        fwd5_from_10 = ((closes[-6] / closes[-11]) - 1.0) * 100.0
        fwd10_from_10 = ((closes[-1] / closes[-11]) - 1.0) * 100.0

    # Was 5D ago trend aligned? (used to calibrate Tape agent accuracy on real data)
    trend_10d_ago = False
    if len(closes) >= 65:
        c10 = closes[-11]
        s20_10 = float(np.mean(closes[-30:-10]))
        s50_10 = float(np.mean(closes[-60:-10]))
        trend_10d_ago = bool(c10 > s20_10 > s50_10)

    return {
        'spot': round(spot, 2),
        'chg1d': round(chg1d, 2),
        'sma20': round(sma20, 2),
        'sma50': round(sma50, 2),
        'sma200': round(sma200, 2),
        'atr14': round(atr14, 2),
        'rvol': round(rvol, 2),
        'rsi14': round(rsi14, 1),
        'pivot': round(pivot, 2),
        'stop': round(stop, 2),
        't1': round(t1, 2),
        't2': round(t2, 2),
        'ext50': round(ext50, 2),
        'dist_pivot': round(dist_pivot, 2),
        'dist_stop': round(dist_stop, 2),
        'fwd5_from_10': fwd5_from_10,
        'fwd10_from_10': fwd10_from_10,
        'trend_10d_ago': trend_10d_ago,
    }


def _evaluate_6_agents(
    ticker: str,
    cand: Dict[str, Any],
    tech: Dict[str, Any],
    opt_row: Optional[Dict[str, Any]],
    macro_ctx: Dict[str, Any],
    earn_days: Optional[int],
    agent_weights: Dict[str, float],
) -> Tuple[float, str, str, str, List[Dict[str, Any]]]:
    engines = cand['engines']
    eng_cnt = len(engines)
    max_raw = max([s for s, _ in cand['scanner_scores']] + [70.0])
    weighted_bonus = sum(ENGINE_WEIGHTS.get(e, 0.95) for e in engines)

    # 1. Scout & Confluence Agent
    scout_score = min(98.0, 44.0 + eng_cnt * 13.5 + weighted_bonus * 2.2 + max(0.0, (max_raw - 70.0) * 0.25))
    scout_vote = 'BULLISH' if eng_cnt >= 2 or max_raw >= 82 else 'NEUTRAL'
    scout_reason = f"{eng_cnt} engine{'s' if eng_cnt > 1 else ''}: {', '.join(engines[:4])}{' +' + str(eng_cnt - 4) if eng_cnt > 4 else ''}"

    # 2. Tape & Lifecycle Agent
    spot = tech['spot']
    above20 = spot > tech['sma20']
    above50 = spot > tech['sma50']
    above200 = spot > tech['sma200']
    tape_score = 42.0
    if above20 and above50:
        tape_score += 22.0
    elif above50:
        tape_score += 12.0
    else:
        tape_score -= 10.0
    if above200:
        tape_score += 10.0
    if -1.0 <= tech['dist_pivot'] <= 4.5 and tech['rvol'] >= 1.15:
        tape_score += 16.0
    elif -4.0 <= tech['dist_pivot'] < -1.0:
        tape_score += 8.0
    if tech['chg1d'] >= 1.5 and tech['rvol'] >= 1.2:
        tape_score += 6.0
    tape_score = max(15.0, min(96.0, tape_score))
    tape_vote = 'BULLISH' if tape_score >= 66 else ('BEARISH' if tape_score < 42 else 'NEUTRAL')
    tape_reason = (
        f"{'Above' if above50 else 'Below'} 50SMA ({tech['ext50']:+.1f}%) · "
        f"Pivot {tech['dist_pivot']:+.1f}% · RVOL {tech['rvol']:.2f}x"
    )

    # 3. Options & GEX Flow Agent
    if opt_row:
        pcr_oi = _sf(opt_row.get('pcr_oi'), 0.9)
        call_vol_pct = _sf(opt_row.get('call_vol_pct'), 50.0)
        net_gex = _sf(opt_row.get('net_gex'), 0.0)
        iv30 = _sf(opt_row.get('atm_iv_30d'), 35.0)
        opt_score = 52.0
        if call_vol_pct >= 60:
            opt_score += 18.0
        elif call_vol_pct <= 38:
            opt_score -= 14.0
        if pcr_oi <= 0.75:
            opt_score += 12.0
        elif pcr_oi >= 1.25:
            opt_score -= 10.0
        if net_gex > 0:
            opt_score += 6.0
        opt_score = max(20.0, min(95.0, opt_score))
        opt_vote = 'BULLISH' if opt_score >= 64 else ('BEARISH' if opt_score < 45 else 'NEUTRAL')
        opt_reason = f"CallVol {call_vol_pct:.0f}% · PCR {pcr_oi:.2f} · IV30 {iv30:.0f}%"
    else:
        has_sq = 'Squeeze Radar' in engines or 'Weekly Playbook' in engines
        opt_score = 68.0 if has_sq else 52.0
        opt_vote = 'BULLISH' if has_sq else 'NEUTRAL'
        opt_reason = 'Gamma/Vol squeeze signal alignment' if has_sq else 'No extreme options flow dislocation'

    # 4. Macro & Sector Gatekeeper
    sec_str = str(cand.get('sector') or '').lower()
    sec_etf = None
    for k, etf in SECTOR_TO_ETF.items():
        if k in sec_str:
            sec_etf = etf
            break
    sec_cmf = macro_ctx['sector_cmf'].get(sec_etf, 0.0) if sec_etf else 0.0
    h_score = macro_ctx['health_score']
    hyg_z = macro_ctx['hyg_z']
    macro_score = 50.0
    if h_score >= 60:
        macro_score += 18.0
    elif h_score < 35:
        macro_score -= 12.0
    if hyg_z <= -1.5:
        macro_score -= 14.0
    elif hyg_z >= 0.3:
        macro_score += 8.0
    if sec_etf and sec_etf in macro_ctx['favored_sectors']:
        macro_score += 12.0
    elif sec_etf and sec_etf in macro_ctx['unfavored_sectors']:
        macro_score -= 10.0
    if sec_cmf > 0.03:
        macro_score += 8.0
    elif sec_cmf < -0.10:
        macro_score -= 8.0
    macro_score = max(18.0, min(92.0, macro_score))
    macro_vote = 'BULLISH' if macro_score >= 62 else ('BEARISH' if macro_score < 45 else 'NEUTRAL')
    macro_reason = (
        f"{macro_ctx['quadrant']} (Health {h_score:.0f}, HYG {hyg_z:+.2f}σ)"
        + (f" · {sec_etf} CMF {sec_cmf:+.2f}" if sec_etf else '')
    )

    # 5. Devil's Advocate (Contrarian Risk Veto Agent)
    risk_flags: List[str] = []
    devil_score = 78.0  # higher = lower risk / cleaner passage
    critical_veto = False

    if earn_days is not None and 0 <= earn_days <= 5:
        devil_score -= 34.0
        critical_veto = True
        risk_flags.append(f"Earnings in {earn_days}d")
    elif earn_days is not None and 6 <= earn_days <= 10:
        devil_score -= 14.0
        risk_flags.append(f"Earnings in {earn_days}d")

    if tech['dist_stop'] <= 1.2 and spot > tech['stop']:
        devil_score -= 26.0
        critical_veto = True
        risk_flags.append(f"Near Stop ({tech['dist_stop']:.1f}%)")
    if tech['ext50'] >= 22.0:
        devil_score -= 18.0
        risk_flags.append(f"Extended +{tech['ext50']:.1f}% vs 50SMA")
    if tech['rsi14'] >= 78.0:
        devil_score -= 15.0
        risk_flags.append(f"RSI Overbought {tech['rsi14']:.0f}")
    if spot < tech['sma50'] and spot < tech['sma200']:
        devil_score -= 18.0
        risk_flags.append('Below 50/200 SMA')
    if hyg_z <= -1.8 and macro_ctx['health_score'] < 25:
        devil_score -= 8.0
        risk_flags.append('Credit Stress Macro')

    devil_score = max(10.0, min(92.0, devil_score))
    devil_vote = 'VETO' if critical_veto or devil_score < 42 else ('CAUTION' if risk_flags else 'CLEAR')
    devil_reason = ' · '.join(risk_flags) if risk_flags else 'No structural risk vetoes detected'

    # 6. Chairman Weighted Score & Lifecycle State Machine
    w_scout = agent_weights.get('scout_confluence', 0.28)
    w_tape = agent_weights.get('tape_lifecycle', 0.26)
    w_opt = agent_weights.get('options_gex', 0.14)
    w_macro = agent_weights.get('macro_regime', 0.14)
    w_devil = agent_weights.get('devils_advocate', 0.18)

    council_score = (
        scout_score * w_scout
        + tape_score * w_tape
        + opt_score * w_opt
        + macro_score * w_macro
        + devil_score * w_devil
    )
    council_score = round(max(12.0, min(98.0, council_score)), 1)

    # Lifecycle state transition logic
    if spot <= tech['stop']:
        lifecycle = 'STOPPED'
    elif spot >= tech['t1']:
        lifecycle = 'TARGET_HIT'
    elif critical_veto:
        lifecycle = 'RISK_ALERT'
    elif -0.8 <= tech['dist_pivot'] <= 4.8 and (tech['rvol'] >= 1.15 or tech['chg1d'] >= 1.5) and council_score >= 58:
        lifecycle = 'TRIGGERED'
    elif tech['dist_pivot'] > 4.8 and spot < tech['t1'] and above20:
        lifecycle = 'ACTIVE'
    elif tech['ext50'] < -8.0 and spot < tech['sma50']:
        lifecycle = 'RISK_ALERT'
    else:
        lifecycle = 'STALKING'

    if lifecycle == 'STOPPED':
        verdict = 'EXIT / STOPPED'
    elif lifecycle == 'TARGET_HIT':
        verdict = 'TAKE PROFIT / TRAIL'
    elif lifecycle == 'RISK_ALERT':
        verdict = 'RISK VETO / CAUTION'
    elif lifecycle == 'TRIGGERED' and council_score >= 70:
        verdict = 'ACTIONABLE BUY'
    elif lifecycle == 'TRIGGERED':
        verdict = 'TRIGGERED PILOT'
    elif lifecycle == 'ACTIVE':
        verdict = 'HOLD / TRAIL STOP'
    elif council_score >= 72:
        verdict = 'HIGH-CONVICTION STALK'
    else:
        verdict = 'STALK PIVOT'

    chair_vote = 'BULLISH' if council_score >= 66 and lifecycle not in ('STOPPED', 'RISK_ALERT') else (
        'BEARISH' if lifecycle in ('STOPPED', 'RISK_ALERT') or council_score < 45 else 'NEUTRAL'
    )
    chair_reason = f"Verdict {verdict} ({council_score:.1f}/100) · State {lifecycle}"

    agent_votes = [
        {'id': 'scout_confluence', 'name': 'Scout & Confluence', 'vote': scout_vote, 'score': round(scout_score, 1), 'reason': scout_reason},
        {'id': 'tape_lifecycle', 'name': 'Tape & Lifecycle', 'vote': tape_vote, 'score': round(tape_score, 1), 'reason': tape_reason},
        {'id': 'options_gex', 'name': 'Options & GEX Flow', 'vote': opt_vote, 'score': round(opt_score, 1), 'reason': opt_reason},
        {'id': 'macro_regime', 'name': 'Macro Gatekeeper', 'vote': macro_vote, 'score': round(macro_score, 1), 'reason': macro_reason},
        {'id': 'devils_advocate', 'name': "Devil's Advocate", 'vote': devil_vote, 'score': round(devil_score, 1), 'reason': devil_reason},
        {'id': 'chairman', 'name': 'Council Chairman', 'vote': chair_vote, 'score': council_score, 'reason': chair_reason},
    ]

    return council_score, verdict, lifecycle, devil_reason, agent_votes


def _build_calibrated_scorecard(
    evaluated_rows: List[Dict[str, Any]],
) -> Tuple[Dict[str, float], Dict[str, Any]]:
    """
    Computes empirical 5D & 10D trailing return accuracy across real tracked stocks
    for both the 6 Council Agents and each Scanner Engine, and calibrates weights.
    """
    base_weights = {
        'scout_confluence': 0.28,
        'tape_lifecycle': 0.26,
        'options_gex': 0.14,
        'macro_regime': 0.14,
        'devils_advocate': 0.18,
    }

    all_5d = [r['fwd5'] for r in evaluated_rows if r['fwd5'] is not None]
    all_10d = [r['fwd10'] for r in evaluated_rows if r['fwd10'] is not None]
    multi_10d = [r['fwd10'] for r in evaluated_rows if r['fwd10'] is not None and r['engine_count'] >= 2]
    trend_10d = [r['fwd10'] for r in evaluated_rows if r['fwd10'] is not None and r['trend_10d_ago']]
    opt_10d = [r['fwd10'] for r in evaluated_rows if r['fwd10'] is not None and r['opt_bull']]
    macro_10d = [r['fwd10'] for r in evaluated_rows if r['fwd10'] is not None and r['macro_bull']]
    clean_10d = [r['fwd10'] for r in evaluated_rows if r['fwd10'] is not None and not r['risk_flagged']]
    chair_10d = [r['fwd10'] for r in evaluated_rows if r['fwd10'] is not None and r['council_score'] >= 68]

    def _stats(arr: List[float], fallback_n: int = 0) -> Dict[str, Any]:
        if not arr:
            return {'n': fallback_n, 'win_rate_pct': None, 'avg_ret_pct': None}
        wr = (sum(1 for x in arr if x > 0) / len(arr)) * 100.0
        avg_r = sum(arr) / len(arr)
        return {'n': len(arr), 'win_rate_pct': round(wr, 1), 'avg_ret_pct': round(avg_r, 2)}

    raw_agent_perf = [
        ('scout_confluence', 'Scout & Confluence Agent', 'Multi-scanner cross-validation & persistence', _stats(multi_10d or all_10d)),
        ('tape_lifecycle', 'Tape & Lifecycle Agent', 'SMA structure, breakout pivot proximity & RVOL', _stats(trend_10d or all_10d)),
        ('options_gex', 'Options & GEX Flow Agent', 'Call/Put flow skew, IV & gamma squeeze confirmation', _stats(opt_10d or all_10d)),
        ('macro_regime', 'Macro & Sector Gatekeeper', 'Market Health + HYG credit + 20D sector CMF', _stats(macro_10d or all_10d)),
        ('devils_advocate', "Devil's Advocate Risk Agent", 'Earnings countdown, stop risk & overextension veto', _stats(clean_10d or all_10d)),
        ('chairman', 'Council Chairman Arbiter', 'Final calibrated multi-agent decision & state machine', _stats(chair_10d or all_5d)),
    ]

    # Dynamic self-correction weight adjustment (bounded safely between 0.10 and 0.34)
    calibrated = dict(base_weights)
    for key, _, _, st in raw_agent_perf:
        if key in calibrated and st['win_rate_pct'] is not None and st['n'] >= 10:
            edge = (st['win_rate_pct'] - 50.0) / 100.0
            calibrated[key] = max(0.10, min(0.35, base_weights[key] * (1.0 + edge * 0.45)))

    tot_w = sum(calibrated.values())
    calibrated = {k: round(v / tot_w, 4) for k, v in calibrated.items()}

    agents_board = []
    for key, label, role_desc, st in raw_agent_perf:
        w = calibrated.get(key, 1.0)
        agents_board.append({
            'id': key,
            'name': label,
            'role': role_desc,
            'weight_pct': round(w * 100.0, 1) if key != 'chairman' else 100.0,
            'sample_n': st['n'],
            'win_rate_pct': st['win_rate_pct'],
            'avg_10d_ret_pct': st['avg_ret_pct'],
        })

    # Per-Scanner Engine Scorecard
    eng_buckets: Dict[str, List[float]] = {}
    eng_counts: Dict[str, int] = {}
    for r in evaluated_rows:
        for eng in r['engines']:
            eng_counts[eng] = eng_counts.get(eng, 0) + 1
            if r['fwd10'] is not None:
                eng_buckets.setdefault(eng, []).append(r['fwd10'])

    scanner_board = []
    for eng, cnt in sorted(eng_counts.items(), key=lambda x: x[1], reverse=True):
        st = _stats(eng_buckets.get(eng, []), cnt)
        scanner_board.append({
            'engine': eng,
            'tracked_stocks': cnt,
            'sample_n': st['n'],
            'win_rate_pct': st['win_rate_pct'],
            'avg_10d_ret_pct': st['avg_ret_pct'],
            'weight_multiplier': ENGINE_WEIGHTS.get(eng, 1.0),
        })

    return calibrated, {
        'agents': agents_board,
        'scanners': scanner_board,
        'universe_sample_n': len(all_10d),
        'multi_engine_10d': _stats(multi_10d),
        'overall_10d': _stats(all_10d),
    }


def _get_settings_conn(conn: sqlite3.Connection) -> Dict[str, Any]:
    row = conn.execute('SELECT settings_json FROM council_settings WHERE id = 1').fetchone()
    if row:
        try:
            saved = json.loads(row['settings_json'])
            return {**DEFAULT_SETTINGS, **saved}
        except Exception:
            pass
    return dict(DEFAULT_SETTINGS)


def update_council_settings(updates: Dict[str, Any]) -> Dict[str, Any]:
    with _DB_LOCK:
        conn = _get_conn()
        try:
            curr = _get_settings_conn(conn)
            for k, v in (updates or {}).items():
                if k in DEFAULT_SETTINGS:
                    curr[k] = v
            curr['min_alert_confluence'] = max(1, min(6, int(_sf(curr['min_alert_confluence'], 2))))
            curr['min_alert_score'] = max(30, min(95, int(_sf(curr['min_alert_score'], 70))))
            curr['min_tracking_days'] = max(7, min(180, int(_sf(curr.get('min_tracking_days', 28), 28))))
            curr['cooldown_minutes'] = max(5, min(1440, int(_sf(curr['cooldown_minutes'], 120))))
            conn.execute('INSERT OR REPLACE INTO council_settings (id, settings_json) VALUES (1, ?)', (json.dumps(curr),))
            conn.commit()
            return curr
        finally:
            conn.close()


def acknowledge_alerts(alert_id: Optional[int] = None, ack_all: bool = False) -> int:
    with _DB_LOCK:
        conn = _get_conn()
        try:
            if ack_all:
                cur = conn.execute('UPDATE council_alerts SET acknowledged = 1 WHERE acknowledged = 0')
            elif alert_id is not None:
                cur = conn.execute('UPDATE council_alerts SET acknowledged = 1 WHERE id = ?', (int(alert_id),))
            else:
                return 0
            conn.commit()
            return cur.rowcount
        finally:
            conn.close()


def apply_stock_action(
    ticker: str,
    action: str,
    note: str = '',
    alert_callback: Optional[Callable[[Dict[str, Any]], bool]] = None,
) -> Dict[str, Any]:
    t = _valid_ticker(ticker)
    if not t:
        return {'status': 'error', 'message': 'Invalid ticker'}

    now_iso = datetime.now().isoformat()
    with _DB_LOCK:
        conn = _get_conn()
        try:
            row = conn.execute('SELECT * FROM tracked_stocks WHERE ticker = ?', (t,)).fetchone()
            if not row:
                return {'status': 'error', 'message': f'{t} is not currently tracked in the Council Ledger'}

            if action == 'pin':
                conn.execute('UPDATE tracked_stocks SET pinned = 1 WHERE ticker = ?', (t,))
            elif action == 'unpin':
                conn.execute('UPDATE tracked_stocks SET pinned = 0 WHERE ticker = ?', (t,))
            elif action == 'mute':
                conn.execute('UPDATE tracked_stocks SET muted = 1 WHERE ticker = ?', (t,))
            elif action == 'unmute':
                conn.execute('UPDATE tracked_stocks SET muted = 0 WHERE ticker = ?', (t,))
            elif action == 'archive':
                conn.execute("UPDATE tracked_stocks SET user_archived = 1, lifecycle_state = 'ARCHIVED' WHERE ticker = ?", (t,))
            elif action == 'restore':
                conn.execute("UPDATE tracked_stocks SET user_archived = 0, lifecycle_state = 'STALKING' WHERE ticker = ?", (t,))
            elif action == 'note':
                conn.execute('UPDATE tracked_stocks SET notes = ? WHERE ticker = ?', (str(note)[:400], t))
            elif action == 'dispatch_alert':
                settings = _get_settings_conn(conn)
                engines = json.loads(row['source_engines_json'] or '[]')
                msg = (
                    f"{row['lifecycle_state']} | Score {row['council_score']}/100 ({row['council_verdict']}) | "
                    f"Spot ${row['spot_price']} | Pivot ${row['entry_pivot']} | Stop ${row['stop_loss']} | T1 ${row['target_1']} | "
                    f"Engines({row['engine_count']}): {', '.join(engines[:4])}"
                )
                uid = f"manual_{t}_{int(time.time())}"
                sent_sse = 0
                sent_tg = 0
                if alert_callback:
                    sent_ok = alert_callback({
                        'id': uid,
                        'council': '🏛️ AGENT COUNCIL',
                        'source': 'agent_council',
                        'ticker': t,
                        'setup': msg,
                        'message': msg,
                        'status': row['lifecycle_state'],
                        'color': '#00F0FF' if row['lifecycle_state'] in ('TRIGGERED', 'ACTIVE') else '#fbbf24',
                        'send_telegram': bool(settings.get('telegram_enabled', True)),
                        'manual_override': True,
                    })
                    sent_sse = 1 if sent_ok else 0
                    sent_tg = 1 if (sent_ok and settings.get('telegram_enabled', True)) else 0
                conn.execute(
                    """
                    INSERT INTO council_alerts
                    (alert_uid, created_at, ticker, alert_type, severity, title, message, state_from, state_to, council_score, engine_count, sent_sse, sent_telegram, acknowledged)
                    VALUES (?, ?, ?, 'MANUAL_DISPATCH', 'HIGH', ?, ?, ?, ?, ?, ?, ?, ?, 0)
                    """,
                    (
                        uid,
                        now_iso,
                        t,
                        f"{t} Manual Council Alert",
                        msg,
                        row['lifecycle_state'],
                        row['lifecycle_state'],
                        row['council_score'],
                        row['engine_count'],
                        sent_sse,
                        sent_tg,
                    ),
                )
            conn.commit()
            return {'status': 'ok', 'ticker': t, 'action': action}
        finally:
            conn.close()


def run_council_sweep(
    alert_callback: Optional[Callable[[Dict[str, Any]], bool]] = None,
    force_alerts: bool = False,
) -> Dict[str, Any]:
    """
    Runs a complete autonomous sweep of all scanner engines, updates the SQLite
    lifecycle ledger, recalibrates the 6-agent scorecard, and emits live alerts.
    """
    if not _SWEEP_LOCK.acquire(blocking=False):
        return get_council_ledger(auto_init=False)

    t0 = time.time()
    try:
        bag, scanner_stats = ingest_all_scanners()
        macro_ctx, earn_days = _load_macro_and_earnings()

        with _DB_LOCK:
            conn = _get_conn()
            try:
                existing_rows = {
                    r['ticker']: dict(r)
                    for r in conn.execute('SELECT * FROM tracked_stocks').fetchall()
                }
                settings = _get_settings_conn(conn)
                existing_alerts_cnt = conn.execute('SELECT COUNT(*) AS c FROM council_alerts').fetchone()['c']
                meta_row = conn.execute("SELECT value FROM council_meta WHERE key = 'agent_weights_json'").fetchone()
                agent_weights = json.loads(meta_row['value']) if meta_row else {
                    'scout_confluence': 0.28,
                    'tape_lifecycle': 0.26,
                    'options_gex': 0.14,
                    'macro_regime': 0.14,
                    'devils_advocate': 0.18,
                }
            finally:
                conn.close()

        # Select active universe: ALL previously tracked unarchived stocks (never drop before 4W / thesis break),
        # ALL multi-engine confluence (>=2), plus top single-engine setups up to 350 total.
        def _cand_rank(item: Tuple[str, Dict[str, Any]]) -> Tuple[int, float]:
            tk, cd = item
            pinned_boost = 1000 if existing_rows.get(tk, {}).get('pinned') else 0
            ec = len(cd['engines'])
            sc = max([s for s, _ in cd['scanner_scores']] + [70.0])
            return (pinned_boost + (ec * 100 if ec >= 2 else 0), sc)

        ranked_cands = sorted(bag.items(), key=_cand_rank, reverse=True)
        selected_tickers: List[str] = []
        seen_set = set()
        for tk, prev_r in existing_rows.items():
            if not prev_r.get('user_archived'):
                selected_tickers.append(tk)
                seen_set.add(tk)
                raw_prior = json.loads(prev_r.get('source_engines_json') or '[]')
                prior_engines = ['RS Line Scanner' if e == 'RS Leaders' else e for e in raw_prior]
                if tk in bag:
                    # Merge historical engine provenance cumulatively so multi-week discoveries stay attributed
                    merged = list(dict.fromkeys(bag[tk]['engines'] + prior_engines))
                    bag[tk]['engines'] = merged
                    if not bag[tk]['pivot'] and prev_r.get('entry_pivot'):
                        bag[tk]['pivot'] = prev_r['entry_pivot']
                    if not bag[tk]['stop'] and prev_r.get('stop_loss'):
                        bag[tk]['stop'] = prev_r['stop_loss']
                    if not bag[tk]['target_1'] and prev_r.get('target_1'):
                        bag[tk]['target_1'] = prev_r['target_1']
                    if not bag[tk]['target_2'] and prev_r.get('target_2'):
                        bag[tk]['target_2'] = prev_r['target_2']
                else:
                    bag[tk] = {
                        'ticker': tk,
                        'company_name': prev_r.get('company_name') or '',
                        'sector': prev_r.get('sector') or '',
                        'engines': prior_engines,
                        'scanner_scores': [(68.0, 'Tracked Carryover')],
                        'hints': [],
                        'pivot': prev_r.get('entry_pivot'),
                        'stop': prev_r.get('stop_loss'),
                        'target_1': prev_r.get('target_1'),
                        'target_2': prev_r.get('target_2'),
                        'price_hint': prev_r.get('spot_price'),
                    }

        # Track 100% of every discovery across ALL engines (no artificial truncation cap)
        for tk, cd in ranked_cands:
            if tk in seen_set:
                continue
            selected_tickers.append(tk)
            seen_set.add(tk)

        ohlcv_map = _batch_fetch_ohlcv(selected_tickers)
        opt_map = _batch_fetch_options(selected_tickers)

        now_dt = datetime.now()
        now_iso = now_dt.isoformat()
        live_mkt_open, today_et_date = _is_live_market_et()
        evaluated_records: List[Dict[str, Any]] = []
        transitions_to_insert: List[Tuple[Any, ...]] = []
        alerts_to_dispatch: List[Dict[str, Any]] = []
        cooldown_min = int(_sf(settings.get('cooldown_minutes'), 120))
        min_tracking_days = max(7, int(_sf(settings.get('min_tracking_days'), 28)))
        keep_until_broken = bool(settings.get('keep_until_thesis_breaks', True))
        is_bootstrap = existing_alerts_cnt == 0

        for tk in selected_tickers:
            df = ohlcv_map.get(tk)
            if df is None or len(df) < 20:
                continue
            try:
                latest_bar_date = pd.to_datetime(df['Date'].iloc[-1]).date()
            except Exception:
                latest_bar_date = None
            is_fresh_today = bool(latest_bar_date is not None and latest_bar_date >= today_et_date)
            cand = bag[tk]
            prev_r = existing_rows.get(tk)

            # Preserve initial pivot/stop/targets on tracked carryovers (never silently relax original stop downward)
            if prev_r:
                if not cand.get('pivot') and prev_r.get('entry_pivot'):
                    cand['pivot'] = prev_r['entry_pivot']
                if prev_r.get('stop_loss') and prev_r['stop_loss'] > 0:
                    cand['stop'] = max(_sf(cand.get('stop'), 0.0), _sf(prev_r['stop_loss'], 0.0))
                if not cand.get('target_1') and prev_r.get('target_1'):
                    cand['target_1'] = prev_r['target_1']
                if not cand.get('target_2') and prev_r.get('target_2'):
                    cand['target_2'] = prev_r['target_2']

            tech = _compute_technicals_and_forward(df, cand)
            # Re-anchor original stop if preserved from initial discovery (so broken stops are accurately caught!)
            if prev_r and _sf(prev_r.get('stop_loss'), 0.0) > 0:
                orig_stop = _sf(prev_r['stop_loss'], 0.0)
                if orig_stop > tech['stop']:
                    tech['stop'] = round(orig_stop, 2)
                    tech['dist_stop'] = round(((tech['spot'] - tech['stop']) / tech['spot']) * 100.0, 2) if tech['spot'] > 0 else 0.0

            # Determine persistence if dropped from today's scanners
            seen_today = tk in bag and 'Tracked Carryover' not in [e for _, e in cand['scanner_scores']]
            first_seen_at = prev_r['first_seen_at'] if prev_r else now_iso
            last_seen_at = now_iso if seen_today else (prev_r['last_seen_at'] if prev_r else now_iso)
            try:
                days_tracked = max(1, (now_dt.date() - datetime.fromisoformat(first_seen_at).date()).days + 1)
            except Exception:
                days_tracked = int(prev_r.get('days_tracked', 1)) if prev_r else 1

            first_price = _sf(prev_r.get('first_seen_price'), 0.0) if prev_r else 0.0
            if first_price <= 0:
                first_price = tech['spot']
            ret_since_disc = ((tech['spot'] / first_price) - 1.0) * 100.0 if first_price > 0 else 0.0

            council_score, verdict, lifecycle, devil_reason, agent_votes = _evaluate_6_agents(
                tk,
                cand,
                tech,
                opt_map.get(tk),
                macro_ctx,
                earn_days.get(tk),
                agent_weights,
            )

            # Evaluate explicit 4W / Thesis-Break condition
            spot = tech['spot']
            thesis_breaks = []
            if spot <= tech['stop']:
                thesis_breaks.append(f"Breached Stop ${tech['stop']:.2f}")
            if spot < tech['sma50'] * 0.96 and spot < tech['sma200']:
                thesis_breaks.append(f"Lost 50/200 SMA (${tech['sma50']:.2f}/${tech['sma200']:.2f})")
            if ret_since_disc <= -12.0:
                thesis_breaks.append(f"Drawdown {ret_since_disc:.1f}% since discovery")

            devil_vote = agent_votes[4]['vote'] if len(agent_votes) > 4 else 'CLEAR'
            if thesis_breaks:
                thesis_status = 'BROKEN'
                thesis_reason = ' · '.join(thesis_breaks)
            elif devil_vote in ('VETO', 'CAUTION') or spot < tech['sma50']:
                thesis_status = 'WATCH'
                thesis_reason = devil_reason if devil_vote in ('VETO', 'CAUTION') else f"Below 50 SMA (${tech['sma50']:.2f}); holding structure"
            else:
                thesis_status = 'INTACT'
                thesis_reason = f"Holding above Stop ${tech['stop']:.2f} & structure"

            # 4-Week (28-day) Minimum Tracking Floor & Keep-Until-Thesis-Breaks Enforcement
            if prev_r and prev_r.get('user_archived'):
                lifecycle = 'ARCHIVED'
            elif thesis_status == 'BROKEN':
                lifecycle = 'STOPPED'
                verdict = 'THESIS BROKEN — EXIT'
                # Archive broken STOPPED trades only 7 days after thesis broke & past minimum window if unpinned
                if prev_r and prev_r.get('lifecycle_state') == 'STOPPED' and not prev_r.get('pinned'):
                    try:
                        days_stopped = (now_dt.date() - datetime.fromisoformat(prev_r.get('state_changed_at') or now_iso).date()).days
                        if days_stopped >= 7 and days_tracked >= min_tracking_days:
                            lifecycle = 'ARCHIVED'
                    except Exception:
                        pass
            elif days_tracked < min_tracking_days:
                # Never auto-archive before the 4-week (28-day) tracking guarantee
                pass
            elif prev_r and not prev_r.get('pinned') and not keep_until_broken:
                try:
                    days_stale = (now_dt.date() - datetime.fromisoformat(last_seen_at).date()).days
                    if days_stale >= min_tracking_days and lifecycle not in ('TRIGGERED', 'ACTIVE', 'TARGET_HIT'):
                        lifecycle = 'ARCHIVED'
                except Exception:
                    pass

            prev_state = prev_r['lifecycle_state'] if prev_r else ''
            state_changed = bool(prev_state and prev_state != lifecycle)
            state_changed_at = now_iso if (state_changed or not prev_r) else (prev_r.get('state_changed_at') or now_iso)

            if state_changed:
                transitions_to_insert.append(
                    (tk, now_iso, prev_state, lifecycle, tech['spot'], council_score, thesis_reason or devil_reason or verdict)
                )

            # Evaluate whether this stock triggers an alert
            last_alerted_str = prev_r.get('last_alerted_at', '') if prev_r else ''
            last_alert_state = prev_r.get('last_alert_state', '') if prev_r else ''
            in_cooldown = False
            if last_alerted_str and not force_alerts:
                try:
                    mins_since = (now_dt - datetime.fromisoformat(last_alerted_str)).total_seconds() / 60.0
                    if mins_since < cooldown_min and last_alert_state == lifecycle:
                        in_cooldown = True
                except Exception:
                    pass

            is_muted = bool(prev_r and prev_r.get('muted'))
            eng_cnt = len(cand['engines'])
            min_conf = int(_sf(settings.get('min_alert_confluence'), 2))
            min_score = _sf(settings.get('min_alert_score'), 70.0)

            alert_reason = None
            alert_severity = 'INFO'
            alert_type = 'STATE_CHANGE'

            if settings.get('auto_alerts_enabled', True) and not is_muted and not in_cooldown:
                if lifecycle == 'TRIGGERED' and settings.get('alert_on_triggered', True) and (state_changed or is_bootstrap or force_alerts):
                    if council_score >= min_score or eng_cnt >= min_conf:
                        alert_type = 'TRIGGERED_BREAKOUT'
                        alert_severity = 'HIGH'
                        alert_reason = f"BREAKOUT TRIGGERED @ ${tech['spot']:.2f} ({tech['chg1d']:+.1f}%, RVOL {tech['rvol']:.1f}x) · Pivot ${tech['pivot']:.2f} · Stop ${tech['stop']:.2f} · T1 ${tech['t1']:.2f}"
                elif lifecycle == 'TARGET_HIT' and settings.get('alert_on_target_hit', True) and state_changed:
                    alert_type = 'TARGET_HIT'
                    alert_severity = 'HIGH'
                    alert_reason = f"TARGET 1 REACHED @ ${tech['spot']:.2f} (>= ${tech['t1']:.2f}) · Gain since discovery {ret_since_disc:+.1f}%"
                elif lifecycle == 'STOPPED' and (settings.get('alert_on_thesis_break', True) or settings.get('alert_on_stop_hit', True)) and state_changed:
                    alert_type = 'THESIS_BROKEN'
                    alert_severity = 'CRITICAL'
                    alert_reason = f"THESIS BROKEN @ ${tech['spot']:.2f} ({ret_since_disc:+.1f}% vs disc) · {thesis_reason} · Exit/Review"
                elif lifecycle == 'RISK_ALERT' and settings.get('alert_on_risk_veto', True) and (state_changed or (is_bootstrap and prev_r is None and eng_cnt >= 2)):
                    alert_type = 'RISK_VETO'
                    alert_severity = 'WARNING'
                    alert_reason = f"DEVIL'S ADVOCATE RISK ALERT @ ${tech['spot']:.2f} · {devil_reason}"
                elif (
                    settings.get('alert_on_high_confluence', True)
                    and eng_cnt >= max(2, min_conf)
                    and council_score >= min_score
                    and lifecycle in ('TRIGGERED', 'STALKING', 'ACTIVE')
                    and ((not prev_r) or (int(prev_r.get('engine_count', 0)) < eng_cnt and last_alert_state != 'HIGH_CONFLUENCE') or is_bootstrap)
                ):
                    alert_type = 'HIGH_CONFLUENCE'
                    alert_severity = 'HIGH'
                    alert_reason = f"{eng_cnt}-ENGINE CONFLUENCE ({', '.join(cand['engines'][:4])}) · Score {council_score:.0f}/100 ({verdict}) · Spot ${tech['spot']:.2f}"

            if alert_reason:
                alerts_to_dispatch.append({
                    'ticker': tk,
                    'alert_type': alert_type,
                    'severity': alert_severity,
                    'title': f"{tk} · {alert_type.replace('_', ' ')}",
                    'message': f"{alert_reason} [Score {council_score:.0f}/100 · {eng_cnt} engines]",
                    'state_from': prev_state or 'NEW',
                    'state_to': lifecycle,
                    'council_score': council_score,
                    'engine_count': eng_cnt,
                    'is_fresh_today': is_fresh_today,
                    'color': '#00E676' if alert_type in ('TRIGGERED_BREAKOUT', 'TARGET_HIT') else (
                        '#ff3366' if alert_type == 'STOP_BREACH' else ('#fbbf24' if alert_type == 'RISK_VETO' else '#00F0FF')
                    ),
                })

            opt_bull = bool(agent_votes[2]['vote'] == 'BULLISH')
            macro_bull = bool(agent_votes[3]['vote'] == 'BULLISH')
            risk_flagged = bool(agent_votes[4]['vote'] in ('VETO', 'CAUTION'))

            evaluated_records.append({
                'ticker': tk,
                'company_name': cand['company_name'] or tk,
                'sector': cand['sector'] or 'US Equities',
                'first_seen_at': first_seen_at,
                'last_seen_at': last_seen_at,
                'days_tracked': days_tracked,
                'engines': cand['engines'],
                'engine_count': eng_cnt,
                'confluence_score': round(sum(ENGINE_WEIGHTS.get(e, 1.0) for e in cand['engines']), 2),
                'lifecycle_state': lifecycle,
                'prev_lifecycle_state': prev_state,
                'state_changed_at': state_changed_at,
                'spot_price': tech['spot'],
                'change_1d_pct': tech['chg1d'],
                'first_seen_price': round(first_price, 2),
                'return_since_discovery_pct': round(ret_since_disc, 2),
                'entry_pivot': tech['pivot'],
                'stop_loss': tech['stop'],
                'target_1': tech['t1'],
                'target_2': tech['t2'],
                'dist_to_pivot_pct': tech['dist_pivot'],
                'dist_to_stop_pct': tech['dist_stop'],
                'rvol': tech['rvol'],
                'rsi14': tech['rsi14'],
                'sma20': tech['sma20'],
                'sma50': tech['sma50'],
                'sma200': tech['sma200'],
                'ext_from_50sma_pct': tech['ext50'],
                'council_score': council_score,
                'council_verdict': verdict,
                'agent_votes': agent_votes,
                'pinned': int(prev_r.get('pinned', 0)) if prev_r else 0,
                'muted': int(prev_r.get('muted', 0)) if prev_r else 0,
                'user_archived': int(prev_r.get('user_archived', 0)) if prev_r else 0,
                'notes': prev_r.get('notes', '') if prev_r else '',
                'last_alerted_at': last_alerted_str,
                'last_alert_state': last_alert_state,
                'thesis_status': thesis_status,
                'thesis_reason': thesis_reason,
                # helper fields for empirical scorecard calculation
                'fwd5': tech['fwd5_from_10'],
                'fwd10': tech['fwd10_from_10'],
                'trend_10d_ago': tech['trend_10d_ago'],
                'opt_bull': opt_bull,
                'macro_bull': macro_bull,
                'risk_flagged': risk_flagged,
            })

        # Calibrate self-correcting weights & scorecard from actual OHLCV outcomes
        new_weights, scorecard = _build_calibrated_scorecard(evaluated_records)

        # Cap initial bootstrap dispatch to top 8 highest-priority alerts so Telegram/feed aren't flooded
        if is_bootstrap and len(alerts_to_dispatch) > 8:
            prio = {'TRIGGERED_BREAKOUT': 4, 'HIGH_CONFLUENCE': 3, 'RISK_VETO': 2, 'STOP_BREACH': 2, 'TARGET_HIT': 2}
            alerts_to_dispatch.sort(
                key=lambda a: (prio.get(a['alert_type'], 1), a['engine_count'], a['council_score']),
                reverse=True,
            )
            alerts_to_dispatch = alerts_to_dispatch[:8]

        dispatched_map: Dict[str, str] = {}
        require_live_tg = bool(settings.get('live_market_only_telegram', True))
        for idx, al in enumerate(alerts_to_dispatch):
            uid = f"council_{al['ticker']}_{al['alert_type']}_{int(time.time())}_{idx}"
            sent_sse = 0
            sent_tg = 0
            fresh_ok = bool(al.get('is_fresh_today', False))
            live_ok = (live_mkt_open and fresh_ok) if require_live_tg else True
            allow_tg = bool(settings.get('telegram_enabled', True)) and live_ok and (not is_bootstrap or idx < 2)
            if alert_callback and (live_ok or force_alerts):
                try:
                    ok = alert_callback({
                        'id': uid,
                        'council': '🏛️ AGENT COUNCIL',
                        'source': 'agent_council',
                        'ticker': al['ticker'],
                        'setup': al['message'],
                        'message': al['message'],
                        'status': al['state_to'],
                        'color': al['color'],
                        'send_telegram': allow_tg,
                        'manual_override': bool(force_alerts and not require_live_tg),
                    })
                    sent_sse = 1 if ok else 0
                    sent_tg = 1 if (ok and allow_tg) else 0
                except Exception:
                    pass
            al['uid'] = uid
            al['sent_sse'] = sent_sse
            al['sent_telegram'] = sent_tg
            dispatched_map[al['ticker']] = al['state_to']

        elapsed_ms = int((time.time() - t0) * 1000)

        with _DB_LOCK:
            conn = _get_conn()
            try:
                for rec in evaluated_records:
                    tk = rec['ticker']
                    if tk in dispatched_map:
                        rec['last_alerted_at'] = now_iso
                        rec['last_alert_state'] = dispatched_map[tk]

                    conn.execute(
                        """
                        INSERT OR REPLACE INTO tracked_stocks (
                            ticker, company_name, sector, first_seen_at, last_seen_at, days_tracked,
                            source_engines_json, engine_count, confluence_score,
                            lifecycle_state, prev_lifecycle_state, state_changed_at,
                            spot_price, change_1d_pct, first_seen_price, return_since_discovery_pct,
                            entry_pivot, stop_loss, target_1, target_2, dist_to_pivot_pct, dist_to_stop_pct,
                            rvol, rsi14, sma20, sma50, sma200, ext_from_50sma_pct,
                            council_score, council_verdict, agent_votes_json,
                            pinned, muted, user_archived, notes, last_alerted_at, last_alert_state, thesis_status, thesis_reason
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            tk, rec['company_name'], rec['sector'], rec['first_seen_at'], rec['last_seen_at'], rec['days_tracked'],
                            json.dumps(rec['engines']), rec['engine_count'], rec['confluence_score'],
                            rec['lifecycle_state'], rec['prev_lifecycle_state'], rec['state_changed_at'],
                            rec['spot_price'], rec['change_1d_pct'], rec['first_seen_price'], rec['return_since_discovery_pct'],
                            rec['entry_pivot'], rec['stop_loss'], rec['target_1'], rec['target_2'],
                            rec['dist_to_pivot_pct'], rec['dist_to_stop_pct'],
                            rec['rvol'], rec['rsi14'], rec['sma20'], rec['sma50'], rec['sma200'], rec['ext_from_50sma_pct'],
                            rec['council_score'], rec['council_verdict'], json.dumps(rec['agent_votes']),
                            rec['pinned'], rec['muted'], rec['user_archived'], rec['notes'],
                            rec['last_alerted_at'], rec['last_alert_state'], rec['thesis_status'], rec['thesis_reason'],
                        ),
                    )

                for tr in transitions_to_insert:
                    conn.execute(
                        'INSERT INTO state_transitions (ticker, created_at, from_state, to_state, price, council_score, reason) VALUES (?, ?, ?, ?, ?, ?, ?)',
                        tr,
                    )

                for al in alerts_to_dispatch:
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO council_alerts
                        (alert_uid, created_at, ticker, alert_type, severity, title, message, state_from, state_to, council_score, engine_count, sent_sse, sent_telegram, acknowledged)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
                        """,
                        (
                            al['uid'], now_iso, al['ticker'], al['alert_type'], al['severity'],
                            al['title'], al['message'], al['state_from'], al['state_to'],
                            al['council_score'], al['engine_count'], al['sent_sse'], al['sent_telegram'],
                        ),
                    )

                meta_updates = {
                    'last_sweep_at': now_iso,
                    'last_sweep_duration_ms': str(elapsed_ms),
                    'scanners_loaded_json': json.dumps(scanner_stats),
                    'macro_context_json': json.dumps(macro_ctx),
                    'agent_scorecard_json': json.dumps(scorecard),
                    'agent_weights_json': json.dumps(new_weights),
                }
                for mk, mv in meta_updates.items():
                    conn.execute('INSERT OR REPLACE INTO council_meta (key, value) VALUES (?, ?)', (mk, mv))
                conn.commit()
            finally:
                conn.close()

        return get_council_ledger(auto_init=False)
    finally:
        _SWEEP_LOCK.release()


def get_council_ledger(auto_init: bool = True) -> Dict[str, Any]:
    """Returns full persistent Council Ledger, Alerts Console, Settings, and Scorecard."""
    with _DB_LOCK:
        conn = _get_conn()
        try:
            count_row = conn.execute('SELECT COUNT(*) AS c FROM tracked_stocks').fetchone()
            total_rows = int(count_row['c']) if count_row else 0
        finally:
            conn.close()

    if total_rows == 0 and auto_init:
        return run_council_sweep()

    with _DB_LOCK:
        conn = _get_conn()
        try:
            stock_rows = conn.execute(
                """
                SELECT * FROM tracked_stocks
                ORDER BY pinned DESC,
                         CASE lifecycle_state
                             WHEN 'TRIGGERED' THEN 6
                             WHEN 'HIGH_CONFLUENCE' THEN 5
                             WHEN 'STALKING' THEN 4
                             WHEN 'ACTIVE' THEN 3
                             WHEN 'TARGET_HIT' THEN 2
                             WHEN 'RISK_ALERT' THEN 1
                             ELSE 0
                         END DESC,
                         engine_count DESC,
                         council_score DESC
                """
            ).fetchall()

            alert_rows = conn.execute(
                'SELECT * FROM council_alerts ORDER BY id DESC LIMIT 120'
            ).fetchall()

            trans_rows = conn.execute(
                'SELECT * FROM state_transitions ORDER BY id DESC LIMIT 200'
            ).fetchall()

            settings = _get_settings_conn(conn)
            meta_rows = {
                r['key']: r['value']
                for r in conn.execute('SELECT key, value FROM council_meta').fetchall()
            }
        finally:
            conn.close()

    trans_by_ticker: Dict[str, List[Dict[str, Any]]] = {}
    for tr in trans_rows:
        tk = tr['ticker']
        trans_by_ticker.setdefault(tk, []).append({
            'created_at': tr['created_at'],
            'from_state': tr['from_state'],
            'to_state': tr['to_state'],
            'price': _sf(tr['price']),
            'council_score': _sf(tr['council_score']),
            'reason': tr['reason'],
        })

    stocks: List[Dict[str, Any]] = []
    stage_counts = {
        'TOTAL': 0,
        'TRIGGERED': 0,
        'STALKING': 0,
        'ACTIVE': 0,
        'RISK_ALERT': 0,
        'TARGET_HIT': 0,
        'STOPPED': 0,
        'ARCHIVED': 0,
        'MULTI_ENGINE': 0,
        'THESIS_BROKEN': 0,
    }
    min_track_days = max(7, int(_sf(settings.get('min_tracking_days'), 28)))

    for r in stock_rows:
        engines = json.loads(r['source_engines_json'] or '[]')
        votes = json.loads(r['agent_votes_json'] or '[]')
        st = r['lifecycle_state'] or 'STALKING'
        t_stat = str(r['thesis_status'] if 'thesis_status' in r.keys() else 'INTACT') or 'INTACT'
        t_reason = str(r['thesis_reason'] if 'thesis_reason' in r.keys() else '') or ''
        d_tracked = int(r['days_tracked'] or 1)
        if st != 'ARCHIVED':
            stage_counts['TOTAL'] += 1
        if st in stage_counts:
            stage_counts[st] += 1
        if t_stat == 'BROKEN':
            stage_counts['THESIS_BROKEN'] += 1
        if int(r['engine_count'] or 0) >= 2 and st != 'ARCHIVED':
            stage_counts['MULTI_ENGINE'] += 1

        stocks.append({
            'ticker': r['ticker'],
            'company_name': r['company_name'],
            'sector': r['sector'],
            'first_seen_at': r['first_seen_at'],
            'last_seen_at': r['last_seen_at'],
            'days_tracked': d_tracked,
            'min_tracking_days': min_track_days,
            'days_remaining_min': max(0, min_track_days - d_tracked),
            'thesis_status': t_stat,
            'thesis_reason': t_reason,
            'engines': engines,
            'engine_count': int(r['engine_count'] or 1),
            'confluence_score': _sf(r['confluence_score']),
            'lifecycle_state': st,
            'prev_lifecycle_state': r['prev_lifecycle_state'],
            'state_changed_at': r['state_changed_at'],
            'spot_price': _sf(r['spot_price']),
            'change_1d_pct': _sf(r['change_1d_pct']),
            'first_seen_price': _sf(r['first_seen_price']),
            'return_since_discovery_pct': _sf(r['return_since_discovery_pct']),
            'entry_pivot': _sf(r['entry_pivot']),
            'stop_loss': _sf(r['stop_loss']),
            'target_1': _sf(r['target_1']),
            'target_2': _sf(r['target_2']),
            'dist_to_pivot_pct': _sf(r['dist_to_pivot_pct']),
            'dist_to_stop_pct': _sf(r['dist_to_stop_pct']),
            'rvol': _sf(r['rvol'], 1.0),
            'rsi14': _sf(r['rsi14'], 50.0),
            'sma20': _sf(r['sma20']),
            'sma50': _sf(r['sma50']),
            'sma200': _sf(r['sma200']),
            'ext_from_50sma_pct': _sf(r['ext_from_50sma_pct']),
            'council_score': _sf(r['council_score'], 50.0),
            'council_verdict': r['council_verdict'],
            'agent_votes': votes,
            'pinned': bool(r['pinned']),
            'muted': bool(r['muted']),
            'user_archived': bool(r['user_archived']),
            'notes': r['notes'] or '',
            'last_alerted_at': r['last_alerted_at'] or '',
            'transitions': trans_by_ticker.get(r['ticker'], [])[:8],
        })

    alerts = [
        {
            'id': a['id'],
            'alert_uid': a['alert_uid'],
            'created_at': a['created_at'],
            'ticker': a['ticker'],
            'alert_type': a['alert_type'],
            'severity': a['severity'],
            'title': a['title'],
            'message': a['message'],
            'state_from': a['state_from'],
            'state_to': a['state_to'],
            'council_score': _sf(a['council_score']),
            'engine_count': int(a['engine_count'] or 1),
            'sent_sse': bool(a['sent_sse']),
            'sent_telegram': bool(a['sent_telegram']),
            'acknowledged': bool(a['acknowledged']),
        }
        for a in alert_rows
    ]

    unread_alerts = sum(1 for a in alerts if not a['acknowledged'])
    scanners = json.loads(meta_rows.get('scanners_loaded_json') or '[]')
    macro_ctx = json.loads(meta_rows.get('macro_context_json') or '{}')
    scorecard = json.loads(meta_rows.get('agent_scorecard_json') or '{}')

    return _sanitize_json({
        'status': 'ok',
        'last_sweep_at': meta_rows.get('last_sweep_at', ''),
        'last_sweep_duration_ms': int(_sf(meta_rows.get('last_sweep_duration_ms'), 0)),
        'stage_counts': stage_counts,
        'unread_alerts': unread_alerts,
        'scanners': scanners,
        'macro_context': macro_ctx,
        'scorecard': scorecard,
        'settings': settings,
        'stocks': stocks,
        'alerts': alerts,
    })
