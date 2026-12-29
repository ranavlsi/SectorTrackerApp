import React, { useState, useEffect, useMemo } from 'react';
import {
  ScatterChart, Scatter, XAxis, YAxis, CartesianGrid, Tooltip,
  ResponsiveContainer, ReferenceLine, ReferenceArea, Cell, LabelList
} from 'recharts';
import {
  TrendingUp, TrendingDown, AlertCircle, Activity, ActivitySquare,
  Compass, Zap, List, Layers, ShieldAlert, ShieldCheck, Search, BarChart2,
  Play, Pause, RefreshCw, Info, Download, Maximize2, Minimize2, Crosshair
} from 'lucide-react';
import SectorFlowTopBottomPredictor from './SectorFlowTopBottomPredictor';
import TerminalInfoGuide, { RRG_DASHBOARD_GUIDE_TABS } from './TerminalInfoGuide';

const COLORS = [
  "#38bdf8", "#00f2fe", "#f59e0b", "#10b981", "#ef4444", "#8b5cf6", "#ec4899",
  "#14b8a6", "#f97316", "#06b6d4", "#84cc16", "#a855f7", "#eab308", "#f43f5e",
  "#0ea5e9", "#22c55e", "#d946ef", "#94a3b8", "#f87171", "#fbbf24", "#34d399",
  "#60a5fa", "#c084fc", "#fb923c", "#2dd4bf", "#a3e635", "#fb7185"
];

const BASKET_MAP = {
  XLK: 'Growth & Tech',
  SMH: 'Growth & Tech',
  IGV: 'Growth & Tech',
  XLC: 'Growth & Tech',
  ARKK: 'Growth & Tech',
  BOTZ: 'Growth & Tech',
  QTUM: 'Growth & Tech',
  XLY: 'Growth & Tech',

  XLF: 'Cyclicals & Financials',
  KRE: 'Cyclicals & Financials',
  XLI: 'Cyclicals & Financials',
  IYT: 'Cyclicals & Financials',
  JETS: 'Cyclicals & Financials',
  ITB: 'Cyclicals & Financials',
  XRT: 'Cyclicals & Financials',
  XLB: 'Cyclicals & Financials',

  XLU: 'Defensive & Yield',
  XLP: 'Defensive & Yield',
  XLV: 'Defensive & Yield',
  XLRE: 'Defensive & Yield',
  IBB: 'Defensive & Yield',

  XLE: 'Hard Assets & Energy',
  GDX: 'Hard Assets & Energy',
  XME: 'Hard Assets & Energy',
  URNM: 'Hard Assets & Energy',
  ICLN: 'Hard Assets & Energy',
  TAN: 'Hard Assets & Energy'
};

const BASKET_COLORS = {
  'Growth & Tech': '#38bdf8',
  'Cyclicals & Financials': '#f59e0b',
  'Defensive & Yield': '#10b981',
  'Hard Assets & Energy': '#a855f7'
};

const QUAD_META = {
  Leading: { color: '#10b981', bg: 'rgba(16, 185, 129, 0.14)', border: 'rgba(16, 185, 129, 0.35)', short: 'LEAD' },
  Improving: { color: '#3b82f6', bg: 'rgba(59, 130, 246, 0.14)', border: 'rgba(59, 130, 246, 0.35)', short: 'IMPR' },
  Weakening: { color: '#f59e0b', bg: 'rgba(245, 158, 11, 0.14)', border: 'rgba(245, 158, 11, 0.35)', short: 'WEAK' },
  Lagging: { color: '#ef4444', bg: 'rgba(239, 68, 68, 0.14)', border: 'rgba(239, 68, 68, 0.35)', short: 'LAG' },
  Unknown: { color: '#64748b', bg: 'rgba(100, 116, 139, 0.14)', border: 'rgba(100, 116, 139, 0.3)', short: 'N/A' }
};

export const getQuadrant = (x, y) => {
  if (x >= 100 && y >= 100) return 'Leading';
  if (x >= 100 && y < 100) return 'Weakening';
  if (x < 100 && y < 100) return 'Lagging';
  if (x < 100 && y >= 100) return 'Improving';
  return 'Unknown';
};

const formatDollarFlow = (num) => {
  if (num === null || num === undefined || isNaN(num)) return '$0';
  const sign = num >= 0 ? '+' : '-';
  const abs = Math.abs(num);
  if (abs >= 1e9) return `${sign}$${(abs / 1e9).toFixed(2)}B`;
  if (abs >= 1e6) return `${sign}$${(abs / 1e6).toFixed(1)}M`;
  if (abs >= 1e3) return `${sign}$${(abs / 1e3).toFixed(0)}K`;
  return `${sign}$${Math.round(abs)}`;
};

const formatSignedInt = (num) => {
  if (num === null || num === undefined || isNaN(num)) return '0';
  const sign = num > 0 ? '+' : '';
  if (Math.abs(num) >= 1000) return `${sign}${(num / 1000).toFixed(1)}K`;
  return `${sign}${Math.round(num)}`;
};

const getVectorClassification = (dx, dy) => {
  if (dx >= 0 && dy >= 0) {
    return {
      label: 'Power Thrust (NE)',
      short: '↗ Power Inflow',
      desc: 'Trend & Momentum both expanding',
      color: '#10b981',
      dir: 'NE'
    };
  }
  if (dx < 0 && dy >= 0) {
    return {
      label: 'Stealth Hook (NW)',
      short: '↖ Early Accumulation',
      desc: 'Momentum rebounding ahead of trend',
      color: '#38bdf8',
      dir: 'NW'
    };
  }
  if (dx >= 0 && dy < 0) {
    return {
      label: 'Momentum Rollover (SE)',
      short: '↘ Distribution Fade',
      desc: 'Trend positive but momentum bleeding',
      color: '#f59e0b',
      dir: 'SE'
    };
  }
  return {
    label: 'Capitulation Drain (SW)',
    short: '↙ Heavy Outflow',
    desc: 'Both trend & momentum contracting',
    color: '#ef4444',
    dir: 'SW'
  };
};

/**
 * Evaluates RRG Equity Rotation vs Institutional Options Order Flow
 * to detect High-Conviction Confirmations vs Under-the-Hood Divergences.
 */
const classifyOptionsConfluence = (curQuad, dx, dy, flowScore, opt) => {
  if (!opt) {
    return {
      type: 'NEUTRAL',
      badge: '⏳ No Options Data',
      shortBadge: 'N/A',
      color: '#64748b',
      bg: 'rgba(100, 116, 139, 0.14)',
      border: 'rgba(100, 116, 139, 0.3)',
      isDivergence: false,
      isConfirmed: false,
      headline: 'Options telemetry unavailable',
      detail: ''
    };
  }

  const callPct = Number(opt.call_vol_pct || 50);
  const pcrVol = Number(opt.pcr_vol || 1.0);
  const netDelta = Number(opt.net_delta_flow || 0);
  const netGex = Number(opt.net_gex || 0);
  const netCallOi5d = Number(opt.net_call_acc_5d || 0);

  // RRG posture
  const rrgBullishPosition = curQuad === 'Leading' || curQuad === 'Improving';
  const rrgExpanding = flowScore >= 1.5 || dy >= 1.5;
  const rrgPullingBack = dy < -1.5 || flowScore < -1.5;

  // Options posture
  const optionsBullish = (callPct >= 56 && netDelta > 0) || (callPct >= 62) || (netDelta >= 25e6 && callPct >= 52);
  const optionsBearish = (callPct <= 45 && netDelta < -5e6) || (pcrVol >= 1.35 && netDelta < 0) || (netDelta <= -100e6);

  // 1. BEARISH OPTIONS DIVERGENCE: RRG is Leading/Rising, but Options Flow shows heavy Put Hedging / Negative Delta
  if ((rrgBullishPosition || rrgExpanding) && optionsBearish) {
    return {
      type: 'BEARISH_DIVERGENCE',
      badge: '⚠️ Bearish Div: Put Hedging into Strength',
      shortBadge: '⚠️ BEAR DIV (PUT HEDGE)',
      color: '#f59e0b',
      bg: 'rgba(245, 158, 11, 0.15)',
      border: 'rgba(245, 158, 11, 0.45)',
      isDivergence: true,
      isConfirmed: false,
      headline: `RRG is ${curQuad}, but Options Flow shows ${callPct.toFixed(0)}% Calls (${pcrVol.toFixed(2)} PCR) & ${formatDollarFlow(netDelta)} Net Δ`,
      detail: netCallOi5d < -10000
        ? `Institutions shed ${formatSignedInt(netCallOi5d)} net call OI over 5D while bidding downside puts into strength.`
        : `Smart-money dealers are absorbing heavy put hedging despite elevated RRG trend — watch for momentum rollover.`
    };
  }

  // 2. BULLISH OPTIONS DIVERGENCE: RRG is Pulling Back / Weakening / Lagging, but Options Flow shows Aggressive Call Accumulation
  if ((!rrgBullishPosition || rrgPullingBack) && optionsBullish) {
    return {
      type: 'BULLISH_DIVERGENCE',
      badge: '🎣 Bullish Div: Smart-Money Call Buying on Dip',
      shortBadge: '🎣 BULL DIV (CALL DIP-BUY)',
      color: '#38bdf8',
      bg: 'rgba(56, 189, 248, 0.15)',
      border: 'rgba(56, 189, 248, 0.45)',
      isDivergence: true,
      isConfirmed: false,
      headline: `RRG ${rrgPullingBack ? `pulled back (ΔMom ${dy.toFixed(1)})` : `in ${curQuad}`}, but Options surged ${callPct.toFixed(0)}% Calls & ${formatDollarFlow(netDelta)} Net Δ`,
      detail: netCallOi5d > 500
        ? `5D Net Call OI expanded by ${formatSignedInt(netCallOi5d)} contracts (${netGex >= 0 ? `+${netGex.toFixed(1)}M Supportive GEX` : `${netGex.toFixed(1)}M GEX`}) — institutions accumulating the dip.`
        : `Dealers are forced to buy underlying delta into the RRG pullback (${pcrVol.toFixed(2)} PCR) — high-probability hook candidate.`
    };
  }

  // 3. CONFIRMED BULLISH CONFLUENCE: RRG Expanding/Leading + Options Bullish Call Flow
  if ((rrgBullishPosition || rrgExpanding) && optionsBullish) {
    return {
      type: 'CONFIRMED_BULLISH',
      badge: '✅ Confirmed Bullish: RRG + Call Flow Aligned',
      shortBadge: '✅ CONFIRMED BULL',
      color: '#10b981',
      bg: 'rgba(16, 185, 129, 0.15)',
      border: 'rgba(16, 185, 129, 0.45)',
      isDivergence: false,
      isConfirmed: true,
      headline: `RRG ${curQuad} (ΔFlow ${flowScore >= 0 ? '+' : ''}${flowScore.toFixed(1)}) backed by ${callPct.toFixed(0)}% Calls & ${formatDollarFlow(netDelta)} Net Δ`,
      detail: `Dealer GEX is ${netGex >= 0 ? `+${netGex.toFixed(1)}M (Supportive Pin/Trend)` : `${netGex.toFixed(1)}M`} with 5D Call OI ${formatSignedInt(netCallOi5d)}.`
    };
  }

  // 4. CONFIRMED BEARISH BREAKDOWN: RRG Weakening/Lagging + Options Bearish Put Flow / Negative GEX
  if ((!rrgBullishPosition || rrgPullingBack) && optionsBearish) {
    return {
      type: 'CONFIRMED_BEARISH',
      badge: '🩸 Confirmed Bearish: RRG Outflow + Put Pressure',
      shortBadge: '🩸 CONFIRMED BEAR',
      color: '#ef4444',
      bg: 'rgba(239, 68, 68, 0.15)',
      border: 'rgba(239, 68, 68, 0.45)',
      isDivergence: false,
      isConfirmed: true,
      headline: `RRG ${curQuad} (ΔFlow ${flowScore.toFixed(1)}) compounded by ${pcrVol.toFixed(2)} PCR & ${formatDollarFlow(netDelta)} Net Δ`,
      detail: netGex < 0
        ? `Deep Negative Dealer GEX (${netGex.toFixed(1)}M) accelerates downside dealer short-hedging cascades.`
        : `Sustained institutional put demand (${(100 - callPct).toFixed(0)}% Put Vol) confirms capital exit.`
    };
  }

  return {
    type: 'NEUTRAL_BALANCED',
    badge: '⚖️ Balanced Options & RRG Flow',
    shortBadge: '⚖️ BALANCED',
    color: '#94a3b8',
    bg: 'rgba(148, 163, 184, 0.12)',
    border: 'rgba(148, 163, 184, 0.25)',
    isDivergence: false,
    isConfirmed: false,
    headline: `Two-way options positioning (${callPct.toFixed(0)}% Calls, ${formatDollarFlow(netDelta)} Net Δ)`,
    detail: `Dealer GEX ${netGex >= 0 ? '+' : ''}${netGex.toFixed(1)}M • 5D Net Call OI ${formatSignedInt(netCallOi5d)}`
  };
};

const renderRrgArrowNode = (props, color, isHovered = false, showTrailDots = true) => {
  const { cx, cy, payload } = props;
  if (typeof cx !== 'number' || typeof cy !== 'number' || Number.isNaN(cx) || Number.isNaN(cy)) {
    return null;
  }
  if (payload?.isProj) {
    const r = isHovered ? 5 : 4;
    return (
      <circle
        cx={cx}
        cy={cy}
        r={r}
        fill="none"
        stroke={color}
        strokeWidth={1.6}
        strokeDasharray="2,2"
        opacity={0.9}
      />
    );
  }
  const isLast = Boolean(payload?.isLast);
  const isStart = Boolean(payload?.isStart);

  if (!isLast) {
    if (!showTrailDots) return null;
    return (
      <circle
        cx={cx}
        cy={cy}
        r={isStart ? 3 : 2}
        fill={color}
        opacity={0.45}
      />
    );
  }

  const size = isHovered ? 9.5 : (showTrailDots ? 7.5 : 5.5);
  const angle = Number(payload?.arrowAngleDeg || 0);
  const pts = `${size * 1.45},0 ${-size * 0.9},${-size * 0.85} ${-size * 0.42},0 ${-size * 0.9},${size * 0.85}`;

  return (
    <g transform={`translate(${cx}, ${cy}) rotate(${angle})`}>
      <polygon
        points={pts}
        fill={color}
        stroke={isHovered ? '#ffffff' : '#090d16'}
        strokeWidth={isHovered ? 1.8 : 1.2}
        strokeLinejoin="round"
        style={{ filter: `drop-shadow(0 0 ${isHovered ? 7 : 4}px ${color})` }}
      />
    </g>
  );
};

const EnhancedRrgTooltip = ({ active, payload, lookback }) => {
  if (!active || !payload || !payload.length) return null;
  const pt = payload[0].payload;
  const sec = pt.sectorTelemetry;
  const quad = getQuadrant(pt.x, pt.y);
  const qStyle = QUAD_META[quad] || QUAD_META.Unknown;

  return (
    <div style={{
      backgroundColor: 'rgba(9, 13, 22, 0.96)',
      border: `1px solid ${qStyle.border}`,
      borderRadius: '10px',
      padding: '12px 14px',
      minWidth: '275px',
      boxShadow: '0 12px 28px rgba(0,0,0,0.65)',
      backdropFilter: 'blur(8px)'
    }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '6px' }}>
        <div>
          <strong style={{ color: '#f8fafc', fontSize: '0.92rem' }}>{sec?.name || pt.sectorName}</strong>
          <span style={{ color: '#38bdf8', fontSize: '0.78rem', marginLeft: '6px', fontFamily: 'monospace', fontWeight: 700 }}>
            ({sec?.ticker || ''})
          </span>
        </div>
        <span style={{
          fontSize: '0.68rem',
          fontWeight: 800,
          padding: '2px 7px',
          borderRadius: '999px',
          background: qStyle.bg,
          color: qStyle.color,
          border: `1px solid ${qStyle.border}`
        }}>
          {quad.toUpperCase()}
        </span>
      </div>

      <div style={{ fontSize: '0.73rem', color: '#94a3b8', marginBottom: '8px', fontFamily: 'monospace' }}>
        Session: <strong style={{ color: '#e2e8f0' }}>{pt.date || 'Latest'}</strong>
        {pt.stepLabel ? <span style={{ marginLeft: '6px', color: '#64748b' }}>({pt.stepLabel})</span> : null}
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '8px', marginBottom: '8px', background: 'rgba(15, 23, 42, 0.7)', padding: '7px 9px', borderRadius: '6px' }}>
        <div>
          <div style={{ fontSize: '0.66rem', color: '#64748b', textTransform: 'uppercase' }}>RS-Ratio (Trend)</div>
          <div style={{ fontSize: '0.88rem', fontWeight: 800, color: pt.x >= 100 ? '#10b981' : '#f87171', fontFamily: 'monospace' }}>
            {Number(pt.x).toFixed(2)}
          </div>
        </div>
        <div>
          <div style={{ fontSize: '0.66rem', color: '#64748b', textTransform: 'uppercase' }}>RS-Momentum</div>
          <div style={{ fontSize: '0.88rem', fontWeight: 800, color: pt.y >= 100 ? '#10b981' : '#f87171', fontFamily: 'monospace' }}>
            {Number(pt.y).toFixed(2)}
          </div>
        </div>
      </div>

      {sec && (
        <>
          <div style={{ borderTop: '1px solid rgba(255,255,255,0.08)', paddingTop: '7px', marginTop: '4px', fontSize: '0.75rem' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '3px' }}>
              <span style={{ color: '#94a3b8' }}>Last {lookback} Sess Δ Ratio / Mom:</span>
              <strong style={{ color: sec.flowScore >= 0 ? '#10b981' : '#ef4444', fontFamily: 'monospace' }}>
                {sec.dx >= 0 ? '+' : ''}{sec.dx.toFixed(1)} / {sec.dy >= 0 ? '+' : ''}{sec.dy.toFixed(1)}
              </strong>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: '3px' }}>
              <span style={{ color: '#94a3b8' }}>RRG Vector:</span>
              <span style={{ color: sec.vector.color, fontWeight: 700, fontSize: '0.73rem' }}>
                {sec.vector.short} (Vel {sec.velocity.toFixed(1)})
              </span>
            </div>
          </div>

          {sec.opt && (
            <div style={{
              marginTop: '7px',
              paddingTop: '7px',
              borderTop: '1px solid rgba(255,255,255,0.08)',
              fontSize: '0.73rem'
            }}>
              <div style={{
                padding: '3px 7px',
                borderRadius: '5px',
                background: sec.confluence.bg,
                border: `1px solid ${sec.confluence.border}`,
                color: sec.confluence.color,
                fontWeight: 800,
                fontSize: '0.7rem',
                marginBottom: '5px'
              }}>
                {sec.confluence.badge}
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', fontFamily: 'monospace', color: '#cbd5e1' }}>
                <span>Call Vol: <strong style={{ color: sec.opt.call_vol_pct >= 55 ? '#10b981' : sec.opt.call_vol_pct <= 45 ? '#f87171' : '#e2e8f0' }}>{sec.opt.call_vol_pct?.toFixed(1)}%</strong></span>
                <span>Net Δ: <strong style={{ color: sec.opt.net_delta_flow >= 0 ? '#10b981' : '#f87171' }}>{formatDollarFlow(sec.opt.net_delta_flow)}</strong></span>
                <span>GEX: <strong style={{ color: sec.opt.net_gex >= 0 ? '#10b981' : '#f87171' }}>{sec.opt.net_gex >= 0 ? '+' : ''}{sec.opt.net_gex?.toFixed(1)}M</strong></span>
              </div>
            </div>
          )}

          {sec.topStocksList && sec.topStocksList.length > 0 && (
            <div style={{ marginTop: '7px', paddingTop: '6px', borderTop: '1px solid rgba(255,255,255,0.06)', fontSize: '0.72rem', color: '#94a3b8' }}>
              Key Leaders: <strong style={{ color: '#38bdf8' }}>{sec.topStocksList.slice(0, 4).map(s => s.ticker).join(', ')}</strong>
            </div>
          )}
        </>
      )}
    </div>
  );
};

export default function RrgMoneyFlowDashboard({
  data,
  timeframe,
  setTimeframe,
  setModalData,
  fetchTickerData,
  multiTimeframeFocusList = [],
  emergingLeadersList = [],
  onRefreshData,
  onInspectMarketProfile,
  onInspectFootprint,
  onInspectStageCanslim
}) {
  const [lookback, setLookback] = useState(3); // 1, 3, 5, 10 sessions
  const [tailLength, setTailLength] = useState(5); // 3, 5, 8, 15 trail points on chart
  const [benchmark, setBenchmark] = useState('SPY'); // 'SPY' | 'RSP' | 'QQQ' | 'IWM'
  const [replayOffset, setReplayOffset] = useState(0); // 0 = latest session
  const [isPlaying, setIsPlaying] = useState(false);
  const [playSpeedMs, setPlaySpeedMs] = useState(450);
  const [showProjection, setShowProjection] = useState(true);
  const [soloMode, setSoloMode] = useState(false);
  const [fullChart, setFullChart] = useState(false);
  const [showInfoGuide, setShowInfoGuide] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [picksPbpeMap, setPicksPbpeMap] = useState({});
  const [picksPbpeLoading, setPicksPbpeLoading] = useState(false);
  const [onlyPicksPbpeHigh, setOnlyPicksPbpeHigh] = useState(false);
  const [quickFilter, setQuickFilter] = useState('ALL');
  const [hiddenLines, setHiddenLines] = useState({});
  const [hoveredSector, setHoveredSector] = useState(null);
  const [selectedInspectorName, setSelectedInspectorName] = useState(null);
  const [tableSortField, setTableSortField] = useState('flowScore');
  const [tableSortAsc, setTableSortAsc] = useState(false);
  const [tableSearch, setTableSearch] = useState('');
  const [optionsMap, setOptionsMap] = useState({});
  const [optionsSyncDate, setOptionsSyncDate] = useState(null);
  const [stockPickCategory, setStockPickCategory] = useState('ALL');
  const [stockPickSearch, setStockPickSearch] = useState('');
  const [pullbackScannerMap, setPullbackScannerMap] = useState({});
  const [emergingScannerMap, setEmergingScannerMap] = useState({});
  const [emergingCalibration, setEmergingCalibration] = useState(null);
  const [flaggedTickers, setFlaggedTickers] = useState({});
  const [showCalibLimitations, setShowCalibLimitations] = useState(false);

  const handleFlagEmerging = async (e, { ticker, sectorTicker = '', bucket = 'EMERGING', reason = 'False positive on MTF RRG Emerging Leader' }) => {
    if (e && e.stopPropagation) e.stopPropagation();
    const sym = String(ticker || '').toUpperCase();
    if (!sym) return;
    setFlaggedTickers(prev => ({ ...prev, [sym]: true }));
    try {
      await fetch('/api/rrg_emerging_feedback', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ticker: sym, sector_ticker: sectorTicker, bucket, reason })
      });
    } catch {
      // keep optimistic local state so user isn't disrupted
    }
  };

  // Fetch live institutional options telemetry + cross-scanner pullback/emerging metadata + OOS calibration
  useEffect(() => {
    let mounted = true;
    fetch('/api/options_screener/summary')
      .then(res => (res.ok ? res.json() : null))
      .then(json => {
        if (!mounted || !json || !Array.isArray(json.records)) return;
        const map = {};
        json.records.forEach(r => {
          if (r && r.ticker) map[r.ticker] = r;
        });
        setOptionsMap(map);
        setOptionsSyncDate(json.latest_date || null);
      })
      .catch(() => {});

    fetch('/first_ma_pullback_results.json')
      .then(res => (res.ok ? res.json() : null))
      .then(json => {
        if (!mounted || !json || !Array.isArray(json.results)) return;
        const pMap = {};
        json.results.forEach(item => {
          if (item && item.ticker) pMap[item.ticker] = item;
        });
        setPullbackScannerMap(pMap);
      })
      .catch(() => {});

    fetch('/emerging_leaders.json')
      .then(res => (res.ok ? res.json() : null))
      .then(json => {
        if (!mounted || !json || !Array.isArray(json.candidates)) return;
        const eMap = {};
        json.candidates.forEach(item => {
          if (item && item.ticker) eMap[item.ticker] = item;
        });
        setEmergingScannerMap(eMap);
      })
      .catch(() => {});

    fetch('/api/rrg_emerging_calibration')
      .then(res => (res.ok ? res.json() : fetch('/rrg_emerging_calibration.json').then(r => (r.ok ? r.json() : null))))
      .then(json => {
        if (!mounted || !json) return;
        setEmergingCalibration(json);
        if (Array.isArray(json.user_feedback)) {
          const fl = {};
          json.user_feedback.forEach(f => {
            if (f && f.ticker) fl[String(f.ticker).toUpperCase()] = true;
          });
          setFlaggedTickers(prev => ({ ...fl, ...prev }));
        }
      })
      .catch(() => {});

    return () => { mounted = false; };
  }, []);

  // Active RRG array supports Multi-Benchmark switching (SPY | RSP | QQQ | IWM)
  const rrgData = useMemo(() => {
    const baseList = data?.rrg?.[timeframe] || [];
    if (benchmark === 'SPY' || timeframe === 'intraday' || !data?.benchmarks?.[benchmark]?.[timeframe]) {
      return baseList;
    }
    const bmMap = new Map((data.benchmarks[benchmark][timeframe] || []).map(x => [x.ticker, x]));
    return baseList.map(sec => {
      const alt = bmMap.get(sec.ticker);
      return alt ? { ...sec, trail: alt.trail, projection: alt.projection || sec.projection } : sec;
    });
  }, [data, timeframe, benchmark]);

  const maxReplaySteps = useMemo(() => {
    const lens = rrgData.map(s => (s.trail || []).length).filter(n => n > 2);
    return lens.length ? Math.max(0, Math.min(...lens) - 2) : 0;
  }, [rrgData]);

  useEffect(() => {
    if (!isPlaying) return undefined;
    const id = setInterval(() => {
      setReplayOffset(prev => (prev <= 0 ? maxReplaySteps : prev - 1));
    }, playSpeedMs);
    return () => clearInterval(id);
  }, [isPlaying, playSpeedMs, maxReplaySteps]);

  useEffect(() => {
    if (!fullChart) return undefined;
    const onKey = (e) => {
      if (e.key === 'Escape') setFullChart(false);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [fullChart]);

  const handleLiveSync = async () => {
    if (syncing) return;
    setSyncing(true);
    try {
      const res = await fetch('/api/rrg_dashboard/refresh', { method: 'POST' });
      if (res.ok) {
        const fresh = await res.json();
        if (fresh?.rrg && onRefreshData) {
          onRefreshData(fresh);
        }
      }
    } catch (_) {
      /* non-fatal */
    } finally {
      setSyncing(false);
    }
  };

  const scoreStockPicksPbpe = async (tickersList) => {
    const clean = Array.from(new Set((tickersList || []).filter(Boolean))).slice(0, 60);
    if (!clean.length) return;
    setPicksPbpeLoading(true);
    try {
      const res = await fetch('/api/pbpe/scan', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ tickers: clean, tf: '1D', live_gex: false }),
      });
      if (res.ok) {
        const json = await res.json();
        if (json?.results) setPicksPbpeMap(prev => ({ ...prev, ...json.results }));
      }
    } catch (_) {
      /* non-fatal */
    } finally {
      setPicksPbpeLoading(false);
    }
  };

  // Compute rich multi-session telemetry + Options Flow Confluence/Divergence for every sector
  const telemetryList = useMemo(() => {
    const monthlyMap = new Map((data?.rrg?.monthly || []).map(s => [s.ticker, s]));
    const weeklyMap = new Map((data?.rrg?.weekly || []).map(s => [s.ticker, s]));
    const dailyMap = new Map((data?.rrg?.daily || []).map(s => [s.ticker, s]));
    const intraMap = new Map((data?.rrg?.intraday || []).map(s => [s.ticker, s]));

    const sortedByRatio = [...rrgData].sort((a, b) => {
      const aTr = a.trail || [];
      const bTr = b.trail || [];
      const ax = aTr[Math.max(0, aTr.length - 1 - replayOffset)]?.x || 0;
      const bx = bTr[Math.max(0, bTr.length - 1 - replayOffset)]?.x || 0;
      return bx - ax;
    });
    const rankMap = new Map(sortedByRatio.map((s, idx) => [s.name, idx + 1]));

    return rrgData.map((sec, idx) => {
      const rawTrail = sec.trail || [];
      const endCut = Math.max(1, rawTrail.length - replayOffset);
      const trail = rawTrail.slice(0, endCut);
      const len = trail.length;
      const cur = len > 0 ? trail[len - 1] : { x: 100, y: 100, date: '' };
      const prevIdx = Math.max(0, len - 1 - lookback);
      const prev = len > 0 ? trail[prevIdx] : cur;
      const prev1 = len > 1 ? trail[len - 2] : cur;

      const dx = cur.x - prev.x;
      const dy = cur.y - prev.y;
      const dx1 = cur.x - prev1.x;
      const dy1 = cur.y - prev1.y;

      const velocity = Math.sqrt(dx * dx + dy * dy);
      const prev2 = len > 2 ? trail[len - 3] : prev1;
      const recentStepSpeed = Math.sqrt(dx1 * dx1 + dy1 * dy1);
      const priorStepSpeed = Math.sqrt(Math.pow(prev1.x - prev2.x, 2) + Math.pow(prev1.y - prev2.y, 2));
      const acceleration = recentStepSpeed - priorStepSpeed;

      const flowScore = (dx * 0.55) + (dy * 0.45);

      const curQuad = getQuadrant(cur.x, cur.y);
      const prevQuad = getQuadrant(prev.x, prev.y);
      const hasCrossover = curQuad !== prevQuad;

      let crossoverDetail = null;
      if (hasCrossover && len >= 2) {
        for (let i = len - 1; i > prevIdx; i--) {
          const qNow = getQuadrant(trail[i].x, trail[i].y);
          const qBefore = getQuadrant(trail[i - 1].x, trail[i - 1].y);
          if (qNow !== qBefore) {
            const sessionsAgo = (len - 1) - i;
            crossoverDetail = {
              from: qBefore,
              to: qNow,
              date: trail[i].date,
              sessionsAgo
            };
            break;
          }
        }
      }

      const getLatestQuad = (mapObj) => {
        const item = mapObj.get(sec.ticker);
        if (!item || !item.trail || !item.trail.length) return 'Unknown';
        const last = item.trail[item.trail.length - 1];
        return getQuadrant(last.x, last.y);
      };

      const mQuad = getLatestQuad(monthlyMap);
      const wQuad = getLatestQuad(weeklyMap);
      const dQuad = getLatestQuad(dailyMap);
      const iQuad = getLatestQuad(intraMap);

      const vector = getVectorClassification(dx, dy);
      const basket = BASKET_MAP[sec.ticker] || 'Cyclicals & Financials';
      const color = COLORS[idx % COLORS.length];

      // Options telemetry for the sector ETF
      const opt = optionsMap[sec.ticker] || null;
      const confluence = classifyOptionsConfluence(curQuad, dx, dy, flowScore, opt);

      // Enrich component stocks with their own options telemetry
      const topStocksList = (sec.top_stocks || []).map(st => ({
        ...st,
        opt: optionsMap[st.ticker] || null
      }));

      const mtfEm = sec.mtf_emerging || (dailyMap.get(sec.ticker)?.mtf_emerging) || null;
      const fallbackEm = (mQuad === 'Lagging' || mQuad === 'Improving') && (wQuad === 'Improving' || wQuad === 'Leading') && dQuad === 'Leading';

      // Price-RRG × Internal Breadth (RRG_SMA) × Options Triple-Check
      const bSync = sec.breadth_sync || (dailyMap.get(sec.ticker)?.breadth_sync) || null;
      const bQuad = bSync?.breadth_quad || null;
      const priceBull = curQuad === 'Leading' || curQuad === 'Improving';
      const breadthBull = bQuad === 'Leading' || bQuad === 'Improving' || bSync?.div_state === 'STEALTH_ACCUM';
      const optBull = (opt?.call_vol_pct ?? 50) >= 54 || (opt?.net_delta_flow ?? 0) > 0;
      let tripleCheck = { label: '—', short: '—', color: '#64748b', bg: 'rgba(100,116,139,0.12)', type: 'NEUTRAL' };
      if (priceBull && breadthBull && optBull) {
        tripleCheck = { label: '🟢 Triple Confirmed', short: '🟢 3× CONF', color: '#10b981', bg: 'rgba(16,185,129,0.16)', type: 'TRIPLE_CONFIRMED' };
      } else if (!priceBull && (breadthBull || bSync?.div_state === 'STEALTH_ACCUM') && optBull) {
        tripleCheck = { label: '🔥 Stealth Accum (BR+Opt Ahead)', short: '🔥 STEALTH', color: '#38bdf8', bg: 'rgba(56,189,248,0.16)', type: 'STEALTH_ACCUM' };
      } else if (priceBull && (bQuad === 'Weakening' || bQuad === 'Lagging' || bSync?.div_state === 'HOLLOW_RALLY') && !optBull) {
        tripleCheck = { label: '⚠️ Hollow Rally Trap', short: '⚠️ HOLLOW', color: '#f59e0b', bg: 'rgba(245,158,11,0.16)', type: 'HOLLOW_TRAP' };
      } else if (bQuad) {
        tripleCheck = { label: `BR: ${bQuad}`, short: `BR:${bQuad.slice(0, 4)}`, color: '#94a3b8', bg: 'rgba(148,163,184,0.12)', type: 'MIXED' };
      }

      const proj = sec.projection || {};

      return {
        ...sec,
        trail,
        color,
        basket,
        rank: rankMap.get(sec.name) || 99,
        x: cur.x,
        y: cur.y,
        latestDate: cur.date,
        prevX: prev.x,
        prevY: prev.y,
        prevDate: prev.date,
        dx,
        dy,
        velocity,
        acceleration,
        flowScore,
        curQuad,
        prevQuad,
        hasCrossover,
        crossoverDetail,
        mQuad,
        wQuad,
        dQuad,
        iQuad,
        mDx: mtfEm?.m_dx ?? 0,
        mDy: mtfEm?.m_dy ?? 0,
        wDx: mtfEm?.w_dx ?? 0,
        wDy: mtfEm?.w_dy ?? 0,
        dDx: mtfEm?.d_dx ?? dx,
        dDy: mtfEm?.d_dy ?? dy,
        etfAbove50Sma: mtfEm?.etf_above_50sma ?? null,
        etfRs1mo: mtfEm?.etf_rs_1mo ?? 0,
        emergingQualified: mtfEm ? Boolean(mtfEm.emerging_qualified) : fallbackEm,
        emergingScore: Number(mtfEm?.emerging_score ?? (fallbackEm ? 60 : 0)),
        emergingReasons: mtfEm?.emerging_reasons || [],
        emergingDisqualifiers: mtfEm?.emerging_disqualifiers || [],
        breadthSync: bSync,
        tripleCheck,
        projX: proj.proj_x ?? cur.x,
        projY: proj.proj_y ?? cur.y,
        crossingTarget: proj.crossing_target || bSync?.crossing_target || null,
        crossingEtaDays: proj.crossing_eta_days || bSync?.crossing_eta_days || null,
        vector,
        opt,
        callVolPct: opt?.call_vol_pct ?? 50,
        pcrVol: opt?.pcr_vol ?? 1,
        netDeltaFlow: opt?.net_delta_flow ?? 0,
        netGex: opt?.net_gex ?? 0,
        netCallOi5d: opt?.net_call_acc_5d ?? 0,
        confluence,
        topStocksList,
        topStocksStr: topStocksList.slice(0, 3).map(s => s.ticker).join(', ')
      };
    });
  }, [rrgData, data, lookback, optionsMap, replayOffset]);

  // Under-the-Hood Multi-Session Synthesis + Options Divergence Categorization
  const underHoodSummary = useMemo(() => {
    if (!telemetryList.length) return null;

    const byFlowDesc = [...telemetryList].sort((a, b) => b.flowScore - a.flowScore);
    const topInflows = byFlowDesc.slice(0, 5);
    const topOutflows = [...byFlowDesc].reverse().slice(0, 5);

    const crossovers = telemetryList
      .filter(s => s.hasCrossover && s.crossoverDetail)
      .sort((a, b) => Math.abs(b.flowScore) - Math.abs(a.flowScore));

    // Options Confluence & Divergence Buckets
    const bearishDivergences = telemetryList
      .filter(s => s.confluence.type === 'BEARISH_DIVERGENCE')
      .sort((a, b) => a.netDeltaFlow - b.netDeltaFlow);

    const bullishDivergences = telemetryList
      .filter(s => s.confluence.type === 'BULLISH_DIVERGENCE')
      .sort((a, b) => b.netDeltaFlow - a.netDeltaFlow);

    const confirmedBullish = telemetryList
      .filter(s => s.confluence.type === 'CONFIRMED_BULLISH')
      .sort((a, b) => b.flowScore - a.flowScore);

    const confirmedBearish = telemetryList
      .filter(s => s.confluence.type === 'CONFIRMED_BEARISH')
      .sort((a, b) => a.flowScore - b.flowScore);

    const quadCounts = { Leading: 0, Improving: 0, Weakening: 0, Lagging: 0 };
    telemetryList.forEach(s => {
      if (quadCounts[s.curQuad] !== undefined) quadCounts[s.curQuad] += 1;
    });

    const basketNames = ['Growth & Tech', 'Cyclicals & Financials', 'Defensive & Yield', 'Hard Assets & Energy'];
    const baskets = basketNames.map(bName => {
      const members = telemetryList.filter(s => s.basket === bName);
      const count = members.length || 1;
      const avgDx = members.reduce((acc, s) => acc + s.dx, 0) / count;
      const avgDy = members.reduce((acc, s) => acc + s.dy, 0) / count;
      const avgFlow = members.reduce((acc, s) => acc + s.flowScore, 0) / count;
      const totalNetDelta = members.reduce((acc, s) => acc + (s.netDeltaFlow || 0), 0);
      const avgCallPct = members.reduce((acc, s) => acc + (s.callVolPct || 50), 0) / count;
      const bullishCount = members.filter(s => s.curQuad === 'Leading' || s.curQuad === 'Improving').length;
      const bestMember = [...members].sort((a, b) => b.flowScore - a.flowScore)[0];
      const worstMember = [...members].sort((a, b) => a.flowScore - b.flowScore)[0];

      return {
        name: bName,
        color: BASKET_COLORS[bName],
        members,
        avgDx,
        avgDy,
        avgFlow,
        totalNetDelta,
        avgCallPct,
        bullishCount,
        totalCount: members.length,
        bestMember,
        worstMember
      };
    }).sort((a, b) => b.avgFlow - a.avgFlow);

    const growthBasket = baskets.find(b => b.name === 'Growth & Tech');
    const cycBasket = baskets.find(b => b.name === 'Cyclicals & Financials');
    const defBasket = baskets.find(b => b.name === 'Defensive & Yield');
    const hardBasket = baskets.find(b => b.name === 'Hard Assets & Energy');

    const offensiveFlow = ((growthBasket?.avgFlow || 0) + (cycBasket?.avgFlow || 0)) / 2;
    const defensiveFlow = ((defBasket?.avgFlow || 0) + (hardBasket?.avgFlow || 0)) / 2;
    const netRiskSpread = offensiveFlow - defensiveFlow;

    let rotationRegime = 'BALANCED SECTOR ROTATION';
    let rotationColor = '#38bdf8';
    if (netRiskSpread > 3.5) {
      rotationRegime = 'RISK-ON OFFENSIVE ACCUMULATION';
      rotationColor = '#10b981';
    } else if (netRiskSpread < -3.5) {
      rotationRegime = 'DEFENSIVE / HARD-ASSET ROTATION SHIELD';
      rotationColor = '#f59e0b';
    }

    // Top 3 Relative Long / Short Pair-Trades (Long Confirmed/Leading vs Short Bearish/Weakening)
    const longPool = [...confirmedBullish, ...topInflows.filter(s => s.curQuad === 'Leading' || s.curQuad === 'Improving')];
    const shortPool = [...bearishDivergences, ...confirmedBearish, ...topOutflows.filter(s => s.curQuad === 'Lagging' || s.curQuad === 'Weakening')];
    const seenL = new Set();
    const seenS = new Set();
    const longs = longPool.filter(s => !seenL.has(s.ticker) && seenL.add(s.ticker));
    const shorts = shortPool.filter(s => !seenS.has(s.ticker) && seenS.add(s.ticker));
    const pairTrades = [];
    for (let i = 0; i < Math.min(3, longs.length, shorts.length); i++) {
      const lg = longs[i];
      const sh = shorts[i];
      if (lg && sh && lg.ticker !== sh.ticker) {
        pairTrades.push({
          longTicker: lg.ticker,
          longName: lg.name,
          longQuad: lg.curQuad,
          shortTicker: sh.ticker,
          shortName: sh.name,
          shortQuad: sh.curQuad,
          dxSpread: round1(lg.flowScore - sh.flowScore),
          optSpread: (lg.netDeltaFlow || 0) - (sh.netDeltaFlow || 0),
          thesis: `L ${lg.ticker} (${lg.curQuad} · ${lg.tripleCheck?.short || ''}) vs S ${sh.ticker} (${sh.curQuad} · ${sh.confluence?.shortBadge || ''})`
        });
      }
    }

    return {
      topInflows,
      topOutflows,
      crossovers,
      bearishDivergences,
      bullishDivergences,
      confirmedBullish,
      confirmedBearish,
      quadCounts,
      baskets,
      pairTrades,
      offensiveFlow,
      defensiveFlow,
      netRiskSpread,
      rotationRegime,
      rotationColor
    };
  }, [telemetryList]);

  function round1(v) { return Math.round((Number(v || 0)) * 10) / 10; }

  // 4-Stage Rotation Lifecycle buckets
  const lifecycleBuckets = useMemo(() => {
    const stealthAccumulation = [];
    const dominantExpansion = [];
    const distributionWarning = [];
    const structuralDrag = [];

    telemetryList.forEach(sec => {
      if ((sec.curQuad === 'Improving' && sec.dy >= -1) || (sec.curQuad === 'Lagging' && sec.dy >= 3.0)) {
        stealthAccumulation.push(sec);
      } else if (sec.curQuad === 'Leading' && sec.dy >= -2.5) {
        dominantExpansion.push(sec);
      } else if (sec.curQuad === 'Weakening' || (sec.curQuad === 'Leading' && sec.dy < -2.5)) {
        distributionWarning.push(sec);
      } else {
        structuralDrag.push(sec);
      }
    });

    stealthAccumulation.sort((a, b) => b.dy - a.dy);
    dominantExpansion.sort((a, b) => b.flowScore - a.flowScore);
    distributionWarning.sort((a, b) => a.dy - b.dy);
    structuralDrag.sort((a, b) => a.flowScore - b.flowScore);

    return { stealthAccumulation, dominantExpansion, distributionWarning, structuralDrag };
  }, [telemetryList]);

  // Multi-Timeframe Playbook
  const multiTimeframePlaybooks = useMemo(() => {
    const pullbackBuys = [];
    const emergingLeaders = [];
    const exhaustionWarnings = [];
    const fullThrottle = [];

    telemetryList.forEach(sec => {
      const { mQuad, wQuad, dQuad } = sec;
      const item = {
        ...sec,
        status: `[M: ${mQuad}] [W: ${wQuad}] [D: ${dQuad}]`
      };
      if ((mQuad === 'Leading' || mQuad === 'Improving') && wQuad === 'Leading' && (dQuad === 'Weakening' || dQuad === 'Lagging')) {
        pullbackBuys.push(item);
      } else if (sec.emergingQualified && !flaggedTickers[sec.ticker]) {
        emergingLeaders.push(item);
      } else if (mQuad === 'Leading' && (wQuad === 'Weakening' || wQuad === 'Lagging') && dQuad === 'Lagging') {
        exhaustionWarnings.push(item);
      } else if (mQuad === 'Leading' && wQuad === 'Leading' && dQuad === 'Leading') {
        fullThrottle.push(item);
      }
    });

    emergingLeaders.sort((a, b) => (b.emergingScore || 0) - (a.emergingScore || 0));

    return { pullbackBuys, emergingLeaders, exhaustionWarnings, fullThrottle };
  }, [telemetryList, flaggedTickers]);

  // Synthesize Institutional Top Stock Picks across all 27 RRG Sectors + Multi-Timeframe + Pullback/Emerging Scanners
  const rrgStockPicks = useMemo(() => {
    if (!telemetryList.length) {
      return {
        mtfLeaders: [],
        emergingPicks: [],
        meanReversionPicks: [],
        extendedTrimPicks: []
      };
    }

    const isDecliningStage = (stage) => {
      if (!stage) return false;
      const s = stage.toLowerCase();
      return s.includes('stage 4') || s.includes('declining') || s.includes('breakdown') || s.includes('stage 3') || s.includes('distribution');
    };

    const mtfFocusSet = new Set((multiTimeframeFocusList || []).map(s => s.ticker));
    const emergingFocusSet = new Set((emergingLeadersList || []).map(s => s.ticker));

    // Aggregate all unique component stocks across all 27 RRG sectors with their richest sector context
    const stockPoolMap = new Map();

    telemetryList.forEach(sec => {
      const mtfBullCount = [sec.mQuad, sec.wQuad, sec.dQuad].filter(q => q === 'Leading' || q === 'Improving').length;
      const mtfLeadCount = [sec.mQuad, sec.wQuad, sec.dQuad].filter(q => q === 'Leading').length;

      (sec.topStocksList || []).forEach(st => {
        if (!st || !st.ticker) return;
        const opt = optionsMap[st.ticker] || st.opt || null;
        const pb = pullbackScannerMap[st.ticker] || null;
        const em = emergingScannerMap[st.ticker] || null;

        const dist200 = Number(st.dist_200sma ?? 0);
        const rs1m = Number(st.rs_spy_1mo ?? 0);
        const perf1d = Number(st.perf ?? 0);
        const callPct = Number(opt?.call_vol_pct ?? 50);
        const netDelta = Number(opt?.net_delta_flow ?? 0);
        const pcr = Number(opt?.pcr_vol ?? 1.0);

        const candidate = {
          ticker: st.ticker,
          perf: perf1d,
          stage: st.stage || 'Unknown',
          momentum_text: st.momentum_text || 'Neutral',
          momentum_color: st.momentum_color || 'neutral',
          rs_spy_1mo: rs1m,
          dist_200sma: dist200,
          sectorName: sec.name,
          sectorTicker: sec.ticker,
          sectorObj: sec,
          curQuad: sec.curQuad,
          mQuad: sec.mQuad,
          wQuad: sec.wQuad,
          dQuad: sec.dQuad,
          dx: sec.dx,
          dy: sec.dy,
          flowScore: sec.flowScore,
          mtfBullCount,
          mtfLeadCount,
          mtfTag: `${QUAD_META[sec.mQuad]?.short?.[0] || '?'}/${QUAD_META[sec.wQuad]?.short?.[0] || '?'}/${QUAD_META[sec.dQuad]?.short?.[0] || '?'}`,
          callPct,
          netDelta,
          pcr,
          optBadge: opt?.flow_signal_badge || null,
          pbInfo: pb,
          emInfo: em,
          inMtfFocus: mtfFocusSet.has(st.ticker),
          inEmergingFocus: emergingFocusSet.has(st.ticker),
          sectorEmergingQualified: Boolean(sec.emergingQualified),
          sectorEmergingScore: Number(sec.emergingScore || 0),
          above50Sma: st.above_50sma !== undefined ? Boolean(st.above_50sma) : null,
          rsSpy3mo: st.rs_spy_3mo !== undefined ? Number(st.rs_spy_3mo) : null,
          rsSector1mo: st.rs_sector_1mo !== undefined ? Number(st.rs_sector_1mo) : null,
          rangePos20d: st.range_pos_20d !== undefined ? Number(st.range_pos_20d) : null,
          udVol20d: st.ud_vol_20d !== undefined ? Number(st.ud_vol_20d) : null,
          ext_flag: st.ext_flag || null,
          atr_ext_20: st.atr_ext_20 ?? null,
          ext_guard: st.ext_guard || null,
          trade_plan: st.trade_plan || null,
          confluence_badges: st.confluence_badges || [],
          days_to_earnings: st.days_to_earnings ?? null,
          earnings_risk_flag: Boolean(st.earnings_risk_flag),
          isFlagged: Boolean(flaggedTickers[st.ticker])
        };

        const existing = stockPoolMap.get(st.ticker);
        // If stock appears in both a broad ETF (XLK) and a pure-play ETF (SMH/IGV), keep the stronger flowScore / MTF alignment
        if (!existing || (candidate.mtfBullCount * 10 + candidate.flowScore) > (existing.mtfBullCount * 10 + existing.flowScore)) {
          stockPoolMap.set(st.ticker, candidate);
        }
      });
    });

    const allStocks = Array.from(stockPoolMap.values());
    const q = stockPickSearch.trim().toLowerCase();
    const matchesSearch = (s) => {
      if (!q) return true;
      return (
        s.ticker.toLowerCase().includes(q) ||
        s.sectorName.toLowerCase().includes(q) ||
        s.sectorTicker.toLowerCase().includes(q) ||
        s.stage.toLowerCase().includes(q) ||
        s.momentum_text.toLowerCase().includes(q)
      );
    };

    // 1. MULTI-TIMEFRAME LEADERS (M × W × D Aligned & Stage 2 Power Leaders)
    const mtfLeaders = allStocks
      .filter(s => {
        if (!matchesSearch(s)) return false;
        if (isDecliningStage(s.stage)) return false;
        const isStage2 = s.stage.includes('Stage 2');
        const hasMtfSupport = s.inMtfFocus || s.mtfBullCount >= 2 || (s.curQuad === 'Leading' && s.flowScore > 0);
        return isStage2 && hasMtfSupport && s.rs_spy_1mo > -2;
      })
      .map(s => {
        const alignBonus = s.mtfLeadCount * 8 + s.mtfBullCount * 5 + (s.inMtfFocus ? 12 : 0);
        const optBonus = s.callPct >= 58 ? 6 : s.callPct >= 52 ? 3 : 0;
        const momBonus = s.momentum_text.includes('Strong Bullish') ? 8 : s.momentum_text.includes('Bullish') ? 4 : 0;
        const score = (s.rs_spy_1mo * 1.6) + (s.flowScore * 1.4) + alignBonus + optBonus + momBonus;

        let setupThesis = `M/W/D (${s.mtfTag}) Aligned • ${s.sectorTicker} ${s.curQuad}`;
        if (s.mtfLeadCount === 3) {
          setupThesis = `Full-Throttle M+W+D Leading (${s.sectorTicker})`;
        } else if (s.inMtfFocus) {
          setupThesis = `MTF Institutional Focus Leader (${s.sectorTicker})`;
        } else if (s.callPct >= 60 && s.netDelta > 0) {
          setupThesis = `MTF Leader + Heavy Call Flow (${s.callPct.toFixed(0)}% Calls)`;
        }
        return { ...s, pickScore: score, setupThesis, badgeColor: '#10b981' };
      })
      .sort((a, b) => b.pickScore - a.pickScore)
      .slice(0, 16);

    // 2. CALIBRATED EMERGING LEADERS (OOS-Verified MTF Sector Turnaround + Above 50-SMA + RS > 0 + Accumulation)
    const stCfg = emergingCalibration?.deployed_params?.mtf_stock_pick || {};
    const minDist200 = Number(stCfg.min_dist_200sma ?? 0);
    const maxDist200 = Number(stCfg.max_dist_200sma ?? 25);
    const minRs1m = Number(stCfg.min_rs_spy_1mo ?? 0);
    const minRs3m = Number(stCfg.min_rs_spy_3mo ?? 0);
    const minRangePos = Number(stCfg.min_range_pos_20d ?? 0.50);
    const minUdVol = Number(stCfg.min_ud_vol_ratio ?? 1.05);

    const emergingPicks = allStocks
      .filter(s => {
        if (!matchesSearch(s)) return false;
        if (s.isFlagged) return false;
        if (isDecliningStage(s.stage)) return false;
        const isStage2Or1 = s.stage.includes('Early Stage 2') || s.stage.includes('Stage 2') || s.stage.includes('Stage 1');
        if (!isStage2Or1) return false;
        if (s.above50Sma === false) return false;

        const maxAllowedDist = s.emInfo?.calibration_verified ? Math.max(maxDist200, 35) : maxDist200;
        if (s.dist_200sma < minDist200 || s.dist_200sma > maxAllowedDist) return false;

        // Strictly no 1-day bounce bypass for lagging-RS stocks
        if (s.rs_spy_1mo < minRs1m) return false;
        if (s.rsSpy3mo !== null && s.rsSpy3mo < minRs3m) return false;
        if (s.rangePos20d !== null && s.rangePos20d < minRangePos) return false;
        if (s.udVol20d !== null && s.udVol20d < minUdVol) return false;

        const hasCalibratedScanner = Boolean(s.emInfo && (s.emInfo.calibration_verified || Number(s.emInfo.score || 0) >= 50));
        const hasQualifiedSector = Boolean(s.sectorEmergingQualified) || s.inEmergingFocus;
        return hasQualifiedSector || hasCalibratedScanner;
      })
      .map(s => {
        const earlyStageBonus = s.stage.includes('Early Stage 2') ? 16 : s.stage.includes('Stage 2') ? 10 : 3;
        const scannerBonus = s.emInfo ? 18 : 0;
        const secScoreBonus = s.sectorEmergingQualified ? Math.min(18, (s.sectorEmergingScore || 60) * 0.22) : 0;
        const accumBonus = (s.udVol20d !== null && s.udVol20d >= 1.15 ? 8 : 0) + (s.rangePos20d !== null && s.rangePos20d >= 0.70 ? 6 : 0);
        const sweetSpotBonus = (s.dist_200sma >= 0 && s.dist_200sma <= 18) ? 10 : 4;
        const score = earlyStageBonus + scannerBonus + secScoreBonus + accumBonus + sweetSpotBonus + (s.rs_spy_1mo * 1.4) + (s.callPct >= 55 ? 5 : 0);

        let setupThesis = `Calibrated MTF Sector (${s.sectorTicker} ${s.mtfTag}) • 1M RS +${s.rs_spy_1mo.toFixed(1)}%`;
        if (s.emInfo) {
          setupThesis = `OOS-Calibrated Scanner (${s.emInfo.score}/100): ${s.emInfo.tier_label || 'Emerging'} • Pivot $${s.emInfo.entry_pivot || s.emInfo.price}`;
        } else if (s.stage.includes('Early Stage 2')) {
          setupThesis = `Early Stage 2 Breakout (${s.sectorTicker} MTF Emerging) • +${s.dist_200sma.toFixed(1)}% vs 200MA`;
        } else if (s.sectorEmergingQualified) {
          setupThesis = `Calibrated MTF Turnaround (${s.sectorTicker}) • >50SMA + Accum ${s.udVol20d ? s.udVol20d.toFixed(2) + 'x' : ''}`;
        }
        return { ...s, pickScore: score, setupThesis, badgeColor: '#3b82f6' };
      })
      .sort((a, b) => b.pickScore - a.pickScore)
      .slice(0, 16);

    // 3. MEAN REVERSION & EXTENDED PULLBACK LEADERS (Extended Stage 2 Leaders on Controlled Dip / First MA Retest / Oversold Bounce)
    const meanReversionPicks = allStocks
      .filter(s => {
        if (!matchesSearch(s)) return false;
        if (isDecliningStage(s.stage)) return false;
        const isStructuralUptrend = s.stage.includes('Stage 2') || s.dist_200sma >= 6;
        if (!isStructuralUptrend) return false;

        // Condition A: Verified First MA Pullback in scanner
        const hasPullbackScan = Boolean(s.pbInfo);
        // Condition B: Extended leader (dist_200sma >= 10% or rs_spy_1mo >= 3%) experiencing a daily pullback or momentum breather
        const isExtendedDip = (s.dist_200sma >= 10 || s.rs_spy_1mo >= 3) && (
          s.perf < 0 ||
          s.momentum_text.includes('Oversold Bounce') ||
          s.momentum_text.includes('Momentum Fading') ||
          s.dQuad === 'Weakening' ||
          s.dQuad === 'Lagging' ||
          s.dy < 0
        );
        // Condition C: Macro M/W Leading sector in a Daily RRG pullback (Weakening/Lagging)
        const isMacroPullbackSector = (s.mQuad === 'Leading' || s.wQuad === 'Leading') && (s.dQuad === 'Weakening' || s.dQuad === 'Lagging' || s.dy < -0.5);

        return hasPullbackScan || isExtendedDip || isMacroPullbackSector;
      })
      .map(s => {
        const pbBonus = s.pbInfo ? 22 : 0;
        const bounceBonus = s.momentum_text.includes('Oversold Bounce') ? 16 : 0;
        const mtfDipBonus = (s.mQuad === 'Leading' || s.wQuad === 'Leading') && (s.dQuad === 'Weakening' || s.dy < 0) ? 14 : 0;
        const extStrengthBonus = Math.min(18, Math.max(0, s.dist_200sma * 0.45)) + Math.max(0, s.rs_spy_1mo * 1.1);
        const dipDepthBonus = s.perf < 0 ? Math.min(10, Math.abs(s.perf) * 2.5) : 2;
        const optSupportBonus = s.callPct >= 55 || s.netDelta > 0 ? 7 : 0;

        const score = pbBonus + bounceBonus + mtfDipBonus + extStrengthBonus + dipDepthBonus + optSupportBonus;

        let setupThesis = `Extended Leader (+${s.dist_200sma.toFixed(1)}% vs 200MA) • Mean-Reversion Dip`;
        if (s.pbInfo) {
          setupThesis = `${s.pbInfo.ma_tested} Retest (${s.pbInfo.volume_footprint || 'VDU'}) • Prior Impulse +${Number(s.pbInfo.impulse_gain_pct || 0).toFixed(0)}%`;
        } else if (s.momentum_text.includes('Oversold Bounce')) {
          setupThesis = `♻️ Oversold Mean-Reversion Bounce in Stage 2 (+${s.dist_200sma.toFixed(1)}% vs 200MA)`;
        } else if ((s.mQuad === 'Leading' || s.wQuad === 'Leading') && (s.dQuad === 'Weakening' || s.dy < 0)) {
          setupThesis = `Macro Leader (${s.sectorTicker} M:${QUAD_META[s.mQuad]?.short?.[0]}/W:${QUAD_META[s.wQuad]?.short?.[0]}) on Daily Breather`;
        } else if (s.perf < 0) {
          setupThesis = `Extended Stage 2 (+${s.dist_200sma.toFixed(1)}% vs 200MA) Pulling Back (${s.perf.toFixed(2)}% 1D)`;
        }
        return { ...s, pickScore: score, setupThesis, badgeColor: '#f59e0b' };
      })
      .sort((a, b) => b.pickScore - a.pickScore)
      .slice(0, 16);

    // 4. OVEREXTENDED / EXHAUSTION MEAN-REVERSION RISK WATCH (Stretched Far Above 200-SMA or Momentum Exhaustion)
    const extendedTrimPicks = allStocks
      .filter(s => {
        if (!matchesSearch(s)) return false;
        const isStretched = s.dist_200sma >= 20;
        const hasExhaustion = s.momentum_text.includes('Exhaustion') || s.curQuad === 'Weakening' || s.wQuad === 'Weakening';
        return isStretched || (s.dist_200sma >= 14 && hasExhaustion);
      })
      .map(s => {
        const exhaustBonus = s.momentum_text.includes('Exhaustion') ? 18 : 0;
        const weakQuadBonus = (s.curQuad === 'Weakening' || s.dQuad === 'Weakening') ? 10 : 0;
        const bearOptBonus = (s.callPct < 48 || s.netDelta < 0) ? 10 : 0;
        const score = (s.dist_200sma * 1.2) + exhaustBonus + weakQuadBonus + bearOptBonus;

        let setupThesis = `Stretched +${s.dist_200sma.toFixed(1)}% Above 200-SMA • Mean-Reversion Risk`;
        if (s.momentum_text.includes('Exhaustion') && s.dist_200sma >= 25) {
          setupThesis = `Climax Extension (+${s.dist_200sma.toFixed(1)}% vs 200MA) + MACD Exhaustion Cross`;
        } else if (s.curQuad === 'Weakening' || s.dQuad === 'Weakening') {
          setupThesis = `Extended (+${s.dist_200sma.toFixed(1)}% vs 200MA) in Weakening Sector (${s.sectorTicker})`;
        } else if (s.netDelta < 0) {
          setupThesis = `Extended (+${s.dist_200sma.toFixed(1)}% vs 200MA) + Dealer Put/Delta Hedging`;
        }
        return { ...s, pickScore: score, setupThesis, badgeColor: '#ef4444' };
      })
      .sort((a, b) => b.pickScore - a.pickScore)
      .slice(0, 16);

    return {
      mtfLeaders,
      emergingPicks,
      meanReversionPicks,
      extendedTrimPicks
    };
  }, [telemetryList, multiTimeframeFocusList, emergingLeadersList, optionsMap, pullbackScannerMap, emergingScannerMap, stockPickSearch, emergingCalibration, flaggedTickers]);

  // Selected sector for the Right-Hand Under-the-Hood Inspector
  const inspectedSector = useMemo(() => {
    if (!telemetryList.length) return null;
    if (hoveredSector) {
      const hovered = telemetryList.find(s => s.name === hoveredSector);
      if (hovered) return hovered;
    }
    if (selectedInspectorName) {
      const found = telemetryList.find(s => s.name === selectedInspectorName);
      if (found) return found;
    }
    return underHoodSummary?.topInflows?.[0] || telemetryList[0];
  }, [telemetryList, hoveredSector, selectedInspectorName, underHoodSummary]);

  // Filter visible sectors on RRG canvas
  const isSectorVisibleOnChart = (sec) => {
    if (soloMode && selectedInspectorName) {
      return sec.name === selectedInspectorName;
    }
    if (hiddenLines[sec.name]) return false;
    if (quickFilter === 'ALL' || quickFilter === 'GRID') return true;
    if (quickFilter === 'TOP5') return sec.rank <= 5;
    if (quickFilter === 'STEALTH_SYNC') return ['STEALTH_ACCUM', 'TRIPLE_CONFIRMED'].includes(sec.tripleCheck?.type);
    if (quickFilter === 'INFLOW_SURGE') {
      return underHoodSummary?.topInflows?.some(x => x.name === sec.name);
    }
    if (quickFilter === 'CROSSOVERS') return sec.hasCrossover;
    if (quickFilter === 'OPT_DIVERGENCE') return sec.confluence?.isDivergence;
    if (quickFilter === 'OPT_CONFIRMED') return sec.confluence?.isConfirmed;
    if (quickFilter === 'GROWTH') return sec.basket === 'Growth & Tech';
    if (quickFilter === 'CYCLICALS') return sec.basket === 'Cyclicals & Financials';
    if (quickFilter === 'DEFENSIVE') return sec.basket === 'Defensive & Yield';
    if (quickFilter === 'HARD_ASSETS') return sec.basket === 'Hard Assets & Energy';
    return true;
  };

  // Auto-score top Stock Picks with PBPE once telemetry loads
  const stockPicksTickers = useMemo(() => {
    const syms = new Set();
    telemetryList.forEach(sec => (sec.topStocksList || []).slice(0, 4).forEach(st => st?.ticker && syms.add(st.ticker)));
    return Array.from(syms);
  }, [telemetryList]);

  useEffect(() => {
    if (stockPicksTickers.length > 0 && Object.keys(picksPbpeMap).length === 0) {
      scoreStockPicksPbpe(stockPicksTickers);
    }
  }, [stockPicksTickers]);

  const handleExportLedgerCsv = () => {
    const headers = ['Rank', 'Sector', 'Ticker', 'Benchmark', 'Quadrant', 'TripleCheck', 'CrossingETA', 'Ratio', 'Mom', 'DeltaRatio', 'DeltaMom', 'CallPct', 'NetDelta', 'NetGEX', 'TopStocks'];
    const rows = [
      headers.join(','),
      ...sortedTableRows.map(s => [
        s.rank,
        `"${s.name}"`,
        s.ticker,
        benchmark,
        s.curQuad,
        `"${s.tripleCheck?.short || ''}"`,
        s.crossingTarget ? `${s.crossingTarget}~${s.crossingEtaDays}d` : '',
        s.x?.toFixed(2),
        s.y?.toFixed(2),
        s.dx?.toFixed(2),
        s.dy?.toFixed(2),
        s.callVolPct?.toFixed(1),
        Math.round(s.netDeltaFlow || 0),
        s.netGex?.toFixed(2),
        `"${s.topStocksStr}"`
      ].join(','))
    ];
    const blob = new Blob([rows.join('\n')], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `rrg_dashboard_${timeframe}_${benchmark.toLowerCase()}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  // Sorted & searched table rows
  const sortedTableRows = useMemo(() => {
    const q = tableSearch.trim().toLowerCase();
    const filtered = telemetryList.filter(sec => {
      if (!q) return true;
      return (
        sec.name.toLowerCase().includes(q) ||
        sec.ticker.toLowerCase().includes(q) ||
        sec.basket.toLowerCase().includes(q) ||
        sec.curQuad.toLowerCase().includes(q) ||
        sec.topStocksStr.toLowerCase().includes(q) ||
        (sec.confluence?.shortBadge || '').toLowerCase().includes(q)
      );
    });

    return filtered.sort((a, b) => {
      const av = a[tableSortField] ?? 0;
      const bv = b[tableSortField] ?? 0;
      return tableSortAsc ? av - bv : bv - av;
    });
  }, [telemetryList, tableSearch, tableSortField, tableSortAsc]);

  const handleSortClick = (field) => {
    if (tableSortField === field) {
      setTableSortAsc(!tableSortAsc);
    } else {
      setTableSortField(field);
      setTableSortAsc(field === 'rank');
    }
  };

  const toggleLine = (name) => {
    setHiddenLines(prev => ({ ...prev, [name]: !prev[name] }));
  };

  const timeframeLabel = {
    intraday: 'Intraday (15m Bars)',
    daily: 'Daily (Short-Term Sessions)',
    weekly: 'Weekly (Medium-Term Swing)',
    monthly: 'Monthly (Macro Structural)'
  }[timeframe] || timeframe;

  const sessionUnit = timeframe === 'intraday' ? 'Bars (15m)' : 'Sessions';

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '18px' }}>

      {/* =====================================================================
          1. TOP COMMAND HEADER & MULTI-SESSION + OPTIONS CONFLUENCE CONTROLS
      ===================================================================== */}
      <div className="glass-card" style={{
        padding: '18px 22px',
        background: 'linear-gradient(135deg, rgba(15, 23, 42, 0.92) 0%, rgba(9, 13, 22, 0.98) 100%)',
        border: '1px solid rgba(56, 189, 248, 0.25)',
        boxShadow: '0 10px 30px rgba(0, 0, 0, 0.45)'
      }}>
        <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: '14px', marginBottom: '16px' }}>
          <div>
            <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '8px' }}>
              <span style={{
                background: 'rgba(56, 189, 248, 0.15)',
                border: '1px solid rgba(56, 189, 248, 0.4)',
                color: '#38bdf8',
                padding: '3px 9px',
                borderRadius: '6px',
                fontSize: '0.7rem',
                fontWeight: 800,
                letterSpacing: '0.08em'
              }}>
                JDK RRG + OPTIONS DEALER FLOW CONFLUENCE
              </span>
              {underHoodSummary && (
                <span style={{
                  background: `${underHoodSummary.rotationColor}20`,
                  border: `1px solid ${underHoodSummary.rotationColor}66`,
                  color: underHoodSummary.rotationColor,
                  padding: '3px 10px',
                  borderRadius: '6px',
                  fontSize: '0.7rem',
                  fontWeight: 800,
                  letterSpacing: '0.06em'
                }}>
                  {underHoodSummary.rotationRegime}
                </span>
              )}
              {optionsSyncDate && (
                <span style={{
                  background: 'rgba(16, 185, 129, 0.14)',
                  border: '1px solid rgba(16, 185, 129, 0.35)',
                  color: '#10b981',
                  padding: '3px 9px',
                  borderRadius: '6px',
                  fontSize: '0.7rem',
                  fontWeight: 800,
                  fontFamily: 'monospace'
                }}>
                  OPTIONS GEX/Δ SYNC: {optionsSyncDate}
                </span>
              )}
              {data?.live_intraday?.active && (
                <span style={{
                  background: 'rgba(56, 189, 248, 0.14)',
                  border: '1px solid rgba(56, 189, 248, 0.35)',
                  color: '#7dd3fc',
                  padding: '3px 9px',
                  borderRadius: '6px',
                  fontSize: '0.7rem',
                  fontWeight: 800,
                  fontFamily: 'monospace'
                }}>
                  🟢 LIVE RTH ({data.live_intraday.updated_count} sym)
                </span>
              )}
            </div>
            <h1 style={{ margin: '6px 0 2px 0', fontSize: '1.45rem', color: '#f8fafc', display: 'flex', alignItems: 'center', gap: '8px' }}>
              <Compass size={22} color="#38bdf8" /> Institutional RRG Rotation & Options Flow Divergence Center
            </h1>
            <p style={{ margin: 0, fontSize: '0.84rem', color: '#94a3b8' }}>
              Cross-verifies multi-session RRG equity rotation (ΔX, ΔY vs {benchmark}) against Equal-Weight Breadth (RRG_SMA) and live Options Dealer Net Delta ($Δ), Call/Put Volume &amp; GEX across 27 ETFs.
            </p>
          </div>

          {/* Timeframe + Benchmark + Lookback + Trail Tail + Actions Controls */}
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px', alignItems: 'center' }}>
            {/* Multi-Benchmark Switcher (SPY | RSP | QQQ | IWM) */}
            <div style={{
              display: 'flex',
              alignItems: 'center',
              gap: '3px',
              background: 'rgba(9, 13, 22, 0.85)',
              padding: '4px 7px',
              borderRadius: '8px',
              border: '1px solid rgba(168, 85, 247, 0.35)'
            }} title="Switch JdK Relative Strength Benchmark (RSP strips mega-cap concentration)">
              <span style={{ fontSize: '0.68rem', color: '#c084fc', fontWeight: 800, marginRight: '3px' }}>BM:</span>
              {[
                { id: 'SPY', lbl: 'SPY' },
                { id: 'RSP', lbl: 'RSP (EW)' },
                { id: 'QQQ', lbl: 'QQQ' },
                { id: 'IWM', lbl: 'IWM' }
              ].map(bm => (
                <button
                  key={bm.id}
                  type="button"
                  onClick={() => { setBenchmark(bm.id); setReplayOffset(0); }}
                  disabled={timeframe === 'intraday' && bm.id !== 'SPY'}
                  style={{
                    background: benchmark === bm.id ? 'rgba(168, 85, 247, 0.25)' : 'transparent',
                    color: benchmark === bm.id ? '#e9d5ff' : '#94a3b8',
                    border: benchmark === bm.id ? '1px solid rgba(168, 85, 247, 0.55)' : '1px solid transparent',
                    padding: '4px 7px',
                    borderRadius: '5px',
                    fontSize: '0.72rem',
                    fontWeight: 800,
                    cursor: timeframe === 'intraday' && bm.id !== 'SPY' ? 'not-allowed' : 'pointer',
                    opacity: timeframe === 'intraday' && bm.id !== 'SPY' ? 0.45 : 1,
                    fontFamily: 'monospace'
                  }}
                >
                  {bm.lbl}
                </button>
              ))}
            </div>
            <div style={{
              display: 'flex',
              background: 'rgba(9, 13, 22, 0.85)',
              padding: '4px',
              borderRadius: '8px',
              border: '1px solid rgba(255,255,255,0.08)'
            }}>
              {[
                { id: 'intraday', label: '15m Intraday' },
                { id: 'daily', label: 'Daily' },
                { id: 'weekly', label: 'Weekly' },
                { id: 'monthly', label: 'Monthly' }
              ].map(tf => (
                <button
                  key={tf.id}
                  onClick={() => { setTimeframe(tf.id); setHiddenLines({}); }}
                  style={{
                    background: timeframe === tf.id ? 'linear-gradient(135deg, #0284c7, #2563eb)' : 'transparent',
                    color: timeframe === tf.id ? '#fff' : '#94a3b8',
                    border: 'none',
                    padding: '6px 12px',
                    borderRadius: '6px',
                    fontSize: '0.78rem',
                    fontWeight: 700,
                    cursor: 'pointer'
                  }}
                >
                  {tf.label}
                </button>
              ))}
            </div>

            <div style={{
              display: 'flex',
              alignItems: 'center',
              gap: '4px',
              background: 'rgba(9, 13, 22, 0.85)',
              padding: '4px 8px',
              borderRadius: '8px',
              border: '1px solid rgba(16, 185, 129, 0.25)'
            }}>
              <span style={{ fontSize: '0.7rem', color: '#94a3b8', fontWeight: 700, marginRight: '4px', textTransform: 'uppercase' }}>
                Flow Delta:
              </span>
              {[1, 3, 5, 10].map(n => (
                <button
                  key={n}
                  onClick={() => setLookback(n)}
                  style={{
                    background: lookback === n ? 'rgba(16, 185, 129, 0.22)' : 'transparent',
                    color: lookback === n ? '#10b981' : '#94a3b8',
                    border: lookback === n ? '1px solid rgba(16, 185, 129, 0.5)' : '1px solid transparent',
                    padding: '4px 8px',
                    borderRadius: '5px',
                    fontSize: '0.75rem',
                    fontWeight: 800,
                    cursor: 'pointer',
                    fontFamily: 'monospace'
                  }}
                >
                  {n}S
                </button>
              ))}
            </div>

            <div style={{
              display: 'flex',
              alignItems: 'center',
              gap: '4px',
              background: 'rgba(9, 13, 22, 0.85)',
              padding: '4px 8px',
              borderRadius: '8px',
              border: '1px solid rgba(255,255,255,0.08)'
            }}>
              <span style={{ fontSize: '0.7rem', color: '#94a3b8', fontWeight: 700, marginRight: '4px', textTransform: 'uppercase' }}>
                Trail Tail:
              </span>
              {[3, 5, 8, 15].map(t => (
                <button
                  key={t}
                  onClick={() => setTailLength(t)}
                  style={{
                    background: tailLength === t ? 'rgba(56, 189, 248, 0.2)' : 'transparent',
                    color: tailLength === t ? '#38bdf8' : '#94a3b8',
                    border: tailLength === t ? '1px solid rgba(56, 189, 248, 0.45)' : '1px solid transparent',
                    padding: '4px 8px',
                    borderRadius: '5px',
                    fontSize: '0.75rem',
                    fontWeight: 800,
                    cursor: 'pointer',
                    fontFamily: 'monospace'
                  }}
                >
                  {t}
                </button>
              ))}
            </div>

            <button
              type="button"
              onClick={() => setShowInfoGuide(v => !v)}
              style={{
                display: 'inline-flex', alignItems: 'center', gap: '5px',
                background: showInfoGuide ? 'rgba(56, 189, 248, 0.22)' : 'rgba(9, 13, 22, 0.85)',
                border: `1px solid ${showInfoGuide ? '#38bdf8' : 'rgba(148,163,184,0.28)'}`,
                color: showInfoGuide ? '#38bdf8' : '#e2e8f0',
                padding: '6px 10px', borderRadius: '8px', fontSize: '0.74rem', fontWeight: 700, cursor: 'pointer'
              }}
            >
              <Info size={14} /> Guide
            </button>

            <button
              type="button"
              onClick={handleExportLedgerCsv}
              style={{
                display: 'inline-flex', alignItems: 'center', gap: '5px',
                background: 'rgba(9, 13, 22, 0.85)',
                border: '1px solid rgba(148,163,184,0.28)',
                color: '#e2e8f0',
                padding: '6px 10px', borderRadius: '8px', fontSize: '0.74rem', fontWeight: 700, cursor: 'pointer'
              }}
              title="Download Quantitative Sector Ledger CSV"
            >
              <Download size={14} /> CSV
            </button>

            <button
              type="button"
              onClick={handleLiveSync}
              disabled={syncing}
              style={{
                display: 'inline-flex', alignItems: 'center', gap: '5px',
                background: 'rgba(16, 185, 129, 0.18)',
                border: '1px solid rgba(16, 185, 129, 0.5)',
                color: '#34d399',
                padding: '6px 11px', borderRadius: '8px', fontSize: '0.74rem', fontWeight: 800, cursor: 'pointer'
              }}
              title="Run live DuckDB + RTH quote sync on sector_flow.json"
            >
              <RefreshCw size={14} className={syncing ? 'sc-spin' : ''} /> {syncing ? 'Syncing...' : 'Live Sync'}
            </button>
          </div>
        </div>

        {/* Info Guide Drawer */}
        {showInfoGuide && (
          <div style={{ marginBottom: '14px' }}>
            <TerminalInfoGuide
              title="RRG Dashboard Institutional Guide"
              accentColor="#38bdf8"
              tabs={RRG_DASHBOARD_GUIDE_TABS}
              onClose={() => setShowInfoGuide(false)}
            />
          </div>
        )}

        {/* Executive "Under the Hood" Narrative Synthesis */}
        {underHoodSummary && (
          <div style={{
            background: 'rgba(15, 23, 42, 0.75)',
            border: '1px solid rgba(255, 255, 255, 0.08)',
            borderLeft: `4px solid ${underHoodSummary.rotationColor}`,
            borderRadius: '8px',
            padding: '12px 16px',
            marginBottom: '16px',
            display: 'grid',
            gridTemplateColumns: '1.8fr 1fr',
            gap: '16px',
            alignItems: 'center'
          }}>
            <div>
              <div style={{ fontSize: '0.72rem', fontWeight: 800, color: '#38bdf8', textTransform: 'uppercase', letterSpacing: '0.07em', marginBottom: '4px' }}>
                🔍 Under-the-Hood Equity + Options Synthesis (Last {lookback} {sessionUnit})
              </div>
              <div style={{ fontSize: '0.85rem', color: '#e2e8f0', lineHeight: 1.55 }}>
                Over the last <strong>{lookback} {sessionUnit.toLowerCase()}</strong>, RRG velocity surged in{' '}
                <strong style={{ color: '#10b981' }}>
                  {underHoodSummary.topInflows.slice(0, 3).map(s => `${s.name} (${s.ticker})`).join(', ')}
                </strong>
                {' '}while bleeding in{' '}
                <strong style={{ color: '#f87171' }}>
                  {underHoodSummary.topOutflows.slice(0, 3).map(s => `${s.name} (${s.ticker})`).join(', ')}
                </strong>.
                {underHoodSummary.bearishDivergences.length > 0 && (
                  <span>
                    {' '}⚠️ <strong>Hollow Rally Alert:</strong>{' '}
                    <span style={{ color: '#fbbf24', fontWeight: 700 }}>
                      {underHoodSummary.bearishDivergences.slice(0, 3).map(s => `${s.ticker} (${s.callVolPct.toFixed(0)}% Call / ${formatDollarFlow(s.netDeltaFlow)} Δ)`).join(', ')}
                    </span>{' '}
                    are Leading on RRG but facing heavy institutional put hedging.
                  </span>
                )}
                {underHoodSummary.bullishDivergences.length > 0 && (
                  <span>
                    {' '}🎣 <strong>Smart-Money Dip Buying:</strong>{' '}
                    <span style={{ color: '#38bdf8', fontWeight: 700 }}>
                      {underHoodSummary.bullishDivergences.slice(0, 3).map(s => `${s.ticker} (${s.callVolPct.toFixed(0)}% Call / ${formatDollarFlow(s.netDeltaFlow)} Δ)`).join(', ')}
                    </span>{' '}
                    are pulling back on RRG while institutions aggressively accumulate calls.
                  </span>
                )}
              </div>
            </div>

            {/* Offensive vs Defensive Capital Flow Tug-of-War Meter */}
            <div style={{
              background: 'rgba(9, 13, 22, 0.75)',
              padding: '10px 14px',
              borderRadius: '8px',
              border: '1px solid rgba(255,255,255,0.06)'
            }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.72rem', fontWeight: 700, marginBottom: '6px' }}>
                <span style={{ color: '#38bdf8' }}>⚡ Offensive Flow: {underHoodSummary.offensiveFlow >= 0 ? '+' : ''}{underHoodSummary.offensiveFlow.toFixed(1)}</span>
                <span style={{ color: '#10b981' }}>🛡️ Defensive/Hard Flow: {underHoodSummary.defensiveFlow >= 0 ? '+' : ''}{underHoodSummary.defensiveFlow.toFixed(1)}</span>
              </div>
              {(() => {
                const clamped = Math.max(-20, Math.min(20, underHoodSummary.netRiskSpread));
                const offPct = Math.round(50 + (clamped / 20) * 40);
                return (
                  <div style={{ width: '100%', height: '8px', background: 'rgba(16, 185, 129, 0.35)', borderRadius: '999px', overflow: 'hidden', display: 'flex' }}>
                    <div style={{ width: `${offPct}%`, background: 'linear-gradient(90deg, #0284c7, #38bdf8)', height: '100%', transition: 'width 0.3s ease' }} />
                  </div>
                );
              })()}
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.68rem', color: '#94a3b8', marginTop: '5px' }}>
                <span>Confirmed: <strong style={{ color: '#10b981' }}>{underHoodSummary.confirmedBullish.length + underHoodSummary.confirmedBearish.length}</strong></span>
                <span>Bear Div: <strong style={{ color: '#f59e0b' }}>{underHoodSummary.bearishDivergences.length}</strong></span>
                <span>Bull Div: <strong style={{ color: '#38bdf8' }}>{underHoodSummary.bullishDivergences.length}</strong></span>
                <span>Crossovers: <strong style={{ color: '#a855f7' }}>{underHoodSummary.crossovers.length}</strong></span>
              </div>
            </div>
          </div>
        )}

        {/* 4 Institutional Capital Basket Telemetry Cards */}
        {underHoodSummary && (
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(230px, 1fr))', gap: '12px' }}>
            {underHoodSummary.baskets.map((b, i) => {
              const isPos = b.avgFlow >= 0;
              return (
                <div
                  key={b.name}
                  onClick={() => {
                    const filterKey = {
                      'Growth & Tech': 'GROWTH',
                      'Cyclicals & Financials': 'CYCLICALS',
                      'Defensive & Yield': 'DEFENSIVE',
                      'Hard Assets & Energy': 'HARD_ASSETS'
                    }[b.name];
                    setQuickFilter(prev => prev === filterKey ? 'ALL' : filterKey);
                  }}
                  style={{
                    cursor: 'pointer',
                    background: 'rgba(15, 23, 42, 0.72)',
                    borderTop: `3px solid ${b.color}`,
                    borderRight: `1px solid ${isPos ? 'rgba(16, 185, 129, 0.3)' : 'rgba(239, 68, 68, 0.25)'}`,
                    borderBottom: `1px solid ${isPos ? 'rgba(16, 185, 129, 0.3)' : 'rgba(239, 68, 68, 0.25)'}`,
                    borderLeft: `1px solid ${isPos ? 'rgba(16, 185, 129, 0.3)' : 'rgba(239, 68, 68, 0.25)'}`,
                    borderRadius: '8px',
                    padding: '11px 14px'
                  }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '6px' }}>
                    <span style={{ fontSize: '0.78rem', fontWeight: 800, color: '#f8fafc' }}>
                      #{i + 1} {b.name}
                    </span>
                    <span style={{
                      fontSize: '0.7rem',
                      fontWeight: 800,
                      fontFamily: 'monospace',
                      padding: '2px 6px',
                      borderRadius: '4px',
                      background: isPos ? 'rgba(16, 185, 129, 0.16)' : 'rgba(239, 68, 68, 0.16)',
                      color: isPos ? '#10b981' : '#f87171'
                    }}>
                      RRG {b.avgFlow >= 0 ? '+' : ''}{b.avgFlow.toFixed(1)}
                    </span>
                  </div>

                  <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.72rem', color: '#94a3b8', fontFamily: 'monospace', marginBottom: '5px' }}>
                    <span>ΔRatio: <strong style={{ color: b.avgDx >= 0 ? '#10b981' : '#f87171' }}>{b.avgDx >= 0 ? '+' : ''}{b.avgDx.toFixed(1)}</strong></span>
                    <span>ΔMom: <strong style={{ color: b.avgDy >= 0 ? '#10b981' : '#f87171' }}>{b.avgDy >= 0 ? '+' : ''}{b.avgDy.toFixed(1)}</strong></span>
                    <span>Avg Call: <strong style={{ color: b.avgCallPct >= 52 ? '#10b981' : '#f59e0b' }}>{b.avgCallPct.toFixed(0)}%</strong></span>
                  </div>

                    <div style={{ fontSize: '0.71rem', color: '#64748b', display: 'flex', justifyContent: 'space-between', fontFamily: 'monospace' }}>
                    <span>Opt Net Δ: <strong style={{ color: b.totalNetDelta >= 0 ? '#10b981' : '#f87171' }}>{formatDollarFlow(b.totalNetDelta)}</strong></span>
                    <span>Top: <strong style={{ color: '#38bdf8' }}>{b.bestMember?.ticker}</strong></span>
                  </div>
                </div>
              );
            })}
          </div>
        )}

        {/* Automated Relative Long/Short Pair-Trade Strip */}
        {underHoodSummary?.pairTrades?.length > 0 && (
          <div style={{
            marginTop: '12px',
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))',
            gap: '10px'
          }}>
            {underHoodSummary.pairTrades.map((pt, pi) => (
              <div
                key={`pair-${pi}`}
                onClick={() => setSelectedInspectorName(pt.longName)}
                style={{
                  cursor: 'pointer',
                  background: 'rgba(9, 13, 22, 0.78)',
                  border: '1px solid rgba(56, 189, 248, 0.25)',
                  borderRadius: '8px',
                  padding: '8px 12px',
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  gap: '8px'
                }}
              >
                <div>
                  <div style={{ fontSize: '0.66rem', color: '#38bdf8', fontWeight: 800, letterSpacing: '0.05em' }}>
                    ⚖️ RELATIVE PAIR TRADE #{pi + 1}
                  </div>
                  <div style={{ fontSize: '0.78rem', fontWeight: 800, marginTop: '2px' }}>
                    <span style={{ color: '#10b981' }}>LONG {pt.longTicker}</span>
                    <span style={{ color: '#64748b', margin: '0 5px' }}>/</span>
                    <span style={{ color: '#f87171' }}>SHORT {pt.shortTicker}</span>
                  </div>
                  <div style={{ fontSize: '0.67rem', color: '#94a3b8' }}>{pt.thesis}</div>
                </div>
                <div style={{ textAlign: 'right', fontFamily: 'monospace', fontSize: '0.72rem' }}>
                  <div style={{ color: '#38bdf8', fontWeight: 800 }}>ΔSpread +{pt.dxSpread}</div>
                  <div style={{ color: pt.optSpread >= 0 ? '#10b981' : '#f87171', fontSize: '0.67rem' }}>
                    OptΔ {formatDollarFlow(pt.optSpread)}
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* =====================================================================
          2. OPTIONS FLOW vs. RRG ROTATION DIVERGENCE & CONFIRMATION RADAR
      ===================================================================== */}
      {underHoodSummary && (
        <div className="glass-card" style={{
          padding: '18px 20px',
          border: '1px solid rgba(245, 158, 11, 0.28)',
          background: 'linear-gradient(180deg, rgba(15, 23, 42, 0.9) 0%, rgba(9, 13, 22, 0.95) 100%)'
        }}>
          <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: '10px', marginBottom: '12px' }}>
            <div>
              <h2 style={{ margin: 0, fontSize: '1.15rem', color: '#f8fafc', display: 'flex', alignItems: 'center', gap: '8px' }}>
                <ShieldAlert size={20} color="#f59e0b" /> RRG Equity Flow vs. Institutional Options Order Flow — Divergence & Confirmation Radar
              </h2>
              <p style={{ margin: '3px 0 0 0', fontSize: '0.8rem', color: '#94a3b8' }}>
                Exposes where options dealer delta ($Δ), Call/Put volume ratios, and 5D Open Interest either <strong>confirm</strong> or <strong>contradict</strong> the visible RRG sector trajectory.
              </p>
            </div>
            <div style={{ display: 'flex', gap: '8px' }}>
              <button
                onClick={() => setQuickFilter(prev => prev === 'OPT_DIVERGENCE' ? 'ALL' : 'OPT_DIVERGENCE')}
                style={{
                  background: quickFilter === 'OPT_DIVERGENCE' ? 'rgba(245, 158, 11, 0.25)' : 'rgba(15, 23, 42, 0.8)',
                  color: '#fbbf24',
                  border: '1px solid rgba(245, 158, 11, 0.45)',
                  borderRadius: '6px',
                  padding: '5px 11px',
                  fontSize: '0.74rem',
                  fontWeight: 800,
                  cursor: 'pointer'
                }}
              >
                {quickFilter === 'OPT_DIVERGENCE' ? 'Showing Divergences on RRG ✓' : 'Isolate Divergences on RRG'}
              </button>
              <button
                onClick={() => setQuickFilter(prev => prev === 'OPT_CONFIRMED' ? 'ALL' : 'OPT_CONFIRMED')}
                style={{
                  background: quickFilter === 'OPT_CONFIRMED' ? 'rgba(16, 185, 129, 0.25)' : 'rgba(15, 23, 42, 0.8)',
                  color: '#10b981',
                  border: '1px solid rgba(16, 185, 129, 0.45)',
                  borderRadius: '6px',
                  padding: '5px 11px',
                  fontSize: '0.74rem',
                  fontWeight: 800,
                  cursor: 'pointer'
                }}
              >
                {quickFilter === 'OPT_CONFIRMED' ? 'Showing Confirmed on RRG ✓' : 'Isolate Confirmed on RRG'}
              </button>
            </div>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(290px, 1fr))', gap: '14px' }}>

            {/* Card 1: Bearish Options Divergence (Hollow Rally / Put Hedging into Strength) */}
            <div style={{
              background: 'rgba(245, 158, 11, 0.07)',
              border: '1px solid rgba(245, 158, 11, 0.35)',
              borderRadius: '10px',
              padding: '14px'
            }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '6px' }}>
                <h3 style={{ margin: 0, fontSize: '0.92rem', color: '#fbbf24' }}>
                  ⚠️ Bearish Divergence (Put Hedge into Strength)
                </h3>
                <span style={{ fontSize: '0.68rem', background: 'rgba(245, 158, 11, 0.2)', color: '#fbbf24', padding: '2px 7px', borderRadius: '999px', fontWeight: 800 }}>
                  {underHoodSummary.bearishDivergences.length} ALERTS
                </span>
              </div>
              <p style={{ fontSize: '0.74rem', color: '#94a3b8', marginBottom: '10px' }}>
                Sector is <strong>Leading/Improving on RRG</strong>, but options flow shows heavy Put buying & negative Net Delta (institutions hedging or distributing into strength).
              </p>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '7px', maxHeight: '260px', overflowY: 'auto' }}>
                {underHoodSummary.bearishDivergences.length === 0 ? (
                  <span style={{ fontSize: '0.78rem', color: '#64748b' }}>No hollow-rally put divergences detected.</span>
                ) : (
                  underHoodSummary.bearishDivergences.map(sec => (
                    <div
                      key={sec.name}
                      onClick={() => { setSelectedInspectorName(sec.name); setModalData(sec); }}
                      onMouseEnter={() => setHoveredSector(sec.name)}
                      onMouseLeave={() => setHoveredSector(null)}
                      style={{
                        cursor: 'pointer',
                        background: 'rgba(15, 23, 42, 0.78)',
                        border: '1px solid rgba(245, 158, 11, 0.3)',
                        borderRadius: '7px',
                        padding: '8px 10px'
                      }}
                    >
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: '0.8rem' }}>
                        <strong style={{ color: '#f8fafc' }}>{sec.name} <span style={{ color: '#fbbf24', fontFamily: 'monospace' }}>({sec.ticker})</span></strong>
                        <span style={{ fontSize: '0.7rem', color: '#10b981', fontWeight: 700 }}>RRG: {sec.curQuad}</span>
                      </div>
                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.72rem', fontFamily: 'monospace', color: '#f87171', marginTop: '3px', fontWeight: 700 }}>
                        <span>Calls: {sec.callVolPct.toFixed(1)}% (PCR {sec.pcrVol.toFixed(2)})</span>
                        <span>Net Δ: {formatDollarFlow(sec.netDeltaFlow)}</span>
                      </div>
                      <div style={{ fontSize: '0.69rem', color: '#94a3b8', marginTop: '3px' }}>
                        5D Call OI: <strong style={{ color: sec.netCallOi5d >= 0 ? '#10b981' : '#f87171' }}>{formatSignedInt(sec.netCallOi5d)}</strong> • GEX: <strong>{sec.netGex >= 0 ? '+' : ''}{sec.netGex.toFixed(1)}M</strong>
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>

            {/* Card 2: Bullish Options Divergence (Smart-Money Call Buying on RRG Pullback) */}
            <div style={{
              background: 'rgba(56, 189, 248, 0.07)',
              border: '1px solid rgba(56, 189, 248, 0.35)',
              borderRadius: '10px',
              padding: '14px'
            }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '6px' }}>
                <h3 style={{ margin: 0, fontSize: '0.92rem', color: '#38bdf8' }}>
                  🎣 Bullish Divergence (Call Buying on RRG Dip)
                </h3>
                <span style={{ fontSize: '0.68rem', background: 'rgba(56, 189, 248, 0.2)', color: '#38bdf8', padding: '2px 7px', borderRadius: '999px', fontWeight: 800 }}>
                  {underHoodSummary.bullishDivergences.length} SIGNALS
                </span>
              </div>
              <p style={{ fontSize: '0.74rem', color: '#94a3b8', marginBottom: '10px' }}>
                Sector is <strong>pulling back or Lagging on RRG</strong>, but smart-money options traders are sweeping Calls & forcing positive dealer delta buying.
              </p>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '7px', maxHeight: '260px', overflowY: 'auto' }}>
                {underHoodSummary.bullishDivergences.length === 0 ? (
                  <span style={{ fontSize: '0.78rem', color: '#64748b' }}>No smart-money dip call divergences detected.</span>
                ) : (
                  underHoodSummary.bullishDivergences.map(sec => (
                    <div
                      key={sec.name}
                      onClick={() => { setSelectedInspectorName(sec.name); setModalData(sec); }}
                      onMouseEnter={() => setHoveredSector(sec.name)}
                      onMouseLeave={() => setHoveredSector(null)}
                      style={{
                        cursor: 'pointer',
                        background: 'rgba(15, 23, 42, 0.78)',
                        border: '1px solid rgba(56, 189, 248, 0.3)',
                        borderRadius: '7px',
                        padding: '8px 10px'
                      }}
                    >
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: '0.8rem' }}>
                        <strong style={{ color: '#f8fafc' }}>{sec.name} <span style={{ color: '#38bdf8', fontFamily: 'monospace' }}>({sec.ticker})</span></strong>
                        <span style={{ fontSize: '0.7rem', color: '#f59e0b', fontFamily: 'monospace' }}>RRG ΔMom: {sec.dy.toFixed(1)}</span>
                      </div>
                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.72rem', fontFamily: 'monospace', color: '#10b981', marginTop: '3px', fontWeight: 700 }}>
                        <span>Calls: {sec.callVolPct.toFixed(1)}% (PCR {sec.pcrVol.toFixed(2)})</span>
                        <span>Net Δ: {formatDollarFlow(sec.netDeltaFlow)}</span>
                      </div>
                      <div style={{ fontSize: '0.69rem', color: '#94a3b8', marginTop: '3px' }}>
                        5D Call OI: <strong style={{ color: sec.netCallOi5d >= 0 ? '#10b981' : '#cbd5e1' }}>{formatSignedInt(sec.netCallOi5d)}</strong> • Signal: <strong style={{ color: '#38bdf8' }}>{sec.opt?.flow_signal_badge || 'Call Inflow'}</strong>
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>

            {/* Card 3: Confirmed Bullish Confluence (RRG + Options Call Alignment) */}
            <div style={{
              background: 'rgba(16, 185, 129, 0.07)',
              border: '1px solid rgba(16, 185, 129, 0.35)',
              borderRadius: '10px',
              padding: '14px'
            }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '6px' }}>
                <h3 style={{ margin: 0, fontSize: '0.92rem', color: '#10b981' }}>
                  ✅ Confirmed Bullish (RRG + Options Aligned)
                </h3>
                <span style={{ fontSize: '0.68rem', background: 'rgba(16, 185, 129, 0.2)', color: '#10b981', padding: '2px 7px', borderRadius: '999px', fontWeight: 800 }}>
                  {underHoodSummary.confirmedBullish.length} CONFIRMED
                </span>
              </div>
              <p style={{ fontSize: '0.74rem', color: '#94a3b8', marginBottom: '10px' }}>
                Highest-conviction leadership: RRG trend/momentum is expanding <strong>AND</strong> options dealers are net buying underlying shares on call flow.
              </p>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '7px', maxHeight: '260px', overflowY: 'auto' }}>
                {underHoodSummary.confirmedBullish.length === 0 ? (
                  <span style={{ fontSize: '0.78rem', color: '#64748b' }}>No sectors currently have dual bullish confirmation.</span>
                ) : (
                  underHoodSummary.confirmedBullish.map(sec => (
                    <div
                      key={sec.name}
                      onClick={() => { setSelectedInspectorName(sec.name); setModalData(sec); }}
                      onMouseEnter={() => setHoveredSector(sec.name)}
                      onMouseLeave={() => setHoveredSector(null)}
                      style={{
                        cursor: 'pointer',
                        background: 'rgba(15, 23, 42, 0.78)',
                        border: '1px solid rgba(16, 185, 129, 0.3)',
                        borderRadius: '7px',
                        padding: '8px 10px'
                      }}
                    >
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: '0.8rem' }}>
                        <strong style={{ color: '#f8fafc' }}>{sec.name} <span style={{ color: '#10b981', fontFamily: 'monospace' }}>({sec.ticker})</span></strong>
                        <span style={{ fontSize: '0.7rem', color: '#10b981', fontFamily: 'monospace', fontWeight: 700 }}>
                          RRG Δ: {sec.flowScore >= 0 ? '+' : ''}{sec.flowScore.toFixed(1)}
                        </span>
                      </div>
                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.72rem', fontFamily: 'monospace', color: '#10b981', marginTop: '3px', fontWeight: 700 }}>
                        <span>Calls: {sec.callVolPct.toFixed(1)}% (PCR {sec.pcrVol.toFixed(2)})</span>
                        <span>Net Δ: {formatDollarFlow(sec.netDeltaFlow)}</span>
                      </div>
                      <div style={{ fontSize: '0.69rem', color: '#94a3b8', marginTop: '3px' }}>
                        GEX: <strong style={{ color: sec.netGex >= 0 ? '#10b981' : '#f59e0b' }}>{sec.netGex >= 0 ? '+' : ''}{sec.netGex.toFixed(1)}M</strong> • Leaders: <strong style={{ color: '#38bdf8' }}>{sec.topStocksStr}</strong>
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>

            {/* Card 4: Confirmed Bearish Breakdown (RRG Outflow + Put/Negative GEX Cascade) */}
            <div style={{
              background: 'rgba(239, 68, 68, 0.07)',
              border: '1px solid rgba(239, 68, 68, 0.35)',
              borderRadius: '10px',
              padding: '14px'
            }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '6px' }}>
                <h3 style={{ margin: 0, fontSize: '0.92rem', color: '#f87171' }}>
                  🩸 Confirmed Bearish (RRG + Put/Neg-GEX Cascade)
                </h3>
                <span style={{ fontSize: '0.68rem', background: 'rgba(239, 68, 68, 0.2)', color: '#f87171', padding: '2px 7px', borderRadius: '999px', fontWeight: 800 }}>
                  {underHoodSummary.confirmedBearish.length} BREAKDOWNS
                </span>
              </div>
              <p style={{ fontSize: '0.74rem', color: '#94a3b8', marginBottom: '10px' }}>
                Maximum institutional pressure: RRG relative strength is collapsing <strong>AND</strong> options dealers face heavy put sweeps / negative gamma.
              </p>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '7px', maxHeight: '260px', overflowY: 'auto' }}>
                {underHoodSummary.confirmedBearish.length === 0 ? (
                  <span style={{ fontSize: '0.78rem', color: '#64748b' }}>No confirmed dual-bearish breakdowns.</span>
                ) : (
                  underHoodSummary.confirmedBearish.map(sec => (
                    <div
                      key={sec.name}
                      onClick={() => { setSelectedInspectorName(sec.name); setModalData(sec); }}
                      onMouseEnter={() => setHoveredSector(sec.name)}
                      onMouseLeave={() => setHoveredSector(null)}
                      style={{
                        cursor: 'pointer',
                        background: 'rgba(15, 23, 42, 0.78)',
                        border: '1px solid rgba(239, 68, 68, 0.3)',
                        borderRadius: '7px',
                        padding: '8px 10px'
                      }}
                    >
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: '0.8rem' }}>
                        <strong style={{ color: '#f8fafc' }}>{sec.name} <span style={{ color: '#f87171', fontFamily: 'monospace' }}>({sec.ticker})</span></strong>
                        <span style={{ fontSize: '0.7rem', color: '#f87171', fontFamily: 'monospace', fontWeight: 700 }}>
                          RRG Δ: {sec.flowScore.toFixed(1)}
                        </span>
                      </div>
                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.72rem', fontFamily: 'monospace', color: '#f87171', marginTop: '3px', fontWeight: 700 }}>
                        <span>Calls: {sec.callVolPct.toFixed(1)}% (PCR {sec.pcrVol.toFixed(2)})</span>
                        <span>Net Δ: {formatDollarFlow(sec.netDeltaFlow)}</span>
                      </div>
                      <div style={{ fontSize: '0.69rem', color: '#94a3b8', marginTop: '3px' }}>
                        Dealer GEX: <strong style={{ color: sec.netGex < 0 ? '#ef4444' : '#cbd5e1' }}>{sec.netGex.toFixed(1)}M</strong> • 5D Call OI: <strong>{formatSignedInt(sec.netCallOi5d)}</strong>
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>

          </div>
        </div>
      )}

      {/* =====================================================================
          3. MULTI-SESSION UNDER-THE-HOOD PULSE (CROSSOVERS, SURGES, DRAINS)
      ===================================================================== */}
      {underHoodSummary && (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))', gap: '16px' }}>

          {/* Panel A: Fresh Quadrant Crossovers */}
          <div className="glass-card" style={{ padding: '16px 18px', border: '1px solid rgba(56, 189, 248, 0.22)' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '10px' }}>
              <h3 style={{ margin: 0, fontSize: '0.95rem', color: '#f8fafc', display: 'flex', alignItems: 'center', gap: '7px' }}>
                <Zap size={17} color="#38bdf8" /> Quadrant Crossovers (Last {lookback} {sessionUnit})
              </h3>
              <span style={{ fontSize: '0.72rem', background: 'rgba(56, 189, 248, 0.15)', color: '#38bdf8', padding: '2px 8px', borderRadius: '999px', fontWeight: 800 }}>
                {underHoodSummary.crossovers.length} Shifts
              </span>
            </div>
            <p style={{ fontSize: '0.76rem', color: '#94a3b8', margin: '0 0 10px 0' }}>
              Sectors that structurally changed RRG quadrants between {lookback} {sessionUnit.toLowerCase()} ago and today.
            </p>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '7px', maxHeight: '250px', overflowY: 'auto' }}>
              {underHoodSummary.crossovers.length === 0 ? (
                <div style={{ padding: '18px', textAlign: 'center', color: '#64748b', fontSize: '0.82rem' }}>
                  No quadrant crossovers over the last {lookback} {sessionUnit.toLowerCase()}. Try increasing Flow Delta to 5S or 10S.
                </div>
              ) : (
                underHoodSummary.crossovers.map(sec => {
                  const fromStyle = QUAD_META[sec.prevQuad] || QUAD_META.Unknown;
                  const toStyle = QUAD_META[sec.curQuad] || QUAD_META.Unknown;
                  return (
                    <div
                      key={sec.name}
                      onClick={() => { setSelectedInspectorName(sec.name); setModalData(sec); }}
                      onMouseEnter={() => setHoveredSector(sec.name)}
                      onMouseLeave={() => setHoveredSector(null)}
                      style={{
                        cursor: 'pointer',
                        background: 'rgba(15, 23, 42, 0.72)',
                        border: `1px solid ${toStyle.border}`,
                        borderRadius: '7px',
                        padding: '8px 10px',
                        display: 'flex',
                        justifyContent: 'space-between',
                        alignItems: 'center'
                      }}
                    >
                      <div>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                          <strong style={{ color: '#f8fafc', fontSize: '0.83rem' }}>{sec.name}</strong>
                          <span style={{ color: '#38bdf8', fontSize: '0.74rem', fontFamily: 'monospace', fontWeight: 700 }}>({sec.ticker})</span>
                        </div>
                        <div style={{ fontSize: '0.7rem', color: '#64748b', marginTop: '2px' }}>
                          Crossed <span style={{ color: '#cbd5e1', fontFamily: 'monospace' }}>{sec.crossoverDetail?.date}</span> • <span style={{ color: sec.confluence.color, fontWeight: 700 }}>{sec.confluence.shortBadge}</span>
                        </div>
                      </div>

                      <div style={{ display: 'flex', alignItems: 'center', gap: '5px' }}>
                        <span style={{ fontSize: '0.67rem', padding: '2px 6px', borderRadius: '4px', background: fromStyle.bg, color: fromStyle.color, fontWeight: 700 }}>
                          {fromStyle.short}
                        </span>
                        <span style={{ color: '#94a3b8', fontSize: '0.75rem' }}>➔</span>
                        <span style={{ fontSize: '0.67rem', padding: '2px 6px', borderRadius: '4px', background: toStyle.bg, color: toStyle.color, border: `1px solid ${toStyle.border}`, fontWeight: 800 }}>
                          {toStyle.short}
                        </span>
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </div>

          {/* Panel B: Top 5 Multi-Session Institutional Inflow Velocity */}
          <div className="glass-card" style={{ padding: '16px 18px', border: '1px solid rgba(16, 185, 129, 0.25)' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '10px' }}>
              <h3 style={{ margin: 0, fontSize: '0.95rem', color: '#10b981', display: 'flex', alignItems: 'center', gap: '7px' }}>
                <TrendingUp size={17} color="#10b981" /> Top RRG Inflow Velocity (Last {lookback} {sessionUnit})
              </h3>
              <span style={{ fontSize: '0.72rem', background: 'rgba(16, 185, 129, 0.15)', color: '#10b981', padding: '2px 8px', borderRadius: '999px', fontWeight: 800 }}>
                ACCUMULATION
              </span>
            </div>
            <p style={{ fontSize: '0.76rem', color: '#94a3b8', margin: '0 0 10px 0' }}>
              Sectors capturing the strongest positive RS-Ratio + RS-Momentum expansion under the hood.
            </p>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '7px' }}>
              {underHoodSummary.topInflows.map((sec, idx) => (
                <div
                  key={sec.name}
                  onClick={() => { setSelectedInspectorName(sec.name); setModalData(sec); }}
                  onMouseEnter={() => setHoveredSector(sec.name)}
                  onMouseLeave={() => setHoveredSector(null)}
                  style={{
                    cursor: 'pointer',
                    background: 'rgba(15, 23, 42, 0.72)',
                    border: '1px solid rgba(16, 185, 129, 0.22)',
                    borderRadius: '7px',
                    padding: '8px 10px'
                  }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: '0.82rem' }}>
                    <div>
                      <span style={{ color: '#10b981', fontWeight: 800, marginRight: '6px', fontFamily: 'monospace' }}>#{idx + 1}</span>
                      <strong style={{ color: '#f8fafc' }}>{sec.name}</strong>
                      <span style={{ color: '#38bdf8', fontSize: '0.73rem', marginLeft: '5px', fontFamily: 'monospace' }}>({sec.ticker})</span>
                    </div>
                    <div style={{ fontFamily: 'monospace', fontSize: '0.76rem', fontWeight: 800, color: '#10b981' }}>
                      ΔRatio {sec.dx >= 0 ? '+' : ''}{sec.dx.toFixed(1)} | ΔMom {sec.dy >= 0 ? '+' : ''}{sec.dy.toFixed(1)}
                    </div>
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: '4px', fontSize: '0.7rem', color: '#94a3b8' }}>
                    <span style={{ color: sec.confluence.color, fontWeight: 700 }}>{sec.confluence.shortBadge}</span>
                    <span style={{ fontFamily: 'monospace' }}>Call: <strong>{sec.callVolPct.toFixed(0)}%</strong> • Net Δ: <strong style={{ color: sec.netDeltaFlow >= 0 ? '#10b981' : '#f87171' }}>{formatDollarFlow(sec.netDeltaFlow)}</strong></span>
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Panel C: Top 5 Multi-Session Institutional Outflow / Distribution */}
          <div className="glass-card" style={{ padding: '16px 18px', border: '1px solid rgba(239, 68, 68, 0.25)' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '10px' }}>
              <h3 style={{ margin: 0, fontSize: '0.95rem', color: '#f87171', display: 'flex', alignItems: 'center', gap: '7px' }}>
                <TrendingDown size={17} color="#f87171" /> Heavy RRG Outflow & Rollovers (Last {lookback} {sessionUnit})
              </h3>
              <span style={{ fontSize: '0.72rem', background: 'rgba(239, 68, 68, 0.15)', color: '#f87171', padding: '2px 8px', borderRadius: '999px', fontWeight: 800 }}>
                DISTRIBUTION
              </span>
            </div>
            <p style={{ fontSize: '0.76rem', color: '#94a3b8', margin: '0 0 10px 0' }}>
              Sectors suffering the sharpest relative trend & momentum bleed over the last {lookback} {sessionUnit.toLowerCase()}.
            </p>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '7px' }}>
              {underHoodSummary.topOutflows.map((sec, idx) => (
                <div
                  key={sec.name}
                  onClick={() => { setSelectedInspectorName(sec.name); setModalData(sec); }}
                  onMouseEnter={() => setHoveredSector(sec.name)}
                  onMouseLeave={() => setHoveredSector(null)}
                  style={{
                    cursor: 'pointer',
                    background: 'rgba(15, 23, 42, 0.72)',
                    border: '1px solid rgba(239, 68, 68, 0.22)',
                    borderRadius: '7px',
                    padding: '8px 10px'
                  }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: '0.82rem' }}>
                    <div>
                      <span style={{ color: '#ef4444', fontWeight: 800, marginRight: '6px', fontFamily: 'monospace' }}>#{idx + 1}</span>
                      <strong style={{ color: '#f8fafc' }}>{sec.name}</strong>
                      <span style={{ color: '#f87171', fontSize: '0.73rem', marginLeft: '5px', fontFamily: 'monospace' }}>({sec.ticker})</span>
                    </div>
                    <div style={{ fontFamily: 'monospace', fontSize: '0.76rem', fontWeight: 800, color: '#f87171' }}>
                      ΔRatio {sec.dx >= 0 ? '+' : ''}{sec.dx.toFixed(1)} | ΔMom {sec.dy >= 0 ? '+' : ''}{sec.dy.toFixed(1)}
                    </div>
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: '4px', fontSize: '0.7rem', color: '#94a3b8' }}>
                    <span style={{ color: sec.confluence.color, fontWeight: 700 }}>{sec.confluence.shortBadge}</span>
                    <span style={{ fontFamily: 'monospace' }}>Call: <strong>{sec.callVolPct.toFixed(0)}%</strong> • Net Δ: <strong style={{ color: sec.netDeltaFlow >= 0 ? '#10b981' : '#f87171' }}>{formatDollarFlow(sec.netDeltaFlow)}</strong></span>
                  </div>
                </div>
              ))}
            </div>
          </div>

        </div>
      )}

      {/* =====================================================================
          4. INTERACTIVE RRG CANVAS + LIVE UNDER-THE-HOOD SECTOR INSPECTOR
      ===================================================================== */}
      {fullChart && (
        <div
          onClick={() => setFullChart(false)}
          style={{
            position: 'fixed', inset: 0, background: 'rgba(2, 6, 16, 0.84)',
            backdropFilter: 'blur(6px)', zIndex: 999
          }}
        />
      )}
      <div style={{ display: 'grid', gridTemplateColumns: (quickFilter === 'GRID' || fullChart) ? '1fr' : '1.85fr 1.05fr', gap: '18px', alignItems: 'stretch' }}>

        {/* Left: RRG Chart Card */}
        <div
          className="glass-card"
          style={fullChart ? {
            position: 'fixed', inset: '20px', zIndex: 1000, padding: '18px 22px',
            overflowY: 'auto', background: 'rgba(9, 13, 22, 0.98)', border: '1px solid rgba(56, 189, 248, 0.5)'
          } : { padding: '18px 20px', position: 'relative' }}
        >
          <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: '10px', marginBottom: '10px' }}>
            <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '12px' }}>
              <div>
                <h2 style={{ margin: 0, fontSize: '1.15rem', color: '#f8fafc', display: 'flex', alignItems: 'center', gap: '8px' }}>
                  <Activity color="#38bdf8" size={20} /> Relative Rotation Graph vs {benchmark} — {timeframeLabel}
                </h2>
                <span style={{ fontSize: '0.76rem', color: '#94a3b8' }}>
                  Showing last <strong>{tailLength}</strong> trail points per sector • Hover or click any sector for Options GEX/Δ, Breadth Sync &amp; Component Modal
                </span>
              </div>

              {/* Direct Timeframe Switcher on RRG Graph Card (including 15m Intraday) */}
              <div style={{
                display: 'flex',
                background: 'rgba(9, 13, 22, 0.9)',
                padding: '3px',
                borderRadius: '8px',
                border: '1px solid rgba(56, 189, 248, 0.3)'
              }}>
                {[
                  { id: 'intraday', label: '⚡ 15m Intraday' },
                  { id: 'daily', label: 'Daily' },
                  { id: 'weekly', label: 'Weekly' },
                  { id: 'monthly', label: 'Monthly' }
                ].map(tf => (
                  <button
                    key={tf.id}
                    onClick={() => { setTimeframe(tf.id); setHiddenLines({}); setReplayOffset(0); }}
                    style={{
                      background: timeframe === tf.id ? 'linear-gradient(135deg, #0284c7, #2563eb)' : 'transparent',
                      color: timeframe === tf.id ? '#fff' : '#94a3b8',
                      border: 'none',
                      padding: '5px 10px',
                      borderRadius: '6px',
                      fontSize: '0.75rem',
                      fontWeight: 800,
                      cursor: 'pointer'
                    }}
                  >
                    {tf.label}
                  </button>
                ))}
              </div>
            </div>

            {/* Quick Isolation Filter Pills */}
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
              {[
                { id: 'ALL', label: 'All (27)' },
                { id: 'STEALTH_SYNC', label: '🔥 Breadth/Opt Sync' },
                { id: 'OPT_DIVERGENCE', label: '⚠️ Options Divergences' },
                { id: 'OPT_CONFIRMED', label: '✅ Options Confirmed' },
                { id: 'INFLOW_SURGE', label: '🚀 Inflow Surges' },
                { id: 'CROSSOVERS', label: '⚡ Crossovers' },
                { id: 'TOP5', label: 'Top 5 Trend' },
                { id: 'GROWTH', label: 'Tech/Growth' },
                { id: 'CYCLICALS', label: 'Cyclicals' },
                { id: 'DEFENSIVE', label: 'Defensives' },
                { id: 'HARD_ASSETS', label: 'Hard Assets' },
                { id: 'GRID', label: 'Grid View' }
              ].map(btn => (
                <button
                  key={btn.id}
                  onClick={() => { setQuickFilter(btn.id); setHiddenLines({}); }}
                  style={{
                    background: quickFilter === btn.id ? 'rgba(56, 189, 248, 0.22)' : 'rgba(15, 23, 42, 0.7)',
                    color: quickFilter === btn.id ? '#38bdf8' : '#cbd5e1',
                    border: quickFilter === btn.id ? '1px solid #38bdf8' : '1px solid rgba(255,255,255,0.08)',
                    borderRadius: '6px',
                    padding: '5px 10px',
                    fontSize: '0.73rem',
                    fontWeight: 700,
                    cursor: 'pointer'
                  }}
                >
                  {btn.label}
                </button>
              ))}
            </div>
          </div>

          {/* Interactive Replay Scrubber, +3B Projected Vectors, Solo-Focus & Full-Chart Bar */}
          {quickFilter !== 'GRID' && (
            <div style={{
              display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between',
              gap: '8px', marginBottom: '10px', padding: '6px 10px',
              background: 'rgba(15, 23, 42, 0.65)', borderRadius: '8px', border: '1px solid rgba(255,255,255,0.07)'
            }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flexWrap: 'wrap' }}>
                <button
                  type="button"
                  onClick={() => setIsPlaying(p => !p)}
                  style={{
                    display: 'inline-flex', alignItems: 'center', gap: '4px',
                    background: isPlaying ? 'rgba(245, 158, 11, 0.2)' : 'rgba(56, 189, 248, 0.16)',
                    border: `1px solid ${isPlaying ? '#f59e0b' : 'rgba(56, 189, 248, 0.45)'}`,
                    color: isPlaying ? '#fbbf24' : '#38bdf8',
                    padding: '3px 8px', borderRadius: '5px', fontSize: '0.71rem', fontWeight: 800, cursor: 'pointer'
                  }}
                >
                  {isPlaying ? <Pause size={12} /> : <Play size={12} />} {isPlaying ? 'Pause' : 'Play Replay'}
                </button>
                <button
                  type="button"
                  onClick={() => setPlaySpeedMs(ms => ms === 450 ? 220 : 450)}
                  style={{
                    background: 'rgba(15,23,42,0.85)', border: '1px solid rgba(148,163,184,0.28)',
                    color: '#cbd5e1', padding: '3px 7px', borderRadius: '5px', fontSize: '0.7rem', fontWeight: 800, cursor: 'pointer'
                  }}
                >
                  {playSpeedMs < 350 ? '2x' : '1x'}
                </button>
                <input
                  type="range"
                  min={0}
                  max={maxReplaySteps}
                  value={maxReplaySteps - replayOffset}
                  onChange={(e) => {
                    setIsPlaying(false);
                    setReplayOffset(Math.max(0, maxReplaySteps - Number(e.target.value)));
                  }}
                  style={{ width: '135px', accentColor: '#38bdf8', cursor: 'pointer' }}
                  title="Scrub historical rotation sessions"
                />
                <span style={{ fontSize: '0.7rem', fontFamily: 'monospace', color: '#94a3b8' }}>
                  {replayOffset === 0 ? `Latest (${telemetryList[0]?.latestDate || ''})` : `-${replayOffset} sess (${telemetryList[0]?.latestDate || ''})`}
                </span>
                {replayOffset > 0 && (
                  <button
                    type="button"
                    onClick={() => { setIsPlaying(false); setReplayOffset(0); }}
                    style={{
                      background: 'rgba(16,185,129,0.16)', border: '1px solid rgba(16,185,129,0.4)',
                      color: '#34d399', padding: '2px 7px', borderRadius: '4px', fontSize: '0.68rem', fontWeight: 800, cursor: 'pointer'
                    }}
                  >
                    Live
                  </button>
                )}
              </div>

              <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flexWrap: 'wrap' }}>
                <button
                  type="button"
                  onClick={() => setShowProjection(v => !v)}
                  style={{
                    background: showProjection ? 'rgba(16, 185, 129, 0.18)' : 'rgba(15, 23, 42, 0.85)',
                    border: `1px solid ${showProjection ? '#10b981' : 'rgba(148,163,184,0.25)'}`,
                    color: showProjection ? '#34d399' : '#94a3b8',
                    padding: '3px 8px', borderRadius: '5px', fontSize: '0.71rem', fontWeight: 800, cursor: 'pointer'
                  }}
                  title="Show 3-bar dashed projected RRG vector waypoint"
                >
                  🧭 +3B Forecast {showProjection ? 'ON' : 'OFF'}
                </button>
                <button
                  type="button"
                  onClick={() => {
                    if (!selectedInspectorName && telemetryList[0]) {
                      setSelectedInspectorName(telemetryList[0].name);
                    }
                    setSoloMode(v => !v);
                  }}
                  style={{
                    display: 'inline-flex', alignItems: 'center', gap: '4px',
                    background: soloMode ? 'rgba(168, 85, 247, 0.22)' : 'rgba(15, 23, 42, 0.85)',
                    border: `1px solid ${soloMode ? '#a855f7' : 'rgba(148,163,184,0.25)'}`,
                    color: soloMode ? '#e9d5ff' : '#94a3b8',
                    padding: '3px 8px', borderRadius: '5px', fontSize: '0.71rem', fontWeight: 800, cursor: 'pointer'
                  }}
                >
                  <Crosshair size={12} /> Solo {soloMode ? `(${inspectedSector?.ticker || ''})` : ''}
                </button>
                <button
                  type="button"
                  onClick={() => setFullChart(v => !v)}
                  style={{
                    display: 'inline-flex', alignItems: 'center', gap: '4px',
                    background: fullChart ? 'rgba(56, 189, 248, 0.22)' : 'rgba(15, 23, 42, 0.85)',
                    border: `1px solid ${fullChart ? '#38bdf8' : 'rgba(148,163,184,0.25)'}`,
                    color: fullChart ? '#38bdf8' : '#cbd5e1',
                    padding: '3px 8px', borderRadius: '5px', fontSize: '0.71rem', fontWeight: 800, cursor: 'pointer'
                  }}
                >
                  {fullChart ? <Minimize2 size={12} /> : <Maximize2 size={12} />} {fullChart ? 'Exit Full' : 'Full Chart'}
                </button>
              </div>
            </div>
          )}

          {quickFilter !== 'GRID' ? (
            <div style={{ position: 'relative' }}>
              {/* Quadrant Corner Watermarks */}
              <div style={{ position: 'absolute', top: '28px', right: '28px', textAlign: 'right', pointerEvents: 'none', zIndex: 2 }}>
                <div style={{ color: '#10b981', fontWeight: 900, fontSize: '1.05rem', opacity: 0.65, letterSpacing: '0.06em' }}>
                  LEADING ({underHoodSummary?.quadCounts?.Leading || 0})
                </div>
                <div style={{ color: '#10b981', fontSize: '0.7rem', opacity: 0.55 }}>Strong Trend + Rising Mom</div>
              </div>
              <div style={{ position: 'absolute', bottom: '115px', right: '28px', textAlign: 'right', pointerEvents: 'none', zIndex: 2 }}>
                <div style={{ color: '#f59e0b', fontWeight: 900, fontSize: '1.05rem', opacity: 0.65, letterSpacing: '0.06em' }}>
                  WEAKENING ({underHoodSummary?.quadCounts?.Weakening || 0})
                </div>
                <div style={{ color: '#f59e0b', fontSize: '0.7rem', opacity: 0.55 }}>Strong Trend + Fading Mom</div>
              </div>
              <div style={{ position: 'absolute', bottom: '115px', left: '68px', textAlign: 'left', pointerEvents: 'none', zIndex: 2 }}>
                <div style={{ color: '#ef4444', fontWeight: 900, fontSize: '1.05rem', opacity: 0.65, letterSpacing: '0.06em' }}>
                  LAGGING ({underHoodSummary?.quadCounts?.Lagging || 0})
                </div>
                <div style={{ color: '#ef4444', fontSize: '0.7rem', opacity: 0.55 }}>Weak Trend + Weak Mom</div>
              </div>
              <div style={{ position: 'absolute', top: '28px', left: '68px', textAlign: 'left', pointerEvents: 'none', zIndex: 2 }}>
                <div style={{ color: '#3b82f6', fontWeight: 900, fontSize: '1.05rem', opacity: 0.65, letterSpacing: '0.06em' }}>
                  IMPROVING ({underHoodSummary?.quadCounts?.Improving || 0})
                </div>
                <div style={{ color: '#3b82f6', fontSize: '0.7rem', opacity: 0.55 }}>Weak Trend + Rising Mom</div>
              </div>

              <div style={{ height: '580px', width: '100%' }}>
                <ResponsiveContainer width="100%" height="100%">
                  <ScatterChart margin={{ top: 18, right: 24, bottom: 18, left: 10 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.05)" />
                    <ReferenceArea x1={100} y1={100} fill="rgba(16, 185, 129, 0.045)" />
                    <ReferenceArea x1={100} y2={100} fill="rgba(245, 158, 11, 0.045)" />
                    <ReferenceArea x2={100} y2={100} fill="rgba(239, 68, 68, 0.045)" />
                    <ReferenceArea x2={100} y1={100} fill="rgba(59, 130, 246, 0.045)" />
                    <ReferenceLine x={100} stroke="rgba(255,255,255,0.28)" strokeWidth={2} />
                    <ReferenceLine y={100} stroke="rgba(255,255,255,0.28)" strokeWidth={2} />
                    <XAxis
                      type="number"
                      dataKey="x"
                      name="RS-Ratio"
                      domain={['dataMin - 3', 'dataMax + 4']}
                      stroke="rgba(255,255,255,0.45)"
                      tick={{ fill: '#94a3b8', fontSize: 11 }}
                    />
                    <YAxis
                      type="number"
                      dataKey="y"
                      name="RS-Momentum"
                      domain={['dataMin - 3', 'dataMax + 4']}
                      stroke="rgba(255,255,255,0.45)"
                      tick={{ fill: '#94a3b8', fontSize: 11 }}
                    />
                    <Tooltip content={<EnhancedRrgTooltip lookback={lookback} />} cursor={{ strokeDasharray: '3 3' }} />

                    {telemetryList.map((sector) => {
                      if (!isSectorVisibleOnChart(sector)) return null;
                      const isHovered = hoveredSector === sector.name || selectedInspectorName === sector.name;
                      const isAnotherHovered = hoveredSector !== null && hoveredSector !== sector.name;
                      const slicedTrail = (sector.trail || []).slice(-tailLength);
                      const divMarker = sector.confluence?.type === 'BEARISH_DIVERGENCE'
                        ? ' ⚠️'
                        : sector.confluence?.type === 'BULLISH_DIVERGENCE'
                          ? ' 🎣'
                          : sector.confluence?.type === 'CONFIRMED_BULLISH'
                            ? ' ✓'
                            : '';
                      const mappedTrail = slicedTrail.map((pt, i) => {
                        const prev = i > 0 ? slicedTrail[i - 1] : pt;
                        const dx = (pt.x ?? 0) - (prev.x ?? 0);
                        const dy = (pt.y ?? 0) - (prev.y ?? 0);
                        const arrowAngleDeg = (dx === 0 && dy === 0) ? 0 : (Math.atan2(-dy, dx) * (180 / Math.PI));
                        const isLast = i === slicedTrail.length - 1;
                        return {
                          ...pt,
                          isLast,
                          isStart: i === 0,
                          arrowAngleDeg,
                          sectorName: sector.name,
                          sectorTelemetry: sector,
                          stepLabel: isLast ? 'Current Head' : `-${slicedTrail.length - 1 - i} sess`,
                          labelName: isLast ? `${sector.ticker}${divMarker}` : ''
                        };
                      });

                      if (showProjection && replayOffset === 0 && sector.projX != null && sector.projY != null && mappedTrail.length > 0) {
                        mappedTrail.push({
                          date: '+3B Forecast',
                          x: sector.projX,
                          y: sector.projY,
                          isProj: true,
                          isLast: false,
                          sectorName: sector.name,
                          sectorTelemetry: sector,
                          stepLabel: sector.crossingTarget ? `→ ${sector.crossingTarget} (~${sector.crossingEtaDays}d)` : '+3B Forecast',
                          labelName: ''
                        });
                      }

                      return (
                        <Scatter
                          key={sector.name}
                          name={sector.name}
                          data={mappedTrail}
                          fill={sector.color}
                          line={{ type: 'monotone', stroke: sector.color, strokeWidth: isHovered ? 3.8 : 2 }}
                          opacity={isAnotherHovered ? 0.14 : 1}
                          shape={(props) => renderRrgArrowNode(props, sector.color, isHovered, true)}
                          style={{ cursor: 'pointer' }}
                          onClick={() => { setSelectedInspectorName(sector.name); setModalData(sector); }}
                          onMouseEnter={() => setHoveredSector(sector.name)}
                          onMouseLeave={() => setHoveredSector(null)}
                        >
                          <LabelList
                            dataKey="labelName"
                            position="right"
                            offset={10}
                            style={{
                              fill: '#f8fafc',
                              fontSize: isHovered ? '13px' : '11px',
                              fontWeight: 800,
                              fontFamily: 'monospace',
                              textShadow: `0px 0px 4px ${sector.color}, 0px 0px 8px #000`
                            }}
                          />
                        </Scatter>
                      );
                    })}
                  </ScatterChart>
                </ResponsiveContainer>
              </div>

              {/* Interactive Sector Toggle Legend Pills */}
              <div style={{
                display: 'flex',
                flexWrap: 'wrap',
                gap: '6px',
                justifyContent: 'center',
                marginTop: '10px',
                paddingTop: '10px',
                borderTop: '1px solid rgba(255,255,255,0.06)'
              }}>
                {telemetryList.map(sec => {
                  const hidden = !isSectorVisibleOnChart(sec);
                  return (
                    <button
                      key={sec.name}
                      onClick={() => toggleLine(sec.name)}
                      onMouseEnter={() => setHoveredSector(sec.name)}
                      onMouseLeave={() => setHoveredSector(null)}
                      style={{
                        cursor: 'pointer',
                        background: hidden ? 'rgba(15, 23, 42, 0.4)' : 'rgba(15, 23, 42, 0.85)',
                        border: `1px solid ${hidden ? 'rgba(255,255,255,0.06)' : sec.color}`,
                        color: hidden ? '#475569' : '#f8fafc',
                        borderRadius: '6px',
                        padding: '3px 8px',
                        fontSize: '0.72rem',
                        display: 'flex',
                        alignItems: 'center',
                        gap: '5px',
                        opacity: hoveredSector && hoveredSector !== sec.name ? 0.4 : 1
                      }}
                    >
                      <span style={{ width: '8px', height: '8px', borderRadius: '50%', background: hidden ? '#475569' : sec.color }} />
                      <strong style={{ fontFamily: 'monospace' }}>{sec.ticker}</strong>
                      <span style={{ color: '#94a3b8', fontSize: '0.68rem' }}>{sec.name}</span>
                    </button>
                  );
                })}
              </div>
            </div>
          ) : (
            /* Small-Multiples Grid View */
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(240px, 1fr))', gap: '14px', marginTop: '10px' }}>
              {telemetryList.map((sector) => {
                const qStyle = QUAD_META[sector.curQuad] || QUAD_META.Unknown;
                return (
                  <div
                    key={sector.name}
                    className="stat-card"
                    style={{
                      padding: '12px',
                      height: '250px',
                      cursor: 'pointer',
                      border: `1px solid ${qStyle.border}`,
                      background: 'rgba(15, 23, 42, 0.7)'
                    }}
                    onClick={() => { setSelectedInspectorName(sector.name); setModalData(sector); }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '4px' }}>
                      <strong style={{ color: sector.color, fontSize: '0.84rem' }}>{sector.name} ({sector.ticker})</strong>
                      <span style={{ fontSize: '0.66rem', padding: '1px 6px', borderRadius: '4px', background: qStyle.bg, color: qStyle.color, fontWeight: 800 }}>
                        {sector.curQuad}
                      </span>
                    </div>
                    <div style={{ fontSize: '0.68rem', color: sector.confluence.color, fontWeight: 700, marginBottom: '4px' }}>
                      {sector.confluence.shortBadge} • Call {sector.callVolPct.toFixed(0)}%
                    </div>
                    <ResponsiveContainer width="100%" height="74%">
                      <ScatterChart margin={{ top: 5, right: 12, bottom: 5, left: 5 }}>
                        <ReferenceArea x1={100} y1={100} fill="rgba(16, 185, 129, 0.05)" />
                        <ReferenceArea x1={100} y2={100} fill="rgba(245, 158, 11, 0.05)" />
                        <ReferenceArea x2={100} y2={100} fill="rgba(239, 68, 68, 0.05)" />
                        <ReferenceArea x2={100} y1={100} fill="rgba(59, 130, 246, 0.05)" />
                        <ReferenceLine x={100} stroke="rgba(255,255,255,0.2)" strokeWidth={1} />
                        <ReferenceLine y={100} stroke="rgba(255,255,255,0.2)" strokeWidth={1} />
                        <XAxis type="number" dataKey="x" domain={['dataMin - 2', 'dataMax + 2']} hide />
                        <YAxis type="number" dataKey="y" domain={['dataMin - 2', 'dataMax + 2']} hide />
                        <Scatter
                          name={sector.name}
                          data={(sector.trail || []).slice(-tailLength).map((pt, i, arr) => {
                            const prev = i > 0 ? arr[i - 1] : pt;
                            const dx = (pt.x ?? 0) - (prev.x ?? 0);
                            const dy = (pt.y ?? 0) - (prev.y ?? 0);
                            return {
                              ...pt,
                              isLast: i === arr.length - 1,
                              isStart: i === 0,
                              arrowAngleDeg: (dx === 0 && dy === 0) ? 0 : (Math.atan2(-dy, dx) * (180 / Math.PI)),
                            };
                          })}
                          fill={sector.color}
                          line={{ type: 'monotone', stroke: sector.color, strokeWidth: 2 }}
                          shape={(props) => renderRrgArrowNode(props, sector.color, false, false)}
                        />
                      </ScatterChart>
                    </ResponsiveContainer>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* Right: Live Under-the-Hood Sector Trail + Options GEX/Delta Inspector */}
        {quickFilter !== 'GRID' && inspectedSector && (
          <div className="glass-card" style={{ padding: '18px', display: 'flex', flexDirection: 'column', gap: '12px', border: '1px solid rgba(56, 189, 248, 0.25)' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', borderBottom: '1px solid rgba(255,255,255,0.08)', paddingBottom: '10px' }}>
              <div>
                <span style={{ fontSize: '0.68rem', color: '#38bdf8', fontWeight: 800, textTransform: 'uppercase', letterSpacing: '0.07em' }}>
                  🎯 Under-the-Hood Sector & Options Inspector
                </span>
                <h3 style={{ margin: '3px 0 0 0', fontSize: '1.15rem', color: '#f8fafc' }}>
                  {inspectedSector.name} <span style={{ color: '#38bdf8', fontFamily: 'monospace' }}>({inspectedSector.ticker})</span>
                </h3>
                <span style={{ fontSize: '0.73rem', color: '#94a3b8' }}>
                  Basket: <strong style={{ color: BASKET_COLORS[inspectedSector.basket] }}>{inspectedSector.basket}</strong> • Rank #{inspectedSector.rank}/27
                </span>
              </div>

              <span style={{
                padding: '4px 10px',
                borderRadius: '999px',
                fontSize: '0.74rem',
                fontWeight: 800,
                background: QUAD_META[inspectedSector.curQuad]?.bg,
                color: QUAD_META[inspectedSector.curQuad]?.color,
                border: `1px solid ${QUAD_META[inspectedSector.curQuad]?.border}`
              }}>
                {inspectedSector.curQuad.toUpperCase()}
              </span>
            </div>

            {/* Price-RRG × Breadth-RRG × Options Triple-Check + Crossing ETA */}
            <div style={{
              background: 'rgba(15, 23, 42, 0.78)',
              border: '1px solid rgba(56, 189, 248, 0.22)',
              borderRadius: '8px',
              padding: '8px 11px',
              display: 'flex',
              flexDirection: 'column',
              gap: '4px'
            }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '6px' }}>
                <span style={{
                  fontSize: '0.7rem', fontWeight: 800, padding: '2px 7px', borderRadius: '5px',
                  background: inspectedSector.tripleCheck?.bg, color: inspectedSector.tripleCheck?.color
                }}>
                  {inspectedSector.tripleCheck?.label}
                </span>
                {inspectedSector.crossingTarget && (
                  <span style={{ fontSize: '0.7rem', fontFamily: 'monospace', color: inspectedSector.crossingTarget === 'Leading' ? '#10b981' : '#fbbf24', fontWeight: 800 }}>
                    ETA: → {inspectedSector.crossingTarget} (~{inspectedSector.crossingEtaDays}d)
                  </span>
                )}
              </div>
              {inspectedSector.breadthSync && (
                <div style={{ fontSize: '0.7rem', color: '#94a3b8', fontFamily: 'monospace' }}>
                  Breadth (BRG): <strong style={{ color: '#e2e8f0' }}>{inspectedSector.breadthSync.breadth_quad}</strong> ({inspectedSector.breadthSync.breadth_x}/{inspectedSector.breadthSync.breadth_y}) · &gt;50d <strong>{inspectedSector.breadthSync.pct_50}%</strong> · {inspectedSector.breadthSync.mtf_badge || ''}
                </div>
              )}
            </div>

            {/* RRG × Options Confluence Verdict Banner */}
            <div style={{
              background: inspectedSector.confluence.bg,
              border: `1px solid ${inspectedSector.confluence.border}`,
              borderRadius: '8px',
              padding: '9px 11px'
            }}>
              <div style={{ fontSize: '0.76rem', fontWeight: 800, color: inspectedSector.confluence.color, marginBottom: '3px' }}>
                {inspectedSector.confluence.badge}
              </div>
              <div style={{ fontSize: '0.73rem', color: '#e2e8f0', lineHeight: 1.4 }}>
                {inspectedSector.confluence.headline}
              </div>
              {inspectedSector.confluence.detail && (
                <div style={{ fontSize: '0.69rem', color: '#94a3b8', marginTop: '3px' }}>
                  {inspectedSector.confluence.detail}
                </div>
              )}
            </div>

            {/* Institutional Options & Dealer Gamma Telemetry Grid */}
            {inspectedSector.opt && (
              <div style={{
                background: 'rgba(15, 23, 42, 0.8)',
                borderRadius: '8px',
                padding: '9px 11px',
                border: '1px solid rgba(255,255,255,0.07)'
              }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '6px' }}>
                  <span style={{ fontSize: '0.68rem', color: '#94a3b8', fontWeight: 800, textTransform: 'uppercase' }}>
                    ETF Options Order Flow & Dealer GEX
                  </span>
                  <span style={{ fontSize: '0.68rem', color: inspectedSector.opt.flow_signal_color || '#38bdf8', fontWeight: 800 }}>
                    {inspectedSector.opt.flow_signal_badge || ''}
                  </span>
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: '7px', fontFamily: 'monospace' }}>
                  <div>
                    <div style={{ fontSize: '0.63rem', color: '#64748b' }}>Call Vol / PCR</div>
                    <div style={{ fontSize: '0.8rem', fontWeight: 800, color: inspectedSector.callVolPct >= 55 ? '#10b981' : inspectedSector.callVolPct <= 45 ? '#f87171' : '#e2e8f0' }}>
                      {inspectedSector.callVolPct.toFixed(1)}% ({inspectedSector.pcrVol.toFixed(2)})
                    </div>
                  </div>
                  <div>
                    <div style={{ fontSize: '0.63rem', color: '#64748b' }}>Net Delta ($Δ)</div>
                    <div style={{ fontSize: '0.8rem', fontWeight: 800, color: inspectedSector.netDeltaFlow >= 0 ? '#10b981' : '#f87171' }}>
                      {formatDollarFlow(inspectedSector.netDeltaFlow)}
                    </div>
                  </div>
                  <div>
                    <div style={{ fontSize: '0.63rem', color: '#64748b' }}>Dealer Net GEX</div>
                    <div style={{ fontSize: '0.8rem', fontWeight: 800, color: inspectedSector.netGex >= 0 ? '#10b981' : '#f87171' }}>
                      {inspectedSector.netGex >= 0 ? '+' : ''}{inspectedSector.netGex.toFixed(1)}M
                    </div>
                  </div>
                  <div>
                    <div style={{ fontSize: '0.63rem', color: '#64748b' }}>5D Net Call OI</div>
                    <div style={{ fontSize: '0.78rem', fontWeight: 700, color: inspectedSector.netCallOi5d >= 0 ? '#10b981' : '#f87171' }}>
                      {formatSignedInt(inspectedSector.netCallOi5d)}
                    </div>
                  </div>
                  <div>
                    <div style={{ fontSize: '0.63rem', color: '#64748b' }}>30D IV Rank</div>
                    <div style={{ fontSize: '0.78rem', fontWeight: 700, color: '#e2e8f0' }}>
                      {Number(inspectedSector.opt.iv_rank || 0).toFixed(0)}% (IV {Number(inspectedSector.opt.atm_iv_30d || 0).toFixed(1)}%)
                    </div>
                  </div>
                  <div>
                    <div style={{ fontSize: '0.63rem', color: '#64748b' }}>Max Pain / Spot</div>
                    <div style={{ fontSize: '0.78rem', fontWeight: 700, color: '#cbd5e1' }}>
                      ${Number(inspectedSector.opt.max_pain || 0).toFixed(0)} / ${Number(inspectedSector.opt.spot_price || 0).toFixed(1)}
                    </div>
                  </div>
                </div>
              </div>
            )}

            {/* Cross-Timeframe Quadrant Strip */}
            <div>
              <div style={{ fontSize: '0.68rem', color: '#94a3b8', fontWeight: 700, textTransform: 'uppercase', marginBottom: '5px' }}>
                Multi-Timeframe Quadrant Alignment
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: '6px' }}>
                {[
                  { label: 'Monthly', q: inspectedSector.mQuad },
                  { label: 'Weekly', q: inspectedSector.wQuad },
                  { label: 'Daily', q: inspectedSector.dQuad },
                  { label: '15m Intra', q: inspectedSector.iQuad }
                ].map(tf => {
                  const st = QUAD_META[tf.q] || QUAD_META.Unknown;
                  return (
                    <div key={tf.label} style={{ background: st.bg, border: `1px solid ${st.border}`, borderRadius: '6px', padding: '5px', textAlign: 'center' }}>
                      <div style={{ fontSize: '0.63rem', color: '#cbd5e1' }}>{tf.label}</div>
                      <div style={{ fontSize: '0.73rem', fontWeight: 800, color: st.color }}>{st.short}</div>
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Session-by-Session Trail Ledger (Last 5 Sessions) */}
            <div>
              <div style={{ fontSize: '0.68rem', color: '#94a3b8', fontWeight: 700, textTransform: 'uppercase', marginBottom: '5px' }}>
                Session-by-Session Rotation Trail (Last 5 Bars)
              </div>
              <div style={{ overflowX: 'auto' }}>
                <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.72rem', fontFamily: 'monospace' }}>
                  <thead>
                    <tr style={{ borderBottom: '1px solid rgba(255,255,255,0.08)', color: '#64748b', textAlign: 'left' }}>
                      <th style={{ padding: '4px 6px' }}>Session</th>
                      <th style={{ padding: '4px 6px' }}>Ratio</th>
                      <th style={{ padding: '4px 6px' }}>Mom</th>
                      <th style={{ padding: '4px 6px' }}>1S Δ</th>
                      <th style={{ padding: '4px 6px' }}>Quad</th>
                    </tr>
                  </thead>
                  <tbody>
                    {[...(inspectedSector.trail || []).slice(-5)].reverse().map((pt, i, arr) => {
                      const prevPt = arr[i + 1];
                      const stepDx = prevPt ? pt.x - prevPt.x : 0;
                      const stepDy = prevPt ? pt.y - prevPt.y : 0;
                      const q = getQuadrant(pt.x, pt.y);
                      const qSt = QUAD_META[q] || QUAD_META.Unknown;
                      return (
                        <tr key={pt.date + i} style={{ borderBottom: '1px solid rgba(255,255,255,0.04)', background: i === 0 ? 'rgba(56, 189, 248, 0.08)' : 'transparent' }}>
                          <td style={{ padding: '4px 6px', color: i === 0 ? '#f8fafc' : '#94a3b8', fontWeight: i === 0 ? 800 : 400 }}>
                            {pt.date?.slice(5) || pt.date} {i === 0 ? '(Now)' : ''}
                          </td>
                          <td style={{ padding: '4px 6px', color: pt.x >= 100 ? '#10b981' : '#f87171', fontWeight: 700 }}>{pt.x.toFixed(1)}</td>
                          <td style={{ padding: '4px 6px', color: pt.y >= 100 ? '#10b981' : '#f87171', fontWeight: 700 }}>{pt.y.toFixed(1)}</td>
                          <td style={{ padding: '4px 6px', color: (stepDx + stepDy) >= 0 ? '#10b981' : '#f87171' }}>
                            {prevPt ? `${stepDx >= 0 ? '+' : ''}${stepDx.toFixed(1)} / ${stepDy >= 0 ? '+' : ''}${stepDy.toFixed(1)}` : '—'}
                          </td>
                          <td style={{ padding: '4px 6px' }}>
                            <span style={{ color: qSt.color, fontWeight: 800 }}>{qSt.short}</span>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>

            {/* Underlying Component Stocks with Options Telemetry */}
            <div style={{ flex: 1 }}>
              <div style={{ fontSize: '0.68rem', color: '#94a3b8', fontWeight: 700, textTransform: 'uppercase', marginBottom: '5px' }}>
                Component Stocks + Options Flow (Click for Deep Chart)
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '5px' }}>
                {(inspectedSector.topStocksList || []).map(st => (
                  <div
                    key={st.ticker}
                    onClick={() => fetchTickerData(st.ticker)}
                    style={{
                      cursor: 'pointer',
                      background: 'rgba(15, 23, 42, 0.8)',
                      border: '1px solid rgba(255,255,255,0.07)',
                      borderRadius: '6px',
                      padding: '6px 9px',
                      display: 'flex',
                      justifyContent: 'space-between',
                      alignItems: 'center'
                    }}
                  >
                    <div>
                      <strong style={{ color: '#38bdf8', fontSize: '0.82rem', fontFamily: 'monospace' }}>{st.ticker}</strong>
                      {st.ext_flag && (
                        <span style={{
                          fontSize: '0.61rem', fontWeight: 800, marginLeft: '5px', padding: '1px 5px', borderRadius: '4px',
                          background: st.ext_flag === 'IDEAL' ? 'rgba(16,185,129,0.18)' : st.ext_flag === 'EXTENDED' ? 'rgba(245,158,11,0.18)' : 'rgba(148,163,184,0.16)',
                          color: st.ext_flag === 'IDEAL' ? '#34d399' : st.ext_flag === 'EXTENDED' ? '#fbbf24' : '#cbd5e1'
                        }}>
                          {st.ext_flag}
                        </span>
                      )}
                      <span style={{ fontSize: '0.68rem', color: st.stage?.includes('2') ? '#10b981' : '#94a3b8', marginLeft: '6px' }}>
                        {st.stage}
                      </span>
                    </div>
                    <div style={{ fontSize: '0.71rem', fontFamily: 'monospace', display: 'flex', gap: '8px', alignItems: 'center' }}>
                      {st.opt && (
                        <span style={{ color: st.opt.call_vol_pct >= 55 ? '#10b981' : st.opt.call_vol_pct <= 45 ? '#f87171' : '#cbd5e1' }}>
                          {Number(st.opt.call_vol_pct || 0).toFixed(0)}%C ({formatDollarFlow(st.opt.net_delta_flow)})
                        </span>
                      )}
                      <span style={{ color: st.perf >= 0 ? '#10b981' : '#f87171', fontWeight: 700 }}>
                        {st.perf >= 0 ? '+' : ''}{Number(st.perf || 0).toFixed(2)}%
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}
      </div>

      {/* =====================================================================
          5. 4-STAGE INSTITUTIONAL MONEY FLOW LIFECYCLE MATRIX
      ===================================================================== */}
      <div className="glass-card" style={{ padding: '18px 20px' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '12px' }}>
          <div>
            <h2 style={{ margin: 0, fontSize: '1.15rem', color: '#f8fafc', display: 'flex', alignItems: 'center', gap: '8px' }}>
              <Layers size={20} color="#f59e0b" /> 4-Stage Institutional Rotation Lifecycle ({timeframeLabel})
            </h2>
            <p style={{ margin: '3px 0 0 0', fontSize: '0.82rem', color: '#94a3b8' }}>
              Categorizes all 27 sectors by their current RRG position combined with their last {lookback}-{sessionUnit.toLowerCase()} velocity vector and options confirmation badge.
            </p>
          </div>
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(270px, 1fr))', gap: '14px' }}>
          {/* Stage 1: Stealth Accumulation */}
          <div style={{ background: 'rgba(59, 130, 246, 0.07)', border: '1px solid rgba(59, 130, 246, 0.3)', borderRadius: '10px', padding: '14px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '6px' }}>
              <h3 style={{ margin: 0, fontSize: '0.95rem', color: '#60a5fa' }}>🌱 1. Stealth Accumulation</h3>
              <span style={{ fontSize: '0.68rem', background: 'rgba(59, 130, 246, 0.2)', color: '#60a5fa', padding: '2px 7px', borderRadius: '999px', fontWeight: 800 }}>
                {lifecycleBuckets.stealthAccumulation.length} SECTORS
              </span>
            </div>
            <p style={{ fontSize: '0.76rem', color: '#94a3b8', marginBottom: '10px' }}>
              Improving quadrant or hooking up sharply from Lagging (ΔMom &gt; 0). Institutional early entry before trend breakout.
            </p>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '7px' }}>
              {lifecycleBuckets.stealthAccumulation.map(sec => (
                <div key={sec.name} onClick={() => { setSelectedInspectorName(sec.name); setModalData(sec); }} style={{ cursor: 'pointer', background: 'rgba(15, 23, 42, 0.65)', padding: '8px 10px', borderRadius: '6px', border: '1px solid rgba(59, 130, 246, 0.2)' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.8rem' }}>
                    <strong style={{ color: '#f8fafc' }}>{sec.name} <span style={{ color: '#60a5fa', fontFamily: 'monospace' }}>({sec.ticker})</span></strong>
                    <span style={{ color: '#10b981', fontFamily: 'monospace', fontWeight: 700, fontSize: '0.74rem' }}>
                      ΔMom {sec.dy >= 0 ? '+' : ''}{sec.dy.toFixed(1)}
                    </span>
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.69rem', marginTop: '3px' }}>
                    <span style={{ color: sec.confluence.color, fontWeight: 700 }}>{sec.confluence.shortBadge}</span>
                    <span style={{ color: '#94a3b8', fontFamily: 'monospace' }}>Net Δ: {formatDollarFlow(sec.netDeltaFlow)}</span>
                  </div>
                </div>
              ))}
              {lifecycleBuckets.stealthAccumulation.length === 0 && <span style={{ color: '#64748b', fontSize: '0.8rem' }}>No sectors in early ignition.</span>}
            </div>
          </div>

          {/* Stage 2: Dominant Trend Expansion */}
          <div style={{ background: 'rgba(16, 185, 129, 0.07)', border: '1px solid rgba(16, 185, 129, 0.3)', borderRadius: '10px', padding: '14px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '6px' }}>
              <h3 style={{ margin: 0, fontSize: '0.95rem', color: '#10b981' }}>🚀 2. Dominant Expansion</h3>
              <span style={{ fontSize: '0.68rem', background: 'rgba(16, 185, 129, 0.2)', color: '#10b981', padding: '2px 7px', borderRadius: '999px', fontWeight: 800 }}>
                {lifecycleBuckets.dominantExpansion.length} SECTORS
              </span>
            </div>
            <p style={{ fontSize: '0.76rem', color: '#94a3b8', marginBottom: '10px' }}>
              Firmly inside Leading quadrant (Ratio ≥ 100, Mom ≥ 100) with sustained institutional inflows.
            </p>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '7px', maxHeight: '310px', overflowY: 'auto' }}>
              {lifecycleBuckets.dominantExpansion.map(sec => (
                <div key={sec.name} onClick={() => { setSelectedInspectorName(sec.name); setModalData(sec); }} style={{ cursor: 'pointer', background: 'rgba(15, 23, 42, 0.65)', padding: '8px 10px', borderRadius: '6px', border: '1px solid rgba(16, 185, 129, 0.2)' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.8rem' }}>
                    <strong style={{ color: '#f8fafc' }}>#{sec.rank} {sec.name} <span style={{ color: '#10b981', fontFamily: 'monospace' }}>({sec.ticker})</span></strong>
                    <span style={{ color: sec.dy >= 0 ? '#10b981' : '#f59e0b', fontFamily: 'monospace', fontWeight: 700, fontSize: '0.74rem' }}>
                      ΔFlow {sec.flowScore >= 0 ? '+' : ''}{sec.flowScore.toFixed(1)}
                    </span>
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.69rem', marginTop: '3px' }}>
                    <span style={{ color: sec.confluence.color, fontWeight: 700 }}>{sec.confluence.shortBadge}</span>
                    <span style={{ color: '#94a3b8', fontFamily: 'monospace' }}>Net Δ: {formatDollarFlow(sec.netDeltaFlow)}</span>
                  </div>
                </div>
              ))}
              {lifecycleBuckets.dominantExpansion.length === 0 && <span style={{ color: '#64748b', fontSize: '0.8rem' }}>No sectors in dominant expansion.</span>}
            </div>
          </div>

          {/* Stage 3: Distribution & Rollover Warning */}
          <div style={{ background: 'rgba(245, 158, 11, 0.07)', border: '1px solid rgba(245, 158, 11, 0.3)', borderRadius: '10px', padding: '14px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '6px' }}>
              <h3 style={{ margin: 0, fontSize: '0.95rem', color: '#f59e0b' }}>⚠️ 3. Distribution & Rollover</h3>
              <span style={{ fontSize: '0.68rem', background: 'rgba(245, 158, 11, 0.2)', color: '#f59e0b', padding: '2px 7px', borderRadius: '999px', fontWeight: 800 }}>
                {lifecycleBuckets.distributionWarning.length} SECTORS
              </span>
            </div>
            <p style={{ fontSize: '0.76rem', color: '#94a3b8', marginBottom: '10px' }}>
              Weakening quadrant or Leading sectors losing velocity (ΔMom &lt; -2.5). Watch Bullish Divs for dip-buys vs Confirmed Bearish rollovers.
            </p>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '7px', maxHeight: '310px', overflowY: 'auto' }}>
              {lifecycleBuckets.distributionWarning.map(sec => (
                <div key={sec.name} onClick={() => { setSelectedInspectorName(sec.name); setModalData(sec); }} style={{ cursor: 'pointer', background: 'rgba(15, 23, 42, 0.65)', padding: '8px 10px', borderRadius: '6px', border: '1px solid rgba(245, 158, 11, 0.2)' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.8rem' }}>
                    <strong style={{ color: '#f8fafc' }}>#{sec.rank} {sec.name} <span style={{ color: '#f59e0b', fontFamily: 'monospace' }}>({sec.ticker})</span></strong>
                    <span style={{ color: '#ef4444', fontFamily: 'monospace', fontWeight: 700, fontSize: '0.74rem' }}>
                      ΔMom {sec.dy.toFixed(1)}
                    </span>
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.69rem', marginTop: '3px' }}>
                    <span style={{ color: sec.confluence.color, fontWeight: 700 }}>{sec.confluence.shortBadge}</span>
                    <span style={{ color: '#94a3b8', fontFamily: 'monospace' }}>Net Δ: {formatDollarFlow(sec.netDeltaFlow)}</span>
                  </div>
                </div>
              ))}
              {lifecycleBuckets.distributionWarning.length === 0 && <span style={{ color: '#64748b', fontSize: '0.8rem' }}>No sectors showing distribution.</span>}
            </div>
          </div>

          {/* Stage 4: Capitulation & Structural Drag */}
          <div style={{ background: 'rgba(239, 68, 68, 0.07)', border: '1px solid rgba(239, 68, 68, 0.3)', borderRadius: '10px', padding: '14px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '6px' }}>
              <h3 style={{ margin: 0, fontSize: '0.95rem', color: '#ef4444' }}>🩸 4. Structural Drag (Lagging)</h3>
              <span style={{ fontSize: '0.68rem', background: 'rgba(239, 68, 68, 0.2)', color: '#ef4444', padding: '2px 7px', borderRadius: '999px', fontWeight: 800 }}>
                {lifecycleBuckets.structuralDrag.length} SECTORS
              </span>
            </div>
            <p style={{ fontSize: '0.76rem', color: '#94a3b8', marginBottom: '10px' }}>
              Trapped in Lagging quadrant (Ratio &lt; 100, Mom &lt; 100) with negative flow. Avoid unhedged longs unless Options Bull Div appears.
            </p>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '7px', maxHeight: '310px', overflowY: 'auto' }}>
              {lifecycleBuckets.structuralDrag.map(sec => (
                <div key={sec.name} onClick={() => { setSelectedInspectorName(sec.name); setModalData(sec); }} style={{ cursor: 'pointer', background: 'rgba(15, 23, 42, 0.65)', padding: '8px 10px', borderRadius: '6px', border: '1px solid rgba(239, 68, 68, 0.2)' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.8rem' }}>
                    <strong style={{ color: '#f8fafc' }}>#{sec.rank} {sec.name} <span style={{ color: '#ef4444', fontFamily: 'monospace' }}>({sec.ticker})</span></strong>
                    <span style={{ color: '#f87171', fontFamily: 'monospace', fontWeight: 700, fontSize: '0.74rem' }}>
                      ΔFlow {sec.flowScore.toFixed(1)}
                    </span>
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.69rem', marginTop: '3px' }}>
                    <span style={{ color: sec.confluence.color, fontWeight: 700 }}>{sec.confluence.shortBadge}</span>
                    <span style={{ color: '#94a3b8', fontFamily: 'monospace' }}>Net Δ: {formatDollarFlow(sec.netDeltaFlow)}</span>
                  </div>
                </div>
              ))}
              {lifecycleBuckets.structuralDrag.length === 0 && <span style={{ color: '#64748b', fontSize: '0.8rem' }}>No sectors in structural drag.</span>}
            </div>
          </div>
        </div>
      </div>

      {/* =====================================================================
          6. MULTI-TIMEFRAME ALIGNMENT PLAYBOOK & FOCUS STOCK GRIDS
      ===================================================================== */}
      <div className="glass-card" style={{ padding: '18px 20px' }}>
        <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'flex-start', gap: '10px', marginBottom: '12px' }}>
          <div>
            <h2 style={{ margin: '0 0 6px 0', fontSize: '1.15rem', color: '#f8fafc', display: 'flex', alignItems: 'center', gap: '8px' }}>
              <Compass color="#a855f7" size={20} /> Cross-Timeframe Institutional Trade Playbook (Monthly × Weekly × Daily)
            </h2>
            <p style={{ color: '#94a3b8', fontSize: '0.82rem', margin: 0 }}>
              Synthesizes Monthly structural trend, Weekly swing posture, and Daily short-term velocity to isolate high-probability sector setups.
            </p>
          </div>

          {emergingCalibration && (
            <div style={{
              background: 'rgba(16, 185, 129, 0.08)',
              border: `1px solid ${emergingCalibration.deploy_gate_passed ? 'rgba(16, 185, 129, 0.35)' : 'rgba(245, 158, 11, 0.35)'}`,
              borderRadius: '8px',
              padding: '7px 11px',
              fontSize: '0.72rem',
              maxWidth: '580px'
            }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap', fontFamily: 'monospace' }}>
                <span style={{ color: emergingCalibration.deploy_gate_passed ? '#10b981' : '#f59e0b', fontWeight: 800 }}>
                  OOS GATE {emergingCalibration.deploy_gate_passed ? 'PASSED' : 'HOLD'} ({emergingCalibration.unique_stocks_tested || 0} Stocks)
                </span>
                {emergingCalibration.mtf_stock_oos?.calibrated && (
                  <span style={{ color: '#cbd5e1' }}>
                    MTF WR: <strong>{emergingCalibration.mtf_stock_oos.baseline?.win_rate_20d}% → {emergingCalibration.mtf_stock_oos.calibrated.win_rate_20d}%</strong>
                    {' · '}α: <strong style={{ color: '#10b981' }}>{emergingCalibration.mtf_stock_oos.baseline?.avg_alpha_20d}% → +{emergingCalibration.mtf_stock_oos.calibrated.avg_alpha_20d}%</strong>
                  </span>
                )}
                {emergingCalibration.emerging_engine_oos?.calibrated && (
                  <span style={{ color: '#cbd5e1' }}>
                    · Eng PF: <strong>{emergingCalibration.emerging_engine_oos.baseline?.profit_factor} → {emergingCalibration.emerging_engine_oos.calibrated.profit_factor}</strong>
                  </span>
                )}
                <button
                  type="button"
                  onClick={() => setShowCalibLimitations(v => !v)}
                  style={{
                    cursor: 'pointer',
                    background: 'rgba(56, 189, 248, 0.14)',
                    border: '1px solid rgba(56, 189, 248, 0.3)',
                    color: '#38bdf8',
                    borderRadius: '5px',
                    padding: '1px 7px',
                    fontSize: '0.68rem',
                    fontWeight: 700
                  }}
                >
                  {showCalibLimitations ? 'Hide' : 'Audit'} Limitations ({(emergingCalibration.discovered_limitations || []).length})
                </button>
              </div>
              {showCalibLimitations && Array.isArray(emergingCalibration.discovered_limitations) && (
                <ul style={{ margin: '6px 0 0 14px', padding: 0, color: '#cbd5e1', fontSize: '0.69rem', lineHeight: 1.4 }}>
                  {emergingCalibration.discovered_limitations.map((lim, idx) => (
                    <li key={idx} style={{ marginBottom: '3px' }}>
                      <strong style={{ color: '#f59e0b' }}>{lim.id}</strong>: {lim.description} <em style={{ color: '#10b981' }}>→ {lim.remediation}</em>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: '14px' }}>
          {/* Pullback Buys */}
          <div className="stat-card" style={{ padding: '14px' }}>
            <h3 style={{ color: '#10b981', display: 'flex', alignItems: 'center', gap: '8px', margin: '0 0 6px 0', fontSize: '0.92rem' }}>
              <ActivitySquare size={17} /> Pullback Buys (M/W Up, D Dip)
            </h3>
            <p style={{ fontSize: '0.75rem', color: '#94a3b8', margin: '0 0 10px 0' }}>Macro leaders experiencing a short-term daily breather.</p>
            {multiTimeframePlaybooks.pullbackBuys.length === 0 ? <p style={{ color: '#64748b', fontSize: '0.8rem' }}>No active setups.</p> : multiTimeframePlaybooks.pullbackBuys.map((s, i) => (
              <div key={i} onClick={() => setModalData(s)} style={{ cursor: 'pointer', marginBottom: '10px', fontSize: '0.82rem', paddingBottom: '8px', borderBottom: '1px solid rgba(255,255,255,0.05)' }}>
                <strong style={{ color: '#f8fafc' }}>{s.name} ({s.ticker})</strong>
                <span style={{ color: '#94a3b8', display: 'block', fontSize: '0.7rem', fontFamily: 'monospace', marginTop: '2px' }}>{s.status}</span>
                <span style={{ color: s.confluence?.color, display: 'block', fontSize: '0.7rem', fontWeight: 700, marginTop: '2px' }}>{s.confluence?.shortBadge}</span>
              </div>
            ))}
          </div>

          {/* Emerging Leaders */}
          <div className="stat-card" style={{ padding: '14px' }}>
            <h3 style={{ color: '#3b82f6', display: 'flex', alignItems: 'center', gap: '8px', margin: '0 0 6px 0', fontSize: '0.92rem' }}>
              <TrendingUp size={17} /> Emerging Turnarounds (OOS Calibrated)
            </h3>
            <p style={{ fontSize: '0.75rem', color: '#94a3b8', margin: '0 0 10px 0' }}>EMA-smoothed M/W rotation turning into Daily Leading with rising slope.</p>
            {multiTimeframePlaybooks.emergingLeaders.length === 0 ? <p style={{ color: '#64748b', fontSize: '0.8rem' }}>No active setups.</p> : multiTimeframePlaybooks.emergingLeaders.map((s, i) => (
              <div key={i} onClick={() => setModalData(s)} style={{ cursor: 'pointer', marginBottom: '10px', fontSize: '0.82rem', paddingBottom: '8px', borderBottom: '1px solid rgba(255,255,255,0.05)' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '6px' }}>
                  <strong style={{ color: '#f8fafc' }}>{s.name} ({s.ticker}) <span style={{ color: '#38bdf8', fontSize: '0.7rem', fontFamily: 'monospace' }}>{s.emergingScore?.toFixed(0)}</span></strong>
                  <button
                    type="button"
                    onClick={(e) => handleFlagEmerging(e, { ticker: s.ticker, sectorTicker: s.ticker, bucket: 'MTF_SECTOR', reason: 'False positive MTF Emerging Sector turnaround' })}
                    title="Flag false positive for next >=100-stock calibration cycle"
                    style={{
                      cursor: 'pointer',
                      background: flaggedTickers[s.ticker] ? 'rgba(16, 185, 129, 0.15)' : 'rgba(239, 68, 68, 0.12)',
                      border: `1px solid ${flaggedTickers[s.ticker] ? 'rgba(16, 185, 129, 0.4)' : 'rgba(239, 68, 68, 0.35)'}`,
                      color: flaggedTickers[s.ticker] ? '#10b981' : '#f87171',
                      borderRadius: '4px',
                      padding: '1px 5px',
                      fontSize: '0.64rem',
                      fontWeight: 700
                    }}
                  >
                    {flaggedTickers[s.ticker] ? 'Flagged ✓' : '✗ Flag'}
                  </button>
                </div>
                <span style={{ color: '#94a3b8', display: 'block', fontSize: '0.7rem', fontFamily: 'monospace', marginTop: '2px' }}>{s.status} • W ΔY {s.wDy >= 0 ? '+' : ''}{(s.wDy || 0).toFixed(1)}</span>
                <span style={{ color: s.confluence?.color, display: 'block', fontSize: '0.7rem', fontWeight: 700, marginTop: '2px' }}>{s.confluence?.shortBadge}</span>
              </div>
            ))}
          </div>

          {/* Full Throttle */}
          <div className="stat-card" style={{ padding: '14px' }}>
            <h3 style={{ color: '#f59e0b', display: 'flex', alignItems: 'center', gap: '8px', margin: '0 0 6px 0', fontSize: '0.92rem' }}>
              <Zap size={17} /> Full-Throttle Alignment (M+W+D Lead)
            </h3>
            <p style={{ fontSize: '0.75rem', color: '#94a3b8', margin: '0 0 10px 0' }}>Simultaneously Leading across Monthly, Weekly, and Daily.</p>
            {multiTimeframePlaybooks.fullThrottle.length === 0 ? <p style={{ color: '#64748b', fontSize: '0.8rem' }}>No active setups.</p> : multiTimeframePlaybooks.fullThrottle.map((s, i) => (
              <div key={i} onClick={() => setModalData(s)} style={{ cursor: 'pointer', marginBottom: '10px', fontSize: '0.82rem', paddingBottom: '8px', borderBottom: '1px solid rgba(255,255,255,0.05)' }}>
                <strong style={{ color: '#f8fafc' }}>{s.name} ({s.ticker})</strong>
                <span style={{ color: '#94a3b8', display: 'block', fontSize: '0.7rem', fontFamily: 'monospace', marginTop: '2px' }}>{s.status}</span>
                <span style={{ color: s.confluence?.color, display: 'block', fontSize: '0.7rem', fontWeight: 700, marginTop: '2px' }}>{s.confluence?.shortBadge}</span>
              </div>
            ))}
          </div>

          {/* Exhaustion Warnings */}
          <div className="stat-card" style={{ padding: '14px' }}>
            <h3 style={{ color: '#ef4444', display: 'flex', alignItems: 'center', gap: '8px', margin: '0 0 6px 0', fontSize: '0.92rem' }}>
              <AlertCircle size={17} /> Exhaustion Breakdowns
            </h3>
            <p style={{ fontSize: '0.75rem', color: '#94a3b8', margin: '0 0 10px 0' }}>Monthly leaders rolling over on Weekly & Daily.</p>
            {multiTimeframePlaybooks.exhaustionWarnings.length === 0 ? <p style={{ color: '#64748b', fontSize: '0.8rem' }}>No active warnings.</p> : multiTimeframePlaybooks.exhaustionWarnings.map((s, i) => (
              <div key={i} onClick={() => setModalData(s)} style={{ cursor: 'pointer', marginBottom: '10px', fontSize: '0.82rem', paddingBottom: '8px', borderBottom: '1px solid rgba(255,255,255,0.05)' }}>
                <strong style={{ color: '#f8fafc' }}>{s.name} ({s.ticker})</strong>
                <span style={{ color: '#94a3b8', display: 'block', fontSize: '0.7rem', fontFamily: 'monospace', marginTop: '2px' }}>{s.status}</span>
                <span style={{ color: s.confluence?.color, display: 'block', fontSize: '0.7rem', fontWeight: 700, marginTop: '2px' }}>{s.confluence?.shortBadge}</span>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* =====================================================================
          6B. RRG INSTITUTIONAL TOP STOCK PICKS MATRIX (MTF, EMERGING, MEAN REVERSION, EXTENDED)
      ===================================================================== */}
      <div className="glass-card" style={{
        padding: '18px 20px',
        background: 'linear-gradient(180deg, rgba(15, 23, 42, 0.90) 0%, rgba(9, 13, 22, 0.96) 100%)',
        border: '1px solid rgba(56, 189, 248, 0.25)'
      }}>
        <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: '12px', marginBottom: '14px' }}>
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
              <span style={{
                background: 'rgba(16, 185, 129, 0.15)',
                border: '1px solid rgba(16, 185, 129, 0.4)',
                color: '#10b981',
                padding: '2px 8px',
                borderRadius: '6px',
                fontSize: '0.68rem',
                fontWeight: 800,
                letterSpacing: '0.07em'
              }}>
                RRG × STAGE ANALYSIS × OPTIONS FLOW STOCK ENGINE
              </span>
              <span style={{ fontSize: '0.72rem', color: '#94a3b8', fontFamily: 'monospace' }}>
                Click any stock for Deep Technical Chart • Click Sector ETF pill for RRG Sector Breakdown
              </span>
            </div>
            <h2 style={{ margin: '5px 0 3px 0', fontSize: '1.18rem', color: '#f8fafc', display: 'flex', alignItems: 'center', gap: '8px' }}>
              <Zap color="#f59e0b" size={20} /> RRG Top Stock Picks: Multi-Timeframe Leaders, Emerging Leaders & Mean-Reversion Pullbacks
            </h2>
            <p style={{ margin: 0, fontSize: '0.8rem', color: '#94a3b8' }}>
              Isolates top underlying stocks across all 27 RRG sectors by Multi-Timeframe RRG Alignment, Early Stage 2 Turnarounds, Extended Stage 2 Mean-Reversion Pullbacks, and Climax Extension Risk.
            </p>
          </div>

          {/* Search, PBPE Filter & Category Filter Tabs */}
          <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '8px' }}>
            <button
              type="button"
              onClick={() => setOnlyPicksPbpeHigh(v => !v)}
              style={{
                cursor: 'pointer', padding: '5px 10px', borderRadius: '7px', fontSize: '0.72rem', fontWeight: 800,
                background: onlyPicksPbpeHigh ? 'rgba(16, 185, 129, 0.22)' : 'rgba(9, 13, 22, 0.9)',
                border: `1px solid ${onlyPicksPbpeHigh ? '#10b981' : 'rgba(255,255,255,0.14)'}`,
                color: onlyPicksPbpeHigh ? '#34d399' : '#cbd5e1'
              }}
              title="Filter actionable stock picks with PBPE breakout probability ≥ 65%"
            >
              {onlyPicksPbpeHigh ? '🎯 PBPE ≥ 65% ON' : '🎯 Filter PBPE ≥ 65%'}
            </button>
            <button
              type="button"
              onClick={() => scoreStockPicksPbpe(stockPicksTickers)}
              disabled={picksPbpeLoading}
              style={{
                display: 'inline-flex', alignItems: 'center', gap: '4px', cursor: 'pointer',
                padding: '5px 9px', borderRadius: '7px', fontSize: '0.71rem', fontWeight: 700,
                background: 'rgba(9, 13, 22, 0.9)', border: '1px solid rgba(56,189,248,0.3)', color: '#7dd3fc'
              }}
            >
              <RefreshCw size={11} className={picksPbpeLoading ? 'sc-spin' : ''} /> {picksPbpeLoading ? 'Scoring...' : 'Re-Score PBPE'}
            </button>
            <div style={{ display: 'flex', alignItems: 'center', gap: '6px', background: 'rgba(9, 13, 22, 0.9)', padding: '5px 10px', borderRadius: '8px', border: '1px solid rgba(255,255,255,0.12)' }}>
              <Search size={14} color="#94a3b8" />
              <input
                type="text"
                value={stockPickSearch}
                onChange={(e) => setStockPickSearch(e.target.value)}
                placeholder="Search ticker, ETF, stage..."
                style={{ background: 'transparent', border: 'none', color: '#f8fafc', fontSize: '0.76rem', outline: 'none', width: '165px' }}
              />
            </div>

            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '5px', background: 'rgba(9, 13, 22, 0.85)', padding: '4px', borderRadius: '8px', border: '1px solid rgba(255,255,255,0.08)' }}>
              {[
                { key: 'ALL', label: 'All 4 Buckets (Grid)', color: '#38bdf8' },
                { key: 'MTF', label: `🔥 Multi-Timeframe Leaders (${rrgStockPicks.mtfLeaders.length})`, color: '#10b981' },
                { key: 'EMERGING', label: `🌱 Emerging Leaders (${rrgStockPicks.emergingPicks.length})`, color: '#3b82f6' },
                { key: 'MEAN_REV', label: `🎣 Mean Reversion / Extended Dip (${rrgStockPicks.meanReversionPicks.length})`, color: '#f59e0b' },
                { key: 'EXTENDED', label: `⚠️ Overextended / Trim Watch (${rrgStockPicks.extendedTrimPicks.length})`, color: '#ef4444' }
              ].map(tab => {
                const active = stockPickCategory === tab.key;
                return (
                  <button
                    key={tab.key}
                    onClick={() => setStockPickCategory(tab.key)}
                    style={{
                      cursor: 'pointer',
                      padding: '5px 10px',
                      borderRadius: '6px',
                      fontSize: '0.72rem',
                      fontWeight: 800,
                      border: active ? `1px solid ${tab.color}` : '1px solid transparent',
                      background: active ? `${tab.color}22` : 'transparent',
                      color: active ? tab.color : '#94a3b8',
                      transition: 'all 0.15s'
                    }}
                  >
                    {tab.label}
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        {/* 4-Category Stock Pick Columns / Expanded View */}
        {(() => {
          const allSections = [
            {
              key: 'MTF',
              title: '🔥 Multi-Timeframe Leaders (M × W × D Aligned)',
              subtitle: 'Stage 2 Uptrend Leaders in sectors Leading/Improving across Monthly, Weekly & Daily with institutional RS & Options Call flow.',
              accent: '#10b981',
              border: 'rgba(16, 185, 129, 0.32)',
              bg: 'rgba(16, 185, 129, 0.05)',
              badgeLabel: 'MTF LEADER',
              items: rrgStockPicks.mtfLeaders
            },
            {
              key: 'EMERGING',
              title: '🌱 Emerging Leaders (OOS-Calibrated Stage 2 & MTF Rotation)',
              subtitle: 'Stage 2 stocks (>50-SMA, positive 1M/3M RS, >=50% range close, accumulation >=1.05x) in calibrated MTF Emerging sectors (or Sector-Tailwind scanner).',
              accent: '#3b82f6',
              border: 'rgba(59, 130, 246, 0.32)',
              bg: 'rgba(59, 130, 246, 0.05)',
              badgeLabel: 'EMERGING PICK',
              items: rrgStockPicks.emergingPicks
            },
            {
              key: 'MEAN_REV',
              title: '🎣 Mean Reversion & Extended Pullback Leaders',
              subtitle: 'Structural Stage 2 leaders & extended stocks pulling back into 10/21-EMA support, Oversold Bounce, or Daily RRG dip in Leading M/W sectors.',
              accent: '#f59e0b',
              border: 'rgba(245, 158, 11, 0.32)',
              bg: 'rgba(245, 158, 11, 0.05)',
              badgeLabel: 'MEAN-REV DIP BUY',
              items: rrgStockPicks.meanReversionPicks
            },
            {
              key: 'EXTENDED',
              title: '⚠️ Overextended / Exhaustion Mean-Reversion Watch',
              subtitle: 'Stocks stretched >= 20% above 200-SMA or in Weakening sectors with MACD/RSI exhaustion where profit-trimming or pullback caution is warranted.',
              accent: '#ef4444',
              border: 'rgba(239, 68, 68, 0.32)',
              bg: 'rgba(239, 68, 68, 0.05)',
              badgeLabel: 'EXTENDED / TRIM',
              items: rrgStockPicks.extendedTrimPicks
            }
          ];

          const visibleSections = stockPickCategory === 'ALL'
            ? allSections
            : allSections.filter(s => s.key === stockPickCategory);

          const isSingleExpanded = visibleSections.length === 1;

          return (
            <div style={{
              display: 'grid',
              gridTemplateColumns: isSingleExpanded ? '1fr' : 'repeat(auto-fit, minmax(310px, 1fr))',
              gap: '14px'
            }}>
              {visibleSections.map(section => {
                const displayLimit = isSingleExpanded ? 16 : 8;
                const filteredByPbpe = onlyPicksPbpeHigh
                  ? section.items.filter(st => {
                      const p = picksPbpeMap[st.ticker];
                      return p && Number(p.total_probability || 0) >= 65;
                    })
                  : section.items;
                const stocks = filteredByPbpe.slice(0, displayLimit);

                return (
                  <div
                    key={section.key}
                    style={{
                      background: section.bg,
                      border: `1px solid ${section.border}`,
                      borderRadius: '12px',
                      padding: '14px',
                      display: 'flex',
                      flexDirection: 'column',
                      gap: '10px'
                    }}
                  >
                    {/* Column Header */}
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '8px', borderBottom: '1px solid rgba(255,255,255,0.07)', paddingBottom: '8px' }}>
                      <div>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                          <h3 style={{ margin: 0, fontSize: '0.94rem', color: section.accent, fontWeight: 800 }}>
                            {section.title}
                          </h3>
                          <span style={{
                            fontSize: '0.66rem',
                            fontFamily: 'monospace',
                            fontWeight: 800,
                            padding: '2px 7px',
                            borderRadius: '999px',
                            background: `${section.accent}22`,
                            color: section.accent,
                            border: `1px solid ${section.accent}55`
                          }}>
                            {section.items.length} PICKS
                          </span>
                        </div>
                        <p style={{ margin: '3px 0 0 0', fontSize: '0.73rem', color: '#94a3b8', lineHeight: 1.35 }}>
                          {section.subtitle}
                        </p>
                      </div>

                      {stockPickCategory === 'ALL' && section.items.length > 8 && (
                        <button
                          onClick={() => setStockPickCategory(section.key)}
                          style={{
                            cursor: 'pointer',
                            background: 'rgba(15, 23, 42, 0.85)',
                            border: `1px solid ${section.accent}55`,
                            color: section.accent,
                            borderRadius: '6px',
                            padding: '3px 8px',
                            fontSize: '0.67rem',
                            fontWeight: 800,
                            whiteSpace: 'nowrap'
                          }}
                        >
                          View All {section.items.length} →
                        </button>
                      )}
                    </div>

                    {/* Stock Cards List / Grid */}
                    {stocks.length === 0 ? (
                      <div style={{ padding: '16px', textAlign: 'center', color: '#64748b', fontSize: '0.8rem' }}>
                        No stocks currently matching this RRG filter.
                      </div>
                    ) : (
                      <div style={{
                        display: 'grid',
                        gridTemplateColumns: isSingleExpanded ? 'repeat(auto-fill, minmax(290px, 1fr))' : '1fr',
                        gap: '8px',
                        maxHeight: isSingleExpanded ? 'none' : '560px',
                        overflowY: isSingleExpanded ? 'visible' : 'auto',
                        paddingRight: '2px'
                      }}>
                        {stocks.map((st, idx) => {
                          const stageColor = st.stage.includes('Early Stage 2')
                            ? '#38bdf8'
                            : st.stage.includes('Stage 2')
                            ? '#10b981'
                            : st.stage.includes('Stage 1')
                            ? '#f59e0b'
                            : '#94a3b8';

                          const extPct = Number(st.dist_200sma || 0);
                          const extColor = extPct >= 22
                            ? '#ef4444'
                            : extPct >= 12
                            ? '#f59e0b'
                            : extPct >= 0
                            ? '#10b981'
                            : '#38bdf8';

                          return (
                            <div
                              key={`${section.key}-${st.ticker}`}
                              onClick={() => fetchTickerData && fetchTickerData(st.ticker)}
                              style={{
                                cursor: 'pointer',
                                background: 'rgba(9, 13, 22, 0.82)',
                                border: '1px solid rgba(255, 255, 255, 0.08)',
                                borderRadius: '9px',
                                padding: '9px 11px',
                                transition: 'all 0.15s'
                              }}
                              onMouseEnter={(e) => {
                                e.currentTarget.style.borderColor = section.accent;
                                e.currentTarget.style.background = 'rgba(15, 23, 42, 0.95)';
                              }}
                              onMouseLeave={(e) => {
                                e.currentTarget.style.borderColor = 'rgba(255, 255, 255, 0.08)';
                                e.currentTarget.style.background = 'rgba(9, 13, 22, 0.82)';
                              }}
                            >
                              {/* Row 1: Rank + Ticker + Sector Badge + MTF Tag + 1D Perf */}
                              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '6px', marginBottom: '5px' }}>
                                <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flexWrap: 'wrap' }}>
                                  <span style={{ fontSize: '0.66rem', fontFamily: 'monospace', color: '#64748b', fontWeight: 800 }}>
                                    #{idx + 1}
                                  </span>
                                  <strong style={{ fontSize: '0.92rem', color: '#f8fafc', fontFamily: 'monospace', letterSpacing: '0.02em' }}>
                                    {st.ticker}
                                  </strong>
                                  <button
                                    type="button"
                                    onClick={(e) => {
                                      e.stopPropagation();
                                      if (st.sectorObj) {
                                        setSelectedInspectorName(st.sectorObj.name);
                                        setModalData(st.sectorObj);
                                      }
                                    }}
                                    title={`Inspect ${st.sectorName} (${st.sectorTicker}) RRG Sector`}
                                    style={{
                                      cursor: 'pointer',
                                      background: 'rgba(56, 189, 248, 0.12)',
                                      border: '1px solid rgba(56, 189, 248, 0.3)',
                                      color: '#38bdf8',
                                      borderRadius: '4px',
                                      padding: '1px 6px',
                                      fontSize: '0.65rem',
                                      fontFamily: 'monospace',
                                      fontWeight: 800
                                    }}
                                  >
                                    {st.sectorTicker} • {st.mtfTag}
                                  </button>
                                  <span style={{
                                    fontSize: '0.63rem',
                                    fontWeight: 800,
                                    padding: '1px 6px',
                                    borderRadius: '4px',
                                    background: `${stageColor}18`,
                                    color: stageColor,
                                    border: `1px solid ${stageColor}44`
                                  }}>
                                    {st.stage}
                                  </span>
                                </div>

                                <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                                  <span style={{
                                    fontFamily: 'monospace',
                                    fontSize: '0.78rem',
                                    fontWeight: 800,
                                    color: st.perf >= 0 ? '#10b981' : '#f87171'
                                  }}>
                                    {st.perf >= 0 ? '+' : ''}{st.perf.toFixed(2)}%
                                  </span>
                                  {section.key === 'EMERGING' && (
                                    <button
                                      type="button"
                                      onClick={(e) => handleFlagEmerging(e, { ticker: st.ticker, sectorTicker: st.sectorTicker, bucket: 'EMERGING_PICK', reason: `False positive Emerging Pick (${st.setupThesis})` })}
                                      title="Flag false positive for >=100-stock feedback loop"
                                      style={{
                                        cursor: 'pointer',
                                        background: flaggedTickers[st.ticker] ? 'rgba(16, 185, 129, 0.15)' : 'rgba(239, 68, 68, 0.12)',
                                        border: `1px solid ${flaggedTickers[st.ticker] ? 'rgba(16, 185, 129, 0.4)' : 'rgba(239, 68, 68, 0.35)'}`,
                                        color: flaggedTickers[st.ticker] ? '#10b981' : '#f87171',
                                        borderRadius: '4px',
                                        padding: '1px 5px',
                                        fontSize: '0.62rem',
                                        fontWeight: 700
                                      }}
                                    >
                                      {flaggedTickers[st.ticker] ? '✓' : '✗ Flag'}
                                    </button>
                                  )}
                                </div>
                              </div>

                              {/* Row 2: Setup Thesis / Pullback / Ignition Reason */}
                              <div style={{
                                fontSize: '0.71rem',
                                color: '#e2e8f0',
                                fontWeight: 600,
                                marginBottom: '6px',
                                padding: '3px 7px',
                                borderRadius: '5px',
                                background: `${section.accent}12`,
                                borderLeft: `2px solid ${section.accent}`
                              }}>
                                {st.setupThesis}
                              </div>

                              {/* Row 3: Quantitative Telemetry Bar (1M RS vs SPY, % vs 200-SMA, Options Call %, Momentum) */}
                              <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: '6px', fontSize: '0.68rem', fontFamily: 'monospace' }}>
                                <span style={{ color: '#cbd5e1' }}>
                                  1M RS: <strong style={{ color: st.rs_spy_1mo >= 0 ? '#10b981' : '#f87171' }}>
                                    {st.rs_spy_1mo >= 0 ? '+' : ''}{st.rs_spy_1mo.toFixed(1)}%
                                  </strong>
                                </span>

                                <span style={{ color: '#cbd5e1' }}>
                                  200MA: <strong style={{ color: extColor }}>
                                    {extPct >= 0 ? '+' : ''}{extPct.toFixed(1)}%
                                  </strong>
                                </span>

                                <span style={{ color: '#cbd5e1' }}>
                                  Calls: <strong style={{ color: st.callPct >= 55 ? '#10b981' : st.callPct <= 45 ? '#f87171' : '#fbbf24' }}>
                                    {st.callPct.toFixed(0)}%
                                  </strong>
                                  {st.netDelta !== 0 && (
                                    <span style={{ color: st.netDelta > 0 ? '#10b981' : '#f87171', marginLeft: '4px' }}>
                                      ({formatDollarFlow(st.netDelta)})
                                    </span>
                                  )}
                                </span>

                                <span style={{
                                  color: st.momentum_color === 'bullish' ? '#10b981' : st.momentum_color === 'warning' ? '#f59e0b' : st.momentum_color === 'bearish' ? '#ef4444' : '#94a3b8',
                                  fontWeight: 700,
                                  fontFamily: 'sans-serif',
                                  fontSize: '0.66rem'
                                }}>
                                  {st.momentum_text}
                                </span>
                              </div>

                              {/* Row 4: Institutional PBPE · Ext · ATR Trade Plan · Confluence · Deep-Links */}
                              {(() => {
                                const pInfo = picksPbpeMap[st.ticker];
                                const pProb = pInfo ? Math.round(Number(pInfo.total_probability || 0)) : null;
                                const pReg = pInfo?.regime_classification || '';
                                const pTag = pReg === 'ABSORPTION_SQUEEZE' ? 'SQZ' : pReg === 'DISTRIBUTION_TRAP' ? 'TRAP' : 'NEU';
                                const pCol = pReg === 'ABSORPTION_SQUEEZE' ? '#10b981' : pReg === 'DISTRIBUTION_TRAP' ? '#f43f5e' : '#fbbf24';
                                return (
                                  <div style={{
                                    display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center',
                                    gap: '5px', marginTop: '6px', paddingTop: '5px', borderTop: '1px solid rgba(255,255,255,0.06)',
                                    fontSize: '0.64rem', fontFamily: 'monospace'
                                  }}>
                                    <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '4px' }}>
                                      {pProb !== null && (
                                        <span style={{
                                          padding: '1px 5px', borderRadius: '4px', fontWeight: 800,
                                          background: `${pCol}1e`, color: pCol, border: `1px solid ${pCol}44`
                                        }}>
                                          PBPE {pProb}% {pTag}
                                        </span>
                                      )}
                                      {st.ext_flag && (
                                        <span style={{
                                          padding: '1px 5px', borderRadius: '4px', fontWeight: 800,
                                          background: st.ext_flag === 'IDEAL' ? 'rgba(16,185,129,0.16)' : st.ext_flag === 'EXTENDED' ? 'rgba(245,158,11,0.16)' : 'rgba(148,163,184,0.14)',
                                          color: st.ext_flag === 'IDEAL' ? '#34d399' : st.ext_flag === 'EXTENDED' ? '#fbbf24' : '#cbd5e1'
                                        }}>
                                          {st.ext_flag}
                                        </span>
                                      )}
                                      {st.atr_ext_20 != null && (
                                        <span style={{ color: st.ext_guard === 'EXTENDED' ? '#fbbf24' : '#94a3b8' }}>
                                          {st.atr_ext_20}ATR
                                        </span>
                                      )}
                                      {st.earnings_risk_flag && (
                                        <span style={{ padding: '1px 4px', borderRadius: '4px', background: 'rgba(245,158,11,0.2)', color: '#fbbf24', fontWeight: 800 }}>
                                          ⚠️ EARN {st.days_to_earnings}d
                                        </span>
                                      )}
                                      {st.trade_plan?.entry && (
                                        <span style={{ color: '#cbd5e1' }} title={st.trade_plan.note || ''}>
                                          E${st.trade_plan.entry}/S${st.trade_plan.stop}/T1${st.trade_plan.target_1}
                                        </span>
                                      )}
                                      {(st.confluence_badges || []).slice(0, 2).map((b, bi) => (
                                        <span key={bi} style={{
                                          padding: '1px 4px', borderRadius: '4px', fontWeight: 700,
                                          background: 'rgba(15,23,42,0.85)', border: '1px solid rgba(56,189,248,0.25)',
                                          color: b.tone === 'bull' ? '#6ee7b7' : '#cbd5e1'
                                        }} title={b.title}>
                                          {b.tag}
                                        </span>
                                      ))}
                                    </div>
                                    <div style={{ display: 'flex', gap: '3px' }} onClick={(e) => e.stopPropagation()}>
                                      <button type="button" onClick={() => fetchTickerData && fetchTickerData(st.ticker)} style={{ cursor: 'pointer', padding: '1px 5px', borderRadius: '4px', fontSize: '0.62rem', fontWeight: 700, border: '1px solid rgba(56,189,248,0.35)', background: 'rgba(15,23,42,0.85)', color: '#7dd3fc' }}>Chart</button>
                                      {onInspectMarketProfile && (
                                        <button type="button" onClick={() => onInspectMarketProfile(st.ticker)} style={{ cursor: 'pointer', padding: '1px 5px', borderRadius: '4px', fontSize: '0.62rem', fontWeight: 700, border: '1px solid rgba(56,189,248,0.35)', background: 'rgba(15,23,42,0.85)', color: '#7dd3fc' }}>MP</button>
                                      )}
                                      {onInspectFootprint && (
                                        <button type="button" onClick={() => onInspectFootprint(st.ticker)} style={{ cursor: 'pointer', padding: '1px 5px', borderRadius: '4px', fontSize: '0.62rem', fontWeight: 700, border: '1px solid rgba(56,189,248,0.35)', background: 'rgba(15,23,42,0.85)', color: '#7dd3fc' }}>FP</button>
                                      )}
                                      {onInspectStageCanslim && (
                                        <button type="button" onClick={() => onInspectStageCanslim(st.ticker)} style={{ cursor: 'pointer', padding: '1px 5px', borderRadius: '4px', fontSize: '0.62rem', fontWeight: 700, border: '1px solid rgba(16,185,129,0.35)', background: 'rgba(15,23,42,0.85)', color: '#6ee7b7' }}>Stage</button>
                                      )}
                                    </div>
                                  </div>
                                );
                              })()}
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          );
        })()}
      </div>

      {/* =====================================================================
          7. QUANTITATIVE MULTI-SESSION SECTOR + OPTIONS FLOW LEDGER
      ===================================================================== */}
      <div className="glass-card" style={{ padding: '18px 20px' }}>
        <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: '12px', marginBottom: '14px' }}>
          <div>
            <h2 style={{ margin: 0, fontSize: '1.15rem', color: '#f8fafc', display: 'flex', alignItems: 'center', gap: '8px' }}>
              <List color="#38bdf8" size={20} /> Quantitative Sector Rotation & Options Confluence Ledger ({timeframeLabel})
            </h2>
            <span style={{ fontSize: '0.78rem', color: '#94a3b8' }}>
              Click any column header to sort • Compare {lookback}-Session RRG Flow vs. Options Call %, Net Delta ($Δ), and Dealer GEX
            </span>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', background: 'rgba(9, 13, 22, 0.85)', padding: '6px 12px', borderRadius: '8px', border: '1px solid rgba(255,255,255,0.1)' }}>
            <Search size={15} color="#94a3b8" />
            <input
              type="text"
              value={tableSearch}
              onChange={(e) => setTableSearch(e.target.value)}
              placeholder="Filter sector, ETF, divergence..."
              style={{ background: 'transparent', border: 'none', color: '#f8fafc', fontSize: '0.8rem', outline: 'none', width: '210px' }}
            />
          </div>
        </div>

        <div style={{ overflowX: 'auto' }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', fontSize: '0.79rem' }}>
            <thead>
              <tr style={{ borderBottom: '1px solid rgba(255,255,255,0.12)', color: '#94a3b8', fontSize: '0.7rem', textTransform: 'uppercase' }}>
                <th onClick={() => handleSortClick('rank')} style={{ padding: '10px 6px', cursor: 'pointer' }}>Rank {tableSortField === 'rank' ? (tableSortAsc ? '↑' : '↓') : ''}</th>
                <th style={{ padding: '10px 6px' }}>Sector / ETF</th>
                <th style={{ padding: '10px 6px' }}>Quadrant</th>
                <th style={{ padding: '10px 6px' }}>MTF (M/W/D)</th>
                <th style={{ padding: '10px 6px' }}>Price×BR×Opt</th>
                <th style={{ padding: '10px 6px' }}>Crossing ETA</th>
                <th onClick={() => handleSortClick('x')} style={{ padding: '10px 6px', cursor: 'pointer' }}>Ratio {tableSortField === 'x' ? (tableSortAsc ? '↑' : '↓') : ''}</th>
                <th onClick={() => handleSortClick('y')} style={{ padding: '10px 6px', cursor: 'pointer' }}>Mom {tableSortField === 'y' ? (tableSortAsc ? '↑' : '↓') : ''}</th>
                <th onClick={() => handleSortClick('dx')} style={{ padding: '10px 6px', cursor: 'pointer', color: '#38bdf8' }}>{lookback}S ΔRatio {tableSortField === 'dx' ? (tableSortAsc ? '↑' : '↓') : ''}</th>
                <th onClick={() => handleSortClick('dy')} style={{ padding: '10px 6px', cursor: 'pointer', color: '#38bdf8' }}>{lookback}S ΔMom {tableSortField === 'dy' ? (tableSortAsc ? '↑' : '↓') : ''}</th>
                <th onClick={() => handleSortClick('callVolPct')} style={{ padding: '10px 6px', cursor: 'pointer', color: '#fbbf24' }}>Call % (PCR) {tableSortField === 'callVolPct' ? (tableSortAsc ? '↑' : '↓') : ''}</th>
                <th onClick={() => handleSortClick('netDeltaFlow')} style={{ padding: '10px 6px', cursor: 'pointer', color: '#fbbf24' }}>Opt Net Δ ($) {tableSortField === 'netDeltaFlow' ? (tableSortAsc ? '↑' : '↓') : ''}</th>
                <th onClick={() => handleSortClick('netGex')} style={{ padding: '10px 6px', cursor: 'pointer', color: '#fbbf24' }}>Dealer GEX {tableSortField === 'netGex' ? (tableSortAsc ? '↑' : '↓') : ''}</th>
                <th style={{ padding: '10px 6px' }}>RRG × Options Verdict</th>
                <th style={{ padding: '10px 6px' }}>Top Component Stocks</th>
              </tr>
            </thead>
            <tbody>
              {sortedTableRows.map((sec) => {
                const qStyle = QUAD_META[sec.curQuad] || QUAD_META.Unknown;
                return (
                  <tr
                    key={sec.name}
                    onClick={() => { setSelectedInspectorName(sec.name); setModalData(sec); }}
                    style={{ borderBottom: '1px solid rgba(255,255,255,0.05)', cursor: 'pointer', transition: 'background 0.15s' }}
                    onMouseEnter={(e) => { e.currentTarget.style.background = 'rgba(56, 189, 248, 0.06)'; }}
                    onMouseLeave={(e) => { e.currentTarget.style.background = 'transparent'; }}
                  >
                    <td style={{ padding: '9px 6px', fontFamily: 'monospace', fontWeight: 800, color: '#cbd5e1' }}>#{sec.rank}</td>
                    <td style={{ padding: '9px 6px' }}>
                      <strong style={{ color: '#f8fafc' }}>{sec.name}</strong>{' '}
                      <span style={{ color: '#38bdf8', fontFamily: 'monospace', fontWeight: 700 }}>({sec.ticker})</span>
                    </td>
                    <td style={{ padding: '9px 6px' }}>
                      <span style={{
                        fontSize: '0.67rem',
                        fontWeight: 800,
                        padding: '2px 7px',
                        borderRadius: '999px',
                        background: qStyle.bg,
                        color: qStyle.color,
                        border: `1px solid ${qStyle.border}`
                      }}>
                        {sec.curQuad}
                      </span>
                    </td>
                    <td style={{ padding: '9px 6px', fontFamily: 'monospace', fontSize: '0.72rem' }}>
                      <span style={{ color: QUAD_META[sec.mQuad]?.color, fontWeight: 700 }}>{QUAD_META[sec.mQuad]?.short?.[0]}</span>
                      {'/'}
                      <span style={{ color: QUAD_META[sec.wQuad]?.color, fontWeight: 700 }}>{QUAD_META[sec.wQuad]?.short?.[0]}</span>
                      {'/'}
                      <span style={{ color: QUAD_META[sec.dQuad]?.color, fontWeight: 700 }}>{QUAD_META[sec.dQuad]?.short?.[0]}</span>
                    </td>
                    <td style={{ padding: '9px 6px' }}>
                      <span style={{
                        fontSize: '0.65rem', fontWeight: 800, padding: '2px 6px', borderRadius: '4px',
                        background: sec.tripleCheck?.bg, color: sec.tripleCheck?.color, whiteSpace: 'nowrap'
                      }} title={sec.breadthSync ? `Breadth: ${sec.breadthSync.breadth_quad} (>50d ${sec.breadthSync.pct_50}%)` : ''}>
                        {sec.tripleCheck?.short || '—'}
                      </span>
                    </td>
                    <td style={{ padding: '9px 6px', fontFamily: 'monospace', fontSize: '0.72rem', color: sec.crossingTarget === 'Leading' ? '#10b981' : '#94a3b8', whiteSpace: 'nowrap' }}>
                      {sec.crossingTarget ? `→ ${sec.crossingTarget} ~${sec.crossingEtaDays}d` : '—'}
                    </td>
                    <td style={{ padding: '9px 6px', fontFamily: 'monospace', fontWeight: 700, color: sec.x >= 100 ? '#10b981' : '#f87171' }}>
                      {sec.x.toFixed(1)}
                    </td>
                    <td style={{ padding: '9px 6px', fontFamily: 'monospace', fontWeight: 700, color: sec.y >= 100 ? '#10b981' : '#f87171' }}>
                      {sec.y.toFixed(1)}
                    </td>
                    <td style={{ padding: '9px 6px', fontFamily: 'monospace', fontWeight: 800, color: sec.dx >= 0 ? '#10b981' : '#f87171' }}>
                      {sec.dx >= 0 ? '+' : ''}{sec.dx.toFixed(1)}
                    </td>
                    <td style={{ padding: '9px 6px', fontFamily: 'monospace', fontWeight: 800, color: sec.dy >= 0 ? '#10b981' : '#f87171' }}>
                      {sec.dy >= 0 ? '+' : ''}{sec.dy.toFixed(1)}
                    </td>
                    <td style={{ padding: '9px 6px', fontFamily: 'monospace', fontWeight: 700, color: sec.callVolPct >= 56 ? '#10b981' : sec.callVolPct <= 45 ? '#f87171' : '#cbd5e1' }}>
                      {sec.callVolPct.toFixed(1)}% <span style={{ color: '#64748b', fontSize: '0.68rem' }}>({sec.pcrVol.toFixed(2)})</span>
                    </td>
                    <td style={{ padding: '9px 6px', fontFamily: 'monospace', fontWeight: 800, color: sec.netDeltaFlow >= 0 ? '#10b981' : '#f87171' }}>
                      {formatDollarFlow(sec.netDeltaFlow)}
                    </td>
                    <td style={{ padding: '9px 6px', fontFamily: 'monospace', fontWeight: 700, color: sec.netGex >= 0 ? '#10b981' : '#ef4444' }}>
                      {sec.netGex >= 0 ? '+' : ''}{sec.netGex.toFixed(1)}M
                    </td>
                    <td style={{ padding: '9px 6px' }}>
                      <span style={{
                        fontSize: '0.67rem',
                        fontWeight: 800,
                        padding: '2px 7px',
                        borderRadius: '5px',
                        background: sec.confluence.bg,
                        color: sec.confluence.color,
                        border: `1px solid ${sec.confluence.border}`,
                        whiteSpace: 'nowrap'
                      }}>
                        {sec.confluence.shortBadge}
                      </span>
                    </td>
                    <td style={{ padding: '9px 6px' }} onClick={(e) => e.stopPropagation()}>
                      <div style={{ display: 'flex', gap: '4px', flexWrap: 'wrap' }}>
                        {(sec.topStocksList || []).slice(0, 3).map(st => (
                          <button
                            key={st.ticker}
                            onClick={() => fetchTickerData(st.ticker)}
                            style={{
                              cursor: 'pointer',
                              background: 'rgba(56, 189, 248, 0.12)',
                              border: '1px solid rgba(56, 189, 248, 0.3)',
                              color: '#38bdf8',
                              borderRadius: '4px',
                              padding: '2px 6px',
                              fontSize: '0.7rem',
                              fontFamily: 'monospace',
                              fontWeight: 700
                            }}
                          >
                            {st.ticker}
                          </button>
                        ))}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* =====================================================================
          10-YEAR SECTOR FLOW MARKET TOP / BOTTOM PREDICTOR (2016-2026)
      ===================================================================== */}
      <div style={{ marginTop: '24px' }}>
        <SectorFlowTopBottomPredictor onTickerClick={fetchTickerData} />
      </div>

    </div>
  );
}
