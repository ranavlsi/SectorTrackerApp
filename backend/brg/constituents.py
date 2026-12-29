"""
On-Demand Constituent Stock Quadrant Engine for RRG_SMA (BRG).

When the user clicks any ETF / Sector / Theme / Size Bucket in the BRG plot or table,
this module fetches only that group's listed stocks from `daily_ohlcv.parquet` via DuckDB,
computes per-stock MA20/50/200 trend health & momentum relative to the group's median,
and places every stock into one of the 4 RRG quadrants (Leading, Improving, Weakening, Lagging)
with multi-bar tails.
"""

import json
import math
import os
import time
import duckdb
import numpy as np
import pandas as pd

from .config import DEFAULT_CONFIG, load_yaml
from .confluence import apply_live_intraday_overlay, compute_atr_extension_and_plan, load_cross_engine_map
from .data_loader import MCAP_PATH, PARQUET_PATH
from .membership import CUSTOM_THEMES, GICS_SECTOR_ETF, assign_constituent_groups
from .metrics import compute_member_metrics, resample_panel_weekly

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BEST_YAML = os.path.join(BASE_DIR, "configs", "best.yaml")

_CONSTITUENT_CACHE = {}
_CACHE_TTL_SEC = 600


def _clean_float(val, default=0.0, digits=2):
    try:
        v = float(val)
        if math.isnan(v) or math.isinf(v):
            return default
        return round(v, digits)
    except Exception:
        return default


def _resolve_group_members(group_query, exclude_adr=True):
    """Resolve group name or short ETF ticker ('SMH', 'XLK', etc.) to its member list and ETF tag."""
    with open(MCAP_PATH, "r") as f:
        mc = json.load(f)

    mem = assign_constituent_groups(mc, exclude_adr=exclude_adr)
    etf_to_group = {etf.upper(): sec for sec, etf in GICS_SECTOR_ETF.items()}
    for t_name, spec in CUSTOM_THEMES.items():
        etf = str(spec.get("etf") or "").upper()
        if etf:
            etf_to_group[etf] = t_name

    q_clean = str(group_query or "").strip()
    q_up = q_clean.upper()
    canonical = etf_to_group.get(q_up, q_clean)

    members = None
    kind = "Sector"
    etf_tag = GICS_SECTOR_ETF.get(canonical, "")

    if canonical in mem["sector_members"]:
        members = sorted(mem["sector_members"][canonical])
        kind = "Sector"
        etf_tag = GICS_SECTOR_ETF.get(canonical, canonical)
    elif canonical in mem["theme_members"]:
        members = sorted(mem["theme_members"][canonical])
        kind = "Theme ETF"
        etf_tag = CUSTOM_THEMES[canonical].get("etf", canonical)
    elif canonical in mem["size_members"]:
        members = sorted(mem["size_members"][canonical])
        kind = "Size Bucket"
        etf_tag = canonical.split(" ")[0].upper()
    else:
        # Case-insensitive prefix/substring match
        for container, k_lbl in [
            (mem["sector_members"], "Sector"),
            (mem["theme_members"], "Theme ETF"),
            (mem["size_members"], "Size Bucket"),
        ]:
            for g_name, g_set in container.items():
                if g_name.lower() == q_clean.lower() or q_clean.lower() in g_name.lower():
                    canonical = g_name
                    members = sorted(g_set)
                    kind = k_lbl
                    etf_tag = GICS_SECTOR_ETF.get(g_name) or CUSTOM_THEMES.get(g_name, {}).get("etf") or g_name
                    break
            if members is not None:
                break

    if not members:
        return None
    return {
        "group": canonical,
        "etf": etf_tag or canonical,
        "kind": kind,
        "members": members,
        "ticker_meta": mem["ticker_meta"],
    }


def compute_group_constituent_quadrant(group_query, timeframe="daily", tail_len=8, exclude_adr=True):
    """
    Compute 4-quadrant RRG coordinates (X=Trend Ratio vs Group Median, Y=Slope/Spread Momentum)
    and tails for every eligible constituent stock inside `group_query`.
    """
    tf = "weekly" if str(timeframe).lower().startswith("w") else "daily"
    cache_key = (str(group_query or "").strip().lower(), tf, int(tail_len))
    now_ts = time.time()
    cached = _CONSTITUENT_CACHE.get(cache_key)
    if cached and (now_ts - cached[0]) < _CACHE_TTL_SEC:
        return cached[1]

    resolved = _resolve_group_members(group_query, exclude_adr=exclude_adr)
    if not resolved:
        return {"error": f"Unknown BRG group or ETF: {group_query}"}

    cfg = load_yaml(BEST_YAML) if os.path.exists(BEST_YAML) else DEFAULT_CONFIG
    members = resolved["members"]

    # Query DuckDB only for this group's members over the last ~2.8 years (enough for MA200 + 252D z-score)
    con = duckdb.connect()
    t_df = pd.DataFrame({"Ticker": members})
    con.register("grp_tickers", t_df)
    q = f"""
        SELECT p.Date, p.Ticker, p.Close, p.Volume
        FROM read_parquet('{PARQUET_PATH}') p
        INNER JOIN grp_tickers g ON p.Ticker = g.Ticker
        WHERE p.Date >= TIMESTAMP '2024-01-01'
        ORDER BY p.Date, p.Ticker
    """
    raw = con.execute(q).df()
    con.close()

    if raw.empty:
        return {
            "group": resolved["group"],
            "etf": resolved["etf"],
            "kind": resolved["kind"],
            "timeframe": tf,
            "trade_date": None,
            "total_stocks": 0,
            "quadrant_counts": {"Leading": 0, "Improving": 0, "Weakening": 0, "Lagging": 0},
            "stocks": [],
        }

    raw["Date"] = pd.to_datetime(raw["Date"]).dt.tz_localize(None).dt.normalize()
    raw = raw.drop_duplicates(subset=["Date", "Ticker"], keep="last")
    close = raw.pivot(index="Date", columns="Ticker", values="Close").sort_index()
    vol = raw.pivot(index="Date", columns="Ticker", values="Volume").reindex_like(close).fillna(0.0)

    live_meta = {"active": False, "updated_count": 0}
    if tf == "weekly":
        close = resample_panel_weekly(close, "last")
        vol = resample_panel_weekly(vol, "sum") / 5.0
    else:
        close, _, live_meta = apply_live_intraday_overlay(close, None)

    cross_map = load_cross_engine_map()

    # Filter eligible stocks at latest bar: Close > $3, 20D avg $ vol > $1M, >= 120 bars
    adv20 = (close * vol).rolling(20, min_periods=5).mean()
    bars = close.notna().sum(axis=0)
    last_c = close.iloc[-1]
    last_adv = adv20.iloc[-1]
    keep_cols = [
        c for c in close.columns
        if pd.notna(last_c[c]) and float(last_c[c]) > 3.0
        and pd.notna(last_adv[c]) and float(last_adv[c]) > 1_000_000.0
        and int(bars[c]) >= (40 if tf == "weekly" else 120)
    ]
    if not keep_cols:
        keep_cols = [c for c in close.columns if pd.notna(last_c[c]) and float(last_c[c]) > 1.0]

    close = close[keep_cols]
    mm = compute_member_metrics(close, cfg)

    ma20, ma50, ma200 = mm["ma20"], mm["ma50"], mm["ma200"]
    s20, s50, s200 = mm["slope_20"], mm["slope_50"], mm["slope_200"]
    ac50 = mm["accel_50"]
    sps, spl = mm["spread_short"], mm["spread_long"]
    spcs, spcl = mm["spread_chg_short"], mm["spread_chg_long"]

    # Continuous Stock Trend Level Score (0-100): blends distance above MA20/50/200 + slopes + MA spreads
    d20 = ((close / ma20.replace(0, np.nan)) - 1.0) * 100.0
    d50 = ((close / ma50.replace(0, np.nan)) - 1.0) * 100.0
    d200 = ((close / ma200.replace(0, np.nan)) - 1.0) * 100.0

    def _to_unit(df, scale):
        return (50.0 + df.fillna(0.0) * scale).clip(0.0, 100.0)

    stock_level = (
        0.18 * _to_unit(d20, 4.0)
        + 0.25 * _to_unit(d50, 3.0)
        + 0.25 * _to_unit(d200, 1.8)
        + 0.16 * _to_unit(s50, 8.0)
        + 0.08 * _to_unit(s200, 10.0)
        + 0.08 * _to_unit(0.5 * (sps.fillna(0.0) + spl.fillna(0.0)), 3.5)
    )

    # Subtract cross-sectional group median so X > 100 means stronger breadth health than the group median!
    grp_med_lvl = stock_level.median(axis=1, skipna=True)
    rel_lvl = stock_level.sub(grp_med_lvl, axis=0)

    norm_w = 52 if tf == "weekly" else int(cfg["scoring"].get("norm_window", 252))
    mom_w = 4 if tf == "weekly" else int(cfg["scoring"].get("mom_window", 8))
    ema_span = max(2, int(cfg["scoring"].get("ema_smooth", 4)))
    z_scale = float(cfg["scoring"].get("z_scale", 2.0))
    min_p = max(12, min(40, norm_w // 4))

    mx = rel_lvl.rolling(norm_w, min_periods=min_p).mean()
    sx = rel_lvl.rolling(norm_w, min_periods=min_p).std().clip(lower=2.5)
    raw_x = 100.0 + ((rel_lvl - mx) / sx).clip(-5.0, 5.0) * z_scale
    x_df = raw_x.ewm(span=ema_span, adjust=False).mean().fillna(100.0).clip(88.0, 112.0)

    mom_raw = (
        0.65 * (x_df - x_df.shift(mom_w)).fillna(0.0)
        + 0.35 * (0.6 * ac50.fillna(0.0) + 0.4 * 0.5 * (spcs.fillna(0.0) + spcl.fillna(0.0)))
    )
    my = mom_raw.rolling(norm_w, min_periods=min_p).mean()
    sy = mom_raw.rolling(norm_w, min_periods=min_p).std().clip(lower=0.35)
    raw_y = 100.0 + ((mom_raw - my) / sy).clip(-5.0, 5.0) * z_scale
    y_df = raw_y.ewm(span=ema_span, adjust=False).mean().fillna(100.0).clip(88.0, 112.0)

    dates = close.index
    t_len = max(3, min(15, int(tail_len)))
    tail_dates = dates[-t_len:]
    ret_30_look = 6 if tf == "weekly" else 21
    ret_30_s = ((close.iloc[-1] / close.iloc[max(0, len(close) - 1 - ret_30_look)]) - 1.0) * 100.0

    tmeta = resolved["ticker_meta"]
    stocks_out = []
    q_counts = {"Leading": 0, "Improving": 0, "Weakening": 0, "Lagging": 0}

    for sym in keep_cols:
        x_s = x_df[sym]
        y_s = y_df[sym]
        xv = float(x_s.iloc[-1])
        yv = float(y_s.iloc[-1])
        quad = (
            "Leading" if (xv >= 100.0 and yv >= 100.0)
            else "Weakening" if (xv >= 100.0 and yv < 100.0)
            else "Improving" if (xv < 100.0 and yv >= 100.0)
            else "Lagging"
        )
        q_counts[quad] += 1

        dist = math.sqrt((xv - 100.0) ** 2 + (yv - 100.0) ** 2)
        vx = xv - float(x_s.iloc[-2]) if len(x_s) >= 2 else 0.0
        vy = yv - float(y_s.iloc[-2]) if len(y_s) >= 2 else 0.0
        vel = math.sqrt(vx * vx + vy * vy)
        heading = (math.degrees(math.atan2(vy, vx)) + 360.0) % 360.0

        # Consecutive days/bars in current quadrant
        d_in_q = 1
        for k in range(len(x_s) - 2, max(-1, len(x_s) - 120), -1):
            xk, yk = float(x_s.iloc[k]), float(y_s.iloc[k])
            qk = (
                "Leading" if (xk >= 100.0 and yk >= 100.0)
                else "Weakening" if (xk >= 100.0 and yk < 100.0)
                else "Improving" if (xk < 100.0 and yk >= 100.0)
                else "Lagging"
            )
            if qk == quad:
                d_in_q += 1
            else:
                break

        tail_pts = []
        for dt_i in tail_dates:
            tx, ty = float(x_s.loc[dt_i]), float(y_s.loc[dt_i])
            tq = (
                "Leading" if (tx >= 100.0 and ty >= 100.0)
                else "Weakening" if (tx >= 100.0 and ty < 100.0)
                else "Improving" if (tx < 100.0 and ty >= 100.0)
                else "Lagging"
            )
            tail_pts.append({
                "date": str(dt_i.date()),
                "x": round(tx, 2),
                "y": round(ty, 2),
                "quadrant": tq,
            })

        p_now = float(close[sym].iloc[-1])
        v20, v50, v200 = float(ma20[sym].iloc[-1]), float(ma50[sym].iloc[-1]), float(ma200[sym].iloc[-1])
        aligned = bool(np.isfinite(v200) and p_now > v20 > v50 > v200)
        info = tmeta.get(sym, {})
        ext_plan = compute_atr_extension_and_plan(close[sym], ma20_val=v20, ma50_val=v50)
        cm = cross_map.get(sym, {})
        pct_50_val = _clean_float(d50[sym].iloc[-1], 0.0, 1)
        ext_flag = "EXTENDED" if pct_50_val > 20.0 else ("IDEAL" if 0.0 <= pct_50_val <= 12.0 else "NORMAL")

        stocks_out.append({
            "ticker": sym,
            "company": info.get("name", sym),
            "quadrant": quad,
            "x": round(xv, 2),
            "y": round(yv, 2),
            "proj_x": round(float(np.clip(xv + vx * 3.0, 88.0, 112.0)), 2),
            "proj_y": round(float(np.clip(yv + vy * 3.0, 88.0, 112.0)), 2),
            "heading": round(heading, 1),
            "distance": round(dist, 2),
            "velocity": round(vel, 2),
            "days_in_quad": d_in_q,
            "price": _clean_float(p_now, 0.0, 2),
            "pct_20": _clean_float(d20[sym].iloc[-1], 0.0, 1),
            "pct_50": pct_50_val,
            "pct_200": _clean_float(d200[sym].iloc[-1], 0.0, 1),
            "ext_flag": ext_flag,
            "slope_50": _clean_float(s50[sym].iloc[-1], 0.0, 2),
            "slope_200": _clean_float(s200[sym].iloc[-1], 0.0, 2),
            "ret_30d": _clean_float(ret_30_s.get(sym, 0.0), 0.0, 1),
            "ma_aligned": aligned,
            "atr_ext_20": ext_plan["atr_ext_20"],
            "ext_guard": ext_plan["ext_guard"],
            "trade_plan": ext_plan["trade_plan"],
            "confluence_badges": cm.get("badges", []),
            "confluence_count": int(cm.get("confluence_count", 0)),
            "market_cap_b": _clean_float(info.get("market_cap", 0.0) / 1e9, 0.0, 2),
            "tail": tail_pts,
        })

    q_order = {"Leading": 0, "Improving": 1, "Weakening": 2, "Lagging": 3}
    stocks_out.sort(key=lambda r: (q_order.get(r["quadrant"], 4), -r["distance"]))

    out = {
        "group": resolved["group"],
        "etf": resolved["etf"],
        "kind": resolved["kind"],
        "timeframe": tf,
        "trade_date": str(dates[-1].date()),
        "live_intraday": live_meta,
        "total_stocks": len(stocks_out),
        "quadrant_counts": q_counts,
        "stocks": stocks_out,
    }
    _CONSTITUENT_CACHE[cache_key] = (now_ts, out)
    return out
