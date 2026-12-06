#!/usr/bin/env python3
"""Dry-run the Telegram hours / freshness gates. Never sends a Telegram message."""
from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta

BACKEND = os.path.dirname(os.path.abspath(__file__))
if BACKEND not in sys.path:
    sys.path.insert(0, BACKEND)
MS = "/Users/amitkumar/market-sentinel/scripts"
if MS not in sys.path:
    sys.path.insert(0, MS)

import market_hours

# Prevent agents_engine / pipeline from thinking they should send.
os.environ.setdefault("TELEGRAM_BOT_TOKEN", "")
os.environ.setdefault("TELEGRAM_CHAT_ID", "")


def set_now(iso: str) -> None:
    os.environ["MARKET_HOURS_NOW"] = iso


def clear_now() -> None:
    os.environ.pop("MARKET_HOURS_NOW", None)


def expect(label, cond, detail=""):
    status = "PASS" if cond else "FAIL"
    print(f"  [{status}] {label}" + (f" -- {detail}" if detail else ""))
    return bool(cond)


def main() -> int:
    failed = 0
    cases = [
        ("after close Tue 15:10 CT", "2026-12-01T15:10:00-06:00", False, "AFTERHOURS"),
        ("after close Tue 16:30 CT", "2026-12-01T16:30:00-06:00", False, "AFTERHOURS"),
        ("overnight Wed 03:10 CT (4:10 ET premarket open, still not RTH)", "2026-12-02T03:10:00-06:00", False, "PREMARKET"),
        ("premarket Wed 08:00 CT", "2026-12-02T08:00:00-06:00", False, "PREMARKET"),
        ("in hours Wed 10:00 CT", "2026-12-02T10:00:00-06:00", True, "REGULAR"),
        ("last minute 14:59 CT", "2026-12-01T14:59:00-06:00", True, "REGULAR"),
        ("exactly 15:00 CT close", "2026-12-01T15:00:00-06:00", False, "AFTERHOURS"),
        ("weekend Sat 11:00 CT", "2026-12-05T11:00:00-06:00", False, "CLOSED"),
        ("Thanksgiving 2026 11:00 CT", "2026-11-26T11:00:00-06:00", False, "CLOSED"),
    ]
    print("=== market_hours.is_regular_session / session_label ===")
    for name, iso, want_open, want_sess in cases:
        set_now(iso)
        got = market_hours.is_regular_session()
        sess = market_hours.session_label()
        ok = expect(name, got == want_open and sess == want_sess, f"open={got} session={sess} (want open={want_open} session={want_sess})")
        failed += int(not ok)

    print("=== freshness (prior-session bar vs live bar) ===")
    set_now("2026-12-02T03:10:00-06:00")
    yesterday = datetime.fromisoformat("2026-12-01T16:00:00-05:00")
    ok = expect("3:10 CT rejects Dec 1 16:00 ET bar", not market_hours.is_fresh_timestamp(yesterday, max_age_minutes=15))
    failed += int(not ok)
    set_now("2026-12-02T10:00:00-06:00")
    live = datetime.fromisoformat("2026-12-02T09:55:00-06:00")
    ok = expect("10:00 CT accepts 09:55 CT bar", market_hours.is_fresh_timestamp(live, max_age_minutes=15))
    failed += int(not ok)
    stale = datetime.fromisoformat("2026-12-02T09:30:00-06:00")
    ok = expect("10:00 CT rejects 09:30 CT bar (30m old)", not market_hours.is_fresh_timestamp(stale, max_age_minutes=15))
    failed += int(not ok)

    print("=== agents_engine hours gate ===")
    import agents_engine
    set_now("2026-12-01T15:10:00-06:00")
    ok = expect("agents_engine closed at 15:10 CT", not agents_engine._is_nyse_regular_market_open())
    failed += int(not ok)
    set_now("2026-12-02T10:00:00-06:00")
    ok = expect("agents_engine open at 10:00 CT", agents_engine._is_nyse_regular_market_open())
    failed += int(not ok)

    print("=== agent_council_tracker hours gate ===")
    import agent_council_tracker as act
    set_now("2026-12-01T15:10:00-06:00")
    live, d = act._is_live_market_et()
    ok = expect("council closed at 15:10 CT", live is False, f"date={d}")
    failed += int(not ok)
    set_now("2026-12-02T10:00:00-06:00")
    live, d = act._is_live_market_et()
    ok = expect("council open at 10:00 CT", live is True, f"date={d}")
    failed += int(not ok)

    print("=== market-sentinel _intraday_telegram_allowed ===")
    import run_pipeline
    set_now("2026-12-01T15:10:00-06:00")
    cur = market_hours.now_ct()
    ok_tg, reason = run_pipeline._intraday_telegram_allowed({"horizon": "intraday", "data_status": "FRESH"}, cur)
    ok = expect("pipeline blocks intraday after close", ok_tg is False, reason)
    failed += int(not ok)
    ok_tg, reason = run_pipeline._intraday_telegram_allowed({"horizon": "swing"}, cur)
    ok = expect("pipeline does not blanket-block swing after close", ok_tg is True, reason)
    failed += int(not ok)
    set_now("2026-12-02T10:00:00-06:00")
    cur = market_hours.now_ct()
    ok_tg, reason = run_pipeline._intraday_telegram_allowed(
        {"horizon": "intraday", "data_status": "STALE", "timestamp_cst": "2026-12-02T10:00:00-06:00"},
        cur,
    )
    ok = expect("pipeline blocks STALE intraday even in hours", ok_tg is False, reason)
    failed += int(not ok)
    ok_tg, reason = run_pipeline._intraday_telegram_allowed(
        {"horizon": "intraday", "data_status": "FRESH", "timestamp_cst": "2026-12-02T09:55:00-06:00"},
        cur,
    )
    ok = expect("pipeline allows fresh in-hours intraday (would still not send in this dry-run)", ok_tg is True, reason)
    failed += int(not ok)

    print("=== expert_monitor send_telegram flag (no HTTP) ===")
    import expert_monitor_agent as ema
    # Monkeypatch requests.post so we never hit the webhook either
    sent = []
    ema.requests.post = lambda *a, **k: sent.append((a, k)) or type("R", (), {"status_code": 200})()
    set_now("2026-12-01T15:10:00-06:00")
    sent.clear()
    ema.send_alert("TEST", "Reclaimed 30-Min ORB High ($1.00)")
    flag = sent[0][1]["json"]["send_telegram"] if sent else "NO_CALL"
    ok = expect("send_alert after close sets send_telegram False", flag is False, f"payload={flag}")
    failed += int(not ok)
    set_now("2026-12-02T10:00:00-06:00")
    sent.clear()
    ema.send_alert("TEST", "Reclaimed 30-Min ORB High ($1.00)")
    flag = sent[0][1]["json"]["send_telegram"] if sent else "NO_CALL"
    ok = expect("send_alert in hours sets send_telegram True (webhook only; Telegram still gated at dispatch)", flag is True, f"payload={flag}")
    failed += int(not ok)

    clear_now()
    print()
    if failed:
        print(f"RESULT: {failed} check(s) failed")
        return 1
    print("RESULT: all dry-run checks passed; no Telegram messages were sent")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
