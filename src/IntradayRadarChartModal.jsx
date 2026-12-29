import React, { useState, useEffect, useMemo, useRef, useCallback } from 'react';
import { RefreshCw, X, RotateCcw, ChevronLeft, ChevronRight, Maximize2, Minimize2, ZoomIn, ZoomOut } from 'lucide-react';

const TIMEFRAMES = ['5m', '15m', '30m', '60m', '65m', '4H'];

const fmtPx = (v) => {
  if (v === null || v === undefined || !Number.isFinite(Number(v))) return '—';
  return `$${Number(v).toFixed(2)}`;
};

const fmtVol = (v) => {
  const n = Number(v || 0);
  if (n >= 1e6) return `${(n / 1e6).toFixed(2)}M`;
  if (n >= 1e3) return `${(n / 1e3).toFixed(1)}K`;
  return `${Math.round(n)}`;
};

const qBadgeColor = (q) => {
  const n = Number(q || 0);
  if (n >= 85) return { bg: 'rgba(16,185,129,0.22)', fg: '#34d399', bd: 'rgba(16,185,129,0.5)' };
  if (n >= 75) return { bg: 'rgba(34,211,238,0.18)', fg: '#67e8f9', bd: 'rgba(34,211,238,0.45)' };
  return { bg: 'rgba(245,158,11,0.18)', fg: '#fcd34d', bd: 'rgba(245,158,11,0.45)' };
};

const packLabelsVertically = (labels, minGap, topBound, botBound) => {
  const valid = labels
    .filter((l) => Number.isFinite(l.rawY) && l.rawY >= topBound - 8 && l.rawY <= botBound + 8)
    .sort((a, b) => a.rawY - b.rawY);

  const kept = [...valid].sort((a, b) => (b.priority || 0) - (a.priority || 0)).slice(0, 14);
  kept.sort((a, b) => a.rawY - b.rawY);

  const out = kept.map((l) => ({ ...l, y: Math.max(topBound, Math.min(botBound, l.rawY)) }));
  for (let i = 1; i < out.length; i += 1) {
    if (out[i].y - out[i - 1].y < minGap) {
      out[i].y = out[i - 1].y + minGap;
    }
  }
  if (out.length > 0 && out[out.length - 1].y > botBound) {
    out[out.length - 1].y = botBound;
    for (let i = out.length - 2; i >= 0; i -= 1) {
      if (out[i + 1].y - out[i].y < minGap) {
        out[i].y = out[i + 1].y - minGap;
      }
    }
  }
  for (let i = 0; i < out.length; i += 1) {
    if (out[i].y < topBound) out[i].y = topBound;
  }
  return out;
};

const makeTagPlacer = (leftBound, rightBound, topBound, botBound) => {
  const placed = [];
  const collides = (r) =>
    placed.some(
      (p) =>
        !(r.x + r.w + 4 < p.x || r.x > p.x + p.w + 4 || r.y + r.h + 2 < p.y || r.y > p.y + p.h + 2)
    );
  return (x, y, w, h, preferDir = -1) => {
    const cx = Math.max(leftBound, Math.min(rightBound - w, x));
    const step = h + 4;
    const offsets = [0, preferDir * step, -preferDir * step, preferDir * step * 2, -preferDir * step * 2, preferDir * step * 3];
    for (const dy of offsets) {
      const cy = Math.max(topBound, Math.min(botBound - h, y + dy));
      const rect = { x: cx, y: cy, w, h };
      if (!collides(rect)) {
        placed.push(rect);
        return rect;
      }
    }
    return null;
  };
};

export default function IntradayRadarChartModal({
  ticker,
  initialTf = '5m',
  seedItem = null,
  tickersList = [],
  onSelectTicker,
  onClose,
  onInspectFootprint,
  onInspectMarketProfile,
  onInspectGex,
}) {
  const [tf, setTf] = useState(TIMEFRAMES.includes(initialTf) ? initialTf : '5m');
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [refreshTick, setRefreshTick] = useState(0);
  const [isExpanded, setIsExpanded] = useState(false);

  const [layers, setLayers] = useState({
    chartPatterns: true,
    fvg: true,
    sweeps: true,
    emas: true,
    volProfile: true,
    levels: true,
    gex: true,
    targets: true,
  });

  const [selectedPatternKey, setSelectedPatternKey] = useState(null);
  const [hoveredPatternKey, setHoveredPatternKey] = useState(null);
  const [visibleBars, setVisibleBars] = useState(85);
  const [panOffsetBars, setPanOffsetBars] = useState(0);
  const [manualY, setManualY] = useState(null);
  const [hoverInfo, setHoverInfo] = useState(null);
  const [isDraggingChart, setIsDraggingChart] = useState(false);

  // Measure ruler tool state
  const [measureMode, setMeasureMode] = useState(false);
  const [measureStart, setMeasureStart] = useState(null); // { idx, price }
  const [measureEnd, setMeasureEnd] = useState(null); // { idx, price }

  const svgRef = useRef(null);
  const hTrackRef = useRef(null);
  const vTrackRef = useRef(null);
  const isDraggingRef = useRef(false);

  const currentListIdx = useMemo(() => {
    if (!Array.isArray(tickersList) || !tickersList.length || !ticker) return -1;
    return tickersList.findIndex((it) => String(it?.ticker || '').toUpperCase() === String(ticker).toUpperCase());
  }, [tickersList, ticker]);

  const stepTicker = useCallback(
    (delta) => {
      if (!onSelectTicker || !Array.isArray(tickersList) || tickersList.length < 2 || currentListIdx < 0) return;
      const nextIdx = (currentListIdx + delta + tickersList.length) % tickersList.length;
      const nextItem = tickersList[nextIdx];
      if (nextItem?.ticker) onSelectTicker(nextItem);
    },
    [onSelectTicker, tickersList, currentListIdx]
  );

  // Keyboard shortcuts: Escape closes (or clears measure), ArrowLeft/Right steps ticker
  useEffect(() => {
    const onKey = (e) => {
      if (e.key === 'Escape') {
        if (measureMode || measureStart || measureEnd) {
          setMeasureMode(false);
          setMeasureStart(null);
          setMeasureEnd(null);
          return;
        }
        onClose && onClose();
      } else if (e.key === 'ArrowLeft') {
        stepTicker(-1);
      } else if (e.key === 'ArrowRight') {
        stepTicker(1);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose, stepTicker, measureMode, measureStart, measureEnd]);

  // Reset view when ticker or timeframe changes
  useEffect(() => {
    setPanOffsetBars(0);
    setManualY(null);
    setSelectedPatternKey(null);
    setHoveredPatternKey(null);
    setHoverInfo(null);
    setMeasureStart(null);
    setMeasureEnd(null);
  }, [ticker, tf]);

  // Fetch chart payload
  useEffect(() => {
    if (!ticker) return undefined;
    let alive = true;
    const ctrl = new AbortController();
    setLoading(true);
    setError(null);
    const forceQ = refreshTick > 0 ? '&refresh=1' : '';
    fetch(`/api/intraday_radar/chart?ticker=${encodeURIComponent(ticker)}&tf=${encodeURIComponent(tf)}${forceQ}`, {
      signal: ctrl.signal,
    })
      .then(async (res) => {
        const json = await res.json();
        if (!res.ok) throw new Error(json.error || `HTTP ${res.status}`);
        return json;
      })
      .then((json) => {
        if (!alive) return;
        setData(json);
        setLoading(false);
        const total = (json.candles || []).length;
        setVisibleBars(total > 0 ? Math.min(total, tf === '5m' ? 92 : 78) : 80);
      })
      .catch((err) => {
        if (!alive || err.name === 'AbortError') return;
        setError(err.message || 'Failed to load chart data');
        setLoading(false);
      });
    return () => {
      alive = false;
      ctrl.abort();
    };
  }, [ticker, tf, refreshTick]);

  const allCandles = useMemo(() => (Array.isArray(data?.candles) ? data.candles : []), [data]);
  const totalN = allCandles.length;
  const chartPatterns = useMemo(() => (Array.isArray(data?.chart_patterns) ? data.chart_patterns : []), [data]);
  const fvgs = useMemo(() => (Array.isArray(data?.smc?.fvgs) ? data.smc.fvgs : []), [data]);
  const ifvgs = useMemo(() => (Array.isArray(data?.smc?.ifvgs) ? data.smc.ifvgs : []), [data]);
  const sweeps = useMemo(() => (Array.isArray(data?.smc?.sweeps) ? data.smc.sweeps : []), [data]);
  const levels = data?.levels || {};
  const volProfile = data?.volume_profile || null;
  const vpBins = useMemo(() => (Array.isArray(volProfile?.bins) ? volProfile.bins : []), [volProfile]);
  const tfSummary = data?.tf_summary || {};

  // Active highlight pattern key (hover takes precedence over selected)
  const activePatKey = hoveredPatternKey || selectedPatternKey;

  // Chart SVG dimensions
  const W = 1040;
  const H = 540;
  const leftPad = 14;
  const rightPad = 112;
  const topPad = 24;
  const volAreaH = 74;
  const xAxisH = 28;
  const pricePlotH = H - topPad - volAreaH - xAxisH - 12;
  const chartW = W - leftPad - rightPad;
  const volTop = topPad + pricePlotH + 10;

  const effCount = totalN > 0 ? Math.max(18, Math.min(totalN, visibleBars)) : 0;
  const maxPan = Math.max(0, totalN - effCount);
  const minPan = -Math.min(12, Math.floor(effCount * 0.16)); // room for R:R zone & labels
  const clampedPan = Math.max(minPan, Math.min(maxPan, Math.round(panOffsetBars)));
  const viewEnd = Math.max(effCount, totalN - clampedPan);
  const viewStart = Math.max(0, viewEnd - effCount);
  const visCandles = useMemo(
    () => allCandles.slice(Math.max(0, viewStart), Math.min(totalN, viewEnd)),
    [allCandles, viewStart, viewEnd, totalN]
  );

  // Price bounds
  const { pMin, pMax, pSpan, envMin, envMax, envSpan, autoSpan, vThumbTopPct, vThumbHeightPct, maxVol } = useMemo(() => {
    if (!visCandles.length) {
      return {
        pMin: 0, pMax: 1, pSpan: 1, envMin: 0, envMax: 1, envSpan: 1, autoSpan: 1,
        vThumbTopPct: 0, vThumbHeightPct: 100, maxVol: 1,
      };
    }
    let cMin = Infinity;
    let cMax = -Infinity;
    let vMax = 1;
    for (const c of visCandles) {
      if (c.low < cMin) cMin = c.low;
      if (c.high > cMax) cMax = c.high;
      if (c.volume > vMax) vMax = c.volume;
    }
    const cSpan = Math.max(0.05, cMax - cMin);
    let aMin = cMin - cSpan * 0.08;
    let aMax = cMax + cSpan * 0.08;

    const expandBound = (val) => {
      const n = Number(val);
      if (!Number.isFinite(n) || n <= 0) return;
      if (n >= cMin - cSpan * 0.65 && n <= cMax + cSpan * 0.65) {
        if (n < aMin) aMin = n - cSpan * 0.05;
        if (n > aMax) aMax = n + cSpan * 0.05;
      }
    };
    if (layers.chartPatterns) {
      for (const p of chartPatterns) {
        expandBound(p.breakout_level);
        expandBound(p.invalidation_level);
        if (layers.targets) expandBound(p.measured_target);
      }
    }
    if (layers.levels) {
      for (const k of ['pmh', 'pml', 'orb_high', 'orb_low']) {
        expandBound(levels[k]);
      }
    }
    if (layers.volProfile && levels.vpoc) {
      expandBound(levels.vpoc);
    }
    if (layers.gex) {
      for (const k of ['call_wall', 'put_wall', 'zero_gamma']) {
        expandBound(levels[k]);
      }
    }
    const aSpan = Math.max(0.05, aMax - aMin);

    let eMin = aMin - aSpan * 0.6;
    let eMax = aMax + aSpan * 0.6;
    for (const c of allCandles) {
      if (c.low < eMin) eMin = c.low - aSpan * 0.2;
      if (c.high > eMax) eMax = c.high + aSpan * 0.2;
    }
    const eSpan = Math.max(aSpan * 1.8, eMax - eMin);

    let lo = aMin;
    let hi = aMax;
    if (manualY) {
      const spanReq = Math.max(aSpan * 0.2, Math.min(eSpan, manualY.pMax - manualY.pMin));
      const midReq = (manualY.pMin + manualY.pMax) / 2;
      lo = midReq - spanReq / 2;
      hi = midReq + spanReq / 2;
    }
    const span = Math.max(0.01, hi - lo);
    const rawTop = ((eMax - hi) / eSpan) * 100;
    const hPct = Math.max(10, Math.min(100, (span / eSpan) * 100));
    return {
      pMin: lo, pMax: hi, pSpan: span, envMin: eMin, envMax: eMax, envSpan: eSpan, autoSpan: aSpan,
      vThumbTopPct: Math.max(0, Math.min(100 - hPct, rawTop)),
      vThumbHeightPct: hPct,
      maxVol: vMax,
    };
  }, [visCandles, allCandles, manualY, layers, chartPatterns, levels]);

  const yOf = (p) => topPad + pricePlotH - ((p - pMin) / pSpan) * pricePlotH;
  const barStep = chartW / Math.max(1, effCount);
  const xOfGlobal = (gIdx) => leftPad + (gIdx - viewStart) * barStep + barStep / 2;
  const candleW = Math.max(2.2, Math.min(10, barStep * 0.64));

  // Minimap sparkline
  const minimapPts = useMemo(() => {
    if (totalN < 2) return '';
    const cs = allCandles.map((c) => Number(c.close));
    const mLo = Math.min(...cs);
    const mHi = Math.max(...cs);
    const mRng = Math.max(0.01, mHi - mLo);
    return cs
      .map((v, i) => `${((i / Math.max(1, totalN - 1)) * 100).toFixed(2)},${(20 - ((v - mLo) / mRng) * 16).toFixed(2)}`)
      .join(' ');
  }, [allCandles, totalN]);

  // Wheel zoom/pan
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
      } else {
        const step = e.deltaY > 0 ? 10 : -10;
        setVisibleBars((z) => Math.max(18, Math.min(totalN, z + step)));
      }
    };
    el.addEventListener('wheel', onWheel, { passive: false });
    return () => el.removeEventListener('wheel', onWheel);
  }, [totalN, effCount, minPan, maxPan, pMin, pMax, autoSpan, envSpan]);

  const handleResetView = useCallback(() => {
    setPanOffsetBars(0);
    setManualY(null);
    setSelectedPatternKey(null);
    setMeasureMode(false);
    setMeasureStart(null);
    setMeasureEnd(null);
    setVisibleBars(totalN > 0 ? Math.min(totalN, tf === '5m' ? 92 : 78) : 80);
  }, [totalN, tf]);

  const focusRange = useCallback(
    (startIdx, endIdx, key) => {
      if (!totalN) return;
      if (key) setSelectedPatternKey((prev) => (prev === key ? null : key));
      const pad = 10;
      const s = Math.max(0, Number(startIdx) - pad);
      const e = Math.min(totalN - 1, Number(endIdx) + pad);
      const needBars = Math.max(28, Math.min(totalN, e - s + 6));
      setVisibleBars(needBars);
      const rightPadBars = Math.min(8, Math.max(4, Math.floor(needBars * 0.14)));
      setPanOffsetBars(Math.max(minPan, Math.min(maxPan, -rightPadBars)));
      setManualY(null);
    },
    [totalN, minPan, maxPan]
  );

  const handleFocusPrimaryPattern = useCallback(() => {
    if (!chartPatterns.length) {
      handleResetView();
      return;
    }
    const selIdx = selectedPatternKey && selectedPatternKey.startsWith('pat-')
      ? Number(selectedPatternKey.replace('pat-', ''))
      : 0;
    const p = chartPatterns[Number.isFinite(selIdx) && chartPatterns[selIdx] ? selIdx : 0];
    const g = p?.geom || {};
    const s = g.pole_start_idx ?? g.cup_start_idx ?? g.b1_idx ?? g.t1_idx ?? g.x1_idx ?? Math.max(0, totalN - 36);
    const e = g.handle_end_idx ?? g.end_idx ?? g.x2_idx ?? totalN - 1;
    focusRange(s, e, `pat-${chartPatterns.indexOf(p)}`);
  }, [chartPatterns, selectedPatternKey, totalN, focusRange, handleResetView]);

  // Helper to convert mouse event to SVG data coordinates
  const svgEventToCoord = (e) => {
    const svg = svgRef.current;
    if (!svg || !totalN) return null;
    const rect = svg.getBoundingClientRect();
    const sx = ((e.clientX - rect.left) / Math.max(1, rect.width)) * W;
    const sy = ((e.clientY - rect.top) / Math.max(1, rect.height)) * H;
    if (sx < leftPad || sx > leftPad + chartW || sy < topPad || sy > volTop + volAreaH) return null;
    const relIdx = Math.floor((sx - leftPad) / barStep);
    const gIdx = Math.max(0, Math.min(totalN - 1, viewStart + relIdx));
    const px = pMin + ((topPad + pricePlotH - sy) / pricePlotH) * pSpan;
    return { sx, sy, gIdx, px };
  };

  // Direct SVG mouse down: measure ruler click OR 4-way drag-pan
  const handleSvgMouseDown = (e) => {
    if (e.button !== 0 || !totalN) return;
    if (measureMode) {
      e.preventDefault();
      e.stopPropagation();
      const pt = svgEventToCoord(e);
      if (!pt) return;
      if (!measureStart || (measureStart && measureEnd)) {
        setMeasureStart({ idx: pt.gIdx, price: pt.px });
        setMeasureEnd(null);
      } else {
        setMeasureEnd({ idx: pt.gIdx, price: pt.px });
      }
      return;
    }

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
    const pricePerPx = (startPMax - startPMin) / Math.max(1, rect.height * (pricePlotH / H));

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
        setManualY({ pMin: startPMin + dPrice, pMax: startPMax + dPrice });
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

  // Horizontal scrollbar drag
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

    const isThumb = e.target?.dataset?.testid === 'radar-chart-h-thumb';
    if (!isThumb) updateFromClientX(e.clientX);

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

  // Vertical scrollbar drag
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

    const isThumb = e.target?.dataset?.testid === 'radar-chart-v-thumb';
    if (!isThumb) updateFromClientY(e.clientY);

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

  const handleSvgMouseMove = (e) => {
    if (isDraggingRef.current || !visCandles.length) return;
    const pt = svgEventToCoord(e);
    if (!pt) {
      setHoverInfo(null);
      return;
    }
    const candle = allCandles[pt.gIdx];
    if (!candle) return;
    setHoverInfo({
      x: xOfGlobal(pt.gIdx),
      y: Math.max(topPad, Math.min(topPad + pricePlotH, pt.sy)),
      price: pt.px,
      candle,
    });
  };

  const livePx = Number(data?.live_price || seedItem?.current_price || 0);
  const dayChg = Number(data?.day_change_pct ?? seedItem?.day_change_pct ?? 0);
  const isUpDay = dayChg >= 0;
  const hThumbWidthPct = totalN > 0 ? Math.max(10, Math.min(100, (effCount / totalN) * 100)) : 100;
  const hThumbLeftPct = totalN > 0 ? Math.max(0, Math.min(100 - hThumbWidthPct, (viewStart / totalN) * 100)) : 0;

  // Primary/active pattern for R:R trade zone box
  const rrPattern = useMemo(() => {
    if (!layers.targets || !chartPatterns.length) return null;
    if (activePatKey && activePatKey.startsWith('pat-')) {
      const idx = Number(activePatKey.replace('pat-', ''));
      if (chartPatterns[idx]) return chartPatterns[idx];
    }
    return chartPatterns[0];
  }, [layers.targets, chartPatterns, activePatKey]);

  // Right-Axis Price Labels with strict collision packing
  const rightAxisLabels = useMemo(() => {
    const raw = [];
    if (livePx > 0) {
      raw.push({
        id: 'live',
        rawY: yOf(livePx),
        text: `${livePx.toFixed(2)}`,
        prefix: 'LIVE',
        bg: isUpDay ? '#059669' : '#e11d48',
        fg: '#ffffff',
        priority: 100,
      });
    }
    if (layers.chartPatterns) {
      chartPatterns.forEach((p, i) => {
        const isSel = activePatKey === `pat-${i}`;
        if (p.breakout_level) {
          raw.push({
            id: `pbo-${i}`,
            rawY: yOf(p.breakout_level),
            text: `BO ${Number(p.breakout_level).toFixed(2)}`,
            bg: p.status === 'BREAKING_OUT' ? '#047857' : '#0e7490',
            fg: '#e0f2fe',
            priority: isSel ? 95 : 82,
          });
        }
        if (layers.targets && p.measured_target) {
          raw.push({
            id: `ptgt-${i}`,
            rawY: yOf(p.measured_target),
            text: `TGT ${Number(p.measured_target).toFixed(2)}`,
            bg: '#6b21a8',
            fg: '#f3e8ff',
            priority: isSel ? 90 : 72,
          });
        }
        if (layers.targets && p.invalidation_level) {
          raw.push({
            id: `pinv-${i}`,
            rawY: yOf(p.invalidation_level),
            text: `SL ${Number(p.invalidation_level).toFixed(2)}`,
            bg: '#9f1239',
            fg: '#ffe4e6',
            priority: isSel ? 89 : 70,
          });
        }
      });
    }
    if (layers.volProfile && levels.vpoc) {
      raw.push({
        id: 'vpoc',
        rawY: yOf(levels.vpoc),
        text: `VPOC ${Number(levels.vpoc).toFixed(2)}`,
        bg: '#d97706',
        fg: '#0b1120',
        priority: 68,
      });
    }
    if (layers.levels) {
      const lvlDefs = [
        ['pmh', 'PMH', '#0891b2', 62],
        ['pml', 'PML', '#0891b2', 60],
        ['orb_high', 'ORB H', '#be185d', 58],
        ['orb_low', 'ORB L', '#be185d', 56],
        ['pdh', 'PDH', '#475569', 45],
        ['pdl', 'PDL', '#475569', 44],
        ['vwap', 'VWAP', '#b45309', 65],
      ];
      for (const [k, label, bg, prio] of lvlDefs) {
        if (levels[k]) {
          raw.push({
            id: `lvl-${k}`,
            rawY: yOf(levels[k]),
            text: `${label} ${Number(levels[k]).toFixed(2)}`,
            bg,
            fg: '#f8fafc',
            priority: prio,
          });
        }
      }
    }
    if (layers.gex) {
      const gDefs = [
        ['call_wall', 'CW', '#065f46', 54],
        ['put_wall', 'PW', '#881337', 53],
        ['zero_gamma', 'ZG', '#581c87', 52],
      ];
      for (const [k, label, bg, prio] of gDefs) {
        if (levels[k]) {
          raw.push({
            id: `gex-${k}`,
            rawY: yOf(levels[k]),
            text: `${label} ${Number(levels[k]).toFixed(0)}`,
            bg,
            fg: '#f8fafc',
            priority: prio,
          });
        }
      }
    }
    return packLabelsVertically(raw, 17, topPad + 8, topPad + pricePlotH - 8);
  }, [livePx, isUpDay, layers, chartPatterns, activePatKey, levels, pMin, pSpan]);

  // Decluttered non-overlapping in-chart tags
  const placedTags = useMemo(() => {
    const place = makeTagPlacer(leftPad + 6, leftPad + chartW - 8, topPad + 6, topPad + pricePlotH - 18);
    const out = { patterns: [], fvgs: [], ifvgs: [], sweeps: [] };
    if (!visCandles.length) return out;

    if (layers.chartPatterns) {
      chartPatterns.forEach((p, idx) => {
        const g = p.geom || {};
        const xIdx =
          g.kind === 'CUP_HANDLE'
            ? g.cup_bot_idx
            : g.kind === 'DOUBLE_W' || g.kind === 'DOUBLE_M'
            ? g.neck_idx
            : g.x1_idx ?? viewStart;
        const yPx =
          g.kind === 'CUP_HANDLE'
            ? g.rim_lvl
            : g.kind === 'DOUBLE_W' || g.kind === 'DOUBLE_M'
            ? g.neck_px
            : p.breakout_level;
        const txt = `${p.icon || '📐'} ${p.short_label || p.label}${p.status === 'BREAKING_OUT' ? ' BO' : ''}`;
        const w = Math.min(180, txt.length * 6.5 + 16);
        const rect = place(xOfGlobal(xIdx) - w / 2, yOf(yPx) - 24, w, 17, -1);
        out.patterns[idx] = rect ? { ...rect, text: txt } : null;
      });
    }
    if (layers.fvg) {
      fvgs.slice(0, 2).forEach((z, idx) => {
        const txt = `${z.side === 'BULL' ? 'Bull' : 'Bear'} FVG`;
        const w = txt.length * 5.8 + 12;
        const xAnchor = xOfGlobal(Math.max(viewStart + 2, z.start_idx ?? viewStart));
        const yAnchor = yOf(z.mid) - 7;
        const rect = place(xAnchor + 4, yAnchor, w, 14, -1);
        out.fvgs[idx] = rect ? { ...rect, text: txt } : null;
      });
      ifvgs.slice(0, 1).forEach((z, idx) => {
        const txt = `${z.side === 'BULL' ? 'Bull' : 'Bear'} IFVG`;
        const w = txt.length * 5.8 + 12;
        const xAnchor = xOfGlobal(Math.max(viewStart + 2, z.inv_idx ?? viewStart));
        const yAnchor = yOf(z.mid) - 7;
        const rect = place(xAnchor + 4, yAnchor, w, 14, 1);
        out.ifvgs[idx] = rect ? { ...rect, text: txt } : null;
      });
    }
    if (layers.sweeps) {
      sweeps.slice(0, 2).forEach((sw, idx) => {
        const isBull = sw.side === 'BULL_SSL';
        const txt = `${isBull ? 'SSL' : 'BSL'} Sweep`;
        const w = txt.length * 6.2 + 12;
        const anchorY = isBull ? yOf(sw.extreme) + 8 : yOf(sw.extreme) - 22;
        const rect = place(xOfGlobal(sw.bar_idx) - w / 2, anchorY, w, 15, isBull ? 1 : -1);
        out.sweeps[idx] = rect ? { ...rect, text: txt } : null;
      });
    }
    return out;
  }, [visCandles, layers, chartPatterns, sweeps, fvgs, ifvgs, viewStart, pMin, pSpan, chartW, barStep]);

  const xTicks = useMemo(() => {
    if (!visCandles.length) return [];
    const count = Math.min(8, visCandles.length);
    const step = Math.max(1, Math.floor((visCandles.length - 1) / Math.max(1, count - 1)));
    const ticks = [];
    for (let i = 0; i < visCandles.length; i += step) {
      const c = visCandles[i];
      ticks.push({
        x: xOfGlobal(c.idx),
        label: tf === '5m' ? c.time_label : `${c.date_label} ${c.time_label}`,
      });
    }
    return ticks;
  }, [visCandles, viewStart, barStep, tf]);

  // Indicator polylines
  const makeLinePts = (key) =>
    visCandles
      .filter((c) => Number.isFinite(c[key]) && c[key] > 0)
      .map((c) => `${xOfGlobal(c.idx).toFixed(1)},${yOf(c[key]).toFixed(1)}`)
      .join(' ');

  const vwapPoints = useMemo(() => makeLinePts('vwap'), [visCandles, viewStart, barStep, pMin, pSpan]);
  const ema9Points = useMemo(() => makeLinePts('ema9'), [visCandles, viewStart, barStep, pMin, pSpan]);
  const ema20Points = useMemo(() => makeLinePts('ema20'), [visCandles, viewStart, barStep, pMin, pSpan]);
  const ema50Points = useMemo(() => makeLinePts('ema50'), [visCandles, viewStart, barStep, pMin, pSpan]);

  const vwapBandPoly = useMemo(() => {
    const valid = visCandles.filter(
      (c) => Number.isFinite(c.vwap_u1) && Number.isFinite(c.vwap_l1) && c.vwap_u1 > 0 && c.vwap_l1 > 0
    );
    if (valid.length < 2) return '';
    const upper = valid.map((c) => `${xOfGlobal(c.idx).toFixed(1)},${yOf(c.vwap_u1).toFixed(1)}`);
    const lower = [...valid].reverse().map((c) => `${xOfGlobal(c.idx).toFixed(1)},${yOf(c.vwap_l1).toFixed(1)}`);
    return `${upper.join(' ')} ${lower.join(' ')}`;
  }, [visCandles, viewStart, barStep, pMin, pSpan]);

  const toggleLayer = (key) => setLayers((prev) => ({ ...prev, [key]: !prev[key] }));

  // Measurement line live end point
  const activeMeasureEnd = measureEnd || (measureMode && measureStart && hoverInfo ? { idx: hoverInfo.candle.idx, price: hoverInfo.price } : null);

  return (
    <div
      data-testid="intraday-chart-modal"
      onClick={() => onClose && onClose()}
      style={{
        position: 'fixed',
        inset: 0,
        zIndex: 1200,
        background: 'rgba(2, 6, 23, 0.88)',
        backdropFilter: 'blur(6px)',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        padding: isExpanded ? '6px' : '14px',
      }}
    >
      <div
        onClick={(e) => e.stopPropagation()}
        style={{
          width: isExpanded ? '99vw' : 'min(1480px, 98vw)',
          maxHeight: isExpanded ? '97vh' : '94vh',
          background: 'linear-gradient(180deg, #0b1120 0%, #060a14 100%)',
          border: '1px solid rgba(56, 189, 248, 0.36)',
          borderRadius: '14px',
          boxShadow: '0 24px 64px rgba(0, 0, 0, 0.72)',
          display: 'flex',
          flexDirection: 'column',
          overflow: 'hidden',
          color: '#e2e8f0',
        }}
      >
        {/* TOP HEADER */}
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            flexWrap: 'wrap',
            gap: '8px',
            padding: '9px 14px',
            borderBottom: '1px solid rgba(51, 65, 85, 0.65)',
            background: 'rgba(15, 23, 42, 0.86)',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
            {tickersList.length > 1 && onSelectTicker && currentListIdx >= 0 && (
              <div style={{ display: 'inline-flex', alignItems: 'center', gap: 3, marginRight: 2 }}>
                <button
                  type="button"
                  data-testid="chart-prev-ticker"
                  onClick={() => stepTicker(-1)}
                  title="Previous ticker (ArrowLeft)"
                  style={{ padding: '3px 5px', borderRadius: 5, border: '1px solid rgba(71,85,105,0.6)', background: 'rgba(30,41,59,0.75)', color: '#cbd5e1', cursor: 'pointer', display: 'inline-flex', alignItems: 'center' }}
                >
                  <ChevronLeft size={14} />
                </button>
                <span style={{ fontSize: '0.62rem', fontFamily: 'monospace', color: '#94a3b8', minWidth: 34, textAlign: 'center' }}>
                  {currentListIdx + 1}/{tickersList.length}
                </span>
                <button
                  type="button"
                  data-testid="chart-next-ticker"
                  onClick={() => stepTicker(1)}
                  title="Next ticker (ArrowRight)"
                  style={{ padding: '3px 5px', borderRadius: 5, border: '1px solid rgba(71,85,105,0.6)', background: 'rgba(30,41,59,0.75)', color: '#cbd5e1', cursor: 'pointer', display: 'inline-flex', alignItems: 'center' }}
                >
                  <ChevronRight size={14} />
                </button>
              </div>
            )}

            <span style={{ fontSize: '1.12rem', fontWeight: 900, fontFamily: 'monospace', color: '#f8fafc' }}>
              📈 ${ticker}
            </span>
            <span style={{ fontSize: '1.02rem', fontWeight: 800, fontFamily: 'monospace', color: '#e2e8f0' }}>
              {livePx > 0 ? fmtPx(livePx) : '—'}
            </span>
            <span
              style={{
                fontSize: '0.72rem',
                fontWeight: 800,
                fontFamily: 'monospace',
                padding: '2px 7px',
                borderRadius: 6,
                background: isUpDay ? 'rgba(16,185,129,0.18)' : 'rgba(244,63,94,0.18)',
                color: isUpDay ? '#34d399' : '#fb7185',
                border: `1px solid ${isUpDay ? 'rgba(16,185,129,0.45)' : 'rgba(244,63,94,0.45)'}`,
              }}
            >
              {isUpDay ? '+' : ''}{dayChg.toFixed(2)}%
            </span>
            {data?.session_label && (
              <span style={{ fontSize: '0.62rem', fontWeight: 800, padding: '2px 6px', borderRadius: 5, background: 'rgba(56,189,248,0.15)', color: '#7dd3fc', border: '1px solid rgba(56,189,248,0.35)' }}>
                {data.session_label}
              </span>
            )}
            {data?.direction && (
              <span style={{ fontSize: '0.62rem', fontWeight: 800, padding: '2px 6px', borderRadius: 5, background: data.direction === 'SHORT' ? 'rgba(244,63,94,0.18)' : 'rgba(16,185,129,0.18)', color: data.direction === 'SHORT' ? '#fda4af' : '#6ee7b7' }}>
                {data.direction}
              </span>
            )}
          </div>

          {/* Timeframe Switcher */}
          <div style={{ display: 'flex', alignItems: 'center', gap: '4px', flexWrap: 'wrap' }}>
            {TIMEFRAMES.map((t) => {
              const active = tf === t;
              const info = tfSummary[t];
              const hasPat = Boolean(info?.has_pattern);
              return (
                <button
                  key={t}
                  type="button"
                  data-testid={`chart-tf-${t}`}
                  onClick={() => setTf(t)}
                  title={hasPat ? `${t}: ${info.primary_label}` : `${t} chart`}
                  style={{
                    padding: '4px 8px',
                    borderRadius: 6,
                    fontSize: '0.69rem',
                    fontWeight: 800,
                    cursor: 'pointer',
                    display: 'inline-flex',
                    alignItems: 'center',
                    gap: 3,
                    border: active
                      ? '1px solid #f59e0b'
                      : hasPat
                      ? '1px solid rgba(34,211,238,0.45)'
                      : '1px solid rgba(71,85,105,0.55)',
                    background: active
                      ? 'rgba(245,158,11,0.22)'
                      : hasPat
                      ? 'rgba(34,211,238,0.1)'
                      : 'rgba(15,23,42,0.7)',
                    color: active ? '#fde68a' : hasPat ? '#67e8f9' : '#94a3b8',
                  }}
                >
                  <span>{t}</span>
                  {hasPat && <span style={{ fontSize: '0.58rem' }}>{info.primary_icon || '•'}</span>}
                </button>
              );
            })}
          </div>

          {/* Quick Jump & Actions */}
          <div style={{ display: 'flex', alignItems: 'center', gap: '5px', flexWrap: 'wrap' }}>
            {onInspectFootprint && (
              <button
                type="button"
                onClick={() => { onClose && onClose(); onInspectFootprint(ticker); }}
                style={{ padding: '4px 7px', borderRadius: 6, border: '1px solid rgba(34,211,238,0.4)', background: 'rgba(34,211,238,0.12)', color: '#67e8f9', fontSize: '0.64rem', fontWeight: 800, cursor: 'pointer' }}
              >
                👣 FP
              </button>
            )}
            {onInspectMarketProfile && (
              <button
                type="button"
                onClick={() => { onClose && onClose(); onInspectMarketProfile(ticker); }}
                style={{ padding: '4px 7px', borderRadius: 6, border: '1px solid rgba(16,185,129,0.4)', background: 'rgba(16,185,129,0.12)', color: '#6ee7b7', fontSize: '0.64rem', fontWeight: 800, cursor: 'pointer' }}
              >
                📊 MP
              </button>
            )}
            {onInspectGex && (
              <button
                type="button"
                onClick={() => { onClose && onClose(); onInspectGex(ticker); }}
                style={{ padding: '4px 7px', borderRadius: 6, border: '1px solid rgba(168,85,247,0.4)', background: 'rgba(168,85,247,0.12)', color: '#d8b4fe', fontSize: '0.64rem', fontWeight: 800, cursor: 'pointer' }}
              >
                ⚡ GEX
              </button>
            )}
            <button
              type="button"
              data-testid="radar-chart-focus-pattern"
              onClick={handleFocusPrimaryPattern}
              title="Auto-frame primary/selected pattern"
              style={{ padding: '4px 7px', borderRadius: 6, border: '1px solid rgba(34,211,238,0.45)', background: 'rgba(34,211,238,0.14)', color: '#67e8f9', fontSize: '0.64rem', fontWeight: 800, cursor: 'pointer' }}
            >
              🎯 Focus
            </button>
            <button
              type="button"
              data-testid="radar-chart-measure"
              onClick={() => {
                setMeasureMode((m) => !m);
                if (measureMode) {
                  setMeasureStart(null);
                  setMeasureEnd(null);
                }
              }}
              title="Ruler: click 2 points to measure $, %, and bars"
              style={{
                padding: '4px 7px',
                borderRadius: 6,
                border: `1px solid ${measureMode ? '#f59e0b' : 'rgba(100,116,139,0.5)'}`,
                background: measureMode ? 'rgba(245,158,11,0.22)' : 'rgba(30,41,59,0.75)',
                color: measureMode ? '#fde68a' : '#cbd5e1',
                fontSize: '0.64rem',
                fontWeight: 800,
                cursor: 'pointer',
              }}
            >
              📏
            </button>
            <button
              type="button"
              data-testid="radar-chart-zoom-in"
              onClick={() => setVisibleBars((z) => Math.max(18, Math.round(z * 0.78)))}
              title="Zoom in"
              style={{ padding: '4px 6px', borderRadius: 6, border: '1px solid rgba(100,116,139,0.5)', background: 'rgba(30,41,59,0.75)', color: '#cbd5e1', cursor: 'pointer', display: 'inline-flex', alignItems: 'center' }}
            >
              <ZoomIn size={12} />
            </button>
            <button
              type="button"
              data-testid="radar-chart-zoom-out"
              onClick={() => setVisibleBars((z) => Math.min(totalN || 160, Math.round(z * 1.28)))}
              title="Zoom out"
              style={{ padding: '4px 6px', borderRadius: 6, border: '1px solid rgba(100,116,139,0.5)', background: 'rgba(30,41,59,0.75)', color: '#cbd5e1', cursor: 'pointer', display: 'inline-flex', alignItems: 'center' }}
            >
              <ZoomOut size={12} />
            </button>
            <button
              type="button"
              data-testid="radar-chart-reset"
              onClick={handleResetView}
              title="Reset zoom and pan"
              style={{ padding: '4px 7px', borderRadius: 6, border: '1px solid rgba(100,116,139,0.5)', background: 'rgba(30,41,59,0.75)', color: '#cbd5e1', fontSize: '0.64rem', fontWeight: 700, cursor: 'pointer', display: 'inline-flex', alignItems: 'center', gap: 3 }}
            >
              <RotateCcw size={11} /> Reset
            </button>
            <button
              type="button"
              data-testid="radar-chart-expand"
              onClick={() => setIsExpanded((x) => !x)}
              title="Toggle fullscreen size"
              style={{ padding: '4px 6px', borderRadius: 6, border: '1px solid rgba(100,116,139,0.5)', background: 'rgba(30,41,59,0.75)', color: '#cbd5e1', cursor: 'pointer', display: 'inline-flex', alignItems: 'center' }}
            >
              {isExpanded ? <Minimize2 size={12} /> : <Maximize2 size={12} />}
            </button>
            <button
              type="button"
              onClick={() => setRefreshTick((x) => x + 1)}
              title="Force refresh live bars"
              style={{ padding: '4px 6px', borderRadius: 6, border: '1px solid rgba(56,189,248,0.45)', background: 'rgba(56,189,248,0.12)', color: '#7dd3fc', cursor: 'pointer', display: 'inline-flex', alignItems: 'center' }}
            >
              <RefreshCw size={11} />
            </button>
            <button
              type="button"
              data-testid="intraday-chart-close"
              onClick={() => onClose && onClose()}
              style={{ padding: '4px 6px', borderRadius: 6, border: '1px solid rgba(244,63,94,0.45)', background: 'rgba(244,63,94,0.16)', color: '#fda4af', cursor: 'pointer', display: 'inline-flex', alignItems: 'center' }}
            >
              <X size={14} />
            </button>
          </div>
        </div>

        {/* LAYER TOGGLES + HOVER READOUT */}
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            flexWrap: 'wrap',
            gap: '6px',
            padding: '6px 14px',
            borderBottom: '1px solid rgba(51,65,85,0.45)',
            background: 'rgba(9,14,28,0.92)',
            fontSize: '0.67rem',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: '5px', flexWrap: 'wrap' }}>
            {[
              ['chartPatterns', `📐 Patterns (${chartPatterns.length})`, '#22d3ee'],
              ['fvg', `🟩 FVG/IFVG (${fvgs.length + ifvgs.length})`, '#34d399'],
              ['sweeps', `🪤 Sweeps (${sweeps.length})`, '#fbbf24'],
              ['emas', '〰️ EMA 9/20/50', '#fb923c'],
              ['volProfile', '📊 Vol Profile', '#f59e0b'],
              ['levels', '📍 PMH/ORB/VWAP', '#38bdf8'],
              ['gex', '⚡ GEX Walls', '#c084fc'],
              ['targets', '🎯 R:R / SL', '#fb7185'],
            ].map(([k, lbl, col]) => {
              const on = layers[k];
              return (
                <button
                  key={k}
                  type="button"
                  data-testid={`chart-layer-${k}`}
                  onClick={() => toggleLayer(k)}
                  style={{
                    padding: '2px 7px',
                    borderRadius: 999,
                    border: `1px solid ${on ? col : 'rgba(71,85,105,0.45)'}`,
                    background: on ? `${col}22` : 'rgba(15,23,42,0.55)',
                    color: on ? col : '#64748b',
                    fontSize: '0.63rem',
                    fontWeight: 700,
                    cursor: 'pointer',
                  }}
                >
                  {lbl}
                </button>
              );
            })}
          </div>
          <div style={{ fontFamily: 'monospace', fontSize: '0.66rem', color: '#94a3b8' }}>
            {hoverInfo?.candle ? (
              <span>
                <strong style={{ color: '#e2e8f0' }}>{hoverInfo.candle.date_label} {hoverInfo.candle.time_label}</strong>{' '}
                O:{hoverInfo.candle.open.toFixed(2)}{' '}
                H:<span style={{ color: '#34d399' }}>{hoverInfo.candle.high.toFixed(2)}</span>{' '}
                L:<span style={{ color: '#fb7185' }}>{hoverInfo.candle.low.toFixed(2)}</span>{' '}
                C:<strong style={{ color: '#f8fafc' }}>{hoverInfo.candle.close.toFixed(2)}</strong>{' '}
                V:{fmtVol(hoverInfo.candle.volume)}{' '}
                <span style={{ color: '#fbbf24' }}>VWAP:{hoverInfo.candle.vwap.toFixed(2)}</span>
                {hoverInfo.candle.ema9 ? <span style={{ color: '#38bdf8' }}> E9:{hoverInfo.candle.ema9.toFixed(2)}</span> : null}
                {hoverInfo.candle.ema20 ? <span style={{ color: '#fb923c' }}> E20:{hoverInfo.candle.ema20.toFixed(2)}</span> : null}
                {hoverInfo.candle.ema50 ? <span style={{ color: '#a78bfa' }}> E50:{hoverInfo.candle.ema50.toFixed(2)}</span> : null}
              </span>
            ) : measureMode ? (
              <span style={{ color: '#fde68a' }}>
                📏 Ruler active: click start &amp; end point on chart (Esc to exit)
              </span>
            ) : (
              <span>Drag to pan · Wheel zoom · ←/→ switch stock · Hover pattern card to highlight</span>
            )}
          </div>
        </div>

        {/* MAIN CONTENT: CHART + SIDEBAR */}
        <div style={{ display: 'flex', flexWrap: 'wrap', flex: 1, minHeight: 0, overflowY: 'auto' }}>
          {/* LEFT: CHART CANVAS + H/V SCROLLBARS */}
          <div style={{ flex: '1 1 700px', minWidth: 0, display: 'flex', flexDirection: 'column', padding: '10px 10px 10px 14px' }}>
            {loading && !data ? (
              <div style={{ height: 540, display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#94a3b8', fontFamily: 'monospace' }}>
                Loading live {tf} candlesticks &amp; patterns for ${ticker}...
              </div>
            ) : error ? (
              <div style={{ height: 540, display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#fb7185', fontFamily: 'monospace', padding: 20 }}>
                Error loading chart: {error}
              </div>
            ) : (
              <>
                <div style={{ display: 'flex', alignItems: 'stretch', gap: 6 }}>
                  <div style={{ flex: 1, minWidth: 0, position: 'relative' }}>
                    {loading && (
                      <div style={{ position: 'absolute', top: 8, left: 10, zIndex: 5, fontSize: '0.64rem', fontFamily: 'monospace', color: '#fde68a', background: 'rgba(15,23,42,0.85)', padding: '2px 7px', borderRadius: 5, border: '1px solid rgba(245,158,11,0.4)' }}>
                        Refreshing {tf}...
                      </div>
                    )}
                    <svg
                      ref={svgRef}
                      data-testid="radar-chart-svg"
                      viewBox={`0 0 ${W} ${H}`}
                      onMouseDown={handleSvgMouseDown}
                      onMouseMove={handleSvgMouseMove}
                      onMouseLeave={() => setHoverInfo(null)}
                      style={{
                        width: '100%',
                        height: 'auto',
                        display: 'block',
                        background: 'rgba(4, 8, 18, 0.96)',
                        borderRadius: '8px',
                        border: '1px solid rgba(51, 65, 85, 0.6)',
                        cursor: measureMode ? 'crosshair' : isDraggingChart ? 'grabbing' : 'grab',
                        userSelect: 'none',
                      }}
                    >
                      <defs>
                        <clipPath id="radar-plot-clip">
                          <rect x={leftPad} y={topPad} width={chartW} height={pricePlotH} />
                        </clipPath>
                        <clipPath id="radar-vol-clip">
                          <rect x={leftPad} y={volTop} width={chartW} height={volAreaH} />
                        </clipPath>
                      </defs>

                      {/* Horizontal Gridlines & Unoccluded Price Axis Ticks */}
                      {[0, 0.25, 0.5, 0.75, 1.0].map((frac) => {
                        const px = pMin + frac * pSpan;
                        const y = yOf(px);
                        const occluded = rightAxisLabels.some((lbl) => Math.abs(lbl.y - y) < 13);
                        return (
                          <g key={frac}>
                            <line x1={leftPad} x2={leftPad + chartW} y1={y} y2={y} stroke="rgba(71,85,105,0.26)" strokeWidth={1} strokeDasharray="3,4" />
                            {!occluded && (
                              <text x={leftPad + chartW + 8} y={y + 3} fontSize="10" fill="#64748b" fontFamily="monospace">
                                {px.toFixed(2)}
                              </text>
                            )}
                          </g>
                        );
                      })}

                      {/* Plot Area Clipped Layers */}
                      <g clipPath="url(#radar-plot-clip)">
                        {/* 1. Overnight / Premarket Session Shading (5m) */}
                        {tf === '5m' &&
                          visCandles.map((c) => {
                            if (c.session !== 'OVERNIGHT' && c.session !== 'PREMARKET' && c.session !== 'AFTERHOURS') return null;
                            const fill =
                              c.session === 'PREMARKET'
                                ? 'rgba(56, 189, 248, 0.065)'
                                : c.session === 'OVERNIGHT'
                                ? 'rgba(99, 102, 241, 0.05)'
                                : 'rgba(148, 163, 184, 0.045)';
                            return (
                              <rect
                                key={`sess-${c.idx}`}
                                x={xOfGlobal(c.idx) - barStep / 2}
                                y={topPad}
                                width={barStep + 0.5}
                                height={pricePlotH}
                                fill={fill}
                              />
                            );
                          })}

                        {/* 2. Right-edge Session Volume Profile Histogram + VPOC/VAH/VAL */}
                        {layers.volProfile && vpBins.length > 0 && (
                          <g opacity={0.9}>
                            {vpBins.map((b, i) => {
                              const yTop = yOf(b.high);
                              const yBot = yOf(b.low);
                              const bh = Math.max(1.5, Math.abs(yBot - yTop) - 0.8);
                              const bw = Math.max(2, Number(b.pct || 0) * 105);
                              return (
                                <rect
                                  key={`vp-${i}`}
                                  x={leftPad + chartW - bw}
                                  y={Math.min(yTop, yBot)}
                                  width={bw}
                                  height={bh}
                                  fill={
                                    b.is_poc
                                      ? 'rgba(245, 158, 11, 0.36)'
                                      : b.in_va
                                      ? 'rgba(56, 189, 248, 0.14)'
                                      : 'rgba(100, 116, 139, 0.09)'
                                  }
                                />
                              );
                            })}
                            {levels.vpoc && (
                              <line x1={leftPad} x2={leftPad + chartW} y1={yOf(levels.vpoc)} y2={yOf(levels.vpoc)} stroke="#f59e0b" strokeWidth={1.15} strokeDasharray="6,4" opacity={0.72} />
                            )}
                            {levels.vah && (
                              <line x1={leftPad} x2={leftPad + chartW} y1={yOf(levels.vah)} y2={yOf(levels.vah)} stroke="rgba(56,189,248,0.45)" strokeWidth={0.8} strokeDasharray="2,4" />
                            )}
                            {levels.val && (
                              <line x1={leftPad} x2={leftPad + chartW} y1={yOf(levels.val)} y2={yOf(levels.val)} stroke="rgba(56,189,248,0.45)" strokeWidth={0.8} strokeDasharray="2,4" />
                            )}
                          </g>
                        )}

                        {/* 3. VWAP ±1σ Band Cloud */}
                        {layers.levels && vwapBandPoly && (
                          <polygon points={vwapBandPoly} fill="rgba(251, 191, 36, 0.055)" stroke="none" />
                        )}

                        {/* 4. Key Intraday Levels & GEX Walls */}
                        {layers.levels &&
                          [
                            ['pmh', '#22d3ee', '4,4', 1.05],
                            ['pml', '#22d3ee', '4,4', 1.05],
                            ['orb_high', '#ec4899', '3,3', 1.05],
                            ['orb_low', '#ec4899', '3,3', 1.05],
                            ['pdh', '#64748b', '2,4', 0.85],
                            ['pdl', '#64748b', '2,4', 0.85],
                          ].map(([k, col, dash, sw]) =>
                            levels[k] ? (
                              <line
                                key={`ll-${k}`}
                                x1={leftPad}
                                x2={leftPad + chartW}
                                y1={yOf(levels[k])}
                                y2={yOf(levels[k])}
                                stroke={col}
                                strokeWidth={sw}
                                strokeDasharray={dash}
                                opacity={0.72}
                              />
                            ) : null
                          )}

                        {layers.gex &&
                          [
                            ['call_wall', '#10b981', '6,4'],
                            ['put_wall', '#f43f5e', '6,4'],
                            ['zero_gamma', '#a855f7', '5,3'],
                          ].map(([k, col, dash]) =>
                            levels[k] ? (
                              <line
                                key={`gx-${k}`}
                                x1={leftPad}
                                x2={leftPad + chartW}
                                y1={yOf(levels[k])}
                                y2={yOf(levels[k])}
                                stroke={col}
                                strokeWidth={1.25}
                                strokeDasharray={dash}
                                opacity={0.65}
                              />
                            ) : null
                          )}

                        {/* 5. SMC Zones: FVGs & IFVGs */}
                        {layers.fvg &&
                          fvgs.map((z, idx) => {
                            const isBull = z.side === 'BULL';
                            const x1 = Math.max(leftPad, xOfGlobal(z.start_idx ?? viewStart));
                            const x2 = Math.min(leftPad + chartW, xOfGlobal(z.end_idx ?? totalN - 1) + barStep * 0.5);
                            if (x2 <= x1 + 2) return null;
                            const yTop = yOf(z.high);
                            const yBot = yOf(z.low);
                            const yMid = yOf(z.mid);
                            const hRect = Math.max(3, Math.abs(yBot - yTop));
                            const stroke = isBull ? '#34d399' : '#fb7185';
                            const fill = isBull ? 'rgba(16, 185, 129, 0.16)' : 'rgba(244, 63, 94, 0.16)';
                            return (
                              <g key={`fvg-${idx}`}>
                                <rect x={x1} y={Math.min(yTop, yBot)} width={x2 - x1} height={hRect} fill={fill} stroke={stroke} strokeWidth={0.9} opacity={z.status === 'TAPPING' ? 0.95 : 0.78} />
                                <line x1={x1} x2={x2} y1={yMid} y2={yMid} stroke={stroke} strokeWidth={0.7} strokeDasharray="3,3" opacity={0.65} />
                              </g>
                            );
                          })}

                        {layers.fvg &&
                          ifvgs.map((z, idx) => {
                            const isBull = z.side === 'BULL';
                            const x1 = Math.max(leftPad, xOfGlobal(z.inv_idx ?? z.orig_start_idx ?? viewStart));
                            const x2 = Math.min(leftPad + chartW, xOfGlobal(z.end_idx ?? totalN - 1) + barStep * 0.5);
                            if (x2 <= x1 + 2) return null;
                            const yTop = yOf(z.high);
                            const yBot = yOf(z.low);
                            const hRect = Math.max(3, Math.abs(yBot - yTop));
                            const stroke = isBull ? '#f59e0b' : '#e879f9';
                            const fill = isBull ? 'rgba(245, 158, 11, 0.12)' : 'rgba(232, 121, 249, 0.12)';
                            return (
                              <g key={`ifvg-${idx}`}>
                                <rect x={x1} y={Math.min(yTop, yBot)} width={x2 - x1} height={hRect} fill={fill} stroke={stroke} strokeWidth={0.95} strokeDasharray="4,3" />
                              </g>
                            );
                          })}

                        {/* 6. TradingView-Style R:R Projection Box (Primary/Selected Pattern) */}
                        {rrPattern && rrPattern.breakout_level && rrPattern.measured_target && rrPattern.invalidation_level && (() => {
                          const yBO = yOf(rrPattern.breakout_level);
                          const yTGT = yOf(rrPattern.measured_target);
                          const ySL = yOf(rrPattern.invalidation_level);
                          const boxW = Math.max(34, Math.min(68, chartW * 0.068));
                          const bx = leftPad + chartW - boxW - 2;
                          return (
                            <g pointerEvents="none" opacity={0.85}>
                              <rect x={bx} y={Math.min(yBO, yTGT)} width={boxW} height={Math.max(2, Math.abs(yTGT - yBO))} fill="rgba(16, 185, 129, 0.10)" stroke="rgba(16, 185, 129, 0.4)" strokeWidth={0.8} />
                              <rect x={bx} y={Math.min(yBO, ySL)} width={boxW} height={Math.max(2, Math.abs(ySL - yBO))} fill="rgba(244, 63, 94, 0.10)" stroke="rgba(244, 63, 94, 0.4)" strokeWidth={0.8} />
                              {rrPattern.risk_reward && (
                                <text x={bx + boxW / 2} y={Math.min(yBO, yTGT) + 11} textAnchor="middle" fontSize="8.5" fontWeight="800" fill="#6ee7b7" fontFamily="monospace">
                                  {Number(rrPattern.risk_reward).toFixed(1)}R
                                </text>
                              )}
                            </g>
                          );
                        })()}

                        {/* 7. Chart Patterns Overlay */}
                        {layers.chartPatterns &&
                          chartPatterns.map((p, idx) => {
                            const g = p.geom || {};
                            const isSel = activePatKey === `pat-${idx}`;
                            const dim = activePatKey && !isSel ? 0.3 : 1.0;
                            const mainCol =
                              p.side === 'BEAR'
                                ? '#fb7185'
                                : p.status === 'BREAKING_OUT'
                                ? '#34d399'
                                : '#22d3ee';
                            const fillCol =
                              p.side === 'BEAR'
                                ? 'rgba(244, 63, 94, 0.11)'
                                : p.status === 'BREAKING_OUT'
                                ? 'rgba(16, 185, 129, 0.11)'
                                : 'rgba(34, 211, 238, 0.10)';
                            const sw = isSel ? 2.8 : 1.85;

                            let shapeEl = null;
                            if (g.kind === 'CUP_HANDLE') {
                              const xL = xOfGlobal(g.cup_start_idx);
                              const xB = xOfGlobal(g.cup_bot_idx);
                              const xR = xOfGlobal(g.cup_end_idx);
                              const xH = xOfGlobal(g.handle_end_idx);
                              const yRim = yOf(g.rim_lvl);
                              const yL = yOf(g.rim_left ?? g.rim_lvl);
                              const yR = yOf(g.rim_right ?? g.rim_lvl);
                              const yB = yOf(g.cup_bot);
                              const c1x = xL + (xB - xL) * 0.42;
                              const c2x = xB - (xB - xL) * 0.42;
                              const c3x = xB + (xR - xB) * 0.42;
                              const c4x = xR - (xR - xB) * 0.42;
                              const cupPath = `M ${xL} ${yL} C ${c1x} ${yB}, ${c2x} ${yB}, ${xB} ${yB} C ${c3x} ${yB}, ${c4x} ${yB}, ${xR} ${yR}`;
                              const cupFill = `${cupPath} L ${xR} ${yRim} L ${xL} ${yRim} Z`;
                              const hsh1 = yOf(g.handle_slope_high_1 ?? g.handle_high ?? g.rim_lvl);
                              const hsh2 = yOf(g.handle_slope_high_2 ?? g.handle_high ?? g.rim_lvl);
                              const hsl1 = yOf(g.handle_slope_low_1 ?? g.handle_low ?? g.rim_lvl);
                              const hsl2 = yOf(g.handle_slope_low_2 ?? g.handle_low ?? g.rim_lvl);
                              shapeEl = (
                                <g opacity={dim}>
                                  <path d={cupFill} fill={fillCol} stroke="none" />
                                  <path d={cupPath} fill="none" stroke={mainCol} strokeWidth={sw} />
                                  <line x1={xL} x2={Math.min(leftPad + chartW, xH + barStep * 2)} y1={yRim} y2={yRim} stroke={mainCol} strokeWidth={sw} strokeDasharray="5,3" />
                                  <polygon points={`${xR},${hsh1} ${xH},${hsh2} ${xH},${hsl2} ${xR},${hsl1}`} fill="rgba(251, 191, 36, 0.14)" stroke="#fbbf24" strokeWidth={1.15} strokeDasharray="3,2" />
                                  <circle cx={xB} cy={yB} r={3.5} fill={mainCol} stroke="#0f172a" strokeWidth={1} />
                                </g>
                              );
                            } else if (g.kind === 'DOUBLE_W' || g.kind === 'DOUBLE_M') {
                              const isW = g.kind === 'DOUBLE_W';
                              const x1 = xOfGlobal(isW ? g.b1_idx : g.t1_idx);
                              const y1 = yOf(isW ? g.b1_px : g.t1_px);
                              const xn = xOfGlobal(g.neck_idx);
                              const yn = yOf(g.neck_px);
                              const x2 = xOfGlobal(isW ? g.b2_idx : g.t2_idx);
                              const y2 = yOf(isW ? g.b2_px : g.t2_px);
                              const xe = xOfGlobal(g.end_idx);
                              shapeEl = (
                                <g opacity={dim}>
                                  <polyline points={`${x1},${y1} ${xn},${yn} ${x2},${y2} ${xe},${yn}`} fill="none" stroke={mainCol} strokeWidth={sw + 0.3} strokeLinejoin="round" />
                                  <line x1={x1} x2={leftPad + chartW} y1={yn} y2={yn} stroke="#fbbf24" strokeWidth={1.3} strokeDasharray="5,3" />
                                  <circle cx={x1} cy={y1} r={4.2} fill={mainCol} stroke="#0b1120" strokeWidth={1.2} />
                                  <circle cx={x2} cy={y2} r={4.2} fill={mainCol} stroke="#0b1120" strokeWidth={1.2} />
                                  <circle cx={xn} cy={yn} r={3.2} fill="#fbbf24" stroke="#0b1120" strokeWidth={1} />
                                </g>
                              );
                            } else if (g.kind === 'FLAG') {
                              const px1 = xOfGlobal(g.pole_start_idx);
                              const px2 = xOfGlobal(g.pole_end_idx);
                              const fx1 = xOfGlobal(g.x1_idx);
                              const fx2 = xOfGlobal(g.x2_idx);
                              const isBear = p.side === 'BEAR';
                              const poleY1 = yOf(isBear ? g.pole_hi : g.pole_lo);
                              const poleY2 = yOf(isBear ? g.pole_lo : g.pole_hi);
                              const uy1 = yOf(g.upper_y1);
                              const uy2 = yOf(g.upper_y2);
                              const ly1 = yOf(g.lower_y1);
                              const ly2 = yOf(g.lower_y2);
                              shapeEl = (
                                <g opacity={dim}>
                                  <line x1={px1} y1={poleY1} x2={px2} y2={poleY2} stroke="#fbbf24" strokeWidth={2.4} opacity={0.85} />
                                  <polygon points={`${fx1},${uy1} ${fx2},${uy2} ${fx2},${ly2} ${fx1},${ly1}`} fill={fillCol} />
                                  <line x1={fx1} y1={uy1} x2={fx2} y2={uy2} stroke={mainCol} strokeWidth={sw} />
                                  <line x1={fx1} y1={ly1} x2={fx2} y2={ly2} stroke={mainCol} strokeWidth={sw} />
                                </g>
                              );
                            } else if (g.kind === 'CONVERGING') {
                              const x1 = xOfGlobal(g.x1_idx);
                              const x2 = xOfGlobal(g.x2_idx);
                              const uy1 = yOf(g.upper_y1);
                              const uy2 = yOf(g.upper_y2);
                              const ly1 = yOf(g.lower_y1);
                              const ly2 = yOf(g.lower_y2);
                              shapeEl = (
                                <g opacity={dim}>
                                  <polygon points={`${x1},${uy1} ${x2},${uy2} ${x2},${ly2} ${x1},${ly1}`} fill={fillCol} />
                                  <line x1={x1} y1={uy1} x2={x2} y2={uy2} stroke={mainCol} strokeWidth={sw} />
                                  <line x1={x1} y1={ly1} x2={x2} y2={ly2} stroke={mainCol} strokeWidth={sw} />
                                  {(g.swing_highs || []).map(([si, sp], k) => (
                                    <circle key={`sh-${k}`} cx={xOfGlobal(si)} cy={yOf(sp)} r={3} fill={mainCol} stroke="#0b1120" strokeWidth={0.9} />
                                  ))}
                                  {(g.swing_lows || []).map(([si, sp], k) => (
                                    <circle key={`sl-${k}`} cx={xOfGlobal(si)} cy={yOf(sp)} r={3} fill="#fbbf24" stroke="#0b1120" strokeWidth={0.9} />
                                  ))}
                                </g>
                              );
                            } else if (g.kind === 'BOX') {
                              const x1 = xOfGlobal(g.x1_idx);
                              const x2 = xOfGlobal(g.x2_idx);
                              const yTop = yOf(g.box_high);
                              const yBot = yOf(g.box_low);
                              shapeEl = (
                                <g opacity={dim}>
                                  <rect x={x1} y={Math.min(yTop, yBot)} width={Math.max(4, x2 - x1)} height={Math.max(4, Math.abs(yBot - yTop))} fill={fillCol} stroke={mainCol} strokeWidth={sw} strokeDasharray="4,2" />
                                </g>
                              );
                            }

                            return (
                              <g key={`pat-${idx}`}>
                                {shapeEl}
                                {p.breakout_level && (
                                  <line
                                    x1={Math.max(leftPad, xOfGlobal(g.x1_idx ?? g.cup_start_idx ?? g.b1_idx ?? g.t1_idx ?? viewStart))}
                                    x2={leftPad + chartW}
                                    y1={yOf(p.breakout_level)}
                                    y2={yOf(p.breakout_level)}
                                    stroke={mainCol}
                                    strokeWidth={isSel ? 1.65 : 1.05}
                                    strokeDasharray="6,4"
                                    opacity={dim * 0.9}
                                  />
                                )}
                                {layers.targets && p.measured_target && (
                                  <line
                                    x1={xOfGlobal(g.x2_idx ?? g.handle_end_idx ?? g.end_idx ?? totalN - 1) - barStep * 4}
                                    x2={leftPad + chartW}
                                    y1={yOf(p.measured_target)}
                                    y2={yOf(p.measured_target)}
                                    stroke="#a855f7"
                                    strokeWidth={isSel ? 1.55 : 0.95}
                                    strokeDasharray="5,4"
                                    opacity={dim * 0.85}
                                  />
                                )}
                                {layers.targets && p.invalidation_level && (
                                  <line
                                    x1={xOfGlobal(g.x2_idx ?? g.handle_end_idx ?? g.end_idx ?? totalN - 1) - barStep * 6}
                                    x2={leftPad + chartW}
                                    y1={yOf(p.invalidation_level)}
                                    y2={yOf(p.invalidation_level)}
                                    stroke="#f43f5e"
                                    strokeWidth={isSel ? 1.55 : 0.95}
                                    strokeDasharray="4,4"
                                    opacity={dim * 0.85}
                                  />
                                )}
                              </g>
                            );
                          })}

                        {/* 8. EMA 9 / 20 / 50 Ribbons */}
                        {layers.emas && (
                          <g pointerEvents="none" opacity={0.82}>
                            {ema50Points && <polyline points={ema50Points} fill="none" stroke="#a78bfa" strokeWidth={1.15} />}
                            {ema20Points && <polyline points={ema20Points} fill="none" stroke="#fb923c" strokeWidth={1.15} />}
                            {ema9Points && <polyline points={ema9Points} fill="none" stroke="#38bdf8" strokeWidth={1.05} />}
                          </g>
                        )}

                        {/* 9. Candlesticks */}
                        {visCandles.map((c) => {
                          const x = xOfGlobal(c.idx);
                          const isBull = c.close >= c.open;
                          const col = isBull ? '#10b981' : '#f43f5e';
                          const yO = yOf(c.open);
                          const yC = yOf(c.close);
                          const yH = yOf(c.high);
                          const yL = yOf(c.low);
                          return (
                            <g key={`c-${c.idx}`}>
                              <line x1={x} x2={x} y1={yH} y2={yL} stroke={col} strokeWidth={1.1} />
                              <rect x={x - candleW / 2} y={Math.min(yO, yC)} width={candleW} height={Math.max(1.4, Math.abs(yC - yO))} fill={col} rx={0.6} />
                            </g>
                          );
                        })}

                        {/* 10. Anchored VWAP Curve */}
                        {layers.levels && vwapPoints && (
                          <polyline points={vwapPoints} fill="none" stroke="#fbbf24" strokeWidth={1.55} opacity={0.94} />
                        )}

                        {/* 11. Liquidity Sweeps */}
                        {layers.sweeps &&
                          sweeps.map((sw, idx) => {
                            const isBull = sw.side === 'BULL_SSL';
                            const col = isBull ? '#34d399' : '#fb7185';
                            const bx = xOfGlobal(sw.bar_idx);
                            const rx = Math.max(leftPad, xOfGlobal(sw.ref_idx ?? Math.max(0, sw.bar_idx - 12)));
                            const ly = yOf(sw.level);
                            const ey = yOf(sw.extreme);
                            return (
                              <g key={`sw-${idx}`}>
                                <line x1={rx} x2={bx} y1={ly} y2={ly} stroke={col} strokeWidth={1.05} strokeDasharray="2,3" opacity={0.8} />
                                <polygon points={`${bx},${ey - 5} ${bx + 5},${ey} ${bx},${ey + 5} ${bx - 5},${ey}`} fill={col} stroke="#0b1120" strokeWidth={1} />
                              </g>
                            );
                          })}

                        {/* 12. Live Price Line */}
                        {livePx > 0 && (
                          <line x1={leftPad} x2={leftPad + chartW} y1={yOf(livePx)} y2={yOf(livePx)} stroke={isUpDay ? '#34d399' : '#fb7185'} strokeWidth={1.1} strokeDasharray="2,3" opacity={0.85} />
                        )}

                        {/* 13. Decluttered In-Chart Callout Pills */}
                        {layers.fvg &&
                          fvgs.slice(0, 2).map((z, i) => {
                            const t = placedTags.fvgs[i];
                            if (!t) return null;
                            const isBull = z.side === 'BULL';
                            return (
                              <g key={`ftag-${i}`}>
                                <rect x={t.x} y={t.y} width={t.w} height={t.h} rx={3} fill="rgba(2,6,23,0.88)" stroke={isBull ? '#34d399' : '#fb7185'} strokeWidth={0.8} />
                                <text x={t.x + t.w / 2} y={t.y + 10.2} textAnchor="middle" fontSize="8.5" fontWeight="700" fill={isBull ? '#6ee7b7' : '#fda4af'} fontFamily="monospace">
                                  {t.text}
                                </text>
                              </g>
                            );
                          })}

                        {layers.fvg &&
                          ifvgs.slice(0, 1).map((z, i) => {
                            const t = placedTags.ifvgs[i];
                            if (!t) return null;
                            const isBull = z.side === 'BULL';
                            return (
                              <g key={`iftag-${i}`}>
                                <rect x={t.x} y={t.y} width={t.w} height={t.h} rx={3} fill="rgba(2,6,23,0.88)" stroke={isBull ? '#f59e0b' : '#e879f9'} strokeWidth={0.8} />
                                <text x={t.x + t.w / 2} y={t.y + 10.2} textAnchor="middle" fontSize="8.5" fontWeight="700" fill={isBull ? '#fcd34d' : '#f0abfc'} fontFamily="monospace">
                                  {t.text}
                                </text>
                              </g>
                            );
                          })}

                        {layers.sweeps &&
                          sweeps.slice(0, 2).map((sw, i) => {
                            const t = placedTags.sweeps[i];
                            if (!t) return null;
                            const isBull = sw.side === 'BULL_SSL';
                            return (
                              <g key={`swtag-${i}`}>
                                <rect x={t.x} y={t.y} width={t.w} height={t.h} rx={3} fill="rgba(2,6,23,0.9)" stroke={isBull ? '#34d399' : '#fb7185'} strokeWidth={0.85} />
                                <text x={t.x + t.w / 2} y={t.y + 10.8} textAnchor="middle" fontSize="8.5" fontWeight="800" fill={isBull ? '#6ee7b7' : '#fda4af'} fontFamily="monospace">
                                  {t.text}
                                </text>
                              </g>
                            );
                          })}

                        {layers.chartPatterns &&
                          chartPatterns.map((p, i) => {
                            const t = placedTags.patterns[i];
                            if (!t) return null;
                            const col = p.side === 'BEAR' ? '#fb7185' : p.status === 'BREAKING_OUT' ? '#34d399' : '#22d3ee';
                            return (
                              <g key={`ptag-${i}`}>
                                <rect x={t.x} y={t.y} width={t.w} height={t.h} rx={4} fill="rgba(11,17,32,0.92)" stroke={col} strokeWidth={1.1} />
                                <text x={t.x + t.w / 2} y={t.y + 12} textAnchor="middle" fontSize="9.5" fontWeight="800" fill={col} fontFamily="monospace">
                                  {t.text}
                                </text>
                              </g>
                            );
                          })}

                        {/* 14. Measure Ruler Overlay */}
                        {measureStart && activeMeasureEnd && (() => {
                          const x1 = xOfGlobal(measureStart.idx);
                          const y1 = yOf(measureStart.price);
                          const x2 = xOfGlobal(activeMeasureEnd.idx);
                          const y2 = yOf(activeMeasureEnd.price);
                          const dPx = activeMeasureEnd.price - measureStart.price;
                          const dPct = (dPx / Math.max(0.01, measureStart.price)) * 100;
                          const dBars = Math.abs(activeMeasureEnd.idx - measureStart.idx);
                          const col = dPx >= 0 ? '#34d399' : '#fb7185';
                          const mx = (x1 + x2) / 2;
                          const my = (y1 + y2) / 2;
                          const lbl = `${dPx >= 0 ? '+' : ''}${dPx.toFixed(2)} (${dPct >= 0 ? '+' : ''}${dPct.toFixed(2)}%) · ${dBars}b`;
                          const lw = Math.max(120, lbl.length * 6.4 + 14);
                          return (
                            <g pointerEvents="none">
                              <rect x={Math.min(x1, x2)} y={Math.min(y1, y2)} width={Math.max(2, Math.abs(x2 - x1))} height={Math.max(2, Math.abs(y2 - y1))} fill={`${col}18`} stroke={col} strokeWidth={0.9} strokeDasharray="3,3" />
                              <line x1={x1} y1={y1} x2={x2} y2={y2} stroke={col} strokeWidth={1.6} />
                              <circle cx={x1} cy={y1} r={3.5} fill={col} />
                              <circle cx={x2} cy={y2} r={3.5} fill={col} />
                              <rect x={Math.max(leftPad + 4, Math.min(leftPad + chartW - lw - 4, mx - lw / 2))} y={Math.max(topPad + 4, my - 22)} width={lw} height={18} rx={4} fill="rgba(11,17,32,0.95)" stroke={col} strokeWidth={1} />
                              <text x={Math.max(leftPad + 4 + lw / 2, Math.min(leftPad + chartW - 4 - lw / 2, mx))} y={Math.max(topPad + 4, my - 22) + 12} textAnchor="middle" fontSize="9.2" fontWeight="800" fill={col} fontFamily="monospace">
                                {lbl}
                              </text>
                            </g>
                          );
                        })()}

                        {/* Crosshair */}
                        {hoverInfo && (
                          <g pointerEvents="none">
                            <line x1={hoverInfo.x} x2={hoverInfo.x} y1={topPad} y2={topPad + pricePlotH} stroke="rgba(148,163,184,0.45)" strokeWidth={1} strokeDasharray="3,3" />
                            <line x1={leftPad} x2={leftPad + chartW} y1={hoverInfo.y} y2={hoverInfo.y} stroke="rgba(148,163,184,0.45)" strokeWidth={1} strokeDasharray="3,3" />
                          </g>
                        )}
                      </g>

                      {/* Divider + Volume Histogram */}
                      <line x1={leftPad} x2={leftPad + chartW} y1={volTop - 4} y2={volTop - 4} stroke="rgba(51,65,85,0.5)" strokeWidth={1} />
                      <text x={leftPad + 4} y={volTop + 9} fontSize="8.5" fill="#475569" fontFamily="monospace">
                        VOL (MAX {fmtVol(maxVol)})
                      </text>
                      <g clipPath="url(#radar-vol-clip)">
                        {visCandles.map((c) => {
                          const x = xOfGlobal(c.idx);
                          const isBull = c.close >= c.open;
                          const h = Math.max(1, (c.volume / Math.max(1, maxVol)) * (volAreaH - 6));
                          return (
                            <rect key={`v-${c.idx}`} x={x - candleW / 2} y={volTop + volAreaH - h} width={candleW} height={h} fill={isBull ? 'rgba(16,185,129,0.42)' : 'rgba(244,63,94,0.42)'} />
                          );
                        })}
                      </g>

                      {/* Right Axis Packed Price Pills */}
                      {rightAxisLabels.map((lbl) => (
                        <g key={lbl.id}>
                          <rect x={leftPad + chartW + 3} y={lbl.y - 7.5} width={rightPad - 8} height={15} rx={3} fill={lbl.bg} opacity={0.95} />
                          <text x={leftPad + chartW + 8} y={lbl.y + 3.2} fontSize="8.8" fontWeight="800" fill={lbl.fg} fontFamily="monospace">
                            {lbl.prefix ? `${lbl.prefix} ${lbl.text}` : lbl.text}
                          </text>
                        </g>
                      ))}

                      {/* Hover Y Price Tag */}
                      {hoverInfo && (
                        <g pointerEvents="none">
                          <rect x={leftPad + chartW + 3} y={hoverInfo.y - 8} width={rightPad - 8} height={16} rx={3} fill="#f8fafc" />
                          <text x={leftPad + chartW + 8} y={hoverInfo.y + 3.5} fontSize="9.5" fontWeight="900" fill="#0f172a" fontFamily="monospace">
                            {hoverInfo.price.toFixed(2)}
                          </text>
                        </g>
                      )}

                      {/* X-Axis Time Labels */}
                      {xTicks.map((t, i) => (
                        <text key={i} x={t.x} y={H - 9} textAnchor="middle" fontSize="9.5" fill="#64748b" fontFamily="monospace">
                          {t.label}
                        </text>
                      ))}
                    </svg>
                  </div>

                  {/* VERTICAL PRICE SCROLLBAR */}
                  <div
                    ref={vTrackRef}
                    data-testid="radar-chart-v-scroll"
                    onMouseDown={handleVTrackMouseDown}
                    title="Drag vertically to pan price axis"
                    style={{
                      width: 16,
                      borderRadius: 8,
                      background: 'rgba(15, 23, 42, 0.9)',
                      border: '1px solid rgba(51, 65, 85, 0.65)',
                      position: 'relative',
                      cursor: 'ns-resize',
                      flexShrink: 0,
                    }}
                  >
                    <div
                      data-testid="radar-chart-v-thumb"
                      style={{
                        position: 'absolute',
                        left: 2,
                        right: 2,
                        top: `${vThumbTopPct}%`,
                        height: `${vThumbHeightPct}%`,
                        borderRadius: 6,
                        background: manualY ? 'rgba(245, 158, 11, 0.72)' : 'rgba(56, 189, 248, 0.55)',
                        border: '1px solid rgba(255,255,255,0.2)',
                      }}
                    />
                  </div>
                </div>

                {/* HORIZONTAL MINIMAP SCROLLBAR */}
                <div
                  ref={hTrackRef}
                  data-testid="radar-chart-h-scroll"
                  onMouseDown={handleHTrackMouseDown}
                  title="Drag horizontally or click to jump across time"
                  style={{
                    height: 24,
                    marginTop: 7,
                    marginRight: 22,
                    borderRadius: 7,
                    background: 'rgba(15, 23, 42, 0.9)',
                    border: '1px solid rgba(51, 65, 85, 0.65)',
                    position: 'relative',
                    cursor: 'ew-resize',
                    overflow: 'hidden',
                  }}
                >
                  {minimapPts && (
                    <svg viewBox="0 0 100 22" preserveAspectRatio="none" style={{ width: '100%', height: '100%', display: 'block', opacity: 0.45, pointerEvents: 'none' }}>
                      <polyline points={minimapPts} fill="none" stroke="#38bdf8" strokeWidth="1.2" vectorEffect="non-scaling-stroke" />
                    </svg>
                  )}
                  <div
                    data-testid="radar-chart-h-thumb"
                    style={{
                      position: 'absolute',
                      top: 1,
                      bottom: 1,
                      left: `${hThumbLeftPct}%`,
                      width: `${hThumbWidthPct}%`,
                      borderRadius: 5,
                      background: 'rgba(56, 189, 248, 0.28)',
                      border: '1.5px solid rgba(56, 189, 248, 0.78)',
                    }}
                  />
                </div>
              </>
            )}
          </div>

          {/* RIGHT SIDEBAR: PATTERN & LEVEL INSPECTOR */}
          <div
            style={{
              width: '312px',
              flex: '0 0 312px',
              borderLeft: '1px solid rgba(51, 65, 85, 0.55)',
              padding: '11px 12px',
              display: 'flex',
              flexDirection: 'column',
              gap: '11px',
              overflowY: 'auto',
              maxHeight: isExpanded ? '84vh' : '620px',
              background: 'rgba(8, 13, 25, 0.78)',
            }}
          >
            {/* Chart Patterns List */}
            <div>
              <div style={{ fontSize: '0.68rem', fontWeight: 800, color: '#22d3ee', letterSpacing: '0.04em', marginBottom: 6 }}>
                📐 {tf} CHART PATTERNS ({chartPatterns.length})
              </div>
              {chartPatterns.length === 0 ? (
                <div style={{ fontSize: '0.68rem', color: '#64748b', background: 'rgba(15,23,42,0.6)', padding: '8px', borderRadius: 7 }}>
                  No active chart pattern on {tf}. Check the multi-TF matrix below.
                </div>
              ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                  {chartPatterns.map((p, idx) => {
                    const key = `pat-${idx}`;
                    const isSel = selectedPatternKey === key;
                    const g = p.geom || {};
                    const isBrk = p.status === 'BREAKING_OUT';
                    const qStyle = qBadgeColor(p.quality_score);
                    return (
                      <div
                        key={key}
                        onMouseEnter={() => setHoveredPatternKey(key)}
                        onMouseLeave={() => setHoveredPatternKey(null)}
                        onClick={() =>
                          focusRange(
                            g.pole_start_idx ?? g.cup_start_idx ?? g.b1_idx ?? g.t1_idx ?? g.x1_idx ?? Math.max(0, totalN - 40),
                            g.handle_end_idx ?? g.end_idx ?? g.x2_idx ?? totalN - 1,
                            key
                          )
                        }
                        style={{
                          padding: '8px 9px',
                          borderRadius: 8,
                          cursor: 'pointer',
                          border: `1px solid ${isSel ? '#f59e0b' : isBrk ? 'rgba(16,185,129,0.5)' : 'rgba(34,211,238,0.4)'}`,
                          background: isSel ? 'rgba(245,158,11,0.14)' : 'rgba(15,23,42,0.82)',
                        }}
                      >
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 4 }}>
                          <span style={{ fontSize: '0.72rem', fontWeight: 800, color: '#f8fafc' }}>
                            {p.icon} {p.label}
                          </span>
                          <div style={{ display: 'inline-flex', alignItems: 'center', gap: 3 }}>
                            {p.quality_score ? (
                              <span style={{ fontSize: '0.58rem', fontWeight: 900, fontFamily: 'monospace', padding: '1px 4px', borderRadius: 4, background: qStyle.bg, color: qStyle.fg, border: `1px solid ${qStyle.bd}` }}>
                                Q{p.quality_score}
                              </span>
                            ) : null}
                            <span style={{ fontSize: '0.58rem', fontWeight: 800, padding: '1px 4px', borderRadius: 4, background: isBrk ? 'rgba(16,185,129,0.22)' : 'rgba(34,211,238,0.2)', color: isBrk ? '#34d399' : '#67e8f9' }}>
                              {isBrk ? 'BO' : 'COIL'}
                            </span>
                          </div>
                        </div>

                        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr 0.8fr', gap: 4, marginTop: 6, fontFamily: 'monospace', fontSize: '0.62rem' }}>
                          <div>
                            <div style={{ color: '#64748b' }}>BO</div>
                            <div style={{ color: '#67e8f9', fontWeight: 800 }}>{fmtPx(p.breakout_level)}</div>
                          </div>
                          <div>
                            <div style={{ color: '#64748b' }}>SL</div>
                            <div style={{ color: '#fb7185', fontWeight: 800 }}>{fmtPx(p.invalidation_level)}</div>
                          </div>
                          <div>
                            <div style={{ color: '#64748b' }}>TGT</div>
                            <div style={{ color: '#c084fc', fontWeight: 800 }}>{fmtPx(p.measured_target)}</div>
                          </div>
                          <div>
                            <div style={{ color: '#64748b' }}>R:R</div>
                            <div style={{ color: '#34d399', fontWeight: 800 }}>{p.risk_reward ? `${Number(p.risk_reward).toFixed(1)}R` : '—'}</div>
                          </div>
                        </div>

                        {Array.isArray(p.checklist) && p.checklist.length > 0 && (
                          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 3, marginTop: 6 }}>
                            {p.checklist.map((ck, ci) => (
                              <span
                                key={ci}
                                style={{
                                  fontSize: '0.56rem',
                                  fontWeight: 700,
                                  fontFamily: 'monospace',
                                  padding: '1px 5px',
                                  borderRadius: 4,
                                  background: ck.pass ? 'rgba(16,185,129,0.14)' : 'rgba(244,63,94,0.12)',
                                  color: ck.pass ? '#6ee7b7' : '#fda4af',
                                  border: `1px solid ${ck.pass ? 'rgba(16,185,129,0.35)' : 'rgba(244,63,94,0.28)'}`,
                                }}
                              >
                                {ck.pass ? '✓' : '✗'} {ck.label} {ck.val}
                              </span>
                            ))}
                          </div>
                        )}

                        {p.detail && (
                          <div style={{ fontSize: '0.6rem', color: '#94a3b8', marginTop: 5, lineHeight: 1.32 }}>
                            {p.detail}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </div>

            {/* SMC Structures */}
            <div>
              <div style={{ fontSize: '0.68rem', fontWeight: 800, color: '#34d399', letterSpacing: '0.04em', marginBottom: 6 }}>
                🟩 SMC: FVG / IFVG / SWEEPS ({fvgs.length + ifvgs.length + sweeps.length})
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
                {sweeps.slice(0, 4).map((sw, i) => (
                  <div
                    key={`sw-card-${i}`}
                    onClick={() => focusRange(Math.max(0, (sw.bar_idx || 0) - 18), sw.bar_idx || totalN - 1, `sw-${i}`)}
                    style={{ padding: '6px 8px', borderRadius: 7, cursor: 'pointer', background: 'rgba(15,23,42,0.75)', border: `1px solid ${sw.side === 'BULL_SSL' ? 'rgba(52,211,153,0.4)' : 'rgba(251,113,133,0.4)'}`, fontSize: '0.64rem' }}
                  >
                    <div style={{ fontWeight: 800, color: sw.side === 'BULL_SSL' ? '#6ee7b7' : '#fda4af' }}>{sw.label}</div>
                    <div style={{ color: '#94a3b8', fontFamily: 'monospace', fontSize: '0.59rem', marginTop: 1 }}>
                      Wick {fmtPx(sw.extreme)} · {sw.bars_ago} bars ago
                    </div>
                  </div>
                ))}
                {fvgs.slice(0, 5).map((z, i) => (
                  <div
                    key={`fvg-card-${i}`}
                    onClick={() => focusRange(z.start_idx ?? 0, z.end_idx ?? totalN - 1, `fvg-${i}`)}
                    style={{ padding: '6px 8px', borderRadius: 7, cursor: 'pointer', background: 'rgba(15,23,42,0.75)', border: `1px solid ${z.side === 'BULL' ? 'rgba(16,185,129,0.4)' : 'rgba(244,63,94,0.4)'}`, fontSize: '0.64rem' }}
                  >
                    <div style={{ fontWeight: 800, color: z.side === 'BULL' ? '#6ee7b7' : '#fda4af' }}>
                      {z.side === 'BULL' ? '🟩 Bull FVG' : '🟥 Bear FVG'} · {z.status}
                    </div>
                    <div style={{ color: '#cbd5e1', fontFamily: 'monospace', fontSize: '0.6rem', marginTop: 1 }}>
                      {fmtPx(z.low)} – {fmtPx(z.high)} (mid {fmtPx(z.mid)})
                    </div>
                  </div>
                ))}
                {ifvgs.slice(0, 3).map((z, i) => (
                  <div
                    key={`ifvg-card-${i}`}
                    onClick={() => focusRange(z.inv_idx ?? z.orig_start_idx ?? 0, z.end_idx ?? totalN - 1, `ifvg-${i}`)}
                    style={{ padding: '6px 8px', borderRadius: 7, cursor: 'pointer', background: 'rgba(15,23,42,0.75)', border: '1px solid rgba(245,158,11,0.4)', fontSize: '0.64rem' }}
                  >
                    <div style={{ fontWeight: 800, color: z.side === 'BULL' ? '#fcd34d' : '#f0abfc' }}>
                      🔄 {z.side === 'BULL' ? 'Bull' : 'Bear'} IFVG · {z.status}
                    </div>
                    <div style={{ color: '#cbd5e1', fontFamily: 'monospace', fontSize: '0.6rem', marginTop: 1 }}>
                      {fmtPx(z.low)} – {fmtPx(z.high)} ({z.bars_ago} bars ago)
                    </div>
                  </div>
                ))}
                {fvgs.length + ifvgs.length + sweeps.length === 0 && (
                  <div style={{ fontSize: '0.66rem', color: '#64748b', background: 'rgba(15,23,42,0.6)', padding: 8, borderRadius: 7 }}>
                    No active FVG, IFVG, or Sweep on {tf}.
                  </div>
                )}
              </div>
            </div>

            {/* Multi-TF Pattern Matrix */}
            <div>
              <div style={{ fontSize: '0.68rem', fontWeight: 800, color: '#fbbf24', letterSpacing: '0.04em', marginBottom: 6 }}>
                ⏱️ MULTI-TF PATTERN MATRIX
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 5 }}>
                {TIMEFRAMES.map((t) => {
                  const s = tfSummary[t] || {};
                  const active = tf === t;
                  return (
                    <button
                      key={`mtx-${t}`}
                      type="button"
                      onClick={() => setTf(t)}
                      style={{
                        textAlign: 'left',
                        padding: '5px 7px',
                        borderRadius: 6,
                        cursor: 'pointer',
                        border: active ? '1px solid #f59e0b' : '1px solid rgba(51,65,85,0.6)',
                        background: active ? 'rgba(245,158,11,0.16)' : s.has_pattern ? 'rgba(34,211,238,0.08)' : 'rgba(15,23,42,0.55)',
                        color: s.has_pattern ? '#e2e8f0' : '#64748b',
                        fontSize: '0.62rem',
                      }}
                    >
                      <div style={{ fontWeight: 800, color: active ? '#fde68a' : s.has_pattern ? '#67e8f9' : '#64748b' }}>
                        {t} {s.is_breaking ? '🔥' : ''}
                      </div>
                      <div style={{ whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis', fontSize: '0.58rem', marginTop: 1 }}>
                        {s.has_pattern ? `${s.primary_icon || ''} ${s.primary_label}` : '—'}
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Key Levels, Volume Profile & GEX Walls */}
            <div>
              <div style={{ fontSize: '0.68rem', fontWeight: 800, color: '#94a3b8', letterSpacing: '0.04em', marginBottom: 6 }}>
                📊 KEY LEVELS, VPOC &amp; GEX
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 5, fontFamily: 'monospace', fontSize: '0.62rem', background: 'rgba(15,23,42,0.72)', padding: 8, borderRadius: 8, border: '1px solid rgba(51,65,85,0.5)' }}>
                {[
                  ['VPOC', levels.vpoc, '#f59e0b'],
                  ['VAH / VAL', levels.vah && levels.val ? `${levels.vah.toFixed(0)}/${levels.val.toFixed(0)}` : null, '#7dd3fc'],
                  ['PMH', levels.pmh, '#22d3ee'],
                  ['PML', levels.pml, '#22d3ee'],
                  ['ORB H', levels.orb_high, '#ec4899'],
                  ['ORB L', levels.orb_low, '#ec4899'],
                  ['VWAP', levels.vwap, '#fbbf24'],
                  ['PDH/L', levels.pdh && levels.pdl ? `${levels.pdh.toFixed(0)}/${levels.pdl.toFixed(0)}` : null, '#cbd5e1'],
                  ['Call Wall', levels.call_wall, '#34d399'],
                  ['Put Wall', levels.put_wall, '#fb7185'],
                  ['Zero Gamma', levels.zero_gamma, '#c084fc'],
                  ['Stop Loss', levels.stop_loss, '#f43f5e'],
                ].map(([lbl, val, col]) => (
                  <div key={lbl}>
                    <div style={{ color: '#64748b', fontSize: '0.56rem' }}>{lbl}</div>
                    <div style={{ color: col, fontWeight: 800 }}>
                      {typeof val === 'string' ? `$${val}` : fmtPx(val)}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
