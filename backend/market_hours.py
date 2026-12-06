"""Shared NYSE 23/5 session, regular-hours, holiday, and data-freshness gates.

Supports the 23/5 U.S. equities schedule (America/New_York):
- OVERNIGHT:         21:00–04:00 ET (Sun–Thu evenings into Mon–Fri early AM; >=21:00 rolls to next trade date)
- PREMARKET:         04:00–09:30 ET (Mon–Fri)
- REGULAR:           09:30–16:00 ET (Mon–Fri; core session / options & ORB anchor)
- AFTERHOURS:        16:00–20:00 ET (Mon–Fri)
- MAINTENANCE_PAUSE: 20:00–21:00 ET (Mon–Thu)
- CLOSED:            Fri 20:00 ET -> Sun 21:00 ET, and full NYSE holidays (incl. prior 21:00+ eve)

Optional env MARKET_HOURS_NOW (ISO datetime) overrides the clock for dry-runs;
never used to send live messages.
"""
from __future__ import annotations

import os
from datetime import date, datetime, time as dt_time, timedelta, timezone
from typing import Any, Dict, Optional, Union

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None  # type: ignore

try:
    import pytz
except Exception:
    pytz = None

try:
    import holidays as _holidays
    _NYSE_HOLIDAYS = _holidays.NYSE()
except Exception:
    _NYSE_HOLIDAYS = None

CT_NAME = "America/Chicago"
ET_NAME = "America/New_York"

# Regular session in America/Chicago: 08:30 inclusive, 15:00 exclusive.
RTH_START_MIN_CT = 8 * 60 + 30
RTH_END_MIN_CT = 15 * 60

# Fallback NYSE full-day closures (used if the holidays package is missing).
_NYSE_HOLIDAY_FALLBACK = {
    date(2025, 1, 1), date(2025, 1, 20), date(2025, 2, 17), date(2025, 4, 18),
    date(2025, 5, 26), date(2025, 6, 19), date(2025, 7, 4), date(2025, 9, 1),
    date(2025, 11, 27), date(2025, 12, 25),
    date(2026, 1, 1), date(2026, 1, 19), date(2026, 2, 16), date(2026, 4, 3),
    date(2026, 5, 25), date(2026, 6, 19), date(2026, 7, 3), date(2026, 9, 7),
    date(2026, 11, 26), date(2026, 12, 25),
    date(2027, 1, 1), date(2027, 1, 18), date(2027, 2, 15), date(2027, 3, 26),
    date(2027, 5, 31), date(2027, 6, 18), date(2027, 7, 5), date(2027, 9, 6),
    date(2027, 11, 25), date(2027, 12, 24),
}

DEFAULT_STALE_BAR_MINUTES = 15


def _tz(name: str):
    if ZoneInfo is not None:
        return ZoneInfo(name)
    if pytz is not None:
        return pytz.timezone(name)
    return timezone(timedelta(hours=-6 if "Chicago" in name else -5))


CT = _tz(CT_NAME)
ET = _tz(ET_NAME)


def _parse_override(raw: str) -> datetime:
    dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        if hasattr(CT, "localize"):
            return CT.localize(dt)
        return dt.replace(tzinfo=CT)
    return dt


def now_ct(now: Optional[datetime] = None) -> datetime:
    if now is not None:
        dt = now
    else:
        env = os.environ.get("MARKET_HOURS_NOW", "").strip()
        dt = _parse_override(env) if env else datetime.now(_tz(CT_NAME))
    if dt.tzinfo is None:
        if hasattr(CT, "localize"):
            dt = CT.localize(dt)
        else:
            dt = dt.replace(tzinfo=CT)
    return dt.astimezone(CT)


def _localize_et(dt: datetime) -> datetime:
    """Attach America/New_York tzinfo if naive, or convert if already tz-aware."""
    if dt.tzinfo is None:
        if hasattr(ET, "localize"):
            return ET.localize(dt)
        return dt.replace(tzinfo=ET)
    return dt.astimezone(ET)


def now_et(now: Optional[datetime] = None) -> datetime:
    return now_ct(now).astimezone(ET)


def is_nyse_holiday(d: date) -> bool:
    if _NYSE_HOLIDAYS is not None:
        try:
            return d in _NYSE_HOLIDAYS
        except Exception:
            pass
    return d in _NYSE_HOLIDAY_FALLBACK


def active_trade_date_et(now: Optional[datetime] = None) -> date:
    """Return the trade date in ET: 21:00–23:59 ET belongs to the next calendar day's trade date."""
    dt_et = now_et(now)
    if dt_et.hour >= 21:
        return (dt_et + timedelta(days=1)).date()
    return dt_et.date()


def session_start_et(now: Optional[datetime] = None) -> datetime:
    """Return 21:00 ET at the start of the active (or most recent completed) 23-hour session."""
    dt_et = now_et(now)
    td = active_trade_date_et(dt_et)
    # If inside Fri 20:00 -> Sun 20:59 or holiday/holiday-eve, walk back to last valid trading day.
    for _ in range(10):
        if td.weekday() < 5 and not is_nyse_holiday(td):
            break
        td = td - timedelta(days=1)
    start_naive = datetime.combine(td - timedelta(days=1), dt_time(21, 0, 0))
    return _localize_et(start_naive)


def is_regular_session(now: Optional[datetime] = None) -> bool:
    """True only Mon–Fri, not an NYSE holiday, 08:30 <= t < 15:00 America/Chicago (09:30–16:00 ET)."""
    dt = now_ct(now)
    if dt.weekday() >= 5:
        return False
    if is_nyse_holiday(dt.date()):
        return False
    mins = dt.hour * 60 + dt.minute
    return RTH_START_MIN_CT <= mins < RTH_END_MIN_CT


def session_label(now: Optional[datetime] = None) -> str:
    """Return active 23/5 ET session phase: OVERNIGHT, PREMARKET, REGULAR, AFTERHOURS, MAINTENANCE_PAUSE, or CLOSED."""
    dt_et = now_et(now)
    wd = dt_et.weekday()  # Mon=0 .. Sun=6
    t = dt_et.time()

    if t >= dt_time(21, 0):
        next_day = dt_et.date() + timedelta(days=1)
        if next_day.weekday() < 5 and not is_nyse_holiday(next_day):
            return "OVERNIGHT"
        return "CLOSED"

    if t >= dt_time(20, 0):
        next_day = dt_et.date() + timedelta(days=1)
        if wd < 4 and not is_nyse_holiday(next_day):
            return "MAINTENANCE_PAUSE"
        return "CLOSED"

    if wd >= 5 or is_nyse_holiday(dt_et.date()):
        return "CLOSED"
    if t < dt_time(4, 0):
        return "OVERNIGHT"
    if t < dt_time(9, 30):
        return "PREMARKET"
    if t < dt_time(16, 0):
        return "REGULAR"
    return "AFTERHOURS"


def is_23x5_session_open(now: Optional[datetime] = None) -> bool:
    """True during any active 23/5 trading phase (OVERNIGHT, PREMARKET, REGULAR, AFTERHOURS)."""
    return session_label(now) in ("OVERNIGHT", "PREMARKET", "REGULAR", "AFTERHOURS")


def session_metadata(now: Optional[datetime] = None) -> Dict[str, Any]:
    """Return structured 23/5 session telemetry for APIs and UI headers."""
    dt_et = now_et(now)
    label = session_label(dt_et)
    return {
        "session": label,
        "is_23x5_open": label in ("OVERNIGHT", "PREMARKET", "REGULAR", "AFTERHOURS"),
        "is_regular": is_regular_session(dt_et),
        "trade_date": active_trade_date_et(dt_et).isoformat(),
        "et_time": dt_et.strftime("%Y-%m-%d %H:%M:%S ET"),
        "session_start_et": session_start_et(dt_et).isoformat(),
        "schedule_mode": "23x5",
    }


def is_fresh_timestamp(
    ts: Union[datetime, str, None],
    max_age_minutes: int = DEFAULT_STALE_BAR_MINUTES,
    now: Optional[datetime] = None,
) -> bool:
    """True if ts belongs to the current 23/5 trade date and is not older than max_age_minutes."""
    if ts is None:
        return False
    if isinstance(ts, str):
        try:
            ts = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        except Exception:
            return False
    if not isinstance(ts, datetime):
        try:
            ts = ts.to_pydatetime()
        except Exception:
            return False
    current = now_et(now)
    ts_et = _localize_et(ts)
    if active_trade_date_et(ts_et) != active_trade_date_et(current):
        return False
    age = current - ts_et
    return timedelta(0) <= age <= timedelta(minutes=max(1, int(max_age_minutes)))


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser(description="Dry-run the shared 23/5 market-hours gate.")
    p.add_argument("--now", default=os.environ.get("MARKET_HOURS_NOW", ""), help="ISO datetime override")
    args = p.parse_args()
    if args.now:
        os.environ["MARKET_HOURS_NOW"] = args.now
    dt = now_ct()
    meta = session_metadata(dt)
    meta["now_ct"] = dt.isoformat()
    meta["is_nyse_holiday"] = is_nyse_holiday(active_trade_date_et(dt))
    print(meta)
