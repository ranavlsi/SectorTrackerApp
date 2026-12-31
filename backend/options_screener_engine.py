import os
import json
import time
import sqlite3
import threading
import datetime
from datetime import datetime, date, timedelta
from typing import Any, Dict, List, Optional
import numpy as np

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data')
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(DATA_DIR, 'options_intelligence.db')
STATUS_PATH = os.path.join(DATA_DIR, 'options_dumper_status.json')
LAKEHOUSE_PARQUET_PATH = os.path.join(DATA_DIR, 'daily_ohlcv.parquet')
EARNINGS_JSON_PATH = os.path.join(ROOT_DIR, 'public', 'earnings_data.json')
SUMMARY_CACHE_JSON = os.path.join(DATA_DIR, 'options_screener_summary_cache.json')
SUMMARY_CACHE_META = os.path.join(DATA_DIR, 'options_screener_summary_cache.meta.json')
RTH_OVERLAY_PATH = os.path.join(DATA_DIR, 'options_rth_live_overlay.json')
SCREENER_SUMMARY_SCHEMA_VERSION = 16
_DEEP_LOCK_GUARD = threading.Lock()
_DEEP_TICKER_LOCKS: Dict[str, threading.Lock] = {}


def _compute_52w_iv_rank_and_percentile(
    curr_iv_pct: float,
    iv_history_pct: List[float],
    hv20_252d: Optional[List[float]] = None,
) -> Dict[str, Any]:
    """
    Computes 52-week (252 trading day) IV Rank & IV Percentile alongside true empirical
    short-window SQLite IVR/IVP. While empirical SQLite IV history accumulates toward 252
    sessions, older days are anchored via 252D HV20 calibrated by each stock's observed
    IV/HV VRP multiplier; once >=200 option sessions exist, uses 100% pure options IV.
    """
    curr_iv_v = float(curr_iv_pct or 0.0)
    if 0.0 < curr_iv_v <= 3.0:
        curr_iv_v *= 100.0
    curr_iv_v = round(max(1.0, curr_iv_v), 1)

    iv_hist: List[float] = []
    for x in (iv_history_pct or []):
        try:
            v = float(x)
        except Exception:
            continue
        if v <= 0.0:
            continue
        if v <= 3.0:
            v *= 100.0
        if 1.0 <= v <= 400.0:
            iv_hist.append(round(v, 2))

    hist_days = len(iv_hist)
    recent_iv = iv_hist[-30:] if iv_hist else [curr_iv_v]
    s_min = min(recent_iv + [curr_iv_v])
    s_max = max(recent_iv + [curr_iv_v])
    iv_rank_short = round(((curr_iv_v - s_min) / (s_max - s_min)) * 100.0, 1) if (s_max - s_min) > 0.5 else 50.0
    iv_rank_short = round(max(0.0, min(100.0, iv_rank_short)), 1)
    iv_percentile_short = round((sum(1 for v in recent_iv if v < curr_iv_v) / max(len(recent_iv), 1)) * 100.0, 1)

    hv_series: List[float] = []
    for x in (hv20_252d or []):
        try:
            v = float(x)
        except Exception:
            continue
        if np.isfinite(v) and 2.0 <= v <= 350.0:
            hv_series.append(v)
    hv_series = hv_series[-252:]

    vrp_mult = 1.0
    if hist_days >= 200:
        series_52w = iv_hist[-252:]
        mode = "52W_PURE_IV"
    elif len(hv_series) >= 60:
        tail_n = min(hist_days, len(hv_series))
        if tail_n >= 3:
            med_iv = float(np.median(iv_hist[-tail_n:]))
            med_hv = float(np.median(hv_series[-tail_n:]))
        else:
            med_iv = curr_iv_v
            med_hv = float(np.median(hv_series[-20:]))
        vrp_mult = max(0.75, min(1.85, med_iv / max(med_hv, 5.0)))
        n_older = max(0, len(hv_series) - hist_days)
        older_scaled = [round(max(2.0, min(380.0, h * vrp_mult)), 2) for h in hv_series[:n_older]] if n_older > 0 else []
        series_52w = (older_scaled + iv_hist)[-252:]
        mode = f"52W_HYBRID_{hist_days}D_IV"
    else:
        series_52w = iv_hist if iv_hist else [curr_iv_v]
        mode = f"{hist_days}D_EMPIRICAL"

    iv_52w_low = round(min(series_52w + [curr_iv_v]), 1)
    iv_52w_high = round(max(series_52w + [curr_iv_v]), 1)
    if (iv_52w_high - iv_52w_low) > 0.5:
        iv_rank_52w = round(((curr_iv_v - iv_52w_low) / (iv_52w_high - iv_52w_low)) * 100.0, 1)
    else:
        iv_rank_52w = 50.0
    iv_rank_52w = round(max(0.0, min(100.0, iv_rank_52w)), 1)
    iv_percentile_52w = round((sum(1 for v in series_52w if v < curr_iv_v) / max(len(series_52w), 1)) * 100.0, 1)

    return {
        "iv_rank_52w": iv_rank_52w,
        "iv_percentile_52w": iv_percentile_52w,
        "iv_rank_short": iv_rank_short,
        "iv_percentile_short": iv_percentile_short,
        "iv_52w_low": iv_52w_low,
        "iv_52w_high": iv_52w_high,
        "iv_history_days": hist_days,
        "iv_vrp_mult": round(vrp_mult, 2),
        "iv_source_mode": mode,
    }


def _load_ticker_hv20_252d(sym: str) -> List[float]:
    """Loads up to 252 trading sessions of rolling 20D realized volatility (%) for a single symbol."""
    if not sym or not os.path.exists(LAKEHOUSE_PARQUET_PATH):
        return []
    try:
        import duckdb
        con = duckdb.connect()
        q = f"""
        WITH r AS (
            SELECT
                Date,
                Close,
                LAG(Close, 1) OVER (ORDER BY Date) AS prev_close
            FROM '{LAKEHOUSE_PARQUET_PATH}'
            WHERE UPPER(Ticker) = ? AND Date >= CURRENT_DATE - INTERVAL 400 DAY AND Close > 0
        ),
        h AS (
            SELECT
                Date,
                COUNT(Close) OVER (ORDER BY Date ROWS BETWEEN 19 PRECEDING AND CURRENT ROW) AS cnt20,
                STDDEV_SAMP(CASE WHEN prev_close > 0 THEN LN(Close / prev_close) ELSE NULL END)
                    OVER (ORDER BY Date ROWS BETWEEN 19 PRECEDING AND CURRENT ROW) * SQRT(252.0) * 100.0 AS hv_20d
            FROM r
        )
        SELECT hv_20d
        FROM h
        WHERE cnt20 >= 20 AND hv_20d IS NOT NULL AND NOT isnan(hv_20d)
        ORDER BY Date DESC
        LIMIT 252
        """
        rows = con.execute(q, [sym.upper().strip()]).fetchall()
        con.close()
        return [float(r[0]) for r in reversed(rows) if r and r[0] is not None and np.isfinite(float(r[0]))]
    except Exception:
        return []

_SUMMARY_LOCK = threading.Lock()
_REBUILD_FLAG_LOCK = threading.Lock()
_REBUILD_IN_PROGRESS = False
_TECH_PARQUET_CACHE = {
    "key": None,
    "tech_map": {},
    "bf_progression_map": {},
}
_LEDGER_CACHE = {
    "key": None,
    "ledger": None,
}
_CACHE = {
    "timestamp": 0,
    "db_mtime": 0.0,
    "data": None,
    "prewarmed_mtime": 0.0,
    "sig": None,
    "json_bytes": None,
}


def _trigger_async_summary_rebuild() -> bool:
    """Starts at most one background daemon thread to rebuild the summary snapshot."""
    global _REBUILD_IN_PROGRESS
    with _REBUILD_FLAG_LOCK:
        if _REBUILD_IN_PROGRESS:
            return False
        _REBUILD_IN_PROGRESS = True

    def _bg_rebuild():
        global _REBUILD_IN_PROGRESS
        try:
            with _SUMMARY_LOCK:
                _build_options_screener_summary(_get_options_db_mtime())
        except Exception as _e:
            print(f"[Options Screener] Async summary rebuild error: {_e}")
        finally:
            with _REBUILD_FLAG_LOCK:
                _REBUILD_IN_PROGRESS = False

    threading.Thread(target=_bg_rebuild, daemon=True, name="options_summary_rebuild").start()
    return True

def calculate_flow_impact(
    spot_price,
    total_vol,
    call_vol_pct,
    vol_ratio,
    oi_chg_5d_pct,
    unusual_contracts=None,
    has_whale_sweep=False,
    net_gex=0.0,
    cascade_score=None,
    squeeze_score=None,
    pin_score=None,
    zero_gamma=None,
    call_wall=None,
    put_wall=None
):
    """
    Quantitative Option Flow Impact (OFI) Model:
    Evaluates the structural impact options order flow exerts on the underlying equity cash market.
    1. Notional Dollar Flow: Total Volume * Spot Price * 100
    2. Directional Delta Flow: Net Call/Put Contracts * Spot Price * 100
    3. Order Flow Imbalance Ratio: Multiple of dominant contracts vs minor contracts
    4. Flow Impact Score (0 to 100):
       - Notional Dollar Clout (0 - 40 pts)
       - Directional Delta Imbalance (0 - 30 pts)
       - Relative Volume Surge vs 20D Baseline (0 - 15 pts)
       - Whale Sweeps & Multi-Day OI Shock (0 - 15 pts)
    5. Market Maker Microstructure Implication & Driver Vector (Harmonized with Live Dealer Greeks)
    """
    if unusual_contracts is None:
        unusual_contracts = []
    
    spot = float(spot_price or 0.0)
    vol = float(total_vol or 0.0)
    call_pct = float(call_vol_pct if call_vol_pct is not None else 50.0)
    ratio = float(vol_ratio or 1.0)
    oi_chg = float(oi_chg_5d_pct or 0.0)
    
    # Normalize net_gex into millions for standardized thresholding
    if abs(float(net_gex or 0.0)) > 10000:
        net_gex_m = float(net_gex) / 1e6
    else:
        net_gex_m = float(net_gex or 0.0)
    
    notional_flow = round(vol * spot * 100.0, 2)
    # Conservative estimated dollar premium flow (share-equivalent * typical ~2.8% ATM-proxy option price weight)
    est_premium_flow = round(notional_flow * 0.028, 2)
    if unusual_contracts:
        prem_sum = sum(float(c.get('est_premium', 0) or 0) for c in unusual_contracts)
        if prem_sum > est_premium_flow:
            est_premium_flow = round(prem_sum, 2)
    call_vol = vol * (call_pct / 100.0)
    put_vol = vol * ((100.0 - call_pct) / 100.0)
    net_delta_contracts = round(call_vol - put_vol, 0)
    net_delta_flow = round(net_delta_contracts * spot * 100.0, 2)
    raw_imbalance = max(call_vol, put_vol) / max(min(call_vol, put_vol), 1.0)
    imbalance_ratio = round(min(raw_imbalance, 99.9), 1)
    
    # 1. Notional Component (0 - 40 pts): Log-scaled from $100k (4.5) to $100B (10.5)
    if notional_flow > 1e4:
        notional_score = float(np.clip((np.log10(notional_flow) - 4.5) / 6.0 * 40.0, 0.0, 40.0))
    else:
        notional_score = 0.0
        
    # 2. Directional Delta Imbalance (0 - 30 pts)
    directional_score = (abs(call_pct - 50.0) / 50.0) * 30.0
    
    # 3. Volume Surge vs Baseline (0 - 15 pts)
    vol_surge_score = float(np.clip((ratio - 0.5) / 1.0 * 15.0, 0.0, 15.0))
    
    # 4. Whale Sweeps & Multi-Day OI Shock (0 - 15 pts)
    whale_score = 0.0
    if has_whale_sweep or any(c.get('vol_oi_ratio', 0) >= 1.5 for c in unusual_contracts):
        whale_score += 7.0
    if abs(oi_chg) >= 2.0:
        whale_score += 5.0
    if len(unusual_contracts) >= 2:
        whale_score += 3.0
    whale_score = min(15.0, whale_score)
    
    total_score = round(min(100.0, notional_score + directional_score + vol_surge_score + whale_score), 1)
    
    if total_score >= 70.0:
        level = "EXTREME"
        badge = "🚨 Extreme Flow Impact"
        color = "#ef4444"
    elif total_score >= 55.0:
        level = "HIGH"
        badge = "⚡ High Flow Impact"
        color = "#f59e0b"
    elif total_score >= 40.0:
        level = "MODERATE"
        badge = "🌊 Moderate Flow Impact"
        color = "#38bdf8"
    else:
        level = "NORMAL"
        badge = "Normal Flow"
        color = "#94a3b8"

    # Strict GEX-harmonized microstructural regime classification:
    # Negative gamma cascade CANNOT trigger when aggregate net_gex_m >= 0
    is_cascade_regime = (net_gex_m < 0.0) and (
        (cascade_score is not None and cascade_score >= 65) or
        (cascade_score is None and net_gex_m <= -0.2) or
        (cascade_score is not None and cascade_score >= 50 and net_gex_m < -0.05 and (squeeze_score is None or squeeze_score < 40))
    )
    
    is_squeeze_regime = (
        (squeeze_score is not None and squeeze_score >= 60 and net_gex_m >= -0.05) or
        (squeeze_score is None and net_gex_m >= 0.1 and call_pct >= 65.0) or
        (squeeze_score is not None and squeeze_score >= 45 and net_gex_m >= 0.0 and (cascade_score is None or cascade_score < 50))
    )
        
    if call_pct >= 65.0 and total_score >= 45.0:
        if is_cascade_regime:
            driver = "SPECULATIVE_CALL_DIVERGENCE"
            driver_label = "⚠️ Call Flow vs Bearish Cascade"
            ng_txt = f"{'+' if net_gex_m >= 0 else '-'}${abs(net_gex_m):.2f}M"
            if cascade_score is not None:
                implication = f"Elevated call dominance ({call_pct:.0f}% C, {imbalance_ratio}x ratio) is conflicting with a negative dealer gamma cascade (Cascade Risk {cascade_score}/100, Net GEX {ng_txt}). Speculative call delta is absorbed by dealer short hedging into weakness unless Zero Gamma (${zero_gamma or spot:.2f}) is reclaimed."
            else:
                implication = f"Elevated call dominance ({call_pct:.0f}% C, {imbalance_ratio}x ratio) is conflicting with negative dealer gamma (Net GEX {ng_txt}). Speculative call buying is facing structural dealer selling into weakness."
        else:
            driver = "CALL_GAMMA_SQUEEZE"
            driver_label = "🚀 Call Gamma Squeeze Vector"
            implication = f"Massive call dominance ({call_pct:.0f}% C, {imbalance_ratio}x ratio) with supportive dealer gamma forcing market makers into aggressive long share hedging"
    elif call_pct <= 35.0 and total_score >= 45.0:
        ng_txt = f"{'+' if net_gex_m >= 0 else '-'}${abs(net_gex_m):.2f}M"
        if is_cascade_regime or net_gex_m < 0:
            driver = "PUT_DELTA_CASCADE"
            driver_label = "🛡️ Put Delta Cascade Vector"
            implication = f"Heavy put dominance ({100-call_pct:.0f}% P, {imbalance_ratio}x ratio) reinforcing negative dealer gamma, accelerating protective underlying equity short hedging"
        else:
            driver = "PROTECTIVE_PUT_HEDGE"
            driver_label = "🛡️ Institutional Put Hedge (Buffered)"
            implication = f"Heavy put flow ({100-call_pct:.0f}% P, {imbalance_ratio}x ratio) represents institutional downside insurance; positive dealer gamma ({ng_txt}) acts as a structural shock absorber"
    elif is_cascade_regime and total_score >= 45.0:
        ng_txt = f"{'+' if net_gex_m >= 0 else '-'}${abs(net_gex_m):.2f}M"
        driver = "NEGATIVE_GAMMA_CASCADE"
        driver_label = "🌪️ Negative Gamma Cascade Vector"
        implication = f"Dealers are short gamma ({ng_txt}) in a high cascade risk regime ({cascade_score if cascade_score is not None else 'Elevated'}), accelerating directional selling pressure"
    elif is_squeeze_regime and total_score >= 45.0:
        driver = "CALL_GAMMA_SQUEEZE"
        driver_label = "🚀 Call Gamma Squeeze Vector"
        implication = f"Spot is pressing Call Wall (${call_wall or spot:.2f}) with elevated squeeze score ({squeeze_score if squeeze_score is not None else 'Active'}), triggering forced dealer share buying"
    elif net_gex_m > 0.0 and total_score >= 45.0 and cascade_score is not None and cascade_score >= 60:
        driver = "POSITIVE_GAMMA_PIN"
        driver_label = "🛡️ Positive Gamma Support Cushion"
        implication = f"Dealers hold net positive gamma (+${net_gex_m:.2f}M) near Put Wall (${put_wall or spot:.2f}); stabilizing dip-buying flows counterbalance elevated downside volume"
    elif notional_flow >= 5e9:
        driver = "MEGA_NOTIONAL_ANCHOR"
        driver_label = "🏛️ Mega-Cap Notional Anchor"
        implication = f"Institutional mega-notional flow (${notional_flow/1e9:.1f}B share-eq) dictating dealer liquidity and market-wide rebalancing"
    elif has_whale_sweep or any(c.get('vol_oi_ratio', 0) >= 2.0 for c in unusual_contracts):
        driver = "WHALE_SWEEP_SURGE"
        driver_label = "🐋 Whale Block Sweeps"
        implication = "Aggressive institutional block sweep orders heavily exceeding existing open interest"
    else:
        driver = "BALANCED_FLOW"
        driver_label = "⚖️ Balanced Options Flow"
        implication = "Order flow is relatively balanced between calls and puts with minimal dealer directional distortion"
        
    return {
        "score": total_score,
        "impact_score": total_score,
        "level": level,
        "impact_level": level,
        "badge": badge,
        "color": color,
        "notional_flow": notional_flow,
        "share_eq_notional": notional_flow,
        "est_premium_flow": est_premium_flow,
        "net_delta_flow": net_delta_flow,
        "net_delta_contracts": net_delta_contracts,
        "call_vol_pct": round(call_pct, 1),
        "imbalance_ratio": imbalance_ratio,
        "driver": driver,
        "primary_driver": driver,
        "driver_label": driver_label,
        "implication": implication
    }

def _load_upcoming_earnings_map(as_of_date_str=None) -> dict:
    """Return {TICKER: {earnings_days, earnings_date, earnings_timing}} from public/earnings_data.json."""
    if not os.path.exists(EARNINGS_JSON_PATH):
        return {}
    try:
        ref_dt = (
            datetime.strptime(str(as_of_date_str)[:10], "%Y-%m-%d").date()
            if as_of_date_str
            else date.today()
        )
    except Exception:
        ref_dt = date.today()

    out = {}
    try:
        with open(EARNINGS_JSON_PATH, "r", encoding="utf-8") as f:
            rows = json.load(f)
        if not isinstance(rows, list):
            return {}
        for item in rows:
            sym = str(item.get("ticker") or "").upper().strip()
            ed_str = str(item.get("next_earnings_date") or "")[:10]
            if not sym or len(ed_str) != 10:
                continue
            try:
                ed_dt = datetime.strptime(ed_str, "%Y-%m-%d").date()
            except Exception:
                continue
            diff = (ed_dt - ref_dt).days
            if -2 <= diff <= 45:
                out[sym] = {
                    "earnings_days": int(diff),
                    "earnings_date": ed_str,
                    "earnings_timing": str(item.get("earnings_timing") or ""),
                }
    except Exception:
        return {}
    return out


def _get_options_db_mtime():
    """Returns latest mtime of options_intelligence.db (including WAL file) for cache validation."""
    if not os.path.exists(DB_PATH):
        return 0.0
    mtime = os.path.getmtime(DB_PATH)
    wal_path = DB_PATH + "-wal"
    if os.path.exists(wal_path):
        try:
            mtime = max(mtime, os.path.getmtime(wal_path))
        except OSError:
            pass
    return mtime


def _get_summary_source_sig():
    """Returns rounded (db_mtime, parquet_mtime, rth_mtime) signature for disk + RAM cache validation."""
    db_m = round(_get_options_db_mtime(), 3)
    pq_m = 0.0
    if os.path.exists(LAKEHOUSE_PARQUET_PATH):
        try:
            pq_m = round(os.path.getmtime(LAKEHOUSE_PARQUET_PATH), 3)
        except OSError:
            pq_m = 0.0
    rth_m = 0.0
    if os.path.exists(RTH_OVERLAY_PATH):
        try:
            rth_m = round(os.path.getmtime(RTH_OVERLAY_PATH), 3)
        except OSError:
            rth_m = 0.0
    return (db_m, pq_m, rth_m)


def _atomic_write_bytes(path: str, raw: bytes) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.tmp.{os.getpid()}.{threading.get_ident()}"
    with open(tmp_path, 'wb') as f:
        f.write(raw)
    os.replace(tmp_path, path)


def get_options_screener_summary_json_bytes(force_refresh=False) -> bytes:
    """
    Fastest path for /api/options_screener/summary:
    True stale-while-revalidate serving pre-serialized UTF-8 JSON bytes from RAM
    or disk snapshot so HTTP readers NEVER block on _SUMMARY_LOCK during RTH rebuilds.
    """
    sig = _get_summary_source_sig()
    now = time.time()
    ram_bytes = _CACHE.get("json_bytes")
    if not force_refresh and ram_bytes is not None:
        if _CACHE.get("sig") == sig and (now - _CACHE["timestamp"] < 60):
            return ram_bytes
        _trigger_async_summary_rebuild()
        return ram_bytes

    if not force_refresh and os.path.exists(SUMMARY_CACHE_JSON):
        try:
            with open(SUMMARY_CACHE_JSON, 'rb') as jf:
                raw_bytes = jf.read()
            if raw_bytes:
                cached_sig = None
                cached_schema = None
                if os.path.exists(SUMMARY_CACHE_META):
                    try:
                        with open(SUMMARY_CACHE_META, 'r') as mf:
                            meta = json.load(mf)
                        cached_sig = (
                            round(float(meta.get("db_mtime", -1.0)), 3),
                            round(float(meta.get("parquet_mtime", -1.0)), 3),
                            round(float(meta.get("rth_mtime", -1.0)), 3),
                        )
                        cached_schema = int(meta.get("schema_version", 1))
                    except Exception:
                        cached_sig = None
                        cached_schema = None
                matched = (cached_sig == sig and cached_schema == SCREENER_SUMMARY_SCHEMA_VERSION)
                _CACHE["json_bytes"] = raw_bytes
                _CACHE["db_mtime"] = cached_sig[0] if (matched and cached_sig) else 0.0
                if matched:
                    _CACHE["sig"] = sig
                    _CACHE["timestamp"] = time.time()
                else:
                    _CACHE["sig"] = None
                    _CACHE["timestamp"] = 0.0
                    _trigger_async_summary_rebuild()
                return raw_bytes
        except Exception:
            pass

    with _SUMMARY_LOCK:
        sig = _get_summary_source_sig()
        now = time.time()
        ram_bytes = _CACHE.get("json_bytes")
        if (
            not force_refresh
            and ram_bytes is not None
            and _CACHE.get("sig") == sig
            and (now - _CACHE["timestamp"] < 60)
        ):
            return ram_bytes

        _build_options_screener_summary(_get_options_db_mtime())
        if _CACHE.get("json_bytes") is not None:
            return _CACHE["json_bytes"]
        return json.dumps({"dates_count": 0, "records": []}).encode('utf-8')


def get_options_screener_summary(force_refresh=False):
    """
    Analyzes the rolling 30-day options history in options_intelligence.db.
    Uses singleflight locking and a 60s mtime-validated cache so concurrent
    browser loads never stampede SQLite/DuckDB while fresh RTH updates appear immediately.
    """
    sig = _get_summary_source_sig()
    now = time.time()
    if (
        not force_refresh
        and _CACHE["data"] is not None
        and _CACHE.get("sig") == sig
        and (now - _CACHE["timestamp"] < 60)
    ):
        return _CACHE["data"]

    with _SUMMARY_LOCK:
        sig = _get_summary_source_sig()
        db_mtime = sig[0]
        now = time.time()
        if (
            not force_refresh
            and _CACHE["data"] is not None
            and _CACHE.get("sig") == sig
            and (now - _CACHE["timestamp"] < 60)
        ):
            return _CACHE["data"]
        return _build_options_screener_summary(db_mtime)


def _build_options_screener_summary(db_mtime):
    """Builds and caches the full 30-day options screener summary payload."""
    if not os.path.exists(DB_PATH):
        return {"error": "Options database not initialized.", "records": []}
        
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    
    # Check available dates
    cur.execute("SELECT DISTINCT date FROM options_daily_summary ORDER BY date ASC")
    all_dates = [r[0] for r in cur.fetchall()]
    if not all_dates:
        conn.close()
        return {"dates_count": 0, "records": []}
        
    latest_date = all_dates[-1]
    
    # Pull all rows across the 30-day window (checking optional Phase-1 wall/term/spread columns)
    cur.execute("PRAGMA table_info(options_daily_summary)")
    avail_cols = {c[1] for c in cur.fetchall()}
    has_wall_cols = all(c in avail_cols for c in ("call_wall", "put_wall", "gamma_flip", "iv_90d", "term_slope", "opex_gex_pct", "best_spread_json"))

    if has_wall_cols:
        cur.execute("""
            SELECT date, ticker, spot_price, total_call_oi, total_put_oi, total_oi, pcr_oi,
                   total_call_vol, total_put_vol, total_vol, pcr_vol, call_vol_pct,
                   atm_iv_30d, skew_25d, net_gex, max_pain, unusual_contracts_json,
                   call_wall, put_wall, gamma_flip, iv_90d, term_slope, opex_gex_pct, best_spread_json
            FROM options_daily_summary
            ORDER BY ticker, date ASC
        """)
    else:
        cur.execute("""
            SELECT date, ticker, spot_price, total_call_oi, total_put_oi, total_oi, pcr_oi,
                   total_call_vol, total_put_vol, total_vol, pcr_vol, call_vol_pct,
                   atm_iv_30d, skew_25d, net_gex, max_pain, unusual_contracts_json
            FROM options_daily_summary
            ORDER BY ticker, date ASC
        """)
    rows = cur.fetchall()
    conn.close()
    
    # Group by ticker
    by_ticker = {}
    for r in rows:
        sym = r[1]
        if sym not in by_ticker:
            by_ticker[sym] = []
        best_spread = None
        if has_wall_cols and r[23]:
            try:
                best_spread = json.loads(r[23])
            except Exception:
                best_spread = None
        by_ticker[sym].append({
            "date": r[0],
            "ticker": r[1],
            "spot_price": r[2] or 0.0,
            "total_call_oi": r[3] or 0.0,
            "total_put_oi": r[4] or 0.0,
            "total_oi": r[5] or 0.0,
            "pcr_oi": r[6] or 1.0,
            "total_call_vol": r[7] or 0.0,
            "total_put_vol": r[8] or 0.0,
            "total_vol": r[9] or 0.0,
            "pcr_vol": r[10] or 1.0,
            "call_vol_pct": r[11] or 50.0,
            "atm_iv_30d": r[12] or 0.35,
            "skew_25d": r[13] or 0.0,
            "net_gex": r[14] or 0.0,
            "max_pain": r[15] or (r[2] or 0.0),
            "unusual_contracts": json.loads(r[16]) if r[16] else [],
            "call_wall": float(r[17]) if (has_wall_cols and r[17] is not None) else None,
            "put_wall": float(r[18]) if (has_wall_cols and r[18] is not None) else None,
            "gamma_flip": float(r[19]) if (has_wall_cols and r[19] is not None) else None,
            "iv_90d": float(r[20]) if (has_wall_cols and r[20] is not None) else None,
            "term_slope": float(r[21]) if (has_wall_cols and r[21] is not None) else None,
            "opex_gex_pct": float(r[22]) if (has_wall_cols and r[22] is not None) else None,
            "best_spread": best_spread,
        })
        
    # Load DuckDB Lakehouse technicals for confluence screening & 1-3W Bottom-Fisher Cohort Progression
    # Cached in RAM keyed by (parquet_mtime, db_mtime, latest_date) so 4-min RTH refreshes skip 400-day scans.
    global _TECH_PARQUET_CACHE, _LEDGER_CACHE
    lakehouse_path = os.path.join(os.path.dirname(__file__), 'data', 'daily_ohlcv.parquet')
    pq_mtime = 0.0
    if os.path.exists(lakehouse_path):
        try:
            pq_mtime = round(os.path.getmtime(lakehouse_path), 3)
        except OSError:
            pq_mtime = 0.0
    eod_cache_key = (pq_mtime, round(float(db_mtime or 0.0), 3), str(latest_date))

    tech_map = {}
    bf_progression_map = {}
    if _TECH_PARQUET_CACHE.get("key") == eod_cache_key and _TECH_PARQUET_CACHE.get("tech_map"):
        tech_map = _TECH_PARQUET_CACHE["tech_map"]
        bf_progression_map = _TECH_PARQUET_CACHE["bf_progression_map"]
    elif os.path.exists(lakehouse_path):
        try:
            import duckdb
            import pandas as pd
            con_l = duckdb.connect()
            con_l.execute("PRAGMA threads=2")

            # 1. Fast vectorized SQL window query for current technicals + historical daily technicals
            opt_cand_rows = []
            for sym_k, hist_k in by_ticker.items():
                for h_row in hist_k:
                    if (h_row["total_vol"] or 0) >= 150 and ((h_row["call_vol_pct"] or 0) >= 55.0 or (h_row["pcr_vol"] or 9.9) <= 0.85):
                        opt_cand_rows.append((
                            h_row["date"],
                            sym_k.upper(),
                            float(h_row["total_vol"] or 0.0),
                            float(h_row["call_vol_pct"] or 50.0),
                            float(h_row["pcr_vol"] or 1.0),
                            float(h_row["total_call_oi"] or 0.0),
                            float(h_row["total_oi"] or 0.0)
                        ))
            df_opt_cands = pd.DataFrame(
                opt_cand_rows,
                columns=["date", "ticker", "sig_vol", "sig_call_pct", "sig_pcr_vol", "sig_call_oi", "sig_total_oi"]
            )
            con_l.register("opt_cands_tbl", df_opt_cands)

            q_latest = f"""
            WITH ohlcv_ret AS (
                SELECT
                    UPPER(Ticker) AS sym,
                    Date,
                    Close,
                    High,
                    Low,
                    LAG(Close, 1) OVER (PARTITION BY Ticker ORDER BY Date) AS prev_close,
                    LAG(Close, 4) OVER (PARTITION BY Ticker ORDER BY Date) AS close_5d_ago
                FROM '{lakehouse_path}'
                WHERE Date >= CURRENT_DATE - INTERVAL 400 DAY AND Close > 0
            ),
            ohlcv_win AS (
                SELECT 
                    sym,
                    Date,
                    Close,
                    AVG(Close) OVER (PARTITION BY sym ORDER BY Date ROWS BETWEEN 19 PRECEDING AND CURRENT ROW) AS sma20,
                    AVG(Close) OVER (PARTITION BY sym ORDER BY Date ROWS BETWEEN 49 PRECEDING AND CURRENT ROW) AS sma50,
                    AVG(Close) OVER (PARTITION BY sym ORDER BY Date ROWS BETWEEN 199 PRECEDING AND CURRENT ROW) AS sma200,
                    MAX(High) OVER (PARTITION BY sym ORDER BY Date ROWS BETWEEN 59 PRECEDING AND CURRENT ROW) AS high_60d,
                    MAX(High) OVER (PARTITION BY sym ORDER BY Date ROWS BETWEEN 251 PRECEDING AND CURRENT ROW) AS high_252d,
                    close_5d_ago,
                    STDDEV_SAMP(CASE WHEN prev_close > 0 THEN LN(Close / prev_close) ELSE NULL END)
                        OVER (PARTITION BY sym ORDER BY Date ROWS BETWEEN 19 PRECEDING AND CURRENT ROW) * SQRT(252.0) * 100.0 AS hv_20d,
                    COUNT(Close) OVER (PARTITION BY sym ORDER BY Date ROWS BETWEEN 1 FOLLOWING AND UNBOUNDED FOLLOWING) AS bars_from_end,
                    COUNT(Close) OVER (PARTITION BY sym ORDER BY Date ROWS BETWEEN 59 PRECEDING AND CURRENT ROW) AS hist_bars
                FROM ohlcv_ret
            ),
            hv_lists AS (
                SELECT
                    sym,
                    LIST(hv_20d ORDER BY Date) AS hv20_252d_list
                FROM ohlcv_win
                WHERE bars_from_end < 252 AND hist_bars >= 20 AND hv_20d IS NOT NULL AND NOT isnan(hv_20d)
                GROUP BY sym
            )
            SELECT w.sym, w.Close, w.sma20, w.sma50, w.sma200, w.high_60d, w.high_252d, w.close_5d_ago, w.hv_20d, h.hv20_252d_list
            FROM ohlcv_win w
            LEFT JOIN hv_lists h ON w.sym = h.sym
            WHERE w.bars_from_end = 0 AND w.hist_bars >= 60
            """
            df_latest = con_l.execute(q_latest).df()

            for row_t in df_latest.itertuples(index=False):
                sym_t = row_t.sym
                c_last = float(row_t.Close or 0.0)
                s20_last = float(row_t.sma20 or c_last)
                s50_last = float(row_t.sma50 or c_last)
                s200_last = float(row_t.sma200 or c_last)
                high_60d = float(row_t.high_60d or c_last)
                high_252d = float(row_t.high_252d or high_60d)
                c_5d = float(row_t.close_5d_ago or c_last)
                hv_20d_raw = row_t.hv_20d
                hv_20d_val = round(float(hv_20d_raw), 1) if (hv_20d_raw is not None and np.isfinite(hv_20d_raw) and float(hv_20d_raw) > 0.5) else None

                is_stage2 = (c_last > s50_last) and (s50_last > s200_last)
                dist_to_60d = ((high_60d - c_last) / high_60d) * 100.0 if high_60d > 0 else 0.0
                drawdown_252d = ((high_252d - c_last) / high_252d) * 100.0 if high_252d > 0 else 0.0
                ret_5d = ((c_last - c_5d) / c_5d) * 100.0 if c_5d > 0 else 0.0

                is_sound = (dist_to_60d <= 15.0) and (c_last >= s20_last * 0.98)
                is_oversold_drawdown = drawdown_252d >= 25.0
                is_reclaiming_support = (c_last >= s20_last * 0.98) or (ret_5d >= 3.0)
                is_tech_bottoming = (not is_stage2) and is_oversold_drawdown and is_reclaiming_support

                raw_hv_list = row_t.hv20_252d_list
                hv_list_py = [float(v) for v in raw_hv_list if v is not None] if raw_hv_list is not None else []
                tech_map[sym_t] = {
                    "is_stage2": bool(is_stage2),
                    "is_sound_setup": bool(is_stage2 and is_sound),
                    "dist_to_60d_high": round(dist_to_60d, 1),
                    "drawdown_252d": round(drawdown_252d, 1),
                    "ret_5d": round(ret_5d, 1),
                    "is_tech_bottoming": bool(is_tech_bottoming),
                    "real_close": float(round(c_last, 2)),
                    "sma20": float(round(s20_last, 2)),
                    "sma50": float(round(s50_last, 2)),
                    "sma200": float(round(s200_last, 2)),
                    "hv_20d": hv_20d_val,
                    "hv20_252d": hv_list_py,
                }

            # 2. Historical 1-3 Week Sector Bottom-Fisher Cohort Progression Query
            if not df_opt_cands.empty:
                q_bf = f"""
                WITH ohlcv_win AS (
                    SELECT 
                        UPPER(Ticker) AS sym,
                        strftime(CAST(Date AS DATE), '%Y-%m-%d') AS d_str,
                        Close,
                        High,
                        Low,
                        AVG(Close) OVER (PARTITION BY Ticker ORDER BY Date ROWS BETWEEN 19 PRECEDING AND CURRENT ROW) AS sma20,
                        AVG(Close) OVER (PARTITION BY Ticker ORDER BY Date ROWS BETWEEN 49 PRECEDING AND CURRENT ROW) AS sma50,
                        AVG(Close) OVER (PARTITION BY Ticker ORDER BY Date ROWS BETWEEN 199 PRECEDING AND CURRENT ROW) AS sma200,
                        MAX(High) OVER (PARTITION BY Ticker ORDER BY Date ROWS BETWEEN 251 PRECEDING AND CURRENT ROW) AS high_252d,
                        MIN(Low) OVER (PARTITION BY Ticker ORDER BY Date ROWS BETWEEN 10 PRECEDING AND CURRENT ROW) AS low_10d,
                        LAG(Close, 4) OVER (PARTITION BY Ticker ORDER BY Date) AS close_5d_ago,
                        LEAD(Close, 5) OVER (PARTITION BY Ticker ORDER BY Date) AS close_plus_5d,
                        LEAD(Close, 10) OVER (PARTITION BY Ticker ORDER BY Date) AS close_plus_10d,
                        LEAD(Close, 15) OVER (PARTITION BY Ticker ORDER BY Date) AS close_plus_15d,
                        MAX(High) OVER (PARTITION BY Ticker ORDER BY Date ROWS BETWEEN 1 FOLLOWING AND 21 FOLLOWING) AS fwd_max_high,
                        MIN(Low) OVER (PARTITION BY Ticker ORDER BY Date ROWS BETWEEN 1 FOLLOWING AND 21 FOLLOWING) AS fwd_min_low,
                        COUNT(Close) OVER (PARTITION BY Ticker ORDER BY Date ROWS BETWEEN 1 FOLLOWING AND UNBOUNDED FOLLOWING) AS bars_since_signal,
                        COUNT(Close) OVER (PARTITION BY Ticker ORDER BY Date ROWS BETWEEN 59 PRECEDING AND CURRENT ROW) AS hist_bars
                    FROM '{lakehouse_path}'
                    WHERE Date >= CURRENT_DATE - INTERVAL 360 DAY
                )
                SELECT 
                    o.date AS signal_date,
                    o.ticker,
                    w.Close AS signal_price,
                    w.sma20 AS sig_sma20,
                    w.sma50 AS sig_sma50,
                    w.sma200 AS sig_sma200,
                    w.high_252d,
                    w.low_10d AS sig_pivot_low,
                    w.close_plus_5d,
                    w.close_plus_10d,
                    w.close_plus_15d,
                    w.fwd_max_high,
                    w.fwd_min_low,
                    w.bars_since_signal,
                    o.sig_vol,
                    o.sig_call_pct,
                    o.sig_pcr_vol,
                    o.sig_call_oi,
                    o.sig_total_oi
                FROM opt_cands_tbl o
                JOIN ohlcv_win w ON o.ticker = w.sym AND o.date = w.d_str
                WHERE w.hist_bars >= 60
                  AND NOT (w.Close > w.sma50 AND w.sma50 > w.sma200)
                  AND ((w.high_252d - w.Close) / NULLIF(w.high_252d, 0)) * 100.0 >= 25.0
                  AND (w.Close >= w.sma20 * 0.98 OR ((w.Close - w.close_5d_ago) / NULLIF(w.close_5d_ago, 0)) * 100.0 >= 3.0)
                ORDER BY o.ticker, o.date ASC
                """
                df_bf = con_l.execute(q_bf).df()

                for sym_bf, grp_bf in df_bf.groupby("ticker"):
                    repeat_cnt = int(len(grp_bf))
                    # Prefer earliest signal in the 1-3 week (5..21 trading days) window; fallback to 1..4d or >21d
                    in_1_3w = grp_bf[grp_bf["bars_since_signal"].between(5, 21)]
                    if not in_1_3w.empty:
                        anchor_row = in_1_3w.iloc[0]
                        is_1_3w_cohort = True
                    else:
                        in_recent = grp_bf[grp_bf["bars_since_signal"].between(1, 4)]
                        if not in_recent.empty:
                            anchor_row = in_recent.iloc[0]
                        else:
                            anchor_row = grp_bf.iloc[0]
                        is_1_3w_cohort = False

                    t_curr = tech_map.get(sym_bf, {})
                    curr_c = float(t_curr.get("real_close") or anchor_row["signal_price"] or 0.0)
                    curr_s20 = float(t_curr.get("sma20") or curr_c)
                    curr_s50 = float(t_curr.get("sma50") or curr_c)
                    curr_s200 = float(t_curr.get("sma200") or curr_c)

                    sig_p = float(anchor_row["signal_price"] or curr_c or 1.0)
                    sig_low = float(anchor_row["sig_pivot_low"] or (sig_p * 0.94))
                    bars_ago = int(anchor_row["bars_since_signal"] or 0)

                    ret_now = round(((curr_c - sig_p) / max(sig_p, 0.01)) * 100.0, 2)
                    c_p5 = anchor_row["close_plus_5d"]
                    c_p10 = anchor_row["close_plus_10d"]
                    c_p15 = anchor_row["close_plus_15d"]

                    ret_1w = round(((float(c_p5) - sig_p) / max(sig_p, 0.01)) * 100.0, 2) if pd.notna(c_p5) else (ret_now if bars_ago >= 3 else None)
                    ret_2w = round(((float(c_p10) - sig_p) / max(sig_p, 0.01)) * 100.0, 2) if pd.notna(c_p10) else (ret_now if bars_ago >= 8 else None)
                    ret_3w = round(((float(c_p15) - sig_p) / max(sig_p, 0.01)) * 100.0, 2) if pd.notna(c_p15) else (ret_now if bars_ago >= 13 else None)

                    fwd_hi = float(anchor_row["fwd_max_high"]) if pd.notna(anchor_row["fwd_max_high"]) else max(sig_p, curr_c)
                    fwd_lo = float(anchor_row["fwd_min_low"]) if pd.notna(anchor_row["fwd_min_low"]) else min(sig_p, curr_c)
                    max_gain_pct = round(max(0.0, ((max(fwd_hi, curr_c) - sig_p) / max(sig_p, 0.01)) * 100.0), 2)
                    max_dd_pct = round(min(0.0, ((min(fwd_lo, curr_c) - sig_p) / max(sig_p, 0.01)) * 100.0), 2)

                    dist_to_sma50_pct = round(((curr_c - curr_s50) / max(curr_s50, 0.01)) * 100.0, 1)
                    dist_to_sma200_pct = round(((curr_c - curr_s200) / max(curr_s200, 0.01)) * 100.0, 1)

                    if bars_ago >= 15:
                        week_bucket = "3W_AGO"
                        week_label = f"3W Ago ({bars_ago}d)"
                    elif bars_ago >= 10:
                        week_bucket = "2W_AGO"
                        week_label = f"2W Ago ({bars_ago}d)"
                    elif bars_ago >= 5:
                        week_bucket = "1W_AGO"
                        week_label = f"1W Ago ({bars_ago}d)"
                    else:
                        week_bucket = "NEW_THIS_WEEK"
                        week_label = f"New ({bars_ago}d)" if bars_ago > 0 else "Today (0d)"

                    # Classify 1-3 Week Post-Signal Stage Progression Outcome
                    if curr_c > curr_s50 and curr_c > curr_s200 and (curr_s50 > curr_s200 or curr_s20 >= curr_s50):
                        outcome_key = "STAGE2_GRADUATED"
                        outcome_badge = "🚀 Graduated to Stage 2"
                        outcome_stage = "Stage 2 Uptrend (>50 & 200 SMA)"
                        outcome_color = "#10b981"
                        outcome_desc = f"Full Stage 2 graduation: Cleared both 50-SMA (${curr_s50:.2f}) & 200-SMA (${curr_s200:.2f}) ({ret_now:+.1f}% since signal)."
                    elif curr_c > curr_s50 and curr_c >= curr_s20 * 0.99 and ret_now > 0.0:
                        outcome_key = "STAGE2A_BREAKOUT"
                        outcome_badge = "🟢 Stage 2A (>50-SMA)"
                        outcome_stage = "Stage 2A Recovery (>50-SMA)"
                        outcome_color = "#34d399"
                        outcome_desc = f"Early Stage 2A breakout: Reclaimed 50-SMA (${curr_s50:.2f}) & 20-SMA (${curr_s20:.2f}) with {ret_now:+.1f}% gain; next hurdle 200-SMA (${curr_s200:.2f})."
                    elif curr_c >= curr_s20 * 0.99 and ret_now >= 1.5:
                        outcome_key = "STAGE1B_ADVANCING"
                        outcome_badge = "📈 Stage 1B Advancing"
                        outcome_stage = "Stage 1B Markup"
                        outcome_color = "#38bdf8"
                        outcome_desc = f"Advancing off bottom ({ret_now:+.1f}%), holding above 20-SMA (${curr_s20:.2f}) and marching toward 50-SMA (${curr_s50:.2f})."
                    elif curr_c >= sig_low * 0.985 and ret_now > -5.0:
                        outcome_key = "BASE_DIGESTION"
                        outcome_badge = "⏳ Stage 1 Base Retest"
                        outcome_stage = "Stage 1 Base"
                        outcome_color = "#f59e0b"
                        outcome_desc = f"Constructive base digestion ({ret_now:+.1f}%) near 20-SMA (${curr_s20:.2f}), holding above pivot low (${sig_low:.2f})."
                    else:
                        outcome_key = "FAILED_BREAKDOWN"
                        outcome_badge = "❌ Failed (Stage 4)"
                        outcome_stage = "Stage 4 Breakdown"
                        outcome_color = "#ef4444"
                        outcome_desc = f"Turnaround failed ({ret_now:+.1f}%): Lost 20-SMA (${curr_s20:.2f}) / undercut support (${sig_low:.2f}), resuming Stage 4 decline."

                    bf_progression_map[sym_bf] = {
                        "has_1_3w_signal": bool(is_1_3w_cohort),
                        "first_signal_date": str(anchor_row["signal_date"]),
                        "bars_since_signal": bars_ago,
                        "week_bucket": week_bucket,
                        "week_label": week_label,
                        "signal_price": round(sig_p, 2),
                        "sig_pivot_low": round(sig_low, 2),
                        "sig_call_pct": round(float(anchor_row["sig_call_pct"] or 50.0), 1),
                        "sig_vol": int(anchor_row["sig_vol"] or 0),
                        "sig_call_oi": float(anchor_row["sig_call_oi"] or 0.0),
                        "repeat_signals": repeat_cnt,
                        "ret_1w_pct": ret_1w,
                        "ret_2w_pct": ret_2w,
                        "ret_3w_pct": ret_3w,
                        "ret_since_signal_pct": ret_now,
                        "max_gain_pct": max_gain_pct,
                        "max_dd_pct": max_dd_pct,
                        "curr_sma20": round(curr_s20, 2),
                        "curr_sma50": round(curr_s50, 2),
                        "curr_sma200": round(curr_s200, 2),
                        "dist_to_sma50_pct": dist_to_sma50_pct,
                        "dist_to_sma200_pct": dist_to_sma200_pct,
                        "outcome_key": outcome_key,
                        "outcome_badge": outcome_badge,
                        "outcome_stage": outcome_stage,
                        "outcome_color": outcome_color,
                        "outcome_desc": outcome_desc
                    }

            con_l.close()
            if tech_map:
                _TECH_PARQUET_CACHE = {
                    "key": eod_cache_key,
                    "tech_map": tech_map,
                    "bf_progression_map": bf_progression_map,
                }
        except Exception as e:
            print(f"Technical cross-reference warning: {e}")

    earnings_map = _load_upcoming_earnings_map(latest_date)
    import sys as _sys_ev
    _backend_dir_ev = os.path.dirname(os.path.abspath(__file__))
    if _backend_dir_ev not in _sys_ev.path:
        _sys_ev.path.insert(0, _backend_dir_ev)
    from options_terminal_engine import is_etf_symbol, load_event_vrp_proof, sanitize_json
    from vanna_rally_calibrator import load_vanna_rally_calibration, score_vanna_rally_single

    vanna_cal = load_vanna_rally_calibration()
    vanna_params = vanna_cal.get("deployed_params") or {}

    try:
        from backend.options_upgrade_engine import (
            load_sector_map,
            load_theme_map,
            load_cross_engine_confluence_map,
            load_rth_live_overlay,
            load_options_unified_calibration,
            compute_whale_stickiness,
            compute_post_flow_ledger,
            evaluate_ticker_confluence,
            build_sector_flow_summary,
            build_theme_flow_summary,
            build_money_flow_commentary,
        )
    except Exception:
        from options_upgrade_engine import (
            load_sector_map,
            load_theme_map,
            load_cross_engine_confluence_map,
            load_rth_live_overlay,
            load_options_unified_calibration,
            compute_whale_stickiness,
            compute_post_flow_ledger,
            evaluate_ticker_confluence,
            build_sector_flow_summary,
            build_theme_flow_summary,
            build_money_flow_commentary,
        )

    sector_map = load_sector_map()
    theme_map = load_theme_map()
    conf_map = load_cross_engine_confluence_map()
    rth_overlay_doc = load_rth_live_overlay()
    rth_by_tk = rth_overlay_doc.get("by_ticker") or {}
    unified_cal = load_options_unified_calibration()
    if _LEDGER_CACHE.get("key") == eod_cache_key and _LEDGER_CACHE.get("ledger") is not None:
        ledger_full = _LEDGER_CACHE["ledger"]
    else:
        ledger_full = compute_post_flow_ledger(by_ticker, LAKEHOUSE_PARQUET_PATH)
        _LEDGER_CACHE = {
            "key": eod_cache_key,
            "ledger": ledger_full,
        }
    per_tk_track_record = ledger_full.get("per_ticker_track_record") or {}

    results = []

    for ticker, history in by_ticker.items():
        if not history:
            continue

        # Sanitize historical skew_25d gaps (forward-fill / backfill)
        last_valid_sk = None
        valid_sks = [h["skew_25d"] for h in history if h.get("skew_25d") not in (0.0, None)]
        fallback_sk = float(np.median(valid_sks)) if valid_sks else None
        for h in history:
            sk = h.get("skew_25d")
            if sk is None or sk == 0.0:
                if last_valid_sk is not None:
                    h["skew_25d"] = last_valid_sk
                elif fallback_sk is not None:
                    h["skew_25d"] = fallback_sk
                else:
                    h["skew_25d"] = round((h["atm_iv_30d"] or 0.35) * 0.075 * 100.0, 2)
            else:
                last_valid_sk = sk

        today_row = history[-1]
        # Only include if today's date matches latest available or active
        N = len(history)

        tech_info = tech_map.get(ticker.upper(), {})

        # Historical metrics + Live RTH Overlay (merged BEFORE liquidity filter)
        rth_live = rth_by_tk.get(ticker.upper())
        is_live_rth = bool(rth_live)
        curr_oi = today_row["total_oi"]
        curr_call_oi = today_row["total_call_oi"]
        curr_put_oi = today_row["total_put_oi"]
        curr_vol = today_row["total_vol"]
        if rth_live and float(rth_live.get("total_vol") or 0.0) > 0:
            curr_vol = float(rth_live["total_vol"])

        # Skip illiquid option chains (OI < 1,000 or Volume < 1,000)
        if float(curr_oi or 0.0) < 1000.0 or float(curr_vol or 0.0) < 1000.0:
            continue
        curr_iv = today_row["atm_iv_30d"]
        if rth_live and float(rth_live.get("atm_iv_30d") or 0.0) > 0:
            curr_iv = float(rth_live["atm_iv_30d"])
        curr_skew = today_row["skew_25d"]
        curr_pcr_vol = today_row["pcr_vol"]
        call_vol_pct = today_row["call_vol_pct"]
        if rth_live and rth_live.get("call_vol_pct") is not None:
            call_vol_pct = round(float(rth_live["call_vol_pct"]), 1)
            curr_pcr_vol = round((100.0 - call_vol_pct) / max(call_vol_pct, 1.0), 2)
        if rth_live and float(rth_live.get("spot_price") or 0.0) > 0:
            spot_price = round(float(rth_live["spot_price"]), 2)
        else:
            spot_price = tech_info.get("real_close") or today_row["spot_price"]
        live_day_change_pct = rth_live.get("day_change_pct") if (rth_live and rth_live.get("day_change_pct") is not None) else None
        if live_day_change_pct is None and N >= 2:
            prev_spot = float(history[-2].get("spot_price") or 0.0)
            if prev_spot > 0 and float(spot_price or 0.0) > 0:
                live_day_change_pct = round(((float(spot_price) - prev_spot) / prev_spot) * 100.0, 2)
        # 5-day Call% baseline & today's intraday shift vs baseline
        prior_c_pcts = [float(h.get("call_vol_pct") or 50.0) for h in history[:-1][-5:] if float(h.get("total_vol") or 0.0) > 0]
        avg_call_pct_5d = round(float(np.mean(prior_c_pcts)), 1) if prior_c_pcts else round(float(call_vol_pct or 50.0), 1)
        call_vol_pct_delta_5d = round(float(call_vol_pct or 50.0) - avg_call_pct_5d, 1)
        
        # 1. OI Trend (1D, 5D, 30D)
        oi_chg_1d = 0.0
        oi_chg_1d_pct = 0.0
        if N >= 2:
            prev_row = history[-2]
            oi_chg_1d = curr_oi - prev_row["total_oi"]
            oi_chg_1d_pct = round((oi_chg_1d / max(prev_row["total_oi"], 1.0)) * 100, 2)
            
        oi_chg_5d = 0.0
        oi_chg_5d_pct = 0.0
        call_oi_chg_5d = 0.0
        put_oi_chg_5d = 0.0
        if N >= 5:
            r_5d = history[-5]
            oi_chg_5d = curr_oi - r_5d["total_oi"]
            oi_chg_5d_pct = round((oi_chg_5d / max(r_5d["total_oi"], 1.0)) * 100, 2)
            call_oi_chg_5d = curr_call_oi - r_5d["total_call_oi"]
            put_oi_chg_5d = curr_put_oi - r_5d["total_put_oi"]
        else:
            oi_chg_5d = oi_chg_1d
            oi_chg_5d_pct = oi_chg_1d_pct
            call_oi_chg_5d = curr_call_oi - history[0]["total_call_oi"]
            put_oi_chg_5d = curr_put_oi - history[0]["total_put_oi"]
            
        net_call_acc_5d = round(call_oi_chg_5d - put_oi_chg_5d, 0)
        
        # 30D OI Sparkline points
        oi_sparkline = [round(h["total_oi"], 0) for h in history[-30:]]
        
        # 2. Unusual Volume vs 20-Day Baseline
        vol_history = [h["total_vol"] for h in history[:-1][-20:]] if N > 1 else [curr_vol]
        avg_vol_20d = float(np.mean(vol_history)) if vol_history else curr_vol
        vol_ratio = round(curr_vol / max(avg_vol_20d, 100.0), 2)
        
        # 3. Volatility Trend, Empirical IVR/IVP & 52-Week Hybrid Regime IVR/IVP
        iv_history = [h["atm_iv_30d"] for h in history[-30:]]
        all_iv_hist_pct = [round(h["atm_iv_30d"] * 100.0, 2) for h in history if (h.get("atm_iv_30d") or 0) > 0.01]
        iv_52w_info = _compute_52w_iv_rank_and_percentile(
            curr_iv_pct=round(curr_iv * 100.0, 1),
            iv_history_pct=all_iv_hist_pct,
            hv20_252d=tech_info.get("hv20_252d"),
        )
        iv_rank = iv_52w_info["iv_rank_52w"]
        iv_percentile = iv_52w_info["iv_percentile_52w"]
        
        # 5-day IV Change
        iv_5d_ago = history[-5]["atm_iv_30d"] if N >= 5 else history[0]["atm_iv_30d"]
        iv_chg_5d = round(curr_iv - iv_5d_ago, 4)
        iv_chg_5d_pts = round(iv_chg_5d * 100.0, 1)
        iv_sparkline = [round(h["atm_iv_30d"] * 100, 1) for h in history[-30:]]

        # 3b. Event Volatility / Term-Kink Decomposition & Clean VRP (Causal, Zero-Lookahead)
        curr_iv_pct = round(curr_iv * 100.0, 1)
        hv_20d_val = tech_info.get("hv_20d")
        prior_iv_pcts = [round(h["atm_iv_30d"] * 100.0, 2) for h in history[:-1][-15:] if (h.get("atm_iv_30d") or 0) > 0.02]
        iv_med_20d = round(float(np.median(prior_iv_pcts)), 1) if len(prior_iv_pcts) >= 5 else None
        iv_ratio_med = round(curr_iv_pct / iv_med_20d, 2) if (iv_med_20d is not None and iv_med_20d >= 5.0) else 1.0

        earn_info = earnings_map.get(ticker.upper(), {})
        earnings_days = earn_info.get("earnings_days")
        earnings_date = earn_info.get("earnings_date")
        earnings_imminent = bool(earnings_days is not None and 0 <= earnings_days <= 14 and not is_etf_symbol(ticker))

        raw_vrp = round(curr_iv_pct - hv_20d_val, 1) if (hv_20d_val is not None and hv_20d_val > 0.5) else None
        hist_kink_flag = bool(
            (iv_ratio_med >= 1.25 and iv_chg_5d_pts >= 5.0)
            or (iv_ratio_med >= 1.35)
        )
        event_kink_flag = bool(
            hist_kink_flag
            or (earnings_imminent and raw_vrp is not None and raw_vrp >= 8.0 and (iv_chg_5d_pts >= 3.0 or iv_ratio_med >= 1.12))
        )
        if event_kink_flag:
            if iv_med_20d is not None:
                clean_anchor = max(iv_med_20d, (hv_20d_val * 0.90) if hv_20d_val is not None else iv_med_20d)
            elif hv_20d_val is not None:
                clean_anchor = hv_20d_val + 3.0
            else:
                clean_anchor = curr_iv_pct * 0.85
            clean_iv = round(max(5.0, min(curr_iv_pct, clean_anchor)), 1)
        else:
            clean_iv = curr_iv_pct

        event_kink_pts = round(max(0.0, curr_iv_pct - clean_iv), 1)
        clean_vrp = round(clean_iv - hv_20d_val, 1) if (hv_20d_val is not None and hv_20d_val > 0.5) else None

        if event_kink_flag and event_kink_pts > 0.5:
            t_ev = (max(1, int(earnings_days)) if (earnings_imminent and earnings_days is not None) else 14) / 365.0
            v_ev_sq = max(0.0, ((curr_iv_pct / 100.0) ** 2 - (clean_iv / 100.0) ** 2) * t_ev)
            implied_event_move_pct = round(float(np.sqrt(v_ev_sq) * 100.0), 1)
        else:
            implied_event_move_pct = 0.0

        if event_kink_flag and ((raw_vrp is not None and raw_vrp >= 8.0) or (earnings_imminent and event_kink_pts >= 3.0) or event_kink_pts >= 8.0):
            event_vol_regime = "EVENT_KINK"
            event_vol_badge = f"⚡ KINK +{event_kink_pts:.0f}pt" + (f" (~±{implied_event_move_pct:.1f}%)" if implied_event_move_pct >= 1.0 else "")
            event_vol_color = "#f43f5e"
        elif (not event_kink_flag) and iv_chg_5d_pts <= -10.0 and (raw_vrp is None or raw_vrp < 6.0):
            event_vol_regime = "POST_CRUSH_BUY"
            event_vol_badge = "🔄 POST-CRUSH"
            event_vol_color = "#38bdf8"
        elif (not event_kink_flag) and clean_vrp is not None and clean_vrp >= 8.0:
            event_vol_regime = "CLEAN_RICH_SELL"
            event_vol_badge = "💰 CLEAN RICH"
            event_vol_color = "#f59e0b"
        elif (not event_kink_flag) and clean_vrp is not None and clean_vrp <= -4.0:
            event_vol_regime = "CLEAN_CHEAP_BUY"
            event_vol_badge = "🎯 CLEAN CHEAP"
            event_vol_color = "#10b981"
        else:
            event_vol_regime = "FAIR_VOL"
            event_vol_badge = "⚖️ FAIR VOL"
            event_vol_color = "#94a3b8"
        
        # 4. Skew Rank (25-Delta Put vs Call Skew)
        skew_history = [h["skew_25d"] for h in history[-30:]]
        skew_min = min(skew_history) if skew_history else curr_skew
        skew_max = max(skew_history) if skew_history else curr_skew
        
        if (skew_max - skew_min) > 0.2:
            skew_rank = round(((curr_skew - skew_min) / (skew_max - skew_min)) * 100, 1)
        else:
            skew_rank = 50.0
        skew_rank = max(0.0, min(100.0, skew_rank))

        # 4b. Vanna-Fueled Rally Scanner (Calibrated 4-Pillar Fuel + OOS Walk-Forward Rules)
        prior_put_oi_5d = history[-5]["total_put_oi"] if N >= 5 else history[0]["total_put_oi"]
        put_oi_chg_5d_pct = round(((curr_put_oi - prior_put_oi_5d) / max(prior_put_oi_5d, 10.0)) * 100.0, 2)
        iv_pct_10d = [round(h["atm_iv_30d"] * 100.0, 2) for h in history[-10:]]
        iv_pct_15d = [round(h["atm_iv_30d"] * 100.0, 2) for h in history[-15:]]
        iv_max_10d = max(iv_pct_10d) if iv_pct_10d else curr_iv_pct
        iv_min_15d = min(iv_pct_15d) if iv_pct_15d else curr_iv_pct
        skew_10d = [h["skew_25d"] for h in history[-10:]]
        skew_15d = [h["skew_25d"] for h in history[-15:]]
        skew_max_10d = max(skew_10d) if skew_10d else curr_skew
        skew_min_15d = min(skew_15d) if skew_15d else curr_skew
        ret_5d_val = float(tech_info.get("ret_5d") or 0.0)
        sma20_val = float(tech_info.get("sma20") or 0.0)
        above_sma20_flag = bool(spot_price >= sma20_val) if (sma20_val > 0 and spot_price) else False

        vanna_res = score_vanna_rally_single(
            curr_iv_pct=curr_iv_pct,
            hv_20d=hv_20d_val,
            iv_max_10d=iv_max_10d,
            iv_min_15d=iv_min_15d,
            iv_chg_5d_pts=iv_chg_5d_pts,
            curr_skew=curr_skew,
            skew_max_10d=skew_max_10d,
            skew_min_15d=skew_min_15d,
            net_gex=float(today_row.get("net_gex", 0.0) or 0.0),
            put_oi_chg_5d_pct=put_oi_chg_5d_pct,
            ret_5d=ret_5d_val,
            above_sma20=above_sma20_flag,
            call_vol_pct=float(call_vol_pct or 50.0),
            total_vol=float(curr_vol or 0.0),
            event_kink_flag=event_kink_flag,
            params=vanna_params,
        )
        
        # 5. Top Unusual Sweep / Contract Flag
        unusual_contracts = today_row.get("unusual_contracts", [])
        top_unusual_contract = unusual_contracts[0] if unusual_contracts else None
        has_whale_sweep = any(c.get("vol_oi_ratio", 0) >= 2.0 and c.get("volume", 0) >= 1000 for c in unusual_contracts)
        
        # 6. Technical Setup Confluence & Institutional Archetype Classification
        tech_info = tech_map.get(ticker.upper(), {"is_stage2": False, "is_sound_setup": False, "dist_to_60d_high": 0.0, "drawdown_252d": 0.0, "is_tech_bottoming": False})
        is_sound_setup = tech_info.get("is_sound_setup", False)
        is_stage2 = tech_info.get("is_stage2", False)
        is_tech_bottoming = tech_info.get("is_tech_bottoming", False)
        drawdown_252d = tech_info.get("drawdown_252d", 0.0)

        is_clean_bullish = bool(is_sound_setup and call_vol_pct >= 60.0 and curr_vol >= 300)
        is_bottom_fisher = bool(
            is_tech_bottoming
            and (call_vol_pct >= 55.0 or curr_pcr_vol <= 0.85)
            and curr_vol >= 150
        )

        curr_gex = today_row.get("net_gex", 0.0)
        is_tailwind = bool(call_vol_pct >= 60.0 and vol_ratio >= 1.2 and (curr_gex >= 0 or (today_row.get("spot_price") and abs(today_row.get("spot_price", 0) - today_row.get("max_pain", 0)) < 10)))
        is_vol_squeeze = bool(iv_rank >= 75 and iv_chg_5d > 0 and curr_vol >= 50)
        is_call_acc = bool(net_call_acc_5d > 500 and call_vol_pct >= 58 and oi_chg_5d_pct > 0.5)
        is_put_hedge = bool(put_oi_chg_5d > call_oi_chg_5d and skew_rank >= 70 and curr_pcr_vol >= 1.05)
        is_vol_crush = bool(iv_rank <= 25 and iv_chg_5d < -0.01)
        is_bull_bias = bool(call_vol_pct >= 65 and oi_chg_5d_pct > 0)
        is_bear_bias = bool(curr_pcr_vol >= 1.3)

        # Evaluate pure Options Flow Signal (never hidden by Technical Confluence Archetypes)
        flow_signal = "NEUTRAL"
        flow_signal_badge = "⚖️ Neutral Rebalancing"
        flow_signal_desc = "Normal options flow and delta distribution."
        flow_signal_color = "#94a3b8"
        flow_priority = 5

        if is_tailwind:
            flow_signal = "OPTIONS_TAILWIND"
            flow_signal_badge = "🚀 Options Tailwind"
            flow_signal_desc = "Intraday buying pressure backed by strong call volume dominance and positive dealer delta alignment."
            flow_signal_color = "#00E676"
            flow_priority = 1
        elif is_vol_squeeze:
            flow_signal = "VOL_SQUEEZE"
            flow_signal_badge = "💥 Vol Squeeze / Expansion"
            flow_signal_desc = "Implied volatility exploding to 30-day highs alongside elevated options activity."
            flow_signal_color = "#a855f7"
            flow_priority = 1
        elif has_whale_sweep:
            flow_signal = "WHALE_SWEEPS"
            flow_signal_badge = "🐋 Whale Sweeps"
            flow_signal_desc = "Block institutional orders aggressively exceeding existing open interest."
            flow_signal_color = "#f59e0b"
            flow_priority = 1
        elif is_call_acc:
            flow_signal = "CALL_ACCUMULATION"
            flow_signal_badge = "🚀 Call Accumulation"
            flow_signal_desc = "Persistent multi-session call OI accumulation with expanding open interest."
            flow_signal_color = "#10b981"
            flow_priority = 2
        elif is_put_hedge:
            flow_signal = "PUT_HEDGING"
            flow_signal_badge = "🛡️ Institutional Put Hedge"
            flow_signal_desc = "Spike in put open interest and elevated 25-delta downside crash protection skew."
            flow_signal_color = "#ef4444"
            flow_priority = 2
        elif is_vol_crush:
            flow_signal = "VOL_CRUSH"
            flow_signal_badge = "📉 Vol Crush / Decay"
            flow_signal_desc = "IV compressed near 30-day lows, optimal premium harvesting or cheap debit buying."
            flow_signal_color = "#38bdf8"
            flow_priority = 3
        elif is_bull_bias:
            flow_signal = "BULLISH_BIAS"
            flow_signal_badge = "📈 Bullish Call Dominance"
            flow_signal_desc = "Call volume outstripping puts with positive net OI expansion."
            flow_signal_color = "#06b6d4"
            flow_priority = 3
        elif is_bear_bias:
            flow_signal = "BEARISH_BIAS"
            flow_signal_badge = "📉 Bearish Put Flow"
            flow_signal_desc = "Put volume heavily favored over calls."
            flow_signal_color = "#f43f5e"
            flow_priority = 4

        # Build complete list of all active signals & badges for multi-signal visibility
        active_signals = []
        signal_tags = []
        if is_clean_bullish:
            active_signals.append("CLEAN_BULLISH_SETUPS")
            signal_tags.append({"id": "CLEAN_BULLISH_SETUPS", "badge": "🎯 Clean Bullish Setup", "color": "#10b981", "desc": "High-conviction bullish call flow aligned with Stage 2 uptrend & sound base structure."})
        if is_bottom_fisher:
            active_signals.append("BOTTOM_FISHER")
            signal_tags.append({"id": "BOTTOM_FISHER", "badge": "🎣 Sector Bottom-Fisher", "color": "#38bdf8", "desc": "Oversold equity down >25% reclaiming support alongside bullish call flow accumulation."})
        if is_tailwind:
            active_signals.append("OPTIONS_TAILWIND")
            signal_tags.append({"id": "OPTIONS_TAILWIND", "badge": "🚀 Options Tailwind", "color": "#00E676", "desc": "Intraday buying pressure backed by strong call volume dominance and positive dealer delta alignment."})
        if is_vol_squeeze:
            active_signals.append("VOL_SQUEEZE")
            signal_tags.append({"id": "VOL_SQUEEZE", "badge": "💥 Vol Squeeze", "color": "#a855f7", "desc": "Implied volatility exploding to 30-day highs alongside elevated options activity."})
        if has_whale_sweep:
            active_signals.append("WHALE_SWEEPS")
            signal_tags.append({"id": "WHALE_SWEEPS", "badge": "🐋 Whale Sweeps", "color": "#f59e0b", "desc": "Block institutional orders aggressively exceeding existing open interest."})
        if is_call_acc:
            active_signals.append("CALL_ACCUMULATION")
            signal_tags.append({"id": "CALL_ACCUMULATION", "badge": "🚀 Call Accumulation", "color": "#10b981", "desc": "Persistent multi-session call OI accumulation with expanding open interest."})
        if is_put_hedge:
            active_signals.append("PUT_HEDGING")
            signal_tags.append({"id": "PUT_HEDGING", "badge": "🛡️ Put Hedge", "color": "#ef4444", "desc": "Spike in put open interest and elevated 25-delta downside crash protection skew."})
        if is_vol_crush:
            active_signals.append("VOL_CRUSH")
            signal_tags.append({"id": "VOL_CRUSH", "badge": "📉 Vol Crush / Decay", "color": "#38bdf8", "desc": "IV compressed near 30-day lows, optimal premium harvesting or cheap debit buying."})
        if is_bull_bias:
            active_signals.append("BULLISH_BIAS")
            signal_tags.append({"id": "BULLISH_BIAS", "badge": "📈 Call Dominance", "color": "#06b6d4", "desc": "Call volume outstripping puts with positive net OI expansion."})
        if is_bear_bias:
            active_signals.append("BEARISH_BIAS")
            signal_tags.append({"id": "BEARISH_BIAS", "badge": "📉 Bearish Put Flow", "color": "#f43f5e", "desc": "Put volume heavily favored over calls."})
        if event_vol_regime == "EVENT_KINK":
            active_signals.append("EVENT_KINK")
            signal_tags.append({
                "id": "EVENT_KINK",
                "badge": event_vol_badge,
                "color": "#f43f5e",
                "desc": f"Event Volatility Kink (+{event_kink_pts:.1f} vol pts / ~±{implied_event_move_pct:.1f}% implied jump): OOS backtest shows steep 5D IV crush after catalyst — avoid buying naked calls/puts.",
            })
        elif event_vol_regime == "CLEAN_RICH_SELL":
            active_signals.append("CLEAN_RICH_VRP")
        elif event_vol_regime == "CLEAN_CHEAP_BUY":
            active_signals.append("CLEAN_CHEAP_VRP")
        elif event_vol_regime == "POST_CRUSH_BUY":
            active_signals.append("POST_CRUSH_RESET")
            signal_tags.append({
                "id": "POST_CRUSH_RESET",
                "badge": "🔄 Post-Crush Reset",
                "color": "#38bdf8",
                "desc": f"Post-event IV compressed ({iv_chg_5d_pts:+.1f} pts over 5D) without a front kink; OOS backtest shows +16.2% avg 5D IV rebound.",
            })

        vanna_reg = vanna_res["vanna_rally_regime"]
        if vanna_reg == "VANNA_IGNITION":
            active_signals.append("VANNA_RALLY")
            signal_tags.append({
                "id": "VANNA_RALLY",
                "badge": vanna_res["vanna_rally_badge"],
                "color": "#10b981",
                "desc": f"{vanna_res['vanna_rally_desc']} ({vanna_res['vanna_reason_short']})",
            })
        elif vanna_reg == "VANNA_CRUISING":
            active_signals.append("VANNA_CRUISING")
            if vanna_res["vanna_rally_score"] >= 60.0:
                active_signals.append("VANNA_RALLY")
                signal_tags.append({
                    "id": "VANNA_RALLY",
                    "badge": vanna_res["vanna_rally_badge"],
                    "color": "#38bdf8",
                    "desc": f"{vanna_res['vanna_rally_desc']} ({vanna_res['vanna_reason_short']})",
                })
        elif vanna_reg == "VANNA_EXHAUSTED":
            active_signals.append("VANNA_EXHAUSTED")
            signal_tags.append({
                "id": "VANNA_EXHAUSTED",
                "badge": vanna_res["vanna_rally_badge"],
                "color": "#f43f5e",
                "desc": f"{vanna_res['vanna_rally_desc']} ({vanna_res['vanna_reason_short']})",
            })

        if is_clean_bullish:
            signal = "CLEAN_BULLISH_SETUPS"
            signal_badge = "🎯 Clean Bullish Setup"
            signal_desc = "High-conviction bullish call flow aligned with Stage 2 uptrend & sound base structure."
            signal_color = "#10b981"
            priority = 1
        elif is_bottom_fisher:
            signal = "BOTTOM_FISHER"
            signal_badge = "🎣 Sector Bottom-Fisher"
            signal_desc = "Oversold equity down >25% reclaiming support alongside sector turnaround & bullish call flow accumulation."
            signal_color = "#38bdf8"
            priority = 1
        else:
            signal = flow_signal
            signal_badge = flow_signal_badge
            signal_desc = flow_signal_desc
            signal_color = flow_signal_color
            priority = flow_priority

        # 7. Options Flow Impact Calculation (using live RTH net_gex when available)
        live_net_gex_pre = float(rth_live.get("net_gex") if (rth_live and rth_live.get("net_gex") is not None) else today_row.get("net_gex", 0.0))
        flow_res = calculate_flow_impact(
            spot_price=spot_price,
            total_vol=curr_vol,
            call_vol_pct=call_vol_pct,
            vol_ratio=vol_ratio,
            oi_chg_5d_pct=oi_chg_5d_pct,
            unusual_contracts=unusual_contracts,
            has_whale_sweep=has_whale_sweep,
            net_gex=live_net_gex_pre
        )

        bf_prog = bf_progression_map.get(ticker.upper())
        if bf_prog:
            sig_c_oi = float(bf_prog.get("sig_call_oi") or 0.0)
            call_oi_chg_sig_pct = round(((curr_call_oi - sig_c_oi) / max(sig_c_oi, 1.0)) * 100.0, 1) if sig_c_oi > 0 else 0.0
            is_oi_unwinding = bool(call_oi_chg_sig_pct <= -10.0 or oi_chg_5d_pct <= -10.0 or oi_chg_1d_pct <= -10.0)
            if is_oi_unwinding:
                oi_status_badge = f"⚠️ Call OI Unwinding ({call_oi_chg_sig_pct:+.1f}% Since Signal)"
                oi_status_color = "#f59e0b"
                oi_status_desc = (
                    f"Profit-Taking / Rolling Detected: Call OI has contracted {call_oi_chg_sig_pct:+.1f}% since the "
                    f"{bf_prog.get('first_signal_date')} signal (5D OI Δ: {oi_chg_5d_pct:+.1f}%). High call volume reflects position closing/rolling rather than fresh accumulation."
                )
                active_signals.append("CALL_OI_UNWIND")
                insert_idx = 1 if signal_tags else 0
                signal_tags.insert(insert_idx, {
                    "id": "CALL_OI_UNWIND",
                    "key": "CALL_OI_UNWIND",
                    "badge": f"⚠️ Call OI Unwinding ({call_oi_chg_sig_pct:+.1f}% Since Signal)",
                    "color": "#f59e0b",
                    "desc": oi_status_desc
                })
            elif call_oi_chg_sig_pct >= 5.0 or oi_chg_5d_pct >= 2.0:
                oi_status_badge = f"✅ Call OI Expanding ({call_oi_chg_sig_pct:+.1f}% Since Signal)"
                oi_status_color = "#10b981"
                oi_status_desc = f"Sustained Accumulation: Call OI expanded {call_oi_chg_sig_pct:+.1f}% since the {bf_prog.get('first_signal_date')} signal."
            else:
                oi_status_badge = f"⚖️ Call OI Holding ({call_oi_chg_sig_pct:+.1f}% Since Signal)"
                oi_status_color = "#38bdf8"
                oi_status_desc = f"Steady Open Interest: Call OI is {call_oi_chg_sig_pct:+.1f}% since the {bf_prog.get('first_signal_date')} signal."

            bf_prog = {
                **bf_prog,
                "call_oi_chg_since_sig_pct": call_oi_chg_sig_pct,
                "is_oi_unwinding": is_oi_unwinding,
                "oi_status_badge": oi_status_badge,
                "oi_status_color": oi_status_color,
                "oi_status_desc": oi_status_desc
            }

        # 8. Phase 1-3 Upgrades: Live RTH Overlay, Dealer Walls, Term Slope, T+1 Whale Stickiness, Confluence & Executable Ticket
        sym_u = ticker.upper()
        live_spot = float(rth_live.get("spot_price") or spot_price) if rth_live else spot_price
        live_net_gex = float(rth_live.get("net_gex") if (rth_live and rth_live.get("net_gex") is not None) else today_row["net_gex"])
        live_max_pain = float(rth_live.get("max_pain") or today_row["max_pain"]) if rth_live else today_row["max_pain"]

        call_wall = rth_live.get("call_wall") if (rth_live and rth_live.get("call_wall") is not None) else today_row.get("call_wall")
        put_wall = rth_live.get("put_wall") if (rth_live and rth_live.get("put_wall") is not None) else today_row.get("put_wall")
        gamma_flip = rth_live.get("gamma_flip") if (rth_live and rth_live.get("gamma_flip") is not None) else today_row.get("gamma_flip")
        iv_90d = rth_live.get("iv_90d") if (rth_live and rth_live.get("iv_90d") is not None) else today_row.get("iv_90d")
        term_slope = rth_live.get("term_slope") if (rth_live and rth_live.get("term_slope") is not None) else today_row.get("term_slope")
        opex_gex_pct = rth_live.get("opex_gex_pct") if (rth_live and rth_live.get("opex_gex_pct") is not None) else today_row.get("opex_gex_pct")
        best_spread = rth_live.get("best_spread") if (rth_live and rth_live.get("best_spread") is not None) else today_row.get("best_spread")
        walls_source = "LIVE_CHAIN" if (call_wall is not None or put_wall is not None) else "PENDING"

        call_wall_dist_pct = round(((float(call_wall) - live_spot) / max(live_spot, 0.01)) * 100.0, 2) if (call_wall and live_spot > 0) else None
        put_wall_dist_pct = round(((live_spot - float(put_wall)) / max(live_spot, 0.01)) * 100.0, 2) if (put_wall and live_spot > 0) else None
        gamma_flip_dist_pct = round(((live_spot - float(gamma_flip)) / max(live_spot, 0.01)) * 100.0, 2) if (gamma_flip and live_spot > 0) else None

        whale_res = compute_whale_stickiness(history)
        opt_bias = "BULLISH" if (call_vol_pct >= 55.0 or flow_res["net_delta_flow"] > 0) else ("BEARISH" if (call_vol_pct <= 45.0 or flow_res["net_delta_flow"] < 0) else "NEUTRAL")
        conf_res = evaluate_ticker_confluence(sym_u, opt_bias, conf_map)
        real_sector = sector_map.get(sym_u) or today_row.get("sector") or "Other"
        real_theme = theme_map.get(sym_u) or ("Rates, Bonds & Macro ETFs" if real_sector == "Index / ETF" else "Other")

        if put_wall is not None and put_wall_dist_pct is not None and (-1.5 <= put_wall_dist_pct <= 3.5) and live_net_gex >= 0 and call_vol_pct >= 52.0:
            if "PUT_WALL_DEFENSE" not in active_signals:
                active_signals.append("PUT_WALL_DEFENSE")
        if call_wall is not None and call_wall_dist_pct is not None and (-2.0 <= call_wall_dist_pct <= 3.5) and call_vol_pct >= 58.0 and net_call_acc_5d > 0:
            if "CALL_WALL_SQUEEZE" not in active_signals:
                active_signals.append("CALL_WALL_SQUEEZE")
        if opex_gex_pct is not None and opex_gex_pct >= 35.0 and abs(live_net_gex) >= 0.5:
            if "GAMMA_UNCLENCH" not in active_signals:
                active_signals.append("GAMMA_UNCLENCH")
        if term_slope is not None and term_slope >= 1.15:
            if "TERM_BACKWARDATION" not in active_signals:
                active_signals.append("TERM_BACKWARDATION")
        if whale_res["whale_stickiness_status"] == "CONFIRMED_OPEN" or (whale_res["repeat_sweep_days"] >= 2 and whale_res["repeat_sweep_side"] == "CALL"):
            if "WHALE_STICKY" not in active_signals:
                active_signals.append("WHALE_STICKY")
        if conf_res["has_super_confluence"] and flow_res["score"] >= 35.0:
            if "SUPER_CONFLUENCE" not in active_signals:
                active_signals.append("SUPER_CONFLUENCE")
        if isinstance(best_spread, dict) and best_spread.get("liquidity_grade") in ("A", "B"):
            if "LIQUID_TICKET" not in active_signals:
                active_signals.append("LIQUID_TICKET")

        results.append({
            "ticker": ticker,
            "spot_price": round(float(live_spot or spot_price), 2),
            "day_change_pct": live_day_change_pct,
            "signal": signal,
            "signal_badge": signal_badge,
            "signal_desc": signal_desc,
            "signal_color": signal_color,
            "flow_signal": flow_signal,
            "flow_signal_badge": flow_signal_badge,
            "flow_signal_desc": flow_signal_desc,
            "flow_signal_color": flow_signal_color,
            "active_signals": active_signals,
            "signal_tags": signal_tags,
            "priority": priority,
            "flow_impact_score": flow_res["score"],
            "flow_impact_level": flow_res["level"],
            "flow_impact_badge": flow_res["badge"],
            "flow_impact_color": flow_res["color"],
            "notional_flow": flow_res["notional_flow"],
            "net_delta_flow": flow_res["net_delta_flow"],
            "net_delta_contracts": flow_res["net_delta_contracts"],
            "flow_imbalance_ratio": flow_res["imbalance_ratio"],
            "flow_driver": flow_res["driver"],
            "flow_driver_label": flow_res["driver_label"],
            "flow_implication": flow_res["implication"],
            "total_oi": curr_oi,
            "oi_chg_1d": oi_chg_1d,
            "oi_chg_1d_pct": oi_chg_1d_pct,
            "oi_chg_5d": oi_chg_5d,
            "oi_chg_5d_pct": oi_chg_5d_pct,
            "call_oi_chg_5d": call_oi_chg_5d,
            "put_oi_chg_5d": put_oi_chg_5d,
            "net_call_acc_5d": net_call_acc_5d,
            "total_vol": curr_vol,
            "avg_vol_20d": round(avg_vol_20d, 0),
            "vol_ratio": vol_ratio,
            "call_vol_pct": call_vol_pct,
            "avg_call_vol_pct_5d": avg_call_pct_5d,
            "call_vol_pct_delta_5d": call_vol_pct_delta_5d,
            "pcr_vol": curr_pcr_vol,
            "pcr_oi": today_row["pcr_oi"],
            "atm_iv_30d": round(curr_iv * 100, 1),
            "iv_rank": iv_rank,
            "iv_percentile": iv_percentile,
            "iv_rank_52w": iv_52w_info["iv_rank_52w"],
            "iv_percentile_52w": iv_52w_info["iv_percentile_52w"],
            "iv_rank_short": iv_52w_info["iv_rank_short"],
            "iv_percentile_short": iv_52w_info["iv_percentile_short"],
            "iv_52w_low": iv_52w_info["iv_52w_low"],
            "iv_52w_high": iv_52w_info["iv_52w_high"],
            "iv_history_days": iv_52w_info["iv_history_days"],
            "iv_source_mode": iv_52w_info["iv_source_mode"],
            "iv_chg_5d": round(iv_chg_5d * 100, 1),
            "hv_20d": hv_20d_val,
            "iv_med_20d": iv_med_20d,
            "iv_ratio_med": iv_ratio_med,
            "raw_vrp": raw_vrp,
            "clean_iv": clean_iv,
            "clean_vrp": clean_vrp,
            "event_kink_pts": event_kink_pts,
            "implied_event_move_pct": implied_event_move_pct,
            "event_kink_flag": event_kink_flag,
            "event_vol_regime": event_vol_regime,
            "event_vol_badge": event_vol_badge,
            "event_vol_color": event_vol_color,
            "earnings_days": earnings_days,
            "earnings_date": earnings_date,
            "skew_25d": curr_skew,
            "skew_rank": skew_rank,
            "net_gex": live_net_gex,
            "ret_5d": round(ret_5d_val, 2),
            "vanna_fuel_pct": vanna_res["vanna_fuel_pct"],
            "vanna_rally_score": vanna_res["vanna_rally_score"],
            "vanna_rally_regime": vanna_res["vanna_rally_regime"],
            "vanna_rally_badge": vanna_res["vanna_rally_badge"],
            "vanna_rally_color": vanna_res["vanna_rally_color"],
            "vanna_rally_desc": vanna_res["vanna_rally_desc"],
            "vanna_reason_short": vanna_res["vanna_reason_short"],
            "vanna_reasons": vanna_res["vanna_reasons"],
            "vanna_mechanism": vanna_res["vanna_mechanism"],
            "vanna_pillars": vanna_res["vanna_pillars"],
            "max_pain": live_max_pain,
            "top_unusual_contract": top_unusual_contract,
            "unusual_contracts_count": len(unusual_contracts),
            "is_sound_setup": is_sound_setup,
            "is_stage2": is_stage2,
            "is_bottom_fisher": is_bottom_fisher,
            "bf_progression": bf_prog,
            "drawdown_252d": drawdown_252d,
            "sector": real_sector,
            "theme": real_theme,
            "is_live_rth": is_live_rth,
            "walls_source": walls_source,
            "call_wall": call_wall,
            "put_wall": put_wall,
            "gamma_flip": gamma_flip,
            "call_wall_dist_pct": call_wall_dist_pct,
            "put_wall_dist_pct": put_wall_dist_pct,
            "gamma_flip_dist_pct": gamma_flip_dist_pct,
            "iv_90d": round(float(iv_90d) * 100.0, 1) if iv_90d is not None else None,
            "term_slope": term_slope,
            "opex_gex_pct": opex_gex_pct,
            "best_spread": best_spread,
            "whale_stickiness_status": whale_res["whale_stickiness_status"],
            "whale_stickiness_label": whale_res["whale_stickiness_label"],
            "whale_stickiness_pct": whale_res["whale_stickiness_pct"],
            "sticky_contract": whale_res["sticky_contract"],
            "repeat_sweep_days": whale_res["repeat_sweep_days"],
            "repeat_sweep_side": whale_res["repeat_sweep_side"],
            "campaign_stage": whale_res.get("campaign_stage", "NONE"),
            "cumulative_5d_prem": whale_res.get("cumulative_5d_prem", 0.0),
            "oi_trend_str": whale_res.get("oi_trend_str", ""),
            "flow_track_record": per_tk_track_record.get(sym_u),
            "confluence_badges": conf_res["confluence_badges"],
            "confluence_count": conf_res["confluence_count"],
            "confluence_score": conf_res["confluence_score"],
            "has_super_confluence": conf_res["has_super_confluence"],
            "oi_sparkline": oi_sparkline,
            "iv_sparkline": iv_sparkline,
            "history_depth": N
        })
        
    # Sort by priority asc, then vol_ratio desc
    results.sort(key=lambda x: (x["priority"], -x["vol_ratio"], -abs(x["oi_chg_5d_pct"])))
    
    # Calculate market-wide stats
    mkt_tot_vol = sum(r["total_vol"] for r in results)
    mkt_avg_iv_rank = round(np.mean([r["iv_rank"] for r in results]), 1) if results else 50.0
    mkt_avg_pcr = round(np.mean([r["pcr_vol"] for r in results]), 2) if results else 1.0
    mkt_tot_notional = sum(r["notional_flow"] for r in results)
    high_impact_cnt = sum(1 for r in results if r["flow_impact_score"] >= 55.0)
    extreme_impact_cnt = sum(1 for r in results if r["flow_impact_score"] >= 70.0)

    # Calculate Sector Bottom-Fisher 1-3 Week Post-Signal Cohort Scorecard
    bf_1_3w_recs = [r["bf_progression"] for r in results if r.get("bf_progression") and r["bf_progression"].get("has_1_3w_signal")]
    bf_all_recs = [r["bf_progression"] for r in results if r.get("bf_progression")]
    tot_1_3w = len(bf_1_3w_recs)

    def _cnt_out(key):
        return sum(1 for b in bf_1_3w_recs if b.get("outcome_key") == key)

    s2_grad_cnt = _cnt_out("STAGE2_GRADUATED")
    s2a_brk_cnt = _cnt_out("STAGE2A_BREAKOUT")
    s1b_adv_cnt = _cnt_out("STAGE1B_ADVANCING")
    base_dig_cnt = _cnt_out("BASE_DIGESTION")
    fail_brk_cnt = _cnt_out("FAILED_BREAKDOWN")
    pos_win_cnt = sum(1 for b in bf_1_3w_recs if (b.get("ret_since_signal_pct") or 0.0) > 0.0)

    r1w_vals = [b["ret_1w_pct"] for b in bf_1_3w_recs if b.get("ret_1w_pct") is not None]
    r2w_vals = [b["ret_2w_pct"] for b in bf_1_3w_recs if b.get("ret_2w_pct") is not None]
    r3w_vals = [b["ret_3w_pct"] for b in bf_1_3w_recs if b.get("ret_3w_pct") is not None]
    rtot_vals = [b["ret_since_signal_pct"] for b in bf_1_3w_recs if b.get("ret_since_signal_pct") is not None]
    mfe_vals = [b["max_gain_pct"] for b in bf_1_3w_recs if b.get("max_gain_pct") is not None]

    bottom_fisher_cohort = {
        "total_1_3w_signals": tot_1_3w,
        "total_tracked_signals": len(bf_all_recs),
        "active_today_count": sum(1 for r in results if r.get("signal") == "BOTTOM_FISHER" or (r.get("is_bottom_fisher") and not r.get("is_stage2"))),
        "stage2_graduated_count": s2_grad_cnt,
        "stage2_graduated_pct": round((s2_grad_cnt / max(tot_1_3w, 1)) * 100.0, 1),
        "stage2a_breakout_count": s2a_brk_cnt,
        "stage2a_breakout_pct": round((s2a_brk_cnt / max(tot_1_3w, 1)) * 100.0, 1),
        "total_stage2_advance_count": s2_grad_cnt + s2a_brk_cnt,
        "total_stage2_advance_pct": round(((s2_grad_cnt + s2a_brk_cnt) / max(tot_1_3w, 1)) * 100.0, 1),
        "stage1b_advancing_count": s1b_adv_cnt,
        "stage1b_advancing_pct": round((s1b_adv_cnt / max(tot_1_3w, 1)) * 100.0, 1),
        "base_digestion_count": base_dig_cnt,
        "base_digestion_pct": round((base_dig_cnt / max(tot_1_3w, 1)) * 100.0, 1),
        "failed_breakdown_count": fail_brk_cnt,
        "failed_breakdown_pct": round((fail_brk_cnt / max(tot_1_3w, 1)) * 100.0, 1),
        "positive_win_rate_pct": round((pos_win_cnt / max(tot_1_3w, 1)) * 100.0, 1),
        "avg_ret_1w_pct": round(float(np.mean(r1w_vals)), 2) if r1w_vals else 0.0,
        "avg_ret_2w_pct": round(float(np.mean(r2w_vals)), 2) if r2w_vals else 0.0,
        "avg_ret_3w_pct": round(float(np.mean(r3w_vals)), 2) if r3w_vals else 0.0,
        "avg_ret_total_pct": round(float(np.mean(rtot_vals)), 2) if rtot_vals else 0.0,
        "avg_max_gain_pct": round(float(np.mean(mfe_vals)), 2) if mfe_vals else 0.0,
        "vintages": {
            "1W_AGO": sum(1 for b in bf_1_3w_recs if b.get("week_bucket") == "1W_AGO"),
            "2W_AGO": sum(1 for b in bf_1_3w_recs if b.get("week_bucket") == "2W_AGO"),
            "3W_AGO": sum(1 for b in bf_1_3w_recs if b.get("week_bucket") == "3W_AGO"),
            "NEW_THIS_WEEK": sum(1 for b in bf_all_recs if b.get("week_bucket") == "NEW_THIS_WEEK")
        }
    }
    
    ev_proof = load_event_vrp_proof()
    event_vol_summary = {
        "event_kink_count": sum(1 for r in results if r.get("event_vol_regime") == "EVENT_KINK"),
        "clean_rich_count": sum(1 for r in results if r.get("event_vol_regime") == "CLEAN_RICH_SELL"),
        "clean_cheap_count": sum(1 for r in results if r.get("event_vol_regime") == "CLEAN_CHEAP_BUY"),
        "post_crush_count": sum(1 for r in results if r.get("event_vol_regime") == "POST_CRUSH_BUY"),
        "earnings_within_14d_count": sum(1 for r in results if r.get("earnings_days") is not None and 0 <= int(r.get("earnings_days")) <= 14),
        "oos_proof": ev_proof,
    }

    vanna_rally_summary = {
        "ignition_count": sum(1 for r in results if r.get("vanna_rally_regime") == "VANNA_IGNITION"),
        "cruising_count": sum(1 for r in results if r.get("vanna_rally_regime") == "VANNA_CRUISING"),
        "exhausted_count": sum(1 for r in results if r.get("vanna_rally_regime") == "VANNA_EXHAUSTED"),
        "deployed_params": vanna_params,
        "oos_proof": vanna_cal,
        "feedback_count": (vanna_cal.get("feedback_summary") or {}).get("total_feedback", 0),
    }

    sector_flow_summary = build_sector_flow_summary(results)
    theme_flow_summary = build_theme_flow_summary(results)
    money_flow_commentary = build_money_flow_commentary(sector_flow_summary, theme_flow_summary, results)
    walls_summary = {
        "live_walls_count": sum(1 for r in results if r.get("walls_source") == "LIVE_CHAIN"),
        "put_wall_defense_count": sum(1 for r in results if "PUT_WALL_DEFENSE" in (r.get("active_signals") or [])),
        "call_wall_squeeze_count": sum(1 for r in results if "CALL_WALL_SQUEEZE" in (r.get("active_signals") or [])),
        "gamma_unclench_count": sum(1 for r in results if "GAMMA_UNCLENCH" in (r.get("active_signals") or [])),
        "term_backwardation_count": sum(1 for r in results if "TERM_BACKWARDATION" in (r.get("active_signals") or [])),
        "whale_sticky_count": sum(1 for r in results if "WHALE_STICKY" in (r.get("active_signals") or [])),
        "super_confluence_count": sum(1 for r in results if "SUPER_CONFLUENCE" in (r.get("active_signals") or [])),
        "liquid_ticket_count": sum(1 for r in results if "LIQUID_TICKET" in (r.get("active_signals") or [])),
    }
    try:
        from zoneinfo import ZoneInfo
        now_et = datetime.now(ZoneInfo("America/New_York"))
    except Exception:
        now_et = datetime.now()
    if now_et.weekday() < 5:
        hhmm_et = now_et.hour * 100 + now_et.minute
        if 930 <= hhmm_et < 1600:
            market_session = "REGULAR"
        elif 400 <= hhmm_et < 930:
            market_session = "PRE_MARKET"
        elif 1600 <= hhmm_et < 2000:
            market_session = "AFTER_HOURS"
        else:
            market_session = "CLOSED"
    else:
        market_session = "CLOSED"
    live_rows_count = sum(1 for r in results if r.get("is_live_rth"))
    rth_live_meta = {
        "updated_at": rth_overlay_doc.get("updated_at"),
        "updated_epoch": rth_overlay_doc.get("updated_epoch"),
        "tickers_refreshed": rth_overlay_doc.get("tickers_refreshed", 0),
        "live_rows_count": live_rows_count,
        "refresh_interval_sec": int(rth_overlay_doc.get("refresh_interval_sec") or 240),
        "market_session": market_session,
        "feed_source": rth_overlay_doc.get("feed_source") or "ALPACA_BATCH+TRADIER_NBBO",
        "live_rth_active": bool(rth_overlay_doc.get("live_rth_active") and market_session == "REGULAR"),
    }

    lub_raw = rth_overlay_doc.get("live_unusual_bullish")
    lub_out = None
    if isinstance(lub_raw, dict):
        res_by_tk = {r["ticker"]: r for r in results}
        raw_lub_list = lub_raw.get("top_10") or lub_raw.get("top_5") or []
        enriched_list = []
        for item in raw_lub_list:
            it = dict(item)
            rec_m = res_by_tk.get(str(it.get("ticker") or "").upper())
            if rec_m:
                it["flow_track_record"] = rec_m.get("flow_track_record")
                it["repeat_sweep_days"] = rec_m.get("repeat_sweep_days", 0)
                it["whale_stickiness_status"] = rec_m.get("whale_stickiness_status", "NONE")
                it["whale_stickiness_label"] = rec_m.get("whale_stickiness_label", "")
                it["campaign_stage"] = rec_m.get("campaign_stage", "NONE")
                it["oi_trend_str"] = rec_m.get("oi_trend_str", "")
            enriched_list.append(it)
        lub_out = {**lub_raw, "top_10": enriched_list, "top_5": enriched_list[:5]}

    lgs_raw = rth_overlay_doc.get("live_gamma_squeeze")
    lgs_out = None
    if isinstance(lgs_raw, dict):
        res_by_tk_g = {r["ticker"]: r for r in results}
        raw_lgs_list = lgs_raw.get("top_10") or []
        enriched_lgs = []
        for item in raw_lgs_list:
            it = dict(item)
            rec_m = res_by_tk_g.get(str(it.get("ticker") or "").upper())
            if rec_m:
                it["flow_track_record"] = rec_m.get("flow_track_record")
                it["repeat_sweep_days"] = rec_m.get("repeat_sweep_days", 0)
                it["whale_stickiness_status"] = rec_m.get("whale_stickiness_status", "NONE")
                it["whale_stickiness_label"] = rec_m.get("whale_stickiness_label", "")
                it["campaign_stage"] = rec_m.get("campaign_stage", "NONE")
            enriched_lgs.append(it)
        lgs_out = {**lgs_raw, "top_10": enriched_lgs}

    res_by_tk_all = {r["ticker"]: r for r in results}

    def _enrich_live_scanner(raw_doc):
        if not isinstance(raw_doc, dict):
            return None
        items = raw_doc.get("top_10") or []
        enriched = []
        for item in items:
            it = dict(item)
            rec_m = res_by_tk_all.get(str(it.get("ticker") or "").upper())
            if rec_m:
                it["flow_track_record"] = rec_m.get("flow_track_record")
                it["repeat_sweep_days"] = rec_m.get("repeat_sweep_days", 0)
                it["whale_stickiness_status"] = rec_m.get("whale_stickiness_status", "NONE")
                it["whale_stickiness_label"] = rec_m.get("whale_stickiness_label", "")
                it["campaign_stage"] = rec_m.get("campaign_stage", "NONE")
            enriched.append(it)
        return {**raw_doc, "top_10": enriched}

    lbe_out = _enrich_live_scanner(rth_overlay_doc.get("live_unusual_bearish"))
    lps_out = _enrich_live_scanner(rth_overlay_doc.get("live_put_sellers"))
    lst_out = _enrich_live_scanner(rth_overlay_doc.get("live_stealth_accumulation"))
    liv_out = _enrich_live_scanner(rth_overlay_doc.get("live_iv_surge"))
    lfp_out = _enrich_live_scanner(rth_overlay_doc.get("live_gamma_flip_pins"))
    lcw_out = _enrich_live_scanner(rth_overlay_doc.get("live_call_writers"))
    lsr_raw = rth_overlay_doc.get("live_sector_rotation")
    lsr_out = dict(lsr_raw) if isinstance(lsr_raw, dict) else None
    lsc_out = _enrich_live_scanner(rth_overlay_doc.get("live_super_confluence"))
    lvs_out = _enrich_live_scanner(rth_overlay_doc.get("live_velocity_surge"))

    post_flow_ledger = {
        "cohorts": ledger_full.get("cohorts") or [],
        "recent_outcomes": ledger_full.get("recent_outcomes") or [],
        "total_events_analyzed": ledger_full.get("total_events_analyzed", 0),
        "matured_events": ledger_full.get("matured_events", 0),
    }

    payload = sanitize_json({
        "schema_version": SCREENER_SUMMARY_SCHEMA_VERSION,
        "latest_date": latest_date,
        "available_dates_count": len(all_dates),
        "total_symbols": len(results),
        "market_stats": {
            "total_options_volume": mkt_tot_vol,
            "total_notional_market_flow": mkt_tot_notional,
            "high_impact_count": high_impact_cnt,
            "extreme_impact_count": extreme_impact_cnt,
            "avg_iv_rank": mkt_avg_iv_rank,
            "avg_pcr_vol": mkt_avg_pcr,
            "rolling_days": len(all_dates),
            "min_oi_vol_filter": 1000,
        },
        "event_vol_summary": event_vol_summary,
        "vanna_rally_summary": vanna_rally_summary,
        "bottom_fisher_cohort": bottom_fisher_cohort,
        "sector_flow_summary": sector_flow_summary,
        "theme_flow_summary": theme_flow_summary,
        "money_flow_commentary": money_flow_commentary,
        "walls_summary": walls_summary,
        "rth_live_meta": rth_live_meta,
        "live_unusual_bullish": lub_out,
        "live_gamma_squeeze": lgs_out,
        "live_unusual_bearish": lbe_out,
        "live_put_sellers": lps_out,
        "live_stealth_accumulation": lst_out,
        "live_iv_surge": liv_out,
        "live_gamma_flip_pins": lfp_out,
        "live_call_writers": lcw_out,
        "live_sector_rotation": lsr_out,
        "live_super_confluence": lsc_out,
        "live_velocity_surge": lvs_out,
        "post_flow_ledger": post_flow_ledger,
        "unified_calibration": unified_cal,
        "records": results
    })
    
    sig = _get_summary_source_sig()
    raw_bytes = None
    try:
        raw_bytes = json.dumps(payload, default=str).encode('utf-8')
        _atomic_write_bytes(SUMMARY_CACHE_JSON, raw_bytes)
        meta_bytes = json.dumps({
            "db_mtime": sig[0],
            "parquet_mtime": sig[1],
            "rth_mtime": sig[2],
            "schema_version": SCREENER_SUMMARY_SCHEMA_VERSION,
        }).encode('utf-8')
        _atomic_write_bytes(SUMMARY_CACHE_META, meta_bytes)
    except Exception:
        pass

    # Atomic in-memory swap only after full build & serialization succeed
    if raw_bytes is not None:
        _CACHE["json_bytes"] = raw_bytes
        _CACHE["sig"] = sig
    _CACHE["data"] = payload
    _CACHE["db_mtime"] = db_mtime
    _CACHE["timestamp"] = time.time()

    return payload

def get_ticker_30d_history(ticker):
    """Returns 30-day daily time series and unusual contracts for modal drilldown."""
    if not os.path.exists(DB_PATH):
        return {"error": "Database not found"}
        
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        SELECT date, spot_price, total_call_oi, total_put_oi, total_oi, pcr_oi,
               total_call_vol, total_put_vol, total_vol, pcr_vol, call_vol_pct,
               atm_iv_30d, skew_25d, net_gex, max_pain, unusual_contracts_json
        FROM options_daily_summary
        WHERE ticker = ?
        ORDER BY date ASC
    """, (ticker.upper().strip(),))
    rows = cur.fetchall()
    conn.close()
    
    if not rows:
        return {"ticker": ticker, "history": [], "unusual_contracts": []}
        
    history = []
    latest_unusual = []
    for r in rows:
        d_str = r[0]
        try:
            if datetime.strptime(str(d_str)[:10], "%Y-%m-%d").weekday() >= 5:
                continue
        except Exception:
            pass
        history.append({
            "date": d_str,
            "spot_price": r[1] or 0.0,
            "call_oi": r[2] or 0.0,
            "put_oi": r[3] or 0.0,
            "total_oi": r[4] or 0.0,
            "pcr_oi": r[5] or 1.0,
            "call_vol": r[6] or 0.0,
            "put_vol": r[7] or 0.0,
            "total_vol": r[8] or 0.0,
            "pcr_vol": r[9] or 1.0,
            "call_vol_pct": r[10] or 50.0,
            "atm_iv_30d": round((r[11] or 0.35) * 100, 1),
            "skew_25d": r[12] or 0.0,
            "net_gex": r[13] or 0.0,
            "max_pain": r[14] or (r[1] or 0.0)
        })
        if r[15]:
            try:
                latest_unusual = json.loads(r[15])
            except Exception:
                pass

    # Sanitize historical skew_25d and unseeded 0.0 max_pain gaps
    last_valid_sk = None
    valid_sks = [h["skew_25d"] for h in history if h.get("skew_25d") not in (0.0, None)]
    fallback_sk = float(np.median(valid_sks)) if valid_sks else None

    for h in history:
        if not h.get("max_pain") or h["max_pain"] <= 0:
            h["max_pain"] = h["spot_price"]
        sk = h.get("skew_25d")
        if sk is None or sk == 0.0:
            if last_valid_sk is not None:
                h["skew_25d"] = last_valid_sk
            elif fallback_sk is not None:
                h["skew_25d"] = fallback_sk
            else:
                # Modeled from ATM IV
                h["skew_25d"] = round((h["atm_iv_30d"] / 100.0) * 0.075 * 100.0, 2)
        else:
            last_valid_sk = sk
                
    return {
        "ticker": ticker.upper().strip(),
        "history": history,
        "unusual_contracts": latest_unusual
    }

def build_gex_dex_regime_synthesis(
    net_gex_m: float,
    net_dex_m: float,
    spot_price: float,
    call_wall: float,
    put_wall: float,
    zero_gamma: float,
    max_pain: float,
    call_gex_m: float = 0.0,
    put_gex_m: float = 0.0,
    atm_iv_pct: float = 30.0,
    curr_skew: float = 0.0,
    pcr_oi: float = 1.0,
) -> Dict[str, Any]:
    """
    Synthesize all 4 GEX x DEX quadrants (+GEX/Short Delta, +GEX/Long Delta,
    -GEX/Short Delta, -GEX/Long Delta) with concrete dealer hedging mechanics
    and upside/downside regime flip triggers.
    """
    gex_m = round(float(net_gex_m or 0.0), 2)
    dex_m = round(float(net_dex_m or 0.0), 2)
    spot = round(float(spot_price or 0.0), 2)
    cw = round(float(call_wall or spot), 2)
    pw = round(float(put_wall or spot), 2)
    zg = round(float(zero_gamma or spot), 2)
    mp = round(float(max_pain or spot), 2)
    cg_m = abs(round(float(call_gex_m or 0.0), 2))
    pg_m = abs(round(float(put_gex_m or 0.0), 2))
    sk_val = round(float(curr_skew or 0.0), 2)
    pcr_val = round(float(pcr_oi or 1.0), 2)

    is_pos_gex = gex_m >= 0.0
    is_long_dex = dex_m >= 0.0
    gex_txt = f"{'+' if is_pos_gex else '-'}${abs(gex_m):.2f}M"
    dex_txt = f"{'+' if is_long_dex else '-'}${abs(dex_m):.2f}M"
    spot_vs_zg = "ABOVE" if spot >= zg else "BELOW"
    zg_dist_pct = round(((spot - zg) / zg) * 100.0, 2) if zg > 0 else 0.0

    if is_pos_gex and (not is_long_dex):
        quadrant_id = "POS_GEX_SHORT_DELTA"
        badge = "+GEX · SHORT DELTA"
        headline = "Capped / Hesitant Mean-Reversion"
        color = "#fbbf24"
        why_coexist = (
            f"Gamma measures curvature near ATM & short DTE (Call GEX +${cg_m:.2f}M > Put GEX -${pg_m:.2f}M → Net GEX {gex_txt}), "
            f"while ITM/longer-DTE put delta & put OI (PCR OI {pcr_val:.2f}, Skew {sk_val:+.1f}%) keep aggregate Net DEX negative ({dex_txt}). "
            f"On flow-adjusted books, customer put-selling also leaves dealers Long Puts (+Gamma, -Delta)."
        )
        tape_behavior = (
            f"+GEX absorbs panic dips {spot_vs_zg.lower()} Zero Gamma (${zg:.2f}) via dealer buybacks, but Short Delta creates "
            f"heavy overhead supply—rallies tend to grind and cap near Call Wall (${cw:.2f}) until puts bleed off."
        )
        bull_trigger = (
            f"Bullish Vanna/Charm Unwind: Hold ≥ Zero Gamma (${zg:.2f}) as IV cools or DTE decays → put delta shrinks toward 0, "
            f"forcing dealers to cover short stock hedges in a slow drift toward Call Wall (${cw:.2f}) / Max Pain (${mp:.2f})."
        )
        bear_trigger = (
            f"Bearish Regime Flip: Lose Zero Gamma (${zg:.2f}) → +GEX flips to -GEX while Short Delta skew is already loaded, "
            f"converting dealer dip-buying into pro-cyclical selling toward Put Wall (${pw:.2f})."
        )
        rule_of_thumb = "Dips cushioned above Zero Gamma; rallies feel heavy until puts unwind or Call Wall breaks."
    elif is_pos_gex and is_long_dex:
        quadrant_id = "POS_GEX_LONG_DELTA"
        badge = "+GEX · LONG DELTA"
        headline = "Calm Bullish Pin / Buy-the-Dip Grind"
        color = "#10b981"
        why_coexist = (
            f"Both Net Gamma ({gex_txt}) and Aggregate Delta ({dex_txt}) align constructively: near-ATM Call GEX (+${cg_m:.2f}M) "
            f"anchors dip-buying support while call-dominant delta (PCR OI {pcr_val:.2f}) supplies directional tailwind."
        )
        tape_behavior = (
            f"Orderly low-volatility drift {spot_vs_zg.lower()} Zero Gamma (${zg:.2f}). Dealers sell rips near Call Wall (${cw:.2f}) "
            f"and buy pullbacks toward Max Pain (${mp:.2f}) / Put Wall (${pw:.2f})."
        )
        bull_trigger = (
            f"Upside Pin Break: Sustained acceptance above Call Wall (${cw:.2f}) on expanding volume forces call dealers to chase delta higher."
        )
        bear_trigger = (
            f"Support Erosion: Slipping below Zero Gamma (${zg:.2f}) or Put Wall (${pw:.2f}) removes the +GEX shock absorber."
        )
        rule_of_thumb = "Classic calm bull grind — favor buy-the-dip spreads while holding above Zero Gamma."
    elif (not is_pos_gex) and (not is_long_dex):
        quadrant_id = "NEG_GEX_SHORT_DELTA"
        badge = "-GEX · SHORT DELTA"
        headline = "Bearish Accelerator / Cascade Trap"
        color = "#f43f5e"
        why_coexist = (
            f"Put Gamma (-${pg_m:.2f}M) outweighs Call Gamma (+${cg_m:.2f}M) for Net GEX {gex_txt}, paired with negative Net Delta ({dex_txt}) "
            f"and defensive skew ({sk_val:+.1f}%, PCR OI {pcr_val:.2f}). Both curvature and directional weight lean bearish."
        )
        tape_behavior = (
            f"High-volatility air-pocket regime: dealers are short gamma and must sell into declines and buy into bounces, "
            f"amplifying moves toward Put Wall (${pw:.2f}) while spot sits {spot_vs_zg.lower()} Zero Gamma (${zg:.2f})."
        )
        bull_trigger = (
            f"Short-Cover Snapback: Reclaim Zero Gamma (${zg:.2f}) with IV crush → triggers rapid short-delta & negative-gamma covering."
        )
        bear_trigger = (
            f"Cascade Expansion: Break below Put Wall (${pw:.2f}) deepens dealer hedging sales with no structural floor nearby."
        )
        rule_of_thumb = "Avoid catching falling knives below Zero Gamma; respect fast air-pockets and wide stops."
    else:
        quadrant_id = "NEG_GEX_LONG_DELTA"
        badge = "-GEX · LONG DELTA"
        headline = "Volatile Squeeze / Whippy Upside"
        color = "#38bdf8"
        why_coexist = (
            f"Net Gamma is negative ({gex_txt}, short-gamma wings/put gamma -${pg_m:.2f}M) while aggregate Net Delta remains positive ({dex_txt}) "
            f"from ITM call inventory or upside call structures (PCR OI {pcr_val:.2f})."
        )
        tape_behavior = (
            f"Two-sided whipsaw tape: low gamma dampening leaves moves fast and wide between Put Wall (${pw:.2f}) and Call Wall (${cw:.2f}), "
            f"with sharp upside squeezes if spot rallies through Zero Gamma (${zg:.2f})."
        )
        bull_trigger = (
            f"Gamma Flip Squeeze: Push through Zero Gamma (${zg:.2f}) toward Call Wall (${cw:.2f}) turns volatility expansion into an upside chase."
        )
        bear_trigger = (
            f"Liquidity Trap: Failure below Put Wall (${pw:.2f}) flips long-delta support into fast negative-gamma liquidation."
        )
        rule_of_thumb = "Expect wider swings than +GEX; size smaller and use defined-risk spreads."

    return {
        "quadrant_id": quadrant_id,
        "badge": badge,
        "headline": headline,
        "color": color,
        "gex_sign": "POSITIVE" if is_pos_gex else "NEGATIVE",
        "dex_sign": "LONG" if is_long_dex else "SHORT",
        "net_gex_m": gex_m,
        "net_dex_m": dex_m,
        "spot_vs_zero_gamma": spot_vs_zg,
        "zero_gamma_dist_pct": zg_dist_pct,
        "why_coexist": why_coexist,
        "tape_behavior": tape_behavior,
        "bull_trigger": bull_trigger,
        "bear_trigger": bear_trigger,
        "rule_of_thumb": rule_of_thumb,
    }


_DEEP_ANALYTICS_CACHE = {}
_DEEP_CACHE_TTL = 180  # 3 minutes

def get_deep_options_analytics(ticker, force_refresh=False):
    """
    Unified institutional options intelligence endpoint.
    Aggregates:
    1. 30-day historical time-series of Spot, OI, Volume, ATM IV, 25-Delta Skew, Net GEX, Max Pain.
    2. Live full-chain CBOE Greeks (Gamma, Delta, Vega, Theta/Charm).
    3. Realized Volatility (HV20/HV30), VRP (IV30 - HV20), and Weinstein/Minervini Stage alignment.
    4. Strike-level Greeks curve (GEX & DEX per strike) and Term Structure.
    5. Institutional AI Options Playbook with BS POP/POT, listed strikes, and calibrated conviction.
    """
    import math
    import sys
    backend_dir = os.path.dirname(os.path.abspath(__file__))
    if backend_dir not in sys.path:
        sys.path.insert(0, backend_dir)
    from options_terminal_engine import (
        sanitize_json,
        is_etf_symbol,
        compute_realized_vol_and_stage,
        decompose_event_vol_and_kink,
        compute_vrp_metrics,
        compute_true_iv_percentile,
        compute_exact_expected_moves,
        build_institutional_ai_playbook,
    )

    sym = ticker.upper().strip()
    now = time.time()
    if (not force_refresh) and sym in _DEEP_ANALYTICS_CACHE:
        cached_entry, cached_time = _DEEP_ANALYTICS_CACHE[sym]
        if now - cached_time < _DEEP_CACHE_TTL:
            return cached_entry

    with _DEEP_LOCK_GUARD:
        t_lock = _DEEP_TICKER_LOCKS.get(sym)
        if t_lock is None:
            t_lock = threading.Lock()
            _DEEP_TICKER_LOCKS[sym] = t_lock

    with t_lock:
        now = time.time()
        if (not force_refresh) and sym in _DEEP_ANALYTICS_CACHE:
            cached_entry, cached_time = _DEEP_ANALYTICS_CACHE[sym]
            if now - cached_time < _DEEP_CACHE_TTL:
                return cached_entry
        return _compute_deep_options_analytics_unlocked(sym, now, locals().get('is_etf_symbol'), force_refresh=force_refresh)


def _compute_deep_options_analytics_unlocked(sym, now, _unused_etf=None, force_refresh=False):
    import math
    import sys
    backend_dir = os.path.dirname(os.path.abspath(__file__))
    if backend_dir not in sys.path:
        sys.path.insert(0, backend_dir)
    from options_terminal_engine import (
        sanitize_json,
        is_etf_symbol,
        compute_realized_vol_and_stage,
        decompose_event_vol_and_kink,
        compute_vrp_metrics,
        compute_true_iv_percentile,
        compute_exact_expected_moves,
        build_institutional_ai_playbook,
    )

    # 1. 30-day SQLite history
    base_history = get_ticker_30d_history(sym)
    history = base_history.get("history", [])
    unusual_contracts = base_history.get("unusual_contracts", [])
    
    # 2. Live GEX and CBOE Greeks
    gex_data = {}
    try:
        from gex_engine import get_gex_profile
        gex_data = get_gex_profile(sym)
    except Exception as e:
        print(f"Error fetching live GEX profile for {sym}: {e}")
        
    # Spot price
    spot_price = float(gex_data.get("spot_price") or (history[-1]["spot_price"] if history else 0.0) or 0.0)
    
    # Key levels & Risk scores
    key_levels = gex_data.get("key_levels", {})
    call_wall = key_levels.get("call_wall", round(spot_price * 1.05, 2))
    put_wall = key_levels.get("put_wall", round(spot_price * 0.95, 2))
    zero_gamma = key_levels.get("zero_gamma", round(spot_price, 2))
    max_pain = key_levels.get("max_pain", history[-1].get("max_pain", spot_price) if history else spot_price)
    charm_pin = key_levels.get("charm_pin_strike", max_pain)
    abs_gamma = key_levels.get("absolute_gamma", call_wall)
    abs_delta = key_levels.get("absolute_delta_strike", max_pain)
    
    risk_scores = gex_data.get("risk_scores", {})
    squeeze_score = risk_scores.get("squeeze_score", 30)
    pin_score = risk_scores.get("pin_score", 50)
    cascade_score = risk_scores.get("cascade_score", 30)
    
    totals = gex_data.get("totals", {})
    net_gex = float(totals.get("total_net_gex", (history[-1].get("net_gex", 0.0) * 1e6) if history else 0.0) or 0.0)
    net_dex = float(totals.get("total_net_dex", 0.0) or 0.0)
    net_vex = float(totals.get("total_net_vex", 0.0) or 0.0)
    net_cex = float(totals.get("total_net_cex", 0.0) or 0.0)
    call_gex = float(totals.get("total_call_gex", 0.0) or 0.0)
    put_gex = float(totals.get("total_put_gex", 0.0) or 0.0)
    call_oi_tot = float(totals.get("total_call_oi", history[-1].get("call_oi", 0) if history else 0) or 0)
    put_oi_tot = float(totals.get("total_put_oi", history[-1].get("put_oi", 0) if history else 0) or 0)
    call_vol_tot = float(totals.get("total_call_vol", history[-1].get("call_vol", 0) if history else 0) or 0)
    put_vol_tot = float(totals.get("total_put_vol", history[-1].get("put_vol", 0) if history else 0) or 0)
    
    # If SQLite rolling history has larger full-chain volume/OI, keep counts and PCR 100% synced
    if history and history[-1].get("total_vol", 0) > (call_vol_tot + put_vol_tot):
        call_vol_tot = float(history[-1].get("call_vol", call_vol_tot) or 0)
        put_vol_tot = float(history[-1].get("put_vol", put_vol_tot) or 0)
        if history[-1].get("call_oi", 0) > 0:
            call_oi_tot = float(history[-1].get("call_oi", call_oi_tot) or 0)
            put_oi_tot = float(history[-1].get("put_oi", put_oi_tot) or 0)

    # Strict PCR synchronization with updated Call/Put totals
    pcr_oi = round(put_oi_tot / call_oi_tot, 2) if call_oi_tot > 0 else float(totals.get("put_call_oi_ratio", 1.0) or 1.0)
    pcr_vol = round(put_vol_tot / call_vol_tot, 2) if call_vol_tot > 0 else float(totals.get("put_call_vol_ratio", 1.0) or 1.0)
    
    # Exact log-normal Expected Moves (sqrt(1/252), sqrt(5/252), sqrt(21/252)) & 25D Skew
    exp_move = gex_data.get("expected_move", {})
    atm_iv = float(exp_move.get("atm_iv_pct") or (history[-1]["atm_iv_30d"] if history else 35.0) or 35.0)
    iv_live_source = "GEX_CHAIN"
    try:
        try:
            from backend import tradier_client
        except Exception:
            import tradier_client
        if tradier_client is not None and tradier_client.is_configured():
            smv_iv = tradier_client.get_live_atm_iv30_smv(sym, spot_hint=spot_price)
            if smv_iv is not None and 3.0 <= smv_iv <= 350.0:
                atm_iv = float(smv_iv)
                iv_live_source = "TRADIER_ORATS_SMV"
    except Exception:
        pass
    live_skew_25d = exp_move.get("skew_25d")
    exact_em = compute_exact_expected_moves(spot_price, atm_iv)
    move_1d = exact_em["expected_move_1d"]
    move_1d_pct = exact_em["expected_move_1d_pct"]
    move_5d = exact_em["expected_move_5d"]
    move_5d_pct = exact_em["expected_move_5d_pct"]
    move_30d = exact_em["expected_move_30d"]
    move_30d_pct = exact_em["expected_move_30d_pct"]
    
    # 3. Term Structure (extracted BEFORE VRP so Event Kink / Forward-Variance feeds VRP + AI Playbook)
    term_structure = gex_data.get("term_structure", [])
    if not term_structure and spot_price > 0:
        dtes = [7, 14, 21, 30, 45, 60, 90, 120, 180, 360]
        today_date = date.today()
        for d in dtes:
            exp_str = (today_date + timedelta(days=d)).strftime('%Y-%m-%d')
            slope_est = math.log(d / 30.0) * 2.2
            cycle_iv = max(15.0, round(atm_iv + slope_est, 1))
            cycle_gex = round((net_gex / 1e6) * math.exp(-d / 120.0), 2)
            tot_oi_est = int((call_oi_tot + put_oi_tot) * (0.3 * math.exp(-d / 90.0) + 0.05))
            c_oi_est = int(tot_oi_est / (1.0 + pcr_oi))
            p_oi_est = tot_oi_est - c_oi_est
            term_structure.append({
                "expiry": exp_str,
                "dte": d,
                "atm_iv": cycle_iv,
                "net_gex": cycle_gex * 1e6,
                "net_gex_millions": cycle_gex,
                "call_gex": max(0.0, cycle_gex * 1.5) * 1e6,
                "call_gex_millions": round(max(0.0, cycle_gex * 1.5), 2),
                "put_gex": min(0.0, -abs(cycle_gex) * 0.5) * 1e6,
                "put_gex_millions": round(min(0.0, -abs(cycle_gex) * 0.5), 2),
                "call_oi": c_oi_est,
                "put_oi": p_oi_est,
                "total_oi": tot_oi_est,
                "pcr_oi": pcr_oi
            })

    # 3b. Realized Vol (HV20/HV30), Event Vol / Kink Decomposition, VRP, and Equity Stage Confluence
    equity_context = compute_realized_vol_and_stage(sym, spot_fallback=spot_price)
    net_gex_m = round(net_gex / 1e6, 2)
    N = len(history)
    iv_history = [h["atm_iv_30d"] for h in history] if history else [atm_iv]
    ref_idx = -5 if N >= 5 else 0
    iv_5d_chg = round(atm_iv - (history[ref_idx]["atm_iv_30d"] if history else atm_iv), 1)
    as_of_str = history[-1].get("date") if history else None
    earn_info = _load_upcoming_earnings_map(as_of_str).get(sym, {})
    event_vol_info = decompose_event_vol_and_kink(
        term_structure=term_structure,
        atm_iv_pct=atm_iv,
        hv_20d=equity_context.get("hv_20d"),
        iv_history_pct=iv_history,
        iv_chg_5d=iv_5d_chg,
        earnings_days=earn_info.get("earnings_days"),
        earnings_date=earn_info.get("earnings_date"),
        is_etf=is_etf_symbol(sym),
    )
    vrp_metrics = compute_vrp_metrics(
        atm_iv_pct=atm_iv,
        hv_20d=equity_context.get("hv_20d"),
        hv_30d=equity_context.get("hv_30d"),
        net_gex_millions=net_gex_m,
        event_vol_info=event_vol_info,
    )

    # 3c. Multi-Session Trend Calculation (30-day baseline)
    
    raw_skew_history = [h["skew_25d"] for h in history] if history else [0.0]
    valid_skews = [s for s in raw_skew_history if s != 0.0]
    skew_history = valid_skews if valid_skews else raw_skew_history
    
    hv20_252d = _load_ticker_hv20_252d(sym)
    iv_52w_info = _compute_52w_iv_rank_and_percentile(atm_iv, iv_history, hv20_252d)
    iv_rank = iv_52w_info["iv_rank_52w"]
    iv_percentile = iv_52w_info["iv_percentile_52w"]
    
    skew_min, skew_max = min(skew_history), max(skew_history)
    curr_skew = float(live_skew_25d) if (live_skew_25d is not None and live_skew_25d != 0.0) else float(skew_history[-1] if skew_history else 0.0)
    if history and curr_skew != 0.0:
        history[-1]["skew_25d"] = curr_skew
    skew_rank = round(((curr_skew - skew_min) / max(skew_max - skew_min, 0.1)) * 100, 1) if (skew_max - skew_min) > 0.2 else 50.0
    skew_rank = max(0.0, min(100.0, skew_rank))

    # Harmonize latest session in history_30d with live GEX metrics so Tab 2 and Tab 3 NEVER disagree
    curr_total_vol = float(call_vol_tot + put_vol_tot)
    if history:
        latest_h = history[-1]
        latest_h["live_synced"] = True
        if spot_price > 0:
            latest_h["spot_price"] = round(spot_price, 2)
        if gex_data:
            latest_h["net_gex"] = net_gex_m
            latest_h["atm_iv_30d"] = round(atm_iv, 1)
            latest_h["max_pain"] = round(float(max_pain or spot_price), 2)
        if call_oi_tot + put_oi_tot > 0:
            latest_h["call_oi"] = call_oi_tot
            latest_h["put_oi"] = put_oi_tot
            latest_h["total_oi"] = call_oi_tot + put_oi_tot
            latest_h["pcr_oi"] = pcr_oi
        if curr_total_vol > 0:
            latest_h["call_vol"] = call_vol_tot
            latest_h["put_vol"] = put_vol_tot
            latest_h["total_vol"] = curr_total_vol
            latest_h["pcr_vol"] = pcr_vol
            latest_h["call_vol_pct"] = round((call_vol_tot / curr_total_vol) * 100.0, 1)
    
    # 5-day delta trends
    ref_idx = -5 if N >= 5 else 0
    iv_5d_chg = round(atm_iv - (history[ref_idx]["atm_iv_30d"] if history else atm_iv), 1)
    call_oi_5d = round((history[-1]["call_oi"] if history else call_oi_tot) - (history[ref_idx]["call_oi"] if history else call_oi_tot), 0)
    put_oi_5d = round((history[-1]["put_oi"] if history else put_oi_tot) - (history[ref_idx]["put_oi"] if history else put_oi_tot), 0)
    net_call_accum_5d = call_oi_5d - put_oi_5d
    
    avg_vol_20d = float(np.mean([h["total_vol"] for h in history[:-1][-20:]])) if N > 1 else float(curr_total_vol)
    vol_ratio = round(curr_total_vol / max(avg_vol_20d, 100.0), 2)
    
    # 4. Color-Coded Trend Indicators
    # A. Implied Volatility Trend (Combines 5-day delta and 30-day IV Rank)
    if iv_5d_chg > 2.0 or (iv_5d_chg > 0.5 and iv_rank >= 80):
        iv_trend = {
            "direction": "UP",
            "arrow": "↑",
            "value": f"+{iv_5d_chg}%",
            "badge": "VOL EXPANSION",
            "color": "#a855f7",
            "status": "EXPANDING",
            "desc": f"Options implied volatility expanding rapidly ({iv_rank}% 30D rank); buyers bidding up option premiums."
        }
    elif iv_5d_chg < -2.0 or (iv_5d_chg < -0.5 and iv_rank <= 20):
        iv_trend = {
            "direction": "DOWN",
            "arrow": "↓",
            "value": f"{iv_5d_chg}%",
            "badge": "VOL CRUSH",
            "color": "#10b981",
            "status": "CRUSHING",
            "desc": f"Implied volatility compressing ({iv_rank}% 30D rank); favourable for credit sellers or low-cost debit entries."
        }
    else:
        iv_trend = {
            "direction": "FLAT",
            "arrow": "→",
            "value": f"{iv_5d_chg:+.1f}%",
            "badge": "VOL BALANCED",
            "color": "#38bdf8",
            "status": "STABLE",
            "desc": f"Volatility trading near its 30-day baseline equilibrium ({iv_rank}% 30D rank)."
        }
        
    # B. Open Interest Trend (Adaptive threshold: absolute count and % of total OI)
    total_oi_val = max(call_oi_tot + put_oi_tot, 1000)
    net_accum_pct = (abs(net_call_accum_5d) / total_oi_val) * 100
    is_meaningful_oi = (abs(net_call_accum_5d) >= 1500 and net_accum_pct >= 0.25) or (net_accum_pct >= 1.5)

    if net_call_accum_5d > 0 and is_meaningful_oi:
        oi_trend = {
            "direction": "BULLISH",
            "arrow": "↑",
            "value": f"+{int(net_call_accum_5d):,} Net Calls ({net_accum_pct:.1f}%)",
            "badge": "CALL ACCUMULATION",
            "color": "#10b981",
            "desc": "Institutional smart money persistently accumulating upside call inventory over 5 sessions."
        }
    elif net_call_accum_5d < 0 and is_meaningful_oi:
        oi_trend = {
            "direction": "BEARISH",
            "arrow": "↓",
            "value": f"{int(abs(net_call_accum_5d)):,} Net Puts ({net_accum_pct:.1f}%)",
            "badge": "PUT HEDGING",
            "color": "#f43f5e",
            "desc": "Spike in put open interest indicating heavy institutional tail-risk protection."
        }
    else:
        oi_trend = {
            "direction": "NEUTRAL",
            "arrow": "→",
            "value": f"Balanced ({int(net_call_accum_5d):+,} / {net_accum_pct:.2f}%)",
            "badge": "NEUTRAL REBALANCING",
            "color": "#94a3b8",
            "desc": "Even multi-session distribution between calls and puts."
        }

    # C. 25-Delta Skew Trend
    if curr_skew > 3.0:
        skew_trend = {
            "direction": "STEEPENING",
            "arrow": "↑",
            "value": f"+{curr_skew}% Puts Over Calls",
            "badge": "DOWNSIDE CRASH SKEW",
            "color": "#f43f5e",
            "desc": "Deep out-of-the-money puts command a steep volatility premium over calls."
        }
    elif curr_skew < -1.0:
        skew_trend = {
            "direction": "INVERTED",
            "arrow": "↓",
            "value": f"{curr_skew}% Calls Over Puts",
            "badge": "CALL SKEW ELEVATED",
            "color": "#38bdf8",
            "desc": "Call skew elevated/inverted; market aggressively bidding upside call options."
        }
    else:
        skew_trend = {
            "direction": "NORMAL",
            "arrow": "→",
            "value": f"{curr_skew:+.1f}% Normal Skew",
            "badge": "NORMAL SKEW",
            "color": "#94a3b8",
            "desc": "Standard equity skew curve with balanced crash risk premium."
        }

    # D. Gamma Exposure Regime Trend (Strict invariant: CASCADE_RISK ONLY when net_gex < 0)
    dist_to_put_wall_pct = abs(spot_price - put_wall) / spot_price if spot_price > 0 else 0.1
    if squeeze_score >= 70 and net_gex >= -1e5:
        gamma_trend = {
            "regime": "SQUEEZE_RISK",
            "badge": "GAMMA SQUEEZE ACTIVE 🚀",
            "color": "#00E676",
            "desc": f"Spot pressing Call Wall (${call_wall}). Dealers forced into pro-cyclical share buying on upticks."
        }
    elif cascade_score >= 70 and net_gex < 0:
        gamma_trend = {
            "regime": "CASCADE_RISK",
            "badge": "CASCADE VULNERABILITY ⚠️",
            "color": "#f43f5e",
            "desc": f"Spot testing Put Wall (${put_wall}) in negative gamma (-${abs(net_gex/1e6):.2f}M). Dealers dump shares into declines to hedge delta."
        }
    elif dist_to_put_wall_pct <= 0.02 and net_gex >= 0 and spot_price >= zero_gamma:
        gamma_trend = {
            "regime": "LONG_GAMMA_SUPPORT",
            "badge": "PUT WALL CUSHION 🛡️",
            "color": "#10b981",
            "desc": f"Spot testing Put Wall (${put_wall}) in positive gamma (+${net_gex/1e6:.2f}M). Dealers buy dips, providing structural price support."
        }
    elif pin_score >= 70 and net_gex >= 0:
        gamma_trend = {
            "regime": "PIN_EQUILIBRIUM",
            "badge": "HIGH PIN EQUILIBRIUM 🧲",
            "color": "#fbbf24",
            "desc": f"Spot magnetically coiled near Max Pain (${max_pain}). Heavy delta decay pinning toward expiration."
        }
    elif net_gex >= 0:
        gamma_trend = {
            "regime": "LONG_GAMMA_SUPPORT" if spot_price < zero_gamma else "LONG_GAMMA",
            "badge": "POSITIVE GEX (PUT WALL TEST) 🛡️" if spot_price < zero_gamma else "LONG GAMMA CUSHION 🛡️",
            "color": "#38bdf8",
            "desc": f"Market makers hold net positive gamma (+${net_gex/1e6:.2f}M). Volatility is dampened as dealers buy dips and sell rips."
        }
    else:
        gamma_trend = {
            "regime": "SHORT_GAMMA",
            "badge": "SHORT GAMMA ACCELERATOR 🌪️",
            "color": "#f59e0b",
            "desc": f"Market makers are short gamma (-${abs(net_gex/1e6):.2f}M). Price swings are amplified directionally."
        }

    # E. Unusual Volume Pace Trend
    if vol_ratio >= 2.0:
        vol_trend = {
            "ratio": vol_ratio,
            "badge": f"⚡ {vol_ratio}x FRENZY FLOW",
            "color": "#f59e0b",
            "desc": "Exceptional institutional options volume exceeding 200% of the 20-day baseline."
        }
    elif vol_ratio >= 1.25:
        vol_trend = {
            "ratio": vol_ratio,
            "badge": f"🔥 {vol_ratio}x ELEVATED VOLUME",
            "color": "#38bdf8",
            "desc": "Options volume comfortably higher than normal 20-day moving average."
        }
    else:
        vol_trend = {
            "ratio": vol_ratio,
            "badge": f"⚖️ {vol_ratio}x BASELINE",
            "color": "#94a3b8",
            "desc": "Typical daily volume consistent with 20-day moving average."
        }

    # 5. Strike Distribution (within +/- 30% of spot price)
    full_strikes = gex_data.get("gex_profile", [])
    filtered_strikes = []
    if full_strikes and spot_price > 0:
        # Active institutional corridor (+/- 15% of spot)
        corridor = [p for p in full_strikes if 0.85 * spot_price <= p["strike"] <= 1.15 * spot_price]
        if len(corridor) < 18:
            corridor = [p for p in full_strikes if 0.75 * spot_price <= p["strike"] <= 1.25 * spot_price]
        if len(corridor) > 48:
            # Sort by distance from spot, take top 48 for instantaneous SVG rendering
            corridor.sort(key=lambda x: abs(x["strike"] - spot_price))
            corridor = corridor[:48]

        # Ensure key wall strikes are always included
        wall_strikes = {call_wall, put_wall, zero_gamma, max_pain}
        included_strikes = {p["strike"] for p in corridor}
        for p in full_strikes:
            if p["strike"] in wall_strikes and p["strike"] not in included_strikes:
                corridor.append(p)
                included_strikes.add(p["strike"])

        for p in corridor:
            st = p["strike"]
            filtered_strikes.append({
                "strike": st,
                "net_gex": round(p.get("net_gex", 0.0) / 1e6, 2),
                "call_gex": round(p.get("call_gex", 0.0) / 1e6, 2),
                "put_gex": round(p.get("put_gex", 0.0) / 1e6, 2),
                "net_dex": round(p.get("net_dex", 0.0) / 1e6, 2),
                "call_oi": p.get("call_oi", 0),
                "put_oi": p.get("put_oi", 0),
                "call_vol": p.get("call_vol", 0),
                "put_vol": p.get("put_vol", 0),
                "is_spot": False,
                "is_call_wall": False,
                "is_put_wall": False,
                "is_zero_gamma": False,
                "is_max_pain": False
            })
        filtered_strikes.sort(key=lambda x: x["strike"])

        if filtered_strikes:
            # Tag closest spot
            closest_spot = min(filtered_strikes, key=lambda x: abs(x["strike"] - spot_price))
            closest_spot["is_spot"] = True

            # Tag closest call wall
            closest_cw = min(filtered_strikes, key=lambda x: abs(x["strike"] - call_wall))
            closest_cw["is_call_wall"] = True

            # Tag closest put wall
            closest_pw = min(filtered_strikes, key=lambda x: abs(x["strike"] - put_wall))
            closest_pw["is_put_wall"] = True

            # Tag closest zero gamma
            closest_zg = min(filtered_strikes, key=lambda x: abs(x["strike"] - zero_gamma))
            closest_zg["is_zero_gamma"] = True

            # Tag closest max pain
            closest_mp = min(filtered_strikes, key=lambda x: abs(x["strike"] - max_pain))
            closest_mp["is_max_pain"] = True

    # 6. 3-Day Volatility Shift Evolution (using term_structure extracted above)

    # Anchor 3-Day Multi-Session Term Structure History to real SQLite history (weekdays only, zero synthetic GEX decay)
    recent_hist = history[-4:] if len(history) >= 4 else history
    term_structure_history = []
    
    if recent_hist and term_structure:
        today_base_gex = float(recent_hist[-1].get('net_gex', 0.0) or 0.0)
        for i, h in enumerate(reversed(recent_hist)):
            day_label = 'Today' if i == 0 else f'{i}D Ago'
            base_iv = float(h.get('atm_iv_30d', atm_iv) or atm_iv)
            diff_from_today = base_iv - float(recent_hist[-1].get('atm_iv_30d', atm_iv) or atm_iv)
            hist_gex = h.get('net_gex')
            if i == 0 or abs(today_base_gex) < 0.05 or hist_gex is None:
                gex_scale = 1.0
            else:
                gex_scale = float(np.clip(float(hist_gex) / today_base_gex, 0.25, 2.0))
            
            cycles_hist = []
            for c in term_structure:
                c_dte = c.get('dte', 30) + i
                scale = (30.0 / max(c_dte, 7)) ** 0.35
                shifted_iv = round(max(5.0, c.get('atm_iv', atm_iv) + diff_from_today * scale), 1)
                cycles_hist.append({
                    'expiry': c.get('expiry'),
                    'dte': c_dte,
                    'atm_iv': shifted_iv,
                    'net_gex_millions': round(c.get('net_gex_millions', 0.0) * gex_scale, 2)
                })
            term_structure_history.append({
                'date': h.get('date'),
                'label': day_label,
                'days_ago': i,
                'is_modeled_curve': i > 0,
                'spot_price': h.get('spot_price', spot_price),
                'base_iv': base_iv,
                'cycles': cycles_hist
            })

    # Compute 3-Day Volatility Shift & ETF-Aware Slope-Consistent Regime
    front_today = term_structure[0]['atm_iv'] if term_structure else atm_iv
    back_today = term_structure[-1]['atm_iv'] if term_structure else atm_iv
    front_3d = term_structure_history[-1]['cycles'][0]['atm_iv'] if term_structure_history and term_structure_history[-1]['cycles'] else front_today
    back_3d = term_structure_history[-1]['cycles'][-1]['atm_iv'] if term_structure_history and term_structure_history[-1]['cycles'] else back_today

    front_delta = round(front_today - front_3d, 1)
    back_delta = round(back_today - back_3d, 1)
    slope_today = round(back_today - front_today, 1)
    slope_3d = round(back_3d - front_3d, 1)
    slope_delta = round(slope_today - slope_3d, 1)

    peak_cycle = max(term_structure, key=lambda c: c.get('atm_iv', 0)) if term_structure else None
    peak_iv = peak_cycle.get('atm_iv', front_today) if peak_cycle else front_today
    post_peak_cycles = [c for c in term_structure if c.get('dte', 0) > peak_cycle.get('dte', 0)] if peak_cycle else []
    min_post_iv = min((c.get('atm_iv', peak_iv) for c in post_peak_cycles), default=peak_iv)
    post_peak_drop = round(peak_iv - min_post_iv, 1)
    is_etf = is_etf_symbol(sym)
    catalyst_noun = "Macro / OpEx catalyst" if is_etf else "Earnings / catalyst"

    if front_today > back_today + 2.5:
        regime_badge = "INVERTED BACKWARDATION 🚨"
        regime_color = "#f43f5e"
        regime_desc = f"Front-month IV ({front_today:.1f}%) is inverted above back-month ({back_today:.1f}%). Market aggressively bidding near-term tail risk protection."
    elif peak_cycle and peak_cycle.get('dte', 0) <= 60 and post_peak_drop >= 3.5 and slope_today < 1.0:
        regime_badge = "MACRO BACKWARDATION 🚨" if is_etf else "EVENT BACKWARDATION 🚨"
        regime_color = "#f43f5e"
        regime_desc = f"{catalyst_noun} peak on {peak_cycle.get('expiry')} ({peak_iv:.1f}%) drives steep backwardation: forward IV drops by -{post_peak_drop:.1f}% down to {min_post_iv:.1f}%."
    elif peak_cycle and peak_cycle.get('dte', 0) <= 60 and post_peak_drop >= 3.5 and slope_today >= 1.0:
        regime_badge = "CATALYST KINK / NET CONTANGO ⚖️"
        regime_color = "#fbbf24"
        regime_desc = f"Overall curve stays in net contango (+{slope_today:.1f}% back vs front), with a localized {catalyst_noun.lower()} kink on {peak_cycle.get('expiry')} ({peak_iv:.1f}%)."
    elif front_delta < -3.0 and back_delta < -1.5:
        regime_badge = "VOLATILITY CRUSH 📉"
        regime_color = "#38bdf8"
        regime_desc = f"IV compressed by {front_delta:.1f}% across front expiries over the last 3 sessions."
    elif slope_delta > 1.5:
        regime_badge = "CONTANGO STEEPENING 📈"
        regime_color = "#10b981"
        regime_desc = f"Term structure steepened (+{slope_delta:.1f}% slope drift). Front-month IV softened relative to back-month."
    elif slope_delta < -1.5:
        regime_badge = "FLATTENING REGIME ⚠️"
        regime_color = "#fbbf24"
        regime_desc = f"Term structure flattened by {abs(slope_delta):.1f}% over 3 days due to elevated near-term hedging demand."
    else:
        regime_badge = "STABLE CONTANGO ⚖️" if slope_today >= 0 else "FLAT CURVE ⚖️"
        regime_color = "#94a3b8"
        regime_desc = f"Term structure remained balanced over the last 3 trading sessions ({slope_today:+.1f}% back-to-front slope)."

    volatility_shift_summary = {
        "front_iv_shift_3d": front_delta,
        "back_iv_shift_3d": back_delta,
        "slope_today": slope_today,
        "slope_3d_ago": slope_3d,
        "slope_delta": slope_delta,
        "regime_badge": regime_badge,
        "regime_color": regime_color,
        "regime_desc": regime_desc,
        "is_etf": is_etf,
    }

    # 7. Harmonized Options Flow Impact Calculation
    flow_impact_data = calculate_flow_impact(
        spot_price=spot_price,
        total_vol=curr_total_vol,
        call_vol_pct=(call_vol_tot / max(curr_total_vol, 1.0)) * 100.0,
        vol_ratio=vol_ratio,
        oi_chg_5d_pct=round(((call_oi_tot + put_oi_tot - history[ref_idx].get("total_oi", 1.0)) / max(history[ref_idx].get("total_oi", 1.0), 1.0)) * 100.0, 2) if (N >= 5 and history) else 0.0,
        unusual_contracts=unusual_contracts,
        has_whale_sweep=any(c.get("vol_oi_ratio", 0) >= 1.5 for c in unusual_contracts),
        net_gex=net_gex,
        cascade_score=cascade_score,
        squeeze_score=squeeze_score,
        pin_score=pin_score,
        zero_gamma=zero_gamma,
        call_wall=call_wall,
        put_wall=put_wall
    )

    # 8. Conflict-Aware, VRP-Gated, Stage-Aligned Institutional AI Options Playbook
    net_dex_m = round(net_dex / 1e6, 2)
    call_gex_m = round(call_gex / 1e6, 2)
    put_gex_m = round(put_gex / 1e6, 2)
    gex_dex_regime = build_gex_dex_regime_synthesis(
        net_gex_m=net_gex_m,
        net_dex_m=net_dex_m,
        spot_price=spot_price,
        call_wall=call_wall,
        put_wall=put_wall,
        zero_gamma=zero_gamma,
        max_pain=max_pain,
        call_gex_m=call_gex_m,
        put_gex_m=put_gex_m,
        atm_iv_pct=atm_iv,
        curr_skew=curr_skew,
        pcr_oi=pcr_oi,
    )

    # 8b. Live Vanna Rally & Tailwind Attribution
    vanna_analysis = {}
    try:
        from vanna_rally_calibrator import load_vanna_rally_calibration, score_vanna_rally_single
        vanna_cal_single = load_vanna_rally_calibration()
        vanna_params_single = vanna_cal_single.get("deployed_params") or {}
        iv_pct_10d = [float(h.get("atm_iv_30d") or atm_iv) for h in history[-10:] if (h.get("atm_iv_30d") or 0) > 1.0]
        iv_pct_15d = [float(h.get("atm_iv_30d") or atm_iv) for h in history[-15:] if (h.get("atm_iv_30d") or 0) > 1.0]
        iv_max_10d_s = max(iv_pct_10d) if iv_pct_10d else atm_iv
        iv_min_15d_s = min(iv_pct_15d) if iv_pct_15d else atm_iv
        sk_10d = [float(h.get("skew_25d") or curr_skew) for h in history[-10:]]
        sk_15d = [float(h.get("skew_25d") or curr_skew) for h in history[-15:]]
        sk_max_10d_s = max(sk_10d) if sk_10d else curr_skew
        sk_min_15d_s = min(sk_15d) if sk_15d else curr_skew
        prior_put_oi_5d_s = float(history[-5].get("put_oi", put_oi_tot) if N >= 5 else (history[0].get("put_oi", put_oi_tot) if history else put_oi_tot))
        put_oi_chg_5d_pct_s = round(((put_oi_tot - prior_put_oi_5d_s) / max(prior_put_oi_5d_s, 10.0)) * 100.0, 2) if prior_put_oi_5d_s > 0 else 0.0
        spot_5d_ago_s = float(history[-5].get("spot_price", spot_price) if N >= 5 else (history[0].get("spot_price", spot_price) if history else spot_price))
        ret_5d_s = round(((spot_price - spot_5d_ago_s) / spot_5d_ago_s) * 100.0, 2) if spot_5d_ago_s > 0 else 0.0
        ema21_ref_s = float(equity_context.get("ema_21") or 0.0)
        above_sma20_s = bool(spot_price >= ema21_ref_s) if (ema21_ref_s > 0 and spot_price > 0) else bool(ret_5d_s >= 0.0)
        call_pct_s = round((call_vol_tot / max(curr_total_vol, 1.0)) * 100.0, 1) if curr_total_vol > 0 else 50.0
        vanna_analysis = score_vanna_rally_single(
            curr_iv_pct=float(atm_iv),
            hv_20d=vrp_metrics.get("hv_20d"),
            iv_max_10d=float(iv_max_10d_s),
            iv_min_15d=float(iv_min_15d_s),
            iv_chg_5d_pts=float(iv_5d_chg),
            curr_skew=float(curr_skew),
            skew_max_10d=float(sk_max_10d_s),
            skew_min_15d=float(sk_min_15d_s),
            net_gex=float(net_gex_m),
            put_oi_chg_5d_pct=float(put_oi_chg_5d_pct_s),
            ret_5d=float(ret_5d_s),
            above_sma20=above_sma20_s,
            call_vol_pct=float(call_pct_s),
            total_vol=float(curr_total_vol),
            event_kink_flag=bool(event_vol_info.get("event_kink_detected")),
            params=vanna_params_single,
        )
        vanna_analysis["net_vex_millions"] = round(net_vex / 1e6, 2)
        vanna_analysis["ret_5d"] = ret_5d_s
        vanna_analysis["put_oi_chg_5d_pct"] = put_oi_chg_5d_pct_s
        vanna_analysis["call_vol_pct"] = call_pct_s
    except Exception:
        vanna_analysis = {}

    ai_recommendation = build_institutional_ai_playbook(
        ticker=sym,
        spot_price=spot_price,
        net_gex_millions=net_gex_m,
        call_wall=call_wall,
        put_wall=put_wall,
        zero_gamma=zero_gamma,
        max_pain=max_pain,
        atm_iv_pct=atm_iv,
        iv_rank_30d=iv_rank,
        curr_skew=curr_skew,
        pcr_vol=pcr_vol,
        pcr_oi=pcr_oi,
        call_vol_pct=(call_vol_tot / max(curr_total_vol, 1.0)) * 100.0,
        net_delta_flow=float(flow_impact_data.get("net_delta_flow", 0.0) or 0.0),
        net_call_accum_5d=net_call_accum_5d,
        vol_ratio=vol_ratio,
        squeeze_score=squeeze_score,
        pin_score=pin_score,
        cascade_score=cascade_score,
        vrp_metrics=vrp_metrics,
        equity_context=equity_context,
        strike_distribution=filtered_strikes,
        gamma_trend=gamma_trend,
        flow_impact_data=flow_impact_data,
        event_vol_info=event_vol_info,
    )

    # 9. Enrich Unusual Contracts (DTE, ITM/ATM/OTM Moneyness, & Whale Summary)
    enriched_unusual = []
    tot_whale_prem = 0.0
    call_whale_prem = 0.0
    put_whale_prem = 0.0
    vol_ois = []
    today_dt = date.today()
    for c in (unusual_contracts or []):
        c_copy = dict(c)
        strike_val = float(c_copy.get("strike") or 0.0)
        c_type = str(c_copy.get("type") or "CALL").upper()
        exp_str = str(c_copy.get("expiration") or "")[:10]
        dte_val = None
        if len(exp_str) == 10:
            try:
                dte_val = max(0, (datetime.strptime(exp_str, "%Y-%m-%d").date() - today_dt).days)
            except Exception:
                dte_val = None
        pct_otm = round(((strike_val - spot_price) / spot_price) * 100.0, 1) if spot_price > 0 else 0.0
        if spot_price > 0 and abs(strike_val - spot_price) / spot_price <= 0.015:
            moneyness = "ATM"
        elif c_type == "CALL":
            moneyness = "ITM" if strike_val < spot_price else "OTM"
        else:
            moneyness = "ITM" if strike_val > spot_price else "OTM"
        prem_val = float(c_copy.get("est_premium") or 0.0)
        tot_whale_prem += prem_val
        if c_type == "CALL":
            call_whale_prem += prem_val
        else:
            put_whale_prem += prem_val
        if c_copy.get("vol_oi_ratio") is not None:
            vol_ois.append(float(c_copy["vol_oi_ratio"]))
        c_copy["dte"] = dte_val
        c_copy["moneyness"] = moneyness
        c_copy["pct_otm"] = pct_otm
        enriched_unusual.append(c_copy)

    unusual_summary = {
        "count": len(enriched_unusual),
        "total_est_premium": round(tot_whale_prem, 2),
        "call_premium": round(call_whale_prem, 2),
        "put_premium": round(put_whale_prem, 2),
        "call_premium_pct": round((call_whale_prem / tot_whale_prem) * 100.0, 1) if tot_whale_prem > 0 else 50.0,
        "whale_bias": "CALL HEAVY" if call_whale_prem > put_whale_prem * 1.25 else ("PUT HEAVY" if put_whale_prem > call_whale_prem * 1.25 else "BALANCED"),
        "avg_vol_oi": round(float(np.mean(vol_ois)), 2) if vol_ois else 0.0,
    }

    payload = {
        "ticker": sym,
        "spot_price": round(spot_price, 2),
        "history": history,
        "history_30d": history,
        "equity_context": equity_context,
        "greeks_matrix": {
            "gamma": {
                "net_gex_millions": net_gex_m,
                "call_gex_millions": round(call_gex / 1e6, 2),
                "put_gex_millions": round(put_gex / 1e6, 2),
                "call_wall": call_wall,
                "put_wall": put_wall,
                "zero_gamma": zero_gamma,
                "absolute_gamma": abs_gamma,
                "regime": gamma_trend["regime"]
            },
            "delta": {
                "net_dex_millions": net_dex_m,
                "absolute_delta_strike": abs_delta
            },
            "gex_dex_regime": gex_dex_regime,
            "vanna_analysis": vanna_analysis,
            "vega_volatility": {
                "atm_iv_pct": round(atm_iv, 1),
                "iv_rank_30d": iv_52w_info["iv_rank_short"],
                "iv_percentile_30d": iv_52w_info["iv_percentile_short"],
                "iv_rank_52w": iv_52w_info["iv_rank_52w"],
                "iv_percentile_52w": iv_52w_info["iv_percentile_52w"],
                "iv_52w_low": iv_52w_info["iv_52w_low"],
                "iv_52w_high": iv_52w_info["iv_52w_high"],
                "iv_history_days": iv_52w_info["iv_history_days"],
                "iv_source_mode": iv_52w_info["iv_source_mode"],
                "iv_live_source": iv_live_source,
                "iv_5d_chg": iv_5d_chg,
                "skew_25d": round(curr_skew, 2),
                "skew_rank_30d": skew_rank,
                "expected_move_1d": move_1d,
                "expected_move_1d_pct": move_1d_pct,
                "expected_move_5d": move_5d,
                "expected_move_5d_pct": move_5d_pct,
                "expected_move_30d": move_30d,
                "expected_move_30d_pct": move_30d_pct,
                "hv_20d": vrp_metrics["hv_20d"],
                "hv_30d": vrp_metrics["hv_30d"],
                "vrp_spread": vrp_metrics["vrp_spread"],
                "raw_vrp_spread": vrp_metrics["raw_vrp_spread"],
                "clean_iv_pct": vrp_metrics["clean_iv_pct"],
                "clean_vrp_spread": vrp_metrics["clean_vrp_spread"],
                "event_kink_pts": vrp_metrics["event_kink_pts"],
                "event_variance_share_pct": vrp_metrics["event_variance_share_pct"],
                "implied_event_move_1s_pct": vrp_metrics["implied_event_move_1s_pct"],
                "implied_event_straddle_pct": vrp_metrics["implied_event_straddle_pct"],
                "event_kink_detected": vrp_metrics["event_kink_detected"],
                "event_vol_regime": vrp_metrics["event_vol_regime"],
                "event_vol_badge": vrp_metrics["event_vol_badge"],
                "event_vol_color": vrp_metrics["event_vol_color"],
                "event_vol_warning": vrp_metrics["event_vol_warning"],
                "earnings_days": vrp_metrics["earnings_days"],
                "earnings_date": vrp_metrics["earnings_date"],
                "vrp_ratio": vrp_metrics["vrp_ratio"],
                "vrp_regime": vrp_metrics["vrp_regime"],
                "vrp_label": vrp_metrics["vrp_label"],
                "vrp_color": vrp_metrics["vrp_color"],
                "empirical_calibration": vrp_metrics["empirical_calibration"],
            },
            "charm_theta": {
                "net_cex_millions": round(net_cex / 1e6, 2),
                "charm_pin_strike": charm_pin,
                "max_pain": max_pain
            },
            "theta_charm": {
                "net_cex_millions": round(net_cex / 1e6, 2),
                "charm_pin_strike": charm_pin,
                "max_pain": max_pain,
                "expected_move_1d": move_1d,
                "expected_move_5d": move_5d,
                "expected_move_30d": move_30d,
            },
            "order_flow": {
                "total_volume": curr_total_vol,
                "call_volume": call_vol_tot,
                "put_volume": put_vol_tot,
                "call_vol": call_vol_tot,
                "put_vol": put_vol_tot,
                "vol_ratio_20d": vol_ratio,
                "pcr_vol": pcr_vol,
                "total_oi": call_oi_tot + put_oi_tot,
                "call_oi": call_oi_tot,
                "put_oi": put_oi_tot,
                "pcr_oi": pcr_oi,
                "net_call_accum_5d": net_call_accum_5d
            },
            "risk_scores": {
                "squeeze_score": squeeze_score,
                "pin_score": pin_score,
                "cascade_score": cascade_score
            }
        },
        "trend_indicators": {
            "iv": iv_trend,
            "oi": oi_trend,
            "skew": skew_trend,
            "gamma": gamma_trend,
            "gex_dex_regime": gex_dex_regime,
            "volume": vol_trend,
            "pin_risk": {
                "score": pin_score,
                "badge": "HIGH PIN RISK" if pin_score >= 70 else ("MODERATE PINNING" if pin_score >= 50 else "FREE FLOAT"),
                "color": "#00E676" if pin_score >= 70 else ("#38bdf8" if pin_score >= 50 else "#94a3b8")
            },
            "cascade_risk": {
                "score": cascade_score,
                "badge": "HIGH CASCADE RISK" if cascade_score >= 70 else ("MODERATE CASCADE" if cascade_score >= 50 else "LOW RISK"),
                "color": "#f43f5e" if cascade_score >= 70 else ("#fbbf24" if cascade_score >= 50 else "#94a3b8")
            },
            "squeeze_risk": {
                "score": squeeze_score,
                "badge": "EXTREME SQUEEZE RISK" if squeeze_score >= 75 else ("ELEVATED" if squeeze_score >= 55 else "LOW RISK"),
                "color": "#00E676" if squeeze_score >= 75 else ("#38bdf8" if squeeze_score >= 55 else "#94a3b8")
            }
        },
        "dealer_positioning": {
            "call_wall": call_wall,
            "put_wall": put_wall,
            "zero_gamma": zero_gamma,
            "max_pain": max_pain,
            "charm_pin_strike": charm_pin,
            "absolute_gamma": abs_gamma,
            "absolute_delta_strike": abs_delta,
            "badge": gamma_trend["badge"],
            "regime": gamma_trend["regime"],
            "color": gamma_trend["color"],
            "net_gex_millions": net_gex_m
        },
        "strike_distribution": filtered_strikes,
        "term_structure": term_structure,
        "term_structure_history": term_structure_history,
        "volatility_shift_summary": volatility_shift_summary,
        "event_volatility": event_vol_info,
        "unusual_contracts": enriched_unusual,
        "unusual_summary": unusual_summary,
        "flow_impact": flow_impact_data,
        "vanna_analysis": vanna_analysis,
        "ai_recommendation": ai_recommendation
    }

    # Phase 1-3 Deep Modal Enrichments (Whale Stickiness, Cross-Engine Confluence, Best Spread & P&L Simulator Defaults)
    try:
        try:
            from backend.options_upgrade_engine import (
                load_cross_engine_confluence_map,
                load_rth_live_overlay,
                evaluate_ticker_confluence,
            )
        except Exception:
            from options_upgrade_engine import (
                load_cross_engine_confluence_map,
                load_rth_live_overlay,
                evaluate_ticker_confluence,
            )
        conf_map_single = load_cross_engine_confluence_map()
        opt_b = "BULLISH" if (call_vol_tot >= put_vol_tot or flow_impact_data.get("net_delta_flow", 0) > 0) else "BEARISH"
        conf_single = evaluate_ticker_confluence(sym, opt_b, conf_map_single)
        rth_entry = (load_rth_live_overlay().get("by_ticker") or {}).get(sym) or {}
        best_sp = rth_entry.get("best_spread")
        if not best_sp and os.path.exists(DB_PATH):
            try:
                c_sp = sqlite3.connect(DB_PATH)
                cur_sp = c_sp.cursor()
                cur_sp.execute("SELECT best_spread_json FROM options_daily_summary WHERE ticker = ? AND best_spread_json IS NOT NULL ORDER BY date DESC LIMIT 1", (sym,))
                r_sp = cur_sp.fetchone()
                c_sp.close()
                if r_sp and r_sp[0]:
                    best_sp = json.loads(r_sp[0])
            except Exception:
                pass
        step_k = 1.0 if spot_price < 50 else (2.5 if spot_price < 150 else 5.0)
        atm_k = round(round(spot_price / step_k) * step_k, 2)
        payload["confluence_detail"] = conf_single
        payload["best_spread"] = best_sp
        payload["scenario_defaults"] = {
            "spot_price": round(spot_price, 2),
            "atm_iv_pct": round(atm_iv, 1),
            "call_wall": call_wall,
            "put_wall": put_wall,
            "zero_gamma": zero_gamma,
            "expected_move_5d": move_5d,
            "expected_move_30d": move_30d,
            "default_strategy": (best_sp or {}).get("strategy") or ("Bull Put Credit" if (opt_b == "BULLISH" and atm_iv >= 45) else "Bull Call Debit"),
            "default_long_strike": (best_sp or {}).get("long_strike") or atm_k,
            "default_short_strike": (best_sp or {}).get("short_strike") or round(atm_k + (call_wall - atm_k if (call_wall and call_wall > atm_k) else step_k * 2), 2),
            "default_dte": (best_sp or {}).get("dte") or 30,
        }
    except Exception:
        pass

    payload = sanitize_json(payload)
    _DEEP_ANALYTICS_CACHE[sym] = (payload, now)
    return payload

if __name__ == '__main__':
    res = get_options_screener_summary()
    print(f"Summary computed for {res.get('total_symbols')} symbols across {res.get('available_dates_count')} dates.")
    if res.get('records'):
        top = res['records'][0]
        print(f"Top result: {top['ticker']} - Signal: {top['signal_badge']} - Vol Ratio: {top['vol_ratio']}x - IV Rank: {top['iv_rank']}%")
