import React, { useState, useMemo } from 'react';
import {
  Compass,
  Activity,
  Copy,
  Check,
  RefreshCw,
  LayoutGrid,
  Table as TableIcon,
  Award,
  TrendingUp,
  TrendingDown,
  ShieldAlert,
  Calendar,
  Sliders,
  BarChart3,
  Layers,
  Target,
  Zap,
  ArrowRight,
  AlertTriangle,
} from 'lucide-react';
import './WeeklyPlaybookDashboard.css';

const PlaybookSparkline = ({ spark, width = 128, height = 38 }) => {
  if (!spark || !Array.isArray(spark.close) || spark.close.length < 5) {
    return (
      <div style={{ width, height, display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#475569', fontSize: '0.66rem' }}>
        No Curve
      </div>
    );
  }
  const closes = spark.close;
  const ema10 = spark.ema10 || [];
  const ema21 = spark.ema21 || [];
  const rs = spark.rs_norm || [];
  const allVals = [...closes, ...ema10, ...ema21].filter(v => typeof v === 'number' && !isNaN(v));
  const minP = Math.min(...allVals);
  const maxP = Math.max(...allVals);
  const rng = Math.max(0.001, maxP - minP);
  const padX = 3;
  const padY = 4;
  const w = width - padX * 2;
  const h = height - padY * 2;

  const toPts = (arr, lo = minP, r = rng) =>
    arr
      .map((v, i) => {
        if (typeof v !== 'number' || isNaN(v)) return null;
        const x = padX + (i / Math.max(1, arr.length - 1)) * w;
        const y = padY + h - ((v - lo) / r) * h;
        return `${x.toFixed(1)},${y.toFixed(1)}`;
      })
      .filter(Boolean)
      .join(' ');

  const closePts = toPts(closes);
  const ema10Pts = ema10.length === closes.length ? toPts(ema10) : '';
  const ema21Pts = ema21.length === closes.length ? toPts(ema21) : '';
  const rsPts = rs.length === closes.length ? toPts(rs, 0, 100) : '';
  const isUp = closes[closes.length - 1] >= closes[0];
  const strokeCol = isUp ? '#10b981' : '#f43f5e';
  const lastX = padX + w;
  const lastY = padY + h - ((closes[closes.length - 1] - minP) / rng) * h;

  return (
    <svg width={width} height={height} style={{ display: 'block', overflow: 'visible', maxWidth: '100%' }}>
      {rsPts && <polyline fill="none" stroke="#f59e0b" strokeWidth="1.1" strokeDasharray="2,2" opacity="0.72" points={rsPts} />}
      {ema21Pts && <polyline fill="none" stroke="#a855f7" strokeWidth="1.0" opacity="0.55" points={ema21Pts} />}
      {ema10Pts && <polyline fill="none" stroke="#38bdf8" strokeWidth="1.0" opacity="0.65" points={ema10Pts} />}
      <polyline fill="none" stroke={strokeCol} strokeWidth="1.8" points={closePts} />
      <circle cx={lastX} cy={lastY} r="2.4" fill={strokeCol} />
    </svg>
  );
};

const gradeColor = (grade) => {
  if (grade === 'A+') return '#10b981';
  if (grade === 'A') return '#38bdf8';
  if (grade === 'B') return '#f59e0b';
  return '#94a3b8';
};

export const WeeklyPlaybookDashboard = ({ playbook, onTickerClick, onRefresh }) => {
  const [activeTab, setActiveTab] = useState('gameplan'); // 'gameplan' | 'tradedesk' | 'sectors' | 'catalysts' | 'proof'
  const [selectedIdxSym, setSelectedIdxSym] = useState('SPY');
  const [deskMode, setDeskMode] = useState('longs'); // 'longs' | 'avoid' | 'extended'
  const [viewMode, setViewMode] = useState('cards'); // 'cards' | 'table'
  const [filterArch, setFilterArch] = useState('ALL');
  const [searchQ, setSearchQ] = useState('');
  const [sortBy, setSortBy] = useState('conviction');
  const [accountSize, setAccountSize] = useState(100000);
  const [baseRiskPct, setBaseRiskPct] = useState(0.75);
  const [applyRegimeScale, setApplyRegimeScale] = useState(true);
  const [selectedSectorEtf, setSelectedSectorEtf] = useState(null);
  const [earnWindow, setEarnWindow] = useState('imminent'); // 'imminent' | 'all'
  const [copiedAll, setCopiedAll] = useState(false);
  const [copiedTicket, setCopiedTicket] = useState(null);
  const [refreshing, setRefreshing] = useState(false);
  const [refreshMsg, setRefreshMsg] = useState('');

  if (!playbook) return null;

  const regime = playbook.regime_briefing || {
    score_value: 50,
    score_label: 'Neutral',
    regime_status: 'CAUTIOUS',
    regime_color: '#f59e0b',
    size_multiplier: 0.75,
    exposure_percent: 55,
    recommended_exposure: '50% - 65% Invested',
    mco_value: 0,
    mco_status: 'Neutral',
    breadth_above_50: 50,
    breadth_above_200: 50,
    actionable_takeaway: 'Trade selectively with strict risk limits.',
    sizing_rules: {},
  };

  const kpis = playbook.summary_kpis || {};
  const battleMap = playbook.index_battle_map || [];
  const activeIdx = battleMap.find(x => x.ticker === selectedIdxSym) || battleMap[0] || null;
  const focusList = playbook.focus_list || playbook.top_3_picks || [];
  const spotlight = playbook.trade_of_the_week || focusList[0] || null;
  const avoidTraps = playbook.avoid_traps || [];
  const stocksThatRan = playbook.stocks_that_ran || [];
  const sectorAll = playbook.sector_rotation?.all_sectors || [];
  const activeSector = sectorAll.find(s => s.ticker === selectedSectorEtf) || sectorAll[0] || null;
  const earningsCal = playbook.earnings_calendar || { imminent_14d: [], upcoming_radar: [] };
  const protocol = playbook.weekly_protocol || [];
  const proof = playbook.backtest_validation || null;

  const regimeMult = applyRegimeScale ? (regime.size_multiplier ?? 0.5) : 1.0;
  const effectiveRiskDollars = Math.max(25, accountSize * (baseRiskPct / 100.0) * regimeMult);

  const calcPosition = (pick) => {
    const ent = Number(pick.entry_num || pick.close || 0);
    const stp = Number(pick.stop_num || ent * 0.94);
    const t1 = Number(pick.t1_num || ent * 1.05);
    const t2 = Number(pick.target_num || ent * 1.1);
    const riskPerSh = Math.max(0.05, ent - stp);
    const rawShares = Math.floor(effectiveRiskDollars / riskPerSh);
    // Cap single position at 18% * regimeMult of account
    const maxPosDollars = accountSize * (0.18 * Math.max(0.4, regimeMult));
    const cappedShares = ent > 0 ? Math.min(rawShares, Math.floor(maxPosDollars / ent)) : 0;
    const shares = Math.max(1, cappedShares);
    const posDollars = shares * ent;
    const pctEquity = accountSize > 0 ? (posDollars / accountSize) * 100.0 : 0;
    const dollarT1 = shares * Math.max(0, t1 - ent) * 0.5;
    const dollarT2 = shares * Math.max(0, t2 - ent) * 0.5;
    return {
      shares,
      posDollars: Math.round(posDollars),
      pctEquity: pctEquity.toFixed(1),
      actualRisk: Math.round(shares * riskPerSh),
      estMaxProfit: Math.round(dollarT1 + dollarT2),
    };
  };

  const filteredFocus = useMemo(() => {
    let list = [...focusList];
    if (filterArch !== 'ALL') {
      list = list.filter(it => {
        if (filterArch === 'GRADE_A') return it.grade === 'A+' || it.grade === 'A';
        if (filterArch === 'WASHOUT') return (it.all_archetypes || [it.archetype]).includes('weekly_washout_bounce');
        if (filterArch === 'RESET2W') return (it.all_archetypes || [it.archetype]).includes('weekly_2wk_reset');
        if (filterArch === 'LOWERBB') return (it.all_archetypes || [it.archetype]).includes('weekly_lower_band');
        if (filterArch === 'HAMMER') return (it.all_archetypes || [it.archetype]).includes('weekly_hammer_support');
        return true;
      });
    }
    if (searchQ.trim()) {
      const q = searchQ.trim().toLowerCase();
      list = list.filter(it =>
        (it.ticker || '').toLowerCase().includes(q) ||
        (it.name || '').toLowerCase().includes(q) ||
        (it.sector || '').toLowerCase().includes(q)
      );
    }
    list.sort((a, b) => {
      if (sortBy === 'rs') return (b.rs_rating || 0) - (a.rs_rating || 0);
      if (sortBy === 'ret1w') return (a.return_5d || 0) - (b.return_5d || 0); // deepest oversold weekly dip first
      if (sortBy === 'rr') return (b.rr_num || 0) - (a.rr_num || 0);
      return (b.conviction_score || 0) - (a.conviction_score || 0);
    });
    return list;
  }, [focusList, filterArch, searchQ, sortBy]);

  const handleCopyList = () => {
    const tks = focusList.map(x => x.ticker).join(', ');
    navigator.clipboard.writeText(tks).then(() => {
      setCopiedAll(true);
      setTimeout(() => setCopiedAll(false), 2200);
    });
  };

  const handleCopyTicket = (e, pick) => {
    e.stopPropagation();
    const pos = calcPosition(pick);
    const txt = `${pick.ticker} [${pick.grade} ${pick.conviction_score}] BUY ${pos.shares}sh ($${pos.posDollars.toLocaleString()}, ${pos.pctEquity}% acct, Risk $${pos.actualRisk}) | Entry ${pick.entry_price} | Stop ${pick.stop_loss} | T1 (50%) ${pick.t1_price} | T2 ${pick.profit_target}`;
    navigator.clipboard.writeText(txt).then(() => {
      setCopiedTicket(pick.ticker);
      setTimeout(() => setCopiedTicket(null), 2000);
    });
  };

  const handleRefresh = async () => {
    try {
      setRefreshing(true);
      setRefreshMsg('Scanning Weekly-Candle OHLCV, Index Battle Map, and 11-GICS Money Flow...');
      await fetch('/api/run_weekly_playbook', { method: 'POST' });
      setTimeout(async () => {
        try {
          const r = await fetch('/api/weekly_playbook?t=' + Date.now());
          const d = await r.json();
          if (d && d.engine_version && onRefresh) onRefresh(d);
          setRefreshMsg('Weekly Playbook 5.0 refreshed.');
          setTimeout(() => setRefreshMsg(''), 2500);
        } catch {
          // ignore
        } finally {
          setRefreshing(false);
        }
      }, 4200);
    } catch {
      setRefreshing(false);
      setRefreshMsg('Failed to trigger refresh.');
    }
  };

  // Ruler positioning helper
  const pctOnRuler = (val, lo, hi) => {
    if (!hi || hi <= lo) return 50;
    return Math.max(2, Math.min(98, ((val - lo) / (hi - lo)) * 100));
  };

  const maxAbsFlow = Math.max(15, ...sectorAll.map(s => Math.abs(s.score || 0)));
  const earnRows = earnWindow === 'imminent' ? (earningsCal.imminent_14d || []) : (earningsCal.upcoming_radar || []);

  return (
    <div className="wp5-deck">

      {/* EXECUTIVE COMMAND DECK HEADER + 5 TABS */}
      <div className="wp5-topbar">
        <div className="wp5-header-row">
          <div className="wp5-title-group">
            <div className="wp5-title-line">
              <Compass size={24} color="#38bdf8" />
              <h1>Weekly Playbook 5.0</h1>
              <span className="wp5-pill-quant">Weekly-Candle 5D Quant Desk</span>
              {proof && (
                <button type="button" onClick={() => setActiveTab('proof')} className="wp5-pill-proof">
                  <Award size={11} style={{ verticalAlign: '-2px', marginRight: '4px' }} />
                  {proof.gates_passed_count}/{proof.gates_total_count} OOS Gates PASS
                </button>
              )}
            </div>
            <div className="wp5-meta-line">
              <span>Week of <strong style={{ color: '#e2e8f0' }}>{playbook.date}</strong>{playbook.market_date ? ` (Close ${playbook.market_date})` : ''}</span>
              <span>•</span>
              <span style={{ color: regime.regime_color, fontWeight: 700 }}>
                {regime.regime_status} ({regime.exposure_percent}% Invested • {regime.size_multiplier}x Sizing)
              </span>
              <span>•</span>
              <span><strong style={{ color: '#38bdf8' }}>{kpis.a_or_above_count ?? 0}</strong> Grade A+/A / <strong>{focusList.length}</strong> Weekly Setups</span>
            </div>
          </div>

          <div className="wp5-actions">
            <button type="button" onClick={handleRefresh} disabled={refreshing} className="wp5-btn">
              <RefreshCw size={13} className={refreshing ? 'animate-spin' : ''} />
              {refreshing ? 'Running...' : 'Re-Scan'}
            </button>
            <button type="button" onClick={handleCopyList} className={`wp5-btn wp5-btn-primary ${copiedAll ? 'copied' : ''}`}>
              {copiedAll ? <Check size={14} /> : <Copy size={14} />}
              {copiedAll ? `Copied ${focusList.length}` : 'Copy Watchlist'}
            </button>
          </div>
        </div>

        {refreshMsg && (
          <div style={{ padding: '7px 11px', background: 'rgba(56,189,248,0.1)', border: '1px solid rgba(56,189,248,0.3)', borderRadius: '7px', fontSize: '0.78rem', color: '#38bdf8' }}>
            {refreshMsg}
          </div>
        )}

        {/* 5 Clean Command Deck Sub-Tabs */}
        <div className="wp5-tabs">
          {[
            { id: 'gameplan', label: 'Game Plan & Battle Map', icon: Compass, badge: 'SPY/QQQ/IWM' },
            { id: 'tradedesk', label: 'Trade Desk & Sizer', icon: Sliders, badge: `${focusList.length} / ${avoidTraps.length}` },
            { id: 'sectors', label: '11-Sector Flow Heatmap', icon: BarChart3, badge: '11 GICS' },
            { id: 'catalysts', label: 'Catalysts & Mon–Fri', icon: Calendar, badge: `${earningsCal.imminent_count ?? 0}` },
            { id: 'proof', label: 'Walk-Forward OOS Proof', icon: Award, badge: `${proof?.gates_passed_count ?? 8}/8` },
          ].map(t => {
            const Icon = t.icon;
            return (
              <button
                key={t.id}
                type="button"
                className={`wp5-tab-btn ${activeTab === t.id ? 'active' : ''}`}
                onClick={() => setActiveTab(t.id)}
              >
                <Icon size={14} />
                <span>{t.label}</span>
                <span className="wp5-tab-badge">{t.badge}</span>
              </button>
            );
          })}
        </div>
      </div>

      {/* ===================================================================== */}
      {/* TAB 1: GAME PLAN & INDEX BATTLE MAP                                   */}
      {/* ===================================================================== */}
      {activeTab === 'gameplan' && (
        <>
          <div className="wp5-card">
            <div className="wp5-section-head">
              <h2><Target size={18} color="#38bdf8" /> Index Battle Map — Weekly Expected Move (±1σ) &amp; Floor Pivots</h2>
              <span style={{ fontSize: '0.74rem', color: '#94a3b8' }}>
                Click an index to inspect pivot ruler &amp; Bull / Base / Bear weekly levels
              </span>
            </div>

            <div className="wp5-index-strip">
              {battleMap.map(idx => (
                <button
                  key={idx.ticker}
                  type="button"
                  onClick={() => setSelectedIdxSym(idx.ticker)}
                  className={`wp5-index-pill ${activeIdx?.ticker === idx.ticker ? 'selected' : ''}`}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <strong style={{ color: '#fff', fontSize: '1rem' }}>{idx.ticker}</strong>
                    <span style={{ fontSize: '0.75rem', fontWeight: 800, color: idx.ret_1w >= 0 ? '#10b981' : '#f43f5e' }}>
                      {idx.ret_1w >= 0 ? '+' : ''}{idx.ret_1w}% (1W)
                    </span>
                  </div>
                  <div style={{ fontSize: '1.15rem', fontWeight: 900, color: '#e2e8f0', margin: '3px 0' }}>${idx.close}</div>
                  <div style={{ fontSize: '0.7rem', color: '#38bdf8', fontWeight: 700 }}>
                    ±1σ EM: ±${idx.expected_move_1s} (±{idx.expected_move_pct}%)
                  </div>
                  <div style={{ fontSize: '0.67rem', color: idx.trend_color, fontWeight: 700, marginTop: '3px' }}>
                    {idx.trend_label}
                  </div>
                </button>
              ))}
            </div>

            {activeIdx && (
              <>
                {/* Visual Weekly Range Ruler */}
                <div className="wp5-ruler-box">
                  <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: '8px', fontSize: '0.77rem' }}>
                    <span>
                      <strong style={{ color: '#fff' }}>{activeIdx.ticker}</strong> ({activeIdx.name}) • 20D Realized Vol <strong style={{ color: '#fbbf24' }}>{activeIdx.hv20_pct}%</strong>
                    </span>
                    <span style={{ color: '#94a3b8' }}>
                      10W SMA <strong style={{ color: '#38bdf8' }}>${activeIdx.sma10w}</strong> • 40W SMA <strong style={{ color: '#a855f7' }}>${activeIdx.sma40w}</strong>
                    </span>
                  </div>

                  {(() => {
                    const lo = Math.min(activeIdx.lower_1s, activeIdx.s2);
                    const hi = Math.max(activeIdx.upper_1s, activeIdx.r2);
                    const leftEm = pctOnRuler(activeIdx.lower_1s, lo, hi);
                    const rightEm = pctOnRuler(activeIdx.upper_1s, lo, hi);
                    const cPos = pctOnRuler(activeIdx.close, lo, hi);
                    const pPos = pctOnRuler(activeIdx.pivot, lo, hi);
                    return (
                      <div className="wp5-ruler-track">
                        <div className="wp5-ruler-zone-em" style={{ left: `${leftEm}%`, width: `${Math.max(4, rightEm - leftEm)}%` }} />
                        <div className="wp5-ruler-marker" style={{ left: `${pPos}%`, background: '#fbbf24' }} title={`Pivot $${activeIdx.pivot}`} />
                        <div className="wp5-ruler-marker" style={{ left: `${cPos}%`, background: '#10b981', width: '6px' }} title={`Last Close $${activeIdx.close}`} />
                      </div>
                    );
                  })()}

                  <div className="wp5-levels-grid">
                    {[
                      ['S2 Support', activeIdx.s2, '#f43f5e'],
                      ['Lower -1σ', activeIdx.lower_1s, '#fb7185'],
                      ['S1 Support', activeIdx.s1, '#f59e0b'],
                      ['Weekly Pivot', activeIdx.pivot, '#fbbf24'],
                      ['Close', activeIdx.close, '#10b981'],
                      ['R1 Resist', activeIdx.r1, '#38bdf8'],
                      ['Upper +1σ', activeIdx.upper_1s, '#60a5fa'],
                      ['R2 Target', activeIdx.r2, '#34d399'],
                    ].map(([lbl, val, col]) => (
                      <div key={lbl} className="wp5-level-chip">
                        <div style={{ fontSize: '0.62rem', color: '#94a3b8', textTransform: 'uppercase' }}>{lbl}</div>
                        <div style={{ fontSize: '0.86rem', fontWeight: 800, color: col }}>${val}</div>
                      </div>
                    ))}
                  </div>
                </div>

                {/* Bull / Base / Bear Weekly Scenarios */}
                <div className="wp5-scenarios-grid">
                  <div className="wp5-scenario-card" style={{ borderLeft: '3px solid #10b981' }}>
                    <div style={{ color: '#10b981', fontWeight: 800, marginBottom: '4px' }}>BULL CASE (Breakout / Squeeze)</div>
                    {activeIdx.scenarios?.bull}
                  </div>
                  <div className="wp5-scenario-card" style={{ borderLeft: '3px solid #38bdf8' }}>
                    <div style={{ color: '#38bdf8', fontWeight: 800, marginBottom: '4px' }}>BASE CASE (Range Mean-Reversion)</div>
                    {activeIdx.scenarios?.base}
                  </div>
                  <div className="wp5-scenario-card" style={{ borderLeft: '3px solid #ef4444' }}>
                    <div style={{ color: '#ef4444', fontWeight: 800, marginBottom: '4px' }}>BEAR CASE (Downside Flush)</div>
                    {activeIdx.scenarios?.bear}
                  </div>
                </div>
              </>
            )}
          </div>

          {/* Macro Regime Allocation + #1 Weekly Spotlight Preview */}
          <div className="wp5-bento-2">
            <div className="wp5-card" style={{ borderLeft: `5px solid ${regime.regime_color}` }}>
              <div className="wp5-section-head">
                <h2><Activity size={17} color={regime.regime_color} /> Regime &amp; Exposure Allocator</h2>
                <span style={{ fontSize: '1.15rem', fontWeight: 900, color: regime.regime_color }}>{regime.score_value} / 100</span>
              </div>
              <div style={{ fontSize: '0.88rem', fontWeight: 800, color: '#fff', marginBottom: '8px' }}>
                {regime.recommended_exposure}
              </div>
              <div style={{ width: '100%', height: '8px', background: 'rgba(255,255,255,0.1)', borderRadius: '6px', overflow: 'hidden', display: 'flex', marginBottom: '10px' }}>
                <div style={{ width: `${regime.exposure_percent}%`, background: regime.regime_color }} />
                <div style={{ width: `${100 - regime.exposure_percent}%`, background: '#38bdf8', opacity: 0.7 }} />
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: '8px', marginBottom: '10px', fontSize: '0.75rem' }}>
                <div style={{ background: 'rgba(2,6,23,0.55)', padding: '7px', borderRadius: '6px' }}>
                  <div style={{ color: '#94a3b8', fontSize: '0.64rem' }}>McClellan</div>
                  <strong style={{ color: regime.mco_value >= 0 ? '#10b981' : '#f43f5e' }}>{regime.mco_value}</strong>
                </div>
                <div style={{ background: 'rgba(2,6,23,0.55)', padding: '7px', borderRadius: '6px' }}>
                  <div style={{ color: '#94a3b8', fontSize: '0.64rem' }}>&gt;50 / 200 SMA</div>
                  <strong>{regime.breadth_above_50}% / {regime.breadth_above_200}%</strong>
                </div>
                <div style={{ background: 'rgba(2,6,23,0.55)', padding: '7px', borderRadius: '6px' }}>
                  <div style={{ color: '#94a3b8', fontSize: '0.64rem' }}>Max Risk / Trade</div>
                  <strong style={{ color: '#fbbf24' }}>{regime.sizing_rules?.max_open_risk_bps || '35 bps'}</strong>
                </div>
              </div>
              <p style={{ margin: 0, fontSize: '0.78rem', color: '#cbd5e1', lineHeight: 1.45 }}>
                {regime.actionable_takeaway} {playbook.market_summary?.text}
              </p>
            </div>

            {spotlight && (
              <div className="wp5-card" style={{ borderLeft: `5px solid ${gradeColor(spotlight.grade)}` }}>
                <div className="wp5-section-head">
                  <h2><Zap size={17} color="#10b981" /> #1 Weekly-Candle Spotlight: {spotlight.ticker}</h2>
                  <span style={{ background: `${gradeColor(spotlight.grade)}20`, color: gradeColor(spotlight.grade), border: `1px solid ${gradeColor(spotlight.grade)}55`, padding: '2px 9px', borderRadius: '999px', fontSize: '0.74rem', fontWeight: 900 }}>
                    {spotlight.grade} • {spotlight.conviction_score}
                  </span>
                </div>
                <div style={{ fontSize: '0.82rem', color: '#94a3b8', marginBottom: '6px' }}>
                  {spotlight.name} • {spotlight.sector} • <strong style={{ color: '#fff' }}>${spotlight.close}</strong> ({spotlight.return_5d >= 0 ? '+' : ''}{spotlight.return_5d}% 1W)
                </div>
                <p style={{ margin: '0 0 10px 0', fontSize: '0.78rem', color: '#cbd5e1', lineHeight: 1.45 }}>
                  {spotlight.reasoning}
                </p>
                <div className="wp5-bracket-grid" style={{ marginBottom: '10px' }}>
                  <div><span style={{ fontSize: '0.64rem', color: '#94a3b8' }}>ENTRY ZONE</span><div style={{ fontWeight: 800, color: '#38bdf8' }}>{spotlight.entry_price}</div></div>
                  <div><span style={{ fontSize: '0.64rem', color: '#94a3b8' }}>STOP (-1.05x WATR8)</span><div style={{ fontWeight: 800, color: '#f43f5e' }}>{spotlight.stop_loss} ({spotlight.risk_pct})</div></div>
                  <div><span style={{ fontSize: '0.64rem', color: '#94a3b8' }}>T1 (50% FRI HARVEST)</span><div style={{ fontWeight: 800, color: '#34d399' }}>{spotlight.t1_price} (+{spotlight.t1_pct}%)</div></div>
                  <div><span style={{ fontSize: '0.64rem', color: '#94a3b8' }}>T2 (+1.40x WATR8)</span><div style={{ fontWeight: 800, color: '#10b981' }}>{spotlight.profit_target} (+{spotlight.t2_pct}%)</div></div>
                </div>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                  <button type="button" onClick={() => onTickerClick && onTickerClick(spotlight.ticker)} className="wp5-btn">
                    Open Deep Chart
                  </button>
                  <button type="button" onClick={() => setActiveTab('tradedesk')} className="wp5-btn wp5-btn-primary">
                    Open Trade Desk &amp; Sizer <ArrowRight size={13} />
                  </button>
                </div>
              </div>
            )}
          </div>
        </>
      )}

      {/* ===================================================================== */}
      {/* TAB 2: TRADE DESK & INTERACTIVE PORTFOLIO SIZER                       */}
      {/* ===================================================================== */}
      {activeTab === 'tradedesk' && (
        <>
          {/* Live Interactive Risk & Share-Size Calculator */}
          <div className="wp5-sizer-bar">
            <div className="wp5-input-group">
              <label htmlFor="wp5-acct">Account Size ($)</label>
              <input
                id="wp5-acct"
                type="number"
                min={5000}
                step={5000}
                value={accountSize}
                onChange={(e) => setAccountSize(Math.max(1000, Number(e.target.value) || 0))}
                className="wp5-input"
              />
            </div>
            <div className="wp5-input-group">
              <label htmlFor="wp5-risk">Base Risk / Trade (%)</label>
              <input
                id="wp5-risk"
                type="number"
                min={0.1}
                max={5.0}
                step={0.1}
                value={baseRiskPct}
                onChange={(e) => setBaseRiskPct(Math.max(0.1, Math.min(5.0, Number(e.target.value) || 0.5)))}
                className="wp5-input"
              />
            </div>
            <div className="wp5-input-group">
              <label>Regime Sizing Override</label>
              <button
                type="button"
                onClick={() => setApplyRegimeScale(v => !v)}
                className="wp5-btn"
                style={{
                  justifyContent: 'center',
                  borderColor: applyRegimeScale ? 'rgba(16,185,129,0.5)' : 'rgba(148,163,184,0.3)',
                  color: applyRegimeScale ? '#34d399' : '#94a3b8',
                }}
              >
                {applyRegimeScale ? `Active: ${regime.size_multiplier}x (${regime.regime_status})` : 'Off: Full 1.0x Risk'}
              </button>
            </div>
            <div className="wp5-input-group">
              <label>Effective Risk / Trade</label>
              <div style={{ fontSize: '1.12rem', fontWeight: 900, color: '#34d399', padding: '5px 0' }}>
                ${Math.round(effectiveRiskDollars).toLocaleString()} <span style={{ fontSize: '0.72rem', color: '#94a3b8' }}>({(baseRiskPct * regimeMult).toFixed(2)}% acct)</span>
              </div>
            </div>
          </div>

          {/* Desk Sub-View & Controls */}
          <div className="wp5-card">
            <div className="wp5-section-head">
              <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
                {[
                  { id: 'longs', label: `5D Weekly Longs (${focusList.length})` },
                  { id: 'avoid', label: `Avoid / Distribution Traps (${avoidTraps.length})` },
                  { id: 'extended', label: `Extended / Wait for Dip (${stocksThatRan.length})` },
                ].map(m => (
                  <button
                    key={m.id}
                    type="button"
                    onClick={() => setDeskMode(m.id)}
                    className={`wp5-tab-btn ${deskMode === m.id ? 'active' : ''}`}
                  >
                    {m.label}
                  </button>
                ))}
              </div>

              {deskMode === 'longs' && (
                <div style={{ display: 'flex', gap: '8px', alignItems: 'center', flexWrap: 'wrap' }}>
                  <input
                    type="text"
                    placeholder="Filter ticker/sector..."
                    value={searchQ}
                    onChange={(e) => setSearchQ(e.target.value)}
                    className="wp5-input"
                    style={{ width: '150px' }}
                  />
                  <select value={sortBy} onChange={(e) => setSortBy(e.target.value)} className="wp5-input" style={{ width: '135px' }}>
                    <option value="conviction">Sort: Score</option>
                    <option value="rs">Sort: RS Rank</option>
                    <option value="ret1w">Sort: Deepest 1W Dip</option>
                    <option value="rr">Sort: Reward:Risk</option>
                  </select>
                  <div style={{ display: 'inline-flex', gap: '4px' }}>
                    <button type="button" onClick={() => setViewMode('cards')} className={`wp5-tab-btn ${viewMode === 'cards' ? 'active' : ''}`}>
                      <LayoutGrid size={13} /> Cards
                    </button>
                    <button type="button" onClick={() => setViewMode('table')} className={`wp5-tab-btn ${viewMode === 'table' ? 'active' : ''}`}>
                      <TableIcon size={13} /> Blotter
                    </button>
                  </div>
                </div>
              )}
            </div>

            {deskMode === 'longs' && (
              <>
                <div style={{ display: 'flex', gap: '5px', flexWrap: 'wrap', marginBottom: '0.9rem' }}>
                  {[
                    { id: 'ALL', label: 'All Weekly Setups' },
                    { id: 'GRADE_A', label: 'Grade A+/A' },
                    { id: 'WASHOUT', label: 'Washout Bounce' },
                    { id: 'RESET2W', label: '2-Week Reset' },
                    { id: 'LOWERBB', label: 'Weekly Lower Band' },
                    { id: 'HAMMER', label: 'Hammer Absorption' },
                  ].map(f => (
                    <button
                      key={f.id}
                      type="button"
                      onClick={() => setFilterArch(f.id)}
                      style={{
                        background: filterArch === f.id ? '#38bdf8' : 'rgba(2,6,23,0.6)',
                        color: filterArch === f.id ? '#0f172a' : '#94a3b8',
                        border: '1px solid rgba(148,163,184,0.2)',
                        padding: '4px 10px',
                        borderRadius: '6px',
                        fontSize: '0.72rem',
                        fontWeight: 700,
                        cursor: 'pointer',
                      }}
                    >
                      {f.label}
                    </button>
                  ))}
                </div>

                {viewMode === 'cards' ? (
                  <div className="wp5-cards-grid">
                    {filteredFocus.map((pick, i) => {
                      const pos = calcPosition(pick);
                      const gc = gradeColor(pick.grade);
                      const sb = pick.score_breakdown || {};
                      return (
                        <div key={pick.ticker} onClick={() => onTickerClick && onTickerClick(pick.ticker)} className="wp5-trade-card">
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '8px' }}>
                            <div>
                              <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flexWrap: 'wrap' }}>
                                <span style={{ color: '#64748b', fontWeight: 800, fontSize: '0.82rem' }}>#{i + 1}</span>
                                <strong style={{ color: '#fff', fontSize: '1.22rem' }}>{pick.ticker}</strong>
                                <span style={{ color: '#e2e8f0', fontWeight: 800 }}>${pick.close}</span>
                                <span style={{ fontSize: '0.72rem', fontWeight: 700, color: pick.return_5d >= 0 ? '#10b981' : '#f43f5e' }}>
                                  {pick.return_5d >= 0 ? '+' : ''}{pick.return_5d}% 1W
                                </span>
                              </div>
                              <div style={{ fontSize: '0.7rem', color: '#94a3b8', marginTop: '2px' }}>{pick.name} • {pick.sector}</div>
                            </div>

                            <span style={{ background: `${gc}20`, color: gc, border: `1px solid ${gc}55`, padding: '3px 9px', borderRadius: '999px', fontSize: '0.72rem', fontWeight: 900 }}>
                              {pick.grade} • {pick.conviction_score}
                            </span>
                          </div>

                          <div style={{ display: 'flex', gap: '5px', flexWrap: 'wrap' }}>
                            <span style={{ background: 'rgba(56,189,248,0.16)', color: '#38bdf8', border: '1px solid rgba(56,189,248,0.35)', padding: '2px 7px', borderRadius: '5px', fontSize: '0.68rem', fontWeight: 800 }}>
                              {pick.setup_type}
                            </span>
                            {(pick.confluence_engines || []).slice(0, 2).map(e => (
                              <span key={e} style={{ background: 'rgba(168,85,247,0.15)', color: '#d8b4fe', padding: '2px 6px', borderRadius: '4px', fontSize: '0.64rem', fontWeight: 700 }}>{e}</span>
                            ))}
                            {pick.earnings_warning && (
                              <span style={{ background: 'rgba(245,158,11,0.18)', color: '#fbbf24', padding: '2px 6px', borderRadius: '4px', fontSize: '0.64rem', fontWeight: 700 }}>
                                {pick.earnings_warning}
                              </span>
                            )}
                          </div>

                          {sb.oversold_depth !== undefined && (
                            <div className="wp5-pillar-row">
                              {[
                                ['Dip', sb.oversold_depth, 26],
                                ['Vel', sb.weekly_velocity, 20],
                                ['Trend', sb.trend_room, 22],
                                ['Macro', sb.macro_timing, 16],
                                ['RS', sb.archetype_rs, 16],
                              ].map(([lbl, val, mx]) => (
                                <div key={lbl} className="wp5-pillar-box">
                                  <div style={{ fontSize: '0.57rem', color: '#64748b' }}>{lbl}</div>
                                  <div style={{ fontSize: '0.67rem', fontWeight: 800 }}>{val}/{mx}</div>
                                </div>
                              ))}
                            </div>
                          )}

                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', background: 'rgba(2,6,23,0.48)', padding: '7px 9px', borderRadius: '8px' }}>
                            <PlaybookSparkline spark={pick.sparkline} width={125} height={36} />
                            <div style={{ textAlign: 'right', fontSize: '0.7rem', color: '#94a3b8' }}>
                              <div>RS Rank: <strong style={{ color: '#fbbf24' }}>{pick.rs_rating}/99</strong></div>
                              <div>8W ATR: <strong style={{ color: '#38bdf8' }}>{pick.watr_pct}%</strong> • RSI3W <strong style={{ color: '#e2e8f0' }}>{pick.rsi_3w}</strong></div>
                              <div>52W High: <strong>-{pick.dist_52w}%</strong></div>
                            </div>
                          </div>

                          {/* Bracket & Dynamic Share Sizer */}
                          <div className="wp5-bracket-grid">
                            <div><span style={{ fontSize: '0.6rem', color: '#94a3b8' }}>ENTRY ZONE</span><div style={{ fontWeight: 800, color: '#38bdf8' }}>{pick.entry_price}</div></div>
                            <div><span style={{ fontSize: '0.6rem', color: '#94a3b8' }}>STOP (-1.05x WATR8)</span><div style={{ fontWeight: 800, color: '#f43f5e' }}>{pick.stop_loss} ({pick.risk_pct})</div></div>
                            <div><span style={{ fontSize: '0.6rem', color: '#94a3b8' }}>T1 (50% HARVEST)</span><div style={{ fontWeight: 800, color: '#34d399' }}>{pick.t1_price} (+{pick.t1_pct}%)</div></div>
                            <div><span style={{ fontSize: '0.6rem', color: '#94a3b8' }}>T2 ({pick.reward_risk})</span><div style={{ fontWeight: 800, color: '#10b981' }}>{pick.profit_target} (+{pick.t2_pct}%)</div></div>
                          </div>

                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', background: 'rgba(16,185,129,0.09)', border: '1px solid rgba(16,185,129,0.28)', borderRadius: '7px', padding: '6px 9px', fontSize: '0.73rem' }}>
                            <span>
                              Size: <strong style={{ color: '#34d399' }}>{pos.shares} sh</strong> (${pos.posDollars.toLocaleString()} • {pos.pctEquity}%)
                            </span>
                            <button
                              type="button"
                              onClick={(e) => handleCopyTicket(e, pick)}
                              className="wp5-btn"
                              style={{ padding: '4px 9px', fontSize: '0.69rem', borderColor: 'rgba(56,189,248,0.4)', color: copiedTicket === pick.ticker ? '#34d399' : '#38bdf8' }}
                            >
                              {copiedTicket === pick.ticker ? <Check size={11} /> : <Copy size={11} />}
                              {copiedTicket === pick.ticker ? 'Copied' : 'Ticket'}
                            </button>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                ) : (
                  <div className="wp5-table-scroll">
                    <table className="wp5-table">
                      <thead>
                        <tr>
                          <th>Ticker &amp; Sector</th>
                          <th>30D Trend</th>
                          <th>Weekly Setup</th>
                          <th>Tier / RS</th>
                          <th>Entry / Stop / T1 / T2</th>
                          <th>Share Size</th>
                          <th style={{ textAlign: 'right' }}>Order</th>
                        </tr>
                      </thead>
                      <tbody>
                        {filteredFocus.map(pick => {
                          const pos = calcPosition(pick);
                          return (
                            <tr key={pick.ticker} onClick={() => onTickerClick && onTickerClick(pick.ticker)} style={{ cursor: 'pointer' }}>
                              <td>
                                <strong style={{ color: '#fff', fontSize: '0.9rem' }}>{pick.ticker}</strong> <span style={{ color: '#38bdf8' }}>${pick.close}</span>
                                <div style={{ fontSize: '0.68rem', color: '#94a3b8' }}>{pick.sector}</div>
                              </td>
                              <td><div style={{ paddingRight: '8px' }}><PlaybookSparkline spark={pick.sparkline} width={88} height={28} /></div></td>
                              <td>
                                <div style={{ color: '#38bdf8', fontWeight: 700 }}>{pick.setup_type}</div>
                                <div style={{ fontSize: '0.66rem', color: '#94a3b8' }}>1W: {pick.return_5d >= 0 ? '+' : ''}{pick.return_5d}% • WATR8: {pick.watr_pct}%</div>
                              </td>
                              <td>
                                <div style={{ color: gradeColor(pick.grade), fontWeight: 800 }}>{pick.grade} ({pick.conviction_score})</div>
                                <div style={{ fontSize: '0.67rem', color: '#fbbf24' }}>RS {pick.rs_rating}/99</div>
                              </td>
                              <td>
                                <div>E {pick.entry_price} • S <span style={{ color: '#f43f5e' }}>{pick.stop_loss}</span></div>
                                <div style={{ fontSize: '0.68rem', color: '#34d399' }}>T1 {pick.t1_price} • T2 {pick.profit_target}</div>
                              </td>
                              <td>
                                <strong style={{ color: '#34d399' }}>{pos.shares} sh</strong>
                                <div style={{ fontSize: '0.67rem', color: '#94a3b8' }}>${pos.posDollars.toLocaleString()} ({pos.pctEquity}%)</div>
                              </td>
                              <td style={{ textAlign: 'right' }}>
                                <button type="button" onClick={(e) => handleCopyTicket(e, pick)} className="wp5-btn" style={{ padding: '4px 8px', fontSize: '0.68rem' }}>
                                  {copiedTicket === pick.ticker ? 'Copied' : 'Ticket'}
                                </button>
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                )}
              </>
            )}

            {deskMode === 'avoid' && (
              <div className="wp5-cards-grid">
                {avoidTraps.map(tr => (
                  <div key={tr.ticker} onClick={() => onTickerClick && onTickerClick(tr.ticker)} className="wp5-trade-card" style={{ borderLeft: '4px solid #ef4444' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <div>
                        <strong style={{ color: '#fff', fontSize: '1.15rem' }}>{tr.ticker}</strong> <span style={{ color: '#e2e8f0' }}>${tr.close}</span>
                        <div style={{ fontSize: '0.7rem', color: '#94a3b8' }}>{tr.name} • {tr.sector}</div>
                      </div>
                      <span style={{ background: 'rgba(239,68,68,0.2)', color: '#fca5a5', padding: '2px 8px', borderRadius: '999px', fontSize: '0.68rem', fontWeight: 800 }}>
                        {tr.ret_1w >= 0 ? '+' : ''}{tr.ret_1w}% 1W
                      </span>
                    </div>
                    <div style={{ fontSize: '0.73rem', fontWeight: 800, color: '#f87171' }}>{tr.trap_type}</div>
                    <p style={{ margin: 0, fontSize: '0.75rem', color: '#cbd5e1', lineHeight: 1.4 }}>{tr.verdict}</p>
                    <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.7rem', color: '#94a3b8', borderTop: '1px solid rgba(148,163,184,0.12)', paddingTop: '6px' }}>
                      <span>40W Resist: <strong style={{ color: '#f59e0b' }}>${tr.sma40w}</strong></span>
                      <span>RS {tr.rs_rating}/99 • CMF8W {tr.cmf8w}</span>
                    </div>
                  </div>
                ))}
              </div>
            )}

            {deskMode === 'extended' && (
              <div className="wp5-cards-grid">
                {stocksThatRan.map(st => (
                  <div key={st.ticker} onClick={() => onTickerClick && onTickerClick(st.ticker)} className="wp5-trade-card" style={{ borderLeft: '4px solid #f59e0b' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <div>
                        <strong style={{ color: '#fff', fontSize: '1.1rem' }}>{st.ticker}</strong> <span style={{ color: '#94a3b8' }}>{st.price}</span>
                        <div style={{ fontSize: '0.7rem', color: '#94a3b8' }}>{st.name} • {st.sector}</div>
                      </div>
                      <span style={{ color: '#10b981', fontWeight: 800 }}>{st.return} (1W)</span>
                    </div>
                    <p style={{ margin: 0, fontSize: '0.75rem', color: '#cbd5e1' }}>{st.reason}</p>
                    <div style={{ fontSize: '0.7rem', color: '#fbbf24' }}>RS Rank: {st.rs_rating}/99 • 1M α: {st.alpha_30d}</div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </>
      )}

      {/* ===================================================================== */}
      {/* TAB 3: 11-SECTOR DIVERGING FLOW HEATMAP                               */}
      {/* ===================================================================== */}
      {activeTab === 'sectors' && (
        <div className="wp5-bento-2">
          <div className="wp5-card">
            <div className="wp5-section-head">
              <h2><Layers size={18} color="#38bdf8" /> 11-GICS Diverging Money-Flow Chart</h2>
              <span style={{ fontSize: '0.72rem', color: '#94a3b8' }}>CMF10*100 + CMF20*50 - 5D*1.5 (Click bar to inspect)</span>
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
              {sectorAll.map(sec => {
                const sc = sec.score || 0;
                const widthPct = Math.min(48, (Math.abs(sc) / maxAbsFlow) * 48);
                const isPos = sc >= 0;
                const barLeft = isPos ? 50 : 50 - widthPct;
                const barColor = isPos ? '#10b981' : '#f43f5e';
                return (
                  <div
                    key={sec.ticker}
                    onClick={() => setSelectedSectorEtf(sec.ticker)}
                    className={`wp5-flow-row ${activeSector?.ticker === sec.ticker ? 'selected' : ''}`}
                  >
                    <div>
                      <strong style={{ color: '#fff', fontSize: '0.84rem' }}>{sec.ticker}</strong>{' '}
                      <span style={{ color: '#94a3b8', fontSize: '0.72rem' }}>{sec.name}</span>
                    </div>
                    <div className="wp5-bar-axis">
                      <div className="wp5-bar-center" />
                      <div style={{ position: 'absolute', top: '2px', bottom: '2px', left: `${barLeft}%`, width: `${Math.max(2, widthPct)}%`, background: barColor, borderRadius: '4px' }} />
                    </div>
                    <div style={{ textAlign: 'right', fontWeight: 800, fontSize: '0.78rem', color: barColor }}>
                      {sc >= 0 ? '+' : ''}{sc.toFixed(1)}
                    </div>
                    <div style={{ textAlign: 'right', fontSize: '0.72rem', color: sec.ret5 >= 0 ? '#34d399' : '#f87171', fontWeight: 700 }}>
                      {sec.ret5 >= 0 ? '+' : ''}{sec.ret5}%
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {activeSector && (
            <div className="wp5-card">
              <div className="wp5-section-head">
                <h2>
                  {activeSector.ticker} — {activeSector.name}
                </h2>
                <span style={{
                  background: activeSector.stance === 'OVERWEIGHT' ? 'rgba(16,185,129,0.18)' : activeSector.stance === 'UNDERWEIGHT' ? 'rgba(239,68,68,0.18)' : 'rgba(245,158,11,0.18)',
                  color: activeSector.stance === 'OVERWEIGHT' ? '#34d399' : activeSector.stance === 'UNDERWEIGHT' ? '#fca5a5' : '#fbbf24',
                  padding: '2px 9px', borderRadius: '999px', fontSize: '0.68rem', fontWeight: 800,
                }}>
                  Rank #{activeSector.rank}/11 • {activeSector.stance}
                </span>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: '8px', marginBottom: '1rem', fontSize: '0.75rem' }}>
                <div style={{ background: 'rgba(2,6,23,0.6)', padding: '8px', borderRadius: '7px' }}>
                  <div style={{ color: '#94a3b8', fontSize: '0.63rem' }}>FLOW SCORE</div>
                  <strong style={{ color: activeSector.score >= 0 ? '#10b981' : '#f43f5e', fontSize: '1rem' }}>{activeSector.score >= 0 ? '+' : ''}{activeSector.score}</strong>
                </div>
                <div style={{ background: 'rgba(2,6,23,0.6)', padding: '8px', borderRadius: '7px' }}>
                  <div style={{ color: '#94a3b8', fontSize: '0.63rem' }}>CMF 10D / 20D</div>
                  <strong>{activeSector.cmf10 >= 0 ? '+' : ''}{activeSector.cmf10} / {activeSector.cmf20 >= 0 ? '+' : ''}{activeSector.cmf20}</strong>
                </div>
                <div style={{ background: 'rgba(2,6,23,0.6)', padding: '8px', borderRadius: '7px' }}>
                  <div style={{ color: '#94a3b8', fontSize: '0.63rem' }}>RRG COORDS</div>
                  <strong style={{ color: '#38bdf8' }}>({activeSector.w_x}, {activeSector.w_y}) {activeSector.quadrant}</strong>
                </div>
              </div>

              <div style={{ marginBottom: '0.9rem' }}>
                <div style={{ fontSize: '0.73rem', fontWeight: 800, color: '#10b981', marginBottom: '6px' }}>CONSTITUENT LEADERS (&gt; 21-SMA)</div>
                <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
                  {(activeSector.top_leaders || []).map(l => (
                    <button key={l.ticker} type="button" onClick={() => onTickerClick && onTickerClick(l.ticker)} className="wp5-btn" style={{ borderColor: 'rgba(16,185,129,0.4)', color: '#6ee7b7' }}>
                      {l.ticker} ({l.return_5d >= 0 ? '+' : ''}{l.return_5d}%)
                    </button>
                  ))}
                  {(!activeSector.top_leaders || activeSector.top_leaders.length === 0) && <span style={{ fontSize: '0.73rem', color: '#64748b' }}>None holding above 21-SMA</span>}
                </div>
              </div>

              <div>
                <div style={{ fontSize: '0.73rem', fontWeight: 800, color: '#f87171', marginBottom: '6px' }}>DISTRIBUTION DRAGS / LAGGARDS</div>
                <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
                  {(activeSector.top_drags || []).map(d => (
                    <button key={d.ticker} type="button" onClick={() => onTickerClick && onTickerClick(d.ticker)} className="wp5-btn" style={{ borderColor: 'rgba(239,68,68,0.4)', color: '#fca5a5' }}>
                      {d.ticker} ({d.return_5d >= 0 ? '+' : ''}{d.return_5d}%)
                    </button>
                  ))}
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {/* ===================================================================== */}
      {/* TAB 4: CATALYSTS & MON-FRI PROTOCOL                                   */}
      {/* ===================================================================== */}
      {activeTab === 'catalysts' && (
        <>
          <div className="wp5-card">
            <div className="wp5-section-head">
              <h2><Compass size={18} color="#38bdf8" /> Monday–Friday Desk Execution Protocol</h2>
              <span style={{ fontSize: '0.74rem', color: regime.regime_color, fontWeight: 700 }}>Calibrated to {regime.regime_status} Regime</span>
            </div>
            <div className="wp5-protocol-grid">
              {protocol.map(p => (
                <div key={p.day} className="wp5-day-card">
                  <div style={{ display: 'flex', alignItems: 'center', gap: '6px', marginBottom: '5px' }}>
                    <span style={{ background: 'rgba(56,189,248,0.2)', color: '#38bdf8', padding: '2px 7px', borderRadius: '4px', fontSize: '0.68rem', fontWeight: 900 }}>{p.day}</span>
                    <strong style={{ color: '#fff', fontSize: '0.8rem' }}>{p.title}</strong>
                  </div>
                  <p style={{ margin: 0, fontSize: '0.74rem', color: '#cbd5e1', lineHeight: 1.45 }}>{p.focus}</p>
                </div>
              ))}
            </div>
          </div>

          <div className="wp5-card">
            <div className="wp5-section-head">
              <h2><Calendar size={18} color="#fbbf24" /> Upcoming Earnings Catalyst Radar ({earnRows.length})</h2>
              <div style={{ display: 'flex', gap: '6px' }}>
                <button type="button" onClick={() => setEarnWindow('imminent')} className={`wp5-tab-btn ${earnWindow === 'imminent' ? 'active' : ''}`}>
                  Next 18 Days ({earningsCal.imminent_count ?? 0})
                </button>
                <button type="button" onClick={() => setEarnWindow('all')} className={`wp5-tab-btn ${earnWindow === 'all' ? 'active' : ''}`}>
                  All Tracked ({earningsCal.total_tracked ?? 0})
                </button>
              </div>
            </div>

            <div className="wp5-table-scroll">
              <table className="wp5-table">
                <thead>
                  <tr>
                    <th>Date / Timing</th>
                    <th>Ticker &amp; Sector</th>
                    <th>PEDP Score</th>
                    <th>5D Pre-Run</th>
                    <th>Setup State &amp; AI Verdict</th>
                  </tr>
                </thead>
                <tbody>
                  {earnRows.map(ev => (
                    <tr key={`${ev.ticker}-${ev.next_earnings_date}`} onClick={() => onTickerClick && onTickerClick(ev.ticker)} style={{ cursor: 'pointer' }}>
                      <td>
                        <strong style={{ color: '#fff' }}>{ev.next_earnings_date}</strong>
                        <div style={{ fontSize: '0.67rem', color: '#fbbf24' }}>{ev.earnings_timing} ({ev.days_away >= 0 ? `in ${ev.days_away}D` : `${Math.abs(ev.days_away)}D ago`})</div>
                      </td>
                      <td>
                        <strong style={{ color: '#38bdf8' }}>{ev.ticker}</strong> {ev.current_price ? <span style={{ color: '#94a3b8' }}>${ev.current_price}</span> : null}
                        <div style={{ fontSize: '0.67rem', color: '#94a3b8' }}>{ev.sector}</div>
                      </td>
                      <td>
                        <span style={{ color: ev.setup_tier === 'A+' ? '#10b981' : '#38bdf8', fontWeight: 800 }}>
                          {ev.setup_tier || '—'} ({ev.pedp_score ?? '—'})
                        </span>
                      </td>
                      <td style={{ color: (ev.return_5d_pct || 0) >= 0 ? '#10b981' : '#f43f5e', fontWeight: 700 }}>
                        {ev.return_5d_pct !== undefined && ev.return_5d_pct !== null ? `${ev.return_5d_pct >= 0 ? '+' : ''}${ev.return_5d_pct}%` : '—'}
                      </td>
                      <td style={{ fontSize: '0.71rem', color: '#cbd5e1', maxWidth: '380px' }}>
                        <strong style={{ color: '#e2e8f0' }}>{ev.runup_badge || ev.runup_state}</strong> — {ev.action_verdict}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}

      {/* ===================================================================== */}
      {/* TAB 5: WALK-FORWARD OUT-OF-SAMPLE PROOF                               */}
      {/* ===================================================================== */}
      {activeTab === 'proof' && proof && (
        <>
          <div className="wp5-card">
            <div className="wp5-section-head">
              <h2><Award size={18} color="#10b981" /> Walk-Forward Certification — Weekly Playbook 5.0 (2023–2026)</h2>
              <span style={{ fontSize: '0.74rem', color: '#34d399', fontWeight: 800 }}>
                {proof.gates_passed_count}/{proof.gates_total_count} GATES PASSED • {proof.dataset?.total_weekly_signals?.toLocaleString()} Mon→Fri Weekly Signals
              </span>
            </div>

            <div className="wp5-table-scroll" style={{ marginBottom: '1rem' }}>
              <table className="wp5-table">
                <thead>
                  <tr>
                    <th>OOS Tier (2025–2026)</th>
                    <th>N</th>
                    <th>5D Win Rate</th>
                    <th>Profit Factor</th>
                    <th>Avg R</th>
                    <th>Avg 5D Return</th>
                    <th>5D α vs SPY</th>
                  </tr>
                </thead>
                <tbody>
                  {['A+', 'A', 'B', 'WATCH'].map(t => {
                    const r = proof.oos_tiers_5d?.[t] || {};
                    return (
                      <tr key={t}>
                        <td style={{ fontWeight: 900, color: gradeColor(t) }}>{t}</td>
                        <td>{r.n}</td>
                        <td style={{ fontWeight: 800, color: t === 'A+' ? '#10b981' : '#e2e8f0' }}>{r.win_rate}%</td>
                        <td style={{ fontWeight: 800 }}>{r.profit_factor}</td>
                        <td style={{ color: (r.avg_r || 0) >= 0 ? '#10b981' : '#f43f5e' }}>{r.avg_r >= 0 ? '+' : ''}{r.avg_r}R</td>
                        <td>{r.avg_ret >= 0 ? '+' : ''}{r.avg_ret}%</td>
                        <td style={{ color: (r.avg_alpha || 0) >= 0 ? '#38bdf8' : '#f43f5e' }}>{r.avg_alpha >= 0 ? '+' : ''}{r.avg_alpha}%</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            <div className="wp5-table-scroll" style={{ marginBottom: '1rem' }}>
              <table className="wp5-table">
                <thead>
                  <tr>
                    <th>Annual Focus List A+/A &amp; Benchmarks</th>
                    <th>Sample</th>
                    <th>Win Rate / Contained</th>
                    <th>Profit Factor / Spread</th>
                    <th>Avg α / Risk Metric</th>
                  </tr>
                </thead>
                <tbody>
                  {['2023', '2024', '2025', '2026'].map(yr => {
                    const y = proof.yearly_focus_list?.[yr] || {};
                    return (
                      <tr key={yr}>
                        <td style={{ fontWeight: 800 }}>{yr} ({Number(yr) <= 2024 ? 'TRAIN' : 'OOS'})</td>
                        <td>N={y.n}</td>
                        <td>WR {y.win_rate}%</td>
                        <td style={{ color: '#10b981', fontWeight: 800 }}>PF {y.profit_factor}</td>
                        <td style={{ color: '#38bdf8' }}>α {y.avg_alpha >= 0 ? '+' : ''}{y.avg_alpha}%</td>
                      </tr>
                    );
                  })}
                  <tr>
                    <td style={{ color: '#f43f5e', fontWeight: 700 }}>Baseline v3.0 (OOS 5D)</td>
                    <td>N=1,164</td>
                    <td>WR 42.2%</td>
                    <td style={{ color: '#f43f5e' }}>PF 1.05</td>
                    <td style={{ color: '#f43f5e' }}>α -0.08% (48.2% stopped)</td>
                  </tr>
                  <tr>
                    <td style={{ color: '#34d399', fontWeight: 700 }}>Index ±1σ Expected Move OOS</td>
                    <td>202 wks</td>
                    <td>SPY {proof.index_em_calibration?.SPY?.oos_pct}% • QQQ {proof.index_em_calibration?.QQQ?.oos_pct}%</td>
                    <td>IWM {proof.index_em_calibration?.IWM?.oos_pct}% • DIA {proof.index_em_calibration?.DIA?.oos_pct}%</td>
                    <td style={{ color: '#94a3b8' }}>Gaussian 1σ Theory: 68.3%</td>
                  </tr>
                  <tr>
                    <td style={{ color: '#34d399', fontWeight: 700 }}>Regime Alloc &amp; Avoid Trap OOS</td>
                    <td>201 wks</td>
                    <td>Avoid Trap α: {proof.avoid_trap_proof?.OOS?.avg_alpha}%</td>
                    <td style={{ color: '#34d399' }}>MaxDD {proof.regime_allocator_proof?.regime_scaled?.max_dd_pct}% vs {proof.regime_allocator_proof?.always_100pct?.max_dd_pct}%</td>
                    <td style={{ color: '#34d399' }}>Sharpe {proof.regime_allocator_proof?.regime_scaled?.sharpe} / Calmar {proof.regime_allocator_proof?.regime_scaled?.calmar}</td>
                  </tr>
                </tbody>
              </table>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: '8px' }}>
              {(proof.gates || []).map(g => (
                <div key={g.name} style={{ background: 'rgba(2,6,23,0.65)', border: `1px solid ${g.passed ? 'rgba(16,185,129,0.35)' : 'rgba(239,68,68,0.4)'}`, borderRadius: '8px', padding: '9px 11px' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '3px' }}>
                    <strong style={{ fontSize: '0.76rem', color: '#fff' }}>{g.name}</strong>
                    <span style={{ color: g.passed ? '#10b981' : '#f43f5e', fontWeight: 900, fontSize: '0.72rem' }}>{g.passed ? 'PASS' : 'FAIL'}</span>
                  </div>
                  <div style={{ fontSize: '0.7rem', color: '#94a3b8' }}>{g.detail}</div>
                </div>
              ))}
            </div>
          </div>
        </>
      )}
    </div>
  );
};

export default WeeklyPlaybookDashboard;
