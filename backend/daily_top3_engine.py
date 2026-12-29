#!/usr/bin/env python3
"""
Daily Top 3 Conviction Stocks Synthesis Engine
==============================================
Fuses 12+ daily institutional scanner engines, applies strict liquidity and
trap vetoes (Distribution, Buying Climax, Phase E Last-Candle Rejection,
Options Event-Vol Kinks, Earnings <=5d, Seasonal Traps), enriches finalists
with Deep Charting S/R & Trade Plans, 10Y Stock DNA, and Ross Haber ADR
Personality, and exports structured JSON + Markdown reports.
"""

from __future__ import annotations

import datetime
import json
import math
import os
import time
from collections import defaultdict
from typing import Any, Dict, List, Optional, Tuple

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(BASE_DIR)
PUBLIC_DIR = os.path.join(PROJECT_DIR, "public")
DATA_DIR = os.path.join(BASE_DIR, "data")
DESKTOP_DIR = "/Users/amitkumar/Desktop"

OUT_PUBLIC_JSON = os.path.join(PUBLIC_DIR, "daily_top3_report.json")
OUT_DATA_JSON = os.path.join(DATA_DIR, "daily_top3_report.json")
OUT_PUBLIC_MD = os.path.join(PUBLIC_DIR, "daily_top3_report.md")
OUT_DESKTOP_MD = os.path.join(DESKTOP_DIR, "Daily_Top_3_Report.md")
TOP3_TG_DEDUP_FILE = os.path.join(DATA_DIR, "daily_top3_tg_sent.json")

SCHEMA_VERSION = 1

ETF_EXCLUSIONS = {
    "SPY", "QQQ", "IWM", "DIA", "MDY", "IVV", "VOO", "VTI", "VEA", "VWO",
    "SMH", "SOXX", "XLK", "XLF", "XLE", "XLV", "XLI", "XLY", "XLP", "XLU",
    "XLB", "XLC", "XLRE", "XBI", "XHB", "XOP", "XRT", "KRE", "KBE", "GDX",
    "GDXJ", "TLT", "IEF", "SHY", "HYG", "LQD", "JNK", "GLD", "SLV", "USO",
    "UNG", "TQQQ", "SQQQ", "SOXL", "SOXS", "UPRO", "SPXU", "SPXS", "UVXY",
    "VXX", "ARKK", "ARKG", "ARKW", "EEM", "EFA", "FXI", "KWEB", "IBIT", "BITO",
    "ETHA", "RSP", "QQQM", "SCHD", "JEPI", "JEPQ",
}


def _sf(val: Any, default: float = 0.0) -> float:
    try:
        if val is None:
            return default
        f = float(val)
        return default if (math.isnan(f) or math.isinf(f)) else f
    except Exception:
        return default


def _si(val: Any, default: int = 0) -> int:
    try:
        if val is None:
            return default
        return int(round(float(val)))
    except Exception:
        return default


def _sanitize_json(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): _sanitize_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_sanitize_json(x) for x in obj]
    if isinstance(obj, float):
        return 0.0 if (math.isnan(obj) or math.isinf(obj)) else obj
    if hasattr(obj, "item"):
        try:
            return _sanitize_json(obj.item())
        except Exception:
            return str(obj)
    return obj


def _atomic_write_json(path: str, payload: Any) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.tmp.{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(_sanitize_json(payload), f, indent=2, allow_nan=False)
    os.replace(tmp, path)


def _atomic_write_text(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.tmp.{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


def _read_json(path: str) -> Any:
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def _is_valid_equity_ticker(sym: str) -> bool:
    if not sym:
        return False
    s = str(sym).upper().strip()
    if s in ETF_EXCLUSIONS:
        return False
    if len(s) > 6 or not s.replace("-", "").replace(".", "").isalnum():
        return False
    return True


def _load_macro_posture() -> Dict[str, Any]:
    mh = _read_json(os.path.join(PUBLIC_DIR, "market_health.json")) or {}
    cur = mh.get("current_health") or {}
    score = round(_sf(cur.get("score_value"), 50.0), 1)
    regime_code = str(cur.get("health_regime") or "SELECTIVE")
    regime_label = str(cur.get("health_regime_label") or cur.get("score_label") or "Selective / Neutral")
    regime_color = str(cur.get("health_regime_color") or "#f59e0b")

    if score >= 68:
        sizing = "Full Risk-On (75–100% normal size on A+ pivots)"
    elif score >= 48:
        sizing = "Constructive Selective (50–75% size • focus on highest-RS leaders)"
    elif score >= 32:
        sizing = "Cautious Choppy Regime (25–50% pilot size • tight invalidation)"
    else:
        sizing = "Defensive Capital Preservation (15–25% tiny pilots / A+ only)"

    return {
        "score": score,
        "regime_code": regime_code,
        "regime_label": regime_label,
        "regime_color": regime_color,
        "recommended_sizing": sizing,
        "historical_context": str(cur.get("historical_context") or ""),
        "issues": list(cur.get("issues_list") or [])[:4],
        "strengths": list(cur.get("strengths_list") or [])[:3],
    }


def _collect_scanner_evidence() -> Tuple[Dict[str, Dict[str, Any]], Dict[str, int]]:
    """Aggregates signals, scores, and trap flags across all cached daily scanners."""
    pool: Dict[str, Dict[str, Any]] = {}
    scanner_counts: Dict[str, int] = {}

    def entry(sym: str) -> Dict[str, Any]:
        s = str(sym).upper().strip()
        if s not in pool:
            pool[s] = {
                "ticker": s,
                "name": "",
                "sector": "",
                "industry": "",
                "market_cap_b": None,
                "avg_vol_20_m": None,
                "price": None,
                "pct_change": None,
                "engines": [],
                "badges": [],
                "vetoes": [],
                "raw_points": 0.0,
                "wyckoff": None,
                "swing": None,
                "squeeze": None,
                "rs": None,
                "intraday": None,
                "ignition": None,
                "clean_uptrend": None,
                "emerging": None,
                "best_acting": None,
                "seasonality": None,
                "elliott": None,
                "options": None,
                "market_profile": None,
            }
        return pool[s]

    def _meta(rec: Dict[str, Any], obj: Dict[str, Any]) -> None:
        if not rec["name"] and (obj.get("name") or obj.get("company_name")):
            rec["name"] = str(obj.get("name") or obj.get("company_name"))
        if not rec["sector"] and obj.get("sector"):
            rec["sector"] = str(obj.get("sector"))
        if not rec["industry"] and obj.get("industry"):
            rec["industry"] = str(obj.get("industry"))
        mc = _sf(obj.get("market_cap_b"))
        if mc > 0 and rec["market_cap_b"] is None:
            rec["market_cap_b"] = round(mc, 1)
        av = _sf(obj.get("avg_vol_20_m"))
        if av > 0 and rec["avg_vol_20_m"] is None:
            rec["avg_vol_20_m"] = round(av, 2)
        px = _sf(obj.get("current_price") or obj.get("price") or obj.get("close"))
        if px > 0 and rec["price"] is None:
            rec["price"] = round(px, 2)
        chg = obj.get("pct_change") if obj.get("pct_change") is not None else obj.get("day_change_pct")
        if chg is None:
            chg = obj.get("change_pct")
        if chg is not None and rec["pct_change"] is None:
            rec["pct_change"] = round(_sf(chg), 2)

    # 1. Wyckoff Method Screener
    wy = _read_json(os.path.join(DATA_DIR, "wyckoff_screener.json")) or {}
    wy_stocks = wy.get("stocks") or []
    scanner_counts["wyckoff"] = len(wy_stocks)
    for row in wy_stocks:
        sym = str(row.get("ticker") or "").upper().strip()
        if not _is_valid_equity_ticker(sym):
            continue
        r = entry(sym)
        _meta(r, row)
        r["wyckoff"] = row
        ps = row.get("primary_setup") or {}
        ph = row.get("phase_letter", "B")
        score = _sf(row.get("wyckoff_score"), 50.0)
        pe = row.get("phase_e_playbook") or {}
        lcr = pe.get("last_candle_rejection") or {}

        if ps.get("direction") == "BEARISH" or ps.get("setup_key") in ("utad", "sow"):
            r["vetoes"].append(f"Wyckoff Distribution ({ps.get('name', 'UTAD/SOW')})")
            continue
        if pe.get("playbook_key") == "CLIMAX_DO_NOT_CHASE":
            r["vetoes"].append("Wyckoff Phase E Buying Climax Risk (stretched + stall/CHoCH)")
            continue
        if lcr.get("is_rejection"):
            r["vetoes"].append(
                f"Wyckoff Phase E Last-Candle Rejection ({lcr.get('pattern', 'Upper Wick')} UW {lcr.get('upper_wick_pct')}%)"
            )
            continue

        if ph in ("C", "D", "E") and score >= 75:
            pts = 18.0 + max(0.0, (score - 75.0) * 0.45)
            r["raw_points"] += pts
            r["engines"].append("wyckoff")
            r["badges"].append({
                "engine": "Wyckoff",
                "label": f"{row.get('wyckoff_phase', 'Phase ' + ph)} · {ps.get('name', 'Markup')} ({int(score)})",
                "tone": "emerald",
                "detail": f"Creek ${round(_sf((row.get('trading_range') or {}).get('creek')), 2)} · Vol Flow {round(_sf((row.get('trading_range') or {}).get('up_down_vol_ratio'), 1.0), 2)}x",
            })

    # 2. 1-3W Swing Trading System
    sw = _read_json(os.path.join(PUBLIC_DIR, "swing_trading_setups.json")) or {}
    sw_list = sw.get("setups") or []
    scanner_counts["swing_1_3w"] = len(sw_list)
    for row in sw_list:
        sym = str(row.get("ticker") or "").upper().strip()
        if not _is_valid_equity_ticker(sym):
            continue
        r = entry(sym)
        _meta(r, row)
        r["swing"] = row
        sc = _sf(row.get("score"), 70.0)
        if sc >= 65:
            r["raw_points"] += 15.0 + max(0.0, (sc - 65.0) * 0.35)
            r["engines"].append("swing_1_3w")
            r["badges"].append({
                "engine": "1-3W Swing",
                "label": f"{row.get('setup_name', 'Swing Setup')} ({sc:.0f})",
                "tone": "cyan",
                "detail": str(row.get("category_badge") or row.get("timeframe") or "5-15D Swing"),
            })

    # 3. RRG_SMA Emerging Leaders
    em = _read_json(os.path.join(PUBLIC_DIR, "emerging_leaders.json")) or {}
    em_list = em.get("candidates") or []
    scanner_counts["rrg_emerging"] = len(em_list)
    for row in em_list:
        sym = str(row.get("ticker") or "").upper().strip()
        if not _is_valid_equity_ticker(sym):
            continue
        r = entry(sym)
        _meta(r, row)
        r["emerging"] = row
        sc = _sf(row.get("score"), 70.0)
        if sc >= 70:
            r["raw_points"] += 14.0 + max(0.0, (sc - 70.0) * 0.35)
            r["engines"].append("rrg_emerging")
            r["badges"].append({
                "engine": "RRG_SMA Leader",
                "label": f"{row.get('tier_label', 'Emerging Leader')} ({sc:.0f})",
                "tone": "emerald",
                "detail": f"Pivot ${round(_sf(row.get('entry_pivot')), 2)} · U/D {round(_sf(row.get('ud_vol_20d')), 2)}x",
            })

    # 4. Apex Squeeze Radar
    sq = _read_json(os.path.join(PUBLIC_DIR, "squeeze_results.json")) or {}
    sq_list = sq.get("all_squeezes") or sq.get("ttm_keltner_squeeze") or []
    scanner_counts["squeeze"] = len(sq_list)
    for row in sq_list:
        sym = str(row.get("ticker") or "").upper().strip()
        if not _is_valid_equity_ticker(sym):
            continue
        if str(row.get("direction") or "BULLISH").upper() != "BULLISH":
            continue
        r = entry(sym)
        _meta(r, row)
        r["squeeze"] = row
        sc = _sf(row.get("composite_score") or row.get("score"), 70.0)
        if sc >= 72:
            r["raw_points"] += 12.0 + max(0.0, (sc - 72.0) * 0.30)
            r["engines"].append("squeeze")
            r["badges"].append({
                "engine": "Squeeze Radar",
                "label": f"{row.get('ttm_label', 'TTM Squeeze')} ({sc:.0f})",
                "tone": "amber",
                "detail": f"Grade {row.get('setup_grade', 'A')} · Squeeze Bars {row.get('squeeze_bars', 0)}",
            })

    # 5. RS Line Scanner (Blue Dots)
    rs = _read_json(os.path.join(PUBLIC_DIR, "rs_scanner_results.json")) or {}
    rs_list = rs.get("results") or []
    scanner_counts["rs_scanner"] = len(rs_list)
    for row in rs_list:
        sym = str(row.get("ticker") or "").upper().strip()
        if not _is_valid_equity_ticker(sym):
            continue
        is_bd = bool(row.get("is_blue_dot") or row.get("is_blue_dot_today"))
        ibd = _sf(row.get("ibd_perf"))
        if not is_bd and ibd < 15.0:
            continue
        # Attach RS metadata only to tracked liquid stocks (avoid flooding 3100 low-cap rows)
        if sym not in pool and not is_bd:
            continue
        r = entry(sym)
        _meta(r, row)
        r["rs"] = row
        if is_bd:
            r["raw_points"] += 11.0
            r["engines"].append("rs_blue_dot")
            r["badges"].append({
                "engine": "RS Blue Dot",
                "label": f"🔵 {row.get('rs_badge', 'RS New High Before Price')}",
                "tone": "blue",
                "detail": f"IBD Perf {ibd:.1f}%",
            })

    # 6. Clean Uptrend (9/13 SMA) & 7. Best Acting Stocks
    cu = _read_json(os.path.join(PUBLIC_DIR, "clean_uptrend_results.json")) or {}
    cu_list = cu.get("stocks") or []
    scanner_counts["clean_uptrend"] = len(cu_list)
    for row in cu_list:
        sym = str(row.get("ticker") or "").upper().strip()
        if not _is_valid_equity_ticker(sym):
            continue
        r = entry(sym)
        _meta(r, row)
        r["clean_uptrend"] = row
        r["raw_points"] += 11.0
        r["engines"].append("clean_uptrend")
        r["badges"].append({
            "engine": "Clean Uptrend",
            "label": "📈 Untangled 9/13 SMA Uptrend",
            "tone": "emerald",
            "detail": f"AvgVol {round(_sf(row.get('avg_vol_20_m')), 2)}M/d",
        })

    ba = _read_json(os.path.join(PUBLIC_DIR, "best_acting_stocks.json")) or {}
    ba_list = ba.get("stocks") or []
    scanner_counts["best_acting"] = len(ba_list)
    for row in ba_list:
        sym = str(row.get("ticker") or "").upper().strip()
        if not _is_valid_equity_ticker(sym):
            continue
        r = entry(sym)
        _meta(r, row)
        r["best_acting"] = row
        sc = _sf(row.get("score"), 80.0)
        if sc >= 82:
            r["raw_points"] += 10.0
            r["engines"].append("best_acting")
            r["badges"].append({
                "engine": "Best Acting",
                "label": f"🎯 Momentum Leader (ADX {round(_sf(row.get('adx')), 1)}, Score {int(sc)})",
                "tone": "cyan",
                "detail": f"RS Alpha +{round(_sf(row.get('rs_outperformance_pct')), 1)}%",
            })

    # 8. Pre-Breakout Ignition
    ig = _read_json(os.path.join(PUBLIC_DIR, "pre_breakout_ignition_results.json")) or {}
    ig_list = ig.get("results") or []
    scanner_counts["ignition"] = len(ig_list)
    for row in ig_list:
        sym = str(row.get("ticker") or "").upper().strip()
        if not _is_valid_equity_ticker(sym):
            continue
        sc = _sf(row.get("ignition_score"))
        if sc < 75.0:
            continue
        r = entry(sym)
        _meta(r, row)
        r["ignition"] = row
        r["raw_points"] += 9.0
        r["engines"].append("ignition")
        r["badges"].append({
            "engine": "Ignition",
            "label": f"🔥 Pre-Breakout Coil ({sc:.0f})",
            "tone": "amber",
            "detail": f"Dist to BO {round(_sf(row.get('dist_to_breakout_pct')), 2)}% · VDU {round(_sf(row.get('vdu_ratio'), 1.0), 2)}",
        })

    # 9. Intraday Radar (incl. 5m SMC Sweep / FVG / IFVG)
    ir = _read_json(os.path.join(PUBLIC_DIR, "intraday_results.json")) or {}
    ir_list = ir.get("results") or []
    scanner_counts["intraday"] = len(ir_list)
    for row in ir_list:
        sym = str(row.get("ticker") or "").upper().strip()
        if not _is_valid_equity_ticker(sym):
            continue
        sc = _sf(row.get("tape_speed_score"))
        if sc < 78.0:
            continue
        r = entry(sym)
        _meta(r, row)
        r["intraday"] = row
        r["raw_points"] += 8.0 + (3.0 if (row.get("smc_patterns") or {}).get("is_smc_combo") else 0.0)
        r["engines"].append("intraday_smc")
        r["badges"].append({
            "engine": "Intraday Tape",
            "label": f"{row.get('playbook_label', 'Intraday Momentum')} ({sc:.0f})",
            "tone": "purple",
            "detail": (row.get("smc_patterns") or {}).get("summary") or f"RVOL {row.get('vol_multiplier', 1.0)}x",
        })

    # 10. Elliott Wave Screener (Bullish Impulse W3/W5)
    ew = _read_json(os.path.join(DATA_DIR, "elliott_wave_screener.json")) or {}
    ew_list = ew.get("stocks") or []
    scanner_counts["elliott_wave"] = len(ew_list)
    for row in ew_list:
        sym = str(row.get("ticker") or "").upper().strip()
        if not _is_valid_equity_ticker(sym):
            continue
        pat = row.get("pattern") or {}
        if str(pat.get("direction") or "BULLISH").upper() == "BEARISH":
            continue
        pk = str(pat.get("pattern_key") or "").lower()
        if sym in pool or "impulse" in pk or "w3" in pk:
            r = entry(sym)
            _meta(r, row)
            r["elliott"] = row
            if "impulse" in pk or "w3" in pk:
                r["raw_points"] += 8.0
                r["engines"].append("elliott_wave")
                r["badges"].append({
                    "engine": "Elliott Wave",
                    "label": f"🌊 {pat.get('stage_badge') or pat.get('pattern_name', 'Impulse Wave')}",
                    "tone": "blue",
                    "detail": str(pat.get("active_wave") or ""),
                })

    # 11. Seasonality Radar (Top Picks + Seasonal Trap Vetoes)
    seas = _read_json(os.path.join(PUBLIC_DIR, "seasonality_results.json")) or {}
    seas_picks = (seas.get("top_picks") or []) + (seas.get("seasonal_breakout_leaders") or [])
    seas_traps = seas.get("seasonal_traps_warning") or []
    scanner_counts["seasonality"] = len(seas_picks)
    seen_seas = set()
    for row in seas_picks:
        sym = str(row.get("ticker") or "").upper().strip()
        if not _is_valid_equity_ticker(sym) or sym in seen_seas:
            continue
        seen_seas.add(sym)
        if sym not in pool and _sf(row.get("score")) < 85:
            continue
        r = entry(sym)
        _meta(r, row)
        r["seasonality"] = row
        s_info = row.get("seasonality") or {}
        win_r = _sf(s_info.get("cur_month_win"))
        avg_r = _sf(s_info.get("cur_month_avg"))
        if win_r >= 60.0 and avg_r > 0:
            r["raw_points"] += 7.0
            r["engines"].append("seasonality")
            r["badges"].append({
                "engine": "Seasonality",
                "label": f"📅 {s_info.get('cur_month_name', 'Month')} {win_r:.0f}% Win ({avg_r:+.1f}% avg)",
                "tone": "cyan",
                "detail": str(row.get("setup_label") or "Seasonal Tailwind"),
            })
    for row in seas_traps:
        sym = str(row.get("ticker") or "").upper().strip()
        if sym in pool:
            pool[sym]["vetoes"].append("Seasonal Trap (<40% historical month win rate & negative return)")

    # 12. Options Intelligence & Vanna/GEX Cache (5795 symbols -> annotate & veto Event-Vol / Earnings traps)
    opt = _read_json(os.path.join(DATA_DIR, "options_screener_summary_cache.json")) or {}
    opt_records = opt.get("records") or []
    scanner_counts["options_intel"] = len(opt_records)
    for row in opt_records:
        sym = str(row.get("ticker") or "").upper().strip()
        if sym not in pool:
            continue
        r = pool[sym]
        r["options"] = row
        ev_reg = str(row.get("event_vol_regime") or "")
        earn_days = row.get("earnings_days")
        if ev_reg == "EVENT_KINK" or (earn_days is not None and 0 <= _sf(earn_days, 999) <= 5):
            r["vetoes"].append(
                f"Options Binary Earnings / Event-Vol Kink Trap (earnings_days={earn_days}, regime={ev_reg})"
            )
            continue

        vanna_score = _sf(row.get("vanna_rally_score"))
        vanna_fuel = _sf(row.get("vanna_fuel_pct"))
        net_gex = _sf(row.get("net_gex"))
        call_pct = _sf(row.get("call_vol_pct"), 50.0)
        flow_sig = str(row.get("flow_signal") or row.get("signal") or "")
        if vanna_score >= 60.0 or (call_pct >= 62.0 and net_gex >= 0):
            r["raw_points"] += 10.0 if vanna_score >= 65.0 else 6.0
            r["engines"].append("options_vanna")
            r["badges"].append({
                "engine": "Options & Vanna",
                "label": f"⚡ Vanna {vanna_fuel:.0f}% · Calls {call_pct:.0f}%",
                "tone": "purple",
                "detail": f"Net GEX ${round(net_gex / 1e6, 2) if abs(net_gex) > 10000 else round(net_gex, 2)}M · {flow_sig or 'Bullish Flow'}",
            })

    # 13. Market Profile & Volume Profile (AMT Engine)
    mp = _read_json(os.path.join(DATA_DIR, "market_profile_screener.json")) or {}
    mp_list = mp.get("stocks") or []
    scanner_counts["market_profile"] = len(mp_list)
    for row in mp_list:
        sym = str(row.get("ticker") or "").upper().strip()
        if not _is_valid_equity_ticker(sym):
            continue
        r = entry(sym)
        _meta(r, row)
        r["market_profile"] = row
        vetoes = list(row.get("vetoes") or [])
        bias = str(row.get("bias") or "")
        amt_sc = _sf(row.get("amt_score"), 50.0)
        if "FAILED_AUCTION_VAH_TRAP" in vetoes or "INTRADAY_TPO_CONFLICT" in vetoes or ("VA_MIGRATING_LOWER" in vetoes and bias == "BEARISH"):
            r["vetoes"].append(f"AMT Failed Auction / TPO Conflict / Lower Value Trap ({', '.join(vetoes[:2])})")
            continue
        if amt_sc >= 74.0 and bias == "BULLISH" and "FAILED_AUCTION_VAH_TRAP" not in vetoes and "INTRADAY_TPO_CONFLICT" not in vetoes:
            pts = 14.0 + min(8.0, max(0.0, (amt_sc - 74.0) * 0.35))
            r["raw_points"] += pts
            r["engines"].append("market_profile")
            lv21 = (row.get("levels_summary") or {}).get("21d") or {}
            r["badges"].append({
                "engine": "Market Profile",
                "label": f"📐 AMT {row.get('playbook_label', 'Balance Breakout')} ({int(amt_sc)})",
                "tone": "cyan",
                "detail": f"21D VA ${lv21.get('val', '—')}–${lv21.get('vah', '—')} · POC Shift {row.get('poc_5d_shift_pct', 0):+.1f}%",
            })

    return pool, scanner_counts


def _build_pick_dossier(
    rank: int,
    rec: Dict[str, Any],
    chart_payload: Dict[str, Any],
    dna_payload: Dict[str, Any],
    pers_payload: Dict[str, Any],
    macro: Dict[str, Any],
) -> Dict[str, Any]:
    sym = rec["ticker"]
    sm = (chart_payload or {}).get("summary_metrics") or {}
    td = (chart_payload or {}).get("trend_diagnostics") or {}
    tp = (chart_payload or {}).get("trade_plan") or {}
    sr_z = (chart_payload or {}).get("sr_zones") or {}
    tt = (chart_payload or {}).get("trend_template") or {}
    ms = (chart_payload or {}).get("marketsurge") or {}
    opt_live = (chart_payload or {}).get("options_intel") or {}

    wy = rec.get("wyckoff") or {}
    pe = wy.get("phase_e_playbook") or {}
    opt = rec.get("options") or {}
    sw = rec.get("swing") or {}
    em = rec.get("emerging") or {}
    seas = rec.get("seasonality") or {}
    intr = rec.get("intraday") or {}

    price = round(_sf(sm.get("last_price") or rec.get("price"), 0.0), 2)
    chg_1d = round(_sf(sm.get("change_1d_pct") if sm.get("change_1d_pct") is not None else rec.get("pct_change"), 0.0), 2)
    atr14 = round(_sf(sm.get("atr_14"), price * 0.025), 2)
    adr20 = round(_sf(sm.get("adr_20_pct"), 2.5), 2)
    stage_code = str(td.get("stage_code") or "Stage 2")
    stage_label = str(td.get("stage_label") or stage_code)
    tt_passed = _si(tt.get("passed"), 0)

    # Harmonize Trade Plan (prefer stepping stone / Phase E playbook or Emerging/Swing/PBPE levels)
    entry_px = round(_sf(pe.get("entry_price") or em.get("entry_pivot") or sw.get("entry_price") or tp.get("entry") or price), 2)
    if entry_px <= 0:
        entry_px = price
    stop_px = round(_sf(pe.get("stop_price") or tp.get("stop_loss") or sw.get("stop_loss") or em.get("stop_loss") or (entry_px - 1.5 * atr14)), 2)
    if stop_px <= 0 or stop_px >= entry_px:
        stop_px = round(max(0.01, entry_px - 1.5 * max(0.05, atr14)), 2)
    risk_dollars = max(0.05, entry_px - stop_px)
    risk_pct = round((risk_dollars / max(0.01, entry_px)) * 100.0, 2)

    t1 = round(_sf(tp.get("target_1") or (entry_px + 2.0 * risk_dollars)), 2)
    if t1 <= entry_px:
        t1 = round(entry_px + 2.0 * risk_dollars, 2)
    t2 = round(_sf(tp.get("profit_target") or (wy.get("trading_range") or {}).get("pf_target_t1") or (entry_px + 3.5 * risk_dollars)), 2)
    if t2 <= t1:
        t2 = round(entry_px + 3.5 * risk_dollars, 2)
    rr_ratio = round((t2 - entry_px) / risk_dollars, 2)

    guardian_ma = str((pers_payload or {}).get("guardian_ma") or (dna_payload or {}).get("personality", {}).get("guardian_ma") or "21-EMA")
    sizing_guidance = str(pe.get("sizing_label") or macro.get("recommended_sizing") or "50–75% selective size")

    # Resistance & Support summaries
    res_list = sr_z.get("resistance_zones") or []
    sup_list = sr_z.get("support_zones") or []
    r1_str = f"${res_list[0].get('mid_price'):.2f} ({res_list[0].get('touches')}x)" if res_list and res_list[0].get("mid_price") else "Blue-Sky / 52W High"
    s1_str = f"${sup_list[0].get('mid_price'):.2f} ({sup_list[0].get('touches')}x)" if sup_list and sup_list[0].get("mid_price") else f"${stop_px:.2f}"

    # 10Y DNA & Ross Haber ADR summary
    arch = (dna_payload or {}).get("archetype") or {}
    best_style = (dna_payload or {}).get("best_entry_style") or {}
    dna_label = str(arch.get("label") or arch.get("name") or (pers_payload or {}).get("tier_label") or "Trending Leader")
    dna_win = _sf(best_style.get("win_rate_pct") or best_style.get("win_rate"))
    best_style_name = str(best_style.get("name") or best_style.get("strategy") or "Pullback / Breakout")
    char_chg = (pers_payload or {}).get("character_change") or {}

    # 5 Structured Reasoning Pillars
    wy_bullets = []
    if wy:
        tr = wy.get("trading_range") or {}
        wy_bullets.append(
            f"Classified as {wy.get('wyckoff_phase')} ({(wy.get('primary_setup') or {}).get('name')}, Score {wy.get('wyckoff_score')}/100) with {tr.get('cause_bars', 0)}b institutional cause."
        )
        wy_bullets.append(
            f"The Creek ${round(_sf(tr.get('creek')), 2)} / The Ice ${round(_sf(tr.get('ice')), 2)} · Up/Down Vol Flow {round(_sf(tr.get('up_down_vol_ratio'), 1.0), 2)}x."
        )
        if pe:
            lcr = pe.get("last_candle_rejection") or {}
            wy_bullets.append(
                f"Phase E Playbook: {pe.get('playbook_label')} | JAC-AVWAP ${pe.get('jac_avwap')} · Last Candle: {lcr.get('badge', '✅ CLEAN')}."
            )
    else:
        wy_bullets.append(f"Chart structure is in {stage_label} with Trend Template {tt_passed}/8 checks passed.")
        if ms and ms.get("pattern_name"):
            wy_bullets.append(f"Pattern detected: {ms.get('pattern_name')} (pivot ${round(_sf(ms.get('buy_point')), 2)}).")

    trend_bullets = [
        f"Stage & RS: {stage_label} · Mansfield RS {round(_sf(sm.get('mansfield_rs')), 2)} · Confluence {tp.get('confluence_score', 75)}/100.",
        f"Nearest Structural Supply (R1): {r1_str} | Nearest Demand Support (S1): {s1_str}.",
    ]
    if rec.get("rs") and rec["rs"].get("is_blue_dot"):
        trend_bullets.append(f"RS Line Blue Dot active: {rec['rs'].get('rs_badge', 'New RS High Before Price')}.")
    if rec.get("clean_uptrend"):
        trend_bullets.append("Qualified for Clean Untangled Uptrend (9/13 SMA institutional smoothness).")
    mp_rec = rec.get("market_profile") or {}
    if mp_rec:
        lv21 = (mp_rec.get("levels_summary") or {}).get("21d") or {}
        trend_bullets.append(
            f"AMT Market Profile: {mp_rec.get('playbook_label')} (Score {mp_rec.get('amt_score')}/100) · "
            f"VA {mp_rec.get('va_migration_state', '').replace('_', ' ')} · 21D VA ${lv21.get('val')}–${lv21.get('vah')} (POC ${lv21.get('poc')})."
        )

    call_pct = round(_sf(opt_live.get("call_vol_pct") or opt.get("call_vol_pct"), 50.0), 1)
    net_gex_m = opt_live.get("net_gex")
    if net_gex_m is None and opt.get("net_gex") is not None:
        raw_g = _sf(opt.get("net_gex"))
        net_gex_m = round(raw_g / 1e6, 2) if abs(raw_g) > 10000 else round(raw_g, 2)
    options_bullets = [
        f"Call Flow Dominance: {call_pct}% calls · Vanna Rally Fuel {round(_sf(opt.get('vanna_fuel_pct')), 1)}% (Score {round(_sf(opt.get('vanna_rally_score')), 1)}).",
        f"Dealer GEX Posture: Net GEX ${net_gex_m if net_gex_m is not None else 0.0}M · Call Wall ${opt_live.get('call_wall') or 'N/A'} · Put Wall ${opt_live.get('put_wall') or 'N/A'}.",
        f"Event-Vol Safety: {opt.get('event_vol_regime', 'CLEAN')} · No imminent <=5D binary earnings trap.",
    ]

    dna_bullets = [
        f"10Y DNA Archetype: {dna_label} | Historical best strategy: {best_style_name}" + (f" ({dna_win:.1f}% win rate)." if dna_win > 0 else "."),
        f"Ross Haber ADR Personality: Effective ADR {round(_sf((pers_payload or {}).get('effective_adr'), adr20), 2)}% · Guardian MA: {guardian_ma} · Regime: {char_chg.get('label', 'Orderly')}.",
    ]
    if seas:
        si = seas.get("seasonality") or {}
        dna_bullets.append(f"Seasonality Tailwind: {si.get('cur_month_name', 'Current Month')} {round(_sf(si.get('cur_month_win')), 0):.0f}% historical win rate ({round(_sf(si.get('cur_month_avg')), 2):+.2f}% avg).")

    risk_bullets = [
        f"Entry ${entry_px:.2f} | Hard Invalidation Stop ${stop_px:.2f} (-{risk_pct:.2f}% risk) | Targets ${t1:.2f} / ${t2:.2f} ({rr_ratio:.1f}:1 R/R).",
        f"Position Sizing: {sizing_guidance} | Macro Score {macro['score']}/100 ({macro['regime_code']}).",
        f"Trailing Protocol: Trail behind {guardian_ma} or fast 8/10 EMA; trim 25–50% if price reaches +3.5 ATR above 20 SMA.",
    ]

    key_risks = []
    if macro["score"] < 48:
        key_risks.append(f"Macro Market Health is {macro['score']}/100 ({macro['regime_label']}) — respect smaller sizing.")
    if net_gex_m is not None and _sf(net_gex_m) < 0:
        key_risks.append("Negative Net GEX amplifies intraday swings; avoid market-chasing wide spikes.")
    if pe and pe.get("is_overextended"):
        key_risks.append(f"Extended +{pe.get('ext_20_atr')} ATR above 20 SMA — strictly obey {pe.get('playbook_label')} reset/pilot rules.")
    if not key_risks:
        key_risks.append(f"Invalidation occurs on decisive daily close below {s1_str} / stop ${stop_px:.2f}.")

    eng_names = ", ".join(b["engine"] for b in rec["badges"][:5])
    executive_thesis = (
        f"Rank #{rank} conviction equity scoring {rec['final_score']:.1f}/100 across {len(rec['engines'])} independent engines ({eng_names}). "
        f"Structurally aligned in {stage_label} ({tt_passed}/8 Trend Template) with clean 10Y DNA ({dna_label}), "
        f"{call_pct}% call flow & {round(_sf(opt.get('vanna_fuel_pct')), 0):.0f}% Vanna fuel, and a verified trap-free setup yielding {rr_ratio:.1f}:1 R/R."
    )

    return {
        "rank": rank,
        "ticker": sym,
        "name": rec.get("name") or sym,
        "sector": rec.get("sector") or "US Equities",
        "industry": rec.get("industry") or "",
        "market_cap_b": rec.get("market_cap_b"),
        "avg_vol_20_m": rec.get("avg_vol_20_m"),
        "price": price,
        "pct_change": chg_1d,
        "conviction_score": round(rec["final_score"], 1),
        "engine_count": len(rec["engines"]),
        "stage_code": stage_code,
        "stage_label": stage_label,
        "tt_score": tt_passed,
        "adr_20_pct": adr20,
        "atr_14": atr14,
        "executive_thesis": executive_thesis,
        "confluence_badges": rec["badges"],
        "reasoning_pillars": {
            "structure_wyckoff": {"title": "Wyckoff & Base Structure", "bullets": wy_bullets},
            "trend_rs_sr": {"title": "Trend, RS & Key S/R Levels", "bullets": trend_bullets},
            "options_gex_vanna": {"title": "Options Flow, GEX & Vanna", "bullets": options_bullets},
            "dna_seasonality": {"title": "10Y Personality DNA & Seasonality", "bullets": dna_bullets},
            "risk_execution": {"title": "Execution & Risk Protocol", "bullets": risk_bullets},
        },
        "trade_plan": {
            "entry": entry_px,
            "stop_loss": stop_px,
            "risk_pct": risk_pct,
            "target_1": t1,
            "target_2": t2,
            "rr_ratio": rr_ratio,
            "trail_ma": guardian_ma,
            "sizing_guidance": sizing_guidance,
            "invalidation_rule": f"Close below ${stop_px:.2f} or breach of {s1_str}",
            "key_risks": key_risks,
        },
        "wyckoff_summary": {
            "phase": wy.get("wyckoff_phase"),
            "setup_name": (wy.get("primary_setup") or {}).get("name"),
            "score": wy.get("wyckoff_score"),
            "playbook": pe.get("playbook_label") if pe else None,
            "last_candle": (pe.get("last_candle_rejection") or {}).get("badge") if pe else None,
        } if wy else None,
        "intraday_smc": (intr.get("smc_patterns") or {}).get("summary") if intr else None,
    }


def _render_markdown(payload: Dict[str, Any]) -> str:
    macro = payload["macro_posture"]
    funnel = payload["scan_funnel"]
    lines: List[str] = [
        f"# Daily Top 3 Conviction Stocks Report ({payload['report_date']})",
        f"_Generated: {payload['generated_at']} | Macro Health: **{macro['score']}/100 ({macro['regime_label']})** | Recommended Sizing: **{macro['recommended_sizing']}**_",
        "",
        "## Scan Funnel Summary",
        f"- **Scanners Fused:** {funnel['scanners_fused']} institutional engines",
        f"- **Unique Liquid Equities Evaluated:** {funnel['unique_stocks_evaluated']}",
        f"- **Multi-Engine Qualified Candidates (>=2 engines):** {funnel['multi_engine_candidates']}",
        f"- **Traps Vetoed (Distribution / Climax / Rejection Candle / Earnings Kink / Seasonal):** {funnel['traps_vetoed']}",
        "",
        "---",
        "",
    ]

    for pick in payload.get("picks") or []:
        tp = pick["trade_plan"]
        mcap_str = f"${pick['market_cap_b']}B" if pick.get("market_cap_b") else "N/A"
        lines.extend([
            f"## #{pick['rank']}. ${pick['ticker']} — {pick['name']} ({pick['sector']})",
            f"**Spot:** `${pick['price']:.2f}` ({pick['pct_change']:+.2f}%) | **Conviction:** `{pick['conviction_score']}/100` (`{pick['engine_count']}` engines) | **Stage:** `{pick['stage_code']}` (`TT {pick['tt_score']}/8`) | **MCap:** `{mcap_str}`",
            "",
            f"> **Thesis:** {pick['executive_thesis']}",
            "",
            "| Entry | Stop Loss | Risk % | Target 1 | Target 2 | R:R | Trail MA | Sizing |",
            "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
            f"| `${tp['entry']:.2f}` | `${tp['stop_loss']:.2f}` | `{tp['risk_pct']:.2f}%` | `${tp['target_1']:.2f}` | `${tp['target_2']:.2f}` | `{tp['rr_ratio']:.1f}:1` | `{tp['trail_ma']}` | {tp['sizing_guidance']} |",
            "",
        ])
        for pillar in (pick.get("reasoning_pillars") or {}).values():
            lines.append(f"### {pillar['title']}")
            for b in pillar.get("bullets") or []:
                lines.append(f"- {b}")
            lines.append("")
        lines.append("**Key Risks:** " + " • ".join(tp.get("key_risks") or []))
        lines.extend(["", "---", ""])

    runners = payload.get("runner_ups") or []
    if runners:
        lines.append("## Runner-Up Watchlist (#4–#6)")
        for ru in runners:
            engs = ", ".join(b["engine"] for b in ru.get("badges") or [])
            lines.append(f"- **${ru['ticker']}** ({ru.get('sector') or 'Equities'}) — Score `{ru['conviction_score']}/100` across {ru['engine_count']} engines ({engs})")
        lines.append("")

    traps = payload.get("vetoed_traps") or []
    if traps:
        lines.append("## Notable Vetoed Traps (Filtered Out for Safety)")
        for trp in traps:
            lines.append(f"- **${trp['ticker']}** ({trp['engine_count']} bullish hits blocked) — **Veto:** {trp['veto_reason']}")
        lines.append("")

    return "\n".join(lines)


def build_daily_top3_telegram_payload(report: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """
    Build structured Telegram webhook payload for Daily Top 3 Conviction Picks.
    Enforces strict >70% conviction gating and attaches Pick #1's complete trading plan
    plus full per-pick levels for all qualified picks.
    """
    if not isinstance(report, dict):
        return None
    raw_picks = report.get("picks") or []
    qualified: List[Dict[str, Any]] = []
    for p in raw_picks:
        if not isinstance(p, dict):
            continue
        conv = float(p.get("conviction_score") or 0.0)
        if conv > 70.0:
            qualified.append(p)

    if not qualified:
        return None

    macro = report.get("macro_posture") or {}
    macro_score = float(macro.get("score") or 0.0)
    macro_label = macro.get("regime_label") or "Neutral"
    macro_sizing = macro.get("recommended_sizing") or "Standard Position Sizing"

    lines: List[str] = [
        f"🏆 DAILY TOP {len(qualified)} CONVICTION PICKS ({report.get('report_date') or ''})",
        f"🏛️ Macro Posture: {macro_label} ({macro_score:.1f}/100) · Sizing: {macro_sizing}",
    ]

    for idx_p, p in enumerate(qualified[:3], start=1):
        sym = str(p.get("ticker") or "").upper()
        px = float(p.get("price") or 0.0)
        conv = float(p.get("conviction_score") or 0.0)
        stage = p.get("stage_code") or "Stage 2"
        tp = p.get("trade_plan") or {}
        entry = float(tp.get("entry") or px)
        stop = float(tp.get("stop_loss") or (entry * 0.96))
        t1 = float(tp.get("target_1") or (entry * 1.06))
        t2 = float(tp.get("target_2") or (entry * 1.12))
        risk_pct = float(tp.get("risk_pct") or 0.0)
        rr = float(tp.get("rr_ratio") or 0.0)
        trail = tp.get("trail_ma") or "21-EMA"
        inval = tp.get("invalidation_rule") or f"Close below ${stop:.2f}"

        lines.append(f"\n#{idx_p} {sym} @ ${px:.2f} | Confidence: {conv:.1f}% · {stage}")
        lines.append(f"• Entry: ${entry:.2f} | Hard Stop: ${stop:.2f} (-{risk_pct:.2f}%) | Trail: {trail}")
        lines.append(f"• T1: ${t1:.2f} | T2: ${t2:.2f} | R:R 1:{rr:.2f}")
        lines.append(f"• Plan: {inval}")

    top = qualified[0]
    top_tp = top.get("trade_plan") or {}
    top_conf = round(float(top.get("conviction_score") or 0.0), 1)
    top_entry = round(float(top_tp.get("entry") or top.get("price") or 0.0), 2)
    top_stop = round(float(top_tp.get("stop_loss") or (top_entry * 0.96)), 2)
    top_t1 = round(float(top_tp.get("target_1") or (top_entry * 1.06)), 2)
    top_t2 = round(float(top_tp.get("target_2") or (top_entry * 1.12)), 2)
    top_risk = round(float(top_tp.get("risk_pct") or 0.0), 2)
    top_rr = round(float(top_tp.get("rr_ratio") or 0.0), 1)

    trade_plan = {
        "direction": "LONG",
        "confidence": top_conf,
        "grade": "A+" if top_conf >= 85.0 else ("A" if top_conf >= 78.0 else "B+"),
        "current_price": round(float(top.get("price") or top_entry), 2),
        "entry_trigger": top_entry,
        "stop_loss": top_stop,
        "risk_pct": top_risk,
        "scalp_target_1": top_t1,
        "runner_target_2": top_t2,
        "t1_pct": round(((top_t1 - top_entry) / max(top_entry, 1e-6)) * 100.0, 2) if top_entry > 0 else 0.0,
        "t2_pct": round(((top_t2 - top_entry) / max(top_entry, 1e-6)) * 100.0, 2) if top_entry > 0 else 0.0,
        "reward_risk": top_rr,
        "key_levels": f"Top Pick #{top.get('rank', 1)} {top.get('ticker')} ({top.get('stage_code') or 'Stage 2'}) · Trail {top_tp.get('trail_ma') or '21-EMA'}",
        "invalidation": top_tp.get("invalidation_rule") or f"Abort below ${top_stop:.2f}; size per {macro_label}.",
        "confidence_reasons": [
            f"#{p.get('rank')} {p.get('ticker')} ({float(p.get('conviction_score') or 0):.1f}%)"
            for p in qualified[:3]
        ],
    }

    return {
        "council": "🏆 DAILY TOP 3 CONVICTION PICKS",
        "source": "morning_briefing",
        "type": "MORNING_BRIEFING",
        "ticker": "TOP3" if len(qualified) > 1 else str(top.get("ticker") or "TOP3"),
        "setup": "\n".join(lines),
        "color": "#f59e0b",
        "confidence": top_conf,
        "direction": "LONG",
        "grade": trade_plan["grade"],
        "trade_plan": trade_plan,
        "send_telegram": True,
    }


def dispatch_daily_top3_telegram(report: Dict[str, Any], force: bool = False) -> bool:
    """Dispatch Daily Top 3 Conviction Picks to Telegram once per trading day (strict >70% gate)."""
    report_date = str(report.get("report_date") or datetime.datetime.now().strftime("%Y-%m-%d"))
    if not force and os.path.exists(TOP3_TG_DEDUP_FILE):
        try:
            with open(TOP3_TG_DEDUP_FILE, "r") as f:
                disk = json.load(f)
            if isinstance(disk, dict) and disk.get("last_sent_date") == report_date:
                print(f"[Daily Top 3] Telegram already sent for {report_date}; skipping duplicate dispatch.")
                return False
        except Exception:
            pass

    payload = build_daily_top3_telegram_payload(report)
    if not payload:
        print("[Daily Top 3] No picks met strict >70% confidence gate; skipping Telegram dispatch.")
        return False

    try:
        import requests
        resp = requests.post("http://127.0.0.1:5000/api/webhook_alert", json=payload, timeout=5)
        if resp.status_code == 200:
            _atomic_write_json(TOP3_TG_DEDUP_FILE, {
                "last_sent_date": report_date,
                "sent_at": datetime.datetime.now().isoformat(),
                "confidence": payload.get("confidence"),
                "tickers": [p.get("ticker") for p in (report.get("picks") or [])[:3]],
            })
            print(f"[Daily Top 3] Telegram alert sent successfully ({len(payload['trade_plan']['confidence_reasons'])} picks >70% conf, top={payload['confidence']:.1f}%).")
            return True
        print(f"[Daily Top 3] Webhook returned HTTP {resp.status_code}: {resp.text[:200]}")
        return False
    except Exception as e:
        print(f"[Daily Top 3] Failed to dispatch Telegram alert: {e}")
        return False


def generate_daily_top3_report(force_refresh: bool = False, send_telegram: bool = False) -> Dict[str, Any]:
    """Synthesizes top 3 institutional stock picks with full multi-engine reasoning and trap vetoes."""
    t0 = time.time()
    if not force_refresh:
        cached = _read_json(OUT_PUBLIC_JSON)
        if cached and cached.get("schema_version") == SCHEMA_VERSION and len(cached.get("picks") or []) == 3:
            return cached

    macro = _load_macro_posture()
    pool, scanner_counts = _collect_scanner_evidence()

    clean_candidates: List[Dict[str, Any]] = []
    vetoed_traps: List[Dict[str, Any]] = []

    for sym, rec in pool.items():
        if rec["vetoes"]:
            if len(rec["engines"]) >= 1:
                vetoed_traps.append({
                    "ticker": sym,
                    "name": rec.get("name") or sym,
                    "sector": rec.get("sector") or "Equities",
                    "price": rec.get("price"),
                    "engine_count": len(set(rec["engines"])),
                    "raw_points": round(rec["raw_points"], 1),
                    "veto_reason": " | ".join(rec["vetoes"][:2]),
                })
            continue

        # Liquidity filter when market cap is known
        mc = rec.get("market_cap_b")
        if mc is not None and mc < 2.0:
            continue

        unique_engines = list(dict.fromkeys(rec["engines"]))
        rec["engines"] = unique_engines
        eng_cnt = len(unique_engines)
        if eng_cnt < 1:
            continue

        # Breadth bonus rewards independent multi-engine confluence without flattening top tiers at 99.2
        breadth_bonus = (eng_cnt - 1) * 7.5
        macro_adj = -2.0 if macro["score"] < 35.0 else (2.5 if macro["score"] >= 65.0 else 0.0)
        final_score = min(99.2, max(45.0, 26.0 + rec["raw_points"] * 0.48 + breadth_bonus + macro_adj))
        rec["final_score"] = round(final_score, 1)
        clean_candidates.append(rec)

    clean_candidates.sort(key=lambda x: (len(x["engines"]), x["final_score"], x["raw_points"]), reverse=True)
    vetoed_traps.sort(key=lambda x: (x["engine_count"], x["raw_points"]), reverse=True)

    # Enforce light sector diversity for Top 3 (max 2 per sector unless >=12pt lead)
    shortlisted: List[Dict[str, Any]] = []
    sector_counts: Dict[str, int] = defaultdict(int)
    deferred: List[Dict[str, Any]] = []
    for cand in clean_candidates:
        sec = (cand.get("sector") or "Other").strip() or "Other"
        if len(shortlisted) < 3 and sector_counts[sec] >= 2:
            deferred.append(cand)
            continue
        shortlisted.append(cand)
        sector_counts[sec] += 1
        if len(shortlisted) >= 9:
            break
    shortlisted.extend(deferred)

    # Enrich top candidates via Deep Charting, 10Y DNA, and Ross Haber ADR Personality
    import sys
    if BASE_DIR not in sys.path:
        sys.path.insert(0, BASE_DIR)
    from deep_charting_engine import build_chart_data_payload
    from historical_dna_engine import calculate_dna
    from stock_personality_engine import get_stock_personality_profile

    picks: List[Dict[str, Any]] = []
    runner_ups: List[Dict[str, Any]] = []

    for rec in shortlisted[:10]:
        sym = rec["ticker"]
        if len(picks) >= 3 and len(runner_ups) >= 3:
            break

        try:
            chart_payload, st = build_chart_data_payload(sym, timeframe="1D", range_param="1Y")
            if st != 200:
                chart_payload = {}
        except Exception:
            chart_payload = {}

        stage_code = str(((chart_payload or {}).get("trend_diagnostics") or {}).get("stage_code") or "")
        # Veto Stage 4 downtrends from Top 3
        if stage_code.startswith("Stage 4"):
            vetoed_traps.append({
                "ticker": sym,
                "name": rec.get("name") or sym,
                "sector": rec.get("sector") or "Equities",
                "price": rec.get("price"),
                "engine_count": len(rec["engines"]),
                "raw_points": round(rec["raw_points"], 1),
                "veto_reason": f"Deep Charting Stage Check ({stage_code} Declining Structure)",
            })
            continue

        if len(picks) < 3:
            try:
                dna_payload = calculate_dna(sym, years=10)
            except Exception:
                dna_payload = {}
            try:
                pers_payload = get_stock_personality_profile(sym)
            except Exception:
                pers_payload = {}

            dossier = _build_pick_dossier(
                rank=len(picks) + 1,
                rec=rec,
                chart_payload=chart_payload,
                dna_payload=dna_payload,
                pers_payload=pers_payload,
                macro=macro,
            )
            picks.append(dossier)
        elif len(runner_ups) < 3:
            runner_ups.append({
                "rank": 3 + len(runner_ups) + 1,
                "ticker": sym,
                "name": rec.get("name") or sym,
                "sector": rec.get("sector") or "Equities",
                "price": rec.get("price"),
                "pct_change": rec.get("pct_change"),
                "conviction_score": rec["final_score"],
                "engine_count": len(rec["engines"]),
                "stage_code": stage_code or "Stage 2",
                "badges": rec["badges"],
            })

    now_dt = datetime.datetime.now()
    payload = _sanitize_json({
        "schema_version": SCHEMA_VERSION,
        "report_date": now_dt.strftime("%Y-%m-%d"),
        "generated_at": now_dt.strftime("%Y-%m-%d %H:%M:%S"),
        "generation_sec": round(time.time() - t0, 2),
        "macro_posture": macro,
        "scan_funnel": {
            "scanners_fused": sum(1 for v in scanner_counts.values() if v > 0),
            "unique_stocks_evaluated": len(pool),
            "multi_engine_candidates": sum(1 for c in clean_candidates if len(c["engines"]) >= 2),
            "clean_candidates": len(clean_candidates),
            "traps_vetoed": len(vetoed_traps),
            "scanner_counts": scanner_counts,
        },
        "picks": picks,
        "runner_ups": runner_ups,
        "vetoed_traps": vetoed_traps[:8],
    })

    md_text = _render_markdown(payload)
    payload["markdown_report"] = md_text

    _atomic_write_json(OUT_PUBLIC_JSON, payload)
    _atomic_write_json(OUT_DATA_JSON, payload)
    _atomic_write_text(OUT_PUBLIC_MD, md_text)
    try:
        _atomic_write_text(OUT_DESKTOP_MD, md_text)
    except Exception:
        pass

    print(
        f"[Daily Top 3 Engine] Generated {len(picks)} conviction picks in {payload['generation_sec']}s: "
        + ", ".join(f"#{p['rank']} {p['ticker']} ({p['conviction_score']})" for p in picks)
    )
    if send_telegram:
        dispatch_daily_top3_telegram(payload)
    return payload


if __name__ == "__main__":
    generate_daily_top3_report(force_refresh=True)
