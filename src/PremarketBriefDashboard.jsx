import React, { useState, useEffect, useMemo } from 'react';
import { RefreshCw, Send, ExternalLink, Copy, Check, Calendar, ShieldAlert, TrendingUp, Newspaper } from 'lucide-react';

const packY = (items, minGap, topB, botB) => {
  const valid = items
    .filter((it) => Number.isFinite(it.rawY) && it.rawY >= topB - 10 && it.rawY <= botB + 10)
    .sort((a, b) => a.rawY - b.rawY);
  const out = valid.map((it) => ({ ...it, y: Math.max(topB, Math.min(botB, it.rawY)) }));
  for (let i = 1; i < out.length; i += 1) {
    if (out[i].y - out[i - 1].y < minGap) out[i].y = out[i - 1].y + minGap;
  }
  if (out.length && out[out.length - 1].y > botB) {
    out[out.length - 1].y = botB;
    for (let i = out.length - 2; i >= 0; i -= 1) {
      if (out[i + 1].y - out[i].y < minGap) out[i].y = out[i + 1].y - minGap;
    }
  }
  return out;
};

const IndexExpectedMoveCard = ({ card }) => {
  if (!card || !card.spot) return null;
  const spot = Number(card.spot);
  const chg = Number(card.change_pct || 0);
  const isUp = chg >= 0;
  const em1 = Number(card.move_1d || 0);
  const em1Pct = Number(card.move_1d_pct || 0);
  const emLo = Number(card.em_low_1d || spot - em1);
  const emHi = Number(card.em_high_1d || spot + em1);
  const cw = Number(card.call_wall || 0);
  const pw = Number(card.put_wall || 0);
  const zg = Number(card.zero_gamma || 0);
  const hist = Array.isArray(card.history) ? card.history : [];

  const W = 340;
  const H = 186;
  const gx0 = 10;
  const gx1 = 262;
  const gy0 = 14;
  const gy1 = 162;
  const gw = gx1 - gx0;
  const gh = gy1 - gy0;

  const vals = hist.map((h) => Number(h.close)).filter((v) => Number.isFinite(v) && v > 0);
  const series = vals.length >= 2 ? vals : [spot, spot];
  const all = [...series, emLo, emHi, spot];
  [cw, pw, zg].forEach((lv) => {
    if (lv > 0 && Math.abs(lv - spot) / Math.max(1, spot) <= 0.08) all.push(lv);
  });
  let lo = Math.min(...all);
  let hi = Math.max(...all);
  const rng = Math.max(0.1, hi - lo);
  lo -= rng * 0.12;
  hi += rng * 0.12;
  const span = hi - lo;
  const yOf = (v) => gy1 - ((v - lo) / span) * gh;

  const linePts = series
    .map((v, i) => `${(gx0 + (i / Math.max(1, series.length - 1)) * (gw * 0.86)).toFixed(1)},${yOf(v).toFixed(1)}`)
    .join(' ');
  const lastX = gx0 + gw * 0.86;
  const lastY = yOf(spot);

  const labelRaw = [
    { id: 'ehi', rawY: yOf(emHi), txt: `+1S ${emHi.toFixed(0)}`, col: '#38bdf8' },
    { id: 'elo', rawY: yOf(emLo), txt: `-1S ${emLo.toFixed(0)}`, col: '#38bdf8' },
    { id: 'sp', rawY: lastY, txt: `S ${spot.toFixed(0)}`, col: isUp ? '#34d399' : '#fb7185' },
  ];
  if (cw > 0 && cw >= lo && cw <= hi) labelRaw.push({ id: 'cw', rawY: yOf(cw), txt: `CW ${cw.toFixed(0)}`, col: '#10b981' });
  if (pw > 0 && pw >= lo && pw <= hi) labelRaw.push({ id: 'pw', rawY: yOf(pw), txt: `PW ${pw.toFixed(0)}`, col: '#f43f5e' });
  if (zg > 0 && zg >= lo && zg <= hi) labelRaw.push({ id: 'zg', rawY: yOf(zg), txt: `ZG ${zg.toFixed(0)}`, col: '#a855f7' });
  const packed = packY(labelRaw, 15, gy0 + 6, gy1 - 6);

  return (
    <div style={{ background: 'rgba(11, 18, 34, 0.94)', border: '1px solid rgba(51,65,85,0.65)', borderRadius: 12, padding: '12px 14px', display: 'flex', flexDirection: 'column', gap: 8 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <span style={{ fontSize: '1.08rem', fontWeight: 900, fontFamily: 'monospace', color: '#f8fafc' }}>{card.symbol}</span>
          <span style={{ fontSize: '0.58rem', fontWeight: 700, padding: '1px 5px', borderRadius: 4, background: 'rgba(56,189,248,0.14)', color: '#7dd3fc' }}>
            {card.source === 'OPTIONS_GEX' ? 'GEX LIVE' : 'VIX IMPLIED'}
          </span>
        </div>
        <div style={{ textAlign: 'right', fontFamily: 'monospace' }}>
          <span style={{ fontSize: '1.02rem', fontWeight: 800, color: '#f8fafc' }}>${spot.toFixed(2)}</span>{' '}
          <span style={{ fontSize: '0.74rem', fontWeight: 800, color: isUp ? '#34d399' : '#fb7185' }}>
            {isUp ? '+' : ''}{chg.toFixed(2)}%
          </span>
        </div>
      </div>

      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.67rem', fontFamily: 'monospace', color: '#7dd3fc', background: 'rgba(2,6,23,0.65)', padding: '5px 8px', borderRadius: 6, border: '1px solid rgba(56,189,248,0.22)' }}>
        <span>1D EM: <strong>±${em1.toFixed(2)}</strong> (±{em1Pct.toFixed(2)}%)</span>
        <span>5D: ±${Number(card.move_5d || 0).toFixed(2)}</span>
      </div>

      <svg viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', height: 'auto', display: 'block', background: 'rgba(4,8,18,0.85)', borderRadius: 8, border: '1px solid rgba(51,65,85,0.45)' }}>
        {/* Shaded +-1 sigma EM channel */}
        <rect x={gx0} y={Math.max(gy0, yOf(emHi))} width={gw} height={Math.max(2, Math.min(gy1, yOf(emLo)) - Math.max(gy0, yOf(emHi)))} fill="rgba(56,189,248,0.11)" />
        <line x1={gx0} x2={gx1} y1={yOf(emHi)} y2={yOf(emHi)} stroke="#38bdf8" strokeWidth={0.9} strokeDasharray="4,3" opacity={0.85} />
        <line x1={gx0} x2={gx1} y1={yOf(emLo)} y2={yOf(emLo)} stroke="#38bdf8" strokeWidth={0.9} strokeDasharray="4,3" opacity={0.85} />

        {cw > 0 && cw >= lo && cw <= hi && <line x1={gx0} x2={gx1} y1={yOf(cw)} y2={yOf(cw)} stroke="#10b981" strokeWidth={1.1} strokeDasharray="5,3" />}
        {pw > 0 && pw >= lo && pw <= hi && <line x1={gx0} x2={gx1} y1={yOf(pw)} y2={yOf(pw)} stroke="#f43f5e" strokeWidth={1.1} strokeDasharray="5,3" />}
        {zg > 0 && zg >= lo && zg <= hi && <line x1={gx0} x2={gx1} y1={yOf(zg)} y2={yOf(zg)} stroke="#a855f7" strokeWidth={1.1} strokeDasharray="4,3" />}

        <polyline points={linePts} fill="none" stroke={series[series.length - 1] >= series[0] ? '#10b981' : '#f43f5e'} strokeWidth={2.0} />
        <circle cx={lastX} cy={lastY} r={3.8} fill={isUp ? '#34d399' : '#fb7185'} stroke="#ffffff" strokeWidth={1} />

        {packed.map((l) => (
          <g key={l.id}>
            <rect x={gx1 + 4} y={l.y - 6.5} width={70} height={13} rx={3} fill={`${l.col}28`} stroke={`${l.col}66`} strokeWidth={0.7} />
            <text x={gx1 + 8} y={l.y + 3} fontSize="8.2" fontWeight="800" fill={l.col} fontFamily="monospace">{l.txt}</text>
          </g>
        ))}
      </svg>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 4, fontSize: '0.6rem', fontFamily: 'monospace', textAlign: 'center' }}>
        <div style={{ background: 'rgba(2,6,23,0.6)', padding: '4px', borderRadius: 5 }}>
          <div style={{ color: '#64748b' }}>CW</div>
          <div style={{ color: '#34d399', fontWeight: 800 }}>${cw.toFixed(0)}</div>
        </div>
        <div style={{ background: 'rgba(2,6,23,0.6)', padding: '4px', borderRadius: 5 }}>
          <div style={{ color: '#64748b' }}>PW</div>
          <div style={{ color: '#fb7185', fontWeight: 800 }}>${pw.toFixed(0)}</div>
        </div>
        <div style={{ background: 'rgba(2,6,23,0.6)', padding: '4px', borderRadius: 5 }}>
          <div style={{ color: '#64748b' }}>ZG</div>
          <div style={{ color: '#c084fc', fontWeight: 800 }}>${zg.toFixed(0)}</div>
        </div>
        <div style={{ background: 'rgba(2,6,23,0.6)', padding: '4px', borderRadius: 5 }}>
          <div style={{ color: '#64748b' }}>IV</div>
          <div style={{ color: '#fde68a', fontWeight: 800 }}>{Number(card.atm_iv_pct || 0).toFixed(1)}%</div>
        </div>
      </div>
      <div style={{ fontSize: '0.6rem', color: '#94a3b8', fontFamily: 'monospace' }}>
        GEX: <strong style={{ color: Number(card.net_gex_m || 0) >= 0 ? '#34d399' : '#fb7185' }}>{Number(card.net_gex_m || 0) >= 0 ? '+' : ''}{Number(card.net_gex_m || 0).toFixed(1)}M</strong> · {card.gamma_regime}
      </div>
    </div>
  );
};

const VixRegimeSvgChart = ({ vix }) => {
  if (!vix) return null;
  const hist = Array.isArray(vix.history_20d) ? vix.history_20d : [];
  const spot = Number(vix.spot || 16.5);
  const v3m = Number(vix.vix3m || 0);
  const vals = hist.map((p) => Number(p.close)).filter((v) => Number.isFinite(v) && v > 0);
  const series = vals.length >= 2 ? vals : [spot, spot];
  const all = [...series, 12, 26, ...(v3m > 0 ? [v3m] : [])];
  const lo = Math.max(8, Math.min(...all) - 1.5);
  const hi = Math.max(...all) + 1.5;
  const rng = Math.max(1, hi - lo);
  const W = 540;
  const H = 195;
  const gx0 = 36;
  const gx1 = 472;
  const gy0 = 14;
  const gy1 = 166;
  const gw = gx1 - gx0;
  const gh = gy1 - gy0;
  const yOf = (v) => gy1 - ((Math.max(lo, Math.min(hi, v)) - lo) / rng) * gh;
  const pts = series.map((v, i) => `${(gx0 + (i / Math.max(1, series.length - 1)) * gw).toFixed(1)},${yOf(v).toFixed(1)}`).join(' ');

  return (
    <svg viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', height: 'auto', display: 'block', background: 'rgba(4,8,18,0.88)', borderRadius: 8, border: '1px solid rgba(51,65,85,0.45)' }}>
      {/* Regime bands */}
      <rect x={gx0} y={yOf(15)} width={gw} height={Math.max(0, yOf(lo) - yOf(15))} fill="rgba(16,185,129,0.10)" />
      <rect x={gx0} y={yOf(20)} width={gw} height={Math.max(0, yOf(15) - yOf(20))} fill="rgba(56,189,248,0.08)" />
      <rect x={gx0} y={yOf(25)} width={gw} height={Math.max(0, yOf(20) - yOf(25))} fill="rgba(245,158,11,0.10)" />
      <rect x={gx0} y={yOf(hi)} width={gw} height={Math.max(0, yOf(25) - yOf(hi))} fill="rgba(244,63,94,0.12)" />

      {[12, 15, 20, 25, 30].filter((lv) => lv >= lo && lv <= hi).map((lv) => (
        <g key={lv}>
          <line x1={gx0} x2={gx1} y1={yOf(lv)} y2={yOf(lv)} stroke="rgba(71,85,105,0.4)" strokeDasharray="3,4" />
          <text x={gx0 - 6} y={yOf(lv) + 3} textAnchor="end" fontSize="9" fill="#64748b" fontFamily="monospace">{lv}</text>
        </g>
      ))}
      {v3m > 0 && v3m >= lo && v3m <= hi && (
        <g>
          <line x1={gx0} x2={gx1} y1={yOf(v3m)} y2={yOf(v3m)} stroke="#a855f7" strokeWidth={1.1} strokeDasharray="5,3" />
          <text x={gx1 + 5} y={yOf(v3m) + 3} fontSize="8.8" fontWeight="800" fill="#c084fc" fontFamily="monospace">V3M {v3m.toFixed(1)}</text>
        </g>
      )}
      <polyline points={pts} fill="none" stroke="#fbbf24" strokeWidth={2.2} />
      <circle cx={gx1} cy={yOf(spot)} r={4} fill="#fbbf24" stroke="#0f172a" strokeWidth={1.2} />
      <text x={gx1 + 5} y={yOf(spot) - 7} fontSize="9" fontWeight="800" fill="#fde68a" fontFamily="monospace">VIX {spot.toFixed(2)}</text>

      {hist.length >= 2 && (
        <>
          <text x={gx0} y={H - 8} fontSize="8.5" fill="#64748b" fontFamily="monospace">{hist[0].date}</text>
          <text x={(gx0 + gx1) / 2} y={H - 8} textAnchor="middle" fontSize="8.5" fill="#64748b" fontFamily="monospace">{hist[Math.floor(hist.length / 2)].date}</text>
          <text x={gx1} y={H - 8} textAnchor="end" fontSize="8.5" fill="#64748b" fontFamily="monospace">{hist[hist.length - 1].date}</text>
        </>
      )}
    </svg>
  );
};

export default function PremarketBriefDashboard({ onTickerClick }) {
  const [brief, setBrief] = useState(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [sendingTg, setSendingTg] = useState(false);
  const [toast, setToast] = useState(null);
  const [newsFilter, setNewsFilter] = useState('all');
  const [copiedTk, setCopiedTk] = useState(null);

  const loadBrief = async (force = false) => {
    if (force) setRefreshing(true);
    else setLoading(true);
    try {
      const url = `/api/premarket_brief${force ? '?refresh=1' : ''}`;
      const res = await fetch(url);
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
      setBrief(data);
    } catch (err) {
      setToast({ type: 'error', msg: `Failed to load brief: ${err.message}` });
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => {
    loadBrief(false);
  }, []);

  const handleSendTelegram = async () => {
    setSendingTg(true);
    setToast(null);
    try {
      const res = await fetch('/api/premarket_brief/send_telegram', { method: 'POST' });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
      setToast({ type: 'ok', msg: data.message || 'Premarket Brief + Charts sent to Telegram!' });
    } catch (err) {
      setToast({ type: 'error', msg: `Telegram dispatch failed: ${err.message}` });
    } finally {
      setSendingTg(false);
    }
  };

  const filteredNews = useMemo(() => {
    const all = Array.isArray(brief?.news) ? brief.news : [];
    if (newsFilter === 'all') return all;
    return all.filter((n) => n.category === newsFilter);
  }, [brief, newsFilter]);

  const combinedBars = useMemo(() => {
    const ca = (brief?.cross_assets || []).slice(0, 6).map((x) => ({ label: x.label, sub: `${x.spot}`, pct: Number(x.change_pct || 0) }));
    const sc = (brief?.sectors || []).slice(0, 6).map((s) => ({ label: `${s.symbol} (${s.name})`, sub: `$${s.spot}`, pct: Number(s.change_pct || 0) }));
    return [...ca, ...sc].sort((a, b) => b.pct - a.pct);
  }, [brief]);

  const maxBarAbs = useMemo(() => Math.max(1, ...combinedBars.map((b) => Math.abs(b.pct))), [combinedBars]);

  if (loading && !brief) {
    return (
      <div style={{ padding: '4rem 2rem', textAlign: 'center', color: '#94a3b8', fontFamily: 'monospace' }}>
        🌅 Building Institutional Premarket Brief (Risk Regime, VIX, SPY/QQQ/SPX EM, Calendar, Fed Speak &amp; News)...
      </div>
    );
  }

  const regime = brief?.regime || {};
  const vix = brief?.vix || {};
  const idxMap = brief?.index_expected_moves || {};
  const cal = brief?.calendar || {};
  const fed = brief?.fed_speak || {};
  const iPlans = brief?.index_trade_plans || [];
  const gappers = brief?.top_gappers || [];
  const rCol = regime.regime_color || '#f59e0b';

  return (
    <div data-testid="premarket-brief-dashboard" style={{ display: 'flex', flexDirection: 'column', gap: '16px', paddingBottom: '2rem', color: '#e2e8f0' }}>
      {/* 1. HEADER & RISK-ON / RISK-OFF COMMAND STRIP */}
      <div style={{ background: 'linear-gradient(135deg, rgba(15,23,42,0.96), rgba(9,14,28,0.98))', border: `1px solid ${rCol}55`, borderRadius: 14, padding: '16px 20px', display: 'flex', flexDirection: 'column', gap: 12 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 12 }}>
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
              <h2 style={{ margin: 0, fontSize: '1.32rem', fontWeight: 900, color: '#f8fafc' }}>🌅 Institutional Premarket Brief</h2>
              <span style={{ fontSize: '0.66rem', fontWeight: 800, padding: '3px 8px', borderRadius: 6, background: `${rCol}22`, color: rCol, border: `1px solid ${rCol}66` }}>
                {regime.regime_label || 'NEUTRAL'} · {Number(regime.risk_score || 50).toFixed(0)}/100
              </span>
              {brief?.session_phase && (
                <span style={{ fontSize: '0.64rem', fontWeight: 800, padding: '2px 7px', borderRadius: 5, background: 'rgba(56,189,248,0.14)', color: '#7dd3fc', border: '1px solid rgba(56,189,248,0.35)' }}>
                  {brief.session_phase}
                </span>
              )}
            </div>
            <div style={{ fontSize: '0.72rem', color: '#94a3b8', marginTop: 4, fontFamily: 'monospace' }}>
              {brief?.timestamp_et} · Built in {brief?.build_sec || 0}s · Live Risk-On/Off, VIX, SPY/QQQ/SPX Expected Moves, Calendar, Fed Speak, News &amp; Trade Plans
            </div>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <button
              type="button"
              data-testid="premarket-refresh-btn"
              onClick={() => loadBrief(true)}
              disabled={refreshing}
              style={{ display: 'inline-flex', alignItems: 'center', gap: 6, padding: '7px 12px', borderRadius: 8, border: '1px solid rgba(56,189,248,0.5)', background: 'rgba(56,189,248,0.15)', color: '#7dd3fc', fontSize: '0.75rem', fontWeight: 800, cursor: 'pointer' }}
            >
              <RefreshCw size={13} className={refreshing ? 'spin' : ''} />
              {refreshing ? 'Refreshing...' : 'Refresh Brief'}
            </button>
            <button
              type="button"
              data-testid="premarket-send-tg-btn"
              onClick={handleSendTelegram}
              disabled={sendingTg}
              style={{ display: 'inline-flex', alignItems: 'center', gap: 6, padding: '7px 12px', borderRadius: 8, border: '1px solid rgba(16,185,129,0.5)', background: 'rgba(16,185,129,0.18)', color: '#6ee7b7', fontSize: '0.75rem', fontWeight: 800, cursor: 'pointer' }}
            >
              <Send size={13} />
              {sendingTg ? 'Sending...' : 'Send to Telegram'}
            </button>
          </div>
        </div>

        {toast && (
          <div style={{ padding: '7px 11px', borderRadius: 8, fontSize: '0.73rem', fontWeight: 700, background: toast.type === 'ok' ? 'rgba(16,185,129,0.16)' : 'rgba(244,63,94,0.16)', color: toast.type === 'ok' ? '#6ee7b7' : '#fda4af', border: `1px solid ${toast.type === 'ok' ? 'rgba(16,185,129,0.45)' : 'rgba(244,63,94,0.45)'}` }}>
            {toast.msg}
          </div>
        )}

        {/* Risk-On/Off Gauge Bar + Event Banner */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
          <div style={{ position: 'relative', height: 10, borderRadius: 999, background: 'linear-gradient(90deg, #f43f5e 0%, #f59e0b 50%, #10b981 100%)', opacity: 0.9 }}>
            <div style={{ position: 'absolute', top: -4, bottom: -4, left: `calc(${Math.max(2, Math.min(98, Number(regime.risk_score || 50)))}% - 3px)`, width: 6, borderRadius: 3, background: '#f8fafc', boxShadow: '0 0 8px rgba(255,255,255,0.9)' }} />
          </div>
          <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.62rem', fontFamily: 'monospace', color: '#94a3b8' }}>
            <span>0 RISK-OFF</span><span>50 NEUTRAL</span><span>100 RISK-ON</span>
          </div>
        </div>

        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
          {(regime.drivers || []).map((d, i) => {
            const c = d.status === 'BULL' ? '#34d399' : d.status === 'BEAR' ? '#fb7185' : '#fbbf24';
            return (
              <span key={i} style={{ fontSize: '0.66rem', fontFamily: 'monospace', padding: '3px 8px', borderRadius: 6, background: `${c}18`, color: c, border: `1px solid ${c}44` }}>
                <strong>{d.label}:</strong> {d.detail}
              </span>
            );
          })}
        </div>

        <div style={{ padding: '7px 11px', borderRadius: 8, fontSize: '0.73rem', fontWeight: 700, background: cal.has_high_impact_today ? 'rgba(244,63,94,0.16)' : cal.has_fed_speak_today ? 'rgba(245,158,11,0.16)' : 'rgba(16,185,129,0.12)', color: cal.has_high_impact_today ? '#fda4af' : cal.has_fed_speak_today ? '#fde68a' : '#6ee7b7', border: `1px solid ${cal.has_high_impact_today ? 'rgba(244,63,94,0.4)' : cal.has_fed_speak_today ? 'rgba(245,158,11,0.4)' : 'rgba(16,185,129,0.35)'}` }}>
          {cal.event_risk_banner}
        </div>
      </div>

      {/* 2. SPY / QQQ / SPX EXPECTED MOVE & GEX WALLS CHARTS */}
      <div data-testid="premarket-index-charts" style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(310px, 1fr))', gap: 14 }}>
        {['SPY', 'QQQ', 'SPX'].map((sym) => (
          <IndexExpectedMoveCard key={sym} card={idxMap[sym]} />
        ))}
      </div>

      {/* 3. VIX TERM STRUCTURE & CROSS-ASSET / SECTOR HEAT */}
      <div data-testid="premarket-macro-charts" style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(360px, 1fr))', gap: 14 }}>
        <div style={{ background: 'rgba(11, 18, 34, 0.94)', border: '1px solid rgba(51,65,85,0.65)', borderRadius: 12, padding: 14, display: 'flex', flexDirection: 'column', gap: 10 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 6 }}>
            <span style={{ fontSize: '0.86rem', fontWeight: 800, color: '#fbbf24' }}>📊 VIX 20D Trend &amp; Volatility Term Structure</span>
            <span style={{ fontSize: '0.64rem', fontFamily: 'monospace', padding: '2px 7px', borderRadius: 5, background: 'rgba(168,85,247,0.16)', color: '#d8b4fe' }}>
              {vix.term_state} · Ratio {Number(vix.term_ratio || 1).toFixed(2)}
            </span>
          </div>
          <VixRegimeSvgChart vix={vix} />
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 6, fontFamily: 'monospace', fontSize: '0.66rem', textAlign: 'center' }}>
            {[
              ['VIX9D', Number(vix.vix9d || 0).toFixed(2), '#38bdf8'],
              ['VIX', `${Number(vix.spot || 0).toFixed(2)} (${Number(vix.change_pct || 0) >= 0 ? '+' : ''}${Number(vix.change_pct || 0).toFixed(1)}%)`, '#fbbf24'],
              ['VIX3M', Number(vix.vix3m || 0).toFixed(2), '#c084fc'],
              ['Implied SPX 1D', `±${Number(vix.implied_spx_1d_pct || 0).toFixed(2)}%`, '#34d399'],
            ].map(([lbl, val, col]) => (
              <div key={lbl} style={{ background: 'rgba(2,6,23,0.65)', padding: '6px 4px', borderRadius: 6 }}>
                <div style={{ color: '#64748b', fontSize: '0.57rem' }}>{lbl}</div>
                <div style={{ color: col, fontWeight: 800 }}>{val}</div>
              </div>
            ))}
          </div>
        </div>

        <div style={{ background: 'rgba(11, 18, 34, 0.94)', border: '1px solid rgba(51,65,85,0.65)', borderRadius: 12, padding: 14, display: 'flex', flexDirection: 'column', gap: 8 }}>
          <div style={{ fontSize: '0.86rem', fontWeight: 800, color: '#38bdf8' }}>🌍 Cross-Asset &amp; Sector Performance (%)</div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
            {combinedBars.map((b) => {
              const up = b.pct >= 0;
              const pctW = Math.min(100, (Math.abs(b.pct) / maxBarAbs) * 100);
              return (
                <div key={b.label} style={{ display: 'grid', gridTemplateColumns: '125px 1fr 62px', gap: 8, alignItems: 'center', fontSize: '0.67rem', fontFamily: 'monospace' }}>
                  <span style={{ color: '#cbd5e1', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{b.label}</span>
                  <div style={{ position: 'relative', height: 10, background: 'rgba(30,41,59,0.7)', borderRadius: 4, overflow: 'hidden' }}>
                    <div style={{ position: 'absolute', left: '50%', top: 0, bottom: 0, width: 1, background: 'rgba(148,163,184,0.4)' }} />
                    <div
                      style={{
                        position: 'absolute',
                        top: 1,
                        bottom: 1,
                        width: `${pctW / 2}%`,
                        left: up ? '50%' : `${50 - pctW / 2}%`,
                        background: up ? '#10b981' : '#f43f5e',
                        borderRadius: 2,
                      }}
                    />
                  </div>
                  <span style={{ textAlign: 'right', fontWeight: 800, color: up ? '#34d399' : '#fb7185' }}>
                    {up ? '+' : ''}{b.pct.toFixed(2)}%
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* 4. SCHEDULED ECONOMIC EVENTS & FED SPEAK */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(360px, 1fr))', gap: 14 }}>
        <div data-testid="premarket-calendar" style={{ background: 'rgba(11, 18, 34, 0.94)', border: '1px solid rgba(51,65,85,0.65)', borderRadius: 12, padding: 14, display: 'flex', flexDirection: 'column', gap: 10 }}>
          <div style={{ fontSize: '0.88rem', fontWeight: 800, color: '#f8fafc', display: 'flex', alignItems: 'center', gap: 6 }}>
            <Calendar size={15} color="#38bdf8" /> Scheduled Economic Events (Today &amp; Week Ahead)
          </div>
          <div style={{ fontSize: '0.68rem', fontWeight: 800, color: '#7dd3fc' }}>TODAY&apos;S EVENTS ({(cal.today_events || []).length})</div>
          {(cal.today_events || []).length === 0 ? (
            <div style={{ fontSize: '0.72rem', color: '#94a3b8', background: 'rgba(2,6,23,0.6)', padding: '8px 10px', borderRadius: 7 }}>
              No major USD economic releases scheduled for today.
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
              {cal.today_events.map((ev, i) => (
                <div key={i} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, background: 'rgba(2,6,23,0.68)', padding: '7px 9px', borderRadius: 7, border: `1px solid ${ev.is_high_impact ? 'rgba(244,63,94,0.45)' : 'rgba(51,65,85,0.45)'}`, fontSize: '0.7rem' }}>
                  <div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 5, flexWrap: 'wrap' }}>
                      <span style={{ fontFamily: 'monospace', color: '#7dd3fc', fontWeight: 700 }}>{ev.time_et}</span>
                      <span style={{ fontSize: '0.58rem', fontWeight: 800, padding: '1px 5px', borderRadius: 4, background: ev.is_high_impact ? 'rgba(244,63,94,0.22)' : 'rgba(245,158,11,0.18)', color: ev.is_high_impact ? '#fda4af' : '#fde68a' }}>
                        {ev.impact.toUpperCase()}
                      </span>
                      {ev.is_fed && <span style={{ fontSize: '0.58rem', fontWeight: 800, padding: '1px 5px', borderRadius: 4, background: 'rgba(168,85,247,0.2)', color: '#d8b4fe' }}>FED</span>}
                      <strong style={{ color: '#f8fafc' }}>{ev.title}</strong>
                    </div>
                  </div>
                  <div style={{ fontFamily: 'monospace', fontSize: '0.62rem', color: '#94a3b8', whiteSpace: 'nowrap' }}>
                    F:{ev.forecast} / P:{ev.previous}
                  </div>
                </div>
              ))}
            </div>
          )}

          {(cal.week_ahead_events || []).length > 0 && (
            <>
              <div style={{ fontSize: '0.68rem', fontWeight: 800, color: '#94a3b8', marginTop: 4 }}>WEEK AHEAD (HIGH / MED)</div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 4, maxHeight: 200, overflowY: 'auto' }}>
                {cal.week_ahead_events.map((ev, i) => (
                  <div key={i} style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.67rem', padding: '5px 8px', borderRadius: 6, background: 'rgba(2,6,23,0.45)', border: '1px solid rgba(51,65,85,0.35)' }}>
                    <span>
                      <span style={{ fontFamily: 'monospace', color: '#94a3b8' }}>{ev.date_label} {ev.time_et}</span>{' '}
                      <span style={{ color: ev.is_high_impact ? '#fb7185' : '#fbbf24', fontWeight: 800 }}>{ev.is_high_impact ? '●' : '○'}</span>{' '}
                      <span style={{ color: '#e2e8f0' }}>{ev.title}</span>
                    </span>
                    <span style={{ fontFamily: 'monospace', color: '#64748b' }}>F:{ev.forecast}</span>
                  </div>
                ))}
              </div>
            </>
          )}
        </div>

        <div data-testid="premarket-fed-speak" style={{ background: 'rgba(11, 18, 34, 0.94)', border: '1px solid rgba(51,65,85,0.65)', borderRadius: 12, padding: 14, display: 'flex', flexDirection: 'column', gap: 10 }}>
          <div style={{ fontSize: '0.88rem', fontWeight: 800, color: '#f8fafc', display: 'flex', alignItems: 'center', gap: 6 }}>
            <ShieldAlert size={15} color="#c084fc" /> Fed Speak &amp; Monetary Policy Releases
          </div>

          {(fed.scheduled_fed_events || []).length > 0 ? (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
              <div style={{ fontSize: '0.66rem', fontWeight: 800, color: '#d8b4fe' }}>UPCOMING SCHEDULED FED EVENTS</div>
              {fed.scheduled_fed_events.map((fe, i) => (
                <div key={i} style={{ padding: '7px 9px', borderRadius: 7, background: 'rgba(168,85,247,0.12)', border: '1px solid rgba(168,85,247,0.35)', fontSize: '0.7rem' }}>
                  <span style={{ fontFamily: 'monospace', color: '#e9d5ff', fontWeight: 700 }}>{fe.date_label} {fe.time_et}</span> — <strong>{fe.title}</strong>
                </div>
              ))}
            </div>
          ) : (
            <div style={{ fontSize: '0.7rem', color: '#94a3b8', background: 'rgba(2,6,23,0.6)', padding: '7px 10px', borderRadius: 7 }}>
              No scheduled Fed speakers remaining today on calendar.
            </div>
          )}

          <div style={{ fontSize: '0.66rem', fontWeight: 800, color: '#94a3b8' }}>LATEST OFFICIAL FEDERAL RESERVE RELEASES</div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 6, maxHeight: 240, overflowY: 'auto' }}>
            {(fed.recent_fed_releases || []).map((rel, i) => (
              <a
                key={i}
                href={rel.link}
                target="_blank"
                rel="noopener noreferrer"
                style={{ textDecoration: 'none', padding: '7px 9px', borderRadius: 7, background: 'rgba(2,6,23,0.65)', border: '1px solid rgba(51,65,85,0.45)', color: '#e2e8f0', display: 'flex', flexDirection: 'column', gap: 3 }}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: '0.61rem' }}>
                  <span style={{ color: rel.category === 'Monetary Policy' ? '#f59e0b' : '#c084fc', fontWeight: 800 }}>{rel.category.toUpperCase()}</span>
                  <span style={{ color: '#64748b', fontFamily: 'monospace', display: 'inline-flex', alignItems: 'center', gap: 3 }}>
                    {rel.date} <ExternalLink size={10} />
                  </span>
                </div>
                <div style={{ fontSize: '0.72rem', fontWeight: 700, lineHeight: 1.35 }}>{rel.title}</div>
              </a>
            ))}
          </div>
        </div>
      </div>

      {/* 5. FUNDAMENTAL NEWS FEED */}
      <div data-testid="premarket-news" style={{ background: 'rgba(11, 18, 34, 0.94)', border: '1px solid rgba(51,65,85,0.65)', borderRadius: 12, padding: 14, display: 'flex', flexDirection: 'column', gap: 10 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
          <div style={{ fontSize: '0.88rem', fontWeight: 800, color: '#f8fafc', display: 'flex', alignItems: 'center', gap: 6 }}>
            <Newspaper size={15} color="#fbbf24" /> Fundamental News &amp; Market Catalysts ({filteredNews.length})
          </div>
          <div style={{ display: 'flex', gap: 5, flexWrap: 'wrap' }}>
            {[
              ['all', 'All'],
              ['macro_policy', 'Macro & Policy'],
              ['corporate_catalysts', 'Corporate'],
              ['rates_commodities', 'Rates & Comm'],
            ].map(([k, lbl]) => (
              <button
                key={k}
                type="button"
                onClick={() => setNewsFilter(k)}
                style={{ padding: '3px 9px', borderRadius: 999, fontSize: '0.66rem', fontWeight: 700, cursor: 'pointer', border: `1px solid ${newsFilter === k ? '#fbbf24' : 'rgba(71,85,105,0.45)'}`, background: newsFilter === k ? 'rgba(251,191,36,0.2)' : 'rgba(2,6,23,0.6)', color: newsFilter === k ? '#fde68a' : '#94a3b8' }}
              >
                {lbl}
              </button>
            ))}
          </div>
        </div>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(310px, 1fr))', gap: 8 }}>
          {filteredNews.slice(0, 12).map((n, i) => (
            <div key={i} style={{ padding: '9px 11px', borderRadius: 8, background: 'rgba(2,6,23,0.68)', border: `1px solid ${n.impact === 'HIGH' ? 'rgba(245,158,11,0.42)' : 'rgba(51,65,85,0.45)'}`, display: 'flex', flexDirection: 'column', gap: 4 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: '0.6rem', fontFamily: 'monospace' }}>
                <span style={{ color: n.impact === 'HIGH' ? '#fbbf24' : '#7dd3fc', fontWeight: 800 }}>
                  {n.impact === 'HIGH' ? '🔥 HIGH' : '● MED'} · {n.source}
                </span>
                <span style={{ color: '#64748b' }}>{n.published_et}</span>
              </div>
              {n.url ? (
                <a href={n.url} target="_blank" rel="noopener noreferrer" style={{ color: '#f1f5f9', fontSize: '0.73rem', fontWeight: 700, lineHeight: 1.35, textDecoration: 'none' }}>
                  {n.headline}
                </a>
              ) : (
                <div style={{ color: '#f1f5f9', fontSize: '0.73rem', fontWeight: 700, lineHeight: 1.35 }}>{n.headline}</div>
              )}
              {Array.isArray(n.symbols) && n.symbols.length > 0 && (
                <div style={{ display: 'flex', gap: 4, flexWrap: 'wrap', marginTop: 2 }}>
                  {n.symbols.map((s) => (
                    <span key={s} onClick={() => onTickerClick && onTickerClick(s)} style={{ cursor: 'pointer', fontSize: '0.58rem', fontWeight: 800, fontFamily: 'monospace', padding: '1px 5px', borderRadius: 4, background: 'rgba(56,189,248,0.14)', color: '#7dd3fc' }}>
                      ${s}
                    </span>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      </div>

      {/* 6. COMPLETE TRADE PLANS */}
      <div data-testid="premarket-trade-plans" style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
        <div style={{ background: 'rgba(11, 18, 34, 0.94)', border: '1px solid rgba(51,65,85,0.65)', borderRadius: 12, padding: 14 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8, marginBottom: 10 }}>
            <div style={{ fontSize: '0.88rem', fontWeight: 800, color: '#f8fafc', display: 'flex', alignItems: 'center', gap: 6 }}>
              <TrendingUp size={15} color="#34d399" /> Complete Index Bull / Bear Trade Plans (SPY · QQQ · SPX)
            </div>
            {iPlans[0]?.sizing_protocol && (
              <span style={{ fontSize: '0.66rem', fontWeight: 700, color: '#fde68a', background: 'rgba(245,158,11,0.14)', padding: '3px 9px', borderRadius: 6, border: '1px solid rgba(245,158,11,0.38)' }}>
                {iPlans[0].sizing_protocol}
              </span>
            )}
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))', gap: 12 }}>
            {iPlans.map((pl) => (
              <div key={pl.symbol} style={{ background: 'rgba(2,6,23,0.72)', border: '1px solid rgba(51,65,85,0.55)', borderRadius: 10, padding: 12, fontFamily: 'monospace' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 6 }}>
                  <strong style={{ fontSize: '0.96rem', color: '#f8fafc' }}>{pl.symbol}</strong>
                  <span style={{ fontSize: '0.68rem', color: '#94a3b8' }}>Pin: {pl.pin_zone}</span>
                </div>
                <div style={{ padding: '7px 9px', borderRadius: 7, background: 'rgba(16,185,129,0.10)', border: '1px solid rgba(16,185,129,0.35)', marginBottom: 6, fontSize: '0.68rem' }}>
                  <div style={{ color: '#34d399', fontWeight: 800 }}>🟢 BULL PLAN &gt; ${pl.bull.trigger.toFixed(2)} (1:{pl.bull.rr})</div>
                  <div style={{ color: '#cbd5e1', marginTop: 2 }}>T1 ${pl.bull.target_1.toFixed(2)} → T2 ${pl.bull.target_2.toFixed(2)} · SL ${pl.bull.stop_loss.toFixed(2)}</div>
                </div>
                <div style={{ padding: '7px 9px', borderRadius: 7, background: 'rgba(244,63,94,0.10)', border: '1px solid rgba(244,63,94,0.35)', fontSize: '0.68rem' }}>
                  <div style={{ color: '#fb7185', fontWeight: 800 }}>🔴 BEAR PLAN &lt; ${pl.bear.trigger.toFixed(2)} (1:{pl.bear.rr})</div>
                  <div style={{ color: '#cbd5e1', marginTop: 2 }}>T1 ${pl.bear.target_1.toFixed(2)} → T2 ${pl.bear.target_2.toFixed(2)} · SL ${pl.bear.stop_loss.toFixed(2)}</div>
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Top Premarket Gappers / Active Leader Setups */}
        {gappers.length > 0 && (
          <div style={{ background: 'rgba(11, 18, 34, 0.94)', border: '1px solid rgba(51,65,85,0.65)', borderRadius: 12, padding: 14 }}>
            <div style={{ fontSize: '0.88rem', fontWeight: 800, color: '#f8fafc', marginBottom: 10 }}>
              🔥 Top Premarket Gappers &amp; Active Leader Trade Plans ({gappers.length})
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(300px, 1fr))', gap: 10 }}>
              {gappers.map((g) => (
                <div
                  key={g.ticker}
                  onClick={() => onTickerClick && onTickerClick(g.ticker)}
                  style={{ cursor: 'pointer', background: 'rgba(2,6,23,0.72)', border: '1px solid rgba(51,65,85,0.55)', borderRadius: 10, padding: 11, display: 'flex', flexDirection: 'column', gap: 6 }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                      <strong style={{ fontSize: '0.98rem', fontFamily: 'monospace', color: '#f8fafc' }}>${g.ticker}</strong>
                      <span style={{ fontSize: '0.57rem', fontWeight: 800, padding: '1px 5px', borderRadius: 4, background: 'rgba(245,158,11,0.16)', color: '#fde68a' }}>{g.source_tag}</span>
                    </div>
                    <span style={{ fontFamily: 'monospace', fontSize: '0.74rem', fontWeight: 800, color: g.change_pct >= 0 ? '#34d399' : '#fb7185' }}>
                      ${g.price.toFixed(2)} ({g.change_pct >= 0 ? '+' : ''}{g.change_pct.toFixed(2)}%)
                    </span>
                  </div>
                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 4, fontFamily: 'monospace', fontSize: '0.62rem', background: 'rgba(15,23,42,0.75)', padding: '6px', borderRadius: 6, textAlign: 'center' }}>
                    <div><div style={{ color: '#64748b' }}>ENTRY</div><div style={{ color: '#7dd3fc', fontWeight: 800 }}>${g.entry_trigger.toFixed(2)}</div></div>
                    <div><div style={{ color: '#64748b' }}>STOP</div><div style={{ color: '#fb7185', fontWeight: 800 }}>${g.stop_loss.toFixed(2)}</div></div>
                    <div><div style={{ color: '#64748b' }}>T1 / T2</div><div style={{ color: '#34d399', fontWeight: 800 }}>${g.target_1.toFixed(0)}/${g.target_2.toFixed(0)}</div></div>
                    <div><div style={{ color: '#64748b' }}>R:R</div><div style={{ color: '#c084fc', fontWeight: 800 }}>1:{g.reward_risk}</div></div>
                  </div>
                  <div style={{ fontSize: '0.64rem', color: '#94a3b8' }}>{g.catalyst}</div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: '0.61rem', fontFamily: 'monospace' }}>
                    <span style={{ color: '#7dd3fc' }}>Conf: <strong>{g.confidence}%</strong> · {g.key_levels}</span>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        navigator.clipboard.writeText(`$${g.ticker} ${g.direction} | Entry $${g.entry_trigger} | SL $${g.stop_loss} | T1 $${g.target_1} | T2 $${g.target_2} (1:${g.reward_risk}) | ${g.catalyst}`);
                        setCopiedTk(g.ticker);
                        setTimeout(() => setCopiedTk(null), 1500);
                      }}
                      style={{ display: 'inline-flex', alignItems: 'center', gap: 3, padding: '2px 6px', borderRadius: 4, border: '1px solid rgba(100,116,139,0.5)', background: 'rgba(30,41,59,0.7)', color: '#cbd5e1', cursor: 'pointer', fontSize: '0.6rem' }}
                    >
                      {copiedTk === g.ticker ? <Check size={10} /> : <Copy size={10} />}
                      {copiedTk === g.ticker ? 'Copied' : 'Copy'}
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
