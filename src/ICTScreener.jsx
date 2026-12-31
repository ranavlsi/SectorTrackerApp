import React, { useState, useEffect, useMemo, useRef, useCallback } from 'react';
import { createPortal } from 'react-dom';
import {
  Crosshair, TrendingUp, TrendingDown, Search, RefreshCw, Activity,
  BarChart2, Info, X, Copy, Check, Maximize2, Minimize2, ZoomIn, ZoomOut,
  RotateCcw, ShieldCheck, ShieldAlert, LayoutGrid, Table as TableIcon, Zap, Layers,
  ChevronLeft, ChevronRight, ChevronUp, ChevronDown
} from 'lucide-react';
import TerminalInfoGuide, { ICT_GUIDE_TABS } from './TerminalInfoGuide';
import './ICTScreener.css';

/* ── Formatting & Micro-Components ── */
const fmtPx = (v) => {
  const n = Number(v);
  return Number.isFinite(n) ? n.toFixed(2) : '—';
};

const fmtSignedPct = (v, digits = 2) => {
  const n = Number(v);
  if (!Number.isFinite(n)) return '—';
  return `${n >= 0 ? '+' : ''}${n.toFixed(digits)}%`;
};

const fmtCountdown = (mins) => {
  const m = Math.max(0, Math.round(Number(mins) || 0));
  if (m >= 1440) {
    const d = Math.floor(m / 1440);
    const h = Math.floor((m % 1440) / 60);
    return `${d}d ${h}h`;
  }
  if (m >= 60) {
    const h = Math.floor(m / 60);
    const rm = m % 60;
    return `${h}h ${rm}m`;
  }
  return `${m}m`;
};

function DealingRangeBar({ pct = 50, direction = 'LONG', compact = false }) {
  const clamped = Math.max(0, Math.min(100, Number(pct) || 50));
  const isLong = direction !== 'SHORT';
  // Highlight favorable OTE pocket (Long: 21.4%–38.2% of range; Short: 61.8%–78.6%)
  const oteLeft = isLong ? 21.4 : 61.8;
  const oteWidth = 16.8;
  return (
    <div className={`ict-dr-wrap ${compact ? 'compact' : ''}`} title={`Dealing Range Position: ${clamped.toFixed(1)}% (0%=Low, 50%=EQ, 100%=High)`}>
      {!compact && (
        <div className="ict-dr-labels">
          <span style={{ color: '#34d399' }}>DISC 0%</span>
          <span style={{ color: '#fbbf24' }}>EQ 50%</span>
          <span style={{ color: '#fb7185' }}>PREM 100%</span>
        </div>
      )}
      <div className="ict-dr-track">
        <div
          className="ict-dr-ote"
          style={{ left: `${oteLeft}%`, width: `${oteWidth}%` }}
          title={isLong ? 'Bull OTE Pocket (62–79% retrace)' : 'Bear OTE Pocket (62–79% retrace)'}
        />
        <div className="ict-dr-eq" />
        <div
          className="ict-dr-dot"
          style={{ left: `${clamped}%`, borderColor: isLong ? '#34d399' : '#fb7185' }}
        />
      </div>
    </div>
  );
}

function KillzoneTimelineBar({ killzone }) {
  if (!killzone || !Array.isArray(killzone.timeline) || !killzone.timeline.length) return null;
  const isLiveHighlight = Boolean(killzone.is_macro_window || killzone.is_silver_bullet_window);
  return (
    <div className="ict-kz-bar" data-testid="ict-killzone-timeline">
      <div className="ict-kz-segments">
        {killzone.timeline.map((seg) => (
          <div
            key={seg.id}
            className={`ict-kz-seg ${seg.active ? 'active' : ''} ${seg.id.includes('_SB') ? 'is-sb' : ''}`}
            title={`${seg.short} (${seg.range} ET)`}
          >
            <span className="ict-kz-seg-name">{seg.short}</span>
            <span className="ict-kz-seg-range">{seg.range}</span>
          </div>
        ))}
      </div>
      <div className="ict-kz-status">
        {killzone.is_macro_window && killzone.active_macro_label && (
          <span className="ict-kz-macro-badge pulse">
            ⚡ {killzone.active_macro_label}
          </span>
        )}
        {!killzone.is_macro_window && isLiveHighlight && killzone.silver_bullet_label && (
          <span className="ict-kz-macro-badge pulse">
            🎯 {killzone.silver_bullet_label}
          </span>
        )}
        <span className="ict-kz-next">
          {killzone.et_hhmm ? <strong style={{ color: '#e2e8f0' }}>{killzone.et_hhmm}</strong> : null}
          {killzone.next_window_label ? (
            <> · Next: <strong style={{ color: '#7dd3fc' }}>{killzone.next_window_label}</strong> in {fmtCountdown(killzone.minutes_to_next)}</>
          ) : null}
        </span>
      </div>
    </div>
  );
}

/* ── Compact Mini ICT Sparkline SVG (Closes + Active FVG/OB + 50% EQ + DOL Target) ── */
function IctMiniSparkline({ spark, direction = 'LONG', width = 320, height = 58 }) {
  if (!spark || !Array.isArray(spark.closes) || spark.closes.length < 5) {
    return (
      <div style={{ height, display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#64748b', fontSize: '0.7rem', fontFamily: 'monospace' }}>
        No sparkline
      </div>
    );
  }
  const closes = spark.closes;
  const cMin = Math.min(...closes);
  const cMax = Math.max(...closes);
  const cRng = Math.max(0.01, cMax - cMin);
  const nearLo = cMin - 0.25 * cRng;
  const nearHi = cMax + 0.25 * cRng;
  const allVals = [...closes];
  if (spark.eq_50 != null && spark.eq_50 >= nearLo && spark.eq_50 <= nearHi) allVals.push(spark.eq_50);
  if (spark.dol_price != null && spark.dol_price >= nearLo && spark.dol_price <= nearHi) allVals.push(spark.dol_price);
  if (spark.stop_price != null && spark.stop_price >= nearLo && spark.stop_price <= nearHi) allVals.push(spark.stop_price);
  if (spark.pd_zone && spark.pd_zone.high >= nearLo && spark.pd_zone.low <= nearHi) {
    if (spark.pd_zone.low >= nearLo) allVals.push(spark.pd_zone.low);
    if (spark.pd_zone.high <= nearHi) allVals.push(spark.pd_zone.high);
  }
  const rawMin = Math.min(...allVals);
  const rawMax = Math.max(...allVals);
  const pad = (rawMax - rawMin) * 0.1 || 1;
  const lo = rawMin - pad;
  const hi = rawMax + pad;
  const rng = Math.max(0.001, hi - lo);
  const padX = 6;
  const padY = 5;
  const w = width - padX * 2;
  const h = height - padY * 2;
  const inRange = (p) => p != null && p >= lo && p <= hi;
  const yOf = (p) => padY + h - ((Math.max(lo, Math.min(hi, p)) - lo) / rng) * h;

  const pts = closes
    .map((v, idx) => `${(padX + (idx / Math.max(1, closes.length - 1)) * w).toFixed(1)},${yOf(v).toFixed(1)}`)
    .join(' ');
  const isLong = direction !== 'SHORT';
  const strokeCol = isLong ? '#10b981' : '#f43f5e';
  const lastY = yOf(closes[closes.length - 1]);

  return (
    <svg viewBox={`0 0 ${width} ${height}`} width="100%" height={height} style={{ display: 'block', background: 'rgba(6,10,18,0.72)', borderRadius: 7, border: '1px solid rgba(148,163,184,0.16)' }}>
      {spark.pd_zone && spark.pd_zone.high >= lo && spark.pd_zone.low <= hi && (
        <rect
          x={padX}
          y={yOf(Math.min(hi, Math.max(spark.pd_zone.low, spark.pd_zone.high)))}
          width={w}
          height={Math.max(3, Math.abs(yOf(Math.max(lo, spark.pd_zone.low)) - yOf(Math.min(hi, spark.pd_zone.high))))}
          fill={spark.pd_zone.side === 'BULL' ? 'rgba(16, 185, 129, 0.18)' : 'rgba(244, 63, 94, 0.18)'}
          stroke={spark.pd_zone.side === 'BULL' ? 'rgba(16, 185, 129, 0.48)' : 'rgba(244, 63, 94, 0.48)'}
          strokeWidth="0.7"
        />
      )}
      {inRange(spark.eq_50) && (
        <line x1={padX} y1={yOf(spark.eq_50)} x2={width - padX} y2={yOf(spark.eq_50)} stroke="#fbbf24" strokeWidth="0.9" strokeDasharray="3,2" opacity="0.78" />
      )}
      {inRange(spark.dol_price) && (
        <line x1={padX} y1={yOf(spark.dol_price)} x2={width - padX} y2={yOf(spark.dol_price)} stroke="#38bdf8" strokeWidth="0.95" strokeDasharray="2,2" opacity="0.88" />
      )}
      {inRange(spark.stop_price) && (
        <line x1={padX} y1={yOf(spark.stop_price)} x2={width - padX} y2={yOf(spark.stop_price)} stroke="#fb7185" strokeWidth="0.85" strokeDasharray="2,2" opacity="0.72" />
      )}
      <polyline fill="none" stroke={strokeCol} strokeWidth="1.75" points={pts} />
      <circle cx={padX + w} cy={lastY} r="2.8" fill={strokeCol} />
    </svg>
  );
}

const _trimLabel = (s, maxLen = 22) => {
  const str = String(s || '');
  return str.length > maxLen ? `${str.slice(0, maxLen - 1)}…` : str;
};

/* ── Interactive High-DPI SVG Institutional ICT Chart (Zero-Overlap Rail + H/V Nav Bars) ── */
function IctInteractiveChart({
  data,
  toggles,
  zoomBars,
  onZoomBarsChange,
  resetSeq,
  isFullChart,
}) {
  const DEFAULT_PAN = -6;
  const [hoverInfo, setHoverInfo] = useState(null);
  const [panOffsetBars, setPanOffsetBars] = useState(DEFAULT_PAN);
  const [manualY, setManualY] = useState(null);
  const [isDraggingChart, setIsDraggingChart] = useState(false);

  const svgRef = useRef(null);
  const hTrackRef = useRef(null);
  const vTrackRef = useRef(null);
  const isDraggingRef = useRef(false);

  const tickerKey = data?.summary?.ticker || '';
  const tfKey = data?.timeframe || '';
  useEffect(() => {
    setPanOffsetBars(DEFAULT_PAN);
    setManualY(null);
    setHoverInfo(null);
  }, [tickerKey, tfKey, resetSeq]);

  const allCandles = data?.candles || [];
  const totalN = allCandles.length;
  const effCount = totalN ? Math.max(20, Math.min(totalN, zoomBars || 90)) : 0;
  const minPan = totalN ? -Math.max(10, Math.round(effCount * 0.45)) : 0;
  const maxPan = totalN ? Math.max(0, totalN - Math.min(totalN, Math.max(12, Math.round(effCount * 0.35)))) : 0;
  const clampedPan = Math.max(minPan, Math.min(maxPan, Math.round(panOffsetBars)));
  const viewEnd = totalN - clampedPan;
  const viewStart = viewEnd - effCount;
  const sliceStart = Math.max(0, viewStart);
  const sliceEnd = Math.min(totalN, viewEnd);
  const visCandles = useMemo(
    () => (totalN && sliceEnd > sliceStart ? allCandles.slice(sliceStart, sliceEnd) : []),
    [allCandles, sliceStart, sliceEnd, totalN]
  );

  const W = 1000;
  const H = isFullChart ? 580 : 455;
  const leftPad = 14;
  const rightAxisW = 182;
  const topPad = 24;
  const botPad = 26;
  const chartW = W - leftPad - rightAxisW;
  const chartRight = W - rightAxisW;
  const plotH = H - topPad - botPad;

  const tp = data?.trade_plan;
  const dr = data?.dealing_range;
  const openingGaps = data?.opening_gaps || {};

  const scaleState = useMemo(() => {
    if (!visCandles.length) {
      return {
        spot: 0, pMin: 0, pMax: 1, pSpan: 1, envMin: 0, envMax: 1, envSpan: 1,
        autoMin: 0, autoMax: 1, autoSpan: 1, vThumbTopPct: 0, vThumbHeightPct: 100,
      };
    }
    const lastC = visCandles[visCandles.length - 1];
    const spotPx = Number(lastC.close);
    const candlePrices = [];
    visCandles.forEach((c) => {
      candlePrices.push(c.low, c.high);
    });
    const cMin = Math.min(...candlePrices);
    const cMax = Math.max(...candlePrices);
    const cSpan = Math.max(0.05, cMax - cMin);
    const scaleLoBound = cMin - 0.28 * cSpan;
    const scaleHiBound = cMax + 0.28 * cSpan;

    const autoPrices = [...candlePrices];
    if (toggles.tradePlan && tp) {
      if (tp.target_1 != null && tp.target_1 >= scaleLoBound && tp.target_1 <= scaleHiBound) autoPrices.push(tp.target_1);
      if (tp.invalidation_stop != null && tp.invalidation_stop >= scaleLoBound && tp.invalidation_stop <= scaleHiBound) autoPrices.push(tp.invalidation_stop);
    }
    if (toggles.ote && dr && dr.equilibrium_50 != null && dr.equilibrium_50 >= scaleLoBound && dr.equilibrium_50 <= scaleHiBound) {
      autoPrices.push(dr.equilibrium_50);
    }

    const rMin = Math.min(...autoPrices);
    const rMax = Math.max(...autoPrices);
    const aPad = Math.max(0.05, (rMax - rMin) * 0.09);
    const autoMinVal = rMin - aPad;
    const autoMaxVal = rMax + aPad;
    const autoSpanVal = Math.max(0.05, autoMaxVal - autoMinVal);

    const envPrices = [];
    allCandles.forEach((c) => {
      envPrices.push(c.low, c.high);
    });
    if (tp?.target_1 != null) envPrices.push(tp.target_1);
    if (tp?.target_2 != null) envPrices.push(tp.target_2);
    if (tp?.invalidation_stop != null) envPrices.push(tp.invalidation_stop);
    if (dr?.range_high != null) envPrices.push(dr.range_high);
    if (dr?.range_low != null) envPrices.push(dr.range_low);

    const rawEnvMin = Math.min(...envPrices);
    const rawEnvMax = Math.max(...envPrices);
    const rawEnvSpan = Math.max(autoSpanVal, rawEnvMax - rawEnvMin);
    const envPad = Math.max(autoSpanVal * 0.65, rawEnvSpan * 0.35);
    const envMin = Math.min(autoMinVal - autoSpanVal * 0.65, rawEnvMin - envPad);
    const envMax = Math.max(autoMaxVal + autoSpanVal * 0.65, rawEnvMax + envPad);
    const envSpan = Math.max(autoSpanVal * 1.8, envMax - envMin);

    let pMinVal = autoMinVal;
    let pMaxVal = autoMaxVal;
    if (manualY && Number.isFinite(manualY.pMin) && Number.isFinite(manualY.pMax)) {
      const spanReq = Math.max(autoSpanVal * 0.25, Math.min(envSpan, manualY.pMax - manualY.pMin));
      const midReq = (manualY.pMin + manualY.pMax) / 2;
      const half = spanReq / 2;
      const clampedMid = Math.max(envMin + half, Math.min(envMax - half, midReq));
      pMinVal = clampedMid - half;
      pMaxVal = clampedMid + half;
    }

    const pSpanVal = Math.max(0.01, pMaxVal - pMinVal);
    const rawTopPct = ((envMax - pMaxVal) / envSpan) * 100;
    const vHeightPct = Math.max(10, Math.min(100, (pSpanVal / envSpan) * 100));
    const vTopPct = Math.max(0, Math.min(100 - vHeightPct, rawTopPct));

    return {
      spot: spotPx,
      pMin: pMinVal,
      pMax: pMaxVal,
      pSpan: pSpanVal,
      envMin,
      envMax,
      envSpan,
      autoMin: autoMinVal,
      autoMax: autoMaxVal,
      autoSpan: autoSpanVal,
      vThumbTopPct: vTopPct,
      vThumbHeightPct: vHeightPct,
    };
  }, [visCandles, allCandles, tp, dr, toggles.tradePlan, toggles.ote, manualY]);

  const {
    spot,
    pMin,
    pMax,
    pSpan,
    envMin,
    envMax,
    envSpan,
    autoSpan,
    vThumbTopPct,
    vThumbHeightPct,
  } = scaleState;

  const yOf = (p) => topPad + plotH - ((p - pMin) / pSpan) * plotH;
  const barStep = chartW / Math.max(1, effCount);
  const xOfGlobal = (gIdx) => leftPad + (gIdx - viewStart) * barStep + barStep / 2;
  const candleW = Math.max(2.4, Math.min(9.5, barStep * 0.64));

  const lastBar = allCandles[totalN - 1];
  const lastSpot = lastBar ? Number(lastBar.close) : spot;

  const showAll = Boolean(toggles.showAll);
  const rawLiq = toggles.liquidity ? (data?.liquidity_pools || []).filter((lp) => lp.price >= pMin && lp.price <= pMax) : [];
  const liqPools = useMemo(() => {
    if (!rawLiq.length) return [];
    const sortedBsl = rawLiq.filter((p) => p.side === 'BSL').sort((a, b) => Math.abs(a.price - spot) - Math.abs(b.price - spot));
    const sortedSsl = rawLiq.filter((p) => p.side === 'SSL').sort((a, b) => Math.abs(a.price - spot) - Math.abs(b.price - spot));
    return showAll ? [...sortedBsl.slice(0, 4), ...sortedSsl.slice(0, 4)] : [...sortedBsl.slice(0, 2), ...sortedSsl.slice(0, 2)];
  }, [rawLiq, spot, showAll]);

  // Minimap sparkline polyline points across all available bars
  const minimapPts = useMemo(() => {
    if (totalN < 2) return '';
    const closes = allCandles.map((c) => Number(c.close));
    const mLo = Math.min(...closes);
    const mHi = Math.max(...closes);
    const mRng = Math.max(0.01, mHi - mLo);
    return closes
      .map((v, idx) => `${((idx / Math.max(1, totalN - 1)) * 100).toFixed(2)},${(20 - ((v - mLo) / mRng) * 16).toFixed(2)}`)
      .join(' ');
  }, [allCandles, totalN]);

  // Mouse wheel navigation (default = H-zoom, Shift = H-pan, Alt = V-zoom)
  useEffect(() => {
    const el = svgRef.current;
    if (!el || !totalN) return undefined;
    const onWheel = (e) => {
      e.preventDefault();
      if (e.shiftKey || Math.abs(e.deltaX) > Math.abs(e.deltaY)) {
        const d = Math.abs(e.deltaX) > Math.abs(e.deltaY) ? e.deltaX : e.deltaY;
        const step = Math.max(2, Math.round(effCount * 0.1));
        setPanOffsetBars((prev) => Math.max(minPan, Math.min(maxPan, prev + (d > 0 ? -step : step))));
      } else if (e.altKey) {
        const factor = e.deltaY > 0 ? 1.12 : 0.89;
        setManualY((prev) => {
          const curMin = prev ? prev.pMin : pMin;
          const curMax = prev ? prev.pMax : pMax;
          const mid = (curMin + curMax) / 2;
          const nextHalf = Math.max(autoSpan * 0.125, Math.min(envSpan / 2, ((curMax - curMin) * factor) / 2));
          return { pMin: mid - nextHalf, pMax: mid + nextHalf };
        });
      } else if (onZoomBarsChange) {
        const step = e.deltaY > 0 ? 12 : -12;
        onZoomBarsChange((z) => Math.max(20, Math.min(totalN, (z || 90) + step)));
      }
    };
    el.addEventListener('wheel', onWheel, { passive: false });
    return () => el.removeEventListener('wheel', onWheel);
  }, [totalN, effCount, minPan, maxPan, pMin, pMax, autoSpan, envSpan, onZoomBarsChange]);

  // Reset all view axes cleanly
  const handleResetView = useCallback(() => {
    setPanOffsetBars(DEFAULT_PAN);
    setManualY(null);
    if (onZoomBarsChange) onZoomBarsChange(65);
  }, [onZoomBarsChange]);

  // Direct SVG canvas mouse click-and-hold drag panning (all 4 directions)
  const handleSvgMouseDown = (e) => {
    if (e.button !== 0 || !totalN) return;
    e.preventDefault();
    e.stopPropagation();
    const svg = svgRef.current;
    if (!svg) return;
    const rect = svg.getBoundingClientRect();
    if (!rect.width || !rect.height) return;

    const startX = e.clientX;
    const startY = e.clientY;
    const startPan = clampedPan;
    const startPMin = pMin;
    const startPMax = pMax;
    const startWasManualY = manualY !== null;
    const pxPerBar = (rect.width * (chartW / W)) / Math.max(1, effCount);
    const pricePerPx = (startPMax - startPMin) / Math.max(1, rect.height * (plotH / H));

    isDraggingRef.current = true;
    setIsDraggingChart(true);
    setHoverInfo(null);

    const onMove = (ev) => {
      const dx = ev.clientX - startX;
      const dy = ev.clientY - startY;
      const dBars = Math.round(dx / Math.max(2, pxPerBar));
      setPanOffsetBars(Math.max(minPan, Math.min(maxPan, startPan + dBars)));
      if (startWasManualY || Math.abs(dy) >= 2) {
        const dPrice = dy * pricePerPx;
        setManualY({
          pMin: startPMin + dPrice,
          pMax: startPMax + dPrice,
        });
      }
    };
    const onUp = () => {
      isDraggingRef.current = false;
      setIsDraggingChart(false);
      window.removeEventListener('mousemove', onMove);
      window.removeEventListener('mouseup', onUp);
      window.removeEventListener('blur', onUp);
    };
    window.addEventListener('mousemove', onMove);
    window.addEventListener('mouseup', onUp);
    window.addEventListener('blur', onUp);
  };

  // Horizontal Track Drag & Click-to-Jump
  const handleHTrackMouseDown = (e) => {
    if (e.button !== 0) return;
    e.preventDefault();
    e.stopPropagation();
    const track = hTrackRef.current;
    if (!track || !totalN) return;

    const updateFromClientX = (clientX) => {
      const rect = track.getBoundingClientRect();
      if (!rect.width) return;
      const frac = Math.max(0, Math.min(1, (clientX - rect.left) / rect.width));
      const thumbRatio = effCount / Math.max(1, totalN);
      const startRatio = Math.max(0, Math.min(1 - thumbRatio, frac - thumbRatio / 2));
      const newViewStart = Math.round(startRatio * totalN);
      const newViewEnd = newViewStart + effCount;
      setPanOffsetBars(Math.max(minPan, Math.min(maxPan, totalN - newViewEnd)));
    };

    const isThumb = e.target?.dataset?.testid === 'ict-h-thumb';
    if (!isThumb) {
      updateFromClientX(e.clientX);
    }
    const startX = e.clientX;
    const startPan = clampedPan;
    const rectW = track.getBoundingClientRect().width || 1;

    const onMove = (ev) => {
      if (isThumb) {
        const dFrac = (ev.clientX - startX) / rectW;
        const dBars = Math.round(dFrac * totalN);
        setPanOffsetBars(Math.max(minPan, Math.min(maxPan, startPan - dBars)));
      } else {
        updateFromClientX(ev.clientX);
      }
    };
    const onUp = () => {
      window.removeEventListener('mousemove', onMove);
      window.removeEventListener('mouseup', onUp);
      window.removeEventListener('blur', onUp);
    };
    window.addEventListener('mousemove', onMove);
    window.addEventListener('mouseup', onUp);
    window.addEventListener('blur', onUp);
  };

  // Vertical Track Drag & Click-to-Jump
  const handleVTrackMouseDown = (e) => {
    if (e.button !== 0) return;
    e.preventDefault();
    e.stopPropagation();
    const track = vTrackRef.current;
    if (!track) return;

    const curHalf = pSpan / 2;
    const updateFromClientY = (clientY) => {
      const rect = track.getBoundingClientRect();
      if (!rect.height) return;
      const fracFromTop = Math.max(0, Math.min(1, (clientY - rect.top) / rect.height));
      const targetMid = envMax - fracFromTop * envSpan;
      setManualY({ pMin: targetMid - curHalf, pMax: targetMid + curHalf });
    };

    const isThumb = e.target?.dataset?.testid === 'ict-v-thumb';
    if (!isThumb) {
      updateFromClientY(e.clientY);
    }
    const startY = e.clientY;
    const startPMin = pMin;
    const startPMax = pMax;
    const rectH = track.getBoundingClientRect().height || 1;

    const onMove = (ev) => {
      if (isThumb) {
        const dFrac = (ev.clientY - startY) / rectH;
        const dPrice = -dFrac * envSpan;
        setManualY({ pMin: startPMin + dPrice, pMax: startPMax + dPrice });
      } else {
        updateFromClientY(ev.clientY);
      }
    };
    const onUp = () => {
      window.removeEventListener('mousemove', onMove);
      window.removeEventListener('mouseup', onUp);
      window.removeEventListener('blur', onUp);
    };
    window.addEventListener('mousemove', onMove);
    window.addEventListener('mouseup', onUp);
    window.addEventListener('blur', onUp);
  };

  if (!visCandles.length) {
    return (
      <div style={{ padding: '2.5rem', textAlign: 'center', color: '#64748b', fontFamily: 'monospace' }}>
        No candlestick data available for ICT overlay rendering.
      </div>
    );
  }

  const yTicks = [0, 0.25, 0.5, 0.75, 1.0].map((frac) => {
    const px = pMin + frac * pSpan;
    return { px, y: yOf(px) };
  });

  const zoneStatusRank = (st) => {
    if (st === 'RETESTING' || st === 'FRESH_FLIP') return 0;
    if (st === 'TAPPING') return 1;
    if (st === 'FRESH') return 2;
    if (st === 'CE_HELD' || st === 'MT_HELD') return 3;
    return 4;
  };
  const zoneMid = (z) => ((Number(z.low) + Number(z.high)) / 2) || spot;
  const sortZoneByRelevance = (arr) =>
    [...arr].sort((a, b) => {
      const ua = a.is_unicorn ? 0 : 1;
      const ub = b.is_unicorn ? 0 : 1;
      if (ua !== ub) return ua - ub;
      const ra = zoneStatusRank(a.status);
      const rb = zoneStatusRank(b.status);
      if (ra !== rb) return ra - rb;
      return Math.abs(zoneMid(a) - spot) - Math.abs(zoneMid(b) - spot);
    });

  const rawUnicorns = (data?.breaker_blocks || []).filter((z) => Boolean(z.is_unicorn) && z.high >= pMin && z.low <= pMax && (z.origin_start_idx ?? z.start_idx) < sliceEnd);
  const unicorns = toggles.unicorns !== false
    ? sortZoneByRelevance(rawUnicorns).slice(0, showAll ? 4 : 2)
    : [];

  // Prioritize any FVG paired with a visible Unicorn so the Brk∩FVG confluence is always shown
  const pairedFvgKeys = new Set(
    unicorns
      .filter((u) => u.unicorn_fvg_low != null && u.unicorn_fvg_high != null)
      .map((u) => `${u.side}:${u.unicorn_fvg_low}:${u.unicorn_fvg_high}`)
  );
  const allVisibleFvgs = (data?.fvgs || []).filter((f) => f.high >= pMin && f.low <= pMax && f.start_idx < sliceEnd);
  const sortedFvgs = [...allVisibleFvgs].sort((a, b) => {
    const ap = pairedFvgKeys.has(`${a.side}:${a.low}:${a.high}`) ? 0 : 1;
    const bp = pairedFvgKeys.has(`${b.side}:${b.low}:${b.high}`) ? 0 : 1;
    if (ap !== bp) return ap - bp;
    const ra = zoneStatusRank(a.status);
    const rb = zoneStatusRank(b.status);
    if (ra !== rb) return ra - rb;
    return Math.abs(zoneMid(a) - spot) - Math.abs(zoneMid(b) - spot);
  });
  const fvgs = toggles.fvgs ? sortedFvgs.slice(0, showAll ? 8 : 3) : [];

  const ifvgs = toggles.ifvgs
    ? sortZoneByRelevance((data?.ifvgs || []).filter((f) => f.high >= pMin && f.low <= pMax && (f.origin_start_idx ?? f.start_idx) < sliceEnd)).slice(0, showAll ? 4 : 2)
    : [];

  const obsCombined = toggles.obs
    ? sortZoneByRelevance(
        [
          ...(data?.breaker_blocks || []).filter((z) => !z.is_unicorn),
          ...(data?.order_blocks || []),
        ].filter((z) => z.high >= pMin && z.low <= pMax && (z.origin_start_idx ?? z.start_idx) < sliceEnd)
      ).slice(0, showAll ? 6 : 3)
    : [];

  const structs = toggles.structure
    ? (data?.structure_events || [])
        .filter((ev) => ev.idx >= sliceStart && ev.idx < sliceEnd && ev.price >= pMin && ev.price <= pMax)
        .slice(-(showAll ? 8 : 4))
    : [];

  const sweeps = toggles.liquidity
    ? (data?.sweeps || [])
        .filter((sw) => sw.idx >= sliceStart && sw.idx < sliceEnd && sw.wick_extreme >= pMin && sw.wick_extreme <= pMax)
        .slice(-(showAll ? 6 : 3))
    : [];

  // Unified Right-Margin Monotonic Price Pill Rail Solver
  // Phase 1: Select top candidates by priority (cap to fit cleanly)
  // Phase 2: Sort strictly by rawY ascending (highest price at top -> lowest at bottom)
  // Phase 3: Top-down push + bottom-up clamp guarantees ZERO overlap & 100% monotonic price ordering
  const railCandidates = [];
  const pillH = 15;
  const pillMinGap = 17;
  const railTop = topPad + 10;
  const railBot = H - botPad - 11;

  if (lastSpot >= pMin && lastSpot <= pMax) {
    railCandidates.push({
      id: 'spot',
      rawY: yOf(lastSpot),
      priority: 100,
      text: `SPOT $${fmtPx(lastSpot)}`,
      color: (lastBar?.close ?? spot) >= (lastBar?.open ?? spot) ? '#34d399' : '#fb7185',
      drawGuide: false,
    });
  }

  if (toggles.tradePlan && tp) {
    if (tp.target_1 >= pMin && tp.target_1 <= pMax) {
      railCandidates.push({
        id: 't1',
        rawY: yOf(tp.target_1),
        priority: 95,
        text: `T1 $${fmtPx(tp.target_1)}`,
        color: '#34d399',
        drawGuide: true,
      });
    }
    if (tp.invalidation_stop >= pMin && tp.invalidation_stop <= pMax) {
      railCandidates.push({
        id: 'stop',
        rawY: yOf(tp.invalidation_stop),
        priority: 95,
        text: `STOP $${fmtPx(tp.invalidation_stop)}`,
        color: '#fb7185',
        drawGuide: true,
      });
    }
  }

  if (toggles.gaps !== false) {
    ['nwog', 'ndog'].forEach((gk) => {
      const g = openingGaps[gk];
      if (!g || g.status === 'FILLED') return;
      const mid = Number(g.ce_50);
      if (Number.isFinite(mid) && mid >= pMin && mid <= pMax) {
        railCandidates.push({
          id: `gap-${gk}`,
          rawY: yOf(mid),
          priority: gk === 'nwog' ? 90 : 87,
          text: `${gk.toUpperCase()} $${fmtPx(mid)}`,
          color: gk === 'nwog' ? '#c4b5fd' : '#7dd3fc',
          drawGuide: true,
        });
      }
    });
  }

  unicorns.forEach((u, idx) => {
    const isBull = u.side === 'BULL';
    const uPx = Number(u.unicorn_ce ?? zoneMid(u));
    if (uPx < pMin || uPx > pMax) return;
    railCandidates.push({
      id: `uni-${idx}`,
      rawY: yOf(uPx),
      priority: 86 - idx,
      text: `${isBull ? 'UNI+' : 'UNI-'} $${fmtPx(uPx)}`,
      color: isBull ? '#c084fc' : '#f0abfc',
      drawGuide: true,
    });
  });

  ifvgs.forEach((f, idx) => {
    const mid = Number(f.ce_50 ?? zoneMid(f));
    const isBull = f.side === 'BULL';
    railCandidates.push({
      id: `ifvg-${idx}`,
      rawY: yOf(mid),
      priority: 84 - idx,
      text: `${isBull ? 'IFVG+' : 'IFVG-'} $${fmtPx(mid)}`,
      color: isBull ? '#2dd4bf' : '#fb923c',
      drawGuide: true,
    });
  });

  if (toggles.ote && dr && dr.equilibrium_50 >= pMin && dr.equilibrium_50 <= pMax) {
    railCandidates.push({
      id: 'eq50',
      rawY: yOf(dr.equilibrium_50),
      priority: 82,
      text: `EQ 50% $${fmtPx(dr.equilibrium_50)}`,
      color: '#fbbf24',
      drawGuide: true,
    });
  }

  fvgs.forEach((f, idx) => {
    const mid = Number(f.ce_50 ?? zoneMid(f));
    const isBull = f.side === 'BULL';
    const tag = f.silver_bullet ? 'SB FVG' : isBull ? 'BISI' : 'SIBI';
    railCandidates.push({
      id: `fvg-${idx}`,
      rawY: yOf(mid),
      priority: 76 - idx,
      text: `${tag} $${fmtPx(mid)}`,
      color: isBull ? '#34d399' : '#fb7185',
      drawGuide: true,
    });
  });

  obsCombined.forEach((z, idx) => {
    const mid = Number(z.mt_50 ?? zoneMid(z));
    const isBull = z.side === 'BULL';
    const isBrk = z.type?.includes('BREAKER');
    const col = isBrk ? (isBull ? '#38bdf8' : '#f472b6') : isBull ? '#10b981' : '#f43f5e';
    const tag = isBrk ? (isBull ? 'BRK+' : 'BRK-') : (isBull ? 'OB+' : 'OB-');
    railCandidates.push({
      id: `ob-${idx}`,
      rawY: yOf(mid),
      priority: 70 - idx,
      text: `${tag} $${fmtPx(mid)}`,
      color: col,
      drawGuide: true,
    });
  });

  liqPools.forEach((lp, idx) => {
    const shortLbl = String(lp.label || '')
      .replace('Swing High ', 'SH ')
      .replace('Swing Low ', 'SL ')
      .replace(' (BSL)', '')
      .replace(' (SSL)', '');
    railCandidates.push({
      id: `lp-${idx}`,
      rawY: yOf(lp.price),
      priority: 62 - idx,
      text: `${shortLbl} $${fmtPx(lp.price)}`,
      color: lp.side === 'BSL' ? '#38bdf8' : '#f472b6',
      drawGuide: true,
    });
  });

  if (toggles.ote && dr && dr.bull_ote_mid >= pMin && dr.bull_ote_mid <= pMax) {
    railCandidates.push({
      id: 'ote',
      rawY: yOf(dr.bull_ote_mid),
      priority: 50,
      text: `OTE $${fmtPx(dr.bull_ote_mid)}`,
      color: '#fde68a',
      drawGuide: true,
    });
  }

  const maxRailPills = Math.max(4, Math.floor((railBot - railTop) / pillMinGap) + 1);
  const selectedRail = [...railCandidates]
    .sort((a, b) => b.priority - a.priority)
    .slice(0, Math.min(maxRailPills, 18))
    .sort((a, b) => a.rawY - b.rawY);

  const placedRail = selectedRail.map((cand) => ({
    ...cand,
    placedY: Math.max(railTop, Math.min(railBot, cand.rawY)),
  }));
  // Top-down relaxation pass
  for (let i = 1; i < placedRail.length; i += 1) {
    if (placedRail[i].placedY < placedRail[i - 1].placedY + pillMinGap) {
      placedRail[i].placedY = placedRail[i - 1].placedY + pillMinGap;
    }
  }
  // Bottom-up clamp pass
  if (placedRail.length && placedRail[placedRail.length - 1].placedY > railBot) {
    placedRail[placedRail.length - 1].placedY = railBot;
    for (let i = placedRail.length - 2; i >= 0; i -= 1) {
      if (placedRail[i].placedY > placedRail[i + 1].placedY - pillMinGap) {
        placedRail[i].placedY = placedRail[i + 1].placedY - pillMinGap;
      }
    }
  }
  // Final top bound safety clamp
  for (let i = 0; i < placedRail.length; i += 1) {
    placedRail[i].placedY = Math.max(railTop, Math.min(railBot, placedRail[i].placedY));
  }

  // 2D Bounding-Box Collision Solver for Inline Badges (Off-scale Banners + Sweeps + BOS/MSS)
  const placedInlineBoxes = [];
  const tryPlaceInlineBadge = (rawCx, rawY, text, offsets = [0, -19, 19, -38, 38], anchorMode = 'middle') => {
    const badgeW = Math.min(185, Math.max(46, text.length * 6.35 + 14));
    const badgeH = 16;
    const minCx = leftPad + badgeW / 2 + 4;
    const maxCx = chartRight - badgeW / 2 - 4;
    const cx = anchorMode === 'end'
      ? Math.max(minCx, Math.min(maxCx, rawCx - badgeW / 2))
      : Math.max(minCx, Math.min(maxCx, rawCx));

    for (const off of offsets) {
      const cy = Math.max(topPad + 11, Math.min(H - botPad - 11, rawY + off));
      const x1 = cx - badgeW / 2;
      const x2 = cx + badgeW / 2;
      const y1 = cy - badgeH / 2;
      const y2 = cy + badgeH / 2;
      const collides = placedInlineBoxes.some(
        (b) => !(x2 + 6 < b.x1 || x1 - 6 > b.x2 || y2 + 5 < b.y1 || y1 - 5 > b.y2)
      );
      if (!collides) {
        placedInlineBoxes.push({ x1, y1, x2, y2 });
        return { cx, cy, x1, y1, width: badgeW, height: badgeH, text: _trimLabel(text, 26) };
      }
    }
    return null;
  };

  // Off-scale T1 / Stop Banners (when price level sits outside candle zoom window)
  const offScaleBanners = [];
  if (toggles.tradePlan && tp) {
    if (tp.target_1 != null && (tp.target_1 > pMax || tp.target_1 < pMin)) {
      const isAbove = tp.target_1 > pMax;
      const pct = (((tp.target_1 - spot) / Math.max(0.01, spot)) * 100).toFixed(1);
      const txt = `${isAbove ? '▲' : '▼'} T1 DOL $${Number(tp.target_1).toFixed(2)} (${Number(pct) >= 0 ? '+' : ''}${pct}%)`;
      const pos = tryPlaceInlineBadge(chartRight - 8, isAbove ? topPad + 12 : H - botPad - 12, txt, [0, isAbove ? 20 : -20], 'end');
      if (pos) offScaleBanners.push({ ...pos, col: '#34d399', key: 'off-t1' });
    }
    if (tp.invalidation_stop != null && (tp.invalidation_stop > pMax || tp.invalidation_stop < pMin)) {
      const isAbove = tp.invalidation_stop > pMax;
      const txt = `${isAbove ? '▲' : '▼'} STOP $${Number(tp.invalidation_stop).toFixed(2)}`;
      const pos = tryPlaceInlineBadge(chartRight - 8, isAbove ? topPad + 12 : H - botPad - 12, txt, [0, isAbove ? 20 : -20], 'end');
      if (pos) offScaleBanners.push({ ...pos, col: '#fb7185', key: 'off-stop' });
    }
  }

  // Place Sweeps newest-first
  const renderedSweeps = [];
  [...sweeps].reverse().forEach((sw, idx) => {
    const cx = xOfGlobal(sw.idx);
    const isBull = sw.side === 'BULL';
    const col = isBull ? '#34d399' : '#fb7185';
    const wy = yOf(sw.wick_extreme);
    const label = `${isBull ? 'SSL' : 'BSL'} SWP`;
    const badge = tryPlaceInlineBadge(
      cx,
      wy + (isBull ? 14 : -14),
      label,
      isBull ? [0, 18, -18, 36] : [0, -18, 18, -36]
    );
    renderedSweeps.push({ key: `sw-${idx}`, cx, wy, col, badge, sw });
  });

  // Place BOS / MSS newest-first
  const renderedStructs = [];
  [...structs].reverse().forEach((ev, idx) => {
    const x1 = Math.max(leftPad, leftPad + ((ev.pivot_idx ?? ev.idx) - viewStart) * barStep);
    const x2 = xOfGlobal(ev.idx);
    const y = yOf(ev.price);
    const isMss = ev.type.startsWith('MSS');
    const isBull = ev.direction === 'BULL';
    const col = isMss ? (isBull ? '#34d399' : '#fb7185') : '#cbd5e1';
    const shortType = ev.type.replace('_BULL', ' +').replace('_BEAR', ' -');
    const badge = tryPlaceInlineBadge(
      (x1 + x2) / 2,
      isBull ? y - 12 : y + 12,
      shortType,
      isBull ? [0, -18, 18, -36] : [0, 18, -18, 36]
    );
    renderedStructs.push({ key: `st-${idx}`, x1, x2, y, col, isMss, badge, ev });
  });

  // Hover PD array lookup for inspect bar (Unicorn intersection first!)
  const hoveredPd = hoverInfo
    ? [
        ...unicorns.map((u) => ({
          label: u.label,
          low: u.unicorn_low ?? u.low,
          high: u.unicorn_high ?? u.high,
        })),
        ...ifvgs.map((f) => ({ label: f.label, low: f.low, high: f.high })),
        ...obsCombined.map((z) => ({ label: z.label, low: z.low, high: z.high })),
        ...fvgs.map((f) => ({ label: f.label, low: f.low, high: f.high })),
      ].find((z) => hoverInfo.hoverPx >= z.low && hoverInfo.hoverPx <= z.high)
    : null;

  // Collision-free in-canvas zone micro-tag solver (rendered right inside/at left edge of PD zones)
  const placedZoneTags = [];
  const tryPlaceZoneTag = (xStart, yTop, yBot, xEnd, text, color) => {
    const boxW = xEnd - xStart;
    if (boxW < 46) return null;
    const tagW = Math.min(boxW - 4, Math.max(38, text.length * 5.6 + 10));
    const tagH = 12.5;
    const tx = Math.max(leftPad + 2, Math.min(chartRight - tagW - 2, xStart + 3));
    const candidateYs = [
      yTop + 2,
      Math.max(topPad + 2, yBot - tagH - 2),
      Math.max(topPad + 2, (yTop + yBot) / 2 - tagH / 2),
      Math.max(topPad + 2, yTop - tagH - 2),
    ];
    for (const ty of candidateYs) {
      if (ty < topPad + 1 || ty + tagH > H - botPad - 1) continue;
      const collides = placedZoneTags.some(
        (b) => !(tx + tagW + 3 < b.x || tx - 3 > b.x + b.w || ty + tagH + 2 < b.y || ty - 2 > b.y + b.h)
      );
      if (!collides) {
        const tag = { x: tx, y: ty, w: tagW, h: tagH, text: _trimLabel(text, Math.floor((tagW - 6) / 5.4)), color };
        placedZoneTags.push(tag);
        return tag;
      }
    }
    return null;
  };

  const handleMouseMove = (e) => {
    if (isDraggingRef.current) return;
    const svg = e.currentTarget;
    const rect = svg.getBoundingClientRect();
    if (!rect.width) return;
    const sx = ((e.clientX - rect.left) / rect.width) * W;
    const sy = ((e.clientY - rect.top) / rect.height) * H;
    const relFromView = Math.floor((sx - leftPad) / barStep);
    const gIdx = viewStart + relFromView;
    if (gIdx >= sliceStart && gIdx < sliceEnd && sy >= topPad && sy <= H - botPad) {
      const c = allCandles[gIdx];
      const hoverPx = pMin + ((H - botPad - sy) / plotH) * pSpan;
      setHoverInfo({ svgX: xOfGlobal(gIdx), svgY: sy, hoverPx, candle: c });
    } else {
      setHoverInfo(null);
    }
  };

  const isIntraday = ['5m', '15m', '1H', '4H'].includes(data?.timeframe);
  const hThumbLeftPct = totalN > 0 ? Math.max(0, Math.min(92, (sliceStart / totalN) * 100)) : 0;
  const hThumbRightPct = totalN > 0 ? Math.max(hThumbLeftPct + 8, Math.min(100, (sliceEnd / totalN) * 100)) : 100;
  const hThumbWidthPct = Math.max(8, hThumbRightPct - hThumbLeftPct);
  const isManualY = manualY !== null;
  const isPanned = clampedPan !== DEFAULT_PAN;
  const firstVisDt = isIntraday ? String(visCandles[0]?.date || '').slice(5, 16) : String(visCandles[0]?.date || '').slice(0, 10);
  const lastVisDt = isIntraday ? String(visCandles[visCandles.length - 1]?.date || '').slice(5, 16) : String(visCandles[visCandles.length - 1]?.date || '').slice(0, 10);

  return (
    <div style={{ position: 'relative', width: '100%' }}>
      {/* Hover OHLC + Active PD Inspector Bar */}
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          flexWrap: 'wrap',
          gap: '0.4rem',
          fontSize: '0.73rem',
          fontFamily: 'monospace',
          color: '#cbd5e1',
          padding: '0 0.25rem 0.35rem 0.25rem',
          minHeight: '22px',
        }}
      >
        {hoverInfo ? (
          <span>
            <strong style={{ color: '#38bdf8' }}>{String(hoverInfo.candle.date).slice(0, 16)}</strong>
            {' '}· O:${hoverInfo.candle.open} H:<span style={{ color: '#34d399' }}>${hoverInfo.candle.high}</span> L:<span style={{ color: '#fb7185' }}>${hoverInfo.candle.low}</span> C:<strong style={{ color: '#f8fafc' }}>${hoverInfo.candle.close}</strong>
            {' '}· ${hoverInfo.hoverPx.toFixed(2)}
            {hoveredPd && (
              <span style={{ color: '#fcd34d', marginLeft: 8 }}>
                [{hoveredPd.label} ${hoveredPd.low}–${hoveredPd.high}]
              </span>
            )}
          </span>
        ) : (
          <span style={{ color: '#94a3b8' }}>
            Drag canvas or H/V bars to pan · Wheel zooms ({visCandles.length} of {totalN} bars · {data?.timeframe})
          </span>
        )}
        <span style={{ color: '#7dd3fc', fontWeight: 700 }}>
          {data?.summary?.latest_structure}
        </span>
      </div>

      {/* Main Chart + Vertical Navigation Bar Row */}
      <div className="ict-chart-stage">
        <div style={{ flex: 1, minWidth: 0 }}>
          <svg
            ref={svgRef}
            data-testid="ict-workbench-svg"
            viewBox={`0 0 ${W} ${H}`}
            width="100%"
            style={{
              display: 'block',
              background: 'linear-gradient(180deg, rgba(6, 10, 18, 0.98), rgba(9, 13, 24, 0.99))',
              borderRadius: 10,
              border: '1px solid rgba(56, 189, 248, 0.24)',
              cursor: isDraggingChart ? 'grabbing' : 'grab',
              userSelect: 'none',
              WebkitUserSelect: 'none',
              touchAction: 'none',
            }}
            onMouseDown={handleSvgMouseDown}
            onDragStart={(e) => e.preventDefault()}
            onDoubleClick={handleResetView}
            onMouseMove={handleMouseMove}
            onMouseLeave={() => { if (!isDraggingRef.current) setHoverInfo(null); }}
          >
            <defs>
              <clipPath id="ict-plot-clip">
                <rect x={leftPad} y={topPad} width={chartW} height={plotH} />
              </clipPath>
              <pattern id="ict-uni-bull-hatch" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
                <rect width="8" height="8" fill="rgba(168, 85, 247, 0.14)" />
                <line x1="0" y1="0" x2="0" y2="8" stroke="rgba(52, 211, 153, 0.45)" strokeWidth="2.2" />
              </pattern>
              <pattern id="ict-uni-bear-hatch" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(-45)">
                <rect width="8" height="8" fill="rgba(232, 121, 249, 0.14)" />
                <line x1="0" y1="0" x2="0" y2="8" stroke="rgba(251, 113, 133, 0.45)" strokeWidth="2.2" />
              </pattern>
            </defs>

            {/* Transparent Drag Hit-Target */}
            <rect x={leftPad} y={topPad} width={chartW} height={plotH} fill="transparent" />

            {/* Plot Grid Lines & Non-Colliding Right Axis Price Ticks */}
            <line x1={chartRight} y1={topPad} x2={chartRight} y2={H - botPad} stroke="rgba(148,163,184,0.22)" strokeWidth="1" />
            {yTicks.map((t, ti) => {
              const tickCollides = placedRail.some((p) => Math.abs(t.y - p.placedY) < 18);
              return (
                <g key={`yt-${ti}`}>
                  <line x1={leftPad} y1={t.y} x2={chartRight} y2={t.y} stroke="rgba(148,163,184,0.12)" strokeWidth="1" />
                  {!tickCollides && (
                    <text x={chartRight + 12} y={t.y + 3.5} fill="#64748b" fontSize="9.5" fontFamily="monospace">
                      ${t.px.toFixed(2)}
                    </text>
                  )}
                </g>
              );
            })}

            {/* Clipped Plot Area (Zones, Candles, Structures, Sweeps) */}
            <g clipPath="url(#ict-plot-clip)">
              {/* NWOG / NDOG Opening Gaps */}
              {toggles.gaps !== false && ['nwog', 'ndog'].map((gk) => {
                const g = openingGaps[gk];
                if (!g || g.status === 'FILLED' || g.high < pMin || g.low > pMax) return null;
                const y1 = Math.max(topPad, yOf(Math.min(pMax, g.high)));
                const y2 = Math.min(H - botPad, yOf(Math.max(pMin, g.low)));
                const gH = Math.max(3, y2 - y1);
                const col = gk === 'nwog' ? '#a78bfa' : '#38bdf8';
                const fill = gk === 'nwog' ? 'rgba(167, 139, 250, 0.10)' : 'rgba(56, 189, 248, 0.08)';
                const gx = Math.max(leftPad, chartRight - chartW * (gk === 'nwog' ? 0.55 : 0.28));
                const tag = tryPlaceZoneTag(gx, y1, y1 + gH, chartRight, gk === 'nwog' ? 'NWOG' : 'NDOG', col);
                return (
                  <g key={`gap-${gk}`}>
                    <rect x={gx} y={y1} width={chartRight - gx} height={gH} fill={fill} stroke={col} strokeWidth="0.85" strokeDasharray="5 3">
                      <title>{`${g.label} $${fmtPx(g.low)}–$${fmtPx(g.high)} (${g.status}, ${fmtSignedPct(g.gap_pct)})`}</title>
                    </rect>
                    {g.ce_50 >= pMin && g.ce_50 <= pMax && (
                      <line x1={gx} y1={yOf(g.ce_50)} x2={chartRight} y2={yOf(g.ce_50)} stroke={col} strokeWidth="0.7" strokeDasharray="2 3" opacity="0.8" />
                    )}
                    {tag && (
                      <g pointerEvents="none">
                        <rect x={tag.x} y={tag.y} width={tag.w} height={tag.h} rx="3" fill="rgba(6, 10, 18, 0.88)" stroke={col} strokeWidth="0.65" />
                        <text x={tag.x + 4} y={tag.y + 9.2} fill={col} fontSize="8.5" fontFamily="monospace" fontWeight="900">
                          {tag.text}
                        </text>
                      </g>
                    )}
                  </g>
                );
              })}

              {/* Premium / Equilibrium 50% / OTE 61.8-78.6% */}
              {toggles.ote && dr && (
                <g pointerEvents="none">
                  {dr.bull_ote_low <= pMax && dr.bull_ote_high >= pMin && (
                    <rect
                      x={leftPad}
                      y={Math.max(topPad, yOf(Math.min(pMax, dr.bull_ote_high)))}
                      width={chartW}
                      height={Math.max(4, Math.min(H - botPad, yOf(Math.max(pMin, dr.bull_ote_low))) - Math.max(topPad, yOf(Math.min(pMax, dr.bull_ote_high))))}
                      fill="rgba(251, 191, 36, 0.06)"
                      stroke="rgba(251, 191, 36, 0.26)"
                      strokeWidth="0.7"
                      strokeDasharray="3 3"
                    />
                  )}
                  {dr.equilibrium_50 >= pMin && dr.equilibrium_50 <= pMax && (
                    <line x1={leftPad} y1={yOf(dr.equilibrium_50)} x2={chartRight} y2={yOf(dr.equilibrium_50)} stroke="#fbbf24" strokeWidth="1.2" strokeDasharray="5 3" opacity="0.82" />
                  )}
                </g>
              )}

              {/* Order Blocks & Non-Unicorn Breaker Blocks (Two-Phase Origin OB -> Flip -> Active Breaker) */}
              {obsCombined.map((z, zi) => {
                const isBull = z.side === 'BULL';
                const isBreaker = z.type?.includes('BREAKER');
                const y1 = Math.max(topPad, yOf(Math.min(pMax, z.high)));
                const y2 = Math.min(H - botPad, yOf(Math.max(pMin, z.low)));
                const boxH = Math.max(4, y2 - y1);
                const strokeCol = isBreaker ? (isBull ? '#38bdf8' : '#f472b6') : isBull ? '#10b981' : '#f43f5e';
                const fillCol = isBreaker
                  ? (isBull ? 'rgba(56, 189, 248, 0.10)' : 'rgba(244, 114, 182, 0.10)')
                  : (isBull ? 'rgba(16, 185, 129, 0.09)' : 'rgba(244, 63, 94, 0.09)');
                const originIdx = z.origin_start_idx ?? z.start_idx;
                const flipIdx = z.flip_idx ?? z.start_idx;
                const originX = Math.max(leftPad, Math.min(chartRight, xOfGlobal(originIdx)));
                const flipX = Math.max(leftPad, Math.min(chartRight, xOfGlobal(flipIdx)));
                const x2 = chartRight;
                const tagText = isBreaker ? (isBull ? 'BRK+' : 'BRK-') : (isBull ? 'OB+' : 'OB-');
                const tag = tryPlaceZoneTag(flipX, y1, y1 + boxH, x2, tagText, strokeCol);
                return (
                  <g key={`ob-${zi}`}>
                    {isBreaker && flipX > originX + 2 && (
                      <rect
                        x={originX}
                        y={y1}
                        width={flipX - originX}
                        height={boxH}
                        fill={isBull ? 'rgba(244, 63, 94, 0.04)' : 'rgba(16, 185, 129, 0.04)'}
                        stroke={isBull ? 'rgba(244, 63, 94, 0.32)' : 'rgba(16, 185, 129, 0.32)'}
                        strokeWidth="0.65"
                        strokeDasharray="1.5 2.5"
                      >
                        <title>{`Origin OB broken into ${z.label}`}</title>
                      </rect>
                    )}
                    {isBreaker && (
                      <line x1={flipX} y1={y1} x2={flipX} y2={y1 + boxH} stroke={strokeCol} strokeWidth="1" strokeDasharray="2 2" opacity="0.75" />
                    )}
                    <rect
                      x={flipX}
                      y={y1}
                      width={Math.max(8, x2 - flipX)}
                      height={boxH}
                      fill={fillCol}
                      stroke={strokeCol}
                      strokeWidth="0.8"
                      strokeDasharray={isBreaker ? '4 2' : undefined}
                    >
                      <title>{`${z.label} $${z.low}–$${z.high} (${z.status})`}</title>
                    </rect>
                    {z.mt_50 >= pMin && z.mt_50 <= pMax && (
                      <line x1={flipX} y1={yOf(z.mt_50)} x2={x2} y2={yOf(z.mt_50)} stroke={strokeCol} strokeWidth="0.6" strokeDasharray="2 3" opacity="0.58" />
                    )}
                    {tag && (
                      <g pointerEvents="none">
                        <rect x={tag.x} y={tag.y} width={tag.w} height={tag.h} rx="3" fill="rgba(6, 10, 18, 0.86)" stroke={strokeCol} strokeWidth="0.6" opacity="0.92" />
                        <text x={tag.x + 4} y={tag.y + 9.2} fill={strokeCol} fontSize="8.5" fontFamily="monospace" fontWeight="800">
                          {tag.text}
                        </text>
                      </g>
                    )}
                  </g>
                );
              })}

              {/* FVGs (Candle-Center Anchored + Anchor Dots + 50% CE Line + Micro-Tag) */}
              {fvgs.map((f, fi) => {
                const rawX1 = xOfGlobal(f.start_idx);
                const x1 = Math.max(leftPad, Math.min(chartRight, rawX1));
                const x3 = xOfGlobal(f.created_idx ?? f.start_idx + 2);
                const x2 = chartRight;
                const y1 = Math.max(topPad, yOf(Math.min(pMax, f.high)));
                const y2 = Math.min(H - botPad, yOf(Math.max(pMin, f.low)));
                const boxH = Math.max(3, y2 - y1);
                const isBull = f.side === 'BULL';
                const col = isBull ? '#34d399' : '#fb7185';
                const lbl = f.silver_bullet ? 'SB FVG' : isBull ? 'BISI FVG' : 'SIBI FVG';
                const tag = tryPlaceZoneTag(x1, y1, y1 + boxH, x2, lbl, col);
                return (
                  <g key={`fvg-${fi}`}>
                    <rect
                      x={x1}
                      y={y1}
                      width={Math.max(10, x2 - x1)}
                      height={boxH}
                      fill={isBull ? 'rgba(52, 211, 153, 0.11)' : 'rgba(251, 113, 133, 0.11)'}
                      stroke={col}
                      strokeWidth="0.75"
                    >
                      <title>{`${f.label} $${f.low}–$${f.high} (${f.status})`}</title>
                    </rect>
                    {f.ce_50 >= pMin && f.ce_50 <= pMax && (
                      <line x1={x1} y1={yOf(f.ce_50)} x2={x2} y2={yOf(f.ce_50)} stroke={col} strokeWidth="0.7" strokeDasharray="3 2" opacity="0.7" />
                    )}
                    {rawX1 >= leftPad && rawX1 <= chartRight && (
                      <circle cx={rawX1} cy={isBull ? y1 + boxH : y1} r="2.2" fill={col} opacity="0.9" pointerEvents="none" />
                    )}
                    {x3 >= leftPad && x3 <= chartRight && (
                      <circle cx={x3} cy={isBull ? y1 : y1 + boxH} r="2.2" fill={col} opacity="0.9" pointerEvents="none" />
                    )}
                    {tag && (
                      <g pointerEvents="none">
                        <rect x={tag.x} y={tag.y} width={tag.w} height={tag.h} rx="3" fill="rgba(6, 10, 18, 0.86)" stroke={col} strokeWidth="0.6" opacity="0.92" />
                        <text x={tag.x + 4} y={tag.y + 9.2} fill={col} fontSize="8.5" fontFamily="monospace" fontWeight="800">
                          {tag.text}
                        </text>
                      </g>
                    )}
                  </g>
                );
              })}

              {/* Inverse FVGs (Two-Phase Origin Ghost -> Flip Divider -> Directional Teal/Orange Active IFVG + CE) */}
              {ifvgs.map((f, fi) => {
                const isBull = f.side === 'BULL';
                const col = isBull ? '#2dd4bf' : '#fb923c';
                const fillActive = isBull ? 'rgba(45, 212, 191, 0.14)' : 'rgba(251, 146, 60, 0.14)';
                const fillOrigin = isBull ? 'rgba(251, 113, 133, 0.05)' : 'rgba(52, 211, 153, 0.05)';
                const strokeOrigin = isBull ? 'rgba(251, 113, 133, 0.36)' : 'rgba(52, 211, 153, 0.36)';
                const originIdx = f.origin_start_idx ?? f.start_idx;
                const flipIdx = f.flip_idx ?? f.start_idx;
                const originX = Math.max(leftPad, Math.min(chartRight, xOfGlobal(originIdx)));
                const flipX = Math.max(leftPad, Math.min(chartRight, xOfGlobal(flipIdx)));
                const x2 = chartRight;
                const y1 = Math.max(topPad, yOf(Math.min(pMax, f.high)));
                const y2 = Math.min(H - botPad, yOf(Math.max(pMin, f.low)));
                const boxH = Math.max(4, y2 - y1);
                const midY = y1 + boxH / 2;
                const tag = tryPlaceZoneTag(flipX, y1, y1 + boxH, x2, isBull ? 'BULL IFVG ⇄' : 'BEAR IFVG ⇄', col);
                return (
                  <g key={`ifvg-${fi}`}>
                    {flipX > originX + 2 && (
                      <rect
                        x={originX}
                        y={y1}
                        width={flipX - originX}
                        height={boxH}
                        fill={fillOrigin}
                        stroke={strokeOrigin}
                        strokeWidth="0.65"
                        strokeDasharray="1.5 2.5"
                      >
                        <title>{`Origin ${isBull ? 'Bear' : 'Bull'} FVG inverted on ${f.flip_date || f.start_date}`}</title>
                      </rect>
                    )}
                    <rect
                      x={flipX}
                      y={y1}
                      width={Math.max(10, x2 - flipX)}
                      height={boxH}
                      fill={fillActive}
                      stroke={col}
                      strokeWidth="1.05"
                      strokeDasharray="5 2.5"
                    >
                      <title>{`${f.label} $${f.low}–$${f.high} (${f.status})`}</title>
                    </rect>
                    {f.ce_50 >= pMin && f.ce_50 <= pMax && (
                      <line x1={flipX} y1={yOf(f.ce_50)} x2={x2} y2={yOf(f.ce_50)} stroke={col} strokeWidth="0.7" strokeDasharray="3 2" opacity="0.75" />
                    )}
                    <line x1={flipX} y1={y1} x2={flipX} y2={y1 + boxH} stroke={col} strokeWidth="1.1" strokeDasharray="2 2" opacity="0.88" pointerEvents="none" />
                    <polygon points={`${flipX},${midY - 3.6} ${flipX + 3.6},${midY} ${flipX},${midY + 3.6} ${flipX - 3.6},${midY}`} fill={col} stroke="rgba(6,10,18,0.9)" strokeWidth="0.6" pointerEvents="none" />
                    {tag && (
                      <g pointerEvents="none">
                        <rect x={tag.x} y={tag.y} width={tag.w} height={tag.h} rx="3" fill="rgba(6, 10, 18, 0.9)" stroke={col} strokeWidth="0.7" />
                        <text x={tag.x + 4} y={tag.y + 9.2} fill={col} fontSize="8.5" fontFamily="monospace" fontWeight="900">
                          {tag.text}
                        </text>
                      </g>
                    )}
                  </g>
                );
              })}

              {/* Unicorns (Breaker Frame + Distinct Bull/Bear Hatched Brk∩FVG Confluence Band + CE) */}
              {unicorns.map((u, ui) => {
                const isBull = u.side === 'BULL';
                const col = isBull ? '#c084fc' : '#f0abfc';
                const accent = isBull ? '#34d399' : '#fb7185';
                const originIdx = u.origin_start_idx ?? u.start_idx;
                const flipIdx = u.flip_idx ?? u.start_idx;
                const originX = Math.max(leftPad, Math.min(chartRight, xOfGlobal(originIdx)));
                const flipX = Math.max(leftPad, Math.min(chartRight, xOfGlobal(flipIdx)));
                const x2 = chartRight;
                const by1 = Math.max(topPad, yOf(Math.min(pMax, u.high)));
                const by2 = Math.min(H - botPad, yOf(Math.max(pMin, u.low)));
                const bH = Math.max(4, by2 - by1);

                const hasBand = u.unicorn_low != null && u.unicorn_high != null && u.unicorn_high > u.unicorn_low;
                const uy1 = hasBand ? Math.max(topPad, yOf(Math.min(pMax, u.unicorn_high))) : by1;
                const uy2 = hasBand ? Math.min(H - botPad, yOf(Math.max(pMin, u.unicorn_low))) : by2;
                const uH = Math.max(5, uy2 - uy1);
                const bandStartIdx = hasBand ? Math.min(flipIdx, u.unicorn_fvg_start_idx ?? flipIdx) : flipIdx;
                const bandX1 = Math.max(leftPad, Math.min(chartRight, xOfGlobal(bandStartIdx)));
                const tag = tryPlaceZoneTag(bandX1, uy1, uy1 + uH, x2, isBull ? '🦄 BULL UNI' : '🦄 BEAR UNI', col);

                return (
                  <g key={`uni-${ui}`}>
                    {/* Ghosted Origin OB */}
                    {flipX > originX + 2 && (
                      <rect
                        x={originX}
                        y={by1}
                        width={flipX - originX}
                        height={bH}
                        fill="rgba(168, 85, 247, 0.04)"
                        stroke="rgba(192, 132, 252, 0.32)"
                        strokeWidth="0.65"
                        strokeDasharray="1.5 2.5"
                      >
                        <title>{`Origin OB broken into ${u.label}`}</title>
                      </rect>
                    )}
                    {/* Outer Breaker Frame */}
                    <rect
                      x={flipX}
                      y={by1}
                      width={Math.max(8, x2 - flipX)}
                      height={bH}
                      fill={isBull ? 'rgba(168, 85, 247, 0.06)' : 'rgba(232, 121, 249, 0.06)'}
                      stroke={col}
                      strokeWidth="0.7"
                      strokeDasharray="3 2.5"
                      opacity="0.75"
                    >
                      <title>{`${u.label} Breaker $${u.low}–$${u.high} (${u.status})`}</title>
                    </rect>
                    <line x1={flipX} y1={by1} x2={flipX} y2={by1 + bH} stroke={col} strokeWidth="1" strokeDasharray="2 2" opacity="0.78" pointerEvents="none" />
                    {/* Highlighted Brk∩FVG Unicorn Confluence Band */}
                    <rect
                      x={bandX1}
                      y={uy1}
                      width={Math.max(12, x2 - bandX1)}
                      height={uH}
                      fill={isBull ? 'url(#ict-uni-bull-hatch)' : 'url(#ict-uni-bear-hatch)'}
                      stroke={col}
                      strokeWidth="1.35"
                    >
                      <title>{`${u.label} Overlap $${u.unicorn_low ?? u.low}–$${u.unicorn_high ?? u.high} (${u.status})`}</title>
                    </rect>
                    {u.unicorn_ce != null && u.unicorn_ce >= pMin && u.unicorn_ce <= pMax && (
                      <line x1={bandX1} y1={yOf(u.unicorn_ce)} x2={x2} y2={yOf(u.unicorn_ce)} stroke={accent} strokeWidth="0.9" strokeDasharray="4 2" opacity="0.9" />
                    )}
                    {tag && (
                      <g pointerEvents="none">
                        <rect x={tag.x} y={tag.y} width={tag.w} height={tag.h} rx="3" fill="rgba(6, 10, 18, 0.92)" stroke={col} strokeWidth="0.8" />
                        <text x={tag.x + 4} y={tag.y + 9.2} fill={col} fontSize="8.5" fontFamily="monospace" fontWeight="900">
                          {tag.text}
                        </text>
                      </g>
                    )}
                  </g>
                );
              })}

              {/* Liquidity Pools Lines */}
              {liqPools.map((lp, li) => {
                const x1 = Math.max(leftPad, Math.min(chartRight, xOfGlobal(lp.start_idx ?? 0)));
                const y = yOf(lp.price);
                const isBsl = lp.side === 'BSL';
                const col = isBsl ? '#38bdf8' : '#f472b6';
                return (
                  <line key={`lp-${li}`} x1={x1} y1={y} x2={chartRight} y2={y} stroke={col} strokeWidth="1.05" strokeDasharray="4 3" opacity={lp.swept ? '0.45' : '0.82'}>
                    <title>{`${lp.label} $${lp.price}${lp.swept ? ' (Swept)' : ''}`}</title>
                  </line>
                );
              })}

              {/* Trade Plan In-Range Bracket Lines */}
              {toggles.tradePlan && tp && (
                <g pointerEvents="none">
                  {tp.target_1 >= pMin && tp.target_1 <= pMax && (
                    <line x1={leftPad + chartW * 0.55} y1={yOf(tp.target_1)} x2={chartRight} y2={yOf(tp.target_1)} stroke="#10b981" strokeWidth="1.45" />
                  )}
                  {tp.invalidation_stop >= pMin && tp.invalidation_stop <= pMax && (
                    <line x1={leftPad + chartW * 0.55} y1={yOf(tp.invalidation_stop)} x2={chartRight} y2={yOf(tp.invalidation_stop)} stroke="#f43f5e" strokeWidth="1.45" />
                  )}
                </g>
              )}

              {/* Spot Price Line */}
              {lastSpot >= pMin && lastSpot <= pMax && (
                <line x1={leftPad} y1={yOf(lastSpot)} x2={chartRight} y2={yOf(lastSpot)} stroke="rgba(148,163,184,0.4)" strokeWidth="0.9" strokeDasharray="2 3" pointerEvents="none" />
              )}

              {/* Candlesticks */}
              {visCandles.map((c, ci) => {
                const cx = xOfGlobal(sliceStart + ci);
                const up = c.close >= c.open;
                const col = up ? '#10b981' : '#f43f5e';
                const yHi = yOf(c.high);
                const yLo = yOf(c.low);
                const yTop = yOf(Math.max(c.open, c.close));
                const yBot = yOf(Math.min(c.open, c.close));
                return (
                  <g key={`c-${ci}`}>
                    <line x1={cx} y1={yHi} x2={cx} y2={yLo} stroke={col} strokeWidth="1.2" />
                    <rect x={cx - candleW / 2} y={yTop} width={candleW} height={Math.max(1.8, yBot - yTop)} fill={col} rx="0.6" />
                  </g>
                );
              })}

              {/* BOS / MSS Lines & Dark-Pill Non-Overlapping Badges */}
              {renderedStructs.map((st) => (
                <g key={st.key} pointerEvents="none">
                  <line x1={st.x1} y1={st.y} x2={st.x2} y2={st.y} stroke={st.col} strokeWidth={st.isMss ? '1.4' : '0.95'} strokeDasharray={st.isMss ? undefined : '2 2'} />
                  {st.badge && (
                    <g>
                      <rect x={st.badge.x1} y={st.badge.y1} width={st.badge.width} height={st.badge.height} rx="4" fill="rgba(6, 10, 18, 0.94)" stroke={st.col} strokeWidth="0.9" />
                      <text x={st.badge.cx} y={st.badge.cy + 3.2} textAnchor="middle" fill={st.col} fontSize="9.5" fontFamily="monospace" fontWeight="900">
                        {st.badge.text}
                      </text>
                    </g>
                  )}
                </g>
              ))}

              {/* Liquidity Sweeps (Turtle Soup) Rings & Dark-Pill Non-Overlapping Badges */}
              {renderedSweeps.map((swItem) => (
                <g key={swItem.key} pointerEvents="none">
                  <circle cx={swItem.cx} cy={swItem.wy} r="4.2" fill="none" stroke={swItem.col} strokeWidth="1.5" />
                  {swItem.badge && (
                    <g>
                      <rect x={swItem.badge.x1} y={swItem.badge.y1} width={swItem.badge.width} height={swItem.badge.height} rx="4" fill="rgba(6, 10, 18, 0.94)" stroke={swItem.col} strokeWidth="0.9" />
                      <text x={swItem.badge.cx} y={swItem.badge.cy + 3.2} textAnchor="middle" fill={swItem.col} fontSize="9.5" fontFamily="monospace" fontWeight="900">
                        {swItem.badge.text}
                      </text>
                    </g>
                  )}
                </g>
              ))}

              {/* Off-Scale Target / Stop Indicator Banners */}
              {offScaleBanners.map((b) => (
                <g key={b.key} pointerEvents="none">
                  <rect x={b.x1} y={b.y1} width={b.width} height={b.height} rx="4" fill="rgba(6, 10, 18, 0.95)" stroke={b.col} strokeWidth="1" />
                  <text x={b.cx} y={b.cy + 3.2} textAnchor="middle" fill={b.col} fontSize="9.5" fontFamily="monospace" fontWeight="900">
                    {b.text}
                  </text>
                </g>
              ))}

              {/* Crosshair */}
              {hoverInfo && !isDraggingChart && (
                <g pointerEvents="none">
                  <line x1={hoverInfo.svgX} y1={topPad} x2={hoverInfo.svgX} y2={H - botPad} stroke="rgba(56,189,248,0.45)" strokeWidth="1" strokeDasharray="3 3" />
                  <line x1={leftPad} y1={hoverInfo.svgY} x2={chartRight} y2={hoverInfo.svgY} stroke="rgba(56,189,248,0.45)" strokeWidth="1" strokeDasharray="3 3" />
                </g>
              )}
            </g>

            {/* Right-Margin Zero-Overlap Level Pill Rail */}
            {placedRail.map((p) => {
              const pillX = chartRight + 10;
              const pillW = rightAxisW - 16;
              return (
                <g key={`rail-${p.id}`} pointerEvents="none">
                  {p.drawGuide !== false && (
                    <line
                      x1={chartRight}
                      y1={Math.max(topPad, Math.min(H - botPad, p.rawY))}
                      x2={pillX}
                      y2={p.placedY}
                      stroke={p.color}
                      strokeWidth="0.75"
                      strokeDasharray="2 2"
                      opacity="0.72"
                    />
                  )}
                  <rect
                    x={pillX}
                    y={p.placedY - pillH / 2}
                    width={pillW}
                    height={pillH}
                    rx="4"
                    fill="rgba(6, 10, 18, 0.96)"
                    stroke={p.color}
                    strokeWidth="1"
                  />
                  <text
                    x={pillX + 7}
                    y={p.placedY + 3.5}
                    fill={p.color}
                    fontSize="10"
                    fontFamily="monospace"
                    fontWeight="800"
                  >
                    {_trimLabel(p.text, 22)}
                  </text>
                </g>
              );
            })}

            {/* Bottom Date Labels */}
            {[0, Math.floor(visCandles.length * 0.33), Math.floor(visCandles.length * 0.66), visCandles.length - 1].map((idx) => {
              const c = visCandles[idx];
              if (!c) return null;
              const dtStr = isIntraday ? String(c.date).slice(5, 16) : String(c.date).slice(0, 10);
              const xPos = Math.max(leftPad + 38, Math.min(chartRight - 38, xOfGlobal(sliceStart + idx)));
              return (
                <text key={`dt-${idx}`} x={xPos} y={H - 8} textAnchor="middle" fill="#94a3b8" fontSize="9.5" fontFamily="monospace">
                  {dtStr}
                </text>
              );
            })}
          </svg>
        </div>

        {/* Vertical Price Axis Navigation Bar */}
        <div className="ict-v-nav" data-testid="ict-v-nav" title="Vertical Price Axis Pan & Scale">
          <button
            type="button"
            className="ict-v-btn"
            data-testid="ict-v-up"
            title="Scroll Price View Up"
            onClick={() => setManualY((prev) => {
              const lo = prev ? prev.pMin : pMin;
              const hi = prev ? prev.pMax : pMax;
              const step = (hi - lo) * 0.2;
              return { pMin: lo + step, pMax: hi + step };
            })}
          >
            <ChevronUp size={13} />
          </button>
          <button
            type="button"
            className="ict-v-btn"
            data-testid="ict-v-zin"
            title="Zoom Price Scale In"
            onClick={() => setManualY((prev) => {
              const lo = prev ? prev.pMin : pMin;
              const hi = prev ? prev.pMax : pMax;
              const mid = (lo + hi) / 2;
              const half = Math.max(autoSpan * 0.125, ((hi - lo) * 0.8) / 2);
              return { pMin: mid - half, pMax: mid + half };
            })}
          >
            +
          </button>
          <div
            ref={vTrackRef}
            className="ict-v-track"
            data-testid="ict-v-track"
            title={`Price window $${pMin.toFixed(2)} – $${pMax.toFixed(2)} (Drag or click)`}
            onMouseDown={handleVTrackMouseDown}
          >
            <div
              className="ict-v-thumb"
              data-testid="ict-v-thumb"
              style={{
                top: `${vThumbTopPct.toFixed(2)}%`,
                height: `${vThumbHeightPct.toFixed(2)}%`,
              }}
            />
          </div>
          <button
            type="button"
            className="ict-v-btn"
            data-testid="ict-v-zout"
            title="Zoom Price Scale Out"
            onClick={() => setManualY((prev) => {
              const lo = prev ? prev.pMin : pMin;
              const hi = prev ? prev.pMax : pMax;
              const mid = (lo + hi) / 2;
              const half = Math.min(envSpan / 2, ((hi - lo) * 1.25) / 2);
              return { pMin: mid - half, pMax: mid + half };
            })}
          >
            −
          </button>
          <button
            type="button"
            className="ict-v-btn"
            data-testid="ict-v-down"
            title="Scroll Price View Down"
            onClick={() => setManualY((prev) => {
              const lo = prev ? prev.pMin : pMin;
              const hi = prev ? prev.pMax : pMax;
              const step = (hi - lo) * 0.2;
              return { pMin: lo - step, pMax: hi - step };
            })}
          >
            <ChevronDown size={13} />
          </button>
          <button
            type="button"
            className={`ict-v-btn ict-v-auto ${isManualY ? 'active' : ''}`}
            data-testid="ict-v-auto"
            title="Auto-Fit Price Scale"
            onClick={() => setManualY(null)}
          >
            Auto
          </button>
        </div>
      </div>

      {/* Horizontal Timeframe Navigation Bar (Minimap Scrollbar + Pan + Live Snap) */}
      <div className="ict-h-nav" data-testid="ict-h-nav">
        <button
          type="button"
          className="ict-h-btn"
          data-testid="ict-h-left"
          disabled={clampedPan >= maxPan}
          title="Pan Earlier in History"
          onClick={() => setPanOffsetBars((p) => Math.min(maxPan, p + Math.max(5, Math.round(effCount * 0.25))))}
        >
          <ChevronLeft size={14} />
        </button>

        <div
          ref={hTrackRef}
          className="ict-h-track"
          data-testid="ict-h-track"
          title="Drag or click timeline scrollbar to pan across bars"
          onMouseDown={handleHTrackMouseDown}
        >
          {minimapPts && (
            <svg viewBox="0 0 100 22" preserveAspectRatio="none" className="ict-h-minimap">
              <polyline fill="none" stroke="rgba(148,163,184,0.48)" strokeWidth="1.2" vectorEffect="non-scaling-stroke" points={minimapPts} />
            </svg>
          )}
          <div
            className="ict-h-thumb"
            data-testid="ict-h-thumb"
            style={{
              left: `${hThumbLeftPct.toFixed(2)}%`,
              width: `${hThumbWidthPct.toFixed(2)}%`,
            }}
          />
        </div>

        <button
          type="button"
          className="ict-h-btn"
          data-testid="ict-h-right"
          disabled={clampedPan <= minPan}
          title="Pan Forward"
          onClick={() => setPanOffsetBars((p) => Math.max(minPan, p - Math.max(5, Math.round(effCount * 0.25))))}
        >
          <ChevronRight size={14} />
        </button>

        <button
          type="button"
          className={`ict-h-btn ict-h-live ${isPanned ? 'active' : ''}`}
          data-testid="ict-h-live"
          title="Jump to Latest Live Bar"
          onClick={() => setPanOffsetBars(0)}
        >
          ⏭ Live
        </button>

        <span className="ict-nav-meta" data-testid="ict-nav-meta">
          {sliceStart + 1}–{sliceEnd}/{totalN} · {firstVisDt} → {lastVisDt} · Y:${pMin.toFixed(0)}–${pMax.toFixed(0)}
        </span>
      </div>
    </div>
  );
}

export default function ICTScreener({
  onInspectDeepChart,
  onInspectFootprint,
  onInspectMarketProfile,
  onInspectGex,
  onOpenFundamentals,
}) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState(null);

  const [playbookFilter, setPlaybookFilter] = useState('ALL');
  const [directionFilter, setDirectionFilter] = useState('ALL');
  const [zoneFilter, setZoneFilter] = useState('ALL');
  const [cleanOnly, setCleanOnly] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [lookupInput, setLookupInput] = useState('');
  const [sortBy, setSortBy] = useState('ict_score');
  const [sortDir, setSortDir] = useState('desc');
  const [viewMode, setViewMode] = useState('cards');
  const [visibleLimit, setVisibleLimit] = useState(60);

  const [showBacktest, setShowBacktest] = useState(false);
  const [showInfoGuide, setShowInfoGuide] = useState(false);

  // Detail Modal State
  const [activeTicker, setActiveTicker] = useState(null);
  const [activeTf, setActiveTf] = useState('1D');
  const [detailData, setDetailData] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [isFullChart, setIsFullChart] = useState(false);
  const [zoomBars, setZoomBars] = useState(65);
  const [navResetSeq, setNavResetSeq] = useState(0);
  const [copiedTicket, setCopiedTicket] = useState(false);
  const [riskDollars, setRiskDollars] = useState(() => {
    try {
      const s = Number(localStorage.getItem('ict_risk_usd'));
      return s >= 50 ? s : 500;
    } catch {
      return 500;
    }
  });
  const [toggles, setToggles] = useState({
    fvgs: true,
    ifvgs: true,
    unicorns: true,
    obs: true,
    liquidity: true,
    gaps: true,
    structure: true,
    ote: true,
    tradePlan: true,
    showAll: false,
  });

  const handleRiskChange = (val) => {
    const clean = Math.max(50, Math.min(100000, Number(val) || 500));
    setRiskDollars(clean);
    try {
      localStorage.setItem('ict_risk_usd', String(clean));
    } catch {}
  };

  const fetchSummary = async (force = false) => {
    if (force) setRefreshing(true);
    else setLoading(true);
    setError(null);
    try {
      const res = await fetch(`/api/ict/summary?refresh=${force ? 'true' : 'false'}`);
      if (res.ok) {
        const json = await res.json();
        if (json && Array.isArray(json.stocks) && json.stocks.length > 0) {
          setData(json);
          return;
        }
      }
      const fb = await fetch(`/ict_screener.json?t=${Date.now()}`);
      if (!fb.ok) throw new Error('Failed to load ICT Screener data');
      setData(await fb.json());
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => {
    fetchSummary(false);
  }, []);

  const openModal = async (ticker, tf = '1D') => {
    if (!ticker) return;
    const clean = ticker.toUpperCase().trim();
    setActiveTicker(clean);
    setActiveTf(tf);
    setNavResetSeq((s) => s + 1);
    setDetailLoading(true);
    setDetailData(null);
    try {
      const res = await fetch(`/api/ict/stock_analysis?ticker=${encodeURIComponent(clean)}&timeframe=${encodeURIComponent(tf)}`);
      const json = await res.json();
      if (!res.ok || json.error) throw new Error(json.error || `Failed to load ICT analysis for ${clean}`);
      setDetailData(json);
    } catch (err) {
      setDetailData({ error: err.message });
    } finally {
      setDetailLoading(false);
    }
  };

  const closeModal = () => {
    setActiveTicker(null);
    setDetailData(null);
    setIsFullChart(false);
  };

  useEffect(() => {
    const onKey = (e) => {
      if (e.key === 'Escape') closeModal();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  const stocks = useMemo(() => data?.stocks || [], [data]);
  const posture = data?.market_posture || {};
  const pbCounts = posture?.playbook_counts || {};
  const killzone = data?.killzone || {};
  const backtest = data?.backtest_benchmark || {};

  const filteredStocks = useMemo(() => {
    let list = stocks.filter((s) => {
      if (searchQuery.trim() && !s.ticker.toUpperCase().includes(searchQuery.trim().toUpperCase())) return false;
      if (directionFilter !== 'ALL' && s.direction !== directionFilter) return false;
      if (zoneFilter !== 'ALL' && s.pd_zone !== zoneFilter) return false;
      if (cleanOnly && (s.vetoes || []).length > 0) return false;
      if (playbookFilter === 'A_PLUS_PLUS') return s.grade === 'A++' || s.grade === 'A+';
      if (playbookFilter !== 'ALL') {
        return s.playbook_key === playbookFilter || (s.all_playbooks || []).includes(playbookFilter);
      }
      return true;
    });

    const mult = sortDir === 'asc' ? -1 : 1;
    return [...list].sort((a, b) => {
      if (sortBy === 'ticker') return mult * a.ticker.localeCompare(b.ticker);
      if (sortBy === 'rr') return mult * ((b.trade_plan?.risk_reward_ratio || 0) - (a.trade_plan?.risk_reward_ratio || 0));
      if (sortBy === 'pct_change') return mult * ((b.pct_change || 0) - (a.pct_change || 0));
      if (sortBy === 'dol_dist') return mult * (Math.abs(a.draw_on_liquidity?.dist_pct ?? 99) - Math.abs(b.draw_on_liquidity?.dist_pct ?? 99));
      if (sortBy === 'pos_pct') return mult * ((b.position_pct || 0) - (a.position_pct || 0));
      return mult * ((b.ict_score || 0) - (a.ict_score || 0));
    });
  }, [stocks, playbookFilter, directionFilter, zoneFilter, cleanOnly, searchQuery, sortBy, sortDir]);

  useEffect(() => {
    setVisibleLimit(60);
  }, [playbookFilter, directionFilter, zoneFilter, cleanOnly, searchQuery, sortBy, sortDir]);

  const spotlightStocks = useMemo(() => {
    return [...stocks]
      .filter((s) => (s.grade === 'A++' || s.grade === 'A+') && !(s.vetoes || []).length)
      .sort((a, b) => (b.ict_score || 0) - (a.ict_score || 0) || (b.trade_plan?.risk_reward_ratio || 0) - (a.trade_plan?.risk_reward_ratio || 0))
      .slice(0, 4);
  }, [stocks]);

  const handleSortHeader = (col) => {
    if (sortBy === col) {
      setSortDir((d) => (d === 'desc' ? 'asc' : 'desc'));
    } else {
      setSortBy(col);
      setSortDir(col === 'ticker' || col === 'dol_dist' ? 'asc' : 'desc');
    }
  };

  const sortArrow = (col) => (sortBy === col ? (sortDir === 'desc' ? ' ↓' : ' ↑') : '');

  const gradeBadgeStyle = (grade) => {
    if (grade === 'A++') return { color: '#e9d5ff', borderColor: 'rgba(192,132,252,0.75)', background: 'linear-gradient(135deg, rgba(168,85,247,0.3), rgba(16,185,129,0.28))' };
    if (grade === 'A+') return { color: '#34d399', borderColor: 'rgba(16,185,129,0.6)', background: 'rgba(16,185,129,0.16)' };
    if (grade === 'A') return { color: '#7dd3fc', borderColor: 'rgba(56,189,248,0.55)', background: 'rgba(56,189,248,0.14)' };
    if (grade === 'B') return { color: '#fde68a', borderColor: 'rgba(245,158,11,0.5)', background: 'rgba(245,158,11,0.12)' };
    return { color: '#fda4af', borderColor: 'rgba(244,63,94,0.45)', background: 'rgba(244,63,94,0.12)' };
  };

  const dSum = detailData?.summary || null;
  const dPlan = detailData?.trade_plan || null;

  const computeSizing = (plan, spot) => {
    const ent = Number(spot || plan?.entry_low || 0);
    const stop = Number(plan?.invalidation_stop || 0);
    const psr = Math.max(0.05, Math.abs(ent - stop));
    const shares = ent > 0 ? Math.max(1, Math.floor(riskDollars / psr)) : 0;
    return { shares, posUsd: Math.round(shares * ent), psr };
  };

  const handleCopyTicket = () => {
    if (!dSum || !dPlan) return;
    const sz = computeSizing(dPlan, dSum.price);
    const txt = `🏛️ [ICT SMART MONEY TICKET · ${dSum.direction}] $${dSum.ticker} (${activeTf}) | Score ${dSum.ict_score}/100 (${dSum.grade})
Playbook: ${dSum.playbook_label} | Zone: ${dSum.pd_zone} (${dSum.position_pct}%)
HTF Bias: Weekly ${dSum.weekly_bias} / Daily ${dSum.htf_bias} | AMD: ${dSum.amd_phase}
Entry Zone: ${dPlan.entry_zone} | Invalidation Stop: $${dPlan.invalidation_stop}
T1 DOL (${dPlan.dol_label}): $${dPlan.target_1} (${dPlan.risk_reward_ratio}R) | Runner T2: $${dPlan.target_2}
Size (@ $${riskDollars} Risk): ${sz.shares} shares ($${sz.posUsd.toLocaleString()})
Reason: ${dSum.setup_reason}`;
    navigator.clipboard?.writeText(txt);
    setCopiedTicket(true);
    setTimeout(() => setCopiedTicket(false), 2000);
  };

  return (
    <div className="ict-container">
      {/* 1. HERO & 6-KPI MARKET POSTURE */}
      <div className="ict-hero">
        <div className="ict-hero-top">
          <div className="ict-title-area">
            <h1>
              <Crosshair size={25} color="#38bdf8" /> Institutional ICT Smart Money Terminal
            </h1>
            <div className="ict-subtitle">
              Sweep → Displacement MSS → Discount/Premium FVG, IFVG, Order Block, Breaker/Unicorn &amp; OTE • 300-Stock Backtest Calibrated
              {data?.last_updated && <span style={{ color: '#64748b' }}> • Updated {data.last_updated}</span>}
            </div>
          </div>

          <div className="ict-hero-actions">
            <form
              className="ict-lookup-form"
              onSubmit={(e) => {
                e.preventDefault();
                if (lookupInput.trim()) openModal(lookupInput.trim(), '1D');
              }}
            >
              <Search size={14} color="#38bdf8" />
              <input
                className="ict-lookup-input"
                placeholder="TICKER (NVDA)"
                value={lookupInput}
                onChange={(e) => setLookupInput(e.target.value)}
              />
              <button type="submit" className="ict-lookup-btn">
                Analyze ICT
              </button>
            </form>

            {killzone?.session_label && (
              <span
                className="ict-tag"
                data-testid="ict-killzone-badge"
                style={{
                  color: killzone.is_silver_bullet_window ? '#f0abfc' : '#67e8f9',
                  borderColor: killzone.is_silver_bullet_window ? 'rgba(217,70,239,0.55)' : 'rgba(56,189,248,0.45)',
                  background: killzone.is_silver_bullet_window ? 'rgba(217,70,239,0.16)' : 'rgba(56,189,248,0.12)',
                  padding: '0.36rem 0.65rem',
                }}
              >
                🕐 {killzone.silver_bullet_label || killzone.session_label}
              </span>
            )}

            <button
              type="button"
              data-testid="ict-backtest-toggle"
              className={`ict-pill ${showBacktest ? 'active' : ''}`}
              onClick={() => setShowBacktest((v) => !v)}
            >
              📊 300-Stock Backtest Proof
            </button>

            <button
              type="button"
              className="ict-pill"
              onClick={() => fetchSummary(true)}
              disabled={refreshing}
            >
              <RefreshCw size={13} className={refreshing ? 'spin' : ''} />
              {refreshing ? 'Scanning...' : 'Refresh Scan'}
            </button>

            <button
              type="button"
              className={`ict-pill ${showInfoGuide ? 'active' : ''}`}
              onClick={() => setShowInfoGuide((v) => !v)}
            >
              <Info size={13} /> Info Guide
            </button>
          </div>
        </div>

        {showInfoGuide && (
          <TerminalInfoGuide
            title="ICT Smart Money Concepts & Calibrated Playbooks Guide"
            accentColor="#38bdf8"
            tabs={ICT_GUIDE_TABS}
            onClose={() => setShowInfoGuide(false)}
          />
        )}

        {showBacktest && backtest?.playbooks && (
          <div className="ict-backtest-drawer" data-testid="ict-backtest-drawer">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem' }}>
              <strong style={{ color: '#34d399', fontSize: '0.8rem', fontFamily: 'monospace' }}>
                📊 300-STOCK EMPIRICAL CALIBRATION ({backtest.total_bars?.toLocaleString() || '85,942'} BARS · CAL {backtest.calibrated_at || 'LIVE'})
              </strong>
              <span style={{ fontSize: '0.69rem', color: '#94a3b8', fontFamily: 'monospace' }}>
                Reaction Close Gate + Counter-HTF Short Veto baked into scoring
              </span>
            </div>
            <div className="ict-backtest-grid">
              {Object.entries(backtest.playbooks).map(([k, st]) => (
                <div key={k} className="ict-bt-card">
                  <strong style={{ color: '#7dd3fc' }}>{k.replace(/_/g, ' ')}</strong>
                  {st.long_n != null && (
                    <div style={{ color: '#34d399' }}>
                      LONG (n={st.long_n}): 5D PF {st.long_pf_5d ?? '—'} · WR {st.long_wr_5d ?? st.long_wr_2r ?? '—'}% · Exp {st.long_exp_2r >= 0 ? '+' : ''}{st.long_exp_2r}R
                    </div>
                  )}
                  {st.short_n != null && (
                    <div style={{ color: '#fda4af' }}>
                      SHORT (n={st.short_n}): 5D PF {st.short_pf_5d ?? '—'} · WR {st.short_wr_5d ?? '—'}% · Exp {st.short_exp_2r >= 0 ? '+' : ''}{st.short_exp_2r}R
                    </div>
                  )}
                  <div style={{ color: '#94a3b8', fontSize: '0.65rem' }}>{st.note}</div>
                </div>
              ))}
            </div>
            {backtest.veto_findings && (
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem', fontSize: '0.67rem', color: '#fda4af', fontFamily: 'monospace' }}>
                {Object.entries(backtest.veto_findings).map(([vk, vv]) => (
                  <span key={vk} className="ict-tag" style={{ color: '#fda4af', borderColor: 'rgba(244,63,94,0.4)' }}>
                    🛡 {vk}: {vv}
                  </span>
                ))}
              </div>
            )}
          </div>
        )}

        {/* Killzone & 20-Min Algorithmic Macro Timeline */}
        <KillzoneTimelineBar killzone={killzone} />

        {/* Balanced 6-KPI Strip */}
        <div className="ict-kpi-strip" data-testid="ict-kpi-strip">
          <div className="ict-kpi-card">
            <span className="ict-kpi-label">ICT Market Posture</span>
            <span
              className="ict-kpi-val"
              style={{ color: posture.bias_state === 'BULLISH' ? '#34d399' : posture.bias_state === 'BEARISH' ? '#fb7185' : '#38bdf8' }}
            >
              {posture.bias_state || '—'} · {posture.pct_htf_bullish ?? 0}%
            </span>
            <span className="ict-kpi-sub">{posture.long_count ?? 0}L · {posture.short_count ?? 0}S (&gt;50SMA)</span>
          </div>
          <div className="ict-kpi-card">
            <span className="ict-kpi-label">Dealing Range Split</span>
            <span className="ict-kpi-val" style={{ color: '#7dd3fc' }}>
              {posture.pct_discount ?? 0}% Discount
            </span>
            <span className="ict-kpi-sub">
              {posture.discount_count ?? 0} Disc · {posture.equilibrium_count ?? 0} EQ · {posture.premium_count ?? 0} Prem
            </span>
          </div>
          <div className="ict-kpi-card">
            <span className="ict-kpi-label">ICT 2022 Models</span>
            <span className="ict-kpi-val" style={{ color: '#34d399' }}>{pbCounts.ICT_2022_MODEL ?? 0}</span>
            <span className="ict-kpi-sub">Sweep → MSS → PD Retrace</span>
          </div>
          <div className="ict-kpi-card">
            <span className="ict-kpi-label">Turtle Soups</span>
            <span className="ict-kpi-val" style={{ color: '#38bdf8' }}>{pbCounts.ICT_TURTLE_SOUP ?? 0}</span>
            <span className="ict-kpi-sub">{posture.sweep_count ?? 0} active liquidity sweeps</span>
          </div>
          <div className="ict-kpi-card">
            <span className="ict-kpi-label">IFVG / Unicorn</span>
            <span className="ict-kpi-val" style={{ color: '#c084fc' }}>
              {pbCounts.ICT_IFVG_FLIP ?? 0} / {pbCounts.ICT_UNICORN ?? 0}
            </span>
            <span className="ict-kpi-sub">Aligned IFVGs / Unicorns</span>
          </div>
          <div className="ict-kpi-card">
            <span className="ict-kpi-label">A++/A+ · SMT Div</span>
            <span className="ict-kpi-val" style={{ color: '#fbbf24' }}>
              {posture.a_plus_count ?? 0} <span style={{ color: '#a78bfa', fontSize: '0.84rem' }}>/ {pbCounts.ICT_SMT_DIVERGENCE ?? 0}</span>
            </span>
            <span className="ict-kpi-sub">{posture.clean_a_plus_count ?? posture.a_plus_count ?? 0} clean · {data?.universe_count ?? 0} universe</span>
          </div>
        </div>
      </div>

      {/* 1.5 TOP A++ / A+ INSTITUTIONAL SPOTLIGHT RIBBON */}
      {spotlightStocks.length > 0 && (
        <div className="ict-spotlight" data-testid="ict-spotlight">
          <div className="ict-spotlight-hdr">
            <span>🔥 TOP INSTITUTIONAL CONVICTION SPOTLIGHT (ZERO-VETO A++ / A+)</span>
            <span style={{ color: '#94a3b8', fontSize: '0.68rem' }}>Click any card to open ICT Workbench</span>
          </div>
          <div className="ict-spotlight-grid">
            {spotlightStocks.map((s) => {
              const isLong = s.direction !== 'SHORT';
              const tp = s.trade_plan || {};
              return (
                <button
                  key={`spot-${s.ticker}`}
                  type="button"
                  className="ict-spot-card"
                  onClick={() => openModal(s.ticker, '1D')}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 6 }}>
                    <span style={{ fontFamily: 'monospace', fontWeight: 900, fontSize: '1.02rem', color: '#f8fafc' }}>
                      {s.ticker} <span style={{ fontSize: '0.78rem', color: '#94a3b8', fontWeight: 700 }}>${fmtPx(s.price)}</span>
                    </span>
                    <span className="ict-tag" style={gradeBadgeStyle(s.grade)}>
                      {s.grade} · {s.ict_score}
                    </span>
                  </div>
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
                    <span className="ict-tag" style={{ color: isLong ? '#34d399' : '#fda4af', borderColor: isLong ? 'rgba(16,185,129,0.45)' : 'rgba(244,63,94,0.45)' }}>
                      {isLong ? 'LONG' : 'SHORT'}
                    </span>
                    <span className="ict-tag" style={{ color: s.playbook_color || '#7dd3fc' }}>{s.playbook_short}</span>
                    {s.has_smt && (
                      <span className="ict-tag" style={{ color: '#ddd6fe', borderColor: 'rgba(167,139,250,0.55)', background: 'rgba(139,92,246,0.18)' }}>
                        ⚡ SMT
                      </span>
                    )}
                    {s.has_unicorn && (
                      <span className="ict-tag" style={{ color: '#f0abfc', borderColor: 'rgba(232,121,249,0.5)' }}>
                        🦄 UNI
                      </span>
                    )}
                  </div>
                  <DealingRangeBar pct={s.position_pct} direction={s.direction} compact />
                  <div style={{ display: 'flex', justifyContent: 'space-between', fontFamily: 'monospace', fontSize: '0.67rem', color: '#94a3b8' }}>
                    <span>{s.pd_zone} ({Number(s.position_pct).toFixed(0)}%)</span>
                    <span style={{ color: '#34d399', fontWeight: 800 }}>T1 ${fmtPx(tp.target_1)} ({tp.risk_reward_ratio}R)</span>
                  </div>
                </button>
              );
            })}
          </div>
        </div>
      )}

      {/* 2. FILTERS & VIEW CONTROLS */}
      <div className="ict-controls-bar">
        <div className="ict-filter-row">
          {[
            { id: 'ALL', label: `All Setups (${stocks.length})` },
            { id: 'ICT_2022_MODEL', label: `👑 2022 Model (${pbCounts.ICT_2022_MODEL ?? 0})` },
            { id: 'ICT_TURTLE_SOUP', label: `🪤 Turtle Soup (${pbCounts.ICT_TURTLE_SOUP ?? 0})` },
            { id: 'ICT_IFVG_FLIP', label: `🔄 IFVG Flip (${pbCounts.ICT_IFVG_FLIP ?? 0})` },
            { id: 'ICT_UNICORN', label: `🦄 Unicorn (${pbCounts.ICT_UNICORN ?? 0})` },
            { id: 'ICT_OTE_DISCOUNT', label: `📐 OTE + PD (${pbCounts.ICT_OTE_DISCOUNT ?? 0})` },
            { id: 'ICT_SILVER_BULLET', label: `🎯 Silver Bullet (${pbCounts.ICT_SILVER_BULLET ?? 0})` },
            { id: 'ICT_SMT_DIVERGENCE', label: `⚡ SMT Div (${pbCounts.ICT_SMT_DIVERGENCE ?? 0})` },
            { id: 'A_PLUS_PLUS', label: `🔥 A++/A+ Only (${posture.a_plus_count ?? 0})` },
          ].map((f) => (
            <button
              key={f.id}
              type="button"
              className={`ict-pill ${playbookFilter === f.id ? 'active' : ''}`}
              onClick={() => setPlaybookFilter(f.id)}
            >
              {f.label}
            </button>
          ))}
        </div>

        <div className="ict-filter-row" style={{ justifyContent: 'space-between' }}>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.45rem', alignItems: 'center' }}>
            {['ALL', 'LONG', 'SHORT'].map((dir) => (
              <button
                key={dir}
                type="button"
                className={`ict-pill ${directionFilter === dir ? 'active' : ''}`}
                onClick={() => setDirectionFilter(dir)}
              >
                {dir === 'ALL' ? 'Both Sides' : dir === 'LONG' ? '🟢 LONG' : '🔴 SHORT'}
              </button>
            ))}
            {['ALL', 'DISCOUNT', 'PREMIUM'].map((zn) => (
              <button
                key={zn}
                type="button"
                className={`ict-pill ${zoneFilter === zn ? 'active' : ''}`}
                onClick={() => setZoneFilter(zn)}
              >
                {zn === 'ALL' ? 'All Zones' : zn}
              </button>
            ))}
            <button
              type="button"
              className={`ict-pill ${cleanOnly ? 'active' : ''}`}
              onClick={() => setCleanOnly((v) => !v)}
              title="Hide setups carrying any risk veto"
            >
              🛡 Clean Only
            </button>
          </div>

          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem', alignItems: 'center' }}>
            <input
              type="text"
              placeholder="Filter ticker..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              style={{
                background: 'rgba(6,10,18,0.88)',
                border: '1px solid rgba(148,163,184,0.28)',
                borderRadius: 7,
                padding: '0.34rem 0.65rem',
                color: '#f8fafc',
                fontFamily: 'monospace',
                fontSize: '0.74rem',
                width: 160,
              }}
            />
            <select
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value)}
              style={{
                background: 'rgba(6,10,18,0.88)',
                border: '1px solid rgba(148,163,184,0.28)',
                borderRadius: 7,
                padding: '0.34rem 0.55rem',
                color: '#cbd5e1',
                fontFamily: 'monospace',
                fontSize: '0.73rem',
              }}
            >
              <option value="ict_score">Sort: ICT Score</option>
              <option value="rr">Sort: Risk:Reward</option>
              <option value="dol_dist">Sort: Nearest DOL</option>
              <option value="pct_change">Sort: 1D Change %</option>
            </select>
            <button
              type="button"
              className={`ict-pill ${viewMode === 'cards' ? 'active' : ''}`}
              onClick={() => setViewMode('cards')}
            >
              <LayoutGrid size={13} /> Cards
            </button>
            <button
              type="button"
              className={`ict-pill ${viewMode === 'table' ? 'active' : ''}`}
              onClick={() => setViewMode('table')}
            >
              <TableIcon size={13} /> Table
            </button>
          </div>
        </div>
      </div>

      {/* 3. RESULTS */}
      {error && (
        <div style={{ padding: '1rem', borderRadius: 10, border: '1px solid rgba(244,63,94,0.5)', color: '#fda4af', fontFamily: 'monospace' }}>
          Error: {error}
        </div>
      )}

      {loading && !data ? (
        <div style={{ padding: '3rem', textAlign: 'center', color: '#94a3b8', fontFamily: 'monospace' }}>
          Scanning liquid equities for ICT sweeps, FVGs, IFVGs, Order Blocks, and Breakers...
        </div>
      ) : viewMode === 'cards' ? (
        <>
          <div className="ict-cards-grid" data-testid="ict-cards-grid">
            {filteredStocks.slice(0, visibleLimit).map((s) => {
              const tp = s.trade_plan || {};
              const dol = s.draw_on_liquidity || {};
              const hasVeto = (s.vetoes || []).length > 0;
              const gStyle = gradeBadgeStyle(s.grade);
              const isLong = s.direction !== 'SHORT';
              return (
                <div key={s.ticker} className={`ict-card ${hasVeto ? 'ict-card-veto' : ''}`} data-testid="ict-card">
                  <div className="ict-card-top">
                    <div style={{ minWidth: 0 }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem', flexWrap: 'wrap' }}>
                        <span className="ict-card-ticker">{s.ticker}</span>
                        <span style={{ fontFamily: 'monospace', fontWeight: 800, color: '#e2e8f0', fontSize: '0.92rem' }}>
                          ${fmtPx(s.price)}
                        </span>
                        <span style={{ fontFamily: 'monospace', fontWeight: 800, fontSize: '0.74rem', color: s.pct_change >= 0 ? '#10b981' : '#f43f5e' }}>
                          {fmtSignedPct(s.pct_change)}
                        </span>
                      </div>
                      <div style={{ fontSize: '0.71rem', color: '#94a3b8', fontFamily: 'monospace', marginTop: 3, lineHeight: 1.35 }}>
                        Vol {(Number(s.avg_daily_vol_50d || 0) / 1e6).toFixed(1)}M/d · RVOL {s.rvol}x · DOL {dol.target_label} ${fmtPx(dol.target_price)}
                      </div>
                    </div>
                    <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-end', gap: 4, flexShrink: 0 }}>
                      <span className="ict-tag" style={gStyle}>
                        {s.grade} · {s.ict_score}/100
                      </span>
                      <span
                        className="ict-tag"
                        style={{
                          color: isLong ? '#34d399' : '#fda4af',
                          borderColor: isLong ? 'rgba(16,185,129,0.45)' : 'rgba(244,63,94,0.45)',
                        }}
                      >
                        {isLong ? '🟢 LONG' : '🔴 SHORT'}
                      </span>
                    </div>
                  </div>

                  {/* Badges */}
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.32rem' }}>
                    <span className="ict-tag" style={{ color: s.playbook_color || '#7dd3fc', borderColor: `${s.playbook_color || '#38bdf8'}55` }}>
                      {s.playbook_short}
                    </span>
                    <span
                      className="ict-tag"
                      style={{
                        color: s.pd_zone === 'DISCOUNT' ? '#34d399' : s.pd_zone === 'PREMIUM' ? '#fda4af' : '#fde68a',
                      }}
                    >
                      {s.pd_zone} ({Number(s.position_pct).toFixed(1)}%)
                    </span>
                    <span className="ict-tag" style={{ color: s.htf_aligned ? '#6ee7b7' : '#fbbf24' }}>
                      HTF {s.htf_bias}
                    </span>
                    {s.has_smt && (
                      <span
                        className="ict-tag"
                        title={s.smt_divergence?.detail}
                        style={{
                          color: '#ddd6fe',
                          borderColor: 'rgba(167,139,250,0.58)',
                          background: 'rgba(139,92,246,0.18)',
                        }}
                      >
                        ⚡ {s.smt_type === 'BULL_SMT' ? 'BULL SMT' : 'BEAR SMT'}
                      </span>
                    )}
                    <span className="ict-tag" style={{ color: '#94a3b8' }}>
                      {s.latest_structure}
                    </span>
                    {(s.vetoes || []).map((v, vi) => (
                      <span key={vi} className="ict-tag" style={{ color: '#fda4af', borderColor: 'rgba(244,63,94,0.55)', background: 'rgba(244,63,94,0.14)' }}>
                        ⚠ {v.replace(/_/g, ' ')}
                      </span>
                    ))}
                  </div>

                  {/* Dealing Range Bar + Mini Sparkline */}
                  <DealingRangeBar pct={s.position_pct} direction={s.direction} />
                  <div>
                    <IctMiniSparkline spark={s.sparkline} direction={s.direction} />
                    {s.sparkline && (
                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.67rem', fontFamily: 'monospace', color: '#94a3b8', marginTop: 4, padding: '0 2px' }}>
                        <span style={{ color: '#fbbf24' }}>EQ ${fmtPx(s.sparkline.eq_50)}</span>
                        <span style={{ color: '#fb7185' }}>Stop ${fmtPx(s.sparkline.stop_price)}</span>
                        <span style={{ color: '#38bdf8' }}>T1 ${fmtPx(s.sparkline.dol_price)}</span>
                      </div>
                    )}
                  </div>

                  {/* Setup Reason */}
                  <div className="ict-reason-box" title={s.setup_reason}>
                    <strong style={{ color: '#7dd3fc' }}>Why: </strong>{s.setup_reason}
                  </div>

                  {/* Trade Plan 3-Column Strip */}
                  <div className="ict-trade-strip">
                    <div>
                      <div className="ict-trade-k">ENTRY ZONE</div>
                      <div className="ict-trade-v" style={{ color: '#e2e8f0' }}>${fmtPx(tp.entry_low)}–${fmtPx(tp.entry_high)}</div>
                    </div>
                    <div>
                      <div className="ict-trade-k">STOP LOSS</div>
                      <div className="ict-trade-v" style={{ color: '#fb7185' }}>${fmtPx(tp.invalidation_stop)}</div>
                    </div>
                    <div>
                      <div className="ict-trade-k">T1 DOL ({tp.risk_reward_ratio}R)</div>
                      <div className="ict-trade-v" style={{ color: '#34d399' }}>${fmtPx(tp.target_1)}</div>
                    </div>
                  </div>

                  {/* Single-Row Actions */}
                  <div className="ict-card-actions">
                    <button
                      type="button"
                      className="ict-btn-primary"
                      data-testid="ict-inspect-btn"
                      onClick={() => openModal(s.ticker, '1D')}
                    >
                      <Activity size={13} /> Inspect Workbench
                    </button>
                    {onInspectFootprint && (
                      <button type="button" className="ict-btn-secondary" title="Open Footprint Chart" onClick={() => onInspectFootprint(s.ticker)}>
                        👣 FP
                      </button>
                    )}
                    {onInspectMarketProfile && (
                      <button type="button" className="ict-btn-secondary" title="Open Market Profile" onClick={() => onInspectMarketProfile(s.ticker)}>
                        📊 MP
                      </button>
                    )}
                    {onInspectDeepChart && (
                      <button type="button" className="ict-btn-secondary" title="Open Deep Chart" onClick={() => onInspectDeepChart(s.ticker)}>
                        📈 Chart
                      </button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>

          <div className="ict-pagination-bar" data-testid="ict-pagination-bar">
            <span>
              Showing <strong style={{ color: '#f8fafc' }}>{Math.min(visibleLimit, filteredStocks.length)}</strong> of <strong style={{ color: '#7dd3fc' }}>{filteredStocks.length}</strong> matching setups
              {filteredStocks.length !== stocks.length && ` (filtered from ${stocks.length})`}
            </span>
            {visibleLimit < filteredStocks.length && (
              <div style={{ display: 'flex', gap: '0.45rem' }}>
                <button type="button" className="ict-pill" onClick={() => setVisibleLimit((v) => v + 60)}>
                  Load More (+60)
                </button>
                <button type="button" className="ict-pill" onClick={() => setVisibleLimit(filteredStocks.length)}>
                  Show All ({filteredStocks.length})
                </button>
              </div>
            )}
          </div>
        </>
      ) : (
        <>
          <div className="ict-table-wrap">
            <table className="ict-table">
              <thead>
                <tr>
                  <th className="sortable" onClick={() => handleSortHeader('ticker')}>Ticker{sortArrow('ticker')}</th>
                  <th className="sortable" onClick={() => handleSortHeader('pct_change')}>Price / 1D{sortArrow('pct_change')}</th>
                  <th className="sortable" onClick={() => handleSortHeader('ict_score')}>Side &amp; Score{sortArrow('ict_score')}</th>
                  <th>Playbook / SMT</th>
                  <th className="sortable" onClick={() => handleSortHeader('pos_pct')}>Dealing Range{sortArrow('pos_pct')}</th>
                  <th className="sortable" onClick={() => handleSortHeader('dol_dist')}>DOL Target{sortArrow('dol_dist')}</th>
                  <th className="sortable" onClick={() => handleSortHeader('rr')}>Entry / Stop / T1{sortArrow('rr')}</th>
                  <th>Why Triggered</th>
                </tr>
              </thead>
              <tbody>
                {filteredStocks.slice(0, Math.max(visibleLimit, 120)).map((s) => {
                  const tp = s.trade_plan || {};
                  const dol = s.draw_on_liquidity || {};
                  return (
                    <tr key={s.ticker} onClick={() => openModal(s.ticker, '1D')} style={{ cursor: 'pointer' }}>
                      <td><strong style={{ color: '#38bdf8' }}>{s.ticker}</strong></td>
                      <td style={{ whiteSpace: 'nowrap' }}>
                        ${fmtPx(s.price)}{' '}
                        <span style={{ color: s.pct_change >= 0 ? '#10b981' : '#f43f5e' }}>
                          ({fmtSignedPct(s.pct_change)})
                        </span>
                      </td>
                      <td style={{ whiteSpace: 'nowrap' }}>
                        <span style={{ color: s.direction === 'LONG' ? '#34d399' : '#fb7185' }}>{s.direction}</span> · {s.grade} ({s.ict_score})
                      </td>
                      <td style={{ whiteSpace: 'nowrap' }}>
                        {s.playbook_short}
                        {s.has_smt && <span style={{ color: '#c4b5fd', marginLeft: 5 }}>⚡SMT</span>}
                      </td>
                      <td>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                          <DealingRangeBar pct={s.position_pct} direction={s.direction} compact />
                          <span style={{ fontSize: '0.66rem', color: '#94a3b8', whiteSpace: 'nowrap' }}>{Number(s.position_pct).toFixed(0)}% · {s.htf_bias}</span>
                        </div>
                      </td>
                      <td style={{ whiteSpace: 'nowrap' }}>{dol.target_label} ${fmtPx(dol.target_price)}</td>
                      <td style={{ whiteSpace: 'nowrap' }}>${fmtPx(tp.entry_low)}–${fmtPx(tp.entry_high)} | S:${fmtPx(tp.invalidation_stop)} | T:${fmtPx(tp.target_1)} ({tp.risk_reward_ratio}R)</td>
                      <td style={{ maxWidth: 300, color: '#94a3b8' }}>{s.setup_reason}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <div className="ict-pagination-bar">
            <span>Showing <strong style={{ color: '#f8fafc' }}>{Math.min(Math.max(visibleLimit, 120), filteredStocks.length)}</strong> of <strong style={{ color: '#7dd3fc' }}>{filteredStocks.length}</strong> matching setups</span>
          </div>
        </>
      )}

      {/* 4. INTERACTIVE ICT WORKBENCH MODAL */}
      {activeTicker && createPortal(
        <div className={`ict-modal-overlay ${isFullChart ? 'ict-overlay-full' : ''}`} onClick={closeModal}>
          <div className={`ict-modal ${isFullChart ? 'ict-modal-full' : ''}`} data-testid="ict-workbench-modal" onClick={(e) => e.stopPropagation()}>
            <div className="ict-modal-header">
              <div>
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem', flexWrap: 'wrap' }}>
                  <h2 style={{ margin: 0, fontSize: '1.3rem', fontFamily: 'monospace', color: '#38bdf8' }}>
                    {activeTicker} — Institutional ICT Workbench ({activeTf})
                  </h2>
                  {dSum && (
                    <span className="ict-tag" style={gradeBadgeStyle(dSum.grade)}>
                      {dSum.direction} · {dSum.playbook_short} · {dSum.grade} ({dSum.ict_score}/100)
                    </span>
                  )}
                  {detailData?.killzone && (
                    <span className="ict-tag" style={{ color: '#c4b5fd', borderColor: 'rgba(196,181,253,0.45)' }}>
                      🕐 {detailData.killzone.silver_bullet_label || detailData.killzone.session_label}
                    </span>
                  )}
                </div>
                {dSum && (
                  <div style={{ fontSize: '0.74rem', color: '#94a3b8', marginTop: 3, fontFamily: 'monospace' }}>
                    Price ${fmtPx(dSum.price)} ({fmtSignedPct(dSum.pct_change)}) • ATR14 ${fmtPx(dSum.atr14)} • RVOL {dSum.rvol}x • Zone: {dSum.pd_zone} ({Number(dSum.position_pct).toFixed(1)}%) • {dSum.amd_label}
                  </div>
                )}
              </div>

              <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', flexWrap: 'wrap' }}>
                {['1W', '1D', '4H', '1H', '15m', '5m'].map((tf) => (
                  <button
                    key={tf}
                    type="button"
                    data-testid={`ict-tf-${tf}`}
                    className={`ict-pill ${activeTf === tf ? 'active' : ''}`}
                    onClick={() => openModal(activeTicker, tf)}
                  >
                    {tf}
                  </button>
                ))}
                {onInspectFootprint && (
                  <button type="button" className="ict-pill" onClick={() => { closeModal(); onInspectFootprint(activeTicker); }}>
                    👣 Footprint
                  </button>
                )}
                {onInspectMarketProfile && (
                  <button type="button" className="ict-pill" onClick={() => { closeModal(); onInspectMarketProfile(activeTicker); }}>
                    📊 Profile
                  </button>
                )}
                {onInspectGex && (
                  <button type="button" className="ict-pill" onClick={() => { closeModal(); onInspectGex(activeTicker); }}>
                    ⚡ GEX
                  </button>
                )}
                {onInspectDeepChart && (
                  <button type="button" className="ict-pill" onClick={() => { closeModal(); onInspectDeepChart(activeTicker); }}>
                    📈 Deep Chart
                  </button>
                )}
                {onOpenFundamentals && (
                  <button type="button" className="ict-pill" onClick={() => { closeModal(); onOpenFundamentals(activeTicker); }}>
                    📑 Fundamentals
                  </button>
                )}
                <button type="button" className="ict-pill" onClick={closeModal} aria-label="Close modal">
                  <X size={15} />
                </button>
              </div>
            </div>

            {detailLoading ? (
              <div style={{ padding: '4rem', textAlign: 'center', color: '#94a3b8', fontFamily: 'monospace' }}>
                Loading {activeTicker} ({activeTf}) PD arrays, liquidity pools &amp; structure...
              </div>
            ) : detailData?.error ? (
              <div style={{ padding: '2rem', color: '#fda4af', fontFamily: 'monospace' }}>
                {detailData.error}
              </div>
            ) : detailData && (
              <div className="ict-modal-grid" style={isFullChart ? { gridTemplateColumns: '1fr' } : undefined}>
                {/* Left Chart Panel */}
                <div className="ict-panel" style={{ display: 'flex', flexDirection: 'column', gap: '0.65rem' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.4rem' }}>
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.35rem' }}>
                      {[
                        { key: 'fvgs', label: 'FVGs / CE' },
                        { key: 'ifvgs', label: 'IFVGs' },
                        { key: 'unicorns', label: '🦄 Unicorns' },
                        { key: 'obs', label: 'OBs / Breakers' },
                        { key: 'liquidity', label: 'Liquidity & Sweeps' },
                        { key: 'gaps', label: 'NWOG / NDOG' },
                        { key: 'structure', label: 'BOS / MSS' },
                        { key: 'ote', label: 'EQ & OTE 62–79%' },
                        { key: 'tradePlan', label: 'Trade Plan' },
                        { key: 'showAll', label: 'All Zones' },
                      ].map((tg) => (
                        <button
                          key={tg.key}
                          type="button"
                          className={`ict-pill ${toggles[tg.key] ? 'active' : ''}`}
                          style={{ padding: '0.24rem 0.52rem', fontSize: '0.68rem' }}
                          onClick={() => setToggles((prev) => ({ ...prev, [tg.key]: !prev[tg.key] }))}
                        >
                          {tg.label}
                        </button>
                      ))}
                    </div>

                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.35rem' }}>
                      <button type="button" className="ict-pill" style={{ padding: '0.24rem 0.48rem' }} onClick={() => setZoomBars((z) => Math.max(25, z - 20))} title="Zoom In Horizontal">
                        <ZoomIn size={13} />
                      </button>
                      <button type="button" className="ict-pill" style={{ padding: '0.24rem 0.48rem' }} onClick={() => setZoomBars((z) => Math.min(Math.max(180, detailData?.candles?.length || 180), z + 20))} title="Zoom Out Horizontal">
                        <ZoomOut size={13} />
                      </button>
                      <button type="button" className="ict-pill" style={{ padding: '0.24rem 0.48rem' }} onClick={() => { setZoomBars(65); setNavResetSeq((s) => s + 1); }} title="Reset View">
                        <RotateCcw size={13} />
                      </button>
                      <button type="button" className={`ict-pill ${isFullChart ? 'active' : ''}`} style={{ padding: '0.24rem 0.55rem' }} onClick={() => setIsFullChart((v) => !v)}>
                        {isFullChart ? <><Minimize2 size={13} /> Exit Full</> : <><Maximize2 size={13} /> Full Chart</>}
                      </button>
                    </div>
                  </div>

                  <IctInteractiveChart
                    data={detailData}
                    toggles={toggles}
                    zoomBars={zoomBars}
                    onZoomBarsChange={setZoomBars}
                    resetSeq={navResetSeq}
                    isFullChart={isFullChart}
                  />

                  {/* Compact PD Array Visual Legend */}
                  <div
                    style={{
                      display: 'flex',
                      flexWrap: 'wrap',
                      gap: '0.65rem',
                      alignItems: 'center',
                      fontSize: '0.66rem',
                      fontFamily: 'monospace',
                      color: '#94a3b8',
                      padding: '0.15rem 0.25rem 0 0.25rem',
                    }}
                  >
                    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                      <span style={{ width: 10, height: 8, background: 'rgba(52,211,153,0.18)', border: '1px solid #34d399', borderRadius: 2 }} />
                      BISI FVG (50% CE)
                    </span>
                    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                      <span style={{ width: 10, height: 8, background: 'rgba(251,113,133,0.18)', border: '1px solid #fb7185', borderRadius: 2 }} />
                      SIBI FVG (50% CE)
                    </span>
                    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                      <span style={{ width: 10, height: 8, background: 'rgba(45,212,191,0.18)', border: '1px dashed #2dd4bf', borderRadius: 2 }} />
                      Bull IFVG ⇄
                    </span>
                    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                      <span style={{ width: 10, height: 8, background: 'rgba(251,146,60,0.18)', border: '1px dashed #fb923c', borderRadius: 2 }} />
                      Bear IFVG ⇄
                    </span>
                    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                      <span style={{ width: 12, height: 8, background: 'repeating-linear-gradient(45deg, rgba(168,85,247,0.32), rgba(168,85,247,0.32) 2px, rgba(52,211,153,0.45) 2px, rgba(52,211,153,0.45) 4px)', border: '1px solid #c084fc', borderRadius: 2 }} />
                      🦄 Unicorn (Brk∩FVG)
                    </span>
                    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                      <span style={{ width: 10, height: 8, background: 'rgba(56,189,248,0.15)', border: '1px dashed #38bdf8', borderRadius: 2 }} />
                      Breaker / OB
                    </span>
                  </div>

                  {/* Setup Reason + Price-Ordered PD Array Ladder */}
                  {dSum?.setup_reason && (
                    <div className="ict-reason-box" style={{ WebkitLineClamp: 'unset' }}>
                      <strong style={{ color: '#7dd3fc' }}>Setup Trigger &amp; Thesis: </strong>{dSum.setup_reason}
                    </div>
                  )}

                  {(() => {
                    const spotPx = Number(dSum?.price || 0);
                    const sortedLadder = [...(detailData.pd_inventory || [])].sort((a, b) => Number(b.price) - Number(a.price));
                    const overhead = sortedLadder.filter((r) => Number(r.price) > spotPx);
                    const underfoot = sortedLadder.filter((r) => Number(r.price) <= spotPx);
                    const renderLadderRow = (row, idx, cls) => (
                      <div key={`${cls}-${idx}`} className={`ict-ladder-row ${cls}`}>
                        <span style={{ color: row.side === 'BULL' || row.side === 'BSL' ? '#34d399' : '#fda4af', fontWeight: 800, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                          {row.kind}
                        </span>
                        <span style={{ color: '#e2e8f0', whiteSpace: 'nowrap' }}>{row.zone}</span>
                        <span style={{ color: row.status === 'FRESH' || row.status === 'UNFILLED' || row.status === 'RETESTING' ? '#fde68a' : '#94a3b8', fontSize: '0.64rem', whiteSpace: 'nowrap' }}>
                          {row.status}
                        </span>
                        <span style={{ color: row.dist_pct >= 0 ? '#7dd3fc' : '#f472b6', fontWeight: 700, whiteSpace: 'nowrap' }}>
                          {fmtSignedPct(row.dist_pct)}
                        </span>
                        <span style={{ color: '#94a3b8', fontSize: '0.64rem', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                          {row.role}
                        </span>
                      </div>
                    );
                    return (
                      <div>
                        <div style={{ fontSize: '0.7rem', fontWeight: 800, color: '#94a3b8', fontFamily: 'monospace', marginBottom: '0.3rem' }}>
                          VERTICAL PRICE-ORDERED PD ARRAY LADDER ({sortedLadder.length} LEVELS AROUND SPOT)
                        </div>
                        <div className="ict-ladder-wrap" data-testid="ict-pd-ladder">
                          <div className="ict-ladder-hdr" style={{ color: '#fda4af' }}>
                            <span>▲ OVERHEAD PREMIUM / BSL MAGNETS ({overhead.length})</span>
                            <span>DIST FROM SPOT</span>
                          </div>
                          {overhead.length ? overhead.map((r, i) => renderLadderRow(r, i, 'above')) : (
                            <div style={{ padding: '0.25rem 0.5rem', color: '#64748b', fontSize: '0.66rem' }}>No overhead PD arrays in range</div>
                          )}
                          <div className="ict-ladder-spot">
                            <span>● LIVE SPOT</span>
                            <span>${fmtPx(spotPx)} · {dSum?.pd_zone} ({Number(dSum?.position_pct || 0).toFixed(1)}%)</span>
                          </div>
                          <div className="ict-ladder-hdr" style={{ color: '#6ee7b7' }}>
                            <span>▼ UNDERFOOT DISCOUNT / SSL SUPPORT ({underfoot.length})</span>
                            <span>DIST FROM SPOT</span>
                          </div>
                          {underfoot.length ? underfoot.map((r, i) => renderLadderRow(r, i, 'below')) : (
                            <div style={{ padding: '0.25rem 0.5rem', color: '#64748b', fontSize: '0.66rem' }}>No underfoot PD arrays in range</div>
                          )}
                        </div>
                      </div>
                    );
                  })()}
                </div>

                {/* Right Execution Panel */}
                {!isFullChart && (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '0.62rem' }}>
                    {/* MTF Alignment, Dealing Range, SMT & Opening Gaps */}
                    <div className="ict-panel" style={{ display: 'flex', flexDirection: 'column', gap: '0.48rem' }}>
                      <div style={{ fontSize: '0.73rem', fontWeight: 900, color: '#38bdf8', fontFamily: 'monospace' }}>
                        🧭 MTF BIAS, DEALING RANGE, SMT &amp; GAPS
                      </div>
                      {Array.isArray(detailData.mtf_matrix) && detailData.mtf_matrix.length > 0 && (
                        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', gap: '0.35rem', fontFamily: 'monospace', fontSize: '0.66rem' }}>
                          {detailData.mtf_matrix.map((row) => (
                            <div key={row.tf} style={{ padding: '0.3rem 0.42rem', borderRadius: 6, background: 'rgba(6,10,18,0.82)', border: '1px solid rgba(148,163,184,0.18)', textAlign: 'center' }}>
                              <div style={{ color: '#94a3b8', fontSize: '0.58rem', fontWeight: 800 }}>{row.tf.toUpperCase()}</div>
                              <div style={{ fontWeight: 900, color: row.bias === 'BULLISH' ? '#34d399' : row.bias === 'BEARISH' ? '#fb7185' : '#fbbf24' }}>{row.bias}</div>
                            </div>
                          ))}
                        </div>
                      )}
                      <DealingRangeBar pct={dSum?.position_pct} direction={dSum?.direction} />
                      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.38rem', fontFamily: 'monospace', fontSize: '0.7rem' }}>
                        <div className="ict-kpi-card" style={{ padding: '0.38rem 0.55rem' }}>
                          <span className="ict-kpi-label">50% EQ · Zone</span>
                          <strong style={{ color: dSum?.pd_zone === 'DISCOUNT' ? '#34d399' : '#fda4af' }}>
                            ${fmtPx(detailData.dealing_range?.equilibrium_50)} · {dSum?.pd_zone}
                          </strong>
                        </div>
                        <div className="ict-kpi-card" style={{ padding: '0.38rem 0.55rem' }}>
                          <span className="ict-kpi-label">Bull / Bear OTE 70.5%</span>
                          <strong style={{ color: '#fcd34d' }}>
                            ${fmtPx(detailData.dealing_range?.bull_ote_mid)} / ${fmtPx(detailData.dealing_range?.bear_ote_mid)}
                          </strong>
                        </div>
                        <div className="ict-kpi-card" style={{ padding: '0.38rem 0.55rem' }}>
                          <span className="ict-kpi-label">Weekly Open / AMD</span>
                          <strong style={{ color: '#7dd3fc' }}>
                            ${fmtPx(detailData.amd_power_of_3?.weekly_open)} ({fmtSignedPct(detailData.amd_power_of_3?.vs_weekly_open_pct)})
                          </strong>
                        </div>
                        <div className="ict-kpi-card" style={{ padding: '0.38rem 0.55rem' }} title={detailData.smt_divergence?.detail}>
                          <span className="ict-kpi-label">SMT vs SPY/QQQ</span>
                          <strong style={{ color: detailData.smt_divergence?.type === 'BULL_SMT' ? '#34d399' : detailData.smt_divergence?.type === 'BEAR_SMT' ? '#fda4af' : '#94a3b8' }}>
                            {detailData.smt_divergence?.type === 'NONE' ? 'Aligned' : detailData.smt_divergence?.label}
                          </strong>
                        </div>
                      </div>
                      {(detailData.opening_gaps?.nwog || detailData.opening_gaps?.ndog) && (
                        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.32rem' }}>
                          {detailData.opening_gaps?.nwog && (
                            <span className="ict-tag" style={{ color: '#c4b5fd', borderColor: 'rgba(167,139,250,0.45)', fontSize: '0.62rem' }}>
                              NWOG ${fmtPx(detailData.opening_gaps.nwog.low)}–${fmtPx(detailData.opening_gaps.nwog.high)} ({detailData.opening_gaps.nwog.status})
                            </span>
                          )}
                          {detailData.opening_gaps?.ndog && (
                            <span className="ict-tag" style={{ color: '#7dd3fc', borderColor: 'rgba(56,189,248,0.45)', fontSize: '0.62rem' }}>
                              NDOG ${fmtPx(detailData.opening_gaps.ndog.low)}–${fmtPx(detailData.opening_gaps.ndog.high)} ({detailData.opening_gaps.ndog.status})
                            </span>
                          )}
                        </div>
                      )}
                    </div>

                    {/* Execution Trade Plan & $RISK Sizer */}
                    {dPlan && (() => {
                      const sz = computeSizing(dPlan, dSum?.price);
                      return (
                        <div className="ict-panel">
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.4rem' }}>
                            <strong style={{ fontSize: '0.73rem', color: '#34d399', fontFamily: 'monospace' }}>
                              🎯 EXECUTION PLAN ({dPlan.direction})
                            </strong>
                            <button type="button" className="ict-pill" style={{ padding: '0.18rem 0.46rem', fontSize: '0.65rem' }} onClick={handleCopyTicket}>
                              {copiedTicket ? <><Check size={12} /> Copied</> : <><Copy size={12} /> Copy Ticket</>}
                            </button>
                          </div>
                          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.38rem', fontFamily: 'monospace', fontSize: '0.7rem' }}>
                            <div className="ict-kpi-card" style={{ padding: '0.38rem 0.55rem' }}>
                              <span className="ict-kpi-label">Entry Zone</span>
                              <strong>${fmtPx(dPlan.entry_low)} – ${fmtPx(dPlan.entry_high)}</strong>
                            </div>
                            <div className="ict-kpi-card" style={{ padding: '0.38rem 0.55rem' }}>
                              <span className="ict-kpi-label">Invalidation Stop</span>
                              <strong style={{ color: '#fb7185' }}>${fmtPx(dPlan.invalidation_stop)} ({Number(dPlan.risk_pct).toFixed(2)}%)</strong>
                            </div>
                            <div className="ict-kpi-card" style={{ padding: '0.38rem 0.55rem' }}>
                              <span className="ict-kpi-label">T1 DOL ({dPlan.risk_reward_ratio}R)</span>
                              <strong style={{ color: '#34d399' }}>${fmtPx(dPlan.target_1)}</strong>
                            </div>
                            <div className="ict-kpi-card" style={{ padding: '0.38rem 0.55rem' }}>
                              <span className="ict-kpi-label">Runner T2 DOL</span>
                              <strong style={{ color: '#10b981' }}>${fmtPx(dPlan.target_2)}</strong>
                            </div>
                          </div>

                          {/* $RISK Live Share Sizer */}
                          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '0.5rem', marginTop: '0.48rem', padding: '0.36rem 0.55rem', borderRadius: 8, background: 'rgba(6,10,18,0.82)', border: '1px solid rgba(56,189,248,0.25)', fontFamily: 'monospace', fontSize: '0.7rem' }}>
                            <div style={{ display: 'flex', alignItems: 'center', gap: '0.35rem' }}>
                              <span style={{ color: '#94a3b8' }}>$RISK</span>
                              <input
                                type="number"
                                min={50}
                                step={50}
                                value={riskDollars}
                                onChange={(e) => handleRiskChange(e.target.value)}
                                style={{ width: 64, background: 'rgba(15,23,42,0.9)', border: '1px solid rgba(148,163,184,0.35)', borderRadius: 5, color: '#f8fafc', padding: '2px 5px', fontWeight: 800, fontFamily: 'monospace' }}
                              />
                            </div>
                            <div style={{ color: '#7dd3fc', fontWeight: 800 }}>
                              {sz.shares} shs (${sz.posUsd.toLocaleString()})
                            </div>
                          </div>
                        </div>
                      );
                    })()}

                    {/* 6-Point ICT Checklist & Vetoes */}
                    <div className="ict-panel">
                      <div style={{ fontSize: '0.73rem', fontWeight: 900, color: '#fbbf24', fontFamily: 'monospace', marginBottom: '0.4rem' }}>
                        ✅ 6-POINT INSTITUTIONAL ICT CHECKLIST
                      </div>
                      <div style={{ display: 'flex', flexDirection: 'column', gap: '0.28rem', fontSize: '0.68rem', fontFamily: 'monospace' }}>
                        {(detailData.ict_checklist || []).map((c, idx) => (
                          <div
                            key={idx}
                            style={{
                              display: 'flex',
                              alignItems: 'center',
                              gap: '0.4rem',
                              padding: '0.28rem 0.5rem',
                              borderRadius: 6,
                              background: c.pass ? 'rgba(16,185,129,0.1)' : 'rgba(244,63,94,0.08)',
                              border: `1px solid ${c.pass ? 'rgba(16,185,129,0.32)' : 'rgba(244,63,94,0.28)'}`,
                              color: c.pass ? '#6ee7b7' : '#fda4af',
                            }}
                          >
                            {c.pass ? <ShieldCheck size={13} /> : <ShieldAlert size={13} />}
                            <span>{c.label}</span>
                          </div>
                        ))}
                      </div>
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>,
        document.body
      )}
    </div>
  );
}
