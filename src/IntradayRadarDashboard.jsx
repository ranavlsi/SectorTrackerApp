import React, { useState, useEffect, useMemo, useRef } from 'react';
import {
  Radio, Zap, Flame, TrendingUp, Activity, Target, Search,
  RefreshCw, Layers, Copy, Check, LayoutGrid, List, Sparkles,
  Crosshair, ArrowUpRight, ShieldAlert, BarChart2, Info
} from 'lucide-react';
import TerminalInfoGuide, { INTRADAY_RADAR_GUIDE_TABS } from './TerminalInfoGuide';
import IntradayRadarChartModal from './IntradayRadarChartModal';

/**
 * Premarket (04:00-09:30 ET) + Intraday Session Curve + PMH/PML + Anchored VWAP + 15m ORB Sparkline
 */
const IntradaySessionSparkline = ({ intradaySpark, height = 74, width = 280 }) => {
  if (!intradaySpark || !Array.isArray(intradaySpark.price) || intradaySpark.price.length < 5) {
    return (
      <div style={{ width: '100%', height, display: 'flex', alignItems: 'center', justifyContent: 'center', background: 'rgba(2,6,23,0.5)', borderRadius: 8, fontSize: '0.68rem', color: '#64748b' }}>
        Premarket &amp; Intraday Tape Loading...
      </div>
    );
  }

  const prices = intradaySpark.price;
  const vwap = intradaySpark.vwap || [];
  const tfLabel = intradaySpark.tf_label || '5m';
  const isExtendedTf = tfLabel !== '5m';
  const pmh = isExtendedTf ? null : intradaySpark.pmh;
  const pml = isExtendedTf ? null : intradaySpark.pml;
  const pmSplitIdx = isExtendedTf ? 0 : (intradaySpark.pm_split_idx ?? 6);
  const orbHigh = isExtendedTf ? null : intradaySpark.orb_high;
  const orbLow = isExtendedTf ? null : intradaySpark.orb_low;
  const fvgZone = isExtendedTf ? null : intradaySpark.fvg_zone;
  const ifvgZone = isExtendedTf ? null : intradaySpark.ifvg_zone;
  const sweepLvl = isExtendedTf ? null : intradaySpark.sweep_level;
  const sweepSide = intradaySpark.sweep_side;
  const pat = intradaySpark.pattern_overlay;

  const allVals = [...prices, ...vwap];
  if (pmh) allVals.push(pmh);
  if (pml) allVals.push(pml);
  if (orbHigh) allVals.push(orbHigh);
  if (orbLow) allVals.push(orbLow);
  if (fvgZone?.low) allVals.push(fvgZone.low, fvgZone.high);
  if (ifvgZone?.low) allVals.push(ifvgZone.low, ifvgZone.high);
  if (sweepLvl) allVals.push(sweepLvl);
  if (pat?.upper_line) allVals.push(pat.upper_line.y1, pat.upper_line.y2);
  if (pat?.lower_line) allVals.push(pat.lower_line.y1, pat.lower_line.y2);
  if (pat?.breakout_level) allVals.push(pat.breakout_level);

  const minVal = Math.min(...allVals);
  const maxVal = Math.max(...allVals);
  const range = Math.max(0.01, maxVal - minVal);
  const padX = 6;
  const padY = 8;
  const innerW = width - padX * 2;
  const innerH = height - padY * 2;

  const toY = (v) => padY + innerH - ((v - minVal) / range) * innerH;
  const toPoints = (arr) =>
    arr
      .map((v, i) => {
        const x = padX + (i / Math.max(1, arr.length - 1)) * innerW;
        const y = toY(v);
        return `${x.toFixed(1)},${y.toFixed(1)}`;
      })
      .join(' ');

  const pricePts = toPoints(prices);
  const vwapPts = vwap.length === prices.length ? toPoints(vwap) : '';
  const isUp = prices[prices.length - 1] >= prices[0];
  const strokeColor = isUp ? '#10b981' : '#f43f5e';

  const pmhY = pmh ? Math.max(padY, Math.min(height - padY, toY(pmh))) : null;
  const pmlY = pml ? Math.max(padY, Math.min(height - padY, toY(pml))) : null;
  const orbHighY = orbHigh ? Math.max(padY, Math.min(height - padY, toY(orbHigh))) : null;
  const orbLowY = orbLow ? Math.max(padY, Math.min(height - padY, toY(orbLow))) : null;
  const fvgTopY = fvgZone?.high ? Math.max(padY, Math.min(height - padY, toY(fvgZone.high))) : null;
  const fvgBotY = fvgZone?.low ? Math.max(padY, Math.min(height - padY, toY(fvgZone.low))) : null;
  const ifvgTopY = ifvgZone?.high ? Math.max(padY, Math.min(height - padY, toY(ifvgZone.high))) : null;
  const ifvgBotY = ifvgZone?.low ? Math.max(padY, Math.min(height - padY, toY(ifvgZone.low))) : null;
  const sweepY = sweepLvl ? Math.max(padY, Math.min(height - padY, toY(sweepLvl))) : null;
  const pmSplitX = padX + (Math.min(pmSplitIdx, prices.length - 1) / Math.max(1, prices.length - 1)) * innerW;
  const lastX = padX + innerW;
  const lastY = toY(prices[prices.length - 1]);
  const toXFrac = (f) => padX + Math.max(0, Math.min(1, Number(f || 0))) * innerW;
  const clampY = (y) => Math.max(padY, Math.min(height - padY, y));
  const patUp = pat?.upper_line
    ? { x1: toXFrac(pat.upper_line.x1_frac), y1: clampY(toY(pat.upper_line.y1)), x2: toXFrac(pat.upper_line.x2_frac), y2: clampY(toY(pat.upper_line.y2)) }
    : null;
  const patLo = pat?.lower_line
    ? { x1: toXFrac(pat.lower_line.x1_frac), y1: clampY(toY(pat.lower_line.y1)), x2: toXFrac(pat.lower_line.x2_frac), y2: clampY(toY(pat.lower_line.y2)) }
    : null;

  return (
    <div style={{ background: 'rgba(2, 6, 23, 0.68)', borderRadius: '8px', border: '1px solid rgba(51, 65, 85, 0.5)', padding: '6px 8px' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 3, fontSize: '0.6rem', color: '#94a3b8' }}>
        <span style={{ fontWeight: 800, color: '#cbd5e1', letterSpacing: '0.03em' }}>
          {isExtendedTf ? `${tfLabel} RTH CHART PATTERN TAPE` : '23/5 OVERNIGHT + PREMARKET + INTRADAY TAPE'}
        </span>
        <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
          {!isExtendedTf && <span style={{ color: '#38bdf8', fontWeight: 700 }}>-- ONH/PMH</span>}
          <span style={{ color: '#fbbf24', fontWeight: 700 }}>― VWAP</span>
          {!isExtendedTf && <span style={{ color: '#ec4899', fontWeight: 700 }}>-- ORB</span>}
          {fvgZone && <span style={{ color: fvgZone.side === 'BULL' ? '#34d399' : '#fb7185', fontWeight: 700 }}>▭ FVG</span>}
          {ifvgZone && <span style={{ color: '#f59e0b', fontWeight: 700 }}>▭ IFVG</span>}
          {pat && (
            <span style={{ color: pat.status === 'BREAKING_OUT' ? '#34d399' : '#22d3ee', fontWeight: 800 }}>
              📐 {pat.timeframe ? `${pat.timeframe} ` : (isExtendedTf ? `${tfLabel} ` : '')}{pat.short_label}
            </span>
          )}
        </div>
      </div>

      <svg viewBox={`0 0 ${width} ${height}`} style={{ width: '100%', height: `${height}px`, display: 'block', overflow: 'visible' }}>
        {/* Overnight + Premarket Pre-Open Shaded Zone (21:00 - 09:30 ET) */}
        {pmSplitX > padX + 4 && (
          <rect
            x={padX}
            y={padY - 2}
            width={Math.max(8, pmSplitX - padX)}
            height={innerH + 4}
            fill="rgba(56, 189, 248, 0.07)"
          />
        )}
        {pmSplitX > padX + 4 && pmSplitX < width - padX - 4 && (
          <line x1={pmSplitX} y1={padY - 2} x2={pmSplitX} y2={height - padY + 2} stroke="rgba(56, 189, 248, 0.35)" strokeWidth="1" strokeDasharray="2,2" />
        )}

        {/* 15m ORB Shaded Zone */}
        {orbHighY !== null && orbLowY !== null && (
          <rect
            x={padX}
            y={Math.min(orbHighY, orbLowY)}
            width={innerW}
            height={Math.max(2, Math.abs(orbLowY - orbHighY))}
            fill="rgba(236, 72, 153, 0.07)"
          />
        )}

        {/* Active 5m FVG Zone Band */}
        {fvgTopY !== null && fvgBotY !== null && (
          <rect
            x={padX + innerW * 0.35}
            y={Math.min(fvgTopY, fvgBotY)}
            width={innerW * 0.65}
            height={Math.max(3, Math.abs(fvgBotY - fvgTopY))}
            fill={fvgZone?.side === 'BULL' ? 'rgba(16, 185, 129, 0.16)' : 'rgba(244, 63, 94, 0.16)'}
            stroke={fvgZone?.side === 'BULL' ? 'rgba(16, 185, 129, 0.45)' : 'rgba(244, 63, 94, 0.45)'}
            strokeWidth="0.6"
          />
        )}

        {/* Active 5m IFVG Zone Band */}
        {ifvgTopY !== null && ifvgBotY !== null && (
          <rect
            x={padX + innerW * 0.45}
            y={Math.min(ifvgTopY, ifvgBotY)}
            width={innerW * 0.55}
            height={Math.max(3, Math.abs(ifvgBotY - ifvgTopY))}
            fill="rgba(245, 158, 11, 0.14)"
            stroke="rgba(245, 158, 11, 0.6)"
            strokeWidth="0.7"
            strokeDasharray="2,2"
          />
        )}

        {/* Liquidity Sweep Pool Level */}
        {sweepY !== null && (
          <line
            x1={padX + innerW * 0.25}
            y1={sweepY}
            x2={width - padX}
            y2={sweepY}
            stroke={sweepSide === 'BEAR_BSL' ? '#fb7185' : '#34d399'}
            strokeWidth="1"
            strokeDasharray="1.5,2"
            opacity="0.85"
          />
        )}

        {/* Premarket High (PMH) & Low (PML) Reference Lines */}
        {pmhY !== null && (
          <line x1={padX} y1={pmhY} x2={width - padX} y2={pmhY} stroke="#38bdf8" strokeWidth="1.15" strokeDasharray="4,2" opacity="0.9" />
        )}
        {pmlY !== null && (
          <line x1={padX} y1={pmlY} x2={width - padX} y2={pmlY} stroke="#64748b" strokeWidth="0.9" strokeDasharray="2,3" opacity="0.7" />
        )}

        {/* ORB High Dashed Line */}
        {orbHighY !== null && Math.abs((pmhY || 0) - orbHighY) > 1.5 && (
          <line x1={padX} y1={orbHighY} x2={width - padX} y2={orbHighY} stroke="#ec4899" strokeWidth="1" strokeDasharray="3,3" opacity="0.85" />
        )}

        {/* Intraday VWAP Line */}
        {vwapPts && <polyline fill="none" stroke="#fbbf24" strokeWidth="1.4" strokeDasharray="2,2" points={vwapPts} opacity="0.9" />}

        {/* 5m Chart Pattern Geometry Overlay (Upper & Lower Trendlines / Cup Rim / Box) */}
        {patUp && (
          <line
            x1={patUp.x1}
            y1={patUp.y1}
            x2={patUp.x2}
            y2={patUp.y2}
            stroke={pat?.side === 'BEAR' ? '#fda4af' : '#22d3ee'}
            strokeWidth="1.35"
            strokeDasharray={pat?.status === 'BREAKING_OUT' ? undefined : '3,2'}
            opacity="0.92"
          />
        )}
        {patLo && (
          <line
            x1={patLo.x1}
            y1={patLo.y1}
            x2={patLo.x2}
            y2={patLo.y2}
            stroke={pat?.side === 'BEAR' ? '#f43f5e' : '#a78bfa'}
            strokeWidth="1.35"
            strokeDasharray={pat?.status === 'BREAKING_OUT' ? undefined : '3,2'}
            opacity="0.88"
          />
        )}

        {/* Premarket + Intraday Price Curve */}
        <polyline fill="none" stroke={strokeColor} strokeWidth="2.1" points={pricePts} />

        <circle cx={lastX} cy={lastY} r="3.2" fill={strokeColor} stroke="#fff" strokeWidth="1.2" />
      </svg>
    </div>
  );
};

/**
 * 30-Day Price + EMA10 + EMA21 + Normalized Gold RS Line Sparkline
 */
const MultiDayContextSparkline = ({ sparkline30d, isBlueDot, height = 74, width = 280 }) => {
  if (!sparkline30d || !Array.isArray(sparkline30d.close) || sparkline30d.close.length < 5) {
    return null;
  }

  const closes = sparkline30d.close;
  const ema10 = sparkline30d.ema10 || [];
  const ema21 = sparkline30d.ema21 || [];
  const rsNorm = sparkline30d.rs_norm || [];

  const allVals = [...closes, ...ema10, ...ema21];
  const minVal = Math.min(...allVals);
  const maxVal = Math.max(...allVals);
  const range = Math.max(0.01, maxVal - minVal);
  const padX = 6;
  const padY = 8;
  const innerW = width - padX * 2;
  const innerH = height - padY * 2;

  const toPoints = (arr) =>
    arr
      .map((v, i) => {
        const x = padX + (i / Math.max(1, arr.length - 1)) * innerW;
        const y = padY + innerH - ((v - minVal) / range) * innerH;
        return `${x.toFixed(1)},${y.toFixed(1)}`;
      })
      .join(' ');

  const closePts = toPoints(closes);
  const ema10Pts = ema10.length === closes.length ? toPoints(ema10) : '';
  const ema21Pts = ema21.length === closes.length ? toPoints(ema21) : '';
  const rsPts = rsNorm.length === closes.length ? toPoints(rsNorm) : '';
  const isUp = closes[closes.length - 1] >= closes[0];
  const strokeColor = isUp ? '#10b981' : '#f59e0b';
  const lastX = padX + innerW;
  const lastY = padY + innerH - ((closes[closes.length - 1] - minVal) / range) * innerH;

  return (
    <div style={{ background: 'rgba(2, 6, 23, 0.68)', borderRadius: '8px', border: '1px solid rgba(51, 65, 85, 0.5)', padding: '6px 8px' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 3, fontSize: '0.62rem', color: '#94a3b8' }}>
        <span style={{ fontWeight: 800, color: '#cbd5e1', letterSpacing: '0.03em' }}>30D TREND + EMA10/21 + GOLD RS LINE</span>
        <div style={{ display: 'flex', gap: 7, alignItems: 'center' }}>
          <span style={{ color: '#38bdf8' }}>― EMA10</span>
          <span style={{ color: '#fbbf24', fontWeight: 700 }}>― RS</span>
          {isBlueDot && (
            <span style={{ background: 'rgba(59,130,246,0.22)', color: '#60a5fa', padding: '0 4px', borderRadius: 3, fontWeight: 800 }}>
              🔵 RS LEAD
            </span>
          )}
        </div>
      </div>

      <svg viewBox={`0 0 ${width} ${height}`} style={{ width: '100%', height: `${height}px`, display: 'block', overflow: 'visible' }}>
        {ema21Pts && <polyline fill="none" stroke="#a855f7" strokeWidth="1.1" strokeDasharray="2,2" points={ema21Pts} opacity="0.75" />}
        {ema10Pts && <polyline fill="none" stroke="#38bdf8" strokeWidth="1.25" points={ema10Pts} opacity="0.85" />}
        {rsPts && <polyline fill="none" stroke="#fbbf24" strokeWidth="1.35" points={rsPts} opacity="0.9" />}
        <polyline fill="none" stroke={strokeColor} strokeWidth="2.0" points={closePts} />
        <circle cx={lastX} cy={lastY} r={isBlueDot ? 3.8 : 2.8} fill={isBlueDot ? '#3b82f6' : strokeColor} stroke="#fff" strokeWidth="1.1" />
      </svg>
    </div>
  );
};

const PATTERN_TFS = ['ALL', '5m', '15m', '30m', '60m', '65m', '4H'];
const PATTERN_TF_ORDER = ['5m', '15m', '30m', '60m', '65m', '4H'];

const getActiveChartPatterns = (item, tf) => {
  if (!item) return null;
  const byTf = item.chart_patterns_by_tf || {};
  if (tf === 'ALL') {
    const tfEntries = PATTERN_TF_ORDER
      .map((t) => byTf[t])
      .filter((entry) => entry && entry.has_pattern && Array.isArray(entry.patterns) && entry.patterns.length > 0);
    if (tfEntries.length === 0) {
      return item.chart_patterns?.has_pattern ? item.chart_patterns : null;
    }
    const allPatterns = tfEntries.flatMap((entry) =>
      entry.patterns.map((p) => ({ ...p, timeframe: p.timeframe || entry.timeframe }))
    );
    allPatterns.sort((a, b) => {
      const brkDiff = (b.status === 'BREAKING_OUT' ? 1 : 0) - (a.status === 'BREAKING_OUT' ? 1 : 0);
      if (brkDiff !== 0) return brkDiff;
      return (b.score || 0) - (a.score || 0);
    });
    const categories = Array.from(new Set(tfEntries.flatMap((entry) => entry.categories || [])));
    const primary = allPatterns[0] || null;
    const primaryTf = primary?.timeframe || tfEntries[0].timeframe || '5m';
    const primaryTfEntry = byTf[primaryTf] || tfEntries[0];
    return {
      timeframe: primaryTf,
      has_pattern: allPatterns.length > 0,
      is_breaking: tfEntries.some((entry) => Boolean(entry.is_breaking)),
      primary,
      patterns: allPatterns,
      categories,
      summary: tfEntries.map((entry) => entry.summary).filter(Boolean).join(' | '),
      spark_prices: primaryTfEntry?.spark_prices,
      spark_vwap: primaryTfEntry?.spark_vwap,
    };
  }
  const exact = byTf[tf];
  if (exact) return exact;
  if (tf === '5m') return item.chart_patterns || null;
  return null;
};

const getPatternSparkline = (item, tf) => {
  const base = item?.intraday_sparkline;
  if (!base) return null;
  const cp = getActiveChartPatterns(item, tf);
  if (!cp?.has_pattern || !cp?.primary) {
    if (tf !== '5m' && tf !== 'ALL') {
      const exactTf = item?.chart_patterns_by_tf?.[tf];
      if (exactTf && Array.isArray(exactTf.spark_prices) && exactTf.spark_prices.length >= 5) {
        return {
          ...base,
          price: exactTf.spark_prices,
          vwap: exactTf.spark_vwap || [],
          tf_label: tf,
          pattern_overlay: null,
        };
      }
    }
    return { ...base, tf_label: '5m', pattern_overlay: null };
  }
  const chosenTf = cp.primary.timeframe || cp.timeframe || (tf === 'ALL' ? '5m' : tf);
  const useCustomBars = chosenTf !== '5m' && Array.isArray(cp.spark_prices) && cp.spark_prices.length >= 5;
  return {
    ...base,
    price: useCustomBars ? cp.spark_prices : base.price,
    vwap: useCustomBars ? (cp.spark_vwap || []) : base.vwap,
    tf_label: chosenTf,
    pattern_overlay: cp.primary,
  };
};

export default function IntradayRadarDashboard({
  intradayData,
  loading,
  onTickerClick,
  onOpenFundamentals,
  onInspectFootprint,
  onInspectMarketProfile,
  onInspectGex,
  streamStatus = 'live',
  onRefresh
}) {
  const [activePlaybook, setActivePlaybook] = useState('ALL');
  const [directionFilter, setDirectionFilter] = useState('ALL'); // ALL | LONG | SHORT
  const [sectorFilter, setSectorFilter] = useState('ALL');
  const [patternTf, setPatternTf] = useState('5m');
  const [searchQuery, setSearchQuery] = useState('');
  const [sortBy, setSortBy] = useState('tape_speed_score');
  const [chartMode, setChartMode] = useState('dual'); // 'intraday' | '30d' | 'dual'
  const [viewMode, setViewMode] = useState('cards'); // 'cards' | 'table'
  const [copiedTicker, setCopiedTicker] = useState(null);
  const [showInfoGuide, setShowInfoGuide] = useState(false);
  const [showLedgerPanel, setShowLedgerPanel] = useState(false);
  const [chartModalTarget, setChartModalTarget] = useState(null);

  const openRadarChart = (item) => {
    if (!item?.ticker) return;
    const initTf = patternTf && patternTf !== 'ALL' ? patternTf : '5m';
    setChartModalTarget({ ticker: item.ticker, initialTf: initTf, item });
  };
  const [riskDollars, setRiskDollars] = useState(() => {
    try {
      const saved = Number(localStorage.getItem('intraday_risk_usd'));
      return saved >= 50 ? saved : 500;
    } catch {
      return 500;
    }
  });

  const handleRiskChange = (val) => {
    const clean = Math.max(50, Math.min(100000, Number(val) || 500));
    setRiskDollars(clean);
    try {
      localStorage.setItem('intraday_risk_usd', String(clean));
    } catch {}
  };

  // Normalize whether intradayData is passed as full payload or results array
  const results = useMemo(() => {
    if (!intradayData) return [];
    if (Array.isArray(intradayData)) return intradayData;
    if (Array.isArray(intradayData.results)) return intradayData.results;
    return [];
  }, [intradayData]);

  const [nowMs, setNowMs] = useState(() => Date.now());
  const prevPricesRef = useRef({});
  const [priceFlashMap, setPriceFlashMap] = useState({});

  useEffect(() => {
    const id = setInterval(() => setNowMs(Date.now()), 1000);
    return () => clearInterval(id);
  }, []);

  useEffect(() => {
    if (!results.length) return;
    const prev = prevPricesRef.current;
    const nextFlash = {};
    let hasChanges = false;
    results.forEach((item) => {
      const sym = item?.ticker;
      const px = Number(item?.current_price);
      if (!sym || !Number.isFinite(px)) return;
      if (prev[sym] !== undefined && Math.abs(px - prev[sym]) >= 0.005) {
        nextFlash[sym] = px > prev[sym] ? 'up' : 'dn';
        hasChanges = true;
      }
      prev[sym] = px;
    });
    if (hasChanges) {
      setPriceFlashMap(nextFlash);
      const t = setTimeout(() => setPriceFlashMap({}), 750);
      return () => clearTimeout(t);
    }
  }, [results]);

  const matchesPlaybook = (item, pb, tf = patternTf) => {
    if (!item) return false;
    if (pb === 'ALL') return true;
    if (pb === 'NEAR_PIVOT') return Boolean(item.is_near_pivot);
    if (pb === 'BLUE_DOT') return Boolean(item.is_blue_dot);
    if (pb === 'LIQUIDITY_SWEEP' && item.smc_patterns?.has_sweep) return true;
    if (pb === 'FVG_GAP' && item.smc_patterns?.has_fvg) return true;
    if (pb === 'IFVG_FLIP' && item.smc_patterns?.has_ifvg) return true;
    const cp = getActiveChartPatterns(item, tf);
    if (pb === 'CHART_PATTERN') return Boolean(cp?.has_pattern);
    if (pb === 'PATTERN_TRIANGLE') return (cp?.categories || []).includes('TRIANGLE');
    if (pb === 'PATTERN_WEDGE') return (cp?.categories || []).includes('WEDGE');
    if (pb === 'PATTERN_FLAG') return (cp?.categories || []).includes('FLAG');
    if (pb === 'PATTERN_CUP') return (cp?.categories || []).includes('CUP');
    return (
      item.playbook_type === pb ||
      (Array.isArray(item.all_playbooks) && item.all_playbooks.includes(pb))
    );
  };

  const tierPriority = (tier) => {
    if (tier === 'BREAKING_NOW') return 0;
    if (tier === 'IMMINENT_COIL') return 1;
    if (tier === 'APPROACHING') return 2;
    return 3;
  };

  const kpis = useMemo(() => {
    const rawKpis = (intradayData && !Array.isArray(intradayData) && intradayData.summary_kpis) || {};
    const nearPivots = results.filter((x) => Boolean(x.is_near_pivot));
    const patternTfCounts = {};
    PATTERN_TFS.forEach((tf) => {
      patternTfCounts[tf] = results.filter((x) => Boolean(getActiveChartPatterns(x, tf)?.has_pattern)).length;
    });
    return {
      session_phase: rawKpis.session_phase || 'REGULAR',
      session_banner: rawKpis.session_banner,
      total_active_signals: results.length,
      near_pivot_count: nearPivots.length,
      breaking_now_count: nearPivots.filter((x) => x.pivot_flash_tier === 'BREAKING_NOW').length,
      imminent_coil_count: nearPivots.filter((x) => x.pivot_flash_tier === 'IMMINENT_COIL').length,
      approaching_count: nearPivots.filter((x) => x.pivot_flash_tier === 'APPROACHING').length,
      pivot_approaches: results.filter((x) => x.playbook_type === 'PIVOT_APPROACH').length,
      pmh_breakouts: results.filter((x) => matchesPlaybook(x, 'PMH_BREAKOUT')).length,
      orb_ignitions: results.filter((x) => matchesPlaybook(x, 'ORB_IGNITION')).length,
      vwap_reclaims: results.filter((x) => matchesPlaybook(x, 'VWAP_RECLAIM')).length,
      hod_thrusts: results.filter((x) => matchesPlaybook(x, 'HOD_THRUST')).length,
      options_flow_count: results.filter((x) => matchesPlaybook(x, 'OPTIONS_FLOW')).length,
      unusual_opt_flow_count: results.filter((x) => matchesPlaybook(x, 'UNUSUAL_OPT_FLOW')).length,
      unusual_flow_level_count: results.filter((x) => matchesPlaybook(x, 'UNUSUAL_FLOW_LEVEL')).length,
      unusual_flow_breakouts: results.filter((x) => matchesPlaybook(x, 'UNUSUAL_FLOW_BREAKOUT')).length,
      unusual_flow_reversals: results.filter((x) => matchesPlaybook(x, 'UNUSUAL_FLOW_REVERSAL')).length,
      gamma_sweeps: results.filter((x) => matchesPlaybook(x, 'GAMMA_SWEEP')).length,
      put_hedge_flows: results.filter((x) => matchesPlaybook(x, 'PUT_HEDGE_FLOW')).length,
      wall_triggers: results.filter((x) => matchesPlaybook(x, 'WALL_PIN_BREAK')).length,
      liquidity_sweeps: results.filter((x) => matchesPlaybook(x, 'LIQUIDITY_SWEEP')).length,
      fvg_gaps: results.filter((x) => matchesPlaybook(x, 'FVG_GAP')).length,
      ifvg_flips: results.filter((x) => matchesPlaybook(x, 'IFVG_FLIP')).length,
      smc_combos: results.filter((x) => Boolean(x.smc_patterns?.is_smc_combo)).length,
      pattern_tf_counts: patternTfCounts,
      chart_patterns: patternTfCounts[patternTf] || 0,
      chart_patterns_breaking: results.filter((x) => Boolean(getActiveChartPatterns(x, patternTf)?.is_breaking)).length,
      pattern_triangles: results.filter((x) => matchesPlaybook(x, 'PATTERN_TRIANGLE', patternTf)).length,
      pattern_wedges: results.filter((x) => matchesPlaybook(x, 'PATTERN_WEDGE', patternTf)).length,
      pattern_flags: results.filter((x) => matchesPlaybook(x, 'PATTERN_FLAG', patternTf)).length,
      pattern_cups: results.filter((x) => matchesPlaybook(x, 'PATTERN_CUP', patternTf)).length,
      bull_flag_coils: results.filter((x) => matchesPlaybook(x, 'BULL_FLAG_COIL')).length,
      blue_dot_leaders: results.filter((x) => matchesPlaybook(x, 'BLUE_DOT')).length,
      long_count: results.filter((x) => (x.direction || 'LONG') === 'LONG').length,
      short_count: results.filter((x) => x.direction === 'SHORT').length,
      orb_breakdowns: results.filter((x) => matchesPlaybook(x, 'ORB_BREAKDOWN')).length,
      vwap_rejects: results.filter((x) => matchesPlaybook(x, 'VWAP_REJECT')).length,
      lod_breakdowns: results.filter((x) => matchesPlaybook(x, 'LOD_BREAKDOWN')).length,
      micro_aligned_count: results.filter((x) => ['FULL_ALIGNED', 'CONFIRMED'].includes(x.microstructure?.alignment_tier)).length,
      iceberg_near_count: results.filter((x) => Boolean(x.microstructure?.iceberg_near)).length,
      avg_rvol: results.length
        ? (results.reduce((acc, x) => acc + (x.vol_multiplier || 1), 0) / results.length).toFixed(2)
        : (rawKpis.avg_rvol || '1.85'),
      avg_tod_rvol: results.length
        ? (results.reduce((acc, x) => acc + (x.tod_rvol || x.vol_multiplier || 1), 0) / results.length).toFixed(2)
        : (rawKpis.avg_tod_rvol || '1.50'),
      avg_cp_ratio: results.length
        ? (results.reduce((acc, x) => acc + (x.call_put_ratio || 1), 0) / results.length).toFixed(2)
        : (rawKpis.avg_cp_ratio || '2.10')
    };
  }, [intradayData, results, patternTf]);

  const marketRegime = (!Array.isArray(intradayData) && intradayData?.market_regime) || null;
  const signalLedger = (!Array.isArray(intradayData) && intradayData?.signal_ledger) || null;

  const flashingStocks = useMemo(() => {
    return results
      .filter((x) => Boolean(x.is_near_pivot))
      .sort((a, b) => {
        const tp = tierPriority(a.pivot_flash_tier) - tierPriority(b.pivot_flash_tier);
        if (tp !== 0) return tp;
        if (a.pivot_flash_tier === 'BREAKING_NOW') {
          const sa = (b.tape_speed_score || 0) - (a.tape_speed_score || 0);
          if (sa !== 0) return sa;
        }
        return Math.abs(a.nearest_pivot_dist_pct ?? 99) - Math.abs(b.nearest_pivot_dist_pct ?? 99);
      });
  }, [results]);

  const ageSec = useMemo(() => {
    const ts = intradayData?.last_updated;
    if (!ts) return null;
    try {
      const ms = new Date(ts).getTime();
      if (!Number.isFinite(ms)) return null;
      return Math.max(0, Math.round((nowMs - ms) / 1000));
    } catch {
      return null;
    }
  }, [intradayData, nowMs]);

  const lastUpdatedLabel = useMemo(() => {
    const ts = intradayData?.last_updated;
    if (!ts) return '';
    try {
      const d = new Date(ts);
      if (isNaN(d.getTime())) return '';
      return d.toLocaleTimeString('en-US', { hour12: false, hour: '2-digit', minute: '2-digit', second: '2-digit' });
    } catch {
      return '';
    }
  }, [intradayData]);

  const filteredResults = useMemo(() => {
    let list = [...results];

    if (directionFilter !== 'ALL') {
      list = list.filter((x) => (x.direction || 'LONG') === directionFilter);
    }

    if (sectorFilter !== 'ALL') {
      list = list.filter((x) => (x.sector_etf || '') === sectorFilter || (x.sector || '').toUpperCase() === sectorFilter);
    }

    if (activePlaybook !== 'ALL') {
      list = list.filter((x) => matchesPlaybook(x, activePlaybook));
    }

    if (searchQuery.trim()) {
      const q = searchQuery.trim().toUpperCase();
      list = list.filter((x) => {
        const activeCp = getActiveChartPatterns(x, patternTf);
        return (
          (x.ticker || '').toUpperCase().includes(q) ||
          (x.name || '').toUpperCase().includes(q) ||
          (x.sector || '').toUpperCase().includes(q) ||
          (x.playbook_label || '').toUpperCase().includes(q) ||
          (x.pivot_flash_label || '').toUpperCase().includes(q) ||
          (x.smc_patterns?.summary || '').toUpperCase().includes(q) ||
          (x.smc_patterns?.combo_label || '').toUpperCase().includes(q) ||
          (activeCp?.summary || '').toUpperCase().includes(q) ||
          (activeCp?.primary?.label || '').toUpperCase().includes(q) ||
          (x.options_flow?.tag || '').toUpperCase().includes(q) ||
          (x.options_flow?.wall_trigger_label || '').toUpperCase().includes(q) ||
          (x.options_flow?.level_setup_badge || '').toUpperCase().includes(q) ||
          (x.options_flow?.top_contract_label || '').toUpperCase().includes(q) ||
          (x.active_pattern_tfs || []).some((t) => t.toUpperCase().includes(q)) ||
          (x.confluence_engines || []).some((e) => e.toUpperCase().includes(q))
        );
      });
    }

    list.sort((a, b) => {
      if (sortBy === 'pivot_proximity') {
        const tp = tierPriority(a.pivot_flash_tier) - tierPriority(b.pivot_flash_tier);
        if (tp !== 0) return tp;
        const da = a.is_near_pivot ? Math.abs(a.nearest_pivot_dist_pct ?? 99) : 999;
        const db = b.is_near_pivot ? Math.abs(b.nearest_pivot_dist_pct ?? 99) : 999;
        if (da !== db) return da - db;
        return (b.tape_speed_score || 0) - (a.tape_speed_score || 0);
      }
      if (sortBy === 'options_flow_impact') {
        const fa = a.options_flow?.flow_impact_score || 0;
        const fb = b.options_flow?.flow_impact_score || 0;
        if (fb !== fa) return fb - fa;
        return (b.options_flow?.total_vol || 0) - (a.options_flow?.total_vol || 0);
      }
      if (sortBy === 'tape_speed_score') return (b.tape_speed_score || 0) - (a.tape_speed_score || 0);
      if (sortBy === 'intra_rs_vs_spy') return (b.intra_rs_vs_spy ?? -999) - (a.intra_rs_vs_spy ?? -999);
      if (sortBy === 'tod_rvol') return (b.tod_rvol || b.vol_multiplier || 0) - (a.tod_rvol || a.vol_multiplier || 0);
      if (sortBy === 'micro_alignment') return (b.microstructure?.alignment_score ?? -999) - (a.microstructure?.alignment_score ?? -999);
      if (sortBy === 'vol_multiplier') return (b.vol_multiplier || 0) - (a.vol_multiplier || 0);
      if (sortBy === 'call_put_ratio') return (b.call_put_ratio || 0) - (a.call_put_ratio || 0);
      if (sortBy === 'day_change_pct') return (b.day_change_pct || 0) - (a.day_change_pct || 0);
      if (sortBy === 'alpha_30d_pct') return (b.alpha_30d_pct || 0) - (a.alpha_30d_pct || 0);
      if (sortBy === 'vwap_slope') return (b.vwap_slope || 0) - (a.vwap_slope || 0);
      if (sortBy === 'pm_dist_pmh_pct') return (b.pm_dist_pmh_pct || 0) - (a.pm_dist_pmh_pct || 0);
      return 0;
    });

    return list;
  }, [results, activePlaybook, directionFilter, sectorFilter, patternTf, searchQuery, sortBy]);

  const spotlight = useMemo(() => {
    if (activePlaybook !== 'ALL' || directionFilter !== 'ALL' || sectorFilter !== 'ALL' || searchQuery.trim()) {
      return filteredResults[0] || null;
    }
    if (intradayData && !Array.isArray(intradayData) && intradayData.spotlight) {
      return intradayData.spotlight;
    }
    return results[0] || null;
  }, [intradayData, results, activePlaybook, directionFilter, sectorFilter, searchQuery, filteredResults]);

  const computePositionSizing = (item) => {
    const tp = item?.trade_plan || {};
    const entry = Number(tp.entry_trigger || item?.current_price || 0);
    const stop = Number(tp.stop_loss || (item?.direction === 'SHORT' ? entry * 1.015 : entry * 0.985));
    const perShareRisk = Math.max(0.05, Math.abs(entry - stop));
    const shares = entry > 0 ? Math.max(1, Math.floor(riskDollars / perShareRisk)) : 0;
    const positionUsd = Math.round(shares * entry);
    const actualRiskUsd = Math.round(shares * perShareRisk);
    return { shares, positionUsd, actualRiskUsd, perShareRisk };
  };

  const handleCopyTicket = (e, item) => {
    e.stopPropagation();
    const tp = item.trade_plan || {};
    const dir = item.direction || tp.direction || 'LONG';
    const sz = computePositionSizing(item);
    const micro = item.microstructure || {};
    const smcLine = item.smc_patterns?.summary ? `\n5m SMC Structure: ${item.smc_patterns.summary}` : '';
    const microLine = micro.has_context ? `\nMicrostructure: ${micro.alignment_badge || 'N/A'} | CVD ${micro.cvd_slope || '—'} (${micro.net_delta_pct ?? '—'}%) | OTF: ${micro.otf_short || '—'}${micro.iceberg_badge ? ` | ${micro.iceberg_badge}` : ''}` : '';
    const text = `📡 [APEX INTRADAY RADAR TICKET · ${dir}] $${item.ticker} (${item.setup_grade || 'A+'} | Score ${item.tape_speed_score || 90}/100)
Playbook: ${item.playbook_label || '15m ORB Breakout'}${smcLine}${microLine}
23/5 Pre-Open Range: ONH/PMH $${(item.pmh || item.orb_pivot)?.toFixed(2)} | ONL/PML $${(item.pml || item.orb_low || item.orb_pivot)?.toFixed(2)} (${item.pm_status || 'Active'})
Entry Trigger: $${tp.entry_trigger || item.current_price} | ORB Pivot: $${item.orb_pivot?.toFixed(2)} | VWAP: $${item.vwap?.toFixed(2) || 'N/A'}
Hard Stop Loss: $${tp.stop_loss || 'N/A'} (${dir === 'SHORT' ? '+' : '-'}${tp.risk_pct || 1.5}%) | Size (@ $${riskDollars} Risk): ${sz.shares} shs ($${sz.positionUsd.toLocaleString()})
Scalp T1 (1.8R): $${tp.scalp_target_1 || 'N/A'} | Runner T2 (3.2R): $${tp.runner_target_2 || 'N/A'}
TOD-RVOL: ${(item.tod_rvol || item.vol_multiplier)?.toFixed(2)}x | Intra-RS vs SPY: ${(item.intra_rs_vs_spy || 0) >= 0 ? '+' : ''}${item.intra_rs_vs_spy ?? 0}%`;
    navigator.clipboard.writeText(text);
    setCopiedTicker(item.ticker);
    setTimeout(() => setCopiedTicker(null), 2000);
  };

  const getGradeStyle = (grade) => {
    if (grade === 'A++') {
      return { background: 'linear-gradient(135deg, rgba(168,85,247,0.28), rgba(16,185,129,0.28))', color: '#e9d5ff', border: '1px solid rgba(192,132,252,0.75)' };
    }
    if (grade === 'A+') {
      return { background: 'rgba(16, 185, 129, 0.2)', color: '#34d399', border: '1px solid rgba(16, 185, 129, 0.5)' };
    }
    if (grade === 'A') {
      return { background: 'rgba(56, 189, 248, 0.2)', color: '#38bdf8', border: '1px solid rgba(56, 189, 248, 0.45)' };
    }
    return { background: 'rgba(236, 72, 153, 0.2)', color: '#f472b6', border: '1px solid rgba(236, 72, 153, 0.45)' };
  };

  const getCardFlashClass = (item) => {
    if (!item?.is_near_pivot) return '';
    if (item.pivot_flash_tier === 'BREAKING_NOW') return 'pivot-card-breaking';
    if (item.pivot_flash_tier === 'IMMINENT_COIL') return 'pivot-card-imminent';
    if (item.pivot_flash_tier === 'APPROACHING') return 'pivot-card-approaching';
    return '';
  };

  const getRowFlashClass = (item) => {
    if (!item?.is_near_pivot) return '';
    if (item.pivot_flash_tier === 'BREAKING_NOW') return 'pivot-row-breaking';
    if (item.pivot_flash_tier === 'IMMINENT_COIL') return 'pivot-row-imminent';
    return '';
  };

  const getFlashBadgeStyle = (tier) => {
    if (tier === 'BREAKING_NOW') {
      return {
        background: 'rgba(16, 185, 129, 0.22)',
        color: '#34d399',
        border: '1px solid rgba(16, 185, 129, 0.7)'
      };
    }
    if (tier === 'IMMINENT_COIL') {
      return {
        background: 'rgba(245, 158, 11, 0.22)',
        color: '#fbbf24',
        border: '1px solid rgba(245, 158, 11, 0.7)'
      };
    }
    return {
      background: 'rgba(6, 182, 212, 0.18)',
      color: '#67e8f9',
      border: '1px solid rgba(6, 182, 212, 0.55)'
    };
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '18px', paddingBottom: '32px' }}>
      <style>{`
        @keyframes pivotFlashEmerald {
          0%, 100% {
            border-color: rgba(16, 185, 129, 0.92);
            box-shadow: 0 0 18px rgba(16, 185, 129, 0.36);
          }
          50% {
            border-color: rgba(16, 185, 129, 0.32);
            box-shadow: 0 0 6px rgba(16, 185, 129, 0.12);
          }
        }
        @keyframes pivotFlashAmber {
          0%, 100% {
            border-color: rgba(245, 158, 11, 0.90);
            box-shadow: 0 0 16px rgba(245, 158, 11, 0.34);
          }
          50% {
            border-color: rgba(245, 158, 11, 0.30);
            box-shadow: 0 0 5px rgba(245, 158, 11, 0.10);
          }
        }
        @keyframes pivotFlashCyan {
          0%, 100% {
            border-color: rgba(6, 182, 212, 0.75);
            box-shadow: 0 0 12px rgba(6, 182, 212, 0.25);
          }
          50% {
            border-color: rgba(6, 182, 212, 0.28);
            box-shadow: 0 0 4px rgba(6, 182, 212, 0.08);
          }
        }
        @keyframes radarBeaconPing {
          0%, 100% { opacity: 1; transform: scale(1); }
          50% { opacity: 0.45; transform: scale(1.25); }
        }
        .pivot-card-breaking { animation: pivotFlashEmerald 1.3s ease-in-out infinite !important; }
        .pivot-card-imminent { animation: pivotFlashAmber 1.6s ease-in-out infinite !important; }
        .pivot-card-approaching { animation: pivotFlashCyan 2.0s ease-in-out infinite !important; }
        .pivot-row-breaking { animation: pivotFlashEmerald 1.3s ease-in-out infinite; background: rgba(16, 185, 129, 0.08); }
        .pivot-row-imminent { animation: pivotFlashAmber 1.6s ease-in-out infinite; background: rgba(245, 158, 11, 0.07); }
        .pivot-pill-flash-breaking { animation: pivotFlashEmerald 1.3s ease-in-out infinite; }
        .pivot-pill-flash-imminent { animation: pivotFlashAmber 1.6s ease-in-out infinite; }
        .radar-beacon-dot {
          width: 7px;
          height: 7px;
          border-radius: 999px;
          background: #10b981;
          box-shadow: 0 0 8px #10b981;
          display: inline-block;
          animation: radarBeaconPing 1.4s ease-in-out infinite;
        }
      `}</style>
      {/* 1. EXECUTIVE HEADER & PREMARKET + INTRADAY KPI RIBBON */}
      <div
        style={{
          background: 'linear-gradient(135deg, rgba(15, 23, 42, 0.96), rgba(38, 14, 46, 0.88))',
          border: '1px solid rgba(236, 72, 153, 0.4)',
          borderRadius: '14px',
          padding: '20px 24px',
          boxShadow: '0 12px 32px rgba(0, 0, 0, 0.45)'
        }}
      >
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '16px' }}>
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '10px', marginBottom: '6px', flexWrap: 'wrap' }}>
              <span
                style={{
                  background: 'linear-gradient(135deg, #ec4899, #8b5cf6)',
                  color: '#fff',
                  fontWeight: 900,
                  fontSize: '0.7rem',
                  padding: '3px 9px',
                  borderRadius: '6px',
                  letterSpacing: '0.08em'
                }}
              >
                APEX INTRADAY RADAR 3.0
              </span>
              <span
                data-testid="intraday-session-banner"
                style={{
                  background:
                    kpis.session_phase === 'OVERNIGHT'
                      ? 'rgba(139, 92, 246, 0.2)'
                      : kpis.session_phase === 'PREMARKET'
                      ? 'rgba(245, 158, 11, 0.18)'
                      : kpis.session_phase === 'REGULAR'
                      ? 'rgba(16, 185, 129, 0.18)'
                      : kpis.session_phase === 'AFTERHOURS'
                      ? 'rgba(6, 182, 212, 0.18)'
                      : 'rgba(100, 116, 139, 0.2)',
                  border:
                    kpis.session_phase === 'OVERNIGHT'
                      ? '1px solid rgba(167, 139, 250, 0.5)'
                      : kpis.session_phase === 'PREMARKET'
                      ? '1px solid rgba(251, 191, 36, 0.45)'
                      : kpis.session_phase === 'REGULAR'
                      ? '1px solid rgba(52, 211, 153, 0.48)'
                      : kpis.session_phase === 'AFTERHOURS'
                      ? '1px solid rgba(6, 182, 212, 0.45)'
                      : '1px solid rgba(148, 163, 184, 0.4)',
                  color:
                    kpis.session_phase === 'OVERNIGHT'
                      ? '#c4b5fd'
                      : kpis.session_phase === 'PREMARKET'
                      ? '#fcd34d'
                      : kpis.session_phase === 'REGULAR'
                      ? '#6ee7b7'
                      : kpis.session_phase === 'AFTERHOURS'
                      ? '#67e8f9'
                      : '#cbd5e1',
                  fontWeight: 800,
                  fontSize: '0.68rem',
                  padding: '3px 9px',
                  borderRadius: '6px',
                  fontFamily: 'monospace'
                }}
              >
                {intradayData?.session_banner || kpis.session_banner || '🌙 23/5 OVERNIGHT + PREMARKET + INTRADAY SURVEILLANCE (21:00–20:00 ET)'}
              </span>
              <span
                data-testid="intraday-live-stream-badge"
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '6px',
                  background: streamStatus === 'live' ? 'rgba(16, 185, 129, 0.16)' : 'rgba(245, 158, 11, 0.16)',
                  border: `1px solid ${streamStatus === 'live' ? 'rgba(16, 185, 129, 0.48)' : 'rgba(245, 158, 11, 0.48)'}`,
                  color: streamStatus === 'live' ? '#34d399' : '#fcd34d',
                  fontWeight: 800,
                  fontSize: '0.67rem',
                  padding: '3px 9px',
                  borderRadius: '6px',
                  fontFamily: 'monospace'
                }}
              >
                <span className="radar-beacon-dot" style={streamStatus !== 'live' ? { background: '#f59e0b', boxShadow: '0 0 8px #f59e0b' } : undefined} />
                ⚡ {streamStatus === 'live' ? 'LIVE STREAM' : 'RECONNECTING'}
                {intradayData?.scan_duration_sec != null ? ` · ${intradayData.scan_duration_sec}s tick` : ''}
                {ageSec != null ? ` · ${ageSec}s ago` : ''}
                {String(intradayData?.data_source || '').includes('Tradier') ? ' · Tradier NBBO' : ''}
                {lastUpdatedLabel ? ` (${lastUpdatedLabel})` : ''}
              </span>
              <span
                style={{
                  background: 'rgba(56, 189, 248, 0.14)',
                  border: '1px solid rgba(56, 189, 248, 0.4)',
                  color: '#7dd3fc',
                  fontWeight: 800,
                  fontSize: '0.67rem',
                  padding: '3px 9px',
                  borderRadius: '6px',
                  fontFamily: 'monospace'
                }}
              >
                EQUITIES ONLY • CAP ≥ $2B • LIQUID VOL
              </span>
            </div>
            <h2 style={{ margin: 0, fontSize: '1.45rem', fontWeight: 800, color: '#f8fafc', display: 'flex', alignItems: 'center', gap: '10px' }}>
              <Radio size={24} color="#ec4899" className="spin-slow" />
              Premarket High/Low (PMH/PML), 15m ORB, Anchored VWAP &amp; Options Gamma Sweep Terminal
            </h2>
            <p style={{ margin: '6px 0 0 0', fontSize: '0.84rem', color: '#cbd5e1', maxWidth: '890px', lineHeight: 1.45 }}>
              Continuous <strong>23/5 surveillance (Sun 21:00 ET → Fri 20:00 ET, 20:00–21:00 ET maintenance pause)</strong> tracking live{' '}
              <strong>Overnight (ONH/ONL) &amp; Premarket (PMH/PML)</strong>, <strong>15m ORB</strong>,{' '}
              <strong>Anchored VWAP</strong>, <strong>5m SMC (Sweep / FVG / IFVG)</strong>, and <strong>Call Sweep Velocity</strong>.
            </p>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
            {/* Sparkline Mode Selector */}
            <div style={{ display: 'flex', background: 'rgba(2, 6, 23, 0.75)', borderRadius: '8px', padding: '3px', border: '1px solid rgba(51, 65, 85, 0.65)' }}>
              {[
                { id: 'dual', label: 'Dual Tape + 30D' },
                { id: 'intraday', label: 'Intraday VWAP' },
                { id: '30d', label: '30D RS Context' }
              ].map((m) => (
                <button
                  key={m.id}
                  onClick={() => setChartMode(m.id)}
                  style={{
                    padding: '5px 10px',
                    borderRadius: '6px',
                    border: 'none',
                    cursor: 'pointer',
                    fontSize: '0.72rem',
                    fontWeight: 700,
                    background: chartMode === m.id ? 'rgba(236, 72, 153, 0.25)' : 'transparent',
                    color: chartMode === m.id ? '#f9a8d4' : '#94a3b8'
                  }}
                >
                  {m.label}
                </button>
              ))}
            </div>

            {/* View Toggle */}
            <div style={{ display: 'flex', background: 'rgba(2, 6, 23, 0.75)', borderRadius: '8px', padding: '3px', border: '1px solid rgba(51, 65, 85, 0.65)' }}>
              <button
                onClick={() => setViewMode('cards')}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: 4,
                  padding: '5px 10px',
                  borderRadius: '6px',
                  border: 'none',
                  cursor: 'pointer',
                  fontSize: '0.73rem',
                  fontWeight: 700,
                  background: viewMode === 'cards' ? 'rgba(236, 72, 153, 0.25)' : 'transparent',
                  color: viewMode === 'cards' ? '#f9a8d4' : '#94a3b8'
                }}
              >
                <LayoutGrid size={13} /> Cards
              </button>
              <button
                onClick={() => setViewMode('table')}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: 4,
                  padding: '5px 10px',
                  borderRadius: '6px',
                  border: 'none',
                  cursor: 'pointer',
                  fontSize: '0.73rem',
                  fontWeight: 700,
                  background: viewMode === 'table' ? 'rgba(236, 72, 153, 0.25)' : 'transparent',
                  color: viewMode === 'table' ? '#f9a8d4' : '#94a3b8'
                }}
              >
                <List size={13} /> Tape Table
              </button>
            </div>

            {onRefresh && (
              <button
                onClick={onRefresh}
                disabled={loading}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: '7px',
                  padding: '8px 14px',
                  borderRadius: '8px',
                  border: '1px solid rgba(236, 72, 153, 0.5)',
                  background: 'rgba(236, 72, 153, 0.18)',
                  color: '#f9a8d4',
                  fontWeight: 700,
                  fontSize: '0.78rem',
                  cursor: loading ? 'wait' : 'pointer'
                }}
              >
                <RefreshCw size={14} className={loading ? 'spin' : ''} />
                {loading ? 'Scanning Tape...' : 'Rescan Intraday'}
              </button>
            )}

            <button
              type="button"
              data-testid="intraday-ledger-toggle"
              onClick={() => setShowLedgerPanel((v) => !v)}
              title="Open Chronological Live Trigger Tape & Today's Playbook Win-Rate Scorecard"
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: '6px',
                padding: '7px 12px',
                borderRadius: '8px',
                border: `1px solid ${showLedgerPanel ? '#10b981' : 'rgba(56, 189, 248, 0.42)'}`,
                background: showLedgerPanel ? 'rgba(16, 185, 129, 0.22)' : 'rgba(15, 23, 42, 0.78)',
                color: showLedgerPanel ? '#6ee7b7' : '#7dd3fc',
                fontWeight: 800,
                fontSize: '0.75rem',
                fontFamily: 'monospace',
                cursor: 'pointer'
              }}
            >
              📜 Tape &amp; Scorecard ({signalLedger?.summary?.total_triggers ?? 0}
              {signalLedger?.summary?.total_triggers > 0 ? ` · ${signalLedger.summary.win_rate_pct}% Win` : ''})
            </button>

            <div
              data-testid="intraday-risk-sizer"
              title="Risk per trade ($) for automatic Share & Position Size calculation"
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: '5px',
                padding: '4px 8px',
                borderRadius: '8px',
                background: 'rgba(2, 6, 23, 0.8)',
                border: '1px solid rgba(51, 65, 85, 0.7)',
                fontFamily: 'monospace',
                fontSize: '0.7rem',
              }}
            >
              <span style={{ color: '#94a3b8', fontWeight: 700 }}>$RISK:</span>
              {[250, 500, 1000, 2500].map((rAmt) => (
                <button
                  key={rAmt}
                  type="button"
                  onClick={() => handleRiskChange(rAmt)}
                  style={{
                    padding: '2px 6px',
                    borderRadius: '5px',
                    border: riskDollars === rAmt ? '1px solid #38bdf8' : '1px solid transparent',
                    background: riskDollars === rAmt ? 'rgba(56, 189, 248, 0.22)' : 'transparent',
                    color: riskDollars === rAmt ? '#7dd3fc' : '#94a3b8',
                    fontWeight: 800,
                    fontSize: '0.67rem',
                    cursor: 'pointer',
                  }}
                >
                  ${rAmt >= 1000 ? `${rAmt / 1000}k` : rAmt}
                </button>
              ))}
              <input
                type="number"
                min={50}
                step={50}
                value={riskDollars}
                onChange={(e) => handleRiskChange(e.target.value)}
                style={{
                  width: '54px',
                  padding: '2px 5px',
                  borderRadius: '4px',
                  border: '1px solid rgba(71,85,105,0.65)',
                  background: 'rgba(15,23,42,0.9)',
                  color: '#f8fafc',
                  fontSize: '0.69rem',
                  fontFamily: 'monospace',
                  fontWeight: 800,
                }}
              />
            </div>

            <button
              type="button"
              onClick={() => setShowInfoGuide((v) => !v)}
              title="Open Intraday Radar (23/5 Live Tape, ORB &amp; SMC) Info Guide"
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: '6px',
                padding: '8px 13px',
                borderRadius: '8px',
                border: `1px solid ${showInfoGuide ? '#f472b6' : 'rgba(148, 163, 184, 0.35)'}`,
                background: showInfoGuide ? 'rgba(244, 114, 182, 0.22)' : 'rgba(15, 23, 42, 0.78)',
                color: showInfoGuide ? '#f9a8d4' : '#e2e8f0',
                fontWeight: 800,
                fontSize: '0.78rem',
                cursor: 'pointer'
              }}
            >
              <Info size={14} /> Info Guide
            </button>
          </div>
        </div>

        {showInfoGuide && (
          <div style={{ marginTop: '14px' }}>
            <TerminalInfoGuide
              title="Intraday Radar (23/5 Live Tape, ORB &amp; SMC) Guide"
              accentColor="#f472b6"
              tabs={INTRADAY_RADAR_GUIDE_TABS}
              onClose={() => setShowInfoGuide(false)}
            />
          </div>
        )}

        {/* 7-Pillar KPI Strip */}
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(155px, 1fr))',
            gap: '12px',
            marginTop: '18px'
          }}
        >
          {[
            { id: 'ALL', label: 'ACTIVE TAPE SIGNALS', value: kpis.total_active_signals, sub: `Avg RVOL: ${kpis.avg_rvol}x`, color: '#f8fafc', border: 'rgba(148,163,184,0.3)' },
            { id: 'NEAR_PIVOT', label: '⚡ NEAR PIVOT FLASH', value: kpis.near_pivot_count, sub: `${kpis.breaking_now_count} Breaking • ${kpis.imminent_coil_count} Coiling`, color: '#34d399', border: 'rgba(16,185,129,0.55)', isFlashCard: kpis.near_pivot_count > 0 },
            { id: 'PMH_BREAKOUT', label: '🌅 PMH BREAKOUTS', value: kpis.pmh_breakouts ?? 0, sub: 'Clearing Premarket High', color: '#06b6d4', border: 'rgba(6,182,212,0.45)' },
            { id: 'ORB_IGNITION', label: '🔥 15M ORB IGNITIONS', value: kpis.orb_ignitions, sub: 'Clearing Opening Range High', color: '#ec4899', border: 'rgba(236,72,153,0.4)' },
            { id: 'LIQUIDITY_SWEEP', label: '🪤 LIQUIDITY SWEEPS', value: kpis.liquidity_sweeps, sub: 'SSL / BSL Stop Hunt Reclaims', color: '#34d399', border: 'rgba(52,211,153,0.4)' },
            { id: 'FVG_GAP', label: '🟩 FVG ZONES', value: kpis.fvg_gaps, sub: '5m Imbalance Zones', color: '#10b981', border: 'rgba(16,185,129,0.4)' },
            { id: 'IFVG_FLIP', label: '🔄 IFVG FLIPS', value: kpis.ifvg_flips, sub: `${kpis.smc_combos} Sweep+FVG Combos`, color: '#f59e0b', border: 'rgba(245,158,11,0.45)' },
            { id: 'CHART_PATTERN', label: `📐 CHART PATTERNS (${patternTf})`, value: kpis.chart_patterns, sub: `${kpis.chart_patterns_breaking} Breaking • Tri/Wdg/Flag/Cup`, color: '#22d3ee', border: 'rgba(34,211,238,0.5)' },
            { id: 'VWAP_RECLAIM', label: '⚓ VWAP RECLAIMS', value: kpis.vwap_reclaims, sub: 'Institutional AVWAP Support', color: '#fbbf24', border: 'rgba(251,191,36,0.4)' },
            { id: 'HOD_THRUST', label: '🚀 HOD / PDH THRUSTS', value: kpis.hod_thrusts, sub: 'Slicing Prev Day High', color: '#10b981', border: 'rgba(16,185,129,0.4)' },
            { id: 'OPTIONS_FLOW', label: '⚡ OPTIONS FLOW', value: kpis.options_flow_count, sub: `${kpis.gamma_sweeps} Call • ${kpis.put_hedge_flows} Put • ${kpis.wall_triggers} Walls`, color: '#c084fc', border: 'rgba(192,132,252,0.5)' },
            { id: 'UNUSUAL_FLOW_LEVEL', label: '🐋 UNUSUAL FLOW @ LEVEL', value: kpis.unusual_flow_level_count, sub: `${kpis.unusual_flow_breakouts} Breakout • ${kpis.unusual_flow_reversals} Reversal`, color: '#f472b6', border: 'rgba(244,114,182,0.55)', isFlashCard: kpis.unusual_flow_level_count > 0 },
            { id: 'GAMMA_SWEEP', label: '🔥 GAMMA CALL SWEEPS', value: kpis.gamma_sweeps, sub: `Avg C/P Ratio: ${kpis.avg_cp_ratio}x`, color: '#a855f7', border: 'rgba(168,85,247,0.4)' },
            { id: 'BLUE_DOT', label: '🔵 RS BLUE DOT LEADERS', value: kpis.blue_dot_leaders, sub: 'Multi-Timeframe RS Alignment', color: '#38bdf8', border: 'rgba(56,189,248,0.4)' },
            { id: 'ORB_BREAKDOWN', label: '🔻 SHORT BREAKDOWNS', value: kpis.short_count, sub: `ORB Brk ${kpis.orb_breakdowns} · VWAP Rej ${kpis.vwap_rejects}`, color: '#fb7185', border: 'rgba(244,63,94,0.48)' },
            { id: 'MICRO_ALIGNED', label: '💎 MICRO ALIGNED', value: kpis.micro_aligned_count, sub: `TOD RVol ${kpis.avg_tod_rvol}x · ${kpis.iceberg_near_count} Iceberg`, color: '#22d3ee', border: 'rgba(34,211,238,0.48)' }
          ].map((k, idx) => {
            const isSelected = activePlaybook === k.id;
            return (
              <div
                key={idx}
                className={k.isFlashCard ? 'pivot-card-breaking' : ''}
                onClick={() => setActivePlaybook(isSelected && k.id !== 'ALL' ? 'ALL' : k.id)}
                title={`Click to filter by ${k.label}`}
                style={{
                  background: isSelected ? 'rgba(30, 41, 59, 0.92)' : 'rgba(2, 6, 23, 0.65)',
                  border: isSelected ? `2px solid ${k.color}` : `1px solid ${k.border}`,
                  boxShadow: isSelected ? `0 0 16px ${k.border}` : 'none',
                  borderRadius: '10px',
                  padding: '11px 14px',
                  cursor: 'pointer',
                  transition: 'all 0.15s ease'
                }}
              >
                <div style={{ fontSize: '0.66rem', fontWeight: 800, color: isSelected ? k.color : '#94a3b8', letterSpacing: '0.06em' }}>{k.label}</div>
                <div style={{ fontSize: '1.5rem', fontWeight: 900, color: k.color, fontFamily: 'monospace', marginTop: '3px' }}>{k.value}</div>
                <div style={{ fontSize: '0.7rem', color: isSelected ? '#cbd5e1' : '#64748b', marginTop: '2px' }}>{k.sub}</div>
              </div>
            );
          })}
        </div>
      </div>

      {/* 1.5 FLASHING NEAR-PIVOT RADAR BAR */}
      {flashingStocks.length > 0 && (
        <div
          style={{
            background: 'linear-gradient(135deg, rgba(6, 78, 59, 0.42), rgba(15, 23, 42, 0.96) 55%, rgba(120, 53, 15, 0.35))',
            border: '1px solid rgba(16, 185, 129, 0.55)',
            borderRadius: '12px',
            padding: '12px 16px',
            boxShadow: '0 8px 24px rgba(0, 0, 0, 0.4)'
          }}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '10px', flexWrap: 'wrap', gap: '8px' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
              <span className="radar-beacon-dot" />
              <span style={{ fontSize: '0.78rem', fontWeight: 900, color: '#34d399', letterSpacing: '0.06em', fontFamily: 'monospace' }}>
                ⚡ FLASHING NEAR-PIVOT RADAR ({flashingStocks.length} LIQUID $2B+ STOCKS)
              </span>
              <span style={{ fontSize: '0.7rem', color: '#94a3b8' }}>
                Within -1.50% to +0.50% of PMH / 15m ORB / PDH / PWH / HOD
              </span>
            </div>
            <button
              onClick={() => setActivePlaybook(activePlaybook === 'NEAR_PIVOT' ? 'ALL' : 'NEAR_PIVOT')}
              style={{
                padding: '4px 10px',
                borderRadius: '6px',
                border: activePlaybook === 'NEAR_PIVOT' ? '1px solid #34d399' : '1px solid rgba(16, 185, 129, 0.45)',
                background: activePlaybook === 'NEAR_PIVOT' ? 'rgba(16, 185, 129, 0.25)' : 'rgba(2, 6, 23, 0.65)',
                color: '#34d399',
                fontSize: '0.7rem',
                fontWeight: 800,
                cursor: 'pointer'
              }}
            >
              {activePlaybook === 'NEAR_PIVOT' ? 'Showing Flashing Only (Reset)' : `Filter Flashing Only (${flashingStocks.length})`}
            </button>
          </div>
          <div style={{ display: 'flex', gap: '8px', overflowX: 'auto', paddingBottom: '4px' }}>
            {flashingStocks.slice(0, 16).map((item) => {
              const isBreaking = item.pivot_flash_tier === 'BREAKING_NOW';
              const isImminent = item.pivot_flash_tier === 'IMMINENT_COIL';
              const pillCls = isBreaking
                ? 'pivot-pill-flash-breaking'
                : isImminent
                ? 'pivot-pill-flash-imminent'
                : 'pivot-card-approaching';
              return (
                <div
                  key={item.ticker}
                  className={pillCls}
                  onClick={() => onTickerClick && onTickerClick(item.ticker)}
                  style={{
                    flex: '0 0 auto',
                    minWidth: '205px',
                    background: 'rgba(2, 6, 23, 0.88)',
                    border: `1px solid ${isBreaking ? 'rgba(16, 185, 129, 0.7)' : isImminent ? 'rgba(245, 158, 11, 0.7)' : 'rgba(6, 182, 212, 0.55)'}`,
                    borderRadius: '9px',
                    padding: '8px 11px',
                    cursor: 'pointer',
                    fontFamily: 'monospace'
                  }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '8px' }}>
                    <span style={{ fontSize: '0.88rem', fontWeight: 900, color: '#f8fafc' }}>${item.ticker}</span>
                    <span style={{ fontSize: '0.82rem', fontWeight: 800, color: '#e2e8f0' }}>${item.current_price?.toFixed(2)}</span>
                  </div>
                  <div style={{ fontSize: '0.67rem', fontWeight: 800, marginTop: '3px', color: isBreaking ? '#34d399' : isImminent ? '#fbbf24' : '#67e8f9' }}>
                    {item.pivot_flash_label}
                  </div>
                  <div style={{ fontSize: '0.61rem', color: '#94a3b8', marginTop: '3px' }}>
                    Cap ${item.market_cap_b?.toFixed(1) || '—'}B • Vol {item.avg_vol_20_m?.toFixed(1) || '—'}M (${Math.round(item.dollar_vol_m || 0)}M/d)
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* 1B. MARKET REGIME, BREADTH & SECTOR ROTATION COCKPIT */}
      {marketRegime && (
        <div
          data-testid="intraday-regime-cockpit"
          style={{
            background: 'linear-gradient(90deg, rgba(15, 23, 42, 0.92), rgba(9, 14, 28, 0.95))',
            border: `1px solid ${marketRegime.regime_color || 'rgba(56, 189, 248, 0.35)'}55`,
            borderRadius: '12px',
            padding: '12px 16px',
            display: 'flex',
            flexDirection: 'column',
            gap: '9px',
          }}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '10px' }}>
            <div style={{ display: 'flex', alignItems: 'center', flexWrap: 'wrap', gap: '8px' }}>
              <span
                style={{
                  padding: '4px 10px',
                  borderRadius: '7px',
                  fontWeight: 900,
                  fontSize: '0.76rem',
                  fontFamily: 'monospace',
                  color: marketRegime.regime_color || '#38bdf8',
                  background: `${marketRegime.regime_color || '#38bdf8'}1e`,
                  border: `1px solid ${marketRegime.regime_color || '#38bdf8'}66`,
                }}
              >
                {marketRegime.regime_label}
              </span>
              {(marketRegime.indices || []).map((idx) => (
                <span
                  key={idx.ticker}
                  style={{
                    padding: '3px 8px',
                    borderRadius: '6px',
                    background: 'rgba(2, 6, 23, 0.72)',
                    border: '1px solid rgba(51, 65, 85, 0.65)',
                    fontFamily: 'monospace',
                    fontSize: '0.7rem',
                    color: '#e2e8f0',
                  }}
                >
                  <strong>{idx.ticker}</strong> ${idx.price?.toFixed(2)}{' '}
                  <span style={{ color: idx.day_change_pct >= 0 ? '#10b981' : '#f43f5e', fontWeight: 800 }}>
                    ({idx.day_change_pct >= 0 ? '+' : ''}{idx.day_change_pct}%)
                  </span>
                  <span style={{ color: idx.above_vwap ? '#34d399' : '#fb7185', marginLeft: 4 }}>
                    {idx.above_vwap ? '>VWAP' : '<VWAP'}
                  </span>
                  {idx.net_gex_m !== 0 && (
                    <span style={{ color: idx.net_gex_m < 0 ? '#fda4af' : '#7dd3fc', marginLeft: 4 }}>
                      {idx.net_gex_m < 0 ? '-GEX' : '+GEX'}
                    </span>
                  )}
                </span>
              ))}
              {marketRegime.breadth && (
                <span style={{ fontSize: '0.7rem', fontFamily: 'monospace', color: '#cbd5e1', padding: '3px 8px', borderRadius: '6px', background: 'rgba(2,6,23,0.6)', border: '1px solid rgba(51,65,85,0.5)' }}>
                  Breadth: <strong style={{ color: marketRegime.breadth.pct_above_vwap >= 55 ? '#34d399' : marketRegime.breadth.pct_above_vwap <= 45 ? '#fb7185' : '#fbbf24' }}>{marketRegime.breadth.pct_above_vwap}% &gt;VWAP</strong>
                  {' · '}<span style={{ color: '#10b981' }}>{marketRegime.breadth.advancers}A</span>/<span style={{ color: '#f43f5e' }}>{marketRegime.breadth.decliners}D</span>
                  {' · '}HOD {marketRegime.breadth.hod_count} / LOD {marketRegime.breadth.lod_count}
                </span>
              )}
            </div>
            <span style={{ fontSize: '0.71rem', color: '#94a3b8', fontFamily: 'monospace' }}>
              {marketRegime.regime_guidance}
            </span>
          </div>

          {(marketRegime.sector_heatstrip || []).length > 0 && (
            <div style={{ display: 'flex', alignItems: 'center', flexWrap: 'wrap', gap: '5px' }}>
              <span style={{ fontSize: '0.63rem', fontWeight: 900, color: '#64748b', fontFamily: 'monospace', marginRight: 4 }}>
                SECTOR TAILWINDS:
              </span>
              {sectorFilter !== 'ALL' && (
                <button
                  type="button"
                  onClick={() => setSectorFilter('ALL')}
                  style={{
                    padding: '2px 7px',
                    borderRadius: '5px',
                    border: '1px solid rgba(248, 250, 252, 0.35)',
                    background: 'rgba(51, 65, 85, 0.5)',
                    color: '#f8fafc',
                    fontSize: '0.63rem',
                    fontFamily: 'monospace',
                    fontWeight: 800,
                    cursor: 'pointer',
                  }}
                >
                  ✕ Clear ({sectorFilter})
                </button>
              )}
              {marketRegime.sector_heatstrip.map((sec) => {
                const pos = sec.day_change_pct >= 0;
                const isSel = sectorFilter === sec.etf;
                return (
                  <button
                    key={sec.etf}
                    type="button"
                    data-testid={`sector-chip-${sec.etf}`}
                    onClick={() => setSectorFilter(isSel ? 'ALL' : sec.etf)}
                    title={`${sec.label} (${sec.etf}) ${sec.day_change_pct >= 0 ? '+' : ''}${sec.day_change_pct}% (${sec.rel_vs_spy_pct >= 0 ? '+' : ''}${sec.rel_vs_spy_pct}% vs SPY) — click to filter`}
                    style={{
                      padding: '2px 8px',
                      borderRadius: '5px',
                      border: isSel ? '1px solid #38bdf8' : `1px solid ${pos ? 'rgba(16,185,129,0.4)' : 'rgba(244,63,94,0.38)'}`,
                      background: isSel ? 'rgba(56,189,248,0.22)' : (pos ? 'rgba(16,185,129,0.12)' : 'rgba(244,63,94,0.11)'),
                      color: pos ? '#6ee7b7' : '#fda4af',
                      fontSize: '0.65rem',
                      fontFamily: 'monospace',
                      fontWeight: 800,
                      cursor: 'pointer',
                    }}
                  >
                    {sec.etf} ({sec.label}) {sec.day_change_pct >= 0 ? '+' : ''}{sec.day_change_pct}%
                  </button>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* 1C. COLLAPSIBLE LIVE TRIGGER TAPE & TODAY'S PLAYBOOK SCORECARD */}
      {showLedgerPanel && signalLedger && (
        <div
          data-testid="intraday-ledger-panel"
          style={{
            background: 'rgba(9, 14, 28, 0.96)',
            border: '1px solid rgba(56, 189, 248, 0.4)',
            borderRadius: '12px',
            padding: '14px 16px',
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(360px, 1fr))',
            gap: '14px',
          }}
        >
          <div>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
              <span style={{ fontSize: '0.78rem', fontWeight: 900, color: '#38bdf8', fontFamily: 'monospace' }}>
                📜 LIVE SESSION TRIGGER TAPE ({signalLedger.session_date})
              </span>
              <span style={{ fontSize: '0.67rem', color: '#94a3b8', fontFamily: 'monospace' }}>
                Avg R: <strong style={{ color: (signalLedger.summary?.avg_live_r || 0) >= 0 ? '#10b981' : '#f43f5e' }}>{signalLedger.summary?.avg_live_r >= 0 ? '+' : ''}{signalLedger.summary?.avg_live_r}R</strong> · Win {signalLedger.summary?.win_rate_pct}%
              </span>
            </div>
            <div style={{ maxHeight: '240px', overflowY: 'auto', border: '1px solid rgba(51,65,85,0.55)', borderRadius: '8px' }}>
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.67rem', fontFamily: 'monospace' }}>
                <thead>
                  <tr style={{ background: 'rgba(2,6,23,0.9)', color: '#94a3b8', textAlign: 'left', borderBottom: '1px solid rgba(51,65,85,0.6)' }}>
                    <th style={{ padding: '6px 8px' }}>ET</th>
                    <th style={{ padding: '6px 8px' }}>Ticker</th>
                    <th style={{ padding: '6px 8px' }}>Dir</th>
                    <th style={{ padding: '6px 8px' }}>Entry → Now</th>
                    <th style={{ padding: '6px 8px' }}>Live R / MFE</th>
                    <th style={{ padding: '6px 8px' }}>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {(signalLedger.signal_tape || []).slice(0, 35).map((row) => (
                    <tr
                      key={row.id}
                      onClick={() => onTickerClick && onTickerClick(row.ticker)}
                      style={{ borderBottom: '1px solid rgba(30,41,59,0.65)', cursor: 'pointer' }}
                    >
                      <td style={{ padding: '5px 8px', color: '#64748b' }}>{row.trigger_time_et}</td>
                      <td style={{ padding: '5px 8px', fontWeight: 900, color: '#f8fafc' }}>${row.ticker}</td>
                      <td style={{ padding: '5px 8px', fontWeight: 800, color: row.direction === 'SHORT' ? '#fb7185' : '#34d399' }}>{row.direction}</td>
                      <td style={{ padding: '5px 8px', color: '#cbd5e1' }}>${Number(row.entry_price).toFixed(2)} → ${Number(row.current_price).toFixed(2)}</td>
                      <td style={{ padding: '5px 8px', fontWeight: 800, color: (row.live_r || 0) >= 0 ? '#10b981' : '#f43f5e' }}>
                        {row.live_r >= 0 ? '+' : ''}{row.live_r}R <span style={{ color: '#64748b', fontWeight: 600 }}>(MFE +{row.max_favorable_r}R)</span>
                      </td>
                      <td style={{ padding: '5px 8px' }}>
                        <span
                          style={{
                            padding: '1px 5px',
                            borderRadius: '4px',
                            fontWeight: 900,
                            fontSize: '0.6rem',
                            background: row.status === 'HIT_T2' ? 'rgba(16,185,129,0.28)' : row.status === 'HIT_T1' ? 'rgba(56,189,248,0.24)' : row.status === 'STOPPED' ? 'rgba(244,63,94,0.24)' : 'rgba(148,163,184,0.16)',
                            color: row.status === 'HIT_T2' ? '#34d399' : row.status === 'HIT_T1' ? '#7dd3fc' : row.status === 'STOPPED' ? '#fda4af' : '#cbd5e1',
                          }}
                        >
                          {row.status}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
              <span style={{ fontSize: '0.78rem', fontWeight: 900, color: '#34d399', fontFamily: 'monospace' }}>
                📊 TODAY&apos;S PLAYBOOK HIT-RATE SCORECARD
              </span>
              <span style={{ fontSize: '0.67rem', color: '#94a3b8', fontFamily: 'monospace' }}>
                T2: {signalLedger.summary?.hit_t2_count ?? 0} · T1: {signalLedger.summary?.hit_t1_count ?? 0} · Stop: {signalLedger.summary?.stopped_count ?? 0}
              </span>
            </div>
            <div style={{ maxHeight: '240px', overflowY: 'auto', border: '1px solid rgba(51,65,85,0.55)', borderRadius: '8px' }}>
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.68rem', fontFamily: 'monospace' }}>
                <thead>
                  <tr style={{ background: 'rgba(2,6,23,0.9)', color: '#94a3b8', textAlign: 'left', borderBottom: '1px solid rgba(51,65,85,0.6)' }}>
                    <th style={{ padding: '6px 8px' }}>Playbook</th>
                    <th style={{ padding: '6px 8px' }}>Triggers</th>
                    <th style={{ padding: '6px 8px' }}>T1+/Hits</th>
                    <th style={{ padding: '6px 8px' }}>Stopped</th>
                    <th style={{ padding: '6px 8px' }}>Win %</th>
                    <th style={{ padding: '6px 8px' }}>Avg R</th>
                  </tr>
                </thead>
                <tbody>
                  {(signalLedger.playbook_scorecard || []).map((sc) => (
                    <tr key={sc.playbook_type} style={{ borderBottom: '1px solid rgba(30,41,59,0.65)' }}>
                      <td style={{ padding: '5px 8px', color: '#f8fafc', fontWeight: 800 }}>{sc.playbook_type}</td>
                      <td style={{ padding: '5px 8px', color: '#cbd5e1' }}>{sc.count}</td>
                      <td style={{ padding: '5px 8px', color: '#34d399', fontWeight: 800 }}>{sc.hits}</td>
                      <td style={{ padding: '5px 8px', color: '#fb7185' }}>{sc.stopped}</td>
                      <td style={{ padding: '5px 8px', fontWeight: 900, color: sc.win_rate_pct >= 60 ? '#10b981' : sc.win_rate_pct >= 45 ? '#fbbf24' : '#cbd5e1' }}>{sc.win_rate_pct}%</td>
                      <td style={{ padding: '5px 8px', fontWeight: 800, color: sc.avg_r >= 0 ? '#10b981' : '#f43f5e' }}>{sc.avg_r >= 0 ? '+' : ''}{sc.avg_r}R</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* 2. #1 INTRADAY TAPE LEADER SPOTLIGHT HERO BANNER */}
      {spotlight && (
        <div
          onClick={() => onTickerClick && onTickerClick(spotlight.ticker)}
          style={{
            background: 'linear-gradient(135deg, rgba(236, 72, 153, 0.14), rgba(15, 23, 42, 0.96) 45%, rgba(16, 185, 129, 0.12))',
            border: '1px solid rgba(236, 72, 153, 0.5)',
            borderRadius: '14px',
            padding: '18px 22px',
            cursor: 'pointer',
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))',
            gap: '16px',
            alignItems: 'center'
          }}
        >
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '6px', flexWrap: 'wrap' }}>
              <span style={{ background: '#ec4899', color: '#fff', fontWeight: 900, fontSize: '0.68rem', padding: '2px 8px', borderRadius: '4px' }}>
                #1 INTRADAY TAPE LEADER
              </span>
              <span style={{ ...getGradeStyle(spotlight.setup_grade || 'A+'), fontSize: '0.7rem', fontWeight: 800, padding: '2px 8px', borderRadius: '4px' }}>
                GRADE {spotlight.setup_grade || 'A+'} • {spotlight.tape_speed_score || 95}/100
              </span>
              <span style={{ background: 'rgba(16,185,129,0.18)', color: '#34d399', border: '1px solid rgba(16,185,129,0.4)', fontSize: '0.7rem', fontWeight: 700, padding: '2px 8px', borderRadius: '4px' }}>
                {spotlight.playbook_label || '🚀 HOD / ORB Momentum'}
              </span>
              {spotlight.pm_status && (
                <span style={{ background: 'rgba(6,182,212,0.18)', color: '#67e8f9', border: '1px solid rgba(6,182,212,0.45)', fontSize: '0.68rem', fontWeight: 800, padding: '2px 8px', borderRadius: '4px' }}>
                  {spotlight.pm_status}
                </span>
              )}
              <button
                type="button"
                data-testid="spotlight-jump-chart"
                onClick={(e) => {
                  e.stopPropagation();
                  openRadarChart(spotlight);
                }}
                title="Open Interactive Pattern Chart (FVG, Cup & Handle, Flags, Levels)"
                style={{
                  padding: '2px 8px',
                  borderRadius: '4px',
                  border: '1px solid rgba(245, 158, 11, 0.55)',
                  background: 'rgba(245, 158, 11, 0.16)',
                  color: '#fcd34d',
                  fontSize: '0.68rem',
                  fontWeight: 800,
                  cursor: 'pointer'
                }}
              >
                📈 Chart
              </button>
            </div>

            <div style={{ display: 'flex', alignItems: 'baseline', gap: '12px', marginTop: '4px' }}>
              <span style={{ fontSize: '1.65rem', fontWeight: 900, color: '#f8fafc', fontFamily: 'monospace' }}>${spotlight.ticker}</span>
              <span style={{ fontSize: '0.9rem', color: '#94a3b8', fontWeight: 600 }}>{spotlight.name}</span>
              <span style={{ fontSize: '1.25rem', fontWeight: 800, color: '#e2e8f0', fontFamily: 'monospace' }}>${spotlight.current_price?.toFixed(2)}</span>
              <span
                style={{
                  fontSize: '0.84rem',
                  fontWeight: 800,
                  fontFamily: 'monospace',
                  color: (spotlight.day_change_pct || 0) >= 0 ? '#10b981' : '#f43f5e'
                }}
              >
                {(spotlight.day_change_pct || 0) >= 0 ? '+' : ''}
                {(spotlight.day_change_pct || 0).toFixed(2)}%
              </span>
            </div>

            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px', marginTop: '9px' }}>
              {(spotlight.confluence_engines || ['Intraday Radar']).map((eng, i) => (
                <span
                  key={i}
                  style={{
                    background: 'rgba(56, 189, 248, 0.14)',
                    color: '#7dd3fc',
                    border: '1px solid rgba(56, 189, 248, 0.35)',
                    fontSize: '0.67rem',
                    fontWeight: 700,
                    padding: '2px 8px',
                    borderRadius: '999px'
                  }}
                >
                  ✓ {eng}
                </span>
              ))}
            </div>
            {(() => {
              const spotCp = getActiveChartPatterns(spotlight, patternTf);
              if (!spotCp?.has_pattern || !spotCp?.primary) return null;
              const p0 = spotCp.primary;
              const brk = p0.status === 'BREAKING_OUT';
              const tfBadge = p0.timeframe || spotCp.timeframe || (patternTf === 'ALL' ? '5m' : patternTf);
              const mtfTfs = spotlight.active_pattern_tfs || [];
              return (
                <div
                  data-testid="spotlight-chart-pattern-strip"
                  style={{ display: 'flex', flexWrap: 'wrap', gap: '6px', marginTop: '7px', fontFamily: 'monospace', fontSize: '0.67rem' }}
                >
                  {mtfTfs.length >= 2 && (
                    <span
                      style={{
                        background: 'rgba(245, 158, 11, 0.18)',
                        color: '#fcd34d',
                        border: '1px solid rgba(245, 158, 11, 0.5)',
                        padding: '2px 7px',
                        borderRadius: '6px',
                        fontWeight: 800,
                      }}
                    >
                      🔥 MTF ({mtfTfs.join(' · ')})
                    </span>
                  )}
                  <span
                    title={p0.detail}
                    style={{
                      background: brk ? 'rgba(16, 185, 129, 0.2)' : 'rgba(34, 211, 238, 0.16)',
                      color: brk ? '#34d399' : '#67e8f9',
                      border: `1px solid ${brk ? 'rgba(16, 185, 129, 0.55)' : 'rgba(34, 211, 238, 0.48)'}`,
                      padding: '2px 8px',
                      borderRadius: '6px',
                      fontWeight: 800,
                    }}
                  >
                    {p0.icon} [{tfBadge}] {p0.label} ({brk ? 'BREAKING OUT' : 'COILING'}) · BO ${p0.breakout_level} · T ${p0.measured_target} · Vol {p0.vol_expansion}x
                  </span>
                </div>
              );
            })()}

            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(5, 1fr)', gap: '8px', marginTop: '12px', background: 'rgba(2,6,23,0.65)', padding: '9px 12px', borderRadius: '8px', border: '1px solid rgba(51,65,85,0.5)', fontFamily: 'monospace' }}>
              <div>
                <div style={{ fontSize: '0.58rem', color: '#67e8f9' }}>PMH / PML RANGE</div>
                <div style={{ fontSize: '0.82rem', fontWeight: 800, color: '#06b6d4' }}>
                  ${(spotlight.pmh || spotlight.orb_pivot)?.toFixed(2)} / ${(spotlight.pml || spotlight.orb_low || spotlight.orb_pivot)?.toFixed(2)}
                </div>
              </div>
              <div>
                <div style={{ fontSize: '0.58rem', color: '#94a3b8' }}>15M ORB PIVOT</div>
                <div style={{ fontSize: '0.84rem', fontWeight: 800, color: '#ec4899' }}>${spotlight.orb_pivot?.toFixed(2)}</div>
              </div>
              <div>
                <div style={{ fontSize: '0.58rem', color: '#94a3b8' }}>ANCHORED VWAP</div>
                <div style={{ fontSize: '0.84rem', fontWeight: 800, color: '#fbbf24' }}>${(spotlight.vwap || spotlight.orb_pivot)?.toFixed(2)}</div>
              </div>
              <div>
                <div style={{ fontSize: '0.58rem', color: '#94a3b8' }}>RVOL / C:P FLOW</div>
                <div style={{ fontSize: '0.84rem', fontWeight: 800, color: '#10b981' }}>
                  {spotlight.vol_multiplier?.toFixed(1)}x / {spotlight.call_put_ratio?.toFixed(1)}x
                </div>
              </div>
              <div>
                <div style={{ fontSize: '0.58rem', color: '#94a3b8' }}>RUNNER T2 (3.2R)</div>
                <div style={{ fontSize: '0.84rem', fontWeight: 800, color: '#38bdf8' }}>
                  ${spotlight.trade_plan?.runner_target_2 || (spotlight.current_price * 1.04).toFixed(2)}
                </div>
              </div>
            </div>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '10px' }}>
            <IntradaySessionSparkline intradaySpark={getPatternSparkline(spotlight, patternTf)} height={82} />
            <MultiDayContextSparkline sparkline30d={spotlight.sparkline_30d} isBlueDot={spotlight.is_blue_dot} height={82} />
          </div>
        </div>
      )}

      {/* 3. PLAYBOOK FILTER TABS & SEARCH / SORT CONTROLS */}
      <div
        style={{
          display: 'flex',
          flexDirection: 'column',
          gap: '10px',
          background: 'rgba(15, 23, 42, 0.85)',
          padding: '12px 16px',
          borderRadius: '12px',
          border: '1px solid rgba(51, 65, 85, 0.6)'
        }}
      >
        <div
          data-testid="pattern-tf-selector"
          style={{
            display: 'flex',
            alignItems: 'center',
            flexWrap: 'wrap',
            gap: '6px',
            paddingBottom: '8px',
            borderBottom: '1px solid rgba(51, 65, 85, 0.45)',
          }}
        >
          <span style={{ fontSize: '0.68rem', fontWeight: 900, color: '#22d3ee', fontFamily: 'monospace', letterSpacing: '0.05em', marginRight: 4 }}>
            📐 PATTERN TIMEFRAME:
          </span>
          {PATTERN_TFS.map((tf) => {
            const activeTf = patternTf === tf;
            const tfCnt = kpis.pattern_tf_counts?.[tf] ?? 0;
            return (
              <button
                key={tf}
                type="button"
                data-testid={`pattern-tf-${tf}`}
                onClick={() => setPatternTf(tf)}
                style={{
                  padding: '4px 10px',
                  borderRadius: '7px',
                  border: activeTf ? '1px solid #22d3ee' : '1px solid rgba(71, 85, 105, 0.5)',
                  background: activeTf ? 'rgba(34, 211, 238, 0.2)' : 'rgba(2, 6, 23, 0.6)',
                  color: activeTf ? '#67e8f9' : '#94a3b8',
                  fontSize: '0.7rem',
                  fontWeight: 800,
                  fontFamily: 'monospace',
                  cursor: 'pointer',
                  boxShadow: activeTf ? '0 0 10px rgba(34, 211, 238, 0.25)' : 'none',
                }}
              >
                {tf} ({tfCnt})
              </button>
            );
          })}
          <span style={{ fontSize: '0.66rem', color: '#64748b', marginLeft: 'auto', fontFamily: 'monospace' }}>
            65m = Exact 6 RTH bars/day · Switch TF to inspect Triangles/Wedges/Flags/Cups
          </span>
        </div>

        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px' }}>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
          {[
            { id: 'ALL', label: `All Active Signals (${results.length})` },
            { id: 'NEAR_PIVOT', label: `⚡ Flashing Near Pivot (${kpis.near_pivot_count})` },
            { id: 'PMH_BREAKOUT', label: `🌅 PMH Breakout (${kpis.pmh_breakouts ?? 0})` },
            { id: 'ORB_IGNITION', label: `🔥 15m ORB Ignition (${kpis.orb_ignitions})` },
            { id: 'VWAP_RECLAIM', label: `⚓ VWAP Bounce / Reclaim (${kpis.vwap_reclaims})` },
            { id: 'HOD_THRUST', label: `🚀 HOD / PDH Thrust (${kpis.hod_thrusts})` },
            { id: 'OPTIONS_FLOW', label: `⚡ Options Flow (${kpis.options_flow_count})`, testId: 'tab-options-flow' },
            { id: 'UNUSUAL_FLOW_LEVEL', label: `🐋 Unusual Flow @ Level (${kpis.unusual_flow_level_count})`, testId: 'tab-unusual-flow-level' },
            { id: 'UNUSUAL_FLOW_BREAKOUT', label: `🚀 Flow Breakouts (${kpis.unusual_flow_breakouts})`, testId: 'tab-unusual-flow-breakout' },
            { id: 'UNUSUAL_FLOW_REVERSAL', label: `🔄 Flow Reversals (${kpis.unusual_flow_reversals})`, testId: 'tab-unusual-flow-reversal' },
            { id: 'GAMMA_SWEEP', label: `⚡ Gamma Call Sweeps (${kpis.gamma_sweeps})` },
            { id: 'PUT_HEDGE_FLOW', label: `🔴 Put Sweeps / Hedge (${kpis.put_hedge_flows})`, testId: 'tab-put-hedge-flow' },
            { id: 'WALL_PIN_BREAK', label: `🧱 Dealer Walls / GEX (${kpis.wall_triggers})`, testId: 'tab-wall-triggers' },
            { id: 'LIQUIDITY_SWEEP', label: `🪤 Liquidity Sweep (${kpis.liquidity_sweeps})`, testId: 'tab-liquidity-sweep' },
            { id: 'FVG_GAP', label: `🟩 FVG Gap (${kpis.fvg_gaps})`, testId: 'tab-fvg-gap' },
            { id: 'IFVG_FLIP', label: `🔄 IFVG Flip (${kpis.ifvg_flips})`, testId: 'tab-ifvg-flip' },
            { id: 'CHART_PATTERN', label: `📐 Chart Patterns (${kpis.chart_patterns})`, testId: 'tab-chart-patterns' },
            { id: 'PATTERN_TRIANGLE', label: `🔺 Triangles (${kpis.pattern_triangles})`, testId: 'tab-pattern-triangles' },
            { id: 'PATTERN_WEDGE', label: `🔻 Wedges (${kpis.pattern_wedges})`, testId: 'tab-pattern-wedges' },
            { id: 'PATTERN_FLAG', label: `🚩 Flags (${kpis.pattern_flags})`, testId: 'tab-pattern-flags' },
            { id: 'PATTERN_CUP', label: `☕ Cups & Boxes (${kpis.pattern_cups})`, testId: 'tab-pattern-cups' },
            { id: 'BULL_FLAG_COIL', label: `📐 5m Bull Flag (${kpis.bull_flag_coils})` },
            { id: 'PIVOT_APPROACH', label: `🎯 Pivot Coil (${kpis.pivot_approaches})` },
            { id: 'BLUE_DOT', label: `🔵 RS Blue Dot (${kpis.blue_dot_leaders})` },
            { id: 'ORB_BREAKDOWN', label: `🔻 15m ORB Breakdown (${kpis.orb_breakdowns})`, testId: 'tab-orb-breakdown' },
            { id: 'VWAP_REJECT', label: `🧱 VWAP Reject (${kpis.vwap_rejects})`, testId: 'tab-vwap-reject' },
            { id: 'LOD_BREAKDOWN', label: `📉 LOD Breakdown (${kpis.lod_breakdowns})`, testId: 'tab-lod-breakdown' },
            { id: 'MICRO_ALIGNED', label: `💎 Micro Aligned (${kpis.micro_aligned_count})`, testId: 'tab-micro-aligned' }
          ].map((tab) => {
            const active = activePlaybook === tab.id;
            return (
              <button
                key={tab.id}
                data-testid={tab.testId || undefined}
                onClick={() => setActivePlaybook(tab.id)}
                style={{
                  padding: '6px 12px',
                  borderRadius: '8px',
                  border: active ? '1px solid #ec4899' : '1px solid rgba(71, 85, 105, 0.45)',
                  background: active ? 'rgba(236, 72, 153, 0.22)' : 'rgba(2, 6, 23, 0.5)',
                  color: active ? '#f9a8d4' : '#cbd5e1',
                  fontSize: '0.74rem',
                  fontWeight: 700,
                  cursor: 'pointer'
                }}
              >
                {tab.label}
              </button>
            );
          })}
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
          <div
            data-testid="intraday-direction-filter"
            style={{ display: 'flex', background: 'rgba(2, 6, 23, 0.78)', borderRadius: '8px', padding: '2px', border: '1px solid rgba(51, 65, 85, 0.65)' }}
          >
            {[
              { id: 'ALL', label: `ALL (${results.length})`, col: '#f8fafc', bg: 'rgba(56,189,248,0.22)' },
              { id: 'LONG', label: `🟢 LONG (${kpis.long_count})`, col: '#34d399', bg: 'rgba(16,185,129,0.22)' },
              { id: 'SHORT', label: `🔴 SHORT (${kpis.short_count})`, col: '#fb7185', bg: 'rgba(244,63,94,0.22)' },
            ].map((df) => {
              const isAct = directionFilter === df.id;
              return (
                <button
                  key={df.id}
                  type="button"
                  data-testid={`dir-filter-${df.id.toLowerCase()}`}
                  onClick={() => setDirectionFilter(df.id)}
                  style={{
                    padding: '4px 9px',
                    borderRadius: '6px',
                    border: 'none',
                    cursor: 'pointer',
                    fontSize: '0.7rem',
                    fontWeight: 800,
                    fontFamily: 'monospace',
                    background: isAct ? df.bg : 'transparent',
                    color: isAct ? df.col : '#94a3b8',
                  }}
                >
                  {df.label}
                </button>
              );
            })}
          </div>

          <div style={{ position: 'relative' }}>
            <Search size={14} color="#64748b" style={{ position: 'absolute', left: '10px', top: '50%', transform: 'translateY(-50%)' }} />
            <input
              type="text"
              placeholder="Search ticker, sector, playbook..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              style={{
                padding: '7px 12px 7px 30px',
                borderRadius: '8px',
                border: '1px solid rgba(71, 85, 105, 0.6)',
                background: 'rgba(2, 6, 23, 0.75)',
                color: '#f8fafc',
                fontSize: '0.78rem',
                width: '215px'
              }}
            />
          </div>

          <select
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value)}
            style={{
              padding: '7px 12px',
              borderRadius: '8px',
              border: '1px solid rgba(71, 85, 105, 0.6)',
              background: 'rgba(2, 6, 23, 0.75)',
              color: '#e2e8f0',
              fontSize: '0.78rem',
              fontWeight: 600,
              cursor: 'pointer'
            }}
          >
            <option value="tape_speed_score">Sort: Composite Tape Score</option>
            <option value="intra_rs_vs_spy">Sort: ⚡ Intra-RS vs SPY Alpha</option>
            <option value="tod_rvol">Sort: 📊 U-Curve TOD-RVol</option>
            <option value="micro_alignment">Sort: 💎 Microstructure Alignment</option>
            <option value="options_flow_impact">Sort: ⚡ Options Flow Impact</option>
            <option value="pivot_proximity">Sort: ⚡ Closest to Pivot (Flash First)</option>
            <option value="pm_dist_pmh_pct">Sort: % vs Premarket High (PMH)</option>
            <option value="vol_multiplier">Sort: Relative Volume (RVOL)</option>
            <option value="call_put_ratio">Sort: Call / Put Sweep Ratio</option>
            <option value="day_change_pct">Sort: Intraday % Gain</option>
            <option value="alpha_30d_pct">Sort: 30D Alpha vs SPY</option>
            <option value="vwap_slope">Sort: VWAP Velocity Slope</option>
          </select>
        </div>
        </div>
      </div>

      {/* 4. MAIN DISPLAY: CARDS GRID OR DENSE TAPE TABLE */}
      {filteredResults.length === 0 ? (
        <div
          style={{
            background: 'rgba(15, 23, 42, 0.7)',
            border: '1px solid rgba(51, 65, 85, 0.5)',
            borderRadius: '12px',
            padding: '48px 24px',
            textAlign: 'center',
            color: '#94a3b8'
          }}
        >
          No intraday signals match the current filter. Select "All Active Signals" to view all setups.
        </div>
      ) : viewMode === 'table' ? (
        <div
          style={{
            background: 'rgba(15, 23, 42, 0.92)',
            border: '1px solid rgba(51, 65, 85, 0.6)',
            borderRadius: '12px',
            overflowX: 'auto'
          }}
        >
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.78rem', textAlign: 'left' }}>
            <thead>
              <tr style={{ borderBottom: '1px solid rgba(71, 85, 105, 0.6)', background: 'rgba(2, 6, 23, 0.8)', color: '#94a3b8', fontSize: '0.67rem', textTransform: 'uppercase' }}>
                <th style={{ padding: '12px 14px' }}>Ticker</th>
                <th style={{ padding: '12px 10px' }}>Price / 1D %</th>
                <th style={{ padding: '12px 10px' }}>Tape Score</th>
                <th style={{ padding: '12px 10px' }}>Intraday Playbook</th>
                <th style={{ padding: '12px 10px' }}>Premarket (PMH / PML)</th>
                <th style={{ padding: '12px 10px' }}>15m ORB / VWAP / POC</th>
                <th style={{ padding: '12px 10px' }}>RVOL &amp; Options Flow</th>
                <th style={{ padding: '12px 10px' }}>RS &amp; 30D Alpha</th>
                <th style={{ padding: '12px 10px' }}>Stop / T1 / T2</th>
                <th style={{ padding: '12px 14px' }}>Confluence</th>
              </tr>
            </thead>
            <tbody>
              {filteredResults.map((item) => {
                const tp = item.trade_plan || {};
                const rowFlashCls = getRowFlashClass(item);
                return (
                  <tr
                    key={item.ticker}
                    className={rowFlashCls}
                    onClick={() => onTickerClick && onTickerClick(item.ticker)}
                    style={{ borderBottom: '1px solid rgba(51, 65, 85, 0.35)', cursor: 'pointer' }}
                    onMouseEnter={(e) => (e.currentTarget.style.background = 'rgba(30, 41, 59, 0.65)')}
                    onMouseLeave={(e) => (e.currentTarget.style.background = rowFlashCls ? '' : 'transparent')}
                  >
                    <td style={{ padding: '10px 14px', fontFamily: 'monospace', fontWeight: 800, color: '#f8fafc' }}>
                      <div>${item.ticker}</div>
                      <div style={{ fontSize: '0.65rem', color: '#64748b', fontFamily: 'sans-serif' }}>{item.sector}</div>
                      {item.market_cap_b != null && (
                        <div style={{ fontSize: '0.6rem', color: '#7dd3fc', fontWeight: 700, marginTop: 1 }}>
                          Cap ${item.market_cap_b?.toFixed(1)}B • {item.avg_vol_20_m?.toFixed(1) || '—'}M
                        </div>
                      )}
                    </td>
                    <td style={{ padding: '10px', fontFamily: 'monospace' }}>
                      <div
                        style={{
                          fontWeight: 800,
                          color:
                            priceFlashMap[item.ticker] === 'up'
                              ? '#34d399'
                              : priceFlashMap[item.ticker] === 'dn'
                              ? '#fb7185'
                              : '#fff',
                          background:
                            priceFlashMap[item.ticker] === 'up'
                              ? 'rgba(16, 185, 129, 0.18)'
                              : priceFlashMap[item.ticker] === 'dn'
                              ? 'rgba(244, 63, 94, 0.18)'
                              : 'transparent',
                          borderRadius: '4px',
                          padding: priceFlashMap[item.ticker] ? '1px 4px' : undefined,
                          transition: 'all 0.2s ease',
                        }}
                      >
                        ${item.current_price?.toFixed(2)}
                      </div>
                      <div style={{ fontSize: '0.7rem', color: (item.day_change_pct || 0) >= 0 ? '#10b981' : '#f43f5e', fontWeight: 700 }}>
                        {(item.day_change_pct || 0) >= 0 ? '+' : ''}
                        {(item.day_change_pct || 0).toFixed(2)}%
                      </div>
                    </td>
                    <td style={{ padding: '10px', fontFamily: 'monospace' }}>
                      <span style={{ ...getGradeStyle(item.setup_grade || 'A'), padding: '2px 7px', borderRadius: 4, fontWeight: 800, fontSize: '0.72rem' }}>
                        {item.setup_grade || 'A'} • {item.tape_speed_score || 85}
                      </span>
                    </td>
                    <td style={{ padding: '10px' }}>
                      <div style={{ fontWeight: 700, color: '#f9a8d4', fontSize: '0.74rem' }}>{item.playbook_label || '15m ORB Ignition'}</div>
                      {item.is_near_pivot && item.pivot_flash_label && (
                        <div style={{ ...getFlashBadgeStyle(item.pivot_flash_tier), display: 'inline-block', marginTop: 3, padding: '1px 6px', borderRadius: 4, fontSize: '0.62rem', fontWeight: 800, fontFamily: 'monospace' }}>
                          {item.pivot_flash_label}
                        </div>
                      )}
                      {item.smc_patterns && (item.smc_patterns.has_sweep || item.smc_patterns.has_fvg || item.smc_patterns.has_ifvg) && (
                        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 3, marginTop: 3, fontFamily: 'monospace', fontSize: '0.59rem' }}>
                          {item.smc_patterns.is_smc_combo && (
                            <span style={{ background: 'rgba(245, 158, 11, 0.2)', color: '#fbbf24', border: '1px solid rgba(245, 158, 11, 0.45)', padding: '1px 4px', borderRadius: 3, fontWeight: 800 }}>
                              {item.smc_patterns.combo_label}
                            </span>
                          )}
                          {item.smc_patterns.sweep && (
                            <span style={{ background: item.smc_patterns.sweep.side === 'BULL_SSL' ? 'rgba(16, 185, 129, 0.16)' : 'rgba(244, 63, 94, 0.16)', color: item.smc_patterns.sweep.side === 'BULL_SSL' ? '#34d399' : '#fb7185', padding: '1px 4px', borderRadius: 3, fontWeight: 700 }}>
                              {item.smc_patterns.sweep.label}
                            </span>
                          )}
                          {item.smc_patterns.ifvg && (
                            <span style={{ background: 'rgba(245, 158, 11, 0.15)', color: '#fcd34d', padding: '1px 4px', borderRadius: 3, fontWeight: 700 }}>
                              {item.smc_patterns.ifvg.label}
                            </span>
                          )}
                          {item.smc_patterns.fvg && (
                            <span style={{ background: item.smc_patterns.fvg.side === 'BULL' ? 'rgba(16, 185, 129, 0.14)' : 'rgba(244, 63, 94, 0.14)', color: item.smc_patterns.fvg.side === 'BULL' ? '#6ee7b7' : '#fda4af', padding: '1px 4px', borderRadius: 3, fontWeight: 700 }}>
                              {item.smc_patterns.fvg.label}
                            </span>
                          )}
                        </div>
                      )}
                      {(() => {
                        const rowCp = getActiveChartPatterns(item, patternTf);
                        if (!rowCp?.has_pattern || !(rowCp.patterns || []).length) return null;
                        const mtfTfs = item.active_pattern_tfs || [];
                        return (
                          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 3, marginTop: 3, fontFamily: 'monospace', fontSize: '0.59rem' }}>
                            {mtfTfs.length >= 2 && (
                              <span style={{ background: 'rgba(245, 158, 11, 0.18)', color: '#fcd34d', border: '1px solid rgba(245, 158, 11, 0.45)', padding: '1px 4px', borderRadius: 3, fontWeight: 800 }}>
                                🔥 MTF {mtfTfs.join('/')}
                              </span>
                            )}
                            {rowCp.patterns.slice(0, 2).map((cp, pi) => {
                              const brk = cp.status === 'BREAKING_OUT';
                              const tfTag = cp.timeframe || rowCp.timeframe || (patternTf === 'ALL' ? '5m' : patternTf);
                              return (
                                <span
                                  key={pi}
                                  title={cp.detail}
                                  style={{
                                    background: brk ? 'rgba(16, 185, 129, 0.2)' : 'rgba(34, 211, 238, 0.15)',
                                    color: brk ? '#34d399' : '#67e8f9',
                                    border: `1px solid ${brk ? 'rgba(16, 185, 129, 0.45)' : 'rgba(34, 211, 238, 0.4)'}`,
                                    padding: '1px 4px',
                                    borderRadius: 3,
                                    fontWeight: 800,
                                  }}
                                >
                                  {cp.icon} [{tfTag}] {cp.label} · BO ${cp.breakout_level} → T ${cp.measured_target}
                                </span>
                              );
                            })}
                          </div>
                        );
                      })()}
                      <div style={{ fontSize: '0.65rem', color: '#94a3b8', marginTop: 2 }}>VWAP Slope: {item.vwap_slope >= 0 ? '+' : ''}{item.vwap_slope?.toFixed(2)}%</div>
                    </td>
                    <td style={{ padding: '10px', fontFamily: 'monospace', fontSize: '0.71rem' }}>
                      <div>PMH: <strong style={{ color: '#06b6d4' }}>${(item.pmh || item.orb_pivot)?.toFixed(2)}</strong> · PML: <strong style={{ color: '#94a3b8' }}>${(item.pml || item.orb_low || item.orb_pivot)?.toFixed(2)}</strong></div>
                      <div style={{ fontSize: '0.63rem', color: '#67e8f9', fontWeight: 700 }}>{item.pm_status || 'Inside PM Range'}</div>
                    </td>
                    <td style={{ padding: '10px', fontFamily: 'monospace', fontSize: '0.71rem' }}>
                      <div>ORB: <strong style={{ color: '#ec4899' }}>${item.orb_pivot?.toFixed(2)}</strong> · VWAP: <strong style={{ color: '#fbbf24' }}>${(item.vwap || item.orb_pivot)?.toFixed(2)}</strong></div>
                      <div>POC: <strong style={{ color: '#38bdf8' }}>${item.hvn_proxy?.toFixed(2)}</strong> · PDH: <strong>${(item.pdh || item.orb_pivot)?.toFixed(2)}</strong></div>
                    </td>
                    <td style={{ padding: '10px', fontFamily: 'monospace', fontSize: '0.72rem' }}>
                      <div>RVOL: <strong style={{ color: '#10b981' }}>{item.vol_multiplier?.toFixed(2)}x</strong></div>
                      <div>C/P: <strong style={{ color: '#a855f7' }}>{item.call_put_ratio?.toFixed(2)}x</strong> ({item.call_vol_pct || 68}% Calls)</div>
                      {item.options_flow?.has_real_flow && (
                        <div style={{ fontSize: '0.62rem', color: item.options_flow.side === 'BEAR' ? '#fb7185' : '#c084fc', marginTop: 2 }}>
                          {item.options_flow.tag} · {(item.options_flow.total_vol || 0).toLocaleString()} ({item.options_flow.vol_ratio}x)
                          {item.options_flow.wall_trigger_label ? ` · ${item.options_flow.wall_trigger_label}` : ''}
                        </div>
                      )}
                      {item.options_flow?.level_setup_badge && (
                        <div style={{ fontSize: '0.6rem', color: item.options_flow.level_setup_dir === 'BEAR' ? '#fda4af' : '#34d399', fontWeight: 700, marginTop: 2 }}>
                          {item.options_flow.level_setup_badge}
                        </div>
                      )}
                    </td>
                    <td style={{ padding: '10px', fontFamily: 'monospace', fontSize: '0.72rem' }}>
                      <div>RS <strong style={{ color: '#38bdf8' }}>{item.rs_rating || 84}</strong> {item.is_blue_dot ? '🔵' : ''}</div>
                      <div style={{ color: (item.alpha_30d_pct || 0) >= 0 ? '#10b981' : '#f43f5e' }}>
                        30D α: {(item.alpha_30d_pct || 0) >= 0 ? '+' : ''}{item.alpha_30d_pct || 0}%
                      </div>
                    </td>
                    <td style={{ padding: '10px', fontFamily: 'monospace', fontSize: '0.71rem' }}>
                      <div style={{ color: '#f43f5e' }}>SL: ${tp.stop_loss || (item.current_price * 0.985).toFixed(2)}</div>
                      <div style={{ color: '#10b981' }}>T1: ${tp.scalp_target_1} → T2: ${tp.runner_target_2}</div>
                    </td>
                    <td style={{ padding: '10px 14px' }}>
                      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4, alignItems: 'center' }}>
                        {(item.confluence_engines || ['Intraday Radar']).slice(0, 3).map((e, idx) => (
                          <span key={idx} style={{ background: 'rgba(56,189,248,0.14)', color: '#7dd3fc', padding: '1px 6px', borderRadius: 4, fontSize: '0.62rem', fontWeight: 700 }}>
                            {e}
                          </span>
                        ))}
                        <button
                          type="button"
                          data-testid={`table-jump-chart-${item.ticker}`}
                          onClick={(e) => {
                            e.stopPropagation();
                            openRadarChart(item);
                          }}
                          title="Open Interactive Pattern Chart"
                          style={{
                            padding: '2px 6px',
                            borderRadius: 5,
                            border: '1px solid rgba(245, 158, 11, 0.48)',
                            background: 'rgba(245, 158, 11, 0.14)',
                            color: '#fcd34d',
                            fontSize: '0.62rem',
                            fontWeight: 800,
                            cursor: 'pointer'
                          }}
                        >
                          📈 Chart
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : (
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fill, minmax(395px, 1fr))',
            gap: '16px'
          }}
        >
          {filteredResults.map((item) => {
            const tp = item.trade_plan || {};
            const isShort = (item.direction || tp.direction) === 'SHORT';
            const micro = item.microstructure || {};
            const sz = computePositionSizing(item);
            const cardFlashCls = getCardFlashClass(item);
            return (
              <div
                key={item.ticker}
                className={cardFlashCls}
                onClick={() => onTickerClick && onTickerClick(item.ticker)}
                style={{
                  background: isShort
                    ? 'linear-gradient(180deg, rgba(28, 13, 24, 0.95), rgba(9, 14, 28, 0.98))'
                    : 'linear-gradient(180deg, rgba(15, 23, 42, 0.95), rgba(9, 14, 28, 0.98))',
                  border:
                    item.pivot_flash_tier === 'BREAKING_NOW'
                      ? '1px solid rgba(16, 185, 129, 0.75)'
                      : item.pivot_flash_tier === 'IMMINENT_COIL'
                      ? '1px solid rgba(245, 158, 11, 0.72)'
                      : isShort
                      ? '1px solid rgba(244, 63, 94, 0.48)'
                      : (item.tape_speed_score || 0) >= 90
                      ? '1px solid rgba(236, 72, 153, 0.55)'
                      : '1px solid rgba(51, 65, 85, 0.65)',
                  borderRadius: '14px',
                  padding: '16px',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: '11px',
                  cursor: 'pointer',
                  boxShadow: '0 8px 24px rgba(0, 0, 0, 0.35)'
                }}
              >
                {/* Card Header */}
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
                  <div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                      <span style={{ fontSize: '1.3rem', fontWeight: 900, color: '#f8fafc', fontFamily: 'monospace' }}>
                        ${item.ticker}
                      </span>
                      <span
                        data-testid="card-direction-badge"
                        style={{
                          padding: '2px 6px',
                          borderRadius: 5,
                          fontSize: '0.63rem',
                          fontWeight: 900,
                          fontFamily: 'monospace',
                          background: isShort ? 'rgba(244, 63, 94, 0.22)' : 'rgba(16, 185, 129, 0.20)',
                          color: isShort ? '#fda4af' : '#6ee7b7',
                          border: `1px solid ${isShort ? 'rgba(244, 63, 94, 0.55)' : 'rgba(16, 185, 129, 0.5)'}`,
                        }}
                      >
                        {isShort ? '🔴 SHORT' : '🟢 LONG'}
                      </span>
                      <span style={{ ...getGradeStyle(item.setup_grade || 'A+'), fontSize: '0.68rem', fontWeight: 800, padding: '2px 7px', borderRadius: 5 }}>
                        {item.setup_grade || 'A+'} • {item.tape_speed_score || 88}/100
                      </span>
                      {item.is_near_pivot && item.pivot_flash_label && (
                        <span
                          className={item.pivot_flash_tier === 'BREAKING_NOW' ? 'pivot-pill-flash-breaking' : item.pivot_flash_tier === 'IMMINENT_COIL' ? 'pivot-pill-flash-imminent' : ''}
                          style={{ ...getFlashBadgeStyle(item.pivot_flash_tier), fontSize: '0.63rem', fontWeight: 900, padding: '2px 7px', borderRadius: 5, fontFamily: 'monospace' }}
                        >
                          {item.pivot_flash_label}
                        </span>
                      )}
                      {item.is_blue_dot && (
                        <span style={{ background: 'rgba(59,130,246,0.2)', color: '#60a5fa', border: '1px solid rgba(59,130,246,0.45)', fontSize: '0.64rem', fontWeight: 800, padding: '2px 6px', borderRadius: 5 }}>
                          🔵 RS {item.rs_rating || 88}
                        </span>
                      )}
                      {item.pm_status && (
                        <span style={{ background: 'rgba(6,182,212,0.16)', color: '#67e8f9', border: '1px solid rgba(6,182,212,0.4)', fontSize: '0.62rem', fontWeight: 800, padding: '2px 6px', borderRadius: 5 }}>
                          {item.pm_status}
                        </span>
                      )}
                    </div>
                    <div style={{ fontSize: '0.72rem', color: '#94a3b8', marginTop: 2 }}>
                      {item.name || item.ticker} • <span style={{ color: '#64748b' }}>{item.sector || 'Equities'}</span>
                    </div>
                    {item.market_cap_b != null && (
                      <div style={{ fontSize: '0.65rem', color: '#7dd3fc', fontFamily: 'monospace', fontWeight: 700, marginTop: 2 }}>
                        Cap ${item.market_cap_b?.toFixed(1)}B • Vol {item.avg_vol_20_m?.toFixed(2) || '—'}M (${Math.round(item.dollar_vol_m || 0)}M/d)
                      </div>
                    )}
                  </div>

                  <div style={{ textAlign: 'right', fontFamily: 'monospace' }}>
                    <div
                      style={{
                        fontSize: '1.18rem',
                        fontWeight: 800,
                        color:
                          priceFlashMap[item.ticker] === 'up'
                            ? '#34d399'
                            : priceFlashMap[item.ticker] === 'dn'
                            ? '#fb7185'
                            : '#f8fafc',
                        background:
                          priceFlashMap[item.ticker] === 'up'
                            ? 'rgba(16, 185, 129, 0.16)'
                            : priceFlashMap[item.ticker] === 'dn'
                            ? 'rgba(244, 63, 94, 0.16)'
                            : 'transparent',
                        borderRadius: '6px',
                        padding: priceFlashMap[item.ticker] ? '0 5px' : undefined,
                        transition: 'all 0.2s ease',
                      }}
                    >
                      ${item.current_price?.toFixed(2)}
                    </div>
                    <div
                      style={{
                        fontSize: '0.75rem',
                        fontWeight: 700,
                        color: (item.day_change_pct || 0) >= 0 ? '#10b981' : '#f43f5e'
                      }}
                    >
                      {(item.day_change_pct || 0) >= 0 ? '+' : ''}
                      {(item.day_change_pct || 0).toFixed(2)}%
                    </div>
                  </div>
                </div>

                {/* Playbook & Tape Banner */}
                <div
                  style={{
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center',
                    padding: '6px 10px',
                    borderRadius: '8px',
                    background: 'rgba(236, 72, 153, 0.14)',
                    border: '1px solid rgba(236, 72, 153, 0.35)',
                    fontSize: '0.72rem'
                  }}
                >
                  <span style={{ fontWeight: 800, color: '#f9a8d4' }}>
                    {item.playbook_label || '🔥 15m ORB Breakout Ignition'}
                  </span>
                  <span style={{ fontFamily: 'monospace', fontSize: '0.66rem', color: '#10b981', fontWeight: 700 }}>
                    TOD {((item.tod_rvol || item.vol_multiplier) ?? 1).toFixed(2)}x · RS {(item.intra_rs_vs_spy || 0) >= 0 ? '+' : ''}{item.intra_rs_vs_spy ?? 0}%
                  </span>
                </div>

                {/* Phase 2: Microstructure Alignment, Iceberg Proximity, OTF Control & NBBO Spread Strip */}
                {(micro.has_context || item.sector_etf) && (
                  <div
                    data-testid="intraday-micro-strip"
                    style={{
                      display: 'flex',
                      flexWrap: 'wrap',
                      alignItems: 'center',
                      gap: '5px',
                      padding: '5px 8px',
                      borderRadius: '7px',
                      background: micro.alignment_tier === 'CONFLICT'
                        ? 'rgba(245, 158, 11, 0.10)'
                        : micro.alignment_tier === 'FULL_ALIGNED'
                        ? 'rgba(34, 211, 238, 0.10)'
                        : 'rgba(15, 23, 42, 0.72)',
                      border: `1px solid ${
                        micro.alignment_tier === 'CONFLICT'
                          ? 'rgba(245, 158, 11, 0.45)'
                          : micro.alignment_tier === 'FULL_ALIGNED'
                          ? 'rgba(34, 211, 238, 0.45)'
                          : 'rgba(51, 65, 85, 0.55)'
                      }`,
                      fontFamily: 'monospace',
                      fontSize: '0.60rem',
                    }}
                  >
                    <span style={{ fontWeight: 900, color: micro.alignment_tier === 'FULL_ALIGNED' ? '#67e8f9' : micro.alignment_tier === 'CONFIRMED' ? '#34d399' : micro.alignment_tier === 'CONFLICT' ? '#fbbf24' : '#94a3b8' }}>
                      {micro.alignment_badge || '⚖️ MIXED'}
                    </span>
                    {micro.cvd_slope && (
                      <span style={{ color: micro.cvd_slope === 'UP' ? '#34d399' : '#fb7185' }}>
                        CVD {micro.cvd_slope} ({micro.net_delta_pct >= 0 ? '+' : ''}{micro.net_delta_pct}%)
                      </span>
                    )}
                    {micro.otf_short && (
                      <span style={{ color: micro.otf_control === 'OTF_BUYERS' ? '#6ee7b7' : micro.otf_control === 'OTF_SELLERS' ? '#fda4af' : '#cbd5e1', fontWeight: 800 }}>
                        · {micro.otf_short}
                      </span>
                    )}
                    {micro.iceberg_badge && (
                      <span style={{ color: '#22d3ee', fontWeight: 800 }}>· {micro.iceberg_badge}</span>
                    )}
                    {micro.spread_pct != null && (
                      <span style={{ color: micro.spread_grade === 'WIDE' ? '#fbbf24' : '#94a3b8', marginLeft: 'auto' }}>
                        Spr {micro.spread_pct.toFixed(2)}%
                      </span>
                    )}
                    {micro.guardrail_warning && (
                      <div style={{ width: '100%', color: '#fcd34d', fontWeight: 800, marginTop: 1 }}>
                        ⚠ {micro.guardrail_warning}
                      </div>
                    )}
                  </div>
                )}

                {/* Real Institutional Options Flow, Dealer Walls & IVR Strip */}
                {item.options_flow?.has_real_flow && (
                  <div
                    data-testid="intraday-options-flow-strip"
                    style={{
                      display: 'flex',
                      flexWrap: 'wrap',
                      alignItems: 'center',
                      gap: '5px',
                      padding: '5px 8px',
                      borderRadius: '7px',
                      background:
                        item.options_flow.side === 'BEAR'
                          ? 'rgba(244, 63, 94, 0.10)'
                          : 'rgba(168, 85, 247, 0.11)',
                      border: `1px solid ${
                        item.options_flow.side === 'BEAR'
                          ? 'rgba(244, 63, 94, 0.38)'
                          : 'rgba(168, 85, 247, 0.38)'
                      }`,
                      fontFamily: 'monospace',
                      fontSize: '0.61rem',
                    }}
                  >
                    <span
                      style={{
                        fontWeight: 900,
                        color:
                          item.options_flow.side === 'BEAR'
                            ? '#fda4af'
                            : item.options_flow.side === 'BULL'
                            ? '#d8b4fe'
                            : '#7dd3fc',
                      }}
                    >
                      {item.options_flow.tag}
                    </span>
                    {item.options_flow.live_rth_synced && (
                      <span
                        style={{
                          padding: '1px 4px',
                          borderRadius: '3px',
                          background: 'rgba(16, 185, 129, 0.2)',
                          color: '#34d399',
                          fontWeight: 900,
                          fontSize: '0.56rem',
                        }}
                      >
                        LIVE
                      </span>
                    )}
                    <span style={{ color: '#e2e8f0' }}>
                      Vol <strong>{(item.options_flow.total_vol || 0).toLocaleString()}</strong> ({item.options_flow.vol_ratio}x)
                    </span>
                    <span style={{ color: (item.options_flow.call_vol_pct || 50) >= 60 ? '#34d399' : (item.options_flow.call_vol_pct || 50) <= 40 ? '#fb7185' : '#cbd5e1' }}>
                      C {item.options_flow.call_vol_pct}%
                    </span>
                    <span style={{ color: '#fbbf24' }}>
                      Flow {item.options_flow.flow_impact_score}
                    </span>
                    <span style={{ color: item.options_flow.net_gex_m < 0 ? '#fda4af' : '#7dd3fc' }}>
                      GEX {item.options_flow.net_gex_m >= 0 ? '+' : ''}{item.options_flow.net_gex_m}M
                    </span>
                    {item.options_flow.iv_rank_52w != null && (
                      <span style={{ color: '#94a3b8' }}>IVR {item.options_flow.iv_rank_52w}%</span>
                    )}
                    {item.options_flow.wall_trigger_label && (
                      <span
                        style={{
                          padding: '1px 5px',
                          borderRadius: '4px',
                          background: 'rgba(34, 211, 238, 0.16)',
                          color: '#67e8f9',
                          border: '1px solid rgba(34, 211, 238, 0.42)',
                          fontWeight: 800,
                        }}
                      >
                        🧱 {item.options_flow.wall_trigger_label}
                      </span>
                    )}
                    {item.options_flow.level_setup_badge && (
                      <span
                        data-testid="unusual-flow-level-badge"
                        style={{
                          padding: '1px 6px',
                          borderRadius: '4px',
                          background: item.options_flow.level_setup_type === 'BREAKOUT'
                            ? (item.options_flow.level_setup_dir === 'BULL' ? 'rgba(16, 185, 129, 0.22)' : 'rgba(244, 63, 94, 0.22)')
                            : 'rgba(245, 158, 11, 0.20)',
                          color: item.options_flow.level_setup_type === 'BREAKOUT'
                            ? (item.options_flow.level_setup_dir === 'BULL' ? '#34d399' : '#fb7185')
                            : '#fcd34d',
                          border: `1px solid ${
                            item.options_flow.level_setup_type === 'BREAKOUT'
                              ? (item.options_flow.level_setup_dir === 'BULL' ? 'rgba(16, 185, 129, 0.55)' : 'rgba(244, 63, 94, 0.55)')
                              : 'rgba(245, 158, 11, 0.55)'
                          }`,
                          fontWeight: 900,
                        }}
                      >
                        {item.options_flow.level_setup_badge}
                      </span>
                    )}
                    {item.options_flow.top_contract_label && (
                      <span
                        data-testid="unusual-contract-pill"
                        style={{
                          padding: '1px 5px',
                          borderRadius: '4px',
                          background: 'rgba(244, 114, 182, 0.14)',
                          color: '#f9a8d4',
                          border: '1px solid rgba(244, 114, 182, 0.4)',
                          fontWeight: 700,
                        }}
                      >
                        {item.options_flow.top_contract_label}
                      </span>
                    )}
                  </div>
                )}

                {/* 5m SMC Structure Strip (Liquidity Sweep, FVG & IFVG Zones) */}
                {item.smc_patterns && (item.smc_patterns.has_sweep || item.smc_patterns.has_fvg || item.smc_patterns.has_ifvg) && (
                  <div
                    data-testid="smc-pattern-strip"
                    style={{
                      display: 'flex',
                      flexWrap: 'wrap',
                      gap: '4px',
                      fontFamily: 'monospace',
                      fontSize: '0.61rem',
                    }}
                  >
                    {item.smc_patterns.is_smc_combo && (
                      <span style={{ background: 'rgba(245, 158, 11, 0.2)', color: '#fbbf24', border: '1px solid rgba(245, 158, 11, 0.5)', padding: '2px 6px', borderRadius: 5, fontWeight: 800 }}>
                        {item.smc_patterns.combo_label}
                      </span>
                    )}
                    {item.smc_patterns.sweep && (
                      <span style={{ background: item.smc_patterns.sweep.side === 'BULL_SSL' ? 'rgba(16, 185, 129, 0.14)' : 'rgba(244, 63, 94, 0.14)', color: item.smc_patterns.sweep.side === 'BULL_SSL' ? '#34d399' : '#fb7185', border: `1px solid ${item.smc_patterns.sweep.side === 'BULL_SSL' ? 'rgba(16,185,129,0.4)' : 'rgba(244,63,94,0.4)'}`, padding: '2px 6px', borderRadius: 5, fontWeight: 700 }}>
                        {item.smc_patterns.sweep.label}
                      </span>
                    )}
                    {item.smc_patterns.ifvg && (
                      <span style={{ background: 'rgba(245, 158, 11, 0.14)', color: '#fcd34d', border: '1px solid rgba(245, 158, 11, 0.42)', padding: '2px 6px', borderRadius: 5, fontWeight: 700 }}>
                        {item.smc_patterns.ifvg.label}
                      </span>
                    )}
                    {item.smc_patterns.fvg && (
                      <span style={{ background: item.smc_patterns.fvg.side === 'BULL' ? 'rgba(16, 185, 129, 0.12)' : 'rgba(244, 63, 94, 0.12)', color: item.smc_patterns.fvg.side === 'BULL' ? '#6ee7b7' : '#fda4af', border: `1px solid ${item.smc_patterns.fvg.side === 'BULL' ? 'rgba(16,185,129,0.35)' : 'rgba(244,63,94,0.35)'}`, padding: '2px 6px', borderRadius: 5, fontWeight: 700 }}>
                        {item.smc_patterns.fvg.label}
                      </span>
                    )}
                  </div>
                )}

                {/* Multi-TF Intraday Chart Pattern Breakout Strip (Triangles, Wedges, Flags, Cups, Boxes) */}
                {(() => {
                  const cardCp = getActiveChartPatterns(item, patternTf);
                  const mtfTfs = item.active_pattern_tfs || [];
                  if (!cardCp?.has_pattern || !(cardCp.patterns || []).length) {
                    if (mtfTfs.length === 0) return null;
                    return (
                      <div
                        data-testid="chart-pattern-strip"
                        style={{ display: 'flex', flexWrap: 'wrap', gap: '4px', fontFamily: 'monospace', fontSize: '0.6rem' }}
                      >
                        <span style={{ background: 'rgba(148, 163, 184, 0.12)', color: '#94a3b8', border: '1px solid rgba(148, 163, 184, 0.3)', padding: '2px 6px', borderRadius: 5, fontWeight: 700 }}>
                          📐 Active Patterns on: {mtfTfs.join(' · ')}
                        </span>
                      </div>
                    );
                  }
                  return (
                    <div
                      data-testid="chart-pattern-strip"
                      style={{
                        display: 'flex',
                        flexWrap: 'wrap',
                        gap: '4px',
                        fontFamily: 'monospace',
                        fontSize: '0.61rem',
                      }}
                    >
                      {mtfTfs.length >= 2 && (
                        <span style={{ background: 'rgba(245, 158, 11, 0.18)', color: '#fcd34d', border: '1px solid rgba(245, 158, 11, 0.48)', padding: '2px 6px', borderRadius: 5, fontWeight: 800 }}>
                          🔥 MTF ({mtfTfs.join(' · ')})
                        </span>
                      )}
                      {cardCp.patterns.slice(0, 2).map((cp, pi) => {
                        const brk = cp.status === 'BREAKING_OUT';
                        const tfTag = cp.timeframe || cardCp.timeframe || (patternTf === 'ALL' ? '5m' : patternTf);
                        return (
                          <span
                            key={pi}
                            title={cp.detail}
                            style={{
                              background: brk ? 'rgba(16, 185, 129, 0.2)' : 'rgba(34, 211, 238, 0.14)',
                              color: brk ? '#34d399' : '#67e8f9',
                              border: `1px solid ${brk ? 'rgba(16, 185, 129, 0.52)' : 'rgba(34, 211, 238, 0.42)'}`,
                              padding: '2px 6px',
                              borderRadius: 5,
                              fontWeight: 800,
                            }}
                          >
                            {cp.icon} [{tfTag}] {cp.label} ({brk ? 'BREAKING' : 'COIL'}) · BO ${cp.breakout_level} · T ${cp.measured_target} · {cp.vol_expansion}x
                          </span>
                        );
                      })}
                    </div>
                  );
                })()}

                {/* Sparkline(s): Intraday Session + VWAP + ORB and/or 30D Price + RS Line */}
                {(chartMode === 'intraday' || chartMode === 'dual') && (
                  <IntradaySessionSparkline intradaySpark={getPatternSparkline(item, patternTf)} height={68} />
                )}
                {(chartMode === '30d' || chartMode === 'dual') && item.sparkline_30d && (
                  <MultiDayContextSparkline sparkline30d={item.sparkline_30d} isBlueDot={item.is_blue_dot} height={64} />
                )}

                {/* Structural Key Levels Matrix (Premarket PMH/PML, 15m ORB, VWAP, POC, PDH, 30D Alpha) */}
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: '6px', fontSize: '0.68rem', fontFamily: 'monospace' }}>
                  <div style={{ background: 'rgba(6, 182, 212, 0.1)', padding: '6px 8px', borderRadius: 6, border: '1px solid rgba(6, 182, 212, 0.4)' }}>
                    <div style={{ fontSize: '0.56rem', color: '#67e8f9', fontWeight: 800 }}>ONH/PMH · ONL/PML (23/5)</div>
                    <div style={{ fontWeight: 800, color: '#06b6d4' }}>
                      ${(item.pmh || item.orb_pivot)?.toFixed(2)} / ${(item.pml || item.orb_low || item.orb_pivot)?.toFixed(2)}
                    </div>
                  </div>
                  <div style={{ background: 'rgba(15, 23, 42, 0.85)', padding: '6px 8px', borderRadius: 6, border: '1px solid rgba(51, 65, 85, 0.45)' }}>
                    <div style={{ fontSize: '0.56rem', color: '#94a3b8' }}>15M ORB PIVOT</div>
                    <div style={{ fontWeight: 800, color: '#ec4899' }}>${item.orb_pivot?.toFixed(2)}</div>
                  </div>
                  <div style={{ background: 'rgba(15, 23, 42, 0.85)', padding: '6px 8px', borderRadius: 6, border: '1px solid rgba(51, 65, 85, 0.45)' }}>
                    <div style={{ fontSize: '0.56rem', color: '#94a3b8' }}>ANCHORED VWAP</div>
                    <div style={{ fontWeight: 800, color: '#fbbf24' }}>
                      ${(item.vwap || item.orb_pivot)?.toFixed(2)} ({item.vwap_slope >= 0 ? '+' : ''}{item.vwap_slope?.toFixed(2)}%)
                    </div>
                  </div>
                  <div style={{ background: 'rgba(15, 23, 42, 0.85)', padding: '6px 8px', borderRadius: 6, border: '1px solid rgba(51, 65, 85, 0.45)' }}>
                    <div style={{ fontSize: '0.56rem', color: '#94a3b8' }}>PDH / POC (HVN)</div>
                    <div style={{ fontWeight: 700, color: '#e2e8f0' }}>
                      ${(item.pdh || item.orb_pivot)?.toFixed(1)} / <span style={{ color: '#38bdf8' }}>${item.hvn_proxy?.toFixed(1)}</span>
                    </div>
                  </div>
                  <div style={{ background: 'rgba(15, 23, 42, 0.85)', padding: '6px 8px', borderRadius: 6, border: '1px solid rgba(51, 65, 85, 0.45)' }}>
                    <div style={{ fontSize: '0.56rem', color: '#94a3b8' }}>30D ALPHA VS SPY</div>
                    <div style={{ fontWeight: 800, color: (item.alpha_30d_pct || 0) >= 0 ? '#10b981' : '#f43f5e' }}>
                      {(item.alpha_30d_pct || 0) >= 0 ? '+' : ''}{item.alpha_30d_pct ?? 0}% (U/D {item.ud_vol_ratio_30d || 1.2}x)
                    </div>
                  </div>
                  <div style={{ background: 'rgba(15, 23, 42, 0.85)', padding: '6px 8px', borderRadius: 6, border: '1px solid rgba(51, 65, 85, 0.45)' }}>
                    <div style={{ fontSize: '0.56rem', color: '#94a3b8' }}>CALL FLOW / 10Y WIN</div>
                    <div style={{ fontWeight: 800, color: '#a855f7' }}>
                      {item.call_vol_pct || 68}% Calls • {item.cur_month_win || 65}%
                    </div>
                  </div>
                </div>

                {/* Multi-Engine Confluence Pills */}
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 5 }}>
                  {(item.confluence_engines || ['Intraday Radar']).map((eng, i) => (
                    <span
                      key={i}
                      style={{
                        background: 'rgba(56, 189, 248, 0.12)',
                        color: '#7dd3fc',
                        border: '1px solid rgba(56, 189, 248, 0.3)',
                        borderRadius: '999px',
                        padding: '1px 7px',
                        fontSize: '0.62rem',
                        fontWeight: 700
                      }}
                    >
                      {eng}
                    </span>
                  ))}
                </div>

                {/* Day-Trade / Scalp-to-Swing Execution Ticket */}
                <div
                  style={{
                    background: 'rgba(2, 6, 23, 0.8)',
                    border: '1px solid rgba(16, 185, 129, 0.35)',
                    borderRadius: '10px',
                    padding: '9px 11px',
                    marginTop: 'auto'
                  }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 5 }}>
                    <span style={{ fontSize: '0.61rem', fontWeight: 800, color: isShort ? '#fb7185' : '#10b981', letterSpacing: '0.05em' }}>
                      🎯 {isShort ? 'SHORT' : 'LONG'} BRACKET ({tp.reward_risk || 3.2}:1 R/R)
                    </span>
                    <span style={{ fontSize: '0.61rem', color: '#7dd3fc', fontFamily: 'monospace', fontWeight: 800 }}>
                      Size: {sz.shares} shs (${sz.positionUsd.toLocaleString()}) · CLV {Math.round((item.clv || 0.75) * 100)}%
                    </span>
                  </div>

                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 6, fontFamily: 'monospace', fontSize: '0.72rem' }}>
                    <div>
                      <div style={{ fontSize: '0.55rem', color: '#64748b' }}>TRIGGER</div>
                      <div style={{ fontWeight: 800, color: '#38bdf8' }}>${tp.entry_trigger || item.current_price?.toFixed(2)}</div>
                    </div>
                    <div>
                      <div style={{ fontSize: '0.55rem', color: '#64748b' }}>{isShort ? 'HARD STOP (+)' : 'VWAP/ORB STOP'}</div>
                      <div style={{ fontWeight: 800, color: '#f43f5e' }}>${tp.stop_loss || (isShort ? (item.current_price * 1.015).toFixed(2) : (item.current_price * 0.985).toFixed(2))}</div>
                    </div>
                    <div>
                      <div style={{ fontSize: '0.55rem', color: '#64748b' }}>SCALP T1 (1.8R)</div>
                      <div style={{ fontWeight: 800, color: '#10b981' }}>${tp.scalp_target_1 || (isShort ? (item.current_price * 0.98).toFixed(2) : (item.current_price * 1.02).toFixed(2))}</div>
                    </div>
                    <div>
                      <div style={{ fontSize: '0.55rem', color: '#64748b' }}>RUNNER T2 (3.2R)</div>
                      <div style={{ fontWeight: 800, color: '#fbbf24' }}>${tp.runner_target_2 || (isShort ? (item.current_price * 0.96).toFixed(2) : (item.current_price * 1.04).toFixed(2))}</div>
                    </div>
                  </div>

                  <div style={{ display: 'flex', gap: 6, marginTop: 8, flexWrap: 'wrap' }}>
                    <button
                      onClick={(e) => handleCopyTicket(e, item)}
                      style={{
                        flex: 1,
                        minWidth: '130px',
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'center',
                        gap: 5,
                        padding: '5px 8px',
                        borderRadius: 6,
                        border: '1px solid rgba(236, 72, 153, 0.45)',
                        background: 'rgba(236, 72, 153, 0.14)',
                        color: '#f9a8d4',
                        fontSize: '0.67rem',
                        fontWeight: 700,
                        cursor: 'pointer'
                      }}
                    >
                      {copiedTicker === item.ticker ? <Check size={12} /> : <Copy size={12} />}
                      {copiedTicker === item.ticker ? 'Ticket Copied!' : 'Copy Ticket'}
                    </button>

                    <button
                      type="button"
                      data-testid={`jump-chart-${item.ticker}`}
                      onClick={(e) => {
                        e.stopPropagation();
                        openRadarChart(item);
                      }}
                      title="Open Interactive Pattern Chart (Bull/Bear FVG, IFVG, Sweeps, Cup & Handle, Flags, Levels)"
                      style={{
                        padding: '5px 8px',
                        borderRadius: 6,
                        border: '1px solid rgba(245, 158, 11, 0.48)',
                        background: 'rgba(245, 158, 11, 0.14)',
                        color: '#fcd34d',
                        fontSize: '0.66rem',
                        fontWeight: 800,
                        cursor: 'pointer'
                      }}
                    >
                      📈 Chart
                    </button>

                    {onInspectFootprint && (
                      <button
                        type="button"
                        data-testid={`jump-fp-${item.ticker}`}
                        onClick={(e) => {
                          e.stopPropagation();
                          onInspectFootprint(item.ticker);
                        }}
                        title="Open Footprint & Iceberg Order-Flow Workbench"
                        style={{
                          padding: '5px 8px',
                          borderRadius: 6,
                          border: '1px solid rgba(34, 211, 238, 0.42)',
                          background: 'rgba(34, 211, 238, 0.12)',
                          color: '#67e8f9',
                          fontSize: '0.66rem',
                          fontWeight: 800,
                          cursor: 'pointer'
                        }}
                      >
                        👣 FP
                      </button>
                    )}

                    {onInspectMarketProfile && (
                      <button
                        type="button"
                        data-testid={`jump-mp-${item.ticker}`}
                        onClick={(e) => {
                          e.stopPropagation();
                          onInspectMarketProfile(item.ticker);
                        }}
                        title="Open Market Profile 30m TPO & OTF Control Workbench"
                        style={{
                          padding: '5px 8px',
                          borderRadius: 6,
                          border: '1px solid rgba(16, 185, 129, 0.42)',
                          background: 'rgba(16, 185, 129, 0.12)',
                          color: '#6ee7b7',
                          fontSize: '0.66rem',
                          fontWeight: 800,
                          cursor: 'pointer'
                        }}
                      >
                        📊 MP
                      </button>
                    )}

                    {onInspectGex && (
                      <button
                        type="button"
                        data-testid={`jump-gex-${item.ticker}`}
                        onClick={(e) => {
                          e.stopPropagation();
                          onInspectGex(item.ticker);
                        }}
                        title="Open Live GEX Profiler & Dealer Walls"
                        style={{
                          padding: '5px 8px',
                          borderRadius: 6,
                          border: '1px solid rgba(168, 85, 247, 0.45)',
                          background: 'rgba(168, 85, 247, 0.12)',
                          color: '#d8b4fe',
                          fontSize: '0.66rem',
                          fontWeight: 800,
                          cursor: 'pointer'
                        }}
                      >
                        ⚡ GEX
                      </button>
                    )}

                    {onOpenFundamentals && (
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          onOpenFundamentals(item.ticker);
                        }}
                        style={{
                          padding: '5px 8px',
                          borderRadius: 6,
                          border: '1px solid rgba(56, 189, 248, 0.4)',
                          background: 'rgba(56, 189, 248, 0.12)',
                          color: '#7dd3fc',
                          fontSize: '0.66rem',
                          fontWeight: 700,
                          cursor: 'pointer'
                        }}
                      >
                        Fund
                      </button>
                    )}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {chartModalTarget && (
        <IntradayRadarChartModal
          ticker={chartModalTarget.ticker}
          initialTf={chartModalTarget.initialTf}
          seedItem={chartModalTarget.item}
          tickersList={filteredResults}
          onSelectTicker={(nextItem) =>
            setChartModalTarget((prev) => ({
              ticker: nextItem.ticker,
              initialTf: prev?.initialTf || '5m',
              item: nextItem,
            }))
          }
          onClose={() => setChartModalTarget(null)}
          onInspectFootprint={onInspectFootprint}
          onInspectMarketProfile={onInspectMarketProfile}
          onInspectGex={onInspectGex}
        />
      )}
    </div>
  );
}
