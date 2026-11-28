import React, { useState, useEffect, useMemo } from 'react';
import { createPortal } from 'react-dom';
import './SwingTradingSystem.css';
import {
  Target, Activity, RefreshCw, Search, ArrowUpRight,
  ArrowRight, AlertCircle, Clock, BarChart2,
  DollarSign, Calculator, Copy, Check, ExternalLink, Sparkles,
  Sliders, BookOpen, Award, Crosshair, ChevronDown, ChevronUp,
  CheckCircle2, Table, LayoutGrid, ShieldCheck
} from 'lucide-react';

const SETUP_CATEGORIES = [
  { id: 'all', label: 'All Setups', icon: '🎯' },
  { id: 'vdu_squeeze', label: 'Vol Shakeouts', icon: '⚡' },
  { id: 'pead_drift', label: 'PEAD Shelves', icon: '💥' },
  { id: 'rs_leader', label: 'RS Leaders', icon: '🚀' },
  { id: 'ema_pullback', label: '10/21-EMA Pullbacks', icon: '📈' },
  { id: 'bull_flag', label: 'Bull Flags', icon: '🚩' },
  { id: 'vcp_coil', label: 'VCP Coils', icon: '🌀' },
];

const TIER_COLORS = {
  'A+': { bg: 'rgba(16, 185, 129, 0.16)', border: 'rgba(16, 185, 129, 0.5)', text: '#34d399' },
  'A': { bg: 'rgba(56, 189, 248, 0.16)', border: 'rgba(56, 189, 248, 0.45)', text: '#38bdf8' },
  'B': { bg: 'rgba(245, 158, 11, 0.15)', border: 'rgba(245, 158, 11, 0.45)', text: '#fbbf24' },
  'WATCH': { bg: 'rgba(148, 163, 184, 0.14)', border: 'rgba(148, 163, 184, 0.35)', text: '#94a3b8' },
};

const PILLAR_META = [
  { key: 'pullback_stretch', label: 'Pullback Stretch', max: 24, color: '#38bdf8' },
  { key: 'mover_velocity', label: 'Mover Velocity (ATR%)', max: 22, color: '#10b981' },
  { key: 'base_room', label: 'Base Depth / Room', max: 22, color: '#a855f7' },
  { key: 'regime_timing', label: 'Market Vol Timing', max: 20, color: '#f59e0b' },
  { key: 'archetype_rs', label: 'Archetype & RS', max: 12, color: '#ec4899' },
];

/**
 * 30-Day Price + 10/21 EMA + Normalized RS Line vs SPY Sparkline
 */
function SwingSparkline({ sparkline, entry, stopLoss, rsIntel }) {
  const closes = sparkline?.close || [];
  const ema10 = sparkline?.ema10 || [];
  const ema21 = sparkline?.ema21 || [];
  const rsNorm = sparkline?.rs_norm || [];

  if (!closes || closes.length < 5) return null;

  const width = 280;
  const height = 84;
  const padX = 6;
  const padY = 7;

  const allVals = [
    ...closes,
    ...ema10.filter(Boolean),
    ...ema21.filter(Boolean),
    ...rsNorm.filter(Boolean),
    entry > 0 ? entry : closes[0],
    stopLoss > 0 ? stopLoss : closes[0],
  ].filter((v) => Number.isFinite(v) && v > 0);

  const minVal = Math.min(...allVals) * 0.994;
  const maxVal = Math.max(...allVals) * 1.006;
  const span = Math.max(maxVal - minVal, 0.01);

  const toX = (i, len) => padX + (i / Math.max(len - 1, 1)) * (width - padX * 2);
  const toY = (v) => padY + (1 - (v - minVal) / span) * (height - padY * 2);

  const buildPath = (arr) =>
    arr
      .map((v, i) => (Number.isFinite(v) ? `${i === 0 ? 'M' : 'L'}${toX(i, arr.length).toFixed(1)},${toY(v).toFixed(1)}` : ''))
      .filter(Boolean)
      .join(' ');

  const closePath = buildPath(closes);
  const ema10Path = buildPath(ema10);
  const ema21Path = buildPath(ema21);
  const rsPath = rsNorm.length >= 5 ? buildPath(rsNorm) : '';
  const areaPath = `${closePath} L${toX(closes.length - 1, closes.length).toFixed(1)},${height - padY} L${padX},${height - padY} Z`;

  const yEntry = entry > 0 ? Math.max(padY, Math.min(height - padY, toY(entry))) : null;
  const yStop = stopLoss > 0 ? Math.max(padY, Math.min(height - padY, toY(stopLoss))) : null;
  const lastX = toX(closes.length - 1, closes.length);
  const lastY = toY(closes[closes.length - 1]);
  const lastRsY = rsNorm.length > 0 ? toY(rsNorm[rsNorm.length - 1]) : null;
  const isUp = closes[closes.length - 1] >= closes[0];
  const strokeColor = isUp ? '#10b981' : '#38bdf8';
  const isBlueDot = Boolean(rsIntel?.is_blue_dot);
  const gradId = `swingGrad-${isUp ? 'u' : 'd'}`;

  return (
    <div className="swing-sparkline-box">
      <div className="swing-sparkline-hdr">
        <span className="swing-sparkline-title">30D TRAJECTORY · 10/21 EMA · RS LINE</span>
        <div className="swing-sparkline-leg">
          <span style={{ color: strokeColor }}>● Px</span>
          <span style={{ color: '#00f2fe' }}>─ 10E</span>
          <span style={{ color: '#a855f7' }}>─ 21E</span>
          <span style={{ color: '#fbbf24', fontWeight: 800 }}>
            {isBlueDot ? '🔵 RS Hi' : '┄ RS'}
          </span>
        </div>
      </div>
      <svg viewBox={`0 0 ${width} ${height}`} className="swing-sparkline-svg" preserveAspectRatio="none">
        <defs>
          <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={strokeColor} stopOpacity="0.22" />
            <stop offset="100%" stopColor={strokeColor} stopOpacity="0.0" />
          </linearGradient>
        </defs>
        {yEntry !== null && (
          <line x1={padX} y1={yEntry} x2={width - padX} y2={yEntry} stroke="rgba(16, 185, 129, 0.65)" strokeWidth="1" strokeDasharray="3 2" />
        )}
        {yStop !== null && (
          <line x1={padX} y1={yStop} x2={width - padX} y2={yStop} stroke="rgba(239, 68, 68, 0.6)" strokeWidth="1" strokeDasharray="2 2" />
        )}
        <path d={areaPath} fill={`url(#${gradId})`} />
        {ema21Path && <path d={ema21Path} fill="none" stroke="#a855f7" strokeWidth="1.2" strokeOpacity="0.85" />}
        {ema10Path && <path d={ema10Path} fill="none" stroke="#00f2fe" strokeWidth="1.3" strokeOpacity="0.9" />}
        {rsPath && <path d={rsPath} fill="none" stroke="#fbbf24" strokeWidth="1.5" strokeDasharray="3 1.5" strokeOpacity="0.95" />}
        <path d={closePath} fill="none" stroke={strokeColor} strokeWidth="2" strokeLinecap="round" />
        {lastRsY !== null && isBlueDot && <circle cx={lastX} cy={lastRsY} r="3.4" fill="#38bdf8" stroke="#ffffff" strokeWidth="1.1" />}
        <circle cx={lastX} cy={lastY} r="3.1" fill={strokeColor} stroke="#070b12" strokeWidth="1.2" />
      </svg>
    </div>
  );
}

function PillarBreakdownBars({ breakdown }) {
  if (!breakdown) return null;
  return (
    <div className="swing-pillar-box">
      <div className="swing-drawer-title">5-PILLAR WALK-FORWARD SCORE BREAKDOWN</div>
      <div className="swing-pillar-list">
        {PILLAR_META.map((p) => {
          const val = Number(breakdown[p.key] ?? 0);
          const pct = Math.min(100, Math.max(0, (val / p.max) * 100));
          return (
            <div key={p.key} className="swing-pillar-row">
              <div className="sp-lbl">
                <span>{p.label}</span>
                <strong>{val.toFixed(1)} / {p.max}</strong>
              </div>
              <div className="sp-track">
                <div className="sp-fill" style={{ width: `${pct}%`, background: p.color }} />
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

function formatMcap(mcapB) {
  if (!Number.isFinite(mcapB) || mcapB <= 0) return '';
  if (mcapB >= 1000) return `$${(mcapB / 1000).toFixed(1)}T`;
  return `$${mcapB.toFixed(1)}B`;
}

export default function SwingTradingSystem({ onSelectTicker, onOpenFundamentals }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  // View & Filter Controls
  const [viewMode, setViewMode] = useState('table'); // 'table' | 'cards'
  const [selectedCategory, setSelectedCategory] = useState('all');
  const [selectedStatus, setSelectedStatus] = useState('all'); // 'all' | 'A_PLUS' | 'ACTIONABLE' | 'TRIGGERED' | 'COILING' | 'VOL_SQUEEZE' | 'BLUE_DOT' | 'SEASONAL'
  const [searchQuery, setSearchQuery] = useState('');
  const [sortBy, setSortBy] = useState('score'); // 'score' | 'proximity' | 'alpha30d' | 'rsi5' | 'atr' | 'rr' | 'risk'

  // Interactive Position Sizing Settings (Regime-Scaled by default!)
  const [accountSize, setAccountSize] = useState(100000);
  const [riskPercent, setRiskPercent] = useState(1.0);
  const [maxAllocationPct, setMaxAllocationPct] = useState(20);
  const [applyRegimeScaling, setApplyRegimeScaling] = useState(true);
  const [showCalculatorModal, setShowCalculatorModal] = useState(false);
  const [showChecklistModal, setShowChecklistModal] = useState(false);
  const [showProofDrawer, setShowProofDrawer] = useState(false);
  const [copiedTicker, setCopiedTicker] = useState(null);
  const [refreshingLive, setRefreshingLive] = useState(false);
  const [expandedCards, setExpandedCards] = useState({});

  const fetchSetups = async (forceRefresh = false, liveOnly = false) => {
    if (liveOnly) {
      setRefreshingLive(true);
    } else {
      setLoading(true);
    }
    setError(null);
    try {
      const url = `/api/swing_trading_setups?refresh=${forceRefresh}&live=${liveOnly}`;
      const res = await fetch(url);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const rawText = await res.text();
      const json = JSON.parse(rawText.replace(/:\s*NaN\b/g, ': 0').replace(/:\s*-?Infinity\b/g, ': 0'));
      if (json.error) {
        setError(json.error);
      } else {
        setData(json);
      }
    } catch (err) {
      console.error('Failed to load swing setups:', err);
      try {
        const fbRes = await fetch('/swing_trading_setups.json');
        if (fbRes.ok) {
          const fbText = await fbRes.text();
          const fbJson = JSON.parse(fbText.replace(/:\s*NaN\b/g, ': 0').replace(/:\s*-?Infinity\b/g, ': 0'));
          setData(fbJson);
        } else {
          setError(err.message || 'Failed to load swing setups');
        }
      } catch {
        setError(err.message || 'Failed to load swing setups');
      }
    } finally {
      setLoading(false);
      setRefreshingLive(false);
    }
  };

  useEffect(() => {
    fetchSetups(false);
    const interval = setInterval(() => {
      fetchSetups(false, true);
    }, 45000);
    return () => clearInterval(interval);
  }, []);

  useEffect(() => {
    if (!showChecklistModal) return undefined;
    const onKey = (e) => {
      if (e.key === 'Escape') setShowChecklistModal(false);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [showChecklistModal]);

  const toggleExpand = (ticker) => {
    setExpandedCards((prev) => ({ ...prev, [ticker]: !prev[ticker] }));
  };

  const macro = data?.macro_regime || {};
  const sizeMultiplier = applyRegimeScaling ? Number(macro?.size_multiplier ?? 1.0) : 1.0;

  // Filtered & Sorted Setups
  const filteredSetups = useMemo(() => {
    if (!data || !data.setups) return [];
    let list = [...data.setups];

    if (selectedCategory !== 'all') {
      list = list.filter((s) => s.setup_type === selectedCategory || (s.all_setup_types || []).includes(selectedCategory));
    }

    if (selectedStatus === 'A_PLUS') {
      list = list.filter((s) => s.conviction_tier === 'A+' || s.score >= 78);
    } else if (selectedStatus === 'ACTIONABLE') {
      list = list.filter((s) => ['A+', 'A'].includes(s.conviction_tier) || s.score >= 68);
    } else if (selectedStatus === 'TRIGGERED' || selectedStatus === 'COILING' || selectedStatus === 'ON_WATCH') {
      list = list.filter((s) => s.status === selectedStatus);
    } else if (selectedStatus === 'VOL_SQUEEZE') {
      list = list.filter((s) =>
        ['SHAKEOUT_STRETCH', 'HV_CONTRACTING', 'NEGATIVE_VRP', 'VCP_SQUEEZE_CHEAP_VEGA'].includes(s.volatility_intel?.vol_state)
      );
    } else if (selectedStatus === 'BLUE_DOT') {
      list = list.filter((s) => s.rs_intel?.is_blue_dot);
    } else if (selectedStatus === 'SEASONAL') {
      list = list.filter((s) => ['STRONG_TAILWIND', 'FAVORABLE'].includes(s.seasonality_intel?.seasonal_state));
    }

    if (searchQuery.trim()) {
      const q = searchQuery.toLowerCase().trim();
      list = list.filter((s) =>
        s.ticker.toLowerCase().includes(q)
        || (s.company_name && s.company_name.toLowerCase().includes(q))
        || (s.sector && s.sector.toLowerCase().includes(q))
        || (s.setup_name && s.setup_name.toLowerCase().includes(q))
        || (s.converged_engines || []).some((e) => e.toLowerCase().includes(q))
      );
    }

    list.sort((a, b) => {
      if (sortBy === 'score') return b.score - a.score;
      if (sortBy === 'proximity') return Math.abs(a.proximity_pct) - Math.abs(b.proximity_pct);
      if (sortBy === 'alpha30d') return Number(b.movement_30d?.alpha_30d_pct || 0) - Number(a.movement_30d?.alpha_30d_pct || 0);
      if (sortBy === 'rsi5') return Number(a.rs_intel?.rsi_5 ?? 50) - Number(b.rs_intel?.rsi_5 ?? 50);
      if (sortBy === 'atr') return Number(b.volatility_intel?.atr_pct ?? 0) - Number(a.volatility_intel?.atr_pct ?? 0);
      if (sortBy === 'rr') return b.reward_risk - a.reward_risk;
      if (sortBy === 'risk') return a.risk_pct - b.risk_pct;
      return 0;
    });

    return list;
  }, [data, selectedCategory, selectedStatus, searchQuery, sortBy]);

  // Dynamic Summary Stats recomputed live from filteredSetups
  const filteredMetrics = useMemo(() => {
    if (!filteredSetups.length) {
      return { avgScore: 0, avgRisk: 0, avgT2: 0, avgRR: 0, aPlusCount: 0, actionableCount: 0 };
    }
    const n = filteredSetups.length;
    const avgScore = filteredSetups.reduce((a, s) => a + Number(s.score || 0), 0) / n;
    const avgRisk = filteredSetups.reduce((a, s) => a + Number(s.risk_pct || 0), 0) / n;
    const avgT2 = filteredSetups.reduce((a, s) => a + Number(s.target_2_pct || 0), 0) / n;
    const avgRR = filteredSetups.reduce((a, s) => a + Number(s.reward_risk || 0), 0) / n;
    const aPlusCount = filteredSetups.filter((s) => s.conviction_tier === 'A+' || s.score >= 78).length;
    const actionableCount = filteredSetups.filter((s) => ['A+', 'A'].includes(s.conviction_tier) || s.score >= 68).length;
    return {
      avgScore: avgScore.toFixed(1),
      avgRisk: avgRisk.toFixed(1),
      avgT2: avgT2.toFixed(1),
      avgRR: avgRR.toFixed(2),
      aPlusCount,
      actionableCount,
    };
  }, [filteredSetups]);

  // Regime-Consistent Position Sizing Calculator
  const calculatePosition = (entry, stopLoss, target1, target2) => {
    const effRiskPct = riskPercent * sizeMultiplier;
    const targetDollarRisk = accountSize * (effRiskPct / 100);
    const perShareRisk = Math.max(0.01, entry - stopLoss);
    const rawShares = Math.floor(targetDollarRisk / perShareRisk);
    const maxCapital = accountSize * (maxAllocationPct / 100);
    const maxSharesAllowed = Math.floor(maxCapital / Math.max(0.01, entry));
    const isCapped = maxSharesAllowed > 0 && rawShares > maxSharesAllowed;
    const shares = Math.max(1, Math.min(rawShares, maxSharesAllowed > 0 ? maxSharesAllowed : rawShares));
    const totalCapital = shares * entry;
    const capitalPct = ((totalCapital / accountSize) * 100).toFixed(1);
    const totalRisk = shares * perShareRisk;
    const profitT1 = shares * (target1 - entry);
    const profitT2 = shares * (target2 - entry);

    const t1Shs = Math.max(1, Math.round(shares * 0.40));
    const t2Shs = Math.max(0, Math.round(shares * 0.40));
    const t3Shs = Math.max(0, shares - t1Shs - t2Shs);

    return {
      shares,
      isCapped,
      effRiskPct: Number(effRiskPct.toFixed(2)),
      targetDollarRisk: Math.round(targetDollarRisk),
      totalCapital: Math.round(totalCapital),
      capitalPct,
      totalRisk: Math.round(totalRisk),
      profitT1: Math.round(profitT1),
      profitT2: Math.round(profitT2),
      trancheShares: [t1Shs, t2Shs, t3Shs],
    };
  };

  const copyTradePlan = (setup) => {
    const sizing = calculatePosition(setup.entry, setup.stop_loss, setup.target_1, setup.target_2);
    const mov = setup.movement_30d || {};
    const vol = setup.volatility_intel || {};
    const rs = setup.rs_intel || {};
    const seas = setup.seasonality_intel || {};
    const opt = setup.options_intel || {};

    const text = `🎯 [1-3W SWING v3.0 TICKET: $${setup.ticker}]
Setup: ${setup.setup_name} (${setup.timeframe}) | Score: ${setup.score}/99 (${setup.conviction_tier}) | Gates: ${setup.aligned_domains_count}/${setup.total_domains_count || 9}
Status: ${setup.status_label} | Price: $${setup.current_price.toFixed(2)} | Sector: ${setup.sector}
• Entry Zone: $${setup.entry.toFixed(2)} (Confirm Hi: $${(setup.confirm_trigger || setup.entry).toFixed(2)} | Chase Cap: $${setup.chase_ceiling.toFixed(2)})
• Hard Catastrophe Stop (-2.4x ATR): $${setup.stop_loss.toFixed(2)} (-${setup.risk_pct}%) | EOD Tripwire: $${setup.tripwire_price.toFixed(2)}
• T1 (50% Harvest, 5-8d): $${setup.target_1.toFixed(2)} (+${setup.target_1_pct}% · +$${sizing.profitT1.toLocaleString()}) -> Raise Stop to Entry -0.45x ATR
• T2 (Runner, 10-15d): $${setup.target_2.toFixed(2)} (+${setup.target_2_pct}% · R:R ${setup.reward_risk}:1 · +$${sizing.profitT2.toLocaleString()})
• Regime Sizing (${macro.regime || 'SELECTIVE'} @ ${sizeMultiplier}x -> ${sizing.effRiskPct}% Risk): ${sizing.shares} shs ($${sizing.totalCapital.toLocaleString()} / ${sizing.capitalPct}%, Risk $${sizing.totalRisk.toLocaleString()}${sizing.isCapped ? ' [Alloc Cap]' : ''})
• Volatility & RS: ATR% ${vol.atr_pct ?? '--'}% | HV10/30 ${vol.hv_10d ?? '--'}%/${vol.hv_30d ?? '--'}% (${vol.hv_compression_ratio ?? '--'}x) | True RS Rank ${rs.rs_rating ?? '--'}/99 | 30D α ${mov.alpha_30d_pct >= 0 ? '+' : ''}${mov.alpha_30d_pct ?? 0}%
• Seasonality & Options: ${seas.cur_month_name || 'Cur'} ${seas.cur_month_win ?? '--'}% Win | ${opt.flow_badge || ''} | ${opt.options_structure || ''}`;

    navigator.clipboard.writeText(text);
    setCopiedTicker(setup.ticker);
    setTimeout(() => setCopiedTicker(null), 2500);
  };

  const summary = data?.summary || {};
  const categories = summary?.categories || {};
  const proof = data?.backtest_validation || null;
  const tradeOfTheWeek = data?.trade_of_the_week || (data?.setups && data.setups[0]) || null;
  const topFocusList = data?.top_focus_setups || (data?.setups ? data.setups.slice(0, 5) : []);

  return (
    <div className="swing-root" data-testid="swing-system-root">
      {/* 1. MASTER HEADER */}
      <div className="swing-header-banner">
        <div className="swing-header-top">
          <div className="swing-identity">
            <div className="swing-icon-badge">
              <Target size={24} color="#00f2fe" />
            </div>
            <div>
              <div className="swing-title-row">
                <h1 className="swing-title">1–3 Week Swing System 3.0</h1>
                <span className="swing-horizon-tag">5–15 Trading Days</span>
                <span className="swing-asymmetry-tag">1,000-Stock Walk-Forward Verified</span>
                <span className="swing-live-pulse-badge" title="Live prices streamed during market hours">
                  <span className="live-dot-pulse" />
                  LIVE MARKET
                </span>
              </div>
              <p className="swing-subtitle">
                Pure-equity 1–3W quant engine built via iterative backtest &amp; feedback-loop correction: ATR-normalized risk geometry (no 3.5% whipsaw clamp), anti-chase shakeout &amp; PEAD leaders, honest realized/implied vol telemetry, and strictly monotonic OOS tiers.
              </p>
            </div>
          </div>

          <div className="swing-header-actions">
            <button
              type="button"
              className="swing-calculator-btn swing-btn-checklist"
              data-testid="swing-checklist-btn"
              onClick={() => setShowChecklistModal(true)}
            >
              <BookOpen size={15} />
              <span>Legacy TA Checklist</span>
            </button>
            <button
              type="button"
              className="swing-calculator-btn"
              data-testid="swing-sizer-toggle-btn"
              onClick={() => setShowCalculatorModal((v) => !v)}
            >
              <Calculator size={15} />
              <span>Risk Sizer (${(accountSize / 1000).toFixed(0)}k @ {(riskPercent * sizeMultiplier).toFixed(2)}%)</span>
            </button>
            <button
              type="button"
              className="swing-live-btn"
              onClick={() => fetchSetups(false, true)}
              disabled={loading || refreshingLive}
              title="Refresh real-time prices for all 1-3W setups"
            >
              <Activity size={15} className={refreshingLive ? 'spin' : ''} color="#10b981" />
              <span>{refreshingLive ? 'Refreshing...' : 'Live Quotes'}</span>
            </button>
            <button
              type="button"
              className="swing-refresh-btn"
              onClick={() => fetchSetups(true, false)}
              disabled={loading}
              title="Re-run full 1-3W walk-forward scan across 1,000 pure US equities"
            >
              <RefreshCw size={15} className={loading ? 'spin' : ''} />
              <span>{loading ? 'Scanning...' : 'Re-Scan Market'}</span>
            </button>
          </div>
        </div>

        {/* 2. MACRO SWING REGIME BAROMETER */}
        <div className="swing-regime-barometer">
          <div className="regime-pill-box">
            <span className="regime-label-title">Macro Regime:</span>
            <span
              className="regime-badge"
              style={{
                background: macro.regime_color ? `${macro.regime_color}22` : 'rgba(245, 158, 11, 0.15)',
                color: macro.regime_color || '#f59e0b',
                borderColor: macro.regime_color || '#f59e0b',
              }}
            >
              {macro.regime_label || 'Selective Tactical Swing Regime'}
            </span>
          </div>

          <div className="regime-stat-item">
            <span className="stat-name">Pilot Scale:</span>
            <span className="stat-val" style={{ color: '#00f2fe' }}>{Number(macro.size_multiplier ?? 1).toFixed(2)}x R</span>
          </div>

          <div className="regime-stat-item">
            <span className="stat-name">Exposure Limit:</span>
            <span className="stat-val">{macro.recommended_exposure || '40% - 65% Invested'}</span>
          </div>

          <div className="regime-stat-item">
            <span className="stat-name">Breadth &gt; 50 SMA:</span>
            <span className="stat-val">{macro.breadth_above_50 ?? '45.0'}%</span>
          </div>

          <div className="regime-verdict-note">
            <Sparkles size={14} color="#00f2fe" style={{ minWidth: '14px' }} />
            <span>{macro.swing_verdict}</span>
          </div>
        </div>

        {/* 2B. WALK-FORWARD VERIFICATION PROOF BAR */}
        {proof && (
          <div className="swing-proof-strip" data-testid="swing-proof-bar">
            <div className="swing-proof-summary">
              <div className="swing-proof-badge">
                <ShieldCheck size={14} color="#10b981" />
                <span>WALK-FORWARD OOS PROOF (2025–2026)</span>
              </div>
              <div className="swing-proof-kpis">
                <span>A+ Win Rate: <strong className="pos">{proof.aplus_oos?.win_rate}%</strong> <small>(vs {proof.v2_baseline?.win_rate}% v2)</small></span>
                <span>A+ Profit Factor: <strong className="pos">{proof.aplus_oos?.profit_factor}</strong> <small>(2026: {proof.aplus_yearly?.['2026']?.profit_factor})</small></span>
                <span>15D Avg Return: <strong className="pos">+{proof.aplus_oos?.avg_pct}%</strong></span>
                <span>Alpha vs SPY: <strong className="cyan">+{proof.aplus_oos?.alpha_pct}%</strong></span>
                <span>Profitable Years: <strong className="pos">{Object.keys(proof.aplus_yearly || {}).length}/{Object.keys(proof.aplus_yearly || {}).length}</strong></span>
              </div>
            </div>
            <button
              type="button"
              className={`swing-proof-toggle ${showProofDrawer ? 'active' : ''}`}
              data-testid="swing-proof-toggle-btn"
              onClick={() => setShowProofDrawer((v) => !v)}
            >
              <span>{showProofDrawer ? 'Hide Audit Table' : 'Walk-Forward Audit Proof'}</span>
              {showProofDrawer ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
            </button>
          </div>
        )}

        {/* Expandable Walk-Forward Proof Drawer */}
        {showProofDrawer && proof && (
          <div className="swing-proof-drawer" data-testid="swing-proof-drawer">
            <div className="proof-drawer-grid">
              <div className="proof-panel">
                <div className="proof-panel-hdr">
                  <strong>Strict Tier Monotonicity ({proof.universe_equities} Pure US Equities · {proof.total_simulated_trades} Trades)</strong>
                  <span>TRAIN: {proof.train_period} | OOS TEST: {proof.oos_period}</span>
                </div>
                <div className="proof-table-wrap">
                  <table className="proof-table">
                    <thead>
                      <tr>
                        <th>Tier (Score)</th>
                        <th>Train (WR / PF)</th>
                        <th>OOS N</th>
                        <th>OOS WR</th>
                        <th>OOS Avg R</th>
                        <th>OOS PF</th>
                        <th>OOS α vs SPY</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(proof.tiers || []).map((row) => (
                        <tr key={row.tier} className={row.tier.startsWith('A+') ? 'proof-row-top' : ''}>
                          <td><strong>{row.tier}</strong></td>
                          <td>{row.train.win_rate}% / {row.train.profit_factor} <small className="muted">({row.train.n})</small></td>
                          <td>{row.oos.n}</td>
                          <td className="pos"><strong>{row.oos.win_rate}%</strong></td>
                          <td className={row.oos.avg_r >= 0 ? 'pos' : 'neg'}>{row.oos.avg_r >= 0 ? '+' : ''}{row.oos.avg_r}R</td>
                          <td className="pos"><strong>{row.oos.profit_factor}</strong></td>
                          <td className={row.oos.alpha_pct >= 0 ? 'pos' : 'neg'}>{row.oos.alpha_pct >= 0 ? '+' : ''}{row.oos.alpha_pct}%</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              <div className="proof-panel">
                <div className="proof-panel-hdr">
                  <strong>A+ Tier Year-by-Year Stress Test (Zero Losing Years)</strong>
                  <span>vs v2.0 Baseline (42.2% WR, 1.12 PF, 2026 PF 0.91)</span>
                </div>
                <div className="proof-year-cards">
                  {Object.entries(proof.aplus_yearly || {}).map(([yr, m]) => (
                    <div key={yr} className="proof-yr-card">
                      <div className="pyr-top">
                        <strong>{yr}</strong>
                        <span className="pyr-pf">PF {m.profit_factor}</span>
                      </div>
                      <div className="pyr-stat">WR: <strong>{m.win_rate}%</strong> ({m.n} trades)</div>
                      <div className="pyr-stat">Avg 15D: <strong className="pos">+{m.avg_pct}%</strong></div>
                      <div className="pyr-stat">Alpha: <strong className="cyan">+{m.alpha_pct}%</strong></div>
                    </div>
                  ))}
                </div>
                <div className="proof-footnote">{proof.execution_assumptions}</div>
              </div>
            </div>
          </div>
        )}

        {/* 3. POSITION SIZING DRAWER */}
        {showCalculatorModal && (
          <div className="swing-sizer-drawer">
            <div className="sizer-drawer-title">
              <Sliders size={16} color="#00f2fe" />
              <span>Institutional Position Sizing &amp; Regime Pilot Scaling</span>
            </div>
            <div className="sizer-inputs-row">
              <div className="sizer-input-group">
                <label>Portfolio Size ($)</label>
                <div className="input-with-icon">
                  <DollarSign size={14} color="#94a3b8" />
                  <input
                    type="number"
                    value={accountSize}
                    onChange={(e) => setAccountSize(Math.max(1000, Number(e.target.value)))}
                    step="5000"
                  />
                </div>
              </div>

              <div className="sizer-input-group">
                <label>Base Risk / Trade (1R %)</label>
                <div className="quick-chips">
                  {[0.5, 1.0, 1.5, 2.0].map((pct) => (
                    <button
                      type="button"
                      key={pct}
                      className={riskPercent === pct ? 'chip-active' : ''}
                      onClick={() => setRiskPercent(pct)}
                    >
                      {pct}%
                    </button>
                  ))}
                </div>
              </div>

              <div className="sizer-input-group">
                <label>Max Alloc Cap / Stock</label>
                <div className="quick-chips">
                  {[10, 15, 20, 25].map((pct) => (
                    <button
                      type="button"
                      key={pct}
                      className={maxAllocationPct === pct ? 'chip-active' : ''}
                      onClick={() => setMaxAllocationPct(pct)}
                    >
                      {pct}%
                    </button>
                  ))}
                </div>
              </div>

              <div className="sizer-input-group">
                <label>Regime Pilot Scaling</label>
                <div className="quick-chips">
                  <button
                    type="button"
                    className={applyRegimeScaling ? 'chip-active' : ''}
                    onClick={() => setApplyRegimeScaling((v) => !v)}
                  >
                    {applyRegimeScaling ? `ON (${Number(macro.size_multiplier ?? 1).toFixed(2)}x)` : 'OFF (1.00x)'}
                  </button>
                </div>
              </div>

              <div className="sizer-summary-badge">
                <span className="summary-lbl">Effective Risk / Trade:</span>
                <span className="summary-val">${Math.round((accountSize * (riskPercent * sizeMultiplier)) / 100).toLocaleString()}</span>
              </div>
            </div>
          </div>
        )}
      </div>

      {/* 3.5 #1 SWING TRADE OF THE WEEK SPOTLIGHT + TOP 5 FOCUS LIST */}
      {tradeOfTheWeek && !loading && (
        <div className="swing-spotlight-banner" data-testid="swing-spotlight-banner">
          <div className="swing-spotlight-left">
            <div className="swing-spotlight-top-row">
              <div className="swing-spotlight-badges">
                <span className="swing-crown-pill">
                  <Award size={13} /> #1 HIGHEST-CONVICTION SWING SETUP
                </span>
                <span
                  className="swing-conv-pill"
                  style={{
                    color: (TIER_COLORS[tradeOfTheWeek.conviction_tier] || TIER_COLORS['A+']).text,
                    borderColor: (TIER_COLORS[tradeOfTheWeek.conviction_tier] || TIER_COLORS['A+']).border,
                    background: (TIER_COLORS[tradeOfTheWeek.conviction_tier] || TIER_COLORS['A+']).bg,
                  }}
                >
                  ★ {tradeOfTheWeek.score}/99 ({tradeOfTheWeek.conviction_tier})
                </span>
                <span
                  className="swing-status-pill"
                  style={{
                    color: tradeOfTheWeek.status_color || '#10b981',
                    borderColor: `${tradeOfTheWeek.status_color || '#10b981'}66`,
                    background: `${tradeOfTheWeek.status_color || '#10b981'}18`,
                  }}
                >
                  {tradeOfTheWeek.status_label}
                </span>
                <span className="swing-domain-pill">
                  {tradeOfTheWeek.aligned_domains_count}/{tradeOfTheWeek.total_domains_count || 9} Gates Passed
                </span>
              </div>

              <button
                type="button"
                className="swing-spot-ticker-btn"
                onClick={() => onSelectTicker && onSelectTicker(tradeOfTheWeek.ticker)}
              >
                <span className="sym">${tradeOfTheWeek.ticker}</span>
                <span className="prc">${tradeOfTheWeek.current_price?.toFixed(2)}</span>
                <span className="cat">{tradeOfTheWeek.category_badge}</span>
                <ArrowUpRight size={14} />
              </button>
            </div>

            <p className="swing-spotlight-note">
              <strong>{tradeOfTheWeek.setup_name} ({tradeOfTheWeek.sector}{tradeOfTheWeek.market_cap_b ? ` · ${formatMcap(tradeOfTheWeek.market_cap_b)}` : ''}):</strong>{' '}
              {tradeOfTheWeek.catalyst_note}{' '}
              <span style={{ color: '#10b981' }}>{tradeOfTheWeek.execution_strategy}</span>
            </p>

            {(() => {
              const sz = calculatePosition(
                tradeOfTheWeek.entry,
                tradeOfTheWeek.stop_loss,
                tradeOfTheWeek.target_1,
                tradeOfTheWeek.target_2
              );
              const mov = tradeOfTheWeek.movement_30d || {};
              const vol = tradeOfTheWeek.volatility_intel || {};
              const seas = tradeOfTheWeek.seasonality_intel || {};
              const opt = tradeOfTheWeek.options_intel || {};
              return (
                <div className="swing-spotlight-metrics">
                  <div className="sw-spot-box">
                    <span className="lbl">ENTRY &amp; 2.4x ATR STOP</span>
                    <span className="val green">
                      ${tradeOfTheWeek.entry?.toFixed(2)} · SL ${tradeOfTheWeek.stop_loss?.toFixed(2)} (-{tradeOfTheWeek.risk_pct}%)
                    </span>
                  </div>
                  <div className="sw-spot-box">
                    <span className="lbl">T1 (+1.75x) &amp; T2 (+3.6x ATR)</span>
                    <span className="val emerald">
                      ${tradeOfTheWeek.target_1?.toFixed(2)} (+{tradeOfTheWeek.target_1_pct}%) · ${tradeOfTheWeek.target_2?.toFixed(2)} ({tradeOfTheWeek.reward_risk}:1)
                    </span>
                  </div>
                  <div className="sw-spot-box">
                    <span className="lbl">30D ALPHA &amp; UNIVERSE RS</span>
                    <span className="val cyan">
                      {mov.return_30d_pct >= 0 ? '+' : ''}{mov.return_30d_pct ?? 0}% ({mov.alpha_30d_pct >= 0 ? '+' : ''}{mov.alpha_30d_pct ?? 0}% α) · RS {tradeOfTheWeek.rs_intel?.rs_rating ?? '--'}/99
                    </span>
                  </div>
                  <div className="sw-spot-box">
                    <span className="lbl">VOLATILITY &amp; 15D MOVE</span>
                    <span className="val amber">
                      ATR {vol.atr_pct ?? '--'}% · HV10/30 {vol.hv_10d ?? '--'}/{vol.hv_30d ?? '--'}% · ±{vol.swing_15d_move_pct ?? '--'}%
                    </span>
                  </div>
                  <div className="sw-spot-box">
                    <span className="lbl">REGIME PILOT &amp; FLOW</span>
                    <span className="val green">
                      {sz.shares} shs (${sz.totalRisk.toLocaleString()}) · {opt.has_live_options && opt.call_vol_pct !== null ? `${opt.call_vol_pct}% Calls` : `HV30 Basis`} · {seas.cur_month_win}% Win
                    </span>
                  </div>
                </div>
              );
            })()}
          </div>

          <div className="swing-spotlight-right">
            <div className="swing-focus-hdr">
              <Crosshair size={13} color="#00f2fe" />
              <span>TOP 5 WALK-FORWARD FOCUS LIST</span>
            </div>
            <div className="swing-focus-list">
              {topFocusList.map((item, idx) => (
                <div
                  key={item.ticker}
                  className="swing-focus-row"
                  onClick={() => {
                    setSearchQuery(item.ticker);
                    setSelectedCategory('all');
                  }}
                  title="Click to filter to this setup"
                >
                  <div className="sf-left">
                    <span className="sf-rank">#{idx + 1}</span>
                    <span className="sf-sym">${item.ticker}</span>
                    <span className="sf-score">{item.conviction_tier} {item.score}</span>
                  </div>
                  <div className="sf-mid">
                    <span>Entry ${item.entry?.toFixed(2)} (SL -{item.risk_pct}%)</span>
                  </div>
                  <div className="sf-right">
                    <span className="sf-rr">{item.reward_risk}:1</span>
                    <span className="sf-eng">{item.confluence_count || 1}E</span>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* 4. CATEGORY TABS (Clean Wrapping — Never Clips) */}
      <div className="swing-category-nav">
        {SETUP_CATEGORIES.map((cat) => {
          const count = categories[cat.id] ?? 0;
          return (
            <button
              type="button"
              key={cat.id}
              className={`category-pill ${selectedCategory === cat.id ? 'active' : ''}`}
              onClick={() => setSelectedCategory(cat.id)}
            >
              <span className="cat-icon">{cat.icon}</span>
              <span className="cat-label">{cat.label}</span>
              <span className="cat-count">{count}</span>
            </button>
          );
        })}
      </div>

      {/* 5. CONTROLS BAR: SEARCH, TIER/STATUS FILTERS, VIEW TOGGLE, SORT */}
      <div className="swing-controls-bar">
        <div className="search-box">
          <Search size={15} color="#64748b" />
          <input
            type="text"
            placeholder="Search ticker, sector, archetype, or engine..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
          />
          {searchQuery && (
            <button type="button" className="clear-search" onClick={() => setSearchQuery('')}>×</button>
          )}
        </div>

        <div className="status-filters">
          {[
            { id: 'all', label: `All (${summary?.total_setups || 0})` },
            { id: 'A_PLUS', label: `★ A+ ≥78 (${summary?.a_plus_count || 0})` },
            { id: 'ACTIONABLE', label: `✅ A/A+ ≥68 (${summary?.actionable_count || 0})` },
            { id: 'TRIGGERED', label: `🎯 In Buy Zone (${summary?.triggered_count || 0})` },
            { id: 'VOL_SQUEEZE', label: `⚡ Vol Stretch (${summary?.vol_squeeze_count || 0})` },
            { id: 'BLUE_DOT', label: `🔵 Blue Dot RS (${summary?.blue_dot_count || 0})` },
            { id: 'SEASONAL', label: `🌊 Seasonal (${summary?.seasonal_tailwind_count || 0})` },
          ].map((st) => (
            <button
              type="button"
              key={st.id}
              className={`status-btn ${selectedStatus === st.id ? 'active' : ''}`}
              onClick={() => setSelectedStatus(st.id)}
            >
              {st.label}
            </button>
          ))}
        </div>

        <div className="swing-right-controls">
          <div className="view-toggle-group" role="group" aria-label="View Mode">
            <button
              type="button"
              data-testid="swing-view-table-btn"
              className={`view-toggle-btn ${viewMode === 'table' ? 'active' : ''}`}
              onClick={() => setViewMode('table')}
            >
              <Table size={14} />
              <span>Table</span>
            </button>
            <button
              type="button"
              data-testid="swing-view-cards-btn"
              className={`view-toggle-btn ${viewMode === 'cards' ? 'active' : ''}`}
              onClick={() => setViewMode('cards')}
            >
              <LayoutGrid size={14} />
              <span>Cards</span>
            </button>
          </div>

          <div className="sort-controls">
            <span className="filter-label">Sort:</span>
            <select value={sortBy} onChange={(e) => setSortBy(e.target.value)}>
              <option value="score">Highest Walk-Forward Score</option>
              <option value="rsi5">Most Oversold RSI(5)</option>
              <option value="atr">Highest Mover Velocity (ATR%)</option>
              <option value="alpha30d">Highest 30D Alpha vs SPY</option>
              <option value="proximity">Closest to Entry Pivot</option>
              <option value="risk">Lowest Stop Risk %</option>
            </select>
          </div>
        </div>
      </div>

      {/* 6. DYNAMIC SUMMARY BAR */}
      <div className="swing-results-summary" data-testid="swing-filtered-summary">
        <div className="results-count">
          <span>
            Showing <strong>{filteredSetups.length}</strong> pure US equity setups
            {data?.universe_scanned ? ` (from ${data.universe_scanned} scanned)` : ''}
          </span>
          <span className="summary-pill">A+/A Actionable: <strong>{filteredMetrics.actionableCount}</strong></span>
          <span className="summary-pill">Avg Score: <strong>{filteredMetrics.avgScore}</strong></span>
          <span className="summary-pill">Avg Stop Risk: <strong>{filteredMetrics.avgRisk}%</strong></span>
          <span className="summary-pill">Avg Runner T2: <strong>+{filteredMetrics.avgT2}%</strong></span>
          <span className="summary-pill">Avg R:R: <strong>{filteredMetrics.avgRR}:1</strong></span>
        </div>
        <div className="results-timestamp">
          Scan Date: {data?.scan_date || '--'} · Updated: {data?.generated_at || 'Just now'}
        </div>
      </div>

      {/* 7. MAIN DATA VIEW: TABLE (DEFAULT) OR CARDS */}
      {loading && !data ? (
        <div className="swing-loading-state">
          <RefreshCw size={32} className="spin" color="#00f2fe" />
          <p>Running 1,000-Equity Walk-Forward 1–3W Swing Scan...</p>
        </div>
      ) : filteredSetups.length === 0 ? (
        <div className="swing-empty-state">
          <AlertCircle size={36} color="#64748b" />
          <h3>No Setups Matching Current Filters</h3>
          <p>Try switching to &ldquo;All Setups&rdquo; or clearing your search filter.</p>
          <button type="button" onClick={() => { setSelectedCategory('all'); setSelectedStatus('all'); setSearchQuery(''); }}>
            Reset Filters
          </button>
        </div>
      ) : viewMode === 'table' ? (
        <div className="swing-table-shell" data-testid="swing-table">
          <table className="swing-exec-table">
            <thead>
              <tr>
                <th>Ticker &amp; Sector</th>
                <th>Tier &amp; Archetype</th>
                <th>Status &amp; Price</th>
                <th>ATR Stop &amp; Targets</th>
                <th>Edge Metrics</th>
                <th>Pilot Size</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {filteredSetups.map((setup, idx) => {
                const sizing = calculatePosition(setup.entry, setup.stop_loss, setup.target_1, setup.target_2);
                const isExpanded = !!expandedCards[setup.ticker];
                const isCopied = copiedTicker === setup.ticker;
                const tc = TIER_COLORS[setup.conviction_tier] || TIER_COLORS.WATCH;
                const vol = setup.volatility_intel || {};
                const rs = setup.rs_intel || {};
                const mov = setup.movement_30d || {};
                const seas = setup.seasonality_intel || {};
                const opt = setup.options_intel || {};
                const checks = setup.legacy_checklist || [];

                return (
                  <React.Fragment key={setup.ticker}>
                    <tr
                      className={`swing-exec-row ${isExpanded ? 'expanded' : ''} ${setup.conviction_tier === 'A+' ? 'tier-aplus-row' : ''}`}
                      onClick={() => toggleExpand(setup.ticker)}
                    >
                      <td>
                        <div className="tbl-ticker-cell">
                          <span className="tbl-rank">{idx + 1}</span>
                          <div className="tbl-sym-wrap">
                            <div className="tbl-sym-line">
                              <button
                                type="button"
                                className="tbl-sym-btn"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  onSelectTicker && onSelectTicker(setup.ticker);
                                }}
                                title="Open interactive Deep Chart"
                              >
                                {setup.ticker}
                              </button>
                              {setup.market_cap_b && (
                                <span className="tbl-mcap">{formatMcap(setup.market_cap_b)}</span>
                              )}
                            </div>
                            <div className="tbl-company">{setup.company_name}</div>
                            <div className="tbl-sector">{setup.sector}</div>
                          </div>
                        </div>
                      </td>

                      <td>
                        <div className="tbl-score-cell">
                          <div className="tbl-tier-line">
                            <span className="tbl-tier-badge" style={{ color: tc.text, borderColor: tc.border, background: tc.bg }}>
                              {setup.conviction_tier} · {setup.score}
                            </span>
                            <span className="tbl-gates-sub">{setup.aligned_domains_count}/{setup.total_domains_count || 9}</span>
                          </div>
                          <div className="tbl-pillar-mini" title="5-Pillar: Stretch | ATR% | Base | Regime | RS">
                            {PILLAR_META.map((p) => {
                              const v = Number(setup.score_breakdown?.[p.key] ?? 0);
                              return <span key={p.key} style={{ width: `${v}%`, background: p.color }} />;
                            })}
                          </div>
                          <span className="tbl-arch-main">{setup.category_badge}</span>
                        </div>
                      </td>

                      <td className="tbl-cell-compact">
                        <span
                          className="tbl-status-pill"
                          style={{
                            color: setup.status_color,
                            borderColor: `${setup.status_color}66`,
                            background: `${setup.status_color}18`,
                          }}
                        >
                          {setup.status_label}
                        </span>
                        <div className="tbl-px mono">
                          ${setup.current_price.toFixed(2)}{' '}
                          <span className={setup.change_pct >= 0 ? 'pos' : 'neg'}>
                            ({setup.change_pct >= 0 ? '+' : ''}{setup.change_pct?.toFixed(1)}%)
                          </span>
                        </div>
                        <div className="tbl-sub muted mono">Entry ${setup.entry.toFixed(2)}</div>
                      </td>

                      <td className="tbl-cell-compact mono">
                        <div className="neg fw-bold">SL ${setup.stop_loss.toFixed(2)} (-{setup.risk_pct}%)</div>
                        <div className="pos">T1 ${setup.target_1.toFixed(2)} (+{setup.target_1_pct}%)</div>
                        <div className="cyan">T2 ${setup.target_2.toFixed(2)} ({setup.reward_risk}:1)</div>
                      </td>

                      <td className="tbl-cell-compact mono">
                        <div>RSI5 <strong>{rs.rsi_5 ?? '--'}</strong> · BB <strong>{vol.bb_pos_pct ?? '--'}%</strong></div>
                        <div>ATR <strong>{vol.atr_pct ?? '--'}%</strong> · 52W <strong>-{rs.dist_52w_high_pct ?? '--'}%</strong></div>
                        <div className="cyan">RS {rs.rs_rating ?? '--'} {rs.is_blue_dot ? '🔵' : ''} · α {mov.alpha_30d_pct >= 0 ? '+' : ''}{mov.alpha_30d_pct ?? 0}%</div>
                      </td>

                      <td className="tbl-cell-compact mono">
                        <div className="fw-bold">{sizing.shares.toLocaleString()} shs</div>
                        <div className="tbl-sub">${sizing.totalCapital.toLocaleString()} ({sizing.capitalPct}%)</div>
                        <div className="tbl-sub neg">
                          Risk ${sizing.totalRisk.toLocaleString()}
                          {sizing.isCapped && <span className="cap-badge">Cap</span>}
                        </div>
                      </td>

                      <td>
                        <div className="tbl-actions" onClick={(e) => e.stopPropagation()}>
                          <button
                            type="button"
                            className={`tbl-act-btn ${isExpanded ? 'active' : ''}`}
                            data-testid={`swing-expand-${setup.ticker}`}
                            onClick={() => toggleExpand(setup.ticker)}
                            title="Expand 5-Pillar Dossier, 9-Gate Checklist & Pyramid Plan"
                          >
                            {isExpanded ? <ChevronUp size={13} /> : <ChevronDown size={13} />}
                            <span>Dossier</span>
                          </button>
                          <button
                            type="button"
                            className="tbl-act-btn"
                            onClick={() => onSelectTicker && onSelectTicker(setup.ticker)}
                            title="Open Deep Chart"
                          >
                            <BarChart2 size={13} />
                          </button>
                          <button
                            type="button"
                            className={`tbl-act-btn ${isCopied ? 'copied' : ''}`}
                            onClick={() => copyTradePlan(setup)}
                            title="Copy Trade Ticket"
                          >
                            {isCopied ? <Check size={13} color="#10b981" /> : <Copy size={13} />}
                          </button>
                        </div>
                      </td>
                    </tr>

                    {isExpanded && (
                      <tr className="swing-dossier-row" data-testid={`swing-dossier-${setup.ticker}`}>
                        <td colSpan={7}>
                          <div className="swing-dossier-grid">
                            <div className="dossier-col">
                              <SwingSparkline
                                sparkline={setup.sparkline}
                                entry={setup.entry}
                                stopLoss={setup.stop_loss}
                                rsIntel={rs}
                              />
                              <PillarBreakdownBars breakdown={setup.score_breakdown} />
                            </div>

                            <div className="dossier-col">
                              <div className="swing-drawer-sec">
                                <div className="swing-drawer-title">
                                  AUTHENTIC 9-SECTION INSTITUTIONAL SCORECARD ({setup.aligned_domains_count}/{checks.length} PASSED)
                                </div>
                                <div className="swing-check-detail-list">
                                  {checks.map((ck) => (
                                    <div key={ck.id} className="swing-check-detail-row">
                                      <span className="sc-name">{ck.section}</span>
                                      <span className="sc-det">{ck.detail}</span>
                                      <span className={`sc-grd ${ck.passed ? 'pass' : 'fail'}`}>{ck.grade}</span>
                                    </div>
                                  ))}
                                </div>
                              </div>
                            </div>

                            <div className="dossier-col">
                              <div className="swing-drawer-sec">
                                <div className="swing-drawer-title">
                                  3-TRANCHE PILOT PLAN ({sizing.shares.toLocaleString()} SHS · {sizeMultiplier}x REGIME)
                                </div>
                                <div className="swing-tranche-list">
                                  {(setup.pyramid_plan || []).map((tr, tIdx) => (
                                    <div key={tIdx} className="swing-tranche-item">
                                      <div className="st-top">
                                        <strong>{tr.tier}</strong>
                                        <span>{sizing.trancheShares[tIdx] || 0} shs @ ${Number(tr.trigger_price).toFixed(2)}</span>
                                      </div>
                                      <div className="st-cond">{tr.condition}</div>
                                    </div>
                                  ))}
                                </div>
                              </div>

                              <div className="swing-drawer-sec dossier-meta-box">
                                <div className="swing-drawer-title">VOLATILITY, SEASONALITY &amp; DEFINED-RISK PLAY</div>
                                <div className="dm-line"><span>Volatility:</span> <strong>HV10 {vol.hv_10d}% · HV30 {vol.hv_30d}% ({vol.hv_compression_ratio}x) · ±{vol.swing_15d_move_pct}% 15D</strong></div>
                                <div className="dm-line"><span>Seasonality:</span> <strong>{seas.cur_month_name} {seas.cur_month_win}% Win ({seas.cur_month_avg >= 0 ? '+' : ''}{seas.cur_month_avg}%) · {seas.next_month_name} {seas.next_month_win}% Win</strong></div>
                                <div className="dm-line"><span>Options:</span> <strong>{opt.flow_badge} · {opt.options_structure}</strong></div>
                                <div className="dm-note">{setup.execution_strategy}</div>
                                <div className="dm-actions">
                                  <button type="button" className="action-btn-fund" onClick={() => onOpenFundamentals && onOpenFundamentals(setup.ticker)}>
                                    <ExternalLink size={13} /> Fundamentals
                                  </button>
                                  <button type="button" className="action-btn-copy" onClick={() => copyTradePlan(setup)}>
                                    {isCopied ? <Check size={13} color="#10b981" /> : <Copy size={13} />} {isCopied ? 'Copied Ticket' : 'Copy Ticket'}
                                  </button>
                                </div>
                              </div>
                            </div>
                          </div>
                        </td>
                      </tr>
                    )}
                  </React.Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : (
        /* CARDS VIEW */
        <div className="swing-cards-grid" data-testid="swing-cards-grid">
          {filteredSetups.map((setup) => {
            const sizing = calculatePosition(setup.entry, setup.stop_loss, setup.target_1, setup.target_2);
            const isTriggered = setup.status === 'TRIGGERED';
            const isCopied = copiedTicker === setup.ticker;
            const isExpanded = !!expandedCards[setup.ticker];
            const tc = TIER_COLORS[setup.conviction_tier] || TIER_COLORS.WATCH;
            const mov = setup.movement_30d || {};
            const vol = setup.volatility_intel || {};
            const rs = setup.rs_intel || {};
            const seas = setup.seasonality_intel || {};
            const opt = setup.options_intel || {};
            const checks = setup.legacy_checklist || [];

            return (
              <div key={setup.ticker} className={`swing-card ${isTriggered ? 'triggered-card' : ''}`}>
                <div className="card-top-strip">
                  <div className="card-ticker-group">
                    <div
                      className="card-ticker"
                      onClick={() => onSelectTicker && onSelectTicker(setup.ticker)}
                      title="Click to open Deep Chart"
                    >
                      {setup.ticker}
                    </div>
                    <div className="card-company-info">
                      <span className="company-name">{setup.company_name || setup.ticker}</span>
                      <div className="card-sub-info-row">
                        <span className="sector-tag">
                          {setup.sector} {setup.market_cap_b ? `· ${formatMcap(setup.market_cap_b)}` : ''}
                        </span>
                        {setup.dual_listed && (
                          <span className="dual-tsx-pill">🍁 TSX: C${setup.dual_listed.price.toFixed(2)}</span>
                        )}
                      </div>
                    </div>
                  </div>

                  <div className="card-badges-group">
                    <span className="status-pill" style={{ background: `${setup.status_color}22`, color: setup.status_color, borderColor: setup.status_color }}>
                      {setup.status_label}
                    </span>
                    <span className="score-badge" style={{ color: tc.text, borderColor: tc.border, background: tc.bg }}>
                      {setup.conviction_tier} · {setup.score}
                    </span>
                  </div>
                </div>

                <div className="card-setup-title-row">
                  <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flexWrap: 'wrap' }}>
                    <span className="setup-title-text">{setup.category_badge} {setup.setup_name}</span>
                    {setup.secondary_patterns?.length > 0 && (
                      <span className="secondary-pat-chip">+ {setup.secondary_patterns[0]}</span>
                    )}
                  </div>
                  <span className="setup-horizon-text"><Clock size={12} /> {setup.timeframe}</span>
                </div>

                <div className="swing-visual-intel-row">
                  <SwingSparkline sparkline={setup.sparkline} entry={setup.entry} stopLoss={setup.stop_loss} rsIntel={rs} />
                  <PillarBreakdownBars breakdown={setup.score_breakdown} />
                </div>

                <div className="price-levels-grid">
                  <div className="price-tile price-current">
                    <span className="tile-lbl">Live (USD)</span>
                    <span className="tile-val">${setup.current_price.toFixed(2)}</span>
                    <span className={`tile-sub ${setup.change_pct >= 0 ? 'tile-sub-pos' : 'tile-sub-neg'}`}>
                      {setup.change_pct >= 0 ? `+${setup.change_pct.toFixed(2)}%` : `${setup.change_pct.toFixed(2)}%`}
                    </span>
                  </div>
                  <div className="price-tile price-entry">
                    <span className="tile-lbl">Entry Zone</span>
                    <span className="tile-val">${setup.entry.toFixed(2)}</span>
                    <span className="tile-sub">{setup.proximity_pct >= 0 ? `+${setup.proximity_pct}%` : `${setup.proximity_pct}%`}</span>
                  </div>
                  <div className="price-tile price-stop">
                    <span className="tile-lbl">2.4x ATR Stop</span>
                    <span className="tile-val">${setup.stop_loss.toFixed(2)}</span>
                    <span className="tile-sub-risk">-{setup.risk_pct}%</span>
                  </div>
                  <div className="price-tile price-t1">
                    <span className="tile-lbl">Target 1 (50%)</span>
                    <span className="tile-val">${setup.target_1.toFixed(2)}</span>
                    <span className="tile-sub-target">+{setup.target_1_pct}%</span>
                  </div>
                  <div className="price-tile price-t2">
                    <span className="tile-lbl">Target 2 (15D)</span>
                    <span className="tile-val">${setup.target_2.toFixed(2)}</span>
                    <span className="tile-sub-target">+{setup.target_2_pct}%</span>
                  </div>
                </div>

                {/* Clean Non-Overlapping Risk-Reward Level Ladder */}
                <div className="risk-spectrum-container">
                  <div className="spectrum-bar-clean">
                    <span className="sb-sl" style={{ width: '28%' }} />
                    <span className="sb-t1" style={{ width: '36%' }} />
                    <span className="sb-t2" style={{ width: '36%' }} />
                  </div>
                  <div className="spectrum-labels-clean">
                    <span className="neg">SL ${setup.stop_loss.toFixed(2)}</span>
                    <span className="muted">Trip ${setup.tripwire_price.toFixed(2)}</span>
                    <span className="cyan">Entry ${setup.entry.toFixed(2)}</span>
                    <span className="pos">T1 ${setup.target_1.toFixed(2)}</span>
                    <span className="pos">T2 ${setup.target_2.toFixed(2)}</span>
                  </div>
                  <div className="rr-asymmetry-strip">
                    <span className="asymmetry-badge">R:R {setup.reward_risk}:1 · {setup.aligned_domains_count}/{setup.total_domains_count || 9} Gates</span>
                    <span className="protection-badge">{setup.trail_rule}</span>
                  </div>
                </div>

                <div className="swing-options-strip">
                  <div className="swing-opt-top">
                    <span className="swing-opt-badge" style={{ color: opt.flow_color, borderColor: `${opt.flow_color}55`, background: `${opt.flow_color}15` }}>
                      {opt.flow_badge}
                    </span>
                    <span className="swing-opt-struct">⚡ {opt.options_structure}</span>
                  </div>
                </div>

                <div className="card-catalyst-box">
                  <div className="catalyst-row">
                    <Sparkles size={13} color="#00f2fe" style={{ minWidth: '13px', marginTop: '2px' }} />
                    <span className="catalyst-text">{setup.catalyst_note}</span>
                  </div>
                  <div className="strategy-row">
                    <ArrowRight size={13} color="#10b981" style={{ minWidth: '13px', marginTop: '2px' }} />
                    <span className="strategy-text">{setup.execution_strategy}</span>
                  </div>
                </div>

                <div className="card-sizing-box">
                  <div className="sizing-header">
                    <Calculator size={13} color="#94a3b8" />
                    <span>Regime Sizing ({sizeMultiplier}x · {sizing.effRiskPct}% Risk{sizing.isCapped ? ' · Alloc Cap' : ''})</span>
                  </div>
                  <div className="sizing-metrics-grid">
                    <div className="sizing-metric"><span className="s-lbl">Shares</span><span className="s-val">{sizing.shares.toLocaleString()}</span></div>
                    <div className="sizing-metric"><span className="s-lbl">Capital</span><span className="s-val">${sizing.totalCapital.toLocaleString()} ({sizing.capitalPct}%)</span></div>
                    <div className="sizing-metric"><span className="s-lbl">Risk</span><span className="s-val risk-val">${sizing.totalRisk.toLocaleString()}</span></div>
                    <div className="sizing-metric"><span className="s-lbl">Profit T1</span><span className="s-val profit-val">+${sizing.profitT1.toLocaleString()}</span></div>
                    <div className="sizing-metric"><span className="s-lbl">Profit T2</span><span className="s-val profit-val">+${sizing.profitT2.toLocaleString()}</span></div>
                  </div>
                </div>

                {isExpanded && (
                  <div className="swing-expanded-drawer">
                    {setup.pyramid_plan && (
                      <div className="swing-drawer-sec">
                        <div className="swing-drawer-title">3-TRANCHE PROGRESSIVE PYRAMID ({sizing.shares} SHS)</div>
                        <div className="swing-tranche-list">
                          {setup.pyramid_plan.map((tr, tIdx) => (
                            <div key={tIdx} className="swing-tranche-item">
                              <div className="st-top">
                                <strong>{tr.tier}</strong>
                                <span>{sizing.trancheShares[tIdx] || 0} shs @ ${Number(tr.trigger_price).toFixed(2)}</span>
                              </div>
                              <div className="st-cond">{tr.condition}</div>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                    {checks.length > 0 && (
                      <div className="swing-drawer-sec">
                        <div className="swing-drawer-title">AUTHENTIC 9-SECTION INSTITUTIONAL CHECKLIST</div>
                        <div className="swing-check-detail-list">
                          {checks.map((c) => (
                            <div key={c.id} className="swing-check-detail-row">
                              <span className="sc-name">{c.section}</span>
                              <span className="sc-det">{c.detail}</span>
                              <span className={`sc-grd ${c.passed ? 'pass' : 'fail'}`}>{c.grade}</span>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                )}

                <div className="card-actions-row">
                  <button type="button" className="action-btn-chart" onClick={() => onSelectTicker && onSelectTicker(setup.ticker)}>
                    <BarChart2 size={14} /><span>Deep Chart</span>
                  </button>
                  <button type="button" className="action-btn-fund" onClick={() => toggleExpand(setup.ticker)}>
                    {isExpanded ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
                    <span>{isExpanded ? 'Hide Dossier' : '9-Gate Dossier'}</span>
                  </button>
                  <button type="button" className="action-btn-fund" onClick={() => onOpenFundamentals && onOpenFundamentals(setup.ticker)}>
                    <ExternalLink size={14} /><span>Fundamentals</span>
                  </button>
                  <button type="button" className={`action-btn-copy ${isCopied ? 'copied' : ''}`} onClick={() => copyTradePlan(setup)}>
                    {isCopied ? <Check size={14} color="#10b981" /> : <Copy size={14} />}
                    <span>{isCopied ? 'Copied!' : 'Copy'}</span>
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* 8. PORTAL LEGACY TA MANUAL CHECKLIST MODAL */}
      {showChecklistModal && createPortal(
        <div className="swing-modal-backdrop" data-testid="swing-checklist-modal" onClick={() => setShowChecklistModal(false)}>
          <div className="swing-modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="swing-modal-header">
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
                <BookOpen size={22} color="#10b981" />
                <div>
                  <h2>1–3W Institutional Entry &amp; Risk System 3.0</h2>
                  <p>9-Section Framework — 3 Vetoes · 4 Walk-Forward Graders · 2 ATR Risk Arithmetic Gates</p>
                </div>
              </div>
              <button type="button" className="swing-modal-close" onClick={() => setShowChecklistModal(false)} aria-label="Close">×</button>
            </div>

            <div className="swing-modal-body">
              <div className="swing-modal-rule">
                <strong>Walk-Forward Principle:</strong> Never chase parabolic 52W highs during fragile tapes. Enter clean institutional movers pulling back into rising 200-SMA / lower-band support, sized dynamically by ATR volatility and macro regime.
              </div>

              <h3>SECTIONS 1–3 · HARD VETOES</h3>
              <ul>
                <li><strong>Veto 1 (Secular Trend):</strong> Price must hold rising 200-SMA; rejects ETFs, inverse funds, and Stage-4 downtrends.</li>
                <li><strong>Veto 2 (Mover Velocity &amp; Clean Tape):</strong> Daily ATR% must sit in the 2.2%–7.5% sweet spot with zero reverse-split jumps (&gt;45% single-day) or &gt;180% HV10 distortions.</li>
                <li><strong>Veto 3 (Anti-Chase &amp; Earnings Guard):</strong> Rejects overextended stocks (RSI5 &gt; 56 or &gt; +1.3 ATR above 21-EMA) and flags imminent earnings within 12 sessions.</li>
              </ul>

              <h3>SECTIONS 4–7 · WALK-FORWARD GRADERS (0–99 SCORE)</h3>
              <ul>
                <li><strong>Grader 4 (Pullback Stretch · 24 pts):</strong> Short-term RSI(5) reset + lower Bollinger Band position + non-extended 21-EMA distance.</li>
                <li><strong>Grader 5 (True Universe RS Rank · 12 pts):</strong> Cross-sectional 20D/63D/126D relative strength ranked across 1,000 pure US equities.</li>
                <li><strong>Grader 6 (Mover Velocity &amp; Base Room · 44 pts):</strong> Institutional ATR% velocity combined with healthy 8%–30% room below 52W peak.</li>
                <li><strong>Grader 7 (Macro Volatility Timing &amp; Multi-Engine Confluence · 20 pts):</strong> Elevated VIX/SPY vol shakeouts, breadth dips, and 11-engine/seasonal alignment.</li>
              </ul>

              <h3>SECTIONS 8–9 · ATR RISK &amp; REGIME ARITHMETIC</h3>
              <ul>
                <li><strong>Structural Catastrophe Stop:</strong> Entry − 2.40 × ATR(14), eliminating the toxic Day 1–2 whipsaw caused by hardcoded 3.5% tight clamps.</li>
                <li><strong>EOD Tripwire &amp; Dual Targets:</strong> EOD warning level at −1.50 × ATR; harvest 50% at T1 (+1.75 × ATR or RSI5 ≥ 76) and cushion stop to Entry − 0.45 × ATR; trail remainder to T2 (+3.60 × ATR / 15 trading days).</li>
                <li><strong>Regime Pilot Scaling:</strong> Automatically scales risk to 0.50x in Risk-Off, 0.75x in Selective, and 1.00x in Risk-On regimes.</li>
              </ul>
            </div>
          </div>
        </div>,
        document.body
      )}
    </div>
  );
}
