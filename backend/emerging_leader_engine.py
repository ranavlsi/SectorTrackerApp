import yfinance as yf
import pandas as pd
import numpy as np
import json
import os

def calculate_rsi(series, period=14):
    delta = series.diff()
    gain = (delta.where(delta > 0, 0)).ewm(alpha=1/period, adjust=False).mean()
    loss = (-delta.where(delta < 0, 0)).ewm(alpha=1/period, adjust=False).mean()
    rs = gain / loss.replace(0, 1e-10)
    return 100 - (100 / (1 + rs))

def evaluate_emerging_leader_setup(ticker, df=None, spy_series=None):
    """
    Master Emerging Market Leader Engine (4-Pillar Swarm Synthesis):
    Combines Microstructure VCP Geometry, RS Line Leading Divergence,
    Institutional Order Flow (Pocket Pivots & VDU), and Fundamental Inflection Signals.
    
    Returns a score (0 to 100) and actionable classification.
    """
    try:
        if df is None or len(df) < 80:
            return None
            
        close = df['Close']
        high = df['High']
        low = df['Low']
        open_s = df['Open']
        vol = df['Volume']
        
        curr_c = float(close.iloc[-1])
        curr_h = float(high.iloc[-1])
        curr_l = float(low.iloc[-1])
        curr_v = float(vol.iloc[-1])
        
        # Exclude penny stocks & illiquid names
        if curr_c < 5.0:
            return None
        vol_sma20 = float(vol.iloc[-20:].mean()) if len(vol) >= 20 else curr_v
        avg_dollar_vol_20d = float((close.iloc[-20:] * vol.iloc[-20:]).mean()) if len(vol) >= 20 else (curr_c * curr_v)
        avg_dollar_vol_m = round(avg_dollar_vol_20d / 1e6, 1)
        if vol_sma20 < 5_000_000 and avg_dollar_vol_20d < 100_000_000:
            return None

            
        # Moving Averages
        ema10 = close.ewm(span=10, adjust=False).mean()
        ema21 = close.ewm(span=21, adjust=False).mean()
        sma50 = close.rolling(50).mean()
        sma150 = close.rolling(150).mean() if len(df) >= 150 else sma50 * 0.95
        sma200 = close.rolling(200).mean() if len(df) >= 200 else sma150 * 0.95
        vol50 = vol.rolling(50).mean()
        
        c_10 = float(ema10.iloc[-1])
        c_21 = float(ema21.iloc[-1])
        c_50 = float(sma50.iloc[-1])
        c_150 = float(sma150.iloc[-1])
        c_200 = float(sma200.iloc[-1])
        c_v50 = float(vol50.iloc[-1]) if float(vol50.iloc[-1]) > 0 else 1.0
        
        # -------------------------------------------------------------
        # PILLAR 1: Stage 2A Trend Template & Base Geometry (30 Pts)
        # -------------------------------------------------------------
        # Must be in Stage 2 Uptrend: Price > 150 SMA > 200 SMA
        high_52w = float(high.iloc[-252:].max()) if len(high) >= 252 else float(high.max())
        low_52w = float(low.iloc[-252:].min()) if len(low) >= 252 else float(low.min())
        
        is_stage2 = (curr_c >= c_150) and (c_150 >= c_200 * 0.98) and (curr_c >= low_52w * 1.25)
        if not is_stage2:
            return None
            
        # MA Bundle "Pinch" (Spread between 10, 21, 50 <= 5.0%)
        ma_min = min(c_10, c_21, c_50)
        ma_max = max(c_10, c_21, c_50)
        pinch_spread_pct = ((ma_max - ma_min) / curr_c) * 100
        is_pinched = pinch_spread_pct <= 5.0
        
        # Base Tightness (BT: 10-day price range <= 7%)
        recent_10_h = float(high.iloc[-10:].max())
        recent_10_l = float(low.iloc[-10:].min())
        base_tightness_pct = ((recent_10_h - recent_10_l) / recent_10_h) * 100
        is_tight = base_tightness_pct <= 7.0
        
        # Reject Stage 3 Distribution (Down Vol > Up Vol * 1.25 over last 20 days)
        recent_20_c = close.iloc[-20:].to_numpy()
        recent_20_o = open_s.iloc[-20:].to_numpy()
        recent_20_v = vol.iloc[-20:].to_numpy()
        up_mask = recent_20_c > recent_20_o
        down_mask = recent_20_c < recent_20_o
        
        up_vol_avg = float(recent_20_v[up_mask].mean()) if np.any(up_mask) else 1.0
        down_vol_avg = float(recent_20_v[down_mask].mean()) if np.any(down_mask) else 1.0
        
        is_stage3_distribution = down_vol_avg > (up_vol_avg * 1.25)
        if is_stage3_distribution:
            return None  # Filter out failing distribution tops
            
        p1_score = 0
        if is_stage2: p1_score += 10
        if is_pinched: p1_score += 10
        if is_tight: p1_score += 10
        
        # -------------------------------------------------------------
        # PILLAR 2: Relative Strength Line Leading Divergence (25 Pts)
        # -------------------------------------------------------------
        if spy_series is not None and not spy_series.empty:
            aligned_spy = spy_series.reindex(close.index).ffill()
            rs_line = close / aligned_spy
        else:
            rs_line = close / sma50
            
        rs_60d_max = float(rs_line.iloc[-60:].max()) if len(rs_line) >= 60 else float(rs_line.max())
        price_60d_max = float(high.iloc[-60:].max()) if len(high) >= 60 else high_52w
        
        curr_rs = float(rs_line.iloc[-1])
        is_rs_60d_high = curr_rs >= (rs_60d_max * 0.995)
        is_price_consolidating = curr_h <= (price_60d_max * 0.98) # Price at least 2% below base ceiling
        
        is_rs_leading_divergence = is_rs_60d_high and is_price_consolidating
        
        p2_score = 0
        if is_rs_leading_divergence:
            p2_score = 25
        elif is_rs_60d_high:
            p2_score = 15
        elif curr_rs >= (rs_60d_max * 0.96):
            p2_score = 10
            
        # -------------------------------------------------------------
        # PILLAR 3: Institutional Order Flow & VDU Squeeze (25 Pts)
        # -------------------------------------------------------------
        # Up/Down Volume Ratio over 50 days
        up_vol_50 = float(vol[close > close.shift(1)].iloc[-50:].sum()) if len(df) >= 50 else 1.0
        down_vol_50 = float(vol[close < close.shift(1)].iloc[-50:].sum()) if len(df) >= 50 else 1.0
        ud_vol_ratio = round(up_vol_50 / max(1.0, down_vol_50), 2)
        
        # Volume Dry-Up (VDU: Daily Vol <= 60% of Vol50)
        curr_vol_ratio = curr_v / c_v50
        is_vdu = curr_vol_ratio <= 0.60
        vdu_3d_count = int((vol.iloc[-5:] <= c_v50 * 0.65).sum())
        
        # Pocket Pivot in prior 10 days
        has_pocket_pivot = False
        for i in range(-10, 0):
            if close.iloc[i] > close.iloc[i-1]:
                c_vol = vol.iloc[i]
                prev_10_c = close.iloc[i-10:i]
                prev_10_v = vol.iloc[i-10:i]
                down_vols = [prev_10_v.iloc[k] for k in range(1, len(prev_10_c)) if prev_10_c.iloc[k] < prev_10_c.iloc[k-1]]
                max_down_v = max(down_vols) if down_vols else 0
                if c_vol > max_down_v and max_down_v > 0:
                    c_val = close.iloc[i]
                    near_ma = (
                        abs(c_val - float(ema10.iloc[i])) / c_val < 0.025 or
                        abs(c_val - float(ema21.iloc[i])) / c_val < 0.025 or
                        abs(c_val - float(sma50.iloc[i])) / c_val < 0.025
                    )
                    if near_ma:
                        has_pocket_pivot = True
                        break
                        
        p3_score = 0
        if ud_vol_ratio >= 1.5: p3_score += 10
        elif ud_vol_ratio >= 1.2: p3_score += 5
        
        if is_vdu or vdu_3d_count >= 2: p3_score += 10
        if has_pocket_pivot: p3_score += 5
        
        # -------------------------------------------------------------
        # PILLAR 4: Momentum & Breakout Ignition Proximity (20 Pts)
        # -------------------------------------------------------------
        entry_pivot = round(float(high.iloc[-15:-1].max()) if len(high) >= 15 else float(high.iloc[-2]), 2)
        dist_pivot_pct = ((entry_pivot - curr_c) / entry_pivot) * 100
        
        is_breakout_ignition = (curr_c >= entry_pivot * 0.998 or curr_h >= entry_pivot) and (curr_vol_ratio >= 1.20)
        
        p4_score = 0
        if is_breakout_ignition:
            p4_score = 20
        elif abs(dist_pivot_pct) <= 3.5:
            p4_score = 15
        elif abs(dist_pivot_pct) <= 6.0:
            p4_score = 10
            
        total_score = round(p1_score + p2_score + p3_score + p4_score, 1)
        
        # Extension Penalty & SNIP Alignment (O'Neil / TraderLion Rule)
        # Deduct 25 pts if stock is extended > 15% above 21-EMA or > 25% above 50-SMA
        dist_ema21_pct = float((curr_c - c_21) / c_21 * 100)
        dist_sma50_pct = float((curr_c - c_50) / c_50 * 100)
        
        is_extended = dist_ema21_pct > 15.0 or dist_sma50_pct > 25.0
        if is_extended:
            total_score -= 25.0
        else:
            # Reward stocks resting tightly in actionable buy zones (0-6% from 21-EMA)
            if 0.0 <= dist_ema21_pct <= 6.0:
                total_score += 15.0
                
        total_score = round(max(0.0, min(100.0, total_score)), 1)
        
        # Enriched structural metrics for OOS-calibrated filtering
        dist_200_pct = float(((curr_c / c_200) - 1.0) * 100.0) if c_200 > 0 else 0.0
        sma50_prev = float(sma50.iloc[-11]) if len(sma50) >= 11 else c_50
        sma50_rising = bool(c_50 > sma50_prev)
        above_sma50 = bool(curr_c > c_50)
        h20 = float(high.iloc[-20:].max()) if len(high) >= 20 else curr_h
        l20 = float(low.iloc[-20:].min()) if len(low) >= 20 else curr_l
        range_pos_20d = round((curr_c - l20) / (h20 - l20), 2) if h20 > l20 else 0.5
        up20_v = float(recent_20_v[recent_20_c >= recent_20_o].sum()) if np.any(recent_20_c >= recent_20_o) else 1.0
        dn20_v = float(recent_20_v[recent_20_c < recent_20_o].sum()) if np.any(recent_20_c < recent_20_o) else 1.0
        ud_vol_20d = round(up20_v / max(1.0, dn20_v), 2)
        rs_spy_1mo = 0.0
        rs_spy_3mo = 0.0
        if spy_series is not None and not spy_series.empty:
            al_spy = spy_series.reindex(close.index).ffill()
            if len(close) >= 21 and float(al_spy.iloc[-21]) > 0 and float(close.iloc[-21]) > 0:
                rs_spy_1mo = round(((curr_c / float(al_spy.iloc[-1])) / (float(close.iloc[-21]) / float(al_spy.iloc[-21])) - 1.0) * 100.0, 2)
            if len(close) >= 64 and float(al_spy.iloc[-64]) > 0 and float(close.iloc[-64]) > 0:
                rs_spy_3mo = round(((curr_c / float(al_spy.iloc[-1])) / (float(close.iloc[-64]) / float(al_spy.iloc[-64])) - 1.0) * 100.0, 2)
        
        # Classification Tier
        if is_extended:
            tier = "EXTENDED_EXHAUSTION"
            tier_label = "⚠️ Extended Leader (+15%+ Over MA)"
            tier_color = "#ef4444"
        elif total_score >= 80:
            tier = "EMERGING_LEADER_IGNITION"
            tier_label = "🌱 Emerging Leader Ignition"
            tier_color = "#10b981"
        elif total_score >= 65:
            tier = "HIGH_CONVICTION_COILING"
            tier_label = "⚡ High Conviction Coiling"
            tier_color = "#3b82f6"
        else:
            tier = "WATCHLIST_DEVELOPING"
            tier_label = "🟡 Developing Watchlist"
            tier_color = "#f59e0b"
            
        badges = []
        if is_extended: badges.append("⚠️ EXTENDED (+15%+ Over MA)")
        elif 0.0 <= dist_ema21_pct <= 6.0: badges.append("🎯 ACTIONABLE ENTRY (On 21-EMA)")
        if is_rs_leading_divergence: badges.append("🔥 RS Leading High")
        if is_pinched: badges.append(f"📐 MA Pinch ({pinch_spread_pct:.1f}%)")
        if is_vdu: badges.append(f"💧 Vol Dry-Up (-{int((1.0 - curr_vol_ratio)*100)}%)")
        if has_pocket_pivot: badges.append("⚡ Pocket Pivot")
        if ud_vol_ratio >= 1.5: badges.append(f"📊 U/D Vol {ud_vol_ratio}x")
        
        stop_loss = round(ma_min * 0.98, 2)
        risk_pct = round(((curr_c - stop_loss) / curr_c) * 100, 1) if curr_c > stop_loss else 2.5
        
        return {
            "ticker": ticker.upper(),
            "score": total_score,
            "tier": tier,
            "tier_label": tier_label,
            "tier_color": tier_color,
            "price": round(curr_c, 2),
            "entry_pivot": entry_pivot,
            "stop_loss": stop_loss,
            "risk_pct": risk_pct,
            "pinch_spread_pct": round(pinch_spread_pct, 1),
            "base_tightness_pct": round(base_tightness_pct, 1),
            "ud_vol_ratio": ud_vol_ratio,
            "ud_vol_20d": ud_vol_20d,
            "vol_ratio": round(curr_vol_ratio, 2),
            "avg_vol_20d": int(vol_sma20),
            "avg_dollar_vol_m": avg_dollar_vol_m,
            "dist_200sma": round(dist_200_pct, 2),
            "dist_21ema": round(dist_ema21_pct, 2),
            "above_sma50": above_sma50,
            "sma50_rising": sma50_rising,
            "range_pos_20d": range_pos_20d,
            "rs_spy_1mo": rs_spy_1mo,
            "rs_spy_3mo": rs_spy_3mo,
            "is_rs_leading": is_rs_leading_divergence,
            "has_pocket_pivot": has_pocket_pivot,
            "is_vdu": is_vdu,
            "badges": badges,
            "summary_metric": f"{tier_label} ({total_score}/100) · Liquidity: ${avg_dollar_vol_m:.0f}M/d · " + " · ".join(badges[:3])
        }
    except Exception as e:
        return None


def _load_sector_rrg_postures():
    """Load current MTF RRG sector postures from public/sector_flow.json."""
    sf_path = '/Users/amitkumar/Desktop/SectorTrackerApp/public/sector_flow.json'
    postures = {}
    if not os.path.exists(sf_path):
        return postures
    try:
        with open(sf_path, 'r') as f:
            sf = json.load(f)
        def q_of(x, y):
            if x >= 100 and y >= 100: return 'Leading'
            if x >= 100 and y < 100: return 'Weakening'
            if x < 100 and y >= 100: return 'Improving'
            return 'Lagging'
        d_map = {s['ticker']: s for s in sf.get('rrg', {}).get('daily', []) if s.get('trail')}
        w_map = {s['ticker']: s for s in sf.get('rrg', {}).get('weekly', []) if s.get('trail')}
        m_map = {s['ticker']: s for s in sf.get('rrg', {}).get('monthly', []) if s.get('trail')}
        for etf, d_sec in d_map.items():
            mtf = d_sec.get('mtf_emerging') or {}
            dp = d_sec['trail'][-1]
            wp = w_map[etf]['trail'][-1] if etf in w_map else {'x': 100, 'y': 100}
            mp = m_map[etf]['trail'][-1] if etf in m_map else {'x': 100, 'y': 100}
            postures[etf] = {
                "name": d_sec.get("name", etf),
                "m_quad": mtf.get("m_quad") or q_of(mp['x'], mp['y']),
                "w_quad": mtf.get("w_quad") or q_of(wp['x'], wp['y']),
                "d_quad": mtf.get("d_quad") or q_of(dp['x'], dp['y']),
                "emerging_qualified": bool(mtf.get("emerging_qualified", False)),
                "emerging_score": float(mtf.get("emerging_score", 0.0)),
            }
    except Exception:
        pass
    return postures


def run_emerging_leader_scanner(universe=None):
    """
    Runs the OOS-Calibrated Emerging Market Leader Engine across the universe.
    Combines Stock VCP/RS/Accumulation Scoring + Hybrid Liquidity + Sector RRG Tailwind.
    Writes results to public/emerging_leaders.json.
    """
    from rrg_emerging_calibrator import load_deployed_calibration
    from sector_data_api import ETFS, FALLBACK_HOLDINGS, PURE_PLAY_BASKETS

    calib = load_deployed_calibration()
    eng_cfg = calib.get("emerging_engine", {})
    min_score = float(eng_cfg.get("min_score", 50.0))
    max_d200 = float(eng_cfg.get("max_dist_200sma", 45.0))
    max_d21 = float(eng_cfg.get("max_dist_21ema", 15.0))
    req_a50 = bool(eng_cfg.get("require_above_sma50", True))
    req_r50 = bool(eng_cfg.get("require_sma50_rising", False))
    min_rs1 = float(eng_cfg.get("min_rs_spy_1mo", -99.0))
    min_rs3 = float(eng_cfg.get("min_rs_spy_3mo", 0.0))
    min_rp = float(eng_cfg.get("min_range_pos_20d", 0.50))
    min_ud = float(eng_cfg.get("min_ud_vol_ratio", 1.05))
    sec_mode = eng_cfg.get("require_sector_rrg_tailwind", "w_imp_lead_d_lead")

    explicit_sector_map = {}
    for etf, members in PURE_PLAY_BASKETS.items():
        for m in members:
            explicit_sector_map.setdefault(m, etf)
    for etf, members in FALLBACK_HOLDINGS.items():
        for m in members:
            explicit_sector_map.setdefault(m, etf)

    sector_postures = _load_sector_rrg_postures()

    def _passes_calibrated_gates(res, stock_close_series=None, etf_returns_df=None):
        if res is None or res['score'] < min_score:
            return False
        if res['dist_200sma'] > max_d200 or res['dist_21ema'] > max_d21:
            return False
        if req_a50 and not res['above_sma50']:
            return False
        if req_r50 and not res['sma50_rising']:
            return False
        if res['rs_spy_1mo'] < min_rs1 or res['rs_spy_3mo'] < min_rs3:
            return False
        if res['range_pos_20d'] < min_rp or res['ud_vol_20d'] < min_ud:
            return False

        t = res['ticker']
        sec_etf = explicit_sector_map.get(t)
        if not sec_etf and stock_close_series is not None and etf_returns_df is not None and not etf_returns_df.empty:
            try:
                s_ret = stock_close_series.iloc[-120:].pct_change().dropna()
                corrs = etf_returns_df.reindex(s_ret.index).corrwith(s_ret).dropna()
                if len(corrs) > 0:
                    sec_etf = str(corrs.idxmax())
            except Exception:
                sec_etf = None
        sec_etf = sec_etf or 'XLK'

        sp = sector_postures.get(sec_etf)
        if sp:
            if sec_mode == "mtf_emerging" and not sp.get("emerging_qualified"):
                return False
            elif sec_mode == "w_imp_lead_d_lead" and (sp.get("w_quad") not in ("Improving", "Leading") or sp.get("d_quad") != "Leading"):
                return False
            elif sec_mode == "w_imp_lead_d_bull" and (sp.get("w_quad") not in ("Improving", "Leading") or sp.get("d_quad") not in ("Improving", "Leading")):
                return False
            res["sector_ticker"] = sec_etf
            res["sector_name"] = sp.get("name", ETFS.get(sec_etf, sec_etf))
            res["sector_w_quad"] = sp.get("w_quad")
            res["sector_d_quad"] = sp.get("d_quad")
            res["sector_emerging_qualified"] = bool(sp.get("emerging_qualified"))
        else:
            res["sector_ticker"] = sec_etf
            res["sector_name"] = ETFS.get(sec_etf, sec_etf)
            res["sector_w_quad"] = "Unknown"
            res["sector_d_quad"] = "Unknown"
            res["sector_emerging_qualified"] = False

        res["calibration_verified"] = True
        return True

    candidates = []
    lakehouse_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'daily_ohlcv.parquet')
    etf_set = set(ETFS.keys()) | {'SPY'}

    if os.path.exists(lakehouse_path):
        print(f"Scanning full DuckDB Lakehouse for Calibrated Emerging Market Leaders...")
        try:
            import duckdb
            con = duckdb.connect()
            df_l = con.execute(f"SELECT Ticker, CAST(Date AS DATE) AS Date, Open, High, Low, Close, Volume FROM '{lakehouse_path}' WHERE Date >= CURRENT_DATE - INTERVAL 365 DAY ORDER BY Ticker, Date ASC").df()
            con.close()
            df_l['Date'] = pd.to_datetime(df_l['Date'])

            spy_g = df_l[df_l['Ticker'] == 'SPY'].drop_duplicates(subset=['Date'], keep='last')
            spy_series = spy_g.set_index('Date')['Close'].sort_index() if len(spy_g) > 0 else None

            etf_df_raw = df_l[df_l['Ticker'].isin(ETFS.keys())].drop_duplicates(subset=['Date', 'Ticker'], keep='last')
            etf_piv = etf_df_raw.pivot(index='Date', columns='Ticker', values='Close').sort_index()
            etf_returns_df = etf_piv.iloc[-120:].pct_change().dropna(how='all')

            grouped = df_l[~df_l['Ticker'].isin(etf_set)].groupby('Ticker')
            for ticker, g in grouped:
                if len(g) < 80: continue
                g = g.drop_duplicates(subset=['Date'], keep='last')
                curr_c = float(g['Close'].values[-1])
                if curr_c < 5.0: continue

                vol_sma20 = float(g['Volume'].iloc[-20:].mean())
                dv_sma20 = float((g['Close'].iloc[-20:] * g['Volume'].iloc[-20:]).mean())
                if vol_sma20 < 5_000_000 and dv_sma20 < 100_000_000:
                    continue

                g_df = g.set_index('Date').sort_index()
                res = evaluate_emerging_leader_setup(ticker, g_df, spy_series=spy_series)
                if _passes_calibrated_gates(res, stock_close_series=g_df['Close'], etf_returns_df=etf_returns_df):
                    candidates.append(res)
        except Exception as e:
            print(f"DuckDB scan error: {e}")

    if not candidates and not os.path.exists(lakehouse_path):
        if universe is None:
            from screener_engine import UNIVERSE
            universe = UNIVERSE

        print(f"Running fallback Emerging Leader Engine on {len(universe)} tickers...")
        spy_df = yf.download('SPY', period='1y', interval='1d', progress=False)['Close']
        spy_series = spy_df.iloc[:,0] if hasattr(spy_df, 'columns') and isinstance(spy_df, pd.DataFrame) else spy_df
        df_all = yf.download(universe, period='1y', interval='1d', group_by='ticker', progress=False)

        for ticker in universe:
            try:
                if ticker not in df_all: continue
                tdf = df_all[ticker].dropna()
                if len(tdf) < 80: continue

                res = evaluate_emerging_leader_setup(ticker, tdf, spy_series=spy_series)
                if _passes_calibrated_gates(res):
                    candidates.append(res)
            except Exception:
                pass

    candidates.sort(key=lambda x: x['score'], reverse=True)

    output_path = '/Users/amitkumar/Desktop/SectorTrackerApp/public/emerging_leaders.json'
    with open(output_path, 'w') as f:
        json.dump({
            "updated_at": pd.Timestamp.now().isoformat(),
            "calibration_verified": True,
            "sector_tailwind_mode": sec_mode,
            "min_score_applied": min_score,
            "count": len(candidates),
            "candidates": candidates
        }, f, indent=2)

    print(f"Successfully generated Calibrated Emerging Leader results ({len(candidates)} candidates) at {output_path}")
    return candidates

if __name__ == "__main__":
    run_emerging_leader_scanner()

