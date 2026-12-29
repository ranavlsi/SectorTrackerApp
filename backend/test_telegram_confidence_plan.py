#!/usr/bin/env python3
"""
Dry-run verification for Telegram >70% confidence gate & complete trading plan formatter.
Never sends real Telegram messages (`TELEGRAM_BOT_TOKEN` cleared for dry-run).
"""

import os
import sys
import unittest

os.environ["TELEGRAM_BOT_TOKEN"] = ""
os.environ["TELEGRAM_CHAT_ID"] = ""
os.environ["MARKET_HOURS_NOW"] = "2026-12-15T11:30:00-06:00"  # Active Tuesday RTH

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
BACKEND = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
if BACKEND not in sys.path:
    sys.path.insert(0, BACKEND)

import server
import intraday_engine as ie
import macro_news_watcher as mnw


import daily_top3_engine as dte


class TestTelegramConfidenceAndPlan(unittest.TestCase):
    def _sample_item(self, side="BULL"):
        is_bull = side == "BULL"
        return {
            "ticker": "NVDA" if is_bull else "AMD",
            "current_price": 125.50,
            "vwap": 124.80 if is_bull else 126.40,
            "pmh": 125.40 if is_bull else 127.00,
            "pml": 123.50,
            "orb_pivot": 125.30,
            "orb_low": 124.20,
            "tape_speed_score": 89.2,
            "confluence_count": 3,
            "confluence_engines": ["INTRADAY", "RS", "OPTIONS"],
            "vol_multiplier": 2.4,
            "clv": 0.85 if is_bull else 0.15,
            "rs_rating": 91 if is_bull else 28,
            "pivot_flash_tier": "BREAKING_NOW",
            "setup_grade": "A+",
            "smc_patterns": {"is_smc_combo": True},
            "chart_patterns": {
                "primary": {
                    "type": "FLAG" if is_bull else "SYM_TRI",
                    "side": "BULL" if is_bull else "BEAR",
                    "status": "BREAKING",
                    "quality_score": 86,
                    "breakout_level": 125.40 if is_bull else 125.60,
                    "measured_target": 131.00 if is_bull else 118.00,
                }
            },
            "options_flow": {
                "flow_impact_score": 78.0,
                "level_setup_badge": "BREAKOUT FLOW",
                "call_wall": 130.0,
                "put_wall": 120.0,
            },
            "trade_plan": {
                "entry_trigger": 125.50,
                "stop_loss": 123.80,
                "scalp_target_1": 128.56,
                "runner_target_2": 130.94,
            },
        }

    def test_strict_70_confidence_gate(self):
        for cat_fields in (
            {"source": "intraday_radar", "type": "INTRADAY_RADAR", "council": "🎯 INTRADAY EXPERT"},
            {"source": "premarket", "type": "PREMARKET_BRIEFING", "council": "🌅 PREMARKET BRIEFING"},
            {"source": "macro_data", "type": "MACRO_DATA", "council": "🏛️ MACRO DATA"},
            {"source": "finance_news", "type": "FINANCE_NEWS", "council": "📰 FINANCE NEWS"},
        ):
            for bad_conf in (None, 45, 69.9, 70, 70.0):
                al = dict(cat_fields, ticker="SPY", setup="Test setup", send_telegram=True)
                if bad_conf is not None:
                    al["confidence"] = bad_conf
                self.assertFalse(
                    server.should_dispatch_telegram(al),
                    f"Expected block for {cat_fields['type']} with confidence={bad_conf}",
                )
            for good_conf in (70.1, 75, 88.5):
                al = dict(cat_fields, ticker="SPY", setup="Test setup", send_telegram=True, confidence=good_conf)
                self.assertTrue(
                    server.should_dispatch_telegram(al),
                    f"Expected allow for {cat_fields['type']} with confidence={good_conf}",
                )

        # Disallowed source stays blocked even with 99% confidence
        self.assertFalse(
            server.should_dispatch_telegram(
                {"source": "agent_council", "ticker": "SPY", "confidence": 99.0, "send_telegram": True}
            )
        )

    def test_intraday_long_and_short_plans(self):
        conf_l, plan_l = ie._compute_intraday_alert_plan_and_confidence(self._sample_item("BULL"), "NEAR_PIVOT_BREAKING_NOW", "LONG")
        self.assertGreater(conf_l, 70.0)
        self.assertEqual(plan_l["direction"], "LONG")
        self.assertLess(plan_l["stop_loss"], plan_l["entry_trigger"])
        self.assertLess(plan_l["entry_trigger"], plan_l["scalp_target_1"])
        self.assertLess(plan_l["scalp_target_1"], plan_l["runner_target_2"])
        self.assertGreater(plan_l["risk_pct"], 0.0)
        self.assertGreaterEqual(plan_l["reward_risk"], 1.5)

        conf_s, plan_s = ie._compute_intraday_alert_plan_and_confidence(self._sample_item("BEAR"), "INTRADAY_PATTERN_TRI", "SHORT")
        self.assertGreater(conf_s, 70.0)
        self.assertEqual(plan_s["direction"], "SHORT")
        self.assertGreater(plan_s["stop_loss"], plan_s["entry_trigger"])
        self.assertGreater(plan_s["entry_trigger"], plan_s["scalp_target_1"])
        self.assertGreater(plan_s["scalp_target_1"], plan_s["runner_target_2"])
        self.assertGreater(plan_s["risk_pct"], 0.0)
        self.assertGreaterEqual(plan_s["reward_risk"], 1.5)

    def test_telegram_message_formatting_contains_complete_plan(self):
        conf_l, plan_l = ie._compute_intraday_alert_plan_and_confidence(self._sample_item("BULL"), "NEAR_PIVOT_BREAKING_NOW", "LONG")
        alert = {
            "source": "intraday_radar",
            "type": "INTRADAY_RADAR",
            "council": "🎯 INTRADAY EXPERT",
            "ticker": "NVDA",
            "setup": "[NEAR_PIVOT_BREAKING_NOW_PMH] PMH Breakout & Hold <$125>",
            "confidence": conf_l,
            "direction": plan_l["direction"],
            "grade": plan_l["grade"],
            "trade_plan": plan_l,
        }
        html = server.format_telegram_alert_message(alert)
        self.assertLess(len(html), 4000)
        for token in (
            "INTRADAY RADAR ALERT",
            "Confidence:",
            "COMPLETE TRADING PLAN",
            "Direction:",
            "Entry Trigger:",
            "Hard Stop Loss:",
            "Target 1 (Scale 50%):",
            "Target 2 (Runner):",
            "Risk / Reward:",
            "Key Levels:",
            "Invalidation / Mgmt:",
            "&lt;$125&gt;",
        ):
            self.assertIn(token, html)

    def test_macro_news_scoring_and_plan(self):
        conf_m, dir_m, plan_m = mnw.score_news_confidence_and_plan(
            "MACRO_DATA",
            "CPI surprises cooler than expected ahead of FOMC decision",
            ["CPI", "FOMC"],
            ["SPY"],
        )
        self.assertGreater(conf_m, 70.0)
        self.assertEqual(dir_m, "LONG")
        if plan_m is not None:
            self.assertIn("stop_loss", plan_m)
            self.assertIn("scalp_target_1", plan_m)

    def test_daily_top3_payload_and_gate(self):
        # All picks <= 70% must be blocked (returns None)
        low_report = {
            "report_date": "2026-12-15",
            "macro_posture": {"score": 55.0, "regime_label": "Neutral", "recommended_sizing": "Standard"},
            "picks": [
                {"rank": 1, "ticker": "AAA", "price": 50.0, "conviction_score": 68.5, "stage_code": "Stage 2A", "trade_plan": {"entry": 50.0, "stop_loss": 47.5, "target_1": 54.5, "target_2": 58.0, "risk_pct": 5.0, "rr_ratio": 1.8}},
            ],
        }
        self.assertIsNone(dte.build_daily_top3_telegram_payload(low_report))

        # Picks > 70% pass gate and produce complete trading plan HTML
        good_report = {
            "report_date": "2026-12-15",
            "macro_posture": {"score": 62.0, "regime_label": "Constructive", "recommended_sizing": "Normal"},
            "picks": [
                {"rank": 1, "ticker": "MCD", "price": 287.52, "conviction_score": 86.4, "stage_code": "Stage 2B", "trade_plan": {"entry": 287.52, "stop_loss": 276.9, "target_1": 298.14, "target_2": 306.1, "risk_pct": 3.69, "rr_ratio": 1.75, "trail_ma": "23-EMA", "invalidation_rule": "Close below $276.90"}},
                {"rank": 2, "ticker": "LOW", "price": 100.0, "conviction_score": 70.0, "stage_code": "Stage 2A", "trade_plan": {"entry": 100.0, "stop_loss": 95.0, "target_1": 109.0, "target_2": 116.0, "risk_pct": 5.0, "rr_ratio": 1.8}},
            ],
        }
        payload = dte.build_daily_top3_telegram_payload(good_report)
        self.assertIsNotNone(payload)
        self.assertEqual(payload["source"], "morning_briefing")
        self.assertGreater(payload["confidence"], 70.0)
        self.assertTrue(server.should_dispatch_telegram(payload))
        self.assertNotIn("LOW @", payload["setup"])
        html = server.format_telegram_alert_message(payload)
        self.assertIn("COMPLETE TRADING PLAN", html)
        self.assertIn("MCD", html)
        self.assertLessEqual(len(html), 4096)

    def test_html_safe_truncation_under_4096(self):
        long_lines = "\n".join([f"{i}. Ticker {i} long analysis line with details & levels" for i in range(1, 140)])
        alert = {
            "source": "premarket",
            "type": "PREMARKET_BRIEFING",
            "ticker": "MARKET",
            "setup": long_lines,
            "confidence": 85.0,
            "direction": "LONG",
            "trade_plan": {
                "direction": "LONG",
                "confidence": 85.0,
                "entry_trigger": 100.0,
                "stop_loss": 95.0,
                "scalp_target_1": 109.0,
                "runner_target_2": 116.0,
                "risk_pct": 5.0,
                "reward_risk": 3.2,
                "invalidation": "Break below $95.00",
            },
        }
        html = server.format_telegram_alert_message(alert)
        self.assertLessEqual(len(html), 4096)
        self.assertEqual(html.count("<b>"), html.count("</b>"))
        self.assertIn("...[Truncated]", html)


if __name__ == "__main__":
    unittest.main(verbosity=2)
