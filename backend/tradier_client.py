#!/usr/bin/env python3
"""
Shared Tradier Production Real-Time Market & Options Data Client
================================================================
Provides 0-second-delay consolidated US equities quotes, real-time 1m/5m/15m
timesales OHLCV+VWAP bars, 30m RTH Market Profile bars, and live OPRA option
chains + ORATS Greeks via Tradier API.

Zero-429 Smart Protection:
  - Hard 90 req/min local budget (30 rpm headroom below Tradier's 120 rpm limit).
  - Non-blocking priority gate ("interactive" vs "background"): background scans
    yield immediately to Alpaca/yfinance if remaining quota <= 45, and all calls
    yield immediately if remaining quota <= 10 or inside a 429 cooldown window.
  - Multi-tier bounded TTL caches + per-key single-flight locks so multiple
    engines (Market Profile, Footprint, GEX, Live OTF Polling) share responses.
"""
from __future__ import annotations

import datetime as dt
import os
import sys
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import pytz
import requests
from dotenv import load_dotenv
from requests.adapters import HTTPAdapter

ET_TZ = pytz.timezone("America/New_York")

BUDGET_CAP_RPM = 90
_BG_HEADROOM_FLOOR = 45
_INT_HEADROOM_FLOOR = 10
_MAX_CACHE_KEYS = 600

_QUOTE_TTL = 8.0
_TICK_TTL = 15.0
_TS_1M_TTL = 15.0
_TS_MULTI_TTL = 180.0
_EXP_TTL = 21600.0
_CHAIN_TTL = 60.0

_ENV_LOADED = False
_ENV_LOCK = threading.Lock()
_SESSION: Optional[requests.Session] = None
_SESSION_LOCK = threading.Lock()

_CACHE: Dict[str, Tuple[float, Any]] = {}
_CACHE_LOCK = threading.Lock()
_KEY_LOCKS: Dict[str, threading.Lock] = {}
_KEY_LOCKS_GUARD = threading.Lock()


def _ensure_env_loaded() -> None:
    global _ENV_LOADED
    if _ENV_LOADED:
        return
    with _ENV_LOCK:
        if _ENV_LOADED:
            return
        backend_dir = os.path.dirname(os.path.abspath(__file__))
        app_root = os.path.dirname(backend_dir)
        load_dotenv(os.path.join(backend_dir, ".env"))
        load_dotenv(os.path.join(app_root, ".env"))
        _ENV_LOADED = True


def _get_config() -> Tuple[str, str]:
    _ensure_env_loaded()
    key = (os.getenv("TRADIER_API_KEY") or "").strip()
    base = (os.getenv("TRADIER_BASE_URL") or "https://api.tradier.com").strip().rstrip("/")
    return key, base


def is_configured() -> bool:
    key, _ = _get_config()
    return bool(key)


def _get_session() -> requests.Session:
    global _SESSION
    if _SESSION is not None:
        return _SESSION
    with _SESSION_LOCK:
        if _SESSION is None:
            s = requests.Session()
            adapter = HTTPAdapter(pool_connections=16, pool_maxsize=16)
            s.mount("https://", adapter)
            s.mount("http://", adapter)
            _SESSION = s
    return _SESSION


def _get_key_lock(cache_key: str) -> threading.Lock:
    with _KEY_LOCKS_GUARD:
        lk = _KEY_LOCKS.get(cache_key)
        if lk is None:
            if len(_KEY_LOCKS) > _MAX_CACHE_KEYS:
                _KEY_LOCKS.clear()
            lk = threading.Lock()
            _KEY_LOCKS[cache_key] = lk
        return lk


def _cache_get(cache_key: str, ttl: float) -> Tuple[bool, Any]:
    now = time.time()
    with _CACHE_LOCK:
        entry = _CACHE.get(cache_key)
        if entry is not None and (now - entry[0]) < ttl:
            return True, entry[1]
    return False, None


def _cache_set(cache_key: str, val: Any) -> None:
    now = time.time()
    with _CACHE_LOCK:
        if len(_CACHE) >= _MAX_CACHE_KEYS and cache_key not in _CACHE:
            oldest = min(_CACHE.keys(), key=lambda k: _CACHE[k][0])
            _CACHE.pop(oldest, None)
        _CACHE[cache_key] = (now, val)


class _SmartBudgetLimiter:
    """Thread-safe 90 req/min sliding window that yields promptly instead of stalling or hitting 429."""

    def __init__(self, cap_rpm: int = BUDGET_CAP_RPM) -> None:
        self.cap_rpm = cap_rpm
        self._lock = threading.Lock()
        self._ts: deque = deque()

    def count_last_60s(self) -> int:
        now = time.time()
        with self._lock:
            cutoff = now - 60.0
            while self._ts and self._ts[0] < cutoff:
                self._ts.popleft()
            return len(self._ts)

    def acquire_or_yield(self, max_wait_sec: float = 1.8) -> bool:
        deadline = time.time() + max_wait_sec
        while True:
            with self._lock:
                now = time.time()
                cutoff = now - 60.0
                while self._ts and self._ts[0] < cutoff:
                    self._ts.popleft()
                if len(self._ts) < self.cap_rpm:
                    self._ts.append(now)
                    return True
                wait_for = 60.05 - (now - self._ts[0])
            if now >= deadline or wait_for > max_wait_sec:
                return False
            time.sleep(min(0.25, max(0.02, deadline - time.time())))


_LIMITER = _SmartBudgetLimiter(BUDGET_CAP_RPM)
_STATE_LOCK = threading.Lock()
_LAST_STATUS: Dict[str, Any] = {
    "rate_limit_allowed": 120,
    "rate_limit_remaining": None,
    "rate_limit_observed_at": 0.0,
    "cooldown_until": 0.0,
    "last_ok_at": None,
    "last_error": None,
    "cache_hits": 0,
    "cache_misses": 0,
    "yielded_to_fallback_count": 0,
    "rate_limit_429_count": 0,
}


def _bump_stat(field: str, delta: int = 1) -> None:
    with _STATE_LOCK:
        _LAST_STATUS[field] = int(_LAST_STATUS.get(field) or 0) + delta


def _tradier_sym(ticker: str) -> str:
    return str(ticker or "").upper().strip().replace("-", ".")


def _canon_sym(tradier_sym: str) -> str:
    return str(tradier_sym or "").upper().strip().replace(".", "-")


def _should_yield_pre_call(priority: str) -> bool:
    now = time.time()
    with _STATE_LOCK:
        if now < float(_LAST_STATUS.get("cooldown_until") or 0.0):
            return True
        rem = _LAST_STATUS.get("rate_limit_remaining")
        obs_at = float(_LAST_STATUS.get("rate_limit_observed_at") or 0.0)
        if rem is not None and (now - obs_at) <= 60.0:
            floor = _BG_HEADROOM_FLOOR if priority == "background" else _INT_HEADROOM_FLOOR
            if int(rem) <= floor:
                return True
    return False


def _http_get_json(
    path: str,
    params: Optional[Dict[str, Any]] = None,
    timeout: float = 12.0,
    priority: str = "interactive",
) -> Optional[Dict[str, Any]]:
    key, base = _get_config()
    if not key:
        return None
    if _should_yield_pre_call(priority):
        _bump_stat("yielded_to_fallback_count")
        return None
    max_wait = 0.25 if priority == "background" else 1.8
    if not _LIMITER.acquire_or_yield(max_wait_sec=max_wait):
        _bump_stat("yielded_to_fallback_count")
        return None

    url = f"{base}{path}"
    hdrs = {
        "Authorization": f"Bearer {key}",
        "Accept": "application/json",
    }
    try:
        resp = _get_session().get(url, params=params, headers=hdrs, timeout=timeout)
        now = time.time()
        rl_avail = resp.headers.get("X-Ratelimit-Available")
        rl_allow = resp.headers.get("X-Ratelimit-Allowed")
        rl_exp = resp.headers.get("X-Ratelimit-Expiry")
        with _STATE_LOCK:
            if rl_allow is not None:
                try:
                    _LAST_STATUS["rate_limit_allowed"] = int(rl_allow)
                except Exception:
                    pass
            if rl_avail is not None:
                try:
                    _LAST_STATUS["rate_limit_remaining"] = int(rl_avail)
                    _LAST_STATUS["rate_limit_observed_at"] = now
                except Exception:
                    pass

        if resp.status_code == 200:
            with _STATE_LOCK:
                _LAST_STATUS["last_ok_at"] = dt.datetime.now(ET_TZ).strftime("%Y-%m-%d %H:%M:%S ET")
                _LAST_STATUS["last_error"] = None
            return resp.json()

        if resp.status_code == 429:
            cd_until = now + 30.0
            if rl_exp is not None:
                try:
                    exp_s = float(rl_exp)
                    if exp_s > 1e11:
                        exp_s /= 1000.0
                    if exp_s > now:
                        cd_until = min(now + 65.0, exp_s + 1.0)
                except Exception:
                    pass
            with _STATE_LOCK:
                _LAST_STATUS["cooldown_until"] = cd_until
                _LAST_STATUS["rate_limit_429_count"] = int(_LAST_STATUS.get("rate_limit_429_count") or 0) + 1
                _LAST_STATUS["last_error"] = "HTTP 429 (cooling down)"
            return None

        with _STATE_LOCK:
            _LAST_STATUS["last_error"] = f"HTTP {resp.status_code}"
        return None
    except Exception as e:
        with _STATE_LOCK:
            _LAST_STATUS["last_error"] = str(e)[:120]
        return None


def get_status() -> Dict[str, Any]:
    """Returns Tradier connectivity & zero-429 budget telemetry (never exposes API key)."""
    key, base = _get_config()
    now = time.time()
    with _STATE_LOCK:
        snap = dict(_LAST_STATUS)
    return {
        "configured": bool(key),
        "base_url": base,
        "is_production": ("sandbox" not in base.lower()),
        "budget_cap_rpm": BUDGET_CAP_RPM,
        "local_calls_last_60s": _LIMITER.count_last_60s(),
        "rate_limit_allowed": snap.get("rate_limit_allowed") or 120,
        "rate_limit_remaining": snap.get("rate_limit_remaining"),
        "cache_hits": int(snap.get("cache_hits") or 0),
        "cache_misses": int(snap.get("cache_misses") or 0),
        "yielded_to_fallback_count": int(snap.get("yielded_to_fallback_count") or 0),
        "rate_limit_429_count": int(snap.get("rate_limit_429_count") or 0),
        "cooldown_active": bool(now < float(snap.get("cooldown_until") or 0.0)),
        "last_ok_at": snap.get("last_ok_at"),
        "last_error": snap.get("last_error"),
    }


def _as_list(val: Any) -> List[Any]:
    if val is None:
        return []
    if isinstance(val, list):
        return val
    if isinstance(val, dict):
        return [val]
    return []


def _sf(val: Any, default: float = 0.0) -> float:
    try:
        v = float(val)
        return v if np.isfinite(v) else default
    except Exception:
        return default


def get_quotes(
    symbols: List[str],
    priority: str = "interactive",
    max_age_sec: Optional[float] = None,
) -> Dict[str, Dict[str, Any]]:
    """Fetches batched real-time NBBO equity quotes (default 8s TTL cache per symbol, 100/call)."""
    if not is_configured() or not symbols:
        return {}
    clean_map: Dict[str, str] = {}
    out: Dict[str, Dict[str, Any]] = {}
    to_fetch: List[str] = []
    ttl = _QUOTE_TTL if max_age_sec is None else max(0.0, float(max_age_sec))

    for s in symbols:
        orig = str(s or "").upper().strip()
        if not orig:
            continue
        hit, val = _cache_get(f"q:{orig}", ttl)
        if hit and isinstance(val, dict):
            _bump_stat("cache_hits")
            out[orig] = dict(val)
        else:
            tsym = _tradier_sym(orig)
            if tsym not in clean_map:
                clean_map[tsym] = orig
                to_fetch.append(tsym)

    if not to_fetch:
        return out

    for i in range(0, len(to_fetch), 100):
        chunk = to_fetch[i:i + 100]
        _bump_stat("cache_misses")
        j = _http_get_json(
            "/v1/markets/quotes",
            params={"symbols": ",".join(chunk), "greeks": "false"},
            timeout=10.0,
            priority=priority,
        )
        if not isinstance(j, dict):
            continue
        quotes = _as_list((j.get("quotes") or {}).get("quote"))
        for q in quotes:
            tsym = str(q.get("symbol") or "").upper().strip()
            if not tsym:
                continue
            orig = clean_map.get(tsym) or _canon_sym(tsym)
            last_p = _sf(q.get("last"), 0.0)
            bid_p = _sf(q.get("bid"), 0.0)
            ask_p = _sf(q.get("ask"), 0.0)
            prev_c = _sf(q.get("prevclose"), 0.0)
            raw_open = q.get("open")
            trade_ts_ms = _sf(q.get("trade_date"), 0.0)
            bid_ts_ms = _sf(q.get("bid_date"), 0.0)
            ask_ts_ms = _sf(q.get("ask_date"), 0.0)
            quote_ts_ms = max(bid_ts_ms, ask_ts_ms)
            is_ext_nbbo = False
            if bid_p > 0 and ask_p > 0 and ((ask_p - bid_p) / bid_p) < 0.08:
                if (quote_ts_ms > trade_ts_ms + 60_000) or (raw_open is None and trade_ts_ms > 0 and quote_ts_ms > trade_ts_ms):
                    last_p = 0.5 * (bid_p + ask_p)
                    is_ext_nbbo = True
            if last_p <= 0 and bid_p > 0 and ask_p > 0:
                last_p = 0.5 * (bid_p + ask_p)
            if last_p <= 0:
                last_p = _sf(q.get("close"), prev_c)
            if last_p <= 0:
                continue
            raw_chg = _sf(q.get("change_percentage"), 0.0)
            if is_ext_nbbo and prev_c > 0:
                chg_pct = round(((last_p - prev_c) / prev_c) * 100.0, 2)
            else:
                chg_pct = raw_chg
            item = {
                "price": round(last_p, 4),
                "open": _sf(raw_open, last_p),
                "high": _sf(q.get("high"), last_p),
                "low": _sf(q.get("low"), last_p),
                "close": round(last_p, 4),
                "prev_close": prev_c,
                "volume": int(_sf(q.get("volume"), 0.0)),
                "last_volume": int(_sf(q.get("last_volume"), 0.0)),
                "bid": bid_p,
                "ask": ask_p,
                "bidsize": int(_sf(q.get("bidsize"), 0.0)),
                "asksize": int(_sf(q.get("asksize"), 0.0)),
                "bid_shares": int(_sf(q.get("bidsize"), 0.0)),
                "ask_shares": int(_sf(q.get("asksize"), 0.0)),
                "change_pct": chg_pct,
                "is_extended_quote": is_ext_nbbo,
                "quote_ts_ms": int(max(trade_ts_ms, quote_ts_ms)),
                "trade_ts_ms": q.get("trade_date"),
                "source": "TRADIER_LIVE",
            }
            _cache_set(f"q:{orig}", item)
            out[orig] = dict(item)
    return out


def get_timesales_bars(
    symbol: str,
    interval: str = "1min",
    days_back: int = 3,
    session_filter: str = "open",
    priority: str = "interactive",
) -> pd.DataFrame:
    """Fetches real-time Tradier timesales bars normalized to tz-aware America/New_York RTH (with TTL cache)."""
    if not is_configured() or not symbol:
        return pd.DataFrame()
    sym = str(symbol).upper().strip()
    t_sym = _tradier_sym(sym)
    ttl = _TS_1M_TTL if interval == "1min" else _TS_MULTI_TTL
    ckey = f"ts:{sym}:{interval}:{session_filter}"

    hit, val = _cache_get(ckey, ttl)
    if hit and isinstance(val, pd.DataFrame):
        _bump_stat("cache_hits")
        return val.copy()

    with _get_key_lock(ckey):
        hit2, val2 = _cache_get(ckey, ttl)
        if hit2 and isinstance(val2, pd.DataFrame):
            _bump_stat("cache_hits")
            return val2.copy()

        _bump_stat("cache_misses")
        now_et = dt.datetime.now(ET_TZ)
        req_days = max(10, int(days_back)) if interval in ("5min", "15min") else max(2, int(days_back))
        start_dt = (now_et - dt.timedelta(days=req_days)).strftime("%Y-%m-%d 09:30")
        j = _http_get_json(
            "/v1/markets/timesales",
            params={
                "symbol": t_sym,
                "interval": interval,
                "start": start_dt,
                "session_filter": session_filter,
            },
            timeout=12.0,
            priority=priority,
        )
        if not isinstance(j, dict):
            return pd.DataFrame()
        rows = _as_list((j.get("series") or {}).get("data"))
        if not rows:
            return pd.DataFrame()

        df = pd.DataFrame(rows)
        if df.empty or "time" not in df.columns:
            return pd.DataFrame()

        ts_parsed = pd.to_datetime(df["time"], errors="coerce")
        valid = ts_parsed.notna()
        df = df.loc[valid].copy()
        if df.empty:
            return pd.DataFrame()

        idx = pd.DatetimeIndex(ts_parsed.loc[valid])
        if idx.tz is None:
            idx = idx.tz_localize(ET_TZ, ambiguous="infer", nonexistent="shift_forward")
        else:
            idx = idx.tz_convert(ET_TZ)
        df.index = idx

        out = pd.DataFrame(index=df.index)
        out["Open"] = pd.to_numeric(df.get("open"), errors="coerce")
        out["High"] = pd.to_numeric(df.get("high"), errors="coerce")
        out["Low"] = pd.to_numeric(df.get("low"), errors="coerce")
        out["Close"] = pd.to_numeric(df.get("close"), errors="coerce")
        out["Volume"] = pd.to_numeric(df.get("volume"), errors="coerce").fillna(0.0)
        if "vwap" in df.columns:
            out["VWAP"] = pd.to_numeric(df.get("vwap"), errors="coerce")
        if "price" in df.columns:
            px_col = pd.to_numeric(df.get("price"), errors="coerce")
            for col in ("Open", "High", "Low", "Close"):
                out[col] = out[col].fillna(px_col)

        out = out.dropna(subset=["Open", "High", "Low", "Close"]).copy()
        out = out[~out.index.duplicated(keep="last")].sort_index()
        rth = out.between_time("09:30", "15:59").copy()
        _cache_set(ckey, rth)
        return rth.copy()


def get_tick_prints(
    symbol: str,
    minutes_back: int = 15,
    priority: str = "interactive",
) -> List[Dict[str, Any]]:
    """
    Fetch real-time Tradier millisecond trade prints (`interval=tick`, 15s TTL cache)
    for institutional iceberg / hidden reserve size detection.
    """
    if not is_configured() or not symbol:
        return []
    sym = str(symbol).upper().strip()
    t_sym = _tradier_sym(sym)
    mins = max(2, min(60, int(minutes_back or 15)))
    now_et_k = dt.datetime.now(ET_TZ)
    mins_k = now_et_k.hour * 60 + now_et_k.minute
    rth_mode_k = "rth" if (now_et_k.weekday() < 5 and (9 * 60 + 30) <= mins_k <= (16 * 60)) else "close"
    ckey = f"tick:{sym}:{mins}:{rth_mode_k}"

    hit, val = _cache_get(ckey, _TICK_TTL)
    if hit and isinstance(val, list):
        _bump_stat("cache_hits")
        return list(val)

    with _get_key_lock(ckey):
        hit2, val2 = _cache_get(ckey, _TICK_TTL)
        if hit2 and isinstance(val2, list):
            _bump_stat("cache_hits")
            return list(val2)

        _bump_stat("cache_misses")
        now_et = dt.datetime.now(ET_TZ)
        mins_of_day = now_et.hour * 60 + now_et.minute
        is_rth_now = bool(now_et.weekday() < 5 and (9 * 60 + 30) <= mins_of_day <= (16 * 60))

        def _prev_rth_date(ref_dt: dt.datetime, step_back_from_today: bool = False) -> dt.date:
            d = ref_dt.date() - dt.timedelta(days=1 if step_back_from_today else 0)
            while d.weekday() >= 5:
                d -= dt.timedelta(days=1)
            return d

        if is_rth_now:
            rth_open_dt = now_et.replace(hour=9, minute=30, second=0, microsecond=0)
            start_dt_obj = max(rth_open_dt, now_et - dt.timedelta(minutes=mins))
            start_dt = start_dt_obj.strftime("%Y-%m-%d %H:%M")
            j = _http_get_json(
                "/v1/markets/timesales",
                params={
                    "symbol": t_sym,
                    "interval": "tick",
                    "start": start_dt,
                    "session_filter": "open",
                },
                timeout=12.0,
                priority=priority,
            )
            rows = _as_list((j or {}).get("series", {}).get("data")) if isinstance(j, dict) else []
            close_replay = False
        else:
            step_back = bool(now_et.weekday() < 5 and mins_of_day < (9 * 60 + 30))
            rth_day = _prev_rth_date(now_et, step_back_from_today=step_back)
            close_replay = True
            rows = []
            for _attempt in range(3):
                win_start_min = max(9 * 60 + 30, 16 * 60 - min(30, mins))
                sh, sm_v = divmod(win_start_min, 60)
                start_s = f"{rth_day.strftime('%Y-%m-%d')} {sh:02d}:{sm_v:02d}"
                end_s = f"{rth_day.strftime('%Y-%m-%d')} 16:00"
                j2 = _http_get_json(
                    "/v1/markets/timesales",
                    params={
                        "symbol": t_sym,
                        "interval": "tick",
                        "start": start_s,
                        "end": end_s,
                        "session_filter": "open",
                    },
                    timeout=12.0,
                    priority=priority,
                )
                rows = _as_list((j2 or {}).get("series", {}).get("data")) if isinstance(j2, dict) else []
                if rows:
                    break
                rth_day -= dt.timedelta(days=1)
                while rth_day.weekday() >= 5:
                    rth_day -= dt.timedelta(days=1)

        parsed: List[Dict[str, Any]] = []
        for r in rows:
            px = _sf(r.get("price"), _sf(r.get("close"), 0.0))
            vol = int(_sf(r.get("volume"), 0.0))
            if px <= 0 or vol <= 0:
                continue
            parsed.append({
                "ts_ms": int(_sf(r.get("timestamp"), 0.0)),
                "time": str(r.get("time") or ""),
                "price": float(px),
                "volume": vol,
                "is_rth_close_replay": close_replay,
            })
        parsed.sort(key=lambda x: x["ts_ms"])
        if len(parsed) > 15000:
            parsed = parsed[-15000:]
        if parsed:
            _cache_set(ckey, parsed)
        return parsed


def _resample_rth_to_30m(df_bars: pd.DataFrame) -> pd.DataFrame:
    """Aggregates RTH 15m/5m/1m bars into 09:30-aligned 30-minute TPO buckets."""
    if df_bars is None or df_bars.empty:
        return pd.DataFrame()
    buckets: Dict[pd.Timestamp, Dict[str, float]] = {}
    for ts, row in df_bars.sort_index().iterrows():
        mins = ts.hour * 60 + ts.minute
        slot = (mins - (9 * 60 + 30)) // 30
        if slot < 0 or slot >= 13:
            continue
        b_mins = 9 * 60 + 30 + slot * 30
        b_dt = dt.datetime.combine(ts.date(), dt.time(b_mins // 60, b_mins % 60))
        b_ts = pd.Timestamp(b_dt, tz=ET_TZ)
        op_v = float(row["Open"])
        hi_v = float(row["High"])
        lo_v = float(row["Low"])
        cl_v = float(row["Close"])
        vo_v = max(0.0, float(row.get("Volume") or 0.0))
        if b_ts not in buckets:
            buckets[b_ts] = {"Open": op_v, "High": hi_v, "Low": lo_v, "Close": cl_v, "Volume": vo_v}
        else:
            b = buckets[b_ts]
            b["High"] = max(b["High"], hi_v)
            b["Low"] = min(b["Low"], lo_v)
            b["Close"] = cl_v
            b["Volume"] += vo_v

    if not buckets:
        return pd.DataFrame()
    out = pd.DataFrame.from_dict(buckets, orient="index")
    out.index = pd.DatetimeIndex(out.index).tz_convert(ET_TZ)
    return out[["Open", "High", "Low", "Close", "Volume"]].sort_index()


def get_30m_rth_bars(symbol: str, days_back: int = 14, priority: str = "interactive") -> pd.DataFrame:
    """
    Fetches 15m consolidated RTH bars (3m TTL cache) plus live 1m bars (15s TTL cache)
    and aligns them into 09:30-anchored 30m Market Profile buckets.
    """
    if not is_configured() or not symbol:
        return pd.DataFrame()
    df_15m = get_timesales_bars(
        symbol, interval="15min", days_back=max(10, days_back), session_filter="open", priority=priority
    )
    rth_30 = _resample_rth_to_30m(df_15m)

    now_et = dt.datetime.now(ET_TZ)
    today_et = now_et.date()
    df_1m = get_timesales_bars(symbol, interval="1min", days_back=2, session_filter="open", priority=priority)
    if df_1m is not None and not df_1m.empty:
        df_1m_today = df_1m[df_1m.index.date == today_et]
        if not df_1m_today.empty:
            today_30 = _resample_rth_to_30m(df_1m_today)
            if rth_30.empty:
                rth_30 = today_30
            else:
                for b_ts, b_row in today_30.iterrows():
                    if b_ts in rth_30.index:
                        rth_30.loc[b_ts, "High"] = max(float(rth_30.loc[b_ts, "High"]), float(b_row["High"]))
                        rth_30.loc[b_ts, "Low"] = min(float(rth_30.loc[b_ts, "Low"]), float(b_row["Low"]))
                        rth_30.loc[b_ts, "Close"] = float(b_row["Close"])
                        rth_30.loc[b_ts, "Volume"] = max(float(rth_30.loc[b_ts, "Volume"]), float(b_row["Volume"]))
                    else:
                        rth_30.loc[b_ts] = b_row
                rth_30 = rth_30.sort_index()
    return rth_30


def get_option_expirations(symbol: str, priority: str = "interactive") -> List[str]:
    if not is_configured() or not symbol:
        return []
    sym = str(symbol).upper().strip()
    ckey = f"exp:{sym}"
    hit, val = _cache_get(ckey, _EXP_TTL)
    if hit and isinstance(val, list):
        _bump_stat("cache_hits")
        return list(val)

    with _get_key_lock(ckey):
        hit2, val2 = _cache_get(ckey, _EXP_TTL)
        if hit2 and isinstance(val2, list):
            _bump_stat("cache_hits")
            return list(val2)
        _bump_stat("cache_misses")
        j = _http_get_json(
            "/v1/markets/options/expirations",
            params={"symbol": _tradier_sym(sym), "includeAllRoots": "true"},
            timeout=10.0,
            priority=priority,
        )
        if not isinstance(j, dict):
            return []
        dates = _as_list((j.get("expirations") or {}).get("date"))
        out = sorted(str(d)[:10] for d in dates if d)
        if out:
            _cache_set(ckey, out)
        return out


def _fetch_single_expiry_chain(sym: str, exp_str: str, priority: str = "interactive") -> List[Dict[str, Any]]:
    """Fetches and caches (60s TTL) a single expiration OPRA chain with ORATS Greeks."""
    t_sym = _tradier_sym(sym)
    ckey = f"chain:{sym}:{exp_str}"
    hit, val = _cache_get(ckey, _CHAIN_TTL)
    if hit and isinstance(val, list):
        _bump_stat("cache_hits")
        return val

    with _get_key_lock(ckey):
        hit2, val2 = _cache_get(ckey, _CHAIN_TTL)
        if hit2 and isinstance(val2, list):
            _bump_stat("cache_hits")
            return val2

        _bump_stat("cache_misses")
        j = _http_get_json(
            "/v1/markets/options/chains",
            params={"symbol": t_sym, "expiration": exp_str, "greeks": "true"},
            timeout=12.0,
            priority=priority,
        )
        if not isinstance(j, dict):
            return []
        opts = _as_list((j.get("options") or {}).get("option"))
        parsed: List[Dict[str, Any]] = []
        for o in opts:
            strike = _sf(o.get("strike"), 0.0)
            if strike <= 0:
                continue
            otype_raw = str(o.get("option_type") or "").lower().strip()
            if otype_raw not in ("call", "put"):
                continue
            g = o.get("greeks") if isinstance(o.get("greeks"), dict) else {}
            smv_val = _sf(g.get("smv_vol"), 0.0)
            mid_val = _sf(g.get("mid_iv"), 0.0)
            iv_val = smv_val if smv_val > 0 else mid_val
            if iv_val <= 0:
                iv_val = _sf(g.get("ask_iv"), _sf(g.get("bid_iv"), 0.0))
            bid_v = max(0.0, _sf(o.get("bid"), 0.0))
            ask_v = max(0.0, _sf(o.get("ask"), 0.0))
            last_v = _sf(o.get("last"), 0.0)
            if last_v <= 0 and bid_v > 0 and ask_v > 0:
                last_v = 0.5 * (bid_v + ask_v)
            parsed.append({
                "contractSymbol": str(o.get("symbol") or ""),
                "optionType": "calls" if otype_raw == "call" else "puts",
                "strike": strike,
                "expiration": str(o.get("expiration_date") or exp_str)[:10],
                "openInterest": _sf(o.get("open_interest"), 0.0),
                "volume": _sf(o.get("volume"), 0.0),
                "bid": bid_v,
                "ask": ask_v,
                "lastPrice": last_v,
                "impliedVolatility": iv_val if iv_val > 0 else np.nan,
                "smv_vol": smv_val if smv_val > 0 else np.nan,
                "mid_iv": mid_val if mid_val > 0 else np.nan,
                "delta": _sf(g.get("delta"), 0.0),
                "gamma": _sf(g.get("gamma"), 0.0),
                "theta": _sf(g.get("theta"), 0.0),
                "vega": _sf(g.get("vega"), 0.0),
            })
        if parsed:
            _cache_set(ckey, parsed)
        return parsed


def get_live_atm_iv30_smv(
    symbol: str,
    spot_hint: float = 0.0,
    priority: str = "interactive",
) -> Optional[float]:
    """Computes live 30D ATM IV (%) using ORATS smv_vol across ATM strikes (±4% of spot)."""
    if not is_configured() or not symbol:
        return None
    sym = str(symbol).upper().strip()
    spot = float(spot_hint or 0.0)
    if spot <= 0:
        qmap = get_quotes([sym], priority=priority)
        if qmap.get(sym) and qmap[sym].get("price", 0.0) > 0:
            spot = float(qmap[sym]["price"])
    if spot <= 0:
        return None

    exps = get_option_expirations(sym, priority=priority)
    if not exps:
        return None

    today_d = dt.datetime.now(ET_TZ).date()
    cands_14_60: List[Tuple[int, str]] = []
    cands_7_plus: List[Tuple[int, str]] = []
    for e_str in exps:
        try:
            dte = (dt.date.fromisoformat(e_str) - today_d).days
        except Exception:
            continue
        if 14 <= dte <= 60:
            cands_14_60.append((abs(dte - 30), e_str))
        elif dte >= 7:
            cands_7_plus.append((abs(dte - 30), e_str))

    chosen_pool = cands_14_60 or cands_7_plus
    if not chosen_pool:
        return None
    target_exp = min(chosen_pool, key=lambda x: x[0])[1]

    rows = _fetch_single_expiry_chain(sym, target_exp, priority=priority)
    if not rows:
        return None

    ivs: List[float] = []
    for r in rows:
        k = _sf(r.get("strike"), 0.0)
        if k <= 0 or abs(k - spot) / spot > 0.04:
            continue
        v = _sf(r.get("smv_vol"), 0.0)
        if v <= 0:
            v = _sf(r.get("mid_iv"), _sf(r.get("impliedVolatility"), 0.0))
        if 0.03 <= v <= 4.0:
            ivs.append(v)

    if not ivs:
        for r in rows:
            k = _sf(r.get("strike"), 0.0)
            if k <= 0 or abs(k - spot) / spot > 0.08:
                continue
            v = _sf(r.get("smv_vol"), _sf(r.get("impliedVolatility"), 0.0))
            if 0.03 <= v <= 4.0:
                ivs.append(v)

    if not ivs:
        return None
    return round(float(np.median(ivs)) * 100.0, 1)


def get_option_chain_df(
    symbol: str,
    max_dte: int = 50,
    include_far_iv90: bool = False,
    max_expirations: int = 6,
    spot_hint: float = 0.0,
    priority: str = "interactive",
) -> Tuple[Optional[pd.DataFrame], float]:
    """
    Fetches live OPRA option chains + ORATS Greeks across near (0..max_dte) and optional
    60..125 DTE expirations with per-expiry 60s TTL caching. Returns (chain_df, spot_price).
    """
    if not is_configured() or not symbol:
        return None, spot_hint
    sym = str(symbol).upper().strip()

    spot = float(spot_hint or 0.0)
    qmap = get_quotes([sym], priority=priority)
    if qmap.get(sym) and qmap[sym].get("price", 0.0) > 0:
        spot = float(qmap[sym]["price"])

    exps = get_option_expirations(sym, priority=priority)
    if not exps:
        return None, spot

    today_d = dt.datetime.now(ET_TZ).date()
    near_exps: List[str] = []
    far_exps: List[str] = []
    for e_str in exps:
        try:
            dte = (dt.date.fromisoformat(e_str) - today_d).days
        except Exception:
            continue
        if 0 <= dte <= max_dte:
            near_exps.append(e_str)
        elif include_far_iv90 and 60 <= dte <= 125:
            far_exps.append(e_str)

    if not near_exps:
        near_exps = [e for e in exps if e >= today_d.strftime("%Y-%m-%d")][:4]

    if include_far_iv90 and far_exps:
        n_near = max(2, max_expirations - min(2, len(far_exps)))
        sel_exps = near_exps[:n_near] + far_exps[:2]
    else:
        sel_exps = near_exps[:max_expirations]

    all_rows: List[Dict[str, Any]] = []
    workers = min(3, max(1, len(sel_exps)))
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(_fetch_single_expiry_chain, sym, es, priority) for es in sel_exps]
        for fut in as_completed(futs):
            try:
                all_rows.extend(fut.result() or [])
            except Exception:
                pass

    if not all_rows:
        return None, spot
    return pd.DataFrame(all_rows), spot
