"""
Institutional Intraday Intelligence Engine Helpers (Phases 1-3)
==================================================================
Additive, zero-dependency-break modules for:
1. U-Curve Time-of-Day Normalized RVol (TOD-RVol)
2. Live Intraday Market Regime, Breadth & Sector Tailwind Cockpit
3. Microstructure Fusion (Footprint CVD/Delta + Icebergs + Market Profile OTF + GEX + NBBO Spread)
4. Persistent Session Signal Ledger & Playbook Hit-Rate Scorecard

Python 3.9 compatible typing throughout.
"""

from datetime import datetime
import json
import math
import os
from typing import Any, Dict, List, Optional, Tuple

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "backend", "data")
SIGNAL_LEDGER_FILE = os.path.join(DATA_DIR, "intraday_signal_ledger.json")

BENCHMARK_ETFS: List[str] = ["SPY", "QQQ", "IWM"]
SECTOR_ETFS: List[str] = [
    "SMH", "XLK", "XLF", "XLE", "XLV", "XLI", "XLY", "XLP", "XLU", "XLB", "XLRE", "XLC"
]
BENCHMARK_AND_SECTOR_ETFS: List[str] = BENCHMARK_ETFS + SECTOR_ETFS

SECTOR_ETF_LABELS: Dict[str, str] = {
    "SMH": "Semis",
    "XLK": "Tech",
    "XLF": "Financials",
    "XLE": "Energy",
    "XLV": "Healthcare",
    "XLI": "Industrials",
    "XLY": "Cons Disc",
    "XLP": "Staples",
    "XLU": "Utilities",
    "XLB": "Materials",
    "XLRE": "Real Est",
    "XLC": "Comm Svcs",
}

SECTOR_ETF_MAP: Dict[str, str] = {
    "TECHNOLOGY": "XLK",
    "INFORMATION TECHNOLOGY": "XLK",
    "SEMICONDUCTORS": "SMH",
    "SEMICONDUCTOR": "SMH",
    "FINANCIAL SERVICES": "XLF",
    "FINANCIALS": "XLF",
    "FINANCIAL": "XLF",
    "ENERGY": "XLE",
    "HEALTHCARE": "XLV",
    "HEALTH CARE": "XLV",
    "INDUSTRIALS": "XLI",
    "CONSUMER CYCLICAL": "XLY",
    "CONSUMER DISCRETIONARY": "XLY",
    "CONSUMER DEFENSIVE": "XLP",
    "CONSUMER STAPLES": "XLP",
    "UTILITIES": "XLU",
    "BASIC MATERIALS": "XLB",
    "MATERIALS": "XLB",
    "REAL ESTATE": "XLRE",
    "COMMUNICATION SERVICES": "XLC",
    "COMMUNICATIONS": "XLC",
}

# Piecewise-linear intraday cumulative volume U-curve over 390 regular minutes (09:30 -> 16:00 ET)
_UCURVE_ANCHORS: List[Tuple[int, float]] = [
    (0, 0.00),     # 09:30
    (30, 0.21),    # 10:00 (21% of daily vol in first 30m)
    (120, 0.45),   # 11:30
    (270, 0.66),   # 14:00 (midday lull)
    (360, 0.84),   # 15:30
    (390, 1.00),   # 16:00 close
]


def _sf(val: Any, default: float = 0.0) -> float:
    try:
        if val is None:
            return default
        f = float(val)
        if math.isnan(f) or math.isinf(f):
            return default
        return f
    except Exception:
        return default


def resolve_sector_etf(sector_name: Optional[str], industry_name: Optional[str] = None) -> str:
    ind_u = str(industry_name or "").upper().strip()
    if "SEMICONDUCTOR" in ind_u:
        return "SMH"
    sec_u = str(sector_name or "").upper().strip()
    if sec_u in SECTOR_ETF_MAP:
        return SECTOR_ETF_MAP[sec_u]
    for key, etf in SECTOR_ETF_MAP.items():
        if key in sec_u or sec_u in key:
            return etf
    return "XLK" if "TECH" in sec_u else "SPY"


def compute_tod_volume_fraction(now_est: Optional[datetime] = None) -> Tuple[float, int]:
    """Returns (expected_cumulative_vol_fraction, minutes_elapsed_since_0930)."""
    if now_est is None:
        return 1.0, 390
    mins_since_mid = now_est.hour * 60 + now_est.minute
    open_mins = 9 * 60 + 30
    close_mins = 16 * 60
    if mins_since_mid <= open_mins:
        return 0.04, 0
    if mins_since_mid >= close_mins:
        return 1.0, 390
    elapsed = mins_since_mid - open_mins
    for i in range(1, len(_UCURVE_ANCHORS)):
        t0, f0 = _UCURVE_ANCHORS[i - 1]
        t1, f1 = _UCURVE_ANCHORS[i]
        if elapsed <= t1:
            span = max(1, t1 - t0)
            frac = f0 + ((elapsed - t0) / float(span)) * (f1 - f0)
            return max(0.03, min(1.0, frac)), elapsed
    return 1.0, 390


def compute_tod_rvol(
    curr_vol: float,
    avg_vol_20: float,
    session_phase: str = "REGULAR",
    now_est: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Computes Time-of-Day U-curve normalized RVOL."""
    avg_v = max(1.0, _sf(avg_vol_20, 1.0))
    cur_v = max(0.0, _sf(curr_vol, 0.0))
    phase = str(session_phase or "REGULAR").upper()

    if phase in ("PREMARKET", "OVERNIGHT"):
        exp_frac = 0.08
        elapsed = 0
        expected_vol = max(1.0, avg_v * exp_frac)
        raw_tod = cur_v / expected_vol
    elif phase in ("AFTERHOURS", "CLOSED"):
        exp_frac = 1.0
        elapsed = 390
        expected_vol = avg_v
        raw_tod = cur_v / expected_vol
    else:
        exp_frac, elapsed = compute_tod_volume_fraction(now_est)
        expected_vol = max(1.0, avg_v * max(0.05, exp_frac))
        raw_tod = cur_v / expected_vol

    tod_rvol = round(max(0.1, min(15.0, raw_tod)), 2)
    return {
        "tod_rvol": tod_rvol,
        "tod_expected_pct": round(exp_frac * 100.0, 1),
        "minutes_elapsed": elapsed,
    }


def compute_market_regime_and_sectors(
    etf_quotes: Dict[str, Dict[str, Any]],
    breadth_stats: Dict[str, Any],
    mp_ctx: Optional[Dict[str, Any]] = None,
    opt_ctx: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Builds Phase 1 Intraday Market Regime, Breadth, Index Benchmarks, and Sector Tailwind Heatstrip."""
    opt_ctx = opt_ctx or {}
    mp_ctx = mp_ctx or {}

    spy_q = etf_quotes.get("SPY") or {}
    spy_chg = round(_sf(spy_q.get("day_change_pct"), 0.0), 2)
    spy_price = round(_sf(spy_q.get("price"), 0.0), 2)
    spy_vwap = round(_sf(spy_q.get("vwap"), spy_price), 2)
    spy_above_vwap = bool(spy_price > 0 and spy_price >= spy_vwap)

    spy_opt = opt_ctx.get("SPY") or {}
    spy_net_gex = round(_sf(spy_opt.get("net_gex"), 0.0), 2)

    spy_mp = (mp_ctx.get("SPY") or {}).get("tpo_summary") or {}
    spy_otf_state = str(spy_mp.get("control_state") or "").upper()
    spy_otf_label = spy_mp.get("control_short") or spy_mp.get("control_label") or ""

    pct_above_vwap = round(_sf(breadth_stats.get("pct_above_vwap"), 50.0), 1)
    advancers = int(breadth_stats.get("advancers") or 0)
    decliners = int(breadth_stats.get("decliners") or 0)
    hod_count = int(breadth_stats.get("hod_count") or 0)
    lod_count = int(breadth_stats.get("lod_count") or 0)

    if (spy_chg >= 0.55 and pct_above_vwap >= 58.0) or spy_chg >= 0.85:
        regime_code = "TREND_UP"
        regime_label = "🟢 OTF Trend Up Day"
        favored_style = "MOMENTUM_LONG"
        regime_color = "#10b981"
        regime_guidance = (
            "Broad accumulation & SPY trend expansion — favor ORB Breakouts, PMH/HOD Thrusts & VWAP Pullback Longs."
        )
    elif (spy_chg <= -0.55 and pct_above_vwap <= 42.0) or spy_chg <= -0.85:
        regime_code = "TREND_DOWN"
        regime_label = "🔴 OTF Trend Down Day"
        favored_style = "MOMENTUM_SHORT"
        regime_color = "#f43f5e"
        regime_guidance = (
            "Heavy index distribution — favor ORB/VWAP/LOD Breakdown Shorts or selective RS leaders showing +Alpha vs SPY."
        )
    elif abs(spy_chg) < 0.50 and (spy_net_gex > 0 or (42.0 <= pct_above_vwap <= 58.0)):
        regime_code = "GEX_PIN_CHOP"
        regime_label = "🟡 Positive-GEX Pin / Chop"
        favored_style = "MEAN_REVERSION_SWEEP"
        regime_color = "#f59e0b"
        regime_guidance = (
            "Dealer pinning & range-bound tape — avoid chasing late breakouts; favor Liquidity Sweeps, IFVG Reclaims & Wall Fades."
        )
    else:
        regime_code = "ROTATIONAL_MIXED"
        regime_label = "🔵 Rotational / Stock-Picker Tape"
        favored_style = "SELECTIVE_RS"
        regime_color = "#38bdf8"
        regime_guidance = (
            "Mixed index breadth with sharp sector rotation — trade highest Relative Strength LONGs and weakest Sector Breakdown SHORTs."
        )

    indices: List[Dict[str, Any]] = []
    for tk in BENCHMARK_ETFS:
        q = etf_quotes.get(tk) or {}
        px = round(_sf(q.get("price"), 0.0), 2)
        vw = round(_sf(q.get("vwap"), px), 2)
        o_info = opt_ctx.get(tk) or {}
        indices.append({
            "ticker": tk,
            "price": px,
            "day_change_pct": round(_sf(q.get("day_change_pct"), 0.0), 2),
            "vwap": vw,
            "above_vwap": bool(px > 0 and px >= vw),
            "net_gex_m": round(_sf(o_info.get("net_gex"), 0.0), 2),
            "call_vol_pct": round(_sf(o_info.get("call_vol_pct"), 50.0), 1) if o_info.get("call_vol_pct") is not None else None,
        })

    sector_heatstrip: List[Dict[str, Any]] = []
    sector_lookup: Dict[str, float] = {}
    for etf in SECTOR_ETFS:
        q = etf_quotes.get(etf) or {}
        px = round(_sf(q.get("price"), 0.0), 2)
        chg = round(_sf(q.get("day_change_pct"), 0.0), 2)
        sector_lookup[etf] = chg
        if px > 0:
            sector_heatstrip.append({
                "etf": etf,
                "label": SECTOR_ETF_LABELS.get(etf, etf),
                "price": px,
                "day_change_pct": chg,
                "rel_vs_spy_pct": round(chg - spy_chg, 2),
            })
    sector_heatstrip.sort(key=lambda x: x["day_change_pct"], reverse=True)

    return {
        "regime_code": regime_code,
        "regime_label": regime_label,
        "regime_color": regime_color,
        "favored_style": favored_style,
        "regime_guidance": regime_guidance,
        "spy_price": spy_price,
        "spy_day_change_pct": spy_chg,
        "spy_vwap": spy_vwap,
        "spy_above_vwap": spy_above_vwap,
        "spy_net_gex_m": spy_net_gex,
        "spy_otf_control": spy_otf_state or None,
        "spy_otf_label": spy_otf_label or None,
        "breadth": {
            "pct_above_vwap": pct_above_vwap,
            "advancers": advancers,
            "decliners": decliners,
            "hod_count": hod_count,
            "lod_count": lod_count,
        },
        "indices": indices,
        "sector_heatstrip": sector_heatstrip,
        "sector_lookup": sector_lookup,
    }


def get_regime_score_adjustment(regime_code: str, direction: str, playbook_type: str) -> float:
    """Adjusts setup priority cleanly by [-5.0..+5.0] based on active market regime."""
    reg = str(regime_code or "ROTATIONAL_MIXED").upper()
    dir_u = str(direction or "LONG").upper()
    pb = str(playbook_type or "").upper()

    momentum_pbs = {"ORB_IGNITION", "PMH_BREAKOUT", "HOD_THRUST", "ORB_BREAKDOWN", "LOD_BREAKDOWN"}
    mean_rev_pbs = {"LIQUIDITY_SWEEP", "IFVG_FLIP", "VWAP_RECLAIM", "VWAP_REJECT", "WALL_PIN_BREAK"}

    if reg == "TREND_UP":
        if dir_u == "LONG":
            return 4.5 if pb in momentum_pbs else 2.5
        return -3.5
    if reg == "TREND_DOWN":
        if dir_u == "SHORT":
            return 4.5 if pb in momentum_pbs else 2.5
        return -3.5
    if reg == "GEX_PIN_CHOP":
        if pb in mean_rev_pbs:
            return 3.5
        if pb in momentum_pbs:
            return -2.5
        return 0.5
    return 1.0 if pb in (momentum_pbs | mean_rev_pbs | {"UNUSUAL_FLOW_LEVEL", "CHART_PATTERN"}) else 0.0


def evaluate_microstructure_alignment(
    sym: str,
    direction: str,
    curr_price: float,
    fp_info: Optional[Dict[str, Any]] = None,
    mp_info: Optional[Dict[str, Any]] = None,
    opt_info: Optional[Dict[str, Any]] = None,
    nbbo_info: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Phase 2: Cross-engine microstructure fusion combining:
      - Footprint Order-Flow (Net Delta %, CVD slope, Stacked Buy/Sell, Iceberg Wall)
      - Market Profile OTF vs Day Traders Control & VA Migration
      - GEX Dealer Regime (+GEX Pin vs -GEX Accel)
      - Tradier NBBO Bid-Ask Spread Liquidity Guardrail
    """
    fp_info = fp_info or {}
    mp_info = mp_info or {}
    opt_info = opt_info or {}
    nbbo_info = nbbo_info or {}
    dir_u = str(direction or "LONG").upper()

    # 1. Footprint Order-Flow
    fp_bias = str(fp_info.get("bias") or "").upper()
    of_score = round(_sf(fp_info.get("of_score"), 0.0), 1)
    net_delta_pct = round(_sf(fp_info.get("net_delta_pct"), 0.0), 2) if fp_info else None
    cvd_slope = str(fp_info.get("cvd_slope") or "").upper() or None
    stacked_buy = int(fp_info.get("stacked_buy_count") or 0)
    stacked_sell = int(fp_info.get("stacked_sell_count") or 0)
    ice_top = fp_info.get("iceberg_top") if isinstance(fp_info.get("iceberg_top"), dict) else None

    ice_side = str(ice_top.get("side") or "").upper() if ice_top else None
    ice_price = round(_sf(ice_top.get("price"), 0.0), 2) if ice_top else None
    ice_status = str(ice_top.get("status") or "HOLDING").upper() if ice_top else None
    ice_holding = bool(ice_top and ice_status != "BROKEN")
    ice_dist_pct = (
        round(((ice_price - curr_price) / max(0.01, curr_price)) * 100.0, 2)
        if ice_price and curr_price > 0 else None
    )
    ice_near = bool(ice_dist_pct is not None and abs(ice_dist_pct) <= 2.0)

    # 2. Market Profile OTF vs Day Traders
    tpo_sum = mp_info.get("tpo_summary") if isinstance(mp_info.get("tpo_summary"), dict) else {}
    otf_state = str(tpo_sum.get("control_state") or "").upper() or None
    otf_short = tpo_sum.get("control_short") or None
    otf_conf = int(tpo_sum.get("otf_confidence") or 0) if tpo_sum.get("otf_confidence") is not None else None
    va_state = mp_info.get("va_migration_state") or None
    day_type = tpo_sum.get("day_type") or None

    # 3. Options GEX Regime
    net_gex_m = round(_sf(opt_info.get("net_gex"), 0.0), 2)
    gex_regime = "NEG_GEX" if net_gex_m < -0.5 else ("POS_GEX" if net_gex_m > 0.5 else "NEUTRAL")

    # 4. Tradier NBBO Spread
    bid = round(_sf(nbbo_info.get("bid"), 0.0), 2)
    ask = round(_sf(nbbo_info.get("ask"), 0.0), 2)
    spread_pct: Optional[float] = None
    spread_grade = "UNKNOWN"
    if bid > 0 and ask >= bid and curr_price > 0:
        spread_pct = round(((ask - bid) / curr_price) * 100.0, 3)
        spread_grade = "TIGHT" if spread_pct <= 0.06 else ("NORMAL" if spread_pct <= 0.16 else "WIDE")

    # Alignment scoring [-100..+100] & tape score delta [-6.5..+7.5]
    pts = 0
    signals_used = 0
    reasons: List[str] = []
    warnings: List[str] = []

    if net_delta_pct is not None or cvd_slope:
        signals_used += 1
        if dir_u == "LONG":
            if (net_delta_pct is not None and net_delta_pct > 2.0) and cvd_slope == "UP":
                pts += 32
                reasons.append(f"CVD UP ({net_delta_pct:+.1f}% Δ)")
            elif (net_delta_pct is not None and net_delta_pct > 0) or cvd_slope == "UP" or stacked_buy > stacked_sell:
                pts += 16
                reasons.append("Pos Footprint Δ")
            elif (net_delta_pct is not None and net_delta_pct < -3.0) and cvd_slope == "DOWN":
                pts -= 30
                warnings.append(f"Footprint CVD DOWN ({net_delta_pct:+.1f}% Δ)")
        else:
            if (net_delta_pct is not None and net_delta_pct < -2.0) and cvd_slope == "DOWN":
                pts += 32
                reasons.append(f"CVD DOWN ({net_delta_pct:+.1f}% Δ)")
            elif (net_delta_pct is not None and net_delta_pct < 0) or cvd_slope == "DOWN" or stacked_sell > stacked_buy:
                pts += 16
                reasons.append("Neg Footprint Δ")
            elif (net_delta_pct is not None and net_delta_pct > 3.0) and cvd_slope == "UP":
                pts -= 30
                warnings.append(f"Footprint CVD UP ({net_delta_pct:+.1f}% Δ)")

    if otf_state:
        signals_used += 1
        if dir_u == "LONG":
            if otf_state == "OTF_BUYERS":
                pts += 28
                reasons.append("OTF Buyers Control")
            elif otf_state == "OTF_SELLERS":
                pts -= 26
                warnings.append("OTF Sellers Controlling Profile")
        else:
            if otf_state == "OTF_SELLERS":
                pts += 28
                reasons.append("OTF Sellers Control")
            elif otf_state == "OTF_BUYERS":
                pts -= 26
                warnings.append("OTF Buyers Controlling Profile")

    iceberg_badge: Optional[str] = None
    if ice_top and ice_near and ice_price:
        signals_used += 1
        is_bid_ice = ice_side == "BID_ICEBERG"
        if dir_u == "LONG":
            if is_bid_ice and ice_holding and ice_dist_pct <= 0.35:
                pts += 25
                iceberg_badge = f"🧊 Bid Iceberg Floor ${ice_price:.2f}"
                reasons.append(iceberg_badge)
            elif (not is_bid_ice) and ice_holding and 0.0 <= ice_dist_pct <= 1.2:
                pts -= 28
                iceberg_badge = f"🧱 Ask Iceberg Ceiling ${ice_price:.2f} ({ice_dist_pct:+.1f}%)"
                warnings.append(f"Overhead Ask Iceberg ${ice_price:.2f} ({ice_dist_pct:+.1f}%)")
            else:
                iceberg_badge = f"{'🧊 Bid' if is_bid_ice else '🧱 Ask'} Ice ${ice_price:.2f}"
        else:
            if (not is_bid_ice) and ice_holding and ice_dist_pct >= -0.35:
                pts += 25
                iceberg_badge = f"🧱 Ask Iceberg Ceiling ${ice_price:.2f}"
                reasons.append(iceberg_badge)
            elif is_bid_ice and ice_holding and -1.2 <= ice_dist_pct <= 0.0:
                pts -= 28
                iceberg_badge = f"🧊 Bid Iceberg Floor ${ice_price:.2f} ({ice_dist_pct:+.1f}%)"
                warnings.append(f"Underlying Bid Iceberg ${ice_price:.2f} ({ice_dist_pct:+.1f}%)")
            else:
                iceberg_badge = f"{'🧊 Bid' if is_bid_ice else '🧱 Ask'} Ice ${ice_price:.2f}"

    if gex_regime == "NEG_GEX":
        pts += 12
    elif gex_regime == "POS_GEX":
        pts += 4

    if spread_grade == "WIDE" and spread_pct is not None:
        pts -= 12
        warnings.append(f"Wide NBBO Spread ({spread_pct:.2f}%)")

    alignment_score = max(-100, min(100, pts))
    if alignment_score >= 48 and not warnings:
        alignment_tier = "FULL_ALIGNED"
        alignment_badge = "💎 FULL MICRO ALIGNED"
    elif alignment_score >= 18:
        alignment_tier = "CONFIRMED"
        alignment_badge = "✅ ORDER-FLOW CONFIRMED"
    elif alignment_score <= -20 or len(warnings) >= 2:
        alignment_tier = "CONFLICT"
        alignment_badge = "⚠️ FLOW CONFLICT"
    else:
        alignment_tier = "MIXED"
        alignment_badge = "⚖️ MIXED TAPE"

    score_delta = round(max(-6.5, min(7.5, alignment_score * 0.085)), 1)
    guardrail_warning = warnings[0] if warnings else None

    return {
        "has_context": bool(signals_used > 0 or spread_pct is not None),
        "alignment_score": alignment_score,
        "alignment_tier": alignment_tier,
        "alignment_badge": alignment_badge,
        "score_delta": score_delta,
        "fp_bias": fp_bias or None,
        "of_score": of_score if fp_info else None,
        "net_delta_pct": net_delta_pct,
        "cvd_slope": cvd_slope,
        "stacked_buy_count": stacked_buy,
        "stacked_sell_count": stacked_sell,
        "otf_control": otf_state,
        "otf_short": otf_short,
        "otf_confidence": otf_conf,
        "va_migration_state": va_state,
        "day_type": day_type,
        "gex_regime": gex_regime,
        "iceberg_near": ice_near,
        "iceberg_side": ice_side,
        "iceberg_price": ice_price,
        "iceberg_holding": ice_holding if ice_top else None,
        "iceberg_badge": iceberg_badge,
        "spread_pct": spread_pct,
        "spread_grade": spread_grade,
        "guardrail_warning": guardrail_warning,
        "reasons": reasons[:4],
    }


def update_session_signal_ledger(
    results: List[Dict[str, Any]],
    live_prices_map: Dict[str, float],
    session_date_str: str,
    now_est: Optional[datetime] = None,
) -> Dict[str, Any]:
    """
    Phase 3: Persistent intraday trigger ledger & live playbook hit-rate scorecard.
    Tracks triggers through ACTIVE -> HIT_T1 -> HIT_T2 / STOPPED during today's session.
    """
    os.makedirs(DATA_DIR, exist_ok=True)
    existing_entries: List[Dict[str, Any]] = []
    if os.path.exists(SIGNAL_LEDGER_FILE):
        try:
            with open(SIGNAL_LEDGER_FILE, "r") as f:
                disk = json.load(f)
            if isinstance(disk, dict) and disk.get("session_date") == session_date_str:
                raw_e = disk.get("entries")
                if isinstance(raw_e, list):
                    existing_entries = raw_e
        except Exception:
            existing_entries = []

    by_key: Dict[str, Dict[str, Any]] = {}
    for ent in existing_entries:
        if not isinstance(ent, dict):
            continue
        k = f"{ent.get('ticker')}|{ent.get('playbook_type')}|{ent.get('direction', 'LONG')}"
        by_key[k] = ent

    time_label = now_est.strftime("%H:%M") if now_est else datetime.now().strftime("%H:%M")
    now_iso = datetime.now().isoformat()

    for item in results:
        tk = str(item.get("ticker") or "").upper()
        pb = str(item.get("playbook_type") or "INTRADAY")
        dir_u = str(item.get("direction") or "LONG").upper()
        score = _sf(item.get("tape_speed_score"), 0.0)
        is_trigger = bool(
            score >= 76.0
            or item.get("pivot_flash_tier") == "BREAKING_NOW"
            or "UNUSUAL_FLOW_LEVEL" in (item.get("all_playbooks") or [])
        )
        if not tk or not is_trigger:
            continue

        k = f"{tk}|{pb}|{dir_u}"
        if k not in by_key:
            tp = item.get("trade_plan") or {}
            entry = round(_sf(tp.get("entry_trigger"), _sf(item.get("current_price"), 0.0)), 2)
            stop = round(_sf(tp.get("stop_loss"), entry * (0.985 if dir_u == "LONG" else 1.015)), 2)
            t1 = round(_sf(tp.get("scalp_target_1"), entry * (1.02 if dir_u == "LONG" else 0.98)), 2)
            t2 = round(_sf(tp.get("runner_target_2"), entry * (1.035 if dir_u == "LONG" else 0.965)), 2)
            if entry <= 0:
                continue
            by_key[k] = {
                "id": k,
                "ticker": tk,
                "direction": dir_u,
                "playbook_type": pb,
                "playbook_label": item.get("playbook_label") or pb,
                "setup_grade": item.get("setup_grade") or "A",
                "trigger_score": round(score, 1),
                "trigger_time_et": time_label,
                "trigger_ts": now_iso,
                "entry_price": entry,
                "stop_loss": stop,
                "target_1": t1,
                "target_2": t2,
                "current_price": round(_sf(item.get("current_price"), entry), 2),
                "live_r": 0.0,
                "max_favorable_r": 0.0,
                "pnl_pct": 0.0,
                "status": "ACTIVE",
                "micro_tier": (item.get("microstructure") or {}).get("alignment_tier"),
            }

    # Update live R-multiples and target/stop states on all entries for this session
    entries = list(by_key.values())
    for ent in entries:
        tk = ent.get("ticker")
        px = round(_sf(live_prices_map.get(tk), _sf(ent.get("current_price"), 0.0)), 2)
        if px <= 0:
            continue
        ent["current_price"] = px
        dir_u = str(ent.get("direction") or "LONG").upper()
        entry = _sf(ent.get("entry_price"), px)
        stop = _sf(ent.get("stop_loss"), entry)
        t1 = _sf(ent.get("target_1"), entry)
        t2 = _sf(ent.get("target_2"), entry)
        risk = max(0.05, abs(entry - stop))

        signed_move = (px - entry) if dir_u == "LONG" else (entry - px)
        live_r = round(signed_move / risk, 2)
        pnl_pct = round((signed_move / max(0.01, entry)) * 100.0, 2)
        ent["live_r"] = live_r
        ent["pnl_pct"] = pnl_pct
        ent["max_favorable_r"] = round(max(_sf(ent.get("max_favorable_r"), 0.0), live_r), 2)

        cur_status = ent.get("status", "ACTIVE")
        if dir_u == "LONG":
            if px >= t2 and cur_status != "STOPPED":
                ent["status"] = "HIT_T2"
            elif px >= t1 and cur_status == "ACTIVE":
                ent["status"] = "HIT_T1"
            elif px <= stop and cur_status == "ACTIVE":
                ent["status"] = "STOPPED"
        else:
            if px <= t2 and cur_status != "STOPPED":
                ent["status"] = "HIT_T2"
            elif px <= t1 and cur_status == "ACTIVE":
                ent["status"] = "HIT_T1"
            elif px >= stop and cur_status == "ACTIVE":
                ent["status"] = "STOPPED"

    entries.sort(key=lambda e: (e.get("trigger_ts") or "", _sf(e.get("trigger_score"), 0.0)), reverse=True)
    entries = entries[:150]

    # Save ledger atomically
    ledger_disk = {
        "session_date": session_date_str,
        "last_updated": now_iso,
        "entries": entries,
    }
    tmp_path = SIGNAL_LEDGER_FILE + ".tmp"
    try:
        with open(tmp_path, "w") as f:
            json.dump(ledger_disk, f)
        os.replace(tmp_path, SIGNAL_LEDGER_FILE)
    except Exception:
        pass

    # Aggregate Playbook Scorecard
    pb_map: Dict[str, Dict[str, Any]] = {}
    for ent in entries:
        pb = str(ent.get("playbook_type") or "OTHER")
        grp = pb_map.setdefault(pb, {
            "playbook_type": pb,
            "label": ent.get("playbook_label") or pb,
            "count": 0,
            "hits": 0,
            "stopped": 0,
            "r_sum": 0.0,
        })
        grp["count"] += 1
        st = ent.get("status")
        lr = _sf(ent.get("live_r"), 0.0)
        grp["r_sum"] += lr
        if st in ("HIT_T1", "HIT_T2") or (st == "ACTIVE" and lr >= 0.5):
            grp["hits"] += 1
        elif st == "STOPPED":
            grp["stopped"] += 1

    playbook_scorecard: List[Dict[str, Any]] = []
    for grp in pb_map.values():
        cnt = max(1, grp["count"])
        playbook_scorecard.append({
            "playbook_type": grp["playbook_type"],
            "label": grp["label"],
            "count": grp["count"],
            "hits": grp["hits"],
            "stopped": grp["stopped"],
            "win_rate_pct": round((grp["hits"] / float(cnt)) * 100.0, 1),
            "avg_r": round(grp["r_sum"] / float(cnt), 2),
        })
    playbook_scorecard.sort(key=lambda x: (x["win_rate_pct"], x["count"]), reverse=True)

    total_n = len(entries)
    t1_cnt = sum(1 for e in entries if e.get("status") == "HIT_T1")
    t2_cnt = sum(1 for e in entries if e.get("status") == "HIT_T2")
    stop_cnt = sum(1 for e in entries if e.get("status") == "STOPPED")
    active_cnt = sum(1 for e in entries if e.get("status") == "ACTIVE")
    win_cnt = sum(
        1 for e in entries
        if e.get("status") in ("HIT_T1", "HIT_T2") or (e.get("status") == "ACTIVE" and _sf(e.get("live_r"), 0.0) >= 0.5)
    )
    avg_live_r = round(sum(_sf(e.get("live_r"), 0.0) for e in entries) / float(total_n), 2) if total_n else 0.0

    return {
        "session_date": session_date_str,
        "summary": {
            "total_triggers": total_n,
            "active_count": active_cnt,
            "hit_t1_count": t1_cnt,
            "hit_t2_count": t2_cnt,
            "stopped_count": stop_cnt,
            "win_rate_pct": round((win_cnt / float(total_n)) * 100.0, 1) if total_n else 0.0,
            "avg_live_r": avg_live_r,
        },
        "playbook_scorecard": playbook_scorecard[:12],
        "signal_tape": entries[:80],
    }
