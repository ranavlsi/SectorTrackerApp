import React, { useState, useEffect, useCallback } from 'react';
import { RefreshCw } from 'lucide-react';

const fmtMoneyM = (val, showPlus = true) => {
  const n = Number(val);
  if (!Number.isFinite(n)) return '$0.0M';
  const sign = n < 0 ? '-' : n > 0 && showPlus ? '+' : '';
  return `${sign}$${Math.abs(n).toFixed(1)}M`;
};

const fmtPrice = (val, dec = 2) => {
  const n = Number(val);
  if (!Number.isFinite(n) || n <= 0) return '—';
  return `$${n.toFixed(dec)}`;
};

const fmtPct = (val, dec = 2, showPlus = true) => {
  const n = Number(val);
  if (!Number.isFinite(n)) return '0.00%';
  return `${n > 0 && showPlus ? '+' : ''}${n.toFixed(dec)}%`;
};

const fmtVol = (val) => {
  const n = Number(val);
  if (!Number.isFinite(n) || n <= 0) return '0';
  if (n >= 1e6) return `${(n / 1e6).toFixed(2)}M`;
  if (n >= 1e3) return `${(n / 1e3).toFixed(1)}K`;
  return Math.round(n).toLocaleString();
};

const IndexMiniChart = ({ series = [], vwap, callWall, putWall, gammaFlip, aboveVwap }) => {
  const W = 380;
  const H = 88;
  const padL = 8;
  const padR = 64;
  const padT = 10;
  const padB = 10;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;

  const valid = (series || []).filter((p) => Number.isFinite(Number(p?.c)) && Number(p.c) > 0);
  if (valid.length < 2) {
    return (
      <div className="sq-chart-empty">
        Intraday 5m chart waiting for live bars...
      </div>
    );
  }

  const closes = valid.map((p) => Number(p.c));
  const vwaps = valid.map((p) => Number(p.vwap || p.c));
  let minP = Math.min(...closes, ...vwaps);
  let maxP = Math.max(...closes, ...vwaps);
  const spanRaw = Math.max(0.5, maxP - minP);

  // Include nearby dealer walls inside the Y range only when close enough not to crush the 5m curve
  const includeIfNear = (lvl) => {
    const n = Number(lvl);
    if (!Number.isFinite(n) || n <= 0) return false;
    return n >= minP - spanRaw * 0.9 && n <= maxP + spanRaw * 0.9;
  };
  const showCw = includeIfNear(callWall);
  const showPw = includeIfNear(putWall);
  const showGf = includeIfNear(gammaFlip);
  if (showCw) maxP = Math.max(maxP, Number(callWall));
  if (showPw) minP = Math.min(minP, Number(putWall));
  if (showGf) {
    minP = Math.min(minP, Number(gammaFlip));
    maxP = Math.max(maxP, Number(gammaFlip));
  }

  const margin = Math.max(0.15, (maxP - minP) * 0.12);
  const yLo = minP - margin;
  const yHi = maxP + margin;
  const ySpan = Math.max(0.25, yHi - yLo);

  const toX = (i) => padL + (i / Math.max(1, valid.length - 1)) * plotW;
  const toY = (p) => padT + (1 - (p - yLo) / ySpan) * plotH;

  const pricePts = valid.map((p, i) => `${toX(i).toFixed(1)},${toY(Number(p.c)).toFixed(1)}`).join(' ');
  const vwapPts = valid.map((p, i) => `${toX(i).toFixed(1)},${toY(Number(p.vwap || p.c)).toFixed(1)}`).join(' ');
  const lineColor = aboveVwap ? '#10b981' : '#f87171';
  const lastX = toX(valid.length - 1);
  const lastY = toY(closes[closes.length - 1]);

  // De-collide right-axis tags
  const rawTags = [];
  if (showCw) rawTags.push({ key: 'CW', label: `CW $${Number(callWall).toFixed(0)}`, y: toY(Number(callWall)), color: '#34d399' });
  if (showGf) rawTags.push({ key: 'GF', label: `GF $${Number(gammaFlip).toFixed(0)}`, y: toY(Number(gammaFlip)), color: '#fbbf24' });
  if (showPw) rawTags.push({ key: 'PW', label: `PW $${Number(putWall).toFixed(0)}`, y: toY(Number(putWall)), color: '#f87171' });
  if (Number.isFinite(Number(vwap)) && Number(vwap) > 0) {
    rawTags.push({ key: 'VW', label: `VW ${Number(vwap).toFixed(2)}`, y: toY(Number(vwap)), color: '#38bdf8', noLine: true });
  }
  rawTags.sort((a, b) => a.y - b.y);
  let lastTagY = 6;
  const spacedTags = rawTags.map((tg) => {
    const ty = Math.max(padT + 4, Math.min(H - 6, Math.max(tg.y, lastTagY)));
    lastTagY = ty + 11;
    return { ...tg, tagY: ty };
  });

  return (
    <svg className="sq-mini-chart" viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none">
      {/* Subtle horizontal grid */}
      <line x1={padL} y1={padT + plotH * 0.5} x2={padL + plotW} y2={padT + plotH * 0.5} stroke="rgba(148,163,184,0.1)" strokeWidth="1" />

      {/* Dealer level lines */}
      {rawTags.filter((tg) => !tg.noLine).map((tg) => (
        <line
          key={`ln-${tg.key}`}
          x1={padL}
          y1={tg.y}
          x2={padL + plotW}
          y2={tg.y}
          stroke={tg.color}
          strokeOpacity="0.45"
          strokeDasharray="3,3"
          strokeWidth="1"
        />
      ))}

      {/* VWAP Curve */}
      <polyline fill="none" stroke="#38bdf8" strokeWidth="1.25" strokeDasharray="4,2.5" strokeOpacity="0.85" points={vwapPts} />

      {/* Price Curve */}
      <polyline fill="none" stroke={lineColor} strokeWidth="1.8" strokeLinejoin="round" strokeLinecap="round" points={pricePts} />

      {/* Last live dot */}
      <circle cx={lastX} cy={lastY} r="3" fill={lineColor} stroke="#0f172a" strokeWidth="1.2" />

      {/* Right-aligned level labels */}
      {spacedTags.map((tg) => (
        <text
          key={`tx-${tg.key}`}
          x={padL + plotW + 5}
          y={tg.tagY + 3}
          fill={tg.color}
          fontSize="8.5"
          fontFamily="monospace"
          fontWeight="700"
        >
          {tg.label}
        </text>
      ))}
    </svg>
  );
};

const SpyQqqPositioningWidget = ({ onInspectTicker, visible = true, onToggleVisible }) => {
  const [pulse, setPulse] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const fetchPulse = useCallback(async (force = false) => {
    setLoading(true);
    try {
      const url = force ? '/api/options_screener/index_pulse?force=1' : '/api/options_screener/index_pulse';
      const res = await fetch(url, { cache: 'no-store' });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const json = await res.json();
      if (json && json.indices) {
        setPulse(json);
        setError(null);
      }
    } catch (e) {
      setError(e?.message || 'Unable to load SPY/QQQ pulse');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchPulse(false);
    const id = setInterval(() => {
      if (document.visibilityState === 'visible') fetchPulse(false);
    }, 60000);
    return () => clearInterval(id);
  }, [fetchPulse]);

  if (!visible) return null;

  const cross = pulse?.cross_index || {};
  const spy = pulse?.indices?.SPY;
  const qqq = pulse?.indices?.QQQ;

  const renderCard = (doc) => {
    if (!doc) return null;
    const sym = doc.ticker;
    const spot = Number(doc.spot_price || 0);
    const chg = Number(doc.day_change_pct || 0);
    const f = doc.flow || {};
    const t = doc.technicals || {};
    const v = doc.verdict || {};

    const bullPct = Math.max(0, Math.min(100, Number(f.bull_flow_pct ?? 50)));
    const bearPct = Math.max(0, 100 - bullPct);
    const posGex = f.dealer_regime === 'POSITIVE_GEX';
    const orBadge = t.or_status === 'ABOVE_ORH' ? 'ABV ORH' : t.or_status === 'BELOW_ORL' ? 'BLW ORL' : 'IN OR';
    const orColor = t.or_status === 'ABOVE_ORH' ? '#34d399' : t.or_status === 'BELOW_ORL' ? '#f87171' : '#cbd5e1';
    const pdBadge = t.pd_status === 'ABOVE_PDH' ? 'ABV PDH' : t.pd_status === 'BELOW_PDL' ? 'BLW PDL' : 'IN PD Rng';
    const emaColor = t.ema_stack === 'BULLISH' ? '#34d399' : t.ema_stack === 'BEARISH' ? '#f87171' : '#94a3b8';

    return (
      <div
        key={sym}
        className="sq-card"
        data-testid={`index-pulse-card-${sym}`}
        style={{ borderColor: `${v.verdict_color || '#38bdf8'}44` }}
      >
        {/* Row 1: Identity + Verdict */}
        <div className="sq-card-top">
          <div className="sq-id-row">
            <span className="sq-ticker">{sym}</span>
            <span className="sq-spot">{fmtPrice(spot)}</span>
            <span className={`sq-chg ${chg >= 0 ? 'up' : 'dn'}`}>{fmtPct(chg)}</span>
            <span
              className="sq-verdict-badge"
              style={{
                color: v.verdict_color || '#38bdf8',
                background: `${v.verdict_color || '#38bdf8'}1d`,
                borderColor: `${v.verdict_color || '#38bdf8'}55`,
              }}
            >
              {v.verdict_badge || 'MONITORING'}
            </span>
          </div>
          <button
            type="button"
            className="sq-deep-btn"
            data-testid={`index-pulse-deep-${sym}`}
            onClick={() => onInspectTicker?.(sym, 'strike_curve')}
          >
            Deep GEX →
          </button>
        </div>

        {/* Row 2: Dual Meters (Options Flow | Technical Structure) */}
        <div className="sq-dual-grid">
          <div className="sq-panel">
            <div className="sq-panel-hdr">
              <span>⚡ OPTIONS FLOW</span>
              <span style={{ color: Number(f.net_flow_m || 0) >= 0 ? '#34d399' : '#f87171', fontFamily: 'monospace' }}>
                {fmtMoneyM(f.net_flow_m)} C-P
              </span>
            </div>
            <div className="sq-flow-bar">
              <div className="sq-flow-bar-bull" style={{ width: `${bullPct}%` }} />
              <div className="sq-flow-bar-bear" style={{ width: `${bearPct}%` }} />
            </div>
            <div className="sq-flow-stats">
              <span style={{ color: '#34d399' }}>{bullPct.toFixed(0)}% Call Δ</span>
              <span style={{ color: '#cbd5e1' }}>
                Vol {fmtVol(f.total_vol)} ({Number(f.call_vol_pct || 0).toFixed(0)}%C)
              </span>
              <span style={{ color: '#f87171' }}>{bearPct.toFixed(0)}% Put Δ</span>
            </div>
            <div className="sq-chip-row">
              <span className="sq-mini-chip">
                {f.front_dte_label || '0DTE'}: <strong>{Number(f.front_vol_share_pct || 0).toFixed(0)}%</strong> ·{' '}
                <span style={{ color: Number(f.front_net_prem_m || 0) >= 0 ? '#34d399' : '#f87171' }}>
                  {fmtMoneyM(f.front_net_prem_m)}
                </span>
              </span>
              <span className={`sq-mini-chip ${Number(f.net_delta_flow_b || 0) >= 0 ? 'pos' : 'neg'}`}>
                Δ {Number(f.net_delta_flow_b || 0) >= 0 ? '+' : '-'}${Math.abs(Number(f.net_delta_flow_b || 0)).toFixed(1)}B
              </span>
              <span className={`sq-mini-chip ${posGex ? 'pos' : 'neg'}`}>
                {posGex ? '+GEX Pin' : '-GEX Accel'} {fmtMoneyM(f.net_gex)}
              </span>
              <span className="sq-mini-chip">
                PCR <strong>{Number(f.pcr_vol || 1).toFixed(2)}</strong>
              </span>
            </div>
          </div>

          <div className="sq-panel">
            <div className="sq-panel-hdr">
              <span>📐 TECHNICALS (5m)</span>
              <span style={{ color: t.above_vwap ? '#34d399' : '#f87171', fontFamily: 'monospace' }}>
                {fmtPct(t.vwap_dist_pct)} {t.above_vwap ? 'ABV' : 'BLW'} VWAP
              </span>
            </div>
            <div className="sq-tech-grid">
              <div>
                <span className="sq-lbl">VWAP</span>
                <strong style={{ color: '#38bdf8' }}>{fmtPrice(t.vwap)}</strong>
              </div>
              <div>
                <span className="sq-lbl">30m OR</span>
                <strong style={{ color: orColor }}>{orBadge}</strong>
              </div>
              <div>
                <span className="sq-lbl">EMA 9/21</span>
                <strong style={{ color: emaColor }}>{t.ema_stack || 'NEUTRAL'}</strong>
              </div>
              <div>
                <span className="sq-lbl">RSI 14</span>
                <strong style={{ color: Number(t.rsi_14) >= 65 ? '#f59e0b' : Number(t.rsi_14) <= 35 ? '#38bdf8' : '#e2e8f0' }}>
                  {Number(t.rsi_14 || 50).toFixed(1)}
                </strong>
              </div>
              <div>
                <span className="sq-lbl">ATR Used</span>
                <strong style={{ color: Number(t.atr_used_pct) >= 95 ? '#f59e0b' : '#e2e8f0' }}>
                  {Number(t.atr_used_pct || 0).toFixed(0)}%
                </strong>
              </div>
              <div>
                <span className="sq-lbl">Prev Day</span>
                <strong style={{ color: '#cbd5e1' }}>{pdBadge}</strong>
              </div>
            </div>
          </div>
        </div>

        {/* Row 3: Pure-SVG Intraday Chart + Dealer Levels Ladder */}
        <div className="sq-chart-wrap">
          <IndexMiniChart
            series={t.chart_series || []}
            vwap={t.vwap}
            callWall={f.call_wall}
            putWall={f.put_wall}
            gammaFlip={f.gamma_flip}
            aboveVwap={Boolean(t.above_vwap)}
          />
          <div className="sq-levels-strip">
            <span className="sq-lvl-pill pw">
              PW {fmtPrice(f.put_wall, 0)} <small>({fmtPct(-Math.abs(Number(f.pw_dist_pct || 0)), 1, false)})</small>
            </span>
            <span className="sq-lvl-pill gf">
              Flip {fmtPrice(f.gamma_flip, 2)}
            </span>
            <span className="sq-lvl-pill mp">
              MP {fmtPrice(f.max_pain, 0)}
            </span>
            <span className="sq-lvl-pill cw">
              CW {fmtPrice(f.call_wall, 0)} <small>({fmtPct(Number(f.cw_dist_pct || 0), 1, true)})</small>
            </span>
          </div>
        </div>

        {/* Row 4: Top 3 Big-Money Contracts Today */}
        {(f.top_contracts || []).length > 0 && (
          <div className="sq-contracts-row">
            <span className="sq-lbl" style={{ alignSelf: 'center', marginRight: 2 }}>Top Flow:</span>
            {(f.top_contracts || []).map((c) => {
              const isCall = c.option_type === 'CALL';
              const sideColor = c.exec_side === 'ASK' ? '#34d399' : c.exec_side === 'BID' ? '#f87171' : '#cbd5e1';
              return (
                <span
                  key={`${sym}-${c.contract_label}`}
                  className={`sq-contract-pill ${isCall ? 'call' : 'put'}`}
                  title={`Vol ${fmtVol(c.volume)} · OI ${fmtVol(c.open_interest)} · Vol/OI ${c.vol_oi_ratio}x · Mark $${Number(c.last_price).toFixed(2)}`}
                >
                  <strong>{c.contract_label}</strong>
                  <span>${Number(c.est_premium_m || 0).toFixed(1)}M</span>
                  <span style={{ color: sideColor, fontWeight: 800 }}>{c.exec_side}</span>
                </span>
              );
            })}
          </div>
        )}

        {/* Row 5: Big-Money Positioning Readout */}
        <div className="sq-readout">
          <div className="sq-headline">{v.headline}</div>
          <div className="sq-playbook">{v.playbook}</div>
        </div>
      </div>
    );
  };

  return (
    <div className="sq-widget" data-testid="spy-qqq-pulse-widget">
      <div className="sq-hdr">
        <div className="sq-hdr-left">
          <strong className="sq-title">🏛️ SPY &amp; QQQ Big-Money Positioning</strong>
          {cross.regime_badge && (
            <span
              className="sq-cross-badge"
              style={{
                color: cross.regime_color || '#38bdf8',
                background: `${cross.regime_color || '#38bdf8'}1a`,
                borderColor: `${cross.regime_color || '#38bdf8'}50`,
              }}
            >
              {cross.regime_badge}
            </span>
          )}
          {cross.summary && <span className="sq-cross-summary">{cross.summary}</span>}
        </div>
        <div className="sq-hdr-right">
          {pulse?.updated_at_et && (
            <span className="sq-time-chip">
              {pulse.is_market_open ? '🟢 LIVE' : '🕒'} {pulse.updated_at_et}
            </span>
          )}
          <button
            type="button"
            className="sq-hdr-btn"
            onClick={() => fetchPulse(true)}
            disabled={loading}
            title="Force refresh live SPY & QQQ options chains and 5m technicals"
          >
            <RefreshCw size={11} className={loading ? 'spin' : ''} /> {loading ? 'Updating' : 'Refresh'}
          </button>
          {onToggleVisible && (
            <button type="button" className="sq-hdr-btn" onClick={onToggleVisible}>
              ▲ Hide
            </button>
          )}
        </div>
      </div>

      {error && !pulse ? (
        <div className="sq-loading">Error loading SPY &amp; QQQ pulse: {error}</div>
      ) : !pulse ? (
        <div className="sq-loading">Loading live SPY &amp; QQQ options flow &amp; 5m technicals...</div>
      ) : (
        <div className="sq-grid">
          {renderCard(spy)}
          {renderCard(qqq)}
        </div>
      )}
    </div>
  );
};

export default SpyQqqPositioningWidget;
